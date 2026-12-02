"""The DNS blocklists in the web interface: one fixed command per request (sandbox-ai dns-lists ... --json), what a body
may carry, the confirmation of an exception, the default's check, and the page."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "sandbox" / "web"
spec = importlib.util.spec_from_file_location("test_web_for_dns_lists", ROOT / "tests" / "test_web.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
w = T.w

CATALOG = {"categories": [{"id": "security", "title": "Security", "title_de": "Sicherheit", "lists": [
    {"id": "hagezi-pro", "name": "HaGeZi Pro", "enabled": True}]}], "enabled": ["hagezi-pro"], "exclusive": {}}
STATUS = {"enabled": ["hagezi-pro"], "lists": [{"id": "hagezi-pro", "synced": True, "entries": 5}], "problems": []}


@pytest.fixture
def logged_in(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setattr(w, "SCRYPT", T.FAST)
    secret = T.add_user()
    runner = T.FakeRunner({
        ("dns-lists", "catalog"): (0, json.dumps(CATALOG), ""), ("dns-lists", "status"): (0, json.dumps(STATUS), ""),
        ("dns-lists", "list"): (0, json.dumps([{"project": None, "domain": "x.example.com"}]), ""),
        ("dns-lists", "enable"): (0, json.dumps({"enabled": ["hagezi-pro"], "replaced": []}), ""),
        ("dns-lists", "disable"): (0, json.dumps({"enabled": []}), ""),
        ("dns-lists", "sync"): (1, json.dumps({"synced": [], "failed": [{"id": "x", "error": "HTTP 404"}]}), ""),
        ("dns-lists", "hits"): (0, json.dumps({"hits": [], "summary": {"total": 0}}), ""),
        ("dns-lists", "allow"): (0, "allowed\n", ""), ("dns-lists", "forget"): (0, "forgot\n", ""),
        ("dns-lists", "mute"): (0, "muted\n", ""), ("dns-lists", "unmute"): (0, "unmuted\n", ""),
        ("defaults", "set"): (0, "", "")})
    svc = T.service(runner)
    _, headers, body = T.login(svc, secret)
    ok = {**T.HEADERS, "Cookie": T.cookie_of(headers), "X-CSRF-Token": body["csrf"]}

    def call(method, path, data=None):
        status, _, out = svc.handle(method, path, ok, json.dumps(data).encode() if data is not None else b"",
                                    "192.0.2.1")
        return status, json.loads(out)
    call.runner = runner
    return call


def last(call):
    return call.runner.calls[-1][1]


def test_the_page_data_is_the_catalog_the_status_and_the_exceptions(logged_in):
    status, out = logged_in("GET", "/api/hosts/ct1/dns-lists")
    assert status == 200 and out["catalog"] == CATALOG and out["status"] == STATUS
    assert out["exceptions"][0]["domain"] == "x.example.com"
    assert [c[1] for c in logged_in.runner.calls[-3:]] == [["dns-lists", "catalog", "--json"],
                                                           ["dns-lists", "status", "--json"],
                                                           ["dns-lists", "list", "--all", "--json"]]


def test_ticking_loading_and_the_hits_are_fixed_commands_and_a_bad_body_reaches_no_host(logged_in):
    assert logged_in("POST", "/api/hosts/ct1/dns-lists/enable", {"ids": ["hagezi-pro", "oisd-big"]})[0] == 200
    assert last(logged_in) == ["dns-lists", "enable", "hagezi-pro", "oisd-big", "--json"]
    assert logged_in("POST", "/api/hosts/ct1/dns-lists/enable", {"recommended": True})[0] == 200
    assert last(logged_in) == ["dns-lists", "enable", "--recommended", "--json"]
    assert logged_in("POST", "/api/hosts/ct1/dns-lists/disable", {"all": True})[0] == 200
    assert last(logged_in) == ["dns-lists", "disable", "--all", "--json"]
    status, out = logged_in("POST", "/api/hosts/ct1/dns-lists/sync", {})
    assert status == 200 and out["failed"][0]["error"] == "HTTP 404" and last(logged_in) == ["dns-lists", "sync", "--json"]
    assert logged_in("POST", "/api/hosts/ct1/dns-lists/sync", {"ids": ["hagezi-pro"]})[0] == 200
    assert last(logged_in) == ["dns-lists", "sync", "hagezi-pro", "--json"]
    assert logged_in("POST", "/api/hosts/ct1/dns-lists/mute", {"ids": ["hagezi-pro"], "muted": False})[0] == 200
    assert last(logged_in) == ["dns-lists", "unmute", "hagezi-pro"]
    assert logged_in("GET", "/api/hosts/ct1/dns-lists/hits/claude-1")[0] == 200
    assert last(logged_in) == ["dns-lists", "hits", "claude-1", "--json"]
    calls = len(logged_in.runner.calls)
    for bad in ({"ids": ["--json"]}, {"ids": []}, {"ids": "x"}, {"ids": ["A B"]}, {}):
        assert logged_in("POST", "/api/hosts/ct1/dns-lists/enable", bad)[0] == 400
    assert logged_in("GET", "/api/hosts/ct1/dns-lists/hits/--all")[0] == 400
    assert logged_in("GET", "/api/hosts/ct1/dns-lists/hits/a%20b")[0] == 400
    assert len(logged_in.runner.calls) == calls


def test_an_exception_is_confirmed_and_only_a_domain_name_or_an_absolute_folder_is_taken(logged_in):
    body = {"names": ["Ads.Example.com"], "everywhere": True}
    status, out = logged_in("POST", "/api/hosts/ct1/dns-lists/allow", body)
    assert status == 409 or status == 400 or "confirm" in json.dumps(out), out
    calls = len(logged_in.runner.calls)
    assert logged_in("POST", "/api/hosts/ct1/dns-lists/allow", {**body, "confirm": True})[0] == 200
    assert last(logged_in) == ["dns-lists", "allow", "ads.example.com", "--everywhere"]
    assert logged_in("POST", "/api/hosts/ct1/dns-lists/allow", {"names": ["x.example.com"], "project": "/srv/app",
                                                                 "confirm": True})[0] == 200
    assert last(logged_in) == ["dns-lists", "allow", "x.example.com", "--project", "/srv/app"]
    for bad in ({"names": ["--everywhere"]}, {"names": ["a b.com"]}, {"names": []}, {"names": ["x.example.com"],
                                                                                    "project": "relative"}):
        assert logged_in("POST", "/api/hosts/ct1/dns-lists/allow", {**bad, "confirm": True})[0] == 400
    assert logged_in("POST", "/api/hosts/ct1/dns-lists/forget", {"names": ["x.example.com"], "everywhere": True})[0] == 200
    assert last(logged_in) == ["dns-lists", "forget", "x.example.com", "--everywhere"]
    assert len(logged_in.runner.calls) == calls + 3


def test_the_default_dns_lists_is_false_or_a_list_of_ids_and_switching_them_off_is_confirmed(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "dns_lists", "value": ["bad id"]})
    assert status == 400
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "dns_lists", "value": ["hagezi-pro"], "confirm": True})
    assert status == 200, out
    assert last(logged_in) == ["defaults", "set", "dns_lists", '["hagezi-pro"]']


def test_the_page_ticks_with_radio_buttons_for_an_exclusive_group_and_never_uses_innerhtml():
    script = (WEB / "app.js").read_text()
    assert '["dns-lists", N_("DNS blocklists")]' in script
    page = script.split('pages["dns-lists"] = ')[1].split("pages.reviews")[0].split("// The workspace review")[0]
    assert 'hostPath("/dns-lists", host)' in page and '"radio"' in page and '"checkbox"' in page
    assert "/dns-lists/enable" in page and "/dns-lists/sync" in page and "/dns-lists/allow" in page
    assert ".innerHTML" not in page and "confirm(" not in page
