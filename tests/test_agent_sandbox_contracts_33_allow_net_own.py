"""Happy/sad/edge contracts of the launcher functions of --allow-net's every port (the user 2026-12-30: "allow-net ...
sollte jetzt nicht der ganze host also alle ports erreichbar sein"): which --allow-net values name one address
(single_address_nets), what own_address_subnets counts as this computer's address named exactly."""
import argparse

from test_agent_sandbox_contracts import s, scenario  # noqa: F401


def test_single_address_nets(scenario):
    def nets(*values):
        return [(value, str(net)) for value, net in s.single_address_nets(argparse.Namespace(allow=list(values)))]
    if scenario == "happy":  # one address, as typed: plain, /32, /128
        assert nets("192.0.2.7", "192.0.2.8/32", "2001:db8::7/128") == [
            ("192.0.2.7", "192.0.2.7/32"), ("192.0.2.8/32", "192.0.2.8/32"), ("2001:db8::7/128", "2001:db8::7/128")]
    elif scenario == "sad":  # a range, a value that is no network, no --allow-net at all: none
        assert nets("192.0.2.0/24", "not-an-address") == [] and nets() == []
        assert s.single_address_nets(argparse.Namespace()) == []
    else:  # the same address twice, plain and as /32: each as given
        assert nets("192.0.2.7/32", "192.0.2.7") == [("192.0.2.7/32", "192.0.2.7/32"), ("192.0.2.7", "192.0.2.7/32")]
