"""The agent's pre-check of a text (sandbox-ai-privacy-check): the real client in the sandbox, the proxy's real
pre-check server on a Unix socket and its real text checker (privacy.py serve) with invented rules. It is an oracle for
the rules: bounded, rate-limited, every call logged and shown to the human; the answer never holds a pattern or the
matched text."""
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402
from test_publish_check import RULES, push_config  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
rt = tp.rt


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


safeguards = load("sandbox_safeguards_precheck", "safeguards.py")
activity = load("sandbox_activity_precheck", "activity.py")


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def precheck(tmp_path):
    """The proxy's pre-check on a socket of its own (a short path: Unix sockets have a length limit)."""
    log = tmp_path / "connections.jsonl"
    fd = __import__("os").open(log, __import__("os").O_WRONLY | __import__("os").O_CREAT | __import__("os").O_APPEND,
                               0o600)
    server = rt.ProxyServer({"body_limit": 65536}, fd, run_dir=tmp_path, upstream=__import__("ssl").create_default_context())
    process = subprocess.Popen([sys.executable, "-I", str(ROOT / "sandbox/privacy.py"), "serve",
                                str(push_config(tmp_path))], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    server.text_checker = rt.TextChecker(process)
    short = Path(tempfile.mkdtemp(prefix="pc-", dir="/tmp"))
    socket_path = short / "privacy" / "check.sock"
    listener = rt.precheck_listener(socket_path)
    assert listener is not None
    clock = Clock()
    checks = rt.Precheck(server, clock=clock)
    threading.Thread(target=checks.serve, args=(listener,), daemon=True).start()

    class World:
        path, records_file = socket_path, log

        def ask(self, text=None, arguments=None, stdin=None):
            out, err = io.StringIO(), io.StringIO()
            if text is not None:
                stdin = io.BytesIO(text.encode() if isinstance(text, str) else text)
            status = rt.privacy_precheck(arguments or ["-"], socket_path=socket_path, out=out, err=err, stdin=stdin)
            return status, out.getvalue(), err.getvalue()

        def records(self):
            deadline = time.monotonic() + 2
            while True:
                found = [json.loads(line) for line in log.read_text().splitlines()]
                if found or time.monotonic() > deadline:
                    return found
                time.sleep(0.05)
    world = World()
    world.clock, world.checks = clock, checks
    yield world
    listener.close()
    process.stdin.close()
    process.wait(5)
    __import__("os").close(fd)
    __import__("shutil").rmtree(short, ignore_errors=True)


def test_a_text_is_checked_by_the_host_side_and_answered_without_the_pattern(precheck, tmp_path):
    status, out, err = precheck.ask("Release notes\nthe ORCA-7 build is out\nsee TCK-4242\n")
    assert status == 1, err
    assert out.splitlines() == ["2: [codename-orca] block: codename of an invented product",
                                "3: [ticket] warn: an invented internal ticket"]
    assert "ORCA" not in out and "TCK-4242" not in out and "\\b" not in out
    assert precheck.ask("only warnings: TCK-4242\n")[:2] == (0, "1: [ticket] warn: an invented internal ticket\n")
    assert precheck.ask("nothing to see\n")[:2] == (0, "no findings\n")
    note = tmp_path / "comment.md"
    note.write_text("about orca-7\n")
    assert precheck.ask(arguments=[str(note)])[0] == 1
    # every call is a record: how often, how much, how many findings - never the text or the line
    records = [r for r in precheck.records() if r.get("event") == "privacy-precheck"]
    assert [r["calls"] for r in records] == [1, 2, 3, 4]
    assert records[0]["found"] == 2 and records[0]["blocking"] == 1 and records[0]["bytes"] == 51
    log = precheck.records_file.read_text()
    assert "ORCA" not in log and "TCK-4242" not in log and "orca-7" not in log


def test_its_limits_size_and_rate_each_refusal_said_and_logged(precheck):
    status, _, err = precheck.ask("x" * (rt.PRECHECK_LIMIT + 1))
    assert status == 2 and "larger than 64 KiB" in err
    # a caller that skips the client's own limit is cut by the proxy too
    with __import__("socket").socket(__import__("socket").AF_UNIX) as raw:
        raw.connect(str(precheck.path))
        raw.sendall(b"y" * (rt.PRECHECK_LIMIT + 10))
        raw.shutdown(__import__("socket").SHUT_WR)
        answer = json.loads(raw.makefile("rb").readline())
    assert answer["ok"] is False and "larger than 64 KiB" in answer["refused"] and answer["findings"] == []
    for _ in range(rt.PRECHECK_CALLER_RATE[0] - 1):  # (the raw call above counted: one process, at most 20 a minute)
        assert precheck.ask("fine\n")[0] == 0
    status, _, err = precheck.ask("one more\n")
    assert status == 2 and "refused: more than 20 checks in 60 s from one process" in err
    precheck.clock.now += 61  # a minute later
    assert precheck.ask("fine again\n")[0] == 0
    records = [r for r in precheck.records() if r.get("event") == "privacy-precheck"]
    assert len(records) == 22 and records[-2]["refused"].startswith("more than 20 checks")  # (the client refused the first)
    # the human sees how often: Activity counts every call, Safeguards say the refusals and the first calls
    shown = activity.Connections(precheck.records_file.parent, precheck.records_file.name).poll([1 << 22],
                                                                                              time.time(), final=True)
    texts = [e["summary"] for e in shown]
    assert any(t.startswith("the agent asked the privacy pre-check (call 1 of the run") for t in texts), texts
    assert any("refused: more than 20 checks in 60 s" in t for t in texts), texts
    assert any(t.startswith("the agent asked the privacy pre-check") and "more time(s) (22 in this run)" in t
               for t in texts), texts
    found = [safeguards.from_connection(r, "run-1", safeguards.Redactor()) for r in records]
    refusals = [f for f in found if f and f["why"].startswith("refused")]
    assert len(refusals) == 2 and all(f["kind"] == "privacy-probe" for f in refusals)
    assert found[0]["what"].startswith("the agent asked the privacy pre-check (1 time(s) in this run")


def test_without_the_proxy_it_says_so_and_checks_nothing(tmp_path):
    out, err = io.StringIO(), io.StringIO()
    status = rt.privacy_precheck(["-"], socket_path=tmp_path / "none.sock", out=out, err=err,
                                 stdin=io.BytesIO(b"text"))
    assert status == 2 and err.getvalue().startswith("sandbox-ai-privacy-check: not available in this sandbox")
    assert "--no-proxy" in err.getvalue() and out.getvalue() == ""


def test_the_helper_is_in_the_session_s_bin_folder_and_on_the_path(tmp_path):
    launcher = load("sandbox_launcher_precheck", "agent_sandbox.py")
    path = launcher.write_privacy_helper(tmp_path / "bin")
    assert path.name == "sandbox-ai-privacy-check" and path.stat().st_mode & 0o111
    assert path.read_text().endswith('--internal-privacy-check "$@"\n')
    args = launcher.parse_args(["claude", "--workspace", str(tmp_path / "w")])
    assert launcher.agent_environment(args)["PATH"].startswith("/sandbox/session/bin:")
    # the folder of its socket is read-only for the agent (it cannot put another socket in its place), hidden from a
    # command run untrusted
    assert "/run/sandbox-privacy" in rt.UNTRUSTED_SYSTEM and rt.PRECHECK_DIR == Path("/run/sandbox-privacy")


def test_one_process_cannot_use_the_runs_calls_nor_ask_a_flood_of_text(precheck):
    """LP-8 (the user's security check 2026-12-13): the limits are the run's (30 calls, 256 KiB of text a minute) and one
    process's (20 calls): another process still gets its answer when one has used its own up, and a text of many
    guesses is bounded in size as well as in number."""
    checks = precheck.checks
    for _ in range(rt.PRECHECK_CALLER_RATE[0]):
        assert checks.answer(b"fine\n", caller=4242)["ok"]
    refused = checks.answer(b"fine\n", caller=4242)
    assert not refused["ok"] and "from one process" in refused["refused"] and "other processes may still ask" in refused["refused"]
    assert checks.answer(b"fine\n", caller=4243)["ok"]                      # another process
    for caller in range(5000, 5000 + rt.PRECHECK_RATE[0]):
        checks.answer(b"fine\n", caller=caller)
    assert checks.answer(b"fine\n", caller=1)["refused"].startswith("more than 30 checks in 60 s")   # the run's
    precheck.clock.now += 61
    big = b"a line of a guess\n" * 3000                                       # 52 KiB
    answers = [checks.answer(big, caller=n) for n in range(7)]
    assert [a["ok"] for a in answers] == [True] * 4 + [False] * 3
    assert answers[-1]["refused"].startswith("more than 256 KiB of text in 60 s")
    assert checks.answer(big, caller=None)["ok"] is False                    # (the budget is spent: unknown callers count too)
    precheck.clock.now += 61
    assert checks.answer(b"fine\n", caller=None)["ok"] and checks.answer(b"fine\n", caller=None)["ok"]  # (no process: no per-process limit)
