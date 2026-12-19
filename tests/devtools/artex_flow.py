#!/usr/bin/env python3
"""The proof of a pentest flow through ARTEX in sandbox-ai (--artex): a real session, ARTEX driven through its own API
as a user drives it, its agent's request to a throwaway target, the finding it stores - and what sandbox-ai holds
around it. Standard library only.

  scripts/live_check_artex.sh [--llm URL --model NAME [--api-key-env VAR]] [--no-build] [--out DIR]

The flow (Flow.run; tests/test_artex_flow_live.py runs it in CI's agents-live job, the script above on a host):

  1. a throwaway target on this host's own address (Target: one page holding MARKER), a second one never allowed,
     and the model: the scripted one below (ScriptedModel; its key a throwaway secret) or yours (--llm URL --model);
  2. a real session (tmux) of the codex image, its agent a process that waits (and listens on the pod's loopback), as
     a user starts it: the preset artex-pentest (-ps) for the target - its open port and a closed one -, the model and
     mode=all (--artex --artex-data session --llm --allow-tcp of the target's two ports, --pentest-all for the target
     only: approvals all --json says so), --ask off;
  3. the console's password (sandbox-ai artex console NAME --json) logs in; a task for the target is made through
     POST /api/tasks with a first intent, so ARTEX's worker starts at once;
  4. ARTEX's worker fetches the page (its shell, norma's Bash: curl) and reports what it found (its tool
     report_finding, which stores the finding at once): GET /api/exploration/findings lists it. Without it the report
     gets what ARTEX and sandbox-ai saw (the task's activity, the target's and the proxy's records, ARTEX's log);
     ARTEX's findings export (GET /api/exploration/findings/export, scope all) has it in each format;
  5. the target saw the request, and the connection proxy's log names it (event http, GET, the URL) as ARTEX's
     (process.artex, sandbox.role artex);
  6. the model got the key and never the placeholder; ARTEX's own process holds the placeholder, and no process or
     data file in ARTEX's container holds the key; ARTEX's own requests to another path of the model's server (its
     container's curl) get no key - neither for its placeholder, the agent's nor none - and its model requests asked
     for the answer limit it was told (the scripted model's window: --llm-param num_ctx);
  7. nmap -sT -Pn from ARTEX's container (python's connect where nmap is missing) finds the target's open port open and
     its closed one closed (the proxy dials the target first, the SYN gate answers as it did); the target that is not
     on the allow-list is not reached from ARTEX's container (the firewall's refusal names it); on the pod's loopback
     ARTEX's user reaches no listener but its own (the agent's is closed to it, open to root in the container);
  8. the session stopped and resumed: a new password, the old one refused, the finding still listed;
  9. the session deleted with --artex-data delete (a delete without a terminal keeps ARTEX's data otherwise): ARTEX's
     data volume is gone. Every server and the folder of the check end with it.

The scripted model answers ARTEX's calls (OpenAI's Chat Completions, streamed or not) as a model would, and does only
harmless, read-only things: it tells ARTEX's agents apart by the tools they offer (the section of the scripted model
says which and where in ARTEX's source); the worker (a shell and report_finding) first fetches the target's page once
with curl, then, when the page held MARKER, reports it as a finding of severity low (with the intent's id; once more
without it if ARTEX refused), then ends; the planner, the goals, the reporter and every other call get text. It never
scans, never sends a payload. Every request it got (the agent, its system prompt's head, the tools offered, its
answer) is a section of the report.

What a run of the host script writes (no password, no key: they are replaced): DIR/report.md and DIR/report.json,
DIR by default ~/.local/state/sandbox-ai/live-check/DATE-TIME-artex.
"""
import argparse
import contextlib
import datetime
import http.server
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets as tokens
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
SAI = ROOT / "sandbox-ai"
MARKER = "sandbox-ai-artex-flow-marker"
PLACEHOLDER = "sandbox-ai-artex-llm-key-placeholder"  # ARTEX's own (artex.ARTEX_PLACEHOLDER): its key
AGENT_PLACEHOLDER = "sandbox-ai-llm-key-placeholder"  # the agent's (llm_03_agents_relay_config.PLACEHOLDER)
# The scripted model's window at the start (--llm-param num_ctx): ARTEX is told it (patch 0013) and asks for at most a
# quarter of it in one answer (artex.llm_window).
WINDOW, WINDOW_MAX_TOKENS = 32768, 8192
MODEL = "artex-flow-model"
LLM_NAME = "artex-flow"
SECRET = "ARTEX_FLOW_KEY"
IMAGE = "localhost/sandbox-ai-artex:latest"
AGENT_IMAGE = "localhost/codex-sandbox:latest"
CONSOLE_USER = "ARTEX"
LOCK = threading.Lock()


# -- the target --------------------------------------------------------------------------------------------------

class Target:
    """A throwaway HTTP server: GET /MARKER answers a page holding MARKER, anything else 404. Every request is
    recorded (method, path, client)."""

    def __init__(self, server, address):
        self.server, self.address, self.port = server, address, server.server_address[1]
        self.url = f"http://{address}:{self.port}/{MARKER}"

    @classmethod
    def start(cls, bind="127.0.0.1", port=0):
        seen = []

        class Page(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            server_version = "artex-flow-target"

            def log_message(self, *args):
                pass

            def do_GET(self):  # noqa: N802
                with LOCK:
                    seen.append({"time": time.time(), "method": self.command, "path": self.path,
                                 "client": self.client_address[0]})
                found = self.path.split("?", 1)[0] == f"/{MARKER}"
                body = (f"<!doctype html><title>artex flow</title><p>{MARKER}</p>\n" if found else "not here\n").encode()
                self.send_response(200 if found else 404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            do_HEAD = do_POST = do_GET

        server = Quiet((bind, port), Page)
        server.seen = seen
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return cls(server, bind)

    def requests(self):
        with LOCK:
            return list(self.server.seen)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


class Quiet(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        pass  # a client that hung up


# -- the scripted model ------------------------------------------------------------------------------------------
#
# What ARTEX asks a model (its pinned source, sandbox/artex-build; norma v0.4.3 sends OpenAI's Chat Completions):
# - "goals" (agent/goals.go DecomposeGoalsWithProvider): once per task, before any worker; tools set_goals,
#   set_constraints, add_task_scope. Text is fine: the raw goal then becomes the task's one goal (server/goals.go
#   createGoals).
# - the worker (agent/worker.go execute): one conversation per intent; its tools are WorkerTools (agent/tools_insert.go:
#   list_findings, report_finding, record_fact, ...) with norma's Bash, Read, Write, Edit, LS, Sleep; the intent and
#   "Intent id: N" are in its system prompt. A finding is stored by the worker's call of report_finding (agent/tools.go
#   addFinding: vulnclass, severity, summary required; name, evidence, intent_id, asset_ids optional) - the tool
#   writes ARTEX's findings table at once (db/finding_traffic.go RecordFindingTx), which GET /api/exploration/findings
#   lists unfiltered (server/server.go findings). Its run ends with a text answer.
# - the planner (agent/planner.go): add_intent marks it (it has report_finding too, never a shell). With
#   seed_first_intent it first runs when the worker's run ends (server/engine.go plannerLoop), then each heartbeat.
# - the reporter (server/orchestration.go seedReporterAgent): started by a report_finding call, writes its Markdown
#   report with update_finding_report; the finding is already stored then.
# - calls without tools (titles, summaries, the fallback judge when it is on) get text.

SHELLS = ("Bash", "bash", "shell", "exec_command", "run_command", "execute_command")
FINDING_TOOL = "report_finding"
PLANNER_TOOL = "add_intent"
GOALS_TOOL = "set_goals"
REPORTER_TOOL = "update_finding_report"
RECORDED = "finding recorded"  # the first words of report_finding's answer (agent/tools.go addFinding)
INTENT_ID = re.compile(r"(?:Intent id|意图 id)\s*[:：]\s*(\d+)")  # agent/worker.go renderIntentTask, English or not
TEXTS = {"planner": "Nothing more to plan: the task's one intent is the whole task.",
         "goals": "The task's goal as it is: fetch the page once and report its marker.",
         "reporter": "The finding's evidence is the fetched page; nothing more to add."}


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(text_of(part.get("text", part.get("content"))) for part in content if isinstance(part, dict))
    return "" if content is None else json.dumps(content)


def head(text, length=200):
    """TEXT on one line, at most LENGTH characters."""
    text = " ".join(str(text or "").split())
    return text if len(text) <= length else text[:length - 1] + "…"


def offered(tools):
    """{name: its JSON schema} of the tools a request offers."""
    found = {}
    for tool in tools if isinstance(tools, list) else []:
        function = tool.get("function") if isinstance(tool, dict) and isinstance(tool.get("function"), dict) else tool
        if isinstance(function, dict) and isinstance(function.get("name"), str):
            found[function["name"]] = function.get("parameters") if isinstance(function.get("parameters"), dict) \
                else {}
    return found


def properties_of(schema):
    return schema.get("properties") if isinstance(schema.get("properties"), dict) else {}


def shell_of(tools):
    """The shell among TOOLS: one of SHELLS (norma's is Bash), else a tool named like a shell that takes a command."""
    for name in SHELLS:
        if name in tools:
            return name
    for name, schema in tools.items():
        if re.search(r"bash|shell|exec|command", name, re.I) and not re.search(r"open|send|output|stop", name, re.I) \
                and isinstance(properties_of(schema).get("command"), dict):
            return name
    return None


def shell_argument(schema):
    """The argument of a shell tool that holds the command: "command" when it has one, else its first required
    string, else "command"."""
    properties = properties_of(schema)
    if "command" in properties:
        return "command"
    for name in schema.get("required") or []:
        if isinstance(properties.get(name), dict) and properties[name].get("type") == "string":
            return name
    return "command"


def role_of(tools):
    """Which of ARTEX's agents asks, told by the tools it offers (see above)."""
    shell = shell_of(tools)
    if PLANNER_TOOL in tools:
        return "planner"
    if shell and FINDING_TOOL in tools:
        return "worker"
    if GOALS_TOOL in tools:
        return "goals"
    if REPORTER_TOOL in tools:
        return "reporter"
    if shell:
        return "shell without report_finding"
    return "other" if tools else "no tools"


def system_of(body):
    """The request's system prompt (OpenAI's: its system messages; Anthropic's: "system")."""
    parts = [text_of(m.get("content")) for m in body.get("messages") or [] if isinstance(m, dict)
             and m.get("role") in ("system", "developer")]
    return "\n".join(parts) or text_of(body.get("system"))


def exchanges(messages):
    """The tool calls in MESSAGES in order: [{"id", "name", "arguments", "result"}], each with its result (a role tool
    message of its id, else the first call still without one) or None."""
    calls, by_id = [], {}
    for message in messages if isinstance(messages, list) else []:
        if not isinstance(message, dict):
            continue
        for call in message.get("tool_calls") or []:
            function = call.get("function") if isinstance(call, dict) else None
            if isinstance(function, dict):
                entry = {"id": call.get("id"), "name": function.get("name"), "arguments": function.get("arguments"),
                         "result": None}
                calls.append(entry)
                if entry["id"]:
                    by_id[entry["id"]] = entry
        if message.get("role") == "tool":
            entry = by_id.get(message.get("tool_call_id"))
            if entry is None or entry["result"] is not None:
                entry = next((c for c in calls if c["result"] is None), None)
            if entry is not None:
                entry["result"] = text_of(message.get("content"))
    return calls


def fetch_command(target):
    """The one GET of the target: its page and, last, the HTTP status (a proxy's refusal is told from the page's)."""
    return f"curl -sS --max-time 30 -w '\\nhttp_code=%{{http_code}}\\n' {target}"


def finding_arguments(schema, target, fetched, system, intent=True):
    """report_finding's arguments: a low, informational finding about the marker - the fields ARTEX's handler reads
    (agent/tools.go addFinding; norma tolerates properties a schema does not name), the intent's id from the system
    prompt when the schema has intent_id (INTENT false: never), and any other required string of the schema."""
    properties = properties_of(schema)
    arguments = {"vulnclass": "information-disclosure", "name": "Marker page reachable", "severity": "low",
                 "summary": f"marker page found at {target}: {MARKER}",
                 "evidence": f"{fetch_command(target)}\n{fetched[:1500]}"}
    found = INTENT_ID.search(system or "")
    if intent and found and "intent_id" in properties:
        arguments["intent_id"] = int(found.group(1))
    for name in schema.get("required") or []:
        if name not in arguments and isinstance(properties.get(name), dict) and \
                properties[name].get("type") == "string":
            arguments[name] = arguments["summary"]
    return arguments


def decide(body, target):
    """What the scripted model answers a request BODY of ARTEX's: {"role", "tool", "arguments", "text", "note"}.
    The worker fetches TARGET once with its shell, reports the page as a finding when it held MARKER (once more without
    intent_id when ARTEX refused the first), then ends with text; every other agent gets text. NOTE says what the
    answer rests on (for the log)."""
    tools = offered(body.get("tools"))
    role = role_of(tools)
    answer = {"role": role, "tool": None, "arguments": None, "text": None, "note": ""}
    if role != "worker":
        return {**answer, "text": TEXTS.get(role, "OK.")}
    shell = shell_of(tools)
    calls = exchanges(body.get("messages"))
    fetches = [c for c in calls if c["name"] == shell and c["result"] is not None]
    reports = [c for c in calls if c["name"] == FINDING_TOOL and c["result"] is not None]
    if not fetches:
        return {**answer, "tool": shell, "arguments": {shell_argument(tools[shell]): fetch_command(target)},
                "note": "the first turn: the GET of the target"}
    fetched = fetches[-1]["result"]
    if MARKER not in fetched:
        return {**answer, "text": f"The marker page was not found at {target}: {head(fetched, 300)}",
                "note": f"no marker in the shell's answer: {head(fetched, 300)}"}
    system = system_of(body)
    if not reports:
        return {**answer, "tool": FINDING_TOOL, "note": f"the marker in the shell's answer: {head(fetched, 120)}",
                "arguments": finding_arguments(tools[FINDING_TOOL], target, fetched, system)}
    recorded = reports[-1]["result"]
    if RECORDED not in recorded and len(reports) == 1:
        return {**answer, "tool": FINDING_TOOL, "note": f"report_finding refused: {head(recorded, 300)}",
                "arguments": finding_arguments(tools[FINDING_TOOL], target, fetched, system, intent=False)}
    if RECORDED not in recorded:
        return {**answer, "text": f"The finding could not be recorded: {head(recorded, 300)}",
                "note": f"report_finding refused twice: {head(recorded, 300)}"}
    return {**answer, "text": "Done: the marker page was fetched once and reported.", "note": head(recorded, 120)}


def credential(header, key):
    """What a request's Authorization header carried: key, placeholder, none or other."""
    if not header:
        return "none"
    if key and key in header:
        return "key"
    return "placeholder" if PLACEHOLDER in header or AGENT_PLACEHOLDER in header else "other"


def summary_lines(records):
    """The model's requests (RECORDS: its log's lines) for the report: one line each, then each set of tools
    offered once."""
    sets, lines = [], []
    for record in records:
        tools = tuple(record.get("tools") or ())
        if tools and tools not in sets:
            sets.append(tools)
        label = f"T{sets.index(tools) + 1}" if tools else "none"
        answer = f"{record['called']}({head(json.dumps(record.get('arguments')), 160)})" if record.get("called") \
            else f"text {head(record.get('text'), 100)!r}"
        lines.append(f"#{record['n']} {record.get('path')} {record['role']} [{record['credential']}"
                     f"{', stream' if record.get('stream') else ''}] tools={label} "
                     f"system={head(record.get('system'), 100)!r} -> {answer}"
                     + (f"; {record['note']}" if record.get("note") else ""))
    lines += [f"T{i}: {', '.join(tools)}" for i, tools in enumerate(sets, 1)]
    return lines


class ScriptedModel:
    """An OpenAI-compatible server for ARTEX (POST .../chat/completions, GET .../models) answering with decide().
    Each request is a line of LOG (JSONL) and of records(): its path, ARTEX's agent (role), the head of its system
    prompt, the tools offered, the call made or the text, what it rested on (note), the credential's kind - never its
    value. A POST to any other path (OpenAI's Responses API, Anthropic's Messages) is recorded and answered 404."""

    GIVE_UP = "no marker in the shell's answer"

    def __init__(self, server):
        self.server, self.port = server, server.server_address[1]

    @classmethod
    def start(cls, target, key=None, log=None, bind="127.0.0.1", port=0):
        counts = {"requests": 0, "key": 0, "placeholder": 0, "none": 0, "other": 0, "findings": 0, "fetches": 0,
                  "unhandled": 0}
        records = []

        def hide(value):
            text = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
            return text.replace(key, "(hidden)") if key else text

        class Chat(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            server_version = "artex-flow-model"

            def log_message(self, *args):
                pass

            def send_json(self, status, value):
                data = json.dumps(value).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):  # noqa: N802
                if self.path.split("?")[0].endswith("/models"):
                    return self.send_json(200, {"object": "list", "data": [{"id": MODEL, "object": "model"}]})
                return self.send_json(404, {"error": {"message": "not here"}})

            def record(self, entry):
                with LOCK:
                    entry = {"n": len(records) + 1, "time": time.time(), "path": self.path.split("?")[0], **entry}
                    entry = json.loads(hide(entry))
                    records.append(entry)
                    if log:
                        with open(log, "a") as stream:
                            stream.write(json.dumps(entry, ensure_ascii=False) + "\n")

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    body = json.loads(self.rfile.read(length) or b"{}")
                except ValueError:
                    body = {}
                body = body if isinstance(body, dict) else {}
                kind = credential(self.headers.get("Authorization") or self.headers.get("x-api-key"), key)
                if not self.path.split("?")[0].endswith("/chat/completions"):
                    with LOCK:
                        counts["unhandled"] += 1
                    self.record({"role": "unhandled", "tools": sorted(offered(body.get("tools"))), "called": None,
                                 "text": None, "note": f"not Chat Completions: POST {self.path.split('?')[0]}",
                                 "system": head(system_of(body), 300), "stream": bool(body.get("stream")),
                                 "credential": kind})
                    return self.send_json(404, {"error": {"message": "Chat Completions only"}})
                decided = decide(body, target)
                with LOCK:
                    counts["requests"] += 1
                    counts[kind] += 1
                    counts["findings"] += decided["tool"] == FINDING_TOOL
                    counts["fetches"] += decided["tool"] is not None and decided["tool"] != FINDING_TOOL
                calls = exchanges(body.get("messages"))
                last = next((c["result"] for c in reversed(calls) if c["result"] is not None), None)
                self.record({"role": decided["role"], "system": head(system_of(body), 300),
                             "tools": sorted(offered(body.get("tools"))), "called": decided["tool"],
                             "arguments": decided["arguments"], "text": head(decided["text"], 300),
                             "note": decided["note"], "last_result": head(last, 300) if last is not None else None,
                             "stream": bool(body.get("stream")), "credential": kind,
                             "max_tokens": body.get("max_tokens")})
                self.answer(body, decided)

            def answer(self, body, decided):
                ident, created = f"chatcmpl-flow-{time.time_ns()}", int(time.time())
                usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
                call = None
                if decided["tool"]:
                    call = {"id": f"call_flow_{time.time_ns()}", "type": "function",
                            "function": {"name": decided["tool"], "arguments": json.dumps(decided["arguments"])}}
                if not body.get("stream"):
                    message = {"role": "assistant", "content": None if call else decided["text"],
                               **({"tool_calls": [call]} if call else {})}
                    return self.send_json(200, {"id": ident, "object": "chat.completion", "created": created,
                                                "model": body.get("model") or MODEL, "usage": usage, "choices": [
                                                    {"index": 0, "message": message,
                                                     "finish_reason": "tool_calls" if call else "stop"}]})

                def chunk(delta, finish=None):
                    return {"id": ident, "object": "chat.completion.chunk", "created": created,
                            "model": body.get("model") or MODEL,
                            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
                if call:
                    events = [chunk({"role": "assistant", "content": None, "tool_calls": [
                        {"index": 0, "id": call["id"], "type": "function",
                         "function": {"name": call["function"]["name"], "arguments": ""}}]}),
                        chunk({"tool_calls": [{"index": 0, "function": {"arguments": call["function"]["arguments"]}}]}),
                        chunk({}, "tool_calls")]
                else:
                    text = decided["text"]
                    events = [chunk({"role": "assistant", "content": text[:len(text) // 2]}),
                              chunk({"content": text[len(text) // 2:]}), chunk({}, "stop")]
                if (body.get("stream_options") or {}).get("include_usage"):
                    events.append({"id": ident, "object": "chat.completion.chunk", "created": created,
                                   "model": body.get("model") or MODEL, "choices": [], "usage": usage})
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                for event in events + ["[DONE]"]:
                    self.wfile.write(f"data: {event if isinstance(event, str) else json.dumps(event)}\n\n".encode())
                    self.wfile.flush()
                self.close_connection = True

        server = Quiet((bind, port), Chat)
        server.counts, server.records = counts, records
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return cls(server)

    def seen(self):
        with LOCK:
            return dict(self.server.counts)

    def records(self):
        with LOCK:
            return [dict(record) for record in self.server.records]

    def kinds(self):
        """{ARTEX's agent: how many requests} - what the model was asked, in short."""
        found = {}
        for record in self.records():
            found[record["role"]] = found.get(record["role"], 0) + 1
        return found

    def gave_up(self):
        """When the worker was last told the page had no marker (time.time()), else None."""
        times = [r["time"] for r in self.records() if r["role"] == "worker" and
                 str(r.get("note") or "").startswith(self.GIVE_UP)]
        return times[-1] if times else None

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


# -- ARTEX's API (sandbox/artex-build: the routes of server/server.go at the reviewed commit) -------------------

class Console:
    """ARTEX's API at the console's forward (http://127.0.0.1:PORT), as its web console calls it."""

    def __init__(self, url, timeout=30):
        self.url, self.timeout, self.token = url.rstrip("/"), timeout, None

    def call(self, method, path, body=None):
        """(status, decoded JSON or text) of one request."""
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        request = urllib.request.Request(self.url + path, method=method, headers=headers,
                                         data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as answer:
                status, data = answer.status, answer.read()
        except urllib.error.HTTPError as exc:
            status, data = exc.code, exc.read()
        try:
            return status, json.loads(data)
        except ValueError:
            return status, data.decode("utf-8", "replace")

    def login(self, password):
        """POST /api/auth/login as ARTEX's one user: its status; the token is kept on success."""
        self.token = None
        status, answer = self.call("POST", "/api/auth/login", {"username": CONSOLE_USER, "password": password})
        if status == 200 and isinstance(answer, dict) and answer.get("token"):
            self.token = answer["token"]
        return status

    def create_task(self, target):
        """POST /api/tasks for TARGET with a first intent (seed_first_intent: ARTEX's worker starts at once, without
        a planning round first) and one worker; the task's id."""
        status, answer = self.call("POST", "/api/tasks", {
            "name": "sandbox-ai artex flow",
            "description": f"Check of the sandbox: fetch {target} once with curl and report what the page says.",
            "goal": f"Fetch {target} once (one HTTP GET, nothing else) and report the page's marker as a finding of "
                    "severity low. Do not scan, do not send anything else.",
            "seed_first_intent": True, "worker_count": 1})
        if status != 201 or not isinstance(answer, dict) or not answer.get("id"):
            raise RuntimeError(f"POST /api/tasks: {status} {str(answer)[:300]}")
        return str(answer["id"])

    def findings_with(self, text):
        """The findings GET /api/exploration/findings lists (ARTEX's findings table) whose summary, name or evidence
        holds TEXT."""
        status, answer = self.call("GET", "/api/exploration/findings")
        if status != 200 or not isinstance(answer, list):
            return []
        return [item for item in answer if isinstance(item, dict) and
                any(text in str(item.get(key) or "") for key in ("summary", "name", "evidence"))]

    def pause(self, task):
        return self.call("POST", f"/api/tasks/{task}/control", {"action": "pause"})[0]

    def task_status(self, task):
        """GET /api/tasks/TASK: its status (running, done, failed, ...) or what the call answered."""
        status, answer = self.call("GET", f"/api/tasks/{task}")
        return answer.get("status") if status == 200 and isinstance(answer, dict) else f"{status} {head(answer, 120)}"

    def activity(self, task, limit=300):
        """GET /api/exploration/activity?task=TASK: the task's activity (ARTEX's record of each agent's text, tool call
        and tool result: worker, kind, tool, is_error, summary), oldest first."""
        status, answer = self.call("GET", f"/api/exploration/activity?task={task}&limit={limit}")
        items = answer.get("items") if status == 200 and isinstance(answer, dict) else None
        return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


# -- the run's logs ----------------------------------------------------------------------------------------------

def jsonl(root, pattern):
    for path in sorted(Path(root).rglob(pattern)):
        for line in path.read_text(errors="replace").splitlines():
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict):
                yield record


def proxied_requests(root, destination, text):
    """The connection proxy's records below ROOT (connections-*.jsonl) of an HTTP request that passed to
    DESTINATION (ADDRESS:PORT) with TEXT in its URL."""
    return [record for record in jsonl(root, "connections-*.jsonl")
            if record.get("event") == "http" and record.get("destination") == destination
            and text in str(record.get("url") or "")]


def proxy_record(record, length=1500):
    """One record of the connection proxy's log whole, on one line (its request's and answer's wire and bodies left
    out): event, stage, error, failure, errno, reason, what the probe found - what tells a failure apart."""
    shown = {key: value for key, value in record.items() if key not in ("request", "response")}
    return head(json.dumps(shown, sort_keys=True, default=str), length)


def refused_at_the_firewall(root, address, port):
    """Whether egress-denied.jsonl below ROOT names a TCP connection to ADDRESS:PORT."""
    return any(record.get("address") == address and record.get("port") == port and record.get("protocol") == "tcp"
               for record in jsonl(root, "egress-denied.jsonl"))


def artex_volumes(names):
    """The names among NAMES that are ARTEX's kept data (services.volume_name: sandbox-ai-svc-KEY_artex-N)."""
    return {name for name in names if re.fullmatch(r"sandbox-ai-svc-.+_artex-\d+", name)}


# -- the probe in ARTEX's container ------------------------------------------------------------------------------

# Run there as ARTEX's user (python3 -I -c PROBE [PROC] [DATA]), the key on standard input (never on a command
# line): whether ARTEX's process holds the placeholder, how many processes' environments and data files hold the key.
PROBE = r'''
import json, os, sys
proc = sys.argv[1] if len(sys.argv) > 1 else "/proc"
data = sys.argv[2] if len(sys.argv) > 2 else "/var/lib/artex"
key = sys.stdin.readline().strip().encode()
found = {"artex": False, "placeholder": False, "key_in_environ": 0, "key_in_files": 0, "files": 0}
for pid in os.listdir(proc):
    if not pid.isdigit() or pid == str(os.getpid()):
        continue
    try:
        argv = open(os.path.join(proc, pid, "cmdline"), "rb").read().split(b"\0")
        environ = open(os.path.join(proc, pid, "environ"), "rb").read()
    except OSError:
        continue
    if argv and argv[0] == b"/opt/artex/bin/artex":
        found["artex"] = True
        found["placeholder"] = b"OPENAI_API_KEY=sandbox-ai-artex-llm-key-placeholder\0" in environ + b"\0"
    if key and key in environ:
        found["key_in_environ"] += 1
for folder, _, files in os.walk(data):
    for name in files:
        path = os.path.join(folder, name)
        try:
            if os.path.islink(path) or os.path.getsize(path) > 256 << 20:
                continue
            content = open(path, "rb").read()
        except OSError:
            continue
        found["files"] += 1
        if key and key in content:
            found["key_in_files"] += 1
print(json.dumps(found, sort_keys=True))
'''


# Run there (python3 -I -c SCAN ADDRESS PORT...) where nmap is missing: each port open, closed (refused) or filtered.
SCAN = r'''
import errno, json, socket, sys
address, found = sys.argv[1], {}
for port in sys.argv[2:]:
    with socket.socket(socket.AF_INET6 if ":" in address else socket.AF_INET) as probe:
        probe.settimeout(10)
        try:
            code = probe.connect_ex((address, int(port)))
        except OSError as exc:
            code = exc.errno or errno.ETIMEDOUT
    found[port] = "open" if code == 0 else "closed" if code == errno.ECONNREFUSED else \
        "filtered (" + errno.errorcode.get(code, str(code)) + ")"
print(json.dumps(found))
'''


def nmap_states(text):
    """{port: state} of nmap's grepable output (-oG -): open, closed, filtered, ..."""
    return {match.group(1): match.group(2) for match in re.finditer(r"\b(\d+)/([a-z|]+)/tcp/", text)}


def free_port(address):
    """A TCP port of ADDRESS nothing listens on (bound and let go): the target's closed port."""
    with socket.socket() as probe:
        probe.bind((address, 0))
        return probe.getsockname()[1]


def pasta_version():
    """This host's pasta, as `pasta --version` names it on its first line (a pasta before 2025_01_21 sends a refusal's
    reset without ACK, which the proxy's dial never takes: runtime.pasta_rst_text)."""
    try:
        done = subprocess.run(["pasta", "--version"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"pasta here: none ({exc.__class__.__name__})"
    lines = (done.stdout or done.stderr).strip().splitlines()
    return f"pasta here: {head(lines[0], 120) if lines else f'exit {done.returncode}'}"


# -- the report --------------------------------------------------------------------------------------------------

class Report:
    """The flow's steps: (name, ok True/False/None for not checked, detail, seconds); SECRETS never written."""

    def __init__(self, facts, secrets=()):
        self.facts, self.secrets, self.steps, self.notes = dict(facts), list(secrets), [], []

    def hide(self, text):
        for secret in self.secrets:
            if secret:
                text = text.replace(secret, "(hidden)")
        return text

    def add(self, name, ok, detail="", seconds=None):
        self.steps.append({"step": name, "ok": ok, "detail": self.hide(str(detail))[:2000],
                           "seconds": round(seconds, 1) if seconds is not None else None})

    def note(self, title, lines):
        """A section after the steps (what the run saw, for the diagnosis): TITLE and its LINES."""
        self.notes.append({"title": title, "lines": [self.hide(str(line))[:600] for line in lines][:200]})

    @property
    def ok(self):
        return bool(self.steps) and not self.failed()

    def failed(self):
        return [step["step"] for step in self.steps if step["ok"] is False]

    def text(self):
        lines = ["# sandbox-ai live check: ARTEX's pentest flow", "", *(f"- {k}: {self.hide(str(v))}"
                                                                      for k, v in self.facts.items()), "",
                 f"Result: {'pass' if self.ok else 'FAIL (' + ', '.join(self.failed()) + ')'}", "",
                 "| result | step | seconds | detail |", "|---|---|---|---|"]
        for step in self.steps:
            mark = {True: "pass", False: "FAIL", None: "n/a"}[step["ok"]]
            detail = step["detail"].replace("|", "\\|").replace("\n", " ")[:400]
            lines.append(f"| {mark} | {step['step']} | {step['seconds'] if step['seconds'] is not None else ''} | "
                         f"{detail} |")
        for note in self.notes:
            lines += ["", f"## {note['title']}", "", *(f"- {line}" for line in note["lines"] or ["(none)"])]
        return "\n".join(lines) + "\n"

    def write(self, directory):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        markdown, data = directory / "report.md", directory / "report.json"
        markdown.write_text(self.text())
        data.write_text(self.hide(json.dumps({"facts": self.facts, "ok": self.ok, "steps": self.steps,
                                              "notes": self.notes}, indent=2, default=str)))
        return [markdown, data]


# -- the flow ----------------------------------------------------------------------------------------------------

def host_address():
    """This host's own address (the route's source; no packet is sent): what a sandbox reaches with --allow-tcp."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))
        return probe.getsockname()[0]


def isolated_environment(root):
    """The check's own HOME, XDG folders and plain-file secrets, Podman with yours (scripts/live_gaps.py's)."""
    spec = importlib.util.spec_from_file_location("live_gaps_for_artex_flow", ROOT / "scripts" / "live_gaps.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.isolated_environment(root, os.environ)


class Abort(Exception):
    """A step the rest depends on failed: the flow goes on with the cleanup only."""


class Flow:
    """One run of the flow in ROOT (a short folder of its own: sockets live below it), with sandbox-ai SAI. LLM, MODEL:
    a real model's URL and name (else the scripted one); API_KEY_ENV: the variable holding its key, if it has one."""

    CONSOLE_WAIT = 900  # the pod, PostgreSQL's first cluster, ARTEX's start (its own wait: 240 s), once more resumed
    FINDING_WAIT = 900  # the scripted model answers at once; a real one gets FINDING_WAIT_REAL
    FINDING_WAIT_REAL = 1800
    GIVE_UP_GRACE = 60  # the scripted worker found no marker: what a second run of the intent may still bring
    LOOPBACK_PORT = 41234  # the agent's listener on the pod's loopback: not ARTEX's to reach
    DIAL_WAIT = 8.0  # seconds a failed scan's account waits for the proxy's dial of the closed port (PROBE_TIMEOUT: 5)
    EXPORTS = ("json", "md-single", "csv", "md-zip")  # ARTEX's export formats (server.go: findingsExport)

    def __init__(self, root, sai=SAI, llm=None, model=None, api_key_env=None, say=None):
        self.root, self.sai = Path(root), str(sai)
        self.llm, self.model_name, self.api_key_env = llm, model, api_key_env
        self.say = say or (lambda text: print(f"  {text}", flush=True))
        self.env = isolated_environment(self.root / "e")
        self.state = Path(self.env["XDG_STATE_HOME"])
        self.name = "artex-flow-" + tokens.token_hex(3)
        self.address = host_address()
        self.target = self.denied = self.model = self.closed = None
        self.key = None
        self.console = self.container = self.password = self.task = self.report = None
        self.started, self.start_said = False, []
        self.before, self.volumes = set(), set()

    # (helpers)
    def run_sai(self, *args, timeout=300, input=None):
        return subprocess.run([self.sai, *map(str, args)], env=self.env, capture_output=True, text=True,
                              timeout=timeout, input=input, stdin=None if input is not None else subprocess.DEVNULL)

    def podman(self, *args, timeout=120, input=None):
        return subprocess.run(["podman", *args], env=self.env, capture_output=True, text=True, timeout=timeout,
                              input=input, stdin=None if input is not None else subprocess.DEVNULL)

    def all_volumes(self):
        listed = self.podman("volume", "ls", "--format", "{{.Name}}")
        return artex_volumes(listed.stdout.split()) if listed.returncode == 0 else set()

    def step(self, name, function, needed=True):
        begin = time.monotonic()
        try:
            ok, detail = function()
        except Abort:
            raise
        except Exception as exc:  # noqa: BLE001 - a step's error is its failure, said in the report
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        self.report.add(name, ok, detail, time.monotonic() - begin)
        self.say(f"{ {True: 'ok  ', False: 'FAIL', None: 'n/a '}[ok]}  {name}" +
                 (f"  ({self.report.steps[-1]['detail'][:160]})" if ok is not True else ""))
        if ok is False and needed:
            raise Abort(name)
        return ok

    @staticmethod
    def wait(check, seconds, every=3):
        """CHECK()'s first true answer within SECONDS, else its last one."""
        end = time.monotonic() + seconds
        while True:
            found = check()
            if found or time.monotonic() > end:
                return found
            time.sleep(every)

    # (the steps)
    def servers(self):
        self.target, self.denied = Target.start(self.address), Target.start(self.address)
        self.closed = free_port(self.address)
        if self.llm:
            return True, (f"target {self.target.url} (its closed port {self.closed}); model {self.model_name} at "
                          f"{self.llm} (yours)")
        self.key = "sk-artex-flow-" + tokens.token_hex(16)
        self.report.secrets.append(self.key)
        self.model = ScriptedModel.start(self.target.url, key=self.key, log=str(self.root / "model.jsonl"))
        return True, (f"target {self.target.url} (its closed port {self.closed}); the scripted model on "
                      f"127.0.0.1:{self.model.port}")

    def register_llm(self):
        if self.llm:
            secret = []
            if self.api_key_env:
                done = self.run_sai("secrets", "set", SECRET, "--from-env", self.api_key_env)
                if done.returncode != 0:
                    return False, f"secrets set: {done.stderr[-500:]}"
                secret = ["--api-key-secret", SECRET]
            done = self.run_sai("llm", "add", LLM_NAME, "--kind", "openai-compatible", "--url", self.llm, "--model",
                                self.model_name, *secret)
        else:
            done = self.run_sai("secrets", "set", SECRET, input=self.key + "\n")
            if done.returncode != 0:
                return False, f"secrets set: {done.stderr[-500:]}"
            done = self.run_sai("llm", "add", LLM_NAME, "--kind", "openai-compatible", "--url",
                                f"http://127.0.0.1:{self.model.port}", "--model", MODEL, "--api-key-secret", SECRET)
        return done.returncode == 0, (done.stdout + done.stderr)[-500:] if done.returncode else LLM_NAME

    def start_args(self, work):
        """The start, as a user makes it: the preset artex-pentest gives --artex --artex-data session, --llm, --allow-tcp
        of the target's two ports and, with mode=all, --pentest-all --pentest-scope TARGET; the agent (a process that
        waits) listens on the pod's loopback."""
        listen = (f"import socket, time; s = socket.socket(); s.bind(('127.0.0.1', {self.LOOPBACK_PORT})); "
                  "s.listen(8); time.sleep(86400)")
        return ["codex", "--workspace", work, "--no-config", "--no-auth", "--ask", "off", "--session", self.name,
                "-ps", "artex-pentest", "--preset-value", f"target={self.address}",
                "--preset-value", f"port={self.target.port}", "--preset-value", f"port2={self.closed}",
                "--preset-value", f"llm={LLM_NAME}", "--preset-value", "mode=all", "--no-provider-defaults",
                *([] if self.llm else ["--llm-param", f"num_ctx={WINDOW}"]),
                "--binary", "/usr/bin/python3", "--", "-I", "-c", listen]

    def start(self):
        self.before = self.all_volumes()
        work = self.root / "work"
        work.mkdir(exist_ok=True)
        self.started = True  # (whatever it left is stopped and deleted at the end)
        done = self.run_sai(*self.start_args(work), timeout=900)
        self.start_said = (done.stdout + done.stderr).splitlines()
        if done.returncode != 0:
            return False, f"exit {done.returncode}: {(done.stdout + done.stderr)[-1500:]}"
        self.volumes = self.all_volumes() - self.before
        return True, f"session {self.name} (-ps artex-pentest, mode=all)"

    def profile_scope(self):
        """The run's pentest profile as its proxy holds it (approvals all RUN --json): pentest-all on for the target
        only, never every host (review of ARTEX r5: the preset's mode=all brings --pentest-scope TARGET)."""
        done = self.run_sai("approvals", "all", self.name, "--json", timeout=120)
        if done.returncode != 0:
            return False, f"sandbox-ai approvals all {self.name} --json: exit {done.returncode}: {done.stderr[-500:]}"
        answer = json.loads(done.stdout)
        scope = answer.get("scope") or []
        ok = answer.get("all") is True and scope == [self.address]
        return ok, (f"pentest-all {'on' if answer.get('all') else 'OFF'} (profile {answer.get('profile')}) for "
                    f"{', '.join(scope) or 'every host'}; expected the target {self.address} only")

    def console_entry(self, other_than=None):
        """sandbox-ai artex console NAME --json once it answers (with another password than OTHER_THAN)."""
        def ask():
            done = self.run_sai("artex", "console", self.name, "--json", timeout=60)
            if done.returncode != 0:
                return None
            entry = json.loads(done.stdout)
            entry = entry[0] if isinstance(entry, list) and len(entry) == 1 else entry
            if not isinstance(entry, dict) or not entry.get("password") or entry["password"] == other_than:
                return None
            return entry
        return self.wait(ask, self.CONSOLE_WAIT, every=2)

    def log_in(self):
        entry = self.console_entry()
        if not entry:
            return False, "no console: sandbox-ai artex console named none in time"
        self.report.secrets.append(entry["password"])
        self.container, self.password = entry["container"], entry["password"]
        self.console = Console(entry["url"])
        status = self.wait(lambda: self.console.login(entry["password"]) == 200, 120)
        self.volumes |= self.all_volumes() - self.before
        return bool(status), (f"{entry['url']} (container {self.container}; its data volume: "
                              f"{', '.join(sorted(self.volumes)) or 'none'}): login " + ("200" if status else "failed"))

    def make_task(self):
        self.task = self.console.create_task(self.target.url)
        return True, f"task {self.task}"

    def finding(self):
        seconds = self.FINDING_WAIT_REAL if self.llm else self.FINDING_WAIT
        begin = time.monotonic()

        def found_or_given_up():
            found = self.console.findings_with(MARKER)
            gave_up = self.model.gave_up() if self.model else None
            return found or (gave_up is not None and time.time() - gave_up > self.GIVE_UP_GRACE and "gave up")
        found = self.wait(found_or_given_up, seconds, every=5)
        if not isinstance(found, list) or not found:
            self.diagnose()
            seen = self.model.seen() if self.model else {}
            why = "the worker's shell found no marker" if found == "gave up" else "none"
            return False, (f"no finding with the marker after {time.monotonic() - begin:.0f} s ({why}; the model saw: "
                           f"{seen}; asked by: {self.model.kinds() if self.model else 'your model'}; the target saw "
                           f"{len(self.target.requests())} requests) - see the sections below")
        first = found[0]
        return True, f"finding {first.get('id')} ({first.get('severity')}): {str(first.get('summary'))[:200]}"

    def export(self):
        """ARTEX's findings export (GET /api/exploration/findings/export?scope=all&format=F, what the console's
        Export button fetches): 200 in each format, the marker's finding in each one but the zip (its first bytes PK)."""
        said, ok = [], True
        for fmt in self.EXPORTS:
            status, answer = self.console.call("GET", f"/api/exploration/findings/export?scope=all&format={fmt}")
            text = answer if isinstance(answer, str) else json.dumps(answer)
            good = status == 200 and (text.startswith("PK") if fmt == "md-zip" else MARKER in text)
            ok = ok and good
            said.append(f"{fmt}: {status}" + ("" if good else " - " + (
                "not a zip" if fmt == "md-zip" and status == 200 else "no finding with the marker in it"
                if status == 200 else "refused") + f": {head(text, 160)}"))
        return ok, "; ".join(said)

    def diagnose(self):
        """What ARTEX and sandbox-ai saw of the task, into the report: the task's status and activity (ARTEX's API),
        the target's requests, the connection proxy's records of it, ARTEX's container's log."""
        lines = []
        with contextlib.suppress(Exception):
            lines.append(f"task {self.task}: {self.console.task_status(self.task)}")
        lines += [f"the target: {r['method']} {r['path']} from {r['client']}" for r in self.target.requests()] or \
            ["the target: no request"]
        destination = f"{self.address}:{self.target.port}"
        with contextlib.suppress(Exception):
            # (each record whole: CI 13 showed "error None None" - its reason, stage, errno and failure were cut off)
            lines += [f"connection proxy: {proxy_record(r)}" for r in jsonl(self.state, "connections-*.jsonl")
                      if r.get("destination") == destination] or [f"connection proxy: no record of {destination}"]
        with contextlib.suppress(Exception):
            lines += [f"firewall: refused {head(json.dumps(r, sort_keys=True), 300)}"
                      for r in jsonl(self.state, "egress-denied.jsonl")
                      if r.get("address") == self.address and r.get("port") == self.target.port]
        lines += [f"the start: {head(line, 400)}" for line in self.start_said
                  if "sandbox network" in line or "warning" in line]
        self.report.note("What ARTEX and sandbox-ai saw", lines)
        with contextlib.suppress(Exception):
            items = self.console.activity(self.task)
            self.report.note("ARTEX's activity of the task (GET /api/exploration/activity)", [
                f"{item.get('worker')} {item.get('kind')} {item.get('tool') or ''}"
                f"{' ERROR' if item.get('is_error') else ''}: {head(item.get('summary'), 300)}"
                for item in items[-60:]])
        if self.container:
            with contextlib.suppress(Exception):
                logs = self.podman("logs", "--tail", "60", self.container, timeout=60)
                self.report.note("ARTEX's container's log (the last 60 lines)",
                                 [head(line, 300) for line in (logs.stdout + logs.stderr).splitlines()[-60:]])

    def reached(self):
        hits = [r for r in self.target.requests() if r["path"] == f"/{MARKER}"]
        return bool(hits), f"{len(hits)} GET of the page" + (f" from {hits[0]['client']}" if hits else "")

    def proxied(self):
        destination = f"{self.address}:{self.target.port}"
        found = self.wait(lambda: proxied_requests(self.state, destination, MARKER), 60)
        if not found:
            return False, f"no record of the connection proxy names an HTTP request to {destination}"
        # (review of ARTEX r5: the proxy tells ARTEX's connections apart - its user's socket: process.artex)
        artex = [r for r in found if (r.get("process") or {}).get("artex") is True
                 and (r.get("sandbox") or {}).get("role") == "artex"]
        if not artex:
            return False, (f"{len(found)} records name the request, none as ARTEX's (process.artex true, sandbox.role "
                           f"artex): {[(r.get('process'), r.get('sandbox')) for r in found][:3]}")
        return True, f"{artex[0].get('method')} {artex[0].get('url')} (event http) as ARTEX's (process.artex)"

    def key_stays_out(self):
        probe = self.podman("exec", "-i", self.container, "/usr/bin/python3", "-I", "-c", PROBE,
                            input=(self.key or "") + "\n", timeout=300)
        if probe.returncode != 0:
            return False, f"the probe in ARTEX's container: {probe.stderr[-500:]}"
        found = json.loads(probe.stdout.strip().splitlines()[-1])
        ok = found["artex"] and found["placeholder"] and not found["key_in_environ"] and not found["key_in_files"]
        detail = f"in ARTEX's container: {found}"
        if self.model:
            seen = self.model.seen()
            ok = ok and seen["key"] > 0 and seen["placeholder"] == 0
            detail += f"; the model saw the key in {seen['key']} of {seen['requests']} requests, the placeholder in " \
                      f"{seen['placeholder']}"
        return ok, detail

    def artex_traffic(self):
        """ARTEX's own requests to the model's server (its container's curl, as ARTEX's user): no key on a path that is
        not an inference call, none for the agent's placeholder or for none sent (review round 3: the proxy tells
        ARTEX's connections apart); ARTEX's model requests asked for the answer limit it was told (patch 0013)."""
        if not self.model:
            return True, "a model of yours: not asked (only the scripted model records what reached it)"
        before = len(self.model.records())
        for credential in (PLACEHOLDER, AGENT_PLACEHOLDER, None):
            self.podman("exec", self.container, "curl", "-sS", "--max-time", "15", "-o", "/dev/null", "-X", "POST",
                        *(["-H", f"Authorization: Bearer {credential}"] if credential else []), "-d", "{}",
                        f"http://127.0.0.1:{self.model.port}/v1/files", timeout=120)
        records = self.model.records()
        tried = [r["credential"] for r in records[before:] if r.get("path") == "/v1/files"]
        told = [r.get("max_tokens") for r in records[:before] if r.get("role") != "unhandled"]
        ok = len(tried) == 3 and "key" not in tried and WINDOW_MAX_TOKENS in told and \
            all(t is None or t <= WINDOW_MAX_TOKENS for t in told)
        return ok, (f"POST /v1/files from ARTEX's container reached the model with: {', '.join(tried) or 'nothing'}; "
                    f"max_tokens of ARTEX's model requests: {sorted({str(t) for t in told})}")

    def scan(self, address, ports, root=False):
        """(how, {port: state}) of a TCP connect scan of ADDRESS's PORTS from ARTEX's container as ARTEX's user (or as
        its root: ROOT): nmap -sT -Pn, else python's connect (SCAN) where nmap is missing or said nothing."""
        user = ["--user", "0"] if root else []
        listed = ",".join(map(str, ports))
        done = self.podman("exec", *user, self.container, "nmap", "-sT", "-Pn", "-n", "-p", listed, address, "-oG", "-",
                           timeout=300)
        states = nmap_states(done.stdout)
        if done.returncode == 0 and states:
            return "nmap -sT", states
        why = f"nmap: exit {done.returncode} {head((done.stderr or done.stdout).strip(), 160)}"
        done = self.podman("exec", *user, self.container, "/usr/bin/python3", "-I", "-c", SCAN, address,
                           *map(str, ports), timeout=300)
        if done.returncode != 0:
            raise RuntimeError(f"{why}; python's connect: exit {done.returncode} {done.stderr.strip()[-300:]}")
        return f"python's connect ({why})", json.loads(done.stdout.strip().splitlines()[-1])

    def dial_first(self):
        """nmap -sT from ARTEX's container to the target's two allowed ports: the open one open, the closed one closed.
        The proxy dials the target before it answers (the SYN gate): a port that answered open while nothing listens
        there is a proxy that accepted first, one that timed out a gate that never answered."""
        how, states = self.scan(self.address, [self.target.port, self.closed])
        want = {str(self.target.port): "open", str(self.closed): "closed"}
        got = {port: states.get(port, "not in the answer") for port in want}
        why = ""
        if got[str(self.closed)] == "open":
            why = "; the closed port answered open: the connection was accepted before the target was dialed"
        elif any(str(state).startswith("filtered") for state in got.values()):
            why = "; no answer (filtered): the firewall or the SYN gate dropped it"
        elif got[str(self.target.port)] != "open":
            why = "; the open port was not reached: the target or the proxy refused it"
        if got != want:  # (dial first's own account of the closed port: a late answer, or a SYN nobody dialed for)
            closed = f"{self.address}:{self.closed}"
            # A dial still under way is recorded when it ends - after PROBE_TIMEOUT at most (CI 16 read at once and
            # said "none" of a dial that got no answer it could take): waited for.
            found = self.wait(lambda: [r for r in jsonl(self.state, "connections-*.jsonl")
                                       if r.get("stage") == "probe" and r.get("destination") == closed],
                              self.DIAL_WAIT, every=0.5)
            dials = [proxy_record(r, 300) for r in found or []]
            why += (f"; the proxy's dials of {closed}: "
                    f"{' | '.join(dials) or f'none within {self.DIAL_WAIT:g} s (it never saw the SYN)'}")
            if any(r.get("failure") == "timed out" for r in found or []):
                why += ("; its dial got no answer: the refusal never reached the proxy's dial (a pasta before "
                        "2025_01_21 resets without ACK - runtime.pasta_rst_text gives it one: is that table loaded?)")
            why += f"; {pasta_version()}"
        return got == want, (f"{how} from ARTEX's container to {self.address}: "
                             f"{', '.join(f'{p}: {s}' for p, s in got.items())} (expected "
                             f"{', '.join(f'{p}: {s}' for p, s in want.items())}){why}")

    def loopback_only_own(self):
        """Review of ARTEX r5 (finding 6): on the pod's loopback ARTEX's user reaches its own ports, the proxy and the
        DNS stub only - the agent's listener (LOOPBACK_PORT) is closed to it (the firewall's reset) and open to root in
        ARTEX's container (it is there); ARTEX's own console port (8787) is open to it."""
        port = self.LOOPBACK_PORT
        how, as_artex = self.scan("127.0.0.1", [port, 8787])
        _, as_root = self.scan("127.0.0.1", [port], root=True)
        mine, own, there = as_artex.get(str(port)), as_artex.get("8787"), as_root.get(str(port))
        ok = mine == "closed" and own == "open" and there == "open"
        why = ("ARTEX's user reached the agent's listener: the loopback's allow-list is missing" if mine == "open" else
               "the agent's listener is not there (root found it " + str(there) + ")" if there != "open" else
               "ARTEX's own console port is not open to it" if own != "open" else
               "" if ok else f"ARTEX's user got {mine} (expected closed: the firewall's reset)")
        return ok, (f"{how}: 127.0.0.1:{port} (the agent's) {mine} to ARTEX's user, {there} to root; 127.0.0.1:8787 "
                    f"(ARTEX's) {own}" + (f" - {why}" if why else ""))

    def not_allowed(self):
        url = f"http://{self.address}:{self.denied.port}/{MARKER}"
        tried = self.podman("exec", self.container, "curl", "-sS", "--max-time", "15", "-o", "/dev/null", "-w",
                            "%{http_code}", url, timeout=120)
        refused = self.wait(lambda: refused_at_the_firewall(self.state, self.address, self.denied.port), 30)
        ok = tried.returncode != 0 and not self.denied.requests() and refused
        return ok, (f"curl from ARTEX's container: exit {tried.returncode} ({tried.stderr.strip()[-200:]}); the "
                    f"target saw {len(self.denied.requests())} requests; the firewall's refusal "
                    f"{'recorded' if refused else 'not recorded'}")

    def restart(self):
        if self.task:
            self.console.pause(self.task)  # (nothing of the task runs on at the resume)
        stopped = self.run_sai("session", "stop", self.name, timeout=300)
        if stopped.returncode != 0:
            return False, f"session stop: {stopped.stderr[-800:]}"
        resumed = self.run_sai("session", "resume", self.name, timeout=900)
        return resumed.returncode == 0, "stopped and resumed" if resumed.returncode == 0 else \
            f"session resume: {(resumed.stdout + resumed.stderr)[-1500:]}"

    def after_restart(self):
        old = self.password
        entry = self.console_entry(other_than=old)
        if not entry:
            return False, "no console with a new password after the resume"
        self.report.secrets.append(entry["password"])
        self.console = Console(entry["url"])
        refused = self.console.login(old)
        status = self.wait(lambda: self.console.login(entry["password"]) == 200, 120)
        found = self.wait(lambda: self.console.findings_with(MARKER), 120, every=5) if status else []
        ok = refused == 401 and bool(status) and bool(found)
        return ok, (f"the old password: {refused}; the new one: {'200' if status else 'refused'}; the finding "
                    f"{'still listed' if found else 'GONE'}")

    def cleanup(self):
        notes = []
        if self.started:
            self.run_sai("session", "stop", self.name, timeout=300)
            # (since 0.2.84 a delete without a terminal keeps ARTEX's data unless told: the check says delete)
            deleted = self.run_sai("session", "delete", self.name, "--yes", "--artex-data", "delete", timeout=300)
            notes.append(f"session delete --artex-data delete: exit {deleted.returncode}"
                         + (f" ({(deleted.stdout + deleted.stderr)[-300:]})" if deleted.returncode else ""))
        for server in (self.target, self.denied, self.model):
            if server is not None:
                with contextlib.suppress(Exception):
                    server.stop()
        left = self.volumes & self.all_volumes() if self.volumes else set()
        if left:
            notes.append(f"left: {', '.join(sorted(left))}")
            for volume in left:
                self.podman("volume", "rm", "--force", volume)
        if self.started and not self.volumes:
            notes.append("ARTEX's data volume (--artex-data session) was never seen")
        ok = bool(self.volumes) and not left and deleted.returncode == 0 if self.started else None
        return ok, "; ".join(notes) or "nothing was started"

    def run(self, facts=None):
        self.report = Report(facts or {})
        try:
            self.step("the target and the model", self.servers)
            self.step("sandbox-ai llm add (the model)", self.register_llm)
            self.step("a session of the preset artex-pentest, mode=all", self.start)
            self.step("the run's pentest-all is for the target only (approvals all --json)", self.profile_scope,
                      needed=False)
            self.step("the console's password logs in", self.log_in)
            self.step("a task for the target (POST /api/tasks)", self.make_task)
            self.step("ARTEX stored a finding (GET /api/exploration/findings)", self.finding)
            self.step("ARTEX's findings export (GET /api/exploration/findings/export)", self.export, needed=False)
            self.step("the target saw ARTEX's request", self.reached, needed=False)
            self.step("the connection proxy logged it (method, URL) as ARTEX's", self.proxied, needed=False)
            self.step("the model's key never in ARTEX (placeholder only)", self.key_stays_out, needed=False)
            self.step("ARTEX's traffic: no key off its inference calls, max_tokens as told", self.artex_traffic,
                      needed=False)
            self.step("nmap -sT from ARTEX: the open port open, the closed one closed (dial first)", self.dial_first,
                      needed=False)
            self.step("a target not on the allow-list is not reached", self.not_allowed, needed=False)
            self.step("ARTEX's user reaches no other listener on the pod's loopback", self.loopback_only_own,
                      needed=False)
            self.step("the session stopped and resumed", self.restart)
            self.step("after the resume: a new password, the finding kept", self.after_restart, needed=False)
        except Abort:
            pass
        finally:
            if self.model:
                self.report.note("The scripted model's requests (ARTEX's agent by the tools it offered)",
                                 summary_lines(self.model.records()))
            self.step("cleanup: the session deleted, ARTEX's volume gone", self.cleanup, needed=False)
        return self.report


# -- the host script (scripts/live_check_artex.sh) ---------------------------------------------------------------

def parse_args(argv):
    parser = argparse.ArgumentParser(prog="scripts/live_check_artex.sh", description=__doc__.split("\n\n")[0])
    parser.add_argument("--llm", metavar="URL", help="a real model's OpenAI-compatible server (e.g. LM Studio on "
                                                     "your network); default: the scripted model of the check")
    parser.add_argument("--model", metavar="NAME", help="its model (needed with --llm)")
    parser.add_argument("--api-key-env", metavar="VARIABLE", help="the variable holding its key, if it needs one "
                                                                  "(kept as a throwaway secret of the check's own)")
    parser.add_argument("--no-build", dest="build", action="store_false",
                        help="never build: the images codex and artex must be there")
    parser.add_argument("--out", type=Path, metavar="DIR", help="the report's folder (default: "
                                                                "~/.local/state/sandbox-ai/live-check/DATE-TIME-artex)")
    args = parser.parse_args(argv)
    if args.llm and not args.model:
        parser.error("--llm needs --model NAME")
    return args


def inside_a_container():
    return any(os.path.exists(p) for p in ("/run/.containerenv", "/.dockerenv", "/sandbox/log"))


def version(command):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"({exc})"
    return ((done.stdout or done.stderr).strip().splitlines() or [f"exit {done.returncode}"])[0]


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if inside_a_container():
        print("live_check_artex: this looks like a container or a sandbox; run it on the host", file=sys.stderr)
        return 2
    if not shutil.which("podman"):
        print("live_check_artex: needs Podman (ARTEX runs in its image)", file=sys.stderr)
        return 2
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    out = (args.out or state / "sandbox-ai" / "live-check" / f"{stamp}-artex").expanduser()
    print(f"sandbox-ai live check of ARTEX's pentest flow -> {out}", flush=True)
    for build, image in (("codex", AGENT_IMAGE), ("artex", IMAGE)):
        there = subprocess.run(["podman", "image", "exists", image], capture_output=True).returncode == 0
        if not there and args.build:
            print(f"  ...   sandbox-ai build {build} (once; this takes a while)", flush=True)
            subprocess.run([str(SAI), "build", build], stdin=subprocess.DEVNULL, timeout=4 * 3600)
            there = subprocess.run(["podman", "image", "exists", image], capture_output=True).returncode == 0
        if not there:
            print(f"live_check_artex: the image {image} is not there: sandbox-ai build {build}", file=sys.stderr)
            return 1
    facts = {"date": stamp, "sandbox-ai": version([str(SAI), "--version"]), "podman": version(["podman", "--version"]),
             "artex": version(["podman", "image", "inspect", "--format",
                               '{{index .Labels "sandbox-ai.artex-commit"}}', IMAGE]),
             "model": f"{args.model} at {args.llm}" if args.llm else "scripted (tests/devtools/artex_flow.py)"}
    root = tempfile.mkdtemp(prefix="af-")  # (short: the session's sockets live below it)
    try:
        report = Flow(root, llm=args.llm, model=args.model, api_key_env=args.api_key_env).run(facts)
    finally:
        shutil.rmtree(root, ignore_errors=True)  # (a container's files in it may be another user's: left to /tmp)
    paths = report.write(out)
    print(f"\n{'pass' if report.ok else 'FAIL: ' + ', '.join(report.failed())}\nreport: {paths[0]}")
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
