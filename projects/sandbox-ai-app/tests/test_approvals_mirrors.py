"""A workbench (--service bench) installs packages: a question of its run about a package mirror offers every mirror
(Debian, PyPI, npm, crates.io) for the run in one click - Allow the name's menu, Allow the package mirrors for this
run (sandbox-ai approvals allow ID --mirrors) - and nowhere else; another host's question says it itself (approvals
list --json "mirrors")."""
import json
import sys
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, pages, widgets  # noqa: E402
from test_approvals_buttons import env, fake_run, page, question, select  # noqa: E402,F401  (fixtures)

MIRROR = {"kind": "connect", "destination": "151.101.2.132:443", "address": "151.101.2.132", "port": 443,
          "protocol": "tls", "host": "deb.debian.org",
          "name_offer": {"name": "deb.debian.org", "proof": "certificate", "claimed": "sni"}}
OTHER = {**MIRROR, "host": "example.org", "name_offer": {"name": "example.org", "proof": "certificate",
                                                          "claimed": "sni"}}


def with_bench(directory):
    run = directory.parent / "run.json"
    record = json.loads(run.read_text())
    run.write_text(json.dumps({**record, "services": [{"name": "bench", "bench": True, "ports": [2222]}]}))


def answers_to(page, monkeypatch):
    calls = []

    def answer(ident, decision, scope="once", name=False, open_only=False, mirrors=False, **_):
        calls.append((ident, decision, scope, name, mirrors))
        return 0, "done", ""
    monkeypatch.setattr(page.sai, "answer", answer)
    return calls


def test_a_workbench_question_for_a_mirror_offers_them_all_for_the_run(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env)
    with_bench(directory)
    question(directory, "1763600000-1-1", **MIRROR)
    question(directory, "1763600000-1-2", **OTHER)
    page.poll()
    calls = answers_to(page, monkeypatch)
    select(page, "1763600000-1-1")
    action = page.name_actions[pages.MIRRORS]
    assert action.isVisible() and action.isEnabled() and action.text() == "Allow the package mirrors for this run"
    assert "PyPI: pypi.org, files.pythonhosted.org" in action.toolTip()
    action.trigger()
    assert wait(lambda: calls and not page.answers)
    assert calls == [("1763600000-1-1", "allow", "run", False, True)]
    assert widgets.SHOWN == [], "one click, no question first"
    select(page, "1763600000-1-2")
    assert not page.name_actions[pages.MIRRORS].isVisible(), "not a mirror: not offered"


def test_no_workbench_no_offer(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763600000-2-1", **MIRROR)
    page.poll()
    select(page, "1763600000-2-1")
    assert not page.name_actions[pages.MIRRORS].isVisible()
    assert not page.name_actions[pages.MIRRORS].isEnabled()


def test_the_answer_says_mirrors_to_sandbox_ai():
    sai = backend.SandboxAI()
    seen = []
    sai.call = lambda *argv, timeout=None: seen.append(argv) or (0, "", "")
    sai.answer("1763600000-1-1", "allow", "run", mirrors=True)
    assert seen == [("approvals", "allow", "1763600000-1-1", "--scope", "run", "--mirrors")]
    assert sai.answer("1763600000-1-1", "allow", "once", mirrors=True)[0] == 2, "for the run only"
    assert sai.answer("1763600000-1-1", "deny", "run", mirrors=True)[0] == 2


def test_another_hosts_offer_is_kept_checked():
    item = {"id": "1763600000-1-1", "kind": "connect", "destination": "151.101.2.132:443", "port": 443,
            "mirrors": {"hosts": ["deb.debian.org", "not a host"], "sets": "Debian: deb.debian.org"}}
    found = backend.RemoteQuestion("ct1", item)
    assert found["mirrors"] == {"hosts": ["deb.debian.org"], "sets": "Debian: deb.debian.org"}
    assert "mirrors" not in backend.RemoteQuestion("ct1", {**item, "mirrors": {"hosts": []}})


def test_the_mirrors_are_sandbox_ais():
    root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root / "sandbox"))
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("bench_for_app_test", root / "sandbox" / "bench.py")
        bench = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bench)
    finally:
        sys.path.pop(0)
    assert {label: tuple(hosts) for label, hosts in bench.MIRRORS.items()} == backend.BENCH_MIRRORS
