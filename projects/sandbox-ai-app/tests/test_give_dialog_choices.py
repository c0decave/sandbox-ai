"""Give to a running sandbox (Add skills/plugins... of the Sessions page and a terminal tab's right click; the Kits
page's Give...): Which offers what the start's host has (user report 2026-12-01: "neither a skill nor a kit can be
chosen from a folder or a drop-down, though we have several") - the kits of `sandbox-ai kits list --json` there, and
for a skill, command, subagent or plugin the entries those kits bring, each with the path or name `kits attach` takes;
free text still works."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import kits_live_view  # noqa: E402

INVENTORY = {"version": 1, "kits": [
    {"name": "built-in", "kind": "always", "agents": {"claude": {"path": "/s/builtin/claude", "skills": ["sandbox-ai"]}}},
    {"name": "default", "kind": "default", "agents": {"claude": {"path": "/k/default/claude", "skills": [],
                                                                 "plugins": ["sandcastle@sandbox-ai"]}}},
    {"name": "tdd", "kind": "builtin", "description": "test first",
     "agents": {"claude": {"path": "/s/builtin/kits/tdd/claude", "skills": ["red-green"],
                           "shared_skills": {"red-green": "/s/builtin/kits/tdd/skills/red-green"}},
                "codex": {"path": "/s/builtin/kits/tdd/codex", "skills": ["red-green"],
                          "shared_skills": {"red-green": "/s/builtin/kits/tdd/skills/red-green"}}}},
    {"name": "mine", "kind": "user", "agents": {"claude": {"path": "/u/kits/mine/claude", "skills": ["notes"],
                                                           "commands": ["review.md"], "prompts": ["ask.md"],
                                                           "agents": ["helper.md"]}}},
]}


class Sai:
    def __init__(self, document=INVENTORY, error=None):
        self.document, self.error, self.asked = document, error, []

    def host_kits_inventory(self, host):
        self.asked.append(host)
        if self.error:
            raise ValueError(self.error)
        return self.document


@pytest.fixture
def at_once(monkeypatch):
    monkeypatch.setattr(kits_live_view, "background",
                        lambda work, owner=None, timeout=None, done=None, **kw: done(*_run(work)))


def _run(work):
    try:
        return work(), None
    except Exception as exc:  # noqa: BLE001
        return None, exc


def choices(dialog):
    return [(dialog.which.itemText(i), dialog.which.itemData(i)) for i in range(dialog.which.count())
            if dialog.which.itemData(i) is not None]


def test_the_kits_of_the_host_are_offered(qapp, at_once):
    sai = Sai()
    dialog = kits_live_view.GiveDialog(None, sai, host="ct1", start="web")
    assert sai.asked == ["ct1"], "read on the start's host"
    values = [value for _, value in choices(dialog)]
    assert values == ["default", "mine", "tdd"], "every kit but sandbox-ai's own, by name"
    dialog.which.setCurrentIndex(dialog.which.findData("tdd"))
    assert dialog.value.text() == "tdd" and dialog.values()[2:4] == ("kit", "tdd")


def test_a_skill_command_subagent_and_plugin_are_offered_with_the_path_attach_takes(qapp, at_once):
    dialog = kits_live_view.GiveDialog(None, Sai(), host="local", start="web")
    dialog.kind.setCurrentIndex(dialog.kind.findData("skill"))
    assert [value for _, value in choices(dialog)] == ["/s/builtin/kits/tdd/skills/red-green",
                                                       "/u/kits/mine/claude/skills/notes"], "each folder once"
    assert any("red-green" in text and "tdd" in text for text, _ in choices(dialog)), "named with its kit"
    dialog.which.setCurrentIndex(dialog.which.findData("/u/kits/mine/claude/skills/notes"))
    assert dialog.value.text() == "/u/kits/mine/claude/skills/notes"
    dialog.kind.setCurrentIndex(dialog.kind.findData("command"))
    assert [value for _, value in choices(dialog)] == ["/u/kits/mine/claude/commands/review.md",
                                                       "/u/kits/mine/claude/prompts/ask.md"]
    dialog.kind.setCurrentIndex(dialog.kind.findData("agent_file"))
    assert [value for _, value in choices(dialog)] == ["/u/kits/mine/claude/agents/helper.md"]
    dialog.kind.setCurrentIndex(dialog.kind.findData("plugin"))
    assert [value for _, value in choices(dialog)] == ["sandcastle@sandbox-ai"]


def test_free_text_still_works_and_a_given_value_stays(qapp, at_once):
    dialog = kits_live_view.GiveDialog(None, Sai(), host="local", start="web", kind="skill", value="/home/u/myskill")
    assert dialog.value.text() == "/home/u/myskill", "what the Kits page offered stays chosen"
    dialog.value.setText("/elsewhere/skill")
    assert dialog.values()[3] == "/elsewhere/skill"


def test_an_inventory_that_cannot_be_read_says_so_and_leaves_free_text(qapp, at_once):
    dialog = kits_live_view.GiveDialog(None, Sai(error="no sandbox-ai there"), host="ct1", start="web")
    assert choices(dialog) == [] and "no sandbox-ai there" in dialog.which_note.text()
    dialog.value.setText("tdd")
    assert dialog.values()[3] == "tdd"
