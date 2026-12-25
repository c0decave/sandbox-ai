"""The DNS blocklists in the app (user 2026-11-30: "DNS-Sperrlisten, die man nur anhaken muss, und es wird sichtbar, wenn
diese angefragt werden"), offscreen: the tab of the Activity page (a box per list, the radio buttons of an exclusive group
and None of these, Recommended, Sync now off the GUI thread with its progress and result, the state of each copy, the hits
of a run, mute, the exceptions), the commands it builds for this machine and for a host, the row below a running start on
the Sessions page, the safeguard kind and the muted lists of the popups. A fake `sai` answers as `sandbox-ai dns-lists
... --json` does (the documents of sandbox/dns_lists.py); the commands themselves are checked against a fake `host_run`."""
import contextlib
import json
import os
import threading
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QCheckBox, QRadioButton  # noqa: E402

from sandbox_ai_app import backend, dns_lists_view as D, i18n, safeguards_view, widgets  # noqa: E402
from sandbox_ai_app.activity_page import ActivityPage  # noqa: E402
from sandbox_ai_app.dns_lists_view import DnsListsView  # noqa: E402


def entry(ident, name, category, group=None, recommended=False, kind="domains", note="A note.", **more):
    return {"id": ident, "name": name, "category": category, "source": "HaGeZi", "homepage": "https://example.org/x",
            "url": "https://example.org/x.txt", "format": "domains", "kind": kind, "license": "GPL-3.0", "note": note,
            "note_de": "Eine Notiz.", "exclusive": group, "recommended": recommended, "enabled": False,
            "verified": "2026-11-01", **more}


LISTS = [entry("hagezi-light", "HaGeZi Light", "all-in-one", "hagezi-main"),
         entry("hagezi-pro", "HaGeZi Pro", "all-in-one", "hagezi-main", recommended=True),
         entry("oisd-small", "OISD Small", "all-in-one", "oisd-main"),
         entry("oisd-big", "OISD Big", "all-in-one", "oisd-main"),
         entry("stevenblack-unified", "StevenBlack", "all-in-one"),
         entry("hagezi-tif-medium", "HaGeZi TIF medium", "security", "hagezi-tif", recommended=True),
         entry("hagezi-tif", "HaGeZi TIF", "security", "hagezi-tif"),
         entry("hagezi-fake", "HaGeZi Fake", "security"),
         entry("hagezi-doh-ips", "HaGeZi DoH addresses", "dns-bypass", kind="ip")]
TITLES = {"all-in-one": ("All-in-one", "Alles in einem"), "security": ("Security", "Sicherheit"),
          "dns-bypass": ("DNS bypass", "DNS-Umgehung")}


def catalog_document(ticked=()):
    categories = []
    for category, (title, german) in TITLES.items():
        categories.append({"id": category, "title": title, "title_de": german, "note": "Note of " + title,
                           "note_de": "Notiz", "lists": [{**e, "enabled": e["id"] in ticked}
                                                         for e in LISTS if e["category"] == category]})
    groups = {}
    for e in LISTS:
        if e["exclusive"]:
            groups.setdefault(e["exclusive"], []).append(e["id"])
    return {"categories": categories, "enabled": [e["id"] for e in LISTS if e["id"] in ticked],
            "recommended": [e["id"] for e in LISTS if e["recommended"]], "exclusive": groups, "sources": []}


def status_row(ident, synced=True, age=1, entries=1234, problem=None, stale=False):
    base = next(e for e in LISTS if e["id"] == ident)
    return {"id": ident, "name": base["name"], "category": base["category"], "kind": base["kind"], "enabled": True,
            "synced": synced, "fetched": "2026-11-29T10:00:00Z" if synced else None, "age_days": age if synced else None,
            "stale": stale, "entries": entries if synced else 0, "bytes": 99 if synced else 0,
            "sha256": "ab" * 32 if synced else None,
            "problem": problem if problem or synced else "not synced: nothing is refused by it yet"}


HIT = {"host": "ads.example.org", "list": "hagezi-pro", "name": "HaGeZi Pro", "category": "all-in-one",
       "asker": "agent", "via": ["dns"], "count": 42, "first": "2026-11-30T08:00:00Z", "last": "2026-11-30T08:30:00Z",
       "run": "claude-1"}
HIT2 = {**HIT, "host": "<b>t.example.net</b>", "count": 3, "asker": "MCP server github", "via": ["sni"]}


class FakeSai:
    """`sandbox-ai dns-lists` as the documents say, for the host the page asks (every call is noted with its thread)."""

    def __init__(self, ticked=(), synced=None, muted=(), exceptions=(), runs=None, hits=None, sync_error=None):
        self.ticked, self.muted = list(ticked), list(muted)
        self.synced = {i: status_row(i) for i in (synced if synced is not None else ticked)}
        self.exceptions = [dict(row) for row in exceptions]
        self.runs = runs if runs is not None else [{"run": "claude-2", "last": "2026-11-30T09:00:00Z", "names": 2,
                                                    "records": 5},
                                                   {"run": "claude-1", "last": "2026-11-29T09:00:00Z", "names": 1,
                                                    "records": 1}]
        self.hits = hits if hits is not None else {"claude-2": [HIT, HIT2], "claude-1": [HIT]}
        self.sync_error, self.calls, self.gate, self.fail = sync_error or {}, [], None, {}

    @contextlib.contextmanager
    def watching(self, output=None, cancelled=None, errors_only=False):  # (SandboxAI.watching: Cancel ends the command)
        self.watched = (output, cancelled, errors_only)
        yield

    def note(self, name, *args):
        self.calls.append((name, args, threading.current_thread() is threading.main_thread()))

    def names(self):
        return [call[0] for call in self.calls]

    def has_dns_lists(self):
        return True

    def dns_catalog(self, host="local"):
        self.note("catalog", host)
        return catalog_document(self.ticked)

    def dns_status(self, host="local"):
        self.note("status", host)
        rows = [self.synced.get(e["id"]) or status_row(e["id"], synced=False) for e in LISTS if e["id"] in self.ticked]
        return {"directory": "/x", "enabled": list(self.ticked), "lists": rows, "muted": list(self.muted),
                "stale": any(r["stale"] for r in rows), "entries": sum(r["entries"] for r in rows), "problems": []}

    def dns_enable(self, host, ids=(), recommended=False):
        self.note("enable", host, tuple(ids), recommended)
        if "enable" in self.fail:
            raise ValueError(self.fail["enable"])
        ids = list(ids) + ([e["id"] for e in LISTS if e["recommended"]] if recommended else [])
        replaced = []
        for ident in ids:
            group = next(e for e in LISTS if e["id"] == ident)["exclusive"]
            for other in [e["id"] for e in LISTS if group and e["exclusive"] == group and e["id"] != ident]:
                if other in self.ticked:
                    self.ticked.remove(other)
                    replaced.append([other, ident, group])
            if ident not in self.ticked:
                self.ticked.append(ident)
        return {"enabled": list(self.ticked), "replaced": replaced}

    def dns_disable(self, host, ids=(), everything=False):
        self.note("disable", host, tuple(ids), everything)
        self.ticked = [i for i in self.ticked if i not in ids]
        return {"enabled": list(self.ticked)}

    def dns_sync(self, host, ids=()):
        self.note("sync", host, tuple(ids))
        if self.gate is not None:
            self.gate.wait(5)
        done, failed = [], []
        for ident in ids or self.ticked:
            if ident in self.sync_error:
                failed.append({"id": ident, "error": self.sync_error[ident]})
            else:
                self.synced[ident] = status_row(ident, entries=5000)
                done.append(self.synced[ident])
        return {"synced": done, "failed": failed}

    def dns_exceptions(self, host="local"):
        self.note("exceptions", host)
        return [dict(row) for row in self.exceptions]

    def dns_allow(self, host, domains, project=None):
        self.note("allow", host, tuple(domains), project)
        self.exceptions += [{"project": project, "domain": d} for d in domains]
        return 0, "allowed\n", ""

    def dns_forget(self, host, domains, project=None):
        self.note("forget", host, tuple(domains), project)
        self.exceptions = [r for r in self.exceptions if not (r["domain"] in domains and r["project"] == project)]
        return 0, "forgot\n", ""

    def dns_mute(self, host, ids, muted=True):
        self.note("mute", host, tuple(ids), muted)
        for ident in ids:
            if muted and ident not in self.muted:
                self.muted.append(ident)
            if not muted and ident in self.muted:
                self.muted.remove(ident)
        return 0, "muted\n", ""

    def dns_hit_runs(self, host="local"):
        self.note("hit_runs", host)
        return [dict(r) for r in self.runs]

    def dns_hits(self, host, run):
        self.note("hits", host, run)
        rows = self.hits.get(run, [])
        return {"hits": [dict(r) for r in rows], "summary": {
            "total": sum(r["count"] for r in rows), "names": len({r["host"] for r in rows}),
            "lists": [{"list": "hagezi-pro", "name": "HaGeZi Pro", "category": "all-in-one",
                       "count": sum(r["count"] for r in rows), "names": len(rows)}],
            "top": [{"host": r["host"], "count": r["count"]} for r in rows]}}


def loaded(view, wait, rows=True):
    view.refresh()
    assert wait(lambda: view.tree.topLevelItemCount() > 0), view.status.text()
    return view


def item_of(view, ident):
    return view.items[ident]


def texts(view):
    return [text for text, _ in widgets.menu_entries(widgets.menu_of(view))]


# -- the pure parts --

def test_the_plan_groups_the_exclusive_lists_and_ends_each_group_with_none_of_these():
    plan = D.plan_rows(catalog_document())
    names = [(c["id"], [(r[0], r[1]["id"] if r[0] == "list" else r[1]) for r in rows]) for c, rows in plan]
    assert names[0] == ("all-in-one", [("list", "hagezi-light"), ("list", "hagezi-pro"), ("none", "hagezi-main"),
                                       ("list", "oisd-small"), ("list", "oisd-big"), ("none", "oisd-main"),
                                       ("list", "stevenblack-unified")])
    assert names[1][1][-1] == ("list", "hagezi-fake") and ("none", "hagezi-tif") in names[1][1]
    # the group may come from the catalog's "exclusive" map only (an entry without its own field)
    document = catalog_document()
    for category in document["categories"]:
        for e in category["lists"]:
            e["exclusive"] = None
    plain = D.plan_rows(document)
    assert [r[0] for r in plain[0][1]].count("none") == 2


def test_the_state_of_a_copy_in_words_and_colours():
    assert D.list_state(status_row("hagezi-pro", synced=False)) == ("not synced", "warn")
    assert D.list_state(status_row("hagezi-pro", age=2)) == ("up to date", None)
    assert D.list_state(status_row("hagezi-pro", age=20, stale=True, problem="20 days old")) == (
        "old: synced 20 days ago", "warn")
    assert D.list_state(status_row("hagezi-pro", problem="the file does not match its SHA-256")) == (
        "damaged: sync it again", "bad")
    assert D.list_state(None) == ("", None)
    assert D.names_text(status_row("hagezi-pro", entries=1234567)) == "1,234,567"
    assert D.names_text(status_row("hagezi-doh-ips", entries=12), "ip") == "12 addresses"
    assert D.names_text(status_row("hagezi-pro", synced=False)) == ""
    assert "2026" in D.synced_text(status_row("hagezi-pro")) and D.synced_text(status_row("hagezi-pro", synced=False)) == ""


def test_a_tooltip_names_the_note_the_licence_the_source_and_the_homepage():
    tip = D.list_tip(entry("x-1", "X", "security", "g", recommended=True, kind="ip"), status_row("hagezi-pro"))
    for needle in ("X", "A note.", "From HaGeZi · licence GPL-3.0", "https://example.org/x", "Recommended",
                   "A list of addresses", "Excludes the other lists of its group", "id x-1"):
        assert needle in tip, needle


def test_the_summary_sentences_of_a_run_and_of_a_start():
    document = FakeSai().dns_hits("local", "claude-2")
    assert D.summary_line(document) == "45 refusals of 2 names: HaGeZi Pro ×45"
    assert D.summary_line({"hits": [], "summary": {"total": 0}}) == "No name was refused by a DNS blocklist in this run."
    fact, tip = D.sessions_line(document["summary"])
    assert fact == "45 refusals of 2 names (HaGeZi Pro ×45)" and "Asked for most: ads.example.org ×42" in tip
    assert D.sessions_line({"total": 0}) is None and D.sessions_line(None) is None


# -- the page --

def test_the_lists_are_shown_by_category_with_a_box_a_radio_and_a_recommended_mark(qapp, wait):
    view = loaded(DnsListsView(FakeSai(ticked=["hagezi-pro", "stevenblack-unified"])), wait)
    heads = [view.tree.topLevelItem(i).text(0) for i in range(view.tree.topLevelItemCount())]
    assert heads == ["All-in-one", "Security", "DNS bypass"]
    assert isinstance(view.boxes["stevenblack-unified"], QCheckBox) and isinstance(view.boxes["hagezi-pro"], QRadioButton)
    assert view.boxes["hagezi-pro"].isChecked() and view.boxes["stevenblack-unified"].isChecked()
    assert not view.boxes["hagezi-light"].isChecked() and not view.boxes["oisd-small"].isChecked()
    assert view.boxes["hagezi-pro"].text() == "HaGeZi Pro  ★ Recommended"
    assert view.boxes["hagezi-light"].text() == "HaGeZi Light", "only the recommended ones are marked"
    assert view.status.text() == "" and view.counts.text().startswith("2 lists ticked")
    # None of these: ticked in a group none of whose lists is, not in the one that has one
    assert view.none_boxes[("all-in-one", "oisd-main")].isChecked()
    assert not view.none_boxes[("all-in-one", "hagezi-main")].isChecked()
    # the note, licence, source and homepage on hover - escaped
    tip = view.items["hagezi-pro"].toolTip(0)
    assert "licence GPL-3.0" in tip and "https://example.org/x" in tip and "A note." in tip
    assert view.tree.topLevelItem(0).toolTip(0).startswith("<p style='white-space:pre-wrap'>")
    markup = entry("x-2", "<b>Evil</b>", "security", note="<img src=x onerror=1>")
    assert "<b>" not in widgets.safe_tooltip(D.list_tip(markup)).replace("<p style='white-space:pre-wrap'>", "")


def test_a_list_not_ticked_has_no_state_and_a_ticked_one_says_when_how_many_and_how_old(qapp, wait):
    sai = FakeSai(ticked=["hagezi-pro", "oisd-small", "hagezi-light", "hagezi-fake"], synced=["hagezi-pro"])
    sai.synced["hagezi-light"] = status_row("hagezi-light", age=20, stale=True, problem="20 days old")
    sai.synced["hagezi-fake"] = status_row("hagezi-fake", problem="the file is not the one that was synced")
    view = loaded(DnsListsView(sai), wait)
    pro, light, small, fake = (view.items[i] for i in ("hagezi-pro", "hagezi-light", "oisd-small", "hagezi-fake"))
    assert [pro.text(2), pro.text(4)] == ["1,234", "up to date"] and pro.text(3) != ""
    assert light.text(4) == "old: synced 20 days ago"
    assert small.text(2) == "" and small.text(3) == "" and small.text(4) == "not synced"
    assert fake.text(4) == "damaged: sync it again"
    assert view.items["oisd-big"].text(4) == "", "a list that is not ticked says nothing of a copy"
    from sandbox_ai_app import theme
    assert small.foreground(4).color() == theme.color("warn") and fake.foreground(4).color() == theme.color("bad")
    assert "1 not synced yet" in view.counts.text() and "press Sync now" in view.counts.text()


def test_ticking_a_box_enables_it_on_the_host_and_says_the_list_is_not_here_yet(qapp, wait):
    sai = FakeSai()
    view = loaded(DnsListsView(sai), wait)
    view.boxes["stevenblack-unified"].click()
    assert wait(lambda: ("enable", ("local", ("stevenblack-unified",), False), False) in sai.calls)
    assert wait(lambda: view.status.text().startswith("Ticked. Sync now downloads it"))
    assert sai.ticked == ["stevenblack-unified"]
    assert wait(lambda: view.items["stevenblack-unified"].text(4) == "not synced")
    assert all(on_main is False for name, _, on_main in sai.calls if name in ("enable", "status", "catalog")), \
        "every command in the background"
    view.boxes["stevenblack-unified"].click()  # unticked again
    assert wait(lambda: ("disable", ("local", ("stevenblack-unified",), False), False) in sai.calls)
    assert wait(lambda: not sai.ticked and view.counts.text().startswith("No list is ticked"))
    assert not view.boxes["stevenblack-unified"].isChecked()


def test_the_lists_of_an_exclusive_group_are_radio_buttons_and_the_second_replaces_the_first(qapp, wait):
    sai = FakeSai(ticked=["hagezi-light"])
    view = loaded(DnsListsView(sai), wait)
    assert view.boxes["hagezi-light"].isChecked()
    view.boxes["hagezi-pro"].click()
    assert wait(lambda: sai.ticked == ["hagezi-pro"])
    assert wait(lambda: "HaGeZi Pro replaces HaGeZi Light: only one of its group at a time" in view.status.text())
    assert view.boxes["hagezi-pro"].isChecked() and not view.boxes["hagezi-light"].isChecked()
    group = view.boxes["hagezi-pro"].group()
    assert group is view.boxes["hagezi-light"].group() and group is view.none_boxes[("all-in-one", "hagezi-main")].group()
    assert group is not view.boxes["oisd-small"].group(), "each group on its own"


def test_none_of_these_unticks_the_whole_group_and_is_ticked_in_a_group_without_one(qapp, wait):
    sai = FakeSai(ticked=["hagezi-pro", "stevenblack-unified"])
    view = loaded(DnsListsView(sai), wait)
    none = view.none_boxes[("all-in-one", "hagezi-main")]
    none.click()
    assert wait(lambda: ("disable", ("local", ("hagezi-pro",), False), False) in sai.calls)
    assert wait(lambda: sai.ticked == ["stevenblack-unified"] and none.isChecked())
    assert not view.boxes["hagezi-pro"].isChecked() and view.boxes["stevenblack-unified"].isChecked()


def test_recommended_ticks_the_recommended_set_in_one_click_with_the_command(qapp, wait):
    sai = FakeSai()
    view = loaded(DnsListsView(sai), wait)
    view.recommended_button.click()
    assert wait(lambda: ("enable", ("local", (), True), False) in sai.calls)
    assert wait(lambda: view.boxes["hagezi-pro"].isChecked() and view.boxes["hagezi-tif-medium"].isChecked())
    assert wait(lambda: view.status.text() == "The recommended lists are ticked. Sync now downloads them.")
    assert not view.boxes["hagezi-light"].isChecked()
    assert view.recommended_button.isEnabled()


def test_a_refused_tick_says_why_and_shows_what_is_true(qapp, wait):
    sai = FakeSai(ticked=["hagezi-fake"])
    sai.fail["enable"] = "no such list: stevenblack-unified"
    view = loaded(DnsListsView(sai), wait)
    view.boxes["stevenblack-unified"].click()
    assert wait(lambda: view.status.text().startswith("Not changed: no such list"))
    assert wait(lambda: not view.boxes["stevenblack-unified"].isChecked() and view.boxes["hagezi-fake"].isChecked())


def test_sync_now_runs_off_the_gui_thread_with_its_progress_and_shows_the_result(qapp, wait):
    sai = FakeSai(ticked=["hagezi-pro", "stevenblack-unified", "hagezi-fake"], synced=[],
                  sync_error={"stevenblack-unified": "no name found in what it answered"})
    view = loaded(DnsListsView(sai), wait)
    assert view.items["hagezi-pro"].text(4) == "not synced"
    sai.gate = threading.Event()
    view.sync_button.click()
    assert wait(lambda: view.task.running and not view.sync_button.isEnabled())
    assert wait(lambda: view.task.label.text().startswith("Syncing HaGeZi Pro (1 of 3)…"))
    assert not view.tree.isEnabled() and not view.recommended_button.isEnabled(), "nothing changes while it runs"
    sai.gate.set()
    assert wait(lambda: not view.task.running and view.status.text().startswith("Synced 2 lists, 10,000 names."))
    text = view.status.text()
    assert "StevenBlack: not synced: no name found in what it answered" in text
    assert sai.names().count("sync") == 3 and all(c[2] is False for c in sai.calls if c[0] == "sync")
    assert [c[1][1] for c in sai.calls if c[0] == "sync"] == [("hagezi-pro",), ("stevenblack-unified",),
                                                              ("hagezi-fake",)]
    assert wait(lambda: view.items["hagezi-pro"].text(4) == "up to date" and view.items["hagezi-pro"].text(2) == "5,000")
    assert view.sync_button.isEnabled() and view.tree.isEnabled()


def test_cancel_stops_the_sync_between_two_lists(qapp, wait):
    sai = FakeSai(ticked=["hagezi-pro", "stevenblack-unified", "hagezi-fake"], synced=[])
    view = loaded(DnsListsView(sai), wait)
    sai.gate = threading.Event()
    view.sync_button.click()
    assert wait(lambda: view.task.running and sai.names().count("sync") == 1)
    view.task.cancel()
    sai.gate.set()
    assert wait(lambda: not view.task.running and "Cancelled." in view.status.text())
    assert sai.names().count("sync") == 1, "the next lists were never asked for"
    assert view.status.text().startswith("Synced 1 lists, 5,000 names. Cancelled.")


def test_sync_this_list_syncs_only_the_chosen_one_and_nothing_without_a_tick(qapp, wait):
    sai = FakeSai(ticked=["hagezi-pro", "oisd-small"], synced=[])
    view = loaded(DnsListsView(sai), wait)
    assert not view.sync_one_button.isEnabled() and "Choose a list first." in view.sync_one_button.toolTip()
    view.tree.setCurrentItem(view.items["oisd-small"])
    assert view.sync_one_button.isEnabled()
    view.sync_one_button.click()
    assert wait(lambda: view.status.text().startswith("Synced 1 lists"))
    assert [c[1][1] for c in sai.calls if c[0] == "sync"] == [("oisd-small",)]
    empty = loaded(DnsListsView(FakeSai()), wait)
    assert not empty.sync_button.isEnabled() and "Tick a list first." in empty.sync_button.toolTip()


def test_a_failing_sync_call_is_one_line_per_list_never_an_exception(qapp, wait):
    sai = FakeSai(ticked=["hagezi-pro"], synced=[])
    sai.dns_sync = lambda host, ids=(): (_ for _ in ()).throw(ValueError("connection refused"))
    view = loaded(DnsListsView(sai), wait)
    view.sync_button.click()
    assert wait(lambda: "HaGeZi Pro: not synced: connection refused" in view.status.text())
    assert view.sync_button.isEnabled()


def test_the_hits_of_the_newest_run_are_listed_with_who_asked_how_often_and_when(qapp, wait):
    sai = FakeSai(ticked=["hagezi-pro"])
    view = loaded(DnsListsView(sai), wait)
    assert wait(lambda: view.hit_tree.topLevelItemCount() == 2)
    assert view.chosen_run() == "claude-2", "the newest run first"
    assert [view.run_box.itemData(i) for i in range(view.run_box.count())] == ["claude-1", "claude-2"]  # (A-Z)
    first, second = view.hit_tree.topLevelItem(0), view.hit_tree.topLevelItem(1)
    assert [first.text(i) for i in range(5)] == ["ads.example.org", "HaGeZi Pro", "all-in-one", "agent", "42"]
    assert first.text(5) != "" and second.text(0) == "<b>t.example.net</b>", "plain text, never markup"
    assert "Through: dns" in first.toolTip(0) and "42 times" in first.toolTip(0)
    assert view.hit_summary.text() == "45 refusals of 2 names: HaGeZi Pro ×45"
    view.run_box.setCurrentIndex(view.run_box.findData("claude-1"))
    assert wait(lambda: view.hit_tree.topLevelItemCount() == 1)
    assert ("hits", ("local", "claude-1"), False) in sai.calls
    empty = loaded(DnsListsView(FakeSai(runs=[])), wait)
    assert wait(lambda: empty.hit_summary.text() == "No run asked for a name on a ticked list yet.")
    assert empty.hit_tree.topLevelItemCount() == 0 and not empty.allow_button.isEnabled()


def test_a_hit_can_be_copied_allowed_and_its_list_muted_from_the_buttons_and_the_right_click(qapp, wait):
    sai = FakeSai(ticked=["hagezi-pro"])
    view = loaded(DnsListsView(sai), wait)
    assert wait(lambda: view.hit_tree.topLevelItemCount() == 2)
    assert not view.allow_button.isEnabled() and "Choose a name first." in view.allow_button.toolTip()
    view.hit_tree.setCurrentItem(view.hit_tree.topLevelItem(0))
    assert view.allow_button.isEnabled() and view.copy_name_button.isEnabled() and view.hit_mute_button.isEnabled()
    menu = [text for text, _ in widgets.menu_entries(widgets.menu_of(view.hit_tree))]
    assert menu[:3] == ["Allow this name…", "Copy the name", "Mute announcements of its list"]
    view.copy_name_button.click()
    from PySide6.QtGui import QGuiApplication
    assert QGuiApplication.clipboard().text() == "ads.example.org"
    view.allow_button.click()
    assert view.lower.currentIndex() == 1 and view.name_edit.text() == "ads.example.org"
    assert "Choose where ads.example.org passes" in view.exception_status.text()
    view.lower.setCurrentIndex(0)
    view.hit_mute_button.click()
    assert wait(lambda: ("mute", ("local", ("hagezi-pro",), True), False) in sai.calls)
    assert wait(lambda: view.hit_mute_button.text() == "Announce its list again")
    assert "HaGeZi Pro: its hits are recorded, but no popup tells them." in view.status.text()
    view.hit_mute_button.click()
    assert wait(lambda: sai.muted == [] and view.hit_mute_button.text() == "Mute announcements of its list")


def test_a_list_can_be_muted_from_its_row_and_the_right_click_offers_the_buttons_commands(qapp, wait):
    sai = FakeSai(ticked=["hagezi-pro", "oisd-small"])
    view = loaded(DnsListsView(sai), wait)
    view.tree.setCurrentItem(view.items["oisd-small"])
    assert texts(view.tree)[:5] == ["Untick this list", "Sync this list", "Mute announcements of this list",
                                    "Recommended", "Sync now"]
    assert "Copy the id" in texts(view.tree) and "Refresh" in texts(view.tree)
    view.tree.setCurrentItem(view.items["stevenblack-unified"])
    assert texts(view.tree)[0] == "Tick this list"
    view.tree.setCurrentItem(view.items["oisd-small"])
    view.mute_button.click()
    assert wait(lambda: sai.muted == ["oisd-small"])
    assert wait(lambda: view.mute_button.text() == "Announce this list again")
    menu = widgets.menu_of(view.tree)
    next(a for a in menu.actions() if a.text() == "Copy the id").trigger()
    from PySide6.QtGui import QGuiApplication
    assert QGuiApplication.clipboard().text() == "oisd-small"
    next(a for a in menu.actions() if a.text() == "Untick this list").trigger()
    assert wait(lambda: "oisd-small" not in sai.ticked)


def test_allowing_a_name_asks_first_and_forgetting_takes_it_back(qapp, wait, monkeypatch):
    asked = []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr("sandbox_ai_app.dns_lists_view.ask_first",
                        lambda parent, action, title, text, accept, *a, **k: asked.append((action, text)) or True)
    sai = FakeSai(ticked=["hagezi-pro"], exceptions=[{"project": None, "domain": "old.example.org"}])
    view = loaded(DnsListsView(sai), wait)
    assert wait(lambda: view.exception_tree.topLevelItemCount() == 1)
    assert view.exception_tree.topLevelItem(0).text(1) == "every project"
    assert not view.add_button.isEnabled() and "Type the name to allow first." in view.add_button.toolTip()
    view.name_edit.setText("ads.example.org, t.example.net")
    assert view.add_button.isEnabled()
    view.add_button.click()
    assert asked[0][0] == "dns-lists-allow" and "ads.example.org, t.example.net" in asked[0][1]
    assert "every run of every project" in asked[0][1] and asked[0][1].startswith("On this computer: ")
    assert wait(lambda: ("allow", ("local", ("ads.example.org", "t.example.net"), None), False) in sai.calls)
    assert wait(lambda: view.exception_tree.topLevelItemCount() == 3 and view.name_edit.text() == "")
    assert "Allowed: ads.example.org, t.example.net" in view.exception_status.text()
    # one project: its folder is asked for, and goes with the command
    view.scope_box.setCurrentIndex(1)
    assert view.project_edit.isEnabled()
    view.name_edit.setText("x.example.org")
    assert not view.add_button.isEnabled() and "Type the project's folder first." in view.add_button.toolTip()
    view.project_edit.setText("/home/me/project")
    view.add_button.click()
    assert wait(lambda: ("allow", ("local", ("x.example.org",), "/home/me/project"), False) in sai.calls)
    assert wait(lambda: any(view.exception_tree.topLevelItem(i).text(1) == "/home/me/project"
                            for i in range(view.exception_tree.topLevelItemCount())))
    # forget the chosen ones (Delete too: the menu offers the button's command)
    view.exception_tree.topLevelItem(0).setSelected(True)
    assert view.forget_button.isEnabled() and texts(view.exception_tree)[0] == "Forget"
    view.forget_button.click()
    assert wait(lambda: ("forget", ("local", ("old.example.org",), None), False) in sai.calls)
    assert wait(lambda: view.exception_tree.topLevelItemCount() == 3)
    declined = []
    monkeypatch.setattr("sandbox_ai_app.dns_lists_view.ask_first", lambda *a, **k: declined.append(1) and False)
    view.name_edit.setText("never.example.org")
    view.scope_box.setCurrentIndex(0)
    view.add_button.click()
    assert declined == [1] and not any(c[1][1] == ("never.example.org",) for c in sai.calls if c[0] == "allow")


def test_the_host_chosen_is_the_host_of_every_command_and_nothing_of_the_host_before_stays(qapp, wait):
    sai = FakeSai(ticked=["hagezi-pro"])
    view = loaded(DnsListsView(sai), wait)
    assert wait(lambda: view.hit_tree.topLevelItemCount() == 2)
    mark = len(sai.calls)
    view.set_host("ct1")
    assert view.tree.topLevelItemCount() == 0 and view.hit_tree.topLevelItemCount() == 0 and view.run_box.count() == 0
    assert wait(lambda: view.tree.topLevelItemCount() > 0 and view.hit_tree.topLevelItemCount() == 2)
    assert {c[1][0] for c in sai.calls[mark:]} == {"ct1"}, sai.calls[mark:]
    view.boxes["hagezi-fake"].click()
    assert wait(lambda: ("enable", ("ct1", ("hagezi-fake",), False), False) in sai.calls)
    view.sync_button.click()
    assert wait(lambda: any(c[0] == "sync" and c[1][0] == "ct1" for c in sai.calls))
    view.set_host("local")
    assert wait(lambda: any(c[0] == "catalog" and c[1] == ("local",) for c in sai.calls[-6:]))
    # a late answer of the host before is never shown
    view.set_host("ct2")
    view.loaded(view.token - 1, (catalog_document(["oisd-big"]), {"lists": [], "enabled": ["oisd-big"]}), None)
    assert "oisd-big" not in view.boxes


def test_a_sandbox_ai_without_the_command_says_what_to_do(qapp, wait):
    class Old:
        def has_dns_lists(self):
            return False
    view = DnsListsView(Old())
    view.refresh()
    assert view.status.text() == "This sandbox-ai has no DNS blocklists yet; update it with: sandbox-ai update"
    broken = FakeSai()
    broken.dns_catalog = lambda host="local": (_ for _ in ()).throw(ValueError("sandbox-ai on ct1 is too old"))
    view = DnsListsView(broken)
    view.refresh()
    assert wait(lambda: view.status.text().startswith("Cannot read the DNS blocklists: sandbox-ai on ct1 is too old"))


def test_live_hits_read_the_hits_again_soon(qapp, wait):
    sai = FakeSai(ticked=["hagezi-pro"])
    view = loaded(DnsListsView(sai), wait)
    assert wait(lambda: view.hit_tree.topLevelItemCount() == 2)
    view.live_timer.setInterval(10)
    before = sai.names().count("hit_runs")
    view.add_live([{"kind": "firewall"}])
    assert not view.live_timer.isActive()
    view.add_live([{"kind": "dns-list", "details": {"list": "hagezi-pro"}}])
    assert wait(lambda: sai.names().count("hit_runs") == before + 1)
    view.set_host("ct1")
    view.add_live([{"kind": "dns-list"}])
    assert not view.live_timer.isActive(), "never for a host's lists"


def test_the_tab_is_on_the_activity_page_follows_its_host_and_has_german_words(qapp, wait):
    sai = FakeSai(ticked=["hagezi-pro"])
    page = ActivityPage(sai)
    names = [page.tabs.tabText(i) for i in range(page.tabs.count())]
    assert names[-1] == "DNS blocklists" and page.tabs.widget(page.tabs.count() - 1) is page.dns_lists
    page.dns_lists.set_host("ct1")
    assert page.dns_lists.host == "ct1"
    i18n.set_language("de")
    try:
        page = ActivityPage(sai)
        assert page.tabs.tabText(page.tabs.count() - 1) == "DNS-Sperrlisten"
        view = loaded(DnsListsView(FakeSai(ticked=["hagezi-pro"])), wait)
        assert view.tree.topLevelItem(0).text(0) == "Alles in einem"
        assert view.boxes["hagezi-pro"].text().endswith("Empfohlen")
        assert view.recommended_button.text() == "Empfohlen" and view.sync_button.text() == "Jetzt laden"
        assert "Eine Notiz." in view.items["hagezi-pro"].toolTip(0)
        assert view.items["hagezi-pro"].text(4) == "aktuell"
        assert view.none_boxes[("all-in-one", "oisd-main")].text() == "Keine davon"
        for word in ("Session", "Sandboxes"):
            assert word not in view.status.text() + view.counts.text()
    finally:
        i18n.set_language("en")


def test_the_tab_has_a_short_title_in_polish_and_finnish_so_the_tab_bar_does_not_scroll(qapp):
    """The Activity page's six tabs fit its narrowest window in every language (test_l10n_layout): the tab's own key
    ("tab|DNS blocklists") gives Polish and Finnish a short word, the Help and the Sessions row the full name."""
    try:
        for language, tab, full in (("pl", "DNS", "Listy blokad DNS"), ("fi", "DNS-estot", "DNS-estolistat")):
            i18n.set_language(language)
            page = ActivityPage(FakeSai())
            assert page.tabs.tabText(page.tabs.count() - 1) == tab
            assert i18n.tr("DNS blocklists") == full
    finally:
        i18n.set_language("en")


# -- the commands, as they go to this machine and to a host --

class Runner:
    """backend.SandboxAI.host_run, recorded: what each method asks for, and what the host answers."""

    def __init__(self, sai, answers=None):
        self.asked, self.answers = [], answers or {}
        sai.host_run = self.run

    def run(self, host, *args, timeout=120, input=None):
        self.asked.append((host, args, timeout))
        for prefix, answer in self.answers.items():
            if args[:len(prefix)] == prefix:
                return answer
        return 0, "{}", ""


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    return backend.SandboxAI()


def test_every_method_builds_the_command_for_this_machine_and_for_a_host(api):
    runner = Runner(api, {("dns-lists", "catalog"): (0, json.dumps(catalog_document()), ""),
                          ("dns-lists", "status"): (0, json.dumps(FakeSai().dns_status("local")), ""),
                          ("dns-lists", "list"): (0, json.dumps([{"project": None, "domain": "a.example.org"}, 5]), ""),
                          ("dns-lists", "check"): (1, json.dumps([{"domain": "a.example.org", "lists": []}]), ""),
                          ("dns-lists", "hits"): (0, json.dumps({"hits": [], "summary": {"total": 0}}), ""),
                          ("dns-lists", "sync"): (1, json.dumps({"synced": [], "failed": [{"id": "x", "error": "e"}]}), "")})
    for host in ("local", "ct1"):
        api.dns_catalog(host)
        api.dns_status(host)
        api.dns_enable(host, ["hagezi-pro", "oisd-small"])
        api.dns_enable(host, recommended=True)
        api.dns_disable(host, ["hagezi-pro"])
        api.dns_disable(host, everything=True)
        assert api.dns_sync(host)["failed"][0]["id"] == "x", "a sync that failed a list still answers"
        api.dns_sync(host, ["oisd-big"])
        assert api.dns_check(host, ["A.Example.org."]) == [{"domain": "a.example.org", "lists": []}]
        assert api.dns_exceptions(host) == [{"project": None, "domain": "a.example.org"}]
        api.dns_allow(host, ["Ads.Example.org"])
        api.dns_allow(host, ["ads.example.org"], "/home/me/p")
        api.dns_forget(host, ["ads.example.org"], "/home/me/p")
        api.dns_mute(host, ["hagezi-pro"])
        api.dns_mute(host, ["hagezi-pro"], muted=False)
        api.dns_hits(host, "claude-1")
    local = [(args, timeout) for host, args, timeout in runner.asked if host == "local"]
    remote = [(args, timeout) for host, args, timeout in runner.asked if host == "ct1"]
    assert local == remote and len(local) == 16
    commands = [args for args, _ in local]
    assert commands == [
        ("dns-lists", "catalog", "--json"), ("dns-lists", "status", "--json"),
        ("dns-lists", "enable", "--json", "--", "hagezi-pro", "oisd-small"),
        ("dns-lists", "enable", "--json", "--recommended"),
        ("dns-lists", "disable", "--json", "--", "hagezi-pro"), ("dns-lists", "disable", "--json", "--all"),
        ("dns-lists", "sync", "--json"), ("dns-lists", "sync", "--json", "--", "oisd-big"),
        ("dns-lists", "check", "--json", "--", "a.example.org"), ("dns-lists", "list", "--all", "--json"),
        ("dns-lists", "allow", "--everywhere", "--", "ads.example.org"),
        ("dns-lists", "allow", "--project=/home/me/p", "--", "ads.example.org"),
        ("dns-lists", "forget", "--project=/home/me/p", "--", "ads.example.org"),
        ("dns-lists", "mute", "--", "hagezi-pro"), ("dns-lists", "unmute", "--", "hagezi-pro"),
        ("dns-lists", "hits", "--json", "--", "claude-1")]
    assert dict(local)[("dns-lists", "sync", "--json")] == backend.SandboxAI.DNS_SYNC_WAIT, "a big list takes minutes"


def test_what_goes_back_to_sandbox_ai_is_checked_first_and_never_read_as_an_option(api):
    runner = Runner(api)
    for call in (lambda: api.dns_enable("local", ["--all"]), lambda: api.dns_enable("local", ["Upper"]),
                 lambda: api.dns_enable("local"), lambda: api.dns_disable("local"),
                 lambda: api.dns_sync("local", ["a b"]), lambda: api.dns_hits("local", "--json"),
                 lambda: api.dns_check("local", ["-x.example.org"]), lambda: api.dns_check("local", [])):
        with pytest.raises(ValueError):
            call()
    for result in (api.dns_allow("local", ["-oops.example.org"]), api.dns_allow("local", ["nodot"]),
                   api.dns_allow("local", ["a.example.org"], "relative/dir"), api.dns_forget("local", [""]),
                   api.dns_mute("local", ["--all"]), api.dns_mute("local", [])):
        assert result[0] == 2 and result[2]
    assert runner.asked == [], "nothing went out"


def test_an_old_sandbox_ai_and_an_error_say_what_to_do(api):
    Runner(api, {("dns-lists",): (2, "", "sandbox-ai: error: argument command: invalid choice: 'dns-lists' (choose from ...)")})
    with pytest.raises(ValueError, match="no DNS blocklists yet; update it with: sandbox-ai update"):
        api.dns_status("local")
    Runner(api, {("dns-lists",): (2, "", "sandbox-ai dns-lists: no such list: nope (sandbox-ai dns-lists catalog)")})
    with pytest.raises(ValueError, match="no such list: nope"):
        api.dns_enable("local", ["nope"])
    Runner(api, {("dns-lists",): (0, "not json", "")})
    with pytest.raises(ValueError):
        api.dns_catalog("local")
    Runner(api, {("dns-lists",): (0, "[]", "")})
    with pytest.raises(ValueError, match="not a catalog"):
        api.dns_catalog("local")
    api.too_old_text = lambda host, result, command: "update sandbox-ai on ct1" if host == "ct1" else None
    Runner(api, {("dns-lists",): (2, "", "invalid choice")})
    with pytest.raises(ValueError, match="update sandbox-ai on ct1"):
        api.dns_status("ct1")


def test_the_runs_with_hits_come_from_the_safeguard_records_newest_first(api):
    record = lambda run, host, when: json.dumps({"kind": "dns-list", "run": run, "time": when, "target": host,  # noqa: E731
                                                 "details": {"host": host}})
    out = "\n".join([record("claude-1", "a.example.org", "2026-11-29T08:00:00Z"),
                     record("claude-2", "b.example.org", "2026-11-30T08:00:00Z"),
                     record("claude-2", "c.example.org", "2026-11-30T09:00:00Z"),
                     record("claude-2", "c.example.org", "2026-11-30T09:01:00Z"),
                     json.dumps({"kind": "firewall", "run": "claude-3", "time": "2026-12-01T00:00:00Z"}),
                     record("-bad", "x.example.org", "2026-12-01T00:00:00Z"), "not json"])
    runner = Runner(api, {("safeguards",): (0, out, "")})
    assert api.dns_hit_runs("local") == [
        {"run": "claude-2", "last": "2026-11-30T09:01:00Z", "names": 2, "records": 3, "running": False},
        {"run": "claude-1", "last": "2026-11-29T08:00:00Z", "names": 1, "records": 1, "running": False}]
    assert runner.asked[0][1] == ("safeguards", "--all", "--kind", "dns-list", "--json", "--tail", "5000")
    Runner(api, {("safeguards",): (2, "", "boom")})
    with pytest.raises(ValueError, match="boom"):
        api.dns_hit_runs("local")


def test_the_muted_lists_are_read_from_this_machines_choices(api, tmp_path):
    assert api.muted_dns_lists() == set()
    if api.has_dns_lists():
        config = tmp_path / "config" / "sandbox-ai"
        config.mkdir(parents=True)
        (config / "dns-lists.json").write_text(json.dumps({"version": 1, "enabled": ["hagezi-pro"],
                                                            "muted": ["hagezi-pro"]}))
        assert api.muted_dns_lists() == {"hagezi-pro"}


# -- the safeguard kind, the popups --

def test_the_kind_has_its_titles_and_a_popup_says_the_name_and_who_asked(qapp):
    assert safeguards_view.TITLES["dns-list"] == "name on a DNS blocklist"
    assert safeguards_view.kind_title("dns-list") == "name on a DNS blocklist"
    entry_ = {"kind": "dns-list", "target": "ads.example.org (agent asked)", "level": "warning",
              "what": "ads.example.org (agent asked)", "why": "on the DNS blocklist HaGeZi Pro (all-in-one): its lookup "
              "was refused", "fix": "sandbox-ai dns-lists allow ads.example.org", "run": "claude-1"}
    level, title, text = safeguards_view.popup({"kind": "dns-list", "count": 12, "run": "claude-1", "entry": entry_})
    assert title == "claude-1: 12 refusals by a DNS blocklist (ads.example.org (agent asked)) in the last minute"
    level, title, text = safeguards_view.popup({"kind": "dns-list", "count": 1, "run": "claude-1", "entry": entry_,
                                                "level": "warning"})
    assert title == "claude-1: name on a DNS blocklist" and "HaGeZi Pro" in str(text)


def test_a_muted_list_pops_up_nothing_and_another_one_does(qapp, tmp_path, monkeypatch):
    from test_safeguards_view import Clock, LiveSai
    monkeypatch.setattr(backend, "setting", lambda name, settings=None: True if name == "notify_safeguards" else
                        backend.SETTINGS[name])
    sai = LiveSai(tmp_path)
    sai.muted_dns_lists = lambda: {"hagezi-pro"}
    shown, clock = [], Clock()
    alerts = SafeguardAlerts(sai, lambda *n: shown.append(n), interval=0, clock=clock)
    if "lists" not in alerts.notifier.__init__.__code__.co_varnames:
        pytest.skip("this sandbox-ai's Notifier knows no muted lists")
    muted, records = alerts.read()
    assert alerts.muted_lists == {"hagezi-pro"}
    record = lambda ident, name, ident_list: {  # noqa: E731
        "v": 1, "time": "2026-11-30T10:00:05Z", "run": "claude-1", "kind": "dns-list", "level": "warning",
        "what": f"{name} (agent asked)", "why": "on the DNS blocklist", "fix": "x", "stays": False, "count": 1,
        "target": f"{name} (agent asked)", "id": ident, "details": {"list": ident_list, "host": name}}
    alerts.take([record("m1", "ads.example.org", "hagezi-pro")])
    assert shown == [], "a muted list is recorded, never announced"
    alerts.take([record("m2", "t.example.net", "oisd-big")])
    assert len(shown) == 1 and shown[0][1].startswith("claude-1: name on a DNS blocklist")


from sandbox_ai_app.safeguards_view import SafeguardAlerts  # noqa: E402


# -- the Sessions page --

sessions = pytest.importorskip("test_active_board")
from test_board_todos import FakeView, local_starts, projects, window  # noqa: E402,F401 - the fixtures of the Sessions tests
from test_pages_follow_host import close, isolated, make_window, sai, wait_for  # noqa: E402,F401
pytestmark_sessions = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                         reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
running = sessions.running


def with_hits(window, monkeypatch, summary):
    asked = []

    def dns_hits(host, run):
        asked.append((host, run, threading.current_thread() is threading.main_thread()))
        if isinstance(summary, Exception):
            raise summary
        return {"hits": [HIT], "summary": summary}
    monkeypatch.setattr(window.sai, "dns_hits", dns_hits, raising=False)
    return asked


@pytestmark_sessions
def test_a_running_start_shows_the_names_a_list_refused_below_its_parts(qapp, running, monkeypatch, wait):
    asked = with_hits(running, monkeypatch, FakeSai().dns_hits("local", "claude-2")["summary"])
    page = sessions.open_task(qapp, running)
    assert wait(lambda: any("DNS blocklists" in key for key in sessions.part_rows(page)))
    row = sessions.part_rows(page)["DNS blocklists"]
    assert row.text(1) == "names refused" and row.text(2) == "45 refusals of 2 names (HaGeZi Pro ×45)"
    from sandbox_ai_app import theme
    assert row.foreground(0).color().name().lower() == theme.color("warn").lower()
    assert "Asked for most: ads.example.org ×42" in row.toolTip(0)
    assert asked and asked[0][2] is False and asked[0][1] == "session-task", "read in the background, by its run"
    page.table.select_item(row)
    assert [text for text, _ in widgets.menu_entries(widgets.menu_of(page.table))][0] == "Show the names…"


@pytestmark_sessions
def test_nothing_is_shown_for_a_start_without_hits_or_a_sandbox_ai_without_the_command(qapp, running, monkeypatch, wait):
    with_hits(running, monkeypatch, {"total": 0, "names": 0, "lists": [], "top": []})
    page = sessions.open_task(qapp, running)
    assert wait(lambda: running.sai.dns_hits is not None)
    qapp.processEvents()
    assert "DNS blocklists" not in sessions.part_rows(page)
    with_hits(running, monkeypatch, ValueError("invalid choice: 'dns-lists'"))
    page.read_components(force=True)
    wait(lambda: False, timeout=0.5)
    assert "DNS blocklists" not in sessions.part_rows(page)


# -- the real command (this checkout's `sandbox-ai dns-lists`, state written below tmp_path, nothing downloaded) --

@pytest.fixture
def real(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data"),
                      ("XDG_RUNTIME_DIR", "runtime")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    if not os.environ.get("SANDBOX_AI_HOME"):
        pytest.skip("set SANDBOX_AI_HOME to a sandbox-ai checkout")
    api = backend.SandboxAI()
    if not api.has_dns_lists():
        pytest.skip("this sandbox-ai has no dns-lists yet")
    return api


BUILTIN = "sandbox-ai-telemetry"


def test_the_real_command_answers_what_the_methods_read(real, tmp_path):
    catalog = real.dns_catalog("local")
    ids = [e["id"] for c in catalog["categories"] for e in c["lists"]]
    assert "hagezi-pro" in ids and catalog["recommended"] and catalog["exclusive"]["hagezi-main"]
    # (sandbox-ai's own list ships ticked and copied from the package, never downloaded: 0.2.86, review D1)
    assert real.dns_enable("local", ["hagezi-light"])["enabled"] == [BUILTIN, "hagezi-light"]
    again = real.dns_enable("local", ["hagezi-pro"])
    assert again == {"enabled": [BUILTIN, "hagezi-pro"], "replaced": [["hagezi-light", "hagezi-pro", "hagezi-main"]]}
    status = real.dns_status("local")
    rows = {row["id"]: row for row in status["lists"]}
    assert status["enabled"] == [BUILTIN, "hagezi-pro"] and rows["hagezi-pro"]["synced"] is False
    assert "not synced" in rows["hagezi-pro"]["problem"] and rows[BUILTIN]["synced"] and not rows[BUILTIN]["problem"]
    assert set(real.dns_enable("local", recommended=True)["enabled"]) == \
        {BUILTIN, "hagezi-pro"} | set(catalog["recommended"])
    assert real.dns_disable("local", everything=True) == {"enabled": []}
    assert real.dns_mute("local", ["hagezi-pro"])[0] == 0 and real.muted_dns_lists() == {"hagezi-pro"}
    assert real.dns_status("local")["muted"] == ["hagezi-pro"]
    assert real.dns_mute("local", ["hagezi-pro"], muted=False)[0] == 0 and real.muted_dns_lists() == set()
    assert real.dns_mute("local", ["no-such-list"])[0] == 2
    assert real.dns_allow("local", ["ads.example.org"])[0] == 0
    assert real.dns_allow("local", ["x.example.org"], str(tmp_path))[0] == 0
    rows = real.dns_exceptions("local")
    assert {(r["project"], r["domain"]) for r in rows} == {(None, "ads.example.org"), (str(tmp_path), "x.example.org")}
    assert real.dns_forget("local", ["x.example.org"], str(tmp_path))[0] == 0
    assert real.dns_forget("local", ["x.example.org"], str(tmp_path))[0] == 1, "nothing left to forget"
    assert [r["domain"] for r in real.dns_exceptions("local")] == ["ads.example.org"]
    assert real.dns_check("local", ["ads.example.org"]) == [{"domain": "ads.example.org", "lists": []}]
    assert real.dns_hit_runs("local") == []
    with pytest.raises(ValueError, match="no records of a run"):
        real.dns_hits("local", "claude-nothing")


def test_the_page_over_the_real_command_ticks_the_recommended_lists(real, qapp, wait):
    view = DnsListsView(real)
    view.refresh()
    assert wait(lambda: len(view.boxes) > 60), view.status.text()
    # (only sandbox-ai's own list, ticked as it ships: 0.2.86, review D1)
    assert {i for i, box in view.boxes.items() if box.isChecked()} == {BUILTIN}
    view.recommended_button.click()
    assert wait(lambda: view.status.text() == "The recommended lists are ticked. Sync now downloads them.")
    recommended = {i for i, e in view.entries.items() if e.get("recommended")}
    assert recommended and wait(lambda: {i for i, b in view.boxes.items() if b.isChecked()} == recommended | {BUILTIN})
    assert wait(lambda: view.counts.text().startswith(f"{len(recommended | {BUILTIN})} lists ticked"))
    assert all(view.items[i].text(4) == "not synced" for i in recommended)
    view.none_boxes[("all-in-one", "hagezi-main")].click()
    assert wait(lambda: not view.boxes["hagezi-pro"].isChecked() and view.none_boxes[("all-in-one", "hagezi-main")].isChecked())
    assert wait(lambda: view.tree.isEnabled() and view.status.text() == "Saved."), "the command is done, the boxes are free"
    view.boxes["hagezi-light"].click()
    assert wait(lambda: view.status.text().startswith("Ticked. Sync now downloads it") and view.tree.isEnabled())
    assert view.boxes["hagezi-light"].isChecked() and not view.none_boxes[("all-in-one", "hagezi-main")].isChecked()
    view.boxes["hagezi-normal"].click()
    assert wait(lambda: view.boxes["hagezi-normal"].isChecked() and not view.boxes["hagezi-light"].isChecked())
    light, normal = view.entries["hagezi-light"]["name"], view.entries["hagezi-normal"]["name"]
    assert wait(lambda: view.status.text().startswith(f"{normal} replaces {light}: only one of its group at a time"))
    assert view.status.text().endswith("Sync now downloads it: until then nothing is refused by it.")
