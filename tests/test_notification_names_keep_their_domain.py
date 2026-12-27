"""Approvals review 2026-12-21 r4 L1, L2: a desktop notification or a phone message is cut by its daemon, so a long
name the agent made up (github.com.aaaa...evil.example) showed only its start; and the phone put the agent's
claimed name first without "not verified". Long names are shortened in the middle, their registrable domain kept
whole at the end; a connection's claim is labelled as everywhere else."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("approvals_names_kept", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)

LONG = "github.com." + ".".join(["a" * 63] * 3) + ".evil.example"


def test_a_long_name_keeps_its_domain_in_a_notification_and_a_phone_message():
    text = ap.notification_text({"kind": "dns", "name": LONG, "id": "1-1-1"})
    assert text.startswith("look up github.com.") and "evil.example" in text[:120], text
    what, detail = ap.phone_words({"kind": "dns", "name": LONG})
    assert detail.endswith(".evil.example") and len(detail) <= 120, detail


def test_the_phone_says_a_connections_name_is_the_agents_claim():
    what, detail = ap.phone_words({"kind": "connect", "destination": "6.6.6.6:443", "host": "api.github.com"})
    assert detail == "6.6.6.6:443, named api.github.com (not verified)"


def test_a_short_name_is_said_as_it_is():
    assert ap.notification_text({"kind": "dns", "name": "pypi.org"}) == ap.describe({"kind": "dns", "name": "pypi.org"})


def test_a_long_claim_that_is_no_valid_name_is_shortened_too():
    """Found on macOS: a label longer than 63 (no DNS name, but what a Host header or SNI can claim) was shown whole,
    so the daemon cut its end off again."""
    claim = "github.com." + "a" * 80 + ".evil.example"
    text = ap.notification_text({"kind": "connect", "destination": "203.0.113.9:443", "host": claim, "id": "1-1-2"})
    assert "evil.example" in text[:120] and claim not in text, text
    assert "\\u" not in text, text  # the mark of the cut is no escape sequence (seen on macOS: "\u2026")
    assert ap.name_end_kept(claim).endswith("evil.example") and len(ap.name_end_kept(claim)) <= ap.NAME_SHOWN
