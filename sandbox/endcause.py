#!/usr/bin/env python3
"""Why a sandbox ended: what its launcher knew at its end (exit.json "ended_by"), what the records of the start say
(stopped.json: who stopped it; tmux/ended: the agent's own exit; supervisor-ended.json: a supervisor gone while its
sandbox ran on) and - for several starts that ended within seconds of each other - what this host shows now without
root (its boot time, the user session, memory pressure, whether Podman and DNS answer). Never a guess stated as a
fact: "unknown" with what was seen is an answer.

  CAUSES: agent-exit | signal | oom | memory-guard | network-helper-gone | pod-gone | user-session-ended |
          host-shutdown | stop | unknown

What the launcher records for it: at the run's start its facts in the start's directory (END_FACTS: the boot, its
PID and cgroup, Podman's program); while the sandbox runs its network helper (EndWatch: pasta or slirp4netns, found by
the sandbox's network namespace) and whether it went first; at its end whether its pod was still there, a suspend in
between and Podman changed; on SIGTERM or SIGHUP its last words (LAST_WORDS: the signal, its parent, whether the
system or your user session was stopping) - in ~/.local/state, which a logout keeps. A supervisor the kernel killed
writes nothing: `why` then says what is left (the boot time, its cgroup's memory.events, the kernel's journal where it
is readable without root).

Standard library only.
"""
import contextlib
import os
from pathlib import Path
import re
import signal
import stat
import time

import json
import subprocess
import threading

CAUSES = ("start-failed", "agent-exit", "signal", "oom", "memory-guard", "network-helper-gone", "pod-gone", "user-session-ended",
          "host-shutdown", "stop", "crash", "unknown")
WORDS = {"start-failed": "the start failed", "agent-exit": "the agent ended by itself", "signal": "it was ended by a signal",
         "oom": "the kernel's OOM killer (the sandbox ran out of memory)",
         "memory-guard": "sandbox-ai's memory guard", "network-helper-gone": "its network helper (pasta) was gone",
         "pod-gone": "its pod was removed from outside", "user-session-ended": "your user session ended",
         "host-shutdown": "the machine shut down or restarted", "stop": "it was stopped",
         "crash": "its supervisor crashed", "unknown": "not known"}
HELP = {"start-failed": "fix the cause above, then: sandbox-ai resume {name}",
        "agent-exit": "its last lines say why; continue it with: sandbox-ai resume {name}",
        "signal": "a signal from outside (a shutdown, a logout, kill): continue it with: sandbox-ai resume {name}",
        "oom": "start it with a larger --memory (sandbox-ai resume {name} --memory 16g), or run fewer things at once",
        "memory-guard": "start it with a larger --memory (sandbox-ai resume {name} --memory 16g)",
        "network-helper-gone": "a changed address or default route, a suspend or podman system migrate ends pasta; "
                               "continue it with: sandbox-ai resume {name}",
        "pod-gone": "something removed its pod (podman pod rm, podman system reset): sandbox-ai resume {name}",
        "user-session-ended": "without linger systemd ends your user session at logout, and Podman with it: "
                              "loginctl enable-linger; then sandbox-ai resume {name}",
        "host-shutdown": "it ended with the machine: continue it with: sandbox-ai resume {name}",
        "stop": "sandbox-ai resume {name} starts it again",
        "crash": "a fault of sandbox-ai's supervisor (its crash.log has the traceback: please report it); continue it "
                 "with: sandbox-ai resume {name}",
        "unknown": "its supervisor.log and launcher.log may say more (sandbox-ai logs {name} --supervisor); "
                   "sandbox-ai resume {name} starts it again"}
# The help of an end by a signal its supervisor did not get (cause_at_end: from the sandbox, or aimed at it).
AGENT_SIGNAL_HELP = ("look at the agent's last commands above (sandbox-ai why {name}): a kill, pkill or killall of its "
                     "own - a pattern that matches the agent's command line too, such as pkill -f node - ends it; "
                     "continue it with: sandbox-ai resume {name}")
AGENT_SIGNAL_HELP_NONE = ("no command of the agent's could be read (its transcript is not kept or has none of this "
                          "run): a kill, pkill or killall of its own - a pattern that matches the agent's command "
                          "line too, such as pkill -f node - ends it; continue it with: sandbox-ai resume {name}")
AGENT_SIGNAL_TEXT = "its supervisor got no signal"
LAST_COMMANDS = 5  # the agent's newest shell commands said of such an end (agent_commands)
TRANSCRIPT_TAIL = 2 << 20  # bytes read from the end of each of the agent's newest transcripts
TRANSCRIPTS = 3  # its newest transcripts read
TRANSCRIPT_GLOBS = (".claude/projects/*/*.jsonl",  # Claude Code
                    ".codex/sessions/*/*/*/rollout-*.jsonl")  # Codex
TOGETHER = 5  # seconds: starts that ended within so long of each other ended together
# Ends that are each start's own (its agent exited, you stopped it): never "ended together by a cause outside".
OWN = ("start-failed", "agent-exit", "stop")
# Ends its model provider's answers can explain (provider_help): the agent ended by itself, or nothing else is known.
PROVIDER_ENDS = ("agent-exit", "unknown")
END_FACTS = "run-facts.json"  # the launcher's facts at the run's start (start_facts), in the start's directory
LAST_WORDS = "last-words.json"  # the supervisor's last words at SIGTERM or SIGHUP (last_words), beside it
RECORD_LIMIT = 8192
NETWORK_HELPERS = ("pasta", "pasta.avx2", "slirp4netns")
HELPER_BEFORE = 1.0  # seconds: a network helper gone this long before the sandbox's end went first
SUSPEND_SAID = 30  # seconds asleep during a run that are said


def signal_name(number):
    try:
        return signal.Signals(number).name
    except (ValueError, TypeError):
        return f"signal {number}"


def clock_text(seconds):
    return time.strftime("%H:%M:%S", time.localtime(seconds))


def logout_ends_sandboxes(env=None, linger_dir=Path("/var/lib/systemd/linger"), backend="podman", uid=None):
    """A sentence when a start made over SSH (or from the desktop app: SANDBOX_AI_APP_TAB) on this host ends with the
    login it was made from - linger is off, so systemd stops the user session at the last logout, and rootless Podman
    with it - else None (a start on the machine's own terminal, linger on, no systemd, another backend than Podman -
    bubblewrap's sandbox is the supervisor's own child -, or root: rootful Podman is no part of a user session). The
    supervisor itself is in a session (and a systemd unit) of its own: the connection ending (the app closed, a
    dropped link) does not reach it; this does."""
    env = os.environ if env is None else env
    uid = os.getuid() if uid is None else uid
    if backend != "podman" or uid == 0:
        return None
    ssh = bool(env.get("SSH_CONNECTION") or env.get("SSH_CLIENT"))
    if not (ssh or env.get("SANDBOX_AI_APP_TAB")) or not Path(linger_dir).is_dir():
        return None
    user = env.get("USER") or env.get("LOGNAME") or ""
    if not user:
        with contextlib.suppress(Exception):  # noqa: BLE001 - the name of the uid, as linger names its files
            import pwd
            user = pwd.getpwuid(uid).pw_name
    user = user or str(uid)
    if (Path(linger_dir) / user).exists():
        return None
    if not ssh:
        return ("this start was made from the desktop app on a machine where linger is off: systemd stops your user "
                "session when you log out, and rootless Podman with it, so its sandboxes end then. Once: loginctl "
                f"enable-linger {user}")
    return ("this start was made over SSH on a host where linger is off: systemd stops your user session when your "
            "last login there ends - the app closed, a dropped connection -, and rootless Podman with it, so its "
            f"sandboxes end then. Once, on that host: loginctl enable-linger {user}")


def words_cause(words):
    """(cause, evidence) of the supervisor's last words WORDS (last_words): the system stopping is a shutdown or a
    restart, your user session stopping (or its runtime folder gone) the end of your user session, else a signal."""
    got = f"the supervisor got {words.get('signal') or 'a signal'}"
    if words.get("system") == "stopping":
        return "host-shutdown", f"{got} while the system was stopping (systemctl is-system-running: stopping)"
    if words.get("user") == "stopping":
        return "user-session-ended", f"{got} while your user session ended (systemctl --user is-system-running: " \
                                     "stopping)"
    if words.get("runtime_dir") is False:
        return "user-session-ended", f"{got} while your user session ended (its runtime folder was gone)"
    parent = words.get("parent") if isinstance(words.get("parent"), dict) else {}
    return "signal", got + (f"; its parent: {parent.get('name') or '?'} (PID {parent.get('pid')})" if parent else "")


def notes(facts):
    """What else the launcher saw of the run (FACTS): a suspend in between, Podman's program changed."""
    said = []
    asleep = facts.get("suspended")
    if isinstance(asleep, (int, float)) and asleep >= SUSPEND_SAID:
        said.append(f"the machine was suspended for {round(asleep / 60) or 1} min during the run"
                    if asleep >= 90 else f"the machine was suspended for {int(asleep)} s during the run")
    if facts.get("podman_changed"):
        said.append(f"Podman's program changed during the run ({facts['podman_changed']}): an update")
    return said


def at_end(status, exc=None, oom=0, guard_ended=(), received=None, words=None, facts=None):
    """What the launcher knows at the end of a run ({"ended_by", "evidence"}): STATUS (the agent's exit status as
    Podman or Bubblewrap gave it; None: none), EXC (what ended the launcher: SystemExit(128+N) from a signal),
    OOM (processes the kernel's OOM killer ended in its cgroup during the run: memory.events oom_kill), GUARD_ENDED
    (what the memory guard ended: [{"name", "pid"}]), RECEIVED (the signal the launcher got, if any), WORDS (its last
    words at that signal: last_words), FACTS ({"helper": the network helper and when it went (EndWatch.facts),
    "ended_at", "pod_gone": the pod's name when it was gone at the end, "suspended": seconds asleep, "podman_changed"})."""
    facts = facts if isinstance(facts, dict) else {}
    found = cause_at_end(status, exc, oom, guard_ended, received, words if isinstance(words, dict) else None, facts)
    extra = notes(facts)
    return {**found, "evidence": "; ".join([found["evidence"], *extra])} if extra else found


def cause_at_end(status, exc, oom, guard_ended, received, words, facts):
    code = getattr(exc, "code", None) if isinstance(exc, SystemExit) else None
    if not received and isinstance(code, int) and code > 128 and code - 128 in (signal.SIGTERM, signal.SIGHUP,
                                                                                 signal.SIGINT):
        received = code - 128
    if not received and words and words.get("signal"):
        received = words["signal"]  # (it passed the signal on to its sandbox, whose agent ended by it)
    if received:
        if words:
            cause, evidence = words_cause(words)
            return {"ended_by": cause, "evidence": evidence}
        return {"ended_by": "signal", "evidence": f"the supervisor got {signal_name(received)}"
                if isinstance(received, int) else f"the supervisor got {received}"}
    if isinstance(exc, Exception) and status is None:  # (an error of its own ended the run: named with its place)
        return error_cause(exc)
    if oom:
        return {"ended_by": "oom", "evidence": f"the kernel's OOM killer ended {oom} process{'es' if oom != 1 else ''} "
                                               "in the sandbox (its cgroup's memory.events oom_kill)"}
    if guard_ended and status not in (0, None):
        entry = list(guard_ended)[-1]
        return {"ended_by": "memory-guard", "evidence": f"sandbox-ai's memory guard ended {entry.get('name')} "
                                                        f"(PID {entry.get('pid')}) with memory nearly full"}
    if facts.get("pod_gone"):
        return {"ended_by": "pod-gone", "evidence": f"its pod {facts['pod_gone']} was gone when the sandbox ended "
                                                    "(removed from outside: podman pod rm, podman system reset or "
                                                    "migrate)"}
    helper = facts.get("helper") if isinstance(facts.get("helper"), dict) else {}
    gone, ended = helper.get("gone_at"), facts.get("ended_at")
    if isinstance(gone, (int, float)) and isinstance(ended, (int, float)) and ended - gone >= HELPER_BEFORE:
        return {"ended_by": "network-helper-gone",
                "evidence": f"its network helper {helper.get('name')} (PID {helper.get('pid')}) ended at "
                            f"{clock_text(gone)}, {round(ended - gone)} s before the sandbox did: without it the "
                            "sandbox had no network"}
    if isinstance(status, int) and not isinstance(status, bool):
        if status == 125:
            return {"ended_by": "unknown", "evidence": "Podman ended with exit status 125 (Podman's own failure, not "
                                                       "the agent's)"}
        if status in (126, 127):  # (Podman's for a command it could not run - and a shell's, an agent's task's too)
            return {"ended_by": "unknown", "evidence": f"Podman or the program in the sandbox ended with exit status "
                                                       f"{status} (" + ("a program that could not be run" if status ==
                                                                        126 else "a program that was not found") + ")"}
        if status > 128 and status - 128 < 65 or status < 0:
            number = status - 128 if status > 0 else -status
            return {"ended_by": "signal", "evidence": f"the sandbox's agent was ended by {signal_name(number)} (exit "
                                                      f"status {status}); {AGENT_SIGNAL_TEXT}, so most likely neither "
                                                      "sandbox-ai's stop nor the host's shutdown or logout sent it (a "
                                                      "shutdown can end both at once): a process in the sandbox did "
                                                      "(the agent's own kill, pkill or killall) or a program aimed at "
                                                      "it (podman stop or kill); from whom exactly is not known"
                                                      + (" (no OOM kill was counted)" if number == 9 else "")}
        return {"ended_by": "agent-exit", "evidence": f"the agent exited with status {status}"}
    return {"ended_by": "unknown", "evidence": "the launcher ended without the agent's exit status"}


def error_cause(exc):
    """{"ended_by", "evidence"} of the error EXC that ended a run's supervisor: its terminal gone (EIO: the window
    closed) is a signal's kind of end; sandbox-ai's own refusal (a ValueError) is said in its words; any other is a
    crash of its own, named with its file:line."""
    import errno
    import traceback
    frames = traceback.extract_tb(exc.__traceback__) if exc.__traceback__ is not None else []
    where = f" at {Path(frames[-1].filename).name}:{frames[-1].lineno} in {frames[-1].name}" if frames else ""
    if isinstance(exc, OSError) and exc.errno == errno.EIO:
        return {"ended_by": "signal", "evidence": "its terminal went away (input/output error: the window closed or the "
                                                  "connection dropped) and the run ended with it"}
    if type(exc) is ValueError:  # (sandbox-ai's own refusal: its words, no fault of its code)
        said = "".join(c if c.isprintable() else " " for c in str(exc).strip().split("\n")[0])[:300]
        return {"ended_by": "unknown", "evidence": f"its supervisor ended by its refusal: {said}{where}"}
    text = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
    text = "".join(c if c.isprintable() else " " for c in text)[:300]
    return {"ended_by": "crash", "evidence": f"its supervisor ended by an error: {text}{where}"}


def explain(exit_record=None, stop=None, tmux=None, supervisor_end=None, alive=None, facts=None, words=None,
            boot=None, look=None, start_error=None):
    """{"ended_by", "evidence", "by"?} of a start's last run from its records: START_ERROR (its last start failed)
    first, STOP (stopped.json "by": who stopped it) - a stop is no failure -, then what the launcher recorded at the end (exit.json "ended_by", when it is this
    run's), its supervisor's last words (LAST_WORDS: the clean-up after them was cut short), then a supervisor that
    ended while its sandbox ran on (supervisor-ended.json), then the agent's own exit (tmux/ended: the sandbox's own
    word - with this run's FACTS and no end recorded by its launcher the host's evidence comes first), else unknown
    with what was seen. ALIVE: False when nothing of it runs any more. FACTS: the run's facts at its start (END_FACTS:
    which run, its boot, its supervisor's PID and cgroup); BOOT: this host's boot time now; LOOK(FACTS): what the host
    still shows of a supervisor that ended without a word ({"cgroup_oom": (cgroup, kills), "journal": lines or None
    (not readable)}), asked only then. START_ERROR: the message that ended its last start (sessions.start_error): the
    start failed, and that is the cause - before everything its records say of how its supervisor ended."""
    if isinstance(start_error, str) and start_error.strip():  # (a launch removes it: it belongs to the last start)
        return {"ended_by": "start-failed", "evidence": start_error.strip().splitlines()[0][:300]}
    if stop:
        return {"ended_by": "stop", "evidence": f"stopped by {stop}", "by": stop}
    facts = facts if isinstance(facts, dict) else {}
    record = exit_record if isinstance(exit_record, dict) else {}
    if facts.get("run") and record.get("run") and record.get("run") != facts.get("run"):
        record = {}  # the run before's end: not this one's
    if record.get("ended_by") in CAUSES and record.get("ended_by") != "unknown":
        return {"ended_by": record["ended_by"], "evidence": str(record.get("evidence") or WORDS[record["ended_by"]])}
    if isinstance(words, dict) and words.get("signal") and (not facts.get("run") or words.get("run") == facts["run"]):
        cause, evidence = words_cause(words)
        return {"ended_by": cause, "evidence": evidence + " (its last words; the end after them was not recorded)"}
    if isinstance(supervisor_end, dict) and supervisor_end.get("why"):
        return {"ended_by": "unknown", "evidence": f"its supervisor ended while its sandbox ran on: "
                                                   f"{supervisor_end.get('why')}"}
    if isinstance(tmux, dict) and tmux.get("status") is not None:
        after = f" after {tmux['seconds']} s" if tmux.get("seconds") is not None else ""
        if facts.get("run") and not record:
            # Its launcher recorded no end of this run: tmux/ended is written inside the sandbox (the agent can write
            # it), so what the host shows comes first and the sandbox's record is named as its own word.
            found = silent_end(facts, boot, look)
            return {**found, "evidence": "; ".join([found["evidence"],
                f"the sandbox's own record says the agent exited with status {tmux['status']}{after} (written "
                "inside the sandbox: its word, not the host's)"])}
        # (the status is written in a folder the agent writes: said as the sandbox's word - security check 2026-12-13, R2)
        return {"ended_by": "agent-exit", "evidence": f"the agent exited with status {tmux['status']}{after} (the "
                                                      "sandbox's word: the agent can write that status itself)"}
    if record.get("ended_by") == "unknown" and record.get("evidence"):
        return {"ended_by": "unknown", "evidence": str(record["evidence"])}
    status = record.get("status")
    if isinstance(status, int) and not isinstance(status, bool):
        if status > 128:
            return {"ended_by": "signal", "evidence": f"exit status {status} ({signal_name(status - 128)}); from whom "
                                                      "is not known"}
        if status in (125, 126, 127):  # (only the status kept: what it means, as cause_at_end says it at the end)
            return {"ended_by": "unknown", "evidence": f"exit status {status}: " + {
                125: "Podman's own failure, not the agent's",
                126: "a program that could not be run (Podman's, or a shell's in the sandbox: found but not "
                     "executable - its file or folder lost the right to run it, or it was replaced while it ran)",
                127: "a program that was not found (Podman's, or a shell's in the sandbox)"}[status]
                + "; nothing recorded which"}
        return {"ended_by": "unknown", "evidence": f"exit status {status}; nothing recorded why"}
    if not facts.get("run"):
        return {"ended_by": "unknown", "evidence": "nothing was recorded of its end"}
    return silent_end(facts, boot, look)


# The checks of a supervisor's end nobody recorded (lifesigns.diagnose's findings): which one names the cause first -
# a crash before a kill, the kill before what only took part in it (its unit's end, OOM kills counted in its cgroup).
PROVEN_ORDER = ("crash-log", "coredump", "mac-crash-report", "kernel-oom", "oom-daemons", "mac-memorystatus",
                "own-kills", "logout", "unit", "cgroup-oom")


def proven(findings):
    """The finding of FINDINGS that names the cause (PROVEN_ORDER), or None."""
    found = [item for item in findings if isinstance(item, dict) and item.get("state") == "found" and item.get("cause")]
    found.sort(key=lambda item: PROVEN_ORDER.index(item["check"]) if item.get("check") in PROVEN_ORDER else 99)
    return found[0] if found else None


def legacy_findings(facts, seen):
    """SEEN's keys of before 0.2.91 (cgroup_oom, unit_gone, journal: lines or None) as findings."""
    found = []
    if seen.get("cgroup_oom"):
        cgroup, kills = seen["cgroup_oom"]
        if kills:
            found.append({"check": "cgroup-oom", "state": "found", "cause": "oom",
                          "text": f"its supervisor's cgroup {cgroup} counts {kills} OOM kills (memory.events)"})
    if isinstance(seen.get("unit_gone"), str):  # (the unit its supervisor ran in is gone: unit_end says whose)
        found.append({"check": "unit", "state": "found", "cause": "signal", "text": unit_end(facts, seen["unit_gone"])[1]})
    if "journal" in seen and not isinstance(seen.get("journal"), str):
        lines = seen["journal"]
        found += ([{"check": "kernel-oom", "state": "found", "cause": "oom", "text": f"the kernel's journal: {line}"}
                   for line in lines] if lines else
                  [{"check": "kernel-oom", "state": "unreadable", "text": "the kernel's OOM killer"}] if lines is None
                  else [{"check": "kernel-oom", "state": "none", "text": "the kernel's OOM killer"}])
    return found


def silent_end(facts, boot, look):
    """{"ended_by", "evidence", "cause_text", "alive_text", "findings", ...} of a run (FACTS) whose end nobody
    recorded: a boot after its start, else a supervisor that ended without a word - what proves how (LOOK(FACTS):
    lifesigns.diagnose's {"findings", "alive_text", "journal", "user"}), or that the cause was not found with every
    check that ruled one out and what could not be checked; then when it was last seen alive (its heartbeat)."""
    started, booted = facts.get("started"), facts.get("boot")
    seen = look(facts) if callable(look) else None
    seen = seen if isinstance(seen, dict) else {}
    alive = seen.get("alive_text") if isinstance(seen.get("alive_text"), str) else None
    if isinstance(boot, (int, float)) and (isinstance(booted, (int, float)) and boot > booted + 1
                                           or isinstance(started, (int, float)) and boot > started):
        text = (f"no end was recorded; the machine booted at "
                f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(boot))} after the run started (a restart, a power "
                "loss or a crash: nothing could be written)")
        return {"ended_by": "unknown", "evidence": "; ".join(part for part in (text, alive) if part),
                "cause_text": text, "alive_text": alive, "findings": []}
    findings = [item for item in seen.get("findings") or [] if isinstance(item, dict)] if "findings" in seen else \
        legacy_findings(facts, seen)
    head = f"its supervisor (PID {facts.get('pid')}) ended without a word"
    top = proven(findings)
    context = list(dict.fromkeys(item["text"] for item in findings if item.get("state") == "found"
                                 and item is not top))
    if top is not None:
        cause = f"{head}: {top['text']}"
    elif findings:
        ruled = list(dict.fromkeys(item["text"] for item in findings if item.get("state") == "none"))
        cause = f"{head}: the cause was not found" + (f" - ruled out: {', '.join(ruled)}" if ruled else "")
    else:
        cause = f"{head}: what ended it was not looked for here"
    unreadable = list(dict.fromkeys(item["text"] for item in findings if item.get("state") == "unreadable"))
    if top is None and unreadable:
        user = seen.get("user") or "you"
        why_not = (f"the system journal is not readable for {user} (not in the group systemd-journal)"
                   if seen.get("journal") == "own" else "the journal keeps nothing of that time"
                   if seen.get("journal") == "empty" else "its log could not be read")
        cause += f"; not checked: {', '.join(unreadable)} ({why_not})"
    if context:
        cause += "; also: " + "; ".join(context)
    return {"ended_by": top["cause"] if top is not None and top["cause"] in CAUSES else "unknown",
            "evidence": "; ".join(part for part in (cause, alive) if part), "cause_text": cause, "alive_text": alive,
            "findings": findings, **({"journal": seen["journal"]} if seen.get("journal") else {}),
            **({"user": seen["user"]} if seen.get("user") else {}),
            **({"journal_unreadable": True} if top is None and unreadable and seen.get("journal") == "own" else {})}


def without_end(facts, boot, look):
    """The parts of silent_end's evidence (before 0.2.91 its own lines)."""
    return silent_end(facts, boot, look)["evidence"].split("; ")


# --- records in the start's directory ------------------------------------------------------------------------------

def write_record(directory, name, entry):
    """ENTRY as the JSON file NAME in DIRECTORY (a start's: ~/.local/state, which a logout keeps), never through a
    link, all or nothing; True if written. Never raises."""
    if not directory:
        return False
    path = Path(directory) / name
    temporary = path.with_name(f".{name}.{os.getpid()}-{os.urandom(4).hex()}")
    try:
        if not Path(directory).is_dir() or Path(directory).is_symlink():
            return False
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(json.dumps(entry))
        os.replace(temporary, path)
        return True
    except (OSError, ValueError, TypeError):
        try:
            os.unlink(temporary)
        except OSError:
            pass
        return False


def read_record(directory, name, run=None):
    """The JSON object NAME in DIRECTORY (write_record), or None: read without following a link, at most RECORD_LIMIT
    bytes. RUN: only a record of that run."""
    if not directory:
        return None
    try:
        fd = os.open(Path(directory) / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except (OSError, ValueError):
        return None
    try:
        raw = os.read(fd, RECORD_LIMIT)
    except OSError:
        return None
    finally:
        os.close(fd)
    try:
        found = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(found, dict) or run is not None and found.get("run") != run:
        return None
    return found


def own_cgroup(proc=Path("/proc"), pid="self"):
    """The cgroup (v2) of PID, as /proc/PID/cgroup names it ("/user.slice/..."), or None."""
    try:
        for line in (Path(proc) / str(pid) / "cgroup").read_text().splitlines():
            if line.startswith("0::"):
                return line[3:] or None
    except OSError:
        pass
    return None


def sleep_base():
    """CLOCK_BOOTTIME - CLOCK_MONOTONIC (Linux): grows by the time the machine slept; None elsewhere."""
    boottime = getattr(time, "CLOCK_BOOTTIME", None)
    if boottime is None:
        return None
    try:
        return time.clock_gettime(boottime) - time.monotonic()
    except OSError:
        return None


def program_stamp(path):
    """[PATH, its mtime] of a program (Podman's), or None."""
    try:
        return [str(path), os.stat(path).st_mtime] if path else None
    except OSError:
        return None


SUPERVISOR_UNIT = re.compile(r"sandbox-ai-supervisor-[A-Za-z0-9][A-Za-z0-9_.-]{0,80}\.scope")  # (liveness.py's)
CGROUP_PATH = re.compile(r"/[A-Za-z0-9_.@:\\/-]{0,500}")


def start_facts(run, program=None, proc=Path("/proc"), environ=None):
    """The facts of the run RUN at its start (END_FACTS): when, this host's boot, the supervisor's PID and cgroup,
    the time asleep so far (sleep_base), PROGRAM's (Podman's) stamp, the supervisor's own systemd unit (its start's
    SANDBOX_AI_SUPERVISOR_UNIT: only RUN's own, sandbox-ai-supervisor-RUN.scope, else None) and the cgroup of what
    started it (SANDBOX_AI_STARTER_CGROUP: the app's, a terminal's, an SSH login's unit)."""
    environ = os.environ if environ is None else environ
    unit = environ.get("SANDBOX_AI_SUPERVISOR_UNIT")
    starter = environ.get("SANDBOX_AI_STARTER_CGROUP")
    return {"run": run, "started": time.time(), "boot": boot_time(proc), "pid": os.getpid(),
            "cgroup": own_cgroup(proc), "sleep_base": sleep_base(), "program": program_stamp(program),
            "uid": os.getuid(), "pgid": os.getpgrp(), "sid": os.getsid(0),
            "unit": unit if unit == f"sandbox-ai-supervisor-{run}.scope" and SUPERVISOR_UNIT.fullmatch(unit) else None,
            "starter_cgroup": starter if isinstance(starter, str) and CGROUP_PATH.fullmatch(starter) and
            ".." not in starter.split("/") else None}


def unit_end(facts, gone):
    """Whose systemd unit GONE is (the unit of the supervisor's cgroup, gone now: every process in it ended) for a run
    of FACTS (start_facts), and what that means: ("own", words) - its own unit, which ends only when it is stopped
    itself (systemctl stop or kill of it, systemd-oomd) or with your user manager (a logout without linger) -, or
    ("starter", words): the unit of what started it (the app's, a terminal window's, an SSH login's, the web
    service's), which took the supervisor with it (a start without a unit of its own: no systemd manager answered,
    or one of a version before 0.2.91)."""
    facts = facts if isinstance(facts, dict) else {}
    unit = facts.get("unit")
    if isinstance(unit, str) and unit == gone:
        manager = "" if facts.get("uid") == 0 else "--user "
        return "own", (f"its own unit {unit} was stopped as a whole: systemctl {manager}stop or kill of it, "
                       "systemd-oomd, or your user manager ending (a logout without linger: loginctl enable-linger)")
    starter = facts.get("starter_cgroup")
    named = starter.rstrip("/").rsplit("/", 1)[-1] if isinstance(starter, str) and starter.strip("/") else gone
    return "starter", (f"the unit it was started from ({named or gone}) ended and took it with it: closing that app "
                       "or terminal, a logout, systemd-oomd, a restart of that service")


def end_facts(facts, ended_at=None):
    """What changed since the start's FACTS (start_facts) at the run's end: seconds asleep, Podman's program."""
    found = {"ended_at": time.time() if ended_at is None else ended_at}
    now, then = sleep_base(), facts.get("sleep_base") if isinstance(facts, dict) else None
    if isinstance(now, float) and isinstance(then, (int, float)) and now - then > 0:
        found["suspended"] = round(now - then)
    stamp = facts.get("program") if isinstance(facts, dict) else None
    if isinstance(stamp, list) and len(stamp) == 2:
        current = program_stamp(stamp[0])
        if current is not None and current[1] != stamp[1]:
            found["podman_changed"] = f"{stamp[0]} at {time.strftime('%H:%M', time.localtime(current[1]))}"
    return found


def process_name(pid, proc=Path("/proc")):
    try:
        return (Path(proc) / str(pid) / "comm").read_text().strip() or None
    except (OSError, ValueError):
        return None


def user_session_state(runner=subprocess.run):
    """{"system", "user"}: what `systemctl is-system-running` and `systemctl --user is-system-running` answer
    ("running", "degraded", "stopping", ...; None: no answer - no systemd, macOS)."""
    found = {}
    for key, command in (("system", ["systemctl", "is-system-running"]),
                         ("user", ["systemctl", "--user", "is-system-running"])):
        try:
            done = runner(command, capture_output=True, text=True, timeout=2, stdin=subprocess.DEVNULL)
            answer = (done.stdout or "").strip().splitlines()
            found[key] = answer[0][:40] if answer and answer[0].isalpha() else None
        except (OSError, subprocess.SubprocessError, ValueError):
            found[key] = None
    return found


def last_words(signum, run, directory, parent=None, proc=Path("/proc"), runtime_dir=None, runner=subprocess.run):
    """The supervisor got SIGNUM: what it can still tell (its parent, whether the system or your user session is
    stopping, whether the session's runtime folder RUNTIME_DIR - there at the run's start - still is) into LAST_WORDS
    in DIRECTORY - once per RUN, the first word wins - and as one line, which it returns (its supervisor.log has it
    too). RUNTIME_DIR None: not judged (there was none at the start)."""
    parent = os.getppid() if parent is None else parent
    runtime = runtime_dir
    state = user_session_state(runner)
    words = {"run": run, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "signal": signal_name(signum),
             "parent": {"pid": parent, "name": process_name(parent, proc)}, **state,
             "runtime_dir": os.path.isdir(runtime) if runtime else None}
    if read_record(directory, LAST_WORDS, run=run) is None:
        write_record(directory, LAST_WORDS, words)
    told = [f"its parent: {words['parent']['name'] or '?'}, PID {parent}"]
    if state.get("system"):
        told.append(f"the system: {state['system']}")
    if state.get("user"):
        told.append(f"your user session: {state['user']}")
    if words["runtime_dir"] is False:
        told.append(f"your user session's runtime folder {runtime} is gone")
    return f"the supervisor got {words['signal']} ({'; '.join(told)})"


# --- the network helper: pasta (Podman) or slirp4netns (Bubblewrap) -------------------------------------------------

def stat_start(pid, proc=Path("/proc")):
    """The start time of PID (/proc/PID/stat field 22), or None: a PID given out again has another."""
    try:
        text = (Path(proc) / str(pid) / "stat").read_text()
        return int(text.rpartition(")")[2].split()[19])
    except (OSError, ValueError, IndexError):
        return None


def network_helper(pid, proc=Path("/proc")):
    """{"name", "pid", "start"} of the network helper (NETWORK_HELPERS) of the sandbox whose process PID is: the
    helper of this user that holds PID's network namespace open (pasta and slirp4netns do), or None."""
    try:
        netns = os.readlink(Path(proc) / str(pid) / "ns" / "net")
    except (OSError, ValueError):
        return None
    try:
        candidates = [entry for entry in os.listdir(proc) if entry.isdigit()]
    except OSError:
        return None
    for entry in candidates:
        if process_name(entry, proc) not in NETWORK_HELPERS:
            continue
        try:
            if os.stat(Path(proc) / entry / "comm").st_uid != os.getuid():
                continue
            held = os.listdir(Path(proc) / entry / "fd")
        except OSError:
            continue
        for fd in held:
            try:
                if os.readlink(Path(proc) / entry / "fd" / fd) == netns:
                    return {"name": process_name(entry, proc), "pid": int(entry), "start": stat_start(entry, proc)}
            except OSError:
                continue
    return None


# Looks at the processes for the network helper once the sandbox's PID is known: the helper holds the sandbox's network
# namespace before its first process runs, so one not found by then never comes (rootful Podman's netavark, a network
# of its own) - each look read every process's name, every 2 s for the whole run.
HELPER_LOOKS = 5


class EndWatch:
    """While a sandbox runs: its network helper, and when it went (a helper gone before the sandbox is why it lost
    its network: pasta's end leaves the sandbox running, without a way out - its agent's requests time out or are
    refused). LOCATE() gives a PID of the sandbox (None while it starts); HELPER() the helper's PID when the launcher
    started it itself (slirp4netns); GONE(line) is told once when it went. A stat every INTERVAL seconds; no helper
    found in LOOKS looks with the sandbox's PID: none is watched."""

    def __init__(self, locate, helper=None, interval=2.0, delay=2.0, proc=Path("/proc"), clock=time.time, gone=None,
                 looks=HELPER_LOOKS):
        self.locate, self.given, self.interval, self.delay, self.proc, self.clock, self.gone = \
            locate, helper, interval, delay, Path(proc), clock, gone
        self.helper, self.helper_gone, self.stopping, self.thread = None, None, threading.Event(), None
        self.looks, self.missed = looks, 0  # (looks with the sandbox's PID that found no helper: LOOKS, then none)

    def check(self):
        if self.helper is None:
            given = self.given() if callable(self.given) else None
            if given:
                name = process_name(given, self.proc)
                self.helper = {"name": name or "slirp4netns", "pid": int(given), "start": stat_start(given, self.proc)}
                return
            pid = self.locate()
            self.helper = network_helper(pid, self.proc) if pid else None
            if pid and self.helper is None:
                self.missed += 1
            return
        if self.helper_gone is None and (process_name(self.helper["pid"], self.proc) not in NETWORK_HELPERS
                                         or stat_start(self.helper["pid"], self.proc) != self.helper["start"]):
            self.helper_gone = self.clock()
            if self.gone is not None:  # (said at once: the sandbox runs on without a network)
                self.gone(f"its network helper {self.helper['name']} (PID {self.helper['pid']}) ended at "
                          f"{clock_text(self.helper_gone)}: the sandbox has no network from now on; stop it and "
                          "resume it")

    def watch_end(self):
        if self.stopping.wait(self.delay):
            return
        while not self.stopping.is_set() and self.helper_gone is None and self.missed < self.looks:
            try:
                self.check()
            except Exception:  # noqa: BLE001 - a watch that fails says nothing, it never guesses
                return
            self.stopping.wait(self.interval)

    def start(self):
        self.thread = threading.Thread(target=self.watch_end, daemon=True, name="end-watch")
        self.thread.start()
        return self

    def stop(self):
        self.stopping.set()

    def facts(self, ended_at=None):
        """{"helper": {"name", "pid", "gone_at"}} once a helper was found, else {}."""
        if self.helper is None:
            return {}
        return {"helper": {"name": self.helper["name"], "pid": self.helper["pid"], "gone_at": self.helper_gone},
                **({"ended_at": ended_at} if ended_at is not None else {})}


# --- what a host still shows of a supervisor that ended without a word ------------------------------------------------

def cgroup_oom_kills(cgroup, root=Path("/sys/fs/cgroup")):
    """oom_kill of CGROUP's memory.events (the kernel's OOM kills in it so far), or None (the cgroup is gone)."""
    if not isinstance(cgroup, str) or ".." in cgroup.split("/"):
        return None
    try:
        for line in (Path(root) / cgroup.lstrip("/") / "memory.events").read_text().splitlines():
            if line.startswith("oom_kill "):
                return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return None


def unit_gone(cgroup, root=Path("/sys/fs/cgroup")):
    """The name of the systemd unit (a .scope or .service) of CGROUP when that cgroup is gone - every process in it
    has ended, so it was stopped as a whole (or emptied) - else None (it is still there, not a unit, no cgroup v2)."""
    if not isinstance(cgroup, str) or ".." in cgroup.split("/") or not cgroup.strip("/"):
        return None
    unit = cgroup.rstrip("/").rsplit("/", 1)[-1]
    if not unit.endswith((".scope", ".service")) or not (Path(root) / "cgroup.controllers").exists():
        return None
    return None if (Path(root) / cgroup.lstrip("/")).exists() else unit


JOURNAL_UNREADABLE = re.compile(r"No journal files were opened|insufficient permissions|not seeing messages from "
                                r"other users|permission denied", re.I)
JOURNAL_TIMEOUT = 10  # seconds `sandbox-ai why` waits for journalctl (never asked by a listing: look_host JOURNAL)


def journal_kills(pid, since, runner=subprocess.run, timeout=JOURNAL_TIMEOUT):
    """The kernel's journal lines since SINCE (seconds) that name the OOM kill of PID; None when the journal cannot be
    read (without root and the journal's groups: journalctl then says so - its hint, kept by asking without -q - and
    ends with 0 and no line, which is no "read, no OOM kill"), or there is no journalctl."""
    try:
        done = runner(["journalctl", "-k", "--no-pager", "-o", "short-iso", "-S", f"@{int(since)}", "-n", "5000"],
                      capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return None
    out = done.stdout or ""
    if done.returncode != 0 or JOURNAL_UNREADABLE.search(f"{done.stderr or ''}\n{out}"):
        return None
    return [line.strip()[:300] for line in out.splitlines() if f"Killed process {pid} " in line
            or f"Killed process {pid}(" in line][-3:]


def help_for(found, name, commands=True):
    """The help of the end FOUND ({"ended_by", "evidence"}) of the start NAME: HELP's, but for a signal its supervisor
    did not get (from the sandbox, or aimed at it) where to look for who sent it."""
    if found.get("ended_by") == "signal" and AGENT_SIGNAL_TEXT in str(found.get("evidence") or ""):
        return (AGENT_SIGNAL_HELP if commands else AGENT_SIGNAL_HELP_NONE).format(name=name)
    return HELP.get(found.get("ended_by"), HELP["unknown"]).format(name=name)


def stamp_seconds(stamp):
    """The time of an ISO stamp with or without its fraction and zone (2026-12-03T09:25:59.123Z), or None."""
    text = str(stamp or "").strip()
    match = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?(Z|[+-]\d\d:?\d\d)?", text)
    if not match:
        return None
    seconds = seconds_of(match.group(1) + "Z")
    zone = match.group(2)
    if seconds is None or not zone or zone == "Z":
        return seconds
    sign = 1 if zone[0] == "+" else -1
    digits = zone[1:].replace(":", "")
    return seconds - sign * (int(digits[:2]) * 3600 + int(digits[2:]) * 60)


def transcript_files(home, newest=TRANSCRIPTS):
    """The agent's newest transcripts below HOME (TRANSCRIPT_GLOBS), newest first: regular files, never a link."""
    found = []
    try:
        base = Path(home).resolve()
    except (OSError, RuntimeError):
        return []
    for pattern in TRANSCRIPT_GLOBS:
        with contextlib.suppress(OSError, ValueError, RuntimeError):
            for path in Path(home).glob(pattern):
                with contextlib.suppress(OSError, ValueError, RuntimeError):
                    info = path.lstat()
                    # (a folder of the agent's that is a link to elsewhere would show other files of this host)
                    if stat.S_ISREG(info.st_mode) and path.resolve().is_relative_to(base):
                        found.append((info.st_mtime, str(path)))
    return [Path(path) for _, path in sorted(found, reverse=True)[:newest]]


def transcript_tail(path, limit=TRANSCRIPT_TAIL):
    """The whole lines of the last LIMIT bytes of PATH (opened without following a link), [] when it cannot be read."""
    try:  # (O_NONBLOCK: a FIFO put in its place must not block the launcher's end)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        return []
    try:
        info = os.fstat(fd)  # (before Python wraps it, which refuses a folder: class review R2C-8)
        if not stat.S_ISREG(info.st_mode):
            os.close(fd)
            return []
        with os.fdopen(fd, "rb") as stream:
            size = info.st_size
            stream.seek(max(0, size - limit))
            data = stream.read(limit)
    except OSError:
        return []
    lines = data.split(b"\n")
    return lines[1:] if size > limit else lines


def shell_command(value):
    """A shell command as one string: a list (["bash", "-lc", "CMD"]: CMD; else joined) or a string, else None."""
    if isinstance(value, list) and all(isinstance(part, str) for part in value) and value:
        if len(value) == 3 and value[0].rsplit("/", 1)[-1] in ("bash", "sh", "zsh") and value[1] in ("-lc", "-c"):
            return value[2]
        return " ".join(value)
    return value if isinstance(value, str) else None


def line_commands(line):
    """[(stamp, command)] of one transcript LINE: Claude Code's tool_use with a "command" (Bash), Codex's
    function_call/custom_tool_call/local_shell_call with "command" or "cmd"."""
    try:
        message = json.loads(line)
    except (ValueError, RecursionError):
        return []
    if not isinstance(message, dict):
        return []
    stamp, found = message.get("timestamp"), []
    inner = message.get("message")
    if message.get("type") == "assistant" and isinstance(inner, dict) and isinstance(inner.get("content"), list):
        for item in inner["content"]:
            if isinstance(item, dict) and item.get("type") == "tool_use" and isinstance(item.get("input"), dict):
                command = shell_command(item["input"].get("command"))
                if command:
                    found.append((stamp, command))
    payload = message.get("payload")
    if isinstance(payload, dict) and payload.get("type") in ("function_call", "custom_tool_call", "local_shell_call"):
        arguments = payload.get("arguments", payload.get("input", payload.get("action")))
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except (ValueError, RecursionError):
                arguments = None
        if isinstance(arguments, dict):
            command = shell_command(arguments.get("command", arguments.get("cmd")))
            if command:
                found.append((stamp, command))
    return found


def agent_commands(home, since=None, limit=LAST_COMMANDS, width=300):
    """The agent's newest shell commands from its transcripts below HOME (its kept HOME: Claude Code's, Codex's),
    [{"at", "command"}] in time order, the newest LIMIT of them, none from before SINCE (seconds); each command on one
    line, at most WIDTH characters (a caller that masks secrets asks for more and cuts after: a secret cut in two is no
    longer found). "at" is the stamp when it is an ISO time, else "". What the human reads to find what ended the agent (a kill of its own)."""
    found = []
    for path in transcript_files(home):
        for line in transcript_tail(path):
            if b"command" not in line and b"cmd" not in line:  # (Codex's arguments are a JSON text: \"cmd\")
                continue
            for stamp, command in line_commands(line):
                when = stamp_seconds(stamp)
                if since is not None and (when is None or when < since - 1):  # (stamps of whole seconds)
                    continue
                found.append((when or 0, str(stamp).strip()[:40] if when is not None else "",
                              " ".join(command.split())[:width]))
    found.sort(key=lambda row: row[0])
    return [{"at": stamp, "command": command} for _, stamp, command in found[-limit:]] if limit else []


def seconds_of(stamp):
    """The time of an ISO stamp (2026-11-27T16:00:31Z), or None."""
    try:  # (timegm: the stamp is UTC; mktime less time.timezone is an hour off in a zone's summer time)
        import calendar  # (here: the light commands that read endcause load no calendar module)
        return float(calendar.timegm(time.strptime(str(stamp), "%Y-%m-%dT%H:%M:%SZ")))
    except (ValueError, TypeError, OverflowError):
        return None


def together(ended, window=TOGETHER):
    """Groups of ENDED ([(name, ISO time)]) whose ends lie within WINDOW seconds of each other, two or more each,
    oldest first: [[(name, time), ...]]."""
    rows = sorted(((name, seconds_of(stamp), stamp) for name, stamp in ended if seconds_of(stamp) is not None),
                  key=lambda row: row[1])
    groups, current = [], []
    for row in rows:
        if current and row[1] - current[-1][1] > window:
            if len(current) > 1:
                groups.append(current)
            current = []
        current.append(row)
    if len(current) > 1:
        groups.append(current)
    return [[(name, stamp) for name, _, stamp in group] for group in groups]


def boot_time(proc=Path("/proc")):
    """When this host started (/proc/stat btime), seconds since the epoch, or None."""
    try:
        for line in (Path(proc) / "stat").read_text().splitlines():
            if line.startswith("btime "):
                return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return None


def memory_pressure(proc=Path("/proc")):
    """The share of the last 300 s some task waited for memory (/proc/pressure/memory "some avg300"), or None."""
    try:
        first = (Path(proc) / "pressure" / "memory").read_text().splitlines()[0]
        return float(dict(part.split("=", 1) for part in first.split()[1:]).get("avg300"))
    except (OSError, ValueError, IndexError, TypeError):
        return None


def host_evidence(ended_at, proc=Path("/proc"), runtime_dir=None, podman_answers=None, dns_answers=None):
    """What this host shows now without root, for starts that ended together at ENDED_AT (seconds): lines, each a
    fact with where it was read; a check that cannot be made is said so. PODMAN_ANSWERS, DNS_ANSWERS: () -> bool or
    None (not asked)."""
    lines = []
    boot = boot_time(proc)
    if boot is not None and ended_at is not None:
        if boot > ended_at - 60:
            lines.append(f"this host started at {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(boot))}, after "
                         "they ended: a reboot or a power loss (/proc/stat)")
        else:
            lines.append(f"this host runs since {time.strftime('%Y-%m-%d %H:%M', time.localtime(boot))}: no reboot "
                         "in between (/proc/stat)")
    runtime = runtime_dir or os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    try:
        made = os.stat(runtime).st_mtime if os.path.isdir(runtime) else None
    except OSError:
        made = None
    if made is None:
        lines.append(f"your user session's runtime folder {runtime} is not there: no user session now (without "
                     "linger, systemd ends it - and Podman with it - when you log out)")
    linger = Path("/var/lib/systemd/linger") / (os.environ.get("USER") or str(os.getuid()))
    if Path("/var/lib/systemd/linger").is_dir():
        lines.append("linger is on for you (systemd keeps your user session)" if linger.exists() else
                     "linger is off: systemd ends your user session, and Podman's processes with it, when your last "
                     "login ends (loginctl enable-linger)")
    pressure = memory_pressure(proc)
    if pressure is not None:
        lines.append(f"memory pressure now: {pressure:.1f} % of the last 5 minutes waited for memory "
                     "(/proc/pressure/memory)")
    for what, check in (("Podman", podman_answers), ("DNS", dns_answers)):
        if check is None:
            continue
        try:
            answer = check()
        except Exception:  # noqa: BLE001 - said as not answered
            answer = False
        lines.append(f"{what} answers now" if answer else f"{what} does not answer now")
    return lines


# --- the provider's side: the run's connection log ----------------------------------------------------------------------

LOG_TAIL = 256 << 10  # bytes of a run's connection log read from its end
MEANINGS = {401: "the login or API key was refused", 403: "the provider refused it", 429: "a rate or usage limit",
            402: "payment required: a usage limit or credit"}


def entry_host(entry):
    """The host a connection log entry (the proxy's connections-*.jsonl) went to, lower case, or None."""
    from urllib.parse import urlsplit
    for value in (entry.get("host"), entry.get("sni")):
        if isinstance(value, str) and value:
            return value.lower().rstrip(".")
    if isinstance(entry.get("url"), str):
        try:
            return (urlsplit(entry["url"]).hostname or "").lower() or None
        except ValueError:
            return None
    names = entry.get("names")
    return names[0].lower() if isinstance(names, list) and names and isinstance(names[0], str) else None


_labels = []  # [host_labels.py], loaded when a host is labelled


def labelled(host):
    """HOST followed by what it is where sandbox/host_kinds.json knows it ("api.anthropic.com [model provider
    (Anthropic)]"): a label for the human that reads why a start ended; HOST alone where it is not known or the list cannot
    be read (a label is never worth a failure of what it labels)."""
    try:
        if not _labels:
            import importlib.util
            spec = importlib.util.spec_from_file_location("host_labels_for_endcause", Path(__file__).resolve().parent / "host_labels.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            _labels.append(module)
        label = _labels[0].kind_label(_labels[0].host_kind(host))
    except Exception:  # noqa: BLE001
        return host
    return f"{host} [{label}]" if label else host


def meaning(status):
    return MEANINGS.get(status) or ("the provider's own failure" if 500 <= status < 600 else "refused")


def provider_side(entries, hosts):
    """What the run's last requests to its model API (HOSTS) met, from its connection log ENTRIES (oldest first), in
    one line - the answers that were no success at its end (401, 429, 5xx) or its connections that failed (refused,
    timed out) - or None (the provider answered, or nothing went there)."""
    wanted = {host.lower() for host in hosts or ()}
    streak = []
    for entry in reversed(entries):
        if not isinstance(entry, dict) or entry_host(entry) not in wanted:
            continue
        status = entry.get("status")
        if entry.get("event") == "http" and isinstance(status, int) and not isinstance(status, bool):
            if status < 400:
                break
            streak.append((entry_host(entry), status))
        elif entry.get("event") == "error" and entry.get("stage") in ("connect", None) and entry.get("failure"):
            streak.append((entry_host(entry), str(entry["failure"])[:40]))
        if len(streak) >= 50:
            break
    if not streak:
        return None
    host, last = streak[0]
    host = labelled(host)
    if isinstance(last, int):
        count = next((index for index, (_, status) in enumerate(streak) if status != last), len(streak))
        return (f"its last {count} answers from {host} were {last} ({meaning(last)})" if count > 1 else
                f"its last answer from {host} was {last} ({meaning(last)})")
    count = next((index for index, (_, status) in enumerate(streak) if isinstance(status, int)), len(streak))
    failures = list(dict.fromkeys(status for _, status in reversed(streak[:count])))
    return (f"its last {count} connections to {host} failed ({', '.join(failures)})" if count > 1 else
            f"its last connection to {host} failed ({failures[0]})")


def provider_of(facts, run):
    """provider_side of the run RUN from its connection log in its log folder (FACTS: "logs", "model_hosts"): the
    last LOG_TAIL bytes of its newest part. None when there is no log of it or nothing to say."""
    logs, hosts = facts.get("logs") if isinstance(facts, dict) else None, facts.get("model_hosts") if \
        isinstance(facts, dict) else None
    if not isinstance(logs, str) or not isinstance(hosts, list) or not isinstance(run, str) or "/" in run:
        return None
    try:
        paths = sorted(Path(logs).glob(f"connections-*-{run}.jsonl"))
    except (OSError, ValueError):
        return None
    if not paths:
        return None
    try:
        with open(paths[-1], "rb") as stream:
            stream.seek(0, os.SEEK_END)
            size = stream.tell()
            stream.seek(max(0, size - LOG_TAIL))
            raw = stream.read(LOG_TAIL)
    except OSError:
        return None
    entries = []
    for line in raw.decode("utf-8", "replace").splitlines()[1 if size > LOG_TAIL else 0:]:
        try:
            entries.append(json.loads(line))
        except (ValueError, RecursionError):
            continue
    return provider_side(entries, [str(host) for host in hosts])


# --- ends on different hosts -------------------------------------------------------------------------------------------

ACROSS = 60  # seconds: starts on different hosts that ended within so long of each other ended together
LOCAL = "local"  # (hosts.LOCAL: this machine)


def across_hosts(rows, window=ACROSS):
    """Groups of ROWS ([(host, name, ISO time, cause)]) that ended within WINDOW seconds of each other on two hosts
    or more, oldest first; a start's own end (OWN) is no member."""
    rows = sorted(((host, name, stamp, cause) for host, name, stamp, cause in rows
                   if cause not in OWN and seconds_of(stamp) is not None), key=lambda row: seconds_of(row[2]))
    groups, current = [], []
    for row in rows:
        if current and seconds_of(row[2]) - seconds_of(current[0][2]) > window:
            if len({member[0] for member in current}) > 1:
                groups.append(current)
            current = []
        current.append(row)
    if len({member[0] for member in current}) > 1:
        groups.append(current)
    return groups


def across_text(group):
    """The line for starts on different hosts that ended together (GROUP: across_hosts)."""
    hosts = list(dict.fromkeys(host for host, _, _, _ in group))
    spread = max(1, round(seconds_of(group[-1][2]) - seconds_of(group[0][2])))
    where = " and on ".join(["this machine" if host == LOCAL else host for host in hosts])
    if hosts[0] != LOCAL:
        where = "on " + where
    starts = "; ".join(", ".join(name for h, name, _, _ in group if h == host) + (" here" if host == LOCAL else
                                                                                f" on {host}") for host in hosts)
    return (f"on {where} starts ended within {spread} s of each other ({starts}): a cause between them - the "
            "network, or the provider").replace("on on ", "on ")


def provider_help(line, agent, name):
    """What to do after the provider's side LINE (provider_side), or None."""
    if not line:
        return None
    if " were 401 " in line or " was 401 " in line:
        return f"its provider refused its login: log in again (sandbox-ai login {agent}), then: sandbox-ai resume {name}"
    if " 429 " in line or " 402 " in line:
        return f"a rate or usage limit of its provider: when it is reset, sandbox-ai resume {name}"
    if " failed (" in line:
        return f"its provider could not be reached: check the network (sandbox-ai doctor), then: sandbox-ai resume {name}"
    return None


# --- why a sandbox runs on without its supervisor (orphaned) --------------------------------------------------------
#
# Hotfix 0.2.90 (the user, 2026-12-28: "I only ever notice by chance ... and then it must be clear why and what the
# problem was, so that it does not happen again"): what ended the supervisor of a sandbox that runs on, from what the
# host has at the moment it is first seen orphaned - kept in the start's directory (ORPHAN_CAUSE, once per run), so
# that the app, the web page and every command say the same after a restart.

ORPHAN_CAUSE = "orphan-cause.json"
ORPHAN_WORDS = {"disk-full": "the disk is full", "cleanup-failed": "its clean-up could not remove its pod",
                "stop-killed": "a stop had to kill its supervisor", "host-shutdown": "the machine was shutting down",
                "user-session-ended": "your user session ended", "signal": "its supervisor got a signal",
                "oom": "out of memory (the kernel's OOM killer)", "crash": "its supervisor crashed",
                "failed": "its supervisor failed", "killed": "its supervisor was killed",
                "unit-ended": "it was ended with the app or terminal that started it",
                "unit-stopped": "its own systemd unit was stopped", "host-reboot": "the machine restarted",
                "unknown": "not known"}
ORPHAN_HELP = {
    "disk-full": "free space on the host (sandbox-ai gc --check lists what can go) - a full disk ends what writes",
    "cleanup-failed": "Podman refused to remove its pod (its words above); sandbox-ai stop {name} removes it whatever "
                      "Podman refuses",
    "stop-killed": "its clean-up hung longer than the stop waited; sandbox-ai stop {name} again ends its pod",
    "host-shutdown": "end sessions before a shutdown (sandbox-ai stop --all), or keep them: sandbox-ai resume {name} "
                     "after it",
    "user-session-ended": "without linger systemd ends what you started at logout: loginctl enable-linger",
    "signal": "a session ends with sandbox-ai stop {name}: never kill its supervisor (kill, pkill, a task manager)",
    "oom": "the host ran out of memory: run fewer sandboxes at once or give them less (--memory), or add memory or "
           "swap",
    "crash": "a fault of sandbox-ai: its last lines are below; send them with sandbox-ai report {name}",
    "failed": "its last lines say why (sandbox-ai logs {name} --supervisor)",
    "killed": "a kill -9 or the kernel's OOM killer: journalctl -k (as root) says which",
    "unit-ended": "systemd ended the unit it was started in with every process in it (closing that app or terminal, "
                  "a logout, systemd-oomd): start sessions from one that stays, or let them outlive a logout: "
                  "loginctl enable-linger",
    "unit-stopped": "systemd stopped its supervisor's own unit with every process in it (systemctl stop or kill of "
                    "it, systemd-oomd, your user manager ending at a logout without linger): a session ends with "
                    "sandbox-ai stop {name}; to let sessions outlive a logout: loginctl enable-linger",
    "host-reboot": "it ended with the machine's restart: sandbox-ai resume {name} after the stop",
    "unknown": "its supervisor.log and launcher.log may say more (sandbox-ai logs {name} --supervisor)"}
# Off Linux (macOS) there is neither the kernel's journal nor systemd: what is said there instead.
ORPHAN_HELP_MACOS = {
    "killed": "a kill -9 or a crash: the Console app (or: log show --last 1h --predicate 'eventMessage CONTAINS "
              "\"kill\"') says which",
    "user-session-ended": "a logout ends what you started in it: stay logged in while sessions run",
    "unit-ended": "it ended with the app or terminal that started it: start sessions from one that stays"}
CRASH_LINE = re.compile(r"^(?:[A-Za-z_][\w.]*(?:Error|Exception|Interrupt|Exit)\b.*|Fatal Python error: .*|"
                        r"Segmentation fault.*|MemoryError.*)$")
LOW_DISK = 64 << 20  # bytes free below which the disk is said to be full
# A cause told only from what the host shows NOW, not by a record of the run (little free space now, a boot time
# that moved, the unit it ran in gone now): said as GUESS_WORD, ranked below every record of the run (its exit status
# or signal), and never kept as final - it is looked at again (ORPHAN_RECHECK). "killed" and "unknown" are looked at
# again too: a record that comes later (the terminal's, `sandbox-ai why`'s journal) says more.
GUESS_WORD = "probably"
ORPHAN_RECHECK = 300  # seconds: a kept cause that is not final is looked at again at most this often (cheap pieces)
REBOOT_SLACK = 60  # seconds: a boot time this much later than the run's says a restart (btime moves with the clock)


def orphan_final(found):
    """FOUND (orphan_cause, kept) is final: told by a record of its run, not a guess, and more than killed/unknown."""
    return isinstance(found, dict) and found.get("cause") in ORPHAN_WORDS and not found.get("guess") and \
        found.get("cause") not in ("killed", "unknown")


# The life signs' proofs (lifesigns.diagnose: proven) as the causes of an orphan (ORPHAN_WORDS).
LIFE_ORPHAN = {"crash-log": "crash", "coredump": "crash", "mac-crash-report": "crash", "kernel-oom": "oom",
               "oom-daemons": "oom", "mac-memorystatus": "oom", "cgroup-oom": "oom", "logout": "user-session-ended"}


def life_orphan(top, facts):
    """The orphan cause (ORPHAN_WORDS) of the life signs' proof TOP (proven) of the run of FACTS, or None."""
    if top is None:
        return None
    if top["check"] in LIFE_ORPHAN:
        return LIFE_ORPHAN[top["check"]]
    if top["check"] == "own-kills":
        return "stop-killed" if top.get("cause") == "stop" else "signal"
    if top["check"] == "unit":
        if top.get("cause") == "oom":
            return "oom"
        return "unit-stopped" if facts.get("unit") and str(facts["unit"]) in top["text"] else "unit-ended"
    return None


def life_ruled_out(life):
    """": the cause was not found - ruled out: ...; not checked: ..." of LIFE (lifesigns.diagnose), or ""."""
    findings = [item for item in (life or {}).get("findings") or [] if isinstance(item, dict)]
    if not findings:
        return ""
    ruled = list(dict.fromkeys(item["text"] for item in findings if item.get("state") == "none"))
    unread = list(dict.fromkeys(item["text"] for item in findings if item.get("state") == "unreadable"))
    said = ": the cause was not found" + (f" - ruled out: {', '.join(ruled)}" if ruled else "")
    if unread:
        why_not = (f"the system journal is not readable for {life.get('user') or 'you'} (not in the group "
                   "systemd-journal)" if life.get("journal") == "own" else "the journal keeps nothing of that time"
                   if life.get("journal") == "empty" else "its log could not be read")
        said += f"; not checked: {', '.join(unread)} ({why_not})"
    return said


def orphan_cause(end=None, terminal=None, words=None, facts=None, boot=None, look=None, tail=(), launcher_lines=(),
                 free=None, run=None, now=None, first_seen=None, life=None):
    """Why the supervisor of a run that runs on without it (RUN) ended, from what the host has now: END (the record
    of its run directory: liveness.supervisor_end - its launcher's word, or the sandbox's own watch's), TERMINAL (the
    terminal's that started it: its exit status), WORDS (its last words at SIGTERM or SIGHUP: LAST_WORDS), FACTS (the
    run's facts at its start: END_FACTS), BOOT (this host's boot now), LOOK(FACTS) (its cgroup's OOM kills, the
    kernel's journal: look_host), TAIL (the last lines of its supervisor.log of this run), LAUNCHER_LINES (its ERROR
    and WARNING lines in launcher.log of this run), FREE (bytes free where its state lies), FIRST_SEEN (when it was
    first seen orphaned: the time said when no record has one), LIFE (lifesigns.diagnose: its crash.log, heartbeat,
    sandbox-ai's own kills, the journals' word - what proves it ranks above every guess, and what found nothing is
    said as ruled out, never "a SIGKILL or a crash"). {"run", "cause", "words", "evidence", "when",
    "when_is_first_seen", "guess", "log": [lines], "cut", "cut_error"} (its help: orphan_help): the evidence
    first-hand; a guess (GUESS_WORD) ranks below every record of the run and is said as one."""
    end, terminal = end if isinstance(end, dict) else {}, terminal if isinstance(terminal, dict) else {}
    words = words if isinstance(words, dict) and words.get("signal") else None
    facts = facts if isinstance(facts, dict) else {}
    lines = [str(line) for line in [*launcher_lines, *tail] if str(line).strip()]
    said = " ".join([str(end.get("why") or ""), str(terminal.get("why") or ""), *lines])
    crash = [line for line in tail if CRASH_LINE.match(str(line).strip())]
    status = terminal.get("status")
    if not isinstance(status, int) or isinstance(status, bool):  # (an older terminal's record: in its words only)
        seen = re.search(r"\((exit status (\d+)|killed by (SIG[A-Z0-9]+))\)", str(terminal.get("why") or ""))
        status = int(seen.group(2)) if seen and seen.group(2) else -getattr(signal, seen.group(3), 0) or None \
            if seen and seen.group(3) else None
    when = end.get("time") if end.get("by") in ("launcher", "stop") else (words or {}).get("time") or \
        terminal.get("time") or end.get("time")
    cause, evidence, guess = "unknown", "", False
    life = life if isinstance(life, dict) else {}
    top = proven(life.get("findings") or [])
    proof = life_orphan(top, facts)
    full = bool(re.search(r"database or disk is full|no space left on device|disk quota exceeded", said, re.I))
    low = f"only {free >> 20} MiB are free where its state lies now" if isinstance(free, int) and free < LOW_DISK \
        else ""
    if end.get("by") in ("launcher", "stop"):
        cause = "disk-full" if full else "cleanup-failed" if end.get("by") == "launcher" else "stop-killed"
        evidence = "; ".join(part for part in (str(end.get("why") or ""), low) if part)
    elif words:
        cause, evidence = words_cause(words)
        cause = cause if cause in ("host-shutdown", "user-session-ended") else "signal"
        evidence += "; its clean-up was cut short before it removed its pod (a SIGKILL after it, or a second signal)"
    elif proof == "crash":  # (its crash.log, a coredump, a crash report: the place it crashed)
        cause, evidence = "crash", f"its supervisor (PID {facts.get('pid') or '?'}): {top['text']}"
    elif full:
        cause, evidence = "disk-full", "its supervisor.log or launcher.log says the disk is full"
    elif crash:
        cause, evidence = "crash", f"its supervisor.log ends with: {crash[-1].strip()[:300]}"
    elif isinstance(status, int) and status > 0:
        cause, evidence = "failed", str(terminal.get("why") or f"its supervisor ended with exit status {status}")
    else:
        started, booted = facts.get("started"), facts.get("boot")
        seen = look(facts) if callable(look) and facts else None
        seen = seen if isinstance(seen, dict) else {}
        kills = seen.get("cgroup_oom")
        journal = [line for line in seen.get("journal") or [] if line]
        signalled = isinstance(status, int) and status < 0
        how = str(terminal.get("why") or f"its supervisor was {ended_text(status)}") if signalled \
            else f"its supervisor (PID {facts.get('pid') or '?'}) ended without a word"
        rebooted = isinstance(boot, (int, float)) and (
            isinstance(booted, (int, float)) and boot > booted + REBOOT_SLACK or
            isinstance(started, (int, float)) and boot > started + REBOOT_SLACK)
        unread = "; the kernel's journal is not readable without root" if "journal" in seen and \
            seen["journal"] is None else ""
        ruled = life_ruled_out(life)
        if ruled:  # (what the life signs checked says more than "the journal is not readable")
            unread = ""
        if proof is not None:
            cause, evidence = proof, f"{how}: {top['text']}"
            guess = proof == "unit-ended" and "is gone" in top["text"]  # (gone now, nobody said who: as before)
        elif kills and kills[1] or journal:
            cause = "oom"
            evidence = "; ".join([how] + ([f"its cgroup {kills[0]} counts {kills[1]} OOM kills (memory.events)"]
                                          if kills and kills[1] else []) + [f"the kernel's journal: {line}"
                                                                           for line in journal])
        elif signalled:  # (the terminal that started it saw it end by a signal: that is said, not a guess)
            cause = "killed"
            evidence = how + (ruled or (": a SIGKILL (kill -9, the kernel's OOM killer) or a crash" if "SIGKILL"
                                        in how else "")) + unread
        elif low:
            cause, guess = "disk-full", True
            evidence = f"{low}; nothing of its run said why it ended"
        elif rebooted:
            cause, guess = "host-reboot", True
            evidence = f"the machine booted at {time.strftime('%Y-%m-%d %H:%M', time.localtime(boot))} after the " \
                       "run started"
        elif seen.get("unit_gone"):
            gone = seen["unit_gone"]
            if facts.get("unit") == gone:  # (its own scope, sandbox-ai-supervisor-RUN.scope: no app or terminal's)
                cause, guess = "unit-stopped", True
                evidence = f"{how}; {unit_end(facts, gone)[1]}"
            else:
                cause, guess = "unit-ended", True
                evidence = f"{how}; the systemd unit it ran in ({gone}) is gone now: every process in it has ended"
        elif facts or isinstance(status, int):
            cause, guess = "killed", True
            evidence = how + (ruled or ": a SIGKILL (kill -9, the kernel's OOM killer) or a crash") + unread
        else:
            cause = "unknown"
            evidence = "its supervisor (the launcher on the host) is gone while its pod still runs; nothing on the " \
                       "host recorded why" + (f" ({end['why']})" if end.get("why") else "")
    if end.get("by") == "sandbox" and cause != "unknown":
        evidence += "; the sandbox saw its supervisor gone" + (f" at {end['time']}" if end.get("time") else "")
    alive = life.get("alive_text") if isinstance(life.get("alive_text"), str) else None
    if alive:  # (when it was last seen alive: its heartbeat - 0.2.91)
        evidence = f"{evidence.strip('; ')}; {alive}"
    return {"run": run, "cause": cause, "words": f"{GUESS_WORD} {ORPHAN_WORDS[cause]}" if guess else
            ORPHAN_WORDS[cause], "guess": guess, "evidence": evidence.strip("; ")[:1200],
            "when": str(when or first_seen or now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
            "when_is_first_seen": not when,
            "log": [line.strip()[:300] for line in (crash[-3:] if cause == "crash" else lines[-4:])],
            **({"alive_text": alive} if alive else {}),
            **({"findings": life["findings"]} if life.get("findings") else {}),
            **({"journal_unreadable": True, "user": life.get("user")} if proof is None and life.get("journal") == "own"
               and any(item.get("state") == "unreadable" for item in life.get("findings") or []) else {}),
            **{key: str(end[key])[:300] for key in ("cut", "cut_error") if end.get(key)}}


def orphan_when(found):
    """When the orphan cause FOUND says it happened, in words: "at TIME UTC", or "at an unknown time (first seen
    orphaned at TIME UTC)" when no record of the run has a time (when_is_first_seen) - the same at every look."""
    when = str(found.get("when") or "")
    shown = when[:16].replace("T", " ") + " UTC" if len(when) >= 16 else when or "?"
    return f"at an unknown time (first seen orphaned at {shown})" if found.get("when_is_first_seen") else f"at {shown}"


def ended_text(status):
    """A process's exit STATUS (subprocess: negative for a signal) in words."""
    if isinstance(status, int) and status < 0:
        return f"killed by {signal_name(-status)}"
    return f"ended with exit status {status}"


def orphan_help(found, name, platform=None):
    """The help of the orphan cause FOUND (orphan_cause) for the start NAME: its own (this host's PLATFORM's words:
    sys.platform), then how it goes on."""
    import sys
    shown = "".join(c if c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256 else f"\\u{ord(c):04x}"
                    for c in str(name))
    helps = {**ORPHAN_HELP, **(ORPHAN_HELP_MACOS if (platform or sys.platform) == "darwin" else {})}
    own = helps.get(found.get("cause"), ORPHAN_HELP["unknown"]).format(name=shown)
    return f"{own}. Save your work in it, then: sandbox-ai stop {shown}, then: sandbox-ai resume {shown}"


def look_host(facts, journal=True):
    """What this host still shows of a supervisor that ended without a word (explain's and orphan_cause's LOOK): its
    cgroup's OOM kills, whether the systemd unit it ran in is gone, and with JOURNAL the kernel's journal of its PID
    (where it is readable: journal_kills - asked by `sandbox-ai why` only, never by a listing, which polls); nothing
    asked with SANDBOX_AI_WHY_NO_HOST_CHECKS=1 (the tests) or off Linux."""
    import sys
    if os.environ.get("SANDBOX_AI_WHY_NO_HOST_CHECKS") == "1" or not sys.platform.startswith("linux") or \
            not isinstance(facts, dict):
        return {}
    kills, gone = cgroup_oom_kills(facts.get("cgroup")), unit_gone(facts.get("cgroup"))
    return {**({"cgroup_oom": (facts["cgroup"], kills)} if kills else {}), **({"unit_gone": gone} if gone else {}),
            **({"journal": journal_kills(facts.get("pid"), facts.get("started") or time.time() - 86400)}
               if journal else {})}
