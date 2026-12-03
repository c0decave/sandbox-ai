"""How fast an MCP server is there for the agent (performance round 2, 0.2.67): what was waited for without a reason,
guarded by what it does, never by a wall clock.

- runcached.py: a script of the folder run from its cached bytecode (Python compiles a script it is started with at
  every start: runtime.py 0.45 s, mcp.py 0.13 s - of each server's start and of each connection's watch), with the
  script's own argv, name, environment and exit status;
- the wait for a server's socket: short waits first (a socket there after a few ms is seen then), 0.2 s at most;
- the start's servers do not ask Podman again for the image its own check found there."""
import importlib.util
import itertools
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("sandbox_mcp_speed_test", "mcp.py")

SCRIPT = '''import os, sys
print(__name__, sys.argv[1:], os.path.basename(__file__), sys.modules["__main__"].__file__ == __file__)
print("err", file=sys.stderr)
sys.exit(int(sys.argv[1]))
'''


def run(*command, **options):
    return subprocess.run([sys.executable, "-I", *command], capture_output=True, text=True, timeout=60, **options)


# --- runcached.py ---------------------------------------------------------------------------------------------------

def test_cached_script_names_the_shim_then_the_script():
    assert m.cached_script("runtime.py") == [sys.executable, "-I", str(SANDBOX / "runcached.py"),
                                             str(SANDBOX / "runtime.py")]


def test_a_script_run_cached_is_the_same_process_as_run_plain(tmp_path):
    script = tmp_path / "tool.py"
    script.write_text(SCRIPT)
    plain = run(str(script), "3", "--x", "a b")
    cached = run(str(SANDBOX / "runcached.py"), str(script), "3", "--x", "a b")
    assert (cached.returncode, cached.stdout, cached.stderr) == (plain.returncode, plain.stdout, plain.stderr)
    assert plain.returncode == 3 and plain.stdout.startswith("__main__ ['3', '--x', 'a b'] tool.py True")


def test_a_script_run_cached_is_compiled_once(tmp_path):
    script = tmp_path / "tool.py"
    script.write_text(SCRIPT)
    assert not (tmp_path / "__pycache__").exists()
    run(str(SANDBOX / "runcached.py"), str(script), "0")
    assert len(list((tmp_path / "__pycache__").glob("tool.*.pyc"))) == 1, "the first run leaves its bytecode"
    script.write_text(SCRIPT.replace('"err"', '"changed"'))  # (a changed file is compiled again, not run stale)
    again = run(str(SANDBOX / "runcached.py"), str(script), "0")
    assert again.stderr == "changed\n"


def test_a_script_that_fails_or_is_not_there_fails_the_same_way(tmp_path):
    broken = tmp_path / "broken.py"
    broken.write_text("raise ValueError('boom')\n")
    plain, cached = run(str(broken)), run(str(SANDBOX / "runcached.py"), str(broken))
    assert plain.returncode == cached.returncode == 1 and "ValueError: boom" in cached.stderr
    assert run(str(SANDBOX / "runcached.py"), str(tmp_path / "gone.py")).returncode != 0
    assert run(str(SANDBOX / "runcached.py")).returncode == 2, "no script: the usage, status 2"


def test_the_mcp_scripts_run_cached_as_they_run_plain(tmp_path):
    """The two the commands now start through the shim: the same answers as run directly."""
    for args in (["mcp.py", "--internal-watch"], ["runtime.py", "--internal-mcp-bridge", str(tmp_path / "none.sock")]):
        plain = run(str(SANDBOX / args[0]), *args[1:])
        cached = run(str(SANDBOX / "runcached.py"), str(SANDBOX / args[0]), *args[1:])
        assert (cached.returncode, cached.stdout, cached.stderr) == (plain.returncode, plain.stdout, plain.stderr)
        assert plain.returncode != 0


def test_each_connection_and_each_bridge_start_through_the_shim(tmp_path):
    watch = m.watched(tmp_path, "srv", {}, ["podman", "run", "img"])
    assert watch[:4] == m.cached_script("mcp.py") and watch[4] == "--internal-watch" and watch[-3:] == ["podman", "run",
                                                                                                        "img"]


# --- the wait for the socket ----------------------------------------------------------------------------------------

def test_poll_delays_start_short_double_and_stop_at_the_cap():
    delays = list(itertools.islice(m.poll_delays(), 12))
    assert delays[0] == 0.01 and delays[:5] == [0.01, 0.02, 0.04, 0.08, 0.16]
    assert delays[5:] == [0.2] * 7 and max(delays) == 0.2
    assert list(itertools.islice(m.poll_delays(first=0.5, cap=0.2), 2)) == [0.2, 0.2]


def test_a_socket_that_is_there_early_is_seen_after_a_short_wait(tmp_path):
    sock = tmp_path / "server.sock"
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        if len(slept) == 2:
            sock.touch()
    process = Mock(poll=Mock(return_value=None))
    m.wait_for_socket(sock, tmp_path / "log", process, sleep=sleep)
    assert slept == [0.01, 0.02], "seen at the third look, after 30 ms of waiting, not 0.4 s"


def test_a_slow_server_is_looked_at_every_0_2_s_as_before(tmp_path):
    sock = tmp_path / "server.sock"
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        if len(slept) == 9:
            sock.touch()
    m.wait_for_socket(sock, tmp_path / "log", Mock(poll=Mock(return_value=None)), sleep=sleep)
    assert slept == [0.01, 0.02, 0.04, 0.08, 0.16, 0.2, 0.2, 0.2, 0.2]


def test_a_server_that_ended_is_told_at_the_first_look_with_its_log(tmp_path):
    (tmp_path / "log").write_text("image missing\n")
    slept = []
    with pytest.raises(RuntimeError, match="image missing"):
        m.wait_for_socket(tmp_path / "server.sock", tmp_path / "log", Mock(poll=Mock(return_value=1), returncode=1),
                          sleep=slept.append)
    assert slept == []


def test_a_server_that_never_comes_up_gives_up_at_its_deadline(tmp_path):
    now = [0.0]

    def sleep(seconds):
        now[0] += seconds
    with pytest.raises(RuntimeError, match="did not become ready"):
        m.wait_for_socket(tmp_path / "server.sock", tmp_path / "log", Mock(poll=Mock(return_value=None)), timeout=5,
                          clock=lambda: now[0], sleep=sleep)
    assert 120 <= now[0] <= 125, "(past its time it waits as long as its log says new lines: none here)"


# --- the image asked once per start ---------------------------------------------------------------------------------

def test_an_image_the_start_found_there_is_not_asked_again(monkeypatch):
    asked = []
    monkeypatch.setattr(m, "image_present", lambda image: asked.append(image) or True)
    now = [100.0]
    a = SimpleNamespace(mcp_images_there={"img-a": 90.0})
    present = m.image_there_before(a, clock=lambda: now[0])
    assert present("img-a") is True and asked == [], "found there 10 s ago by this start's own check"
    assert present("img-b") is True and asked == ["img-b"], "one the check did not find: asked"
    now[0] = 90.0 + m.IMAGE_FRESH + 1
    assert present("img-a") is True and asked == ["img-b", "img-a"], "an old answer is asked again"


def test_a_start_without_answers_or_a_server_started_alone_asks_podman(monkeypatch):
    monkeypatch.setattr(m, "image_present", lambda image: False)
    for a in (SimpleNamespace(), SimpleNamespace(mcp_images_there=None), SimpleNamespace(mcp_images_there={})):
        assert m.image_there_before(a)("img") is False, "an image that is gone is still refused"


def test_a_clock_that_went_back_never_trusts_an_answer(monkeypatch):
    monkeypatch.setattr(m, "image_present", lambda image: None)
    present = m.image_there_before(SimpleNamespace(mcp_images_there={"img": 500.0}), clock=lambda: 100.0)
    assert present("img") is None


def test_a_running_start_asks_podman_once_for_an_image_it_found_there(tmp_path, monkeypatch):
    """ensure_running_locked's check of a server's image (runnable_problems) takes the start's answer."""
    asked = []
    monkeypatch.setattr(m, "image_present", lambda image: asked.append(image) or True)
    monkeypatch.setattr(m, "image_init", lambda name, definition: None)
    a = SimpleNamespace(backend="podman", mcp_images_there={"img": __import__("time").monotonic()})
    definition = {"image": "img", "network": "none"}
    assert m.runnable_problems("srv", definition, a, definition, m.image_there_before(a)) == ([], [])
    assert asked == []
