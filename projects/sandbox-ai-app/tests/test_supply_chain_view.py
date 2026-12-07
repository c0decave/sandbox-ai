"""The Supply chain tab of the Approvals page, offscreen, against a stand-in for `sandbox-ai supply-chain check` (the
documented JSON; the real command is not needed): the project of the tab shown, on its host; Check (offline) and Check
online… (asked first, what leaves the host said); the summary, the sortable table with the filter by severity, the
details with the fix, Copy and Export… as text, the empty and error states, an older sandbox-ai told as an update, the
right-click menu mirroring the buttons, the project tab's right-click entry. The GUI thread never runs the command
(BLOCKING_SAI)."""
import copy
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from sandbox_ai_app import backend, pages, supply_chain_view, theme, widgets  # noqa: E402
from sandbox_ai_app.supply_chain_view import SupplyChainView  # noqa: E402

from test_accessibility import unnamed  # noqa: E402
from test_projects import env, window  # noqa: E402,F401 - the window of the project tests
from test_supply_chain_backend import SAMPLE  # noqa: E402


def at_once(function, *args, done, **kw):
    try:
        result = function(*args)
    except Exception as exc:  # noqa: BLE001 - as background hands it on
        done(None, exc)
        return
    done(result, None)


class FakeSai:
    """supply_chain_check as the real one answers: the sample's JSON, parsed and bounded."""

    def __init__(self, text=None, error=None):
        self.calls, self.text, self.error = [], json.dumps(SAMPLE) if text is None else text, error

    def supply_chain_check(self, directory, online=False, host=None):
        self.calls.append((directory, online, host))
        if self.error is not None:
            raise self.error
        return backend.parse_supply_chain(self.text)


@pytest.fixture
def asked(monkeypatch):
    monkeypatch.setattr(supply_chain_view, "background", at_once)
    class Questions(list):
        answer = True
    questions = Questions()

    def ask_first(parent, action, title, text, accept, detail=None, details=None, reject=None):
        assert backend.needs_confirm(action, detail) is not None, action
        questions.append((action, text))
        return questions.answer
    monkeypatch.setattr(supply_chain_view, "ask_first", ask_first)
    return questions


def column(view, number):
    return [view.tree.topLevelItem(i).text(number) for i in range(view.tree.topLevelItemCount())]


def select(view, package):
    for index in range(view.tree.topLevelItemCount()):
        if view.tree.topLevelItem(index).text(2) == package:
            view.tree.setCurrentItem(view.tree.topLevelItem(index))
            return view.tree.topLevelItem(index)
    raise AssertionError(f"no row {package!r}")


def menu_texts(view):
    return [str(entry) for entry in widgets.menu_entries(widgets.menu_of(view.tree))]


def test_without_a_project_nothing_can_be_checked(qapp, asked):
    view = SupplyChainView(FakeSai())
    assert "No project chosen" in view.where.text()
    assert not view.check_button.isEnabled() and "Open a project first" in view.check_button.toolTip()
    assert not view.online_button.isEnabled() and not view.copy_button.isEnabled()
    view.check()
    assert view.sai.calls == []
    assert unnamed(view) == []


def test_check_lists_the_findings_worst_first_with_the_fix_in_the_details(qapp, asked):
    sai = FakeSai()
    view = SupplyChainView(sai)
    counted = []
    view.counted.connect(counted.append)
    view.set_project("/srv/app")
    assert view.where.text() == "Project: /srv/app" and "Not checked yet" in view.status.text()
    view.check_button.click()
    assert sai.calls == [("/srv/app", False, None)], "offline, on this machine"
    assert asked == [], "an offline check asks nothing"
    assert column(view, 0) == ["Block", "Warning", "Warning", "Note", "Note"]
    assert view.tree.topLevelItem(0).foreground(0).color() == theme.color("bad")
    assert view.tree.topLevelItem(1).foreground(0).color() == theme.color("warn")
    assert view.summary.text().startswith("1 blocking, 2 warnings, 2 notes in 124 packages of 3 files")
    assert "offline" in view.summary.text() and counted[-1] == 3
    assert view.status.text() == "5 findings. Choose one to see why and how to fix it."
    assert "Checked: 2026-12-05T10:00:00Z" in view.detail.toPlainText(), "no row chosen: what was read"
    assert "package-lock.json" in view.detail.toPlainText() and "offline: no registry was asked" in view.detail.toPlainText()
    row = select(view, "evil-pkg")
    assert row.text(1) == "malicious package" and row.text(4) == "package-lock.json:40"
    detail = view.detail.toPlainText()
    assert "evil-pkg 1.0.0" in detail and "on the list of malicious packages" in detail and "Fix" in detail
    assert "remove it" in detail
    assert "Fix: remove it" in row.toolTip(5).replace("&gt;", ">") or "remove it" in row.toolTip(5)
    assert view.check_button.isEnabled(), "enabled again once it answered"


def test_check_online_asks_first_and_says_what_leaves_the_host(qapp, asked):
    sai = FakeSai(json.dumps({**SAMPLE, "online": True}))
    view = SupplyChainView(sai)
    view.set_project("/srv/app")
    asked.answer = False
    view.online_button.click()
    assert asked[-1][0] == "supply-chain-online" and "osv.dev" in asked[-1][1] and "/srv/app" in asked[-1][1]
    assert sai.calls == [], "Cancel: nothing is sent"
    asked.answer = True
    view.online_button.click()
    assert sai.calls == [("/srv/app", True, None)]
    assert "online: registries and osv.dev asked" in view.summary.text()


def test_a_project_of_a_host_is_checked_there(qapp, asked):
    sai = FakeSai()
    view = SupplyChainView(sai)
    view.set_project("/srv/app", "ct1")
    assert view.where.text() == "Project: /srv/app on ct1"
    view.check()
    assert sai.calls == [("/srv/app", False, "ct1")]
    view.online_button.click()
    assert "ct1" in asked[-1][1] and sai.calls[-1] == ("/srv/app", True, "ct1")
    assert "/srv/app on ct1" in view.text().splitlines()[0]


def test_the_filter_shows_one_severity_and_the_summary_says_so(qapp, asked):
    view = SupplyChainView(FakeSai())
    view.set_project("/srv/app")
    view.check()
    view.filter.setCurrentIndex(view.filter.findData("warn"))
    assert column(view, 0) == ["Warning", "Warning"] and "2 of 5 listed" in view.summary.text()
    view.filter.setCurrentIndex(view.filter.findData("all"))
    select(view, "evil-pkg")
    view.filter.setCurrentIndex(view.filter.findData("block"))
    assert column(view, 2) == ["evil-pkg"] and view.current()["package"] == "evil-pkg", "the row chosen stays"
    view.filter.setCurrentIndex(view.filter.findData("note"))
    assert column(view, 0) == ["Note", "Note"]
    view.filter.setCurrentIndex(view.filter.findData("all"))
    assert view.tree.topLevelItemCount() == 5


def test_the_table_sorts_by_severity_package_and_file_with_its_line(qapp, asked):
    view = SupplyChainView(FakeSai())
    view.set_project("/srv/app")
    view.check()
    view.tree.sortByColumn(2, Qt.SortOrder.AscendingOrder)
    assert column(view, 2) == ["", "", "esbuild", "evil-pkg", "requests"]
    view.tree.sortByColumn(0, Qt.SortOrder.DescendingOrder)
    assert column(view, 0)[-1] == "Block"
    view.tree.sortByColumn(4, Qt.SortOrder.AscendingOrder)
    assert column(view, 4)[0] == "" and column(view, 4)[-1] == "requirements.txt:3"
    assert column(view, 4)[1:3] == [".github/workflows/ci.yml:12", "package-lock.json:40"] or \
        column(view, 4)[1] == ".github/workflows/ci.yml:12"


def test_a_clean_project_says_so_and_what_was_read(qapp, asked):
    clean = {**SAMPLE, "findings": [], "summary": {"block": 0, "warn": 0, "note": 0}, "notes": []}
    view = SupplyChainView(FakeSai(json.dumps(clean)))
    view.set_project("/srv/app")
    view.check()
    assert view.tree.topLevelItemCount() == 0
    assert view.status.text() == "Nothing found: no risky package or CI step."
    assert "0 blocking, 0 warnings, 0 notes" in view.summary.text()
    assert not view.copy_button.isEnabled() and "No finding is shown" in view.copy_button.toolTip()
    assert "package-lock.json" in view.detail.toPlainText()
    empty = {**clean, "files": [], "packages": {}}
    view.sai.text = json.dumps(empty)
    view.check()
    assert "No lockfile, manifest or CI file found" in view.detail.toPlainText()


def test_errors_are_said_and_an_older_sandbox_ai_as_an_update(qapp, asked):
    sai = FakeSai(error=ValueError("not a folder: /srv/app\x1b[31m"))
    view = SupplyChainView(sai)
    view.set_project("/srv/app")
    view.check()
    assert view.status.text().startswith("Not checked: not a folder: /srv/app") and "\x1b" not in view.status.text()
    assert view.tree.topLevelItemCount() == 0 and view.check_button.isEnabled()
    sai.error = backend.SupplyChainUnavailable()
    view.check()
    assert "sandbox-ai 0.2.71 or newer" in view.status.text()
    sai.error = TimeoutError("no answer in time")
    view.check()
    assert "Not checked" in view.status.text()


def test_an_old_answer_never_reaches_another_project(qapp, monkeypatch):
    later = []
    monkeypatch.setattr(supply_chain_view, "background", lambda function, *a, done, **k: later.append((function, a, done)))
    view = SupplyChainView(FakeSai())
    view.set_project("/srv/app")
    view.check()
    assert not view.check_button.isEnabled() and "Checking" in view.check_button.toolTip()
    view.check()
    assert len(later) == 1, "one check at a time"
    view.set_project("/srv/other")
    assert view.check_button.isEnabled(), "another project: its own check"
    function, args, done = later[0]
    done(function(*args), None)
    assert view.tree.topLevelItemCount() == 0 and "Not checked yet" in view.status.text()


def test_findings_quoting_a_lockfile_are_shown_as_text(qapp, asked):
    evil = copy.deepcopy(SAMPLE)
    evil["findings"] = [{"id": "x", "severity": "block", "kind": "malicious", "package": "<b>pkg</b>\x1b[2J",
                         "version": "1", "file": "a\nb", "line": 2, "why": "<script>alert(1)</script>\x07",
                         "fix": "rm -rf <i>"}]
    view = SupplyChainView(FakeSai(json.dumps(evil)))
    view.set_project("/srv/app")
    view.check()
    row = view.tree.topLevelItem(0)
    assert "\x1b" not in row.text(2) and "\\x1b" in row.text(2) and "\n" not in row.text(4)
    assert "<script>" not in row.toolTip(5) and "&lt;script&gt;" in row.toolTip(5)
    assert "\x07" not in view.text() and "\x1b" not in view.text()


def test_copy_and_export_give_the_findings_shown_as_text(qapp, asked, monkeypatch, tmp_path):
    view = SupplyChainView(FakeSai())
    view.set_project("/srv/app")
    assert view.copy() is None and view.export() is None, "nothing checked: nothing to give"
    view.check()
    view.filter.setCurrentIndex(view.filter.findData("block"))
    copied = view.copy()
    assert QtWidgets.QApplication.clipboard().text() == copied
    assert "Supply chain: /srv/app" in copied and "evil-pkg 1.0.0" in copied and "requests" not in copied
    assert "1 blocking, 2 warnings" in copied and "Fix" in copied and "remove it" in copied
    assert view.status.text() == "Copied 1 findings."
    target = tmp_path / "findings.txt"
    from sandbox_ai_app import state
    monkeypatch.setattr(state, "choose_save", lambda *args, **kwargs: str(target))
    assert view.export() == str(target) and target.read_text() == copied
    assert oct(target.stat().st_mode & 0o777) == "0o600"
    monkeypatch.setattr(state, "choose_save", lambda *args, **kwargs: "")
    assert view.export() is None
    problems = []
    monkeypatch.setattr(widgets, "warn", lambda parent, title, text: problems.append(text))
    monkeypatch.setattr(state, "choose_save", lambda *args, **kwargs: str(tmp_path / "no" / "such" / "file.txt"))
    assert view.export() is None and problems and "Cannot write" in problems[0]


def test_the_right_click_menu_has_every_button(qapp, asked):
    view = SupplyChainView(FakeSai())
    view.set_project("/srv/app")
    view.check()
    select(view, "requests")
    entries = menu_texts(view)
    for text in ("Check", "Check online…", "Copy as text", "Export…", "Show in the File manager"):
        assert any(text in entry for entry in entries), (text, entries)
    shown = []
    view.show_files.connect(lambda host, folder: shown.append((host, folder)))
    view.files_button.click()
    assert shown == [("local", "/srv/app")]
    view.set_project("/srv/app", "ct1")
    view.files_button.click()
    assert shown[-1] == ("ct1", "/srv/app")


# -- in the Approvals page and the window --

@pytest.fixture
def page(qapp, tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    made = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    yield made
    made.timer.stop()
    made.blocked.timer.stop()
    made.deleteLater()


def test_the_approvals_page_has_the_tab_and_follows_the_project_of_the_tab_shown(page):
    tabs = page.page_tabs
    assert [tabs.tabText(i) for i in range(tabs.count())] == ["Questions", "Inspection", "Supply chain"]
    assert tabs.widget(2) is page.supply_chain and "lockfiles" in tabs.tabToolTip(2)
    page.set_active_tab({"kind": "project", "path": "/srv/app", "key": "project:/srv/app"})
    assert (page.supply_chain.project, page.supply_chain.host) == ("/srv/app", "local")
    page.set_active_tab({"kind": "project", "path": "/srv/remote", "host": "ct1", "key": "project:ct1:/srv/remote"})
    assert (page.supply_chain.project, page.supply_chain.host) == ("/srv/remote", "ct1")
    page.set_active_tab({"kind": "session", "path": "", "name": "s", "id": "s", "key": "session:s"})
    assert page.supply_chain.project is None, "a tab without a project folder: none"
    page.show_supply_chain({"kind": "project", "path": "/srv/app", "key": "project:/srv/app"})
    assert tabs.currentWidget() is page.supply_chain and page.supply_chain.project == "/srv/app"
    page.supply_chain.counted.emit(4)
    assert tabs.tabText(2) == "Supply chain (4)"
    page.supply_chain.counted.emit(0)
    assert tabs.tabText(2) == "Supply chain"


def test_the_view_has_no_blocking_call_on_the_gui_thread():
    """supply_chain_check is declared slow (test_references.BLOCKING_SAI) and reached through background only."""
    from pathlib import Path
    source = Path(supply_chain_view.__file__).read_text()
    assert "background(self.sai.supply_chain_check" in source and "self.sai.supply_chain_check(" not in source


def test_every_kind_the_command_writes_has_its_words_and_an_unknown_one_is_shown_raw(qapp):
    kinds = {"malicious": "malicious package", "ci-pr-target-checkout": "CI: pull_request_target checks out the PR",
             "vulnerable": "known vulnerability", "url-source": "installed from a URL", "unpinned": "not pinned",
             "ci-unpinned": "CI action not pinned", "ci-pipe-to-shell": "CI pipes a download into a shell",
             "young": "young release", "new": "new package", "install-script": "install script",
             "no-integrity": "no checksum", "no-lockfile": "no lockfile", "offline-copy": "offline copy",
             "ci-write-all": "CI: write-all permissions"}
    for kind, words in kinds.items():
        assert supply_chain_view.kind_text(kind) == words, kind
    assert set(supply_chain_view.KINDS) == set(kinds)
    assert supply_chain_view.kind_text("something-new\x1b") == "something-new\\x1b"
    # a finding with the nulls and empty strings the command writes (offline-copy: no ecosystem, no file)
    finding = backend.parse_supply_chain(json.dumps({**SAMPLE, "findings": [
        {"id": "SC001", "severity": "note", "kind": "offline-copy", "ecosystem": "", "package": None, "version": None,
         "file": "", "line": None, "why": "the list is a copy", "fix": None}]}))["findings"][0]
    assert supply_chain_view.where_text(finding) == "" and "Package" not in supply_chain_view.finding_text(finding)


def test_a_project_tab_opens_the_check_from_its_right_click_menu(window, env, wait, monkeypatch):
    from test_projects import project
    folder = project(env, "app")
    ran = []
    monkeypatch.setattr(window.sai, "supply_chain_check",
                        lambda directory, online=False, host=None: ran.append((directory, online, host)) or
                        backend.parse_supply_chain(json.dumps(SAMPLE)))
    window.set_project(str(folder))
    actions = {name: (text, enabled, function)
               for name, text, enabled, function in window.tab_actions(window.tabs.find(f"project:{folder}"))}
    text, enabled, function = actions["supply-chain"]
    assert text == "Supply chain…" and enabled
    window.show_page("sandboxes")
    function()
    assert window.current_page() == "approvals"
    view = window.approvals.supply_chain
    assert window.approvals.page_tabs.currentWidget() is view and view.project == str(folder)
    view.check_button.click()
    assert wait(lambda: view.result is not None, 10) and ran == [(str(folder), False, None)]
    shown = []  # the project's folder in the File manager
    monkeypatch.setattr(window.files, "show_start", lambda host, path: shown.append((host, path)) or True)
    view.files_button.click()
    assert shown == [("local", str(folder))] and window.current_page() == "files"
