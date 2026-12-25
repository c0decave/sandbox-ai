"""What a question's host is, said beside the host in the app's own language ("telemetry (Sentry)", "Telemetrie
(Sentry)"): the Approvals page's text of a question (pages.describe), also one of another host; a label only."""
import importlib.util
import os
from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, i18n, pages  # noqa: E402

HOME = Path(os.environ.get("SANDBOX_AI_HOME") or Path(__file__).resolve().parents[3])
SENTRY = {"category": "crash-reporting", "service": "Sentry"}


@pytest.fixture
def german():
    i18n.set_language("de")
    yield
    i18n.set_language("en")


def test_the_names_of_the_categories_are_those_of_sandbox_ai_and_each_is_translated():
    spec = importlib.util.spec_from_file_location("runtime_for_host_kinds_app", HOME / "sandbox/runtime.py")
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    assert backend.HOST_KIND_NAMES == rt.KIND_NAMES
    for name in backend.HOST_KIND_NAMES.values():
        for language in ("de", "pl", "fi"):
            i18n.set_language(language)
            assert i18n.tr(f"kind|{name}"), (language, name)
    i18n.set_language("en")


def test_a_lookup_and_a_request_say_what_the_host_is_a_connections_name_and_a_name_on_an_opened_address_do_not():
    """The last two are the agent's claim (not verified): a label beside them would be a trust cue (review 0.2.83), also
    one that an older host wrote into the question."""
    connect = {"kind": "connect", "destination": "192.0.2.7:443", "host": "o1.ingest.sentry.io", "host_kind": SENTRY}
    assert "(named o1.ingest.sentry.io by the agent, not verified)" in str(pages.describe(connect))
    assert "look up the name sentry.io [crash reporting (Sentry)] (" in str(
        pages.describe({"kind": "dns", "name": "sentry.io", "host_kind": SENTRY}))
    named = str(pages.describe({"kind": "name", "name": "sentry.io", "destination": "192.0.2.7:443", "host_kind": SENTRY}))
    assert "use the name sentry.io at 192.0.2.7:443" in named and " [" not in named
    http = {"kind": "http", "method": "GET", "url": "https://sentry.io/x", "rule": "r", "ruleset": "s", "host_kind": SENTRY}
    assert str(pages.describe(http)).startswith("GET https://sentry.io/x [crash reporting (Sentry)] (")


def test_the_category_is_said_in_the_language_chosen(german):
    text = str(pages.describe({"kind": "dns", "name": "sentry.io", "host_kind": SENTRY}))
    assert "sentry.io [Absturzberichte (Sentry)]" in text and "crash reporting" not in text


def test_no_label_for_a_question_that_has_none_or_a_damaged_one():
    for damaged in (None, "ads", {"category": "nothing", "service": "x"}, {"service": "x"}, {"category": 5}, []):
        question = {"kind": "dns", "name": "api.example.org"}
        if damaged is not None:
            question["host_kind"] = damaged
        assert " [" not in str(pages.describe(question)), damaged


def test_a_question_of_another_host_says_it_in_this_language(german):
    item = {"id": "1-1-1", "run": "claude-1", "kind": "dns", "question": "look up sentry.io [crash reporting (Sentry)] (x)",
            "host_kind": {**SENTRY, "label": "crash reporting (Sentry)"}}
    remote = backend.remote_questions("other", [item])[0]
    # (said again in this language from its fields - 2cf9e72d7 - the label of its kind translated with it)
    assert "sentry.io [Absturzberichte (Sentry)]" in str(pages.describe(remote))
    plain = backend.remote_questions("other", [{**item, "host_kind": "junk"}])[0]
    assert "Absturzberichte" not in str(pages.describe(plain)) and "sentry.io" in str(pages.describe(plain))


def test_allowed_now_says_what_each_name_is(german):
    from sandbox_ai_app import approvals_sections as sections
    shown = {"https": [{"address": "192.0.2.7", "names": ["o1.ingest.sentry.io"]},
                       {"address": "192.0.2.8", "names": ["db.example.org"]}],
             "host_wildcards": ["*.criteo.com"],
             "kinds": {"o1.ingest.sentry.io": SENTRY, "*.criteo.com": {"category": "ads", "service": "Criteo"},
                       "db.example.org": {"category": "nothing", "service": "x"}}}
    rows = {row["destination"]: row for row in sections.allowed_rows(shown)}
    assert rows["o1.ingest.sentry.io"]["host_kind"] == "Absturzberichte (Sentry)"
    assert rows["*.criteo.com"]["host_kind"] == "Werbung (Criteo)"
    assert "host_kind" not in rows["db.example.org"]
    assert "revoke" in rows["o1.ingest.sentry.io"] and rows["o1.ingest.sentry.io"]["revoke"] == [
        "--allow-host", "o1.ingest.sentry.io"]  # (the label is no part of what is taken back)
