"""Dead-end round R12 of the 0.2.90 gate (sessions, second pass, 2026-12-28): what a session command refused with
only a line to copy is asked about once on a terminal and done right there."""
import pytest

from test_session_state import isolated, m, make_session, st  # noqa: F401


# --- `session copy HOST:NAME HOST`: a second session on the host it is on is its duplicate there --------------------

@pytest.fixture
def asked(monkeypatch):
    """The terminal's questions (answered Enter: the default) and the commands a yes runs, recorded."""
    fixes = m.launcher().FIXES
    said = {"questions": [], "ran": []}
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: said["questions"].append(question) or "")
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False, **kw: said["ran"].append(list(command))
                        or (0, []))
    return said


def far_host(monkeypatch, taken=()):
    hosts = m.hosts()
    monkeypatch.setattr(hosts, "load", lambda path=None: {"far": {"ssh": "u@far"}})
    seen = []

    def run(host, words, timeout=120, **kw):
        seen.append((host, list(words)))
        if list(words)[:2] == ["session", "status"]:
            return (0, '{"state": "stopped"}', "") if words[2] in taken else \
                (1, "", f"sandbox-ai session: No session named {words[2]}")
        raise AssertionError(f"nothing else is asked of {host}: {words}")
    return run, seen


def test_a_copy_to_the_host_it_is_on_offers_its_duplicate_there(tmp_path, st, monkeypatch, asked):
    run, seen = far_host(monkeypatch, taken=("work-2",))
    assert st.relay(m, "far", "work", "far", run=run, with_workspace=True, out=lambda line: None) == 0
    assert asked["ran"] == [["sandbox-ai", "hosts", "run", "far", "--", "session", "duplicate", "work", "work-3",
                             "--with-workspace"]]
    assert "make it as work-3" in asked["questions"][0]


def test_its_name_there_is_taken_as_given(tmp_path, st, monkeypatch, asked):
    run, _ = far_host(monkeypatch)
    assert st.relay(m, "far", "work", "far", new_name="mine", run=run, out=lambda line: None) == 0
    assert asked["ran"][0][7:9] == ["work", "mine"]


def test_without_a_terminal_the_refusal_names_it(tmp_path, st, monkeypatch):
    run, _ = far_host(monkeypatch)
    monkeypatch.setattr(m.launcher().FIXES, "on_terminal", lambda: False)
    with pytest.raises(ValueError, match="session duplicate"):
        st.relay(m, "far", "work", "far", run=run, out=lambda line: None)


# --- `session copy local:NAME HOST`: this machine named as the host is this machine --------------------------------

def test_local_as_the_source_host_is_a_session_of_this_machine(tmp_path, st, monkeypatch):
    seen = []
    monkeypatch.setattr(st, "relay", lambda *a, **k: seen.append(("relay", a[1:4])) or 0)
    monkeypatch.setattr(st, "transfer", lambda s, name, host, *a, **k: seen.append(("transfer", name, host)) or 0)
    assert m.cli(["copy", "local:work", "near"]) == 0
    assert seen == [("transfer", "work", "near")]


# --- the `session` commands of a damaged start: its session.json cannot be read ------------------------------------

def damaged(tmp_path, name="broken"):
    directory = m.session_dir(name)
    (directory / "home").mkdir(parents=True)
    (directory / "session.json").write_text("{bad")
    return directory


@pytest.mark.parametrize("words", [["attach"], ["resume"], ["stop"], ["pause"], ["options"], ["plan"],
                                   ["duplicate", "--", "b2"]])
def test_a_session_command_of_a_damaged_start_says_so_not_a_json_error(tmp_path, words, monkeypatch):
    """`sandbox-ai session resume|status|... NAME` of a damaged start said "Expecting property name enclosed in double
    quotes: line 1 column 2 (char 1)" - as the top-level commands do: it is damaged, and its removal is named."""
    damaged(tmp_path)
    monkeypatch.setattr(m.launcher().FIXES, "on_terminal", lambda: False)
    argv = [words[0], "broken", *[word for word in words[1:] if word != "--"]]
    with pytest.raises(ValueError) as refused:
        m.cli(argv)
    assert "is damaged" in str(refused.value) and "Expecting property name" not in str(refused.value)
    assert "--damaged" in str(refused.value)


def test_on_a_terminal_its_removal_is_asked_and_done(tmp_path, monkeypatch, capsys):
    directory = damaged(tmp_path)
    questions = []
    for fixes in (m.launcher().FIXES, m.starts().module("fixes")):
        monkeypatch.setattr(fixes, "on_terminal", lambda: True)
        monkeypatch.setattr(fixes, "answer", lambda question, read=None: questions.append(question) or "y")
    assert m.cli(["resume", "broken"]) == 0
    assert not directory.exists() and "Remove it with its directory now? [y/N]" in questions[0]


def test_session_status_of_a_damaged_start_says_damaged(tmp_path, capsys):
    damaged(tmp_path)
    assert m.cli(["status", "broken"]) == 0 and "damaged" in capsys.readouterr().out


def test_session_delete_of_a_damaged_start_removes_it(tmp_path, monkeypatch):
    directory = damaged(tmp_path)
    assert m.cli(["delete", "broken", "--yes"]) == 0 and not directory.exists()


def test_session_status_json_of_a_damaged_start_says_damaged(tmp_path, capsys):
    damaged(tmp_path)
    assert m.cli(["status", "broken", "--json"]) == 0
    import json
    found = json.loads(capsys.readouterr().out)
    assert found["state"] == "damaged" and found["name"] == "broken"
