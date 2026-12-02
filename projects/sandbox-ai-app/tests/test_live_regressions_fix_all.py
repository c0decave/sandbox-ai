"""What the user ran into on the Board on 2026-11-29, through the app's real code path (offscreen; only the host's
sandbox-ai answered by a stand-in). One test per report, its words quoted.

"wenn was fehlt oder verkehrt ist wird oft nur z.b. ein mcp angezeigt, bis das problem behoben ist, dann der zweite..."
"wenn es im board probleme gibt gibt es den text in rot, oft geht er über den screen und man kann den rest nicht lesen
-> am besten dann ... machen und bei doppelklick window öffnen das fehler beschreibt und anbietet ihn zu fixen" """
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402

from sandbox_ai_app import backend, board as B, board_problems, widgets  # noqa: E402
from test_fix_all_app import ADB, FOLDER, GO, MOUNT, local, ran, refusing  # noqa: E402,F401
from test_fix_plan_app import asked, planned, ready  # noqa: E402,F401
from test_remote_chooser import driven, host, rows, select  # noqa: E402,F401
from test_remote_mcp_folder import added, answer, at_once, lab, on_lab  # noqa: E402,F401
from test_remote_paths import board, open_button, sai, shown_project, workspaces  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

NO_ADB = ("agent-sandbox: --service service: no image adb of yours; it is one of sandbox-ai's own Containerfiles, "
          "built once with: sandbox-ai images build-image adb --builtin adb (the app's start builds it when needed, "
          "after asking), or give image=NAME of one of yours; your images: none yet; see sandbox-ai images list")
UNKNOWN = ("agent-sandbox: Unknown MCP server: search, fetch; defined: axross, cfr, demo, duckduckgo, ffuf, frida, "
           "jadx, playwright, radare2, smali, yara. {file} defines search, fetch, but this start reads no project "
           "file there (it is started with --no-config): start it without --no-config once that file is trusted "
           "(sandbox-ai wizard trust FILE); add a server with sandbox-ai mcp add (sandbox-ai mcp catalog lists the "
           "catalogs' servers), or start without it")


def test_mount_source_unavailable_and_what_else_is_missing_is_one_list_with_fix_all(on_lab, planned, monkeypatch):
    """User: 'Der Launcher lehnt ab: agent-sandbox: Mount source unavailable: --mount /work/apk:/mnt/apks:ro:
    /work/apk is not there ... <--- warum wird das nicht zur laufzeit erstellt???' and 'wenn was fehlt oder verkehrt
    ist wird oft nur z.b. ein mcp angezeigt, bis das problem behoben ist, dann der zweite...'. Start reads
    everything the start lacks on its host at once, asks ONE question that lists all of it (Fix all, Choose…,
    Cancel), makes it there - the folder too - and starts."""
    shown = ready(on_lab, planned)
    planned.plan = [dict(FOLDER), dict(ADB), dict(GO)]
    refusing(shown, planned, MOUNT.replace("/srv/apk", "/work/apk"))
    answer(planned, monkeypatch)
    shown.start()
    (text, keys), = asked(planned)
    assert keys == ["all", "choose"]
    assert all(f"{number}. " in text for number in (1, 2, 3)), text
    assert ("lab", "folder", "create", "--", "/srv/apk") in ran(planned)
    assert len(ran(planned)) == 3 and len(shown.started) == 1, (ran(planned), widgets.SHOWN)


def test_no_image_adb_of_yours_is_what_start_offers_not_a_red_refusal(on_lab, planned, monkeypatch):
    """User: 'Der Launcher lehnt ab: agent-sandbox: --service service: no image adb of yours; it is one of
    sandbox-ai's own Containerfiles, built once with: sandbox-ai images build-image adb --builtin adb (the app's
    start builds it when needed, after asking), ...'. The Board said the launcher's refusal in red although its start
    offers the build: now it says what is not there yet and that Start asks and makes it, and Start does."""
    shown = ready(on_lab, planned)
    planned.plan = [dict(ADB)]
    refusing(shown, planned, NO_ADB, own=(ADB,))
    assert shown.verdict.text().startswith("Not there yet: the service image adb"), shown.verdict.text()
    assert shown.verdict.property("role") == "notice-warn"
    answer(planned, monkeypatch)
    shown.start()
    assert ran(planned) == [("lab", "images", "build-image", "adb", "--builtin", "adb")]
    assert len(shown.started) == 1, widgets.SHOWN


def test_unknown_mcp_server_search_fetch_the_board_takes_them_from_the_project_file(qapp, local, monkeypatch):
    """User: 'aber search und fetch fehlt angeblich Der Launcher lehnt ab: agent-sandbox: Unknown MCP server: search,
    fetch; defined: ... …/qwen-next-test/.sandbox-ai.json defines search, fetch, but this start reads no project file
    there (it is started with --no-config)'. The board came from a session's options (its --mcp search --mcp fetch
    were the project file's), so its Start named them to a start with --no-config. Start now takes them as the
    project's own - read from its trusted file - and starts from that file."""
    from sandbox_ai_app.board_view import BoardPage
    view = BoardPage(local, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        made = B.from_argv(local, "claude", ["--mcp", "search", "--mcp", "fetch"], [],
                           workspaces=[str(local.project)])
        view.set_board(made, str(local.project))
        view.check_timer.stop()
        assert B.project_servers(view.board) == [] and "--no-config" in view.prerequisite_argv()
        said = UNKNOWN.format(file=local.project / ".sandbox-ai.json")
        view.launcher_found = B.launcher_problems(view.board, said)
        view.launcher_state = view.board.state()
        assert view.launcher_found, "the launcher's refusal is a finding of the board"
        started = []
        monkeypatch.setattr(view, "check_prerequisites", lambda *a, **k: False)
        monkeypatch.setattr(view, "start_now", lambda servers, embedded, session: started.append(servers) or True)
        monkeypatch.setattr(view, "images_unread", lambda then: False)
        monkeypatch.setattr(view, "shared_unasked", lambda then: False)
        view.start()
        assert started == [["search", "fetch"]], (started, widgets.SHOWN)
        assert "search" not in view.prerequisite_plan_argv(), "no start names them without their file any more"
        assert "--no-config" not in B.file_start_argv(local, view.board)
    finally:
        view.close()
        view.deleteLater()


def test_the_boards_red_text_is_one_line_and_a_double_click_describes_it_and_offers_the_fix(on_lab, planned,
                                                                                           monkeypatch):
    """User: 'wenn es im board probleme gibt gibt es den text in rot, oft geht er über den screen und man kann den
    rest nicht lesen -> am besten dann ... machen und bei doppelklick window öffnen das fehler beschreibt und
    anbietet ihn zu fixen'. A finding is one line cut with "…" (its whole text the tooltip); a double click - and
    Details… of the context menu - opens a window with the whole description, what fixes it, and Fix…."""
    shown = ready(on_lab, planned)
    planned.plan = [dict(FOLDER)]
    refusing(shown, planned)
    long = ("MCP server playwright: mount /out lies in a folder that is far too long to fit into any list on any "
            "screen " * 5).strip()
    node = shown.board.of_kind("mcp")[0].id
    shown.launcher_found = [B.Problem("error", long, node)]
    shown.launcher_state = shown.board.state()
    shown.fill_findings()
    listed = shown.findings
    assert listed.textElideMode() == Qt.TextElideMode.ElideRight
    assert listed.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    item = next(listed.item(row) for row in range(listed.count()) if "far too long" in listed.item(row).text())
    assert long in item.toolTip()
    listed.setCurrentItem(item)
    assert "Details…" in [action.text() for action in widgets.menu_of(listed).actions()]
    monkeypatch.setattr(board_problems, "background", at_once)
    listed.itemDoubleClicked.emit(item)
    window = shown.problem_details
    assert window.view.toPlainText() == long
    assert "1. the folder /srv/apk" in window.lacking.text() and not window.fix_button.isHidden()
    answer(planned, monkeypatch)
    window.fix_button.click()
    assert ran(planned) == [("lab", "folder", "create", "--", "/srv/apk")] and shown.started == []
