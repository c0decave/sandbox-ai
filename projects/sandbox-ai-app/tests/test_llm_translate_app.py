"""API translation in the app (sandbox-ai 0.2.78: `llm add|set --translate auto|always|never`, `--llm-translate` per
start): the LLM server dialog's field (Add and Edit, with its help), the start form's LLM part, and a provider's matrix
that says "via translation" where the connection proxy makes an agent work - never "cannot" for it. Every argv is also
parsed with sandbox-ai's own argparse, so the app cannot drift from the CLI's options."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_llm_page import LOCAL_SERVER, env, parsed, sai  # noqa: E402,F401 - the page's fixtures and parser
from sandbox_ai_app import backend, board as B, i18n, labels, llm_page, widgets, wizard_llm as WL  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
ROOT = Path(os.environ.get("SANDBOX_AI_HOME") or Path(__file__).resolve().parents[3])
QCN = "qwen/qwen3-coder-next"


# --- the arguments ------------------------------------------------------------------------------------------------

def fields(**more):
    return {"name": "box", "kind": "lmstudio", "url": "http://192.168.1.20:1234", "model": "", "vpn": "", "secret": "",
            "anthropic": False, "headers": "", "ca": "", "insecure": False, "replace": False, **more}


def test_a_new_server_carries_the_choice_only_when_it_differs_from_the_default():
    assert "--translate" not in WL.server_argv(fields())
    assert "--translate" not in WL.server_argv(fields(translate="auto"))
    assert WL.server_argv(fields(translate="always"))[-2:] == ["--translate", "always"]
    assert WL.server_argv(fields(translate="never"))[-2:] == ["--translate", "never"]


def test_an_edited_server_always_says_it_so_that_automatic_takes_an_earlier_choice_back():
    """`llm add --replace` keeps what it is not told: "always" stays unless --translate auto says otherwise."""
    argv = WL.server_argv(fields(translate="auto", replace=True))
    assert argv[argv.index("--translate") + 1] == "auto" and "--replace" in argv
    assert "--translate" not in WL.server_argv(fields(replace=True)), "no field, nothing said (an older caller)"


def test_a_choice_that_is_none_of_the_three_is_refused():
    with pytest.raises(ValueError, match="automatic, always or never"):
        WL.server_argv(fields(translate="sometimes"))
    with pytest.raises(ValueError):
        WL.server_argv(fields(translate="--evil"))


def test_the_arguments_are_the_clis_own(sai):
    for choice in ("always", "never"):
        args = parsed(sai, WL.server_argv(fields(translate=choice)))
        assert args.command == "add" and args.translate == choice
    args = parsed(sai, WL.server_argv(fields(translate="auto", replace=True)))
    assert args.translate == "auto" and args.replace is True


def test_an_existing_server_shows_its_translate_and_a_change_is_said():
    view = {"name": "box", "kind": "lmstudio", "url": "http://x:1", "translate": "always"}
    assert WL.fields_of(view)["translate"] == "always"
    assert WL.fields_of({**view, "translate": "bogus"})["translate"] == "auto"
    assert WL.fields_of({"name": "box", "kind": "ollama", "url": "http://x:1"})["translate"] == "auto"
    old, new = WL.fields_of(view), {**WL.fields_of(view), "translate": "never"}
    assert [line for line in WL.changes(old, new) if "translation" in line] == ["API translation: always → never"]
    assert WL.changes(old, dict(old)) == []


# --- the dialog -----------------------------------------------------------------------------------------------------

def test_the_dialog_has_the_field_with_its_help_and_gives_the_choice_back(qapp, sai):
    dialog = llm_page.LlmDialog(None, "local", sai=sai, host="local")
    assert [dialog.translate.itemData(i) for i in range(dialog.translate.count())] == ["auto", "always", "never"]
    assert dialog.translate.currentData() == "auto" and dialog.request()[0]["translate"] == "auto"
    assert "Automatic" in dialog.translate.itemText(0) and dialog.translate.accessibleName() == "API translation"
    assert "--llm-translate" in dialog.translate.toolTip() and "Chat Completions" in dialog.translate.toolTip()
    dialog.translate.setCurrentIndex(dialog.translate.findData("never"))
    assert dialog.request()[0]["translate"] == "never"
    dialog.deleteLater()


def test_an_edited_server_opens_with_its_choice_and_saves_a_change(qapp, sai):
    existing = WL.fields_of({**LOCAL_SERVER, "translate": "always"})
    dialog = llm_page.LlmDialog(None, "local", existing=existing, sai=sai, host="local")
    assert dialog.translate.currentData() == "always"
    fields_ = dialog.request()[0]
    assert fields_["translate"] == "always" and fields_["replace"] is True
    assert WL.changes(existing, fields_) == []
    dialog.translate.setCurrentIndex(dialog.translate.findData("auto"))
    again = dialog.request()[0]
    argv = llm_page.add_argv(again)
    assert argv[argv.index("--translate") + 1] == "auto" and WL.changes(existing, again) == [
        "API translation: always → auto"]
    dialog.deleteLater()


def test_saving_a_choice_goes_to_the_cli(qapp, sai, monkeypatch):
    from PySide6.QtWidgets import QDialog
    page = llm_page.LlmPage(sai)
    page.show()

    def run(dialog):
        dialog.name.setText("lm2")
        dialog.kind.setCurrentIndex(dialog.kind.findData("lmstudio"))
        dialog.url.setText("http://192.168.1.21:1234")
        dialog.translate.setCurrentIndex(dialog.translate.findData("always"))
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(llm_page.LlmDialog, "exec", run)
    sai.asked.clear()
    page.add_button.click()
    add = ("llm", "add", "lm2", "--kind", "lmstudio", "--url", "http://192.168.1.21:1234", "--translate", "always")
    assert sai.asked[0] == ("local", add)
    assert parsed(sai, list(add)).translate == "always"
    page.close()
    page.deleteLater()


# --- a provider's matrix ---------------------------------------------------------------------------------------------

MATRIX = [{"id": "mistral", "label": "Mistral", "url": "https://api.mistral.ai/v1", "anthropic": False,
           "api_key_secret": "MISTRAL_API_KEY", "key_prefix": None, "example_model": "mistral-large-latest",
           "docs": "https://docs.mistral.ai/api/", "data": "French company.",
           "agents": {"claude": {"api": "messages", "status": "ok", "note": "", "via": "translation"},
                      "codex": {"api": "responses", "status": "note", "note": "a note", "via": "translation"},
                      "opencode": {"api": "chat", "status": "ok", "note": "", "via": "native"},
                      "goose": {"api": "chat", "status": "no", "note": "it does not", "via": "native"},
                      "pi": {"api": "chat", "status": "ok", "note": ""}}}]


def test_a_translated_agent_works_via_translation_and_only_what_no_help_helps_is_cannot():
    [provider] = WL.parse_providers(json.dumps(MATRIX))
    assert provider["agents"]["claude"]["via"] == "translation" and provider["agents"]["pi"]["via"] == "native"
    words = {agent: text for agent, _, _, text, _ in WL.provider_rows(provider)}
    assert words == {"claude": "via translation", "codex": "note, via translation", "opencode": "ok",
                     "goose": "cannot", "pi": "ok"}
    assert [(agent, status) for agent, _, status, _, _ in WL.provider_rows(provider)][0] == ("claude", "ok")
    # a host's answer is untrusted: any other value of "via" is native
    bogus = json.loads(json.dumps(MATRIX))
    bogus[0]["agents"]["claude"]["via"] = "\x1b[31mtranslation"
    assert WL.parse_providers(json.dumps(bogus))[0]["agents"]["claude"]["via"] == "native"


def test_the_words_are_in_every_language():
    for key in ("works|via translation", "works|note, via translation", "translate|Automatic", "translate|Always",
                "translate|Never", "API translation", WL.TRANSLATE_HELP, "The API translation is automatic, always or "
                "never."):
        assert i18n.TEXTS[key]["de"], key
    from sandbox_ai_app.lang import fi, pl
    for table in (pl.TEXTS, fi.TEXTS):
        for key in ("works|via translation", "works|note, via translation", "API translation", WL.TRANSLATE_HELP):
            assert table.get(key), key


# --- the start form's LLM part -----------------------------------------------------------------------------------------

@pytest.fixture
def page(qapp, env, monkeypatch):
    from sandbox_ai_app.board_view import BoardPage
    sai = backend.SandboxAI()
    assert sai.module("llm").main(["add", "studio", "--kind", "lmstudio", "--url", "http://127.0.0.1:9", "--model",
                                   QCN], out=lambda line: None) == 0
    view = BoardPage(sai, lambda *a, **kw: None, lambda: {"board_grid": 20})
    view.llm_servers = [{"name": "studio", "kind": "lmstudio", "model": QCN, "models": [QCN], "params": {},
                         "loop_guard_own": {}}]
    yield view
    view.deleteLater()


def dry_run(agent, argv):
    done = subprocess.run([str(ROOT / "sandbox-ai"), agent, *argv, "--dry-run"], capture_output=True, text=True,
                          timeout=120, env={**os.environ, "SANDBOX_AI_LLM_NO_CONTEXT_FETCH": "1"})
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_the_llm_part_has_the_choice_and_the_real_launcher_takes_it(page):
    assert "--llm-translate" in B.KINDS["llm"].options and "--llm-translate" in labels.OPTION_LABELS
    assert labels.OPTION_LABELS["--llm-translate"][1].startswith("API-Übersetzung")
    B.switch_agent(page.board.first("agent").props, "claude")
    page.choose_llm_server({"name": "studio", "model": QCN, "only": True})
    page.inspect(page.board.first("llm"))
    page.set_prop(page.board.first("llm").id, "--llm-translate", "always")
    argv = B.to_argv(page.sai, page.board)
    assert argv[argv.index("--llm-translate") + 1] == "always"
    plan = dry_run("claude", argv)
    assert plan["llm"]["translation"] == {"api": "anthropic-messages", "to": "openai-chat", "policy": "always"}
    again = B.from_argv(page.sai, "claude", argv)
    assert again.first("llm").props.get("--llm-translate") == "always", "back from the command line (a project file)"
    for text in ("API translation for this start (auto, always, never)",):
        assert labels.OPTION_LABELS["--llm-translate"][0] == text
