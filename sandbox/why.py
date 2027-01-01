#!/usr/bin/env python3
"""sandbox-ai why: why a sandbox ended - when, by what, the last lines of its supervisor and agent, and what to do.

  sandbox-ai why NAME [--json]     one start (its name, id or run id)
  sandbox-ai why [--json]          every start that ended in the last hour; starts that ended within a few seconds of
                                   each other are said together, with what this host shows now (a cause outside them)
  sandbox-ai why --hosts [--json]  also each host of `sandbox-ai hosts` (its own why, over SSH): starts on different
                                   hosts that ended within a minute of each other are said together

What it reads: the start's exit.json ("ended_by", "evidence", "last_commands": its launcher's word at the end - the agent's exit, a
signal, the kernel's OOM killer, the memory guard), stopped.json (who stopped it), tmux/ended (the agent's own exit
status), its supervisor.log; and for starts that ended together: this host's boot time, the user session and
linger, memory pressure, whether Podman and DNS answer now. What cannot be known after the fact or without root is
said as unknown, with what was seen.

Standard library only.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
_modules = {}
WINDOW = 3600  # seconds: without a NAME, the starts that ended this long ago at most
HOSTS_AT_ONCE = 8  # --hosts: hosts asked side by side (as hosts list asks them)


def module(name):
    if name not in _modules:
        spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_why", HERE / f"{name}.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _modules[name] = loaded
    return _modules[name]


def starts():
    return module("starts")


def read_json(path):
    try:
        with open(path, "rb") as stream:
            found = json.loads(stream.read(65536))
    except (OSError, ValueError, RecursionError):
        return None
    return found if isinstance(found, dict) else None


def answer(entry, tail_lines=8):
    """{"name", "state", "ended", "ended_by", "evidence", "words", "help", "supervisor_tail"} of the start ENTRY
    (starts.entries' row)."""
    s, cause = starts(), module("endcause")
    sessions = s.module("sessions")
    name = str(entry.get("name"))
    directory = Path(entry["directory"]) if entry.get("directory") else None
    result = {"name": name, "state": entry.get("state"), "ended": entry.get("ended")}
    if entry.get("state") not in ("stopped", "orphaned"):
        return {**result, "ended_by": None, "evidence": f"it has not ended: it is {entry.get('state')}"}
    data = sessions.load(entry["id"]) if directory else {}
    run = data.get("run") if isinstance(data, dict) and isinstance(data.get("run"), str) else None
    facts = cause.read_record(directory, cause.END_FACTS, run=run) if directory and run else None
    record = read_json(directory / "exit.json") if directory else None
    if facts and isinstance(record, dict) and record.get("run") not in (None, facts.get("run")):
        result["ended"] = None  # (exit.json is the run before's: when this one ended was not recorded)
    failed = sessions.start_error(directory) if directory else None  # (what ended its last start: its cause)

    def explained(look=lambda seen: look(seen, directory)):
        return cause.explain(record, start_error=failed,
                             stop=sessions.stop_reason(entry["id"], data) if directory else None,
                             tmux=sessions.tmux_ended(entry["id"]) if directory else None, facts=facts,
                             words=cause.read_record(directory, cause.LAST_WORDS, run=run) if directory and run
                             else None,
                             supervisor_end=s.module("liveness").supervisor_end(directory, run=run)
                             if directory and run else None,
                             boot=cause.boot_time(), look=look)
    tail = sessions.log_tail(directory, tail_lines) if directory else ""
    shown, warnings = last_lines(tail.splitlines())

    def extras(found):  # (what the life signs proved: lifesigns.diagnose through endcause.silent_end - 0.2.91)
        return {key: found[key] for key in ("cause_text", "alive_text", "findings", "journal_unreadable", "user")
                if found.get(key) not in (None, [])}
    if entry.get("state") == "orphaned":  # its supervisor ended, its sandbox runs on: why the supervisor ended
        # (what was seen the moment it was first found so, kept: sessions.orphan_cause; one that is no record's
        # word yet is looked at again here with the kernel's journal, which no listing reads)
        orphan = sessions.orphan_cause(entry["id"], data, deep=True) if directory and isinstance(data, dict) else None
        if orphan:
            return {**result, "ended_by": None, "orphaned_cause": orphan,
                    "evidence": f"its sandbox runs on without its supervisor, which ended {cause.orphan_when(orphan)}: "
                                f"{orphan['words']} - {orphan['evidence']}",
                    "help": cause.orphan_help(orphan, name), "supervisor_tail": orphan.get("log") or shown,
                    "warnings": warnings, **{key: orphan[key] for key in ("alive_text", "findings",
                                                                          "journal_unreadable", "user") if orphan.get(key)}}
        found = explained()
        return {**result, "ended_by": None, "evidence": "its sandbox runs on without its supervisor: "
                + found["evidence"] + f"; save your work in it, then: sandbox-ai stop {name}",
                "supervisor_tail": shown, "warnings": warnings, **extras(found),
                **({"cause": found["ended_by"]} if found["ended_by"] != "unknown" else {})}
    found = explained()
    provider = cause.provider_of(facts, run) if facts else None  # its model API's last answers (its connection log)
    commands = last_commands(found, record, facts, run, entry, data) if directory else []
    help_text = ((cause.provider_help(provider, entry.get("agent") or "AGENT", name)
                  if found["ended_by"] in cause.PROVIDER_ENDS else None)
                 or cause.help_for(found, name, bool(commands)))
    if found["ended_by"] == "agent-exit" and not shown:  # (no line of its log says why: never "its last lines say why")
        help_text = help_text.replace("its last lines say why; ", "")
    return {**result, "ended_by": found["ended_by"], "provider": provider, "last_commands": commands,
            "evidence": found["evidence"] + (f"; {provider}" if provider else ""),
            "words": cause.WORDS[found["ended_by"]],
            "help": help_text, "supervisor_tail": shown, "warnings": warnings, **extras(found),
            **({"start_error": failed} if failed and found["ended_by"] == "start-failed" else {})}


def last_lines(lines):
    """(errors, warnings) of a start's last LINES of its supervisor.log: the lines that look like an error (not its notes,
    its privacy listings, its progress, "MCP server ... stopped"), at most 5; its warnings, each once, short."""
    sessions = starts().module("sessions")
    errors = []
    for line in lines:
        text = sessions.failure_text(line)
        if (text.startswith(sessions.NOT_THE_FAILURE) or text.startswith("warning:") or " stopped" in text
                and text.startswith(("sandbox-ai mcp:", "MCP server"))):
            continue
        if sessions.LOOKS_LIKE_AN_ERROR.search(text) and text not in errors:
            errors.append(text)
    warnings, _ = sessions.failure_warnings(lines)
    return errors[-5:], warnings


def last_commands(found, record, facts, run, entry, data):
    """The agent's last shell commands when a signal its supervisor did not get ended it (endcause.AGENT_SIGNAL_TEXT):
    those its launcher kept in exit.json, else read now from the start's kept HOME (a run before 0.2.62), since the
    run started; secrets in them masked. [] for any other end."""
    cause = module("endcause")
    if found.get("ended_by") != "signal" or cause.AGENT_SIGNAL_TEXT not in str(found.get("evidence") or ""):
        return []
    if isinstance(record, dict) and isinstance(record.get("last_commands"), list) and record.get("run") in (None, run):
        return [item for item in record["last_commands"] if isinstance(item, dict)]
    s = starts()
    try:
        home = s.module("sessions").home_dir(entry["id"], data if isinstance(data, dict) else {})
    except (ValueError, KeyError, OSError):
        return []
    since = (facts or {}).get("started")
    try:  # (the agent's HOME is its own: whatever is in it, `why` still answers)
        found_commands = cause.agent_commands(home, since=since if isinstance(since, (int, float)) else None,
                                              width=4000)
    except Exception:  # noqa: BLE001 - a HOME it cannot read: why answers without the commands
        return []
    hide = getattr(getattr(s.launcher(), "RUNTIME", None), "redact_log_line", lambda text: text)
    return [{"at": item["at"], "command": hide(item["command"])[:300]} for item in found_commands]


def look(facts, directory=None, host_checks=True):
    """What proves how a supervisor that ended without a word ended (endcause.explain's LOOK: lifesigns.diagnose):
    its start's DIRECTORY (crash.log, its heartbeat) and sandbox-ai's own kills, and - HOST_CHECKS - what this host
    shows: the kernel's and the OOM daemons' journal, its unit, a logout, a coredump (Linux), a crash report and
    macOS's memory kills (a Mac). Only the files with SANDBOX_AI_WHY_NO_HOST_CHECKS=1 (the tests)."""
    checks = host_checks and os.environ.get("SANDBOX_AI_WHY_NO_HOST_CHECKS") != "1"
    try:
        return module("lifesigns").diagnose(facts, directory, platform=None if checks else "files")
    except Exception as exc:  # noqa: BLE001 - why answers without them, and says so
        return {"findings": [{"check": "diagnose", "state": "unreadable",
                              "text": f"the checks ({type(exc).__name__}: {str(exc)[:200]})"}]}


def journal_fix_offered(entry, result):
    """The system journal could not be read (RESULT "journal_unreadable"): on a terminal its fix asked once - sudo
    usermod -aG systemd-journal USER, sudo asks for the password itself - then RESULT again (read now through the
    group); elsewhere (the app, the web: they run what this says in a terminal) the fix block. RESULT, as it is now."""
    if not result.get("journal_unreadable"):
        return result
    fixes, life = module("fixes"), module("lifesigns")
    user = result.get("user") or life.user_name()
    fix = life.journal_fix(user)
    if fixes.on_terminal():
        if fixes.choice_asked(f"let {user} read the system journal, so that this can see what ended it "
                              f"({' '.join(fix['commands'][0])})"):
            if fixes.run_one(fix["commands"][0], True)[0] == 0:
                return {**answer(entry), "journal_asked": True}
        return {**result, "journal_asked": True}
    return result


def journal_fix_block(result):
    """The fix block (fixes.refusal) of a system journal that could not be read, where it was not asked: what the app
    and the web run in a terminal of that host, where sudo asks. None when there is nothing to say."""
    if not result.get("journal_unreadable") or result.get("journal_asked"):
        return None
    life = module("lifesigns")
    fix = life.journal_fix(result.get("user") or life.user_name())
    return module("fixes").refusal("The system journal is not readable for you: what ended it may be written there.",
                                   [fix], flag=None, again="ask again")


def recent(found, now=None, window=WINDOW):
    """The stopped starts of FOUND (starts.entries) that ended within WINDOW seconds before NOW."""
    now = time.time() if now is None else now
    cause = module("endcause")

    def when(entry):  # its end, else - nobody recorded it - its run's start (END_FACTS)
        try:
            data = starts().module("sessions").load(entry["id"])
        except (OSError, ValueError):
            data = {}
        facts = cause.read_record(entry["directory"], cause.END_FACTS, run=data.get("run")) or {}
        ended = cause.seconds_of(entry.get("ended"))
        started = facts.get("started") if isinstance(facts.get("started"), (int, float)) else None
        return started if started is not None and (ended is None or started > ended) else ended
    return [entry for entry in found if entry.get("state") == "stopped" and entry.get("directory")
            and when(entry) is not None and now - when(entry) <= window]


def podman_answers():
    import subprocess
    try:
        return subprocess.run(["podman", "info", "--format", "{{.Host.Arch}}"], capture_output=True, timeout=10,
                              stdin=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def dns_answers():
    lookup = starts().module("name_lookup")  # (what the launcher's load_name_lookup_module loads: by path, nothing else)
    return bool(lookup.resolved(lookup.look_up(["api.anthropic.com", "api.openai.com"], budget=4.0, name_time=3.0,
                                               tries=1)))


def together_text(group, evidence):
    """The line for starts that ended together (GROUP: [(name, time)]), with EVIDENCE (endcause.host_evidence)."""
    cause = module("endcause")
    first, last = cause.seconds_of(group[0][1]), cause.seconds_of(group[-1][1])
    clock = time.strftime("%H:%M:%S", time.localtime(first))
    head = (f"{len(group)} starts ended at {clock} within {max(1, round(last - first))} s of each other "
            f"({', '.join(name for name, _ in group)}): a cause outside them - not each one's own")
    return head + ("; what this host shows now: " + "; ".join(evidence) if evidence else "")


def checks():
    """The host checks for starts that ended together (none when SANDBOX_AI_WHY_NO_HOST_CHECKS=1: the tests)."""
    if os.environ.get("SANDBOX_AI_WHY_NO_HOST_CHECKS") == "1":
        return {"podman_answers": None, "dns_answers": None}
    return {"podman_answers": podman_answers, "dns_answers": dns_answers}


def grouped(result):
    """The cause a group of ends counts RESULT by: an agent's own end after its provider refused it is not its own."""
    return "provider" if result.get("ended_by") == "agent-exit" and result.get("provider") else result.get("ended_by")


def other_hosts(ask=None):
    """{host: {"ended": [...]} | {"error": text}}: `sandbox-ai why --json` of each host in the hosts list (over SSH;
    ASK(name) for the tests)."""
    hosts = starts().module("hosts")
    names = [entry["name"] for entry in hosts.entries() if entry.get("kind") != "local"]

    def one(name):
        try:
            answer = (ask or (lambda name: hosts.run_json(name, ["why", "--json"], timeout=60)))(name)
            return {"ended": [row for row in answer.get("ended") or [] if isinstance(row, dict)]}
        except Exception as exc:  # noqa: BLE001 - a host that does not answer is said so
            return {"error": str(exc)[:300]}
    if len(names) < 2:
        return {name: one(name) for name in names}
    # The hosts asked side by side (performance round 0.2.92, remote: 3 hosts 100 ms away, 2.9 -> 1.0 s; each waited
    # for the one before), the answer in the list's order as before.
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(min(HOSTS_AT_ONCE, len(names))) as pool:
        return dict(zip(names, pool.map(one, names)))


def main(argv, out=print):
    p = argparse.ArgumentParser(prog="sandbox-ai why", description="Why a sandbox ended: when, by what, its last "
                                "lines, what to do; without NAME every start that ended in the last hour.")
    p.add_argument("name", nargs="?", metavar="NAME", help="a start's name, id or run id")
    p.add_argument("--json", action="store_true", help="the answer as JSON")
    p.add_argument("--hosts", action="store_true", help="also every host of sandbox-ai hosts (over SSH): starts on "
                   "different hosts that ended within a minute of each other")
    args = p.parse_args(argv)
    s = starts()
    printable = s.launcher_printable  # (sessions.printable: the launcher's, without loading it)
    found = s.entries(True)
    if args.name:
        try:
            entry = s.find(args.name, found)
        except ValueError as exc:  # (not there: deleted, renamed, a typo - one line, class review R2C-5)
            print(f"sandbox-ai why: {printable(str(exc))}", file=sys.stderr)
            return 1
        result = answer(entry)
        if args.json:
            if result.get("journal_unreadable"):  # (the app and the web offer it: a terminal where sudo asks)
                life = module("lifesigns")
                result["fixes"] = [life.journal_fix(result.get("user") or life.user_name())]
            out(json.dumps(result, indent=2))
            return 0
        paint = module("textout")  # (a leaf module: loaded here, not through starts - a stand-in of it has none)
        colour = paint.colour_enabled(sys.stdout)  # (the real errors red; warnings yellow: the user's rule)
        result = journal_fix_offered(entry, result)
        if result["ended_by"] is None and (result.get("orphaned_cause") or result.get("cause_text")):
            # (errors first, short: why it ended, then when it was last seen alive, then the way on - 0.2.91)
            head = (result["evidence"].replace("; " + result["alive_text"], "") if result.get("alive_text")
                    else result["evidence"]) if result.get("orphaned_cause") else \
                f"its sandbox runs on without its supervisor: {result['cause_text']}"
            out(paint.style(f"{printable(result['name'])}: {printable(head)}", "failure", colour))
            if result.get("alive_text"):
                out(printable(result["alive_text"][:1].upper() + result["alive_text"][1:]))
            if journal_fix_block(result):
                out(paint.style(journal_fix_block(result), "warning", colour))
            for line in result.get("supervisor_tail") or [] if result.get("orphaned_cause") else []:
                out(f"  {printable(str(line))}")
            out(f"What to do: {printable(result['help'])}" if result.get("help") else
                f"Save your work in it, then: sandbox-ai stop {printable(result['name'])}")
        elif result["ended_by"] is None:
            out(f"{printable(result['name'])}: {printable(result['evidence'])}")
        if result["ended_by"] is None:
            if entry.get("state") == "orphaned" and module("fixes").choice_asked(
                    f"stop {printable(result['name'])} now (save your work in it first)"):
                # (the stop it names, asked with No first and done here - dead-end r9)
                return module("fixes").run_one(["sandbox-ai", "stop", str(entry["name"])], True)[0]
            if entry.get("state") == "damaged" and entry.get("directory"):
                # (nothing can start or reach it, only its removal is left: asked as every command of it asks - R22;
                # before, "it has not ended: it is damaged" and nothing more)
                if s.damaged_end_asked(printable(str(entry["id"])), entry["directory"], "why"):
                    return s.module("sessions").delete_damaged(entry["id"], True)
                out(f"What to do: its {printable(entry['directory'])}/session.json cannot be read - repair it, or "
                    f"remove the start: sandbox-ai delete {printable(str(entry['id']))} --damaged --yes")
            return 0
        evidence = result["evidence"]
        if result.get("alive_text"):  # (said on a line of its own, below the cause)
            evidence = evidence.replace("; " + result["alive_text"], "")
        out(paint.style(f"{printable(result['name'])} ended {printable(result.get('ended') or '(when: not recorded)')}: "
                        f"{result['words']} - {printable(evidence)}",
                        "failure" if result["ended_by"] in ("start-failed", "crash") or result.get("cause_text")
                        else None, colour))
        if result.get("alive_text"):
            out(printable(result["alive_text"][:1].upper() + result["alive_text"][1:]))
        if journal_fix_block(result):
            out(paint.style(journal_fix_block(result), "warning", colour))
        if result.get("last_commands"):
            out("The agent's last commands (its transcript):")
            for item in result["last_commands"]:
                out(f"  [{printable(str(item.get('at') or '?'))}] {printable(str(item.get('command') or ''))}")
        if result["supervisor_tail"]:
            out("Its last errors (supervisor.log):")
            for line in result["supervisor_tail"]:
                out(paint.style(f"  {line}", "failure", colour))
        for line in result.get("warnings") or []:
            out(paint.style(line, "warning", colour))
        out(f"What to do: {printable(result['help'])}")
        return 0
    ended = recent(found)
    results = [answer(entry) for entry in ended]
    cause = module("endcause")
    groups = cause.together([(r["name"], r["ended"]) for r in results if r["ended_by"] not in cause.OWN])
    shared = [{"starts": [name for name, _ in group], "ended": group[0][1],
               "host": cause.host_evidence(cause.seconds_of(group[0][1]), **checks())} for group in groups]
    remote = other_hosts() if args.hosts else {}
    rows = [(cause.LOCAL, r["name"], r["ended"], grouped(r)) for r in results] + \
        [(host, str(r.get("name")), r.get("ended"), grouped(r)) for host, seen in remote.items()
         for r in seen.get("ended") or []]
    across = cause.across_hosts(rows) if remote else []
    if args.json:
        out(json.dumps({"ended": results, "together": shared,
                        **({"hosts": remote, "across": [{"hosts": list(dict.fromkeys(row[0] for row in group)),
                                                          "starts": [{"host": h, "name": n, "ended": t, "ended_by": c}
                                                                     for h, n, t, c in group]} for group in across]}
                           if args.hosts else {})}, indent=2))
        return 0
    if not results and not any(seen.get("ended") for seen in remote.values()):
        out(module("textout").style("No start ended in the last hour (sandbox-ai why NAME for an older one).",
                                    "muted"))  # (muted, as every empty list: review R4)
        for host, seen in remote.items():
            if seen.get("error"):
                out(f"{printable(host)}: no answer: {printable(seen['error'])}")
        return 0
    for group in across:
        out(printable(cause.across_text(group)))
    for group, entry in zip(groups, shared):
        out(together_text(group, entry["host"]))
    # (one table: the starts that ended, each with when, by what and the evidence - wrapped at the terminal's width;
    # before: one long line each; the hosts' (--hosts) with their host)
    paint = module("textout")
    rows = [[*([] if not remote else ["this host"]), printable(result["name"]), ended_text(result.get("ended")),
             printable(str(result["words"])), printable(str(result["evidence"]))] for result in results]
    for host, seen in remote.items():
        rows += [[printable(host), printable(str(result.get("name"))), ended_text(result.get("ended")),
                  printable(str(result.get("words"))), printable(str(result.get("evidence")))]
                 for result in seen.get("ended") or []]
    # (BY and EVIDENCE both wrapped within their columns: a long BY left EVIDENCE a column of 10 at the right edge
    # before - review R4)
    paint.wrapped_grid([*(["HOST"] if remote else []), "NAME", "ENDED", "BY", "EVIDENCE"], rows,
                       wrapped={3 if remote else 2}, out=out, indent=0)
    for host, seen in remote.items():
        if seen.get("error"):
            out(paint.style(f"{printable(host)}: no answer: {printable(seen['error'])}", "warn"))
    return 0


def ended_text(value):
    """When a start ended, for a table: "2026-12-30 14:05" in local time, "-" when it was not recorded."""
    seconds = module("endcause").seconds_of(value) if value else None
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(seconds)) if seconds is not None else "-"


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
