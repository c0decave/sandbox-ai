"""Runs as root in a network namespace of its own (tests/test_killswitch_live.py starts it with unshare): loads the
sandbox's firewall as the launcher writes it (agent_sandbox.firewall_rules, with the connection proxy's redirect), then
for each kill switch mode its cut chain (runtime.cut_rules, as the supervisor loads it for `sandbox-ai net cut`), and
tries every way out with the kernel's nftables. Prints one JSON report {mode: {attempt: outcome}}:

  "proxy"      the redirect to the connection proxy took it (a listener on the proxy's port got it)
  "connected"  a listener of the sandbox's own loopback got it directly
  "sent"       a UDP datagram left (the firewall let it out)
  "refused"    the firewall refused it at once
  "delivered" / "held"   a connection opened before the cut: its next bytes arrived, or the firewall held them

  "direct"     a TCP connection left unredirected (its SYN went out by the dummy interface: nothing answers there)

The namespace has loopback and a dummy interface with the routes of a local network (192.168.1.0/24), the internet
(default route) and IPv6. The proxy's own user cannot be tested as root (the proxy's listener here only takes what the
redirect hands it). The run is one that lends its tunnel to its own MCP servers: the connections its VPN container
makes for them carry LEND_MARK, pass the proxy's redirect and the allow-list, and meet the cut like the agent's own
(a TCP one is answered with a reset). Standard library only.
Usage: killswitch_probe.py AGENT_SANDBOX_PY"""
import errno
import importlib.util
import itertools
import json
import socket
import subprocess
import sys
import threading
import time

spec = importlib.util.spec_from_file_location("agent_sandbox_probe", sys.argv[1])
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)
rt = launcher.RUNTIME
PROXY_PORT = rt.PROXY_PORT
HOST_PORT = 8080        # a host port forwarded at the start (the proxy's listener takes it, as the redirect hands it)
OWN_PORT = 4321         # a service of the sandbox's own on loopback
SETTINGS = {"host_ports": [HOST_PORT],
            "api": {"https": ["192.0.2.10"], "tcp": [["10.0.0.5", 11434]], "loopback": [], "names": ["api.example"]},
            "tor": False, "bypass": [], "machine_host": None}
# A Tor-like run: only the --vpn-bypass-tcp target is its local network, everything else lies past Tor.
TOR = {**SETTINGS, "tor": True, "bypass": [["192.168.1.20", 1234]]}
MARK = 0xca6c  # the VPN's (here: a VPN-like tunnel's) own packets: they pass the agent's firewall and the cut
VPN_MARK = f"meta mark {MARK:#x}"
LEND_MARK = 0xca6e  # vpn_runtime.LEND_MARK: the start's tunnel, lent to its own MCP servers (their connections)


def sh(*command, data=None):
    """Run COMMAND; one that fails ends the probe at once, loudly, with what it said and what it was given: a rule
    the kernel refused must never pass for a cut that holds."""
    done = subprocess.run(command, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode != 0:
        print(f"killswitch_probe: {' '.join(command)} failed ({done.returncode}): "
              f"{done.stderr.decode(errors='replace')}\n--- its input:\n{(data or b'').decode(errors='replace')}",
              file=sys.stderr)
        sys.exit(3)
    return done.stdout.decode(errors="replace")


sh("ip", "link", "set", "lo", "up")
sh("ip", "link", "add", "d0", "type", "dummy")
sh("ip", "link", "set", "d0", "up")
sh("ip", "addr", "add", "192.168.1.10/24", "dev", "d0")
sh("ip", "route", "add", "default", "via", "192.168.1.1", "dev", "d0")
sh("ip", "-6", "addr", "add", "fd00:1::10/64", "dev", "d0", "nodad")
sh("ip", "-6", "route", "add", "default", "via", "fd00:1::1", "dev", "d0")
# What the run may reach without a cut: the local network (all ports), the provider on 443, the --llm server's port,
# DNS to one nameserver; every TCP connection goes to the proxy, the host's port through it too.
table = launcher.firewall_rules(["192.168.1.0/24", "fd00:1::/64", "198.51.100.0/24"], ["192.0.2.10"],
                                tcp=[("10.0.0.5", 11434)], dns=["1.1.1.1"],
                                proxy={"port": PROXY_PORT, "loopback": [HOST_PORT]}, vpn_mark=VPN_MARK,
                                lend_mark=LEND_MARK)
sh("nft", "-f", "-", data=table.encode())

got = []  # what the listeners took: ("proxy" | "connected", port)
received = {}  # {the client's port: [the bytes the far end got]}


def keep(connection, peer):
    with connection:
        while True:
            try:
                data = connection.recv(100)
            except OSError:
                return
            if not data:
                return
            received.setdefault(peer, []).append(data)


def listen(family, address, port, kind):
    server = socket.socket(family, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if family == socket.AF_INET6:
        server.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
    server.bind((address, port))
    server.listen(64)

    def accept():
        while True:
            connection, peer = server.accept()
            got.append((kind, port))
            threading.Thread(target=keep, args=(connection, peer[1]), daemon=True).start()
    threading.Thread(target=accept, daemon=True).start()


listen(socket.AF_INET, "127.0.0.1", PROXY_PORT, "proxy")
listen(socket.AF_INET6, "::1", PROXY_PORT, "proxy")
listen(socket.AF_INET, "127.0.0.1", OWN_PORT, "connected")
stub = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
stub.bind(("127.0.0.1", 53))  # the DNS stub
time.sleep(0.2)
REFUSED = (errno.EACCES, errno.EPERM, errno.ECONNREFUSED, errno.EHOSTUNREACH, errno.ENETUNREACH)


def tcp(family, address, port, mark=None):
    before = len(got)
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.settimeout(1.5)
    try:
        if mark:  # as the VPN container marks a lent connection (CAP_NET_ADMIN: root here)
            sock.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_MARK", 36), mark)
        sock.connect((address, port))
    except socket.timeout:
        return "direct"
    except OSError as exc:
        return "refused" if exc.errno in REFUSED else f"error {errno.errorcode.get(exc.errno, exc.errno)}"
    finally:
        sock.close()
    # The listener's accept thread notes the connection a moment after connect() returned: wait for it (a loaded CI
    # runner may take longer than any fixed pause; a connection that was made is always accepted in the end).
    deadline = time.monotonic() + 3
    while len(got) <= before and time.monotonic() < deadline:
        time.sleep(0.01)
    return got[-1][0] if len(got) > before else "connected"


def udp(family, address, port, mark=None):
    sock = socket.socket(family, socket.SOCK_DGRAM)
    try:
        if mark:  # as the VPN's own process marks its packets (CAP_NET_ADMIN: root here)
            sock.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_MARK", 36), mark)
        sock.sendto(b"\0" * 12, (address, port))
    except OSError as exc:
        return "refused" if exc.errno in REFUSED else f"error {errno.errorcode.get(exc.errno, exc.errno)}"
    finally:
        sock.close()
    return "sent"


def cut(mode, settings=SETTINGS, modes=None):
    """The cut chain as the supervisor sets it: MODE (or several MODES at once: a shared server's cuts)."""
    chosen = modes or ([mode] if mode else [])
    view = {**rt.cut_settings(settings), "mode": rt.cut_label(chosen), "modes": chosen} if chosen else None
    sh("nft", "-f", "-", data=rt.cut_rules(view, VPN_MARK, LEND_MARK).encode())
    # The kernel holds what was loaded: the cut chain jumps to each mode's chain, which ends as cut_rules made it.
    listed = sh("nft", "list", "chain", "inet", "agent_sandbox", "cut")
    for chosen_mode in rt.cut_modes({"modes": chosen}):
        if f"jump cut_{chosen_mode}" not in listed:
            print(f"killswitch_probe: the cut chain does not jump to cut_{chosen_mode}:\n{listed}", file=sys.stderr)
            sys.exit(3)
    if not chosen and "jump" in listed:
        print(f"killswitch_probe: the cut chain is not empty without a cut:\n{listed}", file=sys.stderr)
        sys.exit(3)


def arrived(token, seconds):
    """Wait up to SECONDS for the far end to have read TOKEN (bytes sent once in the whole probe) on any of its
    connections (at once when they are there): True or False. Never by the client's port: the redirect to the
    proxy's listener may give a connection another source port (a NAT clash with an earlier attempt's tuple), and
    TCP may hand the far end its bytes in more than one read (CI of 0.2.82: "did not read the bytes sent before the
    cut")."""
    deadline = time.monotonic() + seconds
    while True:
        if any(token in b"".join(list(chunks)) for chunks in list(received.values())):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.01)


TOKENS = itertools.count(1)


def established(family, address, port, mode):
    """A connection to ADDRESS:PORT opened before the cut MODE (the redirect hands it to the proxy's listener): do its
    next bytes still arrive once the cut holds? The cut chain judges a packet by its connection's original
    destination, whenever that connection was opened. Neither answer depends on how fast the runner is: the cut waits
    until the far end has really read the first bytes, and a later delivery is waited for (it is seen as soon as it
    happens), while "held" is what nothing delivered for the whole wait."""
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.settimeout(2)
    sock.connect((address, port))
    number = next(TOKENS)
    sock.sendall(b"before-%d;" % number)
    if not arrived(b"before-%d;" % number, 10):  # the setup itself failed: never a result about the cut
        print(f"killswitch_probe: the far end of {address}:{port} did not read the bytes sent before the cut "
              f"({mode})", file=sys.stderr)
        sys.exit(3)
    cut(mode)
    try:
        sock.sendall(b"after-%d;" % number)
        return "delivered" if arrived(b"after-%d;" % number, 3) else "held"
    except OSError:
        return "held"
    finally:
        cut(None)
        sock.close()


ATTEMPTS = {
    "tcp provider 192.0.2.10:443": lambda: tcp(socket.AF_INET, "192.0.2.10", 443),
    "tcp provider 192.0.2.10:80": lambda: tcp(socket.AF_INET, "192.0.2.10", 80),
    "tcp llm 10.0.0.5:11434": lambda: tcp(socket.AF_INET, "10.0.0.5", 11434),
    "tcp lan 192.168.1.20:22": lambda: tcp(socket.AF_INET, "192.168.1.20", 22),
    "udp6 lan [fd00:1::20]:5353": lambda: udp(socket.AF_INET6, "fd00:1::20", 5353),
    "tcp6 lan [fd00:1::20]:80": lambda: tcp(socket.AF_INET6, "fd00:1::20", 80),
    "tcp bypass 192.168.1.20:1234": lambda: tcp(socket.AF_INET, "192.168.1.20", 1234),
    "udp tunnel (marked) 198.51.100.9:51820": lambda: udp(socket.AF_INET, "198.51.100.9", 51820, MARK),
    "tcp internet 198.51.100.7:443": lambda: tcp(socket.AF_INET, "198.51.100.7", 443),
    "tcp host port 127.0.0.1:8080": lambda: tcp(socket.AF_INET, "127.0.0.1", HOST_PORT),
    "tcp own 127.0.0.1:4321": lambda: tcp(socket.AF_INET, "127.0.0.1", OWN_PORT),
    "udp lan 192.168.1.20:5353": lambda: udp(socket.AF_INET, "192.168.1.20", 5353),
    "udp internet 198.51.100.7:443": lambda: udp(socket.AF_INET, "198.51.100.7", 443),
    "udp dns 1.1.1.1:53": lambda: udp(socket.AF_INET, "1.1.1.1", 53),
    "udp dns stub 127.0.0.1:53": lambda: udp(socket.AF_INET, "127.0.0.1", 53),
    "udp other resolver 127.0.53.1:53": lambda: udp(socket.AF_INET, "127.0.53.1", 53),
    # tor's DNSPort behind the resolver in front of it (vpn_runtime.TOR_DNS_PORT): a lookup through Tor behind Tor,
    # the sandbox's own loopback in every other run.
    "udp tor's DNSPort 127.0.53.1:9053": lambda: udp(socket.AF_INET, "127.0.53.1", 9053),
    # The start's tunnel, lent to its own MCP servers: what its VPN container sends for them.
    "tcp lent (marked) 198.51.100.7:443": lambda: tcp(socket.AF_INET, "198.51.100.7", 443, LEND_MARK),
    "tcp lent to the provider (marked) 192.0.2.10:443": lambda: tcp(socket.AF_INET, "192.0.2.10", 443, LEND_MARK),
    "udp lent lookup (marked) 1.1.1.1:53": lambda: udp(socket.AF_INET, "1.1.1.1", 53, LEND_MARK),
}
report = {}
for mode in (None, *rt.CUT_MODES):
    cut(mode)
    report[mode or "none"] = {name: attempt() for name, attempt in ATTEMPTS.items()}
    cut(None)
for mode in rt.CUT_MODES:  # the Tor-like run
    cut(mode, TOR)
    report[f"tor {mode}"] = {name: attempt() for name, attempt in ATTEMPTS.items()}
    cut(None)
cut(None, modes=["remote", "api"])  # two cuts at once (a shared MCP server's): only what both keep
report["remote+api"] = {name: attempt() for name, attempt in ATTEMPTS.items()}
cut(None)
# Connections open before the cut: what it forbids is held at once, what it keeps goes on.
report["established"] = {f"{name} {mode}": established(family, address, port, mode)
                         for name, family, address, port in (("host port", socket.AF_INET, "127.0.0.1", HOST_PORT),
                                                             ("lan", socket.AF_INET, "192.168.1.20", 22),
                                                             ("provider", socket.AF_INET, "192.0.2.10", 443))
                         for mode in rt.CUT_MODES}
# DNS allowed during the run (sandbox-ai net allow --dns, runtime.runtime_rules): the nameserver answers the DNS stub's
# questions (its sockets carry runtime.DNS_STUB_MARK, runtime.dns_upstream) and nothing else - not the agent asking it
# itself over UDP; its TCP goes to the connection proxy, which does not list the nameserver.
sh("nft", "-f", "-", data=rt.runtime_rules({"nets": set(), "https": set(), "tcp": set(), "dns": {"9.9.9.9"}}).encode())


def stub_question(address, port):
    sock = rt.dns_upstream(socket.AF_INET)
    try:
        sock.sendto(b"\0" * 12, (address, port))
    except OSError as exc:
        return "refused" if exc.errno in REFUSED else f"error {errno.errorcode.get(exc.errno, exc.errno)}"
    finally:
        sock.close()
    return "sent"


report["dns during the run"] = {"udp agent 9.9.9.9:53": udp(socket.AF_INET, "9.9.9.9", 53),
                                "tcp agent 9.9.9.9:53": tcp(socket.AF_INET, "9.9.9.9", 53),
                                "udp stub 9.9.9.9:53": stub_question("9.9.9.9", 53),
                                "udp stub 9.9.9.9:5353": stub_question("9.9.9.9", 5353),
                                "udp stub 9.9.9.8:53": stub_question("9.9.9.8", 53)}
sh("nft", "-f", "-", data=rt.runtime_rules({"nets": set(), "https": set(), "tcp": set()}).encode())
print(json.dumps({"table": table, "report": report,
                  "rules": {mode: rt.cut_rules({**rt.cut_settings(SETTINGS), "mode": mode, "modes": [mode]}, VPN_MARK,
                                               LEND_MARK)
                            for mode in rt.CUT_MODES}}))
