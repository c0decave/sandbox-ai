"""A port scan's question offers every port of its address (user 2026-12-21: "ich habe ips ueber allow-net
freigegeben TROTZDEM muss ich einzelne port connections in freigaben freigeben"): the SYN gate asks once per address
for the ports that wait, and an answer covered only those - each next batch of the scan asked again. Release more ›
Every port of ADDRESS › For this run | Always sends `sandbox-ai approvals allow ID --address` (net allow --allow-net
ADDRESS; always: --keep), asked first, checked with the real command line's parser; never once, never this computer."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import i18n, widgets  # noqa: E402
from test_approvals_buttons import env, fake_run, page, question, select  # noqa: E402,F401  (fixtures)
from test_approvals_release import group  # noqa: E402

SCAN = {"kind": "connect", "destination": "192.0.2.7:1", "address": "192.0.2.7", "port": 1, "protocol": "tcp",
        "ports": list(range(1, 1025))}


def sent_to(page, monkeypatch):
    calls = []
    monkeypatch.setattr(page.sai, "call", lambda *argv, timeout=None, **kw: calls.append(list(argv)) or
                        (0, "opencode-1: released 192.0.2.7, every port (Allow for this run)\n"
                            "  the question is closed (released meanwhile: its address)", ""))
    return calls


@pytest.mark.parametrize("scope", ["run", "always"])
def test_every_port_of_the_address_is_asked_first_and_sends_what_the_command_line_takes(env, qapp, page, wait,
                                                                                         monkeypatch, scope):
    directory = fake_run(env)
    question(directory, "1763600000-9-1", **SCAN)
    page.poll()
    select(page, "1763600000-9-1")
    assert ("Every port of 192.0.2.7", True) in group(page)
    calls = sent_to(page, monkeypatch)
    page.release_address(page.current(), "192.0.2.7", scope)
    assert wait(lambda: calls and not page.answers)
    assert calls[0] == ["approvals", "allow", "1763600000-9-1", "--scope", scope, "--address"]
    module = page.sai.module("approvals")
    got = []
    monkeypatch.setattr(module, "questions", lambda runs=None, answered=False, late=False: [
        ("opencode-1", {}, {"id": "1763600000-9-1", "state": "open", **SCAN})])
    monkeypatch.setattr(module, "answer", lambda ident, decision, scope, **kw: got.append(
        (ident, decision, scope, kw.get("address", False))))
    assert module.main(calls[0][1:], out=lambda line: None) == 0
    assert got == [("1763600000-9-1", "allow", scope, True)]
    asked = str(widgets.SHOWN[-1])
    assert "Allow every port of 192.0.2.7" in asked
    if scope == "always":
        assert ".sandbox-ai.json (--allow-net 192.0.2.7)" in asked
    assert "Released:" in page.message.text()


def test_every_port_is_not_offered_for_this_computer_and_the_backend_refuses_once(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763600000-9-2", **{**SCAN, "this_host": True})
    page.poll()
    select(page, "1763600000-9-2")
    assert not any(text.startswith("Every port of") for text, _ in group(page))
    assert page.sai.answer("1763600000-9-2", "allow", "once", address=True)[0] == 2
    assert page.sai.answer("1763600000-9-2", "deny", "run", address=True)[0] == 2


def test_every_new_text_is_in_every_language(qapp):
    for key in ("Every port of {address}", "Every port of {address} for {run}",
                "Allow every port of {address} for {run}? Its next ports are not asked about any more (as "
                "--allow-net {address}).",
                "Also for its later starts: written into the project's trusted .sandbox-ai.json (--allow-net "
                "{address}).", "As --allow-net {address}: no port of it is asked about any more."):
        assert i18n.TEXTS[key]["de"] and i18n.TEXTS[key]["de"] != key
        for language in i18n.ADDED:
            assert i18n.table(language).get(key), (language, key)


def test_the_allow_dialog_lists_no_port_of_an_address_the_run_opened_whole(qapp):
    """Allowed already during this run: IP:PORT entries a network of the run covers are not listed one by one (user
    2026-12-21: ~480 IP:PORT after a scan, of addresses allowed with --allow-net later)."""
    import json
    from sandbox_ai_app.ui_dialogs import NetworkDialog, given_network
    shown = {"all_ports": ["192.0.2.0/24", "2001:db8::/64"],
             "tcp": [{"address": "192.0.2.7", "port": p, "names": []} for p in range(1, 481)] +
                    [{"address": "198.51.100.9", "port": 22, "names": []},
                     {"address": "2001:db8::5", "port": 80, "names": []}]}
    current = given_network(json.dumps(shown))
    assert current["tcp"] == ["198.51.100.9:22"]
    dialog = NetworkDialog(None, {}, "Allow", current=current)
    assert "192.0.2.7" not in dialog.given.text() and "198.51.100.9:22" in dialog.given.text()
