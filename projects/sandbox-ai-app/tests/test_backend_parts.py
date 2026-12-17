"""backend.py was one module of 12300 lines; since 0.2.83 its code is in backend_NN_*.py, run in its namespace
(BACKEND_PARTS). What must stay as it was: every name is still backend.NAME, the code that moved reads backend's own
globals (so a test's monkeypatch.setattr(backend, NAME, ...) reaches it), SandboxAI has each method once, and no part
is a module of its own."""
import ast
import inspect
import subprocess
import sys

from backend_source import MIXINS, PACKAGE, backend_files

from sandbox_ai_app import backend


def test_the_parts_are_exactly_the_files_next_to_backend():
    found = sorted(path.name for path in PACKAGE.glob("backend_[0-9][0-9]_*.py"))
    assert found == list(backend.BACKEND_PARTS), "a part is missing in BACKEND_PARTS (or listed and not there)"
    assert sorted(backend.BACKEND_PARTS) == list(backend.BACKEND_PARTS), "they run in the order of their numbers"


def test_every_part_and_the_head_are_under_the_size_guard():
    for path in backend_files():
        assert len(path.read_text().splitlines()) <= 3000, path.name


def test_every_function_of_the_parts_reads_the_globals_of_backend():
    """A function in its own module would read its own globals, and a patch of backend.NAME would not reach it."""
    functions = [value for value in vars(backend).values()
                 if hasattr(value, "__globals__") and value.__module__ == backend.__name__]
    assert len(functions) > 200 and all(value.__globals__ is vars(backend) for value in functions)
    for cls in (backend.SandboxAI, *MIXINS_OF_SANDBOX_AI):
        for name, value in vars(cls).items():
            function = inspect.unwrap(getattr(value, "__func__", value))  # (through contextmanager and the like)
            if hasattr(function, "__globals__") and function.__module__ == backend.__name__:  # (not a test's stand-in)
                assert function.__globals__ is vars(backend), f"{cls.__name__}.{name}"


MIXINS_OF_SANDBOX_AI = tuple(getattr(backend, name) for name in MIXINS)


def test_sandbox_ai_is_its_three_mixins_and_no_method_is_in_two():
    assert backend.SandboxAI.__mro__[1:-1] == MIXINS_OF_SANDBOX_AI
    seen = {}
    for mixin in MIXINS_OF_SANDBOX_AI:
        for name, value in vars(mixin).items():
            if callable(value) or isinstance(value, (staticmethod, classmethod, property)):
                assert name not in seen, f"{name} is in {seen[name]} and in {mixin.__name__}"
                seen[name] = mixin.__name__
    assert "call" in seen and "mcp_catalog" in seen and "privacy_check" in seen


def test_no_name_is_defined_twice_across_the_parts():
    """The parts are one namespace: a second def of a name would silently replace the first."""
    seen = {}
    for path in backend_files():
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name not in MIXINS:
                assert node.name not in seen, f"{node.name}: {seen[node.name]} and {path.name}"
                seen[node.name] = path.name


def test_a_patch_of_a_global_reaches_a_method_of_another_part(monkeypatch):
    """privacy_check (a part of SandboxAI) uses privacy_check_args (module level, a later part): a patch of
    backend.privacy_check_args reaches it, as it did when both stood in one file."""
    seen = []
    monkeypatch.setattr(backend, "privacy_check_args", lambda *args: seen.append(args) or ["patched"])
    sai = backend.SandboxAI(directory="/nonexistent", runner=lambda *a, **k: None)
    monkeypatch.setattr(backend.SandboxAI, "host_run", lambda self, name, *args, **k: (0, "[]", ""))
    assert sai.privacy_check("h", ["/r"]) == ([], []) and seen == [(["/r"], None, None, False)]


def test_the_parts_are_not_modules_of_their_own():
    """Importing a part alone fails (it is code for backend's namespace); backend does not import it as a module."""
    assert not [name for name in sys.modules if name.startswith("sandbox_ai_app.backend_")]
    done = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(PACKAGE.parent)!r}); import sandbox_ai_app.backend_04_helpers"], capture_output=True,
                          text=True, timeout=60, cwd=str(PACKAGE.parent))
    assert done.returncode != 0 and "NameError" in done.stderr


def test_importing_backend_does_not_import_the_toolkit():
    done = subprocess.run([sys.executable, "-I", "-c",
                           f"import sys; sys.path.insert(0, {str(PACKAGE.parent)!r}); import sandbox_ai_app.backend; print(any(m.startswith('PySide6') for m in sys.modules))"],
                          capture_output=True, text=True, timeout=60, cwd=str(PACKAGE.parent))
    assert done.stdout.strip() == "False", done.stderr
