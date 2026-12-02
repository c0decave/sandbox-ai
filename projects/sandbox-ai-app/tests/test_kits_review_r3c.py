"""Third review of the kits (0.2.54), app side: each test failed before its fix and stays as the regression."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend  # noqa: E402

from test_agent_parts_tab import select, tab, wait  # noqa: E402,F401 - shared fixtures
from test_projects import env, window  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_the_preview_of_a_part_goes_when_the_part_does(tab, wait, qapp):
    """The preview kept the text of a part after the part left the list (a filter, Read again, a deselection): nothing
    was selected and the pane still showed one - and a read still on its way landed there after the deselection."""
    from conftest import wait_until
    select(tab, "claude:skill:pdf")
    assert wait(lambda: "scripts/fill.py" in tab.preview.toPlainText())
    tab.filter.setText("fix a bug")  # the skill is no longer in the list
    assert tab.tree.selectedItems() == [] and tab.preview.toPlainText() == ""
    tab.filter.setText("")
    select(tab, "claude:skill:pdf")
    tab.tree.clearSelection()  # deselected while its read is on its way
    wait_until(qapp, lambda: False, 0.5)
    assert tab.preview.toPlainText() == ""
