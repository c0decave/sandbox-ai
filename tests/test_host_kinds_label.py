"""The label of a known host in what a question says (approvals.what, describe, kind_tag): ONE short tag after the host
- "telemetry (Sentry)" - never a paragraph, none for a host the list does not know, an address or a name nobody can read."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from runtime_source import runtime_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_approvals_kinds_tests", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)

SENTRY = "o1.ingest.sentry.io"


def test_a_name_the_agent_only_claims_carries_no_tag_a_label_there_would_be_a_trust_cue():
    """A connection's name (its SNI) and a name on an address the human opened are the agent's claim (the question says
    "not verified"): a tag right behind them ("api.anthropic.com [model provider (Anthropic)]") would read as proof
    that the destination is the provider's, for any address. No tag, no "host_kind" for them (review 0.2.83)."""
    for host in (SENTRY, "api.anthropic.com"):
        question = {"kind": "connect", "destination": "192.0.2.7:443", "host": host}
        assert ap.describe(question) == f"connect to 192.0.2.7:443, named {host} by the agent (not verified)"
        assert ap.kind_host(question) is None and ap.question_kind(question) is None
        named = {"kind": "name", "name": host, "destination": "192.0.2.7:443"}
        assert " [" not in ap.what(named) and ap.kind_host(named) is None
        # (even a label an older or other supervisor wrote into it is not shown beside the claim)
        stored = {"host_kind": {"category": "model-provider", "service": "Anthropic"}}
        assert " [" not in ap.what({**question, **stored}) and " [" not in ap.what({**named, **stored})


def test_a_lookup_and_a_request_say_what_the_host_is_they_ask_for_a_fact_not_a_claim():
    assert ap.what({"kind": "dns", "name": "statsig.anthropic.com"}).startswith(
        "look up statsig.anthropic.com [telemetry (Claude Code)] (")
    http = {"kind": "http", "method": "POST", "url": "https://ads.criteo.com:443/x?a=b#c", "rule": "r", "ruleset": "s"}
    assert ap.what(http) == "POST https://ads.criteo.com:443/x?a=b#c [ads (Criteo)] (rule r of s)"


def test_a_host_the_list_does_not_know_carries_no_tag():
    for host in ("api.example.org", "sentry.io.example.org", "notsentry.io", "192.0.2.7", "[2001:db8::1]", "", None):
        assert ap.kind_tag({"kind": "dns", "name": host}) == "", host
    assert " [" not in ap.what({"kind": "connect", "destination": "192.0.2.7:443", "host": "api.example.org"})
    assert " [" not in ap.what({"kind": "connect", "destination": "192.0.2.7:443"})
    assert ap.what({"kind": "http", "method": "GET", "url": "https://example.org/x", "rule": "r", "ruleset": "s"}) == \
        "GET https://example.org/x (rule r of s)"


def test_the_tag_is_one_short_thing_and_escapes_what_the_agent_chose():
    question = {"kind": "dns", "name": "sentry.io"}
    tag = ap.kind_tag(question)
    assert tag == " [crash reporting (Sentry)]" and len(tag) < 40 and "\n" not in tag
    assert ap.kind_tag(question, lambda name: name.upper()) == " [CRASH REPORTING (Sentry)]"
    assert ap.kind_tag({"kind": "dns", "name": "Sentry.IO."}) == tag  # (a name in capitals or with its final dot is the same)
    assert ap.host_kind("sentry.io") == {"category": "crash-reporting", "service": "Sentry"}


def test_the_label_the_supervisor_wrote_into_the_question_is_the_one_said():
    question = {"kind": "dns", "name": "api.example.org", "host_kind": {"category": "ads", "service": "Example Ads"}}
    assert ap.what(question).startswith("look up api.example.org [ads (Example Ads)] (")
    for damaged in ({"category": "nothing", "service": "x"}, {"category": "ads"}, "ads", [], {"category": "ads", "service": 5}):
        assert " [" not in ap.what({**question, "host_kind": damaged}), damaged


def test_the_guards_own_questions_carry_no_tag_of_their_host():
    """The URL guard, the package, secret and publish checks say what they found, in their own words."""
    guard = {"kind": "http", "method": "POST", "url": "https://paste.sentry.io/x", "reason": "r", "rule": "exfil",
             "ruleset": "url-guard", "category": "exfil", "guard": {"rule": "exfil", "host": "paste.sentry.io"}}
    assert ap.kind_host(guard) is None and " [" not in ap.what(guard)


def test_a_missing_or_damaged_list_labels_nothing_and_stops_nothing(tmp_path, monkeypatch):
    labels = ap.host_labels()
    monkeypatch.setattr(labels, "FILE", tmp_path / "nowhere" / "host_kinds.json")
    labels.reset()
    try:
        assert ap.kind_tag({"kind": "dns", "name": "sentry.io"}) == ""
        assert " [" not in ap.describe({"kind": "dns", "name": "sentry.io"})
        (tmp_path / "damaged.json").write_text("{not json")
        monkeypatch.setattr(labels, "FILE", tmp_path / "damaged.json")
        labels.reset()
        assert ap.kind_tag({"kind": "dns", "name": "sentry.io"}) == ""
    finally:
        monkeypatch.undo()
        labels.reset()


# --- the supervisor writes the label into the question it asks ----------------------------------------------------------

@pytest.fixture
def broker(tmp_path):
    rt = ap.runtime()
    directory = tmp_path / "approvals"
    directory.mkdir()
    made = rt.ApprovalBroker(directory, rt.RuntimeNetwork({}, tmp_path / "allow.json", lambda rule: None), timeout=0.3,
                             poll=0.02)
    made.dir = directory
    return made


def asked_question(broker, kind, details):
    before = {p.name for p in broker.dir.glob("*.json")}
    broker.ask(kind, details)  # (nobody answers: it ends with the timeout, the question stays)
    return json.loads(next(p for p in broker.dir.glob("*.json") if p.name not in before).read_text())


def test_the_question_file_carries_the_label_of_a_known_host(broker):
    found = asked_question(broker, "dns", {"name": "o1.ingest.sentry.io"})
    assert found["host_kind"] == {"category": "crash-reporting", "service": "Sentry"}
    found = asked_question(broker, "connect", {"destination": "192.0.2.7:443", "address": "192.0.2.7", "port": 443,
                                               "protocol": "tls", "host": "statsig.anthropic.com"})
    assert "host_kind" not in found  # (the name is the agent's claim: no label beside it)
    assert "host_kind" not in asked_question(broker, "name", {"name": "statsig.anthropic.com",
                                                              "destination": "192.0.2.7:443"})
    found = asked_question(broker, "http", {"method": "GET", "url": "https://ads.criteo.com/x", "rule": "r", "ruleset": "s"})
    assert found["host_kind"] == {"category": "ads", "service": "Criteo"}


def test_the_question_file_of_an_unknown_host_or_a_guards_question_carries_none(broker):
    assert "host_kind" not in asked_question(broker, "dns", {"name": "api.example.org"})
    assert "host_kind" not in asked_question(broker, "connect", {"destination": "192.0.2.7:443", "address": "192.0.2.7",
                                                                 "port": 443, "protocol": "tcp"})
    guard = {"method": "POST", "url": "https://paste.sentry.io/x", "rule": "exfil", "ruleset": "url-guard",
             "category": "exfil", "guard": {"rule": "exfil", "host": "paste.sentry.io"}}
    assert "host_kind" not in asked_question(broker, "http", guard)


def test_the_list_as_json_carries_the_label_for_the_web_and_the_app_to_say_in_their_language(monkeypatch):
    stamp = __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ", __import__("time").gmtime())
    asked = [{"id": "q1", "kind": "dns", "name": "o1.ingest.sentry.io", "time": stamp, "timeout": 60},
             {"id": "q2", "kind": "dns", "name": "api.example.org", "time": stamp, "timeout": 60}]
    monkeypatch.setattr(ap, "questions", lambda runs=None, answered=False, late=False: [("r1", {"run": "r1"}, q) for q in asked])
    monkeypatch.setattr(ap, "policy_scope", lambda: "always")
    lines = []
    assert ap.main(["list", "--json"], out=lines.append) == 0
    first, second = json.loads(lines[0])
    assert first["question"].startswith("look up o1.ingest.sentry.io [crash reporting (Sentry)] (")
    assert first["host_kind"] == {"category": "crash-reporting", "service": "Sentry", "label": "crash reporting (Sentry)"}
    assert "host_kind" not in second and " [" not in second["question"]


# --- what a run may reach (net show) ----------------------------------------------------------------------------------------

def test_net_show_says_what_each_allowed_name_is():
    spec = importlib.util.spec_from_file_location("sandbox_net_for_host_kinds", ROOT / "sandbox/net.py")
    net = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(net)
    result = {"https": ["192.0.2.7", "192.0.2.8"], "tcp": [["192.0.2.7", 5432]]}
    names = {"o1.ingest.sentry.io": {"addresses": ["192.0.2.7"]}, "db.example.org": {"addresses": ["192.0.2.8"]}}
    lines = []
    net.show(result, lines.append, names=names, run="claude-1", wildcards=["*.criteo.com"])
    text = "\n".join(lines)
    assert "o1.ingest.sentry.io [crash reporting (Sentry)]" in text and "*.criteo.com [ads (Criteo)]" in text
    assert "db.example.org [" not in text and "db.example.org" in text
    shown = []
    net.show(result, shown.append, names=names, run="claude-1", wildcards=["*.criteo.com"], as_json=True)
    kinds = json.loads("\n".join(shown))["kinds"]
    assert kinds["o1.ingest.sentry.io"] == {"category": "crash-reporting", "service": "Sentry"}
    assert kinds["*.criteo.com"]["category"] == "ads" and "db.example.org" not in kinds
    nothing = []
    net.show(result, nothing.append, names={"db.example.org": {"addresses": ["192.0.2.8"]}}, run="claude-1", as_json=True)
    assert "kinds" not in json.loads("\n".join(nothing))


# --- the log: the reason of a refusal and its tag ---------------------------------------------------------------------------

@pytest.mark.parametrize("reason, kind", [
    ("not allowed by the network options", "network"), ("answered", "denied"),
    ("blocked always for this project", "blocked")])
def test_the_tag_after_a_reason_changes_no_kind_of_refusal(reason, kind):
    assert ap.refusal_kind(reason) == kind
    assert ap.refusal_kind(f"{reason} [ads (Criteo)]") == ap.refusal_kind(reason)
    assert ap.refusal_kind(f"{reason} [telemetry]") == ap.refusal_kind(reason)


# --- a refusal in the log: the label of the name the record is about, never of a claim ------------------------------------

def labelled(record, tmp=None):
    import types
    rt = ap.runtime()
    kinds = rt.GuardList(json.loads((ROOT / "sandbox/host_kinds.json").read_text())["entries"], rt.KIND_CATEGORIES)
    return rt.ProxyServer.labelled(types.SimpleNamespace(kind_list=kinds), record)


def test_a_refusal_is_labelled_by_its_host_not_by_a_name_the_agent_wrote():
    base = {"event": "denied", "reason": "not allowed"}
    found = labelled({**base, "host": "o1.ingest.sentry.io"})
    assert found["reason"] == "not allowed [crash reporting (Sentry)]" and found["host_kind"]["service"] == "Sentry"
    # the Host header / SNI / HTTP host are claims: no tag, whatever the refused host is
    for key in ("sni", "http_host", "host_header"):
        assert labelled({**base, key: "api.anthropic.com"}) == {**base, key: "api.anthropic.com"}, key
    both = {**base, "host": "evil.example", "host_header": "api.anthropic.com",
            "reason": "the Host header names x, which is none of them"}
    assert labelled(both) == both  # (the refusal is about evil.example: nothing is said of the header's name)
    both = {**base, "host": "sentry.io", "host_header": "api.anthropic.com"}
    assert labelled(both)["host_kind"]["service"] == "Sentry"  # (the verified host's, not the claim's)
    claimed = {**base, "host": "api.anthropic.com", "host_claimed": True}  # (a name taken from the ClientHello)
    assert labelled(claimed) == claimed


def test_the_two_refusals_that_log_the_name_of_a_clienthello_as_host_say_it_is_a_claim():
    text = runtime_source()
    assert text.count('"host_claimed": True') >= 2


# --- the list reaches the sandbox, where the supervisor asks the questions (review 72) -------------------------------

def launcher():
    spec = importlib.util.spec_from_file_location("sandbox_kinds_mount_launcher", ROOT / "sandbox/agent_sandbox.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_list_is_mounted_read_only_beside_the_runtime_in_both_backends(tmp_path, monkeypatch):
    """runtime.host_kind reads host_kinds.json beside runtime.py (/sandbox) - the supervisor asks the questions in the
    sandbox, and the file was not mounted there: no question of a run carried the label. Read-only beside runtime.py,
    as the Public Suffix List is, in podman's and in Bubblewrap's command line."""
    s = launcher()
    assert (s.HERE / "host_kinds.json").is_file()
    monkeypatch.setattr(s.sys.stdin, "isatty", lambda: False)
    args = s.parse_args(["codex", "--workspace", str(tmp_path)])
    _, run = s.pod_commands(args, "owned-fixture", tmp_path / "session", tmp_path / "home")
    runtime_mount = next(v for v in run if v.endswith("dst=/sandbox/runtime.py,ro,nodev,nosuid"))
    assert runtime_mount.replace("runtime.py", "host_kinds.json") in run
    assert f"type=bind,src={s.HERE / 'host_kinds.json'},dst=/sandbox/host_kinds.json,ro,nodev,nosuid" in run
    args = s.parse_args(["codex", "--backend", "bwrap", "--workspace", str(tmp_path)])
    cmd = s.bwrap_command(args, tmp_path, tmp_path)
    at = cmd.index("/sandbox/host_kinds.json")
    assert cmd[at - 2:at + 1] == ["--ro-bind-try", str(s.HERE / "host_kinds.json"), "/sandbox/host_kinds.json"]
    assert at > cmd.index("/sandbox")  # (on the /sandbox tmpfs, which is made read-only at the end)
