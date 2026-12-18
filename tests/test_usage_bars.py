"""One bar per account and window (sandbox-ai 0.2.82): the usage model of limits.py (what the desktop app's Usage limits
section and header indicator draw) and the text bars of `sandbox-ai llm limits`, through the real entry point too."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_runtime_usage_bars", "sandbox/runtime.py")
lim = load("sandbox_limits_usage_bars", "sandbox/limits.py")
NOW = 1_800_000_000.0


def headers(**fields):
    return [[name.replace("_", "-"), str(value)] for name, value in fields.items()]


def account(record, seen=NOW - 120, now=NOW):
    """The store's account of a limits RECORD, as limits.merge keeps it."""
    store = lim.empty_store()
    lim.merge(store, record, seen)
    return lim.accounts(store, now=now)[0]


def test_a_claude_plan_has_a_bar_for_5h_and_for_the_week_from_the_unified_headers():
    record = rt.rate_limit_record("anthropic", headers(
        anthropic_ratelimit_unified_5h_utilization=0.63, anthropic_ratelimit_unified_5h_reset=NOW + 7800,
        anthropic_ratelimit_unified_7d_utilization=0.12, anthropic_ratelimit_unified_7d_reset=NOW + 3 * 86400), NOW - 120)
    model = lim.usage_model(account(record), NOW)
    assert model["label"] == "Anthropic plan login" and model["age"] == 120 and not model["stale"]
    assert [(r["label"], r["used_pct"], r["state"]) for r in model["bars"]] == [("5h", 63.0, "ok"), ("weekly", 12.0, "ok")]
    five = model["bars"][0]
    assert five["resets_in"] == 7800 and lim.duration_text(five["resets_in"]) == "2 h 10 min" and not five["stale"]
    assert model["buckets"] == [] and model["others"] == []


def test_openai_x_ratelimit_headers_are_per_minute_buckets_not_bars():
    record = rt.rate_limit_record("openai", headers(
        x_ratelimit_limit_requests=500, x_ratelimit_remaining_requests=490, x_ratelimit_reset_requests="6m0s",
        x_ratelimit_limit_tokens=30000, x_ratelimit_remaining_tokens=29000), NOW - 5)
    model = lim.usage_model(account(record, NOW - 5), NOW)
    assert model["bars"] == [] and sorted(r["label"] for r in model["buckets"]) == ["requests/min", "tokens/min"]
    text = lim.usage_lines(model, NOW)
    assert any(line.startswith("  per minute: tokens/min 29,000 of 30,000 left") for line in text)
    assert not any("[" in line for line in text)  # (they refill: no bar)


def test_codex_windows_of_a_chatgpt_login_are_bars_with_their_names():
    record = rt.rate_limit_record("openai", headers(
        x_codex_primary_used_percent=41, x_codex_primary_window_minutes=300, x_codex_primary_reset_after_seconds=3600,
        x_codex_secondary_used_percent=88, x_codex_secondary_window_minutes=10080,
        x_codex_secondary_reset_after_seconds=200000, x_codex_plan_type="plus"), NOW - 30)
    model = lim.usage_model(account(record, NOW - 30), NOW, warn=80)
    assert model["kind"] == "subscription" and model["plan"] == "plus"
    assert [(r["label"], r["state"]) for r in model["bars"]] == [("5h", "ok"), ("weekly", "warn")]


def test_a_polled_openrouter_key_and_a_melious_allowance_with_what_is_left():
    openrouter = {"provider": "openrouter", "kind": "key", "alias": "work", "status": "ok", "windows": [
        rt.rate_window("daily", "window", "usd", 10, 1.5, resets_at=NOW + 5 * 3600)]}
    model = lim.usage_model(account(openrouter), NOW)
    [row] = model["bars"]
    assert row["used_pct"] == 85.0 and row["state"] == "warn" and lim.left_text(row) == "USD 1.5 of USD 10 left"
    melious = {"provider": "llm:melious", "kind": "api", "alias": "melious", "windows": [
        {"name": "monthly", "bucket": "window", "scope": "tokens", "limit": 1_000_000, "remaining": 250_000}]}
    [row] = lim.usage_model(account(melious), NOW)["bars"]
    assert row["used_pct"] == 75.0 and row["resets_at"] is None and lim.resets_text(row, NOW) == "reset time unknown"
    assert lim.left_text(row) == "250,000 of 1,000,000 tokens left"


def test_a_window_with_only_what_is_left_is_a_line_without_a_bar():
    only = {"provider": "llm:x", "kind": "api", "alias": "x", "windows": [
        {"name": "total", "bucket": "window", "scope": "usd", "remaining": 3.5}]}
    model = lim.usage_model(account(only), NOW)
    assert model["bars"] == [] and [r["label"] for r in model["others"]] == ["total USD"]
    assert lim.usage_lines(model, NOW) == ["  total USD: USD 3.5 left"]


@pytest.mark.parametrize("percent, state", [(0, "ok"), (79.9, "ok"), (80, "warn"), (99, "warn"), (100, "full"),
                                            (112.4, "full")])
def test_the_state_follows_the_warn_share_and_100_percent(percent, state):
    window = {"name": "5h", "bucket": "window", "used_pct": percent, "resets_at": NOW + 60}
    assert lim.window_state(window, NOW, 80) == state


def test_over_100_percent_fills_the_bar_and_says_the_number():
    record = {"provider": "anthropic", "kind": "subscription", "alias": "login", "status": "reached",
              "windows": [{"name": "5h", "bucket": "window", "used_pct": 112.4, "resets_at": NOW + 600}]}
    model = lim.usage_model(account(record), NOW)
    [row] = model["bars"]
    assert row["share"] == 100.0 and row["used_pct"] == 112.4 and row["state"] == "full"
    [line] = lim.usage_lines(model, NOW, show="used")
    assert line.startswith("  [############]  112 % used  5h  resets in 10 min") and line.endswith("(reached)")


def test_a_window_whose_reset_has_passed_is_reset_and_never_the_most_used():
    record = {"provider": "anthropic", "kind": "subscription", "alias": "login", "windows": [
        {"name": "5h", "bucket": "window", "used_pct": 90, "resets_at": NOW - 60},
        {"name": "weekly", "bucket": "window", "used_pct": 20, "resets_at": NOW + 86400}]}
    models = lim.usage_models([account(record)], NOW)
    assert [r["state"] for r in models[0]["bars"]] == ["reset", "ok"]
    model, row = lim.most_used(models)
    assert row["label"] == "weekly"
    assert lim.usage_lines(models[0], NOW)[0].startswith("  [............]  --  5h  reset (")


def test_unknown_reset_and_old_readings_are_said():
    record = {"provider": "anthropic", "kind": "subscription", "alias": "login",
              "windows": [{"name": "weekly", "bucket": "window", "used_pct": 30}]}
    model = lim.usage_model(account(record, seen=NOW - 5 * 3600), NOW)
    assert model["stale"] and model["bars"][0]["stale"]
    [line] = lim.usage_lines(model, NOW)
    assert "reset time unknown" in line and "(old: 5 h ago)" in line


def test_no_data_gives_no_most_used_and_odd_input_never_raises():
    assert lim.most_used([]) is None and lim.usage_models([None, 3, "x"], NOW) == []
    odd = {"windows": [None, 3, {"name": None}, {"name": "x", "bucket": "window", "used_pct": "lots", "resets_at": float("nan")},
                       {"name": "y", "bucket": "minute", "scope": 5, "remaining": True}]}
    model = lim.usage_model(odd, NOW)
    assert model["bars"] == [] and model["others"] == []
    assert lim.usage_models([{"provider": "p", "windows": "x"}], NOW)[0]["bars"] == []
    assert lim.bar_text(None) == "[............]" and lim.bar_text(-5) == "[------------]" and lim.bar_text(250) == "[############]"
    assert lim.bar_text(63) == "[########----]"


def test_a_name_with_control_characters_stays_text_in_the_model_too():
    record = {"provider": "anthropic", "kind": "api", "alias": "k", "windows": [
        {"name": "5h\x1b[31m", "bucket": "window", "used_pct": 10, "resets_at": NOW + 60}]}
    [row] = lim.usage_model(account(record), NOW)["bars"]
    assert "\x1b" not in row["label"] and "\x1b" not in row["name"]


def test_the_most_used_window_is_found_across_accounts():
    claude = {"provider": "anthropic", "kind": "subscription", "alias": "login", "windows": [
        {"name": "5h", "bucket": "window", "used_pct": 63, "resets_at": NOW + 600}]}
    codex = {"provider": "openai", "kind": "subscription", "alias": "login", "windows": [
        {"name": "weekly", "bucket": "window", "used_pct": 71, "resets_at": NOW + 86400}]}
    models = lim.usage_models([account(claude), account(codex)], NOW)
    model, row = lim.most_used(models)
    assert model["label"] == "OpenAI plan login" and row["label"] == "weekly" and models[0] is model


def test_duration_text():
    assert [lim.duration_text(s) for s in (0, 59, 60, 3599, 3600, 7800, 86400, 90000, 3 * 86400 + 4 * 3600)] == [
        "under 1 min", "under 1 min", "1 min", "59 min", "1 h", "2 h 10 min", "1 d", "1 d 1 h", "3 d 4 h"]


# --- the command: through the real entry point --------------------------------------------------------------------

def staged(tmp_path, *accounts):
    state = tmp_path / "state" / "sandbox-ai"
    state.mkdir(parents=True)
    store = lim.empty_store()
    for record, seen in accounts:
        lim.merge(store, record, seen)
    lim.save(store, state / "limits.json")
    return {**{k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "SANDBOX_AI"))},
            "HOME": str(tmp_path / "home"), "XDG_STATE_HOME": str(tmp_path / "state"),
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"), "XDG_DATA_HOME": str(tmp_path / "data"), "TZ": "UTC"}


def test_llm_limits_prints_a_text_bar_per_window_through_the_entry_point(tmp_path):
    import time
    now = time.time()
    record = {"provider": "anthropic", "kind": "subscription", "alias": "login", "status": "ok", "windows": [
        {"name": "5h", "bucket": "window", "used_pct": 63.0, "resets_at": now + 7800},
        {"name": "weekly", "bucket": "window", "used_pct": 85.0, "resets_at": now + 3 * 86400}]}
    env = staged(tmp_path, (record, now - 120))
    done = subprocess.run([str(ROOT / "sandbox-ai"), "llm", "limits"], capture_output=True, text=True, env=env, timeout=60)
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert lines[0].startswith("Anthropic plan login: 5h 37% left, weekly 15% left")  # (what is left: the default)
    assert lines[1].startswith("  [####--------]  37 % left  5h  resets in 2 h 9 min (") or \
        lines[1].startswith("  [####--------]  37 % left  5h  resets in 2 h 10 min (")
    assert lines[2].startswith("  [##----------]  15 % left  weekly  resets in 2 d 23 h (") and "(warn)" in lines[2]
    # --json stays what it was: the accounts as the store keeps them, plus the settings
    js = subprocess.run([str(ROOT / "sandbox-ai"), "llm", "limits", "--json"], capture_output=True, text=True, env=env,
                        timeout=60)
    document = json.loads(js.stdout)
    assert set(document) == {"accounts", "settings", "polls", "models", "now"} and document["accounts"][0]["windows"][0]["name"] == "5h"
    # (the same model the apps draw, with the warn share of the setting: the web interface draws it as it is)
    [model] = document["models"]
    assert model["label"] == "Anthropic plan login" and [r["state"] for r in model["bars"]] == ["ok", "warn"]
    assert document["settings"]["warn"] == 80 and abs(document["now"] - now) < 60


def test_llm_limits_without_data_says_how_to_get_some(tmp_path):
    env = staged(tmp_path)
    done = subprocess.run([str(ROOT / "sandbox-ai"), "llm", "limits"], capture_output=True, text=True, env=env, timeout=60)
    assert done.returncode == 1 and "no limits seen yet" in done.stdout and "--poll" in done.stdout


def test_the_model_in_the_json_follows_the_configured_warn_share(tmp_path):
    import time
    now = time.time()
    record = {"provider": "openai", "kind": "subscription", "alias": "login", "status": "ok", "windows": [
        {"name": "5h", "bucket": "window", "used_pct": 63.0, "resets_at": now + 7800}]}
    env = staged(tmp_path, (record, now - 120))
    cfg = tmp_path / "cfg" / "sandbox-ai"
    cfg.mkdir(parents=True)
    (cfg / "defaults.json").write_text(json.dumps({"version": 1, "usage_limits": {"warn": 50}}))
    done = subprocess.run([str(ROOT / "sandbox-ai"), "llm", "limits", "--json"], capture_output=True, text=True, env=env,
                          timeout=60)
    document = json.loads(done.stdout)
    assert document["settings"]["warn"] == 50
    assert document["models"][0]["bars"][0]["state"] == "warn"  # (63 % is below the built-in 80, above the 50 chosen)
    assert document["models"][0]["label"] == "OpenAI plan login"


# --- review 0.2.82: JSON that stays JSON, windows that stay lines ---------------------------------------------------

NAN, INF = float("nan"), float("inf")


def strict(text):
    """json.loads that refuses NaN and Infinity (a browser's JSON.parse does)."""
    def refuse(constant):
        raise ValueError(f"not JSON: {constant}")
    return json.loads(text, parse_constant=refuse)


def hostile_account():
    return {"provider": "openrouter", "kind": "key", "alias": "x", "seen_at": NOW - 5, "status": "reached",
            "reached": ["daily", NAN],
            "credits": {"balance": NAN, "total": INF, "used": -INF, "nested": {"a": NAN}, "list": [NAN, 1], "currency": "USD"},
            "windows": [{"name": "daily", "bucket": "window", "used_pct": NAN, "limit": INF, "remaining": NAN, "resets_at": INF},
                        {"name": "weekly", "bucket": "window", "used_pct": 40, "limit": NAN, "remaining": INF}]}


def test_non_finite_numbers_become_none_so_the_json_stays_json():
    model = lim.usage_model(hostile_account(), NOW)
    strict(json.dumps(model, allow_nan=False))  # (raises on NaN/Infinity anywhere)
    assert model["credits"]["balance"] is None and model["credits"]["total"] is None and model["credits"]["currency"] == "USD"
    assert model["credits"]["nested"] == {"a": None} and model["credits"]["list"] == [None, 1]
    assert [r["used_pct"] for r in model["bars"]] == [40]
    assert model["bars"][0]["limit"] is None and model["bars"][0]["remaining"] is None


def test_llm_limits_json_is_valid_json_with_non_finite_numbers_in_the_store(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    store = lim.empty_store()
    store["accounts"]["openrouter/key/x"] = hostile_account()
    lines = []
    lim.show(lim.argparse.Namespace(name=None, json=True), lines.append, store, NOW)
    answer = strict("\n".join(lines))
    assert answer["models"][0]["credits"]["balance"] is None and answer["accounts"][0]["credits"]["total"] is None


def test_windows_with_an_unknown_bucket_or_no_share_still_appear_as_a_line():
    """As before 0.2.82: every window had its line in `llm limits`; the bars list only those that have a share, what is left
    or a per-minute bucket - the rest are lines of their own."""
    odd = {"provider": "openrouter", "kind": "key", "alias": "x", "seen_at": NOW - 5,
           "windows": [{"name": "hourly", "bucket": "hour", "used_pct": 20, "resets_at": NOW + 600},
                       {"name": "mystery", "bucket": "window"},
                       {"name": "daily", "bucket": "window", "used_pct": 10, "resets_at": NOW + 3600}]}
    model = lim.usage_model(odd, NOW)
    assert [r["name"] for r in model["bars"]] == ["daily"] and [r["name"] for r in model["rest"]] == ["hourly", "mystery"]
    text = "\n".join(lim.account_lines({**odd, "label": "OpenRouter key x", "line": "daily 10%"}, NOW))
    assert "hourly" in text and "80 % left" in text and "mystery" in text, text  # (left: the default; 0.2.83)
