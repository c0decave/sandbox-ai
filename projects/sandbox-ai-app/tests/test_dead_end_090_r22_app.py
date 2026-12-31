"""Dead-end round R22 (sessions, third pass): Session files… of a kept start whose HOME `gc --pack` packed said only
"Not read: … its next resume unpacks it" in its status line - now sandbox-ai's refusal carries the unpack as its fix,
and the status line offers it (said_fix: run on its host, then the list read again), through the real sandbox-ai of
this checkout."""
import json
import os
import subprocess

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend  # noqa: E402

from test_session_inspect_app import env  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_the_session_files_of_a_packed_home_offer_its_unpack(qapp, env):  # noqa: F811
    directory = env / "state" / "sandbox-ai" / "sessions" / "web"
    home = directory / "home"
    (home / ".claude/projects/-work").mkdir(parents=True)
    (directory / "session.json").write_text(json.dumps({
        "agent": "claude", "options": ["--workspace", "/srv/project", "--no-memory"], "agent_args": [],
        "backend": "podman", "workspace": "/srv/project", "cwd": "/", "created": "2026-11-18T00:00:00Z",
        "keep": True}))
    (home / ".claude/projects/-work/s1.jsonl").write_text(json.dumps(
        {"type": "user", "timestamp": "2026-11-18T10:00:00Z", "message": {"content": "hello there"}}) + "\n")
    sai = backend.SandboxAI()
    packed = subprocess.run(sai.command("gc", "--pack", "--home", "web", "--yes"), capture_output=True, text=True,
                            stdin=subprocess.DEVNULL, timeout=120)
    assert packed.returncode == 0 and not home.exists(), packed.stdout + packed.stderr
    from sandbox_ai_app.session_inspect_dialog import SessionInspectDialog
    dialog = SessionInspectDialog(None, sai, "web", kind="files", exportable=True)
    assert dialog.table.rowCount() == 0
    status = dialog.status.text()
    assert "is packed" in status and "copy these lines" not in status, status
    block = getattr(dialog.status, "said_block", None)
    assert block is not None and block[0].lines() == ["sandbox-ai gc --unpack web"], "the unpack is offered there"
    dialog.deleteLater()
