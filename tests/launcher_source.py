"""The source text of sandbox/agent_sandbox.py: the launcher file and the parts it runs in its namespace
(launcher_NN_topic.py, beside it), in the order they run. For a test that holds a line of the launcher's code: the
code is in the parts; the file itself holds the imports, the first constants (__version__) and the loader."""
from pathlib import Path

SANDBOX = Path(__file__).resolve().parent.parent / "sandbox"


def launcher_files():
    """agent_sandbox.py, then its parts in order."""
    return [SANDBOX / "agent_sandbox.py", *sorted(SANDBOX.glob("launcher_[0-9][0-9]_*.py"))]


def launcher_source():
    return "".join(path.read_text() for path in launcher_files())
