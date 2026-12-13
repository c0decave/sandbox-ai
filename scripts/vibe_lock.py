#!/usr/bin/env python3
"""Make sandbox/Containerfile.vibe.lock: the hash-pinned Python dependencies of the reviewed Mistral Vibe release.

  scripts/vibe_lock.py [--out FILE]

Mistral Vibe (mistralai/mistral-vibe, PyPI mistral-vibe) pins every one of its dependencies to an exact version in its
package metadata, and its wheel carries the terminal client (a Rust program) and the Rust harness' native module, so
the image takes wheels only. uv resolves the reviewed release (sandbox/vibe.py: VERSION; docs/VIBE_REVIEW.md) from
pypi.org with every file published on or before CUTOFF (sandbox-ai's rule: third-party releases at least 14 days old
when they are taken in) and writes each requirement with the SHA-256 of every file PyPI has for it. Only the
requirements that apply to Linux (x86_64 and aarch64) on CPython 3.14 are kept (the filters are hermes_lock.py's), so
the image's `uv pip install --require-hashes --no-build` never meets one it cannot hash or would have to build. Needs
uv and the packaging module; runs no code of Mistral Vibe's.
"""
import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "sandbox" / "Containerfile.vibe.lock"
PYTHON = "3.14"
VERSION = "3.1.5"  # sandbox/vibe.py: VERSION
# The newest day a file may be published: 14 days before the release was taken in (2026-12-12).
CUTOFF = "2026-11-28T00:00:00Z"
HEADER = f"""\
# Mistral Vibe's Python dependencies, hash-pinned: the image installs exactly these
# (uv pip install --require-hashes --no-build) from pypi.org. Made by scripts/vibe_lock.py: mistral-vibe {VERSION}
# (sandbox/vibe.py: VERSION; docs/VIBE_REVIEW.md), resolved by uv from files published on or before {CUTOFF[:10]},
# Linux on CPython {PYTHON} only. Do not edit by hand: a new release is reviewed, then this is made anew.
"""


def hermes_lock():
    """scripts/hermes_lock.py: the requirement filters (blocks, applies, keep), shared."""
    spec = importlib.util.spec_from_file_location("hermes_lock", Path(__file__).resolve().parent / "hermes_lock.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.HEADER = HEADER
    module.PLATFORMS = [{"python_version": PYTHON, "python_full_version": PYTHON + ".0",
                         "implementation_name": "cpython",
                         "platform_python_implementation": "CPython", "sys_platform": "linux", "os_name": "posix",
                         "platform_system": "Linux", "platform_machine": machine, "platform_release": "6.12.0"}
                        for machine in ("x86_64", "aarch64")]
    return module


def compile_requirements():
    """uv's resolution of mistral-vibe==VERSION, every requirement with its hashes."""
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "requirements.in"
        source.write_text(f"mistral-vibe=={VERSION}\n")
        command = ["uv", "pip", "compile", str(source), "--universal", "--generate-hashes",
                   "--python-version", PYTHON, "--exclude-newer", CUTOFF, "--index-url", "https://pypi.org/simple",
                   "--only-binary", ":all:", "--no-header", "--no-annotate", "--quiet"]
        return subprocess.run(command, check=True, capture_output=True, text=True,
                              env={**os.environ, "UV_NO_CONFIG": "1",
                                   "UV_CACHE_DIR": str(Path(directory) / "cache")}).stdout


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    text = hermes_lock().keep(compile_requirements())
    if f"mistral-vibe=={VERSION}" not in text:
        raise SystemExit(f"mistral-vibe=={VERSION} is not in the resolution")
    args.out.write_text(text)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
