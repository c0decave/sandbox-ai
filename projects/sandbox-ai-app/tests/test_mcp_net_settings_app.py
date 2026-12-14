"""0.2.81: the app's side of the MCP network default and the TLS name check: the words of a definition, the
arguments sent, and what the Settings keys accept."""
import os

import pytest

from sandbox_ai_app import backend

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
ENTRY = "duckduckgo"


def test_a_definition_with_scope_session_is_the_session_choice():
    assert backend.mcp_network_of({"network": "full", "scope": "session"}) == "session"
    assert backend.mcp_network_of({"network": "full"}) == "full"
    assert backend.mcp_network_of({"network": "internet"}) == "internet"
    assert backend.mcp_network_of({}) == "none" and backend.mcp_network_of(None) == "none"


def test_the_tls_check_word_of_a_definition():
    assert backend.mcp_tls_check_word({"tls_check": True}) == "on"
    assert backend.mcp_tls_check_word({"tls_check": False}) == "off"
    assert backend.mcp_tls_check_word({}) == "default"


def test_the_arguments_carry_session_and_the_tls_check():
    assert "--network=session" in backend.mcp_set_args("web", network="session")
    assert "--tls-check=on" in backend.mcp_set_args("web", tls_check="on")
    args, _ = backend.mcp_add_args(ENTRY, network="session", tls_check="off")
    assert "--network=session" in args and "--tls-check=off" in args
    args, _ = backend.mcp_add_args(ENTRY)
    assert not [a for a in args if a.startswith("--tls-check")]
    with pytest.raises(ValueError):
        backend.mcp_add_args(ENTRY, tls_check="maybe")


def test_the_tls_check_is_offered_only_for_a_server_of_its_session(qapp):
    """Chosen with another network, OK sent --tls-check with it and sandbox-ai refused the whole change (review 0.2.81 a)."""
    from sandbox_ai_app import mcp_fields
    network = mcp_fields.network_choice("full")
    tls = mcp_fields.tls_check_choice("on", network)
    assert tls.isEnabled() and tls.currentData() == "on"
    network.setCurrentIndex(network.findData("lan"))
    assert not tls.isEnabled() and tls.currentData() == "default", "nothing is sent with a network that has no check"
    network.setCurrentIndex(network.findData("session"))
    assert tls.isEnabled()
    assert not mcp_fields.tls_check_choice("default", mcp_fields.network_choice("internet")).isEnabled()
