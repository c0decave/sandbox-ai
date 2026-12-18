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


def test_on_another_host_it_says_how_to_reach_it_and_opens_nothing(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    sai, opened = FakeSai(), []
    page = Page(sai, instance(host="lab-box"))
    page.open_artex_console(page.inst, opener=opened.append)
    assert wait_for(qapp, lambda: widgets.SHOWN)
    assert sai.asked == [("lab-box", "lab")]
    text = widgets.SHOWN[-1][1]
    assert "Password: pw-0123456789abcdef" in text and "ssh -L 8788:127.0.0.1:8788 USER@ADDRESS" in text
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
    for document in ({**CONSOLE, "url": "http://10.0.0.5:8787"}, {**CONSOLE, "password": ""}, [CONSOLE]):
        answer[0] = (0, json.dumps(document), "")
        with pytest.raises(ValueError):
            sai.artex_console("local", "codex-1")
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
        assert "pw-0123456789abcdef" in text and "ssh -L 8788:127.0.0.1:8788" in text, (language, text)
    finally:
        i18n.set_language("en")
