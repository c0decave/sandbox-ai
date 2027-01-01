#!/usr/bin/env python3
"""Endpoint entries: MCP servers that run outside sandbox-ai's containers, on a machine of yours, reached by the relay
at their address - the catalog entry x64dbg (the Windows debugger's MCP plugin in your Windows VM). Burp's host mode
(burp.py) is the first of them; this module has what they share.

An endpoint entry of a catalog has, beside its image (which only carries files for that machine and is not run):
  "endpoint": {"where": "loopback" | "lan", "port", "path", "token_secret", "files": [{"path", "for", "sha256"}]}
  "rules":    the relay's rules for its tools by default (a ruleset), signed with the catalog
`sandbox-ai mcp add NAME --endpoint URL [--endpoint-token SECRET]` writes a definition reached at URL (mcp_http.py on
this host for each connection, behind the relay: the gateway with the MCP rules, the records, the questions), network
none, no folders, no variables:
  "endpoint": URL                 http on loopback or ("where": "lan") one private address of yours as digits
  "endpoint_token": SECRET        the sandbox-ai secret the relay sends as the Bearer token (sandbox-ai secrets set)
  "endpoint_entry": {"where", "files", "checked", "server", "tools"}   what the entry said, and the last check
  "own_rules": {...}              the entry's rules: a ruleset of this server's own at every start (mcp.py)
The token is read from sandbox-ai's secrets when a connection starts and passed to mcp_http.py in its environment:
it never reaches an agent's sandbox, a definition, an argument or a log line.

  sandbox-ai mcp endpoint NAME files [--out DIR] [--json]   the files the image carries: written, checked, the steps
  sandbox-ai mcp endpoint NAME check [--json]               initialize, tools/list: does the server answer

Standard library only."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
LOADING = threading.RLock()
WHERE = ("loopback", "lan")
SPEC_KEYS = ("where", "port", "path", "token_secret", "files")
FILE_KEYS = ("path", "for", "sha256")
RECORD_KEYS = ("where", "files", "checked", "server", "tools")
SECRET_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
SERVER_NAME = re.compile(r"[A-Za-z0-9_-]{1,32}")  # (mcp.MCP_NAME_PATTERN)
FILE_PATH = re.compile(r"/opt(?:/[A-Za-z0-9._-]+)+")
SHA256 = re.compile(r"[0-9a-f]{64}")
TOKEN_ENV = "SANDBOX_AI_MCP_HTTP_TOKEN"
HINT_ENV = "SANDBOX_AI_MCP_HTTP_HINT"

# What each endpoint entry says to the human, by its catalog id: what it is, where it runs, the steps there.
GUIDES = {
    "mcp:x64dbg": {
        "what": "x64dbg (Windows debugger, in a VM of yours)",
        "hint": ("is x64dbg running in your Windows VM with the MCP plugin started (Plugins, x64dbg-MCP Server; its "
                 "log says listening on ADDRESS:PORT)? sandbox-ai mcp endpoint {name} check says what answers"),
        "steps": (
            "In a Windows VM you can throw away, without your network (debugging RUNS the sample - never on your "
            "own desktop): take a snapshot first; install x64dbg (x64dbg.com).",
            "Copy {x64} into x64dbg's x64\\plugins folder (and {x32} into x32\\plugins for 32-bit programs). "
            "Start x64dbg: its log says the plugin loaded and its token was made.",
            "Plugins, x64dbg-MCP Server, Configure: IP Address = the VM's host-only address ({address}) - NOT "
            "0.0.0.0 (every interface: the VM's other networks reach it too); Port {port}; Save.",
            "Copy the token there (Copy) and give it to sandbox-ai here: sandbox-ai secrets set {secret}.",
            "After a sample ran, treat the VM as lost: revert it to its snapshot (a sample can read the token in "
            "x64dbg's folder) and make a new token (Generate) for the next one.",
        ),
    },
}


def guide(definition):
    return GUIDES.get(str((definition or {}).get("source") or ""), {})


def http_module():
    """mcp_http.py (its URL check and its client), loaded once; burp.py takes this one too."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_http_for_burp", HERE / "mcp_http.py")
    global _http
    with LOADING:
        if _http is None:
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _http = loaded
    return _http


_http = None
_runtime = None


def runtime_module():
    """runtime.py (its rules reader), loaded once."""
    global _runtime
    with LOADING:
        if _runtime is None:
            spec = importlib.util.spec_from_file_location("sandbox_ai_runtime_for_endpoints", HERE / "runtime.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _runtime = loaded
    return _runtime


# --- the catalog entry ------------------------------------------------------------------------------------------------

def is_endpoint_entry(entry):
    return isinstance(entry, dict) and isinstance(entry.get("endpoint"), dict)


def checked_spec(spec, where):
    """An entry's "endpoint" SPEC checked (ValueError names WHERE): its keys, its files under /opt."""
    if not isinstance(spec, dict) or set(spec) - set(SPEC_KEYS) or spec.get("where") not in WHERE:
        raise ValueError(f"{where}: endpoint is {{where (loopback or lan), port, path, token_secret, files}}")
    port = spec.get("port")
    if isinstance(port, bool) or not isinstance(port, int) or not 0 < port < 65536:
        raise ValueError(f"{where}: endpoint port must be 1-65535")
    if not isinstance(spec.get("path", "/"), str) or not re.fullmatch(r"/[A-Za-z0-9._~/-]{0,200}", spec.get("path", "/")):
        raise ValueError(f"{where}: endpoint path must be a plain path")
    if "token_secret" in spec and not SECRET_NAME.fullmatch(str(spec["token_secret"])):
        raise ValueError(f"{where}: endpoint token_secret must be a secret's name")
    files = spec.get("files", [])
    if not isinstance(files, list) or len(files) > 8:
        raise ValueError(f"{where}: endpoint files must be a list of at most 8")
    for item in files:
        checked_file(item, where)
    return spec


def checked_file(item, where):
    if not isinstance(item, dict) or set(item) - set(FILE_KEYS) or not FILE_PATH.fullmatch(str(item.get("path"))) or \
            ".." in str(item.get("path")).split("/") or not isinstance(item.get("for", ""), str) or \
            len(item.get("for", "")) > 200 or ("sha256" in item and not SHA256.fullmatch(str(item["sha256"]))):
        raise ValueError(f"{where}: an endpoint file is {{path (under /opt), for, sha256}}")
    return item


def checked_rules(rules, name):
    """RULES (an entry's or a definition's own rules) checked as a ruleset of server NAME's own: every MCP rule and
    untrusted source names that server (the catalog's name, or the name it was added as); ValueError otherwise."""
    if not isinstance(rules, dict):
        raise ValueError(f"{name}: its own rules must be a ruleset")
    for section in ("mcp", "untrusted"):
        for item in rules.get(section) or []:
            if not isinstance(item, dict) or item.get("server") not in (name, *own_names(rules)):
                raise ValueError(f"{name}: its own rules may name only this server ({section} "
                                 f"{str(item.get('id') if isinstance(item, dict) else item)[:60]})")
    R = runtime_module()
    try:
        R.Ruleset.validated(rules, f"{name}'s own rules")
    except R.RuleError as exc:
        raise ValueError(str(exc)) from None
    if rules.get("defaults") or rules.get("http") or rules.get("tool") or rules.get("devices"):
        raise ValueError(f"{name}: its own rules are MCP rules and untrusted sources only")
    return rules


def own_names(rules):
    """The one server name RULES were written for (the catalog's): the rules of a server added under another name.
    A name, never a pattern: rules naming "*" (or a list) name no server of their own."""
    names = {item.get("server") if isinstance(item.get("server"), str) else None
             for section in ("mcp", "untrusted") for item in rules.get(section) or [] if isinstance(item, dict)}
    return tuple(names) if len(names) == 1 and all(isinstance(n, str) and SERVER_NAME.fullmatch(n) for n in names) \
        else ()


def rules_for(rules, local):
    """RULES (a server's own) for the server as it is named here, LOCAL: every rule and source names LOCAL."""
    return {**rules, **{section: [{**item, "server": local} for item in rules.get(section) or []]
                        for section in ("mcp", "untrusted")}}


# --- the definition ---------------------------------------------------------------------------------------------------

def is_lan(definition):
    return isinstance(definition.get("endpoint_entry"), dict) and definition["endpoint_entry"].get("where") == "lan"


def checked_record(record, definition, where):
    """A definition's "endpoint_entry" RECORD checked (mcp.validated_image)."""
    if not isinstance(record, dict) or set(record) - set(RECORD_KEYS) or record.get("where") not in WHERE:
        raise ValueError(f"{where}: endpoint_entry is {{{', '.join(RECORD_KEYS)}}}")
    for item in record.get("files") or []:
        checked_file(item, where)
    for key, limit in (("checked", 40), ("server", 100)):
        if record.get(key) is not None and not (isinstance(record[key], str) and len(record[key]) <= limit):
            raise ValueError(f"{where}: endpoint_entry {key} must be text")
    if record.get("tools") is not None and (isinstance(record["tools"], bool) or not isinstance(record["tools"], int)):
        raise ValueError(f"{where}: endpoint_entry tools must be a number")
    if "endpoint" not in definition:
        raise ValueError(f"{where}: endpoint_entry needs its endpoint")
    return record


def checked_token_name(name, where):
    if not isinstance(name, str) or not SECRET_NAME.fullmatch(name):
        raise ValueError(f"{where}: endpoint_token must name a secret (sandbox-ai secrets set NAME)")
    return name


def url_of(spec, given):
    """The endpoint URL: GIVEN (--endpoint), else - for a server of this host - its port and path on 127.0.0.1."""
    if given:
        return given
    if spec.get("where") == "loopback":
        return f"http://127.0.0.1:{spec['port']}{spec.get('path', '/')}"
    raise ValueError(f"--endpoint http://ADDRESS:{spec['port']}{spec.get('path', '/')} is needed: the address of the "
                     "machine it runs on (a VM's host-only address such as 192.168.56.101; ADDRESS as digits)")


def shaped(local, definition, options, entry):
    """The definition `mcp add` writes for the endpoint ENTRY (DEFINITION: what mcp.definition_from_entry made of it;
    OPTIONS: {"url", "token_secret"}). ValueError for what cannot work."""
    spec = checked_spec(entry.get("endpoint"), entry.get("name"))
    for key in ("vpn", "allow_private", "allow_tcp", "allow_hosts"):
        if definition.get(key):
            raise ValueError(f"{local} is reached at its endpoint by sandbox-ai's relay: no --vpn, --allow-private, "
                             "--allow-tcp or --allow-host (it has no network of its own; the relay reaches exactly "
                             "that address and port)")
    url = url_of(spec, options.get("url"))
    http_module().checked_url(url, lan=spec["where"] == "lan")
    secret = options.get("token_secret") or spec.get("token_secret")
    base = {key: value for key, value in definition.items()
            if key not in ("mounts", "env", "env_optional", "env_values", "env_secrets", "network", "hosts",
                           "allow_private", "allow_tcp", "allow_hosts", "vpn", "memory", "cpus", "pids", "tmp", "pid1", "tmp_exec")}
    shaped_definition = {**base, "network": "none", "endpoint": url,
                         "endpoint_entry": {"where": spec["where"], "files": [dict(item) for item in
                                                                              spec.get("files") or []],
                                            "checked": None, "server": None, "tools": None}}
    if secret:
        shaped_definition["endpoint_token"] = checked_token_name(secret, local)
    return shaped_definition


# --- talking to it ----------------------------------------------------------------------------------------------------

MODERN = "2026-07-28"  # the MCP revision without a handshake (docs/design/mcp-protocol-2026.md)
VERSION_META = "io.modelcontextprotocol/protocolVersion"


def modern_message(ident, method, version, params=None):
    """A request of MCP 2026-07-28: no initialize, the version and the client's capabilities in params._meta."""
    return {"jsonrpc": "2.0", "id": ident, "method": method, "params": {**(params or {}), "_meta": {
        VERSION_META: version, "io.modelcontextprotocol/clientCapabilities": {},
        "io.modelcontextprotocol/clientInfo": {"name": "sandbox-ai-endpoint-check", "version": "1"}}}}


def answer_of(messages, ident):
    """The response (a dict with a result or an error) to request IDENT among MESSAGES, or None."""
    return next((m for m in messages if isinstance(m, dict) and m.get("id") == ident and "method" not in m), None)


def modern_versions(refused):
    """The revisions of 2026-07-28 or later to try after the answer REFUSED (the error of a request without _meta: a
    modern server's -32022 names what it supports in error.data.supported): those first, then MODERN."""
    error = (refused or {}).get("error") if isinstance((refused or {}).get("error"), dict) else {}
    data = error.get("data") if isinstance(error.get("data"), dict) else {}
    listed = [v[:40] for v in data.get("supported") or [] if isinstance(v, str) and v >= MODERN] \
        if isinstance(data.get("supported"), list) else []
    return sorted(set(listed), reverse=True) + ([MODERN] if MODERN not in listed else [])


def open_endpoint(client, name, refused_text="no answer to initialize"):
    """How CLIENT (an mcp_http Bridge) talks to its endpoint, found as a dual-era client does: the handshake first
    (initialize 2025-06-18: the servers of 2024-11-05..2025-11-25), and when that is not answered with a result (a
    server of 2026-07-28 only has no initialize: it answers an error), server/discover with the version in _meta.
    Returns (version, result of initialize or of server/discover, modern: bool); ValueError when neither works."""
    refused = None
    try:
        messages, session = client.post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": name, "version": "1"}}})
        refused = answer_of(messages, 1)
        result = (refused or {}).get("result")
        if isinstance(result, dict):
            client.session = session
            if isinstance(result.get("protocolVersion"), str):
                client.protocol = result["protocolVersion"][:40]
            client.post({"jsonrpc": "2.0", "method": "notifications/initialized"})
            return client.protocol, result, False
    except ValueError as exc:  # (an HTTP error without a JSON-RPC error body: the era is read the same way)
        if "HTTP 401" in str(exc):  # (a wrong token is the same for either era)
            raise
        refused = {"error": {"message": str(exc)}}
    versions, tried = modern_versions(refused), []
    while versions and len(tried) < 4:
        version = versions.pop(0)
        tried.append(version)
        try:
            messages, _ = client.post(modern_message(1, "server/discover", version, {}))
        except ValueError:
            continue
        found = answer_of(messages, 1)
        if isinstance((found or {}).get("result"), dict):
            return version, found["result"], True
        # (-32022: the versions the server supports: one of them, newer than ours, is tried too)
        versions += [v for v in modern_versions(found) if v not in tried and v not in versions and v != MODERN]
    if isinstance(refused, dict) and isinstance(refused.get("error"), dict):
        raise ValueError(f"initialize was refused: {str(refused['error'].get('message'))[:300]}")
    raise ValueError(refused_text)


TOOL_PAGES = 100  # pages of a tools/list that is followed (nextCursor): the checks read them all, up to this many


def probe(url, lan=False, token=None, timeout=10.0, close=False):
    """{"ok", "tools" (names), "server" (its name and version), "protocol", "error"} of the MCP endpoint URL:
    initialize (or, for a server of MCP 2026-07-28 only, server/discover), tools/list (CLOSE: the session ended
    after, as Burp's extension wants). TOKEN: its Bearer token."""
    http = http_module()
    try:
        client = http.Bridge(url, out=io.StringIO(), timeout=timeout, lan=lan, token=token)
        version, result, modern = open_endpoint(client, "sandbox-ai-endpoint-check")
        tools, cursor, seen = [], None, set()
        for page in range(TOOL_PAGES):  # (a server may list its tools in pages: nextCursor)
            ident, params = (2 if page == 0 else 100 + page), ({"cursor": cursor} if cursor else {})
            listing = modern_message(ident, "tools/list", version, params) if modern else \
                {"jsonrpc": "2.0", "id": ident, "method": "tools/list", "params": params}
            messages, _ = client.post(listing)
            listed = (answer_of(messages, ident) or {}).get("result")
            tools += [str(t.get("name")) for t in (listed or {}).get("tools") or [] if isinstance(t, dict)]
            cursor = listed.get("nextCursor") if isinstance(listed, dict) else None
            if not isinstance(cursor, str) or not cursor or cursor in seen:
                break
            seen.add(cursor)
        if not tools:
            raise ValueError("it lists no tools")
        if close and not modern:
            with contextlib.suppress(Exception):  # (the server ends an idle session itself)
                client.post(None, method="DELETE")
        info = result.get("serverInfo") if isinstance(result.get("serverInfo"), dict) else {}
        meta = result.get("_meta") if isinstance(result.get("_meta"), dict) else {}
        if not info and isinstance(meta.get("io.modelcontextprotocol/serverInfo"), dict):
            info = meta["io.modelcontextprotocol/serverInfo"]  # (2026-07-28 carries it in the result's _meta)
        return {"ok": True, "tools": sorted(tools), "protocol": version,
                "server": f"{str(info.get('name') or '?')[:60]} {str(info.get('version') or '')[:20]}".strip(),
                "error": None}
    except Exception as exc:  # noqa: BLE001 - said, never raised: a check
        text = str(exc)
        if token:
            text = text.replace(token, "[token]")
        return {"ok": False, "tools": [], "protocol": None, "server": None, "error": text[:600]}


def call(url, name, arguments, lan=False, token=None, timeout=30.0):
    """The result of one tools/call of NAME on the endpoint URL (the handshake or, for a server of 2026-07-28 only,
    server/discover first: open_endpoint), or {"error": TEXT}: the live check's read-only call."""
    http = http_module()
    try:
        client = http.Bridge(url, out=io.StringIO(), timeout=timeout, lan=lan, token=token)
        version, _, modern = open_endpoint(client, "sandbox-ai-live")
        params = {"name": name, "arguments": arguments}
        if modern:  # (the tools' x-mcp-header marks, which the call's headers mirror, come with the list)
            listing = modern_message(3, "tools/list", version, {})
            client.listed(listing, answer_of(client.post(listing)[0], 3))
        request = modern_message(2, "tools/call", version, params) if modern else \
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": params}
        messages, _ = client.post(request)
        found = answer_of(messages, 2)
        if found is None:
            return {"error": "no answer"}
        return found.get("result") if "result" in found else {"error": str(found.get("error"))[:600]}
    except Exception as exc:  # noqa: BLE001 - said, never raised: a check
        return {"error": (str(exc).replace(token, "[token]") if token else str(exc))[:600]}


def where_text(definition):
    endpoint = str(definition.get("endpoint") or "")
    return endpoint.split("//", 1)[-1].split("/", 1)[0]


def label(definition):
    """How people read an endpoint server: "x64dbg (Windows debugger, in a VM of yours) at 192.168.56.101:9094"."""
    what = guide(definition).get("what") or str(definition.get("description") or definition.get("source") or "")
    return f"{what} at {where_text(definition)}"


def probe_text(definition, found):
    if found["ok"]:
        return (f"{label(definition)} answers: {found['server'] or '?'}, {len(found['tools'])} tools"
                + (f" (MCP {found['protocol']})" if found.get("protocol") else ""))
    hint = guide(definition).get("hint", "").replace("{name}", str(definition.get("_name") or "NAME"))
    return f"{label(definition)} does not answer ({found['error']})" + (f": {hint}" if hint else "")


def check(local, definition, out=print, token=None, write=None):
    """Whether the endpoint answers (probe), said; the server's name, its number of tools and when, kept in the
    definition (WRITE: mcp.write_definition). Returns the definition."""
    found = probe(definition["endpoint"], lan=is_lan(definition), token=token)
    out(f"sandbox-ai mcp: {probe_text({**definition, '_name': local}, found)}")
    if not found["ok"]:
        return definition
    record = {**definition["endpoint_entry"], "server": found["server"], "tools": len(found["tools"]),
              "checked": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    changed = {**definition, "endpoint_entry": record}
    if write is not None:
        write(local, changed)
    return changed


# --- the files the image carries ------------------------------------------------------------------------------------

def data_folder(local):
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai" / "endpoints" / local


def sha256_of(path):
    import hashlib  # (here: a definition's check loads this module, only an endpoint's files hash)
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def copy_out(definition, paths, folder, run):
    """PATHS (and each PATH.sha256 beside it) of the server's signed image (podman create/cp; never started) or its
    rootfs, copied into FOLDER under their names; ValueError when one is not there."""
    rootfs = (definition.get("rootfs") or {}).get("path") if isinstance(definition.get("rootfs"), dict) else None
    wanted = [source for path in paths for source in (path, path + ".sha256")]
    if definition.get("image"):
        created = run(["podman", "create", "--pull=never", definition["image"]], capture_output=True, text=True,
                      timeout=120, check=False)
        container = (created.stdout or "").strip().splitlines()[-1:] if created.returncode == 0 else []
        if not container:
            raise ValueError(f"the image {definition['image']} is not there (sandbox-ai mcp add pulls it): "
                             f"{(created.stderr or '').strip()[-300:]}")
        try:
            for source in wanted:
                copied = run(["podman", "cp", f"{container[0]}:{source}", str(Path(folder) / Path(source).name)],
                             capture_output=True, text=True, timeout=120, check=False)
                if copied.returncode != 0:
                    raise ValueError(f"the image has no {source}: {(copied.stderr or '').strip()[-300:]}")
        finally:
            run(["podman", "rm", "-f", container[0]], capture_output=True, text=True, timeout=60, check=False)
    elif rootfs:
        for source in wanted:
            found = Path(rootfs) / source.lstrip("/")
            if found.is_symlink() or not found.is_file():
                raise ValueError(f"the rootfs has no {source}")
            shutil.copyfile(found, Path(folder) / Path(source).name)
    else:
        raise ValueError("the server has neither its image nor its rootfs")


def checked_copy(folder, path, wanted=None):
    """The SHA-256 of the copy of PATH in FOLDER: it must match the .sha256 beside it in the image, and WANTED (the
    signed catalog entry's) when that is known; ValueError otherwise."""
    name = Path(path).name
    words = (Path(folder) / (name + ".sha256")).read_text(errors="replace").split()
    beside = words[0].lower() if words else ""
    found = sha256_of(Path(folder) / name)
    if not SHA256.fullmatch(beside) or found != beside:
        raise ValueError(f"{name} of the image does not match its SHA-256 ({found} against {beside or 'none'})")
    if wanted and found != wanted:
        raise ValueError(f"{name} of the image does not match the SHA-256 of its catalog entry ({found} against "
                         f"{wanted})")
    return found


def podman_run(argv, **options):
    """Podman, as copy_out runs it (a test's stand-in replaces this)."""
    return subprocess.run(argv, **options)


def files(local, definition, destination=None, run=None):
    """[{"path" (here), "name", "sha256", "for"}]: the files the endpoint entry's image carries for the other machine,
    written to DESTINATION (default: sandbox-ai's data folder, endpoints/LOCAL/), each checked (checked_copy)."""
    run = run or podman_run
    listed = (definition.get("endpoint_entry") or {}).get("files") or []
    if not listed:
        return []
    destination = Path(destination) if destination else data_folder(local)
    destination.mkdir(parents=True, exist_ok=True)
    written = []
    with tempfile.TemporaryDirectory(prefix=".endpoint-files-", dir=str(destination)) as scratch:
        copy_out(definition, [item["path"] for item in listed], scratch, run)
        for item in listed:
            name = Path(item["path"]).name
            sha = checked_copy(scratch, item["path"], item.get("sha256"))
            os.chmod(Path(scratch) / name, 0o644)
            os.replace(Path(scratch) / name, destination / name)
            written.append({"path": str(destination / name), "name": name, "sha256": sha, "for": item.get("for", "")})
    return written


def steps(local, definition, written=()):
    """The steps on the other machine (the entry's guide), with the files written and the endpoint's address."""
    found = guide(definition)
    if not found:
        return []
    names = {Path(item["name"]).suffix: item for item in written}
    host = where_text(definition).rsplit(":", 1)[0].strip("[]")
    port = where_text(definition).rsplit(":", 1)[-1]
    values = {"x64": (names.get(".dp64") or {}).get("path", "x64dbg-MCP-Server.dp64"),
              "x32": (names.get(".dp32") or {}).get("path", "x64dbg-MCP-Server.dp32"),
              "address": host, "port": port, "secret": definition.get("endpoint_token") or "TOKEN", "name": local}
    return [text.format(**values) for text in found.get("steps", ())]


def bind_warning(definition):
    """The warning about where the plugin listens, for an endpoint on another machine: sandbox-ai cannot see that
    machine's sockets (Burp's host mode can: burp.bind_warning), so it says what to check there."""
    if not is_lan(definition):
        return None
    host = where_text(definition).rsplit(":", 1)[0].strip("[]")
    return (f"the server must listen on {host} only, the VM's host-only address: with 0.0.0.0 every network of the "
            "VM reaches it (its other interfaces too), and on a bridged address your whole network does - x64dbg's "
            "log says where it listens (listening on http://ADDRESS:PORT/)")


def after_add(local, definition, out=print, run=None, secret_value=None, write=None):
    """What `mcp add` does for an endpoint entry once the definition is written: the files written and shown with
    their SHA-256, the steps on the other machine, the token's secret looked for, the endpoint checked."""
    try:
        written = files(local, definition, run=run)
        for item in written:
            out(f"sandbox-ai mcp: {item['name']} for {item['for']}: {item['path']} (SHA-256 {item['sha256']})")
    except (OSError, ValueError) as exc:
        written = []
        out(f"sandbox-ai mcp: the files were not written ({exc}); sandbox-ai mcp endpoint {local} files writes them")
    for number, text in enumerate(steps(local, definition, written), 1):
        out(f"sandbox-ai mcp: {number}. {text}")
    warning = bind_warning(definition)
    if warning:
        out(f"sandbox-ai mcp: warning: {warning}")
    secret = definition.get("endpoint_token")
    token = secret_value(secret) if secret and secret_value else None
    if secret and token is None:
        out(f"sandbox-ai mcp: the secret {secret} is not set yet: sandbox-ai secrets set {secret} (the token of "
            f"{label(definition)}), then sandbox-ai mcp endpoint {local} check")
        return definition
    return check(local, definition, out, token=token, write=write)
