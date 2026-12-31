"""A port scan of an address (user 2026-12-21: "ich habe ips ueber allow-net freigegeben TROTZDEM muss ich einzelne
port connections in freigaben freigeben"): the SYN gate asks once per address for the ports that wait (SynWatch: "1024
ports of this address wait: the answer covers them all") - and the answer covered only those ports, so each new batch
of the scan asked again (the same address ~10 times, ~480 IP:PORT allowed one by one). Now the question can be answered
for EVERY port of its address (approvals allow ID --address: net allow RUN --allow-net ADDRESS, always: --keep), and an
address the run opened with --allow-net - at the start or during the run - asks about none of its ports, for the agent
and for ARTEX's container alike (one pod: one firewall, one allow-list, one broker). The supervisor's side is the real
ApprovalBroker, RuntimeNetwork and SynWatch on the control server of tests/test_net.py (firewall mocked); the human's
side approvals.answer and its command line, which run `sandbox-ai net allow` itself."""
import importlib.util
import json
from pathlib import Path
import threading
import time

import pytest

import test_net as tn
from test_net import no_login_runtime, sandbox  # noqa: F401  (fixtures)
from test_release_from_question import host, question  # noqa: F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("approvals_allow_net_scan", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)
rt = tn.rt
RUN = "codex-1234abcd"
ADDRESS = "93.184.216.34"
AGENT_UID, ARTEX_UID = 1001, 1000


class Who:
    """The pod's sockets as /proc/net/tcp shows them (one network namespace: the agent's and ARTEX's container's)."""

    def __init__(self, sockets):
        self.sockets_now = sockets  # [(address, port, uid)]

    def sockets(self, **_):  # (the filters of Attribution.sockets: this fake holds what is asked for)
        return [{"protocol": "tcp", "remote": (address, port), "state": "SYN_SENT", "local": ("10.0.2.100", 40000 + n),
                 "uid": uid, "inode": n} for n, (address, port, uid) in enumerate(self.sockets_now, 1)]

    def by_remote(self, protocol, address, port):
        return {}


def scan(address, ports, uid=AGENT_UID):
    return [(address, port, uid) for port in ports]


def files(directory):
    return sorted(p for p in Path(directory).glob("*.json"))


def open_questions(directory):
    return [json.loads(p.read_text()) for p in files(directory) if not p.with_suffix(".done").exists()]


def wait_for(condition, seconds=5.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return condition()


# --- an address the run opened asks about none of its ports ------------------------------------------------------

@pytest.fixture
def pod(tmp_path):
    """The supervisor's side of a run with the SYN gate: the run's RuntimeNetwork (ADDRESS open for its released name on
    443 only, as in the user's run) and its broker."""
    applied = []
    network = rt.RuntimeNetwork({"https": [f"{ADDRESS}/32"], "nets": [], "tcp": [], "loopback": []},
                                tmp_path / "allow.json", applied.append)
    network.gated = True
    broker = rt.ApprovalBroker(tmp_path / "approvals", network, timeout=30, poll=0.02)
    return {"network": network, "broker": broker, "approvals": tmp_path / "approvals"}


@pytest.mark.parametrize("uid", [AGENT_UID, ARTEX_UID], ids=["agent", "artex"])
def test_a_net_allowed_during_the_run_asks_about_no_port_of_it_and_closes_the_open_question(pod, uid):
    who = Who(scan(ADDRESS, range(1, 1025), uid))
    watch = rt.SynWatch(pod["network"], pod["broker"], who)
    watch.look()
    asked = open_questions(pod["approvals"])
    assert len(asked) == 1 and asked[0]["port"] == 1 and len(asked[0]["ports"]) == 1023  # (443: open by name)
    pod["network"].change({"op": "allow", "nets": [ADDRESS]})  # sandbox-ai net allow RUN --allow-net ADDRESS
    assert wait_for(lambda: not open_questions(pod["approvals"])), "the open question is covered, closed"
    who.sockets_now = scan(ADDRESS, range(1025, 3000), uid)  # the scan's next batches
    watch.look()
    watch.look()
    assert len(files(pod["approvals"])) == 1, "no port of the address is asked about any more"
    assert pod["network"].shown()["tcp"] == [], "nothing allowed one port at a time"
    allow = json.loads((Path(pod["approvals"]).parent / "allow.json").read_text())
    assert rt.allowed_destination(allow, ADDRESS, 2999) and rt.allowed_destination(allow, ADDRESS, 22)


@pytest.mark.parametrize("start", [True, False], ids=["at-the-start", "during-the-run"])
def test_the_agent_and_artex_get_the_same_verdict_for_every_kind_of_allowance(tmp_path, start):
    """ARTEX's container is in the run's pod: its connections meet the run's own rules - the same question, or none,
    as the agent's to the same destination (user 2026-12-21: "warum hat der container andere regeln als der agent?")."""
    allowances = {"nets": ["198.51.100.0/24"], "tcp": [["203.0.113.7", 8080]], "https": ["192.0.2.10/32"]}
    targets = [("198.51.100.9", 22), ("198.51.100.9", 31337), ("203.0.113.7", 8080), ("203.0.113.7", 8081),
               ("192.0.2.10", 443), ("192.0.2.10", 80), ("192.0.2.99", 443)]
    verdicts = {}
    for uid in (AGENT_UID, ARTEX_UID):
        base = {"nets": [], "https": [], "tcp": [], "loopback": []}
        if start:
            base.update({key: list(value) for key, value in allowances.items()})
        directory = tmp_path / str(uid)
        directory.mkdir()
        network = rt.RuntimeNetwork(base, directory / "allow.json", lambda script: None)
        network.gated = True
        if not start:
            network.change({"op": "allow", **allowances})
        broker = rt.ApprovalBroker(directory / "approvals", network, timeout=30, poll=0.02)
        rt.SynWatch(network, broker, Who([(a, p, uid) for a, p in targets])).look()
        asked = {(q["address"], port) for q in open_questions(directory / "approvals") for port in q.get("ports") or
                 [q["port"]]}
        verdicts[uid] = {target: ("asked" if target in asked else "open" if network.allows(*target) else "?")
                         for target in targets}
    assert verdicts[AGENT_UID] == verdicts[ARTEX_UID]
    assert verdicts[AGENT_UID] == {("198.51.100.9", 22): "open", ("198.51.100.9", 31337): "open",
                                   ("203.0.113.7", 8080): "open", ("203.0.113.7", 8081): "asked",
                                   ("192.0.2.10", 443): "open", ("192.0.2.10", 80): "asked",
                                   ("192.0.2.99", 443): "asked"}


def test_an_answer_for_the_run_is_the_runs_for_artex_too(pod):
    """The broker keeps the human's answer by the destination, not by who asked: ARTEX's connection to a destination
    the agent's question got "allow for the run" is not asked again, and the other way round."""
    who = Who(scan("192.0.2.77", [8443], AGENT_UID))
    watch = rt.SynWatch(pod["network"], pod["broker"], who)
    watch.look()
    found = open_questions(pod["approvals"])[0]
    (pod["approvals"] / f"{found['id']}.answer").write_text(json.dumps({"decision": "allow", "scope": "run"}))
    assert wait_for(lambda: pod["network"].allows("192.0.2.77", 8443))
    who.sockets_now = scan("192.0.2.77", [8443], ARTEX_UID)
    watch.look()
    assert len(files(pod["approvals"])) == 1


# --- the scan's question answered for every port of its address -------------------------------------------------

def scan_question(host, ports=(1, 2, 3), address=ADDRESS):
    """A question of the SYN gate (SynWatch: wait=False) for PORTS of ADDRESS that wait."""
    details = {"destination": f"{address}:{ports[0]}", "address": address, "port": ports[0], "protocol": "tcp",
               **({"ports": list(ports)} if len(ports) > 1 else {})}
    assert host["broker"].ask("connect", details, wait=False) is None
    return question(host)


def test_every_port_of_the_address_for_the_run_is_net_allow_net_and_the_scan_asks_no_more(host):
    found = scan_question(host)
    said = []
    reply = ap.answer(found["id"], "allow", "run", runs=host["runs"], out=said.append, address=True)
    assert reply["released"] == [ADDRESS] and reply["scope"] == "run" and reply["went_on"]
    done = json.loads((host["approvals"] / f"{found['id']}.done").read_text())
    assert done["decision"] == "allow" and done["released"] is True
    network = host["network"]
    assert network.allows(ADDRESS, 4) and network.allows(ADDRESS, 65535), "every port, also those that come later"
    assert network.shown()["nets"] == [f"{ADDRESS}/32"] and network.shown()["tcp"] == []
    assert f"released {ADDRESS}, every port (Allow for this run)" in said[0]
    status, lines = tn.run_net(["show", "--json"])
    assert json.loads("\n".join(lines))["all_ports"] == [ADDRESS]
    assert not ap.questions(host["runs"], late=True), "listed open no more"


def test_every_port_of_the_address_always_goes_into_the_project_file(host, tmp_path):
    path = tn.project_file(tmp_path)
    found = scan_question(host)
    said = []
    reply = ap.answer(found["id"], "allow", "always", runs=host["runs"], out=said.append, address=True)
    assert reply["scope"] == "always" and host["network"].allows(ADDRESS, 31337)
    assert json.loads(path.read_text())["options"] == ["--allow", ADDRESS]  # (--allow: --allow-net's older name)
    assert "kept in" in said[0]


def test_every_port_is_never_once_and_only_of_a_connection_question(host):
    found = scan_question(host)
    with pytest.raises(ValueError, match="every port of an address is allowed for the run"):
        ap.answer(found["id"], "allow", "once", runs=host["runs"], out=lambda line: None, address=True)
    with pytest.raises(ValueError, match="--address goes with allow"):
        ap.answer(found["id"], "deny", "run", runs=host["runs"], out=lambda line: None, address=True)
    with pytest.raises(ValueError, match="not both"):
        ap.answer(found["id"], "allow", "run", runs=host["runs"], out=lambda line: None, address=True, name=True)
    assert open_questions(host["approvals"]), "nothing was answered"


@pytest.mark.parametrize("mode", ["high", "paranoid"])
def test_the_strict_modes_refuse_every_port_as_net_allow_net_does(host, mode):
    path = host["run"] / "run.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "mode": tn.mode_record(mode)}))
    found = scan_question(host)
    with pytest.raises(ValueError, match="widens the security mode|approves at most once"):
        ap.answer(found["id"], "allow", "run", runs=tn.net.running(), out=lambda line: None, address=True)
    assert not host["network"].allows(ADDRESS, 4)


def test_the_command_line_allows_every_port_of_the_address(host, monkeypatch, capsys):
    found = scan_question(host)
    monkeypatch.setattr(ap, "questions", lambda runs=None, answered=False, late=False: [
        (RUN, host["record"], {**found, "state": "open"})] if not answered else [])
    assert ap.main(["allow", found["id"], "--address"], out=print) == 0  # default: for the run
    assert host["network"].allows(ADDRESS, 9999)
    assert f"released {ADDRESS}, every port (Allow for this run)" in capsys.readouterr().out
    assert ap.main(["allow", found["id"], "--address", "--domain"], out=print) == 1
    assert "not both" in capsys.readouterr().err


# --- a name on an address the run opened: asked once for the address, not once per port -----------------------------

def name_question(port, name="app.example.test", address="198.51.100.9"):
    """The proxy's name_gate question (kind "name") for a TLS connection to ADDRESS:PORT that asks for NAME."""
    return {"destination": f"{address}:{port}", "address": address, "port": port, "name": name, "protocol": "tls"}


def test_a_name_allowed_for_the_run_on_an_opened_net_is_not_asked_again_on_its_other_ports(tmp_path):
    """A scan of an address the run opened (--allow-net, at the start or during the run) with a TLS or HTTP probe on
    each port (nmap -sV, httpx) sends the target's name on every port: the proxy's name gate asked about that name once
    PER PORT - "run" covered the name at ADDRESS:PORT only. Now an answer covers the name at the address, every port;
    another name there is still asked about (one address serves many sites)."""
    network = rt.RuntimeNetwork({"nets": ["198.51.100.0/24"], "https": [], "tcp": [], "loopback": []}, None,
                                lambda *_: None)
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=10, poll=0.02)
    answers = {}
    first = threading.Thread(target=lambda: answers.update(first=broker.ask("name", name_question(8443))), daemon=True)
    first.start()
    assert wait_for(lambda: open_questions(tmp_path / "q"))
    ident = open_questions(tmp_path / "q")[0]["id"]
    (tmp_path / "q" / f"{ident}.answer").write_text(json.dumps({"decision": "allow", "scope": "run"}))
    first.join(10)
    assert answers["first"]["decision"] == "allow"
    for port in (22, 80, 9443, 31337):  # the scan's next ports: the same name at the same address
        got = broker.ask("name", name_question(port), wait=False)
        assert isinstance(got, dict) and got.get("decision") == "allow", (port, got)
    assert len(files(tmp_path / "q")) == 1, "no port of the address asked about the name again"
    other = broker.ask("name", name_question(8443, name="other.example.test"), wait=False)
    assert not (isinstance(other, dict) and other.get("decision") == "allow"), "another name is still asked about"
    assert len(files(tmp_path / "q")) == 2


# --- the agent, ARTEX and the session's MCP servers: one run, the same verdicts -------------------------------------

def mcp_session_module():
    spec = importlib.util.spec_from_file_location("mcp_egress_allow_net_scan", ROOT / "sandbox/mcp_egress.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.session_module()


@pytest.fixture
def supervisor(tmp_path, monkeypatch):
    """A run's supervisor (the real control_server thread on its control socket) whose start opened START, and
    `sandbox-ai net` asking it (as the MCP gate's session "show" does: net.ask)."""
    import shutil
    import tempfile
    short = Path(tempfile.mkdtemp(prefix="anet-", dir="/tmp"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(short))
    monkeypatch.setattr(rt, "WILDCARDS", set())
    stops = []

    def start(base, name):
        directory = short / name
        directory.mkdir()
        (directory / "run.json").write_text(json.dumps({"run": name, "allow_wildcards": []}))
        network = rt.RuntimeNetwork({"nets": [], "https": [], "tcp": [], "loopback": [], **base},
                                    tmp_path / f"{name}.json", lambda script: None)
        network.gated = True
        stop = threading.Event()
        stops.append(stop)
        threading.Thread(target=rt.control_server, args=(directory / "control.sock", network, stop), daemon=True).start()
        assert wait_for(lambda: (directory / "control.sock").exists())
        return network, directory
    yield start
    for stop in stops:
        stop.set()
    shutil.rmtree(short, ignore_errors=True)


ALLOWANCES = {"nets": ["198.51.100.0/24"], "tcp": [["203.0.113.7", 8080]], "https": ["192.0.2.10/32"]}
TARGETS = [("198.51.100.9", 22), ("198.51.100.9", 31337), ("198.51.100.200", 443), ("203.0.113.7", 8080),
           ("203.0.113.7", 8081), ("192.0.2.10", 443), ("192.0.2.10", 80), ("192.0.2.99", 443)]


@pytest.mark.parametrize("start", [True, False], ids=["at-the-start", "during-the-run"])
def test_the_agent_artex_and_the_sessions_mcp_servers_get_the_same_verdict(supervisor, tmp_path, start):
    """User rule 2026-12-21: what runs beside the agent (ARTEX's container, the session's MCP servers) follows the
    agent's rules by default. An address and network the run opened - by its start (--allow-net, --allow-tcp) or during
    it (net allow) - is open to the session's MCP servers as to the agent; the gate of a session MCP server read only
    what was allowed DURING the run (the supervisor's "show"), so the start's --allow-net asked it about every IP:PORT."""
    sm = mcp_session_module()
    network, directory = supervisor({key: list(value) for key, value in ALLOWANCES.items()} if start else {},
                                    "run")
    if not start:
        status = tn.net.ask(directory, {"op": "allow", **ALLOWANCES}, timeout=5)
        assert status.get("ok"), status
    agent = {target: network.allows(*target) for target in TARGETS}
    # (ARTEX: the same pod - its SYN waits in the same gate: SynWatch asks about what the network does not allow)
    asked = set()
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=30, poll=0.02)
    rt.SynWatch(network, broker, Who([(a, p, ARTEX_UID) for a, p in TARGETS])).look()
    for q in open_questions(tmp_path / "q"):
        asked.update((q["address"], port) for port in q.get("ports") or [q["port"]])
    artex = {target: target not in asked for target in TARGETS}
    policy = sm.Policy(sm.session_reader({"directory": str(directory), "run": "run",
                                          "show": lambda: tn.net.ask(directory, {"op": "show"}, timeout=5)}))
    # (an address of a released name on 443 is open to the server for that name: Policy.allows_address(https=True))
    mcp = {target: policy.allows_address(*target) for target in TARGETS}
    assert agent == {("198.51.100.9", 22): True, ("198.51.100.9", 31337): True, ("198.51.100.200", 443): True,
                     ("203.0.113.7", 8080): True, ("203.0.113.7", 8081): False, ("192.0.2.10", 443): True,
                     ("192.0.2.10", 80): False, ("192.0.2.99", 443): False}
    assert artex == agent
    assert mcp == agent
