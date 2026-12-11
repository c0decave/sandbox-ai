"""Variant 1 of the SSH keys the agent never sees: the thin filter in front of OpenSSH's ssh-agent (sandbox/
ssh_key_agent.py). The filter's tests run over a socketpair against a fake upstream - no OpenSSH needed; the tests with
the real ssh-agent, ssh-add and ssh-keygen skip where they are absent or older than 8.9."""
import base64
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest

from ssh_key_agent_helpers import (Client, FakeUpstream, Host, RealHost, bind_message, blob_of, fake_private_key, have,
                                    k, keygen, openssh_ok, public_line, short_dir, sign_request, userauth_data, ROOT)

real_openssh = pytest.mark.skipif(not openssh_ok(), reason="OpenSSH 8.9 or later (ssh-agent, ssh-add, ssh-keygen) is "
                                                           "absent")


OTHER = k.pack_string("ssh-ed25519") + k.pack_string(b"\x01" * 32)


class Recorder:
    def __init__(self, allow=True, reason="allowed", order=None):
        self.events, self.asked, self.results, self.allow, self.reason = [], [], [], allow, reason
        self.order = order if order is not None else []

    def event(self, record):
        self.events.append(record)

    def authorize(self, record):
        self.asked.append(record)
        self.order.append("authorize")
        return self.allow, self.reason

    def result(self, record):
        self.results.append(record)


def make(host=None, upstream=None, **options):
    host = host or Host()
    recorder = options.pop("recorder", None) or Recorder()
    blob = k.pack_string("ssh-ed25519") + k.pack_string(os.urandom(32))
    upstream = upstream or FakeUpstream(blob)
    agent = k.Filter(upstream, [k.parse_known_host(host.line())], name="deploy", event=recorder.event,
                     authorize=recorder.authorize, result=recorder.result, **options)
    return agent, host, upstream.blob, recorder, upstream


# -- the filter -------------------------------------------------------------------------------------------------------

def test_request_identities_goes_to_ssh_agent_and_its_answer_comes_back():
    agent, host, blob, recorder, upstream = make()
    client = Client(agent)
    reply = client.call(bytes([k.REQUEST_IDENTITIES]))
    assert upstream.sent == [bytes([k.REQUEST_IDENTITIES])]
    reader = k.Reader(reply)
    assert reader.byte() == k.IDENTITIES_ANSWER and reader.u32() == 1 and reader.string() == blob
    client.close()
    assert upstream.closed == 1  # (a connection of the real agent per connection, ended with it)


def test_a_sign_request_without_session_bind_is_refused_logged_and_never_passed_on():
    agent, host, blob, recorder, upstream = make()
    client = Client(agent)
    assert client.call(sign_request(blob, userauth_data(os.urandom(32), blob))) == bytes([k.FAILURE])
    assert upstream.sent == [] and recorder.asked == [] and recorder.results == []
    assert recorder.events[-1]["category"] == "ssh-refused" and "session-bind" in recorder.events[-1]["reason"]
    client.close()


def test_a_bound_pinned_session_is_signed_by_ssh_agent_and_logged_with_the_host_key_of_the_bind():
    order = []
    recorder = Recorder(order=order)
    agent, host, blob, recorder, upstream = make(recorder=recorder)
    client = Client(agent)
    session, bind = host.bind()
    assert client.call(bind) == bytes([k.SUCCESS])
    data = userauth_data(session, blob, host.blob)
    request = sign_request(blob, data)
    reply = client.call(request)
    assert reply == bytes([k.SIGN_RESPONSE]) + k.pack_string(b"signature")  # (ssh-agent's own answer)
    assert upstream.sent == [bind, request]  # (passed on whole, unchanged)
    asked = recorder.asked[-1]
    assert asked["hostkey"] == k.fingerprint(host.blob) and asked["hosts"] == ["host.example.org"]
    assert asked["user"] == "USER"
    (result,) = recorder.results
    assert result["ok"] is True and result["hostkey"] == k.fingerprint(host.blob) and result["hosts"] == [
        "host.example.org"]
    client.close()


def test_the_human_is_asked_before_the_signature_is_passed_on():
    seen = []
    agent, host, blob, recorder, upstream = make()
    original = upstream.call
    upstream.call = lambda message: (seen.append(("upstream", message[0])), original(message))[1]
    recorder.authorize = lambda record: (seen.append(("authorize", None)), (True, "yes"))[1]
    agent.authorize = recorder.authorize
    client = Client(agent)
    session, bind = host.bind()
    client.call(bind)
    client.call(sign_request(blob, userauth_data(session, blob, host.blob)))
    assert seen == [("upstream", k.EXTENSION), ("authorize", None), ("upstream", k.SIGN_REQUEST)]
    client.close()


def test_the_plain_publickey_method_is_passed_on_as_well_ssh_agent_decides_the_rest():
    agent, host, blob, recorder, upstream = make()
    client = Client(agent)
    session, bind = host.bind()
    client.call(bind)
    assert client.call(sign_request(blob, userauth_data(session, blob)))[0] == k.SIGN_RESPONSE
    client.close()


def test_a_bind_with_an_unpinned_host_key_is_refused_and_not_passed_on_and_neither_is_the_signature():
    agent, _, blob, recorder, upstream = make()
    other = Host()
    client = Client(agent)
    session, bind = other.bind()
    assert client.call(bind) == bytes([k.FAILURE]) and upstream.sent == []
    assert recorder.events[-1]["category"] == "ssh-refused"
    assert recorder.events[-1]["hostkey"] == k.fingerprint(other.blob)
    assert "not one this key is pinned to" in recorder.events[-1]["reason"]
    assert client.call(sign_request(blob, userauth_data(session, blob, other.blob))) == bytes([k.FAILURE])
    assert upstream.sent == [] and recorder.asked == []
    client.close()


def test_a_bind_ssh_agent_refuses_is_refused_and_so_is_the_signature():
    agent, host, blob, recorder, upstream = make(upstream=FakeUpstream(OTHER, bind_ok=False))
    client = Client(agent)
    session, bind = host.bind()
    assert client.call(bind) == bytes([k.FAILURE])
    assert "ssh-agent refused the session bind" in recorder.events[-1]["reason"]
    assert client.call(sign_request(blob, userauth_data(session, blob))) == bytes([k.FAILURE])
    assert upstream.sent == [bind]
    client.close()


def test_a_forwarded_bind_is_refused_and_not_passed_on():
    agent, host, blob, recorder, upstream = make()
    client = Client(agent)
    _, bind = host.bind(forwarding=1)
    assert client.call(bind) == bytes([k.FAILURE]) and upstream.sent == []
    assert "forwarded" in recorder.events[-1]["reason"]
    client.close()


def test_data_of_another_session_than_the_bound_one_is_refused_and_not_passed_on():
    agent, host, blob, recorder, upstream = make()
    client = Client(agent)
    bind = host.bind()[1]
    client.call(bind)
    assert client.call(sign_request(blob, userauth_data(os.urandom(32), blob, host.blob))) == bytes([k.FAILURE])
    assert "not bound" in recorder.events[-1]["reason"] and upstream.sent == [bind]
    client.close()


def test_a_bind_of_one_connection_does_not_count_on_another():
    agent, host, blob, recorder, upstream = make()
    first, second = Client(agent), Client(agent)
    session, bind = host.bind()
    first.call(bind)
    assert second.call(sign_request(blob, userauth_data(session, blob, host.blob))) == bytes([k.FAILURE])
    first.close()
    second.close()


def test_data_that_is_no_login_is_refused_and_not_passed_on():
    agent, host, blob, recorder, upstream = make()
    client = Client(agent)
    bind = host.bind()[1]
    client.call(bind)
    assert client.call(sign_request(blob, b"any data an attacker likes")) == bytes([k.FAILURE])
    assert "not a public-key login" in recorder.events[-1]["reason"] and upstream.sent == [bind]
    client.close()


def test_when_ssh_agent_refuses_the_signature_the_filter_answers_failure_and_logs_the_refusal_with_the_host_key():
    agent, host, blob, recorder, upstream = make(upstream=FakeUpstream(OTHER, sign_ok=False))
    client = Client(agent)
    session, bind = host.bind()
    client.call(bind)
    assert client.call(sign_request(blob, userauth_data(session, blob, host.blob))) == bytes([k.FAILURE])
    (result,) = recorder.results
    assert result["ok"] is False and result["hostkey"] == k.fingerprint(host.blob)
    assert "destination constraint" in result["reason"]
    client.close()


@pytest.mark.parametrize("kind,name", [(17, "add"), (18, "remove"), (19, "remove-all"), (22, "lock"), (23, "unlock"),
                                       (25, "add-constrained"), (20, "add-smartcard"), (21, "remove-smartcard"),
                                       (26, "add-smartcard-constrained")])
def test_changes_are_refused_by_the_filter_and_never_reach_ssh_agent(kind, name):
    agent, host, blob, recorder, upstream = make()
    client = Client(agent)
    assert client.call(bytes([kind]) + k.pack_string(b"whatever")) == bytes([k.FAILURE])
    assert recorder.events[-1]["category"] == "ssh-refused" and name in recorder.events[-1]["reason"]
    assert upstream.sent == []
    client.close()


def test_the_extension_query_is_answered_here_and_other_extensions_never_reach_ssh_agent():
    agent, host, blob, recorder, upstream = make()
    client = Client(agent)
    reply = client.call(bytes([k.EXTENSION]) + k.pack_string("query"))
    reader = k.Reader(reply[1:])
    assert reply[0] == k.SUCCESS and reader.string() == b"query" and reader.string() == b"session-bind@openssh.com"
    assert client.call(bytes([k.EXTENSION]) + k.pack_string("restrict-destination-v00@openssh.com")) \
        == bytes([k.FAILURE])
    assert client.call(bytes([99])) == bytes([k.FAILURE])
    assert upstream.sent == []
    client.close()


def test_malformed_requests_are_refused_not_fatal():
    agent, host, blob, recorder, upstream = make()
    client = Client(agent)
    assert client.call(bytes([k.SIGN_REQUEST, 0, 0])) == bytes([k.FAILURE])
    assert client.call(bytes([k.EXTENSION]) + k.pack_string(k.SESSION_BIND) + b"\x00\x00") == bytes([k.FAILURE])
    assert client.call(bytes([k.REQUEST_IDENTITIES]))[0] == k.IDENTITIES_ANSWER
    client.close()


def test_a_message_over_the_limit_ends_the_connection():
    agent, *_ = make()
    client = Client(agent)
    client.client.sendall(k.pack_u32(k.MESSAGE_LIMIT + 1))
    client.client.settimeout(5)
    assert client.client.recv(10) == b""
    client.thread.join(5)
    assert not client.thread.is_alive()


def test_the_human_saying_no_or_an_unreachable_host_means_nothing_is_passed_on():
    agent, host, blob, recorder, upstream = make(recorder=Recorder(False, "the human refused"))
    client = Client(agent)
    session, bind = host.bind()
    client.call(bind)
    assert client.call(sign_request(blob, userauth_data(session, blob, host.blob))) == bytes([k.FAILURE])
    assert recorder.events[-1]["reason"] == "the human refused" and recorder.events[-1]["category"] == "ssh-refused"
    assert upstream.sent == [bind]
    client.close()

    def broken(record):
        raise OSError("closed")
    agent, host, blob, recorder, upstream = make()
    agent.authorize = broken
    client = Client(agent)
    session, bind = host.bind()
    client.call(bind)
    assert client.call(sign_request(blob, userauth_data(session, blob, host.blob))) == bytes([k.FAILURE])
    assert "could not be asked" in recorder.events[-1]["reason"] and upstream.sent == [bind]
    client.close()


def test_signatures_are_limited_per_minute():
    now = [1000.0]
    agent, host, blob, recorder, upstream = make(sign_limit=2, clock=lambda: now[0])
    client = Client(agent)
    session, bind = host.bind()
    client.call(bind)
    request = sign_request(blob, userauth_data(session, blob, host.blob))
    assert client.call(request)[0] == k.SIGN_RESPONSE
    assert client.call(request)[0] == k.SIGN_RESPONSE
    assert client.call(request) == bytes([k.FAILURE])
    assert "within a minute" in recorder.events[-1]["reason"]
    now[0] += 61
    assert client.call(request)[0] == k.SIGN_RESPONSE
    client.close()


def test_sixteen_binds_are_the_most_of_a_connection():
    agent, host, blob, recorder, upstream = make()
    client = Client(agent)
    for _ in range(k.BIND_LIMIT):
        assert client.call(host.bind()[1]) == bytes([k.SUCCESS])
    assert client.call(host.bind()[1]) == bytes([k.FAILURE])
    client.close()


def test_an_ssh_agent_that_does_not_answer_means_refused():
    agent, host, blob, recorder, upstream = make(upstream=FakeUpstream(OTHER, down=True))
    client = Client(agent)
    assert client.call(bytes([k.REQUEST_IDENTITIES])) == bytes([k.FAILURE])
    assert client.call(host.bind()[1]) == bytes([k.FAILURE])
    assert all(e["category"] == "ssh-refused" for e in recorder.events) and len(recorder.events) == 2
    client.close()


def test_the_filter_holds_no_cryptography():
    """The signatures and the check of the host's bind are ssh-agent's: nothing here signs, verifies or does big-number
    arithmetic (a pure Python Ed25519, ECDSA or RSA in a key-holding component was refused in review)."""
    source = (ROOT / "sandbox" / "ssh_key_agent.py").read_text()
    for word in ("ed25519_sign", "ed25519_verify", "ecdsa_sign", "ecdsa_verify", "rsa_sign", "rsa_verify", "pow(",
                 "secrets.randbelow", "verify_signature", "hmac", "hashlib.sha512", "CURVES", "import secrets"):
        assert word not in source, word
    assert "hashlib.sha256" in source  # (the fingerprint: a hash for the log, nothing signed)


# -- the key file, the pins -------------------------------------------------------------------------------------------

def test_the_key_file_is_looked_at_for_its_type_and_passphrase_not_read():
    text, public = fake_private_key()
    found = k.inspect_private_key(text)
    assert found["type"] == "ssh-ed25519" and found["blob"] == public
    for bad in ("", "hello", k.PEM_BEGIN + "\n!!!!\n" + k.PEM_END):
        with pytest.raises(ValueError):
            k.inspect_private_key(bad)
    with pytest.raises(ValueError, match="not supported"):
        k.inspect_private_key(fake_private_key("sk-ssh-ed25519@openssh.com")[0])


@pytest.mark.skipif(not have("ssh-keygen"), reason="ssh-keygen is absent")
@pytest.mark.parametrize("kind,bits", [("ed25519", None), ("ecdsa", 256), ("ecdsa", 384), ("ecdsa", 521), ("rsa", 2048)])
def test_the_public_key_of_a_key_of_ssh_keygen_is_found(kind, bits):
    text, line = keygen(kind, bits)
    assert k.inspect_private_key(text)["blob"] == blob_of(line)


@pytest.mark.skipif(not have("ssh-keygen"), reason="ssh-keygen is absent")
def test_a_key_with_a_passphrase_is_refused_with_the_way_out():
    text, _ = keygen("ed25519", passphrase="secret")
    with pytest.raises(ValueError, match="passphrase"):
        k.inspect_private_key(text)


def test_known_host_lines_are_checked_and_written_for_ssh_add_by_plain_names():
    host = Host()
    entry = k.parse_known_host(host.line("a.example.org,[192.0.2.7]:2222"))
    assert entry["hosts"] == ["a.example.org", "[192.0.2.7]:2222"] and entry["blob"] == host.blob
    lines = k.known_hosts_text([entry]).splitlines()
    assert [line.split()[0] for line in lines] == ["a.example.org", "192.0.2.7"]
    for bad in ("", "host", "|1|abc|def ssh-ed25519 AAAA", "host ssh-rsa " + base64.b64encode(host.blob).decode(),
                "host ssh-ed25519 not-base64!!"):
        with pytest.raises(ValueError):
            k.parse_known_host(bad)


# -- with the real ssh-agent and ssh-add -------------------------------------------------------------------------------

class Stack:
    """The container's main loop (serve) with the real ssh-agent and ssh-add, the host's side a recorder."""

    def __init__(self, hosts, confirm=None):
        self.directory = short_dir()
        self.text, self.line = keygen("ed25519")
        self.blob = blob_of(self.line)
        self.recorder = confirm or Recorder()
        self.stop = threading.Event()
        self.config = {"socket": os.path.join(self.directory, "filter.sock"), "key_dir": self.directory,
                       "name": "deploy", "known_hosts": [h.line() for h in hosts], "destinations": ["host.example.org"]}
        link = type("Link", (), {"event": self.recorder.event, "authorize": self.recorder.authorize,
                                 "result": self.recorder.result, "close": lambda self: None})()
        self.error = []

        def run():
            try:
                k.serve(self.config, self.text, link=link, stop=self.stop)
            except Exception as exc:  # noqa: BLE001
                self.error.append(exc)
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        deadline = time.time() + 30
        while not os.path.exists(self.config["socket"]) and time.time() < deadline and not self.error:
            time.sleep(0.05)
        assert not self.error, self.error
        self.real = os.path.join(self.directory, "agent.sock")  # (serve's: KEY_DIR/agent.sock, ssh-agent's own socket)

    def close(self):
        self.stop.set()
        self.thread.join(15)
        shutil.rmtree(self.directory, ignore_errors=True)


@real_openssh
def test_ssh_add_lists_the_one_key_and_cannot_remove_lock_or_add():
    pinned = RealHost()
    # (serve's filter listens on config["socket"], the real agent on KEY_DIR/agent.sock: a name of its own here)
    stack = Stack([pinned])
    try:
        env = {**os.environ, "SSH_AUTH_SOCK": stack.config["socket"]}
        done = subprocess.run(["ssh-add", "-L"], env=env, capture_output=True, text=True, timeout=30)
        assert done.returncode == 0 and base64.b64encode(stack.blob).decode() in done.stdout
        assert subprocess.run(["ssh-add", "-D"], env=env, capture_output=True, text=True, timeout=30).returncode != 0
        assert subprocess.run(["ssh-add", "-x"], input="pw\npw\n", env=env, capture_output=True, text=True,
                              timeout=30).returncode != 0
        other, _ = keygen("ed25519")
        keyfile = Path(stack.directory) / "other"
        keyfile.write_text(other)
        keyfile.chmod(0o600)
        assert subprocess.run(["ssh-add", str(keyfile)], env=env, capture_output=True, text=True,
                              timeout=30).returncode != 0
        assert subprocess.run(["ssh-add", "-L"], env=env, capture_output=True, text=True,
                              timeout=30).stdout.count("ssh-ed25519") == 1
        pub = Path(stack.directory) / "id.pub"
        pub.write_text(stack.line + "\n")
        data = Path(stack.directory) / "data"
        data.write_text("x")
        signed = subprocess.run(["ssh-keygen", "-Y", "sign", "-f", str(pub), "-n", "file", str(data)], env=env,
                                capture_output=True, text=True, timeout=30)
        assert signed.returncode != 0 and not (Path(stack.directory) / "data.sig").exists()
        assert not os.path.exists(os.path.join(stack.directory, "id"))  # (the key file is gone: ssh-agent holds it)
        assert not os.path.exists(os.path.join(stack.directory, "known_hosts"))
    finally:
        stack.close()
        pinned.close()


@real_openssh
def test_the_real_agent_signs_only_for_a_bound_pinned_host_and_logs_it():
    pinned, other = RealHost(), RealHost()
    stack = Stack([pinned])
    try:
        upstream = k.UpstreamSocket(stack.config["socket"])
        session, bind = pinned.bind()
        assert upstream.call(bind) == bytes([k.SUCCESS])
        reply = upstream.call(sign_request(stack.blob, userauth_data(session, stack.blob, pinned.blob)))
        assert reply[0] == k.SIGN_RESPONSE and k.Reader(reply[1:]).string()  # (a signature ssh-agent made)
        (result,) = stack.recorder.results
        assert result["ok"] and result["hostkey"] == k.fingerprint(pinned.blob)
        # an unpinned host's bind is refused by the filter; a bind with a bad signature by ssh-agent
        session2, bind2 = other.bind()
        assert upstream.call(bind2) == bytes([k.FAILURE])
        assert "not one this key is pinned to" in stack.recorder.events[-1]["reason"]
        _, forged = pinned.bind(signature=k.pack_string("ssh-ed25519") + k.pack_string(os.urandom(64)))
        assert upstream.call(forged) == bytes([k.FAILURE])
        assert "ssh-agent refused the session bind" in stack.recorder.events[-1]["reason"]
        upstream.close()
    finally:
        stack.close()
        pinned.close()
        other.close()


@real_openssh
def test_ssh_agent_itself_holds_the_key_to_its_destination_even_without_the_filter():
    """The enforcement is OpenSSH's: asked on its own socket (the filter bypassed), the agent refuses a signature
    without a bind and after the bind of a host that is not the key's destination."""
    pinned, other = RealHost(), RealHost()
    stack = Stack([pinned])
    try:
        upstream = k.UpstreamSocket(stack.real)
        assert upstream.call(sign_request(stack.blob, userauth_data(os.urandom(32), stack.blob))) == bytes([k.FAILURE])
        session2, bind2 = other.bind()  # (a real host, not the key's destination)
        assert upstream.call(bind2) == bytes([k.SUCCESS])  # (a bind is accepted: it says where the client is)
        assert upstream.call(sign_request(stack.blob, userauth_data(session2, stack.blob, other.blob))) \
            == bytes([k.FAILURE])
        upstream.close()
        upstream = k.UpstreamSocket(stack.real)  # (a connection takes one final bind: ssh-agent refuses more)
        session3, bind3 = pinned.bind()
        assert upstream.call(bind3) == bytes([k.SUCCESS])
        assert upstream.call(sign_request(stack.blob, userauth_data(session3, stack.blob, pinned.blob)))[0] \
            == k.SIGN_RESPONSE
        upstream.close()
    finally:
        stack.close()
        pinned.close()
        other.close()
