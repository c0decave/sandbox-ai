"""SCAN tests of the weekly bug-class review 2026-12-27, R2-B (GC classes x launcher/CLI + runtime/proxy).

B6 (races, timing): a test that bounds how long something took from above by less than half a second fails on a busy
CI runner (c853820be: the attack-pattern search; tests/test_llm_keepalive.py's "< 0.09 s", tests/test_notify.py's
"< 0.5 s"): bound it in units of what it tells apart (a beat, a timeout of the test's own choosing), never below
MIN_BOUND seconds. The app's tests are R3-B's (its GUI-thread bounds measure the GUI thread's own waits)."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
MIN_BOUND = 0.5
BOUND = re.compile(r"(?:monotonic\(\)\s*-\s*\w+|\b(?:took|elapsed|spent|duration))\s*<\s*"
                   r"(\d*\.\d+|\d+)(?![\d.])(?!\s*[+*/])")


def test_no_test_bounds_a_duration_below_half_a_second():
    found = []
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        if path.name == Path(__file__).name:
            continue
        for number, line in enumerate(path.read_text().splitlines(), 1):
            for match in BOUND.finditer(line.split("  # ")[0]):
                if float(match.group(1)) < MIN_BOUND:
                    found.append(f"{path.name}:{number}: {line.strip()}")
    assert not found, "a duration bounded below half a second fails on a busy CI runner (bound it in the units " \
                      "of what it tells apart):\n" + "\n".join(found)


def test_the_scan_sees_the_pattern():
    assert BOUND.search("assert time.monotonic() - started < 0.09")
    assert BOUND.search("assert took < 0.3, took")
    assert not BOUND.search("assert time.monotonic() - started < 0.25 + 0.5")
