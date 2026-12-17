"""The built-in kit trailofbits has a Firebase reference that writes the Google API key shape with placeholders (AIza
and X's, one invented example). The privacy check blocks that shape everywhere, and its hook in the sandbox knows only
the built-in rules, so sandbox-ai's own repository could not be pushed from a sandbox. The built-in rules allow exactly
those whole lines of that one file; these tests pin it: no blocking finding in the kit, nothing dead, a real-looking
key or the same lines elsewhere stay blocked. (The key shapes are assembled from pieces: no scanner takes this file
for a key.)"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "sandbox/builtin/kits/trailofbits"
SPEC = importlib.util.spec_from_file_location("sandbox_privacy_trailofbits", ROOT / "sandbox/privacy.py")
privacy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(privacy)

FILE = "sandbox/builtin/kits/trailofbits/skills/firebase-apk-scanner/references/vulnerabilities.md"
PLACEHOLDER = "AIza" + "X" * 35
EXAMPLE = "AIza" + "SyA1B2C3D4E5F6G7H8I9J0K1L2M3N4O5P6Q"
REAL = "AIza" + "SyD4e5F6g7H8i9J0k1L2m3N4o5P6q7R8s9T"
URL = f'  "https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={PLACEHOLDER}"'
HEADER = f'curl -H "x-goog-api-key: {PLACEHOLDER}" \\'


def blocked(path, line):
    return [f.pattern.id for f in privacy.scan_text(line, privacy.builtin_rules(), path, lambda n: n)
            if f.pattern.severity == privacy.BLOCK]


def kit_blocking(rules):
    found = []
    for path in sorted(KIT.rglob("*")):
        if path.is_file() and not path.is_symlink():
            text = privacy.decode(path.read_bytes())
            relative = str(path.relative_to(ROOT))
            for finding in privacy.scan_text(text or "", rules, relative, lambda n, r=relative: f"{r}:{n}"):
                if finding.pattern.severity == privacy.BLOCK:
                    found.append((finding.where, finding.pattern.id))
    return found


def test_the_kit_has_no_blocking_finding_under_the_built_in_rules():
    assert kit_blocking(privacy.builtin_rules()) == []


def test_without_the_allows_the_kit_would_block_so_they_are_needed():
    rules = privacy.builtin_rules()
    rules.allows = []
    assert {pattern for _, pattern in kit_blocking(rules)} == {"google-api-key"}


def test_every_trailofbits_allow_covers_a_line_of_its_file_and_nothing_dead():
    allows = [a for a in privacy.builtin_rules().allows if a.id.startswith("trailofbits")]
    assert len(allows) == 3
    lines = (ROOT / FILE).read_text(encoding="utf-8").split("\n")
    for allow in allows:
        assert allow.path_glob == FILE, allow.id
        assert any(allow.covers(FILE, line) for line in lines), allow.id


def test_the_placeholder_lines_pass_and_a_key_in_the_same_file_stays_blocked():
    assert blocked(FILE, URL) == [] and blocked(FILE, HEADER) == [] and blocked(FILE, f"Example: {EXAMPLE}") == []
    assert blocked(FILE, f"Example: {REAL}") == ["google-api-key"]
    assert blocked(FILE, URL.replace(PLACEHOLDER, REAL)) == ["google-api-key"]
    assert blocked(FILE, f"{HEADER} {REAL}") == ["google-api-key"]  # something appended to an allowed line
    assert blocked(FILE, f"Example: {EXAMPLE} {REAL}") == ["google-api-key"]


def test_the_same_lines_elsewhere_stay_blocked():
    for path in ("sandbox/runtime.py", "sandbox/builtin/kits/trailofbits/skills/gh-cli/SKILL.md",
                 "sandbox/builtin/kits/bughunter/skills/x.md"):
        assert blocked(path, URL) == ["google-api-key"], path
        assert blocked(path, HEADER) == ["google-api-key"], path
