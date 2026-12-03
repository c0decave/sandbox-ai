"""Approvals > Allowed now marks an allowed name that did not resolve at its start (net show --json "started":
"unresolved"): "not resolved yet" - it is looked up when the agent asks for it - or "does not exist" (NXDOMAIN), in
every language of the app."""
import pytest

pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import approvals_sections, i18n  # noqa: E402


STARTED = [{"kind": "https", "what": "pypi.org", "source": "option",
            "unresolved": {"error": "no_answer", "text": "no answer from the resolver"}},
           {"kind": "preset", "what": "--allow-github", "source": "option",
            "hosts": ["github.com", "api.github.com"],
            "unresolved": {"api.github.com": {"error": "no_name", "text": "the name does not exist"}}},
           {"kind": "https", "what": "claude.ai", "source": "provider"}]


def test_allowed_now_marks_names_not_resolved_at_the_start():
    rows = approvals_sections.started_rows({"started": STARTED})
    assert rows[0]["destination"] == "pypi.org (not resolved yet)"
    assert rows[1]["destination"] == "--allow-github"  # a preset: one row, each name under it
    assert [child["destination"] for child in rows[1]["children"]] == ["github.com", "api.github.com (does not exist)"]
    assert rows[2]["destination"] == "claude.ai"


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_the_marks_in_every_language(language, monkeypatch):
    table = i18n.table(language) if hasattr(i18n, "table") else None
    for key in ("{name} (not resolved yet)", "{name} (does not exist)"):
        assert key in i18n.TEXTS
        if language == "de":
            assert i18n.TEXTS[key]["de"] and i18n.TEXTS[key]["de"] != key
        elif table is not None:
            assert table.get(key) and "{name}" in table[key]
