"""Review 2026-12-21 R2-1 (the user, four times: "approvals are lost at restart"): what the human allowed for the run
- an approval answered "for the run" (app, web, CLI, desktop notification: each answers through approvals.answer),
`net allow` - is kept with the session at the moment it is given, in the session's own folder on disk, and comes back
at its next start whatever ended the run: a machine restart (the run folder is in a tmpfs), the stop of an orphaned
session, `stop --all`, a lost supervisor (reaped), an abnormal end. Through the real entry point (./sandbox-ai as a
process, Podman faked: tests/live_fakes.py) where it can be reached so; the rest in process, on the real files."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
import time
import types

import pytest

from live_fakes import Host

ROOT = Path(__file__).resolve().parents[1]
RUN, KEY, POD = "codex-1234abcd", "web", "agent-codex-1234abcd"
ADDRESS = "93.184.216.34:8443"
ITEM_ID = f"address:{ADDRESS}"


def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_kept_resume", ROOT / f"sandbox/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Running:
    """The session KEY of a Host, running: its supervisor a process of its own (its command line names the session's
    tmux folder, as the launcher's does), its run folder registered with a question for ADDRESS, and a fake supervisor
    beside it that applies each answer as the real one does (approvals/ID.done)."""

    def __init__(self, tmp_path):
        self.host = Host(tmp_path / "h")
        self.host.add_image("localhost/codex-sandbox:latest")
        self.session = self.host.home / ".local/state/sandbox-ai/sessions" / KEY
        (self.session / "tmux").mkdir(parents=True)
        self.holder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(900)", "agent_sandbox.py",
                                        "--tmux-socket-dir", str(self.session / "tmux")])
        self.data = {"agent": "codex", "options": ["--backend", "podman", "--no-provider-defaults"], "agent_args": [],
                     "backend": "podman", "workspace": str(self.host.workspace), "cwd": str(self.host.workspace),
                     "created": "2026-12-21T08:00:00Z", "started": "2026-12-21T08:00:00Z", "pod": POD, "name": KEY,
                     "ready": True, "run": RUN, "pid": self.holder.pid}
        (self.session / "session.json").write_text(json.dumps(self.data))
        (self.session / "start-done").write_text("")  # (its start is over - sessions.START_DONE: not waited for)
        self.run = self.host.runtime / "sandbox-ai" / "runs" / RUN
        (self.run / "approvals").mkdir(parents=True)
        self.record = {"run": RUN, "agent": "codex", "backend": "podman", "workspace": str(self.host.workspace),
                       "pid": self.holder.pid, "pid_ns": os.readlink("/proc/self/ns/pid"), "session": KEY,
                       "session_dir": str(self.host.directory / "sbx"), "name": KEY, "start": KEY, "kind": "agent",
                       "pod": POD, "started": "2026-12-21T08:00:00Z"}
        (self.run / "run.json").write_text(json.dumps(self.record))
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.supervise, daemon=True)
        self.thread.start()

    def supervise(self):
        while not self.stop.is_set():
            for path in list((self.run / "approvals").glob("*.answer")) if self.run.is_dir() else []:
                done = path.with_suffix(".done")
                if not done.exists():
                    answer = json.loads(path.read_text())
                    done.write_text(json.dumps({"id": path.stem, **answer, "reason": "answered"}))
            time.sleep(0.05)

    def ask(self, ident="1766304000-4242-1"):
        (self.run / "approvals" / f"{ident}.json").write_text(json.dumps({
            "id": ident, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "timeout": 600,
            "kind": "connect", "destination": ADDRESS, "address": ADDRESS.split(":")[0], "port": 8443}))
        return ident

    def allowed_for_the_run(self):
        """The human allows the question for the run, as the app, the web and the CLI do: `approvals allow`."""
        done = self.host.run("approvals", "allow", self.ask(), "--scope", "run", timeout=120)
        assert done.returncode == 0, done.stdout + done.stderr

    def answered_in_the_folder_only(self):
        """An answer for the run that only the run folder has (approvals/ID.done): one given before answers were
        kept at once - the end paths themselves keep what the folder says."""
        ident = self.ask()
        (self.run / "approvals" / f"{ident}.done").write_text(json.dumps(
            {"id": ident, "decision": "allow", "scope": "run", "reason": "answered"}))

    def answered(self, how):
        self.allowed_for_the_run() if how == "now" else self.answered_in_the_folder_only()

    def supervisor_killed(self):
        self.holder.send_signal(signal.SIGKILL)
        self.holder.wait()

    def pod_runs_on(self):
        self.host.store.mkdir(parents=True, exist_ok=True)
        (self.host.store / "fake-pods.json").write_text(json.dumps({POD: {}}))
        self.host.env["FAKE_PODMAN_POD_LIVE"] = "1"

    def kept_for_resume(self):
        done = self.host.run("keep", KEY, "--last-run", "--json", timeout=120)
        assert done.returncode == 0, done.stderr
        return [item["id"] for item in json.loads(done.stdout)["items"] if item["offered"]]

    def close(self):
        self.stop.set()
        if self.holder.poll() is None:
            self.holder.kill()
            self.holder.wait()


@pytest.fixture
def running(tmp_path):
    made = Running(tmp_path)
    yield made
    made.close()


# --- given: kept with the session at once ------------------------------------------------------------------------

def test_an_answer_for_the_run_is_kept_with_the_session_the_moment_it_is_given(running):
    running.allowed_for_the_run()
    kept = json.loads((running.session / "released-for-run.json").read_text())
    assert [item["id"] for item in kept["items"]] == [ITEM_ID]
    assert kept["items"][0]["option"] == ["--allow-tcp", ADDRESS] and kept["items"][0]["scope"] == "run"


def test_a_machine_restart_loses_nothing_the_next_start_offers_it_again(running):
    """Reboot: the run folder (in $XDG_RUNTIME_DIR, a tmpfs) and the supervisor are gone; nothing ran at a stop."""
    running.allowed_for_the_run()
    running.supervisor_killed()
    shutil.rmtree(running.run)
    assert running.kept_for_resume() == [ITEM_ID]
    done = running.host.run("resume", KEY, "--again", timeout=600)
    assert f"web: released again for this run: address {ADDRESS} (approved for the run)" in done.stderr, \
        done.stderr[-3000:]


@pytest.mark.parametrize("how", ["now", "folder"])
def test_the_stop_of_an_orphaned_session_keeps_it(running, how):
    running.answered(how)
    running.supervisor_killed()
    running.pod_runs_on()
    done = running.host.run("stop", KEY, "--no-keep", timeout=180)
    assert done.returncode == 0 and not running.run.exists(), done.stderr[-3000:]
    assert running.kept_for_resume() == [ITEM_ID]
    done = running.host.run("resume", KEY, "--again", timeout=600)
    assert f"released again for this run: address {ADDRESS}" in done.stderr, done.stderr[-3000:]


@pytest.mark.parametrize("how", ["now", "folder"])
def test_a_run_found_ended_after_an_abnormal_end_keeps_it(running, how):
    """Launcher and pod gone (killed, the pod removed): the next command that lists runs removes its folder."""
    running.answered(how)
    running.supervisor_killed()
    assert running.host.run("list", timeout=120).returncode == 0
    assert not running.run.exists(), "found ended: its folder went"
    assert running.kept_for_resume() == [ITEM_ID]


# --- in process, on the real files -------------------------------------------------------------------------------

@pytest.fixture
def files(running, monkeypatch):
    for key, value in running.host.env.items():
        monkeypatch.setenv(key, value)
    return running


@pytest.mark.parametrize("how", ["now", "folder"])
def test_stop_all_keeps_what_an_orphaned_run_was_given(files, monkeypatch, how):
    """`stop --all` (in process: it is refused inside a sandbox, where these tests may run) stops an orphaned run
    without reading it first: what its answers released stays with the session."""
    files.answered(how)
    files.supervisor_killed()
    files.pod_runs_on()
    monkeypatch.setenv("FAKE_PODMAN_POD_LIVE", "1")
    starts = load("starts")
    assert starts.stop_all(out=lambda line: None, yes=True, inside=False, keep=False) == 0
    assert not files.run.exists()
    assert files.kept_for_resume() == [ITEM_ID]


def test_a_lost_supervisor_reaped_keeps_what_its_run_was_given(files, monkeypatch):
    """reap_supervisor (the terminal of a session whose supervisor ended while its sandbox ran on) stops the pod,
    which takes the run folder: what the run's answers released stays with the session. The answer here is in the
    run folder only (as one given before this version kept answers at once)."""
    files.answered_in_the_folder_only()
    files.supervisor_killed()
    files.pod_runs_on()
    monkeypatch.setenv("FAKE_PODMAN_POD_LIVE", "1")
    sessions = load("sessions")
    ended = types.SimpleNamespace(wait=lambda: -9, pid=files.holder.pid)
    sessions.reap_supervisor(KEY, ended, RUN, out=lambda text: None, notify=lambda title, body: None)
    assert files.kept_for_resume() == [ITEM_ID]


def test_an_abnormal_end_of_the_launcher_keeps_it_too(files):
    """keep_at_end with no exit status (an exception, a signal) or no terminal: kept, never skipped."""
    files.answered_in_the_folder_only()
    launcher = load("agent_sandbox")
    a = types.SimpleNamespace(mcp_socket_dir=None, probe=False, control_dir=str(files.run), tmux_socket_dir=None)
    launcher.keep_at_end(a, None)
    assert files.kept_for_resume() == [ITEM_ID]


def test_net_allow_keeps_each_kind_and_a_revoke_takes_it_back(files):
    net = load("net")
    args = types.SimpleNamespace(allow_tcp=["198.51.100.7:9000"], allow=["203.0.113.0/24"], nameserver=["9.9.9.9"],
                                 dns=False)
    found = net.released_now(args, ["api.example.org"], ["*.example.net"], [], [8080])
    keep = net.keep_module()
    kept = keep.note_released(files.record, found)
    assert sorted(item["id"] for item in kept) == sorted([
        "host:api.example.org", "wildcard:*.example.net", "address:198.51.100.7:9000", "network:203.0.113.0/24",
        "dns:9.9.9.9", "host-port:8080"])
    assert files.kept_for_resume() == [item["id"] for item in kept]
    assert keep.note_released(files.record, found[:1], drop=True) == kept[1:]


def test_a_question_taken_back_or_allowed_again_follows_at_once(files):
    approvals = load("approvals")
    question = {"kind": "dns", "name": "cdn.example.net"}
    approvals.keep_for_resume(files.record, question, {"scope": "run"})
    approvals.keep_for_resume(files.record, {"kind": "connect", "destination": ADDRESS}, {"scope": "run"})
    assert files.kept_for_resume() == ["host:cdn.example.net", ITEM_ID]
    approvals.keep_for_resume(files.record, question, {"scope": "run"}, drop=True)
    assert files.kept_for_resume() == [ITEM_ID]
    # A connection allowed by its name: the name is what was opened, not the address.
    approvals.keep_for_resume(files.record, {"kind": "connect", "destination": ADDRESS},
                              {"scope": "run", "name": "api.example.org"})
    assert files.kept_for_resume() == [ITEM_ID, "host:api.example.org"]


def test_a_run_without_a_session_keeps_nothing_and_never_makes_a_folder(files):
    keep = load("keep")
    item = {"kind": "host", "value": "a.example", "option": ["--allow-host", "a.example"], "source": "net allow",
            "scope": None}
    assert keep.note_released({**files.record, "start": "nosuch"}, [item]) == []
    assert not (files.session.parent / "nosuch").exists()


def test_approvals_deny_or_ask_again_takes_it_back_allow_puts_it_back(files, monkeypatch):
    """`approvals deny ID` / `ask-again ID` / `allow ID` on an answered question (the app's and the web's Allowed
    tab): what the session keeps follows the run's decision at once."""
    approvals = load("approvals")
    ident = files.ask()
    answered = {"id": ident, "decision": "allow", "scope": "run", "reason": "answered"}
    (files.run / "approvals" / f"{ident}.done").write_text(json.dumps(answered))
    approvals.keep_for_resume(files.record, {"kind": "connect", "destination": ADDRESS}, answered)
    monkeypatch.setattr(approvals.net(), "ask", lambda directory, request, **kw: {})
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    for action, kept in (("deny", []), ("allow", [ITEM_ID]), ("forget", [])):
        approvals.redecide(ident, action, runs=runs, out=lambda line: None)
        assert files.kept_for_resume() == kept, action


def test_every_way_of_answering_goes_through_the_one_that_keeps_it(files):
    """The app and the web run `sandbox-ai approvals allow`, the desktop notification calls approvals.answer: one
    function writes an answer for the supervisor, and it keeps an allow for the run (in process here)."""
    approvals = load("approvals")
    ident = files.ask()
    runs = {RUN: {**files.record, "directory": str(files.run)}}
    approvals.answer(ident, "allow", "run", runs=runs, out=lambda line: None, wait=5.0)
    assert files.kept_for_resume() == [ITEM_ID]
    source = "".join((ROOT / "sandbox" / name).read_text() for name in sorted(os.listdir(ROOT / "sandbox"))
                     if name.startswith("approvals_") and name.endswith(".py"))
    assert source.count("write_answer(") == 3, "its def, answer and close_missing (a deny): no other writer"
