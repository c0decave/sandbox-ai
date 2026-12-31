"""--allow-domain (a host wildcard, --allow-host '*.DOMAIN') together with real DNS (--dns, --nameserver, the profile
dns). The agent's programs then never ask the sandbox's DNS stub, which opens a name below a wildcard as it answers
its lookup. Since the rule "an address is released because its name is" (docs/design/address-by-name.md) the
connection proxy opens such a name's address as the connection proves the name - so the combination works where that
rule holds and is refused (with what to do instead) where it does not.

What works and what not, each case through the real proxy and the real supervisor's side (the fakes of
tests/test_address_by_name.py: real TLS, a fake upstream, a resolver stub for this host's lookups): a name below the
wildcard is never pinned here (/etc/hosts has no line for it: the stub was never asked)."""
import json
import os
from pathlib import Path
import shutil
import ssl

import pytest

import test_address_by_name as tb
from test_address_by_name import pki, stop_what_tests_left  # noqa: F401  (fixtures)
import test_feature_matrix as fm
import test_net as tn
from test_net import no_login_runtime, sandbox  # noqa: F401  (fixtures)

s, net, rt = fm.s, tn.net, tb.rt
NAME, PUBLIC, FAR = tb.NAME, tb.PUBLIC, tb.FAR  # cdn.example.com, below the wildcard *.example.com
DOMAIN = "example.com"
needs_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")


def below(tmp_path, pki, upstream=None, **options):  # noqa: F811
    """A run with --allow-domain example.com and real DNS: the wildcard, nothing pinned for the names below it."""
    options.setdefault("resolve", lambda name: [PUBLIC])
    return tb.Run(tmp_path, pki, upstream if upstream is not None else tb.serve(pki["servers"][NAME]),
                  hosts=f"{tb.PINNED} {DOMAIN}\n", wildcards={DOMAIN}, **options)


def asker(asked):
    return lambda kind, details: asked.append(details) or {"decision": "deny", "scope": "once", "reason": "answered"}


# --- what works: HTTPS on port 443 -----------------------------------------------------------------------------------

@needs_openssl
def test_https_the_proxy_opens_passes_by_the_domain_allow(tmp_path, pki):  # noqa: F811
    """The agent's own DNS gave PUBLIC: the name lies below the allowed domain, which wins at any address (the user's
    decision 2026-12-24, tests/test_domain_allow_wins.py) - checked "domain", this host's lookup is not needed."""
    run = below(tmp_path, pki)
    assert tb.https(run.port, pki["ca"], tb.get()).startswith(b"HTTP/1.1 200")
    assert run.record("http")["by_name"] == {"name": NAME, "proof": "certificate", "released": "*.example.com",
                                             "checked": "domain"}
    assert run.allow()["by_name"] == [[PUBLIC, 443, [NAME]]]


@needs_openssl
def test_https_next_to_what_this_hosts_lookup_gives_passes_by_the_domain_too(tmp_path, pki):  # noqa: F811
    """Another resolver (the real DNS the agent asks) gave a neighbouring address of the same CDN: the domain wins."""
    run = below(tmp_path, pki, destination=(FAR, 443), resolve=lambda name: ["151.101.1.9"])
    assert tb.https(run.port, pki["ca"], tb.get()).startswith(b"HTTP/1.1 200")
    assert run.record("http")["by_name"]["checked"] == "domain"


@needs_openssl
def test_https_far_from_what_this_host_resolves_passes_by_the_domain_unasked(tmp_path, pki):  # noqa: F811
    """Before the user's decision of 2026-12-24 an address far from what this host resolves was asked about; now the
    domain allow wins there too (a certificate that does not prove the name is logged: test_domain_allow_wins.py)."""
    asked = []
    run = below(tmp_path, pki, destination=(FAR, 443), resolve=lambda name: [PUBLIC], asker=asker(asked))
    assert tb.https(run.port, pki["ca"], tb.get()).startswith(b"HTTP/1.1 200")
    assert asked == [] and run.record("http")["by_name"]["checked"] == "domain"


@needs_openssl
@pytest.mark.parametrize("pattern", [NAME, "*.example.com"])
def test_no_inspect_below_the_domain_passes_by_the_domain_allow(tmp_path, pki, pattern):  # noqa: F811
    """--no-inspect: the proxy never sees the server's certificate - the name is the TLS server name (SNI) the agent
    sent, unproven ("proof": "resolver" names what could prove it). The domain allow wins: checked "domain"."""
    run = below(tmp_path, pki, no_inspect=[pattern])
    assert tb.https(run.port, pki["upstream_ca"], tb.get()).startswith(b"HTTP/1.1 200")
    assert run.record("tls-passthrough")["by_name"] == {"name": NAME, "proof": "resolver",
                                                        "released": "*.example.com", "checked": "domain"}


@needs_openssl
def test_no_inspect_below_the_domain_passes_at_any_address_on_the_server_name_alone(tmp_path, pki):  # noqa: F811
    """What "the domain wins at any address" means with --no-inspect (stated here, reported to the user 2026-12-24):
    the proxy sees no certificate, so nothing proves the name - a connection whose TLS server name (SNI) CLAIMS a name
    below the allowed domain is relayed, unopened, to whatever address the agent connected to, even one this host's
    lookup says is not that name's (it used to be refused). The claim alone opens the way: whoever controls the agent
    reaches any server on port 443 by sending such a name."""
    run = below(tmp_path, pki, no_inspect=[NAME], resolve=lambda name: ["93.184.216.99"])
    assert tb.https(run.port, pki["upstream_ca"], tb.get()).startswith(b"HTTP/1.1 200")
    assert run.record("tls-passthrough")["by_name"]["checked"] == "domain"


@needs_openssl
@pytest.mark.parametrize("mode", ["lax", "low", "medium"])
def test_each_mode_that_takes_the_options_takes_it(tmp_path, pki, mode):  # noqa: F811
    run = below(tmp_path, pki, mode={"name": mode})
    assert tb.https(run.port, pki["ca"], tb.get()).startswith(b"HTTP/1.1 200")


# --- what is asked about: plain HTTP, other ports, the setting ask, no lookup of this host --------------------------

@needs_openssl
def test_plain_http_on_port_80_is_never_by_name(tmp_path, pki):  # noqa: F811
    asked = []
    run = below(tmp_path, pki, upstream=tb.serve(), destination=(PUBLIC, 80), asker=asker(asked))
    tb.plain(run.port, tb.get())
    assert asked and asked[0]["port"] == 80
    assert "released for port 443 only" in run.record("denied")["by_name_refused"]["why"]


@needs_openssl
def test_another_port_is_never_by_name(tmp_path, pki):  # noqa: F811
    asked = []
    run = below(tmp_path, pki, destination=(PUBLIC, 8443), asker=asker(asked))
    with pytest.raises((ssl.SSLError, OSError)):
        tb.https(run.port, pki["ca"], tb.get())
    assert asked and asked[0]["port"] == 8443
    assert "released for port 443 only" in run.record("denied")["by_name_refused"]["why"]


@needs_openssl
def test_address_by_name_ask_asks_about_every_address(tmp_path, pki):  # noqa: F811
    asked = []
    run = below(tmp_path, pki, setting="ask", asker=asker(asked))
    with pytest.raises((ssl.SSLError, OSError)):
        tb.https(run.port, pki["ca"], tb.get())
    assert asked and asked[0]["address"] == PUBLIC and not run.allow().get("by_name")


@needs_openssl
def test_without_this_hosts_lookup_the_domain_allow_still_opens_below_it(tmp_path, pki):  # noqa: F811
    """--ask off: no launcher watches the run, so this host is never asked (it used to open nothing below the
    wildcard then); the domain allow needs no lookup. (The start refuses a wildcard with --ask off anyway.)"""
    run = tb.Run(tmp_path, pki, tb.serve(pki["servers"][NAME]), hosts="", wildcards={DOMAIN})
    assert tb.https(run.port, pki["ca"], tb.get()).startswith(b"HTTP/1.1 200")
    assert run.record("http")["by_name"]["checked"] == "domain"


def test_a_mode_that_narrowed_the_run_releases_no_name_below_a_wildcard(tmp_path):
    """`sandbox-ai mode high` during the run: the wildcard's names count no more (the strict modes refuse --dns and
    --allow-domain at the start)."""
    network = rt.RuntimeNetwork({}, tmp_path / "allow.json", lambda rules: None)
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n")
    names = rt.NameRelease(network, hosts_file=hosts, wildcards=lambda: {DOMAIN}, resolve=lambda name: [PUBLIC])
    assert names.released(NAME) == "*.example.com"
    network.mode_base = {"https": []}
    assert names.released(NAME) is None
    assert names.decide({"address": PUBLIC, "port": 443, "name": NAME, "protocol": "tls"})["pass"] is False


# --- behind a VPN or Tor: this host's lookup goes through the run's tunnel -------------------------------------------

def test_the_lookup_that_proves_a_name_goes_through_the_runs_vpn(tmp_path, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("approvals_domain_dns", fm.ROOT / "sandbox/approvals.py")
    ap = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ap)
    directory = tmp_path / "approvals"
    directory.mkdir()
    record = {"run": "claude-1", "directory": str(tmp_path), "vpn_container": "claude-1-vpn"}
    tunnel = []

    class Net:
        @staticmethod
        def vpn_resolver(run):
            assert run is record
            return lambda name: tunnel.append(name) or ["198.51.100.7"]
    monkeypatch.setattr(ap, "net", lambda: Net)
    monkeypatch.setattr(ap, "resolve", lambda name: pytest.fail("looked up past the VPN"))
    (directory / "1-2-3.lookup").write_text(json.dumps({"id": "1-2-3", "name": NAME}))
    assert ap.answer_lookup(directory / "1-2-3.lookup", record) == ["198.51.100.7"] and tunnel == [NAME]


# --- the start: allowed with address_by_name verified, refused (with its ways out) otherwise -------------------------

def parsed(*options):
    return s.parse_args(["claude", "--no-config", *options])


@pytest.mark.parametrize("dns", [["--dns"], ["--nameserver", "9.9.9.9"], ["--profile", "dns"]])
def test_the_start_takes_a_domain_with_real_dns_and_says_what_holds(dns, capsys):
    s.validate(parsed("--allow-domain", "glama.ai", *dns))
    err = capsys.readouterr().err
    assert err.count("note:") == 1
    assert ("note: with real DNS (" + (dns[0] if dns[0] != "--profile" else "--profile dns") + ") the names below "
            "glama.ai are opened as their connection proves them (HTTPS on port 443") in err
    assert "other ports and plain HTTP are asked about" in err
    s.validate(parsed("--allow-domain", "glama.ai"))  # (without real DNS: nothing to say)
    assert "note:" not in capsys.readouterr().err


def test_address_by_name_ask_refuses_it_in_plain_words_with_every_way_out():
    with pytest.raises(ValueError) as caught:
        s.validate(parsed("--allow-domain", "glama.ai", "--dns", "--address-by-name", "ask"))
    text = str(caught.value)
    assert text.startswith("--allow-domain glama.ai cannot be combined with --dns while address_by_name is ask: "
                           "with real DNS the sandbox's own resolver is not asked, so nothing would open the "
                           "addresses of names below glama.ai")
    assert "Either drop --dns, or name the hosts one by one (--allow-host api.glama.ai), or set --address-by-name " \
           "verified" in text
    assert text.endswith("(a name's address then opens when its connection proves the name)")  # (no origin known)
    ways = {item["id"]: item for item in caught.value.fixes}
    assert set(ways) == {"option:without-real-dns", "option:address-by-name-verified", "option:hosts-by-name"}
    assert ways["option:without-real-dns"]["verdict"] == "manual"  # (where --dns came from is not known here)
    assert ways["option:address-by-name-verified"]["options"] == {"add": ["--address-by-name", "verified"],
                                                                 "remove": ["--address-by-name"]}
    assert ways["option:hosts-by-name"]["verdict"] == "manual"
    assert len({item["choice"] for item in ways.values()}) == 1  # one question, three answers


def test_a_wildcard_given_as_such_is_named_so():
    with pytest.raises(ValueError, match=r"^--allow-host \*\.glama\.ai cannot be combined with --nameserver"):
        s.validate(parsed("--allow-host", "*.glama.ai", "--nameserver", "9.9.9.9", "--address-by-name", "ask"))


def test_the_neighbouring_refusals_say_the_problem_and_the_ways_out():
    with pytest.raises(ValueError) as caught:
        s.validate(parsed("--allow-domain", "glama.ai", "--ask", "off"))
    assert str(caught.value).startswith("--allow-domain glama.ai needs the sandbox's questions (not with --ask off)")
    assert "Either drop --ask off, or name the hosts one by one (--allow-host api.glama.ai)" in str(caught.value)
    with pytest.raises(ValueError) as caught:
        s.validate(parsed("--allow-domain", "glama.ai", "--no-proxy"))
    assert str(caught.value).startswith("--allow-domain glama.ai cannot be combined with --no-proxy")
    assert "Either drop --no-proxy, or name the hosts one by one" in str(caught.value)
    # Every destination open: nothing to refuse.
    s.validate(parsed("--allow-domain", "glama.ai", "--dns", "--address-by-name", "ask", "--egress-all-allow"))


@pytest.mark.parametrize("mode", ["high", "paranoid"])
def test_the_strict_modes_refuse_the_options_themselves(mode, tmp_path, monkeypatch, capsys):
    m = fm.make_matrix("claude", "podman", tmp_path, monkeypatch, capsys)
    m.refused("--mode", mode, "--allow-domain", "glama.ai", "--dns", match="--allow-domain glama.ai")


# --- end to end: the launcher's start, its dry run and its fix plan ---------------------------------------------------

@pytest.fixture
def m(tmp_path, monkeypatch, capsys):
    return fm.make_matrix("claude", "podman", tmp_path, monkeypatch, capsys)


def test_a_start_with_both_runs_with_the_wildcard_and_says_it_once(m):
    run = m.run("--allow-domain", "glama.ai", "--dns")
    assert run.config["wildcards"] == ["*.glama.ai"] and run.config["address_by_name"] == "follow"
    assert run.err.count("names below glama.ai are opened as their connection proves them") == 1


def test_the_dry_run_names_the_ways_out_for_the_app(m):
    with pytest.raises(ValueError, match="cannot be combined with --dns"):
        s.launch(m.argv("--allow-domain", "glama.ai", "--dns", "--address-by-name", "ask", "--dry-run"))
    said = json.loads(m.capsys.readouterr().out.strip().splitlines()[-1])
    assert said["refused"].startswith("--allow-domain glama.ai cannot be combined with --dns")
    ways = {item["id"]: item for item in said["fixes"]}
    assert ways["option:without-real-dns"]["verdict"] == "offered"
    assert ways["option:without-real-dns"]["options"] == {"add": [], "remove": ["--nameserver"], "flags": ["--dns"]}
    assert "--dns" not in ways["option:without-real-dns"]["start"].split()
    assert ways["option:address-by-name-verified"]["start"].endswith("--address-by-name verified")
    assert "--dry-run" not in ways["option:address-by-name-verified"]["start"]
    assert ways["option:hosts-by-name"]["verdict"] == "manual"


def test_the_fix_plan_carries_them_too(m):
    assert s.launch(m.argv("--allow-domain", "glama.ai", "--nameserver", "9.9.9.9", "--address-by-name", "ask",
                           "--fix-plan")) == 0
    plan = json.loads(m.capsys.readouterr().out)
    ways = {item["id"]: item for item in plan["fixes"]}
    assert "--nameserver" not in ways["option:without-real-dns"]["start"]
    assert {"option:without-real-dns", "option:address-by-name-verified", "option:hosts-by-name"} <= set(ways)


def test_the_refusal_names_where_the_domain_and_the_dns_came_from(m):
    m.project_file({"options": ["--allow-domain", "glama.ai", "--address-by-name", "ask"]})
    with pytest.raises(ValueError) as caught:
        m.run("--dns")
    text = str(caught.value)
    assert "--allow-domain glama.ai: the project file " in text and "--dns: the start's options" in text
    assert "address_by_name ask: the project file" in text


def test_a_wildcard_is_never_approved_always_so_only_options_and_the_project_file_give_one(m):
    """approved.json keeps host names only (approvals.approved_for: no wildcard): a domain a start refuses came from its
    options (a command line, the Board, a session's saved options) or its project file (net allow --keep)."""
    approved = Path(os.environ["HOME"]) / ".config/sandbox-ai/approved.json"
    approved.parent.mkdir(parents=True, exist_ok=True)
    approved.write_text(json.dumps({str(m.work.resolve()): {"hosts": ["*.glama.ai", "api.glama.ai"], "tcp": []}}))
    approved.chmod(0o600)
    assert s.load_approvals_module().approved_for(m.work)["hosts"] == ["api.glama.ai"]


def test_a_sessions_options_are_named_so():
    a = parsed("--allow-domain", "glama.ai", "--dns", "--address-by-name", "ask")
    a.start_tokens, a.session = ["claude", "--allow-domain", "glama.ai", "--dns", "--address-by-name", "ask"], "work"
    with pytest.raises(ValueError) as caught:
        s.validate(a)
    assert str(caught.value).endswith("(--allow-domain glama.ai: the options of the session work; --dns: the options "
                                      "of the session work; address_by_name ask: the options of the session work)")
    ways = {item["id"]: item for item in caught.value.fixes}
    assert ways["option:without-real-dns"]["options"] == {"add": [], "remove": ["--nameserver"], "flags": ["--dns"]}


def test_your_default_ask_is_named_so(m):
    defaults = Path(os.environ["HOME"]) / ".config/sandbox-ai/defaults.json"
    defaults.parent.mkdir(parents=True, exist_ok=True)
    defaults.write_text(json.dumps({"version": 1, "address_by_name": "ask"}))
    with pytest.raises(ValueError, match=r"address_by_name ask: your defaults \(sandbox-ai defaults\)"):
        m.run("--allow-domain", "glama.ai", "--dns")


# --- during the run: sandbox-ai net allow keeps to the start's rule ---------------------------------------------------

def real_dns_run(sandbox, **config):  # noqa: F811
    record = tn.wildcard_sandbox(sandbox)
    session = Path(record["session_dir"])
    (session / "config.json").write_text(json.dumps({"ask": True, **config}))
    (session / "resolv.conf").write_text("nameserver 1.1.1.1\n")
    return record


def test_net_allow_adds_a_domain_to_a_run_with_real_dns_and_address_by_name_verified(sandbox):  # noqa: F811
    real_dns_run(sandbox, address_by_name="verified")
    status, lines = tn.run_net(["allow", "--allow-domain", "glama.ai"])
    assert status == 0, lines
    assert any("each name below them is opened as its connection proves it (real DNS: HTTPS on port 443" in line
               for line in lines)


@pytest.mark.parametrize("config", [{"address_by_name": "ask"}, {}])
def test_net_allow_refuses_it_where_nothing_would_open_the_names(sandbox, capsys, config):  # noqa: F811
    real_dns_run(sandbox, **config)
    assert tn.run_net(["allow", "--allow-domain", "glama.ai"])[0] == 1
    err = capsys.readouterr().err
    assert "started with real DNS (--dns or --nameserver) and address_by_name ask" in err
    # (the restart that gives it is offered - dead-end R06: restart_refusal; naming the hosts stays the other way)
    assert "a restart with --address-by-name verified (or name the hosts one by one)" in err


def test_a_way_to_start_takes_out_a_flag_alone_and_an_option_with_its_value():
    """fixes.start_options: "flags" take no value with them (--dns), "remove" each its value (--nameserver IP)."""
    way = s.FIXES.fix("option", "without-real-dns", "x", "start without real DNS",
                      options={"remove": ["--nameserver"], "flags": ["--dns"]})
    argv = ["claude", "--dns", "--workspace", "/w", "--nameserver", "9.9.9.9", "--nameserver=1.1.1.1", "--", "--dns"]
    assert s.FIXES.start_options(argv, [way]) == ["claude", "--workspace", "/w", "--", "--dns"]
    assert s.FIXES.what(way) == "start without real DNS: without --dns --nameserver"


# --- class review R5-10: the refusal names where --ask off came from (the security mode lax, not typed) -------------

def test_a_wildcard_refusal_names_the_mode_that_turned_the_questions_off(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(ValueError) as caught:
        s.launch(["claude", "--workspace", str(work), "--no-config", "--dry-run", "--mode", "lax", "--profile",
                  "development", "--allow-domain", "glama.ai"])
    text = str(caught.value)
    assert text.startswith("--allow-domain glama.ai needs the sandbox's questions"), text
    assert "--ask off: the security mode lax" in text, text
    assert "drop --ask off" not in text, text
    # typed by the human: it is theirs to drop
    with pytest.raises(ValueError) as caught:
        s.launch(["claude", "--workspace", str(work), "--no-config", "--dry-run", "--ask", "off", "--allow-domain",
                  "glama.ai"])
    assert "Either drop --ask off" in str(caught.value)
