"""What a host of this checkout's version answers to `sandbox-ai AGENT --help`, and the options the app reads from it
(class review R1-11): a test of a start on another host takes these, never every option of the parser - the
launcher's own options are hidden from --help, and a fake that lists them hides the bug of 2026-12-21 (B2.1)."""
import functools
import os
import subprocess
import sys
from pathlib import Path

from sandbox_ai_app import backend


@functools.lru_cache(maxsize=None)
def real_help(agent="claude"):
    """`sandbox-ai AGENT --help` of this checkout's launcher: what a host of the same version answers."""
    home = os.environ.get("SANDBOX_AI_HOME") or str(Path(backend.__file__).resolve().parents[3])
    done = subprocess.run([sys.executable, str(Path(home) / "sandbox" / "main.py"), agent, "--help"],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and "--workspace" in done.stdout, done.stderr[-500:]
    return done.stdout


def same_version_options(agent="claude"):
    """The options the app reads from a same-version host's --help (backend.help_options), a new set each call."""
    return set(backend.help_options(real_help(agent)))
