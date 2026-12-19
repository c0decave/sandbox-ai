"""Review of ARTEX r2 (a suspicion, real): an --allow range that holds an address of this computer itself (a second
address of its LAN card, a container bridge's) let the sandbox reach this computer's services listening there - past
--allow-host-port, the only way meant for them (pasta and podman machine connect from this computer). The start says
so (a warning: the human decides), naming the range and the address; this computer's addresses are read from
/proc/net/fib_trie and if_inet6 on Linux, `ifconfig -a` on macOS. A unit test of the reading, an e2e of a start."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_feature_matrix as F  # noqa: E402

s = F.s

FIB = """Main:
  +-- 0.0.0.0/0 3 0 5
     |-- 0.0.0.0
        /0 universe UNICAST
     +-- 192.168.1.0/24 2 0 2
        |-- 192.168.1.0
           /24 link UNICAST
        |-- 192.168.1.10
           /32 host LOCAL
        |-- 192.168.1.11
           /32 host LOCAL
  +-- 127.0.0.0/8 2 0 2
     |-- 127.0.0.1
        /32 host LOCAL
"""
IF_INET6 = """00000000000000000000000000000001 01 80 10 80       lo
fe8000000000000000f8f2fffe6fea6b 02 40 20 82   enp0s3
20010db8000000000000000000000007 02 40 00 82   enp0s3
"""
IFCONFIG = """lo0: flags=8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 16384
\tinet 127.0.0.1 netmask 0xff000000
\tinet6 ::1 prefixlen 128
en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500
\tinet6 fe80::1c2b:3cff:fe4d:5e6f%en0 prefixlen 64 secured scopeid 0x4
\tinet 10.20.30.40 netmask 0xffffff00 broadcast 10.20.30.255
"""


def test_this_computers_addresses_are_read_on_linux_and_on_macos(tmp_path):
    fib, six = tmp_path / "fib_trie", tmp_path / "if_inet6"
    fib.write_text(FIB)
    six.write_text(IF_INET6)
    # (loopback and link-local left out: the sandbox has its own, never this computer's)
    assert s.host_addresses((fib, six)) == ["192.168.1.10", "192.168.1.11", "2001:db8::7"]
    ran = []

    def ifconfig(argv, **kwargs):
        ran.append(argv)
        return type("Done", (), {"returncode": 0, "stdout": IFCONFIG})()
    assert s.host_addresses((tmp_path / "none", tmp_path / "none6"), run=ifconfig) == ["10.20.30.40"]
    assert ran == [["ifconfig", "-a"]]

    def missing(argv, **kwargs):
        raise FileNotFoundError(argv[0])
    assert s.host_addresses((tmp_path / "none", tmp_path / "none6"), run=missing) == []  # (nothing known: no warning)


def test_an_allowed_range_with_an_address_of_this_computer_is_warned_about(monkeypatch):
    said = []
    a = s.parse_args(["claude", "--allow", "192.168.1.0/24", "--allow", "203.0.113.0/24", "--allow", "2001:db8::/32"])
    s.warn_own_addresses(a, ["192.168.1.11", "10.0.0.1", "2001:db8::7"], warn=said.append)
    assert len(said) == 2 and "--allow 192.168.1.0/24 holds 192.168.1.11, an address of this computer" in said[0]
    assert "--allow-host-port" in said[0] and "2001:db8::7" in said[1]
    said.clear()
    s.warn_own_addresses(s.parse_args(["claude", "--allow", "203.0.113.0/24"]), ["192.168.1.11"], warn=said.append)
    assert said == []


def test_e2e_a_start_with_such_a_range_says_it(tmp_path, monkeypatch, capsys):
    m = F.make_matrix("claude", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["198.51.100.7"])
    said = []
    monkeypatch.setattr(F.s, "warner", lambda warn=None: warn or said.append)
    m.run("--allow", "198.51.100.0/24")
    assert any("--allow 198.51.100.0/24 holds 198.51.100.7, an address of this computer" in text for text in said), said
