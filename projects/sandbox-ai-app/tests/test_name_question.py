"""F1b (the user's security check 2026-12-13): a name the agent chose on an address the user opened is asked about as a
question of its own (kind "name"): the app says which name, at which address, and why it asks - in every language."""
import pytest

from sandbox_ai_app import i18n, pages

NAME = {"kind": "name", "name": "other.example.com", "destination": "93.184.216.34:443", "address": "93.184.216.34",
        "port": 443, "protocol": "tls"}


@pytest.fixture(autouse=True)
def english_after():
    yield
    i18n.set_language("en")


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
def test_the_question_names_the_name_and_the_address_and_says_why(language):
    i18n.set_language(language)
    said = pages.describe(NAME)
    assert "other.example.com" in said and "93.184.216.34:443" in said and "{" not in said
    assert pages.kind_name("name") and pages.kind_name("name") != "name"
    assert pages.why_asked(NAME) and "{" not in pages.why_asked(NAME)
    if language != "en":
        kind = pages.kind_name("name")
        i18n.set_language("en")
        assert said != pages.describe(NAME) and kind != pages.kind_name("name")
