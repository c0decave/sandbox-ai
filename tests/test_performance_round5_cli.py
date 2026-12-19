"""Performance round 5, commands that loaded the 2 MB launcher (agent_sandbox.py, runtime.py: ~100 ms of unmarshal
and execution) for something small. Structural, no clock: what a command loads is seen through an audit hook on exec
(the code of agent_sandbox.py or runtime.py running), the light copies are proven equal to the launcher's."""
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
import json, os, runpy, sys
loaded = set()
def hook(event, args):
    if event == "exec":
        name = os.path.basename(getattr(args[0], "co_filename", "") or "")
        if name in ("agent_sandbox.py", "runtime.py"):
            loaded.add(name)
sys.addaudithook(hook)
sandbox = sys.argv[1]
sys.argv = ["main.py"] + sys.argv[2:]
code = 0
try:
    runpy.run_path(os.path.join(sandbox, "main.py"), run_name="__main__")
except SystemExit as exc:
    code = exc.code
sys.stderr.write("\nTRACE " + json.dumps({"loaded": sorted(loaded), "code": code}))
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
    """({"loaded": [...], "code"}, what it wrote to stderr, what it wrote to stdout)."""
    done = subprocess.run([sys.executable, "-I", "-c", TRACER, str(SANDBOX), *args], env=env, capture_output=True,
                          text=True, timeout=120, stdin=subprocess.DEVNULL)
    head, _, tail = done.stderr.rpartition("\nTRACE ")
    return json.loads(tail), head, done.stdout


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_tracer_sees_a_command_that_does_load_the_launcher(home):
    seen, _, _ = trace(["usage", "--json"], home)
    assert "agent_sandbox.py" in seen["loaded"] or seen["code"] not in (0, None)


@pytest.mark.parametrize("text", ["plain", "tab\tand\nnewline", "\x1b[31mred", "bidi \u202e text", "\u00ad", 42, None])
def test_the_printable_of_starts_is_the_launchers(text):
    launcher = load("agent_sandbox_for_round5", "agent_sandbox.py")
    assert load("starts_for_round5", "starts.py").launcher_printable(text) == launcher.printable(text)


def test_why_of_nothing_ended_loads_no_launcher(home):
    seen, said, out = trace(["why", "--json"], home)
    assert seen["code"] in (0, None), said
    assert json.loads(out)["ended"] == []
    assert seen["loaded"] == []


@pytest.fixture
def host(tmp_path):
    from live_fakes import Host
    made = Host(tmp_path)
    made.add_image("localhost/claude-sandbox:latest")
    made.env["SANDBOX_AI_WHY_NO_HOST_CHECKS"] = "1"
    return made


def test_why_of_an_ended_start_loads_no_launcher(host):
    from test_why_ended import started
    name = started(host, 3)
    plain = host.run("why", name)
    seen, said, out = trace(["why", name], host.env)
    assert seen["loaded"] == [] and seen["code"] in (0, None), said
    assert out == plain.stdout
    seen, said, out = trace(["why", name, "--json"], host.env)
    assert seen["loaded"] == [] and json.loads(out)["name"] == name
    seen, said, out = trace(["why"], host.env)
    assert seen["loaded"] == []


def fake_run(home, name="r1"):
    folder = Path(home["XDG_RUNTIME_DIR"]) / "sandbox-ai" / "runs" / name
    (folder / "approvals").mkdir(parents=True)
    (folder / "run.json").write_text(json.dumps({"run": name, "pid": os.getpid(), "agent": "claude"}))


@pytest.mark.parametrize("args", [["mode", "r1", "--json"], ["mode", "r1"], ["mode"], ["mode", "--help"]])
def test_showing_a_mode_loads_no_launcher(home, args):
    fake_run(home)
    seen, said, out = trace(args, home)
    assert seen["loaded"] == [] and seen["code"] in (0, None), said
    assert out


def test_changing_a_mode_still_loads_the_launcher(home):
    fake_run(home)
    seen, _, _ = trace(["mode", "r1", "high", "--dry-run"], home)
    assert "agent_sandbox.py" in seen["loaded"]


def test_the_mode_shown_is_the_same_with_and_without_the_launcher(home, monkeypatch):
    for key, value in home.items():
        if key.startswith("XDG_") or key == "HOME":
            monkeypatch.setenv(key, value)
    fake_run(home)
    light, full = load("mode_cmd_light_round5", "mode_cmd.py"), load("mode_cmd_full_round5", "mode_cmd.py")
    full.launcher()  # (the launcher is there: the modes, the printable and the policy are its own)
    assert "agent_sandbox" not in light._modules and "agent_sandbox" in full._modules
    if not full.module("configio").no_policy_file():
        pytest.skip("this machine has an administrator's policy file")
    assert light.show("r1") == full.show("r1")
    assert [*light.show_lines(light.show("r1"))] == [*full.show_lines(full.show("r1"))]
    assert "agent_sandbox" not in light._modules


@pytest.mark.parametrize("text", ["plain", "tab\tand\nnewline", "\x1b[31mred", "bidi \u202e text", "\u00ad", 42, None])
def test_the_printable_of_mode_and_mcp_is_the_launchers(text):
    launcher = load("agent_sandbox_for_round5_printable", "agent_sandbox.py")
    assert load("mode_cmd_for_round5", "mode_cmd.py").printable(text) == launcher.printable(str(text))
    assert load("mcp_for_round5", "mcp.py").shown_text(text) == launcher.printable(text)


def test_mcp_list_as_a_table_loads_no_launcher(home):
    seen, said, out = trace(["mcp", "list"], home)
    assert seen["loaded"] == [] and seen["code"] in (0, None), said
    assert out.startswith("NAME")


PODMAN_STUB = r"""#!/bin/sh
# podman as gc meets it: one volume of ARTEX's data whose session is gone (and its size), nothing else.
case "$*" in
  *"volume ls"*) printf '%s\n' "$STUB_VOLUMES" ;;
  *"volume inspect"*) printf '[{"Name": "sandbox-ai-svc-gone1_artex-0", "Mountpoint": "%s"}]\n' "$STUB_POINT" ;;
  *) echo '[]' ;;
esac
"""


def with_podman(home, tmp):
    """HOME's environment with a stub podman first on PATH (CI 13: where podman is installed, gc --dry-run went on to
    ARTEX's kept data - the test must not depend on the machine): one ARTEX volume of a session that is gone."""
    services = load("services_for_round5_podman", "services.py")
    sessions = Path(home["XDG_STATE_HOME"]) / "sandbox-ai" / "sessions"
    sessions.mkdir(parents=True, exist_ok=True)
    stub = tmp / "stubbin"
    stub.mkdir()
    (stub / "podman").write_text(PODMAN_STUB)
    (stub / "podman").chmod(0o755)
    point = tmp / "volume"
    point.mkdir()
    (point / "data").write_text("x" * 100)
    labels = {services.VOLUME_LABEL: "gone1", services.STATE_LABEL: services.state_id(sessions)}
    return {**home, "PATH": f"{stub}{os.pathsep}{home.get('PATH', '')}", "STUB_POINT": str(point),
            "STUB_VOLUMES": json.dumps([{"Name": "sandbox-ai-svc-gone1_artex-0", "Labels": labels}])}


def test_a_listing_of_runs_that_record_their_mode_loads_no_launcher(home, tmp_path):
    """The app's poll: a running sandbox records its security mode in run.json, and the listing asks modes.py for the
    mode names (starts.mode_started_of) - it asked the launcher for them (212 ms against 111 ms). With podman there
    (a stub), gc also looks at the kept data volumes - without the launcher too (CI 13)."""
    home = with_podman(home, tmp_path)
    folder = Path(home["XDG_RUNTIME_DIR"]) / "sandbox-ai" / "runs" / "r1"
    folder.mkdir(parents=True)
    (folder / "run.json").write_text(json.dumps({"run": "r1", "pid": os.getpid(), "agent": "claude", "kind": "agent",
                                                 "mode": {"name": "medium", "started": "high"}}))
    for args in (["list", "--json"], ["ps"], ["list"], ["mcp", "list", "--json"], ["gc", "--dry-run"],
                 ["gc", "--dry-run", "--json"]):
        seen, said, out = trace(args, home)
        assert seen["loaded"] == [] and seen["code"] in (0, None), (args, said)
    seen, said, out = trace(["list", "--json"], home)
    assert json.loads(out)[0]["mode_started"] == "high"
    seen, said, out = trace(["gc", "--dry-run", "--json"], home)
    assert json.loads(out)["artex_data_kept"] == ["sandbox-ai-svc-gone1_artex-0"], said  # (the stub was asked)


def test_the_mode_names_of_starts_are_the_launchers():
    launcher = load("agent_sandbox_for_round5_names", "agent_sandbox.py")
    starts = load("starts_for_round5_names", "starts.py")
    assert starts.modes_module().NAMES == launcher.MODES.NAMES
    for name in launcher.MODES.NAMES:
        assert starts.mode_started_of({"mode": {"name": "low", "started": name}}) == name
    assert starts.mode_started_of({"mode": {"started": "nonsense"}}) is None
    starts.module("agent_sandbox")
    assert starts.modes_module() is starts.module("agent_sandbox").MODES  # (one modes.py once the launcher is there)


def test_the_keys_of_defaults_are_one_set_for_the_launcher_and_the_commands():
    launcher = load("agent_sandbox_for_round5_keys", "agent_sandbox.py")
    configio = load("configio_for_round5_keys", "configio.py")
    assert launcher.DEFAULTS_KEYS is launcher.CONFIGIO.DEFAULTS_KEYS
    assert launcher.DEFAULTS_KEYS == configio.DEFAULTS_KEYS and "version" in configio.DEFAULTS_KEYS
    assert load("defaults_cmd_for_round5", "defaults_cmd.py").keys() == sorted(launcher.DEFAULTS_KEYS - {"version"})


def test_completing_the_keys_of_defaults_loads_no_launcher(home):
    seen, said, out = trace(["__complete", "--", "defaults", "set", ""], home)
    assert seen["loaded"] == [] and seen["code"] in (0, None), said
    assert "mode" in out.split() and "keep_days" in out.split()


def test_the_vpn_module_asks_for_the_launcher_only_when_it_needs_it():
    vpn = load("vpn_for_round5", "vpn.py")
    asked = []
    vpn._launcher_source = lambda: asked.append(1) or "the launcher"
    assert vpn._launcher is None and asked == []
    assert vpn.launcher() == "the launcher" and vpn.launcher() == "the launcher" and asked == [1]


def test_the_name_lookup_why_asks_is_the_one_the_launcher_loads():
    launcher = load("agent_sandbox_for_round5_lookup", "agent_sandbox.py")
    starts = load("starts_for_round5_lookup", "starts.py")
    assert starts.module("name_lookup").__file__ == launcher.load_name_lookup_module().__file__
