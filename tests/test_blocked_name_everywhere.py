"""Approvals review 2026-12-21 r2 L5: "Block always" of a looked-up name held for lookups only - a connection that
names it (its SNI or Host, at an address the agent knows) or a new name on an opened address was asked about again,
and a misclick allowed what the human blocked for the project. A blocked name is refused without a question there."""
import test_approve_names as tn
from test_approve_names import broker, connect


def test_a_name_blocked_always_is_refused_on_a_connection_and_a_name_question_too(tmp_path):
    b = broker(tmp_path, blocked={"hosts": ["evil.example"], "tcp": []})
    for kind, details in (("connect", connect("Evil.Example.")),
                          ("name", {"name": "evil.example", "destination": "192.0.2.7:443", "address": "192.0.2.7",
                                    "port": 443})):
        answer = b.ask(kind, details, wait=False)
        assert answer is not None and answer["decision"] == "deny", (kind, answer)
        assert answer["reason"] == "blocked always for this project"
    assert not list((tmp_path / "approvals").glob("*.json")), "no question filed"
    assert b.ask("connect", connect("good.example"), wait=False) is None, "another name is asked as before"
