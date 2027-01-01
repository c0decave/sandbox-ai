#!/usr/bin/env python3
"""sandbox-ai logs: summarize a sandbox's logs and suggest options: blocked egress, file access, the
connection proxy's log (requests, model calls and tokens, pushes, credentials sent, refusals), processes,
the MCP tool calls of the servers and the connections their network rules refused (with the command that opens one).

  sandbox-ai logs [DIR]          a log directory (default: the wizard's one for the current project)
  sandbox-ai logs --project P    the wizard's log directory of project P
  sandbox-ai logs --json         machine-readable
  sandbox-ai logs NAME --supervisor|--launcher|--mcp-calls [--follow] [--lines N] [--since BYTES] [--json]
                                 one of the start NAME's own logs: its newest lines (of its last VIEW_BYTES),
                                 secrets masked, control characters escaped; --follow: what is written, as it comes
  sandbox-ai logs NAME --list    which logs the start NAME has, where, and why not
  sandbox-ai logs [DIR] --connections [--part all|headers|body] [-n N]
                                 the newest N requests of the proxy's newest log (default 20) and their answers as they
                                 went over the wire (wire_view.py): the request line, the headers in their order and
                                 spelling, the body as sent - chunk framing included; what cannot be shown byte for byte
                                 says why (cut, decoded from gzip, a record before 0.2.84); --part: only the heads or
                                 only the bodies
  sandbox-ai logs [DIR] --connections ... [--grep PATTERN [--regex] [--case]] [--host HOST] [--method M]
                                 [--status S] [--outcome O] [--protocol P] [--kind K] [--content-type T]
                                 [--size RANGE] [--time RANGE]
                                 only the requests whose wire message (request and answer: request line, headers,
                                 bodies; the bytes captured of a connection that was no HTTP) holds PATTERN
                                 (case-insensitive unless --case; a regular expression with --regex), of HOST
                                 (a part of the name, *.example.org, !HOST: every other), method M, status S (404,
                                 4xx, none, refused; several with commas), outcome O (allowed, refused, asked,
                                 pentest-all, error, problems), protocol P (http, tls, postgres, mysql, mssql, redis,
                                 mongodb, ldap, smb, ftp, smtp, pop3, imap, ssh, tcp; several with commas), kind K
                                 (http, connection, tcp, udp, dns), content type T, size RANGE (10k-2M, >10k) and
                                 time RANGE (10:15-11:00, 2026-12-19); -n counts those that pass (conn_filter.py)
  sandbox-ai logs [DIR] --connections --as curl|python|ruby|hex [--id ID] [filters] [-n N]
                                 the request ID (CONNECTION.N, as the wire view's === line names it: the Nth request
                                 of that connection), else the newest (-n N: the newest N), as a curl command, a
                                 Python (http.client) or Ruby script that sends it again exactly as it went over the
                                 wire - straight to the target, not through the proxy; the credentials the proxy put
                                 in stay stars, a comment names the header to fill in (replay_export.py); a hex dump.
                                 A connection that was no HTTP (postgres, redis, smtp, raw TCP ...): python (a socket
                                 script that sends the client's bytes again) or hex (both directions); a UDP flow
                                 (--allow-udp: the UDP relay's record) the same with its datagrams (datagram_view.py)
  sandbox-ai logs [DIR] --connections [--wire | --parsed | --as-sent | --upstream | --response | --proxy] [-n N]
                                 one JSON object per line: --wire the wire view (for programs), --parsed the records
                                 as recorded (sandbox-ai's own representation),
                                 as the agent sent them (--as-sent: its own request, none of sandbox-ai's
                                 own fields, none of the proxy's additions), or as forwarded upstream (--upstream:
                                 with the proxy's changes named); --response: the server's answer (status, headers,
                                 the body readable: JSON indented, events assembled, media only by type and hash unless
                                 stored); --proxy: the TLS proxy's debug record (the setting tls_debug); what the record masked
                                 stays masked in every view

Suggestions are options to review, not to apply blindly: every one widens the sandbox.
"""
import argparse
from collections import Counter, deque
import contextlib
import hashlib
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import sys
import threading
import time

LOADING = threading.RLock()  # the lazily loaded helper modules below

HERE = Path(__file__).resolve().parent
_launcher = None


def default_log_dir(project):
    """launcher().default_log_dir, without loading the launcher for it (a test keeps both the same): the log
    directory the wizard uses for PROJECT, per project, also for equal directory names."""
    project = Path(project)
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    digest = hashlib.sha256(os.fsencode(str(project))).hexdigest()[:12]
    return state / "sandbox-ai" / "logs" / f"{project.name or 'root'}-{digest}"


def launcher():
    global _launcher
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_logs", HERE / "agent_sandbox.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _launcher is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _launcher = loaded
    return _launcher


# Bounds of what is read (the logs are not rotated and one connections-*.jsonl is written per run: read whole, a
# log directory of many runs took gigabytes - a machine froze swapping, `sandbox-ai logs` and the app's Statistics
# page alike). Each file: its newest TAIL_BYTES; all files of one kind together: TOTAL_BYTES, the newest files
# first; a line longer than LINE_BYTES is skipped. Records are counted as they are read, never all kept.
TAIL_BYTES = 32 << 20
TOTAL_BYTES = 128 << 20
LINE_BYTES = 1 << 20


def new_budget(total=None):
    """What the readers of one summary may still read and what they left out (older_lines_skipped)."""
    return {"left": TOTAL_BYTES if total is None else total, "skipped_bytes": 0, "read_bytes": 0, "lines": 0, "long": 0}


def iter_lines(path, budget=None, tail=None, line_bytes=None):
    """The lines of the newest TAIL bytes of PATH (and no more than BUDGET has left), as bytes; what was written
    after it was opened is not read (a running sandbox keeps writing). A missing file has none."""
    budget = new_budget() if budget is None else budget
    tail = TAIL_BYTES if tail is None else tail
    line_bytes = LINE_BYTES if line_bytes is None else line_bytes
    if jsonltail().compressed(path):  # a log sandbox-ai gc compressed: its newest lines, decompressed
        if budget["left"] <= 0 or tail <= 0:
            # Nothing of it would be kept: never unpacked (a folder's 1 GiB of compressed parts took a Statistics
            # page tens of seconds after its budget was spent), only counted as left out.
            budget["skipped_bytes"] += jsonltail().unpacked_size(path)
            return
        limited = budget["left"] < tail  # the budget, not TAIL, decides what of it is kept
        lines, skipped, long = jsonltail().compressed_tail(path, max(0, min(tail, budget["left"])), None, line_bytes)
        budget["skipped_bytes"] += skipped
        budget["long"] += long
        for line in lines:
            budget["left"] -= len(line)
            budget["read_bytes"] += len(line)
            budget["lines"] += 1
            yield line
        if limited and skipped:  # what is left of the budget is less than a line: spent (no older file is unpacked)
            budget["left"] = 0
        return
    try:
        stream = open(path, "rb")
    except OSError:
        return
    with stream:
        try:
            size = os.fstat(stream.fileno()).st_size
        except OSError:
            return
        wanted = max(0, min(tail, budget["left"]))
        limited = budget["left"] < tail
        start = max(0, size - wanted)
        budget["skipped_bytes"] += start
        # One byte before START: when START is the first byte of a line, the newline before it ends the skip at once
        # (that line was lost as if it were a cut one).
        position = max(0, start - 1)
        stream.seek(position)
        if start:  # into the middle of a line: from the next one
            while position < size:
                piece = stream.readline(line_bytes)
                position += len(piece)
                if not piece or piece.endswith(b"\n"):
                    break
        while position < size:
            line = stream.readline(min(line_bytes + 1, size - position))
            if not line:
                break
            position += len(line)
            budget["left"] -= len(line)
            if len(line) > line_bytes or (not line.endswith(b"\n") and position < size):
                budget["long"] += 1
                while position < size and not line.endswith(b"\n"):  # the rest of an overlong line
                    line = stream.readline(min(line_bytes, size - position))
                    if not line:
                        break
                    position += len(line)
                    budget["left"] -= len(line)
                continue
            budget["read_bytes"] += len(line)
            budget["lines"] += 1
            yield line
        if limited and start:  # the budget cut this file: the rest of it (less than a line) reads nothing older
            budget["left"] = 0


_tails = None


def jsonltail():
    """sandbox/jsonltail.py, loaded once: its loads() parses a line."""
    global _tails
    if _tails is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_jsonltail_for_logs", HERE / "jsonltail.py")
        with LOADING:
            if _tails is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _tails = loaded
    return _tails


def iter_records(path, budget=None, tail=None, needs=None, line_bytes=None):
    """The JSON objects of the newest lines of PATH (iter_lines), one at a time. Damaged lines are skipped (the
    agent cannot write these files, but a crash can cut a line). NEEDS (bytes, ASCII): only the lines that hold it are
    parsed, and those with a \\u escape or a NUL (which could spell it: an escape, UTF-16 or UTF-32): a caller that
    wants only records with that text in a value reads the same records and skips parsing the rest; the budget counts
    every line all the same. LINE_BYTES: the longest line read (LINE_BYTES here without it)."""
    loads = jsonltail().loads
    for line in iter_lines(path, budget, tail, line_bytes):
        if needs is not None and needs not in line and b"\\u" not in line and b"\x00" not in line:
            continue
        try:
            record = loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(record, dict):
            yield record


def skipped_lines(budget):
    """About how many older lines were not read: the bytes left out at the size of the lines read."""
    if not budget["skipped_bytes"]:
        return budget["long"]
    if not budget["lines"]:
        return budget["long"] + 1
    return budget["long"] + max(1, budget["skipped_bytes"] * budget["lines"] // max(1, budget["read_bytes"]))


def newest_first(paths):
    return sorted(paths, key=lambda path: path.name, reverse=True)  # connections-YYYYmmdd-HHMMSS-…: by time


CONNECTION_PART = re.compile(r"connections-(.+?)\.jsonl(?:\.(\d{1,3}))?(?:\.gz)?")


def connection_logs(directory):
    """The proxy's logs in DIRECTORY, newest first: each run's (connections-TIME-RUN.jsonl), its older parts the run
    rotated (NAME.1.gz the newest of them), and those sandbox-ai gc compressed (NAME.gz)."""
    found = []
    with contextlib.suppress(OSError):
        for path in Path(directory).glob("connections-*.jsonl*"):
            match = CONNECTION_PART.fullmatch(path.name)
            if match:
                found.append(((match.group(1), -int(match.group(2) or 0)), path))
    return [path for _, path in sorted(found, key=lambda item: item[0], reverse=True)]


def read_records(path, limit=200_000):
    """The newest LIMIT JSON objects of a JSONL file (of its newest TAIL_BYTES), and about how many older lines
    were left out."""
    budget = new_budget()
    records = deque(iter_records(path, budget), maxlen=limit)
    dropped = max(0, budget["lines"] - len(records))
    return list(records), dropped + (skipped_lines(budget) if budget["skipped_bytes"] or budget["long"] else 0)


def safe(value):
    """Text from the logs for the terminal: host names and paths are chosen by the agent, so every
    non-printable character, newlines and tabs included, is shown escaped."""
    return "".join(c if c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256 else f"\\u{ord(c):04x}"
                   for c in str(value))


def terminal_text(text):
    """Text of several lines from the logs for the terminal (a conversation, a body, an export): its line breaks and
    tabs kept, every other character that is not printable - C0 controls with ESC and a lone CR, DEL, the C1 controls
    (U+009B: the 8-bit CSI), the bidi controls - shown escaped as safe() does: what a server or the agent sent cannot
    move the cursor, erase a line, write the clipboard or reorder what is shown (review 2026-12-19)."""
    text = str(text)
    if text.replace("\n", "").replace("\t", "").isprintable():  # (nearly every text: as it is)
        return text
    return "".join(c if c in "\n\t" else safe(c) for c in text)


def valid_host(host):
    return (len(host) <= 253 and re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", host) is not None
            and all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part) for part in host.split(".")))


# The launcher's host sets (agent_sandbox.PRESETS, --allow-SET) and --frontier's hosts (agent_sandbox.FRONTIER), which
# the suggestions name: copies (a test keeps them the same) - every summary with a refused name loaded the launcher and
# runtime.py for them (~60 ms and ~15 MiB of `sandbox-ai logs`).
HOST_SETS = {
    "pypi": ("pypi.org", "files.pythonhosted.org"),
    "github": ("github.com", "api.github.com", "codeload.github.com", "raw.githubusercontent.com",
               "objects.githubusercontent.com", "release-assets.githubusercontent.com"),
    "gitlab": ("gitlab.com", "registry.gitlab.com"),
    "kernel-org": ("kernel.org", "www.kernel.org", "git.kernel.org", "cdn.kernel.org", "mirrors.kernel.org",
                   "lore.kernel.org"),
    "duckduckgo": ("duckduckgo.com", "html.duckduckgo.com", "lite.duckduckgo.com", "links.duckduckgo.com",
                   "api.duckduckgo.com"),
    "npm": ("registry.npmjs.org",),
}
FRONTIER_HOSTS = ("api.openai.com", "chatgpt.com", "auth.openai.com", "api.anthropic.com", "console.anthropic.com",
                  "claude.ai", "claude.com", "platform.claude.com")


def preset_for(host):
    for name, hosts in HOST_SETS.items():
        if host in hosts:
            return name
    return None


def suggestion(record):
    """(key, option, why) for one denied record, or None."""
    host = record.get("host")
    if isinstance(host, str) and host:
        if not valid_host(host):
            # Never a ready-to-paste option for a name that is not a host name: it may carry shell syntax.
            return f"invalid {host}", None, "not a valid host name; looked up by the agent, do not allow"
        if record.get("reserved") is True:  # (runtime.RESERVED_NAMES: refused without a question)
            return f"reserved {host}", None, "a reserved name (RFC 2606/6761): it never exists, nothing to allow"
        preset = preset_for(host)
        if preset:
            return f"--allow-{preset}", f"--allow-{preset}", f"{host} belongs to that host set"
        if host in FRONTIER_HOSTS:
            return "--frontier", "--profile frontier", f"{host} is an OpenAI/Anthropic host"
        return f"--allow-host {host}", f"--allow-host {host}", "name lookup was refused (allows TCP/443)"
    address, protocol, port = record.get("address"), record.get("protocol"), record.get("port")
    try:
        ip = ipaddress.ip_address(str(address))
    except ValueError:
        return None
    target = f"[{ip}]" if ip.version == 6 else str(ip)
    if ip.is_loopback and protocol == "tcp" and isinstance(port, int):
        return f"--allow-host-port {port}", f"--allow-host-port {port}", "a service on this host (Podman)"
    if protocol in ("tcp",) and isinstance(port, int):
        return f"--allow-tcp {target}:{port}", f"--allow-tcp {target}:{port}", "one TCP port on that address"
    return f"--allow {ip}", f"--allow {ip}", f"{protocol or 'traffic'} to that address (all ports and protocols)"


def by(record, pid=False):
    """" by NAME" (with PID: " by NAME (pid N)") for a record that names the process behind it, else ""."""
    process = record.get("process")
    if not isinstance(process, dict):
        return ""
    if process.get("own") in ("proxy", "browser"):  # (told apart by its socket's owner: runtime.Attribution.own_found)
        return " by sandbox-ai's connection proxy" if process["own"] == "proxy" else " by the session's browser"
    if "unknown" in process:  # with why (most often: the socket was closed before it was looked up)
        why = str(process.get("unknown") or "")[:80]
        return " by a process not identified" + (f" ({why})" if why else "")
    number = process.get("ns_pid") or process.get("pid")
    return f" by {process.get('comm', '?')}" + (f" (pid {number})" if pid and number else "")


def refusals(directory, limit=20):
    """The newest LIMIT refusals of the logs in DIRECTORY with what is known of them: when, what, why, the
    process (name, PID, program, command line, working directory, its parents) and the sandbox, and what the
    client sent (server name, ALPN, request line, Host, DNS name)."""
    found, budget = [], new_budget()
    # The firewall's and the DNS stub's refusals first: the connection logs of many runs would use up the budget.
    paths = [Path(directory) / "egress-denied.jsonl", *connection_logs(directory)]
    for path in paths:
        connections = path.name.startswith("connections-")
        newest = deque(maxlen=limit)  # (a file is written in time order: its last LIMIT refusals)
        # A connection log's refusals have "event": "denied": the other lines are not parsed (most of them).
        for record in iter_records(path, budget, tail=TAIL_BYTES if connections else TAIL_BYTES // 4,
                                   needs=b"denied" if connections else None):
            if connections and (record.get("event") != "denied" or record.get("abandoned")):
                continue
            newest.append(record)
        for record in newest:
            process = record.get("process") if isinstance(record.get("process"), dict) else {}
            sandbox = record.get("sandbox") if isinstance(record.get("sandbox"), dict) else {}
            target = record.get("url") or (f"DNS {record['host']}" if not connections and record.get("host")
                                           else None) or \
                " ".join(str(record[k]) for k in ("protocol", "address", "port", "destination") if record.get(k))
            found.append({
                "time": record.get("time", ""), "what": f"{record.get('method', '')} {target}".strip(),
                "reason": record.get("reason") or ("dropped by the firewall" if not connections else ""),
                "rule": record.get("rule"), "process": process, "sandbox": sandbox,
                "client": {key: record[key] for key in ("sni", "alpn", "http_host", "request_line", "state")
                           if record.get(key)}})
    return sorted(found, key=lambda entry: str(entry["time"]))[-limit:]


def suggestion_key(record):
    """What suggestion() reads of RECORD, with the types (1, 1.0 and true are equal keys, not equal records); None
    when a value is no key (a list, an object)."""
    names = ("host", "address", "protocol", "port", "reserved")
    key = tuple((type(value), value) for value in (record.get(name) for name in names))
    try:
        hash(key)
    except TypeError:
        return None
    return key


def parent_of(path, known):
    """str(Path(PATH).parent), kept in KNOWN for every PATH in the same folder: PATH is that folder's text, a "/" and a
    name, and pathlib makes the parent of the folder's text alone ("a//b/c" and "a//b/d" have "a/b"). A PATH ending in
    "/" or "/." is worked out on its own (pathlib drops that end)."""
    name = path.rpartition("/")[2]
    if name in ("", "."):
        return str(Path(path).parent)
    folder = path[:len(path) - len(name)]
    parent = known.get(folder)
    if parent is None:
        parent = known[folder] = str(Path(path).parent)
    return parent


def events_of(record):
    """How many events a record of files.jsonl counts: a folder's reads summed in one (runtime.FileReads) as the files
    read in its window - each file once, as the log of each file's read had them (its "reads", every close, made the
    statistics of the same work 120 times larger) -, the reads beyond the folders a window tells apart by their count,
    any other record as one."""
    for key in ("files", "reads"):
        value = record.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return value
    return 1


def summarize(directory):
    budget = new_budget()
    targets = Counter()
    suggestions = {}
    denied = 0
    # A destination is refused again and again (each retry): its suggestion is worked out once per summary, as is the
    # folder of the files in one (parent_of; both took more time than reading the lines).
    suggested, parents = {}, {}
    for record in iter_records(Path(directory) / "egress-denied.jsonl", budget):
        denied += 1
        if "host" in record:
            targets[f"DNS {record['host']}{by(record)}"] += 1
        else:
            targets[f"{record.get('protocol', '?')} {record.get('address', '?')}:{record.get('port', '-')}{by(record)}"] += 1
        key = suggestion_key(record)
        if key is None:
            found = suggestion(record)
        elif key in suggested:
            found = suggested[key]
        else:
            found = suggested[key] = suggestion(record)
        if found:
            key, option, why = found
            entry = suggestions.setdefault(key, {"option": option, "why": why, "count": 0})
            entry["count"] += 1
    actions, directories, errors, file_events = Counter(), Counter(), set(), 0
    for record in iter_records(Path(directory) / "files.jsonl", budget):
        if record.get("action"):
            count = events_of(record)
            file_events += count
            actions[record["action"]] += count
            if isinstance(record.get("path"), str):
                directories[parent_of(record["path"], parents)] += count
            elif isinstance(record.get("folder"), str):
                directories[record["folder"]] += count
        if isinstance(record.get("error"), str) and len(errors) < 100:
            errors.add(record["error"])
    return {"directory": str(directory), "denied": denied, "targets": targets.most_common(),
            "suggestions": sorted(suggestions.values(), key=lambda s: -s["count"]),
            "older_lines_skipped": skipped_lines(budget) if budget["skipped_bytes"] or budget["long"] else 0,
            "file_events": file_events, "actions": dict(actions),
            "busiest_directories": directories.most_common(10), "file_errors": sorted(errors)}


def telemetry(directory):
    """What the connection logs and processes.jsonl of DIRECTORY say: per run and in total (the newest
    TOTAL_BYTES of them; older_lines_skipped says about how much was left out)."""
    budget = new_budget()
    models, hosts, credentials = Counter(), Counter(), Counter()
    tokens = Counter()  # the kinds of tokens (spend.TOKENS: in, cached, write, write_1h, out, reasoning)
    pushes = {"ok": 0, "refused": 0}
    refusals, failures = Counter(), Counter()
    failed_of = activity_module().upstream_failed
    for path in connection_logs(directory):
        for record in iter_records(path, budget):
            event = record.get("event")
            host = str(record.get("host") or record.get("destination") or "?")
            if event == "http":
                hosts[host] += 1
            model = record.get("model")
            if isinstance(model, dict) and isinstance(model.get("usage"), dict):
                models[str(model.get("model") or "?")] += 1
                tokens.update(spend_module().usage_tokens(model["usage"]))
            for name in record.get("credentials") or []:
                credentials[f"{name} -> {host}"] += 1
            push = record.get("push")
            if isinstance(push, dict):
                pushes["ok" if push.get("ok") else "refused"] += 1
            failure = failed_of(record) if event in ("error", "tls-upstream-failed") else None
            if failure:  # the host could not reach an allowed destination: no refusal of the sandbox
                target = activity_module().named_target(str(record.get("destination") or host), record)
                failures[f"{target}: connection {failure}"
                         + (f" ({record['errno']})" if isinstance(record.get("errno"), str) else "")] += 1
            elif event in ("denied", "tls-refused", "tls-upstream-failed") and not record.get("abandoned"):
                refusals[f"{event} {record.get('destination') or host}"
                         + (f" rule {record['rule']}" if record.get("rule") else "") + by(record)] += 1
    commands, processes = Counter(), 0
    budget["left"] = max(budget["left"], TAIL_BYTES)  # processes.jsonl: always its newest part
    for record in iter_records(Path(directory) / "processes.jsonl", budget):
        processes += 1
        commands[(str(record.get("command", "")).split() or ["?"])[0].rsplit("/", 1)[-1]] += 1
    return {"requests": sum(hosts.values()), "hosts": hosts.most_common(20), "model_calls": dict(models),
            "tokens": {key: tokens[key] for key in TOKEN_KINDS if tokens[key]}, "pushes": pushes,
            "credentials": credentials.most_common(20),
            "refused": refusals.most_common(20), "failed": failures.most_common(20), "processes": processes,
            "programs": commands.most_common(20),
            "older_lines_skipped": skipped_lines(budget) if budget["skipped_bytes"] or budget["long"] else 0,
            "spend": spend_summary(directory)}


def spend_summary(directory):
    """What the model requests of DIRECTORY's runs cost (spend.py: the proxy's spend logs): {"total", "models":
    [{"key", "usd", "requests", "unknown", "subscription", "local", "cost"}], "runs": [...]}; None without any."""
    try:
        spend = spend_module()
        runs = spend.collect(directories_=[Path(directory)])
        if not any(found["requests"] for found in runs):
            return None
        table = spend.price_table()
        keep = ("key", "usd", "requests", *TOKEN_KINDS, "unknown", "subscription", "local")

        def rows(by):
            return [{**{key: row[key] for key in keep}, "cost": spend.cost_text(row)}
                    for row in spend.rows_of(runs, by, table)[:50]]
        total = spend.totals(spend.rows_of(runs, "model", table))
        return {"total": {**total, "cost": spend.cost_text(total)}, "models": rows("model"), "runs": rows("run")}
    except Exception:  # noqa: BLE001 - the rest of the summary goes on without it
        return None


def tool_calls(state_root=None):
    """{server: [(time, tool, decision)]} of the MCP servers' tool calls: mcp-calls.jsonl, and the
    `sandbox-ai-mcp-call` lines older versions wrote into supervisor.log."""
    root = Path(state_root or os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "mcp"
    calls = {}
    try:
        servers = sorted(p for p in root.iterdir() if p.is_dir())
    except OSError:
        return calls
    for server in servers:
        for name, prefix in (("supervisor.log", "sandbox-ai-mcp-call "), ("mcp-calls.jsonl", "")):
            try:
                with open(server / name, "rb") as stream:  # the newest 4 MiB: the logs are not rotated
                    stream.seek(max(0, stream.seek(0, os.SEEK_END) - (4 << 20)))
                    lines = stream.read().decode("utf-8", "replace").splitlines()[-5000:]
            except OSError:
                continue
            for line in lines:
                if not line.startswith(prefix):
                    continue
                try:
                    record = json.loads(line[len(prefix):])
                except (ValueError, RecursionError):
                    continue
                if not isinstance(record, dict) or record.get("event", "call") != "call":
                    continue  # the server's own stderr shares supervisor.log; results and refusals are not calls
                calls.setdefault(server.name, []).append((str(record.get("time", ""))[:40],
                                                          str(record.get("tool", ""))[:200],
                                                          str(record.get("decision", "allow"))[:10]))
    return calls


def mcp_refused(state_root=None, limit=20):
    """{server: {"count", "newest": [records]}} of the connections the MCP image servers' egress rules refused (each
    server's and instance's egress-refused.jsonl: mcp_egress.py), the newest LIMIT of each with why and the command
    that releases it."""
    root = Path(state_root or os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "mcp"
    found = {}
    try:
        servers = sorted(p for p in root.iterdir() if p.is_dir() and not p.is_symlink())
    except OSError:
        return found
    for server in servers:
        try:
            with open(server / "egress-refused.jsonl", "rb") as stream:  # (bounded: mcp_egress.REFUSED_LOG_LIMIT)
                stream.seek(max(0, stream.seek(0, os.SEEK_END) - (4 << 20)))
                lines = stream.read().decode("utf-8", "replace").splitlines()
        except OSError:
            continue
        records = []
        for line in lines:
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(record, dict) and isinstance(record.get("address"), str):
                records.append({key: str(record.get(key, ""))[:300] for key in
                                ("time", "server", "address", "protocol", "port", "why", "release")})
        if records:
            name = server.name.split(".", 1)[0]
            entry = found.setdefault(name, {"count": 0, "newest": []})
            entry["count"] += len(records)
            entry["newest"] = sorted(entry["newest"] + records, key=lambda r: r["time"])[-limit:]
    return found


def report(summary, out=print):
    """The summary of a log directory for a human: each part a heading, its counts a table (the count right-aligned,
    last: the names before it come from the agent - never wrapped, so none starts a line of its own)."""
    p, t = safe, textout()
    t.section(f"Logs in {p(summary['directory'])}", out)
    if summary["older_lines_skipped"]:
        out(t.style(f"(only the newest entries; about {summary['older_lines_skipped']} older lines not read)", "muted"))
    out("")
    if summary["denied"]:
        t.section(f"Blocked egress: {summary['denied']} event(s)", out)
        t.grid(["TARGET", "COUNT"], [[p(target), str(count)] for target, count in summary["targets"][:20]],
               right=(1,), out=out)
        out("")
        t.section("To allow them (each widens the sandbox; review first):", out)
        t.grid(["OPTION", "WHY", "COUNT"], [[p(entry["option"]) if entry["option"] else "(none)", p(entry["why"]),
                                            f"{entry['count']}x"] for entry in summary["suggestions"]],
               right=(2,), out=out)
    else:
        t.section("Blocked egress: none", out)
    out("")
    if summary["file_events"]:
        actions = ", ".join(f"{count} {action}" for action, count in sorted(summary["actions"].items()))
        t.section(f"File access: {actions}", out)
        t.grid(["FOLDER", "COUNT"], [[p(directory), str(count)] for directory, count in summary["busiest_directories"]],
               right=(1,), out=out)
    else:
        t.section("File access: none recorded", out)
    for error in summary["file_errors"]:
        out(t.style(f"  note: {p(error)}", "muted"))
    seen = summary.get("telemetry") or {}
    if seen.get("requests") or seen.get("processes") or seen.get("failed"):
        out("")
        out(f"Connections: {seen['requests']} HTTP request(s); pushes {seen['pushes']['ok']} checked, "
            f"{seen['pushes']['refused']} refused")
        t.grid(["HOST", "COUNT"], [[p(host), str(count)] for host, count in seen["hosts"][:10]], right=(1,), out=out)
        if seen["model_calls"]:
            calls = ", ".join(f"{count}x {p(model)}" for model, count in seen["model_calls"].items())
            words = spend_module().TOKEN_WORDS
            usage = ", ".join(f"{words.get(key) or p(key)} {value}" for key, value in seen["tokens"].items())
            out(f"Model calls: {calls}; tokens: {usage}")
        spent = seen.get("spend")
        if spent:
            out(f"Model spend: {spent['total']['cost']} (sandbox-ai spend)" + "".join(
                f"; {p(row['key'])} {row['cost']}" for row in spent["models"][:5]))
        for entry, count in seen["credentials"][:10]:
            out(f"  credential {p(entry)} ({count}x)")
        for entry, count in seen["refused"][:10]:
            out(f"  refused {p(entry)} ({count}x)")
        for entry, count in (seen.get("failed") or [])[:10]:
            out(f"  did not answer from the host (not refused by the sandbox): {p(entry)} ({count}x)")
        out(f"Processes started: {seen['processes']}" + (": " + ", ".join(
            f"{p(name)} {count}" for name, count in seen["programs"][:10]) if seen["programs"] else ""))
    shown_refusals = summary.get("refusals") or []
    if shown_refusals:
        out("")
        out(f"Refused, newest last ({len(shown_refusals)}):")
    for entry in shown_refusals:
        process, sandbox, client = entry["process"], entry["sandbox"], entry["client"]
        out(f"  {p(entry['time'])}  {p(entry['what'])[:200]}" + (f"  [rule {p(entry['rule'])}]" if entry["rule"] else ""))
        if entry["reason"]:
            out(f"      why:     {p(entry['reason'])[:300]}")
        if "unknown" in process:
            out(f"      process: " + (p(process["unknown"]) if process.get("own") in ("proxy", "browser") else
                                      f"not identified ({p(process['unknown'])})"))
        elif process:
            out(f"      process: {p(process.get('comm', '?'))} (pid {p(process.get('ns_pid') or process.get('pid'))}, "
                f"uid {p(process.get('uid', '?'))}) {p(process.get('exe') or '')}")
            out(f"      command: {p(' '.join(str(a) for a in process.get('argv') or []))[:300]}")
            if process.get("cwd") or process.get("parents"):
                out(f"      in:      {p(process.get('cwd') or '?')}, started by "
                    f"{p(' < '.join(str(c) for c in process.get('parents') or []) or '?')}")
        if sandbox:
            out("      sandbox: " + ", ".join(f"{key} {p(value)}" for key, value in sandbox.items()))
        if client:
            out("      sent:    " + ", ".join(f"{key} {p(value)}" for key, value in client.items())[:300])
    for server, calls in (summary.get("tool_calls") or {}).items():
        refused = sum(1 for call in calls if call[2:] and call[2] != "allow")
        out(f"MCP {p(server)}: {len(calls)} tool call(s)" + (f", {refused} not allowed outright" if refused else "")
            + ": " + ", ".join(sorted({p(str(call[1])) for call in calls})[:10]))
    for server, refused in (summary.get("mcp_refused") or {}).items():
        out(f"MCP {p(server)}: {refused['count']} connection(s) refused by its network rules, newest last:")
        for record in refused["newest"][-10:]:
            out(f"  {p(record['time'])}  {p(record['address'])}:{p(record['port'])}/{p(record['protocol'])}: "
                f"{p(record['why'])}" + (f"; release it: {p(record['release'])}" if record.get("release") else ""))
    return 0


_textout = None


def textout():
    """sandbox/textout.py, loaded once: the tables and headings of the report."""
    global _textout
    if _textout is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout_for_logs", HERE / "textout.py")
        with LOADING:
            if _textout is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _textout = loaded
    return _textout


_activity = None


def activity_module():
    """sandbox/activity.py, loaded once: how it reads a connection record (upstream_failed, named_target)."""
    global _activity
    if _activity is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_activity_for_logs", HERE / "activity.py")
        with LOADING:
            if _activity is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _activity = loaded
    return _activity


_spend = None
# The kinds of tokens the Statistics count (spend.TOKENS): input not read from or written to the cache, read from it,
# written to it (write_1h: of them for an hour), output (reasoning: of it)
TOKEN_KINDS = ("in", "cached", "write", "write_1h", "out", "reasoning")


def spend_module():
    """sandbox/spend.py, loaded once: the spend logs (collect, rows_of, cost_text) and the kinds of tokens of a usage
    (usage_tokens)."""
    global _spend
    if _spend is None:
        spec = importlib.util.spec_from_file_location("sandbox_spend_for_logs", HERE / "spend.py")
        with LOADING:
            if _spend is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _spend = loaded
    return _spend


def start_log_dir(name):
    """The log directory of the start NAME (its name or id in sandbox-ai list), as sandbox-ai report finds it; None
    when no start has that name (or the registry cannot be read)."""
    try:
        spec = importlib.util.spec_from_file_location("sandbox_report_for_logs", HERE / "report.py")
        report_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(report_module)
        entry = report_module.find_entry(report_module.start_entries(), name)
        if entry is None or entry.get("kind") == "mcp":
            return None
        return Path(report_module.module("activity").session_log_dir(entry.get("id")))
    except Exception:  # noqa: BLE001 - no start known by that name: said as such
        return None


# -- a start's own logs: sandbox-ai logs NAME --supervisor|--launcher|--mcp-calls [--follow] [--lines N] --

# What one look reads of a log's end at most, and the lines it prints by default (--lines). A log is never read
# whole: a session's supervisor.log grows with every start and resume, an MCP server's until it is rotated.
VIEW_BYTES = 8 << 20
VIEW_LINES = 200
LINES_MOST = 1_000_000
FOLLOW_SECONDS = 0.5   # how often --follow looks for more
# The logs of a start, in the order `--list` and the app's Logs menu name them.
START_LOGS = ("supervisor", "launcher", "mcp-calls", "summary", "approvals")
_launchlog = None


def redacted(text):
    """TEXT with what looks like a secret masked, as launcher.log masks its lines (launchlog.redact: progress.scrub's
    patterns for tokens, keys and passwords, HTTP credentials)."""
    global _launchlog
    if _launchlog is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launchlog_for_logs", HERE / "launchlog.py")
        with LOADING:
            if _launchlog is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _launchlog = loaded
    return _launchlog.redact(text)


def launcher_log():
    """launcher.log of this machine (every command of sandbox-ai writes it; launchlog.py)."""
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "launcher.log"


def find_start(name):
    """The entry of the start NAME (its name, id or run, as sandbox-ai list shows it), or None."""
    try:
        spec = importlib.util.spec_from_file_location("sandbox_report_for_start_logs", HERE / "report.py")
        report_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(report_module)
        return report_module.find_entry(report_module.start_entries(), name)
    except Exception:  # noqa: BLE001 - no registry: no start known by that name
        return None


def entry_log_dir(entry):
    """The log directory of the start ENTRY (a session's or a run's; an MCP server has none), or None."""
    if entry.get("kind") == "mcp":
        return None
    if entry.get("kind") == "run":
        try:
            record = activity_module().running_record(entry.get("run"))
        except Exception:  # noqa: BLE001 - not running any more: its log directory is not known here
            record = None
        found = record.get("log_dir") if isinstance(record, dict) else None
        return Path(found) if isinstance(found, str) and found else None
    ident = entry.get("id")
    if isinstance(ident, str) and ident:
        # A start's own: its id is known here - start_log_dir looked it up again among every start (a second listing
        # of all of them, with its podman pod ps, for each `logs NAME --supervisor|--list|--mcp-calls`).
        try:
            return Path(activity_module().session_log_dir(ident))
        except Exception:  # noqa: BLE001 - as start_log_dir: no log directory known for it
            return None
    return start_log_dir(str(entry.get("name")))


def supervisor_log(entry):
    """{"path", "why"} of the supervisor.log of the start ENTRY (start_logs' row): read without its log directory, which
    a stopped start's options (the launcher, its project file) decide - `logs NAME --supervisor` loaded the launcher
    for a row it never showed (performance round 0.2.92 cli p1)."""
    directory = entry.get("directory")
    if entry.get("kind") in ("session", "mcp") and directory:
        path = Path(directory) / "supervisor.log"
        return {"path": str(path), "why": None if path.exists() else "not written yet"}
    return {"path": None, "why": "a run without a kept start writes to its terminal: it has no supervisor.log (a "
                                 "session has one)"}


def start_logs(entry):
    """{log: {"path", "why"}} of the start ENTRY, for each of START_LOGS: PATH where that log is (None: it has none),
    WHY when it has none or none yet (said as such)."""
    kind, directory = entry.get("kind"), entry.get("directory")
    running = entry.get("state") in ("running", "paused")
    found = {"supervisor": supervisor_log(entry)}
    path = launcher_log()
    found["launcher"] = {"path": str(path), "why": None if path.exists() else "not written yet"}
    log_dir = None if kind == "mcp" else entry_log_dir(entry)
    if kind == "mcp" and directory:
        path = Path(directory) / "mcp-calls.jsonl"
        found["mcp-calls"] = {"path": str(path), "why": None if path.exists() else "no tool call yet"}
    elif log_dir is not None:
        path = log_dir / "mcp-calls.jsonl"
        found["mcp-calls"] = {"path": str(path), "why": None if path.exists() else "no MCP tool call yet"}
    else:
        found["mcp-calls"] = {"path": None, "why": "its log directory is not known (it does not run)"}
    if kind == "mcp":
        found["summary"] = {"path": None, "why": "an MCP server has no log directory of its own: its MCP calls"}
    elif log_dir is not None:
        found["summary"] = {"path": str(log_dir), "why": None if log_dir.is_dir() else "no log yet"}
    else:
        found["summary"] = {"path": None, "why": "its log directory is not known (it does not run)"}
    found["approvals"] = {"path": None, "why": None if running else
                          "only while it runs: its questions go with its run directory"}
    return found


def mcp_row(record):
    """One MCP call record (mcp-calls.jsonl) as a row: time, server, event, tool, decision, why, arguments."""
    def cell(key, limit):
        value = record.get(key)
        return "" if value is None else str(value)[:limit]
    what = cell("reason", 300) or cell("why", 300) or cell("rule", 200)
    return "  ".join(part for part in (cell("time", 40), cell("server", 80) or "-", cell("event", 40) or "call",
                                       cell("tool", 200) or "-", cell("decision", 20) or "-", what,
                                       cell("arguments", 600)) if part != "")


# What tail() reads and decodes at a time: a look at the newest 8 MiB of a log held the bytes, a copy of them, their text
# and every line of it at once (~35 MiB) for the 200 lines it shows; read in pieces, only the lines kept are held.
TAIL_PIECE = 1 << 20


def tail(path, lines=VIEW_LINES, since=None, limit=VIEW_BYTES, rows=False, inode=None):
    """The end of the log PATH, as one look shows it: {"path", "size", "start", "end", "skipped_bytes", "restarted",
    "inode", "lines", "skipped_lines", "gap_bytes"} - its newest LINES lines (0: all that was read) of at most its last LIMIT bytes, secrets masked
    (redacted); ROWS: a JSON-lines log shown one record per row (mcp_row), as it was written: a record is masked (or not)
    when it is written, by the setting redact_activity. SINCE (an "end" an earlier look gave): only
    what was written after it, never a line cut in two; a log smaller than SINCE, or another file than INODE (the one
    an earlier look read), was rotated or emptied (RESTARTED: read anew, bounded as a first look). FileNotFoundError:
    no such log."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(str(path), flags)
    info = os.fstat(fd)  # (before Python wraps it, which refuses a folder as "Is a directory: FD": class review R2C-8)
    if not stat.S_ISREG(info.st_mode):
        os.close(fd)
        raise OSError(f"not a regular file: {path}")
    keep = deque(maxlen=lines) if lines and lines > 0 else []
    count, carry, read = 0, b"", 0
    with os.fdopen(fd, "rb") as stream:
        size = info.st_size
        restarted = since is not None and (since > size or (inode is not None and inode != info.st_ino))
        if since is not None and not restarted:
            start = max(since, size - limit)
        else:
            start = max(0, size - limit)
        stream.seek(start)
        # read from the middle of a line: from the next one
        skipping = bool(start) and (since is None or restarted or start != since)
        # Each piece is decoded up to its last newline, the rest goes with the next: a newline is never part of a UTF-8
        # sequence and always ends a line, so the lines are those of the whole text decoded at once (splitlines' other
        # line ends included).
        while read < size - start:
            piece = stream.read(min(TAIL_PIECE, size - start - read))
            if not piece:
                break
            read += len(piece)
            if skipping:
                cut = piece.find(b"\n")
                if cut < 0:
                    continue
                piece, skipping = piece[cut + 1:], False
            piece = carry + piece if carry else piece
            last = piece.rfind(b"\n")
            carry = piece[last + 1:]
            if last >= 0:
                found = piece[:last + 1].decode("utf-8", "replace").splitlines()
                count += len(found)
                keep.extend(found)
    end = start + read
    if since is not None:  # a line still being written waits for the next look
        end -= len(carry)
    elif carry:
        found = carry.decode("utf-8", "replace").splitlines()
        count += len(found)
        keep.extend(found)
    found = list(keep)
    dropped = 0
    if lines:
        dropped = max(0, count - lines)
        found = found[-lines:]
    if rows:
        shown = []
        for line in found:
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                record = None
            shown.append(mcp_row(record) if isinstance(record, dict) else redacted(line))
        found = shown
    # What a follow look (SINCE) did not show: the lines past --lines, and the bytes before the newest LIMIT of what
    # was written since (never read). Said by the viewers (skipped_bytes is where this look began).
    gap = start - since if since is not None and not restarted and start > since else 0
    return {"path": str(path), "size": size, "start": start, "end": end, "skipped_bytes": start,
            "skipped_lines": dropped, "gap_bytes": gap,
            "restarted": restarted, "inode": info.st_ino, "lines": found if rows else [redacted(line) for line in found]}


def log_path(which, target):
    """(path, why) of the log WHICH (supervisor, launcher, mcp-calls) of TARGET: a start's name or id, or a
    directory that holds it; PATH None with WHY when there is none."""
    if which == "launcher":
        return launcher_log(), None
    name = {"supervisor": "supervisor.log", "mcp-calls": "mcp-calls.jsonl"}[which]
    if target is None:
        return None, "name a start (sandbox-ai list) or a directory"
    if Path(target).is_dir():
        return Path(target) / name, None
    entry = find_start(str(target)) if os.sep not in str(target) else None
    if entry is None:
        return None, f"no start or directory named {target} (sandbox-ai list shows the starts)"
    found = supervisor_log(entry) if which == "supervisor" else start_logs(entry)[which]
    return (Path(found["path"]) if found["path"] else None), found["why"]


def said(line):
    print(line, flush=True)  # (--follow into a pipe: each line as it comes)


# --errors: a line of launcher.log at WARNING or ERROR ("TIME PID LEVEL AREA: ..."), a line of supervisor.log with an
# error or a warning ("agent-sandbox: error: ...", "sandbox-ai ...: warning: ...", "Error: ...", a traceback's end).
ERROR_LINE = {"launcher": re.compile(r"^\S+ \S+ \d+ (?:WARNING|ERROR) "),
              "supervisor": re.compile(r"(?:^|: )(?:error|warning|fatal|Error|Warning|FATAL|ERROR|WARNING)\b[:!]|"
                                       r"^Traceback |^\w+(?:Error|Exception): ")}


def errors_only(which, lines):
    """LINES of the log WHICH that are errors or warnings (ERROR_LINE)."""
    pattern = ERROR_LINE.get(which)
    return [line for line in lines if pattern.search(line)] if pattern is not None else lines


def show_log(which, target, lines, follow, as_json, since=None, out=said, rounds=None, sleep=None, errors=False):
    """sandbox-ai logs [NAME] --supervisor|--launcher|--mcp-calls: the log's newest LINES lines (--json: the look as
    tail() gives it), then with FOLLOW what is written to it, until Ctrl+C (ROUNDS: that many looks, for tests).
    ERRORS (--errors): only its errors and warnings (errors_only) - the newest LINES of them."""
    path, why = log_path(which, target)
    if path is None:
        print(f"sandbox-ai logs: {safe(target)} has no {which} log: {why}", file=sys.stderr)
        return 1
    rows = which == "mcp-calls"
    try:
        look = tail(path, 0 if errors else lines, since=since, rows=rows)
        if errors:
            found = errors_only(which, look["lines"])
            look = {**look, "lines": found[-lines:] if lines else found}
    except FileNotFoundError:
        print(f"sandbox-ai logs: no {which} log yet ({safe(path)})", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"sandbox-ai logs: {safe(path)}: {safe(exc.strerror or exc)}", file=sys.stderr)
        return 1
    if as_json:
        out(json.dumps({"log": which, **look, "limit": VIEW_BYTES}))
    else:
        if look["skipped_bytes"]:
            out(f"(the last {VIEW_BYTES >> 20} MiB of {safe(path)}, {look['size']} bytes; older lines not shown)")
        for line in look["lines"]:
            out(safe(line))
    if not follow:
        return 0
    sleep = sleep or time.sleep
    end, done = look["end"], 0
    try:
        while rounds is None or done < rounds:
            done += 1
            sleep(FOLLOW_SECONDS)
            try:
                look = tail(path, 0, since=end, rows=rows, inode=look["inode"])
            except FileNotFoundError:
                continue  # (rotated: the new file comes)
            end = look["end"]
            if errors:
                look = {**look, "lines": errors_only(which, look["lines"])}
            if as_json:
                if look["lines"] or look["restarted"] or look["gap_bytes"]:
                    out(json.dumps({"log": which, **look, "limit": VIEW_BYTES}))
                continue
            if look["restarted"]:
                out("(the log began anew: rotated or emptied)")
            if look["gap_bytes"] or look["skipped_lines"]:
                out(f"(skipped: {look['gap_bytes']} bytes"
                    f"{' and ' + str(look['skipped_lines']) + ' lines' if look['skipped_lines'] else ''} written "
                    "faster than they are read)")
            for line in look["lines"]:
                out(safe(line))
    except KeyboardInterrupt:
        return 0
    return 0


def list_logs(target, as_json, out=print):
    """sandbox-ai logs NAME --list: which logs the start NAME has, where, and why not."""
    entry = find_start(str(target)) if target is not None and os.sep not in str(target) else None
    if entry is None:
        print(f"sandbox-ai logs: no start named {safe(target)} (sandbox-ai list shows the starts)", file=sys.stderr)
        return 1
    found = start_logs(entry)
    if as_json:
        out(json.dumps({"name": entry.get("name"), "kind": entry.get("kind"), "state": entry.get("state"),
                        "logs": found}))
        return 0
    commands = {"supervisor": "--supervisor", "launcher": "--launcher", "mcp-calls": "--mcp-calls", "summary": "",
                "approvals": "(sandbox-ai approvals history NAME)"}
    for which in START_LOGS:
        item = found[which]
        where = safe(item["path"]) if item["path"] else "-"
        state = f"no: {safe(item['why'])}" if item["why"] else "yes"
        out(f"{which:11} {state}  {where}  {commands[which]}".rstrip())
    return 0


def service_live():
    """service_live.py (a start's services: their output), loaded when asked for."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_service_live_for_logs", HERE / "service_live.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def request_view():
    spec = importlib.util.spec_from_file_location("sandbox_request_view", HERE / "request_view.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def wire_view():
    spec = importlib.util.spec_from_file_location("sandbox_wire_view", HERE / "wire_view.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def capture_view():
    spec = importlib.util.spec_from_file_location("sandbox_capture_view", HERE / "capture_view.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def show_wire(records, part, as_json):
    """RECORDS ((id, record) pairs) as they went over the wire (wire_view): text, a record after the other; AS_JSON:
    one JSON object per line - which request (id, time, connection, event, method, url, status) and its "request" and
    "response" views, each with its "text" (PART of it)."""
    views = wire_view()
    for number, record in records:
        if not as_json:
            print(terminal_text(views.render_record(record, part, number)) + "\n")
            continue
        line = {"id": number, **{key: record[key] for key in ("time", "connection", "event", "method", "url", "status",
                                                              "reason", "protocol", "destination", "host")
                                 if key in record}}
        for side in views.SIDES:
            view = views.message(record, side)
            view.pop("_bytes", None)
            line[side] = {**view, "text": views.render(view, part)}
        print(json.dumps(line, ensure_ascii=True))
    return 0


def conn_filter():
    spec = importlib.util.spec_from_file_location("sandbox_conn_filter", HERE / "conn_filter.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def replay_export():
    spec = importlib.util.spec_from_file_location("sandbox_replay_export", HERE / "replay_export.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def numbered(records):
    """(id, record) of RECORDS: the id CONNECTION.N - the Nth record of that connection in the log (a connection that
    carried several requests has several); "-" for a record without a connection number."""
    seen = {}
    for record in records:
        connection = record.get("connection") if isinstance(record, dict) else None
        if isinstance(connection, int) and not isinstance(connection, bool):
            seen[connection] = seen.get(connection, 0) + 1
            yield f"{connection}.{seen[connection]}", record
        else:
            yield "-", record


def show_exports(records, kind):
    """RECORDS ((id, record) pairs) as KIND (replay_export: curl, python, ruby, hex), one after the other."""
    exports, shown = replay_export(), 0
    for number, record in records:
        try:
            text = exports.export(record, kind)
        except ValueError as exc:
            print(f"sandbox-ai logs: {number}: {safe(exc)}", file=sys.stderr)
            continue
        if record.get("event") == "udp":  # (a UDP flow: its datagrams to the target)
            print(safe(f"# --- udp flow {number}: {record.get('protocol', 'udp')} {record.get('destination', '')}".rstrip()))
        else:
            where = record.get("url", "") or f"{record.get('protocol') or 'tcp'} {record.get('destination', '')}"
            print(safe(f"# --- request {number}: {record.get('method', '')} {where}".replace("  ", " ").rstrip()))
        print(terminal_text(text))
        shown += 1
    if not shown:
        print("sandbox-ai logs: no request to export (none passed, or none holds a request)", file=sys.stderr)
        return 1
    return 0


def show_connections(directory, count, mode, part=None, wanted=None, export=None, number=None):
    """The newest COUNT records of the newest connection log of DIRECTORY as MODE shows them, oldest first: None (the
    default) the wire as text, "wire" as JSON lines (wire_view), "parsed" as recorded, else request_view's MODE, one
    JSON object per line. EXPORT (curl, python, ruby): as that command or script instead (replay_export); NUMBER:
    only the request of that id (CONNECTION.N)."""
    views = request_view()
    logs = connection_logs(directory)
    if not logs:
        print(f"sandbox-ai logs: no connection log in {safe(str(directory))}", file=sys.stderr)
        return 1
    # (a record that holds an answer is longer than a line of the other logs: the answer's body up to response_body_limit,
    # 64 MiB at most - lines up to the tail's size are read, the rest is no record of the newest 32 MiB anyway)
    captures = capture_view()
    folder = logs[0].parent

    def attached(record):  # (a connection that was no HTTP: its bytes from the capture file beside the log)
        return captures.attach(record, folder) if isinstance(record, dict) and "capture" in record else record
    pairs = deque(((key, record) for key, record in numbered(iter_records(logs[0], line_bytes=TAIL_BYTES))
                   if (number is None or key == number) and (wanted is None or wanted(record, attached))),
                  maxlen=max(1, count))
    pairs = deque((key, attached(record)) for key, record in pairs)
    if export is not None:
        return show_exports(pairs, export)
    if mode in (None, "wire"):
        return show_wire(pairs, part, mode == "wire")
    records = [record for _, record in pairs]
    if mode in ("response", "proxy"):
        return show_answers(records, mode)
    for record in records:
        print(json.dumps(views.view(record, "recorded" if mode == "parsed" else mode), ensure_ascii=True))
    return 0


def response_view():
    spec = importlib.util.spec_from_file_location("sandbox_response_view", HERE / "response_view.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def show_answers(records, mode):
    """RECORDS (connection log records) as their answers (MODE "response": response_view) or their TLS debug records
    (MODE "proxy": the record's tls_proxy), one JSON object per line: which request (time, method, url, status) and the
    view. A record without one (a refusal has no answer; a log written without the setting tls_debug no debug record)
    is left out; if none has any, stderr says why."""
    views, shown = response_view(), 0
    for record in records:
        view = views.response_view(record) if mode == "response" else views.proxy_view(record)
        if view is None:
            continue
        shown += 1
        line = {key: record[key] for key in ("time", "connection", "method", "url", "status") if key in record}
        line["response" if mode == "response" else "tls_proxy"] = view
        print(json.dumps(line, ensure_ascii=True))
    if not shown:
        print("sandbox-ai logs: " + ("none of these records has an answer (refusals have none)" if mode == "response" else
              "none of these records has a TLS debug record: it is written only when the defaults setting tls_debug "
              "is true (sandbox-ai defaults set tls_debug true; it applies from the next start)"), file=sys.stderr)
    return 0


def cli(argv):
    parser = argparse.ArgumentParser(prog="sandbox-ai logs", description="Summarize a sandbox log directory, or show "
                                     "one of a start's own logs (--supervisor, --launcher, --mcp-calls).")
    parser.add_argument("directory", nargs="?", type=Path,
                        help="a log directory, or the name or id of a start (sandbox-ai list)")
    parser.add_argument("-p", "--project", type=Path, help="Project whose wizard log directory to read")
    parser.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    parser.add_argument("--user", metavar="USER",
                        help="root only: the start NAME of USER (also USER:NAME), read as USER with root's own "
                             "sandbox-ai copy (sandbox-ai list --all-users shows them)")
    shown = parser.add_mutually_exclusive_group()
    shown.add_argument("--supervisor", action="store_const", const="supervisor", dest="which",
                       help="the start's supervisor.log: what its launcher and agent said (a session's or an MCP "
                            "server's)")
    shown.add_argument("--launcher", action="store_const", const="launcher", dest="which",
                       help="launcher.log of this machine: what every sandbox-ai command was asked and decided")
    shown.add_argument("--mcp-calls", action="store_const", const="mcp-calls", dest="which",
                       help="the MCP tool calls, one row each: an MCP server's own, else those of the start's log "
                            "directory (shared by the runs of its project)")
    shown.add_argument("--list", action="store_const", const="list", dest="which",
                       help="which logs the start has, where, and why not")
    shown.add_argument("--service", metavar="NAME",
                       help="what the service NAME of the start wrote (its container's output: podman logs; once "
                            "the container is gone, the output kept in the log directory); with --follow, --lines")
    parser.add_argument("--connections", action="store_true",
                        help="the newest requests of the proxy's newest connection log and their answers as they went "
                             "over the wire (-n N: how many, default 20)")
    parser.add_argument("--grep", metavar="PATTERN",
                        help="with --connections: only the requests whose wire message - request and answer: request "
                             "line, headers, bodies as logged - holds PATTERN (case-insensitive unless --case)")
    parser.add_argument("--regex", action="store_true", help="with --grep: PATTERN is a regular expression")
    parser.add_argument("--case", action="store_true", help="with --grep: upper and lower case differ")
    parser.add_argument("--host", metavar="HOST", help="with --connections: only requests to a host whose name holds HOST "
                                                       "(*.example.org: it and every name below it; !HOST: every "
                                                       "other)")
    parser.add_argument("--method", metavar="METHOD", help="with --connections: only requests of METHOD (GET, POST ...; a "
                                                           "connection that was no HTTP: its protocol); several with "
                                                           "commas")
    parser.add_argument("--status", metavar="STATUS", help="with --connections: only answers of STATUS - 404, a class "
                                                           "like 4xx, none (no answer), refused; several with commas")
    parser.add_argument("--outcome", metavar="OUTCOME", help="with --connections: allowed, refused, asked, pentest-all "
                                                             "(passed by the pentest profile everything), error or "
                                                             "problems (refused, errors, failed, credits used up)")
    parser.add_argument("--kind", metavar="KIND", help="with --connections: http, connection, tcp (no HTTP, its bytes "
                                                       "captured), udp or dns; several with commas")
    parser.add_argument("--content-type", metavar="TYPE", dest="content_type",
                        help="with --connections: only answers whose media type holds TYPE (image, json ...)")
    parser.add_argument("--size", metavar="RANGE", help="with --connections: bytes in and out together - 10k-2M, 10k-, "
                                                        "-2M, >10k, <2M")
    parser.add_argument("--time", metavar="RANGE", help="with --connections: 10:15-11:00, 10:15-, -11:00, 2026-12-19 (a "
                                                        "time of day from the log's first record on)")
    parser.add_argument("--protocol", metavar="PROTOCOL",
                        help="with --connections: only connections that spoke PROTOCOL - http, tls, postgres, mysql, "
                             "mssql, redis, mongodb, ldap, smb, ftp, smtp, pop3, imap, ssh, tcp; several with commas")
    parser.add_argument("--as", choices=("curl", "python", "ruby", "hex"), dest="export",
                        help="with --connections: the request as a curl command, a Python or a Ruby script that sends "
                             "it again as it went over the wire (straight to the target; the proxy's credentials stay "
                             "stars), or a hex dump - the newest, or the one of --id; a connection that was no HTTP as "
                             "a Python script (socket) or a hex dump")
    parser.add_argument("--id", metavar="ID", dest="number",
                        help="with --connections: only the request ID (CONNECTION.N, as the === line names it)")
    parser.add_argument("--part", choices=("all", "headers", "body"),
                        help="with --connections: the whole message (all, the default), only its head, or only its body")
    views = parser.add_mutually_exclusive_group()
    views.add_argument("--wire", action="store_const", const="wire", dest="view",
                       help="with --connections: the wire view as one JSON object per line (for programs)")
    views.add_argument("--parsed", action="store_const", const="parsed", dest="view",
                       help="with --connections: the records as sandbox-ai recorded them (its own representation: "
                            "parsed headers, the body decoded, its own fields), one JSON object per line")
    views.add_argument("--as-sent", action="store_const", const="sent", dest="view",
                       help="with --connections: the request as the agent sent it - its own headers and body, none of "
                            "sandbox-ai's own fields and none of the proxy's additions (the logins stay masked)")
    views.add_argument("--upstream", action="store_const", const="upstream", dest="view",
                       help="with --connections: the request as the proxy forwarded it, with its changes named "
                            "(proxy_changes, proxy_headers; a login's value never)")
    views.add_argument("--response", action="store_const", const="response", dest="view",
                       help="with --connections: the server's answer - status line, headers and the body readable "
                            "(JSON indented, server-sent events assembled; images, video and audio only by type, size "
                            "and SHA-256 unless the setting response_media stored them)")
    views.add_argument("--proxy", action="store_const", const="proxy", dest="view",
                       help="with --connections: the TLS proxy's debug record (TLS details, the decisions, what it "
                            "changed, the timings, who answered the agent); written only with the setting tls_debug")
    parser.add_argument("--errors", action="store_true",
                        help="with --supervisor or --launcher: only its errors and warnings (-n N: the newest N of "
                             "them)")
    parser.add_argument("-f", "--follow", action="store_true",
                        help="with --supervisor, --launcher, --mcp-calls or --service: go on printing what is written "
                             "(Ctrl+C ends)")
    parser.add_argument("-n", "--lines", type=int, metavar="N",
                        help=f"with --supervisor, --launcher, --mcp-calls or --service: the newest N lines (default {VIEW_LINES}; "
                             f"0: all of its last {VIEW_BYTES >> 20} MiB)")
    parser.add_argument("--since", type=int, metavar="BYTES",
                        help="with --supervisor, --launcher or --mcp-calls: only what was written after byte BYTES "
                             "(the \"end\" of an earlier --json look: how a viewer follows a log)")
    a = parser.parse_args(argv)
    if a.lines is not None and not 0 <= a.lines <= LINES_MOST:
        parser.error(f"--lines is 0 to {LINES_MOST}")
    if a.since is not None and a.since < 0:
        parser.error("--since is a byte offset, 0 or more")
    filtering = any(value is not None for value in (a.grep, a.host, a.method, a.status, a.outcome, a.protocol, a.kind,
                                                    a.content_type, a.size, a.time)) or a.regex or a.case
    if filtering and not a.connections:
        parser.error("--grep, --regex, --case, --host, --method, --status, --outcome, --protocol, --kind, "
                     "--content-type, --size and --time go with --connections")
    if (a.regex or a.case) and a.grep is None:
        parser.error("--regex and --case go with --grep")
    wanted = None
    if filtering:
        found = conn_filter()
        try:
            search = found.Search(a.grep or "", regex=a.regex, case=a.case)
            filters = found.Filters(host=a.host, method=a.method, status=a.status, outcome=a.outcome,
                                    protocol=a.protocol, kind=a.kind, content_type=a.content_type, size=a.size,
                                    time=a.time)
        except ValueError as exc:
            parser.error(str(exc))

        chosen = [filters]

        def wanted(record, attached):
            if a.time and len(chosen) == 1 and isinstance(record, dict) and isinstance(record.get("time"), str):
                # (a time of day: the first such time from the log's first record on - a log that crosses midnight)
                chosen.append(found.Filters(host=a.host, method=a.method, status=a.status, outcome=a.outcome,
                                            protocol=a.protocol, kind=a.kind, content_type=a.content_type,
                                            size=a.size, time=a.time, start=record["time"]))
            return isinstance(record, dict) and chosen[-1].matches(record) and \
                search.hits(attached(record) if not search.empty else record)
    if (a.export or a.number) and not a.connections:
        parser.error("--as and --id go with --connections")
    if a.number is not None and not re.fullmatch(r"\d{1,12}\.\d{1,9}", a.number):
        parser.error("--id is CONNECTION.N, as the wire view's === line names it (12.1)")
    if a.export and (a.view or a.part):
        parser.error("--as prints the request as a command or script: no --wire, --parsed, --part or other view")
    if (a.view or a.part) and not a.connections:
        parser.error("--wire, --parsed, --part, --as-sent, --upstream, --response and --proxy go with --connections")
    if a.connections and (a.which is not None or a.follow or a.since is not None or a.json):
        parser.error("--connections takes only --wire, --parsed, --part, --as-sent, --upstream, --response, --proxy "
                     "and --lines")
    if a.part and a.view not in (None, "wire"):
        parser.error("--part goes with the wire view (no --parsed, --as-sent, --upstream, --response, --proxy)")
    if a.service is not None:  # (service_live.py: the container of the start's service, on this host)
        if a.directory is None or a.connections or a.since is not None or a.user is not None:
            parser.error("--service NAME goes with the name of a start (sandbox-ai logs START --service NAME), "
                         "--follow, --lines and --json")
        return service_live().logs_command(str(a.directory), a.service, a.lines, a.follow, a.json)
    if a.which is None and not a.connections and (a.follow or a.since is not None or a.lines is not None):
        parser.error("--follow, --lines and --since go with --supervisor, --launcher or --mcp-calls")
    if a.errors and a.which not in ("supervisor", "launcher"):
        parser.error("--errors goes with --supervisor or --launcher")
    if a.which is not None and a.user is None:
        target = str(a.directory) if a.directory is not None else None
        if a.which == "list":
            if a.follow or a.since is not None:
                parser.error("--list takes neither --follow nor --since")
            return list_logs(target, a.json)
        return show_log(a.which, target, VIEW_LINES if a.lines is None else a.lines, a.follow, a.json, since=a.since,
                        errors=a.errors)
    if a.user is not None:  # (sandbox-ai's dispatcher runs another user's as that user: main.py, allusers.py)
        print("sandbox-ai logs: --user USER goes through sandbox-ai (as root): sandbox-ai logs --user USER NAME",
              file=sys.stderr)
        return 2
    project = Path(a.project or os.getcwd()).expanduser().absolute()
    directory = a.directory or default_log_dir(project)
    if a.directory and not directory.is_dir() and os.sep not in str(a.directory):
        found = start_log_dir(str(a.directory))  # (a start's name or id, as sandbox-ai list shows it)
        if found is not None:
            directory = found
            if not directory.is_dir():
                print(f"sandbox-ai logs: {a.directory} has no log yet (its log directory: {directory})",
                      file=sys.stderr)
                return 1
    if not directory.is_dir():
        if a.directory and os.sep not in str(a.directory):
            print(f"sandbox-ai logs: no log directory or start named {a.directory} (sandbox-ai list shows the "
                  "starts)", file=sys.stderr)
        elif a.directory:
            print(f"sandbox-ai logs: no log directory {directory}", file=sys.stderr)
        else:  # (every start with the connection proxy, the default, keeps its log there)
            print(f"sandbox-ai logs: no log directory yet: nothing has run in {project} yet (a start there keeps its "
                  f"log in {directory}); "
                  "a log kept elsewhere (--log-dir): sandbox-ai logs DIR", file=sys.stderr)
        return 1
    if a.connections:
        count = a.lines if a.lines is not None else 1 if a.export else 20
        return show_connections(directory, count, a.view, a.part, wanted, a.export, a.number)
    summary = summarize(directory)
    summary["telemetry"] = telemetry(directory)
    summary["tool_calls"] = tool_calls()
    summary["mcp_refused"] = mcp_refused()
    summary["refusals"] = refusals(directory)
    if a.json:
        print(json.dumps(summary, indent=2))
        return 0
    return report(summary)


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:]))
