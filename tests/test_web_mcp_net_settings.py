"""The web interface and the way out of egress-all MCP servers (0.2.81): the defaults mcp_egress_default (internet said
with a warning in the answer's "note", never asked: no nanny) and mcp_tls_check, `mcp add` with --network session and
--tls-check, the version gate for an older host, and the page's own parts."""
import json
from pathlib import Path

import test_web as tw
from test_web import logged_in  # noqa: F401  (a fixture)

w = tw.w
APP = (Path(__file__).resolve().parents[1] / "sandbox" / "web" / "app.js").read_text()


def test_the_default_for_egress_all_servers_is_set_at_once_and_internet_is_said(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "mcp_egress_default", "value": "everything"})
    assert status == 400 and "mcp_egress_default is session or internet" in out["error"]
    logged_in.runner.answers[("defaults", "show")] = (0, json.dumps({"values": {}}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "mcp_egress_default", "value": "internet"})
    assert status == 200, out
    assert "whole public internet" in out["note"] and "running ones follow" in out["note"]
    assert logged_in.runner.calls[-1] == ("ct1", ["defaults", "set", "mcp_egress_default", "\"internet\""])
    # already internet, and back to the session's: nothing to say
    logged_in.runner.answers[("defaults", "show")] = (0, json.dumps({"values": {"mcp_egress_default": "internet"}}), "")
    for value in ("internet", None, "session"):
        status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "mcp_egress_default", "value": value})
        assert status == 200 and "note" not in out, (value, out)


def test_the_tls_name_check_is_a_boolean_default_set_at_once(logged_in):
    for bad in ("yes", 1, "on"):
        status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "mcp_tls_check", "value": bad})
        assert status == 400 and "mcp_tls_check is true or false" in out["error"], bad
    for value in (True, False, None):
        logged_in.runner.answers[("defaults", "show")] = (0, json.dumps({"values": {"mcp_tls_check": True}}), "")
        status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "mcp_tls_check", "value": value})
        assert status == 200 and "note" not in out, (value, out)
    assert logged_in.runner.calls[-1] == ("ct1", ["defaults", "unset", "mcp_tls_check"])
    assert {"mcp_egress_default", "mcp_tls_check"} <= set(w.DEFAULT_KEYS)
    assert w.MCP_EGRESS_DEFAULTS == ("session", "internet")


def test_mcp_add_takes_session_and_the_tls_check(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/mcp", {"entry": "web-fetch", "network": "session",
                                                          "tls_check": "on"})
    assert status == 200, out
    args = logged_in.runner.calls[-1][1]
    assert "--network=session" in args and "--tls-check=on" in args and args[-1] == "web-fetch"
    status, out = logged_in("POST", "/api/hosts/ct1/mcp", {"entry": "web-fetch", "tls_check": "sometimes"})
    assert status == 400 and "tls_check is on, off or default" in out["error"]
    status, out = logged_in("POST", "/api/hosts/ct1/mcp", {"entry": "web-fetch", "network": "egress-all"})
    assert status == 200 and "--network=full" in logged_in.runner.calls[-1][1], "egress-all follows the default: no question"


def test_internet_for_one_server_is_still_asked_first_as_the_app_asks(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/mcp", {"entry": "web-fetch", "network": "internet"})
    assert status == 400 and out.get("confirm") == "mcp-internet"


def test_an_older_host_is_told_it_needs_a_newer_sandbox_ai():
    needed = [entry for entry in w.NEWER if entry[0] == w.MCP_NET_SETTINGS_SINCE]
    assert needed and w.MCP_NET_SETTINGS_SINCE == (0, 2, 81)
    test = needed[0][2]
    assert test(["defaults", "set", "mcp_egress_default", "\"internet\""]) and test(["defaults", "unset", "mcp_tls_check"])
    assert test(["mcp", "add", "--network=session", "web-fetch"]) and test(["mcp", "add", "--tls-check=on", "web-fetch"])
    assert not test(["mcp", "add", "--network=full", "web-fetch"]) and not test(["defaults", "set", "mode", "\"high\""])


def test_the_page_offers_the_choices():
    assert 'id: "mcp-tls-check"' in APP and '"mcp_tls_check"' in APP and '"mcp_egress_default"' in APP
    assert '"full", "session", "internet"' in APP and "tls_check: tlsCheck.value" in APP
    assert "r.note" in APP, "what a default loosens is said where it is saved"
