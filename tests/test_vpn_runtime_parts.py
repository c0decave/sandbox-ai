"""sandbox/vpn_runtime.py in parts (code maintenance of 0.2.83): vpn_runtime.py runs the files named in its
VPN_RUNTIME_PARTS (beside it, vpn_runtime_NN_topic.py) in its own namespace. It runs INSIDE the VPN and the Tor container
(python3 -I /vpn/vpn_runtime.py), where only what the launcher mounts is: every container this launcher makes for it
(`serve`, `check`, the MCP server's, the remote engine's baseline) must have every part beside it at /vpn, and the
runtime must start from a folder that holds only its parts. The loader checks are in tests/test_core_parts.py."""
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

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


rt = load("vpn_runtime_for_parts", "sandbox/vpn_runtime.py")
v = load("vpn_for_runtime_parts", "sandbox/vpn.py")
PARTS = rt.VPN_RUNTIME_PARTS


def mounted(command):
    """{file: True} for every runtime file the command binds read-only under /vpn."""
    found = {}
    for name in ("vpn_runtime.py", *PARTS):
        found[name] = f"type=bind,src={SANDBOX / name},dst=/vpn/{name},ro" in command
    return found


def test_the_vpn_and_the_tor_container_mount_the_runtime_and_every_part():
    for kind in ("wireguard", "tor"):
        for options in ({}, {"pod": "agent-x"}, {"lend": ("lender", "run-0123456789ab")}):
            command = v.container_command(["podman"], "agent-x-vpn", {"name": "corp", "type": kind}, **options)
            assert all(mounted(command).values()), (kind, options, mounted(command))
            assert command[-3:-1] == ["-I", "/vpn/vpn_runtime.py"]


def test_the_baseline_container_of_a_remote_engine_mounts_every_part():
    commands = []

    class Done:
        returncode, stdout, stderr = 0, "{}", ""

    v.host_baseline({}, podman=["podman", "--remote", "--url", "ssh://x"],
                    run=lambda command, **kwargs: commands.append(command) or Done())
    assert commands and all(mounted(commands[0]).values())


def test_the_mount_list_is_the_runtime_and_the_parts_beside_it():
    assert v.runtime_parts() == list(PARTS)
    arguments = v.runtime_mounts()
    assert arguments[::2] == ["--mount"] * (len(PARTS) + 1) and len(arguments) == 2 * (len(PARTS) + 1)


def test_no_other_file_mounts_vpn_runtime_py_alone():
    """A mount of vpn_runtime.py that names no parts would start a container that cannot run (the part missing)."""
    for path in SANDBOX.glob("*.py"):
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if "dst=/vpn/" in line and not line.strip().startswith("mounts +="):
                raise AssertionError(f"{path.name}:{number} mounts into /vpn by itself: {line.strip()}")


def start(folder, *args):
    return subprocess.run([sys.executable, "-B", "-I", str(folder / "vpn_runtime.py"), *args], capture_output=True,
                          text=True, timeout=60)


def test_the_runtime_starts_from_a_folder_with_its_parts_only(tmp_path):
    """What the VPN container has at /vpn: vpn_runtime.py and its parts, nothing else of sandbox/."""
    for name in ("vpn_runtime.py", *PARTS):
        shutil.copy(SANDBOX / name, tmp_path / name)
    done = start(tmp_path, "no-such-command")
    assert done.returncode == 2 and "internal entry point" in done.stderr
    done = start(tmp_path, "killswitch")  # a real command: it answers (no nft table here), it does not fail to load
    assert done.returncode == 1 and '"ok": false' in done.stdout and "Traceback" not in done.stderr, done.stderr


def test_a_missing_part_is_an_error_not_a_runtime_without_its_code(tmp_path):
    for name in ("vpn_runtime.py", *PARTS[1:]):
        shutil.copy(SANDBOX / name, tmp_path / name)
    done = start(tmp_path, "killswitch")
    assert done.returncode != 0 and PARTS[0] in done.stderr
