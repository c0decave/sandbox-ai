"""Review of 2026-12-17 (M1): SandboxAI.approval_seconds reads runtime.APPROVAL_SECONDS from the runtime's files; the
read rewritten for the size caps (80fffd84c) no longer caught OSError - one unreadable part raised out of a property
the pages read, where it fell back before (to the next file, else 60 s)."""
from pathlib import Path

from sandbox_ai_app import backend


def sai_in(tmp_path, monkeypatch):
    (tmp_path / "runtime.py").write_text("x = 1\n")
    (tmp_path / "runtime_13_mode.py").write_text("y = 2\n")
    (tmp_path / "runtime_14_approvals.py").write_text("APPROVAL_SECONDS = 77\n")
    sai = backend.SandboxAI(tmp_path)
    monkeypatch.setattr(sai, "sandbox_defaults", lambda *a, **k: ({}, None))
    return sai


def unreadable(monkeypatch, names):
    real = Path.read_text

    def read_text(self, *args, **kwargs):
        if self.name in names:
            raise PermissionError(13, "Permission denied", str(self))
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", read_text)


def test_the_value_is_read_from_the_runtimes_parts(tmp_path, monkeypatch):
    assert sai_in(tmp_path, monkeypatch).approval_seconds == 77


def test_an_unreadable_part_is_passed_over(tmp_path, monkeypatch):
    sai = sai_in(tmp_path, monkeypatch)
    unreadable(monkeypatch, {"runtime.py", "runtime_13_mode.py"})
    assert sai.approval_seconds == 77


def test_none_readable_falls_back_to_sixty_seconds(tmp_path, monkeypatch):
    sai = sai_in(tmp_path, monkeypatch)
    unreadable(monkeypatch, {"runtime.py", "runtime_13_mode.py", "runtime_14_approvals.py"})
    assert sai.approval_seconds == 60
