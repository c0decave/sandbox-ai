"""Weekly bug-class review 2026-12-27, reviewer R2-C (GD classes x the app): B7 misleading messages (a failure shown
as an information box; Python's raw "[Errno 13] Permission denied: '/x'"), B8 confirmations in boxes with OK, B15
another host's English in the app's language, B16 a list in the order its hosts answered.

Each test drives the real code path (offscreen Qt; sandbox-ai faked only where it would reach Podman or a host) and
fails on the base; the scans hold each pattern so that a new site of it fails too."""
import ast
import errno
import importlib.util
import re
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, files, i18n, short_notices, tor_read, widgets  # noqa: E402
from sandbox_ai_app import service_tools as ST  # noqa: E402
from test_browser_start_app import STOPPED, answer, answered_here, running_browser  # noqa: E402,F401
from test_live_mcp_ui import at_once, page_on, ran, sai, ui  # noqa: E402,F401 - shared fixtures

APP = Path(__file__).resolve().parents[1] / "sandbox_ai_app"
ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def german():
    i18n.set_language("de")
    yield
    i18n.set_language("en")


@pytest.fixture
def warned(monkeypatch):
    """The last warning (widgets.LAST_WARNING: set only for a warning, never for an information box)."""
    monkeypatch.setattr(widgets, "LAST_WARNING", None)
    monkeypatch.setattr(short_notices, "SHOWN", [])
    return lambda: widgets.LAST_WARNING


# -- B7: a failure is a warning (with the fixes in its place), never an information box --

def test_a_browser_that_did_not_stop_is_a_warning(ui, sai, monkeypatch, warned):
    """It was an information box: no Unlock, SSH fix, Update or Resume in its place, logged as a message."""
    instance = running_browser()
    page = page_on(ui, sai, monkeypatch, instance)
    sai.answers[("browser", "stop")] = answer({"ok": False, "error": "ssh: connect to host lab port 22: timed out"}, 1)
    page.stop_browser(instance)
    assert ran(sai, "local", "browser", "stop")
    assert warned() is not None and warned()[1] == "Browser" and "did not stop" in warned()[2]


def test_a_service_that_did_not_restart_or_start_is_a_warning(ui, sai, monkeypatch, warned):
    from test_service_tools_app import session
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    monkeypatch.setattr(ST, "background", at_once)
    sai.answers[("service", "restart")] = answer({"ok": False, "error": "the service pcap of api did not come up "
                                                                        "again (port 8080)"}, 1)
    ST.restart(page, sai, instance, "pcap")
    assert warned() is not None and warned()[1] == "Services" and "Could not restart the service pcap" in warned()[2]
    widgets.LAST_WARNING = None
    from sandbox_ai_app import service_live_view as SL
    monkeypatch.setattr(SL, "ask_first", ui.ask_first)
    monkeypatch.setattr(SL, "background", at_once)
    sai.answers[("service", "add")] = answer({"ok": False, "code": "refused", "error": "--service db: no image "
                                                                                       "postgres of yours"}, 1)
    page.add_service(spec="db:image=postgres")
    assert warned() is not None and "The service did not start" in warned()[2]


def test_a_service_restart_or_remove_that_worked_is_a_short_notice(ui, sai, monkeypatch, warned):
    """It only says that it is done: no box with OK (B8)."""
    from test_service_tools_app import session
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    monkeypatch.setattr(ST, "background", at_once)
    sai.answers[("service", "restart")] = answer({"ok": True, "message": "api: the service pcap was restarted",
                                                  "restarted": True})
    widgets.SHOWN.clear()
    ST.restart(page, sai, instance, "pcap")
    assert ("Services", "api: the service pcap was restarted") in short_notices.SHOWN
    assert not widgets.SHOWN, "no box with OK"
    from sandbox_ai_app import service_live_view as SL
    monkeypatch.setattr(SL, "background", at_once)
    added = backend.Instance("session", "session:api", "api", run="claude-1", session="api", state="running",
                             agent="claude", host="local", record={"services": [{"name": "db", "live": True}]})
    monkeypatch.setattr(page, "current", lambda: added)
    sai.answers[("service", "remove")] = answer({"ok": True, "removed": True,
                                                 "message": "api: the service db was stopped"})
    page.remove_service(added, "db")
    assert ("Services", "api: the service db was stopped") in short_notices.SHOWN
    assert not widgets.SHOWN, "no box with OK"


# The inform() calls without warning= whose text says a failure (a tr key with such words, or an error variable):
# none but these, each a reason known before anything ran (not the outcome of a command).
FAILING_WORDS = re.compile(r"\b(did not|could not|Could not|failed|Failed|not done|Not done|not saved|Not saved|"
                           r"not started|Not started|not stopped|not removed|refused)\b")
ERROR_NAMES = {"error", "exc", "err", "failure", "failed", "exception"}
INFORM_HELD = {}  # (module: why its information box with such words is no failure; none now)


def informs(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and len(node.args) >= 3:
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None)
            if name == "inform" and not any(k.arg == "warning" for k in node.keywords):
                yield node


def test_scan_no_failure_is_an_information_box():
    found, held = [], set()
    for path in sorted(APP.glob("*.py")):
        for node in informs(ast.parse(path.read_text())):
            texts = [c.value for c in ast.walk(node.args[2]) if isinstance(c, ast.Constant) and isinstance(c.value, str)]
            names = {c.id for c in ast.walk(node.args[2]) if isinstance(c, ast.Name)}
            if any(FAILING_WORDS.search(text) for text in texts) or names & ERROR_NAMES:
                if path.name in INFORM_HELD:
                    held.add(path.name)
                    continue
                found.append(f"{path.name}:{node.lineno}")
    assert found == [], "a failure is a warning: inform(..., warning=True, unlock=...) or warn(...)"
    assert held == set(INFORM_HELD), "INFORM_HELD names a site that is not there any more"


# -- B7/B15: Python's errno text is said in the app's words and language --

def test_an_os_error_is_said_as_path_and_why_in_the_apps_language(german):
    assert files.error_words(PermissionError(errno.EACCES, "Permission denied", "/etc/x")) == "/etc/x: Zugriff verweigert"
    assert files.error_words(FileNotFoundError(errno.ENOENT, "No such file or directory", "ssh")) == "ssh: nicht gefunden"
    assert files.error_words(OSError(errno.ENOSPC, "No space left on device"), named=False) == \
        "kein Platz mehr auf dem Datenträger"
    assert files.error_words(ValueError("not a session folder")) == "not a session folder"
    said = files.errno_said("Not written: [Errno 13] Permission denied: '/w/a b' (then [Errno 21] Is a directory: '3')")
    assert said == "Not written: /w/a b: Zugriff verweigert (then 3: es ist ein Ordner)"
    # (a disk that is full is still recognised, whatever language says it: the Free space… offer)
    assert widgets.no_room(files.error_words(OSError(errno.ENOSPC, "No space left on device", "/y")))


def test_a_missing_program_is_said_in_words_by_the_backend(monkeypatch, german, tmp_path):
    """The app's own call of sandbox-ai, its program gone: "sandbox-ai list: [Errno 2] No such file or directory: …"
    reached the page."""
    sai = backend.SandboxAI()
    monkeypatch.setattr(sai, "command", lambda *args: [str(tmp_path / "gone" / "sandbox-ai"), *args])
    status, _out, err = sai._call("list", "--json")
    assert status == 127 and "[Errno" not in err
    assert err.endswith(f"{tmp_path / 'gone' / 'sandbox-ai'}: nicht gefunden"), err


def test_a_hosts_tor_status_without_ssh_says_so_in_words(german):
    class Sai:
        def tor_status(self, host, start, circuits):
            raise FileNotFoundError(errno.ENOENT, "No such file or directory", "ssh")
    assert tor_read.read(Sai(), "lab", "api") == (None, "ssh: nicht gefunden")


def test_a_warning_says_an_errno_text_in_words_and_keeps_it_in_the_details(qapp, monkeypatch, german):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    widgets.warn(None, "Board", "Nicht gespeichert: [Errno 13] Permission denied: '/w/board.json'",
                 details="[Errno 13] Permission denied: '/w/board.json'")
    title, text, details = widgets.SHOWN[-1]
    assert text == "Nicht gespeichert: /w/board.json: Zugriff verweigert"
    assert details == "[Errno 13] Permission denied: '/w/board.json'", "the details keep what was said"


# An except of an OSError whose exception goes to the screen as str(EXC), f"{EXC}" or a keyword EXC: error_words(EXC)
# says it (in the app's language, the path once). Held: what only goes to the log, and records of a copy whose skipped
# list keeps the system's words (the Files pages show them beside the denied fix, files_denied).
OS_ERRORS = {"OSError", "PermissionError", "FileNotFoundError", "IOError", "IsADirectoryError", "NotADirectoryError",
             "FileExistsError", "ConnectionError", "TimeoutError"}
LOGGING = {"log", "swallowed", "error_text", "redact", "changed", "debug", "warning", "info", "tail"}
OS_HELD = {"files.py", "remote.py", "chromium.py"}  # (copy records; chromium's probe: English for the log, no Qt)


def os_error_shown(path):
    tree = ast.parse(path.read_text())
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}

    def logged(node):
        while node in parents:
            node = parents[node]
            if isinstance(node, ast.Call):
                name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                if name in LOGGING:
                    return True
        return False

    def caught(handler):
        kinds = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
        return any((getattr(kind, "id", None) or getattr(kind, "attr", None)) in OS_ERRORS for kind in kinds if kind)

    for handler in ast.walk(tree):
        if not (isinstance(handler, ast.ExceptHandler) and handler.name and handler.type is not None and caught(handler)):
            continue
        for statement in handler.body:
            for node in ast.walk(statement):
                use = None
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "str" and node.args and \
                        getattr(node.args[0], "id", None) == handler.name:
                    use = node
                elif isinstance(node, ast.FormattedValue) and getattr(node.value, "id", None) == handler.name:
                    use = node
                elif isinstance(node, ast.keyword) and getattr(node.value, "id", None) == handler.name and \
                        node.arg not in ("exc_info",):
                    use = node
                if use is not None and not logged(use):
                    yield getattr(use, "lineno", getattr(node, "lineno", handler.lineno))


def test_scan_an_os_error_on_the_screen_is_said_by_error_words():
    found, held = [], set()
    for path in sorted(APP.glob("*.py")):
        lines = list(os_error_shown(path))
        if lines and path.name in OS_HELD:
            held.add(path.name)
        elif lines:
            found += [f"{path.name}:{line}" for line in lines]
    assert found == [], "say it with files.error_words(EXC) (named=False where the text names the path)"
    assert held == OS_HELD, "OS_HELD names a module without such a site any more"


# -- B15: another host's reason why only a deny is possible, in the app's language --

def host_side():
    spec = importlib.util.spec_from_file_location("approvals_r2c", ROOT / "sandbox" / "approvals.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_a_hosts_deny_only_reason_is_said_in_the_apps_language(qapp, language):
    """approvals list --json of another host says "allow_refused": its sandbox-ai's English sentence (DNS_ONCE), and an
    older host none at all: the German page said "On ct1 this can only be denied: an allowed name stays pinned ..."."""
    from sandbox_ai_app import pages
    reason = host_side().DNS_ONCE
    lookup = {"id": "1797800000-1-2", "run": "claude-r", "sandbox": "claude-r", "kind": "dns", "name": "x.example.org",
              "question": "look up x.example.org", "max_scope": None, "allow_refused": reason, "seconds_left": 40,
              "timeout": 60}
    older = {key: value for key, value in lookup.items() if key != "allow_refused"}
    page = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    i18n.set_language(language)
    try:
        for item in (lookup, older):
            question = backend.RemoteQuestion("ct1", item)
            why = page.answer_rules(("claude-r", question, "ct1"))["allow"]
            assert why is not None and "ct1" in why
            assert "pinned" not in why and "its host allows" not in why, (language, why)
    finally:
        i18n.set_language("en")
        page.timer.stop()
        page.blocked.timer.stop()
        page.deleteLater()


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_a_hosts_answers_by_kind_held_back_by_its_policy_say_why_in_the_apps_language(qapp, language):
    """Its question's "kind_choices" carry why a choice is not offered: that host's English sentence (KIND_ONCE,
    KEEP_ONCE) was the reason on the German page."""
    from sandbox_ai_app import pages
    side = host_side()
    push = {"id": "1797800000-1-5", "run": "claude-r", "sandbox": "claude-r", "kind": "push", "category": "pushes",
            "question": "push main to https://git.example.org/x.git despite privacy warnings", "max_scope": "once",
            "seconds_left": 40, "timeout": 60, "state": "open",
            "kind_choices": [{"decision": "allow", "enabled": False, "why": side.KIND_ONCE},
                             {"decision": "deny", "enabled": True, "why": ""},
                             {"decision": "allow", "enabled": False, "host": "git.example.org", "keep": True,
                              "why": side.KEEP_ONCE.format(widest=side.SCOPE_WORDS["run"])}]}
    page = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    i18n.set_language(language)
    try:
        entry = ("claude-r", backend.RemoteQuestion("ct1", push), "ct1")
        for why in (pages.kind_refused(page, entry, "allow"), pages.kind_host_refused(page, entry)):
            assert why and "administrator's policy" not in why, (language, why)
    finally:
        i18n.set_language("en")
        page.timer.stop()
        page.blocked.timer.stop()
        page.deleteLater()


# -- B16: the hosts that keep a secret, in one order --

def test_the_hosts_that_keep_a_secret_are_listed_by_name_not_as_they_answered(monkeypatch):
    import threading
    import time
    sai = backend.SandboxAI()
    monkeypatch.setattr(sai, "remote_hosts", lambda: ["zeta", "alpha", "mid"])
    delays = {"alpha": 0.3, "mid": 0.15, "zeta": 0.0}
    lock = threading.Lock()

    def host_secrets(host, wait):
        time.sleep(delays[host])
        with lock:
            return host, [("GH_PUSH", "")]
    monkeypatch.setattr(sai, "host_secrets", host_secrets)
    assert sai.secrets_on_hosts(["GH_PUSH"]) == {"GH_PUSH": ["alpha", "mid", "zeta"]}
