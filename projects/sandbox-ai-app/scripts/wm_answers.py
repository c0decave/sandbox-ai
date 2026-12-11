"""Records what YOUR window manager does with the windows of a Qt app (what tests/recorded/spectrwm_3_4_1.json is): a
dialog (transient for a main window) is shown, resized, moved, given a larger minimum size; a dialog without a parent;
two plain windows side by side. For each step the geometry events the window manager answered with (those Qt flags as
spontaneous) and the geometry the window has afterwards. Used to make the tests' stand-in window manager
(tests/test_flicker_wm_place.py: CentringWindowManager) do what the real one does.

    QT_QPA_PLATFORM=xcb python3 scripts/wm_answers.py > my_window_manager.json

(on a desktop with the window manager running, or under Xvfb with scripts/flicker_wm.sh's window manager; the windows
appear for about ten seconds). Needs PySide6 only."""
import json
import sys
import time

from PySide6 import QtCore, QtWidgets

app = QtWidgets.QApplication(sys.argv)
Event = QtCore.QEvent.Type
steps = []
current = {"answer": []}


class Spy(QtCore.QObject):
    def eventFilter(self, watched, event):  # noqa: N802
        if watched.isWidgetType() and watched.isWindow() and event.spontaneous():
            if event.type() == Event.Resize:
                current["answer"].append(["Resize", event.size().width(), event.size().height(), watched.objectName()])
            elif event.type() == Event.Move:
                current["answer"].append(["Move", event.pos().x(), event.pos().y(), watched.objectName()])
        return False


spy = Spy()
app.installEventFilter(spy)


def spin(ms):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.002)


def step(text, widget, action):
    current["answer"] = []
    action()
    spin(700)
    rect = widget.geometry()
    steps.append({"app": text, "answer": current["answer"], "geometry": [rect.x(), rect.y(), rect.width(), rect.height()]})


main = QtWidgets.QWidget()
main.setObjectName("main")
main.resize(900, 600)
step("the main window is shown", main, main.show)
dialog = QtWidgets.QDialog(main)
dialog.setObjectName("dialog")
dialog.resize(400, 200)
dialog.move(100, 100)
step("dialog: show 400x200 asked at (100, 100)", dialog, dialog.show)
step("dialog: resize to 400x300", dialog, lambda: dialog.resize(400, 300))
step("dialog: move to (50, 50)", dialog, lambda: dialog.move(50, 50))
step("dialog: setGeometry (60, 60, 500, 350)", dialog, lambda: dialog.setGeometry(60, 60, 500, 350))
step("dialog: setMinimumSize 600x400", dialog, lambda: dialog.setMinimumSize(600, 400))
step("dialog: setMinimumSize 300x200", dialog, lambda: dialog.setMinimumSize(300, 200))
step("dialog: move to (200, 200)", dialog, lambda: dialog.move(200, 200))
dialog.close()
spin(300)
alone = QtWidgets.QDialog()
alone.setObjectName("dialog without a parent")
alone.resize(400, 200)
alone.move(100, 100)
step("dialog without a parent: show 400x200 asked at (100, 100)", alone, alone.show)
step("dialog without a parent: resize to 450x260", alone, lambda: alone.resize(450, 260))
alone.close()
spin(300)
plain = QtWidgets.QWidget()
plain.setObjectName("plain window")
plain.resize(400, 200)
step("plain window: show 400x200", plain, plain.show)
step("plain window: resize to 500x300", plain, lambda: plain.resize(500, 300))
step("plain window: setMinimumSize 900x700", plain, lambda: plain.setMinimumSize(900, 700))
step("plain window: setMinimumSize 0x0", plain, lambda: plain.setMinimumSize(0, 0))
plain.close()
main.close()
screen = app.primaryScreen().geometry()
json.dump({"screen": [screen.width(), screen.height()], "platform": app.platformName(), "steps": steps}, sys.stdout,
          indent=1)
print()
