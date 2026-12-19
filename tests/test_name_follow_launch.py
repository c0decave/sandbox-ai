"""The name follows its addresses, the launcher's side: --allow-tcp NAME:PORT (split from the addresses, resolved and
pinned at the start, each address opened on that port, refused addresses left out), config.json's "follow" (which
names the human gave by name: those may point into a private network) and the start's reach (net show)."""
import argparse
import importlib.util
import ipaddress
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("launcher_name_follow_launch", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)


def start(*argv):
    return s.parse_args(["claude", *argv])


def resolver(answers):
    def resolve(names):
        failed = {n: {"error": "no_name", "text": "no such name"} for n in names if n not in answers}
        if failed:
            raise s.Unresolved({n: answers[n] for n in names if n in answers}, failed, "on this host")
        return {n: list(answers[n]) for n in names}
    return resolve


def test_a_name_with_a_port_is_taken_apart_from_the_addresses():
    a = start("--allow-tcp", "DB.Lab.example:5432,192.0.2.7:22", "--allow-tcp", "[2001:db8::1]:80",
              "--allow-tcp", "db.lab.example.:5432", "--allow-tcp", "db.lab.example:6432")
    assert a.allow_tcp == ["192.0.2.7:22", "[2001:db8::1]:80"]
    assert a.allow_tcp_names == [("db.lab.example", 5432), ("db.lab.example", 6432)]
    assert s.tcp_targets(a) == [("192.0.2.7", 22), ("2001:db8::1", 80)]  # (its 18 callers see addresses only)


@pytest.mark.parametrize("value, words", [("db.example:0", "port out of range"), ("db.example:70000", "port out of range"),
                                          ("localhost:8080", "--allow-host-port"), ("db.example", "IP:PORT"),
                                          ("*.example.com:22", "IP:PORT")])
def test_what_is_no_name_with_a_port_is_refused_with_why(value, words):
    with pytest.raises((ValueError, SystemExit)) as caught:
        s.tcp_targets(start("--allow-tcp", value))
    assert words in str(caught.value)


def test_the_start_resolves_the_name_pins_it_and_opens_each_address_on_its_port(capsys):
    a = start("--allow-tcp", "db.lab.example:5432")
    pins = s.follow_tcp_network(a, {}, resolver({"db.lab.example": ["10.20.0.5", "10.20.0.6", "fd12:3456::8"]}))
    assert pins == {"db.lab.example": ["10.20.0.5", "10.20.0.6", "fd12:3456::8"]}
    assert a.allow_tcp == ["10.20.0.5:5432", "10.20.0.6:5432", "[fd12:3456::8]:5432"]
    assert a.implied_allows["tcp:10.20.0.6:5432"] == "--allow-tcp db.lab.example:5432"
    assert "--allow-tcp db.lab.example:5432 \u2192 10.20.0.5, 10.20.0.6, fd12:3456::8, followed" in capsys.readouterr().err


def test_a_name_resolved_already_is_not_pinned_twice():
    a = start("--allow-tcp", "db.lab.example:5432", "--allow-host", "db.lab.example")
    assert s.follow_tcp_network(a, {"db.lab.example": ["10.20.0.5"]}, resolver({})) == {}
    assert a.allow_tcp == ["10.20.0.5:5432"]


def test_loopback_link_local_and_metadata_are_left_out_and_said(capsys):
    a = start("--allow-tcp", "db.lab.example:5432")
    pins = s.follow_tcp_network(a, {}, resolver({"db.lab.example": ["127.0.0.1", "169.254.169.254", "10.20.0.5"]}))
    assert pins == {"db.lab.example": ["10.20.0.5"]} and a.allow_tcp == ["10.20.0.5:5432"]
    err = capsys.readouterr().err
    assert "127.0.0.1" in err and "169.254.169.254" in err and "never by name" in err


def test_a_name_that_points_only_to_refused_addresses_is_refused():
    a = start("--allow-tcp", "evil.example:22")
    with pytest.raises(ValueError, match="evil.example:22.*127.0.0.1"):
        s.follow_tcp_network(a, {}, resolver({"evil.example": ["127.0.0.1"]}))


def test_a_name_that_does_not_resolve_is_said_and_still_follows(capsys):
    a = start("--allow-tcp", "later.lab.example:5432")
    assert s.follow_tcp_network(a, {}, resolver({})) == {}
    assert a.allow_tcp == [] and "later.lab.example" in capsys.readouterr().err
    assert s.follow_config(a)["tcp"] == {"later.lab.example": [5432]}


def test_offline_opens_nothing():
    a = start("--allow-tcp", "db.lab.example:5432", "--offline")
    assert s.follow_tcp_network(a, {}, resolver({"db.lab.example": ["10.20.0.5"]})) == {} and a.allow_tcp == []


def test_the_administrators_ceiling_holds_for_the_names_addresses(capsys):
    a = start("--allow-tcp", "db.lab.example:5432")
    a.policy = {"allow_within": ["10.20.0.0/24"], "allow_hosts": []}
    s.follow_tcp_network(a, {}, resolver({"db.lab.example": ["10.20.0.5", "10.30.0.5"]}))
    assert a.allow_tcp == ["10.20.0.5:5432"] and "10.30.0.5" in capsys.readouterr().err


def test_which_names_the_human_gave_by_name():
    a = start("--allow-tcp", "db.lab.example:5432", "--allow-host", "git.lab.example,*.wild.example",
              "--allow-github")
    a.start_tokens = ["--allow-tcp", "db.lab.example:5432", "--allow-host", "git.lab.example,*.wild.example",
                      "--allow-github"]
    a.allow_host.append("asked.example")  # (an approval's, a login's: not given by name here)
    a.implied_allows["host:asked.example"] = "a Git login"
    config = s.follow_config(a)
    assert config["explicit"] == ["db.lab.example", "git.lab.example"]
    assert config["tcp"] == {"db.lab.example": [5432]}


def test_the_sandboxs_own_networks_are_given_to_the_supervisor():
    a = start("--subnet", "10.88.7.0/24", "--subnet6", "fd77::/64")
    assert s.follow_config(a)["own"] == ["10.88.7.0/24", "fd77::/64"]


def test_the_reach_names_the_name_and_its_addresses_followed():
    a = start("--allow-tcp", "db.lab.example:5432,192.0.2.7:22")
    a.start_tokens = ["--allow-tcp", "db.lab.example:5432,192.0.2.7:22"]
    s.follow_tcp_network(a, {}, resolver({"db.lab.example": ["10.20.0.5", "10.20.0.6"]}))
    entries = [e for e in s.reach(a) if e["kind"] == "tcp"]
    assert entries == [{"kind": "tcp", "what": "db.lab.example:5432", "source": "option", "detail": "followed",
                        "hosts": ["10.20.0.5", "10.20.0.6"]},
                       {"kind": "tcp", "what": "192.0.2.7:22", "source": "option"}]


def test_the_help_names_the_name_form():
    text = " ".join(s.build_parser("claude").format_help().split())
    assert "--allow-tcp HOST:PORT" in text and "a NAME:PORT opens every address the name points to" in text


def test_a_named_target_is_in_the_pentest_scope_with_its_addresses_never_protected():
    """ARTEX: `approvals all RUN on` without --scope takes the run's own targets: a NAME:PORT target is one, its pinned
    addresses too (pinned with --llm's pins, yet no --llm server's)."""
    a = start("--allow-tcp", "db.lab.example:5432")
    a.follow_pins = s.follow_tcp_network(a, {}, resolver({"db.lab.example": ["10.20.0.5", "10.20.0.6"]}))
    a.llm_pins = {**a.follow_pins, "llm.lab": ["10.20.0.9"]}
    config = s.with_pentest_targets({"providers": []}, a)
    assert config["pentest_targets"] == ["10.20.0.5", "10.20.0.6", "db.lab.example"]


def test_the_start_leaves_out_the_sandboxs_own_addresses_and_gateways(capsys, monkeypatch):
    # (review L6: the start checked --subnet alone; the supervisor refuses the addresses and gateways of its own
    # interfaces too - pasta's are this computer's, read here)
    monkeypatch.setattr(s.RUNTIME, "own_routes", lambda *_: [ipaddress.ip_network("192.168.1.1/32")])
    a = start("--allow-tcp", "db.lab.example:5432", "--subnet", "10.88.7.0/24")
    s.follow_tcp_network(a, {}, resolver({"db.lab.example": ["192.168.1.1", "10.88.7.3", "192.168.1.20"]}))
    assert a.allow_tcp == ["192.168.1.20:5432"]
    said = capsys.readouterr().err
    assert "192.168.1.1 left out: the sandbox's own network" in said and "10.88.7.3 left out" in said
