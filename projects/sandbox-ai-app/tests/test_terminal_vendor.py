"""The Terminals page fetches a missing xterm.js on request and works without a restart."""
import sys

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import terminal  # noqa: E402


def test_download_button_fetches_xterm_and_the_page_follows(qapp, tmp_path, monkeypatch, wait):
    web = tmp_path / "web"
    web.mkdir()
    script = tmp_path / "vendor_xterm.py"
    # A stand-in for scripts/vendor_xterm.py: writes the three files into --into.
    script.write_text("import sys, pathlib\n"
                      "target = pathlib.Path(sys.argv[sys.argv.index('--into') + 1]); target.mkdir(parents=True)\n"
                      "[(target / n).write_text('x') for n in ('xterm.js', 'xterm.css', 'addon-fit.js')]\n")
    monkeypatch.setattr(terminal, "MISSING", None)
    monkeypatch.setattr(terminal, "VENDOR_SCRIPT", script)
    page = terminal.TerminalsPage(web)
    assert not page.fetch.isHidden() and "is missing" in page.hint.text()
    page.vendor()
    assert wait(lambda: page.command is not None and not page.command.running, 30)
    assert terminal.available(web) == (True, "") and page.fetch.isHidden()
    assert page.hint.text() == "" and page.hint.isHidden(), "it works: nothing to say"


def test_a_failed_download_says_why_and_can_be_retried(qapp, tmp_path, monkeypatch, wait):
    script = tmp_path / "vendor_xterm.py"
    script.write_text("import sys\nprint('vendor_xterm: registry.npmjs.org: name not resolved', file=sys.stderr)\n"
                      "sys.exit(1)\n")
    monkeypatch.setattr(terminal, "MISSING", None)
    monkeypatch.setattr(terminal, "VENDOR_SCRIPT", script)
    page = terminal.TerminalsPage(tmp_path / "web")
    page.vendor()
    assert wait(lambda: page.command is not None and not page.command.running, 30)
    assert "name not resolved" in page.hint.text() and page.fetch.isEnabled() and not page.fetch.isHidden()


def test_without_qtwebengine_its_button_installs_it_and_offers_the_restart(qapp, tmp_path, monkeypatch, wait):
    """(user, 2026-12-23: "immer direkt aus der App eine Lösung") no command to copy: Install QtWebEngine runs pip
    into the app's Python (PySide6-Addons of this PySide6's version), then Restart the app."""
    monkeypatch.setattr(terminal, "MISSING", "No module named 'PySide6.QtWebEngineWidgets'")
    monkeypatch.delenv("SANDBOX_AI_APP_NO_WEBENGINE", raising=False)
    page = terminal.TerminalsPage(tmp_path / "web")
    assert "sandbox-ai-update" not in page.hint.text() and page.fetch.isHidden()
    assert not page.install_engine.isHidden() and page.restart_button.isHidden()
    import PySide6
    argv = terminal.webengine_install_argv()
    assert argv == [sys.executable, "-m", "pip", "install", f"PySide6-Addons=={PySide6.__version__}"]
    fake = tmp_path / "pip_fake.py"
    fake.write_text("import sys\nsys.exit(int(sys.argv[1]))\n")
    monkeypatch.setattr(terminal, "webengine_install_argv", lambda: [sys.executable, "-I", str(fake), "1"])
    page.install_webengine()
    assert wait(lambda: page.command is not None and not page.command.running, 30)
    assert "was not installed" in page.hint.text() and page.install_engine.isEnabled()
    monkeypatch.setattr(terminal, "webengine_install_argv", lambda: [sys.executable, "-I", str(fake), "0"])
    page.install_webengine()
    assert wait(lambda: page.command is not None and not page.command.running, 30)
    assert page.install_engine.isHidden() and not page.restart_button.isHidden()
    assert "next start" in page.hint.text()
