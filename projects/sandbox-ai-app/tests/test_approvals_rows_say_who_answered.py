"""Each answered row says who answered and what (review round 2 of 0.2.85, R3 "host + app UX" #3, #4, #7):

- an automatic answer (--ask allow, a release at the start) is never shown as the human's;
- the History in German has no English scope or reason, its Time column is local time like the rest of the app;
- the Allowed tab says when the name was allowed, not only "for this run" (also another host's and an ended run's)."""
import json
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, i18n, pages, widgets  # noqa: E402
from test_approvals_buttons import env, fake_run, page, question  # noqa: E402,F401  (fixtures)

NAME = "cdn.example.com"
NAMED = {"kind": "connect", "destination": "93.184.216.34:443", "address": "93.184.216.34", "port": 443,
         "protocol": "tls", "host": NAME, "name_offer": {"name": NAME, "proof": "certificate", "claimed": "sni"},
         "remembers": {"host": NAME, "tcp": "93.184.216.34:443", "verified": "on connection"}}


def german(function):
    i18n.set_language("de")
    try:
        return function()
    finally:
        i18n.set_language("en")


def in_every_language(keys):
    for key in keys:
        assert key in i18n.TEXTS, key
        assert i18n.TEXTS[key]["de"] and i18n.TEXTS[key]["de"] != key, key
        for language in i18n.ADDED:
            assert i18n.table(language).get(key), (language, key)


# --- an automatic answer is not the human's (#3) --------------------------------------------------------------------

@pytest.mark.parametrize("reason, said", [
    ("allowed automatically (--ask allow)", "allowed automatically (--ask allow)"),
    ("allowed automatically (released at the start: *.example.com)",
     "allowed automatically (released at the start: *.example.com)")])
def test_an_automatic_answer_is_not_shown_as_the_humans(qapp, reason, said):
    auto = {**NAMED, "id": "1-1-2", "result": {"decision": "allow", "scope": "run", "reason": reason}}
    assert pages.state_text(auto) == said
    assert "allowed automatically" not in german(lambda: pages.state_text(auto))


def test_an_automatic_refusal_is_not_shown_as_the_humans(qapp):
    auto = {**NAMED, "id": "1-1-3", "result": {"decision": "deny", "scope": "once",
                                               "reason": "refused automatically: --ask allow could not allow it"}}
    assert pages.state_text(auto) == "refused automatically (--ask allow)"


# --- History in German, local time (#4) -----------------------------------------------------------------------------

def history_rows(page):
    model = page.history.model()
    return [[model.index(r, c).data() for c in range(model.columnCount())] for r in range(model.rowCount())]


def test_history_in_german_has_no_english_scope_or_reason(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763700000-4-1", done={"decision": "allow", "scope": "run",
                                                 "reason": "released meanwhile: its address", "released": True},
             **NAMED)
    question(directory, "1763700000-4-2", done={"decision": "allow", "scope": "always", "reason": "answered"},
             **{**NAMED, "destination": "93.184.216.35:443", "address": "93.184.216.35"})

    def run():
        page.history_key = page.local_read = None  # (filled anew in the language chosen)
        page.poll()
        return history_rows(page)
    rows = german(run)
    assert len(rows) == 2, rows
    for row in rows:
        assert row[4] not in ("run", "once", "always"), row
        assert "released meanwhile" not in row[5] and row[5] != "answered", row
        assert "T" not in row[0] and not row[0].endswith("Z"), row
    english = run()
    assert {row[4] for row in english} == {"for this run", "always"}, english


def test_the_history_time_is_local_time(env, qapp, page, monkeypatch):
    monkeypatch.setenv("TZ", "Asia/Kolkata")  # (+05:30: never UTC, no summer time)
    time.tzset()
    try:
        directory = fake_run(env)
        question(directory, "1763700000-4-3", done={"decision": "allow", "scope": "run", "reason": "answered"},
                 **NAMED)
        page.poll()
        stamp = json.loads((directory / "1763700000-4-3.json").read_text())["time"]
        assert history_rows(page)[0][0] == widgets.local_time(stamp, seconds=True)
        assert history_rows(page)[0][0] != stamp.replace("T", " ").rstrip("Z")
    finally:
        monkeypatch.undo()
        time.tzset()


# --- the Allowed tab names the name (#7) ----------------------------------------------------------------------------

def test_the_allowed_tab_says_the_name_was_allowed(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763700000-7-1", done={"decision": "allow", "scope": "run", "reason": "answered",
                                                 "name": NAME}, **NAMED)
    question(directory, "1763700000-7-2", done={"decision": "allow", "scope": "run", "reason": "answered"},
             **{**NAMED, "destination": "93.184.216.35:443", "address": "93.184.216.35"})
    page.poll()
    named = page.questions[next(k for k in page.questions if k[2] == "1763700000-7-1")][1]
    address = page.questions[next(k for k in page.questions if k[2] == "1763700000-7-2")][1]
    assert pages.state_text(named) == f"allowed (the name {NAME}, for this run)"
    assert pages.state_text(address) == "allowed (for this run)"
    assert NAME in german(lambda: pages.state_text(named))


def test_another_hosts_answer_keeps_the_name(qapp):
    remote = backend.RemoteQuestion("ct1", {"id": "1-1-1", "kind": "connect", "state": "allowed",
                                            "question": "connect to 1.2.3.4:443 (tls)", "claimed": NAME,
                                            "result": {"decision": "allow", "scope": "always", "reason": "answered",
                                                       "name": NAME}})
    assert pages.state_text(remote) == f"allowed (the name {NAME}, always)"
    hostile = backend.RemoteQuestion("ct1", {**remote, "result": {"decision": "allow", "scope": "run",
                                                                  "reason": "answered", "name": "a b\u202e"}})
    assert pages.state_text(hostile) == "allowed (for this run)"


ROW_TEXTS = (
    "allowed automatically (--ask allow)", "allowed automatically (released at the start: {what})",
    "refused automatically (--ask allow)", "refused automatically (released at the start: {what})",
    "the name {name}, once", "the name {name}, for this run", "the name {name}, always",
    "answered, being applied", "released meanwhile: its address", "released meanwhile: {name} ({what})",
    "released meanwhile: {name}", "too many questions", "blocked always for this project", "unreadable answer",
    "the answer could not be handled", "allowed with its connection question",
    "an address of a name you allowed (the name follows its addresses)",
)


def test_every_new_text_is_in_every_language(qapp):
    in_every_language(ROW_TEXTS)
