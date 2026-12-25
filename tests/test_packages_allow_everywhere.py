"""The package guard's age question was asked for the same young version in every project and run, and once per file
of it (review D 2026-12-20, D6: idna 3.22, cryptography 51.0.1, bcrypt 5.1.0 and urllib3 2.8.1 in three projects). Now:
- "for this run" covers that package version (ecosystem, name, exact version, the check, the registry host) - every
  file of it - not only the one file URL (the real ApprovalBroker's key);
- `sandbox-ai packages allow pypi:idna@3.22 --everywhere` allows that exact version in every project (a spec without a
  version is refused there), and "Allow always" of a package question remembers the exact version so - through the
  real approvals.answer the app and the web interface call;
- a known malicious version is never on any allow-list and its question is answered once at most, as before."""
import importlib.util
import json
import os
from pathlib import Path
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pk = load("packages_allow_everywhere", "sandbox/packages.py")
rt = pk.runtime()
ap = load("approvals_allow_everywhere", "sandbox/approvals.py")
FILES = "files.pythonhosted.org"


def details(version="3.22", path="/packages/aa/idna-{v}-py3-none-any.whl", rule="min-age", malicious=None):
    path = path.format(v=version)
    package = {"ecosystem": "pypi", "name": "idna", "version": version, "age_days": 3,
               **({"malicious": malicious} if malicious else {"allow": f"sandbox-ai packages allow pypi:idna@{version}"})}
    return {"rule": rule, "ruleset": rt.PACKAGE_RULESET, "method": "GET", "host": FILES, "path": path,
            "url": f"https://{FILES}{path}", "reason": f"package guard: pypi idna {version} was released 3 days ago",
            "call_digest": os.urandom(8).hex(), "package": package}


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    return tmp_path


# --- the allow-list: an exact version in every project ---------------------------------------------------------------

def test_an_exact_version_is_allowed_in_every_project(home):
    one, two = home / "one", home / "two"
    one.mkdir()
    two.mkdir()
    assert pk.allow(None, ["pypi:IDNA@3.22"]) == (["pypi:idna@3.22"], [])
    pk.allow(one, ["npm:left-pad@1.3.2"])
    assert pk.allowed_for(one) == ["npm:left-pad@1.3.2", "pypi:idna@3.22"] and pk.allowed_for(two) == ["pypi:idna@3.22"]
    with pytest.raises(ValueError, match="exact version"):
        pk.allow(None, ["pypi:idna"])
    assert pk.forget(None, ["pypi:idna@3.22"]) == ["pypi:idna@3.22"] and pk.allowed_for(two) == []


def test_the_command_takes_everywhere_and_lists_it(home):
    lines = []
    assert pk.main(["allow", "pypi:idna@3.22", "--everywhere"], out=lines.append) == 0
    assert "every project" in lines[0]
    assert pk.main(["allow", "pypi:idna", "--everywhere"], out=lines.append) == 2
    lines = []
    assert pk.main(["list"], out=lines.append) == 0
    assert any("(every project)" in line and "pypi:idna@3.22" in line for line in lines)
    lines = []
    assert pk.main(["list", "--json"], out=lines.append) == 0
    assert json.loads(lines[0])["*"] == ["pypi:idna@3.22"]
    assert pk.main(["forget", "pypi:idna@3.22", "--everywhere"], out=lambda line: None) == 0
    assert pk.allowed_for(home) == []


def test_a_start_in_any_project_gets_it(home, monkeypatch):
    s = load("agent_sandbox_allow_everywhere", "sandbox/agent_sandbox.py")
    pk2 = s.load_packages_module()
    pk2.allow(None, ["pypi:idna@3.22"])
    work = home / "work"
    work.mkdir()
    a = s.parse_args(["claude", "--workspace", str(work)])
    assert "pypi:idna@3.22" in s.package_guard_config(a)["allow"]


# --- "for this run": the version, not the file -----------------------------------------------------------------------

def test_for_the_run_covers_every_file_of_that_version_and_nothing_else():
    key = rt.ApprovalBroker.key
    wheel, sdist = details(), details(path="/packages/bb/idna-{v}.tar.gz")
    assert key("http", wheel) == key("http", sdist)
    assert key("http", wheel) != key("http", details(version="3.23"))
    assert key("http", wheel) != key("http", details(rule="new-name"))
    assert key("http", wheel) != key("http", {**sdist, "host": "mirror.example"})


# --- the answers (the real broker and approvals.answer) -------------------------------------------------------------

@pytest.fixture
def run(home):
    session = home / "session"
    session.mkdir()
    directory = home / "runs" / "claude-1"
    (directory / "approvals").mkdir(parents=True)
    (home / "app").mkdir()
    hosts = session / "hosts"
    hosts.write_text("127.0.0.1 localhost\n")
    network = rt.RuntimeNetwork({}, home / "allow.json", lambda script: None)
    broker = rt.ApprovalBroker(directory / "approvals", network, timeout=20, poll=0.02, hosts_file=hosts)
    record = {"run": "claude-1", "directory": str(directory), "session_dir": str(session),
              "workspace": str(home / "app"), "pid": os.getpid()}
    return broker, {"claude-1": record}, directory / "approvals"


def asked(broker, folder, question):
    """Ask QUESTION in a thread as the proxy does; (thread, results, the question's id)."""
    before = set(folder.glob("*.json"))
    results = []
    thread = threading.Thread(target=lambda: results.append(broker.ask("http", question)), daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        new = [p for p in set(folder.glob("*.json")) - before if p.stem.count("-") == 2]
        if new:
            return thread, results, new[0].stem
        time.sleep(0.02)
    raise AssertionError("no question filed")


def test_allow_always_remembers_the_exact_version_everywhere_and_covers_the_run(run, home):
    broker, runs, folder = run
    thread, results, ident = asked(broker, folder, details())
    listed = [q for _, _, q in ap.questions(runs) if q.get("id") == ident][0]
    assert ap.widest_answer(listed, runs["claude-1"]) == "always"
    always = [c for c in ap.choices(listed, runs["claude-1"], "always") if c["scope"] == "always" and
              c["decision"] == "allow"][0]
    assert always["enabled"] and "pypi:idna@3.22" in always["why"]
    lines = []
    ap.answer(ident, "allow", "always", runs=runs, out=lines.append)
    thread.join(10)
    assert results[0]["decision"] == "allow"
    assert pk.allowed_for(home / "elsewhere") == ["pypi:idna@3.22"], lines
    assert any("every project" in line for line in lines)
    # the run: another file of the version passes without a question
    files = set(folder.glob("*.json"))
    assert broker.ask("http", details(path="/packages/cc/idna-{v}.tar.gz"))["decision"] == "allow"
    assert set(folder.glob("*.json")) == files


def test_a_malicious_version_is_never_remembered(run, home):
    broker, runs, folder = run
    thread, results, ident = asked(broker, folder, details(rule="malicious", malicious="MAL-2026-1"))
    listed = [q for _, _, q in ap.questions(runs) if q.get("id") == ident][0]
    assert ap.widest_answer(listed, runs["claude-1"]) == "once"
    ap.answer(ident, "allow", "always", runs=runs, out=lambda line: None)
    thread.join(10)
    assert pk.allowed_for(home / "elsewhere") == []


def test_a_question_without_a_version_stays_for_the_run(run, home):
    broker, runs, folder = run
    question = details()
    question["package"] = {k: v for k, v in question["package"].items() if k != "version"}
    thread, results, ident = asked(broker, folder, question)
    listed = [q for _, _, q in ap.questions(runs) if q.get("id") == ident][0]
    assert ap.widest_answer(listed, runs["claude-1"]) == "run"
    ap.answer(ident, "allow", "always", runs=runs, out=lambda line: None)
    thread.join(10)
    assert results[0]["decision"] == "allow" and pk.allowed_for(home / "elsewhere") == []
