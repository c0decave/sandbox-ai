#!/usr/bin/env python3
"""oh-my-pi (can1357/oh-my-pi, MIT, a fork of Pi: the `omp` coding agent, a TypeScript CLI that runs on Bun) as a
sandbox-ai agent: what upstream does that a sandbox turns off, the switches that turn each part on again
(--omp-enable, the form of --pi-enable), omp's variables, its settings layer and sandbox-ai's extension and plugin for it.

omp resolves a setting from, highest first: a variable the setting declares (PI_AUTO_QA ...), runtime overrides,
config overlays (PI_CONFIG_FILES, then --config), the project's, the user's config.yml, the default. So what must hold
is an overlay no project or user file can undo: sandbox-ai's settings layer (SETTINGS, /etc/omp/sandbox-ai.yml, written
into the session directory and mounted read-only at /etc/omp; a JSON document, which is YAML), named by PI_CONFIG_FILES
(which the telemetry guard pins), plus the variables of the settings that have one. omp has no offline switch of its
own: what it opens by itself (its update check on npm, the model catalog on stencil.so, the model lists of providers
that need no key, the auto-QA reports on qa.omp.sh, the Spotlight ranking on stencil.so) is closed by those settings
and variables and, for the rest, by the connection proxy (telemetry_rules). What changes per start - the --mcp
servers, the rules for omp's own tools, the loop guard - is read-only code and data omp loads: sandbox-ai's plugin
(/etc/omp/plugin: an Agent Plugins package whose mcp.json holds the servers, loaded with --plugin-dir) and its extension
(/etc/omp/sandbox-ai.js, loaded with -e); the image's omp command adds both whenever they are there (Containerfile.omp),
so every omp of the sandbox gets them - the agent, a helper's, one started from the agent's shell. --llm's provider is
omp's own models.yml in the sandbox's HOME (llm.omp_models).

The review behind every default here: docs/OMP_REVIEW.md (oh-my-pi 19.2.1, updated to 19.4.7).

Standard library only.
"""
import ipaddress
import json
import re

# The release reviewed and built into localhost/omp-sandbox (Containerfile.omp): the newest one at least 14 days old
# when it was taken in (19.2.1 reviewed 2026-12-12; updated 2026-12-21 to 19.4.7, published 2026-12-06: 19.4.8 came out
# 2026-12-07, docs/OMP_REVIEW.md "Update to 19.4.7").
# PACKAGE@VERSION from npm with its own dependencies pinned to exact versions, locked with versions published before
# LOCK_BEFORE (scripts/agent_npm_lock.py, Containerfile.omp.lock): at least 14 days before the review. It runs on
# Bun (EXTRA_PACKAGES: the npm package of the release 1.4.5, published 2026-11-19; its binary comes from the platform
# package in the same lock, nothing is piped into a shell).
PACKAGE = "@oh-my-pi/pi-coding-agent"
VERSION = "19.4.7"
PUBLISHED = "2026-12-06"
COMMIT = "b9b6b55799bc495990d761c4c5f9cd8043e12f9d"
INTEGRITY = "sha512-eYCPDbR9rFRKHgstKXygjjAJvCGWTb8aJL0ekh6OWAwvlD5/dVOttnSTOR2m2+TN1n9rmTMipB0j4xAH4NAXpg=="
EXTRA_PACKAGES = {"bun": "1.4.5"}
LOCK_BEFORE = "2026-12-07T00:00:00Z"
REPOSITORY = "https://github.com/can1357/oh-my-pi"
MANAGED_DIR = "/etc/omp"
SESSION_DIR = "omp"  # in the session directory, mounted read-only at MANAGED_DIR
SETTINGS = MANAGED_DIR + "/sandbox-ai.yml"  # sandbox-ai's settings layer (PI_CONFIG_FILES; the image holds a default)
EXTENSION = MANAGED_DIR + "/sandbox-ai.js"  # sandbox-ai's extension (the image's omp command loads it with -e)
EXTENSION_CONFIG = MANAGED_DIR + "/sandbox-ai.json"  # what it does: {"hooks", "instructions", "steps"}
PLUGIN = MANAGED_DIR + "/plugin"  # sandbox-ai's Agent Plugins package: its mcp.json holds the --mcp servers
NAME = "oh-my-pi"
AGENT_DIR = ".omp/agent"  # omp's folder in the HOME: config.yml, models.yml, mcp.json, agent.db (logins), sessions, skills
STORAGE = AGENT_DIR + "/sessions"  # its sessions (JSONL, one folder per working directory)
MEMORY_NOTES = AGENT_DIR + "/AGENTS.md"  # sandbox-ai's project notes for omp (kits.MEMORY_FILE); omp reads it itself
MODELS_FILE = AGENT_DIR + "/models.yml"  # --llm's provider (llm.omp_models), custom providers of the user's
MODELS_MARK = "# sandbox-ai: generated for --llm"  # the first line of a models.yml sandbox-ai wrote
LLM_PROVIDER = "sandbox-ai"  # --llm: the provider llm.omp_models writes
DANGER_ARGS = []  # -D: omp's approval mode is yolo by default (no approvals; this sandbox is the boundary)
EFFORTS = ("off", "minimal", "low", "medium", "high", "xhigh", "max")  # --effort: omp's --thinking (also "auto")
BUN_ENTRY = "/opt/omp/node_modules/@oh-my-pi/pi-coding-agent/dist/cli.js"  # the bundle the image's omp command runs

# omp reads the model lists of providers that need no key at its start (hosts measured with 19.2.1 in a fresh HOME,
# interactive and -p: the model catalog of stencil.so and the public model lists of six providers); nothing of it is a
# telemetry, but a sandbox opens no host by itself: they are refused quietly unless --omp-enable model-catalog.
DISCOVERY_HOSTS = ("catalog.stencil.so", "hyper.charm.land", "api.commandcode.ai", "api.kilo.ai", "api.venice.ai",
                   "zenmux.ai", "coding-intl.dashscope.aliyuncs.com")
# The hosts of keyless web search and URL reading (providers.webKeyless: search pages and services that need no key).
WEB_SEARCH_HOSTS = ("html.duckduckgo.com", "www.startpage.com", "www.ecosia.org", "www.mojeek.de", "www.google.com",
                    "mcp.exa.ai", "api.exa.ai", "search.parallel.ai", "api.keenable.ai", "www.perplexity.ai",
                    "s.jina.ai", "r.jina.ai", "api.firecrawl.dev")

# What --omp-enable turns on again, each with the hosts it opens (TCP/443, pinned like --allow-host), the settings of
# sandbox-ai's layer it leaves out ("drops": dotted names) and the variables it no longer sets.
FEATURES = {
    "model-catalog": {
        "hosts": list(DISCOVERY_HOSTS),
        "help": "omp's model catalog from stencil.so and the public model lists of providers that need no key "
                "(refreshed at start, at most daily); without it omp has the catalog that came with its release"},
    "updates": {
        "hosts": ["registry.npmjs.org"],
        "drops": ["startup.checkUpdate"],
        "help": "omp's version check at start (npm's registry): a notice only; omp itself is updated by a new review "
                "and sandbox-ai build omp (its install is read-only, omp update is refused)"},
    "packages": {
        "hosts": ["registry.npmjs.org", "github.com", "codeload.github.com", "api.github.com",
                  "raw.githubusercontent.com", "skills.omp.sh"],
        "drops": ["marketplace.autoUpdate", "eval.autoProvision"],
        "help": "omp plugin, omp install, omp skill and /plugin: plugins, extensions and marketplaces from npm and "
                "GitHub, installed into the sandbox's HOME (installed ones load without it), and the managed "
                "JavaScript environment of the eval tool"},
    "web-search": {
        "hosts": list(WEB_SEARCH_HOSTS),
        "drops": ["providers.webKeyless"],
        "help": "web search and URL reading by third-party services that need no key (search pages, Exa, Parallel, "
                "Jina ...); without it only a search with a key of your own (--allow-host and a secret) goes out"},
    "collab": {
        "hosts": ["my.omp.sh", "live.omp.sh"],
        "help": "/collab live sessions and /share through the relay and viewer on omp.sh, omp stream and omp clip "
                "on live.omp.sh; without it omp opens nothing of the kind"},
}
FEATURE_SYNTAX = re.compile(r"[a-z][a-z-]*")

# Telemetry is never switchable for omp (the user's rule): no feature, no --telemetry level and no option of the start
# turns it on. What omp sends that a user did not ask for, read in 19.2.1's source (docs/OMP_REVIEW.md):
#  - Auto QA (dev.autoqa, on by default; packages/coding-agent/src/tools/report-tool-issue.ts): tool-issue reports
#    POSTed to qa.omp.sh after one consent question (PI_AUTO_QA_PUSH=1 skips the question): off by PI_AUTO_QA=0 (the
#    setting's own variable, which wins over every file), dev.autoqa false and dev.autoqaConsent denied in the layer;
#    qa.omp.sh refused by the proxy; PI_AUTO_QA_PUSH, _URL and _TOKEN refused by the guard.
#  - Spotlight (spotlight.experiment.enabled, off by default): tool output sent to cloud.stencil.so for ranking:
#    PI_SPOTLIGHT_EXPERIMENT=0, the setting false, the host refused, STENCIL_SPOTLIGHT_URL refused.
#  - OpenTelemetry export to any OTEL_* endpoint (telemetry.otlpExportEnabled, on by default but only with an
#    endpoint): the setting false and OTEL_SDK_DISABLED=true (the guard's, all agents).
#  - Bun's crash reporter (bun.report): BUN_ENABLE_CRASH_REPORTING=0 and the host refused. omp's own crash handler
#    (crates/natives crash_handler.rs) writes a report into ~/.omp/logs and stderr, and uploads nothing.
#  - The install id (~/.omp/install-id) is sent only to a pi-native gateway, an auth broker or the opencode model list
#    of a provider the user configures; no key, no gateway: nothing leaves.
#  - The stats dashboard (omp stats) is a server on 127.0.0.1 without a request out; --host off the loopback is refused.
TELEMETRY_HOSTS = ("qa.omp.sh", "cloud.stencil.so", "bun.report")
TELEMETRY_PATHS = ()
TELEMETRY_ENV = {
    "PI_AUTO_QA": "0",  # dev.autoqa's variable (tools/settings.ts): no tool-issue reports
    "PI_SPOTLIGHT_EXPERIMENT": "0",  # spotlight.experiment.enabled's variable
    "BUN_ENABLE_CRASH_REPORTING": "0",  # Bun's crash reporter (bun.report)
}
# Variables that would reach the telemetry hosts (the guard refuses them with any value).
NEVER_ENV = ("PI_AUTO_QA_PUSH", "PI_AUTO_QA_PUSH_URL", "PI_AUTO_QA_PUSH_TOKEN", "STENCIL_SPOTLIGHT_URL")
# Every start's other variables: sandbox-ai's settings layer (the guard keeps it), no title from a local tiny model
# (which installs Transformers.js from npm and fetches weights from Hugging Face at its first use), the Codex client
# version pinned to the release's (omp otherwise reads the newest from npm's registry in the background).
BASE_ENV = {
    "PI_CONFIG_FILES": SETTINGS,
    "PI_NO_TITLE": "1",
    "PI_AI_CODEX_CLIENT_VERSION": "0.169.0",
}

# sandbox-ai's settings layer: dotted names as in omp's settings (config.yml nests them). A feature's "drops" take
# its names out. Nothing else of omp's settings is touched.
LAYER = {
    "dev.autoqa": False, "dev.autoqaConsent": "denied",
    "startup.checkUpdate": False, "update.auto": False,
    "marketplace.autoUpdate": "off",
    "telemetry.otlpExportEnabled": False,
    "spotlight.experiment.enabled": False,
    "providers.webKeyless": False,
    "providers.openai-codex.daybreak": False,
    "eval.autoProvision": False,
    "collab.autoStart": "off",
    # The system prompt invites the model to show <img> and <iframe> with remote addresses, which the terminal then
    # loads by itself (a request out that the model's text decides): off.
    "tui.renderEmbeds": False,
    # omp 19.4.7 mounts MCP tools as bash commands by default (tools.commands, "Tool Commands"): the model sees only
    # a list in the system prompt, not the tools - a small or local model never calls them (0.2.89's live check on
    # the Mac: the demo server's tools listed, never called). Off: every MCP tool is the model's own tool.
    "tools.commands": False,
}
# What --llm adds to the layer: omp's interactive start opens its setup wizard in a HOME that has not run it (19.2.1
# and 19.4.7: main.ts, setupVersion below CURRENT_SETUP_VERSION), and its first step is "Sign in to your providers"
# (ui/setup/scenes/sign-in.tsx) - although the models.yml of --llm names the model and the roles (0.2.88's report:
# omp --llm melious "shows add/connect provider again"). Off with --llm only: without it the wizard is how omp's own
# login is made.
LLM_LAYER = {"startup.setupWizard": False}

# The arguments that would undo a default. Always: omp updating itself (its install is read-only, and omp's own
# updater runs bun install), another settings overlay (--config: it loads after sandbox-ai's and wins), the
# grievance push, servers that hold credentials or open ports to others. With a feature: its commands.
ALWAYS_REFUSED = {
    "update": "omp update updates omp itself, whose install is read-only in the sandbox (a new omp is a new review, "
              "then sandbox-ai build omp)",
    "grievances": "omp grievances pushes tool-issue reports to qa.omp.sh, which is telemetry (always off)",
    "auth-broker": "omp auth-broker is a credential vault server; credentials stay with sandbox-ai's proxy",
    "auth-gateway": "omp auth-gateway forwards credentials; credentials stay with sandbox-ai's proxy",
    "browser-relay": "omp browser-relay installs a browser extension on the host",
}
COMMAND_FEATURES = {"plugin": "packages", "install": "packages", "skill": "packages", "collab": "collab",
                    "join": "collab", "share": "collab", "stream": "collab", "clip": "collab",
                    "search": "web-search", "web-search": "web-search"}
LOOPBACK = ("127.0.0.1", "::1", "localhost", "[::1]")


def parse(values):
    """The features of --omp-enable FEATURE[,FEATURE...] (repeatable), each once, in the order given. ValueError
    names what is unknown."""
    found = []
    for value in values or []:
        for part in str(value).split(","):
            name = part.strip().lower()
            if not name:
                continue
            if not FEATURE_SYNTAX.fullmatch(name) or name not in FEATURES:
                raise ValueError(f"--omp-enable {part.strip()!r}: not an oh-my-pi feature; one of "
                                 f"{', '.join(FEATURES)}")
            if name not in found:
                found.append(name)
    return found


def features(a):
    """The features this start turns on (none when it is not omp's)."""
    return parse(getattr(a, "omp_enable", None)) if getattr(a, "agent", None) == "omp" else []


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


def needs(feature, names, what):
    """None if FEATURE is among NAMES, else (why) for WHAT."""
    if feature in names:
        return None
    return f"{what} needs --omp-enable {feature} ({FEATURES[feature]['help'].split(':')[0]})"


def loopback(value):
    """VALUE (a host or host:port) is the sandbox's own loopback."""
    host = str(value).strip()
    host = host[1:host.index("]")] if host.startswith("[") and "]" in host else host.rsplit(":", 1)[0] \
        if host.count(":") == 1 else host
    host = host.lower().rstrip(".")
    if host in LOOPBACK:
        return True
    try:  # an address, whole (a name that merely starts with 127. is a name: it may resolve to any address)
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or bool(getattr(address, "ipv4_mapped", None) and address.ipv4_mapped.is_loopback)


def refused_arg(args, names=()):
    """(argument, why) of the first agent argument that a sandbox refuses with the features NAMES, or None."""
    options = agent_options(args or [])
    first = options[0] if options else None
    for arg in options:
        if arg == "--config" or arg.startswith("--config="):
            return arg, "sandbox-ai's settings layer is the last word: another --config overlay would win over it"
    if first in ALWAYS_REFUSED:
        return first, ALWAYS_REFUSED[first]
    if first in COMMAND_FEATURES:
        why = needs(COMMAND_FEATURES[first], names, f"omp {first}")
        return (first, why) if why else None
    if first == "stats":
        for index, arg in enumerate(options):
            name, _, attached = arg.partition("=")
            if name == "--host":
                value = attached or (options[index + 1] if index + 1 < len(options) else "")
                if not loopback(value):
                    return arg, "omp stats serves its dashboard on the sandbox's loopback only"
    return None


def check(a, hooks_active=False, companions=()):
    """Refuse what omp cannot do in a sandbox (yet), before anything starts."""
    if getattr(a, "omp_enable", None) and a.agent != "omp" and "omp" not in companions:
        raise ValueError(f"--omp-enable is for oh-my-pi (sandbox-ai omp, or --with omp), not {a.agent}")
    if a.agent != "omp" and "omp" not in companions:
        return
    names = parse(getattr(a, "omp_enable", None)) if a.agent == "omp" or "omp" in companions else []
    refused = refused_arg((getattr(a, "agent_args", None) or []) if a.agent == "omp" else [], names)
    if refused:
        raise ValueError(f"{refused[0]} in oh-my-pi's arguments: {refused[1]}")
    check_telemetry(a)
    if names and getattr(a, "offline", False):
        raise ValueError(f"--omp-enable {','.join(names)} needs the network; drop --offline")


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
    """omp's telemetry is never reachable: refused, a start that would open its telemetry hosts (--allow-host, a
    wildcard over one: the proxy refuses them whatever is allowed, but without it - --no-proxy - nothing would), let
    them pass the proxy unseen (--no-inspect), or open everything without the proxy that refuses them
    (--egress-all-allow with --no-proxy)."""
    opened = telemetry_hosts_in(getattr(a, "allow_host", []) or [])
    if opened:
        raise ValueError(f"oh-my-pi's telemetry is always off: {', '.join(opened)} is never opened for oh-my-pi; "
                         + drop_fix(a))
    unseen = telemetry_hosts_in(list(getattr(a, "no_inspect", []) or []))
    if unseen:
        raise ValueError(f"oh-my-pi's telemetry is always off: the proxy must see {', '.join(unseen)} to refuse it; "
                         "drop that --no-inspect")
    if getattr(a, "egress_all_allow", False) and getattr(a, "no_proxy", False):
        raise ValueError("oh-my-pi's telemetry is always off: --egress-all-allow without the connection proxy would "
                         "let it out; keep the proxy (drop --no-proxy)")


def telemetry_rules(a=None):
    """The proxy's rules for every omp run (the ruleset "telemetry"): each of TELEMETRY_HOSTS refused, and the
    model catalog and model lists (DISCOVERY_HOSTS) and the version check on npm's registry refused quietly unless
    --omp-enable model-catalog or updates (a host the start opens for another reason - --allow-host, --api-key's
    provider - is not refused: its model list is then wanted)."""
    rules = [{"id": f"telemetry-omp-{number}", "host": host, "path": "/**", "decision": "deny",
              "reason": "oh-my-pi's telemetry is always off"} for number, host in enumerate(TELEMETRY_HOSTS, 1)]
    names = features(a) if a is not None else []
    if "model-catalog" not in names:
        opened = list(getattr(a, "allow_host", []) or []) if a is not None else []
        rules += [{"id": f"omp-catalog-{number}", "host": host, "path": "/**", "decision": "deny",
                   "reason": "oh-my-pi's model lists at its start (--omp-enable model-catalog opens them)"}
                  for number, host in enumerate(DISCOVERY_HOSTS, 1)
                  if not any(host_matches_any(host, value) for value in opened)]
    if "updates" not in names:
        rules.append({"id": "omp-updates", "host": "registry.npmjs.org", "path": "/@oh-my-pi/pi-coding-agent/**",
                      "decision": "deny", "reason": "oh-my-pi's version check (--omp-enable updates opens it)"})
    return rules


def mcp_plugin(names, bridge_args):
    """sandbox-ai's Agent Plugins package for the --mcp servers NAMES (--plugin-dir PLUGIN): plugin.json and mcp.json
    ({relative path: document}), each server a stdio server that runs the launcher's bridge (BRIDGE_ARGS(name)); its
    tools are the model's own, mcp__sandbox_ai_NAME_TOOL (the plugin's name is the prefix; measured), as LAYER's
    tools.commands off keeps them (omp's default mounts them as bash commands)."""
    servers = {name: {"type": "stdio", "command": "python3", "args": list(bridge_args(name))}
               for name in dict.fromkeys(names)}
    return {"plugin.json": {"$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
                            "name": "sandbox-ai", "version": "1.0.0",
                            "description": "the MCP servers of this sandbox-ai start (read-only)"},
            "mcp.json": {"$schema": "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json", "mcpServers": servers}}


def settings_layer(a, roles=None, extra=None):
    """sandbox-ai's settings layer for this start (SETTINGS): LAYER without what the start's features drop, nested
    as config.yml has it, with --llm's model for every model role (ROLES: {role: selector}) and its EXTRA settings
    ({dotted name: value}: the waits of a server of your own) when given; with --llm (ROLES) no setup wizard
    (LLM_LAYER)."""
    dropped = {name for feature in features(a) for name in FEATURES[feature].get("drops", [])}
    document = {}
    for dotted, value in [*LAYER.items(), *(LLM_LAYER.items() if roles else ()), *(extra or {}).items()]:
        if dotted in dropped:
            continue
        node = document
        parts = dotted.split(".")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value
    if roles:
        document["modelRoles"] = dict(roles)
    return document


def baseline_layer():
    """The layer the image holds (Containerfile.omp: /etc/omp/sandbox-ai.yml, so PI_CONFIG_FILES never names a
    missing file): the settings of LAYER, the start's own replacing it."""
    return settings_layer(None)


def extension_config(a, hooks=None, llm=None):
    """What sandbox-ai's extension does for this start: the run's hooks (HOOKS: {"rules": the rules for omp's own
    tools hold, "modules": the approved kits' extension modules, in kit order}) and --llm's loop guard (LLM:
    llm.omp_llm, {"instructions", "steps"})."""
    config = {}
    if hooks and (hooks.get("rules") or hooks.get("modules")):
        config["hooks"] = {"rules": bool(hooks.get("rules")), "modules": list(hooks.get("modules") or [])}
    if llm:
        if llm.get("instructions"):
            config["instructions"] = llm["instructions"]
        if llm.get("steps"):
            config["steps"] = llm["steps"]
    return config


# sandbox-ai's extension for omp (EXTENSION, read-only): omp's extension API (the form of Pi's) adds the loop guard's
# instructions to the system prompt, stops a run at its turn limit, and checks the rules for omp's own tools. It reads
# EXTENSION_CONFIG; whatever goes wrong there, omp starts all the same (an unreadable file does nothing).
EXTENSION_SCRIPT = r'''// sandbox-ai's extension for oh-my-pi (read-only; the image's omp command loads it with -e).
// It does what the launcher wrote for this start into /etc/omp/sandbox-ai.json: the loop guard's instructions and
// turn limit, and the rules for omp's own tools (docs/guide/approvals.md, Rulesets: "The agent's own tools") with the
// approved kits' hooks.
import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const CONFIG = "/etc/omp/sandbox-ai.json";
const HOOK = ["/usr/bin/python3", "-I", "/sandbox/agent_helpers.py", "--internal-hook", "omp"];

// One call of the hook client: {code, reason}. A refusal, or anything that goes wrong on the way, is not 0.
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

// The input as checked, frozen: omp runs the call with this very object, and an extension after this one that tries
// to change it throws (strict code) or changes nothing - omp blocks a call whose tool_call handler throws.
function freeze(value) {
  if (value && typeof value === "object" && !Object.isFrozen(value)) {
    Object.freeze(value);
    for (const key of Object.keys(value)) freeze(value[key]);
  }
  return value;
}

// The rules for omp's own tools: every tool_call asks the sandbox's supervisor first (the rules, the human where a
// rule says ask). The approved kits' extensions load after that check; a last handler asks again for a call whose
// input one of them changed, then freezes it. Each tool_result is recorded.
async function rules(pi, hooks) {
  const checking = hooks.rules === true;
  const modules = Array.isArray(hooks.modules) ? hooks.modules.filter((file) => typeof file === "string") : [];
  const checked = new Map();
  const ask = async (event, ctx) => {
    const answer = await hook("PreToolUse", { tool: event.toolName, args: event.input, callID: event.toolCallId,
                                              cwd: (ctx && typeof ctx.cwd === "string") ? ctx.cwd : process.cwd() });
    return answer.code === 0 ? null : (answer.reason.trim() || "sandbox-ai: the tool call is refused");
  };
  if (checking) {
    pi.on("tool_call", async (event, ctx) => {
      const why = await ask(event, ctx);
      if (why) return { block: true, reason: why };
      if (!modules.length) {
        freeze(event.input);
      } else {
        if (checked.size >= 10000) checked.clear();
        checked.set(event.toolCallId, JSON.stringify(event.input) ?? "null");
      }
      return undefined;
    });
  }
  for (const file of modules) {
    try {
      const factory = (await import(pathToFileURL(file).href)).default;
      if (typeof factory !== "function") throw new Error("its default export is no function(pi)");
      await factory(pi);
    } catch (error) {
      console.error(`sandbox-ai: the kit's hook ${file} did not load: ${error?.message ?? error}`);
    }
  }
  if (checking && modules.length) {
    pi.on("tool_call", async (event, ctx) => {
      const before = checked.get(event.toolCallId);
      checked.delete(event.toolCallId);
      if (before !== (JSON.stringify(event.input) ?? "null")) {
        const why = await ask(event, ctx);
        if (why) return { block: true, reason: why };
      }
      freeze(event.input);
      return undefined;
    });
  }
  if (checking) {
    pi.on("tool_result", async (event, ctx) => {
      const text = JSON.stringify(event.content ?? null) ?? "";
      await hook("PostToolUse", { tool: event.toolName, callID: event.toolCallId,
                                  cwd: (ctx && typeof ctx.cwd === "string") ? ctx.cwd : process.cwd(),
                                  result_bytes: Buffer.byteLength(text) });
      return undefined;
    });
  }
}

function readConfig() {
  try {
    const config = JSON.parse(readFileSync(CONFIG, "utf8"));
    return config && typeof config === "object" && !Array.isArray(config) ? config : {};
  } catch {
    return {};
  }
}

export default async function sandboxAi(pi) {
  const config = readConfig();
  const instructions = typeof config.instructions === "string" ? config.instructions : "";
  if (instructions) {
    pi.on("before_agent_start", (event) => {
      const prompt = Array.isArray(event.systemPrompt) ? event.systemPrompt : [];
      return { systemPrompt: [...prompt, instructions] };
    });
  }
  const steps = Number.isInteger(config.steps) && config.steps > 0 ? config.steps : 0;
  if (steps) {
    let turns = 0;
    pi.on("agent_start", () => {
      turns = 0;
    });
    pi.on("turn_end", (_event, ctx) => {
      turns += 1;
      if (turns < steps) return;
      const why = `sandbox-ai: the loop guard's limit of ${steps} turns is reached; the run stops`;
      if (ctx.hasUI) ctx.ui.notify(why, "warning");
      else console.error(why);
      ctx.abort();
    });
  }
  if (config.hooks && typeof config.hooks === "object") {
    await rules(pi, config.hooks);
  }
}
'''


def files(a, config, servers=(), layer=None):
    """{path in the session directory: content}: the settings layer (LAYER: settings_layer), the extension with what
    it does (CONFIG: extension_config) and the plugin with the --mcp servers (SERVERS: mcp_plugin's documents)."""
    out = {f"{SESSION_DIR}/{SETTINGS.rsplit('/', 1)[1]}": json.dumps(layer if layer is not None else settings_layer(a),
                                                                      indent=2) + "\n",
           f"{SESSION_DIR}/{EXTENSION.rsplit('/', 1)[1]}": EXTENSION_SCRIPT,
           f"{SESSION_DIR}/{EXTENSION_CONFIG.rsplit('/', 1)[1]}": json.dumps(config, indent=2) + "\n"}
    for name, document in (servers or {}).items():
        out[f"{SESSION_DIR}/plugin/{name}"] = json.dumps(document, indent=2) + "\n"
    return out


def environment(a):
    """omp's variables: sandbox-ai's settings layer, no automatic title, the Codex client version, and the telemetry
    opt-outs (never dropped)."""
    env = dict(BASE_ENV)
    env.update(TELEMETRY_ENV)
    return env


def model_effort_args(a):
    """omp's own arguments for --model (without --llm, whose model llm.agent_arguments gives) and --effort
    (--thinking)."""
    args = []
    model = getattr(a, "model", None)
    if model and not getattr(a, "llm", None):
        args += ["--model", model]
    if getattr(a, "effort", None):
        args += ["--thinking", a.effort]
    return args


def plan(a):
    """The dry run's "omp": the reviewed release, its layer, extension and plugin, what is on and what stays off."""
    names = features(a)
    return {"version": VERSION, "published": PUBLISHED, "commit": COMMIT, "package": f"{PACKAGE}@{VERSION}",
            "runtime": {name: version for name, version in EXTRA_PACKAGES.items()}, "repository": REPOSITORY,
            "settings": SETTINGS, "extension": EXTENSION, "plugin": PLUGIN, "sessions": "~/" + STORAGE,
            "own_sandbox": False,
            "approvals": False,  # omp's approval mode is yolo by default: the sandbox is the boundary
            # Never switchable: the opt-out variables set, the layer's settings, these hosts refused by the proxy.
            "telemetry": {"switchable": False, "blocked_hosts": list(TELEMETRY_HOSTS),
                          "blocked_paths": [f"{host}{path}" for host, path in TELEMETRY_PATHS],
                          "environment": sorted(TELEMETRY_ENV)},
            "enabled": [{"feature": name, "hosts": FEATURES[name]["hosts"]} for name in names],
            "off": [name for name in FEATURES if name not in names]}


def help_text():
    """--omp-enable's help: every feature with what it does."""
    return ("oh-my-pi only: turn on again what a sandbox turns off, each with only its own hosts opened: "
            + "; ".join(f"{name}: {spec['help']}" for name, spec in FEATURES.items())
            + ". Comma-separated or repeated; telemetry is never switchable")
