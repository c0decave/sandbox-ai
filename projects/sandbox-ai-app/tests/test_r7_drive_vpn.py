"""Driven with real clicks (round 7, part C): Credentials › VPN on a host - Add… with its dialog FILLED IN - while the
host's sandbox-ai refuses `vpn add`: too old (status 2), a block of lines to copy.

Found: the box had the fix of what the host said, and after the fix nothing went on: the profile was not added, the
human had to press Add… and OK once more. Now the same profile is added after the fix, by itself."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPushButton  # noqa: E402

from sandbox_ai_app import vpn_page  # noqa: E402
from r6_fake import Asks, Launcher, settle, wait  # noqa: E402
from test_r6_read_again import top  # noqa: E402,F401
from test_ui import env  # noqa: E402,F401


class Hosted(Launcher):
    """`vpn list --json` answers with the profiles added; `hosts update h1 --json` as the launcher does."""

    added = ()

    def call(self, *args):
        if args[:2] == ("hosts", "update"):
            self.asked.append((str(args[2]), ("update",)))
            self.modes[str(args[2])] = "ok"
            return 0, json.dumps([{"name": str(args[2]), "before": "0.2.70", "after": "0.2.87", "changed": True}]), ""
        return super().call(*args)


def boxes(top):  # noqa: F811
    return [one for one in QtWidgets.QApplication.topLevelWidgets()
            if one.isVisible() and one is not top and one.windowTitle() == "New VPN profile"]


@pytest.mark.parametrize("mode", ["too-old", "block"])
def test_a_vpn_profile_the_host_refuses_is_added_after_its_fix(top, qapp, monkeypatch, mode):  # noqa: F811
    Asks(monkeypatch, vpn_page)
    launcher = Hosted(monkeypatch, top.sai, {"h1": mode},
                      answer=lambda host, words: (0, "[]", "") if words[:2] == ("vpn", "list") else None,
                      refuses=lambda host, words: words[:2] == ("vpn", "add"))
    ran_in_tab = top.in_terminal

    def in_terminal(argv, title, **kw):  # (the block's lines ran in the tab: the host answers well from then on)
        launcher.modes["h1"] = "ok"
        return ran_in_tab(argv, title, **kw)
    monkeypatch.setattr(top, "in_terminal", in_terminal)

    def filled(dialog):
        dialog.show()
        qapp.processEvents()
        QTest.keyClicks(dialog.name, "tor2")
        dialog.kind.setCurrentIndex(dialog.kind.findData("tor"))
        QTest.keyClicks(dialog.exit_country, "de,nl")
        ok = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
        QTest.mouseClick(ok, Qt.MouseButton.LeftButton)
        return QDialog.DialogCode.Accepted if dialog.result() else QDialog.DialogCode.Rejected
    monkeypatch.setattr(vpn_page.VpnDialog, "exec", filled)
    box = vpn_page.VpnBox(top.sai)
    top.page.layout().addWidget(box)
    box.set_host("h1")
    assert wait(qapp, lambda: launcher.sent("vpn", "list", host="h1"))
    settle(qapp)
    assert box.add_button.isEnabled(), box.add_button.toolTip()
    QTest.mouseClick(box.add_button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: launcher.sent("vpn", "add", host="h1")), launcher.asked
    assert wait(qapp, lambda: boxes(top))
    settle(qapp, 0.3)
    shown = boxes(top)[0]
    fixes = [button for button in shown.findChildren(QPushButton) if button.isVisibleTo(shown) and button.isEnabled()
             and button.text().startswith(("Update sandbox-ai", "Run in a"))]
    assert fixes, f"{mode}: no fix in the box: {[b.text() for b in shown.findChildren(QPushButton)]}"
    QTest.mouseClick(fixes[0], Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(launcher.sent("vpn", "add", host="h1")) == 2), launcher.asked
    first, second = [said for _at, said in launcher.sent("vpn", "add", host="h1")]
    assert first == second and "tor2" in first and "--exit-country=de,nl" in first
    settle(qapp, 0.3)
    assert not boxes(top), "added: nothing more to say"
