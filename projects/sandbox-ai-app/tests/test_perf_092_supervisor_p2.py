"""Performance round 0.2.92, supervisor p2 (docs/reviews/092/perf-supervisor-p2.md): counts, never tight timings.

launcher_processes() (each look of the Sessions page, several a minute) reads every process of the desktop: through
text paths, and only a launcher's arguments are split and decoded (pathlib and the decoding of every process'
arguments were most of its time: 1.3 -> 0.47 ms a look at 130 processes). The same launchers are found.
"""
import os
from pathlib import Path

from sandbox_ai_app import backend


def fake_proc(root, entries):
    for pid, cmdline in entries.items():
        directory = root / str(pid)
        directory.mkdir(parents=True)
        (directory / "cmdline").write_bytes(cmdline)
        os.symlink("/srv/w", directory / "cwd")
    (root / "self").mkdir()  # (no process: not a number)
    return root


def test_only_a_launchers_arguments_are_decoded_and_no_path_object_reads(tmp_path, monkeypatch):
    entries = {pid: b"bash\0-c\0sleep 5\0" for pid in range(100, 160)}
    entries[200] = b"python3\0-I\0/opt/sandbox-ai/sandbox/agent_sandbox.py\0codex\0--workspace\0/srv/w\0"
    entries[201] = b"python3\0/opt/agent_sandbox.py\0codex\0--dry-run\0"
    entries[202] = b"python3\0/opt/agent_sandbox.py\0nosuchagent\0"
    entries[203] = b"python3\0/opt/agent_sandbox.py\0codex\0--\0--dry-run\0"
    proc = fake_proc(tmp_path / "proc", entries)
    decoded = []
    real_split = bytes.split

    class Counted(bytes):
        def split(self, *args, **kwargs):
            decoded.append(bytes(self))
            return real_split(self, *args, **kwargs)
    real_open = open

    def counting_open(path, *args, **kwargs):
        stream = real_open(path, *args, **kwargs)
        if str(path).endswith("/cmdline"):
            read = stream.readall

            class Wrapped:
                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    stream.close()

                def readall(self):
                    return Counted(read())
            return Wrapped()
        return stream
    monkeypatch.setattr("builtins.open", counting_open)
    monkeypatch.setattr(Path, "read_bytes", lambda self: (_ for _ in ()).throw(AssertionError("pathlib read")))
    found = backend.launcher_processes(("codex",), proc)
    assert found == [(200, "codex", ["--workspace", "/srv/w"], "/srv/w"),
                     (203, "codex", ["--", "--dry-run"], "/srv/w")]
    assert len(decoded) == 4  # (the four launchers' arguments; base: all 64 processes')
