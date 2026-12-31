"""A start whose service names an image that is none of yours (direct-fix round 0.2.87, audit G2 item 6): the Launch
page and the Board offered only "Open the Images page", and the start was dropped. Now the image is added right there
(images_page.PullDialog with its name filled in, `images pull REF --as NAME` on the start's host) and the start goes
on; the Images page is still offered."""
import json

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QDialog  # noqa: E402

from sandbox_ai_app import backend, images_page, widgets  # noqa: E402
from sandbox_ai_app import board as B  # noqa: E402
from test_image_choices import board, home, needs_sai, record_images, said  # noqa: E402,F401

REFERENCE = "docker.io/cockroachdb/cockroach:v25.4"


def pulling(monkeypatch, sai, home, dialogs, on_pull=None):
    """PullDialog answered with REFERENCE; `images pull` on a host recorded, the image then one of yours."""
    def exec_(dialog):
        dialogs.append(dialog.name.text())
        dialog.reference.setText(REFERENCE)
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(images_page.PullDialog, "exec", exec_)
    ran = []

    def host_run(host, *args, **kw):
        ran.append((host, args))
        if args[:2] == ("images", "pull"):
            if on_pull is not None:
                on_pull()
            record_images(home / "config", ["redis", args[args.index("--as") + 1]])
            return 0, json.dumps({"name": args[args.index("--as") + 1]}), ""
        return real(host, *args, **kw)
    real = sai.host_run
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "pull")
    return ran


@needs_sai
def test_the_start_page_adds_the_image_on_its_host_then_the_start_goes_on(home, wait, monkeypatch):  # noqa: F811
    from sandbox_ai_app.ui import LaunchPage
    record_images(home / "config", ["redis"])
    page = LaunchPage(backend.SandboxAI(), lambda *a, **k: None)
    dialogs = []
    ran = pulling(monkeypatch, page.sai, home, dialogs)
    page.set_option("--workspace", [str(home)])
    page.set_option("--service", ["db:image=cockroachdb"])
    went_on = []
    assert page.services_unchecked("Not started", lambda: went_on.append(True)) is True
    assert wait(lambda: went_on == [True], 30), [t for _, t, _ in widgets.SHOWN]
    assert dialogs == ["cockroachdb"], "the name is filled in"
    assert ("local", ("images", "pull", REFERENCE, "--as", "cockroachdb", "--json")) in ran
    assert "cockroachdb is none of your images" in said("Not started")[0]
    page.deleteLater()


@needs_sai
def test_the_board_adds_the_image_on_its_host_then_starts_again(board, home, wait, monkeypatch):  # noqa: F811
    record_images(home / "config", ["redis"])
    dialogs, again = [], []
    ran = pulling(monkeypatch, board.sai, home, dialogs, on_pull=lambda: monkeypatch.setattr(
        board, "start", lambda *a, **k: again.append(True) or False))
    board.add_node("workspace", path=str(home / "work"), readonly=False)
    board.add_node("service", **{**B.default_service("db"), "image": "cockroachdb"})
    assert board.start() is False
    assert wait(lambda: again, 30), [t for _, t, _ in widgets.SHOWN]
    assert dialogs == ["cockroachdb"], (again, widgets.SHOWN)
    assert ("local", ("images", "pull", REFERENCE, "--as", "cockroachdb", "--json")) in ran
    assert board.wanted == [], "the Images page is not needed"


@needs_sai
def test_close_drops_the_start_and_adds_nothing(home, wait, monkeypatch):  # noqa: F811
    from sandbox_ai_app.ui import LaunchPage
    record_images(home / "config", ["redis"])
    page = LaunchPage(backend.SandboxAI(), lambda *a, **k: None)
    ran = pulling(monkeypatch, page.sai, home, [])
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    page.set_option("--workspace", [str(home)])
    page.set_option("--service", ["db:image=cockroachdb"])
    went_on = []
    page.services_unchecked("Not started", lambda: went_on.append(True))
    assert wait(lambda: said("Not started"), 30)
    wait(lambda: False, 0.5)
    assert went_on == [] and not [r for r in ran if r[1][:2] == ("images", "pull")]
    page.deleteLater()
