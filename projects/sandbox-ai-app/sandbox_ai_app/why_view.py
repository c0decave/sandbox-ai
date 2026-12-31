"""Why a sandbox ended, in the app: the full text of `sandbox-ai why NAME` from the start's host (show_why: a window
of its own), the line a terminal tab adds at its end (last_line), and the notifications of ends (EndNotices): one for
several starts that ended within a few seconds of each other (on different hosts: within a minute), not one each; a
single end only when it is news - not a stop, not the agent's own clean exit. The words of each cause are ENDED_BY
(sandbox-ai list --json "ended_by", endcause.CAUSES); the evidence is sandbox-ai's own."""
from __future__ import annotations

import calendar
import json
import re
import shlex
import time

from . import l10n
from . import said_fix
from .files import printable, printable_text
from .i18n import N_, tr

LOCAL = "local"
# Why a stopped start ended, in a few words. A stop and the agent's own end are no news in the State column (ui.py).
ENDED_BY = {"start-failed": N_("the start failed"), "signal": N_("ended by a signal"), "oom": N_("out of memory"), "memory-guard": N_("ended by the memory guard"),
            "network-helper-gone": N_("its network helper ended"), "pod-gone": N_("its pod was removed"),
            "user-session-ended": N_("your user session ended"), "host-shutdown": N_("the machine shut down"),
            "crash": N_("its supervisor crashed"), "unknown": N_("ended, cause unknown")}
AGENT_EXIT = N_("the agent ended by itself")
# Why a start runs on without its supervisor (sandbox-ai list --json "orphaned_cause": endcause.ORPHAN_WORDS).
ORPHANED_BY = {"disk-full": N_("the disk is full"), "cleanup-failed": N_("its clean-up could not remove its pod"),
               "stop-killed": N_("a stop had to kill its supervisor"),
               "host-shutdown": N_("the machine was shutting down"), "user-session-ended": N_("your user session ended"),
               "signal": N_("its supervisor got a signal"), "oom": N_("out of memory"),
               "crash": N_("its supervisor crashed"), "failed": N_("its supervisor failed"),
               "killed": N_("its supervisor was killed"),
               "unit-ended": N_("it was ended with the app or terminal that started it"), "unit-stopped": N_("its own systemd unit was stopped"),
               "host-reboot": N_("the machine restarted"),
               "unknown": N_("cause unknown")}
TOGETHER = 5  # seconds: ends on one host this close are one notification (endcause.TOGETHER)
ACROSS = 60  # seconds: ends on different hosts this close (endcause.ACROSS)
WHY_SECONDS = 60


def seconds_of(stamp):
    try:
        return calendar.timegm(time.strptime(str(stamp), "%Y-%m-%dT%H:%M:%SZ"))
    except (ValueError, TypeError, OverflowError):
        return None


def cause_words(record):
    """The few words of RECORD's cause ("ended_by"), translated, or None for a stop and an unknown key."""
    cause = (record or {}).get("ended_by")
    if cause == "agent-exit":
        return tr(AGENT_EXIT)
    return tr(ENDED_BY[cause]) if cause in ENDED_BY else None


def news(record):
    """Whether the end RECORD (list --json of a stopped start) is news: not a stop, not the agent's clean exit."""
    cause = (record or {}).get("ended_by")
    if cause == "agent-exit":
        return (record or {}).get("status") not in (0, None)
    return cause in ENDED_BY


def orphan_cause(record):
    """RECORD's "orphaned_cause" (a dict with a known "cause"), or None (an older sandbox-ai's: only its words)."""
    found = (record or {}).get("orphaned_cause") if isinstance(record, dict) else None
    return found if isinstance(found, dict) and found.get("cause") in ORPHANED_BY else None


def orphan_words(record):
    """Why the orphaned start RECORD lost its supervisor, in a few words (translated), or None when not known; a
    guess (from what its host shows now, not a record of its run: "guess") said as one."""
    found = orphan_cause(record)
    if not found:
        return None
    words = tr(ORPHANED_BY[found["cause"]])
    return tr("probably {why}", why=words) if found.get("guess") is True else words


def when_text(stamp):
    """An ISO time of sandbox-ai (UTC) as this machine's local date and time; the text itself when it is none."""
    at = seconds_of(stamp)
    return l10n.date_time(at) if at is not None else printable(str(stamp or ""))


def orphan_notice(host, name, record):
    """The error notice of a start that runs on without its supervisor (sandbox-ai list --json of it: RECORD): what
    ended its supervisor, from what evidence, when, and what keeps it from happening again - the error first, short.
    {"title", "text", "target": (host, name)}."""
    found = orphan_cause(record)
    shown = printable(name)
    if found is None:  # (an older sandbox-ai there: its one text)
        return {"title": tr("{name} runs without its supervisor", name=shown),
                "text": printable_text(str((record or {}).get("orphaned_why") or ""))[:600], "target": (host, name)}
    # (no record of its run has a time: when it was first seen so - the same at every look - not "since")
    when = tr("First seen orphaned at {when}", when=when_text(found.get("when"))) \
        if found.get("when_is_first_seen") is True else tr("Since {when}", when=when_text(found.get("when")))
    lines = [printable_text(str(found.get("evidence") or ""))[:400], when,
             tr("What to do: {help}", help=printable_text(str(found.get("help") or ""))[:400])]
    return {"title": tr("{name} runs without its supervisor: {why}", name=shown, why=orphan_words(record)),
            "text": "\n".join(line for line in lines if line.strip()), "target": (host, name)}


ORPHANS_SHOWN = 6  # starts named in the one notice of several orphaned on a host


def orphans_notice(host, shown_host, rows):
    """The one error notice of several starts of HOST (SHOWN_HOST: its name in words) seen orphaned together - ROWS
    [(name, record)] -, as EndNotices tells several ends: each with why, in a line; what to do on the Sessions page.
    {"title", "text", "target": (host, None)}."""
    lines = [tr("{name}: {why}", name=printable(name), why=orphan_words(record) or tr(ORPHANED_BY["unknown"]))
             for name, record in rows[:ORPHANS_SHOWN]]
    if len(rows) > ORPHANS_SHOWN:
        lines.append(tr("and {count} more", count=len(rows) - ORPHANS_SHOWN))
    lines.append(tr("What to do: on the Sessions page, each one's Why… says more; save your work in it, then Stop "
                    "and Resume it"))
    return {"title": tr("{count} starts on {host} run without their supervisor", count=len(rows),
                        host=printable(shown_host)), "text": "\n".join(lines), "target": (host, None)}


class EndNotices:
    """Ends seen (seen) until they are told together (take): one notice per group of ends close in time, one per
    single end that is news."""

    def __init__(self):
        self.pending = []

    def seen(self, host, name, record):
        if news(record):
            self.pending.append((host, str(name), dict(record or {})))

    def take(self):
        found, rows = [], sorted(self.pending, key=lambda row: seconds_of(row[2].get("ended")) or 0)
        self.pending = []
        groups, current = [], []
        for row in rows:
            at = seconds_of(row[2].get("ended"))
            first = seconds_of(current[0][2].get("ended")) if current else None
            hosts = {member[0] for member in current} | {row[0]}
            if current and (at is None or first is None or at - first > (ACROSS if len(hosts) > 1 else TOGETHER)):
                groups.append(current)
                current = []
            current.append(row)
        if current:
            groups.append(current)
        for group in groups:
            if len(group) == 1:
                host, name, record = group[0]
                helped = printable_text(str(record.get("ended_help") or ""))[:300]
                found.append({"title": tr("{name} ended: {why}", name=printable(name), why=cause_words(record)),
                              "text": printable_text(str(record.get("ended_evidence") or ""))[:300]
                              + ("\n" + tr("What to do: {help}", help=helped) if helped else ""),
                              "target": (host, name)})
                continue
            at = seconds_of(group[0][2].get("ended"))
            clock = l10n.clock(at) if at is not None else "?"
            title = tr("{count} sandboxes ended at {time}", count=len(group), time=clock)
            hosts = list(dict.fromkeys(host for host, _, _ in group))
            if len(hosts) == 1:
                text = tr("A cause outside them, not each one's own: {names}. Why… says more.",
                          names=", ".join(printable(name) for _, name, _ in group)[:300])
                target = (hosts[0], None)
            else:
                others = ", ".join(printable(host) for host in hosts if host != LOCAL)
                text = tr("On this machine and on {hosts}: a cause between them - the network, or the provider. "
                          "Why… says more.", hosts=others) if LOCAL in hosts else \
                    tr("On {hosts}: a cause between them - the network, or the provider. Why… says more.", hosts=others)
                target = (LOCAL, "--hosts")
            found.append({"title": title, "text": text, "target": target})
        return found


def why_args(name):
    """`sandbox-ai why`'s arguments for NAME: a start, "--hosts" (every host's ends), None (this host's last hour)."""
    return ["why"] if name is None else ["why", "--hosts"] if name == "--hosts" else ["why", str(name)]


TOO_OLD_FOR_WHY = re.compile(r"unknown command '?why\b|invalid choice: '?why\b")


def why_text(sai, host, name):
    """The text of `sandbox-ai why NAME` on HOST, or why it cannot be had there: the host not reached (SSH's own
    failure), its sandbox-ai too old to know `why` (update it), else its own refusal (a start that is gone: never
    "update it", class review R2C-5)."""
    status, out, err = sai.host_run(host or LOCAL, *why_args(name), timeout=WHY_SECONDS)
    if status == 0 and (out or "").strip():
        return printable_text(out)
    said = printable_text((err or out or "").strip())[-600:]
    shown = printable(host or LOCAL)
    last = said_fix.ending(said).strip() \
        or tr("exit status {status}", status=status)
    if host not in (None, LOCAL) and (status == 255 or (status == 124 and not (out or "").strip())):
        return tr("{host} cannot be reached: {error}", host=shown, error=last)
    if TOO_OLD_FOR_WHY.search(said):
        if host in (None, LOCAL):
            return tr("This machine's sandbox-ai cannot say it - update it (sandbox-ai update): {error}", error=last)
        return tr("{host}: this host's sandbox-ai cannot say it - update it (sandbox-ai hosts update {host}): {error}",
                  host=shown, error=last)
    return f"{shown}: {last}"


def why_record(sai, host, name):
    """`sandbox-ai why NAME --json` on HOST ({"ended_by", "words", "evidence", ...}), or None."""
    status, out, _ = sai.host_run(host or LOCAL, "why", str(name), "--json", timeout=WHY_SECONDS)
    try:
        found = json.loads(out) if status == 0 else None
    except (ValueError, RecursionError, TypeError):
        return None
    return found if isinstance(found, dict) else None


def last_line(record, name):
    """The line a terminal tab of the start NAME adds at its end: why it ended (RECORD: why_record), or None for a
    stop, an end not known yet, the agent's own clean exit."""
    if not isinstance(record, dict) or record.get("ended_by") in (None, "stop"):
        return None
    words = cause_words({"ended_by": record.get("ended_by")}) or printable(str(record.get("words") or ""))
    return tr("[sandbox-ai: it ended: {why} - {evidence}. More: right-click › Why…]", why=words,
              evidence=printable_text(str(record.get("evidence") or ""))[:400], name=printable(name))


def tip_line(record, name):
    """The tooltip line of a terminal tab whose start ended (RECORD: why_record): why, and the command that says more."""
    words = cause_words({"ended_by": record.get("ended_by")}) or printable(str(record.get("words") or ""))
    return tr("Why it ended: {why} - {evidence}. More: right-click › Why…", why=words,
              evidence=printable_text(str(record.get("evidence") or ""))[:400], name=printable(name))


def why_parts(sai, host, name):
    """What the why window shows of NAME on HOST: {"error": the cause line (the end's reason and its evidence; for an end
    that is news) or None, "warnings": [...], "text": the rest}. From `sandbox-ai why NAME --json`; a host whose
    sandbox-ai has no such answer (older): its plain text (a failed start's message split as failure.split does).
    No NAME, "--hosts": the text of several starts, plain."""
    from . import failure
    record = why_record(sai, host, name) if name not in (None, "--hosts") else None
    if record is None or "evidence" not in record:
        text = why_text(sai, host, name)
        split = failure.split(text)
        if split is None:
            return {"error": None, "warnings": [], "text": text.strip()}
        # (what the message also says: the count of the warnings it left out and the log: the same as widgets.inform keeps)
        return {"error": split["error"],
                "warnings": [*split["warnings"], *([tr("More warnings in the log: {count}", count=split["skipped"])]
                                                  if split["skipped"] else [])],
                "text": "\n".join(line for line in (split["body"], f"Log: {split['log']}" if split["log"] else "") if line)}
    ended_by = record.get("ended_by")
    why = cause_words({"ended_by": ended_by}) or printable(str(record.get("words") or ""))
    evidence, alive = str(record.get("evidence") or ""), str(record.get("alive_text") or "")
    if alive:  # (when it was last seen alive: a line of its own below the cause - 0.2.91)
        evidence = evidence.replace("; " + alive, "")
    cause = f"{why} - {printable_text(evidence)}" if ended_by else printable_text(evidence)
    lines = [printable_text(alive[:1].upper() + alive[1:])] if alive else []
    if ended_by:
        lines.append(tr("Ended {when}", when=printable(str(record.get("ended") or tr("(when: not recorded)")))))
    commands = [item for item in record.get("last_commands") or [] if isinstance(item, dict)]
    if commands:
        lines += ["", tr("The agent's last commands (its transcript):")]
        lines += [f"  [{printable(str(item.get('at') or '?'))}] {printable(str(item.get('command') or ''))}"
                  for item in commands]
    tail = [printable_text(str(line)) for line in record.get("supervisor_tail") or []]
    if tail:
        lines += ["", tr("Its last errors (supervisor.log):")] + [f"  {line}" for line in tail]
    if record.get("help"):
        lines += ["", tr("What to do: {help}", help=printable_text(str(record["help"])))]
    # (what it names as its fix - the system journal not readable: sudo usermod ... - as the launcher's block: the
    # text window's button runs it in a terminal of that host, where sudo asks; never lines to copy)
    commands = [command for item in record.get("fixes") or [] if isinstance(item, dict)
                for command in item.get("commands") or [] if isinstance(command, list)]
    if commands and said_fix.runnable(commands):
        lines += ["", "What fixes it (copy these lines), then ask again:",
                  *[f"  {shlex.join(command)}" for command in commands]]
    warnings = [printable_text(str(line)) for line in record.get("warnings") or []]
    if ended_by in ENDED_BY or ended_by is None and record.get("cause_text"):
        # an end that is news - or a supervisor that ended while its sandbox runs on -: its cause is the error line
        return {"error": cause, "warnings": warnings, "text": "\n".join(lines).strip()}
    return {"error": None, "warnings": warnings, "text": "\n".join([cause, *lines]).strip()}


def show_why(parent, sai, host, name, owner=None):
    """`sandbox-ai why NAME` of the start on HOST in a window of its own (in the background: over SSH for a host): the
    cause first in the error colour, bold, the warnings below it (why_parts)."""
    from . import widgets
    title = tr("Why {name} ended", name=printable(name)) if name not in (None, "--hosts") else \
        tr("Why the sandboxes ended")

    def show(parts, error):
        if error is not None:
            parts = {"error": None, "warnings": [], "text": printable_text(str(error))}
        widgets.show_text(parent, title, parts["text"], modal=False, error=parts["error"], warnings=parts["warnings"])
    widgets.background(why_parts, sai, host, name, owner=owner, what=f"sandbox-ai why on {host}", done=show)
