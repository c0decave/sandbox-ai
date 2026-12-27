"""A start must not die of one name that does not resolve, and must say which (user report 2026-11-27: a kept session
resumed with a restart waited 46 s, then printed a Python traceback of the lookup container cut in pieces and mixed
with other lines - "socket.gaierror: [Errno -3] Temporary failure in name resolution" - without the name, and the
session that had run did not come back).

name_lookup.py answers per name; resolve_pod_hosts and resolve_hosts (Bubblewrap) raise Unresolved with the answer;
the start decides by the kind of name (required: refused with one block; any other: released, looked up when the
agent asks); "no DNS in Podman's network" is one message; a restart checks the required names before it stops."""
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import threading
import time
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


NL = load("sandbox_ai_name_lookup_test", "name_lookup.py")


def rows(*addresses):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443)) for address in addresses]


class StubResolver:
    """getaddrinfo of a made-up network: NAME -> a list of answers, one per try (an exception or addresses); the
    last one repeats. SLOW: names that take that many seconds (a real sleep: the lookup runs threads)."""

    def __init__(self, answers, slow=None):
        self.answers, self.slow, self.asked, self.lock = answers, slow or {}, [], threading.Lock()

    def __call__(self, name, port, type=None):
        with self.lock:
            self.asked.append(name)
            tries = self.answers.get(name, [socket.gaierror(socket.EAI_NONAME, "Name or service not known")])
            answer = tries.pop(0) if len(tries) > 1 else tries[0]
        if name in self.slow:
            time.sleep(self.slow[name])
        if isinstance(answer, BaseException):
            raise answer
        return rows(*answer)


AGAIN = socket.gaierror(socket.EAI_AGAIN, "Temporary failure in name resolution")


def test_each_name_answered_by_itself():
    stub = StubResolver({"api.anthropic.com": [["160.79.104.10"]],
                         "flaky.example.org": [AGAIN, ["203.0.113.7", "203.0.113.7"]],
                         "dead.example.org": [AGAIN],
                         "typo.example.org": [socket.gaierror(socket.EAI_NONAME, "Name or service not known")],
                         "empty.example.org": [socket.gaierror(getattr(socket, "EAI_NODATA", -5), "No address")]})
    answer = NL.look_up(["api.anthropic.com", "flaky.example.org", "dead.example.org", "typo.example.org",
                         "empty.example.org"], getaddrinfo=stub, sleep=lambda s: None, pause=0)
    assert answer["api.anthropic.com"] == ["160.79.104.10"]
    assert answer["flaky.example.org"] == ["203.0.113.7"]  # failed once, then answered: asked again
    assert answer["dead.example.org"] == {"error": "no_answer", "text": "no answer from the resolver"}
    assert stub.asked.count("dead.example.org") == NL.TRIES  # a temporary failure: a few tries, no more
    assert answer["typo.example.org"] == {"error": "no_name", "text": "the name does not exist"}
    assert stub.asked.count("typo.example.org") == 1  # NXDOMAIN is definite: never asked again
    assert answer["empty.example.org"]["error"] == "no_address"
    assert set(NL.unresolved(answer)) == {"dead.example.org", "typo.example.org", "empty.example.org"}
    assert not NL.no_dns(NL.unresolved(answer), 5)


def test_all_failing_is_no_dns():
    stub = StubResolver({"a.example.org": [AGAIN], "b.example.org": [AGAIN]})
    answer = NL.look_up(["a.example.org", "b.example.org"], getaddrinfo=stub, sleep=lambda s: None, pause=0)
    assert NL.no_dns(NL.unresolved(answer), 2)
    # one NXDOMAIN among them: the resolver answered - not "no DNS"
    stub = StubResolver({"a.example.org": [AGAIN]})
    answer = NL.look_up(["a.example.org", "b.example.org"], getaddrinfo=stub, sleep=lambda s: None, pause=0)
    assert not NL.no_dns(NL.unresolved(answer), 2)


def test_a_slow_name_beside_fast_ones_takes_only_its_own_time():
    stub = StubResolver({"slow.example.org": [["203.0.113.1"]], "fast.example.org": [["203.0.113.2"]],
                         "fast2.example.org": [["203.0.113.3"]]}, slow={"slow.example.org": 3})
    begun = time.monotonic()
    answer = NL.look_up(["slow.example.org", "fast.example.org", "fast2.example.org"], getaddrinfo=stub,
                        name_time=0.3, budget=1.0, tries=2, pause=0)
    took = time.monotonic() - begun
    assert answer["fast.example.org"] == ["203.0.113.2"] and answer["fast2.example.org"] == ["203.0.113.3"]
    assert answer["slow.example.org"]["error"] == "no_answer"  # past its time: not answered
    assert took < 2.5, took  # the budget holds; the slow name did not hold the others


def test_never_a_traceback_and_a_bad_name_is_its_own():
    def broken(name, port, type=None):
        if name == "bad":
            raise UnicodeError("label empty or too long")
        return rows("203.0.113.9")
    answer = NL.look_up(["bad", "good.example.org"], getaddrinfo=broken, sleep=lambda s: None)
    assert answer["good.example.org"] == ["203.0.113.9"]
    assert answer["bad"]["error"] == "failed" and "label empty" in answer["bad"]["text"]


def test_script_as_the_container_runs_it():
    """The text of name_lookup.py run with python3 -I -S -c as the lookup container does: a JSON object per name,
    exit status 0, nothing on standard error (localhost resolves everywhere; a .invalid name never does)."""
    import sys
    script = (ROOT / "sandbox" / "name_lookup.py").read_text()
    done = subprocess.run([sys.executable, "-I", "-S", "-c", script, json.dumps(["localhost", "x.invalid"])],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert "Traceback" not in done.stderr
    answer = json.loads(done.stdout)
    assert isinstance(answer["localhost"], list) and answer["localhost"]
    assert isinstance(answer["x.invalid"], dict) and answer["x.invalid"]["error"] in ("no_name", "no_answer",
                                                                                     "no_address", "failed")


@pytest.mark.parametrize("argument", ["[" * 5000 + "]" * 5000, "{not json", '"a name"', '[1, "b"]'],
                         ids=["nested-too-deep", "not-json", "not-a-list", "not-names"])
def test_script_refuses_an_argument_that_is_no_list_of_names_in_a_line(argument):
    """Regression (5ed332a4a, stability round 3): an argument nested deeper than Python reads (RecursionError, no
    ValueError) ended the lookup container's script in a traceback; as any bad argument it is refused in one JSON line,
    status 2."""
    import sys
    script = (ROOT / "sandbox" / "name_lookup.py").read_text()
    done = subprocess.run([sys.executable, "-I", "-S", "-c", script, argument], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 2 and "Traceback" not in done.stderr, done.stderr
    assert "name_lookup:" in json.loads(done.stdout)["error"]


# --- the launcher: resolve_pod_hosts, resolve_hosts, looked_up_together, the decision per kind of name ---------------

s = load("agent_sandbox", "agent_sandbox.py")


def test_pod_lookup_runs_the_script_and_answers_per_name(monkeypatch):
    seen = {}

    def run(cmd, **kwargs):
        seen["cmd"], seen["timeout"] = cmd, kwargs.get("timeout")
        return Mock(stdout=json.dumps({"api.anthropic.com": ["160.79.104.10"],
                                       "pypi.org": {"error": "no_answer", "text": "no answer from the resolver"}}))
    monkeypatch.setattr(s.subprocess, "run", run)
    a = s.parse_args(["claude"])
    with pytest.raises(s.Unresolved) as failed:
        s.resolve_pod_hosts(a, ["api.anthropic.com", "pypi.org"])
    assert failed.value.found == {"api.anthropic.com": ["160.79.104.10"]}
    assert failed.value.failed == {"pypi.org": {"error": "no_answer", "text": "no answer from the resolver"}}
    assert str(failed.value) == "Cannot resolve allowed host pypi.org in Podman's network: no answer from the resolver"
    command = seen["cmd"]
    assert command[command.index("-c") + 1] == (ROOT / "sandbox/name_lookup.py").read_text()  # the module itself
    assert f"--env=RES_OPTIONS={NL.RES_OPTIONS}" in command
    assert seen["timeout"] == 45 and NL.BUDGET < 20  # the script's own budget well below the container's


def test_bwrap_lookup_answers_per_name(monkeypatch):
    def getaddrinfo(name, port, type=None, **kw):
        if name == "gone.example.org":
            raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")
        return rows("203.0.113.4")
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    with pytest.raises(s.Unresolved) as failed:
        s.resolve_hosts(["api.openai.com", "gone.example.org"])
    assert failed.value.where == "on this host" and failed.value.found == {"api.openai.com": ["203.0.113.4"]}
    assert failed.value.failed["gone.example.org"]["error"] == "no_name"


def test_looked_up_together_keeps_what_resolved():
    asked = []

    def resolve(names):
        asked.append(list(names))
        raise s.Unresolved({n: ["203.0.113.9"] for n in names if n != "pypi.org"},
                           {"pypi.org": NL.failure("no_answer")}, "in Podman's network")
    lookup = s.looked_up_together(resolve, ["api.anthropic.com", "pypi.org"], ["remembered.example.org"])
    assert lookup(["remembered.example.org"]) == {"remembered.example.org": ["203.0.113.9"]}
    with pytest.raises(s.Unresolved) as failed:
        lookup(["api.anthropic.com", "pypi.org"])
    assert failed.value.found == {"api.anthropic.com": ["203.0.113.9"]} and set(failed.value.failed) == {"pypi.org"}
    assert len(asked) == 1  # no second container for the groups


def lines():
    said = []
    return said, said.append


def test_a_name_the_start_cannot_work_without_refuses_it_in_one_block():
    a = s.parse_args(["claude", "--allow-host", "pypi.org"])
    exc = s.Unresolved({"pypi.org": ["151.101.0.223"], "claude.ai": ["160.79.104.10"]},
                       {"api.anthropic.com": NL.failure("no_answer")}, "in Podman's network")
    said, say = lines()
    with pytest.raises(ValueError) as refused:
        s.unresolved_names(a, exc, say=say)
    text = str(refused.value)
    assert text.splitlines()[0] == ("The start is refused: 1 name it cannot work without does not resolve in "
                                    "Podman's network:")
    assert "  api.anthropic.com: no answer from the resolver" in text
    assert "2 other allowed names of 3 resolved there: DNS works" in text
    assert "-> a resolver that did not answer" in text and "sandbox-ai doctor" in text
    assert "Traceback" not in text and 'File "<string>"' not in text
    assert said == []


def test_any_other_name_resolves_later_and_is_said_once():
    a = s.parse_args(["claude", "--allow-host", "pypi.org", "--allow-host", "files.pythonhosted.org",
                      "--allow-host", "gone.example.org"])
    exc = s.Unresolved({h: ["160.79.104.10"] for h in s.PROVIDERS["claude"]},
                       {"pypi.org": NL.failure("no_answer"), "files.pythonhosted.org": NL.failure("no_answer"),
                        "gone.example.org": NL.failure("no_name")}, "in Podman's network")
    said, say = lines()
    found = s.unresolved_names(a, exc, say=say)
    assert set(found) == set(s.PROVIDERS["claude"])
    assert a.pending_hosts == ["files.pythonhosted.org", "pypi.org"]  # NXDOMAIN: not looked up again
    assert set(a.unresolved_hosts) == {"pypi.org", "files.pythonhosted.org", "gone.example.org"}
    assert ("2 of 8 allowed names do not resolve now (files.pythonhosted.org, pypi.org: no answer from the "
            "resolver): they are looked up again when the agent asks for them") in said
    assert any(line.startswith("gone.example.org does not exist") and "typo" in line for line in said)
    # what the start recorded marks them (net show, the app's Allowed list)
    reach = {entry["what"]: entry for entry in s.reach(a)}
    assert reach["pypi.org"]["unresolved"] == NL.failure("no_answer")
    assert "unresolved" not in reach.get("claude", {})


def test_with_ask_off_nothing_looks_them_up_later():
    a = s.parse_args(["claude", "--ask", "off", "--allow-host", "pypi.org"])
    exc = s.Unresolved({h: ["160.79.104.10"] for h in s.PROVIDERS["claude"]}, {"pypi.org": NL.failure("no_answer")},
                       "in Podman's network")
    said, say = lines()
    s.unresolved_names(a, exc, say=say)
    assert not getattr(a, "pending_hosts", None)
    assert any("with --ask off nothing looks them up later" in line for line in said)


def test_no_dns_in_podmans_network_is_one_message():
    a = s.parse_args(["claude", "--allow-host", "pypi.org"])
    failed = {h: NL.failure("no_answer") for h in [*s.PROVIDERS["claude"], "pypi.org"]}
    exc = s.Unresolved({}, failed, "in Podman's network")
    here = lambda names, **kw: {names[0]: ["160.79.104.10"]}  # noqa: E731 - this host resolves them
    with pytest.raises(ValueError) as refused:
        s.unresolved_names(a, exc, look_up=here)
    text = str(refused.value)
    assert text.startswith("No DNS in Podman's network: not one of the 6 allowed names resolves there")
    assert "This host resolves them (api.anthropic.com: 160.79.104.10), Podman's network does not" in text
    assert "127.0.0.53" in text and "VPN" in text and "\n" not in text
    nothing = lambda names, **kw: {n: NL.failure("no_answer") for n in names}  # noqa: E731
    with pytest.raises(ValueError) as refused:
        s.unresolved_names(a, exc, look_up=nothing)
    assert "This host does not resolve them either" in str(refused.value)
    # (user report 2026-11-30: a restart refused while the host's network was out a moment) - said as the usual cause
    assert "often a short outage of the network: try again in a minute" in str(refused.value)
    a = s.parse_args(["claude", "--backend", "bwrap"])
    exc = s.Unresolved({}, {h: NL.failure("no_answer") for h in s.PROVIDERS["claude"]}, "on this host")
    with pytest.raises(ValueError) as refused:
        s.unresolved_names(a, exc)
    assert str(refused.value).startswith("No DNS on this host") and "This host has no working DNS now" in \
        str(refused.value)
    assert "often a short outage of the network: try again in a minute" in str(refused.value)


def test_llm_name_is_required():
    a = s.parse_args(["goose", "--allow-host", "pypi.org"])
    a.llm = None
    assert "pypi.org" not in s.required_hosts(a)
    assert s.required_hosts(s.parse_args(["codex"])) == s.PROVIDERS["codex"]
    assert s.required_hosts(s.parse_args(["codex", "--no-provider-defaults"])) == []


def test_without_traceback():
    text = ['Traceback (most recent call last):', '  File "<string>", line 1, in <module>',
            '  File "<string>", line 1, in <dictcomp>', '  File "/usr/lib/python3.11/socket.py", line 962, in getaddrinfo',
            '    for res in _socket.getaddrinfo(host, port, family, type, proto, flags):',
            '               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^',
            'socket.gaierror: [Errno -3] Temporary failure in name resolution']
    assert s.without_traceback(text) == ['socket.gaierror: [Errno -3] Temporary failure in name resolution']
    failed = subprocess.CalledProcessError(1, ["podman"], output="", stderr="\n".join(text))
    message = s.podman_failure(s.parse_args(["claude"]), failed)
    assert 'File "' not in message and "Traceback" not in message and "Temporary failure" in message


# --- the run: a released name that did not resolve is looked up when the agent asks for it -------------------------

rt = load("sandbox_runtime_start_lookup", "runtime.py")
ap = load("sandbox_approvals_start_lookup", "approvals.py")


def dns_query(port, host, ident=7):
    import struct
    question = b"".join(bytes([len(p)]) + p.encode() for p in host.split(".")) + b"\0\0\1\0\1"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(5)
        client.sendto(struct.pack("!HHHHHH", ident, 0x100, 1, 0, 0, 0) + question, ("127.0.0.1", port))
        return client.recv(512)


def test_the_dns_stub_holds_a_pending_name_and_asks_the_host(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    asked = []

    class Broker:
        def ask(self, kind, details, wait=True):
            asked.append((kind, dict(details), wait))
            return {"decision": "allow", "addresses": ["203.0.113.5"]}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    stop = threading.Event()
    thread = threading.Thread(target=rt.dns_logger, args=(set(), port, stop, Broker(), (), None, None, None, 53,
                                                         lambda: set(), None, lambda: {"pypi.org"}), daemon=True)
    thread.start()
    time.sleep(0.2)
    try:
        reply = dns_query(port, "pypi.org")
        assert reply[3] & 0xF == 0 and bytes([203, 0, 113, 5]) in reply  # held, answered with the host's answer
        dns_query(port, "other.example.org")
        time.sleep(0.2)
    finally:
        stop.set()
        thread.join(3)
    by_name = {details["name"]: (details, wait) for _, details, wait in asked}
    assert by_name["pypi.org"][0]["pending"] is True and by_name["pypi.org"][0]["wildcard"] == "pypi.org"
    assert by_name["pypi.org"][1] is True
    assert "pending" not in by_name["other.example.org"][0] and by_name["other.example.org"][1] is False


def pending_run(tmp_path, pending=("pypi.org",)):
    directory = tmp_path / "run"
    (directory / "approvals").mkdir(parents=True)
    record = {"run": "claude-1", "pid": 1, "workspace": str(tmp_path), "pending_hosts": list(pending),
              "allow_wildcards": []}
    (directory / "run.json").write_text(json.dumps(record))
    return {**record, "directory": str(directory)}


def test_the_host_answers_a_pending_names_lookup_by_itself(tmp_path, monkeypatch):
    record = pending_run(tmp_path)
    dns = lambda name: {"kind": "dns", "name": name, "id": "1-2-3"}  # noqa: E731
    assert ap.under_wildcard(dns("pypi.org"), record) == "pypi.org"
    assert ap.under_wildcard(dns("evil.pypi.org"), record) is None  # the name, nothing below it
    assert ap.under_wildcard(dns("other.org"), record) is None
    answered = []

    def fake(ident, decision, scope, runs=None, out=None, released=None):
        answered.append((ident, decision, scope))
        if decision == "allow" and fake.fails:
            raise ValueError("pypi.org does not resolve now")
        return {"decision": decision}
    fake.fails = False
    monkeypatch.setattr(ap, "policy_allows_host", lambda name: True)
    ap.answer_wildcard(dns("pypi.org"), record, "pypi.org", fake)
    assert answered == [("1-2-3", "allow", "run")]  # pinned for the run, its addresses checked by answer()
    fake.fails = True
    ap.answer_wildcard(dns("pypi.org"), record, "pypi.org", fake)
    assert answered[-1] == ("1-2-3", "deny", "once")  # still not resolving: asked again at its next lookup
    monkeypatch.setattr(ap, "policy_allows_host", lambda name: False)
    ap.answer_wildcard(dns("pypi.org"), record, "pypi.org", fake)
    assert answered[-1] == ("1-2-3", "deny", "run")  # the policy: for the run


def test_a_pending_name_counts_as_released_and_proves_each_address():
    names = rt.NameRelease(object(), pending={"pypi.org"}, hosts_file=Path("/nonexistent/hosts"))
    assert names.released("pypi.org") == "pending"
    assert names.released("other.org") is None


def test_the_vpn_answers_per_name():
    vr = load("sandbox_vpn_runtime_start_lookup", "vpn_runtime.py")
    tunnel = {"dns": ["10.66.0.1"], "ipv4": True, "ipv6": False}

    def lookup(name, server, qtype):
        if name == "gone.example.org":
            return []
        if name == "dead.example.org":
            raise OSError("timed out")
        return ["203.0.113.8"]
    found, failed = vr.resolve_each(["api.example.org", "gone.example.org", "dead.example.org"], tunnel,
                                    lookup=lookup)
    assert found == {"api.example.org": ["203.0.113.8"]}
    assert failed["gone.example.org"]["error"] == "no_name" and failed["dead.example.org"]["error"] == "no_answer"


# --- end to end: ./sandbox-ai with the fake Podman, its lookup container answering a failure for one name ----------

@pytest.fixture
def host(tmp_path):
    from live_fakes import Host
    made = Host(tmp_path)
    made.add_image("localhost/claude-sandbox:latest")
    return made


def test_e2e_a_provider_name_that_does_not_resolve_refuses_the_start_in_one_block(host):
    result = host.run("claude", env={"FAKE_PODMAN_DNS": json.dumps({"api.anthropic.com": "AGAIN"})})
    assert result.returncode == 1
    err = result.stderr
    assert "Traceback" not in err and 'File "<string>"' not in err and "gaierror" not in err
    block = err[err.index("The start is refused"):]
    assert block.splitlines()[0].endswith("The start is refused: 1 name it cannot work without does not resolve in "
                                          "Podman's network:") or "does not resolve in Podman's network:" in block
    assert "  api.anthropic.com: no answer from the resolver" in block
    assert "4 other allowed names of 5 resolved there" in block
    assert not any(call[:2] == ["pod", "create"] for call in host.calls())  # nothing was started


def test_e2e_another_name_that_does_not_resolve_is_looked_up_later(host, tmp_path):
    kept = tmp_path / "kept"
    result = host.run("claude", "--allow-host", "pypi.org", "--allow-host", "gone.example.org",
                      env={"FAKE_PODMAN_DNS": json.dumps({"pypi.org": "AGAIN", "gone.example.org": "NONAME"}),
                           "FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_KEEP": str(kept)})
    err = result.stderr
    assert "Traceback" not in err
    assert ("1 of 7 allowed names do not resolve now (pypi.org: no answer from the resolver): they are looked up "
            "again when the agent asks for them") in err, err
    assert "gone.example.org does not exist" in err
    assert any(call[:2] == ["pod", "create"] for call in host.calls())  # the start went on
    config = json.loads((kept / "session" / "config.json").read_text())
    assert config["pending_hosts"] == ["pypi.org"]
    hosts = (kept / "session" / "hosts").read_text() if (kept / "session" / "hosts").exists() else ""
    assert "pypi.org" not in hosts  # not pinned: nothing opened for it yet


def test_e2e_no_dns_in_podmans_network(host):
    host.fake_resolver({"api.anthropic.com": ["160.79.104.10"]})  # this host's own resolver answers
    result = host.run("claude", env={"FAKE_PODMAN_DNS": json.dumps({"*": "AGAIN"})})
    assert result.returncode == 1
    assert "No DNS in Podman's network: not one of the 5 allowed names resolves there" in result.stderr
    assert "This host resolves them (api.anthropic.com: 160.79.104.10), Podman's network does not" in result.stderr
    assert "Traceback" not in result.stderr


# --- doctor: DNS as a start needs it -------------------------------------------------------------------------------

def test_doctor_checks_dns_of_this_host_and_podmans_network(monkeypatch):
    d = load("sandbox_ai_doctor_start_lookup", "doctor.py")
    monkeypatch.delenv("SANDBOX_AI_DOCTOR_NO_DNS", raising=False)
    good = lambda names: {n: ["192.0.2.1"] for n in names}  # noqa: E731
    dead = lambda names: {n: NL.failure("no_answer") for n in names}  # noqa: E731
    status, title, detail, hint = d.check_dns(backend="bwrap", look_up=dead)
    assert (status, title) == ("fail", "DNS") and "this host resolves none" in detail and "resolv.conf" in hint
    monkeypatch.setattr(d.shutil, "which", lambda name: "/usr/bin/" + name)

    def pod_dead(names):
        raise d.launcher().Unresolved({}, {n: NL.failure("no_answer") for n in names}, "in Podman's network")
    status, _, detail, hint = d.check_dns(look_up=good, pod_lookup=pod_dead)
    assert status == "fail" and "Podman's network does not" in detail and "127.0.0.53" in hint
    status, _, detail, _ = d.check_dns(look_up=good, pod_lookup=good)
    assert status == "ok" and "this host and Podman's network resolve" in detail
    monkeypatch.setenv("SANDBOX_AI_DOCTOR_NO_DNS", "1")
    assert d.check_dns(look_up=dead)[0] == "skip"


def test_net_show_marks_a_name_until_it_is_pinned():
    net = load("sandbox_ai_net_start_lookup", "net.py")
    started = [{"kind": "https", "what": "pypi.org", "source": "option", "unresolved": NL.failure("no_answer")},
               {"kind": "https", "what": "gone.example.org", "source": "option", "unresolved": NL.failure("no_name")},
               {"kind": "preset", "what": "--allow-github", "source": "option", "hosts": ["github.com", "api.github.com"],
                "unresolved": {"api.github.com": NL.failure("no_answer")}}]
    rows = net.started_rows(started)
    assert rows[0][-1] == "pypi.org (not resolved yet)" and rows[1][-1] == "gone.example.org (does not exist)"
    assert rows[2][-1] == "--allow-github: github.com, api.github.com (not resolved yet)"
    lines = []
    net.show({}, out=lines.append, as_json=True, started=started,
             names={"pypi.org": {"addresses": ["151.101.0.223"]}})
    shown = json.loads(lines[0])["started"]
    assert "unresolved" not in shown[0]  # the agent asked for it, the host pinned it: no longer marked
    assert shown[1]["unresolved"]["error"] == "no_name" and shown[2]["unresolved"]


# --- a session: its failed start as one block; a restart checks the names before it stops ---------------------------

def test_check_required_lookup_refuses_as_the_start_would():
    a = s.parse_args(["codex"])

    def resolve(names):
        raise s.Unresolved({n: ["192.0.2.1"] for n in names[1:]}, {names[0]: NL.failure("no_answer")},
                           "in Podman's network")
    with pytest.raises(ValueError, match="The start is refused: 1 name it cannot work without"):
        s.check_required_lookup(a, resolve)
    s.check_required_lookup(a, lambda names: {n: ["192.0.2.1"] for n in names})  # all there: nothing said
    s.check_required_lookup(s.parse_args(["codex", "--offline"]), resolve)  # nothing to look up
    def missing(names):
        raise FileNotFoundError("podman")
    s.check_required_lookup(a, missing)  # no podman here: left to the start itself


@pytest.fixture
def qwen(host):
    """The session q1 of qwen, running (its sandbox runs 60 s; its terminal relay is there): (host, env)."""
    from test_live_regressions import Relay, wait_for
    host.add_image("localhost/qwen-sandbox:latest")
    env = {"FAKE_PODMAN_RUN": "0:60"}
    socket_path = host.home / ".local/state/sandbox-ai/sessions/q1/tmux/relay/attach.sock"
    start = host.popen("qwen", "--session", "q1", env=env)
    wait_for(lambda: any(call[:2] == ["pod", "create"] for call in host.calls()))
    relay = Relay(socket_path)
    _, err = start.communicate(timeout=120)
    assert start.returncode == 0, err
    wait_for(lambda: "q1" in host.run("net", "list", env=env).stdout)
    yield host, env
    host.run("stop", "q1", env=env)
    relay.close()


def state_of(host, env, name):
    entries = json.loads(host.run("list", "--json", env=env).stdout)
    entries = entries if isinstance(entries, list) else entries.get("sessions") or entries.get("starts") or []
    return next((entry.get("state") for entry in entries if entry.get("name") == name), None)


def test_e2e_a_restart_whose_names_do_not_resolve_stops_nothing(qwen):
    host, env = qwen
    stops = len([c for c in host.calls() if c[:2] == ["pod", "stop"] or c[:2] == ["pod", "rm"]])
    result = host.run("resume", "q1", "--restart", env={**env, "FAKE_PODMAN_DNS": json.dumps({"chat.qwen.ai": "AGAIN"})})
    assert result.returncode == 1
    err = result.stderr
    assert "q1 was not restarted (it runs on as it was)" in err, err
    assert "The start is refused: 1 name it cannot work without does not resolve in Podman's network" in err
    assert "chat.qwen.ai: no answer from the resolver" in err
    assert "Traceback" not in err and 'File "<string>"' not in err
    assert len([c for c in host.calls() if c[:2] == ["pod", "stop"] or c[:2] == ["pod", "rm"]]) == stops
    assert state_of(host, env, "q1") == "running"


def test_e2e_a_restart_that_fails_after_the_stop_says_so_first(qwen):
    host, env = qwen
    result = host.run("resume", "q1", "--restart",
                      env={**env, "FAKE_PODMAN_POD_CREATE_FAIL": "125:Error: something broke the pod"})
    assert result.returncode == 1
    first = next(line for line in result.stderr.splitlines() if "is stopped, its HOME and conversation kept" in line)
    assert "q1 is stopped, its HOME and conversation kept: it was stopped to start it again, and that start " \
        "failed. Start it again as it was with: sandbox-ai resume q1" in first
    after = result.stderr[result.stderr.index(first):]
    assert "Why: Session failed to start: Podman did not create the pod" in after
    assert "its words below" in after and "\nPodman said:\nError: something broke the pod" in after
    assert "Traceback" not in result.stderr


def test_e2e_a_session_whose_start_fails_says_it_in_one_block_cause_first(host):
    host.add_image("localhost/qwen-sandbox:latest")
    result = host.run("qwen", "--session", "q2", env={"FAKE_PODMAN_DNS": json.dumps({"chat.qwen.ai": "AGAIN"}),
                                                       "FAKE_PODMAN_RUN": "0:60"})
    assert result.returncode != 0
    err = result.stderr
    assert "Traceback" not in err and 'File "<string>"' not in err
    head = err.index("Session failed to start: The start is refused: 1 name it cannot work without")
    block = err[head:]
    lines = block.splitlines()
    assert lines[1].strip() == "chat.qwen.ai: no answer from the resolver"  # the cause's lines follow it at once
    assert lines[3].strip().startswith("-> a resolver that did not answer")
    assert err.count("The start is refused") == 1  # said once: not also relayed in pieces while it started


def test_a_pending_names_lookup_answered_by_the_host_is_recorded_as_automatic(tmp_path, monkeypatch):
    """Review 24h (4): the host answers a pending name's lookup by itself (answer_wildcard: pinned for the run). Every
    automatic pass is to be recorded with its reason; the answer file carries no mark, so the supervisor records it
    as a human's answer ("answered") and launcher.log says "answered allow (run)" as for a click."""
    record = pending_run(tmp_path)
    session = tmp_path / "session"
    session.mkdir()
    (session / "hosts").write_text("127.0.0.1 localhost\n")
    record["session_dir"] = str(session)
    question = {"id": "1-2-3", "kind": "dns", "name": "pypi.org", "time": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                                                         time.gmtime()), "timeout": 60}
    approvals_dir = Path(record["directory"]) / "approvals"
    (approvals_dir / "1-2-3.json").write_text(json.dumps(question))
    monkeypatch.setattr(ap, "resolve", lambda name: ["151.101.0.223"])
    monkeypatch.setattr(ap, "policy_allows_host", lambda name: True)
    monkeypatch.setattr(ap.net(), "vpn_resolver", lambda record: None)
    ap.answer_wildcard(question, record, "pypi.org")
    reply = json.loads((approvals_dir / "1-2-3.answer").read_text())
    assert reply["decision"] == "allow" and reply["scope"] == "run"
    assert ap.answered_reason(reply) != "answered", "recorded as the human's answer"
    assert reply["by"] == ap.RELEASED_BY and reply["released"] == "pypi.org"
    assert ap.answered_reason(reply) == "allowed automatically (released at the start: pypi.org)"
    assert ap.runtime().answered_reason(reply) == ap.answered_reason(reply)  # the supervisor records the same words
    # ... and it is nothing the run was given: keep at the stop and resume --again do not list it as an approval.
    (approvals_dir / "1-2-3.done").write_text(json.dumps({**reply, "reason": ap.answered_reason(reply)}))
    assert ap.net().approval_scopes(record) == {}
    (approvals_dir / "1-2-3.done").write_text(json.dumps({**reply, "reason": "answered"}))
    assert ap.net().approval_scopes(record) == {("host", "pypi.org"): ("run", False)}


def test_e2e_a_restart_that_fails_says_its_reason_red_and_bold_on_a_terminal_only(qwen):
    host, env = qwen
    fail = {"FAKE_PODMAN_POD_CREATE_FAIL": "125:Error: something broke the pod"}
    result = host.run("resume", "q1", "--restart", env={**env, **fail, "FORCE_COLOR": "1"})
    assert result.returncode == 1
    assert "\033[1;31mSession failed to start: Podman did not create the pod" in result.stderr, result.stderr
    plain = host.run("resume", "q1", "--restart", env={**env, **fail})
    assert "\033" not in plain.stderr and "Session failed to start: Podman did not create the pod" in plain.stderr


def test_e2e_why_a_restart_that_failed_says_the_start_failed_with_its_cause(qwen):
    host, env = qwen
    host.run("resume", "q1", "--restart", env={**env, "FAKE_PODMAN_POD_CREATE_FAIL": "125:Error: something broke the pod"})
    one = host.run("why", "q1", env=env)
    assert one.returncode == 0, one.stderr
    first = one.stdout.splitlines()[0]
    assert "the start failed - Podman did not create the pod" in first and "the agent ended by itself" not in one.stdout
    assert "What to do: fix the cause above, then: sandbox-ai resume q1" in one.stdout
    assert "workspace exists" not in one.stdout and "privacy:" not in one.stdout
    data = json.loads(host.run("why", "q1", "--json", env=env).stdout)
    assert data["ended_by"] == "start-failed" and data["start_error"].startswith("Podman did not create the pod")


# --- `agents add S opencode --restart` (2026-12-21): the restart's check looked the names up in a container of the
# team image, which only the start itself builds: "image not known -> sandbox-ai build claude", nothing restarted ----

def exists_only(*present):
    def answer(a, image, what):
        return {"result": subprocess.CompletedProcess(["podman"], 0 if image in present else 1, "", "")}
    return answer


@pytest.mark.parametrize("agents, team_image", [(["claude", "--with", "opencode"], "localhost/team-sandbox:latest"),
                                                (["claude", "--with", "omp"], "localhost/team-omp-sandbox:latest")])
def test_a_restarts_lookup_uses_an_image_that_is_there(monkeypatch, agents, team_image):
    a = s.parse_args(agents)
    assert a.image == team_image
    used = []
    monkeypatch.setattr(s, "required_hosts", lambda a: ["api.anthropic.com"])
    monkeypatch.setattr(s, "resolve_pod_hosts", lambda a, names, image=None: used.append(image or a.image) or {
        n: ["192.0.2.1"] for n in names})
    # The team image is not built yet (the start builds it first): the lead's own image looks the names up.
    monkeypatch.setattr(s, "image_exists_run", exists_only("localhost/claude-sandbox:latest"))
    s.check_required_lookup(a)
    assert used == ["localhost/claude-sandbox:latest"]
    # The team image is there: it is the one.
    monkeypatch.setattr(s, "image_exists_run", exists_only(team_image, "localhost/claude-sandbox:latest"))
    s.check_required_lookup(a)
    assert used[-1] == team_image
    # No image of the run at all: the lookup is left to the start (which builds the image, then looks up).
    monkeypatch.setattr(s, "image_exists_run", exists_only())
    s.check_required_lookup(a)
    assert len(used) == 2


@pytest.mark.parametrize("agents, command", [(["claude", "--with", "opencode"], "sandbox-ai build team"),
                                             (["claude", "--with", "omp"], "sandbox-ai build team --with omp")])
def test_image_not_known_names_the_build_of_that_image(agents, command):
    a = s.parse_args(agents)
    text = s.podman_failure(a, subprocess.CalledProcessError(
        125, ["podman"], output="", stderr=f"Error: {a.image}: image not known\n"))
    assert text.endswith(f"-> the image is not built on this host: {command}"), text
    assert "build claude" not in text


def test_e2e_a_restart_with_another_agent_builds_its_team_image_before_the_stop(qwen):
    """The user's `agents add rosy-bear-tomato omp --restart` (2026-12-21): refused with "image not known -> sandbox-ai
    build claude" because the check looked the names up in the team image nobody had built. Now the check takes an
    image that is there, the team image is built while the session runs, then it is restarted with omp."""
    host, env = qwen
    before = len(host.calls())
    result = host.run("resume", "q1", "--restart", "--with", "omp", env=env, timeout=600)
    err = result.stderr
    assert "image not known" not in err and "sandbox-ai build qwen" not in err, err
    calls = host.calls()[before:]
    builds = [i for i, c in enumerate(calls) if "build" in c[:2]]
    stops = [i for i, c in enumerate(calls) if c[:2] in (["pod", "stop"], ["pod", "rm"])]
    assert builds, (err, calls)
    assert stops and builds[0] < stops[0], "the team image is built before the session is stopped"
    assert "runs on meanwhile" in err
    # and the new start takes the image built for it (the fake's sandbox has no terminal for a companion, so whether
    # the session then counts as ready is not this test's: tests/test_agents_live*.py)
    created = [c for c in calls if c[:2] == ["pod", "create"]]
    assert created and "localhost/team-omp-qwen-sandbox:latest" in created[-1], created
    assert len(builds) == len([c for c in calls if "build" in c[:2]]) and all(i < stops[0] for i in builds), \
        "built once, before the stop - the supervisor builds nothing again"


# --- class review R5-2: every start path's "image not known" names the build of the image the start uses ------------

@pytest.mark.parametrize("stderr", ["Error: no such image\n", "Error: image not found\n",
                                    "Error: {image}: image not known\n"])
def test_a_missing_team_image_said_any_way_names_the_team_build(stderr):
    a = s.parse_args(["claude", "--with", "opencode"])
    text = s.podman_failure(a, subprocess.CalledProcessError(125, ["podman"], output="",
                                                             stderr=stderr.format(image=a.image)))
    assert text.endswith("-> the image is not built on this host: sandbox-ai build team"), text


def test_a_missing_variant_names_the_variant_build():
    a = s.parse_args(["claude"])
    a.image_variant, a.image = "py", "localhost/claude-sandbox-py:latest"
    text = s.podman_failure(a, subprocess.CalledProcessError(125, ["podman"], output="",
                                                             stderr="Error: no such image\n"))
    assert "sandbox-ai build --variant py" in text and "build claude" not in text, text


def test_a_missing_own_image_is_not_the_agents_build():
    a = s.parse_args(["claude"])
    a.image = "registry.example.org/team/agent:1.0"
    text = s.podman_failure(a, subprocess.CalledProcessError(125, ["podman"], output="",
                                                             stderr="Error: image not found\n"))
    assert "registry.example.org/team/agent:1.0" in text and "build claude" not in text, text


def test_the_pod_create_failure_names_the_build_of_the_start_image(monkeypatch):
    """The pod's infra image is the start's image (--infra-image a.image): its "image not known" is the team's."""
    a = s.parse_args(["claude", "--with", "omp"])
    hint = s.podman_hint(a, "Error: no such image")
    assert hint == "the image is not built on this host: sandbox-ai build team --with omp", hint


def test_every_hint_reads_as_typed():
    """No hint keeps a placeholder ({agent}) or Go's doubled braces once formatted ({{{{...}}}} is {{...}})."""
    a = s.parse_args(["claude"])
    for message in ("Error: image not known", "no space left on device", "insufficient UIDs or GIDs",
                    "write to uid_map failed", "pause process", "/dev/net/tun", "could not find pasta",
                    "newuidmap", "XDG_RUNTIME_DIR", "cgroup"):
        hint = s.podman_hint(a, message)
        assert hint and "{agent}" not in hint and "{{{{" not in hint and "{{" not in hint.replace(
            "{{.Store.GraphRoot}}", ""), (message, hint)
    assert "podman info --format '{{.Store.GraphRoot}}'" in s.podman_hint(a, "no space left on device")
