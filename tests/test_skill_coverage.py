"""The sandbox-ai skill names every command, subcommand and start option an agent in a sandbox has to know about to
tell the human the way on (user 2026-12-29: "prüfen und verifizieren dass der sandbox-ai skill up2date ist"; memory
skill-always-current). What is enumerated comes from sandbox-ai's own parsers - completion.commands(), each command's
parser and its subcommands, the start's HELP_GROUPS - so a command or option added later fails here until it is named
in the skill (scripts/skill_source/sandbox-ai.md.in) or left out below with the reason it does not concern an agent.

Every exclusion was reviewed (skill audit 2026-12-29). An exclusion that the skill names after all, or one of a command
or option that is no more, fails too: the lists never go stale."""
import argparse
import importlib.util
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gen = load("gen_skills_for_coverage", "scripts/gen_skills.py")
completion = load("completion_for_skill_coverage", "sandbox/completion.py")
s = load("sandbox_for_skill_coverage", "sandbox/agent_sandbox.py")

HUMANS = "the human's own management on the host; nothing an agent asks for"
# Top-level commands the skill does not name, each with why an agent needs no word of it.
COMMANDS_LEFT_OUT = {
    "board": "the app's board files (import/export of a whole setup): " + HUMANS,
    "list": "the skill names `sandbox-ai ps` for the same list",
    "rename": "renaming a start: " + HUMANS,
    "pause": "the human's control of the session",
    "stop": "the human's control of the session",
    "delete": "the human's control of the session",
    "gc": "disk clean-up of old sessions and caches: " + HUMANS,
    "bridge-stub": "internal: the end of a bridge inside a sandbox",
    "wizard": "the project file's editor and trust: the skill names `.sandbox-ai.json` (once trusted)",
    "doctor": "the host's set-up check: " + HUMANS,
    "logs": "the skill names `sandbox-ai safeguards RUN` (what was refused and what allows it) instead",
    "hosts": "managing other machines: the skill names `HOST:NAME` for a start there",
    "web": "the web interface's server: the skill names the web interface",
    "defaults": "the human's defaults file: " + HUMANS,
    "presets": "presets are named (`--preset`-less: a `pentest-*` preset, the presets coding-memory ...); managing them is "
               + HUMANS,
    "prompts": "the human's saved prompts: " + HUMANS,
    "demo-device": "a demo device for the app's tour: " + HUMANS,
    "identities": "the skill names `--identity NAME`; managing identities is " + HUMANS,
    "completion": "shell completion",
    "__complete": "internal: shell completion's helper",
    "usage": "the host's usage figures; the skill names budgets (`sandbox-ai spend raise`)",
    "cairn": "Cairn's worker table for the human; the skill names Cairn's board and API",
    "top": "a live view of the host's sandboxes: " + HUMANS,
    "stats": "statistics of past runs: " + HUMANS,
    "scan": "the host's scan of folders for hidden text: " + HUMANS,
    "supply-chain": "a host-side check of dependency files, not runnable inside a sandbox",
    "models": "the human's model catalogue; the skill names `--llm` and `sandbox-ai llm`",
    "install": "installing sandbox-ai: " + HUMANS,
    "uninstall": "removing sandbox-ai: " + HUMANS,
    "folder": "making host folders for a start (offered by the start itself): " + HUMANS,
}
# Subcommands of a named command that the skill does not name: {command: (subcommands, why)}.
SUBCOMMANDS_LEFT_OUT = {
    "session": ({"list", "attach", "pause", "resume", "stop", "delete", "status", "plan", "options", "export", "parts",
                 "import", "new-from", "preset"},
                "the human's management of sessions; the skill names copy, move, duplicate, memory and files"),
    "checkpoint": ({"create", "list", "show", "delete"}, "the skill names diff and restore, what the human undoes with"),
    "mcp": ({"tools", "start", "detach", "check", "selftest", "exchange", "stop", "remove", "logout", "endpoint",
             "export", "import", "copy", "pull", "image-load"},
            "managing servers on the host; the skill names list, catalog, add, attach, change, allow, show, logs, "
            "update, restart, set, login"),
    "bridge": ({"list", "show", "revoke", "resume"}, "the skill says only the human makes or revokes a bridge"),
    "kits": ({"show", "new", "add-skill", "new-skill", "remove-skill", "add-plugin", "remove-plugin", "enable-plugin",
              "disable-plugin", "add-marketplace", "remove-marketplace", "import-marketplace", "add-hook", "remove-hook",
              "host-list", "host-show", "host-export", "pack", "receive", "host-import", "detach", "delete", "connectors"},
             "editing kits on the host; the skill names list, attach, trust-hooks and restart-agent (connectors: "
             "Claude Code's own section)"),
    "net": ({"list", "peek", "stop", "revoke"}, "the human's view and revocation; the skill names allow, show, cut, "
                                               "untaint and resume-writes"),
    "notify": ({"list", "add", "remove", "test", "link", "events"}, "setting up the human's phone: " + HUMANS),
    "approvals": ({"watch", "show", "history", "remembered", "forget", "blocked", "decided", "profile", "profiles",
                   "relay", "callback"},
                  "the human's answering tools; the skill names list, allow, deny, ask-again, kinds and all"),
    "packages": ({"status", "sync", "update", "check", "forget", "list", "build"},
                 "the advisory copy on the host; the skill names allow"),
    "dns-lists": ({"catalog", "status", "enable", "disable", "sync", "check", "allow", "forget", "list", "mute",
                   "unmute", "hits"}, "the human's blocklists; the skill says a refusal names its list"),
    "secret-guard": ({"status", "forget", "list"}, "the skill names allow"),
    "canaries": ({"list"}, "the skill names log and resume"),
    "secrets": ({"list", "backend", "status", "password", "unlock", "lock", "delete", "remove", "send", "relay",
                 "rename", "revoke"}, "the human's keyring; the skill names set, move and give"),
    "ssh-keys": ({"add", "list", "show", "remove", "log", "sessions", "watch", "inject", "kill", "replay"},
                 "the human's keys and the recordings of their use; the skill names attach"),
    "llm": ({"params", "profiles", "recommend", "providers", "list", "show", "remove", "clone", "share", "unshare",
             "sync", "receive", "tunnel", "tunnels", "models", "status", "limits", "detect", "unload", "check",
             "traffic"}, "the human's model servers; the skill names add, set, load and loaded"),
    "vpn": ({"add", "set", "rotate", "list", "show", "remove"}, "the human's VPN profiles; the skill names check"),
    "team": ({"list", "show", "post", "stop", "delete"},
             "the human's team control; the skill names start, from-session, add-member, remove-member"),
    "agents": ({"list", "swap"}, "the skill names add and remove"),
    "browser": ({"stop", "size", "open", "status"}, "the human's control of the session browser; the skill names start"),
    "tor": ({"log"}, "Tor's own log for the human; the skill names status and new-identity"),
    "service": ({"remove", "restart", "files", "get", "catalog"},
                "the human's control of services; the skill names add and list (catalog: list's alias)"),
    "git-logins": ({"list", "edit", "remove", "check", "revoke"}, "the skill names add and give"),
    "publish-logins": ({"list", "edit", "remove", "check", "kinds", "give"}, "the skill names add (with --publish)"),
    "images": ({"packages", "check", "new", "remove", "history", "list", "templates", "os", "search", "derive", "prep",
                "build-plan", "build-hash", "layer"},
               "the human's image store; the skill names extend, recipe, pull and build-image"),
    "devices": ({"list", "scan"}, "the skill names add and remove"),
    "workspace": ({"list", "remove"}, "the skill names add and review"),
    "toolchain": ({"list", "show", "remove"}, "the skill names catalog, add, attach, detach and update"),
    "rules": ({"check", "reload", "builtin", "audit", "receive"}, "writing rulesets: " + HUMANS + "; the skill names show"),
    "schedule": ({"add", "list", "show", "history", "report", "pause", "resume", "run-now", "remove", "enable",
                  "disable", "tick"}, "setting up scheduled runs: " + HUMANS),
    "spend": ({"run", "prices", "limit"}, "the skill names raise"),
    "artex": ({"data"}, "carrying ARTEX's findings along a copy or move: " + HUMANS),
}
# Start options (HELP_GROUPS) the skill does not name, each with why.
_START = {
    "the human's choice of what starts, irrelevant to what the agent meets": (
        "--preset", "--preset-value", "--config", "--no-config", "--take-kept", "--no-take-kept", "--copy", "--model",
        "--effort", "--show-thinking", "--local-config", "--instructions", "--name-style", "--project-name",
        "--session", "--tmux", "--no-tmux", "--no-companion-tabs", "--kit-dir", "--no-default-kit", "--no-plugins",
        "--backend", "--image", "--podman-url", "--binary", "--runtime", "--gui-screen", "--browser-profile",
        "--browser-tor-security", "--log-dir", "--log-debug", "--dry-run", "--fix-only", "--probe", "--version",
        "--help"),
    "a floor the administrator or the human set; the skill names `--mode` and the mode a stricter one refuses": (
        "--mode-at-least",),
    "the workspaces' safety net (the skill names checkpoints and `sandbox-ai checkpoint restore`)": (
        "--no-checkpoint", "--checkpoint-every", "--checkpoint-mounts"),
    "a read-only workspace is said in INTRO.md; the skill names `workspace add --ro`": ("--workspace-ro",),
    "network plumbing the skill covers by what it opens (`--allow-*`, the profiles, `--mode lax`/`open`)": (
        "--allow-shared-wildcard", "--frontier", "--no-provider-defaults", "--egress-all-allow", "--subnet", "--subnet6",
        "--network", "--ip", "--ip6", "--vpn-check", "--address-by-name", "--no-proxy"),
    "the proxy's checks the human sets; the skill tells the agent the refusal's words and the decision that lifts it "
    "(`--decide`, `--allow-package`, `--allow-send`, the URL guard's pentest profile)": (
        "--rules", "--allow-http", "--privacy-check", "--privacy-rules", "--privacy-writes", "--canaries",
        "--no-canaries", "--package-registry", "--no-package-guard", "--dns-lists", "--no-dns-lists",
        "--pentest-profile", "--pentest-scope", "--pentest-rate", "--pentest-window", "--redact-activity",
        "--no-redact-activity"),
    "telemetry is always off; the skill says so (an agent's telemetry option is refused)": ("--telemetry",),
    "the human's own permission switch of the agent": ("--dangerously-skip-permissions",),
    "the intro is named by its file and `--no-intro`": ("--intro",),
    "the model server's settings; the skill names `--llm`, `--llm-via` and `sandbox-ai llm set NAME --param`": (
        "--use-case", "--llm-models", "--llm-param", "--llm-tools", "--llm-translate", "--no-llm-profile", "--llm-for",
        "--llm-traffic", "--llm-traffic-limit"),
    "how the agent's login is given at a start; the skill names `--auth-setup-token` and `sandbox-ai login give`": (
        "--copy-auth", "--no-auth", "--auth-file", "--auth-from-session", "--import-codex-auth"),
    "an MCP server's environment: the human's set-up of the server": ("--mcp-env",),
    "Claude Code's own (its section in the skill names them)": ("--auth-setup-token", "--claude-connectors"),
    "the proxy's Git logins are on by default; the skill names `sandbox-ai git-logins`": ("--git-logins",),
    "Cairn's set-up by the human; the skill names `--cairn` and its board's API": (
        "--cairn-workers", "--cairn-origin", "--cairn-goal", "--cairn-hint", "--cairn-board"),
    "ARTEX's set-up by the human; the skill names `--artex` and its API": ("--artex-data", "--artex-port"),
}
START_OPTIONS_LEFT_OUT = {option: why for why, options in _START.items() for option in options}


@pytest.fixture(scope="module")
def texts():
    """{agent: its sandbox-ai skill, flattened to one line}."""
    found = gen.render()
    return {path.split("/")[2]: " ".join(text.split()) for path, text in found.items()
            if path.endswith("sandbox-ai/SKILL.md")}


def said(text, command, sub=None):
    """TEXT (a flattened skill) names `sandbox-ai COMMAND` - or, with SUB, COMMAND's subcommand SUB in a command line
    (`sandbox-ai COMMAND SUB`, `COMMAND SUB`, `COMMAND a|SUB|b`)."""
    if sub is None:
        return re.search(rf"sandbox-ai {re.escape(command)}(?![\w-])", text) is not None
    return re.search(rf"(?:sandbox-ai |`){re.escape(command)} (?:[\w-]+\|)*{re.escape(sub)}(?![\w-])", text) is not None


def options_said(text):
    return set(re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", text))


def commands():
    """The top-level commands an agent could be told of (the agents' own names are start commands, checked apart)."""
    return [command for command in completion.commands() if command not in completion.AGENTS]


def subcommands(command):
    found = completion.parser_of(command)
    for action in getattr(found, "_actions", ()):
        if isinstance(action, argparse._SubParsersAction):
            return list(action.choices)
    return []


def start_options():
    return [option for _, options in s.HELP_GROUPS for option in options]


def missing_commands(text):
    return [c for c in commands() if not said(text, c) and c not in COMMANDS_LEFT_OUT]


def missing_subcommands(text):
    found = []
    for command in commands():
        if not said(text, command):
            continue
        left_out = SUBCOMMANDS_LEFT_OUT.get(command, (set(), ""))[0]
        found += [f"{command} {sub}" for sub in subcommands(command) if not said(text, command, sub) and sub not in left_out]
    return found


def missing_options(agent, text):
    named = options_said(text)
    own = s.AGENT_FEATURES.get(agent)
    others = set(s.AGENT_FEATURES.values()) - {own}
    return [o for o in start_options() if o not in named and o not in START_OPTIONS_LEFT_OUT and o not in others]


def test_every_command_an_agent_needs_is_named(texts):
    for agent, text in texts.items():
        assert not missing_commands(text), (f"{agent}: commands neither in the skill nor in COMMANDS_LEFT_OUT (name "
                                            f"them in scripts/skill_source/sandbox-ai.md.in, or say why not): "
                                            f"{missing_commands(text)}")


def test_every_subcommand_an_agent_needs_is_named(texts):
    for agent, text in texts.items():
        assert not missing_subcommands(text), f"{agent}: subcommands not named nor left out: {missing_subcommands(text)}"


def test_every_start_option_an_agent_needs_is_named(texts):
    """Each option of the start's --help groups, and the agent's own feature switch (--AGENT-enable) in its own
    skill; another agent's switch is that agent's."""
    for agent, text in texts.items():
        assert not missing_options(agent, text), f"{agent}: start options not named nor left out: " \
                                                 f"{missing_options(agent, text)}"
        if agent in s.AGENT_FEATURES:
            assert s.AGENT_FEATURES[agent] in options_said(text), agent


def test_every_agent_is_told_its_own_start_command(texts):
    for agent, text in texts.items():
        assert said(text, agent), agent


def test_the_lists_of_what_is_left_out_are_not_stale(texts):
    """An exclusion names a real command, subcommand or option, and one the skill does not name for every agent (once
    it does, the exclusion goes; one agent's own section may name it: Claude Code's `kits connectors`)."""
    every = list(texts.values())
    known = set(commands())
    assert set(COMMANDS_LEFT_OUT) <= known, sorted(set(COMMANDS_LEFT_OUT) - known)
    stale = [c for c in COMMANDS_LEFT_OUT if all(said(text, c) for text in every)]
    assert not stale, stale
    for command, (subs, why) in SUBCOMMANDS_LEFT_OUT.items():
        assert why and set(subs) <= set(subcommands(command)), (command, sorted(set(subs) - set(subcommands(command))))
        assert not [sub for sub in subs if all(said(text, command, sub) for text in every)], command
    assert set(START_OPTIONS_LEFT_OUT) <= set(start_options()), sorted(set(START_OPTIONS_LEFT_OUT) - set(start_options()))
    stale = [o for o in START_OPTIONS_LEFT_OUT if all(o in options_said(text) for text in every)]
    assert not stale, stale


def test_the_check_catches_a_new_command_subcommand_and_option(texts, monkeypatch):
    """A command, subcommand or start option added to sandbox-ai and not named in the skill is found."""
    text = texts["claude"]
    every = completion.commands()
    monkeypatch.setattr(completion, "commands", lambda: [*every, "brand-new"])
    assert missing_commands(text) == ["brand-new"]
    monkeypatch.undo()
    real = subcommands
    monkeypatch.setitem(globals(), "subcommands", lambda command: [*real(command), "fresh"] if command == "net" else
                        real(command))
    assert missing_subcommands(text) == ["net fresh"]
    monkeypatch.undo()
    monkeypatch.setattr(s, "HELP_GROUPS", [*s.HELP_GROUPS, ("New", ["--brand-new-option"])])
    assert missing_options("claude", text) == ["--brand-new-option"]
    # ... and a word in the skill is what makes it named.
    assert said("sandbox-ai pentest RUN", "pentest") and not said("sandbox-ai pentests RUN", "pentest")
    assert said("`approvals allow|deny|ask-again ID`", "approvals", "deny")
