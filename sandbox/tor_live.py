#!/usr/bin/env python3
"""sandbox-ai tor: whether the Tor of a running start works right now, from tor itself.

  sandbox-ai tor status START [--circuits] [--json]   bootstrap, circuits, streams, version, tor's warnings
  sandbox-ai tor new-identity START [--json]          tor's SIGNAL NEWNYM: new connections use new circuits
  sandbox-ai tor log START [--lines N] [--since END] [--json]   tor's own log lines (what its notices and warnings say)

START is a running start behind a Tor profile (`sandbox-ai claude --vpn TORPROFILE`; sandbox-ai list). On another
machine: `sandbox-ai hosts run HOST -- tor status START` (the app does so for the starts of a host).

(user, 2026-11-29: "It is unclear, when you use the browser behind Tor for example, whether Tor really works right
now" - "a Tor check WITHOUT revealing that it comes from sandbox-ai - e.g. show Tor in the Board's tools or logs, or the
currently connected circuits".) Everything comes from the tor process of the start's own Tor container - its control
socket, asked by `podman exec` in that container from this machine - and its own log. No request goes to an outside
service: no check.torproject.org, nothing that would show a request as sandbox-ai's. (The Tor start's own checks, which
the Tor Project's check API judges the exit by, are the VPN's `check` at its start and during the run: see `sandbox-ai
vpn --help`. An outside check from your own browser is yours to make, as with any browser: https://check.torproject.org
opened in it.)

The control socket is a Unix socket in the Tor container's own tmpfs: tor's ControlPort stays closed, so the agent -
which shares the pod's loopback - reaches no control port at all, and nothing it does can send tor a command; only this
machine's `podman exec` into that container does. A Tor start from an older sandbox-ai has no control socket (its tor
runs, but cannot be asked): the status says so, and a restart (sandbox-ai resume START --restart) gives it one.

state: ready (bootstrapped, a circuit is built), bootstrapping, no-circuits (bootstrapped but no circuit - the network
went away), down (tor does not answer). New identity changes only what is opened afterwards: pages that are open keep
their circuits until they are loaded again; it is not Tor Browser's own "New identity" (which also restarts the browser
and empties its profile: `sandbox-ai browser`'s window has it).

Exit status 0: answered; 1: refused or failed. --json prints one object: {"ok": true, ...} or {"ok": false, "error",
"code"} - code: refused, not-tor, paused, not-running, old-container (the Tor container's runtime does not know the
command: restart the start), no-control, unreachable, failed. Standard library only.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import threading

HERE = Path(__file__).resolve().parent
EXEC_TIMEOUT = 30        # seconds one look may take (a busy tor answers a few hundred commands for the circuits)
STATES = ("ready", "bootstrapping", "no-circuits", "down")
_modules = {}
LOADING = threading.Lock()
CONTAINER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,250}")


def module(name):
    with LOADING:
        if name not in _modules:
            spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_tor_live", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _modules[name] = loaded
        return _modules[name]


def mcp():
    return module("mcp")


def launcher():
    return mcp().launcher()


def printable(text):
    return launcher().printable(str(text))


class Refused(ValueError):
    """Nothing was done or read: CODE (see the module's text)."""

    def __init__(self, text, code="refused"):
        super().__init__(text)
        self.code = code


# --- the start's Tor container ------------------------------------------------------------------------------------

def target(start):
    """(entry, record): the running start START behind a Tor profile - its run's record (run.json) with the name of its
    Tor container ("vpn_container") -; Refused when it has none now."""
    entry = mcp().starts_module().find_awake(start, "its Tor")
    shown = printable(entry["name"])
    if entry.get("state") == "paused":  # (its Tor is frozen with it; a canary's pause is the human's to answer)
        paused = module("fixes").paused_refusal(entry.get("directory"), shown, "ask its Tor")
        raise Refused(str(paused), paused.code)
    if entry.get("state") not in ("running", "orphaned"):
        raise Refused(f"{shown} does not run ({entry.get('state')}): there is no Tor to ask", "not-running")
    starts = mcp().starts_module()
    record, now = starts.registered_run(entry, waiting=starts.waiting_note(shown))  # (still starting: waited for)
    if record is None and now.get("state") == "running":
        raise Refused(starts.still_starting(shown), "starting")
    if record is None:
        raise Refused(f"{shown}: its run is not found (has it ended?)", "not-running")
    if record.get("vpn_type") != "tor" or not record.get("vpn_profile"):
        raise Refused(f"{shown} does not run behind Tor (it has "
                      + (f"the VPN {printable(record['vpn_profile'])}" if record.get("vpn_profile") else "no VPN")
                      + "): start it with --vpn and a Tor profile (sandbox-ai vpn add NAME --tor)", "not-tor")
    container = record.get("vpn_container")
    if not isinstance(container, str) or not CONTAINER.fullmatch(container):
        raise Refused(f"{shown}: its record names no Tor container (a start of an older sandbox-ai)", "not-running")
    return entry, record


def podman_of(record):
    return ["podman", *(["--remote", "--url", record["podman_url"]] if record.get("podman_url") else [])]


def ask(record, words, run=None):
    """What the runtime of the start's Tor container says to WORDS (tor-status, tor-newnym, tor-log ...): its JSON
    object. Refused with a code when it cannot be asked or says no."""
    command = [*podman_of(record), "exec", record["vpn_container"], "/usr/bin/python3", "-I",
               "/vpn/vpn_runtime.py", *words]
    try:
        done = (run or subprocess.run)(command, capture_output=True, text=True, timeout=EXEC_TIMEOUT,
                                       stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise Refused("tor's container did not answer in time", "failed") from None
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refused(f"podman cannot ask the Tor container: {printable(exc)}", "failed") from None
    lines = [line for line in (done.stdout or "").splitlines() if line.strip()]
    try:
        answer = json.loads(lines[-1]) if lines else None
    except (ValueError, RecursionError):
        answer = None
    if not isinstance(answer, dict):
        text = (done.stderr or done.stdout or "").strip()
        if "internal entry point" in text or done.returncode == 2:
            raise Refused("the Tor container of this start is from an older sandbox-ai: it cannot be asked yet; restart "
                          "the start (sandbox-ai resume START --restart) for its Tor status", "old-container")
        raise Refused(f"the Tor container gave no answer ({printable(text[-300:]) or 'exit status ' + str(done.returncode)})",
                      "failed")
    if answer.get("ok") is not True:
        code = answer.get("code") if answer.get("code") in ("no-control", "unreachable", "auth") else "failed"
        raise Refused(printable(str(answer.get("error") or "no reason given"))[:300], code) from None
    return answer


# --- the answer, made safe to show ------------------------------------------------------------------------------

def text_of(value, limit=200):
    return printable(value)[:limit] if isinstance(value, str) else ""


def number(value, high=1 << 62):
    """VALUE when it is a count of 0 ... HIGH (a larger one: HIGH), else 0."""
    return min(value, high) if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def warnings_of(answer):
    found = answer.get("warnings")
    return [text_of(line, 400) for line in found[:20] if isinstance(line, str)] if isinstance(found, list) else []


def clean_hop(hop):
    hop = hop if isinstance(hop, dict) else {}
    address = hop.get("address")
    country = hop.get("country")
    return {"nickname": text_of(hop.get("nickname"), 19), "fingerprint": text_of(hop.get("fingerprint"), 40),
            "address": text_of(address, 40) if isinstance(address, str) and re.fullmatch(r"[0-9.]{7,15}", address)
            else None,
            "country": country if isinstance(country, str) and re.fullmatch(r"[a-z]{2}", country) else None,
            "flags": [text_of(flag, 20) for flag in (hop.get("flags") if isinstance(hop.get("flags"), list) else [])[:12]
                      if isinstance(flag, str)]}


def clean_circuit(circuit):
    circuit = circuit if isinstance(circuit, dict) else {}
    hops = circuit.get("hops") if isinstance(circuit.get("hops"), list) else []
    return {"id": text_of(circuit.get("id"), 20), "status": text_of(circuit.get("status"), 20),
            "purpose": text_of(circuit.get("purpose"), 30), "created": text_of(circuit.get("created"), 32),
            "flags": [text_of(flag, 24) for flag in (circuit.get("flags") if isinstance(circuit.get("flags"), list)
                                                      else [])[:8] if isinstance(flag, str)],
            "streams": number(circuit.get("streams"), 100000), "hops": [clean_hop(hop) for hop in hops[:8]]}


def clean_status(answer):
    """The runtime's status document as this side shows it: only what is expected, every text printable."""
    state = answer.get("state")
    boot = answer.get("bootstrap") if isinstance(answer.get("bootstrap"), dict) else {}
    traffic = answer.get("traffic") if isinstance(answer.get("traffic"), dict) else {}
    found = {"state": state if state in STATES else "down", "version": text_of(answer.get("version"), 40),
             "bootstrap": {"percent": min(number(boot.get("percent"), 100), 100), "tag": text_of(boot.get("tag"), 60),
                           "summary": text_of(boot.get("summary"), 160),
                           "warning": text_of(boot.get("warning"), 200) or None},
             "circuit_established": answer.get("circuit_established") is True,
             "circuits_built": number(answer.get("circuits_built"), 100000),
             "streams": number(answer.get("streams"), 1000000),
             "traffic": {key: number(traffic.get(key)) for key in ("read", "written") if key in traffic},
             "warnings": warnings_of(answer)}
    if isinstance(answer.get("circuits"), list):
        found["circuits"] = [clean_circuit(circuit) for circuit in answer["circuits"][:64]]
    return found


# --- the commands -----------------------------------------------------------------------------------------------

def status(start, circuits=False, run=None):
    """{"ok", "start", "run", "profile", "state", "version", "bootstrap", "circuit_established", "circuits_built",
    "streams", "traffic", "warnings", "circuits" (with CIRCUITS)}: what the tor of START says. A tor that cannot be
    asked is still an answer when it said why ("state": "down", "problem": {"code", "error"}, its last warnings),
    not an error: a start whose Tor is gone is what the status is for."""
    entry, record = target(start)
    head = {"ok": True, "start": entry["name"], "run": record.get("run"), "profile": record.get("vpn_profile")}
    try:
        answer = ask(record, ["tor-status", *(["--circuits"] if circuits else [])], run)
    except Refused as exc:
        if exc.code not in ("unreachable", "auth", "no-control"):
            raise
        return {**head, "state": "down", "version": "", "bootstrap": {"percent": 0, "tag": "", "summary": "",
                                                                       "warning": None},
                "circuit_established": False, "circuits_built": 0, "streams": 0, "traffic": {},
                "warnings": [], "problem": {"code": exc.code, "error": str(exc)}}
    return {**head, **clean_status(answer)}


def new_identity(start, run=None):
    """Tor's SIGNAL NEWNYM for START's tor: {"ok", "start", "wait": seconds tor was still rate-limiting NEWNYM,
    "message"}."""
    entry, record = target(start)
    answer = ask(record, ["tor-newnym"], run)
    wait = number(answer.get("wait"), 3600)
    shown = printable(entry["name"])
    message = (f"{shown}: tor was asked for a new identity" + (f" (it delays it by {wait} s: it limits the signal)"
                                                               if wait else "")
               + ": connections opened from now on use new circuits; a page that is open keeps its own until it is loaded again")
    return {"ok": True, "start": entry["name"], "wait": wait, "message": message}


def log(start, lines=200, since=None, run=None):
    """A look at tor's own log of START, in the shape of `sandbox-ai logs --json`: {"ok", "path", "size", "end",
    "skipped_bytes", "restarted", "lines", "limit"}."""
    entry, record = target(start)
    words = ["tor-log", "--lines", str(int(lines))] + (["--since", str(int(since))] if since is not None else [])
    answer = ask(record, words, run)
    return {"ok": True, "start": entry["name"], "path": text_of(answer.get("path"), 300),
            "size": number(answer.get("size")), "end": number(answer.get("end")),
            "skipped_bytes": number(answer.get("skipped_bytes")), "restarted": answer.get("restarted") is True,
            "limit": number(answer.get("limit")),
            "lines": [text_of(line, 600) for line in (answer.get("lines") or [])[-10000:] if isinstance(line, str)]}


# --- the text -----------------------------------------------------------------------------------------------------

def sizes(count):
    value = float(count)
    for unit in ("B", "KiB", "MiB"):
        if value < 1024:
            return f"{int(value)} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GiB"


# A tor's state in the colour of its kind (textout.STATES: ready as running, bootstrapping as starting, down as down).
STATE_KINDS = {"ready": "ok", "bootstrapping": "warn", "no-circuits": "warn", "down": "bad"}


def status_lines(result):
    """The lines `tor status` prints: the start and its tor's state as the heading, its figures as aligned fields, the
    circuits a table (their hops last), tor's warnings yellow - before: one sentence of every figure."""
    t = module("textout")
    boot = result["bootstrap"]
    lines = []
    if result["state"] == "down" and result.get("problem"):
        t.section(printable(result["start"]), out=lines.append, note="")
        lines[-1] += "  " + t.style("Tor does not answer", "bad")
        t.paragraph(printable(result["problem"]["error"]), "bad", lines.append, indent=2)
    else:
        lines.append(t.style(printable(result["start"]), "accent") + "  "
                     + t.style(f"Tor {result['state']}", STATE_KINDS.get(result["state"], "")))
        t.fields([("bootstrapped", f"{boot['percent']}%" + (f" ({boot['summary']})" if boot.get("summary") else "")),
                  ("circuits", f"{result['circuits_built']} built"),
                  ("streams", result["streams"]),
                  *([("version", f"tor {result['version']}")] if result.get("version") else []),
                  *([("traffic", "read " + sizes(result["traffic"].get("read", 0)) + ", written "
                      + sizes(result["traffic"].get("written", 0)) + " (since tor started)")]
                    if result["traffic"] else []),
                  *([("bootstrap warning", t.style(boot["warning"], "warn"))] if boot.get("warning") else [])],
                 out=lines.append)
    if result.get("circuits"):
        t.section("circuits", out=lines.append)
        t.table(["ID", "PURPOSE", "STATUS", "STREAMS", "HOPS"],
                [[circuit["id"], circuit["purpose"] or "?", t.state(circuit["status"]), circuit["streams"] or "-",
                  " -> ".join(f"{number_}. {hop['nickname'] or hop['fingerprint'][:8]} ({(hop['country'] or '?').upper()})"
                              + (f" {hop['address']}" if hop["address"] else "")
                              + (" " + "/".join(flag for flag in hop["flags"] if flag in ("Guard", "Exit")).lower()
                                 if any(flag in ("Guard", "Exit") for flag in hop["flags"]) else "")
                              for number_, hop in enumerate(circuit["hops"], 1))]
                 for circuit in result["circuits"]], lines.append)
    if result["warnings"]:
        t.section("tor's warnings", out=lines.append, note="newest last")
        for line in result["warnings"]:
            t.paragraph(line, "warn", lines.append, indent=2)
    return lines


# --- the command ------------------------------------------------------------------------------------------------

def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai tor", formatter_class=module("agents_live").help_style,
                                description="Whether the Tor of a running start works right now, from tor itself "
                                            "(its control socket, its log): nothing is asked of an outside service.")
    commands = p.add_subparsers(dest="command", required=True)
    showing = commands.add_parser("status", help="bootstrap, circuits, streams, version and warnings of its tor")
    showing.add_argument("start", metavar="START", help="the running start behind a Tor profile (sandbox-ai list)")
    showing.add_argument("--circuits", action="store_true",
                         help="also each circuit: its purpose and the relays of its hops with their countries")
    showing.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    renewing = commands.add_parser("new-identity", help="tor's SIGNAL NEWNYM: new connections use new circuits")
    renewing.add_argument("start", metavar="START")
    renewing.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    reading = commands.add_parser("log", help="tor's own log lines")
    reading.add_argument("start", metavar="START")
    reading.add_argument("--lines", type=int, default=200, metavar="N", help="the newest N lines (default 200)")
    reading.add_argument("--since", type=int, metavar="END", help="only what came after END (the \"end\" of an earlier "
                                                                  "look, in --json)")
    reading.add_argument("--json", action="store_true", help="print the look as JSON (for programs)")
    return p


def main(argv, out=print):
    args = parser().parse_args(argv)
    as_json = getattr(args, "json", False)
    try:
        if args.command == "status":
            result = status(args.start, args.circuits)
        elif args.command == "new-identity":
            result = new_identity(args.start)
        else:
            result = log(args.start, args.lines, args.since)
    except (OSError, ValueError, RuntimeError) as exc:
        if as_json:
            out(json.dumps({"ok": False, "error": printable(exc), "code": getattr(exc, "code", "refused")}, indent=2))
        else:
            print(f"sandbox-ai tor: {printable(exc)}", file=sys.stderr)
            if getattr(exc, "code", None) == "old-container" and args.start:
                # (only a restart brings a Tor container that answers: asked once, No first, and run here - r9)
                restarted = module("fixes").restart_offered(exc, words=["resume", args.start, "--restart"])
                if restarted is not None:
                    return restarted
        return 1
    if as_json:
        out(json.dumps(result, indent=2))
    elif args.command == "status":
        for line in status_lines(result):
            out(line)
    elif args.command == "new-identity":
        out(result["message"])
    else:
        for line in result["lines"]:
            out(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
