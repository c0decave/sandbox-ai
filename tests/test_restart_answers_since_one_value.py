"""Review 2026-12-21 r5 I1: the release from which a host takes the answers of a restart (RESTART_ANSWERS_SINCE) is
written three times - the CLI's hosts.py, the web's webui_01 and the desktop app's backend.py. A copy left behind at a
merge treats new hosts as older (their answers dropped, a wrong "is older" notice): they are one value."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COPIES = ("sandbox/hosts.py", "sandbox/webui_01_users_pages_checks.py",
          "projects/sandbox-ai-app/sandbox_ai_app/backend.py")


def value(path):
    for node in ast.parse((ROOT / path).read_text()).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "RESTART_ANSWERS_SINCE" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{path}: no RESTART_ANSWERS_SINCE")


def test_the_three_copies_of_the_restart_answers_release_are_one_value():
    values = {path: value(path) for path in COPIES}
    assert len(set(values.values())) == 1, values
    assert all(isinstance(v, tuple) and len(v) == 3 for v in values.values())
