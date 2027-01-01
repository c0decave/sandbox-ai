"""Review 0.2.92 (app2 r1): what the app offers for an MCP server reached at its endpoint (a remote server of a URL,
Burp's host mode, x64dbg in your VM) - `mcp set` refuses its limits, folders, variables and VPN (no container of it
runs here), so neither its Properties nor the board's MCP part offers them; each says why in its tooltip."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, mcp_fields as MF, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
DIGEST = "sha256:" + "a" * 64
# `mcp list --json`'s entry of `mcp add r1 --url https://mcp.example.com/mcp --api-key`
REMOTE = {"name": "r1", "status": "stopped", "kind": "remote", "own": True, "endpoint": True,
          "limits": {"memory": "512m", "cpus": "10", "pids": 128, "tmp": "64m"},
          "builtin_defaults": {"memory": "512m", "cpus": "10", "pids": 128, "tmp": "64m"},
          "definition": {"remote": {"url": "https://mcp.example.com/mcp", "transport": "http", "login": "key"},
                         "endpoint": "https://mcp.example.com/mcp", "network": "none"},
          "folders": [], "variables": []}
# An image server reached at its endpoint (Burp's host mode): a catalog entry that takes a folder and a variable
HOSTED = {"name": "burp", "status": "stopped", "kind": "image", "own": True, "endpoint": True,
          "below_recommended": {"memory": "2g"},
          "definition": {"image": f"ghcr.io/a/b@{DIGEST}", "endpoint": "http://127.0.0.1:9876/mcp", "network": "none",
                         "env_values": {"BURP_KEY": "x"}, "mounts": [{"target": "/data", "host": "/home/alice/d", "mode": "ro"}]}}
ENTRY = {"mounts": [{"target": "/data"}], "env": [{"name": "BURP_KEY"}]}


@pytest.fixture
def homes(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    return tmp_path


@pytest.fixture
def sai(homes):
    return backend.SandboxAI()


def offered(dialog):
    """The fields of DIALOG that can be typed into or clicked (enabled, not hidden by the dialog)."""
    found = [*dialog.limits.fields.values(), dialog.limits.reset_button, dialog.vpn, dialog.env,
             *[w for pair in dialog.mounts.values() for w in pair]]
    found += [dialog.recommended_button] if getattr(dialog, "recommended_button", None) is not None else []
    return [w for w in found if w.isEnabled()]


@pytest.mark.parametrize("info,entry", [(REMOTE, None), (HOSTED, ENTRY)], ids=["remote", "endpoint"])
def test_properties_of_an_endpoint_server_offer_no_limits_folders_variables_or_vpn(qapp, sai, info, entry):
    """They were all offered (only the network was greyed): OK then ran `mcp set r1 --memory=2g`, which sandbox-ai
    refuses - "it runs no container here, so --memory does not apply"."""
    dialog = MF.ServerPropertiesDialog(None, sai, info, entry)
    assert offered(dialog) == []
    for widget in (dialog.limits, dialog.vpn, dialog.env):
        assert "no container of it runs here" in widget.toolTip(), widget
    assert dialog.arguments() is None, "nothing to send: OK closes"
    dialog.deleteLater()


def test_board_values_are_not_made_an_endpoint_servers_defaults(qapp, sai):
    """Save as the server's defaults… of a board filled the limits of a remote server in: OK sent --memory."""
    dialog = MF.ServerPropertiesDialog(None, sai, REMOTE, values={"limits": {"memory": "2g"},
                                                                  "variables": ["TOKEN=x"]})
    assert dialog.limits.values() == {} and dialog.arguments() is None
    dialog.deleteLater()


def test_an_image_servers_properties_still_offer_everything(qapp, sai):
    info = {"name": "pw", "status": "stopped", "kind": "image", "own": True,
            "definition": {"image": f"ghcr.io/a/b@{DIGEST}", "network": "none"}}
    dialog = MF.ServerPropertiesDialog(None, sai, info)
    assert dialog.limits.fields["memory"].isEnabled() and dialog.vpn.isEnabled() and dialog.env.isEnabled()
    dialog.deleteLater()


@pytest.fixture
def board_page(qapp, homes, monkeypatch):
    (homes / "cwd").mkdir()
    monkeypatch.chdir(homes / "cwd")
    from sandbox_ai_app.board_view import BoardPage
    view = BoardPage(backend.SandboxAI(), lambda *a, **kw: None, lambda: {"board_grid": 20})
    yield view
    view.deleteLater()


def test_the_boards_mcp_part_of_an_endpoint_server_offers_no_limits(board_page, homes):
    """Its "Limits for this board" were offered: --mcp-limits r1:memory=1g made the start an instance of its own with
    limits nothing holds, and "Save as the server's defaults…" led to the refused `mcp set`."""
    path = homes / "config" / "sandbox-ai" / "mcp.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"r1": REMOTE["definition"]}))
    node = board_page.add_node("mcp", name="r1") or board_page.board.of_kind("mcp")[0]
    board_page.inspect(node)
    fields = board_page.inspector_holder.findChildren(MF.LimitsFields)[0]
    assert not fields.isEnabled() and "no container of it runs here" in fields.toolTip()
    buttons = [b.text() for b in board_page.inspector_holder.findChildren(QtWidgets.QPushButton)]
    assert "Save as the server's defaults…" not in buttons
