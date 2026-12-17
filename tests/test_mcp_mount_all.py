"""--mcp-mount '*:TARGET=...': one choice of a folder for every MCP server of the start whose definition has TARGET.

The user's private dev preset has ~27 servers that need the project as /work: naming each is fragile, and a start that names
a folder a server's definition lacks is refused - right for a typo, wrong for a blanket choice. `*` is expanded in one
place (mcp.start_mounts), so the dry run, the live attach, the checks and the session maps all see the per-server form.
"""
import importlib.util
import json
import os
from pathlib import Path

import pytest
from launcher_source import launcher_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_mount_all_test", "agent_sandbox.py")
m = load("sandbox_mcp_mount_all_test", "mcp.py")
DIGEST = "sha256:" + "d" * 64


ELSEWHERE = {}  # where the folders that are no session's are (the test's own)


def image(*mounts):
    return {"image": f"ghcr.io/a/x@{DIGEST}", "network": "none",
            "mounts": [{"target": t, "host": "@exchange" if (t, mode) == ("/work", "rw") else f"{ELSEWHERE['dir']}{t}",
                        "mode": mode} for t, mode in mounts]}


def definitions():
    return {"r2": image(("/work", "rw")), "bin": image(("/work", "ro"), ("/out", "rw")),
            "data": image(("/data", "rw")), "plain": {"command": ["echo"]}}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for variable, folder in (("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"),
                             ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(variable, str(tmp_path / folder))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    ELSEWHERE["dir"] = str(tmp_path / "folders")
    for target in ("work", "out", "data"):
        (tmp_path / "folders" / target).mkdir(parents=True)
    config = m.config_file()
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps(definitions()))
    m.exchange_marker().write_text("settled")


def start(tmp_path, servers, *more, key="sess", run="codex-run1"):
    folder = tmp_path / "project"
    folder.mkdir(exist_ok=True)
    words = [w for name in servers for w in ("--mcp", name)]
    a = s.parse_args(["codex", *words, "--workspace", str(folder), *more])
    a.workspaces = [str(folder.resolve())]
    a.run_id, a.start_id = run, key
    return a


WORK = {"host": "@workspace", "mode": "ro"}  # (the project without a mode: read-only, whatever the definition says)


def test_the_star_is_a_name_and_the_rest_reads_as_for_one_server():
    assert m.parse_start_mount("*:/work=workspace") == ("*", "/work", "@workspace", "ro")
    assert m.parse_start_mount("*:/work=workspace:rw") == ("*", "/work", "@workspace", "rw")
    assert m.parse_start_mount("*:/work=default") == ("*", "/work", None, None)
    assert m.parse_start_mount("*:/out=/srv/out:ro") == ("*", "/out", "/srv/out", "ro")
    with pytest.raises(ValueError, match="for /work only"):
        m.parse_start_mount("*:/out=exchange")
    with pytest.raises(ValueError, match="NAME"):
        m.parse_start_mount("a*:/work=workspace")


def test_the_star_goes_to_each_server_that_has_the_target(tmp_path):
    a = start(tmp_path, ["r2", "bin", "data", "plain"], "--mcp-mount", "*:/work=workspace")
    assert m.start_mounts(a) == {"r2": {"/work": WORK}, "bin": {"/work": WORK}}


def test_a_server_of_the_start_only_never_one_it_does_not_use(tmp_path):
    a = start(tmp_path, ["r2"], "--mcp-mount", "*:/work=workspace")
    assert m.start_mounts(a) == {"r2": {"/work": WORK}}


def test_a_per_server_choice_wins_whatever_the_order(tmp_path):
    for words in (["--mcp-mount", "*:/work=workspace", "--mcp-mount", "r2:/work=empty"],
                  ["--mcp-mount", "r2:/work=empty", "--mcp-mount", "*:/work=workspace"]):
        got = m.start_mounts(start(tmp_path, ["r2", "bin"], *words))
        assert got["r2"] == {"/work": {"host": "@empty", "mode": None}}
        assert got["bin"] == {"/work": WORK}


def test_a_per_server_default_keeps_the_definition_s_folder_against_the_star(tmp_path):
    for words in (["--mcp-mount", "*:/work=workspace", "--mcp-mount", "r2:/work=default"],
                  ["--mcp-mount", "r2:/work=default", "--mcp-mount", "*:/work=workspace"]):
        assert m.start_mounts(start(tmp_path, ["r2", "bin"], *words)) == {"bin": {"/work": WORK}}


def test_the_star_default_takes_the_blanket_back(tmp_path):
    a = start(tmp_path, ["r2", "bin"], "--mcp-mount", "*:/work=workspace", "--mcp-mount", "*:/work=default")
    assert m.start_mounts(a) == {}
    b = start(tmp_path, ["r2", "bin"], "--mcp-mount", "*:/work=workspace", "--mcp-mount", "*:/work=default",
              "--mcp-mount", "*:/work=empty")
    assert m.start_mounts(b)["r2"] == {"/work": {"host": "@empty", "mode": None}}


def test_a_later_star_for_a_target_wins_over_an_earlier_one(tmp_path):
    a = start(tmp_path, ["r2"], "--mcp-mount", "*:/work=empty", "--mcp-mount", "*:/work=workspace")
    assert m.start_mounts(a) == {"r2": {"/work": WORK}}


def test_the_project_without_a_mode_is_read_only_for_every_server(tmp_path):
    a = start(tmp_path, ["r2", "bin"], "--mcp-mount", "*:/work=workspace")
    r2, bin_ = (m.start_definition(n, a)[1]["mounts"][0] for n in ("r2", "bin"))
    assert (r2["mode"], bin_["mode"]) == ("ro", "ro")  # no mode: read-only for every server (user 2026-12-15)
    one = start(tmp_path, ["r2"], "--mcp-mount", "r2:/work=workspace")
    assert m.start_definition("r2", one)[1]["mounts"][0]["mode"] == "ro"  # (for one server's own word too)
    rw = start(tmp_path, ["r2", "bin"], "--mcp-mount", "*:/work=workspace:rw")
    assert m.start_definition("r2", rw)[1]["mounts"][0]["mode"] == "rw"  # (writable only where :rw is said)
    b = start(tmp_path, ["r2", "bin"], "--mcp-mount", "*:/work=workspace:ro")
    assert [m.start_definition(n, b)[1]["mounts"][0]["mode"] for n in ("r2", "bin")] == ["ro", "ro"]


def test_a_blanket_rw_never_makes_a_read_only_folder_writable(tmp_path):
    a = start(tmp_path, ["r2", "bin"], "--mcp-mount", "*:/work=workspace:rw")
    assert m.start_mounts(a) == {"r2": {"/work": {"host": "@workspace", "mode": "rw"}}}
    c = start(tmp_path, ["r2", "bin"], "--mcp-mount", "*:/work=workspace:rw", "--mcp-mount", "bin:/work=workspace:rw")
    with pytest.raises(ValueError, match="read-only"):  # (one server's own word is meant: still refused)
        m.check_start_mounts(c, {"bin": m.definitions()["bin"]})


def test_a_target_no_server_has_is_a_note_not_a_refusal(tmp_path):
    a = start(tmp_path, ["r2", "bin"], "--mcp-mount", "*:/data=/srv/d", "--mcp-mount", "*:/work=workspace")
    assert m.start_mounts(a) == {"r2": {"/work": WORK}, "bin": {"/work": WORK}}
    assert m.wildcard_notes(a) == ["--mcp-mount *:/data: no MCP server of this start has /data"]
    problems, _instances, notes = m.start_problems(a, ["r2", "bin"])
    assert not problems and "--mcp-mount *:/data: no MCP server of this start has /data" in notes
    assert m.wildcard_notes(start(tmp_path, ["r2"], "--mcp-mount", "*:/work=workspace")) == []
    assert m.wildcard_notes(start(tmp_path, [], "--mcp-mount", "*:/data=/srv/d")) == []  # (no server: nothing to say)


def test_a_server_per_server_for_a_target_it_lacks_is_still_refused(tmp_path):
    a = start(tmp_path, ["data"], "--mcp-mount", "data:/work=workspace")
    problems, _instances, _notes = m.start_problems(a, ["data"])
    assert any("mounts /data, not /work" in p for p in problems), problems


def test_a_helper_a_team_board_and_a_command_server_are_left_out(tmp_path):
    a = start(tmp_path, ["r2", "plain"], "--mcp-mount", "*:/work=workspace")
    assert m.start_mounts(a, {**m.definitions(), "team-x": image(("/work", "rw")),
                              "h": {**image(("/work", "rw")), "helper": "codex"}}) == {"r2": {"/work": WORK}}
    a.mcp = ["r2", "team-x", "h"]
    servers = {**m.definitions(), "team-x": image(("/work", "rw")), "h": {**image(("/work", "rw")), "helper": "codex"}}
    assert m.start_mounts(a, servers) == {"r2": {"/work": WORK}}


# --- every consumer sees the expanded form ------------------------------------------------------------------------

def test_the_instances_differ_by_the_folder_the_star_gave(tmp_path):
    plain = start(tmp_path, ["r2", "data"])
    star = start(tmp_path, ["r2", "data"], "--mcp-mount", "*:/work=workspace")
    assert m.instance_of(star, "r2") != m.instance_of(plain, "r2")
    assert m.instance_of(star, "data") == m.instance_of(plain, "data") == "data"
    assert s.mcp_instance(star, "r2") == m.instance_of(star, "r2")
    explicit = start(tmp_path, ["r2", "data"], "--mcp-mount", "r2:/work=workspace")
    assert m.instance_of(explicit, "r2") == m.instance_of(star, "r2")


def test_the_dry_run_plan_shows_the_folders_of_each_server(tmp_path):
    a = start(tmp_path, ["r2", "bin", "data"], "--mcp-mount", "*:/work=workspace")
    plan = {row["name"]: row for row in s.mcp_plan(a)}
    assert [f["target"] for f in plan["r2"]["own_mounts"]] == ["/work"]
    assert plan["r2"]["own_mounts"][0]["host"] == "@workspace"  # (as for one server: the marker)
    assert [f["target"] for f in plan["bin"]["own_mounts"]] == ["/work"]
    assert plan["data"]["own_mounts"] == []
    # what the run mounts: the project read-only without a mode, for the server whose definition says rw too
    assert [plan[n]["own_mounts"][0]["mode"] for n in ("r2", "bin")] == ["ro", "ro"]
    writable = {row["name"]: row for row in s.mcp_plan(start(tmp_path, ["r2"], "--mcp-mount", "r2:/work=workspace:rw"))}
    assert writable["r2"]["own_mounts"][0]["mode"] == "rw"  # (writable only with an explicit :rw)


def test_the_folders_of_the_star_are_checked_and_held_to_the_workspace_rule(tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    a = start(tmp_path, ["r2", "bin"], "--mcp-mount", f"*:/work={elsewhere}")
    assert m.start_mount_hosts(a) == [elsewhere.resolve()] * 2
    m.check_start_mounts(a, {name: m.definitions()[name] for name in ("r2", "bin")})
    gone = start(tmp_path, ["r2"], "--mcp-mount", f"*:/work={tmp_path / 'nowhere'}:ro")
    with pytest.raises(ValueError):
        m.check_start_mounts(gone, {"r2": m.definitions()["r2"]})


def test_a_server_attached_while_it_runs_gets_the_star_too(tmp_path):
    """The live attach builds the start's arguments with --mcp NAME (mcp.live_arguments): its --mcp-mount values stay."""
    running = start(tmp_path, ["r2"], "--mcp-mount", "*:/work=workspace")
    assert "bin" not in m.start_mounts(running)
    attached = start(tmp_path, ["r2", "bin"], "--mcp-mount", "*:/work=workspace")
    assert m.start_mounts(attached)["bin"] == {"/work": WORK}
    assert m.start_definition("bin", attached)[1]["mounts"][0]["host"] == str(tmp_path / "project")


def test_a_change_of_one_server_is_a_word_of_its_own_over_the_star(tmp_path):
    change = load("sandbox_mcp_change_all_test", "mcp_change.py")
    a = start(tmp_path, ["r2", "bin"], "--mcp-mount", "*:/work=workspace")
    assert change.effective_words(a, "r2") == ["--mcp-mount", "r2:/work=@workspace:ro"]
    back = start(tmp_path, ["r2", "bin"], "--mcp-mount", "*:/work=workspace", "--mcp-mount", "r2:/work=default")
    assert change.effective_words(back, "r2") == []
    assert change.recorded_words(back, "r2") == ["--mcp-mount", "r2:/work=default"]


def test_the_session_maps_move_the_folder_of_the_star(tmp_path):
    sessions = s.load_sessions_module()
    getters = sessions.path_getters()
    assert sessions.value_paths("--mcp-mount", "*:/data=/old/place:rw", getters) == ["/old/place"]
    assert sessions.mapped_value("--mcp-mount", "*:/data=/old/place:rw", [("/old/place", "/new/place")], getters) \
        == "*:/data=/new/place:rw"
    assert sessions.value_paths("--mcp-mount", "*:/work=default", getters) == []


def test_intro_lists_the_folder_the_server_has_by_the_star(tmp_path):
    intro = load("sandbox_intro_mount_all_test", "intro.py")
    a = start(tmp_path, ["r2", "bin"], "--mcp-mount", "*:/work=/srv/proj")
    seen = {}
    real = m.start_folders

    def spy(a_, name, definition, given=None):
        seen[name] = given
        return real(a_, name, definition, given)
    m.start_folders = spy
    try:
        intro.server_folders(a, "bin", s, mcp=m)
    finally:
        m.start_folders = real
    assert seen.get("bin") == {"/work": {"host": "/srv/proj", "mode": None}}


# --- the words ---------------------------------------------------------------------------------------------------

def test_the_help_names_the_form_and_the_completion_offers_it(tmp_path):
    helps = [action.help for action in s.parser_for_help()._actions if "--mcp-mount" in action.option_strings] \
        if hasattr(s, "parser_for_help") else None
    text = launcher_source()
    assert "*:/work=workspace" in text.split('"--mcp-mount", action', 1)[1][:2400], helps
    completion = load("sandbox_completion_mount_all_test", "completion.py")
    assert completion.VALUES["--mcp-mount"]()[0] == "*:"
    assert "r2:" in completion.VALUES["--mcp-mount"]()
