"""Tor Browser (--browser torbrowser) in the app, offscreen: its Browser tab (what passes it is said there, its New
identity asks its container to start it again - a private file beside its VNC socket), the board's Browser part (its
security level, what the board says before the launcher: no Tor profile, the agent's control, the level without it;
Tor Browser greyed out with why until a VPN profile is chosen) and the Start page's form (the same)."""
import os
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from PySide6.QtCore import Qt  # noqa: E402

from sandbox_ai_app import backend, board as B, vnc_view as V  # noqa: E402


def record(tmp_path, **more):
    return {"browser": {"kind": "torbrowser", "control": "human", "vnc": str(tmp_path / "x.browser-vnc" / "vnc.sock"),
                        "tor": True, "inspected": False, **more}}


def test_the_browser_tab_of_tor_browser_says_what_passes_it(qapp, tmp_path):
    browser = V.browser_record(type("Instance", (), {"record": record(tmp_path)})())
    assert browser is not None and browser["kind"] == "torbrowser" and V.tor_of(browser) == "torbrowser"
    window = V.BrowserWindow("Browser", tmp_path / "none" / "vnc.sock", tor=V.tor_of(browser))
    text = window.note.text()
    assert "This is Tor Browser, yours alone" in text and "not inspected" in text
    assert "privacy check of uploads" in text and "sandbox-ai net cut still stops it" in text
    assert "not Tor Browser" not in text
    assert not window.identity.isHidden() and window.identity.text() == "New identity"
    for kind in ("chromium", "firefox", None):
        other = V.BrowserPanel("Browser", tmp_path / "none" / "vnc.sock", tor=kind)
        assert other.identity.isHidden()
    window.close()


def test_new_identity_asks_its_container_with_a_private_file(qapp, tmp_path):
    folder = tmp_path / "run.browser-vnc"
    folder.mkdir(mode=0o700)
    panel = V.BrowserPanel("Browser", folder / "vnc.sock", tor="torbrowser")
    assert panel.new_identity() is True
    path = folder / V.NEW_IDENTITY
    assert path.read_text() == "1\n" and (path.stat().st_mode & 0o777) == 0o600
    assert "Tor Browser starts again" in panel.status.text()
    assert not [p for p in folder.iterdir() if p.name.startswith(".")]  # (written whole: no half file left)
    gone = V.BrowserPanel("Browser", tmp_path / "gone" / "vnc.sock", tor="torbrowser")
    assert gone.new_identity() is False and "No new identity" in gone.status.text()
    panel.shutdown()
    gone.shutdown()


def test_the_name_of_the_request_is_the_containers():
    import importlib.util
    home = Path(os.environ.get("SANDBOX_AI_HOME") or Path(__file__).resolve().parents[3])
    path = home / "sandbox" / "browser.py"
    if not path.exists():
        pytest.skip("needs the sandbox-ai checkout (SANDBOX_AI_HOME)")
    spec = importlib.util.spec_from_file_location("browser_for_app_tests", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.NEW_IDENTITY == V.NEW_IDENTITY


@pytest.fixture
def sai(tmp_path, monkeypatch):
    if not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"):
        pytest.skip("set SANDBOX_AI_HOME to a sandbox-ai checkout")
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    return backend.SandboxAI()


def texts(sai, argv, **kwargs):
    board = B.from_argv(sai, "claude", argv)
    return [problem.text for problem in B.problems(sai, board, **kwargs) if problem.level == "error"]


def test_the_board_says_what_the_launcher_would_refuse(sai):
    assert B.KINDS["browser"].options[-1] == "--browser-tor-security"
    assert B.OWNER["--browser-tor-security"] == "browser"
    board = B.from_argv(sai, "claude", ["--browser", "torbrowser", "--browser-tor-security", "safest"])
    assert board.first("browser").props["--browser-tor-security"] == "safest"
    found = texts(sai, ["--browser", "torbrowser"])
    assert any("only with a Tor profile as the VPN" in text for text in found)
    found = texts(sai, ["--vpn", "anon", "--browser", "torbrowser", "--browser-control", "both"])
    assert not any("the agent cannot drive it" in text for text in found)  # (a note, no gate: 2026-11-29)
    assert not any("Tor profile" in text for text in found)
    _, said = B.badges(B.from_argv(sai, "claude", ["--vpn", "anon", "--browser", "torbrowser", "--browser-control",
                                                   "both"]))
    assert any("The agent drives Tor Browser" in badge.text and "allow-list" in badge.text and
               "DNS blocklists" in badge.text and "secret guard" in badge.text for badge in said)  # (r4-1)
    assert any("{kind}" not in text and "wireguard profile" in text
               for text in texts(sai, ["--vpn", "home", "--browser", "torbrowser"], vpn_types={"home": "wireguard"}))
    assert not any("Tor Browser" in text for text in texts(sai, ["--vpn", "anon", "--browser", "torbrowser"],
                                                           vpn_types={"anon": "tor"}))
    assert any("security level is Tor Browser's" in text
               for text in texts(sai, ["--browser", "chromium", "--browser-tor-security", "safer"]))
    # Where the risks are listed: past the connection proxy, not inspected.
    _, found = B.badges(B.from_argv(sai, "claude", ["--vpn", "anon", "--browser", "torbrowser"]))
    assert any("past the connection proxy" in badge.text and "not inspected" in badge.text for badge in found)


def test_the_start_form_offers_tor_browser_only_with_a_vpn_profile(qapp, sai):
    from sandbox_ai_app import ui
    form = ui.OptionsForm(sai.options())
    try:
        box = form.widgets["--browser"]
        index = box.findText("torbrowser")
        assert index > 0
        model = box.model()
        assert not model.flags(model.index(index, 0)) & Qt.ItemFlag.ItemIsEnabled
        assert "Only with a Tor profile" in str(model.data(model.index(index, 0), Qt.ItemDataRole.ToolTipRole))
        vpn = form.widgets["--vpn"]
        vpn.setEditText("anon") if hasattr(vpn, "setEditText") else vpn.setText("anon")
        form.changed.emit()
        assert model.flags(model.index(index, 0)) & Qt.ItemFlag.ItemIsEnabled
        assert "not inspected" in str(model.data(model.index(index, 0), Qt.ItemDataRole.ToolTipRole))
        assert form.labels["--browser-tor-security"] is not None
    finally:
        form.deleteLater()


def test_the_guided_setup_asks_for_tor_browser_and_its_level():
    from sandbox_ai_app import guide
    questions = {question.key: question for question in guide.NODE_QUESTIONS["browser"]}
    assert dict(questions["--browser"].choices)["torbrowser"] == "Tor Browser"
    assert [value for value, _ in questions["--browser-tor-security"].choices] == ["", "standard", "safest"]
    assert set(B.KINDS["browser"].options) == set(questions)


def test_the_frame_names_tor_browser_and_its_right_click_has_new_identity(qapp, tmp_path):
    panel = V.BrowserPanel("Browser", tmp_path / "none" / "vnc.sock", tor="torbrowser", kind="torbrowser", name="anon")
    assert panel.frame_text() == "AI sandbox anon: its browser (Tor Browser) · behind Tor · for you only"
    assert "identity" in [entry[0] for entry in panel.commands() if entry]
    plain = V.BrowserPanel("Browser", tmp_path / "none" / "vnc.sock", kind="chromium", name="anon")
    assert "identity" not in [entry[0] for entry in plain.commands() if entry]
