"""A push with privacy warnings, "Allow always" (user, 2026-12-02: a sandbox that pushes to a certain Git is always
approved): the human's "always" is limited to the REPOSITORY pushed to (its normalized URL, never the host) and to
exactly the warning RULES the question showed; a later push to that repository whose warnings are all among them passes
without a question, a push with a new kind of warning asks again (and says which are new), another repository asks. A
blocking finding is never covered, the secret guard, the Git logins and every other check stay. Stored per project in
approved.json "push_warnings": ["push:RULE@https://host/path", ...], as "privacy_warnings" is.

Every rule, host and text here is invented.
"""
import json
import os
from pathlib import Path
import sys
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_publish_check as pc  # noqa: E402
import test_privacy as tpv  # noqa: E402
from test_privacy_writes import host, launcher, pushes  # noqa: E402,F401  (fixtures)
from test_proxy import pki  # noqa: E402,F401  (fixture)
from runtime_source import runtime_source  # noqa: E402
from launcher_source import launcher_source  # noqa: E402

rt, approvals = pc.rt, pc.approvals
pytestmark = pc.pytestmark
tp = pc.tp

LOGIN = "https://" + "bob:" + "secret99" + "@db.example/x"  # a login in a URL: the check's password-in-url
REPO = "https://git.example.org/team/app"
ENTRY = f"push:password-in-url@{REPO}"
TWO = [f"push:hidden-unicode@{REPO}", ENTRY]


# --- the repository: one normalized URL ---------------------------------------------------------------------------------

def test_the_repository_is_scheme_host_port_and_path_without_credentials_dot_git_or_a_slash():
    same = ("https://git.example.org/team/app", "https://GIT.Example.ORG/team/app.git", "https://git.example.org/team/app/",
            "https://git.example.org/team/app.git/", "https://user:pw@git.example.org/team/app",
            "HTTPS://token@git.example.org:443/team/app.git", "https://git.example.org./team/app")
    for url in same:
        assert rt.push_repository(url) == REPO, url
    assert rt.push_repository("http://git.example.org:80/team/app") == "http://git.example.org/team/app"
    assert rt.push_repository("https://git.example.org:8443/team/app") == "https://git.example.org:8443/team/app"
    assert rt.push_repository("ssh://git@git.example.org/team/app.git") == "ssh://git.example.org/team/app"
    assert rt.push_repository("https://[2001:db8::1]/team/app") == "https://[2001:db8::1]/team/app"
    # another host, another path, another scheme or port, another case of the path: another repository
    others = ("https://git.example.com/team/app", "https://git.example.org/team/app2", "https://git.example.org/team",
              "https://git.example.org/other/app", "http://git.example.org/team/app", "https://git.example.org:8443/team/app",
              "https://git.example.org/Team/app", "https://sub.git.example.org/team/app")
    assert len({rt.push_repository(url) for url in others} | {REPO}) == len(others) + 1


def test_a_url_that_cannot_be_named_exactly_has_no_repository():
    for url in ("https://git.example.org", "https://git.example.org/", "https://git.example.org/a/../b",
                "https://git.example.org/a/./b", "https://git.example.org/a//b", "https://git.example.org/a/b?x=1",
                "https://git.example.org/a/b#f", "https://git.example.org/a b", "https://git.example.org/a\\b",
                "https://git.example.org\\@evil.example/a/b", "ftp://git.example.org/a/b", "file:///a/b", "",
                "https://git.example.org:99999/a/b", "https://gït.example.org/a/b", "https://git.example.org/a/b\n",
                "https://git.example.org/ä/b", "https://*.example.org/a/b", "https:///a/b", None, 7):
        assert rt.push_repository(url) is None, url


def test_the_entry_names_one_rule_and_one_repository():
    assert rt.push_entry("password-in-url", "https://u:p@Git.Example.org/team/app.git") == ENTRY
    assert rt.push_entry("host-trusted-file", REPO) == f"push:host-trusted-file@{REPO}"
    for rule in ("two words", "a@b", "", "x" * 121, "-x", None):
        assert rt.push_entry(rule, REPO) is None, rule
    assert rt.push_entry("x", "https://git.example.org") is None
    assert rt.PUSH_ENTRY.fullmatch(ENTRY)
    for bad in ("push:x@https://git.example.org", "push:x@https://git.example.org/a b", "push:x@ftp://h/a",
                "push:x@https://h/a/../b", "push:x@https://H/a", "push: x@https://h/a", "push:@https://h/a",
                "push:x@https://h/a?b", "privacy:x@h", "push:x@https://user@h/a", "push:x@@https://h/a"):
        assert not rt.PUSH_ENTRY.fullmatch(bad), bad


# --- the broker: the question, what it covers ---------------------------------------------------------------------------

def details(*ids, url=f"{REPO}.git", message="warnings"):
    remember = [rt.push_entry(i, url) for i in ids]
    return {"url": url, "refs": ["refs/heads/main"], "message": message, "category": "pushes",
            "push": {"repository": rt.push_repository(url), "ids": list(ids), "remember": remember}}


def test_a_push_whose_warnings_are_all_allowed_always_passes_without_a_question(tmp_path):
    broker = rt.ApprovalBroker(tmp_path / "approvals", None, timeout=1, poll=0.01,
                               push_allowed=[*TWO, "not an entry", "push:x@https://git.example.org/a b", 7, None])
    assert broker.push_allowed == set(TWO)
    for ids in (("password-in-url",), ("hidden-unicode", "password-in-url")):
        # (the URL as the agent writes it: another case, .git, a login in it: the same repository)
        again = details(*ids, url="https://me:pw@GIT.example.org/team/app.git/")
        assert broker.ask("push", again) == {"decision": "allow", "scope": "run", "reason": rt.PUSH_ALWAYS_REASON}
    assert list((tmp_path / "approvals").iterdir()) == []  # no question was filed


def test_a_remembered_push_is_taken_back_by_a_deny_of_it_and_by_a_stricter_mode(tmp_path):
    """Review 2026-12-02 (r1-1): the project's always held over the human's "deny" of that very push for the run, and
    after a switch to a mode that allows nothing always (paranoid: forget_allowed) - the push still passed unasked."""
    broker = rt.ApprovalBroker(tmp_path / "approvals", None, timeout=0.2, poll=0.01, push_allowed=[ENTRY],
                               privacy_allowed=[], max_scope="always")
    asked = details("password-in-url")
    assert broker.ask("push", asked)["reason"] == rt.PUSH_ALWAYS_REASON
    broker.decided[broker.key("push", asked)] = {"decision": "deny", "scope": "run", "reason": "answered"}
    assert broker.ask("push", asked)["decision"] == "deny"
    other = details("password-in-url", message="another push")  # (another push of the run: the project's always)
    assert broker.ask("push", other)["reason"] == rt.PUSH_ALWAYS_REASON
    broker.max_scope = "run"  # (a switch to high: nothing always while it holds)
    assert broker.ask("push", other, wait=False) is None  # (asked: filed as a question)
    broker.max_scope = "once"
    assert broker.forget_allowed() >= 1 and broker.push_allowed == set()
    broker.max_scope = "always"
    assert broker.ask("push", details("password-in-url", message="third"), wait=False) is None


def test_a_new_kind_of_warning_another_repository_or_none_named_asks(tmp_path):
    broker = rt.ApprovalBroker(tmp_path / "approvals", None, timeout=1, poll=0.01, push_allowed=TWO)
    asked = {"new warning": details("password-in-url", "host-trusted-file"),
             "another repository": details("password-in-url", url="https://git.example.org/team/other.git"),
             "another host": details("password-in-url", url="https://git.example.com/team/app.git"),
             "no rule named": {**details(), "push": None}, "nothing remembered": {**details("x"), "push": {
                 "repository": REPO, "ids": ["x"]}},
             "a rule that is no name": {**details("a b"), "push": {"repository": REPO, "ids": ["a b"],
                                                                      "remember": [f"push:a b@{REPO}"]}},
             "an entry of another kind": {**details("x"), "push": {"remember": [f"privacy:x@git.example.org"]}}}
    for number, (what, question) in enumerate(asked.items()):
        question = {**question, "message": f"warnings {number}"}  # (the same message and URL are one question)
        assert broker.ask("push", question)["reason"] == rt.NOT_ANSWERED, what
    filed = sorted((tmp_path / "approvals").glob("*.json"))
    assert len(filed) == len(asked)
    first = json.loads(filed[0].read_text())
    # the question names what the answer would not cover: the new warning, and what is allowed already
    new = [json.loads(path.read_text()) for path in filed if (json.loads(path.read_text()).get("push") or {}).get("new")]
    assert [q["push"]["new"] for q in new] == [["host-trusted-file"]]
    assert first["kind"] == "push"


def test_a_question_without_any_remembered_warning_has_no_new_list(tmp_path):
    broker = rt.ApprovalBroker(tmp_path / "approvals", None, timeout=1, poll=0.01)
    assert broker.ask("push", details("password-in-url"))["reason"] == rt.NOT_ANSWERED
    question, = [json.loads(p.read_text()) for p in (tmp_path / "approvals").glob("*.json")]
    assert "new" not in question["push"]


def test_the_answer_of_the_human_covers_the_run_and_the_next_pushes_of_it_at_once(tmp_path):
    """The host answers "always" as "run" and marks it remembered (approvals.answer): the broker then holds the
    repository's warnings allowed for the rest of this run too - a push with fewer warnings, or the same ones in
    other commits, is not asked about again - only where the administrator's policy and the mode allow always."""
    directory = tmp_path / "approvals"
    broker = rt.ApprovalBroker(directory, None, timeout=5, poll=0.01)
    result = {}
    thread = threading.Thread(target=lambda: result.update(broker.ask(
        "push", details("password-in-url", "hidden-unicode", message="first"))))
    thread.start()
    deadline = time.monotonic() + 5
    while not list(directory.glob("*.json")) and time.monotonic() < deadline:
        time.sleep(0.01)
    ident = next(directory.glob("*.json")).stem
    (directory / f"{ident}.answer").write_text(json.dumps({"decision": "allow", "scope": "run", "remembered": True}))
    thread.join(10)
    assert result["decision"] == "allow"
    assert broker.push_allowed == {f"push:hidden-unicode@{REPO}", ENTRY}
    # another push (other message) with one of the two: passes now
    assert broker.ask("push", details("hidden-unicode", message="second"))["reason"] == rt.PUSH_ALWAYS_REASON
    # a new kind of warning, or another repository: asked
    assert broker.ask("push", details("host-trusted-file", message="third"))["reason"] == rt.NOT_ANSWERED
    # a plain answer for the run (no mark) covers nothing beyond its own question; a mark capped by the policy none
    for name, scope in (("plain", "run"), ("capped", "run")):
        sub = rt.ApprovalBroker(tmp_path / name, None, timeout=5, poll=0.01, max_scope="run" if name == "capped" else "always")
        out = {}
        thread = threading.Thread(target=lambda: out.update(sub.ask("push", details("password-in-url"))))
        thread.start()
        deadline = time.monotonic() + 5
        while not list((tmp_path / name).glob("*.json")) and time.monotonic() < deadline:
            time.sleep(0.01)
        ident = next((tmp_path / name).glob("*.json")).stem
        (tmp_path / name / f"{ident}.answer").write_text(json.dumps(
            {"decision": "allow", "scope": "run", **({"remembered": True} if name == "capped" else {})}))
        thread.join(10)
        assert out["decision"] == "allow" and sub.push_allowed == set(), name


def test_a_remembered_mark_on_a_deny_or_from_an_automatic_answer_adds_nothing(tmp_path):
    for answer in ({"decision": "deny", "scope": "run", "remembered": True},
                   {"decision": "allow", "scope": "run", "remembered": True, "by": rt.AUTO_BY},
                   {"decision": "allow", "scope": "run", "remembered": "yes"}):
        directory = tmp_path / f"a{len(list(tmp_path.iterdir()))}"
        broker = rt.ApprovalBroker(directory, None, timeout=5, poll=0.01)
        thread = threading.Thread(target=lambda: broker.ask("push", details("password-in-url")))
        thread.start()
        deadline = time.monotonic() + 5
        while not list(directory.glob("*.json")) and time.monotonic() < deadline:
            time.sleep(0.01)
        (directory / f"{next(directory.glob('*.json')).stem}.answer").write_text(json.dumps(answer))
        thread.join(10)
        assert broker.push_allowed == set(), answer


# --- the privacy check names the rules ----------------------------------------------------------------------------------

def test_the_push_verdict_names_the_rules_of_its_warnings(tmp_path):
    repo, (first,) = tpv.repo_with_commits(tmp_path, ("notes.txt", f"see {LOGIN}\n"))
    (repo / ".github/workflows").mkdir(parents=True)
    (repo / ".github/workflows/ci.yml").write_text("name: ci\n")
    tpv.git(repo, "add", ".")
    tpv.git(repo, "commit", "-q", "-m", "ci")
    second = tpv.git(repo, "rev-parse", "HEAD").stdout.strip()
    zero = "0" * 40
    verdict = tpv.p.push_verdict(tpv.config_for(repo, "always"), {
        "url": "https://git.example.org/team/app.git", "commands": [[zero, second, "refs/heads/main"]]})
    assert verdict["ok"] and verdict["warnings"] is True
    assert verdict["rules"] == ["host-trusted-file", "password-in-url"]
    (tmp_path / "x").mkdir()
    clean_repo, (clean,) = tpv.repo_with_commits(tmp_path / "x", ("a.txt", "fine\n"))
    verdict = tpv.p.push_verdict(tpv.config_for(clean_repo, "always"), {
        "url": "https://git.example.org/team/app.git", "commands": [[zero, clean, "refs/heads/main"]]})
    assert verdict["ok"] and not verdict["warnings"] and "rules" not in verdict
    # a blocking finding names no rules for a question: it is refused, never asked
    secret = "ghp_" + "a1B2c3D4e5" * 3 + "a1B2c3"
    (tmp_path / "y").mkdir()
    bad, (bad_id,) = tpv.repo_with_commits(tmp_path / "y", ("k.txt", f"token {secret}\n"))
    verdict = tpv.p.push_verdict(tpv.config_for(bad, "always"), {
        "url": "https://git.example.org/team/app.git", "commands": [[zero, bad_id, "refs/heads/main"]]})
    assert not verdict["ok"] and verdict.get("blocking") and "rules" not in verdict


# --- the proxy: a real push, a real checker, the broker's decisions --------------------------------------------------------

WARNING = f"contact: {LOGIN}\n"  # password-in-url (a warning)


def broker_for(tmp_path, allowed=(), timeout=1):
    return rt.ApprovalBroker(tmp_path / "approvals", None, timeout=timeout, poll=0.01, push_allowed=allowed)


def wired(p, broker):
    """The proxy's asker is the broker; the list it returns holds the questions the broker really asked (what it passed
    by an allowed-always entry is none)."""
    questions = []

    def ask(kind, details):
        answer = broker.ask(kind, details)
        if answer.get("reason") != rt.PUSH_ALWAYS_REASON:
            questions.append((kind, details))
        return answer
    p.proxy.server.asker = ask
    return questions


def filed(tmp_path):
    """The questions the broker wrote for the human, oldest first."""
    return [json.loads(path.read_text()) for path in sorted((tmp_path / "approvals").glob("*.json"),
                                                            key=lambda path: int(path.stem.rsplit("-", 1)[1]))]


def test_a_real_push_to_a_remembered_repository_passes_and_everything_else_stays(pushes, tmp_path):
    p = pushes.start()
    broker = broker_for(tmp_path)
    questions = wired(p, broker)
    # 0. nothing is remembered: the warning is asked (nobody answers: refused), the question carries what it binds to
    p.commit(WARNING)
    done = p.push()
    assert done.returncode != 0 and "was not approved" in done.stderr
    (kind, first), = questions
    push = first["push"]
    assert kind == "push" and push["ids"] == ["password-in-url"] and push["repository"].endswith("/repo")
    # (its port: the server's, not the scheme's own - a push to :8443 was remembered as the repository on 443, review
    # 2026-12-02 r1-2)
    port = int(push["repository"].split("://", 1)[1].split("/", 1)[0].rsplit(":", 1)[1])
    assert port not in (80, 443) and first["url"].startswith(f"http://127.0.0.1:{port}/")
    assert push["remember"] == [f"push:password-in-url@{push['repository']}"] and "new" not in push
    assert rt.push_repository(first["url"]) == push["repository"]
    allowed = push["remember"][0]
    # 1. the human answered "always" (the project remembers it): the same warning to the same repository, no question
    broker.push_allowed.add(allowed)
    questions.clear()
    p.commit(WARNING + "second commit\n")
    done = p.push()
    assert done.returncode == 0, [q[1].get("push") for q in questions]
    assert questions == []
    # 2. a new kind of warning in the push: asked, and the question names it
    p.commit(f"contact: {LOGIN.replace('bob', 'alice')}\nan invisible\u200bmark\n")  # (password-in-url, hidden-unicode)
    done = p.push()
    assert done.returncode != 0 and "was not approved" in done.stderr
    assert len(questions) == 1
    second = filed(tmp_path)[-1]
    assert second["push"]["ids"] == ["hidden-unicode", "password-in-url"] and second["push"]["new"] == ["hidden-unicode"]
    assert second["push"]["remember"] == [f"push:hidden-unicode@{push['repository']}", allowed]
    assert "(new warnings, not covered by what is allowed always for this repository: hidden-unicode)" in \
        approvals.describe(second)
    # 3. a blocking finding to the very same repository: refused by the privacy check, never asked
    questions.clear()
    p.commit("ship orca-7 now\n" + WARNING)
    done = p.push()
    assert done.returncode != 0 and "[codename-orca]" in done.stderr and questions == []


def test_a_real_push_to_another_repository_asks_even_with_the_same_warning(pushes, tmp_path):
    p = pushes.start()
    broker = broker_for(tmp_path, ["push:password-in-url@http://127.0.0.1:9/other"])
    questions = wired(p, broker)
    p.commit(WARNING)
    assert p.push().returncode != 0
    assert len(questions) == 1


def test_decide_pushes_still_decides_first(pushes, tmp_path):
    """--decide pushes=deny refuses a push with warnings without a question: also one the project allowed always."""
    p = pushes.start()
    broker = broker_for(tmp_path)
    questions = wired(p, broker)
    p.commit(WARNING)
    assert p.push().returncode != 0
    broker.push_allowed.add(questions[0][1]["push"]["remember"][0])
    questions.clear()
    rt.write_decisions(p.proxy.server.run_dir, {"pushes": "deny"})
    p.commit(WARNING + "again\n")
    done = p.push()
    assert done.returncode != 0 and "refused without a question" in done.stderr and questions == []
    rt.write_decisions(p.proxy.server.run_dir, {"pushes": "ask"})
    p.commit(WARNING + "once more\n")
    assert p.push().returncode == 0 and questions == []


# --- the host: choices, the answer, remembering, listing, forgetting ----------------------------------------------------

@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    directory = tmp_path / "runs" / "claude-1"
    (directory / "approvals").mkdir(parents=True)
    (tmp_path / "app").mkdir()
    return {"claude-1": {"run": "claude-1", "directory": str(directory), "session_dir": str(tmp_path),
                         "workspace": str(tmp_path / "app"), "pid": os.getpid()}}


def question(run, ident, ids=("password-in-url",), url=f"{REPO}.git", remember=True, **more):
    directory = Path(run["claude-1"]["directory"]) / "approvals"
    push = {"repository": rt.push_repository(url), "ids": list(ids),
            **({"remember": [rt.push_entry(i, url) for i in ids]} if remember else {}), **more}
    (directory / f"{ident}.json").write_text(json.dumps({
        "id": ident, "time": "now", "kind": "push", "url": url, "refs": ["refs/heads/main"], "category": "pushes",
        "message": "app/notes.txt [password-in-url] warn: user and password in a URL", "push": push}))
    return json.loads((directory / f"{ident}.json").read_text())


def supervisor(run):
    """The sandbox's side: each answer applied (its .done)."""
    directory, stop = Path(run["claude-1"]["directory"]) / "approvals", threading.Event()

    def loop():
        while not stop.wait(0.02):
            for path in directory.glob("*.answer"):
                done = path.with_suffix(".done")
                if not done.exists():
                    done.write_text(path.read_text())
    threading.Thread(target=loop, daemon=True).start()
    return stop


def offered(asked, record=None, widest="always"):
    return {(c["decision"], c["scope"]): c for c in approvals.choices(asked, record, widest=widest)}


def test_allow_always_is_offered_for_a_push_and_says_what_it_remembers(run):
    asked = question(run, "1-1-1", ids=("hidden-unicode", "password-in-url"))
    found = offered(asked)
    always = found[("allow", "always")]
    assert always["enabled"] and always["reason"] == "remembers"
    assert f"push:hidden-unicode@{REPO}" in always["why"] and f"push:password-in-url@{REPO}" in always["why"]
    assert "this repository" in always["why"] and "these warnings" in always["why"] and "every later" in always["why"]
    assert [k for k, c in found.items() if c["enabled"]] == [("allow", "once"), ("allow", "run"),
                                                             ("allow", "always"), ("deny", "run")]
    # the line says what an answer covers
    assert approvals.widest_answer(asked, {}, "always") == "always"
    assert approvals.describe(asked).startswith("push refs/heads/main to ")


def test_always_is_capped_by_the_policy_and_the_mode_and_left_out_where_no_entry_can_be_named(run):
    asked = question(run, "1-1-2")
    for widest, why in (("run", "policy"), ("once", "policy")):
        off = offered(asked, widest=widest)[("allow", "always")]
        assert not off["enabled"] and off["reason"] == why
    mode = {"mode": {"name": "high", "approval_scope": "run"}}
    off = offered(asked, mode)[("allow", "always")]
    assert not off["enabled"] and off["reason"] == "mode" and "high" in off["why"]
    assert approvals.widest_answer(asked, mode, "always") == "run"
    assert approvals.widest_answer(asked, {}, "run") == "run"
    # the checker named no rule (an older one), or none can be named: for the run at most, as before
    for plain in (question(run, "1-1-3", remember=False), question(run, "1-1-4", ids=("a b",)),
                  {**question(run, "1-1-5"), "push": None}, {"kind": "push", "url": REPO}):
        off = offered(plain)[("allow", "always")]
        assert not off["enabled"] and off["reason"] == "push", plain
        assert approvals.widest_answer(plain, {}, "always") == "run"


def test_a_hostile_question_entry_is_not_remembered(run):
    for hostile in ([f"push:x@{REPO}", "privacy:x@git.example.org"], ["push:x@https://other.example/a/b"], "push:x@" + REPO,
                    [f"push:{'x' * 130}@{REPO}"], [f"push:x@{REPO}\n"], [], [7]):
        asked = {**question(run, "1-1-6"), "push": {"repository": REPO, "ids": ["x"], "remember": hostile}}
        assert approvals.push_entries(asked) == [], hostile
        assert not offered(asked)[("allow", "always")]["enabled"], hostile


def test_allow_always_remembers_the_rules_to_the_repository_and_forget_takes_it_back(run, tmp_path):
    stop = supervisor(run)
    try:
        asked = question(run, "1-1-7", ids=("hidden-unicode", "password-in-url"))
        lines = []
        reply = approvals.answer("1-1-7", "allow", "always", runs=run, out=lines.append)
        assert reply["scope"] == "run" and reply["remembered"] is True  # this run: for the run, marked; later: remembered
        assert approvals.push_for(tmp_path / "app") == [f"push:hidden-unicode@{REPO}", ENTRY]
        assert "remembered for this project" in lines[0] and ENTRY in lines[0], lines
        project = str((tmp_path / "app").resolve())
        known = approvals.remembered()[project]
        assert known["push_warnings"] == [f"push:hidden-unicode@{REPO}", ENTRY]
        assert known["details"][f"push_warnings:{ENTRY}"]["question"] == "1-1-7"
        listed = []
        assert approvals.main(["remembered"], out=listed.append) == 0
        # (a table, its last column wrapped at the width, since the CLI tables of 0.2.91: read with its blanks joined)
        assert f"allow {ENTRY} push to a repository with a privacy warning; added" in " ".join(" ".join(listed).split()), \
            listed
        assert approvals.main(["forget", project, ENTRY], out=listed.append) == 0
        assert approvals.push_for(tmp_path / "app") == [f"push:hidden-unicode@{REPO}"]
        assert approvals.forget(project, f"push:hidden-unicode@{REPO}")
        assert approvals.push_for(tmp_path / "app") == [] and approvals.remembered() == {}
    finally:
        stop.set()


def test_an_always_without_a_workspace_or_an_entry_stays_for_the_run(run, tmp_path):
    stop = supervisor(run)
    try:
        question(run, "1-1-8", remember=False)
        lines = []
        reply = approvals.answer("1-1-8", "allow", "always", runs=run, out=lines.append)
        assert reply["scope"] == "run" and "remembered" not in reply
        assert "pushes are approved at most for the run" in lines[0] or "cannot be remembered" in lines[0], lines
        assert approvals.push_for(tmp_path / "app") == []
        # a once and a for-the-run answer remember nothing and carry no mark
        for ident, scope in (("1-1-9", "once"), ("1-1-10", "run")):
            question(run, ident)
            assert "remembered" not in approvals.answer(ident, "allow", scope, runs=run, out=lines.append)
        question(run, "1-1-11")
        assert "remembered" not in approvals.answer("1-1-11", "deny", "run", runs=run, out=lines.append)
        assert approvals.push_for(tmp_path / "app") == []
        # the security mode of the run approves at most for the run: never remembered
        record = run["claude-1"]
        record["mode"] = {"name": "high", "approval_scope": "run"}
        question(run, "1-1-12")
        reply = approvals.answer("1-1-12", "allow", "always", runs=run, out=lines.append)
        assert reply["scope"] == "run" and "remembered" not in reply and approvals.push_for(tmp_path / "app") == []
    finally:
        stop.set()


def test_the_store_keeps_only_valid_entries_and_a_hostile_file_is_ignored(run, tmp_path):
    work = tmp_path / "app"
    approvals.remember(work, push=[ENTRY], details={"question": "1-1-1"})
    approvals.remember(work, push=ENTRY)  # (twice: once)
    assert approvals.push_for(work) == [ENTRY]
    for bad in ([], ["push:a b@https://h.example/a"], ["push:x@https://h.example"], [ENTRY, "privacy:x@h.example"],
                "not an entry", [7]):
        with pytest.raises(ValueError):
            approvals.remember(work, push=bad)
    with pytest.raises(ValueError):
        approvals.remember(work, push=[ENTRY], blocked=True)
    store = tmp_path / "config/sandbox-ai/approved.json"
    key = str(work.resolve())
    for shape in ("x", 7, None, {"a": 1}, [ENTRY, 7, None, "push:x@https://h.example/a b", "https://x/y", "push:x@@https://h/a",
                                          f"push:y@{REPO}\n", "push:x@https://user:pw@h.example/a/b"]):
        store.write_text(json.dumps({key: {"hosts": [], "tcp": [], "push_warnings": shape}}))
        found = approvals.push_for(work)
        assert found == ([ENTRY] if isinstance(shape, list) else []), shape
    store.write_text(json.dumps({key: "push_warnings"}))
    assert approvals.push_for(work) == []
    store.write_text("[1, 2]")
    assert approvals.push_for(work) == []
    store.write_text('{"' + key + '": {"push_warnings": ' + "[" * 5000 + "]" * 5000 + "}}")
    assert approvals.push_for(work) == []
    # another project has none
    store.write_text(json.dumps({key: {"hosts": [], "tcp": [], "push_warnings": [ENTRY]}}))
    assert approvals.push_for(tmp_path / "other") == [] and approvals.push_for(work) == [ENTRY]


def test_a_remembered_push_is_listed_as_json_with_its_details(run, tmp_path):
    approvals.remember(tmp_path / "app", push=[ENTRY], details={"question": "1-1-1", "kind": "push"})
    lines = []
    assert approvals.main(["remembered", "--json"], out=lines.append) == 0
    found = json.loads("\n".join(lines))
    assert found[str((tmp_path / "app").resolve())]["push_warnings"] == [ENTRY]


# --- the start: what is remembered reaches the supervisor ------------------------------------------------------------------

def test_what_is_allowed_always_for_pushes_reaches_the_supervisor(host, tmp_path):
    work = tmp_path / "app"
    work.mkdir()
    loaded = launcher.load_approvals_module()
    loaded.remember(work, push=[ENTRY], details={"question": "1-1-1"})
    a = launcher.parse_args(["claude", "--workspace", str(work)])
    launcher.apply_remembered_approvals(a)
    assert a.push_allowed == [ENTRY]
    assert loaded.push_for(tmp_path / "other") == []


def test_the_source_of_the_supervisor_config_carries_the_entries():
    text = launcher_source()
    assert '"ask_push_allowed": list(getattr(a, "push_allowed", None) or [])' in text
    assert 'push_allowed=cfg.get("ask_push_allowed") or ()' in runtime_source()


def test_the_documentation_and_the_other_front_ends_know_the_entry():
    webui = pc.load("webui_push_always", "webui.py")
    assert webui.REMEMBERED_ENTRY.fullmatch(ENTRY)
    assert webui.REMEMBERED_ENTRY.fullmatch(f"push:hidden-unicode@http://127.0.0.1:8080/repo")
    assert not webui.REMEMBERED_ENTRY.fullmatch("push:x@https://user:pw@h.example/a b")
    assert not webui.REMEMBERED_ENTRY.fullmatch("push:x@ftp://h.example/a")
    assert '["push_warnings", N_("allowed")]' in (pc.ROOT / "sandbox/web/app.js").read_text()
    from backend_source import backend_source
    backend = backend_source()
    assert '("push-warning", "push_warnings")' in backend


def test_a_push_whose_host_header_names_another_site_is_never_remembered_always():
    """Review 2026-12-02 r1-2: a front that routes by the Host header may take a push for the site that header names,
    not the server the proxy verified - its question offers no "always" (pushes to the verified one are remembered)."""
    verdict = {"rules": ["password-in-url"]}
    assert rt.push_details(f"{REPO}.git", verdict)["push"]["remember"] == [ENTRY]
    assert "remember" not in rt.push_details(f"{REPO}.git", verdict, rememberable=False)["push"]
    assert rt.origin_host("Git.Example.org.") == "git.example.org" and rt.origin_host("[::1]:8443") == "::1"


def test_a_push_answered_for_the_run_is_keyed_by_the_checkers_whole_message_digest():
    """Review 2026-12-21 r4 I1: the key of a push answered for the run held 64 bits of the message's digest - an agent
    shaping both pushes could look for a collision (~2^32 work) so that a push with other warnings rode on it."""
    import hashlib
    kind, key = rt.ApprovalBroker.key("push", {"url": "https://git.example/me/repo.git", "message": "warnings"})
    assert key.split()[-1] == hashlib.sha256(b"warnings").hexdigest()
