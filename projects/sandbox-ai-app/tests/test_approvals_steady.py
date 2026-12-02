"""User 2026-11-28 (their 0.2.22): "Freigaben-Fenster in der App: wenn eine Freigabe kommt, verrutscht das Fenster
immer von oben nach unten und andersherum". What the human reads or is about to click never moves because a question
arrived, was answered or timed out, or because another one was selected:

- the Approvals page: the list of questions and every answer button keep their place and size through a question's
  whole life (measured before: a line "Nothing is waiting" that went away, the Details button, a Details box that
  opened by itself and an Undo button that came and went moved the buttons up to 204 px; the line "Open in your
  browser: ..." above the list moved the list down 44 px; the Allow buttons changed their order with the kind);
- a click whose press came just after the question it would answer appeared (or changed) answers nothing;
- the Questions window keeps its place and size while it is hidden and shown again, and at the next start;
- a shown toast never moves: a new one takes a free place, a closed one leaves its place free;
- the Operator's Approvals pane comes in by itself once: closed by the human, a new question does not push it in
  again (tests/test_operator_use.py)."""
import json
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QSize, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend, i18n, notifications as N, pages, terminal, theme, widgets  # noqa: E402
from test_ui import env  # noqa: E402,F401 - the isolated home of the UI tests


def settle(qapp):
    qapp.processEvents()
    for _ in range(5):
        QCoreApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
        qapp.processEvents()


def now(offset=0):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + offset))


def fake_run(env, name="opencode-1"):  # noqa: F811
    directory = env / "runtime" / "sandbox-ai" / "runs" / name
    (directory / "approvals").mkdir(parents=True)
    (env / "project").mkdir(exist_ok=True)
    (directory / "run.json").write_text(json.dumps({
        "run": name, "agent": "opencode", "backend": "podman", "workspace": str(env / "project"), "pid": os.getpid(),
        "session": None, "session_dir": str(env / "s" / name), "started": "2026-11-19T04:00:00Z", "proxy": True,
        "ask": "on", "ask_timeout": 60}))
    return directory / "approvals"


# One question of every kind the page shows its own way: a connection and a lookup (Allow for this run is their main
# answer), a request with its URL, a tool call whose arguments the line shortens (its Details open by themselves), a
# page to open (its URL line), the secret guard's warning, a decoy file touched (Details open by themselves).
KINDS = (
    ("connect", {"kind": "connect", "destination": "192.0.2.7:8443", "address": "192.0.2.7", "port": 8443}),
    ("dns", {"kind": "dns", "name": "cdn.example.net"}),
    ("http", {"kind": "http", "method": "POST", "url": "https://registry.example.org/x", "rule": "writes",
              "ruleset": "rules.json"}),
    ("mcp", {"kind": "mcp", "server": "bsky", "tool": "post", "rule": "posts", "ruleset": "rules.json",
             "arguments": "{\"text\": \"" + "x" * 280 + "…",
             "arguments_full": json.dumps({"text": "x" * 900}, indent=2)}),
    ("browser", {"kind": "browser", "url": "https://example.org/login?state=" + "a" * 120}),
    ("secret", {"kind": "http", "method": "POST", "url": "https://paste.example.org/new", "rule": "writes",
                "ruleset": "rules.json", "secret": {"host": "paste.example.org", "found": [
                    {"id": "aws", "kind": "aws-key", "label": "AWS access key", "where": "body",
                     "encoding": "plain"}]}}),
    ("canary", {"kind": "canary", "canary": "aws-keys", "summary": "a decoy file was read: ~/.aws/credentials"}),
)


@pytest.fixture
def made_window(qapp, env, monkeypatch):  # noqa: F811
    """A main window made in the language asked for (made() after i18n.set_language)."""
    from sandbox_ai_app.ui import MainWindow
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    made = []

    def make():
        window = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
        if window.tray is not None:
            window.tray.hide()
            window.tray = None
        made.append(window)
        return window
    yield make
    for window in made:
        window.shutdown()
        window.close()
        window.deleteLater()
    i18n.set_language("en")


def rect_in(window, widget):
    if not widget.isVisibleTo(window):
        return None
    corner = widget.mapTo(window, QPoint(0, 0))
    return (corner.x(), corner.y(), widget.width(), widget.height())


def answers(page):
    return (page.allow_button, page.allow_run_button, page.allow_always_button, page.allow_name_button,
            page.deny_button, page.deny_once_button, page.block_button, page.ask_again_button)


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize("size", ["1280x800", "smallest"])
def test_the_list_and_the_answers_never_move_through_a_questions_life(qapp, env, made_window,  # noqa: F811
                                                                     language, size):
    i18n.set_language(language)
    window = made_window()
    window.show_page("approvals", raise_window=False)
    window.resize(window.minimumSizeHint() if size == "smallest" else QSize(1280, 800))
    window.show()
    settle(qapp)
    page = window.approvals
    run = fake_run(env)
    seen = {}

    def check(state):
        settle(qapp)
        places = {"the list": rect_in(window, page.open), **{b.accessibleName() or b.text(): rect_in(window, b)
                                                               for b in answers(page)}}
        for name, place in places.items():
            assert place is not None, f"{state}: {name} is not shown"
            first = seen.setdefault(name, (state, place))
            assert place == first[1], f"{state}: {name} moved from {first[1]} ({first[0]}) to {place}"
    check("no question")
    for n, (kind, fields) in enumerate(KINDS, 1):
        ident = f"176350000{n}-7-{n}"
        (run / f"{ident}.json").write_text(json.dumps({"id": ident, "time": now(), "timeout": 60, **fields}))
        page.poll()
        check(f"a question arrived: {kind}")
        if n == 1:
            assert page.current() is not None, "the one question is ready to answer"
    for row in range(page.open.rowCount()):
        page.open.clearSelection()
        page.open.selectRow(row)
        check(f"row {row} selected: {page.current()[1].get('kind')}")
    # Answered (the note "Allowed for this run" and Undo), Undo gone again.
    page.open.clearSelection()
    page.open.selectRow(0)
    entry = page.current()
    (run / f"{entry[1]['id']}.done").write_text(json.dumps({"decision": "allow", "scope": "run"}))
    page.answered((0, "allowed", ""), None, "allow", "run", pages.LOCAL, None, page.key_of(entry), entry=entry,
                  batch=getattr(page, "undo_batch", 0), was_open=True)
    assert page.undo_button.isVisible()
    check("one answered")
    page.undo_button.hide()
    check("Undo gone")
    # One timed out: asked long ago.
    ident = "1763500009-7-9"
    (run / f"{ident}.json").write_text(json.dumps({"id": ident, "time": now(-600), "timeout": 60, **KINDS[0][1]}))
    page.poll()
    check("one timed out")
    for path in run.glob("*.json"):
        path.unlink()
    page.poll()
    check("none left")
    for index in range(page.state_tabs.count()):
        page.state_tabs.setCurrentIndex(index)
        check(f"tab {page.state_tabs.tabText(index)}")
    page.state_tabs.setCurrentIndex(0)
    for index in range(page.host_filter.count()):
        page.host_filter.setCurrentIndex(index)
        check(f"questions from {page.host_filter.itemText(index)}")


def test_the_allow_buttons_keep_their_order_the_main_one_is_emphasised(env, qapp):  # noqa: F811
    page = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    try:
        run = fake_run(env)
        for n, (kind, fields) in enumerate(KINDS[:3], 1):
            (run / f"176350000{n}-7-{n}.json").write_text(json.dumps({"id": f"176350000{n}-7-{n}", "time": now(),
                                                                      "timeout": 60, **fields}))
        page.poll()
        layout = page.allow_button.parentWidget().layout()
        for row, main in ((0, page.allow_run_button), (1, page.allow_run_button), (2, page.allow_button)):
            page.open.clearSelection()
            page.open.selectRow(row)
            order = [layout.itemAt(i).widget() for i in range(3)]
            assert order == [page.allow_button, page.allow_run_button, page.allow_always_button], "never re-ordered"
            assert [b for b in order if b.property("role") == "primary"] == [main], "the main one is emphasised"
    finally:
        page.timer.stop()
        page.blocked.timer.stop()
        page.deleteLater()


def test_a_click_pressed_as_its_question_appeared_answers_nothing(env, qapp, monkeypatch):  # noqa: F811
    page = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    try:
        sent = []
        monkeypatch.setattr(page, "answer", lambda decision, scope=None, **kwargs: sent.append((decision, scope)))
        page.resize(900, 600)
        page.show()
        run = fake_run(env)
        (run / "1763500001-7-1.json").write_text(json.dumps({"id": "1763500001-7-1", "time": now(), "timeout": 60,
                                                             **KINDS[2][1]}))
        page.poll()  # (the one question: selected by itself, the buttons answer it now)
        assert page.current() is not None
        QTest.mouseClick(page.allow_button, Qt.MouseButton.LeftButton)
        assert sent == [], "a click a moment after the question appeared answered it"
        assert "click again" in page.message.text().lower()
        page.answers_changed_at -= pages.FRESH_CLICK  # (a while later)
        QTest.mouseClick(page.allow_button, Qt.MouseButton.LeftButton)
        assert sent == [("allow", "once")]
        # Another question selected by the human: answered at once (the human chose it); a key is never held back.
        sent.clear()
        page.allow_button.click()
        assert sent == [("allow", "once")], "a programmatic or key click goes through"
    finally:
        page.timer.stop()
        page.blocked.timer.stop()
        page.deleteLater()


def test_the_questions_window_keeps_its_place_and_size(env, qapp, monkeypatch):  # noqa: F811
    from sandbox_ai_app.state import State
    page = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    try:
        store = State(env / "state.json")
        page.keep_details(store)
        run = fake_run(env)
        (run / "1763500001-7-1.json").write_text(json.dumps({"id": "1763500001-7-1", "time": now(), "timeout": 60,
                                                             **KINDS[0][1]}))
        page.poll()
        window = page.questions_window = pages.QuestionsWindow(page)
        window.show_questions()
        window.show()
        window.setGeometry(40, 60, 700, 340)  # (inside the offscreen screen: 800 x 600)
        settle(qapp)
        placed = window.geometry()
        (run / "1763500002-7-2.json").write_text(json.dumps({"id": "1763500002-7-2", "time": now(), "timeout": 60,
                                                             **KINDS[3][1]}))
        page.poll()
        window.show_questions()
        window.table.selectRow(1)  # (its arguments box shows)
        settle(qapp)
        assert window.geometry() == placed, "a new question resized or moved the window"
        window.hide()  # (no question left)
        settle(qapp)
        window.show()
        settle(qapp)
        assert window.geometry() == placed, "shown again somewhere else"
        window.hide()
        again = pages.QuestionsWindow(page)
        again.show()
        settle(qapp)
        moved = again.pos() - placed.topLeft()
        assert again.size() == placed.size() and moved.manhattanLength() <= 8, "not kept for the next start"
        again.deleteLater()
    finally:
        page.timer.stop()
        page.blocked.timer.stop()
        page.deleteLater()


@pytest.fixture
def notifier(qapp):
    theme.apply("light")
    shown = N.Notifier(None)
    yield shown
    shown.close_all()
    qapp.processEvents()
    theme.apply("system")


def test_a_shown_toast_never_moves(qapp, notifier):
    first = notifier.show("warning", "sandbox-ai asks: one", "first", seconds=60)
    second = notifier.show("warning", "sandbox-ai asks: two", "second\nwith two lines", seconds=60)
    qapp.processEvents()
    place = first.geometry()
    third = notifier.show("warning", "sandbox-ai asks: three", "third", seconds=60)
    qapp.processEvents()
    assert first.geometry() == place, "a new toast moved the one shown"
    assert not any(a.geometry().intersects(b.geometry()) for a, b in ((first, second), (second, third), (first, third)))
    kept = second.geometry(), third.geometry()
    first.close()
    qapp.processEvents()
    assert (second.geometry(), third.geometry()) == kept, "a closed toast moved the others"
    fourth = notifier.show("warning", "sandbox-ai asks: four", "fourth", seconds=60)
    qapp.processEvents()
    assert fourth.geometry().bottom() == place.bottom(), "the free place (the corner) is taken again"
    assert (second.geometry(), third.geometry()) == kept

