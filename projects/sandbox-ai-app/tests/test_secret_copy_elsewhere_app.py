"""A start on a host that lacks a secret this machine lacks too (direct-fix round, 0.2.87, audit G2 item 3): before, the
question said "There, run: sandbox-ai secrets send NAME HOST" - a command to copy, and the start went on without it.
Now the answers bring it right there and the start goes on: "Copy it from HOST" (`secrets send NAME TARGET` run on the
host that keeps it) and "Enter it now..." (typed into a password field, kept on the target). Never a value in a log."""
import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import applog, secret_copy, widgets  # noqa: E402
from test_remote_paths import sai  # noqa: E402,F401
from test_secret_copy_app import Page, VALUE, found_for, gate, question_recorded  # noqa: E402,F401


class Relaying(Page):
    """A page whose sai also sends from another host and keeps a typed value."""

    def __init__(self, **kw):
        super().__init__(**kw)
        page, self.relayed, self.kept = self, [], []

        def relay_secret(source, name, target):
            page.relayed.append((source, name, target))
            return 0, "", ""

        def set_secret(name, value, host="local", **_):
            page.kept.append((name, value, host))
            return 0, "", ""
        self.sai.relay_secret, self.sai.set_secret = relay_secret, set_secret
        self.sai.valid_secret = lambda name, value=None: True


def test_the_question_names_where_it_is_kept_without_a_command_to_copy():
    _title, text, _copyable = secret_copy.question(found_for())
    assert "nowhere: kept on far." in text and "sandbox-ai secrets send" not in text
    _title, text, _copyable = secret_copy.question(found_for("local", here=[], missing=[("nowhere", "x")]))
    assert "nowhere: kept on far." in text and "sandbox-ai secrets send" not in text


def test_copy_it_from_the_host_that_keeps_it_sends_it_from_there_then_the_start_goes_on(question_recorded):
    page, went = Relaying(found=found_for(), answer="from:far"), []
    assert gate(page, lambda: went.append("go")) is True
    [(_title, _text, keys)] = question_recorded
    assert keys == ["from:far", "enter", "anyway"]
    assert page.copies == [(["melious_key"], "lab")], "what this machine keeps is copied from here"
    assert page.relayed == [("far", "nowhere", "lab")], "sent to lab from far, where it is kept"
    assert went == ["go"]


def test_enter_it_now_keeps_the_typed_value_on_the_host_then_the_start_goes_on(question_recorded, monkeypatch):
    logged = []
    monkeypatch.setattr(applog, "log", lambda *args, **kw: logged.append(" ".join(map(str, args))))
    monkeypatch.setattr(widgets, "AUTO_SECRET", VALUE)
    page, went = Relaying(found=found_for(), answer="enter"), []
    assert gate(page, lambda: went.append("go")) is True
    assert page.kept == [("nowhere", VALUE, "lab")] and page.copies == [(["melious_key"], "lab")]
    assert went == ["go"] and not any(VALUE in line for line in logged)


def test_enter_it_now_cancelled_starts_nothing(question_recorded, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_SECRET", None)
    page, went = Relaying(found=found_for(), answer="enter"), []
    assert gate(page, lambda: went.append("go")) is True
    assert page.kept == [] and page.copies == [] and went == []


def test_a_start_here_offers_enter_it_now_and_a_secret_kept_nowhere_too(question_recorded, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_SECRET", VALUE)
    page, went = Relaying(found=found_for("local", here=[], missing=[("nowhere", "x")]), answer="enter"), []
    assert gate(page, lambda: went.append("go"), host_="local") is True
    assert question_recorded[-1][2] == ["enter", "anyway"], "another host cannot send to this machine by a name"
    assert page.kept == [("nowhere", VALUE, "local")] and went == ["go"]
    page = Relaying(found=found_for(missing=[("melious_key", "a"), ("lost", "b")], elsewhere={}), answer="enter")
    assert gate(page, lambda: went.append("again")) is True
    assert question_recorded[-1][2] == ["enter", "anyway"]
    assert page.kept == [("lost", VALUE, "lab")] and went == ["go", "again"]


def test_a_send_from_there_that_fails_says_why_and_goes_on_only_when_asked(question_recorded):
    page, went = Relaying(found=found_for()), []
    page.sai.relay_secret = lambda source, name, target: (1, "", "sandbox-ai secrets: no host lab")
    page.answers = iter(["from:far", None])
    assert gate(page, lambda: went.append("go")) is True
    assert question_recorded[-1][0] == "Not copied" and "nowhere: no host lab" in question_recorded[-1][1]
    assert went == []


def test_the_backend_sends_it_from_the_host_that_keeps_it(sai, monkeypatch):  # noqa: F811
    ran = []
    monkeypatch.setattr(sai, "host_run", lambda host, *args, **kw: ran.append((host, args)) or (0, "", ""))
    assert sai.relay_secret("far", "nowhere", "lab")[0] == 0
    assert ran == [("far", ("secrets", "send", "nowhere", "lab", "--yes"))]
    assert sai.relay_secret("far", "bad name", "lab")[0] == 2 and len(ran) == 1
    assert sai.relay_secret("far", "nowhere", "local")[0] == 2 and len(ran) == 1
