"""The built-in kit osint: its cloud-saas-exposure skill writes the key id of a published AWS account-id decoding (a test
vector, not a credential) in three lines, which the privacy check blocks as an AWS access key id. Its hook in the sandbox
knows only the built-in rules, so sandbox-ai's own repository could not be pushed from a sandbox. The built-in rules allow
exactly those whole lines of that one file; these tests pin it: no blocking finding in the kit, nothing dead, a key in the
same file or the same lines elsewhere stay blocked. (The key shapes are assembled from pieces: no scanner takes this file
for a key.)"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "sandbox/builtin/kits/osint"
SPEC = importlib.util.spec_from_file_location("sandbox_privacy_osint", ROOT / "sandbox/privacy.py")
privacy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(privacy)

FILE = "sandbox/builtin/kits/osint/skills/cloud-saas-exposure/SKILL.md"
VECTOR = "ASIA" + "Y34FZKBOKMUTVV7A"
REAL = "AKIA" + "QWERTYUIOPASDFGH"
USAGE = f'  echo "{VECTOR}" | python3 aws_account_decode.py'
RESULT = f"{VECTOR} -> 609629065308"
PROMPT = f'6. *"Decode the AWS account ID from `{VECTOR}`."* → §7.3–§7.5, test vector `609629065308`.'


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
    found = kit_blocking(rules)
    assert len(found) == 3 and {where.split(":")[0] for where, _ in found} == {FILE}


def test_every_osint_allow_covers_a_line_of_its_file_and_nothing_dead():
    allows = [a for a in privacy.builtin_rules().allows if a.id.startswith("osint")]
    assert len(allows) == 3
    lines = (ROOT / FILE).read_text(encoding="utf-8").split("\n")
    for allow in allows:
        assert allow.path_glob == FILE, allow.id
        assert any(allow.covers(FILE, line) for line in lines), allow.id


def test_the_test_vector_lines_pass_and_a_key_in_the_same_file_stays_blocked():
    for line in (USAGE, RESULT, PROMPT):
        assert blocked(FILE, line) == [], line
        assert blocked(FILE, f"{line} {REAL}"), line  # something appended to an allowed line
    assert blocked(FILE, f"echo {REAL}") and blocked(FILE, USAGE.replace(VECTOR, REAL))


def test_the_same_lines_elsewhere_stay_blocked():
    for path in ("sandbox/runtime.py", "sandbox/builtin/kits/osint/skills/org-attack-surface/SKILL.md"):
        for line in (USAGE, RESULT, PROMPT):
            assert blocked(path, line), (path, line)
