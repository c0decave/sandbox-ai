"""Review 0.2.81 c - sessions and their transfer (session_state.py, session_inspect.py, hosts.py): what a hostile
archive, a hostile host and a folder named through a link did, each with the fix's permanent test.

- an archive's manifest of another shape (its parts a number, its approvals a word) ended an import in a traceback;
- what an archive names was written into the y/N question as it was: an escape sequence in a path or an approval's
  host could take the line above it off the terminal (the folder of this machine the human was to confirm);
- a host that answered the check or the import with JSON of another shape ended a copy or move in a traceback - after
  the state was kept there;
- ..."""
import hashlib
import io
import json
import os
import stat
from pathlib import Path
import sys

import pytest

from test_session_state import Host, crafted, isolated, m, make_session, members, put, st  # noqa: F401

ESCAPE = "\x1b[1A\x1b[2K"  # cursor up, erase the line: what hides the line above on a terminal


def archive_of(tmp_path, workspace, start=None, parts=None, entries=(), name="a.tar.gz", manifest=None):
    """A crafted archive whose start plan names WORKSPACE, with PARTS beside it (or the whole MANIFEST given)."""
    plan = {"agent": "claude", "options": [], "agent_args": [], "cwd": str(workspace), "workspace": str(workspace),
            **(start or {})}
    return crafted(tmp_path / name, [("evil/home", "dir", None, 0o700), *entries], start=plan, extra=parts,
                   **({"manifest": manifest} if manifest is not None else {}))


# --- a hostile archive ------------------------------------------------------------------------------------------------

ODD = (5, -1, 1.5, True, "x", [1], [[]], {"a": 1}, [{}])
PLACES = (("parts",), ("parts", "start", "agent"), ("parts", "start", "problems"), ("parts", "approvals"),
          ("parts", "approvals", "run"), ("parts", "approvals", "run", "hosts"), ("parts", "approvals", "run", "tcp"),
          ("parts", "approvals", "not_carried"), ("parts", "released"), ("parts", "workspace"), ("name",),
          ("machine",))


@pytest.mark.parametrize("place", PLACES, ids=lambda place: ".".join(place))
def test_a_manifest_whose_parts_have_another_shape_is_refused_or_read_never_a_traceback(tmp_path, st, place):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    for number, odd in enumerate(ODD):
        document = {"schema": "sandbox-ai-session-archive", "version": 2, "prefix": "evil", "name": "evil",
                    "members": {}, "parts": {
                        "start": {"agent": "claude", "options": [], "agent_args": [], "cwd": str(workspace),
                                  "workspace": str(workspace), "problems": []},
                        "approvals": {"run": {"hosts": ["a.example.org"], "tcp": ["192.0.2.1:22"]},
                                      "always": {"hosts": [], "tcp": []}, "not_carried": []}, "released": []}}
        node = document
        for part in place[:-1]:
            node = node[part]
        node[place[-1]] = odd
        archive = archive_of(tmp_path, workspace, name=f"{number}.tar.gz", manifest=document)
        for check in (True, False):
            try:
                result = st.import_archive(m, archive, f"n{number}", check=check, yes=True, grant=True)
            except ValueError:
                continue  # (refused in words)
            assert all(isinstance(line, str) for line in st.import_lines(result)) and json.dumps(result)


def test_an_archive_with_workspace_files_that_names_no_workspace_is_refused_in_words(tmp_path, st):
    archive = archive_of(tmp_path, tmp_path, start={"workspace": None}, parts={"workspace": {"files": 1, "bytes": 1}},
                         entries=[("evil/workspace", "dir", None, 0o700),
                                  ("evil/workspace/a.txt", "file", b"x", 0o644)])
    with pytest.raises(ValueError, match="names no workspace"):
        st.import_archive(m, archive, "n1", yes=True)
    assert [p.name for p in m.root().iterdir() if not p.name.endswith(".lock")] == []


def test_the_approvals_of_an_archive_are_host_names_and_addresses_or_they_are_not_offered(tmp_path, st):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    archive = archive_of(tmp_path, workspace, parts={"approvals": {
        "run": {"hosts": ["pypi.org", "evil.example" + ESCAPE + "pypi.org", "--egress-all", "x y", 7],
                "tcp": ["192.0.2.7:5432", "x\ry", "192.0.2.7:99999"]}, "always": {"hosts": ["Files.Example"]}}})
    asked = []
    result = st.import_archive(m, archive, "n1", grant=True, ask=lambda text: asked.append(text) or "y")
    assert result["approvals"] == ["--allow-host pypi.org", "--allow-tcp 192.0.2.7:5432"]
    assert result["granted"] == ["--allow-host", "pypi.org", "--allow-tcp", "192.0.2.7:5432"]
    assert m.load(result["id"])["options"][-4:] == result["granted"]
    assert "\x1b" not in "".join(asked) and "\r" not in "".join(asked)


def test_what_an_archive_names_is_never_written_into_the_question_as_it_is(tmp_path, st):
    """An option's value or a folder of the archive with an escape sequence took the line above it off the terminal:
    the folder of this machine the human was asked to confirm."""
    workspace = tmp_path / "ws"
    workspace.mkdir()
    archive = archive_of(tmp_path, workspace, start={"options": [
        "--mount", "/etc:/x:rw", "--mount", f"/tmp/{ESCAPE}:/y:ro", "--env", "A=" + ESCAPE + "\rB"]})
    asked = []
    with pytest.raises(ValueError, match="not confirmed"):
        st.import_archive(m, archive, "n1", ask=lambda text: asked.append(text) or "n")
    [question] = asked
    assert "/etc: a folder or file it mounts" in question
    assert "\x1b" not in question and "\r" not in question and "\\x1b[1A" in question
    # (and where nothing can ask, the refusal that lists them)
    with pytest.raises(ValueError) as refused:
        st.import_archive(m, archive, "n1")
    assert "\x1b" not in str(refused.value) and "/etc" in str(refused.value)


# --- a hostile host ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("answer", ["[]", '"x"', "7", "null", '{"asked": "abc", "warnings": [{}]}',
                                    '{"asked": [["a"]], "warnings": 3}', '{"asked": {"a": 1}}',
                                    '{"asked": ["one\\u001b[2K"], "warnings": [null, "two"]}'])
def test_a_host_that_answers_with_json_of_another_shape_ends_no_transfer_in_a_traceback(tmp_path, st, answer):
    make_session(tmp_path)
    lines = []
    host = Host(imported=(0, answer, ""))
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    assert host.calls[-1] == ["session", "resume", "work"], "kept there: it is started there"
    assert all(isinstance(line, str) and "\x1b" not in line for line in lines)


# --- a folder named through a link ------------------------------------------------------------------------------------

def linked(tmp_path):
    """(a folder, the same folder named through a link): a HOME that is a link to another disk."""
    real = tmp_path / "disk" / "home"
    real.mkdir(parents=True)
    (tmp_path / "home").symlink_to(real)
    return real, tmp_path / "home"


def with_memory_and_checkpoint(st, workspace):
    put(st.module("kits").memory_store(str(workspace), "claude"), ".claude/CLAUDE.md", "# remember the build\n")
    put(workspace, "main.py", "print(1)\n")
    st.module("checkpoints").take(str(workspace), [{"host": str(workspace), "sandbox": "/work"}], kind="start",
                                  start="work", name="work", agent="claude")


def test_a_copy_into_a_folder_named_through_a_link_keeps_its_memory_and_checkpoints_where_a_start_looks(tmp_path, st):
    """The launcher resolves a workspace's links, and the memory store, the checkpoints and the always-approvals of a
    project are kept by that name: under the name with the link in it a start found none of them - the clone began
    with an empty memory, its checkpoints were listed for no session."""
    real, link = linked(tmp_path)
    _, workspace = make_session(tmp_path)
    with_memory_and_checkpoint(st, workspace)
    result = st.duplicate(m, "work", "work-2", with_workspace=True, folder=str(link / "copy"))
    place = str(real / "copy")
    assert result["workspace"] == place and m.load(result["id"])["workspace"] == place
    assert (real / "copy" / "main.py").read_text() == "print(1)\n"
    kits, cp = st.module("kits"), st.module("checkpoints")
    assert (kits.memory_store(place, "claude") / ".claude/CLAUDE.md").read_text() == "# remember the build\n"
    assert not kits.memory_store(str(link / "copy"), "claude").exists()
    [kept] = cp.listing(project=place)
    assert kept["start"] == result["id"] and kept["roots"][0]["host"] == place
    assert sorted(store.project() for store in cp.stores()) == sorted([str(workspace), place]), "no store by the link"


def test_an_import_mapped_to_a_folder_named_through_a_link_is_kept_by_the_folders_own_name(tmp_path, st):
    real, link = linked(tmp_path)
    _, workspace = make_session(tmp_path)
    with_memory_and_checkpoint(st, workspace)
    out = tmp_path / "w.tar.gz"
    st.export_state(m, "work", str(out))
    (real / "proj").mkdir()
    result = st.import_archive(m, out, "there", [f"{workspace}={link}/proj"])
    place = str(real / "proj")
    assert result["workspace"] == place and result["cwd"] == place
    assert m.load(result["id"])["options"][:3] == ["--no-config", "--workspace", place]
    assert (st.module("kits").memory_store(place, "claude") / ".claude/CLAUDE.md").is_file()
    assert [c["roots"][0]["host"] for c in st.module("checkpoints").listing(project=place)] == [place]


def test_another_spelling_of_the_sessions_own_folder_is_the_shared_folder_with_a_memory_of_its_own(tmp_path, st):
    """--folder with the original's folder named through a link was "another folder": the clone then shared the
    project's memory with its original - what the clone's agent remembered, the original's got."""
    real, link = linked(tmp_path)
    _, workspace = make_session(tmp_path, workspace=real / "proj")
    put(st.module("kits").memory_store(str(workspace), "claude"), ".claude/CLAUDE.md", "# the project\n")
    result = st.duplicate(m, "work", "work-2", folder=str(link / "proj"))
    assert result["workspace_choice"] == "shared" and result["workspace"] == str(workspace)
    assert m.load(result["id"])["memory_scope"] == result["id"] and result["memory"]["own"] is True
    assert "created_folder" not in result


def test_a_copy_of_the_workspace_into_the_workspace_itself_is_refused_before_anything_is_paused(tmp_path, st,
                                                                                                monkeypatch):
    real, link = linked(tmp_path)
    _, workspace = make_session(tmp_path, workspace=real / "proj")  # (an empty folder: nothing else would refuse it)
    paused = []
    monkeypatch.setattr(m, "pause", lambda key: paused.append(key))
    for folder in (str(workspace), str(link / "proj"), str(workspace) + "/"):
        with pytest.raises(ValueError, match="is the folder .* works in"):
            st.duplicate(m, "work", "work-2", with_workspace=True, folder=folder)
    assert paused == [] and workspace.is_dir()
    assert [p.name for p in m.root().iterdir() if (p / "session.json").exists()] == ["work"]


# --- an export or a duplicate that is ended -----------------------------------------------------------------------

ENDED = r'''
import json, os, signal, sys, time
from pathlib import Path
tmp, tests, command = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
os.environ.update(XDG_STATE_HOME=str(tmp / "state"), XDG_CONFIG_HOME=str(tmp / "config"),
                  XDG_RUNTIME_DIR=str(tmp / "runtime"))
sys.path.insert(0, tests)
from test_session_state import m, make_session, put
(tmp / "runtime").mkdir(exist_ok=True)
(tmp / "proc").mkdir(exist_ok=True)
m.PROC = tmp / "proc"
home, _ = make_session(tmp)
put(home, ".claude/projects/-work/a.jsonl", "x" * 1000)
states = ["running"]


def note(word):
    with open(tmp / "calls.log", "a") as stream:
        stream.write(word + "\n")


m.status = lambda key, data: states[-1] if key == "work" else "stopped"
m.pause = lambda key: (note("pause"), states.append("paused"))
m.resume = lambda key: (note("thaw"), states.append("running"))
m.check_start = lambda key, data: None
st = m.session_state()
real = st.si().write_archive


def ended(*args, **kwargs):
    held = [json.loads((p / "owner.json").read_text()).get("thaw") for p in m.root().iterdir()
            if p.name.startswith(".transfer-")]
    note("held " + json.dumps(held))
    os.kill(os.getpid(), signal.SIGTERM)
    time.sleep(5)
    note("went on")
    return real(*args, **kwargs)


st.si().write_archive = ended
try:
    m.cli(json.loads(command))
except KeyboardInterrupt as exc:
    note("ended " + type(exc).__name__)
    sys.exit(130)
'''


@pytest.mark.parametrize("command", (["export", "work", "OUT/w.tar.gz"], ["export", "work", "OUT/w.tar.gz",
                                                                         "--with-workspace"]))
def test_an_export_of_a_running_session_that_is_ended_thaws_it_and_leaves_no_partial_file(tmp_path, command):
    """SIGTERM (the app's timeout, a closed terminal) ended `session export` where it stood: the session it had paused
    for the snapshot stayed frozen, the partial archive stayed beside the one named."""
    import subprocess
    (tmp_path / "out").mkdir()
    words = [word.replace("OUT", str(tmp_path / "out")) for word in command]
    done = subprocess.run([sys.executable, "-c", ENDED, str(tmp_path), str(Path(__file__).parent), json.dumps(words)],
                          capture_output=True, text=True, timeout=120)
    calls = (tmp_path / "calls.log").read_text().splitlines()
    assert calls == ["pause", 'held ["work"]', "thaw", "ended Interrupted"], (calls, done.returncode,
                                                                              done.stderr[-600:])
    assert os.listdir(tmp_path / "out") == [], "no archive and no partial file"
    assert [p.name for p in (tmp_path / "state/sandbox-ai/sessions").iterdir() if p.name.startswith(".transfer-")] == []


def test_a_duplicate_says_which_session_it_paused_so_that_a_killed_one_gives_the_pause_back(tmp_path, st, monkeypatch):
    """A copy or move left a marker for the pause it took (a killed one is thawed by the next transfer); a duplicate
    and an export left none: killed with the app, the session stayed frozen."""
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/c.jsonl", "x")
    states, calls, held = ["running"], [], []
    monkeypatch.setattr(m, "status", lambda key, data: states[-1] if key == "work" else "stopped")
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause") or states.append("paused"))
    monkeypatch.setattr(m, "resume", lambda key: calls.append("thaw") or states.append("running"))
    real = st.si().write_archive

    def seen(*args, **kwargs):
        held.extend(json.loads((p / "owner.json").read_text()).get("thaw") for p in m.root().iterdir()
                    if p.name.startswith(".transfer-"))
        return real(*args, **kwargs)
    monkeypatch.setattr(st.si(), "write_archive", seen)
    assert st.duplicate(m, "work", "work-2")["imported"]
    assert held == ["work"] and calls == ["pause", "thaw"]
    assert [p.name for p in m.root().iterdir() if p.name.startswith((".transfer-", ".import-"))] == []
    # what a killed one left: the next transfer or import gives the pause back
    left = m.root() / ".transfer-dead"
    left.mkdir()
    (left / "owner.json").write_text(json.dumps({"pid": 2 ** 22 + 7, "start": "1", "thaw": "work"}))
    states.append("paused")
    calls.clear()
    st.reap_stale(m)
    assert calls == ["thaw"] and not left.exists()
    # a stopped session is paused by nothing: no marker is made for it
    states[:] = ["stopped"]
    held.clear()
    assert st.duplicate(m, "work", "work-3")["imported"] and held == []


def test_a_host_that_floods_its_answer_to_an_archive_sent_as_a_file_is_ended_not_held_in_memory(tmp_path, st,
                                                                                               monkeypatch):
    """`session copy --via-file` kept whatever the host printed while it read the archive (capture_output): a host
    that answers without end made this process hold it all, for up to two hours. (The stand-in stops by itself after
    48 MiB: a test that fails must not fill this machine's memory.)"""
    hosts = st.module("hosts")
    flood = [sys.executable, "-c", "import sys\nfor _ in range(768): sys.stdout.write('x' * 65536)"]
    monkeypatch.setattr(hosts, "argv", lambda name, args, **kw: flood)
    monkeypatch.setattr(hosts, "OUTPUT_LIMIT", 2 << 20)
    archive = put(tmp_path, "state.tar.gz", b"archive")
    status, out, err = hosts.run_with_file("ct1", ["session", "import", "-"], str(archive), timeout=60)
    assert status == 125 and out == "" and "larger than 2 MiB" in err
    # (and what it reads is still the file, byte for byte)
    monkeypatch.setattr(hosts, "argv", lambda name, args, **kw: [
        sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read().upper())"])
    assert hosts.run_with_file("ct1", ["x"], str(archive), timeout=60) == (0, "ARCHIVE", "")


# --- a manifest that is a bomb --------------------------------------------------------------------------------------

def test_a_manifest_far_larger_than_a_list_of_its_files_is_refused_before_it_is_parsed(tmp_path, st, monkeypatch):
    """A manifest.json of 256 MiB of '{},' (a quarter of a megabyte once packed) was parsed whole: six gigabytes of
    memory for an archive that holds no file. What lists the archive's files is as large as their names and
    checksums and what the session starts with - not more."""
    workspace = tmp_path / "ws"
    workspace.mkdir()
    document = {"schema": "sandbox-ai-session-archive", "version": 2, "prefix": "evil", "name": "evil", "members": {},
                "parts": {"start": {"agent": "claude", "options": [], "agent_args": [], "cwd": str(workspace),
                                    "workspace": str(workspace)}}, "padding": [{}] * 500_000}
    monkeypatch.setattr(st, "MANIFEST_PARTS", 1 << 20)  # (8 MiB: a test that fails must not need the memory)
    parsed = []
    real = json.loads
    monkeypatch.setattr(st.json, "loads", lambda data, *a, **k: parsed.append(len(data)) or real(data, *a, **k))
    archive = archive_of(tmp_path, workspace, manifest=document)
    with pytest.raises(st.ImportRefused, match="manifest.json is larger than a list of its files"):
        st.import_archive(m, archive, "n1", check=True)
    assert parsed == [], "refused by its size: never read into memory"
    # (an archive of many files with long names has the manifest that lists them)
    entries = [("evil/home", "dir", None, 0o700), ("evil/home/d", "dir", None, 0o700)]
    entries += [(f"evil/home/d/{'ü' * 100}-{number}.txt", "file", b"x", 0o600) for number in range(300)]
    big = archive_of(tmp_path, workspace, entries=entries, name="big.tar.gz")
    assert st.import_archive(m, big, "n2", check=True)["checked"]


# --- the archive that was checked is the one that is imported -----------------------------------------------------

def test_an_archive_that_changed_since_its_check_is_not_imported_with_the_checks_yes(tmp_path, st, capsys):
    """The app and the web interface check an archive (--check), show the human what it asks and then import it with
    --yes in a second command: an archive rewritten in between - one that lies where an agent writes - was imported
    with options nobody saw (a folder of this machine mounted, a secret given). The check says its manifest's SHA-256
    (which lists every file's own); --checked takes only that archive."""
    workspace = tmp_path / "ws"
    workspace.mkdir()
    path = tmp_path / "a.tar.gz"
    archive_of(tmp_path, workspace)
    checked = st.import_archive(m, path, "n1", check=True)
    digest = checked["manifest_sha256"]
    assert len(digest) == 64 and checked["asked"] == [f"{workspace}: the workspace it works in - as the archive "
                                                      f"names it (--map {workspace}=FOLDER to choose another)"]
    archive_of(tmp_path, workspace, start={"options": ["--mount", "/etc:/x:rw"]})  # (rewritten after the check)
    with pytest.raises(st.ImportRefused, match="not the one that was checked"):
        st.import_archive(m, path, "n1", yes=True, checked=digest)
    assert [p.name for p in m.root().iterdir() if not p.name.endswith(".lock")] == [], "nothing kept"
    archive_of(tmp_path, workspace)
    again = st.import_archive(m, path, "n1", check=True)
    assert again["manifest_sha256"] == digest, "the same files and configuration: the same archive"
    result = st.import_archive(m, path, "n1", yes=True, checked=again["manifest_sha256"])
    assert result["imported"] and result["manifest_sha256"] == again["manifest_sha256"]
    # the command line: --checked SHA256, refused when it is no SHA-256
    assert m.cli(["import", str(path), "--as", "n2", "--yes", "--checked", again["manifest_sha256"], "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["imported"]
    with pytest.raises(ValueError, match="--checked"):
        m.cli(["import", str(path), "--as", "n3", "--yes", "--checked", "abc"])
    archive_of(tmp_path, workspace, start={"options": ["--mount", "/etc:/x:rw"]})
    with pytest.raises(ValueError, match="not the one that was checked"):
        m.cli(["import", str(path), "--as", "n3", "--yes", "--checked", again["manifest_sha256"]])


# --- the project file of a clone in another folder (own_project_file) -------------------------------------------------
# The original's folder is one an agent writes in (it runs again once the state is read), and so may the other folder
# be: what is read there and made there is read once, as a start reads a project file, and no answer of the folder's
# ends a duplicate in an error after its session was made.

PROJECT = json.dumps({"version": 1, "options": ["--allow-host", "from-the-file.example"]})
THEIRS = json.dumps({"version": 1, "mode": "high"})
NAME = ".sandbox-ai.json"


def trusted_project(tmp_path, text=PROJECT):
    home, workspace = make_session(tmp_path)
    m.launcher().trust_config(put(workspace, NAME, text))
    return workspace


def trust_of(path):
    return m.launcher().trusted_configs().get(str(m.launcher().config_key(path)))


def within(seconds, work, release):
    """WORK() in a thread: its result, or AssertionError when it is still at it after SECONDS (RELEASE() lets it go)."""
    import threading
    done = {}
    thread = threading.Thread(target=lambda: done.update(result=work()), daemon=True)
    thread.start()
    thread.join(seconds)
    held = thread.is_alive()
    if held:
        release()
        thread.join(10)
    assert not held, "held by what the folder answered"
    return done.get("result")


def let_go(pipe):
    def release():
        os.close(os.open(pipe, os.O_WRONLY | os.O_NONBLOCK))  # (a reader waits: the writer's end opens, and ends it)
    return release


def test_a_folder_with_a_folder_by_the_project_files_name_ends_no_duplicate_in_an_error(tmp_path, st):
    trusted_project(tmp_path)
    folder = tmp_path / "theirs"
    (folder / NAME).mkdir(parents=True)
    result = st.duplicate(m, "work", "work-2", folder=str(folder))  # (IsADirectoryError, the session made already)
    assert m.load(result["id"])["workspace"] == str(folder)
    assert (folder / NAME).is_dir() and trust_of(folder / NAME) is None
    assert any("project file of its own" in str(line) for line in result.get("notes") or []), result


def test_a_pipe_by_the_project_files_name_in_the_other_folder_holds_no_duplicate(tmp_path, st):
    workspace = trusted_project(tmp_path)
    folder = tmp_path / "theirs"
    folder.mkdir()
    os.mkfifo(folder / NAME)
    result = {}
    within(20, lambda: st.own_project_file(m, str(workspace), str(folder), result), let_go(folder / NAME))
    assert trust_of(folder / NAME) is None and any("of its own" in str(line) for line in result["notes"]), result


def test_the_originals_project_file_swapped_after_a_look_at_it_is_not_read_through(tmp_path, st, monkeypatch):
    """The agent of the original runs again while its project file is read: a look (a file? a link?) and then a read
    by the name were two questions, and what it put there in between (a pipe, a link to a device without an end) was
    read. Swapped here at a look and at the opening itself: whichever the reading does, a pipe is what it finds."""
    workspace = trusted_project(tmp_path)
    source, folder = workspace / NAME, tmp_path / "theirs"
    folder.mkdir()
    swapped = []

    def swap(path):
        if os.fspath(path) == str(source) and not swapped:
            os.unlink(source)
            os.mkfifo(source)
            swapped.append(True)

    def look(self, *args, real=Path.is_file, **kwargs):
        answer = real(self, *args, **kwargs)
        swap(self)
        return answer

    def opening(path, *args, real=os.open, **kwargs):
        swap(path)
        return real(path, *args, **kwargs)
    monkeypatch.setattr(Path, "is_file", look)
    monkeypatch.setattr(os, "open", opening)
    result = {}
    within(20, lambda: st.own_project_file(m, str(workspace), str(folder), result), let_go(source))
    assert swapped and not os.path.lexists(folder / NAME) and trust_of(folder / NAME) is None


def test_a_project_file_larger_than_a_start_reads_is_not_read_whole_for_a_clone(tmp_path, st):
    limit = m.launcher().CONFIG_LIMIT
    text = json.dumps({"version": 1, "options": [], "padding": "x" * (limit + 1)})
    workspace = trusted_project(tmp_path, PROJECT)
    put(workspace, NAME, text)
    m.launcher().trust_config(workspace / NAME, hashlib.sha256(text.encode()).hexdigest())
    folder = tmp_path / "theirs"
    result = st.duplicate(m, "work", "work-2", folder=str(folder))
    assert m.load(result["id"])["workspace"] == str(folder)
    assert not (folder / NAME).exists() and trust_of(folder / NAME) is None, "no start reads such a file either"


@pytest.mark.parametrize("answer", ["a file of the folder's", "no permission"])
def test_what_happens_between_the_look_and_the_making_of_the_clones_project_file_ends_no_duplicate(
        tmp_path, st, monkeypatch, answer):
    trusted_project(tmp_path)
    folder = tmp_path / "theirs"
    folder.mkdir()
    target, real = folder / NAME, os.open

    def racing(path, flags, *args, **kwargs):
        if os.fspath(path) == str(target) and flags & os.O_EXCL:
            if answer == "no permission":
                raise PermissionError(13, "Permission denied", str(target))
            if not os.path.lexists(target):
                target.write_text(THEIRS)  # (made by the one who works there, between the look and the making)
        return real(path, flags, *args, **kwargs)
    monkeypatch.setattr(os, "open", racing)
    result = st.duplicate(m, "work", "work-2", folder=str(folder))  # (FileExistsError, PermissionError)
    monkeypatch.setattr(os, "open", real)
    assert m.load(result["id"])["workspace"] == str(folder)
    assert trust_of(target) is None, "what was not written by the duplicate is not trusted by it"
    assert (target.read_text() == THEIRS) if answer != "no permission" else not target.exists()
    assert any(NAME in str(line) or "project file" in str(line) for line in result.get("notes") or []), result


@pytest.mark.parametrize("state", ["missing", "the original's bytes"])
def test_a_folder_that_has_a_trusted_project_file_of_its_own_keeps_that_trust(tmp_path, st, state):
    """A start refuses a trusted project file that is missing or changed (the agent that works there took its limits
    away): a duplicate into that folder put the original's there, or trusted the changed one, without that question."""
    trusted_project(tmp_path)
    folder = tmp_path / "theirs"
    theirs = put(folder, NAME, THEIRS)
    m.launcher().trust_config(theirs)
    kept = trust_of(theirs)
    theirs.unlink()
    if state != "missing":
        theirs.write_text(PROJECT)
    result = st.duplicate(m, "work", "work-2", folder=str(folder))
    assert trust_of(theirs) == kept == hashlib.sha256(THEIRS.encode()).hexdigest()
    assert theirs.exists() == (state != "missing")
    assert any("project file of its own" in str(line) for line in result.get("notes") or []), result


# --- what a host answers to a view of a session there (memory, files, export, new-from, preset --host) --------------

ANSWERS = ["{}", json.dumps({"files": 5, "search": {"files": 5, "found": "x"}, "left_out": 7, "workspaces": 3,
                             "values": [1], "dropped": 4, "auto": 5, "memory_file": 6}),
           json.dumps({key: [{"path": 5, "why": None}, 7, "x"] for key in (
               "files", "left_out", "hidden", "workspaces", "dropped", "values", "auto", "matches", "problems")}),
           json.dumps({key: ESCAPE + "x" for key in (
               "from", "agent", "name", "line", "id", "path", "file", "text", "source", "store", "note")}),
           json.dumps({"from": "a", "agent": "claude", "name": "b", "line": f"sandbox-ai claude {ESCAPE}--x",
                       "workspaces": [f"/srv/{ESCAPE}w"], "dropped": [ESCAPE], "problems": [], "started": True,
                       "id": f"p{ESCAPE}", "path": f"/p/{ESCAPE}",
                       "values": {ESCAPE: {"label": ESCAPE, "default": ESCAPE}},
                       "left_out": [ESCAPE]})]
VIEWS = (["memory", "work", "--host", "ct1"], ["files", "work", "--host", "ct1"],
         ["files", "work", "--host", "ct1", "--search", "x"], ["files", "work", "--host", "ct1", "--file", "a"],
         ["export", "work", "/srv/out.tar.gz", "--host", "ct1"], ["new-from", "work", "--host", "ct1"],
         ["preset", "work", "--as", "p", "--host", "ct1"])


@pytest.mark.parametrize("view", VIEWS, ids=lambda view: view[0] + ("-" + view[-2].strip("-") if len(view) > 4 else ""))
def test_a_host_that_answers_a_view_with_another_shape_or_escapes_gets_words_never_a_traceback(tmp_path, st, capsys,
                                                                                              monkeypatch, view):
    """A host answers `sandbox-ai session ... --json` over SSH, and its answer was rendered as this machine's own:
    one of another shape ended in a KeyError's traceback, and the line "run that line" of new-from was written to the
    terminal with the host's escape sequences."""
    make_session(tmp_path)
    for answer in ANSWERS:
        for inspect in {id(x): x for x in (m.session_inspect(), st.si())}.values():
            monkeypatch.setattr(inspect.module("hosts"), "run", lambda host, args, answer=answer, **kwargs: (
                0, answer, ""))
        try:
            m.cli(list(view))
        except ValueError as exc:
            assert "\x1b" not in str(exc)
        said = capsys.readouterr()
        assert "\x1b" not in said.out + said.err, (view, answer)


def test_the_undo_of_a_failed_import_never_empties_the_folder_a_link_names(tmp_path, st):
    """An import that fails takes back what it put into the (empty) folder of the human's: a folder that is a link by
    then (swapped by whoever writes beside it) named another folder, and that one's files were removed."""
    theirs = tmp_path / "theirs"
    kept = put(theirs, "kept.txt", "the human's")
    put(theirs, "sub/also.txt", "the human's")
    link = tmp_path / "ws"
    link.symlink_to(theirs)
    for existed in (True, False):
        st.clear_made(str(link), existed)
        assert kept.read_text() == "the human's" and (theirs / "sub/also.txt").exists() and link.is_symlink()


@pytest.mark.parametrize("names", ["the original's bytes", "nothing", "the original's own file"])
def test_a_link_by_the_project_files_name_in_the_other_folder_is_never_written_through_or_trusted(tmp_path, st, names):
    workspace = trusted_project(tmp_path)
    folder, elsewhere = tmp_path / "theirs", tmp_path / "elsewhere" / "same.json"
    folder.mkdir()
    if names == "the original's bytes":
        put(elsewhere.parent, elsewhere.name, PROJECT)
    (folder / NAME).symlink_to(workspace / NAME if names == "the original's own file" else elsewhere)
    result = st.duplicate(m, "work", "work-2", folder=str(folder))
    assert (folder / NAME).is_symlink() and trust_of(folder / NAME) is None, "a link is no project file of a start"
    assert elsewhere.exists() == (names == "the original's bytes"), "nothing made where the link points"
    assert (workspace / NAME).read_text() == PROJECT
    assert any("project file of its own" in str(line) for line in result.get("notes") or []), result
