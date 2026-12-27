"""Approvals review 2026-12-21 (r1, the user: "das muss jetzt alles sauber 100% funktionieren"): what the human took
back - net revoke, Deny always, approvals forget - never comes back at a later end of the run or at the next resume;
what the human gave is never lost on the way (a run decision changed on the answered list, an "always" that could
not be remembered). In process on the real files (the fixtures of test_approvals_kept_for_resume)."""
import json
from pathlib import Path
import types

import pytest

from test_approvals_kept_for_resume import ADDRESS, ITEM_ID, KEY, RUN, files, load, running  # noqa: F401


def kept(files):
    return [item["id"] for item in load("keep").read_released(KEY)]


def answered_for_the_run(files):
    approvals = load("approvals")
    ident = files.ask()
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    approvals.answer(ident, "allow", "run", runs=runs, out=lambda line: None, wait=5.0)
    assert kept(files) == [ITEM_ID]
    return ident


def net_revoke(files, monkeypatch, *words):
    """`sandbox-ai net revoke RUN WORDS` as the app's Allowed list runs it (its supervisor's answer faked)."""
    net = load("net")
    monkeypatch.setattr(net, "ask", lambda directory, request, **kw: {})
    lines = []
    status = net.main(["revoke", RUN, *words], out=lines.append, err=lines.append)
    assert status == 0, lines


def test_a_revoked_tcp_target_does_not_come_back_at_the_end_of_the_session(files, monkeypatch):
    answered_for_the_run(files)
    net_revoke(files, monkeypatch, "--allow-tcp", ADDRESS)
    assert kept(files) == []
    load("keep").remember_left(files.run)
    assert kept(files) == [], "a revoked target is never read back from the answered question"
    launcher = load("agent_sandbox")
    a = types.SimpleNamespace(mcp_socket_dir=None, probe=False, control_dir=str(files.run), tmux_socket_dir=None)
    launcher.keep_at_end(a, 0)
    assert kept(files) == []
    assert files.kept_for_resume() == []


def test_the_apps_revoke_of_an_unnamed_https_address_takes_its_kept_release_back(files, monkeypatch):
    """The app's Allowed row of an address without a name revokes with --allow ADDRESS (its network): what the
    question kept for the run (address:A:443) goes too, at once and at the end of the run (r1 M1)."""
    approvals = load("approvals")
    ident = files.ask()
    question = json.loads((files.run / "approvals" / f"{ident}.json").read_text())
    question.update(destination="93.184.216.34:443", port=443)
    (files.run / "approvals" / f"{ident}.json").write_text(json.dumps(question))
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    approvals.answer(ident, "allow", "run", runs=runs, out=lambda line: None, wait=5.0)
    assert kept(files) == ["address:93.184.216.34:443"]
    net_revoke(files, monkeypatch, "--allow", "93.184.216.34")
    assert kept(files) == []
    load("keep").remember_left(files.run)
    assert kept(files) == []


def test_deny_always_beats_an_older_release_for_the_run_at_the_next_resume(files):
    """r1 H2: a name kept for the run (another session, or an earlier run) and later blocked always for the project
    is never offered again at a resume: its --allow-host would open the blocked name with no question."""
    approvals, keep = load("approvals"), load("keep")
    approvals.keep_for_resume(files.record, {"kind": "dns", "name": "evil.example.net"}, {"scope": "run"})
    approvals.remember(str(files.host.workspace), host="evil.example.net", blocked=True)
    listed = {item["id"]: item for item in keep.offered_again(KEY, files.data)}
    assert listed["host:evil.example.net"]["offered"] is False
    assert "blocked always" in listed["host:evil.example.net"]["why"]
    words = keep.again_at_resume(KEY, files.data, "web", choice=True, out=lambda line: None)
    assert "evil.example.net" not in words


def test_deny_always_on_an_open_question_takes_the_sessions_kept_release_back(files):
    approvals = load("approvals")
    first = answered_for_the_run(files)
    assert first
    ident = files.ask("1766304000-4242-2")
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    approvals.answer(ident, "deny", "always", runs=runs, out=lambda line: None, wait=5.0)
    assert kept(files) == []
    assert files.kept_for_resume() == []


def test_a_name_allowed_always_from_a_question_is_not_kept_for_the_run_too(files, monkeypatch):
    """r1 M3: an "always" comes back by the project's approved.json; kept for the run as well, it survived
    `approvals forget` and was released again at the next resume."""
    approvals, keep = load("approvals"), load("keep")
    approvals.keep_for_resume(files.record, {"kind": "dns", "name": "api.example.org"}, {"scope": "run"})
    approvals.remember(str(files.host.workspace), host="api.example.org")
    assert [i["id"] for i in keep.offered_again(KEY, files.data)] == [], "allowed always: not offered for the run"
    assert kept(files) == []


def test_an_always_that_could_not_be_remembered_is_kept_for_the_sessions_next_start(files, monkeypatch):
    """r1 M4: remembering failed (a full disk): the allow holds for the run and is kept with the session at least."""
    approvals = load("approvals")
    ident = files.ask()

    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(approvals, "remember", full)
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    lines = []
    approvals.answer(ident, "allow", "always", runs=runs, out=lines.append, wait=5.0)
    assert kept(files) == [ITEM_ID]
    assert "kept for this session's next start" in "\n".join(lines)


@pytest.mark.parametrize("how", ["policy", "mode"])
def test_a_release_kept_for_the_run_is_not_released_again_where_approvals_hold_once(files, monkeypatch, how):
    """r1 M5: the administrator's policy (or the security mode of the resume) now approves at most once: an approval
    kept for the run is not passed as a start option past it."""
    approvals, keep = load("approvals"), load("keep")
    approvals.keep_for_resume(files.record, {"kind": "dns", "name": "api.example.org"}, {"scope": "run"})
    mode = None
    if how == "policy":
        launcher = keep.launcher()
        monkeypatch.setattr(launcher, "load_policy", lambda *a, **k: {"max_approval_scope": "once"})
    else:
        mode = "paranoid"
    listed = {item["id"]: item for item in keep.offered_again(KEY, files.data, mode)}
    assert listed["host:api.example.org"]["offered"] is False
    assert "once" in listed["host:api.example.org"]["why"] or "refuses it at a start" in listed[
        "host:api.example.org"]["why"]


def refused_lookup(files, ident="1766304000-4242-3", name="cdn.example.net"):
    (files.run / "approvals" / f"{ident}.json").write_text(json.dumps({
        "id": ident, "time": "2026-12-21T08:00:00Z", "timeout": 600, "kind": "dns", "name": name}))
    (files.run / "approvals" / f"{ident}.done").write_text(json.dumps(
        {"id": ident, "decision": "deny", "scope": "once", "reason": "nobody answered in time"}))
    return ident


def test_allow_for_the_run_on_a_refused_lookup_stays_kept_for_the_next_start(files, monkeypatch):
    """r1 M2: `approvals allow ID --scope run` on an answered or refused lookup (the app's and the web's Allowed and
    Blocked lists) opens it with net allow, then forgets the run's old decision: that bookkeeping took the release
    out of the session's file again."""
    approvals = load("approvals")
    ident = refused_lookup(files)
    loaded = approvals.net()
    monkeypatch.setattr(loaded, "ask", lambda directory, request, **kw: {})
    monkeypatch.setattr(approvals, "name_lookup", lambda host, record, *a, **k: ["93.184.216.34"])

    def net_allow(words, **kwargs):  # what the real one keeps once its supervisor applied it
        args = types.SimpleNamespace(allow_tcp=[], allow=[], nameserver=[], dns=False)
        loaded.keep_module().note_released(files.record, loaded.released_now(args, [words[3]], [], [], []))
        return 0
    monkeypatch.setattr(loaded, "main", net_allow)
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    found = approvals.answered_question(ident, runs)
    assert approvals.decide_again(found, "allow", "run", out=lambda line: None) == 0
    assert kept(files) == ["host:cdn.example.net"]


def test_the_blocked_lists_net_allow_then_ask_again_keeps_the_release(files, monkeypatch):
    """r1 M2: the app's Blocked list allows a destination with net allow, then asks again (no remembered deny left):
    the ask-again takes back only what the question's own answer kept, never what net allow gave."""
    approvals = load("approvals")
    ident = files.ask()
    (files.run / "approvals" / f"{ident}.done").write_text(json.dumps(
        {"id": ident, "decision": "deny", "scope": "once", "reason": "nobody answered in time"}))
    net = approvals.net()
    args = types.SimpleNamespace(allow_tcp=[ADDRESS], allow=[], nameserver=[], dns=False)
    net.keep_module().note_released(files.record, net.released_now(args, [], [], [], []))
    monkeypatch.setattr(net, "ask", lambda directory, request, **kw: {})
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    approvals.redecide(ident, "forget", runs=runs, out=lambda line: None)
    assert kept(files) == [ITEM_ID]


def test_a_full_disk_says_the_answer_was_not_kept_and_leaves_no_temporary_file(files, monkeypatch):
    """r1 L1/L3: the answer holds for the run; that it is not kept for the next start is said, never silent."""
    approvals = load("approvals")
    keep = approvals.net().keep_module()
    real = keep.os.replace

    def full(source, target, *a, **k):
        if "released-for-run" in str(target):
            raise OSError(28, "No space left on device")
        return real(source, target, *a, **k)
    monkeypatch.setattr(keep.os, "replace", full)
    ident = files.ask()
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    lines = []
    approvals.answer(ident, "allow", "run", runs=runs, out=lines.append, wait=5.0)
    assert "not kept for this session's next start" in "\n".join(lines)
    assert not list(files.session.glob(".released-for-run.json.[0-9]*"))


def kept_two(files):
    approvals = load("approvals")
    approvals.keep_for_resume(files.record, {"kind": "dns", "name": "a.example.org"}, {"scope": "run"})
    approvals.keep_for_resume(files.record, {"kind": "dns", "name": "b.example.org"}, {"scope": "run"})


@pytest.mark.parametrize("choice", [False, ["host:a.example.org"]])
def test_no_or_choose_at_a_resume_keeps_what_was_not_offered_this_time(files, monkeypatch, choice):
    """r1 L4: an item this resume could not offer (blocked, the policy, a strict mode) is never forgotten by the
    answer to the items that were offered."""
    keep = load("keep")
    kept_two(files)
    load("approvals").remember(str(files.host.workspace), host="b.example.org", blocked=True)
    keep.again_at_resume(KEY, files.data, "web", choice=choice, out=lambda line: None)
    assert "host:b.example.org" in kept(files)


def test_deny_for_the_run_of_an_always_answer_says_the_project_still_remembers_it(files, monkeypatch):
    """r1 L5: approvals deny ID on a question answered "always" holds for this run only: said, with how to forget."""
    approvals = load("approvals")
    ident = files.ask()
    (files.run / "approvals" / f"{ident}.done").write_text(json.dumps(
        {"id": ident, "decision": "allow", "scope": "always", "reason": "answered"}))
    monkeypatch.setattr(approvals.net(), "ask", lambda directory, request, **kw: {})
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    lines = []
    approvals.redecide(ident, "deny", runs=runs, out=lines.append)
    said = "\n".join(lines)
    assert "still allowed always for this project" in said and f"approvals forget" in said and ADDRESS in said.split("still")[1]


def test_allow_the_name_for_the_run_comes_back_as_the_name_never_as_its_address(files, monkeypatch):
    """r5 M1: a connection allowed by its name ("Allow the name for this run") was read back at every end of the
    session as --allow-tcp ADDRESS:443 - never allowed by the human - and a revoke of the name did not stop it."""
    ident = files.ask()
    done = {"id": ident, "decision": "allow", "scope": "run", "name": "api.example.org", "reason": "answered"}
    (files.run / "approvals" / f"{ident}.done").write_text(json.dumps(done))
    load("approvals").keep_for_resume(files.record, {"kind": "connect", "destination": ADDRESS}, done)
    sbx = Path(files.record["session_dir"])
    sbx.mkdir(parents=True, exist_ok=True)
    (sbx / "hosts").write_text("127.0.0.1 localhost\n")
    load("net").update_hosts({**files.record, "directory": str(files.run)}, {"api.example.org": ["93.184.216.34"]})
    assert kept(files) == ["host:api.example.org"]
    load("keep").remember_left(files.run)
    assert ITEM_ID not in kept(files), "the address was opened for that name only"
    net_revoke(files, monkeypatch, "--allow-host", "api.example.org")
    load("keep").remember_left(files.run)
    assert kept(files) == []


def test_an_allow_the_sandbox_refused_late_is_not_kept_for_the_next_start(files):
    """r5 L2: the supervisor answered after the answer's wait (a busy Mac VM): said as not confirmed yet, and taken
    out of what the session keeps once the sandbox's late .done says it could not be applied."""
    approvals = load("approvals")
    files.stop.set()
    files.thread.join()
    ident = files.ask()
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    lines = []
    approvals.answer(ident, "allow", "run", runs=runs, out=lines.append, wait=0.5)
    assert "not confirmed" in "\n".join(lines)
    (files.run / "approvals" / f"{ident}.done").write_text(json.dumps(
        {"id": ident, "decision": "deny", "scope": "once", "reason": "could not be applied: the network is cut"}))
    launcher = load("agent_sandbox")
    a = types.SimpleNamespace(mcp_socket_dir=None, probe=False, control_dir=str(files.run), tmux_socket_dir=None)
    launcher.keep_at_end(a, 0)
    assert kept(files) == []


def test_allow_always_after_block_always_takes_the_block_away(files, monkeypatch):
    """r5 L1: "Allow always" on a refused connection (decide_again: net allow --keep) left its "Block always" in
    approved.json: the Remembered list said blocked while every start opened it."""
    approvals = load("approvals")
    ident = files.ask()
    (files.run / "approvals" / f"{ident}.done").write_text(json.dumps(
        {"id": ident, "decision": "deny", "scope": "run", "reason": "answered"}))
    approvals.remember(str(files.host.workspace), tcp=ADDRESS, blocked=True)
    loaded = approvals.net()
    monkeypatch.setattr(loaded, "main", lambda words, **kw: 0)
    monkeypatch.setattr(loaded, "ask", lambda directory, request, **kw: {})
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    assert approvals.decide_again(approvals.answered_question(ident, runs), "allow", "always",
                                  out=lambda line: None) == 0
    assert approvals.blocked_for(str(files.host.workspace))["tcp"] == []


def test_allow_for_the_run_on_the_list_keeps_the_address_it_opened_not_an_earlier_name(files, monkeypatch):
    """r2 L1: an earlier "Allow the name once", then "Allow for the run" on the answered list: the run opened the
    address - kept for the next start as that, never as --allow-host NAME."""
    approvals = load("approvals")
    ident = files.ask()
    (files.run / "approvals" / f"{ident}.done").write_text(json.dumps(
        {"id": ident, "decision": "allow", "scope": "once", "name": "api.example.org", "reason": "answered"}))
    monkeypatch.setattr(approvals.net(), "ask", lambda directory, request, **kw: {})
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    approvals.redecide(ident, "allow", runs=runs, out=lambda line: None)
    assert kept(files) == [ITEM_ID]


def test_a_name_released_again_from_an_approval_is_resolved_public_only_and_never_followed(files, monkeypatch):
    """r4 M2: an answered lookup kept for the run came back at the resume as a plain --allow-host NAME: resolved
    without the public filter (the agent rebinds it to the LAN or the metadata service meanwhile) and followed as a
    name you gave. The start gets it as a remembered approval's name."""
    approvals, keep = load("approvals"), load("keep")
    approvals.keep_for_resume(files.record, {"kind": "dns", "name": "cdn.attacker.example"}, {"scope": "run"})
    data = dict(files.data)
    words = keep.again_at_resume(KEY, data, "web", choice=True, out=lambda line: None)
    assert words == ["--allow-host", "cdn.attacker.example"] and data["again_approved"] == ["cdn.attacker.example"]
    launcher = load("agent_sandbox")
    a = launcher.parse_args(["claude", *words])
    a.start_tokens = list(words)
    monkeypatch.setenv(launcher.AGAIN_APPROVED_ENV, json.dumps(data["again_approved"]))
    assert launcher.again_approved(a) == ["cdn.attacker.example"]
    assert "cdn.attacker.example" in a.remembered_hosts, "resolved by remembered_pins: public addresses only"
    assert "cdn.attacker.example" not in launcher.follow_config(a)["explicit"]
    pins, notes = launcher.remembered_pins(a, ["cdn.attacker.example"],
                                           lambda names: {n: ["192.168.1.1"] for n in names})
    assert not pins.get("cdn.attacker.example")


def test_a_release_from_a_question_is_kept_with_its_approval_origin(files):
    net = load("net")
    args = types.SimpleNamespace(allow_tcp=[], allow=[], nameserver=[], dns=False, public_only=True)
    items = net.released_now(args, ["cdn.attacker.example"], [], [], [])
    assert items[0]["source"] == "approval" and items[0]["scope"] == "run"
    assert load("keep").note_released(files.record, items)[0]["source"] == "approval"


def test_what_a_resume_released_again_is_named_so_where_it_is_listed(files, monkeypatch):
    """r5 M2: a target released again at the resume was listed as one of the start's own options, and the app's
    Remove at the next start… sent the human to the options, where it is not (it is in what the last run released).
    The start hands the words over (sessions.launch_env) and names their source "again" in what it reaches."""
    sessions, launcher = load("sessions"), load("agent_sandbox")
    words = ["--allow-tcp", "93.184.216.34:8443"]
    env = sessions.launch_env(files.run, "rebirth", {"again_approved": ["cdn.example.net"]}, words)
    assert json.loads(env["SANDBOX_AI_AGAIN_WORDS"]) == words
    assert json.loads(env["SANDBOX_AI_AGAIN_APPROVED"]) == ["cdn.example.net"]
    assert "SANDBOX_AI_AGAIN_WORDS" not in sessions.launch_env(files.run, "rebirth", {}, [])
    a = launcher.parse_args(["claude", *words])
    a.start_tokens = list(words)
    monkeypatch.setenv("SANDBOX_AI_AGAIN_WORDS", env["SANDBOX_AI_AGAIN_WORDS"])
    launcher.again_released(a)
    tcp = [entry for entry in launcher.reach(a) if entry["kind"] == "tcp"]
    assert tcp and tcp[0]["source"] == "again", tcp
    assert "resume" in launcher.REACH_SOURCES["again"]


def test_a_domain_kept_always_from_a_question_is_resolved_public_only_at_every_later_start(files):
    """r4 M3: "Allow the domain" always kept --allow-domain D in the project file, which every later start resolved as
    a typed option - its apex pinned to whatever the agent's DNS said (the LAN, the metadata service) and followed as
    a name you gave. The start takes the apex of a domain kept from a question as an approval's name."""
    approvals = load("approvals")
    approvals.remember_domain(files.record["workspace"], "attacker.example", details={"question": "q1"})
    launcher = load("agent_sandbox")
    a = launcher.parse_args(["claude", "--allow-domain", "attacker.example", "--workspace", files.record["workspace"]])
    a.start_tokens = []
    a.project_document = {"options": ["--allow-domain", "attacker.example"]}
    assert launcher.kept_domain_apexes(a) == ["attacker.example"]
    assert "attacker.example" in a.remembered_hosts, "resolved by remembered_pins: public addresses only"
    assert "attacker.example" not in launcher.follow_config(a)["explicit"]
    assert {e["source"] for e in launcher.reach(a) if e.get("what") == "attacker.example"} <= {"project"}
    pins, notes = launcher.remembered_pins(a, ["attacker.example"],
                                           lambda names: {n: ["169.254.169.254", "192.168.1.1"] for n in names})
    assert not pins.get("attacker.example")
    # Typed at this start by the human himself: his own name, left as it is.
    b = launcher.parse_args(["claude", "--allow-domain", "attacker.example", "--workspace", files.record["workspace"]])
    b.start_tokens = ["--allow-domain", "attacker.example"]
    b.project_document = {"options": []}
    assert launcher.kept_domain_apexes(b) == []
    assert "attacker.example" in launcher.follow_config(b)["explicit"]
