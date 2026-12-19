"""The Stop question with what a start got during its run that its project file lacks (stop_keep, sandbox-ai keep):
read in the background first, a tick per item, the ticked ones saved before the stop - for one start, several, Stop
all, a stop asked already (a terminal tab's Close), on another host; the setting save (no question), nothing to save
(the question as before), a host that cannot save (said why), Cancel (nothing saved, nothing stopped)."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, stop_keep, widgets  # noqa: E402
from sandbox_ai_app.i18n import tr  # noqa: E402

from test_ui import env, window  # noqa: E402,F401 - the isolated home and the window of the UI tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def listing(name="web", setting="ask", can_save=True, items=None):
    items = items if items is not None else [
        {"id": "host:pypi.org", "kind": "host", "value": "pypi.org", "source": "net allow", "scope": None,
         "option": ["--allow-host", "pypi.org"], "ticked": True, "offered": True, "why": None, "session": False},
        {"id": "host:cdn.example", "kind": "host", "value": "cdn.example", "source": "approval", "scope": "once",
         "option": ["--allow-host", "cdn.example"], "ticked": False, "offered": True, "why": None, "session": False},
        {"id": "mcp:fetch", "kind": "mcp", "value": "fetch", "source": "mcp attach", "scope": None,
         "option": ["--mcp", "fetch"], "ticked": True, "offered": True, "why": None, "session": True},
        {"id": "mode:low", "kind": "mode", "value": "low", "source": "mode", "scope": None, "option": ["mode", "low"],
         "ticked": False, "offered": False, "why": "laxer than at its start (medium)", "session": False}]
    return {"start": name, "run": f"claude-{name}", "agent": "claude", "project": "/srv/app/.sandbox-ai.json",
            "new_file": False, "can_save": can_save, "why": None if can_save else "the policy keeps nothing",
            "mode": "medium", "setting": setting, "items": items, "notes": []}


class Host:
    """What the host ct1 answers: the list (sandbox-ai keep NAME --json), the save, the stop; RAN: every command."""

    def __init__(self, lists):
        self.lists, self.ran = lists, []

    def __call__(self, name, *args, timeout=120):
        self.ran.append((name, list(args)))
        if args[:1] == ("keep",) and "--json" in args and "--yes" not in args:
            found = self.lists.get(args[1])
            return (0, json.dumps(found), "") if found else (1, "", f"sandbox-ai keep: {args[1]} does not run")
        if args[:1] == ("keep",) and "--yes" in args:
            ids = [a[len("--only="):] for a in args if a.startswith("--only=")]
            return 0, json.dumps({"start": args[1], "project": "/srv/app/.sandbox-ai.json", "saved": ids,
                                  "added": ids, "new_file": False, "notes": []}), ""
        return 0, "", ""

    def commands(self):
        return [args for _, args in self.ran if args[:1] != ["--help"] and "--help" not in args]


def remote_starts(window, monkeypatch, wait, names, lists):
    page = window.sandboxes
    starts = [backend.Instance("session", backend.remote_key("ct1", name), name, run=f"claude-{name}", session=name,
                               agent="claude", state="running", host="ct1") for name in names]
    host = Host(lists)
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1"])
    monkeypatch.setattr(window.sai, "host_instances", lambda name, timeout=60: list(starts))
    monkeypatch.setattr(window.sai, "host_run", host)
    page.refresh_remote()
    assert wait(lambda: page.table.rowCount() == len(names), 15)
    return page, starts, host


def done(host, count=1):
    return lambda: sum(1 for args in host.commands() if args[:1] == ["stop"]) >= count


def test_one_start_its_list_in_the_stop_question_and_the_ticked_saved_before_it_stops(window, monkeypatch, wait):
    page, starts, host = remote_starts(window, monkeypatch, wait, ["web"], {"web": listing()})
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    widgets.SHOWN.clear()
    page.stop(starts[0])
    assert wait(done(host), 15)
    commands = host.commands()
    assert commands[0] == ["keep", "web", "--json"]  # read first, in the background
    assert commands[1] == ["keep", "web", "--yes", "--json", "--only=host:pypi.org", "--only=mcp:fetch"]
    assert commands[2][:2] == ["stop", "web"]  # saved before it stops; never the "once" approval
    assert len(widgets.SHOWN) == 1, "one question: the Stop question with its list"
    assert wait(lambda: not widgets.busy(page), 15)


def test_cancel_saves_nothing_and_stops_nothing(window, monkeypatch, wait):
    page, starts, host = remote_starts(window, monkeypatch, wait, ["web"], {"web": listing()})
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    page.stop(starts[0])
    assert wait(lambda: host.commands() and not widgets.busy(page), 15)
    assert host.commands() == [["keep", "web", "--json"]]


def test_the_setting_save_asks_only_the_stop_and_saves_the_ticked_ones(window, monkeypatch, wait):
    page, starts, host = remote_starts(window, monkeypatch, wait, ["web"], {"web": listing(setting="save")})
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    widgets.SHOWN.clear()
    asked = []
    monkeypatch.setattr(stop_keep, "ask", lambda *a, **k: asked.append(a) or pytest.fail("the list was asked"))
    page.stop(starts[0])
    assert wait(done(host), 15)
    assert ["keep", "web", "--yes", "--json", "--only=host:pypi.org", "--only=mcp:fetch"] in host.commands()
    assert asked == [] and len(widgets.SHOWN) == 1  # the plain Stop question


def test_nothing_to_save_is_the_stop_question_as_before(window, monkeypatch, wait):
    page, starts, host = remote_starts(window, monkeypatch, wait, ["web"], {"web": listing(items=[])})
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(stop_keep, "ask", lambda *a, **k: pytest.fail("asked with a list"))
    page.stop(starts[0])
    assert wait(done(host), 15)
    assert not any(args[:1] == ["keep"] and "--yes" in args for args in host.commands())


def test_an_older_host_without_the_command_stops_as_before(window, monkeypatch, wait):
    page, starts, host = remote_starts(window, monkeypatch, wait, ["web"], {})
    older = host.__call__

    def old(name, *args, timeout=120):
        if args[:1] == ("keep",):
            host.ran.append((name, list(args)))
            return 2, "", "sandbox-ai: invalid choice: 'keep'"
        return older(name, *args, timeout=timeout)
    monkeypatch.setattr(window.sai, "host_run", old)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page.stop(starts[0])
    assert wait(done(host), 15)
    assert host.commands()[-1][:2] == ["stop", "web"]


def test_a_stop_asked_already_still_asks_what_to_save(window, monkeypatch, wait):
    """A terminal tab's Close asked "stop the session?" already: only the list is asked then."""
    page, starts, host = remote_starts(window, monkeypatch, wait, ["web"], {"web": listing()})
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    widgets.SHOWN.clear()
    page.stop(starts[0], asked=True)
    assert wait(done(host), 15)
    assert len(widgets.SHOWN) == 1 and ["keep", "web", "--yes", "--json", "--only=host:pypi.org",
                                        "--only=mcp:fetch"] in host.commands()
    # nothing to save and asked already: no question at all
    host.lists["web"] = listing(items=[])
    widgets.SHOWN.clear()
    page.stop(starts[0], asked=True)
    assert wait(done(host, 2), 15)
    assert widgets.SHOWN == []


def test_several_selected_one_question_with_a_list_per_start(window, monkeypatch, wait):
    page, starts, host = remote_starts(window, monkeypatch, wait, ["web", "api"],
                                       {"web": listing("web"), "api": listing("api")})
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    widgets.SHOWN.clear()
    page.table.selectAll()
    page.stop()
    assert wait(done(host, 2), 20)
    saves = [args for args in host.commands() if args[:1] == ["keep"] and "--yes" in args]
    assert sorted(args[1] for args in saves) == ["api", "web"] and len(widgets.SHOWN) == 1


def test_stop_all_one_question_and_each_saved_before_its_hosts_stops(window, monkeypatch, wait):
    page, starts, host = remote_starts(window, monkeypatch, wait, ["web", "api"],
                                       {"web": listing("web"), "api": listing("api", items=[])})
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    widgets.SHOWN.clear()
    page.host_filter.setCurrentIndex(max(0, page.host_filter.findData("ct1")))
    page.stop_all()
    assert wait(lambda: any(args[:2] == ["stop", "--all"] for args in host.commands()), 20)
    commands = host.commands()
    save = commands.index(["keep", "web", "--yes", "--json", "--only=host:pypi.org", "--only=mcp:fetch"])
    assert save < commands.index(["stop", "--all", "--yes"])
    # One question; after the stop, Stop all says what each host said (its own message, no question). Waited for, so
    # that the count does not depend on whether the stop's answer came before the look (CI 12 of 0.2.84: it had).
    assert wait(lambda: len(widgets.SHOWN) >= 2, 20), widgets.SHOWN
    assert [text.startswith("Stop these 2 starts?") for _title, text, _details in widgets.SHOWN] == [True, False]
    assert widgets.SHOWN[1][1].startswith("ct1:"), widgets.SHOWN


def test_a_host_that_cannot_save_says_why_in_the_stop_question(window, monkeypatch, wait):
    page, starts, host = remote_starts(window, monkeypatch, wait, ["web"], {"web": listing(can_save=False)})
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    widgets.SHOWN.clear()
    page.stop(starts[0])
    assert wait(done(host), 15)
    assert "the policy keeps nothing" in widgets.SHOWN[0][1]
    assert not any(args[:1] == ["keep"] and "--yes" in args for args in host.commands())


def test_the_dialog_ticks_as_the_list_says_and_cancel_is_the_default(qapp):
    found = {("local", "web"): listing(), ("ct1", "api"): listing("api")}
    dialog = stop_keep.StopKeepDialog(None, tr("Stop all"), "Stop these 2 starts?", found)
    boxes = dict(dialog.boxes[("local", "web")])
    assert boxes["host:pypi.org"].isChecked() and not boxes["host:cdn.example"].isChecked()
    assert "mode:low" not in boxes  # never saved: listed with why, no tick box
    assert "also kept in the session" in boxes["mcp:fetch"].text()
    assert dialog.cancel_button.isDefault() and dialog.save_button.property("role") == "danger"
    boxes["host:cdn.example"].setChecked(True)
    assert dialog.chosen()[("local", "web")] == ["host:pypi.org", "host:cdn.example", "mcp:fetch"]
    texts = [w.text() for w in dialog.findChildren(QtWidgets.QLabel)]
    assert any("laxer than at its start" in t for t in texts) and any("On ct1" in t for t in texts)
    dialog.deleteLater()


def test_ask_first_with_lists_returns_what_to_save(monkeypatch):
    found = {("local", "web"): listing()}
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    answer = widgets.ask_first(None, "start-stop", "Stop", "Stop web?", "Stop", keep=found)
    assert isinstance(answer, stop_keep.StopAnswer) and answer.chosen == {("local", "web"): ["host:pypi.org",
                                                                                            "mcp:fetch"]}
    assert stop_keep.to_save(answer, found, ("local", "web")) == ["host:pypi.org", "mcp:fetch"]
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    assert widgets.ask_first(None, "start-stop", "Stop", "Stop web?", "Stop", keep=found) is False
    # Stop without saving
    assert stop_keep.to_save(stop_keep.StopAnswer({}), found, ("local", "web")) == []
    # a host whose setting is save: its ticked ones, asked or not; off: nothing
    assert stop_keep.to_save(True, {("local", "web"): listing(setting="save")}, ("local", "web")) == [
        "host:pypi.org", "mcp:fetch"]
    assert stop_keep.to_save(True, {("local", "web"): listing(setting="off")}, ("local", "web")) == []


def test_the_setting_is_one_key_for_app_cli_and_web_and_save_is_asked_first(window, monkeypatch):
    from sandbox_ai_app import settings
    assert window.sai.keep_at_stop_known() and window.sai.keep_at_stop() == "ask"
    dialog = settings.SettingsDialog(window.sai, window)
    combo = dialog.fields["keep_at_stop"]
    assert [combo.itemData(i) for i in range(combo.count())] == ["ask", "save", "off"]
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # "save without asking?" - no
    combo.setCurrentIndex(combo.findData("save"))
    assert window.sai.keep_at_stop() == "ask" and combo.currentData() == "ask"
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    combo.setCurrentIndex(combo.findData("save"))
    assert window.sai.keep_at_stop() == "save"
    combo.setCurrentIndex(combo.findData("off"))
    assert window.sai.keep_at_stop() == "off"
    combo.setCurrentIndex(combo.findData("ask"))
    assert "keep_at_stop" not in window.sai.sandbox_defaults()[0]  # the default: removed
    assert backend.needs_confirm("defaults-lower", {"old": {}, "new": {"keep_at_stop": "save"}})
    assert backend.needs_confirm("defaults-lower", {"old": {}, "new": {"keep_at_stop": "off"}}) is None
    dialog.deleteLater()


def test_checked_keep_list_keeps_only_its_shape():
    text = json.dumps({**listing(), "items": [
        *listing()["items"], {"id": "--egress-all-allow", "kind": "host", "offered": True},
        {"id": "bogus:x", "kind": "bogus"}, {"id": "host:\x1b[31mred", "kind": "host", "value": "\x1b[31mred",
                                             "offered": True, "ticked": True}]})
    data = backend.checked_keep_list(text)
    ids = [item["id"] for item in data["items"]]
    assert ids == ["host:pypi.org", "host:cdn.example", "mcp:fetch", "mode:low"]
    assert data["setting"] == "ask" and data["can_save"]
    with pytest.raises(ValueError):
        backend.checked_keep_list("not json")


# -- a team: the members' lists in the one Stop question, the file named once --

def team_answer(team="review"):
    claude = {**listing(f"{team}-claude"), "start": f"{team}-claude", "member": "claude"}
    codex = {**listing(f"{team}-codex", items=[listing()["items"][2]]), "start": f"{team}-codex", "member": "codex"}
    return {"team": team, "setting": "ask", "members": [claude, codex]}


def test_the_teams_page_stop_asks_with_each_members_list_and_saves_before_the_team_stops(qapp, tmp_path,
                                                                                         monkeypatch):
    from sandbox_ai_app import team_page
    import test_team_page as T
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "XDG_DATA_HOME", "XDG_CACHE_HOME", "HOME"):
        (tmp_path / name).mkdir()
        monkeypatch.setenv(name, str(tmp_path / name))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(team_page, "background", T.synchronous)
    monkeypatch.setattr(widgets, "background", T.synchronous)
    sai = backend.SandboxAI()
    asked = []
    answers = {("team", "list"): (0, "review   claude, codex   /srv/work\n", ""),
               ("team", "show", "--json", "--", "review"): (0, json.dumps(T.SHOW), ""),
               ("keep", "review", "--team", "--json"): (0, json.dumps(team_answer()), "")}

    def host_run(name, *args, timeout=120, input=None):
        asked.append(list(args))
        if args[:1] == ("keep",) and "--yes" in args:
            ids = [a[len("--only="):] for a in args if a.startswith("--only=")]
            return 0, json.dumps({"start": args[1], "project": "/srv/app/.sandbox-ai.json", "saved": ids,
                                  "added": ids, "new_file": False, "notes": []}), ""
        return answers.get(tuple(args), (0, "", ""))
    monkeypatch.setattr(sai, "hosts_supported", lambda: True)
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "local", "kind": "local"}])
    monkeypatch.setattr(sai, "host_run", host_run)
    shown = []
    monkeypatch.setattr(stop_keep, "ask", lambda parent, title, text, found: shown.append(found) or
                        stop_keep.StopAnswer({key: [i["id"] for i in stop_keep.offered(l) if i["ticked"]]
                                              for key, l in found.items()}))
    page = team_page.TeamPage(sai, lambda *a, **k: None)
    page.refresh()
    page.table.selectRow(0)
    page.stop()
    assert len(shown) == 1 and set(shown[0]) == {("local", "review-claude"), ("local", "review-codex")}
    commands = [a for a in asked if a[:1] in (["keep"], ["team"]) and a[1:2] != ["list"] and "show" not in a]
    assert commands == [["keep", "review", "--team", "--json"],
                        ["keep", "review-claude", "--yes", "--json", "--only=host:pypi.org", "--only=mcp:fetch"],
                        ["keep", "review-codex", "--yes", "--json", "--only=mcp:fetch"],
                        ["team", "stop", "--no-keep", "--", "review"]]
    # an older host (no keep): no list, the team stop as before
    answers[("keep", "review", "--team", "--json")] = (2, "", "sandbox-ai: invalid choice: 'keep'")
    asked.clear()
    shown.clear()
    page.stop()
    assert shown == [] and ["team", "stop", "--", "review"] in asked
    page.deleteLater()


def test_the_dialog_names_a_shared_file_once_and_the_members_below(qapp):
    found = {("local", "review-claude"): listing("review-claude"), ("local", "review-codex"): listing("review-codex")}
    dialog = stop_keep.StopKeepDialog(None, "Stop", "Stop the team?", found)
    texts = [w.text() for w in dialog.findChildren(QtWidgets.QLabel)]
    assert sum("/srv/app/.sandbox-ai.json" in t for t in texts) == 1
    assert "review-claude" in texts and "review-codex" in texts
    dialog.deleteLater()


def test_removing_a_member_asks_with_its_list_and_saves_before_it_stops(qapp, monkeypatch):
    from sandbox_ai_app import agents_live_view
    calls = []

    class Sai:
        def keep_list(self, host, name):
            calls.append(("list", host, name))
            return listing(name)

        def keep_at_stop(self):
            return "ask"

        def keep_save(self, host, name, ids):
            calls.append(("save", name, ids))
            return {"project": "/srv/app/.sandbox-ai.json", "saved": ids, "added": ids, "new_file": False,
                    "notes": []}

        def team_remove_member(self, host, team, member, delete_home=False, no_keep=False):
            calls.append(("remove", team, member, no_keep))
            return {"ok": True, "message": "removed"}
    page = QtWidgets.QWidget()
    page.sai = Sai()
    monkeypatch.setattr(agents_live_view, "background", lambda function, *args, done, **kw: done(function(*args), None))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(agents_live_view, "inform", lambda *a, **k: None)
    agents = agents_live_view.Agents(page)
    monkeypatch.setattr(agents, "refresh", lambda: None)
    agents.member_leave("ct1", {"name": "review", "sessions": {"codex": "review-codex"}}, "codex")
    assert calls == [("list", "ct1", "review-codex"), ("save", "review-codex", ["host:pypi.org", "mcp:fetch"]),
                     ("remove", "review", "codex", True)]
    page.deleteLater()
