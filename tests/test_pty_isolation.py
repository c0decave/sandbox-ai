"""The ptys of the human in the sandbox (review 0.2.80 B, user 2026-12-13): every pty of the sandbox is in one devpts
instance with one user, so the agent could open the slave of the human's shell window, of the attach client's pty or
of `sandbox-ai shell`'s, read what is typed there (a passphrase) and paint into it.

Step a is TIOCEXCL on the slave: a second open fails (EBUSY) for a process without CAP_SYS_ADMIN - the agent has none.
TESTED, and not what the brief assumed: the kernel checks the flag on the command's own open of /dev/tty as well, so
git's login prompt, sudo and a pinentry find no terminal in an exclusive shell (ssh falls back to its standard input).
So the attach client's pty (tmux's client alone, through which every key passes) is exclusive always, and the human's
shells (the window "shell", `sandbox-ai shell`) when asked for (SANDBOX_AI_EXCLUSIVE_SHELL=1, `--env` of the start).
The permanent regression tests: real ptys, the real relays, a real tmux."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import struct
import subprocess
import sys
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("runtime_pty_isolation_tests", ROOT / "sandbox/runtime.py")
rt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rt)
EBUSY = 16


def has_sys_admin():
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("CapEff:"):
            return bool(int(line.split()[1], 16) & (1 << 21))
    return False


needs_no_caps = pytest.mark.skipif(has_sys_admin(), reason="CAP_SYS_ADMIN opens an exclusive terminal as well")
PROBE = ("import os, sys, time\n"
         "name = os.ttyname(0)\n"
         "try:\n"
         "    os.close(os.open('/dev/tty', os.O_RDWR))\n"
         "    own = 'ctty-ok'\n"
         "except OSError as exc:\n"
         "    own = 'ctty-' + str(exc.errno)\n"
         "sys.stdout.write('TTY=' + name + ' ' + own + '\\n')\n"
         "sys.stdout.flush()\n"
         "time.sleep(4)\n")
SEEN = rb"TTY=/dev/pts/[0-9]+ ctty-\w+"


def slave_of(output):
    found = re.search(rb"TTY=(/dev/pts/[0-9]+) (ctty-\w+)", output)
    return (found.group(1).decode(), found.group(2).decode()) if found else (None, None)


def second_open(name):
    try:
        os.close(os.open(name, os.O_RDWR | os.O_NOCTTY))
        return None
    except OSError as exc:
        return exc.errno


def collect(client, pattern, seconds=15):
    client.settimeout(0.5)
    data, deadline = b"", time.monotonic() + seconds
    while time.monotonic() < deadline and not re.search(pattern, data):
        try:
            data += client.recv(65536)
        except socket.timeout:
            pass
    return data


@needs_no_caps
def test_a_second_open_of_the_slave_fails_while_the_first_holder_goes_on():
    master, slave = os.openpty()
    name = os.ttyname(slave)
    assert second_open(name) is None  # (before: anyone opens it)
    assert rt.exclusive_tty(slave) is True
    assert second_open(name) == EBUSY
    os.write(master, b"typed\n")  # the holder and the master are as before
    assert os.read(slave, 100).startswith(b"typed")
    os.close(master)
    os.close(slave)


def test_exclusive_tty_says_false_for_what_is_no_terminal(tmp_path):
    with open(tmp_path / "f", "w") as plain:
        assert rt.exclusive_tty(plain.fileno()) is False


def run_relay_terminal(command, wanted):
    """The attach relay's handler (relay_terminal) on a socketpair with COMMAND on its pty; (what it sent, client, thread)."""
    server, client = socket.socketpair()
    thread = threading.Thread(target=rt.relay_terminal, args=(server, command), daemon=True)
    thread.start()
    client.sendall(rt.attach_frame(b"r", struct.pack("!HH", 24, 80)))
    return collect(client, wanted), client, thread


@needs_no_caps
def test_the_attach_clients_pty_cannot_be_opened_a_second_time():
    data, client, thread = run_relay_terminal([sys.executable, "-c", PROBE], SEEN)
    try:
        name, _ = slave_of(data)
        assert name, data
        assert second_open(name) == EBUSY
    finally:
        client.close()
        thread.join(10)


@needs_no_caps
@pytest.mark.skipif(shutil.which("tmux") is None, reason="needs tmux")
def test_a_real_tmux_attach_runs_on_the_exclusive_pty_and_keys_reach_its_window(tmp_path, monkeypatch):
    """What the human's terminal does: tmux's client on the relay's pty. It works with the pty exclusive, and the slave
    is closed to a second open meanwhile."""
    # The sandbox's environment always names a terminal (TERM, xterm-256color unless yours says another); without one
    # (GitHub's runners) tmux's client ends at once and its pty is gone (ENOENT, not EBUSY: CI 0.2.81).
    monkeypatch.setenv("TERM", "xterm-256color")
    socket_path = str(tmp_path / "tmux.sock")
    env = {name: value for name, value in os.environ.items() if name not in ("TMUX", "TMUX_PANE")}
    subprocess.run(["tmux", "-S", socket_path, "-f", "/dev/null", "new-session", "-d", "-s", "t", "-x", "80", "-y", "24",
                    "cat"], check=True, env=env)
    try:
        server, client = socket.socketpair()
        names = []
        original = os.openpty

        def recording():
            pair = original()
            names.append(os.ttyname(pair[1]))
            return pair
        os.openpty = recording
        try:
            thread = threading.Thread(target=rt.relay_terminal, args=(
                server, ["tmux", "-S", socket_path, "-f", "/dev/null", "attach", "-t", "t"]), daemon=True)
            thread.start()
            client.sendall(rt.attach_frame(b"r", struct.pack("!HH", 24, 80)))
            assert collect(client, rb"\x1b\[", 10)  # tmux drew its screen
        finally:
            os.openpty = original
        assert names and second_open(names[0]) == EBUSY
        client.sendall(rt.attach_frame(b"d", b"typed-through\r"))
        assert b"typed-through" in collect(client, rb"typed-through", 10)  # the key reached the window and came back
        client.close()
        thread.join(10)
    finally:
        subprocess.run(["tmux", "-S", socket_path, "kill-server"], env=env, capture_output=True)


def run_shell(monkeypatch, exclusive):
    if exclusive:
        monkeypatch.setenv(rt.EXCLUSIVE_SHELL_ENV, "1")
    else:
        monkeypatch.delenv(rt.EXCLUSIVE_SHELL_ENV, raising=False)
    server, client = socket.socketpair()
    thread = threading.Thread(target=rt.relay_shell, args=(server,), daemon=True)
    thread.start()
    request = json.dumps({"argv": [sys.executable, "-c", PROBE], "tty": True, "term": "xterm"}).encode()
    client.sendall(rt.attach_frame(b"c", request))
    return collect(client, SEEN), client, thread


@needs_no_caps
def test_sandbox_ai_shells_pty_is_exclusive_when_asked_for_and_then_its_own_dev_tty_is_closed_too(monkeypatch):
    data, client, thread = run_shell(monkeypatch, True)
    try:
        name, own = slave_of(data)
        assert name, data
        assert second_open(name) == EBUSY
        assert own == "ctty-16"  # the cost, as the kernel has it: /dev/tty of the command itself (git's, sudo's prompt)
    finally:
        client.close()
        thread.join(10)


@needs_no_caps
def test_sandbox_ai_shells_pty_is_as_before_by_default_so_that_prompts_work(monkeypatch):
    data, client, thread = run_shell(monkeypatch, False)
    try:
        name, own = slave_of(data)
        assert name and own == "ctty-ok", data  # /dev/tty: git, ssh, sudo prompts
        assert second_open(name) is None  # (the residual: see the notes of PENT-06 and step b)
    finally:
        client.close()
        thread.join(10)


def window(*words):
    """The window "shell" as tmux starts it: the entry on a real pty with it as the controlling terminal."""
    master, slave = os.openpty()
    name = os.ttyname(slave)
    import fcntl
    import termios
    child = subprocess.Popen([sys.executable, "-I", "-S", str(ROOT / "sandbox/runtime.py"), *words], stdin=slave, stdout=slave,
                             stderr=slave, start_new_session=True,
                             preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
    os.close(slave)
    data, deadline = b"", time.monotonic() + 15
    while time.monotonic() < deadline and b"ctty-" not in data:
        data += os.read(master, 4096)
    child.kill()
    child.wait()
    os.close(master)
    return name, data


@needs_no_caps
def test_the_shell_window_started_behind_the_exclusive_entry_is_closed_to_a_second_open():
    name, data = window(rt.EXCLUSIVE_TTY, "--", sys.executable, "-c", PROBE)
    assert slave_of(data)[0] == name
    # (its own /dev/tty is closed as well: ctty-16, see above)
    master, slave = os.openpty()
    assert second_open(os.ttyname(slave)) is None  # (a pty nobody made exclusive)
    os.close(master)
    os.close(slave)


def test_the_shell_window_is_the_exclusive_one_only_when_asked_for_and_the_agents_window_never():
    plain = rt.tmux_command(["codex"], detached=False, confine=True)
    assert rt.EXCLUSIVE_TTY not in " ".join(plain) and plain[plain.index("shell") + 3] == "bash"
    asked = rt.tmux_command(["codex"], detached=False, confine=True, exclusive=True)
    assert asked.count(rt.exclusive_shell()) == 1 and asked[asked.index("shell") + 3] == rt.exclusive_shell()
    assert rt.EXCLUSIVE_TTY not in " ".join(asked[:asked.index("new-window")])  # the agent's own pty is the agent's
    script = rt.tmux_command(["codex"], detached=True, confine=True, exclusive=True)[2]
    assert script.count(rt.EXCLUSIVE_TTY) == 1
    assert rt.EXCLUSIVE_TTY not in rt.tmux_command(["codex"], detached=True, confine=True)[2]
    assert rt.shells_exclusive({rt.EXCLUSIVE_SHELL_ENV: "1"}) and not rt.shells_exclusive({}) \
        and not rt.shells_exclusive({rt.EXCLUSIVE_SHELL_ENV: "0"})


def test_exclusive_window_without_a_command_or_a_terminal_still_runs_and_says_what_it_could_not(capsys):
    ran = []
    assert rt.exclusive_window(["--"], execute=lambda *a: ran.append(a)) == 2 and ran == []
    sinks = []
    assert rt.exclusive_window(["--", "bash"], execute=lambda program, argv: sinks.append((program, argv)),
                               ioctl=lambda fd, op: (_ for _ in ()).throw(OSError(25, "no tty")), out=sys.stdout) == 0
    assert sinks == [("bash", ["bash"])]
    assert rt.exclusive_window(["--", "/nonexistent/program"], out=sys.stdout) == 127


# --- F3 (security check 2026-12-13): the relays held the pipes to the supervisor and were dumpable ---------------------

def has_cap(bit):
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("CapEff:"):
            return bool(int(line.split()[1], 16) & (1 << bit))
    return False


def test_the_relays_make_themselves_not_dumpable_before_they_serve(monkeypatch):
    order = []
    monkeypatch.setattr(rt, "not_dumpable", lambda *a: order.append("dumpable off"))
    monkeypatch.setattr(rt, "serve_relay", lambda *a, **k: order.append("serve"))
    rt.attach_relay("fd:99", ["tmux"])
    rt.shell_relay("fd:99")
    assert order == ["dumpable off", "serve", "dumpable off", "serve"]


@pytest.mark.skipif(has_cap(19), reason="CAP_SYS_PTRACE opens a non-dumpable process as well")
def test_a_process_of_the_same_user_cannot_open_the_fds_of_a_relay(tmp_path):
    """The real relay: /proc/PID/fd/N and environ of a dumpable process open for the same user (what wrote forged system
    lines into the supervisor's pipes); the relay's do not."""
    plain = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], stdout=subprocess.PIPE)
    relay = subprocess.Popen([sys.executable, "-I", "-S", str(ROOT / "sandbox/runtime.py"), "--internal-shell-relay",
                              str(tmp_path / "shell.sock")], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for _ in range(100):
            if (tmp_path / "shell.sock").exists():
                break
            time.sleep(0.05)
        assert (tmp_path / "shell.sock").exists()
        try:
            os.close(os.open(f"/proc/{plain.pid}/environ", os.O_RDONLY))
        except OSError:
            pytest.skip("this system keeps /proc/PID/environ of a dumpable process from the same user as well")
        for name in ("environ", "fd/1"):
            with pytest.raises(PermissionError):
                os.open(f"/proc/{relay.pid}/{name}", os.O_RDONLY)
    finally:
        plain.kill()
        relay.kill()
        plain.wait()
        relay.wait()


# --- R2+X3 (security check 2026-12-13): the end records of the session folder, which the agent writes -------------------

def test_a_named_pipe_or_a_link_where_the_agents_exit_is_read_is_not_waited_for_or_followed(tmp_path):
    fifo = tmp_path / "agent-exit"
    os.mkfifo(fifo)
    started = time.monotonic()
    assert rt.read_agent_exit(str(fifo)) is None and time.monotonic() - started < 2  # (a read-open would wait for a writer)
    (tmp_path / "real").write_text("3 1797000000")
    os.symlink(tmp_path / "real", tmp_path / "link")
    assert rt.read_agent_exit(str(tmp_path / "link")) is None
    assert rt.read_agent_exit(str(tmp_path / "real")) == (3, 1797000000)
    for text in ("", "3", "3 x", "-1 5", "3 5 7", "x" * 100, "3 " + "9" * 60, "99999999999 5"):
        (tmp_path / "bad").write_text(text)
        assert rt.read_agent_exit(str(tmp_path / "bad")) is None, text
    assert rt.read_agent_exit(str(tmp_path / "missing")) is None


def test_the_record_replaces_what_the_agent_left_in_its_place_and_follows_no_link(tmp_path):
    outside = tmp_path / "outside"
    outside.write_text("keep")
    for kind in ("fifo", "link", "file"):
        target = tmp_path / f"ended-{kind}"
        {"fifo": lambda: os.mkfifo(target), "link": lambda: os.symlink(outside, target),
         "file": lambda: target.write_text("x")}[kind]()
        assert rt.replace_file(str(target), "new\n") is True
        assert target.read_text() == "new\n" and not target.is_symlink() and outside.read_text() == "keep", kind
    (tmp_path / "ended-dir").mkdir()
    assert rt.replace_file(str(tmp_path / "ended-dir"), "x") is False  # a folder there: no record, no hang, no error
    assert rt.replace_file(str(tmp_path / "no/such/folder/ended"), "x") is False


def test_record_end_writes_the_hosts_record_and_says_status_and_seconds(tmp_path, capsys):
    exit_file, ended = tmp_path / "agent-exit", tmp_path / "ended"
    os.mkfifo(ended)  # the agent's pipe where the guard writes
    exit_file.write_text("3 1000100")
    assert rt.record_end("1000000", str(exit_file), str(ended)) == 0
    assert capsys.readouterr().out == "3 100\n" and json.loads(ended.read_text()) == {"status": 3, "seconds": 100}
    assert stat.S_ISREG(ended.lstat().st_mode)
    for begun, text in (("1000000", "garbage"), ("1000200", "3 1000100"), ("not a number", "3 1000100")):
        exit_file.write_text(text)
        assert rt.record_end(begun, str(exit_file), str(ended)) == 0
        assert capsys.readouterr().out == "null null\n" and json.loads(ended.read_text()) == {"status": None, "seconds": None}


def test_the_agents_window_writes_its_exit_by_a_rename_and_takes_only_numbers(tmp_path):
    path = tmp_path / "agent-exit"
    os.mkfifo(path)
    assert rt.write_agent_exit("3", "1797000000", str(path)) == 0
    assert path.read_text() == "3 1797000000" and stat.S_ISREG(path.lstat().st_mode)
    assert rt.write_agent_exit("3; rm -rf", "1", str(path)) == 2 and rt.write_agent_exit("3", "x", str(path)) == 2
    assert rt.write_agent_exit("3", "1", str(tmp_path / "no/such/folder")) == 1


def test_the_host_names_the_exit_status_the_sandboxs_word():
    sessions = importlib.util.spec_from_file_location("sessions_for_pty_tests", ROOT / "sandbox/sessions.py")
    module = importlib.util.module_from_spec(sessions)
    sessions.loader.exec_module(module)
    text = module.ended_why({"status": 0, "seconds": 9, "seen": None})
    assert text.startswith("its agent exited with status 0 after 9 s, and the shell window closed")
    assert "the sandbox's word" in text and "can write that status itself" in text
    assert "word" not in module.ended_why({"status": None, "seconds": None, "seen": None})
