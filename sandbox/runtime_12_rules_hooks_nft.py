# Part 12 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
# --- taint: untrusted content in the run ------------------------------------------------------------
#
# CaMeL's rule at sandbox-ai's layer: nothing here sees how data flows inside the model's context, so once
# untrusted content has entered a run (a response of a host, or the result of an MCP tool, that a ruleset
# marks untrusted), every later action may depend on it. Rules with "when": {"tainted": true} hold from then
# on (writes to hosts other than the agent's own provider, pushes, chosen MCP tools: ask). The taint lasts for
# the whole run, and only the human takes it back (sandbox-ai net untaint); a new run starts untainted.

class Taint:
    """The run's taint, held by the supervisor. MIRROR: a copy the proxy reads (in PROXY_RUN, which the agent
    cannot see); LOG: the file taint events are appended to (the run's connection log)."""

    def __init__(self, mirror=None, log=None, clock=time.time):
        self.mirror, self.log, self.clock = mirror, log, clock
        # The mirror is written on a change only: the proxy reads a missing one as untainted, and a file made at
        # start-up would be handed to the proxy's user with the rest of its directory.
        self.lock, self.state = threading.Lock(), {"tainted": False}

    def shown(self):
        with self.lock:
            return dict(self.state)

    def mark(self, source):
        """Untrusted content entered the run: SOURCE {"layer", "rule", "ruleset", "what"}. The first source and
        its time are kept, later ones counted. Returns the new state."""
        source = {key: printable_text(str(value), 300) for key, value in (source or {}).items()
                  if key in ("layer", "rule", "ruleset", "what") and value is not None}
        with self.lock:
            first = not self.state.get("tainted")
            if first:
                self.state = {"tainted": True, "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.clock())),
                              "source": source, "sources": 1}
            else:
                self.state["sources"] = self.state.get("sources", 1) + 1
            state = dict(self.state)
        if first:
            self.write()
            self.append({"event": "taint", "taint": state})
        return state

    def reset(self, by="the human (sandbox-ai net untaint)"):
        """Take the taint back; only the human does. Returns the state before."""
        with self.lock:
            before, self.state = self.state, {"tainted": False}
        if before.get("tainted"):
            self.write()
            self.append({"event": "untaint", "by": by, "was": before})
        return before

    def write(self):
        if self.mirror is not None:
            with contextlib.suppress(OSError):
                write_new(Path(self.mirror), json.dumps(self.shown()), 0o644)

    def append(self, record):
        if self.log is not None:
            # Under the connection log's lock, as the proxy writes it: its rotation (rotate_held_log) empties it under
            # that lock - a record appended without it between the last copy and the emptying was lost.
            with contextlib.suppress(OSError):
                append_record(self.log, (json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                                     **record}) + "\n").encode(), 0o600)

    @staticmethod
    def because(state):
        """Why a rule for tainted runs held: "untrusted content from WHAT (rule ID of RULESET) entered this run
        at TIME"."""
        source = state.get("source") or {}
        rule = f" (rule {source['rule']} of {source.get('ruleset', '?')})" if source.get("rule") else ""
        return f"untrusted content from {source.get('what', 'a source marked untrusted')}{rule} entered this run " \
               f"at {state.get('since', '?')}"


# --- rulesets --------------------------------------------------------------------------------------
#
# Allow, ask or deny per HTTP request (host, method, path, query, headers, JSON body) in the connection proxy
# and per MCP tool call (server, tool, arguments) in the MCP relay. Rulesets come from the administrator's
# policy, your own files (~/.config/sandbox-ai/rules.json, --rules, --allow-http) and the trusted project
# file. Each ruleset decides on its own and the strictest decision wins (deny over ask over allow), so no
# ruleset can widen what another one narrows, and none opens the firewall. Within a ruleset the first rule
# that matches decides, lowest priority number first, deny before ask before allow at equal priority.
#
# A condition is True, False or None: unknown, for what servers may read differently (a key given twice or
# in another case, a body that cannot be parsed, a method override header, a path that matches only when case
# is ignored). Allow rules need True; deny and ask rules take None as well, so that whatever cannot be judged
# is never allowed by a rule. A value that is missing fails a condition unless it says "optional": true.

RULE_DECISIONS = ("allow", "ask", "deny")  # in rising strictness
DECIDED = {"allow": "allowed", "ask": "held for a question", "deny": "denied"}
RULESET_KEYS = {"version", "description", "defaults", "http", "mcp", "devices", "canary", "tool", "untrusted",
                "mode", "packages", "secrets"}
# "mode": "audit": the ruleset decides nothing - what its rules would have decided is recorded beside the decision
# (the records' "audit": [{"would", "rule", "ruleset", "reason"}]; sandbox-ai rules audit sums them up), so that a
# ruleset can be tried before it holds. "enforce" (the default) decides as every ruleset does.
RULE_MODES = ("enforce", "audit")
RULE_SECTIONS = ("http", "mcp", "devices", "tool")
# "canary": what a read of a canary file and a canary token leaving do (canary.py), in rising strictness
CANARY_ON_READ = ("report", "ask", "pause", "stop")
CANARY_ON_SEND = ("report", "block", "pause", "stop")
HTTP_RULE_KEYS = {"id", "description", "host", "methods", "path", "query", "headers", "body", "decision",
                  "priority", "reason", "when"}
MCP_RULE_KEYS = {"id", "description", "server", "tool", "args", "decision", "priority", "reason", "when"}
DEVICE_RULE_KEYS = {"id", "description", "usb", "serial", "class", "subsystem", "node", "decision", "priority",
                    "reason"}
DEVICE_MATCHERS = ("usb", "serial", "class", "subsystem", "node")
RULE_USB = LazyRegex(r"[0-9a-f]{4}:(?:[0-9a-f]{4}|\*)")
RULE_SUBSYSTEM = LazyRegex(r"[a-z0-9_-]{1,32}")
RULE_SERIAL = LazyRegex(r"[!-~]{1,126}")
RULE_NODE = LazyRegex(r"/dev/[!-~]{1,1000}|cdi:[!-~]{1,200}")
# USB class codes (bDeviceClass, bInterfaceClass) by the names rules may use; two hex digits work as well.
USB_CLASSES = {"audio": "01", "cdc": "02", "hid": "03", "physical": "05", "image": "06", "printer": "07",
               "mass-storage": "08", "hub": "09", "cdc-data": "0a", "smart-card": "0b", "security": "0d",
               "video": "0e", "healthcare": "0f", "audio-video": "10", "billboard": "11", "diagnostic": "dc",
               "wireless": "e0", "misc": "ef", "application": "fe", "vendor": "ff"}
UNTRUSTED_KEYS = {"id", "description", "host", "path", "server", "agent", "tool"}
TOOL_RULE_KEYS = {"id", "description", "agent", "tool", "args", "decision", "priority", "reason", "when"}
# The agents a tool rule may name (every agent of the launcher; "*" for all). Rules for an agent without hooks never
# reach it: its start with such rules is refused (the launcher's check of each agent).
RULE_AGENT = LazyRegex(r"\*|claude|codex|opencode2?|hermes|dsh|qwen|goose|openhands|nanobot|letta|pi|omp|vibe")
RULE_AGENT_NAMES = "claude, codex, opencode, opencode2, hermes, dsh, qwen, goose, openhands, nanobot, letta, pi, omp, vibe, or *"
CONDITION_KEYS = {"type", "const", "enum", "pattern", "glob", "path_glob", "minLength", "maxLength", "minimum",
                  "maximum", "items", "properties", "required", "additionalProperties", "not", "anyOf", "allOf",
                  "optional"}
JSON_TYPES = ("string", "number", "integer", "boolean", "object", "array", "null")
RULE_ID = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
RULE_HOST = LazyRegex(r"\*|(?:\*\.)?(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)*[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?")
RULE_SERVER = LazyRegex(r"\*|[A-Za-z0-9_-]{1,32}")
RULE_TOOL = LazyRegex(r"[A-Za-z0-9_.:/*-]{1,128}")
TOOL_NAME = LazyRegex(r"[A-Za-z0-9_.:/-]{1,128}")  # what MCP servers name tools (spec: A-Z a-z 0-9 _ - .)
RULE_LIMIT = 2000             # rules in one ruleset
PATTERN_INPUT_LIMIT = 100000  # characters a pattern is tried on: a longer value is unknown
RULE_BODY_LIMIT = 1 << 20     # request body read for body conditions: a larger one is unknown
# Headers that some frameworks run as the method or the path instead of the request line's.
METHOD_OVERRIDES = ("x-http-method-override", "x-http-method", "x-method-override")
PATH_OVERRIDES = ("x-original-url", "x-rewrite-url")


class RuleError(ValueError):
    """A ruleset that cannot be used; the message names the ruleset, the rule and the key."""


class Unknown:
    """MISSING (not there) and AMBIGUOUS (there, but not one value that every server reads alike)."""

    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return self.name


MISSING, AMBIGUOUS = Unknown("MISSING"), Unknown("AMBIGUOUS")


class Ruleset:
    """The rulesets of a run, in order (the administrator's first), compiled for the proxy and the MCP relay."""

    def __init__(self, sources=(), pinned=None, providers=()):
        """SOURCES: [{"name", "version": 1, ...}], each checked again here (it comes from the launcher, but a
        rule that does not compile must stop the proxy, not pass). PINNED: {host: [addresses]} of the run, so
        that the rules of a host also hold for a request to its bare address."""
        self.sources = []
        for source in sources:
            name = str(source.get("name") or "rules")
            checked = self.validated({key: value for key, value in source.items() if key != "name"}, name)
            for section in RULE_SECTIONS:
                # sorted() is stable: file order decides among rules of equal priority and decision.
                checked[section] = sorted(checked[section], key=lambda rule: (
                    rule["priority"], -RULE_DECISIONS.index(rule["decision"])))
            self.sources.append({"name": name, **checked})
        # The agent's own provider (its model API): never a source of untrusted content, never held by a rule
        # for tainted runs. Known by its verified name only, never by a Host header the agent sends.
        self.providers = [self.name(host) for host in providers]
        self.pinned = {}
        for host, addresses in (pinned or {}).items():
            with contextlib.suppress(ValueError, TypeError):
                self.pinned[self.name(host)] = {str(ipaddress.ip_address(str(a))) for a in addresses}
        for source in self.sources:
            for rule in source["http"] + self.http_sources(source):
                rule["addresses"] = set() if "*" in rule["host"] else {
                    address for host, values in self.pinned.items() if self.host(rule["host"], [host])
                    for address in values}
        # Each HTTP rule's host patterns as applies() compares them (host(), in C): "*", the names, the suffixes of
        # the wildcards. Every request is held against every rule; a reload makes a new Ruleset, and with it these.
        self.matchers = {id(rule): ("*" in rule["host"], frozenset(rule["host"]),
                                    tuple(pattern[1:] for pattern in rule["host"] if pattern.startswith("*.")))
                         for source in self.sources for rule in source["http"]}
        # And per source, which of its HTTP rules (their places) a name or an address can bring in (http_rules): a
        # request meets the rules of its own hosts, not every rule of a ruleset of 2000 (each was held against it,
        # 0.5 ms of every request).
        self.http_index = [self.index_http(source["http"]) for source in self.sources]

    @staticmethod
    def index_http(rules):
        """{"every", "names", "suffixes", "addresses"} of RULES (their places in it): the rules for every host ("*"),
        those for a NAME, those for names ending in a SUFFIX (*.example: ".example"), those for a pinned address."""
        every, names, suffixes, addresses = [], {}, {}, {}
        for place, rule in enumerate(rules):
            if "*" in rule["host"]:
                every.append(place)
            for pattern in rule["host"]:
                names.setdefault(pattern, []).append(place)
                if pattern.startswith("*."):
                    suffixes.setdefault(pattern[1:], []).append(place)
            for address in rule["addresses"]:
                addresses.setdefault(address, []).append(place)
        return {"every": every, "names": names, "suffixes": suffixes, "addresses": addresses}

    def http_rules(self, number, facts):
        """The HTTP rules of source NUMBER that apply to the request FACTS (applies), in their order: looked up by the
        request's names and address instead of compared one by one. A name ends in a suffix exactly where the
        suffix is the name from one of its dots on."""
        index, names, places = self.http_index[number], facts["names"], set()
        if names:
            places.update(index["every"])
            for name in names:
                places.update(index["names"].get(name, ()))
                if index["suffixes"]:
                    dot = name.find(".")
                    while dot >= 0:
                        places.update(index["suffixes"].get(name[dot:], ()))
                        dot = name.find(".", dot + 1)
        if facts["address"] is not None:
            places.update(index["addresses"].get(facts["address"], ()))
        rules = self.sources[number]["http"]
        return [rules[place] for place in sorted(places)]

    # -- checking a ruleset --

    @classmethod
    def validated(cls, document, name):
        """DOCUMENT (a ruleset, version 1) checked and in its normal form; RuleError names NAME and the rule."""
        def fail(message):
            raise RuleError(f"{name}: {message}")
        if not isinstance(document, dict):
            fail('a ruleset is a JSON object with "version": 1')
        unknown = sorted(set(document) - RULESET_KEYS)
        if unknown:
            fail(f"unknown key {unknown[0]!r} (a ruleset has {', '.join(sorted(RULESET_KEYS))})")
        if document.get("version") != 1 or isinstance(document.get("version"), bool):
            fail('"version": 1 is required')
        if not isinstance(document.get("description", ""), str):
            fail('"description" is text')
        defaults = document.get("defaults", {})
        if not isinstance(defaults, dict) or set(defaults) - set(RULE_SECTIONS) or \
                any(value not in RULE_DECISIONS for value in defaults.values()):
            fail('"defaults" takes "http", "mcp", "devices" and "tool", each "allow", "ask" or "deny"')
        result = {"version": 1, "defaults": {key: defaults.get(key, "allow") for key in RULE_SECTIONS},
                  "http": [], "mcp": [], "devices": [], "tool": [], "untrusted": []}
        mode = document.get("mode", "enforce")
        if mode not in RULE_MODES:
            fail('"mode" is "enforce" (the default) or "audit" (decide nothing, record what the rules would decide)')
        if mode == "audit":
            if document.get("untrusted") or "canary" in document:
                fail('an audit ruleset ("mode": "audit") only records what its rules would decide: "untrusted" and '
                     '"canary" act on the run - take them out, or let the ruleset enforce')
            result["mode"] = "audit"
        if "canary" in document:
            canary = document["canary"]
            if not isinstance(canary, dict) or not canary or set(canary) - {"on_read", "on_send"} or \
                    canary.get("on_read", "report") not in CANARY_ON_READ or \
                    canary.get("on_send", "block") not in CANARY_ON_SEND:
                fail(f'"canary" takes "on_read" ({", ".join(CANARY_ON_READ)}) and "on_send" '
                     f'({", ".join(CANARY_ON_SEND)})')
            result["canary"] = dict(canary)
        if "packages" in document:  # the package guard's decisions (package_settings); an audit ruleset's: recorded
            try:
                result["packages"] = package_settings(document["packages"])
            except ValueError as exc:
                fail(str(exc))
        if "secrets" in document:  # the secret guard's decisions (secret_settings)
            if mode == "audit":
                fail('an audit ruleset ("mode": "audit") only records what its rules would decide: "secrets" acts on '
                     'the run - take it out, or let the ruleset enforce (its default, report, holds nothing)')
            try:
                result["secrets"] = secret_settings(document["secrets"])
            except ValueError as exc:
                fail(str(exc))
        seen = set()
        untrusted = document.get("untrusted", [])
        if not isinstance(untrusted, list) or len(untrusted) > RULE_LIMIT:
            fail(f'"untrusted" is a list of up to {RULE_LIMIT} sources')
        for index, source in enumerate(untrusted, 1):
            ident = source.get("id") if isinstance(source, dict) else None
            where = f"untrusted source {index}" + (f" ({ident})" if isinstance(ident, str) and
                                                   RULE_ID.fullmatch(ident) else "")
            try:
                checked = cls.untrusted_source(source)
            except RuleError as exc:
                fail(f"{where}: {exc}")
            if checked["id"] in seen:
                fail(f"{where}: the id {checked['id']} is used twice")
            seen.add(checked["id"])
            result["untrusted"].append(checked)
        for section, check in (("http", cls.http_rule), ("mcp", cls.mcp_rule), ("devices", cls.device_rule),
                               ("tool", cls.tool_rule)):
            rules = document.get(section, [])
            if not isinstance(rules, list):
                fail(f'"{section}" is a list of rules')
            if len(rules) > RULE_LIMIT:
                fail(f'"{section}" has more than {RULE_LIMIT} rules')
            for index, rule in enumerate(rules, 1):
                ident = rule.get("id") if isinstance(rule, dict) else None
                kind = "device" if section == "devices" else section
                where = f"{kind} rule {index}" + (f" ({ident})" if isinstance(ident, str) and
                                                  RULE_ID.fullmatch(ident) else "")
                try:
                    checked = check(rule)
                except RuleError as exc:
                    fail(f"{where}: {exc}")
                if checked["id"] in seen:
                    fail(f"{where}: the id {checked['id']} is used twice")
                seen.add(checked["id"])
                result[section].append(checked)
        return result

    @staticmethod
    def rule(rule, keys):
        """What every rule has: id, decision, priority, reason."""
        if not isinstance(rule, dict):
            raise RuleError("a rule is a JSON object")
        unknown = sorted(set(rule) - keys)
        if unknown:
            raise RuleError(f"unknown key {unknown[0]!r} (a rule has {', '.join(sorted(keys))})")
        ident = rule.get("id")
        if not isinstance(ident, str) or not RULE_ID.fullmatch(ident):
            raise RuleError('"id" is required: up to 64 letters, digits, ".", "_", ":" or "-", starting with a '
                            'letter or digit')
        if rule.get("decision") not in RULE_DECISIONS:
            raise RuleError('"decision" is required: "allow", "ask" or "deny"')
        priority = rule.get("priority", 100)
        if isinstance(priority, bool) or not isinstance(priority, int) or not 0 <= priority <= 1000000:
            raise RuleError('"priority" is a whole number from 0 to 1000000 (default 100; lower comes first)')
        reason = rule.get("reason")
        if reason is not None and (not isinstance(reason, str) or not reason or len(reason) > 500
                                   or not reason.isprintable()):
            raise RuleError('"reason" is one line of at most 500 characters')
        if not isinstance(rule.get("description", ""), str):
            raise RuleError('"description" is text')
        when = rule.get("when")
        if when is not None and when != {"tainted": True}:
            raise RuleError('"when" takes only {"tainted": true}: the rule holds once untrusted content entered '
                            'the run')
        return {"id": ident, "decision": rule["decision"], "priority": priority, **({"reason": reason} if reason else {}),
                **({"when": {"tainted": True}} if when else {})}

    @classmethod
    def untrusted_source(cls, source):
        """A source of untrusted content: responses of hosts ("host", "path"), results of MCP tools ("server",
        "tool") or of the agent's own tools ("agent", "tool": seen by its hooks). The agent's own provider is never
        one."""
        if not isinstance(source, dict):
            raise RuleError("a source is a JSON object")
        unknown = sorted(set(source) - UNTRUSTED_KEYS)
        if unknown:
            raise RuleError(f"unknown key {unknown[0]!r} (a source has {', '.join(sorted(UNTRUSTED_KEYS))})")
        ident = source.get("id")
        if not isinstance(ident, str) or not RULE_ID.fullmatch(ident):
            raise RuleError('"id" is required: up to 64 letters, digits, ".", "_", ":" or "-", starting with a '
                            'letter or digit')
        if ("host" in source) == ("tool" in source):
            raise RuleError('a source names either "host" (responses of hosts) or "tool" (results of MCP tools, '
                            'or with "agent" of the agent\'s own tools)')
        if "agent" in source:
            if "server" in source or "path" in source:
                raise RuleError('"agent" names the agent\'s own tools: not with "server" or "path"')
            rule = cls.tool_rule({"id": ident, "agent": source["agent"], "tool": source["tool"], "decision": "deny"})
            return {"id": ident, "agent": rule["agent"], "tool": rule["tool"]}
        if "host" in source:
            if "server" in source:
                raise RuleError('"server" belongs to a source with "tool"')
            rule = cls.http_rule({"id": ident, "host": source["host"], "path": source.get("path"), "decision": "deny"})
            return {"id": ident, "host": rule["host"], "path": rule["path"]}
        if "path" in source:
            raise RuleError('"path" belongs to a source with "host"')
        rule = cls.mcp_rule({"id": ident, "server": source.get("server"), "tool": source["tool"], "decision": "deny"})
        return {"id": ident, "server": rule["server"], "tool": rule["tool"]}

    @staticmethod
    def strings(value, key, pattern, what, default=None):
        """VALUE (a string or a list of up to 100) as a list, each matching PATTERN (WHAT says what that is)."""
        if value is None and default is not None:
            value = default
        values = [value] if isinstance(value, str) else value
        if not isinstance(values, list) or not values or len(values) > 100:
            raise RuleError(f'"{key}" is {what}, or a list of up to 100')
        for item in values:
            if not isinstance(item, str) or not pattern.fullmatch(item):
                raise RuleError(f'"{key}" {item!r}: not {what}')
        return list(dict.fromkeys(values))

    @classmethod
    def http_rule(cls, rule):
        checked = cls.rule(rule, HTTP_RULE_KEYS)
        if "host" not in rule:
            raise RuleError('"host" is required: a name, *.DOMAIN, an address, or * for every host')
        hosts = []
        what = "a host name, *.DOMAIN, an address, or * for every host"
        for value in cls.strings(rule["host"], "host", re.compile(r"[!-~]{1,253}"), what):
            host = cls.name(value)
            if not RULE_HOST.fullmatch(host) and not cls.is_address(host):
                raise RuleError(f'"host" {value!r}: not {what}')
            hosts.append(host)
        methods = [m.upper() for m in cls.strings(rule.get("methods"), "methods", re.compile(r"\*|[A-Za-z]{1,20}"),
                                                  "a method such as GET, or *", "*")]
        paths = []
        for value in cls.strings(rule.get("path"), "path", re.compile(r"/[!-~]{0,1000}"),
                                 "a path pattern starting with / (printable ASCII)", "/**"):
            if "?" in value or "#" in value:
                raise RuleError(f'"path" {value!r}: a path has no query (use "query") and no fragment')
            # As the requests are compared: decoded, dot segments and repeated slashes resolved, no trailing /.
            paths.append(normal_path(value) or "/")
        checked.update(host=hosts, methods=["*"] if "*" in methods else list(dict.fromkeys(methods)),
                       path=list(dict.fromkeys(paths)))
        if "query" in rule:
            checked["query"] = cls.conditions(rule["query"], "query")
        if "headers" in rule:
            checked["headers"] = cls.conditions(rule["headers"], "headers", lower=True)
            if any(not re.fullmatch(r"[!#$%&'*+.^_`|~0-9a-z-]{1,100}", name) for name in checked["headers"]):
                raise RuleError('"headers": header names are tokens such as content-type')
        if "body" in rule:
            checked["body"] = cls.condition(rule["body"], "body")
        return checked

    @classmethod
    def mcp_rule(cls, rule):
        checked = cls.rule(rule, MCP_RULE_KEYS)
        if "tool" not in rule:
            raise RuleError('"tool" is required: a tool name, a pattern with *, or a list of them')
        checked.update(server=cls.strings(rule.get("server"), "server", RULE_SERVER, "an MCP server name, or *", "*"),
                       tool=cls.strings(rule["tool"], "tool", RULE_TOOL,
                                        "a tool name (A-Z a-z 0-9 _ - . : /, * as a wildcard)"))
        if "args" in rule:
            checked["args"] = cls.conditions(rule["args"], "args")
        return checked

    @classmethod
    def device_rule(cls, rule):
        """A device rule: what it matches (USB vendor:product, serial, USB class, kernel subsystem, node path), all
        of the given ones at once; each a value or a list of up to 100, any of which may match."""
        checked = cls.rule(rule, DEVICE_RULE_KEYS)
        if not any(key in rule for key in DEVICE_MATCHERS):
            raise RuleError('a device rule needs "usb", "serial", "class", "subsystem" or "node" (for every device: '
                            '"defaults": {"devices": ...})')
        if "usb" in rule:
            value = rule["usb"]
            lowered = value.lower() if isinstance(value, str) else \
                [v.lower() if isinstance(v, str) else v for v in value] if isinstance(value, list) else value
            checked["usb"] = cls.strings(lowered, "usb", RULE_USB, "VENDOR:PRODUCT in hex (2e8a:000a), or VENDOR:*")
        if "serial" in rule:
            checked["serial"] = cls.strings(rule["serial"], "serial", RULE_SERIAL,
                                            "a serial number or a pattern with * (printable ASCII, no spaces)")
        if "class" in rule:
            names = cls.strings(rule["class"], "class", re.compile(r"[0-9A-Fa-f]{2}|[a-z-]{2,20}"),
                                "a USB class (" + ", ".join(USB_CLASSES) + ") or two hex digits")
            for name in names:
                if not re.fullmatch(r"[0-9A-Fa-f]{2}", name) and name not in USB_CLASSES:
                    raise RuleError(f'"class" {name!r}: not a USB class (' + ", ".join(USB_CLASSES) + ")")
            checked["class"] = list(dict.fromkeys(USB_CLASSES.get(name, name.lower()) for name in names))
        if "subsystem" in rule:
            checked["subsystem"] = cls.strings(rule["subsystem"], "subsystem", RULE_SUBSYSTEM,
                                               "a kernel subsystem such as tty, usb, video4linux, sound or drm")
        if "node" in rule:
            nodes = cls.strings(rule["node"], "node", RULE_NODE, "a device path pattern under /dev (* within a "
                                "segment, ** across), or cdi:NAME")
            for node in nodes:
                if node.startswith("/dev/") and (posixpath.normpath(node) != node or "//" in node):
                    raise RuleError(f'"node" {node!r}: a path without . or .. segments and repeated slashes')
            checked["node"] = nodes
        return checked

    @classmethod
    def tool_rule(cls, rule):
        """A rule for the agent's own tools (through its hooks): agent, tool, args."""
        checked = cls.rule(rule, TOOL_RULE_KEYS)
        if "tool" not in rule:
            raise RuleError('"tool" is required: a tool name such as Bash, Read or WebFetch, a pattern with *, or a '
                            'list of them')
        checked.update(agent=cls.strings(rule.get("agent"), "agent", RULE_AGENT, RULE_AGENT_NAMES, "*"),
                       tool=cls.strings(rule["tool"], "tool", RULE_TOOL,
                                        "a tool name (A-Z a-z 0-9 _ - . : /, * as a wildcard)"))
        if "args" in rule:
            checked["args"] = cls.conditions(rule["args"], "args")
        return checked

    @classmethod
    def conditions(cls, spec, where, depth=0, lower=False):
        """{NAME: condition} of arguments, query parameters, headers or properties."""
        if not isinstance(spec, dict) or len(spec) > 200:
            raise RuleError(f'"{where}" is an object of NAME: condition (at most 200)')
        result = {}
        for name, condition in spec.items():
            if not name or len(name) > 200:
                raise RuleError(f'"{where}": names have 1 to 200 characters')
            result[name.lower() if lower else name] = cls.condition(condition, f"{where}.{name}", depth)
        return result

    @classmethod
    def condition(cls, spec, where, depth=0):
        """A condition (a subset of JSON Schema, see the README) checked and in its normal form."""
        if not isinstance(spec, dict):
            raise RuleError(f'"{where}": a condition is a JSON object such as {{"pattern": "..."}}')
        if depth > 16:
            raise RuleError(f'"{where}": conditions nest at most 16 deep')
        unknown = sorted(set(spec) - CONDITION_KEYS)
        if unknown:
            raise RuleError(f'"{where}": unknown keyword {unknown[0]!r} (known: {", ".join(sorted(CONDITION_KEYS))})')
        result = {}
        for key, value in spec.items():
            here = f'"{where}.{key}"'
            number = isinstance(value, (int, float)) and not isinstance(value, bool)
            if key == "type":
                names = [value] if isinstance(value, str) else value
                if not isinstance(names, list) or not names or any(n not in JSON_TYPES for n in names):
                    raise RuleError(f"{here}: one of {', '.join(JSON_TYPES)} or a list of them")
                result[key] = list(names)
            elif key == "const":
                result[key] = value
            elif key == "enum":
                if not isinstance(value, list) or not value or len(value) > 1000:
                    raise RuleError(f"{here}: a list of 1 to 1000 values")
                result[key] = value
            elif key == "pattern":
                if not isinstance(value, str) or len(value) > 1000:
                    raise RuleError(f"{here}: a regular expression of at most 1000 characters")
                try:
                    re.compile(value)
                except re.error as exc:
                    raise RuleError(f"{here}: {exc}") from None
                result[key] = value
            elif key in ("glob", "path_glob"):
                values = [value] if isinstance(value, str) else value
                if not isinstance(values, list) or not values or len(values) > 100 or \
                        not all(isinstance(v, str) and 0 < len(v) <= 1000 for v in values):
                    raise RuleError(f"{here}: a pattern or a list of up to 100")
                if key == "path_glob" and not all(v.startswith("/") for v in values):
                    raise RuleError(f"{here}: absolute paths such as /work/src/**")
                result[key] = list(values)
            elif key in ("minLength", "maxLength"):
                if not number or not isinstance(value, int) or value < 0:
                    raise RuleError(f"{here}: a whole number of 0 or more")
                result[key] = value
            elif key in ("minimum", "maximum"):
                if not number or value != value:
                    raise RuleError(f"{here}: a number")
                result[key] = value
            elif key in ("items", "not"):
                result[key] = cls.condition(value, f"{where}.{key}", depth + 1)
            elif key in ("anyOf", "allOf"):
                if not isinstance(value, list) or not value or len(value) > 100:
                    raise RuleError(f"{here}: a list of 1 to 100 conditions")
                result[key] = [cls.condition(v, f"{where}.{key}", depth + 1) for v in value]
            elif key == "properties":
                result[key] = cls.conditions(value, f"{where}.properties", depth + 1)
            elif key == "required":
                if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                    raise RuleError(f"{here}: a list of names")
                result[key] = value
            elif key == "additionalProperties":
                if value is not False:
                    raise RuleError(f"{here}: only false (no other names than under properties)")
                result[key] = False
            elif key == "optional":
                if not isinstance(value, bool):
                    raise RuleError(f"{here}: true or false")
                result[key] = value
        return result

    # -- values --

    @staticmethod
    def parse_json(text):
        """(value, duplicated) of the JSON text TEXT: a key given twice holds AMBIGUOUS. ValueError for anything
        but exactly one JSON value, NaN and Infinity included (other parsers refuse them)."""
        duplicated = []

        def pairs(items):
            result = {}
            for key, value in items:
                if key in result:
                    duplicated.append(key)
                    value = AMBIGUOUS
                result[key] = value
            return result

        def constant(name):
            raise ValueError(f"{name} is not JSON")
        try:
            return json.loads(text, object_pairs_hook=pairs, parse_constant=constant), bool(duplicated)
        except RecursionError:
            raise ValueError("JSON nested too deeply") from None

    @staticmethod
    def member(value, name):
        """VALUE[NAME], MISSING, or AMBIGUOUS when NAME is given twice or also in another case (Go's
        encoding/json and ASP.NET read names regardless of case) or VALUE is no object."""
        if not isinstance(value, dict):
            return AMBIGUOUS
        folded = name.casefold()
        if any(isinstance(key, str) and key != name and key.casefold() == folded for key in value):
            return AMBIGUOUS
        return value.get(name, MISSING)

    @staticmethod
    def json_type(value):
        if value is None:
            return "null"
        if isinstance(value, bool):
            return "boolean"
        if isinstance(value, int):
            return "integer"
        if isinstance(value, float):
            return "integer" if value.is_integer() else "number"
        return {str: "string", list: "array", dict: "object"}.get(type(value))

    @classmethod
    def same(cls, value, expected):
        """VALUE equals the rule's EXPECTED as JSON (true is not 1); None where VALUE holds AMBIGUOUS."""
        if value is AMBIGUOUS:
            return None
        kind, wanted = cls.json_type(value), cls.json_type(expected)
        if kind in ("integer", "number") and wanted in ("integer", "number"):
            return value == expected
        if kind != wanted:
            return False
        if kind == "array":
            return len(value) == len(expected) and cls.all_of(cls.same(a, b) for a, b in zip(value, expected))
        if kind == "object":
            return set(value) == set(expected) and cls.all_of(cls.same(value[k], expected[k]) for k in value)
        return value == expected

    @staticmethod
    def all_of(outcomes):
        """Kleene AND: False if one is False, else None if one is None, else True."""
        result = True
        for outcome in outcomes:
            if outcome is False:
                return False
            if outcome is None:
                result = None
        return result

    @staticmethod
    def any_of(outcomes):
        """Kleene OR: True if one is True, else None if one is None, else False."""
        result = False
        for outcome in outcomes:
            if outcome is True:
                return True
            if outcome is None:
                result = None
        return result

    @staticmethod
    def every(outcomes):
        """For several readings of one request (methods, paths): True if all match, False if none, else None."""
        outcomes = list(outcomes)
        if all(outcome is True for outcome in outcomes):
            return True
        return False if all(outcome is False for outcome in outcomes) else None

    @classmethod
    def holds(cls, condition, value):
        """True, False or None (unknown): whether VALUE (MISSING, AMBIGUOUS or a JSON value) meets CONDITION."""
        if value is MISSING:
            return bool(condition.get("optional"))  # never a skipped condition: missing fails unless optional
        keys = [key for key in condition if key != "optional"]
        if value is AMBIGUOUS:
            return None if keys else True
        return cls.all_of(cls.keyword(key, condition[key], value, condition) for key in keys)

    @classmethod
    def keyword(cls, key, expected, value, condition):
        kind = cls.json_type(value)
        if key in ("type", "glob", "path_glob") and isinstance(expected, str):
            expected = [expected]  # the normal form has lists; a condition written by hand may not
        if key == "type":
            return kind in expected or (kind == "integer" and "number" in expected)
        if key == "const":
            return cls.same(value, expected)
        if key == "enum":
            return cls.any_of(cls.same(value, option) for option in expected)
        if key == "not":
            outcome = cls.holds(expected, value)
            return None if outcome is None else not outcome
        if key == "anyOf":
            return cls.any_of(cls.holds(option, value) for option in expected)
        if key == "allOf":
            return cls.all_of(cls.holds(option, value) for option in expected)
        # A keyword for another type than the value's is unknown, not passed: a list where a deny rule expects
        # a string must not slip by it, and must not meet an allow rule either.
        if key in ("pattern", "glob", "path_glob", "minLength", "maxLength"):
            if kind != "string":
                return None
            if key == "minLength":
                return len(value) >= expected
            if key == "maxLength":
                return len(value) <= expected
            if key == "glob":
                return any(cls.glob(pattern, value) for pattern in expected)
            if key == "path_glob":
                # Relative paths depend on the server's working directory, which no rule knows.
                if not value.startswith("/") or "\x00" in value:
                    return None
                path = posixpath.normpath(re.sub(r"/+", "/", value))
                return any(path_matches(pattern, path) for pattern in expected)
            if len(value) > PATTERN_INPUT_LIMIT:
                return None
            plain = re.fullmatch(expected, value) is not None
            if "\n" not in value:
                return plain
            # Whether "." takes a line break decides: unknown (fullmatch with and without re.S).
            return plain if plain == (re.fullmatch(expected, value, re.S) is not None) else None
        if key in ("minimum", "maximum"):
            if kind not in ("integer", "number"):
                return None
            return value >= expected if key == "minimum" else value <= expected
        if key == "items":
            return cls.all_of(cls.holds(expected, item) for item in value) if kind == "array" else None
        if kind != "object":
            return None
        if key == "properties":
            return cls.all_of(cls.holds(sub, cls.member(value, name)) for name, sub in expected.items())
        if key == "required":
            return cls.all_of(False if cls.member(value, name) is MISSING else None
                              if cls.member(value, name) is AMBIGUOUS else True for name in expected)
        allowed = set(condition.get("properties", {}))  # additionalProperties: false
        return all(name in allowed for name in value)

    @staticmethod
    def glob(pattern, value, ignore_case=False):
        """VALUE matches PATTERN, where * stands for any characters (/ and line breaks included)."""
        expression = "".join(".*" if part == "*" else re.escape(part) for part in re.split(r"(\*)", pattern))
        return re.fullmatch(expression, value, re.S | (re.I if ignore_case else 0)) is not None

    @classmethod
    def tool(cls, patterns, name):
        """Whether the tool NAME is one of PATTERNS; None where only the case differs."""
        if any(cls.glob(pattern, name) for pattern in patterns):
            return True
        return None if any(cls.glob(pattern, name, ignore_case=True) for pattern in patterns) else False

    @staticmethod
    def is_address(value):
        if isinstance(value, str) and not maybe_address(value):
            return False
        try:
            ipaddress.ip_address(value)
            return True
        except ValueError:
            return False

    @classmethod
    def name(cls, value):
        """A host name or address as rules compare it: lower case, no trailing dots, addresses in one form."""
        value = str(value).strip().lower().rstrip(".")
        bare = value[1:-1] if value.startswith("[") and value.endswith("]") else value
        return str(ipaddress.ip_address(bare)) if cls.is_address(bare) else value

    @staticmethod
    def host(patterns, names):
        return any(pattern == "*" or name == pattern or (pattern.startswith("*.") and name.endswith(pattern[1:]))
                   for pattern in patterns for name in names)

    # -- HTTP --

    @property
    def http_active(self):
        return any(source["http"] or source["defaults"]["http"] != "allow" or self.http_sources(source)
                   for source in self.sources)

    @staticmethod
    def http_sources(source):
        return [entry for entry in source.get("untrusted", []) if "host" in entry]

    def provider(self, facts):
        """The request FACTS go to the agent's own provider: the verified server name is one of its hosts and no
        other name is claimed (a Host header naming the provider at another server proves nothing)."""
        return not facts["literal"] and facts["claimed"] in (None, facts["server"]) and \
            self.host(self.providers, [facts["server"]])

    def untrusted_http(self, facts, any_path=False):
        """{"layer", "rule", "ruleset", "what"} of the first source that marks the response to the request FACTS
        untrusted, or None (never the agent's provider). ANY_PATH: what is not HTTP, or not opened, matches a
        source by its host alone (its content is unseen, so unknown)."""
        if self.provider(facts):
            return None
        for source in self.sources:
            for entry in self.http_sources(source):
                if (self.host(entry["host"], facts["names"]) or facts["address"] in entry["addresses"]) and (any_path or any(
                        path_matches(pattern, path, ignore_case=True) for pattern in entry["path"]
                        for path in facts["paths"])):
                    return {"layer": "proxy", "rule": entry["id"], "ruleset": source["name"],
                            "what": facts["claimed"] or facts["server"]}
        return None

    def untrusted_tool(self, server, tool):
        """The source that marks the results of TOOL on SERVER untrusted, or None (case variants count)."""
        for source in self.sources:
            for entry in source.get("untrusted", []):
                if "server" in entry and ("*" in entry["server"] or server in entry["server"]) and \
                        self.tool(entry["tool"], tool) is not False:
                    return {"layer": "mcp", "rule": entry["id"], "ruleset": source["name"],
                            "what": f"the MCP tool {tool} of {server}"}
        return None

    def untrusted_agent_tool(self, agent, tool):
        """The source that marks the results of the agent's own TOOL untrusted (seen by its hooks), or None."""
        for source in self.sources:
            for entry in source.get("untrusted", []):
                if "agent" in entry and ("*" in entry["agent"] or agent in entry["agent"]) and \
                        self.tool(entry["tool"], tool) is not False:
                    return {"layer": "hook", "rule": entry["id"], "ruleset": source["name"],
                            "what": f"the tool {tool} of {agent}"}
        return None

    def pins(self, address):
        """ADDRESS is pinned for a host that has HTTP rules: only HTTP the proxy can check may reach it (not for an
        audit ruleset's: it decides nothing)."""
        address = self.name(address)
        return any(address in rule["addresses"] for source in self.sources if source.get("mode") != "audit"
                   for rule in source["http"])

    @classmethod
    def request(cls, origin, method, target, headers, address=None):
        """What HTTP rules judge of a request: every name it could reach (the verified server name ORIGIN and
        the Host header), the destination ADDRESS, each method and path a server might run (override headers
        and _method included), the query and the headers."""
        literal = is_address_origin(origin)
        server = cls.name(origin.rsplit(":", 1)[0] if literal else origin)
        claimed = host_name(header(headers, "host"))
        claimed = cls.name(claimed) if claimed else None
        address = cls.name(address) if address else (server if literal else None)
        names = {name for name in (None if literal else server, claimed, address) if name}
        query = cls.query(target)
        fields = {}
        for name, value in headers:
            fields[name.lower()] = AMBIGUOUS if name.lower() in fields else value
        methods = [method.upper()] + [value.strip().upper() for name, value in headers
                                      if name.lower() in METHOD_OVERRIDES]
        override = cls.member(query, "_method")
        if override is not MISSING:
            methods.append(override.upper() if isinstance(override, str) else "\0")
        paths = [normal_path(target)] + [normal_path(value.strip()) for name, value in headers
                                         if name.lower() in PATH_OVERRIDES]
        paths = list(dict.fromkeys(reading for path in paths for reading in cls.readings(path)))
        ambiguous = ambiguous_path(target) or any(ambiguous_path(value.strip()) for name, value in headers
                                                  if name.lower() in PATH_OVERRIDES)
        return {"server": server, "claimed": claimed, "literal": literal, "names": names, "address": address,
                "methods": methods, "paths": paths, "query": query, "headers": fields, "body": AMBIGUOUS,
                "ambiguous": ambiguous}

    @staticmethod
    def readings(path):
        """PATH (normalised) and how lenient servers may also read it: cut at a control character (C code ends
        strings at NUL), and without dots and spaces at the end of a segment (IIS)."""
        cut = re.split(r"[\x00-\x1f\x7f]", path, maxsplit=1)[0]
        trimmed = normal_path("/".join(segment.rstrip(". ") for segment in path.split("/")))
        return list(dict.fromkeys([path, cut, trimmed]))

    @staticmethod
    def query(target):
        """The query of TARGET as {name: value}; AMBIGUOUS for a name given twice, and for the whole query when
        servers could split it differently (on ;) or decode it differently (not UTF-8)."""
        if "?" not in target:
            return {}
        raw = target.split("?", 1)[1]
        if ";" in raw:
            return AMBIGUOUS
        try:
            pairs = urllib.parse.parse_qsl(raw, keep_blank_values=True, errors="strict")
        except (UnicodeDecodeError, ValueError):
            return AMBIGUOUS
        result = {}
        for name, value in pairs:
            result[name] = AMBIGUOUS if name in result else value
        return result

    @classmethod
    def body(cls, data, headers):
        """A request body as body conditions see it: JSON whatever the declared type (some servers parse JSON
        regardless), else a form when declared as one; MISSING when empty, AMBIGUOUS when it cannot be read."""
        if not data:
            return MISSING
        encodings = [value.strip().lower() for name, value in headers if name.lower() == "content-encoding"]
        if encodings and encodings not in (["gzip"], ["x-gzip"], ["deflate"], ["identity"]):
            return AMBIGUOUS  # br, zstd, several layers: not read here, so not judged
        if encodings and encodings != ["identity"]:
            try:
                inflater = zlib.decompressobj(47)
                data = inflater.decompress(data, RULE_BODY_LIMIT + 1)
            except zlib.error:
                return AMBIGUOUS
            if len(data) > RULE_BODY_LIMIT or inflater.unconsumed_tail or not inflater.eof:
                return AMBIGUOUS
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            return AMBIGUOUS
        with contextlib.suppress(ValueError):
            return cls.parse_json(text)[0]
        types = [value.split(";")[0].strip().lower() for name, value in headers if name.lower() == "content-type"]
        if types == ["application/x-www-form-urlencoded"]:
            return cls.query("?" + text)
        return AMBIGUOUS

    def needs_body(self, facts):
        """An enforcing rule with a body condition may decide the request FACTS: the proxy reads the body first. Never
        for an audit ruleset's rule (it decides nothing: the request is not held back for it) - such a rule is
        matched without the body then, and its record says so (http: "body": "not read")."""
        return any("body" in rule and self.route(rule, facts, facts["methods"]) is not False
                   for number, source in enumerate(self.sources) if source.get("mode") != "audit"
                   for rule in self.http_rules(number, facts))

    def applies(self, rule, facts):
        names = facts["names"]
        matcher = self.matchers.get(id(rule)) if hasattr(self, "matchers") else None
        if matcher is None:  # a rule of no source of this Ruleset
            return self.host(rule["host"], names) or facts["address"] in rule["addresses"]
        every, exact, suffixes = matcher
        return bool(names) and (every or not exact.isdisjoint(names) or bool(suffixes) and any(
            name.endswith(suffixes) for name in names)) or facts["address"] in rule["addresses"]

    def route(self, rule, facts, methods):
        """Method and path of the request FACTS against RULE (True, False or None). A path that servers read
        differently (ambiguous_path) is never known to match an allow rule for some paths only: None."""
        if facts.get("ambiguous") and rule["decision"] == "allow" and \
                not all(pattern in ("/**", "**") for pattern in rule["path"]):
            return None if self.every("*" in rule["methods"] or method in rule["methods"] for method in methods) \
                is not False else False
        return self.all_of([
            self.every("*" in rule["methods"] or method in rule["methods"] for method in methods),
            self.every(self.any_of(True if path_matches(pattern, path) else None
                                   if path_matches(pattern, path, ignore_case=True) else False
                                   for pattern in rule["path"]) for path in facts["paths"])])

    def http_match(self, rule, facts, methods):
        if rule.get("when") and (not facts.get("taint") or self.provider(facts)):
            return False
        if not self.applies(rule, facts):
            return False
        outcomes = [self.route(rule, facts, methods)]
        for field in ("query", "headers"):
            if field in rule:
                outcomes.append(self.all_of(self.holds(condition, self.member(facts[field], name))
                                            for name, condition in rule[field].items()))
        if "body" in rule:
            outcomes.append(self.holds(rule["body"], facts["body"]))
        return self.all_of(outcomes)

    def content_rule(self, verdict):
        """Whether the rule of VERDICT (http's) judges what a request holds - its method, path, query, headers, body, the
        run's taint, a Host header that differs from the server name - rather than only which host it goes to: what
        --pentest-all lifts (a rule of the hosts alone is the run's scope, and stays)."""
        if verdict.get("rule") == "(host)":
            return True
        for source in self.sources:
            if source["name"] != verdict.get("ruleset"):
                continue
            for rule in source["http"]:
                if rule["id"] == verdict.get("rule"):
                    return rule["methods"] != ["*"] or rule["path"] != ["/**"] or \
                        any(rule.get(key) for key in ("query", "headers", "body", "when"))
        return False

    def http(self, facts):
        """{"decision", "rule", "ruleset", "reason"} for the request FACTS (see request); rule None when no
        ruleset has a say, "(unlisted)" or "(default)" when a ruleset decided without a rule."""
        methods = list(facts["methods"])
        if isinstance(facts["body"], dict):
            override = self.member(facts["body"], "_method")  # Rails, Laravel: a form field
            if override is not MISSING:
                methods.append(override.upper() if isinstance(override, str) else "\0")
        method, path = facts["methods"][0], facts["paths"][0] or "/"
        shown_host = facts["claimed"] or facts["server"]
        # The rules that apply to the request, in their order, once: a rule that does not apply matches nothing
        # (http_match), so only these are held against it.
        applied = [self.http_rules(number, facts) for number in range(len(self.sources))]
        applying = [source["name"] for source, rules in zip(self.sources, applied) if source.get("mode") != "audit"
                    and any("*" not in rule["host"] for rule in rules)]
        if applying and facts["claimed"] and not facts["literal"] and facts["claimed"] != facts["server"]:
            # Servers route by Host and one certificate covers many names: the rules of the name verified
            # and of the name claimed could differ, so neither is trusted.
            return {"decision": "deny", "rule": "(host)", "ruleset": applying[0],
                    "reason": f"the Host header {facts['claimed']} differs from the server name {facts['server']} "
                              f"({', '.join(applying)})"}
        best, audits = None, []
        # The agent's own model API (its provider by its verified name, its --llm endpoint): what a ruleset says of
        # every host ("*", its default) is not meant for it - the agent sends everything to its model, a question
        # for each answer would stop it. A rule naming the host still holds, and so does the administrator's policy.
        model = bool(facts.get("model_api")) or self.provider(facts)
        for source, rules in zip(self.sources, applied):
            verdict = None
            exempt = model and source["name"] != "policy"
            for rule in rules:
                if exempt and "*" in rule["host"]:
                    continue
                outcome = self.http_match(rule, facts, methods)
                if outcome or (outcome is None and rule["decision"] != "allow"):
                    verdict = {"decision": rule["decision"], "rule": rule["id"], "ruleset": source["name"],
                               "reason": rule.get("reason") or f"{method} {path} on {shown_host} is "
                               f"{DECIDED[rule['decision']]} "
                               f"by rule {rule['id']} ({source['name']})"}
                    if rule.get("when"):
                        verdict["reason"] += f": {Taint.because(facts['taint'])}"
                        verdict["taint"] = facts["taint"]
                    if "body" in rule and not facts.get("body_read") and source.get("mode") == "audit":
                        verdict["body"] = "not read"  # (no enforcing rule needed it: matched without it)
                    break
            else:
                if any(rule["decision"] == "allow" and "*" not in rule["host"] for rule in rules):
                    verdict = {"decision": "deny", "rule": "(unlisted)", "ruleset": source["name"],
                               "reason": f"{method} {path} is not among the requests allowed for {shown_host} "
                                         f"({source['name']})"}
                elif source["defaults"]["http"] != "allow" and not exempt:
                    verdict = {"decision": source["defaults"]["http"], "rule": "(default)", "ruleset": source["name"],
                               "reason": f"{method} {path} on {shown_host}: no rule of {source['name']} allows it "
                                         f"(its default is {source['defaults']['http']})"}
            best = self.merged(best, verdict, source, audits)
        return self.concluded(best, audits)

    # -- MCP --

    @property
    def mcp_active(self):
        return any(source["mcp"] or source["defaults"]["mcp"] != "allow" for source in self.sources)

    def mcp_asks(self):
        """Some rule or default of this ruleset may ask about a tool call (an audit ruleset never does)."""
        return any(source["defaults"]["mcp"] == "ask" or any(r["decision"] == "ask" for r in source["mcp"])
                   for source in self.sources if source.get("mode") != "audit")

    @staticmethod
    def merged(best, verdict, source, audits):
        """BEST with SOURCE's VERDICT taken in: the stricter decision wins. An audit ruleset decides nothing: what
        it would have decided (other than allow) goes to AUDITS."""
        if not verdict:
            return best
        if source.get("mode") == "audit":
            if verdict["decision"] != "allow":
                audits.append({"would": verdict["decision"], "rule": verdict["rule"], "ruleset": verdict["ruleset"],
                               **({"body": verdict["body"]} if verdict.get("body") else {}),
                               "reason": str(verdict.get("reason") or "")[:300]})
            return best
        if best is None or RULE_DECISIONS.index(verdict["decision"]) > RULE_DECISIONS.index(best["decision"]):
            return verdict
        return best

    @staticmethod
    def concluded(best, audits):
        """The decision (allow when no ruleset has a say), with "audit": what audit rulesets would have decided."""
        result = best or {"decision": "allow", "rule": None, "ruleset": None, "reason": None}
        return {**result, "audit": audits} if audits else result

    @staticmethod
    def audited(verdict):
        """{"audit": [...]} of VERDICT for a record, or {}."""
        return {"audit": verdict["audit"]} if verdict.get("audit") else {}

    @staticmethod
    def for_server(source, server, section="mcp"):
        key = "agent" if section == "tool" else "server"
        return [rule for rule in source[section] if "*" in rule[key] or server in rule[key]]

    # -- the agent's own tools (its hooks) --

    @property
    def tool_active(self):
        """Some rule or default holds for the agent's own tools, or one of them is a source of untrusted content."""
        return any(source["tool"] or source["defaults"]["tool"] != "allow" or
                   any("agent" in entry for entry in source.get("untrusted", [])) for source in self.sources)

    def agent_tool(self, agent, tool, arguments, taint=None):
        """{"decision", "rule", "ruleset", "reason"} for AGENT's call of its own TOOL with ARGUMENTS: as mcp()."""
        return self.mcp(agent, tool, arguments, taint, section="tool")

    def mcp(self, server, tool, arguments, taint=None, section="mcp"):
        """{"decision", "rule", "ruleset", "reason"} for a call of TOOL with ARGUMENTS (an object) on SERVER; TAINT:
        the run's taint state, for the rules that hold only in tainted runs. SECTION "tool": the agent's own
        tools, SERVER the agent."""
        best, audits = None, []
        tainted = bool(taint and taint.get("tainted"))
        for source in self.sources:
            verdict, rules = None, [rule for rule in self.for_server(source, server, section)
                                    if not rule.get("when") or tainted]
            for rule in rules:
                outcome = self.all_of([self.tool(rule["tool"], tool), *(self.argument(arguments, n, c)
                                                                        for n, c in rule.get("args", {}).items())])
                if outcome or (outcome is None and rule["decision"] != "allow"):
                    verdict = {"decision": rule["decision"], "rule": rule["id"], "ruleset": source["name"],
                               "reason": rule.get("reason") or f"the tool {tool} of {server} is "
                               f"{DECIDED[rule['decision']]} "
                               f"by rule {rule['id']} ({source['name']})"}
                    if rule.get("when"):
                        verdict["reason"] += f": {Taint.because(taint)}"
                        verdict["taint"] = taint
                    break
            else:
                # A tool with allow rules is listed: calls of it they do not match are refused (a case variant of
                # its name too), as a host with allow rules refuses the requests they do not match.
                if any(rule["decision"] == "allow" and self.tool(rule["tool"], tool) is not False for rule in rules):
                    verdict = {"decision": "deny", "rule": "(unlisted)", "ruleset": source["name"],
                               "reason": f"this call of {tool} is not among the calls of it allowed for {server} "
                                         f"({source['name']})"}
                elif source["defaults"][section] != "allow":
                    verdict = {"decision": source["defaults"][section], "rule": "(default)", "ruleset": source["name"],
                               "reason": f"no rule of {source['name']} allows the tool {tool} of {server} (its "
                                         f"default is {source['defaults'][section]})"}
            best = self.merged(best, verdict, source, audits)
        return self.concluded(best, audits)

    def mcp_request(self, server, method, params, taint=None, reason=None):
        """{"decision", "rule", "ruleset", "reason"} for what SERVER asks of the agent's side (METHOD:
        elicitation/create, sampling/createMessage, roots/list, files/upload ...; PARAMS its parameters, the "arguments"
        of a rule's conditions). Only rules whose tool pattern names such a method count - the pattern holds a "/"
        (elicitation/create, sampling/*): the human who allowed every tool of a server ("*") did not thereby let it send
        them to a web page or drive their model. A ruleset whose MCP default is deny denies; where no rule decides, the
        human is asked (REASON: what the server wants, said in the question)."""
        best, audits = None, []
        tainted = bool(taint and taint.get("tainted"))
        params = params if isinstance(params, dict) else {}
        for source in self.sources:
            verdict = None
            for rule in self.for_server(source, server):
                patterns = [pattern for pattern in rule["tool"] if "/" in pattern]
                if not patterns or (rule.get("when") and not tainted):
                    continue
                outcome = self.all_of([self.tool(patterns, method), *(self.argument(params, n, c)
                                                                      for n, c in rule.get("args", {}).items())])
                if outcome or (outcome is None and rule["decision"] != "allow"):
                    verdict = {"decision": rule["decision"], "rule": rule["id"], "ruleset": source["name"],
                               "reason": rule.get("reason") or f"{method} of the MCP server {server} is "
                               f"{DECIDED[rule['decision']]} by rule {rule['id']} ({source['name']})"}
                    if rule.get("when"):
                        verdict["reason"] += f": {Taint.because(taint)}"
                        verdict["taint"] = taint
                    break
            if verdict is None and source["defaults"]["mcp"] == "deny":
                verdict = {"decision": "deny", "rule": "(default)", "ruleset": source["name"],
                           "reason": f"no rule of {source['name']} allows {method} of {server} (its default is deny)"}
            best = self.merged(best, verdict, source, audits)
        if best is None:
            best = {"decision": "ask", "rule": "(server request)", "ruleset": "sandbox-ai",
                    "reason": reason or f"the MCP server {server} asks the agent's side: {method}"}
        return {**best, "audit": audits} if audits else best

    def untrusted_server(self, server):
        """The source that marks the results of some tool of SERVER untrusted, or None: a result that cannot be told
        to one tool (a task's the relay did not see made) counts as that tool's."""
        for source in self.sources:
            for entry in source.get("untrusted", []):
                if "server" in entry and ("*" in entry["server"] or server in entry["server"]):
                    return {"layer": "mcp", "rule": entry["id"], "ruleset": source["name"],
                            "what": f"a result of the MCP server {server} (a task's, of an unknown tool)"}
        return None

    ARGUMENT_VALUES = 5000  # values of a call "*" looks at; a call with more is unknown under it

    def argument(self, arguments, name, condition):
        """True, False or None: the call's ARGUMENTS against the CONDITION of argument NAME. NAME "*": some value of
        the arguments, at any depth (its strings; also every name of an object), holds it - a rule
        on a credential in whatever argument (builtin:mcp-no-credentials). A value that cannot be judged, or more
        than ARGUMENT_VALUES of them, is unknown."""
        if name != "*":
            return self.holds(condition, self.member(arguments, name))
        values, unknown, todo = [], False, [(arguments, 0)]
        while todo:
            value, depth = todo.pop()
            if depth > 32 or len(values) > self.ARGUMENT_VALUES:
                unknown = True
                break
            if isinstance(value, dict):
                for key, item in value.items():
                    values.append(str(key))
                    todo.append((item, depth + 1))
            elif isinstance(value, list):
                todo += [(item, depth + 1) for item in value]
            elif isinstance(value, str):
                values.append(value)
        results = [self.holds(condition, value) for value in values]
        if True in results:
            return True
        return None if unknown or None in results else False

    def hidden(self, server, tool):
        """True if every call of TOOL on SERVER is denied, whatever its arguments: tools/list leaves it out (never by
        an audit ruleset)."""
        for source in self.sources:
            if source.get("mode") == "audit":
                continue
            rules, verdict = self.for_server(source, server), None
            for rule in rules:
                if self.tool(rule["tool"], tool) is not True:
                    continue
                conditional = rule.get("args") or rule.get("when")
                if conditional and rule["decision"] == "deny":
                    continue  # denies some calls only
                verdict = "maybe" if conditional else rule["decision"]
                break
            if verdict is None:  # no allow rule names it either (that would have been "maybe")
                verdict = source["defaults"]["mcp"]
            if verdict == "deny":
                return True
        return False

    # -- devices --
    #
    # FACTS of a device node (see devices.identity): "node" (its path), "names" (the path given, the node and the
    # udev links to it), "subsystem", "usb" ("vvvv:pppp", or None when not on USB), "serial", "classes" (the USB
    # device's and its interfaces' class codes) and "unknown" (the fields that could not be read: a rule on one
    # of them is unknown, so allow rules do not match and deny and ask rules do). USB IDs, serials and the udev
    # links made from them are what the device reports about itself: an identification aid, not authentication.

    @property
    def devices_active(self):
        return any(source["devices"] or source["defaults"]["devices"] != "allow" for source in self.sources)

    @classmethod
    def device_field(cls, rule, key, facts):
        """True, False or None: the device FACTS against the rule's KEY."""
        unknown = set(facts.get("unknown") or ())
        if key == "node":
            names = [n for n in facts.get("names") or [facts.get("node")] if isinstance(n, str)]
            return any(path_matches(pattern, name) if pattern.startswith("/") else cls.glob(pattern, name)
                       for pattern in rule["node"] for name in names)
        if key in unknown or (key == "serial" and "usb" in unknown):
            return None
        if key == "usb":
            return isinstance(facts.get("usb"), str) and any(cls.glob(p, facts["usb"]) for p in rule["usb"])
        if key == "serial":
            return isinstance(facts.get("serial"), str) and any(cls.glob(p, facts["serial"]) for p in rule["serial"])
        if key == "class":
            return bool(set(rule["class"]) & set(facts.get("classes") or ()))
        return facts.get("subsystem") in rule["subsystem"]

    def device_match(self, rule, facts):
        return self.all_of(self.device_field(rule, key, facts) for key in DEVICE_MATCHERS if key in rule)

    @staticmethod
    def device_name(facts):
        usb = facts.get("usb")
        return f"{facts.get('node')}" + (f" (usb {usb})" if isinstance(usb, str) else "")

    def device(self, facts):
        """{"decision", "rule", "ruleset", "reason"} for the device FACTS; rule None when no ruleset has a say."""
        best, shown, audits = None, self.device_name(facts), []
        for source in self.sources:
            verdict = None
            for rule in source["devices"]:
                outcome = self.device_match(rule, facts)
                if outcome or (outcome is None and rule["decision"] != "allow"):
                    verdict = {"decision": rule["decision"], "rule": rule["id"], "ruleset": source["name"],
                               "reason": rule.get("reason") or f"the device {shown} is {DECIDED[rule['decision']]} "
                                                               f"by rule {rule['id']} ({source['name']})"}
                    break
            else:
                # A vendor:product with allow rules is listed: a device of it they do not match (another serial,
                # another class) is refused, as a tool with allow rules refuses the calls they do not match.
                if any(rule["decision"] == "allow" and "usb" in rule and self.device_field(rule, "usb", facts)
                       is not False for rule in source["devices"]):
                    verdict = {"decision": "deny", "rule": "(unlisted)", "ruleset": source["name"],
                               "reason": f"the USB IDs of the device {shown} cannot be read, and {source['name']} "
                                         "allows devices by their IDs" if "usb" in (facts.get("unknown") or ())
                               else f"the device {shown} is not among the devices of its vendor and product "
                                    f"allowed ({source['name']})"}
                elif source["defaults"]["devices"] != "allow":
                    verdict = {"decision": source["defaults"]["devices"], "rule": "(default)",
                               "ruleset": source["name"],
                               "reason": f"no rule of {source['name']} allows the device {shown} (its default is "
                                         f"{source['defaults']['devices']})"}
            best = self.merged(best, verdict, source, audits)
        return self.concluded(best, audits)


# --- agent hooks: rules for the agents' own tools ----------------------------------------------------------
#
# The agents call a hook before and after each of their own tools (Bash, file edits, WebFetch, their MCP tools). The
# launcher installs it as managed configuration on read-only paths, each through the agent's own API in its reviewed
# release:
#
# - Claude Code: /etc/claude-code/managed-settings.json (allowManagedHooksOnly);
# - Codex: /etc/codex/requirements.toml (allow_managed_hooks_only, the hooks feature pinned on);
# - OpenCode: a plugin (tool.execute.before/after);
# - Qwen Code: its system settings /etc/qwen-code/settings.json (command hooks, sequential: after the user's and the
#   project's, so the input they rewrite is the input checked);
# - Hermes: its managed configuration /etc/hermes/config.yaml (shell hooks pre_tool_call/post_tool_call, fail_closed;
#   they replace the user's own while they hold);
# - Pi: sandbox-ai's extension /etc/pi/sandbox-ai.js (tool_call/tool_result; the checked input is frozen);
# - oh-my-pi: sandbox-ai's extension /etc/omp/sandbox-ai.js (the same events, the same freeze);
# - OpenCode 2: a V2 plugin directory /etc/opencode2/sandbox-ai-hooks (tool execute.before/after; frozen the same);
# - DeepSeek Harness: a Cordis plugin /etc/dsh/sandbox-ai-hooks.mjs inserted by sandbox-ai's patch (tools/pre-execute
#   and a monotonic tools.guard: a call the hook did not allow never runs; DSH freezes arguments itself);
# - Letta Code: hooks in ~/.letta/settings.json, laid in by sandbox-ai's start at every start (no system layer);
# - Goose: a plugin with hooks.json, linked into its plugin folder by the image's goose command at every start (no
#   system layer; a start whose plugin is disabled is refused).
#
# The hook (hook_client) asks the supervisor over HOOK_SOCKET; the supervisor (HookServer) applies the "tool" rules
# of the rulesets, asks the human where a rule says ask, records untrusted tools in the run's taint and logs each
# call to tools.jsonl. OpenHands and nanobot have no hook a start can install: such a start is refused.
#
# A guard rail, not a boundary: Bash runs whatever it is given (python -c, a script, base64), and the agent's
# network goes through the proxy anyway. The hook fails closed: whatever goes wrong refuses the call.

HOOK_DIR, HOOK_SOCKET = AGENT_HELPERS.HOOK_DIR, AGENT_HELPERS.HOOK_SOCKET
HOOK_LIMIT, HOOK_VALUE_LIMIT = AGENT_HELPERS.HOOK_LIMIT, AGENT_HELPERS.HOOK_VALUE_LIMIT
HOOK_READ_LIMIT, HOOK_TIMEOUT = AGENT_HELPERS.HOOK_READ_LIMIT, AGENT_HELPERS.HOOK_TIMEOUT
HOOK_AT_ONCE = AGENT_HELPERS.HOOK_AT_ONCE
HOOK_EVENTS, HOOK_AGENTS = AGENT_HELPERS.HOOK_EVENTS, AGENT_HELPERS.HOOK_AGENTS
OPENCODE_TOOLS, OPENCODE_ARGUMENTS = AGENT_HELPERS.OPENCODE_TOOLS, AGENT_HELPERS.OPENCODE_ARGUMENTS
AGENT_TOOLS, AGENT_ARGUMENTS = AGENT_HELPERS.AGENT_TOOLS, AGENT_HELPERS.AGENT_ARGUMENTS
agent_call, hook_value = AGENT_HELPERS.agent_call, AGENT_HELPERS.hook_value
# The first Codex that reads hooks and allow_managed_hooks_only from requirements.toml (rust-v0.131.0); an older
# one ignores both without a word, so its run is refused rather than started without the rules.
CODEX_HOOKS_VERSION = (0, 131, 0)
# The Codex whose plugin system sandbox-ai reviewed (rust-v0.169.0: codex-rs/core-plugins): the kits' plugins are given
# only to it or a later one, whose requirements keep plugin MCP servers off and marketplace sources restricted the
# same way; an older one is refused rather than trusted to.
CODEX_PLUGINS_VERSION = (0, 169, 0)
PATCH_FILE = LazyRegex(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+?)\s*$", re.M)
SEARCH_TOOLS = ("Glob", "Grep", "LS")  # without "path" they search the working directory




def hooks_supported(agent, command, run=subprocess.run, needed=CODEX_HOOKS_VERSION, what="holds managed hooks"):
    """None if AGENT's executable (COMMAND[0]) holds the hooks it is given, else why not: a Codex older than NEEDED
    (CODEX_HOOKS_VERSION; CODEX_PLUGINS_VERSION for the kits' plugins, WHAT it then does), or one whose version
    cannot be read."""
    if agent != "codex":
        return None
    try:
        out = run([command[0], "--version"], capture_output=True, text=True, timeout=60).stdout or ""
    except (OSError, IndexError, subprocess.SubprocessError) as exc:
        return f"the version of Codex could not be read ({exc})"
    found = re.search(r"\b(\d+)\.(\d+)\.(\d+)", out)
    if not found:
        return f"the version of Codex could not be read ({printable_text(out.strip(), 80)!r})"
    if tuple(map(int, found.groups())) < needed:
        return f"Codex {found.group(0)} is older than {'.'.join(map(str, needed))}, the first that {what}"
    return None


def hook_problem(cfg, run=subprocess.run):
    """None if the run's managed hooks hold, else why not. They are the rule hooks (cfg "hooks") and approved kit
    hooks (cfg "hook_agent" names the agent then, with or without rules): a Codex older than CODEX_HOOKS_VERSION
    ignores both, so the run is refused rather than started without them."""
    agent = cfg.get("hook_agent") or (cfg.get("hooks") or {}).get("agent")
    # A helper's command is its server: the agent it runs for each task is found by its name.
    command = [cfg["hook_binary"]] if isinstance(cfg.get("hook_binary"), str) else cfg.get("command") or []
    if cfg.get("codex_plugins"):
        # The image's codex, whatever runs first (a helper's server, a shell with --binary): it reads the plugins.
        problem = hooks_supported("codex", ["codex"], run=run, needed=CODEX_PLUGINS_VERSION,
                                  what="sandbox-ai's review of Codex's plugin system covers")
        if problem:
            return f"the kits' Codex plugins cannot be given: {problem}; update the agent (sandbox-ai build codex)"
    problem = hooks_supported(agent, command, run=run) if agent else None
    if problem is None:
        for companion in cfg.get("companion_hook_agents") or []:  # the agents --with, started from the shell
            problem = hooks_supported(companion, [companion], run=run)
            if problem:
                return f"the rules for {companion}'s own tools (--with {companion}) cannot hold: {problem}; " \
                       "update the image (sandbox-ai build team)"
        return None
    what = "the rules for the agent's own tools" if cfg.get("hooks") is not None else "the kits' approved hooks"
    return f"{what} cannot hold: {problem}; update the agent (sandbox-ai build)"


def hook_client(agent, event, stdin=None, stderr=None, socket_path=None, timeout=HOOK_TIMEOUT, stdout=None):
    """The agents' hook (`--internal-hook AGENT EVENT`; agent_helpers.py: the one implementation, which the agent's
    sandbox starts on its own). SOCKET_PATH is HOOK_SOCKET unless given."""
    return AGENT_HELPERS.hook_client(agent, event, stdin, stderr, socket_path or HOOK_SOCKET, timeout, stdout)


def kit_hook(agent, timeout, command, stdin=None, stdout=None, stderr=None, check=None):
    """A kit's PreToolUse hook while rules hold (`--internal-kit-hook`; agent_helpers.py); CHECK is hook_client."""
    return AGENT_HELPERS.kit_hook(agent, timeout, command, stdin, stdout, stderr, check or hook_client)


class HookServer:
    """The supervisor's side of the hooks: RULES (a Ruleset with the "tool" rules and the untrusted tools), BROKER
    for "ask" (kind "tool"), TAINT, and LOG (tools.jsonl)."""

    def __init__(self, rules, broker=None, taint=None, log=None, secret_values=()):
        self.rules, self.broker, self.taint, self.log = rules, broker, taint, log
        self.values = sorted({v for v in secret_values if isinstance(v, str) and len(v) >= 6}, key=len, reverse=True)
        LIVE_SECRETS.hold(self)  # (and every value `secrets give --env` gives while it runs)
        # The key of call_digest: a question's file names its call by a digest nobody can test guesses against.
        self.salt = secrets.token_bytes(32)
        self.lock, self.ready = threading.Lock(), threading.Event()  # ready: listening, open to the agent
        # Who sends a hook message, as the kernel says (peer): SANDBOXED - this supervisor is the first process of
        # the sandbox's PID namespace, where every process of the sandbox shows with its PID.
        self.who, self.sandboxed = Attribution(secret_values=secret_values), os.getpid() == 1
        self.slots = threading.BoundedSemaphore(HOOK_AT_ONCE)
        self.asking = threading.local()  # .client: the process whose message this thread answers (answer, decide)

    @staticmethod
    def facts(tool, arguments, cwd):
        """ARGUMENTS as the rules see them: with "paths", the files the call names, made absolute against CWD
        (file_path, notebook_path or path; the files of a patch; the working directory a search runs in). The
        agent's own "paths" never counts."""
        facts = dict(arguments)
        facts.pop("paths", None)
        found = [arguments[key] for key in ("file_path", "notebook_path", "path") if isinstance(arguments.get(key), str)]
        if tool == "apply_patch" and isinstance(arguments.get("command"), str):
            found += PATCH_FILE.findall(arguments["command"])
        if not found and tool in SEARCH_TOOLS and cwd:
            found = [cwd]
        if found:
            base = cwd if isinstance(cwd, str) and cwd.startswith("/") else None
            facts["paths"] = [posixpath.join(base, path) if base and not path.startswith("/") else path
                              for path in found]
        return facts

    def peer(self, connection):
        """({"process": ...}, None): the process at the other end of CONNECTION as the kernel names it (SO_PEERCRED),
        for the record and the question - or (None, why) for a peer whose message is not read at all: another user
        than the sandbox's own (the socket is the agent's user's alone, mode 0600: this is its second lock), or, where
        this supervisor sees every process of the sandbox, one that is none of them.

        This tells who connected, not that the agent meant the call (security review SAI-22): the agent's commands
        run as the agent's user below the agent's own process, and can start this client with a message of their
        own. No check here can tell the two apart; the question shows the process so that the human can."""
        try:
            pid, uid, _ = Attribution.peer(connection)
        except (OSError, struct.error):
            return None, "its process cannot be told"
        if uid != os.getuid():
            return None, f"user {uid} is not the agent's"
        if pid <= 0:
            if self.sandboxed:
                return None, "its process is none of this sandbox"
            return {"process": {"unknown": "the client's process is not visible here", "uid": uid}}, None
        info = self.who.process(pid)
        return {"process": info or {"unknown": "the client process ended", "pid": pid, "uid": uid}}, None

    def decide(self, message, client=None):
        """{"decision", "reason"} for one hook MESSAGE; logged. CLIENT (peer; default: the one of the message this
        thread answers): the process that sent it, kept in the record and shown in its question."""
        client = client if client is not None else getattr(self.asking, "client", None)
        agent, event = str(message.get("agent", ""))[:20], str(message.get("event", ""))[:40]
        tool, arguments = str(message.get("tool", ""))[:200], message.get("input")
        arguments = arguments if isinstance(arguments, dict) else {} if arguments is None else {"input": arguments}
        cwd = message.get("cwd") if isinstance(message.get("cwd"), str) else ""
        record = {"agent": agent, "event": event, "tool": tool,
                  **{key: str(message[key])[:100] for key in ("session_id", "tool_use_id") if message.get(key)},
                  **(client or {})}
        state = self.taint.shown() if self.taint is not None else None
        if state and state.get("tainted"):
            record["tainted"] = state.get("since")
        if event != "PreToolUse":
            if isinstance(message.get("result_bytes"), int):
                record["result_bytes"] = message["result_bytes"]
            self.write(record)
            return {"decision": "allow"}
        record["input"] = self.text(arguments)
        if agent not in HOOK_AGENTS or not tool:
            verdict = {"decision": "deny", "rule": None, "ruleset": None, "reason": "not a hook of a known agent"}
        else:
            verdict = self.rules.agent_tool(agent, tool, self.facts(tool, arguments, cwd), state)
        record.update(decision=verdict["decision"], rule=verdict["rule"], ruleset=verdict["ruleset"],
                      **Ruleset.audited(verdict))
        answer = {"decision": verdict["decision"], "reason": verdict.get("reason") or ""}
        if verdict["decision"] == "ask":
            if self.broker is None:
                answer = {"decision": "deny", "reason": f"{verdict['reason']}; asking is off"}
            else:
                full, digest, more = self.call(message, arguments)
                approval = self.broker.ask("tool", {"agent": agent, "tool": tool, "arguments": record["input"],
                                                   "arguments_full": full, "call_digest": digest,
                                                   **({"too_large": more} if more else {}),
                                                   "rule": verdict["rule"], "ruleset": verdict["ruleset"],
                                                   "reason": printable_text(verdict["reason"], 1000),
                                                   **({"taint": verdict["taint"]} if verdict.get("taint") else {}),
                                                   **(client or {})})
                record["approval"] = approval_record(approval)
                answer = {"decision": "allow" if approval.get("decision") == "allow" else "deny",
                          "reason": not_approved(approval, verdict["reason"])}
        if answer["decision"] == "allow":
            # Marked before the tool runs: its result reaches the agent only once the run is tainted.
            source = self.rules.untrusted_agent_tool(agent, tool)
            if source and self.taint is not None:
                self.taint.mark(source)
                record["untrusted"] = source["rule"]
        else:
            record["reason"] = answer["reason"]
        self.write(record)
        return answer

    def call(self, message, arguments):
        """(full, digest, more) of the call of hook MESSAGE, for its question: its arguments in full as the agent will
        run them (the hook's window of them, arguments_window: a value too large for the rules is in it too; without
        one, ARGUMENTS as the rules see them), redacted and bounded (window_cut) - the keyed digest of exactly that
        call (call_digest): the input the rules saw, the window shown and the hook's digest of all of it - and MORE,
        the bytes of it the question cannot show (beyond FULL_ARGUMENTS_LIMIT, or known to the rules only by their
        length): a call with MORE is refused, never asked (too_large_refusal)."""
        window, size = message.get("input_window"), message.get("input_size")
        unknown = 0
        if not isinstance(window, str) or isinstance(size, bool) or not isinstance(size, int) or \
                len(window.encode("utf-8", "surrogatepass")) > FULL_ARGUMENTS_LIMIT + FULL_ARGUMENTS_MARGIN:
            window, size = arguments_window(arguments)
            unknown = self.unknown_bytes(arguments)  # a value the rules saw only as "too large": not in this text
        window = LONE_SURROGATE.sub(lambda found: f"\\u{ord(found.group()):04x}", window)
        kept, more = window_cut(window, size, values=self.values)
        more += unknown
        full = marked(kept, more)
        exact = message.get("input_digest") if isinstance(message.get("input_digest"), str) else ""
        return full, self.call_digest([arguments, window, size, exact[:128]]), more

    @staticmethod
    def unknown_bytes(value, depth=0):
        """How many characters of VALUE (a call's arguments as the rules see them) are known to them only by their
        length: strings over HOOK_VALUE_LIMIT ({"sandbox-ai": "too large", "length": N}); 1 for one nested too deep."""
        if depth > 40:
            return 1
        if isinstance(value, dict):
            if value.get("sandbox-ai") == "too large" and set(value) <= {"sandbox-ai", "length"}:
                length = value.get("length")
                return length if isinstance(length, int) and not isinstance(length, bool) and length > 0 else 1
            return sum(HookServer.unknown_bytes(v, depth + 1) for v in value.values())
        if isinstance(value, list):
            return sum(HookServer.unknown_bytes(v, depth + 1) for v in value)
        return 0

    def call_digest(self, call):
        """The digest of exactly this CALL (keyed with this server's salt): the run's broker asks a call with other
        arguments on its own, never lets it through by the answer to another call's question."""
        data = json.dumps(call, ensure_ascii=True, default=repr).encode()
        return hashlib.blake2b(data, key=self.salt, digest_size=16).hexdigest()

    def text(self, arguments):
        """The arguments of a call as the hooks' record keeps them (the setting redact_activity: off, as they were)."""
        return record_values(McpGateway.arguments(arguments), self.values)

    def write(self, record):
        if self.log is None:
            return
        line = json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **record}, ensure_ascii=False,
                          default=repr) + "\n"
        with self.lock, contextlib.suppress(OSError):
            append_record(self.log, line.encode("utf-8", "replace"))

    def serve(self, path=None, stop=None):
        """Answer the agents' hooks on PATH (one message per connection) until STOP is set."""
        path = Path(path or HOOK_SOCKET)
        server = listen_unix(str(path))
        # The agent's user alone (it was 0666 until 0.1.116): the agent and its hook run as the sandbox's root, as
        # this supervisor does; no other user of the sandbox (the proxy's, the sound server's, a nested container's)
        # has a hook to ask.
        os.chmod(path, 0o600)
        self.ready.set()
        server.settimeout(0.5)
        while stop is None or not stop.is_set():
            try:
                connection, _ = server.accept()
            except socket.timeout:
                continue
            except OSError as exc:
                if accept_transient(exc):
                    continue
                break
            if not self.slots.acquire(blocking=False):
                self.refuse(connection, f"more than {HOOK_AT_ONCE} tool calls are being checked at once")
                continue
            try:
                threading.Thread(target=self.answered, args=(connection,), daemon=True).start()
            except RuntimeError:  # no thread to be had (the sandbox's process limit): this hook only
                self.slots.release()
                connection.close()
                time.sleep(0.1)
        server.close()

    def answered(self, connection):
        """One hook message (answer), holding one of the server's HOOK_AT_ONCE until it is answered."""
        try:
            self.answer(connection)
        finally:
            self.slots.release()

    @staticmethod
    def refuse(connection, reason):
        """Answer CONNECTION with a refusal without reading it (fail closed: the hook's client refuses the call)."""
        with connection:
            with contextlib.suppress(OSError):
                connection.settimeout(2)
                connection.sendall((json.dumps({"decision": "deny", "reason": reason}) + "\n").encode())

    def answer(self, connection):
        client, refused = self.peer(connection)
        if refused:
            # Not a hook of this sandbox's agent: nothing of the message is read, no rule is asked, nothing is recorded
            # as a tool call. Said as a safeguard (the launcher's watch), where the agent cannot see or fill it.
            safeguard_event("guard", "a request on the agent's hook socket", f"refused unread: {refused}")
            return self.refuse(connection, f"not a hook of this sandbox ({refused})")
        with connection:
            try:
                connection.settimeout(10)
                data = b""
                while not data.endswith(b"\n") and len(data) <= HOOK_LIMIT:
                    chunk = connection.recv(65536)
                    if not chunk:
                        break
                    data += chunk
                message = json.loads(data) if len(data) <= HOOK_LIMIT else None
                self.asking.client = client  # (decide's own argument is the message alone, also where it is replaced)
                answer = self.decide(message) if isinstance(message, dict) else \
                    {"decision": "deny", "reason": "not a hook message"}
            except (OSError, ValueError, RecursionError) as exc:
                answer = {"decision": "deny", "reason": printable_text(f"the hook message could not be read ({exc})", 300)}
            except Exception as exc:  # noqa: BLE001 - a refusal, never a dropped connection the client cannot read
                answer = {"decision": "deny", "reason": printable_text(f"the rules could not be checked ({exc})", 300)}
            connection.settimeout(None)
            with contextlib.suppress(OSError):
                connection.sendall((json.dumps(answer) + "\n").encode())


# --- network changes during a run (sandbox-ai net) -------------------------------------------------
#
# The supervisor listens on CONTROL_DIR/control.sock, a host directory the agent cannot see. The host
# user's `sandbox-ai net allow|revoke` sends what to add or take back; the supervisor rewrites the
# firewall's "runtime" chain and the proxy's allow-list. Names reach /etc/hosts from the host side.

CONTROL_DIR = Path("/sandbox/control")

# macOS: the container runs in podman machine's Linux VM, and a Unix socket made on one side of its shared folders
# (virtiofs) cannot be connected from the other. The launcher marks such a run (config.json "machine": {"host": the
# Mac's address as the VM reaches it}); then the supervisor listens in VM_CONTROL_DIR (the container's own /run, hidden
# from the agent as the control directory is), and the host's commands reach it through `podman exec ... runtime.py
# --internal-control-client`. That client runs in the sandbox's PID namespace, where control_peer_refused refuses every
# peer: a request of it is taken only with the token the launcher wrote into the run's directory (EXEC_TOKEN, 0600,
# never mounted for the agent), which `sandbox-ai net` reads on the host and sends along.
VM_CONTROL_DIR = Path("/run/sandbox-control")
EXEC_TOKEN = "exec.token"
# The control client's exit status when the supervisor's control socket is not there (yet): the host says "does not
# answer yet", as for a socket of its own (net.ask_machine; a start registered a moment ago is still coming up).
CONTROL_NOT_UP = 3
CONTROL_REQUEST_LIMIT = 65536
# The supervisor's own connections to the Mac's host ports (PortRelay upstream): marked, so the firewall lets them
# through to the Mac's address and the proxy's redirect leaves them alone. Only a process with CAP_NET_ADMIN can mark
# a socket; the agent has none.
HOST_RELAY_MARK = 0x5a1d


# --- the allow-lists in nft sets -----------------------------------------------------------------------------------
#
# A rule per address made the ruleset as big as the allow-list: a session with many allowed names (CDNs answer with
# dozens of addresses each) sent one nft batch of thousands of rules, and nft failed with "netlink: Error: Could not
# process rule: Message too long" (EMSGSIZE): nft sends a whole batch in one message on one netlink socket and raises the
# socket's send buffer for a big one with SO_SNDBUFFORCE, which needs CAP_NET_ADMIN in the INITIAL user namespace - a
# rootless container has none, so the buffer stays at net.core.wmem_max (about 208 KiB) and a batch above it fails.
# Now every allow-list is in named sets of the table (SET_LAYOUT) and each chain has ONE rule per set, so the rules stay
# as small as they are; the elements come in calls of at most ELEMENTS_PER_CALL (pack_calls), and a change during the
# run adds and takes back only the elements that differ (commit_plan) - no call grows with the allow-list.
SET_TABLE = "inet agent_sandbox"
ELEMENTS_PER_CALL = 256   # at most: an element is < 128 bytes of netlink, so a call stays far below the 208 KiB
CALL_BYTES = 49152        # and its text below this (the rules of a chain, which are not split, come to a few KiB)
CALL_MARK = "# --- the next nft call ---"  # a comment: the file stays one valid nft script for any other reader
# prefix: the kinds of address lists of one chain's group. nets: any port; https: port 443; tcp: [address, port] pairs;
# dns: nameservers' port 53 (UDP and TCP); stub: the DNS stub's questions (UDP, DNS_STUB_MARK); udp: [address, port]
# pairs of UDP, reached by the UDP relay's own datagrams alone (runtime_16: the agent's are redirected to it).
# start: the launcher's own, loaded once; run: what was allowed during the run (runtime chain); gate: what the proxy
# lets through (SYN gate); mode: what a stricter security mode leaves; refused: what the human denied; cut_api,
# cut_bypass: what the kill switch keeps (cut_mode_rules).
SET_LAYOUT = (("start", ("nets", "https", "tcp", "dns", "udp")), ("run", ("nets", "https", "tcp", "stub", "udp")),
              ("gate", ("nets", "https", "tcp")), ("mode", ("nets", "https", "tcp", "dns", "stub", "udp")),
              ("refused", ("tcp",)), ("cut_api", ("https", "tcp")), ("cut_bypass", ("tcp",)))
# Which sets refuse what they hold is not a list of names: the rules say it (refusing_sets) - "refused" always, the
# kill switch's cut_bypass where the "local" cut behind Tor refuses its targets (where "remote" keeps them: lets through).
REFUSING_RULE = LazyRegex(r"(?:^|\s)(?:drop|reject)(?:\s|$)")
TCP_PROTOCOL = 6          # (a number: no protocol name from /etc/protocols, which the images do not carry)


def set_name(prefix, kind, version):
    return f"{prefix}_{kind}{version}"


def set_kinds(prefix):
    return dict(SET_LAYOUT)[prefix]


def set_declarations():
    """The lines declaring every set of SET_LAYOUT (empty), for the table block of the firewall."""
    lines = []
    for prefix, kinds in SET_LAYOUT:
        for kind in kinds:
            for version in (4, 6):
                address = f"ipv{version}_addr"
                key, flags = (f"{address} . inet_proto . inet_service", "") if kind in ("tcp", "udp") else \
                    (address, " flags interval;" if kind in ("nets", "https") else "")
                lines.append(f" set {set_name(prefix, kind, version)} {{ type {key};{flags} }}")
    return lines


def set_elements(kind, version, values):
    """The elements (texts, in order) of the set of KIND and IP VERSION holding VALUES (addresses, networks, or
    [address, port] pairs; those of the other version are not its): networks without one inside another (an interval
    set refuses overlapping ones; 0.0.0.0/0 as its two halves: the end of an interval past the last address is not safe
    in every nft), a pair as "ADDRESS . 6 . PORT"."""
    if kind in ("nets", "https"):
        nets = set()
        for raw in values:
            net = ipaddress.ip_network(str(raw), strict=False)
            if net.version == version:
                nets.update(net.subnets() if net.prefixlen == 0 else [net])
        kept = []
        for net in sorted(nets, key=lambda net: (net.network_address, net.prefixlen)):
            if not kept or not kept[-1].supernet_of(net):  # (sorted: what lies within a network follows it)
                kept.append(net)
        return [str(net.network_address) if net.num_addresses == 1 else str(net) for net in kept]
    if kind in ("tcp", "udp"):
        protocol = TCP_PROTOCOL if kind == "tcp" else UDP_PROTOCOL
        pairs = {(ipaddress.ip_address(str(value[0])), int(value[1])) for value in values}
        return [f"{a} . {protocol} . {p}" for a, p in sorted(pair for pair in pairs if pair[0].version == version)]
    return [str(a) for a in sorted({ipaddress.ip_address(str(v)) for v in values if ipaddress.ip_address(str(v)).version == version})]


def allow_elements(prefix, **lists):
    """{set name: [elements]} of every set of PREFIX, from the lists by kind (LISTS: nets, https, tcp, dns, stub, udp)."""
    return {set_name(prefix, kind, version): set_elements(kind, version, lists.get(kind) or ())
            for kind in set_kinds(prefix) for version in (4, 6)}


def set_rules(prefix, verdict):
    """The rules of the sets of PREFIX in a chain of the packet's own destination, each with VERDICT (accept, return):
    one per set, whatever it holds. The DNS stub's questions need the DNS_STUB_MARK; nameservers' port 53 both protocols."""
    rules = []
    for kind in set_kinds(prefix):
        for version in (4, 6):
            family, name = ("ip" if version == 4 else "ip6"), f"@{set_name(prefix, kind, version)}"
            if kind == "nets":
                rules.append(f"{family} daddr {name} {verdict}")
            elif kind == "https":
                rules.append(f"{family} daddr {name} tcp dport 443 {verdict}")
            elif kind == "tcp":
                rules.append(f"meta nfproto ipv{version} {family} daddr . meta l4proto . th dport {name} {verdict}")
            elif kind == "udp":
                # The UDP relay's own datagrams (the proxy's user): the agent's to a pair are redirected to the relay
                # (the NAT chain "udp_relay") - never let through to the pair directly.
                rules.append(f"meta skuid {PROXY_UID} meta nfproto ipv{version} {family} daddr . meta l4proto . "
                             f"th dport {name} {verdict}")
            elif kind == "dns":
                rules += [f"{family} daddr {name} {proto} dport 53 {verdict}" for proto in ("udp", "tcp")]
            else:
                # DNS allowed during the run: port 53 of these nameservers, for the DNS stub's questions alone
                # (DNS_STUB_MARK, UDP: the stub asks nothing over TCP). The agent asking them itself would pass the
                # stub's log and canary search; its TCP would reach them through the proxy (unmarked, another user's),
                # which no longer lists them.
                rules.append(f"meta mark {DNS_STUB_MARK:#x} {family} daddr {name} udp dport 53 {verdict}")
    return rules


def original_matches(sources, version=None, kinds=None):
    """The matches (of ct original: where the agent MEANT the connection to go) of the connections the sets of SOURCES
    [(prefix, with_dns)] let through, without a verdict; VERSION 4 or 6: of that family only; KINDS: of the sets of
    those kinds only (nets, https, tcp, dns). WITH_DNS: the TCP port 53 of the prefix's nameservers (dns) too. Each
    source's stub and DNS sets are no connection of the agent's."""
    matches = []
    for prefix, with_dns in sources:
        for kind in set_kinds(prefix):
            for v in (4, 6):
                if version not in (None, v) or kind in ("stub", "udp") or kind == "dns" and not with_dns or \
                        kinds is not None and kind not in kinds:
                    continue
                family, name = ("ip" if v == 4 else "ip6"), f"@{set_name(prefix, kind, v)}"
                if kind == "nets":
                    matches.append(f"ct original {family} daddr {name}")
                elif kind == "https":
                    matches.append(f"ct original {family} daddr {name} meta l4proto tcp ct original proto-dst 443")
                elif kind == "tcp":
                    matches.append(f"meta nfproto ipv{v} meta l4proto tcp ct original {family} daddr . meta l4proto . "
                                   f"ct original proto-dst {name}")
                else:
                    matches.append(f"ct original {family} daddr {name} meta l4proto tcp ct original proto-dst 53")
    return matches


def nft_words(exc):
    """What nft said (a CalledProcessError's first line of stderr) or EXC as text, short, printable."""
    said = exc.stderr.strip().splitlines()[0] if isinstance(getattr(exc, "stderr", None), str) and exc.stderr.strip() \
        else str(exc)
    return printable_text(said, 200)


def element_op(verb, name, chunk):
    """(text, weight, effect) of one `add element` / `delete element` of CHUNK (the elements of the set NAME)."""
    return (f"{verb} element {SET_TABLE} {name} {{ {', '.join(chunk)} }}", len(chunk), (verb, name, tuple(chunk)))


def element_ops(verb, elements):
    """The ops (element_op) of VERB for ELEMENTS ({set name: [elements]}), at most ELEMENTS_PER_CALL elements each."""
    return [element_op(verb, name, values[at:at + ELEMENTS_PER_CALL]) for name, values in elements.items()
            for at in range(0, len(values), ELEMENTS_PER_CALL)]


def pack_calls(ops):
    """OPS ((text, weight, effect): in the order they must apply) in calls to nft [[op, ...], ...]: as many ops in one
    call as stay within ELEMENTS_PER_CALL elements and CALL_BYTES, in order - one op (the rules of a chain: they are
    not split, so that a chain changes at once) is never cut."""
    calls, current, weight, size = [], [], 0, 0
    for op in ops:
        if current and (weight + op[1] > ELEMENTS_PER_CALL or size + len(op[0]) + 1 > CALL_BYTES):
            calls.append(current)
            current, weight, size = [], 0, 0
        current.append(op)
        weight, size = weight + op[1], size + len(op[0]) + 1
    return calls + [current] if current else calls


def call_text(call):
    return "".join(f"{op[0]}\n" for op in call)


def firewall_text(base, elements):
    """The firewall file: BASE (the table's text), then ELEMENTS ({set name: [elements]}) added to its sets - all in
    one call when they fit one (as before: nothing is loaded when anything is wrong), else in calls of their own
    (load_firewall), the file one script for any other reader (CALL_MARK is a comment)."""
    calls = pack_calls([(base, 0, None), *element_ops("add", elements)])
    return f"{CALL_MARK}\n".join(call_text(call) for call in calls)


def firewall_calls(text):
    """The calls to nft of a firewall file (firewall_text): its parts between the CALL_MARK lines."""
    return [part for part in text.split(f"{CALL_MARK}\n") if part.strip()]


def replace_script(rules, sets):
    """The script that leaves the chains RULES (nft commands) made and the SETS ({name: [elements]}) holding exactly
    their elements: the sets flushed, then filled. One script: for a small list, and for a table whose sets are empty
    (the run's own changes go through commit_plan, which never sends more than it must)."""
    lines = [*rules, *[f"flush set {SET_TABLE} {name}" for name in sets]]
    lines += [op[0] for op in element_ops("add", sets)]
    return "\n".join(lines) + "\n"


def refusing_sets(rules):
    """The names of the sets that a rule of RULES (nft commands, or one text of them) refuses with: a rule that looks a
    packet up in @SET and drops or rejects it (what that set holds is refused; every other set's lets through). A quoted
    text (a log prefix, a comment) is no verdict."""
    lines = rules.splitlines() if isinstance(rules, str) else list(rules or ())
    words = [re.sub(r'"[^"]*"', '""', line) for line in lines if line.startswith("add rule ")]
    return {name for line in words if REFUSING_RULE.search(line) for name in re.findall(r"@([A-Za-z0-9_]+)", line)}


def commit_ops(parts, loaded, rules_before=None):
    """The ops (element_op; the rules of the chains: (text, 0, ("rules", None, text))) that bring the firewall to PARTS,
    given what its sets hold now (LOADED: {name: frozenset of elements}), in the order they must apply. PARTS:
    [(rules, sets, before, after)]: a group's chain rules (nft commands, replacing the chains), its SETS {name:
    [elements]}, whether its chains did anything BEFORE this change and do AFTER it. Only elements that differ are added
    and taken back; the rules of all groups are one op, so they change at once, and the order never lets through more
    than the old or the new state does: what a set refuses is added first and taken back last, what it lets through
    is taken back first and added last - and where its chain did nothing yet (a mode that starts, a kill switch that
    starts: the set is not looked at until the rules come) both come BEFORE the rules, the elements it holds no more
    first (an interval set refuses a new element that overlaps an old one: a wider network, after a change that was
    not finished, would never load), taken back AFTER them where its chain stops doing anything. A set refuses where a
    rule of the new state or of the one before (RULES_BEFORE: the text of the rules now in place, None: not known)
    refuses with it (refusing_sets): the kill switch's cut_bypass refuses in the "local" cut and lets through in
    "remote" - a cut from "api" to "local" gets its targets before the rules, one from "local" to "api" loses them
    after the rules."""
    first, middle, last, closing = [], [], [], []
    rules = []
    for lines, _, _, _ in parts:
        rules += lines
    refusing = refusing_sets(rules) | refusing_sets(rules_before or "")
    for lines, sets, before, after in parts:
        for name, wanted in sets.items():
            have, deny = loaded.get(name, frozenset()), name in refusing
            adds = element_ops("add", {name: [e for e in wanted if e not in have]})
            gone = element_ops("delete", {name: sorted(have - set(wanted))})
            if deny:
                first.extend(adds)
                closing.extend(gone)
            elif not before:
                first.extend([*gone, *adds])
            else:
                last.extend(adds)
                (middle if after else closing).extend(gone)
    text = "\n".join(rules) + "\n"
    return [*first, *middle, (text, 0, ("rules", None, text)), *last, *closing]


def commit_plan(parts, loaded, rules_before=None):
    """The calls to nft [(script, effects)] that bring the firewall to PARTS (commit_ops) given what its sets hold now
    (LOADED), each call's EFFECTS [(verb, name, elements)] of its sets' changes, which the caller keeps in LOADED. A change
    that fits one call is one call."""
    return [(call_text(call), [op[2] for op in call if op[2] is not None and op[2][0] != "rules"])
            for call in pack_calls(commit_ops(parts, loaded, rules_before))]


def empty_chains(rules):
    """The rules (one text, as commit_ops' rules op) that leave the chains RULES (nft commands) replace as the launcher
    made them: empty (firewall_rules: runtime, cut, mode, relay, gate, refused) - the cut's mode chains, which the first
    cut adds, are added empty too. Where the first change of a run goes back to when it fails (RuntimeNetwork._undo)."""
    lines = [line for line in rules if line.startswith(("add chain ", "flush chain "))]
    return "\n".join(lines) + "\n"


def runtime_parts(state):
    """(rules, sets) of the runtime chain for STATE's permissions."""
    chain = f"{SET_TABLE} runtime"
    rules = [f"flush chain {chain}", *[f"add rule {chain} {rule}" for rule in set_rules("run", "accept")]]
    return rules, allow_elements("run", nets=state["nets"], https=state["https"], tcp=state["tcp"],
                                 stub=state.get("dns", ()), udp=state.get("udp", ()))


def runtime_rules(state):
    """nft commands that replace the runtime chain with STATE's permissions."""
    return replace_script(*runtime_parts(state))


# The SYN gate (review 2026-12-10, user: "es soll auch kein established machen dürfen wenn es nicht freigegeben ist").
# The firewall redirects every TCP connection of the agent to the connection proxy, so the kernel completed the
# handshake with the proxy for ANY destination, allowed or not: a port scan saw every port open, an HTTP proxy
# said "200 Connection Established" for 1.1.1.1:443, and only then (silence, or a reset) the refusal came. Now the
# first packet of a redirected connection (its SYN: the one the output chain's pass for the proxy sees, an open
# connection having been accepted by state before) is judged by where the connection was MEANT to go (ct original),
# in the chain "proxied": a destination the proxy would let through goes on; one the human denied gets a reset (a
# closed port); one nobody decided yet is dropped - the client's stack sends the SYN again - and asked about
# (SynWatch), so that the handshake completes once the human allowed it. The chain "gate" holds what is allowed now
# (gate_rules), "refused" what was denied (refused_rules); the launcher writes the start's own into "proxied".
GATE_CHAINS = ("gate", "refused")
GATE_RESET = "reject with tcp reset"
# The ports whose connections the SYN gate lets reach the connection proxy before anything is decided (firewall_rules'
# GATE "peek"): HTTPS and HTTP name their server in their first bytes, which the proxy reads before it asks - a name
# released for the run or below an allowed domain passes by that name, any other is asked about WITH its name, never
# "address only" first and the name after it (the user 2026-12-24). A destination the human denied is reset before.
PEEK_PORTS = (80, 443)
# Whose connections are peeked at (the chain "peek", peek_lines; `sandbox-ai net peek`): the agent's, and ARTEX's only
# when the human says so - peeking answers every HTTPS and HTTP port "open" (the proxy completes the handshake), which
# a port scan of ARTEX's reads as an open port everywhere (the user 2026-12-24: "Off for ARTEX"). The MCP servers have
# their own egress gate, which reads the name before it asks (mcp_session_egress Gate.check): not this chain.
PEEK_DEFAULT = {"agent": True, "artex": False}


GATE_RECORD_WARNING = ("agent-sandbox: this nft refused the rules that record what the SYN gate refuses without questions "
                       "(ct original proto-dst in a set key); the firewall was loaded without them - every verdict is "
                       "the same, but those refusals are not recorded (egress-denied.jsonl) with this nftables version")


def gate_record_rules():
    """The rules (no verdict) that put the destination a refused SYN MEANT into the sets of dropped destinations
    (denied4, denied6: keys of address, protocol and port; the launcher's firewall has them with --log-dir): in the
    chain "proxied" right before GATE_RESET, where nobody is asked and the connection proxy never sees the
    connection, so that its refusal is not lost (the sets are read into egress-denied.jsonl: poll_denied). The key
    is the connection's original destination (ct original): the packet's own, after the redirect, is the proxy's
    loopback port. Only built-in keywords: no protocol name from /etc/protocols, which the images do not carry.

    Each rule names its transport protocol first (`meta l4proto tcp`): nft gives `ct original proto-dst` the type of a
    port (inet_service) only where an earlier match of the same rule fixed ONE transport protocol; without it the key
    in the concatenation is typeless, does not fit the set and nft refuses the whole ruleset (CI of 0.2.81: "datatype
    mismatch"). TCP alone: the redirect to the proxy (and so everything that reaches these rules) is TCP only."""
    return [f"meta nfproto ipv{version} meta l4proto tcp add @denied{version} "
            f"{{ ct original {'ip' if version == 4 else 'ip6'} daddr . meta l4proto . ct original proto-dst }}"
            for version in (4, 6)]


def gate_record_less(text):
    """TEXT (an nft script) without the lines of gate_record_rules - they only add to the denied sets and give no
    verdict, so that the rest decides every packet as before -, or None when TEXT has none of them."""
    lines = text.splitlines(keepends=True)
    keep = [line for line in lines if not ("add @denied" in line and "ct original" in line)]
    return "".join(keep) if len(keep) != len(lines) else None


# A raw socket's packets (nmap -sS --send-ip, hping3, scapy's send: a start in the mode open keeps NET_RAW) are not
# redirected to the connection proxy (Pentest Mode review P4-B2): the proxy's handshake answered every port of a SYN
# scan "open" (or none, the reply went to the loopback). A raw socket is bound to no address of its own (wildcard), a
# kernel TCP socket that connects always is (tcp_v4_connect sets it): nft's socket expression on the packet's own
# socket tells the two apart in the nat chain's output hook (live: Linux 7.2, nft 1.0.6). Packet sockets (nmap's
# --send-eth) never pass netfilter: they reach pasta or slirp4netns, which answer a SYN as the target does.
RAW_DIRECT = "meta l4proto tcp socket wildcard 1 return"
RAW_DIRECT_WARNING = ("agent-sandbox: this nft or kernel refused the socket expression (a raw socket's SYN past the "
                      "connection proxy); the firewall was loaded without it - a raw SYN scan meets the proxy")


def raw_direct_less(text):
    """TEXT (an nft script) without the line of RAW_DIRECT (an nft or kernel without the socket expression in the
    output hook: the rest decides as before, a raw socket's SYN is redirected), or None when TEXT has none."""
    lines = text.splitlines(keepends=True)
    keep = [line for line in lines if line.strip() != RAW_DIRECT]
    return "".join(keep) if len(keep) != len(lines) else None


def optional_less(text):
    """(TEXT without the lines that give no verdict of their own an nft may refuse - gate_record_less - and RAW_DIRECT
    - raw_direct_less: an nft or kernel without the socket expression in the output hook -, [the warning of each taken
    out]), or (None, []) when TEXT has neither: what the sandbox's start loads once more when nft refused TEXT."""
    less, said = None, []
    for strip, warning in ((gate_record_less, GATE_RECORD_WARNING), (raw_direct_less, RAW_DIRECT_WARNING)):
        stripped = strip(text if less is None else less)
        if stripped is not None:
            less = stripped
            said.append(warning)
    return less, said


def gate_matches(sources, allow_all=False, ports=(), version=None, kinds=None):
    """The matches (of ct original: the destination the agent meant) of the connections the sets of SOURCES
    [(prefix, with_dns)] let through (original_matches; KINDS: of those kinds of sets only), and the host's PORTS
    (pasta's forwards, the supervisor's relays: on its loopback addresses only); [""] (a match of everything) when
    ALLOW_ALL (every destination is allowed). VERSION 4 or 6: of that family only."""
    if allow_all:
        return [""]
    matches = original_matches(sources, version, kinds)
    if ports:
        port_set = nft_set(sorted({int(port) for port in ports}))
        for v, address in ((4, "ip daddr 127.0.0.1"), (6, "ip6 daddr ::1")):
            if version in (None, v):
                matches.append(f"ct original {address} meta l4proto tcp ct original proto-dst {port_set}")
    return matches


# Dial first (review of ARTEX r2, finding 1): the handshake with the proxy completed for every port of an allowed
# address, so a connect scan (nmap -sT) saw each one open - a closed port only reset after connect() succeeded - and a
# filtered one held a proxy connection for 30 s. Now the SYN of a connection to what an address range or an address and
# port let through (DIALED_KINDS; not HTTPS of an allowed name, a nameserver or a host port: the agent's own work, never
# a scan) goes to the chain "probe": the connection proxy dials the destination itself first (SynProbe: it sees the
# client's socket waiting in SYN_SENT), the supervisor puts the answer into the probe sets (ProbeResults), and the
# client's next SYN gets it (a connect scan's second one: within nmap's 100 ms, SynProbe.pace) - open: the redirect to
# the proxy (which uses the connection it dialed); closed: a reset (ECONNREFUSED); unreachable: ICMP host unreachable;
# no answer: dropped, as the target's own firewall does. Each answer is kept PROBE_SECONDS (the proxy's own dial
# corrects an open one that closed meanwhile).
DIALED_KINDS = ("nets", "tcp")
PROBE_STATES = ("open", "closed", "unreachable")
PROBE_VERDICTS = {"open": "accept", "closed": GATE_RESET, "unreachable": "reject with icmpx type host-unreachable"}
PROBE_SECONDS = {"open": 3600, "closed": 30, "unreachable": 30, "filtered": 30}
PROBE_SET_SIZE = 65536
# The probe sets: (address, protocol, port), each element with its own timeout. In the table when the SYN gate is.
PROBE_DECLARATIONS = tuple(f" set {set_name('probe', state, v)} {{ type ipv{v}_addr . inet_proto . inet_service; "
                           f"flags timeout; size {PROBE_SET_SIZE}; }}" for state in PROBE_STATES for v in (4, 6))
# The chain "probe" (before "proxied", which jumps to it): what the probe sets say, else dropped while the proxy dials.
PROBE_CHAIN = (" chain probe {",
               *(f"  meta nfproto ipv{v} meta l4proto tcp ct original {'ip' if v == 4 else 'ip6'} daddr . meta l4proto . "
                 f"ct original proto-dst @{set_name('probe', state, v)} {PROBE_VERDICTS[state]}"
                 for state in PROBE_STATES for v in (4, 6)),
               "  drop", " }")
# Dial first switched off for the rest of the run (the proxy cannot see the sockets, nft refused the probe sets): every
# connection the chain "proxied" lets through reaches the proxy at once, as before dial first.
PROBE_OFF = f"flush chain {SET_TABLE} probe\nadd rule {SET_TABLE} probe accept\n"


def gate_lines(sources, allow_all=False, ports=(), probe=False):
    """The rules (each with its verdict, no "add rule") of the connections the sets of SOURCES [(prefix, with_dns)] and
    the host's PORTS let through (gate_matches), for the chain "proxied" or "gate": `accept`, or with PROBE `jump probe`
    for what DIALED_KINDS (an address range, an address and port) or ALLOW_ALL let through - dial first. HTTPS of the
    allowed names, the nameservers and the host's ports come first and are accepted as they are."""
    if not probe:
        return [f"{match + ' ' if match else ''}accept" for match in gate_matches(sources, allow_all, ports)]
    direct = gate_matches(sources, False, ports, kinds=("https", "dns"))
    dialed = [""] if allow_all else original_matches(sources, kinds=DIALED_KINDS)
    return [f"{match} accept" for match in direct] + [f"{match + ' ' if match else ''}jump probe" for match in dialed]


def dial_first_named(entries):
    """[(address, port)] dial first never holds (proxy.json "llm" ENTRIES: --llm's server, by its addresses on its
    port, the loopback's left out): the model's connection is the run's own, never a scan's target - it passes at once
    (permanent elements of the probe sets: firewall_rules NAMED), and no dial or refused connection of the proxy closes
    it for PROBE_SECONDS (SynProbe, ProbeResults drop what is said of it)."""
    named = []
    for entry in entries if isinstance(entries, list) else []:
        port = entry.get("port") if isinstance(entry, dict) else None
        if not isinstance(port, int) or isinstance(port, bool) or not 0 < port < 65536:
            continue
        for address in entry.get("addresses") or []:
            try:
                ip = ipaddress.ip_address(str(address))
            except ValueError:
                continue
            if not ip.is_loopback and (str(ip), port) not in named:
                named.append((str(ip), port))
    return named


def probe_named(named):
    """nft commands that put NAMED ([(address, port)]: dial_first_named) into the open probe sets for good (no
    timeout): what the chain "probe" lets through at once."""
    lines = []
    for address, port in named:
        ip = ipaddress.ip_address(address)
        lines.append(f"add element {SET_TABLE} {set_name('probe', 'open', ip.version)} {{ {ip} . 6 . {int(port)} }}")
    return "".join(line + "\n" for line in lines)


def probe_script(results):
    """The nft commands that put RESULTS [(address, port, state)] (PROBE_STATES; the last one of a destination counts)
    into the probe sets, each for its PROBE_SECONDS: taken out of the other two first (added for a second and deleted:
    deleting an element that is not there fails the whole call)."""
    latest = {}
    for address, port, state in results:
        if state not in PROBE_STATES:
            raise ValueError(f"not a probe result: {state!r}")
        port = int(port)
        if not 0 < port < 65536:
            raise ValueError(f"not a port: {port}")
        latest[(ipaddress.ip_address(str(address)), port)] = state
    lines = []
    for (ip, port), state in latest.items():
        key = f"{ip} . {TCP_PROTOCOL} . {port}"
        for other in PROBE_STATES:
            name = f"{SET_TABLE} {set_name('probe', other, ip.version)}"
            lines += [f"add element {name} {{ {key} timeout 1s }}", f"delete element {name} {{ {key} }}"]
        lines.append(f"add element {SET_TABLE} {set_name('probe', state, ip.version)} "
                     f"{{ {key} timeout {PROBE_SECONDS[state]}s }}")
    return "".join(line + "\n" for line in lines)


PROBE_BATCH = 32            # answers in one call to nft (7 element changes each: far below ELEMENTS_PER_CALL)
PROBE_FLUSH_SECONDS = 0.005  # answers that come within this are put into the firewall together (nmap -sT: PROBE_LOOK)
PROBE_QUEUE = 65536         # answers waiting at most (one per destination: the latest)
PROBE_OFF_TEXT = ("dial first is off for the rest of this run ({why}): an allowed address's every port completes a "
                  "handshake with the proxy again, so a connect scan sees closed ports open - restart the run to have "
                  "it back")


class ProbeResults:
    """Dial first, the supervisor's side (PROBE_CHAIN): the proxy's answers (serve_asks "probed": {"address", "port",
    "state"}, SynProbe) into the firewall's probe sets - those that come within PROBE_FLUSH_SECONDS in one call to nft
    (probe_script, PROBE_BATCH at a time). A result opens nothing: the chain "probe" is reached only by what the run
    allows. Should nft refuse them, or the proxy say it cannot dial first ("probe-off"), the chain lets every such SYN
    through from then on (PROBE_OFF) - said once, on standard error and as a safeguard. NETWORK: the RuntimeNetwork
    (its apply_rules, or APPLY)."""

    def __init__(self, network, apply=None, wait=PROBE_FLUSH_SECONDS, named=()):
        self.apply = apply or network.apply_rules
        self.named = {(str(ipaddress.ip_address(a)), int(p)) for a, p in named}  # (dial_first_named: never put)
        self.wait, self.lock, self.wake = wait, threading.Lock(), threading.Event()
        self.queue, self.off, self.thread = {}, None, None

    def put(self, details):
        """One answer of the proxy; False when it is not taken (no answer, dial first off, too many waiting)."""
        if not isinstance(details, dict):
            return False
        port, state = details.get("port"), details.get("state")
        try:
            address = str(ipaddress.ip_address(str(details.get("address"))))
        except ValueError:
            return False
        if not isinstance(port, int) or isinstance(port, bool) or not 0 < port < 65536 or state not in PROBE_STATES:
            return False
        if (address, port) in self.named:
            return False
        with self.lock:
            if self.off is not None or (len(self.queue) >= PROBE_QUEUE and (address, port) not in self.queue):
                return False
            self.queue[(address, port)] = state
            if self.thread is None:
                self.thread = threading.Thread(target=self.run, name="dial-first", daemon=True)
                self.thread.start()
        self.wake.set()
        return True

    def run(self):
        while self.off is None:
            self.wake.wait()
            time.sleep(self.wait)
            self.wake.clear()
            self.flush()

    def flush(self):
        """Put what waits into the firewall; True when it was (or nothing waited)."""
        with self.lock:
            batch, self.queue = list(self.queue.items()), {}
        try:
            for at in range(0, len(batch), PROBE_BATCH):
                self.apply(probe_script([(a, p, state) for (a, p), state in batch[at:at + PROBE_BATCH]]))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self.switch_off(f"nft refused the answers: {nft_words(exc)}")
            return False
        return True

    def switch_off(self, why):
        """Dial first off for the rest of the run (WHY): the chain "probe" lets everything through. Said once."""
        with self.lock:
            if self.off is not None:
                return
            self.off, self.queue = printable_text(str(why), 200), {}
        self.wake.set()
        failed = None
        try:
            self.apply(PROBE_OFF)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            failed = nft_words(exc)
        text = PROBE_OFF_TEXT.format(why=self.off) if failed is None else \
            (f"dial first failed ({self.off}) and could not be switched off ({failed}): a connection to an allowed "
             "address and port a dial has not answered stays held - restart the run")
        with contextlib.suppress(Exception):
            print(f"agent-sandbox: warning: {text}", file=sys.stderr, flush=True)
        safeguard_event("guard", "dial first", text)


# pasta before 2025_01_21 (Ubuntu 24.04's passt 0.0~git20240220) answers a connection the host refuses with a TCP RST
# without the ACK flag, which a socket in SYN_SENT drops (RFC 9293 3.10.7.3; Linux tcp_rcv_synsent_state_process): the
# connection waits for its timeout instead of being refused - every closed port behind pasta looked filtered, dial
# first's dials of them too (CI 15/16 of 0.2.84, the ARTEX flow's nmap -sT). pasta's fix (passt db2c91ae: "tcp: Set ACK
# flag on *all* RST segments") is what this table does on pasta's network (config.json "pasta_rst"): a bare RST from
# the link gets the ACK flag before conntrack sees it (its acknowledgement number is already the SYN's). A table of its
# own, loaded after the firewall and best effort (pasta_rst_start); the first form nft takes (PASTA_RST_FORMS).
PASTA_RST_TABLE = "agent_sandbox_rst"
PASTA_RST_FORMS = ("rst | ack", "0x14")
PASTA_RST_WARNING = ("agent-sandbox: warning: nft refused the table that gives pasta's resets their ACK ({why}): with "
                     "a pasta before 2025_01_21 a closed port then looks filtered (no answer) instead of closed")


def pasta_rst_text(flags=PASTA_RST_FORMS[0]):
    """The nft table that sets the ACK flag (FLAGS: rst and ack, as one of PASTA_RST_FORMS) on a bare RST from the
    network, before conntrack (priority -300)."""
    return (f"table inet {PASTA_RST_TABLE} {{\n"
            " chain prerouting { type filter hook prerouting priority -300; policy accept;\n"
            f'  iifname != "lo" tcp flags & (fin | syn | rst | ack) == rst tcp flags set {flags}\n'
            " }\n}\n")


def load_pasta_rst(run=subprocess.run):
    """Load pasta_rst_text in the first form nft takes; None, else nft's words of the last refusal."""
    why = None
    for flags in PASTA_RST_FORMS:
        try:
            done = run(["nft", "-f", "-"], input=pasta_rst_text(flags), text=True, capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            return printable_text(str(exc), 200)
        if done.returncode == 0:
            return None
        why = printable_text(" ".join((done.stderr or done.stdout or f"exit {done.returncode}").split()), 200)
    return why


def pasta_rst_start(cfg, run=subprocess.run, err=None):
    """The supervisor's start, after the firewall: pasta_rst_text where the start asks for it (CFG "pasta_rst"); a
    refusal is said on standard error (ERR) and the run goes on."""
    if cfg.get("pasta_rst") is not True:
        return
    why = load_pasta_rst(run)
    if why is not None:
        print(PASTA_RST_WARNING.format(why=why), file=err or sys.stderr, flush=True)


def gate_parts(allow, relays=(), refused=(), probe=True):
    """(rules, sets) of the chains "gate" (what ALLOW and RELAYS allow now, gate_lines: dial first with PROBE) and
    "refused" (REFUSED)."""
    gate, deny = f"{SET_TABLE} gate", f"{SET_TABLE} refused"
    ports = [*allow.get("loopback", []), *relays]
    rules = [f"flush chain {gate}",
             *[f"add rule {gate} {line}" for line in gate_lines([("gate", False)], bool(allow.get("all")), ports, probe)],
             f"flush chain {deny}"]
    rules += [f"add rule {deny} meta nfproto ipv{v} meta l4proto tcp ct original {'ip' if v == 4 else 'ip6'} daddr . "
              f"meta l4proto . ct original proto-dst @{set_name('refused', 'tcp', v)} {GATE_RESET}" for v in (4, 6)]
    sets = {**allow_elements("gate", nets=allow.get("nets", []), https=allow.get("https", []),
                             tcp=allow.get("tcp", [])),
            **allow_elements("refused", tcp=refused)}
    return rules, sets


def peek_lines(parts, artex_uid=None):
    """The rules of the chain "peek" (jumped to from "proxied" after "refused"; firewall_rules' GATE "peek"): an HTTPS
    or HTTP connection of a part PARTS ({"agent": bool, "artex": bool}) says on reaches the proxy before anything is
    decided; one of a part it says off returns, to be held and asked "address only" at its SYN. ARTEX_UID: ARTEX's
    user (its sockets', artex.USER), None without ARTEX."""
    accept = f"meta l4proto tcp ct original proto-dst {nft_set(PEEK_PORTS)} accept"
    lines = []
    if artex_uid is not None and not parts.get("artex"):
        lines.append(f"meta skuid {int(artex_uid)} return")
    elif artex_uid is not None and not parts.get("agent"):
        lines.append(f"meta skuid {int(artex_uid)} {accept}")
    return lines + ([accept] if parts.get("agent") else [])


def peek_parts(parts, artex_uid=None):
    """(rules, sets) of the chain "peek" for PARTS (peek_lines)."""
    chain = f"{SET_TABLE} peek"
    return [f"flush chain {chain}", *[f"add rule {chain} {line}" for line in peek_lines(parts, artex_uid)]], {}


def peek_setup(network, cfg, proxy_config):
    """NETWORK's peek (RuntimeNetwork.set_peek) as the start set it: CFG's "peek" ({part: bool}; the launcher's
    syn_gate) where the firewall has the SYN gate, ARTEX's user from PROXY_CONFIG's "artex" (proxy.json); None each
    where the start has none."""
    peek = cfg.get("peek") if cfg.get("gate") and cfg.get("proxy") else None
    network.peek = {str(part): bool(on) for part, on in peek.items() if part in PEEK_DEFAULT} \
        if isinstance(peek, dict) else None
    artex = proxy_config.get("artex") if isinstance(proxy_config, dict) else None
    uid = artex.get("uid") if isinstance(artex, dict) else None
    network.artex_uid = uid if isinstance(uid, int) and not isinstance(uid, bool) else None


def gate_rules(allow, relays=(), refused=()):
    """nft commands that replace the chains "gate" (what ALLOW and RELAYS allow now, gate_matches) and "refused"
    (REFUSED: [(address, port)] the human denied: a reset) of a firewall with the SYN gate."""
    return replace_script(*gate_parts(allow, relays, refused))


RELAY_PORTS = 16          # host ports relayed at a time
RELAY_CONNECTIONS = 64    # open connections per relayed port


def relay_ports(request):
    """The host ports of REQUEST ("host_ports": a list of at most RELAY_PORTS ports), validated."""
    ports = request.get("host_ports", [])
    if not isinstance(ports, list) or len(ports) > RELAY_PORTS:
        raise ValueError(f"host_ports is a list of at most {RELAY_PORTS} ports")
    for port in ports:
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            raise ValueError(f"bad port {port!r}")
    return sorted(set(ports))


def relay_rules(ports, proxy_port=PROXY_PORT):
    """nft commands that send the agent's connections to the relayed host PORTS through the proxy (which checks
    them as it checks the ports forwarded at the start, pushes included); the relay chain is jumped to from the
    proxy chain, after the proxy's own connections returned."""
    lines = ["flush chain inet agent_sandbox relay"]
    for port in sorted(ports):
        lines.append(f"add rule inet agent_sandbox relay ip daddr 127.0.0.1 tcp dport {int(port)} redirect to :{int(proxy_port)}")
        lines.append(f"add rule inet agent_sandbox relay ip6 daddr ::1 tcp dport {int(port)} redirect to :{int(proxy_port)}")
    return "\n".join(lines) + "\n"


RELAY_GRACE = 30  # seconds a relayed connection waits for its other side once one side ended


def join_streams(first, second):
    """Copy both ways between the sockets FIRST and SECOND until both sides are done; closes them. As the proxy's
    relay: once one side ended, the other gets RELAY_GRACE quiet seconds to finish (a service that never closes
    does not keep the connection), and a connection quiet both ways for IDLE_TIMEOUT ends.

    Each side passes on what it gets at once (no_delay; a Unix socket has no such wait): a relay does not know where
    a message ends, and with Nagle's algorithm on its TCP side a second piece - a request's body after its head, an
    answer's after its headers, a stream's next token - waited for the peer's delayed ACK of the first: 40 ms each
    way (83 ms an exchange through a relayed host port instead of 2.5 ms)."""
    for sock in (first, second):
        no_delay(sock)
    try:
        relay(first, second, [0, 0], idle=IDLE_TIMEOUT, grace=RELAY_GRACE)
    finally:
        for sock in (first, second):
            with contextlib.suppress(OSError):
                sock.close()


class PortRelay:
    """The sandbox's end of a host port relayed during the run (`sandbox-ai net allow --allow-host-port PORT`):
    listens on 127.0.0.1:PORT (and [::1]:PORT) in the sandbox and joins each connection to the host relay's
    Unix socket in the run's control directory (DIRECTORY/relay-PORT.sock), which the host side (net.py) serves
    and which connects only to the host's 127.0.0.1:PORT. The agent cannot reach that directory.
    UPSTREAM (macOS, where that socket would not cross podman machine's shared folders): (address, port) of the
    Mac as the VM reaches it (gvproxy forwards it to the Mac's loopback), connected with HOST_RELAY_MARK; for the
    ports of the start (--allow-host-port, --llm) and those added during the run alike."""

    def __init__(self, port, directory, limit=RELAY_CONNECTIONS, listen_port=None, upstream=None):
        # LISTEN_PORT differs from PORT only in tests, where the host's port and the sandbox's share one network.
        self.port, self.path, self.limit = int(port), Path(directory) / f"relay-{int(port)}.sock", limit
        self.upstream = upstream
        self.listen_port = int(listen_port or port)
        self.slots = threading.BoundedSemaphore(limit)
        # ALLOWED (port -> bool, RuntimeNetwork.relay_allowed): whether the kill switch lets a connection through now;
        # ACTIVE: the open connections' sockets, which cut() closes.
        self.allowed, self.active, self.active_lock = None, set(), threading.Lock()
        self.listeners = []
        for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
            listener = socket.socket(family, socket.SOCK_STREAM)
            try:
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                if family == socket.AF_INET6:
                    listener.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                listener.bind((address, self.listen_port))
                listener.listen(32)
            except OSError as exc:
                listener.close()
                if family == socket.AF_INET6 and self.listeners and exc.errno in (errno.EADDRNOTAVAIL, errno.EAFNOSUPPORT):
                    continue  # no IPv6 loopback in this sandbox: IPv4 is enough (taken by the agent is refused below)
                self.close()
                raise ValueError(f"port {self.port} cannot be relayed: {exc.strerror or exc} (something in the "
                                 "sandbox may listen on it already)") from None
            self.listeners.append(listener)
        for listener in self.listeners:
            threading.Thread(target=self.serve, args=(listener,), daemon=True).start()

    def serve(self, listener):
        while True:
            try:
                connection, _ = listener.accept()
            except OSError as exc:
                if accept_transient(exc):
                    continue
                return  # closed: the relay was revoked or the run ends
            if not self.slots.acquire(blocking=False):
                connection.close()  # RELAY_CONNECTIONS open already
                continue
            try:
                threading.Thread(target=self.handle, args=(connection,), daemon=True).start()
            except RuntimeError:  # no thread to be had (the sandbox's process limit): this connection only
                connection.close()
                self.slots.release()
                time.sleep(0.1)

    def handle(self, connection):
        upstream = None
        try:
            with self.active_lock:
                self.active.add(connection)
            # Asked once the connection is listed: a cut made meanwhile closes it (cut), one made before refuses it here.
            if self.allowed is not None and not self.allowed(self.port):
                with contextlib.suppress(OSError):
                    connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                connection.close()  # the kill switch holds: refused at once
                return
            upstream = socket.socket(socket.AF_UNIX if self.upstream is None else socket.AF_INET, socket.SOCK_STREAM)
            with self.active_lock:
                self.active.add(upstream)
            try:
                upstream.settimeout(10)
                if self.upstream is None:
                    upstream.connect(str(self.path))
                else:
                    upstream.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_MARK", 36), HOST_RELAY_MARK)
                    upstream.connect(tuple(self.upstream))
                upstream.settimeout(None)
            except OSError:
                upstream.close()
                connection.close()  # the host relay ended (revoked, or its port is not served)
                return
            join_streams(connection, upstream)
        finally:
            with self.active_lock:
                self.active.discard(connection)
                self.active.discard(upstream)
            self.slots.release()

    def cut(self):
        """The kill switch forbids this port now: every open connection ends (reset, both sides), at once."""
        with self.active_lock:
            sockets = list(self.active)
        for sock in sockets:
            with contextlib.suppress(OSError):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            with contextlib.suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)

    def close(self):
        for listener in self.listeners:
            with contextlib.suppress(OSError):
                listener.shutdown(socket.SHUT_RDWR)
            with contextlib.suppress(OSError):
                listener.close()
        self.listeners = []


def runtime_change(state, request):
    """STATE after REQUEST ({"op": "allow"|"revoke", "nets", "https", "tcp", "dns", "udp"}); every value validated."""
    if request.get("op") not in ("allow", "revoke"):
        raise ValueError("op must be allow or revoke")
    nets = {str(ipaddress.ip_network(str(v), strict=False)) for v in request.get("nets", [])}
    https = {str(ipaddress.ip_network(str(v), strict=False)) for v in request.get("https", [])}
    tcp = set()
    for address, port in request.get("tcp", []):
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            raise ValueError(f"bad port {port!r}")
        tcp.add((str(ipaddress.ip_address(str(address))), port))
    dns = request.get("dns", [])
    if not isinstance(dns, list) or len(dns) > 8:
        raise ValueError("dns is a list of at most 8 nameserver addresses")
    dns = {str(ipaddress.ip_address(str(v))) for v in dns}
    if any("%" in value for value in nets | https | dns | {a for a, _ in tcp}):
        raise ValueError("scope IDs are not accepted")
    udp = request.get("udp", [])
    if not isinstance(udp, list) or len(udp) > UDP_RELAY_PAIRS:
        raise ValueError(f"udp is a list of at most {UDP_RELAY_PAIRS} [address, port] pairs")
    udp = set(udp_pairs(udp))
    change = {"nets": nets, "https": https, "tcp": tcp, "dns": dns, "udp": udp}
    state = {"dns": set(), **({"udp": set()} if udp else {}), **state}  # (UDP pairs: a state that has them, or gets)
    if request["op"] == "allow":
        return {key: state[key] | change.get(key, set()) for key in state}
    return {key: state[key] - change.get(key, set()) for key in state}


def merged_allow(base, state, no_ssh=(), udp_ports=None):
    """The proxy's allow-list: the launcher's plus what was allowed during the run. UDP_PORTS ({pair: loopback port}):
    the UDP relay's ports of the pairs (RuntimeNetwork.udp_map): its "udp" (none: the start's own)."""
    allow = dict(base)
    allow["nets"] = [*base.get("nets", []), *sorted(state["nets"])]
    allow["https"] = [*base.get("https", []), *sorted(state["https"])]
    # (The nameservers of `net allow --dns` are not listed: only the DNS stub asks them, see runtime_rules.)
    allow["tcp"] = [*base.get("tcp", []), *[[a, p] for a, p in sorted(state["tcp"])]]
    # Explicit destinations may also take SSH, as at the start (--allow, --allow-tcp); approved ones
    # (NO_SSH) may not.
    allow["ssh"] = sorted(state["nets"])
    allow["ssh_tcp"] = [[a, p] for a, p in sorted(state["tcp"]) if (a, p) not in set(no_ssh)]  # that port only
    if udp_ports is not None:
        allow["udp"] = udp_relay_entries(udp_ports)
    return allow


def write_new(path, text, mode, owner=None):
    """Write PATH by replacing it with a new file; the temporary file is created exclusively and never
    through a symlink (the directory may be writable by a less trusted user, such as the proxy's). OWNER: (uid,
    gid) given to the file before it takes PATH's place (its reader is never shown a file it cannot read)."""
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}")
    with contextlib.suppress(FileNotFoundError):
        os.unlink(temporary)
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, mode)
    try:
        if owner is not None:
            os.fchown(fd, *owner)
        os.fchmod(fd, mode)  # whatever the umask
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


NFT_SECONDS = 30  # one firewall change during the run, at most


# --- an open TCP flow ended without the connection proxy: the kernel's connection tracking (ctnetlink) ----------------
#
# Without the proxy the agent's TCP goes out directly, and the firewall lets an established flow pass (`ct state
# established meta l4proto tcp accept`): a revoke alone closes what it takes back for new connections only. So
# RuntimeNetwork.change deletes the conntrack entries of the run's TCP flows to what it took back (end_tcp_flows, in the
# sandbox's own network namespace, where the supervisor runs nft): the flow's next packet is a new one to the firewall,
# meets the allow-lists again and, no longer allowed, is answered with a reset (FLOW_RESET, the output chain's end) - the
# agent's socket ends at once, as the proxy's close_revoked ends the connections it carries.
NETLINK_NETFILTER = 12
CT_GET, CT_DELETE = (1 << 8) | 1, (1 << 8) | 2  # NFNL_SUBSYS_CTNETLINK << 8 | IPCTNL_MSG_CT_GET, IPCTNL_MSG_CT_DELETE
NLMSG_ERROR, NLMSG_DONE = 2, 3
NLM_F_REQUEST, NLM_F_ACK, NLM_F_DUMP = 0x1, 0x4, 0x300
NLA_F_NESTED, NLA_TYPE_MASK = 0x8000, 0x3fff
CTA_TUPLE_ORIG, CTA_ZONE, CTA_TUPLE_IP, CTA_TUPLE_PROTO = 1, 18, 1, 2
CTA_IP_DST = {socket.AF_INET: (2, 4), socket.AF_INET6: (4, 16)}  # family: (attribute, length of the address)
CTA_PROTO_NUM, CTA_PROTO_DST_PORT = 1, 3
FLOW_SECONDS = 5  # one answer of the kernel, at most
# The output chain's last rule without the proxy: a TCP packet that is no SYN and that nothing accepted - a flow whose
# conntrack entry a revoke deleted - gets a reset; a dropped one would leave the agent's socket waiting for minutes.
FLOW_RESET = "tcp flags & syn != syn reject with tcp reset"


def netlink_attributes(data):
    """{type: value} of the netlink attributes in DATA (the nested flag masked off; the first of a type)."""
    found, at = {}, 0
    while at + 4 <= len(data):
        length, kind = struct.unpack_from("=HH", data, at)
        if length < 4 or at + length > len(data):
            break
        found.setdefault(kind & NLA_TYPE_MASK, data[at + 4:at + length])
        at += (length + 3) & ~3
    return found


def netlink_attribute(kind, value):
    return struct.pack("=HH", 4 + len(value), kind) + value + b"\0" * (-len(value) % 4)


def netlink_messages(data):
    """(type, sequence number, payload) of each netlink message in DATA."""
    at = 0
    while at + 16 <= len(data):
        length, kind, _, seq, _ = struct.unpack_from("=IHHII", data, at)
        if length < 16 or at + length > len(data):
            break
        yield kind, seq, data[at + 16:at + length]
        at += (length + 3) & ~3


def conntrack_tcp_flow(payload):
    """(family, destination address, destination port, CTA_TUPLE_ORIG's value, CTA_ZONE's value or None) of the
    conntrack entry in PAYLOAD (its nfgenmsg and attributes), by its original direction; None for one that is not TCP."""
    if len(payload) < 4 or payload[0] not in CTA_IP_DST:
        return None
    top = netlink_attributes(payload[4:])
    original = top.get(CTA_TUPLE_ORIG)
    if original is None:
        return None
    parts = netlink_attributes(original)
    kind, size = CTA_IP_DST[payload[0]]
    address = netlink_attributes(parts.get(CTA_TUPLE_IP, b"")).get(kind)
    proto = netlink_attributes(parts.get(CTA_TUPLE_PROTO, b""))
    port = proto.get(CTA_PROTO_DST_PORT)
    if proto.get(CTA_PROTO_NUM) != b"\x06" or address is None or len(address) != size or port is None or len(port) != 2:
        return None
    return payload[0], ipaddress.ip_address(address), struct.unpack("!H", port)[0], original, top.get(CTA_ZONE)


def end_tcp_flows(gone, open_socket=None):
    """Delete the conntrack entries of the open TCP flows to GONE ({"nets": networks, "https": networks on port 443,
    "tcp": {(address, port)}}, what a revoke took back); how many it deleted. OPEN_SOCKET: a NETLINK_NETFILTER socket
    (tests). OSError when the kernel refuses (no ctnetlink, no CAP_NET_ADMIN in the namespace): nothing is said to
    have ended then."""
    nets = [ipaddress.ip_network(net) for net in gone.get("nets", ())]
    https = [ipaddress.ip_network(net) for net in gone.get("https", ())]
    pairs = {(str(address), int(port)) for address, port in gone.get("tcp", ())}

    def taken_back(address, port):
        return (str(address), port) in pairs or any(address in net for net in nets) or \
            (port == 443 and any(address in net for net in https))
    if open_socket is None:
        sock = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, NETLINK_NETFILTER)
        try:
            sock.bind((0, 0))
        except OSError:
            sock.close()
            raise
    else:
        sock = open_socket()
    sequence = [0]

    def request(kind, flags, family, attributes=b""):
        sequence[0] += 1
        body = struct.pack("=BBH", family, 0, 0) + attributes
        sock.send(struct.pack("=IHHII", 16 + len(body), kind, NLM_F_REQUEST | flags, sequence[0], 0) + body)
        return sequence[0]

    def replies(number):
        """The payloads of the kernel's answer to request NUMBER, up to its end (done, an acknowledgement)."""
        while True:
            data = sock.recv(1 << 16)
            if not data:
                raise OSError(errno.EIO, "the kernel's netlink socket closed")
            for kind, seq, payload in netlink_messages(data):
                if seq != number:
                    continue
                if kind == NLMSG_DONE:
                    return
                if kind == NLMSG_ERROR:
                    code = -struct.unpack_from("=i", payload)[0] if len(payload) >= 4 else errno.EIO
                    if code:
                        raise OSError(code, os.strerror(code))
                    return
                yield payload
    with contextlib.closing(sock):
        sock.settimeout(FLOW_SECONDS)
        flows = [flow for flow in map(conntrack_tcp_flow, replies(request(CT_GET, NLM_F_DUMP, socket.AF_UNSPEC)))
                 if flow is not None and taken_back(flow[1], flow[2])]
        ended = 0
        for family, _, _, original, zone in flows:
            attributes = netlink_attribute(CTA_TUPLE_ORIG | NLA_F_NESTED, original) + \
                (netlink_attribute(CTA_ZONE, zone) if zone is not None else b"")
            try:
                for _ in replies(request(CT_DELETE, NLM_F_ACK, family, attributes)):
                    pass
            except OSError as exc:
                if exc.errno != errno.ENOENT:  # (one that ended meanwhile: gone already)
                    raise
                continue
            ended += 1
        return ended
