"""x64dbg (an endpoint entry: the Windows debugger's MCP plugin in your Windows VM) in the app: the MCP page and the
board's MCP part say what it is and where it is reached ("x64dbg (Windows debugger, in a VM of yours) at
192.168.56.101:9094"), in German, Polish and Finnish too."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, board as B, i18n  # noqa: E402

DIGEST = "sha256:" + "d" * 64
X64DBG = {"image": "ghcr.io/c0decave/sandbox-ai-mcp-x64dbg@" + DIGEST, "network": "none", "source": "mcp:x64dbg",
          "description": "x64dbg (Windows debugger, in a VM of yours)", "endpoint": "http://192.168.56.101:9094/",
          "endpoint_token": "X64DBG_TOKEN",
          "endpoint_entry": {"where": "lan", "files": [], "checked": None, "server": None, "tools": None}}


@pytest.fixture
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("en")


def test_what_it_is_and_where_it_is_reached_in_every_language(english):
    assert backend.is_endpoint_server(X64DBG) and not backend.is_endpoint_server({"image": "x"})
    assert backend.endpoint_text(X64DBG) == "x64dbg (Windows debugger, in a VM of yours) at 192.168.56.101:9094"
    i18n.set_language("de")
    assert backend.endpoint_text(X64DBG) == "x64dbg (Windows-Debugger, in einer VM von Ihnen) unter 192.168.56.101:9094"
    i18n.set_language("pl")
    assert backend.endpoint_text(X64DBG) == "x64dbg (debuger Windows, w twojej maszynie wirtualnej) pod 192.168.56.101:9094"
    i18n.set_language("fi")
    assert backend.endpoint_text(X64DBG).endswith("osoitteessa 192.168.56.101:9094")
    other = {**X64DBG, "source": "mcp:other", "description": "Some debugger"}
    i18n.set_language("en")
    assert backend.endpoint_text(other) == "Some debugger at 192.168.56.101:9094"


def test_the_boards_mcp_part_says_where_it_runs(english):
    rows = dict(B.mcp_summary(X64DBG))
    assert rows["MCP server"] == "x64dbg (Windows debugger, in a VM of yours) at 192.168.56.101:9094"
    assert rows["Runs"] == "on a machine of yours, reached at http://192.168.56.101:9094/"
    assert rows["Network"] == "offline"
