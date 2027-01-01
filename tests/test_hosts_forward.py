"""The forward of a socket on a host to one here (sandbox/hosts.py forward_argv, forward_folder, forward_problem): what
the app shows the browser of a start on another host through. The ssh options are the host's own (ssh_base), nothing
new is trusted; the local socket lives in a private folder with a path macOS can bind."""
import importlib.util
import os
from pathlib import Path
import stat
import tempfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hosts_for_forward_tests", ROOT / "sandbox" / "hosts.py")
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)

REMOTE = "/run/user/1000/sandbox-ai/runs/web.browser-vnc/vnc.sock"


@pytest.fixture
def known(tmp_path, monkeypatch):
    runtime = Path(tempfile.mkdtemp(prefix="sai-fw-"))
    runtime.chmod(0o700)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    h.save({"web1": h.check("web1", {"ssh": "me@192.0.2.10", "port": 2222, "identity": "~/.ssh/id_web"}),
            "plain": h.check("plain", {"ssh": "admin@192.0.2.11"})})
    yield runtime
    import shutil
    shutil.rmtree(runtime, ignore_errors=True)
    shutil.rmtree(str(runtime) + "-t", ignore_errors=True)


def test_the_argv_is_the_hosts_own_ssh_with_a_forward(known, tmp_path):
    local = known / "x" / "v.sock"
    argv = h.forward_argv("web1", local, REMOTE)
    base = h.ssh_base(h.load()["web1"])
    # every option the host's commands use, in the same form: its identity, port, known_hosts, no prompt
    for option in base[2:-2]:
        assert option in argv
    assert argv[0] == "ssh" and "-p" in argv and argv[argv.index("-p") + 1] == "2222"
    assert argv[argv.index("-i") + 1] == os.path.expanduser("~/.ssh/id_web") and "IdentitiesOnly=yes" in argv
    assert "BatchMode=yes" in argv and "StrictHostKeyChecking=accept-new" in argv
    assert any(option.startswith("UserKnownHostsFile=") and str(h.known_hosts_file()) in option for option in argv)
    # the forward itself
    assert argv[argv.index("-L") + 1] == f"{local}:{REMOTE}" and "-N" in argv
    assert "ExitOnForwardFailure=yes" in argv and "StreamLocalBindUnlink=yes" in argv
    # its own connection (never the shared master: it ends with the process), whatever ~/.ssh/config says
    assert "ControlPath=none" in argv and "ControlMaster=no" in argv
    assert argv[-2:] == ["--", "me@192.0.2.10"]
    assert "-t" not in argv and "-tt" not in argv


def test_a_host_without_options_and_the_refusals(known):
    argv = h.forward_argv("plain", known / "x" / "v.sock", REMOTE)
    assert argv[argv.index("-p") + 1] == "22" and "-i" not in argv
    with pytest.raises(ValueError, match="no host"):
        h.forward_argv("nowhere", known / "x" / "v.sock", REMOTE)
    # the remote path is a host's word: ssh reads LOCAL:REMOTE by its colons, a path with ".." leaves its folder
    for bad in ("/a:b/vnc.sock", "relative/vnc.sock", "/a/../b/vnc.sock", "/a b/vnc.sock", "/a\n/vnc.sock", "",
                "/" + "a" * 5000):
        assert h.forward_problem(bad), bad
        with pytest.raises(ValueError):
            h.forward_argv("plain", known / "x" / "v.sock", bad)
    for bad in ("relative.sock", "/a:b/v.sock", "/a b/v.sock"):
        with pytest.raises(ValueError):
            h.forward_argv("plain", bad, REMOTE)
    assert h.forward_problem(REMOTE) is None


def test_the_forwards_folder_is_private_and_its_socket_path_short(known):
    folder, socket_path = h.forward_folder()
    assert socket_path == folder / "v.sock" and folder.parent == known / "sandbox-ai" / "fwd"
    for path in (folder, folder.parent, folder.parent.parent):
        info = os.lstat(path)
        assert stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077, path
    assert len(os.fsencode(socket_path)) <= 104 - 1 - 17  # (macOS: 104 bytes)
    other, _ = h.forward_folder()
    assert other != folder, "one folder per forward"


def short_temp(known):
    """A temp folder whose path leaves room for a socket (pytest's tmp_path may not: its length depends on the
    test's name and --basetemp), removed with KNOWN's runtime folder."""
    folder = known.parent / (known.name + "-t")
    folder.mkdir(mode=0o700)
    return folder


def test_a_runtime_folder_too_long_for_a_socket_falls_back_to_the_temp_folder(known, monkeypatch):
    tmp_path = short_temp(known)
    long = known / ("d" * 60) / ("e" * 30)
    long.mkdir(parents=True)
    long.chmod(0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(long))
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    folder, socket_path = h.forward_folder()
    assert len(os.fsencode(socket_path)) <= 104 - 1 - 17
    assert str(long) not in str(socket_path) and folder.parent == tmp_path / f"sandbox-ai-{os.getuid()}" / "fwd"
    assert not os.lstat(folder).st_mode & 0o077


def test_a_forward_folder_of_someone_else_or_open_to_others_is_not_used(known, monkeypatch):
    tmp_path = short_temp(known)
    base = known / "sandbox-ai" / "fwd"
    base.mkdir(parents=True)
    base.chmod(0o755)  # others could put a socket there to be forwarded to
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    folder, _ = h.forward_folder()
    assert folder.parent != base, "an open folder is never used"
    assert not os.lstat(folder.parent).st_mode & 0o077


def long_path(size):
    """An absolute socket path of SIZE bytes (the shape of a host's browser display)."""
    tail = "/runs/codex-f9a77dc7.browser-view/vnc.sock"
    return "/home/alice/" + "d" * (size - len("/home/alice/") - len(tail)) + tail


@pytest.mark.parametrize("platform, limit", [("darwin", 104), ("linux", 108)])
def test_a_host_socket_path_too_long_for_this_machines_ssh_is_said_as_such(known, platform, limit):
    """ssh checks the REMOTE path of -L LOCAL:REMOTE against this machine's socket size (104 bytes on macOS, 108 on
    Linux) and refuses it with only "Bad local forwarding specification" (live on the Mac 2027-01-01: a host whose
    XDG_STATE_HOME was deep, 106 bytes - the browser's tab said ssh's words and never connected). Said before ssh runs:
    how long it is, the most this machine's ssh takes, and what fixes it on that host."""
    assert len(long_path(limit - 1)) == limit - 1
    assert h.forward_problem(long_path(limit - 1), platform=platform) is None
    why = h.forward_problem(long_path(limit), platform=platform)
    assert why is not None and f"{limit} bytes" in why and f"at most {limit - 1}" in why and "XDG_STATE_HOME" in why
    with pytest.raises(ValueError, match="too long"):
        h.forward_argv("web1", known / "x" / "v.sock", long_path(limit + 20), platform=platform)
