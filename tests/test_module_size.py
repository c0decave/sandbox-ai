"""No more giant modules (code maintenance of 0.2.83): a Python file of ours has at most LIMIT lines and stays under
MAX_BYTES (the privacy check of a push reads no file over 1 MiB, so a giant module was pushed unchecked).

The files that were bigger when this guard came are listed in OVER with the size they may still have: they may
shrink, never grow. A file split below LIMIT leaves OVER (the test says so), and a lower number is written in when
one shrinks, so that the room it gave up is not taken again. Vendored kits (sandbox/builtin/kits) are not ours.
"""

import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIMIT = 3000
MAX_BYTES = 1 << 20
VENDORED = "sandbox/builtin/kits/"

# path: the most lines it may have (its size when the guard came, or lower since).
OVER = {
}


def ours():
    """Every tracked Python file of ours: path -> (lines, bytes)."""
    names = subprocess.run(["git", "ls-files", "-z", "*.py"], cwd=ROOT, capture_output=True, check=True).stdout
    sizes = {}
    for name in names.decode().split("\0"):
        path = ROOT / name
        if not name or name.startswith(VENDORED) or not path.is_file():
            continue
        data = path.read_bytes()
        sizes[name] = (data.count(b"\n"), len(data))
    return sizes


def test_no_module_of_ours_is_bigger_than_the_limit():
    too_big = [f"{name}: {lines} lines (at most {LIMIT}: split it)"
               for name, (lines, _) in sorted(ours().items()) if lines > LIMIT and name not in OVER]
    assert not too_big, "\n".join(too_big)


def test_a_module_that_was_big_only_shrinks():
    sizes = ours()
    grown = [f"{name}: {sizes[name][0]} lines, at most {most} (move code out instead of adding it here)"
             for name, most in OVER.items() if name in sizes and sizes[name][0] > most]
    assert not grown, "\n".join(grown)


def test_the_list_of_big_modules_holds_only_big_modules():
    sizes = ours()
    stale = [f"{name}: {'gone' if name not in sizes else f'{sizes[name][0]} lines'} - take it out of OVER"
             for name in OVER if name not in sizes or sizes[name][0] <= LIMIT]
    assert not stale, "\n".join(stale)


def test_no_module_of_ours_is_too_big_for_the_privacy_check():
    too_big = [f"{name}: {size} bytes (the privacy check of a push reads none over {MAX_BYTES})"
               for name, (_, size) in sorted(ours().items()) if size >= MAX_BYTES and name not in OVER]
    assert not too_big, "\n".join(too_big)
