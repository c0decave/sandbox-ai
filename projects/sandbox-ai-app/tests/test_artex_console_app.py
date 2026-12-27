"""ARTEX's console from the app (check of ARTEX out of the box, 2026-12-17): a start with --artex forwards ARTEX's
console to its host's 127.0.0.1 and chooses its password at every start, which only `sandbox-ai artex console` showed -
the app had no way to it but a terminal. The ARTEX row under a running start (the Sessions page) has "Open its
console…": its address, user and password from `sandbox-ai artex console START --json` on the start's host, in a
window to copy from, and on this computer the console opens in the desktop's browser."""
import json
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, i18n, session_components as SC, widgets  # noqa: E402

ARTEX_PART = {"kind": "artex", "name": "ARTEX", "state": "running", "fact": "", "detail": {"console":
              "sandbox-ai artex console"}, "option": ["--artex"], "how": "start",
              "container": "agent-codex-1-service-artex", "since": None, "why": "", "expected": True}
CONSOLE = {"run": "codex-1", "name": "lab", "url": "http://127.0.0.1:8788", "user": "ARTEX",
           "password": "pw-0123456789abcdef", "container": "agent-codex-1-service-artex"}


class FakeSai:
    def __init__(self, answer=None):
        self.answer, self.asked = answer or CONSOLE, []

    def artex_console(self, host, start):
        self.asked.append((host, start))
        if isinstance(self.answer, Exception):
            raise self.answer
        return dict(self.answer)


class Page(SC.SessionComponents):
    """The Sessions page's part with only what part_menu of the ARTEX row needs."""

    def __init__(self, sai, inst):
        self.sai, self.inst, self.refresh_button = sai, inst, "refresh"

    def component_at(self, item):
        return self.inst, ARTEX_PART

    def companion_at(self, item):
        return None


def instance(host="local"):
    return backend.Instance("session", "session:lab", "lab", run="codex-1", session="lab", state="running",
                            agent="codex", host=host)


def wait_for(qapp, condition, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def test_the_artex_row_offers_its_console_and_shows_its_password_and_opens_it_here(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    sai, opened = FakeSai(), []
    page = Page(sai, instance())
    entries = [entry for entry in page.part_menu(object()) if entry and not isinstance(entry, str)]
    assert [entry[0] for entry in entries] == ["Show on the Board", "Open its console…"]
    entry = entries[1]
    assert entry[1] is True
    monkeypatch.setattr(page, "open_artex_console", lambda inst, opener=None: Page.open_artex_console(
        page, inst, opener=opened.append))
    entries = [e for e in page.part_menu(object()) if e and not isinstance(e, str)]
    entries[1][3]()
    assert wait_for(qapp, lambda: widgets.SHOWN), "a window with the console's address, user and password"
    assert sai.asked == [("local", "codex-1")], "asked of the start's run on its host"
    title, text = widgets.SHOWN[-1][0], widgets.SHOWN[-1][1]
    assert title == "ARTEX's console: codex-1"
    assert "Address: http://127.0.0.1:8788" in text and "User: ARTEX" in text
    assert "Password: pw-0123456789abcdef" in text and "opens in your browser" in text
    assert opened == ["http://127.0.0.1:8788"], "on this computer it opens in the desktop's browser"


class Tunnel:
    """A tunnel the app holds (backend.LlmTunnel): its local port, its process alive until closed."""

    def __init__(self, port):
        self.port, self.closed = port, False
        self.process = self

    def poll(self):
        return 0 if self.closed else None

    def close(self):
        self.closed = True


def test_on_another_host_the_app_makes_the_tunnel_and_opens_the_console_here(qapp, monkeypatch):
    """User 2026-12-25 (ARTEX, customer priority): no `ssh -N -L ...` / `hosts run --artex-tunnel` to copy - the app
    makes the SSH tunnel to the host's 127.0.0.1:PORT itself, holds it, and opens the console through it."""
    from sandbox_ai_app import artex_open
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(artex_open, "TUNNELS", {})
    sai, opened, tunnels = FakeSai(), [], []
    sai.open_artex_tunnel = lambda host, port: tunnels.append((host, port)) or Tunnel(18788)
    page = Page(sai, instance(host="lab-box"))
    page.open_artex_console(page.inst, opener=opened.append)
    assert wait_for(qapp, lambda: widgets.SHOWN)
    assert sai.asked == [("lab-box", "lab")] and tunnels == [("lab-box", 8788)]
    assert opened == ["http://127.0.0.1:18788"], "opened here, through the tunnel"
    text = widgets.SHOWN[-1][1]
    assert "Address: http://127.0.0.1:18788" in text and "Password: pw-0123456789abcdef" in text
    assert "lab-box" in text and "ssh " not in text and "hosts run" not in text, text
    widgets.SHOWN.clear()
    page.open_artex_console(page.inst, opener=opened.append)
    assert wait_for(qapp, lambda: widgets.SHOWN)
    assert tunnels == [("lab-box", 8788)], "the tunnel that holds is used again"
    artex_open.close_all()
    assert artex_open.TUNNELS == {}


def test_a_tunnel_that_cannot_be_made_is_said_and_nothing_opens(qapp, monkeypatch):
    from sandbox_ai_app import artex_open
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(artex_open, "TUNNELS", {})
    sai, opened = FakeSai(), []

    def refused(host, port):
        raise ValueError("ssh: connect to host lab-box port 22: Connection refused")
    sai.open_artex_tunnel = refused
    page = Page(sai, instance(host="lab-box"))
    page.open_artex_console(page.inst, opener=opened.append)
    assert wait_for(qapp, lambda: widgets.SHOWN)
    title, text = widgets.SHOWN[-1][0], widgets.SHOWN[-1][1]
    assert title == "ARTEX's console" and "Connection refused" in text and "pw-0123" not in text
    assert opened == []


def test_no_console_yet_is_said_in_sandbox_ai_s_words(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    said = "sandbox-ai artex: no running start with ARTEX's console named codex-1 (start one with --artex)"
    page = Page(FakeSai(ValueError(said)), instance())
    page.open_artex_console(page.inst, opener=lambda url: pytest.fail("nothing to open"))
    assert wait_for(qapp, lambda: widgets.SHOWN)
    assert said in widgets.SHOWN[-1][1]


def test_the_backend_asks_artex_console_json_on_the_host_and_takes_only_a_console(monkeypatch):
    sai = backend.SandboxAI()
    calls = []

    def host_run(host, *args, timeout=120, input=None, limit=None):
        calls.append((host, args))
        return answer[0]
    monkeypatch.setattr(sai, "host_run", host_run)
    answer = [(0, json.dumps(CONSOLE), "")]
    assert sai.artex_console("local", "codex-1") == CONSOLE
    assert calls == [("local", ("artex", "console", "codex-1", "--json"))]
    answer[0] = (1, "", "sandbox-ai artex: no running start with ARTEX's console named x (start one with --artex)")
    with pytest.raises(ValueError, match="no running start with ARTEX's console"):
        sai.artex_console("local", "x")
    for document in ({**CONSOLE, "url": "http://10.0.0.5:8787"}, {**CONSOLE, "password": ""}, [],
                     [{**CONSOLE, "run": "codex-2", "name": "codex-1"}, {**CONSOLE, "run": "codex-3", "name": "codex-1"}],
                     "not json"):
        answer[0] = (0, document if isinstance(document, str) else json.dumps(document), "")
        with pytest.raises(ValueError) as caught:
            sai.artex_console("local", "codex-1")
        assert "pw-0123456789abcdef" not in str(caught.value), "never the password in a message"
    with pytest.raises(ValueError):
        sai.artex_console("local", "../x")


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_its_words_in_every_language(language):
    i18n.set_language(language)
    try:
        for key, values in (("Open its console…", {}), ("ARTEX's console: {run}", {"run": "x"}),
                            ("Address: {url}", {"url": "x"}), ("User: {user}", {"user": "x"}),
                            ("Password: {password}", {"password": "x"})):
            assert i18n.tr(key, **values) != key.format(**values), (language, key)
        text = SC.artex_console_text(CONSOLE, "lab-box")
        assert "pw-0123456789abcdef" in text and "lab-box" in text and "ssh " not in text, (language, text)
    finally:
        i18n.set_language("en")


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
def test_the_window_says_where_its_data_is_kept_and_how_to_back_it_up(language):
    """ARTEX's results stay with the session by default (0.2.84: "wir brauchen artex mit persistenten sessions"): the
    window names the session's volume and the command that backs it up, or says the data is new at every start; an
    older sandbox-ai's answer (no "data") says nothing of it."""
    i18n.set_language(language)
    try:
        kept = SC.artex_console_text({**CONSOLE, "data": "session", "volume": "sandbox-ai-svc-lab_artex-0"})
        assert "sandbox-ai-svc-lab_artex-0" in kept, kept
        assert "podman volume export sandbox-ai-svc-lab_artex-0 --output artex-data.tar" in kept, kept
        fresh = SC.artex_console_text({**CONSOLE, "data": "fresh", "volume": None})
        assert "podman volume" not in fresh and fresh != SC.artex_console_text(CONSOLE), fresh
        if language != "en":
            assert i18n.tr("Its data is new at every start (gone with the run).") != \
                "Its data is new at every start (gone with the run)."
    finally:
        i18n.set_language("en")


def test_a_session_s_delete_asks_whether_artex_s_data_goes_too(monkeypatch):
    """The human (0.2.84): deleting a session never removes ARTEX's data (its findings) silently. For a session with
    ARTEX (sandbox-ai list: "artex") the app asks after the delete's own question - keep is the default button -, and
    only a yes adds --artex-data delete to the delete (else the host keeps it: sandbox-ai artex data lists it)."""
    from sandbox_ai_app import ui_sessions_actions as UA
    asked = []

    from sandbox_ai_app import ui

    def ask_first(parent, action, title, text, accept, reject=None, **kwargs):
        asked.append((action, title, text, accept, reject))
        return answer[0]
    monkeypatch.setattr(ui, "ask_first", ask_first)
    answer = [False]
    assert UA.ask_artex_data(None, ["lab"]) == []
    action, title, text, accept, reject = asked[-1]
    assert action == "artex-data-delete" and reject == "Keep ARTEX's data" and accept == "Delete ARTEX's data too"
    assert backend.needs_confirm("artex-data-delete"), "always asked (Cancel - keep - the default), whatever is set"
    assert "lab" in text and "sandbox-ai artex data" in text and "podman volume export" in text
    answer[0] = True
    assert UA.ask_artex_data(None, ["lab"]) == ["--artex-data", "delete"]
    Instance = backend.Instance
    assert UA.has_artex(Instance("session", "lab", "lab", record={"artex": True}))
    assert not UA.has_artex(Instance("session", "x", "x", record={})), "an older host's listing: not asked"
    i18n.set_language("de")
    try:
        assert i18n.tr("Keep ARTEX's data") != "Keep ARTEX's data"
    finally:
        i18n.set_language("en")


def test_a_list_from_an_older_or_newer_sandbox_ai_is_taken_never_shown_raw(monkeypatch):
    """Review round 1 of 0.2.84 (finding 8): `artex console RUN --json` of an older sandbox-ai printed a list when
    several starts matched RUN; the app showed that raw JSON - with every password - in its warning. A list now: the
    one entry of the start asked for, or an error naming the runs, never the answer itself."""
    sai = backend.SandboxAI()
    other = {**CONSOLE, "run": "codex-2", "name": "lab", "password": "pw-other-0123456789"}
    answers = [(0, json.dumps([CONSOLE]), "")]
    monkeypatch.setattr(sai, "host_run", lambda host, *args, **kwargs: answers[0])
    assert sai.artex_console("lab-box", "codex-1") == CONSOLE, "an older host's list of one: its console"
    answers[0] = (0, json.dumps([CONSOLE, other]), "")
    assert sai.artex_console("lab-box", "codex-2") == other, "the one whose run was asked for"
    with pytest.raises(ValueError) as caught:
        sai.artex_console("lab-box", "lab")
    said = str(caught.value)
    assert "codex-1" in said and "codex-2" in said and "pw-" not in said, said
    answers[0] = (2, "", "sandbox-ai artex: error: several starts are named lab; name one by its run: codex-1, codex-2")
    with pytest.raises(ValueError, match="name one by its run"):
        sai.artex_console("lab-box", "lab")
    answers[0] = (1, json.dumps(CONSOLE), "")  # (a failure that printed JSON anyway: never shown)
    with pytest.raises(ValueError) as caught:
        sai.artex_console("lab-box", "codex-1")
    assert "pw-" not in str(caught.value)


def test_the_warning_never_shows_a_secret_of_the_answer(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    shown = []
    monkeypatch.setattr(widgets, "warn", lambda parent, title, text, *a, **k: shown.append(text))
    page = Page(FakeSai(ValueError('[{"password": "pw-0123456789abcdef"}]')), instance())
    page.open_artex_console(page.inst, opener=lambda url: pytest.fail("nothing to open"))
    assert wait_for(qapp, lambda: shown)
    assert "pw-0123456789abcdef" not in shown[-1], shown


def test_r4_1_an_ended_artex_is_an_error_and_its_console_never_opens(qapp, monkeypatch):
    """Review round 4 of 0.2.84, finding 1: an ARTEX that ended looked usable - the window showed its address and
    password and the browser opened a dead address. sandbox-ai says it (exit status 1, the error first); an older
    host's answer with "state": "ended" is an error too; the part row of an ended ARTEX offers no console."""
    sai = backend.SandboxAI()
    ended = {**CONSOLE, "state": "ended", "exit": 69, "log": "/logs/service-artex-codex-1.log"}
    answers = [(0, json.dumps(ended), "")]
    monkeypatch.setattr(sai, "host_run", lambda host, *args, **kwargs: answers[0])
    with pytest.raises(ValueError) as caught:
        sai.artex_console("local", "codex-1")
    said = str(caught.value)
    assert said.startswith("error:") and "ARTEX ended (exit 69" in said and "/logs/service-artex-codex-1.log" in said
    assert "restart the session" in said and "pw-" not in said, said
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    warned = []
    monkeypatch.setattr(widgets, "warn", lambda parent, title, text, *a, **k: warned.append(text))
    page = Page(FakeSai(ValueError(said)), instance())
    page.open_artex_console(page.inst, opener=lambda url: pytest.fail("never a dead address opened"))
    assert wait_for(qapp, lambda: warned) and warned[-1].startswith("error:"), warned
    gone = {**ARTEX_PART, "state": "not running", "why": "ARTEX ended (exit 69)"}
    monkeypatch.setattr(page, "component_at", lambda item: (page.inst, gone))
    entry = [e for e in page.part_menu(object()) if e and not isinstance(e, str)][1]
    assert entry[0] == "Open its console…" and entry[1] is False and "ARTEX ended" in entry[2], entry


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
def test_r4_10_the_part_row_names_its_console_s_port_on_its_host(language):
    """Review round 4 of 0.2.84, finding 10: ARTEX's row said "its console on this sandbox's loopback"; it is on its
    host's 127.0.0.1 (this computer's, or the remote host's), at the port its forward took."""
    i18n.set_language(language)
    try:
        item = {**ARTEX_PART, "detail": {**ARTEX_PART["detail"], "port": "8790"}}
        here = SC.row_fields("local", item)["cells"][2]
        there = SC.row_fields("lab-box", item)["cells"][2]
        assert "127.0.0.1:8790" in here and "127.0.0.1:8790" in there and "lab-box" in there, (here, there)
        assert here != there
        unknown = SC.row_fields("local", ARTEX_PART)["cells"][2]
        assert "127.0.0.1" in unknown and "8790" not in unknown, unknown
        if language == "en":
            assert here == "its console on this computer's 127.0.0.1:8790"
        else:
            assert "loopback" not in here.lower() and "computer" not in here, here
    finally:
        i18n.set_language("en")


def test_r4_6_the_backend_takes_the_command_from_sandbox_ai_s_hosts(monkeypatch):
    sai = backend.SandboxAI()
    hosts = type("Hosts", (), {})()
    hosts.artex_ssh_hint = lambda name, port: f"ssh -N -L {port}:127.0.0.1:{port} tester@192.0.2.10"
    monkeypatch.setattr(sai, "module", lambda name: hosts)
    assert sai.artex_ssh_hint("lab-box", 8790) == "ssh -N -L 8790:127.0.0.1:8790 tester@192.0.2.10"
    hosts.artex_ssh_hint = lambda name, port: f"ssh -N -L {port}:127.0.0.1:{port} USER@ADDRESS"
    assert sai.artex_ssh_hint("unknown", 8790) is None, "a host sandbox-ai does not know: no command"
    hosts.artex_ssh_hint = lambda name, port: 1 / 0
    assert sai.artex_ssh_hint("lab-box", 8790) is None
    del hosts.artex_ssh_hint
    assert sai.artex_ssh_hint("lab-box", 8790) is None, "an older sandbox-ai"


def test_r4_10_the_german_words_of_artex_are_right_and_artex_is_always_neuter():
    """Review round 4 of 0.2.84, finding 10: "Behalten listet sie ..." read wrong, "(mit dem Lauf fort)" is not German
    for "gone with the run", and ARTEX was "she" in one text ("ihre Konsole") and "it" in the next ("seine Konsole")."""
    i18n.set_language("de")
    try:
        kept = i18n.tr("ARTEX's data (its findings) of these sessions is kept unless you delete it too. Kept, "
                       "sandbox-ai artex data lists it; back it up with: podman volume export VOLUME --output "
                       "artex-data.tar")
        assert "Behaltene Daten listet sandbox-ai artex data auf" in kept, kept
        assert "(gehen mit dem Lauf verloren)" in i18n.tr("Its data is new at every start (gone with the run).")
        for key in ("ARTEX, an AI penetration-testing platform, in its own container beside the agent (Podman), on "
                    "the agent's network: its targets only what the allow-list opens; its console on this "
                    "computer's 127.0.0.1 (sandbox-ai artex console)",
                    "ARTEX's own agents run shell commands, scanners and a browser without asking; its targets are "
                    "only what the allow-list opens"):
            said = i18n.tr(key)
            assert "ihre Ziele" not in said and "ihre Konsole" not in said and "seine Ziele" in said, said
    finally:
        i18n.set_language("en")


def test_the_backend_tunnel_is_ssh_with_the_hosts_settings_and_waits_until_it_answers(monkeypatch, tmp_path):
    import subprocess
    sai = backend.SandboxAI()
    hosts = sai.module("hosts")
    monkeypatch.setattr(hosts, "load", lambda *a, **k: {"lab-box": {"ssh": "me@lab.example", "port": 2222}})
    monkeypatch.setattr(hosts, "known_hosts_file", lambda: tmp_path / "known_hosts")
    started = []

    class Process:
        pid, returncode = 999999, None

        def __init__(self):
            import io
            self.stdout, self.stderr = None, io.BytesIO()  # (stdout DEVNULL: live on the Mac, close() met None)

        def poll(self):
            return self.returncode

        def wait(self, timeout=None):
            return 0

    def popen(argv, **kwargs):
        started.append(argv)
        return Process()
    monkeypatch.setattr(backend.subprocess, "Popen", popen)
    monkeypatch.setattr(backend.os, "killpg", lambda *a: None)
    tries = []
    tunnel = sai.open_artex_tunnel("lab-box", 8788, connect=lambda: tries.append(1) if len(tries) >= 2 else (
        tries.append(1), (_ for _ in ()).throw(OSError("not yet")))[1])
    argv = started[0]
    assert argv[0] == "ssh" and "-N" in argv and "ExitOnForwardFailure=yes" in argv and argv[-1] == "me@lab.example"
    assert f"127.0.0.1:{tunnel.port}:127.0.0.1:8788" in argv and "2222" in argv and len(tries) == 3
    tunnel.close()
    with pytest.raises(ValueError):
        sai.open_artex_tunnel("local", 8788)
    with pytest.raises(ValueError):
        sai.open_artex_tunnel("nohost", 8788)
    del subprocess


def test_an_artex_tunnel_begun_while_the_app_closes_is_ended_not_left_behind(monkeypatch, tmp_path):
    """Weekly review R3-B (B6): the ARTEX console's tunnel was made in a worker; the app closing meanwhile
    (stop_commands(closing=True) had ended what it held) left the ssh -N it then started running after the app ended.
    As the LLM tunnel and every command: a process begun after the close is ended at once, and no tunnel is given."""
    sai = backend.SandboxAI()
    hosts = sai.module("hosts")
    monkeypatch.setattr(hosts, "load", lambda *a, **k: {"lab-box": {"ssh": "me@lab.example", "port": 2222}})
    monkeypatch.setattr(hosts, "known_hosts_file", lambda: tmp_path / "known_hosts")
    signalled = []

    class Process:
        pid, returncode = 999998, None

        def __init__(self):
            import io
            self.stdout, self.stderr = None, io.BytesIO()

        def poll(self):
            return self.returncode

        def wait(self, timeout=None):
            self.returncode = -15
            return self.returncode
    monkeypatch.setattr(backend.subprocess, "Popen", lambda argv, **kwargs: Process())
    monkeypatch.setattr(backend.os, "killpg", lambda pid, sig: signalled.append((pid, sig)))
    monkeypatch.setattr(sai, "end_groups", lambda processes, grace=3: signalled.extend((p.pid, "ended") for p in processes))
    sai.stop_commands(closing=True)
    with pytest.raises(ValueError):
        sai.open_artex_tunnel("lab-box", 8788, connect=lambda: None)
    assert signalled and all(pid == 999998 for pid, _ in signalled), signalled
    assert not [p for p in sai._processes if p.pid == 999998]


def test_two_quick_opens_of_one_console_make_one_tunnel(monkeypatch):
    """Weekly review R3-B (B6): Open its console… twice in a row - two workers each found no tunnel held and each
    made one; the second replaced the first in TUNNELS, whose ssh then ran unseen until the app ended. One tunnel per
    host, start and port: a second asker waits for the first one's and takes it."""
    import threading
    from sandbox_ai_app import artex_open
    monkeypatch.setattr(artex_open, "TUNNELS", {})
    made, gate = [], threading.Event()

    class Slow:
        def artex_console(self, host, start):
            return {"url": "http://127.0.0.1:8788"}

        def open_artex_tunnel(self, host, port):
            made.append(port)
            gate.wait(5)
            return Tunnel(18788 + len(made))
    sai, got = Slow(), []
    workers = [threading.Thread(target=lambda: got.append(artex_open.console_and_tunnel(sai, "lab-box", "lab")))
               for _ in range(2)]
    for worker in workers:
        worker.start()
    time.sleep(0.3)
    gate.set()
    for worker in workers:
        worker.join(10)
    assert made == [8788], "a second tunnel was made for the same console"
    assert [url for _, url in got] == ["http://127.0.0.1:18789"] * 2
    artex_open.close_all()
