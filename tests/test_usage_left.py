"""What is left, by default (sandbox-ai 0.2.83): the usage limits say how much of a window is left - the text bars of
`sandbox-ai llm limits`, the short line, the models the apps draw - and the usage_limits setting "show": "used" turns
it back. The colour of a window follows what is left: green, orange at 30 % left or less, red at 5 % or less."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


lim = load("sandbox_limits_usage_left", "sandbox/limits.py")
NOW = 1_800_000_000.0


def account(*windows, seen=NOW - 120):
    store = lim.empty_store()
    lim.merge(store, {"provider": "anthropic", "kind": "subscription", "alias": "login", "status": "ok",
                      "windows": list(windows)}, seen)
    return lim.accounts(store, now=NOW, show="left")[0]


def window(used, name="5h", resets=NOW + 7800):
    return {"name": name, "bucket": "window", "used_pct": used, "resets_at": resets}


@pytest.mark.parametrize("used, level", [(0, "ok"), (69.4, "ok"), (70, "warn"), (94.4, "warn"), (95, "bad"),
                                         (100, "bad"), (112.4, "bad")])
def test_the_colour_follows_what_is_left_orange_from_30_red_from_5(used, level):
    [row] = lim.usage_model(account(window(used)), NOW)["bars"]
    assert row["level"] == level and row["left_pct"] == max(0.0, 100.0 - used)


def test_a_window_that_has_reset_or_has_no_share_is_muted():
    model = lim.usage_model(account(window(99, resets=NOW - 60), {"name": "weekly", "bucket": "window", "remaining": 5}),
                            NOW)
    assert [r["level"] for r in model["bars"]] == ["muted"] and [r["level"] for r in model["others"]] == ["muted"]


def test_the_colour_does_not_follow_the_warn_share_of_the_notifications():
    [row] = lim.usage_model(account(window(50)), NOW, warn=40)["bars"]
    assert row["state"] == "warn" and row["level"] == "ok"  # (told at 40 % used; drawn green with half left)


def test_show_is_a_setting_left_by_default_and_checked():
    assert lim.DEFAULT_SETTINGS["show"] == "left" and lim.settings()["show"] == "left"
    assert lim.check_setting({"show": "used"}) == {"show": "used"}
    with pytest.raises(ValueError, match="show is \"left\" .* or \"used\""):
        lim.check_setting({"show": "both"})


def test_the_text_bars_say_what_is_left_by_default_and_what_is_used_when_turned_back():
    model = lim.usage_model(account(window(63), window(85, "weekly", NOW + 3 * 86400)), NOW)
    left = lim.usage_lines(model, NOW)
    assert left[0].startswith("  [####--------]  37 % left  5h  resets in 2 h 10 min (")
    assert left[1].startswith("  [##----------]  15 % left  weekly  resets in 3 d (")
    used = lim.usage_lines(model, NOW, show="used")
    assert used[0].startswith("  [########----]  63 % used  5h  resets in 2 h 10 min (")
    assert used[1].startswith("  [##########--]  85 % used  weekly")


def test_past_the_limit_nothing_is_left_never_less():
    model = lim.usage_model(account(window(112.4)), NOW)
    [line] = lim.usage_lines(model, NOW)
    assert line.startswith("  [------------]  0 % left  5h") and line.endswith("(reached)")
    [line] = lim.usage_lines(model, NOW, show="used")
    assert line.startswith("  [############]  112 % used  5h")


def test_the_short_line_says_left_or_used():
    acc = {"windows": [window(63), window(85, "weekly", NOW + 86400)]}
    assert lim.windows_text(acc, NOW).startswith("5h 37% left, weekly 15% left; resets ")
    assert lim.windows_text(acc, NOW, show="used").startswith("5h 63% used, weekly 85% used; resets ")


def staged(tmp_path, record, seen, settings=None):
    state = tmp_path / "state" / "sandbox-ai"
    state.mkdir(parents=True)
    store = lim.empty_store()
    lim.merge(store, record, seen)
    lim.save(store, state / "limits.json")
    if settings is not None:
        cfg = tmp_path / "cfg" / "sandbox-ai"
        cfg.mkdir(parents=True)
        (cfg / "defaults.json").write_text(json.dumps({"version": 1, "usage_limits": settings}))
    return {**{k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "SANDBOX_AI"))},
            "HOME": str(tmp_path / "home"), "XDG_STATE_HOME": str(tmp_path / "state"),
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"), "XDG_DATA_HOME": str(tmp_path / "data"), "TZ": "UTC"}


@pytest.mark.parametrize("settings, first, bar", [
    (None, "Anthropic plan login: 5h 37% left, weekly 15% left", "  [####--------]  37 % left  5h  resets in 2 h "),
    ({"show": "used"}, "Anthropic plan login: 5h 63% used, weekly 85% used", "  [########----]  63 % used  5h  resets in 2 h ")])
def test_llm_limits_through_the_entry_point_follows_the_setting(tmp_path, settings, first, bar):
    now = time.time()
    record = {"provider": "anthropic", "kind": "subscription", "alias": "login", "status": "ok",
              "windows": [window(63, resets=now + 7800), window(85, "weekly", now + 3 * 86400)]}
    env = staged(tmp_path, record, now - 120, settings)
    done = subprocess.run([str(ROOT / "sandbox-ai"), "llm", "limits"], capture_output=True, text=True, env=env, timeout=60)
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert lines[0].startswith(first) and lines[1].startswith(bar)
    js = json.loads(subprocess.run([str(ROOT / "sandbox-ai"), "llm", "limits", "--json"], capture_output=True, text=True,
                                   env=env, timeout=60).stdout)
    assert js["settings"]["show"] == (settings or {}).get("show", "left")
    assert [(r["left_pct"], r["level"]) for r in js["models"][0]["bars"]] == [(37.0, "ok"), (15.0, "warn")]


def test_the_lines_follow_the_show_of_their_model_unless_told_otherwise():
    model = lim.usage_model(account(window(63)), NOW, show="used")
    assert lim.usage_lines(model, NOW)[0].startswith("  [########----]  63 % used  5h")  # (the model's own show)
    assert lim.usage_lines(model, NOW, show="left")[0].startswith("  [####--------]  37 % left  5h")
    assert lim.usage_lines({**model, "show": "nonsense"}, NOW)[0].startswith("  [####--------]  37 % left  5h")
    assert lim.usage_lines(model, NOW, show="nonsense")[0].startswith("  [####--------]  37 % left  5h")
    assert lim.usage_lines({k: v for k, v in model.items() if k != "show"}, NOW)[0].startswith("  [####--------]  37 % left")


@pytest.mark.parametrize("used, shown, level", [
    (69.4, 31, "ok"), (69.5, 31, "ok"), (69.6, 30, "warn"),       # (30 % left is orange, whatever the digits behind it)
    (94.4, 6, "warn"), (94.5, 6, "warn"), (94.6, 5, "bad"),       # (5 % left is red)
    (99.6, 0, "bad"), (100, 0, "bad"), (112.4, 0, "bad"), (0.4, 100, "ok")])
def test_the_colour_is_decided_on_the_number_shown(used, shown, level):
    [row] = lim.usage_model(account(window(used)), NOW)["bars"]
    assert row["level"] == level
    assert lim.shown_whole(used, "left") == shown
    [line] = lim.usage_lines(lim.usage_model(account(window(used)), NOW), NOW)
    assert f"  {shown} % left  5h" in line
    assert lim.windows_text({"windows": [window(used)]}, NOW).startswith(f"5h {shown}% left")


def test_the_share_used_is_the_complement_of_the_number_left_never_two_roundings():
    assert [lim.shown_whole(u, "used") for u in (69.5, 69.6, 94.6, 0.4, 112.4)] == [69, 70, 95, 0, 112]
    assert lim.shown_whole(None) is None and lim.shown_whole(float("nan")) is None


def test_a_rest_row_and_a_bucket_without_a_count_say_left_or_used_as_the_bars_do():
    acct = {"provider": "openai", "kind": "api", "alias": "k", "windows": [
        {"name": "burst", "bucket": "other", "used_pct": 25.4},
        {"name": "minute", "bucket": "minute", "scope": "tokens", "used_pct": 25.4, "resets_at": NOW + 30}]}
    model = lim.usage_model(acct, NOW)
    assert [r["name"] for r in model["rest"]] == ["burst"] and [r["name"] for r in model["buckets"]] == ["minute"]
    left = lim.usage_lines(model, NOW)
    assert left[0].startswith("  burst: 75 % left") and left[1].startswith("  per minute: tokens/min 75 % left")
    used = lim.usage_lines(model, NOW, show="used")
    assert used[0].startswith("  burst: 25 % used") and used[1].startswith("  per minute: tokens/min 25 % used")


def test_no_text_still_says_the_colour_follows_the_warn_share_or_that_the_bars_show_the_share_used():
    """The texts of the Monitor section, the help and the web page say the colours as they are (0.2.83: green, orange at
    30 % left or less, red at 5 % or less) - and every language has the new text."""
    app = ROOT / "projects" / "sandbox-ai-app" / "sandbox_ai_app"
    web = ROOT / "sandbox" / "web"
    for path in (app / "usage_view.py", app / "help_texts.py", web / "app.js", web / "i18n.js", web / "lang" / "pl.js",
                 web / "lang" / "fi.js", app / "texts" / "en_de_13.py", app / "lang" / "pl_app_04.py",
                 app / "lang" / "fi_app_04.py", app / "lang" / "pl_tips.py", app / "lang" / "fi_tips.py"):
        text = path.read_text()
        for stale in ("at the warning share", "turns amber at the warning", "The colour changes at the warning",
                      "has used, per window"):
            assert stale not in text, (path.name, stale)
    for path in (web / "i18n.js", web / "lang" / "pl.js", web / "lang" / "fi.js"):
        assert "green, orange at 30 % left or less, red at 5 % or less (Defaults > Usage limits" in path.read_text(), path.name
    for path in (app / "texts" / "en_de_13.py", app / "lang" / "pl_app_04.py", app / "lang" / "fi_app_04.py"):
        assert "The bar is green, orange at 30 % left or less and red at 5 % or less (Settings > Usage limits" in path.read_text()
    for path in (app / "lang" / "pl_tips.py", app / "lang" / "fi_tips.py"):
        assert "green, orange at 30 % left or less and red at 5 % or less; Settings > Usage limits" in path.read_text()


def test_the_help_of_the_default_and_its_example_message_name_show():
    defaults = load("defaults_for_usage_left", "sandbox/defaults_cmd.py")
    part = defaults.__doc__.split("usage_limits (the limits", 1)[1].split("pentest_profile", 1)[0]
    assert '"show": "left"' in part and "the share used" in part and '"used"' in part
    with pytest.raises(ValueError) as caught:
        lim.check_setting("nonsense")
    assert '"show": "left"' in str(caught.value)
