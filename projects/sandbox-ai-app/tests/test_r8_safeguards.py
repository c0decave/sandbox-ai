"""The package guard's records have the button their fix is (dead-end audit r8 A8-8, A8-25).

Before: "downloads from REGISTRY are not seen by the package guard" said its fix in words (`sandbox-ai net revoke RUN
--no-inspect REGISTRY`) under the label "To allow it", the fix button greyed without a reason; "an archive of
github.com/… is not judged" said "with api.github.com open to the run (sandbox-ai net allow)". Now each record's
button does it on the record's host (the Sessions page's allow_for, asked first), read from the record's own fields."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QMainWindow  # noqa: E402

from sandbox_ai_app import backend, safeguards_view as SV, widgets  # noqa: E402
from test_ui import env  # noqa: E402,F401

NOT_SEEN = {"v": 1, "time": "2026-12-26T09:00:00Z", "run": "web1-abc", "kind": "package", "level": "warning",
            "what": "downloads from registry.npmjs.org are not seen by the package guard", "why": "…",
            "fix": "where that is not meant: sandbox-ai net revoke RUN --no-inspect registry.npmjs.org (given during "
                   "the run), or a start without it", "stays": False, "target": "registry.npmjs.org",
            "rule": "not-seen", "details": {"ecosystem": "npm", "registry": "registry.npmjs.org"}, "id": "a1"}
NOT_JUDGED = {"v": 1, "time": "2026-12-26T09:00:00Z", "run": "web1-abc", "kind": "package", "level": "warning",
              "what": "an archive of github.com/a/b is not judged by the package guard", "why": "…",
              "fix": "answer its question (…); with api.github.com open to the run (sandbox-ai net allow) the guard "
                     "asks GitHub which package an archive is", "stays": False, "target": "github.com/a/b",
              "rule": "not-judged", "details": {"ecosystem": "composer", "repository": "a/b"}, "id": "a2"}


def test_the_records_fix_is_read_from_its_fields():
    assert SV.fix_action(NOT_SEEN) == ("revoke", "web1-abc", ["--no-inspect", "registry.npmjs.org"])
    assert SV.fix_button_text(NOT_SEEN) == "Inspect registry.npmjs.org again for this run…"
    assert SV.fix_action(NOT_JUDGED) == ("allow", "web1-abc", ["--allow-host", "api.github.com"])
    assert SV.fix_button_text(NOT_JUDGED) == "Open api.github.com to this run…"
    assert SV.fix_label(NOT_SEEN) == SV.fix_label(NOT_JUDGED) == "What fixes it"
    odd = {**NOT_SEEN, "details": {"registry": "a b; rm -rf"}, "target": "x y"}
    assert SV.fix_action(odd) is None  # (only a host name is ever sent)


class Sessions(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.asked = []

    def allow_for(self, host, run, arguments, op="allow"):
        self.asked.append((host, run, list(arguments), op))


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("record, op, arguments", [
    (NOT_SEEN, "revoke", ["--no-inspect", "registry.npmjs.org"]),
    (NOT_JUDGED, "allow", ["--allow-host", "api.github.com"])])
def test_the_button_does_it_on_the_records_host(qapp, env, host, record, op, arguments):  # noqa: F811
    window = QMainWindow()
    window.sandboxes = Sessions()
    view = SV.SafeguardsView(backend.SandboxAI())
    window.setCentralWidget(view)
    view.host = host
    view.show_records([record])
    view.tree.setCurrentItem(view.tree.topLevelItem(0))
    view.show_details()
    assert view.fix_button.isEnabled() and view.fix_button.text() == SV.fix_button_text(record)
    view.fix_button.click()
    assert window.sandboxes.asked == [(host, "web1-abc", arguments, op)]
    window.deleteLater()


def test_the_greyed_fix_button_says_why(qapp, env):  # noqa: F811
    view = SV.SafeguardsView(backend.SandboxAI())
    assert not view.fix_button.isEnabled() and "Choose a record first" in view.fix_button.toolTip()
    view.show_records([{**NOT_SEEN, "rule": "x", "fix": "words only", "stays": True}])
    view.tree.setCurrentItem(view.tree.topLevelItem(0))
    view.show_details()
    assert "It stays refused" in view.fix_button.toolTip()
    assert view.findChild(QtWidgets.QPushButton, "go_to_button").text() == "Mute kinds…"
    assert not widgets.explanations_shown()
    view.deleteLater()
