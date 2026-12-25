"""End to end through the guard of a connection (mcp_egress.py --internal-egress-guard, as the bridge runs it): a
"session" server of a running session, whose supervisor answers on the run's real control socket (runtime.
control_server with a real RuntimeNetwork). The server connects to an address the session's allow-list holds
(sandbox-ai net allow --allow): opened. The human takes it back (net revoke): within seconds the guard empties the
server's table - the address closed, the connections there ended - where it stayed open until the server's next
connection (review 0.2.81 b).

Podman, nsenter, nft and the watch in the server's namespace are stand-ins that record what they are given; the
session (net.running: its run.json), its hosts file, the control socket, the gate, the watch's threads and the poll
are the real ones. What only a kernel shows (the flush ending an open connection): a live check."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_fakes import Host  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
IMAGE = "ghcr.io/c0decave/sandbox-ai-mcp-web-fetch@sha256:" + "a" * 64
PASTA = "pasta:--no-map-gw,-t,none,-u,none,-T,none,-U,none"
ADDRESS, PORT = "198.51.100.7", 8080

# podman as the guard meets it; the watch of the namespace says a refusal once and answers what it is written.
PODMAN = r'''#!PYTHON
import json, os, sys, threading, time
args = sys.argv[1:]
record = os.environ["E2E_RECORD"]
if args[:1] == ["create"]:
    print("5" * 64)
elif args[:1] in (["init"], ["rm"]):
    pass
elif args[:2] == ["container", "inspect"]:
    print("pasta|/run/user/1000/netns/netns-e2e|" + os.environ["E2E_RESOLV"] + "|false")
elif args[:1] == ["unshare"] and "egress-watch" in args:
    print(json.dumps({"watching": True, "dns": True}), flush=True)
    threading.Timer(0.3, lambda: print(json.dumps({"refused": ["ADDRESS", "tcp", PORT]}), flush=True)).start()
    for line in sys.stdin:
        message = json.loads(line)
        with open(record, "a") as out:
            out.write(line)
        ident = {"id": message["id"]} if "id" in message else {}
        if "flush" in message:
            print(json.dumps({"flushed": message["flush"], **ident}), flush=True)
        elif "release" in message:
            print(json.dumps({"released": message["release"], **ident}), flush=True)
elif args[:1] == ["unshare"] and args[-2:] == ["-f", "-"]:
    with open(record + ".nft", "w") as out:
        out.write(sys.stdin.read())
elif args[:1] == ["unshare"] and "list" in args:
    print(open(record + ".nft").read(), end="")
elif args[:1] == ["start"]:
    sys.stdin.read()
else:
    print("fake podman: not this: " + " ".join(args), file=sys.stderr)
    sys.exit(125)
'''


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def recorded(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def wait_for(check, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.1)
    return bool(check())


def test_e2e_a_net_revoke_of_the_session_closes_what_its_mcp_server_had_open(tmp_path):
    host = Host(tmp_path / "h")
    podman = host.bin / "podman"
    podman.write_text(PODMAN.replace("PYTHON", sys.executable, 1).replace("ADDRESS", ADDRESS).replace("PORT", str(PORT)))
    podman.chmod(0o755)
    for tool in ("nft", "nsenter"):
        (host.bin / tool).write_text("#!/bin/sh\nexit 0\n")
        (host.bin / tool).chmod(0o755)
    record, resolv = host.directory / "watch.jsonl", host.directory / "resolv.conf"
    resolv.write_text("nameserver 169.254.1.1\n")
    # The session: a run of this user, registered and alive, with its hosts file and its supervisor's control socket.
    run = Path(host.env["XDG_RUNTIME_DIR"]) / "sandbox-ai" / "runs" / "run-e2e"
    session_dir = host.directory / "session"
    run.mkdir(parents=True)
    session_dir.mkdir()
    (session_dir / "hosts").write_text("127.0.0.1 localhost\n")
    (run / "run.json").write_text(json.dumps({"run": "run-e2e", "start": "start-e2e", "name": "demo",
                                              "pid": os.getpid(), "session_dir": str(session_dir)}))
    runtime = load("sandbox_runtime_revoke_e2e", "runtime.py")
    network = runtime.RuntimeNetwork({}, apply=lambda script: None)
    network.change({"op": "allow", "nets": ["198.51.100.0/24"]})  # (sandbox-ai net allow demo --allow 198.51.100.0/24)
    stop = threading.Event()
    threading.Thread(target=runtime.control_server, args=(run / "control.sock", network, stop), daemon=True).start()
    assert wait_for((run / "control.sock").exists, 5)
    eg = load("sandbox_mcp_egress_revoke_e2e", "mcp_egress.py")
    state = host.directory / "state"
    state.mkdir()
    config = eg.egress_config({"network": "full"}, network=PASTA, server="sess", state=state,
                              session={"key": "start-e2e", "kind": "start"})
    config["defaults"] = str(host.directory / "no-defaults.json")  # (sandbox-ai's own: the session's, no TLS check)
    env = {**host.env, "E2E_RECORD": str(record), "E2E_RESOLV": str(resolv)}
    guard = subprocess.Popen([sys.executable, "-I", str(SANDBOX / "mcp_egress.py"), "--internal-egress-guard",
                              eg.encoded(config), "--", "podman", "run", f"--network={PASTA}", "--dns=127.0.0.1",
                              IMAGE], stdin=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    said = []
    reader = threading.Thread(target=lambda: said.extend(guard.stderr), daemon=True)
    reader.start()
    try:
        pin = {"release": {"allow_tcp": [], "allow_private": [], "pins": [[ADDRESS, PORT]]}}
        assert wait_for(lambda: pin["release"] in [m.get("release") for m in recorded(record)], 30), \
            ("the session's allow-list holds the address: opened", recorded(record), said)
        assert not [m for m in recorded(record) if "flush" in m]
        time.sleep(eg.REVOKE_LOOK_SECONDS + 2)
        assert not [m for m in recorded(record) if "flush" in m], "nothing was taken back: nothing is flushed"
        network.change({"op": "revoke", "nets": ["198.51.100.0/24"]})  # (sandbox-ai net revoke demo --allow ...)
        assert wait_for(lambda: [m for m in recorded(record) if "flush" in m], 30), \
            ("the revoke reaches the server's table", recorded(record), said)
        flushed = [m["flush"] for m in recorded(record) if "flush" in m]
        assert flushed == [{"block": None, "own": []}]
        after = recorded(record)[[("flush" in m) for m in recorded(record)].index(True) + 1:]
        assert not [m for m in after if (m.get("release") or {}).get("pins")], "and it is not pinned again"
        time.sleep(eg.REVOKE_LOOK_SECONDS + 2)
        assert len([m for m in recorded(record) if "flush" in m]) == 1, "once: not at every look"
    finally:
        guard.stdin.close()
        try:
            guard.wait(timeout=30)
        except subprocess.TimeoutExpired:
            guard.kill()
            guard.wait()
        stop.set()
    reader.join(5)
    text = "".join(said)
    assert guard.returncode == 0, text
    # (the network itself, opened whole in its table, and the address pinned at its refusal)
    assert f"its session no longer allows 198.51.100.0/24, {ADDRESS}:{PORT}: closed" in text, text
