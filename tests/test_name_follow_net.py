"""The name follows its addresses during the run: `sandbox-ai net allow|revoke --allow-tcp NAME:PORT` (resolved on the
host, pinned in the sandbox's /etc/hosts, each address it may point to opened; the supervisor's NameFollow told) and
`net show` ("NAME -> addresses, followed"), against the real control server of tests/test_net.py."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_net import net, no_login_runtime, rt, sandbox  # noqa: E402,F401

LAB = ["10.20.0.5", "10.20.0.6", "10.20.0.7", "fd12:3456::8"]


def lab_resolver(hosts):
    return {host: list(LAB) if host == "db.lab.example" else ["127.0.0.1", "169.254.169.254"] if host == "evil.example"
            else ["192.0.2.50"] for host in hosts}


def run(argv):
    lines, errors = [], []
    status = net.main(argv, out=lines.append, resolver=lab_resolver, err=errors.append)
    return status, lines, errors


@pytest.fixture
def follow(sandbox):
    return rt.NameFollow(sandbox["network"], hosts_file=sandbox["hosts"])


def test_net_allow_a_name_with_a_port_opens_all_its_addresses_and_it_follows(sandbox, follow, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_NOTES", "1")  # (how to keep it: a note of what worked, debug mode only)
    status, lines, errors = run(["allow", "--allow-tcp", "db.lab.example:5432"])
    assert status == 0, errors
    allowed = json.loads(sandbox["allow"].read_text())
    assert sorted(map(tuple, allowed["tcp"])) == sorted((a, 5432) for a in LAB)
    assert all(f"{a} db.lab.example" in sandbox["hosts"].read_text() for a in LAB)  # (pinned: the agent's lookup)
    assert follow.tcp == {"db.lab.example": {5432}} and "db.lab.example" in follow.explicit
    text = "\n".join(lines)
    assert "Names that follow their addresses" in text and "→ 10.20.0.5, 10.20.0.6" in text
    assert "start with: --allow-tcp db.lab.example:5432" in lines[-1]
    # A new address of the name, as the DNS stub would forward it: opened on that port without a question.
    follow.learn("db.lab.example", ["10.20.0.9"], "stub")
    assert ["10.20.0.9", 5432] in json.loads(sandbox["allow"].read_text())["tcp"]
    shown = json.loads("\n".join(run(["show", "--json"])[1]))["follow"]
    assert shown == [{"name": "db.lab.example", "ports": [5432], "explicit": True, "pinned": sorted(LAB),
                      "followed": [{"address": "10.20.0.9", "proof": "stub"}]}]


def test_net_revoke_closes_the_pins_and_what_it_followed_to(sandbox, follow):
    assert run(["allow", "--allow-tcp", "db.lab.example:5432"])[0] == 0
    follow.learn("db.lab.example", ["10.20.0.9"], "stub")
    status, _, errors = run(["revoke", "--allow-tcp", "db.lab.example:5432"])
    assert status == 0, errors
    assert json.loads(sandbox["allow"].read_text())["tcp"] == []
    assert follow.tcp == {} and follow.learned == {}


def test_net_allow_refuses_a_name_that_points_only_to_loopback_or_metadata(sandbox, follow):
    status, _, errors = run(["allow", "--allow-tcp", "evil.example:22"])
    assert status == 1 and "nothing it points to can be opened" in errors[0] and "never by name" in errors[0]
    assert "evil.example" not in sandbox["hosts"].read_text()


def test_net_allow_host_names_the_name_as_given_by_you(sandbox, follow):
    assert run(["allow", "--allow-host", "git.lab.example"])[0] == 0
    assert "git.lab.example" in follow.explicit


def test_the_kept_and_given_options_keep_the_name():
    assert net.tcp_given(["db.lab.example:5432", "192.0.2.9:22"]) == ([("192.0.2.9", 22)], [("db.lab.example", 5432)])
    with pytest.raises(ValueError, match="--allow-tcp"):
        net.tcp_given(["localhost:22"])


def test_net_allow_leaves_out_the_runs_own_networks_and_gateways(sandbox, follow, monkeypatch):
    # (review L6: net allow checked no own network at all; the run's --subnet is in its config.json, its gateways and
    # pasta's addresses are this computer's)
    monkeypatch.setattr(rt, "own_routes", lambda *_: [rt.ipaddress.ip_network("10.20.0.6/32")])
    (sandbox["hosts"].parent / "config.json").write_text(json.dumps({"follow": {"own": ["10.20.0.7/32"]}}))
    status, lines, errors = run(["allow", "--allow-tcp", "db.lab.example:5432"])
    assert status == 0, errors
    allowed = sorted(map(tuple, json.loads(sandbox["allow"].read_text())["tcp"]))
    assert ("10.20.0.6", 5432) not in allowed and ("10.20.0.7", 5432) not in allowed and ("10.20.0.5", 5432) in allowed
    assert "10.20.0.6 db.lab.example" not in sandbox["hosts"].read_text()  # (nor pinned)
