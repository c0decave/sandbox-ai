"""Shared helpers of the CLI output tests (cli-tables review 2026-12-30): colour forced on or off through the
environment textout.colour_enabled reads, the terminal's width fixed, the escape codes taken out to measure; a
command run through the real entry point (./sandbox-ai) with a fake HOME, and checks that a table's columns line up."""
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def plain(text):
    """TEXT without its colour codes."""
    return ANSI.sub("", text)


def terminal(monkeypatch, colour, columns=100):
    """The output as on a terminal COLUMNS wide, with colour (COLOUR True) or without (NO_COLOR)."""
    monkeypatch.setenv("COLUMNS", str(columns))
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.setenv("FORCE_COLOR" if colour else "NO_COLOR", "1")


def widest(lines):
    """The visible width of the widest of LINES (text with newlines in it counts per line)."""
    return max((len(plain(line)) for text in lines for line in str(text).split("\n")), default=0)


def fits(lines, columns):
    """Whether every one of LINES is at most COLUMNS wide - or is one word (a long path) and its indentation, which
    cannot be wrapped."""
    return all(len(plain(line)) <= columns or len(plain(line).split()) == 1 for text in lines
               for line in str(text).split("\n"))


def coloured(text, code, word):
    """Whether WORD stands in TEXT in the colour CODE ("32": green ...)."""
    return f"\x1b[{code}m{word}" in text


def fake_env(home, **extra):
    """An environment whose HOME and XDG folders are under HOME (a tmp_path): nothing of the real user's is read."""
    home = Path(home)
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("SANDBOX_AI_", "XDG_")) and key not in ("NO_COLOR", "FORCE_COLOR", "TERM")}
    env.update(HOME=str(home), XDG_CONFIG_HOME=str(home / "config"), XDG_STATE_HOME=str(home / "state"),
               XDG_DATA_HOME=str(home / "data"), XDG_CACHE_HOME=str(home / "cache"), COLUMNS="100",
               SANDBOX_AI_NO_AUTO_BUILD="1", SANDBOX_AI_MCP_NO_IMAGE_CHECK="1", SANDBOX_AI_NO_UPDATE_CHECK="1",
               SANDBOX_AI_SECRETS="file", SANDBOX_AI_SECRETS_PLAIN="1", TERM="xterm")
    env.update({key: str(value) for key, value in extra.items()})
    return env


def cli(env, *argv, colour=False, stdin=None, cwd=None, timeout=60):
    """./sandbox-ai ARGV with ENV, colour forced on (COLOUR True: FORCE_COLOR) or off (NO_COLOR): the finished
    process (text)."""
    env = dict(env)
    env.pop("NO_COLOR" if colour else "FORCE_COLOR", None)
    env["FORCE_COLOR" if colour else "NO_COLOR"] = "1"
    return subprocess.run([str(ROOT / "sandbox-ai"), *argv], env=env, cwd=cwd or env.get("HOME"), input=stdin,
                          capture_output=True, text=True, timeout=timeout)


def columns_at(header, *names):
    """Where each of NAMES starts in a table's HEADER line."""
    return [plain(header).index(name) for name in names]


def assert_aligned(lines, header_names, rows_start=1):
    """The table in LINES (its header first): every row's cells start where their header does."""
    header = plain(lines[0])
    starts = columns_at(header, *header_names)
    for line in lines[rows_start:]:
        text = plain(line)
        if not text.strip() or text.startswith(" " * (starts[-1] + 1)):
            continue  # a wrapped rest of the last column
        for start in starts[1:]:
            assert text[start - 2:start] == "  " and text[start] != " ", (header, text)


def on_terminal(env, *argv, columns=80, colour=False, timeout=60):
    """./sandbox-ai ARGV with its standard output and error on a terminal (a pty) COLUMNS wide, its input empty:
    (exit status, what the terminal showed, newlines as "\\n")."""
    import fcntl
    import pty
    import select
    import struct
    import termios
    import time
    env = dict(env, COLUMNS=str(columns))
    env.pop("NO_COLOR" if colour else "FORCE_COLOR", None)
    env["FORCE_COLOR" if colour else "NO_COLOR"] = "1"
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, columns, 0, 0))
    process = subprocess.Popen([str(ROOT / "sandbox-ai"), *argv], env=env, cwd=env.get("HOME"),
                               stdin=subprocess.DEVNULL, stdout=slave, stderr=slave, close_fds=True)
    os.close(slave)
    chunks, deadline = [], time.monotonic() + timeout
    while time.monotonic() < deadline:
        ready, _, _ = select.select([master], [], [], 0.2)
        if ready:
            try:
                data = os.read(master, 65536)
            except OSError:
                break
            if not data:
                break
            chunks.append(data)
        elif process.poll() is not None:
            break
    os.close(master)
    status = process.wait(timeout=10)
    return status, b"".join(chunks).decode("utf-8", "replace").replace("\r\n", "\n")
def cli_tty(env, *argv, columns=80, colour=False, timeout=60):
    """./sandbox-ai ARGV with ENV and its standard error a terminal COLUMNS wide (a pseudo-terminal; COLUMNS not set):
    (the finished process, what it said on that terminal - text, its line ends as "\\n")."""
    import fcntl
    import pty
    import struct
    import termios
    env = {key: value for key, value in env.items() if key != "COLUMNS"}
    env.pop("NO_COLOR" if colour else "FORCE_COLOR", None)
    env["FORCE_COLOR" if colour else "NO_COLOR"] = "1"
    leader, follower = pty.openpty()
    fcntl.ioctl(follower, termios.TIOCSWINSZ, struct.pack("HHHH", 24, columns, 0, 0))
    try:
        done = subprocess.run([str(ROOT / "sandbox-ai"), *argv], env=env, cwd=env.get("HOME"), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=follower, text=True, timeout=timeout)
    finally:
        os.close(follower)
    said = b""
    while True:
        try:
            chunk = os.read(leader, 65536)
        except OSError:  # (Linux: the terminal's other end closed)
            break
        if not chunk:
            break
        said += chunk
    os.close(leader)
    return done, said.decode(errors="replace").replace("\r\n", "\n")
