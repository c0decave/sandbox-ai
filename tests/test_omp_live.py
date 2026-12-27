"""oh-my-pi (sandbox-ai omp: docs/OMP_REVIEW.md) in a real sandbox of its image: it starts against a scripted model on
this host (--llm: the models.yml sandbox-ai writes, no provider of its own), answers one prompt (omp -p), calls one tool
of sandbox-ai's demo MCP server through the bridge (sandbox-ai's plugin), reaches no telemetry host (qa.omp.sh,
cloud.stencil.so, bun.report), opens on a terminal on that model (not on its sign-in), and each --omp-enable switch
opens exactly its hosts.

Needs Podman and the images localhost/omp-sandbox (sandbox-ai build omp) and localhost/codex-sandbox (sandbox-ai build
codex: the demo MCP server's). Run: python -m pytest -v --agent-live tests/test_omp_live.py (CI: the job "agents-live",
omp; on your machine: scripts/live_check_agents.sh omp). tests/live_agents.py has the checks."""
import pytest

import live_agents as L

AGENT = "omp"
MODULE = L.load_module(AGENT)
SKIP = L.skip_reason([L.image_of(AGENT)])

pytestmark = [pytest.mark.agent_live, pytest.mark.skipif(SKIP is not None, reason=SKIP or "")]


def test_omp_answers_with_one_mcp_tool_and_no_telemetry(tmp_path):
    L.check_agent_answers_with_one_mcp_tool(tmp_path, AGENT)


def test_omp_interactive_start_opens_on_the_llm_model_not_on_its_sign_in(tmp_path):
    """0.2.88's report (omp --llm melious showed "Sign in to your providers" first): on a terminal omp opens on --llm's
    model (its prompt line names the provider), not on its setup wizard."""
    L.check_interactive_start_opens_on_its_model(tmp_path, AGENT, "Sign in to your providers", f"({L.LLM}, sandbox-ai)")


@pytest.mark.parametrize("feature,hosts", L.features_to_check(MODULE), ids=[f for f, _ in L.features_to_check(MODULE)])
def test_omp_switch_opens_only_its_hosts(tmp_path, feature, hosts):
    L.check_switch_opens_only_its_hosts(tmp_path, AGENT, feature, hosts)
