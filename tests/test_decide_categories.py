"""One decision per kind of question instead of one per item (--decide CATEGORY=ask|allow|deny): young package
versions, brand-new packages and pushes. The real connection proxy with the package guard (the fake registries of
test_package_guard.py), the real privacy check for a git push and for a publishing write, the supervisor's broker and
control op for the live change. Every package name and text here is invented.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_package_guard as tpg  # noqa: E402
import test_proxy as tp  # noqa: E402
from test_package_guard import Asker, needs_openssl, stamp, world as package_world  # noqa: E402,F401
from test_proxy import git, git_setup, pki  # noqa: E402,F401
from test_publish_check import TICKET, refused, world as publish_world  # noqa: E402,F401
from test_egress_dlp import Asker as PublishAsker  # noqa: E402

rt = tp.rt
MANY = 100


@pytest.fixture(autouse=True)
def many_young_packages(monkeypatch):
    """The fake npm registry knows MANY packages, each with one version released 2 days ago."""
    original = tpg.registry_answers

    def answers():
        found = original()
        for number in range(MANY):
            name = f"young-{number}"
            document = {"name": name, "time": {"created": stamp(900), "modified": stamp(2), "1.0.0": stamp(2)},
                        "versions": {"1.0.0": {}}}
            found[("registry.npmjs.org", f"/{name}")] = (200, "application/json", json.dumps(document).encode())
        return found
    monkeypatch.setattr(tpg, "registry_answers", answers)


def download(world, number):
    name = f"young-{number}"
    world.send("registry.npmjs.org", f"/{name}")  # the agent's own metadata request first
    return world.send("registry.npmjs.org", f"/{name}/-/{name}-1.0.0.tgz")


# --- the setting itself ----------------------------------------------------------------------------------------

def test_decide_settings_take_the_known_categories_and_values_only():
    assert rt.DECIDE_CATEGORIES == ("young-packages", "new-packages", "pushes", "proxy-requests", "embedded-urls",
                                    "relays", "exfil", "untrusted-certs", "revocation", "address-names", "parse-safety", "canaries", "xss",
                                    "sqli",
                                    "path-traversal",
                                    "command-injection", "destructive-http", "destructive-sql", "test-actions")
    assert rt.DECIDE_VALUES == ("ask", "allow", "deny")
    assert rt.decide_settings({"pushes": "allow", "young-packages": "deny"}) == {"pushes": "allow",
                                                                                 "young-packages": "deny"}
    assert rt.decide_settings({}) == {}
    for bad in ({"pushes": "maybe"}, {"everything": "allow"}, {"pushes": True}, ["pushes"], "pushes=allow",
                {"pushes": "ALLOW"}):
        with pytest.raises(ValueError):
            rt.decide_settings(bad)


# --- young packages: a hundred pass without a question, or are refused without one ------------------------------------

@needs_openssl
def test_a_hundred_young_packages_pass_without_one_question_and_each_is_recorded(package_world):
    asker = Asker("deny")  # would refuse any question: none must be asked
    package_world.start(asker=asker, decide={"young-packages": "allow"})
    for number in range(MANY):
        assert download(package_world, number).startswith(b"HTTP/1.1 200"), number
    assert asker.questions == []
    records = package_world.records(lambda r: r.get("package", {}).get("version") == "1.0.0" and r.get("event") == "http")
    passed = [r for r in records if r["package"]["name"].startswith("young-")]
    assert len(passed) == MANY
    one = passed[0]
    assert one["package"]["decided"] == "young-packages=allow"
    assert one["approval"]["decision"] == "allow" and one["approval"]["decide"] == "young-packages"
    assert "--decide young-packages=allow" in one["approval"]["reason"]


@needs_openssl
def test_a_hundred_young_packages_are_refused_without_a_question_naming_the_setting(package_world):
    asker = Asker("allow")
    package_world.start(asker=asker, decide={"young-packages": "deny"})
    for number in range(MANY):
        refused = download(package_world, number)
        assert refused.startswith(b"HTTP/1.1 403"), number
        assert b"--decide young-packages=deny" in refused and b"released 2 days ago" in refused
    assert asker.questions == []
    denied = package_world.records(lambda r: r.get("event") == "denied" and r.get("package", {}).get("name", "").startswith("young-"))
    assert len(denied) == MANY and denied[0]["approval"] == {
        "decision": "deny", "scope": "run", "decide": "young-packages",
        "reason": "refused without a question: --decide young-packages=deny"}
    assert denied[0]["rule"] == "min-age"


@needs_openssl
def test_ask_is_what_happens_today(package_world):
    asker = Asker("deny")
    package_world.start(asker=asker, decide={"young-packages": "ask", "pushes": "allow"})
    assert download(package_world, 1).startswith(b"HTTP/1.1 403")
    assert len(asker.questions) == 1
    kind, details = asker.questions[0]
    assert kind == "http" and details["category"] == "young-packages"  # the question says which kind it is of


@needs_openssl
def test_a_known_malicious_version_is_never_covered(package_world):
    for setting in ("allow", "deny"):
        asker = Asker("deny")
        package_world.start(asker=asker, decide={"young-packages": setting, "new-packages": setting})
        refused = package_world.send("registry.npmjs.org", "/evil-pkg/-/evil-pkg-1.0.0.tgz")
        assert refused.startswith(b"HTTP/1.1 403") and b"MAL-2025-1" in refused, setting
        (kind, details), = asker.questions  # its own question, as before
        assert details["package"]["malicious"] == "MAL-2025-1" and "category" not in details
        assert b"--decide" not in refused
        asker.decision = "allow"
        assert package_world.send("registry.npmjs.org", "/evil-pkg/-/evil-pkg-1.0.0.tgz").startswith(b"HTTP/1.1 200")
        assert len(asker.questions) == 2  # asked again: an allow covers that one download only


@needs_openssl
def test_a_rulesets_deny_stays_stronger_than_allow(package_world):
    asker = Asker("allow")
    package_world.start({"min_age": "deny"}, asker=asker, decide={"young-packages": "allow"})
    package_world.send("registry.npmjs.org", "/left-pad")
    refused = package_world.send("registry.npmjs.org", "/left-pad/-/left-pad-1.3.2.tgz")
    assert refused.startswith(b"HTTP/1.1 403") and b"--decide" not in refused
    assert asker.questions == []


@needs_openssl
def test_deny_refuses_where_the_run_only_records_young_versions(package_world):
    """The mode lax records young versions instead of asking: an explicit deny still refuses them."""
    package_world.start({"min_age": "report"}, decide={"young-packages": "deny"})
    assert download(package_world, 3).startswith(b"HTTP/1.1 403")
    package_world.start({"min_age": "report"}, decide={"young-packages": "allow"})
    assert download(package_world, 3).startswith(b"HTTP/1.1 200")


@needs_openssl
def test_new_packages_are_their_own_category(package_world):
    """brand-new: first released 3 days ago, so young AND new; where new names are asked, both categories count."""
    def fetch(world):
        world.send("registry.npmjs.org", "/brand-new")
        return world.send("registry.npmjs.org", "/brand-new/-/brand-new-1.0.0.tgz")
    asker = Asker("deny")
    package_world.start({"new_names": "ask"}, asker=asker, decide={"young-packages": "allow"})
    assert fetch(package_world).startswith(b"HTTP/1.1 403")  # the name is still asked about
    (kind, details), = asker.questions
    assert details["category"] == "new-packages" and "only 3 days old" in details["reason"]
    assert "released 3 days ago" not in details["reason"]  # what was decided is not asked again
    asker = Asker("deny")
    package_world.start({"new_names": "ask"}, asker=asker, decide={"young-packages": "allow", "new-packages": "allow"})
    assert fetch(package_world).startswith(b"HTTP/1.1 200") and asker.questions == []
    package_world.start({"new_names": "ask"}, asker=Asker("allow"),
                        decide={"young-packages": "allow", "new-packages": "deny"})
    refused = fetch(package_world)
    assert refused.startswith(b"HTTP/1.1 403") and b"--decide new-packages=deny" in refused


# --- live: the supervisor changes the run's decision, the proxy reads it without a restart -----------------------------

@needs_openssl
def test_a_live_change_is_read_by_the_next_request(package_world, tmp_path):
    asker = Asker("deny")
    package_world.start(asker=asker)
    server = package_world.proxy.server
    assert download(package_world, 1).startswith(b"HTTP/1.1 403") and len(asker.questions) == 1
    rt.write_decisions(server.run_dir, {"young-packages": "allow"})
    assert download(package_world, 2).startswith(b"HTTP/1.1 200") and len(asker.questions) == 1
    rt.write_decisions(server.run_dir, {"young-packages": "deny"})
    assert b"--decide young-packages=deny" in download(package_world, 3)
    rt.write_decisions(server.run_dir, {"young-packages": "ask"})
    assert download(package_world, 4).startswith(b"HTTP/1.1 403") and len(asker.questions) == 2
    # a damaged file changes nothing
    (Path(server.run_dir) / rt.DECIDE_FILE).write_text("{not json")
    assert download(package_world, 5).startswith(b"HTTP/1.1 403") and len(asker.questions) == 3


@needs_openssl
def test_a_version_that_passed_by_allow_is_judged_again_after_the_change(package_world):
    asker = Asker("deny")
    package_world.start(asker=asker, decide={"young-packages": "allow"})
    server = package_world.proxy.server
    assert download(package_world, 7).startswith(b"HTTP/1.1 200")
    rt.write_decisions(server.run_dir, {"young-packages": "ask"})
    assert package_world.send("registry.npmjs.org", "/young-7/-/young-7-1.0.0.tgz").startswith(b"HTTP/1.1 403")


# --- pushes ----------------------------------------------------------------------------------------------------------

def push_with_warning(g):
    (g["work"] / "notes.txt").write_text("WARN-ME\n")
    git("add", ".", cwd=g["work"])
    git(*g["identity"], "commit", "-q", "-m", "notes", cwd=g["work"])
    return git("push", g["url"], "main", cwd=g["work"])


def test_pushes_allow_removes_the_question_and_records_the_push(git_setup):
    g = git_setup
    asked = []
    g["proxy"].server.asker = lambda kind, details: asked.append((kind, details)) or {"decision": "deny"}
    g["proxy"].server.decide_start = {"pushes": "allow"}
    pushed = push_with_warning(g)
    assert pushed.returncode == 0, pushed.stderr
    assert asked == []
    push = [r["push"] for r in g["proxy"].records() if r.get("push")][-1]
    assert push["ok"] and push["approval"]["decision"] == "allow" and push["approval"]["decide"] == "pushes"
    assert "--decide pushes=allow" in push["approval"]["reason"]


def test_pushes_allow_keeps_every_other_guard(git_setup):
    """A blocking finding (a secret) is refused whatever the setting says."""
    g = git_setup
    g["proxy"].server.asker = lambda kind, details: {"decision": "allow", "scope": "once"}
    g["proxy"].server.decide_start = {"pushes": "allow"}
    (g["work"] / "config.py").write_text(f"TOKEN = '{tp.TOKEN}'\n")
    git("add", ".", cwd=g["work"])
    git(*g["identity"], "commit", "-q", "-m", "config", cwd=g["work"])
    assert git("push", g["url"], "main", cwd=g["work"]).returncode != 0


def test_pushes_deny_refuses_without_a_question_and_names_the_setting(git_setup):
    g = git_setup
    asked = []
    g["proxy"].server.asker = lambda kind, details: asked.append(kind) or {"decision": "allow", "scope": "once"}
    g["proxy"].server.decide_start = {"pushes": "deny"}
    pushed = push_with_warning(g)
    assert pushed.returncode != 0 and "--decide pushes=deny" in pushed.stderr
    assert asked == []
    push = [r["push"] for r in g["proxy"].records() if r.get("push")][-1]
    assert not push["ok"] and push["approval"]["decision"] == "deny" and push["approval"]["decide"] == "pushes"


def test_a_clean_push_needs_no_decision(git_setup):
    g = git_setup
    g["proxy"].server.decide_start = {"pushes": "deny"}
    assert git("push", g["url"], "main", cwd=g["work"]).returncode == 0


def test_a_push_asks_with_its_category(git_setup):
    g = git_setup
    asked = []
    g["proxy"].server.asker = lambda kind, details: asked.append((kind, details)) or {"decision": "deny"}
    push_with_warning(g)
    assert asked[0][0] == "push" and asked[0][1]["category"] == "pushes"


@needs_openssl
def test_a_publishing_write_with_a_warning_follows_the_pushes_decision(publish_world):
    asker = PublishAsker(decision="deny")
    publish_world.start(asker=asker, decide={"pushes": "allow"})
    assert publish_world.send("api.github.com", "/markdown", {"text": TICKET}).startswith(b"HTTP/1.1 200")
    assert asker.questions == []
    record = publish_world.last()
    assert record["approval"]["decision"] == "allow" and record["approval"]["decide"] == "pushes"
    assert record["privacy"]["approved"] is True
    publish_world.start(asker=asker, decide={"pushes": "deny"})
    message = refused(publish_world.send("api.github.com", "/markdown", {"text": TICKET}))
    assert "--decide pushes=deny" in message and asker.questions == []
    assert publish_world.last()["approval"]["decision"] == "deny"
    # a blocking finding is refused whatever the setting says
    publish_world.start(asker=asker, decide={"pushes": "allow"})
    assert "was not sent" in refused(publish_world.send("api.github.com", "/markdown", {"text": "orca-7"}))
    # asked as before, and the question says which kind it is of
    publish_world.start(asker=asker)
    publish_world.send("api.github.com", "/markdown", {"text": TICKET})
    assert asker.questions[0][1]["category"] == "pushes"


# --- the supervisor: the live setting, the open questions of its kind, the file the proxy reads ------------------------

class Network:
    def cut_refusal(self, *args):
        return None


def ask_in_thread(broker, kind, details):
    result = {}
    thread = threading.Thread(target=lambda: result.update(broker.ask(kind, details)), daemon=True)
    thread.start()
    return thread, result


def open_questions(broker, count, wait=5.0):
    deadline = time.monotonic() + wait
    while len(broker.pending) < count and time.monotonic() < deadline:
        time.sleep(0.02)
    return sorted(broker.pending.values(), key=lambda w: w["id"])


def test_the_run_decisions_answer_every_open_question_of_the_kind_and_set_the_rest_of_the_run(tmp_path):
    proxy_run = tmp_path / "proxy"
    proxy_run.mkdir()
    broker = rt.ApprovalBroker(tmp_path / "approvals", Network(), timeout=20, poll=0.02)
    decisions = rt.RunDecisions({"pushes": "ask"}, proxy_run, broker)
    threads = []
    for number in range(3):
        threads.append(ask_in_thread(broker, "http", {"rule": "min-age", "ruleset": "package-guard", "method": "GET",
                                                      "host": "registry.npmjs.org", "path": f"/y{number}",
                                                      "url": f"https://registry.npmjs.org/y{number}",
                                                      "category": "young-packages",
                                                      "package": {"ecosystem": "npm", "name": f"y{number}",
                                                                  "version": "1.0.0", "age_days": 2}}))
    other = ask_in_thread(broker, "push", {"url": "https://example.test/r.git", "refs": ["refs/heads/x"],
                                           "message": "w", "category": "pushes"})
    assert len(open_questions(broker, 4)) == 4
    answer = decisions.control({"action": "set", "category": "young-packages", "value": "allow"})
    assert answer["answered"] == 3 and answer["decide"] == {"young-packages": "allow", "pushes": "ask"}
    for thread, result in threads:
        thread.join(5)
        assert result["decision"] == "allow" and result["scope"] == "run"
        assert "young-packages" in result["reason"]
    assert other[0].is_alive()  # a question of another kind stays open
    assert json.loads((proxy_run / rt.DECIDE_FILE).read_text())["decide"] == {"young-packages": "allow",
                                                                               "pushes": "ask"}
    answer = decisions.control({"action": "set", "category": "pushes", "value": "deny"})
    other[0].join(5)
    assert other[1]["decision"] == "deny" and answer["answered"] == 1
    assert decisions.control({"action": "list"})["decide"] == {"young-packages": "allow", "pushes": "deny"}


def test_a_malicious_package_question_is_not_answered_with_its_kind(tmp_path):
    proxy_run = tmp_path / "proxy"
    proxy_run.mkdir()
    broker = rt.ApprovalBroker(tmp_path / "approvals", Network(), timeout=1.5, poll=0.02)
    decisions = rt.RunDecisions({}, proxy_run, broker)
    thread, result = ask_in_thread(broker, "http", {
        "rule": "malicious", "ruleset": "package-guard", "method": "GET", "host": "registry.npmjs.org", "path": "/e",
        "url": "https://registry.npmjs.org/e", "category": "young-packages",
        "package": {"ecosystem": "npm", "name": "evil", "version": "1", "malicious": "MAL-1"}})
    assert len(open_questions(broker, 1)) == 1
    assert decisions.control({"action": "set", "category": "young-packages", "value": "allow"})["answered"] == 0
    thread.join(5)
    assert result["decision"] == "deny"  # nobody answered: it timed out, never allowed


def test_the_run_decisions_refuse_what_is_no_decision(tmp_path):
    proxy_run = tmp_path / "proxy"
    proxy_run.mkdir()
    decisions = rt.RunDecisions({}, proxy_run, None)
    for bad in ({"action": "set", "category": "nothing", "value": "allow"},
                {"action": "set", "category": "pushes", "value": "yes"}, {"action": "set"}, {"action": "remove"}):
        with pytest.raises(ValueError):
            decisions.control(bad)


def test_the_policy_that_approves_once_holds_back_an_allow_for_the_run(tmp_path):
    proxy_run = tmp_path / "proxy"
    proxy_run.mkdir()
    decisions = rt.RunDecisions({}, proxy_run, None, max_scope="once")
    with pytest.raises(ValueError, match="administrator's policy"):
        decisions.control({"action": "set", "category": "pushes", "value": "allow"})
    assert decisions.control({"action": "set", "category": "pushes", "value": "deny"})["decide"] == {"pushes": "deny"}


def test_the_control_socket_serves_the_op():
    """control_server's op "decide-kind" reaches RunDecisions (and a run without them says so)."""
    import socket
    import tempfile
    short = Path(tempfile.mkdtemp(prefix="dk-", dir="/tmp"))
    proxy_run = short / "proxy"
    proxy_run.mkdir()
    decisions = rt.RunDecisions({}, proxy_run, None)
    stop, listening = threading.Event(), threading.Event()
    network = rt.RuntimeNetwork({"loopback": []}, short / "allow.json", lambda *args: None)
    thread = threading.Thread(target=rt.control_server, args=(short / "control.sock", network, stop), daemon=True,
                              kwargs={"listening": listening, "decisions": decisions, "proxy_run": proxy_run})
    thread.start()

    def ask(request):
        with socket.socket(socket.AF_UNIX) as client:
            client.connect(str(short / "control.sock"))
            client.sendall(json.dumps(request).encode() + b"\n")
            return json.loads(client.makefile().readline())
    try:
        assert listening.wait(5)
        answer = ask({"op": "decide-kind", "action": "set", "category": "pushes", "value": "deny"})
        assert answer["ok"] and answer["decide"] == {"pushes": "deny"}
        assert ask({"op": "decide-kind", "action": "set", "category": "nope", "value": "deny"})["ok"] is False
        assert ask({"op": "decide-kind", "action": "list"})["decide"] == {"pushes": "deny"}
    finally:
        stop.set()
        thread.join(5)
        shutil.rmtree(short, ignore_errors=True)
