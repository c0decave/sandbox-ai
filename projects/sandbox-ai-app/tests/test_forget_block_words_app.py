"""Review 2026-12-21 r5 I2: Forget… of a "blocked always" entry said only "Sandboxes running now keep what they
already allowed" - a running sandbox keeps REFUSING a forgotten block until it ends (its blocked lists are read at its
start). The question says that for a block."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, i18n, pages  # noqa: E402

from test_approvals_buttons import env, page  # noqa: E402,F401


def asked(page, monkeypatch, *rows_selected):
    from PySide6.QtCore import QItemSelectionModel
    said = []
    monkeypatch.setattr(pages, "ask_first", lambda parent, action, title, text, accept, **kw: said.append(text) or False)
    flags = QItemSelectionModel.SelectionFlag
    page.always.clearSelection()
    for row in rows_selected:
        page.always.selectionModel().select(page.always.model().index(row, 0), flags.Select | flags.Rows)
    page.forget()
    return said[-1]


def test_forget_of_a_block_says_running_sandboxes_keep_refusing_it(env, qapp, page, monkeypatch):
    rows = backend.remembered_rows({"/srv/app": {"hosts": ["a.example"], "blocked_hosts": ["evil.example"]}})
    page.always_ready(page.always_token, rows, None)
    kinds = [kind for _, _, kind in rows]
    blocked, allowed = kinds.index("blocked-host"), kinds.index("host")
    text = asked(page, monkeypatch, blocked)
    assert "keep refusing it until they end" in text and "already allowed" not in text, text
    text = asked(page, monkeypatch, allowed)
    assert "already allowed until they end" in text and "refusing" not in text, text
    text = asked(page, monkeypatch, blocked, allowed)
    assert "keep what they already allowed, and refusing what was blocked, until they end" in text, text


def test_german(qapp):
    i18n.set_language("de")
    try:
        assert "weiter ab, bis sie enden" in i18n.tr(
            "Forget the block of {entry} for {project}? The project's next sandboxes ask again. Sandboxes running now "
            "keep refusing it until they end (allow it there on the Blocked tab).", entry="e", project="p")
    finally:
        i18n.set_language("en")
