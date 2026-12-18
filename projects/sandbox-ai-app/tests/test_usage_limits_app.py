"""The limits an account or API key has left, in the app (sandbox-ai 0.2.77): the Connections page's column Limit / left (the
proxy's "limits" of each record), an LLM server's limits in the status of the LLM page, the Activity kind, the safeguard
kind usage-limit, the Settings tab Usage limits (the default usage_limits) - in every language."""
import importlib.util
import json
from pathlib import Path
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6 import QtCore  # noqa: E402
from sandbox_ai_app import backend, i18n, limits_text, ui, wizard_llm  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("limits_for_app_test", ROOT / "sandbox" / "limits.py")
limits = importlib.util.module_from_spec(spec)
spec.loader.exec_module(limits)

NOW = 1_800_000_000.0
ACCOUNT = {"provider": "anthropic", "kind": "subscription", "alias": "login", "seen_at": NOW - 90,
           "windows": [{"name": "5h", "bucket": "window", "used_pct": 54.0, "resets_at": NOW + 600},
                       {"name": "weekly", "bucket": "window", "used_pct": 8.0, "resets_at": NOW + 3 * 86400},
                       {"name": "minute", "bucket": "minute", "scope": "tokens", "limit": 40000, "remaining": 30000,
                        "used_pct": 25.0}],
           "credits": {"balance": 12.5, "currency": "USD"}}
RECORD = {"time": "2026-12-11T10:00:00Z", "event": "http", "method": "POST", "status": 200,
          "url": "https://api.anthropic.com/v1/messages", "host": "api.anthropic.com", "limits": ACCOUNT}


@pytest.fixture(autouse=True)
def english(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    i18n.set_language("en")
    yield
    i18n.set_language("en")


def test_the_line_is_the_one_the_command_prints_in_english():
    assert limits_text.line(ACCOUNT, NOW) == limits.windows_text(ACCOUNT, NOW)
    assert limits_text.line(ACCOUNT, NOW).startswith("5h 46% left, weekly 92% left, tokens/min 75% left (30,000 left)")  # (left: the default)
    assert limits_text.line(ACCOUNT, NOW, show="used") == limits.windows_text(ACCOUNT, NOW, show="used")
    assert limits_text.line({"windows": [{"name": "5h", "bucket": "window", "used_pct": 90, "resets_at": NOW - 5}]}, NOW) \
        == "5h reset"
    assert limits_text.line({"windows": [{"name": "minute", "bucket": "minute", "scope": "requests", "remaining": 3}]},
                            NOW) == "requests/min 3 left (3 left)"
    for nothing in (None, [], "x", {}, {"windows": "x"}, {"windows": [None, 3, {"name": "x"}]}):
        assert limits_text.line(nothing, NOW) == ""


def test_the_line_in_german_polish_and_finnish():
    try:
        i18n.set_language("de")
        text = limits_text.line(ACCOUNT, NOW, show="used")
        assert "wöchentlich 8%" in text and "genutzt" in text and "Reset" in text and "Guthaben 12,5 USD" in text
        assert "übrig" in text and "weekly" not in text and "used" not in text
        i18n.set_language("pl")
        assert "tygodniowy 8%" in limits_text.line(ACCOUNT, NOW, show="used") and "wykorzystano" in limits_text.line(ACCOUNT, NOW, show="used")
        i18n.set_language("fi")
        assert "viikoittainen 8%" in limits_text.line(ACCOUNT, NOW, show="used") and "käytetty" in limits_text.line(ACCOUNT, NOW, show="used")
    finally:
        i18n.set_language("en")


def test_a_refused_request_is_said_with_its_limit_and_reset_in_every_language():
    refused = {"windows": [], "status": "reached", "reached": ["5h", "spend limit"], "resets_at": NOW + 120}
    assert limits_text.line(refused, NOW) == limits.windows_text(refused, NOW)
    try:
        i18n.set_language("de")
        assert limits_text.line(refused, NOW).startswith("erreicht: 5h, Ausgabenlimit; Reset ")
        i18n.set_language("pl")
        assert limits_text.line(refused, NOW).startswith("osiągnięto: 5h, limit wydatków; odnowienie ")
        i18n.set_language("fi")
        assert limits_text.line(refused, NOW).startswith("täynnä: 5h, kulurajoitus; nollautuu ")
    finally:
        i18n.set_language("en")


def test_the_labels_of_an_account():
    assert limits_text.label(ACCOUNT) == "Anthropic plan login"
    assert limits_text.label({"provider": "openrouter", "kind": "key", "alias": "work"}) == "OpenRouter key work"
    assert limits_text.label({"provider": "openai", "kind": "api", "alias": "key-1a2b3c4d"}) == "OpenAI API key key-1a2b3c4d"
    assert limits_text.label({"provider": "llm:mine", "kind": "key", "alias": "mine"}) == "mine (LLM server)"
    try:
        i18n.set_language("de")
        assert limits_text.label(ACCOUNT) == "Anthropic Plan-Anmeldung" and limits_text.label(
            {"provider": "llm:mine"}) == "mine (LLM-Server)"
    finally:
        i18n.set_language("en")


def test_the_connections_page_has_the_column_and_filters_on_it(qapp):
    page = ui.ConnectionsPage(backend.SandboxAI())
    plain = {"time": "2026-12-11T10:01:00Z", "event": "http", "method": "GET", "status": 200, "url": "https://x.example/"}
    page.apply(("log", 1), [plain, RECORD])
    model = page.table.model()
    headers = [model.headerData(c, QtCore.Qt.Orientation.Horizontal) for c in range(page.table.columnCount())]
    assert headers[-1] == "Limit / left" and len(headers) == 7
    assert page.table.item(0, 6).text() == "" and "5h 46%" in page.table.item(1, 6).text()
    assert backend.summary(RECORD)[:6] == ("2026-12-11T10:00:00Z", "http", "POST", "200", "https://api.anthropic.com/v1/messages", "")
    page.filter.setText("weekly 92%")
    page.show_records()
    assert page.table.rowCount() == 1
    assert "per-minute" in model.headerData(6, QtCore.Qt.Orientation.Horizontal, QtCore.Qt.ItemDataRole.ToolTipRole)


def test_the_status_of_an_llm_server_names_its_limits():
    entry = {"name": "orr", "kind": "openai-compatible", "reachable": True, "models": 3, "loaded": None, "usage": {},
             "read_at": "2026-12-11T10:00:00Z", "not_reported": [],
             "limits": [{**ACCOUNT, "provider": "openrouter", "kind": "key", "alias": "orr",
                         "probes": {"openrouter/orr": {"at": NOW - 60, "ok": True, "unofficial": False},
                                    "melious/orr": {"at": NOW - 60, "ok": False, "error": "HTTP 429", "unofficial": True}}}]}
    status = wizard_llm.parse_status(entry)
    assert status["limits"][0]["label"] == "OpenRouter key orr" and "5h 46%" in status["limits"][0]["line"]
    assert "5h 46%" not in wizard_llm.status_text(status, "orr")  # (the limits have a block of their own)
    detail = "\n".join(wizard_llm.limits_lines(status["limits"]))
    assert "OpenRouter key orr: 5h 46%" in detail and "active poll openrouter/orr: asked" in detail
    assert "active poll melious/orr: failed" in detail and "HTTP 429" in detail and "(unofficial endpoint)" in detail
    assert "limits" not in wizard_llm.parse_status({**entry, "limits": "x"}) and \
        "limits" not in wizard_llm.parse_status({k: v for k, v in entry.items() if k != "limits"})
    assert "limits" not in wizard_llm.parse_status({**entry, "limits": [None, 3, {"windows": "x"}]})


def test_the_activity_kind_and_the_safeguard_kind_have_words_in_every_language():
    from sandbox_ai_app import activity_page, safeguards_view
    assert "limits" in activity_page.KINDS and "usage-limit" in safeguards_view.TITLES
    for language, word in (("de", "Nutzungslimit"), ("pl", "limit użycia"), ("fi", "käyttöraja")):
        try:
            i18n.set_language(language)
            assert i18n.tr(safeguards_view.TITLES["usage-limit"]) == word
            assert "{count}" not in i18n.tr(safeguards_view.GROUPED["usage-limit"], count=3, target="Anthropic")
        finally:
            i18n.set_language("en")


def test_pollable_servers():
    assert limits_text.pollable({"url": "https://openrouter.ai/api/v1"}) and limits_text.pollable(
        {"url": "https://api.deepseek.com"})
    assert not limits_text.pollable({"url": "http://127.0.0.1:1234"}) and not limits_text.pollable(
        {"url": "https://openrouter.ai.evil.example/v1"}) and not limits_text.pollable({"url": 5})


def test_the_settings_tab_saves_the_default_and_keeps_it_minimal(qapp, tmp_path, monkeypatch, wait):
    from sandbox_ai_app import settings
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    sai = backend.SandboxAI()
    saved = []
    monkeypatch.setattr(sai, "save_sandbox_default", lambda key, value: saved.append((key, value)))
    monkeypatch.setattr(sai, "llm_endpoints", lambda: [{"name": "orr", "url": "https://openrouter.ai/api/v1"},
                                                       {"name": "local", "url": "http://127.0.0.1:1234"}])
    dialog = settings.SettingsDialog(sai)
    fields = dialog.fields
    assert fields["usage_limits_passive"].isChecked() and fields["usage_limits_warn"].value() == 80
    # (the LLM servers are read in the background: their boxes come in a moment after the dialog)
    assert wait(lambda: "usage_limits_poll_orr" in fields)
    assert "usage_limits_poll_local" not in fields  # only what can be asked
    assert fields["usage_limits_poll_orr"].toolTip()  # (it came in after the dialog's hover texts were set: its own)
    assert not fields["usage_limits_subscription_claude"].isChecked() and not fields["usage_limits_admin_openai"].isChecked()
    fields["usage_limits_warn"].setValue(90)
    fields["usage_limits_poll_orr"].setChecked(True)
    fields["usage_limits_subscription_claude"].setChecked(True)
    assert saved[-1] == ("usage_limits", {"warn": 90, "poll": ["orr"], "subscription": {"claude": True, "codex": False}})
    fields["usage_limits_warn"].setValue(80)
    fields["usage_limits_poll_orr"].setChecked(False)
    fields["usage_limits_subscription_claude"].setChecked(False)
    assert saved[-1] == ("usage_limits", None)  # what is left of the defaults is no entry in the file
    fields["usage_limits_passive"].setChecked(False)
    assert saved[-1] == ("usage_limits", {"passive": False})


def test_typing_a_share_keeps_only_what_was_entered(qapp, tmp_path, monkeypatch):
    """Review 0.2.77: the spin boxes saved at every key (typing 90 kept 9 first, a write of the defaults file each)."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from sandbox_ai_app import settings
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    sai = backend.SandboxAI()
    saved = []
    monkeypatch.setattr(sai, "save_sandbox_default", lambda key, value: saved.append((key, value)))
    monkeypatch.setattr(sai, "llm_endpoints", lambda: [])
    dialog = settings.SettingsDialog(sai)
    field = dialog.fields["usage_limits_warn"]
    field.selectAll()
    QTest.keyClicks(field, "90")
    assert saved == []
    QTest.keyClick(field, Qt.Key.Key_Return)
    assert saved == [("usage_limits", {"warn": 90})]
    dialog.deleteLater()


def test_saving_the_default_checks_it(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    sai = backend.SandboxAI()
    sai.save_sandbox_default("usage_limits", {"warn": 70, "poll": ["orr"]})
    document = json.loads(sai.sandbox_defaults_file().read_text())
    assert document["usage_limits"] == {"warn": 70, "poll": ["orr"]}
    with pytest.raises(ValueError, match="usage_limits"):
        sai.save_sandbox_default("usage_limits", {"warn": 500})
    sai.save_sandbox_default("usage_limits", None)
    assert "usage_limits" not in json.loads(sai.sandbox_defaults_file().read_text())


def test_the_llm_page_has_a_limits_block_with_the_poll_and_its_age(qapp, tmp_path, monkeypatch):
    import os
    import threading
    from sandbox_ai_app import llm_page, widgets
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "home").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    server = {"name": "orr", "kind": "openai-compatible", "url": "https://openrouter.ai/api/v1", "api_key_secret": "K",
              "headers": {}, "ca": None, "vpn": None, "model": None, "anthropic": False, "insecure_http": False,
              "models": [], "checked": None, "agents": ["codex", "opencode"]}
    status = [{"name": "orr", "kind": "openai-compatible", "url": server["url"], "reachable": True, "error": None,
               "read_at": "2026-12-11T12:00:00Z", "models": 5, "loaded": None, "usage": {}, "not_reported": [],
               "limits": [{"provider": "openrouter", "kind": "key", "alias": "orr", "seen_at": time.time() - 30,
                           "windows": [{"name": "monthly", "bucket": "window", "scope": "usd", "limit": 10,
                                        "remaining": 4, "used_pct": 60.0, "resets_at": time.time() + 86400}],
                           "probes": {"openrouter/orr": {"at": time.time() - 30, "ok": True}}}]}]
    sai = backend.SandboxAI()
    answers = {("llm", "list", "--json"): (0, json.dumps([server]), ""),
               ("llm", "status", "--json"): (0, json.dumps(status), "")}
    monkeypatch.setattr(sai, "hosts_supported", lambda: False)
    monkeypatch.setattr(sai, "host_run", lambda name, *args, timeout=120, input=None: answers.get(args, (0, "", "")))

    def synchronous(function, *args, done, **kw):
        try:
            result = function(*args)
        except Exception as exc:  # noqa: BLE001
            done(None, exc)
            return
        done(result, None)
    monkeypatch.setattr(llm_page, "background", synchronous)
    page = llm_page.LlmPage(sai)
    assert page.server_limits.isHidden()
    page.show()
    assert not page.server_limits.isHidden()
    text = page.server_limits.text()
    assert text.startswith("orr\nOpenRouter key orr: monthly USD 40% left; resets") and "active poll openrouter/orr: asked" in text
    assert "seen" in text and "box" not in text
    answers[("llm", "status", "--json")] = (0, json.dumps([{**status[0], "limits": []}]), "")
    page.status_timer.timeout.emit()
    assert page.server_limits.isHidden()  # nothing seen: no block
    page.deleteLater()
