"""An MCP server that needs a variable its human has not kept (a Telegram session, an API key) is a fix of the plan
like any secret that is not kept: kept on a terminal, its value asked there and never shown (user, 2026-11-30: the
private presets run out of the box, or sandbox-ai fixes them on asking). The refusal said "set it, or keep it with
sandbox-ai secrets set NAME" and the plan listed nothing: the app's Fix all and `--fix-plan` had no way to ask."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402
import test_presets_all as TA  # noqa: E402
import test_presets_out_of_the_box as OOB  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXES = TA.s.load_fixes_module() if hasattr(TA.s, "load_fixes_module") else TA.s.FIXES


def test_the_refusals_of_an_mcp_servers_variables_carry_the_fix_that_keeps_them():
    needs = ("MCP server telegram-user needs the variable TELEGRAM_API_ID: set it, or keep it with sandbox-ai secrets "
             "set TELEGRAM_API_ID; a value that is no secret goes into its definition: sandbox-ai mcp set telegram-user "
             "--env TELEGRAM_API_ID=VALUE (with its other variables)")
    found = FIXES.recognised(needs)
    assert [item["id"] for item in found] == ["secret:TELEGRAM_API_ID"], found
    assert found[0]["commands"] == [["sandbox-ai", "secrets", "set", "TELEGRAM_API_ID"]] and found[0]["terminal"]
    assert found[0]["verdict"] == "offered" and found[0]["needed"]
    several = FIXES.recognised("3 problems with the MCP servers of this start:\n  - " + needs + "\n  - " + needs.replace(
        "API_ID", "SESSION"))
    assert [item["id"] for item in several] == ["secret:TELEGRAM_API_ID", "secret:TELEGRAM_SESSION"], several
    taken = FIXES.recognised("MCP server db takes PGPASSWORD from the secret DB_PW, which is not there: sandbox-ai "
                             "secrets set DB_PW")
    assert [item["id"] for item in taken] == ["secret:DB_PW"], taken
    # (a hint that only mentions the command is no missing secret: test_helpful_round2.py)
    assert FIXES.recognised("MCP server x: keep it with sandbox-ai secrets set FOO") == []


def test_a_start_whose_server_lacks_its_variables_plans_the_secrets_and_goes_on_once_they_are_kept(tmp_path):
    made = F.Host(tmp_path / "h")
    TA.fresh_catalogs(tmp_path / "catalogs")
    catalog = tmp_path / "catalogs/sandbox-ai-mcp/catalog.json"  # (the real entry declares its three variables)
    document = json.loads(catalog.read_text())
    for entry in document["entries"]:
        if entry["name"] == "telegram-user":
            entry["env"] = [{"name": name, "required": True} for name in
                            ("TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TELEGRAM_SESSION")]
    catalog.write_text(json.dumps(document))
    (tmp_path / "registry.json").write_text(json.dumps(OOB.registry_of(tmp_path / "catalogs")))
    made.env.update(SANDBOX_AI_LOCAL_CATALOGS=str(tmp_path / "catalogs"), FAKE_PODMAN_REGISTRY=str(tmp_path / "registry.json"),
                    SANDBOX_AI_SECRETS="file", KEPT="not-a-real-value")
    try:
        assert made.run("build", "claude").returncode == 0
        assert made.run("mcp", "add", "telegram-user", "--unsigned", "--env", "TELEGRAM_API_ID", "--env",
                        "TELEGRAM_API_HASH", "--env", "TELEGRAM_SESSION").returncode == 0
        done = made.run("claude", "--no-tmux", "--mcp", "telegram-user", "--fix-plan")
        assert done.returncode == 0, done.stderr[-2000:]
        fixes = {item["id"]: item for item in json.loads(done.stdout[done.stdout.index("{"):])["fixes"]}
        assert {"secret:TELEGRAM_API_ID", "secret:TELEGRAM_API_HASH", "secret:TELEGRAM_SESSION"} <= set(fixes), fixes
        for name in ("TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TELEGRAM_SESSION"):
            assert fixes[f"secret:{name}"]["commands"] == [["sandbox-ai", "secrets", "set", name]]
            assert made.run("secrets", "set", name, "--from-env", "KEPT").returncode == 0
        done = made.run("claude", "--no-tmux", "--mcp", "telegram-user", "--fix-plan")
        assert not [item for item in json.loads(done.stdout[done.stdout.index("{"):])["fixes"]
                    if item["kind"] == "secret"], done.stdout
    finally:
        F.end_everything(tmp_path)
