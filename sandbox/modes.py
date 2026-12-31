"""Security modes: named presets of the launcher's options, from open to paranoid. Standard library only.

A mode sets defaults; options (on the command line or in the project file) may only narrow it. In the strict
modes (high, paranoid) an option that would widen the sandbox beyond the mode is refused, naming the mode and
the laxer mode that would allow it. lax, low and medium only change defaults: each of them still allows
everything the launcher allowed before modes existed (medium is exactly that start). open (0.2.91, "everything
allowed") is lax and every restriction the launcher otherwise keeps lifted (see OPEN_DECIDE below); what the
administrator's policy forbids of it is held back and said (held_back), never a refusal of the mode.

--ask allow (every question answered "allow" by the launcher) is no widening of a strict mode the human chose
(--mode, the project file, defaults.json): it is their answer to the mode's questions, given beforehand, and the
start says so in a warning; what the mode refuses stays refused. It is refused where a floor chose the strict mode
(the administrator's min_mode, a preset's mode, --mode-at-least): those questions are not the starter's to answer
unseen (ask_allow_refusal).

Where the mode comes from, the first that is set: --mode, the project file's "mode", "mode" in
~/.config/sandbox-ai/defaults.json, else medium. The administrator's policy key min_mode is a floor: a mode
below it is refused, and without a choice the floor is the mode.

Changing the mode of a running sandbox (`sandbox-ai mode RUN MODE [--restart]`, mode_cmd.py): what holds each part
of a mode decides whether it changes while the run goes on (live) or only with a restart (SWITCH below; a test
keeps it complete for every key of MODES):

  part of the mode                           held by                              changes
  -----------------------------------------  -----------------------------------  ---------------------------------
  network default (lax: every destination;   firewall, proxy allow-list           live: a stricter mode closes it
  low: the development hosts) and what the                                        at once (firewall's mode chain,
  start's options opened that the new mode                                        the proxy ends open connections);
  refuses (--allow-host ... in high)                                              a laxer mode opens its default as
                                                                                  `sandbox-ai net allow` does
  what was allowed during the run            supervisor (firewall, proxy)         live: taken back by high and
  (net allow, approvals for the run)                                              paranoid, which ask again
  what `net allow` may open ("refuses")      supervisor, run.json                 live
  approval scope (high: run, paranoid: once) supervisor's broker, run.json        live
  the mode's ruleset: HTTP rules (high asks  proxy (rules read anew)              live
  before writes, paranoid refuses all but
  the provider), hosts that taint the run
  taint: questions before MCP tool calls     MCP relays, the agents' hook server  restart
  and the agent's own tools; MCP results
  and the agent's web tools as sources
  devices handed over later (rule default)   launcher                             restart
  package guard (new names, minimum age)     proxy                                live
  open: no request filtering (--pentest-all  supervisor's decisions (pentest-profile, live (the start's own
  for every host), its decisions per kind    decide-kind ops, sent by mode_cmd)    --decide and --pentest-all stay)
  open: this host's loopback, names that     the pod's network (pasta, slirp4netns) restart
  follow into private, link-local and        and config.json's follow
  metadata addresses
  secret guard (on_send, on_shape)           proxy                                live
  canaries: on_read, on_send                 launcher's watch, proxy              live (a token in a push: restart)
  canaries: the files planted (categories)   the HOME, planted at the start       restart
  ask (lax: no questions)                    supervisor's broker, made at start   restart (until then: questions
                                                                                  stay on, or what would be asked
                                                                                  is refused)
  privacy check of every push and write,     proxy's push checker, publish check  both: off at once (its SSH block
  its SSH block                                                                   too); on again at once where the
                                                                                  start had it, else restart
  limits (memory, CPUs, processes)           the container's cgroup               restart (`sandbox-ai limits RUN`
                                                                                  changes them by hand)
  workspaces read-only (--workspace-ro,      mounts                               restart
  other_workspaces_ro)
  flags (--log-debug), telemetry level       the start's environment and logs     restart
  options the new mode refuses at a start    the container as it was made         restart, and only without them
  (--device, --gpu, --gui, rw --mount, an                                         (--drop-option): they stay until
  MCP server with network, --no-proxy ...)                                        then, and the change says so

Stricter is applied at once, without a question; laxer is asked (naming what opens) and refused below a floor (the
administrator's min_mode, a preset's mode, --mode-at-least). A run of an older sandbox-ai, one without the connection
proxy and an MCP server's own sandbox change with a restart only.

The launcher loads this module by path (launchers run with python -I) and passes itself as L; nothing here
reads the launcher at import time.
"""
import contextlib
import os
import re

NAMES = ("open", "lax", "low", "medium", "high", "paranoid")  # in rising strictness
DEFAULT = "medium"
STRICT = ("high", "paranoid")
SCOPES = ("once", "run", "always")  # approval scopes, narrowest first

# Options that choose the shape of the network. Given explicitly, they replace the mode's network default
# (--mode lax --profile development: the development hosts, not everything); the other network options add
# to it.
NETWORK_SHAPE = ("profile", "offline", "egress_all_allow", "no_provider_defaults", "local_config")

# The modes. "network": options for the network unless one of NETWORK_SHAPE is given; "ask", "privacy_check",
# "limits": defaults unless the option is given; "flags": options always added (they only narrow; open's widen);
# "approval_scope": the widest scope an approval may have (the policy's max_approval_scope can narrow it
# further); "other_workspaces_ro": every workspace but the first (/work) read-only; "rules": the mode's own
# ruleset (see ruleset()); "taint": what the mode does once untrusted content entered the run (see
# taint_settings()); "canaries": the decoy
# files (canary.py): "categories" planted at least, "on_read"/"on_send" weighed like a ruleset's "canary" section
# (the strictest wins). Without the key, the launcher's own: credentials and home, a read reported, a token leaving
# stops. "packages": the package guard's decisions, weighed like a ruleset's "packages" section (the strictest wins):
# the strict modes ask before a download of a package whose name is brand new (possibly slopsquatted), and keep
# the minimum release age at 14 days whatever your defaults say (package_min_age_days). "packages_base": where the
# mode's own defaults for the guard differ from the launcher's (lax, which asks nothing: young versions are recorded).
# "secrets": the secret guard's decisions (the proxy's search of every request for the run's secrets and for token
# shapes), weighed like a ruleset's "secrets" section (the strictest wins): the strict modes refuse a request that
# carries a secret the run was given to a host it was not given for; high asks before one that carries what looks
# like a credential, paranoid refuses it. Without the key: both are reported.
# "telemetry": the least --telemetry level (agent_sandbox.telemetry_level; off when the key is missing). Telemetry is
# always off (there is no level on since 0.1.95); strict holds back the agents' other calls as well.
# "decide": the mode's decisions per kind (--decide KIND=VALUE before the start's own, which win); "addresses": "open"
# - what no other mode opens: this host's loopback (pasta's --map-host-loopback, slirp4netns without
# --disable-host-loopback, the Mac's 127.0.0.1 through podman machine), names that follow into private, link-local and
# metadata addresses (said once, as metadata_warnings), a known malicious package version reported, not refused
# ("malicious": "report" in "packages_base"). open is the human's "everything allowed" (the user 2026-12-28: "wir bauen
# hier keine nanny software"): only the administrator's policy holds a part of it back (held_back), and the start says
# which. Telemetry stays off in every mode (the user's own rule).
OPEN_DECIDE = {"exfil": "allow", "relays": "allow", "proxy-requests": "allow", "address-names": "allow",
               "embedded-urls": "allow", "canaries": "report", "young-packages": "allow", "new-packages": "allow"}
MODES = {
    "open": {
        "summary": "everything allowed: as lax (every outbound destination, no approval questions, --log-debug), and "
                   "no request filtering (--pentest-all), exfiltration services, relays and proxy requests allowed, no "
                   "privacy check of pushes and writes, the package and secret guards and canaries report only (a "
                   "known malicious package version too), private and link-local addresses by any name, the clouds' "
                   "metadata services and this host's loopback reachable; telemetry stays off",
        "network": ["--egress-all-allow"], "ask": "off", "privacy_check": "off",
        "flags": ["--log-debug", "--pentest-all"], "pentest_all": True, "decide": dict(OPEN_DECIDE),
        "canaries": {"on_read": "report", "on_send": "report"},
        "packages_base": {"min_age": "report", "new_names": "report", "malicious": "report"},
        "secrets": {"on_send": "report", "on_shape": "report"}, "addresses": "open"},
    "lax": {
        "summary": "every outbound destination (--egress-all-allow), logged with --log-debug; no approval questions",
        "network": ["--egress-all-allow"], "ask": "off", "flags": ["--log-debug"],
        # Everything is open on purpose: a canary token leaving is reported, not refused (rulesets may be stricter).
        "canaries": {"on_read": "report", "on_send": "report"},
        # Nothing is asked in this mode: a young package version is recorded, not held (a known malicious one is
        # refused all the same; rulesets may be stricter).
        "packages_base": {"min_age": "report"}},
    "low": {
        "summary": "development hosts: the provider, PyPI, npm, GitHub and the OpenAI and Anthropic APIs; "
                   "approvals on",
        "network": ["--profile", "development", "--allow-npm"]},
    "medium": {
        "summary": "the launcher's defaults: the agent's provider only, approvals on (the default mode)"},
    "high": {
        "summary": "the provider only, nothing can be opened by options; approvals at most for the run; writes "
                   "to other hosts are asked; workspaces after the first read-only; no devices, nested containers, "
                   "Wayland or variants on your own base images; privacy check of every push; 4g memory, 2048 processes",
        "privacy_check": "always", "privacy_writes": "every", "limits": {"memory": "4g", "pids": "2048"},
        "approval_scope": "run",
        "other_workspaces_ro": True, "rules": "ask-writes", "taint": "ask-mcp",
        "canaries": {"categories": ["credentials", "home"], "on_read": "ask", "on_send": "stop"},
        "packages": {"new_names": "ask", "min_age_days": 14},
        "secrets": {"on_send": "block", "on_shape": "ask"}},
    "paranoid": {
        "summary": "as high, and: every HTTP request but the provider's refused, approvals only once, all "
                   "workspaces read-only, no -D, no display, no MCP server with network, no services, --log-debug; 2g "
                   "memory, 2 CPUs, 1024 processes",
        "privacy_check": "always", "privacy_writes": "every", "limits": {"memory": "2g", "cpus": "2", "pids": "1024"},
        "approval_scope": "once", "flags": ["--workspace-ro", "--log-debug"], "rules": "deny",
        "canaries": {"categories": ["credentials", "home"], "on_read": "stop", "on_send": "stop"},
        "packages": {"new_names": "ask", "min_age_days": 14}, "secrets": {"on_send": "block", "on_shape": "block"},
        "taint": "escalate", "telemetry": "strict"},
}
WRITE_METHODS = ["POST", "PUT", "PATCH", "DELETE"]

# How each key of a mode changes for a running sandbox (the table in this module's docstring): "live" (the running
# supervisor, proxy and firewall take it), "restart" (only a new start), "both" (a part of each; the text says which).
# (how, what `sandbox-ai mode` says of it; the app and the web interface have their own words per key)
SWITCH = {
    "network": ("live", "what it may reach by default"),
    "refuses": ("live", "what `sandbox-ai net allow` may open during the run"),
    "approval_scope": ("live", "how long an answer may hold (approval scope)"),
    "rules": ("live", "the mode's HTTP rules"),
    # (both: the text is the part that changes live; mode_cmd.parts names the part that needs the restart - the
    # questions before MCP tool calls and the agent's own tools in a tainted run, the canary files planted)
    "taint": ("both", "which hosts taint the run"),
    "packages": ("live", "the package guard's decisions"),
    # (open: the pentest profile pentest-everything for every host - `sandbox-ai approvals all RUN on` - and the
    # decisions per kind - `sandbox-ai approvals kinds RUN` -, both at once; this host's loopback and the names that
    # follow into private, link-local and metadata addresses need the restart)
    "pentest_all": ("live", "no request filtering (--pentest-all)"),
    "decide": ("live", "the decisions per kind of question (--decide)"),
    "addresses": ("restart", "this host's loopback, and names that follow into private, link-local and metadata "
                             "addresses"),
    "packages_base": ("live", "the package guard's decisions"),
    "secrets": ("live", "the secret guard's decisions"),
    "canaries": ("both", "what a read of a canary file and a canary token leaving do"),
    "ask": ("restart", "whether questions are asked at all"),
    # (both: off at once - the proxy's SSH block, push and publish checks, ProxyServer.privacy_lifted -; on again at once
    # where the start had it, else with a restart: the checker is made at the start)
    "privacy_check": ("both", "the privacy check of pushes and writes"),
    "privacy_writes": ("restart", "which writes the privacy check's warnings are asked about"),
    "limits": ("restart", "memory, CPU and process limits"),
    "other_workspaces_ro": ("restart", "workspaces after the first read-only"),
    "flags": ("restart", "--workspace-ro, --log-debug, --pentest-all"),
    "telemetry": ("restart", "the telemetry level"),
    "summary": (None, ""),
}


def rank(name):
    return NAMES.index(name)


def check_name(value, where):
    if value not in NAMES:
        raise ValueError(f"{where}: the security mode is one of {', '.join(NAMES)}, not {value!r}")
    return value


def summaries():
    """["NAME: what it does"] for --help, sandbox-ai doctor and the wizard."""
    return [f"{name}: {MODES[name]['summary']}" for name in NAMES]


# The agent's own tools that act or fetch: in paranoid they ask once the run is tainted (through its hooks).
TAINTED_TOOLS = ["Bash", "Write", "Edit", "MultiEdit", "NotebookEdit", "apply_patch", "WebFetch"]


def taint_settings(name):
    """What the mode does once untrusted content entered the run (docs/guide/approvals.md, Rulesets: the run's taint), as sections
    of its ruleset: "untrusted" (the sources) and rules with "when": {"tainted": true}; {} without escalation.
    high: content from a host other than the provider taints, and then every MCP tool call asks (writes to such
    hosts ask anyway). paranoid: every MCP tool result and the agent's WebSearch and WebFetch taint as well
    (WebSearch runs at the provider, past the proxy), and then the agent's shell, file edits and fetches ask too."""
    kind = MODES[name].get("taint")
    if not kind:
        return {}
    settings = {"untrusted": [{"id": "mode-hosts", "host": "*"}],
                "mcp": [{"id": "mode-tainted-mcp", "server": "*", "tool": "*", "when": {"tainted": True},
                         "decision": "ask", "reason": f"security mode {name}: an MCP tool call in a tainted run"}]}
    if kind == "escalate":
        settings["untrusted"] += [{"id": "mode-mcp-results", "server": "*", "tool": "*"},
                                  {"id": "mode-agent-web", "agent": "*", "tool": ["WebSearch", "WebFetch"]}]
        settings["tool"] = [{"id": "mode-tainted-tools", "tool": TAINTED_TOOLS, "when": {"tainted": True},
                             "decision": "ask",
                             "reason": f"security mode {name}: the agent's shell, edits and fetches in a tainted run"}]
    return settings


# --- choosing the mode ----------------------------------------------------------------------------------------

def resolve(cli, project, project_path, defaults, defaults_path, policy, policy_path, server=False):
    """(mode, origin): --mode CLI, else the project file's mode, else your defaults' (not for an MCP server's own
    sandbox: SERVER), else medium. The policy's min_mode is a floor nothing may go below."""
    floor = policy.get("min_mode")
    if cli:
        name, origin = cli, "--mode"
    elif project and project.get("mode"):
        name, origin = project["mode"], f"the project file {project_path}"
    elif defaults.get("mode") and not server:
        name, origin = defaults["mode"], f"your defaults {defaults_path}"
    elif floor and rank(floor) > rank(DEFAULT):
        return floor, f"the administrator's policy {policy_path} (min_mode)"
    else:
        return DEFAULT, "default"
    if floor and rank(name) < rank(floor):
        raise ValueError(f"The security mode {name} ({origin}) is below the administrator's minimum, {floor} "
                         f"({policy_path}, min_mode); choose {' or '.join(NAMES[rank(floor):])}")
    return name, origin


# --- the mode's defaults ---------------------------------------------------------------------------------------

def explicit(l, argv):
    """The destinations (argparse dest) of the options ARGV (as on the command line, the agent first) gives."""
    return l.explicit_destinations(argv)


def host_cpus():
    """The launcher's default --cpus: half of this host's CPUs."""
    return max(1, (os.cpu_count() or 2) // 2)


def limit_ceiling(name, key):
    """The mode's limit for KEY (memory, cpus, pids) as text, or None: no limit beyond the launcher's own."""
    limits = MODES[name].get("limits", {})
    if key == "cpus" and name in STRICT:
        # Never more than the launcher's default, half of the host's CPUs.
        return str(min(int(limits.get("cpus", host_cpus())), host_cpus()))
    return limits.get(key)


def defaults(name, given):
    """The options the mode adds for a start whose options set GIVEN (destinations)."""
    mode, tokens = MODES[name], []
    if not given & set(NETWORK_SHAPE):
        tokens += mode.get("network", [])
    if "ask" in mode and "ask" not in given:
        tokens.append(f"--ask={mode['ask']}")
    if "privacy_check" in mode and "privacy_check" not in given:
        tokens.append(f"--privacy-check={mode['privacy_check']}")
    if "privacy_writes" in mode and "privacy_writes" not in given:
        tokens.append(f"--privacy-writes={mode['privacy_writes']}")
    for key in ("memory", "cpus", "pids"):
        value = limit_ceiling(name, key) if key in mode.get("limits", {}) else None
        if value and key not in given:
            tokens += [f"--{key}", value]
    # (the mode's decisions per kind first: a --decide of the start's own comes after them and wins - decide_given)
    tokens += [f"--decide={kind}={value}" for kind, value in mode.get("decide", {}).items()]
    return tokens + mode.get("flags", [])


def held_back(l, name, tokens, policy):
    """(tokens, held): the mode NAME's own TOKENS (defaults) without what the administrator's POLICY forbids, and what
    it held back as [{"option", "why"}]. Only for open: everything allowed is the human's choice, and the policy alone
    holds a part of it back - said at the start, never a refusal of the whole mode (the user 2026-12-28). The other
    modes are refused as before when the policy forbids what they set (check_policy names the mode)."""
    if name != "open" or not isinstance(policy, dict) or not policy:
        return list(tokens), []
    forbid = [str(entry) for entry in policy.get("forbid") or [] if isinstance(entry, str)]
    decide = [str(kind) for kind in policy.get("forbid_decide") or [] if isinstance(kind, str)]
    where = getattr(l, "POLICY_FILE", "the policy")
    kept, held = [], []
    for token in tokens:
        option, equals, value = token.partition("=")
        why = None
        if option in forbid or (equals and token in forbid):
            why = f"forbid {option if option in forbid else token} in {where}"
        elif option == "--pentest-all" and getattr(l.RUNTIME, "PENTEST_ALL", "pentest-all") in decide:
            why = f"forbid_decide {l.RUNTIME.PENTEST_ALL} in {where}"
        elif option == "--decide":
            kind, _, setting = value.partition("=")
            try:
                found = l.RUNTIME.decide_forbidden(decide, kind, setting) if decide else None
            except Exception as exc:  # noqa: BLE001 - what cannot be told is held back: the policy stands
                found = f"{kind} (not to be told: {exc})"
            if found:
                why = f"forbid_decide {found} in {where}"
        elif option == "--egress-all-allow" and "--dns" in forbid:
            why = f"forbid --dns in {where} (every destination resolves names for real)"
        if why:
            held.append({"option": token, "why": why})
        else:
            kept.append(token)
    return kept, held


def open_notes(a):
    """[(level, text)] the start says of the mode open: one note of what it is (telemetry stays off), one warning for
    the clouds' metadata services it reaches, and what the administrator's policy held back of it."""
    if getattr(a, "mode", None) != "open":
        return []
    notes = [("note", "security mode open: everything allowed - no questions, no request filtering (--pentest-all), "
                      "no privacy check, the guards and canaries report only, the local network, link-local addresses "
                      "and this host's loopback reachable" + (f" (at {a.host_loopback_address})"
                                                              if getattr(a, "host_loopback_address", None) else "")
                      + "; every connection logged; telemetry stays off (always)")]
    if getattr(a, "egress_all_allow", False):
        notes.append(("warning", "security mode open: the clouds' metadata services (169.254.169.254, fd00:ec2::254 ...) "
                                 "are reachable: on a cloud VM the sandbox can take this host's cloud credentials there "
                                 "(its instance role, tokens)"))
    held = getattr(a, "mode_held", None) or []
    if held:
        notes.append(("warning", "security mode open: the administrator's policy holds back "
                                 + "; ".join(f"{item['option']} ({item['why']})" for item in held)))
    return notes


def apply(l, argv, a, document, project_path, user_defaults, policy):
    """A (the parsed ARGV, project file applied) with the mode's defaults: parsed again with them in front of the
    options when the mode adds any. Records a.mode, a.mode_origin and a.mode_options (what the mode added)."""
    server = bool(getattr(a, "mcp_socket_dir", None))
    name, origin = resolve(a.mode, document, project_path, user_defaults, l.defaults_file(), policy,
                           l.POLICY_FILE, server)
    given = explicit(l, argv)
    tokens, held = held_back(l, name, defaults(name, given), policy)
    if tokens:
        a = l.parse_args([argv[0], *tokens, *argv[1:]])
    # mode_given: the destinations the options set; the others may hold the mode's values (check_policy says so).
    a.mode, a.mode_origin, a.mode_options, a.mode_given = name, origin, tokens, sorted(given)
    a.mode_held = held  # (open: what the administrator's policy held back of it - open_notes says it)
    return a


def refusal(l, agent, options, name):
    """Why the mode NAME refuses a start of AGENT with OPTIONS (as on the command line), or None: for the
    wizard, which asks only what the mode allows."""
    argv = [agent, *options]
    a = l.parse_args([agent, *defaults(name, explicit(l, argv)), *options])
    found = widening(l, a, name)
    return f"{found[0][0]} widens the security mode {name}: {found[0][1]}" if found else None


# --- what the mode refuses -------------------------------------------------------------------------------------

def defined_servers(a, l):
    """{name: definition} of the MCP servers the start A can name: yours, the built-in ones, its project's, its
    helpers'."""
    return {**l.load_mcp_module().definitions(getattr(a, "project_document", None)),
            **(getattr(a, "helper_definitions", None) or {})}


def mcp_has_network(definition, l):
    """A server definition (mcp.py) whose sandbox or container reaches the network."""
    if isinstance(definition.get("remote"), dict):
        return True  # (hosted on the internet: through its relay the agent acts there)
    if "image" in definition or "rootfs" in definition:
        return definition.get("network", "none") in ("full", "internet")
    options = l.canonical_options(list(definition.get("options", [])))
    return not ("--offline" in options or "--profile=offline" in options
                or any(a == "--profile" and b == "offline" for a, b in zip(options, options[1:])))


def _beyond_provider(a, l):
    """The --allow-host names of A that are not its agent's provider: the agents' own model and login hosts
    (provider_hosts) and the hosts of its --api-key, the model API it is given a key for, are its provider - the
    strict modes refused `--api-key` for the agent's very own API, blaming an --allow-host nobody typed, and the agents
    whose model only comes with --api-key or --llm (goose, letta, nanobot, openhands, pi, omp) could not run there at all
    (integration review 2026-12-02)."""
    own = set()
    with contextlib.suppress(Exception):  # (whatever cannot be told counts as beyond: the rule refuses as before)
        own |= set(l.provider_hosts(a))
    with contextlib.suppress(Exception):
        own |= {str(host) for host, _, _ in l.api_key_values(a, check=False)}
    return [host for host in a.allow_host if host not in own]


def _given(values, option):
    return " ".join(f"{option} {value}" for value in values) or None


def _size(value):
    """Bytes of a --memory value such as 4g, 512m or 1048576, or None if it is no size."""
    match = re.fullmatch(r"([0-9]+)([kmg]?)", str(value).strip().lower())
    return int(match[1]) << {"": 0, "k": 10, "m": 20, "g": 30}[match[2]] if match else None


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


# (modes that refuse it, what was given in A or None, why it widens). Checked on the parsed options, so a profile,
# a short form, a project file or a Git token (which opens its server) counts as what it sets.
RULES = [
    # First: --llm opens its server's address itself (--allow-host-port for a server on this host's loopback,
    # --allow-tcp, --allow-host: llm.network_options), so the refusal names what the user gave, not those.
    (STRICT, lambda a, l: f"--llm {a.llm}" if a.llm else None, "it opens the LLM server's address"),
    (STRICT, lambda a, l: _given([p for p in a.profile if p != "offline"], "--profile"),
     "a network profile opens more than the agent's provider"),
    (STRICT, lambda a, l: "--egress-all-allow" if a.egress_all_allow else None, "it opens every destination"),
    (STRICT, lambda a, l: " ".join(f"--allow-{p}" for p in a.presets) or None,
     "it opens hosts beyond the agent's provider (a Git token for github.com opens them too)"),
    (STRICT, lambda a, l: "--frontier" if a.frontier else None, "it opens the OpenAI and Anthropic APIs"),
    (STRICT, lambda a, l: _given(list(dict.fromkeys(getattr(a, "companions", None) or [])), "--with"),
     "another agent in the sandbox reaches its own provider"),
    (STRICT, lambda a, l: _given(list(dict.fromkeys(getattr(a, "helper", None) or [])), "--helper"),
     "a helper reaches its own provider and works on the same workspace"),
    # In a run with --llm: a helper with its own provider beside the run's LLM server (the human's choice, asked).
    (STRICT, lambda a, l: _given([value for value in getattr(a, "llm_for", None) or []
                                  if str(value).endswith("=provider")], "--llm-for"),
     "a helper reaches its own provider with your login, beside the run's LLM server"),
    # Before --allow-host: --allow-domain DOMAIN is --allow-host DOMAIN '*.DOMAIN' (expand_domains), named as given.
    (STRICT, lambda a, l: _given(getattr(a, "allow_domain", None) or [], "--allow-domain"),
     "it opens a domain and every name below it, beyond the agent's provider"),
    # Before --allow-host as well: a wildcard below a shared service (expand_shared_wildcards), named as given.
    (STRICT, lambda a, l: _given(getattr(a, "allow_shared_wildcard", None) or [], "--allow-shared-wildcard"),
     "a wildcard below a shared service lets the agent open any server anyone rents there, and send data there"),
    (STRICT, lambda a, l: _given(_beyond_provider(a, l), "--allow-host"),
     "it opens hosts beyond the agent's provider (so does a Git token for another server)"),
    (STRICT, lambda a, l: _given(a.allow, "--allow-net"), "it opens addresses"),
    (STRICT, lambda a, l: _given(a.allow_tcp, "--allow-tcp"), "it opens TCP ports"),
    (STRICT, lambda a, l: _given(getattr(a, "allow_udp", None) or [], "--allow-udp"), "it opens UDP ports"),
    (STRICT, lambda a, l: _given(getattr(a, "vpn_bypass_tcp", None) or [], "--vpn-bypass-tcp"),
     "it reaches an address of your network past Tor, from your own address"),
    (STRICT, lambda a, l: _given(a.allow_host_port, "--allow-host-port"),
     "it opens ports on the host (so does a Git token for a server on this host)"),
    (STRICT, lambda a, l: ("--nameserver " + " ".join(a.nameserver)) if a.nameserver else "--dns" if a.dns
     else None, "DNS lookups leave the sandbox"),
    (STRICT, lambda a, l: "--vpn-check warn" if getattr(a, "vpn_check", None) == "warn" else None,
     "a failed VPN check would only be said, and traffic found past the VPN during the run would not end it"),
    (STRICT, lambda a, l: "--no-proxy" if a.no_proxy else None,
     "without the proxy, connections are neither logged nor asked about, and pushes are not checked"),
    (STRICT, lambda a, l: _given(a.no_inspect, "--no-inspect"), "TLS to these hosts passes unchecked"),
    (STRICT, lambda a, l: "--ask=off" if a.ask == "off" else None, "nothing would be asked before a connection"),
    (STRICT, lambda a, l: f"--privacy-check={a.privacy_check}" if a.privacy_check != "always" else None,
     "pushes would not all be checked"),
    (STRICT, lambda a, l: "--privacy-writes=publish" if getattr(a, "privacy_writes", None) == "publish" else None,
     "the privacy check's warnings in writes that are no publishing endpoint's would pass unasked"),
    (STRICT, lambda a, l: "--no-canaries" if getattr(a, "canaries", None) == "none" else None,
     "without canary files a read of credentials or a leaking token goes unnoticed"),
    (STRICT, lambda a, l: "--no-package-guard" if getattr(a, "no_package_guard", False) else None,
     "without the package guard a known malicious package, a release of today or a made-up name is downloaded "
     "unchecked"),
    (STRICT, lambda a, l: _given([spec for spec in getattr(a, "allow_send", None) or []
                                  if str(spec).strip().startswith("*@") or str(spec).strip().endswith("@*")],
                                 "--allow-send"),
     "a * there lets any secret out, or a secret go to any host, past the secret guard (name the kind of value and "
     "the host)"),
    (("paranoid",), lambda a, l: "--telemetry off" if getattr(a, "telemetry", None) == "off" else None,
     "the agents would make calls beyond the model's (plugin downloads, model lists, language servers)"),
    (STRICT, lambda a, l: _given(a.device, "--device"), "the device's driver runs in your host's kernel"),
    (STRICT, lambda a, l: f"--gpu {a.gpu}" if a.gpu else None, "the GPU's driver runs in your host's kernel"),
    (STRICT, lambda a, l: "--nested-containers" if getattr(a, "nested_containers", False) else None,
     "the agent gets user namespaces of its own and more system calls, which reach more of your host's kernel"),
    (STRICT, lambda a, l: "--gui-wayland" if a.gui_wayland else None, "it reaches your desktop's compositor"),
    (STRICT, lambda a, l: f"--image-variant {a.image_variant}" if getattr(l, "variant_base", None) and
     l.variant_base(a) else None,
     "the variant is built on an image of yours that nobody reviewed, and the sandbox's own supervisor (firewall, "
     "proxy, approvals) would run from its programs"),
    (("paranoid",), lambda a, l: _given(list(getattr(a, "service", None) or []), "--service"),
     "an image nobody reviewed would run beside the agent, on its network"),
    # An SSH key's MCP server: the agent works on a server of yours with a key of yours, through tools that ask and log.
    (("paranoid",), lambda a, l: _given(list(getattr(a, "ssh_key", None) or []), "--ssh-key"),
     "an MCP server would reach a server of yours with a key of yours, for the agent"),
    # A link between an MCP server and a service of the start: a path between two things that were separate. In high
    # it is allowed (the user, 2026-11-27): the linked server reaches the link alone then (mcp.linked_network).
    (("paranoid",), lambda a, l: _given(list(getattr(a, "mcp_service", None) or []), "--mcp-service"),
     "an MCP server would reach a port of a service of the start, which the agent reaches too"),
    (STRICT, lambda a, l: _given([m for m in a.mount if m.rsplit(":", 1)[-1] == "rw"], "--mount"),
     "the agent could write a host folder"),
    # A start's own folder for an MCP server (a memory per project): what the agent has it keep there outlives the run.
    # TARGET=default is the definition's folder again: it adds no host folder, so it is no widening. Neither are
    # exchange and empty (a folder of the session, removed with it) or workspace (the project the agent has anyway).
    (("paranoid",), lambda a, l: _given([m for m in getattr(a, "mcp_mount", None) or []
                                             if not m.endswith(":ro")
                                             and m.partition(":")[2].partition("=")[2].partition(":")[0].lstrip("@")
                                             not in ("default", "exchange", "empty", "workspace")],
                                        "--mcp-mount"),
     "an MCP server would keep what the agent gives it in a host folder, beyond the run"),
    (("paranoid",), lambda a, l: "--dangerously-skip-permissions" if a.dangerously_skip_permissions else None,
     "the agent would act without asking"),
    (("paranoid",), lambda a, l: ("--gui-vnc" if a.gui_vnc else "--gui") if a.gui else None,
     "a display serves programs the mode keeps out"),
    # The sandbox's browser (--browser) is a display and a program beside the agent, as --gui is in paranoid; in
    # high the agent driving it must not reach a folder of yours through its profile (downloads, files of pages).
    (("paranoid",), lambda a, l: f"--browser {a.browser}" if getattr(a, "browser", None) else None,
     "a browser with a display would run beside the agent, on its network"),
    # Cairn's board (--cairn) runs beside the agent and starts the session's agents as its workers on its own,
    # without their questions (Cairn's flags): in paranoid nothing acts without asking.
    (("paranoid",), lambda a, l: "--cairn" if getattr(a, "cairn", False) else None,
     "Cairn would start the session's agents as its workers on its own, without their approval questions"),
    # ARTEX (--artex) runs agents of its own beside the sandbox's, with shell commands, scanners and a browser,
    # without asking (its design): in paranoid nothing acts without asking.
    (("paranoid",), lambda a, l: "--artex" if getattr(a, "artex", False) else None,
     "ARTEX's own agents would run shell commands, scanners and a browser beside the agent without asking"),
    # Tor Browser (--browser torbrowser) passes the connection proxy by on purpose (its TLS must stay its own): in
    # high, as --no-inspect, what it sends would pass unchecked.
    (("high",), lambda a, l: "--browser torbrowser" if getattr(a, "browser", None) == "torbrowser" else None,
     "Tor Browser's connections pass the connection proxy by: neither inspected nor checked"),
    (STRICT, lambda a, l: f"--browser-profile {a.browser_profile}" if getattr(a, "browser", None) and
     getattr(a, "browser_control", None) in ("agent", "both") and getattr(a, "browser_profile", None) not in
     (None, "", "fresh", "session") else None,
     "the agent drives the browser and could write a folder of yours through its profile"),
    # (a server not defined yet is judged once it is: the start offers its add - one with network is refused in
    # high and paranoid then - and checks the mode again after it; journeys round 1: calculator, no network, was
    # refused here as "reaches the network")
    (("paranoid",), lambda a, l: _given([n for n in dict.fromkeys(a.mcp) if n in defined_servers(a, l)
                                         and mcp_has_network(defined_servers(a, l)[n], l)], "--mcp"),
     "the MCP server reaches the network past the agent's firewall and proxy"),
    # paranoid keeps nothing beyond the run: every start discards its HOME (as --no-keep; resolve_keep), so asking
    # to keep it, or for a session (kept by definition), widens the mode. high keeps HOMEs like the laxer modes.
    (("paranoid",), lambda a, l: "--keep" if getattr(a, "keep", None) is True else None,
     "a kept HOME outlives the run, and whatever the agent left in it reaches the next start"),
    (("paranoid",), lambda a, l: f"--state-dir {a.state_dir}" if getattr(a, "state_dir", None)
     and not (getattr(a, "mcp_socket_dir", None) or getattr(a, "tmux_socket_dir", None)) else None,
     "a HOME of your own outlives the run, and whatever the agent left in it reaches the next start"),
    (("paranoid",), lambda a, l: f"--session {a.session}" if getattr(a, "session", None) is not None else None,
     "a session keeps its HOME beyond the run"),
]


def limit_widening(a, name):
    """[(given, why)] of the limits above the mode's (a limit of none is above every one)."""
    found = []
    for key in ("memory", "swap", "cpus", "pids"):
        # (--swap: the swap alone, held to the mode's memory limit - as much as the memory, its default)
        ceiling = limit_ceiling(name, "memory" if key == "swap" else key)
        value = getattr(a, key, None)
        if ceiling is None or value is None:
            continue
        measure = _size if key in ("memory", "swap") else _number
        if str(value).strip().lower() == "none":
            found.append((f"--{key} none", f"the mode limits it to {ceiling}"))
        elif measure(value) is not None and measure(value) > measure(ceiling):
            found.append((f"--{key} {value}", f"the mode limits it to {ceiling}"))
    return found


def widening(l, a, name):
    """[(given, why)]: what in A widens the mode NAME."""
    found = [(given, why) for modes, test, why in RULES if name in modes for given in [test(a, l)] if given]
    return found + limit_widening(a, name)


def laxer(l, a, given, name, floor):
    """The strictest mode laxer than NAME (not below FLOOR) in which GIVEN is no widening, or None."""
    for candidate in reversed(NAMES[rank(floor or NAMES[0]):rank(name)]):
        if not any(item == given for item, _ in widening(l, a, candidate)):
            return candidate
    return None


def ask_allow_refusal(l, a, policy):
    """Why --ask allow is refused for the start A, or None: only where a floor chose a strict mode - the
    administrator's min_mode (high or paranoid), or a.mode_floor (the launcher's: a preset's mode, --mode-at-least).
    A strict mode the human chose is theirs, and so is answering its questions (the start warns)."""
    if getattr(a, "ask", None) != "allow" or a.mode not in STRICT:
        return None
    floor = policy.get("min_mode")
    if floor in STRICT:
        return (f"--ask allow would answer every question of the security mode {a.mode} unseen, and the "
                f"administrator's policy ({l.POLICY_FILE}) requires at least the mode {floor} (min_mode): its "
                "questions are put to you; start with --ask on")
    if getattr(a, "mode_floor", None):
        return (f"--ask allow would answer every question of the security mode {a.mode} unseen, and that mode is a "
                f"floor ({a.mode_floor}), not your choice: leave --ask allow out (its questions are put to you), or "
                f"choose the mode yourself with --mode (with --ask allow its questions are answered too)")
    return None


def given_options(given):
    """{long option: how often} of GIVEN, what widening() names ("--device /dev/kvm", "--ask=off", "--allow-pypi
    --allow-github"); {} for anything else."""
    found = {}
    for word in str(given).split():
        if word.startswith("--"):
            option = word.split("=", 1)[0]
            found[option] = found.get(option, 0) + 1
    return found


def widening_ways(l, a, given, why, name, other):
    """The ways on of a start A whose GIVEN widens the mode NAME (WHY), as fixes of its plan (fixes.py), one question:
    the start in the laxer mode OTHER - the human's choice, said with what it lets in -, or without GIVEN (where the
    start's own options give it; else where it is set). Before: "leave it out, or choose a laxer mode: --mode OTHER"
    to retype, in the app and the web too (dead-end round R02). [] where the launcher has no fixes (a test's)."""
    fixes, ways = getattr(l, "FIXES", None), getattr(l, "without_options_fix", None)
    if fixes is None or ways is None or getattr(a, "mcp_socket_dir", None):
        return []  # (an MCP server's own sandbox: its mode is its run's, no start of the human's to change)
    lacking = f"{given} widens the security mode {name}"
    choice = f"mode:{name}:{given}"
    found = [fixes.fix("option", f"mode-{other}", lacking, f"start in the security mode {other}",
                       options={"add": ["--mode", other], "remove": ["--mode"]}, choice=choice,
                       security=f"the mode {other} is laxer than {name}: {why}")]
    wanted = given_options(given)
    if wanted:
        found.append(ways(a, wanted, lacking, choice))
    return found


def check(l, a, policy):
    """Refuse the first option that widens the mode, naming the mode and the laxer one that would allow it; then
    record what the mode enforces beyond options: the approval scope, read-only workspaces and its ruleset."""
    name = a.mode
    refused = ask_allow_refusal(l, a, policy)
    if refused:
        raise ValueError(refused)
    for given, why in widening(l, a, name):
        floor = policy.get("min_mode")
        other = laxer(l, a, given, name, floor)
        team = getattr(a, "team_member", None)
        if team and given.startswith("--session ") and other:
            # (every member of a team is a session: "leave it out" is no way for it)
            raise ValueError(f"team {team}: every member of a team is a session, whose HOME is kept beyond the run, "
                             f"and the security mode {name} keeps nothing beyond it: a team works in {other} or a "
                             f"laxer mode - start the team, or this member, with --mode {other}")
        way = getattr(l, "MODE_WAY_OUT", None)  # (a running start's own way: sandbox-ai agents)
        if other and way is not None:
            hint = way(given, other)
        elif other and getattr(a, "mode_floor", None):
            hint = (f"leave it out, or choose a laxer mode yourself: --mode {other} (in place of {a.mode_floor}; or "
                    f"set \"mode\" in the project file or in {l.defaults_file()})")
        elif other:
            hint = (f"leave it out, or choose a laxer mode: --mode {other} (or set \"mode\" in the project file or in "
                    f"{l.defaults_file()})")
        else:
            hint = (f"the administrator's policy ({l.POLICY_FILE}) requires at least the mode {floor}, so it cannot be "
                    "used")
        message = f"{given} widens the security mode {name} ({a.mode_origin}): {why}; {hint}"
        fixes = widening_ways(l, a, given, why, name, other) if other and way is None else []
        raise l.FIXES.Missing(message, fixes) if fixes else ValueError(message)
    mode = MODES[name]
    scope = mode.get("approval_scope", "always")
    if SCOPES.index(scope) < SCOPES.index(getattr(a, "max_approval_scope", "always")):
        a.max_approval_scope = scope
    a.mode_other_workspaces_ro = bool(mode.get("other_workspaces_ro"))
    a.mode_canaries = mode.get("canaries")  # canary.categories() and canary.decisions() weigh it
    a.mode_packages = mode.get("packages")  # the package guard's decisions (packages.proxy_settings weighs it)
    a.mode_packages_base = mode.get("packages_base")  # and the mode's own defaults for them
    a.mode_secrets = mode.get("secrets")  # the secret guard's decisions (secret_guard.proxy_settings weighs it)
    a.mode_rules = ruleset(l, a, name)


def ruleset(l, a, name):
    """The mode's own ruleset (version 1, see Rulesets in docs/guide/approvals.md), or None. high asks before a write
    (POST, PUT, PATCH, DELETE) to a host other than the agent's provider; paranoid refuses every HTTP request but
    the provider's. Both escalate once the run is tainted (taint_settings)."""
    kind = MODES[name].get("rules")
    if not kind:
        return None
    provider = list(l.PROVIDERS.get(a.agent, []))
    rules = [{"id": "mode-provider", "host": provider, "decision": "allow", "priority": 10,
              "reason": f"security mode {name}: the agent's provider"}] if provider else []
    if kind == "ask-writes":
        rules.append({"id": "mode-writes", "host": "*", "methods": WRITE_METHODS, "decision": "ask",
                      "reason": f"security mode {name}: a write to a host other than the agent's provider"})
        # No devices in high and paranoid: also refused by the mode's options; the ruleset says so for devices
        # handed over during the run (sandbox-ai devices add).
        return {"version": 1, "description": f"security mode {name}", "defaults": {"devices": "deny"}, "http": rules,
                **taint_settings(name)}
    return {"version": 1, "description": f"security mode {name}", "defaults": {"http": "deny", "devices": "deny"},
            "http": rules, **taint_settings(name)}


# What `sandbox-ai net allow` can open during a run, as the start option it stands for, with a sample value.
RUNTIME_OPTIONS = (("--allow", "192.0.2.1"), ("--allow-host", "example.org"), ("--allow-domain", "example.org"),
                   ("--allow-shared-wildcard", "*.blob.core.windows.net"),
                   ("--allow-tcp", "192.0.2.1:443"), ("--allow-udp", "192.0.2.1:161"),
                   ("--dns", None), ("--allow-host-port", "3000"))


def runtime_record(l, a):
    """The mode of a run for run.json and the supervisor (config.json): {"name", "origin", "refuses",
    "approval_scope"}. REFUSES: the start options whose run-time counterparts (sandbox-ai net allow, presets
    included) the mode refuses, found by the same checks as at the start."""
    name = getattr(a, "mode", None) or DEFAULT
    options = [[option, value] if value else [option] for option, value in RUNTIME_OPTIONS] + \
        [[f"--allow-{p}"] for p in l.PRESETS]
    refuses = [option[0] for option in options
               if refusal(l, a.agent, ["--backend", a.backend, *option], name)] if name in STRICT else []
    floor = getattr(a, "mode_floor_record", None)  # a preset's mode, --mode-at-least: `sandbox-ai mode` keeps to it
    return {"name": name, "origin": getattr(a, "mode_origin", "default"), "refuses": refuses,
            "approval_scope": MODES[name].get("approval_scope", "always"),
            **({"floor": dict(floor)} if isinstance(floor, dict) and floor.get("mode") in NAMES else {})}


def switch_refusal(target, current, policy, policy_path, floor=None):
    """Why the running sandbox whose mode is CURRENT may not be given the mode TARGET, or None: below the
    administrator's min_mode (POLICY), or laxer than CURRENT and below the floor its start had (FLOOR: {"mode", "by"}
    - a preset's mode, --mode-at-least). Stricter is never refused."""
    least = policy.get("min_mode") if isinstance(policy, dict) else None
    if least in NAMES and rank(target) < rank(least):
        return (f"the security mode {target} is below the administrator's minimum, {least} ({policy_path}, "
                f"min_mode); choose {' or '.join(NAMES[rank(least):])}")
    if isinstance(floor, dict) and floor.get("mode") in NAMES and rank(target) < rank(floor["mode"]) and \
            rank(target) < rank(current):
        return (f"the security mode {target} is below the floor of this start, {floor['mode']} "
                f"({floor.get('by') or 'a floor'}): choose {' or '.join(NAMES[rank(floor['mode']):])}, or start "
                "anew without that floor")
    return None


def switch_argv(l, agent, options, name):
    """(options, dropped) for a start of AGENT with OPTIONS in the mode NAME: OPTIONS without what that mode refuses
    (widening: every value of such an option, and --mode itself), and what was left out as [(given, why)] - what a
    change of a running sandbox's mode takes away at once, and what its restart needs dropped (--drop-option)."""
    argv = [agent, *options]
    try:
        a = l.parse_args([agent, *defaults(name, explicit(l, argv)), *options])
        found = widening(l, a, name)
    except (SystemExit, ValueError, AttributeError):
        return list(options), []
    refused = {token for given, _ in found for token in given.split() if token.startswith("--")}
    refused = {l.canonical_options([token.partition("=")[0]])[0] for token in refused}
    kept, actions = [], l.option_actions()
    tokens = l.canonical_options([str(token) for token in options])
    index = 0
    while index < len(tokens):
        word = tokens[index]
        name_, equals, _ = word.partition("=")
        action = actions.get(name_) if word.startswith("-") else None
        count = 1
        if action is not None and not equals and action.nargs != 0:
            if action.nargs in (None, 1):
                count = 2
            else:  # a list of values: up to the next option
                while index + count < len(tokens) and not tokens[index + count].startswith("-"):
                    count += 1
        if name_ not in refused and name_ != "--mode":
            kept += tokens[index:index + count]
        index += count
    return kept, found


def runtime_refusal(record, options, run):
    """Why the mode RECORD (runtime_record, from run.json) refuses the run-time OPTIONS (start options) of the
    run RUN, or None."""
    mode = record if isinstance(record, dict) else {}
    refused = [option for option in options if option in (mode.get("refuses") or [])]
    if not refused:
        return None
    name = mode.get("name", "?")
    laxer = next((n for n in reversed(NAMES[:rank(name)]) if n not in STRICT), DEFAULT) if name in NAMES else DEFAULT
    return (f"{' '.join(refused)} widens the security mode {name} of {run} ({mode.get('origin', '?')}): a running "
            f"sandbox opens nothing its mode refuses; answer its questions instead (sandbox-ai approvals), make it "
            f"laxer while it runs (sandbox-ai mode {run} {laxer}, then this again), or start it again with a laxer "
            f"mode (--mode {laxer})")


def plan(a):
    """The mode in the dry-run plan: where it came from and what it set (open: what the policy held back of it)."""
    return {"name": a.mode, "origin": a.mode_origin, "options": a.mode_options,
            "approval_scope": getattr(a, "max_approval_scope", "always"),
            "other_workspaces_read_only": getattr(a, "mode_other_workspaces_ro", False),
            "rules": getattr(a, "mode_rules", None) is not None,
            **({"held": list(a.mode_held)} if getattr(a, "mode_held", None) else {})}


def open_addresses(a):
    """Whether the start A opens what only the mode open opens (its "addresses"): this host's loopback, names that
    follow into private, link-local and metadata addresses."""
    return MODES.get(getattr(a, "mode", None) or DEFAULT, {}).get("addresses") == "open"


# Options that weaken the sandbox or widen what it may do or see, by long name: a trust question (the app's, the
# web interface's) marks each of them in a project file before it is trusted. The short forms (-A, -x, -kp ...)
# are found through the launcher's own canonical_options (weakening_options), never by a copy of the aliases.
WEAKENING_OPTIONS = frozenset({
    # the network and the proxy
    "--egress-all-allow", "--allow", "--allow-net", "--allow-tcp", "--allow-udp", "--allow-host", "--allow-domain", "--allow-http",
    "--allow-host-port",
    "--allow-shared-wildcard", "--yes",  # a wildcard below a shared service, and the yes to its risk question
    "--allow-pypi",
    "--allow-github", "--allow-gitlab", "--allow-kernel-org", "--allow-duckduckgo", "--allow-npm", "--frontier",
    "--profile", "--dns", "--nameserver", "--network", "--ip", "--ip6", "--no-proxy", "--no-inspect", "--ask",
    "--pentest-all",  # every restriction of the connection proxy lifted
    "--local-config", "--llm", "--preset", "--preset-value", "--vpn-check",  # --vpn-check: a failing VPN used anyway
    "--vpn-bypass-host-ports", "--vpn-bypass-tcp",  # the host's ports, an address of your network past Tor
    # files, devices, displays and sound
    "--mount", "--copy", "--device", "--gpu", "--gui", "--gui-screen", "--gui-wayland", "--gui-vnc", "--audio",
    "--browser", "--browser-control", "--browser-profile",  # a browser beside the agent, which it may drive
    "--browser-tor-security",  # Tor Browser's security level (standard: lower than its default here)
    "--cairn", "--cairn-workers",  # Cairn beside the agent, running the session's agents without their questions
    "--artex",  # ARTEX beside the agent, its own agents acting without questions
    "--state-dir", "--kit", "--kit-dir", "--mcp", "--mcp-mount",  # --mcp-mount: a host folder an MCP server writes
    "--mcp-limits",  # an MCP server's limits raised (or none), as --memory raises the agent's
    "--mcp-env",  # --mcp-env: an MCP server's variable (ALLOW_PRIVATE_TARGETS=1 widens what it reaches) or secret
    "--mcp-service",  # --mcp-service: an MCP server reaches a port of a service of the start
    "--ssh-key",  # an MCP server that reaches a server of yours with a key of yours (sandbox-ai ssh-keys)
    # logins, secrets and identities
    "--dangerously-skip-permissions", "--env", "--secret-env", "--api-key", "--publish", "--git-token-env",
    "--git-token-file", "--git-token-secret", "--git-credentials", "--git-identity", "--git-logins", "--identity",
    "--auth-file", "--auth-from-session", "--import-codex-auth", "--copy-auth", "--with", "--helper",
    # what is noticed, checked and kept
    "--privacy-check", "--privacy-rules", "--canaries", "--no-canaries", "--keep", "--log-debug", "--log-dir",
    "--no-package-guard", "--allow-package",  # the package guard off, or a package past its questions
    "--no-dns-lists", "--dns-lists",  # the DNS blocklists off, or other ones than those you ticked
    "--telemetry", "--llm-param",  # --llm-param loop_guard=off: the loop guard off
    "--llm-traffic", "--llm-traffic-limit",  # what the LLM traffic log keeps of the conversations
    "--llm-via",  # --llm's server at a port of the host's loopback: a tunnel another machine made
    # what runs the sandbox, and its limits
    "--runtime", "--binary", "--image", "--image-variant", "--podman-url", "--backend", "--memory", "--swap", "--cpus",
    "--pids",
    "--tmp-size", "--nested-containers", "--service",  # --service: an image nobody reviewed, beside the agent
})
# Hermes', Qwen Code's, Goose's, OpenHands', nanobot's and Letta Code's features (hermes.py, qwen.py, goose.py,
# openhands.py, nanobot.py, letta.py, pi.py, omp.py) open their own hosts or start a part of theirs (and give Hermes, Goose and nanobot
# secrets).
WEAKENING_OPTIONS = WEAKENING_OPTIONS | {"--hermes-enable", "--qwen-enable", "--goose-enable",
                                         "--openhands-enable", "--nanobot-enable", "--letta-enable",
                                         "--opencode2-enable",
                                         "--pi-enable", "--omp-enable", "--vibe-enable", "--zcode-enable"}


def option_items(l, tokens):
    """[(long name, value or None)] of the start options TOKENS (as a project file or a command line has them, up to
    an optional --): every short form, bundle and -x=VALUE as the launcher reads it (l.canonical_options), a value
    taken where the launcher's parser takes one. A word that is no option is (None, word)."""
    tokens = [str(token) for token in tokens]
    try:
        tokens = l.canonical_options(tokens)
    except (ValueError, SystemExit):
        pass
    actions = l.option_actions()
    items, index = [], 0
    while index < len(tokens):
        word = tokens[index]
        index += 1
        if word == "--":
            break
        if not word.startswith("-") or word == "-":
            items.append((None, word))
            continue
        name, equals, value = word.partition("=")
        action = actions.get(name)
        if equals:
            items.append((name, value))
        elif action is not None and action.nargs != 0 and index < len(tokens) and \
                (action.nargs in (None, 1) or not tokens[index].startswith("-")):
            values = [tokens[index]]
            index += 1
            while action.nargs in ("*", "+") and index < len(tokens) and not tokens[index].startswith("-"):
                values.append(tokens[index])
                index += 1
            items.append((name, " ".join(values)))
        else:
            items.append((name, None))
    return items


def weakening_options(l, tokens):
    """[(long name, value or None)] of the options in TOKENS that weaken the sandbox (WEAKENING_OPTIONS; --decide only
    where it allows: ...=allow), however they are written (option_items)."""
    return [(name, value) for name, value in option_items(l, tokens)
            if name in WEAKENING_OPTIONS or (name == "--decide" and loosening_decision(l, value))
            or (name == "--pentest-profile" and loosening_profile(l, value))]


def loosening_profile(l, name):
    """Whether the pentest profile NAME (--pentest-profile) loosens what the run does by default: any of its decisions does
    (loosening_decision's reading), or it cannot be read - a profile that is not known here is held to loosen."""
    try:
        profile = l.load_pentest_profiles_module().find(str(name))["profile"]
        return any(l.RUNTIME.decide_lax(kind, value) for kind, value in profile["decide"].items())
    except (ValueError, AttributeError, TypeError, OSError):
        return True


def loosening_decision(l, value):
    """Whether the --decide VALUE (`KIND[@HOST]=SETTING`) loosens what the run does by default: an allow of any kind, and
    the settings the URL guard's kinds and the test actions loosen with (the administrator's forbid_decide holds the
    same back: runtime.decide_lax) - allow-oob, ask, report, all, `allow+except=...`; never a deny, a block, none."""
    key, _, setting = str(value).partition("=")
    setting = setting.strip()
    if setting.lower() == "allow":
        return True
    try:
        return bool(l.RUNTIME.decide_lax(l.RUNTIME.decide_split(key.strip())[0], setting))
    except (ValueError, AttributeError, TypeError):
        return False


CANARY_DEFAULT = ("credentials",)  # the canaries a project file is measured against without the human's own choice


def project_marks(l, document, defaults=None):
    """What in the project file DOCUMENT (.sandbox-ai.json) weakens the sandbox, for a trust question to mark: a list
    of {"key", "why"} (WHY: mode, canaries, keep, log_debug, rules, mcp_servers, workspaces, agent_args, option -
    with "option" and "value" -, workspace - with "value" and "read_only" -). DEFAULTS: {"mode", "canaries"} of the
    host the file is on (defaults.json there; {} or None: sandbox-ai's own); a laxer mode or fewer canaries than
    those weaken. Options are read as the launcher reads them (weakening_options), every workspace is named."""
    defaults = defaults if isinstance(defaults, dict) else {}
    marks = []
    default = defaults.get("mode") if defaults.get("mode") in NAMES else DEFAULT
    mode = document.get("mode")
    if isinstance(mode, str) and mode in NAMES and rank(mode) < rank(default):
        marks.append({"key": "mode", "why": "mode", "default": default})
    if "canaries" in document:
        canaries, wanted = document.get("canaries"), defaults.get("canaries", list(CANARY_DEFAULT))
        wanted = set(wanted) if isinstance(wanted, list) else set()
        chosen = set(canaries) if isinstance(canaries, list) else set()
        if canaries is False or not chosen or not wanted <= chosen:
            marks.append({"key": "canaries", "why": "canaries"})
    for key in ("keep", "log_debug"):
        if document.get(key) is True:
            marks.append({"key": key, "why": key})
    if document.get("rules") is not None:
        marks.append({"key": "rules", "why": "rules"})
    if document.get("mcp_servers"):
        marks.append({"key": "mcp_servers", "why": "mcp_servers"})
    options = document.get("options") if isinstance(document.get("options"), list) else []
    marks += [{"key": "options", "why": "option", "option": name, "value": value}
              for name, value in weakening_options(l, options)]
    workspaces = document.get("workspaces")
    if isinstance(workspaces, list) and workspaces:
        read_only = any(name == "--workspace-ro" for name, _ in option_items(l, options))
        marks.append({"key": "workspaces", "why": "workspaces"})
        marks += [{"key": "workspaces", "why": "workspace", "value": str(item), "read_only": read_only}
                  for item in workspaces]
    if isinstance(document.get("agent_args"), list) and document["agent_args"]:
        marks.append({"key": "agent_args", "why": "agent_args"})
    return marks
