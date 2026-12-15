"""The icon of a host shell's tab (user 2026-12-15): ">_" in the theme's warning red, a server or a cloud behind it on
another host; given again when the shell is docked back into the tabs; the tooltip and the accessible description
keep saying it runs outside the sandbox. (The shell's own fixtures: test_host_shell.py.)"""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtGui import QColor  # noqa: E402
from sandbox_ai_app import host_shell as H, theme  # noqa: E402
from test_host_shell import opened, page, session  # noqa: E402,F401
from test_tab_icons import hosts, same_icon, shown  # noqa: E402
from test_terminal_reopen import sai, stub_web, terminal  # noqa: E402,F401
from sandbox_ai_app import tab_icons  # noqa: E402


def test_a_host_shell_is_red_with_the_host_behind_it_on_another_host(page, sai, monkeypatch, qapp, wait):
    view = opened(page, qapp, wait)
    assert view.tab_kind == "host_shell"
    assert same_icon(shown(page, view), "tab-host-shell", "host_shell")
    assert QColor(tab_icons.tint("host_shell")) == QColor(theme.color("bad"))
    assert "outside the sandbox" in page.tabs.tabToolTip(page.tabs.indexOf(view))
    assert view.accessibleDescription() == "Host shell, on this computer"
    hosts(sai, monkeypatch, ct1="u@203.0.113.9", lab="u@192.168.1.5")
    H.of(view).host = "ct1"
    view.start_host = "ct1"
    page.host_shells.mark_tab(view, page.tabs.indexOf(view))
    assert same_icon(shown(page, view), "tab-host-shell-cloud", "host_shell")
    assert view.accessibleDescription() == "Host shell, on ct1 (a cloud)"
    H.of(view).host = "lab"
    view.start_host = "lab"
    page.host_shells.mark_tab(view, page.tabs.indexOf(view))
    assert same_icon(shown(page, view), "tab-host-shell-server", "host_shell")


def test_a_host_shell_docked_back_into_the_tabs_gets_its_icon_again(page, qapp, wait):
    view = opened(page, qapp, wait)
    frame = page.host_shells.to_window(view)
    assert frame is not None
    page.host_shells.to_tabs(view)
    assert same_icon(shown(page, view), "tab-host-shell", "host_shell")


