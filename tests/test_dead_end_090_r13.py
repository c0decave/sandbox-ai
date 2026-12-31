"""Dead-end round R13 of the 0.2.90 gate (hosts, install, update, doctor, uninstall; second pass): what refused with
a line to retype or broke on another host now offers the way on, or does it. Through the real entry points
(./sandbox-ai with live_fakes' Podman, hosts' own functions on a fake tree)."""
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402

CLAUDE = "localhost/claude-sandbox:latest"
KNOWN = "host.example.org ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGmJbVW6EIDXL4Rm5vYhOgaLtYrAcZtBBQiXrbUu5WxK"


@pytest.fixture
def host(tmp_path):
    made = F.Host(tmp_path / "h")
    made.add_image(CLAUDE)
    return made


def plan(host, *args, agent="claude", env=None):
    """The fix plan of `sandbox-ai AGENT ARGS --fix-plan`: {id: fix}, and what it said."""
    done = host.run(agent, *args, "--fix-plan", env=env)
    assert done.returncode == 0, done.stderr[-1500:]
    return {item["id"]: item for item in json.loads(done.stdout)["fixes"]}, done.stderr


def ssh_key(host, tmp_path, name="k1", mode="proxy"):
    if not shutil.which("ssh-keygen"):
        pytest.skip("needs ssh-keygen")
    key = tmp_path / f"id_{name}"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    done = host.run("ssh-keys", "add", name, "--secret", name.upper(), "--for", "user@host.example.org",
                    "--key-file", key, "--mode", mode, "--known-host", KNOWN, env={"SANDBOX_AI_SECRETS_PLAIN": "1"})
    assert done.returncode == 0, done.stdout + done.stderr


# --- an SSH key of mode proxy or agent in a start that cannot have it ------------------------------------------------

@pytest.mark.parametrize("mode", ["proxy", "agent"])
def test_an_ssh_key_in_an_offline_start_offers_the_start_online_or_without_the_key(host, tmp_path, mode):
    """--ssh-key K (mode proxy, mode agent) with --offline: was "drop --offline" to retype (mode agent: only once
    the run had begun) - now the ways of the plan, one question."""
    ssh_key(host, tmp_path, mode=mode)
    fixes, _ = plan(host, "--ssh-key", "k1", "--offline", env={"SANDBOX_AI_SECRETS_PLAIN": "1"})
    assert fixes["option:without---offline"]["verdict"] == "offered", fixes
    assert fixes["option:without---ssh-key"]["verdict"] == "offered", fixes
    assert fixes["option:without---offline"]["choice"] == fixes["option:without---ssh-key"]["choice"]


def test_an_ssh_proxy_key_with_bubblewrap_offers_podman_or_the_start_without_the_key(host, tmp_path):
    """A key of mode proxy is a container in the Podman pod: with --backend bwrap it was "give the key the mode mcp"
    to do elsewhere - now the start with Podman, or without the key."""
    ssh_key(host, tmp_path)
    fixes, _ = plan(host, "--ssh-key", "k1", "--backend", "bwrap", env={"SANDBOX_AI_SECRETS_PLAIN": "1"})
    podman = fixes["option:backend-podman"]
    assert podman["verdict"] == "offered" and podman["options"]["add"] == ["--backend", "podman"], fixes
    assert fixes["option:without---ssh-key"]["verdict"] == "offered", fixes


# --- hosts install from a ready-made package or a pip installation ---------------------------------------------------

ROOT = Path(__file__).resolve().parents[1]


def load(path, name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def packaged_tree(folder, kind="appimage"):
    """A package's tree as the AppImage, the .pyz (extracted) and the macOS app carry it: install.sh, sandbox/,
    PACKAGING, the .pyz's extract record."""
    (folder / "sandbox").mkdir(parents=True)
    (folder / "install.sh").write_text("#!/bin/sh\n")
    (folder / "sandbox" / "agent_sandbox.py").write_text('__version__ = "0.2.90"\n')
    (folder / "sandbox" / "PACKAGING.md").write_text("a file of that name below the top stays\n")
    (folder / "PACKAGING").write_text(f"{kind}\n")
    (folder / ".sandbox-ai-extract.json").write_text("{}\n")
    return folder


@pytest.mark.parametrize("kind", ["appimage", "pyz", "macos-app"])
def test_a_package_sends_a_host_its_tree_without_its_package_marker(tmp_path, kind):
    """hosts install --from-here of the AppImage, the .pyz or the macOS app sent PACKAGING along: the host's
    install.sh installation then took itself for that package (its update replaced no file, its uninstall removed
    nothing, hosts update --from-here refused "a package"). Neither the marker nor the extract record goes there."""
    h = load(ROOT / "sandbox" / "hosts.py", "hosts_for_r13")
    tree = packaged_tree(tmp_path / "tree", kind)
    names = h.bundle_files(tree)
    assert "PACKAGING" not in names and ".sandbox-ai-extract.json" not in names, names
    assert {"install.sh", "sandbox/agent_sandbox.py", "sandbox/PACKAGING.md"} <= set(names)
    sent = tarfile.open(fileobj=io.BytesIO(h.install_bundle("here", tree)), mode="r:gz").getnames()
    assert "PACKAGING" not in sent and "install.sh" in sent


def test_install_sh_from_a_package_tree_installs_no_package_marker(tmp_path):
    """./install.sh --from FOLDER (what hosts install runs there, and a human with an extracted AppImage): the
    installation is install.sh's - never PACKAGING in it."""
    from test_install import installer_helper
    helper = installer_helper()
    tree = packaged_tree(tmp_path / "upload")
    target = tmp_path / "target"
    target.mkdir()
    helper.cmd_copy(str(tree), str(target))
    assert (target / "install.sh").is_file() and (target / "sandbox" / "PACKAGING.md").is_file()
    assert not (target / "PACKAGING").exists() and not (target / ".sandbox-ai-extract.json").exists()


class FakeHost:
    """A host for hosts.install's runner: the probe answered (no root, sudo without password), the copy taken in
    (its tar kept), install.sh run."""

    def __init__(self):
        self.sent, self.scripts = None, []

    def __call__(self, command, input=None, capture_output=True, timeout=None, **kwargs):
        script = command[-1]
        self.scripts.append(script)
        out = b""
        if "uid=%s" in script:
            out = b"uid=1000\nsudo=ok\ninstalled=\n"
        elif "tar -xzf - -C" in script:
            self.sent, out = input, b"/tmp/sandbox-ai-install.abc123\n"
        return subprocess.CompletedProcess(command, 0, out, b"")


@pytest.mark.parametrize("source", ["here", "download"])
def test_a_pip_copy_installs_a_host_from_the_signed_release(tmp_path, monkeypatch, source):
    """A pip installation has no install.sh: hosts install (--from-here, the default, and --download alike) refused
    with "no sandbox-ai tree with install.sh: ... (--download)", which failed the same way - no way to install a
    host from it at all. Now the signed release (this machine's version; --download: only its install.sh and keys)
    is downloaded and checked here and sent, said in one note."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    h = load(ROOT / "sandbox" / "hosts.py", "hosts_for_r13_pip")
    h.save({"ct1": h.check("ct1", {"ssh": "user@ct1"})})
    pip = tmp_path / "site-packages"
    (pip / "sandbox_ai").mkdir(parents=True)
    monkeypatch.setattr(h, "tree_root", lambda: pip)
    release = tmp_path / "release"
    release.mkdir()
    tree = packaged_tree(release / "tree")
    (tree / "PACKAGING").unlink()
    (tree / "sandbox" / "release-signers").write_text("keys\n")
    asked = []

    def release_copy(src, version=None):
        asked.append((src, version))
        return release, str(tree), "this machine's copy is a pip installation: its signed release 0.2.90 was sent"
    monkeypatch.setattr(h, "release_copy", release_copy)
    fake = FakeHost()
    result = h.install("ct1", mode="user", source=source, runner=fake)
    assert result["error"] is None, result
    assert asked == [(source, None)]
    assert any("pip installation" in note for note in result["notes"]), result["notes"]
    names = tarfile.open(fileobj=io.BytesIO(fake.sent), mode="r:gz").getnames()
    assert ("sandbox/agent_sandbox.py" in names) == (source == "here") and "install.sh" in names
    assert not release.exists(), "the release's folder is removed afterwards"


def test_the_signed_release_tree_is_checked_and_unpacked_without_its_top_folder(tmp_path, monkeypatch):
    """package_update.verified_tree: the bundle listed in the signed SHA256SUMS, its checksum compared, unpacked
    below the folder without its top folder; a member outside it or a link is never written."""
    import hashlib
    packages = load(ROOT / "sandbox" / "package_update.py", "package_update_for_r13")
    bundle = tmp_path / "sandbox-ai-bundle-0.2.90.tar.gz"
    with tarfile.open(bundle, "w:gz") as archive:
        for name, data in (("sandbox-ai-0.2.90/install.sh", b"#!/bin/sh\n"),
                           ("sandbox-ai-0.2.90/sandbox/agent_sandbox.py", b'__version__ = "0.2.90"\n'),
                           ("sandbox-ai-0.2.90/../escape", b"x")):
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o755 if name.endswith(".sh") else 0o644
            archive.addfile(info, io.BytesIO(data))
        link = tarfile.TarInfo("sandbox-ai-0.2.90/link")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        archive.addfile(link)
    digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
    sums = f"{digest}  sandbox-ai-bundle-0.2.90.tar.gz\n".encode()
    monkeypatch.setattr(packages, "release", lambda source, version=None, environ=None: {
        "version": "0.2.90", "tag": "v0.2.90", "source": source,
        "assets": {"SHA256SUMS": ("https://x/SHA256SUMS", "x"), "SHA256SUMS.sig": ("https://x/sig", "x"),
                   "sandbox-ai-bundle-0.2.90.tar.gz": ("https://x/b", "x")}})
    monkeypatch.setattr(packages, "fetch", lambda url, host, accept=None, limit=None, environ=None:
                        sums if url.endswith("SHA256SUMS") else b"sig")
    monkeypatch.setattr(packages, "judge", lambda sums, signature, what: "good SHA256:test")

    def download(url, host, path, limit=None, environ=None):
        shutil.copyfile(bundle, path)
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    monkeypatch.setattr(packages, "download", download)
    folder = tmp_path / "out"
    folder.mkdir()
    found = packages.verified_tree("https://x", "0.2.90", folder)
    tree = Path(found["tree"])
    assert found["version"] == "0.2.90" and found["signature"] == "good SHA256:test"
    assert (tree / "install.sh").read_bytes() == b"#!/bin/sh\n" and (tree / "install.sh").stat().st_mode & 0o100
    assert (tree / "sandbox" / "agent_sandbox.py").is_file()
    assert not (tmp_path / "escape").exists() and not (folder / "escape").exists() and not (tree / "link").exists()
    monkeypatch.setattr(packages, "download", lambda url, host, path, limit=None, environ=None:
                        Path(path).write_bytes(b"other") and "0" * 64)
    again = tmp_path / "again"
    again.mkdir()
    with pytest.raises(packages.UpdateError, match="checksum mismatch"):
        packages.verified_tree("https://x", "0.2.90", again)


# --- uninstall of the macOS app ----------------------------------------------------------------------------------------

def test_uninstall_of_the_macos_app_offers_its_removal_too(tmp_path, monkeypatch):
    """The macOS app's `sandbox-ai uninstall`: was "move it to the Trash to uninstall it" and nothing removed - the
    .pyz's and the AppImage's file was offered for removal (dead-end round 9), the app not. Now the app's folder
    and the links to it: asked once, No first."""
    u = load(ROOT / "sandbox" / "uninstall.py", "uninstall_for_r13")
    tree = tmp_path / "sandbox-ai.app" / "Contents" / "Resources" / "sandbox-ai"
    (tree / "sandbox").mkdir(parents=True)
    (tree / "PACKAGING").write_text("macos-app\n")
    app = tmp_path / "sandbox-ai.app"
    copy = u.copy_kind(tree / "sandbox", euid=1000, environ={"SANDBOX_AI_PACKAGE": str(app), "PATH": ""})
    assert copy["kind"] == "package" and copy["remove"] == ["rm", "-rf", "--", str(app)], copy
    monkeypatch.setattr(u, "copy_kind", lambda *a, **k: copy)
    ran = []
    monkeypatch.setattr(u.subprocess, "call", lambda argv, **k: ran.append(list(argv)) or 0)
    assert u.main([], out=lambda line: None, isatty=lambda: True, ask=lambda text: "y") == 0
    assert ran == [["rm", "-rf", "--", str(app)]]
    ran.clear()
    assert u.main([], out=lambda line: None, isatty=lambda: True, ask=lambda text: "") == 1 and ran == [], "No first"


# --- hosts uninstall of a host whose sandbox-ai is a pip installation ---------------------------------------------------

def test_hosts_uninstall_of_a_pip_copy_runs_its_own_uninstall_there(tmp_path, monkeypatch):
    """A host with only a pip installation: hosts uninstall said "remove that one there as it was installed, e.g.
    pip uninstall sandbox-ai-app" - to type on that machine. Now its own `sandbox-ai uninstall` (which asks before it
    removes the program) is offered and run there, over this terminal."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    h = load(ROOT / "sandbox" / "hosts.py", "hosts_for_r13_uninstall")
    h.save({"ct1": h.check("ct1", {"ssh": "user@ct1"})})
    monkeypatch.setattr(h, "installations", lambda name, path=None, runner=None: {"error": None, "installations": [
        {"kind": "pip", "version": "0.2.89", "path": "/usr/lib/python3/site-packages/sandbox_ai"}]})
    fixes = h.FIXES()
    offered = []
    monkeypatch.setattr(fixes, "next_offered", lambda what, command, **k: offered.append((what, command)) or 0)
    lines = []
    assert h.cli(["uninstall", "ct1", "--yes", "--purge"], lines.append) == 0, lines
    what, command = offered[0]
    assert command == ["sandbox-ai", "hosts", "run", "ct1", "--", "uninstall", "--purge"], command
    assert "pip 0.2.89" in what and "pip uninstall" not in what, what
    offered.clear()
    monkeypatch.setattr(fixes, "next_offered", lambda what, command, **k: None)  # (declined, or no terminal)
    with pytest.raises(ValueError, match="no install.sh installation"):
        h.cli(["uninstall", "ct1", "--yes"], lines.append)
    monkeypatch.setattr(fixes, "next_offered", lambda what, command, **k: offered.append(command) or 0)
    with pytest.raises(ValueError):
        h.cli(["uninstall", "ct1", "--yes", "--json"], lines.append)
    assert offered == [], "a program is never asked"
