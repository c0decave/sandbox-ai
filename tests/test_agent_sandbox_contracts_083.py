"""Happy/sad/edge contracts of the launcher and runtime functions 0.2.83 added (the manifest test of
tests/test_agent_sandbox_contracts.py finds them in this file too). Same module objects as there: `s` the launcher,
`rt` the runtime with its parts."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
# The fixtures (scenario, the isolated host, the account) and the helpers are the contracts file's own.
from test_agent_sandbox_contracts import (  # noqa: E402,F401
    collect_warnings, isolated_host, one_claude_account, rt, s, scenario)


def test_say_workspaces_exist(scenario, capsys):
    if scenario == "happy":  # one folder named, several summed up
        s.say_workspaces_exist(["/work/a"], environ={})
        assert capsys.readouterr().err == "agent-sandbox: warning: workspace exists already; using it: /work/a\n"
        s.say_workspaces_exist(["/work/a", "/work/b"], environ={})
        assert capsys.readouterr().err == "agent-sandbox: warning: 2 workspaces exist already; using them\n"
    elif scenario == "sad":  # a resumed session's folders exist: that is expected, nothing is said
        s.say_workspaces_exist(["/work/a"], environ={s.RESUMED_START: "1"})
        assert capsys.readouterr().err == ""
    else:  # nothing existing, and the process environment when none is given
        s.say_workspaces_exist([], environ={})
        s.say_workspaces_exist([])
        assert capsys.readouterr().err == ""


def test_kind_entries(scenario, monkeypatch):
    said = collect_warnings(monkeypatch)
    if scenario == "happy":  # the labels of sandbox/host_kinds.json, nothing said
        entries = s.kind_entries()
        assert entries and all(entry["category"] in rt.KIND_CATEGORIES for entry in entries) and said == []
    elif scenario == "sad":  # a damaged label file: said once, the run goes on without labels
        def damaged(kind):
            raise ValueError("host_kinds.json: not JSON")
        monkeypatch.setattr(s, "guard_list", damaged)
        assert s.kind_entries() == []
        assert len(said) == 1 and "goes on without them" in said[0] and "not JSON" in said[0]
    else:  # a file with no entries gives none, and says nothing
        monkeypatch.setattr(s, "guard_list", lambda kind: [] if kind == "kinds" else pytest.fail(kind))
        assert s.kind_entries() == [] and said == []


def test_relay_start_error(scenario, tmp_path, monkeypatch):
    control, target = tmp_path / "control", tmp_path / "start-error.txt"
    control.mkdir()
    environ = {s.START_ERROR: str(target)}
    cause = control / rt.START_ERROR_FILE
    if scenario == "happy":  # a run that failed: the sandbox's reason becomes the start's, printable
        cause.write_text("the firewall could not be set up\x1b[2J: nft refused\n")
        s.relay_start_error(control, 1, environ)
        written = target.read_text()
        assert written.startswith("the firewall could not be set up") and "\x1b" not in written
    elif scenario == "sad":  # a run that ended well, a link, a file that is none: nothing is written
        cause.write_text("an old reason")
        s.relay_start_error(control, 0, environ)
        assert not target.exists()
        cause.unlink()
        cause.symlink_to(tmp_path / "elsewhere.txt")
        (tmp_path / "elsewhere.txt").write_text("planted")
        s.relay_start_error(control, 1, environ)
        assert not target.exists()
        cause.unlink()
        cause.mkdir()  # (not a regular file)
        s.relay_start_error(control, 1, environ)
        assert not target.exists()
    else:  # no control folder, no file, an empty one, a long one cut at the limit
        s.relay_start_error(None, 1, environ)
        s.relay_start_error(control, 1, environ)
        cause.write_text("  \n")
        s.relay_start_error(control, 1, environ)
        assert not target.exists()
        cause.write_text("x" * 100)
        s.relay_start_error(control, 1, environ, limit=10)
        assert target.read_text() == "x" * 10


def failed_nft(stderr, status=1):
    return subprocess.CalledProcessError(status, ["nft"], stderr=stderr)


def test_firewall_refused(scenario):
    if scenario == "happy":  # nft's own message, without the file position; a rule with redirect: the NAT modules
        text = rt.firewall_refused(failed_nft(
            "/dev/stdin:7:3-40: Error: Could not process rule: No such file or directory\n"
            "  add rule inet agent_sandbox out tcp redirect to :3128\n  ^^^^^^^^\n"))
        assert "nft refused its rules (Error: Could not process rule: No such file or directory)" in text
        assert "/dev/stdin" not in text and "nft_chain_nat nft_redir" in text
    elif scenario == "sad":  # no message at all (stderr is no text): the status
        assert rt.firewall_refused(failed_nft(None, 3)).endswith("nft refused its rules (status 3)")
    else:  # a set or conntrack key quoted: the kernel lacks those, and no NAT module is named
        text = rt.firewall_refused(failed_nft(
            "/dev/stdin:9:1-20: Error: Operation not supported\n  add rule inet t c ip daddr @run_nets4 accept\n"))
        assert "sets, conntrack" in text and "modprobe" not in text
        assert "modprobe" not in rt.firewall_refused(failed_nft("Error: Operation not supported\n"))  # nothing quoted


KINDS = [{"domain": "sentry.io", "category": "telemetry", "service": "Sentry", "source": "https://sentry.io/docs",
          "reason": "crash reports"}]


def kinds():
    return rt.GuardList(rt.guard_entries(KINDS, rt.KIND_CATEGORIES), rt.KIND_CATEGORIES)


def test_host_kind(scenario):
    if scenario == "happy":  # a name and the names below it; case and a trailing dot do not matter
        assert rt.host_kind("sentry.io", kinds()) == {"category": "telemetry", "service": "Sentry"}
        assert rt.host_kind("O1.Ingest.Sentry.IO.", kinds()) == {"category": "telemetry", "service": "Sentry"}
        assert rt.host_kind("api.anthropic.com") is None or rt.host_kind("api.anthropic.com")["category"] in rt.KIND_NAMES
    elif scenario == "sad":  # a host the list does not know, an address: no label
        assert rt.host_kind("example.org", kinds()) is None
        assert rt.host_kind("192.0.2.1", kinds()) is None and rt.host_kind("[2001:db8::1]", kinds()) is None
    else:  # nothing, an empty list, an entry without a known category
        assert rt.host_kind("", kinds()) is None and rt.host_kind(None, kinds()) is None
        assert rt.host_kind("sentry.io", rt.GuardList()) is None
        odd = rt.GuardList()
        odd.domains["sentry.io"] = [{"domain": "sentry.io", "category": "bogus"}]
        assert rt.host_kind("sentry.io", odd) is None


def test_question_host_kind(scenario, monkeypatch):
    monkeypatch.setattr(rt, "_host_kinds", [kinds()])
    if scenario == "happy":  # a lookup's name, an ordinary request's URL host
        assert rt.question_host_kind("dns", {"name": "sentry.io"})["service"] == "Sentry"
        assert rt.question_host_kind("http", {"url": "https://ingest.sentry.io/api/1"})["category"] == "telemetry"
    elif scenario == "sad":  # a guard's, package's or secret's own question, and a connection's claim: no label
        assert rt.question_host_kind("http", {"url": "https://sentry.io/", "guard": "relay"}) is None
        assert rt.question_host_kind("http", {"url": "https://sentry.io/", "package": "x"}) is None
        assert rt.question_host_kind("connect", {"name": "sentry.io"}) is None
    else:  # no URL, a URL that is none, a name that is no text
        assert rt.question_host_kind("http", {}) is None
        assert rt.question_host_kind("http", {"url": "http://[bad"}) is None
        assert rt.question_host_kind("dns", {"name": 5}) is None


def test_ipaddress_text(scenario):
    if scenario == "happy":
        assert rt.ipaddress_text("192.0.2.1") and rt.ipaddress_text("2001:db8::1")
    elif scenario == "sad":
        assert not rt.ipaddress_text("example.org") and not rt.ipaddress_text("192.0.2.256") \
            and not rt.ipaddress_text("")
    else:  # brackets around an address are taken off; brackets alone are no address
        assert rt.ipaddress_text("[2001:db8::1]") and not rt.ipaddress_text("[]")


def test_kind_label(scenario):
    if scenario == "happy":
        assert rt.kind_label({"category": "telemetry", "service": "Sentry"}) == "telemetry (Sentry)"
        assert rt.kind_label({"category": "cdn", "service": ""}) == "CDN"
    elif scenario == "sad":  # none, no dict, an unknown category: no tag
        assert rt.kind_label(None) == "" and rt.kind_label("telemetry") == ""
        assert rt.kind_label({"category": "bogus", "service": "X"}) == ""
    else:  # translated by the app; a service name with control characters is printable and short
        assert rt.kind_label({"category": "ads", "service": "X"}, lambda name: name.upper()) == "ADS (X)"
        label = rt.kind_label({"category": "ads", "service": "A\x1b[2J" + "b" * 100})
        assert "\x1b" not in label and len(label) < 70


def test_nft_words(scenario):
    if scenario == "happy":  # the first line of what nft said
        assert rt.nft_words(failed_nft("Error: no such table\nsecond line\n")) == "Error: no such table"
    elif scenario == "sad":  # nothing on stderr (or none as text): the exception as text
        assert "status 4" in rt.nft_words(failed_nft("  \n", 4))
        assert rt.nft_words(RuntimeError("boom")) == "boom"
    else:  # long and unprintable: cut and cleaned
        said = rt.nft_words(failed_nft("Error: \x1b[2J" + "x" * 500))
        assert "\x1b" not in said and "%1B" in said and len(said) < 220


def test_empty_chains(scenario):
    if scenario == "happy":  # the chains a change replaces, emptied: the rules that fill them are not there
        rules = ["flush chain inet agent_sandbox runtime", "add rule inet agent_sandbox runtime ip daddr @run_nets4 accept",
                 "flush chain inet agent_sandbox cut", "add chain inet agent_sandbox cut_api",
                 "flush chain inet agent_sandbox cut_api", "add rule inet agent_sandbox cut jump cut_api"]
        assert rt.empty_chains(rules) == ("flush chain inet agent_sandbox runtime\nflush chain inet agent_sandbox cut\n"
                                          "add chain inet agent_sandbox cut_api\nflush chain inet agent_sandbox cut_api\n")
    elif scenario == "sad":  # no rules: an empty script (nft takes it), never None
        assert rt.empty_chains([]) == "\n"
    else:  # a real first change (the run's chains, the gate's, the cut's and the mode's): no rule is left in it
        parts = [rt.runtime_parts({"nets": [], "https": ["192.0.2.1"], "tcp": [], "dns": []}),
                 rt.cut_parts(None), rt.gate_parts({"https": ["192.0.2.1"]})]
        text = rt.empty_chains([line for rules, _ in parts for line in rules])
        assert text and not any(line.startswith("add rule") for line in text.splitlines())
        assert "flush chain inet agent_sandbox refused" in text and "flush chain inet agent_sandbox gate" in text


def test_refusing_sets(scenario):
    if scenario == "happy":  # a rule that rejects or drops what a set holds: that set refuses
        assert rt.refusing_sets(["add rule inet agent_sandbox refused ip daddr @refused_tcp4 reject with tcp reset",
                                 "add rule inet agent_sandbox cut_local ip daddr @cut_bypass_tcp4 drop",
                                 "add rule inet agent_sandbox runtime ip daddr @run_nets4 accept"]) == \
            {"refused_tcp4", "cut_bypass_tcp4"}
    elif scenario == "sad":  # no rule, a flush, a set that lets through, a verdict only in a quoted text
        assert rt.refusing_sets(None) == set() and rt.refusing_sets("") == set()
        assert rt.refusing_sets(["flush chain inet agent_sandbox cut",
                                 "add rule inet agent_sandbox cut_remote ip daddr @cut_bypass_tcp4 return",
                                 'add rule inet agent_sandbox gate ip daddr @gate_nets4 log prefix "drop reject" accept']) \
            == set()
    else:  # one text of rules (rules_applied) as well as a list; a set whose name says drop is not a verdict
        text = "add rule inet agent_sandbox cut_local ip daddr @cut_bypass_tcp4 reject\nadd rule x y ip daddr @drop_4 accept\n"
        assert rt.refusing_sets(text) == {"cut_bypass_tcp4"}


def test_commit_ops(scenario):
    rules = ["flush chain inet agent_sandbox runtime"]
    rules_op = ("flush chain inet agent_sandbox runtime\n", 0, ("rules", None, "flush chain inet agent_sandbox runtime\n"))
    if scenario == "happy":  # an allowing set that was active: the old element goes first, the new one comes after the rules
        ops = rt.commit_ops([(rules, {"run_nets4": ["192.0.2.2"]}, True, True)],
                            {"run_nets4": frozenset(["192.0.2.1"])})
        assert [op[2][0] for op in ops] == ["delete", "rules", "add"] and ops[1] == rules_op
        assert [op[2][1:] for op in ops if op[2][0] != "rules"] == [("run_nets4", ("192.0.2.1",)),
                                                                     ("run_nets4", ("192.0.2.2",))]
    elif scenario == "sad":  # a set that refuses: what it refuses is added first, taken back last
        refusing = [*rules, "add rule inet agent_sandbox runtime ip daddr @refused_nets4 reject"]
        ops = rt.commit_ops([(refusing, {"refused_nets4": ["192.0.2.9"]}, True, True)],
                            {"refused_nets4": frozenset(["192.0.2.8"])})
        assert [op[2][0] for op in ops] == ["add", "rules", "delete"]
        # a set the rules before refused with (and the new ones no longer look at) loses its elements after the rules
        ops = rt.commit_ops([(rules, {"cut_bypass_tcp4": []}, True, True)],
                            {"cut_bypass_tcp4": frozenset(["192.168.1.1 . 6 . 22"])},
                            "add rule inet agent_sandbox cut_local meta nfproto ipv4 meta l4proto tcp ct original ip "
                            "daddr . meta l4proto . ct original proto-dst @cut_bypass_tcp4 reject\n")
        assert [op[2][0] for op in ops] == ["rules", "delete"]
    else:  # nothing differs: only the rules; a chain that did nothing before: the set is filled before them
        loaded = {"run_nets4": frozenset(["192.0.2.1"])}
        assert rt.commit_ops([(rules, {"run_nets4": ["192.0.2.1"]}, True, True)], loaded) == [rules_op]
        assert rt.commit_ops([], {}) == [("\n", 0, ("rules", None, "\n"))]
        ops = rt.commit_ops([(rules, {"run_nets4": ["192.0.2.3"]}, False, True)], loaded)
        assert [op[2][0] for op in ops] == ["delete", "add", "rules"]
