"""The names of Python's standard library modules, for the tests that a file mounted alone into a container imports
nothing else (test_artex, test_cairn): sys.stdlib_module_names from 3.10 on; on 3.9, which sandbox-ai supports and
which lacks it, what the interpreter's own library holds - its built-in modules and the modules and packages of its
stdlib and lib-dynload folders (never site-packages: a third-party module is no part of it there either)."""
import os
import pkgutil
import sys
import sysconfig


def derived():
    """The standard library's top-level module names as this interpreter's folders show them (3.9's fallback)."""
    paths = sysconfig.get_paths()
    folders = {paths["stdlib"], paths["platstdlib"]}
    folders |= {os.path.join(folder, "lib-dynload") for folder in list(folders)}
    found = {module.name for module in pkgutil.iter_modules(sorted(f for f in folders if os.path.isdir(f)))}
    return frozenset(found | set(sys.builtin_module_names))


def stdlib_module_names():
    names = getattr(sys, "stdlib_module_names", None)
    return frozenset(names) if names is not None else derived()
