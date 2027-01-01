"""Performance round p1 of 0.2.92, the command line (measured with 56 starts and a Podman that takes 50 ms an answer, 15
agent images present). Structural guards, no clock: what a command loads (an audit hook on exec), how many podman
calls are in flight at once (a stand-in run that counts them), how often a file is parsed; the faster forms are proven
equal to the forms they replace."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"

TRACER = r"""
import json, os, runpy, sys
runs = {}
def hook(event, args):
    if event == "exec" and getattr(args[0], "co_name", "") == "<module>":
        name = os.path.basename(getattr(args[0], "co_filename", "") or "")
        runs[name] = runs.get(name, 0) + 1
sys.addaudithook(hook)
sandbox = sys.argv[1]
sys.argv = ["main.py"] + sys.argv[2:]
code = 0
try:
    runpy.run_path(os.path.join(sandbox, "main.py"), run_name="__main__")
except SystemExit as exc:
    code = exc.code
sys.stderr.write("\nTRACE " + json.dumps({"runs": runs, "code": code}))
"""


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def home(tmp_path):
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SANDBOX_AI", "XDG_"))}
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        (tmp_path / sub).mkdir(mode=0o700)
        env[name] = str(tmp_path / sub)
    env["HOME"] = str(tmp_path)
    folder = tmp_path / "bin"
    folder.mkdir()
    (folder / "podman").write_text('#!/bin/sh\ncase "$*" in *json*) echo "[]";; esac\n')
    (folder / "podman").chmod(0o755)
    env["PATH"] = f"{folder}:/usr/bin:/bin"
    return env


def make_session(env, name="web-1", log="agent-sandbox: error: the model API refused the key\n"):
    """A stopped kept start NAME whose supervisor.log ends in LOG."""
    directory = Path(env["XDG_STATE_HOME"]) / "sandbox-ai" / "sessions" / name
    (directory / "home").mkdir(parents=True)
    (directory / "tmux").mkdir()
    (directory / "session.json").write_text(json.dumps({
        "agent": "claude", "options": ["--backend", "podman"], "agent_args": [], "backend": "podman",
        "workspace": "/srv/app", "cwd": "/", "created": "2026-12-01T10:00:00Z", "pod": f"agent-session-{name}",
        "run": f"run-{name}", "keep": True}))
    (directory / "supervisor.log").write_text(log)
    return directory


def trace(args, env):
    done = subprocess.run([sys.executable, "-I", "-c", TRACER, str(SANDBOX), *args], env=env, capture_output=True,
                          text=True, timeout=120, stdin=subprocess.DEVNULL, cwd=env["HOME"])
    head, _, tail = done.stderr.rpartition("\nTRACE ")
    return json.loads(tail), head, done.stdout


# -- why NAME, logs NAME --supervisor: no launcher ---------------------------------------------------------------------

@pytest.mark.parametrize("args", [["why", "web-1"], ["why", "web-1", "--json"]])
def test_why_of_a_start_loads_no_launcher(home, args):
    # (its log's last lines were made printable by the launcher's printable: 135 -> 75 ms, 33 -> 17 MiB)
    make_session(home)
    found, err, out = trace(args, home)
    assert found["code"] == 0, err
    assert "agent_sandbox.py" not in found["runs"] and "runtime.py" not in found["runs"], found["runs"]
    assert "the model API refused the key" in out


def test_logs_supervisor_of_a_start_loads_no_launcher(home):
    # (its log directory - which a stopped start's options decide, the launcher's parser and its project file - was
    # found for a row the command never shows: 160 -> 90 ms, 37 -> 22 MiB)
    make_session(home, log="line one of web-1\n")
    found, err, out = trace(["logs", "web-1", "--supervisor"], home)
    assert found["code"] == 0, err
    assert "agent_sandbox.py" not in found["runs"], found["runs"]
    assert "line one of web-1" in out


def test_the_supervisor_row_of_start_logs_is_supervisor_log():
    logs = load("logs_for_perf_092_cli", "logs.py")
    for entry in ({"kind": "session", "directory": "/nonexistent/x"}, {"kind": "mcp", "directory": "/"},
                  {"kind": "run"}, {"kind": "session"}):
        assert logs.supervisor_log(entry) in ({"path": str(Path(entry.get("directory") or "/") / "supervisor.log"),
                                               "why": "not written yet"},
                                              {"path": None, "why": "a run without a kept start writes to its "
                                               "terminal: it has no supervisor.log (a session has one)"})
    entry = {"kind": "mcp", "directory": "/nonexistent/x", "state": "stopped"}
    assert logs.start_logs(entry)["supervisor"] == logs.supervisor_log(entry)


# -- the agents' images: one reading of telemetry_guard.py, Podman asked at once ---------------------------------------

def agent_view_before(data, agent, agents):
    """images.agent_view as it was before this round (parsed for each agent): what the new one must equal."""
    import ast
    import io
    import re
    import tokenize
    try:
        text = data.decode("utf-8")
        tree = ast.parse(text)
        comments = [(token.start, token.end) for token in tokenize.generate_tokens(io.StringIO(text).readline)
                    if token.type == tokenize.COMMENT]
    except (SyntaxError, ValueError, RecursionError, tokenize.TokenError):
        return data
    lines = text.splitlines(keepends=True)

    def column(line, offset):
        return len(lines[line - 1].encode("utf-8")[:offset].decode("utf-8", "replace"))

    def span(first, last):
        return ((first.lineno, column(first.lineno, first.col_offset)),
                (last.end_lineno, column(last.end_lineno, last.end_col_offset)))

    def rows(nodes):
        return bool(nodes) and all(isinstance(node, ast.Constant) and node.value in agents for node in nodes)
    gone = list(comments)
    for node in tree.body:
        value = node.value if isinstance(node, (ast.Assign, ast.AnnAssign)) else None
        if isinstance(value, ast.Dict) and rows(value.keys):
            gone += [span(key, row) for key, row in zip(value.keys, value.values) if key.value != agent]
        elif isinstance(value, (ast.Tuple, ast.List, ast.Set)) and rows(value.elts):
            gone += [span(element, element) for element in value.elts if element.value != agent]
    for node in ast.walk(tree):
        body = getattr(node, "body", None) if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef,
                                                                ast.ClassDef)) else None
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                and isinstance(body[0].value.value, str):
            gone.append(span(body[0], body[0]))
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    kept, at = [], 0
    for (line1, column1), (line2, column2) in sorted(gone):
        first, last = starts[line1 - 1] + column1, starts[line2 - 1] + column2
        if first >= at:
            kept.append(text[at:first])
            at = last
    kept = " ".join("".join(kept + [text[at:]]).split())
    before = None
    while before != kept:
        before = kept
        kept = re.sub(r",\s*(?=[,)\]}])", "", kept)
        kept = re.sub(r"(?<=[(\[{])\s*,", "", kept)
    return kept.encode("utf-8")


ODD_FILES = [b"x = (", b"\xff\xfe", b"", b"# only a comment\n",
             'A = {"claude": 1, "codex": 2}  # c\n"""doc"""\nB = ["codex", "claude",]\nC = ("ü", "claude")\n'.encode(),
             b'def f():\n    """doc"""\n    return {"claude": "x", "codex": "y"}\nT = {"claude", "codex"}\n']


@pytest.fixture(scope="module")
def images():
    return load("images_for_perf_092_cli", "images.py")


@pytest.mark.parametrize("data", [*ODD_FILES, "telemetry_guard"])
def test_the_view_of_an_agent_is_the_one_before(images, data):
    data = (SANDBOX / "telemetry_guard.py").read_bytes() if data == "telemetry_guard" else data
    for agent in (*images.AGENTS, "nosuch"):
        assert images.agent_view(data, agent) == agent_view_before(data, agent, images.AGENTS), agent


def test_telemetry_guard_is_parsed_once_for_every_agents_build_hash(images, monkeypatch):
    import ast
    parsed = []
    real = ast.parse
    monkeypatch.setattr(ast, "parse", lambda *args, **kwargs: (parsed.append(1), real(*args, **kwargs))[1])
    images._SPANS.clear()
    hashes = [images.build_hash(agent) for agent in images.AGENTS]
    assert len(parsed) == 1 and len(set(hashes)) == len(images.AGENTS)
    assert set(images._SPANS) == {"data", "found"}  # (one file's reading kept, never one per file seen)
    images.agent_view(b"X = 1\n", "claude")
    assert images._SPANS["data"] == b"X = 1\n" and len(parsed) == 2


class InFlight:
    """A stand-in for subprocess.run that counts the calls running at once (each takes a moment)."""

    def __init__(self, answer):
        self.answer, self.lock, self.now, self.most, self.calls = answer, threading.Lock(), 0, 0, []

    def __call__(self, argv, **kwargs):
        with self.lock:
            self.now += 1
            self.most = max(self.most, self.now)
            self.calls.append(list(argv))
        try:
            time.sleep(0.02)
            return self.answer(argv, **kwargs)
        finally:
            with self.lock:
                self.now -= 1


def present(argv, **kwargs):
    name = argv[-1]
    if "zcode" in name:  # (one image not there)
        return subprocess.CompletedProcess(argv, 125, "", "Error: no such image")
    document = [{"Id": "sha256:0123456789abcdef", "Created": "2026-12-01T10:00:00Z", "Size": 1000,
                 "Config": {"Labels": {"sandbox-ai.agent-version": "1.0"}}}]
    return subprocess.CompletedProcess(argv, 0, json.dumps(document), "")


@pytest.fixture
def config(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def test_the_images_are_asked_of_podman_at_once_with_the_same_rows(images, config):
    at_once = InFlight(present)
    rows = images.images(run=at_once)
    assert at_once.most >= 2, "the images were asked one after the other"
    names = [images.image_name(target, agent) for target, agent in images.targets()]
    assert sorted(call[-1] for call in at_once.calls) == sorted(names)  # (each once, no other call)
    one_by_one = [images.image_row(target, agent, run=present) for target, agent in images.targets()]
    assert rows == one_by_one


def test_a_failing_podman_call_is_raised_by_the_listing(images, config):
    def missing(argv, **kwargs):
        raise FileNotFoundError(2, "No such file or directory", "podman")
    with pytest.raises(FileNotFoundError):
        images.images(run=missing)


@pytest.fixture
def doctor(monkeypatch):
    module = load("doctor_for_perf_092_cli", "doctor.py")
    monkeypatch.setattr(module.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(module, "sudo_podman", list)
    monkeypatch.setattr(module, "images_module", lambda: type("I", (), {"build_hash": staticmethod(lambda a: "h")}))
    return module


def labels(argv, **kwargs):
    if "zcode" in " ".join(argv):
        return subprocess.CompletedProcess(argv, 125, "", "")
    return subprocess.CompletedProcess(argv, 0, "1.0|" + ("h" if "claude" in " ".join(argv) else "other"), "")


def test_doctor_asks_for_the_agents_images_at_once_with_the_same_checks(doctor, monkeypatch):
    at_once = InFlight(labels)
    monkeypatch.setattr(doctor.subprocess, "run", at_once)
    found = doctor.image_checks()
    assert at_once.most >= 2, "the images were asked one after the other"
    assert len(at_once.calls) == len(doctor.AGENTS)
    monkeypatch.setattr(doctor.subprocess, "run", labels)
    assert found == [doctor.check_image(agent) for agent in doctor.AGENTS]


def test_doctor_skips_the_images_after_one_that_does_not_answer_as_before(doctor, monkeypatch):
    def hangs(argv, **kwargs):
        if "localhost/hermes-sandbox:latest" in argv:
            raise subprocess.TimeoutExpired(argv, 30)
        return labels(argv, **kwargs)
    monkeypatch.setattr(doctor.subprocess, "run", hangs)
    found = doctor.image_checks()
    doctor._unanswered.clear()
    one_by_one = [doctor.check_image(agent) for agent in doctor.AGENTS]
    assert found == one_by_one
    after = list(doctor.AGENTS).index("hermes")
    assert "missing" in found[after][2]
    assert all(row[2] == "Podman does not answer" for row in found[after + 1:])
    assert all(row[2] != "Podman does not answer" for row in found[:after + 1])


def test_doctor_asks_nothing_ahead_without_podman_or_an_answer(doctor, monkeypatch):
    monkeypatch.setattr(doctor.subprocess, "run", lambda *a, **k: pytest.fail("asked"))
    doctor._unanswered.add(("podman",))
    assert doctor.images_asked(doctor.AGENTS) == {}
    assert all(row[2] == "Podman does not answer" for row in doctor.image_checks())
    doctor._unanswered.clear()
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    assert doctor.images_asked(doctor.AGENTS) == {}


def test_doctor_loads_images_py_once(monkeypatch):
    module = load("doctor_for_perf_092_cli_once", "doctor.py")
    loaded = []
    real = importlib.util.spec_from_file_location

    def counting(name, path, *args, **kwargs):
        if str(path).endswith("/images.py"):
            loaded.append(name)
        return real(name, path, *args, **kwargs)
    monkeypatch.setattr(importlib.util, "spec_from_file_location", counting)
    assert module.images_module() is module.images_module()
    assert len(loaded) == 1
