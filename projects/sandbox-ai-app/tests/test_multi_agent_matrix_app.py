"""Several agents, check 1 of 2 (2026-11-28, docs/reviews/multi-agent-2026-11-28/check-1-matrix.md): the app's
flows for several agents - Agents › Add agent…, Make it a team…, Add member… on the Sessions page, the Operator's
restart offer - offscreen, in English and German, with the words the real sandbox-ai gives (taken from its runs on a
fake host: the texts below are what `agents list`, `agents add` and `team add-member` answered there). Readable
without scrolling a tiny box (K5), and what a dialog promises is what follows (K6). Passing where it works,
xfail(strict) with the finding where it does not."""
import json
from types import SimpleNamespace

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import agents_live_view, backend, i18n, operator_window, widgets  # noqa: E402

from test_agents_live_app import answer, chosen, listed, opened, session  # noqa: E402
from test_layout import clipped, settle  # noqa: E402
from test_live_mcp_ui import at_once, page_on, sai, ui  # noqa: E402,F401 - shared fixtures

# What sandbox-ai said in those runs (check-1-matrix.md, section "the texts").
WHY_IMAGE = ("Codex cannot join p1 while it runs: the sandbox's image holds claude, not Codex (a team image has it). A "
             "new start gives it (the sandbox is started again, its conversation continues): sandbox-ai resume p1 "
             "--restart --with codex")
WHY_BWRAP = ("Codex cannot join p1 while it runs: Codex is added while a sandbox runs only with Podman (with "
             "Bubblewrap the host's own program is mounted at the start). A new start gives it (the sandbox is started "
             "again, its conversation continues): sandbox-ai resume p1 --restart --with codex")
WHY_LLM = "--with: each agent reaches its own provider, which --llm keeps out of this run"
HELPER_LLM = "--helper: a helper reaches its own provider, which --llm keeps out of this run"
MODES_NOTE = ("sandbox-ai team: the members' security modes differ on one workspace (claude: medium, codex: lax): the "
              "laxest one's agent can change what the others run (their tests, their build, a hook)")


@pytest.fixture(autouse=True)
def answered_here(request, monkeypatch):
    asked = []

    def ask_first(parent, action, title, text, accept, detail=None, details=None, reject=None, keep=None):
        if backend.needs_confirm(action, detail) is None:
            return True
        asked.append({"action": action, "text": text, "accept": accept, "details": details})
        return True
    monkeypatch.setattr(agents_live_view, "ask_first", ask_first)
    monkeypatch.setattr(agents_live_view, "background", at_once)
    return asked


@pytest.fixture(params=["en", "de"])
def language(request):
    i18n.set_language(request.param)
    yield request.param
    i18n.set_language("en")


def fits(dialog, qapp, size=None):
    dialog.show()
    if size is not None:
        dialog.resize(*size)
    settle(qapp)
    found = clipped(dialog)
    buttons = [b for b in dialog.findChildren(QtWidgets.QPushButton) if b.isVisibleTo(dialog)]
    found += [f"button {b.text()!r} outside the dialog" for b in buttons
              if not dialog.rect().contains(b.geometry().translated(b.parentWidget().mapTo(dialog,
                                                                                          b.parentWidget().rect()
                                                                                          .topLeft())))]
    dialog.close()
    return found


def add_dialog(why):
    """The Sessions page's Add agent… as `agents list` answered: OpenCode joins now, Codex only with WHY."""
    data = {"agents": [{"agent": "claude", "kind": "lead"}],
            "can": {"companion_live": ["opencode"], "companion_restart": ["codex"], "helper": ["codex", "opencode"],
                    "why": {"codex": why}}}
    return agents_live_view.AddAgentDialog(None, "p1", data)


@pytest.mark.parametrize("why", [WHY_IMAGE, WHY_BWRAP, WHY_LLM])
def test_add_agent_dialog_opened_on_the_agent_reads_whole(qapp, language, why):
    """The Sessions page's Add agent… with the longest reasons sandbox-ai gives, the agent chosen before it opens:
    whole, wrapped, the buttons in it."""
    dialog = add_dialog(why)
    dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
    assert why[:40] in dialog.note.text()
    assert fits(dialog, qapp) == []


@pytest.mark.parametrize("why", [WHY_IMAGE, WHY_BWRAP, WHY_LLM])
def test_add_agent_dialog_reads_whole_once_another_agent_is_chosen(qapp, language, why):
    """As the human uses it: the dialog opens on the first agent (OpenCode, "joins this sandbox now"), then Codex is
    chosen - its reason must be read whole, not in the one line the dialog had room for."""
    dialog = add_dialog(why)
    dialog.agent.setCurrentIndex(dialog.agent.findData("opencode"))
    dialog.show()
    settle(qapp)
    dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
    settle(qapp)
    found = clipped(dialog)
    dialog.close()
    assert found == []


def test_member_dialog_reads_without_a_tiny_box(qapp, language):
    dialog = agents_live_view.MemberDialog(None, "crew", ["claude"])
    assert fits(dialog, qapp) == []
    dialog = agents_live_view.MemberDialog(None, "crew", ["claude"])
    assert fits(dialog, qapp, (1, 1)) == []  # (the smallest the human can make it: Qt keeps the layout's minimum)


def test_add_agent_as_a_helper_is_not_promised_where_it_is_refused(ui, sai, monkeypatch, answered_here):  # noqa: F811
    """A run with --llm: `agents list` offers every agent as a helper (can.helper), the dialog says "works in a
    sandbox of its own", the human says Add - and only then sandbox-ai refuses it."""
    page = page_on(ui, sai, monkeypatch, session())
    data = listed(live=(), restart=())
    data["can"]["helper"] = list(backend.AGENTS)  # (what agents list answers in every run: check-1 finding 14)
    data["can"]["why"] = {agent: WHY_LLM for agent in backend.AGENTS}
    sai.answers[("agents", "list")] = answer(data)
    sai.answers[("agents", "add")] = answer({"ok": False, "code": "refused", "error": HELPER_LLM, "restart": None}, 1)
    notes = []

    def pick(dialog):
        dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
        dialog.helper.setChecked(True)
        notes.append(dialog.note.text())
    chosen(monkeypatch, agents_live_view.AddAgentDialog, pick)
    page.agents.add_agent(session())
    refused_after_yes = any(item["action"] == "agents-add" for item in answered_here) and \
        any(HELPER_LLM in text for _, text, _ in widgets.SHOWN)
    assert not refused_after_yes, (notes, answered_here)


def test_add_member_says_its_notes_in_the_question(ui, sai, monkeypatch, answered_here):  # noqa: F811
    """Add member… with its own laxer mode: team add-member --dry-run notes that the members' modes differ (the
    laxest can change what the others run). The question must say it, not hide it behind Show details…"""
    page = page_on(ui, sai, monkeypatch, session())
    sai.answers[("agents", "list")] = answer(listed(team={"name": "crew", "role": "lead", "members": ["claude"],
                                                          "live_members": True}))
    sai.answers[("team", "add-member")] = answer({"ok": True, "team": "crew", "agent": "codex",
                                                  "session": "crew-codex", "dry_run": True, "started": False,
                                                  "logins": [], "notes": [MODES_NOTE, "sandbox-ai team: crew-codex "
                                                                                      "would start"]})
    opened(page, monkeypatch)

    def pick(dialog):
        dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
        dialog.mode.setCurrentIndex(dialog.mode.findData("lax"))
    chosen(monkeypatch, agents_live_view.MemberDialog, pick)
    page.agents.add_member(session())
    question = next(item for item in answered_here if item["action"] == "team-member-add")
    assert "security modes differ" in question["text"], question


# (finding 15, the reported K5 case: fixed in 0.2.40 - the words for the new lead are the message's text)
def test_make_it_a_team_says_what_to_tell_the_lead_where_it_can_be_read(ui, sai, monkeypatch):  # noqa: F811
    page = page_on(ui, sai, monkeypatch, session())
    prompt = ("You lead the team api of sandbox-ai now: each member works in a sandbox of its own on this workspace; "
              "you give them tasks on the task board (team-api: post, wait_for_answer) ...")
    sai.answers[("team", "from-session")] = answer({"ok": True, "team": "api", "lead": "claude", "prompt": prompt,
                                                    "board": "team-api", "message": "api leads team api now"})
    page.agents.make_team(session())
    shown = [(text, details) for _, text, details in widgets.SHOWN if details and prompt[:30] in details]
    assert not shown, "the lead's words are in the details box"


def offer(monkeypatch, why):
    """The Operator's restart offer (OperatorWindow.offer_restart) for WHY: (its question, its button)."""
    seen = {}

    def ask_first(parent, action, title, text, accept, **kw):
        seen.update(text=text, accept=accept)
        return False
    monkeypatch.setattr(operator_window.widgets, "ask_first", ask_first)
    window = SimpleNamespace(instance=backend.Instance("session", "session:p1", "p1", run="claude-1", session="p1",
                                                       state="running", agent="claude"), agents_source="api")
    operator_window.OperatorWindow.offer_restart(window, "codex", why)
    return seen


def test_the_operators_restart_offer_for_an_image_names_the_team_image(monkeypatch):
    seen = offer(monkeypatch, WHY_IMAGE)
    assert "team image" in seen["text"] and seen["accept"] == "Restart with the team image"


def test_the_operators_restart_offer_for_bubblewrap_does_not_promise_a_team_image(monkeypatch):
    seen = offer(monkeypatch, WHY_BWRAP)
    assert "team image" not in seen["text"] + seen["accept"], seen
