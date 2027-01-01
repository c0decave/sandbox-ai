#!/usr/bin/env python3
"""Rootless agent launchers; standard library only. See SANDBOX.md."""
import argparse
import base64
import contextlib
import copy
import errno
import fcntl
import hashlib
import importlib.util
import io
import ipaddress
import json
import os
from pathlib import Path, PurePosixPath
import grp
import pwd
import re
import select
import shlex
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

LOADING = threading.RLock()  # the lazily loaded helper modules below

HERE = Path(__file__).resolve().parent

# {(name, folder): module} while this file runs as the program (the block at its end sets it): see once_per_run.
RUN_MODULES = None


def once_per_run(name, load):
    """The helper module NAME that LOAD() makes - the same instance every time while this launcher runs as the program:
    a start asked for kits.py five times and starts.py three (vpn.py, canary.py twice), each load running the module
    again - 10 ms of a start. Called by another program or a test (main() called, not run as __main__) every load is a
    new instance, as before: nothing a test sets on one reaches another. These modules keep only caches of what they
    load themselves, never a value of one command for the next."""
    if RUN_MODULES is None:
        return load()
    key = (name, str(HERE))
    with LOADING:
        if key not in RUN_MODULES:
            RUN_MODULES[key] = load()
        return RUN_MODULES[key]


def run_module(name):
    """The helper module NAME once_per_run loaded for this run, or None - not loaded yet, or not run as the program
    (called by a test or another program: every load a new instance there, as before). Handed to a module that would
    load one of its own (sessions' starts.py, keep's, checkpoints' and spend's net.py): the run holds one of each - a
    start held four net.py, three sessions.py and three starts.py, about 6 MiB while its sandbox ran."""
    if RUN_MODULES is None:
        return None
    with LOADING:
        return RUN_MODULES.get((name, str(HERE)))


def run_net_module():
    """net.py as this run's starts.py loaded it (with this launcher), or None: not loaded (yet), not run as the
    program. Never loads one itself."""
    starts = run_module("starts")
    found = getattr(starts, "_modules", None) if starts is not None else None
    return found.get("net") if isinstance(found, dict) else None


def load_runtime():
    """The in-sandbox runtime (runtime.py): loaded by path, because launchers run with python -I."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_runtime", HERE / "runtime.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


RUNTIME = load_runtime()


def load_launch_log():
    """launchlog.py (launcher.log; DEBUG lines with SANDBOX_AI_DEBUG=1), once per process, with the proxy's redaction."""
    shared = sys.modules.get("sandbox_ai_launchlog")
    if shared is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launchlog", HERE / "launchlog.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with LOADING:
            shared = sys.modules.setdefault("sandbox_ai_launchlog", module)
    shared.set_redactor(RUNTIME.redact_text)
    return shared


LOG = load_launch_log()


def logged_run(area, what, argv, **kwargs):
    """subprocess.run(ARGV, **KWARGS) with its line in launcher.log (LOG.run: WHAT, the command, its time and end)."""
    return LOG.run(area, what, argv, runner=subprocess.run, **kwargs)


def load_modes():
    """The security modes (modes.py): a table and small checks, loaded by path like the runtime."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_modes", HERE / "modes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MODES = load_modes()


def load_fixes():
    """fixes.py: the fix plan - what a start lacks and what makes each, offered instead of only refused."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_fixes", HERE / "fixes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FIXES = load_fixes()


def load_telemetry_guard():
    """telemetry_guard.py: the guard of the agents' own commands in their images (and the opt-out variables it pins),
    loaded by path like the runtime."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_telemetry_guard", HERE / "telemetry_guard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TELEMETRY_GUARD = load_telemetry_guard()


def load_cloud_models():
    """cloud_models.py: the table of cloud models of each agent (cloud_models.json) and its checks, loaded by path
    like the runtime."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_cloud_models", HERE / "cloud_models.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CLOUD_MODELS = load_cloud_models()


def cloud_model_ids():
    """{agent: (model id, ...)} of the table of cloud models (AGENT_MODELS); {} when the table cannot be read (an
    installation's damaged file: a start with --model and --effort says so, nothing else depends on it)."""
    try:
        return CLOUD_MODELS.known_ids()
    except ValueError:
        return {}


# Shared constants and helpers, and the runtime functions under their former names.
LOG_DIR = RUNTIME.LOG_DIR
VNC_DIR = RUNTIME.VNC_DIR
TMUX_DIR = RUNTIME.TMUX_DIR
ATTACH_SOCKET = RUNTIME.ATTACH_SOCKET
SHELL_SOCKET = RUNTIME.SHELL_SOCKET
GUI_CONFIG = RUNTIME.GUI_CONFIG
DROP_ALL = RUNTIME.DROP_ALL
INOTIFY_EVENTS = RUNTIME.INOTIFY_EVENTS
x_socket = RUNTIME.x_socket
listen_unix = RUNTIME.listen_unix
read_frames = RUNTIME.read_frames
attach_relay = RUNTIME.attach_relay
relay_terminal = RUNTIME.relay_terminal
attach_frame = RUNTIME.attach_frame
attach_client = RUNTIME.attach_client
shell_client = RUNTIME.shell_client
mcp_serve = RUNTIME.mcp_serve
mcp_bridge = RUNTIME.mcp_bridge
namespace_state = RUNTIME.namespace_state
verify_inner = RUNTIME.verify_inner
wait_child = RUNTIME.wait_child
inner_bootstrap = RUNTIME.inner_bootstrap
start_gui = RUNTIME.start_gui
log_event = RUNTIME.log_event
start_loggers = RUNTIME.start_loggers
poll_denied = RUNTIME.poll_denied
dns_reply = RUNTIME.dns_reply
dns_logger = RUNTIME.dns_logger
file_logger = RUNTIME.file_logger
firejail_command = RUNTIME.firejail_command
base_env = RUNTIME.base_env
tmux_command = RUNTIME.tmux_command
inner_guard = RUNTIME.inner_guard
stop_process = RUNTIME.stop_process
PROXY_DIR = RUNTIME.PROXY_DIR
PACKAGES_DIR = RUNTIME.PACKAGES_DIR  # the proxy's mount of the host's copy of the known malicious packages
DNS_LISTS_DIR = RUNTIME.DNS_LISTS_DIR  # the proxy's and the DNS stub's mount of the DNS blocklists you ticked
PROXY_PORT = RUNTIME.PROXY_PORT
PROXY_UID = RUNTIME.PROXY_UID
CA_DIR = RUNTIME.CA_DIR
CONTROL_DIR = RUNTIME.CONTROL_DIR
BROWSER_DIR = PurePosixPath(RUNTIME.BROWSER_SOCKET).parent
BROWSER_SHIMS = ("xdg-open", "sensible-browser", "x-www-browser", "www-browser", "open")
host_matches = RUNTIME.host_matches
# Environment variables that point TLS libraries and tools at the bundle with the session CA.
CA_BUNDLE_VARIABLES = ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "GIT_SSL_CAINFO", "PIP_CERT",
                       "CARGO_HTTP_CAINFO", "AWS_CA_BUNDLE", "DENO_CERT", "NIX_SSL_CERT_FILE", "CODEX_CA_CERTIFICATE",
                       "HEX_CACERTS_PATH")
PROXY_BODY_LIMIT = 64 << 10
CONNECTION_LOGS_LIMIT = 1 << 30   # bytes of connections-*.jsonl kept per log directory
CAPTURE_FILES_LIMIT = 1 << 30    # bytes of capture-*.bin (the bytes of connections that are no HTTP) kept per log directory
LLM_TRAFFIC_LOGS_LIMIT = 2 << 30  # bytes of llm-traffic-*.jsonl (and their rotated parts) kept per log directory
LLM_TRAFFIC_LIMIT_MIB = (1, 64)   # --llm-traffic-limit: MiB of one record of the LLM traffic log
PROVIDERS = {
    "codex": ["api.openai.com", "chatgpt.com", "auth.openai.com"],
    # console.anthropic.com serves OAuth token refresh for many Claude Code versions.
    "claude": ["api.anthropic.com", "console.anthropic.com", "claude.ai", "claude.com", "platform.claude.com"],
    "opencode": ["opencode.ai"],
    # OpenCode 2's: the same (OpenCode Zen, Console and Go; its update check's path there is refused unless
    # --opencode2-enable updates).
    "opencode2": ["opencode.ai"],
    # Hermes' maker's provider: the Nous Portal (its login, sandbox-ai login hermes, and its inference API).
    "hermes": ["portal.nousresearch.com", "inference-api.nousresearch.com"],
    # DeepSeek Harness' maker's provider: its API (chat, its web search tool) and the platform account (sign-in in
    # its web UI, balance).
    "dsh": ["api.deepseek.com", "platform.deepseek.com"],
    # Qwen Code's: Qwen OAuth (chat.qwen.ai's device login, inference at the token's resource URL) and DashScope.
    "qwen": ["chat.qwen.ai", "portal.qwen.ai", "dashscope.aliyuncs.com", "dashscope-intl.aliyuncs.com"],
    # Goose has no maker's model service: its provider comes with --llm (a server of yours, OpenRouter) or
    # --api-key (Anthropic's, OpenAI's ... API), which open their own hosts.
    "goose": [],
    # Nor has OpenHands: --llm, --api-key (LiteLLM's providers) or its settings page.
    "openhands": [],
    # nanobot neither (its provider: --llm or --api-key, as Goose's).
    "nanobot": [],
    # Letta Code's maker's service is Letta Cloud (--letta-enable cloud opens it); its models come with --llm or
    # --api-key like Goose's.
    "letta": [],
    # Pi has no maker's model service: --llm, --api-key, or its /login's providers (opened like OpenCode's: --frontier,
    # --allow-host).
    "pi": [],
    # oh-my-pi neither: --llm, --api-key, or its /login's providers (opened like Pi's).
    "omp": [],
    # Mistral Vibe's maker's provider: Mistral's API (La Plateforme: the models of --api-key api.mistral.ai=
    # MISTRAL_API_KEY, its default provider). Its account hosts (console, auth, chat on mistral.ai) open with
    # --vibe-enable account; the usage events on the API and the experiments are refused (telemetry_rules).
    "vibe": ["api.mistral.ai"],
    # ZCode's maker's provider: Z.ai's API (the Coding Plan's OpenAI-compatible endpoint, the key of --api-key
    # api.z.ai=NAME). zcode.z.ai (the client configuration, the catalog, the sign-in, remote sessions) and the account
    # hosts open only with --zcode-enable catalog/account; its event and feedback paths are refused (telemetry_rules).
    "zcode": ["api.z.ai"],
}
# --frontier: OpenAI and Anthropic endpoints for any agent (e.g. OpenCode).
FRONTIER = PROVIDERS["codex"] + PROVIDERS["claude"]
# --allow-SET: the host sets ("host sets" in every text since 2026-11-24; "preset" is a start template, --preset),
# common destinations, TCP/443 via pinned DNS like --allow-host. (PRESETS and a.presets: their names in the code.)
PRESETS = {
    "pypi": ["pypi.org", "files.pythonhosted.org"],
    "github": ["github.com", "api.github.com", "codeload.github.com", "raw.githubusercontent.com",
               "objects.githubusercontent.com", "release-assets.githubusercontent.com"],
    "gitlab": ["gitlab.com", "registry.gitlab.com"],
    "kernel-org": ["kernel.org", "www.kernel.org", "git.kernel.org", "cdn.kernel.org", "mirrors.kernel.org",
                   "lore.kernel.org"],
    "duckduckgo": ["duckduckgo.com", "html.duckduckgo.com", "lite.duckduckgo.com", "links.duckduckgo.com",
                   "api.duckduckgo.com"],
    "npm": ["registry.npmjs.org"],
}


# Published, stable ingress ranges (TCP/443 only). They keep the API reachable
# when DNS rotates after launch. OpenAI publishes none; it stays DNS-pinned.
HOST_NETWORKS = {"api.anthropic.com": ["160.79.104.0/23", "2607:6bc0::/48"]}
# Per-agent switches for --dangerously-skip-permissions.
DANGER_ARGS = {"codex": ["--dangerously-bypass-approvals-and-sandbox"],
               "claude": ["--dangerously-skip-permissions"], "opencode": [], "opencode2": [], "hermes": [],
               "dsh": [], "qwen": ["--yolo"], "goose": [], "openhands": [], "nanobot": [], "letta": ["--yolo"],
               "pi": [],  # Pi asks before nothing (no approvals): -D changes nothing
               "omp": [],  # oh-my-pi's approval mode is yolo (tools.approvalMode): -D changes nothing
               "vibe": ["--auto-approve"],  # Mistral Vibe's policy is accept-edits (asks before commands)
               "zcode": ["--mode", "yolo"]}  # ZCode's terminal client asks before changes (its mode build; --prompt is yolo already); yolo is its allow-all mode
# --model and --effort: the effort levels each agent takes, its own flag's (the table of cloud models lists the same
# per agent and, per model, those the model takes: a test keeps both the same); OpenCode sets the effort per model in
# its own configuration. AGENT_MODELS (below): the names each agent knows for sure, the table's; any other model name
# is passed on as it is.
AGENT_EFFORTS = {"claude": ("low", "medium", "high", "xhigh", "max"),
                 # Codex 0.169.0 (codex-rs/protocol openai_models.rs ReasoningEffort; models-manager/models.json: the
                 # GPT-6 models take up to max and ultra, none of its models takes minimal any more)
                 "codex": ("none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra"),
                 "opencode": (), "opencode2": (),
                 "hermes": ("none", "minimal", "low", "medium", "high", "xhigh", "max"),
                 # DSH: reasoning per model route; Qwen Code: model.reasoningEffort in its system settings.
                 "dsh": (), "qwen": ("none", "low", "medium", "high", "xhigh", "max"),
                 # Goose: GOOSE_THINKING_EFFORT (goose.EFFORTS).
                 "goose": ("off", "low", "medium", "high", "max"),
                 # OpenHands: the LLM's reasoning_effort in its settings (openhands.EFFORTS).
                 "openhands": ("none", "low", "medium", "high", "xhigh"),
                 # nanobot: agents.defaults.reasoningEffort in sandbox-ai's settings (nanobot.EFFORTS).
                 "nanobot": ("none", "low", "medium", "high", "xhigh", "max"),
                 # Letta Code: reasoning per model, set with its /model.
                 "letta": (),
                 # Pi: its --thinking (pi.EFFORTS).
                 "pi": ("off", "minimal", "low", "medium", "high", "xhigh", "max"),
                 # oh-my-pi: its --thinking (omp.EFFORTS).
                 "omp": ("off", "minimal", "low", "medium", "high", "xhigh", "max"),
                 # Mistral Vibe: its --thinking (vibe.EFFORTS).
                 "vibe": ("off", "low", "medium", "high", "xhigh", "max"),
                 # ZCode: a model's reasoning levels are in its provider file; no option sets one.
                 "zcode": ()}
AGENT_MODELS = {agent: ids.get(agent, ()) for ids in (cloud_model_ids(),) for agent in AGENT_EFFORTS}
# --show-thinking on|off: whether the agent shows its model's thinking (reasoning) in the terminal, through the
# agent's own switch as its pinned release has it (checked in each release; without the option the agent's own
# default holds): {agent: (its default, the switch)}. An agent that has no switch is in THINKING_NONE with what it
# offers instead; --show-thinking is refused for it.
#   claude    Claude Code 2.1.322 (the binary): the setting showThinkingSummaries ("Request API-side thinking
#             summaries and show them in the conversation and in the transcript view (ctrl+o)"; default false),
#             given for this run with --settings JSON (over your settings files; your own --settings after it wins)
#   codex     Codex 0.169.0 (the binary's config keys): hide_agent_reasoning (default false: the reasoning summaries
#             are shown) and show_raw_agent_reasoning (the raw reasoning a local model streams), with -c
#   opencode  OpenCode 1.19.5 (the binary): the TUI's thinking_mode show|hide in ~/.local/state/opencode/kv.json
#             (default hide; /thinking in the TUI toggles it and keeps it there)
#   hermes    Hermes v0.22.5 (hermes_cli/cli_init_mixin.py): display.show_reasoning (default true) and the CLI's own
#             display.platforms.cli.show_reasoning (what /reasoning show|hide saves), in its managed configuration
#   dsh       sandbox-ai's chat (dsh_chat.py --thinking show|hide; /thinking in the chat); DSH's web UI has its own
#   goose     Goose 1.57.0 (crates/goose-cli/src/session/output.rs thinking_enabled): GOOSE_CLI_SHOW_THINKING - any
#             value of the variable turns it on, else the configuration's boolean (default false)
#   opencode2 OpenCode 2.2.5 (the binary's CLI config schema): session.thinking show|hide of the TUI (default hide;
#             "Expand/Collapse thinking" in its palette saves it there) and mini.thinking (its mini mode, default
#             show) in ~/.config/opencode/cli.json - the file, not OPENCODE_CLI_CONFIG_CONTENT, which would win over
#             the palette's toggle for the whole session
#   pi        Pi 1.4.0 (core/settings-manager.js getHideThinkingBlock): hideThinkingBlock in ~/.pi/agent/settings.json
#             (default false: shown; its /settings saves it there)
#   omp       oh-my-pi 19.2.1 (cli/args.ts, main.ts): --hide-thinking hides the thinking blocks in the terminal (display
#             only); without it they are shown (the setting hideThinkingBlock is the user's config.yml's, which
#             sandbox-ai does not rewrite: "on" is the default, not forced)
#   vibe      Mistral Vibe 3.1.5 (config schema show_thinking_nodes, default true): the thinking nodes in the terminal
#             client; VIBE_SHOW_THINKING_NODES (the environment layer, above its config.toml) sets it for the run
#   nanobot   nanobot 0.4.0 (config/schema.py ChannelsConfig.show_reasoning, channels/manager.py): the channels'
#             showReasoning (default true) - the CLI's and every channel's, so the terminal client's and the WebUI's
#             (the websocket channel's own key too) - in sandbox-ai's settings
AGENT_THINKING = {"claude": ("off", "showThinkingSummaries (--settings)"),
                  "codex": ("on", "hide_agent_reasoning, show_raw_agent_reasoning (-c)"),
                  "opencode": ("off", "thinking_mode in ~/.local/state/opencode/kv.json"),
                  "hermes": ("on", "display.show_reasoning (managed configuration)"),
                  "dsh": ("on", "sandbox-ai's chat (--thinking)"),
                  "goose": ("off", "GOOSE_CLI_SHOW_THINKING"),
                  "opencode2": ("off", "session.thinking and mini.thinking in ~/.config/opencode/cli.json"),
                  "pi": ("on", "hideThinkingBlock in ~/.pi/agent/settings.json"),
                  "omp": ("on", "--hide-thinking (off)"),
                  "vibe": ("on", "show_thinking_nodes (VIBE_SHOW_THINKING_NODES)"),
                  "nanobot": ("on", "channels.showReasoning (sandbox-ai's settings)")}
# Checked in each one's pinned release: the thinking is there, folded, and only a key or a click in the session
# unfolds it - no setting, no variable, no option starts it unfolded or hides it.
#   qwen      Qwen Code 0.26.4 (startInteractiveUI: useState(false) of thoughtExpanded, toggleThinkingExpanded)
#   openhands Agent Canvas 1.34.0 (collapsible-thinking.js: useState(false) per message); the SDK's reasoning_summary
#             only asks OpenAI's Responses API for summaries, it neither shows nor hides anything
#   letta     Letta Code 0.34.36 (transcript-display-state.ts: expanded.thinking = false, Ctrl+T toggles it)
THINKING_NONE = {"qwen": "Qwen Code 0.26.4 has no setting for it: its thinking is folded in the terminal, and "
                         "Ctrl+O (or Alt+T) unfolds it in the session",
                 "openhands": "OpenHands' Agent Canvas 1.34.0 has no setting for it: each message's thinking is "
                              "folded (Thinking), and a click unfolds it",
                 "letta": "Letta Code 0.34.36 has no setting for it: its thinking is folded in the terminal "
                          "(Thought for ...), and Ctrl+T unfolds it in the session",
                 "zcode": "ZCode 4.0.0 has no setting for it: its terminal client shows or folds the "
                          "thinking itself"}
MODEL_NAME = r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,127}"
DANGER_ENV = {"codex": {}, "claude": {"IS_SANDBOX": "1"},
              "opencode": {"OPENCODE_PERMISSION": '{"*":"allow"}'},
              # OpenCode 2 has no OPENCODE_PERMISSION: its allow-all rule is in its configuration layer
              # (opencode2.config_content).
              "opencode2": {},
              # Hermes' --yolo, as a variable: it holds for its subcommands too (hermes kanban, hermes -z).
              "hermes": {"HERMES_YOLO_MODE": "1"},
              # DSH: no approvals and no inner confinement of its commands (this sandbox is the boundary).
              "dsh": {"DSH_PERMISSION_MODE": "danger-full-access"}, "qwen": {},
              # Goose: its mode auto (upstream's default) instead of the sandbox's smart_approve (goose.MODE).
              "goose": {"GOOSE_MODE": "auto"},
              # OpenHands: its confirmation mode off, in the start's settings (openhands.managed_settings).
              "openhands": {},
              # nanobot asks nothing before a tool runs (its exec tool has no approvals): nothing to switch.
              "nanobot": {}, "letta": {}, "pi": {}, "omp": {}, "vibe": {},
              # ZCode: its headless --prompt is yolo already; -D gives its interactive mode the same (DANGER_ARGS).
              "zcode": {}}
# --telemetry: what the agents report to their makers - always off, for every agent (the user's rule since 0.1.95).
# off (the default): no usage statistics, error reports, feedback uploads, session sharing, OpenTelemetry exports or
# update checks; strict: also every other call that is not the model's. Nothing turns telemetry on: the opt-out
# variables are set after --env, --secret-env and --llm (agent_environment: they cannot undo them), Codex's keys are
# forced in its ~/.codex/config.toml and on its command line, OpenCode's in OPENCODE_CONFIG_CONTENT. Names checked in
# the sources: Claude Code 2.1.317 (the binary), Codex rust-v0.166.0 (codex-rs/config: analytics, feedback, otel,
# check_for_update_on_startup, features), OpenCode v1.19.5 (packages/core/src/flag/flag.ts, effect/runtime-flags.ts;
# "share" and "autoupdate" in its config).
TELEMETRY_LEVELS = ("off", "strict")
# The level on (the agents' own settings) is gone since 0.1.95. An old one - an option, defaults.json, a project
# file, a preset, a kept start, a team file, a resumed session's options - never fails a start: it is ignored (as if
# not given: off, or strict where your defaults or the security mode say so), with one note.
TELEMETRY_RETIRED = "on"
TELEMETRY_RETIRED_NOTE = "agent-sandbox: telemetry is always off since 0.1.95; 'on' is ignored"
_telemetry_retired_noted = False


def note_telemetry_retired():
    """The note that an old --telemetry on (or "telemetry": "on") is ignored: once per process."""
    global _telemetry_retired_noted
    if not _telemetry_retired_noted:
        _telemetry_retired_noted = True
        print(TELEMETRY_RETIRED_NOTE, file=sys.stderr)


class TelemetryChoices(tuple):
    """--telemetry's choices: off and strict (what --help, completions and errors name); the retired on is taken as
    well, so an old one never fails a start (TelemetryOption ignores it)."""
    def __contains__(self, value):
        return value == TELEMETRY_RETIRED or tuple.__contains__(self, value)


class TelemetryOption(argparse.Action):
    """--telemetry LEVEL: off or strict; the retired on counts as not given, with the note."""
    def __call__(self, parser, namespace, values, option_string=None):
        if values == TELEMETRY_RETIRED:
            note_telemetry_retired()
            values = None
        setattr(namespace, self.dest, values)


# Tools an agent runs that report usage unless told not to (the common DO_NOT_TRACK, the kits' tools' own switches,
# OpenTelemetry's): telemetry_guard.TOOLS, which the guard of each agent's command pins as well.
TELEMETRY_TOOLS = dict(TELEMETRY_GUARD.TOOLS)
TELEMETRY_ENV = {
    # CLAUDE_CODE_ENABLE_TELEMETRY: Claude Code's OpenTelemetry export (metrics and events to an OTLP endpoint).
    # ENABLE_BETA_TRACING_DETAILED=0: its beta tracing exports traces and logs to a BETA_TRACING_ENDPOINT whatever
    # CLAUDE_CODE_ENABLE_TELEMETRY says (telemetry_guard.AGENT_PINS, which these are).
    "claude": {"off": {**TELEMETRY_TOOLS, **TELEMETRY_GUARD.AGENT_PINS["claude"]},
               # Also plugin and marketplace downloads, release notes and the like.
               "strict": {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}},
    # OpenCode sends no usage statistics (OTLP only with an endpoint of yours); it checks for updates.
    "opencode": {"off": {**TELEMETRY_TOOLS, **TELEMETRY_GUARD.AGENT_PINS["opencode"]},
                 "strict": {"OPENCODE_DISABLE_MODELS_FETCH": "1", "OPENCODE_DISABLE_LSP_DOWNLOAD": "1"}},
    # OpenCode 2: its telemetry (Bun's crash reports, OpenTelemetry) is pinned off at every level by variables, its
    # update check and catalog download unless --opencode2-enable turns one on (opencode2.py).
    "opencode2": {"off": {**TELEMETRY_TOOLS, **TELEMETRY_GUARD.AGENT_PINS["opencode2"]}, "strict": {}},
    "codex": {"off": dict(TELEMETRY_TOOLS), "strict": {}},  # its switches: codex_telemetry_defaults(), _args()
    # Hermes v0.22.5 sends nothing unless its shared metrics are opted in; its switches (and those of its update and
    # catalog checks) are in its managed configuration (hermes.py, TELEMETRY_CONFIG).
    "hermes": {"off": dict(TELEMETRY_TOOLS), "strict": {}},
    # DSH and Qwen Code: their telemetry is pinned off at every level (dsh.py, qwen.py: TELEMETRY_ENV), their update
    # and catalog checks too unless --qwen-enable turns one on.
    "dsh": {"off": dict(TELEMETRY_TOOLS), "strict": {}},
    "qwen": {"off": dict(TELEMETRY_TOOLS), "strict": {}},
    # Goose: its telemetry is pinned off at every level by variables (goose.py: TELEMETRY_ENV).
    "goose": {"off": dict(TELEMETRY_TOOLS), "strict": {}},
    # OpenHands: its telemetry is pinned off at every level by variables and its settings (openhands.py).
    "openhands": {"off": {**TELEMETRY_TOOLS, **TELEMETRY_GUARD.AGENT_PINS["openhands"]}, "strict": {}},
    # nanobot sends none; its tracing's variables are pinned off (nanobot.py: TELEMETRY_ENV), its update check refused
    # unless --nanobot-enable updates.
    "nanobot": {"off": {**TELEMETRY_TOOLS, **TELEMETRY_GUARD.AGENT_PINS["nanobot"]}, "strict": {}},
    # Letta Code: its telemetry and update check are pinned off by variables (letta.py: TELEMETRY_ENV, BASE_ENV).
    "letta": {"off": {**TELEMETRY_TOOLS, **TELEMETRY_GUARD.AGENT_PINS["letta"]}, "strict": {}},
    # Pi: its install report pinned off by a variable (pi.py: TELEMETRY_ENV), its version check and catalogs off
    # (PI_OFFLINE) unless --pi-enable turns one on.
    "pi": {"off": {**TELEMETRY_TOOLS, **TELEMETRY_GUARD.AGENT_PINS["pi"]}, "strict": {}},
    # oh-my-pi: its tool-issue reports, Spotlight and Bun's crash reporter pinned off by variables (omp.py:
    # TELEMETRY_ENV), its other settings by sandbox-ai's layer (PI_CONFIG_FILES); hosts refused by the proxy.
    "omp": {"off": {**TELEMETRY_TOOLS, **TELEMETRY_GUARD.AGENT_PINS["omp"]}, "strict": {}},
    # Mistral Vibe: its usage events, experiments, traces and crash reports pinned off by variables (vibe.py:
    # TELEMETRY_ENV), the proxy refusing their hosts and the events' path.
    "vibe": {"off": {**TELEMETRY_TOOLS, **TELEMETRY_GUARD.AGENT_PINS["vibe"]}, "strict": {}},
    # ZCode: its OpenTelemetry export pinned off by a variable (zcode.py: TELEMETRY_ENV; it starts only with an OTLP
    # endpoint, which the guard refuses), the proxy refusing the event and feedback paths of its service.
    "zcode": {"off": {**TELEMETRY_TOOLS, **TELEMETRY_GUARD.AGENT_PINS["zcode"]}, "strict": {}},
}
OPENCODE_TELEMETRY_CONFIG = {"share": "disabled", "autoupdate": False}  # in OPENCODE_CONFIG_CONTENT
# Telemetry is always off also for an agent started from the sandbox's shell, without the launcher's variables and
# options: its command is guarded in its image (telemetry_guard.py: it refuses what would turn telemetry on, with one
# message, and pins the opt-out variables), and its own managed configuration - the layer that wins over every file,
# variable and option of its own in the pinned versions' sources - pins the switches wherever it reads them, mounted
# read-only (telemetry_guarded, telemetry_guard_files, telemetry_guard_mounts): Claude Code's managed settings ("env":
# a settings file's env wins over the environment Claude Code was started with, the managed one over every other
# file and --settings), Codex's managed_config.toml (the layer above -c and every config.toml: codex-rs/config's
# loader), OpenCode's /etc/opencode/opencode.json (merged after OPENCODE_CONFIG_CONTENT and every file of its own).
TELEMETRY_MANAGED = {"claude": ("/etc/claude-code", "managed-settings.json"),
                     "codex": ("/etc/codex", "managed_config.toml"),
                     "opencode": ("/etc/opencode", "opencode.json")}
OPENCODE_MANAGED_CONFIG = {**OPENCODE_TELEMETRY_CONFIG, "experimental": {"openTelemetry": False}}
TELEMETRY_GUARD_DIR = "telemetry-guard"  # in the session directory: the guard's files, mounted over the image's
# Telemetry sent to hosts the agent needs anyway, refused by the proxy as well (the ruleset "telemetry"): Claude
# Code's event log on its API host, Codex's analytics on ChatGPT's (codex-rs/analytics/src/client.rs).
TELEMETRY_PATHS = {"claude": [("api.anthropic.com", "/api/event_logging/**"), ("api.anthropic.com", "/api/claude_code/metrics"),
                              ("api.anthropic.com", "/api/claude_cli_feedback/**"),
                              ("api.anthropic.com", "/api/claude_code_shared_session_transcripts/**")],
                   "codex": [("chatgpt.com", "/backend-api/codex/analytics-events/**")]}
# (table, key, value, TOML) forced in the sandbox's ~/.codex/config.toml (a value of the file's own is replaced) and
# given to the lead as -c overrides, which win over every file (codex_telemetry_args).
CODEX_TELEMETRY = {
    "off": [(None, "check_for_update_on_startup", False, "false"), ("analytics", "enabled", False, "false"),
            ("feedback", "enabled", False, "false"), ("otel", "metrics_exporter", "none", '"none"'),
            ("otel", "exporter", "none", '"none"'), ("otel", "trace_exporter", "none", '"none"')],
    "strict": [("features", "plugins", False, "false")],  # the plugin sync with chatgpt.com
}
# Written into a sandbox HOME's ~/.claude/settings.json where not already set.
CLAUDE_DEFAULT_MODEL = "claude-opus-5-5"
CLAUDE_DEFAULT_EFFORT = "high"
# Claude Code rings the terminal's bell when it asks or waits (its setting preferredNotifChannel; its "auto" finds no
# channel in a sandbox's tmux): the app's terminal tab shows it. A value of the human's own stays.
CLAUDE_DEFAULT_NOTIFICATION = "terminal_bell"
# Codex's [tui] keys for the same (set where the file has none): the bell instead of OSC 9 (tmux does not pass it on),
# and whether or not the terminal tells Codex it has the focus (tmux does only with focus-events).
CODEX_BELL = [("tui", "notification_method", "bel", '"bel"'), ("tui", "notification_condition", "always", '"always"')]
AUTH_TARGETS = {"codex": ".codex/auth.json", "claude": ".claude/.credentials.json",
                "opencode": ".local/share/opencode/auth.json",
                # OpenCode 2: no login sandbox-ai takes in; its saved accounts (/connect) stay in its database in the
                # sandbox's HOME (opencode2.login_document_ok).
                "opencode2": ".local/share/opencode/auth.json", "hermes": ".hermes/auth.json",
                "dsh": ".dsh/.credentials.yaml", "qwen": ".qwen/oauth_creds.json",
                # Goose has no login: never taken from the host or kept (goose.login_document_ok).
                "goose": ".config/goose/secrets.yaml",
                # Nor has OpenHands: its settings (with the keys typed into its page) stay the host's.
                "openhands": ".openhands/settings.json",
                # nanobot has no login in sandbox-ai: never taken from the host or kept (nanobot.login_document_ok).
                "nanobot": ".nanobot/config.json",
                # Letta Code: no login sandbox-ai takes in; its provider keys (letta connect) stay in the sandbox.
                "letta": ".letta/lc-local-backend/providers/auth.json",
                # Pi: its /login's auth.json (a provider entry each, OpenCode's form: pi.login_document_ok).
                "pi": ".pi/agent/auth.json",
                # oh-my-pi: no login sandbox-ai takes in; its logins (/login) stay in its database in the sandbox.
                "omp": ".omp/agent/agent.db",
                # Mistral Vibe: no login sandbox-ai takes in; the key of its --setup (.env) stays out of the sandbox.
                "vibe": ".vibe/.env",
                # ZCode: no login sandbox-ai takes in; the token of its `zcode login` (needs --zcode-enable account)
                # stays in the sandbox.
                "zcode": ".zcode/v2/credentials.json"}
# Agents with no login of their own (NO_LOGIN_AGENTS): no file of the host's is copied in automatically or with
# --copy-auth - Goose's secrets.yaml holds every provider key `goose configure` kept on the host. Agents without a
# `sandbox-ai login` command (LOGIN_COMMANDLESS): a missing login is not told to be fixed with one.
NO_LOGIN_AGENTS = ("opencode2", "goose", "openhands", "nanobot", "letta", "omp", "vibe", "zcode")
# --with AGENT: every agent (the team image: Claude Code, Codex and OpenCode, the others its layers: team_image.py).
TEAM_BASE_AGENTS = ("claude", "codex", "opencode")
COMPANION_AGENTS = tuple(sorted(AUTH_TARGETS))
# How the lead gives an agent --with a task from the shell and reads its answer: the agent's one-shot mode (what a
# helper runs for a task, agent_mcp.command, without the helper's own flags), the task after "--" or as the option's
# own value. The sandbox-ai skill names each (tests/test_with_all_agents.py).
COMPANION_COMMANDS = {
    "claude": 'claude -p --output-format json -- "TASK"',
    "codex": 'codex exec --skip-git-repo-check -- "TASK"',
    "opencode": 'opencode run -- "TASK"',
    "opencode2": 'opencode2 run -- "TASK"',
    "hermes": 'hermes --oneshot="TASK"',
    "qwen": 'qwen --prompt="TASK"',
    "goose": 'goose run --quiet --text="TASK"',
    "openhands": 'openhands task --text="TASK"',
    "nanobot": 'nanobot agent --no-markdown --message="TASK"',
    "letta": 'letta -p --new -- "TASK"',
    "pi": 'pi -p -- "TASK"',
    "omp": 'omp -p -- "TASK"',
    "vibe": 'vibe --prompt="TASK"',
    "zcode": 'zcode --prompt="TASK"',
    "dsh": 'echo "TASK" | dsh headless -',
}
LOGIN_COMMANDLESS = ("opencode2", "dsh", "goose", "openhands", "nanobot", "letta", "omp", "vibe", "zcode")
CAPS = ["SYS_ADMIN", "NET_ADMIN", "SETUID", "SETGID", "SYS_CHROOT",
        "CHOWN", "DAC_OVERRIDE", "FOWNER", "SETPCAP"]
DEV = Path("/dev")
# Directories (below /dev) passed whole as bind mounts: devices plugged in later appear inside too.
DEVICE_DIRS = ("bus/usb", "dri", "snd")
# Never passed to an agent: (pattern for the path below /dev, what it would give the agent).
DEVICE_REFUSED = [
    (r"mem|kmem|port|kcore", "raw access to the host's memory and I/O ports"),
    (r"console|tty|tty[0-9]+|vcsa?u?[0-9]*|fb[0-9]+", "your consoles and screens (their contents, typing into them)"),
    (r"input(/.*)?|uinput|uhid|hidraw[0-9]+|usb/hiddev[0-9]+|usbmon[0-9]+",
     "keyboards, security keys and other input devices (reading or faking keystrokes, all USB traffic)"),
    (r"kmsg|ttyprintk|snapshot|watchdog[0-9]*|tpm(rm)?[0-9]*|mei[0-9]*|cpu(/.*)?|mtd.*|nvram|hpet|userfaultfd",
     "host internals (kernel log, watchdog, TPM, management engine, CPU registers, firmware)"),
    (r"loop-control|mapper(/.*)?|btrfs-control|sg[0-9]+|bsg(/.*)?|nvme[0-9]+|ng[0-9]+n[0-9]+|vfio(/.*)?|iommu",
     "your disks or direct hardware access"),
    (r"vsock|vhost-.*", "channels to the host or virtual machines that bypass the network firewall"),
    (r"null|zero|full|random|urandom|ptmx|pts(/.*)?|shm(/.*)?|fd(/.*)?|mqueue(/.*)?|std(in|out|err)",
     "nothing: every sandbox has it already"),
]
# Passed, with a warning at the start.
DEVICE_WARN = [
    (r"video[0-9]+|media[0-9]+|v4l(/.*)?", "a camera: the agent can take pictures and videos"),
    (r"snd(/.*)?", "audio: the agent can record through your microphones"),
    (r"bus/usb(/.*)?", "raw USB: the agent can use every USB device your user may open, security keys and "
                       "smart-card readers included"),
]
GPU_KINDS = ("nvidia", "dri", "rocm")
NVIDIA_NODES = r"nvidia[0-9]+|nvidiactl|nvidia-uvm|nvidia-uvm-tools|nvidia-modeset"
# Where nvidia-ctk writes Container Device Interface specifications.
CDI_DIRS = (Path("/etc/cdi"), Path("/var/run/cdi"), Path("/run/cdi"))
# pasta without gateway mapping or any port forwarding (-t/-u inbound, -T/-U to the host).
PASTA_OPTIONS = ("--no-map-gw", "-t", "none", "-u", "none", "-T", "none", "-U", "none")
POD_NETWORK = "pasta:" + ",".join(PASTA_OPTIONS)
# A chosen --subnet/--subnet6 is laid out as slirp4netns lays out its own: the sandbox at the 100th address,
# the gateway at the 2nd, slirp4netns's DNS forwarder at the 3rd. pasta gets the same addresses.
# (For IPv6 the sandbox gets ::100, written like the others: the 0x100th address.)
SUBNET_HOSTS = {"address": 100, "gateway": 2, "dns": 3}
# What each backend uses without a --subnet: slirp4netns its built-in networks (IPv6 cannot be changed),
# pasta the host's own addresses.
SLIRP_SUBNETS = ("10.0.2.0/24", "fd00::/64")
# slirp4netns accepts /1 to /25 (the 100th address must fit); below /8 a sandbox would hide large parts of
# the private ranges. IPv6: pasta and slirp4netns configure the interface as a /64.
SUBNET_PREFIXES = {4: (8, 25), 6: (64, 64)}
SUBNET_RANGES = {4: [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
                                                       "100.64.0.0/10")],
                 6: [ipaddress.ip_network("fc00::/7")]}
ROUTE_FILES = (Path("/proc/net/route"), Path("/proc/net/ipv6_route"))
# DEFAULTS_KEYS (the keys of defaults.json) is configio.py's, assigned below once it is loaded
PRIVACY_WRITES = ("every", "publish")  # privacy_writes' values, the default first (runtime.PRIVACY_WRITES: a test)
KEEP_AT_STOP = ("ask", "save", "off")  # keep_at_stop's values, the default first (keep.py: a test keeps them alike)
PACKAGES_SYNC = ("daily", "off")  # packages_sync's values, the default first (packages.SYNC_SETTINGS: alike)
IMAGES_REFRESH = ("daily", "off")  # images_refresh's values, the default first (image_refresh.VALUES: alike)
AGAIN_AT_RESUME = ("ask", "yes", "off")  # again_at_resume's values, the default first (keep.AGAIN_SETTINGS: alike)
# address_by_name's values, the default first (runtime.ADDRESS_BY_NAME: a test keeps them alike): follow - verified, and
# a name you allowed opens every address it points to (runtime.NameFollow) -, verified - a connection to an address
# nobody released passes when it names a released name and proves it -, ask - asked about.
ADDRESS_BY_NAME = ("follow", "verified", "ask")
# mcp_egress_default's values, the default first (mcp_egress.EGRESS_DEFAULTS: a test keeps them alike): session - an
# egress-all MCP server reaches what its session's agent may reach and asks for the rest -, internet - the whole public
# internet, as before 0.2.80. mcp_tls_check (true; false, the default) is the TLS name check of the session's servers.
MCP_EGRESS_DEFAULTS = ("session", "internet")
# The update mode's keys of your defaults (updates.py: `sandbox-ai update mode` sets them and its timer).
UPDATE_KEYS = ("update_mode", "update_window", "update_source")
# The update modes of what runs here - MCP servers, toolchains (outdated.py MODES and KEYS: a test keeps them alike).
OUTDATED_KEYS = ("mcp_update_mode", "toolchain_update_mode")
OUTDATED_MODES = ("off", "notify", "ask", "auto")
# The workspace checkpoints' keys of your defaults (checkpoints.py SETTINGS: what each means, its default).
CHECKPOINT_KEYS = ("checkpoint_start", "checkpoint_every", "checkpoint_mounts", "checkpoint_days", "checkpoint_count",
                   "checkpoint_gb", "checkpoint_exclude")
# How long a request waits for the answer to its question (--ask-timeout, defaults ask_timeout; runtime.APPROVAL_SECONDS
# and runtime.ASK_TIMEOUT_RANGE - a test keeps them the same). Unanswered by then, the try fails and the question
# stays open (runtime.NOT_ANSWERED).
ASK_TIMEOUT_DEFAULT = 60
ASK_TIMEOUT_RANGE = (5, 3600)


def checkpoint_minutes(value):
    """--checkpoint-every MINUTES: whole minutes, 0 (none) to checkpoints.EVERY_LIMIT."""
    try:
        minutes = int(str(value).strip())
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is no number of minutes") from None
    if not 0 <= minutes <= CHECKPOINT_EVERY_LIMIT:
        raise argparse.ArgumentTypeError(f"{minutes}: between 0 (none) and {CHECKPOINT_EVERY_LIMIT} minutes")
    return minutes


CHECKPOINT_EVERY_LIMIT = 1440  # checkpoints.EVERY_LIMIT (a test keeps them the same)


def ask_seconds(value):
    """--ask-timeout SECONDS (and defaults ask_timeout): whole seconds within ASK_TIMEOUT_RANGE."""
    try:
        seconds = int(str(value).strip())
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is no number of seconds") from None
    if not ASK_TIMEOUT_RANGE[0] <= seconds <= ASK_TIMEOUT_RANGE[1]:
        raise argparse.ArgumentTypeError(f"{seconds}: between {ASK_TIMEOUT_RANGE[0]} and {ASK_TIMEOUT_RANGE[1]} "
                                         "seconds")
    return seconds
# What the launchers show on the desktop (approvals.desktop_notification): everything, only a canary's alarm, nothing.
DESKTOP_NOTIFICATIONS = ("all", "alarms", "none")
NAME_STYLES = ("codename", "project")  # starts.NAME_STYLES: how a start without --name is named
SESSION_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}"
# The directory of a start: its first name, with a suffix when that directory is taken (sessions.new_key).
START_ID = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,47}"
__version__ = "0.2.92"
CONFIG_NAME = ".sandbox-ai.json"
RULES_NAME = "rules.json"  # ~/.config/sandbox-ai/rules.json: your own rules, for every start
# Label on session pods: the session's tmux directory, so a stale pod can be told apart from someone else's.
SESSION_LABEL = "sandbox-ai.session"
RUN_LABEL = "sandbox-ai.run"  # every pod a launcher creates: its run (liveness.RUN_LABEL)
CONFIG_KEYS = {"version", "agent", "options", "agent_args", "workspaces", "description", "mcp_servers", "rules",
               "log_debug", "mode", "canaries", "name", "keep", "budget", "login"}
MCP_NAME = r"[A-Za-z0-9_-]{1,32}"
VPN_PROFILE_NAME = r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}"  # sandbox-ai vpn (vpn.py)
MCP_AGENT_DIR = "/run/sandbox-mcp"    # agent side: the supervisor's relay of each server, for this run
MCP_UPSTREAM_DIR = "/sandbox/mcp-upstream"  # supervisor side: the servers' socket directories, read-only
MCP_SERVE_DIR = "/sandbox/mcp-sock"   # server side: where the server sandbox listens
MCP_APPROVALS_DIR = "/sandbox/mcp-approvals"  # server side, read-only: the answers to its questions
# The agent's hooks (rules for its own tools): the command the agents run before and after each tool, how long
# they wait for it (the hook client gives up earlier: runtime.HOOK_TIMEOUT), and where Claude Code and Codex read
# their managed configuration (mounted read-only from the session directory) and OpenCode its plugin.
HOOK_COMMAND = "/usr/bin/python3 -I /sandbox/agent_helpers.py --internal-hook {agent} {event}"
HOOK_AGENT_TIMEOUT = 120
# A kit's PreToolUse hook while rules hold: the wrapper runs it (within its own timeout, in seconds) and has a
# rewritten tool input (updatedInput) checked by the rules before it reaches the agent (runtime.kit_hook).
KIT_HOOK_COMMAND = "/usr/bin/python3 -I /sandbox/agent_helpers.py --internal-kit-hook {agent} {timeout} {command}"
KIT_HOOK_TIMEOUT = 60  # what Claude Code and Codex give a hook that names no timeout
MANAGED_DIRS = {"claude": "/etc/claude-code", "codex": "/etc/codex"}
OPENCODE_HOOK_PLUGIN = "/sandbox/session/opencode-hooks.js"
OPENCODE_HOOK_RECHECK = "/sandbox/session/opencode-hooks-recheck.js"  # after the kits' plugins: changed args
KIT_HOOKS_TARGET = "/sandbox/session/kits/hooks"  # the approved kits' hook folders, copied for the run
# The approved Claude plugins' folders, copied for the run: their hooks run from there (${CLAUDE_PLUGIN_ROOT}), never
# from the plugin store, which can change after the start checked it (kits.checked_copy).
PLUGIN_HOOKS_TARGET = "/sandbox/session/kits/plugin-hooks"
OPENCODE_HOOKS_JS = r'''// sandbox-ai: the rules for the agent's own tools (docs/guide/approvals.md, Rulesets: "The agent's own tools").
// Installed by the launcher. Each tool call asks the sandbox's supervisor first; a refusal, or anything that
// goes wrong on the way, stops the call (the hook client exits with status 2 for both).
import { spawn } from "node:child_process";

const HOOK = ["/usr/bin/python3", "-I", "/sandbox/agent_helpers.py", "--internal-hook", "opencode"];

function hook(event, message) {
  return new Promise((resolve) => {
    const refused = (why) => resolve({ code: 2, reason: `sandbox-ai: the tool call is refused: ${why}` });
    let child;
    try {
      child = spawn(HOOK[0], [...HOOK.slice(1), event], { stdio: ["pipe", "ignore", "pipe"] });
    } catch (error) {
      refused(`the hook did not start (${error})`);
      return;
    }
    let reason = "";
    child.stderr.on("data", (chunk) => { if (reason.length < 4000) reason += chunk; });
    child.on("error", (error) => refused(`the hook did not start (${error})`));
    child.on("close", (code) => resolve({ code: code === null ? 2 : code, reason }));
    child.stdin.on("error", () => {});
    child.stdin.end(JSON.stringify(message));
  });
}

// RECHECK: this copy comes after the approved kits' plugins (OpenCode runs plugins one after the other, in order)
// and asks again only for a call whose arguments a plugin changed after the first copy's check.
const RECHECK = false;
const CHECKED = (globalThis[Symbol.for("sandbox-ai.checked")] ??= new Map());

export const SandboxAiHooks = async ({ directory }) => ({
  "tool.execute.before": async (input, output) => {
    const args = JSON.stringify(output.args) ?? "null";
    if (RECHECK) {
      const checked = CHECKED.get(input.callID);
      CHECKED.delete(input.callID);
      if (checked === args) {
        return;
      }
    }
    const answer = await hook("PreToolUse", { tool: input.tool, args: output.args, sessionID: input.sessionID,
                                              callID: input.callID, cwd: directory });
    if (answer.code !== 0) {
      throw new Error(answer.reason.trim() || "sandbox-ai: the tool call is refused");
    }
    if (!RECHECK && CHECKED.size < 10000) {
      CHECKED.set(input.callID, args);
    }
  },
  "tool.execute.after": async (input, output) => {
    if (RECHECK) {
      return;
    }
    const text = output && typeof output.output === "string" ? output.output : null;
    await hook("PostToolUse", { tool: input.tool, sessionID: input.sessionID, callID: input.callID, cwd: directory,
                                result_bytes: text === null ? null : Buffer.byteLength(text) });
  },
});
'''
# Options a project file may not set: internal ones, config selection itself,
# workspace order (main workspace = where the file lives) and sessions.
# (hidden_options.py: the launcher's own options of one start and the human's hidden ones, in one list - every list of
# what is refused below and in presets, session_new, sessions and board_bundle takes them from there; R1-3)
_hidden_spec = importlib.util.spec_from_file_location("sandbox_ai_hidden_options", HERE / "hidden_options.py")
HIDDEN = importlib.util.module_from_spec(_hidden_spec)
_hidden_spec.loader.exec_module(HIDDEN)
INTERNAL_OPTIONS = HIDDEN.INTERNAL_OPTIONS
HUMAN_HIDDEN = HIDDEN.HUMAN_HIDDEN
CONFIG_FORBIDDEN = ("--config", "--no-config",
                    # what you kept 'always' in the file is taken in, or not, by the human's word on each start
                    "--take-kept", "--no-take-kept",
                    "--workspace", "--workspace-name",
                    "--session", "--dry-run", "--rules", "--mode", "--name", "--project-name",
                    # what a start lacks is fixed unasked only where the human said so on the command line
                    "--fix", "--fix-only", "--fix-plan",
                    # another session's login is this machine's, never a project's choice (the Board passes it with
                    # the start, as --name)
                    "--auth-from-session", "--") + tuple(INTERNAL_OPTIONS)
# Mutually exclusive auth choices: one given on the command line replaces the file's.
AUTH_OPTIONS = {"--copy-auth": False, "--no-auth": False, "--auth-file": True, "--import-codex-auth": True,
                "--auth-from-session": True}
# (configio.py: shared with the commands that load no launcher - one implementation, these are its objects)
_configio_spec = importlib.util.spec_from_file_location("sandbox_ai_configio", HERE / "configio.py")
CONFIGIO = importlib.util.module_from_spec(_configio_spec)
_configio_spec.loader.exec_module(CONFIGIO)
CONFIG_LIMIT = CONFIGIO.CONFIG_LIMIT
read_config_bytes = CONFIGIO.read_config_bytes
defaults_file = CONFIGIO.defaults_file
DEFAULTS_KEYS = CONFIGIO.DEFAULTS_KEYS  # (the keys of defaults.json: the same set as the commands that load no launcher read)
# Claude's ~/.claude.json keeps per-project history and often exceeds CONFIG_LIMIT.
CLAUDE_STATE_LIMIT = 64 << 20
GUI_DISPLAY = ":99"
WAYLAND_TARGET = "/run/user/0/wayland-0"
DEFAULT_NAMESERVERS = ["1.1.1.1", "8.8.8.8"]
# Network profiles: named bundles of network options, shared by the launcher and the wizard.
PROFILES = {
    "development": {"presets": ["pypi", "github"], "frontier": True,
                    "help": "the agent's provider plus PyPI, GitHub and the OpenAI and Anthropic APIs"},
    "frontier": {"frontier": True, "help": "the agent's provider plus the OpenAI and Anthropic APIs"},
    "dns": {"dns": True, "help": "real DNS lookups (addresses stay closed)"},
    "egress-all": {"egress_all_allow": True, "help": "every outbound destination; inbound stays closed"},
    "offline": {"offline": True, "help": "no network at all"},
}


# Short forms of the options: one letter for the frequent ones (these can be bundled, e.g. -Dn),
# two letters for the rest. A two-letter form is an option of its own: -gl is --allow-gitlab, not -g -l.
SHORT_OPTIONS = {
    "--version": "-V", "--backend": "-b", "--workspace": "-w", "--workspace-ro": "-W", "--hide": "-hf", "--mount": "-m",
    "--no-checkpoint": "-ncp", "--checkpoint-every": "-ce", "--checkpoint-mounts": "-cm",
    "--device": "-d", "--gpu": "-G", "--profile": "-p", "--mode-at-least": "-ml", "--preset": "-ps", "--preset-value": "-pv", "--allow": "-a", "--allow-host": "-A", "--allow-domain": "-ad",
    "--allow-shared-wildcard": "-sw", "--yes": "-ys",
    "--allow-pypi": "-y", "--allow-github": "-g", "--allow-gitlab": "-gl", "--allow-kernel-org": "-ak",
    "--allow-duckduckgo": "-dd", "--allow-npm": "-an", "--allow-tcp": "-t", "--allow-udp": "-u", "--allow-host-port": "-P", "--git-token-env": "-ge",
    "--git-token-file": "-gf", "--git-credentials": "-gc", "--git-identity": "-I", "--identity": "-id", "--privacy-check": "-pc",
    "--privacy-rules": "-pr", "--privacy-writes": "-pw", "--address-by-name": "-ab", "--no-proxy": "-X", "--no-inspect": "-x", "--upstream-ca": "-ux", "--allow-http": "-ah", "--no-provider-defaults": "-nd",
    "--frontier": "-f", "--dangerously-skip-permissions": "-D", "--local-config": "-L", "--offline": "-o",
    "--egress-all-allow": "-E", "--dns": "-R", "--nameserver": "-ns", "--subnet": "-sn", "--subnet6": "-s6",
    "--network": "-nw", "--ip": "-ip",
    "--ip6": "-i6", "--image": "-i", "--podman-url": "-pu", "--binary": "-B", "--runtime": "-rt",
    "--toolchain": "-tc", "--toolchain-offline": "-to",
    "--copy-auth": "-ca", "--no-auth": "-na", "--auth-file": "-af", "--import-codex-auth": "-ic",
    "--auth-from-session": "-as", "--auth-setup-token": "-st", "--login": "-lg", "--claude-connectors": "-cc",
    "--image-variant": "-iv", "--nested-containers": "-ct", "--service": "-sv",
    "--copy": "-cp", "--state-dir": "-S", "--kit": "-k", "--kit-dir": "-K", "--skip-kit": "-ks", "--no-default-kit": "-nk",
    "--no-memory": "-nm", "--no-plugins": "-np", "--intro": "-in", "--no-intro": "-ni", "--instructions": "-ii", "--prompt": "-pt","--redact-activity": "-ra", "--no-redact-activity": "-nr", "--env": "-e", "--log-dir": "-l", "--gui": "-gu",
    "--gui-screen": "-gs", "--audio": "-au", "--gui-vnc": "-gv", "--gui-wayland": "-gw",
    "--browser": "-bw", "--browser-control": "-bc", "--browser-profile": "-bp", "--browser-tor-security": "-bt",
    "--cairn": "-cr", "--cairn-workers": "-cw", "--cairn-origin": "-co", "--cairn-goal": "-cg", "--cairn-hint": "-ch",
    "--cairn-board": "-cb", "--artex": "-ax", "--artex-data": "-xd", "--artex-port": "-xp",
    "--tmux": "-T", "--no-tmux": "-nt",
    "--mcp": "-M", "--mcp-limits": "-mx", "--mcp-mount": "-mt", "--mcp-env": "-mv", "--mcp-service": "-ms", "--helper": "-hl", "--ssh-key": "-sy", "--with": "-wa", "--no-companion-tabs": "-wt", "--session": "-s", "--name": "-N", "--name-style": "-nv", "--project-name": "-pn", "--keep": "-kp",
    "--no-keep": "-nkp", "--config": "-c", "--no-config": "-nc", "--take-kept": "-tk", "--no-take-kept": "-nj",
    "--dry-run": "-n",
    "--fix": "-fx", "--fix-only": "-fo", "--fix-plan": "-fp",
    "--probe": "-pb", "--memory": "-me", "--swap": "-sp", "--cpus": "-cu", "--pids": "-pi", "--tmp-size": "-ts", "--ask": "-Q", "--ask-timeout": "-at",
    "--secret-env": "-se", "--api-key": "-ky", "--model": "-mm", "--effort": "-ef", "--show-thinking": "-sk", "--publish": "-pl", "--git-token-secret": "-gk", "--token-proxy": "-tp", "--git-logins": "-gn", "--rules": "-ru",
    "--log-debug": "-ld", "--llm": "-lm", "--llm-param": "-lp", "--no-llm-profile": "-nl", "--use-case": "-uc", "--llm-models": "-lo", "--llm-via": "-lv", "--llm-tools": "-lw", "--llm-translate": "-lz", "--llm-for": "-lf", "--vpn": "-vp", "--vpn-check": "-vc",
    "--vpn-bypass-host-ports": "-vb", "--vpn-bypass-tcp": "-vt", "--mode": "-mo",
    "--canaries": "-cn", "--no-canaries": "-nn", "--allow-package": "-ap", "--package-registry": "-pg", "--no-package-guard": "-ng", "--decide": "-dk",
    "--pentest-profile": "-pf", "--pentest-all": "-pa", "--pentest-scope": "-pz", "--pentest-rate": "-pq", "--pentest-window": "-pj",
    "--dns-lists": "-dl", "--no-dns-lists": "-nz",
    "--allow-send": "-sd",
    "--telemetry": "-tm", "--hermes-enable": "-he", "--qwen-enable": "-qe",
    "--llm-traffic": "-lt", "--llm-traffic-limit": "-ll", "--goose-enable": "-gx", "--budget": "-bu",
    "--openhands-enable": "-ox",
    "--nanobot-enable": "-nb",
    "--letta-enable": "-lx",
    "--opencode2-enable": "-oe",
    "--pi-enable": "-px",
    "--omp-enable": "-oh",
    "--vibe-enable": "-vx",
    "--zcode-enable": "-zx",
}
HELP_EPILOG = """\
Every option has a short form (shown above). One-letter forms can be bundled
(-Dn = --dangerously-skip-permissions --dry-run) and take a value directly
(-w~/src/app); two-letter forms such as -gl are options of their own. Arguments
for the agent itself follow --.

Hardware for the agent, safest first:
  1. A service on the host, reached over the network: ser2net or socat
     (serial ports, RFC 2217), openocd or gdbserver (debug probes), the adb
     server (Android devices), an inference server such as Ollama or
     llama.cpp (GPU), allowed with --allow-host-port PORT (Podman) or
     --allow-tcp IP:PORT. No host driver is exposed and replugging does not
     matter, but you run and set up the service.
  2. --device PATH: the device itself. Often works out of the box (GPU
     render nodes, /dev/kvm, cameras, sound, devices your desktop session
     grants you through udev's uaccess tag), but the agent reaches the
     device's driver in your host's kernel. Access through groups such as
     dialout, uucp or plugdev is not kept: allow your user with a udev rule.
  3. --gpu nvidia|dri|rocm: the GPU devices in one option, with the same
     trade-off as --device.

Examples (more in QUICKSTART.md):
  sandbox-ai AGENT                                 this directory as /work; detach: Ctrl-b d
  sandbox-ai AGENT -w ~/src/app -p development -D  PyPI, GitHub, both APIs; no prompts
  sandbox-ai AGENT -n                              show the plan, start nothing
  sandbox-ai AGENT -N web                          named web: sandbox-ai attach|stop|resume web
  sandbox-ai AGENT --no-keep -- -p "task"          a task whose HOME goes when it ends
"""

# The agents by the names their --help gives them (sandbox-ai --help lists them alike: tests/test_main_help.py).
AGENT_TITLES = {"claude": "Claude Code", "codex": "Codex", "opencode": "OpenCode", "opencode2": "OpenCode 2",
                "hermes": "Hermes Agent", "dsh": "DeepSeek Harness", "qwen": "Qwen Code", "goose": "Goose",
                "openhands": "OpenHands", "nanobot": "nanobot", "letta": "Letta Code", "pi": "Pi",
                "omp": "oh-my-pi", "vibe": "Mistral Vibe", "zcode": "ZCode"}
# The features of one agent (--AGENT-enable): in an agent's own --help under "Agent", the other agents' last (they
# apply to an agent started beside it with --with).
AGENT_FEATURES = {"hermes": "--hermes-enable", "qwen": "--qwen-enable", "goose": "--goose-enable",
                  "openhands": "--openhands-enable", "nanobot": "--nanobot-enable", "letta": "--letta-enable",
                  "opencode2": "--opencode2-enable", "pi": "--pi-enable", "omp": "--omp-enable",
                  "vibe": "--vibe-enable", "zcode": "--zcode-enable"}
OTHER_FEATURES = "Features of the other agents (for one started beside it with --with AGENT)"

HELP_GROUPS = [  # --help: options by topic, in this order
    ("Presets", ["--preset", "--preset-value"]),
    ("Security mode", ["--mode", "--mode-at-least"]),
    ("Workspace and files", ["--workspace", "--workspace-ro", "--hide", "--mount", "--copy", "--state-dir", "--config",
                             "--no-config", "--take-kept", "--no-take-kept", "--no-checkpoint", "--checkpoint-every",
                             "--checkpoint-mounts"]),
    ("Network", ["--profile", "--allow-host", "--allow-domain", "--allow-shared-wildcard", "--yes", "--allow-pypi", "--allow-github", "--allow-gitlab",
                 "--allow-kernel-org", "--allow-duckduckgo", "--allow-npm", "--frontier", "--allow", "--allow-tcp", "--allow-udp",
                 "--allow-host-port", "--no-provider-defaults", "--dns", "--nameserver", "--offline",
                 "--egress-all-allow", "--subnet", "--subnet6", "--network", "--ip", "--ip6"]),
    ("VPN and Tor", ["--vpn", "--vpn-check", "--vpn-bypass-host-ports", "--vpn-bypass-tcp"]),
    ("Connection proxy, approvals and privacy", ["--ask", "--ask-timeout", "--rules", "--allow-http", "--privacy-check",
                                                 "--privacy-rules", "--privacy-writes", "--no-inspect",
                                                 "--upstream-ca", "--address-by-name", "--no-proxy", "--canaries",
                                                 "--no-canaries", "--allow-package", "--package-registry",
                                                 "--no-package-guard",
                                                 "--dns-lists", "--no-dns-lists",
                                                 "--decide", "--pentest-profile", "--pentest-all", "--pentest-scope",
                                                 "--pentest-rate", "--pentest-window", "--allow-send", "--telemetry",
                                                 "--budget",
                                                 "--redact-activity", "--no-redact-activity"]),
    ("Git", ["--identity", "--git-identity", "--git-token-env", "--git-token-file", "--git-token-secret", "--git-logins", "--token-proxy",
             "--git-credentials"]),
    ("Agent", ["--model", "--effort", "--show-thinking", "--dangerously-skip-permissions", "--local-config",
               "--intro", "--no-intro", "--instructions", "--prompt", *AGENT_FEATURES.values()]),
    ("Model server (LLM)", ["--llm", "--use-case", "--llm-models", "--llm-via", "--llm-param", "--llm-tools",
                            "--llm-translate",
                            "--no-llm-profile", "--llm-for", "--llm-traffic", "--llm-traffic-limit"]),
    ("Login and secrets", ["--copy-auth", "--no-auth", "--auth-file", "--auth-from-session", "--auth-setup-token",
                           "--login", "--import-codex-auth",
                           "--claude-connectors", "--env", "--secret-env",
                           "--api-key", "--publish"]),
    ("MCP servers and helpers", ["--mcp", "--mcp-limits", "--mcp-mount", "--mcp-env", "--mcp-service", "--helper",
                                 "--ssh-key", "--with", "--no-companion-tabs"]),
    ("Kits, memory and plugins", ["--kit", "--kit-dir", "--skip-kit", "--no-default-kit", "--no-memory", "--no-plugins"]),
    ("Sessions and terminal", ["--name", "--name-style", "--project-name", "--keep", "--no-keep", "--session",
                               "--tmux", "--no-tmux"]),
    ("Display, sound and browser", ["--gui", "--gui-screen", "--gui-vnc", "--gui-wayland", "--audio", "--browser",
                                    "--browser-control", "--browser-profile", "--browser-tor-security"]),
    ("Cairn (task board)", ["--cairn", "--cairn-workers", "--cairn-origin", "--cairn-goal", "--cairn-hint",
                            "--cairn-board"]),
    ("ARTEX (pentest platform)", ["--artex", "--artex-data", "--artex-port"]),
    ("Hardware and limits", ["--device", "--gpu", "--memory", "--swap", "--cpus", "--pids", "--tmp-size"]),
    ("Engine", ["--backend", "--image", "--image-variant", "--service", "--nested-containers", "--podman-url", "--binary",
                "--runtime"]),
    ("Toolchains", ["--toolchain", "--toolchain-offline"]),
    ("Logs and checks", ["--log-dir", "--log-debug", "--dry-run", "--fix", "--fix-only", "--fix-plan", "--probe",
                         "--version", "--help"]),
]

LAUNCHER_PARTS = (
    "launcher_01_help_checks.py",
    "launcher_02_args_network_git.py",
    "launcher_03_fixes_mcp_checks.py",
    "launcher_04_validate_telemetry_logins.py",
    "launcher_05_codex_config_logins.py",
    "launcher_06_guards_spend_intro.py",
    "launcher_07_limits_traffic_environment.py",
    "launcher_08_pods_processes_bwrap.py",
    "launcher_09_manifests_presets_errors.py",
)


class LauncherParts:
    """This file's code is in parts (LAUNCHER_PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace. Its bytecode is cached like an import's (this file is run by
        every launcher command, from the cached bytecode of launcher/agent_sandbox.py)."""
        from importlib.machinery import SourceFileLoader
        path = str(Path(__file__).resolve().with_name(file))
        exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), globals())

    @classmethod
    def run_all(cls):
        for file in LAUNCHER_PARTS:
            cls.run_part(file)


LauncherParts.run_all()




if __name__ == "__main__":
    RUN_MODULES = {}  # (once_per_run: one instance of a helper module for the run)
    try:  # (run for another machine's `hosts run`: the commands this prints as that machine types them, via_host.py)
        _via = importlib.util.spec_from_file_location("sandbox_ai_via_host", HERE / "via_host.py")
        _via_host = importlib.util.module_from_spec(_via)
        _via.loader.exec_module(_via_host)
        _via_host.install(sys.argv[1:])
    except Exception:  # noqa: BLE001 - only the wording of hints
        pass
    try:
        result = main(sys.argv[1:])
        # A child killed by signal N reports -N; exit like a shell would (128 + N).
        sys.exit(result if result >= 0 else 128 - result)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        shown = full_text(exc) or explain_os_error(exc) or exc
        note_start_error(printable(str(shown)))
        print(SteadyStream.fitted(marked(f"agent-sandbox: {shown}", sys.stderr, error=True), sys.stderr),
              file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        # Ctrl+C before the agent ran or between the start's steps (its host lookup, the MCP servers, the pod): one
        # line, never Python's traceback; each step's clean-up ran on the way out. Ended by SIGINT, as a shell
        # knows it (130 there; a loop around the command stops too).
        with contextlib.suppress(Exception):  # (standard error closed: the end by SIGINT still comes)
            print("agent-sandbox: interrupted (Ctrl+C)", file=sys.stderr, flush=True)
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        os.kill(os.getpid(), signal.SIGINT)
        sys.exit(128 + signal.SIGINT)
