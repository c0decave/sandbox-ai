"""Review of 0.2.82 (core), the project as an MCP server's /work: what a start's explicit word may do.

- `-W` (--workspace-ro) with a server that mounts the project `:rw`: the human said `:rw`, so it is neither capped nor
  refused - but the start says so (the agent can write the project through that server).
- A definition stored as `@workspace:ro` and a start's explicit `NAME:/work=workspace:rw`: the same project, the human
  decides - like the exchange and empty folders; the blanket `*` keeps skipping a read-only definition.
- A stored definition keeps the mode it was stored with (`@workspace:rw` stays rw for a start without a mode).
"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_review082_mounts_test", "agent_sandbox.py")
m = load("sandbox_mcp_review082_mounts_test", "mcp.py")
DIGEST = "sha256:" + "c" * 64


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for variable, folder in (("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"),
                             ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(variable, str(tmp_path / folder))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()


def stored(mode):
    config = m.config_file()
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps({"r2": {"image": f"ghcr.io/a/radare2@{DIGEST}", "network": "none",
                                         "mounts": [{"target": "/work", "host": "@workspace", "mode": mode}]}}))
    m.exchange_marker().write_text("settled")


def start(tmp_path, *more):
    folder = tmp_path / "project"
    folder.mkdir(exist_ok=True)
    a = s.parse_args(["codex", "--mcp", "r2", "--workspace", str(folder), *more])
    a.workspaces = [str(folder.resolve())]
    return a, folder.resolve()


def work_of(a):
    servers = m.start_servers(a)
    _, definition = m.instance_for("r2", servers["r2"], None, m.start_folders(a, "r2", servers["r2"],
                                   m.start_mounts(a, servers).get("r2")), None)
    return {mount["target"]: mount for mount in definition["mounts"]}["/work"]


# --- 2: the start's explicit :rw on the project, whatever mode the definition stored ------------------------------

def test_an_explicit_rw_of_the_start_makes_a_read_only_workspace_definition_writable(tmp_path):
    stored("ro")
    a, folder = start(tmp_path, "--mcp-mount", "r2:/work=workspace:rw")
    assert work_of(a) == {"target": "/work", "host": str(folder), "mode": "rw"}
    problems, found, _notes = m.start_problems(a, ["r2"], present=lambda image: True)
    assert not [p for p in problems if "read-only" in p], problems
    assert "r2" in found


def test_with_mounts_allows_rw_only_for_the_project_of_a_workspace_definition(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    workspace_def = {"image": f"ghcr.io/a/r@{DIGEST}", "network": "none",
                     "mounts": [{"target": "/work", "host": "@workspace", "mode": "ro"}]}
    own_def = {**workspace_def, "mounts": [{"target": "/work", "host": str(folder), "mode": "ro"}]}
    project = {"/work": {"host": str(folder), "mode": "rw", "project": True}}  # (start_folders: the project, resolved)
    assert m.with_mounts("r2", workspace_def, {"/work": {"host": "@workspace", "mode": "rw"}})["mounts"][0]["mode"] == "rw"
    assert m.with_mounts("r2", workspace_def, project)["mounts"][0]["mode"] == "rw"
    for definition, given in ((own_def, project), (workspace_def, {"/work": {"host": str(folder), "mode": "rw"}})):
        with pytest.raises(ValueError, match="mounts it read-only; a start does not make it writable"):
            m.with_mounts("r2", definition, given)


def test_the_blanket_rw_still_skips_a_read_only_definition(tmp_path):
    stored("ro")
    a, _ = start(tmp_path, "--mcp-mount", "*:/work=workspace:rw")
    assert m.start_mounts(a, m.start_servers(a)).get("r2") in (None, {})
    assert work_of(a)["mode"] == "ro"


# --- 4: a stored definition keeps the mode it was stored with ------------------------------------------------------

@pytest.mark.parametrize("mode", ["rw", "ro"])
def test_a_stored_definition_keeps_its_mode_for_a_start_without_one(tmp_path, mode):
    stored(mode)
    a, folder = start(tmp_path)
    assert work_of(a) == {"target": "/work", "host": str(folder), "mode": mode}


# --- 1: -W with a server that writes the project --------------------------------------------------------------------

def notes_of(a):
    return m.start_problems(a, ["r2"], present=lambda image: True)[2]


def test_a_read_only_project_with_a_server_that_mounts_it_writable_is_said_at_start(tmp_path):
    stored("rw")
    a, _ = start(tmp_path, "-W")
    said = [n for n in notes_of(a) if "read-only (-W)" in n]
    assert len(said) == 1 and "r2" in said[0] and "writable (:rw)" in said[0], notes_of(a)
    a2, _ = start(tmp_path, "-W", "--mcp-mount", "r2:/work=workspace:rw")
    assert any("read-only (-W)" in n and "r2" in n for n in notes_of(a2))
    assert work_of(a2)["mode"] == "rw", "said, never capped"
    assert not m.start_problems(a2, ["r2"], present=lambda image: True)[0]


def test_no_such_note_where_the_project_is_writable_or_the_server_reads_it_only(tmp_path):
    stored("rw")
    a, _ = start(tmp_path)
    assert not [n for n in notes_of(a) if "-W" in n]
    stored("ro")
    b, _ = start(tmp_path, "-W")
    assert not [n for n in notes_of(b) if "-W" in n]
