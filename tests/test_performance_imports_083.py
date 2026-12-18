"""Performance round 2 of 0.2.83 (what the commands the app and the web interface run every few seconds load): `list --json`,
`approvals list --json`, `mcp list --json` and `llm limits --json` loaded hashlib (OpenSSL's libcrypto: 2 ms), secrets,
hmac, base64, socket, tempfile, html, gzip, heapq, queue and datetime (together 6 to 8 ms of 50) for what a few functions need
once in a while: each is now imported where it is used. Structural, no clock: what a command has loaded is read from its own
process; what the functions do is what they did."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
HEAVY = ("hashlib", "hmac", "secrets", "base64", "socket", "html", "gzip", "heapq", "queue", "datetime")
# Python 3.9's collections imports heapq at its top (for Counter.most_common; lazily since 3.10), and every program loads
# collections (functools, re and runpy import it): there heapq is no module a command chose to load (CI of 0.2.83).
HEAVY = tuple(name for name in HEAVY if name != "heapq" or sys.version_info >= (3, 10))

RUNNER = r"""
import json, os, runpy, sys
sandbox = sys.argv[1]
sys.argv = ["main.py"] + sys.argv[2:]
code = 0
try:
    runpy.run_path(os.path.join(sandbox, "main.py"), run_name="__main__")
except SystemExit as exc:
    code = exc.code
sys.stderr.write("\nLOADED " + json.dumps({"code": code, "modules": sorted(name for name in sys.modules if name in %r)}))
""" % (HEAVY,)


@pytest.fixture
def home(tmp_path):
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SANDBOX_AI", "XDG_"))}
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        (tmp_path / sub).mkdir(mode=0o700)
        env[name] = str(tmp_path / sub)
    env["HOME"] = str(tmp_path)
    env["SANDBOX_AI_NO_DEPRECATION"] = "1"
    return env


def loaded_by(args, env):
    done = subprocess.run([sys.executable, "-I", "-c", RUNNER, str(SANDBOX), *args], env=env, capture_output=True, text=True,
                          timeout=120, stdin=subprocess.DEVNULL)
    head, _, tail = done.stderr.rpartition("\nLOADED ")
    found = json.loads(tail)
    return found["code"], found["modules"], head, done.stdout


@pytest.mark.parametrize("args", [["list", "--json"], ["approvals", "list", "--json"], ["mcp", "list", "--json"],
                                  ["llm", "limits", "--json"]])
def test_a_polled_command_loads_none_of_the_heavy_modules(home, args):
    code, modules, said, out = loaded_by(args, home)
    json.loads(out)  # (it ran: its answer is JSON; `llm limits` exits 1 where no limit has been seen yet)
    assert modules == [], f"{' '.join(args)} loaded {modules}"


def test_the_runner_sees_a_module_a_command_does_load(home):
    """`approvals watch --help` is no polled command; hashlib is imported by what the runner itself asks for."""
    code, modules, _, _ = loaded_by(["--version"], home)
    assert code in (0, None) and modules == []
    done = subprocess.run([sys.executable, "-I", "-c", RUNNER.replace("runpy.run_path", "__import__('hashlib') and runpy.run_path"),
                           str(SANDBOX), "--version"], env=home, capture_output=True, text=True, timeout=120)
    assert "hashlib" in json.loads(done.stderr.rpartition("\nLOADED ")[2])["modules"]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_functions_that_need_them_import_them():
    approvals = load("approvals_for_imports_083", "approvals.py")
    entries = [{"id": "a", "state": "open"}]
    assert approvals.watch_stamp(entries) == approvals.watch_stamp([dict(entries[0])]) and len(approvals.watch_stamp(entries)) == 16
    assert len(approvals.copy_folder("/some/rules.json")) == 16
    import socket
    assert socket.EAI_NONAME in approvals.no_such_name()
    starts = load("starts_for_imports_083", "starts.py")
    name = starts.auto_name("claude", "shop", set())
    assert name.startswith("claude-shop-") and len(name) == len("claude-shop-") + 4
    assert starts.auto_name("claude", "shop", set(), lambda n: "1a2b") == "claude-shop-1a2b"
