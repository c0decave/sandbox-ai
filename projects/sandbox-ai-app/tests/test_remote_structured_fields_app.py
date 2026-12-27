"""Review 2026-12-21 r3 L2/L6 (app, another host): its list's structured fields are kept - "kept": "always" of an
answer the project keeps (shown "always", not "for this run") and "remembers" of a connection (what Allow always keeps:
its name and proof, rendered in the app's language, never parsed from the host's English sentence)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, pages  # noqa: E402

ITEM = {"id": "q-1", "run": "codex-1", "kind": "connect", "question": "connect to 192.0.2.7:443",
        "destination": "192.0.2.7:443", "port": 443, "always": "Allow always: some reworded English",
        "remembers": {"tcp": "192.0.2.7:443", "host": "api.example.org", "verified": "certificate"},
        "state": "refused", "result": {"decision": "deny", "scope": "run", "kept": "always"}}


def test_another_hosts_kept_always_and_what_allow_always_keeps_are_kept(qapp):
    question = backend.RemoteQuestion("ct1", ITEM)
    assert question["result"]["kept"] == "always"
    assert pages.scope_text(question["result"]) == "always"
    assert pages.always_name(question) == ("api.example.org", "certificate"), "from the fields, not the English"
    shaky = backend.RemoteQuestion("ct1", {**ITEM, "remembers": {"tcp": "192.0.2.7:443", "host": "x y",
                                                                  "verified": "certificate"}})
    assert pages.always_name(shaky) is None
    older = backend.RemoteQuestion("ct1", {**{k: v for k, v in ITEM.items() if k != "remembers"},
                                           "always": "Allow always: api.example.org (verified by its certificate)"})
    assert pages.always_name(older) == ("api.example.org", "certificate"), "an older host: its sentence, as before"
