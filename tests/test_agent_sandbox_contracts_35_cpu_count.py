"""Happy/sad/edge contracts of the launcher functions of the CPU limit as a CPU count for the agent's tools (user
2026-12-31): the module, the limit a start enforces, the variables it gives the agent, the session's files."""
import json

from test_agent_sandbox_contracts import s, scenario  # noqa: F401


def test_load_cpu_count_module(scenario):
    module = s.load_cpu_count_module()
    if scenario == "happy":
        assert module.count("1.5") == 2 and "OMP_NUM_THREADS" in module.VARIABLES
    elif scenario == "sad":
        assert module.count("none") is None and module.environment(None) == {}
    else:
        assert module is s.load_cpu_count_module()  # loaded once


def enforced(monkeypatch, limits):
    monkeypatch.setattr(s, "enforced_limits", lambda a: (dict(limits), []))


def test_cpu_limit(scenario, monkeypatch):
    a = s.parse_args(["claude", "--cpus", "1.5"])
    if scenario == "happy":
        enforced(monkeypatch, {"cpus": "1.5", "memory": "8g"})
        assert s.cpu_limit(a) == "1.5"
    elif scenario == "sad":  # not enforced here (no systemd user session): none
        enforced(monkeypatch, {"memory": "8g"})
        assert s.cpu_limit(a) is None
    else:  # an option the limits refuse: none, never an error here (the start's check says it)
        def refused(a):
            raise ValueError("--cpus expects a number")
        monkeypatch.setattr(s, "enforced_limits", refused)
        assert s.cpu_limit(a) is None


def test_cpu_environment(scenario, monkeypatch):
    a = s.parse_args(["claude", "--cpus", "1.5"])
    enforced(monkeypatch, {"cpus": "1.5"})
    if scenario == "happy":
        env = s.cpu_environment(a, {})
        assert env["OMP_NUM_THREADS"] == "2" and env["MAKEFLAGS"] == "-j2" and env["SANDBOX_AI_CPUS"] == "1.5"
        assert env["JAVA_TOOL_OPTIONS"] == "-XX:ActiveProcessorCount=2"
    elif scenario == "sad":  # a probe, and a start without a limit: nothing
        assert s.cpu_environment(s.parse_args(["claude", "--probe"]), {}) == {}
        enforced(monkeypatch, {})
        assert s.cpu_environment(a, {}) == {}
    else:  # yours wins: MAKEFLAGS stays, JAVA_TOOL_OPTIONS gets ours appended
        env = s.cpu_environment(a, {"MAKEFLAGS": "-k", "JAVA_TOOL_OPTIONS": "-Xmx1g"})
        assert "MAKEFLAGS" not in env and env["JAVA_TOOL_OPTIONS"] == "-Xmx1g -XX:ActiveProcessorCount=2"


def test_prepare_cpu_count(scenario, monkeypatch, tmp_path):
    enforced(monkeypatch, {"cpus": "3"})
    if scenario == "happy":
        a = s.parse_args(["claude", "--cpus", "3", "--env", "MAKEFLAGS"])
        s.prepare_cpu_count(a, tmp_path)
        assert json.loads((tmp_path / "cpus-own.json").read_text()) == {"own": ["MAKEFLAGS"]}
        assert "'3'" in (tmp_path / "cpus.sh").read_text() and "MAKEFLAGS" not in (tmp_path / "cpus.sh").read_text()
    elif scenario == "sad":  # a probe: nothing written
        s.prepare_cpu_count(s.parse_args(["claude", "--probe"]), tmp_path)
        assert list(tmp_path.iterdir()) == []
    else:  # a session directory that cannot be written: the start goes on (its environment holds the count)
        s.prepare_cpu_count(s.parse_args(["claude"]), tmp_path / "missing")
        assert not (tmp_path / "missing").exists()
