"""Happy/sad/edge contracts of the launcher's functions of the security mode open and this host's hidden addresses
(0.2.90): host_loopback (where open reaches this host's loopback), host_resolver (open's resolver: the host's own),
host_hidden (what every other mode keeps hidden) and hidden_chain (the firewall's chain for it). The behaviour across
backends: tests/test_mode_open.py and tests/test_host_hidden.py."""
import pytest  # noqa: F401
from test_agent_sandbox_contracts import s, scenario  # noqa: F401


def args(*options, backend="podman"):
    return s.parse_args(["codex", "--backend", backend, *options])


def test_host_loopback(scenario, monkeypatch):
    monkeypatch.setattr(s, "on_machine", lambda a: False)
    if scenario == "happy":
        assert s.host_loopback(args("--mode", "open"))["address"] == s.HOST_LOOPBACK_PASTA
        assert s.host_loopback(args("--mode", "open", backend="bwrap"))["address"] == "10.0.2.2"
    elif scenario == "sad":
        assert s.host_loopback(args("--mode", "lax")) is None and s.host_loopback(args("--mode", "medium")) is None
    else:
        assert s.host_loopback(args("--mode", "open", "--offline")) is None
        assert s.host_loopback(args("--mode", "open", "--subnet", "10.77.0.0/24", backend="bwrap"))["address"] == \
            "10.77.0.2"
        monkeypatch.setattr(s, "on_machine", lambda a: True)
        assert s.host_loopback(args("--mode", "open"))["address"] == s.machine_host()


def test_host_resolver(scenario, monkeypatch):
    monkeypatch.setattr(s, "on_machine", lambda a: False)
    if scenario == "happy":
        assert s.host_resolver(args("--mode", "open")) == s.PASTA_DNS_FORWARD == "169.254.1.1"
        assert s.host_resolver(args("--mode", "open", backend="bwrap")) == "10.0.2.3"
    elif scenario == "sad":
        assert s.host_resolver(args("--mode", "lax")) is None and s.host_resolver(args()) is None
    else:
        assert s.host_resolver(args("--mode", "open", "--subnet", "10.77.0.0/24")) == "10.77.0.3"
        assert s.host_resolver(args("--mode", "open", "--offline")) is None


def test_host_hidden(scenario, monkeypatch):
    monkeypatch.setattr(s, "on_machine", lambda a: False)
    if scenario == "happy":
        assert s.host_hidden(args("--mode", "lax")) == [s.PODMAN_GUEST_HOST]
        assert s.host_hidden(args("--mode", "medium", backend="bwrap")) == ["10.0.2.2"]
        monkeypatch.setattr(s, "on_machine", lambda a: True)
        assert s.host_hidden(args("--mode", "lax")) == ["192.168.127.254", "192.168.127.1", s.PODMAN_GUEST_HOST]
    elif scenario == "sad":
        assert s.host_hidden(args("--mode", "open")) == [] and s.host_hidden(args("--offline")) == []
    else:
        assert s.host_hidden(args("--mode", "lax", "--subnet", "10.77.0.0/24", backend="bwrap")) == ["10.77.0.2"]


def test_hidden_chain(scenario):
    if scenario == "happy":
        chain = s.hidden_chain(["192.168.127.254"])
        assert chain[0] == " chain hidden {" and chain[-1] == " }"
        assert "  meta l4proto tcp reject with tcp reset" in chain and "  reject" in chain
        assert any("@start_tcp4 return" in line for line in chain) and any("@run_tcp4 return" in line for line in chain)
        assert not any("@start_nets4" in line or "@run_nets4" in line for line in chain)  # (a range never reaches it)
    elif scenario == "sad":
        assert s.hidden_chain([]) == [] and s.hidden_chain(()) == []
    else:
        assert any("add @denied4" in line for line in s.hidden_chain(["10.0.2.2"], log=True))
        assert not any("add @denied4" in line for line in s.hidden_chain(["10.0.2.2"]))


def test_mode_quiet(scenario):
    notes = [("note", "--decide exfil=allow (the security mode open)"),
             ("note", "--pentest-profile pentest-everything (--pentest-all: every host)"),
             ("note", "--decide relays=deny (--decide)"), ("warning", "x (the security mode open)")]
    if scenario == "happy":  # open: its own notes go, yours and every warning stay
        assert s.mode_quiet(args("--mode", "open"), notes) == notes[2:]
    elif scenario == "sad":  # another mode keeps every note
        assert s.mode_quiet(args("--mode", "lax"), notes) == notes
    else:
        assert s.mode_quiet(args("--mode", "open"), []) == []


def test_metadata_held(scenario):
    if scenario == "happy":
        assert "169.254.169.254" in s.metadata_held("169.254.0.0/16")
        assert s.metadata_held("169.254.169.254") == ["169.254.169.254"]
    elif scenario == "sad":
        assert s.metadata_held("10.0.0.0/8") == [] and s.metadata_held("not a network") == []
    else:  # (an IPv4-mapped notation is its IPv4 network)
        assert "169.254.169.254" in s.metadata_held("::ffff:169.254.0.0/112")
