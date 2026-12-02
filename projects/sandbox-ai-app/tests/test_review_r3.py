"""Review round 3 (Board and file manager): each finding through its real entry point, the test written first."""
import os

import pytest

from sandbox_ai_app import help_content, i18n, widgets
from test_files_page import settle, setup  # noqa: F401 - the Files page fixture


def files_help(language):
    section = next(s for s in help_content.SECTIONS if s.id == "page-files")
    return getattr(section.body, language)


@pytest.mark.parametrize("language", ["en", "de"])
def test_the_files_help_names_the_keys_that_reach_the_path_bar_and_the_choosers(language):
    """Ctrl+L (the active pane's path bar), Alt+F1 and Alt+F2 (the left and the right pane's chooser) were added in
    review round 2 and the Help did not say so."""
    text = files_help(language)
    for key in (("Ctrl+L" if language == "en" else "Strg+L"), "Alt+F1", "Alt+F2"):
        assert key in text, f"{language}: the Files help does not name {key}"


@pytest.mark.parametrize("language", ["pl", "fi"])
def test_the_polish_and_finnish_files_help_has_those_keys_too(language):
    from sandbox_ai_app.lang import fi_help, pl_help
    table = {"pl": pl_help, "fi": fi_help}[language].TEXTS
    english = files_help("en")
    bullets = [line for line in english.split("\n") if "Alt+F1" in line]
    assert bullets, "the English bullet is there"
    for bullet in bullets:
        assert bullet in table and all(k in table[bullet] for k in ("Ctrl+L", "Alt+F1", "Alt+F2")), language


# -- the file manager: a connection lost in the middle of a copy --

def test_a_connection_lost_mid_upload_says_which_temporary_file_may_be_left(tmp_path):
    """The partial file of an upload is written under a temporary name; the connection that ended could not remove it
    (nothing can), and the message said only that the connection ended: a hidden .part file of any size stayed on the
    remote system, unsaid."""
    from sandbox_ai_app import remote
    from test_remote import connect
    served = tmp_path / "served"
    served.mkdir()
    root = connect(served)
    count = {"n": 0}

    def source():
        count["n"] += 1
        if count["n"] == 40:
            root.sftp.process.kill()  # (the connection ends in the middle of the file)
        return b"x" * 32768 if count["n"] < 400 else b""
    with pytest.raises(remote.ConnectionLost) as caught:
        root.put(root.path, "big.bin", source, 0o644)
    left = [p.name for p in served.iterdir()]
    assert len(left) == 1 and left[0].endswith(".part"), left  # (what the test stands for: it is left)
    assert "The connection to" in str(caught.value)
    assert left[0] in str(caught.value), str(caught.value)


# -- the Board: another host --

def test_the_plan_of_the_host_before_is_gone_when_another_host_is_chosen(qapp, tmp_path, monkeypatch):
    """host_changed forgets what the launcher of the host before said of this board (findings, refusal, buttons) - but
    not its dry run's plan: the Network part's "Opened by other parts" and the Toolchains' registries went on showing
    the other host's plan (it is the plan of this very board) until this host's own check came."""
    from sandbox_ai_app import backend, board_view, help_view, widgets
    from test_board_mouse import page as board_page  # noqa: F401 (the fixture's own body is used below)
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    page = board_view.BoardPage(backend.SandboxAI(), lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        page.plan_found = (page.board.state(), {"reach": {"opened": [], "closed": []}})
        page.host_changed()
        assert page.plan_found == (None, None)
        lines, _ = page.reach_text()
        assert "moment" in lines[0], lines
    finally:
        page.check_timer.stop()
        page.close()
        widgets.ThreadCall.wait_all(30)


# -- the Board: what the score says of an address --

@pytest.mark.parametrize("value", ["100.64.0.0/10", "100.100.1.5", "100.64.3.0/24"])
def test_the_shared_address_space_of_vpns_is_an_internal_network_not_the_internet(value):
    """100.64.0.0/10 (Tailscale, carrier-grade NAT) is no public address: Python says it is neither private nor
    global, and the /10 was taken for "a large part of the internet"."""
    from sandbox_ai_app import board as B
    level, why = B._network_level(value)
    assert level == "bad" and "internal" in why, why


# -- the Board: the rules table of --allow-http --

def test_a_rule_with_its_methods_cleared_comes_back_in_its_own_columns(qapp):
    """Clearing the Methods cell stored "host  /path"; the inspector, made anew after the change, read it back with the
    path in the Methods column and none in Path."""
    from sandbox_ai_app import board_view
    edit = board_view.RulesEdit([])
    edit.add_row("api.example.org", "GET,HEAD", "/v1/**")
    edit.table.item(0, 1).setText("")
    stored = edit.rules()
    again = board_view.RulesEdit(stored)
    assert [again.table.item(0, column).text() for column in range(3)] == ["api.example.org", "", "/v1/**"]
    assert again.rules() == stored


# -- numbers typed as digits: "²" and "①" are digits for str.isdigit() and no number for int() --

@pytest.mark.parametrize("typed", ["²", "①", "⁵⁴³²"])
def test_a_port_that_is_not_a_number_is_a_finding_not_an_exception(typed):
    """str.isdigit() is true of superscripts and circled digits that int() refuses: Board.problems (every look at a
    board) and the list field's check raised ValueError for a typed or pasted --allow-host-port."""
    from sandbox_ai_app import backend, board as B, list_fields
    sai = backend.SandboxAI()
    board = B.from_argv(sai, "claude", ["--allow-host-port", typed])
    assert any("Not a port" in p.text for p in B.problems(sai, board))
    assert "Not a port" in list_fields.check_port(typed)


def test_a_service_with_a_port_that_is_not_a_number_is_still_written_out():
    from sandbox_ai_app import board as B
    assert B.service_spec({"name": "db", "image": "postgres", "ports": ["²", 5432]}).count("port=") == 1


@pytest.mark.parametrize("typed", ["²", "①"])
def test_the_llm_context_and_idle_time_say_their_range_for_such_digits(typed):
    from sandbox_ai_app import llm_loaded
    for check in (llm_loaded.check_context, llm_loaded.check_ttl):
        with pytest.raises(ValueError) as caught:
            check(typed)
        assert "invalid literal" not in str(caught.value)


# -- the file manager: a cancelled change of owner --

def test_a_cancelled_change_of_owner_says_how_many_were_changed(tmp_path):
    """Give… cancelled in the middle of a folder: what it had changed already was counted nowhere (the delete and the
    size count carry their partial result; the owner change dropped it, and "0 file(s) changed" was all it said)."""
    from sandbox_ai_app import files
    folder = tmp_path / "tree"
    folder.mkdir()
    for number in range(20):
        (folder / f"f{number}").write_text("x")
    root = files.Root(tmp_path, sandbox=False)
    calls = {"n": 0}

    def cancelled():
        calls["n"] += 1
        return calls["n"] > 8
    with pytest.raises(files.Cancelled) as caught:
        root.chown_entry("tree", os.getuid(), -1, recursive=True, cancelled=cancelled)
    assert 0 < caught.value.partial.files < 21, "what was changed before it stopped is on the exception"


# -- the editor: a save in place that failed --

def test_a_save_in_place_that_failed_says_the_file_may_be_half_written(setup, wait):
    """"Write the file itself" is asked first because a cut-short write leaves the file half written; when it failed
    (a full disk, a lost connection) the window said only "Not saved: <error>" - as if the file were as it was."""
    from test_files_manager import editor_of
    page, ws, host, _ = setup
    page.left.open_row(widgets.find_row(page.left.table, "a.txt"))
    window = editor_of(page, wait)
    window.busy(True)
    window.saved(None, OSError(28, "No space left on device"), b"alpha", in_place=True)
    said = window.notice.text()
    assert "No space left" in said and "half written" in said, said
    window.busy(True)
    window.saved(None, OSError(28, "No space left on device"), b"alpha", in_place=False)
    assert "half written" not in window.notice.text(), "a save through a temporary file leaves the file as it was"
