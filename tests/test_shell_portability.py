"""The shell scripts that run on a Mac: bash 3.2 and BSD tools (review of install, packaging, update and macOS,
2026-12-11). macOS ships bash 3.2, where "${array[@]}" of an empty array is an "unbound variable" under set -u;
the scripts guard it as ${array[@]+"${array[@]}"}."""
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SHELL_FILES = ["install.sh", "scripts/build_macos_app.sh", "scripts/build_appimage.sh", "scripts/e2e_package.sh",
               "scripts/release_key.sh", "scripts/live_check.sh", "packaging/macos-app", "packaging/macos-cli",
               "packaging/AppRun", "packaging/macos-sign.sh", "sandbox-ai"]
# Arrays that start empty but are assigned a non-empty list before the line that expands them.
FILLED_BEFORE_USE = {("install.sh", "want"), ("install.sh", "commands")}
UNGUARDED = re.compile(r'(?<![+\w])"\$\{([A-Za-z_][A-Za-z0-9_]*)\[@\]\}"')


def without_embedded_python(text):
    """The shell lines: a heredoc of `python3 ... <<'PY'` is Python, not bash."""
    kept, inside = [], False
    for line in text.splitlines():
        if re.search(r"<<-?\s*'?\"?PY'?\"?\s*$", line):
            inside = True
        elif inside and line.strip() == "PY":
            inside = False
        elif not inside:
            kept.append(line)
    return kept


def test_an_array_that_can_be_empty_is_guarded_for_bash_3_2():
    problems = []
    for name in SHELL_FILES:
        path = ROOT / name
        if not path.is_file():
            continue
        text = path.read_text(errors="replace")
        if not re.search(r"^\s*set -[a-z]*u", text, re.M):
            continue
        lines = without_embedded_python(text)
        empty = set()
        for line in lines:
            empty.update(re.findall(r"(?:^|\s)(?:local\s+)?([A-Za-z_][A-Za-z0-9_]*)=\(\)", line))
        for number, line in enumerate(lines, 1):
            if line.lstrip().startswith("#"):
                continue
            for found in UNGUARDED.finditer(line):
                if found[1] in empty and (name, found[1]) not in FILLED_BEFORE_USE:
                    problems.append(f'{name}: "${{{found[1]}[@]}}" starts empty: ${{{found[1]}[@]+"${{{found[1]}[@]}}"}} '
                                    f"({line.strip()[:80]})")
    assert not problems, "\n".join(problems)


def test_the_scripts_parse():
    for name in SHELL_FILES:
        path = ROOT / name
        if path.is_file() and path.read_text(errors="replace").startswith(("#!/usr/bin/env bash", "#!/bin/bash")):
            assert subprocess.run(["bash", "-n", str(path)], capture_output=True).returncode == 0, name
