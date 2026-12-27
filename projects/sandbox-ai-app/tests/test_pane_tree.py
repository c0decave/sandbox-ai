"""The shared tree of split panes (pane_tree.py; user 2026-12-26: "die geteilte pane soll verschiebbar sein"): the line
between two panes shows (in the accent colour under the mouse), resizes with a drag of the mouse, keeps a pane's
least size and makes the panes equal on a double click; a pane moves left/right/up/down, swaps with another, and goes
by a drag of its grip onto another pane's edge (beside it) or middle (swapped) - also into another tree of its kind;
a tab under a pane being dragged is shown. Plain widgets stand for the panes (the terminals' and the Files page's own
tests drive them through their pages)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent, QEnterEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel, QSplitter, QTabWidget, QVBoxLayout, QWidget  # noqa: E402

from sandbox_ai_app import pane_tree as T, theme  # noqa: E402

ACTIONS = Qt.DropAction.MoveAction | Qt.DropAction.CopyAction


class Labels(T.Tree):
    """A tree of labels in a window of their own (no base: always framed)."""
    kind = "labels"
    minimum = (60, 40)

    def __init__(self, names, kind=None):
        if kind:
            self.kind = kind
        self.window = QWidget()
        QVBoxLayout(self.window).setContentsMargins(0, 0, 0, 0)
        self.said = []
        super().__init__()
        self.labels = {name: QLabel(name) for name in names}
        first = self.make_frame(self.labels[names[0]], self.labels[names[0]])
        self.seed(first)
        for name in names[1:]:
            self.put(self.make_frame(self.labels[name], self.labels[name]), None, T.RIGHT)
        self.window.resize(900, 600)
        self.window.show()
        QtWidgets.QApplication.processEvents()

    def host(self):
        return self.window

    def say(self, text):
        self.said.append(text)

    def title(self, frame):
        return frame.content.text()

    def frame(self, name):
        return self.frame_of(self.labels[name])


def shape(tree):
    def walk(widget):
        if isinstance(widget, T.PaneFrame):
            return widget.content.text()
        mark = "|" if widget.orientation() == Qt.Orientation.Horizontal else "-"
        return "(" + mark.join(walk(widget.widget(i)) for i in range(widget.count())) + ")"
    return walk(tree.root)


def test_the_line_between_two_panes_shows_and_lights_up_under_the_mouse(qapp):
    tree = Labels(["a", "b"])
    root = tree.root
    assert isinstance(root, T.Splitter) and root.handleWidth() == T.HANDLE >= 6 and not root.childrenCollapsible()
    handle = root.handle(1)
    assert isinstance(handle, T.Handle) and handle.cursor().shape() == Qt.CursorShape.SplitHCursor
    centre = handle.rect().center()
    image = handle.grab().toImage()
    assert image.pixelColor(centre.x(), centre.y()).name() == theme.colors()["border"].lower(), "a line, not nothing"
    QtWidgets.QApplication.sendEvent(handle, QEnterEvent(QPointF(1, 5), QPointF(1, 5), QPointF(1, 5)))
    image = handle.grab().toImage()
    assert handle.hovered and image.pixelColor(0, 5).name() == theme.colors()["accent"].lower(), "accent: hovered"
    QtWidgets.QApplication.sendEvent(handle, QEvent(QEvent.Type.Leave))
    assert not handle.hovered


def test_a_drag_of_the_line_resizes_and_a_double_click_makes_them_equal(qapp):
    tree = Labels(["a", "b"])
    root, handle = tree.root, tree.root.handle(1)
    first, second = root.sizes()
    assert abs(first - second) < 20
    start = handle.rect().center()
    QTest.mousePress(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    for step in range(1, 11):
        QTest.mouseMove(handle, start + QPoint(-20 * step, 0))
    QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start + QPoint(-200, 0))
    qapp.processEvents()
    one, two = root.sizes()
    assert one < first - 150 and two > second + 150, (first, second, one, two)
    QTest.mouseDClick(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, handle.rect().center())
    one, two = root.sizes()
    assert abs(one - two) <= 1, "equal again"


def test_no_pane_gets_smaller_than_its_least_size_and_none_collapses(qapp):
    tree = Labels(["a", "b"])
    root = tree.root
    root.setSizes([5000, 1])
    qapp.processEvents()
    assert root.widget(1).width() >= Labels.minimum[0] and root.sizes()[1] >= Labels.minimum[0]
    assert tree.frame("b").minimumWidth() == Labels.minimum[0]


def test_sizes_stay_when_another_pane_is_split_or_closed(qapp):
    tree = Labels(["a", "b"])
    tree.root.setSizes([600, 294])
    qapp.processEvents()
    before = tree.frame("a").width()
    tree.labels["c"] = QLabel("c")
    tree.insert(tree.labels["b"], tree.labels["c"], T.DOWN)
    qapp.processEvents()
    assert shape(tree) == "(a|(b-c))" and abs(tree.frame("a").width() - before) <= 2
    tree.remove(tree.frame("c"))
    qapp.processEvents()
    assert shape(tree) == "(a|b)" and abs(tree.frame("a").width() - before) <= 2


def test_moves_left_right_up_and_down_and_their_reasons(qapp):
    tree = Labels(["a", "b", "c"])
    assert shape(tree) == "(a|b|c)"
    assert tree.move_why(tree.frame("a"), T.LEFT) == "The pane is at the left edge already"
    assert tree.move_why(tree.frame("c"), T.RIGHT) == "The pane is at the right edge already"
    assert tree.move_to(tree.frame("c"), T.LEFT) and shape(tree) == "(a|c|b)"
    assert tree.move_to(tree.frame("a"), T.RIGHT) and shape(tree) == "(c|a|b)"
    assert tree.move_why(tree.frame("a"), T.UP) is None, "out of the row: the whole width at the top"
    assert tree.move_to(tree.frame("a"), T.UP) and shape(tree) == "(a-(c|b))"
    assert tree.move_why(tree.frame("a"), T.UP) == "The pane is at the top already"
    assert tree.move_to(tree.frame("b"), T.UP) and shape(tree) == "(a-b-c)", "out of its row, above it"
    assert tree.move_to(tree.frame("c"), T.LEFT) and shape(tree) == "(c|(a-b))"
    one = Labels(["x"])
    assert one.move_why(one.frame("x"), T.LEFT) == "There is no other pane here"
    entries = {entry[0]: entry for entry in tree.move_entries(tree.frame("c"))}
    assert set(entries) == {"Move left", "Move right", "Move up", "Move down", "Swap with…"}
    assert not entries["Move left"][1] and entries["Move left"][2] == "The pane is at the left edge already"
    entries["Move right"][3]()
    assert shape(tree) == "((a-b)|c)"


def test_swap_takes_the_other_ones_place_and_size(qapp, monkeypatch):
    from sandbox_ai_app import widgets
    tree = Labels(["a", "b"])
    tree.root.setSizes([600, 294])
    qapp.processEvents()
    assert tree.swap_with(tree.frame("a")) and shape(tree) == "(b|a)", "two panes: no question"
    qapp.processEvents()
    assert tree.frame("b").width() > tree.frame("a").width(), "the place and its size"
    tree.labels["c"] = QLabel("c")
    tree.insert(tree.labels["a"], tree.labels["c"], T.DOWN)
    asked = []
    monkeypatch.setattr(widgets, "choose", lambda parent, title, text, choices, **_: asked.append(choices) or
                        next(key for key, label in choices if label == "c"))
    assert tree.swap_with(tree.frame("b")) and shape(tree) == "(c|(a-b))"
    assert [label for _key, label in asked[0]] == ["a", "c"]
    assert all(frame.isVisible() for frame in tree.frames)


def drag_onto(tree, frame, target_tree, target, where, monkeypatch):
    """FRAME of TREE dragged by its grip onto WHERE ("left", "middle", ...) of TARGET of TARGET_TREE: the drop zones
    shown, the drop made; (the zone's overlay, whether the drop was taken)."""
    seen = {}

    def run(drag):
        overlays = [w for w in target.findChildren(T.Zones) if w.frame is target]
        assert overlays, "the target shows its drop zones while the drag goes on"
        zones = overlays[0]
        rect = zones.rect()
        point = {"left": QPoint(5, rect.height() // 2), "right": QPoint(rect.width() - 5, rect.height() // 2),
                 "up": QPoint(rect.width() // 2, 5), "down": QPoint(rect.width() // 2, rect.height() - 5),
                 "middle": rect.center()}[where]
        mime = drag.mimeData()
        QtWidgets.QApplication.sendEvent(zones, QDragEnterEvent(QPointF(point), ACTIONS, mime,
                                                                Qt.MouseButton.LeftButton,
                                                                Qt.KeyboardModifier.NoModifier))
        move = QDragMoveEvent(QPointF(point), ACTIONS, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        move.setAccepted(False)
        QtWidgets.QApplication.sendEvent(zones, move)
        seen["zone"], seen["moved"] = zones.zone, move.isAccepted()
        dropped = QDropEvent(QPointF(point), ACTIONS, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        dropped.setAccepted(False)
        QtWidgets.QApplication.sendEvent(zones, dropped)
        seen["taken"] = dropped.isAccepted()
        return Qt.DropAction.MoveAction
    monkeypatch.setattr(T, "exec_drag", run)
    tree.drag(frame)
    QtWidgets.QApplication.processEvents()
    assert not [w for w in target_tree.window.findChildren(T.Zones) if w.isVisible()], "no zones after the drag"
    return seen


@pytest.mark.parametrize("where, result", [("left", "(b|a|c)"), ("right", "(a|b|c)"), ("up", "((b-a)|c)"),
                                           ("down", "((a-b)|c)"), ("middle", "(b|a|c)")])
def test_a_pane_dragged_by_its_grip_onto_another_goes_to_that_side_or_swaps(qapp, monkeypatch, where, result):
    tree = Labels(["a", "b", "c"])
    seen = drag_onto(tree, tree.frame("b"), tree, tree.frame("a"), where, monkeypatch)
    assert seen["moved"] and seen["taken"] and seen["zone"] == {"middle": T.SWAP}.get(where, where)
    if where == "middle":
        assert shape(tree) == "(b|a|c)"
    else:
        assert shape(tree) == result


def test_a_pane_goes_into_another_tree_of_its_kind_and_not_of_another(qapp, monkeypatch):
    one, two = Labels(["a", "b"]), Labels(["x"])
    two.window.move(950, 0)
    seen = drag_onto(one, one.frame("b"), two, two.frame("x"), "right", monkeypatch)
    assert seen["taken"] and shape(two) == "(x|b)" and shape(one) == "a"
    assert two.frame_of(one.labels["b"]).tree is two
    seen = drag_onto(two, two.frame_of(one.labels["b"]), one, one.frame("a"), "middle", monkeypatch)
    assert seen["zone"] == T.LEFT or seen["zone"] in T.DIRECTIONS, "between trees: no swap, an edge"
    other, seen = Labels(["p"], kind="others"), []
    monkeypatch.setattr(T, "exec_drag", lambda drag: seen.append((other.window.findChildren(T.Zones),
                                                                  one.window.findChildren(T.Zones))))
    one.drag(one.frame("a"))
    assert seen and not seen[0][0] and seen[0][1], "another kind shows no zones, its own kind does"


def test_a_tree_that_is_full_takes_no_pane_and_says_why(qapp, monkeypatch):
    names = [str(n) for n in range(T.LEAVES_MAX)]
    full, small = Labels(names), Labels(["a", "b"])
    seen = drag_onto(small, small.frame("b"), full, full.frame("0"), "right", monkeypatch)
    assert not seen["moved"] and not seen["taken"] and full.count() == T.LEAVES_MAX and small.count() == 2
    assert full.said and "12 panes are open here" in full.said[-1]


def test_the_grip_shows_with_two_panes_and_its_click_has_the_pane_s_commands(qapp, monkeypatch):
    from sandbox_ai_app import widgets
    tree = Labels(["a"])
    grip = tree.frame("a").grip
    assert not grip.isVisible(), "one pane: no grip"
    tree.labels["b"] = QLabel("b")
    tree.insert(tree.labels["a"], tree.labels["b"], T.RIGHT)
    qapp.processEvents()
    assert grip.isVisible() and tree.frame("b").grip.isVisible()
    assert grip.toolTip() and grip.accessibleName() == "Move pane"
    shown = []
    monkeypatch.setattr(widgets, "exec_dropped", lambda menu, where=None: shown.append(
        [a.text() for a in menu.actions()]))
    QTest.mouseClick(grip, Qt.MouseButton.LeftButton)
    assert shown and {"Move left", "Move right", "Swap with…"} <= set(shown[0])
    assert tree.focused() is tree.frame("a"), "the commands act on the pane whose grip it is"


def test_a_tab_under_a_dragged_pane_is_shown(qapp, monkeypatch, wait):
    tabs = QTabWidget()
    tabs.addTab(QWidget(), "one")
    tabs.addTab(QWidget(), "two")
    tabs.show()
    follow = T.follow_drags(tabs)
    tree = Labels(["a", "b"])
    bar = tabs.tabBar()

    def run(drag):
        point = bar.tabRect(1).center()
        QtWidgets.QApplication.sendEvent(bar, QDragEnterEvent(QPointF(point), ACTIONS, drag.mimeData(),
                                                               Qt.MouseButton.LeftButton,
                                                               Qt.KeyboardModifier.NoModifier))
        wait(lambda: tabs.currentIndex() == 1, 3)
        return Qt.DropAction.IgnoreAction
    monkeypatch.setattr(T, "exec_drag", run)
    tree.drag(tree.frame("a"))
    assert tabs.currentIndex() == 1 and follow.index == 1
    tabs.deleteLater()
