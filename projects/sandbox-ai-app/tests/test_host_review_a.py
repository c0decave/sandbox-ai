"""Review A of the desktop app: what concerns one host is read from that host, and an answer read for one host never
reaches the page of another. Each test names the host the answer was read for and the host the page shows."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend  # noqa: E402
from test_remote_paths import sai  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def board_page(sai):
    from sandbox_ai_app.board_view import BoardPage
    return BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})


def inventory(*names):
    return {"version": 1, "kits": [{"name": name, "kind": "user", "agents": {"claude": {}}} for name in names]}


def test_the_kits_of_another_host_are_not_the_boards_kits(qapp, sai, monkeypatch):
    """The Kits page shows the kits of the host chosen there; the Board offered them for its own start (the Kits
    page's list went to the Board whichever host it was read on)."""
    page = board_page(sai)
    try:
        monkeypatch.setattr(page, "host", lambda: "local")
        page.set_kit_inventory(inventory("theirs"), "lab")  # (read on lab, for the Kits page there)
        assert page.kit_inventory is None, "lab's kits are not this machine's"
        page.set_kit_inventory(inventory("mine"), "local")
        assert [k["name"] for k in page.kit_inventory["kits"]] == ["mine"]
        monkeypatch.setattr(page, "host", lambda: "lab")
        page.host_changed()
        assert page.kit_inventory is None, "the host chosen is another: its own kits are read"
        page.set_kit_inventory(inventory("mine"), "local")  # (a read of the machine before, late)
        assert page.kit_inventory is None
        page.set_kit_inventory(inventory("theirs"), "lab")
        assert [k["name"] for k in page.kit_inventory["kits"]] == ["theirs"]
    finally:
        page.deleteLater()


def test_the_boards_kits_are_read_on_its_host(qapp, sai, monkeypatch):
    from sandbox_ai_app import board_view as BV
    page = board_page(sai)
    try:
        monkeypatch.setattr(page, "host", lambda: "lab")
        monkeypatch.setattr(sai, "has_kits_command", lambda: True)
        asked = []
        monkeypatch.setattr(sai, "host_kits_inventory", lambda host: asked.append(host) or inventory("theirs"))
        monkeypatch.setattr(sai, "kits_inventory", lambda: asked.append("this machine") or inventory("mine"))
        reads = []
        monkeypatch.setattr(BV, "background", lambda function, *a, **k: reads.append((function, k["done"])))
        page.load_kit_inventory()
        (function, done), = reads
        done(function(), None)
        assert asked == ["lab"] and [k["name"] for k in page.kit_inventory["kits"]] == ["theirs"]
    finally:
        page.deleteLater()


def test_the_model_servers_problem_of_a_host_left_is_not_the_hosts_chosen_now(qapp, sai, monkeypatch):
    """The read of lab's model servers failed after the Board went to another host: its error stood under the model
    choice of the host chosen now until that one's own read had answered."""
    from sandbox_ai_app import board_view as BV
    page = board_page(sai)
    try:
        host = {"now": "lab"}
        monkeypatch.setattr(page, "host", lambda: host["now"])
        reads = []
        monkeypatch.setattr(BV, "background", lambda function, *a, **k: reads.append(k["done"]))
        page.load_llm_servers()
        host["now"] = "other"
        page.host_changed()
        reads[0]([], OSError("lab: no route to host"))  # (the read for lab ends meanwhile)
        assert not page.llm_problem and page.llm_servers is None
        assert len(reads) == 2, "the host chosen now is read"
    finally:
        page.deleteLater()


def test_a_vpn_file_typed_with_a_tilde_is_never_this_machines_home_on_another_host(monkeypatch):
    """~ is expanded where the file is: on this machine for its own profile; for a host's, its home is not this
    machine's (the path sent was this user's home folder, which that host does not have)."""
    from sandbox_ai_app.vpn_page import add_args
    monkeypatch.setenv("HOME", "/home/someone")
    assert "--wireguard=/home/someone/w.conf" in add_args("w", "wireguard", {"file": "~/w.conf"})
    with pytest.raises(ValueError):
        add_args("w", "wireguard", {"file": "~/w.conf"}, host="lab")
    with pytest.raises(ValueError):
        add_args("t", "tor", {"bridges": "~/bridges.txt"}, host="lab")
    assert "--wireguard=/etc/w.conf" in add_args("w", "wireguard", {"file": "/etc/w.conf"}, host="lab")


def test_a_stop_asked_for_one_host_is_not_made_on_the_host_chosen_meanwhile(qapp, sai, monkeypatch):
    """The monitor reads what the run got during its run first (in the background) and asks then: the host chooser may
    show another host by then - the question and the stop are of the host the run was chosen on."""
    from sandbox_ai_app import monitor_page
    from test_remote_mcp_folder import at_once
    page = monitor_page.MonitorPage(sai)
    try:
        now = {"host": "lab"}
        monkeypatch.setattr(page, "host", lambda: now["host"])
        waiting, asked, ran = [], [], []
        monkeypatch.setattr(monitor_page.stop_keep, "with_lists",
                            lambda owner, sai_, targets, then, **k: waiting.append((targets, then)))
        monkeypatch.setattr(monitor_page.stop_keep, "save_first", lambda *a, **k: None)
        monkeypatch.setattr(monitor_page, "background", at_once)
        monkeypatch.setattr(monitor_page, "ask_first", lambda self_, key, title, text, *a, **k: asked.append(text) or True)
        monkeypatch.setattr(sai, "host_run", lambda host, *args, **k: ran.append((host, args)) or (0, "", ""))
        monkeypatch.setattr(page, "refresh", lambda *a, **k: None)
        page.stop_run(("run-1", "web"))
        (targets, then), = waiting
        assert targets == [("lab", "web")]
        now["host"] = "other"  # (the human chose another host while the lists were read)
        then({})
        assert asked and "lab" in asked[0] and "other" not in asked[0], asked
        assert ran and all(host == "lab" for host, _args in ran), ran
    finally:
        page.deleteLater()


def test_a_catalog_read_for_a_host_left_does_not_fill_the_page_of_the_host_chosen_now(qapp, sai, monkeypatch):
    """The MCP servers page: a slow host's catalog came back after another host was chosen, filled the list under it
    and made Add… add there (catalog_of) - on the host the human had left."""
    from sandbox_ai_app import ui
    page = ui.McpPage(sai)
    try:
        monkeypatch.setattr(page, "host", lambda: "other")
        entry = {"name": "radare2", "network": "none", "_signature": {"state": "good"}}
        page.catalog_loaded(([("hub", entry)], []), None, False, ("lab", ""))  # (read for lab)
        assert page.entries == {} and page.catalog.rowCount() == 0
        assert page.catalog_of in (None, ("other", ""))
        page.catalog_loaded(([("hub", entry)], []), None, False, ("other", ""))
        assert list(page.entries) == ["hub:radare2"] and page.catalog_of == ("other", "")
    finally:
        page.deleteLater()


def test_the_agent_intro_default_is_the_default_of_the_boards_host(qapp, sai, monkeypatch):
    """"Tell the agent what its sandbox has" is on or off by the default of the host the start runs on: this machine's
    Settings said it for a start on another host too."""
    from sandbox_ai_app import board_view as BV
    page = board_page(sai)
    try:
        monkeypatch.setattr(sai, "sandbox_defaults", lambda: ({"version": 1, "agent_intro": True}, None))
        monkeypatch.setattr(page, "host", lambda: "lab")
        reads = []
        monkeypatch.setattr(BV, "background", lambda function, *a, **k: reads.append((function, k["done"])))
        monkeypatch.setattr(sai, "host_default_values", lambda host: {"agent_intro": False} if host == "lab" else {})
        assert page.intro_default() is True  # (not known yet: sandbox-ai's own default; read now)
        (function, done), = reads
        assert page.intro_default() is True and len(reads) == 1, "one read at a time"
        done(function(), None)
        assert page.intro_default() is False, "lab's own default, not this machine's"
        monkeypatch.setattr(page, "host", lambda: "local")
        monkeypatch.setattr(sai, "sandbox_defaults", lambda: ({"version": 1, "agent_intro": False}, None))
        assert page.intro_default() is False and len(reads) == 1, "this machine's file, no read"
    finally:
        page.deleteLater()


def test_the_kits_page_says_which_host_its_list_is_of(qapp, sai):
    from sandbox_ai_app import kits_page
    page = kits_page.KitsPage(sai, lambda *a, **k: None)
    try:
        told = []
        page.inventory_loaded.connect(lambda found, host: told.append((found, host)))
        page.show_inventory(inventory("theirs"), "lab")
        assert [host for _found, host in told] == ["lab"]
    finally:
        page.deleteLater()
