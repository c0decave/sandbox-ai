"""starts.py, llm.py, approvals.py and webui.py in parts (code maintenance of 0.2.83): each runs the files named in its
NAME_PARTS (beside it, NAME_NN_topic.py) in its own namespace, as runtime.py, the launcher and mcp.py do. Nothing mounts
them into a container (they are the host's commands and libraries, loaded by path from the folder that holds the parts
too: the package, the release tree and every copy of the folder have them). The names tests patch
(monkeypatch.setattr(module, ...)) are the module's own globals, because a part runs in them."""
import ast
import importlib.util
import inspect
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402
from parts_source import module_files  # noqa: E402

home_guard.ensure()

# module: (the tuple of its parts, the class that loads them, a global of the module a test patches)
SPLIT = {"starts": ("STARTS_PARTS", "StartsParts", "HERE"), "approvals": ("APPROVALS_PARTS", "ApprovalsParts", "HERE"),
         "llm": ("LLM_PARTS", "LlmParts", "HERE"), "webui": ("WEBUI_PARTS", "WebuiParts", "HERE"),
         "vpn_runtime": ("VPN_RUNTIME_PARTS", "VpnRuntimeParts", "TABLE"),
         "sessions": ("SESSIONS_PARTS", "SessionsParts", "HERE"),
         "net": ("NET_PARTS", "NetParts", "HERE"), "vpn": ("VPN_PARTS", "VpnParts", "HERE"),
         "activity": ("ACTIVITY_PARTS", "ActivityParts", "HERE"),
         "bridge": ("BRIDGE_PARTS", "BridgeParts", "HERE"), "hosts": ("HOSTS_PARTS", "HostsParts", "HERE")}
# Run in a container: its parts are mounted beside it (the mount lists are held by tests/test_vpn_runtime_parts.py).
IN_CONTAINER = {"vpn_runtime"}
LOADED = {}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def module_of(name):
    if name not in LOADED:
        LOADED[name] = load(f"{name}_for_core_parts", f"sandbox/{name}.py")
    return LOADED[name]


def parts_of(name):
    return getattr(module_of(name), SPLIT[name][0])


every = pytest.mark.parametrize("name", sorted(SPLIT))


@every
def test_the_parts_are_the_files_beside_the_module(name):
    found = sorted(path.name for path in SANDBOX.glob(f"{name}_[0-9][0-9]_*.py"))
    parts = parts_of(name)
    assert list(parts) == found and len(parts) >= 2  # (in order: the number is the order they run in)
    assert len(set(parts)) == len(parts)
    assert [path.name for path in module_files(name)] == [f"{name}.py", *parts]


@every
def test_no_part_is_a_giant_and_the_module_file_is_small(name):
    for file in (f"{name}.py", *parts_of(name)):
        assert (SANDBOX / file).read_text().count("\n") <= 3000, file


@pytest.mark.parametrize("name", sorted(set(SPLIT) - IN_CONTAINER))
def test_no_container_mounts_or_copies_the_module(name):
    """It runs on the host only. A mount or copy of it (a line that names it and binds, mounts or copies) would need
    every part beside it too: this fails until the parts are named there as runtime.py's are."""
    for path in SANDBOX.glob("*.py"):
        for number, line in enumerate(path.read_text().splitlines(), 1):
            # (a load by path, spec_from_file_location, finds the parts beside it: no mount, whatever its name says)
            if f'"{name}.py"' in line and "spec_from_file_location" not in line and any(
                    word in line for word in ("bind", "volume", "mount", "copy", "dst=")):
                pytest.fail(f"{path.name}:{number} binds or copies {name}.py: {line.strip()}")
    for file in ("Containerfile.codex", "Containerfile.browser", "build_image.sh"):
        text = (SANDBOX / file).read_text()
        assert f"/{name}.py" not in text and f" {name}.py" not in text, file


@every
def test_a_part_runs_in_the_namespace_of_the_module(name, tmp_path, monkeypatch):
    m = module_of(name)
    loader = getattr(m, SPLIT[name][1])
    monkeypatch.setattr(m, "__file__", str(tmp_path / f"{name}.py"))
    glob = SPLIT[name][2]
    (tmp_path / f"{name}_99_fixture.py").write_text(f"PART_FIXTURE = (__name__, repr({glob}))\n")
    loader.run_part(f"{name}_99_fixture.py")
    assert vars(m).pop("PART_FIXTURE") == (m.__name__, repr(getattr(m, glob)))
    with pytest.raises(OSError):
        loader.run_part(f"{name}_98_missing.py")


@every
def test_every_part_runs_once_in_order(name, monkeypatch):
    m = module_of(name)
    loader = getattr(m, SPLIT[name][1])
    ran = []
    monkeypatch.setattr(loader, "run_part", staticmethod(ran.append))
    loader.run_all()
    assert ran == list(parts_of(name)) == sorted(ran)


def top_functions(m, file):
    """The functions of a part, first to last: those of its module level, else (a part that holds only a class, the
    mixin of an Api) the methods of its classes."""
    found = []
    for node in ast.parse((SANDBOX / file).read_text()).body:
        if isinstance(node, ast.FunctionDef):
            found.append(getattr(m, node.name))
        elif isinstance(node, ast.ClassDef):
            found += [getattr(getattr(m, node.name), inner.name) for inner in node.body if isinstance(inner, ast.FunctionDef)]
    return found


@every
def test_functions_of_every_part_have_the_modules_globals_and_source(name):
    """What a split would break silently: a moved function reading another module's global, or no source to read."""
    m = module_of(name)
    files = set()
    for file in parts_of(name):
        found = top_functions(m, file)
        assert found, file
        for function in (inspect.unwrap(found[0]), inspect.unwrap(found[-1])):  # (unwrap: a contextmanager's)
            assert function.__globals__ is vars(m) and function.__module__ == m.__name__
            assert "def " + function.__name__ in inspect.getsource(function)
            files.add(function.__code__.co_filename)
    assert len(files) >= 2 * len(parts_of(name)) - 1 or len(files) >= len(parts_of(name))  # (every part)


@every
def test_a_patched_global_is_seen_by_a_function_of_another_part(name, monkeypatch):
    m = module_of(name)
    glob = SPLIT[name][2]
    monkeypatch.setattr(m, glob, Path("/nonexistent-here"))
    for file in parts_of(name):
        assert top_functions(m, file)[0].__globals__[glob] is getattr(m, glob)


@every
def test_the_parts_are_in_the_package_and_the_release_tree(name):
    pyproject = (ROOT / "pyproject.toml").read_text()
    # (setuptools takes every .py of the package; nothing names the module's files, so nothing names the parts)
    assert "packages = [" in pyproject and f"{name}_0" not in pyproject
    tracked = subprocess.run(["git", "ls-files", "sandbox"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    make_dist = load("make_dist_for_core_parts", "scripts/make_dist.py")
    release = set(make_dist.release_files())
    for file in parts_of(name):
        assert f"sandbox/{file}" in tracked and f"sandbox/{file}" in release, file


def copy_of_the_folder(tmp_path):
    folder = tmp_path / "sandbox"
    folder.mkdir()
    for path in SANDBOX.iterdir():
        if path.is_file():
            shutil.copy(path, folder / path.name)
    return folder


@every
def test_the_module_loads_by_path_from_a_copy_of_the_folder_and_needs_every_part(name, tmp_path):
    """The way everything loads it (spec_from_file_location, as main.py, wizard, team, net ... do), from a folder
    without bytecode, with -B -I as CI's read-only checkout does; a part missing is an error naming it."""
    folder = copy_of_the_folder(tmp_path)
    constant = SPLIT[name][0]
    code = ("import importlib.util,sys;spec=importlib.util.spec_from_file_location('probe',sys.argv[1]);"
            f"m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);print(len(m.{constant}))")
    parts = parts_of(name)
    done = subprocess.run([sys.executable, "-B", "-I", "-c", code, str(folder / f"{name}.py")], capture_output=True,
                          text=True, timeout=120)
    assert done.returncode == 0 and done.stdout.split() == [str(len(parts))], done.stderr
    (folder / parts[1]).unlink()
    done = subprocess.run([sys.executable, "-B", "-I", "-c", code, str(folder / f"{name}.py")], capture_output=True,
                          text=True, timeout=120)
    assert done.returncode != 0 and parts[1] in done.stderr
