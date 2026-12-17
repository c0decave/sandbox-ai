"""The source text of sandbox/runtime.py: runtime.py and the parts it runs in its namespace (runtime_NN_topic.py,
beside it), in the order they run. For a test that holds a line of the runtime's code: the code is in the parts."""
from pathlib import Path

SANDBOX = Path(__file__).resolve().parent.parent / "sandbox"


def runtime_files():
    """runtime.py, then its parts in order."""
    return [SANDBOX / "runtime.py", *sorted(SANDBOX.glob("runtime_[0-9][0-9]_*.py"))]


def runtime_source():
    return "".join(path.read_text() for path in runtime_files())
