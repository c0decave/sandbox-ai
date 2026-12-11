"""What the Network allowances window works out of its rows (allowances_next): which row sandbox-ai keep offers, and
which option names a row its start opened - taken out as exactly that value, in any way it is written."""
import pytest

from sandbox_ai_app import allowances_next as N
from sandbox_ai_app import approvals_sections as sections


class Launcher:
    SHORT_OPTIONS = {"--allow-host": "-A", "--allow-tcp": "-t", "--allow": "-a", "--allow-pypi": "-y"}
    OPTION_ALIASES = {"--allow-net": "--allow"}


L = Launcher()


def test_a_value_is_taken_out_as_it_is_written():
    drop = lambda options, option, value: N.drop_value(options, option, value, L)  # noqa: E731
    assert drop(["--allow-host", "a.example", "--cpus", "2"], "--allow-host", "a.example") == (["--cpus", "2"], True)
    assert drop(["--allow-host=a.example", "--gui"], "--allow-host", "A.example") == (["--gui"], True)  # (names: any case)
    assert drop(["-A", "a.example", "-A", "b.example"], "--allow-host", "a.example") == (["-A", "b.example"], True)
    assert drop(["--allow-net", "10.0.0.0/8"], "--allow", "10.0.0.0/8") == ([], True)  # (its older name)
    assert drop(["--allow-pypi", "--gui"], "--allow-pypi", None) == (["--gui"], True)
    assert drop(["-y", "--gui"], "--allow-pypi", None) == (["--gui"], True)


def test_a_list_value_loses_only_that_value_and_the_rest_stays_where_it_is():
    options = ["--gui", "--allow-host", "a.example,b.example,c.example", "--cpus", "2"]
    assert N.drop_value(options, "--allow-host", "b.example", L) == (
        ["--gui", "--allow-host", "a.example,c.example", "--cpus", "2"], True)
    assert N.drop_value(["--allow-host=a.example,b.example"], "--allow-host", "a.example", L) == (
        ["--allow-host=b.example"], True)
    assert N.drop_value(["--allow-host", "a.example b.example"], "--allow-host", "b.example", L) == (
        ["--allow-host", "a.example"], True)


def test_what_is_not_there_is_not_touched_and_what_follows_the_double_dash_is_not_read():
    options = ["--allow-host", "a.example", "--", "--allow-host", "b.example"]
    assert N.drop_value(options, "--allow-host", "b.example", L) == (options, False)
    assert N.drop_value(options, "--allow-host", "zzz.example", L) == (options, False)
    assert N.drop_value(["--allow-tcp", "192.0.2.4:22"], "--allow-host", "192.0.2.4:22", L)[1] is False
    assert N.drop_value(["--allow-host"], "--allow-host", "a.example", L) == (["--allow-host"], False)  # (no value)


def test_every_started_row_names_the_option_that_opened_it():
    rows = {"https": ("registry.example.org", [("--allow-host", "registry.example.org"),
                                               ("--allow-shared-wildcard", "registry.example.org"),
                                               ("--allow-domain", "registry.example.org")]),
            "tcp": ("192.0.2.5:22", [("--allow-tcp", "192.0.2.5:22")]),
            "network": ("10.0.0.0/8", [("--allow", "10.0.0.0/8")]),
            "host-port": ("3000", [("--allow-host-port", "3000")]),
            "preset": ("--allow-pypi", [("--allow-pypi", None)]),
            "everything": ("--egress-all-allow", [("--egress-all-allow", None)])}
    for kind, (what, expected) in rows.items():
        assert N.alternatives({"kind": kind, "what": what}) == expected, kind
    assert N.alternatives({"kind": "wildcard", "what": "*.start.example"})[-1] == ("--allow-domain", "start.example")
    assert N.alternatives({"kind": "dns", "what": "1.1.1.1, 8.8.8.8"}) == [
        ("--dns", None), ("--nameserver", "1.1.1.1"), ("--nameserver", "8.8.8.8")]
    assert N.alternatives({"kind": "preset", "what": "opencode"}) == []  # (the provider's: no option of its own)
    assert N.alternatives({"kind": "nothing", "what": "--offline"}) == []  # (no allowance: taking it out opens the network)


def test_removals_finds_the_first_option_that_is_there_in_any_form():
    reach = {"kind": "https", "what": "registry.example.org"}
    assert N.removals(reach, ["--cpus", "2", "-A", "registry.example.org"], L) == [("--allow-host", "registry.example.org")]
    assert N.removals(reach, ["--allow-domain", "registry.example.org"], L) == [("--allow-domain", "registry.example.org")]
    assert N.removals(reach, ["--allow-host", "other.example"], L) == []
    dns = {"kind": "dns", "what": "1.1.1.1, 8.8.8.8"}
    assert N.removals(dns, ["--dns", "--nameserver", "8.8.8.8"], L) == [("--dns", None), ("--nameserver", "8.8.8.8")]


def test_the_drop_option_spec_is_the_launchers_without_dashes_trouble():
    assert N.spec_of("--allow-tcp", "192.0.2.5:22") == "allow-tcp=192.0.2.5:22"
    assert N.spec_of("--allow-pypi", None) == "allow-pypi"


# -- keep --

ROWS = sections.allowed_rows({
    "https": [{"address": "192.0.2.10", "names": ["pypi.org"]}, {"address": "203.0.113.9", "names": []}],
    "tcp": [{"address": "192.0.2.4", "port": 22, "names": []}, {"address": "2001:db8::1", "port": 8443, "names": []}],
    "all_ports": ["198.51.100.0/24"], "dns": ["9.9.9.9"], "host_ports": [3000], "host_wildcards": ["*.example.org"],
    "added_wildcards": ["*.example.org"], "by_name": [{"address": "192.0.2.77", "port": 8443, "names": ["pypi.org"]}],
    "git": [{"url": "https://git.example.org", "user": "me"}], "api_keys": [{"name": "KEY", "host": "api.example.org"}],
    "variables": [{"name": "TOKEN_VAR", "secret": "s1"}]})


def row(destination):
    def walk(rows):
        for found in rows:
            if found.get("destination") == destination:
                return found
            inner = walk(found.get("children") or [])
            if inner:
                return inner
    return walk(ROWS)


def test_each_kind_of_row_is_looked_up_by_its_kind_and_value():
    assert N.keep_key(row("pypi.org")) == ("host", "pypi.org")
    assert N.keep_key(row("203.0.113.9")) == ("address", "203.0.113.9:443")
    assert N.keep_key(row("192.0.2.4:22")) == ("address", "192.0.2.4:22")
    assert N.keep_key(row("[2001:db8::1]:8443")) == ("address", "[2001:db8::1]:8443")
    assert N.keep_key(row("198.51.100.0/24")) == ("network", "198.51.100.0/24")
    assert N.keep_key(row("9.9.9.9")) == ("dns", "9.9.9.9")
    assert N.keep_key(row("127.0.0.1:3000")) == ("host-port", "3000")
    assert N.keep_key(row("*.example.org")) == ("wildcard", "*.example.org")
    for secret in ("https://git.example.org", "api.example.org", "TOKEN_VAR", "192.0.2.77:8443"):
        assert N.keep_key(row(secret)) is None, secret


def item(kind, value, offered=True, why=None, option=None):
    return {"id": f"{kind}:{value}", "kind": kind, "value": value, "source": "net allow", "scope": None,
            "option": option or ["--x", value], "ticked": offered, "offered": offered, "why": why, "session": False}


def test_the_rows_with_an_offered_item_are_wanted_and_the_others_are_left_out_with_why():
    listing = {"items": [item("host", "pypi.org"), item("dns", "real DNS", option=["--dns"]),
                         item("wildcard", "*.example.org", offered=False, why="the policy forbids it")]}
    wanted, left = N.keep_match([row("pypi.org"), row("9.9.9.9"), row("*.example.org"), row("198.51.100.0/24"),
                                 row("TOKEN_VAR"), row("https://git.example.org"), row("192.0.2.77:8443")], listing)
    assert [(r["destination"], i["id"]) for r, i in wanted] == [("pypi.org", "host:pypi.org"),
                                                               ("9.9.9.9", "dns:real DNS")]
    why = {r["destination"]: text for r, text in left}
    assert why["*.example.org"] == "the policy forbids it"
    assert "has it already" in why["198.51.100.0/24"]
    assert "secrets never go into a project file" in why["TOKEN_VAR"]
    assert "token never goes into a project file" in why["https://git.example.org"]
    assert "Passed by name" in why["192.0.2.77:8443"]


def test_an_item_is_wanted_once_however_many_rows_stand_for_it():
    listing = {"items": [item("dns", "real DNS", option=["--dns"])]}
    rows = sections.allowed_rows({"dns": ["1.1.1.1", "8.8.8.8"]})
    wanted, left = N.keep_match(rows, listing)
    assert len(wanted) == 1 and left == []
