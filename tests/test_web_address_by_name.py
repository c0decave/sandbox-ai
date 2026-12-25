"""The web interface and an address released because its name is: a question's NAME allowed (POST
.../approvals/ID with "name": true -> sandbox-ai approvals allow ID --name there), the default address_by_name of a
host (verified | ask; back to verified after ask is asked first: it lets more pass unasked), the version gate for an
older host, and the page's own parts (the name buttons, the Defaults row, the Network card's list)."""
from pathlib import Path

import test_web as tw
from test_web import logged_in  # noqa: F401  (a fixture)

w = tw.w
APP = (Path(__file__).resolve().parents[1] / "sandbox" / "web" / "app.js").read_text()


def test_a_questions_name_is_allowed_with_its_scope(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/approvals/1700000000-1-2",
                            {"decision": "allow", "scope": "run", "name": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["approvals", "allow", "1700000000-1-2", "--scope", "run", "--name"])
    for bad in ({"decision": "deny", "scope": "run", "name": True}, {"decision": "allow", "name": "yes"}):
        calls = len(logged_in.runner.calls)
        status, out = logged_in("POST", "/api/hosts/ct1/approvals/1700000000-1-2", bad)
        assert status == 400 and "name is true or false" in out["error"]
        assert len(logged_in.runner.calls) == calls, "nothing refused reaches the host"


def test_address_by_name_is_a_default_whose_verified_after_ask_is_asked_first(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "address_by_name", "value": "sometimes"})
    assert status == 400 and "address_by_name is follow or verified or ask" in out["error"]
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "address_by_name", "value": "ask"})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "set", "address_by_name", "\"ask\""])
    assert "address_by_name" in w.DEFAULT_KEYS and w.ADDRESS_BY_NAME == ("follow", "verified", "ask")
    # The host has ask: back to verified (or the default) lets more pass unasked - asked first.
    import json
    logged_in.runner.answers = {("defaults", "show"): (0, json.dumps({"values": {"address_by_name": "ask"}}), ""),
                                **logged_in.runner.answers}
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "address_by_name", "value": None})
    assert status == 400 and out.get("confirm") == "defaults-lower" and "without a question" in out["error"]
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "address_by_name", "value": None,
                                                               "confirm": True})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "unset", "address_by_name"])


def test_an_older_host_is_told_it_needs_a_newer_sandbox_ai():
    needed = [entry for entry in w.NEWER if entry[0] == w.ADDRESS_BY_NAME_SINCE]
    assert needed and needed[0][2](["approvals", "allow", "1700000000-1-2", "--scope", "run", "--name"])
    assert needed[0][2](["defaults", "set", "address_by_name", "\"ask\""])
    assert not needed[0][2](["approvals", "allow", "1700000000-1-2", "--scope", "run"])
    assert w.ADDRESS_BY_NAME_SINCE > (0, 2, 25), "the first release after 0.2.25 (the lead sets it at the merge)"


def test_the_page_offers_the_name_and_lists_what_passed_by_name():
    assert "NAME_BUTTONS" in APP and 'answer("allow", { scope, name: true }' in APP
    assert "q.name_offer" in APP and "d.by_name" in APP and '"address_by_name"' in APP


def test_the_name_at_every_address_is_sent_for_the_run_only_with_the_name(logged_in):
    """The user's B2 (2026-12-21): where a question offers its name at every address (name_offer "every_address"),
    the page's button sends it; the API passes it on as --every-address and refuses it without the name or once."""
    status, out = logged_in("POST", "/api/hosts/ct1/approvals/1700000000-1-3",
                            {"decision": "allow", "scope": "run", "name": True, "every_address": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["approvals", "allow", "1700000000-1-3", "--scope", "run", "--name",
                                                  "--every-address"])
    for bad in ({"decision": "allow", "scope": "run", "every_address": True},
                {"decision": "allow", "scope": "once", "name": True, "every_address": True},
                {"decision": "allow", "scope": "run", "name": True, "every_address": "yes"}):
        calls = len(logged_in.runner.calls)
        status, out = logged_in("POST", "/api/hosts/ct1/approvals/1700000000-1-3", bad)
        assert status == 400 and "every_address" in out["error"], (bad, out)
        assert len(logged_in.runner.calls) == calls, "nothing refused reaches the host"
    assert "offer.every_address === true" in APP and "every_address: true" in APP
