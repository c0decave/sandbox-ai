"""The Terminals page's opened Sessions panel, at the widths the window gives the page (it is one of the two pages that
do not scroll: narrower than its parts ask for, it is squeezed) - user 2026-12-13: "overlapping texts" there.

Found (review 0.2.80), each with hosts of `sandbox-ai hosts` (their chooser stands in the panel's first line):

- the line "N running on HOST" wrapped: beside the chooser it had 50 px in a 760 px window and became a column of one
  word per line, cut above and below by the row ("12 / laufen / auf / builder-…"); with a host that does not answer
  (its reason, up to 300 characters) it was cut in a 1600 px window too;
- the line that says whose host the page shows (HostFollow) never gave way: it squeezed the fold button to "Sit…gen"
  and cut the chooser;
- Name gave way before every other column: one start that runs in the foreground (its reason is a sentence of 190
  characters, in a column that was never cut) and every name was "pro…-on" under a list that scrolled sideways;
- the button of a row was higher than its row in every theme (32 px in a row of 28): its lower edge was cut.
"""
import json
import os

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, host_choice, i18n, terminal, theme, widgets  # noqa: E402

from test_layout import clipped  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

# What the window gives the page: its width less the navigation and the margins (ui.NAV_WIDTH; measured: 252 px).
NARROW, MIDDLE, WIDE = 760 - 252, 1100 - 252, 1600 - 252
LONG_NAME = "project-with-a-long-name-that-goes-on-and-on-123"  # 48 characters: the longest a start may have
HOSTS = [{"name": "local", "kind": "local"},
         {"name": "builder-with-a-long-name", "kind": "ssh", "ssh": "someone@builder.example.org"},
         {"name": "gpu", "kind": "ssh", "ssh": "gpu.example.org"}]
REFUSED = "ssh: connect to host builder.example.org port 22: Connection timed out"


def starts(count=12):
    kinds = [
        {"kind": "session", "agent": "claude", "state": "running", "attachable": True, "attach_why": None,
         "workspace": "/srv/projects/some/long/folder/name/of/the/workspace", "agent_tabs": ["codex"]},
        {"kind": "run", "agent": "codex", "state": "running", "attachable": False, "attach_why": "foreground",
         "workspace": "/srv/task"},
        {"kind": "session", "agent": "claude", "state": "paused", "attachable": False, "attach_why": "paused",
         "workspace": "/srv/held"},
        {"kind": "session", "agent": "claude", "state": "running", "attachable": False, "terminal": "ended",
         "workspace": "/srv/ended"},
    ]
    return [{**kinds[index % len(kinds)], "name": (LONG_NAME if index == 0 else f"project-{index}")}
            for index in range(count)]


def settle(qapp):
    qapp.processEvents()
    for _ in range(5):
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.LayoutRequest)
        qapp.processEvents()


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)

    def at_once(function, *args, done, **kw):  # background(), on this thread
        try:
            result = function(*args)
        except Exception as exc:  # noqa: BLE001 - as background() hands it on
            return done(None, exc)
        return done(result, None)
    monkeypatch.setattr(terminal, "background", at_once)
    return tmp_path


@pytest.fixture
def panel(qapp, env, monkeypatch):
    """make(width, language="en", mode="light", silent=(), listing=None, height=520) -> the page with Sessions opened,
    in a holder that gives it WIDTH (as the window's page stack does: whatever the page asks for); SILENT: hosts that
    do not answer."""
    made = []

    def make(width, language="en", mode="light", silent=(), listing=None, height=520):
        i18n.set_language(language)
        theme.apply(mode, qapp)
        sai = backend.SandboxAI()
        listing = starts() if listing is None else listing

        def host_run(name, *args, timeout=120):
            if name in silent:
                raise ValueError(REFUSED)
            return 0, json.dumps(listing if args == ("list", "--json") else {}), ""
        monkeypatch.setattr(sai, "host_run", host_run)
        monkeypatch.setattr(sai, "host_entries", lambda: [dict(entry) for entry in HOSTS])
        monkeypatch.setattr(sai, "hosts_supported", lambda: True)
        holder = QtWidgets.QWidget()
        holder.resize(width, height)
        page = terminal.TerminalsPage(sai=sai, in_terminal=lambda argv, title, embedded=None: None, parent=holder)
        page.setGeometry(0, 0, width, height)
        holder.show()
        settle(qapp)
        page.sessions_fold.setChecked(True)
        settle(qapp)
        made.append(holder)
        return page
    yield make
    for holder in made:
        holder.close()
        holder.deleteLater()
    i18n.set_language("en")
    theme.apply("system", qapp)
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def choose(page, host, qapp):
    page.host.setCurrentIndex(page.host.findData(host))
    settle(qapp)


def first_line(page):
    """What is wrong with the panel's first line, as [text]: a text cut (test_layout.clipped: a line broken into more
    lines than its row has, a button narrower than its title), a part beyond the panel, a line higher than one."""
    found = [item for item in clipped(page.starts)]
    one_line = page.refresh_button.sizeHint().height()
    for part in (page.sessions_fold, page.host, page.follow_note, page.summary, page.refresh_button):
        if not part.isVisibleTo(page):
            continue
        rect = part.geometry()
        if rect.right() > page.starts.width() or rect.left() < 0:
            found.append(f"{type(part).__name__} at {rect.getRect()} beyond the panel ({page.starts.width()} px)")
        if rect.height() > one_line + 4:
            found.append(f"{type(part).__name__} is {rect.height()} px high in a line of {one_line}")
    return found


def button(page, row):
    cell = page.list.cellWidget(row, 4)
    return cell.findChild(QtWidgets.QPushButton) if cell is not None else None


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
@pytest.mark.parametrize("width", [NARROW, MIDDLE, WIDE])
def test_the_first_line_is_one_line_with_a_host_chosen(qapp, panel, language, width):
    page = panel(width, language)
    choose(page, "builder-with-a-long-name", qapp)
    assert page.summary.text() == i18n.tr("{count} running on {host}", count=12, host="builder-with-a-long-name")
    assert first_line(page) == []
    assert page.summary.width() >= page.summary.fontMetrics().horizontalAdvance("12 …"), "the count is always read"


@pytest.mark.parametrize("mode", ["dark", "light", "win311", "win2000"])
@pytest.mark.parametrize("width", [NARROW, WIDE])
def test_a_host_that_does_not_answer_does_not_break_the_first_line(qapp, panel, mode, width):
    page = panel(width, "de", mode, silent=("builder-with-a-long-name", "gpu"))
    choose(page, terminal.ALL_HOSTS, qapp)
    assert "Connection timed out" in page.summary.text() and "gpu" in page.summary.text()
    assert first_line(page) == []
    assert REFUSED in page.summary.toolTip(), "what is cut in the line is whole in its tooltip"
    folded = page.starts.height()
    page.sessions_fold.setChecked(False)
    settle(qapp)
    assert page.starts.height() < folded and first_line(page) == [], "folded: its one line, whole"


@pytest.mark.parametrize("language", ["en", "fi"])
def test_the_line_of_whose_host_gives_way_to_the_others(qapp, panel, language):
    page = panel(NARROW, language)
    follow = host_choice.HostFollow(page)
    follow.attach("terminals", page, [page.host], page.follow_note)
    follow.choose("builder-with-a-long-name")
    settle(qapp)
    assert not page.follow_note.isHidden() and "builder-with-a-long-name" in page.follow_note.text()
    assert first_line(page) == []
    assert "builder-with-a-long-name" in page.follow_note.toolTip()
    assert page.summary.width() >= page.summary.fontMetrics().horizontalAdvance("12 …")


@pytest.mark.parametrize("width", [NARROW, MIDDLE])
def test_names_are_whole_when_another_start_has_a_long_reason(qapp, panel, width):
    page = panel(width)
    settle(qapp)
    metrics = page.list.fontMetrics()
    reason = i18n.tr(terminal.ATTACH_WHY["foreground"])
    assert any(page.list.item(row, 4).text() == reason for row in range(page.list.rowCount()))
    assert page.list.columnWidth(0) >= metrics.horizontalAdvance("    ↳ project-11"), \
        "a name is never cut for a reason: the reason is (whole on hover)"
    if width == MIDDLE:  # (the longest name a start may have: cut only where it is longer than 40 % of the list)
        assert page.list.columnWidth(0) >= metrics.horizontalAdvance(LONG_NAME[:40])
        assert page.list.horizontalHeader().length() <= page.list.viewport().width(), "nothing to scroll sideways"


@pytest.mark.parametrize("mode", ["dark", "light", "win311", "win2000"])
def test_a_rows_button_is_whole_in_its_row(qapp, panel, mode):
    page = panel(MIDDLE, "de", mode)
    settle(qapp)
    rows = [row for row in range(page.list.rowCount()) if button(page, row) is not None]
    assert rows
    for row in rows:
        found = button(page, row)
        cell = page.list.cellWidget(row, 4)
        assert found.height() >= found.sizeHint().height() and found.geometry().bottom() <= cell.height(), \
            f"row {row}: a button of {found.sizeHint().height()} px in a row of {page.list.rowHeight(row)}"
        assert found.width() >= found.sizeHint().width() and found.geometry().right() <= cell.width()


def test_a_button_is_whole_under_a_row_of_a_long_reason(qapp, panel):
    """The first row says why it has no terminal (the column is measured by its texts then): the buttons of the rows
    below it are whole all the same, however narrow the page."""
    listing = starts()
    listing = [listing[1], *listing[:1], *listing[2:]]  # (a foreground run first)
    page = panel(NARROW, listing=listing)
    settle(qapp)
    assert button(page, 0) is None
    row = next(row for row in range(page.list.rowCount()) if button(page, row) is not None)
    found, cell = button(page, row), page.list.cellWidget(row, 4)
    assert found.width() >= found.sizeHint().width() and found.geometry().right() <= cell.width()


def test_the_rows_follow_another_themes_buttons(qapp, panel):
    """A theme chosen while the list is shown (its buttons higher: 32 px after hacker's 28): the rows are as high as
    its buttons at the next read of the list, also when nothing in the list changed."""
    page = panel(MIDDLE, "en", "hacker")
    settle(qapp)
    row = next(row for row in range(page.list.rowCount()) if button(page, row) is not None)
    before = page.list.rowHeight(row)
    theme.apply("light", qapp)
    settle(qapp)
    page.show_starts()  # (the timer's read: the same rows)
    settle(qapp)
    found, cell = button(page, row), page.list.cellWidget(row, 4)
    assert found.sizeHint().height() > before, "the test's premise: this theme's buttons are higher than the rows were"
    assert found.height() >= found.sizeHint().height() and found.geometry().bottom() <= cell.height()



def test_the_host_choosers_list_shows_every_host_whole(qapp, panel):
    """The chooser gives way in a narrow line (its host cut in the box): its list is as wide as its longest host, and
    the host chosen is whole in its tooltip."""
    page = panel(NARROW)
    choose(page, "builder-with-a-long-name", qapp)
    longest = max((page.host.itemText(index) for index in range(page.host.count())), key=len)
    assert "someone@builder.example.org" in longest
    assert page.host.width() < page.host.fontMetrics().horizontalAdvance(longest), "the premise: cut in the box"
    assert page.host.currentText() == longest and "someone@builder.example.org" in page.host.toolTip()
    page.host.showPopup()
    try:
        settle(qapp)
        assert page.host.view().width() >= page.host.view().fontMetrics().horizontalAdvance(longest)
    finally:
        page.host.hidePopup()
