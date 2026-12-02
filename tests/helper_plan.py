#!/usr/bin/env python3
"""In a fake host's environment: the start ARGV's dry run in this process (its arguments kept), then each helper's
sandbox as its MCP server would be started (mcp.helper_command) as a dry run of its own: one JSON line out."""
import importlib.util, json, subprocess, sys, contextlib, io
from pathlib import Path
ROOT = Path(sys.argv[1])
argv = json.loads(sys.argv[2])
def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module); return module
s = load("agent_sandbox", "agent_sandbox.py")
state = {}
out = io.StringIO()
with contextlib.redirect_stdout(out):
    status = s.launch_once(argv, state=state)
a = state["a"]
mcp = s.load_mcp_module()
result = {"status": status, "lead": json.loads(out.getvalue()), "helpers": {}}
for name, definition in (a.helper_definitions or {}).items():
    plan = mcp.server_network(name, definition, getattr(a, "vpn", None))
    directory = Path(sys.argv[3]) / name
    directory.mkdir(parents=True, exist_ok=True)
    cmd = mcp.helper_command(name, plan, a, directory, directory / "sock", None)
    cut = cmd.index("--")
    dry = [*cmd[:cut], "--dry-run", *cmd[cut:]]
    done = subprocess.run(dry, capture_output=True, text=True)
    result["helpers"][name] = {"argv": cmd, "status": done.returncode, "stderr": done.stderr[-3000:],
                               "plan": json.loads(done.stdout) if done.returncode == 0 else None}
print(json.dumps(result))
