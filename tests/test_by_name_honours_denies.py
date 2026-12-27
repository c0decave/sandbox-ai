"""Approvals review 2026-12-21 r2 L2: a connection passed by a released name (NameRelease) at an address the human had
denied for the run or blocked always - following (NameFollow) honoured those, passing by name did not. NameRelease asks
the broker as following does; a deny for the run also closes what passed there by name before."""
import test_address_by_name as tb

rt = tb.rt
NAME, PUBLIC, PINNED = tb.NAME, tb.PUBLIC, tb.PINNED
DETAILS = {"address": PUBLIC, "port": 443, "name": NAME, "protocol": "tls"}
CONNECT = {"destination": f"{PUBLIC}:443", "address": PUBLIC, "port": 443, "protocol": "tls"}


def world(tmp_path, blocked=None):
    (tmp_path / "hosts").write_text(f"{PINNED} {NAME}\n")
    network = rt.RuntimeNetwork({"https": [f"{PINNED}/32"]}, None, lambda script: None)
    broker = rt.ApprovalBroker(tmp_path / "approvals", network, timeout=5, poll=0.02, hosts_file=tmp_path / "hosts",
                               blocked=blocked)
    names = rt.NameRelease(network, hosts_file=tmp_path / "hosts")
    broker.names, names.broker = names, broker
    return network, broker, names


def test_an_address_denied_for_the_run_is_not_passed_by_a_released_name(tmp_path):
    network, broker, names = world(tmp_path)
    assert names.decide(DETAILS)["pass"] is True and network.by_name == {(PUBLIC, 443): {NAME}}
    key = broker.key("connect", CONNECT)
    broker.decided[key] = {"decision": "deny", "scope": "run", "reason": "answered", "kind": "connect"}
    verdict = names.decide(DETAILS)
    assert verdict["pass"] is False and "denied" in verdict["why"], verdict


def test_an_address_blocked_always_is_not_passed_by_a_released_name(tmp_path):
    network, broker, names = world(tmp_path, blocked={"hosts": [], "tcp": [f"{PUBLIC}:443"]})
    verdict = names.decide(DETAILS)
    assert verdict["pass"] is False and network.by_name == {}, verdict


def test_a_deny_for_the_run_on_the_list_closes_what_passed_there_by_name(tmp_path):
    network, broker, names = world(tmp_path)
    assert names.decide(DETAILS)["pass"] is True
    broker.close_by_name(CONNECT)
    assert network.by_name == {}
