"""Approvals review 2026-12-21 r3 M3/M4: "Block always" is one rule on every surface - names and addresses only, and
only where the administrator's policy and the run's security mode keep answers "always" (a block is remembered for
the project like an allow always). The prompt's choices, the lists' actions (app and web read them), the app's own
check and the answer itself agree; a capped Block always denies for the run and remembers nothing."""
import json

import pytest

from test_approvals_kept_for_resume import RUN, files, load, running  # noqa: F401


def with_mode(files, mode, cap):
    record = {**files.record, "mode": {"name": mode, "approval_scope": cap}}
    (files.run / "run.json").write_text(json.dumps(record))
    return record


@pytest.mark.parametrize("mode, cap, offered", [("standard", "always", True), ("high", "run", False),
                                                ("paranoid", "once", False)])
def test_block_always_is_offered_by_one_rule_and_the_answer_keeps_to_it(files, monkeypatch, mode, cap, offered):
    approvals = load("approvals")
    monkeypatch.setattr(approvals, "policy_scope", lambda: "always")
    record = with_mode(files, mode, cap)
    ident = files.ask()
    question = json.loads((files.run / "approvals" / f"{ident}.json").read_text())
    block = {(c["decision"], c["scope"]): c for c in approvals.choices(question, record)}["deny", "always"]
    assert block["enabled"] is offered
    assert ("block" in approvals.entry_actions(question, record)) is offered
    assert (approvals.block_refused(question, record) is None) is offered
    lines = []
    runs = {RUN: {**record, "directory": str(files.run)}}
    approvals.answer(ident, "deny", "always", runs=runs, out=lines.append, wait=5.0)
    blocked = approvals.remembered().get(record["workspace"], {}).get("blocked_tcp", [])
    assert bool(blocked) is offered, lines
    if not offered:
        assert any("capped by the security mode" in line for line in lines), lines


def test_the_policy_caps_block_always_as_it_caps_allow_always(files, monkeypatch):
    approvals = load("approvals")
    monkeypatch.setattr(approvals, "policy_scope", lambda: "run")
    ident = files.ask()
    question = json.loads((files.run / "approvals" / f"{ident}.json").read_text())
    assert "block" not in approvals.entry_actions(question, files.record, "run")
    assert "policy" in approvals.block_refused(question, files.record)[1]


def test_only_names_and_addresses_are_blocked_always(files):
    approvals = load("approvals")
    assert approvals.block_refused({"kind": "push"}, files.record, "always")[0] == "block-kind"
    assert "block" not in approvals.entry_actions({"kind": "push", "state": "open"}, files.record)


def test_an_answer_kept_always_is_listed_as_kept_always_until_it_is_forgotten(files, monkeypatch):
    """r3 L2: after Block always the lists said "refused (for this run)" - the run holds it for the run, but the
    project keeps it: the Refused and Allowed tabs understated it. The list's result says "kept": "always" while the
    project remembers it (approvals forget: no more)."""
    approvals = load("approvals")
    monkeypatch.setattr(approvals, "policy_scope", lambda: "always")
    ident = files.ask()
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    approvals.answer(ident, "deny", "always", runs=runs, out=lambda line: None, wait=5.0)
    entry = next(e for e in approvals.listed("all") if e["id"] == ident)
    assert entry["result"]["scope"] == "run" and entry["result"]["kept"] == "always", entry["result"]
    blocked = approvals.remembered()[files.record["workspace"]]["blocked_tcp"]
    approvals.forget(files.record["workspace"], blocked[0])
    entry = next(e for e in approvals.listed("all") if e["id"] == ident)
    assert "kept" not in entry["result"], entry["result"]


def test_the_cli_table_says_a_block_always_is_kept_always(files, monkeypatch):
    approvals = load("approvals")
    monkeypatch.setattr(approvals, "policy_scope", lambda: "always")
    ident = files.ask()
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    approvals.answer(ident, "deny", "always", runs=runs, out=lambda line: None, wait=5.0)
    lines = []
    approvals.main(["list", "--state", "all"], out=lines.append)
    row = next(line for line in lines if ident in line)
    assert "refused (always)" in row and "(run)" not in row, row
