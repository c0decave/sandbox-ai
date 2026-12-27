"""Dead-end round 9, slice 5a: `sandbox-ai bridge` - where it named a command to type, it asks once on a terminal and
does it (a bridge the two have already: ended and this one added; a kill switch that holds: lifted, then resumed; a
side that only a restart lets take a bridge: restarted, then added). The sessions are the ones of test_bridge.py."""
import json

import pytest

from test_bridge import b, call, world  # noqa: F401 - the fixture, used by name below


def fixes():
    """fixes.py as the bridge loads it (the world gives the bridge modules of its own)."""
    return b.module("fixes")


def test_a_second_bridge_of_the_two_asks_to_end_the_first_and_adds_it(world, monkeypatch):
    world.make("alpha"), world.make("beta")
    first = world.add("alpha", "beta", "message")
    asked = []
    monkeypatch.setattr(fixes(), "choice_asked", lambda question, **_: asked.append(question) or False)
    with pytest.raises(ValueError, match="bridged already"):
        world.add("alpha", "beta", "message,files:ro:src")
    assert asked and "end that bridge and add this one" in asked[0], asked
    assert b.load(first["id"])["state"] == "active", "a No keeps the bridge they have"
    monkeypatch.setattr(fixes(), "choice_asked", lambda question, **_: True)
    second = world.add("alpha", "beta", "message,files:ro:src")
    assert second["state"] == "active" and second["id"] != first["id"]
    assert b.load(first["id"])["state"] == "revoked" and "replaced" in b.load(first["id"])["reason"]


def test_a_resume_whose_kill_switch_holds_lifts_it_when_asked(world, monkeypatch):
    alpha, beta = world.make("alpha"), world.make("beta")
    data = world.add("alpha", "beta", "message")
    cut = beta.run / "cut.json"
    cut.write_text(json.dumps({"mode": "all", "cuts": {"session-beta": "all"}}))
    import time
    deadline = time.monotonic() + 10
    while b.load(data["id"])["state"] != "suspended" and time.monotonic() < deadline:
        time.sleep(0.05)
    ran = []
    monkeypatch.setattr(fixes(), "choice_asked", lambda question, **_: "kill switch" in question)
    monkeypatch.setattr(fixes(), "run_one", lambda command, terminal=False: ran.append(command) or (
        cut.unlink(), (0, []))[1])
    b.resume(data["id"], out=world.said.append)
    assert ran == [["sandbox-ai", "net", "cut", "beta", "off"]], ran
    assert b.load(data["id"])["state"] == "active"


def test_a_side_too_old_for_a_bridge_offers_its_restart_and_adds_again(world, monkeypatch, capsys):
    alpha, beta = world.make("alpha"), world.make("beta")
    record = json.loads((beta.run / "run.json").read_text())
    (beta.run / "run.json").write_text(json.dumps({**record, "mcp_live": False}))
    restarted = []

    def restart_offered(error, words=None, **_):
        restarted.append(list(error.restart))
        (beta.run / "run.json").write_text(json.dumps(record))  # (the restart gives it a live MCP place)
        return 0
    monkeypatch.setattr(fixes(), "restart_offered", restart_offered)
    added = []
    real_add = b.add
    monkeypatch.setattr(b, "add", lambda *args, **options: added.append(args) or (
        real_add(*args, **{**options, "dry_run": True})))
    assert b.main(["add", "alpha", "beta", "--allow", "message"]) == 0
    assert restarted == [["resume", "beta", "--restart"]], restarted
    assert len(added) == 2, "the add once more after the restart"


def test_the_list_closes_what_a_gone_broker_left_when_asked(monkeypatch, capsys):
    row = {"id": "0badf00d", "state": "active", "a": "alpha", "b": "beta", "a_to_b": "message", "orphaned": True,
           "reason": "its broker is gone without closing it: sandbox-ai bridge revoke 0badf00d closes what it left"}
    monkeypatch.setattr(b, "listing", lambda include_all=False: [row])
    monkeypatch.setattr(b, "all_ids", lambda: [])
    revoked = []
    monkeypatch.setattr(b, "revoke", lambda ident, out=print, **_: revoked.append(ident))
    monkeypatch.setattr(fixes(), "step_asked", lambda what, command, **_: command[-2:] == ["revoke", "0badf00d"])
    assert b.main(["list"]) == 0
    assert revoked == ["0badf00d"]
