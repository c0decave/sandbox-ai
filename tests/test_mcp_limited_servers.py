"""A server that runs without what it is made for - frida without a device, onion-search outside Tor - is said so in a
word ("needs a device", "needs Tor"), never as a failure: the user's test run of 2026-12-21 listed both among the
servers to look at, while they started and answered as they are made to.

Where it is said: `mcp list` (its STATUS, --json "needs"), `mcp check` and `mcp selftest` (ok, and the word), the INTRO the
agent reads (its server's line), the start's line for the server. A device given (its variable: the definition's,
--mcp-env, the environment, a link to a service of the start) or Tor in front, and nothing is said."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_mcp_robust import DIGEST, define, isolated, m  # noqa: E402,F401 - (the fixture)

ROOT = Path(__file__).resolve().parents[1]
FRIDA = {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-frida@{DIGEST}", "network": "targets", "source": "mcp:frida",
         "env": [], "env_optional": ["FRIDA_DEVICE", "FRIDA_ADB_SERVER", "FRIDA_WRITE"]}
ONION = {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-onion-search@{DIGEST}", "network": "full",
         "source": "mcp:onion-search", "env": []}
OTHER = {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-time@{DIGEST}", "network": "none", "source": "mcp:time", "env": []}


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("change, given, environ, needs", [
    ({}, (), {}, "a device"),
    ({"env_values": {"FRIDA_DEVICE": "192.0.2.33:27042"}}, (), {}, None),
    ({"env_secrets": {"FRIDA_ADB_SERVER": "ADB"}}, (), {}, None),
    ({}, ("FRIDA_DEVICE",), {}, None),
    ({}, (), {"FRIDA_ADB_SERVER": "192.0.2.10:5037"}, None),
    ({}, (), {"FRIDA_WRITE": "1"}, "a device"),
    ({"service_link": {"service": "emu", "port": 5037, "variable": "FRIDA_ADB_SERVER", "run": "r"}}, (), {}, None),
])
def test_frida_needs_a_device_until_one_is_given(change, given, environ, needs):
    assert m.server_needs({**FRIDA, **change}, given=given, environ=environ) == needs


def test_onion_search_needs_tor_unless_it_runs_behind_tor_and_other_servers_need_nothing():
    assert m.server_needs(ONION, behind=None) == "Tor"
    assert m.server_needs(ONION, behind="wireguard") == "Tor"
    assert m.server_needs(ONION, behind="tor") is None
    assert m.server_needs(OTHER) is None and m.server_needs({**OTHER, "source": None}) is None


def stand_ins(monkeypatch):
    monkeypatch.setattr(m, "image_present", lambda image, run=None: True)
    monkeypatch.setattr(m, "below_recommended", lambda d: {})
    monkeypatch.setattr(m, "ensure_running", lambda name, a, vpn=None: "started")
    monkeypatch.setattr(m, "stop", lambda name, timeout=30: 0)
    monkeypatch.setattr(m, "handshake", lambda sock, timeout, popen=None, calls=(): (["device_status"], None))
    monkeypatch.setattr(m.egress_module(), "prerequisite_problem", lambda engine: None)


def test_selftest_and_check_say_it_in_a_word_and_count_it_ok(isolated, monkeypatch, capsys):
    define({"frida": FRIDA, "onion-search": ONION, "time": OTHER})
    stand_ins(monkeypatch)
    assert m.cli(["selftest", "--json"]) == 0, "by design: not a failure"
    rows = {row["name"]: row for row in json.loads(capsys.readouterr().out)}
    assert rows["frida"]["ok"] is True and rows["frida"]["needs"] == "a device"
    assert rows["onion-search"]["ok"] is True and rows["onion-search"]["needs"] == "Tor"
    assert "needs" not in rows["time"]
    assert m.cli(["selftest", "frida"]) == 0
    assert "frida: ok - 1 tool, " in capsys.readouterr().out and "- needs a device" in m.selftest_line(rows["frida"])
    rows = m.check_servers(["frida", "onion-search", "time"], out=lambda text: None)
    found = {row["server"]: row for row in rows}
    assert found["frida"]["result"] == "ok" and found["frida"]["needs"] == "a device"
    assert m.check_line(found["onion-search"]).endswith("- needs Tor") and "needs" not in m.check_line(found["time"])


def test_mcp_list_says_it_in_its_status_and_its_json(isolated, monkeypatch, capsys):
    define({"frida": FRIDA, "onion-search": ONION, "time": OTHER,
            "frida-lab": {**FRIDA, "env_optional": ["FRIDA_ADB_SERVER"],
                          "env_values": {"FRIDA_DEVICE": "192.0.2.33:27042"}}})
    monkeypatch.delenv("FRIDA_DEVICE", raising=False)
    monkeypatch.delenv("FRIDA_ADB_SERVER", raising=False)
    assert m.cli(["list", "--json"]) == 0
    listed = {entry["name"]: entry for entry in json.loads(capsys.readouterr().out)}
    assert listed["frida"]["needs"] == "a device" and listed["onion-search"]["needs"] == "Tor"
    assert listed["frida-lab"]["needs"] is None and listed["time"]["needs"] is None
    assert m.cli(["list"]) == 0
    lines = {line.split()[0]: line for line in capsys.readouterr().out.splitlines() if line.strip()}
    assert "stopped (needs a device)" in lines["frida"] and "stopped (needs Tor)" in lines["onion-search"]
    assert "needs" not in lines["frida-lab"] and "needs" not in lines["time"]


def test_the_intro_names_what_a_server_needs_in_its_line():
    intro = load("intro_limited_test", "intro.py")
    text = intro.text({"version": 1, "agent": "claude", "folders": [], "mcp": [
        {"name": "frida", "needs": "a device"}, {"name": "onion-search", "needs": "Tor"}, {"name": "time"}]})
    lines = text.splitlines()
    assert "- frida (needs a device)" in lines and "- onion-search (needs Tor)" in lines and "- time" in lines


def test_the_intro_of_a_start_has_it_from_the_definitions(isolated, monkeypatch, tmp_path):
    define({"frida": FRIDA, "onion-search": ONION, "time": OTHER})
    s = load("agent_sandbox_limited_test", "agent_sandbox.py")
    intro = load("intro_limited_start_test", "intro.py")
    monkeypatch.delenv("FRIDA_DEVICE", raising=False)
    monkeypatch.delenv("FRIDA_ADB_SERVER", raising=False)
    a = s.parse_args(["claude", "--workspace", str(tmp_path), "--mcp", "frida", "--mcp", "onion-search", "--mcp", "time"])
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)
    items = {item["name"]: item for item in intro.resources(a, s)["mcp"]}
    assert items["frida"].get("needs") == "a device" and items["onion-search"].get("needs") == "Tor"
    assert "needs" not in items["time"]
    given = s.parse_args(["claude", "--workspace", str(tmp_path), "--mcp", "frida",
                          "--mcp-env", "frida:FRIDA_DEVICE=192.0.2.33:27042"])
    assert "needs" not in intro.resources(given, s)["mcp"][0]


def test_e2e_mcp_list_through_sandbox_ai_says_what_frida_and_onion_search_need(tmp_path):
    """Through ./sandbox-ai (tests/live_fakes.py's user): both added from a catalog as the test run had them, listed
    with the word; frida given its device is listed as it is."""
    from live_fakes import Host
    host = Host(tmp_path / "h")
    entries = [{"id": "mcp:frida", "name": "frida", "title": "frida", "kind": "oci",
                "image": "ghcr.io/c0decave/sandbox-ai-mcp-frida", "digest": DIGEST, "network": "full",
                "env": [{"name": name, "description": "d", "secret": False, "required": False}
                        for name in ("FRIDA_DEVICE", "FRIDA_ADB_SERVER")]},
               {"id": "mcp:onion-search", "name": "onion-search", "title": "onion", "kind": "oci",
                "image": "ghcr.io/c0decave/sandbox-ai-mcp-onion-search", "digest": DIGEST, "network": "full"}]
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": entries}))
    for name, extra in (("frida", []), ("onion-search", []), ("frida", ["--as", "frida-lab", "--env",
                                                                       "FRIDA_DEVICE=192.0.2.33:27042"])):
        added = host.run("mcp", "add", name, "--catalog", str(catalog), "--no-pull", "--unsigned", *extra,
                         timeout=120)
        assert added.returncode == 0, added.stderr[-2000:]
    listed = host.run("mcp", "list", "--json", timeout=120)
    assert listed.returncode == 0, listed.stderr[-2000:]
    needs = {entry["name"]: entry["needs"] for entry in json.loads(listed.stdout)}
    assert {name: needs.get(name, "-") for name in ("frida", "onion-search", "frida-lab")} == \
        {"frida": "a device", "onion-search": "Tor", "frida-lab": None}, needs
    assert not any(value for name, value in needs.items() if name not in ("frida", "onion-search")), needs
    text = host.run("mcp", "list", timeout=120).stdout
    lines = {line.split()[0]: line for line in text.splitlines() if line.strip()}
    assert "(needs a device)" in lines["frida"] and "(needs Tor)" in lines["onion-search"]
    assert "needs" not in lines["frida-lab"] and "FAILED" not in text
