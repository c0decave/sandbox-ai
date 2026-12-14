"""What the human kept survives a restart (user report 2026-12-05: "hosts and IPs that were already allowed, with keep,
seem not to be kept after a restart"): end to end through ./sandbox-ai with the fake Podman - a session that runs, an
address and names kept in its project file (net allow --keep) and approved always for the project (approved.json),
then `resume NAME --restart`: the new start's sandbox has every one of them (config.json, the pinned addresses); and
the places where an approved name could be lost without anybody asking again (review 2026-12-05 r4)."""
import importlib.util
import json
import os
from pathlib import Path

import pytest

from live_fakes import Host, wait_kept

ROOT = Path(__file__).resolve().parents[1]
DNS = {"kept.example.org": ["93.184.216.34"], "always.example.org": ["151.101.1.69"], "*": ["192.0.2.1"]}


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def host(tmp_path):
    made = Host(tmp_path)
    made.add_image("localhost/qwen-sandbox:latest")
    made.fake_resolver({"kept.example.org": ["93.184.216.34"], "always.example.org": ["151.101.1.69"]})
    return made


@pytest.fixture
def session(host):
    """The session q1 of qwen, running (its sandbox runs 60 s; its terminal relay is there): (host, env)."""
    from test_live_regressions import Relay, wait_for
    env = {"FAKE_PODMAN_RUN": "0:60", "FAKE_PODMAN_DNS": json.dumps(DNS)}
    socket_path = host.home / ".local/state/sandbox-ai/sessions/q1/tmux/relay/attach.sock"
    start = host.popen("qwen", "--session", "q1", env=env)
    wait_for(lambda: any(call[:2] == ["pod", "create"] for call in host.calls()))
    relay = Relay(socket_path)
    _, err = start.communicate(timeout=120)
    assert start.returncode == 0, err
    wait_for(lambda: "q1" in host.run("net", "list", env=env).stdout)
    yield host, env
    host.run("stop", "q1", "--no-keep", env=env)
    relay.close()


def test_e2e_kept_and_approved_always_survive_a_restart(session, tmp_path):
    host, env = session
    kept = tmp_path / "kept-run"
    # what `net allow --keep` writes (test_net: kept_options), trusted as it trusts it
    project = host.workspace / ".sandbox-ai.json"
    project.write_text(json.dumps({"version": 1, "agent": "qwen", "options": [
        "--allow-host", "kept.example.org", "--allow-tcp", "192.0.2.7:8443", "--allow", "198.51.100.0/24"]}))
    assert host.run("wizard", "trust", "--yes", str(project), env=env).returncode == 0
    # approved always for the project (what the app's and the web's Allow always write)
    approvals = load("approvals_keep_restart", "approvals.py")
    old = os.environ.get("XDG_CONFIG_HOME")
    os.environ["XDG_CONFIG_HOME"] = str(host.home / ".config")
    try:
        approvals.remember(str(host.workspace), host="always.example.org")
        approvals.remember(str(host.workspace), tcp="192.0.2.9:8443")
    finally:
        if old is None:
            os.environ.pop("XDG_CONFIG_HOME")
        else:
            os.environ["XDG_CONFIG_HOME"] = old
    from test_live_regressions import Relay, wait_for
    before = len([call for call in host.calls() if call[:2] == ["pod", "create"]])
    restart = host.popen("resume", "q1", "--restart", env={**env, "FAKE_PODMAN_KEEP": str(kept)})
    wait_for(lambda: len([call for call in host.calls() if call[:2] == ["pod", "create"]]) > before)
    relay = Relay(host.home / ".local/state/sandbox-ai/sessions/q1/tmux/relay/attach.sock")
    try:
        _, err = restart.communicate(timeout=120)
    finally:
        relay.close()
    assert restart.returncode == 0, err
    wait_kept(kept)  # (the launcher is done once the terminal is attached; the sandbox's `run` copies on its own)
    config = json.loads((kept / "session" / "config.json").read_text())
    shown = json.dumps(config)
    for wanted in ("kept.example.org", "always.example.org", "192.0.2.7", "192.0.2.9", "198.51.100.0/24"):
        assert wanted in shown, (wanted, config, err)
    pinned = (kept / "session" / "hosts").read_text()
    assert "93.184.216.34 kept.example.org" in pinned and "151.101.1.69 always.example.org" in pinned


# --- two keeps at the same time lose none and leave the file trusted --------------------------------------------------

def test_two_keeps_at_once_lose_none_and_leave_the_project_file_trusted(tmp_path, monkeypatch):
    """keep_in_project read the project file, added its tokens and wrote it back unlocked: the app's Allow always on
    two rows (or two terminals) read the same bytes, the second write dropped the first's options although both said
    "kept", and the later trust of the first's bytes left the second's file "changed since it was trusted" - the
    start refused, or what was kept was not there."""
    import hashlib
    import threading
    import time
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    net = load("net_keep_race", "net.py")
    l = net.launcher()
    app = tmp_path / "app"
    app.mkdir()
    path = app / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "codex", "options": []}))
    l.trust_config(path)
    read = l.read_config_bytes

    def slow(file, *args, **kwargs):
        data = read(file, *args, **kwargs)
        time.sleep(0.15)  # (both have read the same bytes before either writes)
        return data
    monkeypatch.setattr(l, "read_config_bytes", slow)
    record = {"workspace": str(app), "agent": "codex"}
    errors = []

    def keep(host):
        try:
            net.keep_in_project(record, ["--allow-host", host])
        except Exception as exc:  # noqa: BLE001 - reported below
            errors.append(exc)
    threads = [threading.Thread(target=keep, args=(f"h{i}.example.org",)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors, errors
    options = json.loads(path.read_text())["options"]
    assert sorted(options[1::2]) == [f"h{i}.example.org" for i in range(4)], options
    assert l.trusted_configs()[str(path)] == hashlib.sha256(path.read_bytes()).hexdigest()


# --- what approved always is not applied under a mode or a policy that approves less is said ----------------------------

def test_approved_always_held_back_by_a_strict_mode_is_said_and_its_blocks_still_hold(tmp_path, monkeypatch):
    """A mode of the security modes (high: approvals for the run at most; paranoid: once) or a policy took every
    name and address approved always for the project out of a start without a word - "restart lost them". Said now,
    with why and where they are; what the human blocked always is refused all the same (the safe direction)."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    work = tmp_path / "work"
    work.mkdir()
    s = load("agent_sandbox_held_back", "agent_sandbox.py")
    approvals = s.load_approvals_module()
    approvals.remember(work, host="always.example.org")
    approvals.remember(work, tcp="192.0.2.9:8443")
    approvals.remember(work, host="never.example.org", blocked=True)
    a = s.parse_args(["codex", "--workspace", str(work)])
    a.max_approval_scope, a.policy_approval_scope, a.mode = "run", "always", "high"
    notes = s.held_back_approvals(a)
    assert len(notes) == 1 and "always.example.org" in notes[0] and "192.0.2.9:8443" in notes[0], notes
    assert "security mode high" in notes[0] and "at most for the run" in notes[0] and "not applied" in notes[0]
    assert a.allow_host == [] and a.allow_tcp == []
    assert a.blocked_approvals["hosts"] == ["never.example.org"]
    a.max_approval_scope, a.policy_approval_scope = "once", "once"  # the administrator's policy
    assert "the administrator's policy approves at most once" in s.held_back_approvals(a)[0]
    b = s.parse_args(["codex", "--workspace", str(tmp_path / "other")])
    b.max_approval_scope, b.policy_approval_scope, b.mode = "run", "always", "high"
    assert s.held_back_approvals(b) == []  # nothing approved for that project: nothing said


def test_e2e_a_start_in_a_strict_mode_says_what_approved_always_it_does_not_apply(host):
    """0.2.71 (1d77b3d3b), through the real start: the helper alone said it, but the launcher has to call it - a start
    in the security mode high (approvals for the run at most) left the names approved always for the project out
    without a word ("a restart lost them"). A mode that approves always (lax) says nothing and applies them."""
    approvals = load("approvals_held_back_e2e", "approvals.py")
    old = os.environ.get("XDG_CONFIG_HOME")
    os.environ["XDG_CONFIG_HOME"] = str(host.home / ".config")
    try:
        approvals.remember(str(host.workspace), host="always.example.org")
    finally:
        if old is None:
            os.environ.pop("XDG_CONFIG_HOME")
        else:
            os.environ["XDG_CONFIG_HOME"] = old
    strict = host.run("qwen", "--mode", "high", "--dry-run")
    assert strict.returncode == 0, strict.stderr
    assert "not applied, the security mode high approves at most for the run: always.example.org" in strict.stderr
    lax = host.run("qwen", "--mode", "lax", "--dry-run")
    assert lax.returncode == 0, lax.stderr
    assert "not applied" not in lax.stderr


# --- a decision kept again after another one is the one that holds ------------------------------------------------------

def test_a_decision_kept_again_is_the_last_one_of_its_key_in_the_file(tmp_path, monkeypatch):
    """--decide pushes@HOST=allow, then =deny, then =allow again: the file said "already has it" for the third (the
    pair was there, before the deny) while a start takes the LATER of one key - the deny held, whatever the human
    last said (review 2026-12-05 r4)."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    net = load("net_keep_decide", "net.py")
    l = net.launcher()
    app = tmp_path / "app"
    app.mkdir()
    path = app / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["--allow-pypi"]}))
    l.trust_config(path)
    record = {"workspace": str(app), "agent": "codex"}
    for value in ("allow", "deny", "allow"):
        net.keep_in_project(record, ["--decide", f"pushes@github.com={value}"])
    options = json.loads(path.read_text())["options"]
    assert options == ["--allow-pypi", "--decide", "pushes@github.com=allow"], options
    assert net.keep_in_project(record, ["--decide", "pushes@github.com=allow"])[1] == []  # (already has it: no write)
    net.keep_in_project(record, ["--decide", "pushes@gitlab.com=deny"])
    net.keep_in_project(record, ["--decide", "pushes@github.com=ask"])
    assert json.loads(path.read_text())["options"] == [
        "--allow-pypi", "--decide", "pushes@gitlab.com=deny", "--decide", "pushes@github.com=ask"]


# --- a name approved always that does not resolve at the restart is looked up when the agent asks, as a kept one ------

def test_a_remembered_name_whose_lookup_failed_is_looked_up_when_the_agent_asks():
    """A lookup that failed as a whole (Podman, a timeout) left every name approved always out of the run for good:
    "not opened", never asked again - while a name kept in the project file is looked up later (pending_hosts)."""
    s = load("agent_sandbox_keep_restart", "agent_sandbox.py")
    a = s.parse_args(["codex", "--allow-host", "kept.example.org"])
    a.policy = {}
    a.remembered_hosts = ["always.example.org"]
    a.allow_host += ["always.example.org"]

    def resolve(names):
        raise ValueError("Podman did not resolve the allowed hosts within 60 s")
    pins = s.apply_remembered_pins(a, ["always.example.org"], resolve)
    assert pins == {}
    assert "always.example.org" in a.allow_host and a.pending_hosts == ["always.example.org"]


def test_a_remembered_name_that_failed_through_the_vpn_is_looked_up_when_the_agent_asks():
    s = load("agent_sandbox_keep_restart_vpn", "agent_sandbox.py")
    a = s.parse_args(["codex"])
    a.policy = {}
    a.allow_host += ["always.example.org", "ok.example.org"]
    failed = {"always.example.org": {"error": "no_answer", "text": "no answer from the resolver"}}
    found = {"ok.example.org": ["151.101.1.69"]}
    pins = s.apply_remembered_pins(a, ["always.example.org", "ok.example.org"], s.through_vpn(found, failed))
    assert pins == {"ok.example.org": ["151.101.1.69"]}
    assert "always.example.org" in a.allow_host and a.pending_hosts == ["always.example.org"]
    # one that does not exist is not pending
    b = s.parse_args(["codex"])
    b.policy = {}
    b.allow_host += ["typo.example.org"]
    s.apply_remembered_pins(b, ["typo.example.org"], s.through_vpn({}, {"typo.example.org": {
        "error": "no_name", "text": "the name does not exist"}}))
    assert "typo.example.org" not in b.allow_host
