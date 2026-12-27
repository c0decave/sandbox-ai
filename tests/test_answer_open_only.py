"""Approvals review 2026-12-21 r3 M6: an answer the app or the web sends for a row it shows as open must not
silently change an answer given elsewhere meanwhile (the CLI's allow|deny ID changes the run's decision of an
answered question). --open-only answers an open question only: else "no open question", nothing changed. The
answered rows keep the change semantics."""
import json

from test_approvals_kept_for_resume import ITEM_ID, files, running  # noqa: F401


def test_an_answer_for_an_open_row_never_changes_an_answer_given_elsewhere(files):
    files.allowed_for_the_run()
    ident = "1766304000-4242-1"
    done = files.host.run("approvals", "deny", ident, "--scope", "run", "--open-only", timeout=120)
    assert done.returncode != 0 and "no open question" in done.stderr + done.stdout, done.stderr
    result = json.loads((files.run / "approvals" / f"{ident}.done").read_text())
    assert result["decision"] == "allow", "the answer given elsewhere stands"
    assert files.kept_for_resume() == [ITEM_ID]


def test_an_open_question_is_answered_with_open_only(files):
    ident = files.ask()
    done = files.host.run("approvals", "allow", ident, "--scope", "run", "--open-only", timeout=120)
    assert done.returncode == 0, done.stderr
