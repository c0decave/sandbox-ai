"""sandbox/mcp.py in parts (code maintenance of 0.2.83): mcp.py runs the files named in its MCP_PARTS (beside it,
mcp_NN_topic.py) in its own namespace, as runtime.py and the launcher do with theirs. Nothing mounts mcp.py into a
container (it is the host's command: `sandbox-ai mcp`, each connection's watch and each server's log reader run it
from this folder); what loads it loads it by path from the folder that holds the parts too: they are in the package, the
release tree and every copy of the folder. The names tests patch (monkeypatch.setattr(m, ...)) are mcp.py's own
globals, because a part runs in them."""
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
from mcp_source import mcp_files  # noqa: E402

home_guard.ensure()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("mcp_for_mcp_parts", "sandbox/mcp.py")
PARTS = m.MCP_PARTS


def test_the_parts_are_the_files_beside_mcp_py():
    found = sorted(path.name for path in SANDBOX.glob("mcp_[0-9][0-9]_*.py"))
    assert list(PARTS) == found and len(PARTS) >= 4  # (in order: the number is the order they run in)
    assert len(set(PARTS)) == len(PARTS)
    assert [path.name for path in mcp_files()] == ["mcp.py", *PARTS]


def test_no_part_is_a_giant_and_mcp_py_is_small():
    for name in ("mcp.py", *PARTS):
        assert (SANDBOX / name).read_text().count("\n") <= 3000, name


def test_no_container_mounts_or_copies_mcp_py():
    """mcp.py runs on the host only. A mount or copy of it (a line that names it and binds, mounts or copies) would
    need every part beside it too: this fails until the parts are named there as runtime.py's are."""
    for path in SANDBOX.glob("*.py"):
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if '"mcp.py"' in line and any(word in line for word in ("bind", "volume", "mount", "copy", "dst=")):
                pytest.fail(f"{path.name}:{number} binds or copies mcp.py: {line.strip()}")
    for name in ("Containerfile.codex", "Containerfile.browser", "build_image.sh"):
        assert "mcp.py" not in (SANDBOX / name).read_text().replace("agent_mcp.py", "").replace("ssh_mcp.py", "") \
            .replace("browser_mcp.py", ""), name


def test_a_part_runs_in_the_namespace_of_mcp_py(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "__file__", str(tmp_path / "mcp.py"))
    (tmp_path / "mcp_99_fixture.py").write_text("PART_FIXTURE = (__name__, HERE.name, cli.__name__)\n")
    m.McpParts.run_part("mcp_99_fixture.py")
    assert vars(m).pop("PART_FIXTURE") == (m.__name__, "sandbox", "cli")
    with pytest.raises(OSError):
        m.McpParts.run_part("mcp_98_missing.py")


def test_every_part_runs_once_in_order(monkeypatch):
    ran = []
    monkeypatch.setattr(m.McpParts, "run_part", staticmethod(ran.append))
    m.McpParts.run_all()
    assert ran == list(PARTS) == sorted(ran)


def test_functions_of_every_part_have_mcp_pys_globals_and_source():
    """What a split would break silently: a moved function reading another module's global, or no source to read."""
    for function in (m.validated, m.pull_image, m.ensure_running_locked, m.attach_live, m.watch_main, m.cli):
        assert function.__globals__ is vars(m) and function.__module__ == m.__name__
        assert "def " + function.__name__ in inspect.getsource(function)
    assert len({m.validated.__code__.co_filename, m.pull_image.__code__.co_filename,
                m.attach_live.__code__.co_filename, m.watch_main.__code__.co_filename}) >= 3  # (several parts)


def test_a_patched_global_is_seen_by_a_function_of_another_part(monkeypatch):
    monkeypatch.setattr(m, "HERE", Path("/nonexistent-here"))
    assert m.cached_script("mcp.py")[-1] == "/nonexistent-here/mcp.py"
    assert m.watched.__globals__["HERE"] is m.HERE


def test_the_parts_are_in_the_package_and_the_release_tree():
    pyproject = (ROOT / "pyproject.toml").read_text()
    # (setuptools takes every .py of the package; nothing names mcp.py's files, so nothing names the parts)
    assert "packages = [" in pyproject and "mcp_0" not in pyproject
    tracked = subprocess.run(["git", "ls-files", "sandbox"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    make_dist = load("make_dist_for_mcp_parts", "scripts/make_dist.py")
    release = set(make_dist.release_files())
    for name in PARTS:
        assert f"sandbox/{name}" in tracked and f"sandbox/{name}" in release, name


def copy_of_the_folder(tmp_path):
    folder = tmp_path / "sandbox"
    folder.mkdir()
    for path in SANDBOX.iterdir():
        if path.is_file():
            shutil.copy(path, folder / path.name)
    return folder


def test_mcp_py_runs_as_the_watch_and_as_a_loaded_module_from_a_copy_of_the_folder(tmp_path):
    """The two ways it is started: `python -I runcached.py mcp.py --internal-watch ...` (every connection) and by path
    (spec_from_file_location, as presets, wizard, team, browser and main.py do), from a folder without bytecode."""
    folder = copy_of_the_folder(tmp_path)
    watch = [sys.executable, "-B", "-I", str(folder / "runcached.py"), str(folder / "mcp.py"), "--internal-watch", "x"]
    done = subprocess.run(watch, capture_output=True, text=True, timeout=120)
    assert done.returncode == 2 and "usage: mcp.py --internal-watch" in done.stderr, done.stderr
    code = ("import importlib.util,sys;spec=importlib.util.spec_from_file_location('probe',sys.argv[1]);"
            "m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);print(m.cli.__name__,len(m.MCP_PARTS))")
    done = subprocess.run([sys.executable, "-B", "-I", "-c", code, str(folder / "mcp.py")], capture_output=True,
                          text=True, timeout=120)
    assert done.returncode == 0 and done.stdout.split() == ["cli", str(len(PARTS))], done.stderr
    (folder / PARTS[2]).unlink()
    done = subprocess.run([sys.executable, "-B", "-I", "-c", code, str(folder / "mcp.py")], capture_output=True,
                          text=True, timeout=120)
    assert done.returncode != 0 and PARTS[2] in done.stderr
