#!/usr/bin/env python3
"""sandbox-ai's load watch: whether a sandbox keeps working at its limits - memory (its working set: what it uses
less the file cache the kernel may drop), swap and CPU, each against the sandbox's own limit (none: not watched).

A resource works at its limit when it was at WARN (80 %) of its limit or more for SHARE (80 %) of the last WINDOW
seconds (10 minutes; seconds not measured count as below). One warning per episode; the episode ends once the
resource was below for CLEAR seconds (5 minutes), or at once when its limit was raised or taken away; a new episode
warns again. At PHONE (95 %), by the same rule, a second warning that goes to the phone channels too (sandbox-ai
notify, event "limits") - once per episode. Each warning names the command that raises the limit for the rest of
the run (sandbox-ai limits RUN --memory 12g), of a kept start for its later starts too (... --keep): a suggestion,
the human chooses the value; nothing here ever changes a limit.

The system monitor's collector (monitor.Recorder) feeds it its samples - no second collector: the cgroup's numbers
(memory.current less inactive_file, memory.swap.current, cpu.stat; memory.pressure shown beside them) where the
host sees them, `podman stats` elsewhere (no swap there; the CPU limit from the start's or from `limits`). Each
sample gets its seconds at the limit (atl_mem, atl_swap, atl_cpu; summed in the rollups: `stats usage` says how
long each run worked at its limits). The warnings go where the monitor's go (the live record: `top`, `list`, the
app, the web; the run's safeguard records and activity) - the 80 % ones never to the phone.

Standard library only.
"""
import collections
import contextlib
import json
import math
import os
from pathlib import Path
import re

WARN, PHONE = 80.0, 95.0    # percent of the limit
WINDOW = 600.0              # seconds looked back
SHARE = 0.8                 # of the window at the limit or more: an episode
CLEAR = 300.0               # seconds below: the episode is over (half the window when that is shorter)
WINDOW_RANGE = (2.0, 86400.0)
GIB = 1 << 30
RESOURCES = ("memory", "swap", "cpu")
AT_KEYS = {"memory": "atl_mem", "swap": "atl_swap", "cpu": "atl_cpu"}  # seconds at the limit in a sample
OPTIONS = {"memory": "--memory", "swap": "--swap", "cpu": "--cpus"}
WORDS = {"memory": "memory", "swap": "swap", "cpu": "CPU"}
KINDS = {}  # kind: (level, title) - as monitor.KINDS has them
for _resource in RESOURCES:
    KINDS[f"load-{_resource}"] = ("warning", f"working at its {WORDS[_resource]} limit")
    KINDS[f"load-{_resource}-95"] = ("error", f"working at its {WORDS[_resource]} limit (95 %)")
LIMITS_LIVE = "limits-live.json"  # devices.LIMITS_LIVE: what `sandbox-ai limits` set during the run


def number(value):
    """VALUE when it is a finite int or float (never a bool), else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def window_setting(environ=None):
    """The seconds looked back: SANDBOX_AI_LOAD_WINDOW (within WINDOW_RANGE; for tests and impatient humans), else
    WINDOW."""
    environ = os.environ if environ is None else environ
    with contextlib.suppress(TypeError, ValueError):
        seconds = float(environ.get("SANDBOX_AI_LOAD_WINDOW") or "")
        if math.isfinite(seconds) and WINDOW_RANGE[0] <= seconds <= WINDOW_RANGE[1]:
            return seconds
    return WINDOW


def shares(sample):
    """{resource: (percent, used, limit)} of a monitor sample, for each resource that has a limit (0 or none: not
    measured): memory as its working set (mem_ws, else mem), swap, CPUs."""
    found = {}
    for resource, used_keys, limit_key in (("memory", ("mem_ws", "mem"), "mem_lim"), ("swap", ("swap",), "swap_lim"),
                                           ("cpu", ("cpu",), "cpu_lim")):
        limit = number(sample.get(limit_key))
        used = next((number(sample.get(key)) for key in used_keys if number(sample.get(key)) is not None), None)
        if used is None or not limit or limit <= 0:
            continue
        found[resource] = (round(100.0 * used / limit, 1), used, limit)
    return found


def marks(sample, level=WARN):
    """{atl_mem, atl_swap, atl_cpu: seconds}: how many of the seconds sample SAMPLE covers (its dt) each resource
    with a limit was at LEVEL or more ({} without dt: the first look)."""
    seconds = number(sample.get("dt"))
    if not seconds or seconds <= 0:
        return {}
    return {AT_KEYS[resource]: (round(seconds, 1) if percent >= level else 0)
            for resource, (percent, _, _) in shares(sample).items()}


def size_text(value):
    return f"{(value or 0) / GIB:.1f} GiB"


def limit_text(resource, limit):
    if resource == "cpu":
        return f"{limit:g} CPU{'s' if limit != 1 else ''}"
    return size_text(limit)


def minutes_text(seconds):
    return f"{max(1, round(seconds / 60))} min" if seconds >= 60 else f"{int(seconds)} s"


def suggestion(resource, limit, peak, host_cpus=None):
    """The value to suggest for RESOURCE's limit (now LIMIT, at most PEAK used): memory and swap half again the
    limit, at least a quarter above the peak and a GiB more, whole GiB ("12g"); CPUs twice the limit or one more,
    at most the host's (HOST_CPUS). None when there is nothing more to give."""
    if resource == "cpu":
        host = float(host_cpus or os.cpu_count() or 1)
        wanted = min(host, max(limit + 1, limit * 2))
        if wanted <= limit:
            return None
        return str(int(wanted)) if wanted == int(wanted) else f"{wanted:g}"
    wanted = max(limit * 1.5, (peak or 0) * 1.25, limit + GIB)
    return f"{math.ceil(wanted / GIB)}g"


class LoadWatch:
    """The load warnings of one run (RUN; NAME as shown) from its samples (feed): per resource the seconds at WARN
    and PHONE of the last WINDOW seconds, an episode from SHARE of them on. ACTIVE: {kind: warning} of the episodes
    under way; shown(): one per resource (the 95 % one where both are)."""

    def __init__(self, run, name=None, window=WINDOW, share=SHARE, clear=CLEAR, host_cpus=None,
                 levels=(WARN, PHONE), keep=False):
        self.run, self.name = str(run), str(name or run)
        self.keep = bool(keep)  # a kept start: its command keeps the limit for its later starts too (limits --keep)
        self.window, self.share, self.levels = float(window), float(share), tuple(levels)
        self.clear = min(float(clear), self.window / 2)
        self.host_cpus = host_cpus
        self.history = {resource: collections.deque() for resource in RESOURCES}  # (t, dt, percent, used)
        self.active, self.below, self.limits, self.peaks, self.pressure = {}, {}, {}, {}, collections.deque()

    @staticmethod
    def kind(resource, level):
        return f"load-{resource}" if level < PHONE else f"load-{resource}-95"

    def seconds_at(self, resource, level, now):
        """The seconds of the last WINDOW (up to NOW) that RESOURCE was at LEVEL or more."""
        start = now - self.window
        return sum(max(0.0, t - max(t - dt, start)) for t, dt, percent, _ in self.history[resource]
                   if percent >= level and t > start)

    def warning(self, resource, level, now, limit):
        at = [(t, dt, percent) for t, dt, percent, _ in self.history[resource] if percent >= level
              and t > now - self.window]
        weight = sum(dt for _, dt, _ in at) or 1.0
        percent = round(sum(p * dt for _, dt, p in at) / weight, 1)
        seconds = self.seconds_at(resource, level, now)
        values = {"percent": percent, "limit": limit, "peak": self.peaks.get(resource, 0), "seconds": round(seconds),
                  "window": round(self.window), "level": level}
        pressure = [value for t, value in self.pressure if t > now - self.window]
        if resource == "memory" and pressure:
            values["pressure"] = round(sum(pressure) / len(pressure), 1)
        wanted = suggestion(resource, limit, self.peaks.get(resource, 0), self.host_cpus)
        word = WORDS[resource]
        text = (f"{self.name} worked at {percent:.0f} % of its {word} limit ({limit_text(resource, limit)}) for "
                f"{minutes_text(seconds)} of the last {minutes_text(self.window)}"
                + (f"; memory pressure {values['pressure']:g} %" if "pressure" in values else ""))
        if wanted is not None:
            argv = ["limits", self.run, OPTIONS[resource], wanted, *(["--keep"] if self.keep else [])]
            advice = (f"raise its {word} limit: sandbox-ai {' '.join(argv)} ("
                      + ("--keep: its later starts too" if self.keep else "for the rest of the run")
                      + "; you choose the value), or run fewer things at once in it")
        else:
            advice = "no more CPUs to give: run fewer things at once in it, or give its host more CPUs"
            argv = None
        kind = self.kind(resource, level)
        level_word, title = KINDS[kind]
        return {"kind": kind, "level": level_word, "title": title, "run": self.run, "name": self.name,
                "since": int(now - seconds), "values": values, "text": text, "advice": advice, "argv": argv,
                "phone": level >= PHONE}

    def feed(self, sample):
        """(started, ended): the load warnings SAMPLE starts and ends."""
        t, dt = number(sample.get("t")), number(sample.get("dt"))
        if t is None or not dt or dt <= 0:
            return [], []
        found = shares(sample)
        pressure = number(sample.get("psi_mem"))
        if pressure is not None:
            self.pressure.append((t, pressure))
        while self.pressure and self.pressure[0][0] <= t - self.window:
            self.pressure.popleft()
        started, ended = [], []
        for resource in RESOURCES:
            history = self.history[resource]
            while history and history[0][0] <= t - self.window:
                history.popleft()
            before = self.limits.get(resource)
            if resource not in found:
                history.clear()
                self.limits.pop(resource, None)
                self.peaks.pop(resource, None)
                ended += self.end(resource)
                continue
            percent, used, limit = found[resource]
            if before is not None and limit > before:  # raised: what was measured against the old one is over
                history.clear()
                self.peaks.pop(resource, None)
                ended += self.end(resource)
            self.limits[resource] = limit
            self.peaks[resource] = max(self.peaks.get(resource, 0), used)
            history.append((t, dt, percent, used))
            for level in self.levels:
                kind = self.kind(resource, level)
                if kind in self.active:
                    if percent >= level:
                        self.below.pop(kind, None)
                    else:
                        since = self.below.setdefault(kind, t - dt)
                        if t - since >= self.clear:
                            self.below.pop(kind, None)
                            ended.append(self.active.pop(kind))
                    continue
                if self.seconds_at(resource, level, t) >= self.share * self.window:
                    self.active[kind] = made = self.warning(resource, level, t, limit)
                    started.append(made)
        return started, ended

    def end(self, resource):
        """The episodes of RESOURCE ended at once (its limit raised or gone)."""
        gone = []
        for level in self.levels:
            kind = self.kind(resource, level)
            self.below.pop(kind, None)
            if kind in self.active:
                gone.append(self.active.pop(kind))
        return gone

    def shown(self):
        """The active warnings, one per resource: the 95 % one where both are."""
        found = []
        for resource in RESOURCES:
            high, low = self.active.get(self.kind(resource, PHONE)), self.active.get(self.kind(resource, WARN))
            if high or low:
                found.append(high or low)
        return found


KIND = re.compile(r"load-(memory|swap|cpu)(-95)?")


def summary(live):
    """[{"resource", "level" (warning, critical: 95 %), "percent", "limit", "since", "argv", "text", "advice"}] of
    the load warnings in a run's live record LIVE (monitor.live_record's, or its file's data), one per resource in
    RESOURCES' order - what `list --json` ("load"), `session status`, the app and the web show. Values that stay the
    same while the episode lasts (list --watch compares them)."""
    warnings = live.get("warnings") if isinstance(live, dict) else None
    best = {}
    for warning in warnings if isinstance(warnings, list) else []:
        if not isinstance(warning, dict) or not isinstance(warning.get("kind"), str):
            continue
        match = KIND.fullmatch(warning["kind"])
        values = warning.get("values")
        if not match or not isinstance(values, dict):
            continue
        resource, critical = match.group(1), bool(match.group(2))
        percent, limit, since = number(values.get("percent")), number(values.get("limit")), number(warning.get("since"))
        if percent is None or limit is None:
            continue
        if resource in best and best[resource]["level"] == "critical" and not critical:
            continue
        argv = warning.get("argv")
        best[resource] = {"resource": resource, "level": "critical" if critical else "warning", "percent": percent,
                          "limit": limit, "since": int(since) if since is not None else None,
                          "argv": [str(word)[:200] for word in argv[:8]] if isinstance(argv, list)
                          and all(isinstance(word, str) for word in argv) else None,
                          "text": str(warning.get("text") or "")[:600], "advice": str(warning.get("advice") or "")[:600]}
    return [best[resource] for resource in RESOURCES if resource in best]


def marker(load):
    """The words a table shows for LOAD (summary()): "at limit: memory 97 %, CPU 88 %"; "" for none."""
    parts = [f"{WORDS.get(entry.get('resource'), '?')} {number(entry.get('percent')) or 0:.0f} %"
             for entry in load or [] if isinstance(entry, dict)]
    return f"at limit: {', '.join(parts)}" if parts else ""


def fill_limits(counters, start, directory):
    """COUNTERS of `podman stats` (no CPU limit there) with "cpu_lim": what `sandbox-ai limits` set during the run
    (DIRECTORY's limits-live.json, read as data: a number or none), else the start's (START: resource_limits, e.g.
    {"cpus": "2"}); a cgroup's own limit stays. COUNTERS (None stays None)."""
    if not isinstance(counters, dict) or number(counters.get("cpu_lim")):
        return counters
    value = (start or {}).get("cpus")
    if directory is not None:
        with contextlib.suppress(OSError, ValueError, RecursionError, TypeError):
            data = json.loads((Path(directory) / LIMITS_LIVE).read_text()[:4096])
            if isinstance(data, dict) and isinstance(data.get("cpus"), str):
                value = data["cpus"]
    with contextlib.suppress(TypeError, ValueError):
        cpus = float(str(value).strip())
        if math.isfinite(cpus) and 0 < cpus <= 4096:
            counters["cpu_lim"] = cpus
    return counters
