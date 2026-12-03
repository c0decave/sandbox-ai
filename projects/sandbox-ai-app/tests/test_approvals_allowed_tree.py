"""The Allowed now list as a tree (2026-12-03): a group per source, a row per name with its addresses folded under it,
the addresses without a name under one row, a filter, Revoke of a name or a group, and Allow everything… (asked first,
net allow RUN --allow-net 0.0.0.0/0 --allow-net ::/0 --dns, refused where the run's security mode refuses it)."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from allowed_tree import count, entries, groups, item_of, select, visible  # noqa: E402
from sandbox_ai_app import approvals_sections as sections, widgets  # noqa: E402
from test_approvals_blocked import env, fake_run, page  # noqa: E402,F401  (the page and its fake runs)

EVERYTHING = ["net", "allow", "opencode-1", "--allow-net", "0.0.0.0/0", "--allow-net", "::/0", "--dns"]


def many(names=40, per=4):
    """A run with NAMES names of PER addresses each (a CDN's: some shared with the next name), a bare address, a TCP
    port; two names answered from a question."""
    https = []
    for n in range(names):
        for k in range(per):
            https.append({"address": f"198.51.{n}.{k + 1}" if k < 3 else f"2001:db8::{n:x}:{k}",
                          "names": [f"h{n:02d}.example.org" if n % 2 else f"www.h{n:02d}.example.net"]})
    https.append({"address": "203.0.113.9", "names": []})
    return {"run": "opencode-1", "https": https, "tcp": [{"address": "192.0.2.4", "port": 22, "names": []}],
            "from_questions": {"h01.example.org": {"domain": "example.org"}}}


def show(env, page, wait, monkeypatch, shown, **fields):
    fake_run(env, "opencode-1", "alpha", **fields)
    called = []

    def call(*argv, **kwargs):
        called.append(list(argv))
        return (0, json.dumps(shown), "") if argv[:2] == ("net", "show") else (0, "", "")
    monkeypatch.setattr(page.sai, "call", call)
    page.poll()
    page.set_active_tab({"kind": "run", "id": "opencode-1"})
    page.sections.setCurrentWidget(page.allowed)
    page.allowed.refresh()
    assert wait(lambda: page.allowed.reading is None and page.allowed.rows_run, 20)
    return called


def test_forty_names_of_four_addresses_are_forty_rows_with_the_addresses_folded(env, qapp, page, wait, monkeypatch):
    show(env, page, wait, monkeypatch, many())
    allowed = page.allowed
    names = [row for row in entries(allowed) if row[0].endswith((".example.org", ".example.net"))]
    assert len(names) == 40 and all(row[1] == "addresses: 4" for row in names)
    assert count(allowed) == 40 + 1 + 1  # the names, the bare address, the TCP port
    seen = visible(allowed)
    assert not any(text.startswith("198.51.") for text in seen), "the addresses of a name are folded"
    assert len(seen) < 60, seen
    head = groups(allowed)
    assert head == ["Allowed during this run (41)", "Released from a question during this run (1)"]
    item = item_of(allowed, "h03.example.org")
    assert item.childCount() == 4 and not item.isExpanded()
    allowed.expand.click()
    assert any(text.startswith("198.51.3.") for text in visible(allowed))
    allowed.collapse.click()
    assert not any(text.startswith("198.51.") for text in visible(allowed))


def test_the_groups_say_where_it_comes_from_with_their_counts(env, qapp, page, wait, monkeypatch):
    shown = {**many(4, 2), "started": [
        {"kind": "preset", "what": "opencode", "source": "provider", "hosts": ["opencode.ai"]},
        {"kind": "tcp", "what": "192.0.2.5:22", "source": "option"}]}
    show(env, page, wait, monkeypatch, shown)
    head = groups(page.allowed)
    assert head[0].startswith("Allowed during this run (") and head[1].startswith("Released from a question")
    assert head[-2:] == ["At its start: the agent's provider (1)", "At its start: the start's own options (1)"]
    names = [row[0] for row in entries(page.allowed)][:3]
    assert names == sorted(names, key=sections.name_key), "alphabetical, a domain's subdomains together"


def test_a_domains_subdomains_stand_together(env, qapp, page, wait, monkeypatch):
    shown = {"https": [{"address": f"192.0.2.{n}", "names": [name]} for n, name in enumerate(
        ["www.b.org", "a.org", "api.a.org", "b.org", "c.net", "x.a.org"], 1)]}
    show(env, page, wait, monkeypatch, shown)
    assert [row[0] for row in entries(page.allowed)] == ["c.net", "a.org", "api.a.org", "x.a.org", "b.org", "www.b.org"]


def test_addresses_without_a_name_are_grouped_under_addresses(env, qapp, page, wait, monkeypatch):
    shown = {"https": [{"address": f"192.0.2.{n}", "names": []} for n in (30, 4, 5)] +
             [{"address": "2001:db8::1", "names": []}]}
    show(env, page, wait, monkeypatch, shown)
    allowed = page.allowed
    container = item_of(allowed, "Addresses")
    assert container.text(1) == "addresses: 4" and container.childCount() == 4
    assert [container.child(i).text(0) for i in range(4)] == ["192.0.2.4", "192.0.2.5", "192.0.2.30", "2001:db8::1"]


def test_the_filter_narrows_by_name_address_and_port_and_counts(env, qapp, page, wait, monkeypatch):
    show(env, page, wait, monkeypatch, many())
    allowed = page.allowed
    allowed.filter.setText("h07")
    assert [t for t in visible(allowed) if t.endswith(("example.org", "example.net"))] == ["h07.example.org"]
    assert groups(allowed) == ["Allowed during this run (1 of 41)"]
    allowed.filter.setText("198.51.12.2")  # an address of h12: its name shows, unfolded, with that address
    shown = visible(allowed)
    assert "www.h12.example.net" in shown and "198.51.12.2" in shown and "198.51.12.1" not in shown
    allowed.filter.setText("4:22")  # a port
    assert "192.0.2.4:22" in visible(allowed)
    assert not any(text.endswith(("example.org", "example.net")) for text in visible(allowed))
    allowed.filter.setText("no-such-thing")
    assert visible(allowed) == [] and groups(allowed) == []
    allowed.filter.clear()
    assert len([t for t in visible(allowed) if t.endswith(("example.org", "example.net"))]) == 40


def test_revoke_of_a_name_sends_one_net_revoke_with_that_name(env, qapp, page, wait, monkeypatch):
    called = show(env, page, wait, monkeypatch, many())
    allowed = page.allowed
    select(allowed, "www.h02.example.net")
    assert [r["revoke"] for r in allowed.selected()] == [["--allow-host", "www.h02.example.net"]]
    allowed.revoke.click()
    assert wait(lambda: any(argv[:2] == ["net", "revoke"] for argv in called), 20)
    assert [argv for argv in called if argv[:2] == ["net", "revoke"]] == [
        ["net", "revoke", "opencode-1", "--allow-host", "www.h02.example.net"]]


def test_an_address_under_a_name_revokes_its_name_and_a_group_revokes_what_it_shows(env, qapp, page, wait, monkeypatch):
    called = show(env, page, wait, monkeypatch, many(6, 2))
    allowed = page.allowed
    item_of(allowed, "h01.example.org").child(1).setSelected(True)
    assert [r["destination"] for r in allowed.selected()] == ["h01.example.org"]
    allowed.filter.setText("example.net")
    allowed.tree.clearSelection()
    group = allowed.nodes[0]["item"]
    group.setSelected(True)
    chosen = allowed.selected()
    assert sorted(r["destination"] for r in chosen) == ["www.h00.example.net", "www.h02.example.net",
                                                        "www.h04.example.net"], "the names shown only"
    allowed.revoke.click()
    assert wait(lambda: any(argv[:2] == ["net", "revoke"] for argv in called), 20)
    revoke = next(argv for argv in called if argv[:2] == ["net", "revoke"])
    assert revoke[:3] == ["net", "revoke", "opencode-1"] and revoke.count("--allow-host") == 3
    text = widgets.SHOWN[-1][1]
    assert "www.h00.example.net (addresses: 2)" in text


def test_a_group_and_a_name_are_in_the_context_menu_like_the_buttons(env, qapp, page, wait, monkeypatch):
    show(env, page, wait, monkeypatch, many(2, 2))
    allowed = page.allowed
    menu = widgets.menu_of(allowed.tree)
    texts = [a.text() for a in menu.actions() if a.text()]
    for button in (allowed.revoke, allowed.everything, allowed.copy, allowed.expand, allowed.collapse):
        assert widgets.button_text(button) in texts, widgets.button_text(button)


def test_what_stays_over_a_refresh_the_unfolded_name_and_the_selection(env, qapp, page, wait, monkeypatch):
    show(env, page, wait, monkeypatch, many(4, 2))
    allowed = page.allowed
    item_of(allowed, "h01.example.org").setExpanded(True)
    select(allowed, "www.h02.example.net")
    allowed.refresh()
    assert wait(lambda: allowed.reading is None, 20)
    assert item_of(allowed, "h01.example.org").isExpanded() and not item_of(allowed, "www.h00.example.net").isExpanded()
    assert [r["destination"] for r in allowed.selected()] == ["www.h02.example.net"]


# -- Allow everything…

def test_allow_everything_asks_first_and_runs_net_allow_with_both_networks_and_dns(env, qapp, page, wait, monkeypatch):
    called = show(env, page, wait, monkeypatch, {"https": []}, mode={"name": "medium", "refuses": []})
    allowed = page.allowed
    assert allowed.everything.isEnabled() and allowed.everything.text() == "Allow everything…"
    allowed.everything.click()
    title, text, _ = widgets.SHOWN[-1]
    assert title == "Allow everything: opencode-1"
    for word in ("every server on the internet", "local network", "connection proxy", "approvals for publishing",
                 "privacy check", "kill switch", "Revoke takes it back"):
        assert word in text, word
    assert wait(lambda: EVERYTHING in called, 20)
    assert "--keep" not in next(argv for argv in called if argv[:2] == ["net", "allow"])


def test_allow_everything_can_be_kept_for_later_starts(env, qapp, page, wait, monkeypatch):
    called = show(env, page, wait, monkeypatch, {"https": []})
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "keep")
    page.allowed.everything.click()
    assert wait(lambda: EVERYTHING + ["--keep"] in called, 20)


def test_declining_the_question_runs_nothing(env, qapp, page, wait, monkeypatch):
    called = show(env, page, wait, monkeypatch, {"https": []})
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    page.allowed.everything.click()
    assert not any(argv[:2] == ["net", "allow"] for argv in called)


@pytest.mark.parametrize("mode", [{"name": "high", "approval_scope": "run"},
                                  {"name": "paranoid", "refuses": ["--allow", "--dns", "--allow-host"]},
                                  {"name": "custom", "refuses": ["--dns"]}])
def test_allow_everything_is_off_where_the_security_mode_refuses_it_and_says_why(env, qapp, page, wait, monkeypatch,
                                                                                 mode):
    called = show(env, page, wait, monkeypatch, {"https": []}, mode=mode)
    button = page.allowed.everything
    assert not button.isEnabled()
    assert f"The security mode {mode['name']} of this sandbox refuses it" in button.toolTip()
    assert "start it again with a laxer mode" in button.toolTip()
    page.allowed.allow_everything()  # (a click on a greyed button does nothing; the method checks as well)
    assert not any(argv[:2] == ["net", "allow"] for argv in called)


def test_allow_everything_is_off_when_everything_is_open_already_or_no_run_is_chosen(env, qapp, page, wait, monkeypatch):
    show(env, page, wait, monkeypatch, {"all_ports": ["0.0.0.0/0", "::/0"], "dns": ["9.9.9.9"], "https": []})
    assert not page.allowed.everything.isEnabled() and "already" in page.allowed.everything.toolTip()
    page.header.choice.setCurrentIndex(page.header.choice.findData("all"))
    page.header.changed.emit()
    assert wait(lambda: page.allowed.reading is None and not page.allowed.everything.isEnabled(), 20)
    assert "Choose one running sandbox" in page.allowed.everything.toolTip()


def test_everything_refusal_reads_the_mode_record():
    refusal = sections.everything_refusal
    assert refusal({"mode": {"name": "high"}}) and refusal({"mode": {"name": "paranoid", "refuses": ["--allow"]}})
    assert refusal({"mode": {"name": "medium", "refuses": []}}) is None and refusal({}) is None
    assert refusal({"mode": {"name": "high", "refuses": ["--allow-host"]}}) is None, "the record says what it refuses"


def test_the_new_texts_are_translated():
    from sandbox_ai_app import i18n
    for text in ("Allow everything…", "Filter: a name, an address or a port", "addresses: {count}", "Unfold all",
                 "Fold all", "Allowed during this run", "At its start: {source}", "{title} ({shown} of {count})"):
        for language in ("de", "pl", "fi"):
            i18n.set_language(language)
            try:
                assert i18n.tr(text) != text, (language, text)
            finally:
                i18n.set_language("en")
