"""Dead-end round R12 of the 0.2.90 gate (checkpoints of sessions): `checkpoint restore NAME` of a start that has
checkpoints, but none of its start (started with checkpoint_start off, its first one taken by hand or by
checkpoint_every) said "NAME has no checkpoint of its start (sandbox-ai checkpoint list NAME; restore one by its
id)" - a list to read and an id to copy. On a terminal its newest checkpoint is the one put back: named, its preview
shown and the restore's own question asked, as ever."""
import os
import sys

import pytest

from test_checkpoints import C, roots, state, workspace  # noqa: F401  (state: autouse)


@pytest.fixture
def manual_only(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "RESERVE", (1 << 20, 100000, 1 << 20))  # (a nearly full disk of the test run: no matter)
    ws = workspace(tmp_path)
    C.record_run("web", {"run": "claude-1", "start": "web", "name": "web", "agent": "claude", "project": str(ws),
                         "roots": roots(ws), "checkpoint": None})
    meta = C.take(str(ws), roots(ws), kind="manual", run="claude-1", start="web", name="web", label="mine")
    (ws / "src/b.txt").unlink()
    return ws, meta


def test_restore_of_a_start_without_its_start_checkpoint_takes_its_newest_on_a_terminal(manual_only, monkeypatch,
                                                                                          capsys):
    ws, meta = manual_only
    monkeypatch.setattr(C.module("fixes"), "on_terminal", lambda: True)
    monkeypatch.setattr(sys, "stdin", type("Tty", (), {"isatty": lambda self: True})())
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    assert C.main(["restore", "web"]) == 0
    said = capsys.readouterr()
    assert meta["id"] in said.out + said.err and "restore one by its id" not in said.err
    assert (ws / "src/b.txt").read_text() == "b\n"


def test_without_a_terminal_it_names_the_newest(manual_only, monkeypatch, capsys):
    _, meta = manual_only
    monkeypatch.setattr(C.module("fixes"), "on_terminal", lambda: False)
    monkeypatch.setattr(sys, "stdin", open(os.devnull))
    assert C.main(["restore", "web", "--yes"]) == 1
    assert meta["id"] in capsys.readouterr().err
