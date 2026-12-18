"""stdlib_names: the standard library's module names on every Python sandbox-ai supports - 3.9 has no
sys.stdlib_module_names (CI of 0.2.84: test_artex's and test_cairn's guards died with AttributeError on 3.9)."""
import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stdlib_names  # noqa: E402


def test_the_derived_names_hold_the_standard_library_and_nothing_installed_beside_it():
    names = stdlib_names.derived()
    assert {"sys", "_thread", "json", "ssl", "asyncio", "importlib", "sqlite3", "argparse", "select"} <= names
    assert not names & {"pytest", "_pytest", "pip", "setuptools", "pluggy"}  # (site-packages: never the stdlib)


def test_from_3_10_on_the_derived_names_hold_every_module_of_python_s_own_list_found_in_a_file():
    """The derivation against Python's own list where there is one: every module of that list this interpreter loads
    from a file of its library is in the derived names. What the list names beyond them is another platform's
    (_winapi, msvcrt, _scproxy, ...), frozen into the interpreter (_frozen_importlib) or not built here (_tkinter
    without Tk): never imported by a file that runs in a Linux container's Debian Python."""
    own = getattr(sys, "stdlib_module_names", None)
    if own is None:  # 3.9: the derivation is all there is
        assert stdlib_names.stdlib_module_names() == stdlib_names.derived()
        return
    assert stdlib_names.stdlib_module_names() == frozenset(own)
    derived = stdlib_names.derived()
    in_files = set()
    for name in own - derived:
        try:
            spec = importlib.util.find_spec(name)
        except (ImportError, ValueError):
            continue
        if spec is not None and spec.has_location:
            in_files.add(name)
    assert not in_files, in_files


def test_every_module_the_guarded_files_import_is_in_the_derived_names():
    """What the ARTEX and Cairn guards look for on 3.9: the standard library imports of the files mounted alone."""
    import ast
    sandbox = Path(__file__).resolve().parent.parent / "sandbox"
    for path in ("artex_runtime.py", "cairn_runtime.py", "cairn_relay.py", "pid1.py"):
        tree = ast.parse((sandbox / path).read_text())
        names = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import)
                 for alias in node.names}
        names |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                  and node.module}
        assert names and not names - stdlib_names.derived(), (path, names - stdlib_names.derived())
