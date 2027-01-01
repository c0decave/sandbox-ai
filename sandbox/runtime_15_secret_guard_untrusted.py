# Part 15 of 16 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
# --- the secret guard: secrets in what the sandbox sends (egress DLP) ----------------------------------------------
#
# Every request the proxy opens is searched for the secrets the run was handed in plain text (--secret-env, --env
# values with a secret's name, a Git token without --token-proxy, the variables of its MCP servers, a login given
# into the sandbox) - registered like canary tokens: the same forms (plain, URL-, base64-, hex-, JSON-encoded), also
# inside a gzip body and across two parts of one - and for the token shapes of the privacy check (GitHub, AWS,
# Google, OpenAI ... keys, private keys), which tell a secret the agent read from a file. proxy.json's "secrets"
# (secret_guard.py writes it) says what the run does about one that goes to a host it was not given for: report
# (the default), ask, or block; a ruleset's "secrets" section and the security mode can only tighten that.
#
# A request to the run's own model provider is the agent's conversation: a secret in its body entered the model's
# context. That is recorded and never held, and nothing the agent sees or sends is ever changed.
#
# Without a hold (report) a body is searched after it went out, while the server works on its answer: the request
# is not slowed down. Where the run asks or blocks, the first RULE_BODY_LIMIT bytes of a body are read and searched
# before anything of the request reaches the server; a longer body is searched as it passes (blocked: cut off where
# the secret comes; asked: recorded, not held).
#
# No record, question, refusal or log line holds a value: names, kinds and encodings only.

SECRET_RULESET = "secret-guard"  # the "ruleset" of its questions and records; their "rule" names what was found
SECRET_DECISIONS = ("report", "ask", "block")  # in rising strictness
SECRET_DEFAULTS = {"on_send": "report", "on_shape": "report"}  # a known value; a token shape
SECRET_KEYS = frozenset(SECRET_DEFAULTS)
SECRET_FOUND = 8         # findings a request's record and a question name; more are counted
SECRET_MATCHES = 64      # matches of one shape looked at in one piece of a body
SECRET_PLAIN_BEHIND = 4 << 20  # bytes of a packed body the canary search may unpack before the guard takes any (SecretPlain)
SECRET_SEEN = 4096       # findings the guard remembers having said (a conversation carries its secrets every turn)
SECRET_OVERLAP = 512     # bytes of a piece searched again with the next: a token across two pieces is found
SECRET_ADDED = "secrets-added.json"  # in PROXY_RUN: values registered during the run (a login given into the sandbox)
SECRET_ADDED_LIMIT = 64
SECRET_WHAT = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}")  # a shape's id or a value's (env:NAME, git-token:HOST)
SECRET_HOST = LazyRegex(r"\*|(?:\*\.)?[a-z0-9_](?:[a-z0-9_.-]{0,251}[a-z0-9_])?")
SECRET_STRIDE = 16       # a known value of at least SECRET_STRIDE + 3 bytes is told by four bytes at every 16th place
# "a" for every character of base64 (either alphabet), " " for any other byte: a run of base64 is a run of "a"
SECRET_BASE64_MARKS = bytes(97 if chr(byte) in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/-_"
                            else 32 for byte in range(256))
SECRET_BASE64_RUN = b"a" * 24  # the shortest run that is decoded
SECRET_BASE64_BREAKS = (b"\n", b"\r\n", b"\\n", b"\\r\\n")  # a line break inside wrapped base64, also as JSON has it
SECRET_URLSAFE = bytes.maketrans(b"-_", b"+/")
SECRET_PLACES = {"url": "URL", "header": "headers", "body": "body"}
SECRET_LEARNED = 32      # shape matches whose base64 forms the logs mask (a body logged as base64, a file in a field)
_secrets_added = {"stamp": None, "entries": []}


def secret_settings(value):
    """VALUE (a ruleset's "secrets" section) checked and as it is kept; ValueError says what it takes."""
    if not isinstance(value, dict) or not value or set(value) - SECRET_KEYS or \
            any(not isinstance(item, str) or item not in SECRET_DECISIONS for item in value.values()):
        raise ValueError(f'"secrets" takes "on_send" and "on_shape" ({", ".join(SECRET_DECISIONS)}): what a secret '
                         'the run was given, and what looks like a credential, does on its way to another host')
    return dict(value)


def secret_decisions(sections, base=None):
    """The secret guard's settings of a run: BASE (default SECRET_DEFAULTS) with every one of SECTIONS ([(who,
    "secrets" section)], the rulesets' and the mode's) weighed in - the strictest wins, so that no ruleset widens
    another; "by": who decided each key that is not the default's."""
    result, by = dict(base or SECRET_DEFAULTS), {}
    for who, section in sections:
        for key, value in section.items() if isinstance(section, dict) else ():
            if key in SECRET_KEYS and isinstance(value, str) and value in SECRET_DECISIONS and \
                    SECRET_DECISIONS.index(value) > SECRET_DECISIONS.index(result[key]):
                result[key], by[key] = value, str(who)
    return {**result, "by": by}


def secret_host(origin):
    """The host of ORIGIN (the server as the proxy verified it: its name, else address[:port]) as the guard compares
    and names it: lower case, an address in one form, no port."""
    origin = str(origin or "")
    if is_address_origin(origin):
        address = origin.rsplit(":", 1)[0].strip("[]") if origin.count(":") == 1 or origin.startswith("[") else origin
        with contextlib.suppress(ValueError):
            return str(ipaddress.ip_address(address.strip("[]")))
    return origin.lower().rstrip(".")


def secret_host_matches(host, pattern):
    """HOST is the one PATTERN names: * (any), a name, or *.DOMAIN (every name below it)."""
    return pattern == "*" or host == pattern or (pattern.startswith("*.") and host.endswith(pattern[1:]))


def secret_spec(text):
    """(what, host) of an allow-list entry WHAT@HOST, or None: WHAT a shape's id, a value's, or *; HOST a name,
    *.DOMAIN or *."""
    what, at, host = text.rpartition("@") if isinstance(text, str) else ("", "", "")
    if at and (what == "*" or SECRET_WHAT.fullmatch(what)) and SECRET_HOST.fullmatch(host) and len(host) <= 253:
        return what, host
    return None


def secret_phrase(finding):
    """A finding in words: a known value by its label ("the value of NAME (--secret-env)", "the Git token for HOST
    (--git-token-env)"), a shape as "what looks like a GitHub token". Never the value. (No label says "--option
    NAME": the logs' redaction takes the word after an option named like a secret for its value.)"""
    label = str(finding.get("label") or finding.get("id") or "a secret")
    if finding.get("kind") == "value":
        return label
    article = "" if label.endswith("material") else "an " if label[:1] in "AEIOaeio" or label.startswith("npm") \
        else "a "
    return f"what looks like {article}{label}"


def secret_reason(findings, host):
    """Why the guard holds a request with FINDINGS on its way to HOST: where in the request each is, how it was
    encoded (nothing for plain text), and what it is."""
    said = []
    for finding in findings[:SECRET_FOUND]:
        encoding = "+".join(part for part in str(finding.get("encoding") or "").split("+") if part and part != "plain")
        text = f"in its {SECRET_PLACES.get(finding.get('where'), 'body')}" + (f" ({encoding})" if encoding else "") \
            + f" {secret_phrase(finding)}"
        if text not in said:
            said.append(text)
    given = all(finding.get("kind") == "value" for finding in findings)
    return "secret guard: this request carries " + (said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and "
                                                    + said[-1]) + \
        (f", which was not given for {host}" if given else f", on its way to {host}")


def secret_specs(findings, host):
    """The allow-list entries that would let FINDINGS pass to HOST."""
    return list(dict.fromkeys(f"{finding['id']}@{host}" for finding in findings))[:SECRET_FOUND]


def secret_allow_hint(findings, host):
    specs = secret_specs(findings, host)
    return ("to allow it: " + " ".join(f"--allow-send {spec}" for spec in specs) + " (one start) or sandbox-ai "
            "secret-guard allow " + " ".join(specs) + " (every run of the project)")


class SecretRefused(Exception):
    """A request the secret guard refuses: nothing more of it reaches the server."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class SecretMatcher(CanaryMatcher):
    """The run's known values in the forms the launcher listed (FORMS [[text, value id, encoding]], as a canary's
    tokens). Every value in DATA is told, not only the first; and fast, however many there are: a form of at least
    SECRET_STRIDE + 3 bytes, wherever it lies, covers one of the places 0, 16, 32 ... of DATA with four of its first
    19 bytes - so the four bytes at every 16th place are looked up in the set of those (GRAMS: one pass, 2 ms for a
    mebibyte), and only a piece where one is there is searched for the forms themselves (half a millisecond per
    form and mebibyte, as shorter forms always are). The canaries' one expression of all forms takes 20 ms for a
    mebibyte with five values."""

    def __init__(self, forms=()):
        super().__init__(forms)
        self.by_value, self.plain, grams = {}, {}, set()
        for needle, entry in self.forms.items():
            sampled = len(needle) >= SECRET_STRIDE + 3
            self.by_value.setdefault(entry["canary"], []).append((needle, entry["encoding"], sampled))
            if entry["encoding"] == "plain":
                self.plain[entry["canary"]] = needle
            if sampled:
                grams |= {int.from_bytes(needle[offset:offset + 4], sys.byteorder) for offset in range(SECRET_STRIDE)}
        self.grams = frozenset(grams)

    def every(self, data):
        """{value id: encoding} of the values in DATA (bytes): each by the first of its forms that is there."""
        whole = len(data) & ~3
        sampled = bool(self.grams) and not self.grams.isdisjoint(memoryview(data)[:whole].cast("I")[::4])
        found = {}
        for ident, forms in self.by_value.items():
            for needle, encoding, by_sample in forms:
                if (sampled or not by_sample) and needle in data:
                    found[ident] = encoding
                    break
        return found

    def known(self, text):
        """TEXT (what a shape matched) is one of the run's values itself: told as that value, not as a shape."""
        return any(value in text or text in value for value in self.plain.values())


def secret_pivot(anchor, taken):
    """The place in ANCHOR (text) of its rarest character in ordinary traffic - "_", then "-", other punctuation,
    capitals and digits, small letters, a blank last - and among equals one that is a pivot already (TAKEN), else the
    last."""
    def rarity(char):
        return 0 if char == "_" else 1 if char == "-" else 5 if char == " " else 4 if char.islower() else \
            3 if char.isalnum() else 2
    best = min(map(rarity, anchor))
    places = [index for index, char in enumerate(anchor) if rarity(char) == best]
    return next((index for index in places if anchor[index] in taken), places[-1])


class SecretShapes:
    """The token shapes ([{"id", "regex", "label", "anchors", "hosts", "tail"}], the privacy check's): each is looked
    for only where one of its anchors is (a literal every match begins with); a shape without anchors is searched
    whole. The anchors are found by their rarest character (secret_pivot): one expression per such character - the
    character, then which anchor lies around it - which the expression engine runs as a search for one byte, 0.5 ms
    for a mebibyte, instead of the shapes' own expressions tried at every position (100 ms). "tail": what follows
    the anchor in every match (an expression: sixteen characters of a token, say), so that a look-alike in ordinary
    text (sk-learn, hf_hub) is dropped there and then."""

    def __init__(self, shapes=()):
        self.shapes, self.anchors, self.slow, self.pivots, tails = {}, {}, [], [], {}
        for shape in shapes if isinstance(shapes, list) else []:
            ident, regex = (shape.get("id"), shape.get("regex")) if isinstance(shape, dict) else (None, None)
            if not isinstance(ident, str) or not SECRET_WHAT.fullmatch(ident) or not isinstance(regex, str) or \
                    ident in self.shapes:
                continue
            try:
                pattern = re.compile(regex.encode())
            except (re.error, RecursionError, OverflowError, UnicodeError):
                continue
            anchors, hosts = (shape.get(key) if isinstance(shape.get(key), list) else [] for key in ("anchors", "hosts"))
            anchors = [anchor.encode() for anchor in anchors if isinstance(anchor, str) and len(anchor) >= 2]
            hosts = [host for host in hosts if isinstance(host, str) and SECRET_HOST.fullmatch(host)]
            label = shape.get("label") if isinstance(shape.get("label"), str) else ident
            self.shapes[ident] = {"label": printable_text(label, 80), "hosts": hosts}
            tail = shape.get("tail") if isinstance(shape.get("tail"), str) and len(shape["tail"]) <= 200 else ""
            with contextlib.suppress(re.error, RecursionError, OverflowError):
                re.compile(tail)
                tails.setdefault(ident, tail)
            for anchor in anchors:
                self.anchors.setdefault(anchor, []).append((ident, pattern))
            if not anchors:
                self.slow.append((ident, pattern))
        by_pivot = {}
        for anchor in self.anchors:
            text = anchor.decode("latin-1")
            place = secret_pivot(text, by_pivot)
            by_pivot.setdefault(text[place], []).append((anchor, place))
        def ahead(anchor, place):
            """What lies ahead of the pivot where ANCHOR is: its rest, and what every shape of it goes on with (only
            where all of them say so: one without a tail is looked at wherever the anchor is)."""
            known = [tails.get(ident, "") for ident, _ in self.anchors[anchor]]
            after = f"(?:{'|'.join(f'(?:{tail})' for tail in dict.fromkeys(known))})" if all(known) else ""
            return re.escape(anchor[place + 1:].decode("latin-1")) + after
        for pivot, anchors in by_pivot.items():
            # the pivot, then one empty group per anchor: the text before the pivot behind it, the rest ahead
            choices = "|".join(f"(?<={re.escape(anchor[:place + 1].decode('latin-1'))})"
                               f"(?={ahead(anchor, place)})()" for anchor, place in anchors)
            self.pivots.append((re.compile(f"{re.escape(pivot)}(?:{choices})".encode("latin-1")),
                                [(place, self.anchors[anchor]) for anchor, place in anchors]))

    def __bool__(self):
        return bool(self.shapes)

    def every(self, data):
        """[(shape id, the bytes it matched)] in DATA, at most SECRET_MATCHES for a pivot."""
        found = []
        for expression, anchors in self.pivots:
            tried, after = 0, {}
            for hit in expression.finditer(data):
                place, shapes = anchors[hit.lastindex - 1]
                for ident, pattern in shapes:
                    if hit.start() - place >= after.get(ident, 0):  # (not inside what the shape matched before)
                        match = pattern.match(data, hit.start() - place)
                        if match:
                            found.append((ident, match.group()))
                            after[ident] = match.end()
                            tried += 1
                if tried >= SECRET_MATCHES:
                    break
        for ident, pattern in self.slow:
            found += [(ident, match.group()) for match in itertools.islice(pattern.finditer(data), SECRET_MATCHES)]
        return found


class SecretBase64:
    """The base64 runs of a body, decoded as its pieces pass: a file in a JSON field (GitHub's contents API), a data
    URL, an attachment. A run that goes on in the next piece is decoded on from where it stopped, and so is wrapped
    base64 across its line breaks."""

    def __init__(self):
        self.open, self.carry, self.tail = False, b"", b""

    def decode(self, out, text, last):
        """The decoded bytes of TEXT (base64 of a run, whole groups unless LAST) appended to OUT, with the end of
        what was decoded of the run before them (a token across two pieces)."""
        text = text.translate(SECRET_URLSAFE)
        if last:
            text = text[:len(text) - 1] if len(text) % 4 == 1 else text
            text += b"=" * (-len(text) % 4)
        try:
            decoded = base64.b64decode(text) if text else b""
        except (binascii.Error, ValueError):
            decoded = b""
        if decoded:
            out.append(self.tail + decoded)
            self.tail = (self.tail + decoded)[-SECRET_OVERLAP:]

    def feed(self, data):
        """[decoded bytes] of the base64 runs in DATA, the next piece of the body."""
        out, start, marks = [], 0, data.translate(SECRET_BASE64_MARKS)
        if self.open:
            start = marks.find(b" ")
            start = len(data) if start < 0 else start
            text = self.carry + data[:start]
            if start == len(data):  # the run goes on
                whole = len(text) - len(text) % 4
                self.decode(out, text[:whole], False)
                self.carry = text[whole:]
                return out
            self.decode(out, text, True)
            self.open, self.carry, self.tail = False, b"", b""
        end = max(len(marks.rstrip(b"a")), start)  # (where a run at the end begins: it may go on)
        before, aligned = None, False

        def goes_on(position):
            """(where the run at POSITION really begins, whether it goes on from the run before across a line break).
            A line break as JSON has it ends in a letter (the n of \\n), which is no part of the run."""
            gap = data[before:position] if aligned else None
            if gap in (b"\\", b"\\r\\") and data[position:position + 1] == b"n":
                return position + 1, True
            return position, gap in SECRET_BASE64_BREAKS
        position = marks.find(SECRET_BASE64_RUN, start, end)
        while position >= 0:
            stop = marks.find(b" ", position, end)
            stop = end if stop < 0 else stop
            position, joined = goes_on(position)
            if not joined:
                self.tail = b""
            self.decode(out, data[position:stop], True)
            before, aligned = stop, (stop - position) % 4 == 0
            position = marks.find(SECRET_BASE64_RUN, stop, end)
        if end < len(data):
            end, joined = goes_on(end)
            if not joined:
                self.tail = b""
            text = data[end:]
            whole = len(text) - len(text) % 4
            self.decode(out, text[:whole], False)
            self.open, self.carry = True, text[whole:]
        else:
            self.tail = b""
        return out


class SecretGuard:
    """What the proxy looks for in a run's requests and what it does about a finding: proxy.json's "secrets" -
    {"on_send", "on_shape", "values": [{"id", "label", "hosts", "shape"}], "forms": [[text, value id, encoding]],
    "shapes": [...], "allow": ["WHAT@HOST"], "providers": [host]}. A finding is {"id", "kind": "value"|"shape",
    "label", "where": "url"|"header"|"body"[, "encoding"]} and, for the guard's own use, "key": what tells it from
    another finding of its kind (never recorded)."""

    def __init__(self, config, added=None):
        config = config if isinstance(config, dict) else {}
        self.settings = {key: config[key] if isinstance(config.get(key), str) and config[key] in SECRET_DECISIONS
                         else default for key, default in SECRET_DEFAULTS.items()}
        self.values = {}
        for entry in config.get("values") if isinstance(config.get("values"), list) else []:
            ident = entry.get("id") if isinstance(entry, dict) else None
            if isinstance(ident, str) and SECRET_WHAT.fullmatch(ident):
                self.values[ident] = {
                    "label": printable_text(entry["label"], 120) if isinstance(entry.get("label"), str) else ident,
                    "hosts": [host for host in entry.get("hosts") or [] if isinstance(host, str)
                              and SECRET_HOST.fullmatch(host)] if isinstance(entry.get("hosts"), list) else [],
                    "shape": entry.get("shape") if isinstance(entry.get("shape"), str) else None}
        self.base_forms = config.get("forms") if isinstance(config.get("forms"), list) else []
        self.base_values = dict(self.values)
        self.matcher = SecretMatcher(self.base_forms)
        self.shapes = SecretShapes(config.get("shapes"))
        self.allow = [spec for spec in map(secret_spec, config.get("allow") if isinstance(config.get("allow"), list)
                                           else []) if spec]
        self.providers = {host.lower().rstrip(".") for host in config.get("providers") or []
                          if isinstance(host, str)} if isinstance(config.get("providers"), list) else set()
        self.seen, self.salt, self.lock = collections.OrderedDict(), secrets.token_bytes(16), threading.Lock()
        self.added_file, self.added_entries = added, None
        self.redactions, self.learned = None, collections.OrderedDict()

    @property
    def active(self):
        self.refresh()
        return bool(self.matcher or self.shapes)

    @property
    def strictest(self):
        """The strictest thing this run does about a finding: without a hold (report) bodies are searched after
        they went out."""
        kinds = [self.settings["on_send"]] * bool(self.matcher) + [self.settings["on_shape"]] * bool(self.shapes)
        return max(kinds, key=SECRET_DECISIONS.index, default="report")

    def refresh(self):
        """The values registered during the run (added_secret_values: a login the human gave into the sandbox) taken
        in when their file changed."""
        if self.added_file is None:
            return
        entries = added_secret_values(self.added_file)
        if entries is self.added_entries:
            return
        with self.lock:
            self.added_entries = entries
            values, forms = dict(self.base_values), list(self.base_forms)
            for entry in entries:
                values[entry["id"]] = {"label": entry["label"], "hosts": entry["hosts"], "shape": None}
                forms += [[text, entry["id"], encoding] for text, encoding in entry["forms"]]
            self.values, self.matcher, self.redactions = values, SecretMatcher(forms), None

    def context(self, host):
        """HOST is the run's own model provider: a secret in a request to it entered the model's context."""
        return host_matches(host, self.providers)

    def allowed(self, finding, host, provider=False):
        """FINDING on its way to HOST is none: the human allowed it (the allow-list), the value was given for that
        host, or the token is where its own service takes its login (a GitHub token in a header to github.com) -
        anywhere in a request to the run's own PROVIDER (its login's refresh carries its tokens in the body)."""
        ident, where = finding["id"], finding["where"]
        if any((what == "*" or what == ident) and secret_host_matches(host, pattern) for what, pattern in self.allow):
            return True
        shape = ident
        if finding["kind"] == "value":
            value = self.values.get(ident) or {}
            if any(secret_host_matches(host, pattern) for pattern in value.get("hosts", ())):
                return True
            shape = value.get("shape")
        home = self.shapes.shapes.get(shape, {}).get("hosts", ()) \
            if (provider or where in ("url", "header")) and shape else ()
        return any(secret_host_matches(host, pattern) for pattern in home)

    def finding(self, ident, kind, where, encoding="", text=None):
        label = (self.values.get(ident) or {}).get("label", ident) if kind == "value" else \
            self.shapes.shapes[ident]["label"]
        key = ident if text is None else hashlib.blake2b(text, key=self.salt, digest_size=12).hexdigest()
        return {"id": ident, "kind": kind, "label": label, "where": where,
                **({"encoding": encoding} if encoding else {}), "key": f"{kind}:{ident}:{key}"}

    def search(self, data, where, host, packed="", decoded=(), provider=False):
        """The findings in DATA (bytes of a request's WHERE) on its way to HOST (PROVIDER: the run's own), without
        what is allowed there: values first, then shapes (one that is a known value itself is that value). PACKED:
        how DATA was packed (gzip); DECODED: the base64 runs of DATA, decoded - searched for shapes too."""
        found = [self.finding(ident, "value", where, encoding + ("+" + packed if packed else ""))
                 for ident, encoding in self.matcher.every(data).items()] if self.matcher else []
        if self.shapes:
            shaped = [(ident, text, packed) for ident, text in self.shapes.every(data)]
            shaped += [(ident, text, "base64" + ("+" + packed if packed else "")) for piece in decoded
                       for ident, text in self.shapes.every(piece)]
            for ident, text, encoding in shaped:
                if not self.matcher.known(text):
                    found.append(self.finding(ident, "shape", where, encoding, text))
                    if where == "body":
                        self.learn(text)
        return [finding for finding in found if not self.allowed(finding, host, provider)] if found else found

    def learn(self, text):
        """TEXT (what a shape matched in a body) is masked in the logs from now on in its base64 forms too (at each
        of the three offsets a token can have in an encoded stream): a body the log keeps as base64, a file in a
        JSON field. As it is, the logs' own masks know its shape."""
        with self.lock:
            if text in self.learned:
                self.learned.move_to_end(text)
                return
            forms = {text.decode("utf-8", "replace")} if len(text) >= 8 else set()  # (as it is: the logs hold no
            # token the guard found, with the setting redact_activity off too)
            for skip in range(3):
                piece = text[skip:]
                encoded = base64.b64encode(piece[:len(piece) // 3 * 3]).decode()
                if len(encoded) >= 8:
                    forms |= {encoded, encoded.replace("+", "-").replace("/", "_")}
            self.learned[text] = sorted(forms, key=len, reverse=True)
            if len(self.learned) > SECRET_LEARNED:
                self.learned.popitem(last=False)
            self.redactions = None

    def head(self, target, headers, host):
        """The findings in a request's TARGET (its path and query as sent) and HEADERS on their way to HOST. A Basic
        login is read as what it holds."""
        self.refresh()
        if not (self.matcher or self.shapes):
            return []
        raw = str(target).encode("utf-8", "replace")
        plain = urllib.parse.unquote_to_bytes(raw) if b"%" in raw else raw
        found = self.search(raw if plain == raw else raw + b"\n" + plain, "url", host)
        lines, logins = [], []
        for name, value in headers:
            lines.append(f"{name}: {value}")
            if name.lower() in ("authorization", "proxy-authorization") and value[:6].lower() == "basic ":
                with contextlib.suppress(binascii.Error, ValueError):
                    logins.append(base64.b64decode(value[6:].strip() + "=" * (-len(value[6:].strip()) % 4)))
        text = "\n".join(lines).encode("utf-8", "replace")
        # (a known value in a Basic login is told by its base64 forms; a token shape by what the login decodes to)
        return found + self.search(text, "header", host, decoded=logins)

    def fresh(self, key, place):
        """True the first time the finding KEY is said for PLACE (a host, or "context") in this run."""
        mark = (key, place)
        with self.lock:
            if mark in self.seen:
                return False
            self.seen[mark] = True
            if len(self.seen) > SECRET_SEEN:
                self.seen.popitem(last=False)
            return True

    def clean(self, text):
        """TEXT (of a question or a refusal: a URL, a path) without any form of a known value."""
        text = str(text if text is not None else "")
        for form in self.forms_text():
            if form in text:
                text = text.replace(form, "[redacted]")
        return text

    def forms_text(self):
        """Every form of every known value as text, and the base64 forms of what a shape matched (learn), longest
        first: what a log line or a question never holds."""
        self.refresh()
        redactions = self.redactions
        if redactions is None:
            # (never a short number: a log line's own numbers are no secret, and stay numbers)
            found = {needle.decode("utf-8", "replace") for needle in self.matcher.forms
                     if not (needle.isdigit() and len(needle) < 12)}
            with self.lock:
                found |= {form for forms in self.learned.values() for form in forms}
            redactions = self.redactions = sorted(found, key=len, reverse=True)
        return redactions


class SecretPlain:
    """What a gzip or deflate body on its way to HOST unpacks to, searched step by step as the canary search undoes it
    (SharedUnpack: the body is unpacked once for both) - each step together with the end of the one before, its
    base64 runs decoded (RUNS, SecretBase64, or None). The findings wait with their piece until SecretScan.feed
    takes that piece: a search the guard makes later (after the piece went out, flush) has them as if it had unpacked
    the piece then. A search that fails is told with its piece (SecretCheck.searched); nothing more is searched."""

    def __init__(self, guard, host, context, packed):
        self.guard, self.host, self.context, self.packed = guard, host, bool(context), packed
        self.keep = max(guard.matcher.longest - 1, SECRET_OVERLAP)
        self.runs = None if context or not guard.shapes else SecretBase64()
        self.tail, self.pieces, self.failed = b"", collections.deque(), None
        # The bytes of the pieces unpacked and not taken yet, and whether any was taken: a guard that has taken none
        # while SECRET_PLAIN_BEHIND of them wait (what the steps before it read ahead: an --llm endpoint's model check
        # reads 32 MiB) unpacks the body itself (dropped), as without this.
        self.behind, self.taken, self.dropped = 0, False, False

    def drop(self, failed=None):
        """Follow no more: nothing kept, nothing searched (FAILED: what take raises from now on)."""
        self.pieces.clear()
        self.dropped, self.failed = True, failed or self.failed

    def begin(self, payload):
        if self.dropped or self.failed is not None:  # (a failed search ends the guard's reading at that piece)
            return
        self.behind += len(payload)
        if self.behind > SECRET_PLAIN_BEHIND:
            self.drop(None if not self.taken else RuntimeError("the secret guard fell behind the body's canary search"))
            return
        self.pieces.append([payload, [], False, None])  # (the piece, its findings, the stream broke there, an error)

    def step(self, plain):
        if self.failed is not None or self.dropped:
            return
        piece = self.pieces[-1]
        try:
            window = self.tail + plain
            runs = self.runs.feed(plain) if self.runs is not None else ()
            piece[1] += self.guard.search(window, "body", self.host, self.packed, runs, self.context)
            self.tail = window[-self.keep:]
        except Exception as exc:  # noqa: BLE001 - told with the piece (SecretScan.feed raises it), never to the canary search
            self.failed = piece[3] = exc

    def broke(self):
        if self.pieces and not self.dropped and self.failed is None:
            self.pieces[-1][2] = True

    def take(self, payload):
        """(findings, broke) of PAYLOAD, the body's next piece the guard reads (empty pieces it skips): RuntimeError where
        the canary search unpacked no such piece (the body changed on its way: never a piece let pass unsearched)."""
        self.taken, found = True, []
        while self.pieces:
            piece, more, broke, error = self.pieces.popleft()
            self.behind -= len(piece)
            found += more
            if error is not None:
                raise error
            if piece is payload or piece == payload:
                return found, broke
            if piece or broke:
                break
        self.drop(self.failed or RuntimeError("the body's pieces are not the ones its canary search unpacked"))
        raise self.failed


class SecretScan:
    """One request body on its way to HOST searched piece by piece: each together with the end of the piece before,
    a gzip or deflate body uncompressed too (as CanaryMatcher.scan), its base64 runs decoded - not on the way to the
    provider (CONTEXT), whose requests carry megabytes of pictures. PLAIN (SecretPlain): what the canary search
    unpacked of the body, searched already - else the scan undoes the body itself."""

    def __init__(self, guard, host, context, headers, plain=None):
        self.guard, self.host, self.context = guard, host, bool(context)
        self.packed, self.unreadable = packed_encoding(headers)
        self.plain = plain if plain is not None and self.packed and plain.packed == self.packed and \
            plain.host == host and plain.context == self.context and plain.guard is guard else None
        self.inflate = Unpacker(self.packed) if self.packed and self.plain is None else None
        self.keep = max(guard.matcher.longest - 1, SECRET_OVERLAP)
        self.tail = self.plain_tail = b""
        self.runs = self.plain.runs if self.plain is not None else None if context or not guard.shapes else \
            SecretBase64()
        self.total = 0
        # True once the gzip or deflate stream broke: the rest is not searched, while a server that skips what broke
        # reads it all the same (review 092 security r2, as CanaryMatcher.scan's unread)
        self.broken = False

    def feed(self, payload):
        """The findings in PAYLOAD, the body's next piece (those across its start among them)."""
        guard = self.guard
        self.total += len(payload)
        window = self.tail + payload
        unpacking = self.inflate is not None or (self.plain is not None and not self.broken)
        runs = self.runs.feed(payload) if self.runs is not None and not unpacking else ()
        found = guard.search(window, "body", self.host, decoded=runs, provider=self.context)
        self.tail = window[-self.keep:]
        if self.plain is not None and not self.broken and self.plain.dropped and not self.plain.taken:
            # (it fell behind before the first piece was taken here: this scan undoes the body itself from its start)
            self.plain, self.inflate = None, Unpacker(self.packed)
            self.runs = None if self.context or not guard.shapes else SecretBase64()
        if self.plain is not None and not self.broken:
            more, self.broken = self.plain.take(payload)
            found += more
        elif self.inflate is not None:
            try:
                for plain in self.inflate.feed(payload):  # (all of what the piece unpacks to, a step at a time)
                    window = self.plain_tail + plain
                    runs = self.runs.feed(plain) if self.runs is not None else ()
                    found += guard.search(window, "body", self.host, self.packed, runs, self.context)
                    self.plain_tail = window[-self.keep:]
            except zlib.error:
                self.inflate, self.broken = None, True
        return found


class SecretCheck:
    """One request under the secret guard: what was found in it so far (ENTRY, its record, gets "secret": {"host",
    "found", "decision"[, "context", "repeat", "more", "past_limit"]}), and what the run does about each finding
    before more of the request goes on. ASK(rule, reason, findings) puts a held request to the human."""

    def __init__(self, guard, entry, host, context, ask, home=None):
        self.guard, self.entry, self.host, self.context, self.ask = guard, entry, host, context, ask
        # HOME: the host for what is at home there (the allow-list, a value's own host, a service's login): HOST,
        # or "" where the request's Host header names another server.
        self.home = host if home is None else home
        self.have, self.found, self.more, self.approved = set(), [], 0, set()
        self.scan, self.kept, self.size, self.past, self.decision = None, [], 0, False, "report"
        self.lifted = False  # (--pentest-all for this host: every finding reported, nothing held or asked)
        self.plain = None  # (SecretPlain: what the canary search unpacked of a gzip or deflate body, searched)

    def record(self, findings, past):
        """ENTRY's "secret" with FINDINGS (new in this request) added."""
        place = "context" if self.context else self.host
        for finding in findings:
            shown = {key: value for key, value in finding.items() if key != "key"}
            if not self.guard.fresh(finding["key"], place):
                shown["repeat"] = True
            if any({k: v for k, v in have.items() if k != "repeat"} == {k: v for k, v in shown.items() if k != "repeat"}
                   for have in self.found):
                continue
            if len(self.found) < SECRET_FOUND:
                self.found.append(shown)
            else:
                self.more += 1
        self.entry["secret"] = {
            "host": self.host, **({"context": True} if self.context else {}), "decision": self.decision,
            "found": self.found, **({"more": self.more} if self.more else {}),
            **({"repeat": True} if all(found.get("repeat") for found in self.found) else {}),
            **({"past_limit": True} if past or (self.entry.get("secret") or {}).get("past_limit") else {})}

    def take(self, findings):
        """FINDINGS of this request's next part: recorded, and decided before the part goes on - SecretRefused when
        the run blocks it or the human does not allow it."""
        fresh = []
        for finding in findings:
            mark = (finding["key"], finding["where"], finding.get("encoding"))
            if mark not in self.have:
                self.have.add(mark)
                fresh.append(finding)
        if not fresh:
            return
        open_ = [finding for finding in fresh if finding["id"] not in self.approved]
        decision = "report" if self.context or self.lifted else max(
            (self.guard.settings["on_send" if finding["kind"] == "value" else "on_shape"] for finding in open_),
            key=SECRET_DECISIONS.index, default="report")
        late = self.past and decision == "ask"  # past the hold: nothing of the request waits for an answer any more
        if late:
            decision = "report"
        if SECRET_DECISIONS.index(decision) > SECRET_DECISIONS.index(self.decision):
            self.decision = decision
        self.record(fresh, late)
        if decision == "report":
            return
        held = [finding for finding in open_
                if self.guard.settings["on_send" if finding["kind"] == "value" else "on_shape"] != "report"]
        rule = ",".join(sorted({finding["id"] for finding in held}))[:200]
        reason, hint = secret_reason(held, self.host), secret_allow_hint(held, self.host)
        self.entry.update(decision="deny" if decision == "block" else "ask", rule=rule, ruleset=SECRET_RULESET)
        if decision == "block":
            raise SecretRefused(reason + (f" (found past the first {RULE_BODY_LIMIT >> 20} MiB of its body: the "
                                          "request was cut off there)" if self.past else "") + f"; {hint}")
        answer = self.ask(rule, reason, held)
        self.entry["approval"] = approval_record(answer)
        if answer.get("decision") != "allow":
            raise SecretRefused(f"{not_approved(answer, reason)}; {hint}")
        self.approved |= {finding["id"] for finding in held}

    def body(self, parts, headers, hold):
        """PARTS ((raw, payload) of the request's body) passed on unchanged. HOLD: each is searched before it is passed
        on (take decides). Else the body is searched once it went out (flush) - at the latest every RULE_BODY_LIMIT
        bytes, so that no more of it is kept than that."""
        self.scan = SecretScan(self.guard, self.home, self.context, headers, self.plain)
        if self.scan.unreadable and not self.context:
            # br, zstd, compress, a stack of encodings: a server may undo them, the guard cannot search them. Where the
            # run holds requests it holds this one (as one whose search failed); else the record says it went unsearched.
            self.entry["secret_error"] = "content-encoding"
            if hold:
                raise SecretRefused("secret guard: this request's body is in a Content-Encoding the proxy cannot undo "
                                    f"({printable_text(header(headers, 'content-encoding') or '', 60)}), so it could "
                                    "not be searched for secrets, and this run holds what it cannot check")
        for raw, payload in parts:
            if payload and hold:
                self.take(self.searched(payload, True))
            elif payload:
                self.kept.append(payload)
                self.size += len(payload)
                if self.size > RULE_BODY_LIMIT:
                    self.flush()
            yield raw, payload
        self.flush()

    def searched(self, payload, hold):
        """The findings in PAYLOAD (SecretScan.feed). A search that fails is no reason to lose a request that only
        would have been reported: its record says so ("secret_error") and it goes on unsearched. Where the run holds
        requests, one that cannot be searched is not sent."""
        try:
            found = self.scan.feed(payload) if self.scan is not None else []
        except Exception as exc:  # noqa: BLE001 - the guard never takes a connection down with a traceback
            self.scan = None
            self.entry["secret_error"] = type(exc).__name__
            if hold:
                raise SecretRefused("secret guard: this request could not be searched for secrets "
                                    f"({type(exc).__name__}), and this run holds what it cannot check") from None
            return []
        if self.scan is not None and self.scan.broken and not self.context and "secret_error" not in self.entry:
            # The rest of a gzip or deflate body whose stream broke here goes unsearched: as a body in br (body).
            self.entry["secret_error"] = "content-encoding (broken)"
            if hold:
                raise SecretRefused("secret guard: this request's body is a gzip or deflate stream that breaks part of "
                                    "the way, so the rest of it could not be searched for secrets, and this run holds "
                                    "what it cannot check")
        return found

    def flush(self):
        """Search what went out and was not searched yet."""
        kept, self.kept, self.size = self.kept, [], 0
        for payload in kept:
            self.take(self.searched(payload, False))


def secret_where(guard, origin, claim=None):
    """(host, context, home) of a request to ORIGIN (the server the proxy verified) under GUARD: the host as the guard
    names it, whether it goes to the run's provider (the model's context) and the host for what is at home there - none
    where a Host header (CLAIM) names another server than the one verified (a front end routes by it): no value's own
    host, no service's login, not the provider's conversation."""
    host = secret_host(origin)
    return host, guard.context(host) and not claim, "" if claim else host


def secret_follow(server, headers, origin, claim=None):
    """A SharedUnpack for a gzip or deflate request body the secret guard searches uncompressed (its SecretPlain the
    follower): given to canary_request first, whose search undoes the body for both, then to secret_request. None
    without the guard, or for another body."""
    guard = server.secret_guard
    packed = packed_encoding(headers)[0]
    if guard is None or not packed or not guard.active:
        return None
    host, context, home = secret_where(guard, origin, claim)
    return SharedUnpack(packed, SecretPlain(guard, home, context, packed))


def secret_request(server, current, target, headers, parts, entry, record, origin, method, authority, path, claim=None,
                   unpack=None):
    """PARTS of the request ENTRY records (its TARGET and HEADERS as the agent sent them), as they go on to the server
    the proxy verified (ORIGIN) under the secret guard: unchanged; SecretRefused when the run blocks what was found
    or the human does not allow it. To the run's provider only the body is searched (the model's context: its
    headers are the login there), and nothing is held. A push is the privacy check's. UNPACK (secret_follow): what the
    canary search unpacked of the body, searched already (where it led)."""
    guard = server.secret_guard
    if guard is None or not guard.active or "push" in entry:
        if unpack is not None and unpack.follower is not None:
            unpack.follower.drop()  # (nothing searched here: the canary search goes on alone)
        return parts
    host, context, home = secret_where(guard, origin, claim)

    def ask(rule, reason, findings):
        shown = [{key: value for key, value in finding.items() if key != "key"} for finding in findings[:SECRET_FOUND]]
        # (the URL of the record is redacted already; the path as servers read it may hold what was found: no
        # question shows a token, by its shape or by its value)
        return server.http_ask(
            {"rule": rule, "ruleset": SECRET_RULESET, "reason": reason}, method, guard.clean(redact_text(str(entry.get("url") or ""))),
            guard.clean(redact_text(authority)), guard.clean(redact_text(path or "/")), None,
            {**server.asked_by(record), **({"host_header": guard.clean(redact_text(claim))} if claim else {})},
            exact=[target, header(headers, "host")],
            more={"secret": {"host": host, "found": shown,
                             "allow": "sandbox-ai secret-guard allow " + " ".join(secret_specs(findings, host))}})
    check = current["secret"] = SecretCheck(guard, entry, host, context, ask, home)
    if unpack is not None and unpack.led:
        check.plain = unpack.follower
    lifted = server.everything(host)
    if lifted:  # (--pentest-all: the guard searches and records, and never holds a request - the human, 2026-12-19)
        check.lifted = True
        entry.setdefault("pentest_all", {"profile": lifted})
    if not context:
        check.take(guard.head(target, headers, home))
    hold = not context and not lifted and guard.strictest != "report"
    searched = check.body(parts, headers, hold)
    if not hold:
        return searched
    early, size = [], 0
    for part in searched:  # read and searched before anything of the request reaches the server
        early.append(part)
        size += len(part[1])
        if size >= RULE_BODY_LIMIT:
            break
    check.past = True
    return itertools.chain(early, searched)


def secret_flush(current):
    """The request of CURRENT broke off while its body went out: what did go out is searched all the same, before
    its record is written."""
    check = current.get("secret")
    if check is not None:
        with contextlib.suppress(Exception):
            check.flush()


def secret_refusal(server, client, refused, entry, headers=None):
    """Answer a request SecretRefused stopped and log it."""
    message = f"sandbox-ai: {refused.reason}\n".encode()
    with contextlib.suppress(OSError):
        send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain\r\nConnection: close\r\n"
                 + f"Content-Length: {len(message)}\r\n\r\n".encode() + message)
    for name in ("token_added", "llm", "api_keys"):
        entry.pop(name, None)  # nothing more went to the server
    server.log({**entry, "event": "denied", "reason": refused.reason,
                **({"request": {"headers": record_headers(headers)}} if headers else {})})


def checked_secret_values(entries):
    """The well-formed ones of ENTRIES ([{"id", "label", "hosts", "forms": [[text, encoding]]}], as the host sends
    values registered during the run)."""
    found = []
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or \
                not SECRET_WHAT.fullmatch(entry["id"]):
            continue
        forms = [[form[0], form[1]] for form in entry.get("forms") if isinstance(form, list) and len(form) == 2
                 and all(isinstance(part, str) for part in form) and 8 <= len(form[0]) <= 4096
                 and len(form[1]) <= 40][:64] if isinstance(entry.get("forms"), list) else []
        hosts = [host for host in entry.get("hosts") if isinstance(host, str) and SECRET_HOST.fullmatch(host)][:32] \
            if isinstance(entry.get("hosts"), list) else []
        if forms:
            found.append({"id": entry["id"], "hosts": hosts, "forms": forms,
                          "label": printable_text(entry["label"], 120) if isinstance(entry.get("label"), str)
                          else entry["id"]})
    return found[:SECRET_ADDED_LIMIT]


def give_secret_values(entries, path=None, owner=None):
    """Control op "secret-values": ENTRIES (every value registered during the run, the whole list) for the proxy's
    secret guard, in PATH (its run directory, which only it and the supervisor reach - never the agent), 0600 and
    owned by the proxy's user; the proxy reads it again when it changes. Returns the ids taken."""
    path = Path(path) if path else PROXY_RUN / SECRET_ADDED
    if not path.parent.is_dir():
        raise ValueError("this sandbox runs without the connection proxy: it has no secret guard")
    if not isinstance(entries, list) or len(entries) > SECRET_ADDED_LIMIT:
        raise ValueError(f"secret-values: a list of at most {SECRET_ADDED_LIMIT} values")
    checked = checked_secret_values(entries)
    if len(checked) != len(entries):
        raise ValueError("secret-values: every value has an id and its forms")
    if owner is None:  # the run directory's owner: the proxy's user, to whom the supervisor gave it at the start
        info = path.parent.stat()
        owner = (info.st_uid, info.st_gid)
    write_new(path, json.dumps({"version": 1, "values": checked}), 0o600, owner=owner)
    return [entry["id"] for entry in checked]


def added_secret_values(path=None):
    """The values registered while the run goes on (give_secret_values wrote them into the proxy's run directory),
    read again whenever the file changes; [] without one. Looked at for every request (as added_git_logins: the path
    as text and os.stat); the list is the same object until the file changes."""
    path = os.fspath(path) if path else f"{PROXY_RUN}/{SECRET_ADDED}"
    try:
        info = os.stat(path)
    except OSError:
        if _secrets_added["stamp"] is not None or _secrets_added.get("path") != path:
            _secrets_added.update(stamp=None, entries=[], path=path)
        return _secrets_added["entries"]
    stamp = (path, info.st_ino, info.st_mtime_ns, info.st_size)
    if stamp == _secrets_added["stamp"]:
        return _secrets_added["entries"]
    try:
        document = json.loads(Path(path).read_text()[:4 << 20])
    except (OSError, ValueError, RecursionError):
        document = {}
    entries = checked_secret_values(document.get("values") if isinstance(document, dict) else None)
    _secrets_added.update(stamp=stamp, entries=entries, path=path)
    return entries


def stop_process(process, grace=2):
    """Stop PROCESS: close its stdin (the proxy exits on that), give it GRACE seconds, then signal it. A process
    of another user may not be signalled without CAP_KILL: it ends with the sandbox's PID namespace at the latest."""
    if not process or process.poll() is not None:
        return
    if process.stdin is not None:
        with contextlib.suppress(OSError):
            process.stdin.close()
        try:
            process.wait(timeout=grace)
            return
        except subprocess.TimeoutExpired:
            pass
    try:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    except (PermissionError, subprocess.TimeoutExpired):
        pass


GIT_TOKENS = Path(AGENT_HELPERS.GIT_TOKENS)
GIT_CREDENTIAL_LIMIT = AGENT_HELPERS.GIT_CREDENTIAL_LIMIT


def git_credential(operation, stream=None, out=None, path=None):
    """Git's credential helper (agent_helpers.py: the one implementation, which the agent's sandbox starts on its
    own); PATH is GIT_TOKENS unless given."""
    return AGENT_HELPERS.git_credential(operation, stream, out, path or GIT_TOKENS)


# (--untrusted, a command of the sandbox without the agent's own, is in the last part, beside the Landlock it uses:
# runtime.py runs it from part 0 and that part alone.)
