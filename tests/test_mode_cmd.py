"""sandbox-ai mode, through ./sandbox-ai against a faked running supervisor (a real control socket with the real
RunMode, RunRules and RuntimeNetwork behind it; the firewall's nft replaced by a list): what it shows, what a change
to a stricter mode closes at once, that a laxer one is asked and what it opens, the floors, the records it keeps
(run.json, the start's history, the approvals history), the runs that only a restart changes, and the restart
itself (in process: sandbox-ai resume NAME --restart --mode MODE). The supervisor's own side: tests/test_mode_live.py;
a real sandbox: the live check mode-live (docs/LIVE_CHECK.md, tests/test_live_gaps.py)."""
import re
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import pytest
from docs_text import docs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_net_mode_cmd", ROOT / "sandbox/net.py")
net = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(net)
L = net.launcher()
rt, modes = L.RUNTIME, L.MODES
SPEC = importlib.util.spec_from_file_location("sandbox_mode_cmd_test", ROOT / "sandbox/mode_cmd.py")
mode_cmd = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mode_cmd)

PROVIDER_HOSTS = list(L.PROVIDERS["claude"])
PINNED = {**{host: [f"192.0.2.{index + 10}"] for index, host in enumerate(PROVIDER_HOSTS)},
          "example.org": ["198.51.100.7"]}


class World:
    """A state directory of its own with one running start "web" (Claude, medium, --allow-host example.org --allow
    203.0.113.0/24), its supervisor served by this process."""

    def __init__(self, options=("--allow-host", "example.org", "--allow", "203.0.113.0/24"), mode="medium",
                 record=None, policy=None, session=True, supervisor=True, config=None):
        self.root = Path(tempfile.mkdtemp(prefix="modecmd-", dir="/tmp"))
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith("SANDBOX_AI")},
                    "HOME": str(self.root / "home"), "XDG_STATE_HOME": str(self.root / "state"),
                    "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_RUNTIME_DIR": str(self.root / "run"),
                    "NO_COLOR": "1"}
        for name in ("home", "state", "config", "run", "ws", "proxy", "session"):
            (self.root / name).mkdir()
        self.directory = self.root / "run" / "sandbox-ai" / "runs" / "run-web"
        self.directory.mkdir(parents=True)
        https = sorted(f"{address}/32" for addresses in PINNED.values() for address in addresses)
        allow = {"all": False, "nets": ["203.0.113.0/24"], "https": https, "tcp": [], "loopback": []}
        (self.root / "proxy" / "proxy.json").write_text(json.dumps({"allow": allow, "pinned": PINNED}))
        (self.root / "session" / "hosts").write_text("127.0.0.1 localhost\n")
        a = L.parse_args(["claude", "--backend", "podman"])
        a.mode, a.mode_origin = mode, "default"
        self.record = {"run": "run-web", "name": "web", "agent": "claude", "backend": "podman", "pid": os.getpid(),
                       "workspace": str(self.root / "ws"), "session_dir": str(self.root / "session"),
                       "proxy_dir": str(self.root / "proxy"), "started": "2026-11-24T10:00:00Z", "session": "web",
                       "start": "web1", "proxy": True, "mode_live": 1, "privacy_live": 1, "ask": "on", "net_cut": 1, "host_relay": True,
                       "mode": modes.runtime_record(L, a), **(record or {})}
        (self.directory / "run.json").write_text(json.dumps(self.record))
        if session:
            sessions = self.root / "state" / "sandbox-ai" / "sessions" / "web1"
            sessions.mkdir(parents=True)
            (sessions / "session.json").write_text(json.dumps({
                "agent": "claude", "options": list(options), "cwd": str(self.root / "ws"), "name": "web",
                "backend": "podman", "keep": True, "run": "run-web"}))
        if policy is not None:
            self.env["SANDBOX_AI_TEST_POLICY"] = ""  # (the policy file is the launcher's own path: see policy())
        self.applied, self.stop, self.thread = [], threading.Event(), None
        self.network = rt.RuntimeNetwork(allow, self.root / "allow.json", self.applied.append)
        self.network.start_base = rt.mode_base({**allow, "dns": [], "passes": [], "log": False})
        self.network.dns_stub = True
        self.rules = rt.RunRules({"rules": [], "pinned": PINNED, "providers": PROVIDER_HOSTS},
                                 self.root / "rules.json")
        # CONFIG: what config.json gives the supervisor as a start does ({"mode": its record, "mode_base": the base
        # with the mode's name and floor}); left out, the run.json record.
        self.mode = dict(self.record["mode"]) if config is None else dict(config.get("mode") or {})
        base = (config or {}).get("mode_base") or {}
        self.run_mode = rt.RunMode(self.mode, self.network, None, self.rules, policy or {}, "always", self.directory,
                                   started=base.get("mode"), floor=base.get("floor"))
        # The run's decisions per kind and its pentest profile (the mode open puts them on and takes them back).
        self.decisions = rt.RunDecisions({}, None, None)
        if supervisor:
            self.thread = threading.Thread(
                target=rt.control_server, args=(self.directory / "control.sock", self.network, self.stop),
                kwargs={"mode": self.mode, "run_mode": self.run_mode, "rules": self.rules,
                        "decisions": self.decisions}, daemon=True)
            self.thread.start()
            deadline = time.monotonic() + 5
            while not (self.directory / "control.sock").exists() and time.monotonic() < deadline:
                time.sleep(0.02)

    def cli(self, *argv, stdin=None):
        return subprocess.run([str(ROOT / "sandbox-ai"), *argv], env=self.env, cwd=self.root / "ws", text=True,
                              capture_output=True, input=stdin, timeout=120,
                              **({} if stdin is not None else {"stdin": subprocess.DEVNULL}))

    def mode_json(self, *argv):
        done = self.cli("mode", *argv, "--json")
        try:
            return done.returncode, json.loads(done.stdout), done.stderr
        except ValueError:
            raise AssertionError(f"no JSON: {done.stdout!r} {done.stderr!r}") from None

    def allow(self):
        return json.loads((self.root / "allow.json").read_text())

    def reaches(self, address, port=443):
        return rt.allowed_destination(self.allow(), address, port)

    def run_json(self):
        return json.loads((self.directory / "run.json").read_text())

    def close(self):
        self.stop.set()
        if self.thread is not None:
            self.thread.join(5)
        shutil.rmtree(self.root, ignore_errors=True)


@pytest.fixture
def world():
    made = []

    def make(**kwargs):
        made.append(World(**kwargs))
        return made[-1]
    yield make
    for one in made:
        one.close()


def test_show_names_the_mode_and_what_it_can_change_to(world):
    w = world()
    status, found, _ = w.mode_json("web")
    assert status == 0 and (found["name"], found["mode"], found["started"]) == ("web", "medium", "medium")
    assert found["live"] is True and found["restartable"] is True and found["pending"] == []
    assert [(m["name"], m["direction"]) for m in found["modes"]] == [
        ("open", "laxer"), ("lax", "laxer"), ("low", "laxer"), ("medium", "same"), ("high", "stricter"), ("paranoid", "stricter")]
    assert all(m["refused"] is None for m in found["modes"])
    text = w.cli("mode").stdout  # the only running sandbox
    assert text.splitlines()[0] == "web: security mode medium" and re.search(r"\n +\* +medium +same ", text)
    assert "sandbox-ai mode web MODE --restart" in text


def test_a_dry_run_says_what_changes_at_once_and_what_needs_a_restart_and_changes_nothing(world):
    w = world()
    status, change, _ = w.mode_json("web", "high", "--dry-run")
    assert status == 0 and change["direction"] == "stricter" and change["confirm"] is False
    assert change["applied"] == {"live": False, "restart": False} and change["reset"] is True
    keys = [item["key"] for item in change["live"]]
    assert "network" in keys and "approval_scope" in keys and "rules" in keys and "secrets" in keys
    restart = " | ".join(item["text"] for item in change["restart"])
    assert "limits: memory 4g, pids 2048" in restart and "those after the first read-only" in restart
    assert "privacy check of pushes: always" in restart and "--allow-host example.org" in restart
    assert change["drop"] == ["allow-host", "allow-net"]  # (--allow is --allow-net's other name since 0.2)
    closes = " | ".join(item["text"] for item in change["closes"])
    assert [item["kind"] for item in change["closes"]] == ["hosts", "net", "run"]
    assert change["closes"][0]["values"] == ["example.org"]
    assert {"key": "limits", "value": "memory 4g, pids 2048"}.items() <= next(
        item for item in change["restart"] if item["key"] == "limits").items()
    assert "HTTPS to example.org" in closes and "every port of 203.0.113.0/24" in closes and "asks again" in closes
    assert w.run_json()["mode"]["name"] == "medium" and not (w.root / "allow.json").exists()
    text = w.cli("mode", "web", "high", "--dry-run").stdout
    assert "web: security mode medium -> high (stricter) - what would change:" in text
    assert "sandbox-ai mode web high --restart --drop-option allow-host --drop-option allow-net" in text


def test_stricter_is_applied_at_once_and_comes_back_only_after_the_confirmed_change(world):
    """The brief's live check, against the faked supervisor: a host allowed under medium is refused under high at
    once (without a question), and is reachable again after the change back to medium, which is asked."""
    w = world()
    w.network.change({"op": "allow", "https": ["198.51.100.99/32"]})  # allowed during the run
    assert w.reaches("198.51.100.7") and w.reaches("203.0.113.9", 22)
    status, change, _ = w.mode_json("web", "high")
    assert status == 0 and change["applied"] == {"live": True, "restart": False}, change
    assert not w.reaches("198.51.100.7") and not w.reaches("203.0.113.9", 22) and not w.reaches("198.51.100.99")
    assert w.reaches("192.0.2.10")  # the provider stays
    assert "add rule inet agent_sandbox mode drop" in w.applied[-1]
    assert w.mode["name"] == "high" and "--allow-host" in w.mode["refuses"]
    assert json.loads((w.root / "rules.json").read_text())["rulesets"][0]["name"] == "mode high"
    record = w.run_json()["mode"]
    assert (record["name"], record["started"], record["approval_scope"]) == ("high", "medium", "run")
    assert any("limits" in text for text in record["restart"])
    # every list shows it
    status, shown, _ = w.mode_json("web")
    assert (shown["mode"], shown["started"]) == ("high", "medium") and shown["pending"]
    listed = {e["name"]: e for e in json.loads(w.cli("list", "--json").stdout)}
    assert listed["web"]["mode"] == "high" and listed["web"]["mode_started"] == "medium"
    shown_net = w.cli("net", "show", "web").stdout
    assert "security mode: high (was medium at the start); a restart still sets: " in shown_net
    assert json.loads(w.cli("net", "show", "web", "--json").stdout)["mode"]["started"] == "medium"
    assert "high (was medium)" in w.cli("net", "list").stdout
    # net allow is held to the new mode
    refused = w.cli("net", "allow", "web", "--allow", "203.0.113.5")
    assert refused.returncode == 1 and "widens the security mode high" in refused.stderr
    # the history of the start and the approvals history
    assert "medium -> high" in w.cli("list", "--history", "web").stdout
    history = w.cli("approvals", "history", "web").stdout
    assert "security mode medium -> high" in " ".join(history.split()) and "set by you (sandbox-ai mode)" in history
    # back: laxer, so it is asked - without a terminal and without --yes nothing happens
    status, change, _ = w.mode_json("web", "medium")
    assert status == 1 and "laxer than high" in change["refused"] and "--yes" in change["refused"]
    assert not w.reaches("198.51.100.7") and w.mode["name"] == "high"
    status, change, _ = w.mode_json("web", "medium", "--yes")
    assert status == 0 and change["applied"]["live"] is True and change["direction"] == "laxer"
    assert w.reaches("198.51.100.7") and w.reaches("203.0.113.9", 22)  # the start's own came back
    assert not w.reaches("198.51.100.99")  # what was allowed during the run did not: allow it again
    # the mode chain is emptied, and its sets are emptied after the rules: nothing of the mode is looked at any more
    assert "flush chain inet agent_sandbox mode\n" in w.applied[-1] and "add rule inet agent_sandbox mode " not in w.applied[-1]
    assert w.applied[-1].index("flush chain inet agent_sandbox mode") < w.applied[-1].index("delete element inet agent_sandbox mode_")
    record = w.run_json()["mode"]
    assert record["name"] == "medium" and "restart" not in record and record["started"] == "medium"
    assert json.loads((w.root / "rules.json").read_text())["rulesets"] == []


def test_a_laxer_mode_opens_its_default_as_net_allow_does_and_a_stricter_one_takes_it_back(world):
    w = world(options=())
    status, change, _ = w.mode_json("web", "lax", "--dry-run")
    assert change["confirm"] is True and change["opens"] == [
        {"kind": "everything", "values": [], "text": "every outbound destination, real DNS lookups"}]
    status, change, err = w.mode_json("web", "lax", "--yes")
    assert status == 0 and change["applied"]["live"] is True and change["notes"] == [], (change, err)
    assert w.reaches("8.8.8.8", 22) and sorted(w.network.state["nets"]) == ["0.0.0.0/0", "::/0"]
    assert w.network.state["dns"]
    assert any("questions" in item["text"] for item in change["restart"])  # --ask off needs the restart
    status, change, _ = w.mode_json("web", "medium")  # stricter: at once, no question
    assert status == 0 and change["direction"] == "stricter" and change["applied"]["live"] is True
    assert not w.reaches("8.8.8.8", 22) and w.network.state["nets"] == set() and w.network.state["dns"] == set()


def test_open_while_it_runs_and_back(world):
    """The mode open (0.2.90): every destination, no request filtering and its decisions per kind at once; this host's
    loopback, no questions and no privacy check after the restart (named). Back to medium takes all of it back."""
    w = world(options=())
    status, change, _ = w.mode_json("web", "open", "--dry-run")
    assert change["confirm"] is True and change["opens"][0]["kind"] == "everything"
    live = [item["key"] for item in change["live"]]
    assert "pentest_all" in live and "decide" in live and "network" in live
    assert "privacy_check" in live  # (off at once: the proxy's SSH block, push and publish checks - review P1)
    restart = {item["key"]: item for item in change["restart"]}
    assert {"ask", "addresses"} <= set(restart) and restart["addresses"]["value"] == "open"
    assert "privacy_check" not in restart
    status, change, err = w.mode_json("web", "open", "--yes")
    assert status == 0 and change["applied"]["live"] is True and change["notes"] == [], (change, err)
    assert w.reaches("169.254.169.254", 80) and w.reaches("192.168.1.10", 22) and w.mode["name"] == "open"
    assert w.decisions.profile["all"] is True and w.decisions.profile["scope"] == []
    assert w.decisions.decide["exfil"] == "allow" and w.decisions.decide["young-packages"] == "allow"
    # (the privacy check off at once: what the proxy reads beside the rulesets - ProxyServer.mode_settings)
    assert json.loads((w.root / "rules.json").read_text())["settings"]["privacy_check"] == "off"
    status, change, _ = w.mode_json("web", "medium")  # stricter: at once
    assert status == 0 and change["applied"]["live"] is True and not w.reaches("169.254.169.254", 80)
    assert json.loads((w.root / "rules.json").read_text())["settings"].get("privacy_check") != "off"
    assert w.decisions.profile is None and "exfil" not in w.decisions.decide
    assert w.decisions.decide.get("young-packages", "ask") == "ask"


def test_the_terminal_question_of_a_laxer_mode(world):
    w = world(options=())
    record = mode_cmd  # in process: the question needs a terminal, here its answer is given
    asked = []
    os.environ, before = w.env, os.environ
    try:
        for module in list(mode_cmd._modules.values()):
            if hasattr(module, "liveness"):
                module.liveness()._cache.clear()
        lines = []
        assert record.main(["web", "low", "--dry-run"], out=lines.append) == 0
        assert any("opens: HTTPS to" in line and "pypi.org" in line for line in lines)
        status = record.main(["web", "lax"], out=lines.append, read=lambda q: asked.append(q) or "n")
        assert status == 1 and "lax is laxer than medium" in asked[0] and "every outbound destination" in asked[0]
        assert w.mode["name"] == "medium"
        # (yes to the laxer mode; no to the restart for what holds only after one - asked since r9 slice 1)
        status = record.main(["web", "lax"], out=lines.append,
                             read=lambda q: "n" if "holds only after a restart" in q else "y")
        assert status == 0 and w.mode["name"] == "lax"
    finally:
        os.environ = before


def test_floors_refuse_a_laxer_mode_with_the_reason(world):
    floor = {"mode": "high", "by": "the preset's mode high"}
    a = L.parse_args(["claude", "--backend", "podman"])
    a.mode, a.mode_origin, a.mode_floor_record = "high", "--mode", floor
    w = world(options=(), mode="high", record={"mode": modes.runtime_record(L, a)})
    status, found, _ = w.mode_json("web")
    assert found["floor"] == floor
    assert {m["name"]: bool(m["refused"]) for m in found["modes"]} == {
        "open": True, "lax": True, "low": True, "medium": True, "high": False, "paranoid": False}
    status, change, _ = w.mode_json("web", "medium", "--yes")
    assert status == 1 and "below the floor of this start, high (the preset's mode high)" in change["refused"]
    assert w.mode["name"] == "high"
    # a request written by hand is refused by the supervisor too
    with pytest.raises(ValueError, match="this start has a floor"):
        net.ask(w.directory, {"op": "mode", "mode": {"name": "medium"}, "base": None})
    status, change, _ = w.mode_json("web", "paranoid")
    assert status == 0 and w.mode["name"] == "paranoid" and w.mode["approval_scope"] == "once"
    status, change, _ = w.mode_json("web", "high", "--yes")  # down to the floor again
    assert status == 0 and w.mode["name"] == "high"


def test_a_floor_holds_after_a_stricter_change_of_a_start_in_medium(world):
    """A start in medium has no "mode" in its config.json (it refuses nothing at run time): the floor of
    --mode-at-least medium comes to the supervisor with the base, and run.json keeps it after a change to high - else
    the way back down would go below it."""
    floor = {"mode": "medium", "by": "--mode-at-least medium"}
    a = L.parse_args(["claude", "--backend", "podman"])
    a.mode, a.mode_origin, a.mode_floor_record = "medium", "--mode-at-least", floor
    w = world(options=(), record={"mode": modes.runtime_record(L, a)},
              config={"mode_base": {"mode": "medium", "floor": floor}})
    status, change, _ = w.mode_json("web", "high")
    assert status == 0 and w.mode["name"] == "high" and w.mode["floor"] == floor
    assert w.run_json()["mode"]["floor"] == floor
    status, change, _ = w.mode_json("web", "low", "--yes")
    assert status == 1 and "below the floor of this start, medium (--mode-at-least medium)" in change["refused"]
    with pytest.raises(ValueError, match="this start has a floor"):
        net.ask(w.directory, {"op": "mode", "mode": {"name": "low"}, "base": None})
    assert w.mode["name"] == "high"
    status, change, _ = w.mode_json("web", "medium", "--yes")  # down to the floor
    assert status == 0 and w.mode["name"] == "medium" and w.run_json()["mode"]["floor"] == floor


def test_run_json_keeps_the_floor_when_the_supervisor_does_not_say_it(tmp_path):
    """An answer without the floor (a supervisor of a start in medium without one in its base) never drops the
    floor run.json has: the launcher's check of the next change reads it there."""
    floor = {"mode": "medium", "by": "--mode-at-least medium"}
    (tmp_path / "run.json").write_text(json.dumps({"mode": {"name": "medium", "floor": floor}}))
    record = {"directory": str(tmp_path), "mode": {"name": "medium", "floor": floor}}
    change = {"started": "medium", "mode": "high", "restart": [], "_request": {"mode": {"name": "high"}}}
    mode_cmd.write_record(record, change, {"mode": {"name": "high", "refuses": [], "approval_scope": "run"}})
    assert json.loads((tmp_path / "run.json").read_text())["mode"]["floor"] == floor


def test_the_administrators_minimum_refuses(world, monkeypatch):
    w = world(options=(), mode="high", policy={"min_mode": "high"})
    monkeypatch.setattr(L, "load_policy", lambda *a, **k: {"min_mode": "high"})
    monkeypatch.setattr(mode_cmd, "launcher", lambda: L)
    monkeypatch.setattr(mode_cmd, "running", lambda name: {**w.record, "directory": str(w.directory)})
    change = mode_cmd.prepare({**w.record, "directory": str(w.directory)}, "medium")
    assert "below the administrator's minimum, high" in change["refused"] and "min_mode" in change["refused"]
    with pytest.raises(ValueError, match="requires at least the security mode high"):
        net.ask(w.directory, {"op": "mode", "mode": {"name": "medium"}, "base": None})


def test_runs_that_only_a_restart_changes_say_so(world):
    old = world(record={"mode_live": None})
    status, found, _ = old.mode_json("web")
    assert found["live"] is False and "older sandbox-ai" in found["live_why"] and found["restartable"] is True
    status, change, _ = old.mode_json("web", "high")  # no terminal: nothing is restarted unasked
    assert status == 1 and change["applied"] == {"live": False, "restart": False} and change["live"] == []
    assert "only a restart changes its mode - sandbox-ai mode web high --restart" in change["refused"]
    status, change, _ = old.mode_json("web", "high", "--yes")  # --yes answers a laxer mode, never a restart
    assert status == 1 and change["applied"]["restart"] is False and "--restart" in change["refused"]
    text = old.cli("mode", "web", "high", "--dry-run").stdout
    assert "not while it runs: it was started by an older sandbox-ai" in text
    assert "sandbox-ai mode web high --restart" in text
    assert old.mode["name"] == "medium"


def test_a_run_without_the_proxy_and_a_task_without_a_kept_start(world):
    plain = world(record={"mode_live": None, "proxy": False})
    assert "without the connection proxy" in plain.mode_json("web")[1]["live_why"]
    task = world(session=False)
    status, found, _ = task.mode_json("web")
    assert found["live"] is False and found["restartable"] is False
    assert "task without a kept start" in found["restart_why"]
    status, change, _ = task.mode_json("web", "high")
    assert status == 1 and "end it and start anew with --mode" in change["refused"]


def test_what_is_no_mode_and_what_does_not_run(world):
    w = world()
    done = w.cli("mode", "web", "strict")
    assert done.returncode == 1 and "one of open, lax, low, medium, high, paranoid" in done.stderr
    done = w.cli("mode", "other", "high")
    assert done.returncode == 1 and "other" in done.stderr
    done = w.cli("mode", "web", "high", "--drop-option", "gui")
    assert done.returncode == 1 and "--drop-option goes with --restart" in done.stderr
    assert w.cli("mode", "web", "medium").stdout.count("it is in the mode medium already") == 1
    # one word that is a mode: the mode for the only sandbox
    assert "web: security mode medium -> high" in w.cli("mode", "high", "--dry-run").stdout


def test_restart_keeps_the_mode_in_the_starts_options(world, monkeypatch):
    """--restart: stricter is set at once, then the start is asked to start again with --mode kept
    (sandbox-ai resume web --restart --mode high --drop-option ...)."""
    w = world()
    calls = []
    os.environ, before = w.env, os.environ
    try:
        for module in list(mode_cmd._modules.values()):
            if hasattr(module, "liveness"):
                module.liveness()._cache.clear()
        starts = mode_cmd.module("starts")
        monkeypatch.setattr(starts, "act", lambda command, name, **kwargs: calls.append((command, name, kwargs)) or 0)
        lines = []
        status = mode_cmd.main(["web", "high", "--restart", "--drop-option", "allow-host", "--drop-option",
                                "allow"], out=lines.append)
        assert status == 0 and w.mode["name"] == "high"  # at once, before the restart
        command, name, kwargs = calls[0]
        assert (command, name, kwargs["restart"]) == ("resume", "web", True)
        assert kwargs["options"] == ["--mode", "high"] and kwargs["dropped"] == ["allow-host", "allow"]
        assert any("with a restart (done)" in line for line in lines)
        # laxer with a restart: asked, and nothing changes while it runs (the new start has it all)
        calls.clear()
        status = mode_cmd.main(["web", "low", "--restart"], out=lines.append, read=lambda q: "n")
        assert status == 1 and calls == [] and w.mode["name"] == "high"
        status = mode_cmd.main(["web", "low", "--restart", "--yes"], out=lines.append)
        assert status == 0 and calls[0][2]["options"] == ["--mode", "low"] and w.mode["name"] == "high"
        # What the run released for the run: the restart's question is answered by the caller (the app, the web
        # interface: no terminal to ask on) - --again, --again-only ID, --no-again as resume --restart has them.
        assert calls[0][2]["again"] is None, "not said: the restart asks on a terminal (your again_at_resume)"
        calls.clear()
        assert mode_cmd.main(["web", "low", "--restart", "--yes", "--again"], out=lines.append) == 0
        assert calls[0][2]["again"] is True
        calls.clear()
        assert mode_cmd.main(["web", "low", "--restart", "--yes", "--again-only", "host:a.example"],
                             out=lines.append) == 0
        assert calls[0][2]["again"] == ["host:a.example"]
        calls.clear()
        assert mode_cmd.main(["web", "low", "--restart", "--yes", "--no-again"], out=lines.append) == 0
        assert calls[0][2]["again"] is False
        # And what you kept 'always' that its start does not read (review 2026-12-21 R2-7): --take-kept,
        # --no-take-kept as resume --restart has them; not said, the restart asks it on a terminal (starts.act).
        for words, answer in ((["--take-kept"], True), (["--no-take-kept"], False)):
            calls.clear()
            assert mode_cmd.main(["web", "low", "--restart", "--yes", *words], out=lines.append) == 0
            assert calls[0][2]["take_kept"] is answer, words
        calls.clear()
        assert mode_cmd.main(["web", "low", "--restart", "--yes"], out=lines.append) == 0
        assert "take_kept" not in calls[0][2]
        calls.clear()
        assert mode_cmd.main(["web", "low", "--yes", "--take-kept", "--json"], out=lines.append) != 0
        assert calls == [] and any("go with --restart" in line for line in lines)
    finally:
        os.environ = before


def test_a_restart_the_launcher_refuses_leaves_the_session_as_it_was(world):
    """Through the real resume --restart: its checks (a dry run of the new start) refuse high for a start with
    --allow-host unless it is dropped; nothing is stopped."""
    w = world()
    done = w.cli("mode", "web", "high", "--restart")
    assert done.returncode == 1 and "at once (done):" in done.stdout
    assert "NOT restarted: " in done.stdout
    assert "--allow-host example.org widens the security mode high" in done.stdout
    assert "--restart --drop-option allow-host --drop-option allow-net" in done.stdout
    assert w.mode["name"] == "high"  # stricter was set at once all the same


def test_the_command_is_in_the_help_the_completion_and_the_docs():
    spec = importlib.util.spec_from_file_location("sandbox_main_mode_test", ROOT / "sandbox/main.py")
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    assert main.PYTHON_COMMANDS["mode"] == ("mode_cmd.py",)
    assert any(name == "mode" for _, commands in main.HELP for name, _ in commands)
    for readme in ("README.md", "README_DE.md"):
        text = docs(readme)
        assert "sandbox-ai mode " in text and "--restart" in text, readme
    assert sys.version_info >= (3, 9)


# --- completion, the report, the timeline ---------------------------------------------------------------------------

def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_mode_cmd_test", ROOT / f"sandbox/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_completion_offers_the_running_sandboxes_then_the_modes(monkeypatch):
    c = load("completion")
    monkeypatch.setattr(c, "run_names", lambda: ["web"])
    assert set(c.complete(["mode", ""])) == {"web", *modes.NAMES}
    assert set(c.complete(["mode", "web", ""])) == set(modes.NAMES)
    assert c.complete(["mode", "web", "pa"]) == ["paranoid"]
    assert c.complete(["mode", "web", "high", ""]) == []
    assert {"--restart", "--drop-option", "--dry-run", "--yes", "--json"} <= set(c.complete(["mode", "web", "--"]))


def test_the_report_says_what_the_mode_was_at_the_start():
    report = load("report")
    record = {"run": "claude-1", "name": "web", "agent": "claude", "started": "2026-11-24T10:00:00Z",
              "mode": {"name": "high", "started": "medium", "changed": "2026-11-24T10:30:00Z",
                       "restart": ["limits: memory 4g, pids 2048"]}}
    run = report.run_from_record("claude-1", record)
    assert (run["mode"], run["mode_started"], run["mode_changed"]) == ("high", "medium", "2026-11-24T10:30:00Z")
    assert report.mode_line(run) == ("high (was medium at the start; changed 2026-11-24T10:30:00Z with sandbox-ai "
                                     "mode); a restart still sets: limits: memory 4g, pids 2048")
    plain = report.run_from_record("claude-2", {**record, "mode": {"name": "medium"}})
    assert "mode_started" not in plain and report.mode_line(plain) == "medium"
    assert 'mode_line(run) or settings.get("mode")' in (ROOT / "sandbox/report.py").read_text()


def test_the_timeline_has_the_change():
    activity = load("activity")
    assert activity.session_summary("web", "mode", note="medium -> high (while it runs)") == \
        "session web security mode changed by the human: medium -> high (while it runs)"
    assert "mode" in activity.SESSION_EVENTS


def test_the_change_is_in_the_runs_timeline(world):
    logs = None
    w = world(options=())
    logs = w.root / "logs"
    logs.mkdir()
    record = {**w.record, "log_dir": str(logs)}
    (w.directory / "run.json").write_text(json.dumps(record))
    status, change, _ = w.mode_json("web", "high")
    assert status == 0 and change["applied"]["live"] is True
    lines = [json.loads(line) for line in (logs / "activity.jsonl").read_text().splitlines()]
    assert any("security mode changed by the human: medium -> high (while it runs)" in json.dumps(line)
               for line in lines), lines


def test_the_starts_host_wildcards_go_with_a_strict_mode_and_come_back(world):
    """--allow-host *.example.net: lookups below it are answered by the launcher's watch (run.json allow_wildcards)
    and held by the supervisor's DNS stub. high refuses the option: both forget the wildcard at once; back in
    medium both have it again."""
    w = world(options=("--allow-host", "*.example.net"), record={"allow_wildcards": ["*.example.net"]})
    rt.WILDCARDS.clear()
    rt.WILDCARDS.add("example.net")
    try:
        status, change, _ = w.mode_json("web", "high", "--dry-run")
        assert "*.example.net" in next(item for item in change["closes"] if item["kind"] == "hosts")["values"]
        status, change, _ = w.mode_json("web", "high")
        assert status == 0 and change["notes"] == [], change
        assert rt.WILDCARDS == set()
        record = w.run_json()
        assert record["allow_wildcards"] == [] and record["allow_wildcards_started"] == ["*.example.net"]
        status, change, _ = w.mode_json("web", "medium", "--yes")
        assert status == 0 and change["notes"] == [] and change["opens"] == [], change
        assert rt.WILDCARDS == {"example.net"} and w.run_json()["allow_wildcards"] == ["*.example.net"]
    finally:
        rt.WILDCARDS.clear()


def test_the_privacy_check_goes_off_at_once_only_where_the_runs_proxy_takes_it(world):
    """Review P1 (2026-12-29): the mode open takes the privacy check off while the run goes on (its proxy's SSH block, push
    and publish checks); a run of an older sandbox-ai ("privacy_live" missing in run.json) still names it as a restart."""
    w = world(options=())
    change = w.mode_json("web", "open", "--dry-run")[1]
    assert "privacy_check" in [item["key"] for item in change["live"]]
    assert "privacy_check" not in [item["key"] for item in change["restart"]]
    older = world(options=(), record={"privacy_live": None})
    change = older.mode_json("web", "open", "--dry-run")[1]
    assert "privacy_check" not in [item["key"] for item in change["live"]]
    assert "privacy_check" in [item["key"] for item in change["restart"]]
