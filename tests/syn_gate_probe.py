"""Runs as root in a network namespace of its own (tests/test_syn_gate_live.py starts it with unshare): loads the sandbox's
firewall as the launcher writes it - with the connection proxy's redirect and the SYN gate - then tries TCP connections
with the kernel's nftables, and prints one JSON report {attempt: outcome}:

  "proxy"    the redirect handed the connection to the proxy's listener: the handshake completed
  "held"     connect() got no answer within the time (the SYN was dropped: a client sends it again) and the proxy's
             listener saw no connection at all
  "refused"  the firewall answered with a reset (ECONNREFUSED): a closed port

The point of the gate: a destination that is not allowed never completes a handshake with the proxy ("held" or
"refused", never "proxy"); one the human allowed meanwhile does. Without questions the refusal is also RECORDED where
the user looks: the firewall puts the destination the agent meant into the denied sets (chain "proxied", before the
reset) and the supervisor's own reader (runtime.poll_denied, with the real `nft -j list set`) writes it to
egress-denied.jsonl - the report's "recorded" entries say what that file holds after each round. Standard library
only.
Usage: syn_gate_probe.py AGENT_SANDBOX_PY"""
import errno
import importlib.util
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

spec = importlib.util.spec_from_file_location("agent_sandbox_probe", sys.argv[1])
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)
rt = launcher.RUNTIME
PROXY_PORT = rt.PROXY_PORT


def sh(*command, data=None):
    done = subprocess.run(command, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode != 0:
        print(f"syn_gate_probe: {' '.join(command)} failed ({done.returncode}): {done.stderr.decode(errors='replace')}"
              f"\n--- its input:\n{(data or b'').decode(errors='replace')}", file=sys.stderr)
        sys.exit(3)
    return done.stdout.decode(errors="replace")


sh("ip", "link", "set", "lo", "up")
sh("ip", "link", "add", "d0", "type", "dummy")
sh("ip", "link", "set", "d0", "up")
sh("ip", "addr", "add", "192.168.1.10/24", "dev", "d0")
sh("ip", "route", "add", "default", "via", "192.168.1.1", "dev", "d0")
sh("ip", "-6", "addr", "add", "fd00:1::10/64", "dev", "d0", "nodad")
sh("ip", "-6", "route", "add", "default", "via", "fd00:1::1", "dev", "d0")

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


def connect(family, address, port):
    before = len(accepted)
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.settimeout(1.5)
    try:
        sock.connect((address, port))
    except socket.timeout:
        return "held" if len(accepted) == before else "proxy"
    except OSError as exc:
        return "refused" if exc.errno == errno.ECONNREFUSED else f"error {errno.errorcode.get(exc.errno, exc.errno)}"
    finally:
        sock.close()
    time.sleep(0.1)
    return "proxy"


ATTEMPTS = {
    "allowed address 192.0.2.10:443": (socket.AF_INET, "192.0.2.10", 443),
    "allowed network 198.51.100.7:25": (socket.AF_INET, "198.51.100.7", 25),
    "allowed target 10.0.0.5:11434": (socket.AF_INET, "10.0.0.5", 11434),
    "its address, another port 192.0.2.10:80": (socket.AF_INET, "192.0.2.10", 80),
    "internet 203.0.113.9:443": (socket.AF_INET, "203.0.113.9", 443),
    "resolver 1.1.1.1:443": (socket.AF_INET, "1.1.1.1", 443),
    "metadata 169.254.169.254:80": (socket.AF_INET, "169.254.169.254", 80),
    "lan 192.168.1.20:22": (socket.AF_INET, "192.168.1.20", 22),
    "internet6 [2001:db8::9]:443": (socket.AF_INET6, "2001:db8::9", 443),
    "lan6 [fd00:1::20]:22": (socket.AF_INET6, "fd00:1::20", 22),
}


def report_of():
    return {name: connect(*attempt) for name, attempt in ATTEMPTS.items()}


def recorded():
    """["protocol address:port"]: what the supervisor's reader of the denied sets (the one the run uses, with the
    kernel's nft) writes to egress-denied.jsonl now - the visible record of the refusals."""
    rt.LOG_DIR = Path(tempfile.mkdtemp(prefix="syn-gate-"))
    if not rt.poll_denied(set()):
        print("syn_gate_probe: poll_denied could not run nft", file=sys.stderr)
        sys.exit(4)
    log = rt.LOG_DIR / "egress-denied.jsonl"
    found = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    return sorted(f"{r['protocol']} {'[' + r['address'] + ']' if ':' in r['address'] else r['address']}:{r['port']}"
                  for r in found)


def load(ask, refused=(), extra_tcp=(), probed=None):
    """The firewall as a start writes it (the proxy's allow-list: the address, a network, an --llm server's port).
    PROBED [(address, port, state)]: what the proxy's own dial found (dial first: runtime.ProbeResults puts it into the
    firewall); by default the destinations allowed by an address range or an address and port are open."""
    sh("nft", "flush", "ruleset")
    tcp = [("10.0.0.5", 11434), *extra_tcp]
    table = launcher.firewall_rules(["198.51.100.0/24"], ["192.0.2.10"], tcp=tcp, log=True,
                                    proxy={"port": PROXY_PORT, "loopback": []}, gate={"ask": ask})
    sh("nft", "-f", "-", data=table.encode())
    if refused:  # the supervisor's own commands (SynWatch): the human denied them
        allow = {"nets": ["198.51.100.0/24"], "https": ["192.0.2.10/32"], "tcp": [list(t) for t in tcp]}
        sh("nft", "-f", "-", data=rt.gate_rules(allow, (), refused).encode())
    if probed is None:
        probed = [("198.51.100.7", 25, "open"), *((address, port, "open") for address, port in tcp)]
    if probed:  # the supervisor's own way: ProbeResults with this kernel's nft
        results = rt.ProbeResults(None, apply=lambda text: sh("nft", "-f", "-", data=text.encode()))
        for address, port, state in probed:
            results.put({"address": address, "port": port, "state": state})
        results.flush()


report = {}
load(ask=True)
report["asking"] = report_of()
report["asking recorded"] = recorded()  # (the question is the record there: the chain only drops)
load(ask=False)
report["not asking"] = report_of()
report["not asking recorded"] = recorded()
load(ask=True, refused=[("203.0.113.9", 443), ("2001:db8::9", 443)])
report["denied"] = report_of()
load(ask=True, extra_tcp=[("203.0.113.9", 443)])  # the human allowed it while the client's SYN came again
report["allowed meanwhile"] = {"internet 203.0.113.9:443": connect(socket.AF_INET, "203.0.113.9", 443),
                               "resolver 1.1.1.1:443": connect(socket.AF_INET, "1.1.1.1", 443)}
# Dial first (review of ARTEX r2, finding 1): what an address range or an address and port let through waits for the
# proxy's own dial and then answers as the destination did - a connect scan sees the true state of each port.
DIALED = {"open 198.51.100.7:25": (socket.AF_INET, "198.51.100.7", 25),
          "closed 198.51.100.7:23": (socket.AF_INET, "198.51.100.7", 23),
          "unreachable 198.51.100.8:80": (socket.AF_INET, "198.51.100.8", 80),
          "not answered 198.51.100.7:24": (socket.AF_INET, "198.51.100.7", 24),
          "closed target 10.0.0.5:11434": (socket.AF_INET, "10.0.0.5", 11434),
          "allowed address 192.0.2.10:443": (socket.AF_INET, "192.0.2.10", 443),
          "not allowed, answered open 203.0.113.9:443": (socket.AF_INET, "203.0.113.9", 443)}
load(ask=True, probed=[])
report["dial first, nothing answered"] = {name: connect(*attempt) for name, attempt in DIALED.items()}
load(ask=True, probed=[("198.51.100.7", 25, "open"), ("198.51.100.7", 23, "closed"), ("198.51.100.8", 80, "unreachable"),
                       ("10.0.0.5", 11434, "open"), ("10.0.0.5", 11434, "closed"), ("203.0.113.9", 443, "open")])
report["dial first"] = {name: connect(*attempt) for name, attempt in DIALED.items()}
# Dial first switched off (nft refused the answers, the proxy cannot see the sockets): everything allowed goes through.
off = rt.ProbeResults(None, apply=lambda text: sh("nft", "-f", "-", data=text.encode()))
off.switch_off("a test")
report["dial first off"] = {name: connect(*attempt) for name, attempt in DIALED.items()}
print(json.dumps({"report": report}))
