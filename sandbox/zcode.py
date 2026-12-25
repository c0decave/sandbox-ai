#!/usr/bin/env python3
"""Z.ai's ZCode (zai-org/ZCode, Apache-2.0: the coding-agent harness of Z.ai for its GLM models, a Node.js terminal client
and headless CLI, built here from its source) as a sandbox-ai agent: what upstream does that a sandbox turns off, the switches
that turn each part on again (--zcode-enable, the form of --vibe-enable), ZCode's variables and the files sandbox-ai gives it.

ZCode takes its models from a provider file (~/.zcode/v2/provider_config.json: the personal providers, with their key as
plain text), its MCP servers, hooks and plugins from a runtime configuration (~/.zcode/cli/config.json), and has no variable
for either, no read-only configuration layer of its own and no option for the model (headless: --prompt, --mode, --cwd).
So sandbox-ai writes those two files into the sandbox's HOME (like oh-my-pi's models.yml: a file of the user's own is
kept apart first) and pins the rest as variables: ZCODE_MODEL_TELEMETRY_ENABLED=false, and the paths of the provider
files, both given, which keeps ZCode from refreshing its built-in model catalog from zcode.z.ai.

What ZCode opens by itself (zcode.z.ai: the client configuration and model catalog at start, the sign-in, the plan's usage,
sites, remote sessions, feedback; cdn-zcode.z.ai: icons and the catalog's download; chat.z.ai and bigmodel.cn: the sign-in;
GitHub and npm: plugin marketplaces) is closed by the connection proxy (telemetry_rules) and opened again, each with its own
hosts, by --zcode-enable. Models: the key goes to api.z.ai (--api-key api.z.ai=NAME) as an OpenAI-compatible provider, never
as the Anthropic-compatible one, which ZCode rewrites to its own gateway (zcode.z.ai) with the key in the request.

Hooks of ZCode's are read from the user's and the project's configuration (the agent can change both) and no layer a start
can install: rules for the agent's own tools cannot be enforced, so such a start is refused (check: hooks_active).

The review behind every default here: docs/ZCODE_REVIEW.md (ZCode 4.0.0).

Standard library only.
"""
import json
import re

# The release reviewed and built into localhost/zcode-sandbox (Containerfile.zcode): GitHub's source archive of the
# commit of tag v4.0.0 (committed 2026-11-23 06:04 UTC, GitHub release 08:14 UTC; v4.2.0 of 2026-12-07 was 8 days old at
# the review of 2026-12-15), its commit id and its git tree checked; every npm package exactly as the repository's own
# pnpm-lock.yaml has it (all published before the release: at least 22 days old), integrity checked by pnpm. ZCode has no
# npm package of its own.
VERSION = "4.0.0"
# What `zcode --version` prints: the CLI package's own version (apps/zcode-cli/package.json), not the release's.
CLI_VERSION = "0.18.0"
PUBLISHED = "2026-11-23"
COMMIT = "a4b4445141eb7d3b3e99eada9292775383bfc44e"
TREE = "c8a7d55a4a12b894795ffffda85db30172236d0b"
REPOSITORY = "https://github.com/zai-org/ZCode"
NODE = "24.14.0"  # mise.toml's
PNPM = "10.33.2"  # mise.toml's (published 2026-04-23); its tarball's integrity is checked at the build
PNPM_INTEGRITY = "sha512-qQ+vb+6rca1sblf5Tg/hoS9dzCLNdU20CulZPraj4LaxLjVAIYuzeuCDQEsfLObbKkEh6XmCm0r/lLmfSdoc+A=="
NAME = "ZCode"
HOME_DIR = ".zcode"  # ZCode's folder in the HOME (ZCODE_DATA_BASE_DIR defaults to the HOME)
PROVIDER_FILE = HOME_DIR + "/v2/provider_config.json"  # the personal providers (models, keys, the default model)
PROVIDER_BACKUP = PROVIDER_FILE + ".before-sandbox-ai"  # a provider file of the user's own, kept apart
RUNTIME_CONFIG = HOME_DIR + "/cli/config.json"  # features, MCP servers, hooks, plugins, skills, network
STORAGE = HOME_DIR + "/cli/db"  # its sessions (db.sqlite)
MEMORY_NOTES = HOME_DIR + "/AGENTS.md"  # sandbox-ai's project notes for ZCode (kits.MEMORY_FILE); ZCode reads it itself
NOTE_SKILL = "sandbox-ai-run"  # the skill that carries the start's note (the run's network, the intro's line)
SKILLS_DIR = HOME_DIR + "/skills"
LLM_PROVIDER = "sandbox-ai"  # --llm: the provider (and its marker) llm.zcode_llm sets
ZAI_PROVIDER = "sandbox-ai-zai"  # --api-key api.z.ai=NAME: the Z.ai provider
ZAI_HOST = "api.z.ai"
ZAI_URL = "https://api.z.ai/api/coding/paas/v4"  # the Coding Plan's OpenAI-compatible endpoint (docs.z.ai)
UNKNOWN_CONTEXT = 1000000  # the context window of ZCode's catch-all model rule (config/provider/zcode-builtin.json)
MAX_OUTPUT = 128000  # and its output limit
NO_REASONING = "disabled"  # --llm's one reasoning level: its map sends nothing
# The ids as ZCode's builtin catalog (config/provider/zcode-builtin.json at the pinned commit) spells them: the coding plans' own
# models (account:zai-individual-coding-plan, -team-coding-plan: GLM-5.3, GLM-5.3-Flash), and from api.z.ai's own endpoint
# (template zai-standard-api) the older ones still listed. Its model rules match the id case-insensitively. The first is
# the default model.
ZAI_MODELS = ("GLM-5.3", "GLM-5.3-Flash", "GLM-5.1", "GLM-5-Turbo", "GLM-4.7")
DANGER_ARGS = ["--mode", "yolo"]  # -D: ZCode asks before tools by default; the headless --prompt is yolo already
APP = "/opt/zcode/app"  # the built source in the image
BUNDLE = APP + "/apps/zcode-cli/packages/cli/dist/zcode.cjs"  # ZCode's CommonJS bundle
GUARDED_ENTRY = "/opt/zcode/bin/zcode.mjs"  # the ES module that loads it (the telemetry guard is imported there)
BUILTIN_CATALOG = APP + "/apps/zcode-cli/packages/cli/dist/provider/zcode-builtin.json"  # staged at the build
PERSONAL_FILE = "/root/" + PROVIDER_FILE
SESSION_DIR = "zcode"  # (the module has no read-only directory of its own; the launcher mounts none)
MANAGED_DIR = None

# What --zcode-enable turns on again, each with the hosts it opens (TCP/443, pinned like --allow-host).
FEATURES = {
    "catalog": {
        "hosts": ["zcode.z.ai", "cdn-zcode.z.ai"],
        "paths": [("zcode.z.ai", "/api/v1/client/**"), ("cdn-zcode.z.ai", "/**")],
        "help": "ZCode's client configuration and model catalog (zcode.z.ai and its CDN, fetched at start and cached); "
                "without it ZCode has the catalog built into the image and your own providers"},
    "account": {
        "hosts": ["zcode.z.ai", "chat.z.ai", "bigmodel.cn", "open.bigmodel.cn"],
        "paths": [("zcode.z.ai", "/api/v1/oauth/**"), ("zcode.z.ai", "/api/v1/mcp/**"), ("zcode.z.ai", "/api/v1/remote/**"),
                  ("zcode.z.ai", "/api/v1/sites/**"), ("chat.z.ai", "/**"), ("bigmodel.cn", "/**"),
                  ("open.bigmodel.cn", "/**"), ("api.z.ai", "/api/auth/**"), ("api.z.ai", "/api/biz/**"),
                  ("api.z.ai", "/api/pay/**")],
        "help": "your Z.ai account: the sign-in in the browser (zcode login), the plan's usage, remote sessions and sites "
                "(zcode.z.ai, chat.z.ai, bigmodel.cn); it also lifts the refusal of ZCode's own gateway for Z.ai's "
                "Anthropic API (zcode.z.ai), so a key of --api-key may then go there; without it the key of --api-key "
                "is all ZCode has"},
    "packages": {
        "hosts": ["github.com", "api.github.com", "codeload.github.com", "raw.githubusercontent.com",
                  "registry.npmjs.org"],
        "help": "plugins and their marketplaces (zcode plugin install, marketplace add: GitHub and npm); what a plugin "
                "brings runs with your rights in the sandbox"},
}
FEATURE_SYNTAX = re.compile(r"[a-z][a-z-]*")

# Telemetry is never switchable for ZCode (the user's rule): no feature, no --telemetry level and no option of the start
# turns it on. What ZCode sends that a user did not ask for, read in 4.0.0's source (docs/ZCODE_REVIEW.md):
#  - OpenTelemetry traces and metrics, only when OTEL_EXPORTER_OTLP_ENDPOINT (or its _TRACES_ and _METRICS_ forms) is set
#    and ZCODE_MODEL_TELEMETRY_ENABLED is not false/0/off/disabled: no default endpoint. Pinned false; the guard refuses
#    every OTEL/OTLP/telemetry-named variable. A project's .env (found upward from --cwd, loaded after the guard has
#    run, and captured anew) could still set both, so the image's build cuts it at the source: the bundle's two OTLP
#    endpoint functions return nothing (Containerfile.zcode, counted at the build). The proxy is a further layer, not the
#    one this rests on.
#  - The usage and feedback reports of its own service (zcode.z.ai /api/v1/event/report, /api/v1/feedback/; the desktop
#    build's, off in this one): the paths refused by the proxy, whatever hosts the start opens.
#  - Attribution headers (x-zcode-*) and a persistent device id in the Anthropic-format metadata: the model provider only
#    (the OpenAI-compatible provider of this start carries the headers, no device id).
# An operator's ARMS (traces, the retcode and RUM collectors) or SLS endpoint: defensive, none is built in. The retcode
# collectors are named per region (arms-retcode.aliyuncs.com, arms-retcode-sg.aliyuncs.com ...): a rule's host takes no
# wildcard in the middle, so the proxy's rules name the two known and a start's hosts are matched by ARMS_RETCODE.
TELEMETRY_HOSTS = ("*.arms.aliyuncs.com", "*.log.aliyuncs.com", "*.rum.aliyuncs.com", "arms-retcode.aliyuncs.com",
                   "arms-retcode-sg.aliyuncs.com")
ARMS_RETCODE = re.compile(r"arms-retcode[a-z0-9-]*\.aliyuncs\.com")
TELEMETRY_PATHS = (("zcode.z.ai", "/api/v1/event/**"), ("zcode.z.ai", "/api/v1/feedback/**"))
TELEMETRY_ENV = {"ZCODE_MODEL_TELEMETRY_ENABLED": "false"}
# The gateway of ZCode's own that an Anthropic-format request to Z.ai is rewritten to (official-coding-plan-gateway): the
# key would leave for zcode.z.ai. Refused with the rest of zcode.z.ai's paths unless the account feature opens them.
# ultra, ultra-zai: the official Coding Plan gateways; zcode-plan, off-peak, highspeed: the gateways of the start plan, the
# off-peak plan and the highspeed card (the account providers of its builtin catalog).
GATEWAY_PATHS = tuple(("zcode.z.ai", f"/api/v1/{family}/**")
                      for family in ("ultra", "ultra-zai", "zcode-plan", "off-peak", "highspeed"))

# The arguments that would undo a default: a subcommand of ZCode's (its first argument that is no option and no option's
# value) or a task that is the same as a slash command. login/logout (/login, /logout) need the account feature (they sign
# in at chat.z.ai and keep a token in the HOME), plugin installs the packages feature.
COMMAND_FEATURES = {"login": "account", "logout": "account"}
PLUGIN_COMMANDS = ("plugin", "plugins")
PLUGIN_NEEDS_PACKAGES = ("install", "update", "marketplace")


def parse(values):
    """The features of --zcode-enable FEATURE[,FEATURE...] (repeatable), each once, in the order given. ValueError
    names what is unknown."""
    found = []
    for value in values or []:
        for part in str(value).split(","):
            name = part.strip().lower()
            if not name:
                continue
            if not FEATURE_SYNTAX.fullmatch(name) or name not in FEATURES:
                raise ValueError(f"--zcode-enable {part.strip()!r}: not a ZCode feature; one of {', '.join(FEATURES)}")
            if name not in found:
                found.append(name)
    return found


def features(a):
    """The features this start turns on (none when it is not ZCode's)."""
    return parse(getattr(a, "zcode_enable", None)) if getattr(a, "agent", None) == "zcode" else []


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


# ZCode's own parser (node's parseArgs over apps/zcode-cli/packages/cli/src/arguments.ts, strict): which options take a
# value (the next argument, or after "="), which are short forms, and --disallowed-tools, which takes every argument up to
# the next option (extractDisallowedToolsArgs). Every other option is a switch.
VALUE_OPTIONS = ("--output-format", "--browser-use", "--browser-executable", "--browser-state", "--prompt", "--attach",
                 "--cwd", "--locale", "--resume", "--target", "--toolsearch-mode", "--total-tokens-reminder",
                 "--agent-always-background", "--mode", "--surface", "--workflow-mode", "--scope", "--sparse")
SHORT_VALUE_OPTIONS = {"p": "--prompt", "s": "--scope"}
GREEDY_OPTIONS = ("--disallowed-tools", "--disallowedTools")
SLASH_COMMANDS = {"login": "login", "logout": "logout"}  # a task that is one of these runs the command (prompt-command.ts)


def agent_options(args):
    """The arguments of ZCode itself: all of them (a "--" is ZCode's own: what follows is positional, as its parser has it)."""
    return list(args)


def command_line(args):
    """(positionals, prompt, has_target) as ZCode's parser reads ARGS: the arguments that are no option and no option's value
    (all after a "--"), the text of --prompt/-p (None without one) and whether --target is given."""
    options = agent_options(args)
    positionals, prompt, target = [], None, False
    index, rest = 0, False
    while index < len(options):
        token = options[index]
        index += 1
        if rest:
            positionals.append(token)
        elif token == "--":
            rest = True
        elif token.startswith("--"):
            name, equals, value = token.partition("=")
            if name in GREEDY_OPTIONS:
                while not equals and index < len(options) and not options[index].startswith("-"):
                    index += 1
            elif name in VALUE_OPTIONS:
                if not equals and index < len(options):
                    value, index = options[index], index + 1
                if name == "--prompt":
                    prompt = value
                elif name == "--target":
                    target = True
        elif token.startswith("-") and len(token) > 1:
            for position, letter in enumerate(token[1:], 1):
                if letter in SHORT_VALUE_OPTIONS:
                    value = token[position + 1:]
                    if not value and index < len(options):
                        value, index = options[index], index + 1
                    if letter == "p":
                        prompt = value
                    break
        else:
            positionals.append(token)
    return positionals, prompt, target


def slash_command(prompt):
    """The command a task ZCode runs as one names (/login, /logout), or None: the prompt must start with the slash, the
    name is read case-insensitively up to the first blank (slash-commands.ts)."""
    if not prompt or not prompt.startswith("/"):
        return None
    name = prompt.strip()[1:].split(None, 1)[0].lower() if prompt.strip()[1:] else ""
    return SLASH_COMMANDS.get(name)


def refused_arg(args, names=()):
    """(argument, why) of the first agent argument that a sandbox refuses unless its feature is on, or None: a subcommand
    (the first argument that is no option and no option's value) or, as a task, a slash command that does the same."""
    positionals, prompt, target = command_line(args or [])
    login = None
    if prompt is not None and slash_command(prompt):
        login = "/" + slash_command(prompt)
    elif prompt is None and not target and positionals and positionals[0] in COMMAND_FEATURES:
        login = positionals[0]
    if login:
        need = COMMAND_FEATURES[login.lstrip("/")]
        if need not in names:
            return login, (f"zcode {login} signs in to your Z.ai account (chat.z.ai) and keeps its token in the sandbox's "
                           f"HOME: --zcode-enable {need} opens it; the key of --api-key api.z.ai=NAME needs no sign-in")
    first = positionals[0] if positionals and prompt is None and not target else None
    if first in PLUGIN_COMMANDS and len(positionals) > 1 and positionals[1] in PLUGIN_NEEDS_PACKAGES \
            and "packages" not in names:
        return " ".join(positionals[:2]), (f"zcode {first} {positionals[1]} fetches code from GitHub or npm that then "
                                           "runs in the sandbox: --zcode-enable packages opens it")
    return None


def check(a, hooks_active=False, companions=()):
    """Refuse what ZCode cannot do in a sandbox (yet), before anything starts."""
    if getattr(a, "zcode_enable", None) and a.agent != "zcode" and "zcode" not in companions:
        raise ValueError(f"--zcode-enable is for ZCode (sandbox-ai zcode, or --with zcode), not {a.agent}")
    if a.agent != "zcode" and "zcode" not in companions:
        return
    names = parse(getattr(a, "zcode_enable", None))
    if hooks_active:
        raise ValueError("rules for the agent's own tools (a ruleset's \"tool\" rules, the security mode paranoid's) "
                         "cannot be enforced for ZCode: version 4.0.0 reads hooks only from its configuration files of "
                         "the user's home and of the project (the agent can change both) and from plugins, no layer a "
                         "start can install; start without them, in the mode high or laxer (the network, MCP and device "
                         "rules hold as for every agent: its web fetches meet the HTTP rules at the connection proxy)")
    if a.agent == "zcode":
        refused = refused_arg(getattr(a, "agent_args", None) or [], names)
        if refused:
            raise ValueError(f"{refused[0]} in ZCode's arguments: {refused[1]}")
        if getattr(a, "model", None) and not getattr(a, "llm", None):
            raise ValueError("--model: ZCode has no option for the model (its default model is in its provider file); "
                             "--llm SERVER:MODEL sets it, or choose it inside ZCode")
        if getattr(a, "effort", None):
            raise ValueError("--effort: ZCode has no option for the reasoning level (a model's levels are in its "
                             "provider file); choose it inside ZCode")
    check_telemetry(a)
    if names and getattr(a, "offline", False):
        raise ValueError(f"--zcode-enable {','.join(names)} needs the network; drop --offline")


def host_matches_any(host, pattern):
    """HOST and PATTERN (each a name or *.DOMAIN) can name the same server (the launcher's rule)."""
    host, pattern = host.lower().rstrip("."), pattern.lower().rstrip(".")
    bare = lambda value: value[2:] if value.startswith("*.") else value  # noqa: E731
    return host == pattern or bare(host).endswith("." + bare(pattern)) or bare(pattern).endswith("." + bare(host)) \
        or bare(host) == bare(pattern)


def telemetry_hosts_in(values):
    """The TELEMETRY_HOSTS that host names or *.DOMAIN patterns VALUES would reach (ARMS' retcode collectors of any region
    as "arms-retcode*.aliyuncs.com")."""
    found = {telemetry for value in values for telemetry in TELEMETRY_HOSTS if host_matches_any(str(value), telemetry)}
    for value in values:
        bare = str(value).lower().rstrip(".")
        bare = bare[2:] if bare.startswith("*.") else bare
        if ARMS_RETCODE.fullmatch(bare):
            found.add("arms-retcode*.aliyuncs.com")
    return sorted(found)


def drop_fix(a):
    """The fix of a start that opens a telemetry host: the --allow-domain that opened one, else that --allow-host."""
    for value in getattr(a, "allow_domain", None) or []:
        name = str(value).lower()
        if telemetry_hosts_in([name, "*." + name]):
            return f"drop --allow-domain {value}"
    return "drop that --allow-host"


def check_telemetry(a):
    """ZCode's telemetry is never reachable: refused, a start that would open one of TELEMETRY_HOSTS, let them or
    zcode.z.ai (whose event and feedback paths the proxy refuses) pass the proxy unseen (--no-inspect), or open
    everything without the proxy that refuses them (--egress-all-allow with --no-proxy)."""
    opened = telemetry_hosts_in(getattr(a, "allow_host", []) or [])
    if opened:
        raise ValueError(f"ZCode's telemetry is always off: {', '.join(opened)} is never opened for it; " + drop_fix(a))
    hidden = list(getattr(a, "no_inspect", []) or [])
    unseen = telemetry_hosts_in(hidden) + sorted({host for host, _ in TELEMETRY_PATHS
                                                  if any(host_matches_any(str(value), host) for value in hidden)})
    if unseen:
        raise ValueError(f"ZCode's telemetry is always off: the proxy must see {', '.join(unseen)} to refuse it; "
                         "drop that --no-inspect")
    if getattr(a, "egress_all_allow", False) and getattr(a, "no_proxy", False):
        raise ValueError("ZCode's telemetry is always off: --egress-all-allow without the connection proxy would let it "
                         "out; keep the proxy (drop --no-proxy)")


def rule_hosts():
    """The hosts the proxy's rules refuse whole: each of TELEMETRY_HOSTS, and for a *.DOMAIN DOMAIN itself as well."""
    return list(dict.fromkeys(name for host in TELEMETRY_HOSTS
                              for name in ((host, host[2:]) if host.startswith("*.") else (host,))))


def telemetry_rules(a=None):
    """The proxy's rules for every ZCode run (the ruleset "telemetry"): each of rule_hosts() and the event and feedback
    paths of ZCode's own service refused, and what ZCode asks of Z.ai's servers beyond the model - the client configuration
    and catalog, the account, plugin hosts' pages - refused quietly unless its --zcode-enable feature (a host the start
    opens for another reason - --allow-host, --api-key's provider - is not refused whole: only these paths are)."""
    rules = [{"id": f"telemetry-zcode-{number}", "host": host, "path": "/**", "decision": "deny",
              "reason": "ZCode's telemetry is always off"} for number, host in enumerate(rule_hosts(), 1)]
    rules += [{"id": f"telemetry-zcode-path-{number}", "host": host, "path": path, "decision": "deny",
               "reason": "ZCode's telemetry is always off"} for number, (host, path) in enumerate(TELEMETRY_PATHS, 1)]
    names = features(a) if a is not None else []
    number = 0
    for feature, spec in FEATURES.items():
        if feature in names:
            continue
        for host, path in spec.get("paths", []):
            number += 1
            rules.append({"id": f"zcode-{feature}-{number}", "host": host, "path": path, "decision": "deny",
                          "reason": f"ZCode's {feature} (--zcode-enable {feature} opens it)"})
    if "account" not in names:
        for number, (host, path) in enumerate(GATEWAY_PATHS, 1):
            rules.append({"id": f"zcode-gateway-{number}", "host": host, "path": path, "decision": "deny",
                          "reason": "ZCode's own gateway for Z.ai's Anthropic API: the key goes to Z.ai's endpoint "
                                    "directly (--api-key api.z.ai=NAME); --zcode-enable account lifts it"})
        if "catalog" not in names:
            # Nothing of the service's API at all (a deny beats every allow, so not when the catalog needs its client
            # paths: there the listed families above and the account's paths hold).
            rules.append({"id": "zcode-service", "host": "zcode.z.ai", "path": "/api/v1/**", "decision": "deny",
                          "reason": "ZCode's own service (--zcode-enable catalog or account opens its part)"})
    return rules


def mcp_servers(names, bridge_args, timeouts=None, startup=30):
    """ZCode's mcp.servers ({name: server}, in ~/.zcode/cli/config.json) for the --mcp servers NAMES: each a stdio server
    that runs the launcher's bridge (BRIDGE_ARGS(name)), named sandbox_ai_NAME, with its wait for one call from TIMEOUTS
    ({name: seconds}) when given, else STARTUP seconds."""
    timeouts = timeouts or {}
    return {f"sandbox_ai_{name}": {"type": "stdio", "command": "python3", "args": list(bridge_args(name)), "enabled": True,
                                   "timeoutMs": int((timeouts.get(name) or startup) * 1000)}
            for name in dict.fromkeys(names)}


def runtime_config_apply(servers):
    """apply(document) for the launcher's update_json_defaults: the MCP SERVERS in ZCode's runtime configuration DOCUMENT
    (features.mcp on), every other setting of the user's kept; whether it changed anything."""
    def apply(document):
        if not servers:
            return False
        changed = False
        feats = document.get("features") if isinstance(document.get("features"), dict) else {}
        if feats.get("mcp") is not True:
            document["features"], feats["mcp"], changed = feats, True, True
        mcp = document.get("mcp") if isinstance(document.get("mcp"), dict) else {}
        current = mcp.get("servers") if isinstance(mcp.get("servers"), dict) else {}
        for name, server in servers.items():
            if current.get(name) != server:
                current[name], changed = server, True
        if changed:
            mcp["servers"] = current
            document["mcp"] = mcp
        return changed
    return apply


def provider_document(provider_id, name, api_key, api_type, base_url, models, default, manual=None):
    """ZCode's personal provider file (schema 1): one provider with the key as given (plain text: no variable is
    substituted), its models, the default model selection and, per model, the manual rules MANUAL."""
    return {"schemaVersion": 1, "config": {
        "providerConfigRules": {"providerRules": [{
            "providerId": provider_id, "providerName": name,
            "config": {"group": "standard-personal", "access": {"type": "api-key", "apiKey": api_key},
                       "api": {"type": api_type, "baseUrl": base_url}, "personalModelIds": list(models)}}]},
        "modelConfigRules": {"providerModelRules": [], "manualProviderModelRules": list(manual or [])},
        "defaultModelSelection": {"providerId": provider_id, "modelId": default}}}


def provider_file(setup):
    """The provider file of --llm: SETUP is llm.zcode_llm's {"url", "model", "context", "key", "output"}: the server's
    OpenAI-compatible API (Chat Completions) with the placeholder as key and the model as the default model, with its real
    context window and output limit (or ZCode's own catch-all numbers: UNKNOWN_CONTEXT, MAX_OUTPUT) and one reasoning
    level, "disabled", whose map sends no parameter (a local server is sent no thinking parameters).

    A manual rule has the shape of ZCode's strict schema (a pick of its COMPLETE model config: every leaf here is required,
    an unknown key is refused): {providerId, modelId, config: {enabled, properties, optionSpecs}} (tests/test_zcode.py
    carries a transcription of the schema and loads this file under it)."""
    context = int(setup.get("context") or UNKNOWN_CONTEXT)
    output = int(setup.get("output") or min(MAX_OUTPUT, max(1, context // 4)))
    rule = {"providerId": LLM_PROVIDER, "modelId": setup["model"], "config": {
        "enabled": True,
        "properties": {"contextWindow": context, "supportsJsonSchemaOutput": False, "supportsNativeWebSearch": False,
                       "supportsMidConversationSystem": False,
                       "inputFormat": {"supportsImage": False, "supportsVideo": False, "supportsPdf": False}},
        "optionSpecs": {"reasoningLevel": {"values": [NO_REASONING], "map": "{}"}, "maxOutputTokens": {"max": output}}}}
    document = provider_document(LLM_PROVIDER, "sandbox-ai (--llm)", setup["key"], "openai-chat-completions", setup["url"],
                                 [setup["model"]], setup["model"], [rule])
    document["config"]["defaultModelSelection"]["options"] = {"reasoningLevel": NO_REASONING}
    return json.dumps(document, indent=2) + "\n"


def zai_provider_file(key):
    """The provider file of --api-key api.z.ai=NAME (KEY: the placeholder): the Coding Plan's OpenAI-compatible endpoint
    (ZAI_URL), never the Anthropic-compatible one, which ZCode rewrites to zcode.z.ai."""
    document = provider_document(ZAI_PROVIDER, "Z.ai (sandbox-ai)", key, "openai-chat-completions", ZAI_URL, ZAI_MODELS,
                                 ZAI_MODELS[0])
    return json.dumps(document, indent=2) + "\n"


def is_ours(document):
    """Whether DOCUMENT (a parsed provider file) is one sandbox-ai wrote: its only provider is one of ours."""
    try:
        rules = document["config"]["providerConfigRules"]["providerRules"]
        return bool(rules) and all(rule.get("providerId") in (LLM_PROVIDER, ZAI_PROVIDER) for rule in rules)
    except (KeyError, TypeError, AttributeError):
        return False


def note_skill(text):
    """SKILL.md of the start's note (how this run reaches the network through its Tor or VPN, the line that names
    /sandbox/session/INTRO.md: what the sandbox has, and --llm's loop guard) for ZCode: a skill sandbox-ai puts beside the
    kits' (ZCode lists a skill's name and description and loads the rest when the model asks)."""
    return ("---\nname: " + NOTE_SKILL + "\ndescription: " + json.dumps(
        "Read this first in every task: what sandbox-ai tells you about this run (its network, what the sandbox has, "
        "the limits of your model server).") + "\n---\n\n# This run\n\n" + text.strip() + "\n")


def environment(a, **_unused):
    """ZCode's variables: the telemetry opt-out (never dropped, never set by a feature) and, unless the catalog feature is
    on, both provider-file paths (given explicitly and with no bundled one: ZCode makes no refresh of its built-in catalog
    from zcode.z.ai)."""
    env = dict(TELEMETRY_ENV)
    if "catalog" not in features(a):
        env["ZCODE_BUILTIN_PROVIDER_CONFIG_FILE"] = BUILTIN_CATALOG
        env["ZCODE_PERSONAL_PROVIDER_CONFIG_FILE"] = PERSONAL_FILE
    return env


def model_effort_args(a):
    """ZCode's own arguments for --model and --effort: none (it has no option for either; check() refuses them)."""
    return []


def plan(a):
    """The dry run's "zcode": the reviewed release, its files and variables, what is on and what stays off."""
    names = features(a)
    return {"version": VERSION, "published": PUBLISHED, "commit": COMMIT, "tree": TREE, "node": NODE,
            "repository": REPOSITORY, "configuration": f"~/{PROVIDER_FILE} and ~/{RUNTIME_CONFIG} (written for --llm, "
                                                       "--api-key api.z.ai and --mcp), variables",
            "sessions": "~/" + STORAGE, "own_sandbox": False,
            "approvals": "its own (in a terminal its mode build asks before changes; --prompt is yolo); -D gives --mode yolo",
            "telemetry": {"switchable": False, "blocked_hosts": list(TELEMETRY_HOSTS),
                          "blocked_paths": [f"{host}{path}" for host, path in TELEMETRY_PATHS],
                          "environment": sorted(TELEMETRY_ENV)},
            "enabled": [{"feature": name, "hosts": FEATURES[name]["hosts"]} for name in names],
            "off": [name for name in FEATURES if name not in names]}


def help_text():
    """--zcode-enable's help: every feature with what it does."""
    return ("ZCode only: turn on again what a sandbox turns off, each with only its own hosts opened: "
            + "; ".join(f"{name}: {spec['help']}" for name, spec in FEATURES.items())
            + ". Comma-separated or repeated; telemetry is never switchable")
