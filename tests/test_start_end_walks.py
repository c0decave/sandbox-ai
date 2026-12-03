"""The workspace work at a start and at the end of a run does each thing once and finds what it found before:
the checkpoint's exclude list and its object lookups (sandbox/checkpoints.py), the workspace review's read of
unchanged files (workspace_review.py), the privacy check's allows and folder openings (privacy.py). No clocks: the
tests count calls and compare answers."""
import fnmatch
import importlib.util
import os
from pathlib import Path
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import home_guard  # noqa: E402

home_guard.ensure()


def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_walks_test", ROOT / f"sandbox/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


C, R, P = load("checkpoints"), load("workspace_review"), load("privacy")


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "home/.local/state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "home/.config"))
    (tmp_path / "home").mkdir()
    return tmp_path


# --- the checkpoint --------------------------------------------------------------------------------------------------

PATTERNS = ["node_modules", ".venv", "*.pyc", "build*", "__pycache__", "cache/?", "[ab]x", "docs/build", "/lead/", "a.b"]
NAMES = ["node_modules", "x", ".venv", "m.pyc", "build", "build2", "builder", "pyc", "__pycache__", "ax", "bx", "cx",
         "a.b", "aXb", "lead", "/lead/", "Node_modules", "build\n"]


def test_the_exclude_list_answers_as_fnmatchcase_does():
    excluder = C.Excluder(PATTERNS)
    paths = ["cache/a", "cache/ab", "docs/build", "docs/build2", "x/cache/z", "cache/"]
    for name in NAMES:
        for rel in [name, f"d/{name}"] + paths:
            names = [p for p in PATTERNS if "/" not in p.strip("/")]
            full = [p.strip("/") for p in PATTERNS if "/" in p.strip("/")]
            expected = any(fnmatch.fnmatchcase(name, p) for p in names) or \
                any(fnmatch.fnmatchcase(rel, p) for p in full)
            assert excluder(name, rel) is expected, (name, rel)


def make_workspace(tmp_path, files=40):
    ws = tmp_path / "ws"
    for index in range(files):
        folder = ws / f"d{index % 4}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"f{index}.txt").write_text(f"content {index}\n" * (index + 1))
    return ws


def tree_of(root):
    return {str(p.relative_to(root)): (p.read_bytes() if p.is_file() else None) for p in sorted(Path(root).rglob("*"))}


@pytest.mark.parametrize("listing_after", [0, 1, 16])
def test_an_incremental_checkpoint_restores_byte_exact_and_looks_the_objects_up_as_asked(tmp_path, monkeypatch,
                                                                                         listing_after):
    ws = make_workspace(tmp_path)
    roots = [{"host": str(ws), "sandbox": "/work", "kind": "workspace"}]
    first = C.take(str(ws), roots, kind="manual")
    old = tree_of(ws)
    # a second checkpoint reads nothing again: every file's object is looked up (by listing the folder when LISTING_AFTER
    # of a folder were asked one by one)
    monkeypatch.setattr(C, "LISTING_AFTER", listing_after)
    asked = []
    original = C.Store.has
    monkeypatch.setattr(C.Store, "has", lambda self, digest: asked.append(digest) or original(self, digest))
    second = C.take(str(ws), roots, kind="manual")
    assert second["new_bytes"] == 0 and second["files"] == first["files"]
    folders = {}
    for digest in asked:
        folders[digest[:2]] = folders.get(digest[:2], 0) + 1
    assert all(count <= listing_after for count in folders.values()), folders
    if listing_after == 0:
        assert asked == []
    # what the agent does, then the restore puts every byte back
    (ws / "d0/f0.txt").write_text("changed\n")
    (ws / "new.txt").write_text("new\n")
    (ws / "d1/f1.txt").unlink()
    C.restore(second["id"])
    assert tree_of(ws) == old


def test_an_object_the_store_lost_is_read_again_whatever_the_lookup_is(tmp_path, monkeypatch):
    ws = make_workspace(tmp_path, files=6)
    roots = [{"host": str(ws), "sandbox": "/work", "kind": "workspace"}]
    first = C.take(str(ws), roots, kind="manual")
    store = C.store_by_name(first["store"])
    manifest = store.manifest(first["id"])
    entry = next(e for e in manifest["roots"][0]["entries"] if e[0] == "f")
    os.chmod(store.object_path(entry[5]), 0o600)
    os.unlink(store.object_path(entry[5]))
    monkeypatch.setattr(C, "LISTING_AFTER", 0)
    second = C.take(str(ws), roots, kind="manual", prune_after=False)
    assert second["new_bytes"] > 0
    assert store.has(entry[5])


# --- the workspace review --------------------------------------------------------------------------------------------

def watched_workspace(tmp_path):
    ws = tmp_path / "wsr"
    (ws / ".claude").mkdir(parents=True)
    for index in range(5):
        (ws / ".claude" / f"c{index}.md").write_text(f"command {index}\n")
    (ws / "package.json").write_text('{"scripts": {}}\n')
    return ws


def count_opens(monkeypatch):
    opened = []
    original = os.open
    monkeypatch.setattr(os, "open", lambda path, *a, **k: opened.append(str(path)) or original(path, *a, **k))
    return opened


def test_a_review_reads_an_unchanged_file_once(tmp_path, monkeypatch):
    ws = watched_workspace(tmp_path)
    monkeypatch.setattr(R, "_recorded", {})
    monkeypatch.setattr(R, "RACY_NS", -10 ** 10)  # (files written now count as old)
    manifest = R.record([ws])
    opened = count_opens(monkeypatch)
    assert R.compare(manifest, {str(ws): "/work"}) == []
    assert not [path for path in opened if str(ws) in path]


def test_a_review_finds_a_change_that_keeps_size_and_times(tmp_path, monkeypatch):
    ws = watched_workspace(tmp_path)
    monkeypatch.setattr(R, "_recorded", {})
    monkeypatch.setattr(R, "RACY_NS", -10 ** 10)
    manifest = R.record([ws])
    target = ws / ".claude/c2.md"
    before = target.stat()
    target.write_text("command X\n")  # the same size
    os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))  # the same modification time
    changes = R.compare(manifest, {str(ws): "/work"})
    assert [(c["path"], c["change"]) for c in changes] == [(".claude/c2.md", "changed")]
    assert any("command X" in line for line in changes[0]["diff"])


def test_a_file_written_in_the_moment_it_was_read_is_read_again(tmp_path, monkeypatch):
    ws = watched_workspace(tmp_path)
    monkeypatch.setattr(R, "_recorded", {})  # RACY_NS as it is: the files were just written
    manifest = R.record([ws])
    target = ws / "package.json"
    before = target.stat()
    target.write_text('{"scripts": {"x":1}}\n'[:len('{"scripts": {}}\n')])
    os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))
    opened = count_opens(monkeypatch)
    changes = R.compare(manifest, {str(ws): "/work"})
    assert any(path.endswith("package.json") for path in opened)
    assert [c["path"] for c in changes] == ["package.json"]


def test_a_review_without_a_recording_of_this_process_reads_everything(tmp_path, monkeypatch):
    ws = watched_workspace(tmp_path)
    monkeypatch.setattr(R, "_recorded", {})
    manifest = R.record([ws])
    monkeypatch.setattr(R, "_recorded", {})  # (another process)
    opened = count_opens(monkeypatch)
    assert R.compare(manifest, {str(ws): "/work"}) == []
    assert len([path for path in opened if str(ws) in path]) >= 6


# --- the privacy check -----------------------------------------------------------------------------------------------

def test_an_allow_limited_to_paths_covers_as_before():
    rules = P.Rules(patterns=[P.Pattern("tok", P.re.compile(r"secret-\w+"), P.BLOCK, "a token")],
                    allows=[P.Allow("a1", P.re.compile(r"secret-ok"), "fine", "docs/*"),
                            P.Allow("a2", P.re.compile(r"secret-any"), "fine")])
    text = "secret-ok\nsecret-any\nsecret-bad\n"
    for path in ("docs/a.md", "src/a.py"):
        found = [f.line for f in P.scan_text(text, rules, path, lambda n: str(n))]
        expected = [line for line in text.split("\n") if line and P.re.search(r"secret-\w+", line)
                    and not any(allow.covers(path, line) for allow in rules.allows)]
        assert found == expected
    assert [f.line for f in P.scan_text(text, rules, "src/a.py", lambda n: str(n))] == ["secret-ok", "secret-bad"]


def test_the_files_of_one_folder_open_its_way_once(tmp_path, monkeypatch):
    base = tmp_path / "repo"
    (base / "a/b/c").mkdir(parents=True)
    for name in ("one", "two", "three"):
        (base / "a/b/c" / name).write_text(name)
    root = os.open(base, P.DIR_FLAGS)
    try:
        folders = P.OpenFolders(root)
        dirs = []
        original = os.open
        monkeypatch.setattr(os, "open", lambda path, flags, *a, **k: (dirs.append(path) if flags & os.O_DIRECTORY
                                                                    else None) or original(path, flags, *a, **k))
        got = [P.read_in(root, f"a/b/c/{name}", 100, folders) for name in ("one", "two", "three")]
        monkeypatch.setattr(os, "open", original)
        assert got == [(b"one", None), (b"two", None), (b"three", None)]
        assert dirs == ["a", "b", "c"]
        folders.close()
        assert folders.open == {}
    finally:
        os.close(root)


def test_a_folder_that_is_a_link_is_not_followed_and_is_asked_again(tmp_path):
    base = tmp_path / "repo"
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x").write_text("secret")
    base.mkdir()
    (base / "real").mkdir()
    (base / "real/y").write_text("y")
    os.symlink(outside, base / "link")
    root = os.open(base, P.DIR_FLAGS)
    try:
        folders = P.OpenFolders(root)
        assert P.read_in(root, "link/x", 100, folders) == (None, "below a symlink or missing")
        assert P.read_in(root, "link/x", 100, folders) == (None, "below a symlink or missing")
        assert P.read_in(root, "real/y", 100, folders) == (b"y", None)
        assert P.read_in(root, "real/missing", 100, folders) == (None, "missing")
        assert P.read_in(root, "../x", 100, folders) == (None, "invalid path")
        assert P.read_in(root, "real/y", 100) == (b"y", None)  # without a cache as before
    finally:
        folders.close()
        os.close(root)


def test_more_folders_than_the_limit_stay_correct(tmp_path, monkeypatch):
    base = tmp_path / "repo"
    for index in range(10):
        (base / f"d{index}").mkdir(parents=True)
        (base / f"d{index}/f").write_text(str(index))
    root = os.open(base, P.DIR_FLAGS)
    monkeypatch.setattr(P.OpenFolders, "LIMIT", 3)
    try:
        folders = P.OpenFolders(root)
        for index in list(range(10)) + [0, 5]:
            assert P.read_in(root, f"d{index}/f", 10, folders) == (str(index).encode(), None)
            assert len(folders.open) <= 3
    finally:
        folders.close()
        os.close(root)
