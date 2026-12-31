"""A cloud's metadata service the human opens for the agent (the user's decision, 2026-12-28: "the human decides", the
same rules for agent and MCP server): Allow… of a network that holds one (--allow-net 169.254.0.0/16) or of the
address itself (--allow-tcp 169.254.169.254:80) and Every port of such an address say, in their question, that it
hands the sandbox this host's cloud credentials - and leave the yes to the human."""
import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, pages, ui  # noqa: E402


def asked_by(monkeypatch, module):
    asked = []
    monkeypatch.setattr(module, "ask_first", lambda parent, action, title, text, accept, **k: asked.append(text) or False)
    return asked


@pytest.mark.parametrize("arguments, said", [
    (["--allow-net", "169.254.0.0/16"], "169.254.0.0/16 holds a cloud's metadata service"),
    (["--allow", "::ffff:169.254.169.254/128"], "holds a cloud's metadata service"),
    (["--allow-net", "10.0.0.0/8,fd00::/8"], "fd00::/8 holds a cloud's metadata service"),
    (["--allow-tcp", "169.254.169.254:80"], "169.254.169.254:80 is a cloud's metadata service"),
])
def test_allow_says_what_a_metadata_service_hands_the_sandbox(qapp, monkeypatch, arguments, said):
    asked = asked_by(monkeypatch, ui)
    ui.SandboxesPage.network_send(object(), "local", "api", "allow", "Allow for api", arguments, False, set(), None)
    assert asked and said in asked[0] and "this host's cloud credentials" in asked[0], asked


@pytest.mark.parametrize("arguments", [["--allow-net", "10.0.0.0/8"], ["--allow-tcp", "10.0.0.7:80"],
                                       ["--allow-host", "pypi.org"]])
def test_allow_says_nothing_of_it_where_none_is(qapp, monkeypatch, arguments):
    asked = asked_by(monkeypatch, ui)
    ui.SandboxesPage.network_send(object(), "local", "api", "allow", "Allow for api", arguments, False, set(), None)
    assert asked and "metadata" not in asked[0], asked


def test_every_port_of_a_metadata_address_says_it(qapp, monkeypatch):
    asked = asked_by(monkeypatch, pages)
    pages.ApprovalsPage.release_address(object(), ("api", "q1"), "169.254.169.254", "run")
    assert asked and "169.254.169.254 is a cloud's metadata service" in asked[0] and "cloud credentials" in asked[0]
    asked.clear()
    pages.ApprovalsPage.release_address(object(), ("api", "q1"), "192.0.2.7", "run")
    assert asked and "metadata" not in asked[0]


def test_metadata_held():
    assert backend.metadata_held("169.254.0.0/16") == ["169.254.169.254", "169.254.170.2", "169.254.170.23"]
    assert backend.metadata_held("::ffff:a9fe:a9fe") == ["169.254.169.254"]
    assert backend.metadata_held("fd00:ec2::/64") == ["fd00:ec2::254", "fd00:ec2::23"]
    assert backend.metadata_held("10.0.0.0/8") == [] and backend.metadata_held("nonsense") == []
