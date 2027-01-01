"""Happy/sad/edge contracts of the runtime functions of review 0.2.92 network r1: how a name of a DNS query is read
with its compression pointers (dns_wire_name)."""
from test_agent_sandbox_contracts import s, scenario  # noqa: F401


def test_dns_wire_name(scenario):
    rt = s.RUNTIME
    if scenario == "happy":  # plain labels, then a name behind a pointer back into the first
        packet = b"\x00" * 12 + b"\x01a\x03lab\x00" + b"\x01x\xc0\x0e"
        assert rt.dns_wire_name(packet, 12) == (["a", "lab"], 19, True)
        assert rt.dns_wire_name(packet, 19) == (["x", "lab"], 23, True)
    elif scenario == "sad":  # cut, and a label of no kind (0x40): the labels so far, not whole
        assert rt.dns_wire_name(b"\x00" * 12 + b"\x03la", 12)[2] is False
        assert rt.dns_wire_name(b"\x00" * 12 + b"\x01a\x40", 12) == (["a"], 15, False)
    else:  # a loop of pointers ends; the labels before the first pointer are its name so far
        labels, end, whole = rt.dns_wire_name(b"\x00" * 12 + b"\x04pypi\xc0\x0c", 12)
        assert (labels, end, whole) == (["pypi"], 19, False)
