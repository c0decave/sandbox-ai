"""Smaller local-only spots (dead-end audit r3 A15, left open in r4).

Statistics: with a host chosen its folder had to be typed ("Type a folder on HOST and press Enter."), this machine's
are listed. Now the project folders of the host's starts are listed and the first is read at once; typing stays.
Credentials: a secret or a login's secret kept on a HOST could be given to a sandbox on another host only from this
machine's store (the button was greyed with a host chosen). Now it is sent from that host (`secrets send NAME TARGET
--from HOST`), then given."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import credentials_page as C  # noqa: E402
from test_host_pages import answer, asked, choose, env, sai  # noqa: E402,F401

STARTS = [{"name": "web", "id": "s-1", "kind": "session", "state": "running", "workspace": "/srv/web", "agent": "claude"},
          {"name": "web-2", "id": "s-2", "kind": "session", "state": "stopped", "workspace": "/srv/web"},
          {"name": "api", "id": "s-3", "kind": "session", "state": "stopped", "workspace": "/srv/api"},
          {"name": "odd", "id": "s-4", "kind": "run", "state": "running", "workspace": "not/absolute"}]
LOGS = {"telemetry": {"requests": 7, "processes": 2, "model_calls": {"claude-x": 3}}, "tool_calls": {}}


def test_statistics_lists_the_project_folders_of_a_hosts_starts_and_reads_the_first(qapp, sai):  # noqa: F811
    from sandbox_ai_app.pages import StatisticsPage
    answer(sai, ["list", "--json"], STARTS)
    answer(sai, ["logs", "--project", "/srv/web", "--json"], LOGS)
    answer(sai, ["logs", "--project", "/srv/api", "--json"], {**LOGS, "telemetry": {**LOGS["telemetry"], "requests": 9}})
    page = StatisticsPage(sai)
    choose(page.hosts)
    assert [page.directory.itemText(i) for i in range(page.directory.count())] == ["/srv/web", "/srv/api"]
    assert page.directory.isEditable(), "another folder of that host can still be typed"
    assert page.project_folder.isChecked() and page.directory.currentText() == "/srv/web"
    assert ("logs", "--project", "/srv/web", "--json") in asked(sai)
    assert page.summary.text().startswith("7 HTTP requests"), "read at once: nothing to type"
    page.directory.setCurrentIndex(1)
    page.directory.activated.emit(1)
    assert asked(sai)[-1] == ("logs", "--project", "/srv/api", "--json") and page.summary.text().startswith("9 HTTP")
    page.deleteLater()


def test_statistics_of_a_host_without_starts_still_asks_for_a_folder(qapp, sai):  # noqa: F811
    from sandbox_ai_app.pages import StatisticsPage
    answer(sai, ["list", "--json"], [])
    page = StatisticsPage(sai)
    choose(page.hosts)
    assert page.directory.count() == 0 and not page.project_folder.isChecked()
    assert "Type a folder" in page.summary.text()
    page.deleteLater()


def test_a_folder_typed_meanwhile_is_not_replaced_by_the_list(qapp, sai, monkeypatch):  # noqa: F811
    from sandbox_ai_app import pages
    late = []
    monkeypatch.setattr(pages, "background", lambda function, *a, done, **k: late.append((function, a, done)))
    page = pages.StatisticsPage(sai)
    answer(sai, ["list", "--json"], STARTS)
    choose(page.hosts)
    page.directory.setEditText("/srv/logs")
    function, arguments, done = late[0]
    done(function(*arguments), None)
    assert page.directory.currentText() == "/srv/logs" and not page.project_folder.isChecked()
    assert page.directory.count() == 2, "listed all the same, to choose from"
    page.deleteLater()


# -- a secret a host keeps, for a sandbox on another host --

def test_the_far_give_is_offered_for_a_hosts_credentials_too(qapp):
    button = QtWidgets.QPushButton("Give to a sandbox on another host…")
    C.show_far(button, "ct1")
    assert button.isEnabled(), "it was greyed: for this machine's credentials only"
    C.show_far(button, "local")
    assert button.isEnabled()


def test_a_hosts_secret_is_sent_from_that_host(qapp, sai, monkeypatch):  # noqa: F811
    calls = []
    monkeypatch.setattr(sai, "call", lambda *a, **k: calls.append(a) or (0, "", ""))
    assert sai.send_secret("TOKEN", "ct2", source="ct1")[0] == 0
    assert calls == [("secrets", "send", "TOKEN", "ct2", "--yes", "--from", "ct1")]
    calls.clear()
    assert sai.send_secret("TOKEN", "local", source="ct1")[0] == 0, "a host's secret may go to this machine"
    assert calls == [("secrets", "send", "TOKEN", "local", "--yes", "--from", "ct1")]
    calls.clear()
    assert sai.send_secret("TOKEN", "ct1", source="ct1")[0] == 2 and not calls
    assert sai.send_secret("TOKEN", "local")[0] == 2 and not calls, "this machine's own stays where it is"
    assert sai.send_secret("TOKEN", "ct2")[0] == 0 and calls == [("secrets", "send", "TOKEN", "ct2", "--yes")]


def test_sending_a_hosts_secret_offers_the_other_hosts_and_this_machine(qapp, sai, monkeypatch):  # noqa: F811
    from sandbox_ai_app import widgets
    monkeypatch.setattr(sai, "remote_hosts", lambda: ["ct1", "ct2"])
    offered, sent, then = [], [], []

    class Dialog:
        def __init__(self, parent, hosts, secret):
            offered.append(list(hosts))

        def host(self):
            return "ct2"
    monkeypatch.setattr(C, "HostDialog", Dialog)
    monkeypatch.setattr(widgets, "exec_dropped", lambda dialog: QtWidgets.QDialog.DialogCode.Accepted)
    monkeypatch.setattr(sai, "send_secret", lambda name, host, replace=False, source=None:
                        sent.append((name, host, source)) or (0, "", ""))
    parent, message = QtWidgets.QWidget(), QtWidgets.QLabel()
    C.send_then(parent, sai, "TOKEN", message, None, then.append, origin="ct1")
    assert offered == [["local", "ct2"]], "every place but the one that keeps it"
    assert sent == [("TOKEN", "ct2", "ct1")] and then == ["ct2"]
    asked_first = [entry for entry in widgets.SHOWN if "TOKEN" in str(entry)]
    assert asked_first and "of ct1" in str(asked_first[-1]) and "of this machine" not in str(asked_first[-1])
    parent.deleteLater()
