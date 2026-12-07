"""An --llm provider's credits used up (sandbox-ai 0.2.72): the proxy answers the agent HTTP 402 and logs
`llm_credits: {provider, status, text}`; the Connections page names the provider in a notice above the table and in
the row (never as a refusal: amber), the same for the records that come from a host (`activity --kind=network`)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, i18n, theme, ui  # noqa: E402

OPENROUTER = {"time": "2026-12-07T10:00:00Z", "event": "http", "method": "POST", "status": 402,
              "url": "https://openrouter.ai/api/v1/chat/completions", "host": "openrouter.ai",
              "llm_credits": {"provider": "openrouter", "status": 402,
                              "text": "Insufficient credits\x1b[2J. Add more using https://openrouter.ai/settings"}}
MELIOUS = {"time": "2026-12-07T10:05:00Z", "event": "http", "method": "POST", "status": 429,
           "url": "https://api.melious.ai/v1/chat/completions", "host": "api.melious.ai",
           "llm_credits": {"provider": "melious", "status": 429, "text": "no credits left"}}
PLAIN = {"time": "2026-12-07T10:06:00Z", "event": "http", "method": "POST", "status": 200,
         "url": "https://openrouter.ai/api/v1/chat/completions", "host": "openrouter.ai"}


def test_a_record_with_llm_credits_is_a_credits_row_not_a_refusal():
    found = backend.credits_of(OPENROUTER)
    assert (found["provider"], found["label"], found["status"]) == ("openrouter", "OpenRouter", 402)
    assert "\x1b" not in found["text"] and found["text"].startswith("Insufficient credits")
    row = backend.summary(OPENROUTER)
    assert row[1] == "credits used up" and row[3] == "402" and row[4].endswith("(OpenRouter: credits used up)")
    assert backend.summary(PLAIN)[1] == "http", "an ordinary answer is as before"
    for bad in (PLAIN, {"llm_credits": "x"}, {"llm_credits": {"provider": ""}}, {"llm_credits": {"provider": 3}}, None):
        assert backend.credits_of(bad) is None


def test_the_notice_names_each_provider_once_with_its_newest_record():
    again = dict(OPENROUTER, time="2026-12-07T10:30:00Z")
    lines = backend.credits_notices([OPENROUTER, PLAIN, MELIOUS, again])
    assert len(lines) == 2
    assert lines[0].startswith("OpenRouter: the credits are used up (the provider answered HTTP 402; the agent was "
                               "told so and the request was not repeated). Add credits or raise the key's limit")
    assert "It says: Insufficient credits" in lines[0] and lines[0].endswith("Last at 2026-12-07T10:30:00Z.")
    assert lines[1].startswith("Melious: the credits are used up (the provider answered HTTP 429")
    assert backend.credits_notices([PLAIN]) == [] and backend.credits_notices(None) == []
    unknown = backend.credits_notices([{"llm_credits": {"provider": "acme", "status": 402, "text": ""}}])
    assert unknown[0].startswith("acme: the credits are used up")


def test_the_notice_is_translated():
    try:
        i18n.set_language("de")
        assert "Guthaben" in backend.credits_notices([OPENROUTER])[0] and backend.summary(OPENROUTER)[1] != "credits used up"
    finally:
        i18n.set_language("en")


def test_the_connections_page_shows_the_notice_and_colours_the_row_amber(qapp):
    page = ui.ConnectionsPage(backend.SandboxAI())
    assert page.credits_note.isHidden()
    page.apply(("log", 3), [PLAIN, OPENROUTER, MELIOUS])
    assert not page.credits_note.isHidden()
    assert page.credits_note.text().count("the credits are used up") == 2
    assert "OpenRouter" in page.credits_note.text() and "Melious" in page.credits_note.text()
    assert [bad for _, _, bad, _ in page.shown] == [False, "warn", "warn"]
    texts = [page.table.item(r, 1).text() for r in range(page.table.rowCount())]
    assert texts == ["http", "credits used up", "credits used up"]
    page.apply(("log", 1), [PLAIN])
    assert page.credits_note.isHidden(), "gone with the records that said it"
    page.append(("log", 2), [MELIOUS])
    assert not page.credits_note.isHidden() and "Melious" in page.credits_note.text()
    page.deleteLater()


def test_the_amber_is_the_themes_warning_colour(qapp):
    page = ui.ConnectionsPage(backend.SandboxAI())
    page.apply(("log", 1), [OPENROUTER])
    cell = page.table.item(0, 1)
    assert cell.foreground().color().name() == theme.color("warn").lower()
    page.deleteLater()


def test_a_later_chat_request_that_went_through_clears_the_notice():
    """Credits were added: the provider answered a request after the 402 - the notice would say what is no longer so.
    Only a successful POST to the same provider host does: a model listing (public at OpenRouter) says nothing."""
    ok = dict(PLAIN, time="2026-12-07T11:00:00Z")
    listing = dict(PLAIN, time="2026-12-07T11:00:00Z", method="GET", url="https://openrouter.ai/api/v1/models")
    other = dict(PLAIN, time="2026-12-07T11:00:00Z", url="https://api.mistral.ai/v1/chat/completions")
    failed = dict(PLAIN, time="2026-12-07T11:00:00Z", status=500)
    assert backend.credits_notices([OPENROUTER, ok]) == []
    for kept in (listing, other, failed):
        assert len(backend.credits_notices([OPENROUTER, kept])) == 1, kept
    assert len(backend.credits_notices([PLAIN, OPENROUTER])) == 1, "an answer before the 402 clears nothing"
    assert len(backend.credits_notices([OPENROUTER, ok, dict(OPENROUTER, time="2026-12-07T12:00:00Z")])) == 1
    assert len(backend.credits_notices([OPENROUTER, MELIOUS, ok])) == 1, "only OpenRouter's is cleared"
