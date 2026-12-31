"""Your own privacy rules on every write (user, 2026-11-27): warnings are asked on every write the proxy checks, not
only on publishing endpoints (privacy_writes every, the default; publish = 0.2.21's scope); the answer can be once, for
the run or always (this rule's id to this host, per project: approved.json "privacy_warnings"); repeated refusals pause
the run's checked writes ("Drosseln und melden"), the human is told once and can lift the pause.

The real connection proxy (real TLS both ways, the real log) with the real text checker (privacy.py serve), as in
test_publish_check.py; every rule and text is invented.
"""
import json
import os
from pathlib import Path
import sys
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_publish_check as pc  # noqa: E402
from test_publish_check import CODENAME, PROVIDER, TICKET, refused, world  # noqa: E402,F401
from test_egress_dlp import Asker  # noqa: E402

rt, safeguards, approvals, activity = pc.rt, pc.safeguards, pc.approvals, pc.activity
pytestmark = pc.pytestmark


class Clock:
    def __init__(self, now=1_800_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def throttled(world, clock):
    """The run's throttle on CLOCK (its pause and window in test time)."""
    world.proxy.server.privacy_throttle_ = rt.PrivacyThrottle(world.proxy.server, clock=clock,
                                                              run_dir=world.proxy.server.run_dir)
    return world.proxy.server.privacy_throttle_


# --- every write: blocking refuses, a warning asks ---------------------------------------------------------------------

def test_a_warning_on_any_write_is_asked_and_a_blocking_finding_refused(world):
    asker = Asker(decision="deny")
    world.start(asker=asker)
    # no publishing endpoint: a search API, a paste service, a form
    message = refused(world.send("api.github.com", "/markdown", {"text": f"see {TICKET}"}))
    assert message.startswith("sandbox-ai: not approved (answered): privacy: this write to api.github.com holds what "
                              "may be private:\n  line 1 of text: [ticket] warn: an invented internal ticket")
    assert TICKET not in message and world.seen == []
    (kind, details), = asker.questions
    assert kind == "http" and details["method"] == "POST" and details["url"].startswith("https://api.github.com/markdown")
    assert details["privacy"]["found"] == [{"where": "line 1 of text", "id": "ticket", "severity": "warn",
                                            "reason": "an invented internal ticket", "line": f"see {TICKET}"}]
    assert details["privacy"]["remember"] == ["privacy:ticket@api.github.com"]
    # a blocking finding is never weaker: refused, not asked
    assert "this write to api.github.com was not sent" in refused(world.send("api.github.com", "/markdown",
                                                                             {"text": CODENAME}))
    assert len(asker.questions) == 1
    asker.decision = "allow"
    assert world.send("api.github.com", "/markdown", {"text": TICKET}).startswith(b"HTTP/1.1 200")
    assert world.last()["privacy"]["decision"] == "ask" and world.last()["privacy"]["approved"] is True


def test_a_delete_with_a_body_is_checked_one_without_is_not_held(world):
    world.start(asker=Asker(decision="deny"))
    world.seen.clear()
    message = refused(world.send("api.github.com", "/repos/a/b/labels/x", {"note": CODENAME}, method="DELETE"))
    assert "this write to api.github.com was not sent" in message and world.seen == []
    assert world.send("api.github.com", "/repos/a/b/labels/x", b"", method="DELETE", headers=()).startswith(
        b"HTTP/1.1")
    assert "privacy" not in world.last()


def test_the_provider_and_your_own_servers_stay_exempt(world):
    asker = Asker(decision="deny")
    world.start(asker=asker)
    assert world.send(PROVIDER, "/v1/messages", {"messages": [{"content": f"{CODENAME} {TICKET}"}]}).startswith(
        b"HTTP/1.1 200")
    for host in ("gitea.home.lan", "git.mine.example"):  # a private network, a Git server named as yours
        assert world.send(host, "/api/x", {"body": TICKET}).startswith(b"HTTP/1.1 200"), host
    assert asker.questions == [] and all("privacy" not in r for r in world.records())


def test_privacy_writes_publish_restores_the_scope_of_0_2_21(world):
    asker = Asker(decision="deny")
    world.start(asker=asker, privacy_writes="publish")
    assert world.send("api.github.com", "/markdown", {"text": TICKET}).startswith(b"HTTP/1.1 200")
    assert asker.questions == [] and world.last()["privacy"]["decision"] == "report"
    assert world.send("api.github.com", "/repos/a/b/labels/x", {"note": CODENAME}, method="DELETE").startswith(
        b"HTTP/1.1")  # a DELETE is not read
    assert "privacy" not in world.last()
    assert "[codename-orca]" in refused(world.send("api.github.com", "/markdown", {"text": CODENAME}))
    # a publishing endpoint still asks
    refused(world.send("api.github.com", "/repos/a/b/issues", {"body": TICKET}))
    assert len(asker.questions) == 1


def test_ask_off_records_a_warning_and_a_binary_or_large_write_passes_recorded(world):
    world.start(asker=None)  # --ask off: recorded, as a push's warnings
    assert world.send("api.github.com", "/markdown", {"text": TICKET}).startswith(b"HTTP/1.1 200")
    assert world.last()["privacy"]["decision"] == "report"
    picture = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + bytes(range(256)) * 4
    assert world.send("api.github.com", "/upload", picture,
                      headers=("Content-Type: image/png",)).startswith(b"HTTP/1.1 200")
    privacy = world.last()["privacy"]
    assert privacy["decision"] == "allow" and privacy["binary"] is True
    assert privacy["unchecked"] == f"its body is not text ({len(picture)} bytes)"
    assert safeguards.from_connection(world.last(), "run-1", safeguards.Redactor()) is None  # the log line only
    big = json.dumps({"text": "x" * (rt.PUBLISH_LIMIT + 10)}).encode()
    assert world.send("api.github.com", "/markdown", big).startswith(b"HTTP/1.1 200")
    assert world.last()["privacy"]["unchecked"].startswith("its body is larger than 1 MiB")


def test_for_the_run_covers_the_rule_to_the_host_not_the_line(world):
    """The broker's key of a privacy warning: its rules' ids and the host (what "always" binds to for the project), not
    the line: a later text with the same warning to the same host is not asked again; another host is."""
    key = rt.ApprovalBroker.key
    base = {"rule": "ticket", "ruleset": "privacy-check"}
    one = key("http", {**base, "privacy": {"host": "api.github.com", "found": [{"line": "a TCK-1111"}]}})
    two = key("http", {**base, "privacy": {"host": "api.github.com", "found": [{"line": "b TCK-2222"}]}})
    other = key("http", {**base, "privacy": {"host": "gitlab.com", "found": [{"line": "a TCK-1111"}]}})
    more = key("http", {**base, "rule": "codename,ticket", "privacy": {"host": "api.github.com", "found": []}})
    assert one == two and one != other and one != more


# --- always: this rule's id to this host, for the project ----------------------------------------------------------------

def test_the_broker_lets_a_write_through_whose_warnings_are_all_allowed_always(tmp_path):
    broker = rt.ApprovalBroker(tmp_path / "approvals", None, timeout=1, poll=0.01,
                               privacy_allowed=["privacy:ticket@api.github.com", "not an entry"])
    details = {"rule": "ticket", "ruleset": "privacy-check", "privacy": {
        "host": "api.github.com", "found": [], "remember": ["privacy:ticket@api.github.com"]}}
    assert broker.ask("http", details) == {"decision": "allow", "scope": "run", "reason": rt.PRIVACY_ALWAYS_REASON}
    assert list((tmp_path / "approvals").iterdir()) == []  # no question
    assert broker.privacy_allowed == {"privacy:ticket@api.github.com"}
    # another rule beside it, another host, or a warning that cannot be named: asked (here: not answered in time)
    for remember in (["privacy:ticket@api.github.com", "privacy:other@api.github.com"],
                     ["privacy:ticket@gitlab.com"], None):
        asked = {**details, "privacy": {**details["privacy"], "remember": remember}}
        assert broker.ask("http", asked)["reason"] == rt.NOT_ANSWERED, remember


def test_the_entry_names_one_rule_and_one_host():
    assert rt.privacy_entry("ticket", "API.GitHub.com.") == "privacy:ticket@api.github.com"
    assert rt.privacy_entry("R-001/a.b:c", "1.2.3.4") == "privacy:R-001/a.b:c@1.2.3.4"
    for rule, host in (("two words", "a.example"), ("a@b", "a.example"), ("", "a.example"), ("x", "*.example"),
                       ("x", ""), ("x" * 121, "a.example"), ("x", "[::1]")):
        assert rt.privacy_entry(rule, host) is None, (rule, host)


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    directory = tmp_path / "runs" / "claude-1"
    (directory / "approvals").mkdir(parents=True)
    (tmp_path / "app").mkdir()
    return {"claude-1": {"run": "claude-1", "directory": str(directory), "session_dir": str(tmp_path),
                         "workspace": str(tmp_path / "app"), "pid": os.getpid()}}


def question(run, ident, remember=("privacy:ticket@api.github.com",), record=None):
    directory = Path(run["claude-1"]["directory"]) / "approvals"
    privacy = {"host": "api.github.com", "kind": "write", "found": [
        {"where": "line 1 of text", "id": "ticket", "severity": "warn", "reason": "an invented internal ticket",
         "line": "see TCK-4242"}], **({"remember": list(remember)} if remember else {})}
    (directory / f"{ident}.json").write_text(json.dumps({
        "id": ident, "time": "now", "kind": "http", "rule": "ticket", "ruleset": "privacy-check", "method": "POST",
        "host": "api.github.com", "path": "/markdown", "url": "https://api.github.com/markdown",
        "reason": "privacy: this write to api.github.com holds what may be private:", "privacy": privacy}))
    return json.loads((directory / f"{ident}.json").read_text())


def supervisor(run):
    """The sandbox's side: each answer applied (its .done)."""
    directory, stop = Path(run["claude-1"]["directory"]) / "approvals", threading.Event()

    def loop():
        while not stop.wait(0.02):
            for path in directory.glob("*.answer"):
                done = path.with_suffix(".done")
                if not done.exists():
                    done.write_text(path.read_text())
    threading.Thread(target=loop, daemon=True).start()
    return stop


def test_allow_always_remembers_the_rule_to_the_host_and_forget_takes_it_back(run, tmp_path):
    stop = supervisor(run)
    try:
        asked = question(run, "1-1-1")
        offered = {(c["decision"], c["scope"]): c for c in approvals.choices(asked, widest="always")}
        assert offered[("allow", "always")]["enabled"]
        assert "privacy:ticket@api.github.com" in offered[("allow", "always")]["why"]
        assert offered[("allow", "once")]["enabled"] and offered[("allow", "run")]["enabled"]
        lines = []
        reply = approvals.answer("1-1-1", "allow", "always", runs=run, out=lines.append)
        assert reply["scope"] == "run"  # this run: for the run; its later starts: remembered
        assert approvals.privacy_for(tmp_path / "app") == ["privacy:ticket@api.github.com"]
        assert "remembered for this project (privacy:ticket@api.github.com)" in lines[0], lines
        project = str((tmp_path / "app").resolve())
        known = approvals.remembered()[project]
        assert known["privacy_warnings"] == ["privacy:ticket@api.github.com"]
        assert known["details"]["privacy_warnings:privacy:ticket@api.github.com"]["question"] == "1-1-1"
        listed = []
        assert approvals.main(["remembered"], out=listed.append) == 0
        # (a table with an ACTION and an ENTRY column since the CLI tables of 0.2.91)
        assert any(line.split()[:4] == ["allow", "privacy:ticket@api.github.com", "privacy", "warning;"]
                   and "added" in line for line in listed), listed
        assert approvals.main(["forget", project, "privacy:ticket@api.github.com"], out=listed.append) == 0
        assert approvals.privacy_for(tmp_path / "app") == []
    finally:
        stop.set()


def test_always_of_a_warning_that_cannot_be_named_and_under_a_strict_mode_is_for_the_run(run, tmp_path):
    stop = supervisor(run)
    try:
        asked = question(run, "1-1-2", remember=None)
        offered = {(c["decision"], c["scope"]): c for c in approvals.choices(asked, widest="always")}
        assert not offered[("allow", "always")]["enabled"] and "for the run" in offered[("allow", "always")]["why"]
        lines = []
        assert approvals.answer("1-1-2", "allow", "always", runs=run, out=lines.append)["scope"] == "run"
        assert approvals.privacy_for(tmp_path / "app") == []
        # the mode high approves at most for the run: never remembered
        asked = question(run, "1-1-3")
        offered = {(c["decision"], c["scope"]): c for c in approvals.choices(
            asked, {"mode": {"name": "high", "approval_scope": "run"}}, widest="always")}
        assert not offered[("allow", "always")]["enabled"]
        assert approvals.answer("1-1-3", "allow", "run", runs=run,
                                out=lines.append)["scope"] == "run"
        assert approvals.privacy_for(tmp_path / "app") == []
        with pytest.raises(ValueError):
            approvals.remember(tmp_path / "app", privacy=["privacy:a b@x.example"])
    finally:
        stop.set()


def test_the_web_and_the_app_list_and_forget_it():
    webui = pc.load("webui_privacy_writes", "webui.py")
    assert webui.REMEMBERED_ENTRY.fullmatch("privacy:ticket@api.github.com")
    assert not webui.REMEMBERED_ENTRY.fullmatch("privacy:ticket@*.github.com")
    assert '["privacy_warnings", N_("allowed")]' in (pc.ROOT / "sandbox/web/app.js").read_text()
    from backend_source import backend_source
    backend = backend_source()
    assert '("privacy-warning", "privacy_warnings")' in backend


# --- the throttle: refused writes pause the run's checked writes ---------------------------------------------------------

def test_three_refusals_in_five_minutes_pause_the_checked_writes_and_say_until_when(world):
    world.start(asker=Asker(decision="deny"))
    clock = Clock()
    throttle = throttled(world, clock)
    for number in range(2):
        message = refused(world.send("api.github.com", "/repos/a/b/issues", {"body": f"try {number} {CODENAME}"}))
        assert "paused" not in message
        clock.now += 60
    message = refused(world.send("api.github.com", "/repos/a/b/issues", {"body": f"try 3 {CODENAME}"}))
    until = rt.utc_stamp(clock.now + rt.PRIVACY_PAUSE)
    assert message.endswith(f"Writes are paused until {until}: 3 writes or pushes were refused by the privacy check "
                            "within 5 minutes. Every write and push it covers is refused until then, unread; the user "
                            "can lift it (sandbox-ai net resume-writes).")
    pauses = world.records(until=lambda r: r.get("event") == "privacy-pause")
    assert len(pauses) == 1 and pauses[0]["until"] == until and pauses[0]["refused"] == 3
    # every further checked write is refused unread, also a clean one, without naming any rule
    world.seen.clear()
    clock.now += 60
    for body in ({"body": "a clean text"}, {"body": f"again {CODENAME}"}, {"text": TICKET}):
        message = refused(world.send("api.github.com", "/repos/a/b/issues", body))
        assert message == (f"sandbox-ai: privacy: this issue to api.github.com was not sent and not checked: the "
                           f"run's writes are paused until {until} (3 writes or pushes were refused by the privacy "
                           "check within 5 minutes). Do not try variants of the text; change what the refusals named, wait, or ask "
                           "the user to lift the pause (sandbox-ai net resume-writes).")
    assert world.seen == [] and "codename" not in message
    assert world.last()["privacy"] == {"host": "api.github.com", "kind": "issue", "decision": "paused",
                                       "findings": [], "paused_until": until}
    # told once: the pause is one record (safeguards: its own kind, an error); the paused refusals are no more records
    found = safeguards.from_connection(pauses[0], "run-1", safeguards.Redactor())
    assert found["kind"] == "privacy-pause" and found["level"] == "error" and until in found["what"]
    assert "(the last: issue to api.github.com)" in found["why"]
    assert "sandbox-ai net resume-writes" in found["fix"]
    assert safeguards.from_connection(world.last(), "run-1", safeguards.Redactor()) is None
    assert len(world.records(until=lambda r: r.get("event") == "privacy-pause")) == 1
    # reads, the provider and hosts the check does not cover go on
    assert world.send("api.github.com", "/repos/a/b/issues", b"", method="GET", headers=()).startswith(b"HTTP/1.1 200")
    assert world.send(PROVIDER, "/v1/messages", {"messages": []}).startswith(b"HTTP/1.1 200")
    assert world.send("gitea.home.lan", "/api/x", {"body": CODENAME}).startswith(b"HTTP/1.1 200")
    # its end: writes are checked again, and the count begins anew
    clock.now += rt.PRIVACY_PAUSE
    assert world.send("api.github.com", "/repos/a/b/issues", {"body": "a clean text"}).startswith(b"HTTP/1.1 200")
    assert world.records(until=lambda r: r.get("event") == "privacy-resume")[-1]["by"] == "its end"
    assert throttle.paused() is None


def test_refusals_spread_beyond_the_window_do_not_pause(world):
    world.start()
    clock = Clock()
    throttled(world, clock)
    for number in range(5):
        message = refused(world.send("api.github.com", "/repos/a/b/issues", {"body": f"{number} {CODENAME}"}))
        assert "paused" not in message, number
        clock.now += rt.PRIVACY_THROTTLE[1] / 2 + 1
    assert world.records(until=lambda r: r.get("event") == "privacy-pause") == []


def test_a_humans_no_and_a_question_nobody_answered_do_not_count(world):
    world.start(asker=Asker(decision="deny"))
    throttled(world, Clock())
    for _ in range(5):
        assert "not approved" in refused(world.send("api.github.com", "/markdown", {"text": TICKET}))
    assert world.send("api.github.com", "/markdown", {"text": "clean"}).startswith(b"HTTP/1.1 200")


def test_the_human_lifts_the_pause(world, tmp_path):
    world.start()
    clock = Clock()
    throttled(world, clock)
    for _ in range(3):
        refused(world.send("api.github.com", "/repos/a/b/issues", {"body": CODENAME}))
    run_dir = world.proxy.server.run_dir
    state = rt.privacy_pause_state(run_dir)
    assert state is None or state["pauses"] == 1  # (the clock of the test is ahead of the wall clock)
    clock.now += 1
    answer = rt.resume_writes(run_dir, clock=clock)
    assert set(answer) == {"was"}
    assert world.send("api.github.com", "/repos/a/b/issues", {"body": "clean"}).startswith(b"HTTP/1.1 200")
    resumed = world.records(until=lambda r: r.get("event") == "privacy-resume")
    assert resumed[-1]["by"] == "the human (sandbox-ai net resume-writes)"
    # a lift before a later pause does not lift that one
    clock.now += 10
    for _ in range(3):
        refused(world.send("api.github.com", "/repos/a/b/issues", {"body": CODENAME}))
    assert "paused until" in refused(world.send("api.github.com", "/repos/a/b/issues", {"body": "clean"}))
    with pytest.raises(ValueError, match="without the connection proxy"):
        rt.resume_writes(tmp_path / "none")


def test_the_pause_state_reads_only_a_pause_that_lasts_and_never_through_a_link(tmp_path):
    later = rt.utc_stamp(time.time() + 600)
    (tmp_path / rt.PRIVACY_PAUSE_FILE).write_text(json.dumps({"paused": True, "until": later, "pauses": 2}))
    assert rt.privacy_pause_state(tmp_path) == {"until": later, "pauses": 2}
    (tmp_path / rt.PRIVACY_PAUSE_FILE).write_text(json.dumps({"paused": True, "until": rt.utc_stamp(time.time() - 1)}))
    assert rt.privacy_pause_state(tmp_path) is None
    (tmp_path / rt.PRIVACY_PAUSE_FILE).unlink()
    (tmp_path / "elsewhere").write_text(json.dumps({"paused": True, "until": later}))
    (tmp_path / rt.PRIVACY_PAUSE_FILE).symlink_to(tmp_path / "elsewhere")
    assert rt.privacy_pause_state(tmp_path) is None


def test_the_pre_check_is_refused_while_the_writes_are_paused(world):
    world.start()
    clock = Clock()
    throttled(world, clock)
    precheck = rt.Precheck(world.proxy.server)
    assert precheck.answer(f"a {CODENAME}".encode())["findings"][0]["id"] == "codename-orca"  # (does not count)
    for _ in range(3):
        refused(world.send("api.github.com", "/repos/a/b/issues", {"body": CODENAME}))
    answer = precheck.answer(b"anything")
    assert not answer["ok"] and answer["refused"].startswith("the run's writes are paused until ")
    assert answer["findings"] == []


def test_activity_says_the_pause_and_its_end(world):
    world.start()
    clock = Clock()
    throttled(world, clock)
    for _ in range(4):
        refused(world.send("api.github.com", "/repos/a/b/issues", {"body": CODENAME}))
    clock.now += rt.PRIVACY_PAUSE
    world.send("api.github.com", "/repos/a/b/issues", {"body": "clean"})
    world.records(until=lambda r: r.get("event") == "privacy-resume")
    shown = [e["summary"] for e in activity.Connections(world.log.parent, world.log.name).poll([1 << 20], time.time())]
    assert any(s.startswith("PAUSED by the privacy check: the run's checked writes and pushes until ")
               and s.endswith("the last: issue to api.github.com)") for s in shown), shown
    assert any(s.startswith("REFUSED (writes paused): issue to api.github.com") for s in shown), shown
    assert any(s.startswith("writes checked again: the pause ended (its end)") for s in shown), shown


# --- the cost: every write's body is now scanned --------------------------------------------------------------------------

def test_the_cost_of_a_checked_write_is_bounded(world, capsys):
    """A small write (an API call of a few hundred bytes) costs the proxy a few milliseconds more than unchecked; the
    body read is bounded (PUBLISH_LIMIT) and so is the text checker's work (PUBLISH_TEXTS texts)."""
    body = {"query": "list the open tasks", "filters": {"state": "open", "labels": ["bug", "ui"]}, "page": 2}

    def timed(checker, count=15):
        world.start(checker=checker, asker=None)
        times = []
        for _ in range(count):
            started = time.perf_counter()
            assert world.send("api.github.com", "/search", body).startswith(b"HTTP/1.1 200")
            times.append(time.perf_counter() - started)
        return sorted(times)[count // 2]
    without, with_ = timed(False), timed(True)
    with capsys.disabled():
        print(f"\nmedian write: {without * 1000:.1f} ms unchecked, {with_ * 1000:.1f} ms checked "
              f"(+{(with_ - without) * 1000:.1f} ms)")
    assert with_ - without < 0.05, (with_, without)


# --- the setting: option, default, project file, modes, summary, doctor -------------------------------------------------

launcher = pc.load("agent_sandbox_privacy_writes", "agent_sandbox.py")
net = pc.load("net_privacy_writes", "net.py")
modes = pc.load("modes_privacy_writes", "modes.py")


@pytest.fixture
def host(tmp_path, monkeypatch):
    home = tmp_path / "host-home"
    (home / ".config" / "sandbox-ai").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    return home


def dry_run(host, *options, cwd=None):
    """The real entry point's dry run (./sandbox-ai AGENT ... -n): its plan, as JSON."""
    import subprocess
    env = {**os.environ, "HOME": str(host), "XDG_CONFIG_HOME": str(host / ".config")}
    work = cwd or host / "work"
    work.mkdir(exist_ok=True)
    done = subprocess.run([sys.executable, "-I", str(pc.ROOT / "sandbox/main.py"), "claude", "--workspace", str(work),
                           *options, "-n"], env=env, cwd=str(work), capture_output=True, text=True, timeout=120)
    return done


def test_the_option_the_default_and_the_project_file_choose_it(host, tmp_path):
    plan = dry_run(host)
    assert plan.returncode == 0, plan.stderr
    assert json.loads(plan.stdout)["privacy_writes"] == "every"  # the default
    (host / ".config/sandbox-ai/defaults.json").write_text(json.dumps({"version": 1, "privacy_writes": "publish"}))
    assert json.loads(dry_run(host).stdout)["privacy_writes"] == "publish"  # your default
    assert json.loads(dry_run(host, "-pw", "every").stdout)["privacy_writes"] == "every"  # the option wins
    project = tmp_path / "project"
    project.mkdir()
    (project / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "claude", "options": ["--privacy-writes", "every"]}))
    import subprocess
    env = {**os.environ, "HOME": str(host), "XDG_CONFIG_HOME": str(host / ".config")}
    trusted = subprocess.run([sys.executable, "-I", str(pc.ROOT / "sandbox/main.py"), "wizard", "trust",
                              str(project / ".sandbox-ai.json")], env=env, input="y\n", capture_output=True, text=True,
                             timeout=60)
    assert trusted.returncode == 0, trusted.stderr
    plan = dry_run(host, cwd=project)
    assert plan.returncode == 0, plan.stderr
    assert json.loads(plan.stdout)["privacy_writes"] == "every"  # a trusted project file's option wins over yours
    (host / ".config/sandbox-ai/defaults.json").write_text(json.dumps({"version": 1, "privacy_writes": "sometimes"}))
    refused_start = dry_run(host)
    assert refused_start.returncode != 0 and "privacy_writes is one of every, publish" in refused_start.stderr


def test_defaults_set_checks_the_value(host):
    import subprocess
    env = {**os.environ, "HOME": str(host), "XDG_CONFIG_HOME": str(host / ".config")}
    cli = [sys.executable, "-I", str(pc.ROOT / "sandbox/main.py"), "defaults"]
    done = subprocess.run([*cli, "set", "privacy_writes", "publish"], env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    shown = subprocess.run([*cli, "show", "--json"], env=env, capture_output=True, text=True)
    data = json.loads(shown.stdout)
    assert data["values"]["privacy_writes"] == "publish" if "values" in data else "publish" in shown.stdout
    assert "privacy_writes" in shown.stdout and '"every"' in shown.stdout  # the choices (describe)
    bad = subprocess.run([*cli, "set", "privacy_writes", "never"], env=env, capture_output=True, text=True)
    assert bad.returncode != 0 and "privacy_writes is one of every, publish" in bad.stderr


def test_high_and_paranoid_hold_every_and_refuse_publish(host):
    for mode in ("high", "paranoid"):
        plan = dry_run(host, "--mode", mode)
        assert plan.returncode == 0, plan.stderr
        assert json.loads(plan.stdout)["privacy_writes"] == "every", mode
        refused_start = dry_run(host, "--mode", mode, "--privacy-writes", "publish")
        assert refused_start.returncode != 0 and "--privacy-writes=publish widens the security mode" in \
            refused_start.stderr, mode
    (host / ".config/sandbox-ai/defaults.json").write_text(json.dumps({"version": 1, "privacy_writes": "publish"}))
    assert json.loads(dry_run(host, "--mode", "high").stdout)["privacy_writes"] == "every"  # never weaker
    assert modes.SWITCH["privacy_writes"][0] == "restart"
    assert launcher.PRIVACY_WRITES == rt.PRIVACY_WRITES


def test_the_summary_and_doctor_say_it(host, tmp_path):
    a = launcher.parse_args(["claude", "--workspace", str(tmp_path), "--privacy-writes", "publish"])
    a.run_id, a.start_name = "claude-1", "n"
    assert "privacy check public (writes: publish)" in launcher.start_summary(a)
    a = launcher.parse_args(["claude", "--workspace", str(tmp_path), "--no-proxy"])
    a.run_id, a.start_name = "claude-1", "n"
    assert "writes:" not in launcher.start_summary(a)
    doctor = pc.load("doctor_privacy_writes", "doctor.py")
    level, _, text, _ = doctor.check_privacy_rules(tmp_path)
    assert level == "ok" and text.endswith("; writes: every")
    (host / ".config/sandbox-ai/defaults.json").write_text(json.dumps({"version": 1, "privacy_writes": "publish"}))
    assert doctor.check_privacy_rules(tmp_path)[2].endswith("; writes: publish (defaults privacy_writes)")


def test_what_is_allowed_always_reaches_the_supervisor(host, tmp_path):
    work = tmp_path / "app"
    work.mkdir()
    loaded = launcher.load_approvals_module()
    loaded.remember(work, privacy=["privacy:ticket@api.github.com"], details={"question": "1-1-1"})
    a = launcher.parse_args(["claude", "--workspace", str(work)])
    launcher.apply_remembered_approvals(a)
    assert a.privacy_allowed == ["privacy:ticket@api.github.com"]
    assert loaded.privacy_for(tmp_path / "other") == []


def test_the_question_is_offered_once_run_and_always_in_the_lists(run):
    """approvals.choices (the app's and the web's buttons): once, for the run, always (remembers ...), block."""
    asked = question(run, "1-1-9")
    shown = {(c["decision"], c["scope"]): c for c in approvals.choices(asked, widest="always")}
    assert [k for k, c in shown.items() if c["enabled"]] == [("allow", "once"), ("allow", "run"),
                                                             ("allow", "always"), ("deny", "run")]
    assert approvals.describe(asked).startswith("send this write to api.github.com despite privacy warnings "
                                                "(POST https://api.github.com/markdown): line 1 of text [ticket]")


# --- lifting the pause: the control socket and sandbox-ai net ---------------------------------------------------------

def test_net_shows_the_pause_and_resume_writes_lifts_it(tmp_path):
    import shutil
    import socket
    import tempfile
    proxy_run = tmp_path / "proxy-run"
    proxy_run.mkdir()
    until = rt.utc_stamp(time.time() + 600)
    (proxy_run / rt.PRIVACY_PAUSE_FILE).write_text(json.dumps({"paused": True, "until": until, "pauses": 1}))
    directory = Path(tempfile.mkdtemp(prefix="ctl-", dir="/tmp"))
    stop = threading.Event()
    network = rt.RuntimeNetwork({}, None, lambda rules: None)
    threading.Thread(target=rt.control_server, args=(str(directory / "c.sock"), network, stop, ()),
                     kwargs={"proxy_run": proxy_run}, daemon=True).start()
    try:
        for _ in range(200):
            if (directory / "c.sock").exists():
                break
            time.sleep(0.02)

        def request(op):
            with socket.socket(socket.AF_UNIX) as client:
                client.connect(str(directory / "c.sock"))
                client.sendall((json.dumps({"op": op}) + "\n").encode())
                return json.loads(client.makefile("r").readline())
        shown = request("show")
        assert shown["privacy_pause"] == {"until": until, "pauses": 1}
        lines = []
        net.show(shown, lines.append, run="claude-1a2b3c4d")
        assert any(f"writes paused by the privacy check until {until}" in line for line in lines), lines
        assert any("sandbox-ai net resume-writes claude-1a2b3c4d" in line for line in lines)
        said = []
        net.show(shown, said.append, run="claude-1", as_json=True)
        assert json.loads(said[0])["privacy_pause"]["until"] == until
        answer = request("resume-writes")
        assert answer["ok"] and answer["was"] == {"until": until, "pauses": 1}
        assert json.loads((proxy_run / rt.PRIVACY_RESUME_FILE).read_text())["time"] > 0
    finally:
        stop.set()
        shutil.rmtree(directory, ignore_errors=True)
    assert "net resume-writes" in net.WIDENING and "net resume-writes" in net.STOPPED_HINTS
    assert "resume-writes" in net.__doc__


def test_a_mode_change_names_it_as_a_part_of_the_restart():
    mode_cmd = pc.load("mode_cmd_privacy_writes", "mode_cmd.py")
    record = {"run": "claude-1", "name": "n"}
    _, restart = mode_cmd.parts("medium", "medium", "medium", {"privacy_writes": "every", "mode_live": {}},
                                {"privacy_writes": "publish", "mode_live": {}}, [], record)
    assert {"key": "privacy_writes", "text": "the writes the privacy check asks about: every instead of publish",
            "value": "every"} in restart


def test_sandbox_ai_net_resume_writes_end_to_end(tmp_path, monkeypatch):
    """`sandbox-ai net show|resume-writes RUN` (net.main, as the command line runs it) against a registered run whose
    supervisor is a real control_server: the pause shown, lifted, said."""
    import shutil
    import tempfile
    short = Path(tempfile.mkdtemp(prefix="net-", dir="/tmp"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(short))
    run = net.launcher().runs_dir() / "codex-1234abcd"
    run.mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({"run": "codex-1234abcd", "agent": "codex", "pid": os.getpid(),
                                              "workspace": str(tmp_path / "app"), "session_dir": str(tmp_path),
                                              "started": "now", "session": None}))
    proxy_run = tmp_path / "proxy-run"
    proxy_run.mkdir()
    until = rt.utc_stamp(time.time() + 600)
    (proxy_run / rt.PRIVACY_PAUSE_FILE).write_text(json.dumps({"paused": True, "until": until, "pauses": 1}))
    stop = threading.Event()
    network = rt.RuntimeNetwork({"loopback": []}, tmp_path / "allow.json", lambda rules: None)
    thread = threading.Thread(target=rt.control_server, args=(run / "control.sock", network, stop),
                              kwargs={"proxy_run": proxy_run}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while not (run / "control.sock").exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        lines = []
        assert net.main(["show", "codex-1234abcd"], out=lines.append) == 0
        assert any(f"writes paused by the privacy check until {until}" in line for line in lines), lines
        lines = []
        assert net.main(["resume-writes", "codex-1234abcd"], out=lines.append) == 0
        assert lines == [f"codex-1234abcd: the pause of its writes (until {until}) is lifted: they are checked again"]
        assert (proxy_run / rt.PRIVACY_RESUME_FILE).exists()
        (proxy_run / rt.PRIVACY_PAUSE_FILE).write_text(json.dumps({"paused": False}))
        lines = []
        assert net.main(["resume-writes"], out=lines.append) == 0  # (the only run)
        assert lines == ["codex-1234abcd: its writes were not paused (a pause is lifted all the same)"]
    finally:
        stop.set()
        thread.join(5)
        shutil.rmtree(short, ignore_errors=True)


# --- pushes: counted with the writes, paused with them (lead's gap, 2026-11-27) ----------------------------------------

from test_proxy import pki  # noqa: E402,F401  (fixture)
tp = pc.tp

OWN = {"pattern": [{"id": "codename-orca", "regex": r"(?i)\borca-7\b", "severity": "block",
                    "reason": "codename of an invented product"}], "allow": []}


@pytest.fixture
def pushes(tmp_path, pki):
    """A Git server behind the real proxy with the real push checker AND the real text checker (privacy.py serve on
    one push.json, mode always: this loopback server counts as a public one), the human's own rules (OWN), and the
    run's throttle on a test clock."""
    import subprocess
    root = tmp_path / "server"
    (root / "repo.git").mkdir(parents=True)
    tp.git("init", "--bare", "-q", str(root / "repo.git"))
    tp.git("config", "http.receivepack", "true", cwd=root / "repo.git")
    upstream = tp.serve(type("H", (tp.GitHandler,), {"root": root}))
    work = tmp_path / "work"
    work.mkdir()
    identity = ["-c", "user.name=Tester", "-c", "user.email=tester@example.org"]
    tp.git("init", "-q", "-b", "main", cwd=work)
    (work / "README.md").write_text("hello\n")
    tp.git("add", ".", cwd=work)
    tp.git(*identity, "commit", "-q", "-m", "first", cwd=work)
    tp.git("branch", "clean", cwd=work)
    (tmp_path / "push.json").write_text(json.dumps({"mode": "always", "own_hosts": [],
                                                     "workspaces": [{"path": str(work), "rules": OWN}]}))
    made = [subprocess.Popen([sys.executable, "-I", str(pc.ROOT / "sandbox/privacy.py"), "serve",
                              str(tmp_path / "push.json")], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            for _ in range(2)]
    config = {"push_check": True}

    class Pushes:
        clock = Clock()

        def start(self, **more):
            self.proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1], {**config, **more}, checker=made[0])
            self.proxy.server.text_checker = rt.TextChecker(made[1])
            self.proxy.server.privacy_throttle_ = rt.PrivacyThrottle(self.proxy.server, clock=self.clock,
                                                                     run_dir=self.proxy.server.run_dir)
            self.url = f"http://127.0.0.1:{self.proxy.port}/repo.git"
            return self

        def commit(self, text, branch="main"):
            tp.git("checkout", "-q", branch, cwd=work)
            (work / "notes.txt").write_text(text + "\n")
            tp.git("add", ".", cwd=work)
            tp.git(*identity, "commit", "-q", "-m", "notes", cwd=work)

        def push(self, branch="main"):
            return tp.git("-c", "core.hooksPath=/dev/null", "push", "--no-verify", "-f", self.url, branch, cwd=work)

        def write(self, text):
            import http.client
            client = http.client.HTTPConnection("127.0.0.1", self.proxy.port, timeout=30)
            try:
                client.request("POST", "/api/notes", body=json.dumps({"text": text}),
                               headers={"Content-Type": "application/json", "Host": "127.0.0.1"})
                answer = client.getresponse()
                return answer.status, answer.read().decode("utf-8", "replace")
            finally:
                client.close()

        def records(self, event):
            return [r for r in self.proxy.records(1.0, until=lambda r: r.get("event") == event)
                    if r.get("event") == event]
    world_ = Pushes()
    world_.work, world_.server = work, root / "repo.git"
    yield world_
    world_.proxy.close()
    upstream.shutdown()
    for process in made:
        process.stdin.close()
        process.wait(5)


def test_refused_pushes_and_writes_count_together_and_the_pause_refuses_a_push_in_gits_words(pushes):
    p = pushes.start()
    p.commit("ship orca-7 now")
    first = p.push()
    assert first.returncode != 0 and "[codename-orca]" in first.stderr and "paused" not in first.stderr
    status, body = p.write("about orca-7")  # a write between the pushes counts the same
    assert status == 403 and "[codename-orca]" in body
    p.clock.now += 60
    third = p.push()
    until = rt.utc_stamp(p.clock.now + rt.PRIVACY_PAUSE)
    assert third.returncode != 0 and f"Writes are paused until {until}: 3 writes or pushes were refused" in third.stderr
    pause, = p.records("privacy-pause")
    assert pause["kind"] == "push" and pause["refused"] == 3 and pause["host"] == "127.0.0.1"
    # paused: a clean push is refused unread - as git's error text, the refs "refused by the sandbox-ai privacy check"
    before = tp.git("rev-parse", "--verify", "-q", "clean", cwd=p.server).stdout
    clean = p.push("clean")
    assert clean.returncode != 0
    assert (f"remote: sandbox-ai: privacy: this push to 127.0.0.1 was not sent and not checked: the run's writes are "
            f"paused until {until} (3 writes or pushes were refused by the privacy check within 5 minutes). Do not "
            "try variants of the text; change what the refusals named, wait, or ask the user to lift the pause "
            "(sandbox-ai net resume-writes).") in clean.stderr, clean.stderr
    assert "clean -> clean (refused by the sandbox-ai privacy check)" in clean.stderr
    assert "codename" not in clean.stderr
    assert tp.git("rev-parse", "--verify", "-q", "clean", cwd=p.server).stdout == before  # nothing reached it
    paused = [r for r in p.proxy.records(1.0) if isinstance(r.get("push"), dict) and r["push"].get("paused")]
    assert paused and paused[-1]["push"]["paused"] == until
    # told once: the pause names the push; the paused push is no safeguard of its own; Activity says it
    found = safeguards.from_connection(pause, "run-1", safeguards.Redactor())
    assert found["kind"] == "privacy-pause" and "(the last: push to 127.0.0.1)" in found["why"]
    assert found["details"]["last"] == "push"
    assert safeguards.from_connection(paused[-1], "run-1", safeguards.Redactor()) is None
    shown = [e["summary"] for e in activity.Connections(p.proxy.log.parent, p.proxy.log.name).poll([1 << 20],
                                                                                                    time.time())]
    assert any(s.startswith("push REFUSED (writes paused): refs/heads/clean") for s in shown), shown
    assert any("the last: push to 127.0.0.1)" in s for s in shown), shown
    # a write is paused too
    status, body = p.write("a clean note")
    assert status == 403 and "was not sent and not checked" in body
    # lifted by the human (sandbox-ai net resume-writes): the clean push goes through, checked
    p.clock.now += 1
    rt.resume_writes(p.proxy.server.run_dir, clock=p.clock)
    done = p.push("clean")
    assert done.returncode == 0, done.stderr
    assert len(p.records("privacy-pause")) == 1


def test_a_push_refused_for_a_built_in_finding_counts_too_a_humans_no_does_not(pushes):
    """One count for "the privacy check refused it": the built-in rules (a token) as the human's own."""
    p = pushes.start()
    for number in range(3):
        p.commit(f"token {tp.TOKEN} {number}")
        refused_push = p.push()
        assert refused_push.returncode != 0
    assert "paused until" in refused_push.stderr and len(p.records("privacy-pause")) == 1


def test_pushes_spread_beyond_the_window_do_not_pause_and_publish_holds_the_throttle_too(pushes):
    p = pushes.start(privacy_writes="publish")  # (which warnings are asked: the throttle is the same)
    for number in range(4):
        p.commit(f"orca-7 try {number}")
        assert "paused" not in p.push().stderr, number
        p.clock.now += rt.PRIVACY_THROTTLE[1] / 2 + 1
    assert p.records("privacy-pause") == []
    p.clock.now += 1000
    for number in range(3):
        p.commit(f"orca-7 again {number}")
        last = p.push()
    assert "paused until" in last.stderr


def test_a_paused_run_still_pushes_to_a_host_the_check_does_not_cover(pushes, monkeypatch):
    p = pushes.start()
    p.proxy.server.privacy_throttle_.until = p.clock.now + 600
    p.proxy.server.privacy_throttle_.since = p.clock.now
    monkeypatch.setattr(p.proxy.server.text_checker, "checked", lambda host: False)
    assert p.push("clean").returncode == 0  # (your own Git server, a private network: no pause there either)
    monkeypatch.setattr(p.proxy.server.text_checker, "checked", lambda host: (_ for _ in ()).throw(ValueError("x")))
    assert "was not sent and not checked" in p.push("main").stderr  # no answer: held (fail closed)


def test_writes_sent_at_once_learn_no_more_rules_than_the_throttle_lets_through(world):
    """Review 24h (1): writes sent at once all pass the pause's check before the first is answered (the text checker
    takes one at a time; a large text takes seconds). Past the third refusal each must get the pause's text, never the
    rule's id and reason: else an agent learns a blocking pattern by trying variants in parallel."""
    world.start()
    throttled(world, Clock())
    checker, many = world.proxy.server.text_checker, 8
    ask, gate = checker.ask, threading.Barrier(many, timeout=20)

    def slow(request):
        gate.wait()  # (every write has passed the pause's check before the checker answers the first)
        return ask(request)
    checker.ask = slow
    answers = [None] * many

    def send(number):
        answers[number] = refused(world.send("api.github.com", "/repos/a/b/issues", {"body": f"try {number} {CODENAME}"}))
    threads = [threading.Thread(target=send, args=(number,)) for number in range(many)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    naming = [answer for answer in answers if "codename-orca" in answer]
    assert len(naming) == rt.PRIVACY_THROTTLE[0], answers
    paused = [answer for answer in answers if "was not sent and not checked: the run's writes are paused" in answer]
    assert len(paused) == many - rt.PRIVACY_THROTTLE[0], answers


def test_a_push_checked_while_the_pause_began_names_no_rule(pushes):
    """Review 24h (1), the push's side: a push the checker refused after writes sent with it began the pause gets the
    pause's text in git's words, not the rule it met."""
    p = pushes.start()
    p.commit("ship orca-7 now")
    server = p.proxy.server
    ask = server.ask_checker

    def meanwhile(request, *pack):  # (pack: the pushed pack the proxy hands the checker)
        verdict = ask(request, *pack)
        for _ in range(rt.PRIVACY_THROTTLE[0]):  # (writes sent at the same time were refused meanwhile)
            server.privacy_throttle_.refused("127.0.0.1", "issue")
        return verdict
    server.ask_checker = meanwhile
    refused_push = p.push()
    assert refused_push.returncode != 0
    assert "codename" not in refused_push.stderr and "orca" not in refused_push.stderr, refused_push.stderr
    assert "this push to 127.0.0.1 was not sent and not checked: the run's writes are paused until" in \
        refused_push.stderr, refused_push.stderr
    assert len(p.records("privacy-pause")) == 1


class ManyWarnings:
    """A text checker that finds the warnings of IDS (each of the human's own rules) in every write."""

    def __init__(self, ids):
        self.ids = list(ids)

    def checked(self, host):
        return True

    def ask(self, request):
        return {"findings": [{"id": rule, "severity": "warn", "reason": "an invented rule", "line": 1,
                              "label": "body", "shown": "a line"} for rule in self.ids]}


def test_for_the_run_of_many_warnings_does_not_cover_a_rule_more(world):
    """Review 24h (5): "for the run" covers later texts with warnings of THESE rules to this host (the broker's key);
    a text with one rule more is asked again. The key took the rules' ids joined and cut at 200 characters: past
    them a rule more had the same key, and passed unasked."""
    asker = Asker(decision="allow", scope="run")
    world.start(asker=asker)
    ids = [f"own-rule-{number:02d}-{'x' * 20}" for number in range(9)]  # (nine ids: 260 characters joined)
    world.proxy.server.text_checker = ManyWarnings(ids)
    assert world.send("api.github.com", "/markdown", {"text": "one"}).startswith(b"HTTP/1.1 200")
    world.proxy.server.text_checker = ManyWarnings([*ids, "zz-one-more"])
    assert world.send("api.github.com", "/markdown", {"text": "two"}).startswith(b"HTTP/1.1 200")
    (_, first), (_, second) = asker.questions
    assert rt.ApprovalBroker.key("http", first) != rt.ApprovalBroker.key("http", second), \
        "a warning of another rule would pass under the first answer"
