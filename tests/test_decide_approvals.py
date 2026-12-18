"""Answering one question for every question of its kind (sandbox-ai approvals allow|deny ID --all-of-kind), the run's
decisions per kind (approvals kinds) and the buttons that offer them: a registered run whose supervisor is a real
control_server thread with a real broker, and the command's own code."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


net = load("sandbox_net_decide", "net.py")
ap = load("sandbox_approvals_decide", "approvals.py")
rt = net.launcher().RUNTIME


class Network(rt.RuntimeNetwork):
    def __init__(self):
        super().__init__({}, None, lambda state: None)


def young(number):
    return {"rule": "min-age", "ruleset": "package-guard", "method": "GET", "host": "registry.npmjs.org",
            "path": f"/y{number}/-/y{number}-1.0.0.tgz", "url": f"https://registry.npmjs.org/y{number}/-/y{number}-1.0.0.tgz",
            "reason": "package guard: npm y was released 2 days ago (younger than 14 days)",
            "category": "young-packages",
            "package": {"ecosystem": "npm", "name": f"y{number}", "version": "1.0.0", "age_days": 2}}


MALICIOUS = {"rule": "malicious", "ruleset": "package-guard", "method": "GET", "host": "registry.npmjs.org",
             "path": "/e/-/e-1.0.0.tgz", "url": "https://registry.npmjs.org/e/-/e-1.0.0.tgz", "reason": "known malicious",
             "package": {"ecosystem": "npm", "name": "e", "version": "1.0.0", "malicious": "MAL-1"}}
PUSH = {"url": "https://example.test/r.git", "refs": ["refs/heads/x"], "message": "warnings", "category": "pushes"}


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    short = Path(tempfile.mkdtemp(prefix="dka-", dir="/tmp"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(short))
    session = tmp_path / "session"
    session.mkdir()
    run = net.launcher().runs_dir() / "codex-1234abcd"
    run.mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({"run": "codex-1234abcd", "agent": "codex", "pid": os.getpid(),
                                              "workspace": str(tmp_path / "app"), "session_dir": str(session),
                                              "started": "now", "session": None}))
    proxy_run = tmp_path / "proxy"
    proxy_run.mkdir()
    broker = rt.ApprovalBroker(run / "approvals", Network(), timeout=30, poll=0.02)
    decisions = rt.RunDecisions({}, proxy_run, broker)
    stop = threading.Event()
    thread = threading.Thread(target=rt.control_server, args=(run / "control.sock", Network(), stop), daemon=True,
                              kwargs={"broker": broker, "decisions": decisions, "proxy_run": proxy_run})
    thread.start()
    deadline = time.monotonic() + 5
    while not (run / "control.sock").exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    asked = []

    def ask(kind, details):
        result = {}
        worker = threading.Thread(target=lambda: result.update(broker.ask(kind, details)), daemon=True)
        worker.start()
        asked.append((worker, result))
        deadline = time.monotonic() + 5
        while len(list((run / "approvals").glob("*.json"))) < len(asked) and time.monotonic() < deadline:
            time.sleep(0.02)
        return result

    class Box:
        pass
    box = Box()
    box.run, box.broker, box.decisions, box.proxy_run, box.ask, box.asked = run, broker, decisions, proxy_run, ask, asked
    yield box
    stop.set()
    for worker, _ in asked:
        worker.join(1)
    thread.join(5)
    shutil.rmtree(short, ignore_errors=True)


def command(*argv):
    said, errors = [], []
    import contextlib
    import io
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        status = ap.main(list(argv), out=said.append)
    return status, "\n".join(said), err.getvalue()


def ident_of(result_box, index=0):
    """The ID of the index-th question in the run's approvals folder, oldest first."""
    return sorted(json.loads(path.read_text())["id"] for path in (result_box.run / "approvals").glob("*.json"))[index]


def test_a_question_says_which_kind_it_is_of_and_offers_all_of_that_kind(sandbox):
    sandbox.ask("http", young(0))
    question = json.loads(next((sandbox.run / "approvals").glob("*.json")).read_text())
    assert ap.question_category(question) == "young-packages"
    offered = ap.kind_choices(question, {})
    assert [(item["decision"], item["category"]) for item in offered] == [("allow", "young-packages"),
                                                                           ("deny", "young-packages")]
    assert offered[0]["label"] == "Allow all of this kind in this run" and offered[1]["label"] == \
        "Deny all of this kind in this run"
    assert all(item["enabled"] for item in offered)
    assert ap.kind_choices({**question, "category": "nothing"}, {}) == []
    assert ap.kind_choices({"kind": "connect", "address": "192.0.2.1"}, {}) == []
    assert ap.kind_choices({**question, "package": {**question["package"], "malicious": "MAL-1"}}, {}) == []


def test_allow_all_of_kind_answers_the_open_ones_and_sets_the_rest_of_the_run(sandbox):
    results = [sandbox.ask("http", young(number)) for number in range(3)]
    push = sandbox.ask("push", PUSH)
    first = ident_of(sandbox, 0)
    status, out, err = command("allow", first, "--all-of-kind")
    assert status == 0, err
    assert "young-packages=allow" in out and "2 more open questions" in out and "rest of this run" in out
    deadline = time.monotonic() + 5
    while any(not r for r in results) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert all(r["decision"] == "allow" and r["scope"] == "run" for r in results)
    assert not push  # another kind: still open
    assert rt.read_decisions(sandbox.proxy_run) == {"young-packages": "allow"}
    # the history says how each was answered
    reasons = sorted(json.loads(path.read_text()).get("reason") for path in (sandbox.run / "approvals").glob("*.done"))
    assert reasons.count("answered") == 1 and sum("--decide young-packages=allow" in r for r in reasons) == 2


def test_deny_all_of_kind(sandbox):
    results = [sandbox.ask("push", {**PUSH, "url": f"https://example.test/r{n}.git"}) for n in range(2)]
    status, out, err = command("deny", ident_of(sandbox), "--all-of-kind")
    assert status == 0, err
    assert "pushes=deny" in out
    deadline = time.monotonic() + 5
    while any(not r for r in results) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert all(r["decision"] == "deny" for r in results)
    assert rt.read_decisions(sandbox.proxy_run) == {"pushes": "deny"}


def test_all_of_kind_is_refused_where_it_cannot_hold(sandbox):
    sandbox.ask("http", MALICIOUS)
    status, out, err = command("allow", ident_of(sandbox), "--all-of-kind")
    assert status == 1 and "known malicious package is never covered" in err
    sandbox.ask("connect", {"destination": "192.0.2.7:8443", "address": "192.0.2.7", "port": 8443, "protocol": "tls"})
    ident = sorted(json.loads(path.read_text())["id"] for path in (sandbox.run / "approvals").glob("*.json")
                   if json.loads(path.read_text())["kind"] == "connect")[0]
    status, out, err = command("deny", ident, "--all-of-kind")
    assert status == 1 and "no kind that can be decided for all" in err
    sandbox.ask("http", young(5))
    young_id = sorted(json.loads(path.read_text())["id"] for path in (sandbox.run / "approvals").glob("*.json")
                      if json.loads(path.read_text()).get("category") == "young-packages")[0]
    for scope in ("once", "always"):
        status, out, err = command("allow", young_id, "--all-of-kind", "--scope", scope)
        assert status == 1 and "--all-of-kind holds for the run" in err
    assert rt.read_decisions(sandbox.proxy_run) is None  # nothing was set, nothing answered
    assert not list((sandbox.run / "approvals").glob("*.answer"))


def test_the_administrators_policy_that_approves_once_holds_back_allow_all(sandbox, monkeypatch):
    sandbox.ask("http", young(1))
    monkeypatch.setattr(ap, "policy_scope", lambda: "once")
    status, out, err = command("allow", ident_of(sandbox), "--all-of-kind")
    assert status == 1 and "administrator's policy" in err
    assert not list((sandbox.run / "approvals").glob("*.answer"))  # not even the one answer was given
    status, out, err = command("deny", ident_of(sandbox), "--all-of-kind")
    assert status == 0, err


def test_kinds_lists_and_sets_the_runs_decisions(sandbox):
    status, out, err = command("kinds", "codex-1234abcd")
    assert status == 0 and "young-packages  ask" in out.replace("   ", "  ") or "young-packages" in out
    status, out, err = command("kinds", "codex-1234abcd", "young-packages=allow", "pushes=deny")
    assert status == 0, err
    assert rt.read_decisions(sandbox.proxy_run) == {"young-packages": "allow", "pushes": "deny"}
    status, out, err = command("kinds", "codex-1234abcd", "--json")
    assert json.loads(out)["decide"] == {"young-packages": "allow", "new-packages": "ask", "pushes": "deny",
                                         "proxy-requests": "deny", "embedded-urls": "default", "relays": "deny",
                                         "exfil": "deny", "untrusted-certs": "deny", "revocation": "soft", "address-names": "ask", "parse-safety": "on", "canaries": "default", "xss": "off", "sqli": "off", "path-traversal": "off", "command-injection": "off", "destructive-http": "off", "destructive-sql": "off"}
    status, out, err = command("kinds", "codex-1234abcd", "young-packages=ask")
    assert status == 0 and rt.read_decisions(sandbox.proxy_run) == {"young-packages": "ask", "pushes": "deny"}
    status, out, err = command("kinds", "codex-1234abcd", "young-packages=maybe")
    assert status == 1 and "young-packages=maybe" in err


def test_the_kinds_the_approvals_know_are_the_runtimes_and_the_launchers():
    launcher = net.launcher()
    assert ap.DECIDE_CATEGORIES == rt.DECIDE_CATEGORIES == launcher.RUNTIME.DECIDE_CATEGORIES
    assert [decision for decision, _ in ap.KIND_CHOICES] == ["allow", "deny"]


def test_the_list_carries_the_kind_and_its_buttons_for_the_app_and_the_web_interface(sandbox):
    sandbox.ask("http", young(0))
    sandbox.ask("http", MALICIOUS)
    sandbox.ask("push", PUSH)
    entries = {entry["question"].split()[0] + entry["kind"]: entry for entry in ap.listed("open")}
    by_kind = {entry["kind"]: entry for entry in ap.listed("open") if "malicious" not in json.dumps(entry)}
    assert by_kind["push"]["category"] == "pushes"
    assert [c["decision"] for c in by_kind["push"]["kind_choices"]] == ["allow", "deny", "allow"]  # (and pushes@HOST)
    package = [entry for entry in ap.listed("open") if entry.get("package", {}).get("name") == "y0"][0]
    assert package["category"] == "young-packages" and len(package["kind_choices"]) == 2
    evil = [entry for entry in ap.listed("open") if entry.get("package", {}).get("malicious")][0]
    assert "category" not in evil and "kind_choices" not in evil


def test_net_show_says_the_runs_decisions_per_kind(sandbox):
    """What the Approvals page's Allowed now (and `net show`) tells of a running sandbox: the decisions that pass or
    refuse without a question - nothing at all while every kind is asked."""
    lines = []
    assert net.main(["show", "codex-1234abcd", "--json"], out=lines.append) == 0
    assert "decide" not in json.loads("\n".join(lines))
    command("kinds", "codex-1234abcd", "young-packages=allow", "pushes=deny")
    lines.clear()
    assert net.main(["show", "codex-1234abcd", "--json"], out=lines.append) == 0
    assert json.loads("\n".join(lines))["decide"] == {"young-packages": "allow", "pushes": "deny"}
    lines.clear()
    assert net.main(["show", "codex-1234abcd"], out=lines.append) == 0
    text = "\n".join(lines)
    assert "decided without a question: young-packages=allow, pushes=deny" in text
    assert "sandbox-ai approvals kinds codex-1234abcd" in text
    command("kinds", "codex-1234abcd", "young-packages=ask", "pushes=ask")
    lines.clear()
    net.main(["show", "codex-1234abcd", "--json"], out=lines.append)
    assert "decide" not in json.loads("\n".join(lines))
