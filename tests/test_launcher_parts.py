"""sandbox/agent_sandbox.py in parts (code maintenance of 0.2.83): the launcher runs the files named in its
LAUNCHER_PARTS (beside it, launcher_NN_topic.py) in its own namespace, as runtime.py does with its parts. Every place
that has agent_sandbox.py has them: they are in the package and the release tree (what git tracks), and CI's nft probe
mounts the whole checkout. The names tests patch (monkeypatch.setattr(s, ...)) are the launcher's own globals, because
a part runs in them."""
import importlib.util
import inspect
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402
from launcher_source import launcher_files  # noqa: E402

home_guard.ensure()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("launcher_for_launcher_parts", "sandbox/agent_sandbox.py")
PARTS = s.LAUNCHER_PARTS


def test_the_parts_are_the_files_beside_agent_sandbox_py():
    found = sorted(path.name for path in SANDBOX.glob("launcher_[0-9][0-9]_*.py"))
    assert list(PARTS) == found and len(PARTS) >= 5  # (in order: the number is the order they run in)
    assert len(set(PARTS)) == len(PARTS)
    assert [path.name for path in launcher_files()] == ["agent_sandbox.py", *PARTS]


def test_no_part_is_a_giant_and_the_launcher_file_is_small():
    for name in ("agent_sandbox.py", *PARTS):
        assert (SANDBOX / name).read_text().count("\n") <= 3000, name


def test_what_other_programs_read_from_the_file_is_in_the_file_itself():
    """The version (install.sh, the pyz, the app, release scripts: a line of the file's first lines) and the table of
    the agents' login files (session_inspect.auth_targets reads its text) are not in a part."""
    text = (SANDBOX / "agent_sandbox.py").read_text()
    assert re.search(r'^__version__ = "[0-9.]+"$', text, re.M)
    assert text.index('__version__ = "') < text.index("LAUNCHER_PARTS = (")
    assert "\nAUTH_TARGETS = {" in text
    assert s.AUTH_TARGETS and all(f'"{value}"' in text for value in s.AUTH_TARGETS.values())


def test_a_part_runs_in_the_namespace_of_the_launcher(tmp_path, monkeypatch):
    monkeypatch.setattr(s, "__file__", str(tmp_path / "agent_sandbox.py"))
    (tmp_path / "launcher_99_fixture.py").write_text("PART_FIXTURE = (__name__, HERE.name, parse_args.__name__)\n")
    s.LauncherParts.run_part("launcher_99_fixture.py")
    assert vars(s).pop("PART_FIXTURE") == (s.__name__, "sandbox", "parse_args")
    with pytest.raises(OSError):
        s.LauncherParts.run_part("launcher_98_missing.py")


def test_every_part_runs_once_in_order(monkeypatch):
    ran = []
    monkeypatch.setattr(s.LauncherParts, "run_part", staticmethod(ran.append))
    s.LauncherParts.run_all()
    assert ran == list(PARTS) == sorted(ran)


def test_functions_of_every_part_have_the_launchers_globals_and_source():
    """What a split would break silently: a moved function reading another module's global, or no source to read."""
    for function in (s.parse_args, s.pod_commands, s.bwrap_command, s.explain_os_error, s.main):
        assert function.__globals__ is vars(s) and function.__module__ == s.__name__
        assert "def " + function.__name__ in inspect.getsource(function)
    assert len({s.parse_args.__code__.co_filename, s.pod_commands.__code__.co_filename,
                s.explain_os_error.__code__.co_filename}) == 3  # (three parts)


def test_a_patched_global_is_seen_by_a_function_of_another_part(monkeypatch):
    monkeypatch.setattr(s, "HERE", Path("/nonexistent-here"))
    assert s.HERE.name == "nonexistent-here" and s.load_helpstyle.__globals__["HERE"] is s.HERE


def test_the_parts_are_in_the_package_and_the_release_tree():
    pyproject = (ROOT / "pyproject.toml").read_text()
    # (setuptools takes every .py of the package; nothing names agent_sandbox.py's files, so nothing names the parts)
    assert "packages = [" in pyproject and "launcher_0" not in pyproject
    tracked = subprocess.run(["git", "ls-files", "sandbox"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    make_dist = load("make_dist_for_launcher_parts", "scripts/make_dist.py")
    release = set(make_dist.release_files())
    for name in PARTS:
        assert f"sandbox/{name}" in tracked and f"sandbox/{name}" in release, name


def test_the_launcher_starts_from_a_read_only_copy_of_the_files_beside_it(tmp_path):
    """What CI's bookworm nft probe does (the checkout mounted read-only, python3 -B -I): the parts are found beside
    the launcher, without a bytecode folder to write."""
    folder = tmp_path / "sandbox"
    folder.mkdir()
    for path in SANDBOX.iterdir():
        if path.is_file():
            shutil.copy(path, folder / path.name)
    code = ("import importlib.util,sys;spec=importlib.util.spec_from_file_location('probe',sys.argv[1]);"
            "m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);print(m.__version__,m.RUNTIME.PROXY_PORT)")
    done = subprocess.run([sys.executable, "-B", "-I", "-c", code, str(folder / "agent_sandbox.py")],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and done.stdout.split()[0] == s.__version__, done.stderr
    (folder / PARTS[3]).unlink()
    done = subprocess.run([sys.executable, "-B", "-I", "-c", code, str(folder / "agent_sandbox.py")],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode != 0 and PARTS[3] in done.stderr
