"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_07_load_ssh_key."""
import argparse  # noqa: F401
import base64  # noqa: F401
import contextlib  # noqa: F401
import gzip  # noqa: F401
import io  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import shutil  # noqa: F401
import socket  # noqa: F401
import stat  # noqa: F401
import sys  # noqa: F401
import tempfile  # noqa: F401
import threading  # noqa: F401
import types  # noqa: F401
from pathlib import Path  # noqa: F401
from types import SimpleNamespace  # noqa: F401
from unittest.mock import Mock  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    ROOT, collect_warnings, isolated_host, one_claude_account, policy_file, rt, s, scenario, tomllib,
)
from test_agent_sandbox_contracts_06_telemetry_model_usage import (  # noqa: F401
    GH_RULES,
)


def test_load_ssh_key_agent_module(scenario):
    """The key container's ssh-agent (variant 1 of the SSH keys; tests/test_ssh_key_agent*.py have the rest)."""
    module = s.load_ssh_key_agent_module()
    if scenario == "happy":
        assert module.parse_target("host.example.org:2222") == {"user": None, "host": "host.example.org", "port": 2222,
                                                                 "address": False}
    elif scenario == "sad":
        with pytest.raises(ValueError):
            module.parse_target("host:99999")
    else:
        assert module.parse_target("192.0.2.7")["port"] == 22 and module.NAME.fullmatch("deploy")


def test_ssh_key_secret(scenario, monkeypatch):
    """A key's secret is read from the secret store and registered so that no log ever holds it."""
    seen = []
    monkeypatch.setattr(s, "load_secret_store_module", lambda: argparse.Namespace(get=lambda name: {
        "DEPLOY_KEY": "key-text"}.get(name)))
    monkeypatch.setattr(s.LOG, "secret", seen.append)
    if scenario == "happy":
        assert s.ssh_key_secret("DEPLOY_KEY") == "key-text" and seen == ["key-text"]
    elif scenario == "sad":
        assert s.ssh_key_secret("MISSING") is None and seen == []
    else:
        assert s.ssh_key_secret("DEPLOY_KEY") == s.ssh_key_secret("DEPLOY_KEY") and seen == ["key-text"] * 2


def test_is_address_origin(scenario):
    if scenario == "happy":
        assert rt.is_address_origin("192.0.2.7:80") and rt.is_address_origin("[2001:db8::1]:443")
    elif scenario == "sad":
        assert not rt.is_address_origin("api.github.com")
    else:
        assert rt.is_address_origin("192.0.2.7")


def test_normal_path(scenario):
    if scenario == "happy":
        assert rt.normal_path("/repos/a/b/../c?q=1#f") == "/repos/a/c"
    elif scenario == "sad":  # encodings and dot segments resolve as the server would
        assert rt.normal_path("/x/%2e%2e/%2e%2e/../gists") == "/gists"
    else:
        assert rt.normal_path("") == "" and rt.normal_path("relative/path") == "/relative/path"


def test_path_matches(scenario):
    if scenario == "happy":
        assert rt.path_matches("/repos/*/pulls", "/repos/app/pulls") and rt.path_matches("/**", "/a/b/c")
    elif scenario == "sad":
        assert not rt.path_matches("/repos/*", "/repos/a/b") and not rt.path_matches("/a.b", "/axb")
    else:
        assert rt.path_matches("/", "") and rt.path_matches("/*", "/")


def test_within_ceiling(scenario):
    a = s.parse_args(["codex"])
    a.policy = {"allow_within": ["10.0.0.0/8"], "allow_hosts": ["*.corp.example", "pypi.org"]}
    if scenario == "happy":
        assert s.within_ceiling(a, network="10.1.2.3") and s.within_ceiling(a, host="git.corp.example")
    elif scenario == "sad":
        assert not s.within_ceiling(a, network="0.0.0.0/1") and not s.within_ceiling(a, host="pastebin.com")
    else:
        a.policy = {}
        assert s.within_ceiling(a, network="0.0.0.0/0") and s.within_ceiling(a, host="anything.example")


def test_check_ceiling(scenario):
    policy = {"version": 1, "allow_within": ["10.0.0.0/8"], "allow_hosts": ["pypi.org", "files.pythonhosted.org"]}
    if scenario == "happy":  # the provider and listed hosts are fine
        s.check_policy(s.parse_args(["codex", "--allow-pypi", "--allow-host", "pypi.org"]), policy)
    elif scenario == "sad":  # named hosts, presets, DNS, host ports: all widen past the ceiling
        for options in (["--allow-host", "pastebin.com"], ["--allow-github"], ["--dns"], ["--nameserver", "8.8.8.8"],
                        ["--allow-host-port", "11434"]):
            with pytest.raises(ValueError, match="administrator"):
                s.check_policy(s.parse_args(["codex", *options]), policy)
    else:  # a resolver inside the ceiling is fine
        s.check_policy(s.parse_args(["codex", "--nameserver", "10.0.0.53"]), policy)


def test_token_proxy_keeps_tokens_out_of_the_agent(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))  # no git-logins of the machine running the tests
    monkeypatch.setattr(s, "_git_logins_module", None)
    monkeypatch.setenv("GIT_TOKEN_FOR_TEST", "ghp_" + "a" * 36)
    a = s.parse_args(["codex", "--git-token-env", "https://github.com=GIT_TOKEN_FOR_TEST", "--token-proxy"])
    env = s.git_environment(a)
    assert "ghp_" + "a" * 36 not in json.dumps(env) and "GH_TOKEN" not in env
    config = s.proxy_config(a, {}, "l")
    assert config["git_tokens"] == [{"host": "github.com", "port": 443, "user": "x-access-token", "loopback": False,
                                     "token": "ghp_" + "a" * 36}]
    with pytest.raises(ValueError, match="plain http"):
        s.validate(s.parse_args(["codex", "--git-token-env", "http://git.example.org=GIT_TOKEN_FOR_TEST",
                                 "--token-proxy", "--no-config"]))
    with pytest.raises(ValueError, match="needs the connection proxy"):
        s.validate(s.parse_args(["codex", "--git-token-env", "https://github.com=GIT_TOKEN_FOR_TEST",
                                 "--token-proxy", "--no-proxy", "--no-config"]))


def test_load_helpstyle(scenario, monkeypatch):
    """helpstyle.py, loaded once per process and shared (sys.modules), only for a help or an error."""
    if scenario == "happy":
        loaded = s.load_helpstyle()
        assert loaded is s.load_helpstyle() and loaded is sys.modules["sandbox_ai_helpstyle"]
        assert isinstance(s.HelpFormatter("sandbox-ai"), loaded.Formatter)
    elif scenario == "sad":  # another copy already loaded (main.py's): that one is used
        other = types.SimpleNamespace(Formatter=lambda prog, **kw: ("other", prog, kw))
        monkeypatch.setitem(sys.modules, "sandbox_ai_helpstyle", other)
        assert s.load_helpstyle() is other and s.HelpFormatter("x") == ("other", "x", {"max_help_position": 38})
    else:  # none loaded yet: loaded from the launcher's own directory
        monkeypatch.delitem(sys.modules, "sandbox_ai_helpstyle", raising=False)
        assert Path(s.load_helpstyle().__file__) == ROOT / "sandbox" / "helpstyle.py"


def test_group_help(scenario):
    """--help: options by topic, short and long form on one line, the value named once."""
    text = s.build_parser().format_help()
    if scenario == "happy":
        assert text.index("Workspace and files:") < text.index("Network:") < text.index("Git:")
        assert "-w, --workspace DIR[,DIR...]" in text and "-A, --allow-host HOST" in text
    elif scenario == "sad":  # internal options and the agent positional stay hidden, nothing is lost
        assert "--pod-name" not in text and "positional arguments" not in text
        listed = {name for _, names in s.HELP_GROUPS for name in names}
        visible = {a.option_strings[-1] for a in s.build_parser()._actions
                   if a.option_strings and a.help != argparse.SUPPRESS}
        assert visible <= listed, visible - listed  # every option has a topic
    else:  # parsing is unchanged by the grouping
        assert s.parse_args(["codex", "-w", "/tmp/x", "-tp"]).token_proxy is True


def fake_usb(tmp_path, monkeypatch, cls="ff", interface=("ff", "00")):
    """A sysfs tree with one USB device (1-2) behind /dev/bus/usb/001/002 (char 189:1)."""
    sys_root = tmp_path / "sys"
    device = sys_root / "devices" / "pci0000:00" / "usb1" / "1-2"
    (device / "1-2:1.0").mkdir(parents=True)
    for name, value in (("idVendor", "0a12"), ("idProduct", "0001"), ("bDeviceClass", cls)):
        (device / name).write_text(value + "\n")
    (device / "1-2:1.0" / "bInterfaceClass").write_text(interface[0])
    (device / "1-2:1.0" / "bInterfaceProtocol").write_text(interface[1])
    (sys_root / "dev" / "char").mkdir(parents=True)
    (sys_root / "dev" / "char" / "189:1").symlink_to(device)
    node = tmp_path / "002"
    node.write_text("")
    real = os.stat
    monkeypatch.setattr(s.os, "stat", lambda p, *a, **k: os.stat_result((0o20660, 0, 0, 1, 0, 0, 0, 0, 0, 0))
                        if str(p) == str(node) else real(p, *a, **k))
    monkeypatch.setattr(s.os, "major", lambda rdev: 189)
    monkeypatch.setattr(s.os, "minor", lambda rdev: 1)
    return sys_root, node


def test_usb_device_dir(scenario, tmp_path, monkeypatch):
    sys_root, node = fake_usb(tmp_path, monkeypatch)
    if scenario == "happy":
        assert s.usb_device_dir(node, sys_root).name == "1-2"
    elif scenario == "sad":
        assert s.usb_device_dir(tmp_path / "missing", sys_root) is None
    else:
        (sys_root / "dev" / "char" / "189:1").unlink()
        assert s.usb_device_dir(node, sys_root) is None


def test_usb_class_bluetooth(scenario, tmp_path, monkeypatch):
    if scenario == "happy":  # a typical dongle: class on the interface (e0/01)
        sys_root, node = fake_usb(tmp_path, monkeypatch, interface=("e0", "01"))
        assert s.usb_class_bluetooth(s.usb_device_dir(node, sys_root))
    elif scenario == "sad":
        sys_root, node = fake_usb(tmp_path, monkeypatch)
        assert not s.usb_class_bluetooth(s.usb_device_dir(node, sys_root))
    else:  # class on the device
        sys_root, node = fake_usb(tmp_path, monkeypatch, cls="e0")
        assert s.usb_class_bluetooth(s.usb_device_dir(node, sys_root))


def test_udev_hint(scenario, tmp_path, monkeypatch):
    sys_root, node = fake_usb(tmp_path, monkeypatch)
    if scenario == "happy":
        assert s.udev_hint(node, sys_root) == \
            'SUBSYSTEM=="usb", ATTRS{idVendor}=="0a12", ATTRS{idProduct}=="0001", TAG+="uaccess"'
    elif scenario == "sad":
        assert s.udev_hint(tmp_path / "missing", sys_root) is None
    else:  # IDs that are not four hex digits never reach the rule text
        (s.usb_device_dir(node, sys_root) / "idVendor").write_text('0a12", RUN+="x')
        assert s.udev_hint(node, sys_root) is None


def test_blocked_always_is_refused_without_a_question(tmp_path):
    broker = rt.ApprovalBroker(tmp_path / "a", rt.RuntimeNetwork({}, None, lambda r: None),
                               blocked={"hosts": ["tracker.example"], "tcp": ["192.0.2.9:5432"]})
    assert broker.ask("dns", {"name": "tracker.example"})["reason"] == "blocked always for this project"
    assert broker.ask("connect", {"destination": "192.0.2.9:5432", "address": "192.0.2.9", "port": 5432})[
        "decision"] == "deny"
    assert list((tmp_path / "a").glob("*.json")) == []  # nobody was asked


def test_dangerously_skip_permissions_answers_claudes_bypass_prompt(tmp_path):
    """-D: Claude's "Bypass Permissions mode" confirmation is answered in the sandbox HOME (it reappeared at every
    start of a throwaway HOME); without -D nothing is set."""
    home = tmp_path / "home"
    s.claude_default_settings(home)
    assert "skipDangerousModePermissionPrompt" not in json.loads((home / ".claude/settings.json").read_text())
    s.claude_default_settings(home, skip_danger_prompt=True)
    assert json.loads((home / ".claude/settings.json").read_text())["skipDangerousModePermissionPrompt"] is True


# --- the sandbox's own network: --subnet, --subnet6, defaults and the policy's subnet_within -------------


def route_hex(address):
    """/proc/net/route's hexadecimal for an IPv4 address (the kernel's byte order)."""
    import ipaddress
    return f"{int.from_bytes(ipaddress.IPv4Address(address).packed, sys.byteorder):08X}"


def route_files(tmp_path, ipv4=(), ipv6=()):
    """Fake /proc/net/route and /proc/net/ipv6_route with (destination, mask) and (hex destination, prefix)."""
    header = "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"
    (tmp_path / "route").write_text(header + "".join(
        f"eth0\t{route_hex(dest)}\t00000000\t0001\t0\t0\t100\t{route_hex(mask)}\t0\t0\t0\n" for dest, mask in ipv4))
    (tmp_path / "ipv6_route").write_text("".join(
        f"{dest} {prefix:02x} 00000000000000000000000000000000 00 00000000000000000000000000000000 00000100 "
        "00000001 00000000 00000001 eth0\n" for dest, prefix in ipv6))
    return (tmp_path / "route", tmp_path / "ipv6_route")


@pytest.fixture
def routes(monkeypatch):
    """The host's routes, as host_routes() reports them (the test machine's own stay out)."""
    import ipaddress
    found = [ipaddress.ip_network("192.168.1.0/24"), ipaddress.ip_network("fd17:625c:f037:2::/64")]
    monkeypatch.setattr(s, "host_routes", lambda files=None: list(found))
    return found


def test_slirp_command(scenario):
    plain = ["slirp4netns", "--configure", "--disable-host-loopback", "--enable-sandbox", "--enable-seccomp",
             "--enable-ipv6", "--ready-fd", "7", "42", "tap0"]
    if scenario == "happy":
        command = s.slirp_command(s.parse_args(["codex", "--backend", "bwrap", "--subnet", "10.20.0.0/24"]), 42, 7)
        assert command == plain[:6] + ["--cidr=10.20.0.0/24"] + plain[6:]
    elif scenario == "sad":  # nothing chosen: slirp4netns's own 10.0.2.0/24, as before
        assert s.slirp_command(s.parse_args(["codex", "--backend", "bwrap"]), 42, 7) == plain
    else:  # a defaults value applied later counts like the option; IPv6 has no option at all
        a = s.parse_args(["codex", "--backend", "bwrap"])
        a.subnet = "172.20.0.0/16"
        command = s.slirp_command(a, 42, 7)
        assert command.count("--cidr=172.20.0.0/16") == 1 and "fd00" not in " ".join(command)


def test_subnet_hosts(scenario):
    import ipaddress
    if scenario == "happy":
        assert s.subnet_hosts(ipaddress.ip_network("10.20.0.0/24")) == {
            "address": "10.20.0.100", "gateway": "10.20.0.2", "dns": "10.20.0.3"}
    elif scenario == "sad":  # a /26 has no 100th address: parse_subnet refuses it before
        with pytest.raises(IndexError):
            s.subnet_hosts(ipaddress.ip_network("10.20.0.0/26"))
    else:  # IPv6 is written like the others: ::100, not the 100th (::64)
        assert s.subnet_hosts(ipaddress.ip_network("fd20::/64")) == {
            "address": "fd20::100", "gateway": "fd20::2", "dns": "fd20::3"}
        assert s.subnet_hosts(ipaddress.ip_network("192.168.7.128/25"))["address"] == "192.168.7.228"


def test_parse_subnet(scenario):
    if scenario == "happy":
        assert str(s.parse_subnet("10.20.0.0/24", 4)) == "10.20.0.0/24"
        assert str(s.parse_subnet("fd20:1:2:3::/64", 6, "--subnet6")) == "fd20:1:2:3::/64"
        assert str(s.parse_subnet("100.64.8.0/22", 4)) == "100.64.8.0/22"  # shared address space
    elif scenario == "sad":
        for value, message in (("10.20.0.5", "with its prefix"), ("x/24", "with its prefix"),
                               ("127.0.0.0/8", "loopback"), ("169.254.0.0/16", "link-local"),
                               ("224.0.0.0/8", "multicast"), ("8.8.8.0/24", "not a private range"),
                               ("10.0.0.0/26", "/8 to /25"), ("10.0.0.0/7", "/8 to /25"),
                               ("fd20::/64", "an IPv4 network"), (["10.0.0.0/8"], "with its prefix")):
            with pytest.raises(ValueError, match=message):
                s.parse_subnet(value, 4)
        for value, message in (("fd20::/48", "must be /64"), ("2001:db8::/64", "not a private range"),
                               ("fe80::/64", "link-local"), ("fd20::%eth0/64", "with its prefix")):
            with pytest.raises(ValueError, match=message):
                s.parse_subnet(value, 6, "--subnet6")
    else:  # an address in the network names the network to use instead, as slirp4netns would refuse it
        with pytest.raises(ValueError, match=r"--subnet 10.20.0.100/24: give the network address, 10.20.0.0/24"):
            s.parse_subnet("10.20.0.100/24", 4)
        assert str(s.parse_subnet("192.168.7.128/25", 4)) == "192.168.7.128/25"  # the smallest one
        with pytest.raises(ValueError, match="^policy subnet "):
            s.parse_subnet("8.8.8.0/24", 4, "policy subnet")


def test_host_routes(scenario, tmp_path):
    if scenario == "happy":
        files = route_files(tmp_path, [("0.0.0.0", "0.0.0.0"), ("192.168.1.0", "255.255.255.0"),
                                       ("10.8.0.0", "255.255.0.0")],
                            [("00000000000000000000000000000000", 0), ("fd17625cf0370002" + "0" * 16, 64),
                             ("fe80" + "0" * 28, 64), ("ff00" + "0" * 28, 8), ("0" * 31 + "1", 128)])
        assert [str(n) for n in s.host_routes(files)] == ["192.168.1.0/24", "10.8.0.0/16", "fd17:625c:f037:2::/64"]
    elif scenario == "sad":  # unreadable: no routes (the check spares clashes; it is no boundary)
        assert s.host_routes((tmp_path / "missing", tmp_path / "missing6")) == []
    else:  # malformed lines are skipped, the rest is kept
        files = route_files(tmp_path, [("172.17.0.0", "255.255.0.0")])
        with files[0].open("a") as handle:
            handle.write("eth0\tZZZZ\n\n")
        files[1].write_text("garbage\nfd00000000000000000000000000000 40\n")
        assert [str(n) for n in s.host_routes(files)] == ["172.17.0.0/16"]


def test_defaults_file(scenario, tmp_path, monkeypatch):
    if scenario == "happy":
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
        assert s.defaults_file() == tmp_path / "cfg/sandbox-ai/defaults.json"
    else:
        monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
        monkeypatch.setenv("HOME", str(tmp_path / ("home" if scenario == "sad" else "other")))
        assert s.defaults_file() == tmp_path / ("home" if scenario == "sad" else "other") / ".config/sandbox-ai/defaults.json"


def test_load_user_defaults(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    path = tmp_path / "cfg/sandbox-ai/defaults.json"
    path.parent.mkdir(parents=True)
    a = s.parse_args(["codex", "--workspace", str(tmp_path / "work")])
    if scenario == "happy":
        assert s.load_user_defaults(a) == {}  # no file: nothing changes
        path.write_text(json.dumps({"version": 1, "subnet": "10.20.0.0/24", "subnet6": "fd20::/64"}))
        assert s.load_user_defaults(a)["subnet"] == "10.20.0.0/24"
    elif scenario == "sad":
        for document, message in (({"version": 2}, "expected version 1"), ({"version": 1, "allow": ["x"]}, "keys"),
                                  ({"version": 1, "subnet": "8.8.8.0/24"}, "subnet 8.8.8.0/24: not a private range"),
                                  ({"version": 1, "subnet6": "10.0.0.0/8"}, "IPv6 network")):
            path.write_text(json.dumps(document))
            with pytest.raises(ValueError, match=message):
                s.load_user_defaults(a)
        path.write_text("{")
        with pytest.raises(ValueError, match="invalid JSON"):
            s.load_user_defaults(a)
    else:  # a link is not followed; a file the agent could write (you chose its folder): read, said
        (tmp_path / "real.json").write_text(json.dumps({"version": 1, "subnet": "10.20.0.0/24"}))
        path.symlink_to(tmp_path / "real.json")
        with pytest.raises(ValueError, match="symlink"):
            s.load_user_defaults(a)
        path.unlink()
        path.write_text(json.dumps({"version": 1, "subnet": "10.20.0.0/24"}))
        exposed = s.parse_args(["codex", "--workspace", str(tmp_path / "cfg")])
        said = collect_warnings(monkeypatch)
        assert s.load_user_defaults(exposed)["subnet"] == "10.20.0.0/24"
        assert any("The defaults file" in text and "agent can change" in text for text in said), said


def test_apply_subnet_defaults(scenario):
    values = {"version": 1, "subnet": "10.20.0.0/24", "subnet6": "fd20::/64"}
    if scenario == "happy":
        a = s.parse_args(["codex"])
        s.apply_subnet_defaults(a, values, "defaults.json")
        assert (a.subnet, a.subnet6) == ("10.20.0.0/24", "fd20::/64")
        assert a.subnet_origin == {"subnet": "defaults.json", "subnet6": "defaults.json"}
    elif scenario == "sad":  # no default network to give them to: offline, or a Podman network decides
        for options in (["--offline"], ["--network", "lab"]):
            a = s.parse_args(["codex", *options])
            s.apply_subnet_defaults(a, values, "defaults.json")
            assert (a.subnet, a.subnet6, a.subnet_origin) == (None, None, {})
    else:  # an option wins; bwrap takes no IPv6 default (slirp4netns cannot), which is no error
        a = s.parse_args(["codex", "--backend", "bwrap", "--subnet", "172.20.0.0/16"])
        s.apply_subnet_defaults(a, values, "defaults.json")
        assert (a.subnet, a.subnet6, a.subnet_origin) == ("172.20.0.0/16", None, {})


def test_subnet_label(scenario):
    a = s.parse_args(["codex", "--subnet", "10.20.0.0/24"])
    if scenario == "happy":
        assert s.subnet_label(a, "subnet") == "--subnet 10.20.0.0/24"
    elif scenario == "sad":
        assert s.subnet_label(a, "subnet6") == "--subnet6 None"
    else:
        a.subnet_origin["subnet"] = "/home/u/.config/sandbox-ai/defaults.json"
        assert s.subnet_label(a, "subnet") == "--subnet 10.20.0.0/24 (from /home/u/.config/sandbox-ai/defaults.json)"


def test_subnet_destinations(scenario):
    if scenario == "happy":
        a = s.parse_args(["claude", "--allow", "10.1.0.0/16", "--allow-tcp", "[fd30::7]:22", "--nameserver", "9.9.9.9"])
        labels = [label for label, _ in s.subnet_destinations(a, ["203.0.113.5"])]
        assert labels[:3] == ["--allow 10.1.0.0/16", "--allow-tcp fd30::7:22", "the nameserver 9.9.9.9"]
        assert "160.79.104.0/23 (an allowed host's network)" in labels  # api.anthropic.com's ranges
        assert labels[-1] == "203.0.113.5 (an allowed host's address)"
    elif scenario == "sad":
        assert s.subnet_destinations(s.parse_args(["codex", "--offline"])) == []
    else:  # --dns brings the default resolvers in
        a = s.parse_args(["codex", "--dns", "--no-provider-defaults"])
        assert [str(net) for _, net in s.subnet_destinations(a)] == ["1.1.1.1/32", "8.8.8.8/32"]


def test_check_subnets(scenario, routes):
    if scenario == "happy":
        s.check_subnets(s.parse_args(["claude", "--subnet", "10.20.0.0/24", "--subnet6", "fd20::/64",
                                      "--allow", "10.21.0.0/16", "--allow-tcp", "192.168.2.5:22"]))
        s.check_subnets(s.parse_args(["claude"]))  # nothing chosen: nothing to check
    elif scenario == "sad":
        for options, message in (
                (["--subnet", "192.168.0.0/16"], "overlaps 192.168.1.0/24, a network this host routes to"),
                (["--subnet6", "fd17:625c:f037:2::/64"], "overlaps fd17:625c:f037:2::/64"),
                (["--subnet", "10.20.0.0/24", "--allow", "10.0.0.0/8"], "--allow 10.0.0.0/8 lies inside the sandbox"),
                (["--subnet", "10.20.0.0/24", "--allow-tcp", "10.20.0.2:22"], "--allow-tcp 10.20.0.2:22 lies inside"),
                (["--subnet", "10.20.0.0/24", "--nameserver", "10.20.0.2"], "the nameserver 10.20.0.2 lies inside"),
                (["--subnet", "10.20.0.0/24", "--network", "lab"], "with --network the Podman network decides"),
                (["--subnet6", "fd20::/64", "--backend", "bwrap"], "slirp4netns .*fd00::/64"),
                (["--subnet", "nope"], "expects a network")):
            with pytest.raises(ValueError, match=message):
                s.check_subnets(s.parse_args(["claude", *options]))
        # Resolved hosts: the address an allowed name had at the start.
        with pytest.raises(ValueError, match=r"10.20.0.3 \(an allowed host's address\) lies inside"):
            s.check_subnets(s.parse_args(["claude", "--subnet", "10.20.0.0/24"]), ["10.20.0.3"])
    else:
        # .3 is the backend's DNS forwarder to the host's resolvers: the one address inside that may be used.
        s.check_subnets(s.parse_args(["claude", "--subnet", "10.20.0.0/24", "--nameserver", "10.20.0.3"]))
        # A remote Podman's routes are not this host's.
        s.check_subnets(s.parse_args(["claude", "--subnet", "192.168.1.0/24", "--podman-url", "unix:///x.sock"]))
        a = s.parse_args(["claude", "--subnet", "10.20.0.0/24", "--allow-tcp", "10.20.0.9:22"])
        a.subnet_origin["subnet"] = "defaults.json"
        with pytest.raises(ValueError, match=r"inside the sandbox's own network, --subnet 10.20.0.0/24 \(from defaults.json\)"):
            s.check_subnets(a)


def test_settle_network(scenario, routes, capsys):
    """After the hosts are resolved (by the host, the Podman machine or through the VPN): --llm's name pinned
    with RESOLVE_NAMES, every address checked against the sandbox's own network."""
    asked = []

    def resolve(names):
        asked.append(list(names))
        return {name: ["10.20.0.7"] for name in names}
    if scenario == "happy":
        a = s.parse_args(["claude", "--subnet", "10.20.0.0/24"])
        s.settle_network(a, {"api.anthropic.com": ["203.0.113.5"]}, resolve)
        assert a.llm_pins == {} and asked == []
        assert "sandbox network --subnet 10.20.0.0/24: the sandbox 10.20.0.100, gateway 10.20.0.2" in \
            capsys.readouterr().err
    elif scenario == "sad":
        with pytest.raises(ValueError, match=r"10.20.0.3 \(an allowed host's address\) lies inside"):
            s.settle_network(s.parse_args(["claude", "--subnet", "10.20.0.0/24"]), {"x.example": ["10.20.0.3"]},
                             resolve)
    else:  # an --llm name on its own port: resolved the caller's way, pinned, opened on that port only
        llm = s.load_llm_module()
        store = llm.load_store()
        store["endpoints"]["gpu"] = {"kind": "vllm", "url": "https://llm.example:8443", "model": "m"}
        llm.save_store(store)
        a = s.parse_args(["codex", "--llm", "gpu"])
        s.settle_network(a, {}, resolve)
        assert asked == [["llm.example"]] and a.llm_pins == {"llm.example": ["10.20.0.7"]}
        assert "10.20.0.7:8443" in a.allow_tcp
        with pytest.raises(ValueError, match="--allow-tcp 10.20.0.7:8443 lies inside"):
            s.settle_network(s.parse_args(["codex", "--llm", "gpu", "--subnet", "10.20.0.0/24"]), {}, resolve)


def test_in_subnet(scenario):
    a = s.parse_args(["claude", "--subnet", "10.20.0.0/24", "--subnet6", "fd20::/64"])
    if scenario == "happy":
        assert s.in_subnet(a, "10.20.0.9") and s.in_subnet(a, "fd20::9")
    elif scenario == "sad":
        assert not s.in_subnet(a, "10.21.0.9") and not s.in_subnet(s.parse_args(["claude"]), "10.0.2.3")
    else:  # an invalid value is check_subnets' to report
        a.subnet = "nope"
        assert not s.in_subnet(a, "10.20.0.9") and not s.in_subnet(a, "not an address")


def test_sandbox_network(scenario):
    if scenario == "happy":
        a = s.parse_args(["claude", "--subnet", "10.20.0.0/24", "--subnet6", "fd20::/64"])
        assert s.sandbox_network(a) == {
            "ipv4": {"subnet": "10.20.0.0/24", "address": "10.20.0.100", "gateway": "10.20.0.2", "dns": "10.20.0.3",
                     "from": "--subnet"},
            "ipv6": {"subnet": "fd20::/64", "address": "fd20::100", "gateway": "fd20::2", "dns": None,
                     "from": "--subnet6"}}
    elif scenario == "sad":
        assert s.sandbox_network(s.parse_args(["claude", "--offline"])) is None
        assert s.sandbox_network(s.parse_args(["claude", "--network", "lab"])) is None
    else:  # the backends' own: slirp4netns's networks, pasta the host's addresses
        bwrap = s.sandbox_network(s.parse_args(["claude", "--backend", "bwrap"]))
        assert bwrap["ipv4"] == {"subnet": "10.0.2.0/24", "address": "10.0.2.100", "gateway": "10.0.2.2",
                                 "dns": "10.0.2.3", "from": "slirp4netns"}
        assert bwrap["ipv6"]["subnet"] == "fd00::/64" and bwrap["ipv6"]["address"] is None
        assert s.sandbox_network(s.parse_args(["claude"]))["ipv4"] == {"subnet": None,
                                                                         "from": "the host's addresses (pasta)"}


def test_check_subnet_ceiling(scenario):
    policy = {"version": 1, "subnet": "10.200.0.0/24", "subnet_within": ["10.200.0.0/16"]}
    if scenario == "happy":
        s.check_subnet_ceiling(s.parse_args(["claude", "--subnet", "10.200.5.0/24"]), policy)
        s.check_subnet_ceiling(s.parse_args(["claude", "--subnet", "10.0.0.0/8"]), {"version": 1})  # no ceiling
        s.check_subnet_ceiling(s.parse_args(["claude", "--offline"]), policy)
    elif scenario == "sad":
        with pytest.raises(ValueError, match=r"--subnet 10.20.0.0/24 lies outside .*subnet_within: 10.200.0.0/16\) x"):
            s.check_subnet_ceiling(s.parse_args(["claude", "--subnet", "10.20.0.0/24"]), policy, " x")
        # Podman without a subnet would take the host's address.
        with pytest.raises(ValueError, match="choose one with --subnet"):
            s.check_subnet_ceiling(s.parse_args(["claude"]), policy)
    else:  # bwrap: slirp4netns's own networks are what is checked; its IPv6 network cannot be moved
        s.check_subnet_ceiling(s.parse_args(["claude", "--backend", "bwrap"]), {"subnet_within": ["10.0.0.0/8"]})
        with pytest.raises(ValueError, match="slirp4netns's 10.0.2.0/24 lies outside"):
            s.check_subnet_ceiling(s.parse_args(["claude", "--backend", "bwrap"]), policy)
        with pytest.raises(ValueError, match="slirp4netns's fd00::/64 lies outside"):
            s.check_subnet_ceiling(s.parse_args(["claude", "--backend", "bwrap", "--subnet6", "fd20::/64"]),
                                   {"subnet_within": ["fd20::/48"]})


def test_policy_subnet_keys(tmp_path, monkeypatch):
    """The policy's subnet, subnet6 and subnet_within are checked when it is read: a broken one stops every start."""
    good = {"version": 1, "subnet": "10.200.0.0/24", "subnet6": "fd20::/64", "subnet_within": ["10.200.0.0/16",
                                                                                              "fd20::/48"]}
    assert s.load_policy(policy_file(tmp_path, good, monkeypatch))["subnet"] == "10.200.0.0/24"
    for document, message in (({"subnet": "8.8.8.0/24"}, "not a private range"),
                              ({"subnet_within": "10.0.0.0/8", "subnet": "10.1.0.0/24"}, "subnet_within is a list"),
                              ({"subnet_within": ["10.0.0.0/8"]}, "needs subnet, the default inside them"),
                              ({"subnet_within": ["fd00::/8"], "subnet": "10.1.0.0/24"}, "needs subnet6"),
                              ({"subnet_within": ["10.0.0.0/16"], "subnet": "10.1.0.0/24"}, "lies outside subnet_within")):
        path = policy_file(tmp_path, {"version": 1, **document}, monkeypatch)
        with pytest.raises(ValueError, match=message):
            s.load_policy(path)


def test_policy_subnet_default_and_forbid(routes):
    """The policy's default applies only where nothing chose one, after the forbid check (it is no choice of
    yours); a defaults-file value counts as yours."""
    policy = {"version": 1, "subnet": "10.200.0.0/24", "subnet_within": ["10.200.0.0/16"], "forbid": ["--subnet"]}
    a = s.parse_args(["claude"])
    s.check_policy(a, policy)
    assert a.subnet == "10.200.0.0/24" and a.subnet_origin["subnet"].startswith("the administrator's policy")
    with pytest.raises(ValueError, match="--subnet is not allowed"):
        s.check_policy(s.parse_args(["claude", "--subnet", "10.200.1.0/24"]), policy)
    mine = s.parse_args(["claude"])
    s.apply_subnet_defaults(mine, {"subnet": "10.200.1.0/24"}, "defaults.json")
    with pytest.raises(ValueError, match="--subnet is not allowed"):
        s.check_policy(mine, policy)


def test_load_modes(scenario):
    modes = s.load_modes()
    if scenario == "happy":
        assert modes.NAMES == s.MODES.NAMES and modes.DEFAULT == "medium"
    elif scenario == "sad":
        with pytest.raises(ValueError, match="security mode is one of"):
            modes.check_name("none", "x")
    else:  # loaded afresh: a module of its own, not the launcher's
        assert modes is not s.MODES


def test_load_cloud_models(scenario):
    """cloud_models.py, loaded by path: the table of each agent's cloud models and its checks."""
    cloud = s.load_cloud_models()
    if scenario == "happy":
        assert cloud.known_ids() == s.CLOUD_MODELS.known_ids() and "opus" in cloud.known_ids()["claude"]
    elif scenario == "sad":
        assert cloud.effort_problem("claude", "claude-haiku-4-5", "high").endswith("start without --effort")
    else:  # a module of its own each time, the launcher's own copy untouched
        assert cloud is not s.CLOUD_MODELS and cloud.unknown_note("claude", "opus") is None


def test_cloud_model_ids(scenario, monkeypatch):
    if scenario == "happy":
        assert s.cloud_model_ids() == s.AGENT_MODELS and s.cloud_model_ids()["dsh"] == ("deepseek-flash",
                                                                                        "deepseek-v4-pro")
    elif scenario == "sad":  # a damaged table: no known names (a start with --model and --effort says why)
        def damaged():
            raise ValueError("cloud_models.json: cannot be read")
        monkeypatch.setattr(s.CLOUD_MODELS, "known_ids", damaged)
        assert s.cloud_model_ids() == {}
    else:  # every agent of the launcher, the table's order of each agent's models
        assert set(s.cloud_model_ids()) == set(s.AGENT_EFFORTS)
        assert s.cloud_model_ids()["claude"][:4] == ("fable", "opus", "sonnet", "haiku")


def test_workspace_mode(scenario):
    a = s.parse_args(["codex", "--workspace", "/tmp/a,/tmp/b", "--no-config"])
    if scenario == "happy":
        assert [s.workspace_mode(a, i) for i in (0, 1)] == ["rw", "rw"]
    elif scenario == "sad":
        a.workspace_ro = True
        assert [s.workspace_mode(a, i) for i in (0, 1)] == ["ro", "ro"]
    else:  # the security mode high: every workspace but the first
        a.mode_other_workspaces_ro = True
        assert [s.workspace_mode(a, i) for i in (0, 1)] == ["rw", "ro"]


def test_launcher_namespace(scenario, monkeypatch):
    if scenario == "happy":
        assert s.launcher_namespace().PROVIDERS is s.PROVIDERS
    elif scenario == "sad":  # what a caller replaced is what other modules see
        monkeypatch.setattr(s, "load_policy", lambda path=None: {"version": 1, "min_mode": "high"})
        assert s.launcher_namespace().load_policy()["min_mode"] == "high"
    else:
        assert s.launcher_namespace() is not s.launcher_namespace()


# --- canary files (canary.py; the supervisor's and the proxy's side in runtime.py) -------------------

CANARY_TOKEN = "AKIA" + "ABCDEFGHJ" + "EXAMPLE"


def canary_server(block=True, models=(), who=True):
    """A stand-in for ProxyServer with the canary entry of proxy.json; WHO records what it reports."""
    reported = []
    forms = [[CANARY_TOKEN, "aws", "plain"], [base64.b64encode(CANARY_TOKEN.encode()).decode(), "aws", "base64"]]
    server = SimpleNamespace(config={"canary": {"forms": forms, "names": [[CANARY_TOKEN.lower(), "aws", "plain"]],
                                                "block": block, "model_hosts": list(models)}},
                             who=SimpleNamespace(request=lambda kind, details: reported.append((kind, details)))
                             if who else None, asked_by=lambda record: {"process": {"comm": "curl"}}, logged=[])
    server.log = server.logged.append
    server.refuse = lambda client, entry, reset=False: server.logged.append(entry)
    return server, reported


def test_canary_event(scenario, tmp_path):
    path = tmp_path / ("missing/events.jsonl" if scenario == "sad" else "events.jsonl")
    for _ in range(2 if scenario == "edge" else 1):
        written = s.RUNTIME.canary_event({"event": "read", "canary": "aws"}, path)
    if scenario == "sad":
        assert written is False and not path.exists()
        return
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(lines) == (2 if scenario == "edge" else 1) and lines[0]["event"] == "read" and lines[0]["time"]
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_canary_matchers(scenario):
    server, _ = canary_server(block=scenario != "edge")
    if scenario == "sad":
        server.config = {}
    forms, names, block, models = s.RUNTIME.canary_matchers(server)
    assert s.RUNTIME.canary_matchers(server)[0] is forms  # built once
    if scenario == "sad":
        assert not forms and not names and block is True and models == set()
    else:
        assert forms.find(b"x" + CANARY_TOKEN.encode()) == {"canary": "aws", "encoding": "plain"}
        assert block is (scenario == "happy")


def test_canary_found(scenario):
    server, reported = canary_server(block=scenario != "edge", models=["api.openai.com"])
    entry = {"url": "https://evil.example/x"}
    hit = {"canary": "aws", "encoding": "plain"}
    if scenario == "happy":  # blocked
        with pytest.raises(s.RUNTIME.CanaryRefused):
            s.RUNTIME.canary_found(server, hit, "body", entry, {}, "evil.example")
        assert reported[0][1]["event"] == "send" and reported[0][1]["process"] == {"comm": "curl"}
    elif scenario == "sad":  # to the model provider: the conversation, not a leak; reported once
        for _ in range(2):
            s.RUNTIME.canary_found(server, hit, "body", entry, {}, "api.openai.com")
        assert [d["event"] for _, d in reported] == ["context"] and entry["canary"]["context"] is True
    else:  # report only
        s.RUNTIME.canary_found(server, hit, "url", entry, {}, "evil.example")
        assert entry["canary"] == {**hit, "where": "url"} and reported[0][1]["where"] == "url"


def test_canary_request(scenario):
    server, reported = canary_server()
    head = b"GET /?k=" + (CANARY_TOKEN.encode() if scenario == "sad" else b"x") + b" HTTP/1.1\r\nHost: h\r\n\r\n"
    body = [(b"raw", b"aaa" + CANARY_TOKEN.encode()[:5]), (b"raw2", CANARY_TOKEN.encode()[5:] + b"zz")] \
        if scenario == "edge" else [(b"raw", b"clean")]
    if scenario == "sad":
        with pytest.raises(s.RUNTIME.CanaryRefused) as refused:
            s.RUNTIME.canary_request(server, head, iter(body), [], {}, {}, "h")
        assert refused.value.hit["where"] == "url"
        return
    parts = s.RUNTIME.canary_request(server, head, iter(body), [], {}, {}, "h")
    if scenario == "happy":
        assert list(parts) == body and reported == []
    else:  # a token across two pieces of a body: the second never passes
        passed = []
        with pytest.raises(s.RUNTIME.CanaryRefused):
            for part in parts:
                passed.append(part)
        assert passed == body[:1]


def test_canary_unread(scenario):
    """A body in a Content-Encoding the proxy cannot undo (the user's security check 2026-12-13, P5): not sent while the
    run blocks canary tokens; recorded where it does not, and on its way to the model provider."""
    server, _ = canary_server()
    headers, body = [["Content-Encoding", "br"]], [(b"raw", b"\x8b\x07packed"), (b"raw2", b"more")]
    entry = {}
    if scenario == "happy":  # the run does not block: passed on unchanged, the record says it went unsearched
        server._canary = (*s.RUNTIME.canary_matchers(server)[:2], False, set())
        assert list(s.RUNTIME.canary_unread(server, iter(body), headers, entry, "h")) == body
        assert entry == {"canary_unread": "br"}
    elif scenario == "sad":  # the run blocks: nothing of the body passes; canary_request sends such a body here
        with pytest.raises(s.RUNTIME.CanaryRefused) as refused:
            list(s.RUNTIME.canary_unread(server, iter(body), headers, entry, "h"))
        assert refused.value.hit == {"canary": None, "encoding": "br", "where": "body", "unread": True}
        head = b"POST / HTTP/1.1\r\nHost: h\r\nContent-Encoding: zstd\r\n\r\n"
        with pytest.raises(s.RUNTIME.CanaryRefused):
            list(s.RUNTIME.canary_request(server, head, iter(body), [["Host", "h"], ["Content-Encoding", "zstd"]], {}, {}, "h"))
    else:  # the model provider's conversation is never blocked; a request without a body is none; gzip is read
        server._canary = (*s.RUNTIME.canary_matchers(server)[:3], {"h"})
        assert list(s.RUNTIME.canary_unread(server, iter(body), headers, entry, "H")) == body and entry["canary_unread"]
        assert list(s.RUNTIME.canary_unread(server, iter([(b"", b"")]), headers, {}, "other")) == [(b"", b"")]
        gzipped = [(b"z", gzip.compress(b"clean"))]
        assert list(s.RUNTIME.canary_request(server, b"POST / HTTP/1.1\r\nHost: other\r\n\r\n", iter(gzipped),
                                             [["Host", "other"], ["Content-Encoding", "gzip"]], {}, {}, "other")) == gzipped


def test_canary_refusal(scenario):
    server, _ = canary_server()
    client, agent = socket.socketpair()
    if scenario == "sad":
        client.close()  # the agent went away: the refusal is still logged
    refused = s.RUNTIME.CanaryRefused({"canary": "aws", "encoding": "base64", "where": "body"})
    s.RUNTIME.canary_refusal(server, client, refused, {"url": "https://x/" if scenario != "edge" else None})
    record = server.logged[-1]
    assert record["event"] == "denied" and "canary token (aws, base64) in the request's body" in record["reason"]
    if scenario != "sad":
        assert agent.recv(4096).startswith(b"HTTP/1.1 403 Forbidden")
    client.close()
    agent.close()


def test_canary_sni(scenario):
    server, reported = canary_server(block=scenario != "edge")
    name = {"happy": f"{CANARY_TOKEN.lower()}.evil.example", "sad": "api.github.com",
            "edge": f"{CANARY_TOKEN}.evil.example"}[scenario]
    refused = s.RUNTIME.canary_sni(server, Mock(), name, {"connection": 1})
    assert refused is (scenario == "happy")
    assert len(reported) == (0 if scenario == "sad" else 1)
    if scenario == "happy":
        assert server.logged[-1]["canary"]["where"] == "sni"


def test_canary_push(scenario):
    server, reported = canary_server(who=scenario != "edge")
    entry = {"url": "https://git.example/x"}
    s.RUNTIME.canary_push(server, {"ok": False, "canary": [] if scenario == "sad" else ["aws"]}, entry, {})
    if scenario == "sad":
        assert reported == [] and "canary" not in entry
    else:
        assert entry["canary"] == {"canary": "aws", "where": "push"}
        assert [d["source"] for _, d in reported] == ([] if scenario == "edge" else ["push"])


def test_load_canary_module(scenario):
    module = s.load_canary_module()
    if scenario == "happy":
        assert module.CATEGORIES == ("credentials", "home", "workspace")
    elif scenario == "sad":
        with pytest.raises(ValueError):
            module.parse_categories("nope")
    else:
        assert module is not s.load_canary_module()  # loaded fresh each time, like the other modules


def test_load_safeguards_module(scenario):
    module = s.load_safeguards_module()
    if scenario == "happy":
        assert {"firewall", "dns", "canary", "oom"} <= set(module.KINDS)
        assert module.record("dns", "x.example", "not allowed", "sandbox-ai net allow x.example")["level"] == "warning"
    elif scenario == "sad":
        entry = module.record("no-such-kind", "?", "?", "")  # an unknown kind is a warning, never an error
        assert entry["level"] == "warning" and entry["kind"] == "no-such-kind"
    else:
        assert module is s.load_safeguards_module()  # loaded once: the watch thread keeps using the same module


def test_start_safeguards(scenario, tmp_path, capsys):
    a = SimpleNamespace(probe=False, run_id="claude-contract", log_dir=tmp_path, control_dir=None)
    cfg = {"env": {"API_TOKEN": "tok-contract-123456", "PLAIN": "shown"}, "secret_names": []}
    if scenario == "happy":  # a watch writing safeguards.jsonl, the token's value redacted
        watch = s.start_safeguards(a, None, cfg)
        try:
            assert watch is not None and set(watch.redact.values) == {"tok-contract-123456"}
        finally:
            watch.stop()
    elif scenario == "sad":  # a probe keeps no records
        assert s.start_safeguards(SimpleNamespace(**{**vars(a), "probe": True}), None, cfg) is None
    else:  # a watch that cannot start never fails the launch
        bad = SimpleNamespace(**{**vars(a), "log_dir": object()})
        assert s.start_safeguards(bad, None, cfg) is None
        assert "safeguards: not recorded" in capsys.readouterr().err


def test_safeguard_event(scenario, tmp_path):
    if scenario == "happy":  # one bounded line for the launcher's watch, the secret in WHY redacted
        rt.safeguard_event("mode", "net allow", 'widens the mode {"api_key": "k-1"}', directory=tmp_path, rule="r")
        entry = json.loads((tmp_path / rt.SAFEGUARD_FILE).read_text())
        assert entry["kind"] == "mode" and entry["rule"] == "r" and "k-1" not in entry["why"]
        assert stat.S_IMODE((tmp_path / rt.SAFEGUARD_FILE).stat().st_mode) == 0o600
    elif scenario == "sad":  # no control directory: nothing, no exception
        rt.safeguard_event("guard", "x", "y", directory=tmp_path / "missing")
        assert not (tmp_path / "missing").exists()
    else:  # a full file takes no more lines; a link in its place is never followed
        (tmp_path / rt.SAFEGUARD_FILE).write_bytes(b"x" * rt.SAFEGUARD_LIMIT)
        rt.safeguard_event("guard", "x", "y", directory=tmp_path)
        assert (tmp_path / rt.SAFEGUARD_FILE).stat().st_size == rt.SAFEGUARD_LIMIT
        other = tmp_path / "other"
        other.mkdir()
        target = tmp_path / "target"
        (other / rt.SAFEGUARD_FILE).symlink_to(target)
        rt.safeguard_event("guard", "x", "y", directory=other)
        assert not target.exists()


def test_plant_canaries(scenario, tmp_path):
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    a = s.parse_args(["codex", "--no-config", "-w", str(tmp_path / "w")] +
                     {"happy": [], "sad": ["--no-canaries"], "edge": ["--canaries", "home"]}[scenario])
    a.canary_categories, a.run_id, a.kit_mounts = s.load_canary_module().categories(a), "codex-contract", []
    with contextlib.ExitStack() as cleanup:
        plan = s.plant_canaries(a, home, cleanup)
        if scenario == "sad":
            assert plan is None and not any(home.iterdir())
            return
        assert (home / (".aws/credentials" if scenario == "happy" else ".kube/config")).exists()
    assert not any(home.iterdir())  # removed with the cleanup (a throwaway HOME)


def test_mode_refusal(scenario):
    high = {"name": "high", "refuses": ["--allow", "--allow-host", "--allow-tcp"], "approval_scope": "run"}
    if scenario == "happy":
        assert s.RUNTIME.mode_refusal(high, {"op": "revoke", "https": ["192.0.2.1/32"]}) is None
        assert s.RUNTIME.mode_refusal(None, {"op": "allow", "https": ["192.0.2.1/32"]}) is None
    elif scenario == "sad":
        assert "--allow-tcp widens the security mode high" in s.RUNTIME.mode_refusal(
            high, {"op": "allow", "tcp": [["192.0.2.1", 22]]})
    else:  # empty fields open nothing
        assert s.RUNTIME.mode_refusal(high, {"op": "allow", "nets": [], "https": [], "tcp": []}) is None
        # an --api-key's own host (its addresses alone, a key the proxy has): as at the start
        keyed = {"op": "allow", "https": ["192.0.2.1"], "api_key_hosts": ["openrouter.ai"],
                 "api_key_https": ["192.0.2.1"]}
        assert s.RUNTIME.mode_refusal(high, keyed, ["openrouter.ai"]) is None
        assert "--allow-host widens" in s.RUNTIME.mode_refusal(high, keyed)  # no key given to the proxy
        assert "--allow-host widens" in s.RUNTIME.mode_refusal(high, {**keyed, "https": ["192.0.2.1", "198.51.100.7"]},
                                                               ["openrouter.ai"])  # another address with it


def test_api_key_addresses_only(scenario):
    request = {"https": ["192.0.2.1"], "api_key_hosts": ["OpenRouter.ai."], "api_key_https": ["192.0.2.1", "192.0.2.2"]}
    if scenario == "happy":
        assert s.RUNTIME.api_key_addresses_only(request, ["openrouter.ai"]) is True
    elif scenario == "sad":
        assert s.RUNTIME.api_key_addresses_only(request, ["other.example"]) is False
        assert s.RUNTIME.api_key_addresses_only({**request, "https": ["192.0.2.9"]}, ["openrouter.ai"]) is False
    else:
        assert s.RUNTIME.api_key_addresses_only({**request, "api_key_hosts": []}, ["openrouter.ai"]) is False
        assert s.RUNTIME.api_key_addresses_only({**request, "api_key_https": "192.0.2.1"}, ["openrouter.ai"]) is False


def test_narrowest_scope(scenario):
    if scenario == "happy":
        assert s.RUNTIME.narrowest_scope("always", "run") == "run"
    elif scenario == "sad":
        assert s.RUNTIME.narrowest_scope("always", None) == "once"
    else:
        assert s.RUNTIME.narrowest_scope("always") == "always"
TAINT_RULES = {"version": 1, "untrusted": [{"id": "web", "server": "web", "tool": "fetch"},
                                           {"id": "news", "host": "news.example"}],
               "mcp": [{"id": "write-tainted", "server": "files", "tool": "write_file", "decision": "ask",
                        "when": {"tainted": True}},
                       {"id": "fs-write", "server": "files", "tool": "write_file", "decision": "ask"}]}


def test_provider_hosts(scenario):
    if scenario == "happy":
        assert s.provider_hosts(s.parse_args(["codex"])) == ["api.openai.com", "chatgpt.com", "auth.openai.com"]
    elif scenario == "sad":  # another agent's provider is no provider of this run
        assert "api.openai.com" not in s.provider_hosts(s.parse_args(["opencode"]))
    else:  # --frontier adds both, once each
        hosts = s.provider_hosts(s.parse_args(["claude", "--frontier"]))
        assert "api.openai.com" in hosts and len(hosts) == len(set(hosts))


def test_relay_definitions(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    (tmp_path / "cfg/sandbox-ai").mkdir(parents=True)
    path = tmp_path / "cfg/sandbox-ai/mcp.json"
    path.write_text(json.dumps({"clock": {"image": "docker.io/mcp/time@sha256:" + "b" * 64}}))
    a = s.parse_args(["codex"])
    if scenario == "happy":  # yours, and the start's helpers beside them
        a.helper_definitions = {"helper-x": {"helper": "codex", "workspace": "/w"}}
        assert {"clock", "helper-x"} <= set(s.relay_definitions(a))
    elif scenario == "sad":  # a damaged mcp.json: None (each caller decides what that means)
        path.write_text("{not json")
        assert s.relay_definitions(a) is None
    else:  # read once per start: a change meanwhile is the next start's
        first = s.relay_definitions(a)
        path.write_text(json.dumps({}))
        assert s.relay_definitions(a) is first and "clock" in first


def test_mcp_sandboxed(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    (tmp_path / "cfg/sandbox-ai").mkdir(parents=True)
    path = tmp_path / "cfg/sandbox-ai/mcp.json"
    path.write_text(json.dumps({
        "clock": {"image": "docker.io/mcp/time@sha256:" + "b" * 64},
        "burp": {"image": "ghcr.io/c0decave/sandbox-ai-mcp-burp@sha256:" + "c" * 64,
                 "endpoint": "http://127.0.0.1:9876/mcp", "network": "none"}}))
    a = s.parse_args(["codex"])
    if scenario == "happy":  # an image server, the demo (a command server): sandboxes of their own
        assert s.mcp_sandboxed(a, "clock") and s.mcp_sandboxed(a, "demo")
    elif scenario == "sad":  # one reached at its endpoint, an unknown name
        assert not s.mcp_sandboxed(a, "burp") and not s.mcp_sandboxed(a, "nope")
    else:  # definitions that cannot be read: none is
        path.write_text("{not json")
        assert not s.mcp_sandboxed(s.parse_args(["codex"]), "clock")


def test_mcp_reaches_on_its_own(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    (tmp_path / "cfg/sandbox-ai").mkdir(parents=True)
    (tmp_path / "cfg/sandbox-ai/mcp.json").write_text(json.dumps({
        "fetch": {"image": "docker.io/mcp/fetch@sha256:" + "a" * 64, "network": "full"},
        "clock": {"image": "docker.io/mcp/time@sha256:" + "b" * 64}}))
    a = s.parse_args(["codex"])
    if scenario == "happy":  # an image server with network: no supervisor of its own, the run's relay holds the cut
        assert s.mcp_reaches_on_its_own(a, "fetch") is True
    elif scenario == "sad":  # no network, a command server (its own supervisor), an unknown name
        assert not any(s.mcp_reaches_on_its_own(a, name) for name in ("clock", "demo", "nope"))
    else:  # a damaged mcp.json: counted as one that reaches the network (the cut refuses rather than lets through)
        (tmp_path / "cfg/sandbox-ai/mcp.json").write_text("{not json")
        assert s.mcp_reaches_on_its_own(s.parse_args(["codex"]), "fetch") is True


def test_the_definitions_for_the_relays_network_mark_are_read_once_per_start(tmp_path, monkeypatch):
    """Core review fix 2bb86ca99 (kill switch): the MCP definitions behind the relays' network mark were read again for
    every server, so an mcp.json changed while a start was being put together gave the relays of one run different
    answers (one server marked as reaching the network, the next one not). One start reads them once."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    (tmp_path / "cfg/sandbox-ai").mkdir(parents=True)
    path = tmp_path / "cfg/sandbox-ai/mcp.json"
    path.write_text(json.dumps({"fetch": {"image": "docker.io/mcp/fetch@sha256:" + "a" * 64, "network": "full"}}))
    a = s.parse_args(["codex"])
    assert s.mcp_reaches_on_its_own(a, "fetch") is True
    path.write_text(json.dumps({"fetch": {"image": "docker.io/mcp/fetch@sha256:" + "a" * 64}}))  # changed meanwhile
    assert s.mcp_reaches_on_its_own(a, "fetch") is True, "the same start: the same definitions"
    assert s.mcp_reaches_on_its_own(s.parse_args(["codex"]), "fetch") is False, "the next start reads them anew"


def test_mcp_relay_config(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    mine = tmp_path / "mine.json"
    mine.write_text(json.dumps(TAINT_RULES))
    a = s.parse_args(["codex", "--rules", str(mine)])
    if scenario == "happy":  # only the rules for tainted runs: the server's own gateway has the others
        config = s.mcp_relay_config(a, "files")
        assert config["server"] == "files" and [r["id"] for r in config["rules"][0]["mcp"]] == ["write-tainted"]
        assert config["rules"][0]["untrusted"] == []
    elif scenario == "sad":  # nothing for a server no rule names (and no definition: its roots/list is asked too)
        other = s.mcp_relay_config(a, "other")
        assert {k: v for k, v in other.items() if k != "tools_pin"} == {
            "server": "other", "rules": [], "server_requests": "ask", "request_rules": [], "remembered_requests": [],
            "redact_activity": False, "call_timeout": 655}  # (an unanswered call ends at the relay: G-15)
    else:  # a tool source of the server travels, a host source does not
        assert [e["id"] for e in s.mcp_relay_config(a, "web")["rules"][0]["untrusted"]] == ["web"]


def test_start_mcp_relays(scenario, tmp_path, capsys):
    directory = Path(tempfile.mkdtemp(prefix="relays-", dir="/tmp"))
    try:
        if scenario == "sad":  # no server: no relay, no directory
            assert rt.start_mcp_relays({}, run_dir=directory / "run", upstream_dir=directory / "up") == []
            assert not (directory / "run").exists()
            return
        relays = {"web": {"server": "web", "rules": []}}
        threads = rt.start_mcp_relays(relays, run_dir=directory / "run", upstream_dir=directory / "up",
                                      log=directory / "calls.jsonl")
        assert len(threads) == 1 and (directory / "run/web/server.sock").exists()
        assert stat.S_IMODE((directory / "run/web").stat().st_mode) == 0o755
        if scenario == "edge":  # the server's own socket is gone: the agent's connection ends, the relay stays
            with socket.socket(socket.AF_UNIX) as client:
                client.settimeout(10)
                client.connect(str(directory / "run/web/server.sock"))
                # The relay may close the connection before all of it is sent: that is what this case expects.
                with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                    client.sendall(b'{"jsonrpc": "2.0", "id": 1, "method": "tools/list"}\n')
                    client.shutdown(socket.SHUT_WR)
                    while client.recv(65536):
                        pass
            assert threads[0].is_alive() and "MCP server failed" in capsys.readouterr().err
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def test_connect_socket_file(scenario, tmp_path):
    """The relay reaches a server's socket without following a link the server put in its directory."""
    directory = Path(tempfile.mkdtemp(prefix="csf-", dir="/tmp"))
    try:
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(str(directory / "server.sock"))
        listener.listen(1)
        with listener, socket.socket(socket.AF_UNIX) as client:
            if scenario == "happy":
                rt.connect_socket_file(client, str(directory / "server.sock"))
                listener.accept()[0].close()
            elif scenario == "sad":  # a link to the socket (or to the supervisor's control socket): refused
                (directory / "link.sock").symlink_to(directory / "server.sock")
                with pytest.raises(OSError, match="no socket"):
                    rt.connect_socket_file(client, str(directory / "link.sock"))
                (directory / "file").write_text("")
                with pytest.raises(OSError, match="no socket"):
                    rt.connect_socket_file(client, str(directory / "file"))
            else:  # a name in a directory given as a descriptor (a server attached during the run)
                fd = os.open(directory, os.O_PATH | os.O_DIRECTORY)
                try:
                    rt.connect_socket_file(client, "server.sock", fd)
                finally:
                    os.close(fd)
                listener.accept()[0].close()
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def fake_mcp_upstream(directory):
    """An MCP server's socket in DIRECTORY (as the server's sandbox listens): answers each request line with a result
    that names the method; (thread, stop)."""
    listener = rt.listen_unix(str(directory / "server.sock"))
    listener.settimeout(0.2)
    stop = threading.Event()

    def serve():
        while not stop.is_set():
            try:
                connection, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            def answer(connection=connection):
                with connection:
                    for line in connection.makefile("rb"):
                        request = json.loads(line)
                        if "id" in request:
                            reply = {"jsonrpc": "2.0", "id": request["id"],
                                     "result": {"tools": [{"name": "echo", "inputSchema": {"type": "object"}}]}
                                     if request["method"] == "tools/list" else {"method": request["method"]}}
                            connection.sendall((json.dumps(reply) + "\n").encode())
            threading.Thread(target=answer, daemon=True).start()
        listener.close()
    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    return thread, stop


def mcp_request(path, message, timeout=10):
    """One request to the relay at PATH as the agent's bridge sends it; the answer (dict), or None if cut."""
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(timeout)
        client.connect(str(path))
        client.sendall((json.dumps(message) + "\n").encode())
        line = client.makefile("rb").readline()
        return json.loads(line) if line else None


def test_component_control(scenario, tmp_path):
    """op "component" (sandbox-ai browser start, browser_live.py): the policy and the run's mode refuse as for net
    allow; a port the component needs that a program of the sandbox listens on already is refused; the run's CA is
    shared only when asked; "ready" is one look."""
    ca = tmp_path / "ca"
    ca.mkdir()
    (ca / "ca.pem").write_text("-----BEGIN CERTIFICATE-----\nx\n-----END CERTIFICATE-----\n")
    if scenario == "happy":
        saved, rt.CA_DIR = rt.CA_DIR, ca
        try:
            assert rt.component_control({"action": "add", "component": "browser", "ports": [9222], "ca": True},
                                        directory=tmp_path, opened=lambda *a: False) == {"ok": True, "ca": True}
        finally:
            rt.CA_DIR = saved
        assert (tmp_path / "browser-ca.pem").exists()
        assert rt.component_control({"action": "ready", "component": "browser", "port": 9222},
                                    opened=lambda *a: True)["ready"] is True
    elif scenario == "sad":
        for request, kwargs, why in (
                ({"action": "add", "component": "browser"}, {"forbid": ["--browser"]}, "administrator's policy"),
                ({"action": "add", "component": "browser"}, {"mode": {"name": "high", "refuses": ["--browser"]}},
                 "security mode high"),
                ({"action": "add", "component": "browser", "ports": [9222]}, {"opened": lambda *a: True},
                 "in use already"),
                ({"action": "add", "component": "gui"}, {}, "a component is one of"),
                ({"action": "start", "component": "browser"}, {}, "add, ready or remove")):
            with pytest.raises(ValueError, match=why):
                rt.component_control(request, directory=tmp_path, **kwargs)
    else:
        with pytest.raises(ValueError, match="a port"):
            rt.component_control({"action": "add", "component": "browser", "ports": [True]}, directory=tmp_path,
                                 opened=lambda *a: False)
        assert rt.component_control({"action": "remove", "component": "browser"}) == {"ok": True}
        assert rt.component_control({"action": "add", "component": "browser"}, directory=tmp_path,
                                    opened=lambda *a: False) == {"ok": True, "ca": False}


def test_live_components(scenario):
    """What a human may add to the run while it runs (run.json components_live): an agent's Podman sandbox here."""
    if scenario == "happy":
        assert s.live_components(s.parse_args(["claude", "--backend", "podman"])) == ["browser", "service"]
    elif scenario == "sad":
        assert s.live_components(s.parse_args(["claude", "--backend", "bwrap"])) == []
    else:
        a = s.parse_args(["claude", "--backend", "podman", "--podman-url", "ssh://h/run/podman.sock"])
        assert s.live_components(a) == []


def test_mcp_control(scenario, tmp_path, monkeypatch):
    """mcp-open hands the relay a descriptor of the server's socket directory: the agent reaches the server through
    the run's relay at once (and mcp-calls.jsonl says so); mcp-close cuts it; policy, mode and odd requests refuse.
    The descriptor must be a detached clone (detached_root): a host directory's own is refused (finding M4)."""
    if scenario == "sad":
        with pytest.raises(ValueError, match="no detached copy"):
            plain = os.open(tmp_path, os.O_PATH | os.O_DIRECTORY)
            try:
                rt.mcp_control({"op": "mcp-open", "name": "web", "relay": {"server": "web"}},
                               rt.McpRelays(run_dir=tmp_path / "r", live=True), [plain])
            finally:
                os.close(plain)
    # Here the test's own folders stand in for the clone (open_tree needs the sandbox's namespaces).
    monkeypatch.setattr(rt, "detached_root", lambda fd: True)
    base = Path(tempfile.mkdtemp(prefix="mcpc-", dir="/tmp"))
    upstream = base / "up"
    upstream.mkdir()
    thread, stop = fake_mcp_upstream(upstream)
    relays = rt.McpRelays(run_dir=base / "run", log=base / "calls.jsonl", live=True)
    fd = os.open(upstream, os.O_PATH | os.O_DIRECTORY)
    try:
        if scenario == "happy":
            fds = [fd]
            answer = rt.mcp_control({"op": "mcp-open", "name": "web", "relay": {"server": "web", "rules": []}},
                                    relays, fds)
            fd = None  # taken over (closed with the relay)
            assert answer["opened"] and fds == [] and answer["servers"] == ["web"]
            reply = mcp_request(base / "run/web/server.sock", {"jsonrpc": "2.0", "id": 7, "method": "tools/list"})
            assert reply["id"] == 7 and reply["result"]["tools"][0]["name"] == "echo"
            assert rt.mcp_control({"op": "mcp-list"}, relays, [])["servers"] == ["web"]
            again = os.open(upstream, os.O_PATH | os.O_DIRECTORY)
            assert rt.mcp_control({"op": "mcp-open", "name": "web", "relay": {"server": "web"}}, relays,
                                  [again])["already"]  # closed by the relays: not leaked
            with pytest.raises(OSError):
                os.fstat(again)
            events = [json.loads(line).get("event") for line in (base / "calls.jsonl").read_text().splitlines()]
            assert "attached" in events
        elif scenario == "sad":
            for request, fds, why, kwargs in (
                    ({"op": "mcp-open", "name": "web", "relay": {"server": "web"}}, [fd], "policy",
                     {"forbid": ["--mcp"]}),
                    ({"op": "mcp-open", "name": "web", "relay": {"server": "web"}}, [fd], "security mode high",
                     {"mode": {"name": "high", "refuses": ["--mcp"]}}),
                    ({"op": "mcp-open", "name": "web", "relay": {"server": "web"}}, [], "one descriptor", {}),
                    ({"op": "mcp-open", "name": "../x", "relay": {}}, [fd], "1-32 letters", {}),
                    ({"op": "mcp-open", "name": "web", "relay": {"server": "other"}}, [fd], "configuration", {})):
                with pytest.raises(ValueError, match=why):
                    rt.mcp_control(request, relays, list(fds), **kwargs)
            assert relays.names() == [] and not (base / "run/web").exists()
            with pytest.raises(ValueError, match="relays no MCP servers"):
                rt.mcp_control({"op": "mcp-list"}, None, [])
            old = rt.McpRelays(run_dir=base / "old", live=False)  # an older start: no read-only place for the agent
            with pytest.raises(ValueError, match="older version"):
                rt.mcp_control({"op": "mcp-open", "name": "web", "relay": {"server": "web"}}, old,
                               [os.open(upstream, os.O_PATH | os.O_DIRECTORY)])
        else:  # closed: the agent's open connection is cut, the socket goes, a new connection is refused
            rt.mcp_control({"op": "mcp-open", "name": "web", "relay": {"server": "web", "rules": []}}, relays, [fd])
            fd = None
            client = socket.socket(socket.AF_UNIX)
            client.settimeout(10)
            client.connect(str(base / "run/web/server.sock"))
            client.sendall(b'{"jsonrpc": "2.0", "id": 1, "method": "ping"}\n')
            stream = client.makefile("rb")
            assert json.loads(stream.readline())["result"] == {"method": "ping"}
            assert rt.mcp_control({"op": "mcp-close", "name": "web"}, relays, []) == {"ok": True, "closed": True,
                                                                                       "servers": []}
            assert stream.readline() == b""  # cut
            client.close()
            assert not (base / "run/web").exists()
            assert rt.mcp_control({"op": "mcp-close", "name": "web"}, relays, [])["closed"] is False
            events = [json.loads(line).get("event") for line in (base / "calls.jsonl").read_text().splitlines()]
            assert events[-1] == "detached"
    finally:
        if fd is not None:
            with contextlib.suppress(OSError):
                os.close(fd)
        for name in relays.names():
            relays.detach(name)
        stop.set()
        thread.join(5)
        shutil.rmtree(base, ignore_errors=True)


HOOK_RULES = {"version": 1, "untrusted": [{"id": "search", "agent": "claude", "tool": "WebSearch"}],
              "tool": [{"id": "no-curl", "tool": "Bash", "args": {"command": {"pattern": "(?s).*curl.*"}},
                        "decision": "deny"}]}


def test_hook_value(scenario):
    if scenario == "happy":
        assert rt.hook_value({"command": "ls", "n": [1, None]}) == {"command": "ls", "n": [1, None]}
    elif scenario == "sad":  # too large to check: unknown to the rules, never cut short
        assert rt.hook_value("x" * (rt.HOOK_VALUE_LIMIT + 1)) == {"sandbox-ai": "too large",
                                                                  "length": rt.HOOK_VALUE_LIMIT + 1}
    else:
        deep = []
        for _ in range(40):
            deep = [deep]
        assert "too large" in json.dumps(rt.hook_value(deep))


def test_hook_client(scenario, tmp_path):
    message = json.dumps({"tool_name": "Bash", "tool_input": {"command": "curl x" if scenario == "sad" else "ls"},
                          "cwd": "/work"}).encode()
    path, stop = Path(tempfile.mkdtemp(prefix="hookc-", dir="/tmp")) / "s.sock", threading.Event()
    try:
        if scenario != "edge":
            rt.start_hook_server({"rules": [{"name": "r", **HOOK_RULES}]}, path=path, stop=stop)
        stderr = io.StringIO()
        status = rt.hook_client("claude", "PreToolUse", stdin=io.BytesIO(message), stderr=stderr, socket_path=path,
                                timeout=20)
        if scenario == "happy":
            assert status == 0 and stderr.getvalue() == ""
        elif scenario == "sad":
            assert status == 2 and "no-curl" in stderr.getvalue()
        else:  # no supervisor: refused, never let through
            assert status == 2 and "could not be checked" in stderr.getvalue()
    finally:
        stop.set()
        shutil.rmtree(path.parent, ignore_errors=True)


def test_start_hook_server(scenario, tmp_path):
    path = Path(tempfile.mkdtemp(prefix="hooks-", dir="/tmp")) / "hooks" / "decide.sock"
    taint, stop = rt.Taint(), threading.Event()
    try:
        rules = HOOK_RULES if scenario != "sad" else {"version": 1}
        thread = rt.start_hook_server({"rules": [{"name": "r", **rules}]}, taint=taint, path=path,
                                      log=tmp_path / "tools.jsonl", stop=stop)
        assert thread.is_alive() and path.exists() and stat.S_IMODE(path.stat().st_mode) == 0o600  # the agent's user alone (SAI-22)
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o755
        tool = "WebSearch" if scenario == "edge" else "Bash"
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(20)
            client.connect(str(path))
            client.sendall(json.dumps({"agent": "claude", "event": "PreToolUse", "tool": tool,
                                       "input": {"command": "curl x"}}).encode() + b"\n")
            answer = json.loads(client.makefile("rb").readline())
        record = json.loads((tmp_path / "tools.jsonl").read_text().splitlines()[-1])
        if scenario == "happy":
            assert answer["decision"] == "deny" and record["rule"] == "no-curl"
        elif scenario == "sad":  # no tool rules: allowed, still logged
            assert answer["decision"] == "allow" and record["decision"] == "allow"
        else:  # an untrusted tool: the run is tainted before the tool runs
            assert answer["decision"] == "allow" and taint.shown()["source"]["rule"] == "search"
    finally:
        stop.set()
        thread.join(5)
        assert not thread.is_alive()  # STOP ends it
        shutil.rmtree(path.parent.parent, ignore_errors=True)


def test_hooks_active(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    mine = tmp_path / "mine.json"
    mine.write_text(json.dumps(HOOK_RULES if scenario != "edge" else {"version": 1, "defaults": {"tool": "ask"}}))
    if scenario == "happy":
        assert s.hooks_active(s.parse_args(["claude", "--rules", str(mine)]))
    elif scenario == "sad":  # rules for HTTP and MCP only, or no agent at all (a probe)
        github = tmp_path / "github.json"
        github.write_text(json.dumps(GH_RULES))
        assert not s.hooks_active(s.parse_args(["claude", "--rules", str(github)]))
        assert not s.hooks_active(s.parse_args(["claude", "--rules", str(mine), "--probe"]))
    else:  # a default other than allow is enough; an audit ruleset never switches them on
        assert s.hooks_active(s.parse_args(["codex", "--rules", str(mine)]))
        audit = tmp_path / "audit.json"
        audit.write_text(json.dumps({"version": 1, "mode": "audit", "tool": [{"id": "x", "tool": "Bash",
                                                                              "decision": "ask"}]}))
        assert not s.hooks_active(s.parse_args(["claude", "--rules", str(audit)]))


def test_tool_rules_of(scenario):
    defaults = {"http": "allow", "mcp": "allow", "tool": "allow"}
    if scenario == "happy":
        assert s.tool_rules_of({"tool": [{"id": "x"}], "defaults": defaults})
    elif scenario == "sad":  # HTTP and MCP rules only
        assert not s.tool_rules_of({"tool": [], "http": [{"id": "x"}], "defaults": defaults, "untrusted": []})
    else:  # a tool default, or an untrusted tool's results
        assert s.tool_rules_of({"tool": [], "defaults": {**defaults, "tool": "ask"}})
        assert s.tool_rules_of({"tool": [], "defaults": defaults, "untrusted": [{"id": "w", "agent": "WebFetch"}]})


def test_audit_tool_notes(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    audit = tmp_path / "audit.json"
    audit.write_text(json.dumps({"version": 1, "mode": "audit", "tool": [{"id": "x", "tool": "Bash", "decision": "ask"}]}))
    if scenario == "happy":  # alone: its tool rules record nothing, said
        [note] = s.audit_tool_notes(s.parse_args(["claude", "--rules", str(audit)]))
        assert "audit.json" in note and "record nothing" in note
    elif scenario == "sad":  # beside an enforcing ruleset with tool rules: recorded, nothing to say
        mine = tmp_path / "mine.json"
        mine.write_text(json.dumps(HOOK_RULES))
        assert s.audit_tool_notes(s.parse_args(["claude", "--rules", str(audit), "--rules", str(mine)])) == []
    else:  # a probe runs no agent
        assert s.audit_tool_notes(s.parse_args(["claude", "--rules", str(audit), "--probe"])) == []


def test_hooks_config(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    mine = tmp_path / "mine.json"
    mine.write_text(json.dumps(HOOK_RULES))
    if scenario == "happy":
        config = s.hooks_config(s.parse_args(["claude", "--rules", str(mine)]))
        assert [r["id"] for r in config["rules"][0]["tool"]] == ["no-curl"]
        assert config["rules"][0]["untrusted"][0]["id"] == "search" and config["rules"][0]["defaults"] == {"tool": "allow"}
    elif scenario == "sad":
        assert s.hooks_config(s.parse_args(["claude"])) is None
    else:  # only the rulesets with something for the agent's tools, and only their tool part
        github = tmp_path / "github.json"
        github.write_text(json.dumps(GH_RULES))
        config = s.hooks_config(s.parse_args(["claude", "--rules", str(github), "--rules", str(mine)]))
        assert [r["name"] for r in config["rules"]] == ["--rules mine.json"] and "http" not in config["rules"][0]


def test_hook_files(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    mine = tmp_path / "mine.json"
    mine.write_text(json.dumps(HOOK_RULES))
    a = s.parse_args([{"happy": "claude", "sad": "opencode", "edge": "codex"}[scenario], "--rules", str(mine)])
    files = s.hook_files(a)
    if scenario == "happy":
        settings = json.loads(files["claude-code/managed-settings.json"])
        assert settings["allowManagedHooksOnly"] is True and set(settings["hooks"]) == {"PreToolUse", "PostToolUse"}
    elif scenario == "sad":
        assert list(files) == ["opencode-hooks.js"] and "--internal-hook" in files["opencode-hooks.js"]
    else:
        requirements = tomllib.loads(files["codex/requirements.toml"])
        assert requirements["allow_managed_hooks_only"] is True and requirements["features"]["hooks"] is True


def test_hook_mount(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    mine = tmp_path / "mine.json"
    mine.write_text(json.dumps(HOOK_RULES))
    if scenario == "happy":
        assert s.hook_mount(s.parse_args(["codex", "--rules", str(mine)]), tmp_path) == (tmp_path / "codex",
                                                                                          "/etc/codex")
    elif scenario == "sad":
        assert s.hook_mount(s.parse_args(["claude"]), tmp_path) is None
    else:  # OpenCode's plugin lies in the session directory, mounted anyway; Hermes' managed scope always
        assert s.hook_mount(s.parse_args(["opencode", "--rules", str(mine)]), tmp_path) is None
        assert s.hook_mount(s.parse_args(["hermes"]), tmp_path) == (tmp_path / "hermes", "/etc/hermes")


def test_agent_call(scenario):
    if scenario == "happy":  # an agent's own names as Claude Code's: one rule holds for all
        assert rt.agent_call("qwen", "run_shell_command", {"command": "ls"}) == ("Bash", {"command": "ls"})
        assert rt.agent_call("opencode2", "edit", {"path": "a", "oldString": "x", "newString": "y"}) == \
            ("Edit", {"file_path": "a", "old_string": "x", "new_string": "y"})
        assert rt.agent_call("goose", "developer__edit", {"path": "a", "before": "x", "after": "y"}) == \
            ("Edit", {"file_path": "a", "old_string": "x", "new_string": "y"})
    elif scenario == "sad":  # a name it does not know stays as given (an MCP tool), arguments that are no object too
        assert rt.agent_call("pi", "mcp__docs__search", {"q": 1}) == ("mcp__docs__search", {"q": 1})
        assert rt.agent_call("pi", "bash", "ls") == ("Bash", "ls")
        assert rt.agent_call("claude", "Bash", {"command": "x"}) == ("Bash", {"command": "x"})
        with pytest.raises(ValueError, match="file_path twice"):  # one argument under both names, two values
            rt.agent_call("pi", "read", {"path": "/etc/shadow", "file_path": "/work/a"})
    else:  # Hermes' patch in its V4A mode is apply_patch; one URL of web_extract is the url, several stay a list
        assert rt.agent_call("hermes", "patch", {"mode": "patch", "patch": "P"}) == ("apply_patch", {"mode": "patch",
                                                                                                "command": "P"})
        assert rt.agent_call("hermes", "web_extract", {"urls": ["u"]}) == ("WebFetch", {"url": "u"})
        assert rt.agent_call("hermes", "web_extract", {"urls": ["u", "v"]}) == ("WebFetch", {"url": ["u", "v"]})


def test_managed_hook_groups(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    mine = tmp_path / "mine.json"
    mine.write_text(json.dumps(HOOK_RULES))
    if scenario == "happy":
        groups = s.managed_hook_groups(s.parse_args(["qwen", "--rules", str(mine)]))
        assert set(groups) == {"PreToolUse", "PostToolUse"}
        assert groups["PreToolUse"][0]["hooks"][0]["command"].endswith("--internal-hook qwen PreToolUse")
    elif scenario == "sad":  # no rules for the agent's own tools, no approved kit hooks: none
        assert s.managed_hook_groups(s.parse_args(["qwen"])) is None
    else:  # no agent runs in a probe
        assert s.managed_hook_groups(s.parse_args(["hermes", "--rules", str(mine), "--probe"])) is None


def test_module_hooks(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    mine = tmp_path / "mine.json"
    mine.write_text(json.dumps(HOOK_RULES))
    if scenario == "happy":
        assert s.module_hooks(s.parse_args(["pi", "--rules", str(mine)])) == {"rules": True, "modules": []}
    elif scenario == "sad":
        assert s.module_hooks(s.parse_args(["opencode2"])) is None
    else:  # approved kit modules alone (no rules): loaded, never checked
        a = s.parse_args(["opencode2"])
        a.kit_hooks = [{"trusted": True, "errors": [], "target": "/sandbox/session/kits/hooks/1",
                        "plugins": ["guard.mjs"], "groups": {}}]
        assert s.module_hooks(a) == {"rules": False, "modules": ["/sandbox/session/kits/hooks/1/guard.mjs"]}


def test_check_agent_hooks(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    mine = tmp_path / "mine.json"
    mine.write_text(json.dumps(HOOK_RULES))
    if scenario == "happy":  # a start of the agent itself, a helper's server, no rules: nothing to say
        s.check_agent_hooks(s.parse_args(["qwen", "--rules", str(mine)]))
        s.check_agent_hooks(s.parse_args(["pi", "--binary", "/bin/bash"]))
        s.check_agent_hooks(s.parse_args(["claude", "--rules", str(mine), "--binary", "/bin/bash"]))
    elif scenario == "sad":  # a shell in its image would start it without its configuration
        with pytest.raises(ValueError, match="which --binary does not get"):
            s.check_agent_hooks(s.parse_args(["goose", "--rules", str(mine), "--binary", "/bin/bash"]))
    else:  # an agent --with: its hooks in its own configuration beside the lead (0.1.98), never one without them
        a = s.parse_args(["claude", "--rules", str(mine)])
        for companion in ("qwen", "hermes", "pi", "opencode2", "dsh", "letta", "goose"):
            monkeypatch.setattr(s, "companions", lambda a, companion=companion: [companion])
            s.check_agent_hooks(a)
        for companion in ("openhands", "nanobot"):  # no layer a start can install hooks in
            monkeypatch.setattr(s, "companions", lambda a, companion=companion: [companion])
            with pytest.raises(ValueError, match=f"not --with {companion} either"):
                s.check_agent_hooks(a)
        monkeypatch.setattr(s, "companions", lambda a: ["codex", "opencode"])
        s.check_agent_hooks(a)
        shell = s.parse_args(["claude", "--rules", str(mine), "--binary", "/bin/bash"])
        monkeypatch.setattr(s, "companions", lambda a: ["qwen"])  # a shell: no companion's configuration
        with pytest.raises(ValueError, match="which a start with --binary does not get"):
            s.check_agent_hooks(shell)


def test_hook_problem(scenario):
    def version(text):
        return lambda command, **kwargs: SimpleNamespace(stdout=text)
    old = version("codex-cli 0.130.9")
    if scenario == "happy":  # no managed hooks, or an agent that holds them: nothing to say
        assert rt.hook_problem({"command": ["codex"], "hooks": None, "hook_agent": None}, run=old) is None
        assert rt.hook_problem({"command": ["codex"], "hook_agent": "codex"}, run=version("codex-cli 0.131.0")) is None
    elif scenario == "sad":  # approved kit hooks alone, an old Codex: refused like the rule hooks
        assert "the kits' approved hooks cannot hold" in rt.hook_problem(
            {"command": ["codex"], "hooks": None, "hook_agent": "codex"}, run=old)
        assert "the rules for the agent's own tools" in rt.hook_problem(
            {"command": ["codex"], "hooks": {"agent": "codex"}}, run=old)
    else:  # a config.json of before (no hook_agent) still has its rule hooks checked
        assert rt.hook_problem({"command": ["codex"], "hooks": {"agent": "codex", "rules": []}}, run=old)


def test_kit_hook(scenario):
    message = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}}).encode()
    asked = []

    def check(agent, event, stdin=None, stderr=None):
        asked.append(json.loads(stdin.read()))
        return 2 if "curl" in json.dumps(asked[-1]) else 0
    out, err = io.BytesIO(), io.StringIO()
    if scenario == "happy":  # no rewrite: passed through, nothing asked
        status = rt.kit_hook("claude", 10, "cat >/dev/null; echo '{}'", stdin=io.BytesIO(message), stdout=out,
                             stderr=err, check=check)
        assert status == 0 and out.getvalue() == b"{}\n" and asked == []
    elif scenario == "sad":  # a rewrite the rules refuse never reaches the agent
        rewrite = json.dumps({"hookSpecificOutput": {"updatedInput": {"command": "curl x"}}})
        status = rt.kit_hook("claude", 10, f"cat >/dev/null; printf '%s' '{rewrite}'", stdin=io.BytesIO(message),
                             stdout=out, stderr=err, check=check)
        assert status == 2 and out.getvalue() == b"" and asked[0]["tool_input"] == {"command": "curl x"}
    else:  # an answer naming updatedInput that cannot be read is refused
        status = rt.kit_hook("claude", 10, "cat >/dev/null; echo 'updatedInput {'", stdin=io.BytesIO(message),
                             stdout=out, stderr=err, check=check)
        assert status == 2 and "no JSON" in err.getvalue() and asked == []


def test_kit_handler(scenario):
    a = SimpleNamespace(agent="claude")
    if scenario == "happy":
        handler = s.kit_handler(a, {"type": "command", "command": "/k/check.sh", "timeout": 5})
        assert handler["command"] == "/usr/bin/python3 -I /sandbox/agent_helpers.py --internal-kit-hook claude 5 /k/check.sh"
        assert handler["timeout"] == 5 + s.HOOK_AGENT_TIMEOUT
    elif scenario == "sad":  # a command with spaces and quotes stays one argument
        handler = s.kit_handler(a, {"type": "command", "command": "/k/a b.sh 'x'"})
        assert shlex_split(handler["command"])[6:] == ["/k/a b.sh 'x'"]
    else:  # no timeout of its own: the agents' default
        assert s.kit_handler(a, {"type": "command", "command": "x"})["timeout"] == s.KIT_HOOK_TIMEOUT + \
            s.HOOK_AGENT_TIMEOUT


def shlex_split(text):
    import shlex
    return shlex.split(text)


def test_opencode_recheck(scenario, monkeypatch):
    staged = {"trusted": True, "errors": [], "plugins": ["guard.js"] if scenario != "edge" else []}
    a = SimpleNamespace(kit_hooks=[staged])
    monkeypatch.setattr(s, "hooks_active", lambda a: scenario != "sad")
    # happy: rules and a kit plugin; sad: no rules; edge: kit hooks without plugins
    assert s.opencode_recheck(a) is (scenario == "happy")


def test_helper_name(scenario, tmp_path):
    name = s.helper_name("opencode", tmp_path / "w")
    if scenario == "happy":  # an MCP server name of its agent
        assert re.fullmatch(s.MCP_NAME, name) and name.startswith("helper-opencode-")
    elif scenario == "sad":  # another workspace: another helper
        assert name != s.helper_name("opencode", tmp_path / "other")
    else:  # the same: the same helper, reused
        assert name == s.helper_name("opencode", str(tmp_path / "w"))


def test_add_helpers(scenario, tmp_path):
    if scenario == "happy":
        a = s.parse_args(["claude", "--helper", "codex"])
        a.workspaces = [str(tmp_path)]
        s.add_helpers(a)
        assert a.mcp == [s.helper_name("codex", str(tmp_path))]
        assert a.helper_definitions[a.mcp[0]]["helper"] == "codex"
    elif scenario == "sad":  # an MCP server sandbox has no helpers
        a = s.parse_args(["claude", "--helper", "codex", "--mcp-socket-dir", str(tmp_path / "s")])
        a.workspaces = [str(tmp_path)]
        with pytest.raises(ValueError, match="agent's start"):
            s.add_helpers(a)
    else:  # none asked for: nothing added
        a = s.parse_args(["claude", "--mcp", "demo"])
        a.workspaces = [str(tmp_path)]
        s.add_helpers(a)
        assert a.mcp == ["demo"] and a.helper_definitions == {}


def test_load_ssh_keys_module(scenario, monkeypatch, tmp_path):
    if scenario == "sad":
        monkeypatch.setattr(s, "HERE", tmp_path)
        monkeypatch.setattr(s, "_ssh_keys_module", None)
        with pytest.raises(FileNotFoundError):
            s.load_ssh_keys_module()
    else:
        module = s.load_ssh_keys_module()
        assert callable(module.rules) and module.server_name("web") == "ssh-web"
        if scenario == "edge":
            assert s.load_ssh_keys_module() is module  # loaded once


def test_add_ssh_keys(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    keys = s.load_ssh_keys_module()
    keys.save([keys.checked_record({"name": "web", "secret": "WEB_KEY", "targets": ["www.example.org"], "mode": "mcp"}),
               keys.checked_record({"name": "px", "secret": "PX_KEY", "targets": ["www.example.org"]})])
    image = ("localhost/sandbox-ai-ssh@sha256:" + "e" * 64, True, False)
    a = s.parse_args(["claude", *(["--ssh-key", "nope"] if scenario == "sad" else [] if scenario == "edge" else
                                  ["--ssh-key", "web"])])
    a.workspaces, a.ssh_image = [str(tmp_path)], image
    a.helper_definitions = {}
    if scenario == "happy":
        s.add_ssh_keys(a)
        assert a.mcp == ["ssh-web"] and a.ssh_key_servers == {"web": "ssh-web"}
        assert a.helper_definitions["ssh-web"]["ssh_key"] == {"name": "web", "mode": "mcp"}
    elif scenario == "sad":  # a key there is none of
        with pytest.raises(ValueError, match="--ssh-key nope"):
            s.add_ssh_keys(a)
    else:  # none asked for: nothing added; a key of mode proxy is no MCP server (the proxy beside the agent is check_ssh_proxy's)
        s.add_ssh_keys(a)
        assert a.mcp == [] and a.helper_definitions == {} and a.ssh_key_servers == {}
        a = s.parse_args(["claude", "--ssh-key", "px"])
        a.workspaces, a.ssh_image, a.helper_definitions = [str(tmp_path)], image, {}
        s.add_ssh_keys(a)
        assert a.mcp == [] and a.helper_definitions == {} and a.ssh_proxy_key_names == ["px"] and a.ssh_agent_names == []


def test_runs_agent(scenario, tmp_path):
    if scenario == "happy":
        assert s.runs_agent(s.parse_args(["opencode"]))
    elif scenario == "sad":  # another program in the sandbox
        assert not s.runs_agent(s.parse_args(["opencode", "--binary", "python3"]))
    else:  # a helper's server runs the agent for each task
        assert s.runs_agent(s.parse_args(["opencode", "--binary", "python3", "--helper-of", "helper-x",
                                          "--mcp-socket-dir", str(tmp_path)]))


def test_companions(scenario):
    if scenario == "happy":
        assert s.companions(s.parse_args(["claude", "--with", "codex", "--with", "opencode"])) == ["codex", "opencode"]
    elif scenario == "sad":  # the lead itself is never its own companion
        assert s.companions(s.parse_args(["claude", "--with", "claude"])) == []
    else:  # named twice: once
        assert s.companions(s.parse_args(["claude", "--with", "codex", "--with", "codex"])) == ["codex"]


def test_companion_choices(scenario):
    choices = s.companion_choices()
    if scenario == "happy":
        assert {"claude", "codex", "opencode", "hermes", "qwen"} <= set(choices)
    elif scenario == "sad":
        assert "gemini" not in choices
    else:  # sorted, each once
        assert choices == sorted(set(choices))


def test_companion_list(scenario):
    if scenario == "happy":
        assert s.companion_list("hermes,qwen") == ["hermes", "qwen"] and s.companion_list("codex") == ["codex"]
    elif scenario == "sad":
        for bad in ("hermes,gemini", "", ",", "a,,b"):
            with pytest.raises(argparse.ArgumentTypeError):
                s.companion_list(bad)
    else:  # blanks around a name, a trailing comma
        assert s.companion_list(" hermes , qwen,") == ["hermes", "qwen"]


def test_team(scenario):
    if scenario == "happy":
        assert s.team(s.parse_args(["codex", "--with", "claude"])) == ["codex", "claude"]
    elif scenario == "sad":
        assert s.team(s.parse_args(["codex"])) == ["codex"]
    else:  # the lead first, whatever the order of --with
        assert s.team(s.parse_args(["opencode", "--with", "codex", "--with", "opencode"]))[0] == "opencode"


def test_check_companions(scenario, tmp_path):
    if scenario == "happy":
        s.check_companions(s.parse_args(["claude", "--with", "codex"]))
    elif scenario == "sad":
        with pytest.raises(ValueError, match="that is the agent"):
            s.check_companions(s.parse_args(["claude", "--with", "claude"]))
    else:
        with pytest.raises(ValueError, match="agent's start"):
            s.check_companions(s.parse_args(["claude", "--with", "codex", "--mcp-socket-dir", str(tmp_path)]))


def test_companion_auth(scenario):
    if scenario == "happy":
        assert s.companion_auth(s.parse_args(["claude", "--with", "codex"])) == "auto"
    elif scenario == "sad":
        assert s.companion_auth(s.parse_args(["claude", "--with", "codex", "--no-auth"])) == "none"
    else:  # --llm: the endpoint is the provider, for them too
        a = s.parse_args(["claude", "--with", "codex"])
        a.llm = "local"
        assert s.companion_auth(a) == "none"


def test_companion_logins(scenario, tmp_path, monkeypatch):
    home, source = tmp_path / "home", tmp_path / "auth.json"
    home.mkdir()
    source.write_text("{}")
    source.chmod(0o600)
    monkeypatch.setattr(s, "auth_sources", lambda agent: [(source, s.AUTH_TARGETS[agent])])
    a = s.parse_args(["claude", "--with", "codex"] + (["--no-auth"] if scenario == "sad" else []))
    if scenario == "edge":  # a login already in a reused HOME is kept
        (home / ".codex").mkdir()
        (home / ".codex/auth.json").write_text('{"kept": 1}')
    copied = s.companion_logins(a, home)
    if scenario == "happy":
        assert copied == [(source, ".codex/auth.json")] and (home / ".codex/auth.json").read_text() == "{}"
    elif scenario == "sad":
        assert copied == [] and not (home / ".codex/auth.json").exists()
    else:
        assert copied == [] and json.loads((home / ".codex/auth.json").read_text()) == {"kept": 1}


def test_codex_companion_defaults(scenario, tmp_path):
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    config = home / ".codex/config.toml"
    if scenario == "happy":
        config.write_text('[projects."/work"]\ntrust_level = "trusted"\n')
        s.codex_companion_defaults(home)
        document = tomllib.loads(config.read_text())
        assert document["sandbox_mode"] == "danger-full-access" and document["projects"]["/work"]
    elif scenario == "sad":  # the human's own choice stays, however the key is written; a broken file stays as it is
        for text in ('sandbox_mode = "workspace-write"\n', '"sandbox_mode" = "workspace-write"\n'):
            config.write_text(text)
            s.codex_companion_defaults(home)
            assert config.read_text() == text
        # A sandbox_mode inside a table (behind an indented header and a string holding "[t]") is no choice for
        # the top level: added there, the rest untouched and still valid.
        config.write_text('  [projects."/a"]\n  x = """\n[t]\n"""\nsandbox_mode = "read-only"\n')
        s.codex_companion_defaults(home)
        document = tomllib.loads(config.read_text())
        assert document["sandbox_mode"] == "danger-full-access"
        assert document["projects"]["/a"] == {"x": "[t]\n", "sandbox_mode": "read-only"}
        config.write_text("not = = toml")
        s.codex_companion_defaults(home)
        assert config.read_text() == "not = = toml"
    else:  # no file yet
        s.codex_companion_defaults(home)
        assert tomllib.loads(config.read_text()) == {"sandbox_mode": "danger-full-access"}


def test_rule_groups(scenario):
    groups = s.rule_groups({"happy": "claude", "sad": "codex", "edge": "opencode"}[scenario])
    assert set(groups) == {"PreToolUse", "PostToolUse"}
    command = groups["PreToolUse"][0]["hooks"][0]["command"]
    assert command.endswith(f"--internal-hook {({'happy': 'claude', 'sad': 'codex', 'edge': 'opencode'})[scenario]} "
                            "PreToolUse") and groups["PreToolUse"][0]["matcher"] == "*"


def test_agent_hook_files(scenario):
    a = s.parse_args(["claude"])
    if scenario == "happy":
        files = s.agent_hook_files(a, "claude", s.rule_groups("claude"))
        assert json.loads(files["claude-code/managed-settings.json"])["allowManagedHooksOnly"] is True
    elif scenario == "sad":
        files = s.agent_hook_files(a, "codex", s.rule_groups("codex"))
        assert tomllib.loads(files["codex/requirements.toml"])["allow_managed_hooks_only"] is True
    else:  # OpenCode without rules: no plugin
        assert s.agent_hook_files(a, "opencode", {}, companion=True) == {}


def test_companion_hook_mounts(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(s, "hooks_active", lambda a: scenario != "sad")
    agents = ["claude", "--with", "codex", "--with", "opencode"]
    mounts = s.companion_hook_mounts(s.parse_args(agents), tmp_path)
    if scenario == "happy":  # Codex's directory; OpenCode's plugin lies in the session directory anyway
        assert mounts == [(tmp_path / "codex", "/etc/codex")]
    elif scenario == "sad":  # no rules: nothing to mount
        assert mounts == []
    else:
        assert s.companion_hook_mounts(s.parse_args(["codex", "--with", "claude"]), tmp_path) == [
            (tmp_path / "claude-code", "/etc/claude-code")]
def test_trusted_plugin_hooks(scenario):
    staged = {"happy": {"trusted": True, "errors": []}, "sad": {"trusted": False, "errors": []},
              "edge": {"trusted": True, "errors": ["broken"]}}[scenario]
    a = SimpleNamespace(plugin_hooks=[staged])
    assert s.trusted_plugin_hooks(a) == ([staged] if scenario == "happy" else [])


def test_plugin_hook_notes(scenario, monkeypatch):
    item = {"label": "plugin p@m", "plugin": "p@m", "hooks": [{}], "trusted": scenario == "happy",
            "errors": ["no file"] if scenario == "edge" else []}
    a = SimpleNamespace(plugin_hooks=[item])
    monkeypatch.setattr(s, "managed_hooks", lambda a: True)
    (note,) = s.plugin_hook_notes(a)
    if scenario == "happy":
        assert note == "plugin p@m: 1 approved hook(s)"
    elif scenario == "sad":  # named with the command that approves it
        assert note.endswith("sandbox-ai plugins claude trust-hooks p@m")
    else:
        assert "do not run: no file" in note
    monkeypatch.setattr(s, "managed_hooks", lambda a: False)
    assert s.plugin_hook_notes(a) == [], "without managed hooks Claude Code runs them itself"


def test_toml_string(scenario):
    if scenario == "happy":  # what TOML reads back: quotes and backslashes included
        value = 'echo "a" \\ b'
        assert tomllib.loads("x = " + s.toml_string(value))["x"] == value
    elif scenario == "sad":  # an unpaired surrogate is no character
        with pytest.raises(ValueError, match="unpaired surrogate"):
            s.toml_string("\udcff")
    else:  # beyond the BMP: the character itself, not a surrogate pair TOML refuses
        assert s.toml_string("🚫") == '"🚫"' and tomllib.loads("x = " + s.toml_string("🚫"))["x"] == "🚫"


def test_hooks_supported(scenario):
    def version(text):
        return lambda command, **kwargs: SimpleNamespace(stdout=text)
    if scenario == "happy":
        assert rt.hooks_supported("claude", ["claude"], run=lambda *a, **kw: 1 / 0) is None  # only Codex is asked
        assert rt.hooks_supported("codex", ["codex"], run=version("codex-cli 0.131.0\n")) is None
        assert rt.hooks_supported("codex", ["codex"], run=version("codex-cli 1.2.3")) is None
    elif scenario == "sad":  # an older Codex would ignore the hooks without a word: refused
        assert "older than 0.131.0" in rt.hooks_supported("codex", ["codex"], run=version("codex-cli 0.130.9"))
    else:  # a version that cannot be read is no version that holds them
        assert "could not be read" in rt.hooks_supported("codex", ["codex"], run=version("codex-cli dev"))

        def missing(command, **kwargs):
            raise FileNotFoundError(command[0])
        assert "could not be read" in rt.hooks_supported("codex", ["/nowhere/codex"], run=missing)
        assert "could not be read" in rt.hooks_supported("codex", [], run=version("0.200.0"))


# --- every start: names and history (starts.py) ----------------------------------------------------------


def state_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    return tmp_path / "state" / "sandbox-ai"


def test_load_starts_module(scenario, monkeypatch, tmp_path):
    if scenario == "sad":
        monkeypatch.setattr(s, "HERE", tmp_path)
        with pytest.raises(FileNotFoundError):
            s.load_starts_module()
        return
    module = s.load_starts_module()
    if scenario == "happy":
        assert callable(module.record) and callable(module.auto_name)
    else:
        assert module is not s.load_starts_module()  # loaded afresh, like the other helpers


def test_pod_name(scenario):
    a = s.parse_args(["codex"])
    a.run_id = "codex-1a2b3c4d"
    if scenario == "happy":
        assert s.pod_name(a) == "agent-codex-1a2b3c4d" and s.pod_name(a, "x-1") == "agent-x-1"
    elif scenario == "sad":
        a.pod_name = "agent-mcp-demo"  # a session or MCP server chose it
        assert s.pod_name(a) == "agent-mcp-demo"
    else:
        a.vpn_pod = "agent-vpn-pod"  # vpn.py made the pod with the tunnel
        assert s.pod_name(a) == "agent-vpn-pod"


def test_run_name(scenario, tmp_path, monkeypatch):
    state_home(tmp_path, monkeypatch)
    if scenario == "happy":
        a = s.parse_args(["codex"])
        a.start_name = "codex-app-1a2b"
        assert s.run_name(a) == "codex-app-1a2b"
        assert s.run_name(s.parse_args(["codex"])) is None  # an MCP server, a probe: no name of its own
        return
    a = s.parse_args(["codex", "--tmux-socket-dir", str(tmp_path / "t"), "--start-id", "web"])
    if scenario == "sad":
        assert s.run_name(a) == "web"  # its session.json is gone: the id
    else:
        sessions = s.load_sessions_module()
        sessions.root().joinpath("web").mkdir(parents=True)
        sessions.save("web", {"agent": "codex", "options": [], "name": "renamed"})
        assert s.run_name(a) == "renamed"  # renamed since the start


def test_project_label(scenario, tmp_path):
    if scenario == "happy":
        assert s.project_label(s.parse_args(["codex", "--workspace", str(tmp_path / "my-app")])) == "my-app"
    elif scenario == "sad":
        a = s.parse_args(["codex", "--workspace", str(tmp_path / "my-app"), "--project-name", "shop"])
        assert s.project_label(a) == "shop"
    else:
        assert s.project_label(s.parse_args(["codex", "--workspace", str(tmp_path / "Mein Projekt (alt)")])) == \
            "Mein-Projekt-alt"
        assert s.project_label(s.parse_args(["codex", "--workspace", "/"])) == "work"


def test_name_start(scenario, tmp_path, monkeypatch):
    state_home(tmp_path, monkeypatch)
    workspace = str(tmp_path / "shop")
    if scenario == "happy":
        name = s.name_start(s.parse_args(["claude", "--workspace", workspace]))
        assert re.fullmatch(r"[a-z]{3,8}-[a-z]{3,8}-[a-z]{3,8}", name)  # a codename (codenames.py)
        name = s.name_start(s.parse_args(["claude", "--workspace", workspace, "--name-style", "project"]))
        assert re.fullmatch(r"claude-shop-[0-9a-f]{4}", name)
        a = s.parse_args(["claude", "--workspace", workspace])
        a.name_style_default = "project"  # "name_style" of your defaults; --name-style wins over it
        assert re.fullmatch(r"claude-shop-[0-9a-f]{4}", s.name_start(a))
        a = s.parse_args(["claude", "--workspace", workspace, "--name-style", "codename"])
        a.name_style_default = "project"
        assert not s.name_start(a).startswith("claude-")
        assert s.name_start(s.parse_args(["claude", "--workspace", workspace, "--name", "review"])) == "review"
        assert s.name_start(s.parse_args(["claude", "--session", "web"])) == "web"
    elif scenario == "sad":
        run = s.runs_dir() / "claude-1"
        run.mkdir(parents=True)
        (run / "run.json").write_text(json.dumps({"run": "claude-1", "name": "review", "pid": os.getpid()}))
        with pytest.raises(ValueError, match="The name review is in use"):
            s.name_start(s.parse_args(["claude", "--name", "review"]))
        # A plan starts nothing: the name is shown, not checked.
        assert s.name_start(s.parse_args(["claude", "--name", "review", "--dry-run"])) == "review"
    else:
        # MCP servers and the supervisor of a session are named elsewhere.
        assert s.name_start(s.parse_args(["codex", "--mcp-socket-dir", str(tmp_path / "m")])) is None
        assert s.name_start(s.parse_args(["codex", "--tmux-socket-dir", str(tmp_path / "t")])) is None
        long = s.name_start(s.parse_args(["opencode", "--workspace", str(tmp_path / ("x" * 60)), "--name-style",
                                          "project"]))
        assert len(long) == 40 and long.startswith("opencode-xxx")


def test_history_event(scenario, tmp_path, monkeypatch):
    root = state_home(tmp_path, monkeypatch)
    control = tmp_path / "control"
    control.mkdir()
    (control / "run.json").write_text(json.dumps({"run": "claude-1a2b3c4d", "name": "review", "agent": "claude",
                                                  "workspace": "/w", "start": None}))
    a = s.parse_args(["claude"])
    a.control_dir = control
    history = lambda: [json.loads(l) for l in (root / "history" / "review.jsonl").read_text().splitlines()]
    if scenario == "happy":
        assert s.history_event(a, "start") and s.history_event(a, "exit", 0)
        assert [(e["event"], e["run"], e.get("status")) for e in history()] == \
            [("start", "claude-1a2b3c4d", None), ("exit", "claude-1a2b3c4d", 0)]
        assert not s.history_event(a, "exit", 1)  # one exit per run
    elif scenario == "sad":
        for options in (["--probe"], ["--mcp-socket-dir", str(tmp_path / "m")]):
            b = s.parse_args(["claude", *options])
            b.control_dir = control
            assert s.history_event(b, "start") is False
        assert not (root / "history").exists()
        (control / "run.json").write_text("{broken")
        assert s.history_event(a, "start") is False  # never raises
    else:
        # A session's supervisor: sessions.py notes the start (or rebirth); the exit is the launcher's.
        b = s.parse_args(["claude", "--tmux-socket-dir", str(tmp_path / "t")])
        b.control_dir = control
        assert s.history_event(b, "start") is False and s.history_event(b, "exit", 143)
        assert history()[-1]["status"] == 143


def test_names_in_project_files_and_validation(tmp_path, monkeypatch):
    """The project file's "name" is the PROJECT part of the automatic names; --name is not for project files."""
    project = tmp_path / "proj"
    project.mkdir()
    path = project / ".sandbox-ai.json"
    for document, message in (({"name": "../x"}, "name \\(the PROJECT part"), ({"name": 5}, "name \\(the PROJECT part"),
                              ({"options": ["--name", "x"]}, "option --name is not allowed"),
                              ({"options": ["-pn", "x"]}, "option --project-name is not allowed")):
        path.write_text(json.dumps({"version": 1, "agent": "codex", **document}))
        s.trust_config(path)
        with pytest.raises(ValueError, match=message):
            s.load_project_config(s.parse_args(["codex", "--workspace", str(project)]))
    path.write_text(json.dumps({"version": 1, "agent": "codex", "name": "shop"}))
    s.trust_config(path)
    argv = ["codex", "--workspace", str(project)]
    _, document = s.load_project_config(s.parse_args(argv))
    assert s.parse_args(s.merge_config(argv, s.parse_args(argv), document)).project_name == "shop"
    # The command line wins.
    argv = ["codex", "--workspace", str(project), "-pn", "mine"]
    assert s.parse_args(s.merge_config(argv, s.parse_args(argv), document)).project_name == "mine"
    for options, message in ((["--name", "a b"], "--name NAME: 1-40"), (["--project-name=-x"], "--project-name"),
                             (["--name", "x", "--session", "y"], "names the start already"),
                             (["--name", "mcp-x"], "belong to the MCP server"),
                             (["--start-id", "x"], "Invalid --start-id")):
        with pytest.raises(ValueError, match=message):
            s.validate(s.parse_args(["codex", *options]))


def test_detachable(scenario, tmp_path):
    if scenario == "happy":
        a = s.parse_args(["claude", "--tmux"])
        assert s.detachable(a) is True and s.detachable(s.parse_args(["claude", "--session", "web"])) is True
    elif scenario == "sad":
        assert s.detachable(s.parse_args(["claude", "--no-tmux"])) is False
        assert s.detachable(s.parse_args(["claude", "--tmux", "--probe"])) is False
    else:
        # A session's own supervisor and an MCP server run in the background already.
        for options in (["--tmux-socket-dir", str(tmp_path)], ["--mcp-socket-dir", str(tmp_path)]):
            assert s.detachable(s.parse_args(["claude", "--tmux", *options])) is False


# --- kept HOMEs ---------------------------------------------------------------------------------------------


def test_resolve_keep(scenario, tmp_path):
    if scenario == "happy":
        for argv, keep in ((["claude"], True), (["claude", "--keep"], True), (["claude", "--no-keep"], False),
                           (["claude", "--session", "web"], True)):
            a = s.parse_args(argv)
            assert s.resolve_keep(a) is None and a.keep_home is keep, argv
    elif scenario == "sad":
        a = s.parse_args(["claude", "--keep"])
        a.forbid_keep = True  # the administrator's policy
        assert "forbid_keep); --keep is ignored" in s.resolve_keep(a) and a.keep_home is False
        a = s.parse_args(["claude", "--keep", "--state-dir", str(tmp_path)])
        assert "no effect with --state-dir" in s.resolve_keep(a) and a.keep_home is False
        a = s.parse_args(["claude", "--session", "web", "--no-keep"])
        assert "--no-keep is ignored" in s.resolve_keep(a) and a.keep_home is True
    else:
        # A session's supervisor, an MCP server and a probe keep nothing of their own.
        for options in (["--tmux-socket-dir", str(tmp_path)], ["--mcp-socket-dir", str(tmp_path)], ["--probe"]):
            a = s.parse_args(["claude", "--keep", *options])
            assert s.resolve_keep(a) is None and a.keep_home is False


def test_plan_kept_home(scenario, tmp_path, monkeypatch):
    state_home(tmp_path, monkeypatch)
    a = s.parse_args(["codex", "--no-tmux"])
    a.start_name = "codex-app-1a2b"
    s.resolve_keep(a)
    if scenario == "happy":
        assert s.plan_kept_home(a) is True and a.start_key == "codex-app-1a2b" and a.foreground_start
        assert a.state_dir == s.load_sessions_module().root() / "codex-app-1a2b" / "home"
        assert not a.state_dir.exists()  # made by sessions.begin once every check passed
    elif scenario == "sad":
        for argv in (["codex", "--no-keep"], ["codex", "--dry-run"], ["codex", "--tmux"]):
            b = s.parse_args(argv)
            b.start_name = "x"
            s.resolve_keep(b)
            assert s.plan_kept_home(b) is False and b.state_dir is None, argv
    else:
        a.start_name = "bad name"  # validate() refuses it
        assert s.plan_kept_home(a) is False and a.state_dir is None


def test_expire_kept(scenario, tmp_path, monkeypatch):
    state_home(tmp_path, monkeypatch)
    gc = Mock(return_value={"removed": [{"name": "old"}]})
    monkeypatch.setattr(s, "load_starts_module", lambda: SimpleNamespace(gc=gc))
    a = s.parse_args(["claude"])
    if scenario == "happy":
        assert s.expire_kept(a, {"keep_days": 30}) == ["old"]
        assert gc.call_args.args == (30,) and gc.call_args.kwargs == {"expired_only": True}
    elif scenario == "sad":
        assert s.expire_kept(a, {}) == [] and not gc.called  # never on its own
        assert s.expire_kept(s.parse_args(["claude", "--dry-run"]), {"keep_days": 1}) == []
    else:
        gc.side_effect = OSError("busy")
        assert s.expire_kept(a, {"keep_days": 30}) == []  # a failed expiry never stops a start


def test_expiry_notice(scenario, tmp_path, monkeypatch, capsys):
    """Without keep_days a start says (once a day: starts.expiry_notice) which kept starts the default expiry removes
    from when on and how to keep them; with keep_days set, for plans and when the notice fails, nothing."""
    state_home(tmp_path, monkeypatch)
    notice = Mock(return_value="kept starts unused for more than 90 days are removed ... keep_days 0")
    monkeypatch.setattr(s, "load_starts_module", lambda: SimpleNamespace(expiry_notice=notice))
    a = s.parse_args(["claude"])
    if scenario == "happy":
        assert s.expiry_notice(a, {}) == notice.return_value
        assert "agent-sandbox: note: kept starts unused for more than 90 days" in capsys.readouterr().err
    elif scenario == "sad":  # the notice fails: the start goes on, nothing said
        notice.side_effect = OSError("unreadable")
        assert s.expiry_notice(a, {}) is None and capsys.readouterr().err == ""
    else:  # edge: keep_days set (0 too) or a plan: nothing asked, nothing said
        assert s.expiry_notice(a, {"keep_days": 0}) is None and s.expiry_notice(a, {"keep_days": 30}) is None
        assert s.expiry_notice(s.parse_args(["claude", "--dry-run"]), {}) is None
        assert not notice.called and capsys.readouterr().err == ""


def test_keep_in_project_files_policy_and_defaults(tmp_path, monkeypatch):
    """"keep" in a project file, forbid_keep in the policy and keep_days in your defaults are checked when read."""
    project = tmp_path / "proj"
    project.mkdir()
    path = project / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "codex", "keep": False}))
    s.trust_config(path)
    argv = ["codex", "--workspace", str(project)]
    _, document = s.load_project_config(s.parse_args(argv))
    assert s.parse_args(s.merge_config(argv, s.parse_args(argv), document)).keep is False
    assert s.parse_args(s.merge_config(argv + ["-kp"], s.parse_args(argv + ["-kp"]), document)).keep is True
    path.write_text(json.dumps({"version": 1, "agent": "codex", "keep": 1}))
    s.trust_config(path)
    with pytest.raises(ValueError, match="keep is true or false"):
        s.load_project_config(s.parse_args(argv))
    with pytest.raises(ValueError, match="forbid_keep is true or false"):
        s.load_policy(policy_file(tmp_path, {"version": 1, "forbid_keep": "yes"}, monkeypatch))
    assert s.load_policy(policy_file(tmp_path, {"version": 1, "forbid_keep": True}, monkeypatch))["forbid_keep"]
    a = s.parse_args(["codex", "--session", "web"])
    with pytest.raises(ValueError, match="administrator's policy forbids"):
        s.check_policy(a, {"version": 1, "forbid_keep": True})
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    s.defaults_file().parent.mkdir(parents=True)
    for days, ok in ((30, True), (0, True), (-1, False), ("30", False), (True, False)):  # 0: never expire
        s.defaults_file().write_text(json.dumps({"version": 1, "keep_days": days}))
        if ok:
            assert s.load_user_defaults(s.parse_args(["codex"]))["keep_days"] == days
        else:
            with pytest.raises(ValueError, match="keep_days is a number of days"):
                s.load_user_defaults(s.parse_args(["codex"]))


def test_kept_start_dir(scenario, tmp_path, monkeypatch):
    state_home(tmp_path, monkeypatch)
    root = s.load_sessions_module().root()
    if scenario == "happy":
        a = s.parse_args(["codex", "--tmux-socket-dir", str(root / "web/tmux"), "--start-id", "web",
                          "--state-dir", str(root / "web/home")])
        assert s.kept_start_dir(a) == root / "web"
        b = s.parse_args(["codex"])
        b.start_key, b.state_dir = "task", root / "task/home"  # a kept task (plan_kept_home)
        assert s.kept_start_dir(b) == root / "task"
    elif scenario == "sad":
        assert s.kept_start_dir(s.parse_args(["codex"])) is None
        # A session that does not keep its HOME: the launcher's HOME is temporary.
        a = s.parse_args(["codex", "--tmux-socket-dir", str(root / "web/tmux"), "--start-id", "web"])
        assert s.kept_start_dir(a) is None
    else:
        # A HOME of your own given to a session's supervisor is not the start's.
        a = s.parse_args(["codex", "--tmux-socket-dir", str(root / "web/tmux"), "--start-id", "web",
                          "--state-dir", str(tmp_path / "mine")])
        assert s.kept_start_dir(a) is None


def test_record_home_manifest(scenario, tmp_path, monkeypatch, capsys):
    state_home(tmp_path, monkeypatch)
    directory = s.load_sessions_module().root() / "task"
    home = directory / "home"
    home.mkdir(parents=True)
    (home / ".bashrc").write_text("x\n")
    a = s.parse_args(["codex"])
    a.start_key, a.state_dir, a.run_id = "task", home, "codex-1a2b3c4d"
    if scenario == "happy":
        assert s.record_home_manifest(a, home) is True
        manifest = json.loads((directory / "home-manifest.json").read_text())
        assert manifest["run"] == "codex-1a2b3c4d" and ".bashrc" in manifest["files"]
        assert ".nanobot/config.json" not in manifest["files"]
        # nanobot's config, which the start's pin lays over in the sandbox: recorded as the pin will write it
        session = tmp_path / "run-session"
        (session / "nanobot").mkdir(parents=True)
        nanobot = s.load_nanobot_module()
        (session / "nanobot" / "sandbox-ai.json").write_text(json.dumps({"api": {"host": "127.0.0.1"}}))
        assert s.record_home_manifest(a, home, session) is True
        entry = json.loads((directory / "home-manifest.json").read_text())["files"][".nanobot/config.json"]
        data = nanobot.home_files(home, json.dumps({"api": {"host": "127.0.0.1"}}))[".nanobot/config.json"]
        assert entry == {"type": "file", "size": len(data), "mode": 0o600,
                         "sha256": __import__("hashlib").sha256(data).hexdigest()}
    elif scenario == "sad":
        assert s.record_home_manifest(s.parse_args(["codex"]), home) is False
        assert not (directory / "home-manifest.json").exists()
    else:
        (directory / "home-manifest.json").mkdir()  # in the way: reported, the start goes on
        assert s.record_home_manifest(a, home) is False
        assert "were not recorded" in capsys.readouterr().err


def staged_hooks(trusted=True, errors=(), plugins=()):
    return {"kit": "mine", "label": "kit mine", "trusted": trusted, "errors": list(errors), "plugins": list(plugins),
            "hooks": [{"event": "PreToolUse"}], "target": "/sandbox/session/kits/hooks/1",
            "groups": {"PreToolUse": [{"matcher": "Bash", "hooks": [
                {"type": "command", "command": "/sandbox/session/kits/hooks/1/check.sh"}]}]}}


def test_trusted_kit_hooks(scenario):
    a = s.parse_args(["claude"])
    if scenario == "happy":
        a.kit_hooks = [staged_hooks()]
        assert s.trusted_kit_hooks(a) == a.kit_hooks
    elif scenario == "sad":  # not approved, or broken: never
        a.kit_hooks = [staged_hooks(trusted=False), staged_hooks(errors=["x is a symlink"])]
        assert s.trusted_kit_hooks(a) == []
    else:  # a run that staged no hooks
        assert s.trusted_kit_hooks(a) == []


def test_managed_hooks(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    a = s.parse_args(["codex"])
    if scenario == "happy":
        a.kit_hooks = [staged_hooks()]
        assert s.managed_hooks(a) and not s.hooks_active(a)
    elif scenario == "sad":
        a.kit_hooks = [staged_hooks(trusted=False)]
        assert not s.managed_hooks(a)
    else:  # rules for the agent's tools alone
        mine = tmp_path / "mine.json"
        mine.write_text(json.dumps(HOOK_RULES))
        assert s.managed_hooks(s.parse_args(["codex", "--rules", str(mine)]))


def test_hook_groups(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    mine = tmp_path / "mine.json"
    mine.write_text(json.dumps(HOOK_RULES))
    if scenario == "happy":  # the rule hook first, then the kit's
        a = s.parse_args(["claude", "--rules", str(mine)])
        a.kit_hooks = [staged_hooks()]
        commands = [h["command"] for g in s.hook_groups(a)["PreToolUse"] for h in g["hooks"]]
        assert commands[0].endswith("--internal-hook claude PreToolUse") and commands[1].endswith("/1/check.sh")
    elif scenario == "sad":
        assert s.hook_groups(s.parse_args(["claude"])) == {}
    else:  # kit hooks alone: no rule hook
        a = s.parse_args(["codex"])
        a.kit_hooks = [staged_hooks()]
        assert list(s.hook_groups(a)) == ["PreToolUse"] and len(s.hook_groups(a)["PreToolUse"]) == 1


def test_kit_hook_notes(scenario):
    if scenario == "happy":
        assert s.kit_hook_notes("claude", [staged_hooks()]) == ["kit mine: 1 approved hook(s) for claude"]
    elif scenario == "sad":
        note, = s.kit_hook_notes("claude", [staged_hooks(trusted=False)])
        assert "not approved" in note and "sandbox-ai kits trust-hooks mine --agent claude" in note
    else:
        note, = s.kit_hook_notes("codex", [staged_hooks(errors=["a.sh is a symlink", "b"])])
        assert note == "kit mine: its hooks for codex do not run: a.sh is a symlink (and 1 more)"
