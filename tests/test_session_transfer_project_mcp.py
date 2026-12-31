"""A session's own MCP servers go along with a copy or move (user 2026-12-28, 0.2.88+: "sandbox-ai session move: the
project defines its own MCP servers (fetch, search) in its .sandbox-ai.json: trust that file on the other host and
start the project there, or register the servers there (sandbox-ai mcp add)" and then "the project's own ruleset
(.sandbox-ai.json "rules") holds only on this machine: give it there as a file (--rules FILE)" - "DAS ist doch KEIN
Grund warum nicht verschoben werden kann ... das ist wieder eine Sackgasse").

The copy starts there with --no-config (exactly this configuration): each server of the trusted project file that its
start names (--mcp) is registered there as one of that user's (`mcp import`, checked there as `mcp add` checks one) -
under its own name, or NAME-PROJECT when that host has another server of the name (the copy's options name it so) -
and the project's ruleset goes along as before (`rules receive`). An archive (session export, a relayed copy) carries
them in its start plan, and the import registers them where it keeps the session."""
import json
from pathlib import Path

import pytest

from live_fakes import Host as LiveHost

ROOT = Path(__file__).resolve().parents[1]

RULESET = {"version": 1, "http": [{"id": "no-paste", "host": "pastebin.com", "methods": ["*"], "path": "/**",
                                   "decision": "deny"}]}
SERVERS = {"fetch": {"command": ["uvx", "mcp-server-fetch"], "options": ["--allow-pypi"]},
           "search": {"command": ["npx", "-y", "@modelcontextprotocol/server-everything"],
                      "options": ["--allow-host", "registry.npmjs.org"]}}


def mcp_json(host):
    path = host.home / ".config/sandbox-ai/mcp.json"
    return json.loads(path.read_text()) if path.exists() else {}


def session_json(host, name):
    return json.loads((host.home / ".local/state/sandbox-ai/sessions" / name / "session.json").read_text())


def listed(host):
    done = host.run("list", "--all", "--json")
    assert done.returncode == 0, done.stderr
    return {entry["name"]: entry for entry in json.loads(done.stdout)}


def option_values(options, flag):
    return [options[i + 1] for i, value in enumerate(options[:-1]) if value == flag] + \
        [value.split("=", 1)[1] for value in options if value.startswith(flag + "=")]


@pytest.fixture
def two(tmp_path):
    """This machine with a session s1 of a project whose trusted project file defines the MCP servers fetch and
    search (its start names both) and its own ruleset - the user's case - and the host ct1 (another user)."""
    here, there = LiveHost(tmp_path / "here"), LiveHost(tmp_path / "there")
    for host in (here, there):  # (the agent's image and the image a command server runs in: built on both)
        host.add_image("localhost/claude-sandbox:latest", "localhost/codex-sandbox:latest")
    project = here.home / "src" / "proj"
    project.mkdir(parents=True)
    started = here.run("claude", "--name", "s1", "--workspace", str(project), env={"FAKE_PODMAN_RUN": "0:0"})
    assert started.returncode == 0, started.stderr[-2000:]
    path = project / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "claude", "options": ["--mcp", "fetch", "--mcp", "search"],
                                "mcp_servers": SERVERS, "rules": RULESET}))
    trusted = here.run("wizard", "trust", "--yes", str(path))
    assert trusted.returncode == 0, trusted.stdout[-2000:] + trusted.stderr[-2000:]
    here.route_ssh("user@192.0.2.9", there)
    assert here.run("hosts", "add", "ct1", "user@192.0.2.9").returncode == 0
    return here, there, project


def test_the_users_case_a_move_registers_the_projects_servers_there_and_sends_its_ruleset(two):
    here, there, project = two
    plan = here.run("session", "plan", "s1", "--json")
    planned = json.loads(plan.stdout)
    assert planned["problems"] == [], planned["problems"]
    assert any("fetch" in line and "search" in line for line in planned["along"]), planned["along"]
    moved = here.run("session", "move", "s1", "ct1", "--map", f"{project}={there.home / 'src' / 'proj'}",
                     timeout=600)
    said = moved.stdout + moved.stderr
    assert "defines its own MCP servers" not in said and "holds only on this machine" not in said, said
    assert "registered on ct1: fetch, search" in said, said
    assert "s1" in listed(there), said
    servers = mcp_json(there)
    assert servers["fetch"]["command"] == SERVERS["fetch"]["command"], servers
    assert servers["search"]["command"] == SERVERS["search"]["command"], servers
    options = session_json(there, "s1")["options"]
    assert option_values(options, "--mcp") == ["fetch", "search"], options
    [rules] = option_values(options, "--rules")
    assert Path(rules).parent == there.home / ".config/sandbox-ai/received-rules", rules
    assert json.loads(Path(rules).read_text()) == RULESET


def test_a_host_with_another_server_of_that_name_gets_the_projects_under_a_name_of_its_own(two):
    here, there, project = two
    config = there.home / ".config/sandbox-ai"
    config.mkdir(parents=True, exist_ok=True)
    (config / "mcp.json").write_text(json.dumps({"fetch": {"command": ["their-fetch"]}}))
    moved = here.run("session", "copy", "s1", "ct1", "--config-only", "--map",
                     f"{project}={there.home / 'src' / 'proj'}", timeout=600)
    said = moved.stdout + moved.stderr
    assert "registered on ct1: fetch-proj (fetch), search" in said, said
    servers = mcp_json(there)
    assert servers["fetch"] == {"command": ["their-fetch"]}, "theirs is never replaced"
    assert servers["fetch-proj"]["command"] == SERVERS["fetch"]["command"], servers
    # the same copy again: the same names, nothing registered a second time
    again = here.run("session", "copy", "s1", "ct1", "--config-only", "--as", "s2", "--map",
                     f"{project}={there.home / 'src' / 'proj'}", timeout=600)
    said = again.stdout + again.stderr
    assert "fetch-proj-2" not in said and sorted(mcp_json(there)) == ["fetch", "fetch-proj", "search"], said


def test_an_export_carries_the_servers_and_the_ruleset_and_the_import_registers_them(two, tmp_path):
    here, there, project = two
    archive = tmp_path / "s1.tar.gz"
    exported = here.run("session", "export", "s1", str(archive))
    assert exported.returncode == 0, exported.stdout + exported.stderr
    assert "cannot go along" not in exported.stdout + exported.stderr
    imported = there.run("session", "import", str(archive), "--map", f"{project}={there.workspace}", "--yes")
    said = imported.stdout + imported.stderr
    assert imported.returncode == 0, said
    assert "registered here: fetch, search" in said, said
    assert sorted(mcp_json(there)) == ["fetch", "search"]
    options = session_json(there, "s1")["options"]
    assert option_values(options, "--mcp") == ["fetch", "search"] and option_values(options, "--rules"), options


def test_a_relayed_copy_back_to_this_machine_registers_them_here(two):
    here, there, project = two
    moved = here.run("session", "copy", "s1", "ct1", "--map", f"{project}={there.home / 'src' / 'proj'}",
                     timeout=600)
    assert "s1" in listed(there), moved.stdout + moved.stderr
    (here.home / ".config/sandbox-ai/mcp.json").unlink(missing_ok=True)
    back = here.run("session", "copy", "ct1:s1", "local", "--as", "back", "--map",
                    f"{there.home / 'src' / 'proj'}={project}", timeout=600)
    said = back.stdout + back.stderr
    assert "back" in listed(here), said
    assert "cannot go along" not in said, said
    options = session_json(here, "back")["options"]
    assert option_values(options, "--mcp") == ["fetch", "search"], options
    assert sorted(mcp_json(here)) == ["fetch", "search"], said


def test_a_check_plans_the_servers_there_and_registers_nothing(two):
    here, there, project = two
    for words in (["--check"], ["--config-only", "--check"]):
        checked = here.run("session", "copy", "s1", "ct1", *words, "--map",
                           f"{project}={there.home / 'src' / 'proj'}", timeout=600)
        said = checked.stdout + checked.stderr
        assert checked.returncode == 0, said
        assert "MCP servers go along: fetch, search" in said, said
        assert mcp_json(there) == {}, "a check registers nothing"


def test_a_secret_a_server_needs_is_named_with_what_brings_it_and_nothing_is_started(two):
    here, there, project = two
    path = project / ".sandbox-ai.json"
    document = json.loads(path.read_text())
    document["mcp_servers"]["search"]["options"] += ["--secret-env", "SEARCH_KEY=search_key"]
    path.write_text(json.dumps(document))
    assert here.run("wizard", "trust", "--yes", str(path)).returncode == 0
    moved = here.run("session", "move", "s1", "ct1", "--config-only", "--map",
                     f"{project}={there.home / 'src' / 'proj'}", timeout=600)
    said = moved.stdout + moved.stderr
    assert moved.returncode == 1, said
    assert "keeps no secret search_key (MCP server search)" in said, said
    assert "secrets set search_key" in said and "nothing was started on ct1" in said, said
    assert "search" not in mcp_json(there) and "s1" not in listed(there)


def test_an_archive_that_carries_servers_is_refused_by_an_import_that_would_leave_them_out(st_module):
    """An archive whose start plan carries servers or the project's ruleset is version 4: a sandbox-ai that does not
    know "along" refuses it as one of a newer sandbox-ai (its update is offered by a copy), never leaves them out."""
    tm = st_module.module("transfer_mcp")
    assert tm.ARCHIVE_VERSION == 4
    assert tm.too_old("its manifest: made by a newer sandbox-ai (0.2.90, archive version 4): update this one")
    assert not tm.too_old("made by a newer sandbox-ai (0.2.90, archive version 3)")


def test_options_name_a_server_there_by_its_name_there(st_module):
    tm = st_module.module("transfer_mcp")
    options = ["--mcp", "fetch", "--mcp=search", "--mcp-env", "fetch:A=1", "--mcp-mount=*:/work=workspace",
               "--allow-host", "fetch"]
    assert tm.renamed(options, {"fetch": "fetch-proj"}) == [
        "--mcp", "fetch-proj", "--mcp", "search", "--mcp-env", "fetch-proj:A=1", "--mcp-mount", "*:/work=workspace",
        "--allow-host", "fetch"]
    assert tm.renamed(options, {}, ["fetch"]) == ["--mcp", "search", "--mcp-mount", "*:/work=workspace",
                                                  "--allow-host", "fetch"]
    names = list(tm.candidates("a-very-long-server-name-of-ours", "my-project"))
    assert names[0] == "a-very-long-server-name-of-ours" and all(len(n) <= 32 for n in names)
    assert len(set(names)) == len(names)


@pytest.fixture
def st_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandbox_ai_session_state_pm_test", ROOT / "sandbox/session_state.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def test_a_relay_from_a_host_whose_sandbox_ai_does_not_carry_them_updates_it_first(monkeypatch):
    """A source host of 0.2.89 or older names the project's servers as problems in its plan and its export leaves
    them out: its update is offered right there (asked; --fix), then the relay goes on - never only the words."""
    from test_session_state import m as sm  # (the sessions module the copies use)
    tm = sm.session_state().module("transfer_mcp")
    old = {"agent": "claude", "options": [], "problems": [
        "the project defines its own MCP servers (fetch, search) in its .sandbox-ai.json: trust that file ..."]}
    new = {"agent": "claude", "options": [], "problems": [], "mcp": {}, "project": "proj"}
    answers, updated, said = [old, new], [], []

    def run(host, args, timeout=120, input=None):
        assert args[:2] == ["session", "plan"]
        return 0, json.dumps(answers.pop(0)), ""
    monkeypatch.setattr(sm.session_state().module("transfer_parts"), "update_there",
                        lambda s, host, message, command, fix=False, hooks=None: updated.append((host, message)) or True)
    assert tm.relay_ready(sm, "far", "near", "s1", run, said.append, "move") is True
    assert updated and updated[0][0] == "far" and "does not take the project's MCP servers" in updated[0][1]

    def refused(s, host, message, command, fix=False, hooks=None):
        raise ValueError(message + "\n  sandbox-ai hosts update far")
    answers[:] = [old]
    monkeypatch.setattr(sm.session_state().module("transfer_parts"), "update_there", refused)
    assert tm.relay_ready(sm, "far", "near", "s1", run, said.append, "move") is False
    assert any("hosts update far" in line for line in said), said


def test_a_rules_file_of_the_machine_it_came_from_goes_along_in_the_archive(two, tmp_path):
    """Found in the search of the transfer code (2026-12-28): a Board start's --rules FILE (the app's copy of the
    project's ruleset, a file of this machine) went into an archive - session export, a relayed copy - as its path,
    which no other machine has: its import there was asked about it and its start refused. The archive carries it
    now and the import keeps it (received-rules), given as --rules there."""
    here, there, project = two
    rules = here.home / ".config/sandbox-ai/app/rules/ab12.json"
    rules.parent.mkdir(parents=True)
    rules.write_text(json.dumps(RULESET))
    started = here.run("claude", "--name", "s2", "--workspace", str(project), "--rules", str(rules), "--no-config",
                       env={"FAKE_PODMAN_RUN": "0:0"})
    assert started.returncode == 0, started.stderr[-2000:]
    archive = tmp_path / "s2.tar.gz"
    exported = here.run("session", "export", "s2", str(archive))
    assert exported.returncode == 0 and "cannot go along" not in exported.stdout + exported.stderr, exported.stderr
    imported = there.run("session", "import", str(archive), "--map", f"{project}={there.workspace}")
    said = imported.stdout + imported.stderr
    assert imported.returncode == 0 and str(rules) not in said, said
    [kept] = option_values(session_json(there, "s2")["options"], "--rules")
    assert Path(kept).parent == there.home / ".config/sandbox-ai/received-rules" and \
        json.loads(Path(kept).read_text()) == RULESET


REF = "ghcr.io/example/notes-mcp@sha256:" + "a" * 64


def test_an_image_server_the_host_cannot_pull_gets_its_image_sent_from_here(two):
    """The project's image server: the host pulls its image by its digest; one that cannot be pulled there (no
    registry it reaches) is sent from this machine (podman save here, `mcp image-load` there) and the server is
    registered then."""
    here, there, project = two
    path = project / ".sandbox-ai.json"
    document = json.loads(path.read_text())
    document["mcp_servers"]["notes"] = {"image": REF, "network": "none"}
    document["options"] += ["--mcp", "notes"]
    path.write_text(json.dumps(document))
    assert here.run("wizard", "trust", "--yes", str(path)).returncode == 0
    here.add_image(REF)
    copied = here.run("session", "copy", "s1", "ct1", "--config-only", "--map",
                      f"{project}={there.home / 'src' / 'proj'}", env={"FAKE_PODMAN_REGISTRY": "[]"}, timeout=600)
    said = copied.stdout + copied.stderr
    assert "sending the image" in said and "registered on ct1: fetch, search, notes" in said, said
    assert mcp_json(there)["notes"]["image"] == REF and REF in there.images(), said


def test_a_duplicate_of_such_a_session_starts_with_the_servers_too(two, tmp_path):
    """Found in the search (2026-12-28): a duplicate starts with --no-config too - its check refused "Unknown MCP
    server: fetch, search". The duplicate's archive carries them, and they are registered here."""
    here, _there, project = two
    made = here.run("session", "duplicate", "s1", "s1b", "--map", f"{project}={tmp_path / 'other'}")
    said = made.stdout + made.stderr
    assert made.returncode == 0 and "Unknown MCP server" not in said, said
    assert option_values(session_json(here, "s1b")["options"], "--mcp") == ["fetch", "search"]
    assert sorted(mcp_json(here)) == ["fetch", "search"], said
