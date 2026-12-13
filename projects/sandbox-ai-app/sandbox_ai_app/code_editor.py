"""A code editor widget: monospaced, syntax highlighted, with line numbers and a checker's findings underlined in the
theme's colours (the message as tooltip, the line's number in the finding's colour). Made for the Images page's
Containerfile fragment and the project file's editor (project_editor.py)."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QTextCharFormat, QTextCursor, QTextFormat
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QToolTip, QWidget

from . import theme
from .widgets import MONO, safe_tooltip


class LineNumbers(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):  # noqa: N802
        return QSize(self.editor.number_width(), 0)

    def paintEvent(self, event):  # noqa: N802
        self.editor.paint_numbers(event)


class CodeEditor(QPlainTextEdit):
    """A plain-text editor for code: monospaced, highlighted (HIGHLIGHTER: a QSyntaxHighlighter class made for its
    document), with line numbers and a checker's findings underlined (errors and warnings in their colours, the message
    as tooltip: finding_tip). A finding: {"line" (from 1), "column" (from 0), "length", "severity" "error"|"warning"}."""

    HIGHLIGHTER = None

    def __init__(self, read_only=False):
        super().__init__()
        self.setFont(theme.font("hacker") or MONO)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabChangesFocus(True)
        self.setReadOnly(read_only)
        self.numbers = LineNumbers(self)
        self.findings = []
        self.highlighter = self.HIGHLIGHTER(self.document()) if self.HIGHLIGHTER else None
        self.blockCountChanged.connect(self.update_margin)
        self.updateRequest.connect(self.update_numbers)
        self.cursorPositionChanged.connect(self.refresh_selections)
        self.update_margin()

    def number_width(self):
        digits = len(str(max(1, self.blockCount())))
        return 14 + self.fontMetrics().horizontalAdvance("9") * max(2, digits)

    def update_margin(self, *_):
        self.setViewportMargins(self.number_width(), 0, 0, 0)

    def update_numbers(self, rect, dy):
        if dy:
            self.numbers.scroll(0, dy)
        else:
            self.numbers.update(0, rect.y(), self.numbers.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self.update_margin()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        area = self.contentsRect()
        self.numbers.setGeometry(QRect(area.left(), area.top(), self.number_width(), area.height()))

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:
            if self.highlighter is not None:
                self.highlighter.restyle()
            self.refresh_selections()
            self.numbers.update()

    def paint_numbers(self, event):
        c = theme.colors()
        painter = QPainter(self.numbers)
        painter.fillRect(event.rect(), QColor(c["alternate"]))
        marked = {}
        for item in self.findings:
            if item.get("line"):
                marked[item["line"]] = "bad" if item["severity"] == "error" or marked.get(item["line"]) == "bad" \
                    else "warn"
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        height = self.fontMetrics().height()
        current = self.textCursor().blockNumber()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                line = number + 1
                if line in marked:
                    painter.setPen(QColor(theme.color(marked[line])))
                    font = QFont(self.font())
                    font.setBold(True)
                    painter.setFont(font)
                else:
                    painter.setPen(QColor(c["text"] if number == current else c["secondary"]))
                    painter.setFont(self.font())
                painter.drawText(0, top, self.numbers.width() - 6, height, Qt.AlignmentFlag.AlignRight, str(line))
            block = block.next()
            top, bottom = bottom, bottom + round(self.blockBoundingRect(block).height())
            number += 1
        painter.end()

    def set_findings(self, findings):
        self.findings = [f for f in findings if isinstance(f.get("line"), int)]
        self.refresh_selections()
        self.numbers.update()

    def finding_range(self, item):
        """(start, end) character positions a finding underlines."""
        block = self.document().findBlockByNumber(item["line"] - 1)
        if not block.isValid():
            return None
        column = max(0, min(item.get("column") or 0, block.length() - 1))
        length = item.get("length") or (block.length() - 1 - column)
        return block.position() + column, block.position() + column + max(1, length)

    def refresh_selections(self):
        selections = []
        if not self.isReadOnly():
            line = QTextEdit.ExtraSelection()
            line.format.setBackground(QColor(theme.colors()["alternate"]))
            line.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            line.cursor = self.textCursor()
            line.cursor.clearSelection()
            selections.append(line)
        for item in sorted(self.findings, key=lambda f: f["severity"] == "error"):  # errors drawn last
            span = self.finding_range(item)
            if span is None:
                continue
            selection = QTextEdit.ExtraSelection()
            selection.format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)
            selection.format.setUnderlineColor(QColor(theme.color("bad" if item["severity"] == "error" else "warn")))
            cursor = QTextCursor(self.document())
            cursor.setPosition(span[0])
            cursor.setPosition(min(span[1], self.document().characterCount() - 1), QTextCursor.MoveMode.KeepAnchor)
            selection.cursor = cursor
            selections.append(selection)
        self.setExtraSelections(selections)

    def finding_at(self, position):
        for item in self.findings:
            span = self.finding_range(item)
            if span and span[0] <= position <= span[1]:
                return item
        return None

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            point = self.viewport().mapFromGlobal(event.globalPos())
            item = self.finding_at(self.cursorForPosition(point).position())
            if item:
                QToolTip.showText(event.globalPos(), safe_tooltip(self.finding_tip(item)), self)
            else:
                QToolTip.hideText()
            return True
        return super().event(event)

    def finding_tip(self, item):
        """The tooltip of a finding (a subclass says it in its own words)."""
        return str(item.get("message", ""))

    def go_to(self, line, column=0):
        block = self.document().findBlockByNumber(max(0, line - 1))
        cursor = self.textCursor()
        cursor.setPosition(block.position() + max(0, min(column, block.length() - 1)))
        self.setTextCursor(cursor)
        self.centerCursor()
        self.setFocus()
