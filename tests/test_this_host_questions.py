"""Approvals review 2026-12-21 r4 M4: a connection to the host computer itself (macOS: podman machine's
192.168.127.254 reaches the Mac's loopback - sandbox-ai web, LM Studio ...; and this computer's own addresses) read
as any other address. The web interface's ports are refused without a question, as net allow --allow-host-port
refuses them; any other port is asked with the warning first and allowed at most for the run."""
import json
import threading
import time

import test_approve_names as tn
from test_approve_names import broker, connect

ap = tn.ap
MAC = "192.168.127.254"


def asked(tmp_path, b, details):
    found = {}
    thread = threading.Thread(target=lambda: found.update(answer=b.ask("connect", details)), daemon=True)
    thread.start()
    for _ in range(300):
        files = list((tmp_path / "approvals").glob("*.json"))
        if files or not thread.is_alive():
            break
        time.sleep(0.01)
    return found, thread, files


def test_the_web_interface_of_this_computer_is_refused_without_a_question(tmp_path):
    b = broker(tmp_path)
    b.this_host(addresses=[MAC, "192.0.2.44"], refused_ports=[8443])
    found, thread, files = asked(tmp_path, b, connect("api.github.com", address=MAC, port=8443))
    thread.join(5)
    assert files == [] and found["answer"]["decision"] == "deny"
    assert "this computer" in found["answer"]["reason"] and "web interface" in found["answer"]["reason"]


def test_another_port_of_this_computer_is_asked_with_the_warning_first_and_never_always(tmp_path):
    b = broker(tmp_path)
    b.this_host(addresses=[MAC], refused_ports=[8443])
    found, thread, files = asked(tmp_path, b, connect("api.github.com", address=MAC, port=1234))
    question = json.loads(files[0].read_text())
    assert question["this_host"] is True
    assert ap.describe(question).startswith("connect to THIS COMPUTER")
    record = {"mode": {}}
    caps = {(c["decision"], c["scope"]): c for c in ap.choices(question, record, "always")}
    assert not caps["allow", "always"]["enabled"] and caps["allow", "run"]["enabled"]
    assert ap.widest_answer(question, record) == "run"
    # Never kept for the project, a block neither: one rule with the app and the web, whose widest is "run" here.
    assert not caps["deny", "always"]["enabled"] and ap.block_refused(question, record, "always")[0] == "this-host"
    assert "block" not in ap.entry_actions(question, record)
    (tmp_path / "approvals" / f"{question['id']}.answer").write_text(json.dumps({"decision": "deny", "scope": "once"}))
    thread.join(5)


def test_an_address_of_elsewhere_is_not_marked(tmp_path):
    b = broker(tmp_path)
    b.this_host(addresses=[MAC], refused_ports=[8443])
    found, thread, files = asked(tmp_path, b, connect("api.github.com", port=8443))
    assert "this_host" not in json.loads(files[0].read_text())
    (tmp_path / "approvals" / f"{json.loads(files[0].read_text())['id']}.answer").write_text(
        json.dumps({"decision": "deny", "scope": "once"}))
    thread.join(5)


def test_the_start_hands_the_supervisor_this_computer_and_the_web_interfaces_port():
    launcher = tn.s
    web = tn.load("webui_this_host_test", "webui.py")
    assert launcher.WEB_DEFAULT_PORT == int(web.DEFAULT_LISTEN.rsplit(":", 1)[1])
    source = (tn.ROOT / "sandbox" / "launcher_09_manifests_presets_errors.py").read_text()
    assert '"this_host": {"addresses": [*([machine_host()] if on_machine(a) else []), *host_addresses()]' in source
    runtime = (tn.ROOT / "sandbox" / "runtime_03_nested_logging.py").read_text()
    assert "broker.this_host(" in runtime


WEB_DRIVER = r"""
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local";', context);
  const open = [{ host: "local", id: "1-1", run: "r", sandbox: "r", kind: "connect", this_host: true, state: "open",
    question: "connect to THIS COMPUTER (its own services) at 192.168.127.254:1234", seconds_left: 30, max_scope: "run" }];
  answer = (method) => method === "GET" ? { questions: open, errors: {} } : {};
  await vm.runInContext("pages.approvals(__main)", context);
  const warn = main.all().filter(n => (n.className || "").includes("status-bad")).map(n => n.textContent);
  console.log(JSON.stringify({ warn }));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


def test_the_web_page_warns_of_a_question_for_this_computer(tmp_path):
    import shutil
    import pytest
    from test_web import FAKE_DOM, run_driver
    if not shutil.which("node"):
        pytest.skip("needs node")
    result = run_driver(tmp_path, FAKE_DOM + WEB_DRIVER, "this-host")
    assert any(text.startswith("This computer itself") for text in result["warn"]), result
