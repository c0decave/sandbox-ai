"""An egress-all MCP server of its session behind a Tor profile, with real containers (rootless Podman), as
sandbox-ai starts it: its lookups reach the DNS stub of its connection's watch (redirected in the VPN container, also
those to a public resolver), each unknown name is asked in its approvals queue, and a name you allow is looked up
through Tor and reached through Tor; a name you deny stays unknown.

Before 0.2.87 its kind became "hosts" with nothing pinned behind a VPN: every lookup was refused and nothing was
asked (tests/test_mcp_vpn_egress_all.py has the plan, the rules and the order; this one the kernel's nft, the
redirect and the tunnel). Needs Podman and the Tor image (as tests/test_mcp_vpn_podman_live.py) and
SANDBOX_AI_LIVE_NETWORK=1 (through Tor)."""
import json
import os
from pathlib import Path
import threading
import time
import uuid

import pytest

from test_mcp_vpn_podman_live import (MISSING, connection_command, m, names, probe_containers, tor_profile,  # noqa: F401
                                      v, work, wrapper)

pytestmark = [pytest.mark.skipif(MISSING is not None, reason=MISSING or ""),
              pytest.mark.skipif(os.environ.get("SANDBOX_AI_LIVE_NETWORK") != "1",
                                 reason="SANDBOX_AI_LIVE_NETWORK=1: through Tor")]

ALLOWED, DENIED = "check.torproject.org", "example.org"


def answer_questions(approvals, stop, asked):
    """approvals.py's part: each question (approvals/ID.json) answered - ALLOWED allowed, any other name denied."""
    while not stop.is_set():
        for path in sorted(approvals.glob("*.json")) if approvals.is_dir() else []:
            answer = path.with_suffix(".answer")
            if answer.exists():
                continue
            try:
                question = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            asked.append(question)
            decision = "allow" if question.get("name") == ALLOWED else "deny"
            answer.write_text(json.dumps({"decision": decision, "scope": "once"}))
        stop.wait(0.5)


def test_an_egress_all_server_behind_tor_asks_and_reaches_what_you_allow_through_tor(work, names, tor_profile,
                                                                                      monkeypatch):
    # (the plan is made here, as mcp.ensure_running makes it: your default is the session's, the state is the test's)
    config = Path(tor_profile["XDG_CONFIG_HOME"])
    (config / "sandbox-ai" / "defaults.json").write_text(json.dumps({"mcp_egress_default": "session"}))
    monkeypatch.setenv("XDG_CONFIG_HOME", tor_profile["XDG_CONFIG_HOME"])
    monkeypatch.setenv("XDG_STATE_HOME", tor_profile["XDG_STATE_HOME"])
    server = f"ask{uuid.uuid4().hex[:6]}"
    container = v.mcp_container(server)
    names.append(container)
    (work / "targets.json").write_text(json.dumps({"mode": "ask", "allowed": ALLOWED, "denied": DENIED}))
    command, plan = connection_command(server, work)
    assert plan["egress"]["kind"] == "session", plan["egress"]
    environment = {**tor_profile, m.egress_module().EGRESS_ENV: json.dumps(plan["egress"], sort_keys=True)}
    approvals = Path(plan["egress"]["log"]).parent / "approvals"
    stop, asked = threading.Event(), []
    answering = threading.Thread(target=answer_questions, args=(approvals, stop, asked), daemon=True)
    answering.start()
    try:
        process = wrapper(environment, container, command)
        out, err = process.communicate(timeout=900)
    finally:
        stop.set()
        answering.join(timeout=5)
    assert process.returncode == 0, err[-3000:]
    attempts = json.loads(out.strip().splitlines()[-1])["attempts"]
    # Its stub answered at once (the redirect: not a timeout at the public resolver), and asked.
    assert attempts["allowed first"] == [] and attempts["denied first"] == [], attempts
    assert {q.get("name") for q in asked} >= {ALLOWED, DENIED}, asked
    # What you allowed: looked up through Tor, reached through Tor; what you denied: still unknown.
    assert isinstance(attempts["allowed then"], list) and attempts["allowed then"], attempts
    assert attempts["tor check"].get("IsTor") is True, attempts
    assert attempts["denied then"] == [], attempts
    time.sleep(1)
    assert probe_containers() == []
