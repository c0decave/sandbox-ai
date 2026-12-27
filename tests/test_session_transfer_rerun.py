"""A copy or move run again goes into the place its first run made (review 3, X9). Before: the folder the first run
filled "has files already", so every further run made another copy of the workspace beside it (ws-2, ws-3 ...) on a
terminal, and without one the same --map was refused - the half-done move of a large workspace could never simply
be run again.

Now the import notes the folder it fills (transfer_places.py: the folder itself, by its device and inode, and the
session it came from - never guessed from a name): a run of the same session again is answered with that place
(`session import - --place`), a half-done one goes on in it, --replace replaces the files there with the session's;
a folder that holds anything else is refused or asked about as before."""
import json
import os
from pathlib import Path

import pytest

from live_fakes import Host as LiveHost
from test_session_state import export, isolated, m, make_session, put, st  # noqa: F401


@pytest.fixture
def tf(st):
    return st.module("transfer_folders")


@pytest.fixture
def places(st):
    return st.module("transfer_places")


def asides(folder):
    return sorted(p.name for p in Path(folder).parent.iterdir() if p.name != Path(folder).name)


# --- the import: the place it made is its own -----------------------------------------------------------------------------

def test_a_second_run_with_replace_fills_the_place_the_first_run_made(tmp_path, st, monkeypatch):
    _, workspace = make_session(tmp_path)
    put(workspace, "src/app.py", "x = 1\n")
    put(workspace, "gone-later.txt", "old")
    _, first = export(st, tmp_path, with_workspace=True)
    there = tmp_path / "there" / "proj"
    maps = [f"{workspace}={there}"]
    st.import_archive(m, first, "copy", maps, yes=True)
    assert (there / "gone-later.txt").read_text() == "old"
    put(workspace, "src/app.py", "x = 2\n")
    (workspace / "gone-later.txt").unlink()
    _, second = export(st, tmp_path, with_workspace=True)
    monkeypatch.setattr(m, "lost", lambda key, data: False)
    result = st.import_archive(m, second, "copy", maps, replace=True, yes=True)
    assert result["imported"] and result["workspace"] == str(there)
    assert (there / "src/app.py").read_text() == "x = 2\n" and not (there / "gone-later.txt").exists()
    assert asides(there) == [], "no copy beside it, nothing left of the files that were replaced"


def test_without_replace_the_place_of_a_session_that_is_there_is_never_filled(tmp_path, st):
    _, workspace = make_session(tmp_path)
    put(workspace, "src/app.py", "x = 1\n")
    _, out = export(st, tmp_path, with_workspace=True)
    there = tmp_path / "there" / "proj"
    st.import_archive(m, out, "copy", [f"{workspace}={there}"], yes=True)
    put(there, "made-there.txt", "the copy's own work")
    with pytest.raises(ValueError, match="has files already"):
        st.import_archive(m, out, "other", [f"{workspace}={there}"], yes=True)
    with pytest.raises(ValueError, match="has files already"):
        st.import_archive(m, out, "other", [f"{workspace}={there}"], replace=True, yes=True)
    assert (there / "made-there.txt").read_text() == "the copy's own work"


def test_a_folder_that_holds_something_else_is_refused_as_before(tmp_path, st, monkeypatch):
    _, workspace = make_session(tmp_path)
    put(workspace, "src/app.py", "x = 1\n")
    _, out = export(st, tmp_path, with_workspace=True)
    there = tmp_path / "there" / "proj"
    maps = [f"{workspace}={there}"]
    st.import_archive(m, out, "copy", maps, yes=True)
    monkeypatch.setattr(m, "lost", lambda key, data: False)
    # (the human put another folder in its place: same name, not the folder the import made)
    os.rename(there, there.with_name("kept"))
    put(there, "mine.txt", "mine")
    with pytest.raises(ValueError, match="has files already"):
        st.import_archive(m, out, "copy", maps, replace=True, yes=True)
    assert (there / "mine.txt").read_text() == "mine"
    # (another session's archive never takes the place of this one's)
    os.rename(there, there.with_name("mine"))
    os.rename(there.with_name("kept"), there)
    _, other = make_session(tmp_path, "second", workspace=workspace)
    _, out2 = export(st, tmp_path, "second", with_workspace=True)
    with pytest.raises(ValueError, match="has files already"):
        st.import_archive(m, out2, "copy", maps, replace=True, yes=True)


def test_an_import_that_was_killed_goes_on_in_its_place_when_it_is_run_again(tmp_path, st, monkeypatch):
    """Killed (no clean-up runs) after its workspace's files were placed: the folder has files, no session names it.
    Run again, as it was: that folder, no second one, no option to add."""
    _, workspace = make_session(tmp_path)
    put(workspace, "src/app.py", "x = 1\n")
    _, out = export(st, tmp_path, with_workspace=True)
    there = tmp_path / "there" / "proj"
    maps = [f"{workspace}={there}"]
    child = os.fork()
    if child == 0:
        try:
            m.check_start = lambda key, data: os._exit(9)
            st.import_archive(m, out, "copy", maps, yes=True)
        finally:
            os._exit(3)
    assert os.waitpid(child, 0)[1] >> 8 == 9
    assert (there / "src/app.py").is_file(), "the files were placed before it died"
    with pytest.raises(ValueError):
        m.resolve("copy")
    check = st.import_archive(m, out, "copy", maps, yes=True, check=True)
    assert check["checked"] and (there / "src/app.py").is_file(), "a check touches nothing"
    result = st.import_archive(m, out, "copy", maps, yes=True)
    assert result["imported"] and result["workspace"] == str(there)
    assert (there / "src/app.py").read_text() == "x = 1\n" and asides(there) == []


def test_a_replace_that_fails_puts_the_files_back_that_were_there(tmp_path, st, monkeypatch, isolated):
    _, workspace = make_session(tmp_path)
    put(workspace, "src/app.py", "x = 1\n")
    _, out = export(st, tmp_path, with_workspace=True)
    there = tmp_path / "there" / "proj"
    maps = [f"{workspace}={there}"]
    st.import_archive(m, out, "copy", maps, yes=True)
    put(there, "made-there.txt", "work of the copy")
    monkeypatch.setattr(m, "lost", lambda key, data: False)

    def refuse(key, data):
        raise ValueError("the launcher refused")
    monkeypatch.setattr(m, "check_start", refuse)
    with pytest.raises(ValueError, match="refused"):
        st.import_archive(m, out, "copy", maps, replace=True, yes=True)
    assert (there / "made-there.txt").read_text() == "work of the copy" and asides(there) == []
    assert m.resolve("copy"), "the session that was there is still there"
    monkeypatch.setattr(m, "check_start", lambda key, data: None)
    assert st.import_archive(m, out, "copy", maps, replace=True, yes=True)["imported"], "and it is still its place"
    assert not (there / "made-there.txt").exists()


# --- the host's answer and the plan ------------------------------------------------------------------------------------------

def test_the_host_answers_with_the_place_the_first_run_made(tmp_path, st, tf, places, monkeypatch):
    home = tmp_path / "home" / "dash"
    made = home / "src" / "desk"
    put(made, "src/app.py", "x")
    put(home / "other", "mine.txt", "x")
    places.note(st.places_root(m), str(made), "origin-1", session="s1")
    ours, made_places = st.place_ours(m, {"origin": "origin-1", "name": "s1", "replace": True})
    assert made_places == [str(made)]
    path = "/proc/x/home/alice/src/desk"
    request = {"homes": ["/proc/x/home/alice"], "folders": [{"path": path}]}
    [seen] = tf.place(request, home=str(home), ours=ours)["folders"]
    assert seen["free"] == str(made) and seen["candidates"][0]["ours"] is True
    workspace = {"path": path, "role": "workspace", "kind": "folder", "empty": False}
    decided = tf.decide(workspace, tf.texts_of(seen), files=True)
    assert (decided["action"], decided["there"], decided["sure"], decided["again"]) == ("map", str(made), True, True)
    # the same --map given again: looked at where it says, and taken
    [seen] = tf.place({"folders": [{"path": path, "there": str(made)}]}, home=str(home), ours=ours)["folders"]
    decided = tf.decide(workspace, tf.texts_of(seen), files=True)
    assert (decided["action"], decided["sure"], decided["again"]) == ("same", True, True)
    # another session, or no --replace while the session it was made for is there: a free place beside it, asked
    for again in ({"origin": "origin-2", "name": "s1", "replace": True},
                  {"origin": "origin-1", "name": "s1", "replace": False}, None):
        if not m.session_dir("s1").exists():
            make_session(tmp_path, "s1")
        [seen] = tf.place(request, home=str(home), ours=st.place_ours(m, again)[0] if again else None)["folders"]
        assert seen["free"] == f"{made}-2", again
        assert tf.decide(workspace, tf.texts_of(seen), files=True)["sure"] is False


def test_what_a_host_says_of_a_place_being_its_own_is_data(tf):
    seen = tf.texts_of({"path": "/w", "there": "/w", "exists": True, "kind": "folder", "empty": False, "ours": "yes",
                        "candidates": [{"path": "/h/w", "ours": 1}], "free": "/h/w"})
    assert seen["ours"] is False and seen["candidates"][0]["ours"] is False, "only true is true"


# --- through the real entry point: two machines ------------------------------------------------------------------------------

@pytest.fixture
def two(tmp_path):
    here, there = LiveHost(tmp_path / "here"), LiveHost(tmp_path / "there")
    project = here.home / "src" / "sift desk ä"
    (project / "src dir").mkdir(parents=True)
    (project / "src dir" / "ä.txt").write_text("one")
    started = here.run("claude", "--name", "s1", "--workspace", str(project), env={"FAKE_PODMAN_RUN": "0:0"})
    assert started.returncode == 0, started.stderr
    here.route_ssh("user@192.0.2.9", there)
    assert here.run("hosts", "add", "ct1", "user@192.0.2.9").returncode == 0
    return here, there, project


def listed(host):
    done = host.run("list", "--all", "--json")
    assert done.returncode == 0, done.stderr
    return {entry["name"]: entry for entry in json.loads(done.stdout)}


def test_a_copy_run_again_without_a_terminal_reuses_its_place_on_the_host(two):
    here, there, project = two
    target = there.home / "src" / "sift desk ä"
    first = here.run("session", "copy", "s1", "ct1", "--with-workspace", "--map", f"{project}={target}", timeout=600)
    assert "s1" in listed(there), first.stdout + first.stderr
    assert (target / "src dir" / "ä.txt").read_text() == "one"
    (project / "src dir" / "ä.txt").write_text("two")
    # the same command again: the name is taken there - said before anything is sent, nothing made
    again = here.run("session", "copy", "s1", "ct1", "--with-workspace", "--map", f"{project}={target}", timeout=600)
    assert again.returncode != 0 and "--replace" in again.stdout + again.stderr
    # with --replace: the same --map is accepted, its files replaced in that place
    again = here.run("session", "copy", "s1", "ct1", "--with-workspace", "--replace", "--map", f"{project}={target}",
                     timeout=600)
    text = again.stdout + again.stderr
    assert "has files" not in text and (target / "src dir" / "ä.txt").read_text() == "two", text
    assert sorted(p.name for p in target.parent.iterdir()) == ["sift desk ä"], "no second copy, nothing left beside it"
    assert listed(there)["s1"]["workspace"] == str(target)
    # and without any --map the plan names the place it made, sure
    plan = here.run("session", "copy", "s1", "ct1", "--with-workspace", "--replace", "--plan-folders", timeout=600)
    [item] = json.loads(plan.stdout)["folders"]
    assert (item["there"], item["sure"], item["again"]) == (str(target), True, True), plan.stdout


def test_a_relayed_copy_run_again_reuses_its_place_too(two):
    here, there, project = two
    assert here.run("session", "copy", "s1", "ct1", timeout=600) is not None and "s1" in listed(there)
    made = here.home / "back" / "sift desk"
    back = ["session", "copy", "ct1:s1", "local", "--as", "back", "--with-workspace", "--map", f"{project}={made}"]
    first = here.run(*back, timeout=600)
    assert listed(here).get("back", {}).get("workspace") == str(made), first.stdout + first.stderr
    assert (made / "src dir" / "ä.txt").is_file()
    again = here.run(*back, "--replace", timeout=600)
    assert "has files" not in again.stdout + again.stderr and "again (the place" in again.stdout, again.stdout
    assert listed(here)["back"]["workspace"] == str(made)
    assert [p.name for p in made.parent.iterdir()] == [made.name], "no second copy, nothing left beside it"
    # (without --map: the plan for the same copy names that place, sure)
    plan = here.run("session", "copy", "ct1:s1", "local", "--as", "back", "--with-workspace", "--replace",
                    "--plan-folders", timeout=600)
    [item] = json.loads(plan.stdout)["folders"]
    assert (item["there"], item["sure"], item["again"]) == (str(made), True, True), plan.stdout
