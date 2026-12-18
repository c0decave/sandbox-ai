"""stdlib_names: the standard library's module names on every Python sandbox-ai supports - 3.9 has no
sys.stdlib_module_names (CI of 0.2.84: test_artex's and test_cairn's guards died with AttributeError on 3.9)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stdlib_names  # noqa: E402


def test_the_derived_names_hold_the_standard_library_and_nothing_installed_beside_it():
    names = stdlib_names.derived()
    assert {"sys", "_thread", "json", "ssl", "asyncio", "importlib", "sqlite3", "argparse", "select"} <= names
    assert not names & {"pytest", "_pytest", "pip", "setuptools", "pluggy"}  # (site-packages: never the stdlib)


def test_from_3_10_on_the_derived_names_agree_with_python_s_own_list_on_this_platform():
    own = getattr(sys, "stdlib_module_names", None)
    if own is None:  # 3.9: the derivation is all there is
        assert stdlib_names.stdlib_module_names() == stdlib_names.derived()
        return
    assert stdlib_names.stdlib_module_names() == frozenset(own)
    # What the derivation misses can only be another platform's or frozen into the interpreter (Windows, macOS,
    # Tk, gdbm where not installed): never a module of the folders it reads.
    missing = set(own) - stdlib_names.derived()
    assert all(name.startswith("_") or name in {"nt", "msvcrt", "winreg", "winsound", "msilib", "tkinter", "idlelib",
                                                "turtledemo", "turtle"} for name in missing), missing
