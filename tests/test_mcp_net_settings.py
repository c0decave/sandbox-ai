"""The settings of an egress-all MCP server's way out (0.2.81): your default for where it may go (mcp_egress_default:
session - the default, as in 0.2.80 - or internet, as before), the TLS name check (mcp_tls_check, off by default), and
each server's own choice (--network session keeps it to its session whatever the default says; --tls-check on|off).
Through the real commands: sandbox-ai defaults, mcp add/set (definitions), the labels and notes people read, and the
guard's config. The relay and the gate: tests/test_mcp_tls_check*.py."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("sandbox_mcp_net_settings_test", "mcp.py")
d = load("sandbox_defaults_net_settings_test", "defaults_cmd.py")
launcher = m.launcher()
eg = m.egress_module()
DIGEST = "sha256:" + "a" * 64
IMAGE = f"ghcr.io/x/web@{DIGEST}"
ENTRY = {"name": "web", "kind": "oci", "image": "ghcr.io/x/web", "digest": DIGEST, "network": "full"}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "rt"))
    return tmp_path / "config/sandbox-ai/defaults.json"


def run(*args):
    lines = []
    return d.cli(list(args), out=lines.append), lines


# --- the defaults ---------------------------------------------------------------------------------------------------

def test_the_values_are_the_same_everywhere():
    assert launcher.MCP_EGRESS_DEFAULTS == eg.EGRESS_DEFAULTS == ("session", "internet")
    assert eg.DEFAULT_EGRESS == "session" == launcher.MCP_EGRESS_DEFAULTS[0]
    assert {"mcp_egress_default", "mcp_tls_check"} <= launcher.DEFAULTS_KEYS
    status, lines = run("show", "--json")
    shown = json.loads(lines[0])
    assert shown["mcp_egress_default"] == ["session", "internet"] and "mcp_tls_check" in shown["keys"]


def test_the_default_is_set_through_the_command_and_read_by_the_guard(home):
    assert eg.settings() == {"egress": "session", "tls_check": False}, "no file: 0.2.80's behaviour"
    assert run("set", "mcp_egress_default", "internet")[0] == 0
    assert run("set", "mcp_tls_check", "true")[0] == 0
    assert json.loads(home.read_text()) == {"version": 1, "mcp_egress_default": "internet", "mcp_tls_check": True}
    assert eg.settings() == {"egress": "internet", "tls_check": True}, "the next connection reads it: no restart"
    assert run("unset", "mcp_egress_default")[0] == 0 and eg.settings()["egress"] == "session"


def test_internet_is_said_with_a_warning_and_never_refused():
    status, lines = run("set", "mcp_egress_default", "internet")
    assert status == 0 and any("WARNING" in line and "whole public internet" in line for line in lines)
    assert "running servers follow at their next connection" in "\n".join(lines)
    assert not any("WARNING" in line for line in run("set", "mcp_egress_default", "session")[1])


def test_the_words_on_and_off_are_taken_for_the_check(home):
    run("set", "mcp_tls_check", "on")
    assert json.loads(home.read_text())["mcp_tls_check"] is True
    run("set", "mcp_tls_check", "off")
    assert json.loads(home.read_text())["mcp_tls_check"] is False


@pytest.mark.parametrize("key, value, why", [("mcp_egress_default", "everything", "mcp_egress_default is one of"),
                                              ("mcp_egress_default", "true", "mcp_egress_default is one of"),
                                              ("mcp_tls_check", "maybe", "mcp_tls_check is true or false"),
                                              ("mcp_tls_check", "1", "mcp_tls_check is true or false")])
def test_a_wrong_value_is_refused_before_the_file_is_replaced(home, key, value, why):
    with pytest.raises(ValueError, match=why):
        run("set", key, value)
    assert not home.exists()


def test_the_real_command_sets_it(tmp_path):
    env = {"HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path / "c"), "PATH": "/usr/bin:/bin"}
    done = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/main.py"), "defaults", "set", "mcp_egress_default",
                           "internet"], env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and "WARNING" in done.stdout, done.stderr


# --- a server's own choices ---------------------------------------------------------------------------------------------

def definition(**options):
    return m.definition_from_entry(ENTRY, **options)


def test_egress_all_follows_the_default_and_session_is_its_explicit_form():
    assert "scope" not in definition() and "tls_check" not in definition()
    kept = definition(network="session")
    assert kept["network"] == "full" and kept["scope"] == "session"
    assert m.validated_image(kept, "t")["scope"] == "session"
    assert definition(network="egress-all", tls_check=True)["tls_check"] is True
    assert definition(tls_check=False)["tls_check"] is False
    assert "scope" not in definition(network="internet") and definition(network="internet")["network"] == "internet"


def test_the_choices_are_for_servers_of_the_network_egress_all_only():
    for network in ("internet", "lan", "none"):
        with pytest.raises(ValueError, match="--tls-check is for a server of the network egress-all"):
            definition(network=network, tls_check=True)
    for bad in ({"scope": "internet"}, {"scope": "session", "network": "internet"}, {"tls_check": "yes"},
                {"tls_check": True, "network": "lan"}):
        with pytest.raises(ValueError):
            m.validated_image({"image": IMAGE, "network": "full", **bad}, "t")


def test_mcp_set_changes_them_and_back(tmp_path):
    base = {"image": IMAGE, "network": "full"}
    path = tmp_path / "config/sandbox-ai/mcp.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"web": base}))

    def set_(**changes):
        return m.set_definition("web", changes, entry=ENTRY)[1]
    assert set_(network="session")["scope"] == "session"
    assert "scope" not in set_(network="egress-all"), "back to following your default"
    assert set_(tls_check=True)["tls_check"] is True and set_(tls_check=False)["tls_check"] is False
    assert "tls_check" not in set_(tls_check=None), "default: your mcp_tls_check again"
    assert "scope" not in set_(network="internet") and "tls_check" not in set_(network="internet")
    with pytest.raises(ValueError, match="--tls-check is for a server of the network egress-all"):
        m.set_definition("web", {"network": "internet", "tls_check": True}, entry=ENTRY)


def test_the_options_of_mcp_set_and_add_name_them():
    helped = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/main.py"), "mcp", "set", "--help"],
                            capture_output=True, text=True, timeout=120).stdout
    assert "--tls-check on|off|default" in helped and "session" in helped and "mcp_egress_default" in helped
    helped = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/main.py"), "mcp", "add", "--help"],
                            capture_output=True, text=True, timeout=120).stdout
    assert "--tls-check on|off|default" in helped
    assert max(len(line) for line in helped.splitlines()) <= 100


def test_set_changes_reads_the_words():
    import types
    a = types.SimpleNamespace(**{key: None for key in m.LIMIT_KEYS}, network="session", tls_check="on", mount=None,
                              no_mounts=False, env=None, no_env=False, vpn=None, no_vpn=False, tool_timeout=None,
                              recommended=False, allow_private=None, allow_tcp=None, allow_host=None, no_allow=False)
    assert m.set_changes(a)["tls_check"] is True and m.set_changes(a)["network"] == "session"
    a.tls_check = "default"
    assert m.set_changes(a)["tls_check"] is None
    a.tls_check, a.network = "off", None
    assert m.set_changes(a) == {"tls_check": False}


# --- what people read -----------------------------------------------------------------------------------------------------

def test_the_label_the_note_and_the_message_say_where_it_goes_now(monkeypatch):
    plain, kept = {"image": IMAGE, "network": "full"}, {"image": IMAGE, "network": "full", "scope": "session"}
    monkeypatch.setattr(m, "egress_settings", lambda: {"egress": "session", "tls_check": False})
    assert m.network_label(plain) == "egress-all (what its session may reach, asks for the rest)"
    assert m.egress_note("web", plain) is None or "whole public internet" not in m.egress_note("web", plain)
    monkeypatch.setattr(m, "egress_settings", lambda: {"egress": "internet", "tls_check": True})
    assert "the whole internet" in m.network_label(plain) and "TLS name check" not in m.network_label(plain)
    assert "whole public internet" in m.egress_note("web", plain) and "--network session" in m.egress_note("web", plain)
    said = m.network_said("web", plain, given="full")
    assert "WARNING" in said[0] and "mcp_egress_default internet" in said[0]
    assert m.network_label(kept).startswith("session (what its session may reach") and "TLS name check" in m.network_label(kept)
    assert not any("WARNING" in line for line in m.network_said("web", kept, given="session"))
    assert "whole public internet" not in (m.egress_note("web", kept) or "")
    assert m.egress_goes_to_internet(plain) and not m.egress_goes_to_internet(kept)
    assert m.tls_check_on(kept) and not m.tls_check_on({**kept, "tls_check": False}) and not m.tls_check_on(plain)
    assert m.tls_check_on({**kept, "tls_check": True}) and not m.tls_check_on({"image": IMAGE, "network": "lan"})
    # behind a VPN no relay runs (no stub there: only what you release): never shown as checked (review 0.2.81 a)
    assert not m.tls_check_on({**kept, "tls_check": True, "vpn": "home"})
    assert "TLS name check" not in m.network_label({**kept, "vpn": "home"})


def test_a_definitions_choices_reach_the_guard_and_the_default_decides_the_rest(monkeypatch):
    session = {"key": "k", "kind": "start"}
    follows = eg.egress_config(m.with_start_session(__import__("types").SimpleNamespace(start_key="k"),
                                                    definition()), session=session)
    kept = eg.egress_config({**definition(network="session"), "session": session}, session=session)
    off = {"egress": "session", "tls_check": False}
    internet, check = {"egress": "internet", "tls_check": False}, {"egress": "session", "tls_check": True}
    assert eg.resolved(follows, off)["kind"] == "session" and eg.resolved(follows, internet)["kind"] == "internet"
    assert eg.resolved(kept, internet)["kind"] == "session", "a server kept to its session stays so"
    assert eg.resolved(follows, check)["tls_check"] is True
    assert eg.resolved(eg.egress_config({**definition(tls_check=False), "session": session}, session=session),
                       check)["tls_check"] is False
