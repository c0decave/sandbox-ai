"""Hotfix 0.2.90 (the user, 2026-12-28): "we need an info / warning / error when a sandbox is orphaned or dies, I only
ever notice by chance" - "and then it must be clear why and what the problem was, so that it does not happen again";
"in Sessions, a right click on the host name: start a shell on the host - in Terminals".

A start seen orphaned (at once, or at the app's first look) is an error notice - shown whatever the notification
setting says - with what ended its supervisor, when and what to do (sandbox-ai list --json "orphaned_cause"), and
Stop, Resume and its supervisor log at hand; its row says why in the error colour, its tabs too. A host's row has
"Shell on HOST": a shell of yours there (this machine's, or over SSH), a tab of the Terminals page."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, host_shell, ui, ui_shell, why_view  # noqa: E402
from sandbox_ai_app.start_tree import ID_ROLE, id_host, KIND_ROLE  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the isolated home and window of the UI tests

CAUSE = {"run": "codex-lost1", "cause": "signal", "words": "its supervisor got a signal",
         "evidence": "the supervisor got SIGTERM; its parent: plasmashell (PID 1234)", "when": "2026-12-28T20:05:00Z",
         "help": "a session ends with sandbox-ai stop lost: never kill its supervisor. Save your work in it, then: "
                 "sandbox-ai stop lost, then: sandbox-ai resume lost", "log": []}


def orphan(name="lost", run="codex-lost1", host="local", cause=CAUSE):
    return backend.Instance("session", f"session:{name}", name, run=run, session=name, agent="codex",
                            state="orphaned", host=host,
                            record={"kind": "session", "state": "orphaned", "attachable": True, "run": run,
                                    "orphaned_cause": {**cause, "run": run},
                                    "orphaned_why": "its supervisor ended at 2026-12-28 20:05 UTC: ..."})


def running(name="lost", run="codex-lost1"):
    return backend.Instance("session", f"session:{name}", name, run=run, session=name, agent="codex",
                            state="running", record={"kind": "session", "state": "running"})


def test_the_notice_says_why_when_and_what_to_do_error_first():
    found = why_view.orphan_notice("local", "lost", orphan().record)
    assert found["title"] == "lost runs without its supervisor: its supervisor got a signal"
    lines = found["text"].splitlines()
    assert lines[0].startswith("the supervisor got SIGTERM; its parent: plasmashell")
    assert lines[1].startswith("Since ") and lines[2].startswith("What to do: a session ends with sandbox-ai stop")
    older = why_view.orphan_notice("h1", "lost", {"orphaned_why": "its supervisor is gone"})  # (an older host)
    assert older["title"] == "lost runs without its supervisor" and older["text"] == "its supervisor is gone"


@pytest.fixture
def page(window, monkeypatch):  # noqa: F811
    window.build_pages()
    one = window.sandboxes
    monkeypatch.setattr(one, "stale", lambda instance: None, raising=False)
    return one


def test_an_orphan_is_told_at_once_as_an_error_with_stop_resume_and_its_log(window, page, monkeypatch):  # noqa: F811
    told, acted = [], []
    monkeypatch.setattr(window, "notify", lambda title, text, level="warning", action=None, always=False:
                        told.append((title, text, level, always, action)))
    monkeypatch.setattr(page, "session", lambda action, instance=None: acted.append((action, instance.name)))
    monkeypatch.setattr(page, "open_run_log", lambda instance, which: acted.append((which, instance.name)))
    ui.log_instance_changes(page, "local", [running()])
    assert told == []
    lost = orphan()
    page.instances = {lost.key: lost}
    ui.log_instance_changes(page, "local", [lost])
    assert len(told) == 1, told
    title, text, level, always, action = told[0]
    assert level == "error" and always is True and "plasmashell" in text and title.startswith("lost runs without")
    assert [label for label, _ in action] == ["Stop", "Resume", "Show log"]
    for _, callback in action:
        callback()
    assert acted == [("stop", "lost"), ("resume", "lost"), ("supervisor", "lost")]
    ui.log_instance_changes(page, "local", [lost])  # (seen again: told once)
    ui.log_instance_changes(page, "local", [running(run="codex-lost2")])
    ui.log_instance_changes(page, "local", [orphan(run="codex-lost2")])  # its next run orphaned too: told again
    assert len(told) == 2


def test_an_orphan_already_there_at_the_first_look_is_told(window, page, monkeypatch):  # noqa: F811
    told = []
    monkeypatch.setattr(window, "notify", lambda title, text, level="warning", action=None, always=False:
                        told.append(title))
    ui.log_instance_changes(page, "local", [orphan()])
    assert told == ["lost runs without its supervisor: its supervisor got a signal"]


def test_it_shows_with_the_notification_setting_off(window, monkeypatch):  # noqa: F811
    shown = []
    monkeypatch.setattr(backend, "setting", lambda key: False if key == "notifications" else backend.DEFAULTS.get(key)
                        if hasattr(backend, "DEFAULTS") else None)
    monkeypatch.setattr(window.notifier, "show", lambda level, title, text, **kw: shown.append((level, title)))
    assert window.notify("plain", "x") is None and shown == []
    window.notify("lost runs without its supervisor", "x", level="error", always=True)
    assert shown == [("error", "lost runs without its supervisor")]


def test_its_row_and_its_tab_say_why_in_the_error_colour(page):
    row = page.start_row(orphan())
    assert "its supervisor got a signal" in row["cells"][6] and row["color"] == "bad", row
    assert "plasmashell" in row["tip"] and "What to do:" in row["tip"], row["tip"]
    entry = ui_shell.instance_entry(orphan())
    assert "plasmashell" in entry["problem"] and ui_shell.STATE_COLORS["orphaned"] == "bad"


def host_item(page, host):
    page.instances = {i.key: i for i in [orphan(host=host)]}
    if host != "local":
        page.remote = {host: list(page.instances.values())}
    page.show_instances()
    item = next(item for item in page.table.every_item() if item.data(0, KIND_ROLE) == "host"
                and id_host(item.data(0, ID_ROLE)) == host)
    page.table.setCurrentItem(item)
    item.setSelected(True)
    return item


@pytest.mark.parametrize("host", ["local", "devbox"])
def test_a_hosts_row_has_shell_on_host_a_tab_of_terminals(window, page, monkeypatch, host):  # noqa: F811
    host_item(page, host)
    entries = page.table_menu_entries()
    first = next(entry for entry in entries if isinstance(entry, tuple))
    shown = "this machine" if host == "local" else host
    assert first[0] == f"Shell on {shown}" and first[1] is True, first
    opened = []
    terminals = window.terminals
    monkeypatch.setattr(host_shell, "remote_argv", lambda hosts, name, where: ["ssh", "-tt", name, "sh"])
    monkeypatch.setattr(terminals, "open", lambda argv, title, cwd=None, done=None, **kw: opened.append(
        (argv, title, cwd)))
    first[3]()
    assert len(opened) == 1, opened
    argv, title, cwd = opened[0]
    if host == "local":
        assert argv == host_shell.local_argv() and cwd and "Host shell" in title
    else:
        assert argv == ["ssh", "-tt", "devbox", "sh"] and title.startswith("devbox: Host shell")
