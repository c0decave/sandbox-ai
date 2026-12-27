"""Driven with real clicks (round 7, part C): "Keep an SSH key" (the Board's SSH key part on a host with no key of
that name) with its dialog FILLED IN, a new key made (the real ssh-keygen), while the host's sandbox-ai refuses
`ssh-keys add` - too old (status 2), a block of lines to copy.

Found: the box said only "The key NAME was not kept." with OK - the host's words in the details, no fix, and the key
just made was gone with the dialog. Now the box has the fix of what the host said (Update sandbox-ai on HOST, Run in a
terminal…), and after it the same key is kept without asking for anything again."""
import json
import shutil

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QDialogButtonBox, QPushButton  # noqa: E402

from sandbox_ai_app import ssh_key_add, widgets  # noqa: E402
from r6_fake import Asks, Launcher, settle, wait  # noqa: E402
from test_r6_read_again import top  # noqa: E402,F401
from test_ui import env  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not shutil.which("ssh-keygen"), reason="ssh-keygen is not installed")


class Hosted(Launcher):
    """`hosts update h1 --json` answers as the launcher does (a list with the host's result) and updates it."""

    def call(self, *args):
        if args[:2] == ("hosts", "update"):
            self.asked.append((str(args[2]), ("update",)))
            self.modes[str(args[2])] = "ok"
            return 0, json.dumps([{"name": str(args[2]), "before": "0.2.70", "after": "0.2.87", "changed": True}]), ""
        return super().call(*args)


def filled(qapp):
    def run(dialog):
        dialog.show()
        qapp.processEvents()
        QTest.keyClicks(dialog.name, "deploy")
        QTest.keyClicks(dialog.targets, "git@server.example.org")
        assert dialog.new_key.isChecked()
        keep = next(button for button in dialog.findChild(QDialogButtonBox).buttons()
                    if button.text() == "Keep it on h1")
        QTest.mouseClick(keep, Qt.MouseButton.LeftButton)
        return dialog.result()
    return run


def boxes(top):  # noqa: F811
    return [one for one in QtWidgets.QApplication.topLevelWidgets()
            if one.isVisible() and one is not top and one.windowTitle() == "Keep an SSH key"]


@pytest.mark.parametrize("mode", ["too-old", "block"])
def test_a_key_the_host_refuses_to_add_has_its_fix_and_is_kept_after_it(top, qapp, monkeypatch, mode):  # noqa: F811
    Asks(monkeypatch, ssh_key_add)
    monkeypatch.setattr(top.sai, "secret_exists", lambda name, host="local": False, raising=False)
    kept_values = []

    def set_secret(name, value, host="local", **kw):
        kept_values.append((name, host, value))
        return 0, "", ""
    monkeypatch.setattr(top.sai, "set_secret", set_secret, raising=False)
    launcher = Hosted(monkeypatch, top.sai, {"h1": mode},
                      refuses=lambda host, words: words[:2] == ("ssh-keys", "add"))
    ran_in_tab = top.in_terminal

    def in_terminal(argv, title, **kw):  # (the block's lines ran in the tab: the host answers well from then on)
        launcher.modes["h1"] = "ok"
        return ran_in_tab(argv, title, **kw)
    monkeypatch.setattr(top, "in_terminal", in_terminal)
    done = []
    assert ssh_key_add.offer(top.page, top.sai, "h1", done=done.append, run=filled(qapp))
    assert wait(qapp, lambda: launcher.sent("ssh-keys", "add", host="h1"), 30), launcher.asked
    assert wait(qapp, lambda: boxes(top))
    settle(qapp, 0.3)
    assert done == []
    box = boxes(top)[0]
    fixes = [button for button in box.findChildren(QPushButton) if button.isVisibleTo(box) and button.isEnabled()
             and button.text().startswith(("Update sandbox-ai", "Run in a"))]
    assert fixes, f"{mode}: no fix in the box: {[b.text() for b in box.findChildren(QPushButton)]}"
    top.status = 0
    QTest.mouseClick(fixes[0], Qt.MouseButton.LeftButton)
    if mode == "block":
        assert wait(qapp, lambda: top.ran), "the lines did not run"
    assert wait(qapp, lambda: done == ["deploy"], 30), (launcher.asked, [b.windowTitle() for b in boxes(top)])
    assert len(launcher.sent("ssh-keys", "add", host="h1")) == 2
    assert len({value for _name, _host, value in kept_values}) == 1, "the same key, not another one"
    for one in boxes(top):
        one.close()
