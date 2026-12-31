"""Remote MCP servers in the app (sandbox-ai mcp add elevenlabs, mcp add NAME --url): the MCP page and the board's MCP
part say where it is hosted and that it takes an OAuth login (in German too), and Log in… runs `sandbox-ai mcp login
NAME` in a terminal tab - for a host's server here, with --host (the login where you are, the tokens there)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, board as B, i18n, widgets  # noqa: E402

REMOTE = {"remote": {"url": "https://api.elevenlabs.io/v1/mcp", "transport": "http", "login": "oauth",
                     "preset": "elevenlabs"}, "endpoint": "https://api.elevenlabs.io/v1/mcp", "network": "none"}
DIGEST = "sha256:" + "d" * 64
# A hosted server that takes an API key, not OAuth (mcp add NAME --url URL --api-key: dead-end round R30)
KEYED = {"remote": {"url": "https://mcp.example.com/mcp", "transport": "http", "login": "key"},
         "endpoint": "https://mcp.example.com/mcp", "network": "none"}


@pytest.fixture
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("en")


def test_where_it_is_hosted_and_its_login_in_both_languages(english):
    assert backend.is_remote_server(REMOTE) and not backend.is_remote_server({"image": "x"})
    assert backend.remote_text(REMOTE) == "remote https://api.elevenlabs.io/v1/mcp, OAuth login"
    rows = dict(B.mcp_summary(REMOTE))
    assert rows["Runs"] == "remote https://api.elevenlabs.io/v1/mcp, OAuth login"
    assert rows["Network"] == "none of its own: the relay reaches https://api.elevenlabs.io/v1/mcp"
    i18n.set_language("de")
    assert backend.remote_text(REMOTE) == "remote https://api.elevenlabs.io/v1/mcp, OAuth-Anmeldung"


@pytest.fixture
def page(qapp, tmp_path, monkeypatch, english):
    from sandbox_ai_app import ui
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    sai = backend.SandboxAI()
    monkeypatch.setattr(ui, "background", lambda function, *args, done, **kw: done(function(*args), None))
    rows = [("elevenlabs", "stopped", "", backend.remote_text(REMOTE), "remote, preset elevenlabs"),
            ("keyed", "stopped", "", backend.remote_text(KEYED), "remote"),
            ("fetch", "stopped", "", "ghcr.io/x/web-fetch@" + DIGEST, "sandbox-ai-mcp (signed)")]
    monkeypatch.setattr(sai, "host_mcp_servers", lambda host: rows)
    monkeypatch.setattr(sai, "host_mcp_notes", lambda host: {})
    found = ui.McpPage(sai)
    yield found
    found.close()
    found.deleteLater()


def select(page, name):
    for row in range(page.servers.rowCount()):
        if page.servers.item(row, 0).text() == name:
            page.servers.selectRow(row)
            return
    raise AssertionError(name)


def test_log_in_runs_mcp_login_in_a_terminal_tab(page, monkeypatch):
    assert not page.login_button.isHidden(), "shown: the list has a remote server"
    opened = []
    monkeypatch.setattr(page, "window", lambda: type("W", (), {"in_terminal": lambda self, argv, title, ended=None:
                                                               opened.append((argv, title))})())
    select(page, "elevenlabs")
    assert page.login_button.isEnabled() and page.login_button in page.servers.menu_entries()
    page.login_button.click()
    ((argv, title),) = opened
    assert argv[-3:] == ["mcp", "login", "elevenlabs"] and title == "log in to elevenlabs"
    select(page, "fetch")
    assert page.login_button not in page.servers.menu_entries()
    page.remote_login()
    assert len(opened) == 1, "not for a server that is not remote"
    monkeypatch.setattr(page, "host", lambda: "lab")
    select(page, "elevenlabs")
    page.remote_login()
    assert opened[-1][0][-5:] == ["mcp", "login", "elevenlabs", "--host", "lab"], "a host's: here, tokens there"


@pytest.mark.parametrize("language, label, said", [("en", "API key…", "remote https://mcp.example.com/mcp, API key"),
                                                   ("de", "API-Schlüssel…", "remote https://mcp.example.com/mcp, API-Schlüssel"),
                                                   ("fi", "API-avain…", "etä https://mcp.example.com/mcp, API-avain"),
                                                   ("pl", "Klucz API…", "zdalny https://mcp.example.com/mcp, klucz API")])
def test_a_server_that_takes_an_api_key_says_so_and_its_button_is_api_key_dead_end_r30b(language, label, said):
    """The web says "API key…" for such a server (mcpLoginButton KEY); the app said a plain "Log in…" (OAuth)."""
    i18n.set_language(language)
    try:
        assert backend.remote_text(KEYED) == said
        assert i18n.tr("API key…") == label
    finally:
        i18n.set_language("en")


def test_the_login_button_is_api_key_for_a_keyed_server_and_log_in_for_oauth_dead_end_r30b(page, monkeypatch):
    opened = []
    monkeypatch.setattr(page, "window", lambda: type("W", (), {"in_terminal": lambda self, argv, title, ended=None:
                                                               opened.append((argv, title))})())
    select(page, "keyed")
    assert page.login_button.text() == "API key…" and "API key" in page.login_button.toolTip()
    assert "OAuth" not in page.login_button.toolTip() and page.login_button in page.servers.menu_entries()
    page.login_button.click()
    assert opened[-1][0][-3:] == ["mcp", "login", "keyed"]
    select(page, "elevenlabs")
    assert page.login_button.text() == "Log in…" and "OAuth" in page.login_button.toolTip()
