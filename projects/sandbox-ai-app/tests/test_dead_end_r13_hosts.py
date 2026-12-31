"""Dead-end round R13 of the 0.2.90 gate (hosts, second pass), the app's Hosts page (offscreen): a host whose
sandbox-ai is a pip installation only - Uninstall… was a dialog whose table said "remove that one there as it was
installed, e.g. pip uninstall ...", its OK disabled. Now its own uninstall runs there, in a terminal tab."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, widgets  # noqa: E402
from sandbox_ai_app.hosts_page import HostsPage  # noqa: E402

from test_hosts_page import choose, env  # noqa: E402,F401 - (the fixture)

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

PIP = [{"kind": "pip", "version": "0.2.89", "path": "/usr/lib/python3/site-packages/sandbox_ai", "terminal": True,
        "commands": True}]


def test_uninstall_of_a_pip_only_host_runs_its_own_uninstall_there(qapp, env, monkeypatch):  # noqa: F811
    import sandbox_ai_app.hosts_page as hp
    sai = backend.SandboxAI()
    if not sai.hosts_supported() or not sai.host_uninstall_supported():
        pytest.skip("this sandbox-ai cannot uninstall on hosts")
    sai.host_add("ct1", "admin@192.0.2.10", 22, "", "")
    monkeypatch.setattr(sai, "host_statuses", lambda refresh=False, cached=True: {
        "ct1": {"version": "0.2.89", "kind": "pip", "update": False, "installations": PIP}})
    monkeypatch.setattr(sai, "host_run", lambda name, *args, timeout=120: (0, "{}", ""))
    monkeypatch.setattr(sai, "host_terminal", lambda name, *args, env=None: ["ssh", "-tt", name, "sandbox-ai", *args])

    class Never(hp.UninstallDialog):
        def exec(self):
            raise AssertionError("no dialog whose table only says what to type there")
    monkeypatch.setattr(hp, "UninstallDialog", Never)
    opened = []
    page = HostsPage(sai, lambda argv, title: opened.append((argv, title)))
    choose(page, "ct1")
    assert page.uninstall_button.isEnabled()
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "purge")
    widgets.SHOWN.clear()
    page.uninstall()
    assert "pip installation 0.2.89" in widgets.SHOWN[-1][1], widgets.SHOWN
    assert opened == [(["ssh", "-tt", "ct1", "sandbox-ai", "uninstall", "--purge"], "ct1: uninstall")], opened
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    page.uninstall()
    assert len(opened) == 1, "Cancel: nothing runs"
    page.close()
