"""Where 127.0.0.1 is in the sandbox's browser (the user, 2026-11-28: "ich habe einen browser gestartet der aber unter
127.0.0.1:8000 direkt zugriff auf cairn hat ... was ist da los?"): the browser shares the pod's network namespace, so
its 127.0.0.1 is the sandbox's own loopback - Cairn's board, the agent's servers, a service -, never the human's
machine but for the ports released with --allow-host-port. The start's notes, `browser start`'s, the dry run and the
record the app's view reads (run.json "browser": "opens", "host_ports"; sandbox-ai list) say it."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


b = load("browser_loopback_test", "browser.py")
starts = load("starts_loopback_test", "starts.py")


def test_the_record_and_the_listing_say_what_it_opens_on_and_the_ports_released():
    record = starts.record_browser({"browser": {
        "kind": "chromium", "control": "human", "vnc": "/r/x.browser-vnc/vnc.sock",
        "opens": {"page": "cairn", "url": "http://127.0.0.1:8000/"}, "host_ports": [3080, "x", 70000]}})
    assert record["opens"] == {"page": "cairn", "url": "http://127.0.0.1:8000/"} and record["host_ports"] == [3080]
    forged = starts.record_browser({"browser": {"kind": "chromium", "control": "human",
                                                "opens": {"page": "cairn", "url": "https://evil.example/"}}})
    assert forged["opens"] is None and forged["host_ports"] == [], "only a page of the sandbox's loopback is named"


def test_the_notes_say_where_127_0_0_1_is():
    from types import SimpleNamespace
    a = SimpleNamespace(browser="chromium", browser_control="human", browser_profile=None, vpn_profile=None,
                        cairn_container=None, agent="claude", browser_container={"name": "browser"},
                        allow_host_port=[], offline=False, no_proxy=False)
    notes = b.notes(a)
    assert any("127.0.0.1 in it is the sandbox's own loopback" in line and "never your machine's" in line
               for line in notes), notes
    assert not any("opens on" in line or "except" in line for line in notes)


@pytest.fixture
def host(tmp_path):
    from live_fakes import Host
    return Host(tmp_path / "host")


def test_e2e_a_start_with_cairn_says_its_board_is_the_sandboxs_and_which_ports_are_yours(host):
    done = host.run("claude", "--cairn", "--allow-host-port", "3080", "--dry-run")
    assert done.returncode == 0, done.stderr
    assert "browser: it opens on Cairn's board (127.0.0.1:8000 is this sandbox, not your machine)" in done.stderr, \
        done.stderr
    assert "127.0.0.1 in it is the sandbox's own loopback - what the agent, Cairn or a service serves there -, never " \
           "your machine's - except 127.0.0.1:3080, your machine's (--allow-host-port)" in done.stderr
    plan = json.loads(done.stdout)["browser"]
    assert plan["start_url"] == "http://127.0.0.1:8000/"
