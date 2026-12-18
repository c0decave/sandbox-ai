"""The start of sandbox/runtime.py as the sandbox has it, for the tests that compare a small module's start with it
(test_agent_helpers_module, test_mcp_bridge_module).

In the sandbox runtime.py's parts are compiled from their source at every start (runtime.part_code under /sandbox/:
no bytecode cache is read there), while the standard library comes from the image's own bytecode. On the host the
parts' cache in the checkout's __pycache__ makes runtime.py start in a few hundredths of a second - and a fresh, empty
pycache_prefix makes every start compile the standard library too, which slows the small module as much as runtime.py
(CI of 0.2.83: the bridge 0.143 s against runtime.py's 0.398 s on Python 3.9). So: runtime.py, its parts and the
modules it loads, copied to a folder without bytecode and started with -B (nothing written beside them); the standard
library's cache is used as in the sandbox. Standard library only."""
from pathlib import Path
import shutil
import subprocess
import sys
import time

SANDBOX = Path(__file__).resolve().parents[1] / "sandbox"


def as_in_the_sandbox(folder):
    """FOLDER (made) with runtime.py, its parts, agent_helpers.py and mcp_bridge.py - no bytecode. The folder."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for path in [SANDBOX / "runtime.py", *sorted(SANDBOX.glob("runtime_[0-9]*.py")), SANDBOX / "agent_helpers.py",
                 SANDBOX / "mcp_bridge.py"]:
        shutil.copy(path, folder / path.name)
    return folder


def best_start(script, *args, stdin=b"", tries=3):
    """The shortest of TRIES starts of SCRIPT with ARGS (seconds): -B -I, the standard library's cache as it is."""
    times = []
    for _ in range(tries):
        began = time.monotonic()
        subprocess.run([sys.executable, "-B", "-I", str(script), *args], input=stdin, capture_output=True, timeout=60)
        times.append(time.monotonic() - began)
    return min(times)


def no_bytecode(folder):
    """Whether nothing was compiled into FOLDER (a start that wrote a cache would measure a warm one next)."""
    return not any(path.name == "__pycache__" or path.suffix == ".pyc" for path in Path(folder).rglob("*"))
