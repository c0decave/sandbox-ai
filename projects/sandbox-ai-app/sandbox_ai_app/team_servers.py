"""The MCP servers a project defines itself, registered on a host (dead-end audit r4 P9).

A single start reads them from the project's trusted .sandbox-ai.json; a team's members start without the project
file, so the launcher there knows a server only from that host's mcp.json. Instead of "use MCP servers registered
with sandbox-ai mcp", the Board registers them: each definition goes to that host's own `sandbox-ai mcp import`
(standard input; checked there as mcp.json is), the folders it names kept as the project names them - what a single
start from the project file mounts too. A server of that name the host has already is used as it is."""
import json

SCHEMA, VERSION = "sandbox-ai-mcp-export", 1  # (sandbox/mcp_copy.py: what `mcp import` reads)
IMPORT_SECONDS = 900  # (an image may be looked up there)


def document(name, definition):
    """The export document `sandbox-ai mcp import` reads for the server NAME with DEFINITION. Its secrets, folders
    and network are read from the definition by the importing host itself (never taken from the document)."""
    return {"schema": SCHEMA, "version": VERSION, "name": name,
            "kind": "image" if "image" in definition or "rootfs" in definition else "command",
            "definition": definition, "secrets": [], "paths": [], "network": {}}


def answer(result):
    """The plan `mcp import --json` printed ((status, out, err)); ValueError with what it said when it printed none."""
    status, out, err = result
    try:
        data = json.loads(out)
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("problems"), list):
        raise ValueError((err or out or "").strip()[-1500:] or f"exit status {status}")
    return data


def register(sai, host, definitions):
    """Register the servers DEFINITIONS ({name: definition}) on HOST ("local": this machine) where it has none of
    that name: (the names registered, [(name, what that host cannot take as it is)]). ValueError (HostTooOld: an
    older sandbox-ai there) when the host could not be asked."""
    there = {entry.get("name") for entry in sai.host_mcp_list(host)}
    made, problems = [], []
    for name, definition in definitions.items():
        if name in there:
            continue
        text = json.dumps(document(name, definition))
        plan = answer(sai.host_run(host, "mcp", "import", "-", "--json", "--dry-run", timeout=120, input=text))
        keep = [f"--path={path['path']}={path['path']}" for path in plan.get("paths") or []
                if isinstance(path, dict) and isinstance(path.get("path"), str)]
        done = answer(sai.host_run(host, "mcp", "import", "-", "--json", *keep, timeout=IMPORT_SECONDS, input=text))
        said = [str(problem.get("text") or "") for problem in done["problems"] if isinstance(problem, dict)]
        if said or not done.get("written"):
            problems.append((name, "; ".join(said) or "not written"))
        else:
            made.append(name)
    return made, problems
