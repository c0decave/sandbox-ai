"""Performance and RAM rounds of 0.2.91, the start of an agent (`sandbox-ai claude ...` until its sandbox runs, and the
launcher that stays for the run). Structural, no clock: a real start (live_fakes.py's host: Podman, tmux, npm faked)
is run with a spy on the modules it loads by path (importlib.util.spec_from_file_location) and on its imports and
spawns (an audit hook) - what each count is, is what it may be at most.

Performance round: the launcher's loaders of sessions.py, approvals.py, services.py, browser.py, cairn.py,
secret_store.py and activity.py ran their module again at every call (sessions.py 18 times a start, approvals.py 7):
once per run now (once_per_run); quic_extras.py, loaded by every start for one look at its folder, no longer imports
urllib.request (ssl, http and email: 11 ms and 2.8 MiB) - only its fetch does.

RAM round: the modules that loaded a copy of their own of a module the run has (sessions.py its starts.py and
services.py, keep.py its starts.py and net.py, checkpoints.py and spend.py their net.py, the safeguards their
activity.py, which loaded its canary.py) get the run's (run_module, run_net_module): a start held four net.py, three
sessions.py and three starts.py - 64 -> 51 MiB while the sandbox runs, with the performance round."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from live_fakes import Host, ROOT

SANDBOX = ROOT / "sandbox"

TRACER = r"""
import importlib.util, json, os, runpy, sys
loads, events = [], []
real = importlib.util.spec_from_file_location
def spy(name, location=None, *args, **kwargs):
    loads.append([str(name), os.path.basename(str(location))])
    return real(name, location, *args, **kwargs)
importlib.util.spec_from_file_location = spy
def hook(event, args):
    if event == "import" and args[0] not in sys.modules:
        events.append(["import", args[0]])
    elif event == "subprocess.Popen":
        events.append(["spawn", [str(word) for word in (args[1] or [])][:4]])
sys.addaudithook(hook)
def report():
    with open(os.environ["TRACE_OUT"], "w") as stream:
        json.dump({"loads": loads, "events": events}, stream)
import atexit
atexit.register(report)
target = os.path.join(sys.argv[1], "launcher", "agent_sandbox.py")
sys.argv = [target] + sys.argv[2:]
runpy.run_path(target, run_name="__main__")
"""


def traced_start(host, *args, env=None):
    """`sandbox-ai ARGS --no-tmux` as the launcher's own process runs it (the command line execs it so), with its sandbox
    run by the fake Podman: (CompletedProcess, {"loads": [[name, file]], "events": [[kind, what]]})."""
    tracer = host.directory / "tracer.py"
    tracer.write_text(TRACER)
    out = host.directory / "trace.json"
    python = str(host.bin / "python3") if host.shimmed else sys.executable
    result = subprocess.run([python, "-I", str(tracer), str(SANDBOX), *args, "--no-tmux"], cwd=host.workspace,
                            env={**host.env, "FAKE_PODMAN_RUN": "0:0", "TRACE_OUT": str(out), **(env or {})},
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
    return result, json.loads(out.read_text())


@pytest.fixture(scope="module")
def started(tmp_path_factory):
    host = Host(tmp_path_factory.mktemp("perf-091-start"))
    host.add_image("localhost/claude-sandbox:latest")
    result, trace = traced_start(host, "claude")
    assert result.returncode == 0, result.stderr
    assert any(call[:2] == ["run", "--rm"] and "--pod" in call for call in host.calls()), "the sandbox did not run"
    yield trace
    host.leftovers()


def loads_of(trace, file, name=None):
    return [entry for entry in trace["loads"] if entry[1] == file and (name is None or entry[0] == name)]


# --- performance round ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name, file", [("sandbox_sessions", "sessions.py"), ("sandbox_approvals", "approvals.py"),
                                        ("sandbox_services", "services.py"), ("sandbox_browser", "browser.py"),
                                        ("sandbox_cairn", "cairn.py"), ("sandbox_secret_store", "secret_store.py"),
                                        ("sandbox_activity", "activity.py")])
def test_the_launchers_helper_modules_are_loaded_once_per_run(started, name, file):
    """Before: sessions.py 18 times a start (each a run of its four parts), approvals.py 7, services.py 4,
    browser.py 4, cairn.py, secret_store.py and activity.py twice."""
    assert len(loads_of(started, file, name)) <= 1, loads_of(started, file, name)


def test_a_start_loads_far_fewer_modules_by_path(started):
    """151 loads by path before the round (sessions.py 21 in all)."""
    assert len(started["loads"]) <= 125, len(started["loads"])  # (the RAM round's own bound is lower)
    assert len(loads_of(started, "sessions.py")) <= 4


def test_the_start_imports_no_url_library_before_its_sandbox_runs(started):
    """quic_extras.py (every start looks at its folder) imported urllib.request - ssl, http.client and email with it -
    for its fetch alone."""
    events = started["events"]
    runs = [index for index, (kind, what) in enumerate(events)
            if kind == "spawn" and what[:3] == ["podman", "run", "--rm"] and "--pod" not in what]
    pod = [index for index, (kind, what) in enumerate(events) if kind == "spawn" and what[:3] == ["podman", "run", "--rm"]]
    sandbox_runs = pod[-1] if pod else len(events)
    assert runs, "no host lookup seen"
    early = {what for kind, what in events[:sandbox_runs] if kind == "import"}
    assert not early & {"urllib.request", "ssl", "http.client", "email"}, sorted(early & {"urllib.request", "ssl"})


# --- RAM round -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("file, most", [("starts.py", 1), ("net.py", 1), ("sessions.py", 2), ("services.py", 1),
                                        ("activity.py", 1), ("canary.py", 1)])
def test_a_run_holds_one_copy_of_each_helper_module(started, file, most):
    """Before the round (with the performance round's): net.py 6 loads, sessions.py 4, starts.py 3, services.py,
    activity.py and canary.py 2 - each copy kept for the run (about 0.3 to 0.8 MiB each)."""
    assert len(loads_of(started, file)) <= most, loads_of(started, file)


def test_a_run_loads_about_a_hundred_modules_by_path(started):
    assert len(started["loads"]) <= 108, len(started["loads"])  # (151 before both rounds, 119 after the first)


def test_quic_extras_loads_without_the_url_library():
    code = ("import importlib.util, sys\n"
            f"spec = importlib.util.spec_from_file_location('q', {str(SANDBOX / 'quic_extras.py')!r})\n"
            "module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)\n"
            "print(sorted(set(sys.modules) & {'urllib.request', 'ssl', 'http.client'}))")
    shown = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True).stdout
    assert shown.strip() == "[]", shown


def test_quic_fetch_without_an_opener_still_fetches_with_urlopen(tmp_path, monkeypatch):
    """The import moved into fetch: a fetch given no opener asks urllib.request.urlopen, as before."""
    import hashlib
    import io
    import urllib.request
    import zipfile
    spec = importlib.util.spec_from_file_location("quic_extras_for_perf_091", SANDBOX / "quic_extras.py")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("alpha/__init__.py", "x = 1\n")
    blob = data.getvalue()
    text = ("# recorded: 2026-12-19\n# python: cp311\nalpha 1.0 2026-11-01 any "
            f"{hashlib.sha256(blob).hexdigest()} https://files.pythonhosted.org/packages/xx/alpha-1.0-py3-none-any.whl\n")
    asked = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout=None: asked.append(url) or io.BytesIO(blob))
    found = q.fetch("x86_64", lock_text=text, root=tmp_path)
    assert asked == ["https://files.pythonhosted.org/packages/xx/alpha-1.0-py3-none-any.whl"]
    assert (found / "alpha" / "__init__.py").read_text() == "x = 1\n"
