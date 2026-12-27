"""The window of a run's network allowances (user 2026-12-10: "wenn wir firewall-regeln entfernen wollen, wäre es schöner
wenn wir in terminals -> während sie läuft -> entfernen -> ein fenster mit allen aktuellen freigaben angezeigt wird die
man dann durch buttons wie löschen, keep... manipulieren kann"): Terminals › While it runs › Remove… › Network
allowances… and Network › Revoke… open it. It lists everything the run may reach (the Allowed now list: names with
their addresses, TCP ports, networks, DNS, wildcards, host ports, Git logins, keys, variables, and what its start
opened, each with its source and how long it holds); Revoke, Keep, Untaint and Copy act on the selection, also from the
right-click menu; Revoke everything allowed during this run asks inside the window; a revoke the sandbox did not apply
is said so; when the run ends the window says so and its actions are off."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import Qt  # noqa: E402

from allowed_tree import count, entries, groups, item_of, select  # noqa: E402
from sandbox_ai_app import allowances_window as AW, backend, widgets  # noqa: E402

RUN = "web-1"
SHOWN = {
    "run": RUN,
    "https": [{"address": "192.0.2.10", "names": ["pypi.org"]}, {"address": "192.0.2.11", "names": ["pypi.org"]},
              {"address": "203.0.113.9", "names": []}],
    "tcp": [{"address": "192.0.2.4", "port": 22, "names": []}],
    "all_ports": ["198.51.100.0/24"],
    "dns": ["9.9.9.9"],
    "host_ports": [3000],
    "host_wildcards": ["*.example.org", "*.start.example"],
    "added_wildcards": ["*.example.org"],
    "by_name": [{"address": "192.0.2.77", "port": 8443, "names": ["pypi.org"]}],
    "git": [{"url": "https://git.example.org", "user": "me", "in_sandbox": False}],
    "api_keys": [{"name": "EXAMPLE_KEY", "host": "api.example.org"}],
    "variables": [{"name": "TOKEN_VAR", "secret": "s1"}],
    "from_questions": {"pypi.org": {"question": "1-2-3", "scope": "always"}},
    "started": [{"kind": "preset", "what": "opencode", "source": "provider", "hosts": ["opencode.ai"]},
                {"kind": "tcp", "what": "192.0.2.5:22", "source": "option"},
                {"kind": "https", "what": "registry.example.org", "source": "project",
                 "hosts": ["registry.example.org"], "scope": "every start of the project"}],
}
NOT_RUNNING = "web-1 is stopped: start it again first: sandbox-ai resume web-1"


def keep_item(kind, value, option=None, source="net allow", scope=None, ticked=True, offered=True, why=None):
    return {"id": f"{kind}:{value}", "kind": kind, "value": value, "source": source, "scope": scope,
            "option": option or ["--x", value], "ticked": ticked and offered, "offered": offered, "why": why,
            "session": False}


# what `sandbox-ai keep web-1 --json` lists (backend.keep_selection): what the run got that its project file lacks
KEEP = {"start": RUN, "project": "/srv/p/.sandbox-ai.json", "new_file": False, "can_save": True, "why": None,
        "mode": "lax", "setting": "ask", "notes": [], "items": [
            keep_item("host", "pypi.org", ["--allow-host", "pypi.org"], "approval", "always"),
            keep_item("wildcard", "*.example.org", ["--allow-host", "*.example.org"]),
            keep_item("address", "192.0.2.4:22", ["--allow-tcp", "192.0.2.4:22"]),
            keep_item("address", "203.0.113.9:443", ["--allow-tcp", "203.0.113.9:443"], "approval", "once",
                      ticked=False),
            keep_item("network", "198.51.100.0/24", ["--allow", "198.51.100.0/24"]),
            keep_item("dns", "9.9.9.9", ["--nameserver", "9.9.9.9"]),
            keep_item("host-port", "3000", ["--allow-host-port", "3000"])]}


class FakeSai:
    """sandbox-ai as the window asks it: call (this machine), host_run (a host), net_keep. Everything asked is in
    `asked` as (host, argv); `net revoke` answers REVOKE and, with FORGET, takes those options from what `net show`
    answers next."""

    def __init__(self, shown=None):
        self.shown = json.loads(json.dumps(SHOWN if shown is None else shown))
        self.asked, self.revoke_answer, self.show_answer = [], (0, "", ""), None
        self.forget = True
        # sandbox-ai keep NAME --json (keep_selection), keep --yes --only (keep_save), session options (saved options)
        self.keep_listing, self.keep_error, self.save_error, self.saved = json.loads(json.dumps(KEEP)), None, None, None
        self.saved_options, self.options_error, self.real, self.writes = None, None, None, []

    def answer(self, host, argv):
        self.asked.append((host, list(argv)))
        if argv[:2] == ("net", "show") or list(argv[:2]) == ["net", "show"]:
            if self.show_answer is not None:
                return self.show_answer
            return 0, json.dumps(self.shown), ""
        if list(argv[:2]) == ["net", "revoke"]:
            if self.revoke_answer[0] == 0 and self.forget:
                self.drop(list(argv[3:]))
            return self.revoke_answer
        if list(argv[:2]) == ["secrets", "revoke"]:
            self.shown["variables"] = [v for v in self.shown["variables"] if v["name"] != argv[3]]
        return 0, "", ""

    def drop(self, options):
        """What `net revoke OPTIONS` takes from what `net show` lists next."""
        shown, index = self.shown, 0
        while index < len(options):
            option = options[index]
            if option == "--dns":
                shown["dns"] = []
                index += 1
                continue
            value = options[index + 1]
            index += 2
            if option == "--allow-host":
                shown["https"] = [e for e in shown["https"] if value not in e["names"]]
                shown["host_wildcards"] = [w for w in shown["host_wildcards"] if w != value]
            elif option == "--allow-domain":
                shown["host_wildcards"] = [w for w in shown["host_wildcards"] if w != "*." + value]
                shown["from_questions"] = {k: v for k, v in shown.get("from_questions", {}).items()
                                           if v.get("domain") != value}
            elif option == "--allow-tcp":
                shown["tcp"] = [e for e in shown["tcp"] if f"{e['address']}:{e['port']}" != value]
            elif option == "--allow":
                shown["all_ports"] = [n for n in shown["all_ports"] if n != value]
                shown["https"] = [e for e in shown["https"] if e["address"] != value]
            elif option == "--allow-host-port":
                shown["host_ports"] = [p for p in shown["host_ports"] if str(p) != value]
            elif option == "--git-token-secret":
                shown["git"] = [g for g in shown["git"] if g["url"] != value.split("=")[0]]
            elif option == "--api-key":
                shown["api_keys"] = [k for k in shown["api_keys"] if k["name"] != value]

    def call(self, *argv, **kwargs):
        return self.answer("local", argv)

    def host_run(self, host, *argv, **kwargs):
        return self.answer(host, argv)

    def net_keep(self, host, run, every=False):
        self.asked.append((host, ["net", "show", run, "--keep-all" if every else "--keep"]))
        return 0, "kept in project: --allow-host pypi.org", ""

    def keep_selection(self, host, run):
        self.asked.append((host, ["keep", run, "--json"]))
        if self.keep_error:
            raise ValueError(self.keep_error)
        return self.keep_listing

    def keep_save(self, host, run, ids):
        self.asked.append((host, ["keep", run, "--yes", "--only", *ids]))
        if self.save_error:
            raise ValueError(self.save_error)
        saved = list(ids) if self.saved is None else self.saved
        return {"project": "/srv/p/.sandbox-ai.json", "saved": saved, "added": [f"--kept {i}" for i in saved],
                "new_file": False, "notes": []}

    def session_saved_options(self, host, name):
        self.asked.append((host, ["session", "options", name, "--json"]))
        if self.options_error:
            raise ValueError(self.options_error)
        return self.saved_options

    def session_drop_options(self, host, name, specs):
        self.asked.append((host, ["session", "options", name, *[f"--drop-option={s}" for s in specs]]))
        return [f"dropped: --{s.replace('=', ' ')}" for s in specs]

    # (the project file: the app's own machinery, on a file in a temporary folder)
    @property
    def launcher(self):
        return self.real.launcher

    def review_project(self, directory):
        return self.real.review_project(directory)

    def write_project(self, directory, document):
        self.writes.append((str(directory), json.loads(json.dumps(document))))
        return self.real.write_project(directory, document)

    def commands(self, word, host="local"):
        return [argv for where, argv in self.asked if where == host and argv[0] == word and argv[:2] != ["net", "show"]]


@pytest.fixture(autouse=True)
def no_dialogs(monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    AW.WINDOWS.clear()
    yield
    for window in list(AW.WINDOWS.values()):
        window.close()
        window.deleteLater()
    AW.WINDOWS.clear()


@pytest.fixture
def opened(qapp, wait):
    made = []

    def make(sai=None, host="local", run=RUN, **kwargs):
        sai = sai or FakeSai()
        window = AW.AllowancesWindow(None, sai, host, run, **kwargs)
        made.append(window)
        window.show()
        assert wait(lambda: window.panel.reading is None and window.panel.rows_run, 20), "the list was not read"
        return window, sai
    yield make
    for window in made:
        window.timer.stop()
        window.close()
        window.deleteLater()


def confirm(window, wait):
    """The inside question of the window answered Yes (its accept button)."""
    strip = window.panel.strip
    assert strip.isVisibleTo(window) and strip.accept_button.isVisibleTo(window), "no question inside the window"
    strip.accept_button.click()


def settled(window, wait):
    assert wait(lambda: window.panel.reading is None and window.panel.working is False and
                window.panel.message.text() != "Working…", 20)


# -- what it lists --

def test_the_window_lists_every_kind_of_allowance_with_its_source_and_how_long(opened):
    window, _sai = opened()
    assert window.windowTitle() == "Network allowances of web-1"
    assert window.isModal() is False
    panel = window.panel
    rows = {row[0]: row for row in entries(panel)}
    for destination, kind in (("pypi.org", "released from a question"), ("192.0.2.4:22", "TCP port"),
                              ("198.51.100.0/24", "every port and protocol"), ("9.9.9.9", "DNS (lookups)"),
                              ("127.0.0.1:3000", "a port of this computer"), ("*.example.org", "host wildcard"),
                              ("https://git.example.org", "Git login"), ("api.example.org", "API key"),
                              ("TOKEN_VAR", "Variable"), ("192.0.2.77:8443", "passed by name"),
                              ("registry.example.org", "HTTPS (port 443)"), ("192.0.2.5:22", "TCP port")):
        assert destination in rows, (destination, sorted(rows))
        assert kind in rows[destination][2], (destination, rows[destination])
    # a name carries its addresses; the addresses without a name are under one row
    assert item_of(panel, "pypi.org").childCount() == 2 and item_of(panel, "Addresses").childCount() == 1
    # where it comes from: a group per source
    head = groups(panel)
    assert head[0].startswith("Allowed during this run") and head[1].startswith("Released from a question")
    assert any(text.startswith("At its start: the project file") for text in head)
    assert any(text.startswith("At its start: the agent's provider") for text in head)
    assert any(text.startswith("Passed by name") for text in head)
    # how long it holds: this run, always for a name released always, and what a start option holds for
    assert rows["9.9.9.9"][4] == "until it ends"
    assert rows["pypi.org"][4] == "this run and every start of the project"
    assert rows["registry.example.org"][4] == "every start of the project"
    assert rows["192.0.2.5:22"][4] == "this start"
    assert count(panel) >= 14


def test_the_window_is_the_allowed_now_list_not_a_copy_of_it():
    from sandbox_ai_app import approvals_sections as sections
    assert issubclass(AW.AllowancesPanel, sections.AllowedSection)
    assert "allowed_rows" not in vars(AW.AllowancesPanel) and "populate" not in vars(AW.AllowancesPanel), \
        "the rows and the tree are the section's own"


def test_several_rows_are_selected_with_ctrl_and_shift(opened):
    window, _sai = opened()
    tree = window.panel.tree
    assert tree.selectionMode() == QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection
    select(window.panel, "9.9.9.9", "192.0.2.4:22")
    assert sorted(r["destination"] for r in window.panel.selected()) == ["192.0.2.4:22", "9.9.9.9"]


# -- revoke --

def test_revoke_of_a_selection_asks_inside_the_window_then_runs_one_net_revoke_on_this_machine(opened, wait):
    window, sai = opened()
    select(window.panel, "9.9.9.9", "192.0.2.4:22")
    assert window.panel.revoke.isEnabled()
    window.panel.revoke.click()
    assert sai.commands("net") == [], "nothing runs before the question inside the window is answered"
    assert widgets.SHOWN == [], "no message box: the window asks itself"
    strip = window.panel.strip
    assert "9.9.9.9" in strip.text() and "192.0.2.4:22" in strip.text()
    confirm(window, wait)
    assert wait(lambda: sai.commands("net"), 20)
    assert sai.commands("net") == [["net", "revoke", RUN, "--allow-tcp", "192.0.2.4:22", "--dns"]] or \
        sai.commands("net") == [["net", "revoke", RUN, "--dns", "--allow-tcp", "192.0.2.4:22"]]
    assert not strip.isVisibleTo(window), "the question is closed after the answer"
    settled(window, wait)
    assert "Revoked" in window.panel.message.text() and window.panel.problem.isHidden()
    assert "9.9.9.9" not in [row[0] for row in entries(window.panel)], "the list was read again"
    assert [h for h, _ in sai.asked if h != "local"] == []


def test_declining_the_question_inside_the_window_runs_nothing(opened, wait):
    window, sai = opened()
    select(window.panel, "9.9.9.9")
    window.panel.revoke.click()
    window.panel.strip.cancel_button.click()
    assert not window.panel.strip.isVisibleTo(window) and sai.commands("net") == []


def test_revoke_in_the_right_click_menu_is_the_same_command(opened, wait):
    window, sai = opened()
    select(window.panel, "9.9.9.9")
    texts = [a.text() for a in widgets.menu_of(window.panel.tree).actions() if a.text()]
    for button in (window.panel.revoke, window.panel.keep, window.panel.untaint, window.panel.copy,
                   window.panel.remove_next, window.panel.revoke_all, window.panel.typed, window.test_actions_button):
        assert widgets.button_text(button) in texts, (widgets.button_text(button), texts)
    next(a for a in widgets.menu_of(window.panel.tree).actions() if a.text() == "Revoke…").trigger()
    confirm(window, wait)
    assert wait(lambda: sai.commands("net"), 20)
    assert sai.commands("net") == [["net", "revoke", RUN, "--dns"]]


def test_revoke_of_a_run_on_another_host_is_sent_there_and_read_there(opened, wait):
    sai = FakeSai()
    window, sai = opened(sai, host="ct1", run="web-1")
    assert window.windowTitle() == "Network allowances of web-1 on ct1"
    assert ("ct1", ["net", "show", "web-1", "--json"]) in sai.asked
    select(window.panel, "pypi.org", "9.9.9.9")
    window.panel.revoke.click()
    assert "On ct1:" in window.panel.strip.text()
    confirm(window, wait)
    assert wait(lambda: sai.commands("net", "ct1"), 20)
    assert sai.commands("net", "ct1") == [["net", "revoke", "web-1", "--allow-host", "pypi.org", "--dns"]]
    settled(window, wait)
    assert sai.commands("net", "local") == [] and not [a for h, a in sai.asked if h == "local"], \
        "nothing was asked of this machine"


def test_a_released_domain_is_revoked_as_its_domain(opened, wait):
    shown = json.loads(json.dumps(SHOWN))
    shown["from_questions"] = {"*.example.org": {"question": "1-2-9", "scope": "run", "domain": "example.org"}}
    window, sai = opened(FakeSai(shown))
    select(window.panel, "*.example.org")
    window.panel.revoke.click()
    confirm(window, wait)
    assert wait(lambda: sai.commands("net"), 20)
    assert sai.commands("net") == [["net", "revoke", RUN, "--allow-domain", "example.org"]]


def test_a_variable_goes_back_with_secrets_revoke(opened, wait):
    window, sai = opened()
    select(window.panel, "TOKEN_VAR")
    window.panel.revoke.click()
    assert "new shells only" in window.panel.strip.text()
    confirm(window, wait)
    assert wait(lambda: sai.commands("secrets"), 20)
    assert sai.commands("secrets") == [["secrets", "revoke", RUN, "TOKEN_VAR"]] and sai.commands("net") == []


def test_revoke_everything_allowed_during_the_run_asks_inside_the_window_and_takes_back_all_of_it(opened, wait):
    window, sai = opened()
    panel = window.panel
    assert panel.revoke_all.isEnabled() and "Revoke everything allowed during this run" in panel.revoke_all.text()
    panel.revoke_all.click()
    assert sai.commands("net") == [] and widgets.SHOWN == []
    text = panel.strip.text()
    for what in ("pypi.org", "203.0.113.9", "192.0.2.4:22", "198.51.100.0/24", "9.9.9.9", "127.0.0.1:3000",
                 "*.example.org", "https://git.example.org", "EXAMPLE_KEY", "TOKEN_VAR"):
        assert what in text, what
    for what in ("registry.example.org", "192.0.2.5:22", "192.0.2.77:8443", "*.start.example", "opencode.ai"):
        assert what not in text, f"{what} is not the run's to take back"
    confirm(window, wait)
    assert wait(lambda: sai.commands("secrets"), 20)
    net = sai.commands("net")
    assert len(net) == 1 and net[0][:3] == ["net", "revoke", RUN]
    options = net[0][3:]
    assert "--allow-host" in options and "pypi.org" in options and "--dns" in options and "--allow-tcp" in options
    assert "--allow-host-port" in options and "3000" in options and "--api-key" in options
    assert "--git-token-secret" in options and "https://git.example.org=REVOKE" in options
    assert "--allow" in options and "203.0.113.9" in options and "198.51.100.0/24" in options
    assert sai.commands("secrets") == [["secrets", "revoke", RUN, "TOKEN_VAR"]]
    settled(window, wait)
    assert window.panel.message.text().startswith("Revoked")
    left = [row[0] for row in entries(panel)]
    assert "pypi.org" not in left and "9.9.9.9" not in left and "registry.example.org" in left


def test_revoke_everything_is_off_when_there_is_nothing_of_the_run_to_take_back(opened):
    window, _sai = opened(FakeSai({"started": SHOWN["started"], "https": [], "tcp": []}))
    assert not window.panel.revoke_all.isEnabled()
    assert "nothing" in window.panel.revoke_all.toolTip().lower()


# -- what cannot be revoked --

def test_what_the_start_opened_cannot_be_revoked_and_the_tooltip_says_why_and_what_is_possible(opened):
    window, sai = opened()
    panel = window.panel
    select(panel, "192.0.2.5:22")  # the start's own option
    assert not panel.revoke.isEnabled()
    tip = panel.revoke.toolTip()
    assert "opened by its start" in tip and "start's own options" in tip
    assert "Remove at the next start…" in tip
    assert panel.remove_next.isEnabled()
    panel.revoke.click()
    assert sai.commands("net") == [] and not panel.strip.isVisibleTo(window)
    select(panel, "192.0.2.77:8443")  # passed by name
    assert not panel.revoke.isEnabled() and "revoke its name" in panel.revoke.toolTip()
    select(panel, "*.start.example")  # a wildcard of the start
    assert not panel.revoke.isEnabled() and "its start" in panel.revoke.toolTip()
    panel.tree.clearSelection()
    assert not panel.revoke.isEnabled() and "Choose what to revoke first" in panel.revoke.toolTip()
    assert not panel.remove_next.isEnabled()


def test_a_mixed_selection_revokes_what_can_be_revoked_and_says_what_stays(opened, wait):
    window, sai = opened()
    panel = window.panel
    select(panel, "9.9.9.9", "192.0.2.5:22")
    assert panel.revoke.isEnabled() and "1 of 2" in panel.revoke.toolTip()
    panel.revoke.click()
    assert "9.9.9.9" in panel.strip.text() and "192.0.2.5:22" not in panel.strip.text()
    assert "stays" in panel.strip.text() and "Remove at the next start" in panel.strip.text()
    confirm(window, wait)
    assert wait(lambda: sai.commands("net"), 20)
    assert sai.commands("net") == [["net", "revoke", RUN, "--dns"]]


def test_remove_at_the_next_start_says_where_it_comes_from_and_what_to_do(opened):
    seen = []
    window, _sai = opened(board=lambda: seen.append("board"))
    panel = window.panel
    select(panel, "registry.example.org")  # from the project file
    panel.remove_next.click()
    text = panel.strip.text()
    assert "project file" in text and "Show on the Board" in text and "next start" in text
    assert panel.strip.accept_button.isHidden() or not panel.strip.accept_button.isVisibleTo(window)
    panel.strip.extra_button.click()
    assert seen == ["board"]
    select(panel, "192.0.2.5:22")  # the start's options
    panel.remove_next.click()
    assert "Start it again without it" in panel.strip.text()
    assert panel.strip.extra_button.isHidden(), "the Board is for the project file's"
    select(panel, "opencode.ai")  # the provider's
    panel.remove_next.click()
    assert "provider" in panel.strip.text()


# -- Remove at the next start…: it removes it, where that is possible and safe --

def project_file(tmp_path, options=None, name="proj"):
    """A project folder with a trusted .sandbox-ai.json (written and trusted by the app's own write_project), and a
    FakeSai whose started row of the project file names it. -> (folder, sai)."""
    folder = tmp_path / name
    folder.mkdir()
    real = backend.SandboxAI()
    document = {"version": 1, "agent": "claude", "workspaces": [str(folder)],
                "options": options or ["--allow-host", "registry.example.org", "-A", "keep.example", "--allow-pypi",
                                       "--cpus", "2"]}
    real.write_project(folder, document)
    shown = json.loads(json.dumps(SHOWN))
    for entry in shown["started"]:
        if entry["source"] == "project":
            entry["detail"] = str(folder / ".sandbox-ai.json")
    sai = FakeSai(shown)
    sai.real = real
    return folder, sai, document


def written(folder):
    return json.loads((folder / ".sandbox-ai.json").read_text())


def test_remove_from_the_project_file_shows_the_change_and_asks_before_writing(opened, wait, tmp_path):
    folder, sai, before = project_file(tmp_path)
    window, sai = opened(sai, board=lambda: None)
    select(window.panel, "registry.example.org")
    window.panel.remove_next.click()
    text = asked(window, wait)
    assert str(folder / ".sandbox-ai.json") in text
    assert "--allow-host registry.example.org" in text, "the option that is taken out"
    assert "until it ends" in text, "the running run keeps it: said"
    assert '-    "--allow-host",' in text or '"--allow-host"' in text, "the change, as a diff"
    assert widgets.SHOWN == [] and sai.writes == [], "nothing is written before the answer"
    assert written(folder) == before
    window.panel.strip.cancel_button.click()
    assert sai.writes == [] and written(folder) == before


def test_remove_from_the_project_file_writes_exactly_that_change_through_the_boards_path(opened, wait, tmp_path):
    folder, sai, before = project_file(tmp_path)
    old_bytes = (folder / ".sandbox-ai.json").read_bytes()
    window, sai = opened(sai, board=lambda: None)
    select(window.panel, "registry.example.org")
    window.panel.remove_next.click()
    asked(window, wait)
    assert window.panel.strip.accept_button.isVisibleTo(window)
    confirm(window, wait)
    assert wait(lambda: sai.writes, 20)
    after = {**before, "options": ["-A", "keep.example", "--allow-pypi", "--cpus", "2"]}
    assert sai.writes == [(str(folder), after)], "write_project, the Board's Apply: exactly the one option gone"
    assert wait(lambda: "Removed" in window.panel.message.text() or window.panel.strip.isVisibleTo(window), 20)
    assert written(folder) == after
    # the Board's checks: trusted again as written, the version replaced is kept as a copy
    review = sai.real.review_project(folder)
    assert review.trusted and not review.changed
    digest = __import__("hashlib").sha256(old_bytes).hexdigest()
    assert backend.trusted_copy(digest) == old_bytes, "the version trusted before is kept: the next change is shown against it"
    # the run keeps it until it ends, and that is said (Revoke cannot take back what its start opened)
    assert wait(lambda: window.panel.strip.isVisibleTo(window), 20)
    assert "until it ends" in window.panel.strip.text() and "registry.example.org" in window.panel.strip.text()


def test_remove_takes_one_value_out_of_a_list_and_a_short_form_and_leaves_the_rest(opened, wait, tmp_path):
    folder, sai, before = project_file(tmp_path, ["--allow-host", "a.example,registry.example.org", "--gui"])
    window, sai = opened(sai)
    select(window.panel, "registry.example.org")
    window.panel.remove_next.click()
    asked(window, wait)
    confirm(window, wait)
    assert wait(lambda: sai.writes, 20)
    assert sai.writes[0][1]["options"] == ["--allow-host", "a.example", "--gui"]


def test_a_project_file_changed_since_it_was_trusted_is_not_written_from_the_strip(opened, wait, tmp_path):
    folder, sai, before = project_file(tmp_path)
    changed = {**before, "options": [*before["options"], "--allow-host", "planted.example"]}
    (folder / ".sandbox-ai.json").write_text(json.dumps(changed))  # the agent wrote it after it was trusted
    seen = []
    window, sai = opened(sai, board=lambda: seen.append("board"))
    select(window.panel, "registry.example.org")
    window.panel.remove_next.click()
    text = asked(window, wait)
    assert "not the version you trusted" in text and "Board" in text
    assert not window.panel.strip.accept_button.isVisibleTo(window) and sai.writes == []
    assert written(folder) == changed, "nothing was trusted or written"
    window.panel.strip.extra_button.click()
    assert seen == ["board"]


def test_a_project_file_that_changed_between_the_question_and_the_answer_is_not_written(opened, wait, tmp_path):
    folder, sai, before = project_file(tmp_path)
    window, sai = opened(sai)
    select(window.panel, "registry.example.org")
    window.panel.remove_next.click()
    asked(window, wait)
    changed = {**before, "options": [*before["options"], "--allow-host", "planted.example"]}
    (folder / ".sandbox-ai.json").write_text(json.dumps(changed))
    confirm(window, wait)
    assert wait(lambda: window.panel.problem.isVisibleTo(window) or window.panel.strip.isVisibleTo(window), 20)
    assert sai.writes == [] and written(folder) == changed
    shown = window.panel.problem.text() + window.panel.strip.text()
    assert "changed meanwhile" in shown


def test_an_option_the_project_file_does_not_have_any_more_is_said_and_nothing_is_written(opened, wait, tmp_path):
    folder, sai, before = project_file(tmp_path, ["--cpus", "2"])  # (the start read an older version)
    window, sai = opened(sai)
    select(window.panel, "registry.example.org")
    window.panel.remove_next.click()
    text = asked(window, wait)
    assert "has not got it any more" in text and sai.writes == []
    assert not window.panel.strip.accept_button.isVisibleTo(window)


def test_a_project_file_of_a_run_on_another_host_is_written_and_trusted_there(opened, wait, tmp_path, monkeypatch):
    """0.2.87 (remote parity): before, the row was left with "change it there"; now that host's file is read as its
    sandbox-ai reads it, shown with the change, and written and trusted there (host_project) - never a file here."""
    from sandbox_ai_app import host_project
    folder, sai, before = project_file(tmp_path)
    shown = {"document": before, "digest": "d" * 64, "trusted": True, "trusted_digest": "d" * 64}
    there = []
    monkeypatch.setattr(host_project, "review", lambda sai_, host, directory: host_project.Review(shown))
    monkeypatch.setattr(host_project, "write", lambda sai_, host, directory, document:
                        there.append((host, directory, document)))
    window, sai = opened(sai, host="ct1", board=lambda: None)
    select(window.panel, "registry.example.org")
    window.panel.remove_next.click()
    text = asked(window, wait)
    assert "ct1" in text and "--allow-host registry.example.org" in text
    confirm(window, wait)
    assert wait(lambda: there, 20)
    assert there == [("ct1", str(folder), {**before, "options": ["-A", "keep.example", "--allow-pypi", "--cpus", "2"]})]
    assert sai.writes == [] and written(folder) == before, "this machine's file of the same path: untouched"


def test_a_project_row_without_the_files_path_is_explained_with_the_board(opened):
    seen = []
    window, _sai = opened(board=lambda: seen.append("board"))  # (an older sandbox-ai does not say which file)
    select(window.panel, "registry.example.org")
    window.panel.remove_next.click()
    assert "project file" in window.panel.strip.text() and window.panel.strip.extra_button.isVisibleTo(window)


def saved(sai, *options):
    sai.saved_options = {"session": "web", "state": "running", "options": list(options)}


def test_remove_from_a_kept_sessions_saved_options_asks_then_drops_exactly_that_option(opened, wait):
    sai = FakeSai()
    saved(sai, "--allow-tcp", "192.0.2.5:22", "--cpus", "2")
    window, sai = opened(sai, session="web")
    select(window.panel, "192.0.2.5:22")  # the start's own options
    window.panel.remove_next.click()
    text = asked(window, wait)
    assert sai.commands("session") == [["session", "options", "web", "--json"]], "its saved options are read first"
    assert "saved options of the session web" in text and "--allow-tcp 192.0.2.5:22" in text
    assert "until it ends" in text
    confirm(window, wait)
    assert wait(lambda: len(sai.commands("session")) == 2, 20)
    assert sai.commands("session")[1] == ["session", "options", "web", "--drop-option=--allow-tcp=192.0.2.5:22"] or \
        sai.commands("session")[1] == ["session", "options", "web", "--drop-option=allow-tcp=192.0.2.5:22"]
    assert wait(lambda: "Removed from the saved options of the session web" in window.panel.message.text(), 20)
    assert "until it ends" in window.panel.strip.text(), "and the running one keeps it: said"


def test_a_sessions_saved_options_are_changed_on_the_host_the_run_is_on(opened, wait):
    sai = FakeSai()
    saved(sai, "--allow-tcp", "192.0.2.5:22")
    window, sai = opened(sai, host="ct1", session="web")
    select(window.panel, "192.0.2.5:22")
    window.panel.remove_next.click()
    assert "On ct1:" in asked(window, wait)
    confirm(window, wait)
    assert wait(lambda: len(sai.commands("session", "ct1")) == 2, 20)
    assert not [1 for h, _a in sai.asked if h == "local"]


def test_an_option_typed_at_the_start_is_not_in_the_saved_options_and_says_so(opened, wait):
    sai = FakeSai()
    saved(sai, "--cpus", "2")  # the session does not have it: it was typed with this start
    window, sai = opened(sai, session="web")
    select(window.panel, "192.0.2.5:22")
    window.panel.remove_next.click()
    text = asked(window, wait)
    assert "Start it again without it" in text and not window.panel.strip.accept_button.isVisibleTo(window)
    assert len(sai.commands("session")) == 1, "only read, nothing dropped"


def test_a_run_that_is_no_kept_session_has_no_saved_options_to_change(opened, wait):
    window, sai = opened()  # (no session)
    select(window.panel, "192.0.2.5:22")
    window.panel.remove_next.click()
    assert "Start it again without it" in window.panel.strip.text() and sai.commands("session") == []


def test_a_host_without_session_options_is_told_to_update_and_the_rest_is_still_said(opened, wait):
    sai = FakeSai()
    sai.options_error = str(backend.HostTooOld("ct1", ("session", "options"), ["--drop-option"], needs="0.2.76"))
    window, sai = opened(sai, host="ct1", session="web")
    select(window.panel, "192.0.2.5:22")
    window.panel.remove_next.click()
    text = asked(window, wait)
    assert "ct1" in text and "hosts update" not in text and "Start it again without it" in text
    assert offered(window.panel.strip.label) == ("ct1", True), "the update beside the words"
    assert not window.panel.strip.accept_button.isVisibleTo(window)


def test_a_project_option_and_a_session_option_are_taken_out_in_one_question(opened, wait, tmp_path):
    folder, sai, before = project_file(tmp_path)
    saved(sai, "--allow-tcp", "192.0.2.5:22")
    window, sai = opened(sai, session="web")
    select(window.panel, "registry.example.org", "192.0.2.5:22", "opencode.ai")
    window.panel.remove_next.click()
    text = asked(window, wait)
    assert "project file" in text and "saved options of the session web" in text
    assert "provider" in text, "what cannot be taken out here keeps its explanation"
    confirm(window, wait)
    assert wait(lambda: sai.writes and len(sai.commands("session")) == 2, 20)
    assert sai.writes[0][1]["options"] == ["-A", "keep.example", "--allow-pypi", "--cpus", "2"]


def test_what_only_the_provider_the_policy_or_an_approval_opened_keeps_its_explanation(opened):
    window, sai = opened()
    select(window.panel, "opencode.ai")
    window.panel.remove_next.click()
    assert "provider" in window.panel.strip.text() and not window.panel.strip.accept_button.isVisibleTo(window)
    from sandbox_ai_app.allowances_window import start_hint
    for source, words in (("approved", "Forget"), ("policy", "administrator"), ("provider", "provider")):
        text = start_hint({"destination": "x.example", "start": True, "source": source})
        assert words in text and "cannot" not in text.split(":")[0]
    assert sai.commands("session") == [] and sai.writes == []


def test_nothing_that_opens_a_destination_comes_from_the_defaults(opened):
    """sandbox-ai defaults has no key that opens a destination (its keys: mode, canaries, decide, dns_lists ...), so
    there is nothing to remove there: a row never offers it. A key that opened one would need its own offer here."""
    from sandbox_ai_app import allowances_next
    launcher = backend.SandboxAI().launcher
    opening = [k for k in launcher.DEFAULTS_KEYS if k.startswith(("allow", "egress", "offline", "nameserver", "profile",
                                                                  "frontier", "options")) or k == "dns"]
    assert opening == [], f"defaults now has {opening}: Remove at the next start… must offer to remove it there"
    window, sai = opened()
    select(window.panel, "192.0.2.5:22")
    window.panel.remove_next.click()
    assert not [1 for _h, argv in sai.asked if argv[:1] == ["defaults"]]


def test_the_new_remove_and_keep_texts_are_translated():
    from sandbox_ai_app import i18n
    for text in ("Keep selection for later starts…", "Left out:", "Remove at the next start", "Kept in {project}: {what}",
                 "Not kept: {error}"):
        for language in ("de", "pl", "fi"):
            i18n.set_language(language)
            try:
                assert i18n.tr(text, project="p", what="w", error="e") != text.format(project="p", what="w", error="e"), \
                    (language, text)
            finally:
                i18n.set_language("en")


def test_the_old_form_of_revoke_is_still_there_for_what_is_typed(opened):
    seen = []
    window, _sai = opened(typed=lambda: seen.append("form"))
    assert window.panel.typed.isEnabled() and "type" in window.panel.typed.toolTip().lower()
    window.panel.typed.click()
    assert seen == ["form"]


# -- keep, untaint, copy --

def offered(label):
    """(host, from_here) of "Update sandbox-ai on HOST" beside LABEL (widgets.NoticeLabel), else None."""
    offer = label.__dict__.get("update_offer")
    if offer is not None and not offer.isHidden():
        return offer.target, offer.from_here
    return getattr(label, "too_old", None)


def asked(window, wait, what="a question or a note inside the window"):
    """The strip is shown (its question or its note) once the commands it waited for answered."""
    assert wait(lambda: window.panel.strip.isVisibleTo(window), 20), what
    return window.panel.strip.text()


def test_keep_keeps_only_the_selected_rows_by_their_ids_after_asking_inside_the_window(opened, wait):
    window, sai = opened()
    panel = window.panel
    assert panel.keep.text() == "Keep selection for later starts…"
    assert not panel.keep.isEnabled() and "Choose" in panel.keep.toolTip()
    select(panel, "9.9.9.9", "192.0.2.4:22", "203.0.113.9", "pypi.org")
    assert panel.keep.isEnabled()
    panel.keep.click()
    text = asked(window, wait)
    assert sai.commands("keep") == [["keep", RUN, "--json"]], "what the project file lacks is read first"
    assert "/srv/p/.sandbox-ai.json" in text and widgets.SHOWN == [], "asked inside the window"
    for shown in ("9.9.9.9", "192.0.2.4:22", "203.0.113.9", "pypi.org"):
        assert shown in text
    assert "198.51.100.0/24" not in text and "3000" not in text, "what is not selected is not offered"
    assert "once" in text, "an address an approval allowed once is kept because it was chosen: said"
    confirm(window, wait)
    assert wait(lambda: any("--yes" in argv for _h, argv in sai.asked), 20)
    saves = [argv for _h, argv in sai.asked if "--yes" in argv]
    assert len(saves) == 1 and saves[0][:4] == ["keep", RUN, "--yes", "--only"]
    assert sorted(saves[0][4:]) == sorted(["dns:9.9.9.9", "address:192.0.2.4:22", "address:203.0.113.9:443",
                                           "host:pypi.org"]), "exactly the ids of the selected rows"
    assert ("local", ["net", "show", RUN, "--keep"]) not in sai.asked, "no longer the whole run"
    assert wait(lambda: "Kept" in panel.message.text(), 20)
    assert "/srv/p/.sandbox-ai.json" in panel.message.text()


def test_a_selected_row_without_an_item_of_keep_is_left_out_and_says_why(opened, wait):
    window, sai = opened()
    panel = window.panel
    select(panel, "9.9.9.9", "TOKEN_VAR", "https://git.example.org", "192.0.2.77:8443", "192.0.2.5:22")
    tip = panel.keep.toolTip()
    assert panel.keep.isEnabled() and tip
    panel.keep.click()
    text = asked(window, wait)
    assert "9.9.9.9" in text and "Left out" in text
    assert "secrets never go into a project file" in text and "token never goes into a project file" in text
    assert "Passed by name" in text and "Its start opened it" in text
    confirm(window, wait)
    assert wait(lambda: any("--yes" in argv for _h, argv in sai.asked), 20)
    assert [argv[4:] for _h, argv in sai.asked if "--yes" in argv] == [["dns:9.9.9.9"]]


def test_a_selection_that_can_never_be_kept_is_greyed_out_with_why(opened):
    window, sai = opened()
    panel = window.panel
    for destination, words in (("TOKEN_VAR", "secrets never go into a project file"),
                               ("https://git.example.org", "token never goes into a project file"),
                               ("192.0.2.77:8443", "Passed by name"), ("192.0.2.5:22", "Its start opened it")):
        select(panel, destination)
        assert not panel.keep.isEnabled() and words in panel.keep.toolTip(), (destination, panel.keep.toolTip())
        panel.keep.click()
        assert sai.commands("keep") == [] and not panel.strip.isVisibleTo(window)


def test_a_row_the_project_file_has_already_is_left_out_with_why_and_nothing_is_saved_when_none_is_left(opened, wait):
    window, sai = opened()
    sai.keep_listing["items"] = [i for i in sai.keep_listing["items"] if i["kind"] != "network"]
    select(window.panel, "198.51.100.0/24")
    window.panel.keep.click()
    text = asked(window, wait)
    assert "Nothing of what you chose can be kept" in text and "has it already" in text
    assert not window.panel.strip.accept_button.isVisibleTo(window), "a note, nothing to confirm"
    assert not [1 for _h, argv in sai.asked if "--yes" in argv]


def test_an_item_keep_never_saves_is_left_out_with_its_own_reason(opened, wait):
    window, sai = opened()
    for item in sai.keep_listing["items"]:
        if item["kind"] == "dns":
            item.update(offered=False, ticked=False, why="the security mode high refuses it at a start")
    select(window.panel, "9.9.9.9", "192.0.2.4:22")
    window.panel.keep.click()
    text = asked(window, wait)
    assert "the security mode high refuses it at a start" in text and "192.0.2.4:22" in text
    confirm(window, wait)
    assert wait(lambda: any("--yes" in argv for _h, argv in sai.asked), 20)
    assert [argv[4:] for _h, argv in sai.asked if "--yes" in argv] == [["address:192.0.2.4:22"]]


def test_keep_says_why_when_the_project_file_cannot_be_written(opened, wait):
    window, sai = opened()
    sai.keep_listing.update(can_save=False, why="the administrator's policy approves at most for the run")
    select(window.panel, "9.9.9.9")
    window.panel.keep.click()
    text = asked(window, wait)
    assert "approves at most for the run" in text and not window.panel.strip.accept_button.isVisibleTo(window)
    assert not [1 for _h, argv in sai.asked if "--yes" in argv]


def test_keep_of_a_selection_of_a_run_on_another_host_is_read_and_saved_there(opened, wait):
    window, sai = opened(host="ct1")
    select(window.panel, "9.9.9.9")
    window.panel.keep.click()
    assert "On ct1:" in asked(window, wait)
    confirm(window, wait)
    assert wait(lambda: any("--yes" in argv for _h, argv in sai.asked), 20)
    assert ("ct1", ["keep", RUN, "--json"]) in sai.asked and ("ct1", ["keep", RUN, "--yes", "--only", "dns:9.9.9.9"]) \
        in sai.asked
    assert not [1 for h, _a in sai.asked if h == "local"], "nothing was asked of this machine"


def test_a_host_too_old_for_keep_only_is_told_to_update(opened, wait):
    old = backend.HostTooOld("ct1", ("keep",), ["--only"], needs="0.2.76")
    sai = FakeSai()
    sai.keep_error = str(old)
    window, sai = opened(sai, host="ct1")
    select(window.panel, "9.9.9.9")
    window.panel.keep.click()
    assert wait(lambda: window.panel.problem.isVisibleTo(window), 20)
    text = window.panel.problem.text()
    assert "ct1" in text and "hosts update" not in text
    assert offered(window.panel.problem) == ("ct1", True), "the update beside the words"
    assert not window.panel.strip.isVisibleTo(window) and not [1 for _h, a in sai.asked if "--yes" in a]


def test_the_backend_asks_the_host_whether_it_knows_keep_only(monkeypatch):
    """backend.keep_selection and keep_save: a host whose `keep --help` lacks --only is told to update it, before
    anything is asked or saved there; this machine's sandbox-ai is the app's own."""
    seen = []

    def run(argv, **kwargs):
        seen.append(argv[argv.index("--") + 1:] if "--" in argv else argv)
        help_text = "usage: sandbox-ai keep [-h] [--json] [-y]" if "--help" in seen[-1] else ""
        import subprocess
        return subprocess.CompletedProcess(argv, 0, help_text, "")
    sai = backend.SandboxAI(runner=run)
    monkeypatch.setattr(sai, "host_statuses", lambda cached=True: {})
    with pytest.raises(backend.HostTooOld):
        sai.require_options("ct1", ("keep",), ["--only"])
    with pytest.raises(ValueError, match="too old|does not know"):
        sai.keep_selection("ct1", "web-1")
    with pytest.raises(ValueError, match="too old|does not know"):
        sai.keep_save("ct1", "web-1", ["host:pypi.org"])


def test_a_keep_that_failed_or_saved_less_is_shown(opened, wait):
    window, sai = opened()
    sai.save_error = "the administrator's policy approves at most once"
    select(window.panel, "9.9.9.9")
    window.panel.keep.click()
    asked(window, wait)
    confirm(window, wait)
    assert wait(lambda: window.panel.problem.isVisibleTo(window), 20)
    assert "Not kept" in window.panel.problem.text() and "approves at most once" in window.panel.problem.text()
    sai.save_error, sai.saved = None, []
    select(window.panel, "9.9.9.9")
    window.panel.keep.click()
    asked(window, wait)
    confirm(window, wait)
    assert wait(lambda: "not saved" in window.panel.problem.text() and "9.9.9.9" in window.panel.problem.text(), 20)


def test_keep_everything_is_the_whole_run_as_before(opened, wait):
    window, sai = opened()
    panel = window.panel
    assert panel.keep_all.isEnabled() and panel.keep_all.text() == "Keep everything for later starts…"
    panel.keep_all.click()
    assert sai.commands("net") == [] and "project" in panel.strip.text()
    confirm(window, wait)
    assert wait(lambda: ("local", ["net", "show", RUN, "--keep-all"]) in sai.asked, 20)
    settled(window, wait)
    assert "kept in project" in panel.message.text()
    assert not [1 for _h, argv in sai.asked if argv[0] == "keep"], "keep everything does not read the selection"


def test_keep_everything_of_a_run_on_another_host_is_kept_there(opened, wait):
    window, sai = opened(host="ct1")
    window.panel.keep_all.click()
    assert "On ct1:" in window.panel.strip.text()
    confirm(window, wait)
    assert wait(lambda: ("ct1", ["net", "show", RUN, "--keep-all"]) in sai.asked, 20)
    assert not [1 for h, a in sai.asked if h == "local"]


def test_a_keep_everything_that_failed_is_shown_with_the_commands_message(opened, wait):
    window, sai = opened()
    sai.net_keep = lambda host, run, every=False: (1, "", "the administrator's policy approves at most once")
    window.panel.keep_all.click()
    confirm(window, wait)
    assert wait(lambda: window.panel.problem.isVisibleTo(window), 20)
    assert "Not done" in window.panel.problem.text() and "approves at most once" in window.panel.problem.text()


def test_untaint_is_offered_for_a_tainted_run_only(opened, wait):
    window, sai = opened()
    assert not window.panel.untaint.isEnabled() and "not tainted" in window.panel.untaint.toolTip()
    shown = json.loads(json.dumps(SHOWN))
    shown["taint"] = {"tainted": True, "since": "2026-12-10T09:00:00Z", "source": {"what": "web fetch"}}
    window, sai = opened(FakeSai(shown))
    assert window.panel.untaint.isEnabled()
    window.panel.untaint.click()
    assert sai.commands("net") == [] and "taint" in window.panel.strip.text()
    confirm(window, wait)
    assert wait(lambda: sai.commands("net"), 20)
    assert sai.commands("net") == [["net", "untaint", RUN]]


def test_copy_as_text_copies_net_show_of_the_run(opened, wait, qapp):
    window, sai = opened()
    sai.show_answer = (0, "web-1: everything it may reach\n", "")
    window.panel.copy.click()
    assert wait(lambda: qapp.clipboard().text().startswith("web-1: everything"), 20)
    assert ("local", ["net", "show", RUN]) in sai.asked


# -- honest answers --

def test_a_revoke_the_sandbox_refused_is_shown_with_its_message_and_nothing_is_said_revoked(opened, wait):
    window, sai = opened()
    sai.revoke_answer = (1, "", "sandbox-ai net: the sandbox did not answer (timed out); see sandbox-ai net show")
    select(window.panel, "9.9.9.9")
    window.panel.revoke.click()
    confirm(window, wait)
    assert wait(lambda: window.panel.problem.isVisibleTo(window), 20)
    text = window.panel.problem.text()
    assert text.startswith("Not revoked") and "did not answer" in text
    settled(window, wait)
    assert "Revoked" not in window.panel.message.text()
    assert "9.9.9.9" in [row[0] for row in entries(window.panel)], "still listed: still allowed"


def test_a_revoke_that_exited_clean_but_left_the_rule_in_place_is_shown_as_not_applied(opened, wait):
    window, sai = opened()
    sai.forget = False  # the command said yes; the next net show still lists it
    select(window.panel, "9.9.9.9", "192.0.2.4:22")
    window.panel.revoke.click()
    confirm(window, wait)
    assert wait(lambda: sai.commands("net"), 20)
    assert wait(lambda: window.panel.problem.isVisibleTo(window), 20)
    text = window.panel.problem.text()
    assert text.startswith("Not applied") and "9.9.9.9" in text and "192.0.2.4:22" in text
    assert "Revoked" not in window.panel.message.text()


def test_a_revoke_of_a_run_on_another_host_that_failed_is_shown_too(opened, wait):
    window, sai = opened(host="ct1")
    sai.revoke_answer = (255, "", "ssh: connect to host ct1 port 22: Connection refused")
    select(window.panel, "9.9.9.9")
    window.panel.revoke.click()
    confirm(window, wait)
    assert wait(lambda: window.panel.problem.isVisibleTo(window), 20)
    assert "Connection refused" in window.panel.problem.text()


def test_a_list_that_cannot_be_read_says_so(opened, wait):
    window, sai = opened()
    sai.show_answer = (1, "", "sandbox-ai net: the sandbox did not answer")
    window.panel.refresh()
    assert wait(lambda: "Cannot read it" in window.panel.summary.text(), 20)
    assert "did not answer" in window.panel.summary.text()
    assert not window.ended, "a sandbox that is slow has not ended"


# -- the run ends --

def test_when_the_run_ends_the_window_says_so_and_its_actions_are_off(opened, wait):
    state = {"alive": True}
    window, sai = opened(alive=lambda: state["alive"])
    assert window.notice.isHidden() and window.panel.revoke_all.isEnabled()
    select(window.panel, "9.9.9.9")
    assert window.panel.revoke.isEnabled()
    state["alive"] = False
    window.tick()
    assert window.ended and window.notice.isVisibleTo(window)
    assert "ended" in window.notice.text() and "web-1" in window.notice.text()
    panel = window.panel
    for button in (panel.revoke, panel.revoke_all, panel.keep, panel.keep_all, panel.untaint, panel.remove_next,
                   panel.copy, panel.typed):
        assert not button.isEnabled(), button.text()
        assert "ended" in button.toolTip(), button.text()
    assert panel.tree.topLevelItemCount() > 0, "what it had is still listed"
    before = len(sai.asked)
    panel.revoke.click()
    panel.revoke_selected()  # (a greyed button does nothing; the method checks as well)
    assert len(sai.asked) == before and not panel.strip.isVisibleTo(window)


def test_a_read_that_says_the_run_does_not_run_any_more_ends_the_window(opened, wait):
    window, sai = opened()
    sai.show_answer = (1, "", "sandbox-ai net: " + NOT_RUNNING)
    window.panel.refresh()
    assert wait(lambda: window.ended, 20)
    assert "ended" in window.notice.text()


def test_a_question_open_when_the_run_ends_is_closed(opened, wait):
    state = {"alive": True}
    window, sai = opened(alive=lambda: state["alive"])
    select(window.panel, "9.9.9.9")
    window.panel.revoke.click()
    assert window.panel.strip.isVisibleTo(window)
    state["alive"] = False
    window.tick()
    assert not window.panel.strip.isVisibleTo(window) and sai.commands("net") == []


# -- following the run --

def test_the_list_follows_the_run_while_the_window_is_open(opened, wait):
    window, sai = opened()
    assert window.timer.isActive()
    sai.shown["dns"] = ["9.9.9.9", "149.112.112.112"]
    window.tick()
    assert wait(lambda: "149.112.112.112" in [row[0] for row in entries(window.panel)], 20)


def test_a_list_that_did_not_change_is_not_built_again(opened, wait):
    window, sai = opened()
    tree = window.panel.tree
    item = item_of(window.panel, "9.9.9.9")
    window.tick()
    assert wait(lambda: window.panel.reading is None, 20)
    assert item_of(window.panel, "9.9.9.9") is item, "the same items: nothing flickers"
    assert tree.topLevelItemCount() > 0


# -- where it opens --

def running(window, name="web", run=RUN):
    instance = backend.Instance("session", f"local:{name}", name, run=run, state="running", agent="claude",
                                session=name)
    window.sandboxes.instances[instance.key] = instance
    window.sandboxes.show_instances()
    return instance


from test_projects import env, project, window  # noqa: E402,F401 - shared fixtures


def test_remove_has_network_allowances_first_and_network_revoke_opens_the_same_window(window, monkeypatch, wait):  # noqa: F811
    sai = FakeSai()
    monkeypatch.setattr(window.sandboxes.sai, "call", sai.call)
    monkeypatch.setattr(window.sandboxes.sai, "host_run", sai.host_run)
    instance = running(window)
    page = window.sandboxes
    page.table.selectRow(0)
    page.update_buttons()
    button = page.run_named["allowances"]
    assert button.isEnabled() and button.label == "Network allowances…"
    groups_ = [e for e in page.run_menu_entries() if isinstance(e, widgets.MenuGroup)]
    remove = next(g for g in groups_ if g.title == "Remove…")
    assert [widgets.button_text(b) for b in remove.entries][:2] == ["Network allowances…", "Remove MCP server…"]
    assert page.run_named["revoke"].isEnabled()
    page.run_named["revoke"].click()  # Network › Revoke…
    opened_window = AW.WINDOWS[("local", RUN)]
    assert wait(lambda: opened_window.panel.rows_run, 20)
    assert opened_window.windowTitle() == "Network allowances of web"
    page.run_named["allowances"].click()  # the same window raised, not a second one
    assert AW.WINDOWS == {("local", RUN): opened_window}
    opened_window.close()
    del instance


def test_a_terminal_tabs_while_it_runs_menu_opens_it_from_remove(window, monkeypatch, wait):  # noqa: F811
    sai = FakeSai()
    monkeypatch.setattr(window.sandboxes.sai, "call", sai.call)
    instance = running(window)
    menu = window.run_menu_for(window, instance)
    sub = {a.text(): a.menu() for a in menu.actions() if a.menu() is not None}
    remove = [a.text() for a in sub["Remove…"].actions()]
    assert remove[0] == "Network allowances…" and remove[1] == "Remove MCP server…"
    network = next(a for a in menu.actions() if a.text() == "Revoke…")
    assert network.isEnabled()
    next(a for a in sub["Remove…"].actions() if a.text() == "Network allowances…").trigger()
    assert wait(lambda: ("local", RUN) in AW.WINDOWS, 20)
    opened_window = AW.WINDOWS[("local", RUN)]
    assert wait(lambda: opened_window.panel.rows_run, 20)
    assert entries(opened_window.panel), "it lists what the run may reach"
    opened_window.close()


def test_it_says_why_and_offers_the_resume_for_a_paused_start(window):  # noqa: F811
    instance = running(window)
    instance.state = "paused"
    page = window.sandboxes
    page.show_instances()
    page.table.selectRow(0)
    page.update_buttons()
    button = page.run_named["allowances"]
    # (round 3, A4: a paused start's button says why, is marked and resumes it on a click - no greyed button)
    assert button.property("fix") == "true" and "paused" in button.toolTip()


def test_the_window_is_a_dialog_of_the_app_not_modal(opened):
    window, _sai = opened()
    assert isinstance(window, QtWidgets.QDialog) and window.windowModality() == Qt.WindowModality.NonModal


def test_the_new_texts_are_translated():
    from sandbox_ai_app import i18n
    for text in ("Network allowances of {run}", "Network allowances…", "Revoke everything allowed during this run…",
                 "Remove at the next start…", "Not applied: still allowed: {what}",
                 "Revoke by typing…", "It ended: nothing can be changed any more."):
        for language in ("de", "pl", "fi"):
            i18n.set_language(language)
            try:
                assert i18n.tr(text, run="x", what="y") != text.format(run="x", what="y"), (language, text)
            finally:
                i18n.set_language("en")


def test_escape_answers_the_question_no_and_leaves_the_window_open(opened, qapp):
    """Esc with a question inside the window (Revoke everything…) is its Cancel; the window (QDialog: Esc closes it) stays."""
    from PySide6.QtTest import QTest
    window, sai = opened()
    window.panel.revoke_all.click()
    strip = window.panel.strip
    assert strip.isVisibleTo(window) and strip.cancel_button.hasFocus()
    QTest.keyClick(strip.cancel_button, Qt.Key.Key_Escape)
    assert not strip.isVisibleTo(window) and window.isVisible() and sai.commands("net") == []
    QTest.keyClick(window.panel.tree, Qt.Key.Key_Escape)  # (no question: the window's own Esc closes it)
    assert not window.isVisible()


def test_a_closed_window_keeps_no_widget_of_its_own_alive(qapp, wait):
    """Leaks of 0.2.84: the list's Allow everything… and Resume writes… (AllowedSection's own) were made in the window
    too but never put in it (its bar has its own buttons) - parentless, they lived on, and the click callbacks they
    hold kept the panel, its window and everything read into it. Every widget of the panel is in its window now, and
    a closed window goes."""
    import gc
    import weakref
    from PySide6.QtCore import QEvent
    window = AW.AllowancesWindow(None, FakeSai(), "local", RUN)
    window.show()
    assert wait(lambda: window.panel.reading is None and window.panel.rows_run, 20), "the list was not read"
    loose = sorted(name for name, value in vars(window.panel).items()
                   if isinstance(value, QtWidgets.QWidget) and value is not window.panel
                   and not window.isAncestorOf(value))
    assert not loose, f"widgets of the panel outside its window: {loose}"
    gone = weakref.ref(window.panel)
    window.timer.stop()
    window.close()
    window.deleteLater()
    AW.WINDOWS.clear()
    del window
    for _ in range(3):
        qapp.processEvents()
        QtWidgets.QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()
    assert gone() is None, "the closed window's panel stayed"


def test_what_a_resume_released_again_says_to_untick_it_at_the_next_release_again():
    """r5 M2: a target released again at the resume (net show's source "again") was sent to the start's options,
    where it is not: it is in what the last run released - unticked at the next Release again, or Resume without
    them. Its source is named in every language."""
    from sandbox_ai_app.allowances_window import start_hint, why_not_revoked
    from sandbox_ai_app.approvals_sections import REACH_SOURCES
    row = {"destination": "93.184.216.34:8443", "start": True, "source": "again"}
    assert "Release again" in start_hint(row) and "Show on the Board" not in start_hint(row)
    assert "Release again" in why_not_revoked(row)
    assert "resume" in REACH_SOURCES["again"]
