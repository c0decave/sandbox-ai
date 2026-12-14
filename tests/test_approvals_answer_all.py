"""Answering every open question of a sandbox at once (sandbox-ai approvals allow|deny --all [--run RUN] [--scope S]
[--json]; the Approvals page's Allow all / Deny all open questions): the same answer as one by one - each with the caps
of its own kind, the security mode and the administrator's policy - counted, with what was left to the human and what
could not be answered; a registered run whose supervisor is a real control_server thread with a real broker."""
import json
import os
from pathlib import Path
import time

import pytest

from test_decide_approvals import MALICIOUS, PUSH, ap, command, ident_of, net, rt, sandbox, young  # noqa: F401

CANARY = {"canary": "aws-keys", "summary": "a decoy file was read: ~/.aws/credentials"}


def settled(results, seconds=5):
    deadline = time.monotonic() + seconds
    while any(not r for r in results) and time.monotonic() < deadline:
        time.sleep(0.02)
    return results


def second_run(tmp_path, name="codex-5678abcd"):
    """A second registered run (nobody supervises it: its answers are written, nobody reads them)."""
    run = net.launcher().runs_dir() / name
    (run / "approvals").mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({"run": name, "agent": "codex", "pid": os.getpid(),
                                              "workspace": str(tmp_path / "other"), "session_dir": str(tmp_path / "s2"),
                                              "started": "now", "session": None}))
    return run


def ask_file(run, ident, **fields):
    (run / "approvals" / f"{ident}.json").write_text(json.dumps(
        {"id": ident, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "timeout": 60, "kind": "connect",
         "address": "192.0.2.9", "port": 443, **fields}))


def test_allow_all_answers_every_open_question_of_the_run_once_by_default(sandbox):
    results = [sandbox.ask("http", young(number)) for number in range(3)]
    push = sandbox.ask("push", PUSH)
    status, out, err = command("allow", "--all", "--json")
    assert status == 0, err
    report = json.loads(out)
    assert report["decision"] == "allow" and report["scope"] == "once" and report["answered"] == 4
    assert report["skipped"] == [] and report["failed"] == []
    assert len(report["questions"]) == 4 and all(item["id"] for item in report["questions"])
    settled([*results, push])
    assert all(r["decision"] == "allow" and r["scope"] == "once" for r in results)
    assert push["decision"] == "allow"
    status, out, err = command("list", "--json")
    assert json.loads(out) == []  # nothing is left open


def test_allow_all_with_a_scope_gives_each_question_what_its_own_kind_allows(sandbox):
    package = sandbox.ask("http", young(1))
    push = sandbox.ask("push", PUSH)
    status, out, err = command("allow", "--all", "--scope", "run", "--json")
    assert status == 0, err
    settled([package, push])
    assert package["scope"] == "run" and push["scope"] == "run"
    sandbox.ask("push", {**PUSH, "url": "https://example.test/two.git"})
    status, out, err = command("allow", "--all", "--scope", "always", "--json")  # a push is kept for the run at most
    assert status == 0, err
    assert json.loads(out)["answered"] == 1
    scopes = {json.loads(p.read_text()).get("scope") for p in (sandbox.run / "approvals").glob("*.done")}
    assert scopes <= {"run", "once"}


def test_deny_all_is_for_the_run_by_default(sandbox):
    results = [sandbox.ask("http", young(number)) for number in range(2)]
    status, out, err = command("deny", "--all", "--json")
    assert status == 0, err
    report = json.loads(out)
    assert report["decision"] == "deny" and report["scope"] == "run" and report["answered"] == 2
    settled(results)
    assert all(r["decision"] == "deny" for r in results)


def test_deny_all_once_may_be_asked_again(sandbox):
    result = sandbox.ask("push", PUSH)
    status, out, err = command("deny", "--all", "--scope", "once", "--json")
    assert status == 0, err
    assert json.loads(out)["scope"] == "once"
    settled([result])
    assert result["decision"] == "deny" and result["scope"] == "once"


def test_allow_all_leaves_a_canary_and_a_malicious_package_to_the_human(sandbox):
    plain = sandbox.ask("push", PUSH)
    sandbox.ask("canary", CANARY)
    sandbox.ask("http", MALICIOUS)
    status, out, err = command("allow", "--all", "--json")
    assert status == 0, err
    report = json.loads(out)
    assert report["answered"] == 1 and len(report["skipped"]) == 2 and report["failed"] == []
    assert {item["kind"] for item in report["skipped"]} == {"canary", "http"}
    assert all(item["why"] for item in report["skipped"])
    settled([plain])
    status, out, err = command("list", "--json")
    assert len(json.loads(out)) == 2  # the two skipped ones are still open
    status, out, err = command("deny", "--all", "--json")  # a deny answers every one of them
    assert status == 0 and json.loads(out)["answered"] == 2


def test_a_run_is_chosen_by_name_and_the_others_keep_their_questions(sandbox, tmp_path):
    other = second_run(tmp_path)
    ask_file(other, "1763600000-9-1")
    ask_file(other, "1763600000-9-2", address="192.0.2.10")
    mine = sandbox.ask("push", PUSH)
    status, out, err = command("deny", "--all", "--run", "codex-5678abcd", "--json")
    assert status == 0, err
    report = json.loads(out)
    assert report["answered"] == 2 and {q["sandbox"] for q in report["questions"]} == {"codex-5678abcd"}
    assert sorted(path.stem for path in (other / "approvals").glob("*.answer")) == ["1763600000-9-1", "1763600000-9-2"]
    assert not mine  # the first run's question is still open
    status, out, err = command("deny", "--all", "--json")  # no --run: every sandbox that is left
    assert status == 0 and json.loads(out)["answered"] == 1
    assert settled([mine])[0]["decision"] == "deny"


def test_allow_all_only_answers_the_questions_the_human_saw(sandbox):
    """The app lists the open questions, asks, and then answers: a question that came in meanwhile (the agent makes them at
    will) is not part of what was confirmed. --only ID,... answers those and leaves every other one open."""
    first = sandbox.ask("http", young(1))
    second = sandbox.ask("http", young(2))
    seen = ident_of(sandbox, 0)
    late = sandbox.ask("push", PUSH)
    status, out, err = command("allow", "--all", "--only", seen, "--json")
    assert status == 0, err
    report = json.loads(out)
    assert report["answered"] == 1 and [item["id"] for item in report["questions"]] == [seen]
    assert report["skipped"] == [] and report["failed"] == []
    status, out, err = command("list", "--json")
    assert len(json.loads(out)) == 2, "the two others are still open"
    assert not late and sum(1 for r in (first, second) if r.get("decision")) <= 1
    # several, comma-separated or repeated; an id that is not open is not an error (it is not answered)
    both = [json.loads(p.read_text())["id"] for p in sorted((sandbox.run / "approvals").glob("*.json"))
            if not p.with_suffix(".answer").exists() and not p.with_suffix(".done").exists()]
    status, out, err = command("deny", "--all", "--only", f"{both[0]},1763600000-0-9", "--only", both[1], "--json")
    assert status == 0, err
    assert json.loads(out)["answered"] == 2
    status, out, err = command("deny", "--all", "--only", "not-an-id", "--json")
    assert status == 1 and "--only" in err
    status, out, err = command("allow", "--only", seen)
    assert status == 1 and "--all" in err


def test_nothing_open_is_not_an_error(sandbox):
    status, out, err = command("allow", "--all", "--json")
    assert status == 0, err
    assert json.loads(out)["answered"] == 0
    status, out, err = command("deny", "--all")
    assert status == 0 and "no open question" in out


def test_the_text_says_what_was_done(sandbox):
    sandbox.ask("push", PUSH)
    sandbox.ask("canary", CANARY)
    status, out, err = command("allow", "--all")
    assert status == 0, err
    assert "allow (once)" in out and "1 answered" in out and "1 left to you" in out
    assert "canary" in out


def test_a_policy_that_approves_once_holds_back_a_wider_allow_all_but_not_a_deny(sandbox, monkeypatch):
    sandbox.ask("push", PUSH)
    monkeypatch.setattr(ap, "policy_scope", lambda: "once")
    status, out, err = command("allow", "--all", "--scope", "run")
    assert status == 1 and "administrator's policy" in err
    assert not list((sandbox.run / "approvals").glob("*.answer"))
    status, out, err = command("deny", "--all", "--scope", "always")
    assert status == 0, err


def test_the_options_that_do_not_go_together_are_refused(sandbox):
    sandbox.ask("push", PUSH)
    ident = ident_of(sandbox)
    for argv, words in ((["allow"], "a question ID, or --all"), (["allow", ident, "--all"], "--all answers every open"),
                        (["allow", ident, "--run", "codex-1234abcd"], "go with --all"),
                        (["deny", ident, "--json"], "go with --all"),
                        (["allow", "--all", "--all-of-kind"], "--all-of-kind"),
                        (["allow", "--all", "--name"], "--name"),
                        (["deny", "--all", "--host"], "--host")):
        status, out, err = command(*argv)
        assert status in (1, 2) and words in err, (argv, err)
    assert not list((sandbox.run / "approvals").glob("*.answer"))


def test_an_unknown_run_is_said(sandbox):
    status, out, err = command("deny", "--all", "--run", "nothing-here")
    assert status == 1 and "nothing-here" in err


def test_an_allow_that_cannot_be_given_is_counted_as_failed_and_the_rest_goes_on(sandbox, monkeypatch):
    sandbox.ask("push", PUSH)
    sandbox.ask("push", {**PUSH, "url": "https://example.test/two.git"})
    real = ap.answer
    calls = []

    def flaky(ident, *args, **kwargs):
        calls.append(ident)
        if len(calls) == 1:
            raise ValueError("no way")
        return real(ident, *args, **kwargs)
    monkeypatch.setattr(ap, "answer", flaky)
    status, out, err = command("allow", "--all", "--json")
    assert status == 1
    report = json.loads(out)
    assert report["answered"] == 1 and len(report["failed"]) == 1 and report["failed"][0]["error"] == "no way"


def test_the_options_are_in_the_help_the_app_looks_for_on_other_hosts(sandbox, capsys):
    for decision in ("allow", "deny"):
        with pytest.raises(SystemExit):
            ap.main([decision, "--help"])
        text = capsys.readouterr().out
        assert "--all" in text and "--run" in text and "--json" in text


def test_kinds_json_counts_the_open_questions_every_setting_answered(sandbox):
    """The app's Block everything new sets three kinds in one command and says how many open questions that refused."""
    results = [sandbox.ask("http", young(1)), sandbox.ask("push", PUSH),
               sandbox.ask("push", {**PUSH, "url": "https://example.test/t.git"})]
    status, out, err = command("kinds", "codex-1234abcd", "young-packages=deny", "new-packages=deny", "pushes=deny",
                               "--json")
    assert status == 0, err
    assert json.loads(out)["answered"] == 3
    settled(results)
    assert all(r["decision"] == "deny" for r in results)
    status, out, err = command("kinds", "codex-1234abcd", "young-packages=ask", "new-packages=ask", "pushes=ask",
                               "--json")
    assert status == 0 and json.loads(out)["answered"] == 0
    assert json.loads(out)["decide"]["pushes"] == "ask"


def test_only_answers_the_questions_named_and_leaves_one_that_arrived_after_the_list(sandbox):
    """Review 0.2.78 (d): the app lists the open questions in the dialog that asks, and the answer must be for those -
    a question the sandbox asked after the list was shown (it decides when) is not answered unseen."""
    first = sandbox.ask("http", young(0))
    listed = ident_of(sandbox, 0)
    late = sandbox.ask("push", PUSH)  # (asked while the human reads the dialog)
    status, out, err = command("allow", "--all", "--only", listed, "--json")
    assert status == 0, err
    report = json.loads(out)
    assert report["answered"] == 1 and [item["id"] for item in report["questions"]] == [listed]
    settled([first])
    assert first["decision"] == "allow"
    time.sleep(0.2)
    assert not late  # still waiting for the human
    status, out, err = command("deny", "--all", "--only", listed, "--only", "9-9-9", "--json")
    assert status == 0, err
    assert json.loads(out)["answered"] == 0  # (answered meanwhile or gone: nothing to do, nothing else touched)
    assert not late
    status, out, err = command("list", "--json")
    assert len(json.loads(out)) == 1


def test_only_goes_with_all_alone(sandbox):
    status, out, err = command("allow", "--only", "x")
    assert status != 0 and "--all" in (err + out)


def mcp_server_run(server="search"):
    """An MCP server's own sandbox as its launcher registers it (run mcp-SERVER: its proxy's questions) and the server's
    state directory (its gateway's tool-call questions), which approvals.mcp_runs lists as mcp-SERVER too."""
    run = net.launcher().runs_dir() / f"mcp-{server}"
    (run / "approvals").mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({"run": f"mcp-{server}", "agent": "mcp", "kind": "mcp", "pid": os.getpid(),
                                              "started": "now", "session": None}))
    state = Path(os.environ["XDG_STATE_HOME"]) / "sandbox-ai" / "mcp" / server
    (state / "approvals").mkdir(parents=True)
    return run, state


def test_all_answers_both_folders_of_an_mcp_server_that_are_listed_under_one_name(sandbox):
    """An MCP server's sandbox asks in its run's folder (its proxy) and in its state directory (its gateway), both listed
    as mcp-NAME: --all answers the questions of both, as `approvals list` shows both (one dict of the two hid the first:
    Deny all left the proxy's questions open and said nothing of them)."""
    run, state = mcp_server_run()
    ask_file(run, "1763600000-7-1")
    ask_file(state, "1763600000-8-1", kind="mcp", server="search", tool="web_search")
    assert {entry["id"] for entry in json.loads(command("list", "--json")[1])} == {"1763600000-7-1", "1763600000-8-1"}
    status, out, err = command("deny", "--all", "--run", "mcp-search", "--json")
    assert status == 0, err
    assert {q["id"] for q in json.loads(out)["questions"]} == {"1763600000-7-1", "1763600000-8-1"}, out
    assert (run / "approvals" / "1763600000-7-1.answer").exists()
    assert (state / "approvals" / "1763600000-8-1.answer").exists()
    ask_file(run, "1763600000-7-2")
    ask_file(state, "1763600000-8-2", kind="mcp", server="search", tool="web_search")
    status, out, err = command("deny", "--all", "--json")  # no --run: every sandbox
    assert status == 0, err
    assert {q["id"] for q in json.loads(out)["questions"]} == {"1763600000-7-2", "1763600000-8-2"}, out
