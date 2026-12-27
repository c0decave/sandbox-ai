"""The app without a usable sandbox-ai asks at its start and goes on (dead-end audit r2 A1, S3): a wrong or vanished
"sandbox-ai folder" of the Settings no longer locks the user out (a box with OK, then the end), and without sandbox-ai
the app offers to install it or to choose its folder - no "install it (install.sh, pip or pipx)" to read."""
import json
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, first_start, main  # noqa: E402


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("SANDBOX_AI_HOME", raising=False)
    monkeypatch.setattr(first_start, "nearby", lambda package=None: None)
    # (a sandbox-ai command is installed, whatever this machine has: "Use the installed sandbox-ai" is the way then;
    # without one, Install is offered beside it - test_r6_low)
    monkeypatch.setattr(first_start, "installed", lambda: True)
    return tmp_path


def checkout(folder):
    (folder / "sandbox").mkdir(parents=True)
    for name in ("agent_sandbox.py", "main.py"):
        (folder / "sandbox" / name).write_text("")
    return str(folder)


def settings():
    try:
        return json.loads(backend.settings_file().read_text())
    except FileNotFoundError:
        return {}


def loader(good):
    """backend.SandboxAI as locate decides: loads while $SANDBOX_AI_HOME is unset (GOOD: installed) or holds one."""
    def load():
        folder = os.environ.get("SANDBOX_AI_HOME")
        if folder and not first_start.holds(folder):
            raise backend.Unavailable(f"SANDBOX_AI_HOME={folder} holds no sandbox-ai")
        if not folder and not good():
            raise backend.Unavailable("sandbox-ai was not found: install it")
        return ("sai", folder)
    return load


def answers(*keys):
    asked, left = [], list(keys)

    def choose(parent, title, text, choices, cancel=None, destructive=()):
        asked.append((title, text, [key for key, _label in choices], cancel))
        return left.pop(0) if left else None
    choose.asked = asked
    return choose


def test_a_vanished_settings_folder_is_taken_back_and_the_start_goes_on(home, monkeypatch):
    gone = str(home / "gone")
    backend.write_private_json(backend.settings_file(), {"sandbox_ai_home": gone, "theme": "dark"})
    monkeypatch.setenv("SANDBOX_AI_HOME", gone)  # (as main sets it from the setting)
    choose = answers("installed")
    found = first_start.recover(backend.Unavailable("x"), gone, choose=choose, load=loader(lambda: True))
    assert found == ("sai", None)
    title, text, keys, cancel = choose.asked[0]
    assert title == "sandbox-ai not found" and gone in text and "Settings" in text
    assert keys == ["installed", "choose"] and cancel == "Quit"
    assert settings() == {"sandbox_ai_home": "", "theme": "dark"}, "the setting is taken back, the others kept"


def test_another_folder_is_chosen_checked_and_kept(home, monkeypatch):
    gone, good = str(home / "gone"), checkout(home / "tree")
    monkeypatch.setenv("SANDBOX_AI_HOME", gone)
    picked = [str(home), good]
    choose = answers("choose", "choose")
    found = first_start.recover(backend.Unavailable("x"), gone, choose=choose, pick=lambda: picked.pop(0),
                                load=loader(lambda: False))
    assert found == ("sai", good) and settings()["sandbox_ai_home"] == good
    assert "holds no sandbox-ai" in choose.asked[1][1].split("\n")[0], "a folder without it: said first, asked again"


def test_without_sandbox_ai_it_is_installed_and_the_start_goes_on(home, monkeypatch):
    installed = []
    choose = answers("install")
    found = first_start.recover(backend.Unavailable("sandbox-ai was not found"), None, choose=choose,
                                installer=lambda: installed.append(1) or (True, ""), load=loader(lambda: installed))
    assert found == ("sai", None) and installed == [1]
    title, text, keys, _cancel = choose.asked[0]
    assert text.startswith("sandbox-ai is not installed.") and first_start.INSTALLER in text
    assert keys == ["install", "choose"]
    assert "install.sh, pip or pipx" not in text


def test_an_install_that_failed_is_said_and_asked_again_and_quit_ends(home):
    choose = answers("install")
    found = first_start.recover(backend.Unavailable("x"), None, choose=choose,
                                installer=lambda: (False, "curl: (6) Could not resolve host"),
                                load=loader(lambda: False))
    assert found is None and len(choose.asked) == 2
    assert choose.asked[1][1].startswith("Not installed: curl: (6) Could not resolve host")


def test_the_checkout_the_app_lies_in_is_offered(home, monkeypatch):
    tree = checkout(home / "tree")
    monkeypatch.setattr(first_start, "nearby", lambda package=None: tree)
    choose = answers("near")
    assert first_start.recover(backend.Unavailable("x"), None, choose=choose, load=loader(lambda: False)) == \
        ("sai", tree)
    assert choose.asked[0][2] == ["near", "install", "choose"]


def test_nearby_finds_the_checkout_around_the_app(home, monkeypatch):
    monkeypatch.undo()
    tree = home / "tree"
    checkout(tree)
    package = tree / "projects" / "sandbox-ai-app" / "sandbox_ai_app"
    package.mkdir(parents=True)
    assert first_start.nearby(package) == str(tree.resolve())
    assert first_start.nearby(home / "a" / "b" / "c") is None


def test_the_installer_runs_with_its_output_shown_and_reports_its_end(qapp, home, monkeypatch):
    from sandbox_ai_app import widgets
    widgets.nonblocking_dialogs()
    fine = first_start.InstallDialog(["sh", "-c", "echo installing; echo done"])
    fine.exec()
    assert fine.outcome == (True, "") and "installing" in fine.text()
    broken = first_start.InstallDialog(["sh", "-c", "echo 'curl: (6) no host' >&2; exit 6"])
    from PySide6.QtCore import QTimer
    QTimer.singleShot(3000, broken.dialog.reject)
    broken.exec()
    assert broken.outcome == (False, "curl: (6) no host"), "it stays open with what it said until it is closed"
    assert first_start.INSTALL[-1].startswith("https://") and "--proto" in first_start.INSTALL[2]


def test_main_asks_instead_of_ending_with_a_box(home, monkeypatch, qapp):
    """Through main(): the question is asked (Quit here), no box with OK."""
    from sandbox_ai_app import widgets
    monkeypatch.setenv("SANDBOX_AI_HOME", str(home / "nothing"))
    monkeypatch.setenv("SANDBOX_AI_APP_ANOTHER", "1")
    monkeypatch.setattr(widgets, "warn", lambda *a, **k: pytest.fail("a box with OK"))
    asked = []
    monkeypatch.setattr(first_start, "recover", lambda exc, override=None: asked.append((str(exc), override)))
    monkeypatch.setattr(main, "broken_pyside", lambda: None)
    assert main.main(["sandbox-ai-app"]) == 1
    assert asked and "holds no sandbox-ai" in asked[0][0]
