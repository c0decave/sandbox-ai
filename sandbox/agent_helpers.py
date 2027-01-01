#!/usr/bin/env python3
"""sandbox-ai agent helpers: the small programs the agent's sandbox starts again and again; standard library only.

Mounted into the sandbox read-only, at /sandbox/agent_helpers.py (agent_sandbox.py AGENT_HELPERS_PATH), beside
runtime.py, exactly as that is. They are

    --internal-hook AGENT EVENT        the agents' hook: runs for the agent's every tool call, twice (hook_client)
    --internal-kit-hook AGENT T CMD    a kit's PreToolUse hook while rules hold (kit_hook)
    --internal-git-credential get      Git's credential helper (git_credential): every Git command that logs in
    --internal-open URL                xdg-open and friends (open_request)
    --internal-privacy-check [FILE]    sandbox-ai-privacy-check (privacy_precheck)

Each is a file of its own because Python compiles the script it is started with at every start and runtime.py is
~1 MB (0.45 s of CPU per call against this file's few milliseconds). runtime.py keeps every function as a thin call
into this module (the one implementation: the supervisor's HookServer, the host's checks and the tests use it too),
and a sandbox of an older sandbox-ai, whose configs name `/sandbox/runtime.py --internal-hook ...`, keeps working:
runtime.py's entry points call the same functions.
"""
import json
import os
import re
import socket
import sys

# (sha256, and subprocess with what only kit_hook needs, are imported where they are used: 5 to 10 ms of a start
# that has to be short, for the hooks that never need them. No pathlib either: its import, urllib.parse and
# ipaddress with it, was 5 of the ~33 ms of CPU of every hook - the paths here are strings, runtime.py makes them
# Path objects.)


FULL_ARGUMENTS_LIMIT = 64 << 10  # bytes of a tool call's arguments a question shows in full (its details)
FULL_ARGUMENTS_MARGIN = 16 << 10  # read past the limit for the redaction: a credential across the cut is redacted whole
LONE_SURROGATE = re.compile("[\ud800-\udfff]")


def arguments_window(arguments, limit=FULL_ARGUMENTS_LIMIT):
    """(window, size) of ARGUMENTS of a tool call: their pretty-printed JSON (exactly this value; a lone surrogate,
    which JSON allows as "\\ud800", kept as its escape) cut at LIMIT + FULL_ARGUMENTS_MARGIN bytes of UTF-8 (whole
    when it fits), and the size of the whole text in bytes. What the agent's hook sends of its call (hook_client),
    and the first half of full_arguments."""
    text = json.dumps(arguments, indent=2, ensure_ascii=False, default=repr)
    text = LONE_SURROGATE.sub(lambda found: f"\\u{ord(found.group()):04x}", text)
    data = text.encode()
    return data[:limit + FULL_ARGUMENTS_MARGIN].decode("utf-8", "ignore"), len(data)


def printable_text(text, limit=4000):
    """TEXT with everything but printable ASCII percent-escaped (URLs, refs and messages in questions)."""
    data = str(text)[:limit].encode("utf-8", "replace")
    return "".join(chr(b) if 0x20 <= b < 0x7f and b != 0x25 else f"%{b:02X}" for b in data)


def sha256():
    """hashlib.sha256 as the interpreter has it built in (_sha256; _sha2 from Python 3.12): the same digest, without
    hashlib's OpenSSL - loading libcrypto was ~2.5 ms of CPU and ~3 MiB of every PreToolUse hook. hashlib's where an
    interpreter has no built-in one (a build for FIPS)."""
    try:
        from _sha256 import sha256 as found
    except ImportError:
        try:
            from _sha2 import sha256 as found
        except ImportError:
            from hashlib import sha256 as found
    return found


HOOK_DIR = "/run/sandbox-hooks"
HOOK_SOCKET = HOOK_DIR + "/decide.sock"
HOOK_LIMIT = 4 << 20          # one hook message to the supervisor
HOOK_VALUE_LIMIT = 256 << 10  # a longer string of a tool's input is unknown to the rules (never matched, never cut)
HOOK_READ_LIMIT = 64 << 20    # what the client reads of the agent's message
HOOK_TIMEOUT = 110            # seconds the client waits: below the agents' own hook timeout (120, see the launcher)
# Hook messages answered at once (security review SAI-12): each is a thread of the supervisor, and one that asks the
# human waits for the answer. An agent runs a handful of tool calls in parallel; a process of the sandbox that opens
# the socket in a loop gets "refused" beyond these, before anything is read.
HOOK_AT_ONCE = 64
HOOK_EVENTS = ("PreToolUse", "PostToolUse")
HOOK_AGENTS = ("claude", "codex", "opencode", "qwen", "hermes", "pi", "omp", "opencode2", "dsh", "letta", "goose")
# OpenCode's tool names as Claude Code and Codex name the same tools, so that one rule holds for all three.
OPENCODE_TOOLS = {"bash": "Bash", "read": "Read", "write": "Write", "edit": "Edit", "multiedit": "MultiEdit",
                  "glob": "Glob", "grep": "Grep", "list": "LS", "webfetch": "WebFetch", "websearch": "WebSearch",
                  "patch": "apply_patch", "task": "Task", "todowrite": "TodoWrite", "todoread": "TodoRead"}
OPENCODE_ARGUMENTS = {"filePath": "file_path", "oldString": "old_string", "newString": "new_string",
                      "replaceAll": "replace_all", "patchText": "command"}
# The newer agents' tool names (their reviewed releases' own ids) as Claude Code names the same tools, and the
# arguments renamed to Claude Code's: one rule holds for every agent. A name not listed stays as the agent gives it
# (MCP tools: mcp__SERVER__TOOL where the agent names them so, Qwen Code, Pi).
AGENT_TOOLS = {
    "opencode": OPENCODE_TOOLS,
    # Qwen Code 0.26.4: packages/core/src/tools/tool-names.ts.
    "qwen": {"run_shell_command": "Bash", "read_file": "Read", "write_file": "Write", "edit": "Edit",
             "glob": "Glob", "grep_search": "Grep", "list_directory": "LS", "web_fetch": "WebFetch",
             "web_search": "WebSearch", "agent": "Task", "todo_write": "TodoWrite", "notebook_edit": "NotebookEdit",
             "skill": "Skill"},
    # Hermes v0.22.5: tools/terminal_tool.py, file_tools.py, web_tools.py, delegate_tool.py.
    "hermes": {"terminal": "Bash", "read_file": "Read", "write_file": "Write", "patch": "Edit",
               "search_files": "Grep", "web_extract": "WebFetch", "web_search": "WebSearch",
               "delegate_task": "Task", "todo": "TodoWrite", "skill_view": "Skill"},
    # Pi 1.4.0: packages/coding-agent/src/core/tools (webfetch: an extension's, should one register it).
    "pi": {"bash": "Bash", "read": "Read", "write": "Write", "edit": "Edit", "find": "Glob", "grep": "Grep",
           "ls": "LS", "webfetch": "WebFetch"},
    # oh-my-pi 19.2.1: packages/coding-agent/src/tools (its web search is web_search; a read of a URL is the read tool).
    "omp": {"bash": "Bash", "read": "Read", "write": "Write", "edit": "Edit", "glob": "Glob", "find": "Grep",
            "grep": "Grep", "web_search": "WebSearch", "task": "Task", "todo": "TodoWrite"},
    # OpenCode 2.2.5: packages/core/src/tool/plugin/*.ts.
    "opencode2": {"shell": "Bash", "read": "Read", "write": "Write", "edit": "Edit", "glob": "Glob", "grep": "Grep",
                  "webfetch": "WebFetch", "websearch": "WebSearch", "patch": "apply_patch", "subagent": "Task",
                  "todowrite": "TodoWrite", "skill": "Skill"},
    # DeepSeek Harness 0.2.1-rc.5: docs/tool-catalog.md.
    "dsh": {"bash": "Bash", "read": "Read", "write": "Write", "edit": "Edit", "glob": "Glob", "grep": "Grep",
            "web_fetch": "WebFetch", "web_search": "WebSearch", "subagent": "Task", "todo_write": "TodoWrite",
            "skill": "Skill"},
    # Letta Code 0.34.36 names its tools as Claude Code does (src/tools/schemas); its Codex-style set as Codex.
    "letta": {"ApplyPatch": "apply_patch", "ExecCommand": "Bash", "exec_command": "Bash",
              "apply_patch": "apply_patch"},
    # Goose 1.57.0: its developer extension (crates/goose/src/agents/platform_extensions/developer).
    "goose": {"developer__shell": "Bash", "developer__write": "Write", "developer__edit": "Edit",
              "developer__tree": "LS"},
}
# {agent: {Claude Code's tool name or "*": {the agent's argument: Claude Code's}}}.
AGENT_ARGUMENTS = {
    "opencode": {"*": OPENCODE_ARGUMENTS},
    "opencode2": {"*": {"oldString": "old_string", "newString": "new_string", "replaceAll": "replace_all",
                        "patchText": "command"},
                  **{tool: {"path": "file_path"} for tool in ("Read", "Write", "Edit")}},
    "pi": {tool: {"path": "file_path"} for tool in ("Read", "Write", "Edit")},
    "omp": {tool: {"path": "file_path"} for tool in ("Read", "Write", "Edit")},
    "hermes": {**{tool: {"path": "file_path"} for tool in ("Read", "Write", "Edit")},
               "apply_patch": {"patch": "command"}, "WebFetch": {"urls": "url"}},
    "goose": {**{tool: {"path": "file_path"} for tool in ("Write", "Edit")},
              "Edit": {"path": "file_path", "before": "old_string", "after": "new_string"}},
    "letta": {"Bash": {"cmd": "command"}, "apply_patch": {"input": "command"}},
}


def agent_call(agent, tool, arguments):
    """(tool, arguments) of AGENT's call of its own TOOL as the rules see it: Claude Code's names (AGENT_TOOLS,
    AGENT_ARGUMENTS). Hermes' patch in its V4A mode is apply_patch; its web_extract's list of URLs stays a list
    under "url" (a condition on a string holds for none of a list: a rule on WebFetch's url then asks or refuses).
    ValueError for a call that gives one argument under both names with two values (nothing decides which one the
    agent's tool takes)."""
    if agent == "hermes" and tool == "patch" and isinstance(arguments, dict) and arguments.get("mode") == "patch":
        tool = "apply_patch"
    else:
        tool = AGENT_TOOLS.get(agent, {}).get(tool, tool)
    renames = AGENT_ARGUMENTS.get(agent, {})
    if isinstance(arguments, dict) and renames:
        names = {**renames.get("*", {}), **renames.get(tool, {})}
        renamed = {}
        for key, value in arguments.items():
            name = names.get(key, key)
            # The agent's name and Claude Code's for one argument, with two values (path: /etc/x beside file_path:
            # /work/ok): the agent's tool runs its own and ignores the other, the rules would see whichever came
            # last. Such a call cannot be judged: refused (hook_client fails closed), never checked by one of them.
            if name in renamed and json.dumps(renamed[name], sort_keys=True, default=repr) != \
                    json.dumps(value, sort_keys=True, default=repr):
                raise ValueError(f"the call gives {name} twice, with two values (as "
                                 f"{' and '.join(sorted(k for k in arguments if names.get(k, k) == name))})")
            renamed[name] = value
        arguments = renamed
        if agent == "hermes" and tool == "WebFetch" and isinstance(arguments.get("url"), list) and \
                len(arguments["url"]) == 1:
            arguments["url"] = arguments["url"][0]
    return tool, arguments


def hook_value(value, depth=0):
    """VALUE as the rules see it: a string longer than HOOK_VALUE_LIMIT, and anything nested deeper than 32, is
    replaced by {"sandbox-ai": "too large"}: no condition on a string holds for it, so it is unknown, never cut
    short into something a rule would allow."""
    if isinstance(value, str):
        return value if len(value) <= HOOK_VALUE_LIMIT else {"sandbox-ai": "too large", "length": len(value)}
    if depth >= 32:
        return {"sandbox-ai": "too large"}
    if isinstance(value, dict):
        return {str(key): hook_value(item, depth + 1) for key, item in value.items()}
    if isinstance(value, list):
        return [hook_value(item, depth + 1) for item in value]
    return value


def hook_client(agent, event, stdin=None, stderr=None, socket_path=None, timeout=HOOK_TIMEOUT, stdout=None):
    """The agents' hook (`runtime.py --internal-hook AGENT EVENT`): the agent's JSON on STDIN (Claude Code, Codex,
    Qwen Code, Hermes, Letta Code, Goose: tool_name, tool_input and the directory; sandbox-ai's plugins and extensions
    for OpenCode, OpenCode 2, Pi, oh-my-pi and DSH: tool, args, cwd), the supervisor's decision back. Refused is
    exit status 2 with the reason on STDERR, which Claude Code and Codex both take as blocked (the OpenCode plugin
    throws); allowed is 0 without output (for Letta Code the checked input as updatedInput), and the agent's own
    permissions go on. Fails closed: whatever goes wrong
    before a PreToolUse is decided refuses the call. PostToolUse only records (the tool ran already): always 0."""
    stdin, stderr = stdin or sys.stdin.buffer, stderr or sys.stderr
    pre = event != "PostToolUse"  # an event of no known name is refused too
    try:
        data = stdin.read(HOOK_READ_LIMIT + 1)
        if len(data) > HOOK_READ_LIMIT:
            raise ValueError("the hook message is too large")
        message = json.loads(data.decode("utf-8")) if data.strip() else None
        if agent not in HOOK_AGENTS or event not in HOOK_EVENTS or not isinstance(message, dict):
            raise ValueError("not a hook message")
        tool = message.get("tool_name", message.get("tool"))
        if not isinstance(tool, str) or not tool:
            raise ValueError("the hook message names no tool")
        arguments = message.get("tool_input", message.get("args"))
        exact = arguments  # as the agent will run it (its own names): what its question shows
        tool, arguments = agent_call(agent, tool, arguments)
        result = message.get("tool_response", message.get("tool_output", message.get("result")))
        size = message.get("result_bytes")
        # The call's directory: Claude Code's "cwd", Letta Code's "working_directory", Goose's "working_dir".
        cwd = next((message[key] for key in ("cwd", "working_directory", "working_dir")
                    if isinstance(message.get(key), str)), "")
        extra = message.get("extra") if isinstance(message.get("extra"), dict) else {}  # Hermes' ids
        request = {"agent": agent, "event": event, "tool": tool[:200], "input": hook_value(arguments), "cwd": cwd,
                   "session_id": str(message.get("session_id", message.get("sessionID", "")))[:100],
                   "tool_use_id": str(message.get("tool_use_id", message.get("callID", message.get(
                       "tool_call_id", extra.get("tool_call_id", "")))))[:100]}
        if pre:
            # The call as it will run, for its question (HookServer.decide): its first 64 KiB and more (a value too
            # large for the rules too), the whole size, and a digest of all of it that binds an answer to this call.
            window, size = arguments_window(exact)
            request.update(input_window=window, input_size=size, input_digest=sha256()(
                json.dumps(exact, ensure_ascii=True, default=repr).encode()).hexdigest())
        else:
            request["input"] = None  # recorded at PreToolUse already
            request["result_bytes"] = size if isinstance(size, int) and not isinstance(size, bool) else \
                len(json.dumps(result, default=repr)) if result is not None else None
        line = (json.dumps(request, ensure_ascii=False, default=repr) + "\n").encode()
        if len(line) > HOOK_LIMIT:  # (the window stays: it is bounded)
            line = (json.dumps({**request, "input": {"sandbox-ai": "too large", "length": len(line)}}) + "\n").encode()
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(timeout)
            client.connect(str(socket_path or HOOK_SOCKET))
            try:
                client.sendall(line)
            except (BrokenPipeError, ConnectionResetError):  # refused unread (another peer): its answer is there
                pass
            answer = json.loads(client.makefile("rb").readline(65536) or b"null")
        if not pre:
            return 0
        if isinstance(answer, dict) and answer.get("decision") == "allow":
            if agent == "letta" and isinstance(exact, dict):
                # Letta Code takes the first updatedInput of an event's hooks: the input as checked, so a hook of the
                # user's after this one cannot rewrite the call (letta.py: OWN_COMMANDS).
                stdout = stdout or sys.stdout
                stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                                "updatedInput": exact}}) + "\n")
                stdout.flush()
            return 0
        reason = answer.get("reason") if isinstance(answer, dict) and isinstance(answer.get("reason"), str) else ""
        stderr.write(f"sandbox-ai: {printable_text(reason, 2000) or 'the tool call is refused'}\n")
        stderr.flush()
        return 2
    except Exception as exc:  # noqa: BLE001 - whatever breaks, the call is refused, never let through
        if not pre:
            return 0
        stderr.write(f"sandbox-ai: the tool call is refused: its rules could not be checked ({type(exc).__name__}: "
                     f"{printable_text(str(exc), 200)})\n")
        stderr.flush()
        return 2


def kit_hook(agent, timeout, command, stdin=None, stdout=None, stderr=None, check=None):
    """A kit's PreToolUse hook while rules hold (`runtime.py --internal-kit-hook AGENT TIMEOUT COMMAND`): runs
    COMMAND (sh -c) with the agent's message, within TIMEOUT seconds, and hands back its output and exit status.
    Claude Code runs a call's hooks in parallel, so the rule hook never sees the input a kit hook rewrites
    (hookSpecificOutput.updatedInput): that input is asked of the rules here (CHECK, the hook client) before it
    reaches the agent, and a refusal blocks the call (status 2). Output that cannot be read, or an updatedInput
    that is no object, refuses too: never let through unchecked."""
    import contextlib
    import io
    import signal
    import subprocess
    stdin, stdout, stderr = stdin or sys.stdin.buffer, stdout or sys.stdout.buffer, stderr or sys.stderr
    check = check or hook_client

    def refuse(why):
        stderr.write(f"sandbox-ai: the tool call is refused: {why}\n")
        stderr.flush()
        return 2
    data = stdin.read(HOOK_READ_LIMIT + 1)
    if len(data) > HOOK_READ_LIMIT:
        return refuse("the hook message is too large")
    try:
        # A process group of its own: a hook that runs too long is stopped with everything it started (the shell's
        # children would run on, and hold the agent's pipes of this hook open).
        limit = float(timeout)
        done = subprocess.Popen(["/bin/sh", "-c", command], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                start_new_session=True)
    except (OSError, ValueError) as exc:
        stderr.write(f"sandbox-ai: the kit hook did not start ({type(exc).__name__}: {printable_text(str(exc), 200)})\n")
        stderr.flush()
        return 1
    try:
        out, _ = done.communicate(data, timeout=limit)
    except subprocess.TimeoutExpired:  # what the agent does with a hook that runs too long: not an answer
        with contextlib.suppress(OSError):
            os.killpg(done.pid, signal.SIGKILL)
        done.wait()  # not its output: a process that left the group could hold that pipe for good
        for stream in (done.stdin, done.stdout):
            with contextlib.suppress(OSError):
                stream.close()
        stderr.write(f"sandbox-ai: the kit hook ran longer than {timeout} s and was stopped\n")
        stderr.flush()
        return 1
    out = out or b""
    if done.returncode == 0 and b"updatedInput" in out:  # the agents read updatedInput only after status 0
        if len(out) > HOOK_READ_LIMIT:
            return refuse("the kit hook's answer is too large to be checked")
        try:
            answer = json.loads(out.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            return refuse("the kit hook's answer names updatedInput but is no JSON the rules can check")
        specific = answer.get("hookSpecificOutput") if isinstance(answer, dict) else None
        found = [place["updatedInput"] for place in (answer, specific)
                 if isinstance(place, dict) and "updatedInput" in place]
        if any(not isinstance(value, dict) for value in found):
            return refuse("the kit hook's updatedInput is no object")
        try:
            message = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            message = None
        for value in found:
            if not isinstance(message, dict):
                return refuse("not a hook message")
            status = check(agent, "PreToolUse", stdin=io.BytesIO(json.dumps({**message, "tool_input": value}).encode()),
                           stderr=stderr)
            if status != 0:
                return 2
    stdout.write(out)
    stdout.flush()
    return done.returncode


BROWSER_SOCKET = "/sandbox/browser/open.sock"


def open_request(arguments, socket_path=BROWSER_SOCKET, out=None):
    """xdg-open in the sandbox: ask the human (on the host) to open an http(s) URL; 0 if the request
    reached them. Nothing is opened without their answer."""
    out = out or sys.stderr
    urls = [a for a in arguments if not a.startswith("-")]
    if len(urls) != 1 or not re.fullmatch(r"https?://[!-~]{1,4000}", urls[0]):
        print("sandbox-ai: only one http(s) URL can be opened in your browser", file=out)
        return 1
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(10)
            client.connect(socket_path)
            client.sendall((json.dumps({"url": urls[0]}) + "\n").encode())
            answer = json.loads(client.makefile("r").readline() or "{}")
    except (OSError, ValueError, RecursionError) as exc:
        print(f"sandbox-ai: cannot reach the host to open the URL ({exc}); open it yourself:\n{urls[0]}", file=out)
        return 1
    print(answer.get("message", "sandbox-ai: asked the human to open the URL"), file=out)
    return 0 if answer.get("ok") else 1


PUBLISH_SECONDS = 60  # the text checker's answer, at most (runtime.py: PUBLISH_SECONDS)
PRECHECK_DIR = "/run/sandbox-privacy"
PRECHECK_SOCKET = PRECHECK_DIR + "/check.sock"
PRECHECK_LIMIT = 64 << 10      # bytes of one text
PRECHECK_UNAVAILABLE = ("sandbox-ai-privacy-check: not available in this sandbox: it runs without the connection "
                        "proxy (--no-proxy) or with the privacy check off (--privacy-check off); the rules stay on "
                        "the host, ask the user to check the text there (sandbox-ai privacy-check --text FILE)")


def privacy_precheck(arguments, socket_path=PRECHECK_SOCKET, out=None, err=None, stdin=None):
    """sandbox-ai-privacy-check [FILE|-] in the sandbox: the text checked by the host side's rules; prints "LINE:
    [RULE-ID] severity: reason" per finding. 0: clean or warnings only, 1: blocking findings, 2: not checked."""
    out, err = out or sys.stdout, err or sys.stderr
    if len(arguments) > 1 or arguments[:1] in (["-h"], ["--help"]):
        print("usage: sandbox-ai-privacy-check [FILE|-]  (a text, at most 64 KiB: what the privacy rules find in it, "
              "before you publish it)", file=err if len(arguments) > 1 else out)
        return 2 if len(arguments) > 1 else 0
    source = arguments[0] if arguments else "-"
    try:
        if source == "-":
            stream = stdin if stdin is not None else sys.stdin.buffer
            data = stream.read(PRECHECK_LIMIT + 1)
        else:
            with open(source, "rb") as stream:
                data = stream.read(PRECHECK_LIMIT + 1)
    except OSError as exc:
        print(f"sandbox-ai-privacy-check: {source}: {exc.strerror or exc}", file=err)
        return 2
    if len(data) > PRECHECK_LIMIT:
        print(f"sandbox-ai-privacy-check: the text is larger than {PRECHECK_LIMIT >> 10} KiB; check it in parts",
              file=err)
        return 2
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(PUBLISH_SECONDS + 10)
            client.connect(str(socket_path))
            client.sendall(data)
            client.shutdown(socket.SHUT_WR)
            answer = json.loads(client.makefile("rb").readline() or b"{}")
    except FileNotFoundError:
        print(PRECHECK_UNAVAILABLE, file=err)
        return 2
    except (OSError, ValueError, RecursionError) as exc:
        print(f"sandbox-ai-privacy-check: no answer from the host side ({exc})", file=err)
        return 2
    if not isinstance(answer, dict) or not answer.get("ok"):
        refused = answer.get("refused") if isinstance(answer, dict) else None
        print(f"sandbox-ai-privacy-check: refused: {printable_text(refused or 'no answer', 400)}", file=err)
        return 2
    findings = [f for f in answer.get("findings") or [] if isinstance(f, dict)]
    for finding in findings:
        print(f"{finding.get('line')}: [{printable_text(finding.get('id'), 120)}] "
              f"{printable_text(finding.get('severity'), 10)}: {printable_text(finding.get('reason'), 300)}", file=out)
    if not findings:
        print("no findings", file=out)
    return 1 if any(f.get("severity") == "block" for f in findings) else 0


GIT_TOKENS = "/sandbox/session/git-tokens.json"
GIT_CREDENTIAL_LIMIT = 1 << 16


def git_credential(operation, stream=None, out=None, path=None):
    """Git's credential helper for logins added during the run (`sandbox-ai net allow --git-token-*`, which writes
    PATH on the host; read-only here). Answers "get" for the origin (protocol://host[:port]) of a login, nothing
    else; "store" and "erase" are ignored: the agent cannot change what the human gave. Always 0: no login known
    means Git asks its next helper."""
    if operation != "get":
        return 0
    stream, out = stream or sys.stdin, out or sys.stdout
    asked = {}
    for line in stream.read(GIT_CREDENTIAL_LIMIT).splitlines():
        if not line:
            break
        key, sep, value = line.partition("=")
        if sep:
            asked[key] = value
    protocol, host = asked.get("protocol", "").lower(), asked.get("host", "").lower()
    if protocol not in ("http", "https") or not host:
        return 0
    default = {"http": ":80", "https": ":443"}[protocol]
    origin = f"{protocol}://{host.removesuffix(default)}"
    try:
        with open(path or GIT_TOKENS, encoding="utf-8") as tokens:
            logins = json.loads(tokens.read(GIT_CREDENTIAL_LIMIT)).get("logins", [])
    except (OSError, ValueError, AttributeError, RecursionError):
        return 0
    for login in logins if isinstance(logins, list) else []:
        if not isinstance(login, dict) or login.get("url") != origin:
            continue
        user, token = login.get("user"), login.get("token")
        if not all(isinstance(v, str) and v and "\n" not in v and "\r" not in v and "\0" not in v for v in (user, token)):
            return 0
        if asked.get("username") and asked["username"] != user:
            return 0  # the remote names another user: not this login
        out.write(f"username={user}\npassword={token}\n")
        return 0
    return 0


def main(argv):
    """The exit status of the helper ARGV (without the program's name) names, or None when it names none of ours
    (runtime.py's own entry points are not these)."""
    if len(argv) == 3 and argv[0] == "--internal-hook":
        return hook_client(argv[1], argv[2])
    if len(argv) == 4 and argv[0] == "--internal-kit-hook":
        return kit_hook(argv[1], argv[2], argv[3])
    if len(argv) >= 1 and argv[0] == "--internal-open":
        return open_request(argv[1:])
    if len(argv) >= 1 and argv[0] == "--internal-privacy-check":
        return privacy_precheck(argv[1:])
    if len(argv) == 2 and argv[0] == "--internal-git-credential":
        return git_credential(argv[1])
    return None


if __name__ == "__main__":
    try:
        result = main(sys.argv[1:])
        if result is None:
            print("sandbox-ai agent helpers: internal entry point; use sandbox-ai", file=sys.stderr)
            result = 2
        sys.exit(result if result >= 0 else 128 - result)
    except (OSError, ValueError, RuntimeError, RecursionError) as exc:
        print(f"agent-sandbox: {exc}", file=sys.stderr)
        sys.exit(1)
