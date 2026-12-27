"""The user's report: Board on a host -> preset gallery -> android-debugging -> Fill in -> the folder field's "..."
showed this machine's folders. The real path: Board.open_gallery -> PresetGallery.create -> prepare -> PlaceholderForm."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, widgets  # noqa: E402
from host_help import same_version_options  # noqa: E402
from test_remote_paths import board, chooser, sai  # noqa: E402,F401
from test_remote_chooser import host  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_the_fill_in_after_the_gallery_of_a_board_on_a_host_chooses_its_folders_there(board, sai, chooser, monkeypatch):
    from sandbox_ai_app import preset_gallery as PG
    from sandbox_ai_app.board_view import PathEdit
    made = []

    def fill(self):
        marker, field = [(m, w) for m, w in self.fields.items() if isinstance(w, PathEdit)][0]
        made.append((self.host, field.host, field.edit.text()))
        field.browse_button.click()
        return self.DialogCode.Rejected
    monkeypatch.setattr(PG.PlaceholderForm, "exec", fill, raising=False)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(widgets, "exec_dropped", lambda dialog: dialog.exec())
    monkeypatch.setattr(PG.PresetGallery, "exec", lambda self: self.DialogCode.Rejected)
    monkeypatch.setattr(sai, "host_launch_options", lambda name, agent, fresh=False: same_version_options(agent))
    seen = []
    real = PG.PresetGallery.__init__

    def init(self, *a, **k):
        real(self, *a, **k)
        seen.append(self)
        preset = next(p for p in self.catalogue.presets if p.id == "sai-android-debugging")
        self.selected = type("S", (), {"preset": preset})()
        self.create()
    monkeypatch.setattr(PG.PresetGallery, "__init__", init)
    board.open_gallery()
    widgets.ThreadCall.wait_all(30)
    QtWidgets.QApplication.processEvents()
    assert seen and seen[0].host == "lab"
    assert made and made[0][:2] == ("lab", "lab"), made
    assert chooser and all(c["host"] == "lab" for c in chooser)


def test_the_fill_ins_folder_dialog_lists_the_hosts_folders_not_this_machines(board, sai, host, monkeypatch, wait):
    """The same path end to end: the real RemoteChooser over the fake SFTP server of "lab"."""
    from sandbox_ai_app import state, presets as PR
    from sandbox_ai_app.board_view import PathEdit
    from sandbox_ai_app.preset_gallery import PlaceholderForm
    from test_remote_chooser import driven, select
    monkeypatch.setattr(state, "run_dialog", lambda dialog: pytest.fail("this machine's file dialog for a host"))
    monkeypatch.setattr(state, "choose_folder", lambda *a, **k: pytest.fail("this machine's folders"))
    preset = next(p for p in PR.catalogue(sai, "local").presets if p.id == "sai-android-debugging")
    form = PlaceholderForm(sai, preset, board, host=board.host())
    field = next(w for w in form.fields.values() if isinstance(w, PathEdit))
    assert field.host == "lab"
    seen = driven(monkeypatch, wait, lambda dialog: select(dialog, "proj/") and dialog.chosen())
    field.browse_button.click()
    assert seen and seen[0].host == "lab" and seen[0].windowTitle().endswith(" on lab")
    assert field.edit.text() == str(host / "proj")
