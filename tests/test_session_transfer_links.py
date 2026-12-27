"""Links in a session's workspace and HOME go along with its state (review 2 of the session copy/move, 2026-12-25:
they were named and left behind - a virtualenv's bin/python, node_modules/.bin, a project's `current -> releases/3`
arrived as nothing). A link that stays inside its tree is carried as a link (never as a tar link member: links.json,
a file of the archive with its checksum in the manifest - an older import ignores it); one that points outside is left
out and named with where it points, and never followed. The import makes them last, after every file is in place and
checked, only inside folders it made itself, and only where the link cannot lead out of its tree - whatever the archive
says."""
import json
import os
from pathlib import Path

import pytest

from test_session_state import crafted, export, isolated, m, make_session, members, put, st  # noqa: F401


def links_of(found, prefix="work"):
    data = found.get(f"{prefix}/links.json")
    return {(item["in"], item["path"]): item["to"] for item in json.loads(data)["links"]} if data else {}


def test_links_inside_the_workspace_and_home_go_along_as_links(tmp_path, st):
    home, workspace = make_session(tmp_path)
    put(workspace, "releases/3/app.py", "print(3)\n")
    put(workspace, "venv/bin/python3.12", "#!\n")
    os.symlink("releases/3", workspace / "current")
    os.symlink("python3.12", workspace / "venv" / "bin" / "python")
    os.symlink("../../releases/3/app.py", workspace / "venv" / "bin" / "app")
    os.symlink(str(workspace / "releases"), workspace / "absolute-inside")
    put(home, ".local/share/tool/v2/tool", "#!\n")
    os.symlink("../share/tool/v2/tool", (home / ".local" / "bin").mkdir() or home / ".local" / "bin" / "tool")
    result, out = export(st, tmp_path, with_workspace=True)
    found = members(out)
    assert links_of(found) == {("workspace", "current"): "releases/3", ("workspace", "venv/bin/python"): "python3.12",
                               ("workspace", "venv/bin/app"): "../../releases/3/app.py",
                               ("workspace", "absolute-inside"): "releases",
                               ("home", ".local/bin/tool"): "../share/tool/v2/tool"}
    manifest = json.loads(found["work/manifest.json"])
    assert "work/links.json" in manifest["members"], "its checksum is in the manifest, as every file's"
    assert not [item for item in result["left_out"] if "link" in item["why"]]
    made = st.import_archive(m, str(out), "there", maps=[f"{workspace}={tmp_path}/dst/proj"], yes=True)
    target = tmp_path / "dst" / "proj"
    assert os.readlink(target / "current") == "releases/3" and (target / "current" / "app.py").read_text() == "print(3)\n"
    assert os.readlink(target / "venv/bin/python") == "python3.12"
    assert (target / "venv/bin/app").read_text() == "print(3)\n"
    assert os.readlink(target / "absolute-inside") == "releases"
    assert os.readlink(Path(made["home"]) / ".local/bin/tool") == "../share/tool/v2/tool"
    assert made["links"] == {"made": 5, "left": []}
    assert "5 links" in "\n".join(st.import_lines(made))


def test_a_link_that_points_outside_is_left_out_named_and_never_followed(tmp_path, st):
    home, workspace = make_session(tmp_path)
    secret = put(tmp_path, "outside/secret.txt", "TOP\n")
    put(workspace, "a/b.txt", "x")
    os.symlink(str(secret), workspace / "abs-out")
    os.symlink("../../outside/secret.txt", workspace / "rel-out")
    os.symlink("a/../../../outside", workspace / "indirect")
    os.symlink("a/../a/b.txt", workspace / "roundabout")
    result, out = export(st, tmp_path, with_workspace=True)
    found = members(out)
    assert links_of(found) == {}
    assert b"TOP" not in out.read_bytes() and not [name for name in found if "secret" in name]
    left = {item["path"]: item["why"] for item in result["left_out"]}
    assert "outside" in left["workspace/abs-out"] and str(secret) in left["workspace/abs-out"]
    assert "outside" in left["workspace/rel-out"] and "not followed" in left["workspace/rel-out"]
    assert "workspace/indirect" in left and "workspace/roundabout" in left, "name/.. is not judged by its text"
    said = st.workspace_left_out([f"{item['path']}: {item['why']}" for item in result["left_out"]], "move")
    assert len(said) == 1 and "abs-out" in said[0] and "(4)" in said[0]


HOSTILE_LINKS = {
    "absolute": {"in": "workspace", "path": "x", "to": "/etc/passwd"},
    "upwards": {"in": "workspace", "path": "x", "to": "../outside"},
    "upwards from below": {"in": "workspace", "path": "d/x", "to": "../../outside"},
    "indirect": {"in": "workspace", "path": "x", "to": "d/../../outside"},
    "its own path leads out": {"in": "workspace", "path": "../x", "to": "d"},
    "an absolute path": {"in": "workspace", "path": "/tmp/evil-link", "to": "d"},
    "over a file": {"in": "workspace", "path": "d/file.txt", "to": "."},
    "another part": {"in": "checkpoints", "path": "x", "to": "d"},
    "no text": {"in": "workspace", "path": "x", "to": 7},
    "a nul": {"in": "workspace", "path": "x", "to": "d\0/x"},
    "home upwards": {"in": "home", "path": "x", "to": ".."},
}


@pytest.mark.parametrize("case", sorted(HOSTILE_LINKS))
def test_a_hostile_archives_link_is_never_made(tmp_path, st, case):
    put(tmp_path, "outside/keep.txt", "mine")
    place = tmp_path / "dst" / "proj"
    links = json.dumps({"links": [HOSTILE_LINKS[case], {"in": "workspace", "path": "good", "to": "d"}]}).encode()
    archive = crafted(tmp_path / "evil.tar.gz", [
        ("evil", "dir", None, 0o755), ("evil/home", "dir", None, 0o755), ("evil/workspace", "dir", None, 0o755),
        ("evil/workspace/d", "dir", None, 0o755), ("evil/workspace/d/file.txt", "file", b"x", 0o644),
        ("evil/links.json", "file", links, 0o644)],
        start={"agent": "claude", "options": [], "agent_args": [], "cwd": str(place), "workspace": str(place)},
        extra={"workspace": {"host": "/w", "files": 1, "bytes": 1}})
    made = st.import_archive(m, str(archive), "evil", yes=True)
    assert made["links"]["made"] == 1 and len(made["links"]["left"]) == 1, made["links"]
    assert os.readlink(place / "good") == "d", "the one that stays inside is made"
    for folder in (place, Path(made["home"])):
        for root, folders, files in os.walk(folder):
            for name in folders + files:
                path = os.path.join(root, name)
                if os.path.islink(path):
                    assert os.path.realpath(path).startswith(str(folder)), f"{path} leads out"
    assert not os.path.lexists("/tmp/evil-link") and (place / "d" / "file.txt").read_text() == "x"
    assert any("not made" in line for line in st.import_lines(made))


def test_links_that_lead_through_each_other_never_leave_the_tree(tmp_path, st):
    """`up -> ..` in d/ is inside; `d/up/../x` would be outside once `up` is followed: a target is taken only in its
    plain form (first its ..s, then names), so every link ends inside whatever the others are."""
    place = tmp_path / "dst" / "proj"
    links = json.dumps({"links": [{"in": "workspace", "path": "d/up", "to": ".."},
                                  {"in": "workspace", "path": "chained", "to": "d/up/../../outside"},
                                  {"in": "workspace", "path": "d/up/planted", "to": "d"}]}).encode()
    archive = crafted(tmp_path / "evil.tar.gz", [
        ("evil", "dir", None, 0o755), ("evil/home", "dir", None, 0o755), ("evil/workspace", "dir", None, 0o755),
        ("evil/workspace/d", "dir", None, 0o755), ("evil/links.json", "file", links, 0o644)],
        start={"agent": "claude", "options": [], "agent_args": [], "cwd": str(place), "workspace": str(place)},
        extra={"workspace": {"host": "/w", "files": 0, "bytes": 0}})
    made = st.import_archive(m, str(archive), "evil", yes=True)
    assert os.readlink(place / "d" / "up") == ".." and not os.path.lexists(place / "chained")
    assert not os.path.lexists(place / "planted"), "never made through a link, in another folder than named"
    assert made["links"]["made"] == 1 and len(made["links"]["left"]) == 2


def test_a_check_and_no_workspace_make_no_link(tmp_path, st):
    home, workspace = make_session(tmp_path)
    put(workspace, "a.txt", "x")
    os.symlink("a.txt", workspace / "l")
    _, out = export(st, tmp_path, with_workspace=True)
    checked = st.import_archive(m, str(out), "there", maps=[f"{workspace}={tmp_path}/dst/proj"], yes=True, check=True)
    assert checked["checked"] and not (tmp_path / "dst").exists()
    (tmp_path / "other").mkdir()
    made = st.import_archive(m, str(out), "there", maps=[f"{workspace}={tmp_path}/other"], yes=True, no_workspace=True)
    assert os.listdir(tmp_path / "other") == [] and made["links"] == {"made": 0, "left": []}


def test_a_duplicate_with_its_workspace_keeps_the_links(tmp_path, st):
    _, workspace = make_session(tmp_path)
    put(workspace, "releases/3/app.py", "print(3)\n")
    os.symlink("releases/3", workspace / "current")
    st.duplicate(m, "work", "work-2", with_workspace=True)
    assert os.readlink(f"{workspace}-work-2/current") == "releases/3"
