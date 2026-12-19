"""Runs as root in a network namespace of its own (tests/test_nft_batch_live.py starts it with unshare, once as root of
the namespace and once as root of a USER namespace: no CAP_NET_ADMIN in the initial one, as in a rootless container):
a firewall with thousands of allowed addresses, loaded as the sandbox loads it (runtime.load_firewall: the table, then
the addresses in calls of bounded size), changed as a run changes it (runtime.RuntimeNetwork with the real nft: 3000
addresses allowed and half of them taken back, a stricter security mode, the kill switch) - and TCP connections that
show what each state lets through. Prints one JSON report.

CONTROL, not a judgment: the same list as one rule for each address (the form before 0.2.83) loaded in one batch; the
report says whether nft refused it ("Message too long" where the socket's buffer cannot be raised) or took it.
Standard library only.
Usage: nft_batch_probe.py AGENT_SANDBOX_PY"""
import errno
import importlib.util
import ipaddress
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


def sh(*command, data=None, check=True):
    done = subprocess.run(command, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and done.returncode != 0:
        print(f"nft_batch_probe: {' '.join(command)} failed ({done.returncode}): {done.stderr.decode(errors='replace')}",
              file=sys.stderr)
        sys.exit(3)
    return done


sh("ip", "link", "set", "lo", "up")
sh("ip", "link", "add", "d0", "type", "dummy")
sh("ip", "link", "set", "d0", "up")
sh("ip", "addr", "add", "192.168.1.10/24", "dev", "d0")
# replace, not add: in the debian:bookworm container of the CI job the namespace is Docker's, with a default route of its
# own through eth0 ("File exists"; CI of 0.2.83) - the probe's addresses must go to d0 there too, as in an empty one.
sh("ip", "route", "replace", "default", "via", "192.168.1.1", "dev", "d0")
sh("ip", "-6", "addr", "add", "fd00:1::10/64", "dev", "d0", "nodad")
sh("ip", "-6", "route", "replace", "default", "via", "fd00:1::1", "dev", "d0")

accepted = []


def listen(family, address):
    server = socket.socket(family, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if family == socket.AF_INET6:
        server.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
    server.bind((address, PROXY_PORT))
    server.listen(64)

    def accept():
        while True:
            connection, peer = server.accept()
            accepted.append(peer)
            connection.close()
    threading.Thread(target=accept, daemon=True).start()


listen(socket.AF_INET, "127.0.0.1")
listen(socket.AF_INET6, "::1")
time.sleep(0.2)
REFUSED = (errno.EACCES, errno.EPERM, errno.ECONNREFUSED, errno.EHOSTUNREACH, errno.ENETUNREACH)


def connect(address, port):
    """"proxy": the redirect handed the connection to the proxy's listener (the handshake completed); "refused": the
    firewall answered with a reset or an error; "held": nothing came back."""
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.settimeout(1.5)
    try:
        sock.connect((address, port))
    except socket.timeout:
        return "held"
    except OSError as exc:
        return "refused" if exc.errno in REFUSED else f"error {errno.errorcode.get(exc.errno, exc.errno)}"
    finally:
        sock.close()
    time.sleep(0.05)
    return "proxy"


def dialed(address, port):
    """connect() of a destination the chain "probe" holds (dial first), as a connect scan tells it apart: "proxy",
    "closed" (a reset: ECONNREFUSED), "unreachable" (EHOSTUNREACH), "held" (nothing came back: filtered)."""
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.settimeout(1.5)
    try:
        sock.connect((address, port))
    except socket.timeout:
        return "held"
    except OSError as exc:
        return {errno.ECONNREFUSED: "closed", errno.EHOSTUNREACH: "unreachable"}.get(
            exc.errno, f"error {errno.errorcode.get(exc.errno, exc.errno)}")
    finally:
        sock.close()
    time.sleep(0.05)
    return "proxy"


def answer(results):
    """The proxy's dials answered as the supervisor puts them into the kernel (runtime.ProbeResults with this nft)."""
    probes = rt.ProbeResults(None, apply=lambda text: sh("nft", "-f", "-", data=text.encode()))
    for address, port, state in results:
        assert probes.put({"address": address, "port": port, "state": state}), (address, port, state)
    assert probes.flush()


def host(address):
    return str(ipaddress.ip_network(address))  # (ADDRESS/32 or ADDRESS/128)


V4 = [f"{prefix}.{i}" for prefix in ("192.0.2", "198.51.100", "203.0.113") for i in range(1, 256, 2)]  # (odd ones)
V6 = [f"2001:db8:{i:x}::1" for i in range(1, 3201)]
ADDRESSES = V4 + V6  # 3968: more than 3000, as many as a long allow-list of CDN names comes to
PAIRS = [(f"192.0.2.{i % 256}", 1000 + i) for i in range(400)]  # (all different pairs: 400)
report = {"addresses": len(ADDRESSES), "pairs": len(PAIRS)}

# 1. the start's firewall, loaded as the bootstrap loads it
text = launcher.firewall_rules(["198.51.100.0/25"], ADDRESSES, tcp=PAIRS, log=True,
                               proxy={"port": PROXY_PORT, "loopback": []}, gate={"ask": False})
calls = rt.firewall_calls(text)
report["start calls"] = len(calls)
report["start largest call"] = max(len(call.encode()) for call in calls)
sh("nft", "flush", "ruleset")
rt.load_firewall(text)
# Dial first (review of ARTEX r2, finding 1): a pair's or the network's port is held until the proxy dialed it (here
# nothing dials - the probe runs no proxy -, so the answers are given as the supervisor gives them); an allowed name's
# HTTPS never waits. Then each answer as a connect scan sees it, and an answer for what the run does not allow opens
# nothing.
report["start, nothing dialed"] = {"pair": dialed(*PAIRS[7]), "network 198.51.100.77:25": dialed("198.51.100.77", 25),
                                   "listed v4 443": dialed(V4[0], 443)}
answer([(*PAIRS[7], "open"), (*PAIRS[-1], "open"), ("198.51.100.77", 25, "open"), (*PAIRS[8], "closed"),
        (*PAIRS[9], "unreachable"), ("198.51.100.78", 25, "closed"), (PAIRS[7][0], PAIRS[7][1] + 1, "open"),
        ("198.51.100.200", 25, "open")])
report["start, dialed"] = {"closed": dialed(*PAIRS[8]), "unreachable": dialed(*PAIRS[9]),
                           "network, closed": dialed("198.51.100.78", 25), "not answered": dialed(*PAIRS[10])}
report["start"] = {
    "listed v4 443": connect(V4[0], 443), "listed v4 last 443": connect(V4[-1], 443),
    "listed v6 first 443": connect(V6[0], 443), "listed v6 last 443": connect(V6[-1], 443),
    "listed, other port": connect(V6[-1], 80), "next to a listed v4": connect("192.0.2.2", 443),
    "unlisted v6": connect("2001:db8:ffff::1", 443), "pair": connect(*PAIRS[7]), "pair last": connect(*PAIRS[-1]),
    "pair, its address elsewhere": connect(PAIRS[7][0], PAIRS[7][1] + 1), "network 198.51.100.77:25": connect("198.51.100.77", 25),
    "past the network 198.51.100.200:25": connect("198.51.100.200", 25)}
listing = json.loads(sh("nft", "-j", "list", "set", "inet", "agent_sandbox", "start_tcp4").stdout)
report["start tcp4 elements"] = len([e for item in listing["nftables"] for e in item.get("set", {}).get("elem", [])])

# 2. the changes of a run, with the real nft: 3000 addresses allowed, 1500 taken back
network = rt.RuntimeNetwork({"nets": ["198.51.100.0/25"], "https": [host(a) for a in ADDRESSES],
                             "tcp": [list(pair) for pair in PAIRS], "loopback": []}, None)
network.gated, network.proxied = True, True
NEW = [f"2001:db8:a:{i:x}::1" for i in range(1, 3001)]
network.change({"op": "allow", "https": NEW})
report["run allowed"] = {"first": connect(NEW[0], 443), "last": connect(NEW[-1], 443), "other port": connect(NEW[5], 8443),
                         "not allowed": connect("2001:db8:a:ffff::1", 443), "the start's own": connect(V6[0], 443)}
network.change({"op": "revoke", "https": NEW[:1500]})
report["run revoked"] = {"revoked first": connect(NEW[0], 443), "revoked last of them": connect(NEW[1499], 443),
                         "kept": connect(NEW[1500], 443), "kept last": connect(NEW[-1], 443),
                         "the start's own": connect(V6[0], 443)}

# 3. a stricter security mode (sandbox-ai mode): its sets come first, its rules in a call of their own
passes = launcher.firewall_passes({"port": PROXY_PORT})
network.start_base = rt.mode_base({"all": False, "nets": ["198.51.100.0/25"], "https": [host(a) for a in ADDRESSES],
                                   "tcp": [list(pair) for pair in PAIRS], "dns": [], "loopback": [], "passes": passes,
                                   "log": True})
narrowed = {"all": False, "nets": [], "https": [host(a) for a in V6[:1000]], "tcp": [], "dns": [], "loopback": []}
network.set_base(narrowed)
report["mode"] = {"kept by the mode": connect(V6[10], 443), "taken by the mode": connect(V6[2000], 443),
                  "run allowed, kept": connect(NEW[-1], 443), "network taken": connect("198.51.100.77", 25)}
network.set_base(None)
report["mode back"] = {"taken by the mode": connect(V6[2000], 443), "network": connect("198.51.100.77", 25)}

# 4. the kill switch: its sets, then its rules
network.cut_settings = rt.cut_settings({"host_ports": [], "api": {"https": [V6[3]], "tcp": [], "loopback": [], "names": []},
                                        "tor": False, "bypass": [], "machine_host": None})
network.set_cut("api")
report["cut api"] = {"the provider": connect(V6[3], 443), "another listed": connect(V6[4], 443), "the run's": connect(NEW[-1], 443)}
network.set_cut("all")
report["cut all"] = {"the provider": connect(V6[3], 443)}
network.set_cut("off")
report["cut off"] = {"the provider": connect(V6[3], 443), "another listed": connect(V6[4], 443)}

# 5. neighbours in an interval set: 40 single addresses one after another and two networks that touch, then the
# middle of them taken back - delete element of one element must leave the ones next to it (review of 0.2.83)
RANGE = [f"100.64.0.{i}" for i in range(1, 41)]
network.change({"op": "allow", "https": [*RANGE, "100.64.1.0/25", "100.64.1.128/25"]})
report["adjacent allowed"] = {"first": connect(RANGE[0], 443), "middle": connect(RANGE[20], 443),
                              "last": connect(RANGE[-1], 443), "net low": connect("100.64.1.5", 443),
                              "net high": connect("100.64.1.200", 443), "past": connect("100.64.2.1", 443)}
network.change({"op": "revoke", "https": [*RANGE[9:30], "100.64.1.0/25"]})
report["adjacent revoked"] = {"first": connect(RANGE[0], 443), "revoked": connect(RANGE[9], 443),
                              "revoked last": connect(RANGE[29], 443), "after them": connect(RANGE[30], 443),
                              "last": connect(RANGE[-1], 443), "net low": connect("100.64.1.5", 443),
                              "net high": connect("100.64.1.200", 443), "just before them": connect(RANGE[8], 443)}

# 6. CONTROL: the same list as one rule for each address, in one batch (the form of 0.2.82)
sh("nft", "delete", "table", "inet", "agent_sandbox")
old = ["table inet old_form {", " chain output { type filter hook output priority 10; policy accept;"]
old += [f"  ip6 daddr {address} tcp dport 443 accept" for address in V6] + [f"  ip6 daddr {address} tcp dport 8443 accept" for address in V6]
old += [" }", "}", ""]
done = sh("nft", "-f", "-", data="\n".join(old).encode(), check=False)
report["control one rule each"] = {"rules": 2 * len(V6), "bytes": len("\n".join(old)), "returncode": done.returncode,
                                   "stderr": done.stderr.decode(errors="replace")[:300]}
print(json.dumps({"report": report}))
