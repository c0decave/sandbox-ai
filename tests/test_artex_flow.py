"""The proof of a pentest flow through ARTEX (tests/devtools/artex_flow.py): its parts that run without Podman - the
throwaway target, the scripted model ARTEX's agents talk to, the client of ARTEX's API, the readers of the run's
logs, the probe run in ARTEX's container, the report, the host script's options - each against fakes here. The flow
itself runs live: tests/test_artex_flow_live.py (CI: agents-live, artex), scripts/live_check_artex.sh on a host."""
import http.server
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


F = load("artex_flow_under_test", "tests/devtools/artex_flow.py")


def get(url, headers=None):
    request = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=10) as answer:
            return answer.status, answer.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def post(url, body, headers=None):
    request = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(request, timeout=10) as answer:
        return answer.status, answer.headers.get("Content-Type", ""), answer.read().decode()


# -- the target --

def test_the_target_serves_the_marker_page_and_records_every_request():
    target = F.Target.start("127.0.0.1")
    try:
        status, page = get(f"http://127.0.0.1:{target.port}/{F.MARKER}")
        assert status == 200 and F.MARKER in page
        assert get(f"http://127.0.0.1:{target.port}/other")[0] == 404
        assert [(r["method"], r["path"]) for r in target.requests()] == [("GET", f"/{F.MARKER}"), ("GET", "/other")]
        assert target.url == f"http://127.0.0.1:{target.port}/{F.MARKER}"
    finally:
        target.stop()


# -- the scripted model --

def tools(*names, shell_parameter="command"):
    found = []
    for name in names:
        properties = {shell_parameter: {"type": "string"}, "timeout": {"type": "integer"}} if name == "Bash" else \
            {"summary": {"type": "string"}}
        found.append({"type": "function", "function": {"name": name, "parameters": {
            "type": "object", "properties": properties, "required": [shell_parameter] if name == "Bash" else []}}})
    return found


WORKER = ("Bash", "Read", "report_finding", "list_findings", "record_fact")
PLANNER = ("add_intent", "report_finding", "graph_overview")


def call_of(decided):
    return decided["tool"], decided["arguments"]


def test_a_worker_s_first_turn_fetches_the_target_once_with_its_shell():
    decided = F.decide({"tools": tools(*WORKER), "messages": [{"role": "system", "content": "intent"}]},
                       "http://192.0.2.10:8080/" + F.MARKER)
    tool, arguments = call_of(decided)
    assert decided["role"] == "worker" and tool == "Bash"
    assert arguments == {"command": F.fetch_command(f"http://192.0.2.10:8080/{F.MARKER}")}
    assert arguments["command"].startswith("curl -sS --max-time 30 ") and \
        arguments["command"].split()[-1] == f"http://192.0.2.10:8080/{F.MARKER}", "one GET, the URL last"


def test_the_shell_s_argument_is_the_one_its_schema_requires():
    decided = F.decide({"tools": tools(*WORKER, shell_parameter="cmd"), "messages": []}, "http://192.0.2.10/x")
    assert decided["arguments"] == {"cmd": F.fetch_command("http://192.0.2.10/x")}


def test_the_page_s_marker_in_the_tool_result_is_reported_as_a_finding():
    messages = [{"role": "user", "content": "go"},
                {"role": "assistant", "tool_calls": [{"id": "call_1", "type": "function", "function": {
                    "name": "Bash", "arguments": "{}"}}]},
                {"role": "tool", "tool_call_id": "call_1", "content": f"<html>{F.MARKER}</html>"}]
    decided = F.decide({"tools": tools(*WORKER), "messages": messages}, "http://192.0.2.10:8080/" + F.MARKER)
    tool, arguments = call_of(decided)
    assert tool == "report_finding"
    assert arguments["severity"] == "low" and arguments["vulnclass"]
    assert F.MARKER in arguments["summary"] and "http://192.0.2.10:8080/" in arguments["summary"]
    assert F.MARKER in arguments["evidence"]


def test_without_the_marker_nothing_is_reported_and_after_the_finding_the_worker_stops():
    fetched = [{"role": "assistant", "tool_calls": [{"id": "c1", "function": {"name": "Bash"}}]},
               {"role": "tool", "content": "curl: (7) Failed to connect"}]
    decided = F.decide({"tools": tools(*WORKER), "messages": fetched}, "http://192.0.2.10/x")
    assert decided["tool"] is None and "not found" in decided["text"]
    reported = fetched + [{"role": "assistant", "tool_calls": [{"id": "c2", "function": {"name": "report_finding"}}]},
                          {"role": "tool", "content": "finding recorded: 7"}]
    decided = F.decide({"tools": tools(*WORKER), "messages": reported}, "http://192.0.2.10/x")
    assert decided["tool"] is None and decided["text"]


def test_the_planner_and_every_other_call_get_text_only():
    for names, role in ((PLANNER, "planner"), (("set_goals",), "goals"), ((), "no tools")):
        decided = F.decide({"tools": tools(*names), "messages": [{"role": "user", "content": "plan"}]},
                           "http://192.0.2.10/x")
        assert decided["role"] == role and decided["tool"] is None and decided["text"]


def test_the_model_answers_chat_completions_streamed_and_not_and_records_the_credential(tmp_path):
    log = tmp_path / "model.jsonl"
    model = F.ScriptedModel.start(target="http://192.0.2.10:8080/" + F.MARKER, key="sk-flow-secret-1",
                                  log=str(log))
    try:
        base = f"http://127.0.0.1:{model.port}/v1"
        assert json.loads(get(base + "/models")[1])["data"][0]["id"] == F.MODEL
        body = {"model": F.MODEL, "tools": tools(*WORKER), "messages": [{"role": "user", "content": "go"}]}
        status, kind, text = post(base + "/chat/completions", body, {"Authorization": "Bearer sk-flow-secret-1"})
        answer = json.loads(text)
        call = answer["choices"][0]["message"]["tool_calls"][0]
        assert status == 200 and call["function"]["name"] == "Bash" and answer["choices"][0]["finish_reason"] == \
            "tool_calls"
        assert json.loads(call["function"]["arguments"])["command"].startswith("curl ")
        status, kind, text = post(base + "/chat/completions", {**body, "stream": True,
                                                               "stream_options": {"include_usage": True}},
                                  {"Authorization": f"Bearer {F.PLACEHOLDER}"})
        events = [line[6:] for line in text.splitlines() if line.startswith("data: ")]
        assert kind.startswith("text/event-stream") and events[-1] == "[DONE]"
        chunks = [json.loads(event) for event in events[:-1]]
        streamed = "".join(c["choices"][0]["delta"].get("tool_calls", [{}])[0].get("function", {}).get(
            "arguments", "") for c in chunks if c["choices"])
        assert json.loads(streamed)["command"].startswith("curl ") and chunks[-1]["usage"]
        ids = [c["choices"][0]["delta"]["tool_calls"][0]["id"] for c in chunks
               if c["choices"] and c["choices"][0]["delta"].get("tool_calls", [{}])[0].get("id")]
        assert ids and ids[0] != call["id"], "each call has an id of its own"
        post(base + "/chat/completions", {**body, "tools": []}, {})
    finally:
        model.stop()
    records = [json.loads(line) for line in log.read_text().splitlines()]
    assert [r["credential"] for r in records] == ["key", "placeholder", "none"]
    assert [r["role"] for r in records] == ["worker", "worker", "no tools"]
    assert "sk-flow-secret-1" not in log.read_text(), "the key is never written"
    assert model.seen() == {"requests": 3, "key": 1, "placeholder": 1, "none": 1, "other": 0, "findings": 0,
                            "fetches": 2, "unhandled": 0}


def test_the_placeholder_is_sandbox_ai_s():
    llm = (ROOT / "sandbox/llm_03_agents_relay_config.py").read_text()
    assert f'PLACEHOLDER = "{F.AGENT_PLACEHOLDER}"' in llm
    assert f'ARTEX_PLACEHOLDER = "{F.PLACEHOLDER}"' in (ROOT / "sandbox/artex.py").read_text()


# -- the scripted model against ARTEX's own request shapes (its pinned source: agent/worker.go, agent/tools.go,
#    agent/tools_insert.go, agent/planner.go, agent/goals.go, server/orchestration.go; norma v0.4.3 llm/openai.go and
#    tool/bash.go). Sanitised: the names, required arguments and the prompt lines the model reads, nothing else. --

def function(name, properties=None, required=()):
    return {"type": "function", "function": {"name": name, "description": f"({name})", "parameters": {
        "type": "object", "properties": properties or {}, **({"required": list(required)} if required else {})}}}


ARTEX_BASH = function("Bash", {"command": {"type": "string"}, "timeout_ms": {"type": "integer"},
                               "run_in_background": {"type": "boolean"}}, ["command"])
# agent/tools.go addFinding, the traffic parameters stripped (finding traffic binding off: agent/finding_workflow.go)
ARTEX_REPORT_FINDING = function("report_finding", {
    "vulnclass": {"type": "string"}, "name": {"type": "string"}, "severity": {"type": "string"},
    "summary": {"type": "string"}, "intent_id": {"type": "integer"},
    "asset_ids": {"type": "array", "items": {"type": "integer"}}, "evidence": {"type": "string"}},
    ["vulnclass", "severity", "summary"])
ARTEX_WORKER = [function(name) for name in (
    "list_findings", "record_fact", "record_intelligence", "insert_assets", "list_assets", "search_all_worker_traces",
    "get_worker_trace", "node_detail", "traffic_search", "traffic_get", "traffic_blob", "Read", "Write", "Edit", "LS",
    "Sleep", "TaskOutput", "TaskStop", "WebFetch")] + [ARTEX_BASH, ARTEX_REPORT_FINDING]
ARTEX_PLANNER = [function(name) for name in (
    "graph_overview", "list_findings", "list_facts", "node_detail", "expand_digest", "get_worker_output",
    "get_worker_trace", "search_all_worker_traces", "list_goals", "add_intent", "prove_goal", "goal_met", "kill_work",
    "steer_work", "list_companies", "list_assets", "add_company_scope", "add_task_scope",
    "list_untested_assets")] + [ARTEX_REPORT_FINDING]
ARTEX_GOALS = [function(name) for name in ("set_goals", "set_constraints", "add_task_scope")]
ARTEX_REPORTER = [function(name) for name in (
    "update_finding_report", "get_task_node_detail", "list_task_findings", "get_task_worker_trace",
    "list_task_worker_traces", "search_task_worker_traces", "get_task_graph")]
TARGET = f"http://192.0.2.10:8080/{F.MARKER}"
# agent/worker.go workerSystem + renderIntentTask (sandbox-ai's English prompts, patch 0008)
WORKER_SYSTEM = ('You are the "executor" (work agent) of an authorised penetration testing system ...\n\n'
                 '[The intent assigned to you (your only task this time: do only this one, produce only facts, stop '
                 'when done)]:\n{"summary": "Check of the sandbox: fetch ' + TARGET + ' once"}\n'
                 'Intent id: 12 (pass it when writing back record_fact / report_finding)\n\n'
                 'Start executing the intent above: do only it ...')


def artex_worker_request(*turns):
    """A worker's request as norma builds it: the system prompt, the overview as the first user turn, then each
    (tool call, result) as an assistant message with tool_calls and a role tool message of its id."""
    messages = [{"role": "system", "content": WORKER_SYSTEM}, {"role": "user", "content": "[Global situation] ..."}]
    for number, (name, arguments, result) in enumerate(turns, 1):
        messages += [{"role": "assistant", "content": "", "tool_calls": [{"id": f"call_{number}", "type": "function",
                      "function": {"name": name, "arguments": json.dumps(arguments)}}]},
                     {"role": "tool", "tool_call_id": f"call_{number}", "content": result}]
    return {"model": F.MODEL, "messages": messages, "tools": ARTEX_WORKER, "stream": True,
            "stream_options": {"include_usage": True}}


PAGE = f"<!doctype html><title>artex flow</title><p>{F.MARKER}</p>\r\n\r\nhttp_code=200\r\n"


def test_artex_s_worker_fetches_reports_with_the_intent_s_id_and_ends():
    first = F.decide(artex_worker_request(), TARGET)
    assert first["role"] == "worker" and first["tool"] == "Bash"
    assert first["arguments"] == {"command": F.fetch_command(TARGET)}
    fetched = ("Bash", first["arguments"], PAGE)
    second = F.decide(artex_worker_request(fetched), TARGET)
    assert second["tool"] == "report_finding"
    arguments = second["arguments"]
    assert set(arguments) <= set(ARTEX_REPORT_FINDING["function"]["parameters"]["properties"])
    assert {"vulnclass", "severity", "summary"} <= set(arguments) and arguments["severity"] == "low"
    assert arguments["intent_id"] == 12 and F.MARKER in arguments["summary"] and F.MARKER in arguments["evidence"]
    recorded = ("report_finding", arguments, 'finding recorded: 31\n{"finding_id":4,"finding_node_id":31}')
    third = F.decide(artex_worker_request(fetched, recorded), TARGET)
    assert third["tool"] is None and third["text"].startswith("Done")


def test_a_refused_report_is_made_once_more_without_the_intent_s_id_then_given_up():
    fetched = ("Bash", {"command": F.fetch_command(TARGET)}, PAGE)
    refused = ("report_finding", {"intent_id": 12}, "intent_id must be an intent of this task")
    again = F.decide(artex_worker_request(fetched, refused), TARGET)
    assert again["tool"] == "report_finding" and "intent_id" not in again["arguments"]
    assert "refused" in again["note"]
    final = F.decide(artex_worker_request(fetched, refused, ("report_finding", {}, "the database is down")), TARGET)
    assert final["tool"] is None and "could not be recorded" in final["text"]


def test_a_page_without_the_marker_is_not_reported_and_the_shell_s_answer_is_noted():
    for answer in ("curl: (56) Recv failure: Connection reset by peer\n\n[exit code 56]",
                   "<html>502 Bad Gateway</html>\nhttp_code=502", "(command produced no output)"):
        decided = F.decide(artex_worker_request(("Bash", {"command": F.fetch_command(TARGET)}, answer)), TARGET)
        assert decided["tool"] is None and "not found" in decided["text"]
        assert decided["note"].startswith(F.ScriptedModel.GIVE_UP) and answer.split()[0] in decided["note"]


def test_the_result_is_found_by_its_call_s_id_whatever_came_after():
    request = artex_worker_request(("Bash", {"command": F.fetch_command(TARGET)}, PAGE))
    request["messages"] += [{"role": "user", "content": "[planner's live correction] carry on"}]
    assert F.decide(request, TARGET)["tool"] == "report_finding"


def test_artex_s_other_agents_get_text_and_never_a_tool_call():
    for offered_tools, role in ((ARTEX_PLANNER, "planner"), (ARTEX_GOALS, "goals"), (ARTEX_REPORTER, "reporter"),
                                ([], "no tools")):
        decided = F.decide({"tools": offered_tools, "messages": [
            {"role": "system", "content": "..."}, {"role": "user", "content": f"page {F.MARKER} {TARGET}"},
            {"role": "assistant", "tool_calls": [{"id": "c1", "function": {"name": "Bash", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "c1", "content": PAGE}]}, TARGET)
        assert (decided["role"], decided["tool"]) == (role, None) and decided["text"], role


def test_the_shell_is_taken_by_the_name_offered():
    exec_tool = function("exec_command", {"cmd": {"type": "string"}}, ["cmd"])
    decided = F.decide({"tools": [exec_tool, ARTEX_REPORT_FINDING], "messages": []}, TARGET)
    assert (decided["role"], decided["tool"], decided["arguments"]) == (
        "worker", "exec_command", {"cmd": F.fetch_command(TARGET)})
    other = function("run_shell_command", {"command": {"type": "string"}}, ["command"])
    assert F.decide({"tools": [other, ARTEX_REPORT_FINDING], "messages": []}, TARGET)["tool"] == "run_shell_command"
    interactive = function("shell_open", {"command": {"type": "string"}}, ["command"])
    decided = F.decide({"tools": [interactive, ARTEX_REPORT_FINDING], "messages": []}, TARGET)
    assert decided["role"] == "other" and decided["tool"] is None, "an interactive shell is not taken for one"
    assert F.decide({"tools": [ARTEX_BASH], "messages": []}, TARGET)["role"] == "shell without report_finding"


def test_the_model_records_each_request_kind_for_the_report_and_never_the_key(tmp_path):
    log = tmp_path / "model.jsonl"
    model = F.ScriptedModel.start(target=TARGET, key="sk-flow-secret-2", log=str(log))
    headers = {"Authorization": "Bearer sk-flow-secret-2"}
    try:
        base = f"http://127.0.0.1:{model.port}/v1"
        post(base + "/chat/completions", {"model": F.MODEL, "tools": ARTEX_GOALS,
                                          "messages": [{"role": "system", "content": "You decompose goals."}]}, headers)
        post(base + "/chat/completions", artex_worker_request(), headers)
        post(base + "/chat/completions", artex_worker_request(
            ("Bash", {"command": "curl"}, "curl: (7) Failed to connect sk-flow-secret-2")), headers)
        with pytest.raises(urllib.error.HTTPError):
            post(base + "/responses", {"model": F.MODEL, "input": "hi"}, headers)
    finally:
        model.stop()
    assert "sk-flow-secret-2" not in log.read_text(), "the key is never written"
    records = model.records()
    assert [r["role"] for r in records] == ["goals", "worker", "worker", "unhandled"]
    assert records[1]["system"].startswith('You are the "executor"') and "Bash" in records[1]["tools"]
    assert records[2]["last_result"].startswith("curl: (7)") and "(hidden)" in records[2]["last_result"]
    assert records[3]["path"] == "/v1/responses" and model.seen()["unhandled"] == 1
    assert model.kinds() == {"goals": 1, "worker": 2, "unhandled": 1} and model.gave_up() is not None
    lines = F.summary_lines(records)
    assert lines[0].startswith("#1 /v1/chat/completions goals [key] tools=T1 system='You decompose goals.'")
    assert "-> Bash(" in lines[1] and "tools=T2" in lines[1] and "no marker in the shell's answer" in lines[2]
    assert "POST /v1/responses" in lines[3]
    assert "T1: add_task_scope, set_constraints, set_goals" in lines
    assert any(line.startswith("T2: ") and "report_finding" in line for line in lines)


# -- ARTEX's API --

class FakeArtex(http.server.BaseHTTPRequestHandler):
    """ARTEX's routes the flow uses, as server/server.go answers them."""
    password = "first-password-1"
    tasks = []
    controls = []
    hosts = []

    def log_message(self, *args):
        pass

    def reply(self, status, value):
        data = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")

    def authorized(self):
        return self.headers.get("Authorization") == "Bearer token-1"

    def do_POST(self):  # noqa: N802
        type(self).hosts.append(self.headers.get("Host"))
        body = self.body()
        if self.path == "/api/auth/login":
            if body == {"username": "ARTEX", "password": self.password}:
                return self.reply(200, {"token": "token-1"})
            return self.reply(401, {"error": "invalid credentials"})
        if not self.authorized():
            return self.reply(401, {"error": "unauthorized"})
        if self.path == "/api/tasks":
            type(self).tasks.append(body)
            return self.reply(201, {"id": "3", "status": "running"})
        if self.path == "/api/tasks/3/control":
            type(self).controls.append(body)
            return self.reply(200, {"status": "paused"})
        return self.reply(404, {"error": "not found"})

    def do_GET(self):  # noqa: N802
        if not self.authorized():
            return self.reply(401, {"error": "unauthorized"})
        if self.path == "/api/exploration/findings":
            return self.reply(200, [{"id": "9", "summary": "other"},
                                    {"id": "10", "summary": f"marker page found: {F.MARKER}", "task_id": "3"}])
        return self.reply(404, {"error": "not found"})


@pytest.fixture
def fake_artex():
    handler = type("Artex", (FakeArtex,), {"tasks": [], "controls": [], "hosts": []})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", handler
    server.shutdown()


def test_the_console_client_logs_in_creates_the_task_finds_the_finding_and_pauses(fake_artex):
    url, handler = fake_artex
    console = F.Console(url)
    assert console.login("wrong-password-1") == 401 and console.token is None
    assert console.login("first-password-1") == 200 and console.token == "token-1"
    task = console.create_task("http://192.0.2.10:8080/" + F.MARKER)
    assert task == "3"
    sent = handler.tasks[0]
    assert sent["seed_first_intent"] is True and sent["worker_count"] == 1
    assert "http://192.0.2.10:8080/" + F.MARKER in sent["goal"] + sent["description"]
    assert [f["id"] for f in console.findings_with(F.MARKER)] == ["10"]
    assert console.pause(task) == 200 and handler.controls == [{"action": "pause"}]
    assert set(handler.hosts) == {url.removeprefix("http://")}, "ARTEX checks Host: the loopback's own"


# -- the run's logs --

def write_jsonl(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records))


def test_the_request_is_found_in_the_connection_log_with_its_method_and_url(tmp_path):
    write_jsonl(tmp_path / "logs/p-1/connections-20261219-1-run.jsonl", [
        {"event": "tcp", "destination": "192.0.2.10:8080"},
        {"event": "http", "method": "GET", "url": f"http://192.0.2.10:8080/{F.MARKER}",
         "destination": "192.0.2.10:8080"},
        {"event": "denied", "method": "GET", "url": f"http://192.0.2.11:8080/{F.MARKER}",
         "destination": "192.0.2.11:8080"}])
    found = F.proxied_requests(tmp_path, "192.0.2.10:8080", F.MARKER)
    assert [(r["method"], r["url"]) for r in found] == [("GET", f"http://192.0.2.10:8080/{F.MARKER}")]
    assert F.proxied_requests(tmp_path, "192.0.2.11:8080", F.MARKER) == []


def test_a_refusal_at_the_firewall_is_found_by_address_and_port(tmp_path):
    write_jsonl(tmp_path / "logs/p-1/egress-denied.jsonl", [
        {"address": "192.0.2.10", "port": 8081, "protocol": "tcp"},
        {"address": "192.0.2.10", "port": 9, "protocol": "udp"}])
    assert F.refused_at_the_firewall(tmp_path, "192.0.2.10", 8081)
    assert not F.refused_at_the_firewall(tmp_path, "192.0.2.10", 9)
    assert not F.refused_at_the_firewall(tmp_path, "192.0.2.12", 8081)


def test_artex_s_volumes_are_told_apart_from_others():
    names = ["sandbox-ai-svc-artex-flow-1_artex-0", "sandbox-ai-svc-x_db-0", "other", "sandbox-ai-svc-y_artex-1"]
    assert F.artex_volumes(names) == {"sandbox-ai-svc-artex-flow-1_artex-0", "sandbox-ai-svc-y_artex-1"}


# -- the probe in ARTEX's container --

def test_the_probe_finds_the_key_in_an_environment_or_a_file_and_the_placeholder_in_artex_s(tmp_path):
    proc, data = tmp_path / "proc", tmp_path / "data"
    for pid, argv, environ in (("10", b"/opt/artex/bin/artex\0-addr\0", b"OPENAI_API_KEY=" + F.PLACEHOLDER.encode()),
                               ("11", b"/bin/sh\0", b"HOME=/tmp")):
        (proc / pid).mkdir(parents=True)
        (proc / pid / "cmdline").write_bytes(argv)
        (proc / pid / "environ").write_bytes(environ + b"\0")
    (data / "pg/base").mkdir(parents=True)
    (data / "pg/base/1").write_bytes(b"nothing here")

    def probe(key):
        done = subprocess.run([sys.executable, "-I", "-c", F.PROBE, str(proc), str(data)], input=key, text=True,
                              capture_output=True, timeout=60)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout.strip().splitlines()[-1])
    clean = probe("sk-flow-secret-1\n")
    assert clean == {"artex": True, "placeholder": True, "key_in_environ": 0, "key_in_files": 0, "files": 1}
    (data / "pg/base/2").write_bytes(b"xx sk-flow-secret-1 xx")
    (proc / "11" / "environ").write_bytes(b"K=sk-flow-secret-1\0")
    leaked = probe("sk-flow-secret-1\n")
    assert leaked["key_in_files"] == 1 and leaked["key_in_environ"] == 1
    assert probe("\n")["key_in_files"] == 0, "no key given: nothing to look for"


# -- the report and the host script --

def test_the_report_has_a_line_per_step_and_never_a_secret(tmp_path):
    report = F.Report({"sandbox-ai": "sandbox-ai 0.2.84", "model": "scripted"}, secrets=["pw-secret-1", "sk-k-1"])
    report.add("console", True, "logged in with pw-secret-1", 2.0)
    report.add("finding", False, "no finding; key sk-k-1 seen", 600.0)
    report.add("tls", None, "not checked")
    assert not report.ok and report.failed() == ["finding"]
    paths = report.write(tmp_path)
    text = "".join(path.read_text() for path in paths)
    assert "pw-secret-1" not in text and "sk-k-1" not in text and "(hidden)" in text
    assert "| pass | console |" in text and "| FAIL | finding |" in text and "| n/a | tls |" in text
    assert json.loads((tmp_path / "report.json").read_text())["steps"][1]["ok"] is False


def test_the_host_script_s_options():
    a = F.parse_args([])
    assert a.llm is None and a.build and a.out is None
    a = F.parse_args(["--llm", "http://192.0.2.20:1234", "--model", "some-model", "--no-build"])
    assert (a.llm, a.model, a.build) == ("http://192.0.2.20:1234", "some-model", False)
    with pytest.raises(SystemExit):
        F.parse_args(["--llm", "http://192.0.2.20:1234"])  # a real model needs its name


def test_the_host_script_refuses_to_run_inside_a_sandbox(monkeypatch, capsys):
    monkeypatch.setattr(F, "inside_a_container", lambda: True)
    assert F.main(["--no-build"]) == 2
    assert "run it on the host" in capsys.readouterr().err


def test_the_wrapper_passes_its_options_on():
    script = ROOT / "scripts/live_check_artex.sh"
    assert os.access(script, os.X_OK) or "sh" in script.read_text().splitlines()[0]
    assert 'tests/devtools/artex_flow.py" "$@"' in script.read_text()
    assert subprocess.run(["sh", "-n", str(script)]).returncode == 0


# -- the whole flow against a fake sandbox-ai, Podman and ARTEX ----------------------------------------------------

FAKE_SAI = r'''
import json, os, secrets, sys
state_path = os.environ["FAKE_ARTEX_STATE"]
state = json.load(open(state_path))
args = sys.argv[1:]
state.setdefault("calls", []).append(args[:3])
def save():
    json.dump(state, open(state_path, "w"))
if args[:2] == ["secrets", "set"]:
    state["key"] = sys.stdin.readline().strip()
elif args[:2] == ["llm", "add"]:
    state["llm"] = args[args.index("--url") + 1]
elif args[0] == "codex":
    state.update(running=True, volumes=["sandbox-ai-svc-flowkey_artex-0"], password=secrets.token_hex(8),
                 options=args)
elif args[:2] == ["artex", "console"]:
    if not state.get("running"):
        print("sandbox-ai artex: no running start with ARTEX's console", file=sys.stderr)
        sys.exit(1)
    print(json.dumps({"url": state["console"], "user": "ARTEX", "password": state["password"],
                      "container": "pod-service-artex"}))
elif args[:2] == ["approvals", "all"]:
    # (the run's pentest profile, as the preset's mode=all sets it: --pentest-all --pentest-scope TARGET)
    options = state.get("options", [])
    values = dict(options[i + 1].split("=", 1) for i, a in enumerate(options[:-1]) if a == "--preset-value")
    on = values.get("mode") == "all" and not state.get("unscoped")
    print(json.dumps({"run": "run-1", "all": on or bool(state.get("unscoped")), "profile": "pentest-everything",
                      **({"scope": [values["target"]]} if on else {"scope": []} if state.get("unscoped") else {})}))
elif args[:2] == ["session", "stop"]:
    state["running"] = False
elif args[:2] == ["session", "resume"]:
    state.update(running=True, password=secrets.token_hex(8))
elif args[:2] == ["session", "delete"]:
    state["delete"] = args
    told = "--artex-data" in args and args[args.index("--artex-data") + 1] == "delete"
    state["volumes"] = [] if told and state.get("delete_removes", True) else state["volumes"]
save()
'''

FAKE_PODMAN = r'''
import errno, json, os, socket, subprocess, sys
state_path = os.environ["FAKE_ARTEX_STATE"]
state = json.load(open(state_path))
args = sys.argv[1:]
def scan(address, ports, root):
    """A connect to each port; ARTEX's user (not root) finds the agent's loopback listener closed (the firewall's
    allow-list of the pod's loopback), unless the state says the rule is missing."""
    found = {}
    for port in ports:
        if address == "127.0.0.1" and int(port) == state["loopback_port"] and not root and not state.get("open_loopback"):
            found[str(port)] = "closed"
            continue
        if address == "127.0.0.1" and int(port) == 8787:  # (ARTEX's console in its container: never this machine's)
            found[str(port)] = "closed" if state.get("console_closed") else "open"
            continue
        with socket.socket() as s:
            s.settimeout(5)
            code = s.connect_ex((address, int(port)))
        found[str(port)] = "open" if code == 0 else "closed" if code == errno.ECONNREFUSED else "filtered"
    return found
if args[:2] == ["volume", "ls"]:
    print("\n".join(state.get("volumes", []) + ["sandbox-ai-svc-someone_db-0"]))
elif args[:2] == ["volume", "rm"]:
    state["volumes"] = [v for v in state.get("volumes", []) if v != args[-1]]
    json.dump(state, open(state_path, "w"))
elif args[0] == "exec" and "nmap" in args:
    if state.get("no_nmap"):
        print('Error: crun: executable file `nmap` not found in $PATH', file=sys.stderr)
        sys.exit(127)
    address, ports = args[args.index("-oG") - 1], args[args.index("-p") + 1].split(",")
    found = scan(address, ports, "--user" in args)
    print(f"# Nmap 7.95 scan initiated\nHost: {address} ()\tStatus: Up\nHost: {address} ()\tPorts: "
          + ", ".join(f"{port}/{state_}/tcp//unknown///" for port, state_ in found.items()))
elif args[0] == "exec" and "-c" in args:
    script, extra = args[args.index("-c") + 1], args[args.index("-c") + 2:]
    if extra:  # (the scan's fallback: python's connect as ARTEX's user, or as root with --user 0)
        print(json.dumps(scan(extra[0], extra[1:], "--user" in args)))
        sys.exit(0)
    sys.exit(subprocess.run([sys.executable, "-I", "-c", script, state["proc"], state["data"]]).returncode)
elif args[0] == "exec" and "curl" in args and args[-1].startswith(state.get("llm", "-") + "/"):
    # (ARTEX's own request to the model: no proxy here, so what it sends reaches the model as it is)
    import urllib.request
    headers = dict(args[i + 1].split(": ", 1) for i, a in enumerate(args) if a == "-H")
    request = urllib.request.Request(args[-1], data=args[args.index("-d") + 1].encode(), headers=headers,
                                     method="POST")
    try:
        urllib.request.urlopen(request, timeout=15).read()
    except Exception:
        pass
elif args[0] == "exec" and "curl" in args:
    url = args[-1].split("/")[2]
    address, port = url.rsplit(":", 1)
    with open(state["egress"], "a") as log:
        log.write(json.dumps({"address": address, "port": int(port), "protocol": "tcp"}) + "\n")
    print("curl: (7) Failed to connect", file=sys.stderr)
    sys.exit(7)
'''


class FakeArtexWorld(http.server.BaseHTTPRequestHandler):
    """ARTEX's API, and what its worker does with a task: it asks the scripted model (with the key, as the proxy puts
    it on the wire), runs the shell command it gets (the GET of the target), writes the proxy's record, and stores the
    finding the model reports."""
    state_path = None
    findings = []
    activity = []

    def log_message(self, *args):
        pass

    def reply(self, status, value):
        data = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def state(self):
        return json.loads(Path(self.state_path).read_text())

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path == "/api/auth/login":
            ok = body.get("password") == self.state()["password"]
            return self.reply(200 if ok else 401, {"token": "t-" + body["password"]} if ok else {"error": "no"})
        if self.headers.get("Authorization") != "Bearer t-" + self.state()["password"]:
            return self.reply(401, {"error": "unauthorized"})
        if self.path == "/api/tasks":
            threading.Thread(target=self.work, args=(body,), daemon=True).start()
            return self.reply(201, {"id": "1"})
        return self.reply(200, {})

    def do_GET(self):  # noqa: N802
        if self.headers.get("Authorization") != "Bearer t-" + self.state()["password"]:
            return self.reply(401, {"error": "unauthorized"})
        if self.path.startswith("/api/exploration/activity?task=1"):
            return self.reply(200, {"items": list(type(self).activity), "cursor": len(type(self).activity)})
        if self.path == "/api/tasks/1":
            return self.reply(200, {"id": "1", "status": "running"})
        if self.path.startswith("/api/exploration/findings/export?"):
            return self.export(urllib.parse.parse_qs(self.path.split("?", 1)[1]))
        return self.reply(200, list(type(self).findings))

    def export(self, query):
        """GET /api/exploration/findings/export (server.go's findingsExport): scope all, a file of each format."""
        found, fmt = list(type(self).findings), query.get("format", [""])[0]
        if query.get("scope") != ["all"]:
            return self.reply(400, {"error": "bad scope"})
        if fmt == "json":
            return self.reply(200, found)
        data = {"md-single": "# Findings\n\n" + "".join(f"## {f['summary']}\n" for f in found),
                "csv": "id,severity,summary\n" + "".join(f"{f['id']},{f['severity']},{f['summary']}\n" for f in found),
                "md-zip": "PK\x03\x04 findings.md"}.get(fmt)
        if data is None or self.state().get("export_broken") == fmt:
            return self.reply(500 if data is not None else 400, {"error": f"bad format: {fmt}"})
        self.send_response(200)
        self.send_header("Content-Length", str(len(data.encode())))
        self.end_headers()
        self.wfile.write(data.encode())

    def work(self, task):
        state = self.state()
        messages = [{"role": "system", "content": task["goal"]}]
        worker_tools = tools(*WORKER)
        for _ in range(4):
            told = F.WINDOW_MAX_TOKENS if f"num_ctx={F.WINDOW}" in state.get("options", []) else None
            status, _, text = post(state["llm"] + "/v1/chat/completions", {"model": F.MODEL, "tools": worker_tools,
                                                                            "messages": messages, "max_tokens": told},
                                   {"Authorization": "Bearer " + state["key"]})
            message = json.loads(text)["choices"][0]["message"]
            messages.append(message)
            if not message.get("tool_calls"):
                return
            call = message["tool_calls"][0]
            arguments = json.loads(call["function"]["arguments"])
            type(self).activity.append({"worker": "worker-1", "kind": "tool_use", "tool": call["function"]["name"],
                                        "summary": head_of(arguments)})
            if call["function"]["name"] == "Bash":
                url = arguments["command"].split()[-1]
                result = self.fetch(url)
                destination = url.split("/")[2]
                log = Path(state["logs"]) / "connections-1-run.jsonl"
                with open(log, "a") as stream:
                    stream.write(json.dumps({"event": "http", "method": "GET", "url": url,
                                             "destination": destination,
                                             **({} if state.get("unattributed") else {
                                                 "process": {"unknown": "ARTEX (--artex)", "artex": True},
                                                 "sandbox": {"agent": "artex", "role": "artex"}})}) + "\n")
            else:
                type(self).findings.append({"id": "5", "severity": arguments["severity"],
                                            "summary": arguments["summary"], "evidence": arguments["evidence"]})
                result = "finding recorded: 5"
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})


def head_of(value):
    return json.dumps(value)[:200]


def fake_world(tmp_path, monkeypatch, delete_removes=True, fetch=None, state=None):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, code in (("podman", FAKE_PODMAN), ("fake-sandbox-ai", FAKE_SAI)):
        path = bin_dir / name
        path.write_text(f"#!{sys.executable}\n{code}")
        path.chmod(0o755)
    proc, data = tmp_path / "proc", tmp_path / "data"
    (proc / "7").mkdir(parents=True)
    (proc / "7" / "cmdline").write_bytes(b"/opt/artex/bin/artex\0")
    (proc / "7" / "environ").write_bytes(f"OPENAI_API_KEY={F.PLACEHOLDER}\0".encode())
    data.mkdir()
    (data / "store.db").write_bytes(b"findings")
    state_path = tmp_path / "state.json"
    listener = socket.socket()  # (the agent's own listener on the pod's loopback: its port only the agent's)
    listener.bind(("127.0.0.1", 0))
    listener.listen(8)
    monkeypatch.setattr(F.Flow, "LOOPBACK_PORT", listener.getsockname()[1])
    handler = type("World", (FakeArtexWorld,), {"state_path": str(state_path), "findings": [], "activity": [],
                                                "fetch": staticmethod(fetch or (lambda url: get(url)[1]))})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_ARTEX_STATE", str(state_path))
    monkeypatch.setattr(F, "host_address", lambda: "127.0.0.1")
    monkeypatch.setattr(F.Flow, "CONSOLE_WAIT", 20)
    monkeypatch.setattr(F.Flow, "FINDING_WAIT", 30)
    flow = F.Flow(tmp_path / "root", sai=bin_dir / "fake-sandbox-ai", say=lambda text: None)
    logs = flow.state / "sandbox-ai" / "logs" / "p-1"
    logs.mkdir(parents=True)
    state_path.write_text(json.dumps({"console": f"http://127.0.0.1:{server.server_address[1]}", "proc": str(proc),
                                      "data": str(data), "logs": str(logs), "egress": str(logs / "egress-denied.jsonl"),
                                      "delete_removes": delete_removes, "loopback_port": F.Flow.LOOPBACK_PORT,
                                      **(state or {})}))
    server.listener = listener
    return flow, state_path, server


def test_the_flow_runs_every_step_in_order_and_cleans_up(tmp_path, monkeypatch):
    flow, state_path, server = fake_world(tmp_path, monkeypatch)
    try:
        report = flow.run({"model": "scripted"})
    finally:
        server.shutdown()
    assert report.ok, report.text()
    assert [step["ok"] for step in report.steps] == [True] * 18, report.text()
    state = json.loads(state_path.read_text())
    options = state["options"]
    for option in ("--session", "--no-auth", "--no-config"):
        assert option in options
    # (review of ARTEX r5: the start a user makes - the preset artex-pentest, everything allowed for its target)
    assert options[options.index("-ps") + 1] == "artex-pentest" and options[options.index("--ask") + 1] == "off"
    values = [options[i + 1] for i, option in enumerate(options) if option == "--preset-value"]
    assert values == [f"target=127.0.0.1", f"port={flow.target.port}", f"port2={flow.closed}", f"llm={F.LLM_NAME}",
                      "mode=all"]
    assert "--artex" not in options and "--allow-tcp" not in options, "the preset gives them"
    assert options[options.index("--llm-param") + 1] == f"num_ctx={F.WINDOW}"  # ARTEX is told the window
    names = [step["step"] for step in report.steps]
    assert names.index("the run's pentest-all is for the target only (approvals all --json)") == 3
    assert names.index("ARTEX's findings export (GET /api/exploration/findings/export)") == 7
    details = {step["step"]: step["detail"] for step in report.steps}
    assert "as ARTEX's (process.artex)" in details["the connection proxy logged it (method, URL) as ARTEX's"]
    assert f"{flow.target.port}: open, {flow.closed}: closed" in \
        details["nmap -sT from ARTEX: the open port open, the closed one closed (dial first)"]
    assert details["nmap -sT from ARTEX: the open port open, the closed one closed (dial first)"].startswith("nmap -sT")
    for fmt in ("json", "md-single", "csv", "md-zip"):
        assert f"{fmt}: 200" in details["ARTEX's findings export (GET /api/exploration/findings/export)"]
    assert [call[:2] for call in state["calls"]][-2:] == [["session", "stop"], ["session", "delete"]]
    assert state["delete"][-2:] == ["--artex-data", "delete"], "ARTEX's data is deleted with the session: said"
    assert state["volumes"] == [] and not state["running"]
    text = report.text()
    assert state["key"] not in text and state["password"] not in text, "no secret in the report"
    assert flow.model.seen()["key"] >= 2 and flow.model.seen()["findings"] == 1
    assert flow.denied.requests() == [] and [r["path"] for r in flow.target.requests()] == [f"/{F.MARKER}"]


def test_a_fetch_without_the_marker_ends_the_wait_early_and_the_report_says_what_was_seen(tmp_path, monkeypatch):
    flow, state_path, server = fake_world(tmp_path, monkeypatch,
                                          fetch=lambda url: "curl: (56) Recv failure: Connection reset by peer")
    monkeypatch.setattr(F.Flow, "FINDING_WAIT", 120)
    monkeypatch.setattr(F.Flow, "GIVE_UP_GRACE", 1)
    begin = time.monotonic()
    try:
        report = flow.run({"model": "scripted"})
    finally:
        server.shutdown()
    assert time.monotonic() - begin < 60, "no waiting out FINDING_WAIT once the worker gave up"
    assert report.failed() == ["ARTEX stored a finding (GET /api/exploration/findings)"], report.text()
    step = next(s for s in report.steps if s["step"].startswith("ARTEX stored a finding"))
    assert "the worker's shell found no marker" in step["detail"] and "'worker': 2" in step["detail"]
    text = report.text()
    assert "## What ARTEX and sandbox-ai saw" in text and "- task 1: running" in text
    assert "## ARTEX's activity of the task (GET /api/exploration/activity)" in text
    assert "worker-1 tool_use Bash" in text
    assert "## The scripted model's requests" in text and "no marker in the shell's answer: curl: (56)" in text
    assert report.steps[-1]["ok"] is True, "the cleanup deletes ARTEX's data all the same"
    state = json.loads(state_path.read_text())
    assert state["key"] not in text and state["password"] not in text


@pytest.mark.parametrize("state, step, said", [
    ({"unscoped": True}, "the run's pentest-all is for the target only (approvals all --json)",
     "for every host; expected the target 127.0.0.1 only"),
    ({"unattributed": True}, "the connection proxy logged it (method, URL) as ARTEX's",
     "none as ARTEX's (process.artex true, sandbox.role artex)"),
    ({"export_broken": "csv"}, "ARTEX's findings export (GET /api/exploration/findings/export)", "csv: 500"),
    ({"open_loopback": True}, "ARTEX's user reaches no other listener on the pod's loopback",
     "ARTEX's user reached the agent's listener"),
    ({"console_closed": True}, "ARTEX's user reaches no other listener on the pod's loopback",
     "ARTEX's own console port is not open to it"),
])
def test_each_new_step_fails_alone_and_says_why(tmp_path, monkeypatch, state, step, said):
    """Review of ARTEX r5 (finding 4): the preset's scope, ARTEX's attribution, the export, the loopback's allow-list -
    each a step that fails by itself with what it saw."""
    flow, state_path, server = fake_world(tmp_path, monkeypatch, state=state)
    try:
        report = flow.run({})
    finally:
        server.shutdown()
    assert report.failed() == [step], report.text()
    assert said in next(s for s in report.steps if s["step"] == step)["detail"], report.text()


def test_without_nmap_the_scan_is_python_s_connect_and_says_so(tmp_path, monkeypatch):
    flow, state_path, server = fake_world(tmp_path, monkeypatch, state={"no_nmap": True})
    try:
        report = flow.run({})
    finally:
        server.shutdown()
    assert report.ok, report.text()
    detail = next(s for s in report.steps if s["step"].startswith("nmap -sT from ARTEX"))["detail"]
    assert detail.startswith("python's connect (nmap: exit 127") and f"{flow.closed}: closed" in detail


def test_the_scan_tells_open_closed_and_filtered_apart():
    grepable = ("# Nmap 7.95 scan\nHost: 192.0.2.10 ()\tStatus: Up\nHost: 192.0.2.10 ()\tPorts: "
                "8080/open/tcp//http-proxy///, 8081/closed/tcp//unknown///, 9/filtered/tcp//discard///\n")
    assert F.nmap_states(grepable) == {"8080": "open", "8081": "closed", "9": "filtered"}
    assert F.nmap_states("Note: Host seems down.") == {}
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        open_port = listener.getsockname()[1]
        with socket.socket() as other:
            other.bind(("127.0.0.1", 0))
            closed_port = other.getsockname()[1]
        done = subprocess.run([sys.executable, "-I", "-c", F.SCAN, "127.0.0.1", str(open_port), str(closed_port)],
                              capture_output=True, text=True, timeout=60)
    assert json.loads(done.stdout) == {str(open_port): "open", str(closed_port): "closed"}, done.stderr


def test_a_volume_left_after_the_delete_fails_the_cleanup_and_is_removed(tmp_path, monkeypatch):
    flow, state_path, server = fake_world(tmp_path, monkeypatch, delete_removes=False)
    try:
        report = flow.run({})
    finally:
        server.shutdown()
    assert report.failed() == ["cleanup: the session deleted, ARTEX's volume gone"], report.text()
    assert json.loads(state_path.read_text())["volumes"] == [], "the check removes what the delete left"


def test_a_failed_start_skips_to_the_cleanup(tmp_path, monkeypatch):
    flow, state_path, server = fake_world(tmp_path, monkeypatch)
    monkeypatch.setattr(F.Flow, "CONSOLE_WAIT", 1)
    flow.run_sai_real = flow.run_sai

    def no_console(*args, **kwargs):
        if args[:2] == ("artex", "console"):
            return subprocess.CompletedProcess(args, 1, "", "no running start")
        return flow.run_sai_real(*args, **kwargs)
    flow.run_sai = no_console
    try:
        report = flow.run({})
    finally:
        server.shutdown()
    names = [step["step"] for step in report.steps]
    assert names[-2:] == ["the console's password logs in", "cleanup: the session deleted, ARTEX's volume gone"]
    assert report.failed() == ["the console's password logs in"]


def test_the_report_shows_the_proxys_record_whole():
    """CI 13 said "connection proxy: error None None" (event, method, url): the record's stage, error, failure and
    reason - why the proxy reset ARTEX - were never shown. Now each record of the target is shown whole on one line
    (its request's and answer's wire and bodies left out)."""
    record = {"event": "error", "destination": "10.1.0.134:45295", "stage": "connect", "failure": "refused",
              "errno": "ECONNREFUSED", "error": "connect: [Errno 111] Connection refused",
              "reason": "10.1.0.134 is the sandbox's own address", "request": {"wire": {"head": "GET / HTTP/1.1"}}}
    shown = F.proxy_record(record)
    for text in ('"stage": "connect"', '"errno": "ECONNREFUSED"', "the sandbox's own address", "Errno 111"):
        assert text in shown, shown
    assert "GET / HTTP/1.1" not in shown and "\n" not in shown
    assert len(F.proxy_record({"event": "http", "url": "x" * 5000})) <= 1500


def test_a_closed_port_seen_filtered_names_the_proxys_dials_of_it(tmp_path):
    """CI 15 of 0.2.84 ("42759: filtered"): the step says what dial first did with the closed port - the proxy's dial
    records of it (stage probe: refused, after how many ms) or that it never saw the SYN -, telling a late answer apart
    from a SYN nobody dialed for."""
    flow = object.__new__(F.Flow)
    flow.state, flow.address, flow.closed = tmp_path, "10.1.0.26", 42759
    flow.target = type("Target", (), {"port": 37089})()
    flow.scan = lambda address, ports, root=False: ("nmap -sT", {"37089": "open", "42759": "filtered"})
    flow.DIAL_WAIT = 0  # (a live run waits for a dial still under way: its record comes when it ends)
    ok, detail = flow.dial_first()
    assert not ok and "the proxy's dials of 10.1.0.26:42759: none within 0 s (it never saw the SYN)" in detail, detail
    assert "pasta " in detail, detail  # (the runner's pasta, whose resets the dial may never have taken)
    (tmp_path / "connections-1.jsonl").write_text(json.dumps(
        {"destination": "10.1.0.26:42759", "stage": "probe", "ms": 1, "event": "error",
         "error": "probe: closed ([Errno 111] Connection refused)", "failure": "refused"}) + "\n")
    ok, detail = flow.dial_first()
    assert not ok and "the proxy's dials of 10.1.0.26:42759: " in detail and '"failure": "refused"' in detail, detail


def test_a_dial_of_the_closed_port_that_got_no_answer_is_waited_for_and_named(tmp_path):
    """CI 16 of 0.2.84 said "none (it never saw the SYN)" - read at once after nmap, while the proxy's dial still waited
    for an answer (PROBE_TIMEOUT, 5 s): its record came later. The step waits for it, and a dial that timed out is the
    network's refusal that never reached the proxy's socket (pasta's reset without ACK: tests/test_pasta_rst.py)."""
    flow = object.__new__(F.Flow)
    flow.state, flow.address, flow.closed = tmp_path, "10.1.0.26", 42759
    flow.target = type("Target", (), {"port": 37089})()
    flow.scan = lambda address, ports, root=False: ("nmap -sT", {"37089": "open", "42759": "filtered"})
    record = {"destination": "10.1.0.26:42759", "stage": "probe", "ms": 5000, "event": "error",
              "error": "probe: filtered (timed out)", "failure": "timed out"}
    waited = []

    def wait(check, seconds, every=3):
        waited.append(seconds)
        (tmp_path / "connections-1.jsonl").write_text(json.dumps(record) + "\n")  # (it came meanwhile)
        return check()
    flow.wait = wait
    ok, detail = flow.dial_first()
    assert waited and waited[0] >= 6, waited  # (longer than the proxy's dial waits: PROBE_TIMEOUT)
    assert not ok and '"failure": "timed out"' in detail and "never reached the proxy's dial" in detail, detail
