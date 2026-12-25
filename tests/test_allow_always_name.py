"""The name a connection question shows, end to end (the user 2026-12-20, S1/S2: the same name asked 80+ times although
every answer was "Allow always"; the same address asked again and again after "Allow the name for this run").

The real parts: the connection proxy (ProxyServer, real TLS on both sides, its upstream a fake server with a
certificate for NAME or for OTHER, reached through the proxy's connect hook), the supervisor (ApprovalBroker,
NameRelease, RuntimeNetwork behind the real control server of tests/test_net.py, nft recorded), the channel between them
(AskChannel <-> serve_asks) and the host's side (approvals.answer, which the app's buttons and `sandbox-ai approvals
allow` call; `net allow` through the control socket). The firewall's redirect is a fixed original destination per
connection."""
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import threading
import time

import pytest

import test_address_by_name as tb
from test_address_by_name import pki, stop_what_tests_left  # noqa: F401  (fixtures)
import test_net as tn
from test_net import no_login_runtime, sandbox  # noqa: F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("approvals_allow_always_name", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)
rt = tn.rt
RUN = "codex-1234abcd"
NAME, OTHER = tb.NAME, tb.OTHER  # the upstream's certificates: one for each
FIRST = "93.184.216.34"          # the address the agent dialled first (the sandbox's DNS gave it)
PINNED = "93.184.220.40"         # another address this host's resolver gives NAME
NEAR = "93.184.220.77"           # next to it (the same /24), not pinned: passes by name where it proves NAME
WRONG = "93.184.220.99"          # next to it too, but its server's certificate is OTHER's
FAR = "151.101.1.1"              # nowhere near: never contacted unasked
ID = re.compile(r"[0-9]+-[0-9]+-[0-9]+")


class World:
    """One run as host and supervisor see it: SERVES maps each address to the certificate its server shows."""

    def __init__(self, sandbox, pki, resolved, timeout=20, verify_seconds=10):  # noqa: F811
        self.sandbox, self.pki, self.resolved = sandbox, pki, list(resolved)
        self.approvals = sandbox["run"] / "approvals"
        self.approvals.mkdir()
        self.network, self.hosts = sandbox["network"], sandbox["hosts"]
        self.broker = rt.ApprovalBroker(self.approvals, self.network, timeout=timeout, poll=0.02,
                                        hosts_file=self.hosts, verify_seconds=verify_seconds)
        self.names = rt.NameRelease(self.network, setting="follow", hosts_file=self.hosts,
                                    resolve=lambda name: list(self.resolved))
        self.broker.names = self.names
        self.names.refresh()
        stop = threading.Event()
        tb.LEFT.append(stop.set)
        # (the supervisor's watch: the allow file's names follow /etc/hosts, as runtime starts it)
        threading.Thread(target=self.names.watch, args=(stop,), kwargs={"every": 0.05}, daemon=True).start()
        self.runs = tn.net.running()
        self.record = self.runs[RUN]
        ports = {name: tb.serve(context) for name, context in pki["servers"].items()}
        self.serves = {FIRST: NAME, PINNED: NAME, NEAR: NAME, WRONG: OTHER, FAR: NAME}
        self.dest = [FIRST, 443]
        proxy_end, supervisor_end = socket.socketpair()
        tb.LEFT.extend([proxy_end.close, supervisor_end.close])
        threading.Thread(target=rt.serve_asks, args=(supervisor_end, self.broker), kwargs={"names": self.names},
                         daemon=True).start()
        channel = rt.AskChannel(proxy_end, timeout=timeout + 10)
        self.log = sandbox["run"] / "connections.jsonl"
        fd = os.open(self.log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        tb.LEFT.append(lambda: os.close(fd))
        config = {"body_limit": 65536, "allow": dict(self.network.base), "allow_file": str(sandbox["allow"]),
                  "no_inspect": [], "address_by_name": "follow"}

        def connect(target, timeout=30):
            return socket.create_connection(("127.0.0.1", ports[self.serves[target[0]]]), timeout=timeout)
        self.server = rt.ProxyServer(config, fd, run_dir=pki["run"], destination=lambda sock: tuple(self.dest),
                                     upstream=pki["upstream"], who=channel, asker=channel, connect=connect)
        self.server.hosts_file = self.hosts
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(16)
        self.port = listener.getsockname()[1]
        self.server.serve([listener])
        tb.LEFT.append(lambda: (self.server.close([listener]), listener.close()))

    def connect(self, address, name=NAME):
        """One HTTPS request of the agent to ADDRESS with the server name NAME: True if it got its answer."""
        self.dest[0] = address
        try:
            return tb.https(self.port, self.pki["ca"], tb.get(name), name=name).startswith(b"HTTP/1.1 200")
        except (OSError, ValueError):
            return False

    def questions(self):
        found = []
        for path in self.approvals.glob("*.json"):
            if ID.fullmatch(path.stem):
                with contextlib.suppress(OSError, ValueError):
                    found.append(json.loads(path.read_text()))
        return sorted(found, key=lambda q: int(q["id"].rsplit("-", 1)[1]))

    def done(self, ident):
        return json.loads((self.approvals / f"{ident}.done").read_text())


class Human:
    """Answers each new question as POLICY(question) -> (decision, scope, name?) says, through approvals.answer (what the
    app's buttons call), each in a thread of its own, after DELAY seconds; what it said and the errors are kept."""

    def __init__(self, world, policy, delay=0.0):
        self.world, self.policy, self.delay = world, policy, delay
        self.seen, self.said, self.errors, self.answered = set(), [], [], []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()
        tb.LEFT.append(self.stop.set)

    def loop(self):
        while not self.stop.is_set():
            for question in self.world.questions():
                if question["id"] not in self.seen:
                    self.seen.add(question["id"])
                    threading.Thread(target=self.answer, args=(question,), daemon=True).start()
            time.sleep(0.02)

    def answer(self, question):
        decision, scope, *name = self.policy(question)
        time.sleep(self.delay)
        try:
            ap.answer(question["id"], decision, scope, runs=self.world.runs, out=self.said.append,
                      resolver=lambda host: list(self.world.resolved), name=bool(name and name[0]))
        except ValueError as exc:
            self.errors.append((question["id"], str(exc)))
        self.answered.append(question["id"])

    def wait(self, count, seconds=40):
        deadline = time.monotonic() + seconds
        while len(self.answered) < count and time.monotonic() < deadline:
            time.sleep(0.05)
        return len(self.answered) >= count


def wait_for(predicate, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


@pytest.fixture
def world(sandbox, pki, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(ap, "net", lambda: tn.net)  # (the net module of the fixture: its runs, its supervisor)
    tn.wildcard_sandbox(sandbox)
    return lambda **kwargs: World(sandbox, pki, **kwargs)


def only_first_always(question):
    """"Allow always" for the first connection question; everything else denied once (and counted as asked)."""
    if question["kind"] == "connect" and question.get("address") == FIRST and question.get("host") == NAME:
        return "allow", "always"
    return "deny", "once"


def test_allow_always_asks_once_proves_the_name_and_releases_it_for_the_run(world):
    run = world(resolved=[FIRST, PINNED])
    human = Human(run, only_first_always)
    assert run.connect(FIRST)
    assert human.wait(1)
    asked = run.questions()
    # One question: the connection's own - never a second one ("a new name on an address you opened") for the very name
    # the human just saw and allowed, on the same connection.
    assert [(q["kind"], q.get("host")) for q in asked] == [("connect", NAME)], asked
    assert human.errors == []
    done = run.done(asked[0]["id"])
    assert done["decision"] == "allow" and done["remember"]["host"] == NAME
    assert done["remember"]["verified"] == "certificate"  # proven by the approved connection's certificate
    # Remembered as the name for later starts ...
    remembered = ap.approved_for(Path(run.record["workspace"]))
    assert NAME in remembered["hosts"] and f"{FIRST}:443" not in remembered["tcp"]
    # ... and released in this run: pinned (this host's answer), so every other address that proves it passes.
    assert f"{PINNED} {NAME}" in run.hosts.read_text()
    assert run.names.released(NAME, 443) == "pinned"
    assert any("released for this run" in line for line in human.said), human.said
    assert wait_for(lambda: NAME in (json.loads(run.sandbox["allow"].read_text()).get("names") or {}).get("pinned", {}))
    for address in (FIRST, PINNED, NEAR):
        assert run.connect(address), address
    assert len(run.questions()) == 1, [(q["kind"], q.get("address"), q.get("name")) for q in run.questions()]
    # An address whose certificate does not prove NAME is refused (fail closed), one far from all is asked about.
    assert not run.connect(WRONG)
    assert not run.connect(FAR)
    assert wait_for(lambda: [q.get("address") for q in run.questions()][1:] == [FAR])
    # Another server name at the first address (one address serves many sites) is still asked about.
    assert not run.connect(FIRST, name=OTHER)
    assert wait_for(lambda: len(run.questions()) == 3)
    last = run.questions()[-1]
    assert (last["kind"], last.get("name"), last.get("address")) == ("name", OTHER, FIRST)


def test_allow_for_this_run_does_not_ask_about_the_name_it_showed_again(world):
    """The address allowed for the run: the name the question showed is allowed at that address with it - its
    connection is not held by a second question, and neither is the next connection there with the same name."""
    run = world(resolved=[FIRST, PINNED])
    human = Human(run, lambda q: ("allow", "run") if q["kind"] == "connect" else ("deny", "once"))
    assert run.connect(FIRST)
    assert run.connect(FIRST)
    assert human.wait(1)
    assert [(q["kind"], q.get("host")) for q in run.questions()] == [("connect", NAME)]
    # The run's answer opens the address: no name is released for it (that is "Allow the name for this run").
    assert run.names.released(NAME, 443) is None and NAME not in run.hosts.read_text()
    assert not run.connect(FIRST, name=OTHER)
    assert wait_for(lambda: len(run.questions()) == 2)
    assert run.questions()[-1]["kind"] == "name" and run.questions()[-1]["name"] == OTHER


def test_a_late_allow_always_is_proven_by_the_next_connection(world):
    """Answered after the question timed out: the agent's try failed, its next try passes on the answer - and that
    connection's certificate proves the name, which is remembered as the name and released for the run."""
    run = world(resolved=[FIRST, PINNED], timeout=1)
    human = Human(run, only_first_always, delay=2.0)
    assert not run.connect(FIRST)  # (nobody answered within the second)
    asked = run.questions()
    assert len(asked) == 1
    assert wait_for(lambda: run.network.allows(FIRST, 443), 15)  # the late answer is applied
    assert run.connect(FIRST)
    assert human.wait(1)
    assert human.errors == []
    done = run.done(asked[0]["id"])
    assert done["late"] is True and done["remember"] == {"host": NAME, "verified": "certificate", "tcp": f"{FIRST}:443"}
    assert NAME in ap.approved_for(Path(run.record["workspace"]))["hosts"]
    assert run.names.released(NAME, 443) == "pinned"
    assert [q["kind"] for q in run.questions()] == ["connect"]


CDN = ["104.26.8.3", "104.26.9.3"]  # what this host's resolver gives NAME: far from FIRST (a CDN's other addresses)


def test_allow_the_name_for_this_run_at_a_far_cdn_address_asks_no_more_there(world):
    run = world(resolved=CDN)
    human = Human(run, lambda q: ("allow", "run", True) if q["kind"] == "connect" and q.get("host") == NAME
                  else ("deny", "once"))
    assert run.connect(FIRST)
    assert human.wait(1)
    assert human.errors == []
    for _ in range(3):
        assert run.connect(FIRST)
    assert [(q["kind"], q.get("host")) for q in run.questions()] == [("connect", NAME)]
    records = [r for r in tb.complete_records(run.log.read_text()) if r.get("event") == "http"]
    assert len(records) == 4 and all(r["by_name"]["name"] == NAME for r in records)
    # A sibling name at that address is asked about: the answer opened it for NAME alone.
    assert not run.connect(FIRST, name=OTHER)
    assert wait_for(lambda: len(run.questions()) == 2)
    assert (run.questions()[-1]["kind"], run.questions()[-1].get("host")) == ("connect", OTHER)


def test_allow_the_name_lets_the_next_connection_there_pass_before_the_host_pins_it(world, monkeypatch):
    """The supervisor opened the address for the name when it read the answer; the host pins the name a moment later
    (after the answer's .done): a retry meanwhile passes by the name the answer opened it for, not asked again."""
    run = world(resolved=CDN)
    pinned, release = threading.Event(), threading.Event()
    update_hosts = tn.net.update_hosts

    def late_pin(record, pin):
        release.wait(20)  # (held until the retries below are made)
        update_hosts(record, pin)
        pinned.set()
    monkeypatch.setattr(tn.net, "update_hosts", late_pin)
    human = Human(run, lambda q: ("allow", "run", True) if q["kind"] == "connect" and q.get("host") == NAME
                  else ("deny", "once"))
    assert run.connect(FIRST)
    assert NAME not in run.hosts.read_text() and not run.names.released(NAME, 443)
    for _ in range(3):
        assert run.connect(FIRST)
    release.set()
    assert pinned.wait(10) and human.wait(1)
    assert [(q["kind"], q.get("host")) for q in run.questions()] == [("connect", NAME)]
    assert not run.connect(FIRST, name=OTHER)
    assert wait_for(lambda: len(run.questions()) == 2)


def test_an_address_opened_for_a_name_still_proves_it_on_every_connection(world):
    """The address the human's answer opened for NAME: a connection there that names NAME but whose server's
    certificate is another's is refused, and the address is closed for NAME again (fail closed)."""
    run = world(resolved=CDN)
    human = Human(run, lambda q: ("allow", "run", True) if q["kind"] == "connect" and q.get("host") == NAME
                  else ("deny", "once"))
    assert run.connect(FIRST)
    assert human.wait(1)
    run.serves[FIRST] = OTHER  # (the address now serves another site)
    assert not run.connect(FIRST)
    assert wait_for(lambda: (FIRST, 443) not in run.network.by_name)
    failed = [r for r in tb.complete_records(run.log.read_text()) if r.get("event") == "tls-upstream-failed"]
    assert failed and failed[-1]["by_name"]["name"] == NAME


def test_a_name_on_an_address_you_opened_allowed_always_is_released_for_the_run(world):
    """The address opened by the human (--allow-tcp): the name the agent sends there is asked about (kind name);
    "Allow always" remembers the name and releases it for the run too, so its other addresses pass where they prove
    it."""
    run = world(resolved=[FIRST, PINNED])
    run.network.change({"op": "allow", "tcp": [[FIRST, 443]]})
    human = Human(run, lambda q: ("allow", "always") if q["kind"] == "name" and q.get("name") == NAME
                  else ("deny", "once"))
    assert run.connect(FIRST)
    assert human.wait(1)
    assert [(q["kind"], q.get("name")) for q in run.questions()] == [("name", NAME)]
    assert human.errors == []
    assert NAME in ap.approved_for(Path(run.record["workspace"]))["hosts"]
    assert run.names.released(NAME, 443) == "pinned"
    assert wait_for(lambda: NAME in (json.loads(run.sandbox["allow"].read_text()).get("names") or {}).get("pinned", {}))
    assert run.connect(NEAR) and run.connect(PINNED)
    assert len(run.questions()) == 1
