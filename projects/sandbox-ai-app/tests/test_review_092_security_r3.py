"""Review 0.2.92, security round 3 in the app: "Accept and restart" accepts the files it showed (the refusal's digest),
never what the agent added since (docs/reviews/092/security-r3.md, T1)."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, kits_live_view  # noqa: E402

from test_kits_live_app import asked  # noqa: E402,F401 - shared fixtures
from test_kits_page import fake, select_kit, wait  # noqa: E402,F401
from test_live_mcp_ui import at_once, page_on, ran, sai, ui  # noqa: E402,F401
from test_projects import env, window  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

DIGEST = "e" * 64
REFUSED = {"ok": False, "code": "workspace-changes", "error": "api: since its start, files its agent runs or reads at "
           "a start changed in the workspace: .mcp.json (added) - look at them",
           "changes": [{"path": ".mcp.json", "change": "added"}], "digest": DIGEST}


def test_accept_and_restart_names_the_digest_of_what_it_showed(sai, asked, monkeypatch):
    monkeypatch.setattr(kits_live_view, "ask_first", lambda parent, action, title, text, accept, **kw:
                        action == "workspace-changes-accept")
    calls = []

    def restart(host, args):
        calls.append(list(args))
        if "--accepted-changes" not in args:
            return 1, json.dumps(REFUSED), "sandbox-ai: " + REFUSED["error"]
        return 0, json.dumps({"message": "started again", "restarted": True}), ""
    sai.answers[("kits", "restart-agent")] = restart
    kits_live_view.restart(None, "Restart", lambda accept: sai.host_agent_restart("local", "api", accept=accept))
    assert calls == [["kits", "restart-agent", "api", "--json"],
                     ["kits", "restart-agent", "api", "--accepted-changes", DIGEST, "--json"]]


def test_a_refusal_without_a_digest_accepts_as_before(sai, asked, monkeypatch):
    """A host before 0.2.92 names no digest (nor knows --accepted-changes): its accept stays the plain one."""
    with pytest.raises(backend.WorkspaceChanged) as caught:
        def refused(host, args):
            return 1, json.dumps({k: v for k, v in REFUSED.items() if k != "digest"}), ""
        sai.answers[("kits", "restart-agent")] = refused
        sai.host_agent_restart("local", "api")
    assert caught.value.digest is None
    assert backend.restart_agent_args("api", accept=True) == ["kits", "restart-agent", "api",
                                                              "--accept-workspace-changes", "--json"]
    with pytest.raises(ValueError):
        backend.restart_agent_args("api", accept="; rm -rf /")
