"""Where the Activity page and its Canaries tab cannot name the program, they say why in plain words (in the app's
language), and where to look instead."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import activity_page, canaries_view, i18n  # noqa: E402
from sandbox_ai_app.canaries_view import CanariesView, process_text  # noqa: E402

CLOSED = ("the program had already closed the file and ended when the supervisor looked: the kernel's file "
          "notification (inotify) says that a file was opened, never which program opened it, and a short command "
          "such as cat is done in under a millisecond")
OLD_CLOSED = "no process held the file open when it was looked up (closed already)"


@pytest.fixture(autouse=True)
def english_after():
    yield
    i18n.set_language("en")


def event(process, tool_calls=()):
    return {"time": "2026-12-01T10:00:05Z", "run": "claude-1", "canary": "aws", "path": "/root/.aws/credentials",
            "event": "read", "action": "report", "process": process, "tool_calls": list(tool_calls), "requests": []}


class FakeSai:
    def has_canary_log(self):
        return True

    def canary_log(self, run=None):
        return []


def test_the_process_cell_is_short_and_says_why_in_the_language_of_the_app():
    assert process_text({"unknown": CLOSED}) == "unknown (the program had already ended)"
    assert process_text({"unknown": OLD_CLOSED}) == "unknown (the program had already ended)"  # an older record
    assert process_text({"unknown": "the file was deleted, moved or replaced: the kernel's file notification "
                                    "(inotify) does not say which program did it, and nothing is left holding the "
                                    "file to be found"}) == "unknown (the file was deleted or moved)"
    assert process_text({"unknown": "the process ended or closed the socket before it was found"}) == \
        "unknown (the process ended or closed the socket before it was found)"
    assert process_text({"unknown": "something nobody listed\x1b[31m"}) == "unknown (something nobody listed\\x1b[31m)"
    assert process_text({}) == "unknown"
    i18n.set_language("de")
    assert process_text({"unknown": CLOSED}) == "unbekannt (das Programm war schon beendet)"
    assert process_text({"unknown": OLD_CLOSED}) == "unbekannt (das Programm war schon beendet)"


def test_the_whole_reason_is_in_the_tooltip_and_the_details(qapp):
    view = CanariesView(FakeSai())
    call = {"match": "names the file", "summary": "cat ~/.aws/credentials", "id": "t2", "time": "2026-12-01T10:00:04Z"}
    view.show_events([event({"unknown": CLOSED}, [call]), event({"unknown": CLOSED})])
    with_call, without = view.tree.topLevelItem(0), view.tree.topLevelItem(1)
    assert CLOSED in with_call.toolTip(3) or "never which program" in with_call.toolTip(3)
    view.tree.setCurrentItem(with_call)
    shown = view.detail.toPlainText()
    assert shown.startswith("Who did it: not known - the program had already closed the file and ended")
    assert "The agent's tool call that names the file is listed below" in shown.split("\n\n")[0]
    assert '"canary": "aws"' in shown  # the record itself follows
    view.tree.setCurrentItem(without)
    assert "tool call that names the file" not in view.detail.toPlainText().split("\n\n")[0]
    view.deleteLater()


def test_a_known_process_has_no_note(qapp):
    known = event({"pid": 41, "comm": "cat", "argv": ["cat", "x"]})
    assert activity_page.who_note(known) is None
    assert activity_page.detail_with_note(known) == activity_page.detail_text(known)


def test_the_timeline_says_who_is_not_known_for_file_changes_and_unfound_programs():
    changed = {"kind": "file", "source": "files", "summary": "modified /work/a.py", "details": {"action": "modified"}}
    note = activity_page.who_note(changed)
    assert note.startswith("Who changed it is not recorded") and "inotify" in note and "tool calls" in note
    unfound = {"kind": "network", "source": "proxy", "summary": "allowed: GET x",
               "details": {"process": {"unknown": "the process ended or closed the socket before it was found"}}}
    assert activity_page.who_note(unfound) == "Who did it: not known - the process ended or closed the socket " \
                                              "before it was found"
    named = {"kind": "network", "source": "proxy", "summary": "allowed: GET x",
             "details": {"process": {"pid": 7, "comm": "curl"}}}
    assert activity_page.who_note(named) is None
    # An agent's own events (its transcript names who: the agent): no note.
    assert activity_page.who_note({"kind": "command", "source": "claude", "summary": "ls", "details": {}}) is None
    i18n.set_language("de")
    assert activity_page.who_note(changed).startswith("Wer es geändert hat, ist nicht aufgezeichnet")
    assert activity_page.who_note(unfound).startswith("Wer es getan hat: nicht bekannt - ")


def test_who_asked_where_the_supervisor_told_it_by_the_sockets_owner_is_said_in_the_apps_language():
    """review D2: the connection proxy's and the session browser's sockets are labelled by their owner, a socket whose
    process is not seen here says so (never "ended"), and a slow scan says that - all in the app's language."""
    import importlib.util
    from pathlib import Path
    # (the texts moved from runtime_11_proxy_server.py into runtime_22_attribution.py: proxy perf round of 0.2.91)
    spec = importlib.util.spec_from_file_location(
        "runtime_attribution_texts", Path(__file__).resolve().parents[3] / "sandbox" / "runtime_22_attribution.py")
    source = spec.loader.get_source(spec.name)
    import ast
    texts = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and \
                node.targets[0].id in ("PROXY_WHY", "BROWSER_WHY", "UNSEEN_WHY", "SLOW_WHY", "ENDED_WHY"):
            texts[node.targets[0].id] = ast.literal_eval(node.value)
    assert len(texts) == 5
    for why in texts.values():
        assert why in activity_page.UNKNOWN_WHY, why
        i18n.set_language("de")
        assert activity_page.why_text(why) != why, why
        i18n.set_language("en")
        assert activity_page.why_text(why) == why
