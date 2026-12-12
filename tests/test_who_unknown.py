"""Who did it: where the activity timeline and the canary log say "unknown", they say why in plain words, and keep what
the supervisor did find (the program's command line, its parents, the denied connection's program)."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


activity = load("sandbox_activity_who_test", ROOT / "sandbox/activity.py")
canary = load("sandbox_canary_who_test", ROOT / "sandbox/canary.py")
rt = load("sandbox_runtime_who_test", ROOT / "sandbox/runtime.py")


def jsonl(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as stream:
        for record in records:
            stream.write(json.dumps(record) + "\n")


def poll(tmp_path, cls, name, records, *args):
    jsonl(tmp_path / name, records)
    source = cls(tmp_path, *args)
    return source.poll([1 << 20], 1000.0, final=True)


# -- the activity timeline ------------------------------------------------------------------------------------------

def test_a_connection_whose_process_was_not_found_keeps_the_reason(tmp_path):
    events = poll(tmp_path, activity.Connections, "connections-1-r.jsonl", [
        {"time": "2026-12-01T10:00:00Z", "event": "http", "host": "pypi.org", "method": "GET",
         "url": "https://pypi.org/simple/", "status": 200,
         "process": {"unknown": "the process ended or closed the socket before it was found"}}],
        "connections-1-r.jsonl")
    details = events[0]["details"]
    assert details["process"] == {"unknown": "the process ended or closed the socket before it was found"}


def test_a_connections_program_is_named_with_its_command_line_and_parents(tmp_path):
    events = poll(tmp_path, activity.Connections, "connections-1-r.jsonl", [
        {"time": "2026-12-01T10:00:00Z", "event": "http", "host": "pypi.org", "method": "GET",
         "url": "https://pypi.org/simple/", "status": 200,
         "process": {"pid": 41, "ns_pid": 21, "comm": "pip", "argv": ["pip", "install", "x"], "parents": ["bash"],
                     "exe": "/usr/bin/pip", "ppid": 40, "uid": 0, "start": 123, "cwd": "/work"}}],
        "connections-1-r.jsonl")
    process = events[0]["details"]["process"]
    assert process["argv"] == ["pip", "install", "x"] and process["parents"] == ["bash"] and process["ns_pid"] == 21
    assert "start" not in process and events[0]["summary"].endswith("(pip)")


def test_a_denied_destination_names_the_program_that_tried_it(tmp_path):
    events = poll(tmp_path, activity.EgressDenied, "egress-denied.jsonl", [
        {"time": "2026-12-01T10:00:00Z", "host": "evil.example", "reason": "not in allowed hosts",
         "process": {"pid": 9, "comm": "curl", "argv": ["curl", "evil.example"], "parents": ["bash"]}},
        {"time": "2026-12-01T10:00:01Z", "address": "192.0.2.9", "protocol": "tcp", "port": 22,
         "process": {"unknown": "no such socket (closed already)"}},
        {"time": "2026-12-01T10:00:02Z", "host": "old.example"}], True)
    first, second, third = events
    assert first["summary"] == "denied: lookup of evil.example (curl)"
    assert first["details"]["process"]["argv"] == ["curl", "evil.example"]
    assert first["details"]["reason"] == "not in allowed hosts"
    assert second["details"]["process"] == {"unknown": "no such socket (closed already)"}
    assert second["summary"] == "denied: tcp to 192.0.2.9:22"
    assert "process" not in third["details"]  # a record from before the supervisor looked it up: as it was


# -- the canary log ---------------------------------------------------------------------------------------------------

def watcher(tmp_path, proc=None, who=None):
    return rt.Canaries({"files": [{"id": "aws", "path": str(tmp_path / "credentials")}]}, tmp_path / "control", who)


def test_the_supervisor_says_in_plain_words_why_a_reader_is_unknown(tmp_path):
    (tmp_path / "credentials").write_text("x\n")
    proc = tmp_path / "proc"
    proc.mkdir()
    who = rt.Attribution(proc=proc)
    entry = {"id": "aws", "path": str(tmp_path / "credentials")}
    closed = watcher(tmp_path, who=who).opened_by(entry, "read")["process"]["unknown"]
    assert closed == rt.CANARY_WHY["closed"]
    # What it says: it was opened, the program was gone when looked at, and the kernel names no program.
    assert "closed the file and ended" in closed and "never which program" in closed and "cat" in closed
    renamed = watcher(tmp_path, who=who).opened_by(entry, "delete")["process"]["unknown"]
    assert renamed == rt.CANARY_WHY["renamed"] and "deleted, moved or replaced" in renamed
    assert watcher(tmp_path).opened_by(entry, "read")["process"]["unknown"] == rt.CANARY_WHY["nolookup"]
    busy = watcher(tmp_path, who=rt.Attribution(proc=proc, rate=0)).opened_by(entry, "read")["process"]["unknown"]
    assert busy == rt.CANARY_WHY["busy"] and "50" in busy


def test_the_log_says_the_same_for_events_recorded_before_the_words_changed():
    old = {"unknown": "no process held the file open when it was looked up (closed already)"}
    assert canary.process_of({"process": old}) == {"unknown": canary.WHY["closed"]}
    assert canary.process_of({"process": {"unknown": "inotify does not say who; the file's name changed, nothing "
                                                     "holds it"}}) == {"unknown": canary.WHY["renamed"]}
    assert canary.process_of({"source": "files"}) == {"unknown": canary.WHY["unrecorded"]}
    # A reason the log does not know is passed on as the supervisor wrote it.
    assert canary.process_of({"process": {"unknown": "the process ended"}}) == {"unknown": "the process ended"}
    assert canary.WHY["closed"] == rt.CANARY_WHY["closed"] and canary.WHY["renamed"] == rt.CANARY_WHY["renamed"]


def test_the_text_log_points_at_the_tool_call_that_names_the_file(tmp_path):
    entry = {"process": {"unknown": canary.WHY["closed"]},
             "tool_calls": [{"match": "names the file", "summary": "cat ~/.aws/credentials"}]}
    assert canary.unknown_hint(entry) == "the agent's tool call that names the file is listed below"
    assert canary.unknown_hint({**entry, "tool_calls": [{"match": "same time", "summary": "ls"}]}) is None
    assert canary.unknown_hint({"process": {"pid": 1, "comm": "cat"}, "tool_calls": entry["tool_calls"]}) is None


def test_the_text_log_says_why_and_where_to_look(monkeypatch):
    log = {"run": "r-1", "agent": "codex", "status": "ended", "started": "2026-12-01T10:00:00Z", "activity": True,
           "events": [{"time": "2026-12-01T10:00:05Z", "event": "read", "canary": "aws",
                       "path": "/root/.aws/credentials", "action": "report",
                       "process": {"unknown": canary.WHY["closed"]},
                       "tool_calls": [{"match": "names the file", "summary": "cat ~/.aws/credentials", "id": "t2",
                                       "time": "2026-12-01T10:00:04Z"}]}]}
    monkeypatch.setattr(canary, "resolve_run", lambda run: run)
    monkeypatch.setattr(canary, "log_entries", lambda run, *a, **k: log)
    out = []
    assert canary.show_log("r-1", out.append) == 0
    text = "\n".join(out)
    assert "process: unknown (the program had already closed the file and ended" in text
    assert "(the agent's tool call that names the file is listed below)" in text
    assert "tool call (names the file): cat ~/.aws/credentials" in text
