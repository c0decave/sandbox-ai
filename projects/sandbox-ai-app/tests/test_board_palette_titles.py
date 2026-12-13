"""The Board's palette shows every part's title whole (user 2026-12-12: "SSH-..." for the German SSH-Schluessel). The row
was as high as the title needed in the room the style reports for the text - but the style draws the text inside that
room less its text margins (3 px each side), so a title that just fitted (SSH-Schluessel, 92 px in 95) broke at its
hyphen into two lines in a row of one line, and the second was cut ("SSH-..."). Now the room is the drawn one, the lines
are counted as the style lays them out (QTextLayout), and a single word wider than the row (Projektordner in a palette of
150 px) is elided with its whole title in the tooltip."""
import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtGui = pytest.importorskip("PySide6.QtGui", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QFontMetrics, QTextLayout, QTextOption  # noqa: E402
from PySide6.QtWidgets import QListWidgetItem, QStyle, QStyleOptionViewItem  # noqa: E402

from sandbox_ai_app import board as B, i18n, theme  # noqa: E402
from sandbox_ai_app.board_view import PartsList  # noqa: E402


def make_list(width):
    parts = PartsList()
    for kind in B.KINDS.values():
        if not kind.required:
            item = QListWidgetItem(i18n.tr(kind.title))
            item.setData(Qt.ItemDataRole.UserRole, kind.key)
            item.setToolTip(i18n.tr(kind.help))
            parts.addItem(item)
    parts.resize(width, 700)
    parts.show()
    return parts


def laid_out(parts, qapp):
    qapp.processEvents()
    parts.doItemsLayout()
    qapp.processEvents()


def drawn_option(parts, row):
    """The option the view gives the delegate for ROW, with the rectangle its text is drawn in (what paint() sets)."""
    delegate = parts.itemDelegate()
    index = parts.indexFromItem(parts.item(row))
    option = QStyleOptionViewItem()
    parts.initViewItemOption(option)
    option.rect = parts.visualRect(index)
    delegate.initStyleOption(option, index)
    return delegate, index, option


def style_lines(title, width, font):
    """(count, widest) of the lines the style draws TITLE in when its text may be WIDTH px wide: QTextLayout, word wrap."""
    layout = QTextLayout(title, font)
    wrap = QTextOption()
    wrap.setWrapMode(QTextOption.WrapMode.WordWrap)
    layout.setTextOption(wrap)
    layout.beginLayout()
    count, widest = 0, 0.0
    while True:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(width)
        count += 1
        widest = max(widest, line.naturalTextWidth())
    layout.endLayout()
    return count, widest


def drawn_room(parts, delegate, option):
    """The width the style really gives the text of a row: its text rectangle less its two text margins."""
    mark = delegate.mark(option.rect)
    drawn = QStyleOptionViewItem(option)
    drawn.rect = QtCore.QRect(option.rect.left(), option.rect.top(), max(0, mark.left() - 4 - option.rect.left()),
                              option.rect.height())
    text = parts.style().subElementRect(QStyle.SubElement.SE_ItemViewItemText, drawn, parts)
    margin = parts.style().pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin, drawn, parts) + 1
    return text.width() - 2 * margin


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
@pytest.mark.parametrize("mode", ["light", "win311"])
def test_every_title_has_the_lines_it_is_drawn_in_at_every_width(qapp, language, mode):
    """From a palette of 120 px to 260 px: the row is as high as the title's lines (as the style breaks them)."""
    i18n.set_language(language)
    try:
        theme.apply(mode, qapp)
        parts = make_list(150)
        found = []
        for width in range(120, 262, 3):
            parts.resize(width, 700)
            laid_out(parts, qapp)
            for row in range(parts.count()):
                delegate, index, option = drawn_option(parts, row)
                title = parts.item(row).text()
                room = drawn_room(parts, delegate, option)
                lines, _widest = style_lines(title, room, option.font)
                needed = lines * QFontMetrics(option.font).lineSpacing()
                if parts.visualItemRect(parts.item(row)).height() < needed + 4:
                    found.append(f"{width} px: {title!r} needs {lines} lines ({needed} px), row {option.rect.height()} px")
        parts.close()
        assert found == [], "\n".join(found[:20])
    finally:
        i18n.set_language("en")
        theme.apply("system", qapp)


def test_the_german_ssh_key_is_whole_in_a_row_it_just_fits(qapp):
    """The user's case: a title that fits the room the style reports but not what it draws in (the hyphen breaks it)."""
    i18n.set_language("de")
    try:
        theme.apply("light", qapp)
        parts = make_list(170)
        row = next(r for r in range(parts.count()) if parts.item(r).data(Qt.ItemDataRole.UserRole) == "ssh")
        assert parts.item(row).text() == "SSH-Schlüssel"
        metrics = QFontMetrics(parts.font())
        whole = metrics.horizontalAdvance("SSH-Schlüssel")
        # a palette in which the title fits the style's room by less than the text margins
        for width in range(120, 262):
            parts.resize(width, 700)
            laid_out(parts, qapp)
            delegate, index, option = drawn_option(parts, row)
            reported = delegate.title_room(option, index)
            if reported >= whole > reported - 6:  # (the old room said one line, the drawn room needs two)
                lines, widest = style_lines("SSH-Schlüssel", drawn_room(parts, delegate, option), option.font)
                assert lines == 2 or widest <= drawn_room(parts, delegate, option)
                height = parts.visualItemRect(parts.item(row)).height()
                assert height >= lines * metrics.lineSpacing() + 4, (width, lines, height)
        parts.close()
    finally:
        i18n.set_language("en")
        theme.apply("system", qapp)


@pytest.mark.parametrize("language", ["de", "fi"])
def test_a_word_wider_than_the_row_is_elided_with_its_whole_title_in_the_tooltip(qapp, language):
    """Projektordner / Projektikansio do not fit a palette of 150 px in one word: elided, and the tooltip names it."""
    i18n.set_language(language)
    try:
        theme.apply("light", qapp)
        parts = make_list(150)
        laid_out(parts, qapp)
        cut = []
        for row in range(parts.count()):
            delegate, index, option = drawn_option(parts, row)
            title = parts.item(row).text()
            lines, widest = style_lines(title, drawn_room(parts, delegate, option), option.font)
            tip = delegate.tooltip_of(option, index)
            if widest > drawn_room(parts, delegate, option) + 0.5:
                cut.append(title)
                assert title in tip, (title, tip)
                assert i18n.tr(B.KINDS[parts.item(row).data(Qt.ItemDataRole.UserRole)].help) in tip
            else:
                assert tip == parts.item(row).toolTip() or title not in tip.split("<")[0], (title, tip)
        assert cut, "a palette of 150 px cuts at least one long word in this language"
        parts.close()
    finally:
        i18n.set_language("en")
        theme.apply("system", qapp)
