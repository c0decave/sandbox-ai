"""sandbox-ai policy show [--json] (sandbox/policy_cmd.py): the effective administrator policy the launcher would
apply on this host - what the app and the web interface ask of another host before they judge a start for it."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("policy_cmd_for_tests", ROOT / "sandbox" / "policy_cmd.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


class Launcher:
    """A launcher that reads a policy the test names (the real one wants a file of root's)."""

    def __init__(self, policy=None, error=None, path="/etc/sandbox-ai/policy.json"):
        self.policy, self.error, self.POLICY_FILE = policy, error, path

    def load_policy(self):
        if self.error:
            raise ValueError(self.error)
        return self.policy


@pytest.fixture
def run(monkeypatch):
    def go(launcher, *args):
        monkeypatch.setattr(p, "launcher", lambda: launcher)
        lines = []
        return p.main(list(args), out=lines.append), lines
    return go


def test_json_of_a_policy(run):
    status, lines = run(Launcher({"version": 1, "forbid": ["--vpn"], "allow_hosts": ["example.org"]}), "show", "--json")
    shown = json.loads(lines[0])
    assert status == 0 and shown["policy"]["forbid"] == ["--vpn"] and shown["error"] is None
    assert shown["path"] == "/etc/sandbox-ai/policy.json" and shown["version"] == 1


def test_json_without_a_policy_is_empty_not_missing(run):
    status, lines = run(Launcher({}), "show", "--json")
    shown = json.loads(lines[0])
    assert status == 0 and shown["policy"] == {} and shown["error"] is None


def test_json_of_a_broken_policy_says_why_and_exits_nonzero(run):
    status, lines = run(Launcher(error="Policy /x is not valid JSON"), "show", "--json")
    shown = json.loads(lines[0])
    assert status == 1 and shown["policy"] == {} and "not valid JSON" in shown["error"]


def test_text_lists_each_key(run):
    status, lines = run(Launcher({"version": 1, "backends": ["podman"], "message": "ask IT"}), "show")
    text = "\n".join(lines)
    assert status == 0 and "backends" in text and "podman" in text and "ask IT" in text


def test_text_without_a_policy(run):
    status, lines = run(Launcher({}), "show")
    assert status == 0 and "no policy" in "\n".join(lines).lower()


def test_show_is_required():
    with pytest.raises(SystemExit):
        p.main([], out=lambda _line: None)
