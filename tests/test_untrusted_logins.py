"""Logins and keys to a server whose certificate nobody verified, and the model provider behind such a certificate (user
2026-12-25, "pentest: no nanny"): explicit opt-ins beside untrusted-certs=allow, which held both back on purpose.

- `untrusted-certs=allow-logins` (or `untrusted-certs@HOST=allow-logins`): allow, and the proxy adds that host's logins and
  keys (a Git login, --api-key) as it does for a verified server - also to a host the proxy holds a key for, which was always
  checked before;
- the model provider and an --llm server: only where the decision names that very host (`untrusted-certs@HOST=allow`, or
  `allow-logins` to send its key too); the run-wide value never covers them;
- one warning line at the start and on a change during the run that names what now goes to an unverified server;
- the administrator's forbid_decide holds it back like any loosening of the kind.

Real TLS on both sides (the harness of test_upstream_certificates), fake keys only."""
import contextlib
import io
import json
import socket
import ssl
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_upstream_certificates import (  # noqa: E402,F401 - the harness: real servers, the proxy, the session CA
    Seen, get, insecure_context, make_proxy, read_answer, recording_server, rt, untrusted_server, world)

FAKE_KEY = "sk-fake-untrusted-logins-0001"
PLACEHOLDER = "sandbox-ai-api-key-placeholder-KEY"


def key_entry(port, host="example.test"):
    return {"host": host, "port": port, "name": "KEY", "key": FAKE_KEY, "placeholder": PLACEHOLDER}


def keyed_request(port, name="example.test", trust=None):
    """One HTTPS request through the proxy that carries the key's placeholder: (status line, answer)."""
    context = ssl.create_default_context(cafile=str(trust)) if trust else insecure_context()
    with socket.create_connection(("127.0.0.1", port), timeout=15) as raw, \
            context.wrap_socket(raw, server_hostname=name) as tls:
        tls.sendall(f"GET /k HTTP/1.1\r\nHost: {name}\r\nx-api-key: {PLACEHOLDER}\r\nConnection: close\r\n\r\n".encode())
        answer = b""
        while chunk := tls.recv(65536):
            answer += chunk
    return answer.split(b"\r\n", 1)[0], answer


def key_seen():
    return any(FAKE_KEY in " ".join(headers.values()) for headers in Seen.headers_seen)


# --- the value ---------------------------------------------------------------------------------------------------------

def test_the_kind_takes_allow_logins_and_it_loosens_like_allow():
    assert "allow-logins" in rt.GUARD_VALUES["untrusted-certs"] and "allow-logins" in rt.GUARD_LAX["untrusted-certs"]
    assert rt.decide_value_ok("untrusted-certs", "allow-logins")
    assert not rt.decide_value_ok("relays", "allow-logins") and not rt.decide_value_ok("untrusted-certs", "allow-login")
    assert rt.decide_lax("untrusted-certs", "allow-logins")
    assert rt.decide_forbidden(["untrusted-certs"], "untrusted-certs@lab.example.test", "allow-logins") == "untrusted-certs"


def test_the_start_takes_it_globally_and_per_host():
    from test_decide_approvals import net
    launcher = net.launcher()
    args = launcher.parse_args(["claude", "--no-config", "--decide", "untrusted-certs=allow-logins",
                                "--decide", "untrusted-certs@lab.example.test=allow-logins"])
    assert args.decide == ["untrusted-certs=allow-logins", "untrusted-certs@lab.example.test=allow-logins"]
    with pytest.raises(SystemExit):
        launcher.parse_args(["claude", "--no-config", "--decide", "untrusted-certs=allow-login"])


# --- the warning line --------------------------------------------------------------------------------------------------

def test_untrusted_warning_names_what_goes_to_an_unverified_server():
    logins = rt.untrusted_warning("untrusted-certs", "allow-logins", ["api.anthropic.com"])
    assert logins and "logins and keys" in logins and "every host" in logins and "\n" not in logins
    one = rt.untrusted_warning("untrusted-certs@lab.example.test", "allow-logins", ["api.anthropic.com"])
    assert "lab.example.test" in one and "logins and keys" in one
    provider = rt.untrusted_warning("untrusted-certs@api.anthropic.com", "allow", ["api.anthropic.com"])
    assert "model provider" in provider and "api.anthropic.com" in provider and "key" not in provider
    both = rt.untrusted_warning("untrusted-certs@api.anthropic.com", "allow-logins", ["api.anthropic.com"])
    assert "model provider" in both and "its key" in both
    # nothing to warn about: the run-wide allow (never the provider), a host that is no provider, the strict values
    assert rt.untrusted_warning("untrusted-certs", "allow", ["api.anthropic.com"]) is None
    assert rt.untrusted_warning("untrusted-certs@lab.example.test", "allow", ["api.anthropic.com"]) is None
    assert rt.untrusted_warning("untrusted-certs@api.anthropic.com", "deny", ["api.anthropic.com"]) is None
    # a decision for a domain above the provider does not name it
    assert rt.untrusted_warning("untrusted-certs@anthropic.com", "allow", ["api.anthropic.com"]) is None


def decide_start(*options):
    from test_decide_approvals import net
    s = net.launcher()
    a = s.parse_args(["claude", *options])
    a.rulesets = []
    a.decide_settings, a.decide_origins = s.decide_given(a, {})
    return s, a


def test_the_start_says_one_warning_line_for_each():
    s, a = decide_start("--decide", "untrusted-certs=allow-logins")
    warnings = [text for level, text in s.decide_notes(a) if level == "warning"]
    assert len(warnings) == 1 and "logins and keys" in warnings[0]
    s, a = decide_start("--decide", "untrusted-certs@api.anthropic.com=allow")
    warnings = [text for level, text in s.decide_notes(a) if level == "warning"]
    assert len(warnings) == 1 and "model provider api.anthropic.com" in warnings[0]
    s, a = decide_start("--decide", "untrusted-certs=allow")  # (the run-wide allow: a note, as before)
    assert not [text for level, text in s.decide_notes(a) if level == "warning"]


# --- the proxy: logins and keys ----------------------------------------------------------------------------------------

def test_allow_logins_opens_a_host_the_proxy_holds_a_key_for_and_adds_the_key(world):
    port = recording_server(world)
    for decision in ({"untrusted-certs": "allow-logins"}, {"untrusted-certs@example.test": "allow-logins"}):
        Seen.headers_seen = []
        proxy = make_proxy(world, port, {"api_keys": [key_entry(port)], "decide": decision})
        try:
            status, _ = keyed_request(proxy.port, trust=world["ca"])  # (no -k: a certificate of the session CA)
            assert status.startswith(b"HTTP/1.1 200"), status
            assert key_seen(), "the key went to the server"
            record = next(r for r in proxy.records(until=lambda r: r.get("event") == "http") if r.get("event") == "http")
            assert record["upstream_certificate"]["allowed"] is True and record.get("api_keys") == ["KEY"]
        finally:
            proxy.close()


def test_plain_allow_still_holds_a_keyed_host_back(world):
    port = recording_server(world)
    Seen.headers_seen = []
    proxy = make_proxy(world, port, {"api_keys": [key_entry(port)], "decide": {"untrusted-certs": "allow"}})
    try:
        with pytest.raises((ssl.SSLError, ConnectionError, OSError)):
            keyed_request(proxy.port)
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "tls-upstream-failed")
                      if r.get("event") == "tls-upstream-failed")
        assert "untrusted-certs@example.test=allow-logins" in record["hint"]
        assert not key_seen()
    finally:
        proxy.close()


def test_a_key_given_during_the_run_reaches_a_connection_allowed_with_logins(world, monkeypatch, tmp_path):
    folder = tmp_path / "proxy-run"
    folder.mkdir()
    monkeypatch.setattr(rt, "PROXY_RUN", folder)
    monkeypatch.setattr(rt, "_added_api_keys", {"stamp": None, "entries": []})
    port = recording_server(world)
    proxy = make_proxy(world, port, {"decide": {"untrusted-certs@example.test": "allow-logins"}})
    try:
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=15) as raw, \
                insecure_context().wrap_socket(raw, server_hostname="example.test") as tls:
            tls.sendall(b"GET /one HTTP/1.1\r\nHost: example.test\r\n\r\n")
            assert read_answer(tls).startswith(b"HTTP/1.1 200")
            rt.give_api_keys([key_entry(port)], path=folder / rt.ADDED_API_KEYS)
            tls.sendall(f"GET /two HTTP/1.1\r\nHost: example.test\r\nx-api-key: {PLACEHOLDER}\r\n"
                        "Connection: close\r\n\r\n".encode())
            answer = b""
            while chunk := tls.recv(65536):
                answer += chunk
        assert answer.startswith(b"HTTP/1.1 200"), answer
        assert key_seen()
    finally:
        proxy.close()


def test_taking_allow_logins_back_during_the_run_holds_the_key_back_again(world):
    port = recording_server(world)
    Seen.headers_seen = []
    proxy = make_proxy(world, port, {"api_keys": [key_entry(port)], "decide": {"untrusted-certs": "allow-logins"}})
    try:
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=15) as raw, \
                insecure_context().wrap_socket(raw, server_hostname="example.test") as tls:
            tls.sendall(f"GET /one HTTP/1.1\r\nHost: example.test\r\nx-api-key: {PLACEHOLDER}\r\n\r\n".encode())
            assert read_answer(tls).startswith(b"HTTP/1.1 200")
            rt.write_decisions(world["run"], {"untrusted-certs": "allow"})  # (logins taken back, the connection open)
            tls.sendall(f"GET /two HTTP/1.1\r\nHost: example.test\r\nx-api-key: {PLACEHOLDER}\r\n"
                        "Connection: close\r\n\r\n".encode())
            answer = b""
            while chunk := tls.recv(65536):
                answer += chunk
        assert answer.startswith(b"HTTP/1.1 403"), answer
        assert len(Seen.headers_seen) == 1
    finally:
        proxy.close()


# --- the proxy: the model provider and an --llm server ------------------------------------------------------------------

def provider_server(world):
    """A recording server with a self-signed certificate for api.example.test."""
    return recording_server(world, names=("api.example.test",))


def test_the_model_provider_only_where_the_decision_names_it(world):
    port = provider_server(world)
    for decision in ({"untrusted-certs": "allow"}, {"untrusted-certs": "allow-logins"},
                     {"untrusted-certs@example.test": "allow"}):  # (the run's, a domain above it: never the provider)
        proxy = make_proxy(world, port, {"providers": ["api.example.test"], "decide": decision})
        try:
            with pytest.raises((ssl.SSLError, ConnectionError, OSError)):
                get(proxy.port, None, name="api.example.test", verify=False)
        finally:
            proxy.close()
    proxy = make_proxy(world, port, {"providers": ["api.example.test"],
                                     "decide": {"untrusted-certs@api.example.test": "allow"}})
    try:
        answer, _ = get(proxy.port, world["ca"], name="api.example.test")
        assert answer.startswith(b"HTTP/1.1 200")
    finally:
        proxy.close()


def test_the_provider_s_key_only_with_allow_logins_named(world):
    port = provider_server(world)
    config = {"providers": ["api.example.test"], "api_keys": [key_entry(port, "api.example.test")]}
    Seen.headers_seen = []
    proxy = make_proxy(world, port, {**config, "decide": {"untrusted-certs@api.example.test": "allow"}})
    try:
        status, answer = keyed_request(proxy.port, name="api.example.test")
        assert status.startswith(b"HTTP/1.1 403") and b"allow-logins" in answer, answer
        assert not key_seen()
    finally:
        proxy.close()
    proxy = make_proxy(world, port, {**config, "decide": {"untrusted-certs@api.example.test": "allow-logins"}})
    try:
        status, _ = keyed_request(proxy.port, name="api.example.test")
        assert status.startswith(b"HTTP/1.1 200") and key_seen()
    finally:
        proxy.close()


LLM_KEY = "llm-fake-untrusted-logins-0002"


def llm_request(port, trust):
    """A request to the --llm server that carries its key's placeholder: the status line."""
    context = ssl.create_default_context(cafile=str(trust))
    with socket.create_connection(("127.0.0.1", port), timeout=15) as raw, \
            context.wrap_socket(raw, server_hostname="api.example.test") as tls:
        tls.sendall(b"GET /v1/models HTTP/1.1\r\nHost: api.example.test\r\n"
                    b"Authorization: Bearer sandbox-ai-llm-key-placeholder\r\nConnection: close\r\n\r\n")
        answer = b""
        while chunk := tls.recv(65536):
            answer += chunk
    return answer.split(b"\r\n", 1)[0]


def test_an_llm_server_is_the_provider_s_case(world):
    port = provider_server(world)
    llm = [{"name": "x", "host": "api.example.test", "scheme": "https", "port": port, "prefix": "",
            "placeholder": "sandbox-ai-llm-key-placeholder", "key": LLM_KEY, "headers": [], "addresses": []}]
    proxy = make_proxy(world, port, {"llm": llm, "decide": {"untrusted-certs": "allow-logins"}})
    try:
        with pytest.raises((ssl.SSLError, ConnectionError, OSError)):
            get(proxy.port, None, name="api.example.test", verify=False)
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "tls-upstream-failed")
                      if r.get("event") == "tls-upstream-failed")
        assert "untrusted-certs@api.example.test=allow" in record["hint"]
    finally:
        proxy.close()
    for value, status, sent in (("allow", b"HTTP/1.1 403", False), ("allow-logins", b"HTTP/1.1 200", True)):
        Seen.headers_seen = []
        proxy = make_proxy(world, port, {"llm": llm, "decide": {"untrusted-certs@api.example.test": value}})
        try:
            assert llm_request(proxy.port, world["ca"]).startswith(status), value
            assert any(LLM_KEY in " ".join(h.values()) for h in Seen.headers_seen) is sent
        finally:
            proxy.close()


# --- during the run: approvals kinds -------------------------------------------------------------------------------------

def test_a_change_during_the_run_says_the_warning(tmp_path):
    decisions = rt.RunDecisions({}, tmp_path, None, models=["api.example.test"])
    answer = decisions.control({"action": "set", "category": "untrusted-certs", "value": "allow-logins"})
    assert answer["decide"] == {"untrusted-certs": "allow-logins"} and "logins and keys" in answer["warning"]
    assert rt.read_decisions(tmp_path) == {"untrusted-certs": "allow-logins"}
    answer = decisions.control({"action": "set", "category": "untrusted-certs@api.example.test", "value": "allow"})
    assert "model provider api.example.test" in answer["warning"]
    answer = decisions.control({"action": "set", "category": "untrusted-certs@lab.example.test", "value": "allow"})
    assert "warning" not in answer
    held = rt.RunDecisions({}, tmp_path, None, forbid=["untrusted-certs"])
    with pytest.raises(ValueError, match="forbid_decide"):
        held.control({"action": "set", "category": "untrusted-certs", "value": "allow-logins"})


def test_approvals_kinds_prints_the_warning_line(monkeypatch):
    import test_decide_approvals as base
    ap = base.ap
    monkeypatch.setattr(ap, "decide_kind", lambda record, request: {
        "decide": {"untrusted-certs": "allow-logins"}, "answered": 0,
        "warning": "untrusted-certs=allow-logins: logins and keys go to unverified servers"})
    monkeypatch.setattr(ap, "policy_forbid_decide_safe", lambda: ([], None))
    said, err = [], io.StringIO()
    with contextlib.redirect_stderr(err):
        ap.kinds({"run": "codex-1", "directory": "/nonexistent"}, ["untrusted-certs=allow-logins"], out=said.append)
    assert "sandbox-ai approvals: warning: untrusted-certs=allow-logins: logins and keys" in err.getvalue()
    said = []
    with contextlib.redirect_stderr(io.StringIO()):
        ap.kinds({"run": "codex-1", "directory": "/nonexistent"}, ["untrusted-certs=allow-logins"], out=said.append,
                 as_json=True)
    assert json.loads("\n".join(said))["warnings"] == ["untrusted-certs=allow-logins: logins and keys go to unverified "
                                                       "servers"]


def test_completion_offers_it_in_a_start_and_in_approvals_kinds():
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandbox_completion_ulogins", Path(__file__).resolve().parents[1]
                                                  / "sandbox" / "completion.py")
    completion = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(completion)
    assert "untrusted-certs=allow-logins" in completion.decide_pairs()
    assert "untrusted-certs=allow-logins" in completion.complete(["claude", "--decide", "untrusted-certs=allow-l"])


def test_the_web_interface_tells_an_older_host_it_needs_a_newer_sandbox_ai():
    import test_web as tw
    w = tw.w
    needed = [entry for entry in w.NEWER if entry[0] == w.UNTRUSTED_LOGINS_SINCE]
    assert w.UNTRUSTED_LOGINS_SINCE == (0, 2, 89) and needed  # (v0.2.87 and v0.2.88 have no allow-logins: 4f940cf29)
    # (before 0.2.78's untrusted-certs: the newer release is said; newer gates - 0.2.90's - may come first)
    since = [entry[0] for entry in w.NEWER]
    assert since.index(w.UNTRUSTED_LOGINS_SINCE) < min(i for i, s in enumerate(since) if s < w.UNTRUSTED_LOGINS_SINCE)
    assert needed[0][2](["approvals", "kinds", "web-1", "untrusted-certs@lab.example.test=allow-logins"])
    assert needed[0][2](["defaults", "set", "decide", '{"untrusted-certs": "allow-logins"}'])
    assert not needed[0][2](["approvals", "kinds", "web-1", "untrusted-certs@lab.example.test=allow"])
