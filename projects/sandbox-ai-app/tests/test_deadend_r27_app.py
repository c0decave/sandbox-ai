"""Dead-end round R27 (app pages B, pass 3): an action of the Files, Credentials, MCP servers or Kits page that needs a
sandbox that runs - and none runs there - said "No sandbox runs on this machine now." (with "right click, Give to a
sandbox on another host…"), "No session runs there now: a running session is restarted with it", "No kept agent start
to attach it to: start one" or greyed its OK ("No kept start runs there now."). Now the Board's start on that host is
offered in place (start_offer) - with what the action gives put onto its start line where a start takes it (--vpn,
--identity, --publish, --mcp, --kit) - and the action goes on once a session runs there. Against the real window;
nothing starts (the Board's start is a stand-in)."""
import types

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, credentials_page, i18n, kits_live_view, start_offer, ui_mcp, widgets  # noqa: E402
from test_projects import env, window  # noqa: E402,F401 - shared fixtures


def instance(name, run=None, host="local", state="running", kind="session"):
    return backend.Instance(kind, f"{host}:{name}", name, run=run, state=state, host=host)


@pytest.fixture
def board(window, monkeypatch):
    """The window's Board with a stand-in Start (a session NEW starts on the board's host at once) and start line."""
    started, options = [], []
    board = window.board
    monkeypatch.setattr(window.sandboxes, "instances", {})

    def start(*_a, **_k):
        started.append(board.host())
        window.sandboxes.instances["new"] = instance("new", run="claude-9", host=board.host())
        return True
    monkeypatch.setattr(board, "start", start)
    monkeypatch.setattr(board, "prerequisite_apply_options",
                        lambda add, remove, flags=(): options.append((list(add), list(remove))) or True)
    hosts = {"chosen": None}

    def choose_host_by_hand(host):
        hosts["chosen"] = host
        monkeypatch.setattr(board, "host", lambda: host)
        return True
    monkeypatch.setattr(board, "choose_host_by_hand", choose_host_by_hand)
    return types.SimpleNamespace(page=board, started=started, options=options, hosts=hosts)


@pytest.fixture
def answers(monkeypatch):
    """The questions asked (widgets.choose): (text, choices); answered with ANSWER[0] ("start" by default)."""
    asked, answer = [], ["start"]
    monkeypatch.setattr(widgets, "choose", lambda parent, title, text, choices, **_k: asked.append(
        (str(text), list(choices))) or answer[0])
    return types.SimpleNamespace(asked=asked, answer=answer)


@pytest.fixture
def synchronous(monkeypatch):
    """background() of the Credentials page at once, in this thread."""
    def run(work, *args, done=None, **_k):
        try:
            result, error = work(*args), None
        except Exception as exc:  # noqa: BLE001 - as background hands it on
            result, error = None, exc
        if done is not None:
            done(result, error)
    monkeypatch.setattr(credentials_page, "background", run)


# -- Files › Add to a running session…


@pytest.mark.parametrize("host", ["local", "lab"])
def test_files_add_to_a_running_session_with_none_starts_one_then_adds_the_folder(window, board, answers,
                                                                                  monkeypatch, host):
    added = []
    monkeypatch.setattr(window.sandboxes, "add_workspace_for",
                        lambda where, run, path=None: added.append((where, run, path)))
    assert not window.add_workspace_from(host, "/home/alice/data")
    text, choices = answers.asked[0]
    assert "No sandbox runs" in text and choices[0][0] == "start", answers.asked
    assert board.started == [host], "the Board's start, on that host"
    assert board.hosts["chosen"] == (host if host != "local" else None)
    assert added == [(host, "claude-9" if host == "local" else "new", "/home/alice/data")], \
        "once it runs: the folder goes on to it"


def test_files_add_declined_starts_nothing(window, board, answers):
    answers.answer[0] = None
    assert not window.add_workspace_from("local", "/home/alice/data")
    assert not board.started


# -- Credentials › Give to a running sandbox…


def test_credentials_give_a_secret_with_none_running_offers_the_start_and_another_host(window, board, answers,
                                                                                      synchronous, monkeypatch):
    page = window.credentials
    far, given = [], []
    monkeypatch.setattr(page, "give_secret_far", lambda: far.append(True))
    answers.answer[0] = "far"
    page.give_secret_to("API_TOKEN", [], None, "local")
    text, choices = answers.asked[0]
    assert "right click" not in text and "No sandbox runs on this machine now." in text, text
    assert [key for key, _label in choices] == ["start", "far"], choices
    assert far == [True] and not board.started
    # Start a session: the Board starts, and the Give goes on once it runs (its targets read again)
    answers.answer[0] = "start"
    monkeypatch.setattr(page.sai, "instances", lambda *a, **k: ([instance("new", run="claude-9")], [])
                        if board.started else ([], []))
    monkeypatch.setattr(credentials_page, "GiveDialog", lambda *a, **k: given.append(a) or types.SimpleNamespace(
        wants_far=False))
    monkeypatch.setattr(widgets, "exec_dropped", lambda dialog, *a, **k: QtWidgets.QDialog.DialogCode.Rejected)
    page.give_secret_to("API_TOKEN", [], None, "local")
    assert board.started == ["local"] and given and [run.run for run in given[0][1]] == ["claude-9"], given


def test_credentials_git_login_give_with_none_running_offers_the_start(window, board, answers, synchronous):
    box = window.credentials.git
    box.give_to({"url": "https://git.example.org", "secret": "GIT_TOKEN"}, [], None, "local")
    assert answers.asked and answers.asked[0][1][0][0] == "start" and board.started == ["local"]
    # (its targets read again once a session runs - here none of them: said, never asked again in a loop)
    assert len(answers.asked) == 1 and box.message.text() == "No sandbox runs on this machine now."


@pytest.mark.parametrize("kind, option", [("vpn", "--vpn"), ("identities", "--identity"), ("publish", "--publish")])
def test_credentials_give_by_restart_with_no_session_starts_one_with_it(window, board, answers, synchronous,
                                                                      monkeypatch, kind, option):
    page = window.credentials
    monkeypatch.setattr(page.sai, "instances", lambda *a, **k: ([], []))
    box = types.SimpleNamespace(message=QtWidgets.QLabel(), give_button=None)
    page.give_by_restart(box, kind, "work")
    text, choices = answers.asked[0]
    assert "No session runs there now." in text and choices[0] == ("start", "Start a session with it"), answers.asked
    assert board.options == [([option, "work"], [option])] and board.started == ["local"]


# -- MCP servers › Attach to…


def test_mcp_attach_with_no_kept_start_starts_one_with_the_server(window, board, answers):
    window.mcp.attach_targets_read("ct1", "playwright", [], None)
    text, choices = answers.asked[0]
    assert "start one" not in text and "playwright" in text, text
    assert choices[0] == ("start", "Start a session with it on ct1"), choices
    assert board.options == [(["--mcp", "playwright"], [])] and board.started == ["ct1"]


# -- Kits & plugins › Give to a running sandbox…


def test_kits_give_dialog_with_nothing_running_offers_a_start(window, qapp, monkeypatch):
    monkeypatch.setattr(window.sai, "host_running_starts", lambda host: [], raising=False)
    monkeypatch.setattr(window.sai, "host_kits_inventory", lambda host: {"kits": []}, raising=False)
    monkeypatch.setattr(kits_live_view, "background", lambda work, *a, done=None, **k: done(work(), None))
    dialog = kits_live_view.GiveDialog(window.kits, window.sai, kind="kit", value="egm")
    assert dialog.starts_note.text() == "No kept start runs there now."
    assert not dialog.start_button.isHidden(), "Start a session… beside the note"
    dialog.start_button.click()
    assert dialog.wants_start and dialog.result() == QtWidgets.QDialog.DialogCode.Rejected


@pytest.mark.parametrize("kind, value, options", [("kit", "egm", [(["--kit", "egm"], [])]), ("skill", "/srv/s", []),
                                                  ("kit", "default", [])])
def test_kits_give_after_start_puts_the_kit_onto_the_start(window, board, answers, kind, value, options):
    assert window.kits.give_after_start("local", None, kind, value, False)
    assert not answers.asked, "the dialog's own button was the question"
    assert board.started == ["local"] and board.options == options


def test_without_a_board_it_is_said_as_before(qapp, monkeypatch):
    said = []
    monkeypatch.setattr(widgets, "warn", lambda parent, title, text, **k: said.append(text))
    lone = QtWidgets.QWidget()
    monkeypatch.setattr(QtWidgets.QApplication, "topLevelWidgets", staticmethod(lambda: [lone]))
    assert not start_offer.offer(lone, "local", "No sandbox runs on this machine now.", "Give")
    assert said == ["No sandbox runs on this machine now."]


def test_the_new_texts_are_translated():
    for text in ("Start a session", "Start a session on {host}", "Start a session with it",
                 "Start a session with it on {host}", "No session runs there now.", "Start a session…",
                 "No kept agent start to attach {name} to.",
                 "The Board's start on that host; this dialog comes back once it runs (a kit is put onto the start)"):
        assert i18n.TEXTS[text]["de"] not in ("", text), text
        for language in ("fi", "pl"):
            assert i18n.table(language).get(text) not in (None, "", text), (text, language)


def test_ui_mcp_uses_the_shared_offer():
    assert "start one (a run" not in open(ui_mcp.__file__, encoding="utf-8").read()
