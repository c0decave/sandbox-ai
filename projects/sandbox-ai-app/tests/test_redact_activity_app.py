"""The setting redact_activity in the app (Settings > Privacy), its way to a start on another host (host_launch_argv), and
the Show the request box of the Connections and LLM traffic pages (as recorded, as the agent sent it, as forwarded
upstream), remembered in the app's state. Offscreen."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
AGENT = {"model": "m", "stream": True, "messages": [{"role": "user", "content": "hi"}]}


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    return tmp_path


def defaults(sai):
    path = sai.sandbox_defaults_file()
    return json.loads(path.read_text()) if path.exists() else {}


def test_the_switch_in_settings_saves_true_and_unsets_it(qapp, env):
    from sandbox_ai_app.settings import SettingsDialog
    sai = backend.SandboxAI()
    dialog = SettingsDialog(sai)
    box = dialog.fields["redact_activity"]
    assert not box.isChecked() and "redact_activity" not in defaults(sai)  # off: the default
    box.setChecked(True)
    assert defaults(sai)["redact_activity"] is True
    dialog.deleteLater()
    again = SettingsDialog(sai)
    assert again.fields["redact_activity"].isChecked()
    again.fields["redact_activity"].setChecked(False)
    assert "redact_activity" not in defaults(sai)  # (unset: sandbox-ai's own default, off)
    again.deleteLater()


def test_the_setting_is_checked_before_it_is_kept(env):
    sai = backend.SandboxAI()
    sai.save_sandbox_default("redact_activity", True)
    assert sai.redact_activity_here() is True
    with pytest.raises(ValueError, match="true, or unset"):
        sai.save_sandbox_default("redact_activity", False)
    with pytest.raises(ValueError):
        sai.save_sandbox_default("redact_activity", "yes")
    sai.save_sandbox_default("redact_activity", None)
    assert sai.redact_activity_here() is False


@pytest.fixture
def hosts(env, monkeypatch):
    """A SandboxAI whose host ct1 runs sandbox-ai 0.2.76 and host old 0.2.60; what a start there would run is its argv."""
    sai = backend.SandboxAI()
    monkeypatch.setattr(sai, "host_terminal", lambda name, *args, env=None: ["ssh", "-tt", name, *args])
    monkeypatch.setattr(sai, "host_statuses", lambda refresh=False, cached=True: {"ct1": {"version": "0.2.76"},
                                                                                  "old": {"version": "0.2.60"}})
    return sai


def test_a_start_on_another_host_gets_this_machines_setting(hosts):
    sai = hosts
    argv = lambda name="ct1", extra=(): sai.host_launch_argv(name, "claude", ["--workspace", "/srv/x", *extra])  # noqa: E731
    assert "--redact-activity" not in argv()  # off here: the host's own defaults decide
    sai.save_sandbox_default("redact_activity", True)
    assert argv()[-1] == "--redact-activity" and argv()[:3] == ["ssh", "-tt", "ct1"]
    assert "--redact-activity" not in argv("old")  # an older sandbox-ai there would refuse the option
    assert argv(extra=("--no-redact-activity",)).count("--redact-activity") == 0  # what the start says wins
    assert "--redact-activity" not in sai.host_launch_argv("local", "claude", ["--workspace", str(sai.directory)])


def test_the_options_the_host_lists_decide_before_its_version(hosts):
    sai = hosts
    sai.save_sandbox_default("redact_activity", True)
    cache = sai.__dict__.setdefault("_launch_options", {})
    cache[("ct1", "claude", "0.2.76")] = (1.0, {"--workspace"})  # read from its --help: no such option
    assert "--redact-activity" not in sai.host_launch_argv("ct1", "claude", ["--mode", "high"])
    cache[("ct1", "claude", "0.2.76")] = (1.0, {"--workspace", "--redact-activity"})
    assert sai.host_launch_argv("ct1", "claude", ["--mode", "high"])[-1] == "--redact-activity"


def record():
    forwarded = {**AGENT, "stream_options": {"include_usage": True}}
    text = json.dumps(forwarded)
    return {"time": "2026-12-10T10:00:00Z", "connection": 3, "event": "http", "method": "POST",
            "url": "https://api.example/v1/chat/completions", "rule": "(llm)", "spend_include_usage": True,
            "request": {"headers": [["Authorization", "[redacted]"]],
                        "body": {"size": len(text), "truncated": False, "text": text},
                        "changes": [{"field": "stream_options", "to": {"include_usage": True}, "why": "budget"}]},
            "status": 200}


def test_the_connections_page_shows_the_request_as_chosen_and_remembers_it(qapp, env, tmp_path):
    from sandbox_ai_app import state
    from sandbox_ai_app.ui import ConnectionsPage
    sai = backend.SandboxAI()
    page = ConnectionsPage(sai)
    box = page.view_box
    assert [box.itemData(i) for i in range(box.count())] == ["recorded", "sent", "upstream"]
    assert box.currentData() == "recorded" and page.viewed(record(), "recorded") == record()
    sent = page.viewed(record(), "sent")
    assert "stream_options" not in json.dumps(sent) and "rule" not in sent and sent["request"]["body"]["text"]
    assert "proxy_changes" in page.viewed(record(), "upstream")
    # the chosen record is laid out as the box says (the parsed record: Parsed on; the wire is the default)
    page.parsed.setChecked(True)
    page.records, page.base = [record()], 0
    page.show_records()
    page.table.selectRow(0)
    qapp.processEvents()
    assert '"rule"' in page.detail.toPlainText()
    box.setCurrentIndex(box.findData("sent"))
    page.details()
    assert '"stream_options"' not in page.detail.toPlainText() and '"view": "sent"' in page.detail.toPlainText()
    # remembered in the app's state: a page made later is set as it was left
    kept = state.State(tmp_path / "state.json", delay=10 ** 6)
    kept.choice("connections-view", box)
    box.setCurrentIndex(box.findData("upstream"))
    kept.flush()
    again = ConnectionsPage(sai)
    later = state.State(tmp_path / "state.json")
    later.choice("connections-view", again.view_box)
    assert again.view_box.currentData() == "upstream"
    page.deleteLater()
    again.deleteLater()


def test_the_traffic_page_asks_for_the_view_chosen(qapp, env, monkeypatch):
    from sandbox_ai_app.traffic_page import TrafficPage
    sai = backend.SandboxAI()
    page = TrafficPage(sai)
    asked = []
    monkeypatch.setattr(widgets, "background", lambda function, *args, **kw: asked.append(args))
    monkeypatch.setattr(page, "current", lambda: {"n": 4, "run": "run-1", "model": "m", "time": "2026-12-10T10:00:00Z"})
    monkeypatch.setattr(page, "source_args", lambda run=None: ["llm", "traffic", "--log-dir", "/x", "run-1"])
    for data, flag in (("recorded", None), ("sent", "--as-sent"), ("upstream", "--upstream")):
        page.view_box.setCurrentIndex(page.view_box.findData(data))
        page.load_detail()
        argv = asked[-1][0]
        assert argv[-3:-1] == ["--request", "4"][-2:] or "--request" in argv
        assert (argv[-1] == flag) if flag else (argv[-1] == "--json")
    page.deleteLater()


def test_a_host_older_than_0_2_76_says_so_when_the_view_chosen_is_shown_as_recorded(qapp, env, monkeypatch):
    """Final review B: an older host knows no --as-sent / --upstream; the page asked again without and showed the record as
    recorded under "as the agent sent it" - a view that looks like the other, with nothing said."""
    from sandbox_ai_app.traffic_page import TrafficPage
    sai = backend.SandboxAI()
    page = TrafficPage(sai)
    answers = []

    def host_run(host, *argv, timeout=120, **more):
        answers.append((host, argv))
        if argv[-1] in ("--as-sent", "--upstream"):
            return 2, "", "sandbox-ai llm traffic: error: unrecognized arguments: " + argv[-1]
        return 0, json.dumps({"record": {"n": 4}, "view": {"messages": []}}) + "\n", ""
    monkeypatch.setattr(sai, "host_run", host_run)
    document, _raw = page.fetch(["llm", "traffic", "run-1", "--request", "4", "--json", "--as-sent"], "ct1")
    assert [h for h, _ in answers] == ["ct1", "ct1"] and answers[-1][1][-1] == "--json"
    assert "ct1" in str(document.get("older_host")) and "older than 0.2.76" in str(document.get("older_host"))
    page.detail_token = 7
    page.fetched(7, (document, "{}"), None)
    # (0.2.87: the words name no update to copy - the heading that says it has "Update sandbox-ai on ct1" beside it)
    assert "older than 0.2.76" in page.heading.text() and backend.too_old_said(page.heading.text()) == ("ct1", False)
    offer = page.heading.__dict__.get("update_offer")
    assert offer is not None and offer.target == "ct1" and not offer.isHidden() and "ct1" in offer.text()
    page.deleteLater()
