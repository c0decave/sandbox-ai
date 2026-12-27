# Part 5 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
# --- spend: what the model requests cost, and the budgets that stop a run -----------------------------------------
#
# The proxy counts each model request's tokens from its answer (UsageScanner: streamed or not), prices them with the
# table the launcher gave it (proxy.json "spend": sandbox/prices.json with your own prices over it) and appends one
# line per request to spend-TIME-RUN.jsonl in the run's log directory (a descriptor the supervisor opened for it).
# Before a request to a provider billed per token it checks the run's budgets (--budget, `sandbox-ai spend limit`):
# one used up refuses it with a sandbox-ai: error in the API's own shape - a request under way is never cut. The human
# raises a budget during the run (`sandbox-ai spend raise`: control op "spend", SPEND_CONTROL in the proxy's run
# directory, read again when it changes); the launcher tells what other runs spent meanwhile the same way.

SPEND_ENV = "SANDBOX_AI_SPEND_FD"     # the descriptor of the spend log the proxy appends to
SPEND_CONTROL = "spend-control.json"  # in PROXY_RUN: {"raised": USD, "others": {budget id: USD}}
SPEND_WARN = 0.8                      # a budget's share at which the human is told (and again at 1.0)
SPEND_HOSTS = {"api.anthropic.com": "anthropic", "api.openai.com": "openai", "chatgpt.com": "openai",
               "generativelanguage.googleapis.com": "google", "openrouter.ai": "openrouter",
               "api.deepseek.com": "deepseek", "api.x.ai": "xai", "api.mistral.ai": "mistral",
               "api.melious.ai": "melious",
               "api.groq.com": "groq", "api.nousresearch.com": "nous", "api.letta.com": "letta"}
# The providers whose answers say what the request cost (OpenRouter: usage.cost; Melious: billing_cost): the meter
# counts that (SpendMeter.record's REPORTED), not a price table's guess - and for models no table knows.
SPEND_REPORTING = ("openrouter", "melious")
SPEND_LOCAL_KINDS = ("ollama", "lmstudio", "llamacpp", "vllm")
SPEND_CGNAT = ipaddress.ip_network("100.64.0.0/10")
SPEND_TOKENS = ("in", "cached", "write", "write_1h", "out", "reasoning")
SPEND_MODEL = LazyRegex(r"[\w.:/@+-]{1,200}", re.ASCII)
SPEND_REQUEST_MODEL = LazyRegex(rb'\s*\{[^{}\[\]]{0,2000}?"model"\s*:\s*"([\w.:/@+-]{1,200})"', re.ASCII)
SPEND_PRICE_KEYS = ("in", "out", "cached", "write", "write_1h")
# What may follow a model's name in the table: a date, a version (Bedrock's -v1:0), -latest
# Bedrock's model ids: anthropic.MODEL, with a cross-region inference profile's region before it (us., eu., apac.,
# jp., au., global., us-gov. ...)
SPEND_BEDROCK = LazyRegex(r"^(?:[a-z]{2,6}(?:-[a-z]{2,6})?\.)?anthropic\.")
SPEND_SUFFIX = LazyRegex(r"(?:-\d{8}|-\d{4}-\d{2}-\d{2})?(?:-v\d+)?(?::[\w.-]*)?(?:-latest)?")


SPEND_QUERY_KEY = LazyRegex(rb"[?&](?:api[_-]?key|key|access[_-]?token|token)=", re.I)
SPEND_KEY_HEADER = LazyRegex(rb"(?:key|token)$|^proxy-authorization$", re.I)  # (not authorization: looked at itself)


class WebSocketFrames:
    """The payloads of a WebSocket's frames as they pass (RFC 6455: FIN/RSV/opcode, a length of 7, 16 or 64 bits, a
    client's masking key), those of a client unmasked: feed(DATA) gives the payload pieces DATA holds, of any frame
    (data and control), wherever a frame or its head is cut. "packed": a frame had RSV1 set - permessage-deflate, whose
    payload is not what the server reads."""

    def __init__(self):
        self.head, self.left, self.mask, self.offset, self.packed = b"", 0, None, 0, False

    def feed(self, data):
        pieces = []
        while data:
            if self.left:
                piece, data = data[:self.left], data[self.left:]
                self.left -= len(piece)
                if self.mask is not None:
                    key = (self.mask * (len(piece) // 4 + 2))[self.offset % 4:self.offset % 4 + len(piece)]
                    self.offset += len(piece)
                    piece = (int.from_bytes(piece, "big") ^ int.from_bytes(key, "big")).to_bytes(len(piece), "big")
                pieces.append(piece)
                continue
            need = 2
            if len(self.head) >= 2:
                size = self.head[1] & 0x7F
                need += (2 if size == 126 else 8 if size == 127 else 0) + (4 if self.head[1] & 0x80 else 0)
            if len(self.head) < need:
                take = need - len(self.head)
                self.head, data = self.head + data[:take], data[take:]
                continue  # (its first two bytes say how long the head is)
            size, at = self.head[1] & 0x7F, 2
            if size >= 126:
                at = 4 if size == 126 else 10
                size = int.from_bytes(self.head[2:at], "big")
            self.packed = self.packed or bool(self.head[0] & 0x40)
            self.mask = self.head[at:at + 4] if self.head[1] & 0x80 else None
            self.head, self.left, self.offset = b"", size, 0
        return pieces


class WebSocketGuard:
    """What a WebSocket's client sends after the handshake, searched as a request's body is: guard(DATA) for each piece
    before it goes on (relay's OUTBOUND). After the 101 the proxy only relayed: a canary token, or a secret the secret
    guard holds, went out in a frame - masked, as every client's frame is (the user's security check 2026-12-13,
    F1+P1). The frames are read as the server reads them (WebSocketFrames; the handshake offers no permessage-deflate
    then): a canary token raises CanaryRefused where the run blocks (canary_found: reported as context on the way to
    the model provider), and CHECK (the request's SecretCheck) takes what the secret guard finds, SecretRefused where
    it holds. ENTRY (the record of the upgraded connection) gets what was found. Frames that cannot be read (a parser's
    error, RSV1) pass unread and the record says so ("websocket_unread"): never a broken connection for it."""

    def __init__(self, server, entry, record, origin, check=None):
        self.server, self.entry, self.record, self.origin, self.check = server, entry, record, origin, check
        forms = canary_matchers(server)[0]
        self.forms, self.keep = (forms or None), max(forms.longest - 1, 0) if forms else 0
        self.frames, self.tail, self.unread = WebSocketFrames(), b"", False
        self.hold = False  # (as secret_request: nothing is held where the run only reports, or on the provider's way)
        if check is not None:
            check.entry, check.past = entry, False
            check.scan = SecretScan(check.guard, check.home, check.context, [])
            self.hold = not check.context and check.guard.strictest != "report"

    def __call__(self, data):
        if self.unread:
            return
        try:
            pieces = self.frames.feed(data)
        except Exception as exc:  # noqa: BLE001 - what cannot be read passes unread, and is said
            self.unread, self.entry["websocket_unread"] = True, type(exc).__name__
            return
        if self.frames.packed:
            self.unread, self.entry["websocket_unread"] = True, "permessage-deflate"
            return
        for piece in pieces:
            if self.forms is not None and piece:
                window = self.tail + piece
                hit = self.forms.find(window)
                self.tail = window[-self.keep:] if self.keep else b""
                if hit is not None:
                    hit["encoding"] = f"{hit.get('encoding') or 'plain'}+websocket"
                    canary_found(self.server, hit, "body", self.entry, self.record, self.origin)
            if self.check is not None and piece:
                self.check.take(self.check.searched(piece, self.hold))


def spend_billing(host, path, head, llm_target=None):
    """How a model request is paid: "local" (an --llm server of your own: no cost), "subscription" (a login to a
    plan - Claude Pro/Max, ChatGPT - with no price per token) or "api" (per token). HEAD: the request as it goes
    upstream (after the proxy added its keys); only the names of its credential headers and the form of an
    Authorization value are looked at, never kept."""
    if llm_target is not None:
        if llm_target.get("kind") in SPEND_LOCAL_KINDS or llm_target.get("scheme") == "http":
            return "local"
        addresses = [a for a in llm_target.get("addresses") or [] if isinstance(a, str)]
        with contextlib.suppress(ValueError):
            # your own networks: private, loopback, link-local, CGNAT (Tailscale's 100.64.0.0/10)
            if addresses and all(any((ip.is_private, ip.is_loopback, ip.is_link_local,
                                      ip.version == 4 and ip in SPEND_CGNAT))
                                 for ip in map(ipaddress.ip_address, addresses)):
                return "local"
        return "api"
    host = (host or "").lower().rsplit(":", 1)[0] if (host or "").count(":") == 1 else (host or "").lower()
    if host == "chatgpt.com" or host.endswith(".chatgpt.com"):
        return "subscription"  # (only a ChatGPT login reaches its backend: an API key does not)
    request, *lines = (head or b"").split(b"\r\n")
    names = [line.split(b":", 1)[0].strip().lower() for line in lines if b":" in line]
    if b"x-api-key" in names or b"api-key" in names or b"x-goog-api-key" in names:
        return "api"
    # A plan's token says "subscription" only as the one credential of the request: beside a key in the query
    # (Google's ?key=), a second Authorization or another header that carries a key or token (a gateway's), the
    # other one pays - a made-up plan token beside it is no way around a budget.
    if SPEND_QUERY_KEY.search(request) or SPEND_QUERY_KEY.search((path or "").encode("utf-8", "replace")) or \
            names.count(b"authorization") > 1 or any(SPEND_KEY_HEADER.search(name) for name in names):
        return "api"
    for line in lines:
        # Only the credential itself says so (Claude Code's OAuth access token of a Claude plan; a key of the API is
        # never one), never a header the agent may add to any request (anthropic-beta: oauth-...): a budget is not
        # got around that way - a made-up token gets no answer that costs anything.
        name, _, value = line.partition(b":")
        name, value = name.strip().lower(), value.strip()
        if name == b"authorization" and value[:7].lower() == b"bearer " and value[7:].strip().startswith(b"sk-ant-oat"):
            return "subscription"
    return "api"


def spend_host(origin):
    """The provider of ORIGIN when it is a known model API billed per token (SPEND_HOSTS), else None."""
    bare = (origin or "").lower()
    bare = bare.rsplit(":", 1)[0] if bare.count(":") == 1 else bare.strip("[]")
    for name, provider in SPEND_HOSTS.items():
        if bare == name or bare.endswith("." + name):
            return provider
    return None


def spend_provider(host, model=None, prices=None, llm_target=None):
    """The provider a request went to: an --llm endpoint by its name, a known host (SPEND_HOSTS), else the provider
    of the price table that knows MODEL, else the host itself."""
    if llm_target is not None:
        return f"llm:{llm_target.get('name')}"
    known = spend_host(host)
    if known:
        return known
    bare = (host or "").lower()
    bare = bare.rsplit(":", 1)[0] if bare.count(":") == 1 else bare.strip("[]")
    found = spend_price(prices, None, model)
    return found[0] if found else (bare or "unknown")


def spend_reported(found, host, llm_target=None):
    """The cost (USD) the provider's own answer reports (UsageScanner's "cost"), or None: only from a provider that
    reports it (SPEND_REPORTING) - at its own host or as the --llm endpoint's. FOUND: UsageScanner.result()."""
    cost = found.get("cost") if isinstance(found, dict) else None
    if cost is None:
        return None
    where = llm_target.get("host") if llm_target is not None else host
    return cost if spend_host(where) in SPEND_REPORTING else None


# -- the limits an account or an API key has left (usage limits): what the answers' headers of the model APIs say ------
# The proxy reads them from the real traffic (nothing is asked of a provider for them) into one normalised record:
#   {"provider", "kind" (api | subscription | key), "alias", "plan", "windows": [{"name", "bucket" (minute: a
#    per-minute bucket; window: a 5 h, weekly, monthly ... allowance), "scope", "used_pct", "remaining", "limit",
#    "resets_at" (epoch seconds), "status"}], "credits", "status" (ok | reached), "reached": [names], "retry_after",
#    "http", "seen_at"}
# and writes it into the run's spend log ("limits" lines: LimitsRecorder); the launcher's limits.py keeps the latest
# per provider and account. Never the key or the login itself: an alias (the --llm server's name, "login") or a short
# fingerprint of the key.
LIMIT_HOSTS = {**SPEND_HOSTS, "opencode.ai": "opencode"}
LIMIT_DURATION = LazyRegex(r"(?:\d+(?:\.\d+)?(?:ms|h|m|s))+")
LIMIT_DURATION_PART = LazyRegex(r"(\d+(?:\.\d+)?)(ms|h|m|s)")
LIMIT_UNITS = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0}
LIMIT_UNIFIED = LazyRegex(r"anthropic-ratelimit-unified-([a-z0-9_]+)-(utilization|status|reset)")
LIMIT_ANTHROPIC = LazyRegex(r"anthropic-ratelimit-(requests|tokens|input-tokens|output-tokens)-(limit|remaining|reset)")
LIMIT_CODEX = LazyRegex(r"x-codex-(?:([a-z0-9_]+)-)?(primary|secondary)-(used-percent|window-minutes|reset-at|"
                        r"reset-after-seconds)")
LIMIT_OPENAI = LazyRegex(r"x-ratelimit-(limit|remaining|reset)-(requests|tokens)")
LIMIT_MISTRAL = LazyRegex(r"x-ratelimit-(limit|remaining)-(tokens|req)-(minute|day|month)")
LIMIT_WINDOW_NAMES = {"5h": "5h", "7d": "weekly", "30d": "monthly", "1d": "daily", "24h": "daily",
                      # (a plan's weekly limits of one model family: the names the poll of the plan gives them)
                      "7d_opus": "weekly-opus", "7d_sonnet": "weekly-sonnet"}
LIMIT_REACHED_STATUS = ("rejected", "limit_reached", "exceeded", "blocked", "exhausted", "reached")
LIMIT_FINGERPRINT = b"sandbox-ai limits\0"
LIMIT_WRITE_SECONDS = 60.0  # a record of one account is written at most this often (more at once when it reached a limit)
LIMIT_HORIZON = 5 * 366 * 86400.0  # seconds: a reset or a Retry-After further than this from now is no time (a hostile header)
LIMIT_WINDOWS_MAX = 32  # windows one answer's record holds (a server can name as many as its headers have room for)


def rate_number(value):
    """VALUE (a header's text or a number) as a finite float from 0 up to 1e15, else None."""
    if isinstance(value, bool):
        return None
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and 0 <= number < 1e15 else None


def rate_text(value, size=40):
    """VALUE (a header's text) as plain printable ASCII of at most SIZE characters: what a server sends is shown in the
    texts of the app, the notifications and the command line."""
    return "".join(char for char in str(value) if " " <= char < "\x7f")[:size].strip()


def rate_reset(value, now=None):
    """When a limit resets, as epoch seconds, from a header's VALUE: an RFC 3339 time (Anthropic's), a number (epoch
    seconds or milliseconds when it is large, else seconds from NOW) or a duration like "6m0s" (OpenAI's, Groq's);
    None when it is none of them."""
    now = time.time() if now is None else now
    text = str(value if value is not None else "").strip()
    if not text:
        return None
    found = rate_moment(text, now)
    # (a time further than LIMIT_HORIZON from now is none: "9999...h" is infinity, and no clock formats 1e14 seconds)
    return found if found is not None and math.isfinite(found) and abs(found - now) <= LIMIT_HORIZON else None


def rate_moment(text, now):
    """The epoch seconds TEXT (a non-empty header value) names, unbounded (rate_reset bounds it); None where it names none."""
    if LIMIT_DURATION.fullmatch(text):
        return round(now + sum(float(number) * LIMIT_UNITS[unit] for number, unit in LIMIT_DURATION_PART.findall(text)),
                     3)
    number = rate_number(text)
    if number is not None:
        if number >= 1e11:
            number /= 1000.0  # milliseconds
        return number if number >= 1e9 else round(now + number, 3)
    import datetime
    try:
        found = datetime.datetime.fromisoformat(text.replace("Z", "+00:00").replace("z", "+00:00"))
        if found.tzinfo is None:
            found = found.replace(tzinfo=datetime.timezone.utc)
        return round(found.timestamp(), 3)
    except (ValueError, OverflowError, OSError):
        return None


def rate_seconds(value):
    """VALUE (a header's text: Retry-After, a count of seconds) as seconds from 0 up to LIMIT_HORIZON, else None."""
    number = rate_number(value)
    return number if number is not None and number <= LIMIT_HORIZON else None


def rate_window(name, bucket, scope=None, limit=None, remaining=None, used_pct=None, resets_at=None, status=None):
    """One window of a limits record: its NAME (minute, 5h, weekly, monthly, daily ...), BUCKET ("minute": a bucket
    that refills as it is used; "window": an allowance of the account that resets at a time), the SCOPE it counts
    (requests, tokens ...), the LIMIT, what REMAINS, the share USED_PCT used (worked out from the other two when
    not given), when it RESETS_AT and the provider's STATUS word; the fields that are none left out."""
    if used_pct is None and limit and remaining is not None and limit > 0:
        used_pct = (limit - remaining) * 100.0 / limit
    window = {"name": name, "bucket": bucket}
    for key, value in (("scope", scope), ("limit", limit), ("remaining", remaining),
                       ("used_pct", None if used_pct is None else round(max(0.0, min(float(used_pct), 1000.0)), 1)),
                       ("resets_at", resets_at), ("status", rate_text(status) if status else None)):
        if value is not None:
            window[key] = value
    return window


def rate_window_name(minutes):
    """The name of a window of MINUTES minutes (300: 5h, 10080: weekly, 43200: monthly, 1440: daily)."""
    minutes = int(minutes)
    named = {300: "5h", 10080: "weekly", 43200: "monthly", 1440: "daily"}
    if minutes in named:
        return named[minutes]
    return f"{minutes // 60}h" if minutes >= 60 and minutes % 60 == 0 else f"{minutes}min"


def rate_limit_record(provider, headers, now=None, kind=None, status=None):
    """The limits record of the answer HEADERS ([[name, value]]) of PROVIDER (LIMIT_HOSTS' names, "llm:NAME" for an
    --llm server), or None when they say none. KIND (api, subscription, key) is the account's, STATUS the answer's
    HTTP status (a 429 says which limit was reached and, with Retry-After, when it resets). Anthropic's per-minute
    buckets and Claude plans' 5 h and 7 d utilisation, OpenAI's and Groq's x-ratelimit-*, Codex's ChatGPT plan
    windows, Mistral's and the plain x-ratelimit-* ones are read; never raises."""
    try:
        now = time.time() if now is None else now
        low = {str(name).strip().lower(): str(value).strip() for name, value in headers or []}
        windows, credits, plan, extra = [], None, None, {}
        for name, value in low.items():  # Claude plans: the 5 h and 7 d windows (utilisation 0..1, can pass 1)
            found = LIMIT_UNIFIED.fullmatch(name)
            if found and found[1] not in ("overage", "fallback") and found[2] == "utilization":
                span = found[1]
                share = rate_number(value)
                if share is not None:
                    windows.append(rate_window(LIMIT_WINDOW_NAMES.get(span, span.replace("_", "-")), "window",
                                               used_pct=share * 100.0,
                                               resets_at=rate_reset(low.get(f"anthropic-ratelimit-unified-{span}-reset"),
                                                                    now),
                                               status=low.get(f"anthropic-ratelimit-unified-{span}-status")))
        if windows:
            kind = "subscription"
            for name in ("representative-claim", "overage-status", "fallback-percentage"):
                if low.get(f"anthropic-ratelimit-unified-{name}"):
                    extra[name] = rate_text(low[f"anthropic-ratelimit-unified-{name}"], 60)
        scopes = {}
        for name, value in low.items():  # Anthropic's API: per-minute buckets
            found = LIMIT_ANTHROPIC.fullmatch(name)
            if found:
                scopes.setdefault(found[1], {})[found[2]] = value
        for scope, fields in scopes.items():
            windows.append(rate_window("minute", "minute", scope.replace("-", "_"), rate_number(fields.get("limit")),
                                       rate_number(fields.get("remaining")),
                                       resets_at=rate_reset(fields.get("reset"), now)))
        codex = {}
        for name, value in low.items():  # Codex on a ChatGPT login: the plan's windows
            found = LIMIT_CODEX.fullmatch(name)
            if found:
                codex.setdefault((found[1], found[2]), {})[found[3]] = value
        for (limit_id, which), fields in sorted(codex.items(), key=lambda item: (item[0][0] or "", item[0][1])):
            share, minutes = rate_number(fields.get("used-percent")), rate_number(fields.get("window-minutes"))
            if share is None:
                continue
            after = rate_seconds(fields.get("reset-after-seconds"))
            minutes = minutes if minutes is not None and minutes <= LIMIT_HORIZON / 60 else None
            windows.append(rate_window(rate_window_name(minutes) if minutes else
                                       "5h" if which == "primary" else "weekly", "window",
                                       limit_id.replace("_", "-") if limit_id else None, used_pct=share,
                                       resets_at=rate_reset(fields.get("reset-at"), now) if "reset-at" in fields
                                       else None if after is None else round(now + after, 3)))
        if codex:
            kind = "subscription"
            plan = rate_text(low.get("x-codex-plan-type")) or plan
            has, unlimited, balance = (low.get(f"x-codex-credits-{n}") for n in ("has-credits", "unlimited", "balance"))
            if has is not None or unlimited is not None or balance is not None:
                credits = {key: value for key, value in (
                    ("has", None if has is None else has.lower() == "true"),
                    ("unlimited", None if unlimited is None else unlimited.lower() == "true"),
                    ("balance", rate_number(balance))) if value is not None}
        shapes = {}
        for name, value in low.items():  # OpenAI's, Groq's and the OpenAI-like APIs'
            found = LIMIT_OPENAI.fullmatch(name)
            if found:
                shapes.setdefault(found[2], {})[found[1]] = value
        for scope, fields in shapes.items():
            daily = provider == "groq" and scope == "requests"  # (Groq's request limit is per day)
            windows.append(rate_window("daily" if daily else "minute", "window" if daily else "minute", scope,
                                       rate_number(fields.get("limit")), rate_number(fields.get("remaining")),
                                       resets_at=rate_reset(fields.get("reset"), now)))
        for name, value in low.items():  # Mistral's
            found = LIMIT_MISTRAL.fullmatch(name)
            if found and found[1] == "limit":
                period = {"minute": "minute", "day": "daily", "month": "monthly"}[found[3]]
                scope = "requests" if found[2] == "req" else "tokens"
                windows.append(rate_window(period, "minute" if period == "minute" else "window", scope,
                                           rate_number(value),
                                           rate_number(low.get(f"x-ratelimit-remaining-{found[2]}-{found[3]}"))))
        if not windows and low.get("x-ratelimit-limit") and low.get("x-ratelimit-remaining") is not None:
            windows.append(rate_window("minute", "minute", None, rate_number(low["x-ratelimit-limit"]),  # (Melious')
                                       rate_number(low["x-ratelimit-remaining"]),
                                       resets_at=rate_reset(low.get("x-ratelimit-reset"), now)))
        windows = [w for w in windows if any(key in w for key in ("limit", "remaining", "used_pct", "resets_at"))
                   ][:LIMIT_WINDOWS_MAX]
        retry = rate_seconds(low.get("retry-after"))
        if not windows and credits is None and status != 429:
            return None
        reached = [window["name"] + (f"/{window['scope']}" if window.get("scope") else "") for window in windows
                   if (window.get("used_pct") or 0) >= 100 or
                   (window.get("limit") and window.get("remaining") is not None and window["remaining"] <= 0) or
                   str(window.get("status") or "").lower() in LIMIT_REACHED_STATUS]
        if low.get("x-codex-rate-limit-reached-type"):
            extra["reached_type"] = rate_text(low["x-codex-rate-limit-reached-type"], 60)
            reached = reached or [window["name"] for window in windows if window["bucket"] == "window"][:1] or ["limit"]
        if status == 429 and not reached:
            reached = ["rate limit"]  # a 429 is a limit reached, whichever header says which
        record = {"provider": provider, "kind": kind or "api", "windows": windows,
                  "status": "reached" if reached else "ok", "seen_at": round(now, 3)}
        for key, value in (("plan", plan), ("credits", credits), ("reached", reached or None),
                           ("retry_after", retry), ("http", status if isinstance(status, int) else None),
                           ("extra", extra or None)):
            if value is not None:
                record[key] = value
        if retry is not None and status == 429:
            record["resets_at"] = round(now + retry, 3)  # (when no window says it: this one)
        return record
    except Exception:  # noqa: BLE001 - a header of an unexpected shape never fails a request
        return None


def limits_bare(origin):
    """The host of ORIGIN (a name or an address, with a port) in lower case."""
    bare = (origin or "").lower()
    if bare.startswith("["):  # ([address]:port)
        return bare[1:].partition("]")[0]
    return bare.rsplit(":", 1)[0] if bare.count(":") == 1 else bare


def limits_host(origin):
    """The provider (LIMIT_HOSTS) whose host ORIGIN is, else None."""
    bare = limits_bare(origin)
    for name, provider in LIMIT_HOSTS.items():
        if bare == name or bare.endswith("." + name):
            return provider
    return None


def limits_provider(origin, headers=None, llm_target=None):
    """The provider whose limits an answer says, from the request's ORIGIN (a host, LIMIT_HOSTS), else from the
    headers' names, "llm:NAME" for an --llm server that is none of the known hosts; None where none is known."""
    if llm_target is not None:
        known = LIMIT_HOSTS.get((llm_target.get("host") or "").lower()) or spend_host(llm_target.get("host"))
        return known or f"llm:{llm_target.get('name')}"
    known = limits_host(origin)
    if known:
        return known
    bare = limits_bare(origin)
    names = " ".join(str(name).lower() for name, _ in headers or [])
    if "anthropic-ratelimit-" in names:
        return "anthropic"
    if "x-codex-" in names:
        return "openai"
    return bare or None


def limits_alias(llm_target, headers, kind, via=None, account=None):
    """What names the account of a request in the limits record, never the key or the token: the --llm server's name,
    VIA (the host of a server that is none of the model APIs' own: whatever it sends in its headers is the account of that
    server alone, never the plan login or the keys of a provider - the agent can reach any host it was let to), for a
    plan "login-" and 8 hex digits of a salted SHA-256 of its ACCOUNT (limits_account: its token changes every hour; two
    logins - a session's own and the central one - are two accounts, never one record whose windows are now one's, now
    the other's), "login" without one, else "key-" and 8 hex digits of a salted SHA-256 of the key."""
    if llm_target is not None and llm_target.get("name"):
        return str(llm_target["name"])[:64]
    if via:
        return "via " + rate_text(via, 60)
    if kind == "subscription":
        return limits_login_alias(account)
    secret = header(headers or [], "x-api-key") or header(headers or [], "api-key") or ""
    if not secret:
        value = header(headers or [], "authorization") or ""
        secret = value[7:].strip() if value[:7].lower() == "bearer " else value.strip()
    if not secret:
        return "key"
    return "key-" + hashlib.sha256(LIMIT_FINGERPRINT + secret.encode("utf-8", "replace")).hexdigest()[:8]


def limits_account(headers, reply_headers):
    """The account of a plan login's request, as the provider names it (never its token): the organization Anthropic's
    answer says (anthropic-organization-id), the ChatGPT account Codex sends (chatgpt-account-id); else None."""
    found = header(reply_headers or [], "anthropic-organization-id") or header(headers or [], "chatgpt-account-id")
    return found.strip()[:200] if isinstance(found, str) and found.strip() else None


def limits_login_alias(account):
    """The alias of a plan login (limits_alias): "login-" and 8 hex digits of a salted SHA-256 of ACCOUNT, "login"
    without one."""
    if not account:
        return "login"
    return "login-" + hashlib.sha256(LIMIT_FINGERPRINT + str(account).encode("utf-8", "replace")).hexdigest()[:8]


def rate_limit_reason(data):
    """What a 429's JSON body (bytes) says beyond the headers: Anthropic's spend limit of the workspace or the
    organization (error.details.error_code enforced_spend_limit_reached) as the window name "spend limit", else None."""
    try:
        document = json.loads(data) if data else None
    except (ValueError, RecursionError, UnicodeDecodeError):
        return None
    error = document.get("error") if isinstance(document, dict) else None
    details = error.get("details") if isinstance(error, dict) else None
    code = details.get("error_code") if isinstance(details, dict) else None
    return "spend limit" if code == "enforced_spend_limit_reached" else None


class LimitsRecorder:
    """In the proxy: the limits records of the answers, one line each into the run's spend log ({"event": "limits"}),
    for one account at most every LIMIT_WRITE_SECONDS - at once (at most once a second) when the state changed to a
    limit reached. WRITE(record) writes a line (SpendMeter.write). Thread-safe."""

    def __init__(self, write, clock=time.time):
        self.write, self.clock = write, clock
        self.last, self.lock = {}, threading.Lock()

    def note(self, record, force=False):
        """True when RECORD was written (FORCE: whatever was written a moment ago)."""
        if not isinstance(record, dict) or not record.get("windows") and not record.get("reached"):
            return False
        key = (record.get("provider"), record.get("kind"), record.get("alias"))
        now = self.clock()
        with self.lock:
            before = self.last.get(key)
            state = (record.get("status"), tuple(record.get("reached") or ()))
            due = force or before is None or now - before[0] >= LIMIT_WRITE_SECONDS or \
                (state != before[1] and now - before[0] >= 1.0)
            if not due:
                return False
            if len(self.last) >= 256 and key not in self.last:
                self.last.pop(next(iter(self.last)))
            self.last[key] = (now, state)
        self.write({"event": "limits", **record})
        return True


def spend_model_key(model):
    """MODEL as the price table names it: lower case, without a vendor prefix (anthropic/..., models/...,
    anthropic. of Bedrock) or a Vertex @version."""
    model = str(model or "").strip().lower()
    model = model.removeprefix("models/")
    model = SPEND_BEDROCK.sub("", model, count=1)  # anthropic., and a cross-region profile's us., apac., jp. ...
    if "/" in model:
        model = model.rsplit("/", 1)[1]
    model = model.split("@", 1)[0]
    return model.replace(".", "-") if model.startswith("claude-") else model  # OpenRouter's claude-sonnet-4.5


def spend_price(prices, provider, model):
    """(provider, the table's model name, its price entry) of MODEL, or None: PROVIDER's table first, then every
    table. An entry names a model, also with a date or version after it (claude-sonnet-4-5 is
    claude-sonnet-4-5-20250929 too, gpt-5 gpt-5-2025-08-07 - never claude-sonnet-4-6 or gpt-5-mini: a model the table
    does not name has no price, never a guessed one)."""
    tables = (prices or {}).get("providers") if isinstance(prices, dict) else None
    if not isinstance(tables, dict) or not model:
        return None
    key = spend_model_key(model)
    order = ([provider] if provider in tables else []) + [name for name in tables if name != provider]
    for name in order:
        table = tables.get(name)
        if not isinstance(table, dict):
            continue
        best = None
        for entry, price in table.items():
            entry_key = str(entry).lower()
            if not isinstance(price, dict):
                continue
            if key == entry_key or (key.startswith(entry_key) and SPEND_SUFFIX.fullmatch(key[len(entry_key):])):
                if best is None or len(entry_key) > len(best[1]):
                    best = (name, entry_key, price)
        if best is not None:
            return best
    return None


def spend_next_end(until, period, now):
    """The end of the period (a day's, a month's) after the one that ended at UNTIL (the launcher's local midnight),
    the first one after NOW: a day 24 hours on, a month the days of that month on (a clock change moves it by an hour
    at most). None for another period."""
    if period not in ("day", "month"):
        return None
    while until <= now:
        if period == "day":
            until += 86400
        else:  # the local date at UNTIL lies within 12 hours of UTC's at noon of that day
            day = time.gmtime(until + 43200)
            leap = day.tm_year % 4 == 0 and (day.tm_year % 100 != 0 or day.tm_year % 400 == 0)
            until += (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[day.tm_mon - 1] * 86400
    return until


def spend_tokens(api, usage):
    """The tokens of a request's USAGE (UsageScanner's, any API) the same way for every API: {"in": input not read
    from or written to a cache, "cached": read from the cache, "write": written to it (Anthropic's; "write_1h" of them
    for an hour), "out": output (reasoning included), "reasoning": of the output, where the API says}."""
    usage = usage if isinstance(usage, dict) else {}

    def number(*keys):
        for key in keys:
            value = usage.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                return value
        return 0
    if api == "messages" or "cache_read_input_tokens" in usage or "cache_creation_input_tokens" in usage:
        # Anthropic's Messages API: input_tokens without the cache's
        write = number("cache_creation_input_tokens")
        return {"in": number("input_tokens"), "cached": number("cache_read_input_tokens"), "write": write,
                "write_1h": min(write, number("ephemeral_1h_input_tokens")), "out": number("output_tokens"),
                "reasoning": number("reasoning_tokens")}
    total = number("input_tokens", "prompt_tokens")
    cached = min(total, number("cached_tokens"))
    return {"in": total - cached, "cached": cached, "write": 0, "write_1h": 0,
            "out": number("output_tokens", "completion_tokens"), "reasoning": number("reasoning_tokens")}


def spend_cost(tokens, price):
    """USD of TOKENS (spend_tokens) at PRICE (USD per million tokens: "in", "out", "cached" - reading the cache,
    default "in" -, "write" - writing it for 5 minutes, default 1.25 "in" -, "write_1h" - default 2 "in"; "long":
    {"above": N, and the same keys} for a prompt of more than N tokens), or None without a price."""
    if not isinstance(price, dict):
        return None
    prompt = tokens.get("in", 0) + tokens.get("cached", 0) + tokens.get("write", 0)
    long = price.get("long")
    if isinstance(long, dict) and isinstance(long.get("above"), (int, float)) and prompt > long["above"]:
        price = {**price, **{k: v for k, v in long.items() if k in SPEND_PRICE_KEYS}}

    def rate(key, default=None):
        value = price.get(key)
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0 \
            else default
    base, out = rate("in"), rate("out")
    if base is None or out is None:
        return None
    write_1h = min(tokens.get("write_1h", 0), tokens.get("write", 0))
    total = (tokens.get("in", 0) * base + tokens.get("cached", 0) * rate("cached", base)
             + (tokens.get("write", 0) - write_1h) * rate("write", base * 1.25)
             + write_1h * rate("write_1h", base * 2) + tokens.get("out", 0) * out)
    return round(total / 1e6, 8)


def spend_refusal_reply(api, text):
    """The answer that refuses a model request (a budget used up): the API's own error shape, which the agents show
    (Anthropic's error.message, OpenAI's error.message with type insufficient_quota, which they do not retry)."""
    if api == "messages":
        document = {"type": "error", "error": {"type": "invalid_request_error", "message": text}}
    else:
        document = {"error": {"message": text, "type": "insufficient_quota", "code": "sandbox_ai_budget",
                              "param": None}}
    body = json.dumps(document).encode()
    return (b"HTTP/1.1 402 Payment Required\r\nContent-Type: application/json\r\nConnection: close\r\n"
            + b"Content-Length: %d\r\n\r\n" % len(body) + body)


# A model the table has no price for, on a run with a budget: counted at the table's highest input and output prices
# (never below these), said once per model in the spend log - an unknown model is no way around a budget.
SPEND_FALLBACK = {"in": 20.0, "out": 120.0}


def spend_fallback_price(prices):
    """{"in", "out"} (USD per million tokens) a model without a price is counted at under a budget: the highest input
    and output prices of PRICES (the proxy's table: the built-in one with yours over it, long prompts' too), at least
    SPEND_FALLBACK."""
    highest = dict(SPEND_FALLBACK)
    tables = prices.get("providers") if isinstance(prices, dict) else None
    for table in tables.values() if isinstance(tables, dict) else ():
        for entry in table.values() if isinstance(table, dict) else ():
            for price in (entry, entry.get("long")) if isinstance(entry, dict) else ():
                for key in ("in", "out") if isinstance(price, dict) else ():
                    value = price.get(key)
                    if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1e6:
                        highest[key] = max(highest[key], float(value))
    return highest


def json_bytes(text):
    """TEXT (JSON made of a parsed document with ensure_ascii=False) as the UTF-8 bytes that go on the wire. A lone
    surrogate - JSON's "\\ud83d", what JSON.stringify of a JavaScript agent writes for a text cut inside an emoji, and
    what a model server may stream - is no UTF-8: it goes on as the escape it came as (inside a JSON string, the only
    place one can be). A strict encode raised there: the relay dropped the request, and every later one of the
    conversation that keeps the message (review 0.2.80 a)."""
    return text.encode("utf-8", "backslashreplace")


def spend_include_usage(head, parts, headers, provider=None):
    """(HEAD, PARTS, added) of a Chat Completions request on a run with a budget: a streamed one ("stream": true)
    whose stream_options do not ask for the usage gets stream_options.include_usage true - its answer said no usage
    otherwise, and the meter could not count it (nor a budget hold it back). PROVIDER (SPEND_HOSTS' name of the
    host): at Mistral nothing is added to the stream's options (its streams carry the usage by default, and an option
    its API may not know is no risk worth taking for it); at OpenRouter every request gets
    usage.include true, which makes the answer say its cost. Nothing else of the body changes: without
    stream_options the field goes in front of the agent's bytes, unchanged; with them (another option, include_usage
    false) the body is written again from its JSON. The framing becomes a Content-Length. A body that is not plain
    JSON, not an object or larger than LLM_BODY_LIMIT passes as it came (added False)."""
    encoding = (header(headers, "content-encoding") or "identity").strip().lower()
    content_type = (header(headers, "content-type") or "").split(";")[0].strip().lower()
    if encoding != "identity":
        return head, parts, False
    raw, data, total = [], [], 0
    parts = iter(parts)
    for piece, payload in parts:
        raw.append((piece, payload))
        data.append(payload)
        total += len(payload)
        if total > LLM_BODY_LIMIT:
            return head, itertools.chain(raw, parts), False
    body = b"".join(data)
    start = len(body) - len(body.lstrip())
    if not (content_type == "application/json" or content_type.endswith("+json") or body[start:start + 1] == b"{"):
        return head, iter(raw), False
    try:
        document = json.loads(body)
    except (ValueError, RecursionError):
        return head, iter(raw), False
    if not isinstance(document, dict):
        return head, iter(raw), False
    options = document.get("stream_options")
    ask_usage = document.get("stream") is True and provider != "mistral" and \
        not (isinstance(options, dict) and options.get("include_usage") is True)
    # OpenRouter says a request's cost (usage.cost) when asked: usage.include - the spend log and the budgets count
    # what OpenRouter charged, whichever model it was (SPEND_REPORTING)
    ask_cost = provider == "openrouter" and "usage" not in document
    if not (ask_usage or ask_cost):
        return head, iter(raw), False
    rest = body[start + 1:].lstrip()
    if "stream_options" not in document and body[start:start + 1] == b"{" and rest[:1] != b"}":
        added = (b'"stream_options":{"include_usage":true},' if ask_usage else b"") + \
            (b'"usage":{"include":true},' if ask_cost else b"")
        body = body[:start + 1] + added + body[start + 1:]
    else:
        if ask_usage:
            document["stream_options"] = {**(options if isinstance(options, dict) else {}), "include_usage": True}
        if ask_cost:
            document["usage"] = {"include": True}
        body = json_bytes(json.dumps(document, ensure_ascii=False, separators=(",", ":")))
    lines = [line for line in head[:-4].split(b"\r\n")
             if line.split(b":", 1)[0].strip().lower() not in (b"content-length", b"transfer-encoding")]
    head = b"\r\n".join(lines + [b"Content-Length: %d" % len(body)]) + b"\r\n\r\n"
    return head, iter([(body, body)]), True


class SpendMeter:
    """The run's spending, in the proxy: CONFIG is proxy.json's "spend" ({"run", "project", "agent", "session",
    "prices", "budgets": [{"id", "scope", "period", "usd", "used" (USD of the period before this run), "until" (epoch
    seconds the period ends; None: never)}]}), FD the spend log (appended to; None: not written), CONTROL the file
    `sandbox-ai spend raise` and the launcher write (SPEND_CONTROL). Thread-safe."""

    def __init__(self, config, fd=None, control=None, clock=time.time):
        self.config, self.fd, self.clock = config if isinstance(config, dict) else {}, fd, clock
        self.control_path = os.fspath(control) if control else None
        self.lock = threading.Lock()
        self.prices = self.config.get("prices") if isinstance(self.config.get("prices"), dict) else {}
        self.budgets = []
        for entry in self.config.get("budgets") or []:
            if isinstance(entry, dict) and isinstance(entry.get("usd"), (int, float)) and entry["usd"] >= 0 and \
                    isinstance(entry.get("id"), str):
                used = entry.get("used") if isinstance(entry.get("used"), (int, float)) else 0.0
                until = entry.get("until") if isinstance(entry.get("until"), (int, float)) else None
                self.budgets.append({**entry, "used": float(used), "until": until, "own": 0.0})
        self.spent, self.requests, self.unknown = 0.0, 0, 0
        self.told, self.refused = set(), 0
        self.fallback, self.fallen = spend_fallback_price(self.prices), set()  # (the models said to be at it)
        self.stamp, self.raised, self.others = None, 0.0, {}
        self.write({"event": "run", "run": self.config.get("run"), "project": self.config.get("project"),
                    "project_key": self.config.get("project_key"), "agent": self.config.get("agent"),
                    "session": self.config.get("session"), "name": self.config.get("name"),
                    "budgets": [{k: b.get(k) for k in ("id", "scope", "period", "usd", "used", "label")}
                                for b in self.budgets]})

    def write(self, record):
        if self.fd is None:
            return
        line = json.dumps({"v": 1, "time": round(self.clock(), 3), **record}, separators=(",", ":")) + "\n"
        with contextlib.suppress(OSError):
            os.write(self.fd, line.encode())

    def read_control(self):
        """The raises and the other runs' spending (SPEND_CONTROL), read again when the file changed."""
        if not self.control_path:
            return
        try:
            info = os.stat(self.control_path)
        except OSError:
            self.stamp, self.raised, self.others = None, 0.0, {}
            return
        stamp = (info.st_ino, info.st_mtime_ns, info.st_size)
        if stamp == self.stamp:
            return
        try:
            document = json.loads(Path(self.control_path).read_text()[:1 << 20])
        except (OSError, ValueError, RecursionError):
            document = {}
        document = document if isinstance(document, dict) else {}
        raised = document.get("raised")
        others = document.get("others") if isinstance(document.get("others"), dict) else {}
        before = self.raised
        self.stamp = stamp
        self.raised = float(raised) if isinstance(raised, (int, float)) and not isinstance(raised, bool) and \
            raised >= 0 else 0.0
        self.others = {str(k): float(v) for k, v in others.items()
                       if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0}
        if self.raised > before:
            self.refused = 0
            self.told = {(name, level) for name, level in self.told if self.share_of(name) >= level}
            self.write({"event": "raised", "raised": round(self.raised, 6)})

    def roll(self, budget):
        """A budget whose period ended (a day's, a month's) starts again: nothing used before, nothing of its own."""
        until = budget.get("until")
        if until is None or self.clock() < until:
            return
        budget["used"], budget["own"] = 0.0, 0.0
        self.others.pop(budget["id"], None)
        self.told = {(name, level) for name, level in self.told if name != budget["id"]}
        budget["until"] = spend_next_end(until, budget.get("period"), self.clock())

    def state(self, budget):
        """(USD used, USD allowed) of BUDGET for this run: before it, by other runs meanwhile, by this one; the raise
        added to what it allows."""
        self.roll(budget)
        own = self.spent if budget.get("scope") == "run" else budget["own"]
        return (budget["used"] + self.others.get(budget["id"], 0.0) + own, budget["usd"] + self.raised)

    def share_of(self, name):
        for budget in self.budgets:
            if budget["id"] == name:
                used, allowed = self.state(budget)
                return used / allowed if allowed > 0 else (1.0 if used > 0 else 0.0)
        return 0.0

    def refusal(self, billing):
        """None, or the text that refuses a request billed BILLING: one of the run's budgets is used up. Only a
        request paid per token is held back (a local model costs nothing, a subscription has no price per token)."""
        if billing != "api" or not self.budgets:
            return None
        with self.lock:
            self.read_control()
            for budget in self.budgets:
                used, allowed = self.state(budget)
                if used >= allowed:
                    self.refused += 1
                    if self.refused == 1:
                        self.write({"event": "refused", "budget": budget["id"], "used": round(used, 6),
                                    "usd": round(allowed, 6)})
                    run = self.config.get("name") or self.config.get("run") or "RUN"
                    return (f"sandbox-ai: the {budget.get('label') or budget['id']} of USD {allowed:.2f} is used up "
                            f"(USD {used:.2f}): no more model requests of this run. The human can raise it: "
                            f"sandbox-ai spend raise {run} USD (or in the app or the web interface).")
        return None

    def record(self, provider, model, billing, api, usage, endpoint=None, reported=None):
        """One model request's USAGE (UsageScanner): its tokens and cost into the log and the budgets; returns the
        line written. REPORTED: the cost the provider itself says (OpenRouter's usage.cost, Melious' billing_cost:
        spend_reported), which counts in place of the price table's - the provider's bill is the truth."""
        tokens = spend_tokens(api, usage)
        found = spend_price(self.prices, provider, model) if billing == "api" else None
        cost = 0.0 if billing == "local" else None if billing == "subscription" else \
            (spend_cost(tokens, found[2]) if found else None)
        if billing == "api" and reported is not None:
            cost, found = round(float(reported), 8), None
        fallback = None
        if billing == "api" and cost is None and self.budgets:
            # No price for it: under a budget counted at the table's highest (spend_fallback_price), never at none.
            fallback = self.fallback
            cost = spend_cost(tokens, fallback)
        record = {"provider": provider, "model": str(model)[:200] if model else None, "billing": billing,
                  "api": api, **{key: tokens[key] for key in SPEND_TOKENS if tokens[key]}, "usd": cost,
                  **({"fallback": dict(fallback)} if fallback else {}),
                  **({"reported": True} if billing == "api" and reported is not None else {}),
                  **({"priced_as": found[1]} if found and found[1] != spend_model_key(model) else {}),
                  **({"endpoint": endpoint} if endpoint else {})}
        with self.lock:
            if fallback and record["model"] not in self.fallen and len(self.fallen) < 64:
                self.fallen.add(record["model"])
                self.write({"event": "fallback", "provider": provider, "model": record["model"],
                            "price": dict(fallback)})
            self.requests += 1
            if billing == "api" and cost is None:
                self.unknown += 1
            if cost:
                self.spent += cost
                for budget in self.budgets:
                    self.roll(budget)
                    budget["own"] += cost
            self.write(record)
            self.read_control()
            for budget in self.budgets:
                used, allowed = self.state(budget)
                share = used / allowed if allowed > 0 else 1.0
                for level in (1.0, SPEND_WARN):
                    if share >= level and (budget["id"], level) not in self.told:
                        self.told.update({(budget["id"], level), (budget["id"], SPEND_WARN)})
                        self.write({"event": "budget", "budget": budget["id"], "label": budget.get("label"),
                                    "level": int(level * 100), "used": round(used, 6), "usd": round(allowed, 6)})
                        break
        return record


def give_spend(request, path=None, owner=None):
    """Control op "spend": {"raise": USD} adds to what this run may spend over its budgets (`sandbox-ai spend raise`),
    {"others": {budget id: USD}} is what other runs spent of a shared budget since this one started (the launcher).
    Written for the proxy (SPEND_CONTROL in its run directory, 0600, the proxy user's), which reads it before its next
    request. Returns {"raised": USD in all}."""
    path = Path(path) if path else PROXY_RUN / SPEND_CONTROL
    if not path.parent.is_dir():
        raise ValueError("this sandbox runs without the connection proxy: it counts no spending")
    try:
        document = json.loads(path.read_text()[:1 << 20])
    except FileNotFoundError:
        document = {}
    except (OSError, ValueError, RecursionError):
        document = {}
    document = document if isinstance(document, dict) else {}
    raised = document.get("raised") if isinstance(document.get("raised"), (int, float)) else 0.0
    others = document.get("others") if isinstance(document.get("others"), dict) else {}
    if "raise" in request:
        amount = request.get("raise")
        if not isinstance(amount, (int, float)) or isinstance(amount, bool) or not 0 < amount <= 1e6:
            raise ValueError("spend: raise by a number of USD above 0 (at most 1000000)")
        raised += float(amount)
    if "others" in request:
        given = request.get("others")
        if not isinstance(given, dict) or len(given) > 64 or not all(
                isinstance(k, str) and len(k) <= 200 and isinstance(v, (int, float)) and not isinstance(v, bool)
                and 0 <= v <= 1e9 for k, v in given.items()):
            raise ValueError("spend: others is {budget id: USD} (at most 64)")
        others = dict(given)
    if owner is None:
        info = path.parent.stat()
        owner = (info.st_uid, info.st_gid)
    write_new(path, json.dumps({"version": 1, "raised": raised, "others": others}), 0o600, owner=owner)
    return {"raised": raised}


def redact_headers(headers):
    """[[name, value]] with the values of credential headers replaced."""
    return [[name, "[redacted]" if SECRET_HEADER.search(name) else redact_text(value)] for name, value in headers]


# -- the redaction of the records (the setting redact_activity of your defaults; --redact-activity, --no-redact-activity)
# Off, the default: the records of the connection log, the LLM traffic log, the MCP calls, the processes and the activity
# timeline keep what the agent sent and received, as it was - no key-name redaction, no patterns over bodies, and the
# headers that carry a login (Authorization, Cookie, Set-Cookie, X-Api-Key ...) as they were sent and received (the
# user, 2026-12-11: "NO MATTER which creds"; the logs are the user's own files, not reachable from the sandbox) - and,
# the user's choice the same day, nothing else either: the credentials the proxy itself adds (--llm keys, Git tokens,
# --api-key values; header_changes shows them as they went out), the run's registered secret values and the canary
# tokens are in the records as they were sent and received. On: the patterns, key names and headers of redact_text,
# llm_redacted and redact_headers, and those three masked in every form (Proxy.logged_secrets). Questions, safeguard
# warnings and the launcher's own log are redacted either way.
ACTIVITY_REDACTION = {"on": False}


def set_activity_redaction(on):
    """Redact the records from now on (True), or only what is always masked (anything else: the default)."""
    ACTIVITY_REDACTION["on"] = on is True


def activity_redaction():
    return ACTIVITY_REDACTION["on"]


def record_text(text, anchored=None):
    """TEXT as a record keeps it: redact_text's patterns with the setting on, as it is with it off (what is always
    masked is taken out of every line a log writes by value: Proxy.log, LlmTraffic.line)."""
    return redact_text(text, anchored) if ACTIVITY_REDACTION["on"] else text


def record_values(text, values):
    """TEXT of a record with VALUES (the run's secret values and canary tokens, every form) as [redacted] with the setting
    on; off (the default) as it is: nothing is masked in a record, by value or by pattern (the user, 2026-12-12). A
    question, a safeguard warning, a notification and what the agent is told mask by value on their own."""
    if ACTIVITY_REDACTION["on"]:
        for value in values:
            text = text.replace(value, "[redacted]")
    return text


def record_values_always(text, values):
    """TEXT with VALUES as [redacted] whatever the setting says (what a question shows)."""
    for value in values:
        text = text.replace(value, "[redacted]")
    return text


def record_headers(headers):
    """[[name, value]] of HEADERS as a record keeps them: redact_headers with the setting on; off, as they are."""
    if ACTIVITY_REDACTION["on"]:
        return redact_headers(headers)
    return [[name, value] for name, value in headers]


def redact_text(text, anchored=None):
    """TEXT with SECRET_TEXT's matches replaced, pattern after pattern. A long text (ANCHORED None: longer than
    REDACT_ANCHORED) is searched only where a match can begin (SECRET_TEXT_STARTS, anchored_sub) - with the same
    result: a pattern's sub() tried every position in one call of the regex engine, which holds the GIL throughout
    (the LLM traffic log's thread redacting a 3 MB record held up every connection of the proxy for 80 ms at a time)."""
    anchored = len(text) > REDACT_ANCHORED if anchored is None else anchored
    for index, ((pattern, replacement), needs) in enumerate(zip(SECRET_TEXT, SECRET_TEXT_NEEDS)):
        if needs(text):
            starts = SECRET_TEXT_STARTS[index](text) if anchored and SECRET_TEXT_STARTS[index] else None
            text = pattern.sub(replacement, text) if starts is None else \
                anchored_sub(pattern, replacement, text, starts)
    return text


REDACT_ANCHORED = 2048  # characters: a longer text is searched where its matches can begin (redact_text)
# What [a-z_] takes under re.I (the names of SECRET_TEXT[1]): ASCII letters, "_" and four letters beyond ASCII.
NAME_CHARACTERS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_İıſK")
# Letters re.I takes for ASCII letters that str.lower() does not make them (İ also lowers into two characters).
LOWER_UNLIKE_IGNORECASE = ("İ", "ı", "ſ")


def anchored_sub(pattern, replacement, text, starts):
    """pattern.sub(replacement, text) where every match of PATTERN in TEXT begins at one of STARTS (ascending
    positions, repeats allowed): tried only there, in order, each from the end of the match before. The same
    matches as sub()'s search, which tries each position in turn with match()'s rules (^ and \\b look at the whole
    text); none of SECRET_TEXT matches an empty text."""
    pieces, done = [], 0
    for start in starts:
        if start < done:
            continue
        match = pattern.match(text, start)
        if match:
            pieces += (text[done:start], match.expand(replacement))
            done = match.end()
    if not pieces:
        return text
    pieces.append(text[done:])
    return "".join(pieces)


def found_at(text, *literals):
    """The positions of LITERALS in TEXT, ascending (repeats where two begin at one place)."""
    def each(literal):
        place = text.find(literal)
        while place >= 0:
            yield place
            place = text.find(literal, place + 1)
    return heapq.merge(*(each(literal) for literal in literals))


def names_starts(text):
    """Where SECRET_TEXT[1] can begin: at \\b, then [a-z_]* up to a "=" (its lookahead) - so only where the run of
    NAME_CHARACTERS before a "=" begins (inside a run there is no \\b: they are all word characters)."""
    for equals in found_at(text, "="):
        start = equals
        while start and text[start - 1] in NAME_CHARACTERS:
            start -= 1
        if start < equals:
            yield start


ASSIGNED_CHARACTERS = NAME_CHARACTERS | frozenset("0123456789")


def assigned_starts(text):
    """Where SECRET_TEXT[7] can begin: at \\b, then [A-Za-z0-9_]* up to a "=" - where the run of ASSIGNED_CHARACTERS
    before a "=" begins (as names_starts)."""
    for equals in found_at(text, "="):
        start = equals
        while start and text[start - 1] in ASSIGNED_CHARACTERS:
            start -= 1
        if start < equals:
            yield start


def lowered_starts(*words):
    """Where a re.I pattern beginning with one of WORDS (lower case ASCII) can begin: where str.lower() of the text has
    one; None (search everything) for a text with a letter lower() does not fold as re.I does."""
    def starts(text):
        if any(letter in text for letter in LOWER_UNLIKE_IGNORECASE):
            return None
        lowered = text.lower()
        return found_at(lowered, *words) if len(lowered) == len(text) else None
    return starts


def window_starts(literal, before, after=0):
    """Where a pattern can begin that has LITERAL from BEFORE to AFTER characters after its beginning."""
    def starts(text):
        last = -1
        for place in found_at(text, literal):
            for start in range(max(last + 1, place - before, 0), place - after + 1):
                yield start
                last = start
    return starts


# Where each of SECRET_TEXT can begin, for a long text (None: its sub() is quick already - it begins with a literal).
SECRET_TEXT_STARTS = (
    None,
    names_starts,
    lowered_starts("bearer", "basic", "token"),
    window_starts("://", 21, 1),  # [a-z][a-z0-9+.-]{0,20} before it
    None,
    window_starts("-u", 2),  # (?:^|\s) and the first "-" of --user before it
    lambda text: found_at(text, "sk-", "gh", "github_pat_", "glpat-", "xox", "AKIA", "eyJ", "hf_", "AIza", "npm_",
                          "pypi-AgE", "sk_live_", "rk_live_"),
    assigned_starts,
)


def body_record(data, total, headers, limit):
    """The logged form of a body of TOTAL bytes whose first bytes are DATA: decompressed and redacted
    text where possible, else base64; at most LIMIT bytes."""
    if total == 0:
        return None
    record = {"size": total}
    encoding = (header(headers, "content-encoding") or "").strip().lower()
    if encoding in ("gzip", "x-gzip", "deflate"):
        try:
            data = zlib.decompressobj(47).decompress(data, limit)  # 47: gzip or zlib header, detected
        except zlib.error:
            record["encoding"] = encoding
        else:
            encoding = ""
    elif encoding and encoding != "identity":
        record["encoding"] = encoding  # br, zstd: not in the standard library
    data = data[:limit]
    record["truncated"] = total > len(data) if not encoding or encoding == "identity" else total > limit
    text = None
    for cut in range(4):  # a multi-byte character may have been cut at the end
        try:
            text = data[:len(data) - cut].decode("utf-8")
            break
        except UnicodeDecodeError:
            continue
    if text is None and "encoding" not in record and b"\x00" not in data:
        lossy = data.decode("utf-8", "replace")
        if lossy.count("\ufffd") <= max(4, len(lossy) // 50):  # text with a few broken bytes
            text, record["lossy"] = lossy, True
    if text is not None and "\x00" not in text and "encoding" not in record:
        record["text"] = record_text(text)
    elif not ACTIVITY_REDACTION["on"]:
        record["base64"] = base64.b64encode(data).decode()
    else:
        # Binary: token-shaped byte runs are redacted too (latin-1 keeps every byte as it is).
        record["base64"] = base64.b64encode(redact_text(data.decode("latin-1")).encode("latin-1", "replace")).decode()
    return record


RESPONSE_LIMIT = 512 << 10      # bytes of a server's answer the connection log keeps (the setting response_body_limit, in KiB)
RESPONSE_LIMIT_RANGE = (1, 65536)  # KiB the setting takes
TAP_LIMIT = 4096                # bytes of the proxy's own answer to the agent the debug record keeps


class AnswerRecord:
    """How the answer of a server is recorded in the connection log, and what the TLS debug record (the setting
    tls_debug, off by default) adds. Static helpers, no state. Redaction is body_record's and record_headers': with
    redact_activity off the answer is as it was received, a login header and a token in a body included."""

    MEDIA_KINDS = ("image", "video", "audio")
    # The first bytes of the files a body is media by, whatever its Content-Type says: (offset, magic, kind).
    MAGIC = ((0, b"\x89PNG\r\n\x1a\n", "image"), (0, b"\xff\xd8\xff", "image"), (0, b"GIF87a", "image"),
             (0, b"GIF89a", "image"), (0, b"II*\x00", "image"), (0, b"MM\x00*", "image"),
             (0, b"\x00\x00\x01\x00", "image"), (4, b"ftyp", "video"), (0, b"\x1a\x45\xdf\xa3", "video"),
             (0, b"FLV\x01", "video"), (0, b"OggS", "audio"), (0, b"fLaC", "audio"), (0, b"ID3\x02", "audio"), (0, b"ID3\x03", "audio"),
             (0, b"ID3\x04", "audio"))  # (an ID3 tag has its version: a text that begins "ID3 " is none)
    RIFF_KINDS = {b"WEBP": "image", b"WAVE": "audio", b"AVI ": "video"}

    @staticmethod
    def content_type(headers):
        return (header(headers, "content-type") or "").split(";")[0].strip().lower()

    @classmethod
    def media_kind(cls, headers, data):
        """"image", "video" or "audio" when the answer is media - by its Content-Type, or by the first bytes DATA has -,
        else None."""
        kind = cls.content_type(headers).partition("/")[0]
        if kind in cls.MEDIA_KINDS:
            return kind
        if cls.content_type(headers) == "application/ogg":
            return "audio"
        head = bytes(data[:16])
        for offset, magic, found in cls.MAGIC:
            if head[offset:offset + len(magic)] == magic:
                return found
        if head[:4] == b"RIFF":
            return cls.RIFF_KINDS.get(head[8:12])
        return None

    @staticmethod
    def inflate(data, encoding, limit):
        """(DATA decoded, at most LIMIT bytes; whether more was left) for a Content-Encoding (gzip, deflate - zlib or raw -,
        and br or zstd where a module for them is installed; stacked ones in reverse order), or (None, False) where it
        cannot be done here."""
        cut = False
        for name in reversed([part.strip() for part in encoding.split(",") if part.strip() and part.strip() != "identity"]):
            out = None
            if name in ("gzip", "x-gzip", "deflate"):
                for bits in (47, -15) if name == "deflate" else (47,):  # gzip or zlib, detected; deflate: also the raw stream some servers send
                    try:
                        out = zlib.decompressobj(bits).decompress(data, limit + 1)
                        break
                    except zlib.error:
                        continue
            elif name == "br":
                with contextlib.suppress(Exception):
                    import brotli
                    try:  # (brotli 1.2 and later: the call itself stops at the bound)
                        out = brotli.Decompressor().process(data, output_buffer_limit=limit + 1)[:limit + 1]
                    except TypeError:
                        # An older module bounds nothing: a few bytes at a time - a stream of 16 KiB can say 100 GB, and
                        # a copy command of a few bytes makes at most 16 MiB.
                        decoder, pieces, size = brotli.Decompressor(), [], 0
                        for start in range(0, len(data), 4):
                            pieces.append(decoder.process(data[start:start + 4]))
                            size += len(pieces[-1])
                            if size > limit:
                                break
                        out = b"".join(pieces)[:limit + 1]
            elif name in ("zstd", "x-zstd"):
                with contextlib.suppress(Exception):
                    try:
                        from compression import zstd
                        out = zstd.ZstdDecompressor().decompress(data, max_length=limit + 1)
                    except ImportError:
                        import zstandard  # (decompressobj() has no bound: the reader reads at most what is asked)
                        out = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data)).read(limit + 1)
            if out is None:
                return None, False
            cut, data = cut or len(out) > limit, out[:limit]
        return data, cut

    @classmethod
    def body(cls, capture, headers, limit, media=False):
        """The logged form of an answer's body, which CAPTURE (a Capture with digest) holds the first bytes of: body_record's
        (size: the bytes that came, text or base64, truncated), with "limit" when it is cut, "decoded_from" and
        "decoded_size" for a body decoded, "media" for images, video and audio. Media are stored only with MEDIA (the
        setting response_media): else {"size", "media": {"kind", "type", "sha256", "stored": False, "reason"}}."""
        total = capture.total
        if not total:
            return None
        raw = capture.data
        encoding = (header(headers, "content-encoding") or "").strip().lower()
        plain, cut = raw, total > len(raw)
        decoded = False
        if encoding and encoding != "identity":
            found, more = cls.inflate(raw, encoding, limit)
            if found is not None:
                plain, cut, decoded = found, cut or more, True
        kind = cls.media_kind(headers, plain)
        if kind and not media:
            return {"size": total, "media": {
                "kind": kind, "type": cls.content_type(headers) or None, "sha256": capture.sha256(), "stored": False,
                "reason": "images, videos and audio are not stored (the setting response_media)"}}
        if decoded or not encoding or encoding == "identity":
            record = body_record(plain, len(plain), [], limit)
        else:
            record = body_record(raw, total, headers, limit)  # (br or zstd without a module: the bytes as they came)
        if record is None:  # (a body came, and nothing of it is kept: the memory budget, or a stream cut before its first byte)
            return {"size": total, "truncated": True, "limit": limit, **({"limited_by": "memory"} if capture.short else {})}
        record["size"] = total
        record["truncated"] = bool(cut or capture.short or record.get("truncated"))
        if record["truncated"]:
            record["limit"] = limit
            if capture.short:
                record["limited_by"] = "memory"
        if decoded:
            record["decoded_from"] = encoding
            if not record["truncated"]:
                record["decoded_size"] = len(plain)
        if kind:
            record["media"] = {"kind": kind, "type": cls.content_type(headers) or None, "stored": True}
        return record

    # -- the TLS debug record (tls_debug) --

    @staticmethod
    def name_of(parts):
        """A certificate's subject or issuer (getpeercert's tuple of tuples) as "CN=..., O=..."."""
        return ", ".join(f"{key}={value}" for part in parts or () for key, value in part)

    @classmethod
    def certificates(cls, server):
        """[{"subject", "issuer", "not_before", "not_after", "sha256"}] of the chain the upstream server showed (the
        verified one where this Python can say it, else the server's own certificate), never raises."""
        import ssl
        found = []
        with contextlib.suppress(Exception):
            chain = None
            for owner in (server, getattr(server, "_sslobj", None)):
                getter = getattr(owner, "get_verified_chain", None)
                if getter is not None:
                    chain = getter()
                    break
            for item in chain or ():
                der = item if isinstance(item, bytes) else ssl.PEM_cert_to_DER_cert(item.public_bytes())
                found.append(cls.certificate(der))
        if not found:
            with contextlib.suppress(Exception):
                leaf = server.getpeercert()
                if leaf:
                    found.append(cls.certificate(server.getpeercert(True), leaf))
        return found

    @classmethod
    def certificate(cls, der, decoded=None):
        """The facts of one certificate (DER) that a person debugging a connection looks for."""
        import ssl
        if decoded is None:
            with tempfile.TemporaryDirectory() as folder:
                path = os.path.join(folder, "c.pem")
                with open(path, "w") as handle:
                    handle.write(ssl.DER_cert_to_PEM_cert(der))
                decoded = ssl._ssl._test_decode_cert(path)
        names = [value for kind, value in decoded.get("subjectAltName", ()) if kind == "DNS"]
        return {"subject": cls.name_of(decoded.get("subject")), "issuer": cls.name_of(decoded.get("issuer")),
                "not_before": decoded.get("notBefore"), "not_after": decoded.get("notAfter"), "names": names[:20],
                "sha256": hashlib.sha256(der).hexdigest()}

    @classmethod
    def upstream_tls(cls, server, name, started):
        """What the proxy's TLS connection to the real server (SERVER, an SSLSocket; NAME: the name it was checked for)
        negotiated, as the debug record keeps it. The handshake completed with the certificate checked: "verify"."""
        cipher = server.cipher() or (None, None, None)
        return {"sni": name, "version": server.version(), "alpn": server.selected_alpn_protocol(),
                "cipher": {"name": cipher[0], "protocol": cipher[1], "bits": cipher[2]},
                "resumed": bool(server.session_reused),
                "verify": f"ok: the certificate chains to a trusted CA and is valid for {name}",
                "chain": cls.certificates(server), "ms": int((time.monotonic() - started) * 1000)}

    @staticmethod
    def agent_tls(agent, name=None):
        """The TLS session the proxy gave the agent (its own certificate for the name, the session CA's)."""
        cipher = agent.cipher() or (None, None, None)
        return {"version": agent.version(), "alpn": agent.selected_alpn_protocol(),
                "cipher": {"name": cipher[0], "protocol": cipher[1], "bits": cipher[2]},
                "sni": name}

    # The record's fields that say what the proxy decided, in the order of a request's way through it: (step, fields).
    STEPS = (("rules", ("ruleset", "rule", "decision", "audit")),
             ("url-guard", ("proxy_request", "embedded_urls", "lfs")), ("test-actions", ("attack_patterns",)),
             ("secret-guard", ("secret", "secret_error")), ("package-guard", ("package",)),
             ("privacy-check", ("privacy", "push")), ("canary", ("canary",)),
             ("llm", ("llm", "llm_params", "llm_params_skipped", "llm_boost", "llm_tools", "llm_loop", "llm_credits",
                      "llm_usage", "llm_structured", "spend", "spend_include_usage", "api_keys", "token_added",
                      "credentials", "tainted")))

    @classmethod
    def decisions(cls, record):
        """[{"step", "detail": {field: value}}] of what the proxy decided for RECORD (a log record), read from its fields:
        the allow-list (the destination it was let to), the rules, the URL guard, the test actions, the secret guard,
        the package guard, the privacy check, the canaries and the model relay; the refusal and its reason last."""
        found = []
        if record.get("destination"):
            found.append({"step": "allow-list", "detail": {
                "destination": record.get("destination"), **({"host": record["host"]} if record.get("host") else {}),
                **{key: record[key] for key in ("by_name", "approval") if key in record}}})
        for step, fields in cls.STEPS:
            detail = {key: record[key] for key in fields if key in record}
            if detail:
                found.append({"step": step, "detail": detail})
        if record.get("event") in ("denied", "error") or str(record.get("event", "")).startswith("tls-"):
            found.append({"step": "outcome", "detail": {
                key: record[key] for key in ("event", "reason", "error", "hint", "rule", "ruleset") if key in record}})
        return found


class AnswerTap:
    """What the proxy itself sends to the agent during one request (DEBUG_TAP, read by send_all; the setting tls_debug):
    the first TAP_LIMIT bytes, until the server's answer begins - what a refusal, a block page or a 100 Continue was,
    exactly. The times the debug record's timings come from."""

    def __init__(self, sock, connection, started):
        self.sock, self.connection, self.started = sock, connection, started
        self.buffer, self.sealed, self.sent_at, self.first_byte = bytearray(), False, None, None

    def write(self, data):
        if not self.sealed and len(self.buffer) < TAP_LIMIT:
            self.buffer += data[:TAP_LIMIT - len(self.buffer)]

    def answer(self):
        """{"status", "text"} of the proxy's own answer (None: it sent nothing)."""
        if not self.buffer:
            return None
        text = bytes(self.buffer).decode("latin-1")
        match = re.match(r"HTTP/1\.[01] (\d{3})", text)
        return {"status": int(match[1]) if match else None, "text": printable_text(text, TAP_LIMIT)}


DEBUG_TAP = threading.local()  # .tap: this thread's current request's AnswerTap (exchange), when tls_debug is on


def pkt_lines(data):
    """(lines, complete) of Git pkt-lines at the start of DATA up to the first flush packet:
    complete is False while the flush packet has not arrived."""
    lines, pos = [], 0
    while pos + 4 <= len(data):
        try:
            size = int(data[pos:pos + 4], 16)
        except ValueError:
            raise ValueError("not a Git pkt-line stream") from None
        if size == 0:
            return lines, True
        if size < 4:
            raise ValueError("unexpected Git packet")
        if pos + size > len(data):
            break
        lines.append(data[pos + 4:pos + size])
        pos += size
    return lines, False


def pkt_sections(data, count):
    """(sections, complete): the first COUNT flush-terminated lists of Git pkt-lines at the start of DATA (a
    receive-pack request: its commands, then its push options); complete once all COUNT ended."""
    sections, pos = [], 0
    while len(sections) < count:
        lines, complete = pkt_lines(data[pos:])
        if not complete:
            return sections, False
        sections.append(lines)
        pos += sum(len(line) + 4 for line in lines) + 4
    return sections, True


def push_commands(lines):
    """([(old, new, ref)], capabilities) of a receive-pack request's command lines."""
    commands, capabilities = [], set()
    for line in lines:
        if line.startswith(b"shallow "):
            continue
        line = line.rstrip(b"\n")
        if b"\0" in line:
            line, _, caps = line.partition(b"\0")
            capabilities |= set(caps.decode("ascii", "replace").split())
        fields = line.split(b" ")
        if len(fields) != 3 or not all(re.fullmatch(rb"[0-9a-f]{40}|[0-9a-f]{64}", f) for f in fields[:2]):
            raise ValueError("unrecognised Git push command")
        commands.append(tuple(f.decode("ascii", "replace") for f in fields))
    if not commands:
        raise ValueError("a Git push without commands")
    return commands, capabilities


PUSH_PACK_LIMIT = 2 << 30  # bytes of a pushed pack (unpacked) the privacy check reads; a larger push: the human's question
PUSH_SPOOL_MEMORY = 4 << 20  # bytes of a push's body held in memory while it is checked; the rest in an unlinked file
PUSH_PIECE = 1 << 20  # bytes unpacked or copied at once


class PushBody:
    """A receive-pack request's body, read in full before anything of it goes on (the privacy check judges the pack that
    leaves, never what a workspace's Git store says - review round 1, R4-1): HEAD [(raw, payload)], the pieces read
    already (the commands: sent on by the caller), then each piece add()ed - kept as it came for replay(). START: bytes
    of the (unpacked) payload before the pack (the commands and the push options); GZIP: the body is gzip."""

    def __init__(self, gzip, start, head=()):
        self.gzip, self.start, self.head = gzip, start, [data for _, data in head]
        self.raw = tempfile.SpooledTemporaryFile(PUSH_SPOOL_MEMORY)

    def add(self, raw, data):
        same = data == raw
        self.raw.write(struct.pack(">BI", 1 if same else 2, len(raw)) + raw)
        if not same:
            self.raw.write(struct.pack(">I", len(data)) + data)

    def records(self):
        """(raw, payload) of the pieces add()ed, in order."""
        self.raw.seek(0)
        while True:
            head = self.raw.read(5)
            if not head:
                return
            kind, size = struct.unpack(">BI", head)
            raw = self.raw.read(size)
            if kind == 1:
                yield raw, raw
            else:
                yield raw, self.raw.read(struct.unpack(">I", self.raw.read(4))[0])

    def replay(self):
        """The pieces add()ed, as the caller sends them on; the file is closed after the last."""
        try:
            yield from self.records()
        finally:
            self.raw.close()

    def pack(self):
        """The pack's bytes, piece by piece (unpacked from gzip; ValueError where that ends early or goes on after)."""
        inflater = zlib.decompressobj(47) if self.gzip else None
        skip = self.start
        for data in itertools.chain(self.head, (data for _, data in self.records())):
            pieces = [data]
            if inflater is not None:
                pieces = [inflater.decompress(data, PUSH_PIECE)]
                while inflater.unconsumed_tail:
                    pieces.append(inflater.decompress(inflater.unconsumed_tail, PUSH_PIECE))
            for piece in pieces:
                if skip:
                    cut, skip = min(skip, len(piece)), skip - min(skip, len(piece))
                    piece = piece[cut:]
                if piece:
                    yield piece
        if inflater is not None and (not inflater.eof or inflater.unused_data):
            raise ValueError("its gzip body " + ("ends early" if not inflater.eof else "goes on after its end"))

    def size(self, limit=PUSH_PACK_LIMIT):
        """Bytes of the pack, counted up to just over LIMIT."""
        total = 0
        for piece in self.pack():
            total += len(piece)
            if total > limit:
                break
        return total

    def close(self):
        self.raw.close()


def advertised_refs(body):
    """Commit ids a receive-pack advertisement (GET .../info/refs?service=git-receive-pack) names."""
    ids, pos = set(), 0
    while pos + 4 <= len(body):
        try:
            size = int(body[pos:pos + 4], 16)
        except ValueError:
            break
        if size < 4:
            pos += 4
            continue
        line = body[pos + 4:pos + size]
        pos += size
        oid = line.split(b" ", 1)[0]
        if re.fullmatch(rb"[0-9a-f]{40}|[0-9a-f]{64}", oid) and not ZERO_ID.fullmatch(oid):
            ids.add(oid.decode())
    return ids


def pkt(data):
    return b"%04x" % (len(data) + 4) + data


def push_rejection(commands, message, capabilities):
    """HTTP response refusing every ref of a push the way a Git server would, with MESSAGE as remote output."""
    report = pkt(b"unpack ok\n") + b"".join(pkt(f"ng {ref} refused by the sandbox-ai privacy check\n".encode())
                                             for _, _, ref in commands) + b"0000"
    if "side-band-64k" in capabilities or "side-band" in capabilities:
        size = 65515 if "side-band-64k" in capabilities else 995
        body = b"".join(pkt(b"\x02" + f"sandbox-ai: {line}\n".encode()[:size]) for line in message.splitlines())
        body += b"".join(pkt(b"\x01" + report[i:i + size]) for i in range(0, len(report), size)) + b"0000"
    else:
        body = report
    return (b"HTTP/1.1 200 OK\r\nContent-Type: application/x-git-receive-pack-result\r\n"
            b"Cache-Control: no-cache\r\nConnection: close\r\nContent-Length: %d\r\n\r\n" % len(body)) + body


# Headers a Connection header may not name (it makes the next hop drop them): the framing, the host, the encoding.
HOP_BY_HOP_REFUSED = frozenset({"content-length", "transfer-encoding", "host", "content-encoding", "content-type", "expect"})
HEAD_CONTROLS = LazyRegex(rb"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f]")
HEADER_TOKEN = LazyRegex(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")


def parse_head(data, strict=False):
    """(start line, [[name, value]]) of an HTTP message head. Anything a server might read differently
    (bare CR or LF, folded or malformed lines) is refused, so that what the proxy checks is what arrives.
    STRICT (a request, which the proxy forwards as it came): also a control character anywhere in it, a header name
    that is no token, and only space and tab trim a value - Python's strip() takes \x0b, \x0c, \x1c-\x1f, \x85 and \xa0
    off too, so "Transfer-Encoding: \x0bchunked" read as chunked here and as no framing at all by a server that does
    not take the byte for a space (the classic obfuscated header; review 0.2.77 f)."""
    if re.search(rb"\r(?!\n)|(?<!\r)\n|\x00", data):
        raise ValueError("bare CR, LF or NUL in an HTTP head")
    if strict and HEAD_CONTROLS.search(data):
        raise ValueError("a control character in an HTTP head")
    lines = data.decode("latin-1").split("\r\n")
    headers = []
    for line in lines[1:]:
        if not line:
            continue
        name, sep, value = line.partition(":")
        if not sep or not name or name != name.strip():
            raise ValueError("malformed HTTP header")
        if strict and not HEADER_TOKEN.fullmatch(name):
            raise ValueError("a header name that is no token")
        headers.append([name, value.strip(" \t") if strict else value.strip()])
    return lines[0], headers


def header(headers, name):
    """The last value of header NAME, or None."""
    values = [value for key, value in headers if key.lower() == name]
    return values[-1] if values else None


def no_delay(sock):
    """TCP_NODELAY on SOCK: the proxy passes on what it has as soon as it has it (a request's head and its body come in
    separate writes; with Nagle's algorithm the second waited for the peer's delayed ACK, up to 40 ms per request)."""
    with contextlib.suppress(OSError, AttributeError):
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)


def wait_ready(read, write=(), timeout=None):
    """select.select(READ, WRITE, [], TIMEOUT)[:2] for descriptors of any number: select() refuses those of 1024
    and above (FD_SETSIZE) with ValueError, which a busy proxy reaches (four descriptors per connection: both sides
    and their duplicates for the kill switch), so that from then on every new connection failed. A peer's end, an
    error or a closed descriptor counts as readable, as with select(): the next recv() tells which."""
    poller, wanted = select.poll(), {}
    for objects, mask in ((read, select.POLLIN | select.POLLPRI), (write, select.POLLOUT)):
        for item in objects:
            fd = item if isinstance(item, int) else item.fileno()
            if fd < 0:
                raise ValueError("file descriptor cannot be a negative integer")
            wanted.setdefault(fd, [0, []])
            wanted[fd][0] |= mask
            wanted[fd][1].append((item, mask))
    for fd, (mask, _) in wanted.items():
        poller.register(fd, mask)
    milliseconds = None if timeout is None else max(0, math.ceil(timeout * 1000))
    readable, writable = [], []
    for fd, events in poller.poll(milliseconds):
        broken = events & (select.POLLHUP | select.POLLERR | select.POLLNVAL)
        for item, mask in wanted.get(fd, (0, ()))[1]:
            if mask & select.POLLOUT:
                if events & select.POLLOUT or broken:
                    writable.append(item)
            elif events & (select.POLLIN | select.POLLPRI) or broken:
                readable.append(item)
    return readable, writable


def peer_done(sock):
    """True once SOCK's peer has closed (or shut down) its sending side, even while bytes it sent are still unread
    (POLLRDHUP, Linux; elsewhere False: the caller waits as before). A peek at the first bytes cannot see that end
    itself: it reads the same bytes again and again."""
    flag = getattr(select, "POLLRDHUP", 0)
    if not flag:
        return False
    try:
        poller = select.poll()
        poller.register(sock.fileno(), flag)
        return any(events & (flag | select.POLLHUP | select.POLLERR) for _, events in poller.poll(0))
    except (OSError, ValueError):
        return True


def send_all(sock, data):
    """sendall that also works on a non-blocking (TLS) socket. A peer that takes nothing for IDLE_TIMEOUT
    seconds (a zero window) raises socket.timeout, an OSError: a broken connection to the callers."""
    import ssl
    tap = getattr(DEBUG_TAP, "tap", None)  # (tls_debug: what the proxy itself sends the agent is kept, AnswerTap)
    if tap is not None and tap.sock is sock:
        tap.write(data)
    view = memoryview(data)
    deadline = time.monotonic() + IDLE_TIMEOUT
    while view:
        try:
            sent = sock.send(view)
        except (ssl.SSLWantWriteError, BlockingIOError):
            waiting = ([], [sock])
        except ssl.SSLWantReadError:
            waiting = ([sock], [])
        else:
            view = view[sent:]
            deadline = time.monotonic() + IDLE_TIMEOUT  # progress: the idle time starts again
            continue
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not any(wait_ready(*waiting, remaining)):
            raise socket.timeout(f"the peer took nothing for {IDLE_TIMEOUT} s")


def relay(left, right, counts, idle=IDLE_TIMEOUT, grace=30, watch=None, outbound=None):
    """Copy bytes both ways until both sides closed (or one did and the other stays quiet for GRACE
    seconds); COUNTS[0] gets left->right, COUNTS[1] the rest. WATCH(data), when given, sees each piece from RIGHT
    once it went on to LEFT; a true answer ends the relay (the caller closes both). OUTBOUND(data), when given, sees
    each piece from LEFT before it goes on to RIGHT; what it raises ends the relay there (the piece is not sent)."""
    import ssl
    peers = {left: (right, 0), right: (left, 1)}
    open_ = {left, right}
    for sock in peers:
        sock.setblocking(False)
    try:
        while open_:
            ready = [s for s in open_ if isinstance(s, ssl.SSLSocket) and s.pending()]
            if not ready:
                ready = wait_ready(list(open_), (), idle if len(open_) == 2 else grace)[0]
                if not ready:
                    return  # idle too long
            for sock in ready:
                other, index = peers[sock]
                try:
                    data = sock.recv(65536)
                except (ssl.SSLWantReadError, ssl.SSLWantWriteError, BlockingIOError):
                    continue
                except OSError:
                    data = b""
                if not data:
                    open_.discard(sock)
                    with contextlib.suppress(OSError):
                        # The plain socket's half-close: SSLSocket.shutdown would drop the TLS state.
                        socket.socket.shutdown(other, socket.SHUT_WR)
                    continue
                if outbound is not None and index == 0:
                    outbound(data)
                send_all(other, data)
                counts[index] += len(data)
                if watch is not None and index == 1 and watch(data):
                    return
    except OSError:
        return


class Stream:
    """Buffered reads from a (TLS) socket."""

    def __init__(self, sock, data=b""):
        self.sock, self.buffer = sock, data

    def fill(self):
        data = self.sock.recv(65536)
        if not data:
            return False
        self.buffer += data
        return True

    def take(self, size):
        data, self.buffer = self.buffer[:size], self.buffer[size:]
        return data

    def head(self):
        """The next message head (up to the blank line), or None at a clean end of stream. Empty lines
        before it are dropped, as servers ignore them."""
        dropped = 0
        while True:
            stripped = LEADING_CRLF.sub(b"", self.buffer)
            dropped += len(self.buffer) - len(stripped)
            self.buffer = stripped
            if dropped > HEAD_LIMIT:
                raise ValueError("too many empty lines")
            if self.buffer not in (b"", b"\r") or not self.fill():
                break
        while b"\r\n\r\n" not in self.buffer:
            if len(self.buffer) > HEAD_LIMIT:
                raise ValueError("HTTP head too large")
            if not self.fill():
                if self.buffer:
                    raise ValueError("connection closed inside an HTTP head")
                return None
        return self.take(self.buffer.index(b"\r\n\r\n") + 4)

    def line(self):
        while b"\r\n" not in self.buffer:
            if len(self.buffer) > 4096 or not self.fill():
                raise ValueError("bad chunked encoding")
        return self.take(self.buffer.index(b"\r\n") + 2)

    def some(self, limit):
        if not self.buffer and not self.fill():
            return b""
        return self.take(limit)

    def body(self, framing, request=False):
        """(raw, payload) pieces of a message body: framing ("length", n), ("chunked",), ("close",) or None.
        REQUEST: a request's chunked body goes on without chunk extensions and trailer fields (each chunk as its size
        alone, the last as 0 and a blank line). Neither is payload, so neither was searched (canaries, the secret
        guard, the rules' body), and a trailer line a lenient server ends early (nginx takes a bare LF for a line
        break: "X\n\nPOST /gists ...") would put a request of the agent's own behind the one checked. Servers
        ignore extensions they do not know and may drop trailer fields (RFC 9112 7.1.1, RFC 9110 6.5.1)."""
        if framing is None:
            return
        if framing[0] == "length":
            left = framing[1]
            while left:
                data = self.some(min(left, 65536))
                if not data:
                    raise ValueError("connection closed inside a body")
                left -= len(data)
                yield data, data
        elif framing[0] == "chunked":
            while True:
                line = self.line()
                match = re.fullmatch(rb"([0-9A-Fa-f]{1,16})(;[^\r\n]*)?\r\n", line)
                if not match:
                    raise ValueError("bad chunk size")
                size = int(match[1], 16)
                if size == 0:
                    trailer = line
                    while True:
                        end = self.line()
                        trailer += end
                        if end == b"\r\n":
                            break
                        if len(trailer) > HEAD_LIMIT:
                            raise ValueError("chunk trailer too large")
                    yield (b"0\r\n\r\n" if request else trailer), b""
                    return
                yield (b"%x\r\n" % size if request else line), b""
                left = size
                while left:
                    data = self.some(min(left, 65536))
                    if not data:
                        raise ValueError("connection closed inside a chunk")
                    left -= len(data)
                    yield data, data
                if self.line() != b"\r\n":
                    raise ValueError("bad chunk end")
                yield b"\r\n", b""
        else:
            while True:
                data = self.some(65536)
                if not data:
                    return
                yield data, data


class CaptureBudget:
    """The bytes of answers all connections of the proxy hold at once (Capture with a budget): an answer's body is kept
    up to its limit (response_limit, up to 64 MiB), and a hundred parallel downloads must not hold a hundred limits.
    take(n) says how many of N bytes may be kept now; give(n) frees them again (Capture.__del__)."""

    def __init__(self, total):
        self.total, self.used, self.lock = total, 0, threading.Lock()

    def take(self, wanted):
        with self.lock:
            allowed = max(0, min(wanted, self.total - self.used))
            self.used += allowed
            return allowed

    def give(self, count):
        with self.lock:
            self.used = max(0, self.used - count)


ANSWER_BUDGET = CaptureBudget(256 << 20)  # bytes of answers kept at once, all connections together


class Capture:
    """The first LIMIT bytes of a body, and its size. DIGEST: the SHA-256 of all of it is made as it passes (sha256();
    a body beyond LIMIT is hashed, not kept). BUDGET (CaptureBudget): what it may keep at all; SHORT then says that the
    limit was not what stopped it. The bytes are in a bytearray (a body of 512 KiB in small pieces is not copied again
    and again); .data is them as bytes."""

    def __init__(self, limit, digest=False, budget=None):
        self.limit, self.total, self.buffer, self.budget, self.held, self.short = limit, 0, bytearray(), budget, 0, False
        self.digest = hashlib.sha256() if digest else None

    @property
    def data(self):
        return bytes(self.buffer)

    def add(self, payload):
        self.total += len(payload)
        if self.digest is not None:
            self.digest.update(payload)
        room = self.limit - len(self.buffer)
        if room > 0 and payload:
            take = payload[:room]
            if self.budget is not None:
                allowed = self.budget.take(len(take))
                self.short = self.short or allowed < len(take)
                self.held += allowed
                take = take[:allowed]
            self.buffer += take

    def sha256(self):
        """The SHA-256 (hex) of the whole body that passed (DIGEST), else None."""
        return self.digest.hexdigest() if self.digest is not None else None

    def __del__(self):
        if self.budget is not None and self.held:
            self.budget.give(self.held)
            self.held = 0


CHANGES_BODY_LIMIT = 4 << 20  # bytes of a request body the proxy keeps to tell what it changed (SentBody)
CHANGES_VALUE_LIMIT = 4096    # characters of one value a change names ("from", "to"); a longer one is its size
CHANGES_LIMIT = 24            # changes one record names


class SentBody:
    """The request body as the agent sent it (up to CHANGES_BODY_LIMIT bytes), kept while the proxy's own steps (the
    --llm relay's parameters, the budget's include_usage, the loop guard) read it from PARTS and write it again:
    watch(PARTS) is PARTS, passed on unchanged; changes() then says what the proxy's body differs by, so that the
    record can show the request as the agent sent it and as it went on."""

    def __init__(self):
        self.chunks, self.total, self.over = [], 0, False

    def watch(self, parts):
        for raw, payload in parts:
            if not self.over:
                self.total += len(payload)
                if self.total > CHANGES_BODY_LIMIT:
                    self.over, self.chunks = True, []
                else:
                    self.chunks.append(payload)
            yield raw, payload

    def changes(self, forwarded, why=None):
        """[change] (body_changes) of the body as it went on (FORWARDED: a Capture of all of it, or None) against the
        agent's; [] when nothing differs or either is unknown."""
        if self.over or forwarded is None or forwarded.total > CHANGES_BODY_LIMIT or forwarded.total != len(forwarded.buffer):
            return []
        return body_changes(b"".join(self.chunks), forwarded.data, why)


WIRE_FRAMING_MOST = 20000  # framing pieces (chunk size lines and ends, a trailer) the wire record of one body keeps


class WireFraming:
    """What of a body on the wire is no payload: the chunk size lines (with their extensions), the CRLF after each chunk,
    the last chunk and its trailer - each with the payload offset it came at. The record keeps the payload (the body as
    logged) and these pieces, so that the wire view puts the body together byte for byte (wire_view.py) without a second
    copy of it. Within the first LIMIT payload bytes only (what the record keeps), at most WIRE_FRAMING_MOST pieces
    ("framing_cut" beyond). A piece whose payload is not inside its bytes (a step that rewrote it) makes it "inexact"."""

    def __init__(self, limit):
        self.limit, self.offset, self.pieces, self.cut, self.inexact = limit, 0, [], False, False

    def note(self, data):
        if not data:
            return
        if self.offset > self.limit or len(self.pieces) >= WIRE_FRAMING_MOST:
            self.cut = True
            return
        if self.pieces and self.pieces[-1][0] == self.offset:
            self.pieces[-1][1] += data.decode("latin-1")
        else:
            self.pieces.append([self.offset, data.decode("latin-1")])

    def add(self, raw, payload):
        if payload is None:  # (the proxy's own keep-alive: nothing of the peer's)
            return
        if raw == payload:
            self.offset += len(payload)
            return
        at = raw.find(payload) if payload else 0
        if at < 0:
            self.inexact, self.offset = True, self.offset + len(payload)
            return
        self.note(raw[:at])
        self.offset += len(payload)
        self.note(raw[at + len(payload):])

    def watch(self, pieces):
        for raw, payload in pieces:
            self.add(raw, payload)
            yield raw, payload

    def record(self):
        return {**({"framing": self.pieces} if self.pieces else {}), **({"framing_cut": True} if self.cut else {}),
                **({"inexact": True} if self.inexact else {})}


def wire_head(head, secrets=()):
    """(text, [header names]) of a message HEAD (bytes) as the wire record keeps it: exactly as it went, latin-1 (every
    byte one character), with each of SECRETS (bytes: the credentials the proxy put in itself) as stars of the same
    length whatever redact_activity says - the wire view and what is copied from it (curl, scripts) never hold one; the
    names: the headers where one was. With redact_activity on, also what record_headers and record_text mask."""
    head = head[:-4] if head.endswith(b"\r\n\r\n") else head  # (the blank line that ends it: the view's own)
    masked, names = head, []
    for secret in sorted({s for s in secrets if s and len(s) >= 4}, key=len, reverse=True):
        masked = masked.replace(secret, b"*" * len(secret))
    lines = masked.decode("latin-1").split("\r\n")
    for number, (before, line) in enumerate(zip(head.decode("latin-1").split("\r\n"), lines)):
        name, sep, value = line.partition(":")
        if number and sep and before != line:
            names.append(name)
        if ACTIVITY_REDACTION["on"]:
            if number and sep and SECRET_HEADER.search(name):
                spaces = value[:len(value) - len(value.lstrip(" \t"))]
                lines[number] = f"{name}:{spaces}[redacted]" if value.strip(" \t") else line
            elif line:
                lines[number] = redact_text(line)
    return "\r\n".join(lines), list(dict.fromkeys(names))


def wire_record(head, framing=None, kept=None, secrets=(), interim=()):
    """The "wire" of a request or answer record: its HEAD as it went over the wire (wire_head; "masked": the headers
    whose credential is stars), FRAMING's pieces (WireFraming), KEPT: the payload bytes the record's body was made of
    (the wire view interleaves the framing only where the body it reads is those bytes), INTERIM: the heads of 1xx
    answers before the final one."""
    text, names = wire_head(head, secrets)
    found = {"head": text, **({"masked": names} if names else {})}
    if interim:
        found["interim"] = [wire_head(item, secrets)[0] for item in interim[:8]]
    if framing is not None:
        found.update(framing.record())
    if kept is not None:
        found["kept"] = kept
    return found


def change_reasons(entry, target=None):
    """The function that names why the proxy changed a body's field: the budget's include_usage (a field "stream_options"
    or "usage" on a run that asked for it), the loop guard, the --llm server's parameters, else "proxy"."""
    def why(field):
        top = field.split(".")[0]
        if entry.get("spend_include_usage") and top in ("stream_options", "usage"):
            return "budget"
        if entry.get("llm_translate") and target is not None:
            return "translation"  # (the body of another API: Chat Completions in place of Messages or Responses)
        if entry.get("llm_loop") and top in ("tool_choice", "tools", "messages"):
            return "loop guard"
        return "llm server" if target is not None else "proxy"
    return why


HEADER_NOISE = frozenset({"content-length", "transfer-encoding", "accept-encoding", "connection", "proxy-connection"})


def header_changes(agent, head):
    """[{"header", "change": "added"|"changed"|"removed", "from", "to"}] of the headers the proxy sent on (HEAD, the
    request head as it went out) against the AGENT's ([[name, value]]), apart from the framing and encoding ones
    (HEADER_NOISE). The value of a header that carries a login is "[redacted]" only with redact_activity on; off, it is
    kept as it went out (the real key the proxy put in - the user's choice: nothing masked when redaction is off)."""
    if not head.endswith(b"\r\n\r\n"):
        return []
    try:
        sent = parse_head(head[:-4])[1]
    except ValueError:
        return []
    def shown(name, value):
        return "[redacted]" if ACTIVITY_REDACTION["on"] and SECRET_HEADER.search(name) else value
    before, after, found = {}, {}, []
    for table, headers in ((before, agent), (after, sent)):
        for name, value in headers:
            if name.lower() not in HEADER_NOISE:
                table.setdefault(name.lower(), (name, []))[1].append(value)
    for key in sorted(set(before) | set(after)):
        if key in before and key in after:
            if before[key][1] != after[key][1]:
                found.append({"header": after[key][0], "change": "changed",
                              "from": shown(key, ", ".join(before[key][1])), "to": shown(key, ", ".join(after[key][1]))})
        elif key in after:
            found.append({"header": after[key][0], "change": "added", "to": shown(key, ", ".join(after[key][1]))})
        else:
            found.append({"header": before[key][0], "change": "removed", "from": shown(key, ", ".join(before[key][1]))})
    return found[:CHANGES_LIMIT]


def change_value(value):
    """VALUE as a change names it: itself, or its size when its JSON is longer than CHANGES_VALUE_LIMIT."""
    size = len(json.dumps(value, ensure_ascii=False, default=repr))
    return value if size <= CHANGES_VALUE_LIMIT else {"size": size, "note": "too long to keep here"}


def json_changes(old, new, path, found, depth=0):
    """Append to FOUND the changes from OLD to NEW (two JSON values) under the field PATH: dictionaries by key
    (dotted paths, at most 6 levels), everything else as a whole."""
    if isinstance(old, dict) and isinstance(new, dict) and depth < 6:
        for key in sorted(set(old) | set(new), key=str):
            where = f"{path}.{key}" if path else str(key)
            if key not in new:
                found.append({"field": where, "from": change_value(old[key])})
            elif key not in old:
                found.append({"field": where, "to": change_value(new[key])})
            elif old[key] != new[key]:
                json_changes(old[key], new[key], where, found, depth + 1)
        return
    found.append({"field": path or "(body)", "from": change_value(old), "to": change_value(new)})


def body_changes(before, after, why=None):
    """[{"field", "from", "to", "why"}] by which the request body AFTER (what the proxy sent on) differs from BEFORE
    (what the agent sent): no "from" for a field the proxy added, no "to" for one it took out; "why" from WHY(field)
    when given. Both are JSON objects, else one change "(body)" that says the body was rewritten; [] when equal.
    At most CHANGES_LIMIT changes. Never a secret: the line a record is written as has the proxy's credentials taken
    out by value (Proxy.log)."""
    if before == after:
        return []
    try:
        old, new = json.loads(before), json.loads(after)
    except (ValueError, RecursionError):
        return [{"field": "(body)", "note": "rewritten; not JSON, so not told apart", "why": "proxy"}]
    found = []
    json_changes(old, new, "", found)
    for change in found:
        change["why"] = (why(change["field"]) if why else None) or "proxy"
    return found[:CHANGES_LIMIT]


def request_framing(headers, line=None):
    """Body framing of a request (LINE: its request line); ambiguous framing (smuggling) is refused - also what
    servers read apart: Transfer-Encoding in an HTTP/1.0 request (RFC 9112 6.1: faulty; an HTTP/1.0 server reads the
    chunked body as the next request) and a Content-Length past 2^63 - 1 (a 64-bit parser wraps it)."""
    encodings = [value for name, value in headers if name.lower() == "transfer-encoding"]
    lengths = {value.strip(" \t") for name, value in headers if name.lower() == "content-length"}
    if encodings:
        if lengths or [value.strip(" \t").lower() for value in encodings] != ["chunked"]:
            raise ValueError("ambiguous request framing (Transfer-Encoding)")
        if line is not None and line.endswith("HTTP/1.0"):
            raise ValueError("ambiguous request framing (Transfer-Encoding in an HTTP/1.0 request)")
        return ("chunked",)
    if lengths:
        if len(lengths) > 1 or not re.fullmatch(r"[0-9]{1,19}", next(iter(lengths))) or \
                int(next(iter(lengths))) > (1 << 63) - 1:
            raise ValueError("bad Content-Length")
        length = int(next(iter(lengths)))
        return ("length", length) if length else None
    return None


def response_framing(method, status, headers):
    if method == "HEAD" or 100 <= status < 200 or status in (204, 304) or (method == "CONNECT" and 200 <= status < 300):
        return None  # (a successful CONNECT is a tunnel: what follows is no body)
    if "chunked" in (header(headers, "transfer-encoding") or "").lower():
        return ("chunked",)
    length = header(headers, "content-length")
    if length is not None and length.isdigit():
        return ("length", int(length)) if int(length) else None
    return ("close",)


def ssh_banner(data):
    """DATA (a side's first bytes) carries an SSH banner: a line starting with "SSH-" in its first 255 bytes. Servers
    skip lines before the client's banner (RFC 4253 allows them before the server's), so one junk line first is no
    way past a refusal of SSH."""
    return any(line.lstrip(b"\r").startswith(b"SSH-") for line in (data or b"")[:255].split(b"\n"))


def host_matches(host, patterns):
    """True if HOST is one of PATTERNS (exact names, or *.domain for every name below domain)."""
    host = (host or "").lower().rstrip(".")
    return any(host == p or (p.startswith("*.") and host.endswith(p[1:])) for p in patterns)


def address_matches(address, patterns):
    """True if the destination ADDRESS (IPv4 or IPv6) is one of PATTERNS written as an address: any form of the same one
    (::1, [0:0::1]; an IPv4 address also as ::ffff:a.b.c.d). Names and anything else among PATTERNS never match."""
    def parsed(text):
        try:
            found = ipaddress.ip_address(str(text or "").strip().strip("[]").split("%", 1)[0])
        except ValueError:
            return None
        return getattr(found, "ipv4_mapped", None) or found
    wanted = parsed(address)
    return wanted is not None and any(parsed(pattern) == wanted for pattern in patterns)


REQUEST_LINE = LazyRegex(r"[!#$%&'*+.^_`|~0-9A-Za-z-]{1,20} [!-~]{1,8000} HTTP/1\.[01]")


def normal_path(target):
    """The path of a request TARGET as servers resolve it: decoded, without query and fragment, repeated slashes
    and dot segments resolved (/repos/x/../../gists is /gists), no trailing slash. Rules and the push check go by
    this, so an encoding or a .. is no way past them."""
    path = target.split("?")[0].split("#")[0]
    for _ in range(4):  # decoded until stable: a server that decodes twice reads %252e%252e as ..
        decoded = urllib.parse.unquote(path)
        if decoded == path:
            break
        path = decoded
    path = path.replace("\\", "/")
    # ;parameters of a segment are dropped, as servers such as Tomcat and GitHub do: /x/..;/y is /y.
    path = "/".join(segment.split(";", 1)[0] for segment in path.split("/"))
    path = posixpath.normpath("/" + re.sub(r"/+", "/", path).lstrip("/"))
    return "" if path == "/" else path.rstrip("/")


# A forge's API beside Git on one server (Gitea's and Forgejo's /api/v1 and /api/packages, GitLab's /api/v4 and
# /api/graphql): a file it writes may be named git-upload-pack, and its URL then ends as Git's does.
GIT_API_PREFIXES = ("api",)
GIT_SERVICES = ("git-upload-pack", "git-receive-pack")


def git_transport_request(method, path, target, headers):
    """The request is one of Git's smart HTTP requests, which alone get a Git login of the human's: GET
    REPO/info/refs?service=git-upload-pack|git-receive-pack, or a POST to REPO/git-upload-pack|git-receive-pack with
    Git's own Content-Type (exactly: a server reads a body as JSON or a form by that header, Gitea's API by
    "json" anywhere in it) - never below a forge's API (GIT_API_PREFIXES), where a file named git-upload-pack is
    written by the URL's end. PATH: the normalised path (normal_path) of TARGET."""
    segments = [segment for segment in str(path).split("/") if segment]
    if len(segments) < 2 or segments[0].lower() in GIT_API_PREFIXES:
        return False
    if method.upper() == "GET" and segments[-2:] == ["info", "refs"]:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(target).query)
        return query.get("service") in [[service] for service in GIT_SERVICES]
    if method.upper() != "POST" or segments[-1] not in GIT_SERVICES:
        return False
    types = [value.strip().lower() for name, value in headers if name.lower() == "content-type"]
    return types == [f"application/x-{segments[-1]}-request"]


# Git LFS (git lfs pre-push, git lfs push): the files go to the LFS server through its batch API (POST
# LFS_URL/objects/batch, operation "upload"), then a PUT each to the address it answers - before Git's own push, whose
# privacy check reads only the pointer files. While the check is on, an upload is asked (an http question; refused
# without approvals); a download is not.
LFS_UPLOAD_REASON = ("uploads Git LFS files, whose contents the privacy check of pushes does not read (it sees only "
                     "their pointer files); refused unless you allow it here, or start with --privacy-check off")
LFS_OBJECT_PATH = LazyRegex(r".*/(?:info/lfs/objects|gitlab-lfs/objects)/[0-9a-fA-F]{64}(?:/.*)?")


def lfs_request_kind(method, path, headers):
    """"batch" (a request to an LFS server's batch API: POST .../objects/batch, or Git LFS's own media type),
    "object" (a PUT or POST of one object to the paths Gitea, GitHub and GitLab serve them at), or None."""
    method = method.upper()
    types = [value.split(";")[0].strip().lower() for name, value in headers if name.lower() == "content-type"]
    if method == "POST" and (str(path).endswith("/objects/batch") or "application/vnd.git-lfs+json" in types):
        return "batch"
    if method in ("PUT", "POST", "PATCH") and LFS_OBJECT_PATH.fullmatch(str(path)):
        return "object"
    return None


def lfs_batch_uploads(body):
    """A batch request BODY (Ruleset.body: JSON, or unknown) may upload: everything but an object whose operation is
    exactly "download" (a key given twice, a body that cannot be read: held)."""
    return not (isinstance(body, dict) and Ruleset.member(body, "operation") == "download")


def ambiguous_path(target):
    """The raw path of request TARGET reads differently by server: decoded (as normal_path decodes it, %2F and a
    backslash as slashes) it has a dot segment, so where it leads depends on whether a server resolves it before or
    after decoding, or at all. normal_path takes the strictest reading, which is right for what refuses; what
    grants (an --llm key below its path prefix, an allow rule for some paths, the push check's own path test) must
    not go by it: a server that routes on the raw path (/tenantB/x%2F..%2F..%2FtenantA) serves another place than
    the one granted. An encoded slash alone (GitLab's group%2Fproject) changes no place."""
    path = target.split("?")[0].split("#")[0]
    for _ in range(4):
        decoded = urllib.parse.unquote(path)
        if decoded == path:
            break
        path = decoded
    return any(segment.split(";", 1)[0].strip() in (".", "..") for segment in path.replace("\\", "/").split("/"))


def path_matches(pattern, path, ignore_case=False):
    """PATH matches PATTERN: * stands for any characters within one segment, ** for any, slashes included; a
    /** at the end or between slashes also matches no segment at all (/gists/** covers POST /gists)."""
    expression = "".join("(?:/.*)?" if part == "/**" else ".*" if part == "**" else "[^/]*" if part == "*"
                         else re.escape(part) for part in re.split(r"(/\*\*(?=/|$)|\*\*|\*)", pattern))
    return re.fullmatch(expression, path or "/", re.S | (re.I if ignore_case else 0)) is not None


def maybe_address(text):
    """TEXT could be an IP address (ipaddress decides): an IPv6 address has a ":", an IPv4 address nothing but ASCII
    digits and dots. A host name is told apart without ipaddress's exception (several per request through the proxy)."""
    return ":" in text or not text.strip("0123456789.")


def is_address_origin(origin):
    host = origin.rsplit(":", 1)[0].strip("[]") if ":" in origin else origin
    if not maybe_address(host):
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def host_name(value):
    """The host of a Host header, lower case and without port, or None."""
    if not value:
        return None
    value = value.strip().lower()
    if value.startswith("["):
        return value[1:value.find("]")] if "]" in value else None
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


DEFAULT_PORTS = {"http": 80, "https": 443}
LOOPBACK_NAMES = frozenset({"localhost", "127.0.0.1", "::1"})
HOST_HEADER = LazyRegex(r"(?:\[([0-9A-Fa-f:.]{2,45})\]|([^\s\[\]:/@?#\\]{1,253}))(?::(\d{1,5}))?")


def host_authority(value):
    """(name, port) a Host header VALUE names: the name in lower case without a trailing dot (an address in its
    usual form), the port as given (None when it names none); None when it is malformed."""
    match = HOST_HEADER.fullmatch((value or "").strip())
    if not match:
        return None
    name = (match.group(1) or match.group(2)).lower().rstrip(".")
    if maybe_address(name):
        with contextlib.suppress(ValueError):
            name = str(ipaddress.ip_address(name))
    if match.group(1) and ":" not in name:
        return None  # [ ] holds IPv6 addresses only
    port = int(match.group(3)) if match.group(3) else None
    if port is not None and not 0 < port < 65536:
        return None
    return name, port


def host_routed(value):
    """The name a server that routes by the Host header reads in VALUE, or None for an address, a value in brackets or
    none: host_authority's, and for a value that one takes as malformed what stands before its first colon, in lower
    case without a trailing dot - "NAME:" (an empty port, which RFC 3986 allows), a port of 0, of six digits or of
    letters is the site NAME to a front end that reads the name and leaves the port alone. Where a name is a claim (an
    address open for the run's hosts, a new name on an address the human opened) such a value claims as "NAME" does."""
    found = host_authority(value)
    if found is not None:
        return None if maybe_address(found[0]) else found[0]
    text = (value or "").strip().lower()
    if text.startswith("["):
        return None
    name = text.split(":", 1)[0].strip().rstrip(".")
    return name if name and not maybe_address(name) else None


def host_agrees(value, names, port):
    """The Host header VALUE names one of NAMES (see host_authority), on PORT when it names a port: clients leave
    out only the scheme's default port, and a name without one still names that server, so only the name decides
    which tenant a front end serves."""
    found = host_authority(value)
    return found is not None and found[0] in names and found[1] in (None, port)


def host_claimed(headers, origin):
    """The Host header of HEADERS names another site than ORIGIN (what the proxy verified): the claim of
    verified_authority, as the push check reads it (another port alone is no other site). False without a Host."""
    value = header(headers, "host")
    if value is None:
        return False
    named = host_authority(value)
    return named is None or named[0] != origin_host(origin)


def origin_host(origin):
    """The host ORIGIN (the name the proxy verified, else address:port) names: the name in lower case without a
    trailing dot, an address in its usual form."""
    if is_address_origin(origin):
        address = origin.rsplit(":", 1)[0].strip("[]") if origin.count(":") == 1 or origin.startswith("[") else origin
        return str(ipaddress.ip_address(address))
    return origin.lower().rstrip(".")


def verified_authority(scheme, origin, record, host_header):
    """(authority, claim) of a request on a connection to ORIGIN (the name the proxy verified, else address:port):
    the authority as a URL names where the request really goes, and the agent's Host header HOST_HEADER, printable,
    when it names anything else (None when it agrees; then its own form is the authority, as the client wrote it).
    The claim is what a server routing by Host may act on; only the authority is checked."""
    port = str(record.get("destination", "")).rsplit(":", 1)[-1]
    port = int(port) if port.isdigit() else DEFAULT_PORTS.get(scheme)
    name = origin_host(origin)
    if host_header is not None and host_agrees(host_header, {name}, port):
        return printable_text(host_header.strip(), 300), None
    shown = f"[{name}]" if ":" in name else name
    authority = shown if port == DEFAULT_PORTS.get(scheme) else f"{shown}:{port}"
    return authority, (printable_text(host_header, 300) if host_header is not None else None)


def host_header_problem(headers, scheme, port, names, shown=None):
    """Why the request's Host header does not name the server a credential the proxy adds is bound to (one of
    NAMES, on PORT), or None. Front ends route by the Host header and one certificate and address serve many
    tenants, so a key bound to a.example must not go with "Host: b.example" (domain fronting). Absolute-form
    targets, HTTP/2 (:authority) and a second Host header are refused before this; the comparison ignores case
    and a trailing dot (host_agrees)."""
    values = [value for name, value in headers if name.lower() == "host"]
    if len(values) != 1:
        return "the request names no single Host"
    shown = shown or (sorted(names) or ["?"])[0]
    if host_authority(values[0]) is None:
        return f"the Host header {printable_text(values[0], 300)!r} is malformed"
    if host_agrees(values[0], names, port):
        return None
    return f"the Host header {printable_text(values[0], 300)} differs from {shown}" \
        + ("" if port == DEFAULT_PORTS.get(scheme) else f":{port}") + ", the server the credential is for"


LLM_KEY_HEADERS = ("authorization", "x-api-key", "api-key")


def llm_endpoint(entries, scheme, origin, port, path, target=None, anywhere=False):
    """The --llm endpoint (its entry) a request to ORIGIN:PORT PATH goes to, or None: its scheme and port, its
    verified name (HTTPS) or one of its pinned addresses (plain http), below its path prefix - as llm_head finds it.
    ANYWHERE: on any path of that server (its native APIs beside the prefix: the models a start offers hold there
    too)."""
    for entry in entries or []:
        if scheme != entry["scheme"] or port != entry["port"]:
            continue
        if scheme == "https" and origin.lower() != entry["host"]:
            continue
        if scheme == "http" and origin.rsplit(":", 1)[0].strip("[]") not in entry["addresses"]:
            continue
        prefix = entry.get("prefix", "")
        if prefix and not anywhere and (path != prefix and not path.startswith(prefix + "/") or
                                        ambiguous_path(target or path)):
            continue
        return entry
    return None


def model_api_endpoint(entries, scheme, origin, port, path, headers, target=None):
    """llm_endpoint of a request, but only when its Host header (HEADERS) names that endpoint, as a credential's must
    (host_header_problem): front ends route by the Host header, so a request at the endpoint's name or address that
    names another server there is no request to the agent's model API - rules for every host hold for it (as
    Ruleset.provider wants the claimed name to be the verified one)."""
    entry = llm_endpoint(entries, scheme, origin, port, path, target)
    if entry is None:
        return None
    host = str(entry["host"]).lower().rstrip(".")
    names = {origin.lower().rstrip(".")} if scheme == "https" else {host, *entry.get("addresses", [])}
    if host in LOOPBACK_NAMES:
        names |= LOOPBACK_NAMES
    return entry if host_header_problem(headers, scheme, port, names) is None else None


# ARTEX (--artex) beside the agent: its model traffic carries a placeholder of its own (artex.ARTEX_PLACEHOLDER), whose
# --llm entry ("artex": true; artex.proxy_llm_entries) gets the key only on the calls ARTEX makes - Chat Completions,
# Responses, Messages and the model list - with or without /v1 below the endpoint's prefix (review round 3 of 0.2.84: a
# prompt-injected ARTEX worker could use the key for the server's other APIs, /v1/files ...).
ARTEX_LLM_PATHS = ("/chat/completions", "/responses", "/messages", "/models")


def artex_llm_path(path, prefix=""):
    """Whether PATH (a request's normal path) is one of ARTEX_LLM_PATHS below the --llm endpoint's PREFIX."""
    rest = str(path or "").split("?", 1)[0].rstrip("/")
    if prefix:
        if not rest.startswith(prefix + "/"):
            return False
        rest = rest[len(prefix):]
    if rest.startswith("/v1/"):
        rest = rest[3:]
    return rest in ARTEX_LLM_PATHS


def llm_entries_for(entries, headers, artex=False):
    """The --llm ENTRIES one request goes by: ARTEX's own ("artex": true) for a connection of ARTEX's (ARTEX) or a
    request whose credential header (HEADERS, [(name, value)]) carries its placeholder - only those; every other
    request the others, as before ARTEX had one. A connection of ARTEX's without its entry (no --llm) gets none."""
    own = [entry for entry in entries or [] if entry.get("artex")]
    if artex or any(entry["placeholder"] in str(value) for name, value in headers or ()
                    if str(name).lower() in LLM_KEY_HEADERS for entry in own):
        return own
    return [entry for entry in entries or [] if not entry.get("artex")]


def llm_head(entries, scheme, origin, port, path, head, target=None):
    """--llm: (HEAD, endpoint name) with the endpoint's key where the agent sent the placeholder (or as a Bearer token
    where it sent no credentials) and its header secrets in place of the agent's own; (HEAD, None) unchanged for
    every other request. Only over the endpoint's scheme and port, to its verified name (HTTPS) or one of its
    pinned addresses (plain http), below its path prefix. ARTEX's entry ("artex": true): only where ARTEX sent its
    placeholder, on ARTEX_LLM_PATHS - never added to a request without it."""
    for entry in (entries or []) if head.endswith(b"\r\n\r\n") else []:
        if scheme != entry["scheme"] or port != entry["port"]:
            continue
        if scheme == "https" and origin.lower() != entry["host"]:
            continue
        if scheme == "http" and origin.rsplit(":", 1)[0].strip("[]") not in entry["addresses"]:
            continue
        prefix = entry.get("prefix", "")
        if prefix and (path != prefix and not path.startswith(prefix + "/") or ambiguous_path(target or path)):
            continue  # below the prefix only as every server reads the path (ambiguous_path)
        if entry.get("artex") and (not artex_llm_path(path, prefix) or ambiguous_path(target or path)):
            continue  # ARTEX's placeholder: its inference calls only
        lines = head[:-4].split(b"\r\n")
        own = {name.lower().encode() for name, _ in entry["headers"]}
        placeholder, key = entry["placeholder"].encode(), (entry.get("key") or "").encode()
        kept, credentials = [lines[0]], False
        for line in lines[1:]:
            name, _, value = line.partition(b":")
            name = name.lower()
            if name in own:
                continue
            if name.decode("latin-1") in LLM_KEY_HEADERS:
                if placeholder in value:
                    if not key:
                        continue  # no key for this server: the placeholder goes nowhere
                    line = line[:len(name)] + b":" + value.replace(placeholder, key)
                credentials = True
            kept.append(line)
        if key and not credentials and not entry.get("artex"):
            kept.append(b"Authorization: Bearer " + key)
        kept += [f"{name}: {value}".encode("latin-1") for name, value in entry["headers"]]
        return b"\r\n".join(kept) + b"\r\n\r\n", entry["name"]
    return head, None
