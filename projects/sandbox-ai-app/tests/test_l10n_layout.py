"""The main window in Polish and Finnish (their words longer than German's: Finnish by 30-50 %, "hiekkalaatikko",
"välityspalvelin", "uudelleenkäynnistys"), and in English and German, measured where the dialog audit
(test_dialog_changes, test_board_props_sizes) does not look: every page with its toolbar and button rows, the tables'
headers, the tab bars, the navigation, the status line, the Board's palette and the Operator window, at the window's
default size and at the smallest size the app allows. A finding:

- a button, check box or one-line label narrower than its text, a wrapped label lower than its text (test_layout.clipped);
- a navigation entry, a palette's part or another list's entry cut ("…": the list does not scroll sideways);
- a table's header narrower than its title while the table has room for it;
- a tab's title cut, or a tab bar that scrolls in this language where it does not in English at the same size;
- a menu or its entry with its shortcut wider than the screen, the menu bar's titles not all shown.

Run in the light theme (the app's default) with the theme's font: the dialog audit found the themes' and the large
font's faults in the dialogs; here the pages' widths are what the languages change. Polish and Finnish are measured
against English at the same size, so a fault English shares is named once, in English."""
import os
import time

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtGui = pytest.importorskip("PySide6.QtGui", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, i18n, theme, ui, widgets  # noqa: E402

from test_layout import clipped, settle  # noqa: E402
from test_ui import env  # noqa: E402,F401 - the isolated home of the UI tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

LANGUAGES = ["en", "de", "pl", "fi"]
SLACK = 2  # px
READS = 10  # s: the most the pages' first reads take (each page's background calls: widgets.busy)


def shown_text(text):
    """TEXT as Qt draws it: a single & is a mnemonic, && an &."""
    return str(text).replace("&&", "\0").replace("&", "").replace("\0", "&")


def path_of(widget, top):
    """A name for WIDGET below TOP that is the same in every language: class names and object names."""
    parts = []
    while widget is not None and widget is not top:
        parts.append(widget.objectName() or type(widget).__name__)
        widget = widget.parentWidget()
    return "/".join(reversed(parts[:4]))


def visible(widget, top):
    return widget.isVisibleTo(top) and widget.width() > 0 and not widget.visibleRegion().isEmpty()


def text_room(view, index):
    """The rectangle of the text of INDEX in VIEW as its delegate draws it (the style's text rectangle, less a (?) the
    delegate draws at the row's end: board_view.PartsDelegate.mark)."""
    option = QtWidgets.QStyleOptionViewItem()
    view.initViewItemOption(option)
    option.rect = view.visualRect(index)
    delegate = view.itemDelegateForIndex(index)
    delegate.initStyleOption(option, index)
    room = view.style().subElementRect(QtWidgets.QStyle.SubElement.SE_ItemViewItemText, option, view)
    mark = delegate.mark(option.rect) if hasattr(delegate, "mark") else QtCore.QRect()
    if not mark.isNull():
        room.setRight(min(room.right(), mark.left() - 4))
    return room, option


def cut_entries(top):
    """[(where, text, need, have)]: entries of a list that does not scroll sideways, cut at its width: a line wider
    than its room, a wrapped text higher than its row."""
    found = []
    for view in top.findChildren(QtWidgets.QListView):
        if not visible(view, top) or isinstance(view.parentWidget(), QtWidgets.QComboBox) or \
                view.horizontalScrollBarPolicy() != QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff or \
                view.viewMode() != QtWidgets.QListView.ViewMode.ListMode:
            continue
        model = view.model()
        for row in range(model.rowCount() if model is not None else 0):
            index = model.index(row, 0)
            text = index.data(QtCore.Qt.ItemDataRole.DisplayRole)
            if not text or view.isRowHidden(row):
                continue
            room, option = text_room(view, index)
            metrics = QtGui.QFontMetrics(option.font)
            if option.features & QtWidgets.QStyleOptionViewItem.ViewItemFeature.WrapText:
                need = metrics.boundingRect(QtCore.QRect(0, 0, max(1, room.width()), 100000),
                                            int(QtCore.Qt.TextFlag.TextWordWrap), str(text)).height()
                if need > room.height() + SLACK:
                    found.append((path_of(view, top), str(text), f"{need} px high", room.height()))
            else:
                need = metrics.horizontalAdvance(str(text))
                if need > room.width() + SLACK:
                    found.append((path_of(view, top), str(text), need, room.width()))
    return found


def cut_headers(top):
    """[(where, title, need, have)]: a table's column narrower than its title while its table has room (no column
    scrolled out of the view) - a column the human may widen is cut only when the table could have shown it."""
    found = []
    for header in top.findChildren(QtWidgets.QHeaderView):
        view = header.parentWidget()
        if header.orientation() != QtCore.Qt.Orientation.Horizontal or not visible(header, top) or view is None:
            continue
        model = header.model()
        total = sum(header.sectionSize(i) for i in range(header.count()) if not header.isSectionHidden(i))
        if model is None or total > header.width() + SLACK:  # (the table scrolls sideways: every title can be read)
            continue
        margin = header.style().pixelMetric(QtWidgets.QStyle.PixelMetric.PM_HeaderMargin, None, header)
        arrow = header.style().pixelMetric(QtWidgets.QStyle.PixelMetric.PM_HeaderMarkSize, None, header)
        for section in range(header.count()):
            if header.isSectionHidden(section) or header.sectionSize(section) <= 0:
                continue
            title = model.headerData(section, QtCore.Qt.Orientation.Horizontal, QtCore.Qt.ItemDataRole.DisplayRole)
            if not title:
                continue
            need = QtGui.QFontMetrics(header.font()).horizontalAdvance(str(title)) + 2 * margin
            if header.isSortIndicatorShown() and header.sortIndicatorSection() == section:
                need += arrow + margin
            if need > header.sectionSize(section) + SLACK:
                found.append((path_of(view, top), str(title), need, header.sectionSize(section)))
    return found


def tab_bars(top):
    """{where: (scrolls, [(title, need, have) of each tab cut], the width its tabs need, its width)} of every tab bar
    below TOP that is shown."""
    found = {}
    for n, bar in enumerate(top.findChildren(QtWidgets.QTabBar)):
        if not visible(bar, top) or bar.count() < 2:
            continue
        # (by the tabs' widths, not by Qt's scroll buttons: those are shown only once the bar was laid out)
        need = sum(bar.tabSizeHint(i).width() for i in range(bar.count()) if bar.isTabVisible(i))
        scrolls = need > bar.width() + SLACK
        cut = []
        for i in range(bar.count()):
            if not bar.isTabVisible(i):
                continue
            text = shown_text(bar.tabText(i))
            need = bar.fontMetrics().horizontalAdvance(text)
            room = bar.style().subElementRect(QtWidgets.QStyle.SubElement.SE_TabBarTabText, tab_option(bar, i),
                                              bar).width()
            if text and room > 0 and need > room + SLACK:
                cut.append((text, need, room))
        found[f"{path_of(bar, top)}#{n}"] = (scrolls, cut, need, bar.width())
    return found


def tab_option(bar, index):
    option = QtWidgets.QStyleOptionTab()
    bar.initStyleOption(option, index)
    return option


def menu_problems(window, screen_width):
    """[text]: a menu (with its submenus) wider than the screen, or a menu bar whose titles are not all shown."""
    found = []

    def walk(menu, where):
        width = menu.sizeHint().width()
        if width > screen_width:
            found.append(f"menu {where}: {width} px wide, the screen {screen_width}")
        for action in menu.actions():
            if action.menu() is not None:
                walk(action.menu(), f"{where} > {shown_text(action.text())}")
    bar = window.menuBar()
    for action in bar.actions():
        if action.menu() is not None:
            walk(action.menu(), shown_text(action.text()))
    extension = bar.findChild(QtWidgets.QToolButton, "qt_menubar_ext_button")
    if extension is not None and extension.isVisible():
        found.append(f"the menu bar's titles do not fit {bar.width()} px: some are behind its »")
    return found


def survey(qapp, window, sizes):
    """{size name: {"cut": [text], "tabs": {where: (scrolls, cut)}}}: every page of WINDOW at each of SIZES
    ({name: (width, height) or None - the smallest the window allows})."""
    found = {}
    for key, _ in ui.PAGES:  # (every page shown once and its first reads answered: a tab's count is in its title)
        window.show_page(key, raise_window=False)
        qapp.processEvents()
    done = time.monotonic() + READS
    while time.monotonic() < done and any(widgets.busy(getattr(window, key)) for key, _ in ui.PAGES):
        qapp.processEvents()
        time.sleep(0.01)
    for _ in range(5):
        qapp.processEvents()
    for name, size in sizes.items():
        texts, bars = [], {}
        for key, _ in ui.PAGES:
            window.show_page(key, raise_window=False)
            for _ in range(2):
                qapp.processEvents()
                window.resize(window.minimumSizeHint() if size is None else QtCore.QSize(*size))
            settle(qapp)
            page = getattr(window, key)
            texts += [f"page {key}: {item}" for item in clipped(page)]
            texts += [f"page {key}: entry {text!r} of {where} cut: needs {need} px, has {have}"
                      for where, text, need, have in cut_entries(page)]
            texts += [f"page {key}: header {text!r} of {where} cut: needs {need} px, has {have}"
                      for where, text, need, have in cut_headers(page)]
            for dock in window.docks.values():
                if dock.isVisible() and not dock.isFloating():
                    texts += [f"page {key}, panel {dock.objectName()}: {item}" for item in clipped(dock)]
                    texts += [f"page {key}, panel {dock.objectName()}: entry {text!r} of {where} cut: needs {need} "
                              f"px, has {have}" for where, text, need, have in cut_entries(dock)]
            for where, value in tab_bars(page).items():
                bars[f"{key}:{where}"] = value
        texts += [f"navigation: entry {text!r} cut: needs {need} px, has {have}"
                  for _where, text, need, have in cut_entries(window.nav.parentWidget())]
        texts += [f"status line: {item}" for item in clipped(window.statusBar())]
        texts += menu_problems(window, 1280)
        found[name] = {"cut": texts, "tabs": bars,
                       "size": f"{window.width()}x{window.height()}"}
    return found


def made_window(qapp, monkeypatch, language):
    from sandbox_ai_app import terminal
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    i18n.set_language(language)
    theme.apply("light", qapp)
    window = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    if window.tray is not None:
        window.tray.hide()
        window.tray = None
    window.show()
    qapp.processEvents()
    return window


def closed(qapp, window):
    window.shutdown()
    window.close()
    window.deleteLater()
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    qapp.processEvents()


SIZES = {"default": (1240, 840), "smallest": None}


def measured(qapp, monkeypatch, language, home):
    """The survey of a window in LANGUAGE made in a home of its own (HOME: what a window before left in state.json -
    its panels' sizes - does not reach it)."""
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(name, str(home / name.lower()))
    window = made_window(qapp, monkeypatch, language)
    try:
        return survey(qapp, window, SIZES)
    finally:
        closed(qapp, window)


def findings(found, english=None):
    """[text] of a survey; ENGLISH (the same survey in English, None for English itself): a tab bar that scrolls is a
    finding only where it does not scroll in English at the same size (a long row of tabs scrolls by design, with
    arrows and a list of its tabs: widgets.ArrowTabBar - Credentials' seven tabs at 1240 px, the Expert view's
    option groups)."""
    report = []
    for size, seen in found.items():
        report += [f"[{size} {seen['size']}] {item}" for item in seen["cut"]]
        for where, (scrolls, cut, need, have) in seen["tabs"].items():
            report += [f"[{size}] tab {text!r} of {where} cut: needs {need} px, has {have}"
                       for text, need, have in cut]
            if scrolls and english is not None and not english[size]["tabs"].get(where, (True,))[0]:
                report.append(f"[{size} {seen['size']}] the tab bar {where} scrolls: its tabs need {need} px, "
                              f"it has {have} (not in English)")
    return report


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_page_shows_its_texts_whole_in_every_language(qapp, env, monkeypatch, language):  # noqa: F811
    try:
        found = measured(qapp, monkeypatch, language, env / language)
        english = measured(qapp, monkeypatch, "en", env / "en") if language != "en" else None
        report = findings(found, english)
        print("\n".join(report))
        assert report == [], "\n".join(report)
    finally:
        i18n.set_language("en")
        theme.apply("system", qapp)


# -- the keyboard: one Alt letter per menu and per entry of a menu, in every language --

def alt_letters(actions):
    """{letter: [texts]} of ACTIONS that have an Alt letter (widgets.mnemonic)."""
    found = {}
    for action in actions:
        letter = widgets.mnemonic(action.text())
        if letter is not None:
            found.setdefault(letter, []).append(shown_text(action.text()))
    return found


def menus_of(bar):
    found = []

    def walk(menu, where):
        found.append((where, menu))
        for action in menu.actions():
            if action.menu() is not None:
                walk(action.menu(), f"{where} > {shown_text(action.text())}")
    for action in bar.actions():
        if action.menu() is not None:
            walk(action.menu(), shown_text(action.text()))
    return found


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_menu_has_one_alt_letter_per_entry_in_every_language(qapp, env, monkeypatch, language):  # noqa: F811
    """The menu bar's menus (Alt+F, Alt+V ... in English) and each menu's entries: no two with the same Alt letter -
    Finnish "&Asenna" and "&Asetukset", Polish "&Plik" and "&Przejdź" had one each (widgets.unique_mnemonics gives
    the second its next free letter); every menu still has one."""
    try:
        window = made_window(qapp, monkeypatch, language)
        bar = window.menuBar()
        found = [f"menu bar: Alt+{letter.upper()} for {texts}" for letter, texts in alt_letters(bar.actions()).items()
                 if len(texts) > 1]
        found += [f"menu bar: {shown_text(action.text())!r} has no Alt letter" for action in bar.actions()
                  if action.menu() is not None and widgets.mnemonic(action.text()) is None]
        for where, menu in menus_of(bar):
            found += [f"{where}: Alt+{letter.upper()} for {texts}" for letter, texts in alt_letters(menu.actions()).items()
                      if len(texts) > 1]
        closed(qapp, window)
        assert found == [], "\n".join(found)
    finally:
        i18n.set_language("en")
        theme.apply("system", qapp)


def test_unique_mnemonics_gives_a_second_entry_its_next_free_letter(qapp):
    actions = [QtGui.QAction(text) for text in ("&Asenna", "&Asetukset", "&Ohje", "&Näytä", "&Siirry", "&Tiedosto",
                                                "&AA&&A")]
    changed = widgets.unique_mnemonics(actions)
    texts = [action.text() for action in actions]
    assert texts[:6] == ["&Asenna", "As&etukset", "&Ohje", "&Näytä", "&Siirry", "&Tiedosto"]  # (not Siirry's s)
    assert texts[6] == "AA&&A"  # (every letter taken: none rather than a second Alt+A; && stays an &)
    assert len({widgets.mnemonic(t) for t in texts if widgets.mnemonic(t)}) == 6 and len(changed) == 2
    actions = [QtGui.QAction(text) for text in ("&Plik", "&Widok", "&Ustawienia", "&Zainstaluj", "&Przejdź", "&Pomoc")]
    widgets.unique_mnemonics(actions)
    assert [action.text() for action in actions] == ["&Plik", "&Widok", "&Ustawienia", "&Zainstaluj", "P&rzejdź",
                                                     "P&omoc"]
    assert widgets.mnemonic("Save && &quit") == "q" and widgets.mnemonic("A && B") is None


# -- Qt's own words (its dialogs' buttons, a text field's menu) in the language --

@pytest.mark.parametrize("language, cancel", [("de", "Abbrechen"), ("pl", "Anuluj"), ("fi", "Peru")])
def test_qts_own_words_come_in_the_language(qapp, language, cancel):
    from sandbox_ai_app import main
    assert main.qt_languages() == ["de", "pl", "fi"]  # (the self-test's line says them: e2e_package.sh checks it)
    i18n.set_language(language)
    translator = main.qt_translations(qapp)
    try:
        assert translator is not None
        assert QtCore.QCoreApplication.translate("QPlatformTheme", "Cancel") == cancel
        box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        assert box.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).text().replace("&", "") == cancel
        box.deleteLater()
    finally:
        if translator is not None:
            qapp.removeTranslator(translator)
        i18n.set_language("en")


# -- screen readers: the accessible names in the language --

def untranslated(top, language):
    """[(where, name)] of the accessible names (and tooltips' first lines are not read) below TOP that are an English
    text of the app shown as English although LANGUAGE has a translation of it: made with the English, not through
    tr() at the time it is shown. And the count of names looked at."""
    english = {}
    for key, text in i18n.table(language).items():
        if isinstance(text, str):
            english.setdefault(key.split("|", 1)[-1], set()).add(text)
    found, seen = [], 0
    for widget in [top, *top.findChildren(QtWidgets.QWidget)]:
        name = widget.accessibleName()
        if not name:
            continue
        seen += 1
        own = english.get(name)
        if own and name not in own:
            found.append((path_of(widget, top) or type(widget).__name__, name))
    return found, seen


@pytest.mark.parametrize("language", ["pl", "fi"])
def test_the_accessible_names_are_in_the_language(qapp, env, monkeypatch, language):  # noqa: F811
    """What a screen reader says of a field or button (its accessible name) is in Polish or Finnish wherever the
    language has the text: every page of the window and its panels (at least 50 names) - Qt's own (a panel's Close
    button) from Qt's translation, loaded as main.py loads it."""
    from sandbox_ai_app import main
    i18n.set_language(language)
    translator = main.qt_translations(qapp)
    try:
        window = made_window(qapp, monkeypatch, language)
        for key, _ in ui.PAGES:
            window.show_page(key, raise_window=False)
            qapp.processEvents()
        found, seen = untranslated(window, language)
        closed(qapp, window)
        print(f"{language}: {seen} accessible names, {len(found)} in English")
        assert seen >= 50
        assert found == [], "\n".join(f"{where}: {name!r}" for where, name in found)
    finally:
        if translator is not None:
            qapp.removeTranslator(translator)
        i18n.set_language("en")
        theme.apply("system", qapp)
