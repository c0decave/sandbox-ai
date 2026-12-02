"""A file written through a temporary that is made exclusively (O_EXCL) has a temporary of its own name each time.

Review round 2 found that the run's credential files (net.py, secret_env_live.py) were written through a temporary
named by the process id alone: one left by a process that was killed between the open and the rename refused every later
write of a process that got the same id (commit d03bab18). Round 3 found the same in sixteen more writers (the approvals,
the credential references, the end cause, the session archives ...); this test keeps the pattern from coming back: no
temporary of sandbox/*.py is named by the process id alone where it is then opened with O_EXCL, unless the writer
removes a leftover first."""
import re
from pathlib import Path

SANDBOX = Path(__file__).resolve().parents[1] / "sandbox"
TEMPORARY = re.compile(r"^\s*(?P<name>[a-z_]*(?:temp|partial|part|rest|draft|fresh|candidate)[a-z_]*)\s*=\s*.*os\.getpid\(\)")
OWN = re.compile(r"urandom|token_hex|uuid|get_ident")


def offenders(text):
    lines = text.splitlines()
    found = []
    for number, line in enumerate(lines):
        match = TEMPORARY.match(line)
        if not match or OWN.search(line):
            continue
        window = "\n".join(lines[number + 1:number + 13])
        name = match["name"]
        uses = re.search(rf"os\.open\(\s*{name}\b[^\n]*O_EXCL|os\.open\(\s*{name}\b[^\n]*\n[^\n]*O_EXCL", window)
        if not uses:
            uses = re.search(rf"flags\s*=[^\n]*O_EXCL", window) and re.search(rf"os\.open\(\s*{name}\b", window)
        if uses and not re.search(rf"unlink\(\s*{name}\b", window[:uses.start() + 1]):
            found.append(number + 1)
    return found


def test_no_exclusive_temporary_is_named_by_the_process_id_alone():
    bad = {path.name: lines for path in sorted(SANDBOX.glob("*.py")) if (lines := offenders(path.read_text()))}
    assert bad == {}, bad


def test_the_check_sees_the_pattern_it_is_for():
    old = ('    temporary = path.with_name(f".{path.name}.{os.getpid()}")\n'
           '    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)\n')
    assert offenders(old) == [1]
    assert offenders(old.replace("{os.getpid()}", "{os.getpid()}-{os.urandom(4).hex()}")) == []
    assert offenders(old.replace("    fd =", "    os.unlink(temporary)\n    fd =")) == []  # (a leftover removed first)
    assert offenders(old.replace("O_EXCL", "O_TRUNC")) == []  # (opened over a leftover)
