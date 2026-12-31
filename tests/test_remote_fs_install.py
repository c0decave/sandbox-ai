"""A remote folder whose client this host lacks (sshfs, the kernel's NFS or SMB tools) is a fix offered and done in
place - never only a list of distribution commands to copy. Live 2026-12-28: "sshfs:// needs sshfs on this host,
which is not installed: install sshfs ... <-- sackgasse...install anbieten"."""
import importlib.util
import os

import pytest

from live_fakes import ROOT


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def remotefs():
    return load("remotefs_install_offer", "sandbox/remotefs.py")


def debian(remotefs, monkeypatch):
    hostinit = remotefs.module("fixes").hostinit()
    monkeypatch.setattr(hostinit, "package_manager", lambda *a, **k: ("apt", ["sudo", "apt", "install", "-y"]))


def refusal(call):
    with pytest.raises(ValueError) as caught:
        call()
    return caught.value


def test_a_mac_without_sshfs_is_offered_fuse_t_and_its_sshfs_with_homebrew(remotefs, monkeypatch):
    monkeypatch.setattr(remotefs.sys, "platform", "darwin")
    monkeypatch.setattr(remotefs.shutil, "which", lambda name: "/opt/homebrew/bin/brew" if name == "brew" else None)
    error = refusal(lambda: remotefs.tool("sshfs", which=lambda name: None))
    [item] = error.fixes
    assert item["commands"] == [["brew", "install", "macos-fuse-t/homebrew-cask/fuse-t"],
                                ["brew", "install", "macos-fuse-t/homebrew-cask/fuse-t-sshfs"]], item
    assert item["verdict"] == "manual" and item["needed"] is True


def test_nfs_through_the_kernel_offers_its_package(remotefs, monkeypatch):
    debian(remotefs, monkeypatch)
    monkeypatch.setattr(remotefs.os.path, "exists", lambda path: False)
    error = refusal(lambda: remotefs.tool("nfs", which=lambda name: "/usr/bin/sudo" if name == "sudo" else None,
                                          how="sudo"))
    assert [item["commands"] for item in error.fixes] == [[["sudo", "apt", "install", "-y", "nfs-common"]]]


def test_smb_offers_cifs_utils(remotefs, monkeypatch):
    debian(remotefs, monkeypatch)
    monkeypatch.setattr(remotefs.os.path, "exists", lambda path: False)
    error = refusal(lambda: remotefs.tool("smb", which=lambda name: "/usr/bin/sudo" if name == "sudo" else None,
                                          how="sudo"))
    assert [item["commands"] for item in error.fixes] == [[["sudo", "apt", "install", "-y", "cifs-utils"]]]


def test_the_package_names_of_the_kernel_clients_per_distribution(remotefs):
    hostinit = remotefs.module("fixes").hostinit()
    for manager, nfs, smb in (("dnf", "nfs-utils", "cifs-utils"), ("pacman", "nfs-utils", "cifs-utils"),
                              ("zypper", "nfs-client", "cifs-utils"), ("apk", "nfs-utils", "cifs-utils")):
        assert hostinit.install_command(["mount.nfs"], (manager, ["x"])) == ["x", nfs]
        assert hostinit.install_command(["mount.cifs"], (manager, ["x"])) == ["x", smb]


def test_workspace_add_on_a_terminal_installs_sshfs_and_mounts_it(tmp_path, monkeypatch):
    """End to end through `workspace add` on a terminal: the question, the install run, the mount tried again."""
    workspaces = load("workspaces_install_offer", "sandbox/workspaces.py")
    net = workspaces.module("net")
    fixes = workspaces.module("agent_sandbox").FIXES  # (the one the offer asks with)
    record = {"run": "web", "session": "web", "directory": str(tmp_path / "run")}
    monkeypatch.setattr(net, "running", lambda: [record])
    monkeypatch.setattr(net, "choose", lambda runs, run, command=None: record)
    remote = workspaces.module("remotefs")
    mounted = []
    debian(remote, monkeypatch)
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "y")

    bin_dir = tmp_path / "bin"  # (a sudo of the test's own: what it was given is written down, sshfs "installed")
    bin_dir.mkdir()
    (bin_dir / "sudo").write_text(f'#!/bin/sh\necho "$@" >> {tmp_path}/ran\n')
    (bin_dir / "sudo").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")

    def add_remote(record, value, read_only=False, out=print, name=None):
        remote.tool("sshfs", which=lambda name: "/usr/bin/sshfs" if (tmp_path / "ran").exists() else None)
        mounted.append(value)
    monkeypatch.setattr(workspaces, "add_remote", add_remote)
    assert workspaces.main(["add", "web", "sshfs://u@nas/srv/data"], out=lambda line: None) == 0
    assert (tmp_path / "ran").read_text() == "apt install -y sshfs\n" and mounted == ["sshfs://u@nas/srv/data"]
