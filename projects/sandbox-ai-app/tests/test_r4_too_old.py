"""A host that is too old is named and updated wherever its answer is met (dead-end audit r4 P3, P4, P5).

P3: the Prompts page of a host said "This sandbox-ai has no prompt library yet …" with "Update sandbox-ai" - this
machine, which has the library. P4: a host that does not know a command answered with argparse's usage ("usage:
sandbox-ai [-h] … invalid choice: 'team' (choose from …)") and the Teams page, the VPN box and the Secrets backend
line showed it raw, no update: SandboxAI.host_run now recognises that answer for every caller. P5: eleven
old-version texts said neither "yet" nor "update it" and were outside the too-old net."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QHBoxLayout, QWidget  # noqa: E402

from sandbox_ai_app import backend, i18n, prompts_page, too_old_texts, update_offer, widgets  # noqa: E402
from test_prompts_page import env, synchronous  # noqa: E402,F401

USAGE = ("usage: sandbox-ai [-h] [--version] COMMAND ...\nsandbox-ai: error: argument command: invalid choice: "
         "'{command}' (choose from 'claude', 'codex', 'list', 'hosts', 'images')\n")


@pytest.fixture
def sai(env, monkeypatch):  # noqa: F811
    one = backend.SandboxAI()
    monkeypatch.setattr(one, "host_entries", lambda: [{"name": "local", "kind": "local"},
                                                      {"name": "h1", "kind": "ssh", "ssh": "admin@192.0.2.10"}])
    real = one.host_run_raw
    one.asked = []

    def raw(name, *args, timeout=120, input=None, limit=None):
        one.asked.append((name, *args))
        if name == "local":
            return real(name, *args, timeout=timeout, input=input, limit=limit)
        return 2, "", USAGE.format(command=args[0])
    monkeypatch.setattr(one, "host_run_raw", raw)
    return one


# -- P4: the answer of a host that does not know the command, for every caller ----------------------------------------

@pytest.mark.parametrize("command", [("team", "list"), ("vpn", "list", "--json"), ("secrets", "backend", "--json")])
def test_a_hosts_usage_answer_is_its_too_old_text_never_the_usage_line(sai, command):
    status, out, err = sai.host_run("h1", *command)
    assert status == 2 and "usage:" not in err and "choose from" not in err
    assert f"The sandbox-ai on h1 does not know `sandbox-ai {' '.join(command[:2])}` yet" in err
    assert f"invalid choice: '{command[0]}'" in err, "what it said, short: the callers that read it still can"
    assert backend.too_old_said(err) == ("h1", True)
    assert backend.too_old_said(err[:200]) == ("h1", True) and backend.too_old_said(err[-300:]) == ("h1", True)


def test_this_machines_usage_answer_and_another_failure_stay_as_they_are(sai, monkeypatch):
    monkeypatch.setattr(sai, "host_run_raw", lambda name, *args, **kw: (2, "", USAGE.format(command="x")))
    assert sai.host_run("local", "x")[2] == USAGE.format(command="x")
    monkeypatch.setattr(sai, "host_run_raw", lambda name, *args, **kw: (1, "", "no such team"))
    assert sai.host_run("h1", "team", "show", "x") == (1, "", "no such team")
    monkeypatch.setattr(sai, "host_run_raw", lambda name, *args, **kw: (0, "invalid choice", ""))
    assert sai.host_run("h1", "team", "list") == (0, "invalid choice", "")


def test_the_teams_of_such_a_host_and_a_notice_that_shows_them_offer_its_update(sai, qapp, monkeypatch):
    with pytest.raises(ValueError) as raised:
        sai.teams("h1")
    words = "Could not list the teams on h1: " + str(raised.value)
    assert "usage:" not in words
    holder = QWidget()
    QHBoxLayout(holder)
    holder.sai, holder.host = sai, lambda: "h1"
    label = widgets.plain_label("")
    holder.layout().addWidget(label)
    holder.show()
    label.setText(words)
    assert label.update_offer.isVisible() and label.update_offer.text() == "Update sandbox-ai on h1"
    updated = []
    monkeypatch.setattr(update_offer, "run", lambda parent, sai_, host, then=None, from_here=False:
                        updated.append((host, from_here)))
    QTest.mouseClick(label.update_offer, Qt.MouseButton.LeftButton)
    assert updated == [("h1", True)]
    holder.close()
    holder.deleteLater()


# -- P3: the Prompts page of a host ------------------------------------------------------------------------------------

def test_the_prompts_page_of_a_too_old_host_offers_that_hosts_update(sai, qapp, monkeypatch):
    page = prompts_page.PromptsPage(sai)
    page.show()
    try:
        page.hosts.set_host("h1")
        page.host_changed()
        said = page.message.text()
        assert "h1" in said and "This sandbox-ai" not in said and "usage:" not in said
        button = page.message.update_offer
        assert button.isVisible() and button.text() == "Update sandbox-ai on h1"
        updated = []
        monkeypatch.setattr(update_offer, "run", lambda parent, sai_, host, then=None, from_here=False:
                            updated.append(host) or (then() if then else None))
        before = len(sai.asked)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        assert updated == ["h1"] and len(sai.asked) > before, "that host is updated, then its library read again"
    finally:
        page.close()
        page.deleteLater()
        qapp.processEvents()


def test_this_machines_prompts_page_still_names_this_machine(sai, qapp, monkeypatch):
    monkeypatch.setattr(sai, "host_run", lambda name, *args, **kw: (2, "", USAGE.format(command="prompts")))
    page = prompts_page.PromptsPage(sai)
    page.show()
    try:
        assert page.message.text().startswith("This sandbox-ai has no prompt library yet")
        assert page.message.update_offer.text() == "Update sandbox-ai"
    finally:
        page.close()
        page.deleteLater()
        qapp.processEvents()


# -- P5: the eleven texts are in the net -------------------------------------------------------------------------------

ELEVEN = [
    "This sandbox-ai has no --mcp-limits: the server runs with its own limits.",
    "This sandbox-ai has no --mcp-env: the server runs with its own variables.",
    "This sandbox-ai has no --llm-param: the server's own parameters hold.",
    "This sandbox-ai has no model parameters (sandbox-ai llm params): the server's own hold.",
    "Not known: the sandbox-ai that checks this board does not say what a start may reach (0.1.245 and newer do).",
    "This sandbox-ai cannot list its kits (sandbox-ai kits is missing): type their names below.",
    "This sandbox-ai version cannot add workspaces during a run.",
    "This sandbox-ai version cannot change devices during a run.",
    "This sandbox-ai has no such action.",
    "This sandbox-ai cannot stop it from outside: end it in its terminal.",
    "These are not options of this sandbox-ai version and were left out:",
]


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
@pytest.mark.parametrize("text", ELEVEN)
def test_each_of_the_eleven_sounds_too_old_is_listed_and_recognised_in_every_language(text, language):
    assert too_old_texts.sounds_too_old(text), "the scan of test_too_old_texts.py covers it"
    assert too_old_texts.TEXTS[text] == too_old_texts.LOCAL
    i18n.set_language(language)
    try:
        said = i18n.tr(text)
        assert backend.too_old_said(f"x: {said}") == ("local", False)
    finally:
        i18n.set_language("en")


def test_a_field_greyed_with_one_of_them_offers_the_update_on_a_click(qapp, monkeypatch):
    from PySide6.QtWidgets import QLineEdit
    holder = QWidget()
    QHBoxLayout(holder)
    field = QLineEdit()
    holder.layout().addWidget(field)
    holder.show()
    widgets.set_enabled(field, False, i18n.tr(ELEVEN[0]))
    assert not field.isEnabled() and widgets.fix_of(field) is not None and field.property("fix") == "true"
    holder.close()
    holder.deleteLater()


def test_the_boards_fields_for_them_are_greyed_through_set_enabled():
    """board_view_04_options: the limits, variables and model parameter fields of a sandbox-ai without the option are
    greyed with the reason (widgets.set_enabled: a click offers the update), never a raw setEnabled(False)."""
    import ast
    from pathlib import Path
    source = (Path(too_old_texts.__file__).parent / "board_view_04_options.py").read_text()
    tree = ast.parse(source)
    raw = []
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and "launcher_knows" in ast.unparse(node.test):
            raw += [ast.unparse(call) for call in ast.walk(node) if isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Attribute) and call.func.attr == "setEnabled"]
    assert raw == []
