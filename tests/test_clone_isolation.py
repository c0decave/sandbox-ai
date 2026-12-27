"""A clone is independent (user report 2026-12-14: "after cloning a session, changes to the new one are changes to the
old one"): everything the human or the agent changes on the duplicate of a session is read back unchanged on the
original, and the other way round. What is shared on purpose: the working folder's files (the human's choice "same
folder") and what a folder's own settings are - the project file, the project's "always" approvals and allow-lists.

Every test changes something on the one and reads it on the other."""
import hashlib
import json
import os
from pathlib import Path
import stat

import pytest

from test_session_state import isolated, m, make_session, put, st  # noqa: F401


def tree(root):
    """{relative path: (digest, inode, link count)} of every file below ROOT."""
    found = {}
    for path in sorted(Path(root).rglob("*")):
        if path.is_file() and not path.is_symlink():
            info = path.stat()
            found[str(path.relative_to(root))] = (hashlib.sha256(path.read_bytes()).hexdigest(), info.st_ino,
                                                  info.st_nlink)
    return found


def digests(root):
    return {name: value[0] for name, value in tree(root).items()}


# --- the record: options, name, key ------------------------------------------------------------------------------------

def test_the_options_of_the_clone_are_its_own_in_both_directions(tmp_path, st):
    make_session(tmp_path, options=("--allow-host", "example.org"))
    clone = st.duplicate(m, "work", "work-2")["id"]
    before_original, before_clone = (m.session_dir("work") / "session.json").read_bytes(), \
        (m.session_dir(clone) / "session.json").read_bytes()
    # a change of the clone: an option added at a resume, one taken out
    data = m.load(clone)
    data["options"], _ = m.changed_options({**data, "name": "work-2"}, ["--allow-host=added.example"],
                                           ["--allow-host=example.org"])
    m.save(clone, data)
    assert (m.session_dir("work") / "session.json").read_bytes() == before_original
    assert "--allow-host" in m.load("work")["options"] and "example.org" in m.load("work")["options"]
    assert "added.example" in " ".join(m.load(clone)["options"]) and "example.org" not in m.load(clone)["options"]
    # and the original's change is not the clone's
    kept = (m.session_dir(clone) / "session.json").read_bytes()
    original = m.load("work")
    original["options"], _ = m.changed_options({**original, "name": "work"}, ["--allow-host=only-original.example"], [])
    m.save("work", original)
    assert (m.session_dir(clone) / "session.json").read_bytes() == kept != before_clone
    assert "only-original.example" not in " ".join(m.load(clone)["options"])


def test_the_clone_has_a_key_of_its_own_whatever_the_original_was_renamed_to(tmp_path, st):
    make_session(tmp_path)
    m.rename("work", "alpha")  # (its key stays: work)
    clone = st.duplicate(m, "alpha", "beta")["id"]
    assert clone == "beta" and m.resolve("alpha") == "work" and m.resolve("beta") == "beta"
    with pytest.raises(ValueError, match="here already"):
        st.duplicate(m, "alpha", "work")  # (a name that is the original's key is taken: never two sessions on one name)
    m.rename(clone, "gamma")
    assert m.load("work")["name"] == "alpha" and m.load(clone)["name"] == "gamma"
    m.rename("work", "beta")  # (the clone's old key as a name: still two records)
    assert m.resolve("beta") == "work" and m.resolve("gamma") == clone  # (by name first: the clone's key is not "beta")
    m.delete(clone, yes=True)
    assert m.session_dir("work").is_dir() and m.load("work")["name"] == "beta"


def test_the_record_of_the_clone_names_nothing_of_the_original(tmp_path, st):
    home, workspace = make_session(tmp_path)
    data = m.load("work")
    data.update(pod="agent-claude-0badc0de", own_home=None, started="2026-11-20T00:00:00Z")
    m.save("work", data)
    clone = m.load(st.duplicate(m, "work", "work-2")["id"])
    for field in ("run", "pod", "pid", "pid_start", "pid_ns", "started", "own_home", "state_dir"):
        assert not clone.get(field), field
    assert clone["memory_scope"] == "work-2", "its agent memory is its own, named by its own key"
    original_dir = str(m.session_dir("work"))
    assert original_dir not in json.dumps(clone)


def test_a_state_dir_folder_of_the_original_is_never_the_clones_home(tmp_path, st):
    home, workspace = make_session(tmp_path, options=("--state-dir", str(tmp_path / "yours")))
    clone = st.duplicate(m, "work", "work-2")["id"]
    assert "--state-dir" not in " ".join(m.load(clone)["options"])
    assert m.home_dir(clone, m.load(clone)) == m.session_dir(clone) / "home"
    assert m.home_dir(clone, m.load(clone)) != home


# --- HOME and the conversation -----------------------------------------------------------------------------------------

def test_the_home_of_the_clone_shares_no_file_with_the_original_not_even_a_hard_link(tmp_path, st):
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/conv.jsonl", '{"type": "user"}\n')
    os.link(home / ".claude/projects/-work/conv.jsonl", home / ".claude/linked.jsonl")  # (two names of one file)
    os.symlink(home / ".claude/projects", home / ".claude/to-projects")  # (a link that names the original's HOME)
    clone = st.duplicate(m, "work", "work-2")["id"]
    copy = m.session_dir(clone) / "home"
    mine, theirs = tree(home), tree(copy)
    assert {ino for _, ino, _ in theirs.values()}.isdisjoint({ino for _, ino, _ in mine.values()})
    assert all(links == 1 for _, _, links in theirs.values()), "no file of the copy is a link of another"
    # (a link that stays inside the HOME goes along since 78f909d95 - as a relative one, which names the clone's
    # own folder; before, no link was taken along at all. Never one that names the original's HOME.)
    links = {str(p.relative_to(copy)): os.readlink(p) for p in copy.rglob("*") if p.is_symlink()}
    assert links == {".claude/to-projects": "projects"}, "a link names the clone's own HOME, never the original's"
    assert (copy / ".claude/to-projects").resolve() == (copy / ".claude/projects").resolve()
    assert not (copy / ".claude/to-projects" / "-work/conv.jsonl").samefile(home / ".claude/projects/-work/conv.jsonl")
    # the conversation: written on the clone, not on the original - and the other way round
    before = digests(home)
    put(copy, ".claude/projects/-work/conv.jsonl", '{"type": "user"}\n{"type": "assistant", "on": "clone"}\n')
    put(copy, ".claude/new.txt", "only the clone")
    assert digests(home) == before and not (home / ".claude/new.txt").exists()
    before_copy = digests(copy)
    put(home, ".claude/projects/-work/conv.jsonl", '{"type": "user"}\n{"on": "original"}\n')
    put(home, ".claude/original-only.txt", "only the original")
    assert digests(copy) == before_copy and not (copy / ".claude/original-only.txt").exists()
    assert (home / ".claude/linked.jsonl").read_text() == (home / ".claude/projects/-work/conv.jsonl").read_text()


def test_the_homes_modes_are_private_and_the_original_is_not_changed_by_the_duplicate(tmp_path, st):
    home, _ = make_session(tmp_path)
    put(home, ".claude/a.txt", "a")
    before = tree(home)
    clone = st.duplicate(m, "work", "work-2")["id"]
    assert tree(home) == before, "making the duplicate changes nothing of the original's HOME (not even a link count)"
    assert stat.S_IMODE((m.session_dir(clone) / "home").stat().st_mode) == 0o700


# --- the agent's memory ------------------------------------------------------------------------------------------------

def memory_files(store):
    return {name: data for name, data in sorted(((str(p.relative_to(store)), p.read_text()) for p in Path(store).rglob("*")
                                                 if p.is_file()))}


def test_the_memory_of_the_clone_is_its_own_the_projects_stays_and_each_way_is_not_seen_by_the_other(tmp_path, st):
    home, workspace = make_session(tmp_path)
    kits = st.module("kits")
    project_store = kits.memory_store(str(workspace), "claude")
    put(project_store, ".claude/CLAUDE.md", "# the project\n")
    put(project_store, ".claude/projects/-work/memory/MEMORY.md", "- [a](a.md)\n")
    before = memory_files(project_store)
    result = st.duplicate(m, "work", "work-2")
    clone = result["id"]
    own = kits.memory_store(str(workspace), "claude", "work-2")
    assert own != project_store and result["memory"]["own"] is True and result["memory"]["added"] == 2
    assert memory_files(own) == before, "it starts with the memory of the original"
    assert memory_files(project_store) == before, "making it changed nothing of the project's memory"
    assert m.load(clone)["memory_scope"] == "work-2" and "memory_scope" not in m.load("work")
    # the clone's agent remembers something: its HOME's memory goes back into ITS store - not into the project's
    chome = m.session_dir(clone) / "home"
    manifest, _, store, _ = kits.memory_prepare("claude", str(workspace), chome, None, None, scope="work-2")
    assert store == own
    put(chome, ".claude/CLAUDE.md", "# the project\nremembered by the clone\n")
    put(chome, ".claude/projects/-work/memory/clone.md", "clone only\n")
    changed, _ = kits.memory_save("claude", str(workspace), chome, manifest, "work-2")
    assert changed == 2
    assert memory_files(project_store) == before, "the original's (the project's) memory does not hold what the clone remembered"
    assert "remembered by the clone" in memory_files(own)[".claude/CLAUDE.md"]
    # and what the original's agent remembers does not reach the clone
    manifest, _, _, _ = kits.memory_prepare("claude", str(workspace), home, None, None)
    assert not (home / ".claude/projects/-work/memory/clone.md").exists()
    put(home, ".claude/CLAUDE.md", "# the project\nremembered by the original\n")
    kits.memory_save("claude", str(workspace), home, manifest)
    assert "remembered by the original" not in memory_files(own)[".claude/CLAUDE.md"]
    assert "remembered by the clone" not in memory_files(project_store)[".claude/CLAUDE.md"]


def test_the_launcher_keeps_the_memory_of_a_start_in_the_store_its_record_names(tmp_path, st):
    from types import SimpleNamespace
    _, workspace = make_session(tmp_path)
    clone = st.duplicate(m, "work", "work-2")["id"]
    launcher = m.launcher()
    assert launcher.memory_scope(SimpleNamespace(start_id=clone)) == "work-2"
    assert launcher.memory_scope(SimpleNamespace(start_id="work")) is None
    assert launcher.memory_scope(SimpleNamespace(start_id=None)) is None
    assert launcher.memory_scope(SimpleNamespace(start_id="gone")) is None


def test_a_duplicate_with_its_own_folder_or_without_memory_has_no_scope(tmp_path, st):
    _, workspace = make_session(tmp_path)
    copied = st.duplicate(m, "work", "work-3", with_workspace=True)["id"]
    assert "memory_scope" not in m.load(copied), "another folder: its project's memory is its own already"
    make_session(tmp_path, name="quiet", options=("--no-memory",), workspace=tmp_path / "src" / "quiet")
    quiet = st.duplicate(m, "quiet", "quiet-2")["id"]
    assert "memory_scope" not in m.load(quiet)


def test_deleting_the_clone_removes_its_memory_only_and_a_failed_duplicate_leaves_none(tmp_path, st, monkeypatch):
    home, workspace = make_session(tmp_path)
    kits = st.module("kits")
    project_store = kits.memory_store(str(workspace), "claude")
    put(project_store, ".claude/CLAUDE.md", "# the project\n")
    clone = st.duplicate(m, "work", "work-2")["id"]
    own = kits.memory_store(str(workspace), "claude", "work-2")
    assert own.is_dir()
    m.delete(clone, yes=True)
    assert not own.parent.exists() and memory_files(project_store) == {".claude/CLAUDE.md": "# the project\n"}
    # a duplicate that fails after its memory was kept leaves no memory behind
    monkeypatch.setattr(m, "save", lambda *a, **k: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    with pytest.raises(Exception):
        st.duplicate(m, "work", "work-4")
    assert not kits.memory_store(str(workspace), "claude", "work-4").parent.exists()


# --- checkpoints -------------------------------------------------------------------------------------------------------

def test_the_checkpoints_of_the_clone_are_its_own_records_deleting_them_keeps_the_originals_and_their_content(
        tmp_path, st):
    home, workspace = make_session(tmp_path)
    put(workspace, "main.py", "print(1)\n")
    cp = st.module("checkpoints")
    taken = cp.take(str(workspace), [{"host": str(workspace), "sandbox": "/work"}], kind="start", start="work",
                    name="work", agent="claude")
    clone = st.duplicate(m, "work", "work-2")["id"]
    mine, theirs = cp.listing(run="work"), cp.listing(run=clone)
    assert [c["id"] for c in mine] == [taken["id"]] and len(theirs) == 1 and theirs[0]["id"] != taken["id"]
    assert theirs[0]["start"] == clone and theirs[0]["name"] == "work-2" and mine[0]["start"] == "work"
    # the clone's checkpoints deleted: the original's record and the content (the same file) stay
    cp.delete([c["id"] for c in theirs])
    assert [c["id"] for c in cp.listing(run="work")] == [taken["id"]] and cp.listing(run=clone) == []
    put(workspace, "main.py", "print(2)\n")
    cp.restore(taken["id"])
    assert (workspace / "main.py").read_text() == "print(1)\n", "the original's checkpoint still restores"
    # and the original's deleted: the clone's own stays whole
    clone_two = st.duplicate(m, "work", "work-3")["id"]
    cp.delete([taken["id"]])
    kept = cp.listing(run=clone_two)  # (the one taken, and the one of the restore before it)
    assert len(kept) == 2 and all(c["start"] == clone_two for c in kept)
    put(workspace, "main.py", "print(3)\n")
    cp.restore(kept[-1]["id"])
    assert (workspace / "main.py").read_text() == "print(1)\n", "the clone's own checkpoint still restores"


# --- what is granted, what a folder's file says ------------------------------------------------------------------------

def test_granting_approvals_to_the_clone_changes_its_options_only_never_the_projects_or_the_originals(tmp_path, st):
    home, workspace = make_session(tmp_path)
    approved = tmp_path / "config" / "sandbox-ai" / "approved.json"
    put(approved, "", json.dumps({str(workspace): {"hosts": ["pypi.org"], "tcp": ["192.0.2.7:5432"]}}))
    approved_before = approved.read_bytes()
    original = (m.session_dir("work") / "session.json").read_bytes()
    result = st.duplicate(m, "work", "work-2", grant=True, yes=True)
    clone = m.load(result["id"])
    assert "--allow-host" in clone["options"] and "pypi.org" in clone["options"], "granted: its own options"
    assert approved.read_bytes() == approved_before, "the project's list is as it was"
    assert (m.session_dir("work") / "session.json").read_bytes() == original
    assert "pypi.org" not in " ".join(m.load("work")["options"])
    # the clone's option taken out: neither the original's nor the project's list changes
    clone["options"], _ = m.changed_options({**clone, "name": "work-2"}, [], ["--allow-host=pypi.org"])
    m.save(result["id"], clone)
    assert approved.read_bytes() == approved_before
    assert (m.session_dir("work") / "session.json").read_bytes() == original


def test_a_duplicate_writes_nothing_of_the_folders_own_settings(tmp_path, st):
    home, workspace = make_session(tmp_path)
    put(workspace, ".sandbox-ai.json", json.dumps({"version": 1, "options": ["--allow-host", "from-the-file.example"]}))
    put(workspace, "main.py", "print(1)\n")
    trusted = tmp_path / "config" / "sandbox-ai" / "trusted.json"
    put(trusted, "", "{}")
    before = {p.name: p.read_bytes() for p in (workspace / ".sandbox-ai.json", trusted)}
    st.duplicate(m, "work", "work-2")
    assert {p.name: p.read_bytes() for p in (workspace / ".sandbox-ai.json", trusted)} == before
    assert sorted(p.name for p in workspace.iterdir()) == [".sandbox-ai.json", "main.py"], "the folder gets no file"


# --- MCP servers' folders ------------------------------------------------------------------------------------------------

def test_the_mcp_folders_of_a_session_are_named_by_its_own_key_and_the_clone_keeps_the_word_not_the_originals_path(
        tmp_path, st):
    from types import SimpleNamespace
    import importlib.util
    make_session(tmp_path, options=("--mcp", "srv", "--mcp-mount", "srv:/work=exchange"))
    clone = st.duplicate(m, "work", "work-2")["id"]
    options = m.load(clone)["options"]
    assert "srv:/work=exchange" in options, "the folder is the session's, named by a word: the clone gets its own"
    assert str(m.session_dir("work")) not in " ".join(options)
    spec = importlib.util.spec_from_file_location("sandbox_mcp_for_clone_test", Path(m.__file__).with_name("mcp.py"))
    mcp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mcp)
    mine = mcp.exchange_base(SimpleNamespace(start_id="work", start_key=None, started_for=None))
    theirs = mcp.exchange_base(SimpleNamespace(start_id=clone, start_key=None, started_for=None))
    assert mine == m.session_dir("work") / "mcp-folders" and theirs == m.session_dir(clone) / "mcp-folders"
    assert mine != theirs
    # the exchange folder's files stay with the original: a file the server wrote there is not copied, and the
    # clone's own folder is empty
    put(mine, "exchange/srv/report.txt", "the original's")
    again = st.duplicate(m, "work", "work-3")["id"]
    assert not (m.session_dir(again) / "mcp-folders").exists()
    put(theirs, "exchange/srv/own.txt", "the clone's")
    assert not (mine / "exchange/srv/own.txt").exists() and (mine / "exchange/srv/report.txt").read_text() == "the original's"


# --- the real entry point ------------------------------------------------------------------------------------------------

from live_fakes import Host as LiveHost  # noqa: E402

CONVERSATION = {".claude/projects/-work/abc.jsonl": '{"type": "user", "message": "hello"}\n'}


@pytest.fixture
def pair(tmp_path):
    """A host with the session s1 (started, ended: its HOME kept) and its duplicate s1-b, both through ./sandbox-ai."""
    host = LiveHost(tmp_path / "host")
    started = host.run("claude", "--name", "s1", "-w", str(host.workspace), "--allow-host", "example.org",
                       env={"FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_WRITE_HOME": json.dumps(CONVERSATION)})
    assert started.returncode == 0, started.stderr
    made = host.run("session", "duplicate", "s1", "s1-b")
    assert made.returncode == 0, made.stderr
    return host


def record(host, key):
    return (host.home / ".local/state/sandbox-ai/sessions" / key / "session.json").read_bytes()


def options_of(host, name):
    done = host.run("session", "options", name, "--json")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)["options"]


def test_dropping_an_option_of_the_clone_by_the_command_leaves_the_originals_options_and_record_as_they_are(pair):
    original = record(pair, "s1")
    done = pair.run("session", "options", "s1-b", "--drop-option=--allow-host=example.org")
    assert done.returncode == 0, done.stderr
    assert "example.org" not in " ".join(options_of(pair, "s1-b"))
    assert "example.org" in " ".join(options_of(pair, "s1")) and record(pair, "s1") == original
    clone = record(pair, "s1-b")
    done = pair.run("session", "options", "s1", "--drop-option=--allow-host=example.org")
    assert done.returncode == 0, done.stderr
    assert "example.org" not in " ".join(options_of(pair, "s1")) and record(pair, "s1-b") == clone


def test_renaming_and_deleting_the_clone_by_the_commands_leave_the_original_whole(pair):
    home = pair.home / ".local/state/sandbox-ai/sessions/s1/home"
    before = tree(home)
    done = pair.run("rename", "s1-b", "s1-copy")
    assert done.returncode == 0, done.stderr
    listing = {entry["name"]: entry["id"] for entry in json.loads(pair.run("list", "--all", "--json").stdout)}
    assert listing == {"s1": "s1", "s1-copy": "s1-b"}, "two sessions, two ids: a rename keeps the id of the clone"
    assert pair.run("stop", "s1-copy").returncode == 0
    done = pair.run("delete", "s1-copy", "--yes")
    assert done.returncode == 0, done.stderr
    assert tree(home) == before and (home.parent / "session.json").is_file()
    assert [entry["name"] for entry in json.loads(pair.run("list", "--all", "--json").stdout)] == ["s1"]
    assert not (pair.home / ".local/state/sandbox-ai/sessions/s1-b").exists()


def test_the_clone_of_a_clone_and_the_memory_each_has_by_its_own_key(pair):
    done = pair.run("session", "duplicate", "s1-b", "s1-c")
    assert done.returncode == 0, done.stderr
    memory = pair.home / ".local/state/sandbox-ai/memory"
    folders = sorted(p.name for p in memory.iterdir()) if memory.is_dir() else []
    scopes = {key: json.loads(record(pair, key)).get("memory_scope") for key in ("s1", "s1-b", "s1-c")}
    assert scopes == {"s1": None, "s1-b": "s1-b", "s1-c": "s1-c"}
    assert len(folders) == len(set(folders)) == 3, "the project's memory and one of each clone: " + str(folders)


def test_new_from_makes_a_plan_that_names_nothing_of_the_original_and_changes_nothing_of_it(pair):
    state = pair.home / ".local/state/sandbox-ai"
    before = {str(p.relative_to(state)): p.read_bytes() for p in state.rglob("session.json")}
    done = pair.run("session", "new-from", "s1", "--name", "s1-new", "--json")
    assert done.returncode == 0, done.stderr
    plan = json.loads(done.stdout)
    assert plan["started"] is False and plan["name"] == "s1-new" and "--no-config" in plan["command"]
    assert "--state-dir" not in plan["command"] and str(state / "sessions" / "s1") not in done.stdout
    assert {str(p.relative_to(state)): p.read_bytes() for p in state.rglob("session.json")} == before
    assert not (state / "sessions" / "s1-new").exists(), "a plan makes nothing"


from test_session_transfer_audit import two  # noqa: E402,F401 - a host with s1 and a second user as host ct1


def test_a_copy_on_another_host_is_independent_of_the_session_it_came_from_in_both_directions(two):
    here, there = two
    place = there.workspace / "copy"
    place.mkdir()
    done = here.run("session", "copy", "s1", "ct1", f"--map={here.workspace}={place}", timeout=600)
    assert "was imported on ct1 as s1" in done.stdout + done.stderr or "runs on ct1" in done.stdout + done.stderr
    original = record(here, "s1")
    copy = there.home / ".local/state/sandbox-ai/sessions/s1/home"
    mine = tree(here.home / ".local/state/sandbox-ai/sessions/s1/home")
    assert "abc.jsonl" in " ".join(tree(copy)), "the conversation went along"
    # a change there: its options, its conversation, its deletion
    assert there.run("rename", "s1", "s1-there").returncode == 0
    (copy / ".claude/there.txt").parent.mkdir(parents=True, exist_ok=True)
    (copy / ".claude/there.txt").write_text("only there")
    assert record(here, "s1") == original and tree(here.home / ".local/state/sandbox-ai/sessions/s1/home") == mine
    there.run("stop", "s1-there")
    assert there.run("delete", "s1-there", "--yes").returncode == 0
    assert record(here, "s1") == original and tree(here.home / ".local/state/sandbox-ai/sessions/s1/home") == mine


def test_a_rename_onto_the_name_or_the_id_of_the_other_is_refused_so_no_command_can_reach_the_wrong_one(pair):
    for old, new in (("s1", "s1-b"), ("s1-b", "s1")):
        done = pair.run("rename", old, new)
        assert done.returncode != 0 and "belongs to a kept start" in done.stderr + done.stdout, done.stderr
    listing = {entry["name"]: entry["id"] for entry in json.loads(pair.run("list", "--all", "--json").stdout)}
    assert listing == {"s1": "s1", "s1-b": "s1-b"}
    # a name that is the other's id, while its own name is another: refused too (resolve takes a name before an id)
    assert pair.run("rename", "s1-b", "alpha").returncode == 0
    done = pair.run("rename", "s1", "s1-b")
    assert done.returncode != 0, "s1-b is the id of the renamed clone: two sessions would answer to it"


# --- the project file of a clone in another folder (user 2026-12-14: "obviously its the same sandbox-ai json if it is
# the same working folder, but if not it should be a new one") --------------------------------------------------------

def project_file_setup(tmp_path, trust=True):
    home, workspace = make_session(tmp_path)
    text = json.dumps({"version": 1, "options": ["--allow-host", "from-the-file.example"]})
    put(workspace, ".sandbox-ai.json", text)
    put(workspace, "main.py", "print(1)\n")
    if trust:
        m.launcher().trust_config(workspace / ".sandbox-ai.json")
    return workspace, text


@pytest.mark.parametrize("how", ["copy", "other"])
def test_a_clone_in_another_folder_gets_a_project_file_of_its_own_trusted_as_the_originals(tmp_path, st, how):
    workspace, text = project_file_setup(tmp_path)
    folder = tmp_path / "elsewhere" / "proj 2 – Ü"
    st.duplicate(m, "work", "work-2", with_workspace=how == "copy", folder=str(folder))
    own = folder / ".sandbox-ai.json"
    assert own.read_text() == text, "the original's project file, in the new folder"
    trusted = m.launcher().trusted_configs()
    digest = hashlib.sha256(text.encode()).hexdigest()
    assert trusted.get(str(m.launcher().config_key(own))) == digest, "trusted there as the original is here"
    # its own: a change of the one is never the other's
    own.write_text(json.dumps({"version": 1, "options": ["--allow-host", "only-the-clone.example"]}))
    assert (workspace / ".sandbox-ai.json").read_text() == text
    assert trusted.get(str(m.launcher().config_key(workspace / ".sandbox-ai.json"))) == digest


def test_an_untrusted_project_file_is_not_trusted_in_the_clones_folder_either(tmp_path, st):
    workspace, text = project_file_setup(tmp_path, trust=False)
    folder = tmp_path / "elsewhere" / "copy"
    st.duplicate(m, "work", "work-2", with_workspace=True, folder=str(folder))
    assert str(m.launcher().config_key(folder / ".sandbox-ai.json")) not in m.launcher().trusted_configs()


def test_another_folder_with_a_project_file_of_its_own_keeps_it(tmp_path, st):
    workspace, text = project_file_setup(tmp_path)
    folder = tmp_path / "theirs"
    put(folder, ".sandbox-ai.json", json.dumps({"version": 1, "mode": "low"}))
    before = (folder / ".sandbox-ai.json").read_bytes()
    result = st.duplicate(m, "work", "work-2", folder=str(folder))
    assert (folder / ".sandbox-ai.json").read_bytes() == before, "never overwritten"
    assert any("project file of its own" in str(line) for line in result.get("notes") or []), result
