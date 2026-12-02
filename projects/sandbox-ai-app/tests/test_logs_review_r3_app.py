"""Review r3 (0.2.54): the log viewer's Follow says what a look left out."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import run_logs  # noqa: E402

from test_run_logs_app import look, viewer  # noqa: E402,F401 - the fixture
from test_run_logs_app import pytestmark  # noqa: E402,F401


def test_follow_says_that_lines_were_skipped(viewer):  # noqa: F811
    """Follow asks for the newest 20,000 of the lines written since its last look (and sandbox-ai reads at most 8 MiB of
    them): what was left out was never said, the view went on as if it were whole."""
    window = viewer([look(["first"], 10), {**look(["a", "b"], 30), "skipped_lines": 5000, "gap_bytes": 0},
                     {**look(["c"], 50), "skipped_lines": 0, "gap_bytes": 3 << 20}, look(["d"], 60)])
    window.tick()
    text = window.text.toPlainText().splitlines()
    assert text[-3:] == ["[… 5000 lines skipped: written faster than they are read …]", "a", "b"]
    assert "5000 lines" in window.status.text()
    window.tick()
    text = window.text.toPlainText().splitlines()
    assert text[-2] == "[… 3.0 MiB skipped: written faster than they are read …]" and text[-1] == "c"
    window.tick()
    assert window.text.toPlainText().splitlines()[-2:] == ["c", "d"], "nothing skipped: nothing said"
