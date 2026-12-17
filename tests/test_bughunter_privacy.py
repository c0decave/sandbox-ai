"""The built-in kit bughunter vendors a secret scanner's own rules (the header lines of private keys as the scanner's
regexes and as a table of them, a placeholder service-account key, the AWS documentation's example key id). The privacy
check blocks those shapes everywhere - and its hook in the sandbox knows only the built-in rules (your own rule files
never enter the sandbox), so sandbox-ai's own repository could not be pushed from a sandbox (user 2026-12-02: the
built-in rules allow them, path-limited and line by line).

These tests pin it: the kit has no blocking finding under the built-in rules alone; every built-in allow covers whole
lines of the kit only - a real key's header line, a real key in a service-account file, a token appended to an allowed
line, the same line elsewhere stay blocked; and no allow is dead. A new vendored file or another shape blocks a public
push again and must be looked at (then BUILTIN_ALLOWS and these tests are changed on purpose)."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "sandbox/builtin/kits/bughunter"
SPEC = importlib.util.spec_from_file_location("sandbox_privacy_bughunter", ROOT / "sandbox/privacy.py")
privacy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(privacy)

KIT_FILE = "sandbox/builtin/kits/bughunter/skills/offensive-osint/scripts/secret_scan.py"
HEADER = "-----BEGIN " + "RSA PRIVATE KEY-----"  # (assembled: no scanner takes this file for a key)
EXAMPLE_ID = "AKIA" + "IOSFODNN7EXAMPLE"
TOKEN = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"


def kit_lines():
    for path in sorted(KIT.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        text = privacy.decode(path.read_bytes())
        if text is not None:
            yield str(path.relative_to(ROOT)), text


def blocking(rules):
    found = []
    for relative, text in kit_lines():
        for finding in privacy.scan_text(text, rules, relative, lambda n, r=relative: f"{r}:{n}"):
            if finding.pattern.severity == privacy.BLOCK:
                found.append((finding.where, finding.pattern.id))
    return found


def blocked(path, line):
    return [f.pattern.id for f in privacy.scan_text(line, privacy.builtin_rules(), path, lambda n: n)
            if f.pattern.severity == privacy.BLOCK]


def test_the_kit_has_no_blocking_finding_under_the_built_in_rules():
    assert blocking(privacy.builtin_rules()) == []


def test_without_the_built_in_allows_the_kit_would_block_so_they_are_needed():
    rules = privacy.builtin_rules()
    rules.allows = []
    assert blocking(rules), "the scanner's rule shapes are gone: drop BUILTIN_ALLOWS and these tests"


def test_every_built_in_allow_covers_a_line_of_the_kit_and_nothing_dead():
    allows = [a for a in privacy.builtin_rules().allows if a.id.startswith("bughunter")]
    assert allows
    for allow in allows:
        assert allow.path_glob and allow.path_glob.startswith("sandbox/builtin/kits/bughunter/"), allow.id
        assert any(allow.covers(path, line) for path, text in kit_lines() for line in text.split("\n")), allow.id


def test_a_real_key_in_the_kit_stays_blocked():
    assert blocked(KIT_FILE, HEADER) == ["private-key"]
    assert blocked(KIT_FILE, f'    "{HEADER}"') == ["private-key"]
    assert blocked("sandbox/builtin/kits/bughunter/skills/x/sa.json",
                   '  "private_key": "-----BEGIN ' + 'PRIVATE KEY-----\\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC",') \
        == ["private-key"]
    assert blocked(KIT_FILE, "AKIA" + "Q3EGRVQXJ7ABCDEF") == ["aws-access-key-id"]


def test_an_allowed_line_with_something_appended_stays_blocked():
    line = f'    ("RSA_PRIVKEY",          SEV_CRITICAL, "private_key", r"{HEADER}"),'
    assert blocked(KIT_FILE, line) == []
    assert sorted(blocked(KIT_FILE, f"{line}  # {TOKEN}")) == ["github-token", "private-key"]
    example = f'  echo "{EXAMPLE_ID}" | python3 secret_scan.py'
    assert blocked(KIT_FILE, example) == []
    assert blocked(KIT_FILE, f"{example} {TOKEN}") != []


def test_the_same_lines_outside_the_kit_stay_blocked():
    line = f'    ("RSA_PRIVKEY",          SEV_CRITICAL, "private_key", r"{HEADER}"),'
    for path in ("sandbox/runtime.py", "sandbox/builtin/kits/hyperframes/skills/a/x.py", "bughunter/secret_scan.py"):
        assert blocked(path, line) == ["private-key"], path
        assert blocked(path, f'  echo "{EXAMPLE_ID}" | python3 secret_scan.py') == ["aws-access-key-id"], path


def test_the_same_content_at_a_path_no_allow_covers_is_checked_there(tmp_path):
    """Review 2026-12-02 r5-2: a pushed content was checked once, at the first of its paths - the same allowed lines at
    another path (the kit's file copied to tests/, or a rule file's path_glob fixture copied to src/) were never
    reported there. Each path is checked."""
    import subprocess
    line = '    ("RSA_KEY", SEV_CRITICAL, "private_key", r"' + HEADER + '"),\n'
    for relative in (KIT_FILE, "tests/copied.py"):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(line)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null",
           "-C", str(tmp_path)]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
    report = privacy.Report("x")
    privacy.scan_commits(privacy.Git(tmp_path), privacy.builtin_rules(), ["HEAD"], report, [10 ** 9])
    where = [finding.where for finding in report.findings if finding.pattern.severity == privacy.BLOCK]
    assert where and all(entry.startswith("tests/copied.py:") for entry in where), where
