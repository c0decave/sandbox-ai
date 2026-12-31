"""Performance and RAM rounds before 0.2.91 (the app's start and its first minute): counts, never tight timings.

- The Help page made after the first paint (or when first asked for) is made once: its first section's screenshot
  asked the window for the Help page itself while it was being made, which made another one - about a hundred Help
  pages deep, until Python's recursion limit ended it (8 s of the main thread and ~80 MiB, each level grabbing the whole
  workspace and redrawing the Board).
- The Help's picture of another page leaves the Board alone: no arrange, no dry run of an unchanged board.
- The intro, while it covers the window whole, is opaque: the page under it is not painted again at every frame.

RAM round:
- The intro that has ended keeps none of its pictures: the window keeps the Intro (to know it is over), and with it
  its renderer's background, layers, sprites and texts at the window's size (+16 MiB for the whole run); what they
  took is given back to the system once (glibc's malloc_trim: it keeps freed heap otherwise; 327 -> 316 MiB).
- A label's text is checked for a full disk in the languages the app has spoken in this run: the Polish and Finnish
  texts (8.6 MiB) were read at the first label of every start in English or German.
"""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, widgets  # noqa: E402

from test_projects import close, env  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def make_lazy(monkeypatch):
    from sandbox_ai_app import terminal
    from sandbox_ai_app.ui import MainWindow
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    w = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0, lazy=True)
    if w.tray is not None:
        w.tray.hide()
        w.tray = None
    return w


def test_the_help_page_made_after_the_start_is_made_once(qapp, env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    from sandbox_ai_app import help_shots, help_view
    made, grabs = [], []
    original_init, original_grab = help_view.HelpPage.__init__, help_shots.grab_page

    def counted_init(self, *args, **kwargs):
        made.append(1)
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(help_view.HelpPage, "__init__", counted_init)
    monkeypatch.setattr(help_shots, "grab_page", lambda *a, **k: grabs.append(a[1]) or original_grab(*a, **k))
    w = make_lazy(monkeypatch)
    try:
        w.resize(1200, 800)
        w.show()
        assert w.built("help") is None
        page = w.build_page("help")
        assert len(made) == 1, f"{len(made)} Help pages made for one"
        assert len(grabs) <= 1, f"{len(grabs)} screenshots of the window for one Help page"
        assert w.help is page and w.isAncestorOf(page), "the Help page made is the one in the window"
        w.show_page("help")  # shown: its section drawn with the window's picture as before
        assert w.current_page() == "help" and w.pages.currentWidget() in (page, w.pages.frame_of(page))
    finally:
        close(w)


def test_a_page_asked_for_while_it_is_made_is_not_there_yet(qapp, env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    w = make_lazy(monkeypatch)
    try:
        asked = []
        original = w.page_makers["kits"]

        def maker():
            asked.append(hasattr(w, "kits"))  # (the window's self.kits while kits is made: no second one)
            return original()

        w.page_makers["kits"] = maker
        page = w.kits
        assert asked == [False] and w.built("kits") is page
    finally:
        close(w)


def test_a_screenshot_for_the_help_leaves_the_board_unchecked(qapp, env, monkeypatch):  # noqa: F811
    """The Help's picture of another page shows that page for the moment and the Board again right after (nothing is
    painted in between): the Board was arranged again and the launcher asked for its verdict anew - a dry run (a
    Python start) for a board that did not change, at every start (the Help page's first picture) and every theme
    change."""
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    from sandbox_ai_app import help_shots
    w = make_lazy(monkeypatch)
    try:
        w.resize(1200, 800)
        w.show()
        w.show_page("board")
        qapp.processEvents()
        w.build_page("kits")
        w.board.check_timer.stop()
        refreshed = []
        monkeypatch.setattr(w.board, "refresh", lambda: refreshed.append(1))
        for _ in range(3):
            assert help_shots.capture(w, "kits", []) is not None
        assert w.current_page() == "board" and w.pages.currentWidget() in (w.board, w.pages.frame_of(w.board))
        assert refreshed == [] and not w.board.check_timer.isActive(), "no new verdict asked for an unchanged board"
        w.show_page("kits")
        w.show_page("board")  # switched to by the human: arranged and checked, as before
        assert refreshed
    finally:
        close(w)


def test_an_intro_that_ended_keeps_none_of_its_pictures(qapp):
    from PySide6.QtWidgets import QWidget
    from sandbox_ai_app import intro
    window = QWidget()
    window.resize(1200, 800)
    window.show()
    try:
        for ends in ("time", "skip"):
            played = intro.play(window, {"intro": True}, force=True)
            played.grab()  # (a frame painted: its background and sprites made)
            assert played.renderer.background is not None
            done = []
            played.finished.connect(lambda: done.append(True))
            if ends == "time":
                played.duration = 0
                played.tick()
            else:
                played.skip()
            assert done == [True] and played.over
            assert played.renderer is None, f"an intro ended by {ends} keeps its renderer and its pictures"
            played.update()
            qapp.processEvents()  # (a paint asked for after the end: nothing drawn, no error)
    finally:
        window.close()
        window.deleteLater()


def test_an_intro_that_ended_gives_its_memory_back_once(qapp, monkeypatch):
    from PySide6.QtWidgets import QWidget
    from sandbox_ai_app import intro
    trimmed = []
    monkeypatch.setattr(intro, "give_back_freed_memory", lambda: trimmed.append(1) or True)
    monkeypatch.setattr(intro, "GIVE_BACK_MS", 0)
    window = QWidget()
    window.resize(600, 400)
    window.show()
    try:
        played = intro.play(window, {"intro": True}, force=True)
        played.grab()
        played.skip()
        played.skip()  # (ended once)
        deadline = __import__("time").monotonic() + 5
        while not trimmed and __import__("time").monotonic() < deadline:
            qapp.processEvents()
        assert trimmed == [1]
    finally:
        window.close()
        window.deleteLater()


def test_freed_memory_is_given_back_only_where_the_c_library_can():
    import sys
    from sandbox_ai_app import intro
    done = intro.give_back_freed_memory()  # (glibc: malloc_trim; macOS, musl: nothing, no error)
    assert done in (True, False)
    if sys.platform == "darwin":
        assert done is False


def test_a_full_disk_is_recognised_without_reading_languages_never_shown():
    import errno
    import subprocess
    import sys
    script = (
        "import sys\n"
        "from sandbox_ai_app import files, i18n, widgets\n"
        "i18n.set_language('en')\n"
        "assert not widgets.no_room('Started: claude-1')\n"
        "assert widgets.no_room('/w: [Errno 28] No space left on device')\n"
        f"assert widgets.no_room(files.error_words(OSError({errno.ENOSPC}, 'No space left on device', '/y')))\n"
        "i18n.set_language('de')\n"
        f"assert widgets.no_room(files.error_words(OSError({errno.ENOSPC}, 'No space left on device', '/y')))\n"
        "print(sorted(m for m in sys.modules if m.startswith('sandbox_ai_app.lang.')))\n"
        "i18n.set_language('pl')\n"
        f"said = files.error_words(OSError({errno.ENOSPC}, 'No space left on device', '/y'))\n"
        "i18n.set_language('en')\n"
        "assert widgets.no_room(said), said  # (said in Polish earlier in this run: still recognised)\n"
        "print('ok')\n")
    out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert out.returncode == 0, out.stderr[-2000:]
    loaded, ok = out.stdout.strip().splitlines()[-2:]
    assert loaded == "[]" and ok == "ok", out.stdout


@pytest.mark.parametrize("which", ["classic", "glass", "city", "vault"])
def test_the_page_under_the_intro_is_not_painted_while_the_intro_covers_it(qapp, which):
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
    from sandbox_ai_app import intro
    window = QWidget()
    QVBoxLayout(window).addWidget(QLabel("the page under the intro"))
    window.resize(500, 320)
    window.show()
    painted = []

    class Count(QObject):
        def eventFilter(self, watched, event):  # noqa: N802
            if event.type() == QEvent.Type.Paint:
                painted.append(1)
            return False

    counter = Count()
    under = window.findChild(QLabel)
    under.installEventFilter(counter)
    try:
        played = intro.Intro(window, reduced=False, which=which)
        played.start()
        played.timer.stop()  # (the frames asked for below, one by one)
        middle = next(t / 10 for t in range(1, int(played.duration * 10))
                      if played.covers(t / 10) and played.covers(t / 10 + 0.5))
        for step, at in enumerate([middle, middle + 0.1, middle + 0.2]):
            played.elapsed = lambda at=at: at
            played.tick()
            if step == 0:
                qapp.processEvents()
                painted.clear()  # (the frame that made it opaque may still paint under it)
            played.repaint()
        assert played.testAttribute(intro.Qt.WidgetAttribute.WA_OpaquePaintEvent)
        assert painted == [], f"the page under {which} painted {len(painted)} times while covered"
        fading = next(t / 100 for t in range(1, int(played.duration * 100)) if not played.covers(t / 100)
                      and t / 100 > middle)
        played.elapsed = lambda: fading
        played.tick()
        assert not played.testAttribute(intro.Qt.WidgetAttribute.WA_OpaquePaintEvent), "a fade shows the app again"
        played.repaint()
        assert painted, "the page under a fading intro is painted (it shows through)"
        played.skip()
    finally:
        under.removeEventFilter(counter)
        window.close()
        window.deleteLater()
