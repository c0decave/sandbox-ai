"""Review 2026-12-09 of the read-only --mcp-mount folder that is not there (a fix the start offers, made empty): what
is offered is only a folder of this machine that was meant as one - never a path of the sandbox's own (a container's
/app, /srv, /work_ro ...), never a name that reads like a file (as --mount's mount_fix), and a path through a dangling
link is given to `sandbox-ai folder create` as it was written, which refuses it (it never follows one)."""
import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("mcp_mount_fix_guards", ROOT / "sandbox/mcp.py")
mcp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mcp)


def refusal(value, host, mode="ro"):
    with pytest.raises(ValueError) as caught:
        mcp.mount_host(value, host, mode, option="--mcp-mount")
    return caught.value


def test_a_missing_folder_is_offered_made(tmp_path):
    missing = tmp_path / "apks"
    exc = refusal(f"cfr:/work={missing}:ro", str(missing))
    (item,) = exc.fixes
    assert item["verdict"] == "offered" and item["commands"] == [["sandbox-ai", "folder", "create", "--", str(missing)]]


@pytest.mark.parametrize("name", ["app.apk", ".npmrc", "data.json"])
def test_a_name_that_reads_like_a_file_is_shown_never_made(tmp_path, name):
    missing = tmp_path / name
    exc = refusal(f"cfr:/work={missing}:ro", str(missing))
    assert [item["verdict"] for item in getattr(exc, "fixes", [])] in ([], ["manual"]), exc
    assert not missing.exists()


def test_a_folder_of_the_servers_container_is_not_offered(monkeypatch):
    real = Path.exists
    monkeypatch.setattr(Path, "exists", lambda self: False if str(self) in ("/srv", "/app") else real(self))
    monkeypatch.setattr(mcp, "creatable", lambda path: True)  # (as root: / is writable)
    for folder in ("/srv", "/app"):
        exc = refusal(f"cfr:/work={folder}:ro", folder)
        assert not getattr(exc, "fixes", None), (folder, exc)
        assert "reads like a folder of the server's container" in str(exc)


def test_a_dangling_link_is_not_followed_into_the_fix(tmp_path):
    link = tmp_path / "apks"
    link.symlink_to(tmp_path / "nowhere" / "deeper")
    exc = refusal(f"cfr:/work={link}:ro", str(link))
    for item in getattr(exc, "fixes", []):
        assert item["commands"] != [["sandbox-ai", "folder", "create", "--", str(link.resolve())]], item


def test_a_preset_default_folder_below_sandbox_ais_own_is_made_by_the_start_not_offered(tmp_path, monkeypatch):
    """~/sandbox-ai/PRESET/NAME (a preset's default folder) is made at the start for a read-only --mcp-mount too, and a
    check that makes nothing says nothing: out of the box, no question."""
    monkeypatch.setenv("HOME", str(tmp_path))
    value = "jadx:/work=~/sandbox-ai/android-debugging/apks:ro"
    folder = tmp_path / "sandbox-ai/android-debugging/apks"
    assert mcp.mount_host(value, "~/sandbox-ai/android-debugging/apks", "ro", option="--mcp-mount") == folder
    assert not folder.exists()
    mcp.mount_host(value, "~/sandbox-ai/android-debugging/apks", "ro", create=True, out=lambda line: None,
                   option="--mcp-mount")
    assert folder.is_dir() and (folder.stat().st_mode & 0o777) == 0o700
