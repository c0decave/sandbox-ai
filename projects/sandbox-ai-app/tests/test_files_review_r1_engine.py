"""Review round 1 of the file manager's engine side (backend, launcher listing): each test is one bug found and fixed."""
import types

from sandbox_ai_app import backend


class Folders:
    """A SandboxAI stand-in for start_folders: this machine's listing is LISTED."""

    def __init__(self, listed):
        self.listed = listed

    def module(self, name):
        if name == "starts":
            return types.SimpleNamespace(folders=lambda: self.listed)
        return backend.SandboxAI().module(name)

    start_folders = backend.SandboxAI.start_folders


def test_a_start_whose_workspace_another_start_shares_still_has_it(tmp_path, monkeypatch):
    """`list --folders` lists a folder once, under the first start's name, and names the others in "also": the second
    session of one project (a helper of a lead) had no workspace in "Open in the file manager" at all."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    listed = [{"kind": "session", "name": "web", "id": "web", "path": "/srv/web", "also": ["web-2"]},
              {"kind": "session", "name": "other", "id": "other", "path": "/srv/other"}]
    second = backend.Instance("session", "session:web-2", "web-2", session="web-2", state="stopped", ident="web-2")
    found = Folders(listed).start_folders(second)
    assert {"kind": "workspace", "path": "/srv/web", "why": None} in found
    assert all(item.get("path") != "/srv/other" for item in found)
    first = backend.Instance("session", "session:web", "web", session="web", state="stopped", ident="web")
    assert {"kind": "workspace", "path": "/srv/web", "why": None} in Folders(listed).start_folders(first)


def roots(tmp_path):
    from sandbox_ai_app import files
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    return files.Root(str(tmp_path / "a"), sandbox=False), files.Root(str(tmp_path / "b"), sandbox=False)


def refusing(monkeypatch, name):
    """os.open refuses NAME (opened relative to a folder) as it does a file or folder of another user's subordinate UID
    (the tests run as root, which may read everything)."""
    import os
    real = os.open

    def opening(path, flags, *args, **kw):
        if path == name and kw.get("dir_fd") is not None:
            raise PermissionError(13, "Permission denied", path)
        return real(path, flags, *args, **kw)
    monkeypatch.setattr(os, "open", opening)


def test_a_file_that_cannot_be_read_inside_a_copied_folder_is_named_with_its_path(tmp_path, monkeypatch):
    """A file the human may not read (one an agent's subordinate UID owns: the usual case in a workspace) inside a
    folder aborted the copy with "Permission denied: 'f'" - the file's own name, not where it is in the folder -, and
    nothing of the copy stayed. Now the error names the path below the copied folder (and the copy is still undone)."""
    import pytest
    from sandbox_ai_app import files
    source, target = roots(tmp_path)
    (tmp_path / "a" / "d" / "e").mkdir(parents=True)
    (tmp_path / "a" / "d" / "e" / "f").write_text("x")
    (tmp_path / "a" / "d" / "ok").write_text("y")
    refusing(monkeypatch, "f")
    with pytest.raises(PermissionError) as raised:
        files.copy_entry(source, "d", target, "")
    assert raised.value.filename == "d/e/f", raised.value
    assert not (tmp_path / "b" / "d").exists(), "a copy that did not complete leaves nothing"


def test_a_folder_that_cannot_be_entered_inside_a_copied_folder_is_named_with_its_path(tmp_path, monkeypatch):
    import pytest
    from sandbox_ai_app import files
    source, target = roots(tmp_path)
    (tmp_path / "a" / "d" / "e").mkdir(parents=True)
    refusing(monkeypatch, "e")
    with pytest.raises(PermissionError) as raised:
        files.copy_entry(source, "d", target, "")
    assert raised.value.filename == "d/e", raised.value
