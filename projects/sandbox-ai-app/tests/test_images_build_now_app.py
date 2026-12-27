"""Images page: an extension saved is built from there (user, 2026-12-23: "Wir wollen immer direkt aus der App eine
Lösung haben!"): "Build now" beside the verdict runs `sandbox-ai build NAME` in a terminal tab on the page's host - no
command to copy."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, images_page  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_a_saved_extension_offers_build_now_which_builds_it_in_a_terminal(qapp):
    sai = backend.SandboxAI()
    built = []
    page = images_page.ImagesPage(sai, lambda argv, title, **k: built.append((argv, title, k)))
    assert page.build_now_button.isHidden()
    page.target = "claude"
    document = {"agent": "claude", "target": "claude", "apt": ["jq"], "npm": [], "pip": [], "files": []}
    page.saved(0, json.dumps(document), "", page.host())
    assert not page.build_now_button.isHidden(), page.verdict.text()
    assert "sandbox-ai build" not in page.verdict.text()  # (the button does it: no command to copy)
    page.revalidate()  # (the list read again after the save: the offer stays)
    assert not page.build_now_button.isHidden()
    page.build_now_button.click()
    (argv, title, _kw), = built
    assert argv[-2:] == ["build", "claude"] and "build claude" in title
    assert page.build_now_button.isHidden()  # (once: its build runs)
