"""Contracts of the 0.2.91 RAM round of the start: the run's helper modules handed to the modules that would load one
of their own (run_module, run_net_module)."""
from pathlib import Path
import types

from test_agent_sandbox_contracts import s, scenario  # noqa: F401


def test_run_module(scenario, monkeypatch):
    if scenario == "happy":  # run as the program: the instance once_per_run keeps for the run
        monkeypatch.setattr(s, "RUN_MODULES", {})
        starts = s.load_starts_module()
        assert s.run_module("starts") is starts and s.run_module("starts") is s.load_starts_module()
    elif scenario == "sad":  # called by a test or another program: nothing is kept, nothing handed over
        assert s.RUN_MODULES is None
        s.load_starts_module()
        assert s.run_module("starts") is None
    else:  # not loaded yet (or of another folder of modules): None, and nothing is loaded for the question
        monkeypatch.setattr(s, "RUN_MODULES", {})
        assert s.run_module("canary") is None and s.RUN_MODULES == {}
        s.RUN_MODULES[("canary", "/elsewhere")] = object()
        assert s.run_module("canary") is None


def test_run_net_module(scenario, monkeypatch):
    if scenario == "happy":  # the net.py the run's starts.py loaded, with this launcher
        monkeypatch.setattr(s, "RUN_MODULES", {})
        net = s.load_starts_module().module("net")
        assert s.run_net_module() is net
    elif scenario == "sad":  # starts.py has no net.py yet: none is loaded for it
        monkeypatch.setattr(s, "RUN_MODULES", {})
        starts = s.load_starts_module()
        assert s.run_net_module() is None and "net" not in starts._modules
    else:  # no starts.py at all, or not run as the program
        monkeypatch.setattr(s, "RUN_MODULES", {})
        assert s.run_net_module() is None
        s.RUN_MODULES[("starts", str(s.HERE))] = types.SimpleNamespace()  # (a module without its table)
        assert s.run_net_module() is None
        monkeypatch.setattr(s, "RUN_MODULES", None)
        assert s.run_net_module() is None


def test_the_run_hands_its_modules_over(monkeypatch):
    """sessions.py gets the run's starts.py and services.py; keep, checkpoints and spend the run's net.py; the
    safeguards the run's activity.py, which gets the run's canary.py - each only while run as the program."""
    monkeypatch.setattr(s, "RUN_MODULES", {})
    for name in ("_checkpoints_module", "_spend_module", "_safeguards_module"):
        monkeypatch.setattr(s, name, None)
    starts = s.load_starts_module()
    net = starts.module("net")
    sessions = s.load_sessions_module()
    assert sessions.starts() is starts and sessions.services_module() is s.load_services_module()
    keep = s.load_keep_module()
    assert keep._modules["starts"] is starts and keep._modules["net"] is net
    assert s.load_checkpoints_module()._modules["net"] is net and s.load_spend_module()._modules["net"] is net
    canary = s.load_canary_module()
    activity = s.load_activity_module()
    assert activity._modules["canary"] is canary
    assert s.load_safeguards_module()._modules["activity"] is activity


def test_outside_a_run_each_keeps_its_own(monkeypatch):
    assert s.RUN_MODULES is None
    sessions = s.load_sessions_module()
    assert getattr(sessions, "_starts_source", None) is None and getattr(sessions, "_services_source", None) is None
    keep = s.load_keep_module()
    assert "starts" not in keep._modules
    assert Path(keep._modules["net"].__file__).name == "net.py"  # (its own, as before)
