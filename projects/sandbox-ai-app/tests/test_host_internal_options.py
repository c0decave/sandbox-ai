"""A start on a host of the same sandbox-ai version (user report 2026-12-21: "Das sandbox-ai auf HOST kennt diese
Optionen nicht: --workspaces-as-given --tmux-socket-dir --pod-name --start-id. Nehmen Sie sie vom Board" - all hosts on
0.2.85, which knows them: they are hidden from --help, which the app read as the host's options). The launcher's own
per-start options are never the human's: never kept on the Board, never a reason to refuse; an option the human chose
that an older host lacks is named, with the host's update one click away."""
import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, board as B, widgets  # noqa: E402
from test_start_hosts import at_once, chosen, needs_sai, sai, ui  # noqa: E402,F401
from host_help import real_help  # noqa: E402

INTERNAL = ["--tmux-socket-dir", "/run/user/1000/sandbox-ai/tmux", "--pod-name", "agent-sandbox-claude-1",
            "--start-id", "a1b2c3", "--workspaces-as-given"]


@pytest.fixture(scope="module")
def same_version():
    return backend.help_options(real_help())


def test_the_hidden_options_are_missing_from_help_and_known_as_internal(same_version):
    assert not {"--tmux-socket-dir", "--pod-name", "--start-id", "--workspaces-as-given"} & same_version
    assert backend.without_internal(["--mode", "high", *INTERNAL, "--", "--pod-name"]) == \
        ["--mode", "high", "--", "--pod-name"], "the agent's own arguments stay as they are"


def board_page(sai, monkeypatch, known):
    from sandbox_ai_app.board_view import BoardPage
    started = []
    page = BoardPage(sai, lambda argv, title, embedded=None, cwd=None: started.append((argv, title, cwd)),
                     lambda: {"board_grid": 20})
    monkeypatch.setattr(sai, "host_launch_options", lambda name, agent, fresh=False: set(known))
    monkeypatch.setattr(sai, "host_dry_run", lambda host, agent, argv: ({"on": host}, ""))
    chosen(page.host_choice, "ct1")
    page.check()
    page.started_argv = started
    return page


@needs_sai
def test_a_host_of_the_same_version_is_never_told_it_lacks_the_launchers_own_options(ui, sai, monkeypatch,
                                                                                     same_version, wait):
    """The user's case: a start taken onto the Board with the launcher's own options of a recorded start: they do not
    stay on the Board, and the start on a host whose --help hides them goes - without them (each start gets its own)."""
    page = board_page(sai, monkeypatch, same_version)
    page.take_start("claude", ["--workspace", "/srv/project", *INTERNAL])
    assert not any(word in INTERNAL for word in B.start_argv(sai, page.board)[1])
    page.board.extra += INTERNAL  # (an older board file that kept them)
    widgets.SHOWN.clear()
    page.start(embedded=True)
    assert wait(lambda: page.started_argv), widgets.SHOWN
    assert not any("does not know these options" in text for _, text, *_ in widgets.SHOWN), widgets.SHOWN
    argv = page.started_argv[-1][0]
    assert argv[:3] == ["ssh", "-tt", "ct1"]
    sent = " ".join(argv)
    assert "--tmux-socket-dir" not in sent and "--pod-name" not in sent and "--start-id" not in sent


@needs_sai
def test_an_older_host_names_only_the_humans_option_and_offers_its_update(ui, sai, monkeypatch, same_version, wait):
    """A host truly older (no --toolchain): only that option is named - not the launcher's own ones - and "Update
    sandbox-ai on ct1" is one click; updated, the start goes."""
    known = [same_version - {"--toolchain"}]
    page = board_page(sai, monkeypatch, same_version - {"--toolchain"})
    monkeypatch.setattr(sai, "host_launch_options", lambda name, agent, fresh=False: set(known[-1]))
    updated = []

    def update(name, **kw):
        updated.append(name)
        known.append(same_version)
        return {"before": "0.2.80", "after": "0.2.85", "changed": True, "error": None}
    monkeypatch.setattr(sai, "host_update", update)
    page.take_start("claude", ["--workspace", "/srv/project", "--toolchain", "go"])
    page.board.extra += INTERNAL
    from sandbox_ai_app import board_view
    asked, answers = [], [False]
    monkeypatch.setattr(board_view, "confirm", lambda parent, title, text, accept, **kw: (
        asked.append((title, text, accept)), answers[-1])[1])
    page.start(embedded=True)
    assert wait(lambda: asked), widgets.SHOWN
    (title, said, accept), = asked
    assert "--toolchain" in said and not any(word in said for word in INTERNAL), said
    assert accept == "Update sandbox-ai on ct1"
    assert not page.started_argv and not updated
    answers.append(True)  # Update sandbox-ai on ct1
    page.start(embedded=True)
    assert wait(lambda: page.started_argv), widgets.SHOWN
    assert updated == ["ct1"]
    assert page.started_argv and page.started_argv[-1][0][:3] == ["ssh", "-tt", "ct1"], widgets.SHOWN


# -- class review R1-3: one list of the launcher's own options, in the app too --


@needs_sai
def test_the_apps_internal_options_are_the_launchers_own(sai):
    """The app's list is the launcher's (hidden_options), never a hand-kept one; before a launcher is read, the
    app's fallback says the same."""
    launcher = sai.launcher
    fallback = dict(backend.INTERNAL_OPTIONS)
    sai.parser_actions()
    assert backend.INTERNAL_OPTIONS == dict(launcher.INTERNAL_OPTIONS)
    assert list(backend.HIDDEN_KNOWN) == list(launcher.HUMAN_HIDDEN)
    assert fallback == backend.INTERNAL_OPTIONS, "the app's fallback drifted from sandbox-ai's hidden_options"


@needs_sai
def test_a_preset_document_never_carries_an_internal_option(sai):
    """A preset imported into the app (a file, the store: not yours) with --dns-lists-allow lifted every DNS
    blocklist for the names it chose: each of the launcher's own options is refused by name."""
    from sandbox_ai_app import presets as PR
    sai.parser_actions()
    flags = {o for action in sai.parser_actions() if action.nargs == 0 for o in action.option_strings}
    for option in sai.launcher.INTERNAL_OPTIONS:
        document = {"format": PR.FORMAT, "version": 1, "id": "one-option", "title": "One option",
                    "options": [option] if option in flags else [option, "x.example.org"]}
        with pytest.raises(ValueError, match=option):
            PR.from_document(sai, document)


@needs_sai
def test_the_boards_check_never_sends_the_launchers_own_options(ui, sai, monkeypatch, same_version, wait):
    """B13 of R1-3: only the start stripped them; the Board's dry run (its verdict) and its fix plan sent an older
    board's --start-id, --last-config ... to the host, so the check was not the start."""
    page = board_page(sai, monkeypatch, same_version)
    page.take_start("claude", ["--workspace", "/srv/project"])
    page.board.extra += [*INTERNAL, "--last-config", "--dns-lists-allow", "evil.example.org"]
    checked = []
    monkeypatch.setattr(sai, "host_dry_run", lambda host, agent, argv: (checked.append(list(argv)), ({"on": host}, ""))[1])
    page.host_known.clear()
    page.check()
    assert wait(lambda: checked), widgets.SHOWN
    for argv in (*checked, B.launcher_argv(sai, page.board, local=False), B.check_argv(sai, page.board)):
        assert not [word for word in argv if word.partition("=")[0] in backend.INTERNAL_OPTIONS], argv
        assert "evil.example.org" not in argv and "--workspace" in argv
