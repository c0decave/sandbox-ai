"""Review 2026-12-21 r4 (adversarial) M1/M3: a name or domain that came from an agent's question keeps its approval
origin - never "a name you gave" that follows into the LAN, this host or the metadata service (DNS rebinding):
net allow --allow-host NAME --public-only (every release from a question, "Allow always" by name) is not followed
as explicit, and a domain released from a question pins its apex to public addresses only. Against the real control
server and NameFollow of tests/test_net.py."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_net import net, no_login_runtime, rt, sandbox  # noqa: E402,F401
import test_net as net_tests  # noqa: E402

EVIL = "cdn.attacker.example"


@pytest.fixture
def follow(sandbox):
    return rt.NameFollow(sandbox["network"], hosts_file=sandbox["hosts"])


def test_a_name_released_from_a_question_never_follows_into_the_lan(sandbox, follow):
    status = net.main(["allow", "--allow-host", EVIL, "--public-only"], out=lambda line: None, err=print,
                      resolver=lambda hosts: {h: ["93.184.216.50"] for h in hosts})
    assert status == 0
    assert EVIL not in follow.explicit, "the agent's name: followed to public addresses only"
    follow.learn(EVIL, ["192.168.1.1", "10.0.0.5"], "stub")
    assert not sandbox["network"].allows("192.168.1.1", 443) and not sandbox["network"].allows("10.0.0.5", 443)


@pytest.mark.parametrize("answer", [["192.168.1.1"], ["169.254.169.254"], ["10.0.0.5", "93.184.216.50"]])
def test_a_domain_released_from_a_question_pins_its_apex_to_public_addresses_only(sandbox, answer):
    net_tests.wildcard_sandbox(sandbox)  # (a run that asks: wildcards need one)
    lines = []
    status = net.main(["allow", "--allow-domain", "attacker.example", "--public-only"], out=lines.append,
                      err=lines.append, resolver=lambda hosts: {h: list(answer) for h in hosts})
    hosts = sandbox["hosts"].read_text()
    assert not any(a in hosts for a in ("192.168.1.1", "169.254.169.254", "10.0.0.5")), hosts
    assert status == 0, lines  # (the names below it are opened as their lookups are answered: public only too)
    if "93.184.216.50" in answer:
        assert "93.184.216.50 attacker.example" in hosts, lines
    else:
        assert "attacker.example" not in hosts and any("not opened (not public)" in line for line in lines), lines


def test_a_revoke_of_what_the_start_opened_says_so_instead_of_doing_nothing(sandbox):
    """r5 M2: what a resume released again is a start option of the run: net revoke exited 0, said nothing, and the
    target stayed open. It is refused with why (and not released again at the next resume); what the run got during
    it is still taken back."""
    errors = []
    assert net.main(["revoke", "--allow-tcp", "93.184.216.34:8443"], out=lambda line: None, err=errors.append) == 1
    assert "opened by its start" in errors[0] and "stays open until the run ends" in errors[0]
    assert net.main(["allow", "--allow-tcp", "93.184.216.35:8443"], out=lambda line: None, err=print) == 0
    assert net.main(["revoke", "--allow-tcp", "93.184.216.35:8443"], out=lambda line: None, err=print) == 0


def test_a_deny_that_takes_a_released_name_back_closes_what_it_followed_to(sandbox, follow):
    """r4 I2: a deny or forget after "Allow the name" takes the name back with net revoke --allow-host NAME
    (take_name_back); the addresses the name followed to must close with it, not stay open until FOLLOW_KEEP."""
    assert net.main(["allow", "--allow-host", EVIL, "--public-only"], out=lambda line: None, err=print,
                    resolver=lambda hosts: {h: ["93.184.216.50"] for h in hosts}) == 0
    follow.learn(EVIL, ["93.184.216.60"], "stub")
    assert sandbox["network"].allows("93.184.216.60", 443), "followed to a public address while released"
    assert net.main(["revoke", "--allow-host", EVIL], out=lambda line: None, err=print) == 0
    assert not sandbox["network"].allows("93.184.216.60", 443)
    assert not sandbox["network"].allows("93.184.216.50", 443)
