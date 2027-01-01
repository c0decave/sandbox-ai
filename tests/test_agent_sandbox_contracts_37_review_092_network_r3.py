"""Contracts of the functions review 0.2.92 network r3 added to the runtime (happy, sad, edge)."""
import struct

from test_agent_sandbox_contracts import s, scenario  # noqa: F401

QUERY = struct.pack("!HHHHHH", 7, 0x0100, 1, 0, 0, 0) + b"\x01a\x03lab\x00" + struct.pack("!HH", 16, 1)
OPT = b"\0" + struct.pack("!HHIH", 41, 512, 0, 0)


def test_dns_edns_widened(scenario):
    rt = s.RUNTIME
    if scenario == "happy":  # no OPT record: one with 1232 is put in, and said so
        widened, added = rt.dns_edns_widened(QUERY)
        assert added and widened == QUERY[:10] + b"\0\x01" + QUERY[12:] + b"\0" + struct.pack("!HHIH", 41, 1232, 0, 0)
    elif scenario == "sad":  # a query the stub refuses (bytes past its records) goes as it came
        assert rt.dns_edns_widened(QUERY + b"x") == (QUERY + b"x", False)
    else:  # an OPT record of 512 is raised in place, one of 4096 is kept
        with_opt = QUERY[:10] + b"\0\x01" + QUERY[12:] + OPT
        widened, added = rt.dns_edns_widened(with_opt)
        assert not added and widened == with_opt.replace(struct.pack("!HI", 512, 0), struct.pack("!HI", 1232, 0))
        larger = with_opt.replace(struct.pack("!HI", 512, 0), struct.pack("!HI", 4096, 0))
        assert rt.dns_edns_widened(larger) == (larger, False)


def test_dns_edns_stripped(scenario):
    rt = s.RUNTIME
    reply = QUERY[:2] + b"\x81\x80" + QUERY[4:10] + b"\0\x01" + QUERY[12:]
    if scenario == "happy":  # the OPT record after an answer record is taken out
        record = b"\xc0\x0c" + struct.pack("!HHIH", 16, 1, 30, 2) + b"\x01t"
        answer = reply[:6] + b"\0\x01" + reply[8:] + record + OPT
        assert rt.dns_edns_stripped(answer) == reply[:6] + b"\0\x01" + reply[8:10] + b"\0\0" + reply[12:] + record
    elif scenario == "sad":  # cut short: as it is
        assert rt.dns_edns_stripped(reply + OPT[:5]) == reply + OPT[:5]
    else:  # none to take out
        plain = reply[:10] + b"\0\0" + reply[12:]
        assert rt.dns_edns_stripped(plain) == plain
