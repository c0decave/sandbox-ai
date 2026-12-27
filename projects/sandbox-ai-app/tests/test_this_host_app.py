"""Approvals review 2026-12-21 r4 M4: a question for the host computer itself (macOS: the Mac's own services through
podman machine's address) says so first in the app and is allowed at most for the run."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import pages  # noqa: E402

QUESTION = {"kind": "connect", "destination": "192.168.127.254:1234", "address": "192.168.127.254", "port": 1234,
            "this_host": True}


def test_a_question_for_this_computer_says_so_first_and_holds_for_the_run_at_most(qapp):
    assert pages.describe(QUESTION).startswith("connect to THIS COMPUTER (its own services) at 192.168.127.254:1234")
    assert pages.local_widest("always", {}, QUESTION) == "run"
    assert pages.local_widest("always", {}, {**QUESTION, "this_host": False}) == "always"
