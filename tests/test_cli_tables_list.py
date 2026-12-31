"""sandbox-ai list as a human reads it (user report 2026-12-30, 10 running sessions of an older sandbox-ai): the
version that started each start is a column of the table (an older one in the warning colour), and below the table ONE
short line says how to give them the installed one - never ten long lines. The state is a short word with a short
mark (the detail in --json), each state word in its one colour (textout.STATES); a long workspace keeps ~/ and its
last folder readable (the middle is cut)."""
import pytest

from test_starts import isolated, make_start, register, st  # noqa: F401
from cli_render_helpers import coloured, plain, terminal, widest

LONG = "/home/alice/c0de/projects/clients/2026/press-the-awesome-way"


def ten_old_sessions(tmp_path):
    for index in range(10):
        key = f"web-{index:02d}"
        make_start(key, tmp_path, pid=100 + index, workspace=LONG)
        register(f"claude-{index:02d}", start=key, version="0.2.72", mode={"name": "medium"}, ask="allow" if index < 3 else "on",
                 **({"pentest": {"on": True}} if index == 0 else {}))


@pytest.mark.parametrize("colour", [False, True])
def test_ten_starts_of_an_older_sandbox_ai_one_line_below_a_version_column(tmp_path, monkeypatch, colour):
    monkeypatch.setenv("HOME", "/home/alice")
    monkeypatch.setattr(st, "installed_version", lambda: "0.2.90")
    terminal(monkeypatch, colour, columns=110)
    ten_old_sessions(tmp_path)
    lines = []
    assert st.main(["list"], out=lines.append) == 0
    text = "\n".join(lines)
    shown = [plain(line) for line in lines]
    assert shown[0].split() == ["NAME", "KIND", "AGENT", "STATE", "MODE", "VERSION", "STARTED", "HOME", "WORKSPACE"]
    rows = [line for line in shown if line.startswith("web-")]
    assert len(rows) == 10 and all(" 0.2.72 " in row for row in rows), shown
    said = [line for line in shown if "older sandbox-ai" in line]
    assert len(said) == 1 and "10 " in said[0] and "sandbox-ai resume NAME --restart" in said[0], shown
    assert widest(lines) <= 110, "\n".join(shown)
    # the state: a state word; the mode beside it, short (the detail in --json)
    assert "asks nothing" not in text and "allows every question" not in text
    assert all(row.split()[3] == "running" for row in rows), rows
    assert [row.split()[4] for row in rows if "pentest" in row] == ["pentest,"] and "pentest, ask allow" in "\n".join(shown)
    assert sum(" ask allow " in row for row in rows) == 3
    # the workspace: ~/ and its last folder kept, its middle cut ...
    assert all(row.split()[-1] in ("~/\u2026/press-the-awesome-way", "~/.../press-the-awesome-way") for row in rows), rows
    if colour:
        assert coloured(text, "32", "running") and coloured(text, "33", "0.2.72") and coloured(text, "31", "pentest")
    else:
        assert "\x1b" not in text
    # ... and on a wider terminal its first folder and its whole last folder
    terminal(monkeypatch, colour, columns=130)
    lines.clear()
    assert st.main(["list"], out=lines.append) == 0
    rows = [plain(line) for line in lines if plain(line).startswith("web-")]
    assert all(row.split()[-1] == "~/c0de/\u2026/press-the-awesome-way" for row in rows) or \
        all(row.split()[-1] == "~/c0de/.../press-the-awesome-way" for row in rows), rows
    assert widest(lines) <= 130


def test_one_start_of_an_older_sandbox_ai_is_named(tmp_path, monkeypatch):
    monkeypatch.setattr(st, "installed_version", lambda: "0.2.90")
    terminal(monkeypatch, False)
    make_start("web", tmp_path, pid=41)
    register("claude-1", start="web", version="0.2.72")
    lines = []
    assert st.main(["list"], out=lines.append) == 0
    said = [line for line in lines if "older sandbox-ai" in line]
    assert said == ["web runs on an older sandbox-ai (0.2.72; installed: 0.2.90): sandbox-ai resume web --restart"]


def test_every_state_word_has_its_one_colour(tmp_path, monkeypatch):
    t = st.module("textout")
    for word, kind in (("running", "ok"), ("paused", "warn"), ("orphaned", "bad"), ("damaged", "bad"),
                       ("stopped", "muted"), ("ended", "muted")):
        assert t.STATE_KIND.get(word) == kind, word
    assert not hasattr(st, "STATE_STYLES")  # (one mapping: textout.STATES)


@pytest.mark.parametrize("colour", [False, True])
def test_gc_says_what_it_left_alone_in_the_warning_colour(tmp_path, monkeypatch, colour):
    """gc --dry-run: a line per action; what it leaves alone (a damaged start) yellow when colour is on."""
    terminal(monkeypatch, colour)
    broken = st.module("sessions").session_dir("broken")
    broken.mkdir(parents=True)
    (broken / "session.json").write_text("{not json")
    lines = []
    assert st.main(["gc", "--dry-run"], out=lines.append) == 0
    left = [line for line in lines if "is damaged" in line]
    assert len(left) == 1 and plain(left[0]).startswith("left alone: "), lines
    if colour:
        assert left[0].startswith("\x1b[33mleft alone: ")
    else:
        assert "\x1b" not in "".join(lines)


def test_several_runs_without_a_kept_start_and_older_images_one_line_each(monkeypatch):
    monkeypatch.setenv("COLUMNS", "160")  # (narrower: each wraps under itself - test_cli_review_r1_list)
    monkeypatch.setattr(st, "installed_version", lambda: "0.2.90")
    found = [{"name": f"r{index}", "kind": "run", "agent": "codex", "state": "running", "version": "0.2.70",
              "directory": None, "older_image": index < 2, "started": "2026-12-30T10:00:00Z"} for index in range(3)]
    lines = []
    st.show(found, out=lines.append, colour=False, flat=True)
    older = [line for line in lines if "older sandbox-ai" in line]
    assert older == ["3 runs without a kept start are on an older sandbox-ai: end each (sandbox-ai stop NAME) and "
                     "start it anew"]
    image = [line for line in lines if "older image" in line]
    assert image == ["2 runs without a kept start are on an older image (r0, r1): end each (sandbox-ai stop NAME) "
                     "and start it anew"]


def test_path_shortened_keeps_the_start_and_the_last_folder():
    t = st.module("textout")
    cut = lambda text, room: t.path_shortened(text, room, type("S", (), {"encoding": "ascii"})())  # noqa: E731
    assert cut("~/c0de/projects/press-the-awesome-way", 80) == "~/c0de/projects/press-the-awesome-way"
    assert cut("~/c0de/projects/press-the-awesome-way", 32) == "~/c0de/.../press-the-awesome-way"
    assert cut("~/c0de/projects/press-the-awesome-way", 27) == "~/.../press-the-awesome-way"
    assert cut("~/c0de/projects/press-the-awesome-way", 16) == "~/.../press-t..."
    assert cut("/srv/a/b/app  (also serves web)", 28) == "/.../app  (also serves web)"  # (the note kept)
    assert cut("a-very-long-name-without-folders", 12) == "...t-folders"
