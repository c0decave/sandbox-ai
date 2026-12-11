"""Test helpers of variant 1 (the key container: OpenSSH's ssh-agent behind a thin filter): keys made by ssh-keygen, host
keys, a bound session. No real host names or paths: example.org, 192.0.2.x. The helpers that need OpenSSH say so
(openssh_ok) and the tests that use them skip where it is absent or older than 8.9."""
import base64
import importlib.util
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]


def load_module():
    spec = importlib.util.spec_from_file_location("ssh_key_agent_under_test", ROOT / "sandbox" / "ssh_key_agent.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


k = load_module()


def have(tool):
    return shutil.which(tool) is not None


def openssh_version():
    if not have("ssh"):
        return None
    # (the tests' PATH has a stub for ssh that reaches no host; `ssh -V` connects nowhere: the real one may answer)
    done = subprocess.run(["ssh", "-V"], capture_output=True, text=True,
                          env={**os.environ, "SANDBOX_AI_TEST_REAL_SSH": "1"})
    found = re.search(r"OpenSSH_(\d+)\.(\d+)", done.stdout + done.stderr)
    return (int(found[1]), int(found[2])) if found else None


def openssh_ok():
    """ssh-agent, ssh-add and ssh-keygen of OpenSSH 8.9 or later are here (the container needs them)."""
    version = openssh_version()
    return bool(version and version >= (8, 9) and have("ssh-agent") and have("ssh-add") and have("ssh-keygen"))


needs_openssh = None  # (set by the test modules: pytest.mark.skipif(not openssh_ok(), ...))


def keygen(kind="ed25519", bits=None, passphrase=""):
    """(private text, public line) made by ssh-keygen."""
    directory = tempfile.mkdtemp(prefix="sshkey-test-")
    try:
        path = os.path.join(directory, "id")
        command = ["ssh-keygen", "-q", "-t", kind, "-N", passphrase, "-C", "test@example.org", "-f", path]
        if bits:
            command += ["-b", str(bits)]
        subprocess.run(command, check=True, capture_output=True)
        return Path(path).read_text(), Path(path + ".pub").read_text().strip()
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def blob_of(line):
    return base64.b64decode(line.split()[1])


def fake_private_key(kind="ssh-ed25519"):
    """A file of the OpenSSH private key format with random bytes where the keys are: for what only reads its framing
    (the public key, the cipher). ssh-add would refuse it."""
    public = k.pack_string(kind) + k.pack_string(os.urandom(32))
    check = os.urandom(4)
    body = check + check + k.pack_string(kind) + k.pack_string(os.urandom(32)) + k.pack_string(os.urandom(64)) \
        + k.pack_string("test@example.org")
    while len(body) % 8:
        body += bytes([len(body) % 8])
    raw = b"openssh-key-v1\x00" + k.pack_string("none") + k.pack_string("none") + k.pack_string(b"") + k.pack_u32(1) \
        + k.pack_string(public) + k.pack_string(body)
    text = base64.b64encode(raw).decode()
    lines = [text[i:i + 70] for i in range(0, len(text), 70)]
    return k.PEM_BEGIN + "\n" + "\n".join(lines) + "\n" + k.PEM_END + "\n", public


def public_line(blob, host="host.example.org"):
    return f"{host} {k.key_type_of(blob)} {base64.b64encode(blob).decode()}"


class Host:
    """A fake SSH server's host key: a blob and a signature that nothing here checks (the filter does not: ssh-agent
    does - see RealHost)."""

    def __init__(self):
        self.blob = k.pack_string("ssh-ed25519") + k.pack_string(os.urandom(32))

    def line(self, name="host.example.org"):
        return public_line(self.blob, name)

    def bind(self, session=None, forwarding=0, signature=None):
        session = session or os.urandom(32)
        signature = signature if signature is not None else k.pack_string("ssh-ed25519") + k.pack_string(os.urandom(64))
        return session, bind_message(self.blob, session, signature, forwarding)

    def close(self):
        pass


def bind_message(blob, session, signature, forwarding=0):
    return bytes([k.EXTENSION]) + k.pack_string(k.SESSION_BIND) + k.pack_string(blob) + k.pack_string(session) \
        + k.pack_string(signature) + bytes([forwarding])


def short_dir():
    return tempfile.mkdtemp(prefix="sk-", dir="/tmp")


class RealHost:
    """A host key as a real SSH server has one: it signs the session identifier of a bind. Made with ssh-keygen and
    signed by a real ssh-agent that holds it (an agent signs any data for a key without constraints)."""

    def __init__(self):
        self.directory = short_dir()
        path = os.path.join(self.directory, "host")
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", path], check=True, capture_output=True)
        self.blob = blob_of(Path(path + ".pub").read_text())
        self.socket = os.path.join(self.directory, "a.sock")
        self.process = subprocess.Popen(["ssh-agent", "-D", "-a", self.socket], stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, env={"PATH": os.environ["PATH"]})
        for _ in range(100):
            if os.path.exists(self.socket):
                break
            import time
            time.sleep(0.05)
        subprocess.run(["ssh-add", "-q", path], check=True, capture_output=True,
                       env={"PATH": os.environ["PATH"], "SSH_AUTH_SOCK": self.socket})

    def line(self, name="host.example.org"):
        return public_line(self.blob, name)

    def signature(self, session):
        upstream = k.UpstreamSocket(self.socket)
        try:
            reply = upstream.call(sign_request(self.blob, session))
        finally:
            upstream.close()
        assert reply[0] == k.SIGN_RESPONSE
        return k.Reader(reply[1:]).string()

    def bind(self, session=None, forwarding=0, signature=None):
        session = session or os.urandom(32)
        return session, bind_message(self.blob, session, signature if signature is not None
                                     else self.signature(session), forwarding)

    def close(self):
        self.process.terminate()
        self.process.wait(10)
        shutil.rmtree(self.directory, ignore_errors=True)


def userauth_data(session, key_blob, host_blob=None, user="USER", method=None):
    method = method or ("publickey-hostbound-v00@openssh.com" if host_blob else "publickey")
    data = k.pack_string(session) + bytes([50]) + k.pack_string(user) + k.pack_string("ssh-connection") \
        + k.pack_string(method) + bytes([1]) + k.pack_string(k.key_type_of(key_blob)) + k.pack_string(key_blob)
    if host_blob:
        data += k.pack_string(host_blob)
    return data


def sign_request(key_blob, data, flags=0):
    return bytes([k.SIGN_REQUEST]) + k.pack_string(key_blob) + k.pack_string(data) + k.pack_u32(flags)


class FakeUpstream:
    """The real ssh-agent as the filter's unit tests have it: answers by message type and records what it was sent."""

    def __init__(self, blob, bind_ok=True, sign_ok=True, down=False):
        self.blob, self.bind_ok, self.sign_ok, self.down = blob, bind_ok, sign_ok, down
        self.sent, self.closed = [], 0

    def __call__(self):
        return self

    def call(self, message):
        if self.down:
            raise OSError("no agent")
        self.sent.append(bytes(message))
        if message[0] == k.REQUEST_IDENTITIES:
            return bytes([k.IDENTITIES_ANSWER]) + k.pack_u32(1) + k.pack_string(self.blob) + k.pack_string("c")
        if message[0] == k.EXTENSION:
            return bytes([k.SUCCESS]) if self.bind_ok else bytes([k.FAILURE])
        if message[0] == k.SIGN_REQUEST:
            return bytes([k.SIGN_RESPONSE]) + k.pack_string(b"signature") if self.sign_ok else bytes([k.FAILURE])
        return bytes([k.FAILURE])

    def close(self):
        self.closed += 1


class Client:
    """A client of a Filter over a socketpair, served by a thread."""

    def __init__(self, agent):
        self.client, server = socket.socketpair()
        self.thread = threading.Thread(target=k.serve_connection, args=(server, agent, 10), daemon=True)
        self.thread.start()

    def call(self, message):
        self.client.sendall(k.pack_u32(len(message)) + message)
        size = int.from_bytes(self.client.recv(4), "big")
        data = b""
        while len(data) < size:
            data += self.client.recv(size - len(data))
        return data

    def close(self):
        self.client.close()
        self.thread.join(5)
