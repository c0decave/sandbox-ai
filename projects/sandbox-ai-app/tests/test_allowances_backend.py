"""The backend's calls of the Network allowances window: the saved options of a kept session read and changed
(`sandbox-ai session options`), and a host asked whether it knows `keep --only` (no Qt needed)."""
import json
import subprocess

import pytest

from sandbox_ai_app import backend


def sai_answering(answer):
    """A SandboxAI whose sandbox-ai commands are answered by ANSWER(argv) -> (status, out, err); every command line run
    is in sai.words."""
    words = []

    def run(argv, **kwargs):
        words.append(list(argv))
        return subprocess.CompletedProcess(argv, *answer(list(argv)))
    sai = backend.SandboxAI(runner=run)
    sai.words = words
    return sai


def test_the_saved_options_of_a_session_are_read_and_checked():
    answer = {"session": "web", "state": "running", "options": ["--allow-tcp", "192.0.2.5:22"], "changes": []}
    sai = sai_answering(lambda argv: (0, json.dumps(answer), ""))
    assert sai.session_saved_options("local", "web") == {"session": "web", "state": "running",
                                                         "options": ["--allow-tcp", "192.0.2.5:22"]}
    assert sai.words[-1][-4:] == ["session", "options", "web", "--json"]
    for bad in ("not json", json.dumps({"options": "x"}), json.dumps({"options": [1]})):
        with pytest.raises(ValueError, match="not what sandbox-ai session options says"):
            sai_answering(lambda argv: (0, bad, "")).session_saved_options("local", "web")


def test_a_run_without_a_kept_session_has_no_saved_options_and_a_failure_is_said():
    sai = sai_answering(lambda argv: (1, "", "sandbox-ai session: No session named web"))
    assert sai.session_saved_options("local", "web") is None
    with pytest.raises(ValueError, match="disk on fire"):
        sai_answering(lambda argv: (1, "", "disk on fire")).session_saved_options("local", "web")
    with pytest.raises(ValueError, match="invalid session"):
        sai.session_saved_options("local", "web; rm")


def test_dropping_session_options_sends_each_spec_as_one_word_and_needs_a_change():
    said = {"saved": True, "changes": ["dropped: --allow-tcp 192.0.2.5:22"]}
    sai = sai_answering(lambda argv: (0, json.dumps(said), ""))
    assert sai.session_drop_options("local", "web", ["allow-tcp=192.0.2.5:22", "allow-pypi"]) == [
        "dropped: --allow-tcp 192.0.2.5:22"]
    command = sai.words[-1]
    assert command[command.index("session"):][:3] == ["session", "options", "web"]
    assert "--drop-option=allow-tcp=192.0.2.5:22" in command and "--drop-option=allow-pypi" in command
    for specs in ([], ["--allow-pypi"], ["a\nb"]):  # (an option's own dashes are never a spec: it would be read as one)
        with pytest.raises(ValueError, match="nothing to take out"):
            sai.session_drop_options("local", "web", specs)
    with pytest.raises(ValueError, match="No session named"):
        sai_answering(lambda argv: (1, "", "No session named web")).session_drop_options("local", "web", ["x"])
    with pytest.raises(ValueError):  # (nothing changed: not a success)
        sai_answering(lambda argv: (0, json.dumps({"saved": False}), "")).session_drop_options("local", "web", ["x"])


def test_a_host_that_does_not_know_session_options_is_told_to_update(monkeypatch):
    sai = sai_answering(lambda argv: (2, "", "sandbox-ai session: error: argument command: invalid choice: 'options'"))
    monkeypatch.setattr(sai, "host_statuses", lambda cached=True: {})
    with pytest.raises(ValueError, match="ct1"):
        sai.session_saved_options("ct1", "web")
    with pytest.raises(ValueError, match="ct1"):
        sai.session_drop_options("ct1", "web", ["allow-pypi"])
