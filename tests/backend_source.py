"""The source text of the desktop app's backend (projects/sandbox-ai-app/sandbox_ai_app/backend.py): the module's head
and the parts (backend_NN_*.py) that run in its namespace, in order. For a test that holds a line of the app's code."""
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "projects/sandbox-ai-app/sandbox_ai_app"


def backend_files():
    return [PACKAGE / "backend.py", *sorted(PACKAGE.glob("backend_[0-9][0-9]_*.py"))]


def backend_source():
    return "".join(path.read_text(encoding="utf-8") for path in backend_files())
