"""Kits with a host chosen (0.2.87, remote parity): Use in the current project… adds the kit to a project file of
that host (its folder chosen there; written and trusted there), and Install/Update plugins send `plugins all` as on
this machine (claude only where that host's sandbox-ai knows no `all` yet). Offscreen."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, host_project, kits_page, remote_chooser, widgets  # noqa: E402

from test_kits_marketplaces import on_ct1, remote  # noqa: E402,F401 - shared fixtures
from test_projects import env  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_a_kit_is_used_in_a_project_of_the_host(qapp, remote, monkeypatch):
    sai = remote
    page = on_ct1(sai, qapp)
    page.table.selectRow(widgets.find_row(page.table, "user:mine"))
    assert page.use_button.isEnabled()  # (before: "The current project is on this machine")
    written = []
    monkeypatch.setattr(remote_chooser, "choose_folder", lambda *a, **k: "/srv/p")
    monkeypatch.setattr(host_project, "read", lambda sai_, host, folder: {
        "version": 1, "agent": "claude", "options": ["--allow-pypi"]})
    monkeypatch.setattr(host_project, "ask_and_write", lambda parent, sai_, host, folder, document, intro, **k:
                        written.append((host, folder, document, intro)))
    page.use()
    assert written[0][:3] == ("ct1", "/srv/p", {"version": 1, "agent": "claude",
                                                "options": ["--allow-pypi", "--kit", "mine"]})
    assert "/srv/p/.sandbox-ai.json" in written[0][3]
    monkeypatch.setattr(host_project, "read", lambda sai_, host, folder: {
        "version": 1, "agent": "claude", "options": ["--kit", "mine"]})
    said = []  # (a pure confirmation: a short notice that goes by itself, no OK box - test_live_regressions_toasts)
    monkeypatch.setattr(kits_page, "short_notice", lambda parent, title, text, **k: said.append(text))
    page.use()
    assert len(written) == 1 and "uses it already" in said[-1]
    monkeypatch.setattr(host_project, "read", lambda sai_, host, folder: None)
    page.use()
    assert len(written) == 1 and "/srv/p/.sandbox-ai.json cannot be read" in widgets.SHOWN[-1][1]
    page.deleteLater()


def test_plugins_all_on_a_host_and_claude_where_it_is_not_known(qapp, remote):
    sai = remote
    page = on_ct1(sai, qapp)
    page.install(update=True)
    assert ("ct1", ("plugins", "all", "--update")) in sai.asked
    assert ("ct1", ("plugins", "claude", "--update")) not in sai.asked
    sai.answers[("ct1", ("plugins", "all"))] = (2, "", "error: argument agent: invalid choice: 'all'")
    page.install(update=False)
    assert sai.asked[-1] == ("ct1", ("plugins", "claude")) or ("ct1", ("plugins", "claude")) in sai.asked
    page.deleteLater()
