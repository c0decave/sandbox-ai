"""Performance round 4, the commands the desktop app runs again and again (`session parts`, `dns-lists hits`,
`update mode`): what they load. Structural, no clock: a command that only looks something up (and says it is not
there) does not load the launcher (agent_sandbox.py, runtime.py, ... 40 ms), and `update mode` does not load
urllib.request (36 ms: the network is for `update`'s fetches only)."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"

TRACER = r"""
import importlib.util, json, os, runpy, sys
loaded = []
original = importlib.util.spec_from_file_location
def spy(name, location=None, *args, **kwargs):
    loaded.append(os.path.basename(str(location)))
    return original(name, location, *args, **kwargs)
importlib.util.spec_from_file_location = spy
sandbox = sys.argv[1]
sys.argv = ["main.py"] + sys.argv[2:]
code = 0
try:
    runpy.run_path(os.path.join(sandbox, "main.py"), run_name="__main__")
except SystemExit as exc:
    code = exc.code
sys.stderr.write("\nTRACE " + json.dumps({"loaded": loaded, "code": code, "request": "urllib.request" in sys.modules}))
"""


@pytest.fixture
def home(tmp_path):
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SANDBOX_AI", "XDG_"))}
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        (tmp_path / sub).mkdir()
        env[name] = str(tmp_path / sub)
    env["HOME"] = str(tmp_path)
    return env


def trace(args, env):
    done = subprocess.run([sys.executable, "-I", "-c", TRACER, str(SANDBOX), *args], env=env, capture_output=True,
                          text=True, timeout=120)
    head, _, tail = done.stderr.rpartition("\nTRACE ")
    return json.loads(tail), head


def test_session_parts_of_an_unknown_name_loads_no_launcher(home):
    seen, said = trace(["session", "parts", "nosuch", "--json"], home)
    assert seen["code"] not in (0, None)
    assert said.strip() == "sandbox-ai session: nothing named nosuch runs or is kept (see: sandbox-ai list)"
    assert "agent_sandbox.py" not in seen["loaded"] and "runtime.py" not in seen["loaded"]


def test_a_lookup_that_finds_none_says_the_same_with_odd_characters(home):
    seen, said = trace(["session", "parts", "no\x1b[31msuch", "--json"], home)
    assert "nothing named no\\x1b[31msuch runs or is kept" in said
    assert "agent_sandbox.py" not in seen["loaded"]


def test_dns_lists_hits_of_an_unknown_run_loads_no_launcher(home):
    seen, said = trace(["dns-lists", "hits", "--json", "--", "RUN"], home)
    assert seen["code"] not in (0, None)
    assert "no records of a run 'RUN' found" in said
    assert "agent_sandbox.py" not in seen["loaded"] and "runtime.py" not in seen["loaded"]


def test_update_mode_loads_no_urllib_request(home):
    seen, said = trace(["update", "mode", "--json"], home)
    assert seen["code"] in (0, None)
    assert seen["request"] is False


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_update_still_builds_its_redirect_handler_on_demand():
    import urllib.request
    module = load("package_update_for_round4", "package_update.py")
    assert isinstance(module.SameHostRedirect(), urllib.request.HTTPRedirectHandler)
    assert module.same_host_redirect() is module.SameHostRedirect  # one class, built once
    with pytest.raises(AttributeError):
        module.NoSuchThing


@pytest.mark.parametrize("text", ["plain", "tab\tand\nnewline", "\x1b[31mred", "bidi \u202e text", "\u00ad", 42, None])
def test_the_printable_of_net_and_sessions_is_the_launchers(text):
    launcher = load("agent_sandbox_for_round4", "agent_sandbox.py")
    for module in (load("net_for_round4", "net.py"), load("sessions_for_round4", "sessions.py")):
        assert module.printable(text) == launcher.printable(text)
