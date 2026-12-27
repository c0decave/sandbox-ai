#!/usr/bin/env python3
"""Mistral Vibe (mistralai/mistral-vibe, Apache-2.0: the `vibe` coding agent of Mistral AI, a Rust terminal client with a
Python app server and a Rust harness) as a sandbox-ai agent: what upstream does that a sandbox turns off, the switches that
turn each part on again (--vibe-enable, the form of --omp-enable), Vibe's variables and the settings sandbox-ai gives it.

Vibe resolves its settings from, lowest first: the schema's defaults, the model catalog, GrowthBook experiments, the
user's ~/.vibe/config.toml, the project's .vibe/config.toml, the VIBE_* environment variables, the runtime overrides, an
agent profile and, last, an organisation's managed configuration (fetched from chat.mistral.ai). It has no read-only
configuration file of its own, so sandbox-ai's settings are the variables: they win over every file of the user's and of
the project's (an agent profile and the managed configuration are above them: a profile cannot turn telemetry on, and the
proxy never lets the managed configuration in), they live in the container's environment (the image sets them too) and
the telemetry guard (telemetry_guard.py: the .pth of Vibe's venv) pins the telemetry ones in every Python process of
Vibe's. No file is written into the sandbox's HOME: --llm's provider and model, the --mcp servers and the waits are
variables as well (VIBE_PROVIDERS, VIBE_MODELS, VIBE_ACTIVE_MODEL, VIBE_MCP_SERVERS ...), so nothing of the user's own
~/.vibe/config.toml is replaced or kept apart.

Vibe has no offline switch of its own: what it opens by itself (usage events and experiments on Mistral's servers, crash
reports on Sentry, the model catalog, the connector list, the account and plan lookups, the update check on PyPI) is
closed by those variables and, for the rest, by the connection proxy (telemetry_rules).

The review behind every default here: docs/VIBE_REVIEW.md (Mistral Vibe 3.1.5, updated to 3.2.1).

Standard library only.
"""
import json
import re

# The release reviewed and built into localhost/vibe-sandbox (Containerfile.vibe): the newest one at least 14 days old
# when it was taken in (3.1.5 on 2026-12-12; updated 2026-12-21 to 3.2.1, PyPI and GitHub release 2026-12-03; 3.2.2 and
# later are younger than 14 days). PACKAGE==VERSION from PyPI with its dependencies (all exact pins of its own metadata)
# hash-locked from files published before LOCK_BEFORE (scripts/vibe_lock.py, Containerfile.vibe.lock): at least 14 days
# before the update. Wheels only: the wheel carries the terminal client and the harness' native module.
PACKAGE = "mistral-vibe"
VERSION = "3.2.1"
PUBLISHED = "2026-12-03"
COMMIT = "0634fdb8368ad71b1f52597c2ad82339f5163d87"
PYTHON = "3.14"  # Vibe's documented one (uv's own CPython build); it needs a GIL build of 3.12 or later
LOCK_BEFORE = "2026-12-07T00:00:00Z"
REPOSITORY = "https://github.com/mistralai/mistral-vibe"
NAME = "Mistral Vibe"
HOME_DIR = ".vibe"  # Vibe's folder in the HOME (VIBE_HOME): config.toml, .env, AGENTS.md, skills, logs and its sessions
STORAGE = HOME_DIR + "/logs/session"  # its sessions
MEMORY_NOTES = HOME_DIR + "/AGENTS.md"  # sandbox-ai's project notes for Vibe (kits.MEMORY_FILE); Vibe reads it itself
LLM_PROVIDER = "sandbox-ai"  # --llm: the provider (and the model's alias) llm.vibe_llm sets
LLM_KEY_VARIABLE = "SANDBOX_AI_LLM_KEY"  # the variable that holds --llm's key (the placeholder; the proxy swaps it)
DANGER_ARGS = ["--auto-approve"]  # -D: Vibe asks before tools by default (accept-edits); --auto-approve (--yolo) does not
EFFORTS = ("off", "low", "medium", "high", "xhigh", "max")  # --effort: Vibe's --thinking
NOTE_SKILL = "sandbox-ai-run"  # the skill that carries the start's note (the run's network, the intro's line)
INSTRUCTIONS_AGENT = "sandbox-ai"  # the agent profile (~/.vibe/agents/sandbox-ai.toml) that replaces Vibe's system prompt
INSTRUCTIONS_PROMPT = "sandbox-ai-system"  # its system_prompt_id: the prompt file ~/.vibe/prompts/sandbox-ai-system.md
AGENTS_TARGET = HOME_DIR + "/agents"  # (in the sandbox's HOME) where the profile is mounted, read-only
PROMPTS_TARGET = HOME_DIR + "/prompts"  # (in the sandbox's HOME) where the prompt file is mounted, read-only
SESSION_DIR = "vibe"  # (the module has no read-only directory of its own; the launcher mounts none)
MANAGED_DIR = None

# What Vibe opens by itself, measured with 3.1.5 (a logging TLS proxy that refuses all, interactive in a pty, a Mistral
# key in the environment; without a key of Mistral's none of it happens: headless -p and a started terminal client with
# --llm only reach the model server). Hosts of Mistral that Vibe takes a Mistral key to.
ACCOUNT_HOSTS = ("console.mistral.ai", "auth.mistral.ai", "chat.mistral.ai")
API_HOST = "api.mistral.ai"

# What --vibe-enable turns on again, each with the hosts it opens (TCP/443, pinned like --allow-host), the variables it
# sets to true (the settings sandbox-ai pins false), and the paths of Mistral's API it lets through.
FEATURES = {
    "model-catalog": {
        "hosts": [],
        "env": ["VIBE_ENABLE_MODEL_CATALOG"],
        "paths": [("api.mistral.ai", "/v1/model-catalog/**")],
        "help": "Mistral's model catalog (the models of your account, fetched from api.mistral.ai with your key and "
                "cached); without it Vibe has the built-in models"},
    "updates": {
        "hosts": ["pypi.org"],
        "env": ["VIBE_ENABLE_UPDATE_CHECKS"],
        "help": "Vibe's version check at start (the PyPI index): a notice only; Vibe itself is updated by a new "
                "review and sandbox-ai build vibe (its install is read-only, vibe update is refused)"},
    "account": {
        "hosts": list(ACCOUNT_HOSTS),
        "env": [],
        "paths": [("api.mistral.ai", "/v1/users/**"), ("api.mistral.ai", "/v1/billing/**"),
                  ("console.mistral.ai", "/**"), ("auth.mistral.ai", "/**"), ("chat.mistral.ai", "/**")],
        "help": "your Mistral account: the sign-in in the browser, the plan and the budget (console, auth and chat on "
                "mistral.ai); without it the key of --api-key is all Vibe has, and no lookup of your account is made"},
    "connectors": {
        "hosts": [],
        "env": ["VIBE_ENABLE_CONNECTORS"],
        "paths": [("api.mistral.ai", "/v1/connectors/**")],
        "help": "Mistral's connectors (the web search of La Plateforme, document libraries) through api.mistral.ai "
                "with your key; without it Vibe has no connector tools"},
}
FEATURE_SYNTAX = re.compile(r"[a-z][a-z-]*")

# Telemetry is never switchable for Vibe (the user's rule): no feature, no --telemetry level and no option of the start
# turns it on. What Vibe sends that a user did not ask for, read in 3.1.5's source and measured (docs/VIBE_REVIEW.md):
#  - Usage events (enable_telemetry, on by default; vibe/core/telemetry/send.py, the Rust client's events): POSTed to
#    api.mistral.ai/v1/datalake/events with the Mistral key: VIBE_ENABLE_TELEMETRY=false (the environment layer is above
#    the user's and the project's file; an agent profile or a project can turn it off, never on), the path refused by
#    the proxy.
#  - Experiments (GrowthBook, experiments.mistral.services, only with telemetry on): VIBE_EXPERIMENTS__ENABLE=false,
#    the host refused.
#  - OpenTelemetry traces (enable_otel, off by default, needs telemetry): VIBE_ENABLE_OTEL=false.
#  - Crash reports (Sentry, in the wheel's Rust client and its Python app server: the DSNs are compiled in, SENTRY_DSN and
#    VIBE_CRASH_REPORT_DSN name others): off with enable_telemetry; the Sentry hosts refused, both variables refused by
#    the guard.
TELEMETRY_HOSTS = ("o4507101628137472.ingest.de.sentry.io", "*.ingest.de.sentry.io", "*.ingest.sentry.io",
                   "*.ingest.us.sentry.io", "experiments.mistral.services")
TELEMETRY_PATHS = (("api.mistral.ai", "/v1/datalake/**"),)
TELEMETRY_ENV = {
    "VIBE_ENABLE_TELEMETRY": "false",  # enable_telemetry: the usage events, the experiments, the crash reports
    "VIBE_ENABLE_OTEL": "false",  # enable_otel: traces (off by default; also needs telemetry)
    "VIBE_EXPERIMENTS__ENABLE": "false",  # experiments.enable: the GrowthBook evaluation
}
# Variables that would reach the telemetry hosts or take a pin away (the guard refuses them with any value).
NEVER_ENV = ("SENTRY_DSN", "VIBE_CRASH_REPORT_DSN")
# Every start's other variables (a feature sets its own to true): no update check, no automatic update, no model
# catalog, no connector list, no remote plugins, no registry skills, and no read of the system keyring (a sandbox has no
# secret service; Vibe's key comes from the environment, which is the placeholder sandbox-ai's proxy swaps).
BASE_ENV = {
    "VIBE_ENABLE_UPDATE_CHECKS": "false",
    "VIBE_ENABLE_AUTO_UPDATE": "false",
    "VIBE_ENABLE_MODEL_CATALOG": "false",
    "VIBE_ENABLE_CONNECTORS": "false",
    "VIBE_EXPERIMENTAL_ENABLE_REMOTE_PLUGINS": "false",
    "VIBE_EXPERIMENTAL_ENABLE_REGISTRY_SKILLS": "false",
    "VIBE_TEST_DISABLE_KEYRING": "1",
}

# The arguments that would undo a default. Always: Vibe updating itself (its install is read-only), and its own setup of
# an API key (it would write a real key into the sandbox's HOME: keys come with --api-key and stay with the proxy).
ALWAYS_REFUSED = {
    "update": "vibe update updates Vibe itself, whose install is read-only in the sandbox (a new Vibe is a new review, "
              "then sandbox-ai build vibe)",
    "--check-upgrade": "--check-upgrade updates Vibe itself, whose install is read-only in the sandbox (a new Vibe is a "
                       "new review, then sandbox-ai build vibe)",
    "--setup": "--setup would keep a real API key in the sandbox's HOME; give the key with --api-key "
               "api.mistral.ai=MISTRAL_API_KEY (it stays outside, the proxy puts it on the wire) or use --llm",
}


def parse(values):
    """The features of --vibe-enable FEATURE[,FEATURE...] (repeatable), each once, in the order given. ValueError
    names what is unknown."""
    found = []
    for value in values or []:
        for part in str(value).split(","):
            name = part.strip().lower()
            if not name:
                continue
            if not FEATURE_SYNTAX.fullmatch(name) or name not in FEATURES:
                raise ValueError(f"--vibe-enable {part.strip()!r}: not a Mistral Vibe feature; one of "
                                 f"{', '.join(FEATURES)}")
            if name not in found:
                found.append(name)
    return found


def features(a):
    """The features this start turns on (none when it is not Vibe's)."""
    return parse(getattr(a, "vibe_enable", None)) if getattr(a, "agent", None) == "vibe" else []


def hosts(names):
    """The hosts the features NAMES open, each once."""
    return list(dict.fromkeys(host for name in names for host in FEATURES[name]["hosts"]))


def network_options(a):
    """The features' hosts as the launcher's own --allow-host. Errors are left to check()."""
    try:
        names = features(a)
    except ValueError:
        return
    if getattr(a, "offline", False):
        return  # check() refuses the combination
    for host in hosts(names):
        if host not in a.allow_host:
            a.allow_host.append(host)


def agent_options(args):
    """The options among the agent's arguments ARGS (before a "--" of their own)."""
    return list(args[:args.index("--")]) if "--" in args else list(args)


def refused_arg(args, names=()):
    """(argument, why) of the first agent argument that a sandbox refuses, or None."""
    options = agent_options(args or [])
    first = options[0] if options else None
    if first in ALWAYS_REFUSED:
        return first, ALWAYS_REFUSED[first]
    for arg in options:
        name = arg.partition("=")[0]
        if name in ("--check-upgrade", "--setup"):
            return arg, ALWAYS_REFUSED[name]
    return None


def check(a, hooks_active=False, companions=()):
    """Refuse what Vibe cannot do in a sandbox (yet), before anything starts."""
    if getattr(a, "vibe_enable", None) and a.agent != "vibe" and "vibe" not in companions:
        raise ValueError(f"--vibe-enable is for Mistral Vibe (sandbox-ai vibe, or --with vibe), not {a.agent}")
    if a.agent != "vibe" and "vibe" not in companions:
        return
    names = parse(getattr(a, "vibe_enable", None)) if a.agent == "vibe" or "vibe" in companions else []
    if hooks_active:
        raise ValueError("rules for the agent's own tools (a ruleset's \"tool\" rules, the security mode paranoid's) "
                         "cannot be enforced for Mistral Vibe: version 3.2.1 reads hooks only from hooks.toml files of "
                         "the user's home and of the project (the agent can change both) and from plugins, no layer "
                         "a start can install; start without them, in the mode high or laxer (the network, MCP and "
                         "device rules hold as for every agent: its web fetches meet the HTTP rules at the connection "
                         "proxy)")
    refused = refused_arg((getattr(a, "agent_args", None) or []) if a.agent == "vibe" else [], names)
    if refused:
        raise ValueError(f"{refused[0]} in Mistral Vibe's arguments: {refused[1]}")
    check_telemetry(a)
    if names and getattr(a, "offline", False):
        raise ValueError(f"--vibe-enable {','.join(names)} needs the network; drop --offline")


def host_matches_any(host, pattern):
    """HOST and PATTERN (each a name or *.DOMAIN) can name the same server (the launcher's rule)."""
    host, pattern = host.lower().rstrip("."), pattern.lower().rstrip(".")
    bare = lambda value: value[2:] if value.startswith("*.") else value  # noqa: E731
    return host == pattern or bare(host).endswith("." + bare(pattern)) or bare(pattern).endswith("." + bare(host)) \
        or bare(host) == bare(pattern)


def telemetry_hosts_in(values):
    """The TELEMETRY_HOSTS that host names or *.DOMAIN patterns VALUES would reach."""
    return sorted({telemetry for value in values for telemetry in TELEMETRY_HOSTS
                   if host_matches_any(str(value), telemetry)})


def drop_fix(a):
    """The fix of a start that opens a telemetry host: the --allow-domain that opened one, else that --allow-host."""
    for value in getattr(a, "allow_domain", None) or []:
        name = str(value).lower()
        if telemetry_hosts_in([name, "*." + name]):
            return f"drop --allow-domain {value}"
    return "drop that --allow-host"


def check_telemetry(a):
    """Vibe's telemetry is never reachable: refused, a start that would open one of TELEMETRY_HOSTS (--allow-host, a
    wildcard over it), let it or api.mistral.ai (whose telemetry path the proxy refuses) pass the proxy unseen
    (--no-inspect), or open everything without the proxy that refuses them (--egress-all-allow with --no-proxy)."""
    opened = telemetry_hosts_in(getattr(a, "allow_host", []) or [])
    if opened:
        raise ValueError(f"Mistral Vibe's telemetry is always off: {', '.join(opened)} is never opened for it; "
                         + drop_fix(a))
    hidden = list(getattr(a, "no_inspect", []) or [])
    unseen = telemetry_hosts_in(hidden) + sorted({host for host, _ in TELEMETRY_PATHS
                                                  if any(host_matches_any(str(value), host) for value in hidden)})
    if unseen:
        raise ValueError(f"Mistral Vibe's telemetry is always off: the proxy must see {', '.join(unseen)} to refuse "
                         "it; drop that --no-inspect")
    if getattr(a, "egress_all_allow", False) and getattr(a, "no_proxy", False):
        raise ValueError("Mistral Vibe's telemetry is always off: --egress-all-allow without the connection proxy "
                         "would let it out; keep the proxy (drop --no-proxy)")


def rule_hosts():
    """The hosts the proxy's rules refuse: each of TELEMETRY_HOSTS, and for a *.DOMAIN DOMAIN itself as well (a rule
    for *.DOMAIN covers only the names below it; telemetry_hosts_in counts DOMAIN as one of them)."""
    return list(dict.fromkeys(name for host in TELEMETRY_HOSTS
                              for name in ((host, host[2:]) if host.startswith("*.") else (host,))))


def telemetry_rules(a=None):
    """The proxy's rules for every Vibe run (the ruleset "telemetry"): each of rule_hosts() and the usage events on
    Mistral's API refused, an organisation's managed configuration (it would win over every setting) refused, and what
    Vibe asks of Mistral's servers with your key beyond the model - the model catalog, the connector list, the account
    and plan lookups, the PyPI version check - refused quietly unless its --vibe-enable feature (a host the start opens
    for another reason - --allow-host, --api-key's provider - is not refused whole: only these paths are)."""
    rules = [{"id": f"telemetry-vibe-{number}", "host": host, "path": "/**", "decision": "deny",
              "reason": "Mistral Vibe's telemetry is always off"} for number, host in enumerate(rule_hosts(), 1)]
    rules += [{"id": f"telemetry-vibe-path-{number}", "host": host, "path": path, "decision": "deny",
               "reason": "Mistral Vibe's telemetry is always off"} for number, (host, path) in enumerate(TELEMETRY_PATHS, 1)]
    rules.append({"id": "vibe-never-managed-config", "host": "chat.mistral.ai", "path": "/api/v1/code/managed-config/**",
                  "decision": "deny", "reason": "an organisation's managed configuration would win over sandbox-ai's "
                                                "settings (never fetched)"})
    names = features(a) if a is not None else []
    number = 0
    for feature, spec in FEATURES.items():
        if feature in names:
            continue
        for host, path in spec.get("paths", []):
            number += 1
            rules.append({"id": f"vibe-{feature}-{number}", "host": host, "path": path, "decision": "deny",
                          "reason": f"Mistral Vibe's {feature} (--vibe-enable {feature} opens it)"})
    if "updates" not in names:
        rules.append({"id": "vibe-updates", "host": "pypi.org", "path": "/simple/mistral-vibe/**", "decision": "deny",
                      "reason": "Mistral Vibe's version check (--vibe-enable updates opens it)"})
    return rules


def mcp_servers(names, bridge_args, timeouts=None, startup=30):
    """Vibe's mcp_servers (VIBE_MCP_SERVERS: a JSON list) for the --mcp servers NAMES: each a stdio server that runs the
    launcher's bridge (BRIDGE_ARGS(name)), named sandbox_ai_NAME (Vibe's tools of it: mcp_sandbox_ai_NAME.TOOL, found
    through its search_tool_functions; measured), with its wait for one call from TIMEOUTS ({name: seconds}) when
    given."""
    timeouts = timeouts or {}
    return [{"name": f"sandbox_ai_{name}", "transport": "stdio", "command": "python3", "args": list(bridge_args(name)),
             "startup_timeout_sec": startup, **({"tool_timeout_sec": timeouts[name]} if timeouts.get(name) else {})}
            for name in dict.fromkeys(names)]


def note_skill(text):
    """SKILL.md of the start's note (how this run reaches the network through its Tor or VPN, the line that names
    /sandbox/session/INTRO.md: what the sandbox has, and --llm's loop guard) for Vibe: a skill sandbox-ai puts beside
    the kits' (Vibe lists a skill's name and description in its system prompt and loads the rest when the model asks:
    there is no always-loaded kind)."""
    return ("---\nname: " + NOTE_SKILL + "\ndescription: " + json.dumps(
        "Read this first in every task: what sandbox-ai tells you about this run (its network, what the sandbox has, "
        "the limits of your model server).") + "\n---\n\n# This run\n\n" + text.strip() + "\n")


def instructions_profile():
    """The agent profile that replaces Vibe's own system prompt (agents/sandbox-ai.toml): its system_prompt_id names the
    prompt file (INSTRUCTIONS_PROMPT). Vibe 3.1.5's terminal client has no option for it (--system-prompt-file is for
    headless runs only); an agent profile's prompt is what the app server gives its session as the base of the system
    prompt, in place of Vibe's own behaviour text (its project context, AGENTS.md, skills and tool sections still follow)."""
    return ('display_name = "sandbox-ai instructions"\n'
            'description = "Vibe with the instructions you gave sandbox-ai as its system prompt"\n'
            f'system_prompt_id = "{INSTRUCTIONS_PROMPT}"\n')


def instructions_prompt(text):
    """The prompt file (prompts/sandbox-ai-system.md) with the instructions TEXT that replace Vibe's system prompt."""
    return text.strip() + "\n"


def environment(a, servers=None, llm=None, replaced=False):
    """Vibe's variables: the settings sandbox-ai pins (BASE_ENV, each feature's own set to true), the telemetry opt-outs
    (never dropped), the --mcp servers (SERVERS: mcp_servers) and --llm's provider, model and waits (LLM: llm.vibe_llm's
    {"providers", "models", "alias", "waits", "key"}). REPLACED: the instructions replace Vibe's system prompt, so its
    default agent is the profile that carries them (instructions_profile; an --agent of yours wins)."""
    env = dict(BASE_ENV)
    if replaced:
        env["VIBE_DEFAULT_AGENT"] = INSTRUCTIONS_AGENT
    for name in features(a):
        for variable in FEATURES[name].get("env", []):
            env[variable] = "true"
    env.update(TELEMETRY_ENV)
    if servers:
        env["VIBE_MCP_SERVERS"] = json.dumps(servers)
    if llm:
        env.update({"VIBE_PROVIDERS": json.dumps(llm["providers"]), "VIBE_MODELS": json.dumps(llm["models"]),
                    "VIBE_ACTIVE_MODEL": llm["alias"], "VIBE_ENABLE_BUILTIN_MODELS": "false",
                    **{name: str(value) for name, value in (llm.get("waits") or {}).items()}})
    return env


def model_effort_args(a):
    """Vibe's own arguments for --model (the alias of one of its models; without --llm, whose model
    llm.agent_environment gives) and --effort (--thinking)."""
    args = []
    model = getattr(a, "model", None)
    if model and not getattr(a, "llm", None):
        args += ["--model", model]
    if getattr(a, "effort", None):
        args += ["--thinking", a.effort]
    return args


def plan(a):
    """The dry run's "vibe": the reviewed release, its variables, what is on and what stays off."""
    names = features(a)
    return {"version": VERSION, "published": PUBLISHED, "commit": COMMIT, "package": f"{PACKAGE}=={VERSION}",
            "python": PYTHON, "repository": REPOSITORY, "configuration": "variables (VIBE_*), no file written",
            "sessions": "~/" + STORAGE, "own_sandbox": False,
            "approvals": "its own (accept-edits); -D gives --auto-approve",
            "telemetry": {"switchable": False, "blocked_hosts": list(TELEMETRY_HOSTS),
                          "blocked_paths": [f"{host}{path}" for host, path in TELEMETRY_PATHS],
                          "environment": sorted(TELEMETRY_ENV)},
            "enabled": [{"feature": name, "hosts": FEATURES[name]["hosts"]} for name in names],
            "off": [name for name in FEATURES if name not in names]}


def help_text():
    """--vibe-enable's help: every feature with what it does."""
    return ("Mistral Vibe only: turn on again what a sandbox turns off, each with only its own hosts opened: "
            + "; ".join(f"{name}: {spec['help']}" for name, spec in FEATURES.items())
            + ". Comma-separated or repeated; telemetry is never switchable")
