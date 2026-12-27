"""Copy to host… / Move to host… and a host whose sandbox-ai is too old (live audit round 6: G10, low 14).

G10: "Update sandbox-ai on HOST" for a checkout host ended in a copy-hint. sandbox-ai's `hosts update` now runs the
host's own `sandbox-ai update --yes`; here: once the update succeeded, the same copy or move runs again by itself -
through the real update_offer.run. A checkout too old for `--yes` answers "… too old to update its checkout by
itself: nothing was changed there (in that folder there: git pull --ff-only, then ./install.sh --from .)" (hosts_01
update): that is shown with what remains possible in place - "Update in a terminal on HOST": a terminal tab on that
host running its `sandbox-ai update`, which asks there - and after it ended well the copy or move runs again. Never
the two command lines as the last word.

Low 14: the dialog showed two "Update sandbox-ai on HOST" buttons (its own and the status line's). One."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402

from sandbox_ai_app import session_transfer, widgets  # noqa: E402
from r6_fake import Asks, settle, wait, where  # noqa: E402
from test_r6_read_again import top  # noqa: E402,F401
from test_r7_canary_marked import Transfers  # noqa: E402
from test_ui import env  # noqa: E402,F401

OLD_TARGET = ("sandbox-ai session copy: the sandbox-ai on h2 is older and cannot take a session's state: update it "
              "(sandbox-ai hosts update h2), or copy only its configuration (--config-only)\n"
              "What fixes it (copy these lines), then copy it again:\n  sandbox-ai hosts update h2\n")
UNASKED = ("h2: sandbox-ai 0.2.70 there is a git checkout (/srv/checkout/sandbox-ai) too old to update its checkout "
           "by itself: nothing was changed there (in that folder there: git pull --ff-only, then ./install.sh --from .)")


class Older(Transfers):
    """The target h2 is too old until its update ran: `hosts update h2 --json` answers UPDATE (a result of
    hosts.update), and a terminal's `update` there (the top window's in_terminal) updates it too."""

    def __init__(self, monkeypatch, sai, update):
        super().__init__(monkeypatch, sai, "nowhere")
        self.marked, self.old, self.update = False, True, update

    def call(self, *args):
        host, said = where(tuple(str(arg) for arg in args))
        if args[:2] == ("hosts", "update"):
            self.asked.append((host, ("update",)))
            if not self.update.get("error"):
                self.old = False
            return 0, json.dumps([self.update]), ""
        if said[:2] == ("session", "copy") and "--check" not in said and self.old:
            self.asked.append((host, said))
            return 1, "", OLD_TARGET
        return super().call(*args)


def opened(top, qapp, monkeypatch, launcher):  # noqa: F811
    Asks(monkeypatch, session_transfer)
    done = []
    dialog = session_transfer.SessionTransferDialog(top.page, top.sai, "web1", owner=top.page, succeeded=done.append)
    dialog.show()
    assert wait(qapp, lambda: dialog.edits)
    dialog.host.set_host("h2")
    settle(qapp)
    QTest.mouseClick(dialog.go_button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: "too old" in dialog.status.text()), dialog.status.text()
    settle(qapp, 0.2)
    return dialog, done


def updates(dialog):
    return [button for button in dialog.findChildren(QPushButton) if button.isVisible()
            and button.text().startswith("Update sandbox-ai")]


def copies(launcher):
    return [said for _at, said in launcher.asked if said[:2] == ("session", "copy") and "--check" not in said]


def test_one_update_button_and_after_the_update_the_copy_runs_again(top, qapp, monkeypatch):  # noqa: F811
    launcher = Older(monkeypatch, top.sai, {"name": "h2", "before": "0.2.70", "after": "0.2.87", "changed": True,
                                            "kind": "checkout", "error": None})
    dialog, done = opened(top, qapp, monkeypatch, launcher)
    found = updates(dialog)
    assert [button.text() for button in found] == ["Update sandbox-ai on h2"], "one button, not two (low 14)"
    QTest.mouseClick(found[0], Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: done == ["h2"]), (dialog.status.text(), launcher.asked)
    assert launcher.sent("update", host="h2") and len(copies(launcher)) == 2 and copies(launcher)[0] == copies(launcher)[1]
    assert updates(dialog) == [] and "runs on h2" in dialog.status.text()
    dialog.close()


@pytest.mark.parametrize("ends", [0, 1])
def test_a_checkout_too_old_to_update_itself_is_updated_in_a_terminal_there(top, qapp, monkeypatch, ends):  # noqa: F811
    launcher = Older(monkeypatch, top.sai, {"name": "h2", "before": "0.2.70", "kind": "checkout", "error": UNASKED})
    dialog, done = opened(top, qapp, monkeypatch, launcher)
    asked = []

    def choose(parent, title, text, choices, cancel=None, destructive=()):
        asked.append((str(title), str(text), [words for _key, words in choices]))
        launcher.old = bool(ends)  # (its own update in the terminal: it asks there, and updates)
        return choices[0][0]
    monkeypatch.setattr(widgets, "choose", choose)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    top.status = ends
    QTest.mouseClick(updates(dialog)[0], Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: asked), ("the refusal was left as words", widgets.SHOWN)
    title, text, choices = asked[0]
    assert choices == ["Update in a terminal on h2"], choices
    assert "too old to update its checkout by itself" in text and text.index("too old") < 200, "the error first"
    assert "git pull" not in text and "install.sh" not in text, "never the lines to type as the last word"
    assert wait(qapp, lambda: top.ran), "no terminal tab"
    assert top.ran[-1][:2] == ["ssh", "h2"] and top.ran[-1][-2:] == ["sandbox-ai", "update"], top.ran
    if ends == 0:
        assert wait(qapp, lambda: done == ["h2"]), (dialog.status.text(), launcher.asked)
        assert len(copies(launcher)) == 2, "the same copy once more"
    else:
        settle(qapp, 0.3)
        assert done == [] and len(copies(launcher)) == 1
        assert any("exit status 1" in str(said[1]) for said in widgets.SHOWN), widgets.SHOWN
    dialog.close()
