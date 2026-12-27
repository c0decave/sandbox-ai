"""A session of another host relayed to a host (sandbox-ai session copy|move HOST:NAME TARGET): what its start lacks at
the target is asked about and made there BEFORE anything is exported - as the copy of this machine's session does
(live, 2026-12-25: a session with --toolchain python relayed to a host without it ended, after the whole state was
exported and sent, with "the toolchain python is not in the store: sandbox-ai toolchain add python")."""
import json

import pytest

from test_session_state import isolated, m, make_session, st  # noqa: F401
from test_session_state_transfer import _relay_rig

PLAN = {"agent": "claude", "options": ["--workspace", "/w/proj", "--toolchain", "python", "--secret-env", "TOKEN"],
        "agent_args": [], "paths": ["/w/proj"], "rules": [], "problems": []}


def rig(tmp_path, st, monkeypatch, order):
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)

    def planned(host, words, timeout=120, **kw):
        if list(words)[:2] == ["session", "plan"]:
            return 0, json.dumps(PLAN), ""
        if list(words)[:2] == ["session", "status"]:
            return 1, "", "sandbox-ai session: No session named work"
        return run(host, words, timeout, **kw)

    def exporting(host, words):
        if words[:2] == ["session", "export"]:
            order.append("export")
        return argv(host, words)
    return exporting, planned, ran


def test_what_the_start_lacks_at_the_target_is_made_there_before_anything_is_exported(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    order, said = [], []
    argv, run, ran = rig(tmp_path, st, monkeypatch, order)
    monkeypatch.setattr(m, "secrets_lacking", lambda host, options, run, source=None: order.append(("secrets", host, list(options)))
                        or [])
    monkeypatch.setattr(m, "lacking_there", lambda out, command, host, start, run, fix=False, dry_run=None:
                        order.append(("lacking", command, host, list(start), fix)) or True)
    assert st.relay(m, "far", "work", "near", maps=["/w=/there"], move=True, fix=True, argv=argv, run=run,
                    out=said.append) == 0
    assert order == [("secrets", "near", PLAN["options"]),
                     ("lacking", "move", "near", ["claude", "--no-config", "--workspace", "/there/proj", "--toolchain",
                                                  "python", "--secret-env", "TOKEN"], True), "export"]


def test_a_secret_the_target_keeps_none_of_stops_the_relay_before_the_export(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    order, said = [], []
    argv, run, ran = rig(tmp_path, st, monkeypatch, order)
    monkeypatch.setattr(m, "secrets_lacking", lambda host, options, run, source=None: [("TOKEN", "--secret-env TOKEN", False)])
    assert st.relay(m, "far", "work", "near", argv=argv, run=run, out=said.append) == 1
    # (review 2: the target's secret store is looked at first - `secrets status`, read only; nothing else ran)
    assert order == [] and [call for call in ran if call[1][:2] != ["secrets", "status"]] == []
    assert any("keeps no secret TOKEN" in line for line in said)


def test_what_is_declined_or_cannot_be_asked_ends_the_relay_with_its_words(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    order = []
    argv, run, ran = rig(tmp_path, st, monkeypatch, order)
    monkeypatch.setattr(m, "secrets_lacking", lambda host, options, run, source=None: [])

    def refuse(*args, **kwargs):
        raise ValueError("near lacks what this start needs: --fix")
    monkeypatch.setattr(m, "lacking_there", refuse)
    with pytest.raises(ValueError, match="near lacks"):
        st.relay(m, "far", "work", "near", argv=argv, run=run, out=lambda line: None)
    # (review 2: the target's secret store is looked at first - `secrets status`, read only; nothing else ran)
    assert order == [] and [call for call in ran if call[1][:2] != ["secrets", "status"]] == []


def test_the_command_line_passes_fix_to_a_relay(tmp_path, st, monkeypatch):
    seen = []
    monkeypatch.setattr(st, "relay", lambda s, *a, **k: seen.append(k) or 0)
    assert m.cli(["copy", "far:work", "near", "--fix"]) == 0
    assert seen[0]["fix"] is True
