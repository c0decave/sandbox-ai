"""A command's output into a pipe that closes early (sandbox-ai models | head): no traceback, the shell's usual end
(CLI tables round B: `models | head` printed a BrokenPipeError traceback from the dispatcher)."""
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_output_into_a_pipe_closed_early_ends_without_a_traceback(tmp_path):
    env = {**os.environ, "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path / "c"),
           "XDG_DATA_HOME": str(tmp_path / "d"), "XDG_STATE_HOME": str(tmp_path / "s"), "NO_COLOR": "1"}
    reader, writer = os.pipe()
    process = subprocess.Popen([str(ROOT / "sandbox-ai"), "models"], stdout=writer, stderr=subprocess.PIPE,
                               env=env)
    os.close(writer)
    with os.fdopen(reader, "rb") as pipe:
        assert pipe.readline()  # one line read, then the pipe goes (as head -1 does)
    _, err = process.communicate(timeout=120)
    assert b"Traceback" not in err and b"BrokenPipeError" not in err, err.decode(errors="replace")
    assert process.returncode in (0, 141, -13), process.returncode
