"""--decide pushes@HOST=ask|allow|deny at a start (the feature matrix's fixture `m`: a whole start through main()): the
option, your defaults' "decide", the project file, a preset, what the proxy is given (proxy.json "decide"), the plan
the Board shows, the notes, and what is refused."""
import json
import os
from pathlib import Path

import pytest

import test_feature_matrix as fm
from test_feature_matrix import m  # noqa: F401  (fixture)

s = fm.s
rt = s.RUNTIME


def defaults_file(content):
    path = Path(os.environ["HOME"]) / ".config/sandbox-ai/defaults.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, **content}))
    path.chmod(0o600)
    return path


def test_the_option_takes_a_host_in_lower_case_and_refuses_what_is_none(capsys):
    assert s.decide_option("pushes@github.com=allow") == "pushes@github.com=allow"
    assert s.decide_option(" Pushes@GitHub.com = DENY ") == "pushes@github.com=deny"
    for bad in ("pushes@=allow", "pushes@https://github.com=allow", "pushes@github.com:443=allow",
                "pushes@github.com/org=allow", "pushes@*.github.com=allow", "pushes@github.com.=allow",
                "young-packages@github.com=allow", "new-packages@github.com=ask", "pushes@git hub.com=allow",
                "pushes@github.com=maybe", "pushes@github.com", "everything@github.com=allow"):
        with pytest.raises(s.argparse.ArgumentTypeError) as caught:
            s.decide_option(bad)
        assert "--decide takes CATEGORY=VALUE" in str(caught.value), bad
    with pytest.raises(s.argparse.ArgumentTypeError) as caught:
        s.decide_option("pushes@https://github.com=allow")
    assert "pushes@HOST" in str(caught.value) and "DNS name" in str(caught.value)


def test_a_host_decision_reaches_the_proxy_the_plan_and_the_run_record(m):
    run = m.run("--decide", "pushes@github.com=allow", "-dk", "pushes@gitlab.com=deny", "--decide", "pushes=ask")
    assert run.proxy["decide"] == {"pushes@github.com": "allow", "pushes@gitlab.com": "deny"}
    assert run.run_record["decide"] == {"pushes@github.com": "allow", "pushes@gitlab.com": "deny"}
    plan = m.plan("--decide", "pushes@github.com=allow", "--decide", "pushes=deny")["decide"]
    assert plan["settings"] == {"pushes@github.com": "allow", "pushes": "deny"} and plan["effective"] == plan["settings"]
    assert plan["origins"] == {"pushes@github.com": "--decide", "pushes": "--decide"}
    assert any("pushes@github.com=allow" in note and "api.github.com" in note for note in plan["notes"])
    # the proxy takes what the launcher wrote as it is
    assert rt.decide_settings(run.proxy["decide"]) == run.proxy["decide"]


def test_the_host_decision_is_independent_of_the_plain_one_and_the_later_of_one_key_wins(m):
    assert m.run("--decide", "pushes=deny", "--decide", "pushes@github.com=allow").proxy["decide"] == {
        "pushes": "deny", "pushes@github.com": "allow"}
    assert m.run("--decide", "pushes@github.com=allow", "--decide", "pushes@github.com=deny").proxy["decide"] == {
        "pushes@github.com": "deny"}
    # ask for a host is a decision when the plain one is not ask: it takes the host out of it
    assert m.run("--decide", "pushes=allow", "--decide", "pushes@github.com=ask").proxy["decide"] == {
        "pushes": "allow", "pushes@github.com": "ask"}
    assert "decide" not in m.run("--decide", "pushes@github.com=ask").proxy


def test_your_defaults_hold_a_host_decision_as_the_base(m):
    defaults_file({"decide": {"pushes@github.com": "allow", "pushes": "deny"}})
    assert m.run().proxy["decide"] == {"pushes@github.com": "allow", "pushes": "deny"}
    plan = m.plan("--decide", "pushes@github.com=ask")["decide"]
    assert plan["settings"] == {"pushes@github.com": "ask", "pushes": "deny"}
    assert plan["origins"] == {"pushes@github.com": "--decide", "pushes": "your defaults (decide)"}
    for bad in ({"decide": {"pushes@GitHub.com": "allow"}}, {"decide": {"pushes@https://github.com": "allow"}},
                {"decide": {"young-packages@github.com": "allow"}}):
        defaults_file(bad)
        m.refused(match="decide takes")


def test_the_project_file_and_a_preset_can_carry_it(m):
    m.project_file({"options": ["--decide", "pushes@github.com=allow"]})
    assert m.run().proxy["decide"] == {"pushes@github.com": "allow"}
    assert m.run("--decide", "pushes@github.com=deny").proxy["decide"] == {"pushes@github.com": "deny"}
    marks = s.MODES.project_marks(s.launcher_namespace(), {"options": ["--decide", "pushes@github.com=allow"]})
    assert [(mark["why"], mark.get("option"), mark.get("value")) for mark in marks] == [
        ("option", "--decide", "pushes@github.com=allow")]
    assert s.MODES.project_marks(s.launcher_namespace(), {"options": ["--decide=pushes@github.com=deny"]}) == []


def test_a_preset_a_kept_start_and_the_end_of_the_run_know_the_host_decision(m, tmp_path):
    folder = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "presets"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "github-pushes.json").write_text(json.dumps({
        "format": "sandbox-ai preset", "version": 1, "id": "github-pushes", "title": "GitHub pushes",
        "description": "d", "options": ["--decide", "pushes@github.com=allow"]}))
    assert m.run("--preset", "github-pushes").proxy["decide"] == {"pushes@github.com": "allow"}
    assert m.run("--preset", "github-pushes", "--decide", "pushes@github.com=ask").proxy.get("decide") is None
    # a kept start and a resumed session keep the option as it was given
    tokens = s.canonical_options(["-dk", "pushes@GitHub.com=allow", "--decide=pushes@gitlab.com=deny"])
    assert s.parse_args(["claude", *tokens]).decide == ["pushes@github.com=allow", "pushes@gitlab.com=deny"]
    # the end of the run lists what passed or was refused without a question, with the setting named
    log = tmp_path / "connections.jsonl"
    records = [{"event": "http", "url": "https://github.com/o/r.git/git-receive-pack",
                "push": {"ok": True, "refs": ["refs/heads/main"],
                         "approval": rt.decide_answer([("pushes@github.com", "allow")])}},
               {"event": "http", "url": "https://gitlab.com/o/r.git/git-receive-pack",
                "push": {"ok": False, "refs": ["refs/heads/dev"],
                         "approval": rt.decide_answer([("pushes@gitlab.com", "deny")])}},
               {"event": "http", "url": "https://x.test/", "approval": {"decision": "allow", "decide": "pushes@Bad",
                                                                         "scope": "run"}}]
    log.write_text("\n".join(json.dumps(record) for record in records) + "\n")
    lines = s.connection_summary(log)
    assert "proxy: 1 pushes@github.com passed without a question (--decide pushes@github.com=allow): refs/heads/main" \
        in lines
    assert "proxy: 1 pushes@gitlab.com refused without a question (--decide pushes@gitlab.com=deny): refs/heads/dev" \
        in lines
    assert not [line for line in lines if "Bad" in line]


def test_the_notes_say_what_a_host_decision_does_and_does_not(m):
    notes = m.plan("--decide", "pushes@github.com=allow")["decide"]["notes"]
    assert any("only removes the question" in note and "pushes@github.com" in note for note in notes)
    off = m.plan("--decide", "pushes@github.com=allow", "--privacy-check", "off")["decide"]["notes"]
    assert any("nothing to decide" in note and "pushes@github.com" in note for note in off)
    # a deny or an ask is no weakening: no allow note
    assert not any("only removes" in note for note in m.plan("--decide", "pushes@github.com=deny")["decide"]["notes"])


def test_the_policy_that_approves_once_holds_back_a_host_allow(m, monkeypatch):
    a = s.launcher_namespace()
    a.decide_settings, a.decide_origins = {"pushes@github.com": "allow", "pushes@gitlab.com": "deny"}, {}
    a.policy_approval_scope = "once"
    a.privacy_check = "on"
    monkeypatch.setattr(s, "proxy_enabled", lambda _a: True)
    notes = s.decide_notes(a)
    assert a.decide_effective == {"pushes@github.com": "ask", "pushes@gitlab.com": "deny"}
    assert any("pushes@github.com" in text and "not applied" in text for level, text in notes)
    assert s.decide_config(a) == {"pushes@gitlab.com": "deny"}
