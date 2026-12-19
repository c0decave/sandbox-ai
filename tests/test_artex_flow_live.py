"""The proof that ARTEX does a pentest through sandbox-ai (--artex): a real session of the codex image started as a user
starts it - the preset artex-pentest (-ps) with mode=all for a throwaway target on this host's own address (its open
port and a closed one) and a scripted model on this host's loopback (its key a throwaway secret) -, driven through
ARTEX's own API as a user drives it (tests/devtools/artex_flow.py has the flow, step by step;
scripts/live_check_artex.sh runs the same on a host).

Asserted, each a step of the flow: the run's pentest-all is for the target only (approvals all --json); the console's
password logs in; a task for the target is made (POST /api/tasks); ARTEX's worker fetches the target's page (its
shell, curl) and stores a finding that GET /api/exploration/findings lists and its export has (json, md-single, csv,
md-zip); the target saw the request and the connection proxy's log names it (event http, GET, the URL) as ARTEX's
(process.artex); nmap -sT from ARTEX's container finds the open port open and the closed one closed (the proxy dials
first); on the pod's loopback ARTEX's user does not reach the agent's listener; the model got
the key on the wire and never the placeholder, ARTEX's process holds the placeholder and no process or data file in
its container holds the key; a second target, not on the allow-list, is not reached from ARTEX's container (the
firewall's refusal names it); ARTEX's own requests (its container's curl) get no key off its inference calls - not
for the agent's placeholder, not for none sent - and its model requests ask for the answer limit it was told
(num_ctx 32768: max_tokens 8192); the session stopped and resumed: a new password, the old one refused, the finding still
listed (--artex-data session); the session deleted with --artex-data delete, ARTEX's data volume is gone. The report
lists every request of the scripted model (ARTEX's agent, the tools offered, its answer) and, without a finding, what
ARTEX and sandbox-ai saw.

Needs Podman and the images localhost/sandbox-ai-artex (sandbox-ai build artex) and localhost/codex-sandbox (sandbox-ai
build codex). Run: python -m pytest -v --agent-live tests/test_artex_flow_live.py (CI: agents-live, artex)."""
import importlib.util
from pathlib import Path
import shutil
import tempfile

import pytest

import live_agents as L

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("artex_flow_live", ROOT / "tests" / "devtools" / "artex_flow.py")
F = importlib.util.module_from_spec(spec)
spec.loader.exec_module(F)

SKIP = L.skip_reason([F.IMAGE, F.AGENT_IMAGE], mcp=False)
pytestmark = [pytest.mark.agent_live]


@pytest.mark.skipif(SKIP is not None, reason=SKIP or "")
def test_artex_fetches_the_target_stores_a_finding_and_keeps_it_through_a_resume():
    # (a short folder of its own: the session's sockets live below it, and a path of pytest's is too long for them)
    root = tempfile.mkdtemp(prefix="af-")
    try:
        flow = F.Flow(root, sai=L.SAI)
        report = flow.run({"model": "scripted"})
        L.report("artex-flow", {"ok": report.ok, "failed": report.failed(),
                                "steps": {step["step"]: step["ok"] for step in report.steps},
                                "seen": flow.model.seen() if flow.model else None,
                                "asked": flow.model.kinds() if flow.model else None})
        print(report.text())
        assert report.ok, report.text()
        names = [step["step"] for step in report.steps]
        assert len(names) == 18 and all(step["ok"] is True for step in report.steps), report.text()
    finally:
        shutil.rmtree(root, ignore_errors=True)
