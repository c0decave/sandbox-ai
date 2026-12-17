"""Performance round 2 of 0.2.67 (the start cost of the command line): `outdated` and the security mode of a command that
is no start load no launcher (agent_sandbox.py, runtime.py ... ~50 ms) when there is no administrator's policy to judge;
the bounded config read and the places of the defaults and the policy are one implementation (configio.py) that the
launcher re-exports; approvals loads net.py once; the host modules outdated loads compile their patterns at first use.
Structural, no clock."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from launcher_source import launcher_source  # noqa: E402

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
sys.stderr.write("\nTRACE " + json.dumps({"loaded": loaded, "code": code}))
"""


def load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_for_test_performance_round2_start", SANDBOX / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def home(tmp_path):
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SANDBOX_AI", "XDG_"))}
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        (tmp_path / sub).mkdir()
        env[name] = str(tmp_path / sub)
    env["HOME"] = str(tmp_path)
    return env


needs_no_policy = pytest.mark.skipif(os.path.lexists("/etc/sandbox-ai/policy.json"), reason="this machine has a policy file")


@needs_no_policy
def test_outdated_without_a_policy_loads_no_launcher(home):
    done = subprocess.run([sys.executable, "-I", "-c", TRACER, str(SANDBOX), "outdated", "--json"], env=home,
                          capture_output=True, text=True, timeout=120)
    head, _, tail = done.stderr.rpartition("\nTRACE ")
    seen = json.loads(tail)
    assert seen["code"] in (0, None), done.stderr[-500:]
    assert "agent_sandbox.py" not in seen["loaded"] and "runtime.py" not in seen["loaded"]


# -- configio: one implementation, the launcher's names are its objects ------------------------------------------------------

def test_the_launcher_defines_none_of_configios_functions_itself():
    source = launcher_source()
    for name in ("def read_config_bytes", "def defaults_file", "CONFIG_LIMIT = 1 << 20", "POLICY_FILE = Path("):
        assert name not in source, name
    for name in ("read_config_bytes = CONFIGIO.read_config_bytes", "defaults_file = CONFIGIO.defaults_file",
                 "CONFIG_LIMIT = CONFIGIO.CONFIG_LIMIT", "POLICY_FILE = CONFIGIO.POLICY_FILE"):
        assert source.count(name) == 1, name


def test_the_launchers_names_are_configios_objects():
    launcher = load("agent_sandbox")
    cfg = launcher.CONFIGIO
    assert launcher.read_config_bytes is cfg.read_config_bytes and launcher.defaults_file is cfg.defaults_file
    assert launcher.POLICY_FILE is cfg.POLICY_FILE and launcher.CONFIG_LIMIT == cfg.CONFIG_LIMIT == 1 << 20


def test_read_config_bytes_reads_regular_files_and_refuses_links_big_files_and_non_files(tmp_path):
    cfg = load("configio")
    file = tmp_path / "a.json"
    file.write_bytes(b'{"mode": "high"}')
    assert cfg.read_config_bytes(file) == b'{"mode": "high"}'
    (tmp_path / "link").symlink_to(file)
    with pytest.raises(ValueError, match="symlink"):
        cfg.read_config_bytes(tmp_path / "link")
    with pytest.raises(ValueError, match="larger than 4 bytes"):
        cfg.read_config_bytes(file, 4)
    with pytest.raises(ValueError, match="not a regular file"):
        cfg.read_config_bytes(tmp_path)
    with pytest.raises(FileNotFoundError):
        cfg.read_config_bytes(tmp_path / "none")


def test_defaults_file_follows_xdg_config_home(tmp_path, monkeypatch):
    cfg = load("configio")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert cfg.defaults_file() == tmp_path / "sandbox-ai" / "defaults.json"
    monkeypatch.delenv("XDG_CONFIG_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert cfg.defaults_file() == tmp_path / ".config" / "sandbox-ai" / "defaults.json"


def test_no_policy_file_is_true_only_for_a_missing_file(tmp_path):
    cfg = load("configio")
    assert cfg.no_policy_file(tmp_path / "none.json") is True
    (tmp_path / "p.json").write_text("{}")
    assert cfg.no_policy_file(tmp_path / "p.json") is False
    assert cfg.no_policy_file(tmp_path / "p.json" / "below") is False  # ENOTDIR: load_policy judges it
    (tmp_path / "broken").symlink_to(tmp_path / "gone")
    assert cfg.no_policy_file(tmp_path / "broken") is False  # a link is a file there: load_policy refuses it


def test_load_policy_answers_empty_exactly_when_no_policy_file_says_so(tmp_path):
    launcher = load("agent_sandbox")
    missing = tmp_path / "none.json"
    assert launcher.CONFIGIO.no_policy_file(missing) and launcher.load_policy(missing) == {}
    present = tmp_path / "p.json"
    present.write_text("{}")
    assert not launcher.CONFIGIO.no_policy_file(present)
    if os.geteuid() != 0:
        with pytest.raises(ValueError):
            launcher.load_policy(present)  # (not root's: refused)


# -- toolchains.default_mode -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("content, want", [
    (None, "medium"), ('{"mode": "high"}', "high"), ('{"mode": "paranoid"}', "paranoid"), ('{"mode": "bogus"}', "medium"),
    ("not json", "medium"), ("[1]", "medium")])
def test_default_mode_without_a_policy_is_the_defaults_mode_and_loads_no_launcher(tmp_path, monkeypatch, content, want):
    t = load("toolchains")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    if content is not None:
        (tmp_path / "sandbox-ai").mkdir()
        (tmp_path / "sandbox-ai" / "defaults.json").write_text(content)
    t.module("configio").POLICY_FILE = tmp_path / "no-policy.json"
    assert t.default_mode() == want
    assert "agent_sandbox" not in t._modules


def test_default_mode_light_and_launcher_paths_agree(tmp_path, monkeypatch):
    t = load("toolchains")
    launcher = load("agent_sandbox")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    (tmp_path / "sandbox-ai").mkdir()
    t.module("configio").POLICY_FILE = tmp_path / "no-policy.json"
    monkeypatch.setattr(launcher, "load_policy", lambda path=None: {})
    for text in ('{"mode": "high"}', '{"mode": "x"}', "oops"):
        (tmp_path / "sandbox-ai" / "defaults.json").write_text(text)
        assert t.default_mode() == t.default_mode(launcher)


def test_default_mode_with_a_policy_file_asks_the_launcher_and_keeps_the_floor(tmp_path, monkeypatch):
    t = load("toolchains")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    policy = tmp_path / "policy.json"
    policy.write_text("{}")
    t.module("configio").POLICY_FILE = policy
    seen = []

    class Launcher:
        MODES = t.module("modes")
        defaults_file = staticmethod(t.module("configio").defaults_file)
        read_config_bytes = staticmethod(t.module("configio").read_config_bytes)

        @staticmethod
        def load_policy():
            seen.append(1)
            return {"min_mode": "high"}

    t._modules["agent_sandbox"] = Launcher
    assert t.default_mode() == "high" and seen == [1]


# -- approvals: net.py once -------------------------------------------------------------------------------------------------

def test_approvals_loads_net_once():
    ap = load("approvals")
    assert ap.net() is ap.net()
    assert ap.net().__name__ == "sandbox_net_for_approvals"


# -- the host modules outdated loads compile at first use -----------------------------------------------------------------

@pytest.mark.parametrize("name", ["toolchains", "updates", "schedule"])
def test_the_modules_outdated_loads_hold_lazy_patterns(name):
    module = load(name)
    lazy = sys.modules["sandbox_ai_lazyre"].LazyRegex
    patterns = [v for v in vars(module).values() if isinstance(v, lazy)]
    assert patterns and all("_real" not in p.__dict__ for p in patterns)
    assert not [v for v in vars(module).values() if isinstance(v, __import__("re").Pattern)]


def test_rare_stdlib_imports_stay_out_of_the_start():
    code = ("import importlib.util, sys\n"
            + "".join(f"s = importlib.util.spec_from_file_location('m{i}', {str(SANDBOX / (n + '.py'))!r}); "
                      "m = importlib.util.module_from_spec(s); s.loader.exec_module(m)\n"
                      for i, n in enumerate(("toolchains", "updates", "schedule")))
            + "print(sorted(set(('ctypes', 'platform', 'plistlib')) & set(sys.modules)))\n")
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == "[]", done.stdout + done.stderr[-400:]
