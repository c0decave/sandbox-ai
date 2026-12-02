"""An MCP server named CATALOG-ENTRY (hub-binwalk) that no catalog lists under that name, where the catalog CATALOG
(hub: axross-mcp-hub, mcp: sandbox-ai-mcp) has the entry ENTRY: the way to have both catalogs' binwalk, capa or radare2
side by side (`sandbox-ai mcp add hub:binwalk --as hub-binwalk`). A start that names it lacks it: the plan offers that
very command (user, 2026-11-30: "or that sandbox-ai can fix them directly on asking"; it said "no catalog lists it"
before)."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402
import test_presets_all as TA  # noqa: E402
import test_presets_out_of_the_box as OOB  # noqa: E402


def world(tmp_path):
    made = F.Host(tmp_path / "h")
    TA.fresh_catalogs(tmp_path / "catalogs")
    (tmp_path / "registry.json").write_text(json.dumps(OOB.registry_of(tmp_path / "catalogs")))  # (what a pull finds)
    made.env.update(SANDBOX_AI_LOCAL_CATALOGS=str(tmp_path / "catalogs"), FAKE_PODMAN_REGISTRY=str(tmp_path / "registry.json"))
    return made


def fixes_of(made, *servers):
    done = made.run("claude", "--no-tmux", *[word for name in servers for word in ("--mcp", name)], "--fix-plan")
    assert done.returncode == 0, done.stderr[-2000:]
    return {item["id"]: item for item in json.loads(done.stdout[done.stdout.index("{"):])["fixes"]}


def test_a_name_made_of_the_catalog_and_the_entry_is_added_as_that_entry_under_that_name(tmp_path):
    fixes = fixes_of(world(tmp_path), "hub-binwalk", "mcp-binwalk")
    hub, own = fixes["mcp:hub-binwalk"], fixes["mcp:mcp-binwalk"]
    assert hub["verdict"] == "offered" and own["verdict"] == "offered", (hub, own)
    assert hub["commands"][0][:6] == ["sandbox-ai", "mcp", "add", "hub:binwalk", "--as", "hub-binwalk"], hub["commands"]
    assert own["commands"][0][:6] == ["sandbox-ai", "mcp", "add", "mcp:binwalk", "--as", "mcp-binwalk"], own["commands"]
    assert "hub-binwalk" in hub["title"] and "axross-mcp-hub" in hub["title"], hub["title"]


def test_the_added_server_is_the_one_the_start_names(tmp_path):
    made = world(tmp_path)
    try:
        done = made.run("claude", "--no-tmux", "--mcp", "hub-binwalk", "--fix")
        assert "added" in done.stderr and "hub-binwalk" in done.stderr, done.stderr[-2500:]
        listed = json.loads(made.run("mcp", "list", "--json").stdout)
        assert [entry["name"] for entry in listed if "binwalk" in entry["name"]] == ["hub-binwalk"], listed
    finally:
        F.end_everything(tmp_path)  # (the start's MCP relay outlives it by design)


def test_a_name_that_is_no_catalog_and_entry_stays_the_humans_to_define(tmp_path):
    fixes = fixes_of(made := world(tmp_path), "hub-nothing-like-it", "nobody-binwalk", "binwalk")
    assert fixes["mcp:hub-nothing-like-it"]["verdict"] == "manual" and not fixes["mcp:hub-nothing-like-it"]["commands"]
    assert fixes["mcp:nobody-binwalk"]["verdict"] == "manual"
    assert "no catalog lists it" in fixes["mcp:nobody-binwalk"]["why"]
    # (both catalogs have binwalk: the human's to choose, as before)
    assert fixes["mcp:binwalk"]["verdict"] == "manual" and "several catalogs" in fixes["mcp:binwalk"]["why"]
    assert made.stopped_at() is None


def test_an_entry_that_has_a_name_of_its_own_is_never_taken_for_an_alias(tmp_path):
    """A catalog entry whose own name is CATALOG-SOMETHING (the hub has none today; a name in a catalog wins): the
    plain match is used, never the alias reading."""
    made = world(tmp_path)
    fixes = fixes_of(made, "duckduckgo")
    assert fixes["mcp:duckduckgo"]["commands"][0][:4] == ["sandbox-ai", "mcp", "add", "duckduckgo"]
    assert "--as" not in fixes["mcp:duckduckgo"]["commands"][0]
