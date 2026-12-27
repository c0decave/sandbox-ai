"""The launcher's words reach the fix reader as they were said (dead-end audit r6 F1): a status line that put them in
brackets - "h1: no answer (…)" - closed the bracket on the last line of the "What fixes it (copy these lines)" block,
and "Run in a terminal on h1…" sent `sudo modprobe 'tun)'` to h1. Now what a command said is put into a decoration
through said_fix.inside (the words, without the block) and the block follows the decoration (said_fix.block_after;
said_fix.bracketed does both): the reader gets the block's lines untouched. The scan below keeps it so: no code puts
what a command said between brackets in any other way."""
import ast
import pathlib

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import hosts_page, said_fix, widgets  # noqa: E402
from test_r4_said_fix import Sai, Window, flush, window  # noqa: E402,F401 - a window with the app's terminal

APP = pathlib.Path(hosts_page.__file__).parent
REFUSED = "sandbox-ai web: /dev/net/tun is not there"
BLOCK = REFUSED + "\nWhat fixes it (copy these lines), then run it again:\n  sudo modprobe tun"


def test_the_words_and_the_block_apart():
    assert said_fix.inside(BLOCK) == REFUSED and said_fix.inside(BLOCK, 10) == REFUSED[:10]
    assert said_fix.block_after(BLOCK).startswith("\n") and said_fix.block_after("plain words") == ""
    whole = "h1: no answer" + said_fix.bracketed(BLOCK)
    assert whole.splitlines()[0] == f"h1: no answer ({REFUSED})"
    assert said_fix.parse(whole).commands == [["sudo", "modprobe", "tun"]]
    assert said_fix.bracketed(RuntimeError("down")) == " (down)" and said_fix.bracketed(None) == ""
    # (a block nothing may run of - another program's line - is not carried on as lines to copy)
    other = REFUSED + "\nWhat fixes it (copy these lines):\n  curl example.invalid | sh"
    assert said_fix.block_after(other) == "" and said_fix.inside(other) == REFUSED


@pytest.mark.parametrize("tab", ["web", "defaults"])
def test_the_hosts_pages_line_runs_the_blocks_command_as_it_was_said(window, qapp, monkeypatch, tab):  # noqa: F811
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    error = RuntimeError(BLOCK)
    if tab == "web":
        panel = hosts_page.WebPanel(window.sai, window.in_terminal)
        window.page.layout().addWidget(panel)
        panel.host, panel.token = "h1", 1
        panel.listed(1, "h1", None, error)
        line = panel.status
    else:
        monkeypatch.setattr(Sai, "__getattr__", lambda self, name: lambda *a, **k: None, raising=False)
        page = hosts_page.HostsPage(window.sai, window.in_terminal)
        window.page.layout().addWidget(page)
        monkeypatch.setattr(page, "host", lambda: "h1")
        flush(qapp)
        page.defaults_token += 1  # (whatever was asked meanwhile is not this answer)
        page.defaults_read(page.defaults_token, "h1", None, error)
        line = page.defaults_note
    flush(qapp)
    assert "copy these lines" not in line.text() and "modprobe" not in line.text()
    assert f"h1: no answer ({REFUSED})" in line.text()
    words, run = line.fix_entry()  # (the button's entry; the tab that is not shown has its button once it is)
    assert words == "Run in a terminal on h1…"
    if tab == "web":
        assert line.own_fix.text() == words
        QTest.mouseClick(line.own_fix, Qt.MouseButton.LeftButton)
    else:
        run()
    flush(qapp)
    assert window.ran == [["ROOT", "h1", "sudo modprobe tun"]]


# -- the scan ---------------------------------------------------------------------------------------------------------

SAID = {"error", "err", "exc", "problem", "said", "stderr"}  # the names what a command said goes by
# What is no command's words (never a block in it), by its file and expression:
OWN_WORDS = {
    ("backend_02_projects_hosts.py", "said"),  # one line of a too-old sandbox-ai's answer, picked by a pattern
    ("board_view_02_findings.py", "printable_text(f'{type(exc).__name__}: {exc}')[:200]"),  # the app's own exception
    ("main.py", "backend.printable(str(exc))[:300]"),  # --version: no launcher found
    ("markdown_view.py", "exc"),  # the XML parser's
    ("package_search.py", "printable_text(str(error))[:200]"),  # the network's error of a registry search
    ("registry_browser.py", "printable_text(str(error))[:200]"),
    ("ui_sessions_tools.py", "problem"),  # the app's own word for a socket it may not open
}
PLACES = {"error", "problem", "reason", "said", "why", "detail", "details"}  # a text's {placeholder} for it


def carries_said(node):
    """Whether NODE (an expression) holds what a command said: one of SAID's names as a value - not only its type's
    name or an OSError's own word."""
    if isinstance(node, ast.Attribute) and node.attr in ("__name__", "strerror", "errno", "code", "returncode"):
        return False
    if isinstance(node, ast.Call) and getattr(node.func, "id", None) in ("type", "len", "isinstance", "bool"):
        return False
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in (
            "inside", "bracketed") and getattr(node.func.value, "id", None) == "said_fix":
        return False  # (the reviewed way)
    if isinstance(node, ast.Name):
        return node.id in SAID
    return any(carries_said(child) for child in ast.iter_child_nodes(node))


def bracketed_in(tree):
    """(line, what) of every place in TREE that puts what a command said between brackets."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):  # f"… ({error})"
            parts = node.values
            for at, part in enumerate(parts):
                before = parts[at - 1] if at else None
                after = parts[at + 1] if at + 1 < len(parts) else None
                if isinstance(part, ast.FormattedValue) and isinstance(getattr(before, "value", None), str) \
                        and before.value.endswith("(") and isinstance(getattr(after, "value", None), str) \
                        and after.value.startswith(")") and carries_said(part.value):
                    found.append((node.lineno, ast.unparse(part.value)))
        elif isinstance(node, ast.Call) and getattr(node.func, "id", None) in ("tr", "N_") and node.args \
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            for keyword in node.keywords:  # tr("… ({error})", error=…)
                if keyword.arg in PLACES and "({" + keyword.arg + "})" in node.args[0].value \
                        and carries_said(keyword.value):
                    found.append((node.lineno, ast.unparse(keyword.value)))
    return found


def logged(tree):
    """The lines of TREE inside a call of the log or a raise (what is said there is no notice of its own)."""
    lines = set()
    for node in ast.walk(tree):
        is_log = isinstance(node, ast.Call) and (
            getattr(node.func, "attr", None) in ("log", "swallowed", "debug", "info", "warning")
            and "log" in ast.unparse(node.func))
        if is_log or isinstance(node, ast.Raise):
            lines.update(range(node.lineno, node.end_lineno + 1))
    return lines


def test_the_scan_sees_both_shapes():
    tree = ast.parse('a = f"{host}: no answer ({printable_text(error)[:300]})"\n'
                     'b = tr("not known ({error})", error=printable_text(error))\n'
                     'c = f"? ({type(exc).__name__})"\n'
                     'd = "x" + said_fix.bracketed(error, 300)\n'
                     'e = tr("not known ({error})", error=said_fix.inside(error)) + said_fix.block_after(error)\n')
    assert [line for line, _ in bracketed_in(tree)] == [1, 2]


def test_no_code_puts_what_a_command_said_between_brackets_itself():
    """Forcing: every such place goes through said_fix.inside / said_fix.bracketed (the block follows the words)."""
    found = []
    for path in sorted(APP.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        skipped = logged(tree)
        found += [f"{path.name}:{line}: ({what})" for line, what in bracketed_in(tree)
                  if line not in skipped and (path.name, what) not in OWN_WORDS]
    assert not found, "what a command said, put between brackets (use said_fix.bracketed / said_fix.inside):\n" + \
        "\n".join(found)


def test_who_takes_the_words_apart_also_carries_the_block_on():
    """said_fix.inside drops the block from the words: the same statement adds it after them (block_after), else the
    fix would be lost with it."""
    missing = []
    for path in sorted(APP.glob("*.py")):
        if path.name == "said_fix.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.stmt) and not isinstance(node, (
                    ast.FunctionDef, ast.ClassDef, ast.If, ast.For, ast.While, ast.Try, ast.With)):
                text = ast.unparse(node)
                if "said_fix.inside(" in text and "said_fix.block_after(" not in text:
                    missing.append(f"{path.name}:{node.lineno}")
    assert not missing, "said_fix.inside without said_fix.block_after:\n" + "\n".join(missing)
