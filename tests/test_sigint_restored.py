"""A run started with SIGINT ignored (a shell's `&`, a CI step) still ends on `timeout --signal=INT` with pytest's
summary: conftest gives SIGINT its handler back. Before, the interrupt was ignored, the run went on until it was killed
(no summary, no names of the tests that hung), and the tests' own children inherited the ignored signal (Ctrl-C tests
of sessions failed only in background runs)."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent


def test_both_conftests_load_it():
    for conftest in (ROOT / "conftest.py", ROOT.parent / "projects/sandbox-ai-app/tests/conftest.py"):
        assert "sigint_restore" in conftest.read_text(), conftest


def test_an_ignored_sigint_is_given_back_so_an_interrupted_run_says_its_summary(tmp_path):
    (tmp_path / "test_sleeps.py").write_text("import time\n\ndef test_waits():\n    time.sleep(60)\n")
    child = subprocess.Popen(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "sigint_restore", "-s",
         str(tmp_path / "test_sleeps.py")],
        cwd=tmp_path, env={**os.environ, "PYTHONPATH": str(ROOT)}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_IGN))
    try:
        time.sleep(3)
        child.send_signal(signal.SIGINT)
        out, _ = child.communicate(timeout=20)
    finally:
        if child.poll() is None:
            child.kill()
    assert "KeyboardInterrupt" in out or "Interrupted" in out, out[-2000:]
    assert child.returncode == 2, (child.returncode, out[-2000:])
