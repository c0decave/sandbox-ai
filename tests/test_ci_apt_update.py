"""The runners' `apt-get update` goes through scripts/ci_apt_update.sh (GitHub CI 0.2.82: the runner image's own
packages.microsoft.com source answered 403 "no longer signed", apt-get update failed with exit 100 and the nanobot live
job with it - nothing of ours is installed from that source). The script leaves such a source out and tries the update
three times."""
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "ci_apt_update.sh"


def run(tmp_path, fails):
    sources = tmp_path / "sources.list.d"
    sources.mkdir()
    (sources / "microsoft-prod.list").write_text("deb [arch=amd64] https://packages.microsoft.com/ubuntu/24.04/prod noble main\n")
    (sources / "ubuntu.sources").write_text("URIs: http://azure.archive.ubuntu.com/ubuntu/\n")
    count = tmp_path / "count"
    fake = tmp_path / "apt-get"
    fake.write_text(f'#!/bin/sh\necho "$@" >> {count}\n[ "$(wc -l < {count})" -gt {fails} ]\n')
    fake.chmod(0o755)
    env = {**os.environ, "APT_SOURCES_DIR": str(sources), "SUDO": "", "APT_GET": str(fake), "CI_APT_DELAY": "0"}
    done = subprocess.run(["sh", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)
    return done, sorted(p.name for p in sources.iterdir()), count.read_text().splitlines() if count.exists() else []


def test_the_microsoft_source_is_left_out_and_the_others_stay(tmp_path):
    done, left, calls = run(tmp_path, 0)
    assert done.returncode == 0, done.stderr
    assert left == ["ubuntu.sources"] and calls == ["update -q"]
    assert "packages.microsoft.com" in done.stdout


def test_a_failed_update_is_tried_three_times_then_fails(tmp_path):
    done, _, calls = run(tmp_path, 2)
    assert done.returncode == 0 and len(calls) == 3
    done, _, calls = run(tmp_path / "x" if (tmp_path / "x").mkdir() is None else tmp_path, 5)
    assert done.returncode != 0 and len(calls) == 3


def test_every_runner_apt_update_of_the_workflows_goes_through_it():
    plain = []
    for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if re.search(r"\bsudo apt-get update\b", line):
                plain.append(f"{path.name}:{number}")
    assert not plain, plain
    # (from the checkout's root whatever the step's working directory: the app's jobs run in projects/sandbox-ai-app)
    uses = [line for path in (ROOT / ".github" / "workflows").glob("*.yml") for line in path.read_text().splitlines()
            if "ci_apt_update.sh" in line]
    assert uses and all("$GITHUB_WORKSPACE/scripts/ci_apt_update.sh" in line for line in uses), uses
    # A one-line `run:` that begins with a quote and goes on after it is no YAML at all: GitHub ran no job of the
    # workflow (CI 0.2.82 (4)). The path has no space: unquoted there.
    broken = [line for line in uses if re.match(r'\s*-?\s*run:\s*"[^"]*"\s*\S', line)]
    assert not broken, broken
