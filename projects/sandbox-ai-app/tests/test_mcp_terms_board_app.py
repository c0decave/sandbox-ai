"""The Board's start with an MCP server a preset names that its catalog has no image of and whose license has terms
(CodeQL): the terms are asked on their own - Accept / Cancel, Cancel the default, no row of the question "Fix all"
answers - and a yes builds it with `--accept-terms`; a no builds nothing and the start does not run (the app's own
side of test_mcp_terms_app.py's MCP page; the launcher's: tests/test_mcp_terms.py)."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, widgets  # noqa: E402
from test_mcp_terms_app import ARCHIVE, COMMIT, TERMS, plan  # noqa: E402
from test_remote_chooser import driven, host, rows, select  # noqa: E402,F401
from test_remote_mcp_folder import added, answer, at_once, lab, on_lab  # noqa: E402,F401
from test_remote_paths import board, open_button, sai, shown_project, workspaces  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
CODEQL = {"prefix": "mcp", "name": "codeql", "mounts": [{"target": "/work", "required": True}], "published": False,
          "signature": "good"}


@pytest.fixture
def terms_building(lab, monkeypatch):
    """lab's `mcp add ... --build-plan` answers a plan with the terms of CodeQL (accepted: lab.accepted)."""
    real = lab.host_run
    lab.accepted = False

    def run(name, *args, **kw):
        if args[:2] == ("mcp", "add") and "--build-plan" in args:
            lab.ran.append((name, *args))
            return 0, json.dumps(plan(lab.accepted)), ""
        return real(name, *args, **kw)
    monkeypatch.setattr(lab, "host_run", run)
    return lab


def license_questions():
    return [text for title, text, _ in widgets.SHOWN if title.startswith("Licence terms")]


def test_a_start_on_a_host_asks_the_terms_on_their_own_and_builds_with_the_acceptance(on_lab, terms_building,
                                                                                      monkeypatch):
    board = on_lab(["codeql"], extra_catalog=[CODEQL])
    answer(terms_building, monkeypatch)
    widgets.SHOWN.clear()
    board.start()
    (text,) = license_questions()
    assert TERMS["summary"] in text and TERMS["url"] in text and COMMIT in text and "lab" in text
    page = [t for title, t, _ in widgets.SHOWN if title == "What the start lacks"]
    assert not page or "codeql" not in page[0], "the terms are no row of the question 'Fix all' answers"
    build = added(terms_building)[-1]
    assert build[-7:] == ("--build", "--commit", COMMIT, "--source-sha256", ARCHIVE, "--yes", "--accept-terms"), build


def test_terms_accepted_before_are_not_asked_again(on_lab, terms_building, monkeypatch):
    board = on_lab(["codeql"], extra_catalog=[CODEQL])
    answer(terms_building, monkeypatch)
    terms_building.accepted = True
    widgets.SHOWN.clear()
    board.start()
    assert license_questions() == []
    build = added(terms_building)[-1]
    assert "--build" in build and "--accept-terms" not in build


def test_a_start_whose_terms_are_declined_builds_nothing(on_lab, terms_building, monkeypatch):
    board = on_lab(["codeql"], extra_catalog=[CODEQL])
    answer(terms_building, monkeypatch)
    real = widgets.choose
    monkeypatch.setattr(widgets, "choose", lambda parent, title, text, choices, *a, **k: None
                        if title.startswith("Licence terms") else real(parent, title, text, choices, *a, **k))
    board.start()
    assert board.started == [] and not [args for args in added(terms_building) if "--build" in args]
