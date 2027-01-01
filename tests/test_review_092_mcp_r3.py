"""Review 0.2.92, area mcp, round 3: the findings fixed (docs/reviews/092/mcp-r3.md)."""
import json

import pytest

import test_mcp as tm
from test_mcp import isolated  # noqa: F401  (fixture)

m = tm.m


@pytest.fixture
def secrets_here(tmp_path, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir(exist_ok=True)


# F1: a remote server's API key (the secret MCP_KEY_NAME) is bound to nothing but the server's name, while its OAuth
# login is kept for its URL (mcp_oauth.load). A definition of that name written for another host - `mcp add w-gh
# --url https://b...` again, `mcp import FILE --replace`, `mcp copy ... --replace` - kept the key: "login: an API key,
# kept", and the relay sent the key of a.example.org to b.example.net (seen live).

def test_a_remote_server_written_for_another_host_does_not_keep_its_api_key(secrets_here):
    R = m.remote_module()
    m.add_remote("w-gh", "https://a.example.org/mcp", key=True, out=[].append)
    R.save_key("w-gh", "KEY-OF-A")
    said = []
    m.add_remote("w-gh", "https://b.example.net/mcp", key=True, out=said.append)
    assert R.key_value("w-gh") is None
    assert any("a.example.org" in line and "deleted" in line for line in said), said


def test_a_remote_server_written_for_the_same_host_keeps_its_api_key(secrets_here):
    R = m.remote_module()
    m.add_remote("w-gh", "https://a.example.org/mcp", key=True, out=[].append)
    R.save_key("w-gh", "KEY-OF-A")
    m.add_remote("w-gh", "https://A.example.org:443/v2/mcp", key=True, header="X-API-Key", out=[].append)
    assert R.key_value("w-gh") == "KEY-OF-A"


def test_import_replace_of_a_remote_server_for_another_host_drops_its_api_key(secrets_here):
    mc = m.copy_module()
    R = m.remote_module()
    m.add_remote("w-gh", "https://a.example.org/mcp", key=True, out=[].append)
    R.save_key("w-gh", "KEY-OF-A")
    document = mc.export("w-gh")
    document["definition"] = R.shaped("https://b.example.net/mcp", login="key")
    document = mc.read_document(json.dumps(document))
    plan = mc.plan_import(document, replace=True, secrets=set())
    assert plan["ok"]
    assert any("a.example.org" in note and "b.example.net" in note for note in plan["notes"]), plan["notes"]
    mc.apply_import(plan, out=[].append)
    assert m.definitions()["w-gh"]["remote"]["url"] == "https://b.example.net/mcp"
    assert R.key_value("w-gh") is None


# F2: `mcp export REMOTE` said "network: its command's own options (the sandbox's rules)" - a command server's words -
# and not its URL.

def test_export_text_of_a_remote_server_says_its_url_and_network(secrets_here):
    mc = m.copy_module()
    m.add_remote("w-gh", "https://a.example.org/mcp", key=True, out=[].append)
    text = mc.export_text(mc.export("w-gh"))
    assert "command's own options" not in text
    assert "https://a.example.org/mcp" in text and "a.example.org:443" in text


# F3: a server added from a signed catalog takes only an entry signed by a trusted key (update_plan refuses it even with
# --unsigned). When the catalog was read without a good signature (its .sig not there yet, not reachable), what it
# pinned was kept as "unsigned" and `mcp list`, `mcp show`, doctor and a start said "its unsigned catalog pins a newer
# image ...: sandbox-ai mcp update NAME --unsigned" - which refuses: a dead end, of a pin nobody verified.

import test_mcp_update as tu  # noqa: E402
from test_mcp_update import mcp_key  # noqa: E402,F401  (fixture)


@pytest.fixture
def update_isolated(tmp_path, monkeypatch, mcp_key):  # noqa: F811
    for variable, folder in (("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"),
                             ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(variable, str(tmp_path / folder))
    monkeypatch.setattr(tu.m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir(exist_ok=True)
    monkeypatch.setattr(tu.m, "check_pull_room", lambda local, entry: None)
    monkeypatch.setitem(tu.m.release_keys().MCP, "signers", mcp_key / "signers")


def test_a_signed_server_is_not_said_to_have_a_newer_image_of_an_unsigned_read(tmp_path, mcp_key, update_isolated,
                                                                                capsys):  # noqa: F811
    source = tu.added(tmp_path, mcp_key, tu.RADARE2)
    tu.catalog(tmp_path, [{**tu.RADARE2, "digest": tu.NEW}], signed=False)
    tu.m.catalog_entries([("c", source)])  # (read without its signature: the new pin kept as unsigned)
    listed = {e["name"]: e for e in tu.m.server_list()}
    assert listed["radare2"]["newer"] is None
    assert tu.m.cli(["list"]) == 0
    assert "--unsigned" not in capsys.readouterr().out
    # (signed again: said, and taken)
    tu.catalog(tmp_path, [{**tu.RADARE2, "digest": tu.NEW}], mcp_key / "key")
    tu.m.catalog_entries([("c", source)])
    assert {e["name"]: e for e in tu.m.server_list()}["radare2"]["newer"]["signed"] is True


# F4: a token endpoint's "expires_in" of Infinity (JSON as Python reads it) or one past any date ended `mcp login` with
# "OverflowError: cannot convert float infinity to integer", and a kept record of 1e20 seconds made `mcp show` fail
# (time.localtime: year out of range). An end beyond what a date holds is no end said.

def test_a_token_lifetime_beyond_any_date_is_no_end_said():
    O = m.remote_module().oauth_module()
    record = {"access_token": "old"}
    for lifetime in (float("inf"), float("nan"), 1e20, 10 ** 30):
        updated = O.with_tokens(record, {"access_token": "new", "expires_in": lifetime}, now=1_000_000)
        assert updated["expires_at"] is None, lifetime
    assert O.with_tokens(record, {"access_token": "new", "expires_in": 3600}, now=1_000_000)["expires_at"] == 1_003_600
    text = O.status_text({"logged_in": True, "expires_at": 10 ** 20, "issuer": "https://a.example.org",
                          "refresh": True})
    assert "no end said" in text
