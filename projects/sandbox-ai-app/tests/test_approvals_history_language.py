"""The answered questions of another host (and of ended runs) in the app's language (the user's approvals history
2026-12-21, D: the German app showed "connect to …", "look up …" in English). Its rows are what that host's
`sandbox-ai approvals list --state all --json` says - here the real host side's listing (approvals.listed) of a
connection, a lookup and a name used at an opened address, read as the app reads it (backend.RemoteQuestion), said
in German, Polish and Finnish. A host of 0.2.85 sends the lookup's and the name's fields not yet: their head is read
from its English sentence, which names them first."""
import importlib.util
import json
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, i18n, pages  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("approvals_history_language", ROOT / "sandbox" / "approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)

QUESTIONS = [
    {"id": "1797800000-1-1", "kind": "connect", "time": "2026-12-21T10:00:00Z", "timeout": 60,
     "destination": "203.0.113.7:443", "address": "203.0.113.7", "port": 443, "protocol": "tls",
     "host": "cdn.example.com"},
    {"id": "1797800000-1-2", "kind": "dns", "time": "2026-12-21T10:00:01Z", "timeout": 60, "name": "api.example.org"},
    {"id": "1797800000-1-3", "kind": "name", "time": "2026-12-21T10:00:02Z", "timeout": 60,
     "destination": "192.0.2.10:443", "address": "192.0.2.10", "port": 443, "name": "www.example.net",
     "protocol": "tls"},
]
ENGLISH = ("connect to", "look up", "use the name")
SAID = {"de": ("Verbindung zu 203.0.113.7:443", "den Namen api.example.org auflösen", "www.example.net"),
        "pl": ("203.0.113.7:443", "api.example.org", "www.example.net"),
        "fi": ("203.0.113.7:443", "api.example.org", "www.example.net")}


@pytest.fixture
def listing(tmp_path, monkeypatch):
    """What `approvals list --state all --json` on that host says of its run's three answered questions."""
    run = tmp_path / "runs" / "codex-1"
    approvals = run / "approvals"
    approvals.mkdir(parents=True)
    for question in QUESTIONS:
        (approvals / f"{question['id']}.json").write_text(json.dumps(question))
        (approvals / f"{question['id']}.done").write_text(json.dumps({"decision": "allow", "scope": "run",
                                                                      "reason": "answered"}))
    record = {"run": "codex-1", "agent": "codex", "directory": str(run), "pid": 1, "ask": "on"}
    monkeypatch.setattr(ap, "policy_scope", lambda: "always")
    found = ap.listed(state="all", runs={"codex-1": record}, ended=False)
    assert sorted(entry["id"] for entry in found) == sorted(q["id"] for q in QUESTIONS)
    return sorted(found, key=lambda entry: entry["id"])


def said(entries, language):
    i18n.set_language(language)
    try:
        return [pages.describe(backend.RemoteQuestion("ct1", entry)) for entry in entries]
    finally:
        i18n.set_language("en")


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_another_hosts_answered_questions_are_said_in_the_apps_language(qapp, listing, language):
    texts = said(listing, language)
    for text, english, part in zip(texts, ENGLISH, SAID[language]):
        assert not text.startswith(english), (language, text)
        assert part in text, (language, text)
    assert said(listing, "en")[0].startswith("connect to 203.0.113.7:443")


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_a_0_2_85_hosts_rows_without_the_fields_are_said_in_the_apps_language_too(qapp, listing, language):
    older = [{key: value for key, value in entry.items() if not (entry["kind"] in ("dns", "name") and
                                                                 key in ("name", "destination"))}
             for entry in listing]
    texts = said(older, language)
    for text, english, part in zip(texts, ENGLISH, SAID[language]):
        assert not text.startswith(english), (language, text)
        assert part in text, (language, text)


def test_a_sentence_that_does_not_name_a_host_is_left_as_it_is(qapp):
    odd = backend.RemoteQuestion("ct1", {"id": "1797800000-1-4", "kind": "dns", "question": "look up <b>x</b> (...)"})
    assert "name" not in odd
    assert pages.describe(odd).startswith("look up")
