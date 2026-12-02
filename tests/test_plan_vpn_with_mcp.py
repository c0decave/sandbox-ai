"""A start with --vpn NAME and MCP servers, whose VPN profile is not there: the plan (--fix-plan, the app's Fix all) lists
the profile's fixes - a Tor profile of that name, or the human's own with its keys - as it does for a start without
servers. Once everything else was fixed (the image built, the servers added) the refusal of the servers' check said
"no VPN profile anon" and carried no fix: `--fix-plan` printed no plan at all, and `--fix-only vpn:anon` had nothing to
do (user, 2026-11-30: the private presets run out of the box, or sandbox-ai fixes them on asking)."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402
import test_presets_all as TA  # noqa: E402
import test_presets_out_of_the_box as OOB  # noqa: E402


def world(tmp_path, *servers):
    """A user with the claude image built and SERVERS added (from stand-in catalogs): what is left to fix is the VPN."""
    made = F.Host(tmp_path / "h")
    TA.fresh_catalogs(tmp_path / "catalogs")
    (tmp_path / "registry.json").write_text(json.dumps(OOB.registry_of(tmp_path / "catalogs")))
    made.env.update(SANDBOX_AI_LOCAL_CATALOGS=str(tmp_path / "catalogs"), FAKE_PODMAN_REGISTRY=str(tmp_path / "registry.json"))
    assert made.run("build", "claude").returncode == 0
    for name in servers:
        assert made.run("mcp", "add", name, "--unsigned").returncode == 0
    return made


def plan(made, *words):
    done = made.run("claude", "--no-tmux", *words, "--fix-plan")
    assert done.returncode == 0 and "{" in done.stdout, (done.returncode, done.stdout, done.stderr[-1500:])
    return json.loads(done.stdout[done.stdout.index("{"):])["fixes"]


def test_a_missing_vpn_profile_is_in_the_plan_of_a_start_with_mcp_servers(tmp_path):
    made = world(tmp_path, "duckduckgo", "web-fetch")
    try:
        fixes = plan(made, "--vpn", "anon", "--mcp", "duckduckgo", "--mcp", "web-fetch")
        vpn = [item for item in fixes if item["kind"] == "vpn"]
        assert [item["id"] for item in vpn] == ["vpn:anon", "vpn:anon:yours"], fixes  # (once each: both servers name it)
        tor = vpn[0]
        assert tor["verdict"] == "offered" and tor["commands"] == [["sandbox-ai", "vpn", "add", "anon", "--tor"]], tor
        assert vpn[1]["verdict"] == "manual" and vpn[1]["commands"][0][:4] == ["sandbox-ai", "vpn", "add", "anon"]
        # the human's yes to the Tor profile (--fix-only), and the start goes on behind it
        done = made.run("claude", "--no-tmux", "--vpn", "anon", "--mcp", "duckduckgo", "--fix", "--fix-only", "vpn:anon")
        assert (made.home / ".config/sandbox-ai/vpn/anon.json").is_file() or "VPN profile anon added" in done.stderr, \
            done.stderr[-2000:]
    finally:
        F.end_everything(tmp_path)
