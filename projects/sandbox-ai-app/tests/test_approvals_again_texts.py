"""How the Approvals page counts, lists, words and answers the questions about one name (the user's app, 2026-12-20:
S2 the same address "at another address" 66 times, S3 "the 34th" listed above "the 63rd", S4 "?" as the age of
answered rows and English inside the German UI, F9 a release's close shown as the human's "for this run", F12 the
name offer hidden past the cell's cut and never the main answer). Every row is said in the app's language from its
fields; from the second question for a name, Allow the name is the main answer (emphasised, Enter), the address
buttons say they open this address only."""
import json
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, i18n, pages, widgets  # noqa: E402
from test_approvals_buttons import env, fake_run, page, question, select  # noqa: E402,F401  (fixtures)

NAME = "cdn.example.com"
NAMED = {"kind": "connect", "destination": "93.184.216.34:443", "address": "93.184.216.34", "port": 443,
         "protocol": "tls", "host": NAME, "name_offer": {"name": NAME, "proof": "certificate", "claimed": "sni"}}
AGAIN = {**NAMED, "again": {"name": NAME, "count": 2, "addresses": 2, "here": 1}}


def german(function):
    i18n.set_language("de")
    try:
        return function()
    finally:
        i18n.set_language("en")


# --- the again note (F7) -------------------------------------------------------------------------------------------

def test_the_same_address_asked_again_is_said_so(qapp):
    said = pages.describe({**NAMED, "again": {"name": NAME, "count": 66, "addresses": 1, "here": 66}})
    assert f"({NAME} again at this address: use Allow the name to end these questions)" in said
    assert "(the 66th question for it at this address)" in said and "another address" not in said


def test_another_address_counts_the_addresses(qapp):
    said = pages.describe({**NAMED, "again": {"name": NAME, "count": 9, "addresses": 3, "here": 1}})
    assert f"({NAME} again, at another address: use Allow the name to end these questions)" in said
    assert "(the 3rd address for this name)" in said and "release the name" not in said


def test_a_port_a_name_cannot_open_says_the_address_has_to_be_allowed(qapp):
    question_ = {**NAMED, "destination": "93.184.216.34:80", "port": 80, "protocol": "http",
                 "again": {"name": NAME, "count": 2, "addresses": 2, "here": 1, "address_only": True}}
    question_.pop("name_offer")
    said = pages.describe(question_)
    assert f"({NAME} again, at another address: a name opens HTTPS (port 443) only, so this address has to be " \
           "allowed itself)" in said
    assert "Allow the name" not in said


def test_an_older_hosts_count_still_reads_right(qapp):
    said = pages.describe({**NAMED, "again": {"name": NAME, "count": 4}})
    assert "(the 4th question for this name)" in said and "use Allow the name" in said


def test_the_name_offer_is_said_before_the_again_note(qapp):
    said = pages.describe(AGAIN)
    assert said.index("(Allow the name:") < said.index(" again, at another address")
    assert said.index("(Allow the name:") < widgets.CELL_LIMIT - 60, "inside what a cell shows"


# --- one name, many questions: Allow the name is the main answer (F12) ---------------------------------------------

def answers_to(page, monkeypatch):
    calls = []

    def answer(ident, decision, scope="once", name=False, open_only=False):
        calls.append((ident, decision, scope, name))
        return 0, "done", ""
    monkeypatch.setattr(page.sai, "answer", answer)
    return calls


def test_from_the_second_question_for_a_name_allow_the_name_is_the_main_answer(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763700000-1-1", **NAMED)
    question(directory, "1763700000-1-2", **{**AGAIN, "destination": "93.184.216.35:443", "address": "93.184.216.35"})
    page.poll()
    calls = answers_to(page, monkeypatch)
    select(page, "1763700000-1-1")  # the first question for the name: the address for the run, as before
    assert page.allow_run_button.property("role") == "primary"
    assert page.allow_name_button.property("role") != "primary"
    select(page, "1763700000-1-2")
    assert page.allow_name_button.property("role") == "primary"
    assert page.allow_run_button.property("role") != "primary"
    # the address buttons say what they open: this address only
    assert "This address only: cdn.example.com at another address" in page.allow_run_button.toolTip()
    page.shortcut("allow-run")  # Enter in the list: the main answer
    assert wait(lambda: calls and not page.answers)
    assert calls == [("1763700000-1-2", "allow", "run", True)]


def test_enter_in_the_questions_window_allows_the_name_too(env, qapp, page, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763700000-2-1", **AGAIN)
    page.poll()
    answers = []
    monkeypatch.setattr(page, "answer", lambda decision, scope=None, **kwargs: answers.append(
        (decision, scope, kwargs.get("name"))))
    window = pages.QuestionsWindow(page)
    try:
        window.show_questions()
        assert window.allow_name_button.property("role") == "primary"
        monkeypatch.setattr(pages, "fresh_click", lambda *args: False)
        window.shortcut("allow-run")
        assert answers == [("allow", "run", True)]
    finally:
        window.deleteLater()


def test_the_notification_offers_the_name_first_from_the_second_question(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763700000-3-1", **AGAIN)
    page.poll()

    class Window:
        approvals = page
        question_actions = __import__("sandbox_ai_app.ui", fromlist=["MainWindow"]).MainWindow.question_actions

        def open_question(self, key):
            pass

        def answer_question(self, key, decision, scope, name=False):
            pass
    labels = [label for label, _ in Window().question_actions(next(iter(page.questions)))]
    assert labels[0] == "Allow the name for this run"
    assert "Allow for this run" in labels, "this address only stays offered"


# --- the open list: asked first, in the order asked (F8) -----------------------------------------------------------

def test_a_reopened_question_keeps_when_it_was_asked_and_the_list_is_in_asking_order(env, qapp, page):
    directory = fake_run(env)
    asked = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 300))
    for serial in (10, 9):
        (directory / f"1763700000-4-{serial}.json").write_text(json.dumps({
            "id": f"1763700000-4-{serial}", "time": asked, "timeout": 60, **NAMED}))
    reopened = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    (directory / "1763700000-4-9.state").write_text(json.dumps({"state": "open", "time": reopened, "timeout": 60,
                                                                "tries": 2}))
    page.poll()
    order = [pages.row_key(page.open, row)[2] for row in range(page.open.rowCount())]
    assert order == ["1763700000-4-9", "1763700000-4-10"]
    entry = page.questions[next(key for key in page.questions if key[2] == "1763700000-4-9")]
    assert entry[1]["time"] == asked and entry[1]["waiting_since"] == reopened
    age, left = backend.question_timing(entry[1])
    assert age >= 299 and left >= 55, "asked 5 minutes ago, waiting again since now"


# --- what the rows say (F9, F10, F11) -------------------------------------------------------------------------------

def test_a_question_a_release_closed_is_not_shown_as_a_humans_answer(qapp):
    human = {**NAMED, "id": "1-1-1", "result": {"decision": "allow", "scope": "run", "reason": "answered"}}
    released = {**NAMED, "id": "1-1-2", "result": {"decision": "allow", "scope": "run", "released": True,
                                                   "reason": "released meanwhile: its address"}}
    assert pages.state_text(human) == "allowed (for this run)"
    assert pages.state_text(released) == "allowed by a release meanwhile (not answered)"
    remote = backend.RemoteQuestion("ct1", {"id": "1-1-3", "kind": "connect", "question": "x", "state": "allowed",
                                            "result": {"decision": "allow", "scope": "run", "released": True,
                                                       "reason": "released meanwhile: its address"}})
    assert pages.state_text(remote) == "allowed by a release meanwhile (not answered)"
    assert german(lambda: pages.state_text(released)) != "allowed by a release meanwhile (not answered)"


def test_an_answered_row_of_another_host_says_how_old_it_is(qapp):
    now = time.time()
    remote = backend.RemoteQuestion("ct1", {"id": "1-1-1", "kind": "connect", "question": "x", "state": "allowed",
                                            "timeout": 60, "seconds_left": None, "age": 120}, read_at=now)
    assert remote.timing(now)[0] == 120
    assert remote.timing(now + 10)[0] == 130
    old = backend.RemoteQuestion("ct1", {"id": "1-1-2", "kind": "connect", "question": "x", "state": "allowed",
                                         "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 600))},
                                 read_at=now)
    assert 595 <= old.timing(now)[0] <= 605, "an older sandbox-ai there: the question's time"


def test_an_ended_or_remote_row_is_said_in_the_apps_language(qapp):
    item = {"id": "1-1-1", "run": "claude-x", "kind": "connect", "state": "allowed", "ended": True,
            "question": "connect to 93.184.216.34:443 (tls), named cdn.example.com by the agent (not verified)",
            "destination": "93.184.216.34:443", "port": 443, "protocol": "tls", "claimed": NAME,
            "again": {"name": NAME, "count": 3, "addresses": 2, "here": 1},
            "result": {"decision": "allow", "scope": "always", "reason": "answered"}}
    ended = backend.RemoteQuestion("", item)
    english = pages.describe(ended)
    assert english.startswith("connect to 93.184.216.34:443 (tls)") and f"named {NAME} by the agent" in english
    assert "(the 2nd address for this name)" in english
    said = german(lambda: pages.describe(ended))
    assert said.startswith(german(lambda: i18n.tr("connect to {destination}", destination="93.184.216.34:443")))
    assert "connect to" not in said and "by the agent" not in said
    lookup = backend.RemoteQuestion("ct1", {"id": "1-1-2", "kind": "dns", "question": "look up pypi.org (...)",
                                            "name": "pypi.org", "state": "open", "seconds_left": 30, "timeout": 60})
    assert german(lambda: pages.describe(lookup)).startswith(german(lambda: i18n.tr(
        "look up the name {name} (allowing opens HTTPS (port 443) of its addresses; another port asks again)",
        name="pypi.org")))
    # a row without its fields (an older sandbox-ai there) is said as its host says it
    bare = backend.RemoteQuestion("ct1", {"id": "1-1-3", "kind": "connect", "question": "connect to x:1"})
    assert pages.describe(bare) == "connect to x:1"


def test_every_new_text_is_in_every_language(qapp):
    for key in ("({name} again at this address: use Allow the name to end these questions)",
                "({name} again, at another address: use Allow the name to end these questions)",
                "({name} again at this address: a name opens HTTPS (port 443) only, so this address has to be "
                "allowed itself)",
                "({name} again, at another address: a name opens HTTPS (port 443) only, so this address has to be "
                "allowed itself)",
                "(the {nth} question for it at this address)", "(the {nth} address for this name)",
                "allowed by a release meanwhile (not answered)",
                "This address only: {name} at another address is asked about again (Allow the name opens HTTPS (port "
                "443) of every address that proves to be it)."):
        assert i18n.TEXTS[key]["de"] and i18n.TEXTS[key]["de"] != key, key
        for language in i18n.ADDED:
            assert i18n.table(language).get(key), (language, key)
