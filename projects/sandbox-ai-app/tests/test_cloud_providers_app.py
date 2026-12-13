"""OpenRouter, Mistral and Melious in the app (sandbox-ai 0.2.72): the provider choice of the LLM server dialog (its
preset, data note and per-agent table, `llm add NAME --provider P`, the key through the secret flow), the Provider
column and the models' new fields, the Model choice's marks (no tool calling; Claude Code at Mistral with the
provider's reason), and the pure helpers of wizard_llm behind them. Every command's answer is a fake (nothing runs,
no network); each argv is parsed with sandbox-ai llm's own argparse."""
import argparse
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtGui import QColor  # noqa: E402
from sandbox_ai_app import backend, llm_page, theme, widgets  # noqa: E402
from sandbox_ai_app import wizard_llm as WL  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

KEY = "sk-typed-into-the-app-only"
AGENTS = WL.AGENTS


def provider_entry(ident, label, url, secret, anthropic, example, data, claude=None, codex=None):
    """One entry of `llm providers --json` as sandbox-ai 0.2.72 prints it."""
    agents = {agent: {"api": {"claude": "messages", "codex": "responses"}.get(agent, "chat"), "status": "ok",
                      "note": None} for agent in AGENTS}
    if claude:
        agents["claude"].update(status=claude[0], note=claude[1])
    if codex:
        agents["codex"].update(status=codex[0], note=codex[1])
    return {"id": ident, "label": label, "kind": "openai-compatible", "url": url, "host": url.split("/")[2],
            "anthropic": anthropic, "anthropic_url": url[:-3] if anthropic else None, "api_key_secret": secret,
            "key_prefix": None, "example_model": example, "docs": f"https://docs.example.org/{ident}", "data": data,
            "credits_error": {"status": None, "type": None}, "reports_cost": False, "agents": agents}


MISTRAL_NOTE = "Mistral has no Anthropic Messages API, and Claude Code speaks only that"
PROVIDERS = [
    provider_entry("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", True,
                   "anthropic/claude-sonnet-4.5", "OpenRouter routes each request to one of many providers.",
                   claude=("note", "documented for Anthropic's models only"), codex=("note", "a beta there")),
    provider_entry("mistral", "Mistral (La Plateforme)", "https://api.mistral.ai/v1", "MISTRAL_API_KEY", False,
                   "mistral-large-latest", "Mistral AI is a French company.", claude=("no", MISTRAL_NOTE),
                   codex=("note", "not known to offer the Responses API")),
    provider_entry("melious", "Melious", "https://api.melious.ai/v1", "MELIOUS_API_KEY", True, "gpt-oss-120b",
                   "Melious runs open-weight models on EU infrastructure."),
]
OLD_ANSWER = (2, "", "usage: sandbox-ai llm [-h] {add,list,...}\nsandbox-ai llm: error: argument command: invalid "
                     "choice: 'providers'")


class Parsed(Exception):
    pass


def parsed(sai, argv):
    """ARGV (["llm", ...]) as `sandbox-ai llm` parses it (nothing of the command runs)."""
    assert argv[0] == "llm"
    module = sai.module("llm")
    seen = []
    original = argparse.ArgumentParser.parse_args

    def capture(self, args=None, namespace=None):
        seen.append(original(self, args, namespace))
        raise Parsed
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(argparse.ArgumentParser, "parse_args", capture)
        with pytest.raises(Parsed):
            module.main(list(argv[1:]))
    return seen[0]


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "home").mkdir()
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])

    def synchronous(function, *args, done, **kw):
        try:
            result = function(*args)
        except Exception as exc:  # noqa: BLE001 - as ThreadCall hands it on
            done(None, exc)
            return
        done(result, None)
    monkeypatch.setattr(llm_page, "background", synchronous)
    return tmp_path


@pytest.fixture
def sai(env, monkeypatch):
    sai = backend.SandboxAI()
    sai.asked, sai.secrets_set = [], []
    sai.answers = {("local", ("llm", "list", "--json")): (0, "[]", ""),
                   ("local", ("llm", "providers", "--json")): (0, json.dumps(PROVIDERS), "")}
    monkeypatch.setattr(sai, "hosts_supported", lambda: False)

    def host_run(name, *args, timeout=120):
        if args[:2] != ("llm", "status"):
            sai.asked.append((name, args))
        return sai.answers.get((name, args), (0, "", ""))
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(sai, "set_secret", lambda name, value, host="local": sai.secrets_set.append(
        (name, value) if host == "local" else (name, value, host)) or (0, "", ""))
    monkeypatch.setattr(sai, "secret_exists", lambda name, host="local": False)
    return sai


def server(name, provider, url, secret, **more):
    return {"name": name, "kind": "openai-compatible", "url": url, "api_key_secret": secret, "headers": {},
            "ca": None, "vpn": None, "model": None, "anthropic": provider != "mistral", "insecure_http": False,
            "models": [], "checked": None, "agents": ["opencode", "codex"], "provider": provider, **more}


# -- wizard_llm, without Qt ----------------------------------------------------------------------------------------

def test_the_providers_are_read_checked_and_an_older_sandbox_ai_is_told_to_update():
    found = WL.parse_providers(json.dumps(PROVIDERS + [{"id": "../x", "label": "bad"}, "text",
                                                       {"id": "mistral2", "label": "x\x1b[2J", "agents": {
                                                           "claude": {"status": "maybe"}, "nope": {"status": "ok"}}}]))
    assert [p["id"] for p in found] == ["openrouter", "mistral", "melious", "mistral2"], "an invalid id is left out"
    assert found[1]["api_key_secret"] == "MISTRAL_API_KEY" and found[1]["anthropic"] is False
    assert found[1]["agents"]["claude"] == {"api": "messages", "status": "no", "note": MISTRAL_NOTE, "via": "native"}
    assert found[3]["label"] == "x\\x1b[2J" and found[3]["agents"] == {}, "printable; an unknown status or agent goes"
    with pytest.raises(ValueError):
        WL.parse_providers("[1")
    with pytest.raises(ValueError):
        WL.parse_providers("{}")
    with pytest.raises(WL.ProvidersTooOld) as old:
        WL.read_providers(lambda *argv, timeout=0: OLD_ANSWER)
    assert "0.2.72" in str(old.value)
    with pytest.raises(ValueError) as other:
        WL.read_providers(lambda *argv, timeout=0: (255, "", "ssh: connect to host x: timed out"))
    assert not isinstance(other.value, WL.ProvidersTooOld) and "timed out" in str(other.value)
    asked = []
    WL.read_providers(lambda *argv, timeout=0: asked.append(argv) or (0, json.dumps(PROVIDERS), ""))
    assert asked == [("llm", "providers", "--json")]


def test_the_agent_table_says_ok_note_or_cannot():
    mistral = WL.parse_providers(json.dumps(PROVIDERS))[1]
    rows = {agent: (api, status, words, note) for agent, api, status, words, note in WL.provider_rows(mistral)}
    assert rows["claude"] == ("Messages", "no", "cannot", MISTRAL_NOTE)
    assert rows["codex"][:3] == ("Responses", "note", "note") and rows["opencode"] == ("Chat Completions", "ok", "ok", "")
    assert list(rows) == list(AGENTS)


def test_the_providers_argv_fits_sandbox_ai_llm(sai):
    base = {"name": "my-mistral", "provider": "mistral", "url": "https://api.mistral.ai/v1",
            "preset_url": "https://api.mistral.ai/v1", "secret": "MISTRAL_API_KEY",
            "preset_secret": "MISTRAL_API_KEY", "kind": "openai-compatible", "anthropic": True}
    argv = WL.server_argv(base)
    assert argv == ["llm", "add", "my-mistral", "--provider", "mistral"], "the preset says the rest (not --anthropic)"
    args = parsed(sai, argv)
    assert (args.provider, args.name, args.url, args.api_key_secret, args.kind) == ("mistral", "my-mistral", None, None,
                                                                                   None)
    argv = WL.server_argv(dict(base, url="https://api.mistral.ai/openai/v1", secret="MY_KEY", model="mistral-large-latest",
                               vpn="home"))
    assert argv == ["llm", "add", "my-mistral", "--provider", "mistral", "--url", "https://api.mistral.ai/openai/v1",
                    "--model", "mistral-large-latest", "--vpn", "home", "--api-key-secret", "MY_KEY"]
    args = parsed(sai, argv)
    assert (args.url, args.api_key_secret, args.model) == ("https://api.mistral.ai/openai/v1", "MY_KEY",
                                                           "mistral-large-latest")
    for provider in WL.PROVIDER_NAMES:
        assert parsed(sai, WL.server_argv(dict(base, provider=provider))).provider == provider
    for bad in ("--replace", "Mistral", "x" * 40, ""):
        if bad:
            with pytest.raises(ValueError):
                WL.server_argv(dict(base, provider=bad))
    assert WL.server_argv(dict(base, provider="")) [:4] == ["llm", "add", "my-mistral", "--kind"], "none: as before"


def test_the_models_new_fields_are_kept_checked_and_shown():
    listing = [
        {"name": "a/tools", "size": None, "loaded": None, "details": "", "capabilities": ["text", "tools", "vision",
                                                                                     "reasoning"],
         "context": 200000, "max_output": 64000, "price_in": 3.0, "price_out": 15.0},
        {"name": "a/plain", "capabilities": ["text"], "context": 8192, "price_in": 0.0, "price_out": 0.075},
        {"name": "embed-1", "chat": False, "capabilities": ["embedding"], "max_output": -4, "price_in": "x"},
        {"name": "b/none"}]
    models = WL.parse_models(json.dumps(listing))
    assert models[0]["max_output"] == 64000 and models[0]["price_in"] == 3.0 and "chat" not in models[0]
    assert models[2]["chat"] is False and "max_output" not in models[2] and "price_in" not in models[2]
    cell = lambda model, key: WL.model_cell(model, key)[0]  # noqa: E731
    assert cell(models[0], "abilities") == "tools, vision, reasoning" and cell(models[0], "max_output") == "62k"
    assert cell(models[0], "price") == "3 / 15" and cell(models[1], "price") == "0 / 0.075"
    assert cell(models[2], "abilities") == "no chat" and cell(models[3], "abilities") == ""
    assert [key for key, _ in WL.model_columns(models)] == ["name", "context", "abilities", "max_output", "price"]
    assert [key for key, _ in WL.model_columns(models[3:])] == ["name"], "a column only where some model has a value"
    assert WL.no_tools(models[1], cloud=True) and not WL.no_tools(models[0], True)
    assert not WL.no_tools(models[3], cloud=True), "no capabilities listed: not known, not marked"
    assert not WL.no_tools(models[1], cloud=False), "a local server's list leaves out what it does not say"
    assert WL.not_chat(models[2]) and not WL.not_chat(models[0])


def test_the_model_choice_marks_models_without_tool_calling_and_says_why_claude_cannot_use_mistral():
    info = {"m-tools": {"name": "m-tools", "capabilities": ["text", "tools"]},
            "m-plain": {"name": "m-plain", "capabilities": ["text"]}, "m-unknown": {"name": "m-unknown"}}
    mistral = {"name": "mi", "kind": "openai-compatible", "provider": "mistral", "model": "m-tools",
               "models": list(info), "model_info": info, "agents": ["opencode", "codex"],
               "provider_agents": {"claude": {"api": "messages", "status": "no", "note": MISTRAL_NOTE}}}
    choices = WL.model_choices([mistral], "opencode")
    labels = {value: label for label, value, _ in choices}
    assert labels["mi:m-plain"].endswith(" - no tool calling")
    assert "tool calling" not in labels["mi:m-tools"] + labels["mi:m-unknown"]
    assert all(hint == "" for _, _, hint in choices[1:])
    claude = WL.model_choices([mistral], "claude")
    assert all(MISTRAL_NOTE in hint and hint.startswith("Mistral cannot be used with claude") for _, _, hint in claude[1:])
    local = dict(mistral, name="lo", provider=None, model_info=info)
    assert "tool calling" not in " ".join(label for label, _, _ in WL.model_choices([local], "opencode"))
    rows = {r["model"]: r for r in WL.picker_rows([mistral], "opencode")}
    assert rows["m-plain"]["no_tools"] and not rows["m-tools"]["no_tools"] and not rows["m-unknown"]["no_tools"]


def test_the_model_combo_marks_what_cannot_be_used_and_what_does_little(qapp, sai):
    """The Model choice beside the agent (the Board, the start form): Claude Code at Mistral is greyed with the
    provider's reason in its tooltip, a model without tool calling is marked in its label and says why."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QCheckBox, QComboBox
    from sandbox_ai_app import wizard
    info = {"m-tools": {"name": "m-tools", "capabilities": ["text", "tools"]},
            "m-plain": {"name": "m-plain", "capabilities": ["text"]}}
    mistral = {"name": "mi", "kind": "openai-compatible", "provider": "mistral", "model": "m-tools",
               "models": list(info), "model_info": info, "agents": ["opencode", "codex"],
               "provider_agents": {"claude": {"api": "messages", "status": "no", "note": MISTRAL_NOTE}}}
    combo, only = QComboBox(), QCheckBox()
    wizard.fill_model_combo(combo, only, [mistral], "opencode", sai)
    labels = {combo.itemData(i): combo.itemText(i) for i in range(combo.count())}
    assert labels["mi:m-plain"].endswith("no tool calling") and "tool calling" not in labels["mi:m-tools"]
    tip = lambda box, value: box.itemData(box.findData(value), Qt.ItemDataRole.ToolTipRole)  # noqa: E731
    assert "No tool calling" in tip(combo, "mi:m-plain") and "No tool calling" not in tip(combo, "mi:m-tools")
    claude, only2 = QComboBox(), QCheckBox()
    wizard.fill_model_combo(claude, only2, [mistral], "claude", sai)
    index = claude.findData("mi:m-tools")
    assert MISTRAL_NOTE in tip(claude, "mi:m-tools"), "the provider's reason, in the tooltip"
    assert not claude.model().item(index).flags() & Qt.ItemFlag.ItemIsEnabled, "greyed: it cannot be chosen"


def test_the_servers_of_the_board_read_each_hosts_provider_matrix_once(sai, monkeypatch):
    sai.answers[("local", ("llm", "providers", "--json"))] = (0, json.dumps(PROVIDERS), "")
    endpoints = [server("mi", "mistral", "https://api.mistral.ai/v1", "MISTRAL_API_KEY"),
                 server("lo", None, "http://127.0.0.1:1234", None)]
    monkeypatch.setattr(sai, "host_llm_models", lambda host, name, timeout=60: [{"name": "m"}])
    found = {e["name"]: e for e in sai.host_llm_servers("local", endpoints=endpoints)}
    assert found["mi"]["provider_agents"]["claude"]["status"] == "no" and "provider_agents" not in found["lo"]
    assert [a for a in sai.asked if a[1][:2] == ("llm", "providers")] == [("local", ("llm", "providers", "--json"))]
    sai.asked.clear()
    sai.host_llm_servers("local", endpoints=[endpoints[1]])
    assert sai.asked == [], "no provider server: nothing asked"
    sai.answers[("local", ("llm", "providers", "--json"))] = OLD_ANSWER
    assert "provider_agents" not in sai.host_llm_servers("local", endpoints=[endpoints[0]])[0], "an older one: general words"


# -- the dialog and the page ----------------------------------------------------------------------------------------

def open_add(page, monkeypatch, steps):
    """The Add… dialog, STEPS(dialog) as what the human does; returns the dialog."""
    from PySide6.QtWidgets import QDialog
    seen = []

    def run(dialog):
        seen.append(dialog)
        return QDialog.DialogCode.Accepted if steps(dialog) is None else steps(dialog)
    monkeypatch.setattr(llm_page.LlmDialog, "exec", run)
    page.add_button.click()
    return seen[0]


def test_choosing_a_provider_fills_the_form_and_adds_it_with_provider_the_key_through_the_secret_flow(
        qapp, sai, monkeypatch):
    page = llm_page.LlmPage(sai)
    page.show()
    sai.asked.clear()
    shown = {}

    def human(dialog):
        assert [dialog.provider.itemData(i) for i in range(dialog.provider.count())] == [
            "", "openrouter", "mistral", "melious"], "next to the manual entry"
        assert dialog.form.isRowVisible(dialog.provider) and not dialog.form.isRowVisible(dialog.provider_box)
        dialog.provider.setCurrentIndex(dialog.provider.findData("mistral"))
        assert sai.asked == [("local", ("llm", "providers", "--json"))], "read when one is chosen, in the background"
        assert dialog.kind.currentData() == "openai-compatible" and not dialog.kind.isEnabled()
        assert dialog.url.text() == "https://api.mistral.ai/v1" and dialog.secret.text() == "MISTRAL_API_KEY"
        assert dialog.name.text() == "mistral" and dialog.model.placeholderText() == "mistral-large-latest"
        assert dialog.anthropic.isEnabled() is False and dialog.anthropic.isChecked() is False
        assert dialog.form.isRowVisible(dialog.provider_box)
        assert "French company" in dialog.provider_note.text() and "docs.example.org/mistral" in dialog.provider_note.text()
        table = dialog.provider_table
        rows = {table.item(r, 0).text(): [table.item(r, c).text() for c in range(3)] for r in range(table.rowCount())}
        assert rows["claude"] == ["claude", "Messages", "cannot"] and rows["codex"][2] == "note"
        assert rows["opencode"] == ["opencode", "Chat Completions", "ok"] and len(rows) == len(AGENTS)
        assert table.item(0, 2).toolTip() == widgets.safe_tooltip(MISTRAL_NOTE), "the note: its tooltip, escaped"
        assert table.item(rows and list(rows).index("opencode"), 2).toolTip() == ""
        shown["red"] = table.item(0, 2).foreground().color() == QColor(theme.color("bad"))
        dialog.model.setText("mistral-large-latest")
        dialog.value.setText(KEY)
        return None
    open_add(page, monkeypatch, human)
    assert shown["red"], "cannot is in the theme's red, a note in its warning colour"
    add = ("llm", "add", "mistral", "--provider", "mistral", "--model", "mistral-large-latest")
    assert ("local", add) in sai.asked, "the preset says the kind, URL and secret: only --provider goes"
    assert sai.secrets_set == [("MISTRAL_API_KEY", KEY)], "the key is kept as a secret once llm add took the server"
    assert KEY not in json.dumps(sai.asked), "never in an argv"
    assert ("local", ("llm", "check", "mistral")) in sai.asked, "then checked: the key, the listing, the notes"
    args = parsed(sai, list(add))
    assert (args.provider, args.model, args.kind, args.url) == ("mistral", "mistral-large-latest", None, None)
    page.close()
    page.deleteLater()


def test_a_url_or_secret_of_your_own_goes_along_and_the_other_choices_leave_the_form_alone(qapp, sai, monkeypatch):
    page = llm_page.LlmPage(sai)
    page.show()
    sai.asked.clear()

    def human(dialog):
        dialog.provider.setCurrentIndex(dialog.provider.findData("openrouter"))
        assert dialog.anthropic.isChecked() and not dialog.anthropic.isEnabled(), "OpenRouter has the Messages API"
        dialog.provider.setCurrentIndex(dialog.provider.findData("melious"))
        assert dialog.url.text() == "https://api.melious.ai/v1" and dialog.secret.text() == "MELIOUS_API_KEY", \
            "another provider replaces the preset's values, not what was typed"
        dialog.url.setText("https://api.melious.ai/v1/")
        dialog.secret.setText("MY_MELIOUS")
        dialog.provider.setCurrentIndex(dialog.provider.findData(""))
        assert dialog.kind.isEnabled() and dialog.anthropic.isEnabled() and not dialog.form.isRowVisible(dialog.provider_box)
        assert dialog.url.text() == "https://api.melious.ai/v1/", "what was typed stays"
        dialog.provider.setCurrentIndex(dialog.provider.findData("melious"))
        dialog.name.setText("eu")
        dialog.url.setText("https://api.melious.ai/v2")
        return None
    open_add(page, monkeypatch, human)
    add = ("llm", "add", "eu", "--provider", "melious", "--url", "https://api.melious.ai/v2", "--api-key-secret",
           "MY_MELIOUS")
    assert ("local", add) in sai.asked
    assert [a for a in sai.asked if a[1][:2] == ("llm", "providers")] == [("local", ("llm", "providers", "--json"))], \
        "read once for the dialog, however often the choice changes"
    assert parsed(sai, list(add)).api_key_secret == "MY_MELIOUS"
    page.close()
    page.deleteLater()


def test_an_older_sandbox_ai_is_told_to_update_and_nothing_is_added(qapp, sai, monkeypatch):
    sai.answers[("local", ("llm", "providers", "--json"))] = OLD_ANSWER
    page = llm_page.LlmPage(sai)
    page.show()
    sai.asked.clear()
    seen = {}

    def human(dialog):
        dialog.provider.setCurrentIndex(dialog.provider.findData("mistral"))
        seen["note"] = dialog.provider_note.text()
        seen["bad"] = dialog.provider_note.styleSheet()
        dialog.value.setText(KEY)
        return None
    dialog = open_add(page, monkeypatch, human)
    assert "0.2.72" in seen["note"] and theme.color("bad") in seen["bad"]
    assert not [a for a in sai.asked if a[1][:2] == ("llm", "add")] and sai.secrets_set == []
    assert not dialog.saved and "0.2.72" in dialog.note.text(), "the dialog stays open with the reason"
    page.close()
    page.deleteLater()


def test_the_list_names_the_provider_and_the_models_show_its_fields(qapp, sai):
    sai.answers[("local", ("llm", "list", "--json"))] = (0, json.dumps([
        server("or", "openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
        server("lm", None, "http://192.168.1.20:1234", None, kind="lmstudio")]), "")
    models = [{"name": "a/tools", "size": None, "loaded": None, "details": "", "capabilities": ["text", "tools", "vision"],
               "context": 200000, "max_output": 64000, "price_in": 3.0, "price_out": 15.0},
              {"name": "a/plain", "size": None, "loaded": None, "details": "", "capabilities": ["text"],
               "context": 8192, "price_in": 0.1, "price_out": 0.2},
              {"name": "embed-1", "size": None, "loaded": None, "details": "", "capabilities": ["embedding"],
               "chat": False}]
    sai.answers[("local", ("llm", "models", "or", "--sort", "loaded", "--json"))] = (0, json.dumps(models), "")
    page = llm_page.LlmPage(sai)
    page.show()
    headers = [page.servers.horizontalHeaderItem(c).text() for c in range(page.servers.columnCount())]
    column = headers.index("Provider")
    names = {page.servers.item(r, 0).text(): page.servers.item(r, column).text() for r in range(2)}
    assert names == {"or": "OpenRouter", "lm": ""}
    page.servers.selectRow([page.servers.item(r, 0).text() for r in range(2)].index("or"))
    page.models_button.click()
    titles = [page.model_table.horizontalHeaderItem(c).text() for c in range(page.model_table.columnCount())]
    assert titles[:5] == ["Name", "Context", "Abilities", "Max output", "USD per M tokens (in / out)"], titles
    rows = {page.model_table.item(r, 0).text(): r for r in range(3)}
    table = page.model_table
    text = lambda name, key: table.item(rows[name], titles.index(key)).text()  # noqa: E731
    assert text("a/tools", "Abilities") == "tools, vision" and text("a/tools", "Context") == "195k"
    assert text("a/tools", "Max output") == "62k" and text("a/tools", "USD per M tokens (in / out)") == "3 / 15"
    assert text("embed-1", "Abilities") == "no chat"
    grey, amber = QColor(theme.color("muted")), QColor(theme.color("warn"))
    assert table.item(rows["embed-1"], 0).foreground().color() == grey, "a model that takes no chat is greyed"
    assert table.item(rows["a/plain"], 0).foreground().color() == amber, "no tool calling: marked"
    assert "takes no chat completions" in table.item(rows["embed-1"], 0).toolTip()
    assert "tool calls" in table.item(rows["a/plain"], 0).toolTip()
    assert "Greyed (they take no chat, no agent can use them): 1" in page.models_title.text()
    table.selectRow(rows["embed-1"])
    assert not page.default_button.isEnabled() and "no chat" in page.default_button.toolTip(), \
        "no agent can use it: never the default"
    table.selectRow(rows["a/tools"])
    assert page.default_button.isEnabled()
    page.close()
    page.deleteLater()


def test_a_local_servers_models_keep_their_columns(qapp, sai):
    sai.answers[("local", ("llm", "list", "--json"))] = (0, json.dumps([
        server("lm", None, "http://192.168.1.20:1234", None, kind="lmstudio")]), "")
    sai.answers[("local", ("llm", "models", "lm", "--sort", "loaded", "--json"))] = (0, json.dumps(
        [{"name": "q", "size": 4_500_000_000, "loaded": True, "details": ""}]), "")
    page = llm_page.LlmPage(sai)
    page.show()
    page.servers.selectRow(0)
    page.models_button.click()
    assert [page.model_table.horizontalHeaderItem(c).text() for c in range(page.model_table.columnCount())] == [
        "Name", "Loaded", "Size", "Support"], "no provider field: no new column"
    page.close()
    page.deleteLater()
