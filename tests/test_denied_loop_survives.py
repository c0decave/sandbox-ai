"""The firewall's refusals are read on (user's supervisor.log, 2026-12-01): `nft` could not be started once - fork
failed with EAGAIN while the sandbox was at its process limit - and the thread denied_loop ended with a traceback,
so no refused destination was logged for the rest of the run. A look that cannot run now is left for the next."""
import importlib.util
import json
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_runtime_denied", ROOT / "sandbox/runtime.py")
rt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rt)


def test_a_look_that_cannot_start_nft_is_left_for_the_next(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    monkeypatch.setitem(rt.DENIED_TOGETHER, "pair", True)
    four = json.dumps({"nftables": [{"set": {"name": "denied4", "elem": [{"concat": ["198.51.100.7", "tcp", 80]}]}}]})
    answers = [BlockingIOError(11, "Resource temporarily unavailable"), OSError(24, "Too many open files"),
               Mock(returncode=0, stdout=four + "\n")]

    def run(command, **kwargs):
        answer = answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer
    monkeypatch.setattr(rt.subprocess, "run", run)
    seen = set()
    rt.poll_denied(seen)  # (fork failed: nothing read, nothing raised)
    rt.poll_denied(seen)
    assert rt.DENIED_TOGETHER["pair"] is True, "a look that could not run says nothing about nft's pair listing"
    rt.poll_denied(seen)
    records = [json.loads(line) for line in (tmp_path / "egress-denied.jsonl").read_text().splitlines()]
    assert [r["address"] for r in records] == ["198.51.100.7"]
