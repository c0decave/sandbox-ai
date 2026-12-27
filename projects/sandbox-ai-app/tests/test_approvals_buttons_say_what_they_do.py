"""What an answer button says is what it does (review round 2 of 0.2.85, R3 "host + app UX" #1, #2, #5, #6, #8):

- on an HTTPS (TLS, port 443) question that names a host, Allow always remembers the name and releases it for the run
  where its certificate proves it on the approved connection (else the address); Allow once and Allow for this run
  open this address only; Allow the name opens HTTPS (port 443) only, so on another port it is never promised (the
  page, the Questions window, the Operator's pane, the Allow-all dialog);
- Enter in a list of questions does what is highlighted: the Operator window's Approvals pane has the Allow the name
  button the page has (its main answer from the second question for a name), and with several rows selected the page
  highlights and answers their addresses (Allow the name answers one question);
- German quotes the button's name as it reads („Namen erlauben“)."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, i18n, pages, widgets  # noqa: E402
from test_approvals_buttons import env, fake_run, page, question, select  # noqa: E402,F401  (fixtures)

NAME = "cdn.example.com"
NAMED = {"kind": "connect", "destination": "93.184.216.34:443", "address": "93.184.216.34", "port": 443,
         "protocol": "tls", "host": NAME, "name_offer": {"name": NAME, "proof": "certificate", "claimed": "sni"},
         "remembers": {"host": NAME, "tcp": "93.184.216.34:443", "verified": "on connection"}}
AGAIN = {**NAMED, "again": {"name": NAME, "count": 2, "addresses": 2, "here": 1}}


def german(function):
    i18n.set_language("de")
    try:
        return function()
    finally:
        i18n.set_language("en")


def in_every_language(keys):
    for key in keys:
        assert key in i18n.TEXTS, key
        assert i18n.TEXTS[key]["de"] and i18n.TEXTS[key]["de"] != key, key
        for language in i18n.ADDED:
            assert i18n.table(language).get(key), (language, key)


# --- what the Allow buttons say (#1, #5) ----------------------------------------------------------------------------

def test_allow_always_on_a_named_https_question_says_the_proven_name_is_released(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763700000-1-1", **NAMED)
    page.poll()
    select(page, "1763700000-1-1")
    always = page.allow_always_button.toolTip()
    assert "This address only" not in always, always
    assert NAME in always and "certificate" in always and "releases it for this run" in always, always
    assert "else this address only" in always, always
    for button in (page.allow_button, page.allow_run_button):
        tip = button.toolTip()
        assert f"This address only: {NAME} at another address is asked about again" in tip, tip
        assert "HTTPS (port 443)" in tip, "Allow the name opens HTTPS only: said where it is offered"


def test_allow_always_says_the_address_where_nothing_can_prove_the_name(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763700000-1-2", **{**NAMED, "remembers": {"tcp": "93.184.216.34:443",
                                                                    "why": "not a public address"}})
    page.poll()
    select(page, "1763700000-1-2")
    always = page.allow_always_button.toolTip()
    assert "remembers this address only" in always and "released" not in always, always


def test_allow_always_on_another_hosts_question_reads_what_that_host_says_it_remembers(qapp):
    remote = backend.RemoteQuestion("ct1", {
        "id": "1-1-1", "kind": "connect", "state": "open", "question": "connect to 1.2.3.4:443 (tls)",
        "destination": "1.2.3.4:443", "port": 443, "protocol": "tls", "claimed": NAME,
        "always": f"Allow always: {NAME} if its certificate proves it on this connection, else 1.2.3.4:443 "
                  "(address only)"})
    assert pages.always_name(remote) == (NAME, "on connection")
    address_only = backend.RemoteQuestion("ct1", {**remote, "always": "Allow always: 1.2.3.4:443 (address only: "
                                                                      "not a public address)"})
    assert pages.always_name(address_only) is None


def test_a_port_a_name_does_not_open_never_promises_allow_the_name(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763700000-2-1", kind="connect", destination="93.184.216.34:80", address="93.184.216.34",
             port=80, protocol="http", host=NAME, remembers={"tcp": "93.184.216.34:80",
                                                              "why": "a name is remembered for HTTPS (port 443) only"})
    page.poll()
    select(page, "1763700000-2-1")
    for button in (page.allow_button, page.allow_run_button, page.allow_always_button):
        tip = button.toolTip()
        assert "Allow the name opens" not in tip and "every address that proves" not in tip, tip
        assert "HTTPS (port 443) only" in tip, tip


def test_the_allow_all_dialog_says_what_always_releases(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env, "a-run")
    question(directory, "1763700000-3-1", **NAMED)
    question(directory, "1763700000-3-2", **{**NAMED, "destination": "93.184.216.35:443", "address": "93.184.216.35"})
    page.poll()
    monkeypatch.setattr(page.sai, "answer_all", lambda *a, **k: (0, json.dumps(
        {"answered": 2, "questions": [], "skipped": [], "failed": []}), ""))
    combo = page.sandbox_filter
    combo.setCurrentIndex(next(i for i in range(combo.count()) if combo.itemData(i) == ("local", "a-run")))
    page.sandbox_chosen()
    page.bulk_actions[("allow", "always")].trigger()
    assert wait(lambda: not page.bulk_busy)
    text = widgets.SHOWN[-1][1]
    assert "that address only, not the name" not in text, text
    assert "certificate" in text and "released for the run" in text, text
    # once and for the run: this address only (the fake answered nothing: the questions still wait)
    widgets.SHOWN.clear()
    page.bulk_actions[("allow", "run")].trigger()
    assert wait(lambda: not page.bulk_busy)
    text = widgets.SHOWN[-1][1]
    assert "that address only" in text and "HTTPS (port 443)" in text and "certificate" not in text, text


# --- Enter does what is highlighted (#2, #6) ------------------------------------------------------------------------

def test_the_operator_pane_offers_allow_the_name_and_enter_does_what_is_highlighted(env, qapp, page, monkeypatch):
    from types import SimpleNamespace
    from sandbox_ai_app import operator_window
    directory = fake_run(env)
    question(directory, "1763700000-5-1", **AGAIN)
    page.poll()
    owner = SimpleNamespace(main=SimpleNamespace(approvals=page),
                            instance=SimpleNamespace(run="opencode-1", name="opencode-1", session=None,
                                                     host=operator_window.LOCAL, record={}))
    pane = operator_window.ApprovalsPane(owner)
    try:
        pane.table.selectRow(0)
        pane.update_buttons()
        assert pane.main_scope == "name"
        assert pane.allow_name_button.isEnabled() and pane.allow_name_button.property("role") == "primary"
        assert all(b.property("role") != "primary" for b in (pane.allow_button, pane.allow_run_button,
                                                             pane.allow_always_button))
        named = []
        monkeypatch.setattr(pane, "act_name", lambda scope, entry=None: named.append(scope))
        pane.shortcut("allow-run")
        assert named == ["run"]
        # its menu: the three scopes, each one click (and every address, shown where the question offers it: b5eeae039)
        # (and since the workbench, 37c1e6899: every package mirror - shown on a workbench's question only)
        assert sorted(pane.name_actions) == ["always", "every", "mirrors", "once", "run"]
        assert not pane.name_actions["mirrors"].isVisible()
    finally:
        pane.deleteLater()


def test_enter_with_several_rows_selected_does_what_is_highlighted(env, qapp, page, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763700000-6-1", **AGAIN)
    question(directory, "1763700000-6-2", **{**AGAIN, "destination": "93.184.216.35:443", "address": "93.184.216.35"})
    page.poll()
    page.open.clearSelection()
    page.open.selectAll()
    assert len(page.chosen()) == 2
    page.update_buttons()
    highlighted = [b for b in (page.allow_button, page.allow_run_button, page.allow_always_button,
                               page.allow_name_button) if b.property("role") == "primary"]
    assert highlighted == [page.allow_run_button], [b.text() for b in highlighted]
    acted, named = [], []
    monkeypatch.setattr(page, "act", lambda action: acted.append(action))
    monkeypatch.setattr(page, "act_name", lambda scope, entry=None: named.append(scope))
    page.shortcut("allow-run")
    assert acted == ["allow-for-run"] and named == []
    # one row: Allow the name highlighted, Enter allows the name
    select(page, "1763700000-6-1")
    assert page.allow_name_button.property("role") == "primary"
    page.shortcut("allow-run")
    assert named == ["run"]


# --- German names the button as it reads (#8) ----------------------------------------------------------------------

def test_german_names_the_button_as_it_reads():
    button = i18n.TEXTS["Allow the name"]["de"]
    for key in ("({name} again at this address: use Allow the name to end these questions)",
                "({name} again, at another address: use Allow the name to end these questions)"):
        assert f"„{button}“" in i18n.TEXTS[key]["de"], i18n.TEXTS[key]["de"]


BUTTON_TEXTS = (
    "This address only: {name} at another address is asked about again (Allow the name opens HTTPS (port 443) of "
    "every address that proves to be it).",
    "This address only: a name opens HTTPS (port 443) only, so {name} at this port is asked about at each address.",
    "Allow always remembers {name} for the project and releases it for this run (every address that proves to be "
    "it, HTTPS port 443) if its certificate proves it on this connection; else this address only.",
    "Allow always remembers {name} for the project and releases it for this run: every address that proves to be "
    "it (HTTPS, port 443).",
    "Allow always remembers {name} for the project (sandbox-ai pinned it to this address).",
    "Allow always remembers this address only: {name} at another address is asked about again.",
    "a connection's address is opened and remembered - where it names a host on HTTPS (port 443), the name instead "
    "if its certificate proves it on that connection: remembered and released for the run, every address that "
    "proves to be it",
    "a connection's address is opened (that address only, not the name it claims: Allow the name on its question "
    "opens HTTPS (port 443) of every address of the name)",
    "Allow the {count} open questions of {what} - {scope}?\n\nEach is answered as its own Allow would answer it: "
    "{connection}; a looked-up name is opened, a request, a tool call or a push goes through (at most for the run). "
    "A canary's alarm, a page to open and a known malicious package stay open for you.\n\n{list}",
)


def test_every_new_text_is_in_every_language(qapp):
    in_every_language(BUTTON_TEXTS)
