"""The audit of 2026-12-14 of duplicating, copying and moving a session: every path through its entry point, with the
fakes (a second user on the same machine as the other host: live_fakes.Host.route_ssh). What each one does when it
fails halfway: nothing half-made left behind, the source thawed, a move keeping the source until the target runs."""
import io
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import threading

import pytest

from live_fakes import Host as LiveHost
from test_session_state import Host, isolated, m, make_session, members, put, st  # noqa: F401

CONVERSATION = {".claude/projects/-work/abc.jsonl": '{"type": "user", "message": "hello"}\n'}


@pytest.fixture
def two(tmp_path):
    here, there = LiveHost(tmp_path / "here"), LiveHost(tmp_path / "there")
    started = here.run("claude", "--name", "s1", env={"FAKE_PODMAN_RUN": "0:0",
                                                      "FAKE_PODMAN_WRITE_HOME": json.dumps(CONVERSATION)})
    assert started.returncode == 0, started.stderr
    here.route_ssh("user@192.0.2.9", there)
    assert here.run("hosts", "add", "ct1", "user@192.0.2.9").returncode == 0
    return here, there


def listed(host):
    done = host.run("list", "--all", "--json")
    assert done.returncode == 0, done.stderr
    return {entry["name"]: entry for entry in json.loads(done.stdout)}


def session_dirs(host):
    root = host.home / ".local/state/sandbox-ai/sessions"
    return sorted(p.name for p in root.iterdir()) if root.is_dir() else []


def leftovers(host):
    root = host.home / ".local/state/sandbox-ai/sessions"
    return [p.name for p in root.iterdir() if p.name.startswith(".") and p.name != ".names.lock"] if root.is_dir() else []


# --- duplicate here -----------------------------------------------------------------------------------------------

def test_a_duplicate_keeps_modes_and_unicode_names_and_leaves_no_staging(two):
    here, _ = two
    home = here.home / ".local/state/sandbox-ai/sessions/s1/home"
    (home / "dir with space").mkdir()
    script = home / "dir with space" / "tool äö.sh"
    script.write_text("#!/bin/sh\n")
    script.chmod(0o755)
    private = home / "notes.txt"
    private.write_text("x")
    private.chmod(0o640)
    made = here.run("session", "duplicate", "s1", "s1-b")
    assert made.returncode == 0, made.stderr
    copy = here.home / ".local/state/sandbox-ai/sessions/s1-b/home"
    assert stat.S_IMODE((copy / "dir with space" / "tool äö.sh").stat().st_mode) == 0o700
    assert stat.S_IMODE((copy / "notes.txt").stat().st_mode) == 0o600
    assert (copy / ".claude/projects/-work/abc.jsonl").read_text() == CONVERSATION[".claude/projects/-work/abc.jsonl"]
    assert stat.S_IMODE((copy).stat().st_mode) == 0o700 and leftovers(here) == []
    assert (copy.stat().st_uid, copy.stat().st_gid) == (os.getuid(), os.getgid())


def test_a_duplicate_name_that_is_taken_is_refused_before_the_state_is_read_and_nothing_is_left(two):
    here, _ = two
    assert here.run("session", "duplicate", "s1", "s1-b").returncode == 0
    again = here.run("session", "duplicate", "s1", "s1-b")
    assert again.returncode != 0 and "s1-b" in again.stderr + again.stdout
    assert "already" in again.stderr + again.stdout
    assert leftovers(here) == [] and session_dirs(here).count("s1-b") == 1
    assert listed(here)["s1"]["state"] in ("stopped", "running", "paused")


def test_a_duplicate_taken_name_is_found_before_the_source_is_paused(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    make_session(tmp_path, name="work-2", workspace=tmp_path / "other")
    calls = []
    monkeypatch.setattr(m, "status", lambda key, data: "running")
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause"))
    monkeypatch.setattr(m, "resume", lambda key: calls.append("thaw"))
    with pytest.raises(ValueError, match="work-2"):
        st.duplicate(m, "work", "work-2")
    assert calls == [], "a name that is taken is found before the session is frozen"


def test_a_duplicate_into_a_folder_that_has_files_is_refused_before_the_state_is_read_and_the_files_stay(
        tmp_path, st, monkeypatch):
    _, workspace = make_session(tmp_path)
    put(workspace, "a.txt", "mine")
    target = Path(f"{workspace}-work-2")
    put(target, "keep.txt", "the files of somebody")
    calls = []
    monkeypatch.setattr(m, "status", lambda key, data: "running")
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause"))
    monkeypatch.setattr(m, "resume", lambda key: calls.append("thaw"))
    with pytest.raises(ValueError, match="has files already"):
        st.duplicate(m, "work", "work-2", with_workspace=True)
    assert (target / "keep.txt").read_text() == "the files of somebody" and calls == []
    assert [p.name for p in m.root().iterdir() if p.name.startswith(".") and p.name != ".names.lock"] == []


def test_the_files_of_a_folder_that_filled_up_meanwhile_are_never_removed_by_the_clean_up(tmp_path, st, monkeypatch):
    _, workspace = make_session(tmp_path)
    put(workspace, "a.txt", "mine")
    target = Path(f"{workspace}-work-2")
    target.mkdir()
    real = st.place_tree

    def late(source, where):
        put(where, "arrived.txt", "after the check")  # (somebody put a file there between the check and the move)
        return real(source, where)
    monkeypatch.setattr(st, "place_tree", late)
    with pytest.raises(Exception):
        st.duplicate(m, "work", "work-2", with_workspace=True)
    assert (target / "arrived.txt").read_text() == "after the check", "what was not made by this import stays"


def test_a_duplicate_with_a_map_to_an_other_folder_shares_nothing_and_copies_no_files(tmp_path, st):
    _, workspace = make_session(tmp_path)
    put(workspace, "a.txt", "mine")
    other = tmp_path / "other"
    put(other, "b.txt", "theirs")
    made = st.duplicate(m, "work", "work-2", [f"{workspace}={other}"])
    assert made["workspace"] == str(other) and not made["workspace_files"]
    assert sorted(p.name for p in other.iterdir()) == ["b.txt"], "no file of the source's workspace is copied"
    assert str(workspace) not in json.dumps(m.load("work-2")["options"])


def with_mcp_mounts(workspace):
    """The saved options of the session NAMED work: a server's /work on the workspace, a mount below it, a preset's
    folder and a second -w - everything that names the old workspace."""
    data = m.load("work")
    data["options"] = ["--workspace", str(workspace), "--mcp", "ffuf", "--mcp-mount", f"ffuf:/work={workspace}:ro",
                       "--mount", f"{workspace}/data:/data:ro", "--preset-value", f"dir={workspace}/out"]
    m.save("work", data)


def test_a_folder_that_is_not_there_is_made_before_anything_is_paused_and_everything_follows_to_it(
        tmp_path, st, monkeypatch):
    _, workspace = make_session(tmp_path)
    with_mcp_mounts(workspace)
    new = tmp_path / "new place" / "Übung ä"  # (spaces, umlauts, parents that are not there either)
    calls = []
    monkeypatch.setattr(m, "status", lambda key, data: "running" if key == "work" else "stopped")
    monkeypatch.setattr(m, "pause", lambda key: calls.append(("pause", new.is_dir())))
    monkeypatch.setattr(m, "resume", lambda key: calls.append("thaw"))
    made = st.duplicate(m, "work", "work-2", [f"{workspace}={new}"])
    assert made["workspace_choice"] == "other" and made["created_folder"] == str(new)
    assert new.is_dir() and list(new.iterdir()) == [], "made, empty: nothing of the old folder is copied"
    assert calls[0] == ("pause", True), "the folder was made before the session was paused"
    saved = m.load("work-2")
    assert saved["workspace"] == str(new) and str(workspace) not in " ".join(saved["options"])
    options = saved["options"]
    assert f"ffuf:/work={new}:ro" in options and f"{new}/data:/data:ro" in options and f"dir={new}/out" in options
    mount = [o for o in options if o.startswith("ffuf:/work=")][0]
    assert Path(mount.split("=", 1)[1][:-3]).is_dir(), "a server's /work never points at a folder that is not there"


def test_a_folder_that_was_made_is_removed_again_when_the_duplicate_fails(tmp_path, st, monkeypatch):
    _, workspace = make_session(tmp_path)
    new = tmp_path / "fresh" / "folder"
    monkeypatch.setattr(m, "check_start", lambda key, data: (_ for _ in ()).throw(ValueError("the dry run says no")))
    with pytest.raises(ValueError, match="dry run says no"):
        st.duplicate(m, "work", "work-2", [f"{workspace}={new}"])
    assert not (tmp_path / "fresh").exists()


def test_a_copy_into_a_folder_that_is_not_there_makes_it_and_the_mounts_follow(tmp_path, st):
    _, workspace = make_session(tmp_path)
    put(workspace, "a ö.txt", "mine")
    with_mcp_mounts(workspace)
    new = tmp_path / "Kopie von mir" / "ü"
    made = st.duplicate(m, "work", "work-2", [f"{workspace}={new}"], with_workspace=True)
    assert made["workspace_choice"] == "copy" and (new / "a ö.txt").read_text() == "mine"
    assert f"ffuf:/work={new}:ro" in m.load("work-2")["options"]
    assert (workspace / "a ö.txt").exists()


def test_a_copy_into_a_place_that_cannot_be_used_is_refused_before_the_session_is_paused(tmp_path, st, monkeypatch):
    _, workspace = make_session(tmp_path)
    (tmp_path / "afile").write_text("x")
    calls = []
    monkeypatch.setattr(m, "status", lambda key, data: "running")
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause"))
    with pytest.raises(ValueError, match="is a file, not a folder"):
        st.duplicate(m, "work", "work-2", [f"{workspace}={tmp_path / 'afile' / 'x'}"], with_workspace=True)
    with pytest.raises(ValueError, match="is a file, not a folder"):
        st.duplicate(m, "work", "work-3", [f"{workspace}={tmp_path / 'afile'}"])
    assert calls == []


def test_the_shared_default_changes_nothing_and_says_so_on_standard_error_only(two):
    here, _ = two
    made = here.run("session", "duplicate", "s1", "s1-b")
    assert made.returncode == 0, made.stderr
    assert f"works in the same folder {here.workspace} as the new session" in made.stderr
    assert "--with-workspace" in made.stderr and "--map" in made.stderr
    assert "same folder" not in made.stdout and "as the archive names it" not in made.stdout + made.stderr
    assert listed(here)["s1-b"]["workspace"] == str(here.workspace)


def test_the_cli_makes_the_folder_it_is_told_to_work_in_with_spaces_and_umlauts(two, tmp_path):
    here, _ = two
    new = tmp_path / "Neuer Ordner ü" / "zwei"
    made = here.run("session", "duplicate", "s1", "s1-b", f"--map={here.workspace}={new}", "--json")
    assert made.returncode == 0, made.stderr
    assert "same folder" not in made.stderr and json.loads(made.stdout)["workspace_choice"] == "other"
    assert new.is_dir() and listed(here)["s1-b"]["workspace"] == str(new)
    (here.workspace / "f.txt").write_text("1")
    copy = tmp_path / "Kopie ä"
    made = here.run("session", "duplicate", "s1", "s1-c", "--with-workspace", f"--map={here.workspace}={copy}")
    assert made.returncode == 0, made.stderr
    assert (copy / "f.txt").read_text() == "1" and "same folder" not in made.stderr
    default = here.run("session", "duplicate", "s1", "s1-d", "--with-workspace")
    assert default.returncode == 0 and (Path(f"{here.workspace}-s1-d") / "f.txt").exists()
    bad = here.run("session", "duplicate", "s1", "s1-e", f"--map={here.workspace}=relative/path")
    assert bad.returncode != 0 and "s1-e" not in listed(here)


def test_a_duplicate_that_fails_after_its_files_are_placed_removes_them(tmp_path, st, monkeypatch):
    _, workspace = make_session(tmp_path)
    put(workspace, "a.txt", "mine")
    monkeypatch.setattr(m, "check_start", lambda key, data: (_ for _ in ()).throw(ValueError("the dry run says no")))
    with pytest.raises(ValueError, match="the dry run says no"):
        st.duplicate(m, "work", "work-2", with_workspace=True)
    assert not Path(f"{workspace}-work-2").exists() and (workspace / "a.txt").exists()
    assert not (m.root() / "work-2").exists()


def test_a_duplicate_of_a_running_session_thaws_it_when_the_import_refuses(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/c.jsonl", "x")
    states, calls = ["running"], []
    monkeypatch.setattr(m, "status", lambda key, data: states[-1] if key == "work" else "stopped")
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause") or states.append("paused"))
    monkeypatch.setattr(m, "resume", lambda key: calls.append("thaw") or states.append("running"))
    monkeypatch.setattr(m, "check_start", lambda key, data: (_ for _ in ()).throw(ValueError("no")))
    with pytest.raises(ValueError, match="no"):
        st.duplicate(m, "work", "work-2")
    assert calls == ["pause", "thaw"]


# --- copy and move over SSH ---------------------------------------------------------------------------------------

def test_a_copy_to_a_folder_with_a_space_and_non_ascii_letters_arrives_as_it_was_named(two):
    here, there = two
    place = there.workspace / "my project ü"
    place.mkdir()
    done = here.run("session", "copy", "s1", "ct1", f"--map={here.workspace}={place}", timeout=600)
    text = done.stdout + done.stderr
    assert "was imported on ct1 as s1" in text or "runs on ct1" in text, text
    assert listed(there)["s1"]["workspace"] == str(place)
    assert leftovers(there) == [] and leftovers(here) == []


def test_a_copy_with_the_workspace_files_into_a_new_folder_there(two):
    here, there = two
    (here.workspace / "src dir").mkdir()
    (here.workspace / "src dir" / "ä.txt").write_text("hello")
    target = there.workspace / "copy of it"
    done = here.run("session", "copy", "s1", "ct1", "--with-workspace", f"--map={here.workspace}={target}",
                    timeout=600)
    assert "was imported on ct1 as s1" in done.stdout + done.stderr, done.stdout + done.stderr
    assert (target / "src dir" / "ä.txt").read_text() == "hello"
    assert (here.workspace / "src dir" / "ä.txt").read_text() == "hello", "the source's files are untouched"


def test_a_copy_into_a_folder_there_that_has_files_is_refused_by_the_check_and_nothing_is_sent_or_made(two):
    here, there = two
    (here.workspace / "a.txt").write_text("x")
    target = there.workspace / "busy"
    target.mkdir()
    (target / "theirs.txt").write_text("keep")
    done = here.run("session", "copy", "s1", "ct1", "--with-workspace", f"--map={here.workspace}={target}",
                    timeout=600)
    assert done.returncode == 1 and "has files already" in done.stdout + done.stderr
    assert (target / "theirs.txt").read_text() == "keep" and "s1" not in listed(there)
    assert leftovers(there) == []


def test_a_transfer_whose_connection_drops_midway_thaws_the_source_and_says_it_may_have_arrived(tmp_path, st,
                                                                                                monkeypatch):
    make_session(tmp_path)
    states, calls = ["running"], []
    monkeypatch.setattr(m, "status", lambda key, data: states[-1])
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause") or states.append("paused"))
    monkeypatch.setattr(m, "resume", lambda key: calls.append("thaw") or states.append("running"))
    monkeypatch.setattr(m, "stop", lambda key: calls.append("stop"))

    class Dropping(Host):
        def run_stream(self, host, args, writer, timeout=7200, idle=600, on_event=None):
            self.calls.append(list(args))
            if "--check" in args:
                buffer = io.BytesIO()
                writer(buffer)
                return self.imported
            buffer = io.BytesIO()
            writer(buffer)
            return 255, "", "client_loop: send disconnect: Broken pipe\n"
    for move in (False, True):
        calls.clear()
        states[:] = ["running"]
        lines = []
        host = Dropping()
        assert st.transfer(m, "work", "ct1", move=move, run=host.run, run_stream=host.run_stream,
                           out=lines.append) == 1
        assert calls == ["pause", "thaw"], (move, calls)
        # (the host asked whether it kept it: here it does not say - R2 C7)
        assert "whether it kept work cannot be told yet" in " ".join(lines) and "stop" not in calls
        assert [p.name for p in m.root().iterdir() if p.name.startswith(".transfer-")] == []


def test_ctrl_c_during_the_transfer_thaws_the_source_and_removes_what_was_made(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    states, calls = ["running"], []
    monkeypatch.setattr(m, "status", lambda key, data: states[-1])
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause") or states.append("paused"))
    monkeypatch.setattr(m, "resume", lambda key: calls.append("thaw") or states.append("running"))

    class Interrupted(Host):
        def run_stream(self, host, args, writer, timeout=7200, idle=600, on_event=None):
            self.calls.append(list(args))
            buffer = io.BytesIO()
            writer(buffer)
            if "--check" not in args:
                raise KeyboardInterrupt
            return self.imported
    for move in (False, True):
        calls.clear()
        states[:] = ["running"]
        host = Interrupted()
        with pytest.raises(KeyboardInterrupt):
            st.transfer(m, "work", "ct1", move=move, run=host.run, run_stream=host.run_stream, out=lambda t: None)
        assert calls == ["pause", "thaw"], (move, calls)
        assert [p.name for p in m.root().iterdir() if p.name.startswith(".transfer-")] == []
        # (the transfer's lock is let go: the next one is not refused)
        assert st.transfer(m, "work", "ct1", check=True, run=Host().run, run_stream=Host().run_stream,
                           out=lambda t: None) == 0


def test_a_target_that_refuses_the_state_leaves_a_move_running_here(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    states, calls = ["running"], []
    monkeypatch.setattr(m, "status", lambda key, data: states[-1])
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause") or states.append("paused"))
    monkeypatch.setattr(m, "resume", lambda key: calls.append("thaw") or states.append("running"))
    monkeypatch.setattr(m, "stop", lambda key: calls.append("stop"))

    class Full(Host):
        def run_stream(self, host, args, writer, timeout=7200, idle=600, on_event=None):
            self.calls.append(list(args))
            writer(io.BytesIO())
            if "--check" in args:
                return self.imported
            return 1, "", "sandbox-ai session: no space left on the disk of /home/u/.local/state: it cannot hold it\n"
    lines = []
    assert st.transfer(m, "work", "ct1", move=True, run=Full().run, run_stream=Full().run_stream,
                       out=lines.append) == 1
    assert calls == ["pause", "thaw"] and "no space left" in " ".join(lines)


def test_a_paused_source_stays_paused_for_a_copy_and_is_stopped_by_a_move(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    calls = []
    monkeypatch.setattr(m, "status", lambda key, data: "paused")
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause"))
    monkeypatch.setattr(m, "resume", lambda key: calls.append("thaw"))
    monkeypatch.setattr(m, "stop", lambda key: calls.append("stop"))
    host = Host()
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lambda t: None) == 0
    assert calls == [], "a session the human paused is not thawed by a copy"
    assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream,
                       out=lambda t: None) == 0
    assert calls == ["stop"]


# --- user report 2026-12-14: a copy to another host that the host's MCP server definition stopped ----------------

FFUF = ("sandbox-ai session import: cannot be imported here: MCP server ffuf: --mount /work=/srv/projects/proj:ro: the "
        "folder /srv/projects/proj is not there on this machine (dev); a read-only folder must be there (a writable one, "
        ":rw, is created). --mount TARGET=HOST[:ro|rw] (sandbox-ai mcp set ffuf --mount ...)\n")


def test_a_hosts_own_mcp_server_definition_that_stops_the_copy_is_named_and_not_blamed_on_the_maps(tmp_path, st):
    make_session(tmp_path)
    for imported in ((1, "", FFUF),):
        host, lines = Host(imported=imported), []
        assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 1
        text = "\n".join(lines)
        assert "MCP server ffuf" in text and "its own definition on ct1" in text, text
        assert "sandbox-ai hosts run ct1 -- mcp set ffuf --mount /work=workspace" in text, text
        assert "--map LOCAL=REMOTE" not in text, "the folder is not the session's: a --map changes nothing"


# --- new-from: a folder that is not there is made at the start, not refused -------------------------------------

def test_new_from_offers_a_folder_that_is_not_there_in_its_plan_and_makes_it_only_at_the_start(two, tmp_path):
    here, _ = two
    new = tmp_path / "Neue Arbeit ö" / "projekt"
    plan = here.run("session", "new-from", "s1", "--workspace", str(new), "--json")
    assert plan.returncode == 0, plan.stderr
    assert json.loads(plan.stdout)["workspaces"] == [str(new)] and not new.exists(), "a plan makes nothing"
    (tmp_path / "afile").write_text("x")
    bad = here.run("session", "new-from", "s1", "--workspace", str(tmp_path / "afile" / "x"), "--json")
    assert bad.returncode != 0 and "is a file, not a folder" in bad.stderr


def test_the_folders_of_a_new_sandbox_are_made_for_its_start(tmp_path):
    sn = __import__("importlib").util.spec_from_file_location(
        "session_new_for_test", Path(__file__).resolve().parents[1] / "sandbox/session_new.py")
    module = __import__("importlib").util.module_from_spec(sn)
    sn.loader.exec_module(module)
    new = tmp_path / "a b" / "ü"
    module.make_folders([str(new), "remote:/x"])
    assert new.is_dir()
