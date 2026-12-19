"""The Pentest profile tab of Security test allowances…: the chooser (the built-in profiles and your own), what applying one
changes shown before (the diff, no tick, "everything" one click), Apply (with the scope, rate and window of the fields),
Change scope, rate and window, Take the profile off, Also keep it for later starts, Save as…, Export…, Import… (a file of this
machine, sent over standard input), Delete, what the administrator's policy holds back said, the decisions per host (the run's
own and the profile's) with a way to take one back, and an older host's words. What it sends is `sandbox-ai approvals profile`
and `approvals profiles` on the run's host: a stand-in answers as the command does."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import Qt  # noqa: E402

from sandbox_ai_app import test_actions_profiles as TP, test_actions_window as TW, widgets  # noqa: E402

RUN = "web-1"
SHOWN = {"run": RUN, "https": [{"address": "192.0.2.10", "names": ["app.example.org"]}], "tcp": [], "dns": [],
         "host_ports": [], "started": [], "git": [], "api_keys": []}


def profile(name, decide, scope=(), rate=None, window=None):
    return {"format": "sandbox-ai pentest profile", "version": 1, "name": name, "decide": dict(decide), "scope": list(scope),
            "rate": rate, "window": window}


STANDARD = profile("Web app standard", {"sqli": "allow+except=destructive-sql", "xss": "allow", "destructive-sql": "block"})
EVERYTHING = profile("Pentest: everything", {"sqli": "allow", "destructive-sql": "allow", "exfil": "allow"})
MINE = profile("Shop test", {"xss": "report"}, scope=["shop.example.org"], rate=3)
PROFILES = [{"id": "web-app-standard", "name": "Web app standard", "description": "A web application test.", "builtin": True,
             "profile": STANDARD},
            {"id": "pentest-everything", "name": "Pentest: everything", "description": "Everything allowed.", "builtin": True,
             "profile": EVERYTHING},
            {"id": "shop-test", "name": "Shop test", "description": "", "builtin": False, "profile": MINE}]


class FakeSai:
    """host_run as the sandbox-ai of a host answers it: kinds, net show, profile, profiles."""

    def __init__(self, held=None, old=False, applied=None, decide=None, down=0, scope=("192.0.2.10",)):
        self.asked, self.inputs, self.held, self.old = [], [], held or {}, old
        self.scope = list(scope)  # (what `approvals all RUN on` derives: the run's scope, else its targets; none: refused)
        self.down = down  # the first DOWN listings of the profiles find the host not answering (ssh's 255)
        self.applied, self.decide, self.files = applied, dict(decide or {}), {}
        self.profiles = [dict(item) for item in PROFILES]

    def host_run(self, host, *args, timeout=120, input=None, **more):
        args = list(args)
        self.asked.append((host, args))
        if input is not None:
            self.inputs.append((args, input))
        if args[:2] == ["net", "show"]:
            return 0, json.dumps(SHOWN), ""
        if args[:2] == ["approvals", "kinds"]:
            for word in [a for a in args[3:] if "=" in a]:
                key, _, value = word.partition("=")
                if value in ("default", "none"):
                    self.decide.pop(key, None)
                else:
                    self.decide[key] = value
            body = {"decide": {**{"xss": "off"}, **self.decide}, "answered": 0, "forbidden": [], "max_scope": "always"}
            if self.applied:
                body.update(profile=self.applied, profile_state="active", effective={
                    **self.decide, **{f"{kind}@{pattern}": value for kind, value in self.applied["decide"].items()
                                      for pattern in self.applied["scope"] if kind not in self.decide}})
            return 0, json.dumps(body), ""
        if args[:3] == ["approvals", "profiles", "list"]:
            if self.down:
                self.down -= 1
                return 255, "", "ssh: connect to host work-host port 22: Connection timed out"
            if self.old:
                return 2, "", "usage: sandbox-ai approvals: invalid choice: 'profiles'"
            return 0, json.dumps({"profiles": self.profiles, "problems": []}), ""
        if args[:2] == ["approvals", "profile"]:
            return self.profile_command(args[3:], args[2:3])
        if args[:2] == ["approvals", "all"]:  # (--pentest-all: on applies "everything" with "all", off takes it off)
            if "on" in args:
                if not self.scope:
                    return 1, "", ("sandbox-ai approvals: pentest-all not turned on: no scope - the run has no target of "
                                   "its own (--allow-tcp, --allow-net, --allow-domain) and no --pentest-scope; give one: "
                                   "sandbox-ai approvals all RUN on --scope PATTERNS (--scope all: every host)")
                held = "pentest-all" in self.held
                self.applied = {**EVERYTHING, "scope": list(self.scope), **({} if held else {"all": True})}
                return 0, json.dumps({"run": RUN, "all": not held, "profile": EVERYTHING["name"],
                                      **({} if held else {"scope": list(self.scope)}),
                                      **({"held": {"all": "pentest-all"}} if held else {})}), ""
            if not (self.applied or {}).get("all"):
                return 1, "", f"pentest-all is not on in {RUN}"
            self.applied = None
            return 0, json.dumps({"run": RUN, "all": False, "profile": None}), ""
        if args[:3] == ["approvals", "profiles", "export"]:
            return 0, json.dumps(next(i for i in self.profiles if i["id"] == args[3])["profile"], indent=2), ""
        if args[:3] == ["approvals", "profiles", "import"]:
            if any(item["name"] == "Imported" for item in self.profiles) and "--replace" not in args:
                return 1, "", "Imported is kept already (a file of that name)"
            self.profiles = [i for i in self.profiles if i["name"] != "Imported"] + [{
                "id": "imported", "name": "Imported", "description": "", "builtin": False, "profile": profile("Imported", {})}]
            return 0, "imported Imported (kept as your own profile)", ""
        if args[:3] == ["approvals", "profiles", "save"]:
            self.profiles.append({"id": args[3].lower().replace(" ", "-"), "name": args[3], "description": "", "builtin": False,
                                  "profile": profile(args[3], {"xss": "report"})})
            return 0, f"kept {args[3]}", ""
        if args[:3] == ["approvals", "profiles", "delete"]:
            self.profiles = [i for i in self.profiles if i["id"] != args[3]]
            return 0, "deleted", ""
        return 0, "", ""

    def profile_command(self, words, run):
        name = next((w for w in words if not w.startswith("--") and w in {i["id"] for i in self.profiles}), None)
        option = {words[i]: words[i + 1] for i in range(len(words) - 1) if words[i] in ("--scope", "--rate", "--window")}
        if "--off" in words:
            self.applied = None
            return 0, json.dumps({"profile": None, "decide": self.decide, "diff": [], "held": {}}), ""
        base = next((i["profile"] for i in self.profiles if i["id"] == name), self.applied)
        if base is None:
            return 1, "", "no pentest profile is applied to this run"
        new = {**base, "decide": {k: v for k, v in base["decide"].items() if k not in self.held}}
        if option.get("--scope"):
            new["scope"] = [] if option["--scope"] == "none" else option["--scope"].split(",")
        if option.get("--rate"):
            new["rate"] = None if option["--rate"] == "none" else float(option["--rate"])
        if option.get("--window"):
            new["window"] = None if option["--window"] == "none" else dict(zip(("from", "until"), [
                part for part in option["--window"].split(",") if part]))
        diff = [{"what": "profile", "before": (self.applied or {}).get("name", "none"), "after": new["name"]},
                {"what": "sqli", "before": "off", "after": new["decide"].get("sqli", "off")}]
        if "--dry-run" not in words:
            self.applied = new
        return 0, json.dumps({"applied": "--dry-run" not in words, "profile": new, "decide": self.decide, "diff": diff,
                              "held": self.held}), ""

    def commands(self, *start):
        return [args for _, args in self.asked if args[:len(start)] == list(start)]


@pytest.fixture
def opened(qapp, wait, monkeypatch, tmp_path):
    windows = []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)

    def make(sai=None, **kwargs):
        sai = sai or FakeSai()
        window = TW.TestActionsWindow(None, sai, "local", RUN, **kwargs)
        windows.append(window)
        assert wait(lambda: window.reading is None and window.current is not None and sai.asked, 20)
        assert wait(lambda: window.profiles.entries or window.profiles.too_old, 20)
        return window, sai
    yield make
    for window in windows:
        window.timer.stop()
        window.deleteLater()


def real(sai):
    """The `approvals profile` commands that changed something (no --dry-run), without the two words before RUN."""
    return [args[2:] for args in sai.commands("approvals", "profile") if "--dry-run" not in args]


def settle(wait, window):
    assert wait(lambda: not window.profiles.busy and window.reading is None and not window.working, 20)


def test_the_tab_lists_the_built_in_profiles_and_your_own_and_says_what_applying_one_changes(opened, wait):
    window, sai = opened()
    panel = window.profiles
    assert window.tabs.tabText(0) == "Pentest profile" and window.tabs.tabText(1) == "Test actions"
    assert [panel.chooser.itemText(i) for i in range(panel.chooser.count())] == [
        "Web app standard", "Pentest: everything", "Shop test (yours)"]
    assert panel.description.text() == "A web application test."
    assert wait(lambda: panel.diff.text().startswith("Applying it would change:"), 20)
    assert "Profile: none → Web app standard" in panel.diff.text() and "SQL injection payloads: off → allow+except" in panel.diff.text()
    assert not panel.delete_button.isEnabled() and panel.apply_button.isEnabled() and not panel.change_button.isEnabled()
    command = sai.commands("approvals", "profile")[-1]
    assert command[2:5] == [RUN, "web-app-standard", "--scope"] and "--dry-run" in command


def test_a_rate_typed_with_a_decimal_comma_is_sent_with_a_point(opened, wait):
    window, sai = opened()
    panel = window.profiles
    panel.rate.setText("2,5")
    assert panel.fields()[1] == "2.5"
    panel.rate.setText(" ")
    assert panel.fields()[1] == "none"


def test_the_diff_is_not_blanked_while_the_next_one_is_asked(opened, wait):
    """Review 0.2.77: each pause in typing a scope set the diff to one line ("Looking at what it changes…") and the answer
    made it several again - the table and buttons under it jumped at every pause. The earlier diff stays until the new one
    is there."""
    window, sai = opened()
    panel = window.profiles
    assert wait(lambda: panel.diff.text().startswith("Applying it would change:"), 20)
    before = panel.diff.text()
    panel.scope.setText("app.example.org")
    panel.fields_edited()
    panel.preview()
    assert panel.diff.text() == before  # (the new one is on its way)
    assert wait(lambda: panel.preview_job is not None and "--scope" in sai.commands("approvals", "profile")[-1], 20)
    assert wait(lambda: panel.diff.text().startswith("Applying it would change:"), 20)


def test_everything_is_one_click_with_nothing_to_tick(opened, wait):
    window, sai = opened()
    panel = window.profiles
    panel.chooser.setCurrentIndex(panel.chooser.findData("pentest-everything"))
    assert wait(lambda: "sqli" in panel.diff.text() or "SQL" in panel.diff.text(), 20)
    assert not window.understood.isChecked() and panel.apply_button.isEnabled()
    panel.apply_button.click()
    assert wait(lambda: sai.applied is not None, 20)
    settle(wait, window)
    applied = real(sai)[-1]
    assert applied[:4] == [RUN, "pentest-everything", "--scope", "none"] and "--json" in applied and "--keep" not in applied
    assert window.message.text().startswith("Done: the running sandbox uses it now.")
    assert wait(lambda: panel.status.text().startswith("Applied: Pentest: everything"), 20)
    assert "every host" in panel.status.text() and "no limit" in panel.status.text()


def test_apply_sends_the_scope_rate_and_window_of_the_fields_and_may_keep_it(opened, wait):
    window, sai = opened()
    panel = window.profiles
    panel.scope.setText("shop.example.org, 192.0.2.0/24")
    panel.rate.setText("2.5")
    panel.since.setText("2026-12-12T09:00:00+01:00")
    panel.until.setText("2026-12-14T18:00:00+01:00")
    panel.keep_box.setChecked(True)
    panel.apply_button.click()
    assert wait(lambda: sai.applied is not None, 20)
    settle(wait, window)
    command = real(sai)[-1]
    assert command[2:4] == ["--scope", "shop.example.org,192.0.2.0/24"] and command[4:6] == ["--rate", "2.5"]
    assert command[6:8] == ["--window", "2026-12-12T09:00:00+01:00,2026-12-14T18:00:00+01:00"] and "--keep" in command
    assert window.message.text().endswith("It is kept in the project file for later starts.")


def test_scope_rate_and_window_change_while_it_runs_and_the_profile_comes_off(opened, wait):
    applied = profile("Web app standard", STANDARD["decide"], scope=["app.example.org"], rate=5)
    window, sai = opened(FakeSai(applied=applied))
    panel = window.profiles
    assert wait(lambda: panel.status.text().startswith("Applied: Web app standard"), 20)
    assert "scope: app.example.org" in panel.status.text() and "5 requests a second per target host" in panel.status.text()
    assert panel.scope.text() == "app.example.org" and panel.rate.text() == "5" and panel.change_button.isEnabled()
    panel.scope.setText("")
    panel.rate.setText("")
    panel.fields_edited()
    panel.change_button.click()
    assert wait(lambda: sai.applied and sai.applied["scope"] == [] and sai.applied["rate"] is None, 20)
    settle(wait, window)
    change = real(sai)[-1]
    assert change == [RUN, "--scope", "none", "--rate", "none", "--window", "none", "--json"]
    panel.off_button.click()
    assert wait(lambda: sai.applied is None, 20)
    settle(wait, window)
    assert wait(lambda: panel.status.text() == "No profile is applied to this run.", 20)
    assert not panel.change_button.isEnabled() and "apply one first" in panel.change_button.toolTip()


def test_what_the_administrators_policy_holds_back_is_said(opened, wait):
    window, sai = opened(FakeSai(held={"exfil": "exfil"}))
    panel = window.profiles
    panel.chooser.setCurrentIndex(panel.chooser.findData("pentest-everything"))
    assert wait(lambda: "held back" in panel.diff.text() and "forbids loosening exfil (forbid_decide)" in panel.diff.text(), 20)
    panel.apply_button.click()
    settle(wait, window)
    assert "Held back by the administrator's policy: exfil." in window.message.text()


def test_save_as_export_import_and_delete(opened, wait, monkeypatch, tmp_path):
    window, sai = opened()
    panel = window.profiles
    monkeypatch.setattr(TP.QInputDialog, "getText", staticmethod(lambda *a, **k: ("My copy", True)))
    panel.save_button.click()
    settle(wait, window)
    assert sai.commands("approvals", "profiles", "save")[-1] == ["approvals", "profiles", "save", "My copy", "--from-run", RUN]
    assert wait(lambda: panel.chooser.findText("My copy (yours)") >= 0, 20)
    # export: written where the human chose, whatever host the profile is on
    target = tmp_path / "out.json"
    monkeypatch.setattr(TP.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(target), "")))
    panel.chooser.setCurrentIndex(panel.chooser.findData("shop-test"))
    panel.export_button.click()
    settle(wait, window)
    assert json.loads(target.read_text())["name"] == "Shop test" and window.message.text().startswith("Written:")
    # import: the file is read here and sent on standard input (also to another host)
    source = tmp_path / "in.json"
    source.write_text(json.dumps(profile("Imported", {})))
    monkeypatch.setattr(TP.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(source), "")))
    panel.import_button.click()
    settle(wait, window)
    args, text = sai.inputs[-1]
    assert args[:4] == ["approvals", "profiles", "import", "-"] and json.loads(text)["name"] == "Imported"
    assert window.message.text().startswith("Imported:") and wait(lambda: panel.chooser.findText("Imported (yours)") >= 0, 20)
    panel.import_button.click()  # (kept already: it asks whether to replace - answered yes by the test)
    settle(wait, window)
    assert sai.inputs[-1][0][-1] == "--replace"
    # delete: only your own
    panel.chooser.setCurrentIndex(panel.chooser.findData("imported"))
    assert panel.delete_button.isEnabled()
    panel.delete_button.click()
    settle(wait, window)
    assert wait(lambda: panel.chooser.findData("imported") < 0, 20)
    panel.chooser.setCurrentIndex(panel.chooser.findData("web-app-standard"))
    assert not panel.delete_button.isEnabled() and "read-only" in panel.delete_button.toolTip()


def test_a_file_that_is_too_large_or_not_text_is_not_sent(opened, wait, monkeypatch, tmp_path):
    window, sai = opened()
    big = tmp_path / "big.json"
    big.write_bytes(b"x" * (TP.FILE_LIMIT + 10))
    monkeypatch.setattr(TP.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(big), "")))
    window.profiles.import_button.click()
    assert "larger than 256 KiB: no profile" in window.message.text() and not sai.inputs
    binary = tmp_path / "binary.json"
    binary.write_bytes(b"\xff\xfe\x00")
    monkeypatch.setattr(TP.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(binary), "")))
    window.profiles.import_button.click()
    assert window.message.text().startswith("Not done:") and not sai.inputs


def test_the_decisions_per_host_show_the_runs_own_and_the_profiles_and_the_own_can_be_taken_back(opened, wait):
    applied = profile("Web app standard", {"sqli": "allow", "xss": "allow"}, scope=["app.example.org", "192.0.2.0/24"])
    sai = FakeSai(applied=applied, decide={"sqli@lab.example.org": "block", "test-actions@lab.example.org": "none"})
    window, sai = opened(sai)
    table = window.profiles.hosts
    assert wait(lambda: table.rowCount() == 6, 20)
    rows = [[table.item(r, c).text() for c in range(4)] for r in range(table.rowCount())]
    assert ["lab.example.org", "sqli", "block", "Your decision"] in rows
    assert ["app.example.org", "xss", "allow", "Profile Web app standard"] in rows
    assert ["192.0.2.0/24", "sqli", "allow", "Profile Web app standard"] in rows
    assert not window.profiles.hosts_empty.isVisibleTo(window)
    panel = window.profiles
    # a profile's row cannot be taken back here; your own can (and a menu offers it)
    table.selectRow([r for r, row in enumerate(rows) if row[3].startswith("Profile")][0])
    assert not panel.reset_button.isEnabled() and "changed with the profile" in panel.reset_button.toolTip()
    own = [r for r, row in enumerate(rows) if row[0] == "lab.example.org" and row[1] == "sqli"][0]
    table.selectRow(own)
    assert panel.reset_button.isEnabled()
    assert "Take the decision back" in [text for text, _ in widgets.menu_entries(widgets.menu_of(table))]
    panel.reset_button.click()
    assert wait(lambda: any(a[-2:] == ["sqli@lab.example.org=default", "--json"] for a in sai.commands("approvals", "kinds")), 20)
    settle(wait, window)
    assert "sqli@lab.example.org" not in sai.decide


def test_the_window_reading_the_run_again_keeps_the_selected_decision(opened, wait):
    """Review 0.2.77: the window reads the run every FOLLOW_MS; the table of decisions per host was made again each time, and
    the row the human had chosen (to take the decision back) was gone while they moved to the button."""
    sai = FakeSai(decide={"sqli@lab.example.org": "block", "xss@lab.example.org": "report"})
    window, sai = opened(sai)
    panel = window.profiles
    table = panel.hosts
    assert wait(lambda: table.rowCount() == 2, 20)
    table.selectRow(1)
    chosen = table.item(1, 1).text()
    first_item = table.item(0, 0)
    window.read()
    assert wait(lambda: window.reading is None, 20)
    assert [index.row() for index in table.selectionModel().selectedRows()] == [1]
    assert table.item(1, 1).text() == chosen and table.item(0, 0) is first_item  # (the same rows: not made again)
    assert panel.reset_button.isEnabled()
    sai.decide["xss@lab.example.org"] = "allow"  # a change on the run is shown, the choice stays on its row
    window.read()
    assert wait(lambda: window.reading is None and table.item(1, 2).text() == "allow", 20)
    assert [index.row() for index in table.selectionModel().selectedRows()] == [1]


def test_no_decision_per_host_says_so(opened, wait):
    window, sai = opened()
    assert window.profiles.hosts_empty.text().startswith("No decision for one host") and \
        window.profiles.hosts.rowCount() == 0


def test_an_older_host_says_it_needs_0_2_77(qapp, wait):
    sai = FakeSai(old=True)
    window = TW.TestActionsWindow(None, sai, "work-host", RUN)
    try:
        assert wait(lambda: window.profiles.too_old, 20)
        assert "needs 0.2.77 or later" in window.profiles.status.text()
        assert not window.profiles.apply_button.isEnabled() and not window.profiles.export_button.isEnabled()
    finally:
        window.timer.stop()
        window.deleteLater()


def test_the_rows_say_what_the_profile_sets_and_a_refusals_allow_this_opens_the_other_tab(opened, wait):
    applied = profile("Web app standard", {"sqli": "allow+except=destructive-sql"})
    window, sai = opened(FakeSai(applied=applied))
    assert wait(lambda: "[profile: allow+except=destructive-sql]" in window.rows["sqli"][0].text(), 20)
    assert window.tabs.currentIndex() == 0
    other, _ = opened(preselect={"category": "destructive-sql", "host": "app.example.org", "value": "allow"})
    assert other.tabs.currentIndex() == 1


def test_a_run_that_ended_greys_the_buttons(opened, wait):
    window, sai = opened()
    window.end()
    panel = window.profiles
    assert not panel.apply_button.isEnabled() and "The run has ended." in panel.apply_button.toolTip()
    assert not panel.save_button.isEnabled() and not panel.import_button.isEnabled()
    assert panel.export_button.isEnabled()  # (a profile can still be written to a file)


def test_the_words_of_the_diff_and_the_window():
    assert TP.diff_text({"diff": [], "held": {}}) == "Nothing changes."
    text = TP.diff_text({"diff": [{"what": "dropped", "before": "sqli=block", "after": ""},
                                  {"what": "rate", "before": "none", "after": "2 per second"},
                                  {"what": "xss", "before": "off", "after": "allow"}], "held": {"sqli": "max_approval_scope"}})
    assert "• Your own decisions replaced: sqli=block → (taken off)" in text and "• Rate limit: none → 2 per second" in text
    assert "• Cross-site scripting payloads: off → allow" in text and "sqli: held back - the administrator's policy approves at most once" in text
    assert TP.window_text(None) == "no window" and TP.window_text({"from": "2026-12-12T09:00:00+01:00"}) == "2026-12-12T09:00:00+01:00 - …"
    assert TP.rate_text(None) == "no limit" and TP.rate_text(2.5) == "2.5 requests a second per target host"


def test_a_host_that_did_not_answer_is_not_called_too_old_and_is_asked_again(qapp, wait):
    """Review 0.2.77 (hosts): a listing that failed for the network said "it needs 0.2.77: update the host" and stayed so until
    the window was opened again; only the host's usage (an unknown command) says that - the rest is the error, and the next
    read of the run asks again."""
    sai = FakeSai(down=1)
    window = TW.TestActionsWindow(None, sai, "work-host", RUN)
    try:
        assert wait(lambda: sai.commands("approvals", "profiles", "list"), 20)
        assert wait(lambda: not window.profiles.busy and window.reading is None, 20)
        text = window.profiles.status.text()
        assert "0.2.77" not in text and "update" not in text.lower() and "timed out" in text, text
        assert window.profiles.too_old is None
        window.tick()  # (the next read of the run: the profiles are asked again)
        assert wait(lambda: window.profiles.entries, 20)
        assert len(sai.commands("approvals", "profiles", "list")) == 2
    finally:
        window.timer.stop()
        window.deleteLater()


def test_pentest_all_is_one_switch_beside_the_fine_grained_profiles(opened, wait):
    """--pentest-all in the running sandbox (sandbox-ai approvals all RUN on|off): one switch, no question, its state shown;
    it lifts every restriction of the connection proxy, never which targets the run reaches."""
    window, sai = opened()
    panel = window.profiles
    box = panel.all_box
    assert box.text() == "Pentest: no request filtering (everything allowed)" and not box.isChecked() and box.isEnabled()
    assert "which targets" in box.toolTip().lower()
    box.click()
    assert wait(lambda: sai.commands("approvals", "all"), 20)
    settle(wait, window)
    assert sai.commands("approvals", "all")[-1] == ["approvals", "all", RUN, "on", "--json"]
    assert window.message.text().startswith("Done: no request filtering")
    assert "for 192.0.2.10" in window.message.text()  # (review of ARTEX r5: the scope it took, said)
    assert wait(lambda: panel.status.text().startswith("Applied: Pentest: everything"), 20)
    assert box.isChecked() and "no request filtering" in panel.status.text()
    box.click()
    assert wait(lambda: sai.applied is None, 20)
    settle(wait, window)
    assert sai.commands("approvals", "all")[-1] == ["approvals", "all", RUN, "off", "--json"]
    assert wait(lambda: not box.isChecked() and panel.status.text() == "No profile is applied to this run.", 20)


def test_pentest_all_without_a_scope_shows_the_refusal_and_stays_off(opened, wait):
    """Review of ARTEX r5: a run without a scope or a target of its own refuses `approvals all RUN on` (never every host
    unasked); the app says why - the message names --scope - and the switch stays off."""
    window, sai = opened(FakeSai(scope=()))
    panel = window.profiles
    panel.all_box.click()
    assert wait(lambda: sai.commands("approvals", "all"), 20)
    settle(wait, window)
    assert wait(lambda: window.message.text().startswith("Not done:"), 20)
    assert "no scope" in window.message.text() and "--scope PATTERNS" in window.message.text()
    assert not panel.all_box.isChecked() and sai.applied is None


def test_pentest_all_held_back_by_the_policy_says_so(opened, wait):
    window, sai = opened(FakeSai(held={"pentest-all": "pentest-all"}))
    panel = window.profiles
    panel.all_box.click()
    assert wait(lambda: sai.commands("approvals", "all"), 20)
    settle(wait, window)
    assert "Held back" in window.message.text() and "administrator" in window.message.text()
    assert wait(lambda: panel.status.text().startswith("Applied: Pentest: everything"), 20)
    assert not panel.all_box.isChecked()


def test_the_diff_names_pentest_all():
    assert "No request filtering (--pentest-all): no → yes" in TP.diff_text(
        {"diff": [{"what": "all", "before": "no", "after": "yes"}]})
