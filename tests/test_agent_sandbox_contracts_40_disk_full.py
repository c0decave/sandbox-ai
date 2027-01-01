"""Happy/sad/edge contracts of the runtime functions of the disk-full audit (2027-01-01): the supervisor's record of a
kill switch (write_cut_record) - replaced whole, and on a full disk made in place with what fits, which reads as the
strongest cut. The other guards: tests/test_disk_full_security_state.py."""
import errno
import json
from pathlib import Path

from test_agent_sandbox_contracts import s, scenario  # noqa: F401


def test_write_cut_record(scenario, tmp_path, monkeypatch):
    rt = s.RUNTIME
    record = {"mode": "remote", "cuts": {"self": "remote"}, "since": "2027-01-01T00:00:00Z"}
    if scenario == "happy":  # replaced whole, no temporary file left
        rt.write_cut_record(tmp_path, record)
        assert json.loads((tmp_path / rt.CUT_STATE).read_text()) == record
        assert [path.name for path in tmp_path.iterdir()] == [rt.CUT_STATE]
    elif scenario == "sad":  # a full disk: the temporary copy does not fit - made in place, never raises
        monkeypatch.setattr(Path, "write_bytes", lambda self, data: (_ for _ in ()).throw(
            OSError(errno.ENOSPC, "No space left on device", str(self))))
        rt.write_cut_record(tmp_path, record)
        monkeypatch.undo()
        assert (tmp_path / rt.CUT_STATE).exists() and [p.name for p in tmp_path.iterdir()] == [rt.CUT_STATE]
    else:  # a folder that is gone: nothing there, nothing raised
        rt.write_cut_record(tmp_path / "gone", record)
        assert not (tmp_path / "gone").exists()
