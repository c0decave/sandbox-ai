"""The app's way to choose an MCP server's /work (security report M1, 2026-12-13; user: "we use a and b and this has to
be choosen by start of mcp server, default is b with the warning of diskspace usage"): the exchange folder (default), an
empty one only the server sees, the project, or a folder of yours - on the Board's MCP part (--mcp-mount), in Add MCP
server… of a running start (mcp attach --live --mount), the folder of a running start with Open and Empty it."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, board as B, mcp_fields as MF, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])


def test_the_live_attach_words_carry_the_folder():
    base = ["mcp", "attach", "fetch", "api", "--live"]
    assert backend.mcp_live_args("api", "fetch") == [*base, "--json"]
    assert backend.mcp_live_args("api", "fetch", mount="exchange") == [*base, "--mount", "/work=exchange", "--json"]
    assert backend.mcp_live_args("api", "fetch", mount="empty") == [*base, "--mount", "/work=empty", "--json"]
    assert backend.mcp_live_args("api", "fetch", mount="workspace:ro")[-3:] == ["--mount", "/work=workspace:ro", "--json"]
    assert backend.mcp_live_args("api", "fetch", mount="/srv/x:rw")[-3:] == ["--mount", "/work=/srv/x:rw", "--json"]
    assert "--mount" not in backend.mcp_live_args("api", None, "codex", mount="empty"), "a helper has no /work"
    assert "--mount" not in backend.mcp_live_args("api", "fetch", detach=True, mount="empty")
    with pytest.raises(ValueError):
        backend.mcp_live_args("api", "fetch", mount="relative/dir")
    with pytest.raises(ValueError, match="takes no :ro or :rw"):
        backend.mcp_live_args("api", "fetch", mount="empty:rw")


def test_the_board_keeps_a_servers_work_as_a_property_and_gives_it_back():
    sai = backend.SandboxAI()
    argv = ["--mcp", "radare2", "--mcp", "binwalk", "--mcp-mount", "radare2:/work=empty",
            "--mcp-mount", "binwalk:/work=workspace:ro", "--mcp-mount", "binwalk:/out=/srv/out:rw",
            "--mcp-mount", "gone:/work=exchange"]
    argv += ["--mcp-mount", "radare2:/work2=/srv/other:ro"]
    board = B.from_argv(sai, "claude", argv)
    nodes = {n.props["name"]: n for n in board.of_kind("mcp")}
    assert nodes["radare2"].props["folder"] == "empty" and nodes["binwalk"].props["folder"] == "workspace:ro"
    out = B.to_argv(sai, board)
    mounts = [out[i + 1] for i, word in enumerate(out) if word == "--mcp-mount"]
    assert sorted(mounts) == sorted(["radare2:/work=empty", "binwalk:/work=workspace:ro", "binwalk:/out=/srv/out:rw",
                                     "gone:/work=exchange", "radare2:/work2=/srv/other:ro"]), mounts
    # (the other folders and servers: kept as they were)
    again = B.from_argv(sai, "claude", out)
    assert {n.props["name"]: n.props.get("folder") for n in again.of_kind("mcp")} == \
        {"radare2": "empty", "binwalk": "workspace:ro"}
    assert B.parse_mcp_folder("r:/work=exchange") == ("r", "exchange")
    assert B.parse_mcp_folder("r:/work=exchange:rw") == ("r", "")
    assert B.parse_mcp_folder("r:/work=/srv/x:rw") == ("r", ""), "a folder of yours stays among the Other options"
    assert B.parse_mcp_folder("r:/work=workspace:ro") == ("r", "workspace:ro")
    assert B.parse_mcp_folder("r:/out=empty") == ("r", "")
    assert B.parse_mcp_folder("r:/work=<folder:r-work>") == ("r", "")
    assert B.mcp_folder_value("r", "workspace:ro") == "r:/work=workspace:ro" and B.mcp_folder_value("r", "") is None
    nodes["radare2"].props["folder"] = ""
    assert "radare2:/work=empty" not in B.to_argv(sai, board)


def test_the_work_row_says_what_the_part_keeps(qapp):
    row = MF.WorkFolderRow("")
    assert row.value() == "" and row.choice.currentData() == "" and not row.edit.isVisibleTo(row)
    for text, value in (("exchange", "exchange"), ("empty", "empty"), ("workspace:rw", "workspace:rw"),
                        ("workspace:ro", "workspace:ro"), ("/srv/x:rw", "/srv/x:rw"), ("/srv/y:ro", "/srv/y:ro")):
        row.set_value(text)
        assert row.value() == value, text
    row.set_value("workspace")
    assert row.value() == "workspace:ro" and row.writable.isVisibleTo(row)
    row.set_value("empty")
    assert not row.writable.isVisibleTo(row), "the session's folders are always writable"
    seen = []
    row.committed.connect(lambda: seen.append(row.value()))
    row.choice.setCurrentIndex(row.choice.findData("exchange"))
    assert seen == ["exchange"]
    row.choice.setCurrentIndex(row.choice.findData("folder"))
    assert seen == ["exchange"], "a folder is committed once it is typed"
    row.edit.setText("/srv/z")
    row.edit.editingFinished.emit()
    assert seen[-1] == "/srv/z:ro"


def test_the_exchange_folder_of_a_running_start_with_open_and_empty_it(qapp, monkeypatch):
    calls, opened = [], []

    class Sai:
        def mcp_exchange(self, host, start):
            calls.append(("list", host, start))
            return [{"server": "r2", "kind": "exchange", "path": "/s/mcp-folders/exchange/r2", "agent": "/mcp/r2",
                     "bytes": 3 << 20, "complete": True, "free": 80 << 30},
                    {"server": "other", "kind": "exchange", "path": "/s/x", "agent": "/mcp/other", "bytes": 0,
                     "complete": True, "free": None}]

        def mcp_exchange_empty(self, host, start, server):
            calls.append(("empty", host, start, server))
            return {"removed": 2}
    monkeypatch.setattr(MF, "background", lambda function, *args, done, **kw: done(function(*args), None))
    holder = QtWidgets.QWidget()
    part = MF.ExchangeFolder(Sai(), "local", "work-a", "r2", holder, opener=opened.append, confirm=lambda *a, **k: True)
    holder.show()
    assert part.isVisibleTo(holder)
    text = part.label.text()
    assert "/s/mcp-folders/exchange/r2" in text and "3 MiB" in text and "the agent's /mcp/r2" in text
    assert "80 GiB free on its disk" in text
    part.open_it()
    assert opened == ["/s/mcp-folders/exchange/r2"]
    part.empty_it()
    assert calls[-2:] == [("empty", "local", "work-a", "r2"), ("list", "local", "work-a")]
    other = MF.ExchangeFolder(Sai(), "lab", "work-a", "nobody", holder)
    assert not other.isVisibleTo(holder), "no folder of that server: nothing shown"
    far = MF.ExchangeFolder(Sai(), "lab", "work-a", "r2", holder)
    assert far.isVisibleTo(holder) and not far.open_button.isVisibleTo(holder), "a folder of another host: no Open"
    holder.deleteLater()


def test_a_refusal_to_empty_is_said_and_nothing_is_asked_for_a_bad_name(qapp, monkeypatch):
    sai = backend.SandboxAI()
    with pytest.raises(ValueError):
        sai.mcp_exchange("local", "bad name;")
    with pytest.raises(ValueError):
        sai.mcp_exchange_empty("local", "work-a", "bad name")
    monkeypatch.setattr(sai, "host_run", lambda host, *args, timeout=120: (1, "", "sandbox-ai mcp: no folder of x"))
    with pytest.raises(ValueError, match="no folder of x"):
        sai.mcp_exchange_empty("local", "work-a", "x")
    monkeypatch.setattr(sai, "host_run", lambda host, *args, timeout=120: (0, json.dumps({"folders": [
        {"server": "r2", "kind": "exchange", "path": "/p\x1b[31m", "agent": "/mcp/r2", "bytes": 5, "complete": True,
         "free": 7}, {"server": "bad name", "kind": "exchange"}, {"server": "r3", "kind": "other"}]}), ""))
    rows = sai.mcp_exchange("local", "work-a")
    assert [row["server"] for row in rows] == ["r2"] and "\x1b" not in rows[0]["path"]
    monkeypatch.setattr(sai, "host_run", lambda host, *args, timeout=120: (2, "", "invalid choice: 'exchange'"))
    assert sai.mcp_exchange("local", "work-a") == [], "an older sandbox-ai there: no folder shown"


def test_the_start_dialog_asks_for_the_servers_work_only_for_a_server(qapp, monkeypatch):
    from sandbox_ai_app import ui
    dialog = ui.LiveMcpDialog(None, "work-a", "local", [("fetch", "stopped")], "claude")
    dialog.show()
    assert dialog.value() == ("server", "fetch") and dialog.folder.isVisibleTo(dialog)
    assert dialog.folder_value() == ""
    dialog.folder.set_value("empty")
    assert dialog.folder_value() == "empty"
    dialog.choice.setCurrentIndex(dialog.choice.findData("helper:codex"))
    assert not dialog.folder.isVisibleTo(dialog) and dialog.folder_value() == ""
    dialog.deleteLater()


def test_the_risks_of_a_folder_of_yours_are_the_red_line_of_its_row_and_in_its_properties(qapp):
    """The report's server had `/` as its /work and only the launcher's log said so: now the MCP page's row says it
    (its tooltip too) and the server's Properties show it."""
    sai = backend.SandboxAI()
    sai.__dict__["_mcp_listed"] = {"lab": [{"name": "axross", "folder_warnings": [
        "MCP server axross: mount /work / is the root directory\x1b[31m"]}, {"name": "fine"}]}
    notes = sai.host_mcp_notes("lab")
    assert list(notes) == ["axross"] and "\x1b" not in notes["axross"]["warnings"][0]
    assert "is the root directory" in notes["axross"]["warnings"][0]
    info = {"name": "axross", "status": "stopped", "kind": "image", "own": True,
            "definition": {"image": "ghcr.io/x/axross@sha256:" + "a" * 64, "network": "none",
                           "mounts": [{"target": "/work", "host": "/", "mode": "ro"}]},
            "folders": [{"target": "/work", "host": "/", "mode": "ro", "default": None}],
            "folder_warnings": ["MCP server axross: mount /work / is the root directory"]}
    dialog = MF.ServerPropertiesDialog(None, sai, info, {"name": "axross", "mounts": [{"target": "/work"}]})
    assert any("is the root directory" in label.text() for label in dialog.findChildren(QtWidgets.QLabel))
    dialog.deleteLater()


def test_a_choice_for_every_server_stays_among_the_other_options_and_a_part_s_own_goes_beside_it():
    """--mcp-mount *:/work=workspace (sandbox-ai's blanket choice) is no server's: it is kept as it was, and the part
    of a server that chooses its own /work gives its own word, which the launcher lets win over the `*`."""
    sai = backend.SandboxAI()
    argv = ["--mcp", "radare2", "--mcp", "binwalk", "--mcp-mount", "*:/work=workspace",
            "--mcp-mount", "radare2:/work=empty"]
    board = B.from_argv(sai, "claude", argv)
    nodes = {n.props["name"]: n for n in board.of_kind("mcp")}
    assert nodes["radare2"].props["folder"] == "empty" and not nodes["binwalk"].props.get("folder")
    out = B.to_argv(sai, board)
    mounts = [out[i + 1] for i, word in enumerate(out) if word == "--mcp-mount"]
    assert sorted(mounts) == ["*:/work=workspace", "radare2:/work=empty"], mounts
    assert B.parse_mcp_folder("*:/work=workspace") == ("*", "workspace")
    assert B.from_argv(sai, "claude", out).of_kind("mcp")[0].props.get("name") == "radare2"
