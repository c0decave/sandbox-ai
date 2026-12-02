"""Add a service… and Remove a service… for a running session (service_live_view.py), offscreen, against a stand-in
for sandbox-ai that records what it was asked (backend.host_run - this machine's and a host's alike): the session's
own --service values first, a free one checked by sandbox-ai, its answer shown as it said it, a restart it names
offered (asked first); the Sessions page's Add… and Remove… and the Operator's Services section."""
import json
from types import SimpleNamespace

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, operator_window as OW, service_live_view as SL, widgets  # noqa: E402

from test_live_mcp_ui import at_once, page_on, ran, sai, ui  # noqa: E402,F401 - shared fixtures

ADDED = {"ok": True, "start": "api", "name": "db", "container": "agent-session-api-service-db", "ports": [5432],
         "message": "api has the service db now (localhost:5432)."}


@pytest.fixture(autouse=True)
def answered_here(request, monkeypatch):
    if "ui" in request.fixturenames:
        module = request.getfixturevalue("ui")
        monkeypatch.setattr(SL, "ask_first", module.ask_first)
        monkeypatch.setattr(SL, "background", at_once)


def session(host="local", services=()):
    return backend.Instance("session", "session:api", "api", run="claude-1", session="api", state="running",
                            agent="claude", host=host, record={"services": list(services)})


def answer(data, status=0):
    return lambda host, args: (status, json.dumps(data), "")


def test_the_sessions_own_services_come_first_then_a_free_one(ui, sai, monkeypatch):
    instance = session(services=[{"name": "cache"}])
    page = page_on(ui, sai, monkeypatch, instance)
    page.update_buttons()
    assert page.run_named["add-service"].isEnabled() and page.run_named["remove-service"].isEnabled()
    monkeypatch.setattr(sai, "session_start", lambda ident: ("claude", [
        "--service", "cache:image=redis", "--service=db:image=postgres,port=5432"], []))
    assert SL.specs_of(sai, instance) == ["db:image=postgres,port=5432"], "the run has cache already"
    sai.answers[("service", "add")] = answer(ADDED)
    seen = []

    def pick(dialog):
        seen.append([dialog.spec.itemData(i) for i in range(dialog.spec.count())])
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(SL, "exec_dropped", pick)
    widgets.SHOWN.clear()
    page.add_service()
    assert seen == [["db:image=postgres,port=5432"]]
    assert ran(sai, "local", "service", "add") == ("local", "service", "add", "--json", "--", "api",
                                                   "db:image=postgres,port=5432")
    assert any("has the service db now" in text for _title, text, _ in widgets.SHOWN)
    page.add_service(spec="web:image=nginx,port=8080")
    assert ran(sai, "local", "service", "add")[-1] == "web:image=nginx,port=8080"


def test_a_refusal_is_said_and_a_named_restart_offered(ui, sai, monkeypatch):
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    tabs = []
    monkeypatch.setattr(page, "terminal", lambda argv, title, **kw: tabs.append(argv))
    sai.answers[("service", "add")] = answer({"ok": False, "code": "refused", "error": "--service db: no image "
                                                                                       "postgres of yours"}, 1)
    widgets.SHOWN.clear()
    page.add_service(spec="db:image=postgres")
    assert any("The service did not start: --service db: no image postgres" in text for _t, text, _ in widgets.SHOWN)
    sai.answers[("service", "add")] = answer({"ok": False, "code": "restart", "error": "api runs with Bubblewrap",
                                              "restart": ["resume", "api", "--restart", "--backend", "podman",
                                                          "--service", "db:image=redis"]}, 1)
    page.add_service(spec="db:image=redis")
    assert "needs a restart for" in ui.asked[-1][1] and "Its state is kept" in ui.asked[-1][1]
    assert ui.asked[-1][0] == "start-restart" and tabs and tabs[-1][-7:] == [
        "resume", "api", "--restart", "--backend", "podman", "--service", "db:image=redis"]


def test_remove_offers_the_ones_added_while_it_runs_and_on_a_host(ui, sai, monkeypatch):
    instance = session(host="ct1", services=[{"name": "cache"}, {"name": "db", "live": True}])
    page = page_on(ui, sai, monkeypatch, instance)
    sai.answers[("service", "remove")] = answer({"ok": True, "message": "api: the service db was stopped"})
    page.remove_service()
    assert ran(sai, "ct1", "service", "remove") == ("ct1", "service", "remove", "--json", "--", "api", "db")
    widgets.SHOWN.clear()
    page.remove_service(session(services=[{"name": "cache"}]))
    assert any("No service was added" in text for _t, text, _ in widgets.SHOWN)


def test_the_operator_has_a_services_section(ui, sai, monkeypatch, qapp):
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    called = []
    monkeypatch.setattr(page, "add_service", lambda inst: called.append(("add", inst)))
    monkeypatch.setattr(page, "remove_service", lambda inst: called.append(("remove", inst)))
    import inspect
    source = inspect.getsource(OW.OperatorWindow)
    assert 'section("services", N_("Services")' in source
    assert "self.main.sandboxes.add_service(self.instance)" in source
    assert "self.main.sandboxes.remove_service(self.instance)" in source
