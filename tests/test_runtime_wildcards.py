"""runtime.py and host wildcards (--allow-host *.DOMAIN): canary names never asked about, the questions' own budget,
and the Public Suffix List that refuses wildcards anyone could rent a name below."""
import importlib.util
import json
from pathlib import Path
import socket
import struct
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_runtime_wildcards", ROOT / "sandbox/runtime.py")
rt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rt)


@pytest.fixture(autouse=True)
def no_waiting_brokers():
    """The brokers' answer threads (approval-wait) end with their test, never later beside other tests."""
    yield
    deadline = time.monotonic() + 10
    for thread in threading.enumerate():
        if thread.name in ("approval-wait", "dns-wildcard"):
            thread.join(max(0.0, deadline - time.monotonic()))


# --- a canary token in a name is never asked about (H1) ------------------------------------------------------------

TOKEN = "tok123canary"


class Broker:
    def __init__(self):
        self.asked = []

    def ask(self, kind, details, wait=True):
        self.asked.append((kind, dict(details), wait))
        return {"decision": "deny", "scope": "once", "reason": "test"}


def canaries_of(directory, decided=None):
    """The real runtime.Canaries with one name token, its events in DIRECTORY; DECIDED: the setting the run's
    canaries=report gives a lookup (RunDecisions.canaries_reported), None where the token stays in the sandbox. (A stub
    of its own went stale: 0.2.84's holds, the question whether the token stays, was not in it - suite 2 of 0.2.84.)"""
    directory.mkdir(exist_ok=True)
    canaries = rt.Canaries({"names": [[TOKEN, "c1", "plain"]]}, directory)
    canaries.reported = lambda name: decided
    return canaries


def reported(canaries):
    """The lookups the canaries reported: (name, the setting that let it pass or None)."""
    lines = canaries.events.read_text().splitlines() if canaries.events.exists() else []
    return [(event["host"], event.get("decided")) for event in map(json.loads, lines)
            if event["event"] == "send" and event["source"] == "dns"]


def query(port, host, ident=7):
    question = b"".join(bytes([len(p)]) + p.encode() for p in host.split(".")) + b"\0\0\1\0\1"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(3)
        client.sendto(struct.pack("!HHHHHH", ident, 0x100, 1, 0, 0, 0) + question, ("127.0.0.1", port))
        return client.recv(512)


@pytest.fixture
def decided():
    return None  # the token stays in the sandbox (canaries=block, every run but the pentest presets')


@pytest.fixture
def stub(tmp_path, monkeypatch, decided):
    """A real DNS stub (dns_logger) with the wildcard *.example.com, a recording broker and one canary token."""
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    broker, canaries, stop = Broker(), canaries_of(tmp_path / "control", decided), threading.Event()
    thread = threading.Thread(target=rt.dns_logger, args=(set(), port, stop, broker, (), None, canaries, None, 53,
                                                         lambda: {"example.com"}), daemon=True)
    thread.start()
    time.sleep(0.2)
    yield {"port": port, "broker": broker, "canaries": canaries}
    stop.set()
    thread.join(3)


def test_a_canary_name_below_a_wildcard_is_reported_and_never_asked_about(stub):
    """The host answers lookups below a wildcard by itself and resolves the name there: a question for a name with
    a canary token would send the token out through the host's DNS. It is reported, refused, never asked."""
    for name in (f"{TOKEN}.example.com", f"x.{TOKEN[:6]}.{TOKEN[6:]}.example.com",  # across labels too
                 f"{TOKEN}.elsewhere.org"):  # not below the wildcard: the ordinary question is not filed either
        assert query(stub["port"], name)[3] & 0xF == 3  # NXDOMAIN at once
    time.sleep(0.3)
    assert stub["broker"].asked == []
    assert reported(stub["canaries"]) == [(f"{TOKEN}.example.com", None), (f"x.{TOKEN[:6]}.{TOKEN[6:]}.example.com", None),
                                          (f"{TOKEN}.elsewhere.org", None)]


@pytest.mark.parametrize("decided", ["canaries"])
def test_under_canaries_report_a_canary_name_below_a_wildcard_is_reported_and_looked_up_as_any_there(stub, decided):
    """canaries=report (the pentest presets, user 2026-12-18: canaries are reported, never refused): the name goes on
    as any name below the wildcard - the host looks it up by itself (no question for the human: the wildcard's own
    lookup, wait=True) - and the lookup is reported with the setting that let it pass."""
    name = f"{TOKEN}.example.com"
    query(stub["port"], name)  # (the broker here refuses: NXDOMAIN, after the host's answer)
    assert stub["broker"].asked == [("dns", {"name": name, "wildcard": "example.com"}, True)]
    assert reported(stub["canaries"]) == [(name, "canaries")]


def test_other_names_are_still_asked_about(stub):
    query(stub["port"], "api.example.com")
    query(stub["port"], "pypi.org")
    deadline = time.monotonic() + 3
    while len(stub["broker"].asked) < 2 and time.monotonic() < deadline:
        time.sleep(0.05)
    asked = {details["name"]: (details.get("wildcard"), wait) for _, details, wait in stub["broker"].asked}
    assert asked == {"api.example.com": ("example.com", True), "pypi.org": (None, False)}


# --- wildcard questions have a budget of their own (LOW) ----------------------------------------------------------

def broker(tmp_path, name="approvals"):
    network = rt.RuntimeNetwork({"loopback": []}, tmp_path / "allow.json", lambda *a: None)
    return rt.ApprovalBroker(tmp_path / name, network, timeout=0.3, poll=0.02)


def test_lookups_below_a_wildcard_do_not_use_up_the_runs_questions(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "RUN_QUESTIONS", 3)
    monkeypatch.setattr(rt, "WILDCARD_QUESTIONS", 5)
    asking = broker(tmp_path)
    for n in range(5):
        assert asking.ask("dns", {"name": f"n{n}.example.com", "wildcard": "example.com"}, wait=False) is None
    refused = asking.ask("dns", {"name": "more.example.com", "wildcard": "example.com"}, wait=False)
    assert refused["reason"] == "too many lookups below the wildcard"
    # Each wildcard its own budget; the human's questions untouched by all of them.
    assert asking.ask("dns", {"name": "a.other.org", "wildcard": "other.org"}, wait=False) is None
    for n in range(3):
        assert asking.ask("dns", {"name": f"real{n}.example.org"}, wait=False) is None
    assert asking.ask("dns", {"name": "real9.example.org"}, wait=False)["reason"] == "too many questions"
    ids = sorted(json.loads(p.read_text())["id"] for p in (tmp_path / "approvals").glob("*.json"))
    assert len(ids) == len(set(ids)) == 9  # one numbering for both: IDs stay unique


def test_open_wildcard_lookups_do_not_crowd_out_the_humans_questions(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "OPEN_QUESTIONS", 2)
    asking = broker(tmp_path)
    for n in range(4):
        asking.ask("dns", {"name": f"n{n}.example.com", "wildcard": "example.com"}, wait=False)
    assert asking.ask("connect", {"destination": "198.51.100.1:443", "address": "198.51.100.1", "port": 443},
                      wait=False) is None


# --- the Public Suffix List (MEDIUM) ------------------------------------------------------------------------------

def psl(tmp_path, private="", icann="", pad=1000):
    """A small list in the real list's shape (PAD filler rules: a list with fewer than 1000 counts as cut short)."""
    filler = "\n".join(f"filler{n}.test" for n in range(pad))
    path = tmp_path / "list.dat"
    path.write_text(f"// header\n// ===BEGIN ICANN DOMAINS===\ncom\nuk\nco.uk\n*.ck\n!www.ck\n{icann}\n{filler}\n"
                    f"// ===END ICANN DOMAINS===\n\n// ===BEGIN PRIVATE DOMAINS===\n{private}\n"
                    "// ===END PRIVATE DOMAINS===\n", encoding="utf-8")
    return path


def test_the_shipped_list_is_whole_and_refuses_private_section_suffixes():
    listed = rt.PublicSuffixList.load()
    # The file ships beside runtime.py, whole.
    assert listed is not None and len(listed.rules) > 5000 and listed.wildcards and listed.exceptions
    header = rt.PUBLIC_SUFFIX_FILE.read_text().splitlines()[:4]
    assert "publicsuffix/list" in header[1] and "2026-11-08" in header[2]
    for value in ("*.github.io", "*.devtunnels.ms", "*.ts.net", "*.hf.space", "*.azurefd.net", "*.b-cdn.net",
                  "*.supabase.co", "*.csb.app", "*.eu.org", "*.webhook.site", "*.pipedream.net", "*.interact.sh",
                  "*.oast.fun", "*.lhr.life", "*.co.uk", "*.kyoto.jp", "*.vercel.app", "*.amazonaws.com",
                  "*.us-west-2.rds.amazonaws.com"):
        with pytest.raises(ValueError, match="anyone can have"):
            rt.wildcard_suffix(value)
    for value in ("*.example.com", "*.shop.co.uk", "*.openai.com", "*.pythonhosted.org", "*.www.ck"):
        assert rt.wildcard_suffix(value) == value[2:]


def test_the_list_rules_wildcards_and_exceptions(tmp_path):
    path = psl(tmp_path, private="tunnel.example\n*.rent.example\nshared.cloud.example  trailing words are ignored")
    for value in ("*.tunnel.example",  # a private-section suffix
                  "*.x.rent.example",  # covered by *.rent.example
                  "*.rent.example",  # names below it are public suffixes
                  "*.cloud.example",  # a public suffix lies below it
                  "*.foo.ck"):
        with pytest.raises(ValueError, match="anyone can have"):
            rt.wildcard_suffix(value, path)
    assert rt.wildcard_suffix("*.www.ck", path) == "www.ck"  # !www.ck: an exception
    assert rt.wildcard_suffix("*.mine.tunnel.example", path) == "mine.tunnel.example"  # someone's own name
    assert rt.wildcard_suffix("*.own.example", path) == "own.example"


def test_names_outside_ascii_are_compared_in_their_xn_form(tmp_path):
    path = psl(tmp_path, icann="公司.cn")
    with pytest.raises(ValueError, match="anyone can have"):
        rt.wildcard_suffix("*.xn--55qx5d.cn", path)


@pytest.mark.parametrize("bad", ["*.*.example", "a.*.example", "!*.example", "a..example", "!a!b.example",
                                 "exa%mple", "a_b-.example"])
def test_a_malformed_list_refuses_every_wildcard(tmp_path, bad):
    path = psl(tmp_path, private=bad)
    with pytest.raises(ValueError, match="every wildcard is refused"):
        rt.wildcard_suffix("*.example.com", path)


def test_a_list_cut_short_or_without_its_sections_refuses_every_wildcard(tmp_path):
    short = psl(tmp_path, pad=10)
    with pytest.raises(ValueError, match="cut short"):
        rt.wildcard_suffix("*.example.com", short)
    sections = tmp_path / "plain.dat"
    sections.write_text("com\nco.uk\n")
    with pytest.raises(ValueError, match="sections are missing"):
        rt.wildcard_suffix("*.example.com", sections)


def test_without_the_list_file_the_built_in_suffixes_stand_in(tmp_path):
    missing = tmp_path / "none.dat"
    for value in ("*.ts.net", "*.hf.space", "*.supabase.co", "*.csb.app", "*.eu.org", "*.devtunnels.ms",
                  "*.lhr.life", "*.co.uk"):
        with pytest.raises(ValueError, match="anyone can have"):
            rt.wildcard_suffix(value, missing)
    assert rt.wildcard_suffix("*.example.com", missing) == "example.com"


def test_a_subtree_its_service_runs_itself_may_be_a_wildcard():
    """User 2026-11-19: `--allow-host '*.actions.githubusercontent.com'` was refused ("it reaches
    githubusercontent.com, where anyone can have a name of their own") - but GitHub runs that subtree itself for
    Actions (pipelines., results-receiver., vstoken. ...): nobody rents a name there. Only the subtrees in
    OPERATED_SUBTREES are let through; the rest of the hosting service, and a public suffix such as
    blob.core.windows.net (anyone's storage account), stay refused."""
    assert rt.wildcard_suffix("*.actions.githubusercontent.com") == "actions.githubusercontent.com"
    assert rt.wildcard_suffix("*.pipelines.actions.githubusercontent.com") == "pipelines.actions.githubusercontent.com"
    for value in ("*.githubusercontent.com", "*.raw.githubusercontent.com", "*.blob.core.windows.net",
                  "*.actionsgithubusercontent.com.evil.example.githubusercontent.com"):
        with pytest.raises(ValueError, match="anyone can have"):
            rt.wildcard_suffix(value)
    for subtree in rt.OPERATED_SUBTREES:  # each is below a shared suffix (else it needs no entry) and named exactly
        assert "*" not in subtree and subtree.count(".") >= 2


# --- past the wildcard's budget a lookup fails, it is not "no such name" (review of ARTEX r2, finding 4) -------------

class CappedBroker(Broker):
    def ask(self, kind, details, wait=True):
        self.asked.append((kind, dict(details), wait))
        return {"decision": "deny", "scope": "once", "reason": "too many lookups below the wildcard"}


def test_past_the_wildcards_budget_a_lookup_is_a_failure_not_a_name_that_does_not_exist(tmp_path, monkeypatch):
    """Subdomain enumeration below an allowed wildcard: past WILDCARD_QUESTIONS the host is no longer asked. NXDOMAIN
    there said the name does not exist - a tool counted real names as absent; SERVFAIL says the lookup failed, and the
    run's log says once why (egress-denied.jsonl)."""
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    stop = threading.Event()
    thread = threading.Thread(target=rt.dns_logger, args=(set(), port, stop, CappedBroker(), (), None, None, None, 53,
                                                         lambda: {"example.com"}), daemon=True)
    thread.start()
    time.sleep(0.2)
    try:
        assert query(port, "a.example.com")[3] & 0xF == 2  # SERVFAIL
        assert query(port, "b.example.com")[3] & 0xF == 2
        time.sleep(0.2)
        records = [json.loads(line) for line in (tmp_path / "egress-denied.jsonl").read_text().splitlines()]
        assert [r.get("reason") for r in records if "lookups below" in str(r.get("reason"))] == [
            rt.WILDCARD_FULL_REASON.format(wildcard="example.com", limit=rt.WILDCARD_QUESTIONS)]
    finally:
        stop.set()
        thread.join(3)
