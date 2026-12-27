"""Every dialog of the app follows what it shows (todos 2026-11-26: "aufgemachte fenster/options windows/properties:
bitte alle prüfen z.b. im zugangsbereich, wenn man erweiterte optionen angibt, oder was per dropdown, stimmt oft die
größe und dann die darstellung vom text nicht"). Each dialog of the inventory (test_dialog_sizes.dialogs: every dialog
class of the app - a new one fails test_every_dialog_class_is_measured until it is added there - and here the first
setup of every kind of Board part and the dialogs built in a function) is opened offscreen in every theme, in English
and German, with the theme's font and with the largest reading font (OpenDyslexic, 1.6 times the size), on a laptop's
screen, and then each thing in it that changes what it shows is used in turn: a disclosure (Advanced options), a
check box or group that shows rows, every entry of each drop-down, every tab, every page of a stack or wizard. After
each change, measured (test_dialog_sizes.problems): no text cut, every button inside, inside the screen and at most
90% of it, centred over the window it belongs to; it does not scroll while the screen has room; and once every change
is undone it has its first size again (what grew shrinks back). Polish and Finnish in the runs of ADDED_RUNS."""
import os
import time

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtGui = pytest.importorskip("PySide6.QtGui", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, i18n, widgets  # noqa: E402
from sandbox_ai_app import board as B  # noqa: E402
from sandbox_ai_app.i18n import tr  # noqa: E402

from test_dialog_sizes import SCREENS, THEMES, dialogs, problems, screens, window_on  # noqa: E402,F401
from test_ui import env, window  # noqa: E402,F401 - the isolated home and the window of the UI tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

SCREEN = SCREENS["1280x800"]
FONTS = ["usual", "largest"]
LANGUAGES = ["en", "de"]
LARGEST = "opendyslexic"  # the widest of the reading fonts (reading_fonts.READING: "Wider than most fonts")
SCALE = 1.6  # and larger than the theme's size, as the large font of test_dialog_sizes
ROOM = 8  # px: a dialog this much lower than the most the screen gives it has room: its content must not scroll
SHRUNK = 4  # px: what a dialog may differ from its first size once every change is undone
ENTRIES = 12  # the most entries of one drop-down that are chosen in turn
# Polish and Finnish (their words longer than German's: Finnish by 30-50 %) in the runs that find a language's faults
# (2026-11-26: all 28 runs of each passed, 254 s): the largest reading font in unicorn (the widest paddings and the
# widest font: what a long word breaks first - a button row, a form's label beside its field) and fallout with its
# own larger monospace font (every letter as wide as the widest); Finnish, the longest, also in the default look.
ADDED_RUNS = [("unicorn", "pl", "largest"), ("fallout", "pl", "usual"),
              ("unicorn", "fi", "largest"), ("fallout", "fi", "usual"), ("light", "fi", "usual")]
RUNS = [(mode, language, font) for mode in THEMES for language in LANGUAGES for font in FONTS] + ADDED_RUNS


@pytest.fixture
def looks(qapp):
    """theme.apply as the settings apply it, with the theme's font or the largest reading font (FONTS); the system's
    look after the test."""
    from sandbox_ai_app import reading_fonts, theme

    def use(mode, font):
        family = reading_fonts.family_of(LARGEST) if font == "largest" else None
        assert font == "usual" or family, "the reading font comes with the app"
        theme.set_fonts(family, None)
        theme.apply(mode, qapp)
        if font == "largest":
            bigger = QtGui.QFont(qapp.font())
            bigger.setPointSizeF((bigger.pointSizeF() if bigger.pointSizeF() > 0 else 10) * SCALE)
            qapp.setFont(bigger)
    yield use
    theme.set_fonts(None, None)
    theme.apply("system", qapp)
    i18n.set_language("en")


WAIT = 5.0  # seconds settle waits for what a dialog reads in the background
SLOW_READS = set()  # the background calls that took longer: not waited for again


def settle():
    """What a change asked for laid out and fitted: the events, the layouts, and the timers of zero time it started
    (widgets.ContentFollower's refit)."""
    app = QtWidgets.QApplication.instance()
    for _ in range(3):
        app.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.LayoutRequest)
    app.processEvents()
    # (a background answer of a dialog's own - the session transfer's read of the folders - comes when it comes, and
    # sets a text: measured between that and the refit it asks for, the dialog was found too small now and then. Full
    # runs of 0.2.87, unicorn-fi-largest: "NoticeLabel 'Istunnon kansioita ei voitu lukea…': needs 48 px high, has
    # 24", and "835x709 when opened, 849x720 once every change is undone". What the dialog reads has ended before it
    # is measured - a read that takes longer than WAIT is waited for once, never again)
    deadline = time.monotonic() + WAIT
    while (set(widgets.ThreadCall.running()) - SLOW_READS) and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)
    SLOW_READS.update(widgets.ThreadCall.running())
    for _ in range(3):
        app.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.LayoutRequest)
    app.processEvents()


def own(widget, dialog):
    """Whether WIDGET belongs to DIALOG itself, not to a list's cell or a combo box's popup."""
    parent = widget.parentWidget()
    while parent is not None and parent is not dialog:
        if isinstance(parent, (QtWidgets.QAbstractItemView, QtWidgets.QComboBox)):
            return False
        parent = parent.parentWidget()
    return parent is dialog


# What is not used as a change, and why: (class, text of the check box or button).
NOT_CHANGED = {
    ("LogViewer", "Wrap lines"): "unticked, its long lines scroll sideways: what it is for",
    ("SettingsDialog", "*"): "each setting is saved and applied at once (the theme, the fonts): its tabs are used",
}


def skipped(dialog, widget):
    kind = type(dialog).__name__
    text = widget.text() if hasattr(widget, "text") else ""
    return (kind, "*") in NOT_CHANGED and not isinstance(widget, QtWidgets.QTabWidget) or \
        any(kind == k and t != "*" and text in (t, tr(t)) for k, t in NOT_CHANGED)


def changes(dialog):
    """[(what, [steps])]: each thing in DIALOG that changes what it shows, with the steps that use it - every one of
    them, and the last back to how it was."""
    found = []

    def usable(widget):
        return own(widget, dialog) and widget.isVisibleTo(dialog) and widget.isEnabled() and \
            not skipped(dialog, widget)
    for button in dialog.findChildren(QtWidgets.QAbstractButton):
        if isinstance(button, (QtWidgets.QCheckBox, QtWidgets.QToolButton)) and button.isCheckable() and \
                usable(button) and not isinstance(button.parentWidget(), QtWidgets.QTabBar):
            found.append((f"{type(button).__name__} {button.text()[:50]!r}",
                          [lambda b=button: b.setChecked(not b.isChecked())] * 2))
    for box in dialog.findChildren(QtWidgets.QGroupBox):
        if box.isCheckable() and usable(box):
            found.append((f"group {box.title()[:50]!r}", [lambda b=box: b.setChecked(not b.isChecked())] * 2))
    for combo in dialog.findChildren(QtWidgets.QComboBox):
        if usable(combo) and combo.count() > 1:
            first = combo.currentIndex()
            rows = [i for i in range(combo.count()) if i != first and widgets.row_enabled(combo, i)][:ENTRIES]
            found.append((f"drop-down {combo.accessibleName() or combo.currentText()[:50]!r}",
                          [lambda c=combo, i=i: c.setCurrentIndex(i) for i in rows + [first]]))
    for tabs in dialog.findChildren(QtWidgets.QTabWidget):
        if usable(tabs) and tabs.count() > 1:
            first = tabs.currentIndex()
            found.append((f"tabs {tabs.tabText(first)!r}", [lambda t=tabs, i=i: t.setCurrentIndex(i)
                                                            for i in [*range(tabs.count()), first] if i != first]))
    for stack in dialog.findChildren(QtWidgets.QStackedWidget):
        if usable(stack) and stack.count() > 1 and not isinstance(stack.parentWidget(), QtWidgets.QTabWidget):
            first = stack.currentIndex()
            found.append((f"pages of {type(stack).__name__}", [lambda s=stack, i=i: s.setCurrentIndex(i)
                                                               for i in [*range(stack.count()), first] if i != first]))
    if isinstance(dialog, QtWidgets.QWizard):
        def page(n, w=dialog):
            w.setStartId(n)
            w.restart()
        first = dialog.startId()
        found.append(("wizard pages", [lambda n=n: page(n) for n in [*dialog.pageIds(), first] if n != first]))
    return found


def scrolls_with_room(dialog, screen):
    """A finding when DIALOG's content scrolls (widgets.scroll_contents) though it is lower than the most the rule
    gives it of the screen (widgets.screen_limit)."""
    area = dialog.findChild(QtWidgets.QScrollArea, "dialogScroll")
    limit = widgets.screen_limit(dialog)
    if area is not None and area.verticalScrollBar().isVisible() and limit is not None and \
            dialog.height() < limit[1] - ROOM:
        return [f"{type(dialog).__name__}: its content scrolls at {dialog.height()} px high, the screen gives it "
                f"{limit[1]}"]
    return []


def state(dialog):
    """[(widget, value)]: what each input of DIALOG that changes what it shows is set to (changes undone are set back
    to it all: a change can change another - another lead of a team unticks it as a member)."""
    found = []
    for widget in dialog.findChildren(QtWidgets.QWidget):
        if isinstance(widget, QtWidgets.QAbstractButton) and widget.isCheckable() or \
                isinstance(widget, QtWidgets.QGroupBox) and widget.isCheckable():
            found.append((widget, widget.isChecked()))
        elif isinstance(widget, (QtWidgets.QComboBox, QtWidgets.QTabWidget, QtWidgets.QStackedWidget)):
            found.append((widget, widget.currentIndex()))
    return found


def set_back(saved):
    for widget, value in saved:
        try:
            if isinstance(value, bool):
                if widget.isChecked() != value:
                    widget.setChecked(value)
            elif widget.currentIndex() != value:
                widget.setCurrentIndex(value)
        except RuntimeError:  # (made anew meanwhile)
            pass


def follows(dialog, screen):
    """[finding]: DIALOG (shown) measured as it is opened, after each change of what it shows, and once every change
    is undone."""
    settle()
    found = [f"opened: {p}" for p in problems(dialog, screen) + scrolls_with_room(dialog, screen)]
    first, saved = QtWidgets.QWidget.size(dialog), state(dialog)
    for what, steps in changes(dialog):
        for n, step in enumerate(steps, 1):
            try:
                if not dialog.isVisible():
                    break
                step()
                settle()
                if not dialog.isVisible():
                    break
            except RuntimeError:  # (the dialog closed and deleted itself)
                return found
            found += [f"{what} ({n}/{len(steps)}): {p}" for p in problems(dialog, screen) +
                      scrolls_with_room(dialog, screen)]
        set_back(saved)
        settle()
    try:
        if dialog.isVisible() and not isinstance(dialog, QtWidgets.QWizard):  # (a wizard only grows: widgets.refit)
            last = QtWidgets.QWidget.size(dialog)
            # (larger than when opened is a finding only where it is larger than what it shows needs now: a text on a
            # tab not shown yet may have been measured only once its tab was)
            given = dialog.property("ruleGiven") or QtCore.QSize(0, 0)
            need = QtCore.QSize(max(given.width(), widgets.scrolled_need(dialog)[0] or dialog.sizeHint().width()),
                                max(given.height(), widgets.scrolled_need(dialog, last.width())[1] or
                                    widgets.needed_height(dialog, last.width())))
            larger = last.width() > max(first.width(), need.width()) + SHRUNK or \
                last.height() > max(first.height(), need.height()) + SHRUNK
            if larger or first.width() - last.width() > SHRUNK or first.height() - last.height() > SHRUNK:
                found.append(f"{first.width()}x{first.height()} when opened, {last.width()}x{last.height()} once "
                             f"every change is undone")
    except RuntimeError:
        pass
    return found


def guides(window):
    """[(what, make)]: the first setup (guide_view.NodeGuide) of every kind of Board part that has questions."""
    from sandbox_ai_app import guide, guide_view
    return [(f"set up {kind}", lambda kind=kind: guide_view.NodeGuide(B.Board().add(kind), [], window.board))
            for kind in B.KINDS if guide.questions(kind)]


def built(window, monkeypatch):
    """[(what, make)]: the dialogs built in a function (a plain QDialog), as their function builds them."""
    from sandbox_ai_app import hosts_page

    def update_mode():
        page, made, real = window.hosts, [], widgets.exec_dropped
        page.host = lambda: "build-box-with-a-long-name"
        widgets.exec_dropped = lambda dialog: made.append(dialog) or 0
        try:
            hosts_page.HostsPage.set_update_mode(page)
        finally:
            widgets.exec_dropped = real
            del page.host
        return made[0]
    return [("update mode of a host", update_mode),
            ("a text whole", lambda: widgets.show_text_window(window, tr("Logins"), "\n".join(
                f"line {n}: " + "text " * 30 for n in range(40))))]


def inventory(window, monkeypatch):
    return dialogs(window) + guides(window) + built(window, monkeypatch)


@pytest.mark.parametrize("mode, language, font", RUNS)
def test_every_dialog_follows_what_it_shows(window, screens, looks, monkeypatch, mode, language, font):  # noqa: F811
    i18n.set_language(language)
    looks(mode, font)
    screens.use(SCREEN)
    window_on(window, SCREEN)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    found, made = [], 0
    for what, make in inventory(window, monkeypatch):
        try:
            dialog = make()
        except Exception as exc:  # noqa: BLE001 - the test's own arguments are wrong: said, never skipped
            raise AssertionError(f"{what}: {exc!r}") from exc
        made += 1
        if not dialog.isVisible():
            dialog.show()
        found += [f"[{what}] {item}" for item in follows(dialog, SCREEN)]
        try:
            dialog.close()
            dialog.deleteLater()
        except RuntimeError:
            pass
    assert made > 100
    assert found == [], "\n".join(found)


# -- the user's example end to end, and what the human chose is kept --

def outer(dialog):
    return QtCore.QRect(QtWidgets.QWidget.pos(dialog), QtWidgets.QWidget.size(dialog))


def centred_over(dialog, window):
    return (outer(dialog).center() - window.frameGeometry().center()).manhattanLength() <= 4


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_vpn_profiles_advanced_options_and_kinds_resize_it_centred(window, screens, monkeypatch,  # noqa: F811
                                                                       language):
    """The user's example: Credentials > VPN > Add… - the new profile's dialog grows when Advanced options are opened
    and for a kind with more fields, every text whole and the dialog centred over the window; folded again and back at
    the first kind it has its first size again."""
    i18n.set_language(language)
    screens.use(SCREEN)
    window_on(window, SCREEN)
    seen = []

    def run(dialog, *args):
        dialog.show()
        settle()
        first = outer(dialog)
        seen.append(("opened", outer(dialog), problems(dialog, SCREEN), centred_over(dialog, window)))
        dialog.more.setChecked(True)
        settle()
        seen.append(("advanced", outer(dialog), problems(dialog, SCREEN), centred_over(dialog, window)))
        dialog.kind.setCurrentIndex(dialog.kind.findData("tailscale"))
        settle()
        seen.append(("tailscale", outer(dialog), problems(dialog, SCREEN), centred_over(dialog, window)))
        dialog.kind.setCurrentIndex(0)
        dialog.more.setChecked(False)
        settle()
        seen.append(("back", outer(dialog), problems(dialog, SCREEN), centred_over(dialog, window)))
        assert outer(dialog).size() == first.size(), (first, outer(dialog))
        dialog.reject()
        return QtWidgets.QDialog.DialogCode.Rejected
    monkeypatch.setattr(QtWidgets.QDialog, "exec", run)
    window.show_page("credentials")
    box = window.credentials.vpn
    box.add_button.click()
    assert [s[0] for s in seen] == ["opened", "advanced", "tailscale", "back"]
    for what, placed, found, centred in seen:  # (placed by the rule: centred - a large one at the window's top left)
        assert found == [], (what, placed, found)
    assert seen[0][3] and seen[1][3], "centred over the window"
    heights = {what: placed.height() for what, placed, _f, _c in seen}
    assert heights["advanced"] > heights["opened"] and heights["tailscale"] > heights["advanced"]


def test_a_dialog_the_human_sized_or_moved_keeps_that_when_its_content_changes(window, screens):  # noqa: F811
    """A dialog the human made larger keeps that size when a row is folded (it grows past it when more is shown),
    and one they moved stays where they put it (inside the screen) when it grows."""
    from sandbox_ai_app import vpn_page
    screens.use(SCREEN)
    window_on(window, SCREEN)
    dialog = vpn_page.VpnDialog(window)
    dialog.show()
    settle()
    dialog.resize(QtWidgets.QWidget.size(dialog) + QtCore.QSize(200, 100))
    # (what ContentFollower keeps of the window manager's resize: offscreen sends no spontaneous one)
    dialog.setProperty("humanSize", QtWidgets.QWidget.size(dialog))
    large = QtWidgets.QWidget.size(dialog)
    dialog.more.setChecked(True)
    settle()
    dialog.more.setChecked(False)
    settle()
    assert QtWidgets.QWidget.size(dialog) == large, "the human's size is kept"
    dialog.move(dialog.pos() + QtCore.QPoint(-150, -60))
    moved = dialog.pos()
    dialog.kind.setCurrentIndex(dialog.kind.findData("tailscale"))
    settle()
    assert dialog.pos() == moved, "where the human put it"
    assert SCREEN.contains(outer(dialog))
    assert problems(dialog, SCREEN, rule=False) == []
    dialog.close()
