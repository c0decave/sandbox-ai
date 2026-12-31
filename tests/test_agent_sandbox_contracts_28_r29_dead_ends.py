"""Happy/sad/edge contracts of the launcher's functions of dead-end round R29 (limits that would not hold for want of a
systemd user session: its linger offered at the start, in the plan of the app and the web)."""
from types import SimpleNamespace

import pytest  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    ROOT, isolated_host, s, scenario,
)

SYSTEMD_BOOTED = s.systemd_booted  # (the fixture below stands in for it)


@pytest.fixture(autouse=True)
def no_user_session(monkeypatch):
    monkeypatch.setattr(s, "user_manager_running", lambda: False)
    monkeypatch.setattr(s, "systemd_booted", lambda: True)
    monkeypatch.setattr(s.shutil, "which", lambda name, *a, **k: f"/usr/bin/{name}")


def test_limits_session_fix(scenario, monkeypatch):
    if scenario == "happy":
        item = s.limits_session_fix(s.parse_args(["claude", "--memory", "4g"]))
        assert item["id"] == "host:linger-limits" and item["commands"] == [["loginctl", "enable-linger"]]
        assert item["needed"] is False and "--memory" in item["missing"] and item["verdict"] == "offered"
    elif scenario == "sad":
        monkeypatch.setattr(s, "user_manager_running", lambda: True)  # a user session: the limits hold
        assert s.limits_session_fix(s.parse_args(["claude", "--memory", "4g"])) is None
    else:  # another machine's Podman, or no loginctl here (no systemd): nothing this machine could do
        assert s.limits_session_fix(s.parse_args(["claude", "--memory", "4g", "--podman-url",
                                                  "unix:///x.sock"])) is None
        monkeypatch.setattr(s.shutil, "which", lambda name, *a, **k: None)
        assert s.limits_session_fix(s.parse_args(["claude", "--cpus", "2"])) is None
        monkeypatch.setattr(s.shutil, "which", lambda name, *a, **k: f"/usr/bin/{name}")
        monkeypatch.setattr(s, "systemd_booted", lambda: False)  # a container: loginctl there, systemd not
        assert s.limits_session_fix(s.parse_args(["claude", "--memory", "4g"])) is None


def test_systemd_booted(scenario, monkeypatch, tmp_path):
    real = s.Path
    if scenario == "happy":
        (tmp_path / "run/systemd/system").mkdir(parents=True)
    elif scenario == "edge":  # a file of that name is no running systemd
        (tmp_path / "run/systemd").mkdir(parents=True)
        (tmp_path / "run/systemd/system").write_text("")
    monkeypatch.setattr(s, "Path", lambda value, *rest: real(tmp_path / str(value).lstrip("/"), *rest))
    assert SYSTEMD_BOOTED() is (scenario == "happy")


def test_offer_limits_session(scenario, monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    ran, asked = [], []
    a = s.parse_args(["claude", "--memory", "4g"])
    up = []
    monkeypatch.setattr(s, "user_manager_running", lambda: bool(up))

    def run(command, terminal=False):
        ran.append(command)
        up.append(1)
        return 0, []
    read = lambda question: asked.append(question) or "y"  # noqa: E731
    if scenario == "happy":
        assert s.offer_limits_session(a, terminal=True, read=read, run=run, wait=0) is True
        assert ran == [["loginctl", "enable-linger"]] and "enable-linger" in asked[0]
        assert s.enforced_limits(a)[1] == [], "the limits hold now: no note any more"
        up.clear()
        assert s.offer_limits_session(a, terminal=True, read=read, run=run, wait=0) is False and len(asked) == 1, \
            "asked once: the next starts say the note only"
    elif scenario == "sad":  # declined, or nobody to ask: the start goes on, its note says it
        assert s.offer_limits_session(a, terminal=False, read=read, run=run, wait=0) is False
        assert s.offer_limits_session(a, terminal=True, read=lambda q: "n", run=run, wait=0) is False
        assert ran == [] and asked == []
    else:  # a dry run, a probe or the supervisor's own start asks nothing; linger without a session bus: said once
        a.dry_run = True
        assert s.offer_limits_session(a, terminal=True, read=read, run=run, wait=0) is False and ran == []
        a.dry_run, a.fix_only = False, ["host:linger-limits"]
        assert s.offer_limits_session(a, terminal=False, read=read, run=lambda command, terminal=False: (0, []),
                                      wait=0) is False
        assert "still no systemd user session" in capsys.readouterr().err
