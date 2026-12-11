"""Board review (is a setup SHOWN as it starts): the field a part shows for each launcher option holds what the
command line gave - read back from the widgets of the part's properties, for every option of the launcher's parser
(taken from its actions) that a part owns. An option no part owns is in Other options (test_board_show_options)."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit, QPlainTextEdit, QWidget  # noqa: E402

from sandbox_ai_app import backend, board as B, board_view as BV  # noqa: E402

from test_board_review2 import end_page, isolated, make_page, settled  # noqa: E402,F401
from test_board_show_options import forms_of, option_actions  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def shown_by(widget):
    """What a field shows, as a value of the option: a flag's state, a choice's text, a list's items, a text."""
    from sandbox_ai_app import ask_choice
    if isinstance(widget, QCheckBox):
        return widget.isChecked()
    if isinstance(widget, (ask_choice.AskChoice, QComboBox)):
        return widget.currentText()
    if isinstance(widget, QLineEdit):
        return widget.text()
    if hasattr(widget, "value") and callable(widget.value):
        return widget.value()
    if hasattr(widget, "values") and callable(widget.values):
        return widget.values()
    if isinstance(widget, QPlainTextEdit):
        return widget.toPlainText()
    inner = [c for c in widget.findChildren(QWidget) if hasattr(c, "values") and callable(c.values)]
    if inner:
        return inner[0].values()
    boxes = widget.findChildren(QCheckBox)
    if boxes:
        return [b.text() for b in boxes if b.isChecked()]
    return None


def items(value):
    return backend.option_items("--x", value) if isinstance(value, list) else value


@pytest.fixture
def page(qapp, tmp_path, monkeypatch):
    isolated(tmp_path, monkeypatch)
    view = make_page(backend.SandboxAI(), qapp)
    yield view
    end_page(view)


# (rows of their own, not in the option fields: the login choice, the kits, the requests per host, the model profile,
# the intro switch)
OWN_ROWS = {"--no-auth", "--auth-file", "--auth-from-session", "--kit", "--intro", "--allow-http", "--use-case",
            "--no-llm-profile"}


def test_the_login_choice_says_what_the_options_say(sai_board):
    for argv, choice in ((["--no-auth"], "none"), (["--auth-file", "/tmp/a.json"], "file"),
                         (["--auth-from-session", "s1"], "session")):
        board = sai_board(argv)
        assert B.login_choice(board.first("home").props, None) == choice, argv


@pytest.fixture
def sai_board():
    sai = backend.SandboxAI()
    return lambda argv: B.from_argv(sai, "claude", argv)


def test_every_option_a_part_owns_is_shown_as_the_command_line_gave_it(page, qapp, wait):
    sai = page.sai
    options = B._options(sai)
    wrong, checked = [], 0
    seen = set()
    for action in option_actions(sai):
        long = [n for n in action.option_strings if n.startswith("--")][-1]
        kind = B.OWNER.get(long)
        if kind in (None, "workspace", "mount", "mcp", "service", "companion", "helper", "ssh") or long not in options \
                or long in ("--llm-param", "--no-proxy"):
            continue
        for argv in forms_of(action)[:2]:
            board = B.from_argv(sai, "claude", argv)
            _, found, _ = B.values(board, sai)
            if long not in found:
                continue  # (the launcher's default: no part setting)
            page.load(board, "")
            node = page.board.first(kind)
            page.show_properties(node.id)
            settled(page, wait)
            field = page.option_fields.get(long)
            if field is None:
                if long not in OWN_ROWS:
                    wrong.append((argv, "no field"))
                continue
            want, got = found[long], shown_by(field)
            if isinstance(got, dict):  # (a group of lists in one widget: this option's)
                got = got.get(long)
            if long in ("--no-intro",):  # (the box asks the other way round: "tell the agent")
                got = not got
            if long == "--cairn-workers" and hasattr(field, "text"):
                got = field.text()
            if isinstance(want, list):
                ok = sorted(map(str, backend.option_items(long, want))) == sorted(map(str, backend.option_items(long, got or [])))
            elif isinstance(want, bool):
                ok = bool(got) == want
            else:
                ok = str(got).strip() == str(want).strip()
            checked += 1
            seen.add(long)
            if not ok:
                wrong.append((long, type(field).__name__, want, got))
    assert not wrong, "\n".join(map(str, wrong))
    assert len(seen) > 60, sorted(seen)
