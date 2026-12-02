"""The target a human already configured is offered for release (the lead, 2026-11-27, follow-up of the user's "IMMER
... nur mit uns und den freigegebenen Targets"): the catalog entry's "targets": {"from": [...]} (or sandbox-ai's own
table before the signed catalog says it) names the variables that hold a server's target; `mcp add/set -e VAR=...`
proposes it (asked once on a terminal, the exact command without one, nothing when --allow-* is given), a secret is
never read, a start with nothing released says the command, and a definition from before is offered the switch to
targets through the start's fix offers (--fix takes it only when a target is known). docs/design/mcp-targets.md."""
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("sandbox_mcp_given_test", "mcp.py")
IMAGE = "ghcr.io/x/gitea@sha256:" + "a" * 64
URL = [{"variable": "GITEA_HOST", "form": "url"}]
FRIDA = [{"variable": "FRIDA_DEVICE", "form": "host-port"}, {"variable": "FRIDA_ADB_SERVER", "form": "host-port"}]
IMAP = [{"variable": "IMAP_HOST", "form": "host", "port": 993, "port_variable": "IMAP_PORT",
         "port_by": {"variable": "IMAP_TLS", "ports": {"starttls": 143}}}]


def found(specs, **values):
    return m.given_targets({"image": IMAGE, "network": "targets", "env_values": values}, specs)


def releases(result):
    return [(t["option"], t["value"]) for t in result[0]]


# --- the derivation -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("value, wanted", [
    ("https://gitea.example.org", ("--allow-host", "gitea.example.org:443")),
    ("https://gitea.example.org/git/", ("--allow-host", "gitea.example.org:443")),
    ("http://git.lan.example:3000", ("--allow-host", "git.lan.example:3000")),
    ("HTTPS://Gitea.Example.ORG:8443/x?y", ("--allow-host", "gitea.example.org:8443")),
    ("http://192.168.1.10:3000", ("--allow-tcp", "192.168.1.10:3000")),
    ("https://[fd00::7]:8443/", ("--allow-tcp", "[fd00::7]:8443")),
    ("https://93.184.216.34", ("--allow-tcp", "93.184.216.34:443")),
])
def test_a_url_gives_its_host_and_the_schemes_port(value, wanted):
    assert releases(found(URL, GITEA_HOST=value)) == [wanted]


@pytest.mark.parametrize("value, wanted", [
    ("192.168.1.33:27042", ("--allow-tcp", "192.168.1.33:27042")),
    ("[fd00::33]:27042", ("--allow-tcp", "[fd00::33]:27042")),
    ("phone.lan.example:5037", ("--allow-host", "phone.lan.example:5037")),
])
def test_host_port_values(value, wanted):
    assert releases(found(FRIDA, FRIDA_DEVICE=value)) == [wanted]


def test_host_and_port_variables_with_a_default_port_and_one_by_another_variable():
    assert releases(found(IMAP, IMAP_HOST="imap.example.org")) == [("--allow-host", "imap.example.org:993")]
    assert releases(found(IMAP, IMAP_HOST="imap.example.org", IMAP_TLS="starttls")) == \
        [("--allow-host", "imap.example.org:143")]
    assert releases(found(IMAP, IMAP_HOST="10.0.0.25", IMAP_PORT="1143")) == [("--allow-tcp", "10.0.0.25:1143")]


def test_two_variables_two_targets_each_once():
    result = found(FRIDA, FRIDA_DEVICE="192.168.1.33:27042", FRIDA_ADB_SERVER="192.168.1.33:27042")
    assert releases(result) == [("--allow-tcp", "192.168.1.33:27042")]
    assert result[0][0]["variable"] == "FRIDA_DEVICE" and result[0][0]["private"] is True


@pytest.mark.parametrize("value, why", [
    ("https://localhost:3000", "the server's own container"),
    ("http://127.0.0.1:3000", "the server's own container"),
    ("http://169.254.169.254/", "metadata"),
    ("http://nas:3000", "no dot"),
    ("ftp://gitea.example.org", "not a URL"),
    ("gitea.example.org", "not a URL"),
    ("https://gitea.example.org:99999", "not a URL"),
])
def test_what_is_never_released_is_said(value, why):
    targets, notes = found(URL, GITEA_HOST=value)
    assert targets == [] and any(why in note for note in notes), notes


def test_a_secret_is_never_read_and_the_environment_is_not_known_here(monkeypatch):
    monkeypatch.setenv("GITEA_HOST", "https://from-env.example.org")
    definition = {"image": IMAGE, "network": "targets", "env_secrets": {"GITEA_HOST": "MY_GITEA"}}
    read = []
    monkeypatch.setattr(m, "secret_value", lambda name: read.append(name) or "https://secret.example.org")
    targets, notes = m.given_targets(definition, URL)
    assert targets == [] and read == [], "a secret is never read to derive a target"
    assert any("secret MY_GITEA" in note and "--allow-host NAME:PORT" in note for note in notes), notes
    targets, notes = m.given_targets({"image": IMAGE, "network": "targets", "env": ["GITEA_HOST"]}, URL)
    assert targets == [] and any("at each start" in note for note in notes), notes


def test_the_specs_come_from_the_entry_else_sandbox_ais_own_table():
    assert m.target_specs({"source": "mcp:gitea"}) == m.OWN_TARGET_SERVERS["mcp:gitea"]
    assert m.target_specs({"source": "hub:x"}, {"id": "hub:x", "targets": {"note": "n", "from": URL}}) == URL
    assert m.target_specs({"source": "mcp:kubernetes"}) == [], "its API server is in the kubeconfig, a secret"
    assert m.target_specs({"source": "mcp:burp"}) == [], "its targets are the scope you test"
    assert m.target_specs({"source": "mcp:web-fetch"}) is None
    for ident in ("mcp:frida", "mcp:gitea", "mcp:grafana", "mcp:imap"):
        assert m.OWN_TARGET_SERVERS[ident], ident
    assert set(m.OWN_TARGET_SERVERS) == {"mcp:frida", "mcp:burp", "mcp:gitea", "mcp:grafana", "mcp:kubernetes",
                                         "mcp:imap"}
    with pytest.raises(ValueError):
        m.checked_target_specs([{"variable": "X", "form": "nonsense"}])
    with pytest.raises(ValueError):
        m.checked_target_specs([{"variable": "1X", "form": "url"}])


# --- mcp add / set: the proposal ----------------------------------------------------------------------------------

@pytest.fixture()
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "rt"))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    return tmp_path


def gitea_definition(value="https://gitea.example.org", **extra):
    return {"image": IMAGE, "network": "targets", "source": "mcp:gitea", "env_values": {"GITEA_HOST": value}, **extra}


@pytest.mark.parametrize("reply, released", [("", True), ("y", True), ("n", False)])
def test_the_proposal_is_asked_once_on_a_terminal(home, reply, released):
    said, asked = [], []
    definition = m.propose_given(
        "gitea", gitea_definition(), out=said.append, terminal=True,
        read=lambda question: asked.append(question) or reply)
    assert asked == ["gitea may reach gitea.example.org:443, the address you gave it as GITEA_HOST? [Y/n] "]
    assert (definition.get("allow_hosts") == ["gitea.example.org:443"]) is released
    if not released:
        assert any("sandbox-ai mcp set gitea --allow-host gitea.example.org:443" in line for line in said)


def test_without_a_terminal_the_exact_command_is_said(home):
    said = []
    definition = m.propose_given("gitea", gitea_definition(), out=said.append, terminal=False)
    assert "allow_hosts" not in definition
    assert said == ["sandbox-ai mcp: gitea may reach gitea.example.org:443, the address you gave it as GITEA_HOST: "
                    "sandbox-ai mcp set gitea --allow-host gitea.example.org:443"]


def test_a_private_address_is_said_with_the_warning_and_allow_given_takes_it_unasked(home):
    said = []
    definition = m.propose_given("gitea", gitea_definition("http://192.168.1.10:3000"), out=said.append,
                                 terminal=True, read=lambda q: pytest.fail("asked"), given="yes")
    assert definition["allow_tcp"] == ["192.168.1.10:3000"]
    assert any("warning" in line and "192.168.1.10:3000 of your network" in line for line in said), said
    untouched = m.propose_given("gitea", gitea_definition(), out=said.append, terminal=True,
                                read=lambda q: pytest.fail("asked"), given="no")
    assert "allow_hosts" not in untouched


def test_nothing_is_asked_where_the_human_released_something_or_the_network_is_not_targets(home):
    for definition in (gitea_definition(allow_tcp=["10.0.0.2:3000"]), {**gitea_definition(), "network": "full"},
                       gitea_definition(allow_hosts=["gitea.example.org:443"])):
        assert m.propose_given("gitea", definition, out=lambda line: pytest.fail(line), terminal=True,
                               read=lambda q: pytest.fail("asked")) == definition


def test_each_follows_fix_questions_each(home):
    asked = []
    definition = {"image": IMAGE, "network": "targets", "source": "mcp:frida",
                  "env_values": {"FRIDA_DEVICE": "192.168.1.33:27042", "FRIDA_ADB_SERVER": "10.0.0.5:5037"}}
    replies = iter(["y", "n"])
    result = m.propose_given("frida", definition, out=lambda line: None, terminal=True, questions="each",
                             read=lambda q: asked.append(q) or next(replies))
    assert len(asked) == 2 and result["allow_tcp"] == ["192.168.1.33:27042"]
    asked.clear()
    result = m.propose_given("frida", definition, out=lambda line: None, terminal=True, questions="all",
                             read=lambda q: asked.append(q) or "")
    assert asked == ["frida may reach 192.168.1.33:27042 and 10.0.0.5:5037, the addresses you gave it as "
                     "FRIDA_DEVICE and FRIDA_ADB_SERVER? [Y/n] "]
    assert result["allow_tcp"] == ["192.168.1.33:27042", "10.0.0.5:5037"]


def test_mcp_add_and_set_propose_it(home, monkeypatch):
    monkeypatch.setattr(m.fixes_module(), "on_terminal", lambda: False)
    entry = {"id": "mcp:gitea", "name": "gitea", "kind": "oci", "image": "ghcr.io/x/gitea", "digest": "sha256:" + "a" * 64,
             "network": "full", "env": [{"name": "GITEA_HOST", "required": False, "secret": False}], "mounts": [],
             "targets": {"note": "Release your Gitea", "from": URL}}
    catalog = home / "catalog.json"
    catalog.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [entry]}))
    said = []
    added = m.add("gitea", env=["GITEA_HOST=https://gitea.example.org"], catalogs=[("c0", str(catalog))], pull=False,
                  out=said.append, unsigned=True, allow_given="yes")
    assert added["allow_hosts"] == ["gitea.example.org:443"]
    m.write_definition("gitea", {k: v for k, v in added.items() if k != "allow_hosts"})
    said.clear()
    result = m.set_server("gitea", {"env": ["GITEA_HOST=https://git.example.net"]}, out=said.append,
                          catalogs=[("c0", str(catalog))])
    assert any("sandbox-ai mcp set gitea --allow-host git.example.net:443" in line for line in said), said
    assert "allow_hosts" not in result["definition"], "without a terminal: said, never taken"
    m.set_server("gitea", {"env": ["GITEA_HOST=https://git.example.net"]}, out=said.append,
                 catalogs=[("c0", str(catalog))], allow_given="yes")
    assert m.read_config()[1]["gitea"]["allow_hosts"] == ["git.example.net:443"]


def test_the_cli_takes_allow_given(home):
    for command in ("add", "set"):
        assert m.parser().parse_args([command, "x", "--allow-given"]).allow_given == "yes"
        assert m.parser().parse_args([command, "x", "--no-allow-given"]).allow_given == "no"
        assert m.parser().parse_args([command, "x"]).allow_given is None


# --- a start: nothing released, and the switch of a definition from before -------------------------------------

def test_a_start_says_when_a_targets_server_has_nothing_released(home):
    notes = m.nothing_released_notes({"gitea": gitea_definition()}, ["gitea"])
    assert notes == ["MCP server gitea reaches nothing (--network targets, nothing released): sandbox-ai mcp allow "
                     "gitea --allow-host gitea.example.org:443 while it runs (the address you gave it as GITEA_HOST), "
                     "or sandbox-ai mcp set gitea --allow-host gitea.example.org:443 for every start"]
    assert m.nothing_released_notes({"gitea": gitea_definition(allow_hosts=["a.example.org:443"])}, ["gitea"]) == []
    linked = {**gitea_definition(), "service_link": {"service": "s", "port": 1, "variable": "V", "run": "r"}}
    assert m.nothing_released_notes({"gitea": linked}, ["gitea"]) == []
    bare = m.nothing_released_notes({"k8s": {"image": IMAGE, "network": "targets", "source": "mcp:kubernetes"}},
                                    ["k8s"])
    assert "sandbox-ai mcp set k8s --allow-tcp IP:PORT" in bare[0]


def test_a_definition_from_before_is_offered_the_switch(home):
    old = {"image": IMAGE, "network": "full", "source": "mcp:frida", "env_values": {"FRIDA_DEVICE": "192.168.1.33:27042"},
           "allow_tcp": ["10.0.0.9:22"]}
    m.write_definition("frida", old)
    m.write_definition("g", {"image": IMAGE, "network": "full", "source": "mcp:gitea"})
    assert m.switch_fixes({"frida": old}, ["frida"], own=()) == [], "only a server of your mcp.json is set"
    fixes = m.switch_fixes({"frida": old}, ["frida"])
    assert len(fixes) == 1
    item = fixes[0]
    assert item["id"] == "mcp-network:frida" and item["verdict"] == "offered" and item["needed"]
    assert item["missing"] == ("MCP server frida reaches the whole internet but needs only 192.168.1.33:27042, "
                               "10.0.0.9:22")
    assert item["title"] == "keep it to that (--network targets)"
    assert item["commands"] == [["sandbox-ai", "mcp", "set", "frida", "--network", "targets", "--allow-tcp",
                                 "10.0.0.9:22,192.168.1.33:27042"]]
    unknown = m.switch_fixes({"g": {"image": IMAGE, "network": "full", "source": "mcp:gitea"}}, ["g"])[0]
    assert unknown["verdict"] == "manual", "nothing known to release: offered, never taken (it would reach nothing)"
    assert "sandbox-ai mcp set g --network targets --allow-host NAME:PORT" in unknown["why"]
    for name, definition in (("w", {"image": IMAGE, "network": "full", "source": "mcp:web-fetch"}),
                             ("t", {"image": IMAGE, "network": "targets", "source": "mcp:frida"})):
        assert m.switch_fixes({name: definition}, [name]) == []


def test_the_switch_names_a_name_as_a_host(home):
    old = {"image": IMAGE, "network": "full", "source": "mcp:gitea", "env_values": {"GITEA_HOST": "https://g.example.org"}}
    m.write_definition("gitea", old)
    item = m.switch_fixes({"gitea": old}, ["gitea"])[0]
    assert item["commands"] == [["sandbox-ai", "mcp", "set", "gitea", "--network", "targets", "--allow-host",
                                 "g.example.org:443"]]
    note = m.egress_note("gitea", old)
    assert "sandbox-ai mcp set gitea --network targets --allow-host g.example.org:443" in note, "doctor says it too"


l = m.launcher()


def start_args(**extra):
    found = dict(dry_run=False, fix_plan=False, fix=False, fix_only=[], mcp=["frida"], mcp_service=[], probe=False,
                 mcp_socket_dir=None, project_document=None, tmux_socket_dir=None, helper_of=None, run_id="r1")
    return types.SimpleNamespace(**{**found, **extra})


@pytest.fixture()
def old_frida(home):
    m.write_definition("frida", {"image": IMAGE, "network": "full", "source": "mcp:frida",
                                 "env_values": {"FRIDA_DEVICE": "192.168.1.33:27042"}})
    return home


@pytest.mark.parametrize("terminal, reply, flag, switched", [
    (True, "", False, True), (True, "n", False, False), (False, None, False, False), (False, None, True, True)])
def test_the_start_offers_the_switch(old_frida, capsys, terminal, reply, flag, switched):
    ran = []

    def run(command):
        ran.append(command)
        return 0, []
    a = start_args(fix=flag)
    changed = l.offer_network_switch(a, m, ["frida"], {}, terminal=terminal, read=lambda q: reply, run=run)
    err = capsys.readouterr().err
    assert changed is switched and bool(ran) is switched
    if switched:
        assert ran == [["sandbox-ai", "mcp", "set", "frida", "--network", "targets", "--allow-tcp",
                        "192.168.1.33:27042"]]
    else:
        assert "sandbox-ai mcp set frida --network targets --allow-tcp 192.168.1.33:27042 keeps it to that" in err
    assert "MCP server frida reaches the whole internet but needs only 192.168.1.33:27042" in err


def test_fix_never_takes_a_switch_whose_target_is_unknown_and_the_plan_lists_it(home, capsys):
    m.write_definition("frida", {"image": IMAGE, "network": "full", "source": "mcp:frida"})
    ran = []
    assert l.offer_network_switch(start_args(fix=True), m, ["frida"], {}, terminal=True,
                                  run=lambda command: ran.append(command) or (0, [])) is False
    assert ran == [] and "its target is not known here" in capsys.readouterr().err
    for args in (start_args(dry_run=True), start_args(fix_plan=True), start_args(mcp_socket_dir="/x")):
        assert l.offer_network_switch(args, m, ["frida"], {}, terminal=True, read=lambda q: pytest.fail("asked")) \
            is False
    plan = l.FIXES.plan_json(l.mcp_switch_fixes(start_args()), "medium", "all")
    assert [item["id"] for item in plan["fixes"]] == ["mcp-network:frida"] and plan["fixes"][0]["verdict"] == "manual"


def test_fix_only_takes_the_switch_it_names_and_a_linked_server_is_left(old_frida):
    ran = []
    assert l.offer_network_switch(start_args(fix_only=["mcp-network:frida"]), m, ["frida"], {}, terminal=False,
                                  run=lambda command: ran.append(command) or (0, [])) is True
    linked = start_args(mcp_service=["frida:FRIDA_ADB_SERVER=android-emulator:5039"])
    assert l.mcp_switch_fixes(linked) == [], "linked: targets for its start already"


def test_the_switch_end_to_end_through_mcp_set(old_frida):
    """The command the offer runs, through ./sandbox-ai: the definition switched, its target released."""
    env = {**os.environ}
    done = subprocess.run([str(ROOT / "sandbox-ai"), "mcp", "set", "frida", "--network", "targets", "--allow-tcp",
                           "192.168.1.33:27042"], capture_output=True, text=True, env=env, timeout=120)
    assert done.returncode == 0, done.stderr
    definition = m.read_config()[1]["frida"]
    assert definition["network"] == "targets" and definition["allow_tcp"] == ["192.168.1.33:27042"]


def test_doctor_names_the_same_command(old_frida):
    doctor = load("sandbox_doctor_given_test", "doctor.py")
    status, _title, detail, hint = doctor.check_mcp_network(servers=m.server_list(), problem="")
    assert status == "warn" and "frida: egress-all" in detail
    assert "sandbox-ai mcp set frida --network targets --allow-tcp 192.168.1.33:27042" in hint


def test_a_reader_takes_an_entry_with_the_key_and_an_older_one_reads_network_full(home):
    """The catalog's reader (the same well_formed as sandbox-ai 0.2.22's: unknown keys are left) keeps the entry; with
    --network full given, as an older sandbox-ai adds it, the definition is the one it always was. The MCP repo's
    make_catalog.py --check --sandbox-ai runs an older checkout's reader on the real catalog."""
    entry = {"id": "mcp:gitea", "name": "gitea", "kind": "oci", "image": "ghcr.io/x/gitea", "digest": "sha256:" + "a" * 64,
             "network": "full", "env": [], "mounts": [], "targets": {"note": "n", "from": URL}}
    catalog = home / "c.json"
    catalog.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [entry]}))
    read = m.read_catalog(str(catalog))
    assert [e["id"] for e in read] == ["mcp:gitea"]
    assert m.definition_from_entry(read[0], network="full")["network"] == "full"
    assert m.definition_from_entry(read[0])["network"] == "targets"
