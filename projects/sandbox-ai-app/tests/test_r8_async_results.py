"""A command run as an AsyncCommand (or a Task's) is handled as SandboxAI.call's result is (dead-end audit r8 A8-5,
A8-6), driven through real processes: the page's AsyncCommand starts a fake `sandbox-ai` (main.py below) that
answers as the faked launcher does - a locked store, a too-old sandbox-ai on this machine or on h1.

Before: the Images page's list said "unknown command"/argparse's usage raw (no Update), and after Unlock… nothing was
read again (the result had no `again`: only widgets.background's had); "Remove your image" refused gave a warning
whose refusal was only in its details - [Show details…][OK], no password asked, no Update."""
import json
import sys

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402

from sandbox_ai_app import backend, images_page, update_offer, widgets  # noqa: E402
from r6_fake import Launcher, fix_button, refusal, settle, wait  # noqa: E402
from test_ui import env  # noqa: E402,F401

FAKE = '''import json, os, pathlib, sys
args = sys.argv[1:]
host = "local"
if args[:2] == ["hosts", "run"]:
    host, args = args[2], args[4:] if args[3:4] == ["--"] else args[3:]
state = pathlib.Path(os.environ["R8_FAKE"])
with open(state / "asked.jsonl", "a") as log:
    log.write(json.dumps([host, args]) + "\\n")
said = json.loads((state / "said.json").read_text())
status, out, err = said.get(host) or [0, json.dumps({"images": []}), ""]
if status == 0 and args[:2] == ["images", "list"]:
    out = "[]"
sys.stdout.write(out)
sys.stderr.write(err)
sys.exit(status)
'''


class Fake:
    """The fake sandbox-ai of the page's processes, answering by the launcher's modes."""

    def __init__(self, tmp_path, monkeypatch, sai, modes):
        self.dir = tmp_path / "fake"
        self.dir.mkdir()
        (self.dir / "main.py").write_text(FAKE)
        monkeypatch.setenv("R8_FAKE", str(self.dir))
        monkeypatch.setattr(sai, "command", lambda *args: [sys.executable, "-I", str(self.dir / "main.py"), *args])
        self.launcher = Launcher(monkeypatch, sai, modes)
        call = self.launcher.call

        def synced(*args):
            found = call(*args)
            self.sync()
            return found
        self.launcher.call = synced
        self.sync()

    def sync(self):
        (self.dir / "said.json").write_text(json.dumps(
            {host: list(refusal(mode, host)) for host, mode in self.launcher.modes.items() if mode != "ok"}))

    def asked(self, *words, host=None):
        path = self.dir / "asked.jsonl"
        lines = [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []
        return [one for one in lines if one[1][:len(words)] == list(words) and host in (None, one[0])]


@pytest.fixture
def page(qapp, env, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    made = []

    def make(host, mode):
        sai = backend.SandboxAI()
        fake = Fake(tmp_path, monkeypatch, sai, {host: mode})
        one = images_page.ImagesPage(sai, lambda *a, **k: True)
        made.append(one)
        one.resize(1300, 900)
        one.show()
        if host != "local":
            one.hosts.set_host(host)
        assert wait(qapp, lambda: fake.asked("images", "--json", host=host) and not one.list_command.running)
        settle(qapp, 0.2)
        return one, fake
    yield make
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if widget.isVisible() and widget not in made:
            widget.close()
    for one in made:
        for command in (one.list_command, one.package_command, one.show_command, one.user_command):
            command.stop()
        one.close()
        one.deleteLater()
    qapp.processEvents()


def updating(monkeypatch, fake, host):
    updated = []

    def update(parent, sai, host_, then=None, from_here=False):
        updated.append(host_ or "local")
        fake.launcher.modes[host] = "ok"
        fake.sync()
        if then is not None:
            then()
    monkeypatch.setattr(update_offer, "run", update)
    return updated


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("mode", ["locked", "too-old"])
def test_the_images_list_refused_has_its_fix_and_is_read_again(page, qapp, monkeypatch, host, mode):
    one, fake = page(host, mode)
    asked = []
    monkeypatch.setattr(widgets, "ask_password", lambda *a, **k: asked.append(a[1]) or "primary-1")
    updated = updating(monkeypatch, fake, host)
    status = one.status.text()
    assert "Cannot list the images" in status, status
    assert "usage:" not in status and "invalid choice: 'checkpoint' (choose from" not in status, status
    (button,) = fix_button(one)
    assert ("Unlock" if mode == "locked" else "Update sandbox-ai") in button.text(), button.text()
    if mode == "too-old" and host != "local":
        assert "h1" in button.text()
    lists = len(fake.asked("images", "--json", host=host))
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(fake.asked("images", "--json", host=host)) > lists), "not listed again"
    assert wait(qapp, lambda: "Cannot list" not in one.status.text()), one.status.text()
    if mode == "locked":
        assert fake.launcher.sent("secrets", "unlock", host=host) and len(asked) == 1
    else:
        assert updated == [host]


@pytest.mark.parametrize("host", ["local", "h1"])
def test_remove_your_image_refused_as_locked_asks_the_password_and_removes_again(page, qapp, monkeypatch, host):
    one, fake = page(host, "ok")
    monkeypatch.setattr(one, "user_entry", lambda: {"name": "img", "image": "localhost/img@sha256:x", "used_by": []})
    monkeypatch.setattr(images_page, "ask_first", lambda *a, **k: True, raising=False)
    asked = []
    monkeypatch.setattr(widgets, "ask_password", lambda *a, **k: asked.append(a[1]) or "primary-1")
    fake.launcher.modes[host] = "locked"
    fake.sync()
    one.remove_user_image()
    assert wait(qapp, lambda: len(fake.asked("images", "remove", host=host)) == 2), fake.asked("images", "remove")
    assert len(asked) == 1 and host in asked[0] if host != "local" else len(asked) == 1, asked
    assert fake.launcher.sent("secrets", "unlock", host=host)


def test_remove_your_image_on_a_too_old_host_has_update_beside_ok(page, qapp, monkeypatch):
    one, fake = page("h1", "ok")
    monkeypatch.setattr(one, "user_entry", lambda: {"name": "img", "image": "localhost/img@sha256:x", "used_by": []})
    monkeypatch.setattr(images_page, "ask_first", lambda *a, **k: True, raising=False)
    updated = updating(monkeypatch, fake, "h1")
    fake.launcher.modes["h1"] = "too-old"
    fake.sync()
    one.remove_user_image()

    def box():
        return next((top for top in QtWidgets.QApplication.topLevelWidgets() if top.isVisible() and top is not one
                     and top.windowTitle() == "Images"), None)
    assert wait(qapp, lambda: box() is not None)
    (button,) = [b for b in box().findChildren(QPushButton) if b.isVisible() and "Update sandbox-ai on h1" in b.text()]
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(fake.asked("images", "remove", host="h1")) == 2) and updated == ["h1"]


# -- the mechanisms, for every site --

def test_a_result_of_any_shape_that_holds_a_refusal_is_a_failure_of_its_call():
    from sandbox_ai_app import again
    from r6_fake import BLOCK, CANARY, LOCKED
    assert again.failed((False, LOCKED), None) and again.failed([{"name": "a", "said": LOCKED}], None)
    assert again.failed(BLOCK, None) and again.failed({"note": CANARY}, None)
    assert again.failed({"ok": False}, None) and again.failed((ValueError(LOCKED),), None)
    assert not again.failed({"ok": True, "message": LOCKED}, None)  # (a success that quotes one)
    assert not again.failed([{"name": "a", "status": 200}], None) and not again.failed("fine", None)
    assert not again.failed(None, TimeoutError("no answer"))


def test_a_tasks_thread_job_runs_again_after_the_fix_met_in_its_handler(qapp):
    from sandbox_ai_app import again
    from r6_fake import LOCKED
    task = widgets.Task()
    ran, seen = [], []

    def job(cancelled):
        ran.append(1)
        return (False, LOCKED) if len(ran) == 1 else (True, "")

    def done(result, error):
        seen.append(again.current())
    assert task.thread(job, done, "Reading…")
    assert wait(qapp, lambda: seen)
    assert seen[0] is not None
    seen[0]()  # (what a fix met there runs once it is done)
    assert wait(qapp, lambda: len(ran) == 2 and len(seen) == 2)
    task.deleteLater()


@pytest.mark.parametrize("kind", ["locked", "too-old", "block"])
def test_a_warning_whose_refusal_is_only_in_its_details_offers_its_fix(qapp, env, monkeypatch, kind):  # noqa: F811
    from sandbox_ai_app import said_fix
    from r6_fake import BLOCK, LOCKED, OLD_HERE
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(said_fix, "NOTED", {})
    holder = QtWidgets.QWidget()
    holder.sai = backend.SandboxAI()
    monkeypatch.setattr(backend.SandboxAI, "UNLOCKED_AT", {})
    holder.show()
    asked = []
    from sandbox_ai_app import unlock_offer
    monkeypatch.setattr(unlock_offer, "offer", lambda parent, sai, host, then=None: asked.append(host))
    said = {"locked": LOCKED, "too-old": holder.sai.usage_here(("checkpoint",), (2, "", OLD_HERE))[2],
            "block": BLOCK}[kind]
    widgets.warn(holder, "Images", "sandbox-ai did not remove the image img.", details=said)
    settle(qapp, 0.2)
    boxes = [top for top in QtWidgets.QApplication.topLevelWidgets() if top.isVisible() and top.windowTitle() == "Images"]
    try:
        if kind == "locked":
            assert asked == ["local"] and not boxes
        else:
            (box,) = boxes
            words = [b.text() for b in box.findChildren(QPushButton) if b.isVisible()]
            assert any(("Update sandbox-ai" if kind == "too-old" else "Run in a terminal") in w for w in words), words
    finally:
        for box in boxes:
            box.close()
            box.deleteLater()
        holder.close()
        holder.deleteLater()
        settle(qapp, 0.1)


def test_every_command_of_the_app_runs_as_an_async_command_or_through_sandboxai_call():
    """The one QProcess that runs sandbox-ai's commands is AsyncCommand's (report: what SandboxAI.call does for a
    result); a page's own QProcess would bypass it."""
    import pathlib
    import re
    app = pathlib.Path(images_page.__file__).parent
    own = [path.name for path in app.glob("*.py") if re.search(r"\bQProcess\(\)", path.read_text(encoding="utf-8"))]
    assert own == ["widgets_03_asking_background.py"], own
