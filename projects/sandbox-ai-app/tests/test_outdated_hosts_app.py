"""What runs and has an update, per host (user 2026-12-26: "der updated outdated und update all sollte auch in der app
sinvoll zu haben sein und auch fuer remote hosts"): Settings › Updates' "What runs" section has a host chooser (this
machine and every host of sandbox-ai hosts) - read, Check now and Update all… on the host chosen, its plan in the one
question; while it runs, which image of how many is being built; the Hosts page's "Update what runs there…" (button
and right click) opens it for that host; the Images page's "Rebuild outdated (N)…" takes this host's outdated images
(`outdated --update --only image`), asked once with the plan, and offers the restart of the sessions still on their
older image at the end."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, updates_view, widgets  # noqa: E402
from test_outdated_view import found  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


class HostsSai:
    """outdated and outdated_update of a host, recorded; this machine and the host ct1."""

    def __init__(self, data):
        self.data, self.calls, self.fed = data, [], []

    def hosts_supported(self):
        return True

    def host_entries(self):
        return [{"name": "local", "kind": "local"}, {"name": "ct1", "kind": "ssh", "ssh": "admin@192.0.2.10"}]

    def has_update_mode(self):
        return False

    def has_outdated(self):
        return True

    def outdated(self, host="local", refresh=False, check=False, only=None):
        self.calls.append(("outdated", host, refresh, only))
        return self.data

    def watching(self, output=None, cancelled=None, errors_only=False):
        import contextlib
        for line in self.fed:
            output(line + "\n")
        return contextlib.nullcontext()

    def outdated_update(self, host="local", restart=False, only=None):
        self.calls.append(("update", host, only))
        done = {"images": [{"name": "claude", "status": "updated", "detail": ""}],
                "running": [{"name": "web", "kind": "session", "restartable": True}], "errors": []}
        return {**self.data, "items": [], "done": done}, []

    def set_outdated_mode(self, category, mode, host="local"):
        self.calls.append(("mode", category, mode, host))
        return mode


@pytest.fixture
def asked(monkeypatch):
    questions = []
    monkeypatch.setattr(updates_view, "ask_first", lambda parent, action, title, text, accept, **k:
                        questions.append((action, text)) or True)
    return questions


def test_the_section_reads_checks_and_updates_the_host_chosen(qapp, wait, asked):
    sai = HostsSai(found())
    panel = updates_view.OutdatedPanel(sai)
    assert wait(lambda: panel.data is not None) and sai.calls[0][:2] == ("outdated", "local")
    assert [panel.hosts.box.itemData(i) for i in range(panel.hosts.box.count())] == ["local", "ct1"]
    panel.hosts.set_host("ct1")
    assert wait(lambda: ("outdated", "ct1", False, None) in sai.calls), sai.calls
    panel.check_now()
    assert wait(lambda: ("outdated", "ct1", True, None) in sai.calls)
    panel.update_all()
    assert wait(lambda: ("update", "ct1", None) in sai.calls)
    assert asked[0][0] == "outdated-update" and "ct1" in asked[0][1] and "claude" in asked[0][1], asked
    assert wait(lambda: panel.restart_button.isVisible() or not panel.restart_button.isHidden())
    assert "web" in panel.restart_label.text()


def test_while_it_runs_it_says_which_image_of_how_many(qapp, wait, asked):
    sai = HostsSai(found())
    sai.fed = ["ct1: sandbox-ai outdated: image 3 of 14: building codex (sandbox-ai build codex)"]
    panel = updates_view.OutdatedPanel(sai, host="ct1")
    assert wait(lambda: panel.data is not None)
    panel.update_all()
    assert wait(lambda: "Image 3 of 14: codex" in panel.progress.text()), panel.progress.text()
    assert updates_view.progress_of("sandbox-ai outdated: image 2 of 5: claude built") == (2, 5, "claude", True)
    assert updates_view.progress_of("anything else") is None


def test_the_hosts_page_opens_it_for_the_host_chosen_button_and_right_click(qapp, monkeypatch):
    from sandbox_ai_app.hosts_page import HostsPage
    opened = []
    monkeypatch.setattr(updates_view, "open_outdated", lambda parent, sai, host, only=None, ask=False:
                        opened.append((host, only, ask)))
    sai = backend.SandboxAI()
    if not sai.hosts_supported():
        pytest.skip("this sandbox-ai has no hosts.py")
    page = HostsPage(sai, lambda argv, title: None)
    monkeypatch.setattr(page, "host", lambda: "ct1")
    page.host_changed()
    assert page.outdated_button.text() == "Update what runs there…"
    page.outdated_button.click()
    assert opened == [("ct1", None, False)]
    assert page.outdated_button in page.table.menu_entries()
    page.deleteLater()


def test_the_hosts_count_is_the_way_there():
    from sandbox_ai_app import hosts_page
    info = {"version": "0.2.88", "kind": "user", "update_mode": "notify", "outdated": 3}
    assert "outdated: 3" in hosts_page.version_text(info)


def test_rebuild_outdated_takes_the_images_of_the_host_asked_once_with_the_plan(qapp, wait, asked, monkeypatch):
    sai = HostsSai(found())
    dialog = updates_view.open_outdated(None, sai, "ct1", only=["image"], ask=True, show=False)
    assert wait(lambda: ("update", "ct1", ["image"]) in sai.calls), sai.calls
    assert asked and asked[0][0] == "outdated-update" and "claude" in asked[0][1]
    assert sai.calls[0] == ("outdated", "ct1", False, ["image"])
    dialog.deleteLater()


def test_the_images_page_counts_its_outdated_images(qapp):
    from sandbox_ai_app import images_page
    entries = [{"present": True, "status": "rebuild"}, {"present": True, "status": "outdated"},
               {"present": True, "status": "current"}, {"present": False, "status": "rebuild"}]
    assert images_page.outdated_count(entries) == 2
    assert images_page.rebuild_text(2) == "Rebuild outdated (2)…"
