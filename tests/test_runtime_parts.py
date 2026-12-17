"""sandbox/runtime.py in parts (code maintenance of 0.2.83): runtime.py runs the files named in its PARTS (beside it,
runtime_NN_topic.py) in its own namespace, so every place that has runtime.py must have those files too: the agent's
container (podman), its Bubblewrap sandbox, the browser's container. The parts are in the package (a glob), and a
runtime.py with its siblings only starts from a folder that holds them all."""
import importlib.util
import pytest
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("launcher_for_runtime_parts", "sandbox/agent_sandbox.py")
rt = s.RUNTIME
PARTS = rt.PARTS


def test_the_parts_are_the_files_beside_runtime_py():
    found = sorted(path.name for path in SANDBOX.glob("runtime_[0-9][0-9]_*.py"))
    assert list(PARTS) == found and len(PARTS) >= 10  # (in order: the number is the order they run in)
    assert len(set(PARTS)) == len(PARTS)


def test_no_part_is_a_giant_and_runtime_py_is_small():
    for name in ("runtime.py", *PARTS):
        assert (SANDBOX / name).read_text().count("\n") <= 3000, name


def test_the_agents_container_mounts_every_part_read_only_as_it_does_runtime_py(tmp_path):
    args = s.parse_args(["codex", "--workspace", str(tmp_path)])
    _, run = s.pod_commands(args, "owned-fixture", tmp_path / "session", tmp_path / "home")
    for name in ("runtime.py", *PARTS):
        assert f"type=bind,src={s.HERE / name},dst=/sandbox/{name},ro,nodev,nosuid" in run, name


def test_the_agents_bubblewrap_sandbox_binds_every_part_read_only(tmp_path):
    args = s.parse_args(["codex", "--backend", "bwrap", "--workspace", str(tmp_path)])
    cmd = s.bwrap_command(args, tmp_path, tmp_path)
    for name in ("runtime.py", *PARTS):
        at = cmd.index(f"/sandbox/{name}")
        assert cmd[at - 2:at + 1] == ["--ro-bind", str(s.HERE / name), f"/sandbox/{name}"], name


def test_the_browsers_container_mounts_every_part_beside_runtime_py(tmp_path):
    browser = load("browser_for_runtime_parts", "sandbox/browser.py")
    args = s.parse_args(["codex", "--workspace", str(tmp_path), "--browser"])
    args.control_dir = tmp_path / "runs" / "claude-1234abcd"
    found = {(str(source), dest, mode) for source, dest, mode in browser.mounts(args, tmp_path, s)}
    for name in ("runtime.py", *PARTS):
        assert (str(SANDBOX / name), f"{browser.MOUNT}/{name}", "ro") in found, name


def test_the_parts_are_in_the_package_and_the_source_distribution():
    pyproject = (ROOT / "pyproject.toml").read_text()
    # (setuptools takes every .py of the package; nothing names runtime.py, so nothing needs the parts' names)
    assert "packages = [" in pyproject and "runtime.py" not in pyproject
    tracked = subprocess.run(["git", "ls-files", "sandbox"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert all(f"sandbox/{name}" in tracked for name in PARTS)


def start(folder, *args):
    return subprocess.run([sys.executable, "-I", str(folder / "runtime.py"), *args], capture_output=True, text=True,
                          timeout=60)


def test_runtime_py_starts_from_a_folder_with_its_siblings_only(tmp_path):
    """What the sandbox has at /sandbox: runtime.py, its parts, the two small modules, and nothing else of sandbox/."""
    import shutil
    for name in ("runtime.py", "agent_helpers.py", "mcp_bridge.py", *PARTS):
        shutil.copy(SANDBOX / name, tmp_path / name)
    done = start(tmp_path)
    assert done.returncode == 2 and "internal entry point" in done.stderr


def test_a_missing_part_is_an_error_not_a_runtime_without_its_code(tmp_path):
    import shutil
    for name in ("runtime.py", "agent_helpers.py", "mcp_bridge.py", *PARTS[1:]):
        shutil.copy(SANDBOX / name, tmp_path / name)
    done = start(tmp_path)
    assert done.returncode != 0 and PARTS[0] in done.stderr


def test_a_class_split_over_two_files_is_one_class():
    cls = rt.ProxyServer
    assert cls.__module__ == rt.__name__ and rt.ProxyServerExchange in cls.__mro__
    assert cls.exchange.__globals__ is vars(rt) and cls.__init__.__globals__ is vars(rt)


def test_a_part_runs_in_the_namespace_of_runtime_py(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "__file__", str(tmp_path / "runtime.py"))
    (tmp_path / "runtime_99_fixture.py").write_text("PART_FIXTURE = (__name__, ProxyServer.__name__)\n")
    rt.RuntimeParts.run_part("runtime_99_fixture.py")
    assert vars(rt).pop("PART_FIXTURE") == (rt.__name__, "ProxyServer")
    with pytest.raises(OSError):
        rt.RuntimeParts.run_part("runtime_98_missing.py")


def test_every_part_runs_once_in_order(monkeypatch):
    ran = []
    monkeypatch.setattr(rt.RuntimeParts, "run_part", staticmethod(ran.append))
    rt.RuntimeParts.run_all()
    assert ran == list(rt.PARTS) == sorted(ran)
