"""The DNS blocklists of a start reach its MCP servers (the user, 2026-11-30: "die Listen gelten auch fuer die MCP
Server des Starts"; `--no-dns-lists` / `--dns-lists IDS` of the start apply there too - one setting for the whole
start). A server defined with a command - and a helper, the agent run for each task - is a sandbox of its own with
the DNS stub and the proxy, which enforce the lists and record a refusal as the safeguard dns-list with the asker
"MCP server NAME"; the start gives it its options. A server of a catalog image has no stub or proxy of its own (its
namespace holds an nftables table and pinned hosts): the start says it is not checked."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_dns_lists_mcp", "agent_sandbox.py")
m = s.load_mcp_module()
COMMAND = {"command": ["python3", "-I", "/opt/server.py"], "options": ["--allow-host", "api.example.org"]}
IMAGE = {"image": "ghcr.io/example/x@sha256:" + "a" * 64, "network": "none", "mounts": []}


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"format": 1, "lists": [
        {"id": "fake-ads", "name": "Fake ads", "category": "ads-tracking", "source": "S", "url": "https://example.test/a",
         "format": "domains", "license": "MIT"},
        {"id": "fake-sec", "name": "Fake security", "category": "security", "source": "S", "url": "https://example.test/b",
         "format": "domains", "license": "MIT"}]}))
    monkeypatch.setenv("SANDBOX_AI_DNS_LISTS_CATALOG", str(catalog))
    lists = s.load_dns_lists_module()
    for ident in ("fake-ads", "fake-sec"):
        lists.install(lists.data_dir(), ident, b"tracker.test\n",
                      {"sha256": "0" * 64, "fetched": lists.stamp(), "entries": 1, "bytes": 13})
    lists.enable(["fake-ads"])
    return lists


def start(*options):
    a = s.parse_args(["claude", *options])
    a.workspaces, a.project_document = [], {}
    return a


def test_a_start_that_gave_no_setting_leaves_its_servers_to_the_lists_you_ticked(home):
    assert m.start_dns_words(start()) == []
    assert m.with_start_dns(start(), COMMAND) == COMMAND


def test_the_starts_setting_is_the_servers_one_setting_for_the_whole_start(home):
    assert m.start_dns_words(start("--no-dns-lists")) == ["--no-dns-lists"]
    assert m.start_dns_words(start("--dns-lists", "fake-sec")) == ["--dns-lists", "fake-sec"]
    assert m.start_dns_words(start("--dns-lists", "fake-sec,fake-ads")) == ["--dns-lists", "fake-sec",
                                                                              "--dns-lists", "fake-ads"]
    # the lists you ticked, named again: what the server does anyway
    assert m.start_dns_words(start("--dns-lists", "fake-ads")) == []
    # an id nobody knows is not passed on (the start says it)
    assert m.start_dns_words(start("--dns-lists", "fake-sec,nonesuch")) == ["--dns-lists", "fake-sec"]
    # your defaults' dns_lists (false: none), as the start itself reads them
    a = start()
    a.dns_lists_default = False
    assert m.start_dns_words(a) == ["--no-dns-lists"]
    a = start()
    a.dns_lists_default = ["fake-sec"]
    assert m.start_dns_words(a) == ["--dns-lists", "fake-sec"]


def test_a_servers_own_dns_options_give_way_to_the_starts(home):
    own = {**COMMAND, "options": ["--dns-lists", "fake-ads", "--allow-host", "x.example.org", "-nz", "-dl", "fake-sec"]}
    given = m.with_start_dns(start("--dns-lists", "fake-sec"), own)
    assert given["options"] == ["--allow-host", "x.example.org", "--dns-lists", "fake-sec"]
    assert m.with_start_dns(start(), own) == own, "no setting of the start: the server's own stays"
    assert m.with_start_dns(start("--no-dns-lists"), COMMAND)["options"] == ["--allow-host", "api.example.org",
                                                                            "--no-dns-lists"]


def test_only_a_command_server_takes_it_an_image_or_a_team_board_is_left_as_it_is(home):
    for definition in (IMAGE, {"helper": {"agent": "codex"}, "command": ["x"]}):
        assert m.with_start_dns(start("--no-dns-lists"), definition) == definition


def test_the_server_that_runs_with_another_setting_is_an_instance_of_its_own(home, monkeypatch):
    monkeypatch.setattr(m, "definitions", lambda project=None: {"fetch": COMMAND})
    plain = m.start_definition("fetch", start())
    off = m.start_definition("fetch", start("--no-dns-lists"))
    other = m.start_definition("fetch", start("--dns-lists", "fake-sec"))
    assert plain[1] == COMMAND and "--no-dns-lists" in off[1]["options"] and "fake-sec" in other[1]["options"]
    assert len({plain[2], off[2], other[2]}) == 3, "another setting is another definition: the digest tells them apart"
    assert m.start_definition("fetch", start("--no-dns-lists"))[2] == off[2], "the same setting: the same server"


def test_the_servers_launcher_gets_the_options_and_enforces_the_lists_with_its_name_as_asker(home, tmp_path):
    definition = m.with_start_dns(start("--dns-lists", "fake-sec"), COMMAND)
    plan = m.server_network("fetch", definition)
    cmd = m.server_command("fetch", plan, start(), tmp_path, tmp_path / "state" / "mcp" / "fetch" / "sock", None)
    assert cmd[cmd.index("--dns-lists") + 1] == "fake-sec" and cmd.index("--dns-lists") < cmd.index("--workspace")
    # the server's own sandbox: the very options its launcher takes, and the lists it enforces say who asks
    own = s.parse_args(["codex", *cmd[cmd.index("--no-provider-defaults"):cmd.index("--workspace")], "--workspace", str(tmp_path)])
    assert own.dns_lists == ["fake-sec"]
    sandbox_plan = s.dns_lists_plan(own)
    assert sandbox_plan["ids"] == ["fake-sec"]
    assert sandbox_plan["settings"]["asker"] == "MCP server fetch"
    off = m.server_command("fetch", m.server_network("fetch", m.with_start_dns(start("--no-dns-lists"), COMMAND)),
                           start(), tmp_path, tmp_path / "state" / "mcp" / "fetch" / "sock", None)
    assert "--no-dns-lists" in off
    assert s.dns_lists_plan(s.parse_args(["codex", "--no-dns-lists"]))["settings"] is None


def test_the_asker_is_the_server_not_its_instance(home, tmp_path):
    a = SimpleNamespace(mcp_socket_dir=tmp_path / "fetch.1a2b3c4d" / "sock")
    assert s.dns_lists_asker(a) == "MCP server fetch"
    assert s.dns_lists_asker(SimpleNamespace(mcp_socket_dir=None)) == "agent"


def test_a_helper_is_the_starts_agent_with_the_starts_setting(home, tmp_path):
    a = s.parse_args(["claude", "--backend", "bwrap", "--helper", "opencode", "--no-dns-lists"])
    a.workspaces, a.project_document = [str(tmp_path)], {}
    s.add_helpers(a)
    (name,) = a.helper_definitions
    cmd = m.helper_command(name, m.server_network(name, a.helper_definitions[name]), a, m.state_dir(name),
                           s.mcp_socket_dir(name), None)
    assert "--no-dns-lists" in cmd and cmd.index("--no-dns-lists") < cmd.index("--")
    plain = s.parse_args(["claude", "--backend", "bwrap", "--helper", "opencode"])
    plain.workspaces, plain.project_document = [str(tmp_path)], {}
    s.add_helpers(plain)
    cmd = m.helper_command(name, m.server_network(name, plain.helper_definitions[name]), plain, m.state_dir(name),
                           s.mcp_socket_dir(name), None)
    assert "--no-dns-lists" not in cmd and "--dns-lists" not in cmd


def test_an_image_server_is_said_not_to_be_checked_where_lists_are_enforced(home):
    a = start()
    assert m.dns_lists_image_note("fetch", a) is not None
    note = m.dns_lists_image_note("fetch", a)
    assert "fetch" in note and "not checked against the DNS blocklists" in note
    assert m.dns_lists_image_note("fetch", start("--no-dns-lists")) is None, "no list is enforced: nothing to say"


# --- review 2026-12-02 r4-5 ---------------------------------------------------------------------------------------

def test_a_start_that_names_the_ticked_lists_still_strips_the_servers_own_dns_options(home):
    """review 2026-12-02 r4-5: start_dns_words was [] when the start's set equalled the ticked set, and with_start_dns
    then left a server's own --no-dns-lists (or --dns-lists OTHER) in place: the one setting of the start did not hold."""
    off = {**COMMAND, "options": ["--no-dns-lists", "--allow-host", "x.example.org"]}
    other = {**COMMAND, "options": ["-dl", "fake-sec", "--allow-host", "x.example.org"]}
    for own in (off, other):
        for setting in (("--dns-lists", "fake-ads"),):  # (the very lists ticked)
            given = m.with_start_dns(start(*setting), own)
            assert given["options"] == ["--allow-host", "x.example.org"], own
    a = start()
    a.dns_lists_default = ["fake-ads"]
    assert m.with_start_dns(a, off)["options"] == ["--allow-host", "x.example.org"]
    assert m.with_start_dns(start(), off) == off, "no setting of the start at all: the server's own stays"


def test_the_starts_project_exceptions_reach_its_servers_and_a_servers_own_are_not_taken(home, tmp_path):
    """review 2026-12-02 r4-5: `dns-lists allow --project` is keyed on the start's workspace, which a server's sandbox
    (its own workspace) never matches - the server refused a name the human had allowed."""
    project = tmp_path / "proj"
    project.mkdir()
    home.allow(["cdn.tracker.test"], project)
    a = s.parse_args(["claude", "--workspace", str(project)])
    a.project_document = {}
    assert m.start_dns_allow_words(a) == ["--dns-lists-allow", "cdn.tracker.test"]
    given = m.with_start_dns(a, COMMAND)
    assert given["options"] == [*COMMAND["options"], "--dns-lists-allow", "cdn.tracker.test"]
    sneaky = {**COMMAND, "options": ["--dns-lists-allow", "evil.test", "--allow-host", "x.example.org"]}
    assert m.with_start_dns(start(), sneaky)["options"] == ["--allow-host", "x.example.org"]
    # the server's sandbox reads them as exceptions of its own start - and a project file cannot set them
    own = s.parse_args(["codex", "--dns-lists-allow", "CDN.tracker.test", "--workspace", str(tmp_path)])
    assert s.dns_lists_plan(own)["settings"]["allow"] == ["cdn.tracker.test"]
    assert "--dns-lists-allow" in s.CONFIG_FORBIDDEN
    assert m.start_dns_allow_words(start()) == []
