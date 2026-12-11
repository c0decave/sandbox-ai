"""The privacy check's process (privacy.py serve) ended during a run (2026-11-30: after the sandbox's memory ran
full, every push was refused with "the privacy check is not available: [Errno 32] Broken pipe" for the rest of the
run). The proxy cannot start it again (it has no privileges left), so:

- each check runs in a child of its own: a check that is killed (the memory limit's SIGTERM, the OOM killer) refuses
  that one push or write and says so; the server answers the next one;
- once the server itself has ended, the refusal says that and how to get it back (start the sandbox again), not
  "Broken pipe"."""

import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_privacy_ended", ROOT / "sandbox/privacy.py")
p = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(p)
RT_SPEC = importlib.util.spec_from_file_location("sandbox_runtime_ended", ROOT / "sandbox/runtime.py")
rt = importlib.util.module_from_spec(RT_SPEC)
RT_SPEC.loader.exec_module(rt)


def serve_lines(tmp_path, requests, **kw):
    config = tmp_path / "push.json"
    config.write_text(json.dumps({"workspaces": []}))
    out = io.StringIO()
    assert p.serve(config, stdin=io.StringIO("".join(json.dumps(r) + "\n" for r in requests)), stdout=out, **kw) == 0
    return [json.loads(line) for line in out.getvalue().splitlines()]


def dies_on_request(monkeypatch, how):
    def answer(config, request):
        if request.get("die"):
            how()
        return {"ok": True, "checked": True, "findings": [], "n": request.get("n")}
    monkeypatch.setattr(p, "answer_request", answer)


@pytest.mark.parametrize("how, said", [
    (lambda: os.kill(os.getpid(), signal.SIGKILL), "SIGKILL"),
    (lambda: os.kill(os.getpid(), signal.SIGTERM), "SIGTERM"),
    (lambda: os._exit(3), "exit 3"),
])
def test_a_check_that_is_killed_refuses_that_one_request_and_the_next_is_answered(tmp_path, monkeypatch, how, said):
    dies_on_request(monkeypatch, how)
    first, second, third = serve_lines(tmp_path, [{"n": 1}, {"n": 2, "die": True}, {"n": 3}], apart=True)
    assert first["ok"] and first["n"] == 1 and third["ok"] and third["n"] == 3
    assert second["ok"] is False and second["checked"] is True and second["error"]
    assert said in second["message"] and "ended" in second["message"] and "try again" in second["message"]


def test_a_check_apart_answers_as_one_in_the_server_would(tmp_path, monkeypatch):
    """Same answers, failures included, with and without the child."""
    def answer(config, request):
        if request.get("fail"):
            raise RuntimeError("git said no")
        return {"ok": True, "n": request["n"], "text": "ü\n" * 3}
    monkeypatch.setattr(p, "answer_request", answer)
    requests = [{"n": 1}, {"n": 2, "fail": True}, {"n": 3}]
    assert serve_lines(tmp_path, requests, apart=True) == serve_lines(tmp_path, requests)


def test_a_check_with_a_half_written_answer_is_refused_not_taken(tmp_path, monkeypatch):
    """A child whose answer is cut (no complete JSON): refused, never read as half a verdict."""
    monkeypatch.setattr(p, "answer_request", lambda config, request: {"ok": True, "big": "x" * 300000})
    parent, real_dumps = os.getpid(), json.dumps
    monkeypatch.setattr(p.json, "dumps", lambda value, *a, **kw: real_dumps(value, *a, **kw)[:1000]
                        if os.getpid() != parent else real_dumps(value, *a, **kw))
    (answer,) = serve_lines(tmp_path, [{"n": 1}], apart=True)
    assert answer["ok"] is False and answer["error"] and "no complete answer" in answer["message"]


def test_the_served_checker_runs_its_checks_apart(monkeypatch):
    seen = []
    monkeypatch.setattr(p, "serve", lambda path, **kw: seen.append((path, kw)) or 0)
    assert p.main(["serve", "/x/push.json"]) == 0
    assert seen == [("/x/push.json", {"apart": True})]


def ended_process(code_or_signal):
    process = subprocess.Popen([sys.executable, "-I", "-c", "import sys, time\nsys.stdin.readline()\ntime.sleep(60)"],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    if code_or_signal == "killed":
        process.kill()
    else:
        process.stdin.write(b"\n")
        process.stdin.flush()
        process.kill()
    process.wait(10)
    return process


def proxy_with(tmp_path, checker):
    fd = os.open(tmp_path / "log.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    return rt.ProxyServer({"body_limit": 65536}, fd, checker, run_dir=tmp_path)


def test_a_push_after_the_checker_ended_says_so_and_how_to_get_it_back(tmp_path):
    process = ended_process("killed")
    try:
        verdict = proxy_with(tmp_path, process).ask_checker({"url": "https://github.com/a/b", "commands": []})
    finally:
        process.stdout.close()
        process.stdin.close()
    message = verdict["message"]
    assert verdict["ok"] is False
    assert "the privacy check has ended (SIGKILL" in message and "Broken pipe" not in message
    assert "sandbox-ai resume" in message and "--restart" in message


def test_a_checker_that_ends_while_asked_is_said_ended(tmp_path):
    """It ends between the request and its answer (EOF on its output): not "no answer from the privacy check"."""
    process = subprocess.Popen([sys.executable, "-I", "-c", "import sys\nsys.stdin.readline()\nsys.exit(5)"],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        verdict = proxy_with(tmp_path, process).ask_checker({"url": "https://github.com/a/b", "commands": []})
    finally:
        process.wait(10)
        process.stdout.close()
        process.stdin.close()
    assert verdict["ok"] is False and "the privacy check has ended (exit 5" in verdict["message"]


def test_a_checked_write_after_the_text_checker_ended_says_so(tmp_path):
    process = ended_process("killed")
    try:
        with pytest.raises(ValueError) as caught:
            rt.TextChecker(process, seconds=5).ask({"host": "api.github.com"})
    finally:
        process.stdout.close()
        process.stdin.close()
    assert "the privacy check has ended (SIGKILL" in str(caught.value) and "Broken pipe" not in str(caught.value)
    assert "--restart" in str(caught.value)


@pytest.mark.parametrize("code, said", [(None, None), (0, "exit 0"), (2, "exit 2"), (-9, "SIGKILL"),
                                        (-15, "SIGTERM"), (-200, "signal 200")])
def test_checker_ended(code, said):
    class Process:
        def poll(self):
            return code
    text = rt.checker_ended(Process())
    assert (text is None) if said is None else (said in text and "--restart" in text)


def test_a_check_ends_on_sigterm_also_where_its_parent_ignored_the_signal(tmp_path, monkeypatch):
    """Regression (dc0be91ac, CI 2026-12-02): an ignored SIGTERM is inherited across fork and exec, so the memory
    limit's SIGTERM did not end the check's child; it went on and its push was answered "ok" instead of refused. The
    child puts SIGTERM back to its default: the request whose check was sent the signal is refused, the next answered."""
    dies_on_request(monkeypatch, lambda: os.kill(os.getpid(), signal.SIGTERM))
    before = signal.signal(signal.SIGTERM, signal.SIG_IGN)  # (as a parent started under nohup or by a runner has it)
    try:
        first, second, third = serve_lines(tmp_path, [{"n": 1}, {"n": 2, "die": True}, {"n": 3}], apart=True)
    finally:
        signal.signal(signal.SIGTERM, before)
    assert first["ok"] and third["ok"] and third["n"] == 3
    assert second["ok"] is False and "SIGTERM" in second["message"], "a check that was killed must never answer ok"
