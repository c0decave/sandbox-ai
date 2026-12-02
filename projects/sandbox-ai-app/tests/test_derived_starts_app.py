"""Check 2 of "several agents" (2026-11-28, docs/reviews/multi-agent-2026-11-28/check-2-code.md), the app's part:
what the human must read about a start made on behalf of another (a team's lead prompt, a launcher's output) gets
room, and what the Add member dialog offers. Each finding has a test marked xfail(strict=True, reason="finding N"):
green as the code is, red once it is fixed (then the marker goes)."""
import importlib.util
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QMessageBox, QWidget  # noqa: E402

from sandbox_ai_app import agents_live_view, backend, widgets  # noqa: E402

CORE = Path(widgets.__file__).resolve().parents[3] / "sandbox"


def lead_prompt():
    """The words sandbox-ai gives a team's lead (team.lead_prompt), as `team from-session` returns them."""
    spec = importlib.util.spec_from_file_location("team_for_derived_starts_app", CORE / "team.py")
    team = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(team)
    return team.lead_prompt({"name": "web", "members": ["opencode"], "lead": "opencode", "roles": {}})


LAUNCHER_OUTPUT = "\n".join(f"agent-sandbox: step {n}: " + "a line of what the launcher said " * 3 for n in range(80))


@pytest.fixture
def shown(qapp, monkeypatch):
    """The boxes inform() shows (modal or not), instead of showing them."""
    found = []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(widgets, "show_veiled", lambda box: found.append(box))
    monkeypatch.setattr(widgets, "show_modeless", lambda box: found.append(box))
    yield found
    for box in found:
        box.deleteLater()


def test_a_long_message_gets_a_message_dialog(shown):
    widgets.inform(None, "Images", LAUNCHER_OUTPUT)
    assert isinstance(shown[-1], widgets.MessageDialog)


# (finding 11: fixed in 0.2.40 - a message with details is the app's own dialog)
def test_the_leads_words_after_make_it_a_team_get_room(shown):
    """Make it a team…: the lead's prompt (what the human copies to the lead) goes into QMessageBox's details box -
    a few lines high, not resizable - because only the TEXT decides between QMessageBox and MessageDialog (the
    reported K5)."""
    page = QWidget()
    page.refresh_soon = lambda again=False: None
    agents_live_view.Agents(page).made("web", {"team": "web", "prompt": lead_prompt()}, None)
    assert isinstance(shown[-1], widgets.MessageDialog), type(shown[-1]).__name__
    page.deleteLater()


# (finding 11: fixed in 0.2.40 - a message with details is the app's own dialog)
def test_long_details_of_a_short_message_get_room(shown):
    """The same for every caller with a short text and a launcher's output as details (images_page, board_view,
    hosts_page: up to 3000 characters of it)."""
    widgets.inform(None, "Images", "The build failed.", details=LAUNCHER_OUTPUT)
    assert isinstance(shown[-1], widgets.MessageDialog), type(shown[-1]).__name__


def test_qts_own_message_statics_give_a_long_text_room(qapp, monkeypatch):
    """QMessageBox.information/warning/critical (made non-blocking by widgets.nonblocking_dialogs) always build a
    QMessageBox, whatever the text: ui.py's Sessions message with a refusal's words, main.py's start error, the VPN
    page's error and "Not started" with a whole command line go there, not into a MessageDialog."""
    made = []

    def captured(box):
        made.append(box)
        return int(QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "exec", captured)
    QMessageBox.information(None, "Sessions", LAUNCHER_OUTPUT)
    assert made and isinstance(made[-1], widgets.MessageDialog), type(made[-1]).__name__


def test_add_member_asks_for_its_agent_role_and_mode(qapp):
    dialog = agents_live_view.MemberDialog(None, "web", ["opencode"])
    assert dialog.agent.findData("opencode") == -1 and dialog.agent.findData("codex") >= 0
    dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
    dialog.mode.setCurrentIndex(dialog.mode.findData("high"))
    assert dialog.value() == ("codex", None, {"--mode": "high"})
    dialog.deleteLater()


def test_add_member_offers_what_team_add_member_takes(qapp):
    """`team add-member` takes --model, --llm and --vpn for the new member (and backend.team_add_member passes them);
    the app's Add member… asks for the security mode only - a member that must reach the lead's model server, or
    go behind another VPN, cannot be added from the app."""
    dialog = agents_live_view.MemberDialog(None, "web", ["opencode"])
    names = {name for name in ("model", "llm", "vpn") if hasattr(dialog, name)}
    dialog.deleteLater()
    assert names == {"model", "llm", "vpn"}, names


def test_the_backend_passes_a_members_own_options(qapp, monkeypatch):
    """What finding 13's dialog would give is there below it already."""
    said = []
    sai = backend.SandboxAI.__new__(backend.SandboxAI)
    monkeypatch.setattr(sai, "agents_json", lambda host, words, **kw: said.append(words) or {"ok": True},
                        raising=False)
    sai.team_add_member("local", "web", "codex", own={"--llm": "macbook", "--model": "qwen3"}, vpn="tor",
                        dry_run=True)
    words = said[-1]
    assert "--llm" in words and "macbook" in words and "--vpn" in words and "tor" in words
