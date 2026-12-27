"""Approvals review 2026-12-21 r3 L6: what "Allow always" of a connection keeps reached the app and the web only as an
English sentence ("always"), which the app parsed with English patterns (a changed wording: a remote name shown as
"address only") and the web showed untranslated. approvals list --json carries it structured too: "remembers"
{"host", "verified", "tcp"} - rendered in each surface's language."""
import json

from test_approvals_kept_for_resume import files, load, running  # noqa: F401


def test_the_list_carries_what_allow_always_keeps_as_fields(files):
    approvals = load("approvals")
    ident = files.ask()
    path = files.run / "approvals" / f"{ident}.json"
    question = json.loads(path.read_text())
    question["remembers"] = {"host": "api.example.org", "verified": "certificate", "tcp": "192.0.2.7:8443",
                             "why": "x\x1b[31m"}
    path.write_text(json.dumps(question))
    entry = next(e for e in approvals.listed("open") if e["id"] == ident)
    assert entry["remembers"] == {"host": "api.example.org", "verified": "certificate", "tcp": "192.0.2.7:8443"}
    question["remembers"] = {"host": "evil example", "verified": "nonsense", "tcp": "192.0.2.7:8443"}
    path.write_text(json.dumps(question))
    entry = next(e for e in approvals.listed("open") if e["id"] == ident)
    assert entry["remembers"] == {"tcp": "192.0.2.7:8443"}, "only a host name and a known proof"
