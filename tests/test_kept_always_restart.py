"""What the human kept "always" (net allow --keep: the project file; approved always: approved.json) is part of the
next start or ASKED about (user 2026-12-12: "do the hosts I added to 'always allow' come along at a restart, or at
least ask at a restart whether they are taken in now"). End to end through ./sandbox-ai with the fake Podman, as
test_keep_survives_restart.py: a start that does not read the project file (--no-config, --config OTHER, --last-config)
says what was kept and not applied, with the exact options, and --take-kept / --no-take-kept answer it for scripts."""
import json
import os

import pytest

from live_fakes import Host

DNS = {"kept.example.org": ["93.184.216.34"], "other.example.org": ["151.101.1.70"], "*": ["192.0.2.1"]}


@pytest.fixture
def host(tmp_path):
    made = Host(tmp_path)
    made.add_image("localhost/qwen-sandbox:latest")
    made.fake_resolver({"kept.example.org": ["93.184.216.34"], "other.example.org": ["151.101.1.70"]})
    return made


def start_session(host, *options):
    """The session q1 of qwen, running with OPTIONS: (env, relay)."""
    from test_live_regressions import Relay, wait_for
    env = {"FAKE_PODMAN_RUN": "0:60", "FAKE_PODMAN_DNS": json.dumps(DNS)}
    socket_path = host.home / ".local/state/sandbox-ai/sessions/q1/tmux/relay/attach.sock"
    start = host.popen("qwen", "--session", "q1", *options, env=env)
    wait_for(lambda: any(call[:2] == ["pod", "create"] for call in host.calls()))
    relay = Relay(socket_path)
    _, err = start.communicate(timeout=120)
    assert start.returncode == 0, err
    wait_for(lambda: "q1" in host.run("net", "list", env=env).stdout)
    return env, relay


def keep(host, env, options, agent="qwen"):
    """What `net allow --keep` writes into the project file, trusted as it trusts it."""
    project = host.workspace / ".sandbox-ai.json"
    project.write_text(json.dumps({"version": 1, "agent": agent, "options": options}))
    assert host.run("wizard", "trust", "--yes", str(project), env=env).returncode == 0


def restart(host, env, *words, tmp_path, command=("resume", "q1", "--restart")):
    """resume q1 --restart WORDS: (returncode, stderr, config.json of the new start or None)."""
    from test_live_regressions import Relay, wait_for
    kept = tmp_path / f"kept-run-{len(list(tmp_path.glob('kept-run-*')))}"
    before = len([call for call in host.calls() if call[:2] == ["pod", "create"]])
    process = host.popen(*command, *words, env={**env, "FAKE_PODMAN_KEEP": str(kept)})
    try:
        wait_for(lambda: len([call for call in host.calls() if call[:2] == ["pod", "create"]]) > before
                 or process.poll() is not None)
    except Exception:  # noqa: BLE001 - the refusal is the answer
        pass
    relay = None
    if process.poll() is None:
        relay = Relay(host.home / ".local/state/sandbox-ai/sessions/q1/tmux/relay/attach.sock")
    try:
        _, err = process.communicate(timeout=120)
    finally:
        if relay is not None:
            relay.close()
    config = kept / "session" / "config.json"
    if process.returncode == 0:  # (the launcher is done once the terminal is attached; the sandbox's `run` copies the
        wait_for(lambda: read_config(config) is not None)  # session directory on its own, later on a slow runner)
    return process.returncode, err, read_config(config)


def read_config(path):
    """The config.json the sandbox kept, or None while it is not there (whole) yet."""
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


@pytest.fixture
def noconfig(host):
    env, relay = start_session(host, "--no-config")
    yield host, env
    host.run("stop", "q1", "--no-keep", env=env)
    relay.close()


KEPT = ["--allow-host", "kept.example.org", "--allow-tcp", "192.0.2.7:8443"]


def test_a_session_started_with_no_config_says_what_was_kept_and_is_not_in_its_restart(noconfig, tmp_path):
    host, env = noconfig
    keep(host, env, KEPT)
    status, err, config = restart(host, env, tmp_path=tmp_path)
    assert status == 0, err
    assert "kept.example.org" not in json.dumps(config)
    assert "not part of this start" in err and "--no-config" in err, err
    assert "--allow-host kept.example.org" in err and "--allow-tcp 192.0.2.7:8443" in err, err
    assert "--take-kept" in err and "--no-take-kept" in err, err


def test_take_kept_adds_them_for_this_start_and_no_take_kept_starts_without_asking(noconfig, tmp_path):
    host, env = noconfig
    keep(host, env, KEPT)
    status, err, config = restart(host, env, "--take-kept", tmp_path=tmp_path)
    assert status == 0, err
    assert "kept.example.org" in json.dumps(config) and "192.0.2.7" in json.dumps(config), (config, err)
    assert "taken in" in err and "kept.example.org" in err, err
    status, err, config = restart(host, env, "--no-take-kept", tmp_path=tmp_path)
    assert status == 0, err
    assert "kept.example.org" not in json.dumps(config)
    assert "not part of this start" not in err, err


def test_take_kept_is_for_one_start_never_saved_in_the_sessions_options(noconfig, tmp_path):
    host, env = noconfig
    keep(host, env, KEPT)
    status, err, config = restart(host, env, "--take-kept", tmp_path=tmp_path)
    assert status == 0, err
    saved = json.loads((host.home / ".local/state/sandbox-ai/sessions/q1/session.json").read_text())
    assert "--take-kept" not in saved["options"] and "--no-take-kept" not in saved["options"], saved["options"]
    status, err, config = restart(host, env, tmp_path=tmp_path)  # (the next restart is asked about it again)
    assert status == 0 and "kept.example.org" not in json.dumps(config)
    assert "not part of this start" in err, err


def test_keep_kept_always_lists_what_was_kept_and_whether_the_next_start_has_it(noconfig, tmp_path, monkeypatch):
    host, env = noconfig
    keep(host, env, KEPT)
    approvals = load_approvals(host, monkeypatch)
    approvals.remember(str(host.workspace), host="always.example.org")
    shown = host.run("keep", "q1", "--kept-always", env=env)
    assert shown.returncode == 0, shown.stderr
    assert "NOT in its next start: host kept.example.org (project file) - it is started with --no-config" in shown.stdout
    assert "in its next start: host always.example.org (approved always)" in shown.stdout
    data = json.loads(host.run("keep", "q1", "--kept-always", "--json", env=env).stdout)
    by_id = {item["id"]: item for item in data["items"]}
    assert by_id["host:kept.example.org"]["applied"] is False and by_id["host:kept.example.org"]["offered"] is True
    assert by_id["address:192.0.2.7:8443"]["option"] == ["--allow-tcp", "192.0.2.7:8443"]
    assert by_id["host:always.example.org"]["applied"] is True and by_id["host:always.example.org"]["source"] == \
        "approved always"
    assert data["project"].endswith("/.sandbox-ai.json") and data["file"] == "trusted"


def net_module(monkeypatch, tmp_path):
    import importlib.util
    from pathlib import Path
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    spec = importlib.util.spec_from_file_location("net_kept_always", Path(__file__).resolve().parents[1] / "sandbox"
                                                  / "net.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def kept_run(net, tmp_path, reads_file):
    """A run record of codex whose project file kept KEPT and approved.json always.example.org; READS_FILE: its start
    read that file (its reach lists the file's allowances)."""
    l = net.launcher()
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    path = work / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "codex", "options": KEPT}))
    l.trust_config(path)
    l.load_approvals_module().remember(str(work), host="always.example.org")
    reach = [{"kind": "https", "what": "always.example.org", "source": "approved"}]
    if reads_file:
        reach += [{"kind": "https", "what": "kept.example.org", "source": "project"},
                  {"kind": "tcp", "what": "192.0.2.7:8443", "source": "project"}]
    return {"workspace": str(work), "agent": "codex", "reach": reach,
            "project_file": {"path": str(path) if reads_file else None, "sha256": None, "text": None}}


def test_net_show_lists_what_was_kept_always_and_whether_this_run_has_it(tmp_path, monkeypatch):
    """A run whose start read no project file (--no-config): the file's allowances are marked "no", with why."""
    net = net_module(monkeypatch, tmp_path)
    record = kept_run(net, tmp_path, reads_file=False)
    kept = net.run_kept(record)
    by_id = {item["id"]: item for item in kept}
    assert by_id["host:kept.example.org"]["has"] is False and "--no-config" in by_id["host:kept.example.org"]["why"]
    assert by_id["address:192.0.2.7:8443"]["source"] == "project file"
    assert by_id["host:always.example.org"]["has"] is True and by_id["host:always.example.org"]["source"] == \
        "approved always"
    lines = []
    net.show({}, out=lines.append, started=record["reach"], kept=kept)
    text = "\n".join(lines)
    assert "Kept 'always' for this project" in text
    row = [line for line in lines if "kept.example.org" in line and "project file" in line]
    assert row and " no " in row[0] and "--no-config" in text, text
    shown = []
    net.show({}, out=shown.append, as_json=True, kept=kept)
    assert {item["id"] for item in json.loads("".join(shown))["kept"]} >= {"host:kept.example.org"}


def test_net_show_says_yes_for_what_a_run_that_read_the_project_file_has(tmp_path, monkeypatch):
    net = net_module(monkeypatch, tmp_path)
    kept = net.run_kept(kept_run(net, tmp_path, reads_file=True))
    assert {item["id"]: item["has"] for item in kept} == {
        "host:kept.example.org": True, "address:192.0.2.7:8443": True, "host:always.example.org": True}
    record = kept_run(net, tmp_path, reads_file=True)  # (a run of an older sandbox-ai: no list of what it may reach)
    del record["reach"]
    assert {item["has"] for item in net.run_kept(record)} == {None}


def test_a_keep_into_a_project_folder_that_cannot_be_written_says_it_holds_for_the_run_only(tmp_path, monkeypatch):
    """A read-only folder, a full disk, a missing right: "kept" was a raw OS error after the run had the allowance -
    said now: not kept, what holds for the run only, what to add by hand."""
    net = net_module(monkeypatch, tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    real = os.open

    def refuse(path, flags, *args, **kwargs):
        if str(path).endswith(".tmp") and ".sandbox-ai.json" in str(path):
            raise PermissionError(30, "Read-only file system", str(path))
        return real(path, flags, *args, **kwargs)
    monkeypatch.setattr(os, "open", refuse)
    with pytest.raises(ValueError) as refused:
        net.keep_in_project({"workspace": str(work), "agent": "codex"}, ["--allow-host", "kept.example.org"])
    text = str(refused.value)
    assert "not kept" in text and "Read-only file system" in text and "this run only" in text, text
    assert "--allow-host kept.example.org" in text, text
    assert not (work / ".sandbox-ai.json").exists()


def test_a_team_member_of_another_agent_takes_the_files_kept_allowances(tmp_path, monkeypatch):
    """member_document leaves out only what is about the file's own agent: the hosts, addresses and decisions kept
    'always' hold for a member too (they are the project's)."""
    import importlib.util
    from pathlib import Path
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    spec = importlib.util.spec_from_file_location("agent_sandbox_member", Path(__file__).resolve().parents[1]
                                                  / "sandbox" / "agent_sandbox.py")
    s = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(s)
    work = tmp_path / "work"
    work.mkdir()
    path = work / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "codex", "options": [
        "--allow-host", "kept.example.org", "--allow-tcp", "192.0.2.7:8443", "--decide", "pushes@github.com=allow",
        "--model", "gpt-x"]}))
    s.trust_config(path)
    a = s.parse_args(["qwen", "--workspace", str(work), "--team-member", "lead"])
    _, document = s.load_project_config(a)
    assert document["options"][:6] == ["--allow-host", "kept.example.org", "--allow-tcp", "192.0.2.7:8443",
                                       "--decide", "pushes@github.com=allow"], document
    assert "--model" not in document["options"]


def test_a_strict_security_mode_refuses_the_start_that_the_files_kept_hosts_would_widen(host):
    """The file's kept --allow-host in the mode high: the start is refused, naming the option and the way out - never
    started without it in silence."""
    project = host.workspace / ".sandbox-ai.json"
    project.write_text(json.dumps({"version": 1, "agent": "qwen", "options": KEPT}))
    assert host.run("wizard", "trust", "--yes", str(project)).returncode == 0
    refused = host.run("qwen", "--mode", "high", "--dry-run")
    assert refused.returncode != 0
    assert "--allow-host kept.example.org widens the security mode high" in refused.stderr, refused.stderr
    assert host.run("qwen", "--mode", "lax", "--dry-run").returncode == 0


def test_a_project_file_of_another_agent_refuses_the_start_and_names_the_way_out(host):
    project = host.workspace / ".sandbox-ai.json"
    project.write_text(json.dumps({"version": 1, "agent": "codex", "options": KEPT[:2]}))
    assert host.run("wizard", "trust", "--yes", str(project)).returncode == 0
    refused = host.run("qwen", "--dry-run")
    assert refused.returncode != 0 and "is for codex" in refused.stderr and "would not apply" in refused.stderr
    assert "sandbox-ai qwen --no-config" in refused.stderr, refused.stderr


def test_a_terminal_is_asked_once_and_a_script_is_told(noconfig, tmp_path):
    """sessions.kept_answer: --take-kept / --no-take-kept answer it; on a terminal one question (Y takes them in); a
    start without a terminal is asked nothing (its supervisor says what is lacking, with the options)."""
    import importlib.util
    from pathlib import Path
    host, env = noconfig
    keep(host, env, KEPT)
    old = {key: os.environ.get(key) for key in ("HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME")}
    os.environ.update(HOME=str(host.home), XDG_CONFIG_HOME=str(host.home / ".config"),
                      XDG_STATE_HOME=str(host.home / ".local/state"))
    try:
        spec = importlib.util.spec_from_file_location("sessions_kept_answer", Path(__file__).resolve().parents[1]
                                                      / "sandbox" / "sessions.py")
        sessions = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sessions)
        data = sessions.load("q1")
        said = []
        assert sessions.kept_answer("q1", data, True, out=said.append) is True
        assert sessions.kept_answer("q1", data, False, out=said.append) is False
        assert sessions.kept_answer("q1", data, None, out=said.append, tty=False) is None and not said
        assert sessions.kept_answer("q1", data, None, out=said.append, tty=True, read=lambda prompt: "") is True
        assert any("not part of this start" in line and "--no-config" in line for line in said), said
        assert sessions.kept_answer("q1", data, None, out=said.append, tty=True, read=lambda prompt: "n") is False
        assert sessions.kept_answer("q1", data, None, out=said.append, tty=True, read=lambda prompt: "y") is True
        assert sessions.kept_words(True) == ["--take-kept"] and sessions.kept_words(False) == ["--no-take-kept"] \
            and sessions.kept_words(None) == []
    finally:
        for key, value in old.items():
            os.environ.pop(key, None) if value is None else os.environ.__setitem__(key, value)


def load_approvals(host, monkeypatch):
    """approvals.py with the host's XDG_CONFIG_HOME (where approved.json lies)."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("approvals_kept_always", Path(__file__).resolve().parents[1]
                                                  / "sandbox" / "approvals.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(host.home / ".config"))
    return module


def stop(host, env, relay):
    host.run("stop", "q1", "--no-keep", env=env)
    relay.close()


def test_a_start_that_reads_another_config_says_what_the_projects_own_file_kept(host, tmp_path):
    other = tmp_path / "other.json"
    other.write_text(json.dumps({"version": 1, "agent": "qwen", "options": ["--allow-host", "other.example.org"]}))
    assert host.run("wizard", "trust", "--yes", str(other)).returncode == 0
    env, relay = start_session(host, "--config", str(other))
    try:
        keep(host, env, ["--allow-host", "kept.example.org", "--allow-host", "other.example.org"])
        status, err, config = restart(host, env, tmp_path=tmp_path)
        assert status == 0, err
        shown = json.dumps(config)
        assert "other.example.org" in shown and "kept.example.org" not in shown
        assert "not part of this start" in err and "another configuration" in err, err
        assert "--allow-host kept.example.org" in err and "--allow-host other.example.org" not in err, err
        status, err, config = restart(host, env, "--take-kept", tmp_path=tmp_path)
        assert status == 0 and "kept.example.org" in json.dumps(config), (err, config)
    finally:
        stop(host, env, relay)


def test_a_restart_is_read_after_a_slow_sandbox_kept_its_session_directory(host, tmp_path):
    # (the launcher returns once the terminal is attached, the sandbox's `run` copies on its own: GitHub's runner lost)
    other = tmp_path / "other.json"
    other.write_text(json.dumps({"version": 1, "agent": "qwen", "options": ["--allow-host", "other.example.org"]}))
    assert host.run("wizard", "trust", "--yes", str(other)).returncode == 0
    env, relay = start_session(host, "--config", str(other))
    try:
        status, err, config = restart(host, {**env, "FAKE_PODMAN_KEEP_DELAY": "2"}, tmp_path=tmp_path)
        assert status == 0, err
        assert "other.example.org" in json.dumps(config), config
    finally:
        stop(host, env, relay)


def test_a_project_file_changed_since_it_was_trusted_says_what_was_kept_in_it_and_how_to_get_it_back(host, tmp_path):
    project = host.workspace / ".sandbox-ai.json"
    project.write_text(json.dumps({"version": 1, "agent": "qwen", "options": KEPT}))
    assert host.run("wizard", "trust", "--yes", str(project)).returncode == 0
    env, relay = start_session(host)
    try:
        project.write_text(json.dumps({"version": 1, "agent": "qwen", "options": [*KEPT, "--allow-host", "agent.example.org"]}))
        status, err, config = restart(host, env, tmp_path=tmp_path)
        assert status != 0 and config is None, err
        assert "changed since it was trusted" in err, err
        assert "kept.example.org" in err and "192.0.2.7:8443" in err, err  # what its last start read of what was kept
        assert "agent.example.org" not in err, err  # (what the agent wrote is no allowance you kept)
        assert "resume q1 --restart --last-config" in err and "wizard trust" in err, err
    finally:
        stop(host, env, relay)


def test_last_config_says_what_was_kept_after_the_file_its_last_start_read(host, tmp_path):
    project = host.workspace / ".sandbox-ai.json"
    project.write_text(json.dumps({"version": 1, "agent": "qwen", "options": ["--allow-host", "other.example.org"]}))
    assert host.run("wizard", "trust", "--yes", str(project)).returncode == 0
    env, relay = start_session(host)
    try:
        keep(host, env, ["--allow-host", "other.example.org", "--allow-host", "kept.example.org"])
        status, err, config = restart(host, env, "--last-config", tmp_path=tmp_path)
        assert status == 0, err
        shown = json.dumps(config)
        assert "other.example.org" in shown and "kept.example.org" not in shown, config
        assert "not part of this start" in err and "--last-config" in err, err
        assert "--allow-host kept.example.org" in err and "--allow-host other.example.org" not in err, err
        status, err, config = restart(host, env, "--last-config", "--take-kept", tmp_path=tmp_path)
        assert status == 0 and "kept.example.org" in json.dumps(config), (err, config)
    finally:
        stop(host, env, relay)
