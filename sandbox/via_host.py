"""What a sandbox-ai says while it runs for another machine's `sandbox-ai hosts run NAME -- ...`.

Its hints name commands - "Re-attach: sandbox-ai attach web", "undo it: sandbox-ai checkpoint restore web", "sandbox-ai
secrets unlock", the lines of a refusal's fix plan - and they are read on the machine that typed `hosts run`: typed
there as they are, each acts on the wrong machine or fails (live audit r3, R12; C3). `hosts run` therefore hands its
name for this host along (ENV, hosts.REMOTE_ENV - never for a program's output: --json, --fix-plan, a dry run), and
every sandbox-ai process that finds it writes its own lines with the commands as that machine types them: `sandbox-ai
hosts run NAME -- attach web`. Only what Python prints is rewritten (standard output and standard error of this
process); an agent's terminal, a build's output and what another program writes pass as they are. A command that is
not sandbox-ai's (root's package line) is marked "on NAME:" where it is printed (fixes.refusal).

Standard library only; loaded by path (main.py, agent_sandbox.py).
"""
import os
import re
import sys

ENV = "SANDBOX_AI_VIA_HOST"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
# sandbox-ai's commands (main.py's table and the words it takes itself; a test compares): only `sandbox-ai WORD` with
# one of them is a command - "sandbox-ai is not installed" is not.
COMMANDS = (
    "activity", "agents", "approvals", "artex", "attach", "board", "bridge", "browser", "build", "cairn", "canaries",
    "checkpoint", "claude", "codex", "completion", "defaults", "delete", "demo-device", "devices", "dns-lists",
    "doctor", "dsh", "folder", "gc", "git-logins", "goose", "help", "hermes", "hosts", "identities", "images",
    "install", "keep", "kits", "letta", "limits", "list", "llm", "login", "logs", "mcp", "mode", "models", "nanobot",
    "net", "notify", "omp", "opencode", "opencode2", "openhands", "outdated", "packages", "pause", "pentest", "pi", "plugins",
    "policy", "presets", "privacy-check", "prompts", "ps", "publish-logins", "qwen", "rename", "report", "resume",
    "rules", "safeguards", "scan", "schedule", "secret-guard", "secrets", "service", "session", "shell", "spend",
    "ssh-keys", "stats", "stop", "supply-chain", "team", "toolchain", "top", "tor", "uninstall", "update", "usage",
    "version", "vibe", "vpn", "web", "why", "wizard", "workspace", "zcode")
# Never for a program that reads the output (its words are not for a human to type).
FOR_PROGRAMS = ("--json", "-j", "--fix-plan", "--dry-run", "--porcelain")
COMMAND = re.compile(r"(?<![\w/.-])sandbox-ai (?!hosts run )(?=(?:" + "|".join(re.escape(word) for word in COMMANDS)
                     + r")(?![\w:-]))")  # (not "sandbox-ai build: ...", the label a command's own lines begin with)


def host(environ=None):
    """The name `hosts run` gave for this host on the machine that typed it (ENV), or None."""
    value = (os.environ if environ is None else environ).get(ENV) or ""
    return value if NAME.fullmatch(value) else None


def wanted(args):
    """`hosts run NAME -- ARGS` hands the name along: not for what a program reads (FOR_PROGRAMS), a completion or
    the bridge's stub."""
    return bool(args) and args[0] not in ("__complete", "completion", "bridge-stub") \
        and not any(word in FOR_PROGRAMS for word in args)


def rewritten(text, name):
    """TEXT with each command of sandbox-ai's as the machine that typed `hosts run NAME` types it."""
    return COMMAND.sub(f"sandbox-ai hosts run {name} -- ", text) if "sandbox-ai " in text else text


class Stream:
    """A text stream that writes through rewritten(); everything else is the stream's own (isatty, fileno, flush)."""

    def __init__(self, stream, name):
        self._stream, self._name = stream, name

    def write(self, text):
        return self._stream.write(rewritten(text, self._name) if isinstance(text, str) else text)

    def writelines(self, lines):
        for line in lines:
            self.write(line)

    def __getattr__(self, attribute):
        return getattr(self._stream, attribute)


def install(args=None, environ=None):
    """Standard output and standard error of this process written through Stream when it runs for a `hosts run`
    (host()) and ARGS (the command's words, when known) are not a program's; the host's name, or None."""
    name = host(environ)
    if name is None or (args is not None and not wanted(args)):
        return None
    for which in ("stdout", "stderr"):
        stream = getattr(sys, which)
        if stream is not None and not isinstance(stream, Stream):
            setattr(sys, which, Stream(stream, name))
    return name
