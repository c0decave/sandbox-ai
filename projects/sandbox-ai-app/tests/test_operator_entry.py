"""`sandbox-ai-app --operator NAME[@HOST]`: the option read (and refused when it names no sandbox), passed to the app
that runs already as one word on its own socket (an older app ignores it), and the app's process ending with 2 for a
bad target before any window."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

QtNetwork = pytest.importorskip("PySide6.QtNetwork", reason="PySide6 is not installed")
from PySide6.QtNetwork import QLocalSocket  # noqa: E402

from sandbox_ai_app import main as app_main, single_instance  # noqa: E402

from test_single_instance import spin  # noqa: E402

APP = Path(__file__).resolve().parents[1]


def test_the_option_is_read_and_taken_out_of_the_arguments():
    assert app_main.operator_target(["app", "--operator", "web", "--hidden"]) == ("web", ["app", "--hidden"])
    assert app_main.operator_target(["app", "--operator=web@lab"]) == ("web@lab", ["app"])
    assert app_main.operator_target(["app", "--foreground"]) == (None, ["app", "--foreground"])
    for bad in (["app", "--operator"], ["app", "--operator", "a b"], ["app", "--operator=-x"],
                ["app", "--operator", "web@lab@x"], ["app", "--operator", "web;rm"]):
        assert app_main.operator_target(bad)[0] is False, bad


def test_a_bad_target_ends_the_start_with_2_before_any_window(tmp_path):
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "XDG_RUNTIME_DIR": str(tmp_path), "HOME": str(tmp_path)}
    done = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); "
                           "from sandbox_ai_app.main import main; sys.exit(main(['sandbox-ai-app', '--operator', "
                           "'a b']))", str(APP)], env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 2 and "--operator takes NAME or NAME@HOST" in done.stderr


def test_a_second_start_with_operator_asks_the_running_app_for_that_window(qapp, tmp_path):
    path = tmp_path / "run" / "app.sock"
    first = single_instance.Instance(path)
    assert first.claim() is True
    asked = []
    first.asked.connect(asked.append)
    second = single_instance.Instance(path)
    second.operator = "web@lab"
    assert second.claim() is False
    assert spin(qapp, lambda: asked == ["show", "operator web@lab"]), asked
    for noise in (b"operator a b", b"operator " + b"x" * 300, b"operator -rf", b"operatorweb"):
        client = QLocalSocket()
        client.connectToServer(str(path))
        assert client.waitForConnected(500)
        client.write(noise)
        client.flush()
        client.waitForBytesWritten(500)
        spin(qapp, lambda: False, 0.2)
        client.disconnectFromServer()
    assert asked == ["show", "operator web@lab"], "nothing else is heard"
    first.release()
