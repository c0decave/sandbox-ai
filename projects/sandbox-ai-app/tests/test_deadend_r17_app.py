"""Dead-end round R17 (the app's pages B, pass 2): what the pages refused or said to do elsewhere, now offered in place.

- Kits: Add skill of a name the kit has already - "remove it first: sandbox-ai kits remove-skill" - now one question,
  then `kits add-skill --replace` (end to end with the real sandbox-ai kits).
- Kits with an older sandbox-ai beside the app (R14's O2): its Update button beside the line that says so.
"""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, kits_page, widgets  # noqa: E402

from test_projects import env, project, window  # noqa: E402,F401 - shared fixtures

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def wait(qapp, window):
    from conftest import wait_until
    return lambda condition, timeout=20.0: wait_until(qapp, lambda: condition() and not window.kits.task.running,
                                                      timeout)


def skill(root, text):
    folder = root / "demo"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(f"---\nname: demo\ndescription: {text}\n---\n")
    return folder


def test_add_skill_of_a_name_the_kit_has_asks_and_replaces_it(window, env, wait, monkeypatch, tmp_path):
    sai = window.sai
    if not sai.has_kits_command():
        pytest.skip("this sandbox-ai has no kits command")
    assert sai.kit_command("new", "e2e", options=["--agent=claude"])[0] == 0
    assert sai.kit_command("add-skill", "e2e", str(skill(tmp_path / "one", "old")))[0] == 0
    page = window.kits
    page.refresh()
    assert wait(lambda: widgets.find_row(page.table, "user:e2e") >= 0)
    page.table.selectRow(widgets.find_row(page.table, "user:e2e"))
    newer = skill(tmp_path / "two", "new")
    monkeypatch.setattr(kits_page.RC, "choose_folder", lambda *a, **k: str(newer))
    widgets.SHOWN.clear()
    page.add_skill()
    copied = env / "data" / "sandbox-ai" / "kits" / "e2e" / "claude" / "skills" / "demo" / "SKILL.md"
    assert wait(lambda: "new" in copied.read_text(), 30), page.message.text()
    asked = [text for _title, text, _details in widgets.SHOWN if "replace it" in str(text)]
    assert asked and "demo" in asked[0], widgets.SHOWN
    assert "remove-skill" not in page.message.text() and "replaced" in page.message.text(), page.message.text()


def test_add_skill_declined_keeps_the_old_one_and_says_so(window, env, wait, monkeypatch, tmp_path):
    sai = window.sai
    if not sai.has_kits_command():
        pytest.skip("this sandbox-ai has no kits command")
    assert sai.kit_command("new", "e2e", options=["--agent=claude"])[0] == 0
    assert sai.kit_command("add-skill", "e2e", str(skill(tmp_path / "one", "old")))[0] == 0
    page = window.kits
    page.refresh()
    assert wait(lambda: widgets.find_row(page.table, "user:e2e") >= 0)
    page.table.selectRow(widgets.find_row(page.table, "user:e2e"))
    monkeypatch.setattr(kits_page.RC, "choose_folder", lambda *a, **k: str(skill(tmp_path / "two", "new")))
    monkeypatch.setattr(widgets, "confirm", lambda parent, title, text, accept, *a, **k: accept != "Replace")
    page.add_skill()
    assert wait(lambda: "Not replaced" in page.message.text(), 30), page.message.text()
    copied = env / "data" / "sandbox-ai" / "kits" / "e2e" / "claude" / "skills" / "demo" / "SKILL.md"
    assert "old" in copied.read_text()


def test_kits_with_an_older_sandbox_ai_offer_its_update_beside_the_line(window, monkeypatch, qapp):
    from conftest import wait_until
    monkeypatch.setattr(window.sai, "has_kits_command", lambda: False)
    monkeypatch.setattr(window.sai, "has_marketplaces", lambda: False)
    page = window.kits
    page.refresh()
    wait_until(qapp, lambda: "no kits command" in page.summary.text(), 5)
    offered = [b for b in page.findChildren(QtWidgets.QPushButton)
               if b.text() == "Update sandbox-ai" and b.isVisibleTo(page) and b.isEnabled()]
    assert offered, "the update is a button beside the line, never only words to copy"


# -- LLM servers › Models on the server… › Load…: a model Ollama has not got is pulled after one question --

def test_load_of_a_model_ollama_lacks_offers_the_pull_and_loads_it(qapp, monkeypatch, tmp_path):
    import json
    import test_llm_loaded_ui as T
    from sandbox_ai_app import llm_loaded_view as LLV
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
        monkeypatch.setenv(name, str(tmp_path / sub))
        (tmp_path / sub).mkdir(exist_ok=True)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    sai = T.sai.__wrapped__(None, monkeypatch)
    sai.answers[("local", ("llm", "list", "--json"))] = (0, json.dumps([dict(T.SERVER, kind="ollama")]), "")
    sai.answers[("local", ("llm", "loaded", "lm", "--json"))] = (0, json.dumps(dict(T.LOADED, kind="ollama",
                                                                                      instances=[], used_by={})), "")
    sai.answers[("local", ("llm", "load", "lm", "big-70b"))] = (
        1, "", "sandbox-ai llm: Ollama has no model big-70b (ollama pull big-70b on the server first, or: sandbox-ai "
               "llm load lm big-70b --pull)")
    page = T.page_of(sai)
    page.refresh()

    def form(dialog):
        dialog.model.setCurrentIndex(dialog.model.findData("big-70b"))
        dialog.accept()
        assert dialog.saved, dialog.message.text()
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(LLV.LoadDialog, "exec", form)
    T.open_dialog(page, monkeypatch, lambda dialog: dialog.load_button.click())
    loads = [args for _, args in T.commands(sai, "load")]
    assert loads == [("llm", "load", "lm", "big-70b"), ("llm", "load", "lm", "big-70b", "--pull")], loads
    assert any("pull it on the server" in str(text) for _t, text, _d in widgets.SHOWN), widgets.SHOWN
    assert T.parsed(sai, list(loads[1])).pull is True
    page.close()


def test_load_of_a_model_ollama_lacks_declined_says_it_was_not_loaded(qapp, monkeypatch, tmp_path):
    import json
    import test_llm_loaded_ui as T
    from sandbox_ai_app import llm_loaded_view as LLV
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
        monkeypatch.setenv(name, str(tmp_path / sub))
        (tmp_path / sub).mkdir(exist_ok=True)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    monkeypatch.setattr(widgets, "SHOWN", [])
    sai = T.sai.__wrapped__(None, monkeypatch)
    sai.answers[("local", ("llm", "list", "--json"))] = (0, json.dumps([dict(T.SERVER, kind="ollama")]), "")
    sai.answers[("local", ("llm", "loaded", "lm", "--json"))] = (0, json.dumps(dict(T.LOADED, kind="ollama",
                                                                                      instances=[], used_by={})), "")
    sai.answers[("local", ("llm", "load", "lm", "big-70b"))] = (1, "", "sandbox-ai llm: Ollama has no model big-70b")
    page = T.page_of(sai)
    page.refresh()

    def form(dialog):
        dialog.model.setCurrentIndex(dialog.model.findData("big-70b"))
        dialog.accept()
        assert not dialog.saved and "has no model big-70b" in dialog.message.text()
        return QtWidgets.QDialog.DialogCode.Rejected
    monkeypatch.setattr(LLV.LoadDialog, "exec", form)
    T.open_dialog(page, monkeypatch, lambda dialog: dialog.load_button.click())
    assert [args for _, args in T.commands(sai, "load")] == [("llm", "load", "lm", "big-70b")]
    page.close()


# -- Browser: Chromium's sandbox gets no namespaces - the setting that works without it switched on in place --

def test_browser_without_chromiums_sandbox_offers_the_switch_and_restarts(window, monkeypatch):
    from sandbox_ai_app import chromium, web_browser as W
    restarts = []
    monkeypatch.setattr(window, "restart_app", lambda: restarts.append(True))
    widgets.SHOWN.clear()
    W.open_browser(parent=window, check=lambda: chromium.Probe(False, True, "ENOSPC", "x"))
    asked = [text for _title, text, _details in widgets.SHOWN if "without Chromium's sandbox" in str(text)]
    assert asked and "ENOSPC" in asked[0] and "Settings ›" not in asked[0], widgets.SHOWN
    assert backend.setting(chromium.SETTING, window.sai.settings()) is True and restarts == [True]


def test_browser_without_chromiums_sandbox_declined_changes_nothing(window, monkeypatch):
    from sandbox_ai_app import chromium, web_browser as W
    restarts = []
    monkeypatch.setattr(window, "restart_app", lambda: restarts.append(True))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    W.open_browser(parent=window, check=lambda: chromium.Probe(False, True, "EPERM", "x"))
    assert not backend.setting(chromium.SETTING, window.sai.settings()) and not restarts


# -- Files of another window (the Operator window's): ssh in a terminal tab of the main window --

def test_files_page_of_another_window_opens_its_ssh_in_the_main_windows_tab(window, monkeypatch):
    from sandbox_ai_app.files_page import FilesPage
    tabs = []
    monkeypatch.setattr(window, "in_terminal", lambda argv, title, *a, **k: tabs.append((argv, title)) or True)
    monkeypatch.setattr(window.sai, "in_terminal", lambda *a, **k: None)  # (no terminal emulator either)
    other = QtWidgets.QWidget()  # a window of its own, without terminal tabs
    page = FilesPage(window.sai, lambda: [])
    QtWidgets.QVBoxLayout(other).addWidget(page)
    assert page.open_terminal(["ssh", "-tt", "u@host"], "u@host")
    assert tabs == [(["ssh", "-tt", "u@host"], "ssh u@host")]
    assert "Run this in a terminal" not in page.message.text()
    other.deleteLater()


# -- Credentials › Agent logins › Claude setup token…: none at hand - made in a terminal tab, then kept --

def test_setup_token_made_in_a_terminal_tab_and_said_kept(window, monkeypatch, qapp):
    import json
    from conftest import wait_until
    from sandbox_ai_app import session_login_switch as SLS
    tabs = []

    def in_terminal(argv, title, *a, ended=None, **k):
        tabs.append((argv, title))
        ended(0)
        return True
    monkeypatch.setattr(window, "in_terminal", in_terminal)
    status = {"claude_setup_token": None}
    real = window.sai.host_run
    monkeypatch.setattr(window.sai, "host_run", lambda host, *args, **kw: (0, json.dumps(status), "")
                        if args[:2] == ("login", "--status") else real(host, *args, **kw))

    def chosen(dialog):
        assert dialog.make_button.text() == "Make one now…"
        status["claude_setup_token"] = {"fingerprint": "0123abcd", "stored": "2026-12-29T10:00:00Z"}
        dialog.make_button.click()
        return dialog.result()
    monkeypatch.setattr(SLS.TokenDialog, "exec", chosen)
    page = window.credentials
    page.keep_setup_token()
    assert wait_until(qapp, lambda: "0123abcd" in page.logins_message.text(), 10), page.logins_message.text()
    argv, title = tabs[0]
    assert argv[-4:] == ["login", "claude", "--setup-token", "--make"] and title == "Claude setup token"


def test_setup_token_made_on_a_host_runs_there(window, monkeypatch):
    from sandbox_ai_app import session_login_switch as SLS
    tabs = []
    monkeypatch.setattr(window, "in_terminal", lambda argv, title, *a, **k: tabs.append(argv) or True)
    monkeypatch.setattr(window.sai, "host_terminal", lambda host, *args, **kw: ["ssh", "-tt", host, "sandbox-ai", *args])
    assert SLS.make_token(window.credentials, window.sai, "nas")
    assert tabs == [["ssh", "-tt", "nas", "sandbox-ai", "login", "claude", "--setup-token", "--make"]]


def test_setup_token_made_over_a_kept_one_asks_first(window, monkeypatch):
    """--make replaces the one kept there: asked (No first) unless keep_token's own question was answered."""
    from sandbox_ai_app import session_login_switch as SLS
    tabs, asked = [], []
    monkeypatch.setattr(window, "in_terminal", lambda argv, title, *a, **k: tabs.append(argv) or True)
    monkeypatch.setattr(window.sai, "host_terminal", lambda host, *args, **kw: ["ssh", "-tt", host, "sandbox-ai", *args])
    monkeypatch.setattr(widgets, "confirm", lambda parent, title, text, accept, *a, **k: asked.append(text) and False)
    kept = {"fingerprint": "0123abcd"}
    assert not SLS.make_token(window.credentials, window.sai, "nas", kept=kept)
    assert tabs == [] and len(asked) == 1 and "0123abcd" in asked[0] and "replace it?" in asked[0], asked
    assert SLS.make_token(window.credentials, window.sai, "nas", kept=kept, asked=True) and len(asked) == 1
    assert tabs == [["ssh", "-tt", "nas", "sandbox-ai", "login", "claude", "--setup-token", "--make"]]


# -- Credentials › Git logins › Edit…: its server moved onto one that has a login - replaced after one question --

def test_git_login_moved_onto_a_server_with_a_login_asks_and_replaces_it(window, monkeypatch, qapp):
    import json
    from conftest import wait_until
    from sandbox_ai_app import credentials_page as CP
    sai = window.sai
    for url, secret in (("https://git.example.org", "OLD"), ("https://nas.example.org", "NEW")):
        assert sai.call("git-logins", "add", url, "--secret", secret, timeout=60)[0] == 0
    box = window.credentials.git
    window.credentials.refresh()
    assert wait_until(qapp, lambda: len(box.entries) == 2, 20)
    box.list.selectRow(next(r for r in range(box.list.rowCount()) if "nas" in box.list.item(r, 0).text()))

    class Dialog:
        def __init__(self, *a, **k):
            pass

        def restore(self, values):
            pass

        def exec(self):
            return QtWidgets.QDialog.DialogCode.Accepted

        def values(self):
            return {"url": "https://git.example.org", "user": "x-access-token", "secret": "NEW", "value": ""}

        def forget_value(self):
            pass
    monkeypatch.setattr(CP, "LoginDialog", Dialog)
    widgets.SHOWN.clear()
    box.edit()
    listed = lambda: json.loads(sai.call("git-logins", "list", "--json", timeout=60)[1] or "[]")  # noqa: E731
    assert wait_until(qapp, lambda: [e["secret"] for e in listed()] == ["NEW"], 20), box.message.text()
    assert any("is there already" in str(text) for _t, text, _d in widgets.SHOWN), widgets.SHOWN
