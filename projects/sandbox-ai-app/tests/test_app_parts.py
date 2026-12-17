"""board_view.py, widgets.py ... were modules of 4000 to 9700 lines; since 0.2.83 each is a head and parts
(NAME_NN_topic.py) that part_loader.run_part runs in the head's namespace (backend.py's way: tests/test_backend_parts.py).
What must stay as it was: every name is still module.NAME, the code that moved reads the head's own globals (so a test's
monkeypatch.setattr(module, NAME, ...) reaches it), no name is defined twice across the parts, a part is no module of
its own, and no function of the head or the parts reads a name that exists nowhere."""
import ast
import builtins
import dis
import importlib
import inspect
import subprocess
import sys
import types

import pytest
from backend_source import PACKAGE, SPLIT_MODULES, head_of, is_part_file, skipped_in_walks

MODULES = sorted(SPLIT_MODULES)


def parts_of(module):
    return sorted(PACKAGE.glob(f"{module}_[0-9][0-9]_*.py"))


@pytest.mark.parametrize("module", MODULES)
def test_the_parts_are_exactly_the_files_next_to_the_head(module):
    mod = importlib.import_module(f"sandbox_ai_app.{module}")
    listed = list(getattr(mod, SPLIT_MODULES[module]))
    assert [path.name for path in parts_of(module)] == listed, "a part is missing in the list (or listed and not there)"
    assert listed == sorted(listed), "they run in the order of their numbers"


@pytest.mark.parametrize("module", MODULES)
def test_the_head_and_every_part_are_under_the_size_guard(module):
    for path in [PACKAGE / f"{module}.py", *parts_of(module)]:
        assert len(path.read_text().splitlines()) <= 3000, path.name


@pytest.mark.parametrize("module", MODULES)
def test_the_code_of_the_parts_reads_the_globals_of_the_head(module):
    """A function in a module of its own would read its own globals, and a patch of module.NAME would not reach it."""
    mod = importlib.import_module(f"sandbox_ai_app.{module}")
    seen = 0
    for value in vars(mod).values():
        if not (isinstance(value, type) and value.__module__ == mod.__name__):
            continue
        for name, member in vars(value).items():
            function = inspect.unwrap(getattr(member, "__func__", member)) if not isinstance(member, property) else member.fget
            if isinstance(function, types.FunctionType) and function.__module__ == mod.__name__:
                assert function.__globals__ is vars(mod), f"{value.__name__}.{name}"
                seen += 1
    assert seen > 20


@pytest.mark.parametrize("module", MODULES)
def test_no_name_is_defined_twice_across_the_head_and_the_parts(module):
    """The parts are one namespace: a second def of a name would silently replace the first (and in a class made of
    mixins the one first in the order of the bases would win)."""
    seen, members = {}, {}
    head = ast.parse((PACKAGE / f"{module}.py").read_text())
    mixins = {base.id for node in head.body if isinstance(node, ast.ClassDef) for base in node.bases
              if isinstance(base, ast.Name)}  # (the bases of the head's own classes: the mixins, where there are any)
    for path in [PACKAGE / f"{module}.py", *parts_of(module)]:
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                assert node.name not in seen, f"{node.name}: {seen[node.name]} and {path.name}"
                seen[node.name] = path.name
                if isinstance(node, ast.ClassDef) and node.name in mixins and not node.bases:
                    for item in node.body:
                        if isinstance(item, ast.FunctionDef):
                            assert item.name not in members, f"{item.name}: {members[item.name]} and {node.name}"
                            members[item.name] = node.name


@pytest.mark.parametrize("module", MODULES)
def test_no_function_reads_a_name_that_exists_nowhere(module):
    """What a part needs from the head's imports (the parts import nothing): every global a function reads is in the
    head's namespace or is a builtin - the check pyflakes would make over the one file it was."""
    mod = importlib.import_module(f"sandbox_ai_app.{module}")
    space, missing = vars(mod), {}

    def walk(code, where):
        for ins in dis.get_instructions(code):
            if ins.opname in ("LOAD_GLOBAL", "LOAD_NAME") and ins.argval not in space and not hasattr(builtins, ins.argval):
                missing.setdefault(ins.argval, where)
        for const in code.co_consts:
            if isinstance(const, types.CodeType):
                walk(const, f"{where}.{const.co_name}")

    for value in list(space.values()):
        members = vars(value).values() if isinstance(value, type) and value.__module__ == mod.__name__ else [value]
        for member in members:
            function = member.fget if isinstance(member, property) else getattr(member, "__func__", member)
            if isinstance(function, types.FunctionType) and function.__globals__ is space:
                walk(function.__code__, function.__qualname__)
    assert not missing, missing


def test_the_parts_are_not_modules_of_their_own():
    """Nothing imports a part: it is code for its head's namespace, and a walk over the package's modules skips it."""
    for module in MODULES:
        importlib.import_module(f"sandbox_ai_app.{module}")
    assert not [name for name in sys.modules if name.startswith("sandbox_ai_app.") and is_part_file(name.rpartition(".")[2])]
    for module in MODULES:
        for path in parts_of(module):
            assert is_part_file(path.name) and skipped_in_walks(path.name) and head_of(path.name) == f"{module}.py"
        assert not skipped_in_walks(f"{module}.py") and head_of(f"{module}.py") == f"{module}.py"


@pytest.mark.parametrize("module", MODULES)
def test_importing_the_head_gives_the_same_names_as_one_file(module):
    """A fresh process: the head's namespace has what its parts define (the loader ran them all)."""
    code = (f"import sys; sys.path.insert(0, {str(PACKAGE.parent)!r}); import sandbox_ai_app.{module} as m, ast; "
            f"files = [m.__file__] + [m.__file__.replace('{module}.py', n) for n in m.{SPLIT_MODULES[module]}]; "
            "names = {n.name for f in files for n in ast.parse(open(f).read()).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}; "
            "print(sorted(n for n in names if not hasattr(m, n)))")
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120,
                          cwd=str(PACKAGE.parent))
    assert done.stdout.strip() == "[]", done.stderr
