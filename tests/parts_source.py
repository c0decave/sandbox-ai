"""The source text of the modules split into parts (code maintenance of 0.2.83): sandbox/starts.py, llm.py, approvals.py
and webui.py each run the files beside them (starts_NN_topic.py, ...) in their own namespace, in order. For a test that
holds a line of such a module's code: the code is in the parts; the file itself holds the documentation, the imports,
the first constants and the loader."""
from pathlib import Path

SANDBOX = Path(__file__).resolve().parent.parent / "sandbox"


def module_files(name):
    """NAME.py, then its parts in order."""
    return [SANDBOX / f"{name}.py", *sorted(SANDBOX.glob(f"{name}_[0-9][0-9]_*.py"))]


def module_source(name):
    return "".join(path.read_text() for path in module_files(name))
