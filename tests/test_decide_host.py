"""A push decision for one host (--decide pushes@HOST=ask|allow|deny): the setting's form, which host it covers (the
name, or a name below it), that it wins over the plain `pushes` decision for its host and over nothing else, the real
privacy check for a git push and for a publishing write, the supervisor's live change that answers only the open
questions of that host, and what a start does with it (option, project file, defaults, notes). Every name here is
invented."""
import json
from pathlib import Path
import sys
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402
from test_package_guard import needs_openssl  # noqa: E402
from test_proxy import git, git_setup, pki  # noqa: E402,F401
from test_publish_check import TICKET, refused, world as publish_world  # noqa: E402,F401
from test_egress_dlp import Asker as PublishAsker  # noqa: E402
from test_decide_categories import push_with_warning  # noqa: E402

rt = tp.rt


# --- the setting itself ---------------------------------------------------------------------------------------

def test_a_host_decision_is_pushes_at_a_dns_name():
    assert rt.decide_settings({"pushes@github.com": "allow", "pushes": "ask"}) == {"pushes@github.com": "allow",
                                                                                   "pushes": "ask"}
    assert rt.decide_settings({"pushes@127.0.0.1": "deny"}) == {"pushes@127.0.0.1": "deny"}
    assert rt.decide_settings({"pushes@git.example.test": "ask"}) == {"pushes@git.example.test": "ask"}
    for bad in ("pushes@", "pushes@GitHub.com", "pushes@https://github.com", "pushes@github.com:443",
                "pushes@github.com/org", "pushes@.github.com", "pushes@github.com.", "pushes@git hub.com",
                "pushes@*.github.com", "pushes@-a.com", "pushes@a..com", "pushes@a_b.com", "pushes@0.0.1",
                "pushes@[::1]", "pushes@" + "a" * 64 + ".com", "pushes@" + ".".join(["abc"] * 90),
                "young-packages@github.com", "new-packages@github.com", "everything@github.com", "@github.com"):
        with pytest.raises(ValueError):
            rt.decide_settings({bad: "allow"})
    with pytest.raises(ValueError):
        rt.decide_settings({"pushes@github.com": "maybe"})


def test_a_host_decision_covers_the_name_and_the_names_below_it_only():
    decided = {"pushes@github.com": "allow"}
    for host in ("github.com", "api.github.com", "uploads.github.com", "a.b.github.com"):
        assert rt.decide_scope(decided, "pushes", host) == ("pushes@github.com", "allow"), host
    for host in ("evilgithub.com", "github.com.evil.test", "notgithub.com", "com", "", None):
        assert rt.decide_scope(decided, "pushes", host) == ("pushes", "ask"), host
    assert rt.decide_scope({"pushes@10.0.0.1": "allow"}, "pushes", "10.0.0.1") == ("pushes@10.0.0.1", "allow")
    assert rt.decide_scope({"pushes@127.0.0.1": "allow"}, "pushes", "x.127.0.0.1")[1] == "ask"


def test_a_host_decision_wins_over_the_plain_one_for_its_host_and_the_longest_name_wins():
    decided = {"pushes": "allow", "pushes@github.com": "ask", "pushes@gist.github.com": "deny"}
    assert rt.decide_scope(decided, "pushes", "github.com") == ("pushes@github.com", "ask")
    assert rt.decide_scope(decided, "pushes", "api.github.com") == ("pushes@github.com", "ask")
    assert rt.decide_scope(decided, "pushes", "gist.github.com") == ("pushes@gist.github.com", "deny")
    assert rt.decide_scope(decided, "pushes", "gitlab.com") == ("pushes", "allow")
    assert rt.decide_scope({"pushes@github.com": "allow"}, "young-packages", "github.com") == ("young-packages", "ask")
    assert rt.decide_scope(decided, "pushes", None) == ("pushes", "allow")


def test_the_record_and_the_refusal_name_the_host_setting():
    assert rt.decide_text("pushes@github.com", "allow") == "--decide pushes@github.com=allow"
    answer = rt.decide_answer([("pushes@github.com", "allow")])
    assert answer["decide"] == "pushes@github.com" and answer["decision"] == "allow"
    assert "--decide pushes@github.com=allow" in answer["reason"]
    assert rt.decide_known("pushes@github.com") and rt.decide_known("pushes") and not rt.decide_known("pushes@")
    assert rt.decide_split("pushes@github.com") == ("pushes", "github.com")
    assert rt.decide_split("young-packages") == ("young-packages", None)


# --- the proxy: a push and a publishing write ---------------------------------------------------------------------

def test_a_push_to_the_host_is_allowed_without_a_question_and_recorded_with_the_host_setting(git_setup):
    g = git_setup
    asked = []
    g["proxy"].server.asker = lambda kind, details: asked.append((kind, details)) or {"decision": "deny"}
    g["proxy"].server.decide_start = {"pushes@127.0.0.1": "allow"}
    pushed = push_with_warning(g)
    assert pushed.returncode == 0, pushed.stderr
    assert asked == []
    push = [r["push"] for r in g["proxy"].records() if r.get("push")][-1]
    assert push["ok"] and push["approval"]["decision"] == "allow" and push["approval"]["decide"] == "pushes@127.0.0.1"
    assert "--decide pushes@127.0.0.1=allow" in push["approval"]["reason"]


def test_a_push_to_another_host_is_asked_as_before(git_setup):
    g = git_setup
    asked = []
    g["proxy"].server.asker = lambda kind, details: asked.append(kind) or {"decision": "deny"}
    g["proxy"].server.decide_start = {"pushes@github.com": "allow"}
    assert push_with_warning(g).returncode != 0
    assert asked == ["push"]


def test_a_host_decision_keeps_every_other_guard(git_setup):
    """A blocking finding (a secret) is refused whatever the setting says."""
    g = git_setup
    g["proxy"].server.asker = lambda kind, details: {"decision": "allow", "scope": "once"}
    g["proxy"].server.decide_start = {"pushes@127.0.0.1": "allow"}
    (g["work"] / "config.py").write_text(f"TOKEN = '{tp.TOKEN}'\n")
    git("add", ".", cwd=g["work"])
    git(*g["identity"], "commit", "-q", "-m", "config", cwd=g["work"])
    assert git("push", g["url"], "main", cwd=g["work"]).returncode != 0


def test_a_host_deny_refuses_without_a_question_and_names_the_setting(git_setup):
    g = git_setup
    asked = []
    g["proxy"].server.asker = lambda kind, details: asked.append(kind) or {"decision": "allow", "scope": "once"}
    g["proxy"].server.decide_start = {"pushes": "allow", "pushes@127.0.0.1": "deny"}
    pushed = push_with_warning(g)
    assert pushed.returncode != 0 and "--decide pushes@127.0.0.1=deny" in pushed.stderr
    assert asked == []


def test_a_host_ask_beats_a_plain_allow(git_setup):
    g = git_setup
    asked = []
    g["proxy"].server.asker = lambda kind, details: asked.append(kind) or {"decision": "deny"}
    g["proxy"].server.decide_start = {"pushes": "allow", "pushes@127.0.0.1": "ask"}
    assert push_with_warning(g).returncode != 0
    assert asked == ["push"]


def test_the_live_file_replaces_the_start_decisions_for_a_host_too(git_setup):
    g = git_setup
    asked = []
    g["proxy"].server.asker = lambda kind, details: asked.append(kind) or {"decision": "deny"}
    rt.write_decisions(g["proxy"].server.run_dir, {"pushes@127.0.0.1": "allow"})
    assert push_with_warning(g).returncode == 0
    assert asked == []


@needs_openssl
def test_a_publishing_write_follows_the_host_decision_below_the_name(publish_world):
    asker = PublishAsker(decision="deny")
    publish_world.start(asker=asker, decide={"pushes@github.com": "allow"})
    assert publish_world.send("api.github.com", "/markdown", {"text": TICKET}).startswith(b"HTTP/1.1 200")
    assert asker.questions == []
    record = publish_world.last()
    assert record["approval"]["decision"] == "allow" and record["approval"]["decide"] == "pushes@github.com"
    publish_world.start(asker=asker, decide={"pushes@github.com": "deny"})
    message = refused(publish_world.send("api.github.com", "/markdown", {"text": TICKET}))
    assert "--decide pushes@github.com=deny" in message and asker.questions == []
    # a blocking finding is refused whatever the setting says
    publish_world.start(asker=asker, decide={"pushes@github.com": "allow"})
    assert "was not sent" in refused(publish_world.send("api.github.com", "/markdown", {"text": "orca-7"}))
    # another host's decision does not cover it: asked as before
    publish_world.start(asker=asker, decide={"pushes@gitlab.com": "allow"})
    publish_world.send("api.github.com", "/markdown", {"text": TICKET})
    assert asker.questions and asker.questions[0][1]["category"] == "pushes"


@needs_openssl
def test_a_publishing_write_with_a_host_header_for_another_site_is_no_pushes_at_host(publish_world):
    """Review 2026-12-05 r1: pushes@github.com=allow is for the server the proxy verified. A Host header that names
    another site (a front end that routes by it may take the write for that one: the reason "always" is not offered
    then, review 2026-12-02 r1-2) is not covered by a host's allow: the question is asked, as without the setting."""
    asker = PublishAsker(decision="deny")
    publish_world.start(asker=asker, decide={"pushes@github.com": "allow"})
    def send(host_header):
        return publish_world.send("api.github.com", "/markdown", {"text": TICKET}, host_header=host_header)
    # the same host in the header (and the same name with another port or a trailing dot): the decision holds
    assert send("api.github.com").startswith(b"HTTP/1.1 200") and asker.questions == []
    assert send("API.github.com.").startswith(b"HTTP/1.1 200") and asker.questions == []
    send("evil.example.com")
    assert [q[1]["category"] for q in asker.questions] == ["pushes"]
    # a deny for the host still holds: a claim never takes a refusal away
    publish_world.start(asker=asker, decide={"pushes@github.com": "deny"})
    assert "--decide pushes@github.com=deny" in refused(send("evil.example.com"))


def test_a_push_with_a_host_header_for_another_site_is_no_pushes_at_host(git_setup):
    g = git_setup
    asked = []
    g["proxy"].server.asker = lambda kind, details: asked.append(kind) or {"decision": "deny"}
    g["proxy"].server.decide_start = {"pushes@127.0.0.1": "allow"}
    (g["work"] / "notes.txt").write_text("WARN-ME\n")
    git("add", ".", cwd=g["work"])
    git(*g["identity"], "commit", "-q", "-m", "notes", cwd=g["work"])
    pushed = git("-c", "http.extraHeader=Host: other.example.com", "push", g["url"], "main", cwd=g["work"])
    assert pushed.returncode != 0 and asked == ["push"]


# --- the supervisor: the live change answers the open questions of that host only -----------------------------------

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


def push_question(url):
    return {"url": url, "refs": ["refs/heads/x"], "message": "w", "category": "pushes",
            "push": {"repository": url, "ids": ["r"]}}


def test_a_host_decision_set_during_the_run_answers_only_the_open_questions_of_that_host(tmp_path):
    proxy_run = tmp_path / "proxy"
    proxy_run.mkdir()
    broker = rt.ApprovalBroker(tmp_path / "approvals", Network(), timeout=20, poll=0.02)
    decisions = rt.RunDecisions({}, proxy_run, broker)
    mine = [ask_in_thread(broker, "push", push_question("https://github.com/o/r.git")),
            ask_in_thread(broker, "push", push_question("https://api.github.com/o/r.git"))]
    publish = ask_in_thread(broker, "http", {"rule": "p", "ruleset": "privacy", "method": "POST",
                                             "host": "uploads.github.com", "path": "/x",
                                             "url": "https://uploads.github.com/x", "category": "pushes",
                                             "privacy": {"host": "uploads.github.com", "kind": "release"}})
    other = ask_in_thread(broker, "push", push_question("https://gitlab.com/o/r.git"))
    assert len(open_questions(broker, 4)) == 4
    answer = decisions.control({"action": "set", "category": "pushes@github.com", "value": "allow"})
    assert answer["answered"] == 3 and answer["decide"] == {"pushes@github.com": "allow"}
    for thread, result in [*mine, publish]:
        thread.join(5)
        assert result["decision"] == "allow" and result["scope"] == "run"
        assert "pushes@github.com" in result["reason"]
    assert other[0].is_alive()  # another host stays open
    assert json.loads((proxy_run / rt.DECIDE_FILE).read_text())["decide"] == {"pushes@github.com": "allow"}
    answer = decisions.control({"action": "set", "category": "pushes@gitlab.com", "value": "deny"})
    other[0].join(5)
    assert other[1]["decision"] == "deny" and answer["answered"] == 1


def test_a_more_specific_decision_keeps_its_questions_out_of_a_wider_answer(tmp_path):
    proxy_run = tmp_path / "proxy"
    proxy_run.mkdir()
    broker = rt.ApprovalBroker(tmp_path / "approvals", Network(), timeout=20, poll=0.02)
    decisions = rt.RunDecisions({"pushes@gist.github.com": "ask"}, proxy_run, broker)
    gist = ask_in_thread(broker, "push", push_question("https://gist.github.com/o/r.git"))
    plain = ask_in_thread(broker, "push", push_question("https://github.com/o/r.git"))
    assert len(open_questions(broker, 2)) == 2
    assert decisions.control({"action": "set", "category": "pushes@github.com", "value": "allow"})["answered"] == 1
    plain[0].join(5)
    assert plain[1]["decision"] == "allow" and gist[0].is_alive()
    assert decisions.control({"action": "set", "category": "pushes", "value": "deny"})["answered"] == 0
    assert gist[0].is_alive()  # its own decision (ask) holds against the plain one
    decisions.control({"action": "set", "category": "pushes@gist.github.com", "value": "deny"})
    gist[0].join(5)
    assert gist[1]["decision"] == "deny"


def test_the_run_decisions_refuse_a_host_that_is_none(tmp_path):
    decisions = rt.RunDecisions({}, None, None)
    for bad in ("pushes@", "pushes@GitHub.com", "pushes@https://github.com", "young-packages@github.com"):
        with pytest.raises(ValueError):
            decisions.control({"action": "set", "category": bad, "value": "allow"})
    assert decisions.control({"action": "list"})["decide"] == {}


def test_a_switch_to_a_stricter_mode_takes_back_a_host_allow_too(tmp_path):
    decisions = rt.RunDecisions({"pushes@github.com": "allow", "pushes": "deny"}, None, None)
    assert decisions.forget_allows() == ["pushes@github.com"]
    assert decisions.control({"action": "list"})["decide"] == {"pushes@github.com": "ask", "pushes": "deny"}
