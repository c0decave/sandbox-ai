"""The Tor status in the app (tor_view.py), offscreen: the indicator (green/amber/red/grey with its tooltip), the Tor
window (the circuits as a tree: relay per hop with its country, tor's warnings, New circuits), its place in the browser
view's strip, in the Sessions page's Tor part (its row and right click), the Board's VPN part, and Tor log in the log
viewer. What it shows is read from tor itself through `sandbox-ai tor ...`: against a fake sai (what it was asked and
what it answered), and - the last tests - through the real ./sandbox-ai with only Podman faked and a fake tor control
port (sandbox-ai's tests/fake_tor_control.py, live_fakes.py), on this machine as on a host.

User (2026-11-29): "It is unclear, when you use the browser behind Tor for example, whether Tor really works right now -
how do we solve that?" - "with the Tor network: somehow / somewhere a Tor check, but WITHOUT revealing that it comes
from sandbox-ai - e.g. show Tor in the Board's tools or logs, or the currently connected circuits"."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import types

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QEvent  # noqa: E402

from sandbox_ai_app import backend, run_logs, session_components as SC, theme, tor_view as T, vnc_view as V  # noqa: E402

HOME = os.environ.get("SANDBOX_AI_HOME")

READY = {"ok": True, "state": "ready", "version": "0.4.8.12", "bootstrap": {"percent": 100, "tag": "done",
                                                                           "summary": "Done", "warning": None},
         "circuit_established": True, "circuits_built": 2, "streams": 3, "traffic": {"read": 123456, "written": 7890},
         "warnings": ["Nov 29 10:00:05.000 [warn] Your guard Guardian is failing a very large amount of the circuits."],
         "circuits": [{"id": "11", "status": "BUILT", "purpose": "GENERAL", "streams": 2, "created": "", "flags": [],
                       "hops": [{"nickname": "Guardian", "fingerprint": "A" * 40, "address": "203.0.113.10",
                                 "country": "de", "flags": ["Guard", "Fast"]},
                                {"nickname": "Middleman", "fingerprint": "B" * 40, "address": "203.0.113.20",
                                 "country": "nl", "flags": []},
                                {"nickname": "Exiter", "fingerprint": "C" * 40, "address": "203.0.113.30",
                                 "country": None, "flags": ["Exit"]}]},
                      {"id": "13", "status": "LAUNCHED", "purpose": "GENERAL", "streams": 0, "created": "", "flags": [],
                       "hops": []}]}


class FakeSai:
    """The calls of the app's backend that tor_view makes: what it was asked, and what it answers (STATUS: a document,
    or an exception to raise)."""

    def __init__(self, status=None):
        self.status, self.asked, self.renewed = status or READY, [], []

    def tor_status(self, host, start, circuits=False):
        self.asked.append((host, start, circuits))
        if isinstance(self.status, Exception):
            raise self.status
        document = dict(self.status)
        if not circuits:
            document.pop("circuits", None)
        return document

    def tor_new_identity(self, host, start):
        self.renewed.append((host, start))
        return {"ok": True, "wait": 0, "message": "asked"}


@pytest.fixture(autouse=True)
def synchronous(monkeypatch):
    """The background calls of tor_view run at once (their answers are the test's to look at), and what the app
    remembers of tor's last answers starts empty."""
    def now(function, *args, done, **kw):
        try:
            result = function(*args)
        except Exception as exc:  # noqa: BLE001
            done(None, exc)
            return
        done(result, None)
    monkeypatch.setattr(T, "background", now)
    T.LAST.clear()
    yield
    for window in list(T.WINDOWS.values()):
        try:
            window.close()
        except RuntimeError:
            pass
    T.WINDOWS.clear()


def instance(**record):
    return backend.Instance("session", "session:web", "web", run="claude-1", session="web", state="running",
                            agent="claude", record={"vpn_type": "tor", "vpn_profile": "anon", **record})


# -- what the words and colours say -------------------------------------------------------------------------------

def test_the_four_states_have_their_colour_and_their_words(qapp):
    for state, colour in (("ready", "ok"), ("bootstrapping", "warn"), ("no-circuits", "warn"), ("down", "bad"),
                          ("unknown", "muted")):
        assert T.COLOUR[state] == colour and T.STATES[state]
    assert T.state_of(None) == "unknown" and T.state_of({"state": "weird"}) == "unknown"
    text = T.summary(READY)
    assert text == "Tor works - bootstrapped 100 %, circuits 2, streams 3, tor 0.4.8.12"
    starting = {**READY, "state": "bootstrapping", "bootstrap": {"percent": 45, "summary": "Loading relay descriptors"},
                "circuits_built": 0, "streams": 0}
    assert T.summary(starting).startswith("Tor is starting - bootstrapped 45 %") and \
        "(Loading relay descriptors)" in T.summary(starting)
    down = {"state": "down", "problem": {"code": "no-control", "error": "tor has no control socket here"}}
    assert T.summary(down) == "Tor does not answer: tor has no control socket here"
    assert T.summary(None, "paused") == "Tor: not known - paused" and T.summary(None) == "Tor: not known yet"


def test_a_country_is_its_name_and_code_and_none_is_a_question_mark(qapp):
    assert "DE" in T.country_text("de") and T.country_text(None) == "?" and T.country_text("") == "?"
    assert T.country_text("zz").endswith("ZZ") or T.country_text("zz") == "ZZ"


def test_the_hops_are_entry_middle_and_exit(qapp):
    assert [T.role_text(i, 3, "GENERAL") for i in range(3)] == ["entry", "middle", "exit"]
    assert T.role_text(1, 2, "HS_CLIENT_INTRO") == "last hop"


# -- the indicator ------------------------------------------------------------------------------------------------

def test_the_indicator_is_hidden_until_it_has_a_start_and_then_shows_what_tor_says(qapp):
    sai = FakeSai()
    indicator = T.TorIndicator()
    assert indicator.isHidden() and indicator.property("torState") == "unknown"
    indicator.bind(sai, "local", "web", "web")
    assert not indicator.isHidden() and sai.asked == [("local", "web", False)]
    assert indicator.property("torState") == "ready"
    assert "Tor works - bootstrapped 100 %, circuits 2" in indicator.toolTip()
    assert "nothing is asked of a service on the internet" in indicator.toolTip()
    assert indicator.accessibleName() == "Tor status" and "circuits 2" in indicator.accessibleDescription()
    assert not indicator.icon().isNull()


def test_the_indicator_follows_tor_from_green_to_amber_to_red_and_grey(qapp):
    sai = FakeSai()
    indicator = T.TorIndicator()
    indicator.bind(sai, "local", "web")
    states = [indicator.property("torState")]
    for status in ({**READY, "state": "bootstrapping", "bootstrap": {"percent": 30, "summary": "x"}},
                   {**READY, "state": "no-circuits", "circuits_built": 0},
                   {"ok": True, "state": "down", "problem": {"code": "unreachable", "error": "gone"}},
                   backend.AgentsRefused("web does not run behind Tor", "not-tor")):
        sai.status = status
        indicator.refresh()
        states.append(indicator.property("torState"))
    assert states == ["ready", "bootstrapping", "no-circuits", "down", "unknown"]
    assert "does not run behind Tor" in indicator.toolTip() and indicator.error


def test_a_host_without_the_command_is_grey_with_the_update_words(qapp):
    sai = FakeSai(backend.HostTooOld("coding-101", ("tor", "status"), ["tor"], needs="0.2.53"))
    indicator = T.TorIndicator()
    indicator.bind(sai, "coding-101", "web")
    assert indicator.property("torState") == "unknown" and "coding-101" in indicator.toolTip()


def test_a_click_opens_the_window_of_its_start_once(qapp, monkeypatch):
    sai = FakeSai()
    indicator = T.TorIndicator()
    indicator.bind(sai, "local", "web", "web")
    indicator.click()
    window = T.WINDOWS[("local", "web")]
    assert window.isVisible() and window.windowTitle() == "Tor of web"
    indicator.click()
    assert list(T.WINDOWS.values()) == [window], "the window that is open is raised, not a second one"


def test_it_reads_only_while_shown_and_never_twice_at_once(qapp):
    sai = FakeSai()
    indicator = T.TorIndicator()
    indicator.bind(sai, "local", "web")
    indicator.show()
    assert indicator.timer.isActive()
    indicator.hide()
    assert not indicator.timer.isActive()
    indicator.reading = True
    before = len(sai.asked)
    indicator.refresh()
    assert len(sai.asked) == before


# -- the window ---------------------------------------------------------------------------------------------------

def tree_rows(window):
    rows = []
    for i in range(window.tree.topLevelItemCount()):
        top = window.tree.topLevelItem(i)
        rows.append(([top.text(c) for c in range(5)], [[top.child(j).text(c) for c in range(5)]
                                                        for j in range(top.childCount())]))
    return rows


def test_the_window_shows_each_circuit_with_the_relay_country_and_address_of_every_hop(qapp):
    sai = FakeSai()
    window = T.open_window(None, sai, "local", "web", "web")
    assert sai.asked[-1] == ("local", "web", True), "the window asks for the circuits"
    rows = tree_rows(window)
    assert [top[0] for top, _ in rows] == ["#11: general", "#13: general"]
    assert rows[0][0][4] == "built - streams 2" and rows[1][0][4] == "launched"
    hops = rows[0][1]
    assert [(h[0], h[1], h[3]) for h in hops] == [("entry", "Guardian", "203.0.113.10"),
                                                   ("middle", "Middleman", "203.0.113.20"),
                                                   ("exit", "Exiter", "203.0.113.30")]
    assert "DE" in hops[0][2] and "NL" in hops[1][2] and hops[2][2] == "?"
    assert "Guard" in hops[0][4] and "Exit" in hops[2][4]
    assert window.head.text().startswith("Tor works - bootstrapped 100 %")
    assert "Your guard Guardian is failing" in window.warnings.toPlainText()
    assert "read 120.6 KiB" in window.status_line.text() or "123,456" in window.status_line.text() or \
        "KiB" in window.status_line.text()
    assert window.renew_button.isEnabled() and window.log_button.isEnabled()


def test_what_tor_logged_is_text_never_markup(qapp):
    status = {**READY, "warnings": ["Nov 29 [warn] <b>bold</b> <a href='http://x'>x</a>"],
              "circuits": [{**READY["circuits"][0], "hops": [{"nickname": "<b>x</b>", "fingerprint": "D" * 40,
                                                              "address": None, "country": None, "flags": []}]}]}
    window = T.open_window(None, FakeSai(status), "local", "web")
    assert "<b>bold</b>" in window.warnings.toPlainText()
    assert window.tree.topLevelItem(0).child(0).text(1) == "<b>x</b>"
    assert window.head.textFormat().name == "PlainText"


def test_new_circuits_asks_tor_for_new_circuits_and_reads_again(qapp):
    sai = FakeSai()
    window = T.open_window(None, sai, "local", "web", "web")
    reads = len(sai.asked)
    window.renew_button.click()
    assert sai.renewed == [("local", "web")] and len(sai.asked) == reads + 1
    assert "connections opened from now on use them" in window.status_line.text() or \
        "new circuits" in window.status_line.text().lower()


def test_a_tor_that_does_not_answer_is_red_and_cannot_be_asked_for_new_circuits(qapp):
    down = {"ok": True, "state": "down", "version": "", "bootstrap": {"percent": 0}, "circuits_built": 0, "streams": 0,
            "traffic": {}, "warnings": ["Nov 29 10:00:05.000 [err] Could not bind to 127.0.0.1:9040"],
            "problem": {"code": "no-control", "error": "tor has no control socket here (older sandbox-ai)"}}
    window = T.open_window(None, FakeSai(down), "local", "web")
    assert window.head.text().startswith("Tor does not answer: tor has no control socket")
    assert not window.renew_button.isEnabled() and window.tree.topLevelItemCount() == 0
    assert "Could not bind" in window.warnings.toPlainText()


def test_the_window_of_a_host_names_the_host(qapp):
    window = T.open_window(None, FakeSai(), "coding-101", "web", "web")
    assert window.windowTitle() == "Tor of web on coding-101"


def test_tor_log_opens_the_log_viewer_on_tors_own_lines(qapp, monkeypatch):
    opened = []
    monkeypatch.setattr(run_logs, "open_viewer", lambda parent, sai, inst, which, **kw: opened.append((inst, which)))
    window = T.open_window(None, FakeSai(), "local", "web", "web", instance())
    window.log_button.click()
    assert opened and opened[0][1] == "tor" and opened[0][0].name == "web"
    shim = T.log_instance("local", "web", "web")
    assert run_logs.why_not(shim, "tor") is None and run_logs.cli_name(shim) == "web"


# -- the browser view's strip -------------------------------------------------------------------------------------

def test_the_browser_views_strip_has_the_indicator_only_for_a_browser_behind_tor(qapp, tmp_path):
    sai = FakeSai()
    behind = V.BrowserPanel("Browser: web", tmp_path / "none" / "vnc.sock", tor="chromium", kind="chromium", name="web")
    plain = V.BrowserPanel("Browser: api", tmp_path / "none" / "vnc.sock", kind="chromium", name="api")
    assert behind.tor_indicator.isHidden() and plain.tor_indicator.isHidden()
    assert T.bind_panel(behind, sai, instance()) is True
    assert not behind.tor_indicator.isHidden() and behind.tor_indicator.property("torState") == "ready"
    assert T.bind_panel(plain, sai, backend.Instance("session", "s:api", "api", session="api", state="running",
                                                      record={})) is False
    assert plain.tor_indicator.isHidden()
    assert T.bind_panel("not a panel", sai, instance()) is False
    # one place for it, in the strip beside the badge, a widget of its own
    assert behind.tor_indicator.parent() is behind.strip
    for panel in (behind, plain):
        panel.shutdown()


def test_the_panel_keeps_its_own_status_line_and_commands(qapp, tmp_path):
    """The indicator is a widget of its own: the strip's other widgets and the bar's commands stay as they were."""
    panel = V.BrowserPanel("Browser: web", tmp_path / "none" / "vnc.sock", tor="chromium", kind="chromium", name="web")
    assert panel.tor_badge.isVisibleTo(panel) or not panel.isVisible()
    assert [entry[0] for entry in panel.commands() if entry][0] == "maximise"
    panel.shutdown()


# -- the Sessions page's Tor part ----------------------------------------------------------------------------------

TOR_PART = {"kind": "tor", "name": "anon", "state": "running", "expected": True, "container": "pod-vpn",
            "option": ["--vpn", "anon"], "how": "start", "detail": {"profile": "anon", "type": "tor"}}


def test_the_tor_row_says_what_tor_says_and_a_grey_row_before_it_is_known(qapp):
    plain = SC.row_fields("local", TOR_PART)
    assert plain["cells"][2] == "every connection leaves through Tor" and plain["color"] is None
    said = SC.row_fields("local", TOR_PART, (READY, None))
    assert said["cells"][2] == "every connection leaves through Tor - " + T.summary(READY) and said["color"] is None
    amber = SC.row_fields("local", TOR_PART, ({**READY, "state": "no-circuits", "circuits_built": 0}, None))
    assert amber["color"] == "warn"
    assert "Tor status…" in SC.tip(TOR_PART)
    other = SC.row_fields("local", {**TOR_PART, "kind": "vpn"}, (READY, None))
    assert other["cells"][2] == SC.fact({**TOR_PART, "kind": "vpn"}), "only the Tor part says tor's state"


class Page(SC.SessionComponents):
    """The Sessions page's part with only what part_menu of a Tor row needs."""

    def __init__(self, sai, inst):
        self.sai, self.inst, self.refresh_button, self.shown = sai, inst, "refresh", []

    def component_at(self, item):
        return self.inst, TOR_PART

    def companion_at(self, item):
        return None

    def open_run_log(self, instance, which):
        self.shown.append(("log", which))


def test_the_tor_rows_right_click_has_tor_status_and_the_tor_log(qapp):
    page = Page(FakeSai(), instance())
    entries = page.part_menu(object())
    labels = [entry[0] for entry in entries if entry and not isinstance(entry, str)]
    assert labels == ["Show on the Board", "Tor status…", "Tor log"]
    status = next(entry for entry in entries if entry and entry[0] == "Tor status…")
    status[3]()
    assert ("local", "web") in T.WINDOWS
    log = next(entry for entry in entries if entry and entry[0] == "Tor log")
    assert log[1] is True
    log[3]()
    assert page.shown == [("log", "tor")]


def test_the_tor_log_is_greyed_with_why_for_a_start_that_is_not_behind_tor(qapp):
    inst = backend.Instance("session", "s:api", "api", session="api", state="running", record={"vpn_type": "wireguard"})
    assert "behind Tor" in run_logs.why_not(inst, "tor")
    stopped = backend.Instance("session", "s:web", "web", session="web", state="stopped",
                               record={"vpn_type": "tor"})
    assert "Only while it runs" in run_logs.why_not(stopped, "tor")
    assert run_logs.why_not(instance(), "tor") is None
    entries = run_logs.menu_entries(instance(), lambda which: None, lambda: None)
    assert [e[0] for e in entries][-1] == "Tor log" and entries[-1][1] is True


def test_the_backends_log_look_asks_sandbox_ai_tor_log(qapp, monkeypatch):
    sai = backend.SandboxAI()
    seen = []
    monkeypatch.setattr(sai, "host_run", lambda host, *args, timeout=60: seen.append((host, args)) or
                        (0, json.dumps({"ok": True, "lines": ["a [warn] b"], "end": 12}), ""))
    status, out, err, look = sai.start_log("coding-101", "web", "tor", since=7, lines=50)
    assert seen == [("coding-101", ("tor", "log", "--json", "--lines", "50", "--since", "7", "--", "web"))]
    assert look["lines"] == ["a [warn] b"] and look["end"] == 12
    monkeypatch.setattr(sai, "host_run", lambda host, *a, timeout=60: (1, json.dumps(
        {"ok": False, "error": "web does not run behind Tor", "code": "not-tor"}), ""))
    status, out, err, look = sai.start_log("local", "web", "tor")
    assert look is None and err == "web does not run behind Tor"
    assert run_logs.failure_text("local", status, out, err) == "web does not run behind Tor"


def test_the_backends_status_calls_are_the_cli_with_json_on_the_start_s_host(qapp, monkeypatch):
    sai = backend.SandboxAI()
    seen = []
    monkeypatch.setattr(sai, "host_run", lambda host, *args, timeout=0: seen.append((host, args)) or
                        (0, json.dumps({"ok": True, "state": "ready"}), ""))
    sai.tor_status("coding-101", "web", True)
    sai.tor_status("local", "web")
    sai.tor_new_identity("coding-101", "web")
    assert seen == [("coding-101", ("tor", "status", "--circuits", "--json", "--", "web")),
                    ("local", ("tor", "status", "--json", "--", "web")),
                    ("coding-101", ("tor", "new-identity", "--json", "--", "web"))]
    with pytest.raises(ValueError):
        sai.tor_status("local", "a b; rm -rf")


# -- the Board's VPN part -----------------------------------------------------------------------------------------

def test_the_boards_vpn_part_row_has_the_indicator_and_the_words(qapp):
    row = T.TorRow(FakeSai(), "local", "web", "web", instance())
    assert row.label.text() == T.summary(READY) and not row.indicator.isHidden()
    row.details.click()
    assert ("local", "web") in T.WINDOWS


# -- through the real ./sandbox-ai ----------------------------------------------------------------------------------

def core_tests():
    return Path(HOME) / "tests"


def load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_for_app_tor", core_tests() / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def real(monkeypatch):
    """A running session "web" behind Tor on a fake host (only Podman faked), tor's control port a fake one; the app's
    real backend calls the real ./sandbox-ai there."""
    if not HOME:
        pytest.skip("set SANDBOX_AI_HOME to a sandbox-ai checkout")
    import sys
    sys.path.insert(0, str(core_tests()))
    try:
        fakes, control = load("live_fakes"), load("fake_tor_control")
    finally:
        sys.path.remove(str(core_tests()))
    short = Path(tempfile.mkdtemp(prefix="tvr-", dir="/tmp"))
    host = fakes.Host(short)
    fake, _record_path, _record, supervisor = control.start_session_behind_tor(host, short)
    for name in ("SANDBOX_AI_NO_AUTO_BUILD", "SANDBOX_AI_MCP_NO_IMAGE_CHECK"):
        monkeypatch.delenv(name, raising=False)
    for name, value in host.env.items():
        if name.startswith(("FAKE_", "XDG_", "SANDBOX_AI_BUILD")) or name in ("HOME", "PATH"):
            monkeypatch.setenv(name, value)
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    yield types.SimpleNamespace(host=host, fake=fake, sai=backend.SandboxAI())
    fake.close()
    supervisor.kill()
    supervisor.wait()
    shutil.rmtree(short, ignore_errors=True)


def test_the_real_backend_reads_tor_itself_circuits_new_identity_and_log(real):
    status = real.sai.tor_status("local", "web", True)
    assert status["state"] == "ready" and status["circuits_built"] == 2 and status["streams"] == 3
    assert [h["nickname"] for h in status["circuits"][0]["hops"]] == ["Guardian", "Middleman", "Exiter"]
    assert status["circuits"][0]["hops"][0]["country"] == "de"
    plain = real.sai.tor_status("local", "web")
    assert "circuits" not in plain
    assert real.sai.tor_new_identity("local", "web")["ok"] is True and real.fake.state["newnyms"] == 1
    status_, out, err, look = real.sai.start_log("local", "web", "tor")
    assert status_ == 0 and "Bootstrapped 100%" in look["lines"][1]
    with pytest.raises(backend.AgentsRefused) as refused:
        real.sai.tor_status("local", "nobody")
    assert refused.value.code in ("refused", "not-running")


def test_the_window_and_the_indicator_show_the_real_cli_answer_and_follow_tor(real, qapp):
    indicator = T.TorIndicator()
    indicator.bind(real.sai, "local", "web", "web")
    assert indicator.property("torState") == "ready" and "circuits 2" in indicator.toolTip()
    window = indicator.open_window()
    assert [r[0][0] for r in tree_rows(window)][:1] == ["#11: general"]
    assert tree_rows(window)[0][1][0][1] == "Guardian" and "DE" in tree_rows(window)[0][1][0][2]
    real.fake.state.update(bootstrap='NOTICE BOOTSTRAP PROGRESS=60 TAG=loading_descriptors SUMMARY="Loading relay descriptors"',
                           established="0", circuits=[], streams=[])
    indicator.refresh()
    assert indicator.property("torState") == "bootstrapping" and "60 %" in indicator.toolTip()
    assert window.head.text().startswith("Tor is starting - bootstrapped 60 %"), "an open window follows its indicator"
    real.fake.close()  # (tor's control port gone: the Tor container of an older sandbox-ai, or tor ended)
    indicator.refresh()
    assert indicator.property("torState") == "down" and "no control socket" in indicator.toolTip()
    window.renew_button.click()  # (disabled: nobody to ask)
    assert not window.renew_button.isEnabled()


def test_a_session_that_does_not_run_behind_tor_is_grey_with_the_cli_s_words(real, qapp):
    record_path = next(Path(os.environ["XDG_RUNTIME_DIR"]).glob("sandbox-ai/runs/*/run.json"))
    record = json.loads(record_path.read_text())
    record.update(vpn_type="wireguard", vpn_profile="corp")
    record_path.write_text(json.dumps(record))
    indicator = T.TorIndicator()
    indicator.bind(real.sai, "local", "web", "web")
    assert indicator.property("torState") == "unknown" and "does not run behind Tor" in indicator.toolTip()


def test_the_real_backend_passes_what_runs_for_the_start_on_so_the_tor_part_row_shows(real):
    """The Tor part's row and the Board's Tor row read `session parts` "components": the backend gave them on."""
    data = real.sai.session_parts("local", "web")
    tor = [item for item in data["components"] if item["kind"] == "tor"]
    assert len(tor) == 1 and tor[0]["name"] == "anon" and tor[0]["detail"]["type"] == "tor"
    assert tor[0]["container"] == "agent-session-web-vpn" and tor[0]["expected"] is True
    assert SC.row_fields("local", tor[0], (READY, None))["cells"][2].startswith("every connection leaves through Tor - ")
