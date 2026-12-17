"""A bytecode cache the agent put beside the runtime never runs (security review of 0.2.83).

runtime.py and vpn_runtime.py run their parts in their own namespace. Loaded with SourceFileLoader, a part's code
came from __pycache__ beside it when a .pyc there matched the source's size and time. In the agent's Bubblewrap
sandbox /sandbox was a folder of the writable root: the agent (uid 0 in its namespace) could make
/sandbox/__pycache__ and put a .pyc there, which then ran in the supervisor's processes that start without the agent's
confinement (agent-restart.sh, the relays, the human's shells). Two locks against it:

- In a sandbox or container (the code under /sandbox, /sandbox-browser, /vpn) a part is compiled from its source
  alone: no cache is read, none is written. The launcher on the host keeps its cache (it loads them at every command).
- Bubblewrap mounts /sandbox as its own tmpfs and makes it read-only once everything below it is mounted.
"""
import importlib.util
from importlib._bootstrap_external import _code_to_timestamp_pyc  # what py_compile writes: a valid timestamp .pyc
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("launcher_for_planted_cache", "sandbox/agent_sandbox.py")
rt = s.RUNTIME
vr = load("vpn_runtime_for_planted_cache", "sandbox/vpn_runtime.py")


def plant(folder, name="part_x.py"):
    """FOLDER/NAME saying SOURCE = "source", and beside it a valid cached .pyc saying SOURCE = "planted"."""
    folder.mkdir(parents=True, exist_ok=True)
    source = folder / name
    source.write_text('SOURCE = "source"\n')
    st = source.stat()
    cache = Path(importlib.util.cache_from_source(str(source)))
    cache.parent.mkdir(exist_ok=True)
    cache.write_bytes(bytes(_code_to_timestamp_pyc(compile('SOURCE = "planted"\n', str(source), "exec"),
                                                   st.st_mtime, st.st_size)))
    return source


def run(code):
    scope = {}
    exec(code, scope)
    return scope["SOURCE"]


def test_on_the_host_the_cache_is_used_so_the_planted_file_is_real(tmp_path):
    source = plant(tmp_path / "host")
    for module in (rt, vr):
        assert run(module.part_code(source)) == "planted"  # (what this test plants is what Python would run)


def test_in_a_sandbox_a_part_runs_from_its_source_never_from_a_cache_beside_it(tmp_path, monkeypatch):
    source = plant(tmp_path / "sandbox")
    for module in (rt, vr):
        monkeypatch.setattr(module, "SANDBOX_ROOTS", (str(tmp_path / "sandbox") + "/",))
        assert run(module.part_code(source)) == "source"
    assert not any((tmp_path / "sandbox" / "__pycache__").glob("part_x.*.pyc.*"))  # nothing written beside it


def test_the_roots_are_where_the_containers_have_the_runtime():
    for module in (rt, vr):
        assert set(module.SANDBOX_ROOTS) == {"/sandbox/", "/sandbox-browser/", "/vpn/"}
    assert s.MCP_BRIDGE_PATH.startswith("/sandbox/")
    assert load("browser_for_planted_cache", "sandbox/browser.py").MOUNT + "/" in rt.SANDBOX_ROOTS


def test_in_a_sandbox_the_sibling_module_is_compiled_from_its_source_too(tmp_path, monkeypatch):
    source = plant(tmp_path / "sandbox", "sibling_x.py")
    monkeypatch.setattr(rt, "SANDBOX_ROOTS", (str(tmp_path / "sandbox") + "/",))
    monkeypatch.setattr(rt, "__file__", str(tmp_path / "sandbox" / "runtime.py"))
    monkeypatch.delitem(sys.modules, "sandbox_ai_sibling_x_for_test", raising=False)
    try:
        assert rt.sibling_module("sandbox_ai_sibling_x_for_test", "sibling_x.py").SOURCE == "source"
    finally:
        sys.modules.pop("sandbox_ai_sibling_x_for_test", None)


def test_run_part_takes_the_part_code(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(rt, "part_code", lambda path: seen.append(Path(path).name) or compile("", "x", "exec"))
    rt.RuntimeParts.run_part(rt.PARTS[0])
    monkeypatch.setattr(vr, "part_code", lambda path: seen.append(Path(path).name) or compile("", "x", "exec"))
    vr.VpnRuntimeParts.run_part(vr.VPN_RUNTIME_PARTS[0])
    assert seen == [rt.PARTS[0], vr.VPN_RUNTIME_PARTS[0]]


def mounts(cmd):
    """(option, destination) of each mount of a bwrap command, in order."""
    two = {"--tmpfs", "--dir", "--proc", "--dev", "--remount-ro", "--symlink"}
    three = {"--bind", "--ro-bind", "--dev-bind", "--ro-bind-try", "--bind-try", "--symlink"}
    found, i = [], 0
    while i < len(cmd):
        if cmd[i] in three - {"--symlink"}:
            found.append((cmd[i], cmd[i + 2]))
            i += 3
        elif cmd[i] == "--symlink":
            found.append((cmd[i], cmd[i + 2]))
            i += 3
        elif cmd[i] in two:
            found.append((cmd[i], cmd[i + 1]))
            i += 2
        else:
            i += 1
    return found


def under_sandbox(dest):
    return dest == "/sandbox" or dest.startswith("/sandbox/")


def test_bubblewrap_mounts_sandbox_as_its_own_tmpfs_and_makes_it_read_only_last(tmp_path):
    for extra in ([], ["--gui-vnc", str(tmp_path / "vnc"), "--log-dir", str(tmp_path / "log")]):
        (tmp_path / "vnc").mkdir(exist_ok=True)
        (tmp_path / "log").mkdir(exist_ok=True)
        args = s.parse_args(["codex", "--backend", "bwrap", "--workspace", str(tmp_path), *extra])
        found = mounts(s.bwrap_command(args, tmp_path, tmp_path))
        at = [i for i, (_, dest) in enumerate(found) if under_sandbox(dest)]
        assert found[at[0]] == ("--tmpfs", "/sandbox")  # before anything below it
        assert found[-2:] == [("--remount-ro", "/sandbox"), ("--remount-ro", "/")]  # after every mount
        assert found.count(("--remount-ro", "/sandbox")) == 1


def test_bubblewrap_makes_its_root_read_only_too_so_nothing_is_put_in_etc(tmp_path):
    """The review of the fix above: the rest of Bubblewrap's root (a tmpfs) was writable as well - an
    /etc/ld.so.preload there would load the agent's library into every process the supervisor starts later. The root
    is read-only at the end, as Podman's --read-only has it; what must be writable is a tmpfs or a bind of its own."""
    args = s.parse_args(["codex", "--backend", "bwrap", "--workspace", str(tmp_path)])
    found = mounts(s.bwrap_command(args, tmp_path, tmp_path))
    assert found[-1] == ("--remount-ro", "/")
    for path in ("/tmp", "/var/tmp", "/run", "/workspaces"):
        assert ("--tmpfs", path) in found, path
    assert ("--dir", "/var/tmp") not in found


def test_the_browsers_runtime_loads_runtime_py_and_its_x11_helper_from_their_source(tmp_path):
    browser_runtime = load("browser_runtime_for_planted_cache", "sandbox/browser_runtime.py")
    for name, loader in (("runtime.py", browser_runtime.load_runtime), ("x11_size.py", browser_runtime.load_x11)):
        assert loader(plant(tmp_path / "mount", name)).SOURCE == "source"
