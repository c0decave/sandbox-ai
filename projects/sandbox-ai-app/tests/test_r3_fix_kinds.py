"""The fix of what is said, for the kinds of widgets no fix reached (round-3 audit A6, A9, A10 and the round-2
leftovers): a text field below a status line (notice_about), a text window, a greyed field that is no button
(DisabledFix), a QAction entry and a table's cell in a context menu, a short notice, and the backend's own
"…yet; update it" errors.

The scans at the end keep new sites from being added without their fix."""
import ast
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QAction  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QComboBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget  # noqa: E402

from sandbox_ai_app import backend, i18n, short_notices, ssh_offer, unlock_offer, update_offer, widgets  # noqa: E402

APP = Path(widgets.__file__).parent


class Sai:
    directory = "/nonexistent"

    def secrets_unlock(self, *_):
        return 0, "", ""

    def host_key_review(self, *_):
        return {}

    def host_entries(self):
        return [{"name": "local", "kind": "local"}, {"name": "lab", "kind": "ssh", "ssh": "admin@192.0.2.10"}]


@pytest.fixture
def page(qapp, monkeypatch):
    monkeypatch.setattr(backend, "TOO_OLD_SAID", {})
    monkeypatch.setattr(backend, "SSH_SAID", {})
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    holder = QWidget()
    QVBoxLayout(holder)
    holder.sai, holder.read, holder.on = Sai(), [], "lab"
    holder.host = lambda: holder.on
    holder.refresh = lambda: holder.read.append(1)
    holder.status = widgets.plain_label("")
    holder.layout().addWidget(holder.status)
    holder.show()
    yield holder
    holder.close()
    holder.deleteLater()


@pytest.fixture
def updates(monkeypatch):
    ran = []
    monkeypatch.setattr(update_offer, "run", lambda parent, sai, host, then=None, from_here=False:
                        ran.append((host, then)) or True)
    return ran


def flush(qapp):
    for _ in range(3):
        qapp.processEvents()


# -- a status line that speaks for the text field below it (A6) --

def test_a_status_line_offers_the_update_the_output_below_names(page, updates):
    again = []
    page.status.setText("Not duplicated: see what sandbox-ai said below.")
    said = str(backend.HostTooOld("lab", ("session", "duplicate"), ["--folder"]))
    assert widgets.notice_about(page.status, said, then=lambda: again.append(1), host="lab")
    offer = page.status.__dict__["update_offer"]
    assert not offer.isHidden() and offer.text() == "Update sandbox-ai on lab"
    offer.click()
    assert updates[0][0] == "lab"
    updates[0][1]()
    assert again == [1], "then the command again"
    page.status.setText("Duplicating…")
    assert offer.isHidden()


def test_a_status_line_offers_the_ssh_fix_of_raw_ssh_words(page, monkeypatch):
    offered = []
    monkeypatch.setattr(ssh_offer, "offer", lambda parent, sai, host, problem, then=None:
                        offered.append((host, problem, then)))
    page.status.setText("Not imported: see what sandbox-ai said below.")
    assert widgets.notice_about(page.status, "@@@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @@@",
                                then=lambda: None, host="lab")
    fix = page.status.__dict__["ssh_fix"]
    assert not fix.isHidden() and fix.text() == "Trust the new key…"
    fix.click()
    assert [(host, problem) for host, problem, _ in offered] == [("lab", "host-key-changed")]


def test_a_status_line_offers_the_unlock_and_the_clean_up(page, monkeypatch):
    asked, again = [], []
    monkeypatch.setattr(unlock_offer, "offer", lambda parent, sai, host, then=None, note=None:
                        asked.append(host) or then())
    page.status.setText("Not exported (exit 1): see what sandbox-ai said below.")
    assert widgets.notice_about(page.status, "the secrets are locked (encrypted with the primary password): "
                                             "sandbox-ai secrets unlock", then=lambda: again.append("unlock"),
                                host="lab")
    own = page.status.__dict__["own_fix"]
    assert not own.isHidden() and own.text() == "Unlock…"
    own.click()
    assert asked == ["lab"] and again == ["unlock"]
    from sandbox_ai_app import storage_view
    opened = []
    monkeypatch.setattr(storage_view, "open_dialog", lambda parent, sai, host="local", **kw:
                        opened.append(host) or None)
    page.status.setText("Not started: see what sandbox-ai said below.")
    assert own.isHidden(), "another text: the fix it was for is gone"
    assert widgets.notice_about(page.status, "write error: No space left on device", host="lab")
    assert own.text() == "Free space on lab…" and not own.isHidden()
    own.click()
    assert opened == ["lab"]
    page.status.setText("Reading…")
    assert not widgets.notice_about(page.status, "exit status 1: no such session", host="lab")
    assert own.isHidden()


def test_a_text_window_has_the_fix_of_what_it_shows(page, updates, qapp):
    said = i18n.tr("This sandbox-ai writes no reports yet: update it (sandbox-ai update).")
    dialog = widgets.show_text_window(page, "Reports", "line one\n" + said)
    flush(qapp)
    offer = dialog.fix_line.__dict__.get("update_offer")
    assert offer is not None and not offer.isHidden() and offer.text() == "Update sandbox-ai"
    offer.click()
    assert updates and updates[0][0] == "local"
    dialog.close()
    plain = widgets.show_text_window(page, "Log", "nothing to fix here")
    flush(qapp)
    assert plain.fix_line.__dict__.get("update_offer") is None
    plain.close()


# -- a greyed field that is no button --

def test_a_greyed_field_offers_the_update_on_a_click(page, updates, qapp):
    combo = QComboBox()
    page.layout().addWidget(combo)
    flush(qapp)
    why = i18n.tr("This sandbox-ai has no prompt library yet: update it")
    widgets.set_enabled(combo, False, why, tooltip="What the agent is told")
    assert not combo.isEnabled(), "a field stays greyed: it has nothing to choose yet"
    assert combo.property("fix") == "true" and widgets.FIX_HINT() in combo.toolTip()
    QTest.mouseClick(page, Qt.MouseButton.LeftButton, pos=combo.geometry().center())
    flush(qapp)
    assert updates and updates[0][0] == "local", "a click on the greyed field offers the update"
    updates[0][1]()
    assert page.read == [1], "then the page reads again"
    widgets.set_enabled(combo, True)
    assert combo.isEnabled() and not combo.property("fix") and combo.toolTip() == "What the agent is told"
    QTest.mouseClick(page, Qt.MouseButton.LeftButton, pos=QPoint(2, 2))
    flush(qapp)
    assert len(updates) == 1
    widgets.set_enabled(combo, False, "Nothing to choose from.")
    assert not combo.property("fix")


# -- context menus: a QAction entry, a cell --

def test_a_greyed_action_with_a_too_old_tooltip_becomes_its_update(page, updates, qapp):
    ran = []
    action = QAction("Reports…", page)
    action.triggered.connect(lambda: ran.append("OWN"))
    action.setEnabled(False)
    action.setToolTip(widgets.safe_tooltip(i18n.tr("This sandbox-ai writes no reports yet: update it "
                                                   "(sandbox-ai update).")))
    plain = QAction("Other", page)
    plain.setEnabled(False)
    plain.setToolTip("Select a start first.")
    menu = widgets.context_menu(page, [action, plain])
    first, second = menu.actions()
    assert first.isEnabled() and first.text() == "Reports…" and widgets.FIX_HINT() in first.toolTip()
    assert second is plain and not second.isEnabled()
    first.trigger()
    flush(qapp)
    assert updates and updates[0][0] == "local"
    action.setEnabled(True)
    updates[0][1]()
    assert ran == ["OWN"], "after the update the entry's own action"
    menu.deleteLater()


def test_a_cell_that_names_a_fix_has_it_in_the_lists_menu(page, updates, monkeypatch):
    table = QTableWidget(2, 2)
    page.layout().addWidget(table)
    table.setItem(0, 0, QTableWidgetItem("lab"))
    table.setItem(0, 1, QTableWidgetItem(str(backend.HostTooOld("lab", ("llm", "show"), ["--json"]))))
    table.setItem(1, 0, QTableWidgetItem("far"))
    cell = QTableWidgetItem("no answer")
    cell.setToolTip(backend.ssh_noted("far does not answer: its host key changed", "lab", "host-key-changed"))
    table.setItem(1, 1, cell)
    widgets.list_menu(table, lambda: [])
    old = widgets.cell_fix_entry(table, table.visualItemRect(table.item(0, 1)).center())
    assert old[0] == "Update sandbox-ai on lab" and old[1] is True
    old[3]()
    assert updates[0][0] == "lab"
    offered = []
    monkeypatch.setattr(ssh_offer, "offer", lambda parent, sai, host, problem, then=None:
                        offered.append((host, problem)))
    ssh = widgets.cell_fix_entry(table, table.visualItemRect(table.item(1, 1)).center())
    assert ssh[0] == "Trust the new key…"
    ssh[3]()
    assert offered == [("lab", "host-key-changed")]
    assert widgets.cell_fix_entry(table, table.visualItemRect(table.item(0, 0)).center()) is None


# -- a short notice that names a fix --

def test_a_notice_that_says_too_old_is_the_warning_with_its_update(page, monkeypatch):
    monkeypatch.setattr(short_notices, "SHOWN", [])
    from sandbox_ai_app import stop_keep
    stop_keep.older_said(page, "lab", "0.2.80")
    assert not short_notices.SHOWN, "no toast that goes by itself with 'Update it on the page Hosts'"
    title, text, _ = widgets.SHOWN[-1]
    assert title == "lab is older" and backend.too_old_said(text) == ("lab", False)
    short_notices.short_notice(page, "Saved", "The file is written.")
    assert len(widgets.SHOWN) == 1


# -- the backend's own words (A10) --

@pytest.mark.parametrize("language", ["en", "de"])
def test_the_backends_too_old_errors_are_recognised_in_every_language(monkeypatch, language):
    monkeypatch.setattr(backend, "TOO_OLD_SAID", {})
    before = i18n.language()
    i18n.set_language(language)
    try:
        said = backend.local_too_old("default redact_activity")
        assert "redact_activity" in said and backend.too_old_said("Not saved: " + said) == ("local", False)
        assert backend.too_old_said(backend.local_cannot_forward()) == ("local", False)
    finally:
        i18n.set_language(before)


def test_no_method_of_the_backend_raises_english_update_it_words():
    """A10: `raise ValueError("this sandbox-ai has no … yet; update it")` - never recognised, never translated."""
    found = []
    for path in sorted(APP.glob("backend*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                for arg in node.exc.args:
                    parts = [arg] if isinstance(arg, ast.Constant) else \
                        [value for value in getattr(arg, "values", []) if isinstance(value, ast.Constant)]
                    for part in parts:
                        if isinstance(part.value, str) and "update it" in part.value.lower() and \
                                part.value.lower().startswith("this sandbox-ai"):
                            found.append(f"{path.name}:{node.lineno}: {part.value!r}")
    assert not found, "raise them through backend.local_too_old (translated, noted as too old):\n" + "\n".join(found)


# -- the scans --

def calls_in(function):
    return {getattr(node.func, "attr", getattr(node.func, "id", "")) for node in ast.walk(function)
            if isinstance(node, ast.Call)}


def test_every_see_what_sandbox_ai_said_below_offers_the_fix_of_what_it_said():
    """A6: a class whose status line points at a text field ("… see what sandbox-ai said below/above") calls
    notice_about (or a dialog's offer_fix / fix_of) for what was said. session_transfer.py is not scanned: its own
    fix (fix/087-xfer) reads the refusal's fixes into buttons."""
    bare = []
    for path in sorted(APP.glob("*.py")):
        if path.name == "session_transfer.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for scope in [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]:
            texts = [node.args[0].value for node in ast.walk(scope) if isinstance(node, ast.Call) and node.args
                     and getattr(node.func, "id", "") == "tr" and isinstance(node.args[0], ast.Constant)
                     and isinstance(node.args[0].value, str)]
            said = [text for text in texts if "see what sandbox-ai said" in text]
            if said and not calls_in(scope) & {"notice_about", "offer_fix", "fix_of"}:
                bare.append(f"{path.name}:{scope.lineno} {scope.name}: {said[0]!r}")
    assert not bare, "a failure shown in a text field, with nothing to press:\n" + "\n".join(bare)


def test_no_too_old_text_is_set_as_a_bare_tooltip():
    """Leftover of round 2: `widget.setToolTip(safe_tooltip(tr(<a too-old text>)))` on a greyed field - the update
    was not offered. widgets.set_enabled(widget, False, why) offers it (a button stays enabled, a field's click)."""
    from sandbox_ai_app import too_old_texts
    bare = []
    for path in sorted(APP.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "setToolTip"):
                continue
            for inner in ast.walk(node):
                if isinstance(inner, ast.Call) and getattr(inner.func, "id", "") == "tr" and inner.args and \
                        isinstance(inner.args[0], ast.Constant) and inner.args[0].value in too_old_texts.TEXTS:
                    bare.append(f"{path.name}:{node.lineno}: {inner.args[0].value[:70]!r}")
    assert not bare, "\n".join(bare)
