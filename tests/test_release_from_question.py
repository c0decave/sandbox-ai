"""A question's right-click menu releases more than its address (user 2026-11-28: "alle ips zu namen freigeben, alle
ips zu domain / subdomain freigeben, freigabe hinzufuegen"): every address of its NAME, its DOMAIN and every name
below it (one level of the name's), or anything else through net allow - and a waiting connection that a release
covers meanwhile goes on instead of timing out. The supervisor's side is the real ApprovalBroker and NameRelease on
the real control server of tests/test_net.py (firewall mocked); the human's side is approvals.answer and its command
line, which run `sandbox-ai net allow` itself (net.main)."""
import importlib.util
import json
from pathlib import Path
import threading
import time

import pytest

import test_net as tn
from test_net import no_login_runtime, sandbox  # noqa: F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("approvals_release_test", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)
rt = tn.rt
RUN = "codex-1234abcd"
ADDRESS = "93.184.216.34"  # a public address the question is about
NAME = "a.cdn.example.org"
OTHER = "93.184.216.50"  # another public address


@pytest.fixture
def host(sandbox, tmp_path, monkeypatch):  # noqa: F811
    """The run of tests/test_net.py with questions: its approvals directory, a broker and NameRelease as its
    supervisor has them (the sandbox's /etc/hosts, the supervisor's wildcards), the host's resolver a stub."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(ap, "net", lambda: tn.net)  # (the net module of the fixture: its runs, its supervisor)
    record = tn.wildcard_sandbox(sandbox)
    approvals = sandbox["run"] / "approvals"
    approvals.mkdir()
    broker = rt.ApprovalBroker(approvals, sandbox["network"], timeout=20, poll=0.02, hosts_file=sandbox["hosts"])
    broker.names = rt.NameRelease(sandbox["network"], hosts_file=sandbox["hosts"], wildcards=lambda: set(rt.WILDCARDS),
                                  resolve=lambda name: [ADDRESS])
    runs = tn.net.running()
    return {**sandbox, "broker": broker, "record": runs[RUN], "runs": runs, "approvals": approvals}


def ask(host, details):
    results = []
    thread = threading.Thread(target=lambda: results.append(host["broker"].ask("connect", details)), daemon=True)
    thread.start()
    return thread, results


def question(host, wait=5.0):
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        found = [json.loads(p.read_text()) for p in host["approvals"].glob("*.json")]
        found = [q for q in found if not (host["approvals"] / f"{q['id']}.done").exists()]
        if found:
            return found[0]
        time.sleep(0.02)
    raise AssertionError("no question")


def details(name=NAME, address=ADDRESS, port=443, protocol="tls"):
    return {"destination": f"{address}:{port}", "address": address, "port": port, "protocol": protocol,
            **({"host": name} if name else {})}


def resolver(name):
    return [ADDRESS]


# --- the levels a domain is offered at ---------------------------------------------------------------------------

@pytest.mark.parametrize("name, levels", [
    ("example.org", ["example.org"]),  # two labels: the domain itself
    ("api.example.org", ["example.org"]),
    ("cdn.api.example.org", ["api.example.org", "example.org"]),
    ("b.cdn.api.example.org", ["cdn.api.example.org", "api.example.org", "example.org"]),
    ("a.b.cdn.example.com", ["b.cdn.example.com", "cdn.example.com", "example.com"]),  # the brief's example
    ("www.example.co.uk", ["example.co.uk"]),  # never co.uk: a registry's public suffix
    ("example.co.uk", ["example.co.uk"]),
    ("co.uk", []),
    ("localhost", []),  # one label
    ("93.184.216.34", []),  # a bare address
    ("xn--bcher-kva.de", ["xn--bcher-kva.de"]),  # an IDN, in the xn-- form DNS has
    ("shop.xn--bcher-kva.de", ["xn--bcher-kva.de"]),
])
def test_the_levels_of_a_name(name, levels):
    assert [level["domain"] for level in ap.domain_levels(name)] == levels
    assert all(level["shared"] is None for level in ap.domain_levels(name))
    assert ap.default_domain(name) == (levels[-1] if levels else None)


def test_a_level_below_a_shared_service_is_marked_and_the_service_itself_is_never_offered():
    levels = ap.domain_levels("x.someone.github.io")
    assert levels == [{"domain": "someone.github.io", "shared": "github.io"}]
    assert ap.domain_levels("github.io") == [] and ap.domain_levels("someone.github.io")[0]["shared"] == "github.io"


def test_the_claimed_name_is_a_host_name_only():
    assert ap.claimed_name({"kind": "connect", "host": "API.Example.org"}) == "api.example.org"
    for host in (None, "93.184.216.34", "not a name", "x" * 300):
        assert ap.claimed_name({"kind": "connect", "host": host}) is None
    assert ap.claimed_name({"kind": "dns", "name": "example.org"}) is None


# --- the name asked about again ----------------------------------------------------------------------------------

def test_a_name_asked_about_again_says_so_and_counts(host):
    """The same name at another address (a CDN's): the question says why it comes again and how to end them."""
    first, _ = ask(host, details(address="93.184.216.1"))
    one = question(host)
    assert "again" not in one and "again" not in ap.describe(one)
    ap.answer(one["id"], "allow", "once", runs=host["runs"], out=lambda line: None)
    first.join(5)
    second, _ = ask(host, details(address="93.184.216.2"))
    two = question(host)
    assert two["again"] == {"name": NAME, "count": 2, "allowed": True}
    assert f"named {NAME} by the agent (not verified); {NAME} again, at another address: release the name to end " \
           "these questions (the 2nd question for this name)" in ap.describe(two)
    ap.answer(two["id"], "deny", "once", runs=host["runs"], out=lambda line: None)
    second.join(5)
    third, _ = ask(host, details(address="93.184.216.3"))
    three = question(host)
    assert three["again"]["count"] == 3 and "the 3rd question for this name" in ap.describe(three)
    listed = [entry for entry in ap.listed(runs=host["runs"]) if entry["id"] == three["id"]][0]
    assert listed["again"]["count"] == 3 and listed["claimed"] == NAME
    assert [level["domain"] for level in listed["domains"]] == ["cdn.example.org", "example.org"]
    ap.answer(three["id"], "deny", "once", runs=host["runs"], out=lambda line: None)
    third.join(5)


@pytest.mark.parametrize("number, said", [(1, "1st"), (2, "2nd"), (3, "3rd"), (4, "4th"), (11, "11th"),
                                          (12, "12th"), (13, "13th"), (21, "21st"), (22, "22nd"), (111, "111th")])
def test_ordinals(number, said):
    assert ap.ordinal(number) == said


# --- the domain from a question ----------------------------------------------------------------------------------

def test_the_domain_for_the_run_is_net_allow_domain_and_the_waiting_connection_goes_on(host):
    thread, results = ask(host, details())
    found = question(host)
    said = []
    reply = ap.answer(found["id"], "allow", "run", runs=host["runs"], out=said.append, domain=True,
                      resolver=lambda name: [OTHER])  # (the domain's own address: another one)
    thread.join(5)
    assert reply["released"] == ["example.org", "*.example.org"] and reply["went_on"]
    assert results[0]["decision"] == "allow" and results[0]["name"] == NAME and results[0]["proof"] == "certificate"
    assert results[0]["reason"] == f"{rt.RELEASED_REASON}: {NAME} (*.example.org)"
    assert tn.net.run_wildcards(host["record"]) == ["*.example.org"]
    assert f"{OTHER} example.org" in host["hosts"].read_text()  # the domain itself pinned, as --allow-domain does
    assert "released example.org and every name below it (Allow for this run)" in said[0]
    assert "its connection went on" in said[0]
    done = json.loads((host["approvals"] / f"{found['id']}.done").read_text())
    assert done["released"] is True and done["decision"] == "allow"
    # What holds now: net show names it, and a revoke takes it back like any net allow.
    status, lines = tn.run_net(["show", "--json"])
    shown = json.loads("\n".join(lines))
    assert shown["from_questions"]["example.org"] == {"question": found["id"], "scope": "run", "domain": "example.org"}
    assert shown["added_wildcards"] == ["*.example.org"]
    status, lines = tn.run_net(["show"])
    assert any("Released from a question" in line for line in lines)
    assert any("example.org and below" in line and found["id"] in line and "this run" in line for line in lines)
    assert tn.run_net(["revoke", "--allow-domain", "example.org"])[0] == 0
    assert tn.net.run_wildcards(host["record"]) == [] and tn.net.held_from_questions(host["record"]) == {}


def test_a_domain_named_must_be_a_level_of_the_name(host):
    thread, _ = ask(host, details())
    found = question(host)
    for domain, reason in (("other.org", "not a domain a.cdn.example.org may be released at (cdn.example.org, "
                                         "example.org)"), ("org", "not a domain"), ("a.cdn.example.org", "not a domain")):
        with pytest.raises(ValueError, match=reason.replace("(", r"\(").replace(")", r"\)")):
            ap.answer(found["id"], "allow", "run", runs=host["runs"], out=lambda line: None, domain=domain)
    reply = ap.answer(found["id"], "allow", "run", runs=host["runs"], out=lambda line: None, resolver=resolver,
                      domain="CDN.example.org")
    assert reply["released"] == ["cdn.example.org", "*.cdn.example.org"]
    thread.join(5)


def test_the_domain_always_goes_into_the_project_file(host, tmp_path):
    path = tn.project_file(tmp_path)
    thread, results = ask(host, details())
    found = question(host)
    said = []
    reply = ap.answer(found["id"], "allow", "always", runs=host["runs"], out=said.append, resolver=resolver,
                      domain=True)
    thread.join(5)
    assert reply["scope"] == "always" and results[0]["decision"] == "allow"
    assert json.loads(path.read_text())["options"] == ["--allow-domain", "example.org"]
    assert "kept in" in said[0]
    assert "*" not in json.dumps(ap.remembered()), "approved.json takes no wildcard"
    # Taken out again for later starts: the release says how, remembered lists it, forget does it (and trusts it).
    project = str((tmp_path / "app").resolve())
    assert f"sandbox-ai approvals forget {project} domain:example.org" in said[0]
    listed = ap.remembered()[project]
    assert listed["kept_domains"] == ["domain:example.org"]
    assert ap.origin_of(listed["details"]["kept_domains:domain:example.org"], "kept_domains").startswith(
        "domain and every name below it, kept in the project file (--allow-domain); added")
    assert ap.forget(project, "domain:example.org")
    assert json.loads(path.read_text())["options"] == [] and "kept_domains" not in ap.remembered().get(project, {})
    launcher = tn.net.launcher()
    import hashlib
    assert launcher.trusted_configs()[str(launcher.config_key(path))] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert not ap.forget(project, "domain:example.org"), "nothing left to forget"


def test_forget_leaves_a_project_file_that_changed_since_it_was_trusted(host, tmp_path):
    path = tn.project_file(tmp_path)
    thread, _ = ask(host, details())
    found = question(host)
    ap.answer(found["id"], "allow", "always", runs=host["runs"], out=lambda line: None, resolver=resolver, domain=True)
    thread.join(5)
    changed = json.loads(path.read_text())
    changed["options"] += ["--allow-host", "evil.example"]  # (the agent wrote into it meanwhile)
    path.write_text(json.dumps(changed))
    project = str((tmp_path / "app").resolve())
    with pytest.raises(ValueError, match="is not what you trusted"):
        ap.forget(project, "domain:example.org")
    assert json.loads(path.read_text()) == changed and ap.remembered()[project]["kept_domains"]
    assert ap.main(["forget", project, "domain:example.org"], out=print) == 1


def test_a_domain_is_never_released_once_and_a_bare_address_has_none(host):
    thread, _ = ask(host, details(name=None))
    bare = question(host)
    with pytest.raises(ValueError, match="names no host name"):
        ap.answer(bare["id"], "allow", "run", runs=host["runs"], out=lambda line: None, domain=True)
    with pytest.raises(ValueError, match="names no host name"):
        ap.answer(bare["id"], "allow", "run", runs=host["runs"], out=lambda line: None, name=True)
    ap.answer(bare["id"], "deny", "once", runs=host["runs"], out=lambda line: None)
    thread.join(5)
    thread, _ = ask(host, details())
    found = question(host)
    with pytest.raises(ValueError, match="released for the run .* or always"):
        ap.answer(found["id"], "allow", "once", runs=host["runs"], out=lambda line: None, domain=True)
    with pytest.raises(ValueError, match="--domain goes with allow"):
        ap.answer(found["id"], "deny", "run", runs=host["runs"], out=lambda line: None, domain=True)
    with pytest.raises(ValueError, match="--name or --domain"):
        ap.answer(found["id"], "allow", "run", runs=host["runs"], out=lambda line: None, domain=True, name=True)
    assert tn.net.run_wildcards(host["record"]) == []
    ap.answer(found["id"], "deny", "once", runs=host["runs"], out=lambda line: None)
    thread.join(5)


def test_a_domain_below_a_shared_service_is_asked_with_its_risk(host):
    thread, _ = ask(host, details(name="x.someone.github.io"))
    found = question(host)
    asked = []
    with pytest.raises(ValueError, match="lies below github.io, a shared service where anyone can rent a name"):
        ap.answer(found["id"], "allow", "run", runs=host["runs"], out=lambda line: None, domain=True,
                  confirm=lambda risk: asked.append(risk) and False)
    assert asked and "github.io" in asked[0] and tn.net.run_wildcards(host["record"]) == []
    reply = ap.answer(found["id"], "allow", "run", runs=host["runs"], out=lambda line: None, resolver=resolver,
                      domain=True, confirm=lambda risk: True)
    assert reply["released"] == ["someone.github.io", "*.someone.github.io"]
    assert tn.net.run_wildcards(host["record"]) == ["*.someone.github.io"]
    assert "*.someone.github.io" in tn.net.confirmed_shared(host["record"])
    thread.join(5)


@pytest.mark.parametrize("mode", ["high", "paranoid"])
def test_the_strict_modes_refuse_the_domain_as_net_allow_does(host, mode):
    path = host["run"] / "run.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "mode": tn.mode_record(mode)}))
    runs = tn.net.running()
    thread, _ = ask(host, details())
    found = question(host)
    with pytest.raises(ValueError, match="widens the security mode|approves at most once"):
        ap.answer(found["id"], "allow", "run", runs=runs, out=lambda line: None, resolver=resolver, domain=True)
    assert tn.net.run_wildcards(host["record"]) == []
    ap.answer(found["id"], "deny", "once", runs=runs, out=lambda line: None)
    thread.join(5)


def test_a_policy_that_approves_for_the_run_keeps_nothing_always(host, monkeypatch):
    monkeypatch.setattr(ap, "policy_scope", lambda: "run")
    thread, _ = ask(host, details())
    found = question(host)
    with pytest.raises(ValueError, match="policy allows answers up to --scope run"):
        ap.answer(found["id"], "allow", "always", runs=host["runs"], out=lambda line: None, domain=True)
    ap.answer(found["id"], "deny", "once", runs=host["runs"], out=lambda line: None)
    thread.join(5)


# --- a name the connection only claims -----------------------------------------------------------------------------

def test_a_name_only_claimed_is_released_and_the_connection_goes_on_where_it_is_proven(host):
    """No offer (the setting ask: no address passes by name): the human releases the name all the same; it is pinned
    with this host's answer, which holds the question's address - the connection goes on by its address."""
    host["broker"].names.setting = "ask"
    thread, results = ask(host, details())
    found = question(host)
    assert "name_offer" not in found
    said = []
    reply = ap.answer(found["id"], "allow", "run", runs=host["runs"], out=said.append, resolver=resolver, name=True)
    thread.join(5)
    assert reply["went_on"] and results[0]["decision"] == "allow"
    assert results[0]["reason"] == f"{rt.RELEASED_REASON}: its address"
    assert f"{ADDRESS} {NAME}" in host["hosts"].read_text()
    assert "is only the agent's word for this connection" in said[0] and "never on the claim alone" in said[0]


def test_a_name_only_claimed_does_not_let_this_connection_pass_where_it_is_not_proven(host):
    host["broker"].names.setting = "ask"
    thread, results = ask(host, details())
    found = question(host)
    said = []
    reply = ap.answer(found["id"], "allow", "run", runs=host["runs"], out=said.append, wait=1.0,
                      resolver=lambda name: ["93.184.216.99"], name=True)
    assert not reply["went_on"] and not results
    assert "the question stays open" in said[0]
    assert not (host["approvals"] / f"{found['id']}.done").exists()
    ap.answer(found["id"], "deny", "once", runs=host["runs"], out=lambda line: None)
    thread.join(5)
    assert results[0]["decision"] == "deny"


def test_a_name_only_claimed_always_is_remembered_as_a_name(host):
    host["broker"].names.setting = "ask"
    thread, _ = ask(host, details())
    found = question(host)
    ap.answer(found["id"], "allow", "always", runs=host["runs"], out=lambda line: None, resolver=resolver, name=True)
    thread.join(5)
    project = next(iter(ap.remembered()))
    assert ap.remembered()[project]["hosts"] == [NAME]
    assert ap.origin_of(ap.remembered()[project]["details"].get(ap.detail_key("hosts", NAME)), "hosts").startswith(
        "name, allowed as a name from a connection question")
    assert ap.forget(project, NAME)


# --- a release made meanwhile -------------------------------------------------------------------------------------

def test_net_allow_meanwhile_lets_the_waiting_connection_go_on(host):
    """Add a release… (or sandbox-ai net allow in a terminal) while the question waits: its connection goes on."""
    thread, results = ask(host, details(name=None, port=8443))
    found = question(host)
    assert tn.run_net(["allow", "--allow-tcp", f"{ADDRESS}:8443"])[0] == 0
    thread.join(5)
    assert results[0]["decision"] == "allow" and results[0]["reason"] == f"{rt.RELEASED_REASON}: its address"
    assert json.loads((host["approvals"] / f"{found['id']}.done").read_text())["released"] is True
    assert not ap.questions(host["runs"]), "listed open no more"


def test_a_domain_released_meanwhile_closes_a_question_nobody_waits_for(host):
    """A question that timed out (its try failed, it stays open): a release that covers it closes it; the request's
    next try passes by the release itself."""
    host["broker"].timeout = 0.3
    thread, results = ask(host, details())
    thread.join(5)
    assert results[0]["reason"].startswith("not answered yet")
    found = [q for q in ap.questions(host["runs"], late=True) if q[2].get("state") == "timeout"][0][2]
    reply = ap.answer(found["id"], "allow", "run", runs=host["runs"], out=lambda line: None,
                      resolver=lambda name: [OTHER], domain=True)
    assert reply["went_on"]
    done = json.loads((host["approvals"] / f"{found['id']}.done").read_text())
    assert done["late"] is True and done["reason"] == f"{rt.RELEASED_REASON}: {NAME}"
    assert not ap.questions(host["runs"], late=True)


# --- the command line ----------------------------------------------------------------------------------------------

def fake_dns(monkeypatch):
    """The command line has no resolver of its own: net allow's lookups (its default, this host's) answered here."""
    main = tn.net.main
    monkeypatch.setattr(tn.net, "main", lambda argv, **options: main(argv, **{"resolver": tn.fake_resolver,
                                                                             **options}))


def test_the_command_line_releases_the_domain(host, monkeypatch, capsys):
    monkeypatch.setattr(ap, "questions", lambda runs=None, answered=False, late=False: [
        (RUN, host["record"], {**found, "state": "open"})] if not answered else [])
    fake_dns(monkeypatch)
    thread, results = ask(host, details())
    found = question(host)
    assert ap.main(["allow", found["id"], "--domain"], out=print) == 0  # default: for the run, the registrable domain
    thread.join(5)
    assert results[0]["decision"] == "allow" and tn.net.run_wildcards(host["record"]) == ["*.example.org"]
    assert "released example.org and every name below it (Allow for this run)" in capsys.readouterr().out
    for argv, said in ((["allow", found["id"], "--domain", "--name"], "--name or --domain, not both"),
                       (["allow", found["id"], "--yes"], "--yes goes with --domain")):
        assert ap.main(argv, out=print) == 1
        assert said in capsys.readouterr().err


def test_the_command_line_releases_a_domain_of_an_answered_question(host, monkeypatch, capsys):
    thread, results = ask(host, details())
    found = question(host)
    ap.answer(found["id"], "deny", "run", runs=host["runs"], out=lambda line: None)
    thread.join(5)
    monkeypatch.setattr(ap, "questions", lambda runs=None, answered=False, late=False: [
        (RUN, host["record"], {**found, "state": "refused",
                               "result": {"decision": "deny", "scope": "run"}})] if answered else [])
    fake_dns(monkeypatch)
    assert ap.main(["allow", found["id"], "--domain", "cdn.example.org"], out=print) == 0
    assert tn.net.run_wildcards(host["record"]) == ["*.cdn.example.org"]
    out = capsys.readouterr().out
    assert "released cdn.example.org and every name below it" in out and "went on" not in out
