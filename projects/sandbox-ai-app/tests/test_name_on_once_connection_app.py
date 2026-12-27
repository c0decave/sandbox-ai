"""Review 2026-12-21 r2 L4 (app): a name question on a connection allowed once is allowed once only, as sandbox-ai's
widest_answer says (its "once_connection")."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import pages  # noqa: E402


def test_a_name_on_a_connection_allowed_once_is_allowed_once_only(qapp):
    question = {"kind": "name", "name": "other.example", "address": "192.0.2.7", "port": 443, "once_connection": True}
    assert pages.local_widest("always", {}, question) == "once"
    assert pages.local_widest("always", {}, {**question, "once_connection": False}) == "always"
