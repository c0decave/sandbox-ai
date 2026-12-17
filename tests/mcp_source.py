"""The source text of sandbox/mcp.py: mcp.py and the parts it runs in its namespace (mcp_NN_topic.py, beside it), in
the order they run. For a test that holds a line of the MCP command's code: the code is in the parts; the file itself
holds the documentation, the imports, the first constants and the loader."""
from pathlib import Path

SANDBOX = Path(__file__).resolve().parent.parent / "sandbox"


def mcp_files():
    """mcp.py, then its parts in order."""
    return [SANDBOX / "mcp.py", *sorted(SANDBOX.glob("mcp_[0-9][0-9]_*.py"))]


def mcp_source():
    return "".join(path.read_text() for path in mcp_files())
