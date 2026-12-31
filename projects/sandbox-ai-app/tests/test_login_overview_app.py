"""Every login in the app (user 2026-12-30: "login claude zeigt nicht alles an ... auf remote erweitern mit flag"): the
Credentials page's Agent logins tab lists every login of every agent of the host chosen (sandbox-ai login --status
--json there), with Every host: of every host (--all-hosts, asked here) - a host that did not answer says why, an
older one gets its update named (NoticeLabel offers it beside the line). The agents' list of a host reads that host's
JSON first: its lines are a table now."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, widgets  # noqa: E402
from sandbox_ai_app import login_overview_view as V  # noqa: E402

ROWS = [
    {"agent": "claude", "where": "central", "account": "team@example.com", "kind": "subscription",
     "expires": "2999-01-01T00:00:00Z", "refresh_expires": "2999-02-01T00:00:00Z", "fingerprint": "1a2b3c4d",
     "use": "in use", "by": "new starts"},
    {"agent": "claude", "where": "host", "account": "me@example.com", "kind": "subscription", "fingerprint": "00ff00ff",
     "use": "shadowed", "by": "the central login wins"},
    {"agent": "claude", "where": "secret", "name": "ANTHROPIC_KEY", "kind": "api-key", "fingerprint": "abcdef01",
     "use": "on request", "how": "--api-key api.anthropic.com=ANTHROPIC_API_KEY=ANTHROPIC_KEY"},
    {"agent": "codex", "where": "host", "problem": "missing", "use": "-"},
]


class FakeSai:
    def __init__(self):
        self.calls = []

    def every_login(self, host="local", all_hosts=False):
        self.calls.append((host, all_hosts))
        if all_hosts:
            return {"hosts": [{"host": "local"}, {"host": "gone", "error": "ssh: Connection refused",
                                                  "code": "unreachable"}, {"host": "nas", "older": True}],
                    "logins": [{**row, "host": "local"} for row in ROWS] + [{**ROWS[0], "host": "nas"}]}
        return {"logins": json.loads(json.dumps(ROWS))}


@pytest.fixture
def box(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    view = V.EveryLoginBox(FakeSai())
    yield view
    widgets.ThreadCall.wait_all(30)
    view.deleteLater()


def cells(table, login_column=None):
    """The rows' texts; the Login column (2) of the every-login list only while it is shown."""
    skip = {2} if login_column is not None and table.isColumnHidden(login_column) else set()
    return [[table.item(r, c).text() if table.item(r, c) else "" for c in range(table.columnCount()) if c not in skip]
            for r in range(table.rowCount())]


def settle(view):
    widgets.ThreadCall.wait_all(30)
    for _ in range(50):
        QtWidgets.QApplication.processEvents()


def test_every_login_of_the_host_chosen_and_of_every_host(box):
    box.set_host("ct1")
    settle(box)
    assert box.sai.calls[-1] == ("ct1", False)
    shown = cells(box.list, 2)
    assert box.list.isColumnHidden(0)
    assert shown[0][1:4] == ["claude", "central", "team@example.com"] and shown[0][7] == "in use: new starts"
    assert shown[1][7] == "shadowed: the central login wins" and shown[2][2] == "secret ANTHROPIC_KEY"
    assert shown[2][7].startswith("on request: --api-key") and shown[3][5] == "no login"
    assert shown[0][5].endswith("d") and "renew" in shown[0][5]
    box.every.setChecked(True)
    settle(box)
    assert box.sai.calls[-1] == ("local", True) and not box.list.isColumnHidden(0)
    assert [row[0] for row in cells(box.list, 2)] == ["local"] * 4 + ["nas"]
    said = box.message.text()
    assert "gone did not answer: ssh: Connection refused" in said
    assert "sandbox-ai hosts update nas" in said, "the update is offered beside it (NoticeLabel)"


def test_a_hosts_agents_are_read_from_its_json_and_every_login_marks_an_older_one():
    class Sai:
        LOGIN_LINE = backend.SandboxAI.LOGIN_LINE
        host_login_status = backend.SandboxAI.host_login_status
        every_login = backend.SandboxAI.every_login

        def __init__(self, answers):
            self.answers, self.asked = answers, []

        def host_run(self, name, *args, timeout=120):
            self.asked.append(args)
            return self.answers[args]

        def checkpoint_json(self, host, *args, timeout=120):
            self.asked.append((host, *args))
            return json.loads(self.answers[args][1])

    agents = {"agents": {"claude": {"where": "store", "problem": None, "source": "/home/alice/a"},
                         "codex": {"where": "host", "problem": "missing", "source": "/home/alice/b"}}}
    sai = Sai({("login", "--status", "--json"): (0, json.dumps(agents), "")})
    assert sai.host_login_status("nas") == [("claude", "store", None, "/home/alice/a"),
                                            ("codex", "host", "missing", "/home/alice/b")]
    assert sai.asked == [("login", "--status", "--json")], "its table is never parsed"
    # an older sandbox-ai: no --json answer of that form, its lines as before
    older = Sai({("login", "--status", "--json"): (2, "", "usage: unrecognized arguments: --json"),
                 ("login", "--status"): (0, "claude    login store  logged in  (/home/alice/a)\n", "")})
    assert older.host_login_status("nas") == [("claude", "store", None, "/home/alice/a")]
    assert sai.every_login("nas") == {**agents, "logins": [], "older": True}


# -- the l4mp3 case in the app: a token in the session's ~/.claude/settings.json wins over its login file --

def test_a_token_that_wins_over_a_sessions_login_is_named_and_taken_out_after_asking(qapp, wait, monkeypatch):
    from sandbox_ai_app import session_logins_view as S
    shadow = {"variable": "CLAUDE_CODE_OAUTH_TOKEN", "file": "~/.claude/settings.json", "line": None, "real": True}
    sessions = {"sessions": [
        {"name": "l4mp3", "id": "l4mp3", "agent": "claude", "state": "running", "source": "host", "login": True,
         "problem": None, "info": None, "shares_central": True, "shadows": [shadow]},
        {"name": "web", "id": "web", "agent": "claude", "state": "stopped", "source": "host", "login": True,
         "problem": None, "info": None, "shares_central": True}],
        "central": {"claude": None}}

    class Sai:
        agents = ("claude",)

        def __init__(self):
            self.calls = []

        def session_logins(self, host="local"):
            self.calls.append(("session_logins", host))
            return json.loads(json.dumps(sessions))

        def unshadow_session_login(self, host, name, agent):
            self.calls.append(("unshadow", host, name, agent))
            return {"name": name, "removed": [shadow], "restarted": True, "notes": []}

    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    asked = []
    monkeypatch.setattr(S, "ask_first", lambda parent, action, title, text, accept: asked.append((action, text)) or True)
    view = S.SessionLoginsBox(Sai(), use=lambda *a: None)
    try:
        view.set_host("ct1")
        wait(lambda: view.list.rowCount() == 2)
        rows = {r[0]: r for r in cells(view.list)}
        assert rows["l4mp3"][3] == ("wins over its login file: CLAUDE_CODE_OAUTH_TOKEN from ~/.claude/settings.json"
                                    " · a real token, readable by the agent")
        for row in range(view.list.rowCount()):
            if view.list.item(row, 0).text() == "web":
                view.list.selectRow(row)
        assert view.unshadow_button.isHidden() and view.unshadow_button not in view.list.menu_entries()
        for row in range(view.list.rowCount()):
            if view.list.item(row, 0).text() == "l4mp3":
                view.list.selectRow(row)
        assert not view.unshadow_button.isHidden() and view.unshadow_button in view.list.menu_entries()
        assert view.unshadow()
        wait(lambda: ("unshadow", "ct1", "l4mp3", "claude") in view.sai.calls)
        assert asked[0][0] == "login-unshadow" and "CLAUDE_CODE_OAUTH_TOKEN" in asked[0][1] and "on ct1" in asked[0][1]
        assert "login-unshadow" in backend.NEEDS_CONFIRM
        wait(lambda: "Taken out of the HOME of l4mp3" in view.message.text())
    finally:
        widgets.ThreadCall.wait_all(30)
        view.deleteLater()


def test_the_backend_asks_the_host_to_take_it_out_and_start_the_agent_again():
    class Sai:
        unshadow_session_login = backend.SandboxAI.unshadow_session_login

        def __init__(self):
            self.asked = []

        def checkpoint_json(self, host, *args, timeout=120):
            self.asked.append((host, *args))
            return {"name": "l4mp3", "removed": [], "restarted": True, "notes": []}

    sai = Sai()
    assert sai.unshadow_session_login("nas", "l4mp3", "claude")["restarted"]
    assert sai.asked[0][:8] == ("nas", "login", "give", "l4mp3", "claude", "--unshadow", "--yes", "--restart")


def test_a_named_login_gets_the_login_column_and_the_login_switch_offers_it(box):
    named = [{**ROWS[0], "login": "work", "account": "work@example.com", "use": "on request", "how": "--login work", "by": None}]
    box.sai.every_login = lambda host="local", all_hosts=False: {"logins": json.loads(json.dumps(ROWS + named))}
    box.set_host("local")
    settle(box)
    assert not box.list.isColumnHidden(2)
    shown = cells(box.list)
    assert shown[-1][1:5] == ["claude", "work", "central", "work@example.com"] and shown[0][2] == "default"
    assert shown[-1][8] == "on request: --login work"
    from sandbox_ai_app import session_login_switch as W
    offered = W.choices([], "web", {}, None, ["work", "../x"])
    assert ("login:work", "the login work") in offered and not any("../x" in key for key, _ in offered)
    assert W.words_of("login:work") == ["--name=work"]


def test_a_macs_keychain_login_and_a_cloud_provider_are_named_in_words(qapp, monkeypatch):
    """Auth review R5: a Mac's own Claude login in the Keychain (sandbox-ai login --status says "keychain"), a session
    whose cloud provider wins (kind "cloud") - words, never the JSON's keys; German too."""
    from sandbox_ai_app import i18n
    rows = [{"agent": "claude", "where": "host", "problem": "keychain", "use": "-", "how": "sandbox-ai login claude",
             "by": "sandboxes cannot use it"},
            {"agent": "claude", "where": "session", "name": "web", "kind": "cloud", "use": "in use",
             "by": "this session: CLAUDE_CODE_USE_BEDROCK from ~/.bashrc (line 2)"}]
    sai = FakeSai()
    sai.every_login = lambda host="local", all_hosts=False: {"logins": json.loads(json.dumps(rows))}
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    view = V.EveryLoginBox(sai)
    try:
        view.set_host("local")
        settle(view)
        shown = cells(view.list, 2)
        assert shown[0][5] == "in the Keychain" and "sandbox-ai login claude" in shown[0][7]
        assert shown[1][4] == "cloud provider"
        before = i18n.language()
        try:
            for code, keychain, cloud in (("de", "im Schlüsselbund", "Cloud-Anbieter"), ("pl", "w pęku kluczy",
                                                                                       "dostawca chmury"),
                                          ("fi", "Avainnipussa", "pilvipalvelu")):
                i18n.set_language(code)
                assert (i18n.tr("in the Keychain"), i18n.tr("cloud provider")) == (keychain, cloud), code
        finally:
            i18n.set_language(before)
    finally:
        widgets.ThreadCall.wait_all(30)
        view.deleteLater()
