"""The pages with realistic, large and changing data (user 2026-12-10: "bitte auch nochmal 3 tiefe Reviews zu flickernden
Fenstern machen, das muss unbedingt gefixt sein"). tests/test_flicker.py runs every page with three runs and no logs; what
flickers with many rows, long texts and data that changes at every poll was not seen there. Here every page that polls
or lists is given the data a busy account has - 30+ sandboxes on three hosts, 50 questions of every kind, 300 refusals,
thousands of connections and records that grow, a long timeline - and the data CHANGES between the polls the way it
does: a row is appended, a status flips, a counter rises, a row goes, nothing changes. The timers poll every 120 ms.

What is measured (tests/flicker_keep.py, tests/flicker_probe.py): a row chosen and a place scrolled to are kept; no column
changes its width twice; no scroll bar comes and goes; the page's parts are not resized, shown, hidden or laid out again
and again; no table is emptied and filled again for rows it has."""
import json
import os
import time

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, terminal, ui, widgets  # noqa: E402

from flicker_keep import Keep, describe_keep, run_changing, stage  # noqa: E402
from flicker_probe import Calls, Probe, describe, fast_timers, settle, sizes_over, spin, usage_read  # noqa: E402
from test_approvals_steady import KINDS, fake_run, now  # noqa: E402
from test_monitor_page import GIB, MEMORY_WARNING, live, register, series  # noqa: E402
from test_ui import env  # noqa: E402,F401 - the isolated home of the UI tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

KINDS_OF_MOVE = ["Resize", "Move", "Show", "Hide", "WinIdChange", "PlatformSurface"]
REPEATS_MOVE = int(os.environ.get("SANDBOX_AI_APP_FLICKER_REPEATS", "4"))
SECONDS = float(os.environ.get("SANDBOX_AI_APP_FLICKER_SECONDS", "6"))


@pytest.fixture
def big(qapp, env, monkeypatch):  # noqa: F811
    """A main window, its timers fast, made by make(); the windows are shut down at the end."""
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    fast_timers(monkeypatch)
    made = []

    def make(size=(1100, 700)):
        window = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=1000)
        window.resize(*size)
        window.show()
        window.build_pages()  # (the pages the window makes in its first seconds: not what is measured)
        settle(1500)
        made.append(window)
        return window
    yield make
    for window in made:
        window.shutdown()
        window.close()


def geometry_of(window):
    """The sizes of the window's splitter panes and whether its item views show their scroll bars: what a late answer
    (a text, a bar) moves once."""
    return ([tuple(w.sizes()) for w in window.findChildren(QtWidgets.QSplitter) if w.isVisibleTo(window)],
            [(v.verticalScrollBar().isVisibleTo(v), v.horizontalScrollBar().isVisibleTo(v))
             for v in window.findChildren(QtWidgets.QAbstractItemView) if v.isVisibleTo(window)])


def quiet(window, seconds=0.8, limit=30):
    """Waits until the panes and scroll bars of WINDOW have kept their sizes for SECONDS (at most LIMIT): the state taken
    for measuring is the steady one, whatever answered late (the machine of the CI is slower than a laptop)."""
    last, since, end = geometry_of(window), time.monotonic(), time.monotonic() + limit
    while time.monotonic() < end and time.monotonic() - since < seconds:
        spin(50)
        now = geometry_of(window)
        if now != last:
            last, since = now, time.monotonic()


def measure(window, key, change, seconds=SECONDS, calls=None, lists=True, answered=None):
    """Page KEY of WINDOW shown, a row chosen in each of its lists, the data changed by CHANGE(round) every 150 ms for
    SECONDS: {what: details} of what moved, was lost or repeated. ANSWERED: what the choice of the row asks for in the
    background (a subprocess: 0.2 s here, seconds on a slow machine) - waited for before the state is taken: its
    answer changes the page once (a text, a bar), that is not what is measured (GitHub CI 0.2.81, Monitor: the answer
    of `spend run` came in the measuring and the warnings' scroll bar went and came back)."""
    window.show_page(key, raise_window=False)
    settle(900)
    change(0)
    settle(500)
    staged = stage(window)
    assert staged or not lists, f"{key}: no list with rows to keep a choice in (the data did not arrive?)"
    if answered is not None:
        end = time.monotonic() + 60
        while not answered() and time.monotonic() < end:
            spin(50)
        assert answered(), f"{key}: the answer to the choice of the row did not come in 60 s"
        settle(300)  # (and what it showed laid out)
    # The usage limits' first reading (the Monitor's section, GitHub CI 0.2.82: 3 s late there) takes its room once.
    usage_read(getattr(window, key, None))
    quiet(window)
    if os.environ.get("LIST_VIEWS"):
        from flicker_keep import keep_state
        print("VIEWS", {k: (v["rows"] if "rows" in v else "text") for k, v in keep_state(window).items()})
    keep = Keep(window)
    found = {}
    with Probe(visible_only=True) as probe:
        run_changing(window, change, ms=int(seconds * 1000), keep=keep)
    for (place, what), values in keep.lost().items():
        found[f"{short(place)}: {what}"] = values
    for place, values in keep.jumps().items():
        found[f"{short(place)}: widths"] = values
    for (place, kind), number in probe.churn(window, repeats=REPEATS_MOVE,
                                              kinds=KINDS_OF_MOVE).items():
        found[f"{short(place)}: {kind}"] = number
    return found, staged


def short(place):
    """The last four parts of a widget's place (the path to a page is the same for every widget of it)."""
    return "/".join(place.split("/")[-4:])


def report(found, staged):
    lines = [f"staged: {[short(place) for place in staged]}"] + [f"  {key}: {str(value)[:200]}" for key, value in sorted(found.items())]
    return "\n".join(lines)


def test_approvals(big, env, monkeypatch):  # noqa: F811
    runs = []
    for number in range(5):
        folder = fake_run(env, name=f"claude-abc{number}")
        runs.append(folder)
        for index in range(10):
            kind, question = KINDS[index % len(KINDS)]
            ident = f"17635{number}{index:04d}-7-{index}"
            (folder / f"{ident}.json").write_text(json.dumps({"id": ident, "time": now(-index), "timeout": 600,
                                                              **question}))
    window = big()

    def change(round_):
        number = round_ % 5
        folder = runs[number]
        files = sorted(folder.glob("17636*.json"))  # (the ones added here: the ones chosen stay)
        if round_ % 3 == 0 and files:
            files[0].unlink()  # answered
        elif round_ % 3 == 1:
            kind, question = KINDS[round_ % len(KINDS)]
            ident = f"17636{number}{round_:04d}-7-{round_}"
            (folder / f"{ident}.json").write_text(json.dumps({"id": ident, "time": now(), "timeout": 600, **question}))
    found, staged = measure(window, "approvals", change)
    assert not found, report(found, staged)


def log_dir(env, name="app-1"):
    logs = env / "state" / "sandbox-ai" / "logs" / name
    logs.mkdir(parents=True, exist_ok=True)
    return logs


def connection(i):
    kinds = [{"event": "http", "method": "GET", "url": f"https://pypi.org/simple/pkg{i % 90}/", "status": 200},
             {"event": "denied", "destination": f"203.0.113.{i % 250}:443", "reason": "not allowed"},
             {"event": "http", "method": "POST", "url": f"https://api.example.org/v1/items/{i}?" + "q=x" * (i % 40),
              "status": 201 if i % 5 else 500},
             {"event": "connect", "destination": f"10.0.{i % 20}.{i % 250}:8443"}]
    return {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(1.78e9 + i)), "run": "claude-abc0", **kinds[i % 4]}


def test_connections(big, env, monkeypatch):  # noqa: F811
    logs = log_dir(env)
    log = logs / "connections-20261210-claude-abc0.jsonl"
    log.write_text("".join(json.dumps(connection(i)) + "\n" for i in range(3000)))
    window = big()
    count = [3000]

    def change(round_):
        with open(log, "a") as stream:
            for _ in range(round_ % 4):  # (some rounds: nothing)
                stream.write(json.dumps(connection(count[0])) + "\n")
                count[0] += 1
    window.connections.follow.setChecked(False)  # (the human reads: the table does not follow the end)
    found, staged = measure(window, "connections", change)
    assert not found, report(found, staged)


# -- the Sessions page: 30+ starts on three hosts --

def starts_of(host, count, step):
    """[Instance] of HOST: STEP is the round of the changes - a state flips, a start comes, one goes, a counter rises."""
    found = []
    for number in range(count):
        if host != "local" and number == 3 and step % 7 in (3, 4):
            continue  # (a start that went for a moment)
        name = f"{host}-start-{number}"
        kind = "session" if number % 4 else "run"
        state = "running" if number % 3 else "stopped"
        if number == 5 and step % 6 < 3:
            state = "paused"  # (flips)
        record = {"name": name, "id": name, "kind": kind, "state": state, "agent": ["claude", "codex", "opencode"][number % 3],
                  "workspace": f"/srv/projects/very/long/path/to/project-{number}/with/deep/folders", "terminal": "ready",
                  "attachable": True, "started": "2026-12-10T08:00:00Z", "team": [f"mate-{number}-{m}" for m in range(number % 3)],
                  "mcp": [f"srv{m}" for m in range(number % 4)], "uptime": 100 + step * 3, "tokens": 1000 * number + step}
        found.append(backend.Instance(kind, f"{host}:{name}" if host != "local" else f"{kind}:{name}", name,
                                      run=name if kind == "run" and host == "local" else None,
                                      session=name if kind == "session" else None, project=record["workspace"],
                                      agent=record["agent"], started=record["started"], state=state, record=record,
                                      host=host, ident=name))
    for number in range(2):  # (MCP servers)
        name = f"{host}-mcp-{number}"
        record = {"name": name, "id": name, "kind": "mcp", "state": "running", "mcp": name, "started": "2026-12-10T08:00:00Z"}
        found.append(backend.Instance("mcp", f"{host}:{name}" if host != "local" else f"mcp:{name}", name, mcp=name,
                                      state="running", record=record, host=host, ident=name))
    return found


def test_sandboxes(big, env, monkeypatch):  # noqa: F811
    step = [0]
    monkeypatch.setattr(backend.SandboxAI, "instances", lambda self, *a, **k: (starts_of("local", 14, step[0]), []))
    monkeypatch.setattr(backend.SandboxAI, "remote_hosts", lambda self: ["ct1", "ct2", "ct3"])
    monkeypatch.setattr(backend.SandboxAI, "host_instances",
                        lambda self, name, timeout=60, watch=False, wait=False: starts_of(name, 8 + len(name) % 3, step[0]))
    window = big()

    def change(round_):
        step[0] = round_
    found, staged = measure(window, "sandboxes", change)
    assert not found, report(found, staged)


# -- Activity: a long timeline that grows --

def activity_record(i, workspace="/srv/work"):
    kinds = [("command", "pytest tests/test_%d.py · exit %d" % (i % 90, i % 2), {"command": "pytest", "status": "error" if i % 2 else "ok"}),
             ("file", f"modified /work/src/module_{i % 120}.py (Edit)", {"path": f"/work/src/module_{i % 120}.py", "action": "modified"}),
             ("network", f"denied: lookup of host{i % 40}.example", {"source": "egress", "verdict": "denied", "host": f"host{i % 40}.example"}),
             ("prompt", "please fix the failing test number %d and explain why it failed " % i * 2, {"text": "fix %d" % i}),
             ("reply", "done " * (3 + i % 30), {"text": "ok"}),
             ("tokens", "%d model call(s)" % (1 + i % 5), {"usage": {"input_tokens": 100 + i}})]
    kind, summary, details = kinds[i % len(kinds)]
    return {"v": 1, "time": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(1.78e9 + i)), "run": "claude-abc0",
            "session": None, "agent": "claude", "kind": kind, "summary": summary, "details": details,
            "source": details.pop("source", "claude"), "id": f"id{i}"}


def test_activity(big, env, monkeypatch):  # noqa: F811
    logs = log_dir(env)
    log = logs / "activity.jsonl"
    log.write_text("".join(json.dumps(activity_record(i)) + "\n" for i in range(3000)))
    window = big()
    count = [3000]

    def change(round_):
        with open(log, "a") as stream:
            for _ in range(round_ % 4):
                stream.write(json.dumps(activity_record(count[0])) + "\n")
                count[0] += 1
    found, staged = measure(window, "activity", change)
    assert not found, report(found, staged)


# -- LLM traffic: thousands of requests that grow --

def traffic_record(n, run="opencode-1a2b"):
    messages = [{"role": "system", "content": "be brief"}, {"role": "user", "content": f"question {n} " * 20}]
    return {"version": 1, "n": n, "time": time.strftime("%Y-%m-%dT%H:%M:%S.500Z", time.gmtime(1.78e9 + n)), "run": run,
            "source": "llm", "endpoint": "studio", "host": "127.0.0.1:1234", "api": "chat", "model": "qwen3-coder",
            "stream": True, "status": 200 if n % 11 else 500, "ms": 1500 + n,
            "digests": [f"d{n}"], "request": {"model": "qwen3-coder", "temperature": 0.7, "max_tokens": 2048,
                                             "stream": True, "messages": messages},
            "response": {"text": f"answer {n} " * 30, "finish_reason": "stop",
                         "usage": {"prompt_tokens": 100 + n, "completion_tokens": n % 300}}}


def test_traffic(big, env, monkeypatch):  # noqa: F811
    logs = log_dir(env)
    log = logs / "llm-traffic-20261210-100000-opencode-1a2b.jsonl"
    log.write_text("".join(json.dumps(traffic_record(i)) + "\n" for i in range(2500)))
    window = big()
    count = [2500]

    def change(round_):
        with open(log, "a") as stream:
            for _ in range(round_ % 4):
                stream.write(json.dumps(traffic_record(count[0])) + "\n")
                count[0] += 1
    found, staged = measure(window, "traffic", change)
    assert not found, report(found, staged)


PAGE_KEYS = [key for key, _ in ui.PAGES]


@pytest.mark.parametrize("key", [k for k in PAGE_KEYS if k not in ("sandboxes", "approvals", "connections", "activity",
                                                                     "traffic")])
def test_every_other_page_with_sandboxes_that_change(big, env, monkeypatch, key):  # noqa: F811
    """Every other page, while the starts it shows (the Board, Terminals, the System monitor, Hosts, ...) come and go and
    change their state."""
    if os.environ.get("ONLY") and os.environ["ONLY"] not in key:
        pytest.skip("ONLY")
    step = [0]
    monkeypatch.setattr(backend.SandboxAI, "instances", lambda self, *a, **k: (starts_of("local", 14, step[0]), []))
    monkeypatch.setattr(backend.SandboxAI, "remote_hosts", lambda self: ["ct1", "ct2", "ct3"])
    monkeypatch.setattr(backend.SandboxAI, "host_instances",
                        lambda self, name, timeout=60, watch=False, wait=False: starts_of(name, 8 + len(name) % 3, step[0]))
    # (no tab of its own for each start that begins: the first tab makes the tab strip 9 px higher and the last one's
    # going lower again - the strip's own height, which moves every page below it once per start, at a time that
    # depends on the poll: what is measured here is the page itself)
    backend.SandboxAI().save_setting("auto_tabs", False)
    window = big()

    def change(round_):
        step[0] = round_
    found, staged = measure(window, key, change, lists=False)
    assert not found, report(found, staged)


def list_json(host, step):
    """`sandbox-ai list --json` of HOST: what the Terminals page's list of starts reads."""
    return [dict(instance.record, state=instance.state)
            for instance in starts_of(host, 40, step) if instance.state in ("running", "paused")]


def test_terminals_list_of_starts(big, env, monkeypatch):  # noqa: F811
    step = [0]
    original = backend.SandboxAI.host_json
    monkeypatch.setattr(backend.SandboxAI, "host_json", lambda self, host, *args, **kw: list_json(host, step[0])
                        if args[:2] == ("list", "--json") else original(self, host, *args, **kw))
    window = big()
    window.terminals.sessions_fold.setChecked(True)

    def change(round_):
        step[0] = round_
    found, staged = measure(window, "terminals", change)
    assert not found, report(found, staged)


@pytest.mark.parametrize("slow_spend", [False, True, "usage"])
def test_monitor(big, env, monkeypatch, slow_spend):  # noqa: F811
    """30 sandboxes whose samples change at every look (cpu and memory), warnings that come and go, and the host's line.
    SLOW_SPEND: the answer of `spend run` (asked when the row is chosen) comes 1.5 s late, as on a slow machine (GitHub
    CI 0.2.81): the measuring waits for it, what it changes (the spend line, the panes) is not the data's flicker."""
    import random
    if slow_spend:
        host_run = backend.SandboxAI.host_run
        # ("usage": the usage limits' first reading comes 3 s late, as on GitHub CI 0.2.82 - the section it fills takes
        # its room from the splitter once, which is not the data's flicker either)
        slow = ("llm", "limits") if slow_spend == "usage" else ("spend", "run")

        def late(self, host, *args, **kwargs):
            if args[:2] == slow:
                time.sleep(3 if slow_spend == "usage" else 1.5)
            return host_run(self, host, *args, **kwargs)
        monkeypatch.setattr(backend.SandboxAI, "host_run", late)
    random.seed(7)
    names = []
    for number in range(30):
        run = f"claude-web{number}"
        register(env, run, f"web{number}", f"/p/web{number}", mcp_servers=["git"])
        names.append(run)
        series(env, run, f"/p/web{number}", 1.5, 6 * GIB)
    register(env, "mcp-git", "git", "/srv", kind="mcp", mcp_name="git", agent=None)
    window = big()

    def write(round_):
        for number, run in enumerate(names):
            warnings = [MEMORY_WARNING] if number % 11 == 0 else []  # (the same runs warn: a warning table that grows has a bar)
            live(env, run, {"cpu": 0.5 + (round_ + number) % 7 * 0.1, "cpu_pct": 10.0 + (round_ * 3 + number) % 80,
                            "mem": int((2 + (number % 5) + round_ % 9 * 0.01) * GIB), "mem_lim": 8 * GIB,
                            "rd": 2048 * (1 + round_ % 9), "wr": 4096 * (1 + round_ % 7), "rx": 100 * (1 + round_ % 9),
                            "tx": 50 * (1 + round_ % 5), "pids": 40 + round_ % 5}, warnings)
        live(env, "mcp-git", {"cpu": 0.2, "mem": GIB, "pids": 3})
        live(env, "host", {"cpu_pct": 42.0 + round_ % 10, "cpus": 8, "load1": 1.5, "mem_total": 32 * GIB,
                           "mem_avail": (20 - round_ % 3) * GIB})
    found, staged = measure(window, "monitor", write, answered=lambda: window.monitor.chosen_run() is None or window.monitor.spend is not None)
    assert not found, report(found, staged)


# -- the terminal tabs (QtWebEngine, xterm.js): several tabs with output streaming --

STREAM = r"""
i=0
while [ $i -lt 400 ]; do
  printf '\033[H'
  for r in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do
    printf '\033[%dK line %s of frame %d: some output that is long enough to fill a good part of a row ..........\n' 2 $r $i
  done
  i=$((i+1)); sleep 0.01
done
sleep 30
"""


def test_terminal_tabs_with_streaming_output(qapp, env, monkeypatch, wait, tmp_path):  # noqa: F811
    """Three terminal tabs, each running a tmux-like full-screen redraw 100 times a second, and a tab switched now and
    then: the tabs and their web views are not resized, moved, shown, hidden or re-created while the output comes."""
    from conftest import open_tab
    ready, why = terminal.available()
    if not ready:
        pytest.skip(f"needs QtWebEngine and xterm.js (scripts/vendor_xterm.py): {why}")
    script = tmp_path / "stream.sh"
    script.write_text(STREAM)
    page = terminal.TerminalsPage()
    page.resize(1000, 650)
    page.show()
    settle(500)
    views = [open_tab(page, ["sh", str(script)], f"stream-{n}") for n in range(3)]
    settle(1500)
    found = {}
    with Probe(within=page) as probe:
        spin(4000)  # (the redraws come: nothing is resized, moved, shown or hidden)
    for (place, kind), number in probe.churn(page, repeats=6, kinds=KINDS_OF_MOVE).items():
        found[f"streaming, {short(place)}: {kind}"] = number
    with Probe(within=page) as probe:
        for step in range(1, 7):  # (the human looks at another tab: each view hides or shows once per switch)
            page.tabs.setCurrentIndex(step % 3)
            spin(300)
    for (place, kind), number in probe.churn(page, repeats=7, kinds=["Resize", "WinIdChange", "PlatformSurface"]).items():
        found[f"switching, {short(place)}: {kind}"] = number
    for view in views:
        view.close_terminal()
    page.close()
    assert not found, "terminal tabs that do not keep still:\n" + "\n".join(f"  {key}: {number}" for key, number in found.items())
