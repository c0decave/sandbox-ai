"""Audit round 8, the lows: each pointer in words became the click that does it (A8-14 Privacy settings…, A8-17 New
VPN profile… in the question, A8-22 Attach, A8-24 the Doctor's Fix and the hosts' this-machine buttons, A8-25 the
empty lists' "None yet: add one…"), and a NewFrom start a canary refused asks the canary at once (A8-15) with the
launcher's copy-lines folded (A8-16). Offscreen, the real classes, fakes for what runs."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import (doctor_view as D, go_to, response_panes, session_new_dialogs,  # noqa: E402
                            session_state_dialogs, widgets)
from sandbox_ai_app.response_panes import ProxyPane, body_text  # noqa: E402


@pytest.fixture
def opened(monkeypatch):
    found = []
    monkeypatch.setattr(go_to, "open", lambda widget, page, action=None, host=None, tab=None, args=(): found.append(
        (page, action, tab)) or True)
    return found


def test_a_body_or_debug_record_not_stored_offers_the_privacy_settings(qapp, opened):
    text = body_text({"kind": "media", "size": 10, "media": {"kind": "image", "type": "image/png", "sha256": "ab"}})
    assert "Settings" not in text
    pane = ProxyPane()

    class Views:
        @staticmethod
        def proxy_view(record):
            return None
    pane.show_record({"x": 1}, Views)
    assert "Settings" not in pane.text.toPlainText() and not pane.privacy.isHidden()
    pane.privacy.click()
    assert opened == [(go_to.SETTINGS, None, "Privacy")]
    pane.clear()
    assert pane.privacy.isHidden()
    pane.deleteLater()


RESULTS = [{"area": "system", "check": "User namespaces", "status": "fail", "detail": "0",
            "hint": "sudo sysctl user.max_user_namespaces=15000"},
           {"area": "system", "check": "Python", "status": "ok", "detail": "3.12", "hint": ""}]


def test_the_doctors_fix_says_why_and_chooses_the_first_fixable_check(qapp):
    view = D.DoctorView()
    view.set_results(RESULTS)
    view.tree.clearSelection()
    view.selection_changed()
    if view.fixable():
        assert view.fix_button.isEnabled() and widgets.fix_of(view.fix_button) is not None
        widgets.fix_of(view.fix_button)()  # (what its click runs)
        assert view.selected_check() is not None and view.selected_check().get("fix")
    else:
        assert not view.fix_button.isEnabled() and view.fix_button.toolTip()
    python = next(item for item in view.items() if "Python" in item.text(0))
    view.tree.setCurrentItem(python)
    assert not view.fix_button.isEnabled() and "nothing to run" in view.fix_button.toolTip()
    view.deleteLater()


def test_the_vpn_question_offers_the_new_profile_itself(qapp, monkeypatch):
    from sandbox_ai_app import prerequisites
    asked = []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(widgets, "choose", lambda parent, title, text, choices, cancel=None, **k: asked.append(
        (text, choices, cancel)) or "new")
    page = QtWidgets.QWidget()
    assert prerequisites.Prerequisites.ask_vpn_kind(page, "home", "ct1") == "new"
    text, choices, cancel = asked[0]
    assert ("new", "New VPN profile…") in choices and "Credentials" not in text and "Credentials" not in cancel
    page.deleteLater()


class Instance:
    name, host, session, run, state, kind = "web", "local", "web", "claude-web1", "stopped", "session"


class Owner(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.terminals = []

    def terminal(self, argv, title, embedded=False):
        self.terminals.append((argv, title, embedded))


class Sai:
    def __init__(self):
        self.calls = []

    def session_new_from(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return {"name": "web-2", "line": "sandbox-ai claude --name web-2", "options": [], "agent": "claude"}

    def command(self, *args):
        return ["sandbox-ai", *args]


def test_a_started_new_from_offers_attach_and_says_no_command(qapp, monkeypatch):
    monkeypatch.setattr(session_new_dialogs, "background", lambda function, **kwargs: kwargs["done"](function(), None))
    owner = Owner()
    dialog = session_new_dialogs.NewFromDialog(owner, Sai(), Instance(), owner=owner)
    dialog.ran({"name": "web-2", "line": "sandbox-ai claude --name web-2"}, None)
    assert "sandbox-ai attach" not in dialog.output.toPlainText()
    attach = dialog.findChild(QtWidgets.QPushButton, "attach_new")
    assert attach is not None
    attach.click()
    assert owner.terminals == [(["sandbox-ai", "session", "attach", "web-2"], "session web-2", True)]
    owner.deleteLater()


def test_a_canary_refusal_of_new_from_asks_at_once_and_a_block_is_folded(qapp, monkeypatch):
    monkeypatch.setattr(session_new_dialogs, "background", lambda function, **kwargs: kwargs["done"](function(), None))
    owner = Owner()
    dialog = session_new_dialogs.NewFromDialog(owner, Sai(), Instance(), owner=owner)
    asked = []
    monkeypatch.setattr(session_state_dialogs.StateDialog, "canary_refused",
                        lambda self, error, words, then=None: asked.append((words, then)) or True)
    dialog.ran(None, ValueError("canary-paused: web"))
    assert asked and asked[0][1] == dialog.run and "canary" in asked[0][0]
    monkeypatch.undo()
    block = ("not started\nWhat fixes it (copy these lines):\n  sandbox-ai images build claude\n")
    dialog.show_output(block)
    from sandbox_ai_app import said_fix
    if said_fix.found(block, "local") is not None:
        assert "(copy these lines)" not in dialog.output.toPlainText()
    owner.deleteLater()


def test_an_empty_list_of_the_start_form_opens_where_one_is_added(qapp, opened):
    from sandbox_ai_app import name_fields as NF
    for kind, (page, action, tab) in NF.ADD_PLACES.items():
        assert NF.none_yet(kind) == "None yet: add one…"
        NF.go_add(QtWidgets.QWidget(), kind)
        assert opened[-1] == (page, action, tab)
    assert NF.go_add.__doc__ and response_panes.privacy_button.__doc__
