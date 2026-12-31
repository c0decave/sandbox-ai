"""Lists and long texts in dialogs, panels and message boxes (widgets.bounded): a few rows or lines are shown, the rest
scrolls - a dialog never grows with the length of a list it shows (user 2026-12-28: "das Fenster ist zu klein wenn man
schon mehrere Ordner hinzugefuegt hat ... das muellt sonst immer komplett die Fenster zu"); also on a 1280x800 screen."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QMessageBox, QScrollArea, QVBoxLayout,
)

from sandbox_ai_app import widgets  # noqa: E402

SMALL_SCREEN_HEIGHT = 800


def shown(dialog):
    dialog.show()
    for _ in range(3):
        QApplication.processEvents()
    return dialog


def dialog_with_rows(count):
    dialog = QDialog()
    layout = QVBoxLayout(dialog)
    area = widgets.bounded_rows(name="Hosts")
    for index in range(count):
        area.rows.addWidget(QCheckBox(f"host-{index:03d}"))
    layout.addWidget(area)
    layout.addWidget(QDialogButtonBox(QDialogButtonBox.StandardButton.Close))
    return dialog, area


def test_a_long_list_shows_a_few_rows_and_scrolls(qapp):
    few, few_area = dialog_with_rows(3)
    many, many_area = dialog_with_rows(200)
    few_height, many_height = few.sizeHint().height(), many.sizeHint().height()
    row = QCheckBox("x").sizeHint().height()
    assert many_height < few_height + (widgets.BOUNDED_ROWS + 1) * row * 2, (few_height, many_height)
    assert many_height < SMALL_SCREEN_HEIGHT // 2, "the dialog stays small: the list scrolls"
    shown(many)
    assert many_area.verticalScrollBar().maximum() > 0, "the rest of the list scrolls"
    shown(few)
    assert few_area.verticalScrollBar().maximum() == 0, "a short list is shown whole"
    for dialog in (few, many):
        dialog.close()
        dialog.deleteLater()


def test_a_long_text_shows_a_few_lines_and_follows_its_label(qapp):
    dialog = QDialog()
    layout = QVBoxLayout(dialog)
    area = widgets.bounded_text("", name="Problems")
    layout.addWidget(area)
    shown(dialog)
    assert not area.isVisible(), "no text: no room"
    area.label.setText("\n".join(f"/workspaces/folder-{n}: not readable" for n in range(150)))
    area.label.show()
    QApplication.processEvents()
    assert area.isVisible()
    lines = area.label.fontMetrics().lineSpacing()
    assert area.sizeHint().height() <= (widgets.BOUNDED_LINES + 1) * lines + 12, area.sizeHint()
    assert dialog.sizeHint().height() < SMALL_SCREEN_HEIGHT // 2
    area.label.hide()
    QApplication.processEvents()
    assert not area.isVisible(), "hidden with its label"
    dialog.close()
    dialog.deleteLater()


def test_a_label_hidden_before_keeps_hidden(qapp):
    label = widgets.plain_label("said")
    label.hide()
    area = widgets.bounded(label, lines=4)
    assert area.isHidden() and label.isHidden()
    area.deleteLater()


def test_message_box_lists_and_warnings_are_bounded(qapp):
    listing = "\n".join(f"    /workspaces/project-{index}" for index in range(widgets.LONG_MESSAGE[0] + 1))
    box = widgets._box(None, QMessageBox.Icon.Warning, "Folders", listing,
                       warnings=[f"warning {n}: " + "w" * 40 for n in range(60)])
    assert isinstance(box, widgets.MessageDialog)
    box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
    shown(box)
    assert box.height() <= SMALL_SCREEN_HEIGHT - 100, box.height()
    rooms = [area for area in box.findChildren(QScrollArea) if area.objectName() == "bounded"]
    assert rooms and rooms[0].verticalScrollBar().maximum() > 0, "the warnings scroll"
    box.close()
    box.deleteLater()


def test_a_list_of_a_dozen_lines_is_no_plain_message_box(qapp):
    """A plain QMessageBox grows with its text: a list longer than BOUNDED_LINES + a few goes to the MessageDialog,
    whose text scrolls beyond MESSAGE_SIZE."""
    listing = "\n".join(f"host-{index}" for index in range(widgets.LONG_MESSAGE[0] + 1))
    assert widgets.long_message(listing)
    assert widgets.LONG_MESSAGE[0] <= 12


# -- the dialogs and panels that list what grows: hosts, tunnels, the parts a start prepares --

HOSTS = [f"host-{n:02d}" for n in range(30)]


def bounded_rooms(widget):
    return [area for area in widget.findChildren(QScrollArea) if isinstance(area, widgets.Bounded)]


def test_update_everything_lists_many_hosts_in_a_room_that_scrolls(qapp):
    from test_update_all_app import FakeSai
    from sandbox_ai_app import update_all_view
    few, many = (update_all_view.UpdateAllDialog(FakeSai(hosts)) for hosts in (HOSTS[:2], HOSTS))
    assert many.sizeHint().width() < 900, "the hosts stand one below the other, never in a row as wide as the screen"
    assert many.sizeHint().height() < few.sizeHint().height() + 8 * QCheckBox("x").sizeHint().height()
    shown(many)
    rooms = [room for room in bounded_rooms(many) if many.host_boxes[0] in room.findChildren(QCheckBox)]
    assert rooms and rooms[0].verticalScrollBar().maximum() > 0, "the rest of the hosts scroll"
    for dialog in (few, many):
        dialog.close()
        dialog.deleteLater()


def test_an_llm_server_for_all_hosts_and_its_tunnels_scroll(qapp):
    from sandbox_ai_app import llm_share_view as LSV
    entry = {"name": "lab", "kind": "openai", "url": "http://lab.example:8080/v1"}
    few, many = (LSV.ShareDialog(None, entry, "this machine", hosts) for hosts in (HOSTS[:2], HOSTS))
    assert many.sizeHint().height() < few.sizeHint().height() + 300, (few.sizeHint(), many.sizeHint())
    tunnels = [{"id": f"t{n}", "name": "lab", "host": f"host-{n:02d}", "port": 40000 + n, "server": "lab.example:8080",
                "state": "up"} for n in range(30)]
    open_ = LSV.TunnelsDialog(None, tunnels, lambda ident: None)
    ten = LSV.TunnelsDialog(None, tunnels[:10], lambda ident: None)
    assert abs(open_.sizeHint().height() - ten.sizeHint().height()) <= 8, "the dialog never grows with the tunnels"
    assert len(open_.buttons) == 30, "every tunnel is there: the rest scrolls"
    for dialog in (few, many, open_, ten):
        dialog.deleteLater()


def test_the_parts_a_start_prepares_scroll_above_the_board(qapp):
    from sandbox_ai_app import preparing
    panel = preparing.make_panel()
    panel.show_missing("Not started: 30 parts are missing", [(f"image part-{n}", [("Build", lambda: None)])
                                                              for n in range(30)])
    few = preparing.make_panel()
    few.show_missing("Not started: 2 parts are missing", [(f"image part-{n}", [("Build", lambda: None)])
                                                          for n in range(2)])
    assert panel.sizeHint().height() < few.sizeHint().height() + 4 * QCheckBox("x").sizeHint().height() + 40
    assert len(panel.buttons) == 30
    for item in (panel, few):
        item.deleteLater()


def test_a_text_window_s_many_warnings_scroll(qapp):
    window = widgets.TextWindow(None, "Check", "the output", warnings=[f"warning {n}" for n in range(80)])
    assert window.sizeHint().height() < SMALL_SCREEN_HEIGHT // 2, window.sizeHint()
    assert window.warning_label.text().count("\n") == 79, "every warning is there: the rest scrolls"
    window.deleteLater()


def test_a_message_text_with_lines_stops_growing(qapp):
    text = widgets.MessageText("\n".join(f"/workspaces/folder-{n}" for n in range(60)), lines=widgets.BOUNDED_LINES)
    text.resize(400, 10)
    text.fit()
    assert text.height() <= (widgets.BOUNDED_LINES + 1) * text.fontMetrics().lineSpacing() + 8, text.height()
    text.deleteLater()
