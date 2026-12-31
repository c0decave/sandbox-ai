"""Performance and RAM round of 0.2.91, the long-running processes of a run besides its proxy: the launcher that
supervises a sandbox (its watches: activity, safeguards, monitor, memory, canaries, approvals, limits, spend) and what
it loads. Counts, never a clock: module executions seen through an audit hook on exec, the modules a start leaves
loaded, the size of a watch's counters after many records."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
sys.path.insert(0, str(ROOT / "tests"))

# The launcher as a session's supervisor runs it (sandbox/launcher/agent_sandbox.py, as __main__), with an audit hook
# that counts the executions of the sandbox's own files and notes the standard modules loaded, written at its exit.
TRACER = r"""
import atexit, collections, json, os, runpy, sys
if os.environ.get("FAKE_PYTHON"):  # (as live_fakes' uidshim: an ordinary user when the tests run as root)
    os.geteuid = lambda: 1000
    sys.executable = os.environ["FAKE_PYTHON"]
counts, at_run = collections.Counter(), {}
def hook(event, args):
    if event == "exec":
        name = getattr(args[0], "co_filename", "") or ""
        if os.sep + "sandbox" + os.sep in name:
            counts[os.path.basename(name)] += 1
    elif event == "subprocess.Popen" and not at_run:
        argv = [str(arg) for arg in (args[1] or ())]
        if "run" in argv and "--pod" in argv:  # (the sandbox's own container: the start is done, the watches run)
            at_run.update(execs=dict(counts), modules=sorted(sys.modules))
sys.addaudithook(hook)
out = sys.argv[1]
def done():
    with open(out, "w") as stream:
        json.dump({"execs": counts, "at_run": at_run}, stream)
atexit.register(done)
sys.argv = sys.argv[2:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


# Executions up to the sandbox's start (its `podman run --pod`), with headroom: 18, 5 and 252 before this round; 3, 1
# and 176 after it (the other loads of sessions.py are starts.py's own copies); 2, 1 and 144 with the start's RAM round
# (tests/test_perf_091_start.py: sessions.py gets the run's starts.py, keep, checkpoints and spend the run's net.py).
SESSIONS_RUNS, APPROVALS_RUNS, ALL_RUNS = 3, 2, 165


@pytest.fixture(scope="module")
def traced_start(tmp_path_factory):
    """{"execs": {file: executions}, "modules": [...]}: a start of claude through the launcher of a session's
    supervisor, its sandbox (the fake Podman's) run to its end."""
    import live_fakes
    tmp_path = tmp_path_factory.mktemp("perf091")
    host = live_fakes.Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    tracer, out = tmp_path / "tracer.py", tmp_path / "trace.json"
    tracer.write_text(TRACER)
    try:
        done = subprocess.run([sys.executable, "-I", str(tracer), str(out), str(SANDBOX / "launcher" / "agent_sandbox.py"),
                               "claude"], cwd=host.workspace, env={**host.env, "FAKE_PODMAN_RUN": "0:0"},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=240)
        assert out.exists(), done.stderr[-3000:]
        assert any(call[:1] == ["run"] and "--pod" in call for call in host.calls()), done.stderr[-3000:]
        yield json.loads(out.read_text())
    finally:
        live_fakes.end_all_hosts()


def test_a_start_runs_sessions_and_approvals_once(traced_start):
    """sessions.py (4 files) ran 18 times in one start, approvals.py 5 times and once more at every budget, limit and
    memory notification of the run: the launcher's own copy is loaded once per run now (once_per_run). The other
    loads are other modules' own copies (starts.py's)."""
    execs = traced_start["at_run"]["execs"]
    assert execs.get("sessions.py", 0) <= SESSIONS_RUNS, execs
    assert execs.get("sessions_01_records_launch_reap.py", 0) <= SESSIONS_RUNS, execs
    assert execs.get("approvals.py", 0) <= APPROVALS_RUNS, execs
    assert sum(execs.values()) <= ALL_RUNS, execs


def test_a_start_leaves_no_http_client_in_its_supervisor(traced_start):
    """quic_extras.py, looked at by every start for the HTTP/3 parts, imported urllib.request at its top: http.client,
    email and ssl stayed in each run's supervisor (about 2.6 MiB, 13 ms of the start). Only a fetch of the parts
    imports it now."""
    loaded = set(traced_start["at_run"]["modules"])
    assert not loaded & {"urllib.request", "http.client", "ssl", "email.message"}, sorted(loaded)


def test_quic_extras_imports_urllib_request_only_to_fetch():
    spec = importlib.util.spec_from_file_location("quic_extras_perf_091", SANDBOX / "quic_extras.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert "urllib" not in vars(module)  # (fetch imports it: test_quic_extras.py fetches through its opener)


def load_safeguards():
    spec = importlib.util.spec_from_file_location("safeguards_perf_091", SANDBOX / "safeguards.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def dns_record(host, hits=1):
    return {"kind": "dns-list", "time": "2026-12-30T10:00:00Z", "why": f"{host} is listed, {hits} times so far",
            "details": {"host": host, "list": "trackers", "asker": "agent", "via": "dns", "hits": hits}}


def test_dns_blocklist_counts_are_bounded():
    """An agent that asks for ever new names of a listed domain (random subdomains) grew the safeguards watch's
    count of DNS blocklist hits by a record per name for the whole run: its bound (DNS_HITS_LIMIT, which the code
    meant to keep and never did) holds now, and a name past it is still recorded at its 1st, 10th, 100th ... hit."""
    S = load_safeguards()
    watch = S.Watch("perf-run")
    total = S.DNS_HITS_LIMIT + 1500
    kept = watch.coalesce([dns_record(f"n{index}.tracker.example") for index in range(total)])
    assert len(watch.dns_hits) == S.DNS_HITS_LIMIT  # (was: one per name, 5596 here)
    assert len(kept) == total  # every first hit is recorded, counted or not
    past = "n%d.tracker.example" % (total - 1)
    assert [entry["details"]["hits"] for entry in
            watch.coalesce([dns_record(past, 5), dns_record(past, 10), dns_record(past, 11)])] == [10]
    first = "n0.tracker.example"  # a counted name goes on as before: its count reaches the run's end record
    assert watch.coalesce([dns_record(first, 7)]) == []
    final = watch.coalesce([], final=True)
    assert [entry["details"]["hits"] for entry in final if entry["details"]["host"] == first] == [7]


def test_launcher_keeps_one_sessions_and_approvals_module_per_run(monkeypatch):
    """As the program (RUN_MODULES set) the launcher hands out one instance of each; for a test or another program a
    new one at every load, as before."""
    spec = importlib.util.spec_from_file_location("agent_sandbox_perf_091", SANDBOX / "agent_sandbox.py")
    s = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(s)
    assert s.load_sessions_module() is not s.load_sessions_module()
    assert s.load_approvals_module() is not s.load_approvals_module()
    monkeypatch.setattr(s, "RUN_MODULES", {})
    sessions, approvals = s.load_sessions_module(), s.load_approvals_module()
    assert s.load_sessions_module() is sessions and s.load_approvals_module() is approvals
    assert callable(approvals.watch) and callable(sessions.watch_supervisor_log)
    assert type(sessions._launcher).__name__ == "RunningLauncher"
