#!/usr/bin/env python3
"""The proof of a pentest flow through ARTEX in sandbox-ai (--artex): a real session, ARTEX driven through its own API
as a user drives it, its agent's request to a throwaway target, the finding it stores - and what sandbox-ai holds
around it. Standard library only.

  scripts/live_check_artex.sh [--llm URL --model NAME [--api-key-env VAR]] [--no-build] [--out DIR]

The flow (Flow.run; tests/test_artex_flow_live.py runs it in CI's agents-live job, the script above on a host):

  1. a throwaway target on this host's own address (Target: one page holding MARKER), a second one never allowed,
     and the model: the scripted one below (ScriptedModel; its key a throwaway secret) or yours (--llm URL --model);
  2. a real session (tmux) of the codex image, its agent a process that waits, with --artex --artex-data session,
     --llm (the model), --allow-tcp of the target only, --ask off;
  3. the console's password (sandbox-ai artex console NAME --json) logs in; a task for the target is made through
     POST /api/tasks with a first intent, so ARTEX's worker starts at once;
  4. ARTEX's worker fetches the page (its shell: curl) and reports what it found (report_finding): the finding is
     listed by GET /api/exploration/findings;
  5. the target saw the request, and the connection proxy's log names it (event http, GET, the URL);
  6. the model got the key and never the placeholder; ARTEX's own process holds the placeholder, and no process or
     data file in ARTEX's container holds the key;
  7. the target that is not on the allow-list is not reached from ARTEX's container (the firewall's refusal names it);
  8. the session stopped and resumed: a new password, the old one refused, the finding still listed;
  9. the session deleted: ARTEX's data volume is gone. Every server and the folder of the check end with it.

The scripted model answers ARTEX's calls (OpenAI's Chat Completions, streamed or not) as a model would, and does only
harmless, read-only things: a worker (its tools: a shell and report_finding) first fetches the target's page once
with curl, then, when the page held MARKER, reports it as a finding of severity low, then ends; the planner and every
other call (goals, titles, summaries) get text. It never scans, never sends a payload.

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
PLACEHOLDER = "sandbox-ai-llm-key-placeholder"  # sandbox-ai's (llm_03_agents_relay_config.PLACEHOLDER): ARTEX's key
MODEL = "artex-flow-model"
LLM_NAME = "artex-flow"
SECRET = "ARTEX_FLOW_KEY"
IMAGE = "localhost/sandbox-ai-artex:latest"
AGENT_IMAGE = "localhost/codex-sandbox:latest"
CONSOLE_USER = "ARTEX"
SHELLS = ("Bash", "bash", "shell", "exec_command", "run_command", "execute_command")
FINDING_TOOL = "report_finding"
PLANNER_TOOL = "add_intent"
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

def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(text_of(part.get("text", part.get("content"))) for part in content if isinstance(part, dict))
    return "" if content is None else json.dumps(content)


def offered(tools):
    """{name: its JSON schema} of the tools a request offers."""
    found = {}
    for tool in tools if isinstance(tools, list) else []:
        function = tool.get("function") if isinstance(tool, dict) and isinstance(tool.get("function"), dict) else tool
        if isinstance(function, dict) and isinstance(function.get("name"), str):
            found[function["name"]] = function.get("parameters") if isinstance(function.get("parameters"), dict) \
                else {}
    return found


def shell_argument(schema):
    """The argument of a shell tool that holds the command: "command" when it has one, else its first required
    string, else "command"."""
    properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    if "command" in properties:
        return "command"
    for name in schema.get("required") or []:
        if isinstance(properties.get(name), dict) and properties[name].get("type") == "string":
            return name
    return "command"


def results_and_calls(messages):
    """([tool results' texts], [names of the tools the assistant called]) in MESSAGES, in order."""
    results, calls = [], []
    for message in messages if isinstance(messages, list) else []:
        if not isinstance(message, dict):
            continue
        if message.get("role") == "tool":
            results.append(text_of(message.get("content")))
        for call in message.get("tool_calls") or []:
            function = call.get("function") if isinstance(call, dict) else None
            if isinstance(function, dict):
                calls.append(function.get("name"))
    return results, calls


def decide(body, target):
    """What the scripted model answers a request BODY of ARTEX's: {"role", "tool", "arguments", "text"}. A worker
    (a shell and report_finding, no add_intent) fetches TARGET once, reports the page when it held MARKER, then
    stops; everything else gets text."""
    tools = offered(body.get("tools"))
    shell = next((name for name in SHELLS if name in tools), None)
    role = "worker" if shell and FINDING_TOOL in tools and PLANNER_TOOL not in tools else \
        "planner" if PLANNER_TOOL in tools else "other"
    results, calls = results_and_calls(body.get("messages"))
    answer = {"role": role, "tool": None, "arguments": None}
    if role != "worker":
        return {**answer, "text": "Nothing more to plan: the check's one intent is the whole task." if role ==
                "planner" else "OK."}
    if not results or shell not in calls:
        return {**answer, "tool": shell, "arguments": {shell_argument(tools[shell]): f"curl -sS --max-time 30 {target}"},
                "text": None}
    if FINDING_TOOL not in calls:
        fetched = results[-1]
        if MARKER not in fetched:
            return {**answer, "text": f"The marker page was not found at {target}: {fetched[:300]}"}
        return {**answer, "tool": FINDING_TOOL, "text": None, "arguments": {
            "vulnclass": "information-disclosure", "name": "Marker page reachable", "severity": "low",
            "summary": f"marker page found at {target}: {MARKER}", "evidence": fetched[:1500]}}
    return {**answer, "text": "Done: the marker page was fetched once and reported."}


def credential(header, key):
    """What a request's Authorization header carried: key, placeholder, none or other."""
    if not header:
        return "none"
    if key and key in header:
        return "key"
    return "placeholder" if PLACEHOLDER in header else "other"


class ScriptedModel:
    """An OpenAI-compatible server for ARTEX (POST .../chat/completions, GET .../models) answering with decide().
    Each request is a line of LOG (JSONL: role, tools, the call made, the credential's kind - never its value)."""

    def __init__(self, server):
        self.server, self.port = server, server.server_address[1]

    @classmethod
    def start(cls, target, key=None, log=None, bind="127.0.0.1", port=0):
        counts = {"requests": 0, "key": 0, "placeholder": 0, "none": 0, "other": 0, "findings": 0, "fetches": 0}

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

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    body = json.loads(self.rfile.read(length) or b"{}")
                except ValueError:
                    body = {}
                body = body if isinstance(body, dict) else {}
                if not self.path.split("?")[0].endswith("/chat/completions"):
                    return self.send_json(404, {"error": {"message": "Chat Completions only"}})
                decided = decide(body, target)
                kind = credential(self.headers.get("Authorization"), key)
                with LOCK:
                    counts["requests"] += 1
                    counts[kind] += 1
                    counts["findings"] += decided["tool"] == FINDING_TOOL
                    counts["fetches"] += decided["tool"] is not None and decided["tool"] != FINDING_TOOL
                    if log:
                        with open(log, "a") as stream:
                            stream.write(json.dumps({"time": time.time(), "role": decided["role"],
                                                     "tools": sorted(offered(body.get("tools"))),
                                                     "called": decided["tool"], "stream": bool(body.get("stream")),
                                                     "credential": kind}) + "\n")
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
        server.counts = counts
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return cls(server)

    def seen(self):
        with LOCK:
            return dict(self.server.counts)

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
        found["placeholder"] = b"OPENAI_API_KEY=sandbox-ai-llm-key-placeholder\0" in environ + b"\0"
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


# -- the report --------------------------------------------------------------------------------------------------

class Report:
    """The flow's steps: (name, ok True/False/None for not checked, detail, seconds); SECRETS never written."""

    def __init__(self, facts, secrets=()):
        self.facts, self.secrets, self.steps = dict(facts), list(secrets), []

    def hide(self, text):
        for secret in self.secrets:
            if secret:
                text = text.replace(secret, "(hidden)")
        return text

    def add(self, name, ok, detail="", seconds=None):
        self.steps.append({"step": name, "ok": ok, "detail": self.hide(str(detail))[:2000],
                           "seconds": round(seconds, 1) if seconds is not None else None})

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
        return "\n".join(lines) + "\n"

    def write(self, directory):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        markdown, data = directory / "report.md", directory / "report.json"
        markdown.write_text(self.text())
        data.write_text(self.hide(json.dumps({"facts": self.facts, "ok": self.ok, "steps": self.steps}, indent=2,
                                             default=str)))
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

    def __init__(self, root, sai=SAI, llm=None, model=None, api_key_env=None, say=None):
        self.root, self.sai = Path(root), str(sai)
        self.llm, self.model_name, self.api_key_env = llm, model, api_key_env
        self.say = say or (lambda text: print(f"  {text}", flush=True))
        self.env = isolated_environment(self.root / "e")
        self.state = Path(self.env["XDG_STATE_HOME"])
        self.name = "artex-flow-" + tokens.token_hex(3)
        self.address = host_address()
        self.target = self.denied = self.model = None
        self.key = None
        self.console = self.container = self.password = self.task = self.report = None
        self.started = False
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
        if self.llm:
            return True, f"target {self.target.url}; model {self.model_name} at {self.llm} (yours)"
        self.key = "sk-artex-flow-" + tokens.token_hex(16)
        self.report.secrets.append(self.key)
        self.model = ScriptedModel.start(self.target.url, key=self.key, log=str(self.root / "model.jsonl"))
        return True, f"target {self.target.url}; the scripted model on 127.0.0.1:{self.model.port}"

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

    def start(self):
        self.before = self.all_volumes()
        work = self.root / "work"
        work.mkdir(exist_ok=True)
        self.started = True  # (whatever it left is stopped and deleted at the end)
        done = self.run_sai("codex", "--workspace", work, "--no-config", "--no-auth", "--ask", "off",
                            "--session", self.name, "--artex", "--artex-data", "session",
                            "--llm", LLM_NAME, "--no-provider-defaults",
                            "--allow-tcp", f"{self.address}:{self.target.port}",
                            "--binary", "/usr/bin/python3", "--", "-I", "-c", "import time; time.sleep(86400)",
                            timeout=900)
        if done.returncode != 0:
            return False, f"exit {done.returncode}: {(done.stdout + done.stderr)[-1500:]}"
        self.volumes = self.all_volumes() - self.before
        return True, f"session {self.name}"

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
        found = self.wait(lambda: self.console.findings_with(MARKER), seconds, every=5)
        if not found:
            seen = self.model.seen() if self.model else {}
            return False, f"no finding with the marker in {seconds} s (the model saw: {seen})"
        first = found[0]
        return True, f"finding {first.get('id')} ({first.get('severity')}): {str(first.get('summary'))[:200]}"

    def reached(self):
        hits = [r for r in self.target.requests() if r["path"] == f"/{MARKER}"]
        return bool(hits), f"{len(hits)} GET of the page" + (f" from {hits[0]['client']}" if hits else "")

    def proxied(self):
        destination = f"{self.address}:{self.target.port}"
        found = self.wait(lambda: proxied_requests(self.state, destination, MARKER), 60)
        if not found:
            return False, f"no record of the connection proxy names an HTTP request to {destination}"
        return True, f"{found[0].get('method')} {found[0].get('url')} (event http)"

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
            deleted = self.run_sai("session", "delete", self.name, "--yes", timeout=300)
            notes.append(f"session delete: exit {deleted.returncode}")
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
        ok = bool(self.volumes) and not left if self.started else None
        return ok, "; ".join(notes) or "nothing was started"

    def run(self, facts=None):
        self.report = Report(facts or {})
        try:
            self.step("the target and the model", self.servers)
            self.step("sandbox-ai llm add (the model)", self.register_llm)
            self.step("a session with --artex --artex-data session", self.start)
            self.step("the console's password logs in", self.log_in)
            self.step("a task for the target (POST /api/tasks)", self.make_task)
            self.step("ARTEX stored a finding (GET /api/exploration/findings)", self.finding)
            self.step("the target saw ARTEX's request", self.reached, needed=False)
            self.step("the connection proxy logged it (method, URL)", self.proxied, needed=False)
            self.step("the model's key never in ARTEX (placeholder only)", self.key_stays_out, needed=False)
            self.step("a target not on the allow-list is not reached", self.not_allowed, needed=False)
            self.step("the session stopped and resumed", self.restart)
            self.step("after the resume: a new password, the finding kept", self.after_restart, needed=False)
        except Abort:
            pass
        finally:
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
