"""Approvals review 2026-12-21 r3 M5 (the user: "~700 Zeichen, der Name 6x"): "Allow always" said the same thing up
to five times - the question text carried what always remembers and the name offer, the answer repeated the
button's words, what was remembered (twice) and the release for the run, and "(not verified)" stood beside
"verified by its certificate". The question says what is asked; the answer says once what was kept."""
import test_approve_names as tn
from test_approve_names import GITHUB, QUESTION, answered, run  # noqa: F401  (fixture)

ap = tn.ap


def test_allow_always_of_a_name_its_certificate_proved_is_said_once_and_short(run, monkeypatch):
    released = []
    monkeypatch.setattr(ap, "release_from_question", lambda *args, **kwargs: released.append(kwargs.get("host")))
    line = answered(run, QUESTION, {"decision": "allow", "scope": "always", "remember": {
        "host": "api.github.com", "verified": "certificate", "tcp": f"{GITHUB}:443"}})
    assert released == ["api.github.com"]
    assert len(line) <= 160 and line.count("api.github.com") <= 2, line
    assert "verified by its certificate" in line and "not verified" not in line, line
    assert "released for this run" in line


def test_the_question_says_what_is_asked_not_what_its_buttons_keep():
    question = {**QUESTION, "kind": "connect", "name_offer": {"name": "api.github.com", "proof": "certificate"}}
    text = ap.describe(question)
    assert "Allow always:" not in text and "Allow the name:" not in text, text
    assert ap.always(question).startswith("; Allow always: api.github.com"), "the buttons' tooltips still say it"
