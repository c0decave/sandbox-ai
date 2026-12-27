"""The flows of the UDP relay on the Connections page (sandbox-ai 0.2.84, --allow-udp: "wenn artex z.b. snmp sprechen
will"): a flow is a row (udp, what it spoke, the pair); its datagrams both ways are the request pane - who sent how many
bytes when, a hex dump of each -, Parsed reads them (an SNMP community and its OIDs, a DNS question) beside the
record; Copy as… offers the Python script that sends the client's datagrams again (no curl, no Ruby). Offscreen."""
import base64
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtGui import QGuiApplication  # noqa: E402
from sandbox_ai_app import backend, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

SNMP_GET = bytes.fromhex("302902010104067075626c6963a01c02040b1d6e8b020100020100300e300c06082b060102010101000500")


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    return tmp_path


def flow():
    return {"time": "2026-12-19T10:00:00Z", "connection": 9, "event": "udp", "transport": "udp",
            "source": "10.0.2.100:40000", "destination": "192.0.2.10:161", "protocol": "snmp", "part": 1,
            "datagrams_out": 1, "datagrams_in": 0, "bytes_out": len(SNMP_GET), "bytes_in": 0, "ms": 1,
            "chunks": [{"dir": "out", "ms": 0, "size": len(SNMP_GET), "base64": base64.b64encode(SNMP_GET).decode()}],
            "errors": [{"ms": 3, "error": "port unreachable"}]}


def page_with(qapp, records):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    page.listing += 1  # (the listing of this machine's log folders still on its way is dropped: these records stay)
    page.records, page.base = list(records), 0
    page.show_records()
    qapp.processEvents()
    return page


def test_a_udp_flow_is_its_datagrams_parsed_on_request_and_copied_as_a_python_script(qapp, env):
    page = page_with(qapp, [flow()])
    row = [page.table.item(0, column).text() for column in range(page.table.columnCount())
           if page.table.item(0, column) is not None]
    assert "udp" in row and "snmp" in row and "192.0.2.10:161" in row
    page.table.selectRow(0)
    qapp.processEvents()
    shown = page.detail.toPlainText()
    assert "client -> target" in shown and "70 75 62 6c 69 63" in shown  # (the wire: hex and ASCII)
    assert "port unreachable" in page.request_facts.text() and not page.request_facts.isHidden()  # (what happened)
    entries = dict((text, enabled) for text, enabled in widgets.menu_entries(widgets.menu_of(page.table)))
    assert entries.get("Copy as Python script") is True and entries.get("Copy as hex dump") is True
    assert entries.get("Copy as curl command") is False and entries.get("Copy as Ruby script") is False
    QGuiApplication.clipboard().setText("")
    [action for action in page.copy_as.menu().actions() if action.text() == "Copy as Python script"][0].trigger()
    copied = QGuiApplication.clipboard().text()
    assert SNMP_GET.hex() in copied and "TARGET = ('192.0.2.10', 161)" in copied
    page.parsed.setChecked(True)
    qapp.processEvents()
    shown = page.detail.toPlainText()
    assert "community 'public' get" in shown and "1.3.6.1.2.1.1.1.0" in shown
    assert '"datagrams"' in shown and '"base64"' not in shown


# -- the network dialog and the Allowances list: UDP targets (--allow-udp) ------------------------------------------


def test_the_network_dialog_takes_udp_targets_where_sandbox_ai_does(env, qapp):
    from sandbox_ai_app.ui import NetworkDialog
    new = NetworkDialog(None, {}, "Allow", {"--allow-host", "--allow-udp"})
    new.udp.setText("192.0.2.10:161, [2001:db8::1]:53")
    assert new.arguments() == ["--allow-udp", "192.0.2.10:161", "--allow-udp", "[2001:db8::1]:53"]
    old = NetworkDialog(None, {}, "Allow", {"--allow-host"})  # a sandbox-ai without it: not offered, not passed
    old.udp.setText("192.0.2.10:161")
    assert old.arguments() == []
    labels_ = [old.layout().itemAt(i, old.layout().ItemRole.LabelRole) for i in range(old.layout().rowCount())]
    assert "IP:PORT (UDP)" not in [item.widget().text() for item in labels_ if item is not None and item.widget()]
    for dialog in (new, old):
        dialog.deleteLater()


def test_what_the_run_has_lists_its_udp_targets(env):
    import json
    from sandbox_ai_app import approvals_sections
    from sandbox_ai_app.ui_dialogs import given_network
    shown = {"https": [], "tcp": [], "udp": [{"address": "192.0.2.10", "port": 161},
                                            {"address": "2001:db8::1", "port": 53}]}
    assert given_network(json.dumps(shown))["udp"] == ["192.0.2.10:161", "[2001:db8::1]:53"]
    assert given_network(json.dumps({"https": []}))["udp"] == []  # an older sandbox-ai: none
    rows = [row for row in approvals_sections.allowed_rows(shown) if row["revoke"][0] == "--allow-udp"]
    assert [row["revoke"] for row in rows] == [["--allow-udp", "192.0.2.10:161"], ["--allow-udp", "[2001:db8::1]:53"]]
    assert {row["kind"] for row in rows} == {"UDP port (relayed, recorded)"}
