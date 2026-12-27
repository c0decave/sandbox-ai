"""The audit of the usage numbers (user 2026-12-27: "the Claude subscription displays and calculations seem wrong, in
the Statistics for one"), the app's end: a project's log folder as the connection proxy writes it for a Claude plan
login and an API key (tests/test_usage_audit.py feeds the real proxy the same answers and checks these lines), read the
way the Statistics page reads it (the launcher's logs.telemetry, sandbox-ai logs --json), shown offscreen. The Tokens
table says the kinds of tokens in words, the plan's requests show their tokens and "subscription", never a price per
token; the cost is in the app's language."""
import json
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import i18n  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the fixtures

USAGE = {"input_tokens": 3, "cache_creation_input_tokens": 2000, "cache_read_input_tokens": 50000,
         "ephemeral_1h_input_tokens": 2000, "output_tokens": 812}  # (what UsageScanner keeps of the stream)
SPENT = {"provider": "anthropic", "model": "claude-opus-5-6", "api": "messages", "in": 3, "cached": 50000,
         "write": 2000, "write_1h": 2000, "out": 812}
OPUS_56_COST = (3 * 4 + 50000 * 0.2 + 2000 * 8 + 812 * 20) / 1e6


def column(view, col):
    model = view.model()
    return [model.index(row, col).data() for row in range(model.rowCount())]


@pytest.fixture
def folder(env):
    found = env / "state" / "sandbox-ai" / "logs" / "proj-0123456789ab"
    found.mkdir(parents=True)
    now = time.time()
    connections, spent = [], [{"v": 1, "time": now - 100, "event": "run", "run": "run-7", "project": "/home/me/proj",
                               "project_key": "proj-1", "agent": "claude", "name": "box", "budgets": []}]
    for number, billing in enumerate(("subscription", "subscription", "api", "subscription")):
        connections.append({"event": "http", "host": "api.anthropic.com", "method": "POST", "status": 200,
                            "model": {"model": "claude-opus-5-6", "usage": USAGE}})
        spent.append({"v": 1, "time": now - 90 + number, **SPENT, "billing": billing,
                      "usd": round(OPUS_56_COST, 8) if billing == "api" else None})
    (found / "connections-20261227-100000-run-7.jsonl").write_text("".join(json.dumps(r) + "\n" for r in connections))
    (found / "spend-20261227-100000-run-7.jsonl").write_text("".join(json.dumps(r) + "\n" for r in spent))
    return found


@pytest.mark.parametrize("language", ["en", "de"])
def test_the_statistics_show_the_kinds_of_tokens_and_the_plan_as_subscription(window, folder, language):
    old = i18n.language()
    i18n.set_language(language)
    try:
        page = window.statistics
        page.show_data(window.sai.statistics(str(folder)))
        tokens = dict(zip(column(page.tables["tokens"], 0), column(page.tables["tokens"], 1)))
        mark = "," if language == "en" else "."
        assert tokens == {i18n.tr("Input (not from the cache)"): "12",
                          i18n.tr("Input read from the cache"): f"200{mark}000",
                          i18n.tr("Input written to the cache"): f"8{mark}000",
                          i18n.tr("of it kept for 1 hour"): f"8{mark}000", i18n.tr("Output"): f"3{mark}248"}, tokens
        assert not any("_tokens" in name for name in tokens)  # (never the API's counters by name)
        assert column(page.tables["models"], 1) == ["4"]
        [model] = column(page.tables["spend"], 0)
        [cost] = column(page.tables["spend"], 1)
        decimal = "." if language == "en" else ","
        assert model == "claude-opus-5-6" and cost == f"USD 0{decimal}04 + {i18n.tr('subscription')}"
        assert column(page.tables["spend"], 2) == ["4"]
        assert column(page.tables["spend"], 3) == [f"{4 * (3 + 50000 + 2000 + 812):,}".replace(",", mark)]
        assert i18n.tr("Model spend: {cost}.", cost=cost) in page.summary.text()
    finally:
        i18n.set_language(old)


def test_a_plan_s_requests_alone_cost_subscription_never_a_price(window, folder):
    lines = (folder / "spend-20261227-100000-run-7.jsonl").read_text().splitlines()
    (folder / "spend-20261227-100000-run-7.jsonl").write_text(
        "".join(line + "\n" for line in lines if '"billing": "api"' not in line))
    page = window.statistics
    page.show_data(window.sai.statistics(str(folder)))
    assert column(page.tables["spend"], 1) == ["subscription"] and "USD" not in page.summary.text()
    assert column(page.tables["spend"], 3) == [f"{3 * (3 + 50000 + 2000 + 812):,}"]


def test_an_older_host_s_counters_are_shown_as_they_came(window):
    page = window.statistics
    page.show_data({"model_calls": {"m": 1}, "tokens": {"input_tokens": 5, "output_tokens": 2}, "spend": {}})
    assert column(page.tables["tokens"], 0) == ["input_tokens", "output_tokens"]
