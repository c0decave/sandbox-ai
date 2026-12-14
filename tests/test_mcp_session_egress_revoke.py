"""What the session takes back closes for its MCP servers too (review 0.2.81 b: "net revoke does not close a session
MCP server's open pins" - only `net cut` emptied the server's table. After a revoke, a wildcard taken back or a stricter
mode the addresses pinned there stayed open: new connections with the TLS name check off, open ones with it on - a
hostile server kept its channel to a host the human took back).

Held here, without Podman or a kernel:
  - the gate knows why each pin is open (the names it was opened for, or the address itself) and says which have no
    reason left (Gate.stale) - every way a pin comes about is covered, or the table would be flushed at every look;
  - the watch flushes the table with the block the kill switch holds, the gate forgets and pins again what holds;
    a flush and a pin never cross (Gate.table);
  - a stricter mode's narrowed base is the session's reach (the supervisor's `show` names it: "mode_base"), a session
    that cannot be read takes nothing back;
  - `net cut local` empties the table too: the server's public pins are pinned again (they were lost);
  - an answer of the watch belongs to its request (ids), and refusals are judged by one thread."""
import importlib.util
import json
from pathlib import Path
import queue
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_vpn_runtime_revoke_test", "vpn_runtime.py")
eg = load("sandbox_mcp_egress_revoke_test", "mcp_egress.py")
sm = eg.session_module()
PUBLIC = "93.184.216.34"
SECOND = "93.184.216.35"
OTHER = "1.1.1.1"


class Rig:
    def __init__(self, tmp_path, names=(), server="playwright", **state):
        self.directory = tmp_path / "run"
        (self.directory / "approvals").mkdir(parents=True, exist_ok=True)
        self.pins, self.said = [], []
        self.resolver = {}
        self.state = {"names": list(names), "wildcards": [], "nets": [], "https": [], "tcp": [], **state}
        policy = sm.Policy(lambda: self.state, kept=lambda: self.gate.decisions["allow"])
        questions = sm.Questions(self.directory, {"server": server, "instance": server, "session": "demo",
                                                  "run": "run-1"})
        self.gate = sm.Gate(policy, questions, self.pin, lambda name: self.resolver.get(name, []), None, None,
                            self.said.append, time.monotonic, server)

    def pin(self, addresses, port):
        self.pins += [(a, port) for a in addresses]
        return True

    def answer(self, ident, decision, scope="once"):
        (self.directory / "approvals" / f"{ident}.answer").write_text(json.dumps({"decision": decision, "scope": scope}))


# --- the gate: which pins have no reason left --------------------------------------------------------------------------

def test_a_name_the_session_no_longer_holds_leaves_its_pins_without_a_reason(tmp_path):
    rig = Rig(tmp_path, names=["api.example.com", "kept.example.com"])
    rig.resolver.update({"api.example.com": [PUBLIC], "kept.example.com": [OTHER]})
    rig.gate.query("api.example.com", 1)
    rig.gate.query("kept.example.com", 1)
    assert rig.gate.stale() == set(), "what the session holds stays"
    rig.state["names"] = ["kept.example.com"]  # (sandbox-ai net revoke --allow-host api.example.com)
    assert rig.gate.stale() == {(PUBLIC, 443)}


def test_a_wildcard_taken_back_leaves_the_pins_of_the_names_below_it_without_a_reason(tmp_path):
    rig = Rig(tmp_path, wildcards=["*.example.com"])
    rig.resolver["cdn.example.com"] = [PUBLIC]
    assert rig.gate.query("cdn.example.com", 1)[0] == 0 and rig.gate.stale() == set()
    rig.state["wildcards"] = []
    assert rig.gate.stale() == {(PUBLIC, 443)}


@pytest.mark.parametrize("key, value, port", [("nets", ["198.51.100.0/24"], 8080), ("https", ["198.51.100.7/32"], 443),
                                              ("tcp", [["198.51.100.7", 8443]], 8443)])
def test_an_address_the_sessions_allow_list_no_longer_holds_is_without_a_reason(tmp_path, key, value, port):
    rig = Rig(tmp_path, **{key: value})
    assert rig.gate.refused("198.51.100.7", "tcp", port) is None and rig.pins == [("198.51.100.7", port)]
    assert rig.gate.stale() == set()
    rig.state[key] = []  # (net revoke --allow, --allow-host of the name that had it, --allow-tcp)
    assert rig.gate.stale() == {("198.51.100.7", port)}


def test_an_address_two_names_share_stays_while_one_of_them_is_the_sessions(tmp_path):
    rig = Rig(tmp_path, names=["one.example.com", "two.example.com"])
    rig.resolver.update({"one.example.com": [PUBLIC], "two.example.com": [PUBLIC]})
    rig.gate.query("one.example.com", 1)
    rig.gate.query("two.example.com", 1)  # (pinned already: the pin is this name's too)
    rig.state["names"] = ["two.example.com"]
    assert rig.gate.stale() == set()
    rig.state["names"] = []
    assert rig.gate.stale() == {(PUBLIC, 443)}


def test_what_you_answered_for_the_server_itself_is_not_the_sessions_to_take_back(tmp_path):
    rig = Rig(tmp_path)
    for port, scope in ((8443, "once"), (8444, "run")):
        ident = rig.gate.refused(OTHER, "tcp", port)
        rig.answer(ident, "allow", scope)
    rig.gate.query("asked.example.com", 1)
    rig.answer(rig.gate.pending[("asked.example.com", 443)]["id"], "allow", "once")
    assert rig.gate.poll() == 3
    rig.resolver["asked.example.com"] = [PUBLIC]
    assert rig.gate.query("asked.example.com", 1)[0] == 0
    assert sorted(rig.pins) == [(OTHER, 8443), (OTHER, 8444), (PUBLIC, 443)]
    assert rig.gate.stale() == set()


def test_every_way_a_pin_comes_about_has_a_reason_the_gate_knows(tmp_path, monkeypatch):
    """Or the table would be flushed at every look: more addresses of a name than are remembered for it, an address
    whose names were forgotten (NAMES_LIMIT), another port of a name you answered, an address that came after its
    lookup, an address of the session's allow-list, the TLS check's answers, and all of it again after a cut."""
    monkeypatch.setattr(sm, "ADDRESSES_PER_NAME", 2)
    monkeypatch.setattr(sm, "NAMES_LIMIT", 3)
    rig = Rig(tmp_path, names=["big.example.com", "api.example.com"], nets=["198.51.100.0/24"])
    rig.resolver["big.example.com"] = [f"93.184.216.{n}" for n in range(1, 7)]
    rig.resolver["api.example.com"] = [PUBLIC]
    rig.gate.query("big.example.com", 1)
    rig.gate.query("api.example.com", 1)
    rig.gate.refused("198.51.100.7", "tcp", 22)  # (the session's allow-list holds the address)
    rig.resolver["api.example.com"] = [PUBLIC, SECOND]
    rig.gate.names[SECOND] = ["api.example.com"]
    rig.gate.refused(SECOND, "tcp", 443)  # (an address of the name that came after its lookup)
    ident = rig.gate.refused(PUBLIC, "tcp", 8443)  # (another port of a name: asked)
    rig.answer(ident, "allow", "run")
    rig.gate.check(OTHER, 443, "tls", "sni.example.net")  # (the TLS name check's question)
    rig.answer(rig.gate.pending[("sni.example.net", 443)]["id"], "allow", "once")
    assert rig.gate.poll() == 2
    rig.resolver["sni.example.net"] = [OTHER]
    rig.gate.query("sni.example.net", 1)
    assert len(rig.gate.opened) == 6 + 1 + 1 + 1 + 1 + 1 and rig.gate.stale() == set()
    rig.gate.set_cut(True)
    rig.gate.set_cut(False)
    assert rig.gate.opened and rig.gate.stale() == set(), "what is pinned again after a cut has its reasons too"


def test_a_pin_the_table_may_have_taken_without_saying_so_is_judged_too(tmp_path):
    """The watch's answer to a pin did not come in time: the table may hold it all the same. It is not open for the
    gate (the next refusal pins it again), and it is not out of sight either."""
    rig = Rig(tmp_path, names=["api.example.com"])
    rig.resolver["api.example.com"] = [PUBLIC]
    rig.gate.pin = lambda addresses, port: False
    assert rig.gate.query("api.example.com", 1) == (sm.SERVFAIL, [])
    assert rig.gate.opened == set() and rig.gate.stale() == set()
    rig.state["names"] = []
    assert rig.gate.stale() == {(PUBLIC, 443)}
    rig.gate.forget()
    assert rig.gate.stale() == set(), "the flush emptied the table: nothing is unsure any more"


def test_nothing_is_taken_back_while_cut_or_while_the_session_cannot_be_read(tmp_path):
    rig = Rig(tmp_path, names=["api.example.com"])
    rig.resolver["api.example.com"] = [PUBLIC]
    rig.gate.query("api.example.com", 1)
    rig.state = {"unknown": True}  # (its supervisor did not answer: paused, busy)
    assert rig.gate.stale() == set(), "a look that fails takes nothing back"
    rig.state = {"names": []}
    assert rig.gate.stale() == {(PUBLIC, 443)}
    rig.gate.set_cut(True)
    assert rig.gate.stale() == set(), "the table is empty while the kill switch cuts"


def test_a_pin_and_a_flush_never_cross(tmp_path):
    """The table's lock: a pin is sent and remembered as one step, a flush and the forgetting as another - a pin sent
    before a flush is never remembered as open after it, one sent after it never forgotten."""
    rig = Rig(tmp_path, names=["api.example.com"])
    rig.resolver["api.example.com"] = [PUBLIC]
    started, go, order = threading.Event(), threading.Event(), []

    def slow(addresses, port):
        started.set()
        go.wait(5)
        order.append("pin")
        return True
    rig.gate.pin = slow
    worker = threading.Thread(target=rig.gate.query, args=("api.example.com", 1))
    worker.start()
    assert started.wait(5)

    def flush():
        with rig.gate.table:
            order.append("flush")
            rig.gate.forget()
    flusher = threading.Thread(target=flush)
    flusher.start()
    time.sleep(0.1)
    assert order == [], "the flush waits for the pin in flight"
    go.set()
    worker.join(5)
    flusher.join(5)
    assert order == ["pin", "flush"] and rig.gate.opened == set()


# --- the session's reach: a stricter mode, a look that fails -----------------------------------------------------------

def session_files(tmp_path, hosts, wildcards=()):
    directory, folder = tmp_path / "run", tmp_path / "session"
    directory.mkdir()
    folder.mkdir()
    (folder / "hosts").write_text("127.0.0.1 localhost\n" + "".join(f"{a} {n}\n" for a, n in hosts))
    (directory / "run.json").write_text(json.dumps({"allow_wildcards": list(wildcards)}))
    return {"directory": str(directory), "session_dir": str(folder), "run": "r1"}


def test_a_name_whose_addresses_a_stricter_mode_no_longer_holds_is_not_the_sessions(tmp_path):
    """`sandbox-ai mode high` narrows what the start opened; the names stay in the session's hosts file. The
    supervisor's show names what the mode leaves ("mode_base"): a name counts while one of its addresses is held."""
    session = session_files(tmp_path, [(PUBLIC, "api.example.com"), (OTHER, "provider.example.com"),
                                        (SECOND, "added.example.com")], wildcards=["*.example.org"])
    shown = {"nets": [], "https": [f"{SECOND}/32"], "tcp": []}
    session["show"] = lambda: shown
    read = sm.session_reader(session)
    assert read()["names"] == ["added.example.com", "api.example.com", "provider.example.com"], "not narrowed: all"
    shown["mode_base"] = {"all": False, "nets": [], "https": [f"{OTHER}/32"], "tcp": []}
    found = read()
    assert found["names"] == ["added.example.com", "provider.example.com"], \
        "what the mode leaves of the start, and what was allowed during the run"
    assert found["wildcards"] == ["*.example.org"], "(sandbox-ai mode writes the run's wildcards itself)"
    shown["mode_base"] = {"all": False, "nets": ["93.184.216.0/24"], "https": [], "tcp": [[OTHER, 443]]}
    assert read()["names"] == ["added.example.com", "api.example.com", "provider.example.com"]
    shown["mode_base"] = {"all": True}
    assert len(read()["names"]) == 3
    shown["mode_base"] = "nonsense"
    assert len(read()["names"]) == 3, "a base that is none says nothing"


def test_a_session_whose_supervisor_does_not_answer_is_unknown_not_empty(tmp_path):
    session = session_files(tmp_path, [(PUBLIC, "api.example.com")])

    def paused():
        raise ValueError("the sandbox is paused")
    session["show"] = paused
    found = sm.session_reader(session)()
    assert found["unknown"] is True and found["names"] == ["api.example.com"]
    policy = sm.Policy(sm.session_reader(session))
    assert policy.known() is False
    session["show"] = lambda: {"nets": ["198.51.100.0/24"]}
    assert policy.known() is True and policy.allows_address("198.51.100.7", 22)
    assert sm.Policy().known() is True, "a server without a session: nothing to read"


def test_a_hosts_file_that_is_being_rewritten_takes_nothing_back(tmp_path):
    """The session's hosts file is rewritten in place (net.update_hosts: the sandbox has it bound to /etc/hosts), under
    the run's names.lock: a look in the middle of it reads a file without the lines still to come - their names would
    be "taken back" and the server's connections there ended for nothing. A look while the lock is held says the
    session is not known now; the next one reads it whole."""
    import fcntl
    import os
    session = session_files(tmp_path, [(PUBLIC, "api.example.com")])
    session["show"] = lambda: {"nets": []}
    read = sm.session_reader(session)
    assert "unknown" not in read()
    fd = os.open(Path(session["directory"]) / "names.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        (Path(session["session_dir"]) / "hosts").write_text("127.0.0.1 localhost\n")  # (half written)
        assert read().get("unknown") is True
    finally:
        os.close(fd)
    (Path(session["session_dir"]) / "hosts").write_text(f"127.0.0.1 localhost\n{PUBLIC} api.example.com\n")
    found = read()
    assert "unknown" not in found and found["names"] == ["api.example.com"]


@pytest.mark.parametrize("damage", ["hosts gone", "run.json damaged", "run.json gone", "wildcards.json damaged"])
def test_a_session_file_that_cannot_be_read_is_unknown_not_empty(tmp_path, damage):
    """A file of the session that is there and cannot be read (damaged, gone with the run's end, no descriptor left)
    says nothing of what the session allows: nothing is taken back for it. wildcards.json is there only once a
    wildcard was added: none is no damage."""
    session = session_files(tmp_path, [(PUBLIC, "api.example.com")], wildcards=["*.example.org"])
    session["show"] = lambda: {"nets": []}
    directory, read = Path(session["directory"]), sm.session_reader(session)
    assert "unknown" not in read(), "no wildcards.json: none was added"
    (directory / "wildcards.json").write_text(json.dumps(["*.example.net"]))
    assert "unknown" not in read() and read()["wildcards"] == ["*.example.net", "*.example.org"]
    if damage == "hosts gone":
        (Path(session["session_dir"]) / "hosts").unlink()
    elif damage == "run.json damaged":
        (directory / "run.json").write_text("{")
    elif damage == "run.json gone":
        (directory / "run.json").unlink()
    else:
        (directory / "wildcards.json").write_text("[")
    assert read().get("unknown") is True
    assert sm.Policy(read).known() is False


def test_a_look_at_the_session_that_fails_allows_nothing_and_takes_nothing_back(tmp_path):
    """A reader that raises (whatever it met) said "nothing allowed" - and known: every pin of the server was without
    a reason at the next look, its connections ended for nothing."""
    rig = Rig(tmp_path, names=["api.example.com"])
    rig.resolver["api.example.com"] = [PUBLIC]
    rig.gate.query("api.example.com", 1)

    def broken():
        raise RuntimeError("no session to read")
    rig.gate.policy.read = broken
    assert rig.gate.policy.known() is False and rig.gate.stale() == set()
    assert rig.gate.policy.ports("other.example.com") == set(), "nothing more is allowed for it"


def test_the_supervisor_names_what_a_stricter_mode_leaves_of_the_start(tmp_path):
    runtime = load("sandbox_runtime_revoke_test", "runtime.py")
    start = {"all": False, "nets": ["198.51.100.0/24"], "https": [f"{PUBLIC}/32", f"{OTHER}/32"],
             "tcp": [["203.0.113.5", 8443]], "dns": [], "loopback": []}
    network = runtime.RuntimeNetwork({k: start[k] for k in ("nets", "https", "tcp")}, apply=lambda script: None)
    network.start_base = runtime.mode_base(start)
    assert network.narrowed() is None
    network.set_base({**start, "nets": [], "https": [f"{OTHER}/32"], "tcp": []})
    assert network.narrowed() == {"all": False, "nets": [], "https": [f"{OTHER}/32"], "tcp": []}
    network.set_base(start)
    assert network.narrowed() is None, "the start's own base again: nothing to say"


def test_the_control_sockets_show_carries_it(tmp_path):
    import socket
    runtime = load("sandbox_runtime_revoke_show_test", "runtime.py")
    start = {"all": False, "nets": [], "https": [f"{PUBLIC}/32", f"{OTHER}/32"], "tcp": [], "dns": [], "loopback": []}
    network = runtime.RuntimeNetwork({"https": start["https"]}, apply=lambda script: None)
    network.start_base = runtime.mode_base(start)
    path, stop = tmp_path / "control.sock", threading.Event()
    threading.Thread(target=runtime.control_server, args=(path, network, stop), daemon=True).start()
    deadline = time.monotonic() + 5
    while not path.exists() and time.monotonic() < deadline:
        time.sleep(0.02)

    def ask(request):
        with socket.socket(socket.AF_UNIX) as client:
            client.connect(str(path))
            client.sendall(json.dumps(request).encode() + b"\n")
            return json.loads(client.makefile().readline())
    try:
        assert "mode_base" not in ask({"op": "show"}), "as the run started: nothing to say"
        network.set_base({**start, "https": [f"{OTHER}/32"]})
        assert ask({"op": "show"})["mode_base"] == {"all": False, "nets": [], "https": [f"{OTHER}/32"], "tcp": []}
        assert "mode_base" not in ask({"op": "revoke", "nets": []}), "the answer of show alone"
    finally:
        stop.set()


# --- the watch: the table is flushed, with the block that holds ---------------------------------------------------------

class FakeWatcher:
    """egress-watch as a process: says watching, answers each line it is written (with its id)."""

    def __init__(self, problem=None, ids=True, late=None):
        self.lines, self.written, self.problem, self.ids, self.late = queue.Queue(), [], problem, ids, late
        self.numbers = []  # the ids of the requests, in order
        self.lines.put(json.dumps({"watching": True}) + "\n")
        self.stdout = iter(self.lines.get, None)
        self.stdin = self

    def write(self, text):
        message = json.loads(text)
        ident = {"id": message["id"]} if self.ids and "id" in message else {}
        self.numbers.append(message.pop("id", None))
        self.written.append(message)
        if self.late is not None and self.late(message):
            return
        if "flush" in message:
            self.lines.put(json.dumps({"problem": self.problem, **ident} if self.problem else
                                      {"flushed": message["flush"], **ident}) + "\n")
        elif "release" in message:
            self.lines.put(json.dumps({"released": message["release"], **ident}) + "\n")

    def flush(self):
        pass

    def close(self):
        self.lines.put(None)

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


def watch_of(tmp_path, kind="session", cut=None, gate=None, fake=None, lookup=None, **config):
    fake = fake or FakeWatcher()
    full = {"kind": kind, "hosts": [], "allow_private": [], "allow_tcp": [], "server": "web",
            "log": str(tmp_path / "egress-refused.jsonl"), "released": str(tmp_path / "egress-released.json"), **config}
    watch = eg.Watch.started(full, ["egress-watch"], popen=lambda command, **o: fake, own=["198.51.99.4"],
                             every=3600, gate=gate, cut=cut, lookup=lookup)
    return watch, fake


def flushes(fake):
    return [m["flush"] for m in fake.written if "flush" in m]


def test_a_revoke_flushes_the_table_and_only_what_holds_is_pinned_again(tmp_path, capsys):
    rig = Rig(tmp_path, names=["api.example.com", "kept.example.com"])
    rig.resolver.update({"api.example.com": [PUBLIC], "kept.example.com": [OTHER]})
    (tmp_path / "egress-released.json").write_text(json.dumps({"allow_tcp": ["192.168.1.33:27042"]}))
    watch, fake = watch_of(tmp_path, gate=rig.gate)
    rig.gate.query("api.example.com", 1)
    rig.gate.query("kept.example.com", 1)
    assert watch.look_at_revoked() is False and flushes(fake) == [], "nothing was taken back"
    rig.state["names"] = ["kept.example.com"]
    before = len(fake.written)
    assert watch.look_at_revoked(now=1e9) is True
    assert flushes(fake) == [{"block": None, "own": []}]
    assert fake.written[before:] == [{"flush": {"block": None, "own": []}},
                                     {"release": {"allow_tcp": [], "allow_private": [], "pins": [[OTHER, 443]]}}]
    assert rig.gate.opened == {(OTHER, 443)}
    said = capsys.readouterr().err
    assert f"{PUBLIC}:443" in said and "no longer" in said and f"{OTHER}:443" not in said.split("no longer")[1]
    assert watch.release() is True and fake.written[-1] == {"release": {
        "allow_tcp": ["192.168.1.33:27042"], "allow_private": [], "pins": []}}, "what you released comes back"
    assert watch.look_at_revoked(now=2e9) is False and len(flushes(fake)) == 1, "once: not at every look"
    watch.close()


def test_the_flush_of_a_revoke_carries_the_block_the_kill_switch_holds(tmp_path):
    rig = Rig(tmp_path, names=["api.example.com"])
    rig.resolver["api.example.com"] = [PUBLIC]
    watch, fake = watch_of(tmp_path, cut=lambda: "local", gate=rig.gate)
    rig.gate.query("api.example.com", 1)
    rig.state["names"] = []
    assert watch.look_at_revoked(now=1e9) is True
    assert flushes(fake) == [{"block": "local", "own": ["198.51.99.4"]}] * 2, "your local network stays cut"
    assert rig.gate.opened == set()
    watch.close()


def test_a_flush_the_table_does_not_take_forgets_nothing_and_is_tried_again(tmp_path):
    rig = Rig(tmp_path, names=["api.example.com"])
    rig.resolver["api.example.com"] = [PUBLIC]
    fake = FakeWatcher()
    watch, fake = watch_of(tmp_path, gate=rig.gate, fake=fake)
    rig.gate.query("api.example.com", 1)
    rig.state["names"] = []
    fake.problem = "nft refused the flush"
    assert watch.look_at_revoked(now=1e9) is False and rig.gate.opened == {(PUBLIC, 443)}
    fake.problem = None
    assert watch.look_at_revoked(now=2e9) is True and rig.gate.opened == set()
    watch.close()


def test_the_session_is_looked_at_every_few_seconds_not_at_every_poll(tmp_path):
    rig = Rig(tmp_path, names=["api.example.com"])
    rig.resolver["api.example.com"] = [PUBLIC]
    watch, fake = watch_of(tmp_path, gate=rig.gate)
    rig.gate.query("api.example.com", 1)
    looks = []
    stale = rig.gate.stale
    rig.gate.stale = lambda: looks.append(1) or stale()
    for now in (100.0, 100.5, 101.0, 100.0 + eg.REVOKE_LOOK_SECONDS):
        watch.look_at_revoked(now=now)
    assert len(looks) == 2
    watch.close()


def test_a_session_that_is_slow_to_answer_is_looked_at_less_often(tmp_path):
    """The look asks the session's supervisor (through `podman exec` into podman machine's VM on macOS; one that is
    busy answers late or not at all, 5 s): it runs in the thread that applies the kill switch and your answers, which
    must not spend its time waiting for it. The next look comes after ten times what the last one took."""
    rig = Rig(tmp_path, names=["api.example.com"])
    rig.resolver["api.example.com"] = [PUBLIC]
    watch, fake = watch_of(tmp_path, gate=rig.gate)
    rig.gate.query("api.example.com", 1)
    looks, clock = [], [100.0]

    def slow():
        looks.append(clock[0])
        clock[0] += 5.0
        return set()
    rig.gate.stale = slow
    for now in (100.0, 106.0, 120.0, 149.0, 150.0, 151.0):
        clock[0] = now
        watch.look_at_revoked(now=now, clock=lambda: clock[0])
    assert looks == [100.0, 150.0]
    rig.gate.stale = lambda: looks.append(clock[0]) or set()  # (answers at once again)
    for now in (200.0, 201.0, 200.0 + eg.REVOKE_LOOK_SECONDS):
        clock[0] = now
        watch.look_at_revoked(now=now, clock=lambda: clock[0])
    assert looks == [100.0, 150.0, 200.0, 200.0 + eg.REVOKE_LOOK_SECONDS]
    watch.close()


def test_the_poll_looks_at_what_the_session_took_back(tmp_path, monkeypatch):
    monkeypatch.setattr(eg, "REVOKE_LOOK_SECONDS", 0.0)
    rig = Rig(tmp_path, names=["api.example.com"])
    rig.resolver["api.example.com"] = [PUBLIC]
    fake = FakeWatcher()
    full = {"kind": "session", "hosts": [], "allow_private": [], "allow_tcp": [], "server": "web",
            "log": str(tmp_path / "egress-refused.jsonl"), "released": str(tmp_path / "egress-released.json")}
    watch = eg.Watch.started(full, ["egress-watch"], popen=lambda command, **o: fake, own=[], every=0.02, gate=rig.gate)
    rig.gate.query("api.example.com", 1)
    rig.state["names"] = []
    deadline = time.monotonic() + 5
    while not flushes(fake) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert flushes(fake) == [{"block": None, "own": []}]
    watch.close()


def test_a_local_cut_empties_the_table_and_the_servers_public_pins_are_pinned_again(tmp_path):
    """`net cut local` leaves a server its public addresses (docs/guide/mcp.md). Its flush empties the chain of what
    was opened, and the gate was not told: it took its pins for open, never pinned them again and the server had lost
    the internet until its next connection."""
    rig = Rig(tmp_path, names=["api.example.com"])
    rig.resolver["api.example.com"] = [PUBLIC]
    mode = [None]
    watch, fake = watch_of(tmp_path, cut=lambda: mode[0], gate=rig.gate)
    rig.gate.query("api.example.com", 1)
    mode[0] = "local"
    assert watch.look_at_cut() is True
    assert fake.written[-2:] == [{"flush": {"block": "local", "own": ["198.51.99.4"]}},
                                 {"release": {"allow_tcp": [], "allow_private": [], "pins": [[PUBLIC, 443]]}}]
    mode[0] = None
    assert watch.look_at_cut() is True
    assert fake.written[-1] == {"release": {"allow_tcp": [], "allow_private": [], "pins": [[PUBLIC, 443]]}}
    assert rig.gate.opened == {(PUBLIC, 443)}
    watch.close()


# --- an answer belongs to its request -------------------------------------------------------------------------------------

def test_a_late_answer_is_not_taken_for_the_next_requests(tmp_path):
    """A pin whose answer did not come in time, then the kill switch: the pin's late "released" was read as the
    flush's answer - the cut held for the watch while the table had not taken it."""
    held = []
    fake = FakeWatcher(late=lambda message: "release" in message and held.append(message) is None and len(held) == 1)
    watch, fake = watch_of(tmp_path, kind="internet", fake=fake)
    first = watch.send({"allow_tcp": [], "allow_private": [], "pins": [[PUBLIC, 443]]}, wait=0.2)
    assert "no answer" in first["problem"]
    fake.late = lambda message: "flush" in message  # (the flush is not answered; the pin's late answer arrives)
    threading.Timer(0.1, lambda: fake.lines.put(json.dumps({"released": {}, "id": fake.numbers[0]}) + "\n")).start()
    answer = watch.send({"block": "all", "own": []}, wait=0.6, op="flush")
    assert "no answer" in answer.get("problem", ""), "the late answer is the first request's, not this one's"
    watch.close()


def test_a_watch_that_names_no_request_is_answered_as_before(tmp_path):
    """(the watch of a VPN container runs its own vpn_runtime.py: one that does not repeat the id answers the request
    in flight)"""
    watch, fake = watch_of(tmp_path, kind="internet", fake=FakeWatcher(ids=False))
    assert watch.send({"allow_tcp": ["192.168.1.33:27042"], "allow_private": [], "pins": []}) == {
        "released": {"allow_tcp": ["192.168.1.33:27042"], "allow_private": [], "pins": []}}
    watch.close()


def test_the_watch_process_repeats_the_id_of_a_request_in_its_answer():
    said = []

    class Done:
        returncode, stdout, stderr = 0, "", ""
    lines = iter([[json.dumps({"flush": {"block": "all"}, "id": 7}), json.dumps({"release": {"pins": []}, "id": 8}),
                   json.dumps({"release": {"pins": [["169.254.169.254", 80]]}, "id": 9}),
                   json.dumps({"release": {"pins": []}})], None])
    rt.watch_loop(lambda: set(), lambda seconds: next(lines), 0.01, set(), lambda **fields: said.append(fields),
                  lambda command, data=None: Done(), {}, threading.Lock())
    assert said[0] == {"flushed": {"block": "all"}, "id": 7} and said[1] == {"released": {"pins": []}, "id": 8}
    assert said[2]["id"] == 9 and "metadata" in said[2]["problem"]
    assert said[3] == {"released": {"pins": []}}, "a request without an id is answered without one"


# --- refusals are judged by one thread -----------------------------------------------------------------------------------

def test_the_re_pins_of_a_server_with_pinned_names_are_one_thread_in_order(tmp_path, monkeypatch):
    """A server connects to as many addresses as it likes: each refusal's re-pin was a thread of the launcher (one that
    looks a name up and waits for the watch), bounded only by what the refused sets hold."""
    fake = FakeWatcher()
    for index in range(40):
        fake.lines.put(json.dumps({"refused": [f"151.101.1.{index + 1}", "tcp", 443]}) + "\n")
    names = []
    real = threading.Thread

    def thread(*args, **kwargs):
        names.append(kwargs.get("name"))
        return real(*args, **kwargs)
    monkeypatch.setattr(eg.threading, "Thread", thread)
    looked = []

    def lookup(name, port):
        looked.append(threading.current_thread().name)
        return ["151.101.1.40"]
    watch, fake = watch_of(tmp_path, kind="hosts", fake=fake, hosts=["api.cdn.example:443"], lookup=lookup)
    deadline = time.monotonic() + 5
    while not any(w.get("release", {}).get("pins") for w in fake.written) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert [w["release"]["pins"] for w in fake.written if w.get("release", {}).get("pins")] == [[["151.101.1.40", 443]]]
    assert names.count("egress-repin") == 0 and names.count("egress-ask") == 1
    assert set(looked) == {"egress-ask"}
    watch.close()


# --- what a server's lookups leave in the launcher is bounded -----------------------------------------------------------

def test_the_names_a_server_looks_up_below_a_wildcard_do_not_grow_without_end(tmp_path, monkeypatch):
    """A session that allows *.example.com (a bucket host, a CDN: every name below it resolves) and a server that
    looks up name after name: each was remembered with its addresses for the connection's life, in the launcher -
    outside the server's limits. The names are kept as the addresses are (NAMES_LIMIT, the oldest forgotten), a pin's
    names too (NAMES_PER_PIN); a pin whose remembered names are all gone is flushed and pinned again at the next
    lookup - never left open for a name that was taken back."""
    monkeypatch.setattr(sm, "NAMES_LIMIT", 8)
    monkeypatch.setattr(sm, "NAMES_PER_PIN", 4)
    rig = Rig(tmp_path, wildcards=["*.example.com"])
    for index in range(50):
        rig.resolver[f"b{index}.example.com"] = [PUBLIC]
        assert rig.gate.query(f"b{index}.example.com", 1)[0] == 0
    assert len(rig.gate.addresses) == 8 and list(rig.gate.addresses)[-1] == "b49.example.com"
    assert set(rig.gate.reasons[(PUBLIC, 443)]) == {f"b{index}.example.com" for index in range(46, 50)}
    assert rig.pins == [(PUBLIC, 443)] and rig.gate.stale() == set()
    rig.gate.query("b3.example.com", 1)  # (an old one again: the newest now)
    assert list(rig.gate.addresses)[-1] == "b3.example.com" and len(rig.gate.addresses) == 8
    rig.state["wildcards"] = []
    assert rig.gate.stale() == {(PUBLIC, 443)}
