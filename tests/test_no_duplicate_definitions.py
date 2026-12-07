"""0.2.68: the app's SandboxAI got a second method named `watching`, which silently replaced the command runner's
context manager of that name - every command window failed. No class (and no module) of sandbox-ai or the app defines
a function twice (a property's setter or deleter is no second definition)."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# (every .py below them: sandbox/launcher, the app's lang, scripts - not only the top level; vendored kits are not ours)
FOLDERS = (ROOT / "sandbox", ROOT / "scripts", ROOT / "projects" / "sandbox-ai-app" / "sandbox_ai_app",
           ROOT / "projects" / "sandbox-ai-app" / "scripts")
SECOND = (".setter", ".deleter", ".register", "overload", "typing.overload")


def duplicates(body):
    seen, found = {}, []
    for item in body:
        if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if any(ast.unparse(d).endswith(SECOND) for d in item.decorator_list):
            continue
        if item.name in seen:
            found.append((item.name, seen[item.name], item.lineno))
        seen.setdefault(item.name, item.lineno)
    return found


def test_no_function_is_defined_twice_in_a_class_or_module():
    found = []
    for folder in FOLDERS:
        for path in sorted(folder.rglob("*.py")):
            if "builtin" in path.parts or "__pycache__" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            found += [f"{path.relative_to(ROOT)}: {name} at {first} and {second}"
                      for name, first, second in duplicates(tree.body)]
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    found += [f"{path.relative_to(ROOT)}: {node.name}.{name} at {first} and {second}"
                              for name, first, second in duplicates(node.body)]
    assert not found, "\n".join(found)


def test_the_guard_looks_at_every_folder_it_names():
    """A folder renamed or moved must not leave the guard looking at nothing."""
    assert all(folder.is_dir() and any(folder.rglob("*.py")) for folder in FOLDERS), FOLDERS
