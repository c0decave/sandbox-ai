"""After a move the session is still listed where it came from, stopped, "until it is deleted" - one more command
to type. Now a terminal is asked once, at the end, after the session runs on the other host (its state arrived
complete: the import there checks every file against the manifest's checksums); --delete-source does it without
asking; without a terminal it stays, with the one command."""
import json

import pytest

from test_session_state import Host, isolated, m, make_session, st  # noqa: F401
from test_session_state_transfer import StreamHost, _relay_rig


@pytest.fixture
def deleted(monkeypatch):
    calls = []
    monkeypatch.setattr(m, "stop", lambda key: calls.append(("stop", key)))
    monkeypatch.setattr(m, "delete", lambda key, yes=False, artex_data=None: calls.append(("delete", key, yes)) or 0)
    return calls


def test_delete_source_deletes_it_here_once_it_runs_there(tmp_path, st, deleted, monkeypatch):
    make_session(tmp_path)
    monkeypatch.setattr(m, "status", lambda key, data: "running")
    monkeypatch.setattr(m, "pause", lambda key: None)
    host, lines = StreamHost(), []
    assert st.transfer(m, "work", "ct1", move=True, delete_source=True, run=host.run, run_stream=host.run_stream,
                       out=lines.append) == 0
    assert deleted == [("stop", "work"), ("delete", "work", True)]
    assert any("deleted here" in line for line in lines)


def test_a_move_that_fails_there_never_deletes_it_here(tmp_path, st, deleted):
    make_session(tmp_path)
    for host in (StreamHost(imported=(1, "", "refused")), StreamHost(resumed=(1, "", "no start"))):
        assert st.transfer(m, "work", "ct1", move=True, delete_source=True, run=host.run,
                           run_stream=host.run_stream, out=lambda line: None) != 0
    assert not [call for call in deleted if call[0] == "delete"]


def test_a_terminal_is_asked_once_at_the_end_and_no_is_the_default(tmp_path, st, deleted):
    make_session(tmp_path)
    for answer, expected in (("", []), ("n", []), ("y", [("delete", "work", True)])):
        deleted.clear()
        asked, host, lines = [], StreamHost(), []
        assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=lines.append,
                           source_ask=lambda question: asked.append(question) or answer) == 0
        assert len(asked) == 1 and "[y/N]" in asked[0] and "HOME" in asked[0]
        assert [call for call in deleted if call[0] == "delete"] == expected
        assert host.calls[-1] == ["session", "resume", "work"], "asked after it runs there"
        if not expected:
            assert any("sandbox-ai session delete work" in line for line in lines)


def test_without_a_terminal_it_stays_and_the_command_is_named(tmp_path, st, deleted):
    make_session(tmp_path)
    host, lines = StreamHost(), []
    assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    assert not [call for call in deleted if call[0] == "delete"]
    assert any("its HOME stays until: sandbox-ai session delete work" in line for line in lines)


def test_a_copy_never_asks_and_never_deletes(tmp_path, st, deleted):
    make_session(tmp_path)
    host = StreamHost()
    assert st.transfer(m, "work", "ct1", delete_source=True, run=host.run, run_stream=host.run_stream,
                       out=lambda line: None, source_ask=lambda question: pytest.fail("a copy asks nothing")) == 0
    assert deleted == []


def test_a_relayed_move_deletes_it_on_the_source_host(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    said = []
    assert st.relay(m, "far", "work", "near", move=True, delete_source=True, argv=argv, run=run,
                    out=said.append) == 0
    assert ran == [("near", ["session", "resume", "work"]), ("far", ["session", "stop", "work"]),
                   ("far", ["session", "delete", "work", "--yes"])]
    assert "deleted on far" in said[-1]


def test_the_command_line_has_it_for_a_move_only(tmp_path, st, monkeypatch):
    seen = []
    monkeypatch.setattr(st, "transfer", lambda s, *a, **k: seen.append(k) or 0)
    assert m.cli(["move", "work", "ct1", "--delete-source"]) == 0 and seen[0]["delete_source"] is True
    with pytest.raises(SystemExit):
        m.cli(["copy", "work", "ct1", "--delete-source"])
