"""Remote parity (user, 2026-11-16: "the functions that work here must work remote too: mounts, secrets, git ..."):
what the app does for a start of this machine it does for a start on a host of `sandbox-ai hosts` - lists read from
that host, actions sent there (SandboxAI.host_run, here a stand-in that records what it was asked and answers from a
table), the host named in every title and question. One test per place of /root/briefs/remote-parity-audit.md."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from allowed_tree import select  # noqa: E402
from backend_source import skipped_in_walks  # noqa: E402
from sandbox_ai_app import backend, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
MODULES = ("credentials_page", "activity_page", "safeguards_view", "approvals_sections", "pages", "traffic_page",
           "board_view", "ui", "reports")
SESSION = {"name": "wild-dromouse", "id": "s-1", "kind": "session", "state": "running", "agent": "claude",
           "workspace": "/srv/work/project"}


def synchronous(function, *args, done=None, **kw):
    try:
        result = function(*args)
    except Exception as exc:  # noqa: BLE001 - as ThreadCall hands it on
        if done is not None:
            done(None, exc)
        return None
    if done is not None:
        done(result, None)
    return None


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
        monkeypatch.setenv(name, str(tmp_path / sub))
        (tmp_path / sub).mkdir()
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    import importlib
    import pkgutil
    import sandbox_ai_app
    # Every module of the app first: one imported later, while widgets.background is replaced, would keep the
    # stand-in for good (`from .widgets import background`) and run its reads on the GUI thread in later tests.
    for found in pkgutil.iter_modules(sandbox_ai_app.__path__):
        if found.name not in ("__main__", "main") and not skipped_in_walks(found.name):
            importlib.import_module(f"sandbox_ai_app.{found.name}")
    for name in MODULES:
        module = importlib.import_module(f"sandbox_ai_app.{name}")
        if hasattr(module, "background"):
            monkeypatch.setattr(module, "background", synchronous)
    monkeypatch.setattr(widgets, "background", synchronous)
    return tmp_path


@pytest.fixture
def sai(env, monkeypatch):
    """This machine and the host ct1; host_run records (host, args[, input]) and answers from sai.answers."""
    sai = backend.SandboxAI()
    sai.asked, sai.answers = [], {}
    monkeypatch.setattr(sai, "hosts_supported", lambda: True)
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "local", "kind": "local"},
                                                      {"name": "ct1", "kind": "ssh", "ssh": "admin@192.0.2.10"}])

    def host_run(name, *args, timeout=120, input=None, limit=None):
        sai.asked.append((name, args) if input is None else (name, args, input))
        return sai.answers.get((name, args), (0, "", ""))
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(sai, "host_terminal", lambda name, *args: ["ssh", "-tt", name, "sandbox-ai", *args])
    return sai


MADE = []  # the pages a test made: deleted after it (none of their timers or signals may act in a later test)


@pytest.fixture(autouse=True)
def cleaned(qapp):
    yield
    from PySide6.QtCore import QCoreApplication, QEvent
    while MADE:
        widget = MADE.pop()
        try:
            widget.deleteLater()
        except RuntimeError:  # deleted already
            pass
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)


def answer(sai, args, data, host="ct1", status=0, err=""):
    sai.answers[(host, tuple(args))] = (status, data if isinstance(data, str) else json.dumps(data), err)


def asked(sai, host="ct1"):
    return [entry[1] for entry in sai.asked if entry[0] == host]


def choose(chooser, host="ct1"):
    chooser.box.setCurrentIndex(chooser.box.findData(host))


# -- 1-3: Credentials › Give to a running sandbox, on the host chosen --

def credentials(sai, monkeypatch, answer_dialog):
    from sandbox_ai_app import credentials_page as C
    answer(sai, ["list", "--json"], [SESSION, {**SESSION, "name": "old-one", "id": "s-2", "state": "stopped"},
                                     {"name": "mcp-github", "kind": "mcp", "state": "running"}])
    answer(sai, ["secrets", "list"], "NAME STORE\nGH_PUSH file\n")
    answer(sai, ["git-logins", "list", "--json"], [{"url": "https://github.com", "user": "x-access-token",
                                                    "secret": "GH_PUSH"}])
    offered, titles = [], []

    def run_dialog(dialog):
        titles.append(dialog.windowTitle())
        offered.extend((dialog.choice.itemText(i), dialog.choice.itemData(i)) for i in range(dialog.choice.count()))
        answer_dialog(dialog)
        assert dialog.problem() is None, dialog.problem()
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(C.GiveDialog, "exec", run_dialog)
    page = C.CredentialsPage(sai, lambda *a, **k: None)
    MADE.append(page)
    choose(page.hosts)
    return page, offered, titles


def test_a_secret_is_given_to_a_running_start_of_the_host_chosen(qapp, sai, monkeypatch):
    def as_login(dialog):
        dialog.host.setText("github.com")
    page, offered, titles = credentials(sai, monkeypatch, as_login)
    page.secrets.selectRow(0)
    page.give_secret()
    assert offered == [(offered[0][0], "wild-dromouse")], "the running agent starts of ct1, never an MCP server's"
    assert titles == ["Give to a running sandbox on ct1"]
    assert ("git-logins", "give", "--secret", "GH_PUSH", "--user", "x-access-token", "--", "wild-dromouse",
            "https://github.com") in asked(sai)
    assert not [entry for entry in sai.asked if entry[0] == "local"], "nothing sent to this machine"
    assert widgets.SHOWN[-1][:2][1].startswith("On ct1: ") if widgets.SHOWN else True
    text = page.message.text()
    assert text.startswith("On ct1: ") and "wild-dromouse" in text and "https://github.com" in text, text


def test_a_secret_is_given_as_an_api_key_on_the_host_chosen(qapp, sai, monkeypatch):
    def as_key(dialog):
        dialog.host.setText("api.example.com")
        dialog.variable.setText("EX_KEY")
    page, _offered, _titles = credentials(sai, monkeypatch, as_key)
    page.secrets.selectRow(0)
    page.give_secret()
    assert ("secrets", "give", "wild-dromouse", "GH_PUSH", "--api-key", "api.example.com", "--as", "EX_KEY") in \
        asked(sai)
    assert page.message.text().startswith("On ct1: ")


def test_a_git_login_is_given_to_a_running_start_of_the_host_chosen(qapp, sai, monkeypatch):
    page, offered, titles = credentials(sai, monkeypatch, lambda dialog: None)
    page.git.list.selectRow(0)
    page.git.give()
    assert [run for _, run in offered] == ["wild-dromouse"] and titles == ["Give to a running sandbox on ct1"]
    assert ("git-logins", "give", "--secret", "GH_PUSH", "--user", "x-access-token", "--", "wild-dromouse",
            "https://github.com") in asked(sai)
    assert page.git.message.text().startswith("On ct1: ")


def updates_offered(label):
    """(host, from_here) of the "Update sandbox-ai on HOST" a label's too-old words have beside them (or a click on
    them), else None."""
    offer = label.__dict__.get("update_offer")
    if offer is not None and not offer.isHidden():
        assert offer.text() == f"Update sandbox-ai on {offer.target}"
        return offer.target, offer.from_here
    return getattr(label, "too_old", None)


def test_an_older_host_is_told_to_update(qapp, sai, monkeypatch):
    def as_key(dialog):
        dialog.host.setText("api.example.com")
    page, _offered, _titles = credentials(sai, monkeypatch, as_key)
    answer(sai, ["secrets", "give", "wild-dromouse", "GH_PUSH", "--api-key", "api.example.com", "--as", "GH_PUSH"],
           "", status=2, err="usage: sandbox-ai secrets [-h] {list,set,delete}\nsandbox-ai secrets: error: argument "
                             "command: invalid choice: 'give'")
    page.secrets.selectRow(0)
    page.give_secret()
    text = page.message.text()
    assert "ct1" in text and "hosts update" not in text, text
    from sandbox_ai_app.credential_tab import CredentialTab
    tab = page.message
    while not isinstance(tab, CredentialTab):
        tab = tab.parentWidget()
    offer = tab.update_button
    assert not offer.isHidden() and (offer.target, offer.from_here) == ("ct1", True), "its update beside the words"


def test_no_running_start_on_the_host_is_said_with_its_name(qapp, sai, monkeypatch):
    from sandbox_ai_app import widgets
    page, offered, _titles = credentials(sai, monkeypatch, lambda dialog: None)
    said = []
    # (dead-end R27: said with the Board's start offered - start_offer; a page without its window says it in a box)
    monkeypatch.setattr(widgets, "warn", lambda parent, title, text, *a, **k: said.append(text))
    answer(sai, ["list", "--json"], [{**SESSION, "state": "stopped"}])
    page.secrets.selectRow(0)
    page.give_secret()
    assert offered == [] and said == ["No sandbox runs on ct1 now."]


# -- 4, 10-13: the Sessions page with a start of ct1 selected --

@pytest.fixture
def sandboxes(qapp, sai, monkeypatch):
    from sandbox_ai_app import ui
    page = ui.SandboxesPage(sai, lambda *a, **k: None)
    MADE.append(page)
    instance = backend.Instance("session", "remote:ct1:s-1", "wild-dromouse", host="ct1", state="running",
                                agent="claude", ident="s-1", record=dict(SESSION))
    monkeypatch.setattr(page, "current", lambda: instance)
    monkeypatch.setattr(page, "several", lambda: False)
    yield page, instance
    page.timer.stop()
    page.remote_timer.stop()
    page.deleteLater()


def test_secrets_and_logins_of_the_selected_starts_host(sandboxes):
    page, _instance = sandboxes
    opened = []
    page.open_credentials.connect(opened.append)
    page.update_buttons()
    button = page.credentials_button
    assert button.isEnabled() and widgets.button_text(button) == "Secrets and logins on ct1…"  # (an icon: its name)
    assert "ct1" in button.toolTip()
    entries = page.table.menu_entries()  # (in its submenu Limits and secrets: the top level within 24)
    assert button in [e for entry in entries for e in (entry.entries if isinstance(entry, widgets.MenuGroup) else
                                                        [entry])], "on the start's right click too"
    button.click()
    assert opened == ["ct1"]


def test_the_credentials_page_opens_with_the_starts_host(qapp, sai, monkeypatch):
    """The window: Secrets and logins on ct1… shows the Credentials page with ct1 chosen."""
    from sandbox_ai_app import ui
    from sandbox_ai_app.credentials_page import CredentialsPage
    page = CredentialsPage(sai, lambda *a, **k: None)
    MADE.append(page)
    shown = []
    window = type("W", (), {"credentials": page, "show_page": lambda self, key: shown.append(key)})()
    ui.MainWindow.show_credentials_of(window, "ct1")
    assert page.host() == "ct1" and shown == ["credentials"]
    page.deleteLater()


def test_resume_with_offers_the_mcp_servers_of_the_starts_host(sandboxes, sai, monkeypatch):
    from sandbox_ai_app import ui
    page, instance = sandboxes
    answer(sai, ["mcp", "list", "--json"], [{"name": "fetch", "status": "stopped"}, {"name": "git", "status": "x"}])
    seen = []
    # (start: the options a session of this machine was created with, for "On the Start page…" - none for a host's)
    monkeypatch.setattr(ui.ResumeDialog, "__init__", lambda self, parent, name, host, running, servers, draft=None,
                        start=None: (seen.append((name, host, servers, start)), QtWidgets.QDialog.__init__(self, parent))[-1])
    monkeypatch.setattr(ui.ResumeDialog, "exec", lambda self: QtWidgets.QDialog.DialogCode.Rejected)
    page.resume_with(instance)
    assert seen == [("wild-dromouse", "ct1", ["fetch", "git"], None)]
    assert ("mcp", "list", "--json") in asked(sai)


def test_what_was_added_during_the_run_is_read_on_its_host(sandboxes, sai):
    page, _instance = sandboxes
    answer(sai, ["devices", "list", "wild-dromouse", "--json"], [{"id": "d1", "path": "/dev/ttyUSB0", "added": True}])
    answer(sai, ["workspace", "list", "wild-dromouse", "--json"],
           [{"host": "/srv/more", "sandbox": "/workspaces/more", "mode": "rw", "source": "added", "note": ""}])
    page.load_devices()
    assert ("devices", "list", "wild-dromouse", "--json") in asked(sai)
    assert ("workspace", "list", "wild-dromouse", "--json") in asked(sai)
    assert "on ct1" in page.workspaces_label.text() and "/srv/more" in page.workspaces_label.text()
    assert page.added_workspaces == [], "Remove… of a host's start reads that host's list afresh"


def changes_of(monkeypatch, *labels):
    """[(label's name, before, after)] of every setText that changed what a label shows, from now on."""
    changed = []
    for name, label in labels:
        def recorded(text, name=name, label=label, real=label.setText):
            if text != label.text():
                changed.append((name, label.text(), text))
            real(text)
        monkeypatch.setattr(label, "setText", recorded)
    return changed


@pytest.mark.parametrize("where", ["host", "local"])
@pytest.mark.parametrize("added", [False, True])
def test_a_refresh_with_nothing_new_changes_no_line(where, added, sandboxes, sai, monkeypatch):
    """The user 2026-11-24: "Auf Sandboxen und Sitzungen wird unten immer ein Text aktualisiert, dadurch scheint es
    wie Blinken ... nicht alle 2 Sekunden 'Kein Gerät während des Laufs hinzugefügt'": every refresh of the page (the
    row selected again) emptied the lines of what was added during the run and filled them when the read came back.
    Now a line changes only with what it says; nothing added: no line at all."""
    page, instance = sandboxes
    if where == "local":
        instance = backend.Instance("session", "local:web", "web", run="claude-abc", state="running", agent="claude",
                                    session="web")
        monkeypatch.setattr(page, "current", lambda: instance)
        monkeypatch.setattr(sai, "devices_added", lambda run: ["/dev/ttyUSB0"] if added else [])
        monkeypatch.setattr(sai, "workspaces", lambda run: [{"host": "/srv/more", "sandbox": "/workspaces/more",
                                                             "mode": "rw", "source": "added", "note": ""}]
                            if added else [])
    else:
        answer(sai, ["devices", "list", "wild-dromouse", "--json"],
               [{"id": "7", "source": "added", "value": "/dev/ttyUSB0", "nodes": ["/dev/ttyUSB0"]}] if added else [])
        answer(sai, ["workspace", "list", "wild-dromouse", "--json"],
               [{"host": "/srv/more", "sandbox": "/workspaces/more", "mode": "rw", "source": "added", "note": ""}]
               if added else [])
    page.load_devices()
    lines = (page.devices_label, page.workspaces_label)
    if added:
        assert "/dev/ttyUSB0" in page.devices_label.text() and "/srv/more" in page.workspaces_label.text()
        assert not any(line.isHidden() for line in lines)
    else:
        assert [line.text() for line in lines] == ["", ""], "nothing added: no line saying so"
        assert all(line.isHidden() for line in lines)
    changed = changes_of(monkeypatch, ("devices", page.devices_label), ("workspaces", page.workspaces_label))
    for _ in range(3):  # (the page's refreshes: the row is selected again, what was added read again)
        page.load_devices()
    assert changed == [], changed
    # Another start selected: its own lines (none here), never the ones before.
    other = backend.Instance("session", "local:other", "other", state="stopped", agent="claude", session="other")
    monkeypatch.setattr(page, "current", lambda: other)
    page.load_devices()
    assert [line.text() for line in lines] == ["", ""]


def test_a_report_of_a_start_of_the_host_is_made_there(sandboxes, sai, monkeypatch, tmp_path):
    from sandbox_ai_app import reports
    page, _instance = sandboxes
    target = tmp_path / "report.html"
    seen = {}

    def run_dialog(dialog):
        seen["title"] = dialog.windowTitle()
        seen["formats"] = [dialog.format.itemData(i) for i in range(dialog.format.count())]
        dialog.format.setCurrentIndex(dialog.format.findData("html"))
        dialog.path.setText(str(target))
        dialog.open_after.setChecked(False)
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(reports.ReportDialog, "exec", run_dialog)
    answer(sai, ["report", "--format", "html", "--", "wild-dromouse"], "<html>report of ct1</html>\n")
    page.update_buttons()
    assert page.manage_buttons["report"].isEnabled(), page.manage_buttons["report"].toolTip()
    page.report()
    assert seen["title"] == "Report of wild-dromouse on ct1" and seen["formats"] == ["pdf", "html", "md"]  # (a PDF: rendered here from the host's data, 0.2.87)
    assert ("report", "--format", "html", "--", "wild-dromouse") in asked(sai)
    assert target.read_text() == "<html>report of ct1</html>\n" and (target.stat().st_mode & 0o777) == 0o600


def test_restore_home_names_the_host(sandboxes, sai, monkeypatch):
    from sandbox_ai_app import ui
    page, _instance = sandboxes
    questions = []
    monkeypatch.setattr(ui, "ask_first", lambda parent, action, title, text, *a, **k: questions.append(
        (action, title, text)) or False)
    review = {"name": "api", "review": {"complete": True, "changes": [
        {"path": ".bashrc", "change": "changed", "kind": "file", "before": {"type": "file"}, "after": {"type": "file"},
         "diff": "-a\n+b"}]}}
    page.offer_restore("ct1", "api", review)
    assert questions[-1][0] == "home-restore" and questions[-1][1] == "Restore the HOME of api on ct1"
    assert questions[-1][2].startswith("On ct1: ")


# -- 8: Activity › Safeguards follows the page's host chooser --

def test_the_safeguards_tab_shows_the_records_of_the_host_chosen(qapp, sai, monkeypatch):
    from sandbox_ai_app.activity_page import ActivityPage
    record = {"id": "r1", "time": "2026-11-16T10:00:00Z", "run": "claude-1", "kind": "dns", "level": "warning",
              "what": "lookup of evil.example refused", "why": "not allowed", "fix": "sandbox-ai net allow ..."}
    answer(sai, ["safeguards", "--json", "--tail", "1000", "--all"], json.dumps(record) + "\n")
    page = ActivityPage(sai)
    MADE.append(page)
    view = page.safeguards
    view.refresh()
    choose(page.hosts)
    assert view.host == "ct1"
    assert ("safeguards", "--json", "--tail", "1000", "--all") in asked(sai)
    assert view.tree.topLevelItemCount() == 1 and "evil.example" in view.tree.topLevelItem(0).text(3)
    view.add_live([{**record, "id": "local-1"}])
    assert view.tree.topLevelItemCount() == 1, "this machine's live records never go into a host's list"
    sai.answers[("ct1", ("safeguards", "--json", "--tail", "1000", "--all"))] = (
        2, "", "sandbox-ai: error: argument command: invalid choice: 'safeguards'")
    view.refresh()
    assert updates_offered(view.status) == ("ct1", True), view.status.text()
    page.deleteLater()


# -- 5: Approvals › Blocked and Allowed now of a start of ct1 --

BLOCKED = [{"time": "2026-11-16T10:00:00Z", "run": "claude-7", "kind": "network", "what": "pypi.org:443",
            "why": "not allowed", "process": "pip", "count": 2, "target": {"host": "pypi.org"},
            "actions": ["allow-run", "allow-always", "deny-run"]},
           {"time": "2026-11-16T10:01:00Z", "run": "claude-7", "kind": "rule", "what": "POST https://api.x/y",
            "why": "a rule asks", "count": 1, "question": "q-1", "question_kind": "http",
            "actions": ["allow-run", "allow-always", "ask-again"]}]


@pytest.fixture
def approvals(qapp, sai):
    from sandbox_ai_app import approvals_sections as A
    header = A.ContextHeader(sai, 120)
    assert header.set_remote({"ct1": [("wild-dromouse", {"agent": "claude", "workspace": "/srv/work/project"})]})
    index = header.choice.findData("ct1:wild-dromouse")
    assert index >= 0 and header.choice.itemText(index) == "wild-dromouse on ct1"
    header.choice.setCurrentIndex(index)
    assert header.remote_target() == ("ct1", "wild-dromouse") and "ct1" in (header.show_state() or
                                                                             header.state.text())
    answer(sai, ["approvals", "blocked", "wild-dromouse", "--json"], BLOCKED)
    answer(sai, ["net", "show", "wild-dromouse", "--json"], {"https": [{"names": ["pypi.org"],
                                                                        "address": "151.101.0.223"}]})
    blocked, allowed = A.BlockedSection(sai, header), A.AllowedSection(sai, header)
    MADE.extend([header, blocked, allowed])
    yield header, blocked, allowed
    for widget in (header, blocked, allowed):
        widget.deleteLater()


def test_blocked_of_a_start_of_the_host_is_read_and_answered_there(approvals, sai):
    _header, blocked, _allowed = approvals
    blocked.refresh(force=True)
    assert ("approvals", "blocked", "wild-dromouse", "--json") in asked(sai)
    assert blocked.table.rowCount() == 2
    request = next(e for e in blocked.entries if e["kind"] == "rule")
    assert "allow-always" not in request["actions"], "its exception rule would go into a ruleset of this machine"
    blocked.table.selectRow(next(r for r in range(2) if blocked.table.item(r, 3).text() == "pypi.org:443"))
    blocked.act("allow-run")
    assert ("net", "allow", "claude-7", "--allow-host", "pypi.org", "--public-only") in asked(sai)
    assert widgets.SHOWN and widgets.SHOWN[-1][1].startswith("On ct1: ") if widgets.SHOWN else True
    assert not [entry for entry in sai.asked if entry[0] == "local"], "nothing to this machine"
    before = len(sai.asked)
    blocked.refresh()
    assert len(sai.asked) == before, "not read over SSH again within a few seconds unless asked"


def test_allowed_now_of_a_start_of_the_host_is_read_and_revoked_there(approvals, sai):
    _header, _blocked, allowed = approvals
    allowed.refresh()
    assert ("net", "show", "wild-dromouse", "--json") in asked(sai)
    assert allowed.nodes and allowed.rows
    select(allowed, "pypi.org")
    allowed.revoke_selected()
    revoke = [args for args in asked(sai) if args[:2] == ("net", "revoke")]
    assert revoke and revoke[-1][2] == "wild-dromouse"


def test_an_older_host_says_to_update_for_the_blocked_list(approvals, sai):
    _header, blocked, _allowed = approvals
    answer(sai, ["approvals", "blocked", "wild-dromouse", "--json"], "", status=2,
           err="sandbox-ai approvals: error: argument command: invalid choice: 'blocked'")
    blocked.refresh(force=True)
    assert updates_offered(blocked.message) == ("ct1", True), blocked.message.text()


def test_the_approvals_page_is_given_the_running_starts_of_the_hosts(sandboxes, qapp, sai):
    page, instance = sandboxes
    stopped = backend.Instance("session", "remote:ct1:s-2", "old-one", host="ct1", state="stopped", agent="claude")
    mcp = backend.Instance("mcp", "remote:ct1:m", "mcp-github", host="ct1", state="running")
    page.instances = {i.key: i for i in (instance, stopped, mcp)}
    assert page.remote_running() == {"ct1": [("wild-dromouse", {"agent": "claude", "workspace": ""})]}
    page.remote_problems["ct1"] = "no answer"
    assert page.remote_running() == {}, "a host that does not answer: nothing read from its last look"


# -- 6, 7: the Board on ct1: its MCP servers, and the live devices and limits of its start there --

@pytest.fixture
def board(qapp, sai, monkeypatch, tmp_path):
    from sandbox_ai_app.board_view import BoardPage
    (tmp_path / "cwd").mkdir()
    monkeypatch.chdir(tmp_path / "cwd")
    page = BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    MADE.append(page)
    assert page.host_choice.choose("ct1")
    yield page
    page.deleteLater()


def test_the_boards_mcp_part_offers_the_servers_of_its_host(board, sai):
    answer(sai, ["mcp", "list", "--json"], [{"name": "fetch", "status": "stopped"}, {"name": "there-only"}])
    names = board.mcp_names()
    assert names == ["fetch", "there-only"] and ("mcp", "list", "--json") in asked(sai)
    combo = board.mcp_combo("")
    assert [combo.itemData(i) for i in range(combo.count())][:2] == ["fetch", "there-only"]
    before = len(sai.asked)
    board.mcp_names()
    assert len(sai.asked) == before, "read once per host"


def test_the_mcp_chooser_made_before_its_host_answers_says_so_and_fills_in(board, sai, monkeypatch):
    """User report 2026-11-26 (a Board on another host): the MCP part's dropdown did not open. It was made while the
    host's list was still on its way - empty, so there was nothing to open - and the one in the part's guide was never
    filled afterwards. It says what it waits for now, and fills in when the answer comes; what was typed stays."""
    from sandbox_ai_app import board_view
    waiting = []
    monkeypatch.setattr(board_view, "background",
                        lambda function, *args, done=None, **kw: waiting.append((function, args, done)))

    def arrive():
        while waiting:
            function, args, done = waiting.pop(0)
            try:
                result = function(*args)
            except Exception as exc:  # noqa: BLE001 - as ThreadCall hands it on
                done(None, exc)
            else:
                done(result, None)
    answer(sai, ["mcp", "list", "--json"], [{"name": "fetch", "status": "stopped"}, {"name": "there-only"}])
    answer(sai, ["mcp", "catalog", "--json"], {"entries": [{"prefix": "mcp", "id": "mcp:binwalk", "name": "binwalk"}]})
    combo = board.mcp_combo("")  # (as the part's guide makes it)
    assert combo.count() == 1 and "ct1" in combo.itemText(0), "one row that says what it waits for: the list opens"
    assert not widgets.row_enabled(combo, 0) and combo.currentIndex() == -1, "a note, nothing to choose"
    combo.setEditText("typed-meanwhile")
    arrive()
    assert [combo.itemData(i) for i in range(combo.count())] == ["fetch", "there-only", "binwalk"]
    assert combo.currentText() == "typed-meanwhile", "what was typed stays"
    assert all(widgets.row_enabled(combo, i) for i in range(combo.count()))
    chosen = board.mcp_combo("there-only")
    assert chosen.currentData() == "there-only"


def test_the_mcp_chooser_says_when_its_host_did_not_answer_or_has_none(board, sai, monkeypatch):
    answer(sai, ["mcp", "list", "--json"], "", status=255, err="ssh: connect to host ct1: Connection timed out")
    answer(sai, ["mcp", "catalog", "--json"], "", status=255, err="ssh: connect to host ct1: Connection timed out")
    combo = board.mcp_combo("fetch")
    assert combo.count() == 1 and "could not be read" in combo.itemText(0) and "ct1" in combo.itemText(0)
    assert not widgets.row_enabled(combo, 0) and combo.currentText() == "fetch", "a name may still be typed"
    # a host that answers and has none (nor a catalog entry): said too, instead of a list that does not open
    board.__dict__.pop("mcp_known", None), board.__dict__.pop("mcp_failed", None)
    board.mcp_catalog_names = board.mcp_catalog_host = None
    answer(sai, ["mcp", "list", "--json"], [])
    answer(sai, ["mcp", "catalog", "--json"], {"entries": []})
    empty = board.mcp_combo("")
    assert empty.count() == 1 and "No MCP server" in empty.itemText(0) and not widgets.row_enabled(empty, 0)


def test_the_boards_live_devices_and_limits_go_to_its_start_on_the_host(board, sai, monkeypatch):
    from sandbox_ai_app import board_view
    questions = []
    monkeypatch.setattr(board_view, "ask_first", lambda parent, action, title, text, *a, **k: questions.append(
        (action, title, text)) or True)
    answer(sai, ["list", "--json"], [SESSION])
    found = []
    monkeypatch.setattr(board, "live_rows_found",
                        lambda node, run, host=board_view.LOCAL, mode=None: found.append((run, host)))
    board.add_node("workspace", path="/srv/work/project")
    node = board.add_node("devices")
    board.live_rows(node)
    assert found == [("wild-dromouse", "ct1")], "the start of ct1 whose workspace it is, never a run of this machine"
    button = QtWidgets.QPushButton()
    board.live_devices("wild-dromouse", ["/dev/ttyUSB0"], button, "ct1")
    assert ("devices", "add", "wild-dromouse", "/dev/ttyUSB0", "--json") in asked(sai)
    assert questions[-1][0] == "device-add" and questions[-1][2].startswith("On ct1: ")
    answer(sai, ["limits", "wild-dromouse", "--show", "--json"], {"memory": 1 << 30, "cpus": 1, "pids": 100})
    board.live_limits("wild-dromouse", {"--memory": "8g"}, button, "ct1")
    assert ("limits", "wild-dromouse", "--show", "--json") in asked(sai)
    assert any(args[:2] == ("limits", "wild-dromouse") and "--memory" in " ".join(args) for args in asked(sai))
    assert questions[-1][0] == "limits-raise" and "ct1" in questions[-1][1]
    assert not [entry for entry in sai.asked if entry[0] == "local"]


# -- 9: LLM traffic of a start on ct1 --

def test_the_llm_traffic_of_a_session_on_the_host_is_read_there(qapp, sai, monkeypatch, wait):
    import sys
    from sandbox_ai_app.traffic_page import TrafficPage
    answer(sai, ["list", "--json"], [SESSION, {"name": "quick-run", "kind": "run", "state": "running"},
                                     {"name": "gone-run", "kind": "run", "state": "stopped"}])
    line = json.dumps({"n": 1, "time": "2026-11-16T10:00:00Z", "model": "qwen3", "run": "claude-7"})
    commands = []

    def host_command(name, *args):
        commands.append((name, args))
        return [sys.executable, "-c", f"print({line!r})"]
    monkeypatch.setattr(sai, "host_command", host_command)
    page = TrafficPage(sai)
    MADE.append(page)
    page.started = True
    choose(page.hosts)
    titles = [page.source.itemText(i) for i in range(page.source.count())]
    # (A-Z by name: the run quick-run is the first, the session wild-dromouse is chosen here)
    assert titles[0].startswith("Run: quick-run") and any(t.startswith("Session: wild-dromouse") for t in titles)
    assert not any("gone-run" in t for t in titles)
    page.source.setCurrentIndex(next(i for i, t in enumerate(titles) if t.startswith("Session: wild-dromouse")))
    # (0.2.87: Other folder… chooses a folder of that host - its --log-dir is read there)
    from sandbox_ai_app import remote_chooser
    monkeypatch.setattr(remote_chooser, "choose_folder", lambda parent, host, *a, **k: f"/srv/logs-of-{host}")
    assert page.other_button.isEnabled()
    page.browse()
    assert wait(lambda: page.source.currentData() == {"args": ["--log-dir", "/srv/logs-of-ct1"], "run": None}, 15)
    page.source.setCurrentIndex(next(i for i in range(page.source.count())
                                     if page.source.itemText(i).startswith("Session: wild-dromouse")))
    assert wait(lambda: page.model.rowCount() == 1, 15)
    assert commands[-1][0] == "ct1" and commands[-1][1][:4] == ("llm", "traffic", "--session", "wild-dromouse")
    document = {"record": {"n": 1}, "view": {}}
    answer(sai, ["llm", "traffic", "--session", "wild-dromouse", "claude-7", "--request", "1", "--json"],
           json.dumps(document))
    assert page.fetch(["llm", "traffic", "--session", "wild-dromouse", "claude-7", "--request", "1", "--json"],
                      "ct1")[0] == document
    page.stop()
    page.deleteLater()
