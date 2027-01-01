"""Review 0.2.92, area app1 (desktop app: Sessions, Terminals/tabs, start page, limits, monitor, hosts, window), round 3:
regression tests of what it found (docs/reviews/092/app1-r3.md)."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend  # noqa: E402
from test_monitor_page import env, page  # noqa: E402,F401 - the fixtures
from test_start_merge_page import end_window, make_window  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

# What `sandbox-ai images --json` prints on a host without Podman (images.py: the refusal with its fix, exit 1).
NO_PODMAN = {"ok": False, "error": "sandbox-ai images: podman is not installed here",
             "refused": "sandbox-ai images: podman is not installed here", "code": "fixes", "restart": None,
             "resume": None, "fixes": [{"id": "tool:podman", "kind": "tool", "name": "podman",
                                        "commands": [["sudo", "apt", "install", "-y", "podman"]]}]}


# -- F1: a command's own refusal as JSON (exit 1) read by host_json as the answer --

def test_host_json_says_a_refusal_printed_as_json_never_returns_it(monkeypatch):
    """F1 (web-r2's class, swept through the app): host_json returned whatever JSON the command printed, also its own
    refusal with exit 1 - `images --json` on a host without Podman. The Board's choosers said "not a list of images"
    (the reason lost); the start's check of its image variants iterated the refusal's keys and found none made, and
    offered to make and build them instead of saying Podman is missing. Now the refusal is the ValueError, in its
    words; a failing command's real answer (a check's {"ok": false, "problems"}) stays the answer."""
    sai = backend.SandboxAI()
    answers = {"images": (1, json.dumps(NO_PODMAN), "sandbox-ai images: podman is not installed here\n"),
               "gc": (1, json.dumps({"ok": False, "problems": ["x"], "plan": []}), "")}
    monkeypatch.setattr(sai, "host_run", lambda host, *args, **kw: answers[args[0]])
    with pytest.raises(ValueError, match="podman is not installed here"):
        sai.host_json("ct1", "images", "--json")
    with pytest.raises(ValueError, match="podman is not installed here"):
        sai.host_image_variants("ct1")
    assert sai.host_json("ct1", "gc", "--check", "--json") == {"ok": False, "problems": ["x"], "plan": []}


def test_own_refusal_tells_a_refusal_from_an_answer():
    assert backend.own_refusal(NO_PODMAN)
    assert backend.own_refusal({"ok": False, "error": "x", "status": 1})
    assert not backend.own_refusal({"ok": False, "error": ""})
    assert not backend.own_refusal({"ok": False, "error": "x", "problems": []})  # (an answer that says it failed)
    assert not backend.own_refusal([NO_PODMAN]) and not backend.own_refusal({"ok": True, "error": "x"})


# -- F2: the System monitor's spend of a run that could not be read --

def test_a_spend_read_that_failed_is_said_never_as_none_counted(page, wait, monkeypatch):
    """F2: `spend run RUN --json` that failed for any reason - a host that did not answer in time, an older sandbox-ai
    there - showed "No model request of web counted yet (the connection proxy counts them)": a run that spent USD 40
    looked as if it spent nothing. Now the failure is said; exit 1 "no spend log of a run" still reads as none."""
    page.show()
    assert wait(lambda: page.data is not None, timeout=60), page.status.text()
    original = page.sai.host_run
    answer = [(124, "", "sandbox-ai spend run: no answer within 60 s")]
    monkeypatch.setattr(page.sai, "host_run", lambda host, *argv, **kw: answer[0] if argv[:2] == ("spend", "run")
                        else original(host, *argv, **kw))
    page.tree.setCurrentItem(page.tree.topLevelItem(0).child(0))
    assert wait(lambda: "Could not read" in page.spend_line.text(), timeout=30), page.spend_line.text()
    assert "no answer within 60 s" in page.spend_line.text() and "counted yet" not in page.spend_line.text()
    answer[0] = (1, "", "sandbox-ai spend: no spend log of a run 'claude-web1' (it is written while a run with the "
                        "connection proxy makes model requests)")
    page.load_spend()
    assert wait(lambda: "No model request of web counted yet" in page.spend_line.text(), timeout=30), \
        page.spend_line.text()


# -- F3: the System monitor's history of another window shown under the window chosen --

def test_a_history_not_read_for_the_window_chosen_is_not_the_one_before(page, wait, monkeypatch, env):
    """F3: the window changed from 24 hours to 30 days and its `stats usage --since 30d` failed (a slow host): the 24
    hours' history stayed, shown as "Model requests of the last 30 days: USD 1.25" and in charts titled "the last 30
    days". Now nothing of the other window is shown; the next look reads it again."""
    from test_monitor_page import spend_log
    spend_log(env, "claude-web1", [{"provider": "anthropic", "model": "claude-haiku-4-5", "billing": "api", "in": 10,
                                    "out": 10, "usd": 1.25}])
    page.show()
    assert wait(lambda: page.history is not None, timeout=60)
    page.tree.setCurrentItem(None)
    page.selection_changed()
    assert "Model requests of the last 24 hours: USD 1.25" in page.spend_line.text()
    original = page.sai.host_run
    monkeypatch.setattr(page.sai, "host_run", lambda host, *argv, **kw: (124, "", "no answer within 60 s")
                        if argv[:2] == ("stats", "usage") else original(host, *argv, **kw))
    index = next(i for i in range(page.window_box.count()) if page.window_box.itemData(i) != "24h")
    page.window_box.setCurrentIndex(index)
    assert wait(lambda: page.history_reading is None and page.history == {}, timeout=30), page.history
    assert "USD 1.25" not in page.spend_line.text(), page.spend_line.text()
    assert page.history_key is None  # (read again at the next look)
    monkeypatch.setattr(page.sai, "host_run", original)
    page.load_history()
    assert wait(lambda: page.history_key is not None, timeout=60)


# -- F4: Ctrl+Q typed in a terminal quit the app --

@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "cwd").mkdir()
    monkeypatch.chdir(tmp_path / "cwd")
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    w = make_window(monkeypatch)
    yield w
    end_window(w)


def test_ctrl_q_on_the_terminals_page_is_the_terminals(window, monkeypatch):
    """F4: on the Terminals page Ctrl+W, Ctrl+Tab and Alt+Left/Right go to the terminal (page_changed), Ctrl+Q did not:
    typed in a terminal (XON, Emacs' quoted-insert C-q) it quit the app - the session tabs closed, no question while
    only sessions ran. There Quit is Ctrl+Shift+Q now (as a terminal emulator's), on every other page Ctrl+Q; macOS
    keeps Cmd+Q (Qt's Ctrl+Q there), which never reaches a terminal program."""
    import sys
    quit_keys = lambda: [k.toString() for k in window.actions["quit"].shortcuts()]  # noqa: E731
    assert quit_keys() == ["Ctrl+Q"]
    monkeypatch.setattr(sys, "platform", "linux")
    window.show_page("terminals")
    assert quit_keys() == ["Ctrl+Shift+Q"]
    window.show_page("launch")
    assert quit_keys() == ["Ctrl+Q"]
    monkeypatch.setattr(sys, "platform", "darwin")
    window.show_page("terminals")
    assert quit_keys() == ["Ctrl+Q"]
