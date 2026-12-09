"""MCP servers page: several catalog entries at once (user 2026-12-09: "in MCP-Server ... Option fuer alles
installieren"): Add selected and Add all add each entry with its defaults, one `sandbox-ai mcp add` after the other, the
progress in the page's message and a summary at the end. An entry that needs something of the human's - a folder or a
variable (a secret), a signed image, a signed catalog, the local network - is skipped and named with the reason, never
guessed; what is there already is not added again. Asked once first; the entries are in the right-click menu too."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, widgets  # noqa: E402
from test_mcp_limits_ui import homes, sai  # noqa: E402,F401 - the isolated home and sandbox-ai

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
DIGEST = "sha256:" + "a" * 64
GOOD = {"state": "good"}


def entry(name, **more):
    return {"id": f"mcp:{name}", "name": name, "title": name, "kind": "oci", "image": f"ghcr.io/x/{name}",
            "digest": DIGEST, "network": "none", "_signature": GOOD, **more}


ENTRIES = [
    ("mcp", entry("alpha")),
    ("mcp", entry("beta")),
    ("mcp", entry("needs-key", env=[{"name": "API_KEY", "required": True, "secret": True}])),
    ("mcp", entry("needs-folder", mounts=[{"target": "/work", "required": True}])),
    ("mcp", entry("unbuilt", digest=None)),
    ("mcp", entry("unsigned", _signature={"state": "unsigned"})),
    ("mcp", entry("lanny", network="lan")),
    ("mcp", entry("optional", env=[{"name": "FLAG", "required": False, "secret": False}],
                  mounts=[{"target": "/out"}])),
]


@pytest.fixture
def page(qapp, homes, sai, monkeypatch):
    from sandbox_ai_app import ui
    monkeypatch.setattr(ui, "background", lambda function, *args, done, **kw: done(function(*args), None))
    sai.ran, sai.statuses = [], {}

    def host_run(host, *args, timeout=120, input=None):
        sai.ran.append(args)
        return sai.statuses.get(args[-1], (0, "", ""))
    monkeypatch.setattr(sai, "host_run", host_run)
    shown = ui.McpPage(sai)
    shown.refresh = lambda: sai.ran.append(("refresh",))
    shown.catalog_loaded((ENTRIES, []), None)
    yield shown
    shown.close()


def select(page, *names):
    page.catalog.clearSelection()
    sel = page.catalog.selectionModel()
    for row in range(page.catalog.rowCount()):
        if page.catalog.item(row, 0).text().split(":")[-1] in names:
            sel.select(page.catalog.model().index(row, 0),
                       sel.SelectionFlag.Select | sel.SelectionFlag.Rows)


def adds(sai):
    return [args[-1] for args in sai.ran if args[:2] == ("mcp", "add")]


def test_add_selected_adds_each_with_its_defaults_one_after_the_other(page, sai):
    select(page, "alpha", "beta")
    page.add_selected()
    assert adds(sai) == ["mcp:alpha", "mcp:beta"]
    assert all(args[:2] == ("mcp", "add") for args in sai.ran if args[0] != "refresh")
    assert ("refresh",) in sai.ran, "the list is read again at the end"
    assert "alpha" in page.catalog_status.text() and "beta" in page.catalog_status.text()
    assert widgets.SHOWN and widgets.SHOWN[0][0] == "Add servers" and "2 servers" in widgets.SHOWN[0][1]


def test_add_all_skips_what_needs_the_human_and_names_why(page, sai):
    page.add_all()
    assert adds(sai) == ["mcp:alpha", "mcp:beta", "mcp:optional"], "only what needs nothing of the human's"
    question = widgets.SHOWN[0][1]
    for name, why in (("needs-key", "API_KEY"), ("needs-folder", "/work"), ("unbuilt", "no signed image"),
                      ("unsigned", "not signed"), ("lanny", "local network")):
        assert name in question and why in question, (name, why)
    summary = widgets.SHOWN[-1]
    assert "Skipped" in summary[1] and "needs-key" in (summary[2] or "")


def test_a_failed_one_is_named_and_the_others_still_run(page, sai):
    sai.statuses["mcp:alpha"] = (1, "", "mcp add: alpha: the image could not be pulled")
    page.add_selected_names = None
    select(page, "alpha", "beta")
    page.add_selected()
    assert adds(sai) == ["mcp:alpha", "mcp:beta"]
    assert "Failed: mcp:alpha" in page.catalog_status.text() and "beta" in page.catalog_status.text()
    assert "could not be pulled" in widgets.SHOWN[-1][2]


def test_what_is_there_already_is_not_added_again(page, sai):
    page.servers.setRowCount(1)
    page.servers.setItem(0, 0, QtWidgets.QTableWidgetItem("alpha"))
    page.add_all()
    assert adds(sai) == ["mcp:beta", "mcp:optional"]
    select(page, "alpha")
    sai.ran.clear()
    widgets.SHOWN.clear()
    page.add_selected()
    assert adds(sai) == [] and "is there already" in widgets.SHOWN[-1][1]


def test_a_question_declined_adds_nothing(page, sai, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    select(page, "alpha")
    page.add_selected()
    assert adds(sai) == []


def test_nothing_selected_says_so(page, sai):
    page.catalog.clearSelection()
    page.add_selected()
    assert adds(sai) == [] and "select an entry" in widgets.SHOWN[-1][1]


def test_the_buttons_are_there_and_in_the_right_click_menu(page):
    names = [text for text, _ in widgets.menu_entries(widgets.menu_of(page.catalog))]
    assert "Add selected" in names and "Add all" in names and "Add…" in names
    assert page.add_selected_button.text() == "Add selected" and page.add_all_button.text() == "Add all"
    select(page, "alpha", "beta")
    assert not page.add_button.isEnabled(), "Add… acts on one entry: greyed out while several are selected"
    assert page.add_selected_button.isEnabled()


def test_a_second_run_is_not_started_while_one_goes(page, sai, monkeypatch):
    page.add_queue = ["mcp:alpha"]
    select(page, "beta")
    page.add_selected()
    assert adds(sai) == [] and "wait" in widgets.SHOWN[-1][1].lower()


def test_a_skipped_entry_says_why_on_its_row_and_is_one_click_from_add(page, sai):
    """User 2026-12-09: skipped ones are listed with the reason, each addable one by one from there."""
    select(page, "alpha", "needs-key")
    page.add_selected()
    row = widgets.find_row(page.catalog, "mcp:needs-key")
    assert "API_KEY" in page.catalog.item(row, 0).toolTip()
    assert [page.catalog.item(r, 0).text() for r in widgets.selected_rows(page.catalog)] == ["mcp:needs-key"]
    assert page.add_button.isEnabled(), "Add… takes it from here, asking for its value"


def test_stop_adding_leaves_the_ones_waiting_and_names_them(page, sai, monkeypatch):
    """A long list (Add all) can be stopped: the server being added goes on, the rest is left and named."""
    from sandbox_ai_app import ui
    waiting = []
    monkeypatch.setattr(ui, "background", lambda function, *args, done, **kw: waiting.append((function, done)))
    select(page, "alpha", "beta", "optional")
    page.add_selected()
    assert len(waiting) == 1 and not page.add_stop_button.isHidden()
    page.add_stop_button.click()
    assert page.add_stop_button.isHidden() and page.add_queue == []
    function, done = waiting.pop()
    done(function(), None)
    assert adds(sai) == ["mcp:alpha"], "the one that ran was finished, no other started"
    said = page.catalog_status.text()
    assert "Added 1: mcp:alpha" in said and "Stopped, not added: mcp:beta, mcp:optional" in said
    assert page.add_stopped == [] and page.add_stop_button.isHidden()
    assert widgets.SHOWN[-1][0] == "Add servers"
