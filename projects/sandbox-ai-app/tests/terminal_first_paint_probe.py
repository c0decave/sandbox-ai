"""Pixels of a NEW terminal tab's first frames on a real X server (run by test_terminal_first_paint.py under Xvfb):
a tab is added and shown at once (TerminalsPage.open) and the screen under its view is grabbed as fast as the event loop
goes. Prints one JSON line {"theme", "background", "colours": {colour: samples}}: with the fix only the theme's terminal
background is ever seen (before: Chromium's white, then terminal.html's grey #1e1e1e).

    DISPLAY=:N QT_QPA_PLATFORM=xcb python tests/terminal_first_paint_probe.py THEME"""
import json
import shutil
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QMainWindow, QTabWidget

from sandbox_ai_app import terminal, theme

HERE = Path(__file__).resolve().parent


def main(name, tabs_made=2, seconds=1.5):
    app = QApplication([])
    theme.apply(name)
    web = Path(tempfile.mkdtemp()) / "web"
    (web / "vendor").mkdir(parents=True)
    for file in ("terminal.html", "terminal.js"):
        shutil.copy(Path(terminal.__file__).parent / "web" / file, web / file)
    for file in ("xterm.js", "addon-fit.js", "xterm.css"):
        shutil.copy(HERE / "fake_xterm" / file, web / "vendor" / file)
    window, tabs = QMainWindow(), QTabWidget()
    window.setCentralWidget(tabs)
    first = terminal.TerminalView(["sh", "-c", "sleep 20"], web=web)
    tabs.addTab(first, "first")
    window.resize(800, 500)
    window.move(0, 0)
    window.show()
    views, colours = [first], Counter()

    def pump(span):
        end = time.monotonic() + span
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.002)
    pump(3)
    for number in range(tabs_made):
        view = terminal.TerminalView(["sh", "-c", "sleep 20"], web=web)
        views.append(view)
        tabs.addTab(view, f"t{number}")
        tabs.setCurrentIndex(tabs.count() - 1)
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            corner = view.view.mapToGlobal(QPoint(20, 20))
            image = window.screen().grabWindow(0, corner.x(), corner.y(), 300, 100).toImage()
            for y in range(0, image.height(), 10):
                for x in range(0, image.width(), 10):
                    colours[image.pixelColor(x, y).name()] += 1
        pump(0.3)
    print(json.dumps({"theme": name, "background": theme.data()["terminal"]["background"].lower(),
                      "colours": dict(colours)}))
    for view in views:
        view.close_terminal()
    terminal.shutdown()


if __name__ == "__main__":
    main(sys.argv[1])
