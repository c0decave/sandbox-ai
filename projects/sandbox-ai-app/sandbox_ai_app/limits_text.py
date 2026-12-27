"""The limits an account or an API key has left (sandbox-ai llm limits; limits.py), in the app's words: the line of a
connection record's "limits" (the Connections page's column Limit / left), of an LLM server's accounts (`llm status
--json`'s "limits"), the labels of an account. No Qt.

The numbers are the proxy's (rate_limit_record: windows that reset - 5h, weekly, monthly - with the share used, and
per-minute buckets with what is left); the words and the times are the app's language's (l10n). English, the line is
the one of limits.windows_text (a test keeps them alike).
"""
from __future__ import annotations

import time

from . import l10n
from .i18n import N_, tr

# The fixed words of a line: each one a text of its own (a word with its context)
WORDS = {"used": N_("limit|used"), "resets": N_("limit|resets"), "left": N_("limit|left"), "reset": N_("limit|reset"),
         "balance": N_("limit|balance"), "weekly": N_("limit|weekly"), "monthly": N_("limit|monthly"),
         "daily": N_("limit|daily"), "rolling": N_("limit|rolling"), "total": N_("limit|total"),
         "requests": N_("limit|requests"), "tokens": N_("limit|tokens"), "input tokens": N_("limit|input tokens"),
         "output tokens": N_("limit|output tokens"), "subscription": N_("limit|subscription"),
         "per minute": N_("limit|per minute"), "weekly-opus": N_("limit|weekly-opus"),
         "weekly-sonnet": N_("limit|weekly-sonnet"), "reached": N_("limit|reached"),
         "spend limit": N_("limit|spend limit"), "rate limit": N_("limit|rate limit")}
PROVIDERS = {"anthropic": "Anthropic", "openai": "OpenAI", "openrouter": "OpenRouter", "mistral": "Mistral",
             "melious": "Melious", "opencode": "OpenCode Go", "deepseek": "DeepSeek", "groq": "Groq", "xai": "xAI",
             "google": "Google"}
KINDS = {"api": N_("limit|API key"), "subscription": N_("limit|plan login"), "key": N_("limit|key")}
PLANS = {"anthropic": "Claude", "openai": "ChatGPT"}  # (whose plan a plan login is: limits.PLAN_LABELS)
POLL_HOSTS = ("openrouter.ai", "opencode.ai", "api.deepseek.com", "api.melious.ai")  # (limits.POLL_HOSTS)
LIMIT_HOSTS = (*POLL_HOSTS, "api.anthropic.com", "api.openai.com", "chatgpt.com", "api.mistral.ai", "api.groq.com",
               "api.x.ai")  # (the hosts whose answers carry limits: runtime.LIMIT_HOSTS)
LIMIT = 24  # windows of one account that are shown


NO_COLOUR = {"unknown", "reset"}  # (the states of a window that has no colour of its own)
LEFT_WARN, LEFT_BAD = 30, 5  # the colour by what is left: orange at 30 % or less, red at 5 % or less (limits.LEFT_WARN, LEFT_BAD)


def whole(used, show="left"):
    """The whole number a view says of a window USED percent (limits.shown_whole): what is left - 100 less it, rounded
    half up, never less than 0 - or, SHOW "used", its complement (the two add up to 100; past the limit the share
    rounded). None without a number."""
    used = number(used)
    if used is None:
        return None
    left = max(0, int((100.0 - max(0.0, used) + 0.5) // 1))
    return int((used + 0.5) // 1) if show == "used" and used > 100 else 100 - left if show == "used" else left


def level(state, used):
    """The colour of a window (limits.window_level): "muted" after its reset or without a share, "bad" when the limit is
    reached or LEFT_BAD % or less is left, "warn" at LEFT_WARN % or less, else "ok" - decided on the whole number shown."""
    used = number(used)
    if state in NO_COLOUR or used is None:
        return "muted"
    left = whole(min(100.0, used))
    return "bad" if state == "full" or left <= LEFT_BAD else "warn" if left <= LEFT_WARN else "ok"


def say(word):
    """WORD of a line in the app's language (the word itself without a translation)."""
    return tr(WORDS[word]) if word in WORDS else None


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and \
        abs(value) < 1e15 else None


def amount(value):
    return l10n.number(round(value)) if abs(value) >= 1000 else l10n.decimal(value, 2, trim=True)


def moment(epoch, now):
    """The time EPOCH as time of day, with the day after today and the date after a week (limits.clock_text)."""
    if time.localtime(now)[:3] == time.localtime(epoch)[:3]:  # (the same day)
        return l10n.clock(epoch)
    return l10n.day_time(epoch) if abs(epoch - now) < 6 * 86400 else l10n.date_time(epoch)


def window_label(window):
    if window.get("bucket") == "minute":
        scope = window.get("scope")
        return f"{say(str(scope).replace('_', ' ')) or scope}/min" if scope else tr(WORDS["per minute"])
    scope = window.get("scope")
    name = say(str(window.get("name"))) or str(window.get("name"))
    if scope:
        name += " " + ("USD" if scope == "usd" else say(str(scope)) or str(scope))
    return name


def expired(window, now):
    return window.get("bucket") == "window" and number(window.get("resets_at")) is not None and window["resets_at"] <= now


def line(account, now=None, show="left"):
    """The short line of an account or a record: "5h 46% left, weekly 92% left; resets 14:20" (SHOW, the usage_limits
    setting "show" of the host the account is of: "used" says "5h 54% used, weekly 8% used") - the windows that reset
    first, the per-minute buckets with what is left after them, a balance, the soonest reset."""
    show = "used" if show == "used" else "left"
    if not isinstance(account, dict):
        return ""
    now = time.time() if now is None else now
    windows = [w for w in account.get("windows") or [] if isinstance(w, dict)][:LIMIT]
    parts, soonest = [], None
    for window in sorted(windows, key=lambda w: (w.get("bucket") != "window", window_label(w))):
        label = window_label(window)
        used, left = number(window.get("used_pct")), number(window.get("remaining"))
        if expired(window, now):
            parts.append(f"{label} {tr(WORDS['reset'])}")
            continue
        if used is not None:  # (the word after each share: a count of a bucket follows it)
            text = f"{label} {l10n.general(whole(used, show))}% {tr(WORDS[show])}"
        elif left is not None:
            text = f"{label} {amount(left)} {tr(WORDS['left'])}"
        else:
            continue
        if window.get("bucket") == "minute" and left is not None:
            text += f" ({amount(left)} {tr(WORDS['left'])})"
        parts.append(text)
        if window.get("bucket") == "window" and number(window.get("resets_at")) is not None:
            soonest = window["resets_at"] if soonest is None else min(soonest, window["resets_at"])
    text = ", ".join(parts)
    credits = account.get("credits")
    if isinstance(credits, dict) and number(credits.get("balance")) is not None:
        currency = str(credits.get("currency") or "")[:8]
        text += ("; " if text else "") + f"{tr(WORDS['balance'])} {amount(credits['balance'])}" + \
            (f" {currency}" if currency else "")
    reached = account.get("reached") if account.get("status") == "reached" and isinstance(account.get("reached"), list) \
        else None  # (a 429: which limit, and when it resets)
    if reached:
        text += ("; " if text else "") + f"{tr(WORDS['reached'])}: " + ", ".join(
            say(str(name)) or str(name) for name in reached[:6])
        if soonest is None and number(account.get("resets_at")) is not None:
            soonest = account["resets_at"]
    if soonest is not None:
        text += f"; {tr(WORDS['resets'])} {moment(soonest, now)}"
    return text


def label(account):
    """The name of an account: "Claude plan login" (a second one with its account's fingerprint: "Claude plan login
    1a2b3c4d"), "OpenRouter key work" (limits.account_label)."""
    provider, kind, alias = (str(account.get(k) or "") for k in ("provider", "kind", "alias"))
    if provider.startswith("llm:"):
        return tr("{name} (LLM server)", name=provider[4:])
    name = (PLANS.get(provider) if kind == "subscription" else None) or PROVIDERS.get(provider) or provider
    which = tr(KINDS[kind]) if kind in KINDS else kind
    return f"{name} {which}" + ("" if alias in ("login", "key", "") else
                                f" {alias[6:] if alias.startswith('login-') else alias}")


def clean(found):
    """The accounts a status says ("limits" of `llm status --json`), checked: [{label, line, seen_at, ...}] of at most a few
    accounts; what is not an account is left out. The line is made here, in the app's language."""
    accounts = []
    for item in found[:8] if isinstance(found, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("windows", []), list):
            continue
        seen = number(item.get("seen_at"))
        accounts.append({"label": label(item), "line": line(item), "seen_at": seen,
                         "probes": {str(k)[:60]: {"at": number(v.get("at")), "ok": bool(v.get("ok")),
                                                  "error": str(v.get("error") or "")[:200],
                                                  "unofficial": bool(v.get("unofficial"))}
                                    for k, v in list((item.get("probes") or {}).items())[:6] if isinstance(v, dict)}
                         if isinstance(item.get("probes"), dict) else {}})
    return accounts


def pollable(endpoint):
    """Whether an LLM server (an entry of `llm list --json`) is one whose limits can be asked: its host is OpenRouter,
    OpenCode Go, DeepSeek or Melious."""
    from urllib.parse import urlsplit
    try:
        host = (urlsplit(str(endpoint.get("url") or "")).hostname or "").lower()
    except ValueError:
        return False
    return any(host == name or host.endswith("." + name) for name in POLL_HOSTS)


def limit_capable(endpoint):
    """Whether an LLM server (an entry of `llm list --json`) is one of a provider that tells its limits - in the answers'
    headers or to a poll: Anthropic, OpenAI, OpenRouter, Mistral, Groq, Melious, OpenCode Go, DeepSeek, xAI (a local
    server has none)."""
    from urllib.parse import urlsplit
    try:
        host = (urlsplit(str(endpoint.get("url") or "")).hostname or "").lower()
    except ValueError:
        return False
    return any(host == name or host.endswith("." + name) for name in LIMIT_HOSTS)
