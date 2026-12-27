"""Dead-end round 9, slice 2: `sandbox-ai workspace add NAME FILE` of a stopped kept start - a file lasts for a run
only - resumes it after one question (--fix: unasked) and adds the file to the run, instead of "start it first
(sandbox-ai resume NAME), then add the file"; without a terminal the refusal stands."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_run_names import host, isolated, net, register, sessions, w  # noqa: E402,F401


def test_a_file_for_a_stopped_start_resumes_it_and_adds_the_file(host, tmp_path, monkeypatch, capsys):
    notes = tmp_path / "notes.txt"
    notes.write_text("x")
    assert w.main(["add", "claude-axross-de39", str(notes)]) == 1
    assert "start it first (sandbox-ai resume claude-axross-de39)" in capsys.readouterr().err
    fixes = w.module("fixes")
    asked, ran, added = [], [], []
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: asked.append(question) or "")

    def resumed(command, terminal=False):
        ran.append(command)
        register("claude-1a2b3c4d", name="claude-axross-de39", start="claude-axross-de39", session="claude-axross-de39")
        return 0, []
    monkeypatch.setattr(fixes, "run_one", resumed)
    monkeypatch.setattr(w, "add", lambda record, value, read_only=False, out=print, name=None:
                        added.append((record["run"], value)))
    assert w.main(["add", "claude-axross-de39", str(notes)]) == 0
    assert ran == [["sandbox-ai", "resume", "claude-axross-de39"]]
    assert asked[0].startswith("claude-axross-de39 is stopped: start it again now and add the file?")
    assert added == [("claude-1a2b3c4d", str(notes))]
