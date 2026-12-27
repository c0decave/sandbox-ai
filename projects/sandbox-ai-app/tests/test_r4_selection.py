"""Buttons that need a row say so greyed, never with a box after the click (dead-end audit r4 P16): the MCP
servers page's server and catalog buttons."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import widgets  # noqa: E402
from test_mcp_check_ui import homes, page, row_of  # noqa: E402,F401 - the fixtures


def one(page):  # noqa: F811
    return [page.attach_button, page.properties_button, page.restart_button, page.release_button, page.log_button]


def some(page):  # noqa: F811
    return [page.update_button, page.check_button, page.test_button]


def test_without_a_server_selected_its_buttons_are_greyed_with_the_reason(page):  # noqa: F811
    page.servers.clearSelection()
    for button in [*one(page), *some(page)]:
        assert not button.isEnabled(), button.text()
        assert "Select a server first." in button.toolTip(), button.text()
    assert page.check_all_button.isEnabled() and page.update_all_button.isEnabled(), "what needs no row stays"
    before = len(widgets.SHOWN)
    for button in [*one(page), *some(page)]:
        button.click()
    assert len(widgets.SHOWN) == before, "no box after a click"


def test_with_one_server_selected_they_work_and_with_two_only_those_for_several(page, monkeypatch):  # noqa: F811
    monkeypatch.setattr(page.sai, "mcp_attach_supported", lambda: True)
    page.servers.selectRow(row_of(page.servers, "time"))
    for button in [*some(page), page.properties_button, page.log_button]:
        assert button.isEnabled(), button.text()
    page.servers.selectAll()
    assert all(button.isEnabled() for button in some(page))
    assert not page.properties_button.isEnabled() and "one row" in page.properties_button.toolTip()
    page.servers.clearSelection()
    assert not page.check_button.isEnabled()


def test_the_catalogs_buttons_wait_for_an_entry(page):  # noqa: F811
    page.catalog.clearSelection()
    for button in (page.details_button, page.add_button, page.add_selected_button):
        assert not button.isEnabled(), button.text()
        assert "select an entry first" in button.toolTip(), button.text()
    assert page.load_button.isEnabled()


def test_the_credentials_remove_buttons_wait_for_a_row_or_a_typed_name(qapp, homes):  # noqa: F811
    from sandbox_ai_app import backend, credentials_page
    shown = credentials_page.CredentialsPage(backend.SandboxAI(), lambda *a, **kw: None)
    try:
        button = next(tab for tab in [shown, *shown.findChildren(QtWidgets.QWidget)]
                      if getattr(tab, "removable", None) is not None)
        assert not button.remove_button.isEnabled() and "Select a secret first." in button.remove_button.toolTip()
        button.name.setText("TOKEN")
        assert button.remove_button.isEnabled(), "the name typed is what Remove… takes"
        button.name.setText("")
        assert not button.remove_button.isEnabled()
        logins = [tab for tab in shown.findChildren(QtWidgets.QWidget)
                  if getattr(tab, "command", None) and hasattr(tab, "list") and hasattr(tab, "remove_button")]
        assert logins, "the login tabs"
        for tab in logins:
            tab.list.clearSelection()
            assert not tab.remove_button.isEnabled() and "Select a login first." in tab.remove_button.toolTip()
    finally:
        shown.close()
        shown.deleteLater()


# -- P12: a host that does not answer, on the MCP servers page ---------------------------------------------------------

def test_a_host_that_does_not_answer_is_said_beside_the_table_with_its_fix(page, monkeypatch):  # noqa: F811
    from sandbox_ai_app import ssh_offer
    monkeypatch.setattr(page, "host", lambda: "lab")
    page.show()
    page.servers_read(None, ValueError("@@@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @@@"))
    notice = page.servers_notice
    assert not notice.isHidden() and "REMOTE HOST IDENTIFICATION HAS CHANGED" in notice.text()
    assert notice.ssh_problem == ("lab", "host-key-changed"), "the notice's own fix button (ssh_offer.FixButton)"
    fixes = [b for b in page.findChildren(ssh_offer.FixButton) if not b.isHidden()]
    assert fixes, "a button beside the notice, not only the cell's right click"
    page.servers_read([], None)
    assert notice.isHidden() and not [b for b in page.findChildren(ssh_offer.FixButton) if not b.isHidden()]
