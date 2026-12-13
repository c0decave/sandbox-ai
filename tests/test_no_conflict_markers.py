"""No file git tracks holds a merge's conflict markers: a resolved-by-hand merge of the append-only language files left
one in sandbox/web/lang/pl.js (0.2.78), which broke the Polish web interface until a test that loads it ran."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = re.compile(rb"^(<<<<<<< |>>>>>>> |=======$)", re.M)
TEXT = {".py", ".js", ".json", ".html", ".css", ".sh", ".toml", ".yml", ".yaml", ".in", ".txt", ".cfg", ".ini", ".nft",
        ".service", ".desktop", ".plist", ".xml", ".svg", ".ts", ".rs", ".go", ".java", ".kt", ".c", ".h", ".spec"}


def tracked():
    names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.split(b"\0")
    return [ROOT / name.decode() for name in names if name and Path(name.decode()).suffix in TEXT]


def test_no_tracked_file_holds_a_conflict_marker():
    found = []
    for path in tracked():
        try:
            data = path.read_bytes()
        except OSError:
            continue
        for match in MARKER.finditer(data):
            line = data.count(b"\n", 0, match.start()) + 1
            found.append(f"{path.relative_to(ROOT)}:{line}")
    assert found == [], "resolve the merge (an append-only language file: keep both sides)"


def test_the_check_finds_a_marker():
    assert MARKER.search(b'  "a": "b",\n<<<<<<< HEAD\n  "c": "d",\n=======\n  "e": "f",\n>>>>>>> branch\n})')
    assert not MARKER.search(b"# ======= a ruler in a comment\nx = '<<<<<<<'\n")
