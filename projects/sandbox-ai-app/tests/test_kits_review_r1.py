"""Findings of the kits review r1 (0.2.54), app side: each test failed before its fix and stays as the regression."""
import copy
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend  # noqa: E402

from test_kits_page import INVENTORY, agent_entry, fake, select_kit, wait  # noqa: E402,F401 - shared fixtures
from test_projects import env, window  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_a_skill_of_a_built_in_kit_with_shared_skills_is_given_from_its_real_folder(fake, monkeypatch):
    """"Give to a running sandbox…" of a skill chosen in What it brings built AGENT/skills/NAME, a folder that does not
    exist for a built-in kit whose skills are one folder beside its agents (kitctl: shared_skills)."""
    page = fake.kits
    inventory = copy.deepcopy(INVENTORY)
    inventory["kits"].append({"name": "tdd", "kind": "builtin", "path": "/sai/kits/tdd", "editable": False,
                              "replaced": [], "description": None, "agents": {"claude": agent_entry(
                                  path="/sai/kits/tdd/claude", skills=["tdd"],
                                  shared_skills={"tdd": "/sai/kits/tdd/skills/tdd"})}})
    page.show_inventory(inventory)
    select_kit(page, "builtin", "tdd")
    top = page.tree.topLevelItem(0)
    skill = top.child(0).child(0)
    assert skill.text(0) == "tdd"
    assert skill.data(0, widgets_role()) == ("skill", "/sai/kits/tdd/skills/tdd")
    page.tree.setCurrentItem(skill)
    assert page.given() == ("skill", "/sai/kits/tdd/skills/tdd")


def widgets_role():
    from PySide6.QtCore import Qt
    return Qt.ItemDataRole.UserRole


from sandbox_ai_app import widgets  # noqa: E402
from test_agent_parts_tab import fill_dialog, select, tab, wait as parts_wait  # noqa: E402,F401 - shared fixtures


def test_importing_into_a_kit_named_default_says_why_nothing_happens(tab, monkeypatch):
    """`default` and `built-in` are no kits of yours; the dialog closed with OK and nothing happened, without a word
    (the Kits page's own target dialog says "is not a valid name")."""
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    select(tab, "claude:skill:pdf")
    fill_dialog(monkeypatch, kit="", new_name="default")
    before = len(widgets.SHOWN)
    tab.import_into_kit()
    assert tab.calls == []
    assert len(widgets.SHOWN) > before and "default" in widgets.SHOWN[-1][1], "it says why"
