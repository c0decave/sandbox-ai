"""The ad-hoc signature step of scripts/build_macos_app.sh (packaging/macos-sign.sh), run with a stand-in codesign.

Apple silicon kills an unsigned arm64 app, so a failed signature must stop the build there; Intel runs unsigned code
(see the file's comment for the sources), so there it stays a warning."""
from pathlib import Path
import os
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/build_macos_app.sh"


def run_step(tmp_path, arch, codesign_exits):
    """ad_hoc_sign through bash, with die and note as the build script defines them; returns (result, calls)."""
    fake = tmp_path / "fakebin"
    fake.mkdir(exist_ok=True)
    calls = tmp_path / "codesign.calls"
    (fake / "codesign").write_text(
        f'#!/bin/bash\necho "$*" >> {calls}\n[[ {codesign_exits} == 0 ]] || echo "codesign: stand-in failure" >&2\nexit {codesign_exits}\n')
    (fake / "codesign").chmod(0o755)
    script = f'''set -euo pipefail
die() {{ echo "build_macos_app: $*" >&2; exit 1; }}
note() {{ echo "build_macos_app: $*" >&2; }}
. "{ROOT}/packaging/macos-sign.sh"
ad_hoc_sign "{tmp_path}/sandbox-ai.app" {arch} "{tmp_path}/codesign.log"
echo CONTINUED
'''
    result = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                            env={"PATH": f"{fake}:/usr/bin:/bin", "HOME": str(tmp_path)})
    return result, calls.read_text() if calls.exists() else ""


@pytest.mark.parametrize("arch", ["arm64", "x86_64"])
def test_a_good_signature_goes_on(tmp_path, arch):
    result, calls = run_step(tmp_path, arch, 0)
    assert result.returncode == 0 and "CONTINUED" in result.stdout, result.stderr
    assert calls.strip() == f"--force --deep --sign - {tmp_path}/sandbox-ai.app"


def test_a_failed_signature_stops_the_build_on_apple_silicon(tmp_path):
    result, calls = run_step(tmp_path, "arm64", 1)
    assert result.returncode != 0
    assert "CONTINUED" not in result.stdout, "the disk image must not be built from an unsigned arm64 app"
    assert "ad-hoc signing failed" in result.stderr and "does not run on Apple silicon" in result.stderr
    assert "codesign: stand-in failure" in result.stderr, "codesign's own message is shown"


def test_a_failed_signature_only_warns_on_intel(tmp_path):
    result, calls = run_step(tmp_path, "x86_64", 1)
    assert result.returncode == 0 and "CONTINUED" in result.stdout
    assert "ad-hoc signing failed" in result.stderr and "codesign: stand-in failure" in result.stderr


def test_the_build_script_signs_through_that_step_with_its_architecture():
    text = SCRIPT.read_text()
    assert '. "$root/packaging/macos-sign.sh"' in text
    assert 'ad_hoc_sign "$app" "$arch"' in text
    assert "codesign --force" not in text, "no second, lenient codesign call in the script"
    assert os.access(ROOT / "packaging/macos-sign.sh", os.R_OK)
