"""sandbox/limits.py: the store of the limits the proxy read (latest per provider and key, a short history, never the
key), the warnings (80 %, reached, reset, a 429), the active polls (opt-in, shared by the runs, backed off, Retry-After
up to 30 minutes, the subscription logins only from sandbox-ai's own store) and the command. Fake servers only."""
import http.server
import importlib.util
import json
import os
from pathlib import Path
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_runtime_limits_host", "sandbox/runtime.py")
lim = load("sandbox_limits_test", "sandbox/limits.py")
lim._modules["runtime"] = rt
NOW = 1_800_000_000.0


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()


def record(percent, resets=NOW + 3600, name="5h", **more):
    return {"provider": "anthropic", "kind": "subscription", "alias": "login",
            "windows": [{"name": name, "bucket": "window", "used_pct": percent, "resets_at": resets}],
            "status": "reached" if percent >= 100 else "ok", "seen_at": NOW, **more}


# --- the store and its events -----------------------------------------------------------------------------------------

def test_the_latest_per_account_and_a_history_of_at_most_a_point_a_minute():
    store = lim.empty_store()
    lim.merge(store, record(10), NOW)
    lim.merge(store, record(12), NOW + 10)      # (inside the minute: no point)
    lim.merge(store, record(20), NOW + 70)
    [account] = store["accounts"].values()
    assert account["windows"][0]["used_pct"] == 20 and store["accounts"].keys() == {"anthropic/subscription/login"}
    assert [p[1] for p in store["history"]["anthropic/subscription/login"]] == [{"5h": 10}, {"5h": 20}]


def test_the_history_is_bounded():
    store = lim.empty_store()
    for i in range(lim.HISTORY_POINTS + 50):
        lim.merge(store, record(10), NOW + i * 61)
    assert len(store["history"]["anthropic/subscription/login"]) == lim.HISTORY_POINTS


def test_an_account_not_seen_for_thirty_days_is_forgotten_and_the_store_holds_a_bounded_number():
    store = lim.empty_store()
    lim.merge(store, record(10), NOW)
    lim.merge(store, {**record(10), "alias": "old"}, NOW)
    lim.merge(store, {**record(10), "alias": "other"}, NOW + (lim.STALE_DAYS + 1) * 86400)
    assert sorted(a["alias"] for a in store["accounts"].values()) == ["other"]
    assert sorted(store["history"]) == ["anthropic/subscription/other"]
    for number in range(lim.ACCOUNTS_MAX + 40):  # (a server that names a new key in every answer)
        lim.merge(store, {**record(10), "alias": f"k{number}"}, NOW + (lim.STALE_DAYS + 2) * 86400 + number)
    assert len(store["accounts"]) == lim.ACCOUNTS_MAX and len(store["history"]) <= lim.ACCOUNTS_MAX
    assert f"anthropic/subscription/k{lim.ACCOUNTS_MAX + 39}" in store["accounts"]  # (the newest stay)
    assert "anthropic/subscription/k0" not in store["accounts"]
    polled = lim.empty_store()  # (an account only a failed poll made: no answer seen, its probe is its time)
    polled["accounts"]["openrouter/key/work"] = {"provider": "openrouter", "kind": "key", "alias": "work", "windows": [],
                                                 "probes": {"openrouter/work": {"at": NOW, "ok": False, "error": "x"}}}
    lim.merge(polled, record(10), NOW + 3600)
    assert "openrouter/key/work" in polled["accounts"]


def test_the_80_percent_warning_comes_once_then_reached_then_the_reset():
    store, told = lim.empty_store(), []
    for percent, at in ((50, 0), (79, 10), (80, 20), (85, 30), (100, 40), (103, 50), (120, 60), (10, 70), (82, 80)):
        told += [(e["type"], e["window"]) for e in lim.merge(store, record(percent), NOW + at)]
    assert told == [("warn", "5h"), ("reached", "5h"), ("reset", "5h"), ("warn", "5h")]


def test_a_window_reached_at_once_is_told_reached_only_and_names_when_it_resets():
    [ev] = lim.merge(lim.empty_store(), record(100, resets=NOW + 7200), NOW)
    assert ev["type"] == "reached" and "5h" in ev["text"] and "resets" in ev["text"] and "100 %" in ev["text"]
    assert ev["resets_at"] == NOW + 7200


def test_a_threshold_you_set_is_the_one_told():
    store = lim.empty_store()
    assert lim.merge(store, record(60), NOW, warn=90) == []
    assert [e["type"] for e in lim.merge(store, record(91), NOW + 1, warn=90)] == ["warn"]


def test_an_older_record_never_replaces_a_newer_one():
    store = lim.empty_store()
    lim.merge(store, record(50), NOW + 100)
    assert lim.merge(store, record(10), NOW) == []  # (a log read again)
    assert store["accounts"]["anthropic/subscription/login"]["windows"][0]["used_pct"] == 50
    lim.merge(store, record(60), NOW + 101)
    assert store["accounts"]["anthropic/subscription/login"]["windows"][0]["used_pct"] == 60


def test_the_per_minute_buckets_are_told_only_when_a_429_says_so_and_once_a_minute():
    store = lim.empty_store()
    bucket = {"provider": "anthropic", "kind": "api", "alias": "key-1", "seen_at": NOW,
              "windows": [{"name": "minute", "bucket": "minute", "scope": "tokens", "limit": 100, "remaining": 5,
                           "used_pct": 95.0}], "status": "ok"}
    assert lim.merge(store, bucket, NOW) == []  # 95 % of a bucket per minute: nothing to say
    limited = {**bucket, "status": "reached", "reached": ["minute/tokens"], "http": 429, "retry_after": 20.0,
               "resets_at": NOW + 20}
    [ev] = lim.merge(store, limited, NOW + 1)
    assert ev["type"] == "limited" and "429" in ev["text"] and "minute/tokens" in ev["text"] and "resets" in ev["text"]
    assert lim.merge(store, limited, NOW + 2) == []
    assert [e["type"] for e in lim.merge(store, limited, NOW + 70)] == ["limited"]


def test_a_429_without_a_window_still_says_which_limit():
    limited = {"provider": "anthropic", "kind": "api", "alias": "key-1", "windows": [], "status": "reached",
               "reached": ["spend limit"], "http": 429, "seen_at": NOW}
    [ev] = lim.merge(lim.empty_store(), limited, NOW)
    assert "spend limit" in ev["text"] and ev["type"] == "limited"


def test_the_accounts_are_kept_apart_and_never_hold_a_secret():
    store = lim.empty_store()
    lim.merge(store, record(10), NOW)
    lim.merge(store, {**record(20), "kind": "api", "alias": "key-0a1b2c3d", "provider": "openai"}, NOW)
    lim.merge(store, {**record(30), "alias": "work", "provider": "llm:work"}, NOW)
    assert sorted(store["accounts"]) == ["anthropic/subscription/login", "llm:work/subscription/work",
                                         "openai/api/key-0a1b2c3d"]


def test_a_window_past_its_reset_is_shown_as_reset():
    account = {"windows": [{"name": "5h", "bucket": "window", "used_pct": 90.0, "resets_at": NOW - 5}]}
    assert "5h reset" in lim.windows_text(account, NOW)


def test_the_line_names_windows_buckets_credits_and_the_reset(monkeypatch):
    account = {"windows": [{"name": "5h", "bucket": "window", "used_pct": 54.0, "resets_at": NOW + 600},
                           {"name": "weekly", "bucket": "window", "used_pct": 8.0, "resets_at": NOW + 86400 * 3},
                           {"name": "minute", "bucket": "minute", "scope": "tokens", "limit": 40000, "remaining": 30000,
                            "used_pct": 25.0}], "credits": {"balance": 12.5, "currency": "USD"}}
    text = lim.windows_text(account, NOW, show="used")
    assert text.startswith("5h 54% used, weekly 8% used, tokens/min 25% used (30,000 left)") and "balance 12.5 USD" in text
    assert text.endswith(f"resets {lim.clock_text(NOW + 600, NOW)}")
    german = lim.windows_text(account, NOW, {"used": "genutzt", "resets": "zurückgesetzt", "left": "übrig",
                                             "reset": "zurückgesetzt", "balance": "Guthaben"}.get, show="used")
    assert "genutzt" in german and "übrig" in german and "Guthaben" in german


def test_a_refused_request_s_line_says_which_limit_and_when_it_resets():
    refused = {"windows": [], "status": "reached", "reached": ["minute/tokens", "spend limit"], "resets_at": NOW + 120}
    assert lim.windows_text(refused, NOW) == f"reached: minute/tokens, spend limit; resets {lim.clock_text(NOW + 120, NOW)}"
    german = lim.windows_text(refused, NOW, {"reached": "erreicht", "spend limit": "Ausgabenlimit", "resets": "Reset"}.get)
    assert german.startswith("erreicht: minute/tokens, Ausgabenlimit; Reset ")
    ok = {"windows": [{"name": "5h", "bucket": "window", "used_pct": 10.0, "resets_at": NOW + 60}], "status": "ok",
          "reached": ["5h"]}
    assert "reached" not in lim.windows_text(ok, NOW)  # (what was reached once, not now: the status says)


def test_the_clock_names_the_day_after_today():
    assert lim.clock_text(NOW + 60, NOW) == time.strftime("%H:%M", time.localtime(NOW + 60))
    assert "-" in lim.clock_text(NOW + 30 * 86400, NOW) and lim.clock_text(NOW + 2 * 86400, NOW)[:3].isalpha()


def test_age_text():
    assert lim.age_text(NOW - 5, NOW) == "just now" and lim.age_text(NOW - 600, NOW) == "10 min ago"
    assert lim.age_text(NOW - 7200, NOW) == "2 h ago" and lim.age_text(NOW - 86400 * 4, NOW) == "4 days ago"


def test_the_store_is_written_private_and_read_back_and_a_damaged_one_is_empty(tmp_path):
    path = tmp_path / "state" / "limits.json"
    with lim.updating(path) as store:
        lim.merge(store, record(10), NOW)
    assert oct(path.stat().st_mode & 0o777) == "0o600" and "anthropic/subscription/login" in lim.load(path)["accounts"]
    path.write_text("{not json")
    assert lim.load(path) == lim.empty_store()
    path.write_text(json.dumps({"version": 9, "accounts": {}}))
    assert lim.load(path) == lim.empty_store()
    assert lim.load(tmp_path / "missing.json") == lim.empty_store()


def test_two_writers_never_lose_each_other(tmp_path):
    path = tmp_path / "limits.json"
    errors = []

    def writer(alias):
        try:
            for i in range(15):
                with lim.updating(path) as store:
                    lim.merge(store, {**record(10), "alias": f"{alias}"}, NOW + i)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    threads = [threading.Thread(target=writer, args=(f"k{n}",)) for n in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and len(lim.load(path)["accounts"]) == 4


# --- the settings -----------------------------------------------------------------------------------------------------

def test_the_settings_defaults_and_their_checks():
    found = lim.settings(None)
    assert found["passive"] is True and found["warn"] == 80 and found["interval"] == 10 and found["poll"] == []
    assert found["subscription"] == {"claude": False, "codex": False} and found["admin"] == {"anthropic": False,
                                                                                            "openai": False}
    assert lim.settings({"warn": 90, "subscription": {"claude": True}})["subscription"] == {"claude": True,
                                                                                            "codex": False}
    for bad in ({"warn": 0}, {"warn": 101}, {"warn": "80"}, {"interval": 0}, {"passive": "yes"}, {"poll": "openrouter"},
                {"poll": [1]}, {"subscription": {"gemini": True}}, {"admin": {"openai": 1}}, {"unknown": 1}, [1]):
        with pytest.raises(ValueError, match="usage_limits"):
            lim.check_setting(bad)
    assert lim.settings({"warn": 0}) == lim.settings(None)  # (a damaged one counts as the built-in values)


def test_the_settings_are_read_from_the_defaults_file(tmp_path):
    path = tmp_path / "cfg" / "sandbox-ai" / "defaults.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"version": 1, "usage_limits": {"warn": 70, "poll": ["or"]}}))
    assert lim.load_defaults_settings()["warn"] == 70 and lim.load_defaults_settings()["poll"] == ["or"]
    path.write_text("{")
    assert lim.load_defaults_settings() == lim.settings(None)


# --- the polls --------------------------------------------------------------------------------------------------------

class Fake:
    """http(url, headers) of a fake provider: ANSWERS {url: (status, headers, body)}; every request noted."""

    def __init__(self, answers):
        self.answers, self.seen = answers, []

    def __call__(self, url, headers, timeout=10):
        self.seen.append((url, dict(headers)))
        status, got, body = self.answers.get(url.split("?")[0], (404, {}, b"{}"))
        return status, got, json.dumps(body).encode() if not isinstance(body, bytes) else body


def test_openrouter_key_limit_and_use():
    doc = {"data": {"limit": 10.0, "limit_remaining": 4.0, "limit_reset": "monthly", "usage": 6.0,
                    "usage_daily": 0.5, "usage_weekly": 2, "usage_monthly": 6}}
    found = lim.parse_openrouter(doc, NOW)
    [window] = found["windows"]
    assert window["name"] == "monthly" and window["used_pct"] == 60.0 and window["scope"] == "usd"
    assert window["resets_at"] > NOW and found["credits"] == {"usage": 6.0} and found["extra"]["usage_usd"]["daily"] == 0.5
    unlimited = lim.parse_openrouter({"data": {"limit": None, "usage": 3.5}}, NOW)
    assert unlimited["windows"] == [] and unlimited["credits"] == {"usage": 3.5}
    spent = lim.parse_openrouter({"data": {"limit": 5, "limit_remaining": 0, "usage": 5}}, NOW)
    assert spent["status"] == "reached" and lim.parse_openrouter({"data": {}}, NOW) is None


def test_next_reset_of_a_daily_weekly_and_monthly_key_limit():
    day = 1_800_000_000.0  # a Wednesday (2027-01-15 08:00 UTC)
    assert lim.next_reset("daily", day) - day == 16 * 3600
    assert lim.next_reset("weekly", day) > day and lim.next_reset("monthly", day) > day and lim.next_reset(None, day) is None
    assert time.gmtime(lim.next_reset("monthly", day)).tm_mday == 1 and time.gmtime(lim.next_reset("weekly", day)).tm_wday == 0


def test_opencode_go_usage_windows():
    doc = {"usage": {"rolling": {"status": "ok", "percent": 25, "resetsAt": "2027-01-15T09:00:00Z"},
                     "weekly": {"status": "ok", "percent": 5, "resetsAt": 1800500000},
                     "monthly": {"status": "limit", "percent": 100}}}
    found = {w["name"]: w for w in lim.parse_opencode(doc, NOW)["windows"]}
    assert found["rolling"]["used_pct"] == 25.0 and found["rolling"]["resets_at"] == rt.rate_reset("2027-01-15T09:00:00Z")
    assert found["monthly"]["used_pct"] == 100.0 and lim.parse_opencode({"usage": {}}, NOW) is None


def test_deepseek_balance():
    doc = {"is_available": True, "balance_infos": [{"currency": "USD", "total_balance": "4.20", "granted_balance": "0"}]}
    found = lim.parse_deepseek(doc, NOW)
    assert found["credits"] == {"balance": 4.2, "currency": "USD", "available": True} and found["status"] == "ok"
    empty = lim.parse_deepseek({"is_available": False, "balance_infos": []}, NOW)
    assert empty["status"] == "reached" and empty["reached"] == ["balance"] and lim.parse_deepseek({}, NOW) is None


def test_melious_any_shape_is_tolerated_and_marked_unofficial():
    found = lim.parse_melious({"balance": {"data": {"balance": 3.5}}, "estimate": {"x": {"used_percent": 40}},
                               "day": {"total_cost": 0.2}}, NOW)
    assert found["credits"] == {"balance": 3.5} and found["windows"][0]["used_pct"] == 40.0
    assert found["extra"]["unofficial"] is True and found["extra"]["usage"] == {"day": 0.2}
    assert lim.parse_melious({"balance": {"nothing": "here"}}, NOW) is None and lim.parse_melious({}, NOW) is None


def test_claude_oauth_usage_and_the_chatgpt_one():
    claude = lim.parse_claude({"five_hour": {"utilization": 54.2, "resets_at": "2027-01-15T13:00:00Z"},
                               "seven_day": {"utilization": 8, "resets_at": "2027-01-20T00:00:00Z"},
                               "seven_day_opus": None, "extra_usage": {"is_enabled": True, "used_credits": 12.5}}, NOW)
    assert [w["name"] for w in claude["windows"]] == ["5h", "weekly"] and claude["windows"][0]["used_pct"] == 54.2
    assert claude["extra"]["extra_usage"]["is_enabled"] is True and lim.parse_claude({}, NOW) is None
    chatgpt = lim.parse_chatgpt({"plan_type": "plus", "rate_limit": {
        "primary_window": {"used_percent": 42, "limit_window_seconds": 18000, "reset_at": 1800010000},
        "secondary_window": {"used_percent": 10, "limit_window_seconds": 604800, "reset_after_seconds": 3600}},
        "credits": {"has_credits": True, "unlimited": False, "balance": "5"}}, NOW)
    assert [(w["name"], w["used_pct"]) for w in chatgpt["windows"]] == [("5h", 42.0), ("weekly", 10.0)]
    assert chatgpt["windows"][1]["resets_at"] == NOW + 3600 and chatgpt["plan"] == "plus"
    assert chatgpt["credits"] == {"has": True, "unlimited": False, "balance": 5.0} and lim.parse_chatgpt({}, NOW) is None


def test_the_cost_reports_of_the_admin_keys():
    assert lim.parse_anthropic_cost({"data": [{"results": [{"amount": "1250"}, {"amount": "250"}]}]}, NOW)["credits"] == \
        {"spend_month_usd": 15.0}
    assert lim.parse_openai_cost({"data": [{"results": [{"amount": {"value": 1.5, "currency": "usd"}}]},
                                           {"results": [{"amount": {"value": 2}}]}]}, NOW)["credits"] == {"spend_month_usd": 3.5}
    assert lim.parse_openai_cost({"x": 1}, NOW) is None


def job_of(provider, answers, key="the-key"):
    job = lim.llm_job(provider, "mine", lambda: key)
    return job, Fake(answers)


def test_a_poll_asks_with_the_key_and_the_account_is_the_servers():
    job, http = job_of("openrouter", {lim.OPENROUTER_URL: (200, {}, {"data": {"limit": 10, "limit_remaining": 5}})})
    found = job.run(http, NOW)
    assert http.seen == [(lim.OPENROUTER_URL, {"Authorization": "Bearer the-key"})]
    assert (found["provider"], found["kind"], found["alias"]) == ("openrouter", "key", "mine")
    assert found["windows"][0]["used_pct"] == 50.0 and "the-key" not in json.dumps(found)


def test_a_server_without_a_key_is_not_asked_with_none():
    job = lim.llm_job("openrouter", "mine", lambda: None)
    http = Fake({lim.OPENROUTER_URL: (200, {}, {"data": {"limit": 10, "limit_remaining": 5}})})
    with pytest.raises(lim.PollError, match="no key to ask with"):
        job.run(http, NOW)
    assert http.seen == []


def test_a_poll_failure_says_why(tmp_path):
    for status, text in ((401, "HTTP 401"), (500, "HTTP 500"), (429, "HTTP 429")):
        job, http = job_of("deepseek", {lim.DEEPSEEK_URL: (status, {"retry-after": "7"}, b"")})
        with pytest.raises(lim.PollError, match=text) as caught:
            job.run(http, NOW)
        assert caught.value.retry_after == (7.0 if status == 429 else None)
    job, http = job_of("deepseek", {lim.DEEPSEEK_URL: (200, {}, b"<html>")})
    with pytest.raises(lim.PollError, match="no JSON"):
        job.run(http, NOW)
    broken = lim.llm_job("deepseek", "x", lambda: "k")
    with pytest.raises(lim.PollError, match="no answer"):
        broken.run(lambda url, headers: (_ for _ in ()).throw(OSError("down")), NOW)


def test_the_poller_asks_once_for_all_runs_and_waits_out_the_interval(tmp_path):
    path, told = tmp_path / "limits.json", []
    job, http = job_of("openrouter", {lim.OPENROUTER_URL: (200, {}, {"data": {"limit": 10, "limit_remaining": 1}})})
    clock = [NOW]
    one = lim.Poller([job], 600, told.extend, path, http=http, clock=lambda: clock[0])
    two = lim.Poller([job], 600, told.extend, path, http=http, clock=lambda: clock[0])  # (another run's launcher)
    assert one.poll(job) is not None and two.poll(job) is None and len(http.seen) == 1
    assert [e["type"] for e in told] == ["warn"]  # 90 % used
    clock[0] += 599
    assert one.poll(job) is None
    clock[0] += 2
    assert two.poll(job) == [] and len(http.seen) == 2  # (no new event: warned already)
    [account] = lim.load(path)["accounts"].values()
    assert account["probes"]["openrouter/mine"]["ok"] is True and account["windows"][0]["used_pct"] == 90.0


def test_a_refusal_backs_the_poll_off_and_retry_after_is_honoured_up_to_30_minutes(tmp_path):
    path, clock = tmp_path / "limits.json", [NOW]
    job, http = job_of("deepseek", {lim.DEEPSEEK_URL: (429, {"retry-after": "120"}, b"")})
    poller = lim.Poller([job], 600, lambda events: None, path, http=http, clock=lambda: clock[0])
    assert poller.poll(job) == []
    state = lim.load(path)["polls"]["deepseek/mine"]
    assert state["next"] == NOW + 120 and state["fail"] == 1 and "429" in state["error"]
    http.answers[lim.DEEPSEEK_URL] = (429, {"retry-after": "99999"}, b"")
    clock[0] = NOW + 121
    poller.poll(job)
    assert lim.load(path)["polls"]["deepseek/mine"]["next"] == clock[0] + lim.BACKOFF_MAX
    http.answers[lim.DEEPSEEK_URL] = (500, {}, b"")  # an error without Retry-After: the interval doubled each time
    clock[0] += lim.BACKOFF_MAX + 1
    poller.poll(job)
    assert lim.load(path)["polls"]["deepseek/mine"]["next"] == clock[0] + min(lim.BACKOFF_MAX, 600 * 2 ** 3)
    http.answers[lim.DEEPSEEK_URL] = (200, {}, {"is_available": True, "balance_infos": []})
    clock[0] += lim.BACKOFF_MAX + 1
    poller.poll(job)
    assert lim.load(path)["polls"]["deepseek/mine"]["fail"] == 0


def test_the_interval_is_at_least_a_minute_and_a_failing_poll_never_raises(tmp_path):
    job = lim.Job("x/y", "x", "key", "y", lambda http, now: 1 / 0)
    poller = lim.Poller([job], 5, lambda events: None, tmp_path / "l.json", http=Fake({}))
    assert poller.interval == 60 and poller.poll(job) == []
    poller.step()
    assert "unreadable" in lim.load(tmp_path / "l.json")["polls"]["x/y"]["error"]


def test_jobs_follow_the_opt_ins_only():
    endpoint = {"name": "or", "parsed": {"host": "openrouter.ai"}}
    other = {"name": "local", "parsed": {"host": "127.0.0.1"}}
    key = lambda e: "k"  # noqa: E731
    assert lim.jobs_for(lim.settings(None), [endpoint], key, ["claude", "codex"], lambda n: "s") == []
    allowed = lim.settings({"poll": ["or", "local"], "subscription": {"claude": True}, "admin": {"openai": True}})
    jobs = lim.jobs_for(allowed, [endpoint, other], key, ["claude", "codex"], lambda n: "s")
    assert [j.id for j in jobs] == ["openrouter/or", "anthropic/login", "openai/admin"]
    # only what the run uses: a claude run asks Anthropic's admin key, never OpenAI's
    both = lim.settings({"admin": {"anthropic": True, "openai": True}})
    assert [j.id for j in lim.jobs_for(both, [], key, ["claude"], lambda n: "s")] == ["anthropic/admin"]
    assert [j.id for j in lim.jobs_for(both, [], key, [], lambda n: "s")] == []
    assert [j.unofficial for j in jobs] == [False, True, False]
    assert lim.poll_provider({"parsed": {"host": "api.melious.ai"}}) == "melious" and lim.poll_provider(other) is None
    assert lim.poll_provider({"parsed": {"host": "openrouter.ai.evil.example"}}) is None


def test_the_subscription_token_only_from_sandbox_ai_s_own_store(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {"accessToken": "HOST-TOKEN"}}))
    base = tmp_path / "data" / "sandbox-ai" / "auth"
    with pytest.raises(ValueError, match="holds no claude login"):  # the agent's own file is never read
        lim.login_token("claude", base)
    (base / "claude" / ".claude").mkdir(parents=True)
    (base / "claude" / ".claude" / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {
        "accessToken": "store-token", "refreshToken": "r", "expiresAt": (time.time() + 3600) * 1000}}))
    assert lim.login_token("claude", base) == ("store-token", None)
    (base / "claude" / ".claude" / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {
        "accessToken": "store-token", "expiresAt": (time.time() - 10) * 1000}}))
    with pytest.raises(ValueError, match="expired"):
        lim.login_token("claude", base)
    (base / "codex" / ".codex").mkdir(parents=True)
    (base / "codex" / ".codex" / "auth.json").write_text(json.dumps({"tokens": {"access_token": "chatgpt-t",
                                                                                "account_id": "acc-1"}}))
    assert lim.login_token("codex", base) == ("chatgpt-t", "acc-1")
    (base / "codex" / ".codex" / "auth.json").write_text(json.dumps({"OPENAI_API_KEY": "sk-x"}))
    with pytest.raises(ValueError, match="no ChatGPT login"):
        lim.login_token("codex", base)


def test_a_subscription_poll_without_a_login_says_so_and_asks_nothing(tmp_path):
    jobs = lim.jobs_for(lim.settings({"subscription": {"claude": True}}), [], None, ["claude"], None, tmp_path / "none")
    http = Fake({})
    poller = lim.Poller(jobs, 600, lambda e: None, tmp_path / "l.json", http=http)
    assert poller.poll(jobs[0]) == [] and http.seen == []
    assert "holds no claude login" in lim.load(tmp_path / "l.json")["polls"]["anthropic/login"]["error"]


def test_the_subscription_polls_use_the_documented_headers(tmp_path):
    base = tmp_path / "auth"
    (base / "claude" / ".claude").mkdir(parents=True)
    (base / "claude" / ".claude" / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {
        "accessToken": "tok", "refreshToken": "r", "expiresAt": (time.time() + 3600) * 1000}}))
    (base / "codex" / ".codex").mkdir(parents=True)
    (base / "codex" / ".codex" / "auth.json").write_text(json.dumps({"tokens": {"access_token": "gpt", "account_id": "a1"}}))
    http = Fake({lim.CLAUDE_USAGE_URL: (200, {}, {"five_hour": {"utilization": 90, "resets_at": "2027-01-15T13:00:00Z"}}),
                 lim.CHATGPT_USAGE_URL: (200, {}, {"rate_limit": {"primary_window": {"used_percent": 5}}})})
    config = lim.settings({"subscription": {"claude": True, "codex": True}})
    claude, codex = lim.jobs_for(config, [], None, ["claude", "codex"], None, base)
    claude.run(http, NOW)
    codex.run(http, NOW)
    assert http.seen[0] == (lim.CLAUDE_USAGE_URL, {"Authorization": "Bearer tok", "anthropic-beta": "oauth-2025-04-20"})
    assert http.seen[1] == (lim.CHATGPT_USAGE_URL, {"Authorization": "Bearer gpt", "ChatGPT-Account-Id": "a1"})


def test_the_admin_poll_needs_its_secret():
    job = lim.admin_job("anthropic", lambda: lim.needed(lambda name: None, "ANTHROPIC_ADMIN_KEY"))
    with pytest.raises(lim.PollError, match="sandbox-ai secrets set ANTHROPIC_ADMIN_KEY"):
        job.run(Fake({}), NOW)
    http = Fake({lim.ANTHROPIC_COST_URL: (200, {}, {"data": [{"results": [{"amount": "500"}]}]})})
    found = lim.admin_job("anthropic", lambda: "admin-key").run(http, NOW)
    assert found["credits"] == {"spend_month_usd": 5.0} and http.seen[0][1]["x-api-key"] == "admin-key"
    assert "starting_at=" in http.seen[0][0]


def test_http_get_reaches_a_server_without_a_proxy_and_follows_no_redirect():
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.1:1/x")
                self.end_headers()
                return
            body = json.dumps({"auth": self.headers.get("Authorization")}).encode()
            self.send_response(200 if self.path == "/ok" else 429)
            self.send_header("Retry-After", "9")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        status, headers, body = lim.http_get(base + "/ok", {"Authorization": "Bearer t"})
        assert status == 200 and json.loads(body) == {"auth": "Bearer t"}
        status, headers, _ = lim.http_get(base + "/limited", {})
        assert status == 429 and headers["retry-after"] == "9"  # (one call: two would differ in Date at a second's turn)
        assert lim.http_get(base + "/redirect", {})[0] == 302  # never followed: the key would go with it
    finally:
        server.shutdown()


# --- the watch --------------------------------------------------------------------------------------------------------

def test_the_watch_keeps_what_the_proxy_wrote_and_tells_the_warnings(tmp_path):
    log, told = tmp_path / "spend-1.jsonl", []
    store = tmp_path / "limits.json"
    lines = [{"v": 1, "time": NOW, "event": "run"}, {"v": 1, "time": NOW, "provider": "anthropic", "billing": "api"},
             {"v": 1, "time": NOW + 5, "event": "limits", **record(85)}]
    log.write_text("".join(json.dumps(x) + "\n" for x in lines) + '{"v":1,"event":"limits","prov')  # (a half line)
    watch = lim.LimitsWatch(log, told.extend, store, warn=80, clock=lambda: NOW)
    assert watch.look() == 1 and [e["type"] for e in told] == ["warn"]
    assert watch.look() == 0
    with open(log, "a") as stream:
        stream.write('ider": "x"}\n' + json.dumps({"v": 1, "time": NOW + 99, "event": "limits", **record(100)}) + "\n")
    assert watch.look() == 1 and [e["type"] for e in told] == ["warn", "reached"]
    assert lim.load(store)["accounts"]["anthropic/subscription/login"]["windows"][0]["used_pct"] == 100


def test_the_reporter_writes_the_activity_line_and_notifies(tmp_path):
    notified = []
    report = lim.Reporter(tmp_path, lambda title, text, ev: notified.append((title, text)), "run-1")
    [ev] = lim.merge(lim.empty_store(), record(90), NOW)
    report([ev])
    [line] = [json.loads(x) for x in (tmp_path / lim.EVENTS_FILE).read_text().splitlines()]
    assert line["type"] == "warn" and line["run"] == "run-1" and line["window"] == "5h"
    assert notified == [("sandbox-ai: usage limit", ev["text"])] and "90 %" in ev["text"]
    broken = lim.Reporter(tmp_path / "missing", lambda *a: 1 / 0)
    broken([ev])  # neither a missing folder nor a failing notification stops the run


def test_the_watch_thread_starts_and_stops(tmp_path):
    log = tmp_path / "spend-1.jsonl"
    log.write_text(json.dumps({"v": 1, "time": NOW, "event": "limits", **record(95)}) + "\n")
    told = []
    watch = lim.LimitsWatch(log, told.extend, tmp_path / "l.json").start()
    watch.stop()  # (the last look at the end of the run)
    assert [e["type"] for e in told] == ["warn"]


# --- the command ------------------------------------------------------------------------------------------------------

def test_the_command_shows_each_account_and_its_probe_and_json(tmp_path, capsys):
    path = state = lim.state_path()
    with lim.updating(path) as store:
        lim.merge(store, {**record(54), "windows": record(54)["windows"] + [
            {"name": "minute", "bucket": "minute", "scope": "tokens", "limit": 100, "remaining": 40, "used_pct": 60.0}]}, NOW)
        lim.merge(store, {**record(20), "alias": "mine", "provider": "openrouter", "kind": "key"}, NOW)
        store["accounts"]["openrouter/key/mine"]["probes"] = {"openrouter/mine": {"at": NOW - 120, "ok": True}}
    out = []
    assert lim.main([], out.append) == 0
    text = "\n".join(out)
    assert "Anthropic plan login" in text and "OpenRouter key mine" in text
    assert "  [######------]  46 % left  5h  resets in " in text
    assert "per minute: tokens/min 40 of 100 left" in text and "active probe openrouter/mine: ok" in text
    only, js = [], []
    assert lim.main(["mine"], only.append) == 0 and "Anthropic" not in "\n".join(only)
    assert lim.main(["--json", "anthropic"], js.append) == 0
    document = json.loads(js[0])
    assert [a["key"] for a in document["accounts"]] == ["anthropic/subscription/login"] and "settings" in document
    nothing = []
    assert lim.main(["nobody"], nothing.append) == 1 and "no limits seen yet" in nothing[0]
    assert state.exists()


def test_a_name_with_control_characters_cannot_reach_the_terminal():
    store = lim.empty_store()
    lim.merge(store, {**record(10), "alias": "x\x1b[31m"}, NOW)
    [account] = lim.accounts(store, now=NOW)
    assert "\x1b" not in "\n".join(lim.printable(line) for line in lim.account_lines(account, NOW))


# --- the launcher -----------------------------------------------------------------------------------------------------

def launcher():
    return load("sandbox_launcher_limits", "sandbox/agent_sandbox.py")


def test_usage_limits_is_a_default_of_yours_and_a_damaged_one_stops_the_start(tmp_path):
    s = launcher()
    path = tmp_path / "cfg" / "sandbox-ai" / "defaults.json"
    path.parent.mkdir(parents=True)
    assert "usage_limits" in s.DEFAULTS_KEYS
    a = s.parse_args(["claude", "--backend", "podman"])
    path.write_text(json.dumps({"version": 1, "usage_limits": {"warn": 90, "poll": ["or"]}}))
    assert s.load_user_defaults(a)["usage_limits"]["warn"] == 90
    path.write_text(json.dumps({"version": 1, "usage_limits": {"warn": 500}}))
    with pytest.raises(ValueError, match="usage_limits: warn is a whole number from 1 to 100"):
        s.load_user_defaults(a)


def test_the_proxy_is_told_whether_to_read_the_limits(tmp_path):
    s = launcher()
    a = s.parse_args(["claude", "--backend", "podman"])
    a.run_id, a.workspace = "r1", str(tmp_path)
    assert s.spend_config(a)["limits"] is True  # passive reading: on by default
    a.usage_limits_default = {"passive": False}
    assert s.spend_config(a)["limits"] is False


def test_a_run_s_watch_tells_the_answers_limits_end_to_end(tmp_path, monkeypatch):
    """The launcher's watch (start_limits_watch) over a spend log the proxy wrote: the limit is kept, told through the
    desktop notification and the phone channel (budget), and recorded for the Activity page."""
    s = launcher()
    told = []
    import types
    approvals = types.SimpleNamespace(desktop_notification=lambda title, text: told.append(("desktop", title, text)),
                                      phone=lambda event, text, **kw: told.append(("phone", event, text)))
    monkeypatch.setattr(s, "load_approvals_module", lambda: approvals)
    a = s.parse_args(["claude", "--backend", "podman"])
    a.log_dir, a.run_id, a.start_name, a.spend_log_name = tmp_path / "logs", "r1", "box", "spend-1-r1.jsonl"
    a.log_dir.mkdir()
    (a.log_dir / a.spend_log_name).write_text(json.dumps({"v": 1, "time": NOW, "event": "limits", **record(91)}) + "\n")
    s.start_limits_watch(a).stop()
    assert [t[0] for t in told] == ["phone", "desktop"] and told[0][1] == "budget" and "91 %" in told[0][2]
    [line] = [json.loads(x) for x in (a.log_dir / lim.EVENTS_FILE).read_text().splitlines()]
    assert line["type"] == "warn" and line["run"] == "r1"
    assert "anthropic/subscription/login" in lim.load()["accounts"]


def test_the_watch_polls_only_what_you_allowed_for_what_the_run_uses(tmp_path):
    s = launcher()
    a = s.parse_args(["claude", "--backend", "podman"])
    a.log_dir, a.run_id, a.spend_log_name = tmp_path, "r1", "spend-1-r1.jsonl"
    a.usage_limits_default = {"poll": ["or"]}  # (the claude run itself has no LLM server: nothing is asked)
    s.start_limits_watch(a).stop()
    assert lim.load()["polls"] == {}


# --- the Activity page ------------------------------------------------------------------------------------------------

def test_the_activity_timeline_has_the_limit_events_of_the_run_not_those_before_it(tmp_path):
    activity = load("sandbox_activity_limits", "sandbox/activity.py")
    logs = tmp_path / "logs"
    logs.mkdir()
    old = {"v": 1, "type": "warn", "text": "before the run", "time": NOW - 500}
    (logs / lim.EVENTS_FILE).write_text(json.dumps(old) + "\n")
    records = []
    collector = activity.Collector(log_dir=logs, run="r1", agent="claude", sink=records.extend)
    collector.start({"summary": "claude started"})
    events = []
    store = lim.empty_store()
    events += lim.merge(store, record(85), NOW)
    events += lim.merge(store, record(100, resets=NOW + 600), NOW + 5)
    events += lim.merge(store, record(5), NOW + 10)
    lim.Reporter(logs, None, "r1")(events)
    with open(logs / lim.EVENTS_FILE, "a") as stream:
        stream.write('{"type": "other", "text": "x"}\nnot json\n')
    collector.poll()
    collector.finish(status=0)
    found = [r for r in records if r["kind"] == "limits"]
    assert [r["details"]["type"] for r in found] == ["warn", "reached", "reset"]
    assert "limits" in activity.KINDS and "5h" in found[0]["summary"] and "85 %" in found[0]["summary"]
    assert found[1]["details"]["window"] == "5h" and found[1]["details"]["resets_at"] == NOW + 600
    assert not any("before the run" in r["summary"] for r in records)


# --- sandbox-ai llm limits, llm status -------------------------------------------------------------------------------

def llm_module():
    return load("sandbox_llm_limits_test", "sandbox/llm.py")


def add_endpoint(llm, name="orr", url="https://openrouter.ai/api/v1", secret="OPENROUTER_API_KEY"):
    store = llm.load_store()
    store["endpoints"][name] = {"kind": "openai-compatible", "url": url, "api_key_secret": secret}
    llm.save_store(store)


def test_llm_limits_shows_and_a_poll_asks_only_a_server_you_allowed(tmp_path, monkeypatch):
    llm = llm_module()
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    llm.load_secret_store_module().FileStore().set("OPENROUTER_API_KEY", "sk-or-fixture-0123")
    add_endpoint(llm)
    defaults = tmp_path / "cfg" / "sandbox-ai" / "defaults.json"
    lines = []
    assert llm.main(["limits"], out=lines.append) == 1 and "no limits seen yet" in lines[0]
    # nothing allowed: nothing is asked
    http = Fake({lim.OPENROUTER_URL: (200, {}, {"data": {"limit": 10, "limit_remaining": 1.5, "limit_reset": "daily"}})})
    lines.clear()
    args = llm.argparse.Namespace(name=None, json=False, poll=True)
    assert llm.show_limits(args, lines.append, None, http) == 1 and http.seen == []
    # allowed: the key of the server goes (from this host) as the Bearer, the answer is kept and the warning told
    defaults.parent.mkdir(parents=True, exist_ok=True)
    defaults.write_text(json.dumps({"version": 1, "usage_limits": {"poll": ["orr"]}}))
    lines.clear()
    assert llm.show_limits(args, lines.append, None, http) == 0
    assert http.seen == [(lim.OPENROUTER_URL, {"Authorization": "Bearer sk-or-fixture-0123"})]
    text = "\n".join(lines)
    assert "openrouter/orr: asked" in text and "OpenRouter key orr" in text and "  daily USD  USD 1.5 of USD 10 left  resets in " in text
    assert "85 %" in text and "(warn)" in text and "active probe openrouter/orr: ok" in text and "sk-or-fixture" not in text
    # the number a second poll would ask is not due for ten minutes (shared by every run), --poll forces it
    llm.show_limits(args, lines.append, None, http)
    assert len(http.seen) == 2


def test_llm_limits_poll_json_prints_only_the_json_on_standard_output(tmp_path, monkeypatch, capsys):
    """Review 0.2.77 c: `llm limits NAME --poll --json` printed "openrouter/orr: asked ..." before the JSON, so a program
    could not read it; what the poll did is said on standard error then."""
    llm = llm_module()
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    llm.load_secret_store_module().FileStore().set("OPENROUTER_API_KEY", "sk-or-fixture-0123")
    add_endpoint(llm)
    defaults = tmp_path / "cfg" / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True, exist_ok=True)
    defaults.write_text(json.dumps({"version": 1, "usage_limits": {"poll": ["orr"]}}))
    http = Fake({lim.OPENROUTER_URL: (200, {}, {"data": {"limit": 10, "limit_remaining": 1.5, "limit_reset": "daily"}})})
    lines = []
    args = llm.argparse.Namespace(name=None, json=True, poll=True)
    assert llm.show_limits(args, lines.append, None, http) == 0
    assert json.loads("\n".join(lines))["accounts"], lines[:2]
    assert "openrouter/orr: asked" in capsys.readouterr().err


def test_llm_status_has_the_limits_line_of_a_server_and_json(tmp_path):
    llm = llm_module()
    add_endpoint(llm, "mine", "http://127.0.0.1:9", None)
    with lim.updating() as store:
        lim.merge(store, {"provider": "llm:mine", "kind": "key", "alias": "mine", "seen_at": NOW,
                          "windows": [{"name": "daily", "bucket": "window", "used_pct": 40.0, "resets_at": NOW + 99}]},
                  time.time())
    found = llm.statuses("mine", read=lambda endpoint: {"name": "mine", "kind": "openai-compatible", "url": "http://127.0.0.1:9",
                                                       "reachable": True, "models": 1, "loaded": None, "usage": {},
                                                       "read_at": "now", "not_reported": []})
    assert found[0]["limits"][0]["line"].startswith("daily 60% left")
    assert any(line.startswith("  limits: daily 60% left") for line in llm.status_lines(found[0]))
    other = llm.statuses("mine", read=lambda endpoint: {"name": "mine", "kind": "openai", "url": "x", "reachable": True})
    assert other[0]["limits"]  # (alias match only: a server named like a provider is not that provider's)
    add_endpoint(llm, "anthropic", "http://127.0.0.1:9", None)
    none = llm.statuses("anthropic", read=lambda endpoint: {"name": "anthropic", "kind": "openai", "url": "x",
                                                            "reachable": True})
    assert "limits" not in none[0]


def test_llm_status_json_carries_the_usage_model_and_the_configured_warn_share(tmp_path):
    """The web interface draws the bars of a server's card from the status; it needs the warn share of the setting
    (it used a fixed 80 %) and the model the apps draw."""
    llm = llm_module()
    add_endpoint(llm, "mine", "http://127.0.0.1:9", None)
    defaults = tmp_path / "cfg" / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True, exist_ok=True)
    defaults.write_text(json.dumps({"version": 1, "usage_limits": {"warn": 30}}))
    with lim.updating() as store:
        lim.merge(store, {"provider": "llm:mine", "kind": "key", "alias": "mine", "seen_at": time.time(),
                          "windows": [{"name": "daily", "bucket": "window", "used_pct": 40.0,
                                       "resets_at": time.time() + 999}]}, time.time())
    [found] = llm.statuses("mine", read=lambda endpoint: {"name": "mine", "kind": "openai", "url": "x", "reachable": True})
    assert found["limit_warn"] == 30
    [model] = found["limit_models"]
    assert model["label"] == "mine (LLM server)" and model["bars"][0]["state"] == "warn" and model["bars"][0]["used_pct"] == 40.0


# --- told through the safeguards (the app's popup, the desktop, the phone) ----------------------------------------------

def test_the_watch_tells_through_the_safeguards_when_the_run_has_them(tmp_path, monkeypatch):
    import types
    s = launcher()
    told, reported = [], []
    approvals = types.SimpleNamespace(desktop_notification=lambda *a, **k: told.append(a), phone=lambda *a, **k: told.append(a))
    monkeypatch.setattr(s, "load_approvals_module", lambda: approvals)
    a = s.parse_args(["claude", "--backend", "podman"])
    a.log_dir, a.run_id, a.spend_log_name = tmp_path, "r1", "spend-1-r1.jsonl"
    (tmp_path / a.spend_log_name).write_text(json.dumps({"v": 1, "time": NOW, "event": "limits", **record(100)}) + "\n")
    s.start_limits_watch(a, lambda *args, **kwargs: reported.append((args, kwargs))).stop()
    assert told == []  # (the safeguards say it once: not twice)
    [(args, kwargs)] = reported
    assert args[0] == "usage-limit" and "5h limit is reached" in args[1] and args[3] == "sandbox-ai llm limits"
    assert kwargs["target"] == "Anthropic plan login" and kwargs["details"]["type"] == "reached"


def test_a_usage_limit_is_a_safeguard_that_is_told_as_a_limit_and_is_no_refusal(tmp_path):
    safeguards = load("sandbox_safeguards_limits", "sandbox/safeguards.py")
    sent = []
    notifier = safeguards.Notifier(sent.append)
    entry = safeguards.record("usage-limit", "Anthropic plan login: the 5h limit is 85 % used", "the limit is nearly used up",
                              "sandbox-ai llm limits", run="r1", target="Anthropic plan login")
    notifier.add(entry)
    assert sent[0]["kind"] == "usage-limit" and sent[0]["title"] == "sandbox-ai r1: usage limit"
    event, what, detail = safeguards.phone_event(sent[0])
    assert event == "limits" and what == "usage limit" and detail == "Anthropic plan login"
    assert safeguards.KINDS["usage-limit"][0] == "warning"


# --- a window that resets is told when it resets, not with the next answer ----------------------------------------------

def test_a_told_window_is_told_as_reset_when_its_time_has_come_without_a_new_answer():
    store, told = lim.empty_store(), []
    told += lim.merge(store, record(85, resets=NOW + 600), NOW)
    assert [e["type"] for e in told] == ["warn"]
    assert lim.expire(store, NOW + 300) == []  # (not yet)
    [ev] = lim.expire(store, NOW + 601)
    assert ev["type"] == "reset" and ev["window"] == "5h" and "has reset" in ev["text"] and "used now" not in ev["text"]
    assert lim.expire(store, NOW + 700) == []  # (once)
    # the answer after it that shows the new window below the threshold says nothing more; one above it warns again
    assert lim.merge(store, record(3, resets=NOW + 18000), NOW + 702) == []
    assert [e["type"] for e in lim.merge(store, record(81, resets=NOW + 18000), NOW + 800)] == ["warn"]
    damaged = {"version": 1, "accounts": {"x": 5, "y": {"windows": "x"}, "z": {"windows": [3, None, {"name": "a"}],
                                                                              "warned": 4}}, "history": {}, "polls": {}}
    path = lim.state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(damaged))
    loaded = lim.load()
    assert sorted(loaded["accounts"]) == ["y", "z"] and loaded["accounts"]["z"]["windows"] == [{"name": "a"}]
    assert lim.expire(loaded, NOW) == [] and lim.accounts(loaded, now=NOW)


def test_the_watch_tells_the_reset_of_a_window_with_no_traffic_after_it(tmp_path):
    log, told = tmp_path / "spend-1.jsonl", []
    log.write_text(json.dumps({"v": 1, "time": NOW, "event": "limits", **record(95, resets=NOW + 60)}) + "\n")
    clock = [NOW]
    watch = lim.LimitsWatch(log, told.extend, tmp_path / "l.json", clock=lambda: clock[0])
    assert watch.look() == 1 and watch.reset_notes() == 0
    clock[0] = NOW + 61
    assert watch.reset_notes() == 1 and [e["type"] for e in told] == ["warn", "reset"]
    assert watch.reset_notes() == 0


# --- what an agent-controlled server can make the store and the events do (review 0.2.77 e) -------------------------------

def test_an_account_keeps_a_bounded_number_of_windows_whatever_a_server_names():
    # (a host the agent reaches sends rate-limit headers with new window names in every answer: the account, its "warned"
    # levels and limits.json do not grow with them)
    store = lim.empty_store()
    for number in range(400):
        windows = [{"name": f"w{number}-{i}", "bucket": "window", "used_pct": 90.0, "resets_at": NOW + 3600}
                   for i in range(32)]
        lim.merge(store, {**record(10), "alias": "via evil.example", "windows": windows}, NOW + number * 61)
    account = store["accounts"]["anthropic/subscription/via evil.example"]
    assert len(account["windows"]) <= lim.ACCOUNT_WINDOWS_MAX
    assert len(account.get("warned") or {}) <= lim.ACCOUNT_WINDOWS_MAX
    assert len(json.dumps(store)) < 200_000


def test_an_account_tells_at_most_a_few_events_a_minute_whatever_its_server_sends():
    store, told = lim.empty_store(), []
    for second in range(120):  # (a window flipped between 100 % and 0 % every second)
        told += lim.merge(store, record(100 if second % 2 == 0 else 0), NOW + second)
    assert len(told) <= 2 * lim.EVENTS_PER_MINUTE
    # a quiet while later it is told again
    assert [e["type"] for e in lim.merge(store, record(100), NOW + 400)] == ["reached"]


def test_llm_status_one_bad_entry_never_drops_the_limits_of_the_later_ones(tmp_path, monkeypatch):
    """Review 0.2.82: the limits of the entries were read in one suppressed loop - an entry whose usage model raised
    (a hostile or broken record) ended the loop, and every entry after it lost its limits."""
    llm = llm_module()
    for name in ("aaa", "bbb"):
        add_endpoint(llm, name, "http://127.0.0.1:9", None)
        with lim.updating() as store:
            lim.merge(store, {"provider": f"llm:{name}", "kind": "key", "alias": name, "seen_at": time.time(),
                              "windows": [{"name": "daily", "bucket": "window", "used_pct": 40.0,
                                           "resets_at": time.time() + 999}]}, time.time())
    module = llm.limits_module()
    real = module.usage_models

    def broken_for_aaa(accounts, now=None, warn=80, show="left"):
        if any(account.get("alias") == "aaa" for account in accounts):
            raise RuntimeError("a record nobody expected")
        return real(accounts, now, warn, show)
    monkeypatch.setattr(module, "usage_models", broken_for_aaa)
    found = llm.statuses(read=lambda endpoint: {"name": endpoint["name"], "kind": "openai", "url": "x", "reachable": True})
    by_name = {entry["name"]: entry for entry in found}
    assert "limit_models" not in by_name["aaa"] and by_name["aaa"].get("limits"), "the entry's own limits stay"
    assert by_name["bbb"]["limit_models"] and by_name["bbb"]["limits"], by_name["bbb"]


def test_llm_status_json_stays_json_with_non_finite_numbers_in_a_limit(tmp_path, monkeypatch):
    llm = llm_module()
    add_endpoint(llm, "mine", "http://127.0.0.1:9", None)
    nan = float("nan")
    bad = {"key": "k", "label": "L", "provider": "llm:mine", "kind": "key", "alias": "mine", "seen_at": time.time(),
           "credits": {"balance": nan}, "windows": [{"name": "daily", "bucket": "window", "used_pct": nan,
                                                     "limit": float("inf"), "remaining": 1.0}]}
    monkeypatch.setattr(llm.limits_module(), "accounts", lambda *a, **k: [bad])
    [found] = llm.statuses("mine", read=lambda endpoint: {"name": "mine", "kind": "openai", "url": "x", "reachable": True})
    text = json.dumps(found, allow_nan=False)  # (raises on NaN/Infinity)
    assert json.loads(text)["limits"][0]["credits"] == {"balance": None}
