"""Runs as root in a network namespace of its own (tests/test_udp_relay_live.py starts it with unshare): loads the
sandbox's firewall as the launcher writes it for `--allow-udp 192.0.2.10:161` - the NAT chain udp_relay and the
filter's passes -, runs the connection proxy's UDP relay (runtime.UdpRelay) as the proxy's user, a UDP echo server on
192.0.2.10 in a second namespace behind a veth pair, and sends datagrams as the agent's user. Prints one JSON report:

  "relayed"          the agent's datagram to the pair came back answered ("echo:..."), from the pair's address as the
                     agent sees it, and the echo server saw it from the relay's own socket - not the agent's
  "records"          what the relay recorded (event udp, its chunks)
  "other port"       the agent's datagram to another UDP port of the target: refused (EPERM) and never seen there
  "other host"       the agent's datagram to another address: refused (EPERM)
  "proxy other port" the proxy's own user to a port that is no pair: refused (EPERM) - the relay's passes are the pairs
  "cut"              with the kill switch on (mode all): the agent's datagram to the pair is refused

Exit status 5: this namespace has no second user to switch to (an unprivileged user namespace maps root alone) or no
veth: the caller skips. Standard library only.
Usage: udp_relay_probe.py AGENT_SANDBOX_PY"""
import errno
import importlib.util
import json
import os
import socket
import subprocess
import sys
import threading
import time

spec = importlib.util.spec_from_file_location("agent_sandbox_udp_probe", sys.argv[1])
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)
rt = launcher.RUNTIME
AGENT_UID = 1000
TARGET, PORT, OTHER = "192.0.2.10", 161, 162


def sh(*command, data=None, skip=False):
    done = subprocess.run(command, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode != 0:
        print(f"udp_relay_probe: {' '.join(command)} failed ({done.returncode}): "
              f"{done.stderr.decode(errors='replace')}", file=sys.stderr)
        sys.exit(5 if skip else 3)
    return done.stdout.decode(errors="replace")


def can_switch_user():
    pid = os.fork()
    if pid == 0:
        try:
            os.setgid(AGENT_UID)
            os.setuid(AGENT_UID)
        except OSError:
            os._exit(1)
        os._exit(0)
    return os.waitpid(pid, 0)[1] == 0


if not can_switch_user():
    print("udp_relay_probe: no second user in this namespace", file=sys.stderr)
    sys.exit(5)

sh("ip", "link", "set", "lo", "up")
sh("ip", "link", "add", "d0", "type", "dummy")
sh("ip", "link", "set", "d0", "up")
sh("ip", "addr", "add", "192.168.1.10/24", "dev", "d0")
sh("ip", "route", "add", "default", "via", "192.168.1.1", "dev", "d0")

# The target: an echo server on 192.0.2.10 (ports 161 and 162) in a namespace of its own, behind a veth pair. It
# prints what it saw ("PORT SOURCE-ADDRESS SOURCE-PORT DATA-HEX") as lines.
ECHO = r"""
import socket, subprocess, sys, time, selectors
for _ in range(200):
    if subprocess.run(["ip", "link", "show", "v1"], capture_output=True).returncode == 0:
        break
    time.sleep(0.05)
for command in (["ip", "link", "set", "lo", "up"], ["ip", "addr", "add", "192.0.2.10/24", "dev", "v1"],
                ["ip", "link", "set", "v1", "up"]):
    subprocess.run(command, check=True)
chosen = selectors.DefaultSelector()
for port in (161, 162):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for _ in range(100):
        try:
            sock.bind(("192.0.2.10", port))
            break
        except OSError:
            time.sleep(0.05)
    chosen.register(sock, selectors.EVENT_READ)
print("ready", flush=True)
while True:
    for key, _ in chosen.select():
        data, peer = key.fileobj.recvfrom(65535)
        print(key.fileobj.getsockname()[1], peer[0], peer[1], data.hex(), flush=True)
        key.fileobj.sendto(b"echo:" + data, peer)
"""
echo = subprocess.Popen(["unshare", "--net", sys.executable, "-I", "-c", ECHO], stdout=subprocess.PIPE, text=True)
time.sleep(0.2)
sh("ip", "link", "add", "v0", "type", "veth", "peer", "name", "v1", skip=True)
sh("ip", "link", "set", "v1", "netns", str(echo.pid))
sh("ip", "addr", "add", "192.0.2.1/24", "dev", "v0")
sh("ip", "link", "set", "v0", "up")
if echo.stdout.readline().strip() != "ready":
    print("udp_relay_probe: the echo server did not start", file=sys.stderr)
    sys.exit(3)
seen = []
threading.Thread(target=lambda: [seen.append(line.split()) for line in echo.stdout], daemon=True).start()

a = launcher.parse_args(["codex", "--allow-udp", f"{TARGET}:{PORT}"])
pairs = launcher.udp_targets(a)
table = launcher.firewall_rules(a.allow, [], log=True, dns=launcher.nameservers(a), tcp=launcher.tcp_targets(a),
                                udp=pairs, proxy={"port": rt.PROXY_PORT, "loopback": []}, gate={"ask": True})
sh("nft", "flush", "ruleset")
sh("nft", "-f", "-", data=table.encode())
allow = {"udp": rt.udp_relay_entries(rt.udp_relay_map(pairs))}


def as_user(uid, job):
    """JOB() run in a child as UID; its result (JSON) back."""
    read, write = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(read)
        try:
            os.setgroups([])
            os.setgid(uid)
            os.setuid(uid)
            result = job()
        except Exception as exc:  # noqa: BLE001 - said in the report
            result = f"error {type(exc).__name__}: {exc}"
        os.write(write, json.dumps(result).encode())
        os._exit(0)
    os.close(write)
    data = b""
    while chunk := os.read(read, 65536):
        data += chunk
    os.close(read)
    os.waitpid(pid, 0)
    return json.loads(data)


def send(address, port, data=b"ping", timeout=2.0):
    def job():
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(timeout)
        try:
            sock.sendto(data, (address, port))
            answer, peer = sock.recvfrom(65535)
            return {"answer": answer.decode(errors="replace"), "from": list(peer), "source": sock.getsockname()[1]}
        except socket.timeout:
            return "no answer"
        except OSError as exc:
            return "refused" if exc.errno in (errno.EPERM, errno.EACCES) else f"error {errno.errorcode.get(exc.errno)}"
        finally:
            sock.close()
    return job


# The relay, as the proxy's user (its sockets are what `meta skuid PROXY_UID` lets reach the pairs).
records_read, records_write = os.pipe()
relay_pid = os.fork()
if relay_pid == 0:
    os.close(records_read)
    os.setgroups([])
    os.setgid(rt.PROXY_UID)
    os.setuid(rt.PROXY_UID)

    class Server:
        def __init__(self):
            self.stopped, self.lock, self.counter, self.config, self.who = threading.Event(), threading.Lock(), 0, {}, None

        def allow(self):
            return allow

        def log(self, record):
            os.write(records_write, (json.dumps(record) + "\n").encode())
    relay = rt.UdpRelay(Server(), quiet=0.3)
    relay.sync()
    threading.Thread(target=relay.write_records, args=(threading.Event(),), daemon=True).start()
    relay.run(threading.Event(), every=0.1)
    os._exit(0)
os.close(records_write)
records = []


def read_records():
    with os.fdopen(records_read) as stream:
        for line in stream:
            records.append(json.loads(line))
threading.Thread(target=read_records, daemon=True).start()
time.sleep(0.5)

report = {}
report["relayed"] = as_user(AGENT_UID, send(TARGET, PORT, b"ping"))
time.sleep(0.2)
report["seen by the target"] = [entry for entry in seen if entry[0] == str(PORT)]
report["other port"] = as_user(AGENT_UID, send(TARGET, OTHER, b"other", timeout=1.0))
report["other host"] = as_user(AGENT_UID, send("203.0.113.9", PORT, b"other", timeout=1.0))
report["proxy other port"] = as_user(rt.PROXY_UID, send(TARGET, OTHER, b"proxy", timeout=1.0))
time.sleep(0.2)
report["seen on the other port"] = [entry for entry in seen if entry[0] == str(OTHER)]
deadline = time.monotonic() + 5
while not [r for r in records if r.get("event") == "udp"] and time.monotonic() < deadline:
    time.sleep(0.1)
report["records"] = [r for r in records if r.get("event") == "udp"]
sh("nft", "-f", "-", data=rt.cut_rules({"mode": "all", "host_ports": []}).encode())
report["cut"] = as_user(AGENT_UID, send(TARGET, PORT, b"after the cut", timeout=1.0))
os.kill(relay_pid, 9)
echo.kill()
print(json.dumps({"report": report}))
