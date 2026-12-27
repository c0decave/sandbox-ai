"""What an export asks the running sandbox - its run's answered approvals, what it released for the run - is asked
BEFORE the session is paused for the snapshot. Live, 2026-12-25 (a Linux host): a frozen sandbox answers nothing, each
question waited for its timeout (two of 45 s), so every copy or move of a running session took 1.5 minutes longer,
its run's approvals never went along ("could not be read"), and a transfer that was cancelled held the session
frozen for that long."""
from test_session_state import export, isolated, m, make_session, put, st  # noqa: F401


def test_the_running_sandbox_is_asked_before_it_is_frozen(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    put(home, ".claude/x.jsonl", "x")
    order, state = [], ["running"]
    monkeypatch.setattr(m, "status", lambda key, data: state[0])
    monkeypatch.setattr(m, "pause", lambda key: (order.append("pause"), state.__setitem__(0, "paused")))
    monkeypatch.setattr(m, "resume", lambda key: (order.append("thaw"), state.__setitem__(0, "running")))
    approvals = {"always": {"hosts": [], "tcp": []}, "run": {"hosts": ["example.org"], "tcp": []}, "not_carried": []}
    monkeypatch.setattr(st, "collect_approvals", lambda found: order.append(f"approvals while {state[0]}") or approvals)
    monkeypatch.setattr(st, "collect_released", lambda key, found: order.append(f"released while {state[0]}") or [])
    result, _ = export(st, tmp_path)
    assert order == ["approvals while running", "released while running", "pause", "thaw"], order
    assert result["parts"]["approvals"]["run"]["hosts"] == ["example.org"], "what it said goes into the archive"


def test_a_stopped_session_is_asked_nothing_twice(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    order = []
    real = st.collect_approvals
    monkeypatch.setattr(st, "collect_approvals", lambda found: order.append("approvals") or real(found))
    export(st, tmp_path)
    assert order == ["approvals"]


def test_an_export_removes_what_a_dead_export_left_and_gives_its_pause_back(tmp_path, st, monkeypatch):
    """Live: the staging folder of a host's export that died stayed until the next import or copy on that host - an
    export (what a relayed copy runs there) removed nothing."""
    import json
    make_session(tmp_path)
    thawed = []
    monkeypatch.setattr(st, "thaw", lambda s, key: thawed.append(key))
    stale = m.root() / ".transfer-dead"
    stale.mkdir(parents=True)
    (stale / "owner.json").write_text(json.dumps({"pid": 2 ** 22 + 12345, "start": "1", "at": 1.0, "thaw": "work"}))
    assert m.cli(["export", "work", str(tmp_path / "out.tar.gz")]) == 0
    assert not stale.exists() and thawed == ["work"]
