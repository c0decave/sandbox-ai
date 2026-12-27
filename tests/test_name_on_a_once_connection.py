"""Approvals review 2026-12-21 r2 L4: a name question raised on a connection allowed once (its address is in no list)
offered "Allow for this run" - stored for the address and the name, but the address is not open: the next connection
asked about it again, so "for this run" held once. Such a question says so ("once_connection") and is allowed once."""
import test_approve_names as tn
from test_approve_names import broker

ap = tn.ap
QUESTION = {"kind": "name", "name": "other.example", "destination": "192.0.2.7:443", "address": "192.0.2.7",
            "port": 443, "once_connection": True, "state": "open"}


def test_a_name_on_a_connection_allowed_once_is_allowed_once_only(tmp_path):
    record = {"mode": {}}
    caps = {(c["decision"], c["scope"]): c for c in ap.choices(QUESTION, record, "always")}
    assert caps["allow", "once"]["enabled"] and not caps["allow", "run"]["enabled"]
    assert caps["allow", "run"]["reason"] == "once-connection" and "allowed once" in caps["allow", "run"]["why"]
    assert ap.widest_answer(QUESTION, record) == "once"
    plain = {**QUESTION, "once_connection": False}
    assert ap.widest_answer(plain, record) == "always"
