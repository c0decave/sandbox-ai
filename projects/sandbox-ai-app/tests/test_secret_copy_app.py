"""A start on a host whose secret store lacks what the start names: asked, then copied from this machine before the start
(user 2026-12-12: a session started from the app on another host with --llm NAME ended with "no secret ...": "wenn das
Secret nicht auf dem Host ist, wenn z.B. in der App gestartet wird, dann fragen und kopieren"). Against fake hosts: the
backend's host_run answers for the host, `secrets send` is faked at the command (the core has its own tests of it), the
question is recorded. Never a value anywhere: only names."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, secret_copy, widgets  # noqa: E402
from test_remote_chooser import host, rows, select  # noqa: E402,F401
from test_remote_paths import board, sai  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

VALUE = "tok_the_value_that_is_never_shown_or_logged"
ENDPOINT = {"name": "melious", "api_key_secret": "melious_key", "headers": {"X-Org": "melious_org"}}


class World:
    """Fake hosts: each keeps some secrets and knows some LLM servers; answers what backend.host_run is asked."""

    def __init__(self, **kept):
        self.kept = {name: set(names) for name, names in kept.items()}
        self.asked = []
        self.sent = []

    def host_run(self, host, *args, timeout=0, input=None, limit=None):
        self.asked.append((host, *args))
        assert input is None or VALUE not in " ".join(args)
        if args[:2] == ("secrets", "list"):
            names = sorted(self.kept.get(host, ()))
            return 0, "NAME  STORE\n" + "".join(f"{name}  file\n" for name in names) if names else "no secrets\n", ""
        if args[:3] == ("llm", "list", "--json"):
            return 0, json.dumps([ENDPOINT]), ""
        if args[:2] == ("vpn", "show"):
            return 0, json.dumps({"profile": args[2], "settings": {"auth-secret": "vpn_login"}}), ""
        if args[:2] == ("session", "options"):
            return 0, json.dumps({"session": args[2], "state": "stopped",
                                  "options": ["--llm", "melious", "--name", args[2]]}), ""
        return 1, "", f"not answered in the tests: {args}"


@pytest.fixture
def world(monkeypatch, sai):  # noqa: F811
    fake = World(local={"melious_key", "melious_org"}, lab={"other"}, far={"melious_key"})
    monkeypatch.setattr(sai, "host_run", fake.host_run)
    monkeypatch.setattr(sai, "secrets", lambda: ("file", [(n, "file") for n in sorted(fake.kept["local"])]))
    monkeypatch.setattr(sai, "host_secrets", lambda host_, timeout=60: sai.secrets() if host_ == "local" else
                        ("file", [(n, "file") for n in sorted(fake.kept[host_])]))
    monkeypatch.setattr(sai, "remote_hosts", lambda: ["lab", "far"])
    fake.sai = sai
    return fake


def sent_by(sai, monkeypatch, world, answers=None):
    """`secrets send` faked at the command: what it is asked, the host's store gets the name."""
    answers = list(answers or [])

    def call(*args, timeout=0, **kw):
        if args[:2] != ("secrets", "send"):
            return 1, "", "not answered"
        world.sent.append(args)
        assert VALUE not in " ".join(args)
        if answers:
            return answers.pop(0)
        if args[:2] == ("secrets", "send"):
            world.kept.setdefault(args[3], set()).add(args[2])
            return 0, f"{args[2]} sent to {args[3]}\n", ""
        return 1, "", "not answered"
    monkeypatch.setattr(sai, "call", call)


# --- the same options the launcher knows ------------------------------------------------------------------------

def test_the_options_that_name_a_secret_are_the_cores(sai):
    credrefs = sai.module("credrefs")
    expected = {*credrefs.SECRET_OPTIONS, *credrefs.SECRET_OPTIONS.values(), *credrefs.LOOKUP_OPTIONS,
                *credrefs.LOOKUP_OPTIONS.values()}
    assert secret_copy.NAMING == expected
    assert secret_copy.names_something(["--llm", "x"]) and secret_copy.names_something(["-se=A"])
    assert not secret_copy.names_something(["--workspace", "/w", "--", "--llm", "x"])


# --- the backend: what a start names, what the host lacks, the copy ---------------------------------------------------

def test_what_a_start_names_is_read_from_the_host_that_starts_it(sai, world):
    names = sai.start_secret_names("lab", ["--llm", "melious:big", "--vpn", "work", "--secret-env", "T=mine",
                                           "--vpn", "--yes"])
    assert dict(names) == {"melious_key": "--llm melious", "melious_org": "--llm melious (the header X-Org)",
                           "vpn_login": "--vpn work", "mine": "--secret-env T=mine"}
    assert ("lab", "llm", "list", "--json") in world.asked and ("lab", "vpn", "show", "work", "--json") in world.asked
    assert not any(call[:2] == ("lab", "vpn") and call[3] == "--yes" for call in world.asked), "never read as an option"


def test_a_host_that_lacks_a_secret_this_machine_keeps_is_found_with_the_hosts_that_keep_others(sai, world):
    found = sai.start_secret_check("lab", ["--llm", "melious", "--secret-env", "T=nowhere"])
    assert found["host"] == "lab"
    assert [name for name, _ in found["missing"]] == ["nowhere", "melious_key", "melious_org"]
    assert found["here"] == ["melious_key", "melious_org"] and found["elsewhere"] == {}
    only_far = sai.start_secret_check("lab", ["--secret-env", "T=melious_key"])  # (kept here: copyable)
    assert only_far["here"] == ["melious_key"]
    world.kept["local"].discard("melious_key")
    again = sai.start_secret_check("lab", ["--secret-env", "T=melious_key"])
    assert again["here"] == [] and again["elsewhere"] == {"melious_key": ["far"]}, "another host the app knows keeps it"


def test_a_local_start_that_names_a_secret_only_a_host_keeps_says_which(sai, world):
    world.kept["local"].discard("melious_key")
    found = sai.start_secret_check("local", ["--secret-env", "T=melious_key"])
    assert found["missing"] == [("melious_key", "--secret-env T=melious_key")] and found["here"] == []
    assert found["elsewhere"] == {"melious_key": ["far"]}


def test_nothing_is_read_for_a_start_that_names_nothing_and_nothing_missing_is_nothing(sai, world):
    assert sai.start_secret_check("lab", ["--workspace", "/w"]) == {"host": "lab", "names": [], "missing": [], "here": [],
                                                                    "elsewhere": {}}
    assert world.asked == []
    world.kept["lab"] |= {"melious_key", "melious_org"}
    assert sai.start_secret_check("lab", ["--llm", "melious"])["missing"] == []


def test_a_copy_sends_each_secret_with_the_command_and_never_a_value(sai, world, monkeypatch):
    sent_by(sai, monkeypatch, world)
    assert sai.copy_secrets(["melious_key", "melious_org"], "lab") == [("melious_key", None), ("melious_org", None)]
    assert world.sent == [("secrets", "send", "melious_key", "lab", "--yes"),
                          ("secrets", "send", "melious_org", "lab", "--yes")]
    assert "melious_key" in world.kept["lab"]


def test_a_copy_that_fails_says_why_per_secret_and_the_rest_goes_on(sai, world, monkeypatch):
    sent_by(sai, monkeypatch, world, [(1, "", "sandbox-ai secrets: lab did not keep it: disk full"), (0, "ok\n", "")])
    assert sai.copy_secrets(["melious_key", "melious_org"], "lab") == [("melious_key", "lab did not keep it: disk full"),
                                                                        ("melious_org", None)]


def test_the_host_without_a_primary_password_asks_the_one_question_and_the_send_is_repeated(sai, world, monkeypatch):
    sent_by(sai, monkeypatch, world, [(3, "", "lab did not keep it: no primary password is set there"), (0, "ok\n", "")])
    asked = []
    monkeypatch.setattr(backend.SandboxAI, "secret_asker", staticmethod(lambda host_, name, unlock=None: asked.append(
        (host_, name, unlock)) or ("plain", None)))
    assert sai.send_secret("melious_key", "lab") == (0, "ok\n", "")
    assert asked == [("lab", "melious_key", None)]
    assert world.sent == [("secrets", "send", "melious_key", "lab", "--yes"),
                          ("secrets", "send", "melious_key", "lab", "--yes", "--plain")]


def test_a_password_set_there_first_then_the_send(sai, world, monkeypatch):
    sent_by(sai, monkeypatch, world, [(3, "", "lab did not keep it: no primary password is set there"), (0, "ok\n", "")])
    monkeypatch.setattr(backend.SandboxAI, "secret_asker", staticmethod(lambda *a, **k: ("password", "correct horse")))
    made = []
    monkeypatch.setattr(sai, "secrets_new_password", lambda password, host_: made.append((password, host_)) or (0, "", ""))
    assert sai.send_secret("melious_key", "lab")[0] == 0
    assert made == [("correct horse", "lab")]
    assert world.sent[-1] == ("secrets", "send", "melious_key", "lab", "--yes")


def test_a_locked_store_there_asks_for_the_primary_password_of_that_host(sai, world, monkeypatch):
    sent_by(sai, monkeypatch, world, [(1, "", "lab did not keep it: the secrets are locked (encrypted with the primary "
                                              "password): sandbox-ai secrets unlock"), (0, "ok\n", "")])
    asked = []
    monkeypatch.setattr(backend.SandboxAI, "secret_asker", staticmethod(lambda host_, name, unlock=None: asked.append(
        (host_, name, unlock is not None)) or ("unlocked", None)))
    assert sai.send_secret("melious_key", "lab")[0] == 0 and asked == [("lab", "melious_key", True)]


def test_nothing_chosen_in_the_question_sends_nothing(sai, world, monkeypatch):
    sent_by(sai, monkeypatch, world, [(3, "", "lab did not keep it: no primary password is set there")])
    monkeypatch.setattr(backend.SandboxAI, "secret_asker", staticmethod(lambda *a, **k: None))
    status, _out, err = sai.send_secret("melious_key", "lab")
    assert status == backend.SandboxAI.NO_PASSWORD and "was not sent" in err and len(world.sent) == 1


def test_a_host_too_old_for_plain_is_told_to_be_updated_and_a_bad_name_is_refused(sai, world, monkeypatch):
    sent_by(sai, monkeypatch, world, [(1, "", "lab did not keep it: sandbox-ai secrets: error: unrecognized arguments: "
                                              "--plain")])
    monkeypatch.setattr(sai, "version", lambda: "0.2.78")
    status, _out, err = sai.send_secret("melious_key", "lab", plain=True)
    assert status == 2 and "usage" not in err and backend.too_old_said(err) == ("lab", True)  # (its update button)
    assert sai.send_secret("--yes", "lab")[0] == 2 and sai.send_secret("melious_key", "local")[0] == 2
    assert sai.send_secret("melious_key", "-oProxyCommand=x")[0] == 2


# --- the question -----------------------------------------------------------------------------------------------------

def found_for(host_="lab", **over):
    return {"host": host_, "names": [("melious_key", "--llm melious"), ("melious_org", "--llm melious (the header X-Org)"),
                                     ("nowhere", "--secret-env T=nowhere")],
            "missing": [("melious_key", "--llm melious"), ("nowhere", "--secret-env T=nowhere")],
            "here": ["melious_key"], "elsewhere": {"nowhere": ["far"]}, **over}


def test_the_question_names_the_secrets_and_the_host_and_how_to_bring_the_others():
    title, text, copyable = secret_copy.question(found_for())
    assert title == "Copy these keys to lab?" and copyable == ["melious_key"]
    assert "lab keeps none of these secrets that the start uses, and this machine does:" in text
    assert "- melious_key (--llm melious)" in text and "Copy them from this machine to lab?" in text
    assert "over SSH into lab's secret store" in text and "never shown or logged" in text
    assert "lab keeps none of these secrets that the start uses, and this machine keeps none either:" in text
    assert "nowhere: kept on far." in text and "sandbox-ai secrets send" not in text
    assert VALUE not in text


def test_a_start_here_says_where_the_secret_is_kept_and_how_to_send_it_here():
    title, text, copyable = secret_copy.question(found_for("local", here=[], missing=[("nowhere", "--secret-env T=nowhere")]))
    assert title == "Secrets missing on this machine" and copyable == []
    assert "This machine keeps none of these secrets that the start uses:" in text
    assert "nowhere: kept on far." in text


# --- the gate ---------------------------------------------------------------------------------------------------------

class Page:
    """A page for the gate: its sai, what the question answered, what the copy did."""

    def __init__(self, found=None, answer="copy", error=None, copied=None):
        self.found, self.answer, self.error, self.copied = found, answer, error, copied
        self.copies, self.asked, self.reads = [], [], 0
        page = self

        class Sai:
            def start_secret_check(self, host_, options, saved=None):
                page.reads += 1
                if page.error is not None:
                    raise page.error
                return page.found

            def copy_secrets(self, names, host_):
                page.copies.append((list(names), host_))
                return page.copied if page.copied is not None else [(name, None) for name in names]
        self.sai = Sai()


def run_now(function, *args, owner=None, done=None, **kw):
    """widgets.background without the thread: the result to DONE at once."""
    try:
        result, error = function(*args), None
    except Exception as exc:  # noqa: BLE001
        result, error = None, exc
    done(result, error)


@pytest.fixture
def question_recorded(monkeypatch):
    shown = []

    def choose(owner, title, text, choices, cancel=None, **kw):
        shown.append((title, text, [key for key, _ in choices]))
        return next(owner.answers) if hasattr(owner, "answers") else owner.answer
    monkeypatch.setattr(widgets, "choose", choose)
    return shown


def gate(page, then, host_="lab", options=("--llm", "melious"), **kw):
    return secret_copy.gate(page, host_, list(options), then, runner=run_now, **kw)


def test_a_start_that_names_nothing_is_not_held_up_and_nothing_is_read(question_recorded):
    page = Page(found=found_for())
    assert gate(page, lambda: pytest.fail("not asked"), options=["--workspace", "/w"]) is False and page.reads == 0


def test_copy_copies_what_this_machine_keeps_and_then_the_start_goes_on(question_recorded):
    page, went = Page(found=found_for(missing=[("melious_key", "--llm melious")]), answer="copy"), []
    assert gate(page, lambda: went.append("go")) is True
    assert page.copies == [(["melious_key"], "lab")] and went == ["go"]
    [(title, text, keys)] = question_recorded
    assert keys == ["copy", "anyway"] and title == "Copy these keys to lab?"
    assert gate(page, lambda: went.append("again")) is False, "the page's next check passes: it was answered"
    assert page.reads == 1


def test_start_anyway_copies_nothing_and_the_start_goes_on(question_recorded):
    page, went = Page(found=found_for(), answer="anyway"), []
    assert gate(page, lambda: went.append("go")) is True and page.copies == [] and went == ["go"]


def test_cancel_copies_nothing_and_the_start_does_not_go_on(question_recorded):
    page, went = Page(found=found_for(), answer=None), []
    assert gate(page, lambda: went.append("go")) is True and page.copies == [] and went == []


def test_a_copy_that_failed_says_so_and_goes_on_only_when_asked(question_recorded):
    page, went = Page(found=found_for(), copied=[("melious_key", "lab did not keep it: disk full")]), []
    page.answers = iter(["copy", "anyway"])
    assert gate(page, lambda: went.append("go")) is True
    assert [title for title, _, _ in question_recorded] == ["Copy these keys to lab?", "Not copied"]
    assert "melious_key: lab did not keep it: disk full" in question_recorded[1][1] and went == ["go"]
    page = Page(found=found_for(), copied=[("melious_key", "x")])
    page.answers = iter(["copy", None])
    went.clear()
    assert gate(page, lambda: went.append("go")) is True and went == []  # (Cancel on the failure: not started)


def test_nothing_missing_or_nothing_that_can_be_brought_goes_on_without_a_question(question_recorded):
    page, went = Page(found=found_for(missing=[], names=[("a", "--llm x")])), []
    assert gate(page, lambda: went.append("a")) is True and went == ["a"] and question_recorded == []
    kept_nowhere = Page(found=found_for(missing=[("nowhere", "x")], here=[], elsewhere={}))
    assert gate(kept_nowhere, lambda: went.append("b")) is True and went == ["a", "b"] and question_recorded == []


def test_a_host_that_does_not_answer_never_holds_the_start_up(question_recorded):
    page, went = Page(error=ValueError("not answered")), []
    assert gate(page, lambda: went.append("go")) is True and went == ["go"] and question_recorded == []


def test_a_start_that_is_no_longer_the_one_shown_is_not_started(question_recorded):
    page, went = Page(found=found_for(), answer="anyway"), []
    assert gate(page, lambda: went.append("go"), still=lambda: False) is True and went == []


def test_a_start_pressed_again_while_it_is_read_waits_for_the_one_answer(question_recorded):
    held = []
    page, went = Page(found=found_for(), answer="anyway"), []
    assert secret_copy.gate(page, "lab", ["--llm", "melious"], lambda: went.append("go"),
                            runner=lambda function, owner=None, done=None, **kw: held.append((function, done))) is True
    assert secret_copy.gate(page, "lab", ["--llm", "melious"], lambda: went.append("again"),
                            runner=lambda *a, **k: pytest.fail("read twice")) is True
    function, done = held[0]
    done(function(), None)
    assert went == ["go"] and page.reads == 1


def test_a_kept_start_is_read_for_its_saved_options_and_the_new_ones(sai, world, monkeypatch, question_recorded):
    monkeypatch.setattr(sai, "require_options", lambda *a, **k: None)
    found = sai.start_secret_check("lab", ["--secret-env", "T=extra"], saved="web")
    assert dict(found["names"]) == {"extra": "--secret-env T=extra", "melious_key": "--llm melious",
                                    "melious_org": "--llm melious (the header X-Org)"}
    assert ("lab", "session", "options", "web", "--json") in world.asked
    page = Page(found=found_for(), answer="anyway")
    seen, went = [], []
    page.sai.start_secret_check = lambda host_, words, saved=None: seen.append((host_, words, saved)) or found_for()
    assert secret_copy.gate(page, "lab", ["--secret-env", "T=extra"], lambda: went.append("go"), runner=run_now,
                            saved="web") is True
    assert went == ["go"] and seen == [("lab", ["--secret-env", "T=extra"], "web")]
    # (a kept start names nothing in the words given: its saved options are read all the same)
    assert secret_copy.gate(page, "lab", [], lambda: went.append("again"), runner=run_now, saved="api") is True
    assert went == ["go", "again"] and seen[-1] == ("lab", [], "api")


def test_a_teams_members_servers_and_profiles_are_named_to_the_gate():
    assert secret_copy.team_words(["--mode", "x"], "wg", {"codex": "tor"}, {"claude": {"--llm": " cloud ",
                                                                                        "--model": "m"}}) == [
        "--mode", "x", "--vpn", "wg", "--vpn", "tor", "--llm", "cloud"]
    assert secret_copy.team_words(None) == []


def test_a_cancelled_question_is_asked_again_at_the_next_start_and_a_press_during_the_copy_waits(question_recorded):
    page, went = Page(found=found_for(), answer=None), []
    assert gate(page, lambda: went.append("go")) is True and went == []
    page.answer = "anyway"
    assert gate(page, lambda: went.append("go")) is True and went == ["go"] and page.reads == 2
    copying = []
    page2 = Page(found=found_for(), answer="copy")

    def runner(function, owner=None, done=None, work=False, **kw):
        if work:  # (the copy is under way: it ends when the test says so)
            copying.append((function, done))
        else:
            run_now(function, done=done)
    assert secret_copy.gate(page2, "lab", ["--llm", "melious"], lambda: went.append("copied"), runner=runner) is True
    assert secret_copy.gate(page2, "lab", ["--llm", "melious"], lambda: went.append("twice"),
                            runner=lambda *a, **k: pytest.fail("asked twice")) is True, "held while the copy runs"
    function, done = copying[0]
    done(function(), None)
    assert went == ["go", "copied"] and page2.copies == [(["melious_key"], "lab")]


# --- the pages --------------------------------------------------------------------------------------------------------

def test_the_start_waits_for_the_question_on_the_board_of_a_host(board, sai, world, monkeypatch, question_recorded):
    """Start pressed on a board of lab with --llm melious: the check reads lab, asks, copies - then goes on."""
    from sandbox_ai_app import board as B, prerequisites
    sent_by(sai, monkeypatch, world)
    shown = B.from_argv(board.sai, "claude", ["--llm", "melious"], [])
    board.set_board(shown, None)
    board.answer = "copy"
    monkeypatch.setattr(prerequisites, "background", run_now)
    monkeypatch.setattr(board, "fix_questions_mode", lambda: None)
    monkeypatch.setattr(sai, "host_image_variants", lambda *a, **k: [], raising=False)
    went = []
    assert board.check_prerequisites(then=lambda: went.append("go"), why="start") is True
    assert went == ["go"], "the start went on after the copy"
    assert world.sent == [("secrets", "send", "melious_key", "lab", "--yes"),
                          ("secrets", "send", "melious_org", "lab", "--yes")]
    [(title, text, keys)] = question_recorded
    assert title == "Copy these keys to lab?" and "melious_key (--llm melious)" in text
    assert board.check_prerequisites(then=lambda: went.append("go2"), why="start") is False or went[-1] == "go2"


def test_a_fix_or_a_preset_check_asks_nothing(board, sai, world, monkeypatch, question_recorded):
    from sandbox_ai_app import board as B
    board.set_board(B.from_argv(board.sai, "claude", ["--llm", "melious"], []), None)
    board.answer = "copy"
    monkeypatch.setattr(board, "fix_questions_mode", lambda: None)
    for why in ("preset", "fix"):
        board.check_prerequisites(then=None, why=why)
    assert question_recorded == [] and world.sent == []


def test_resume_and_restart_on_a_host_ask_before_the_command_runs(qapp, sai, world, monkeypatch, question_recorded):
    """Sessions: a stopped kept start of lab resumed - its saved options name melious, lab lacks its key: the question,
    the copy, then `sandbox-ai resume` there (host_run)."""
    from sandbox_ai_app import ui
    sent_by(sai, monkeypatch, world)
    page = ui.SandboxesPage(sai, lambda *a, **k: None)
    page.answer = "copy"
    monkeypatch.setattr(sai, "require_options", lambda *a, **k: None)
    monkeypatch.setattr(ui, "background", run_now)
    monkeypatch.setattr(page, "command_done", lambda *a, **k: None)
    monkeypatch.setattr(page, "refresh_remote", lambda *a, **k: None)
    instance = backend.Instance("session", "lab:web", "web", session="web", state="stopped", host="lab")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None, raising=False)
    page.remote_action(instance, "resume")
    assert ("lab", "resume", "web") in world.asked
    assert world.sent[0] == ("secrets", "send", "melious_key", "lab", "--yes")
    assert world.asked.index(("lab", "session", "options", "web", "--json")) < world.asked.index(("lab", "resume", "web"))
    # A running one needs no copy (its sandbox has its secrets): no question, no read of its options.
    world.asked.clear()
    running = backend.Instance("session", "lab:api", "api", session="api", state="paused", host="lab")
    page.remote_action(running, "resume")
    assert ("lab", "session", "options", "api", "--json") not in world.asked
    page.close()


def test_a_restart_of_a_session_asks_first_too(qapp, sai, world, monkeypatch, question_recorded):
    from sandbox_ai_app import restart_question
    sent_by(sai, monkeypatch, world)
    tabs = []

    class Page(QtWidgets.QWidget):
        answer = "copy"

        def terminal(self, argv, title, **kw):
            tabs.append((argv, title))
    page = Page()
    page.sai = sai
    monkeypatch.setattr(sai, "require_options", lambda *a, **k: None)
    monkeypatch.setattr(widgets, "background", run_now)
    monkeypatch.setattr(restart_question.team_build, "background", run_now)  # (its team image: none named here)
    monkeypatch.setattr(restart_question, "ask_first", lambda *a, **k: True)
    monkeypatch.setattr(sai, "host_terminal", lambda host_, *words: ["ssh", host_, *words])
    assert restart_question.restart_now(page, sai, "lab", "web") is True
    assert tabs == [(["ssh", "lab", "resume", "web", "--restart"], "restart: web")]
    assert world.sent and world.sent[0][2] == "melious_key"


# --- a store that is locked where the start runs: unlocked first (user 2026-12-13) -----------------------------------

def test_a_start_whose_secrets_are_locked_there_asks_for_the_primary_password_first(sai, world, monkeypatch):
    """User 2026-12-13: "warum wird kein unlock in der app angeboten? warum muss ich das per hand selber in der shell
    machen?" - a restart refused because the private files were locked. The check before the start asks for the
    primary password (the locked question of the secret store), unlocks, and the start goes on."""
    asked, tried = [], []
    monkeypatch.setattr(sai, "secrets_protection", lambda host_="local": {"locked": True, "password": True})
    monkeypatch.setattr(sai, "secrets_unlock", lambda password, host_="local": tried.append((password, host_)) or (0, "", ""))

    def asker(host_, name, unlock=None):
        asked.append((host_, name))
        assert unlock is not None, "the locked question"
        words, _ = unlock("pw-typed")
        return ("unlocked", None) if words is None else ("failed", words)
    monkeypatch.setattr(sai, "secret_asker", asker)
    found = sai.start_secret_check("far", ["--llm", "melious"])
    assert asked == [("far", "melious_key")] and tried == [("pw-typed", "far")]
    assert found["unlock"] == "unlocked"


def test_an_unlocked_store_or_secrets_kept_elsewhere_ask_nothing(sai, world, monkeypatch):
    asked = []
    monkeypatch.setattr(sai, "secret_asker", lambda *a, **k: asked.append(a) or None)
    monkeypatch.setattr(sai, "secrets_protection", lambda host_="local": {"locked": False, "password": True})
    assert "unlock" not in sai.start_secret_check("far", ["--llm", "melious"])
    monkeypatch.setattr(sai, "secrets_protection", lambda host_="local": {"locked": True, "password": True})
    assert "unlock" not in sai.start_secret_check("lab", ["--llm", "melious"])  # (lab keeps none of them)
    assert asked == []


def test_the_password_not_typed_makes_no_start(question_recorded):
    page = Page(found={"host": "lab", "names": [("melious_key", "--llm melious")], "missing": [], "unlock": "cancelled"})
    started = []
    assert gate(page, lambda: started.append(1)) is True
    assert started == [] and question_recorded == []
    page.found = {"host": "lab", "names": [("melious_key", "--llm melious")], "missing": [], "unlock": "unlocked"}
    gate(page, lambda: started.append(1))
    assert started == [1]


# -- live audit 2026-12-25, R10: the host's store is locked and nothing asked while it was sent ---------------------

LOCKED_THERE = ("lab did not keep it: sandbox-ai secrets: the secrets are locked (encrypted with the primary "
                "password): sandbox-ai secrets unlock")


def test_a_copy_to_a_locked_store_asks_that_hosts_password_then_copies_again(question_recorded, monkeypatch):
    """Where the send itself could not ask (no window's question: SandboxAI.secret_asker), the refusal is no "Not
    copied ... sandbox-ai secrets unlock. Start anyway?": the password of THAT host is asked, the keys that were not
    kept are sent again, and the start goes on."""
    from sandbox_ai_app import unlock_offer
    unlocks = []
    monkeypatch.setattr(backend.SandboxAI, "UNLOCKED_AT", {})
    page, went = Page(found=found_for(), copied=[("melious_key", LOCKED_THERE)]), []

    def offer(parent, sai_, host_, then=None, note=""):
        unlocks.append(host_)
        page.copied = None  # (unlocked: the next send is kept)
        then()
    monkeypatch.setattr(unlock_offer, "offer", offer)
    assert gate(page, lambda: went.append("go")) is True
    assert unlocks == ["lab"] and went == ["go"]
    assert page.copies == [(["melious_key"], "lab"), (["melious_key"], "lab")]
    assert [title for title, _, _ in question_recorded] == ["Copy these keys to lab?"], "no 'Not copied' box"


def test_a_store_that_stays_locked_after_its_unlock_is_said_once(question_recorded, monkeypatch):
    from sandbox_ai_app import unlock_offer
    monkeypatch.setattr(backend.SandboxAI, "UNLOCKED_AT", {})
    asked = []
    page, went = Page(found=found_for(), copied=[("melious_key", LOCKED_THERE)]), []
    page.answers = iter(["copy", None])

    def offer(parent, sai_, host_, then=None, note=""):
        asked.append(host_)
        backend.SandboxAI.UNLOCKED_AT[host_] = __import__("time").monotonic()
        then()
    monkeypatch.setattr(unlock_offer, "offer", offer)
    assert gate(page, lambda: went.append("go")) is True
    assert asked == ["lab"] and went == []
    assert [title for title, _, _ in question_recorded] == ["Copy these keys to lab?", "Not copied"]
