"""Where a process's command line is read with `ps` (macOS: no /proc), it is read whole (-ww): without a terminal
ps cuts the line at 80 columns (BSD ps: 79; procps the same under a test runner), and the words looked for are the
last ones - the forward of an LLM tunnel's ssh (never stopped then: "not ours"), the question of a callback catcher.
Found by tests/test_demo_device.py, whose macOS stand-in asked ps: "serve" was cut off in a checkout with a long
path, status said "not running" and stop left the device behind."""
import importlib.util
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
LAST = "the-last-word-of-a-long-command-line"


def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_ps_test", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def long_running():
    """A process whose command line is far longer than 80 columns, LAST its last word."""
    process = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(60)", *["word-of-ten"] * 20, LAST],
                               stdin=subprocess.DEVNULL)
    try:
        yield process.pid
    finally:
        process.kill()
        process.wait(10)


def without_proc(module, monkeypatch):
    """MODULE as on macOS: its reads of /proc fail."""
    real = module.Path

    def path(*parts):
        found = real(*parts)
        return real("/nonexistent-proc-of-macos", *found.parts[2:]) if found.parts[:2] == ("/", "proc") else found
    monkeypatch.setattr(module, "Path", path)


def test_an_llm_tunnels_ssh_is_known_by_its_last_words(long_running, monkeypatch):
    tunnel = load("llm_tunnel")
    without_proc(tunnel, monkeypatch)
    assert LAST in (tunnel.command_of(long_running) or []), "ps cut the command line"


def test_a_callback_catcher_is_known_by_its_last_words(long_running, monkeypatch):
    relay = load("oauth_relay")
    without_proc(relay, monkeypatch)
    monkeypatch.setattr(relay.sys, "platform", "darwin")
    asked = []

    def run(argv, **kwargs):
        asked.append(argv)
        return subprocess.run(argv, **kwargs)
    assert LAST in relay.command_words(long_running, run=run), "ps cut the command line"
    assert asked and asked[0][:2] == ["ps", "-ww"]
