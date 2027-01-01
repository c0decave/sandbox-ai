#!/usr/bin/env python3
"""sandbox-ai limits: how much of its limit the account or API key in use has left.

  sandbox-ai llm limits [NAME] [--json]      the latest limits per provider and key (the --llm server NAME's, or all)
  sandbox-ai llm limits [NAME] --poll        ask the providers you allowed to be asked (Settings, usage_limits) now

Where the agents use a model API, the connection proxy reads the limits out of the answers' headers: Anthropic's
per-minute buckets of an API key, the 5 h and weekly utilisation of a Claude plan, OpenAI's and Groq's x-ratelimit-*,
the 5 h and weekly windows of Codex on a ChatGPT login, Mistral's. Nothing is asked of a provider for that (passive,
on by default: the default usage_limits "passive"). The latest of each account is kept in limits.json of sandbox-ai's
state directory with a short history (at most one point a minute) - never the key or the login itself, only an alias
(the --llm server's name, "login" for a plan, else 8 hex digits of a salted hash of the key).

The per-minute buckets and the 5 h, weekly or monthly windows are two things and are named so: a bucket refills as it
is used (its use matters only when a 429 comes), a window is an allowance that resets at a time. You are told at 80 %
of a window (default usage_limits "warn"), when it is reached and when it resets (Activity, a desktop notification, the
app and the phone channels of sandbox-ai notify); a 429 says which limit was reached and when it resets.

Active polls (off by default; from the host, so that no key enters the sandbox; while a run that uses the provider
runs, one request per provider for all runs, every 10 minutes - "interval" -, backing off after a 429 or an error and
honouring Retry-After up to 30 minutes): the usage_limits setting "poll" lists the LLM servers asked - OpenRouter
(GET /api/v1/key: the key's limit and use), OpenCode Go (its usage), DeepSeek (the balance), Melious (billing and
usage: unofficial, any shape is tolerated). A Claude plan (api.anthropic.com/api/oauth/usage) and a ChatGPT plan
(chatgpt.com/backend-api/wham/usage) are asked only with their own switch in "subscription": those endpoints are
undocumented and may change or limit you; the login is taken only from sandbox-ai's own login store (sandbox-ai login
AGENT), never from an agent's files - without one only the headers say the plan's limits. An admin key of Anthropic or
OpenAI (the secrets ANTHROPIC_ADMIN_KEY, OPENAI_ADMIN_KEY; "admin" switches) gives the month's spend.

Standard library only; the modules load it by path.
"""
import argparse
import contextlib
import importlib.util
import json
import math
import os
from pathlib import Path
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
LOADING = threading.RLock()
_modules = {}

EVENTS_FILE = "limits-events.jsonl"  # in a run's log directory: what the watch told (the Activity page reads it)
VERSION = 1
HISTORY_POINTS = 240         # per account
HISTORY_SECONDS = 60         # at most one point a minute
STALE_DAYS = 30              # an account not seen for this long is forgotten
ACCOUNTS_MAX = 100           # accounts the store keeps (the least recently seen go first)
ACCOUNT_WINDOWS_MAX = 48     # windows one account keeps (a server names them: the least recently seen go first)
EVENTS_PER_MINUTE = 8        # events one account tells in a minute at most (a server decides what it sends: no flood)
WINDOW_STALE_SECONDS = 2 * 86400
BACKOFF_MAX = 1800           # seconds: the longest a poll waits after a refusal or error
BODY_LIMIT = 1 << 20
TIMEOUT = 10
WATCH_SECONDS = 5.0
POLL_TICK = 15.0
NAME_LIMIT = 64
SHOW_CHOICES = ("left", "used")  # usage_limits "show": the views say what is left of a window, or the share used
LEFT_WARN, LEFT_BAD = 30, 5      # the colour of a window by what is left: orange at 30 % or less, red at 5 % or less

DEFAULT_SETTINGS = {"passive": True, "warn": 80, "interval": 10, "show": "left", "poll": [],
                    "subscription": {"claude": False, "codex": False}, "admin": {"anthropic": False, "openai": False}}
PROVIDER_LABELS = {"anthropic": "Anthropic", "openai": "OpenAI", "openrouter": "OpenRouter", "mistral": "Mistral",
                   "melious": "Melious", "opencode": "OpenCode Go", "deepseek": "DeepSeek", "groq": "Groq",
                   "xai": "xAI", "google": "Google"}
KIND_WORDS = {"api": "API key", "subscription": "plan login", "key": "key"}
PLAN_LABELS = {"anthropic": "Claude", "openai": "ChatGPT"}  # (whose plan a plan login is)
OPENROUTER_URL = "https://openrouter.ai/api/v1/key"
OPENCODE_URL = "https://opencode.ai/inference/go/v1/usage"
DEEPSEEK_URL = "https://api.deepseek.com/user/balance"
MELIOUS_URLS = ("https://api.melious.ai/v1/billing/balance", "https://api.melious.ai/v1/billing/subscription/token-estimate",
                "https://api.melious.ai/v1/account/usage?period=day", "https://api.melious.ai/v1/account/usage?period=week",
                "https://api.melious.ai/v1/account/usage?period=month")
CLAUDE_USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
CHATGPT_USAGE_URL = "https://chatgpt.com/backend-api/wham/usage"
ANTHROPIC_COST_URL = "https://api.anthropic.com/v1/organizations/cost_report"
OPENAI_COST_URL = "https://api.openai.com/v1/organization/costs"
POLL_HOSTS = {"openrouter.ai": "openrouter", "opencode.ai": "opencode", "api.deepseek.com": "deepseek",
              "api.melious.ai": "melious"}


def module(name):
    """A sibling module of sandbox-ai, loaded once."""
    with LOADING:
        if name not in _modules:
            spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_limits", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _modules[name] = loaded
        return _modules[name]


def runtime():
    """runtime.py: the header parsing the proxy does (rate_reset, rate_window ...), one implementation."""
    return module("runtime")


def printable(text):
    return "".join(c if c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256 else f"\\u{ord(c):04x}"
                   for c in str(text))


# -- settings ----------------------------------------------------------------------------------------------------------

def check_setting(value, where="usage_limits"):
    """VALUE (the usage_limits default: an object) checked; ValueError names what is wrong. Returns it."""
    if not isinstance(value, dict):
        raise ValueError(f"{where} is an object: {{\"passive\": true, \"warn\": 80, \"interval\": 10, \"show\": "
                         "\"left\", \"poll\": [\"openrouter\"], \"subscription\": {\"claude\": false, \"codex\": false}, \"admin\": "
                         "{\"anthropic\": false, \"openai\": false}}")
    unknown = sorted(set(value) - set(DEFAULT_SETTINGS))
    if unknown:
        raise ValueError(f"{where}: unknown {', '.join(unknown)} (known: {', '.join(DEFAULT_SETTINGS)})")
    if "passive" in value and not isinstance(value["passive"], bool):
        raise ValueError(f"{where}: passive is true or false (false: the proxy reads no limits out of the answers)")
    for key, low, high, what in (("warn", 1, 100, "the share of a window (percent) at which you are told"),
                                 ("interval", 1, 1440, "minutes between two active polls")):
        if key in value and (isinstance(value[key], bool) or not isinstance(value[key], int)
                             or not low <= value[key] <= high):
            raise ValueError(f"{where}: {key} is a whole number from {low} to {high} ({what})")
    if "show" in value and value["show"] not in SHOW_CHOICES:
        raise ValueError(f"{where}: show is \"left\" (what is left of a window: the default) or \"used\" (the share used)")
    poll = value.get("poll", [])
    if not isinstance(poll, list) or not all(isinstance(n, str) and 0 < len(n) <= NAME_LIMIT for n in poll):
        raise ValueError(f"{where}: poll is a list of the names of the LLM servers that may be asked their limits")
    for key, names in (("subscription", ("claude", "codex")), ("admin", ("anthropic", "openai"))):
        group = value.get(key, {})
        if not isinstance(group, dict) or set(group) - set(names) or \
                not all(isinstance(group[n], bool) for n in group):
            shape = ", ".join('"%s": true or false' % n for n in names)
            raise ValueError(f"{where}: {key} is {{{shape}}}")
    return value


def settings(document=None):
    """The usage_limits default DOCUMENT (an object, else none) over the built-in values; a damaged one counts as
    the built-in values (the launcher refuses it at the start: load_user_defaults)."""
    result = json.loads(json.dumps(DEFAULT_SETTINGS))
    try:
        check_setting(document, "usage_limits") if document is not None else None
    except ValueError:
        return result
    for key, value in (document or {}).items():
        if isinstance(result[key], dict):
            result[key].update(value)
        else:
            result[key] = value
    return result


def load_defaults_settings():
    """settings() of the user's defaults file (the launcher's: configio), the built-in ones without it."""
    try:
        data = module("configio").read_config_bytes(module("configio").defaults_file())
        document = json.loads(data).get("usage_limits")
    except (OSError, ValueError, RecursionError, AttributeError):
        document = None
    return settings(document)


def poll_allowed_command(name):
    """The `sandbox-ai defaults set usage_limits JSON` that adds the server NAME to what is polled ("poll"), every other
    setting of the user's usage_limits kept as it is (dead-end r9 s5a: llm limits NAME --poll offers it)."""
    try:
        data = module("configio").read_config_bytes(module("configio").defaults_file())
        document = json.loads(data).get("usage_limits")
    except (OSError, ValueError, RecursionError, AttributeError):
        document = None
    document = dict(document) if isinstance(document, dict) else {}
    polled = [item for item in document.get("poll") or [] if isinstance(item, str)] \
        if isinstance(document.get("poll"), list) else []
    document["poll"] = [*polled, name] if name not in polled else polled
    return ["sandbox-ai", "defaults", "set", "usage_limits", json.dumps(document, separators=(",", ":"))]


# -- the store ---------------------------------------------------------------------------------------------------------

def state_path():
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "limits.json"


def empty_store():
    return {"version": VERSION, "accounts": {}, "history": {}, "polls": {}}


def load(path=None):
    """The store (limits.json); an empty one without a file, or when it is damaged."""
    path = Path(path) if path else state_path()
    try:
        data = module("configio").read_config_bytes(path, 8 << 20)
        document = json.loads(data)
    except (OSError, ValueError, RecursionError, AttributeError):
        return empty_store()
    if not isinstance(document, dict) or document.get("version") != VERSION or \
            not isinstance(document.get("accounts"), dict):
        return empty_store()
    for key in ("history", "polls"):
        if not isinstance(document.get(key), dict):
            document[key] = {}
    document["accounts"] = {key: tidy(account) for key, account in document["accounts"].items()
                            if isinstance(account, dict)}
    return document


def tidy(account):
    """ACCOUNT of a store a hand edited or another version wrote, as the code below can read it: windows a list of
    windows, the other parts the objects they are."""
    account["windows"] = [w for w in account["windows"] if isinstance(w, dict)] \
        if isinstance(account.get("windows"), list) else []
    for key in ("warned", "probes", "sources"):
        if not isinstance(account.get(key), dict):
            account.pop(key, None)
    if not isinstance(account.get("told"), list):
        account.pop("told", None)
    return account


def save(store, path=None):
    path = Path(path) if path else state_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}")
    temporary.write_text(json.dumps(store, separators=(",", ":")) + "\n")
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


@contextlib.contextmanager
def updating(path=None):
    """The store, read, yielded for a change and written back, under the lock every writer of it takes (the launchers
    of the runs side by side)."""
    path = Path(path) if path else state_path()
    with module("filelock").locked(path):
        store = load(path)
        yield store
        save(store, path)


def account_key(record):
    return f"{record.get('provider')}/{record.get('kind') or 'api'}/{record.get('alias') or 'key'}"


def window_key(window):
    return f"{window.get('name')}/{window['scope']}" if window.get("scope") else str(window.get("name"))


def expired(window, now):
    """A window whose reset time has passed: what was read is not true any more."""
    return window.get("bucket") == "window" and isinstance(window.get("resets_at"), (int, float)) and \
        window["resets_at"] <= now


def merge(store, record, now=None, warn=80, source="headers"):
    """RECORD (the proxy's limits record, or a poll's) into STORE: the account's latest windows (the record's replace
    those of the same name), credits, plan, the history, and the events it makes - [{"type": warn | reached | reset |
    limited, "account", "provider", "alias", "window", "used_pct", "resets_at", "text"}]. A window warned at WARN
    percent or reached is not told again until it has fallen below WARN (it reset); a per-minute bucket is told only
    when a 429 says it was reached (once a minute)."""
    now = time.time() if now is None else now
    key = account_key(record)
    account = store["accounts"].setdefault(key, {"provider": record.get("provider"), "kind": record.get("kind") or "api",
                                                 "alias": record.get("alias") or "key", "windows": []})
    if account["windows"] and now < float(account.get("seen_at") or 0) - 5:
        return []  # (older than what is kept: a log read again, a run that wrote it later)
    old = {window_key(w): w for w in account.get("windows") or []}
    warned = account.setdefault("warned", {})
    events = []
    reached_names = set(record.get("reached") or [])
    told_reached = False
    for window in record.get("windows") or []:
        name = window_key(window)
        stored = {**window, "seen_at": round(now, 3), "source": source}
        old[name] = stored
        percent = window.get("used_pct")
        level = int((warned.get(name) or {}).get("level") or 0)
        if window.get("bucket") != "window" or percent is None:
            continue
        gone = name in reached_names or percent >= 100
        new = 100 if gone else warn if percent >= warn else 0
        if new < level:
            warned[name] = {"level": new}
            if new == 0:
                events.append(event("reset", key, record, window, now))
        elif new > level:
            warned[name] = {"level": new}
            events.append(event("reached" if new == 100 else "warn", key, record, window, now))
            told_reached = told_reached or new == 100
    account["windows"] = [w for w in old.values() if now - w.get("seen_at", now) < WINDOW_STALE_SECONDS]
    if len(account["windows"]) > ACCOUNT_WINDOWS_MAX:  # (a server names them: the latest seen stay)
        account["windows"] = sorted(account["windows"], key=lambda w: w.get("seen_at", now))[-ACCOUNT_WINDOWS_MAX:]
    kept = {window_key(w) for w in account["windows"]}
    for name in [name for name in warned if name not in kept]:
        del warned[name]  # (the levels of the windows that went)
    for field in ("plan", "credits", "extra"):
        if record.get(field) is not None:
            account[field] = record[field]
    account.update(provider=record.get("provider"), kind=record.get("kind") or "api", seen_at=round(now, 3),
                   alias=record.get("alias") or "key")
    account.setdefault("sources", {})[source] = round(now, 3)
    status = record.get("status")
    account["status"] = "reached" if status == "reached" else \
        "reached" if any((w.get("used_pct") or 0) >= 100 and not expired(w, now) for w in account["windows"]) else "ok"
    if record.get("http") == 429:
        account["reached"] = list(record.get("reached") or [])
        account["retry_after"] = record.get("retry_after")
        account["resets_at"] = record.get("resets_at")
        if not told_reached and now - float(account.get("limited_at") or 0) >= 60:
            account["limited_at"] = round(now, 3)
            events.append(event("limited", key, record, None, now))
    elif account.get("reached") and status != "reached":
        account.pop("reached", None)
        account.pop("retry_after", None)
        account.pop("resets_at", None)
    # (what a server sends decides what is told: an account tells EVENTS_PER_MINUTE at most; the state above is kept)
    recent = [at for at in account.get("told") or [] if isinstance(at, (int, float)) and 0 <= now - at < 60]
    events = events[:max(0, EVENTS_PER_MINUTE - len(recent))]
    account["told"] = recent + [round(now, 3)] * len(events)
    points = store["history"].setdefault(key, [])
    marks = {window_key(w): w["used_pct"] for w in record.get("windows") or [] if w.get("used_pct") is not None}
    if marks and (not points or now - points[-1][0] >= HISTORY_SECONDS):
        points.append([round(now), marks])
        del points[:-HISTORY_POINTS]
    forget(store, now, key)
    return events


def forget(store, now, keep=None):
    """The accounts of STORE not seen for STALE_DAYS go, and (past ACCOUNTS_MAX) the least recently seen; the account
    KEEP never, with its history (what a server that names a new key in every answer fills the file with)."""
    def last(account):  # (an account only a poll asked about has no answers yet: its probes' times)
        probes = [float(p.get("at") or 0) for p in (account.get("probes") or {}).values() if isinstance(p, dict)]
        return float(account.get("seen_at") or max(probes, default=now))
    seen = {key: last(account) if isinstance(account, dict) else 0.0 for key, account in store["accounts"].items()}
    gone = [key for key, at in seen.items() if key != keep and now - at >= STALE_DAYS * 86400]
    left = sorted((at, key) for key, at in seen.items() if key not in gone and key != keep)
    gone += [key for _, key in left[:max(0, len(left) + (keep in seen) - ACCOUNTS_MAX)]]
    for key in gone:
        store["accounts"].pop(key, None)
    for key in [key for key in store["history"] if key not in store["accounts"]]:
        store["history"].pop(key, None)


def expire(store, now=None):
    """The windows of STORE that were told (80 % or reached) and whose reset time has passed, told as reset: the note comes
    when the window resets, not with the next answer of the provider. Returns the events."""
    now = time.time() if now is None else now
    events = []
    for key, account in store["accounts"].items():
        if not isinstance(account, dict):
            continue
        warned = account.get("warned") or {}
        for window in account.get("windows") or []:
            name = window_key(window)
            if int((warned.get(name) or {}).get("level") or 0) and expired(window, now):
                warned[name] = {"level": 0}
                record = {"provider": account.get("provider"), "kind": account.get("kind"), "alias": account.get("alias")}
                found = event("reset", key, record, {**window, "used_pct": None}, now)
                found["text"] = event_text(found, now)
                events.append(found)
    return events


def first_reset_told(store):
    """The earliest reset time of the windows of STORE that were told (80 % or reached): from then on expire() has a
    window to tell as reset; None when none was told."""
    times = []
    for account in store["accounts"].values():
        if not isinstance(account, dict):
            continue
        warned = account.get("warned") or {}
        for window in account.get("windows") or []:
            name = window_key(window)
            if int((warned.get(name) or {}).get("level") or 0) and window.get("bucket") == "window" and \
                    isinstance(window.get("resets_at"), (int, float)):
                times.append(window["resets_at"])
    return min(times) if times else None


def event(kind, key, record, window, now):
    """One event of merge()."""
    provider, alias = record.get("provider"), record.get("alias")
    result = {"type": kind, "account": key, "provider": provider, "alias": alias, "kind": record.get("kind"),
              "time": round(now, 3)}
    if window is not None:
        result.update(window=window_key(window), label=window_label(window), bucket=window.get("bucket"),
                      used_pct=window.get("used_pct"),
                      resets_at=window.get("resets_at"))
    else:
        result.update(reached=list(record.get("reached") or []), resets_at=record.get("resets_at"),
                      retry_after=record.get("retry_after"))
    result["text"] = event_text(result, now)
    return result


def account_label(provider, kind, alias):
    name = PROVIDER_LABELS.get(provider) or (str(provider)[4:] if str(provider).startswith("llm:") else str(provider))
    if str(provider).startswith("llm:"):
        return f"{name} (LLM server)"
    which = KIND_WORDS.get(kind, kind)
    if kind == "subscription":  # (a plan is the product's: Claude Pro/Max, a ChatGPT plan - not the API's)
        name = PLAN_LABELS.get(provider) or name
    return f"{name} {which}" + ("" if alias in ("login", "key", None) else f" {alias_shown(alias)}")


def alias_shown(alias):
    """An alias as a label shows it: a plan login's account by its fingerprint alone (login-1a2b3c4d: 1a2b3c4d)."""
    alias = str(alias)
    return alias[6:] if alias.startswith("login-") else alias


def clock_text(epoch, now=None):
    """EPOCH as the local time of day (14:20), with the weekday after a day and the date after a week."""
    now = time.time() if now is None else now
    local, ahead = time.localtime(epoch), epoch - now
    if time.strftime("%Y%m%d", local) == time.strftime("%Y%m%d", time.localtime(now)):
        return time.strftime("%H:%M", local)
    return time.strftime("%a %H:%M" if abs(ahead) < 6 * 86400 else "%Y-%m-%d %H:%M", local)


def age_text(then, now=None):
    now = time.time() if now is None else now
    seconds = max(0, int(now - then))
    return "just now" if seconds < 45 else f"{seconds // 60} min ago" if seconds < 5400 else \
        f"{seconds // 3600} h ago" if seconds < 172800 else f"{seconds // 86400} days ago"


# The fixed words of the lines (windows_text's SAY maps each to the language shown: the app's and the web's)
WORDS = ("used", "resets", "left", "reset", "balance", "weekly", "monthly", "daily", "rolling", "total", "requests",
         "tokens", "input tokens", "output tokens", "subscription", "per minute", "weekly-opus", "weekly-sonnet",
         "reached", "spend limit", "rate limit")


def spoken(say):
    """SAY (word -> its translation or None, or None) as a function that gives the word itself when it knows no other."""
    return (lambda word: (say(word) if say else None) or word)


def window_label(window, say=None):
    """A window's name as it is shown: a bucket per minute ("tokens/min"), else its name ("5h", "weekly"); SAY
    translates the fixed words."""
    say = spoken(say)
    if window.get("bucket") == "minute":
        return f"{say(window['scope'].replace('_', ' '))}/min" if window.get("scope") else say("per minute")
    scope = "USD" if window.get("scope") == "usd" else say(str(window["scope"])) if window.get("scope") else None
    name = say(str(window.get("name")))
    return f"{name} {scope}" if scope else name


def event_text(ev, now=None):
    """The words of an event: which limit and when it resets."""
    who = account_label(ev.get("provider"), ev.get("kind"), ev.get("alias"))
    when = f"; resets {clock_text(ev['resets_at'], now)}" if isinstance(ev.get("resets_at"), (int, float)) else ""
    if ev["type"] == "limited":
        names = ", ".join(ev.get("reached") or []) or "a limit"
        retry = f" (retry in {int(ev['retry_after'])} s)" if isinstance(ev.get("retry_after"), (int, float)) else ""
        return f"{who}: refused (429), {names} reached{retry}{when}"
    window = ev.get("label") or ev.get("window") or "?"
    percent = ev.get("used_pct")
    share = f"{percent:.0f} %" if isinstance(percent, (int, float)) else "?"
    if ev["type"] == "reached":
        return f"{who}: the {window} limit is reached ({share} used){when}"
    if ev["type"] == "reset":
        return f"{who}: the {window} limit has reset" + (f" ({share} used now)" if isinstance(percent, (int, float)) else "")
    return f"{who}: the {window} limit is {share} used{when}"


def windows_text(account, now=None, say=None, show="left"):
    """The short line of an account's windows: "5h 46% left, weekly 92% left; resets 14:20" (SHOW "used": "5h 54% used,
    weekly 8% used"; a per-minute bucket "tokens/min 75% left (30,000 left)") - the windows that reset (5h, weekly,
    monthly ...) first, the per-minute buckets after them with what is left. SAY maps a fixed word (used, resets, left, reset) to the language shown (the app's)."""
    now = time.time() if now is None else now
    say = spoken(say)
    windows = account.get("windows") or []
    parts, soonest = [], None
    for window in sorted(windows, key=lambda w: (w.get("bucket") != "window", window_label(w))):
        label = window_label(window, say)
        if expired(window, now):
            parts.append(f"{label} {say('reset')}")
            continue
        if finite(window.get("used_pct")) is not None:  # (the word after each share: a count of a bucket follows it)
            text = f"{label} {shown_whole(window['used_pct'], show)}% {say('used' if show == 'used' else 'left')}"
        elif window.get("remaining") is not None:
            text = f"{label} {number_text(window['remaining'])} {say('left')}"
        else:
            continue
        if window.get("bucket") == "minute" and window.get("remaining") is not None:
            text += f" ({number_text(window['remaining'])} {say('left')})"
        parts.append(text)
        if window.get("bucket") == "window" and finite(window.get("resets_at")) is not None:
            soonest = window["resets_at"] if soonest is None else min(soonest, window["resets_at"])
    text = ", ".join(parts)
    credits = account.get("credits")
    if isinstance(credits, dict) and credits.get("balance") is not None:
        currency = credits.get("currency") or ""
        text += ("; " if text else "") + f"{say('balance')} {number_text(credits['balance'])}{(' ' + currency) if currency else ''}"
    reached = account.get("reached") if account.get("status") == "reached" and isinstance(account.get("reached"), list) \
        else None  # (a 429: which limit, and when it resets)
    if reached:
        text += ("; " if text else "") + f"{say('reached')}: " + ", ".join(say(str(name)) for name in reached[:6])
        if soonest is None and isinstance(account.get("resets_at"), (int, float)):
            soonest = account["resets_at"]
    if soonest is not None:
        text += f"; {say('resets')} {clock_text(soonest, now)}"
    return text


def number_text(value):
    if not isinstance(value, (int, float)):
        return str(value)
    return f"{value:,.0f}" if abs(value) >= 1000 else f"{value:.2f}".rstrip("0").rstrip(".")


def summary_text(record, now=None, say=None, show="left"):
    """The line of one record (the connection log's "limits"): windows_text of it."""
    return windows_text(record, now, say, show)


# -- what is told ------------------------------------------------------------------------------------------------------

class Reporter:
    """What a watch does with events: a line each into the run's EVENTS_FILE (the Activity page), and NOTIFY(title, text,
    event) (a desktop notification, the phone channels)."""

    def __init__(self, log_dir=None, notify=None, run=None):
        self.log_dir, self.notify, self.run = Path(log_dir) if log_dir else None, notify, run
        self.lock = threading.Lock()

    def __call__(self, events):
        for ev in events:
            if self.log_dir is not None:
                line = json.dumps({"v": 1, **ev, "run": self.run}, separators=(",", ":")) + "\n"
                with self.lock, contextlib.suppress(OSError):
                    fd = os.open(self.log_dir / EVENTS_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW,
                                 0o600)
                    try:
                        os.write(fd, line.encode())
                    finally:
                        os.close(fd)
            if self.notify is not None and ev.get("type") in ("warn", "reached", "reset", "limited"):
                with contextlib.suppress(Exception):
                    self.notify("sandbox-ai: usage limit" + (" reset" if ev["type"] == "reset" else ""),
                                ev["text"], ev)


class LimitsWatch:
    """In the launcher while a run goes: the limits lines the proxy wrote into the spend log, kept in the store and told
    (REPORT(events)). Never raises into the run."""

    def __init__(self, path, report, store_path=None, warn=80, clock=time.time):
        self.path, self.report, self.store_path, self.warn, self.clock = Path(path), report, store_path, warn, clock
        self.offset, self.pending = 0, b""
        self.stop_event, self.thread = threading.Event(), None
        self.store_seen = (None, None)  # (the store's stamp when it was read last, the next reset it holds then)

    def reset_notes(self):
        """The windows that were told and whose time has come: told as reset (also when no answer comes after it).
        The store is read again only when it changed or the next reset it holds has come, and written only when a
        window did reset (it was read and written back at every look: 12 rewrites a minute for each run)."""
        path = Path(self.store_path) if self.store_path else state_path()
        now = self.clock()
        try:
            info = os.stat(path)
            stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
        except OSError:
            stamp = None
        seen, due = self.store_seen
        if stamp is not None and stamp == seen and (due is None or now < due):
            return 0
        due = first_reset_told(load(path))
        self.store_seen = (stamp, due)
        if due is None or now < due:
            return 0
        with updating(self.store_path) as store:
            events = expire(store, now)
        self.store_seen = (None, None)  # (written: read again at the next look)
        if events:
            self.report(events)
        return len(events)

    def look(self):
        """The new lines of the spend log: the number of limits records kept."""
        try:
            with open(self.path, "rb") as stream:
                stream.seek(self.offset)
                data = stream.read(1 << 20)
        except OSError:
            return 0
        self.offset += len(data)
        self.pending += data
        *lines, self.pending = self.pending.split(b"\n")
        records = []
        for line in lines:
            if b'"limits"' not in line:
                continue
            try:
                record = json.loads(line)
            except (ValueError, RecursionError, UnicodeDecodeError):
                continue
            if isinstance(record, dict) and record.get("event") == "limits" and isinstance(record.get("provider"), str) \
                    and (record.get("windows") or record.get("reached")):
                records.append(record)
        if not records:
            return 0
        events = []
        with updating(self.store_path) as store:
            for record in records:
                events += merge(store, {k: v for k, v in record.items() if k not in ("event", "v", "time")},
                                record.get("time") if isinstance(record.get("time"), (int, float)) else self.clock(),
                                self.warn)
        if events:
            self.report(events)
        return len(records)

    def serve(self):
        while not self.stop_event.wait(WATCH_SECONDS):
            with contextlib.suppress(Exception):
                self.look()
            with contextlib.suppress(Exception):
                self.reset_notes()
        with contextlib.suppress(Exception):
            self.look()  # the last of the run

    def start(self):
        self.thread = threading.Thread(target=self.serve, daemon=True, name="sandbox-ai-limits")
        self.thread.start()
        return self

    def stop(self):
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(5)


# -- active polls ------------------------------------------------------------------------------------------------------

class PollError(Exception):
    """A poll that did not give limits: its words, the HTTP status, and Retry-After seconds when the provider said."""

    def __init__(self, message, status=None, retry_after=None):
        super().__init__(message)
        self.status, self.retry_after = status, retry_after


def http_get(url, headers, timeout=TIMEOUT):
    """(status, {lower-case header: value}, body bytes) of GET URL from this host: no proxy, no redirect, at most
    BODY_LIMIT bytes; OSError when there is no answer."""
    import urllib.error
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "sandbox-ai", **headers})
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status, {k.lower(): v for k, v in response.headers.items()}, response.read(BODY_LIMIT)
    except urllib.error.HTTPError as exc:
        with exc:
            return exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read(BODY_LIMIT) if exc.fp else b""


def get_json(http, url, headers, now):
    """The JSON object GET URL answers; PollError for a refusal (a 429 with its Retry-After), an error or a body that
    is none."""
    try:
        status, got, body = http(url, headers)
    except (OSError, ValueError) as exc:
        raise PollError(f"no answer: {printable(getattr(exc, 'reason', exc))[:150]}") from None
    if status != 200:
        retry = runtime().rate_number(got.get("retry-after")) if status == 429 else None
        raise PollError(f"HTTP {status}", status, retry)
    try:
        document = json.loads(body)
    except (ValueError, RecursionError, UnicodeDecodeError):
        raise PollError("the answer is no JSON") from None
    if not isinstance(document, dict):
        raise PollError("the answer is no JSON object")
    return document


def number(value):
    """VALUE (a number or a number's text) as a float, else None."""
    return runtime().rate_number(value)


def percent_window(name, percent, resets, now, scope=None, status=None):
    """A window of a poll: PERCENT used (0..100, can pass), RESETS (a time in any form) as epoch seconds."""
    return runtime().rate_window(name, "window", scope, used_pct=number(percent),
                                 resets_at=runtime().rate_reset(resets, now) if resets is not None else None,
                                 status=status)


def next_reset(cadence, now):
    """The next midnight UTC of a daily key limit, Monday's of a weekly one, the 1st's of a monthly one (OpenRouter's
    limit_reset), else None."""
    import datetime
    moment = datetime.datetime.fromtimestamp(now, datetime.timezone.utc)
    day = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    if cadence == "daily":
        found = day + datetime.timedelta(days=1)
    elif cadence == "weekly":
        found = day + datetime.timedelta(days=7 - day.weekday())
    elif cadence == "monthly":
        found = (day.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
    else:
        return None
    return found.timestamp()


def parse_openrouter(document, now):
    """OpenRouter's GET /api/v1/key: the key's own limit (USD) with what is left and when it resets, the use per day,
    week and month; a key without a limit says its use."""
    data = document.get("data") if isinstance(document.get("data"), dict) else document
    limit, remaining, used = number(data.get("limit")), number(data.get("limit_remaining")), number(data.get("usage"))
    windows = []
    cadence = data.get("limit_reset") if isinstance(data.get("limit_reset"), str) else None
    if limit is not None and limit > 0:
        windows.append(runtime().rate_window(cadence or "total", "window", "usd", limit, remaining,
                                             resets_at=next_reset(cadence, now)))
    extra = {name: number(data.get(f"usage_{name}")) for name in ("daily", "weekly", "monthly")
             if number(data.get(f"usage_{name}")) is not None}
    credits = {"usage": used} if used is not None else None
    if not windows and credits is None:
        return None
    return {"windows": windows, "credits": credits, "extra": {"usage_usd": extra} if extra else None,
            "status": "reached" if limit and remaining is not None and remaining <= 0 else "ok"}


def parse_opencode(document, now):
    """OpenCode Go's usage: rolling, weekly and monthly {status, percent, resetsAt}."""
    usage = document.get("usage") if isinstance(document.get("usage"), dict) else document
    windows = []
    for name in ("rolling", "weekly", "monthly"):
        part = usage.get(name)
        if isinstance(part, dict) and number(part.get("percent")) is not None:
            windows.append(percent_window(name, part["percent"], part.get("resetsAt"), now,
                                          status=part.get("status")))
    return {"windows": windows} if windows else None


def parse_deepseek(document, now):
    """DeepSeek's GET /user/balance: is_available and balance_infos [{currency, total_balance, ...}]."""
    infos = [i for i in document.get("balance_infos") or [] if isinstance(i, dict)]
    if not infos and "is_available" not in document:
        return None
    first = infos[0] if infos else {}
    credits = {"balance": number(first.get("total_balance")), "currency": str(first.get("currency") or "")[:8],
               "available": bool(document.get("is_available"))}
    return {"windows": [], "credits": {k: v for k, v in credits.items() if v is not None},
            "status": "ok" if document.get("is_available", True) else "reached",
            "reached": None if document.get("is_available", True) else ["balance"]}


def find_numbers(value, names, depth=0):
    """The first number of the keys NAMES anywhere in VALUE (a dict or list from an answer of any shape)."""
    if depth > 6:
        return None
    if isinstance(value, dict):
        for name in names:
            if number(value.get(name)) is not None and not isinstance(value.get(name), bool):
                return number(value[name])
        for nested in value.values():
            found = find_numbers(nested, names, depth + 1)
            if found is not None:
                return found
    elif isinstance(value, list):
        for nested in value[:20]:
            found = find_numbers(nested, names, depth + 1)
            if found is not None:
                return found
    return None


def parse_melious(documents, now):
    """Melious' billing balance, subscription token estimate and use of a day, week and month (unofficial: any shape
    is read as far as it goes - a balance, a share used, tokens left)."""
    balance = find_numbers(documents.get("balance"), ("balance", "credits", "available", "remaining"))
    percent = find_numbers(documents.get("estimate"), ("used_percent", "percent_used", "utilization", "percent"))
    left = find_numbers(documents.get("estimate"), ("tokens_remaining", "remaining_tokens", "remaining"))
    windows = []
    if percent is not None:
        windows.append(percent_window("subscription", percent, None, now))
    elif left is not None:
        windows.append(runtime().rate_window("subscription", "window", "tokens", remaining=left))
    extra = {period: number_of for period in ("day", "week", "month")
             if (number_of := find_numbers(documents.get(period), ("total_cost", "cost", "credits", "tokens", "total"))) is not None}
    if balance is None and not windows and not extra:
        return None
    return {"windows": windows, "credits": {"balance": balance} if balance is not None else None,
            "extra": {"usage": extra, "unofficial": True} if extra else {"unofficial": True}}


def parse_claude(document, now):
    """Anthropic's /api/oauth/usage: five_hour, seven_day, seven_day_opus {utilization 0..100, resets_at}, extra_usage."""
    names = {"five_hour": "5h", "seven_day": "weekly", "seven_day_opus": "weekly-opus", "seven_day_sonnet": "weekly-sonnet"}
    windows = [percent_window(label, part["utilization"], part.get("resets_at"), now)
               for key, label in names.items() if isinstance(part := document.get(key), dict)
               and number(part.get("utilization")) is not None]
    extra = document.get("extra_usage") if isinstance(document.get("extra_usage"), dict) else None
    if not windows and not extra:
        return None
    return {"windows": windows, "extra": {"extra_usage": {k: v for k, v in extra.items()
                                                          if isinstance(v, (int, float, bool, str))}} if extra else None}


def parse_chatgpt(document, now):
    """ChatGPT's wham/usage: every dict that has used_percent is a window (named by limit_window_seconds), plan_type or
    plan, credits {has_credits, unlimited, balance}."""
    windows = []

    def walk(value, label=None, depth=0):
        if depth > 5:
            return
        if isinstance(value, dict):
            if number(value.get("used_percent")) is not None:
                seconds = number(value.get("limit_window_seconds"))
                name = runtime().rate_window_name(round(seconds / 60)) if seconds else \
                    ("5h" if label in ("primary_window", "primary") else "weekly" if label in ("secondary_window", "secondary") else label or "window")
                reset = value.get("reset_at")
                if reset is None and number(value.get("reset_after_seconds")) is not None:
                    reset = number(value["reset_after_seconds"])
                windows.append(percent_window(name, value["used_percent"], reset, now))
            for key, nested in value.items():
                if isinstance(nested, dict):
                    walk(nested, key, depth + 1)
    walk(document)
    credits = document.get("credits") if isinstance(document.get("credits"), dict) else None
    plan = document.get("plan_type") or document.get("plan")
    if not windows and not credits:
        return None
    record = {"windows": windows, "plan": str(plan)[:40] if isinstance(plan, (str, int)) else None}
    if credits:
        record["credits"] = {k: v for k, v in (("has", credits.get("has_credits")), ("unlimited", credits.get("unlimited")),
                                               ("balance", number(credits.get("balance")))) if v is not None}
    return record


def month_start(now):
    import datetime
    moment = datetime.datetime.fromtimestamp(now, datetime.timezone.utc)
    return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def parse_anthropic_cost(document, now):
    """Anthropic's cost report: the sum of every result's amount (a decimal string in cents) as the month's USD."""
    total, found = 0.0, False
    for bucket in document.get("data") or []:
        for result in (bucket.get("results") if isinstance(bucket, dict) else None) or []:
            amount = number(result.get("amount")) if isinstance(result, dict) else None
            if amount is not None:
                total, found = total + amount / 100.0, True
    return {"windows": [], "credits": {"spend_month_usd": round(total, 2)}} if found or document.get("data") == [] else None


def parse_openai_cost(document, now):
    """OpenAI's costs: the sum of every result's amount.value (USD) as the month's spend."""
    total, found = 0.0, False
    for bucket in document.get("data") or []:
        for result in (bucket.get("results") if isinstance(bucket, dict) else None) or []:
            amount = number((result.get("amount") or {}).get("value")) if isinstance(result, dict) and \
                isinstance(result.get("amount"), dict) else None
            if amount is not None:
                total, found = total + amount, True
    return {"windows": [], "credits": {"spend_month_usd": round(total, 2)}} if found or document.get("data") == [] else None


class Job:
    """One active poll: an account, what to ask (FETCH(http, now) -> record fields, PollError when it does not work) and
    what is said of it. ID keeps its schedule in the store, shared by every run."""

    def __init__(self, ident, provider, kind, alias, fetch, unofficial=False, source="poll", note=None):
        self.id, self.provider, self.kind, self.alias = ident, provider, kind, alias
        self.fetch, self.unofficial, self.source, self.note = fetch, unofficial, source, note

    def run(self, http, now):
        """The limits record of this poll (the fields of the proxy's, with alias and provider)."""
        found = self.fetch(http, now)
        if found is None:
            raise PollError("the answer holds no limits")
        found = {k: v for k, v in found.items() if v is not None}
        reached = found.get("reached") or [w["name"] for w in found.get("windows") or []
                                           if (w.get("used_pct") or 0) >= 100]
        if found.get("alias"):  # (a plan login's account, as its answer named it: the proxy's record of it too)
            self.alias = found["alias"]
        return {"provider": self.provider, "kind": self.kind, "alias": self.alias, "windows": found.get("windows") or [],
                "status": "reached" if reached else "ok", **({"reached": reached} if reached else {}),
                **{k: v for k, v in found.items() if k in ("plan", "credits", "extra")}, "seen_at": round(now, 3)}


def bearer(token, **more):
    """The headers of a request made with TOKEN; PollError when there is none (a server without a key: nothing to ask with)."""
    if not isinstance(token, str) or not token.strip():
        raise PollError("there is no key to ask with")
    return {"Authorization": f"Bearer {token}", **more}


def llm_job(provider, name, key):
    """The Job of the LLM server NAME at PROVIDER (openrouter, opencode, deepseek, melious), asked with KEY() (the
    server's key, read when the poll runs), or None for a provider that has no limits to ask."""
    ident = f"{provider}/{name}"
    if provider == "openrouter":
        return Job(ident, provider, "key", name, lambda http, now: parse_openrouter(
            get_json(http, OPENROUTER_URL, bearer(key()), now), now))
    if provider == "opencode":
        return Job(ident, provider, "key", name, lambda http, now: parse_opencode(
            get_json(http, OPENCODE_URL, bearer(key()), now), now))
    if provider == "deepseek":
        return Job(ident, provider, "key", name, lambda http, now: parse_deepseek(
            get_json(http, DEEPSEEK_URL, bearer(key()), now), now))
    if provider == "melious":
        def fetch(http, now):
            documents, failure = {}, None
            for label, url in zip(("balance", "estimate", "day", "week", "month"), MELIOUS_URLS):
                try:
                    documents[label] = get_json(http, url, bearer(key()), now)
                except PollError as exc:
                    failure = failure or exc
                    if exc.status == 429:
                        raise
            found = parse_melious(documents, now) if documents else None
            if found is None and failure is not None:
                raise failure
            return found
        return Job(ident, provider, "key", name, fetch, unofficial=True)
    return None


def subscription_job(agent, token):
    """The Job of a plan login: AGENT claude (anthropic.com/api/oauth/usage) or codex (the ChatGPT plan), asked with
    TOKEN() -> (access token, account id or None) of sandbox-ai's own login store."""
    def claude(http, now):
        said = {}

        def kept(url, headers):  # (the answer's headers name the account: anthropic-organization-id)
            status, got, body = http(url, headers)
            said.update(got or {})
            return status, got, body
        found = parse_claude(get_json(kept, CLAUDE_USAGE_URL, bearer(token()[0], **{"anthropic-beta": "oauth-2025-04-20"}),
                                      now), now)
        if found is not None:  # (the alias the proxy gives the same login's answers: one account, not two)
            found["alias"] = runtime().limits_login_alias(runtime().limits_account(None, list(said.items())))
        return found
    if agent == "claude":
        return Job("anthropic/login", "anthropic", "subscription", "login", claude, unofficial=True)

    def chatgpt(http, now):
        access, account = token()
        found = parse_chatgpt(get_json(http, CHATGPT_USAGE_URL, bearer(access, **(
            {"ChatGPT-Account-Id": account} if account else {})), now), now)
        if found is not None:
            found["alias"] = runtime().limits_login_alias(account)
        return found
    return Job("openai/login", "openai", "subscription", "login", chatgpt, unofficial=True)


def admin_job(provider, key):
    """The Job of the month's spend of an organization, asked with an admin KEY() (a secret of sandbox-ai)."""
    def anthropic(http, now):
        start = month_start(now).strftime("%Y-%m-%dT%H:%M:%SZ")
        return parse_anthropic_cost(get_json(http, f"{ANTHROPIC_COST_URL}?starting_at={start}&limit=31",
                                             {"x-api-key": key(), "anthropic-version": "2023-06-01"}, now), now)

    def openai(http, now):
        return parse_openai_cost(get_json(http, f"{OPENAI_COST_URL}?start_time={int(month_start(now).timestamp())}"
                                                "&limit=31", bearer(key()), now), now)
    return Job(f"{provider}/admin", provider, "api", "organization", anthropic if provider == "anthropic" else openai)


def login_token(agent, base=None):
    """(access token, account id or None) of sandbox-ai's own login for AGENT (claude or codex: sandbox-ai login), read
    from its store only - never an agent's own files. ValueError says why there is none (no login kept, expired)."""
    base = Path(base) if base else Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / \
        "sandbox-ai" / "auth"
    target = base / agent / (".claude/.credentials.json" if agent == "claude" else ".codex/auth.json")
    try:
        document = json.loads(module("configio").read_config_bytes(target))
    except (OSError, ValueError, RecursionError, AttributeError):
        raise ValueError(f"sandbox-ai holds no {agent} login (sandbox-ai login {agent}): the agent uses the login of "
                         "the host, which sandbox-ai does not read - only the answers' headers say its limits") from None
    if agent == "claude":
        oauth = document.get("claudeAiOauth") if isinstance(document, dict) else None
        if not isinstance(oauth, dict) or not isinstance(oauth.get("accessToken"), str) or not oauth["accessToken"]:
            raise ValueError("the stored claude login has no access token")
        if isinstance(oauth.get("expiresAt"), (int, float)) and oauth["expiresAt"] / 1000 <= time.time():
            raise ValueError("the stored claude access token has expired (the next run of Claude refreshes it)")
        return oauth["accessToken"], None
    tokens = document.get("tokens") if isinstance(document, dict) else None
    if not isinstance(tokens, dict) or not isinstance(tokens.get("access_token"), str) or not tokens["access_token"]:
        raise ValueError("the stored codex login is no ChatGPT login (an API key has no plan limits)")
    return tokens["access_token"], tokens.get("account_id") if isinstance(tokens.get("account_id"), str) else None


def poll_provider(endpoint):
    """The provider (openrouter, opencode, deepseek, melious) of the LLM server ENDPOINT (its "parsed" host), else None."""
    host = str((endpoint.get("parsed") or {}).get("host") or "").lower()
    for name, provider in POLL_HOSTS.items():
        if host == name or host.endswith("." + name):
            return provider
    return None


def jobs_for(config, endpoints=(), key_of=None, agents=(), secret=None, token_base=None):
    """The Jobs the usage_limits CONFIG (settings()) allows for what a run uses: the LLM servers ENDPOINTS (records of
    llm.py) named in "poll" (KEY_OF(endpoint) -> the key), the plan logins of AGENTS (claude, codex) that have their
    switch, the admin keys whose switch is on and whose secret SECRET(name) holds. A job that cannot ask (no login, no
    key) is left out - jobs_problems() says why."""
    jobs = []
    for endpoint in endpoints:
        provider = poll_provider(endpoint)
        if provider and endpoint.get("name") in config.get("poll", []):
            job = llm_job(provider, endpoint["name"], lambda e=endpoint: key_of(e))
            if job:
                jobs.append(job)
    for agent in agents:
        if agent in ("claude", "codex") and config.get("subscription", {}).get(agent):
            jobs.append(subscription_job(agent, lambda a=agent: login_token(a, token_base)))
    for provider, name, agent in (("anthropic", "ANTHROPIC_ADMIN_KEY", "claude"), ("openai", "OPENAI_ADMIN_KEY", "codex")):
        if config.get("admin", {}).get(provider) and secret is not None and agent in agents:  # (what the run uses)
            jobs.append(admin_job(provider, lambda n=name: needed(secret, n)))
    return jobs


def needed(secret, name):
    """The value of the secret NAME (SECRET(name)), PollError saying how to keep it when there is none."""
    value = secret(name)
    if not value:
        raise PollError(f"no secret {name} (sandbox-ai secrets set {name})")
    return value


def claim(path, ident, interval, now, force=False):
    """Whether this process polls JOB now: its next time (shared by every run, in the store) has come. The claim is made
    before the request: the other runs wait out INTERVAL seconds."""
    with updating(path) as store:
        state = store["polls"].setdefault(ident, {})
        if not force and now < float(state.get("next") or 0):
            return False
        state["next"] = round(now + interval, 3)
        return True


def settle(path, job, interval, now, record=None, error=None, warn=80):
    """The result of a poll into the store: the record merged (its events returned), or the error and the back-off."""
    with updating(path) as store:
        state = store["polls"].setdefault(job.id, {})
        probe = {"at": round(now, 3), "ok": error is None, "source": job.id, "unofficial": job.unofficial}
        if error is None:
            state.update(next=round(now + interval, 3), fail=0, error=None)
            found = merge(store, record, now, warn, source=job.source)
            store["accounts"][account_key(record)].setdefault("probes", {})[job.id] = probe
            return found
        fail = int(state.get("fail") or 0) + 1
        wait = error.retry_after if isinstance(getattr(error, "retry_after", None), (int, float)) else interval * 2 ** fail
        state.update(next=round(now + min(BACKOFF_MAX, max(wait, 1)), 3), fail=fail, error=str(error)[:200], at=round(now, 3))
        key = f"{job.provider}/{job.kind}/{job.alias}"
        account = store["accounts"].setdefault(key, {"provider": job.provider, "kind": job.kind, "alias": job.alias,
                                                     "windows": []})
        account.setdefault("probes", {})[job.id] = {**probe, "error": str(error)[:200]}
        return []


class Poller:
    """In the launcher while a run goes: JOBS asked every INTERVAL seconds (one request per job for all runs: claim), their
    records into the store, the events told (REPORT(events)). A refusal or an error backs a job off (settle): Retry-After
    when the provider said, else the interval doubled each time, at most BACKOFF_MAX. Never raises into the run."""

    def __init__(self, jobs, interval, report, store_path=None, warn=80, http=None, clock=time.time):
        self.jobs, self.interval, self.report = list(jobs), max(60, int(interval)), report
        self.store_path, self.warn, self.http, self.clock = store_path, warn, http or http_get, clock
        self.stop_event, self.thread = threading.Event(), None

    def poll(self, job, force=False):
        """One job once (when its time has come, or FORCE): the events made, None when it was not its time."""
        now = self.clock()
        if not claim(self.store_path, job.id, self.interval, now, force):
            return None
        try:
            record = job.run(self.http, now)
        except PollError as exc:
            settle(self.store_path, job, self.interval, now, error=exc)
            return []
        except ValueError as exc:  # (no key, no login: its words)
            settle(self.store_path, job, self.interval, now, error=PollError(str(exc)))
            return []
        except Exception as exc:  # noqa: BLE001 - a provider's answer of an unexpected shape never takes the run down
            settle(self.store_path, job, self.interval, now, error=PollError(f"unreadable answer ({type(exc).__name__})"))
            return []
        found = settle(self.store_path, job, self.interval, now, record=record, warn=self.warn)
        if found:
            self.report(found)
        return found

    def step(self):
        for job in self.jobs:
            with contextlib.suppress(Exception):
                self.poll(job)

    def serve(self):
        self.step()
        while not self.stop_event.wait(POLL_TICK):
            self.step()

    def start(self):
        if self.jobs:
            self.thread = threading.Thread(target=self.serve, daemon=True, name="sandbox-ai-limits-poll")
            self.thread.start()
        return self

    def stop(self):
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(5)


# -- the usage model: one bar per account and window --------------------------------------------------------------------
# What the apps and `llm limits` draw (the desktop app's Usage limits section and header indicator, the text bars below).
# Pure functions of an account (the store's, or `llm limits --json`'s "accounts"), a time and the warn share.

BAR_WIDTH = 12               # characters of a text bar
STALE_SECONDS = 3600         # a reading older than this is marked old (passive readings come with the answers of a run)
WINDOW_ORDER = ("5h", "rolling", "daily", "weekly", "weekly-opus", "weekly-sonnet", "monthly", "total")


def finite(value):
    """VALUE as a number, else None (a bool, nan and the absurd are none)."""
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and \
        abs(value) < 1e15 else None


def json_safe(value, depth=6):
    """VALUE with every number that is not finite (NaN, Infinity: no JSON, a browser's JSON.parse refuses them) as None,
    in the dicts and lists it holds (DEPTH levels; deeper is None)."""
    if isinstance(value, float):
        return value if value == value and abs(value) != float("inf") else None
    if isinstance(value, dict):
        return {k: json_safe(v, depth - 1) for k, v in value.items()} if depth > 0 else None
    if isinstance(value, (list, tuple)):
        return [json_safe(v, depth - 1) for v in value] if depth > 0 else None
    return value


def duration_text(seconds):
    """SECONDS as "2 h 10 min", "3 d 4 h", "45 min", "under 1 min" (the two largest units that are not zero)."""
    seconds = max(0, int(seconds))
    if seconds < 60:
        return "under 1 min"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} min"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours} h" + (f" {minutes} min" if minutes else "")
    days, hours = divmod(hours, 24)
    return f"{days} d" + (f" {hours} h" if hours else "")


def bar_text(percent, width=BAR_WIDTH):
    """"[########----]" for PERCENT used (0..100; more or less is cut; None: a bar of dots, no share known)."""
    if finite(percent) is None:
        return "[" + "." * width + "]"
    filled = round(max(0.0, min(100.0, percent)) * width / 100)
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def shown_pct(used, show="left"):
    """The number a view shows of a window USED percent: what is left (100 less it, never less than 0) or, SHOW "used",
    the share used as it is (more than 100 past the limit); None without a finite number."""
    used = finite(used)
    if used is None:
        return None
    return used if show == "used" else max(0.0, 100.0 - used)


def left_whole(used):
    """What is left of a window USED percent as the whole number every view shows: 100 less it, rounded half up (as
    JavaScript's Math.round does: the web interface says the same), never less than 0; None without a finite number."""
    used = finite(used)
    return None if used is None else max(0, math.floor(100.0 - max(0.0, used) + 0.5))


def shown_whole(used, show="left"):
    """The whole number a view says of a window USED percent: what is left (left_whole) or, SHOW "used", its complement
    (never a second rounding of the share: the two always add up to 100; past the limit the share rounded)."""
    left = left_whole(used)
    if left is None:
        return None
    return math.floor(used + 0.5) if show == "used" and used > 100 else 100 - left if show == "used" else left


def window_level(state, share):
    """The colour of a window by what is left of it, as the whole number shown (left_whole of SHARE, the share used cut to
    0..100): "ok" (green), "warn" (orange, LEFT_WARN % or less left), "bad" (red, LEFT_BAD % or less, or the limit
    reached), "muted" (it has reset, or no share is known). The colour always matches the number: "5 % left" is red,
    "30 % left" orange. Not the warn share of the setting: that one says when you are told."""
    if state in ("reset", "unknown") or share is None:
        return "muted"
    left = left_whole(share)
    if state == "full" or left <= LEFT_BAD:
        return "bad"
    return "warn" if left <= LEFT_WARN else "ok"


def window_state(window, now, warn=80):
    """"reset" (its reset time has passed: what was read is not true any more), "full" (100 % or more), "warn" (WARN % or
    more), "ok", or "unknown" (no share is known)."""
    if expired(window, now):
        return "reset"
    percent = finite(window.get("used_pct"))
    if percent is None:
        return "unknown"
    return "full" if percent >= 100 else "warn" if percent >= warn else "ok"


def window_row(window, seen_at, now, warn=80):
    """One window as the apps draw it: label, share used, state, what is left, when it resets, how old the reading is."""
    percent, resets = finite(window.get("used_pct")), finite(window.get("resets_at"))
    limit, remaining = finite(window.get("limit")), finite(window.get("remaining"))
    if percent is None and limit and limit > 0 and remaining is not None:  # (a window a poll gave as limit and rest)
        percent = max(0.0, (limit - remaining) * 100.0 / limit)
    window = {**window, "used_pct": percent}
    seen = finite(window.get("seen_at")) or finite(seen_at)
    age = None if seen is None else max(0, now - seen)
    window = {**window, "name": str(window.get("name")),  # (a server names them: text, and nothing a terminal acts on)
              "scope": None if window.get("scope") is None else str(window["scope"])}
    share = None if percent is None else max(0.0, min(100.0, percent))
    state = window_state(window, now, warn)
    return {"key": printable(window_key(window)), "name": printable(window["name"]),
            "label": printable(window_label(window)),
            "bucket": window.get("bucket"), "scope": None if window["scope"] is None else printable(window["scope"]),
            "used_pct": percent, "share": share, "left_pct": None if share is None else 100.0 - share,
            "state": state, "level": window_level(state, share), "limit": limit, "remaining": remaining,
            "resets_at": resets,
            "resets_in": None if resets is None else resets - now, "seen_at": seen, "age": age,
            "stale": age is not None and age > STALE_SECONDS}


def window_rank(row):
    name = row["name"]
    return (WINDOW_ORDER.index(name) if name in WINDOW_ORDER else len(WINDOW_ORDER), row["label"])


def usage_model(account, now=None, warn=80, show="left"):
    """ACCOUNT (an entry of the store or of `llm limits --json`'s accounts) as what a bar view draws: {"key", "label",
    "short", "plan", "seen_at", "age", "stale", "bars", "others", "buckets", "rest", "credits", "reached"} - "bars" the
    windows that reset with a share used (5h, weekly, daily, monthly ...), "others" those with only what is left,
    "buckets" the per-minute buckets (they refill: a smaller secondary line), "rest" what is none of these (a bucket
    this version does not know, a window without a number: a line of its own, as every window was before 0.2.82), each
    a window_row(); "show" SHOW, what the views say of a window (the usage_limits setting: "left" or "used"). Numbers
    that are not finite are None, so the model is JSON."""
    now = time.time() if now is None else now
    seen = finite(account.get("seen_at"))
    rows = [window_row(w, seen, now, warn) for w in (account.get("windows") or [])[:ACCOUNT_WINDOWS_MAX]
            if isinstance(w, dict) and w.get("name") is not None]
    credits = json_safe(account["credits"]) if isinstance(account.get("credits"), dict) else None
    age = None if seen is None else max(0, now - seen)
    return {"key": account.get("key") or account_key(account), "provider": account.get("provider"),
            "kind": account.get("kind"), "alias": account.get("alias"),
            "label": account_label(account.get("provider"), account.get("kind"), account.get("alias")),
            "plan": printable(account["plan"]) if account.get("plan") else None, "seen_at": seen, "age": age,
            "stale": age is not None and age > STALE_SECONDS,
            "bars": sorted([r for r in rows if r["bucket"] == "window" and r["used_pct"] is not None], key=window_rank),
            "others": sorted([r for r in rows if r["bucket"] == "window" and r["used_pct"] is None
                              and r["remaining"] is not None], key=window_rank),
            "buckets": sorted([r for r in rows if r["bucket"] == "minute"], key=window_rank),
            "rest": sorted([r for r in rows if r["bucket"] not in ("window", "minute") or (
                r["bucket"] == "window" and r["used_pct"] is None and r["remaining"] is None)], key=window_rank),
            "credits": credits, "reached": json_safe(account.get("reached")) if account.get("status") == "reached" else None,
            "show": show if show in SHOW_CHOICES else "left"}


def usage_models(accounts, now=None, warn=80, show="left"):
    """usage_model() of each of ACCOUNTS (a list of dicts; what is none is left out), those with the most used window first."""
    now = time.time() if now is None else now
    models = [usage_model(a, now, warn, show) for a in accounts if isinstance(a, dict)]
    return sorted(models, key=lambda m: (-max([r["share"] for r in m["bars"] if r["state"] != "reset"], default=-1),
                                         m["label"]))


def most_used(models):
    """(model, row) of the window with the highest share used among MODELS (usage_models), a window that has reset
    never; None when there is none."""
    best = None
    for model in models:
        for row in model["bars"]:
            if row["state"] == "reset":
                continue
            key = (row["share"], -(row["resets_at"] if row["resets_at"] is not None else 1e18))
            if best is None or key > best[0]:
                best = (key, model, row)
    return None if best is None else (best[1], best[2])


def resets_text(row, now):
    """When a window resets, as the command says it: "resets in 2 h 10 min (Thu 14:20)", "reset (14:20)"."""
    if row["resets_at"] is None:
        return "reset time unknown"
    if row["state"] == "reset":
        return f"reset ({clock_text(row['resets_at'], now)})"
    return f"resets in {duration_text(row['resets_in'])} ({clock_text(row['resets_at'], now)})"


def left_text(row, scope_word=True):
    """What a window has left as its source gives it: "7,500 of 10,000 requests left", "USD 3.5 left", else ""
    (SCOPE_WORD false: without the word of what is counted - a label that says it already)."""
    scope = row.get("scope")
    unit = "USD " if scope == "usd" else ""
    word = "" if scope in (None, "usd") or not scope_word else " " + str(scope).replace("_", " ")
    left = None if row["remaining"] is None else max(0, row["remaining"])  # (past the limit: none, never less)
    if left is not None and row["limit"] is not None:
        return f"{unit}{number_text(left)} of {unit}{number_text(row['limit'])}{word} left"
    if left is not None:
        return f"{unit}{number_text(left)}{word} left"
    return ""


def usage_lines(model, now=None, show=None):
    """The text bars of one usage_model(): "[####--------]  37 % left  5h  resets in 2 h 10 min (14:20)" (SHOW "used":
    "[########----]  63 % used  5h ..."), the windows without a share and the per-minute buckets after them (what is
    left only). SHOW None: the model's own "show", else "left"; a value that is none of SHOW_CHOICES is "left"."""
    now = time.time() if now is None else now
    show = show if show is not None else model.get("show")
    show = show if show in SHOW_CHOICES else "left"
    flags = {"warn": "warn", "full": "reached", "reset": "has reset"}
    lines = []
    for row in model["bars"]:
        gone = row["state"] == "reset"
        number = shown_pct(row["used_pct"], show)
        parts = [bar_text(None if gone else number), "--" if gone else f"{shown_whole(row['used_pct'], show)} % {show}",
                 row["label"]]
        if left_text(row):
            parts.append(left_text(row))
        parts.append(resets_text(row, now))
        if row["state"] in flags and row["state"] != "reset":
            parts.append(f"({flags[row['state']]})")
        if row["stale"]:
            parts.append(f"(old: {age_text(row['seen_at'], now)})")
        lines.append("  " + "  ".join(parts))
    for row in model["others"]:
        lines.append(f"  {row['label']}: {left_text(row)}" + (f", {resets_text(row, now)}" if row["resets_at"] else ""))
    for row in model.get("rest") or []:
        known = f"{shown_whole(row['used_pct'], show)} % {show}" if row["used_pct"] is not None else left_text(row)
        lines.append(f"  {row['label']}: {known or 'no figures'}"
                     + (f", {resets_text(row, now)}" if row["resets_at"] else ""))
    for row in model["buckets"]:
        left = left_text(row, False) or (f"{shown_whole(row['used_pct'], show)} % {show}" if row["used_pct"] is not None else "")
        lines.append(f"  per minute: {row['label']} {left}".rstrip() + (f" ({resets_text(row, now)})"
                                                                         if row["resets_at"] and row["state"] != "reset" else ""))
    return lines


# -- reading ------------------------------------------------------------------------------------------------------------

def accounts(store=None, name=None, now=None, strict=False, show=None):
    """The accounts of STORE as a list of dicts (sorted), with "key", "label" and "line" (what is left or used: SHOW,
    else the usage_limits setting); NAME keeps those whose alias or provider is NAME (STRICT: whose alias - the LLM
    server's name - is)."""
    show = show if show in SHOW_CHOICES else load_defaults_settings()["show"]
    store = store if store is not None else load()
    now = time.time() if now is None else now
    found = []
    for key, account in sorted(store["accounts"].items()):
        if not isinstance(account, dict):
            continue
        if name and name != account.get("alias") and (strict or name not in (
                account.get("provider"), str(account.get("provider"))[4:])):
            continue
        found.append({**account, "key": key, "label": account_label(account.get("provider"), account.get("kind"),
                                                                    account.get("alias")),
                      "line": windows_text(account, now, show=show), "show": show, "age": age_text(account["seen_at"], now)
                      if account.get("seen_at") else None})
    return found


def for_endpoint(name, store=None, now=None, show=None):
    """The accounts of the LLM server NAME (its alias in the proxy's records), for `llm status` and the apps; [] without."""
    return accounts(store, name, now, strict=True, show=show)


def account_lines(account, now=None, warn=80, show="left"):
    """The lines that show one account (llm limits, llm status)."""
    now = time.time() if now is None else now
    lines = [f"{account['label']}: {account.get('line') or 'no limits seen'}"
             + (f" (seen {account['age']})" if account.get("age") else "")]
    lines += usage_lines(usage_model(account, now, warn), now, show)
    credits = account.get("credits")
    if isinstance(credits, dict) and credits:
        lines.append("  credits: " + ", ".join(f"{k} {v}" for k, v in sorted(credits.items())))
    if account.get("plan"):
        lines.append(f"  plan: {printable(account['plan'])}")
    for ident, probe in sorted((account.get("probes") or {}).items()):
        lines.append(f"  active probe {ident}: " + (f"ok, {age_text(probe['at'], now)}" if probe.get("ok") else
                     f"failed ({printable(probe.get('error') or '?')}), {age_text(probe['at'], now)}")
                     + (" (unofficial endpoint)" if probe.get("unofficial") else ""))
    if account.get("reached"):
        lines.append(f"  last refusal: {', '.join(account['reached'])} reached"
                     + (f", resets {clock_text(account['resets_at'], now)}" if account.get("resets_at") else ""))
    return lines


def show(args, out=print, store=None, now=None):
    """sandbox-ai llm limits [NAME] [--json]: 0, or 1 without a limit seen."""
    settings = load_defaults_settings()
    found = accounts(store, getattr(args, "name", None), now, show=settings["show"])
    if getattr(args, "json", False):
        # ("models": the usage model of each account at the configured warn share, what the apps draw - the web
        # interface has no Python: it draws these as they are; "now": the time they are as of)
        clock = time.time() if now is None else now
        out(json.dumps(json_safe({"accounts": found, "settings": settings, "polls": (store or load())["polls"],
                                  "models": usage_models(found, clock, settings["warn"], settings["show"]), "now": clock}), indent=2,
                       allow_nan=False))
        return 0 if found else 1
    if not found:
        module("textout").prose("no limits seen yet: they come with the answers of the model APIs a run uses "
                                f"(usage_limits passive: {'on' if load_defaults_settings()['passive'] else 'off'}); "
                                "sandbox-ai llm limits NAME --poll asks a provider you allowed", out=out)
        return 1
    for account in found:
        for line in account_lines(account, now, settings["warn"], settings["show"]):
            out(printable(line))
    return 0


def parser(prog="sandbox-ai llm limits"):
    found = argparse.ArgumentParser(prog=prog, description=__doc__.split("\n\n")[0])
    found.add_argument("name", nargs="?", help="an LLM server's name or a provider (anthropic, openai ...)")
    found.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    found.add_argument("-p", "--poll", action="store_true", help="ask the providers you allowed (usage_limits) now")
    return found


def main(argv=None, out=print):
    args = parser().parse_args(argv)
    return show(args, out)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
