"""What the Sessions page and the window know about starts: titles, states, intervals, the texts of their storage and disk usage."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil

from .i18n import N_, tr
from . import applog, backend, terminal, why_view, widgets
from .widgets import local_time
from .files import error_words, printable

from .ui_common import LOCAL


KIND_TITLES = {"run": N_("Run"), "session": N_("Session"), "mcp": N_("MCP server"), "unregistered": N_("Not registered")}
# What asks a run's supervisor through its control socket (sandbox-ai net allow/revoke/show, workspace add/remove):
# refused while the sandbox is paused.
ASKS_SUPERVISOR = ("allow", "revoke", "allowed", "allowances", "add-workspace", "remove-workspace", "test-actions",
                   "certificates")
# Why what asks a start's supervisor cannot reach an orphaned one (its supervisor gone, its pod on), with its fix: the
# one restart question (dead-end round R16).
ORPHANED_WHY = N_("Its supervisor is gone (its pod runs on): what it is asked does not reach it. A restart starts it "
                  "again with one; the agent continues its conversation.")
STATE_TITLES = {"running": N_("running"), "paused": N_("paused"), "stopped": N_("stopped"), "damaged": N_("damaged"),
                "starting": N_("starting"), "failed": N_("failed"), "orphaned": N_("orphaned")}
# Why a stopped start ended, in a few words (sandbox-ai list --json "ended_by": endcause.CAUSES; its "ended_evidence"
# and `sandbox-ai why NAME` say more). A stop and the agent's own end are no news: not said in the State column.
ENDED_BY = why_view.ENDED_BY
DEMO_PORT = 4000  # the emulated device's port unless --port says otherwise (sandbox-ai demo-device)
STOP_WAIT = 30  # seconds sandbox-ai stop waits for a start to end unless --wait says otherwise
REMOTE_SECONDS = 60  # between two looks at the other hosts' starts (over SSH) while the page is hidden
REMOTE_SHOWN_SECONDS = 10  # the same while the page is shown: the fleet at a glance
HIDDEN_EVERY = 4  # the Sessions page hidden: this account's starts are read every 4th tick of sandboxes_interval
REMOTE_BACKOFF = 300  # seconds at most between two looks at a host that does not answer (doubled each time)
START_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}"  # a start's name as sandbox-ai takes it (rename NEW)
ENDED_STATES = ("stopped", "ended")
ENDED_COLUMN = 11  # the Sessions tree's "Ended" column: after Size, so that the saved header states and every column
# number before it stay valid (shown only with "Ended" on)
ACTIVE_STATES = ("running", "paused", "starting")
STOP_ALL_STATES = ("running", "paused", "orphaned", "starting")  # what Stop all… stops (sandbox-ai stop --all)
SESSION_ACTIONS = (("attach", N_("Attach")), ("attach-app", N_("Attach in the app")), ("shell", N_("Shell")),
                   ("pause", N_("Pause")), ("resume", N_("Resume")), ("delete", N_("Delete")))
# The terminal actions of a running start: the same starts can have them (a session in tmux, running).
TERMINAL_ACTIONS = ("attach", "attach-app", "shell")
ACTION_TITLES = {**dict(SESSION_ACTIONS), "stop": N_("Stop")}
BULK_ACTIONS = ("stop", "pause", "resume", "delete")  # what acts on several starts at once (Ctrl, Shift)
# The kill switch (sandbox-ai net cut): its modes as the Sessions page offers them (mode, the menu's text, what it
# does), and what the State column says while one holds.
CUT_CHOICES = (
    ("remote", N_("Cut the internet"),
     N_("Only the local network and the host's ports the sandbox may reach stay reachable")),
    ("local", N_("Cut the local network and host ports"),
     N_("Only the internet the sandbox may reach stays reachable")),
    ("api", N_("Only the model API"),
     N_("Only its model API stays reachable: its provider's hosts as the start opened them, or its --llm server")),
    ("all", N_("Cut everything"), N_("Everything is cut, the model API too: the emergency stop")),
    ("off", N_("Lift the cut"), N_("It reaches again what it may reach")),
)
CUT_STATES = {"remote": N_("internet cut"), "local": N_("local network cut"), "api": N_("only the model API"),
              "all": N_("network cut")}
EMERGENCY_KEYS = widgets.EMERGENCY_KEYS  # the window's emergency stop: every sandbox's network cut at once
EMERGENCY_HELP = N_("Cut the network of every running sandbox at once, the model API too, on this machine and on every "
                    "host (sandbox-ai net cut --all-runs all); no question. File › Lift every cut… gives it back.")
REMOTE_WAIT = 60  # seconds one host may take to list its starts (the hosts are asked at the same time, each apart)
# What hangs below a start on the Sessions page (start_tree.related), by its kind.
PART_TITLES = {"mcp": N_("MCP server"), "helper": N_("Helper"), "pod": N_("Pod"), "companion": N_("Companion"),
               "team": N_("Team"), "serves": N_("Serves")}
GROUPS_KEPT = 400  # groups of the Sessions page whose fold is kept (the ones changed last)
# Why a start is shown below another one (start_tree.owners' HOW), in its tooltip.
BELONGS_HELP = {
    "started": N_("Started for {name}: it belongs to that start and is shown below it."),
    "uses": N_("{name} uses it: it belongs to that start and is shown below it."),
    "listed": N_("It belongs to {name} (as sandbox-ai list shows it) and is shown below it."),
    "helper": N_("A helper of {name}: it belongs to that start and is shown below it."),
    "team": N_("A member of the team led by {name}, shown below it."),
    "time": N_("Shown below {name}, which started at the same time: the sandbox-ai that started it did not record "
               "whom it belongs to, so this is a guess."),
}
ORPHANS_HELP = N_("These MCP servers belong to no start listed here: started on their own (sandbox-ai mcp start), or "
                  "the start they were started for ended and none uses them. Stop one when nothing needs it.")


def history_time(value):
    """An ISO time of a start's history (UTC) as "YYYY-MM-DD HH:MM", or "-" (as sandbox-ai list --history shows it)."""
    return printable(value[:16].replace("T", " ")) if isinstance(value, str) and len(value) >= 16 else "-"


def history_details(entry):
    """What a history entry says besides its time, event and run, in one line (escaped)."""
    event = entry.get("event")
    if event == "exit":
        return tr("status {status}", status=entry["status"]) if isinstance(entry.get("status"), int) else \
            tr("status unknown")
    if event == "rename":
        return tr("renamed to {name}", name=printable(str(entry["to"]))) if entry.get("to") else \
            tr("renamed from {name}", name=printable(str(entry.get("from"))))
    if event in ("start", "rebirth"):
        return " ".join(printable(str(entry[key])) for key in ("agent", "workspace") if entry.get(key))
    return printable(str(entry.get("note") or ""))


def gc_lines(result, damaged=True):
    """What `sandbox-ai gc --json` removes (or would remove), one escaped line each: kept starts with their HOME,
    leftovers, histories; what it leaves alone."""
    result = result if isinstance(result, dict) else {}

    def listed(key):
        value = result.get(key)
        return value if isinstance(value, list) else []
    lines = [tr("the kept start {name} with its HOME (last used {time}, {workspace})", name=printable(str(e.get("name"))),
                time=history_time(e.get("last_used")), workspace=printable(str(e.get("workspace") or "-")))
             for e in listed("removed") if isinstance(e, dict)]
    lines += [tr("the leftovers of {name} (ended; its HOME was not kept)", name=printable(str(name)))
              for name in listed("leftovers")]
    lines += [tr("the history of {name}", name=printable(str(name))) for name in listed("histories")]
    # the MCP servers no start uses any more, which gc ends (never one started on its own)
    lines += [tr("the MCP server {name}: {why}", name=printable(str(e.get("instance"))),
                 why=printable(str(e.get("why") or ""))) for e in listed("servers") if isinstance(e, dict)]
    caches = [e for e in listed("caches") if isinstance(e, dict) and isinstance(e.get("bytes"), int)]
    if caches:
        lines.append(tr("the download caches in {count} kept HOME(s), {size}: {where}", count=len(
            {str(e.get("name")) for e in caches}), size=bytes_text(sum(e["bytes"] for e in caches)),
            where=", ".join(f"{printable(str(e.get('name')))} {printable(str(e.get('path')))}" for e in caches[:8])
            + (" …" if len(caches) > 8 else "")))
    compacted = result.get("compacted") if isinstance(result.get("compacted"), dict) else {}
    compressed = [e for e in compacted.get("compressed") or [] if isinstance(e, dict)]
    split = [e for e in compacted.get("split") or [] if isinstance(e, dict)]
    if compressed or split:
        lines.append(tr("compressed, nothing removed ({size}): logs of ended runs: {count}; older parts of large shared logs: {split}", count=len(compressed), split=len(split),
                        size=bytes_text(sum(e.get("bytes") or 0 for e in compressed + split))))
    for e in listed("log_folders"):
        if not isinstance(e, dict):
            continue
        project = e.get("project")
        where = (tr("its project {path} is gone", path=printable(str(project))) if e.get("project_gone") else
                 tr("its project {path}", path=printable(str(project)))) if isinstance(project, str) else ""
        lines.append(tr("the log folder {name} (last written {time}{project}), {size}", name=printable(str(e.get("name"))),
                        time=history_time(e.get("last_written")), project=", " + where if where else "",
                        size=bytes_text(e.get("bytes"))))
    lines += [tr("the MCP root file system {sha} (no MCP server uses it), {size}", sha=printable(str(e.get("sha256")))[:12],
                 size=bytes_text(e.get("bytes"))) for e in listed("rootfs") if isinstance(e, dict)]
    # the storage rules of the host's defaults (Settings › Storage): what they do (or would) with this clean-up
    rules = result.get("rules") if isinstance(result.get("rules"), dict) else {}
    actions = [e for e in rules.get("actions") or [] if isinstance(e, dict)]
    if actions:
        from .storage_view import RULE_TITLES, size_text
        lines += [tr("storage rule: {what}", what=tr(RULE_TITLES[e["rule"]], name=printable(str(e.get("name"))),
                                                         size=size_text(e.get("bytes"))))
                  for e in actions if e.get("rule") in RULE_TITLES]
    lines += [tr("left alone: {name}: {reason}", name=printable(str(e.get("name"))), reason=printable(str(e.get("reason"))))
              for e in listed("skipped") if isinstance(e, dict)]
    # A damaged session folder (no readable session.json: no command of sandbox-ai takes it by name) goes with the
    # clean-up after its question (audit r4 P11: it was "left alone: … remove it by hand", with only OK) - on this
    # machine by the app, on a host in a terminal there (remove_damaged, SessionsPage.damaged_removed).
    folders = damaged_folders(result)
    if damaged:
        lines += damaged_lines(folders)
    lines += [tr("left alone: {path} is damaged; remove it by hand", path=printable(str(path)))
              for path in listed("damaged") if path not in folders]
    return lines


DAMAGED_FOLDER = re.compile(r"/(?:[^/\0-\x1f\x7f]+/)*sandbox-ai/sessions/[^/\0-\x1f\x7f]+")
DAMAGED_MOST = 8  # (what one terminal command line on a host takes: host_commands_terminal)


def damaged_folders(result):
    """The damaged session folders `sandbox-ai gc --json` names ("damaged") that can go: absolute, plain paths of a
    session's folder (…/sandbox-ai/sessions/NAME), at most DAMAGED_MOST - anything else it names is left alone."""
    result = result if isinstance(result, dict) else {}
    found = []
    for path in result.get("damaged") if isinstance(result.get("damaged"), list) else []:
        if isinstance(path, str) and len(path) <= 1000 and DAMAGED_FOLDER.fullmatch(path) and \
                os.path.normpath(path) == path and path == printable(path) and path not in found:
            found.append(path)
    return found[:DAMAGED_MOST]


def damaged_lines(folders):
    return [tr("the damaged session folder {path} (its session.json cannot be read)", path=printable(str(path)))
            for path in folders]


def remove_damaged(folders):
    """Remove the damaged session FOLDERS of this machine (in a thread): each only when it is a folder of sandbox-ai's
    own sessions here whose session.json still cannot be read as a record - never a link, never a session that reads
    again. ([removed], [(path, why not)])."""
    sessions = backend.state_dir() / "sessions"
    removed, failed = [], []
    for path in folders:
        folder = Path(path)
        try:
            if folder.parent != sessions or folder.is_symlink() or not folder.is_dir():
                raise ValueError("not a session folder of this machine")
            try:
                readable = isinstance(json.loads((folder / "session.json").read_text()), dict)
            except (OSError, ValueError, RecursionError):
                readable = False
            if readable:
                raise ValueError("its session.json can be read again")
            shutil.rmtree(folder)
            removed.append(path)
        except (OSError, ValueError, RecursionError) as exc:
            failed.append((path, error_words(exc, named=False)))
    return removed, failed


def gc_pending_lines(result):
    """What `sandbox-ai gc --json` does not remove yet, one escaped line each: the kept starts the default expiry
    removes later (no keep_days there: unused for 90 days, 14 days after it was first said), and how to keep them."""
    result = result if isinstance(result, dict) else {}
    expiring = [e for e in result.get("expiring") or [] if isinstance(e, dict)]
    lines = [tr("not yet: the kept start {name} (last used {time}) goes from {date} on", name=printable(str(e.get("name"))),
                time=history_time(e.get("last_used")), date=history_time(e.get("removed_from"))) for e in expiring]
    expiry = result.get("expiry") if isinstance(result.get("expiry"), dict) else {}
    if expiring or any(isinstance(e, dict) and e.get("expiry") == "default" for e in result.get("removed") or []):
        lines.append(tr("Kept starts unused for more than {days} days are removed with their HOME by Clean up… and the "
                        "daily pass (sandbox-ai's default there: no keep_days); to keep them, resume them, or switch it "
                        "off: keep_days 0 in the host's defaults", days=printable(str(expiry.get("days") or 90))))
    return lines


def bytes_text(size):
    """A size in bytes as 1.5 GiB (files.size_text: the language's decimal mark)."""
    from .files import size_text as text
    return text(size if isinstance(size, (int, float)) and not isinstance(size, bool) else 0)


USAGE_PARTS = {"starts": N_("Starts (kept HOMEs)"), "logs": N_("Logs"), "mcp": N_("MCP servers"),
               "history": N_("Histories"), "checkpoints": N_("Workspace checkpoints"),
               "launcher_log": "launcher.log", "state_other": N_("Other state"),
               "data": N_("Data"), "cache": N_("Cache"), "config": N_("Configuration"),
               "runtime": N_("Runtime folders"), "podman_images": N_("Podman images"),
               "podman_volumes": N_("Podman volumes"), "podman_containers": N_("Podman containers")}
# What is in a kept HOME, by kind (sandbox-ai gc --usage --detail; statedirs.HOME_KINDS)
HOME_KINDS = {"caches": N_("download caches"), "toolchains": N_("toolchains"), "agent": N_("agent state"),
              "build": N_("build output and temp"), "other": N_("other (the agent's work)")}


# Podman's images by what they are to sandbox-ai (statedirs.IMAGE_GROUPS)
IMAGE_GROUPS = {"in_use": N_("a container uses them"), "sandbox_used": N_("sandbox-ai's, kept starts use them"),
                "sandbox_roles": N_("sandbox-ai's browser, VPN, Cairn, team; your services"),
                "sandbox_unused": N_("sandbox-ai's, no kept start uses them (sandbox-ai gc --images=old)"),
                "sandbox_unnamed": N_("sandbox-ai's without a name (sandbox-ai gc --images)"),
                "other_unnamed": N_("other software's without a name (sandbox-ai gc --images=prune)"),
                "intermediate": N_("layers images are built on"),
                "other": N_("other software's (base images, yours)")}


UPDATE_EVERY_SECONDS = 3600  # while the app runs: whether the update mode's daily check is due, asked this often
UPDATE_ANNOUNCED = "update-announced"  # state.json: the newer release the app's notification has told already
STORAGE_FIRST_SECONDS = 120  # the storage check at the app's start: after this long (the window comes first)
# What runs here and has an update (sandbox-ai outdated --check): first after this long, then this often - the command
# reads the catalogs at most every 6 hours itself (outdated.READ_EVERY), so most runs read nothing over the network.
OUTDATED_FIRST_SECONDS = 180
OUTDATED_EVERY_SECONDS = 1800
OUTDATED_READ_EVERY = 6 * 3600  # sandbox-ai outdated --check reads its catalogs at most this often (outdated.READ_EVERY)
OUTDATED_ASKED = "outdated-asked"  # state.json: the updates of what runs the app asked about already (mode ask)
STORAGE_EVERY_SECONDS = 3600  # then whether it is due is asked this often


def storage_notice(result, host=LOCAL):
    """The storage check's notice (None: nothing to say): what could be freed above the threshold, the starts that
    grew more than the growth limit, what the storage rules did - numbers and names only, each escaped; HOST's
    (another host's check, storage_hosts.py) named."""
    result = result if isinstance(result, dict) else {}
    parts = []
    total = result.get("total")
    if result.get("above") is True and isinstance(total, int):
        parts.append(tr("{size} could be freed on this machine: Optimize… shows how.", size=bytes_text(total))
                     if host == LOCAL else
                     tr("{size} could be freed on {host}: Optimize… shows how.", size=bytes_text(total),
                        host=printable(host)))
    grew = [entry for entry in result.get("grew") or [] if isinstance(entry, dict)]
    if grew:
        parts.append(tr("Grew since the last check: {starts}", starts=", ".join(
            f"{printable(str(entry.get('name')))} +{bytes_text(entry.get('bytes') or 0)}" for entry in grew[:5])))
    said = [entry for entry in result.get("said") or [] if isinstance(entry, dict)]
    if said:
        from .storage_view import RULE_TITLES, size_text
        parts.append(tr("The storage rules acted {count} time(s): {what}", count=len(said), what="; ".join(
            tr(RULE_TITLES[entry["rule"]], name=printable(str(entry.get("name"))), size=size_text(entry.get("bytes")))
            if entry.get("rule") in RULE_TITLES else printable(str(entry.get("name"))) for entry in said[:6])))
    return "\n".join(parts) or None


def storage_of(instance):
    """{"bytes", "growth", "measured", "since"} of INSTANCE's size at the last storage check (sandbox-ai gc --check;
    list --json's "storage", this machine's from its history), or None - numbers and times only."""
    found = (getattr(instance, "record", None) or {}).get("storage")
    if not isinstance(found, dict) or not isinstance(found.get("bytes"), int) or isinstance(found["bytes"], bool):
        return None
    growth = found.get("growth")
    return {"bytes": found["bytes"],
            "growth": growth if isinstance(growth, int) and not isinstance(growth, bool) else None,
            "measured": found.get("measured") if isinstance(found.get("measured"), str) else None,
            "since": found.get("since") if isinstance(found.get("since"), str) else None}


def storage_cell(instance):
    """The Size column: the start's size at the last storage check ("" before one)."""
    found = storage_of(instance)
    return bytes_text(found["bytes"]) if found else ""


def storage_tip(found):
    """The Size column's words in the row's tooltip: when it was measured, and the growth since the check before."""
    when = local_time(found["measured"]) if found.get("measured") else "?"
    text = tr("Size at the storage check of {time}: {size}", time=when, size=bytes_text(found["bytes"]))
    if found.get("growth") is not None:
        growth = found["growth"]
        text += "; " + tr("{growth} since the check of {time}", time=local_time(found["since"]) if found.get("since")
                          else "?", growth=("+" if growth >= 0 else "-") + bytes_text(abs(growth)))
    return text


def kinds_text(kinds):
    """A HOME's size by kind ({kind: bytes}) as "download caches 1 GiB, agent state 30 MiB", the biggest first."""
    kinds = kinds if isinstance(kinds, dict) else {}
    found = sorted(((kind, value) for kind, value in kinds.items() if kind in HOME_KINDS
                    and isinstance(value, int) and not isinstance(value, bool) and value > 0), key=lambda kv: -kv[1])
    return ", ".join(f"{tr(HOME_KINDS[kind])} {bytes_text(value)}" for kind, value in found)


def detail_lines(result):
    """What `sandbox-ai gc --usage --detail --json` says, one escaped line each: every kept HOME by kind, the biggest
    first, with its biggest items; the total by kind."""
    result = result if isinstance(result, dict) else {}
    homes = [item for item in result.get("starts") or [] if isinstance(item, dict)]
    total = sum(item["bytes"] for item in homes if isinstance(item.get("bytes"), int))
    lines = [tr("The HOMEs by kind: {size} in {count} start(s)", size=bytes_text(total), count=len(homes))]
    scan = result.get("scan") if isinstance(result.get("scan"), dict) else {}
    if scan.get("partial"):
        lines.append(tr("(measured only in part: it took too long)"))
    if kinds_text(result.get("kinds")):
        lines.append(tr("All together: {kinds}", kinds=kinds_text(result.get("kinds"))))
    for item in homes[:20]:
        lines.append("")
        lines.append(f"{printable(str(item.get('name')))} ({printable(str(item.get('state') or '?'))}): "
                     f"{bytes_text(item.get('bytes'))}")
        if item.get("busy"):
            lines.append("  " + tr("not read: another command is starting, stopping or changing it"))
            continue
        if kinds_text(item.get("kinds")):
            lines.append("  " + kinds_text(item.get("kinds")))
        entries = [entry for key in ("items", "other") if isinstance(item.get(key), list) for entry in item[key]
                   if isinstance(entry, dict) and isinstance(entry.get("bytes"), int)]
        entries.sort(key=lambda entry: -entry["bytes"])
        if entries:
            lines.append("  " + tr("biggest: {items}", items=", ".join(
                f"{printable(str(entry.get('path')))} {bytes_text(entry['bytes'])}" for entry in entries[:4])))
    if len(homes) > 20:
        lines.append(tr("… and {count} more", count=len(homes) - 20))
    return lines


def usage_lines(result):
    """What `sandbox-ai gc --usage --json` says, one escaped line each: the total, the starts with their HOME's biggest
    folders, the log folders, the other parts, Podman, and what Clean up… would free."""
    result = result if isinstance(result, dict) else {}
    parts = result.get("parts") if isinstance(result.get("parts"), dict) else {}

    def part(key):
        value = parts.get(key)
        return value if isinstance(value, dict) else {}

    def items(value, limit=8):
        found = value.get("items")
        return [item for item in found if isinstance(item, dict)][:limit] if isinstance(found, list) else []
    summary = result.get("summary") if isinstance(result.get("summary"), dict) else {}
    lines = [tr("What sandbox-ai keeps there: {size}", size=bytes_text(summary.get("total") or result.get("total")))]
    scan = result.get("scan") if isinstance(result.get("scan"), dict) else {}
    if scan.get("partial"):
        lines.append(tr("(measured only in part: it took too long)"))
    rows = [row for row in summary.get("rows") or [] if isinstance(row, dict)]
    if rows:  # (sandbox-ai 0.1.98 on: the overview, biggest first)
        lines.append(tr("Overview, biggest first (reclaimable: what Clean up with the caches… frees):"))
        for row in rows[:8]:
            share = row.get("share") if isinstance(row.get("share"), (int, float)) else 0
            lines.append("  " + tr("{part} {size} ({share} %)", part=tr(USAGE_PARTS.get(row.get("key"), ""))
                                   or printable(str(row.get("title"))), size=bytes_text(row.get("bytes")),
                                   share=f"{share:.0f}")
                         + (", " + tr("{size} reclaimable", size=bytes_text(row["reclaimable"]))
                            if row.get("reclaimable") else ""))
    starts = part("starts")
    lines += ["", tr("Starts: {size} in {count} start(s)", size=bytes_text(starts.get("bytes")),
                     count=starts.get("count") or 0)]
    for item in items(starts):
        home = item.get("home") if isinstance(item.get("home"), dict) else {}
        state = printable(str(item.get("state") or "?")) + (", " + tr("kept") if item.get("keep") else "") + \
            (", " + tr("packed (gc --pack; unpacked when resumed)") if item.get("packed") else "")
        lines.append(f"  {bytes_text(item.get('bytes'))}  {printable(str(item.get('name')))} ({state}"
                     + (", " + tr("last used {time}", time=history_time(item.get("last_used")))
                        if item.get("last_used") else "") + ")")
        biggest = [f"{printable(str(e.get('path')))} {bytes_text(e.get('bytes'))}"
                   for e in (home.get("biggest") or [])[:4] if isinstance(e, dict)]
        if biggest:
            lines.append("      " + tr("HOME: {folders}", folders="; ".join(biggest)))
        kinds = kinds_text(home.get("kinds"))
        if kinds:
            lines.append("      " + tr("by kind: {kinds}", kinds=kinds))
    logs = part("logs")
    lines += ["", tr("Logs: {size} in {count} log folder(s)", size=bytes_text(logs.get("bytes")),
                     count=logs.get("count") or 0)]
    for item in items(logs):
        kinds = item.get("kinds") if isinstance(item.get("kinds"), dict) else {}
        shown = ", ".join(f"{printable(str(kind))} {bytes_text(value.get('bytes'))}"
                          for kind, value in list(kinds.items())[:4] if isinstance(value, dict))
        lines.append(f"  {bytes_text(item.get('bytes'))}  {printable(str(item.get('name')))}: {shown}")
    others = [(key, title) for key, title in (("mcp", tr("MCP servers")), ("history", tr("Histories")),
                                              ("checkpoints", tr("Workspace checkpoints")),
                                              ("launcher_log", "launcher.log"), ("state_other", tr("Other state")),
                                              ("data", tr("Data")), ("cache", tr("Cache")),
                                              ("config", tr("Configuration"))) if part(key)]
    lines += ["", "; ".join(f"{title} {bytes_text(part(key).get('bytes'))}" for key, title in others)]
    podman = result.get("podman") if isinstance(result.get("podman"), dict) else None
    if podman:
        lines.append(tr("Podman: {parts}", parts="; ".join(
            tr("{kind} {size} ({reclaimable} reclaimable)", kind=printable(str(kind)), size=bytes_text(value.get("bytes")),
               reclaimable=bytes_text(value.get("reclaimable")))
            for kind, value in podman.items() if kind in ("images", "containers", "volumes")
            and isinstance(value, dict))))
        groups = podman.get("groups") if isinstance(podman.get("groups"), dict) else {}
        found = groups.get("groups") if isinstance(groups.get("groups"), dict) else {}
        shown = sorted(((key, value) for key, value in found.items() if key in IMAGE_GROUPS
                        and isinstance(value, dict) and value.get("count")),
                       key=lambda kv: -(kv[1].get("bytes") if isinstance(kv[1].get("bytes"), int) else 0))
        if shown:
            lines.append(tr("Podman's images by what they are to sandbox-ai:"))
            lines += ["  " + tr("{what}: {count}, {size}", what=tr(IMAGE_GROUPS[key]),
                                count=value.get("count"), size=bytes_text(value.get("bytes"))) for key, value in shown]
    would = result.get("would_free") if isinstance(result.get("would_free"), dict) else {}

    def entry(key):
        value = would.get(key)
        return value if isinstance(value, dict) else {}
    lines += ["", tr("What a clean-up would free:"),
              "  " + tr("Clean up…: the leftovers of {count} ended start(s), {size}",
                        count=entry("leftovers").get("count") or 0, size=bytes_text(entry("leftovers").get("bytes"))),
              "  " + tr("Clean up…: {size} of logs compressed, about {saves} freed (measured on a sample of each "
                        "kind; nothing removed)", size=bytes_text(entry("compress").get("bytes")),
                        saves=bytes_text(entry("compress").get("saves"))),
              "  " + tr("Clean up with the caches…: the download caches in {count} kept HOME(s), {size}",
                        count=entry("caches").get("count") or 0, size=bytes_text(entry("caches").get("bytes")))]
    expiry = entry("expiry")
    if expiry.get("origin") == "default":
        names = ", ".join(printable(str(name)) for name in (expiry.get("names") or [])[:5])
        lines.append("  " + tr("Clean up… and the daily pass: {count} kept start(s) unused for more than {days} days, "
                               "with their HOME, {size}", count=expiry.get("count") or 0,
                               days=printable(str(expiry.get("days"))), size=bytes_text(expiry.get("bytes")))
                     + (f" ({names})" if names else ""))
        lines.append("      " + (tr("sandbox-ai's default (no keep_days there): removed from {time} on; switch it "
                                    "off: keep_days 0 in the host's defaults", time=history_time(expiry["removed_from"]))
                                 if expiry.get("removed_from") else
                                 tr("sandbox-ai's default (no keep_days there): removed only from 14 days after "
                                    "this is first shown; switch it off: keep_days 0 in the host's defaults")))
    elif expiry.get("origin") == "off":
        lines.append("  " + tr("Kept starts never expire there (keep_days 0)"))
    for older in would.get("logs_older_than") or []:
        if isinstance(older, dict) and older.get("count"):
            lines.append("  " + tr("sandbox-ai gc --logs-older-than {days}: {count} log folder(s) not written for that "
                                   "long, {size}", days=older.get("days"), count=older.get("count"),
                                   size=bytes_text(older.get("bytes"))))
    for older in would.get("older_than") or []:
        if isinstance(older, dict) and older.get("count"):
            lines.append("  " + tr("keep_days {days}: {count} kept start(s) unused for longer, "
                                   "with their HOME, {size}", days=older.get("days"), count=older.get("count"),
                                   size=bytes_text(older.get("bytes"))))
    if entry("images").get("count"):
        lines.append("  " + tr("sandbox-ai gc --images: {count} image(s) a rebuild left without a name, {size}",
                               count=entry("images")["count"], size=bytes_text(entry("images").get("bytes"))))
    return lines


def log_instance_changes(page, host, instances):
    """What changed on HOST since its last good read, into the log once per change (INFO): a sandbox that appeared,
    whose state changed (running, paused, stopped, failed...), or that is no longer listed. A read that failed changes
    nothing here (said by host_read and apply)."""
    seen = page.__dict__.setdefault("logged_states", {})
    now = {i.key: (i.kind, i.name, i.state) for i in instances if i.host == host}
    ended = [i for i in instances if i.host == host and i.state == "stopped" and i.key in seen
             and seen[i.key][2] in ("running", "paused", "starting")]
    # Orphaned since the last look - or seen so at the first (the app started after it happened): told at once, as
    # an error with what ended its supervisor (hotfix 0.2.90: "I only ever notice by chance")
    orphaned = [i for i in instances if i.host == host and i.state == "orphaned" and i.kind != "mcp"
                and (seen.get(i.key) or (None, None, None))[2] != "orphaned"]
    for key, (kind, name, state) in now.items():
        before = seen.get(key)
        if before is None or before[2] != state:
            applog.log("INFO", "sandboxes", f"{kind} {printable(name)} on {printable(host)}: "
                       + (f"{before[2] or '?'} -> {state or '?'}" if before is not None
                          else f"{state or '?'} (listed)"))
    for key in [k for k, v in seen.items() if v[3] == host and k not in now]:
        kind, name, state, _ = seen.pop(key)
        applog.log("INFO", "sandboxes", f"{kind} {printable(name)} on {printable(host)}: no longer listed "
                                        f"(was {state or '?'})")
    seen.update({key: (*value, host) for key, value in now.items()})
    if ended and hasattr(page, "note_ends"):  # (why_view.EndNotices: one notification for ends close in time)
        page.note_ends(host, ended)
    if orphaned and hasattr(page, "note_orphans"):
        page.note_orphans(host, orphaned)
    if hasattr(page, "orphans_now"):  # (a notice of starts no longer orphaned - stopped, resumed - goes)
        page.orphans_now(host, {key: state for key, (_, _, state) in now.items()})


# A running session whose tmux session has ended (sessions.terminal_state "ended"): what its row and Attach say.
NO_AGENT = N_("Its tmux session has ended - the agent and its shell window - but its sandbox has not: there is no agent "
              "to attach to any more. Stop it, then Resume continues it. The end of its log:")


def terminal_of(instance):
    """"starting", "missing" or "ended" for a running start whose terminal is not there yet, that runs without one,
    or whose tmux session has ended (the record's "terminal": sessions.terminal_state, list --json); None otherwise."""
    record = getattr(instance, "record", None) or {}
    found = record.get("terminal") if isinstance(record, dict) else None
    return found if getattr(instance, "state", None) == "running" and found in ("starting", "missing", "ended") \
        else None


def attach_why_of(instance):
    """Why the running start INSTANCE (of the Sessions page) has no terminal to attach to, in the app's language;
    "" when it has: another host's says it (list --json there: attachable, attach_why), this machine's as the
    Sessions page's Attach decides (a session with tmux, running, whose terminal is there)."""
    record = instance.record if isinstance(instance.record, dict) else {}
    if getattr(instance, "host", LOCAL) != LOCAL:
        entry = {**record, "kind": record.get("kind") or instance.kind, "state": record.get("state") or instance.state}
        if terminal.attachable(entry):  # (also an older host's running session, which says no "attachable")
            return ""
        why = entry.get("attach_why")
        if why not in terminal.ATTACH_WHY and entry.get("state") == "paused" and entry.get("kind") not in ("mcp", "run"):
            why = "paused"
        return attach_fix(instance, why, terminal.attach_why(entry))
    state, found = instance.state, terminal_of(instance)
    if instance.kind == "mcp":
        why = "mcp"
    elif state == "paused":
        why = "paused"
    elif state != "running":
        why = "stopped"
    elif instance.kind != "session" or getattr(instance, "foreground", False):
        why = "foreground"
    elif found == "starting":
        return starting_fix(instance, tr("Its terminal is not there yet (it is starting): try again in a moment."))
    elif found in ("missing", "ended"):
        why = "no-terminal" if found == "missing" else "ended"
    else:
        return ""
    return attach_fix(instance, why, terminal.attach_why({"attach_why": why}))


def attach_fix(instance, why, text):
    """TEXT (why INSTANCE has no terminal to attach to: WHY, a key of terminal.ATTACH_WHY) with what fixes it from
    here (live_fixes.reason): a paused start is resumed after one question, one that runs without its terminal or
    whose agent ended is restarted as it is (the one restart question) - then what was asked for. Audit r3 A4, A5:
    "Paused: resume it to attach.", "Stop it and start it again." with nothing to press."""
    from . import live_fixes
    if not text or why not in ("paused", "no-terminal", "ended") or instance.kind != "session":
        return text
    return live_fixes.reason(text, getattr(instance, "host", LOCAL) or LOCAL, instance.name,
                             restart=why != "paused")


def starting_fix(instance, text):
    """TEXT (INSTANCE's terminal is not there yet) with the wait as its fix: what was asked for is done once the
    Sessions page lists its terminal (a minute at most) - never "try again in a moment"."""
    from . import live_fixes

    def maker(widget, again=None):
        def ready():
            page = getattr(widget.window(), "sandboxes", None)
            found = (getattr(page, "instances", None) or {}).get(instance.key)
            return found is not None and found.state == "running" and terminal_of(found) is None

        def fix():
            from .ui_hooks import short_notice
            short_notice(widget, tr("Attach"), tr("Waiting for the terminal of {name}…", name=printable(instance.name)))
            live_fixes.wait_then(widget, ready, lambda: live_fixes._go_on(widget, again), seconds=60)
        return fix
    return live_fixes.with_fix(text, maker)


def running_session(window, argv):
    """The session of this machine a start ARGV (sandbox-ai AGENT ... --session NAME, NAME before --) would start
    again while WINDOW's Sessions page knows it running, of that agent, with a terminal to attach to; else None."""
    agent = started_agent(argv)
    options = list(argv[:argv.index("--")] if "--" in argv else argv)
    if agent is None or "--session" not in options or options.index("--session") + 1 >= len(options):
        return None
    name = options[options.index("--session") + 1]
    built = getattr(window, "built", None)
    page = built("sandboxes") if callable(built) else None
    for instance in (getattr(page, "instances", None) or {}).values():
        if instance.kind == "session" and getattr(instance, "host", LOCAL) == LOCAL and \
                name in (instance.name, instance.session) and instance.state == "running" and \
                instance.agent == agent and not instance.foreground:
            return instance
    return None


def started_agent(argv):
    """The agent a sandbox-ai command line starts (sandbox-ai AGENT ...), or None (build, login, images ...)."""
    for index, token in enumerate(argv):
        if os.path.basename(str(token)) in ("main.py", "sandbox-ai"):
            following = argv[index + 1] if index + 1 < len(argv) else None
            return following if following in backend.AGENTS else None
    return None
