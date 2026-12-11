"""--decide CATEGORY=ask|allow|deny at a start (the feature matrix's fixture `m`: a whole start through main(), the
backend a recorder): the option and its short form, your defaults' "decide", the project file, a preset, what the proxy
is given (proxy.json "decide"), the plan the Board shows, and what the start says when something stricter holds."""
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


def test_a_start_without_a_decision_gives_the_proxy_none(m):
    run = m.run()
    assert "decide" not in run.proxy and m.plan()["decide"] is None
    assert "decide" not in m.run("--decide", "pushes=ask").proxy  # ask is what the guards do anyway


def test_the_run_record_names_what_the_start_decides(m):
    assert "decide" not in m.run().run_record
    assert m.run("--decide", "pushes=deny", "--decide", "young-packages=ask").run_record["decide"] == {"pushes": "deny"}
    assert "decide" not in m.run("--no-proxy", "--decide", "pushes=deny").run_record


def test_the_options_decisions_reach_the_proxy_and_the_plan(m):
    run = m.run("--decide", "young-packages=allow", "-dk", "pushes=deny", "--decide=new-packages=allow")
    assert run.proxy["decide"] == {"young-packages": "allow", "pushes": "deny", "new-packages": "allow"}
    plan = m.plan("--decide", "young-packages=allow", "--decide", "pushes=deny")["decide"]
    assert plan["settings"] == {"young-packages": "allow", "pushes": "deny"} and plan["effective"] == plan["settings"]
    assert plan["origins"] == {"young-packages": "--decide", "pushes": "--decide"} and plan["warnings"] == []
    # the proxy takes what the launcher wrote as it is
    assert rt.PackageGuard({**run.proxy["packages"], "decide": run.proxy["decide"]}, {}).decided == {
        "young-packages": "allow", "new-packages": "allow"}


def test_the_later_of_one_category_wins_and_your_defaults_are_the_base(m):
    defaults_file({"decide": {"young-packages": "deny", "pushes": "allow"}})
    assert m.run().proxy["decide"] == {"young-packages": "deny", "pushes": "allow"}
    plan = m.plan("--decide", "young-packages=allow", "--decide", "young-packages=ask")["decide"]
    assert plan["settings"] == {"young-packages": "ask", "pushes": "allow"}
    assert plan["origins"] == {"young-packages": "--decide", "pushes": "your defaults (decide)"}
    assert m.run("--decide", "pushes=ask").proxy["decide"] == {"young-packages": "deny"}


def test_a_decision_that_is_none_is_refused(m, capsys):
    for bad in ("young-packages", "young-packages=maybe", "everything=allow", "=allow", "pushes=ALLOW "):
        if bad == "pushes=ALLOW ":  # (spelled in capitals: taken as written, lower-cased)
            assert s.decide_option(bad) == "pushes=allow"
            continue
        with pytest.raises(SystemExit):
            s.parse_args(m.argv("--decide", bad))
        assert "--decide takes CATEGORY=VALUE" in capsys.readouterr().err
    for bad in ({"decide": {"pushes": "sure"}}, {"decide": ["pushes"]}, {"decide": {"all": "allow"}}):
        defaults_file(bad)
        m.refused(match="decide takes")


def test_the_project_file_and_a_preset_can_decide_too(m):
    m.project_file({"options": ["--decide", "young-packages=allow"]})
    assert m.run().proxy["decide"] == {"young-packages": "allow"}
    # the command line comes after the project file: its category wins
    assert m.run("--decide", "young-packages=deny").proxy["decide"] == {"young-packages": "deny"}
    # a project file that allows is a weakening the trust question marks; one that denies is not
    marks = s.MODES.project_marks(s.launcher_namespace(), {"options": ["--decide", "young-packages=allow"]})
    assert [(mark["why"], mark.get("option"), mark.get("value")) for mark in marks] == [
        ("option", "--decide", "young-packages=allow")]
    assert s.MODES.project_marks(s.launcher_namespace(), {"options": ["--decide=pushes=deny", "-dk", "pushes=ask"]}) == []


@pytest.mark.parametrize("value", ["exfil=allow-oob", "proxy-requests=ask", "proxy-requests=allow-inner", "relays=ask",
                                   "embedded-urls=report", "test-actions=all", "test-actions=ssrf,proxy-requests",
                                   "sqli@app.example.org=allow+except=destructive-sql", "xss=report", "destructive-http=ask",
                                   "command-injection=block+allow=reverse-shell"])
def test_a_project_file_that_loosens_a_url_guard_kind_is_marked_as_a_weakening_too(value):
    # (review 2026-12-11: only a value ending in "=allow" was marked, so the trust question showed
    # `--decide test-actions=all` or `exfil=allow-oob` as an option like any other)
    marks = s.MODES.project_marks(s.launcher_namespace(), {"options": ["--decide", value]})
    assert [(mark["why"], mark.get("option"), mark.get("value")) for mark in marks] == [("option", "--decide", value)]


@pytest.mark.parametrize("value", ["exfil=deny", "proxy-requests=deny", "relays=deny", "sqli=block",
                                   "test-actions=none", "embedded-urls=block", "destructive-sql=block", "pushes=ask"])
def test_a_project_file_that_keeps_or_tightens_a_url_guard_kind_is_no_weakening(value):
    assert s.MODES.project_marks(s.launcher_namespace(), {"options": ["--decide", value]}) == []


def test_the_notes_say_what_stays_stricter(m):
    # a strict mode that would ask: allowed, never refused, said
    for mode in ("high", "paranoid"):
        run = m.run("--mode", mode, "--decide", "pushes=allow")
        assert run.proxy["decide"] == {"pushes": "allow"}
        assert f"warning: --decide pushes=allow in the security mode {mode}" in run.err
        assert m.plan("--mode", mode, "--decide", "pushes=allow")["decide"]["warnings"]
    assert "in the security mode" not in m.run("--mode", "high", "--decide", "pushes=deny").err
    # the administrator's policy that approves once only holds an allow back
    m.policy(max_approval_scope="once")
    run = m.run("--decide", "pushes=allow", "--decide", "young-packages=deny")
    assert run.proxy["decide"] == {"young-packages": "deny"}
    assert "warning: --decide pushes=allow is not applied: the administrator's policy approves at most once" in run.err
    plan = m.plan("--decide", "pushes=allow")["decide"]
    assert plan["settings"] == {"pushes": "allow"} and plan["effective"] == {"pushes": "ask"}
    assert plan["warnings"] and "administrator's policy" in plan["warnings"][0]


def test_a_ruleset_that_denies_stays_stricter_and_the_start_says_who(m):
    strict = m.private_file("strict.json", json.dumps({"version": 1, "packages": {"min_age": "deny"}}))
    run = m.run("--rules", str(strict), "--decide", "young-packages=allow")
    assert run.proxy["decide"] == {"young-packages": "allow"}  # (the proxy keeps the ruleset's deny: it never asks)
    assert "does not apply: --rules strict.json sets min_age to deny" in run.err
    err = m.run("--mode", "lax", "--decide", "young-packages=allow").err
    assert "this run only records them anyway" in err


def test_what_does_nothing_is_said(m):
    assert "do nothing here: without the connection proxy" in m.run("--no-proxy", "--decide", "pushes=allow").err
    assert "the package guard is off" in m.run("--no-package-guard", "--decide", "young-packages=deny").err
    assert "the privacy check is off" in m.run("--privacy-check", "off", "--decide", "pushes=deny").err
    defaults_file({"package_min_age_days": 0})
    assert "no minimum age" in m.run("--decide", "young-packages=deny").err
    assert "only removes the question" in m.run("--decide", "pushes=allow").err


def test_a_kept_start_and_a_resumed_session_keep_the_option(m):
    tokens = s.canonical_options(["-dk", "pushes=deny", "--decide=young-packages=allow"])
    a = s.parse_args(["claude", *tokens])
    assert a.decide == ["pushes=deny", "young-packages=allow"]


def test_the_end_of_the_run_lists_what_passed_or_was_refused_without_a_question(tmp_path):
    log = tmp_path / "connections.jsonl"
    approval = rt.decide_answer([("young-packages", "allow")])
    refused = rt.decide_answer([("pushes", "deny")])
    records = [{"event": "http", "url": "https://registry.npmjs.org/y%d/-/y%d-1.0.0.tgz" % (n, n),
                "package": {"ecosystem": "npm", "name": f"y{n}", "version": "1.0.0", "decided": "young-packages=allow"},
                "approval": approval} for n in range(8)]
    records += [{"event": "http", "url": "https://git.example/r.git/git-receive-pack",
                 "push": {"ok": False, "refs": ["refs/heads/main"], "approval": refused}},
                {"event": "http", "url": "https://example.test/", "approval": {"decision": "allow", "scope": "once"}}]
    log.write_text("\n".join(json.dumps(record) for record in records) + "\nnot json\n")
    lines = s.connection_summary(log)
    assert lines[0].startswith("proxy: 10 HTTP request(s)")
    passed = [line for line in lines if "passed without a question" in line]
    assert passed == ["proxy: 8 young-packages passed without a question (--decide young-packages=allow): "
                      "npm y0@1.0.0, npm y1@1.0.0, npm y2@1.0.0, npm y3@1.0.0, npm y4@1.0.0 and 3 more "
                      "(sandbox-ai logs, the connection log)"]
    assert [line for line in lines if "refused without a question" in line] == [
        "proxy: 1 pushes refused without a question (--decide pushes=deny): refs/heads/main"]
    # a log with no such decision says nothing more
    log.write_text(json.dumps(records[-1]) + "\n")
    assert not [line for line in s.connection_summary(log) if "without a question" in line]


def test_a_preset_can_carry_the_decision(m):
    """A preset is launcher options: --decide is one of them (the command line comes after it)."""
    folder = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "presets"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "quick-installs.json").write_text(json.dumps({
        "format": "sandbox-ai preset", "version": 1, "id": "quick-installs", "title": "Quick installs",
        "description": "d", "options": ["--decide", "young-packages=allow", "--decide", "pushes=deny"]}))
    assert m.run("--preset", "quick-installs").proxy["decide"] == {"young-packages": "allow", "pushes": "deny"}
    assert m.run("--preset", "quick-installs", "--decide", "pushes=ask").proxy["decide"] == {"young-packages": "allow"}
