"""Pushes to one host without asking (approvals kinds RUN pushes@HOST=allow [--keep], approvals allow ID --all-of-kind
--host [--keep]) and the button that offers it: a registered run whose supervisor is a real control_server thread with
a real broker (test_decide_approvals' fixture), a trusted project file, and the command's own code."""
import json
import time

import pytest

from test_decide_approvals import ap, command, ident_of, net, rt, sandbox, PUSH  # noqa: F401  (fixtures and modules)

RUN = "codex-1234abcd"
GITHUB = {**PUSH, "url": "https://github.com/octo/repo.git", "push": {"repository": "https://github.com/octo/repo.git",
                                                                     "ids": ["example"]}}


@pytest.fixture
def project(sandbox, tmp_path, monkeypatch):
    """The run's workspace (tmp_path/app) with a trusted project file with no options; the function that reads it."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    app = tmp_path / "app"
    app.mkdir(exist_ok=True)
    path = app / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "codex", "options": []}))
    net.launcher().trust_config(path)
    return lambda: json.loads(path.read_text())["options"]


def settle(results):
    deadline = time.monotonic() + 5
    while any(not r for r in results) and time.monotonic() < deadline:
        time.sleep(0.02)


# --- approvals kinds ----------------------------------------------------------------------------------------------------

def test_kinds_sets_and_lists_a_host_decision(sandbox):
    status, out, err = command("kinds", RUN, "pushes@github.com=allow")
    assert status == 0, err
    assert rt.read_decisions(sandbox.proxy_run) == {"pushes@github.com": "allow"}
    assert "pushes@github.com" in out and "allow" in out
    status, out, err = command("kinds", RUN, "--json")
    assert json.loads(out)["decide"] == {"young-packages": "ask", "new-packages": "ask", "pushes": "ask",
                                         "proxy-requests": "deny", "embedded-urls": "default", "relays": "deny",
                                         "exfil": "deny", "untrusted-certs": "deny", "revocation": "soft", "address-names": "ask", "parse-safety": "on", "canaries": "default", "xss": "off", "sqli": "off", "path-traversal": "off", "command-injection": "off", "destructive-http": "off", "destructive-sql": "off", "pushes@github.com": "allow"}
    status, out, err = command("kinds", "pushes@gitlab.com=deny")  # (the only run: no RUN word)
    assert status == 0, err
    assert rt.read_decisions(sandbox.proxy_run) == {"pushes@github.com": "allow", "pushes@gitlab.com": "deny"}
    status, out, err = command("kinds", RUN, "pushes@github.com=ask")
    assert status == 0 and rt.read_decisions(sandbox.proxy_run)["pushes@github.com"] == "ask"


def test_kinds_refuses_a_host_that_is_none_and_changes_nothing(sandbox):
    for bad in ("pushes@=allow", "pushes@GitHub.com=allow", "pushes@https://github.com=allow",
                "pushes@github.com:443=allow", "young-packages@github.com=allow", "pushes@github.com=maybe"):
        status, out, err = command("kinds", RUN, bad)
        assert status == 1 and "CATEGORY=VALUE" in err, bad
    assert rt.read_decisions(sandbox.proxy_run) is None


def test_kinds_keep_writes_the_decision_into_the_project_file_and_says_so(sandbox, project):
    status, out, err = command("kinds", RUN, "pushes@github.com=allow", "--keep")
    assert status == 0, err
    assert rt.read_decisions(sandbox.proxy_run) == {"pushes@github.com": "allow"}
    assert project() == ["--decide", "pushes@github.com=allow"]
    assert "kept in" in out and ".sandbox-ai.json" in out and "--decide pushes@github.com=allow" in out
    # the file is trusted as written: the next start reads it
    assert net.launcher().trusted_configs()
    status, out, err = command("kinds", RUN, "pushes@github.com=allow", "--keep")
    assert status == 0 and project() == ["--decide", "pushes@github.com=allow"] and "already has it" in out
    command("kinds", RUN, "pushes@gitlab.com=deny", "--keep")
    assert project() == ["--decide", "pushes@github.com=allow", "--decide", "pushes@gitlab.com=deny"]


def test_keep_after_a_flip_is_not_lost_behind_a_later_option_of_the_same_host(sandbox, project):
    """Review 2026-12-05 r1: the file held allow, then ask; keeping allow again found its pair "already there" and wrote
    nothing, while the later ask is what the next start reads (the later of one key wins)."""
    command("kinds", RUN, "pushes@github.com=allow", "--keep")
    command("kinds", RUN, "pushes@github.com=ask", "--keep")
    assert project() == ["--decide", "pushes@github.com=ask"]  # (the earlier allow of the key goes: review 4)
    status, out, err = command("kinds", RUN, "pushes@github.com=allow", "--keep")
    assert status == 0, err
    assert "already has it" not in out
    launcher = net.launcher()
    args = launcher.argparse.Namespace(decide=project()[1::2])
    assert launcher.decide_given(args)[0] == {"pushes@github.com": "allow"}


def test_a_start_reads_what_keep_wrote(sandbox, project):
    command("kinds", RUN, "pushes@github.com=allow", "--keep")
    launcher = net.launcher()
    args = launcher.argparse.Namespace(decide=[v for v in project()[1::2]])
    assert launcher.decide_given(args) == ({"pushes@github.com": "allow"}, {"pushes@github.com": "--decide"})


def test_keep_is_for_a_host_only_and_refused_before_anything_changes(sandbox, project):
    status, out, err = command("kinds", RUN, "pushes=allow", "--keep")
    assert status == 1 and "--keep" in err and "pushes@HOST" in err
    status, out, err = command("kinds", RUN, "pushes@github.com=allow", "young-packages=allow", "--keep")
    assert status == 1 and "--keep" in err
    assert rt.read_decisions(sandbox.proxy_run) is None and project() == []


def test_keep_without_a_trusted_project_file_changes_nothing(sandbox, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    app = tmp_path / "app"
    app.mkdir(exist_ok=True)
    (app / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "codex", "options": []}))  # not trusted
    status, out, err = command("kinds", RUN, "pushes@github.com=allow", "--keep")
    assert status == 1 and "not what you trusted" in err
    assert rt.read_decisions(sandbox.proxy_run) is None


def test_the_policy_that_approves_less_than_always_refuses_keep(sandbox, project, monkeypatch):
    monkeypatch.setattr(ap, "policy_scope", lambda: "run")
    status, out, err = command("kinds", RUN, "pushes@github.com=allow", "--keep")
    assert status == 1 and "administrator's policy" in err
    assert rt.read_decisions(sandbox.proxy_run) is None and project() == []


# --- the question and its answer ---------------------------------------------------------------------------------------

def test_a_push_question_offers_the_host_answer_beside_all_of_its_kind(sandbox, project):
    sandbox.ask("push", GITHUB)
    question = json.loads(next((sandbox.run / "approvals").glob("*.json")).read_text())
    offered = ap.kind_choices(question, {})
    assert [(c["decision"], c["category"]) for c in offered] == [
        ("allow", "pushes"), ("deny", "pushes"), ("allow", "pushes@github.com")]
    host = offered[2]
    assert host["label"] == "Allow pushes to github.com without asking (this project)"
    assert host["scope"] == "run" and host["all_of_kind"] is True and host["host"] == "github.com"
    assert host["keep"] is True and host["enabled"]
    assert "--decide pushes@github.com=allow" in host["why"] and "project file" in host["why"]
    # a policy that approves less than always cannot keep it, nor allow for the run when it approves once
    assert not ap.kind_choices(question, {}, widest="run")[2]["enabled"]
    assert ap.kind_choices(question, {}, widest="run")[2]["reason"] == "policy"
    assert not ap.kind_choices(question, {}, widest="once")[0]["enabled"]


def test_no_host_answer_where_no_host_can_be_named_and_none_for_packages(sandbox):
    from test_decide_approvals import young
    sandbox.ask("http", young(0))
    sandbox.ask("push", {**PUSH, "url": "https://[::1]/r.git"})
    sandbox.ask("push", {**PUSH, "url": "https://Bad_Host.example/r.git", "push": {"repository": "x"}})
    for entry in ap.listed("open"):
        names = [c["category"] for c in entry.get("kind_choices", [])]
        assert not any("@" in name for name in names), entry["kind"]
    package = [e for e in ap.listed("open") if e.get("package", {}).get("name") == "y0"][0]
    assert len(package["kind_choices"]) == 2


def test_a_publishing_question_names_the_host_of_the_write(sandbox):
    sandbox.ask("http", {"rule": "privacy", "ruleset": "privacy-check", "method": "POST", "host": "api.github.com",
                         "path": "/markdown", "url": "https://api.github.com/markdown", "reason": "warnings",
                         "category": "pushes", "privacy": {"host": "api.github.com", "kind": "api write",
                                                           "ids": ["x"], "found": []}})
    question = json.loads(next((sandbox.run / "approvals").glob("*.json")).read_text())
    assert [c["category"] for c in ap.kind_choices(question, {})][-1] == "pushes@api.github.com"


def test_allow_all_of_kind_for_the_host_answers_its_open_questions_and_keeps_it(sandbox, project):
    one = sandbox.ask("push", GITHUB)
    two = sandbox.ask("push", {**GITHUB, "url": "https://api.github.com/o/r.git",
                               "push": {"repository": "https://api.github.com/o/r.git", "ids": ["example"]}})
    other = sandbox.ask("push", {**PUSH, "url": "https://gitlab.com/o/r.git"})
    questions = {json.loads(path.read_text())["url"]: json.loads(path.read_text())["id"]
                 for path in (sandbox.run / "approvals").glob("*.json")}
    status, out, err = command("allow", questions["https://github.com/octo/repo.git"], "--all-of-kind", "--host",
                               "--keep")
    assert status == 0, err
    settle([one, two])
    assert one["decision"] == "allow" and two["decision"] == "allow" and not other
    assert rt.read_decisions(sandbox.proxy_run) == {"pushes@github.com": "allow"}
    assert project() == ["--decide", "pushes@github.com=allow"]
    assert "pushes@github.com=allow" in out and "1 more open question" in out
    assert "kept in" in out and "--decide pushes@github.com=allow" in out


def test_allow_all_of_kind_for_the_host_without_keep_is_for_the_run_only(sandbox, project):
    sandbox.ask("push", GITHUB)
    status, out, err = command("allow", ident_of(sandbox), "--all-of-kind", "--host")
    assert status == 0, err
    assert rt.read_decisions(sandbox.proxy_run) == {"pushes@github.com": "allow"} and project() == []
    assert "kinds" in out and "pushes@github.com=ask takes it back" in out


def test_deny_for_the_host_and_what_is_refused(sandbox, project):
    sandbox.ask("push", GITHUB)
    status, out, err = command("deny", ident_of(sandbox), "--all-of-kind", "--host")
    assert status == 0 and rt.read_decisions(sandbox.proxy_run) == {"pushes@github.com": "deny"}
    # --host and --keep need --all-of-kind; --keep needs --host; a kind with no host has none
    status, out, err = command("allow", ident_of(sandbox), "--host")
    assert status == 1 and "--all-of-kind" in err
    status, out, err = command("allow", ident_of(sandbox), "--all-of-kind", "--keep")
    assert status == 1 and "--host" in err
    from test_decide_approvals import young
    sandbox.ask("http", young(3))
    young_id = sorted(json.loads(path.read_text())["id"] for path in (sandbox.run / "approvals").glob("*.json")
                      if json.loads(path.read_text()).get("category") == "young-packages")[0]
    status, out, err = command("allow", young_id, "--all-of-kind", "--host")
    assert status == 1 and "pushes" in err
    assert project() == []


def test_the_host_answer_under_a_policy_that_approves_once_is_held_back(sandbox, project, monkeypatch):
    sandbox.ask("push", GITHUB)
    monkeypatch.setattr(ap, "policy_scope", lambda: "once")
    status, out, err = command("allow", ident_of(sandbox), "--all-of-kind", "--host", "--keep")
    assert status == 1 and "administrator's policy" in err
    assert rt.read_decisions(sandbox.proxy_run) is None and project() == []
    assert not list((sandbox.run / "approvals").glob("*.answer"))


def test_the_list_carries_the_host_button_for_the_app_and_the_web_interface(sandbox):
    sandbox.ask("push", GITHUB)
    entry = ap.listed("open")[0]
    assert entry["category"] == "pushes"
    assert [c["category"] for c in entry["kind_choices"]] == ["pushes", "pushes", "pushes@github.com"]


def test_the_kinds_the_approvals_know_name_the_scoped_one():
    assert ap.DECIDE_SCOPED == rt.DECIDE_SCOPED == "pushes"
    assert ap.decide_key_valid("pushes@github.com") and not ap.decide_key_valid("pushes@GitHub.com")
    assert not ap.decide_key_valid("young-packages@github.com") and ap.decide_key_valid("young-packages")
