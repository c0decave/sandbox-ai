"""Approvals review 2026-12-21 r2 L3: a late "Allow once" (given after its question timed out, kept for the request's
next try) was applied with that next try's details - a SYN-gate question that showed ports 22 and 80 opened 22, 3306
and 5432 at the next try (the agent keeps the lowest port and adds others before the human answers). The grant opens
what the question showed, and only for a try it covers."""
import test_approve_names as tn
from test_approve_names import broker

rt = tn.rt
ADDRESS = "192.0.2.9"


def group(ports):
    return {"destination": f"{ADDRESS}:{ports[0]}", "address": ADDRESS, "port": ports[0], "protocol": "tcp",
            "ports": ports}


def late_once(b, shown):
    key = b.key("connect", shown)
    waiting = {"slot": b.slot("connect", shown, key), "id": "1766300000-1-1", "attempt": {"event": None}}
    b._release = lambda waiting, told: None
    b._finish(key, "connect", shown, waiting, {"decision": "allow", "scope": "once", "reason": "answered"}, late=True)


def opened(network):
    return sorted(port for change in network.changes for _, port in change.get("tcp", []))


def test_a_late_allow_once_opens_the_ports_the_question_showed_and_no_other(tmp_path):
    network = tn.Network()
    b = broker(tmp_path, network)
    late_once(b, group([22, 80]))
    answer = b.ask("connect", group([22, 3306, 5432]), wait=False)
    assert answer is not None and answer["decision"] == "allow"
    assert opened(network) == [22, 80], "what the question showed"
    assert "shown" not in answer


def test_a_late_allow_once_does_not_pass_a_try_for_a_port_it_never_showed(tmp_path):
    network = tn.Network()
    b = broker(tmp_path, network)
    late_once(b, group([22, 80]))
    assert b.ask("connect", group([3306]), wait=False) is None, "asked: the grant does not cover it"
    assert opened(network) == []
