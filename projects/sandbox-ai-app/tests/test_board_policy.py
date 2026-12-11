"""Whose administrator policy judges a board (the user 2026-12-10: the host's own, switchable, a note where they
differ): the Board and the Start page apply the policy of the host the board starts on, read there by `sandbox-ai
policy show --json`; the setting policy_source "local" keeps this machine's; a note says where the two differ."""
import json
import os

import pytest

from sandbox_ai_app import backend, board as B

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from test_remote_paths import sai  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

MINE = {"version": 1, "allow_hosts": ["example.org"], "forbid": ["--vpn"]}
THEIRS = {"version": 1, "allow_hosts": ["example.org", "example.net"], "backends": ["podman"]}


# -- the pure helpers --

def test_policy_difference_names_the_keys_that_differ():
    assert B.policy_difference(MINE, MINE) == []
    assert B.policy_difference(MINE, THEIRS) == ["allow_hosts", "backends", "forbid"]
    assert B.policy_difference({}, {}) == [] and B.policy_difference(None, {}) == []
    assert B.policy_difference({"version": 1}, {}) == [], "the version is no difference"


def test_policy_difference_ignores_the_order_of_a_list():
    assert B.policy_difference({"forbid": ["--a", "--b"]}, {"forbid": ["--b", "--a"]}) == []


def test_policy_value_text_is_short():
    assert "example.org" in B.policy_value_text(MINE, "allow_hosts")
    assert B.policy_value_text(MINE, "backends")  # (a word for "not set")
    assert len(B.policy_value_text({"forbid": ["--x" * 100]}, "forbid", limit=40)) <= 40


def test_forbidden_of_a_policy():
    assert backend.forbidden_of({"forbid": ["--vpn", "--mode=low"]}) == {"--vpn": {None}, "--mode": {"low"}}
    assert backend.forbidden_of({}) == {} and backend.forbidden_of(None) == {}


# -- the command on the host --

def test_host_policy_is_read_from_the_hosts_own_sandbox_ai(sai, monkeypatch):
    asked = []
    answer = json.dumps({"version": 1, "path": "/etc/sandbox-ai/policy.json", "policy": THEIRS, "error": None})
    monkeypatch.setattr(sai, "host_run", lambda name, *args, **kw: asked.append((name, args)) or (0, answer, ""))
    found = sai.host_policy("lab")
    assert asked == [("lab", ("policy", "show", "--json"))]
    assert found["policy"] == THEIRS and found["error"] is None


def test_host_policy_of_a_refused_policy_file_says_why(sai, monkeypatch):
    answer = json.dumps({"version": 1, "path": "/p", "policy": {}, "error": "Policy /p is not valid JSON"})
    monkeypatch.setattr(sai, "host_run", lambda name, *args, **kw: (1, answer, ""))
    assert "not valid JSON" in sai.host_policy("lab")["error"]


def test_an_older_sandbox_ai_says_to_update_it(sai, monkeypatch):
    monkeypatch.setattr(sai, "host_run", lambda name, *args, **kw: (2, "", "sandbox-ai: unknown command 'policy'; "
                                                                           "see sandbox-ai --help"))
    with pytest.raises(ValueError, match="too old"):
        sai.host_policy("lab")


def test_a_host_that_does_not_answer_is_a_value_error(sai, monkeypatch):
    monkeypatch.setattr(sai, "host_run", lambda name, *args, **kw: (255, "", "ssh: no route"))
    with pytest.raises(ValueError, match="no route"):
        sai.host_policy("lab")


# -- the Board --

class Page:
    """A Board page with the setting the test names, this machine's policy MINE and every background read held
    back: the test answers them (read(host, result, error))."""

    def __init__(self, sai, monkeypatch, source=None):
        from sandbox_ai_app import board_policy
        from sandbox_ai_app.board_view import BoardPage
        self.settings = {"board_grid": 20, **({"policy_source": source} if source else {})}
        self.reads = []
        monkeypatch.setattr(board_policy, "background",
                            lambda function, *a, **k: self.reads.append((a[0] if a else None, k["done"])))
        self.page = BoardPage(sai, lambda *a, **k: None, lambda: self.settings)
        self.page.policy_data = dict(MINE)
        self.page.local_forbidden = backend.forbidden_of(MINE)
        self.host = {"now": "local"}
        monkeypatch.setattr(self.page, "board_host_name", lambda: self.host["now"])
        monkeypatch.setattr(self.page, "host", lambda: self.host["now"])

    def go(self, host):
        self.host["now"] = host
        self.page.host_changed()

    def answer(self, host, policy=None, error=None, broken=None):
        """The read of HOST ends (the oldest one held back for it)."""
        for index, (asked, done) in enumerate(self.reads):
            if asked == host:
                del self.reads[index]
                done({"policy": policy or {}, "error": broken, "path": "/etc/sandbox-ai/policy.json"}
                     if error is None else None, error)
                return
        raise AssertionError(f"{host} was not read: {[asked for asked, _ in self.reads]}")


@pytest.fixture
def board(qapp, sai, monkeypatch):
    made = []

    def make(source=None):
        made.append(Page(sai, monkeypatch, source))
        return made[-1]
    yield make
    for each in made:
        each.page.deleteLater()


def test_a_start_here_is_judged_by_this_machines_policy(board):
    p = board()
    assert p.page.policy() == MINE and p.page.forbidden == {"--vpn": {None}}
    assert p.page.policy_note_text() == ("", "")


def test_another_host_is_judged_by_its_own_policy(board):
    p = board()
    p.go("lab")
    assert p.page.policy() == {}, "lab's policy is not read yet: never this machine's for it"
    p.answer("lab", THEIRS)
    assert p.page.policy() == THEIRS
    assert p.page.forbidden == {}, "lab does not forbid --vpn: the form does not grey it out"
    p.go("local")
    assert p.page.policy() == MINE and p.page.forbidden == {"--vpn": {None}}


def test_an_allow_hosts_error_of_this_machine_does_not_block_a_host_that_allows_it(board):
    p = board()
    page = p.page
    page.board = B.from_argv(page.sai, "claude", ["--allow-host", "example.net"])
    here = [x.text for x in B.policy_problems(page.board, {"--allow-host": ["example.net"]}, MINE)]
    assert any("allow_hosts" in text for text in here), "this machine's policy refuses example.net"
    p.go("lab")
    p.answer("lab", THEIRS)
    there = [x.text for x in B.policy_problems(page.board, {"--allow-host": ["example.net"]}, page.policy())]
    assert not any("allow_hosts" in text for text in there), "lab's policy allows it"


def test_the_setting_local_keeps_this_machines_policy_for_every_host(board):
    p = board(source="local")
    p.go("lab")
    assert p.page.policy() == MINE and p.page.forbidden == {"--vpn": {None}}
    p.answer("lab", THEIRS)
    assert p.page.policy() == MINE
    p.settings["policy_source"] = "host"
    p.page.policy_source_changed()
    assert p.page.policy() == THEIRS, "the setting applies at once"


def test_the_policy_of_a_host_never_serves_another_host(board):
    p = board()
    p.go("lab")
    p.answer("lab", THEIRS)
    p.go("other")
    assert p.page.policy() == {}, "other's policy is not read: not lab's"
    p.answer("other", {"version": 1, "backends": ["bwrap"]})
    assert p.page.policy()["backends"] == ["bwrap"]
    p.go("lab")
    assert p.page.policy() == THEIRS


def test_a_late_answer_for_a_host_left_is_kept_for_that_host_only(board):
    p = board()
    p.go("lab")
    p.go("other")
    p.answer("lab", THEIRS)  # (lab's read ends after the board went to other)
    assert p.page.policy() == {}
    p.go("lab")
    assert p.page.policy() == THEIRS


def test_the_note_names_the_keys_that_differ_and_says_which_applies(board):
    p = board()
    p.go("lab")
    p.answer("lab", THEIRS)
    line, details = p.page.policy_note_text()
    assert "lab" in line and "allow_hosts" in line and "backends" in line and "forbid" in line
    assert "host's applies" in line
    assert "example.net" in details and "podman" in details
    assert p.page.policy_note.isHidden() is False or p.page.policy_note.text() == line
    assert p.page.policy_note.text() == line


def test_the_note_in_this_machines_mode_says_the_launcher_decides(board):
    p = board(source="local")
    p.go("lab")
    p.answer("lab", THEIRS)
    line, _ = p.page.policy_note_text()
    assert "this machine's is applied" in line and "decides at the start" in line


def test_no_note_where_the_policies_are_the_same(board):
    p = board()
    p.go("lab")
    p.answer("lab", dict(MINE))
    assert p.page.policy_note_text() == ("", "")
    assert p.page.policy_note.text() == ""


def test_no_note_for_a_start_here(board):
    p = board()
    assert p.page.policy_note_text() == ("", "") and p.page.policy_note.text() == ""


def test_an_older_sandbox_ai_is_said_and_its_launcher_decides(board):
    p = board()
    p.go("lab")
    p.answer("lab", error=ValueError("the sandbox-ai on lab is too old to tell its policy"))
    line, _ = p.page.policy_note_text()
    assert "lab" in line and "not known" in line and "launcher decides" in line
    assert p.page.policy() == {}, "unknown: no finding of this machine's policy about it"


def test_a_refused_policy_file_of_the_host_is_said(board):
    p = board()
    p.go("lab")
    p.answer("lab", broken="Policy /etc/sandbox-ai/policy.json is not valid JSON")
    line, _ = p.page.policy_note_text()
    assert "refuses its policy file" in line and "not valid JSON" in line


def test_the_note_is_logged_once(board, monkeypatch):
    from sandbox_ai_app import board_policy
    logged = []
    monkeypatch.setattr(board_policy.applog, "log", lambda level, where, text: logged.append(text))
    p = board()
    p.go("lab")
    p.answer("lab", THEIRS)
    p.page.show_policy_note()
    p.page.show_policy_note()
    assert len(logged) == 1 and "lab" in logged[0]


def test_the_policy_is_read_again_only_when_old(board, monkeypatch):
    from sandbox_ai_app import board_policy
    p = board()
    p.go("lab")
    p.answer("lab", THEIRS)
    p.page.load_host_policy()
    assert p.reads == [], "just read: not asked again at every check"
    entry = p.page.host_policies["lab"]
    entry["at"] -= board_policy.POLICY_TTL + 1
    p.page.load_host_policy()
    assert [asked for asked, _ in p.reads] == ["lab"]
    p.answer("lab", {"version": 1})
    assert p.page.policy() == {"version": 1}, "the host's policy changed: the board follows it"
    p.go("lab")
    assert [asked for asked, _ in p.reads] == ["lab"], "choosing the host again reads it again"


def test_the_start_page_says_where_the_policies_differ(board):
    from sandbox_ai_app.start_link import StartLink
    p = board()
    p.go("lab")
    p.answer("lab", THEIRS)
    shown = []

    class Expert:
        def show_line_note(self, text, role="secondary", whole=None, board=False):
            shown.append((text, whole))

    link = StartLink.__new__(StartLink)
    link.board_page, link.expert = p.page, Expert()
    link.line_problem, link.waiting, link.notice = None, None, ("", "secondary")
    p.page.problems = []
    link.show_findings()
    assert shown and "differs from this machine's" in shown[-1][0] and "differs" in shown[-1][1]
