"""The Copy to the clipboard bar for a session started before 0.2.89 (the user, 2026-12-28: "das in zwischenablage
kopieren scheint auch noch nicht drin zu sein"): its tmux server runs with tmux's own defaults (set-clipboard
external: a program's OSC 52 stays in tmux; no clipboard feature for a terminal other than xterm*; no hooks), and an
update of sandbox-ai changes nothing of a server that runs. Every attach gives the server the runtime's options again
(sessions.tmux_options_now, through the session's shell relay), before its client attaches - the same each time.
Real tmux, the real relays, the real attach client and its terminal filter; the session's records as test_sessions
makes them."""
import base64
import contextlib
import functools
import os
import pty
import re
import select
import shutil
import subprocess
import tempfile
import threading
import time
from unittest.mock import Mock

import pytest

from test_sessions import isolated, m, make_session, podman_volumes  # noqa: F401 - (fixtures: autouse)

TMUX = pytest.mark.skipif(not shutil.which("tmux"), reason="needs tmux")
RT = m.launcher().RUNTIME


@contextlib.contextmanager
def old_server(monkeypatch, term="screen-256color"):
    """A tmux server as a session of 0.2.88 has it: no option of the runtime's (tmux's defaults), the session
    "sandbox" with a shell; found by every tmux of this process and its children (TMUX_TMPDIR: short, a socket's
    path has ~100 bytes). TERM: the terminal the relay's tmux client says it is (no xterm*: no clipboard feature of
    tmux's own)."""
    folder = tempfile.mkdtemp(prefix="sai-clip-", dir="/tmp")
    monkeypatch.setenv("TMUX_TMPDIR", folder)
    monkeypatch.delenv("TMUX", raising=False)
    monkeypatch.setenv("TERM", term)
    tmux = ["tmux", "-f", "/dev/null"]
    try:
        subprocess.run([*tmux, "new-session", "-d", "-s", "sandbox", "-x", "80", "-y", "24", "sh"], check=True,
                       timeout=20)
        yield tmux
    finally:
        subprocess.run([*tmux, "kill-server"], capture_output=True, timeout=20)
        shutil.rmtree(folder, ignore_errors=True)


def shown(tmux, *args):
    return subprocess.run([*tmux, *args], capture_output=True, text=True, timeout=20).stdout


@TMUX
def test_the_options_again_set_a_running_server_and_stay_the_same_each_time(monkeypatch):
    with old_server(monkeypatch) as tmux:
        assert "set-clipboard external" in shown(tmux, "show-options", "-s")  # (tmux's default: the bar never asked)
        for _ in range(3):
            subprocess.run([*tmux, *RT.TMUX_ATTACH_OPTIONS], timeout=20, capture_output=True)
        server = shown(tmux, "show-options", "-s")
        assert "set-clipboard on" in server and "escape-time 10" in server
        assert server.count("] *:clipboard") == 1 and server.count("Sync=") == 1, server
        hooks = shown(tmux, "show-hooks", "-g")
        assert "after-load-buffer[0]" in hooks and "after-set-buffer[0]" in hooks and "buffer[1]" not in hooks, hooks
        assert "bell-action any" in shown(tmux, "show-options", "-g")
    # A new start's own options and these name the same: what a start sets, an attach sets again (marked as given).
    assert RT.TMUX_ATTACH_OPTIONS[:5] == ("set-option", "-so", RT.TMUX_OPTIONS_MARK, "1", ";")
    assert RT.TMUX_OPTIONS[-5:] == ("set-option", "-s", RT.TMUX_OPTIONS_MARK, "1", ";")
    assert [re.sub(r"\[\d+\]$", "", w).lstrip(",") for w in RT.TMUX_ATTACH_OPTIONS[5:]] == \
        [{"-sa": "-s"}.get(w, w).lstrip(",") for w in RT.TMUX_OPTIONS[:-5]]


@TMUX
def test_a_setting_the_human_made_in_tmux_stays_at_the_next_attach(monkeypatch):
    """The options went again at every attach, over what the human had set in tmux since (bell-action none,
    set-clipboard off): they go only to a server without sandbox-ai's mark - an old start's, once - and a start's own
    server has the mark from its start on (0.2.90 review L9)."""
    with old_server(monkeypatch) as tmux:
        subprocess.run([*tmux, *RT.TMUX_ATTACH_OPTIONS], check=True, timeout=20, capture_output=True)
        assert "bell-action any" in shown(tmux, "show-options", "-g")
        subprocess.run([*tmux, "set-option", "-g", "bell-action", "none", ";", "set-option", "-s", "set-clipboard",
                        "off"], check=True, timeout=20)
        subprocess.run([*tmux, *RT.TMUX_ATTACH_OPTIONS], timeout=20, capture_output=True)
        assert "bell-action none" in shown(tmux, "show-options", "-g")
        assert "set-clipboard off" in shown(tmux, "show-options", "-s")
        subprocess.run([*tmux, "kill-server"], capture_output=True, timeout=20)
        # (the killed server goes away after its client's answer: a client at once can still reach it as it ends)
        deadline = time.time() + 10
        while subprocess.run([*tmux, "list-sessions"], capture_output=True, timeout=20).returncode == 0 \
                and time.time() < deadline:
            time.sleep(0.05)
        time.sleep(0.2)
        subprocess.run([*tmux, *RT.TMUX_OPTIONS, "new-session", "-d", "-s", "sandbox", "sh"], check=True, timeout=20)
        subprocess.run([*tmux, "set-option", "-g", "bell-action", "none"], check=True, timeout=20)
        subprocess.run([*tmux, *RT.TMUX_ATTACH_OPTIONS], timeout=20, capture_output=True)
        assert "bell-action none" in shown(tmux, "show-options", "-g")


def relays(directory):
    """The session's two relays, served as its sandbox serves them (runtime.serve_relay: attach and shell) on the
    sockets a start of 0.1.117 on has (tmux/relay)."""
    folder = directory / "tmux" / "relay"
    folder.mkdir(parents=True, exist_ok=True)
    for kind, handler, extra in (("attach", RT.relay_terminal, ["tmux", "attach", "-t", "sandbox"]),
                                 ("shell", RT.relay_shell, "/")):
        threading.Thread(target=RT.serve_relay, args=(str(folder / f"{kind}.sock"), handler, extra),
                         daemon=True).start()
    deadline = time.time() + 10
    while not all((folder / f"{kind}.sock").exists() for kind in ("attach", "shell")) and time.time() < deadline:
        time.sleep(0.05)


def osc52s(data):
    return [base64.b64decode(x) for x in re.findall(rb"\x1b\]52;[a-z0-7]*;([A-Za-z0-9+/=]+)(?:\x07|\x1b\\)", data)]


@TMUX
def test_an_attach_to_a_session_of_before_passes_a_copy_on_as_osc52(tmp_path, monkeypatch):
    """`sandbox-ai attach` (and the app's tab, the web page's terminal: they run it) to a session whose tmux has
    none of the options: a program's own OSC 52 (Claude Code's copy of a selection) and a copy into tmux's buffer
    reach the attached terminal as OSC 52 - the app asks with its bar then."""
    monkeypatch.setenv(RT.TERMINAL_FILTER_ENV, "clipboard")  # (the app's terminal tab: it asks before it copies)
    with old_server(monkeypatch) as tmux:
        data = make_session("z", pid=71, tmp_path=tmp_path)
        data["shell_relay"] = m.SEALED_RELAYS
        m.save("z", data)
        relays(m.session_dir("z"))
        master, slave = pty.openpty()
        real = m.launcher().attach_client
        monkeypatch.setattr(m.launcher(), "attach_client",
                            lambda path, said=None: real(path, stdin=slave, stdout=slave, said=said))
        got, lock, seen = bytearray(), threading.Lock(), {}

        def reader():  # (the terminal: what the attach writes)
            while True:
                try:
                    data = os.read(master, 65536)
                except OSError:
                    return
                if not data:
                    return
                with lock:
                    got.extend(data)

        def wait(until, seconds=8):
            end = time.time() + seconds
            while time.time() < end:
                with lock:
                    if until(bytes(got)):
                        return True
                time.sleep(0.05)
            return False

        def copies():  # (the human selects in the agent's tab, while attached)
            try:
                for _ in range(100):  # (until its client is attached: a copy before that reaches no terminal)
                    if shown(tmux, "list-clients").strip():
                        break
                    time.sleep(0.1)
                time.sleep(0.5)
                subprocess.run([*tmux, "send-keys", "-t", "sandbox", "printf '\\033]52;c;%s\\a' "
                                + base64.b64encode(b"claude's selection").decode(), "Enter"], check=True, timeout=20)
                seen["own"] = wait(lambda g: b"claude's selection" in osc52s(g))
                subprocess.run([*tmux, "load-buffer", "-"], input=b"a buffer", check=True, timeout=20)
                seen["buffer"] = wait(lambda g: b"a buffer" in osc52s(g))
                time.sleep(0.5)
            finally:
                subprocess.run([*tmux, "detach-client", "-a"], capture_output=True, timeout=20)
                subprocess.run([*tmux, "kill-server"], capture_output=True, timeout=20)
        threading.Thread(target=reader, daemon=True).start()
        driver = threading.Thread(target=copies, daemon=True)
        driver.start()
        try:
            status = m.attach("z")  # (here: a terminal's attach takes SIGWINCH, in the main thread only)
        finally:
            driver.join(30)
            os.close(slave)
        with lock:
            out = bytes(got)
        os.close(master)
        assert seen == {"own": True, "buffer": True}, (seen, out[-600:])
        assert osc52s(out).count(b"a buffer") == 1 and osc52s(out).count(b"claude's selection") == 1
        assert status == 0



def test_on_a_mac_the_options_go_through_podman_exec_to_the_shell_relay(tmp_path, monkeypatch):
    data = make_session("mac", pid=72, tmp_path=tmp_path)
    data["shell_relay"] = m.SEALED_RELAYS
    monkeypatch.setattr(m.launcher(), "machine_record", lambda record: True)
    monkeypatch.setattr(m.launcher(), "machine_exec", lambda record, args, interactive=True, tty=False:
                        ["podman", "exec", *(["--interactive"] if interactive else []), "c", "runtime.py", *args])
    runner = Mock(return_value=subprocess.CompletedProcess([], 0, b"", b""))
    m.tmux_options_now("mac", data, runner=runner)
    argv = runner.call_args.args[0]
    assert argv[:4] == ["podman", "exec", "c", "runtime.py"]  # (not interactive: nothing of this terminal's)
    assert argv[4:7] == ["--internal-shell-client", RT.RELAY_SHELL, "pipe"]
    assert argv[7:] == ["tmux", *RT.TMUX_ATTACH_OPTIONS]
    # (bounded as on Linux: a podman exec that hangs keeps an attach waiting TMUX_OPTIONS_WAIT at most - review L4)
    assert runner.call_args.kwargs["timeout"] == m.TMUX_OPTIONS_WAIT


def test_a_session_whose_options_cannot_be_given_is_attached_all_the_same(tmp_path, monkeypatch):
    """No shell relay (a start before 0.1.97), one that hangs or refuses: the attach goes on, nothing said."""
    data = make_session("old", pid=73, tmp_path=tmp_path)
    m.tmux_options_now("old", data)  # (no relay at all: nothing, at once)
    monkeypatch.setattr(m, "TMUX_OPTIONS_WAIT", 0.2)
    folder = m.session_dir("old") / "tmux"
    (folder / "shell.sock").touch()  # (there, but no socket)
    begun = time.monotonic()
    m.tmux_options_now("old", data)
    assert time.monotonic() - begun < 5
    hanging = Mock(side_effect=subprocess.TimeoutExpired("podman", 1))
    monkeypatch.setattr(m.launcher(), "machine_record", lambda record: True)
    m.tmux_options_now("old", data, runner=hanging)  # (raises nothing)
