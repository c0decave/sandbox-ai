"""Drives the prototype with the OpenSSH clients of this machine: ssh, scp (SFTP and legacy -O), sftp, a PTY session,
port forwarding, a refused command, `ssh -vv` negotiation.  Usage: python run_demo.py WORKDIR"""
import json
import os
import pty
import select
import subprocess
import sys
import time

W = os.path.abspath(sys.argv[1])
HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
UP, PX = 22001, 22002
os.makedirs(W, exist_ok=True)
jail = os.path.join(W, "jail")
rec = os.path.join(W, "rec")
cdir = os.path.join(W, "client")          # the agent's side: NO private key in here
for d in (jail, rec, cdir):
    os.makedirs(d, exist_ok=True)


def sh(*a, **kw):
    return subprocess.run(a, capture_output=True, text=True, timeout=60, **kw)


def keygen(path):
    if not os.path.exists(path):
        sh("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", path)


keygen(os.path.join(W, "up_host"))       # upstream's host key (pinned by the proxy)
keygen(os.path.join(W, "real_key"))      # the REAL key: only the proxy reads it
keygen(os.path.join(W, "proxy_host"))    # per-run host key of the proxy
pin = "[127.0.0.1]:%d %s" % (UP, open(os.path.join(W, "up_host.pub")).read().split()[0] + " " + open(os.path.join(W, "up_host.pub")).read().split()[1])
proxy_pub = open(os.path.join(W, "proxy_host.pub")).read().split()
with open(os.path.join(cdir, "known_hosts"), "w") as f:      # host key trust inside the sandbox (like the CA)
    f.write("[127.0.0.1]:%d %s %s\n" % (PX, proxy_pub[0], proxy_pub[1]))
with open(os.path.join(cdir, "config"), "w") as f:
    f.write("""Host target
  HostName 127.0.0.1
  Port %d
  User tester
  UserKnownHostsFile %s
  StrictHostKeyChecking yes
  IdentityFile none
  IdentitiesOnly yes
  PreferredAuthentications none
  ForwardAgent no
  BatchMode yes
""" % (PX, os.path.join(cdir, "known_hosts")))
CFG = ["-F", os.path.join(cdir, "config")]

procs = []


def spawn(*a):
    p = subprocess.Popen(a, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    procs.append(p)
    p.stdout.readline()   # waits for the "listening" line
    return p


try:
    spawn(PY, os.path.join(HERE, "upstream_testd.py"), str(UP), os.path.join(W, "up_host"),
          os.path.join(W, "real_key.pub"), jail)
    spawn(PY, os.path.join(HERE, "sshproxy_proto.py"), "--listen", "127.0.0.1:%d" % PX, "--host-key",
          os.path.join(W, "proxy_host"), "--target", "127.0.0.1:%d" % UP, "--upstream-key",
          os.path.join(W, "real_key"), "--upstream-known-hosts", pin, "--record-dir", rec,
          "--deny-exec", "rm -rf")
    res = {}

    # 1. exec through the proxy; -vv shows what OpenSSH negotiates
    r = sh("ssh", *CFG, "-vv", "target", "echo hello-from-upstream; id -un; pwd")
    res["exec_stdout"] = r.stdout.strip().splitlines()
    neg = [l for l in r.stderr.splitlines() if any(k in l for k in (
        "kex: algorithm:", "kex: host key algorithm:", "kex: server->client cipher", "kex: client->server cipher",
        "Server host key:", "Authenticated to", "Remote protocol version", "SSH2_MSG_KEX_ECDH_REPLY"))]
    res["negotiated"] = neg
    res["offered_by_client"] = [l.split("peer server KEXINIT proposal")[0] for l in r.stderr.splitlines() if "kex_exchange_identification" in l][:0]

    # 2. refused command (policy), exit status passed through
    r = sh("ssh", *CFG, "target", "rm -rf /tmp/x")
    res["refused"] = (r.returncode, r.stderr.strip())
    r = sh("ssh", *CFG, "target", "exit 7")
    res["exit_status"] = r.returncode

    r = sh("ssh", *CFG, "-s", "target", "netconf")
    res["other_subsystem_refused"] = (r.returncode, r.stderr.strip()[-80:])

    # 3. scp / sftp (OpenSSH 9.2: scp speaks SFTP by default; -O the legacy protocol)
    src = os.path.join(W, "payload.bin")
    with open(src, "wb") as f:
        f.write(os.urandom(2_000_000))
    t = time.time()
    r = sh("scp", *CFG, src, "target:up1.bin")
    res["scp_sftp_upload"] = (r.returncode, r.stderr.strip(), round(time.time() - t, 2))
    r = sh("scp", *CFG, "-O", src, "target:up2.bin")
    res["scp_legacy_upload"] = (r.returncode, r.stderr.strip())
    r = sh("scp", *CFG, "target:up1.bin", os.path.join(W, "down1.bin"))
    res["scp_download"] = (r.returncode, r.stderr.strip())
    res["scp_roundtrip_equal"] = os.path.exists(os.path.join(W, "down1.bin")) and open(src, "rb").read() == open(os.path.join(W, "down1.bin"), "rb").read()
    batch = os.path.join(W, "sftp.batch")
    open(batch, "w").write("mkdir dir1\nput %s dir1/p.bin\nls dir1\nrename dir1/p.bin dir1/q.bin\nrm dir1/q.bin\nrmdir dir1\nget up1.bin %s\n"
                           % (src, os.path.join(W, "down2.bin")))
    r = sh("sftp", *CFG, "-b", batch, "target")
    res["sftp_batch"] = (r.returncode, r.stdout.strip().splitlines()[-3:], r.stderr.strip()[-200:])
    r = sh("scp", *CFG, "target:.ssh/id_rsa", os.path.join(W, "x"))
    res["sftp_keylike_refused"] = (r.returncode, r.stderr.strip()[-120:])

    # 4. git-over-ssh shape: an exec of git-upload-pack-like command with stdin/stdout streams
    r = subprocess.run(["ssh", *CFG, "target", "cat > from-stdin.txt; wc -c from-stdin.txt"], input="abc" * 1000, text=True,
                       capture_output=True, timeout=30)
    res["stdin_stream"] = r.stdout.strip()

    # 5. forwarding refused (the client opens its local listener; the proxy refuses the channel)
    p = subprocess.Popen(["ssh", *CFG, "-N", "-L", "22999:127.0.0.1:22", "target"],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(1.5)
    r = subprocess.run(["bash", "-c", "exec 3<>/dev/tcp/127.0.0.1/22999; timeout 2 head -c 20 <&3 | wc -c"], capture_output=True, text=True)
    p.terminate()
    res["local_forward_bytes_through"] = r.stdout.strip()
    p = subprocess.run(["ssh", *CFG, "-N", "-o", "ExitOnForwardFailure=yes", "-R", "22998:127.0.0.1:22", "target"],
                       capture_output=True, text=True, timeout=20)
    res["remote_forward"] = (p.returncode, p.stderr.strip()[-100:])
    # algorithm policy: a client that only knows legacy crypto cannot connect; a post-quantum client can
    for name, opts in (("legacy_kex", ["-oKexAlgorithms=diffie-hellman-group14-sha1"]),
                       ("legacy_cipher", ["-oCiphers=aes128-cbc"]),
                       ("rsa_sha1_hostkey", ["-oHostKeyAlgorithms=ssh-rsa"]),
                       ("hmac_non_etm_only", ["-oCiphers=aes256-ctr", "-oMACs=hmac-sha2-256"])):
        r = sh("ssh", *CFG, *opts, "target", "true")
        res["refused_" + name] = (r.returncode, r.stderr.strip().splitlines()[-1][:110] if r.stderr.strip() else "")
    res["asyncssh_client_negotiation"] = subprocess.run(
        [PY, os.path.join(HERE, "pq_client.py"), str(PX), os.path.join(cdir, "known_hosts")],
        capture_output=True, text=True).stdout.strip().splitlines()

    # throughput: 30 MB through the proxy vs straight to the upstream (real key, only for this measurement)
    big = os.path.join(W, "big.bin")
    with open(big, "wb") as f:
        f.write(os.urandom(30_000_000))
    t = time.time(); r = sh("scp", *CFG, big, "target:big1.bin"); via = time.time() - t
    t = time.time(); r2 = sh("scp", "-q", "-P", str(UP), "-i", os.path.join(W, "real_key"), "-o", "IdentitiesOnly=yes",
                           "-o", "UserKnownHostsFile=" + os.path.join(W, "direct_kh"), "-o", "StrictHostKeyChecking=no", big, "tester@127.0.0.1:big2.bin"); direct = time.time() - t
    res["throughput_30MB_seconds"] = {"via_proxy": round(via, 2), "direct_to_asyncssh_upstream": round(direct, 2), "rc": [r.returncode, r2.returncode]}

    # 6. interactive PTY session -> asciicast
    pid, fd = pty.fork()
    if pid == 0:
        os.execvp("ssh", ["ssh", *CFG, "-tt", "target"])
    out = b""

    def pump(t=1.2):
        global out
        end = time.time() + t
        while time.time() < end:
            if select.select([fd], [], [], 0.1)[0]:
                try:
                    out += os.read(fd, 65536)
                except OSError:
                    return

    pump(1.5)
    live = []
    for line in ("echo typed-in-session $((6*7))\n", "stty size\n", "ls\n", "exit\n"):
        os.write(fd, line.encode())
        pump(0.8)
        cs = sorted(f for f in os.listdir(rec) if f.endswith(".cast"))
        live.append(sum(1 for _ in open(os.path.join(rec, cs[-1]))) if cs else 0)   # live view = the file grows while the session runs
    os.waitpid(pid, 0)
    res["live_cast_lines_after_each_input"] = live
    res["pty_screen_has_output"] = b"typed-in-session 42" in out

    time.sleep(0.5)
    res["client_has_real_key"] = [f for f in os.listdir(cdir)]
    # what the recordings hold
    casts = sorted(f for f in os.listdir(rec) if f.endswith(".cast"))
    res["casts"] = casts
    if casts:
        lines = open(os.path.join(rec, casts[-1])).read().splitlines()
        res["cast_header"] = json.loads(lines[0])
        res["cast_events"] = len(lines) - 1
        res["cast_has_typed_command"] = any("typed-in-session 42" in l for l in lines[1:])
    ev = [json.loads(l) for l in open(os.path.join(rec, "events.jsonl"))]
    from collections import Counter
    res["event_types"] = dict(Counter(e["type"] for e in ev))
    res["sftp_ops"] = dict(Counter(e.get("op") for e in ev if e["type"] == "sftp"))
    res["exec_events"] = [(e["command"], e["allowed"]) for e in ev if e["type"] == "exec"]
    res["subsystem_events"] = [e["subsystem"] for e in ev if e["type"] == "subsystem-refused"]
    res["forward_events"] = [(e["kind"]) for e in ev if e["type"] == "forward-refused"]
    res["upstream_negotiated"] = [(e["kex_offered"], e["cipher"]) for e in ev if e["type"] == "upstream-ok"][:1]
    print(json.dumps(res, indent=1, default=str))
finally:
    for p in procs:
        p.terminate()
