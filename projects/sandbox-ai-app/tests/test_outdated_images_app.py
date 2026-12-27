"""Images among what is outdated are updated from the app (the user, 2026-12-25: "Neue Updates" that could not be
updated - 12 lines of "Image claude: ... - sandbox-ai build claude", Update all… greyed): Settings › Updates' Update
all… is there for images too, asks once, builds them where the progress is seen, says each image's result and reads
the list again; no line carries a command to copy; a line's words come from its code (translated); the window's notice
counts what the list counts and its question includes the images. The last test runs the real ./sandbox-ai."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, i18n, ui, updates_view  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the fixtures

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
REBUILD = "built from other files of sandbox-ai than this version's (its base, pinned tools or guards changed)"


def image(name, build=None):
    return {"kind": "image", "category": "image", "name": name, "what": REBUILD, "code": "image-rebuild", "params": {},
            "command": f"sandbox-ai build {' '.join(build or [name])}", "key": f"image:{name}:rebuild:abc",
            "signed": True, "auto": "an image is built again when you say so"}


def found(items, **changes):
    data = {"items": items, "count": len(items), "read": 1_800_000_000, "modes": {"mcp": "notify", "toolchain": "notify"},
            "window": "03:00-05:00", "security_mode": "medium", "told": [], "asked": False, "taken": [], "waiting": []}
    data.update(changes)
    return backend.outdated_data(data)


class FakeSai:
    """outdated_update builds every image but those of FAIL; RUNNING: the starts still on the image from before."""

    def __init__(self, data, fail=(), running=()):
        self.data, self.calls, self.fail, self.running, self.output = data, [], fail, list(running), None

    def has_update_mode(self):
        return False

    def has_outdated(self):
        return True

    def watching(self, output=None, cancelled=None, errors_only=False):
        import contextlib
        self.output = output
        self.calls.append(("watching", errors_only))
        return contextlib.nullcontext()

    def outdated(self, host="local", refresh=False, check=False):
        self.calls.append(("outdated", refresh, check))
        return self.data

    def outdated_update(self, host="local", restart=False):
        self.calls.append(("update", restart))
        images = [i for i in self.data["items"] if i["kind"] == "image"]
        if self.output:
            self.output("sandbox-ai outdated: image 1 of 2: building claude (sandbox-ai build claude)\n")
        left = [i for i in images if i["name"] in self.fail]
        done = {"images": [{"name": i["name"], "status": "failed" if i in left else "updated",
                            "detail": "sandbox-ai build tor ended with 125 (said above)" if i in left else ""}
                           for i in images], "running": self.running}
        self.data = backend.outdated_data({**self.data, "items": left, "done": done})
        return self.data, [f"image {i['name']}: sandbox-ai build ended with 125 (said above)" for i in left]

    def update_all_restart(self, pending):
        self.calls.append(("restart", [entry["name"] for entry in pending]))
        return [{"name": entry["name"], "host": None, "ok": True, "said": ""} for entry in pending]


@pytest.fixture
def asked(monkeypatch):
    seen = []
    monkeypatch.setattr(updates_view, "ask_first", lambda parent, action, title, text, accept, **k:
                        seen.append((action, text)) or True)
    return seen


def test_the_data_keeps_the_code_its_words_and_what_the_update_did():
    data = backend.outdated_data({"items": [{**image("claude"), "params": {"x\x1b": "y" * 900, "parts": ["a"] * 90}}],
                                  "done": {"images": [{"name": "claude", "status": "updated", "detail": "d" * 900},
                                                      {"name": "tor", "status": "odd"}, "z"],
                                           "running": [{"name": "work-1", "kind": "session", "restartable": True}]}})
    item = data["items"][0]
    assert item["code"] == "image-rebuild" and len(item["params"]["parts"]) <= 20
    assert all("\x1b" not in key and len(str(value)) <= 300 for key, value in item["params"].items()
               if not isinstance(value, list))
    assert data["done"]["images"] == [{"name": "claude", "status": "updated", "detail": "d" * 300}]
    assert data["done"]["running"] == [{"name": "work-1", "kind": "session", "restartable": True}]
    assert backend.outdated_data({"items": []})["done"] == {"images": [], "running": []}


def test_only_images_outdated_no_command_to_copy_and_update_all_is_there(qapp, wait, english):
    names = ["claude", "codex", "tor"]
    panel = updates_view.OutdatedPanel(FakeSai(found([image("claude"), image("codex"), image("tor", ["--variant", "tor"])])))
    assert wait(lambda: panel.data is not None)
    lines = panel.state.text().splitlines()
    assert lines[0].startswith("3 outdated;") and len(lines) == 1 + len(names), "the count is the lines below it"
    assert "sandbox-ai build" not in panel.state.text() and " - sandbox-ai" not in panel.state.text()
    assert lines[1] == f"image claude: {REBUILD}"
    assert panel.update_button.isEnabled(), "an image is updated from here: never a dead end"
    assert "only named" not in panel.update_button.toolTip()


def test_a_line_is_said_in_the_language_from_its_code(qapp, wait):
    i18n.set_language("de")
    try:
        other = {**image("zcode"), "code": "not-known-yet", "what": "something new"}
        panel = updates_view.OutdatedPanel(FakeSai(found([image("claude"), other])))
        assert wait(lambda: panel.data is not None)
        text = panel.state.text()
        assert "claude: aus anderen Dateien von sandbox-ai gebaut" in text and REBUILD not in text
        assert "zcode: something new" in text, "a code this app does not know: the words sandbox-ai gave"
    finally:
        i18n.set_language("en")


def test_update_all_asks_once_builds_with_progress_and_says_each_image(qapp, wait, english, asked):
    running = [{"name": "work-1", "kind": "session", "restartable": True}]
    sai = FakeSai(found([image("claude"), image("tor", ["--variant", "tor"])]), fail=("tor",), running=running)
    panel = updates_view.OutdatedPanel(sai)
    assert wait(lambda: panel.data is not None)
    panel.update_button.click()
    assert wait(lambda: ("update", False) in sai.calls and not panel.task.running)
    assert [a for a, _ in asked] == ["outdated-update"], "asked once, for everything"
    assert "claude" in asked[0][1] and "tor" in asked[0][1] and "built again" in asked[0][1]
    assert ("watching", True) in sai.calls, "what the build says is shown as it comes"
    assert "building claude" in panel.task.output.toPlainText()
    assert wait(lambda: panel.failed.isVisibleTo(panel))
    assert "tor" in panel.failed.text() and panel.failed.property("role") == "notice-error"
    assert "claude" in panel.status.text() and "tor" not in panel.status.text().split("claude")[0]
    assert panel.state.text().splitlines()[0].startswith("1 outdated;") and "image tor:" in panel.state.text()
    assert panel.restart_button.isVisibleTo(panel) and "work-1" in panel.restart_label.text()
    panel.restart_button.click()
    assert wait(lambda: ("restart", ["work-1"]) in sai.calls)
    assert wait(lambda: "Restarted: work-1" in panel.restart_label.text())
    assert not panel.restart_button.isVisibleTo(panel)


def test_after_the_update_the_list_is_empty(qapp, wait, english, asked):
    sai = FakeSai(found([image("claude")]))
    panel = updates_view.OutdatedPanel(sai)
    assert wait(lambda: panel.data is not None)
    panel.update_button.click()
    assert wait(lambda: panel.state.text().startswith("Nothing outdated;"))
    assert not panel.update_button.isEnabled() and not panel.failed.isVisibleTo(panel)
    assert not panel.restart_button.isVisibleTo(panel)
    assert sai.calls.count(("outdated", False, False)) >= 2, "read again after the update"


def test_the_notice_counts_what_the_list_counts_and_the_question_takes_the_images(window, monkeypatch, english):
    notes, asked, opened = [], [], []
    monkeypatch.setattr(window, "notify", lambda title, text, level="warning", action=None: notes.append((title, text)))
    monkeypatch.setattr(ui, "ask_first", lambda parent, action, title, text, accept, **k:
                        asked.append((action, text)) or True)
    monkeypatch.setattr(window, "open_settings", lambda policy=False, updates=False, **more:
                        opened.append((updates, more)))
    items = [image(name) for name in ("claude", "codex", "dsh")]
    data = found(items, told=items[:2])
    window.outdated_checked(data, None)
    assert "3" in window.outdated_button.text()
    assert notes[0][0] == window.outdated_button.text() == "New updates: 3", "one count everywhere"
    assert "sandbox-ai build" not in notes[0][1] and "claude" in notes[0][1]
    assert asked == [], "mode notify asks nothing"
    data = found(items, modes={"mcp": "ask", "toolchain": "ask"})
    window.outdated_checked(data, None)
    assert [a for a, _ in asked] == ["outdated-update"] and "claude" in asked[0][1], "the images are in the question"
    assert opened == [(True, {"take": True})], "taken where the progress is seen: Settings › Updates"


def test_e2e_the_real_command_gives_code_and_done(env, tmp_path, monkeypatch):
    """backend.SandboxAI().outdated_update() through ./sandbox-ai outdated --update --yes --json: nothing outdated here
    (no catalog, no Podman image of this state), and the answer has the list read again and what was done."""
    sai = backend.SandboxAI()
    if not sai.has_outdated():
        pytest.skip("this sandbox-ai has no outdated")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    data, errors = sai.outdated_update()
    assert errors == [] and data["done"] == {"images": [], "running": []}
    assert all("code" in item and "params" in item for item in data["items"])
