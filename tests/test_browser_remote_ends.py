"""A browser's end on ANOTHER host said in the app (check 5, 2027-01-01: the app on Linux, the session on a host - the
user's own setup). The app's view of a local browser reads its display's state (DISPLAY_STATE "ended": its window
closed, a crash - its runtime starts it again) beside its socket; a remote one's is on the host, and the view never
looked (BrowserPanel.check_ended skips a forwarded view): a browser that ended and came back there was never said.
`sandbox-ai list --json` - the read the app makes of every host - names it with the browser: "display" {"ended",
"gone"}."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


st = load("starts_for_remote_browser_ends", "sandbox/starts.py")
BROWSER = {"kind": "chromium", "control": "both", "profile": "fresh", "vnc": "/home/alice/r/claude-1.browser-vnc/vnc.sock",
           "cdp": "http://127.0.0.1:9222", "container": "agent-claude-1-service-browser"}


def test_the_listing_names_how_often_the_browser_ended_and_why_it_is_not_started_again(tmp_path):
    run = tmp_path / "claude-1"
    run.mkdir()
    display = tmp_path / "claude-1.browser-vnc"
    display.mkdir(mode=0o700)
    (display / "display.json").write_text(json.dumps({"size": [1280, 800], "resizable": True, "why": None,
                                                     "ended": {"why": "signal SIGSEGV", "count": 2}}))
    found = st.record_browser({"browser": BROWSER, "directory": str(run)})
    assert found["display"] == {"ended": {"why": "signal SIGSEGV", "count": 2}, "gone": None}, found
    (display / "display.json").write_text(json.dumps({"size": [1280, 800], "gone": "it ended 21 times"}))
    assert st.record_browser({"browser": BROWSER, "directory": str(run)})["display"]["gone"] == "it ended 21 times"


def test_nothing_is_named_without_a_display_state(tmp_path):
    run = tmp_path / "claude-1"
    run.mkdir()
    assert "display" not in st.record_browser({"browser": BROWSER, "directory": str(run)})
    assert "display" not in st.record_browser({"browser": BROWSER})


def test_status_takes_a_container_never_made_for_one_still_to_come_not_for_one_removed(tmp_path, monkeypatch):
    """The browser's container is made after run.json names it (check 5): `no such container` with no display state
    (its runtime never ran) is one still to come - not "gone" -; with a display state it was removed."""
    bl = load("browser_live_for_remote_ends", "sandbox/browser_live.py")
    run = tmp_path / "claude-1"
    run.mkdir()
    record = {"run": "claude-1", "directory": str(run), "browser": {**BROWSER, "container": "agent-c-service-browser"}}
    missing = lambda argv, **kw: type("Done", (), {"returncode": 125, "stdout": "",  # noqa: E731
                                                   "stderr": "Error: no such container agent-c-service-browser"})()
    assert bl.browser_ended(record, missing) is None, "not made yet: it is to come"
    display = tmp_path / "claude-1.browser-vnc"
    display.mkdir(mode=0o700)
    (display / "display.json").write_text(json.dumps({"size": [1280, 800]}))
    assert bl.browser_ended(record, missing) == "its container is gone (removed)"
