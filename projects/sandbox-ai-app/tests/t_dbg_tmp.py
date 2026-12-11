import time
import traceback
from PySide6 import QtWidgets, QtCore
from test_flicker_data import GIB, MEMORY_WARNING, live, register, series
from test_flicker_data import big, env  # noqa
from flicker_probe import settle, spin

T0 = [0]


class Geo(QtCore.QObject):
    def eventFilter(self, watched, event):
        if watched.isWidgetType() and watched.objectName() == "pageScroll" and \
                event.type() in (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.Move) and T0[0]:
            if time.monotonic() - T0[0] > 4 and not getattr(self, "shown", False):
                self.shown = True
                print("STACK", "".join(traceback.format_stack(limit=25)[:-1]))
            print("GEO", round(time.monotonic() - T0[0], 2), watched.isVisible(), id(watched) % 10000, event.type().name,
                  watched.size().toTuple())
        return False


def test_dbg(big, env, monkeypatch):
    names = []
    for number in range(30):
        run = f"claude-web{number}"
        register(env, run, f"web{number}", f"/p/web{number}", mcp_servers=["git"])
        names.append(run)
        series(env, run, f"/p/web{number}", 1.5, 6 * GIB)
    register(env, "mcp-git", "git", "/srv", kind="mcp", mcp_name="git", agent=None)
    window = big()

    def write(round_):
        for number, run in enumerate(names):
            live(env, run, {"cpu": 0.5 + (round_ + number) % 7 * 0.1, "cpu_pct": 10.0 + (round_ * 3 + number) % 80,
                            "mem": int((2 + (number % 5) + round_ * 0.01) * GIB), "mem_lim": 8 * GIB, "rd": 2048 * round_,
                            "wr": 4096 * round_, "rx": 100 * round_, "tx": 50 * round_, "pids": 40 + round_ % 5}, [MEMORY_WARNING] if (number + round_ // 4) % 5 == 0 else [])
        live(env, "mcp-git", {"cpu": 0.2, "mem": GIB, "pids": 3})
        live(env, "host", {"cpu_pct": 42.0, "cpus": 8, "load1": 1.5, "mem_total": 32 * GIB, "mem_avail": 20 * GIB})
    def wrap(cls, name):
        orig = getattr(cls, name)

        def traced(self, *a, **k):
            if T0[0] and time.monotonic() - T0[0] > 5.0 and isinstance(self, (QtWidgets.QApplication, QtWidgets.QMainWindow)):
                print("CALL", cls.__name__, name, round(time.monotonic() - T0[0], 2))
                print("".join(traceback.format_stack(limit=6)[:-1]))
            return orig(self, *a, **k)
        monkeypatch.setattr(cls, name, traced)
    for cls, name in ((QtWidgets.QApplication, "setStyleSheet"), (QtWidgets.QApplication, "setPalette"), (QtWidgets.QApplication, "setFont"), (QtWidgets.QWidget, "setStyleSheet"), (QtWidgets.QWidget, "setFont"), (QtWidgets.QWidget, "setPalette"), (QtWidgets.QWidget, "resize")):
        wrap(cls, name)
    geo = Geo()
    QtWidgets.QApplication.instance().installEventFilter(geo)
    from flicker_keep import Keep, run_changing, stage
    from flicker_probe import Probe
    T0[0] = time.monotonic()
    window.show_page("monitor", raise_window=False)
    settle(900)
    write(0)
    print("A", round(time.monotonic() - T0[0], 2))
    settle(500)
    print("B stage", round(time.monotonic() - T0[0], 2))
    staged = stage(window)
    print("C keep", round(time.monotonic() - T0[0], 2))
    keep = Keep(window)
    print("D run", round(time.monotonic() - T0[0], 2))
    with Probe() as probe:
        run_changing(window, write, ms=5000, keep=keep)
    print("END", round(time.monotonic() - T0[0], 2))
