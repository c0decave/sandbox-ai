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


class SecretScan:
    """One request body on its way to HOST searched piece by piece: each together with the end of the piece before,
    a gzip or deflate body uncompressed too (as CanaryMatcher.scan), its base64 runs decoded - not on the way to the
    provider (CONTEXT), whose requests carry megabytes of pictures."""

    def __init__(self, guard, host, context, headers):
        self.guard, self.host, self.context = guard, host, bool(context)
        self.packed, self.unreadable = packed_encoding(headers)
        self.inflate = Unpacker(self.packed) if self.packed else None
        self.keep = max(guard.matcher.longest - 1, SECRET_OVERLAP)
        self.tail = self.plain_tail = b""
        self.runs = None if context or not guard.shapes else SecretBase64()
        self.total = 0

    def feed(self, payload):
        """The findings in PAYLOAD, the body's next piece (those across its start among them)."""
        guard = self.guard
        self.total += len(payload)
        window = self.tail + payload
        runs = self.runs.feed(payload) if self.runs is not None and self.inflate is None else ()
        found = guard.search(window, "body", self.host, decoded=runs, provider=self.context)
        self.tail = window[-self.keep:]
        if self.inflate is not None:
            try:
                for plain in self.inflate.feed(payload):  # (all of what the piece unpacks to, a step at a time)
                    window = self.plain_tail + plain
                    runs = self.runs.feed(plain) if self.runs is not None else ()
                    found += guard.search(window, "body", self.host, self.packed, runs, self.context)
                    self.plain_tail = window[-self.keep:]
            except zlib.error:
                self.inflate = None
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
        self.scan = SecretScan(self.guard, self.home, self.context, headers)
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
            return self.scan.feed(payload) if self.scan is not None else []
        except Exception as exc:  # noqa: BLE001 - the guard never takes a connection down with a traceback
            self.scan = None
            self.entry["secret_error"] = type(exc).__name__
            if hold:
                raise SecretRefused("secret guard: this request could not be searched for secrets "
                                    f"({type(exc).__name__}), and this run holds what it cannot check") from None
            return []

    def flush(self):
        """Search what went out and was not searched yet."""
        kept, self.kept, self.size = self.kept, [], 0
        for payload in kept:
            self.take(self.searched(payload, False))


def secret_request(server, current, target, headers, parts, entry, record, origin, method, authority, path, claim=None):
    """PARTS of the request ENTRY records (its TARGET and HEADERS as the agent sent them), as they go on to the server
    the proxy verified (ORIGIN) under the secret guard: unchanged; SecretRefused when the run blocks what was found
    or the human does not allow it. To the run's provider only the body is searched (the model's context: its
    headers are the login there), and nothing is held. A push is the privacy check's."""
    guard = server.secret_guard
    if guard is None or not guard.active or "push" in entry:
        return parts
    host = secret_host(origin)
    # A Host header that names another server than the one verified (a front end routes by it): nothing is at home
    # there - no value's own host, no service's login, not the provider's conversation.
    context, home = guard.context(host) and not claim, "" if claim else host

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


GIT_TOKENS = AGENT_HELPERS.GIT_TOKENS
GIT_CREDENTIAL_LIMIT = AGENT_HELPERS.GIT_CREDENTIAL_LIMIT


def git_credential(operation, stream=None, out=None, path=None):
    """Git's credential helper (agent_helpers.py: the one implementation, which the agent's sandbox starts on its
    own); PATH is GIT_TOKENS unless given."""
    return AGENT_HELPERS.git_credential(operation, stream, out, path or GIT_TOKENS)


# --- untrusted: a command of the sandbox without the agent's own (security review SAI-18, SAI-21) -------------------
#
# The agent and every command it runs are one user in one sandbox: a test suite, a build script or a package's
# install script reads the agent's login (~/.codex/auth.json, ~/.claude), its transcripts and settings, the run's
# configuration, and reaches the agent's terminal (tmux), its hooks and its MCP relays as the agent itself does.
# File modes do not part one user from itself, and sandbox-ai cannot give the agent's tools another user: the agents
# start their commands themselves. What the kernel offers without any privilege is Landlock: a process restricts
# itself and all it starts, for good.
#
#     python3 -I /sandbox/runtime.py --untrusted [--write PATH]... [--env NAME]... [--] COMMAND [ARGUMENT]...
#
# runs COMMAND with
# - no access to the agent's state and the credentials below HOME (UNTRUSTED_HOME) nor to /sandbox (the run's
#   configuration, its Git logins, the terminal's folder) and the supervisor's folders in /run (hooks, MCP relays);
# - the rest of the file system to read, and to write only the workspaces (/work, /workspaces), /tmp, /var/tmp,
#   /dev and what --write names: HOME is read-only for it (what the agent's own shell reads at its next start -
#   .bashrc, .gitconfig, ~/.local/bin - cannot be changed by it);
# - no way to the processes outside it: it cannot read their memory, environment or descriptors (/proc/PID/environ of
#   the agent) nor trace them (Landlock's ptrace scope), and - Linux 6.12 - cannot signal them or reach their abstract
#   Unix sockets;
# - where the kernel has it (Landlock's access right for a Unix socket's path): no connection to a Unix socket in a
#   folder it has no access to - tmux's (keys typed into the agent, its screen read), the hooks', the MCP relays';
# - an environment without the run's secrets (the launcher's secret_names and every name that looks like a key,
#   token or password; --env NAME keeps one) and without TMUX.
# The network is the sandbox's own (the firewall, the proxy): unchanged. Landlock missing (a kernel before 5.13, or
# switched off): the command is not run - never unconfined. Nor where, once restricted, it could still read the
# environment of the parent or of the sandbox's first process (untrusted_process_isolation: the ptrace scope is asked of
# the kernel, not assumed). What the kernel cannot do is said in one line.
#
# This is the executor; that every command of an agent goes through it is not enforced here (the agent decides what
# it starts). docs/reviews/security-review-fixes-A.md says what is missing for that.

LANDLOCK_CREATE_RULESET, LANDLOCK_ADD_RULE, LANDLOCK_RESTRICT_SELF = 444, 445, 446  # (the same on every architecture)
LL_FS_EXECUTE, LL_FS_WRITE_FILE, LL_FS_READ_FILE, LL_FS_READ_DIR = 1 << 0, 1 << 1, 1 << 2, 1 << 3
LL_FS_REFER, LL_FS_TRUNCATE, LL_FS_IOCTL_DEV = 1 << 13, 1 << 14, 1 << 15
# The right to resolve a Unix socket's path for connecting or sending to it. Asked of the kernel itself
# (landlock_supported): the ABI version that brought it is not relied on.
LL_FS_RESOLVE_UNIX = 1 << 16
LL_FS_V1 = (1 << 13) - 1  # execute ... make_sym
LL_SCOPE_ABSTRACT_UNIX, LL_SCOPE_SIGNAL = 1 << 0, 1 << 1
# Below HOME: the agents' state (logins, transcripts, settings, skills), sandbox-ai's own, and where credentials lie.
UNTRUSTED_HOME = (
    ".claude", ".claude.json", ".claude.json.backup", ".codex", ".config/opencode", ".local/share/opencode",
    ".opencode", ".hermes", ".qwen", ".gemini", ".config/goose", ".local/share/goose", ".local/state/goose",
    ".openhands", ".nanobot", ".letta", ".pi", ".omp", ".vibe", ".zcode", ".dsh", ".agents", ".cairn", ".config/sandbox-ai",
    ".ssh", ".gnupg", ".git-credentials", ".config/git/credentials", ".netrc", ".npmrc", ".yarnrc.yml", ".pypirc",
    ".config/gh", ".config/hub", ".config/glab-cli", ".aws", ".azure", ".config/gcloud", ".kube", ".docker",
    ".cargo/credentials", ".cargo/credentials.toml", ".local/share/keyrings", ".password-store", ".config/op",
    ".bash_history", ".zsh_history", ".python_history", ".node_repl_history", ".lesshst")
UNTRUSTED_SYSTEM = ("/sandbox", "/run/sandbox-hooks", "/run/sandbox-mcp", "/run/sandbox-proxy",
                    "/run/sandbox-control", "/run/sandbox-privacy")
UNTRUSTED_WRITABLE = ("/work", "/workspaces", "/tmp", "/var/tmp", "/dev", "/proc")
UNTRUSTED_SECRET_NAME = LazyRegex(r"(?i)api_?key|token|secret|passw|credential|auth|cookie|session_?key")
UNTRUSTED_DROPPED = ("TMUX", "TMUX_PANE", "TMUX_TMPDIR")
# A folder on the way to a protected one (HOME, a folder above it, ~/.config ...) is listed, never what lies below its
# entries: the size of the trees beside the way does not count. Of one such folder at most UNTRUSTED_SIBLINGS entries
# are named (dot entries first, then folders, then the rest, by name) and at most UNTRUSTED_LISTED are read at all;
# what is left out gets no rule - no access (never more) - and is said.
UNTRUSTED_SIBLINGS = 10000
UNTRUSTED_LISTED = 100000
# Below HOME, whatever else is called like a secret (pentest PENT-01: ~/key.pem and ~/api-key.txt were readable, the
# fixed list above names only where tools put credentials): the names of UNTRUSTED_SECRET_FILE, searched for when the
# command starts - to UNTRUSTED_SECRET_DEPTH levels below HOME, UNTRUSTED_SECRET_SCAN entries at most, shallow ones
# first, and not inside the trees of toolchains and caches (UNTRUSTED_SECRET_SKIP: packages, not a person's files; a
# folder of such a name is itself checked). A file or folder that matches gets no access, as the paths above; a link
# of such a name protects its target in HOME as well. What this does not do, and the docs say so: a file of another
# name (notes.txt with a password in it), one deeper, or made after the command started. A folder given with --write
# is the human's word and stays open with what is in it. It is by names because Landlock holds places, never patterns,
# and because HOME is where the agents' tools keep what they need: a list of the folders a build may read would break
# with the next toolchain.
UNTRUSTED_SECRET_FILE = LazyRegex(
    r"(?i)secret|token|passw|credential|cookie|oauth|api[_-]?key|private[_-]?key|(?:^|[^a-z0-9])(?:keys?|auth)"
    r"(?:[^a-z0-9]|$)|^id_(?!.*\.pub$)|\.(?:pem|key|p12|pfx|jks|keystore|kdbx?|ppk|p8|env|tfvars|tfstate)$"
    r"|^\.env(?:\.|$)|^\.(?:pgpass|my\.cnf|mylogin\.cnf|htpasswd|vault-token|boto|s3cfg|dockercfg)$")
UNTRUSTED_SECRET_DEPTH = 4
UNTRUSTED_SECRET_SCAN = 20000
UNTRUSTED_SECRET_SKIP = frozenset((
    ".cache", "node_modules", ".git", ".cargo", ".rustup", ".npm", ".nvm", ".pnpm-store", ".pyenv", ".conda", ".gradle",
    ".m2", ".ivy2", ".sbt", ".bun", ".deno", ".venv", "venv", "site-packages", "__pycache__", "target", "go",
    ".nix-profile"))


def landlock_supported(libc=None):
    """{"abi", "fs" (the access rights this kernel handles), "unix" (a Unix socket's path is one of them), "scope"
    (the scopes it has)}; an OSError when the kernel has no Landlock, or it is switched off."""
    libc = libc or ctypes.CDLL(None, use_errno=True)
    abi = libc.syscall(LANDLOCK_CREATE_RULESET, None, ctypes.c_size_t(0), 1)
    if abi < 1:
        error = ctypes.get_errno()
        raise OSError(error, f"this kernel has no Landlock ({os.strerror(error)})")
    handled = LL_FS_V1 | (LL_FS_REFER if abi >= 2 else 0) | (LL_FS_TRUNCATE if abi >= 3 else 0) | \
        (LL_FS_IOCTL_DEV if abi >= 5 else 0)
    unix = False
    if abi >= 6:  # asked: a ruleset that handles the right is made, or refused with EINVAL
        attr = struct.pack("QQQ", handled | LL_FS_RESOLVE_UNIX, 0, 0)
        probe = libc.syscall(LANDLOCK_CREATE_RULESET, ctypes.c_char_p(attr), ctypes.c_size_t(len(attr)), 0)
        if probe >= 0:
            os.close(probe)
            unix = True
    return {"abi": abi, "fs": handled | (LL_FS_RESOLVE_UNIX if unix else 0), "unix": unix,
            "scope": (LL_SCOPE_ABSTRACT_UNIX | LL_SCOPE_SIGNAL) if abi >= 6 else 0}


def secret_looking_name(name):
    """Is NAME (a file's or folder's, not a path) called like a secret: UNTRUSTED_SECRET_FILE."""
    return bool(UNTRUSTED_SECRET_FILE.search(name))


def untrusted_secret_files(home, depth=None, scan=None):
    """(paths, complete): the files and folders below HOME whose names look like secrets (secret_looking_name), to DEPTH
    levels (UNTRUSTED_SECRET_DEPTH) and SCAN entries (UNTRUSTED_SECRET_SCAN) at most, shallow ones first; a folder
    that matches is named, not entered, and the trees of UNTRUSTED_SECRET_SKIP are not entered. The target of a link
    of such a name, where it lies in HOME. COMPLETE is false when the search stopped at its limit. Links are never
    followed otherwise; the paths are real ones (Landlock holds places)."""
    depth = UNTRUSTED_SECRET_DEPTH if depth is None else depth
    scan = UNTRUSTED_SECRET_SCAN if scan is None else scan
    top = os.path.realpath(home or "/root")
    found, seen = set(), 0
    level = [top]
    for _ in range(depth):
        following = []
        for directory in level:
            try:
                with os.scandir(directory) as listing:
                    for entry in listing:
                        seen += 1
                        if seen > scan:
                            return sorted(found), False
                        if secret_looking_name(entry.name):
                            if entry.is_symlink():
                                target = os.path.realpath(entry.path)
                                if target.startswith(top + "/"):
                                    found.add(target)
                            else:
                                found.add(entry.path)
                        elif entry.name not in UNTRUSTED_SECRET_SKIP and entry.is_dir(follow_symlinks=False):
                            following.append(entry.path)
            except OSError:
                continue
        level = following
    return sorted(found), True


def untrusted_secret_note(complete, scan=None):
    """One line when the search for secret-named files stopped at its limit (not complete); else None."""
    if complete:
        return None
    return (f"sandbox-ai untrusted: HOME holds more than {UNTRUSTED_SECRET_SCAN if scan is None else scan} entries - "
            "the search for files called like a secret (key, token, password ...) stopped there; what is deeper or "
            "later in it is not looked at")


def untrusted_protected(home):
    """The absolute paths an untrusted command gets no access to: the agents' and the credentials' below HOME, the
    run's own folders."""
    home = os.path.normpath(home or "/root")
    named = {os.path.normpath(os.path.join(home, name)) for name in UNTRUSTED_HOME} | set(UNTRUSTED_SYSTEM)
    # Landlock holds folders, not names: one reached through a link (/home -> /var/home, ~/.claude -> elsewhere) is
    # protected where it really is, else its real place would be named beside the link and readable.
    return named | {os.path.realpath(path) for path in named}


def untrusted_paths(protected, root="/", limit=UNTRUSTED_SIBLINGS, listed=UNTRUSTED_LISTED):
    """(paths, cut): the largest subtrees below ROOT that hold none of PROTECTED - every entry of ROOT and of each
    folder on the way to a protected path, but those - and {folder: entries of it left out, -1 when more than LISTED}.
    Landlock has no "all but": what is not named has no access. Only the folders on the way are listed, never what lies
    below their other entries; the way itself is known, not searched for. Of one folder at most LIMIT entries are
    named (dot entries, then folders, then the rest, by name), of LISTED read: the rest has no access. A link is never
    named nor followed (its target has its own place in the tree: one put where an entry is allowed gives nothing
    away)."""
    root = os.path.normpath(root)
    ancestors = set()
    for path in protected:
        while path not in ("/", ""):
            path = os.path.dirname(path)
            ancestors.add(path)

    def guarded(path):
        return any(path == item or path.startswith(item.rstrip("/") + "/") for item in protected)
    found, cut = [], {}
    pending = [] if guarded(root) else [root]
    while pending:
        directory = pending.pop()
        for path in ancestors:  # the way down: taken whether or not its folder is among the entries named
            if path != directory and os.path.dirname(path) == directory and not guarded(path):
                with contextlib.suppress(OSError):
                    if stat.S_ISDIR(os.lstat(path).st_mode):  # (a link on the way: neither named nor followed)
                        pending.append(path)
        entries, more, read = [], False, 0
        try:
            with os.scandir(directory) as listing:
                for entry in listing:
                    read += 1
                    if read > listed:  # (every entry read counts: links and the protected too)
                        more = True
                        break
                    if entry.path in ancestors or entry.path in protected:
                        continue
                    with contextlib.suppress(OSError):
                        if not entry.is_symlink():
                            entries.append((not entry.name.startswith("."), not entry.is_dir(follow_symlinks=False),
                                            entry.name, entry.path))
        except OSError:
            continue
        entries.sort()
        found.extend(entry[3] for entry in entries[:limit])
        if more or len(entries) > limit:
            cut[directory] = -1 if more else len(entries) - limit
    return sorted(found), cut


def untrusted_environment(environ, secret_names=(), keep=()):
    """ENVIRON without the run's secrets: the launcher's SECRET_NAMES, every name that looks like a key, a token or
    a password, and tmux's; KEEP names stay."""
    keep = set(keep)
    return {name: value for name, value in environ.items()
            if name in keep or not (name in secret_names or name in UNTRUSTED_DROPPED
                                    or UNTRUSTED_SECRET_NAME.search(name))}


def landlock_restrict(read, write, support=None, libc=None, only=None, scope=True):
    """Restrict this process and everything it starts, for good: the paths READ to read and execute, the paths WRITE to
    change as well; nothing else of the file system; SUPPORT's scopes. ONLY: of the access rights the kernel handles
    just these (the rest is not restricted at all: agent_window_confine); SCOPE false: none of the scopes (signals,
    abstract sockets) but the ptrace scope every domain has. An OSError when the kernel refuses any step (then nothing
    may be run as if confined)."""
    libc = libc or ctypes.CDLL(None, use_errno=True)
    support = support or landlock_supported(libc)
    handled = support["fs"] if only is None else support["fs"] & only
    scopes = support["scope"] if scope else 0

    def call(number, *arguments):
        result = libc.syscall(number, *arguments)
        if result < 0:
            error = ctypes.get_errno()
            raise OSError(error, f"Landlock: {os.strerror(error)}")
        return result
    attr = struct.pack("QQQ", handled, 0, scopes)
    # (a kernel before the scopes knows only the first two fields: the size says how much is given)
    size = len(attr) if scopes else 8
    ruleset = call(LANDLOCK_CREATE_RULESET, ctypes.c_char_p(attr), ctypes.c_size_t(size), 0)
    try:
        reading = handled & (LL_FS_EXECUTE | LL_FS_READ_FILE | LL_FS_READ_DIR | LL_FS_RESOLVE_UNIX)
        of_files = handled & (LL_FS_EXECUTE | LL_FS_WRITE_FILE | LL_FS_READ_FILE | LL_FS_TRUNCATE | LL_FS_IOCTL_DEV
                              | LL_FS_RESOLVE_UNIX)
        for paths, access in ((read, reading), (write, handled)):
            for path in paths:
                try:
                    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
                except OSError:
                    continue  # (gone meanwhile, or not there in this sandbox: no rule, no access)
                try:
                    allowed = access if stat.S_ISDIR(os.fstat(fd).st_mode) else access & of_files
                    if allowed:
                        rule = struct.pack("=Qi", allowed, fd)
                        call(LANDLOCK_ADD_RULE, ruleset, 1, ctypes.c_char_p(rule), 0)  # 1: a path beneath
                finally:
                    os.close(fd)
        if libc.prctl(38, 1, 0, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS: Landlock asks for it
            error = ctypes.get_errno()
            raise OSError(error, f"no_new_privs: {os.strerror(error)}")
        call(LANDLOCK_RESTRICT_SELF, ruleset, 0)
    finally:
        os.close(ruleset)
    return support


def untrusted_plan(home, write=(), root="/", secrets=()):
    """(read, write, cut): the paths an untrusted command may read, those it may change too (UNTRUSTED_WRITABLE and
    WRITE, never inside a protected folder), and the crowded folders on the way with what of them is left out. SECRETS
    (untrusted_secret_files) are protected like the fixed paths - but not where WRITE, the human's word, holds or lies
    in them."""
    protected = untrusted_protected(home)
    writable = []
    for path in (*UNTRUSTED_WRITABLE, *write):
        path = os.path.realpath(path)
        inside = [guarded for guarded in protected if path == guarded or path.startswith(guarded + "/")
                  or guarded.startswith(path.rstrip("/") + "/")]
        if inside:
            raise ValueError(f"--write {path}: it holds, or lies in, what an untrusted command gets no access to "
                             f"({sorted(inside)[0]})")
        writable.append(path)
    protected = protected | {path for path in secrets if not any(
        path == own or path.startswith(own.rstrip("/") + "/") or own.startswith(path + "/") for own in writable)}
    read, cut = untrusted_paths(protected, root)
    return read, writable, cut


def untrusted_cut_note(cut):
    """The entries of crowded folders on the way that the command cannot read (CUT of untrusted_paths), in one line;
    None when there are none."""
    if not cut:
        return None
    said = [f"{'more than ' + str(UNTRUSTED_LISTED - UNTRUSTED_SIBLINGS) if count < 0 else count} in "
            f"{printable_text(folder, 200)}"
            for folder, count in sorted(cut.items())[:5]]
    return (f"sandbox-ai untrusted: entries of crowded folders on the way to the protected ones are not readable for "
            f"the command (at most {UNTRUSTED_SIBLINGS} of one folder are allowed; dot entries and folders first): "
            f"{'; '.join(said)}{' ...' if len(cut) > 5 else ''}")


def untrusted_process_isolation(pids=None, opener=os.open, closer=os.close):
    """The PIDS (default: the parent's and the sandbox's first) of the processes outside this one whose environment it
    can still read - empty where the confinement holds. Run right after the restriction: that no command reads the
    agent's environment, memory or descriptors is Landlock's ptrace scope (security check 2026-12-13, X1), whose
    guarantee a kernel may not give; asked of the kernel, not assumed from its version. A process that is not there
    is no finding."""
    found = []
    for pid in (os.getppid(), 1) if pids is None else pids:
        try:
            fd = opener(f"/proc/{pid}/environ", os.O_RDONLY | os.O_CLOEXEC)
        except OSError:
            continue
        closer(fd)
        found.append(pid)
    return found


def untrusted_note(support):
    """What this kernel's Landlock cannot keep an untrusted command from, in one line; None when it has everything."""
    missing = []
    if not support["unix"]:
        missing.append("the Unix sockets of the agent's terminal (tmux), its hooks and its MCP relays")
    if not support["scope"]:
        missing.append("signals to the agent's processes")
    if not missing:
        return None
    return (f"sandbox-ai untrusted: this kernel's Landlock (ABI {support['abi']}) does not keep the command from "
            f"{' nor from '.join(missing)}; the agent's files and processes' memory are out of its reach")


def untrusted(arguments, environ=None, execute=None, out=None, config=None):
    """--untrusted [--write PATH]... [--env NAME]... [--check] [--] COMMAND ...: COMMAND confined (above), in this
    process's place; --check instead says what would hold, as JSON. 126 when it cannot be confined, 2 for a wrong
    call."""
    environ = dict(os.environ if environ is None else environ)
    out = out or sys.stderr
    write, keep, check = [], [], False
    arguments = list(arguments)
    while arguments and arguments[0].startswith("--"):
        option = arguments.pop(0)
        if option == "--":
            break
        if option == "--check":
            check = True
        elif option in ("--write", "--env") and arguments:
            (write if option == "--write" else keep).append(arguments.pop(0))
        else:
            print(f"sandbox-ai untrusted: unknown option {printable_text(option, 80)}; usage: --untrusted "
                  "[--write PATH]... [--env NAME]... [--] COMMAND [ARGUMENT]...", file=out)
            return 2
    if not arguments and not check:
        print("sandbox-ai untrusted: no command; usage: --untrusted [--write PATH]... [--env NAME]... [--] COMMAND "
              "[ARGUMENT]...", file=out)
        return 2
    try:
        support = landlock_supported()
        secrets, searched = untrusted_secret_files(environ.get("HOME") or "/root")
        read, writable, cut = untrusted_plan(environ.get("HOME") or "/root", write, secrets=secrets)
    except (OSError, ValueError) as exc:
        print(f"sandbox-ai untrusted: not run - the command cannot be confined: {exc}", file=out)
        return 126
    secret_names = ()
    with contextlib.suppress(OSError, ValueError, RecursionError, AttributeError):
        secret_names = tuple(json.loads(Path(config or SESSION_CONFIG).read_text()).get("secret_names") or ())
    with contextlib.suppress(OSError, ValueError, RecursionError, AttributeError, TypeError):  # (given while it runs)
        secret_names += tuple(name for name in json.loads((Path(config).parent / LIVE_SECRET_NAMES.name if config
                                                           else LIVE_SECRET_NAMES).read_text()).get("names") or ()
                              if isinstance(name, str))
    kept = untrusted_environment(environ, secret_names, keep)
    if check:
        print(json.dumps({"landlock": support["abi"], "unix_sockets": support["unix"],
                          "signals": bool(support["scope"]), "write": writable,
                          "protected": sorted(untrusted_protected(environ.get("HOME") or "/root")),
                          "secret_named": secrets[:200], "secret_search_complete": searched,
                          "unreadable": {folder: count for folder, count in sorted(cut.items())},
                          "environment_dropped": sorted(set(environ) - set(kept))}), file=sys.stdout)
        return 0
    try:
        landlock_restrict(read, writable, support)
    except OSError as exc:
        print(f"sandbox-ai untrusted: not run - the command cannot be confined: {exc}", file=out)
        return 126
    readable = untrusted_process_isolation()  # (this process is confined already: it is never run on if this fails)
    if readable:
        print("sandbox-ai untrusted: not run - the command cannot be confined: this kernel's Landlock (ABI "
              f"{support['abi']}) does not keep it from reading the environment of the processes outside it "
              f"(pid {', '.join(map(str, readable))}), the agent's logins and keys among it", file=out)
        return 126
    for note in (untrusted_note(support), untrusted_cut_note(cut), untrusted_secret_note(searched)):
        if note:
            print(note, file=out)
    try:
        (execute or os.execvpe)(arguments[0], arguments, kept)
    except OSError as exc:
        print(f"sandbox-ai untrusted: {printable_text(arguments[0], 200)}: {exc.strerror or exc}", file=out)
        return 127 if isinstance(exc, FileNotFoundError) else 126
    return 0


# --- the agent's window: the shell window beside it is not its to address (pentest PENT-06) -----------------------
#
# The agent's tmux window and the human's shell window are two windows of one tmux server, and the agent runs as the
# user of that server: `tmux send-keys -t sandbox:shell ...` typed commands into the human's shell. A second server
# would only move the socket - one user, one mount namespace, nothing in the sandbox can tell the agent's processes
# from the human's - but Landlock can, for the agent's program alone: the window's script runs it as
#
#     python3 -I -S /sandbox/runtime.py --internal-confine-agent -- COMMAND ...
#
# which restricts the process for good (and so the agent and all it starts) in one thing: it cannot resolve the path
# of the tmux server's socket (Landlock's right for a Unix socket's path, a recent Linux: ABI 9), nor link or move it out
# of its folder. Everything else is as before: no file, no other socket, no signal, no scope but the ptrace scope
# every Landlock domain has (it cannot read /proc/PID/{environ,fd,mem} of the human's shell, the server and the
# relays). The agent's `tmux` then finds no server of the sandbox: TMUX and TMUX_PANE are dropped and TMUX_TMPDIR names
# a folder of its own (its own tmux servers work, in /tmp), as the untrusted commands have it. The script around the
# agent (its end note, the exit file, a restart) and the relays' shells are not confined: they use the server.
# What holds, and what does not (review 0.2.80 B, security check 2026-12-13 F3/F4):
# - the tmux socket, the relays' sockets and /proc/PID/{fd,environ,mem} of the processes outside the agent's domain
#   (Landlock: tested on Linux 7.3 - a confined process gets EACCES on all of them; an unconfined one, one on a kernel
#   without the right, opens them). The relays are not dumpable as well (not_dumpable: no /proc/PID/fd of theirs for a
#   process of the same user, confined or not), so the pipes they hold to the supervisor are not written into.
# - the ptys: NOT covered by Landlock. Every pty of the sandbox is in one devpts instance with one user, so the agent can
#   open /dev/pts/N of the human's shells, read what is typed there and paint into it. TIOCEXCL (exclusive_tty) closes
#   a second open for a process without CAP_SYS_ADMIN - but the kernel applies it to the command's own open of
#   /dev/tty too (tested), so git's login prompt, sudo and a pinentry would fail in an exclusive shell. It is set on the
#   attach client's pty (tmux's client alone: every key passes through it) always, and on the shell window's and
#   `sandbox-ai shell`'s when SANDBOX_AI_EXCLUSIVE_SHELL=1 (--env of the start). Not built: a devpts instance of its own
#   for the agent's tree (a mount namespace made by a privileged helper before Firejail drops the capabilities, the
#   tmux server's windows for the human in the other instance) - it needs a live Podman or Bubblewrap to be tried.
# A kernel without the right (the macOS machine's, an older Linux) cannot do it: the agent starts as before and
# says so in its window. tmux in this terminal (no session; its socket in /tmp, where the agent makes sockets of its
# own after this) is left out for the same reason, and said.
AGENT_CONFINE = "--internal-confine-agent"
AGENT_TMUX_TMPDIR = "/tmp/.sandbox-ai-agent-tmux"
AGENT_UNIX_ONLY = LL_FS_RESOLVE_UNIX | LL_FS_REFER
AGENT_SCRATCH = ("/tmp", "/var/tmp", "/dev/shm")
TMUX_SOCKET_FOLDER = LazyRegex(r"tmux-[0-9]+")
AGENT_TMUX_DROPPED = ("TMUX", "TMUX_PANE")


def tmux_socket_of(environ):
    """The path of the tmux server's socket that ENVIRON (a window's) names - TMUX is "SOCKET,PID,SESSION" - or None."""
    path = str((environ or {}).get("TMUX") or "").split(",", 1)[0]
    return path if path.startswith("/") else None


def agent_hidden(environ):
    """(paths, why): what the agent's program may not resolve - the folder tmux-UID of the server's socket in ENVIRON
    (the real place, as Landlock holds places), else the socket, and the terminals' relays beside it - and why there is
    nothing to hide, where that is worth a word (a window without a tmux server: nothing, no word)."""
    socket_path = tmux_socket_of(environ)
    if not socket_path:
        return [], None
    real = os.path.realpath(socket_path)
    folder = os.path.dirname(real)
    hidden = folder if TMUX_SOCKET_FOLDER.fullmatch(os.path.basename(folder)) else real
    if any(hidden == path or hidden.startswith(path + "/") for path in AGENT_SCRATCH):
        return [], "tmux's socket lies where the agent makes sockets of its own (tmux in this terminal, no session)"
    # The terminals' relays (`sandbox-ai attach` and `shell`: RELAY_DIR and, before 0.1.117, two sockets of the folder
    # itself) take any process of the sandbox's connection and run its tmux client and its commands in the guard, outside
    # this confinement: a confined agent that asked the shell relay for `tmux send-keys -t sandbox:shell ...`, or typed
    # the tmux prefix into the attach relay, reached the shell window all the same (review 0.2.78 B). They are the
    # human's: the human's clients reach them from outside (the session's folder on the host).
    base = os.path.dirname(hidden)
    found = [hidden]
    for path in (f"{base}/relay", f"{base}/attach.sock", f"{base}/shell.sock", RELAY_DIR, ATTACH_SOCKET, SHELL_SOCKET):
        if os.path.lexists(path):
            real_path = os.path.realpath(path)
            if not any(real_path == item or real_path.startswith(item + "/") for item in found):
                found.append(real_path)
    return found, None


def agent_environment(environ):
    """ENVIRON for the confined agent: no TMUX, TMUX_PANE (the server it cannot reach), TMUX_TMPDIR a folder of its own
    (made here; dropped where it cannot be)."""
    kept = {name: value for name, value in environ.items() if name not in AGENT_TMUX_DROPPED}
    try:
        os.makedirs(AGENT_TMUX_TMPDIR, mode=0o700, exist_ok=True)
        kept["TMUX_TMPDIR"] = AGENT_TMUX_TMPDIR
    except OSError:
        kept.pop("TMUX_TMPDIR", None)
    return kept


def confined_agent(command):
    """COMMAND (the agent's program and its arguments) behind agent_window_confine, as a tmux window starts it."""
    return [*SUPERVISOR_PYTHON, "/sandbox/runtime.py", AGENT_CONFINE, "--", *command]


AGENT_FROM_CONFIG = "--from-config"


def confined_from_config(key):
    """The command KEY ("agent", or "companion:NAME") of the session's config (SESSION_CONFIG: the host writes it,
    read-only for the sandbox) behind agent_window_confine, as a tmux window starts it whose command line is longer
    than one tmux command carries (tmux_command)."""
    return [*SUPERVISOR_PYTHON, "/sandbox/runtime.py", AGENT_CONFINE, AGENT_FROM_CONFIG, str(SESSION_CONFIG), key]


def config_command(path, key):
    """The command KEY names in the session's config PATH: "agent" its command, "companion:NAME" that companion's
    (companion_tabs); ValueError (or OSError) when there is none."""
    with open(path, "rb") as stream:
        cfg = json.loads(stream.read(16 << 20))
    command = None
    if isinstance(cfg, dict) and key == "agent":
        command = cfg.get("command")
    elif isinstance(cfg, dict) and key.startswith("companion:"):
        command = next((item[1] for item in cfg.get("companion_tabs") or []
                        if isinstance(item, list) and len(item) == 2 and item[0] == key[len("companion:"):]), None)
    if not (isinstance(command, list) and command and all(isinstance(word, str) for word in command)):
        raise ValueError(f"the session's config {path} has no command {key}")
    return command


def agent_window_confine(arguments, environ=None, execute=None, out=None, libc=None):
    """--internal-confine-agent [--] COMMAND ... (or --from-config CONFIG KEY: config_command): COMMAND in this
    process's place, without a way to the tmux server's socket (above). A kernel that cannot, or a socket in the agent's scratch folders: COMMAND as it is, with one line
    on why; never a refusal to start. 127 / 126 when COMMAND cannot be started, 2 for no command."""
    environ = dict(os.environ if environ is None else environ)
    out = out or sys.stderr
    arguments = list(arguments)
    if arguments[:1] == ["--"]:
        arguments.pop(0)
    elif arguments[:1] == [AGENT_FROM_CONFIG] and len(arguments) == 3:  # (confined_from_config)
        try:
            arguments = config_command(arguments[1], arguments[2])
        except (OSError, ValueError, RecursionError) as exc:
            print(f"agent-sandbox: the agent's command was not found: {printable_text(str(exc), 300)}", file=out)
            return 2
    if not arguments:
        print("agent-sandbox: no command; usage: --internal-confine-agent [--] COMMAND [ARGUMENT]... or "
              f"{AGENT_FROM_CONFIG} CONFIG KEY", file=out)
        return 2
    hidden, why = agent_hidden(environ)
    try:
        if hidden:
            support = landlock_supported(libc)
            if not support["unix"]:
                raise OSError(0, f"this kernel's Landlock (ABI {support['abi']}) has no right for a Unix socket's path")
            paths, _ = untrusted_paths(set(hidden))
            landlock_restrict([], paths, support, libc, only=AGENT_UNIX_ONLY, scope=False)
            environ = agent_environment(environ)
            why = None
    except OSError as exc:
        why = str(exc.strerror or exc) if exc.errno else str(exc)
        # Unconfined, its tmux still names no server of the sandbox (security review 2026-12-21, G-01): a hint, not a
        # wall - the socket's path can be named - but a plain `tmux send-keys` no longer reaches the shell window.
        environ = agent_environment(environ)
    if why:
        print(f"agent-sandbox: the shell window can be addressed by the agent's tmux: {why}", file=out)
    try:
        (execute or os.execvpe)(arguments[0], arguments, environ)
    except OSError as exc:
        print(f"agent-sandbox: {printable_text(arguments[0], 200)}: {exc.strerror or exc}", file=out)
        return 127 if isinstance(exc, FileNotFoundError) else 126
    return 0
