"""A control that cannot do its own action but can fix why (widgets.set_enabled's FIX) - round-3 audit A2, A16.

- A2: the right-click menu's entry of such a button runs the fix, as the mouse does (it ran the button's own action:
  hosts_page said nothing, "What it may reach…" asked a supervisor that does not answer).
- A16: the button is recognisable: the property fix="true" (a dashed border in the status colour "warn" in every
  theme), its tooltip and accessible description say that a click offers the fix.
- A menu entry given as a tuple with a too-old reason, or with its own fix, stays enabled and runs the fix.
"""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QPushButton, QToolButton, QVBoxLayout, QWidget  # noqa: E402

from sandbox_ai_app import backend, i18n, theme, update_offer, widgets  # noqa: E402


def flush(qapp):
    for _ in range(3):
        qapp.processEvents()


@pytest.fixture
def page(qapp):
    holder = QWidget()
    QVBoxLayout(holder)
    holder.ran = []
    holder.button = widgets.button("Reach…", "What it may reach", lambda: holder.ran.append("OWN ACTION"))
    holder.layout().addWidget(holder.button)
    holder.show()
    yield holder
    holder.close()
    holder.deleteLater()


def test_the_context_menu_runs_the_fix_of_a_blocked_button(qapp, page):
    widgets.set_enabled(page.button, False, "It is paused: resume it first.", fix=lambda: page.ran.append("FIX"))
    menu = widgets.context_menu(page, [page.button])
    entry = menu.actions()[0]
    assert entry.isEnabled() and entry.text() == "Reach…"
    entry.trigger()
    flush(qapp)
    assert page.ran == ["FIX"], "the fix, as a click of the mouse does"
    widgets.set_enabled(page.button, True)
    menu2 = widgets.context_menu(page, [page.button])
    menu2.actions()[0].trigger()
    flush(qapp)
    assert page.ran == ["FIX", "OWN ACTION"]
    for used in (menu, menu2):
        used.deleteLater()


def test_a_button_with_a_menu_and_a_fix_is_one_entry_that_runs_the_fix(qapp, page):
    from PySide6.QtWidgets import QMenu
    tool = QToolButton()
    tool.setText("Add")
    drop = QMenu(tool)
    drop.addAction("Kit…", lambda: page.ran.append("KIT"))
    tool.setMenu(drop)
    page.layout().addWidget(tool)
    flush(qapp)
    widgets.set_enabled(tool, False, "It is paused: resume it first.", fix=lambda: page.ran.append("FIX"))
    menu = widgets.context_menu(page, [tool])
    entry = menu.actions()[0]
    assert entry.menu() is None and entry.isEnabled()
    entry.trigger()
    flush(qapp)
    assert page.ran == ["FIX"]
    menu.deleteLater()


def test_a_button_that_asks_its_fix_is_marked_and_says_so(qapp, page):
    plain = page.button.toolTip()
    widgets.set_enabled(page.button, False, "It is paused: resume it first.", fix=lambda: None)
    assert page.button.property("fix") == "true"
    assert "It is paused: resume it first." in page.button.toolTip()
    assert widgets.FIX_HINT() in page.button.toolTip()
    assert widgets.FIX_HINT() in page.button.accessibleDescription()
    widgets.set_enabled(page.button, True)
    assert not page.button.property("fix")
    assert page.button.toolTip() == plain and page.button.accessibleDescription() == ""
    widgets.set_enabled(page.button, False, "Only for sessions.")
    assert not page.button.isEnabled() and not page.button.property("fix")
    assert "Only for sessions." in page.button.toolTip() and widgets.FIX_HINT() not in page.button.toolTip()


def test_every_theme_draws_the_mark(qapp):
    for name in theme.THEMES:
        theme.apply(name, qapp)
        sheet = theme.stylesheet()
        assert 'QPushButton[fix="true"]' in sheet and 'QToolButton[fix="true"]' in sheet, name
        rule = sheet.split('QToolButton[fix="true"]', 1)[1].split("}", 1)[0]
        assert "dashed" in rule and theme.data()["status"]["warn"] in rule, name


def test_a_menu_entry_with_a_too_old_reason_offers_the_update(qapp, page, monkeypatch):
    monkeypatch.setattr(backend, "TOO_OLD_SAID", {})
    ran = []
    monkeypatch.setattr(update_offer, "run", lambda parent, sai, host, then=None, from_here=False:
                        ran.append((host, then)) or True)
    page.sai = type("Sai", (), {"secrets_unlock": lambda *_: (0, "", ""), "directory": "/nonexistent"})()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    why = i18n.tr("This sandbox-ai writes no reports yet: update it (sandbox-ai update).")
    menu = widgets.context_menu(page, [("Reports…", False, why, lambda: page.ran.append("REPORTS"))])
    entry = menu.actions()[0]
    assert entry.isEnabled(), "the update is its fix: never a greyed 'update it'"
    assert widgets.FIX_HINT() in entry.toolTip()
    entry.trigger()
    flush(qapp)
    assert ran and ran[0][0] == "local"
    ran[0][1]()
    assert page.ran == ["REPORTS"], "after the update the entry's own action"
    menu.deleteLater()


def test_a_menu_entry_with_its_own_fix_runs_it(qapp, page):
    menu = widgets.context_menu(page, [("Attach", False, "It is paused: resume it first.",
                                        lambda: page.ran.append("OWN"), None, None, lambda: page.ran.append("FIX"))])
    entry = menu.actions()[0]
    assert entry.isEnabled()
    entry.trigger()
    flush(qapp)
    assert page.ran == ["FIX"]
    menu.deleteLater()
