#!/usr/bin/env python3
"""An agent as an MCP server (stdio, standard library only): the helper of another agent.

Runs in the helper's own sandbox (`--helper AGENT` on the lead's start): its login, its provider's hosts, its
kits, rules and hooks. The lead calls one tool:

  ask(prompt, continue=false)   the helper does the task in /work and answers with its final message

`ask` runs the agent's non-interactive mode: `claude -p`, `codex exec`, `opencode run`. With `continue` it goes on
in the helper's last conversation. One task at a time (a lock in HOME, whichever connection asks); a task that runs
longer than the limit is stopped, and so is one whose server is stopped (the lead's connection ended: the relay
closes its input and then terminates it). The lead shares /work: Claude reads only its own and the managed settings
and no project MCP servers there (--setting-sources user, --strict-mcp-config), Codex does not trust the folder and
OpenCode reads no project configuration (the launcher sets OPENCODE_DISABLE_PROJECT_CONFIG); Git runs no fsmonitor,
repository hooks or .gitattributes filters (the launcher's GIT_CONFIG_* and GIT_ATTR_SOURCE). The other harnesses
may read their project files in /work (Qwen Code's .qwen, Letta Code's .letta, Goose's .agents/plugins, Pi's .pi, oh-my-pi's .omp).
That makes planting code harder, not impossible: other Git settings in /work/.git/config and the instructions in
/work still reach the helper (docs/guide/mcp.md: helpers, limits).

    python3 agent_mcp.py AGENT [--limit SECONDS] [--skip-permissions]
"""
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time

VERSION = "1.0.0"
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode")
LIMIT = 1800          # seconds a task may run
LOCK = Path(os.environ.get("HOME") or "/root") / ".cache" / "sandbox-ai-helper.lock"
ANSWER_LIMIT = 200 << 10  # characters of an answer; the rest is cut, and the answer says so
# Characters of one tool result: a longer answer comes in parts (answer_part gives the others). Claude Code refuses or
# cuts an MCP result above MAX_MCP_OUTPUT_TOKENS (25,000 tokens by default in its docs); the catalog servers answer in
# parts of this size for the same reason (llm.OPENCODE_TOOL_OUTPUT's note).
PART = 24_000
PROMPT_LIMIT = 256 << 10
WORK = "/work"
# The agents' own switch to work without asking: given only with --skip-permissions, which the launcher passes
# when the lead was started with --dangerously-skip-permissions (the helper's sandbox holds either way).
SKIP = {"claude": ["--dangerously-skip-permissions"], "codex": ["--dangerously-bypass-approvals-and-sandbox"],
        "opencode": [], "hermes": [],  # Hermes' one-shot mode asks nothing
        "opencode2": ["--auto"],  # opencode run --auto: what no rule denies runs without a question
        "dsh": [],  # a variable instead (SKIP_ENV): its headless run reads the mode from the environment
        "qwen": ["--yolo"],
        "goose": [],  # a variable instead (SKIP_ENV): Goose's mode auto
        "openhands": [],  # its task runs without confirmation (nobody could answer)
        "nanobot": [],  # nanobot asks nothing before a tool runs
        "letta": ["--yolo"],
        "pi": [],  # Pi asks before nothing
        "omp": [],  # oh-my-pi's approval mode is yolo: it asks before nothing
        "vibe": ["--auto-approve"],  # its programmatic run asks the approval policy (accept-edits by default)
        "zcode": ["--mode", "yolo"]}  # (its --prompt run is yolo already: said all the same)
# Without it Goose keeps the sandbox's smart_approve, which stops a headless run at its first question.
SKIP_ENV = {"dsh": {"DSH_PERMISSION_MODE": "danger-full-access"}, "goose": {"GOOSE_MODE": "auto"}}
# Agents that read the task on standard input: DSH's headless run takes it as "-" (an argument that starts with "-"
# would be one of its options).
STDIN_PROMPT = {"dsh"}
DSH_PATCH = "/etc/dsh/sandbox-ai.patch.yml"  # dsh.py's PATCH (this module loads no sibling)
# nanobot's one-shot run (nanobot agent --message) works in its own workspace (~/.nanobot/workspace): its --workspace
# would put nanobot's files into the project. So the task says where the project is.
NANOBOT_PROJECT_NOTE = ("(sandbox-ai: the project is /work, shared with the agent that asks you; work there - your "
                        "tools' relative paths start in your own workspace.)\n\n")
NANOBOT_SESSIONS = []  # the helper's nanobot sessions, the newest last ("continue" goes on in it)
NANOBOT_HEADER = "\N{CAT} nanobot"  # nanobot's header line before its answer (its bot_icon and bot_name)

# The MCP revisions this server answers (docs/design/mcp-protocol-2026.md): the handshake era (initialize: the
# client's version when it is one of these, else the newest) and 2026-07-28, stateless (the version and the client's
# capabilities in each request's params._meta; server/discover). The same lines in mcp_demo.py, agent_mcp.py,
# team_board.py, bridge.py and browser_mcp.py (each runs alone; tests/test_mcp_own_servers_revisions.py holds them
# equal).
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MODERN = ("2026-07-28",)
PROTOCOL = LEGACY[0]
META = "io.modelcontextprotocol/"


def negotiated(params):
    """The version of an initialize with PARAMS: the client's when this server knows it, else its newest."""
    asked = params.get("protocolVersion")
    return asked if asked in LEGACY else PROTOCOL


def modern_request(method, params):
    """Whether a request is of 2026-07-28 or later: its version in params._meta (server/discover always is)."""
    meta = params.get("_meta")
    return method == "server/discover" or (method != "initialize" and isinstance(meta, dict)
                                           and META + "protocolVersion" in meta)


def modern_error(params):
    """The JSON-RPC error for a 2026-07-28 request this server cannot serve, or None: its _meta must name the version
    and the client's capabilities (-32602), the version one this server speaks (-32022, with the versions it does)."""
    meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
    version = meta.get(META + "protocolVersion")
    if not isinstance(version, str) or not isinstance(meta.get(META + "clientCapabilities"), dict):
        return {"code": -32602, "message": "Invalid params: a request of MCP 2026-07-28 names its protocolVersion and "
                                           "clientCapabilities in params._meta"}
    if version not in MODERN:
        return {"code": -32022, "message": "Unsupported protocol version",
                "data": {"supported": [*MODERN, *LEGACY], "requested": version[:40]}}
    return None


def modern_result(method, result, server_info, ttl_ms):
    """RESULT of a 2026-07-28 request: its resultType, the server's identity in _meta, the caching hints of a list."""
    result = {"resultType": "complete", **result, "_meta": {META + "serverInfo": server_info}}
    if method in ("tools/list", "server/discover"):
        result.update(ttlMs=ttl_ms, cacheScope="private")
    return result


def tools(agent):
    return [{"name": "ask",
             "description": f"Give {agent} (a helper agent in a sandbox of its own, working in /work) a task; it "
                            "answers with its final message when done. Set continue to go on in its last "
                            "conversation.",
             "inputSchema": {"type": "object", "required": ["prompt"],
                             "properties": {"prompt": {"type": "string", "description": "The task"},
                                            "continue": {"type": "boolean",
                                                         "description": "Go on in the last conversation"}}}},
            {"name": "answer_part",
             "description": f"A part of {agent}'s last answer: one longer than {PART} characters comes in parts, the "
                            "first from ask.",
             "inputSchema": {"type": "object", "required": ["part"],
                             "properties": {"part": {"type": "integer", "minimum": 1,
                                                     "description": "Which part (ask's answer says how many)"}}}}]


def part_of(text, part):
    """PART (from 1) of TEXT in parts of PART characters, with a note of which and how to get the next; TEXT as it is
    when it is one part. ValueError beyond the last."""
    parts = max(1, -(-len(text) // PART))
    if not isinstance(part, int) or isinstance(part, bool) or not 1 <= part <= parts:
        raise ValueError(f"part is a number from 1 to {parts}")
    if parts == 1:
        return text
    more = f": answer_part with part {part + 1} gives the next" if part < parts else ""
    return text[(part - 1) * PART:part * PART] + f"\n[part {part} of {parts} of the answer{more}]"


def command(agent, prompt, resume=False, skip=False, last_message=None, options=()):
    """argv of AGENT's non-interactive run of PROMPT. The prompt is one argument after "--" where the agent takes
    it, so a prompt starting with "-" is never an option. OPTIONS: the agent's own options for the run's LLM server
    (--agent-option: Codex's --profile ...), beside its others."""
    extra = SKIP[agent] if skip else []
    if agent == "codex":
        extra = extra or ["--sandbox", "danger-full-access"]
    extra = [*extra, *options]
    if agent == "claude":
        return ["claude", "-p", "--output-format", "json", "--setting-sources", "user", "--strict-mcp-config",
                *(["--continue"] if resume else []), *extra, "--", prompt]
    if agent == "codex":
        # Codex's own sandbox cannot set up inside sandbox-ai's (as for every Codex the launcher starts): the
        # helper's sandbox is the boundary. exec's own options before its subcommand (resume), the prompt last.
        return ["codex", "exec", "--skip-git-repo-check", *extra,
                *(["--output-last-message", last_message] if last_message else []),
                *(["resume", "--last"] if resume else []), "--", prompt]
    if agent == "opencode":
        return ["opencode", "run", *(["--continue"] if resume else []), *extra, "--", prompt]
    if agent == "opencode2":
        # OpenCode 2's one-shot run (its own server per run: the shared service is off in the sandbox), the prompt
        # after "--"; "continue" goes on in the project's last session.
        return ["opencode2", "run", *(["--continue"] if resume else []), *extra, "--", prompt]
    if agent == "hermes":
        # The prompt as the option's own value (--oneshot=...): one that starts with "-" stays the prompt.
        return ["hermes", *(["--continue"] if resume else []), *extra, "--oneshot=" + prompt]
    if agent == "qwen":
        # The prompt as the option's own value (--prompt=...): one that starts with "-" stays the prompt.
        return ["qwen", *(["--continue"] if resume else []), *extra, "--prompt=" + prompt]
    if agent == "goose":
        # One headless task: goose run, the text as the option's own value (--text=...); "continue" resumes the
        # helper's last session.
        return ["goose", "run", "--quiet", *(["--resume"] if resume else []), *extra, "--text=" + prompt]
    if agent == "openhands":
        # One task without the UI (sandbox-ai's openhands task, the SDK in its process), the text as the option's own
        # value (--text=...); "continue" goes on in the helper's last task conversation.
        return ["openhands", "task", *(["--resume"] if resume else []), *extra, "--text=" + prompt]
    if agent == "nanobot":
        # One task, the text as the option's own value (--message=...); a session of its own per task (nanobot's
        # one-shot default, cli:direct, would go on in every earlier one), the last one again for "continue".
        if not (resume and NANOBOT_SESSIONS):
            NANOBOT_SESSIONS.append(f"sandbox-ai-helper-{time.time_ns()}")
        return ["nanobot", "agent", "--no-markdown", "--session", NANOBOT_SESSIONS[-1], *extra,
                "--message=" + NANOBOT_PROJECT_NOTE + prompt]
    if agent == "letta":
        # One headless task (-p), the prompt after "--"; "continue" goes on in the project's last conversation,
        # else a new one (--new).
        return ["letta", "-p", *([] if resume else ["--new"]), *extra, "--", prompt]
    if agent == "pi":
        # One task in print mode (-p), the prompt after "--" (a leading "@" would make it a file to read: a space
        # keeps it text); "continue" goes on in the project's last session (--continue), else a new one.
        return ["pi", "-p", *(["--continue"] if resume else []), *extra, "--",
                " " + prompt if prompt.startswith("@") else prompt]
    if agent == "omp":
        # As Pi: one task in print mode (-p), the prompt after "--" (a leading "@" would make it a file to read: a
        # space keeps it text); "continue" goes on in the project's last session (--continue), else a new one.
        return ["omp", "-p", *(["--continue"] if resume else []), *extra, "--",
                " " + prompt if prompt.startswith("@") else prompt]
    if agent == "vibe":
        # One headless task (--prompt=...: the text as the option's own value, so one that starts with "-" stays it);
        # "continue" goes on in the folder's last session (--continue), else a new one.
        return ["vibe", *(["--continue"] if resume else []), *extra, "--prompt=" + prompt]
    if agent == "zcode":
        # One headless task (--prompt=...: the text as the option's own value, so one that starts with "-" stays it; mode
        # yolo is its default); "continue" goes on in the folder's last session (--continue), else a new one.
        return ["zcode", *(["--continue"] if resume else []), *extra, "--prompt=" + prompt]
    if agent == "dsh":
        # One headless task, read from standard input (STDIN_PROMPT); headless resumes only a session it is named,
        # so "continue" starts a new task.
        return ["dsh", "headless", "--patch", DSH_PATCH, *extra, "-"]
    raise ValueError(f"unknown agent {agent!r}")


def answer_of(agent, out, last_message=None):
    """The final message of a run: Claude's JSON "result", Codex's last message file, OpenCode's output."""
    if agent == "claude":
        try:
            document = json.loads(out)
        except (ValueError, RecursionError):
            return out.strip()
        if isinstance(document, dict) and isinstance(document.get("result"), str):
            return document["result"]
        return out.strip()
    if agent == "codex" and last_message:
        try:
            text = Path(last_message).read_text(errors="replace").strip()
        except OSError:
            text = ""
        return text or out.strip()
    if agent == "nanobot":
        # What follows nanobot's header line (before it: the notes of its first start).
        lines = out.strip().splitlines()
        marks = [index for index, line in enumerate(lines) if line.strip() == NANOBOT_HEADER]
        return "\n".join(lines[marks[-1] + 1:]).strip() if marks else out.strip()
    return out.strip()


class Helper:
    def __init__(self, agent, limit=LIMIT, skip=False, run=subprocess.Popen, cwd=WORK, lock=None):
        if agent not in AGENTS:
            raise ValueError(f"agent must be one of {', '.join(AGENTS)}")
        self.agent, self.limit, self.skip, self.popen, self.cwd = agent, limit, skip, run, cwd
        self.options = []  # the agent's own options for the run's LLM server (--agent-option)
        self.lock_path = Path(lock or LOCK)
        self.lock = threading.Lock()  # this connection's calls; the file lock holds across connections
        self.process = None  # the task that runs now (its process group ends with this server: end_task)
        self.answer = None   # the last answer, whole: its parts (answer_part)

    def ask(self, prompt, resume=False):
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")
        if len(prompt) > PROMPT_LIMIT:
            raise ValueError(f"the prompt is longer than {PROMPT_LIMIT} characters")
        if not isinstance(resume, bool):
            raise ValueError("continue must be true or false")
        if not self.lock.acquire(blocking=False):
            raise ValueError(f"{self.agent} is busy with another task; ask again when it is done")
        held = None
        try:
            # Every connection gets a server of its own: the agents' one HOME and one workspace are guarded by a
            # lock file, so a second lead (or a reconnect) waits its turn instead of running beside the first.
            self.lock_path.parent.mkdir(parents=True, exist_ok=True)
            held = os.open(self.lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            try:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError(f"{self.agent} is busy with another task; ask again when it is done") from None
            with tempfile.TemporaryDirectory(prefix="helper-") as scratch:
                last = os.path.join(scratch, "last-message.txt") if self.agent == "codex" else None
                argv = command(self.agent, prompt, resume, self.skip, last, self.options)
                given = self.agent in STDIN_PROMPT
                env = {**os.environ, **SKIP_ENV[self.agent]} if self.skip and self.agent in SKIP_ENV else None
                process = self.popen(argv, cwd=self.cwd if os.path.isdir(self.cwd) else None, text=True, env=env,
                                     stdin=subprocess.PIPE if given else subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
                self.process = process
                try:
                    out, err = process.communicate(input=prompt if given else None, timeout=self.limit)
                except subprocess.TimeoutExpired:
                    stop(process)
                    raise ValueError(f"{self.agent} did not finish within {self.limit} s; the task was stopped")
                finally:
                    self.process = None
                text = answer_of(self.agent, out or "", last)
                if process.returncode != 0:
                    detail = (err or "").strip()[-2000:] or text[-2000:]
                    raise ValueError(f"{self.agent} ended with exit status {process.returncode}: {detail}")
        finally:
            if held is not None:
                os.close(held)
            self.lock.release()
        if len(text) > ANSWER_LIMIT:
            text = text[:ANSWER_LIMIT] + f"\n[answer cut at {ANSWER_LIMIT} characters]"
        return text or f"({self.agent} gave no answer)"

    def end_task(self):
        """Stop the task that runs now, with everything it started (its own session): when this server is stopped
        (its connection ended: the relay closes its input, then terminates it), the task must not run on without a
        limit and without the lock in HOME, beside the next connection's task."""
        process = self.process
        if process is not None and process.poll() is None:
            stop(process)

    def handle(self, message):
        """One JSON-RPC message in, the reply (or None for notifications) out."""
        method, ident = message.get("method"), message.get("id")
        if ident is None:
            return None
        params = message.get("params")
        params = params if isinstance(params, dict) else {}
        info = {"name": f"sandbox-ai-helper-{self.agent}", "version": VERSION}
        modern = modern_request(method, params)
        if modern and modern_error(params):
            return {"jsonrpc": "2.0", "id": ident, "error": modern_error(params)}
        if method == "initialize":
            result = {"protocolVersion": negotiated(params), "capabilities": {"tools": {}}, "serverInfo": info}
        elif method == "server/discover":
            result = {"supportedVersions": [*MODERN, *LEGACY], "capabilities": {"tools": {}}}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": tools(self.agent)}
        elif method == "tools/call":
            arguments = params.get("arguments") or {}
            try:
                if params.get("name") not in ("ask", "answer_part"):
                    raise ValueError(f"Unknown tool: {params.get('name')}")
                if not isinstance(arguments, dict):
                    raise ValueError("arguments must be an object")
                if params.get("name") == "answer_part":
                    if self.answer is None:
                        raise ValueError("no answer yet: ask first")
                    text, failed = part_of(self.answer, arguments.get("part")), False
                else:
                    self.answer = self.ask(arguments.get("prompt"), arguments.get("continue", False))
                    text, failed = part_of(self.answer, 1), False
            except (OSError, ValueError) as exc:
                text, failed = str(exc), True
            result = {"content": [{"type": "text", "text": text}], "isError": failed}
        else:
            return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"Method not found: {method}"}}
        return {"jsonrpc": "2.0", "id": ident, "result": modern_result(method, result, info, 3600000)
                if modern else result}

    def serve(self, stdin=sys.stdin, stdout=sys.stdout):
        """stdio transport: one JSON-RPC message per line. Calls are answered in turn (a second task while one
        runs would be refused anyway)."""
        for line in stdin:
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except (ValueError, RecursionError):
                reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            else:
                reply = self.handle(message) if isinstance(message, dict) else {
                    "jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
            if reply is not None:
                stdout.write(json.dumps(reply) + "\n")
                stdout.flush()


def stop(process):
    """End PROCESS with everything it started (it leads its own session)."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except (ProcessLookupError, PermissionError):
            break
        try:
            process.wait(timeout=5)
            break
        except subprocess.TimeoutExpired:
            continue


def main(argv):
    if not argv or argv[0] not in AGENTS:
        print(f"usage: agent_mcp.py {{{','.join(AGENTS)}}} [--limit SECONDS] [--skip-permissions] "
              "[--agent-option WORD]...", file=sys.stderr)
        return 2
    agent, rest, limit, skip, options = argv[0], argv[1:], LIMIT, False, []
    while rest:
        if rest[0] == "--limit" and len(rest) > 1 and rest[1].isdigit() and 0 < int(rest[1]) <= 86400:
            limit, rest = int(rest[1]), rest[2:]
        elif rest[0] == "--skip-permissions":
            skip, rest = True, rest[1:]
        elif rest[0] == "--agent-option" and len(rest) > 1:
            options, rest = [*options, rest[1]], rest[2:]
        else:
            print(f"agent_mcp.py: unknown argument {rest[0]!r}", file=sys.stderr)
            return 2
    helper = Helper(agent, limit, skip)
    helper.options = options

    def ended(signum, _frame):
        helper.end_task()
        raise SystemExit(128 + signum)  # (the lock in HOME is given back by ask's finally)
    for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(signum, ended)
    helper.serve()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
