"""A service of a running start in the app (service_tools.py, sandbox-ai 0.2.88): its part row's right click (Logs…,
Restart service, Captures…), its state and capabilities in the row's fact, the logs window with Follow, the captures
window (listed, saved here - a host's fetched piece by piece -, opened in Wireshark), the Board's cap/files/filter/
cmd/entrypoint fields and the live service part, the start question naming what a capability allows, and a host too
old for the new keys found out before the start (its update offered). Offscreen, against a stand-in for sandbox-ai
that records what it was asked (backend.host_run)."""
import base64
import json
from types import SimpleNamespace

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, board as B, service_live_view as SL, service_tools as ST, session_components as SC  # noqa: E402,E501
from sandbox_ai_app import short_notices, widgets  # noqa: E402

from test_live_mcp_ui import at_once, page_on, ran, sai, ui  # noqa: E402,F401 - shared fixtures

FOLDER = "pcap-20261226-101500"
FILES = {"ok": True, "start": "api", "files": [
    {"service": "pcap", "folder": FOLDER, "name": f"{FOLDER}/capture-20261226-101500.pcap1", "size": 2048,
     "modified": "2026-12-26T10:20:00", "path": f"/state/logs/p/service-files/api/{FOLDER}/capture-20261226-101500.pcap1"},
    {"service": "pcap", "folder": FOLDER, "name": f"{FOLDER}/capture-20261226-101500.pcap0", "size": 10,
     "modified": "2026-12-26T10:15:00", "path": f"/state/logs/p/service-files/api/{FOLDER}/capture-20261226-101500.pcap0"},
    {"service": "other", "folder": "other-20261226-101500", "name": "other-20261226-101500/x.txt", "size": 1,
     "modified": "2026-12-26T10:15:00", "path": "/x"}]}


@pytest.fixture(autouse=True)
def at_once_here(monkeypatch):
    monkeypatch.setattr(ST, "background", at_once)
    monkeypatch.setattr(widgets, "show_modeless", lambda window: window)
    ST.WINDOWS.clear()


def session(host="local", state="running"):
    return backend.Instance("session", "session:api", "api", run="claude-1", session="api", state=state,
                            agent="claude", host=host, record={"services": [{"name": "pcap"}]})


def answer(data, status=0):
    return lambda host, args: (status, json.dumps(data), "")


def test_the_fact_of_a_service_names_its_capabilities_and_its_state():
    detail = {"image": "pcap", "caps": ["NET_RAW"], "service_state": "exited", "exit": 1, "files": "/pcap"}
    assert SC.fact({"kind": "service", "detail": detail}) == "image pcap, capabilities NET_RAW, ended (exit 1)"
    assert SC.fact({"kind": "service", "detail": {"image": "db", "ports": [5432], "service_state": "ready"}}) == \
        "image db, ports 5432"
    assert SC.fact({"kind": "service", "detail": {"image": "db", "service_state": "restarting"}}) == \
        "image db, restarting"


def test_a_service_row_offers_logs_restart_and_its_captures(ui, sai, monkeypatch):
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    part = {"kind": "service", "name": "pcap", "how": "option", "detail": {"files": "/pcap", "caps": ["NET_RAW"]}}
    monkeypatch.setattr(page, "component_at", lambda item: (instance, part))
    monkeypatch.setattr(page, "companion_at", lambda item: None)
    entries = [entry for entry in page.part_menu(object()) if isinstance(entry, tuple)]
    texts = [entry[0] for entry in entries]
    assert texts[:5] == ["Show on the Board", "Logs…", "Restart service", "Captures…", "Remove now"]
    assert all(entry[1] for entry in entries[1:4])
    plain = {"kind": "service", "name": "db", "how": "option", "detail": {}}
    monkeypatch.setattr(page, "component_at", lambda item: (instance, plain))
    captures = next(entry for entry in page.part_menu(object()) if isinstance(entry, tuple) and entry[0] == "Captures…")
    assert captures[1] is False and "files=" in captures[2]
    stopped = ST.entries(page, sai, session(state="stopped"), "db")
    assert stopped[1][1] is False and stopped[0][1] is True, "its logs are kept once it ended; a restart needs a run"
    sai.answers[("service", "restart")] = answer({"ok": True, "message": "api: pcap restarted (ready)."})
    widgets.SHOWN.clear()
    short_notices.SHOWN.clear()
    entries[2][3]()
    assert ran(sai, "local", "service", "restart") == ("local", "service", "restart", "--json", "--", "api", "pcap")
    # (it only says that it is done: a short notice, no box with OK - weekly review R2-C)
    assert any("pcap restarted" in text for _title, text in short_notices.SHOWN) and not widgets.SHOWN


def test_the_logs_window_follows_and_names_an_ended_service(qapp, sai):
    sai.answers[("logs",)] = answer({"ok": True, "start": "api", "service": "db", "state": "exited", "exit": 3,
                                     "source": "podman", "lines": ["ready", "boom \x1b[31m"]})
    window = ST.ServiceLogs(None, sai, "ct1", "api", "db", title="api")
    assert ran(sai, "ct1", "logs") == ("ct1", "logs", "--service", "db", "--lines", "500", "--json", "--", "api")
    assert window.text.toPlainText().splitlines()[0] == "ready" and "\x1b" not in window.text.toPlainText()
    assert window.status.text().startswith("It ended (exit 3).") and "on ct1" in window.windowTitle()
    assert window.follow.isChecked() and window.timer.isActive() and window.timer.interval() == ST.FOLLOW_MS[False]
    window.follow.setChecked(False)
    assert not window.timer.isActive()
    sai.answers[("logs",)] = lambda host, args: (2, "", "sandbox-ai logs: error: unrecognized arguments: --service")
    window.load()
    assert "Could not read the logs of db" in window.status.text()
    window.close()


def test_the_captures_window_lists_saves_and_fetches_a_hosts_file(qapp, sai, tmp_path, monkeypatch):
    sai.answers[("service", "files")] = answer(FILES)
    content = b"\xd4\xc3\xb2\xa1" + bytes(range(256)) * 20
    pieces = []

    def get(host, args):
        offset = int(args[args.index("--offset") + 1])
        pieces.append(offset)
        data = content[offset:offset + 1000]
        return 0, json.dumps({"ok": True, "name": args[-1], "size": len(content), "offset": offset,
                              "data": base64.b64encode(data).decode(), "more": offset + len(data) < len(content)}), ""
    sai.answers[("service", "get")] = get
    window = ST.ServiceFiles(None, sai, "ct1", "api", "pcap", title="api", folder_request=lambda *a: opened.append(a))
    opened = []
    assert ran(sai, "ct1", "service", "files") == ("ct1", "service", "files", "--json", "--", "api")
    assert window.table.rowCount() == 2, "only the service's own files"
    assert window.selected()["name"].endswith(".pcap1"), "the newest first, selected"
    target = tmp_path / "copy.pcap"
    monkeypatch.setattr("sandbox_ai_app.state.choose_save", lambda *a, **k: str(target))
    window.save_as()
    assert target.read_bytes() == content and pieces == list(range(0, len(content), 1000))
    assert ran(sai, "ct1", "service", "get")[-3:] == ("--", "api", f"{FOLDER}/capture-20261226-101500.pcap1")
    window.open_folder()
    assert opened == [(f"/state/logs/p/service-files/api/{FOLDER}", "ct1", True)]
    launched = []
    monkeypatch.setattr(ST, "wireshark", lambda: ["wireshark"])
    monkeypatch.setattr(ST.subprocess, "Popen", lambda argv, **kw: launched.append(argv))
    window.open_wireshark()
    assert launched and launched[0][0] == "wireshark" and launched[0][1].endswith("capture-20261226-101500.pcap1")
    with open(launched[0][1], "rb") as stream:
        assert stream.read() == content, "a host's file is fetched here first"
    with pytest.raises(ValueError):
        ST.fetch(sai, "ct1", "api", "../../etc/passwd", str(tmp_path / "x"))
    window.close()


def test_wireshark_is_offered_only_when_it_is_installed(qapp, sai, monkeypatch):
    sai.answers[("service", "files")] = answer(FILES)
    monkeypatch.setattr(ST, "wireshark", lambda: None)
    monkeypatch.setattr(ST, "wireshark_install", lambda sai, platform=None: [])  # (no package manager known)
    window = ST.ServiceFiles(None, sai, "local", "api", "pcap")
    assert not window.wireshark_button.isEnabled() and window.save_button.isEnabled()
    launched = []
    monkeypatch.setattr(ST.subprocess, "Popen", lambda argv, **kw: launched.append(argv))
    monkeypatch.setattr(ST, "wireshark", lambda: ["open", "-a", "Wireshark"])
    window.update_buttons()
    window.open_wireshark()
    assert launched == [["open", "-a", "Wireshark", FILES["files"][0]["path"]]], "this machine's file, not a copy"
    window.close()


def test_the_start_question_names_what_a_capability_allows(ui, sai, monkeypatch):
    monkeypatch.setattr(SL, "ask_first", ui.ask_first)
    monkeypatch.setattr(SL, "background", at_once)
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    monkeypatch.setattr(sai, "module", lambda name: SimpleNamespace(
        cap_meaning=lambda cap: {"NET_RAW": "reads every packet of the sandbox's network"}.get(cap, "")))
    sai.answers[("service", "add")] = answer({"ok": True, "message": "api has the service pcap now."})
    page.add_service(spec="pcap:cap=NET_RAW,files=/pcap")
    assert ui.asked and "NET_RAW: reads every packet of the sandbox's network" in ui.asked[-1][1]
    assert "the agent gets none" in ui.asked[-1][1]


def test_a_host_too_old_for_the_new_keys_offers_its_update(ui, sai, monkeypatch):
    monkeypatch.setattr(SL, "ask_first", ui.ask_first)
    monkeypatch.setattr(SL, "background", at_once)
    page = page_on(ui, sai, monkeypatch, session(host="ct1"))
    sai.answers[("service", "add")] = answer({"ok": False, "code": "refused", "error": (
        "--service pcap: expected KEY=VALUE with KEY one of image port ready ready-timeout env secret data keep user "
        "read-only memory cpus pids device")}, 1)
    widgets.SHOWN.clear()
    page.add_service(spec="pcap:cap=NET_RAW,files=/pcap")
    assert any("too old" in text and "cap=" in text for _title, text, _ in widgets.SHOWN), widgets.SHOWN
    old = backend.help_options("  --service NAME[:KEY=VALUE,...]\n                        Keys: image port\n")
    new = backend.help_options("  --service NAME[:KEY=VALUE,...]\n                        Keys: image cap=CAP[+CAP...]\n")
    options = [SimpleNamespace(long="--service", kind="text", default=None)]
    assert backend.unknown_options(options, ["--service", "pcap:cap=NET_RAW,env=PASSWORD=x"], old) == \
        ["--service pcap (cap=)"], "never a variable's value"
    assert backend.unknown_options(options, ["--service", "pcap"], old) == ["--service pcap"]
    assert backend.unknown_options(options, ["--service", "db:image=postgres,port=5432"], old) == []
    assert backend.unknown_options(options, ["--service", "pcap:cap=NET_RAW,cmd=a b"], new) == []


def test_the_board_keeps_the_new_keys_as_sandbox_ai_reads_them(sai):
    props = {**B.default_service("cap1"), "image": "pcap", "caps": ["NET_RAW", "NET_ADMIN"], "files": "/pcap",
             "filter": "tcp port 443", "cmd": ["redis-server", "--port", "7000"], "entrypoint": ["/bin/sh", "-c x"]}
    spec = B.service_spec(props)
    assert spec == ("cap1:image=pcap,cap=NET_RAW+NET_ADMIN,files=/pcap,filter=tcp port 443,"
                    "entrypoint=/bin/sh '-c x',cmd=redis-server --port 7000")
    module = B.services_module(sai)
    if module is None:
        pytest.skip("set SANDBOX_AI_HOME to a sandbox-ai checkout")
    assert module.spec_text(module.parse_spec(spec)) == spec, "the same text as sandbox-ai's own"
    assert B.service_spec(B.service_props(sai, spec)) == spec


def test_wireshark_not_installed_is_installed_from_its_button_and_the_file_opens(qapp, sai, monkeypatch):
    """Dead-end round R10: "Wireshark is not installed on this computer." greyed the button - nothing to do there.
    Now a click offers its installation (the distribution's package with sudo, Homebrew's cask on a Mac) in a
    terminal tab of the app, and the file opens in it once that ended well."""
    from sandbox_ai_app import root_fix
    sai.answers[("service", "files")] = answer(FILES)
    installed = []
    monkeypatch.setattr(ST, "wireshark", lambda: ["wireshark"] if installed else None)
    ran, launched = [], []

    def run(parent, sai_, host, commands, title, ended=None, ask=True, what=""):
        ran.append((host, commands, title))
        installed.append(True)
        ended(0)
        return True
    monkeypatch.setattr(root_fix, "run", run)
    monkeypatch.setattr(ST.subprocess, "Popen", lambda argv, **kw: launched.append(argv))
    window = ST.ServiceFiles(None, sai, "local", "api", "pcap")
    assert window.wireshark_button.isEnabled(), "a click offers the installation"
    widgets.fix_of(window.wireshark_button)()  # (what a click runs: widgets.ClickFix)
    assert ran and ran[0][0] == "local" and ran[0][1] == ST.wireshark_install(sai)
    assert launched == [["wireshark", FILES["files"][0]["path"]]]
    window.close()


def test_the_commands_that_install_wireshark():
    hostinit = SimpleNamespace(package_manager=lambda: ("apt", ["sudo", "apt", "install", "-y"]))
    sai = SimpleNamespace(module=lambda name: hostinit)
    assert ST.wireshark_install(sai, platform="linux") == [["sudo", "apt", "install", "-y", "wireshark"]]
    hostinit.package_manager = lambda: ("pacman", ["sudo", "pacman", "-S", "--needed"])
    assert ST.wireshark_install(sai, platform="linux") == [["sudo", "pacman", "-S", "--needed", "wireshark-qt"]]
    assert ST.wireshark_install(sai, platform="darwin", which=lambda name: "/opt/homebrew/bin/brew") == [
        ["brew", "install", "--cask", "wireshark"]]
    hostinit.package_manager = lambda: (None, [])
    assert ST.wireshark_install(sai, platform="linux") == []
