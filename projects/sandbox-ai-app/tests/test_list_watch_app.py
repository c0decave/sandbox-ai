"""Performance round 5 of 0.2.69: another host's starts (the Sessions page) are read by the long poll
(`sandbox-ai list --json --watch` there): one SSH command per change (or per WATCH_SECONDS) instead of one every 10 s,
a change shown within a second; a host that does not know `--watch` is read as before. What runs for the starts of a
host is read by one `session parts --all --json` there (not one command per start); a host without `--all`: each by
itself.

The fake ssh emulates the host: `list --json --watch --since STAMP` waits (for the --timeout it is given) until the file
`lstamp` differs from STAMP."""
import json
import os
import subprocess as sp
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtTest import QTest  # noqa: E402
from sandbox_ai_app import backend, terminal, widgets  # noqa: E402
from sandbox_ai_app import session_components as SC  # noqa: E402

from test_projects import close, env  # noqa: E402,F401
from test_performance import add_host  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def entry(i):
    return {"name": f"r{i}", "id": f"r{i}", "kind": "session", "state": "running", "agent": "claude",
            "workspace": "/w", "started": "2026-12-01T00:00:00Z"}


RUNNING = [entry(i) for i in range(2)]


def fake_host(env, old=False):
    """A fake ssh (first on PATH) that is a host with sandbox-ai; returns (notes folder, set_starts(entries, stamp))."""
    bin_dir, notes = env / "bin", env / "notes"
    bin_dir.mkdir(exist_ok=True)
    notes.mkdir(exist_ok=True)
    (notes / "lstamp").write_text("s1")
    (notes / "running").write_text(json.dumps(RUNNING))
    watch = ("echo \"argument command: unrecognized arguments: --watch\" >&2; exit 2" if old else f"""
      case "$*" in *--since*)
        since=$(echo "$*" | sed -n 's/.*--since \\([0-9a-zA-Z]*\\).*/\\1/p')
        limit=$(echo "$*" | sed -n 's/.*--timeout \\([0-9]*\\).*/\\1/p'); limit=$((limit * 10))
        i=0; while [ $i -lt $limit ] && [ "$(cat {notes}/lstamp)" = "$since" ]; do sleep 0.1; i=$((i+1)); done;;
      esac
      echo "{{\\"stamp\\": \\"$(cat {notes}/lstamp)\\", \\"entries\\": $(cat {notes}/running)}}" """)
    (bin_dir / "ssh").write_text(f"""#!/bin/sh
echo "$*" >> {notes}/ssh
case "$*" in
  *"list --json --watch"*)
    {watch};;
  *"approvals watch"*) echo "invalid choice: 'watch'" >&2; exit 2;;
  *"approvals"*) echo '[]';;
  *"bridge list"*) echo '[]';;
  *) cat {notes}/running;;
esac
exit 0
""")
    (bin_dir / "podman").write_text("#!/bin/sh\necho '[]'\nexit 0\n")
    for name in ("ssh", "podman"):
        (bin_dir / name).chmod(0o755)

    def set_starts(entries, stamp):
        (notes / "running").write_text(json.dumps(entries))
        (notes / "lstamp").write_text(stamp)
    return notes, set_starts


def end_polls(notes):
    """The host's stamp changes once more: a long poll in flight (up to WATCH_SECONDS, longer than the grace a test has
    to end its background calls) is answered at once instead of running on after the window is gone."""
    (notes / "lstamp").write_text(f"end{time.monotonic_ns()}")


def calls(notes, what):
    """The commands of the fake ssh whose remote command has WHAT after `sandbox-ai ` (not `bridge list --json`)."""
    path = notes / "ssh"
    return [c for c in path.read_text().splitlines() if f"sandbox-ai {what}" in c] if path.exists() else []


def make_window(env, monkeypatch, shown=10):
    monkeypatch.setenv("PATH", f"{env / 'bin'}:{os.environ.get('PATH', '')}")
    monkeypatch.setenv("SANDBOX_AI_SSH_MULTIPLEX", "0")
    add_host(env)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    from sandbox_ai_app import ui
    monkeypatch.setattr(ui, "REMOTE_SHOWN_SECONDS", shown)
    w = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=1000)
    if w.tray is not None:
        w.tray.hide()
        w.tray = None
    w.show()
    w.show_page("sandboxes")
    return w


def wait_for(condition, seconds):
    began = time.monotonic()
    while time.monotonic() - began < seconds:
        if condition():
            return time.monotonic() - began
        QTest.qWait(20)
    return None


def test_the_backend_asks_for_a_stamp_first_and_then_waits_for_a_change():
    asked = []

    def run(argv, **kwargs):
        words = argv[argv.index("--") + 1:]
        asked.append(words)
        if "--watch" not in words:
            return sp.CompletedProcess(argv, 0, json.dumps(RUNNING), "")
        return sp.CompletedProcess(argv, 0, json.dumps({"stamp": "a%d" % len(asked), "entries": RUNNING}), "")
    s = backend.SandboxAI(runner=run)
    assert not s.list_watching("ct1")
    found = s.host_instances("ct1", watch=True, wait=True)  # (no stamp yet: it answers at once)
    assert asked[-1] == ["list", "--json", "--watch"] and [i.name for i in found] == ["r0", "r1"]
    assert s.list_watching("ct1") and s.list_changed("ct1")
    s.host_instances("ct1", watch=True, wait=True)
    assert asked[-1] == ["list", "--json", "--watch", "--since", "a1", "--timeout", str(backend.WATCH_SECONDS)]
    s.host_instances("ct1", watch=True)  # (not waiting: a refresh, an action - at once)
    assert asked[-1] == ["list", "--json", "--watch"]
    s.host_instances("ct1")  # (the plain read is unchanged)
    assert asked[-1] == ["list", "--json"]


def test_a_host_without_watch_is_read_as_before_and_not_asked_again():
    asked = []

    def run(argv, **kwargs):
        words = argv[argv.index("--") + 1:]
        asked.append(words)
        if "--watch" in words and "old" in argv:
            return sp.CompletedProcess(argv, 2, "", "sandbox-ai list: error: unrecognized arguments: --watch")
        if "--watch" in words:
            return sp.CompletedProcess(argv, 0, json.dumps({"stamp": "n1", "entries": []}), "")
        return sp.CompletedProcess(argv, 0, json.dumps(RUNNING), "")
    s = backend.SandboxAI(runner=run)
    assert len(s.host_instances("old", watch=True, wait=True)) == 2 and not s.list_watching("old")
    assert [w for w in asked if "--watch" in w] == [["list", "--json", "--watch"]]
    s.host_instances("old", watch=True, wait=True)
    assert len([w for w in asked if "--watch" in w]) == 1, "no second try of an option the host does not know"
    assert s.host_instances("new", watch=True) == [] and s.list_watching("new")


def test_a_bad_answer_drops_the_stamp_so_the_next_read_starts_at_once():
    answers = [{"stamp": "a1", "entries": []}, "not json", {"stamp": "a3", "entries": []}]
    asked = []

    def run(argv, **kwargs):
        asked.append(argv[argv.index("--") + 1:])
        answer = answers.pop(0)
        return sp.CompletedProcess(argv, 0, answer if isinstance(answer, str) else json.dumps(answer), "")
    s = backend.SandboxAI(runner=run)
    s.host_instances("ct1", watch=True, wait=True)
    with pytest.raises(ValueError):
        s.host_instances("ct1", watch=True, wait=True)
    assert not s.list_watching("ct1")
    s.host_instances("ct1", watch=True, wait=True)
    assert "--since" not in asked[-1]


def test_an_idle_host_costs_one_command_per_wait_not_one_per_10_seconds(qapp, env, monkeypatch):
    notes, _ = fake_host(env)
    w = make_window(env, monkeypatch, shown=2)  # (the timer is quick: it must not ask a host that is being waited for)
    try:
        monkeypatch.setattr(backend, "WATCH_SECONDS", 6)
        assert wait_for(lambda: calls(notes, "list --json --watch --since s1"), 15)
        QTest.qWait(12000)
        watches = calls(notes, "list --json --watch")
        plain = [c for c in calls(notes, "list --json") if "--watch" not in c]
        assert not plain, plain
        # (the fake waits 6 s: 12 s idle are two waits, the first commands one or two more; the timer, every 2 s,
        # asked one every 2 s before)
        assert len(watches) <= 6, watches
        assert w.sandboxes.list_watching("h1") is True
    finally:
        end_polls(notes)
        close(w)


def test_a_start_that_changes_on_the_host_shows_within_a_second(qapp, env, monkeypatch):
    notes, set_starts = fake_host(env)
    w = make_window(env, monkeypatch)
    try:
        assert wait_for(lambda: calls(notes, "list --json --watch --since s1"), 15)
        assert wait_for(lambda: len(w.sandboxes.remote.get("h1", [])) == 2, 5) is not None
        set_starts([*RUNNING, entry(2)], "s2")
        took = wait_for(lambda: len(w.sandboxes.remote.get("h1", [])) == 3, 5)
        assert took is not None and took < 1.5, took
    finally:
        end_polls(notes)
        close(w)


def test_a_host_without_watch_is_polled_by_the_timer_as_before(qapp, env, monkeypatch):
    notes, _ = fake_host(env, old=True)
    w = make_window(env, monkeypatch, shown=2)
    try:
        assert wait_for(lambda: len(w.sandboxes.remote.get("h1", [])) == 2, 10)
        QTest.qWait(5000)
        assert len(calls(notes, "list --json --watch")) == 1, "asked once, then never again"
        assert len([c for c in calls(notes, "list --json") if "--watch" not in c]) >= 2
        assert w.sandboxes.list_watching("h1") is False
    finally:
        close(w)


# -- what runs for the starts of a host: one command for all --


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


class Page(SC.SessionComponents):
    def __init__(self, names, batched=True):
        self.instances = {n: SC.backend.Instance("session", f"session:{n}", n, run=f"claude-{n}", session=n,
                                                 state="running", agent="claude", host="h1") for n in names}
        self.rows = dict(self.instances)
        self.open_groups, self.starts_open = {}, True
        self.asked, self.all_asked, self.open = [], [], []
        self.batched, self.shown = batched, 0
        self.sai = self
        self.components_init()

    def session_parts(self, host, start):
        self.asked.append(start)
        return {"parts": [], "components": []}

    def session_parts_all(self, host):  # (raises HostTooOld when the host does not know it)
        self.all_asked.append(host)
        if not self.batched:
            raise SC.backend.HostTooOld(host, ("session", "parts", "--all"), ["--all"])
        return {n: {"parts": [], "components": []} for n in self.instances}, {}

    def dns_hits(self, host, run):
        return {"summary": {"total": 0}, "hits": []}

    def show_instances(self):
        self.shown += 1

    def isVisible(self):  # noqa: N802
        return True

    def finish(self):
        while self.open:
            function, args, done = self.open.pop(0)
            try:
                result, error = function(*args), None
            except Exception as exc:  # noqa: BLE001
                result, error = None, exc
            done(result, error)
            self.read_components()


@pytest.fixture
def page(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(SC.time, "monotonic", clock)
    monkeypatch.setattr(SC, "on_screen", lambda widget: True)
    holder = {}
    monkeypatch.setattr(SC, "background", lambda function, *args, done, **kw: holder["page"].open.append(
        (function, args, done)))

    def make(names, **kw):
        made = holder["page"] = Page(names, **kw)
        return made
    return make


def test_the_starts_of_a_host_are_read_by_one_command(page):
    p = page([f"s{i}" for i in range(8)])
    p.read_components()
    assert len(p.open) == 1, "one read for all eight (not AT_ONCE of them)"
    assert len(p.components_reading) == 8
    p.finish()
    assert p.all_asked == ["h1"] and p.asked == []
    assert all(p.components[("h1", i.key)]["data"] == {"parts": [], "components": []} for i in p.instances.values())
    assert p.shown >= 1


def test_one_start_alone_is_read_by_its_own_command(page):
    p = page(["only"])
    p.read_components()
    p.finish()
    assert p.asked == ["only"] and p.all_asked == []


def test_a_host_without_all_is_read_start_by_start_afterwards(page):
    p = page([f"s{i}" for i in range(5)], batched=False)
    p.read_components()
    p.finish()
    assert p.all_asked == ["h1"] and sorted(p.asked) == sorted(f"s{i}" for i in range(5))
    p.finish()
    assert p.all_asked == ["h1"], "asked for `--all` once, never again"


def test_the_backend_reads_all_as_a_dict_of_the_starts_and_the_ones_that_failed():
    seen = []

    def run(argv, **kwargs):
        seen.append(argv[argv.index("--") + 1:])
        data = {"starts": [{"start": "a", "run": "claude-a", "state": "running", "parts": [], "components": [],
                            "options": [], "verdicts": {}, "notes": []},
                           {"start": "b", "error": "no parts"}]}
        return sp.CompletedProcess(argv, 0, json.dumps(data), "")
    found, failed = backend.SandboxAI(runner=run).session_parts_all("ct1")
    assert seen == [["session", "parts", "--all", "--json"]]
    assert list(found) == ["a"] and found["a"]["run"] == "claude-a" and failed == {"b": "no parts"}


def test_the_backend_says_too_old_for_a_host_without_all():
    def run(argv, **kwargs):
        return sp.CompletedProcess(argv, 2, "", "sandbox-ai session parts: error: unrecognized arguments: --all")
    with pytest.raises(backend.HostTooOld):
        backend.SandboxAI(runner=run).session_parts_all("ct1")
