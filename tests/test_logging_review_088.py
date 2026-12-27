"""Logging review 0.2.88 (user: "pruefen ob wir stellen haben die geloggt werden muessen es aber nicht passiert"):
what must leave a line in launcher.log and did not - a canary's action and the kill switch a resume failed to apply,
the warnings and errors a command says while it ends well, a thread that dies, the steps of update --all and of a
fix plan, a schedule's stop, a host command that fails - each a short line, error first, never a secret."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import threading
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "ghp_" + "Q1w2E3r4T5y6U7i8O9p0A1s2D3f4G5h6J7k8"


def load(name, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.delenv("SANDBOX_AI_DEBUG", raising=False)
    spec = importlib.util.spec_from_file_location(f"{name}_for_logging_088", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    shared = sys.modules.get("sandbox_ai_launchlog")
    if shared is not None:
        shared.flush()
        shared.forget_states()
    return module


def log_text(tmp_path):
    shared = sys.modules.get("sandbox_ai_launchlog")
    if shared is not None:
        shared.flush()
    path = tmp_path / "state" / "sandbox-ai" / "launcher.log"
    return path.read_text() if path.exists() else ""


# --- canaries ---------------------------------------------------------------------------------------------------------

def canary_plan(canary, tmp_path, cut=None):
    class Net:
        def apply_pending_cut(self, directory):
            if cut is not None:
                raise cut

    class Starts:
        def module(self, name):
            return Net()

    launcher = types.SimpleNamespace(load_starts_module=lambda: Starts(),
                                     podman_command=lambda a, *args: ["podman", *args])
    a = types.SimpleNamespace(run_id="claude-20261226-101010-abcd", backend="podman", running_pod="pod1",
                              start_key="k1", tmux_socket_dir=None, pod_name="agent-claude-x")
    plan = canary.Plan(a, tmp_path / "home", launcher=launcher, runner=lambda *args, **kwargs: None)
    plan.log_dir = tmp_path / "logs"
    plan.log_dir.mkdir()
    plan.control_dir = tmp_path / "control"
    plan.marker = lambda: None
    return plan


def test_a_canary_action_and_the_pause_are_in_the_launcher_log(tmp_path, monkeypatch):
    canary = load("canary", tmp_path, monkeypatch)
    plan = canary_plan(canary, tmp_path)
    plan.record({"event": "send", "canary": "aws-1", "action": "stop",
                 "summary": f"a token of the decoy file ~/.aws/credentials left the sandbox ({TOKEN})"})
    plan.record({"event": "read", "canary": "aws-1", "action": "log", "summary": "opened"})
    assert plan.pause() is True
    text = log_text(tmp_path)
    assert "WARNING canary: claude-20261226-101010-abcd: canary aws-1: a token of the decoy file" in text
    assert "(stop)" in text and "WARNING canary: claude-20261226-101010-abcd: paused; continue with" in text
    assert "opened" not in text, "a plain read (log) is DEBUG only"
    assert TOKEN not in text


def test_a_kill_switch_the_resume_could_not_apply_is_said(tmp_path, monkeypatch):
    canary = load("canary", tmp_path, monkeypatch)
    plan = canary_plan(canary, tmp_path, cut=OSError("the control socket is gone"))
    assert plan.pause() is True and plan.resume() is True
    text = log_text(tmp_path)
    assert "ERROR   canary: claude-20261226-101010-abcd: resumed, but the kill switch asked for while it was paused " \
           "was not applied (OSError: the control socket is gone): sandbox-ai net cut" in text
    records = (tmp_path / "logs" / "canaries.jsonl").read_text()
    assert '"event": "error"' in records and "kill switch" in records


def test_a_canary_record_that_cannot_be_written_is_said_once(tmp_path, monkeypatch):
    canary = load("canary", tmp_path, monkeypatch)
    plan = canary_plan(canary, tmp_path)
    monkeypatch.setattr(canary, "append_line", lambda path, record, limit=None: False)
    plan.record({"event": "send", "canary": "aws-1", "action": "block", "summary": "first"})
    plan.record({"event": "send", "canary": "aws-1", "action": "block", "summary": "second"})
    text = log_text(tmp_path)
    assert text.count("ERROR   canary: claude-20261226-101010-abcd: a canary record could not be written") == 1


def test_a_canary_mark_that_cannot_be_written_is_an_error(tmp_path, monkeypatch):
    canary = load("canary", tmp_path, monkeypatch)
    plan = canary_plan(canary, tmp_path)
    plan.marker = lambda: tmp_path / "no-such-folder" / "paused"
    assert plan.pause() is True
    assert "ERROR   canary: claude-20261226-101010-abcd: paused, but the canary's mark could not be written" in \
        log_text(tmp_path)


# --- a command's own warnings and errors ------------------------------------------------------------------------------

def run_logged(main, command, rest, lines, status=0):
    def call():
        for line in lines:
            print(line, file=sys.stderr)
        return status
    saved = sys.stderr
    try:
        return main.logged_command(command, rest, call)
    finally:
        sys.stderr = saved


def test_the_warnings_of_a_command_that_ends_well_are_in_the_launcher_log(tmp_path, monkeypatch):
    main = load("main", tmp_path, monkeypatch)
    run_logged(main, "update", ["--all", "--yes"], [
        "sandbox-ai update: step 3 of 4: images: building team",
        "sandbox-ai update: error: image team failed: sandbox-ai build team ended with 1 (said above)",
        f"sandbox-ai update: warning: the host ct1 did not answer (token {TOKEN})",
        "sandbox-ai update: updated: nothing", "sandbox-ai update: left: image claude (current)"])
    text = log_text(tmp_path)
    assert "ERROR   command: sandbox-ai update: error: image team failed: sandbox-ai build team ended with 1" in text
    assert "WARNING command: sandbox-ai update: warning: the host ct1 did not answer" in text
    assert "step 3 of 4" not in text and TOKEN not in text
    assert text.index("error: image team failed") < text.index("update --all --yes: done after")


def test_the_error_a_failed_command_ends_with_is_said_once(tmp_path, monkeypatch):
    main = load("main", tmp_path, monkeypatch)
    run_logged(main, "net", ["allow", "q1", "-A", "example.org"], [
        "sandbox-ai net: warning: q1 is starting", "sandbox-ai net: error: the sandbox does not answer"], status=1)
    text = log_text(tmp_path)
    assert text.count("the sandbox does not answer") == 1 and text.count("q1 is starting") == 1
    assert "WARNING command: sandbox-ai net allow q1 -A example.org: exit status 1 after" in text


def test_a_command_that_only_looks_says_nothing_of_its_warnings(tmp_path, monkeypatch):
    main = load("main", tmp_path, monkeypatch)
    run_logged(main, "list", [], ["sandbox-ai list: warning: a damaged record", "a", "b", "c"])
    assert "damaged record" not in log_text(tmp_path)


# --- a thread that dies -----------------------------------------------------------------------------------------------

def test_a_thread_that_ends_by_an_error_says_so(tmp_path, monkeypatch):
    main = load("main", tmp_path, monkeypatch)
    monkeypatch.setattr(threading, "excepthook", lambda args: None)  # (the default's traceback: not here)

    def watch():
        raise RuntimeError(f"the control socket is gone ({TOKEN})")

    def call():
        thread = threading.Thread(target=watch, name="approvals-watch")
        thread.start()
        thread.join()
        return 0
    main.logged_command("web", [], call)
    text = log_text(tmp_path)
    assert "ERROR   web: the thread approvals-watch ended by an error at test_logging_review_088.py:" in text
    assert "in watch: RuntimeError: the control socket is gone" in text and TOKEN not in text
    main.launch_log().catch_threads()  # (once: never a second hook around the first)
    assert threading.excepthook._sandbox_ai


def test_the_launcher_catches_its_threads():
    source = (ROOT / "sandbox" / "launcher_09_manifests_presets_errors.py").read_text()
    assert 'LOG.catch_threads("start")' in source.split("def main(argv):", 1)[1].split("try:", 1)[0]


# --- the fixes of a plan ----------------------------------------------------------------------------------------------

def test_each_fix_done_or_failed_is_in_the_launcher_log(tmp_path, monkeypatch):
    fixes = load("fixes", tmp_path, monkeypatch)
    items = [fixes.fix("image", "claude", "the image of claude is not built", "build it", [["sandbox-ai", "build",
                                                                                           "claude"]]),
             fixes.fix("login", "codex", "codex is not logged in", "log in", [["sandbox-ai", "login", "codex",
                                                                              "--token", TOKEN]], needed=False),
             fixes.fix("mcp", "jadx", "jadx is not added", "add it", [["sandbox-ai", "mcp", "add", "jadx"]])]
    ends = {"build": (0, []), "login": (1, ["refused"]), "mcp": (1, ["no such server in the catalog"])}
    with pytest.raises(ValueError):
        fixes.run(items, out=lambda text: None, run_command=lambda command, terminal: ends[command[1]])
    text = log_text(tmp_path)
    assert "INFO    fix: image:claude: done in 0 s: build it" in text
    assert "WARNING fix: mcp:jadx: failed after 0 s: sandbox-ai mcp add jadx: exit status 1: no such server in " \
           "the catalog" in text
    assert "WARNING fix: login:codex: failed after 0 s: sandbox-ai login codex --token [secret]: exit status 1: " \
           "refused (not needed: the start goes on without it)" in text
    assert TOKEN not in text


def test_a_fix_line_in_the_launchers_process_keeps_its_words(tmp_path, monkeypatch):
    """In the launcher's process launcher.log's lines also pass the proxy's redaction (agent_sandbox: set_redactor):
    it took the [secret] of `--token [secret]:` for the token and the colon with it ("--token [redacted] exit status
    1"; CI #249, after a test that loaded agent_sandbox in the same process). Its own [secret] is not a value there."""
    fixes = load("fixes", tmp_path, monkeypatch)
    spec = importlib.util.spec_from_file_location("agent_sandbox_for_logging_088", ROOT / "sandbox" / "agent_sandbox.py")
    launcher = importlib.util.module_from_spec(spec)
    shared = sys.modules["sandbox_ai_launchlog"]
    monkeypatch.setattr(shared, "_redactor", shared._redactor)  # (put back after this test: the module is shared)
    spec.loader.exec_module(launcher)
    assert shared._redactor == launcher.RUNTIME.redact_text
    items = [fixes.fix("login", "codex", "codex is not logged in", "log in", [["sandbox-ai", "login", "codex",
                                                                              "--token", TOKEN]], needed=False)]
    fixes.run(items, out=lambda text: None, run_command=lambda command, terminal: (1, ["refused"]))
    text = log_text(tmp_path)
    assert "WARNING fix: login:codex: failed after 0 s: sandbox-ai login codex --token [secret]: exit status 1: " \
           "refused (not needed: the start goes on without it)" in text, text
    assert TOKEN not in text
    shared.info("test", f"sandbox-ai login codex --token {TOKEN}: --password hunter22 and Bearer {TOKEN}")
    text = log_text(tmp_path)
    assert TOKEN not in text and "hunter22" not in text, text


# --- the security mode ------------------------------------------------------------------------------------------------

def test_what_a_stricter_mode_could_not_take_back_is_said(tmp_path, monkeypatch):
    mode = load("mode_cmd", tmp_path, monkeypatch)

    class Net:
        def remembered(self, record):
            return ["example.org"]

        def update_hosts(self, record, add, remove=()):
            raise OSError("the hosts file is read-only")

        def given_file(self, record):
            return tmp_path / "given.json"
    monkeypatch.setattr(mode, "module", lambda name: Net())
    said = mode.forget_given({"run": "claude-20261226-101010-abcd", "name": "q1"})
    assert said.startswith("the names allowed during the run could not be taken out of its hosts file (OSError")
    assert "WARNING mode: q1: the names allowed during the run could not be taken out of its hosts file" in \
        log_text(tmp_path)
    monkeypatch.setattr(Net, "update_hosts", lambda self, record, add, remove=(): None)
    assert mode.forget_given({"run": "r", "name": "q1"}) is None


# --- schedules --------------------------------------------------------------------------------------------------------

def test_a_schedule_run_that_cannot_be_stopped_or_pruned_says_so(tmp_path, monkeypatch):
    schedule = load("schedule", tmp_path, monkeypatch)

    def run(argv, **kwargs):
        if "stop" in argv:
            raise subprocess.TimeoutExpired(argv, 30)
        return subprocess.CompletedProcess(argv, 1, "", "sandbox-ai delete: old1 is running")

    class Ended:
        def poll(self):
            return 0
    schedule.stop_process(Ended(), "nightly-1", run=run)
    monkeypatch.setattr(schedule, "load_state", lambda name: {"starts": ["old1", "old2"]})
    monkeypatch.setattr(schedule, "save_state", lambda name, state: None)
    schedule.prune_starts("nightly", {"keep_starts": 1}, "new1", run=run)
    text = log_text(tmp_path)
    assert "WARNING schedule: nightly-1: past its time, and sandbox-ai stop nightly-1 failed; its launcher's " \
           "processes are ended: TimeoutExpired: no answer within 30 s" in text
    assert "WARNING schedule: nightly: the old start old1 was not deleted (keep_starts 1): exit status 1: " \
           "sandbox-ai delete: old1 is running" in text


# --- the cleanup of an ended run --------------------------------------------------------------------------------------

def test_an_ended_runs_cleanup_that_fails_says_what_is_left(tmp_path, monkeypatch):
    liveness = load("liveness", tmp_path, monkeypatch)
    run_dir = tmp_path / "claude-20261226-101010-abcd"
    run_dir.mkdir()
    assert liveness.keep_answers(run_dir) is None and log_text(tmp_path) == "", "nothing asked: nothing said"
    (run_dir / "approvals").mkdir()
    (run_dir / "approvals" / "q1.done").write_text("{")
    monkeypatch.setattr(liveness.importlib.util, "spec_from_file_location",
                        lambda *args, **kwargs: (_ for _ in ()).throw(OSError("damaged copy")))
    assert liveness.keep_answers(run_dir) is None
    assert liveness.release_remote("claude-20261226-101010-abcd") == []
    text = log_text(tmp_path)
    assert "WARNING gc: claude-20261226-101010-abcd: the answers of the ended run could not be kept: OSError: " \
           "damaged copy" in text
    assert "WARNING gc: claude-20261226-101010-abcd: its remote folders (sshfs) could not be unmounted; sandbox-ai " \
           "gc tries again: OSError: damaged copy" in text


# --- the daily pass ---------------------------------------------------------------------------------------------------

def test_the_daily_pass_says_what_failed_and_never_dies_silently(tmp_path, monkeypatch):
    statedirs = load("statedirs", tmp_path, monkeypatch)
    log = load("launchlog", tmp_path, monkeypatch).load()  # (the one copy every module logs through)

    class Starts:
        LOG = log
        PRUNE_CACHES_UNUSED_DAYS, PRUNE_CACHES_OFF = 7, "x"

        def compact_logs(self, dry_run, budget):
            return {"compressed": [], "split": [], "dropped": [], "saved": 0, "errors": ["a.log: Permission denied"],
                    "unfinished": False}

        def expire_logs(self, shown):
            return {"removed": [], "freed": 0, "errors": []}

        def expire_by_default(self):
            raise RuntimeError("the registry is locked")

        def end_unused_servers(self):
            raise OSError("podman did not answer")

        def entries(self, *args, **kwargs):
            return []

        def prune_caches_auto(self, entries, unused_days):
            return []
    assert statedirs.auto_main(Starts()) == 0
    text = log_text(tmp_path)
    assert "WARNING statedirs: daily pass: 2 left as they were: a.log: Permission denied; the MCP servers nobody " \
           "uses were not ended: OSError: podman did not answer" in text
    assert "WARNING statedirs: daily pass: the expiry of kept starts did not run: the registry is locked" in text

    class Broken(Starts):
        def compact_logs(self, dry_run, budget):
            raise KeyError("compressed")
    assert statedirs.auto_main(Broken()) == 1
    assert "ERROR   statedirs: the daily pass (log compaction, expiry, caches) ended by an error; sandbox-ai gc " \
           "does it by hand: KeyError: 'compressed'" in log_text(tmp_path)


# --- the web service --------------------------------------------------------------------------------------------------

def test_a_web_action_whose_command_failed_is_a_warning(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.syspath_prepend(str(ROOT / "tests"))
    import test_web as T
    monkeypatch.setattr(T.w, "SCRYPT", T.FAST)
    secret = T.add_user()
    runner = T.FakeRunner({("defaults",): (1, "", "sandbox-ai defaults: the defaults file is read-only")})
    svc = T.service(runner)
    _, headers, body = T.login(svc, secret)
    ok = {**T.HEADERS, "Cookie": T.cookie_of(headers), "X-CSRF-Token": body["csrf"]}
    status, _, _ = svc.handle("POST", "/api/hosts/ct1/defaults", ok,
                              b'{"key": "safeguard_mute", "value": ["dns"]}', "192.0.2.1")
    assert status >= 500
    text = log_text(tmp_path)
    assert f"WARNING webui: admin from 192.0.2.1: POST /api/hosts/ct1/defaults: refused ({status}): " in text
    assert "the defaults file is read-only" in text


# --- reading them: errors first ---------------------------------------------------------------------------------------

def test_logs_errors_shows_only_the_errors_and_warnings(tmp_path, monkeypatch):
    logs = load("logs", tmp_path, monkeypatch)
    launcher = tmp_path / "state" / "sandbox-ai" / "launcher.log"
    launcher.parent.mkdir(parents=True, exist_ok=True)
    launcher.write_text(
        "2026-12-26 10:00:00.001 11 INFO    command: asked: sandbox-ai update --all\n"
        "2026-12-26 10:00:01.001 11 ERROR   command: sandbox-ai update: error: image team failed\n"
        "2026-12-26 10:00:02.001 11 DEBUG   hosts: ct1: sandbox-ai list (0.1 s): exit status 0\n"
        "2026-12-26 10:00:03.001 11 WARNING hosts: ct1: sandbox-ai hosts run (0.1 s): exit status 255\n"
        "2026-12-26 10:00:04.001 11 INFO    command: sandbox-ai update --all: exit status 1 after 9.0 s\n")
    shown = []
    assert logs.show_log("launcher", None, 200, False, False, out=shown.append, errors=True) == 0
    assert shown == ["2026-12-26 10:00:01.001 11 ERROR   command: sandbox-ai update: error: image team failed",
                     "2026-12-26 10:00:03.001 11 WARNING hosts: ct1: sandbox-ai hosts run (0.1 s): exit status 255"]
    shown.clear()
    logs.show_log("launcher", None, 1, False, False, out=shown.append, errors=True)
    assert len(shown) == 1 and "exit status 255" in shown[0], "-n N: the newest N of them"
    supervisor = tmp_path / "supervisor.log"
    supervisor.write_text("agent-sandbox: starting claude\nagent-sandbox: warning: the image is old\n"
                          "Traceback (most recent call last):\n  File \"x.py\", line 1\nRuntimeError: boom\n"
                          "Error: could not find pasta\nall is well\n")
    shown.clear()
    logs.show_log("supervisor", str(tmp_path), 200, False, False, out=shown.append, errors=True)
    assert shown == ["agent-sandbox: warning: the image is old", "Traceback (most recent call last):",
                     "RuntimeError: boom", "Error: could not find pasta"]
    with pytest.raises(SystemExit):
        logs.cli(["--mcp-calls", "--errors", "q1"])


def test_the_apps_poll_of_the_questions_leaves_no_line_every_25_seconds(tmp_path, monkeypatch):
    """The user's launcher.log (2026-12-27): two INFO lines of `approvals watch --json --since ID --timeout 25` every
    25 seconds, day and night, around the lines that mattered (an orphaned session). A watch only looks: its end at
    DEBUG, a failure once."""
    main = load("main", tmp_path, monkeypatch)
    assert main.only_looks("approvals", ["watch", "--json", "--since", "5395626a42776800", "--timeout", "25"])
    main.logged_command("approvals", ["watch", "--json", "--timeout", "25"], lambda: 0)
    assert "approvals watch" not in log_text(tmp_path)
    main.logged_command("approvals", ["allow", "1798359172-489125925-38"], lambda: 0)
    assert "asked: sandbox-ai approvals allow" in log_text(tmp_path)  # (what changes something: still said)


def test_typing_into_an_ssh_session_is_said_although_its_word_is_watch(tmp_path, monkeypatch):
    """`watch` became a looking word for the app's poll of the questions (approvals watch); `ssh-keys watch --type
    RUN SESSION` types into an agent's SSH session as you (the web's and the app's Watch and type) - an act, its lines
    at INFO as every command that changes something (weekly review 2026-12-27 R4)."""
    main = load("main", tmp_path, monkeypatch)
    assert main.only_looks("ssh-keys", ["watch", "web-1a2b", "s0001"])
    assert not main.only_looks("ssh-keys", ["watch", "--type", "web-1a2b", "s0001"])
    main.logged_command("ssh-keys", ["watch", "--type", "web-1a2b", "s0001"], lambda: 0)
    assert "asked: sandbox-ai ssh-keys watch --type" in log_text(tmp_path)
