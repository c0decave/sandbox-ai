"""MCP servers that nothing uses any more (2026-12-09: "zombies": a start ended, what it started kept running).

A server started FOR a start (--mcp, a helper, a team's board, mcp attach, a link, a lent tunnel) is ended with the last
start that reaches it: at the run's end (agent_sandbox.stop_unused_servers), by sandbox-ai gc and its daily pass, after
an orphaned run was stopped, after a kept start was deleted. Who uses a server is read from the registry of the runs
that live (never a counter). Never ended: a server a person started on its own (mcp start NAME), one that a running
or orphaned start reaches, one that waits for a kept start that does not run, one started or reused within ten minutes
(its start may still prepare). sandbox-ai list says a leftover; its row and a line below the table.

Held here without Podman: the supervisor of a server is a fake `status`, the runs are dicts."""
import importlib.util
import json
import time
from pathlib import Path
import types

import pytest
from launcher_source import launcher_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("sandbox_mcp_unused_test", "mcp.py")
st = load("sandbox_starts_unused_test", "starts.py")
s = load("agent_sandbox_unused_test", "agent_sandbox.py")
OLD = "2026-12-09T08:00:00Z"  # (long before the grace: UNUSED_GRACE seconds are over)


@pytest.fixture(params=["happy", "sad", "edge"])
def scenario(request):
    return request.param


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for key in ("XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(key, str(tmp_path / key.lower()))
    monkeypatch.setattr(m, "_launcher", None)
    monkeypatch.setattr(m, "launcher", lambda: types.SimpleNamespace(
        mcp_socket_dir=lambda name: Path(tmp_path / "xdg_state_home" / "sandbox-ai" / "mcp" / name / "sock"),
        printable=str))
    monkeypatch.setattr(m, "status", lambda name: "running" if name in RUNNING else "stopped")
    RUNNING.clear()
    m.LOG.forget_states() if hasattr(m.LOG, "forget_states") else None


RUNNING = set()


def server(name, **state):
    """A running server (its state directory and a supervisor that status finds): STATE is its mcp.json beyond the
    start time, which is old."""
    m.save_state(name, {"pid": 1, "started": OLD, **state})
    RUNNING.add(name)
    return name


def started_for(run=None, start=None):
    return {"started_for": {"run": run, "start": start}}


def record(run, *servers, instances=None, **more):
    return {"run": run, "kind": None, "mcp_servers": list(servers),
            **({"mcp_instances": instances} if instances else {}), **more}


def stopped_by(monkeypatch):
    done = []
    monkeypatch.setattr(m, "stop_locked", lambda name, timeout=30, quiet=False: done.append(name))
    monkeypatch.setattr(m, "server_lock", lambda name, timeout=180: __import__("contextlib").nullcontext())
    return done


# --- who uses a server -----------------------------------------------------------------------------------------------


def test_a_server_started_for_an_ended_run_that_nobody_uses_is_unused(scenario):
    server("fetch", **started_for("claude-1"))
    if scenario == "happy":
        assert "claude-1 it was started for has ended" in m.unused_reason("fetch", {})
    elif scenario == "sad":  # a live start reaches it: used
        assert m.unused_reason("fetch", {"codex-2": record("codex-2", "fetch")}) is None
    else:  # the run it was started for lives (still preparing, or detached): not touched
        assert m.unused_reason("fetch", {"claude-1": record("claude-1")}) is None


def test_a_server_started_on_its_own_is_never_unused(scenario):
    server("fetch")  # (mcp start NAME: no started_for - nor before 0.1.78)
    server("old", started_for=None)
    if scenario == "happy":
        assert m.unused_reason("fetch", {}) is None
    elif scenario == "sad":
        assert m.unused_reason("old", {}) is None
    else:  # an empty record says nothing either
        server("empty", started_for={"run": None, "start": None})
        assert m.unused_reason("empty", {}) is None


def test_an_orphaned_run_still_uses_its_servers(scenario, monkeypatch):
    """The registry of the runs that live counts the runs whose launcher is gone but whose pod runs (their agents reach
    their servers all the same): net.running's orphans."""
    server("fetch", **started_for("claude-1"))
    def running(orphans=None, unjudged=None):
        if orphans is not None and scenario != "sad":
            orphans["claude-1"] = record("claude-1", "fetch")
        return {}
    fake = types.SimpleNamespace(running=running)
    monkeypatch.setattr(m, "net_module", lambda: fake)
    live = m.live_registry()
    if scenario == "sad":  # no orphan: nobody uses it
        assert live == {} and m.unused_reason("fetch", live)
    else:
        assert list(live) == ["claude-1"] and m.unused_reason("fetch", live) is None


def test_an_instance_of_its_own_is_used_only_by_the_runs_that_reach_that_instance(scenario):
    server("fetch", **started_for("claude-1"))
    server("fetch.0a1b2c3d", **started_for("claude-1"))
    plain = record("codex-2", "fetch")
    own = record("codex-3", "fetch", instances={"fetch": "fetch.0a1b2c3d"})
    if scenario == "happy":  # codex-2 reaches the plain server only
        assert m.unused_reason("fetch", {"codex-2": plain}) is None
        assert m.unused_reason("fetch.0a1b2c3d", {"codex-2": plain})
    elif scenario == "sad":  # codex-3 reaches the instance only
        assert m.unused_reason("fetch.0a1b2c3d", {"codex-3": own}) is None
        assert m.unused_reason("fetch", {"codex-3": own})
    else:  # an MCP server's own run (kind mcp, mcp-NAME) is no start that uses another server
        helper = {**plain, "kind": "mcp"}
        assert m.unused_reason("fetch", {"mcp-x": helper, "mcp-y": {**plain, "run": "mcp-y"}})


def test_the_ending_run_is_not_a_user_of_what_it_reached(scenario):
    server("fetch", **started_for("claude-1"))
    ending = record("claude-1", "fetch")
    if scenario == "happy":  # the last user ends
        assert m.unused_reason("fetch", {"claude-1": ending}, ending="claude-1")
    elif scenario == "sad":  # another start still reaches it
        assert m.unused_reason("fetch", {"claude-1": ending, "codex-2": record("codex-2", "fetch")},
                               ending="claude-1") is None
    else:  # started for another run that has ended, the ending run reused it: still its last user
        server("shared", **started_for("claude-0"))
        assert m.unused_reason("shared", {"claude-1": record("claude-1", "shared")}, ending="claude-1")


def test_a_start_that_is_still_preparing_keeps_its_servers(scenario, monkeypatch):
    """A start registers its run only after its servers are up: a server started or reused within UNUSED_GRACE seconds
    is left alone - except by the run that started it, which is the one that ends."""
    now = time.time()
    fresh = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 30))
    server("fetch", **started_for("claude-1"), started=fresh)
    if scenario == "happy":
        assert m.unused_reason("fetch", {}) is None  # (gc: its start may still prepare)
        assert m.unused_reason("fetch", {}, ending="claude-9") is None  # (another run's end)
    elif scenario == "sad":  # the run that started it ends: a one-off command of a few seconds
        assert m.unused_reason("fetch", {}, ending="claude-1")
    else:  # reused a moment ago by another run (note_use), old otherwise
        server("shared", **started_for("claude-0"))
        m.note_use("shared", "codex-7")
        assert m.unused_reason("shared", {}) is None and m.unused_reason("shared", {}, ending="claude-1") is None
        assert m.unused_reason("shared", {}, ending="codex-7")  # (it is the ending run's own note)
        assert m.used_recently("shared", now=now + m.UNUSED_GRACE + 1) is False
        assert m.unused_reason("shared", {}, now=now + m.UNUSED_GRACE + 1)


def test_a_server_kept_for_a_start_that_does_not_run_stays_until_the_start_is_deleted(scenario, monkeypatch):
    """mcp start NAME --for START and mcp attach name a start that need not run: its next start reaches the server."""
    server("fetch", **started_for(start="web-1a2b"))
    exists = {"value": scenario != "sad"}
    monkeypatch.setattr(m, "start_exists", lambda start: exists["value"])
    if scenario == "happy":
        assert m.unused_reason("fetch", {}) is None
    elif scenario == "sad":
        assert "was deleted" in m.unused_reason("fetch", {})
    else:  # while it runs, its run is a user: the server is used
        exists["value"] = False
        assert m.unused_reason("fetch", {"claude-1": record("claude-1", "fetch")}) is None


def test_a_linked_or_lent_server_is_unused_when_its_run_is_gone(scenario):
    server("frida.11111111", linked_run="claude-1")
    server("fetch.22222222", lent_by="codex-2")
    if scenario == "happy":
        assert "claude-1" in m.unused_reason("frida.11111111", {})
    elif scenario == "sad":
        assert "codex-2" in m.unused_reason("fetch.22222222", {})
    else:
        assert m.unused_reason("frida.11111111", {"claude-1": record("claude-1")}) is None


# --- ending them -------------------------------------------------------------------------------------------------------


def test_the_last_user_ends_a_shared_server_and_nobody_before(scenario, monkeypatch):
    """Two starts reach one server (started for the first): the first one's end leaves it, the second one's ends it -
    read from the registry, not counted."""
    server("fetch", **started_for("claude-1"))
    done = stopped_by(monkeypatch)
    both = {"claude-1": record("claude-1", "fetch"), "codex-2": record("codex-2", "fetch")}
    if scenario == "happy":
        assert m.stop_unused(ending="claude-1", reached=["fetch"], runs=both) == []
        assert done == []
        assert [x["instance"] for x in m.stop_unused(ending="codex-2", reached=["fetch"],
                                                     runs={"codex-2": both["codex-2"]})] == ["fetch"]
        assert done == ["fetch"]
    elif scenario == "sad":  # an orphaned start counts as a user as well: it is in the registry
        orphan = {"claude-1": record("claude-1", "fetch", orphaned=True)}
        assert m.stop_unused(ending="codex-2", reached=["fetch"], runs=orphan) == [] and done == []
    else:  # a server the ending run did not reach is not its to end, whatever is wrong with it
        server("other", **started_for("claude-5"))
        assert m.stop_unused(ending="claude-1", reached=["fetch"], runs={}) and done == ["fetch"]


def test_gc_lists_first_and_ends_what_nobody_uses(scenario, monkeypatch):
    server("old-one", **started_for("claude-1"))
    server("mine")  # started on its own
    server("web-one", **started_for(start="web-1a2b"))
    monkeypatch.setattr(m, "start_exists", lambda start: True)
    done = stopped_by(monkeypatch)
    if scenario == "happy":  # the dry run lists, stops nothing
        found = m.stop_unused(dry_run=True, runs={})
        assert [x["instance"] for x in found] == ["old-one"] and done == [] and not found[0]["stopped"]
    elif scenario == "sad":  # a running start reaches it
        assert m.stop_unused(runs={"codex-2": record("codex-2", "old-one")}) == [] and done == []
    else:
        found = m.stop_unused(runs={})
        assert [x["instance"] for x in found] == ["old-one"] and found[0]["stopped"] and done == ["old-one"]


def test_a_start_that_reaches_it_while_it_is_being_ended_keeps_it(monkeypatch):
    server("fetch", **started_for("claude-1"))
    done = stopped_by(monkeypatch)
    registries = iter([{}, {"codex-2": record("codex-2", "fetch")}])  # nobody when looked at, a start under the lock
    monkeypatch.setattr(m, "live_registry", lambda: next(registries))
    assert m.stop_unused() == [] and done == []


def test_one_that_cannot_be_stopped_is_said_and_the_others_are_stopped(monkeypatch):
    server("a-one", **started_for("claude-1"))
    server("b-one", **started_for("claude-1"))
    done, said = [], []
    monkeypatch.setattr(m, "server_lock", lambda name, timeout=180: __import__("contextlib").nullcontext())

    def stop(name, timeout=30, quiet=False):
        if name == "a-one":
            raise OSError("busy")
        done.append(name)
    monkeypatch.setattr(m, "stop_locked", stop)
    found = m.stop_unused(runs={}, out=said.append)
    assert done == ["b-one"] and [(x["instance"], x["stopped"]) for x in found] == [("a-one", False), ("b-one", True)]
    assert "a-one serves nobody any more but could not be stopped (busy)" in said[0]


def test_a_host_with_no_server_reads_no_registry(monkeypatch):
    monkeypatch.setattr(m, "live_registry", lambda: (_ for _ in ()).throw(AssertionError("looked")))
    assert m.unused_instances() == [] and m.stop_unused() == []


def test_stopping_a_server_takes_the_note_of_its_last_use_with_it(monkeypatch, tmp_path):
    server("fetch", **started_for("claude-1"))
    m.note_use("fetch", "codex-2")
    note = m.state_dir("fetch") / m.IN_USE_FILE
    assert json.loads(note.read_text())["run"] == "codex-2"
    RUNNING.discard("fetch")
    m.note_use("fetch", None)  # (a start without a run id notes nothing)
    assert json.loads(note.read_text())["run"] == "codex-2"
    RUNNING.add("fetch")
    killed = []
    monkeypatch.setattr(m.os, "kill", lambda pid, sig: killed.append((pid, sig)) or RUNNING.discard("fetch"))
    monkeypatch.setattr(m, "load_state", lambda name: {"pid": 99, "backend": "bwrap"})
    cleaned = []
    session = types.SimpleNamespace(forget_decisions=lambda folder: cleaned.append("decisions"))
    monkeypatch.setattr(m, "egress_module", lambda: types.SimpleNamespace(
        RELEASED_FILE="egress-released.json", session_module=lambda: session,
        sweep_instance=lambda name, folder: cleaned.append("questions")))
    m.stop_locked("fetch", timeout=1, quiet=True)
    assert killed and not note.exists()
    assert cleaned == ["decisions", "questions"], "its answers for the run and a killed guard's questions go too"


# --- the launcher's end of a run ---------------------------------------------------------------------------------------


def test_a_runs_end_asks_for_the_servers_it_reached(scenario, monkeypatch):
    seen = []
    fake = types.SimpleNamespace(stop_unused=lambda ending=None, reached=(), **k: seen.append((ending, reached)) or
                                 [{"instance": "fetch", "why": "x", "stopped": True}])
    monkeypatch.setattr(s, "load_mcp_module", lambda: fake)
    a = types.SimpleNamespace(mcp=["fetch", "helper-codex-1", "fetch"], run_id="claude-1", probe=False,
                              mcp_socket_dir=None, mcp_instances={"fetch": "fetch.0a1b2c3d"})
    if scenario == "happy":
        assert s.stop_unused_servers(a) == ["fetch"]
        assert seen == [("claude-1", ["fetch.0a1b2c3d", "helper-codex-1"])]
    elif scenario == "sad":  # a probe, an MCP server's own sandbox, a start without servers: nothing asked
        for change in ({"probe": True}, {"mcp_socket_dir": Path("/x")}, {"mcp": []}):
            assert s.stop_unused_servers(types.SimpleNamespace(**{**vars(a), **change})) == []
        assert seen == []
    else:  # whatever goes wrong is the run's end going on, never an error of it
        monkeypatch.setattr(s, "load_mcp_module", lambda: (_ for _ in ()).throw(OSError("no")))
        assert s.stop_unused_servers(a) == []


def test_the_launcher_registers_the_end_of_the_servers_for_every_start_and_a_failed_one():
    """The two places a run's servers can be left behind: its cleanup (callbacks run last first: after its pod) and a
    start that fails before its cleanup exists (its servers came up, its network or hosts did not)."""
    source = launcher_source()
    assert "cleanup.callback(unless_outlived, a, stop_unused_servers, a)" in source
    assert source.count("stop_unused_servers(a)  #") == 2


# --- gc, list ------------------------------------------------------------------------------------------------------------


def test_gc_ends_the_leftover_servers_and_says_so(scenario, monkeypatch):
    seen = []
    items = [{"instance": "fetch", "why": "the run claude-1 it was started for has ended and no start uses it",
              "stopped": scenario == "edge"}]
    monkeypatch.setattr(st, "end_unused_servers", lambda run=None, dry_run=False: seen.append(dry_run) or items)
    result = {"servers": []}
    st.leftover_servers(result, dry_run=scenario == "happy")
    assert result["servers"] == items and seen == [scenario == "happy"]
    lines = []
    shown = {"leftovers": [], "removed": [], "histories": [], "skipped": [], "damaged": [], "dry_run": scenario == "happy",
             "servers": items, "days": None, "expiry": {}}
    st.show_gc(shown, out=lines.append)
    text = "\n".join(lines)
    if scenario == "happy":
        assert "would remove the MCP server fetch: the run claude-1" in text
    elif scenario == "sad":  # it could not be stopped: said, with the command
        assert "left alone: the MCP server fetch" in text and "sandbox-ai mcp stop fetch" in text
    else:
        assert "removed the MCP server fetch" in text and "nothing to remove" not in text


def test_the_daily_pass_and_the_end_of_a_run_use_the_same_rule():
    assert (ROOT / "sandbox" / "statedirs.py").read_text().count("starts.end_unused_servers()") == 1


def leftover_entry(instance, live, monkeypatch, **state):
    """list's entry of a running server and what entries() says of it (leftover_of)."""
    server(instance, **state)
    monkeypatch.setattr(st, "module", lambda name: m if name == "mcp" else None)
    return st.leftover_of(instance, {"state": "running"}, live)


def test_list_names_a_leftover(scenario, monkeypatch):
    if scenario == "happy":
        why = leftover_entry("fetch", {}, monkeypatch, **started_for("claude-1"))
        assert "claude-1" in why and "no start uses it" in why
    elif scenario == "sad":  # a server of its own, and one that a start uses: no leftover
        assert leftover_entry("fetch", {}, monkeypatch) is None
        assert leftover_entry("fetch2", {"a-1": record("a-1", "fetch2")}, monkeypatch, **started_for("claude-1")) is None
    else:  # one that does not run is none either
        server("gone", **started_for("claude-1"))
        RUNNING.discard("gone")
        assert st.leftover_of("gone", {"state": "stopped"}, {}) is None


def test_list_says_it_in_the_row_and_below_the_table(monkeypatch):
    entry = {"name": "mcp-fetch", "id": "mcp-fetch", "kind": "mcp", "agent": None, "state": "running", "home": None,
             "started": None, "workspace": None, "serves": [], "leftover": "the run claude-1 it was started for has "
             "ended and no start uses it", "backend": "podman", "directory": "/x"}
    lines = []
    st.show([entry], out=lines.append, colour=False)
    # (the notes below the table wrap at the width since the CLI review R1 of 0.2.91: read with its lines joined)
    text = " ".join("\n".join(lines).split())
    assert "leftover: no start uses it" in text
    assert "mcp-fetch is a leftover: the run claude-1 it was started for has ended" in text
    assert "end it with: sandbox-ai mcp stop fetch" in text
    quiet = []
    st.show([{**entry, "leftover": None}], out=quiet.append, colour=False)
    assert "leftover" not in "\n".join(quiet) and json.loads(json.dumps(entry))["leftover"]


def test_mcp_list_says_a_leftover_in_its_json_and_below_the_table(scenario, capsys, monkeypatch):
    """`mcp list`: the running instance of a server nobody uses any more carries "leftover"; the table names it."""
    if scenario == "happy":
        server("demo", **started_for("claude-1"))
    elif scenario == "sad":  # started on its own
        server("demo")
    else:  # started for a run that lives
        server("demo", **started_for("claude-1"))
        monkeypatch.setattr(m, "live_registry", lambda: {"claude-1": record("claude-1", "demo")})
    instance = {item["name"]: item for item in m.server_list()}["demo"]["instances"][0]
    assert (instance["leftover"] is not None) == (scenario == "happy")
    if scenario == "happy":
        monkeypatch.setattr(m.sys, "argv", ["mcp", "list"])
        assert m.cli(["list"]) == 0
        # (notes below the table wrapped at the width since the CLI review R2 of 0.2.91: read with its lines joined)
        assert "demo: the run claude-1 it was started for has ended and no start uses it; sandbox-ai mcp stop demo ends it" \
            in " ".join(capsys.readouterr().out.split())


# --- what must never end a server a running agent uses (second review) ---------------------------------------------------


def test_a_run_that_did_not_record_its_servers_may_use_every_one(scenario):
    """A run of an older sandbox-ai has no "mcp_servers" in its run.json: it counts as using everything, never as
    using nothing. One that records an empty list does use nothing; an MCP server's own run is no user."""
    server("fetch", **started_for("claude-1"))
    old = {"run": "claude-9", "agent": "claude"}
    if scenario == "happy":
        assert m.unused_reason("fetch", {"claude-9": old}) is None
        assert m.unused_reason("fetch", {"claude-9": old}, ending="claude-1") is None
    elif scenario == "sad":
        assert m.unused_reason("fetch", {"claude-9": record("claude-9")})
    else:
        assert m.unused_reason("fetch", {"mcp-x": {"run": "mcp-x", "kind": "mcp"}, "mcp-y": {"run": "mcp-y"}})
        assert m.unused_reason("fetch", {"claude-9": old}, ending="claude-9")  # (the ending run itself: not a user)


def test_a_run_that_could_not_be_judged_or_read_counts_as_a_user(scenario, monkeypatch):
    """net.running leaves out a run whose pod Podman cannot be asked about, and one whose run.json is being written:
    live_registry asks for them (UNJUDGED) and they use everything - nothing ends on a registry that could not say."""
    server("fetch", **started_for("claude-1"))
    told = {"claude-4": {"run": "claude-4", "unknown": True}, "claude-5.x": {"run": "claude-5.x", "unreadable": True}}

    def running(orphans=None, unjudged=None):
        if unjudged is not None and scenario != "sad":
            unjudged.update(told if scenario == "happy" else {"claude-5.x": told["claude-5.x"]})
        return {}
    monkeypatch.setattr(m, "net_module", lambda: types.SimpleNamespace(running=running))
    live = m.live_registry()
    if scenario == "sad":
        assert live == {} and m.unused_reason("fetch", live)
    else:
        assert m.unused_reason("fetch", live) is None
        assert m.unused_reason("fetch", live, ending="claude-1") is None


def test_a_clock_set_back_keeps_what_was_used_a_moment_ago(scenario):
    """The grace of ten minutes counts from a time written by the wall clock: one set back (a time in the future) is
    taken as recent - never as long ago - within a day; a time days ahead is a clock that was wrong, not a start."""
    now = time.time()
    server("fetch", **started_for("claude-1"), started=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 3600)))
    if scenario == "happy":  # started "in an hour": the clock went back
        assert m.unused_reason("fetch", {}, ending="claude-9") is None
    elif scenario == "sad":  # reused "in an hour"
        server("shared", **started_for("claude-0"))
        m.write_private(m.state_dir("shared") / m.IN_USE_FILE, {"run": "codex-7", "time": now + 3600})
        assert m.used_recently("shared", now=now) is True
    else:  # days ahead: no start of a clock that goes right
        server("ahead", **started_for("claude-1"), started=time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                                         time.gmtime(now + 10 * 86400)))
        assert m.unused_reason("ahead", {}, ending="claude-9")
        server("shared", **started_for("claude-0"))
        m.write_private(m.state_dir("shared") / m.IN_USE_FILE, {"run": "codex-7", "time": now + 10 * 86400})
        assert m.used_recently("shared", now=now) is False


def test_every_start_that_reuses_a_server_is_noted_not_only_the_last(scenario):
    """Two starts reuse a server while they prepare; the later one's note must not wipe the first's: when the later
    one ends (it failed), the first one, which registers its run only after its servers are up, still needs it."""
    server("fetch", **started_for("claude-1"))
    m.note_use("fetch", "codex-2")
    m.note_use("fetch", "codex-3")
    if scenario == "happy":  # codex-3 fails: codex-2 is preparing still
        assert m.unused_reason("fetch", {}, ending="codex-3") is None
    elif scenario == "sad":  # the only noted run is the ending one: nobody else
        (m.state_dir("fetch") / m.IN_USE_FILE).unlink()
        m.note_use("fetch", "codex-3")
        m.note_use("fetch", "codex-3")
        assert m.unused_reason("fetch", {}, ending="codex-3")
    else:  # an old note goes after the grace, a new one is added
        old = time.time() - 2 * m.UNUSED_GRACE
        m.write_private(m.state_dir("fetch") / m.IN_USE_FILE, {"run": "codex-2", "time": old})
        m.note_use("fetch", "codex-3")
        assert m.unused_reason("fetch", {}, ending="codex-3")
        notes = json.loads((m.state_dir("fetch") / m.IN_USE_FILE).read_text())
        assert [e["run"] for e in notes["uses"]] == ["codex-3"]


def test_a_live_attach_notes_the_run_it_attaches_to_a_server_that_runs(monkeypatch):
    """mcp attach NAME START --live: the run is registered long ago, but run.json names the server only after its
    relay is open: until then the note of its reuse (started_for's run: there is no a.run_id) keeps it."""
    seen = []
    monkeypatch.setattr(m, "note_use", lambda instance, run: seen.append((instance, run)))
    m.note_use_of(types.SimpleNamespace(started_for={"start": "web-1", "run": "claude-4"}), "fetch")
    m.note_use_of(types.SimpleNamespace(run_id="codex-2", started_for=None), "fetch")
    m.note_use_of(types.SimpleNamespace(started_for={"start": "web-1", "run": None}), "fetch")
    assert seen == [("fetch", "claude-4"), ("fetch", "codex-2"), ("fetch", None)]


def test_mcp_start_makes_a_running_server_the_persons_own(monkeypatch):
    """mcp start NAME on a server that a start started (it runs already) is the person's word: it stays when that
    start ends - as one started on its own."""
    server("fetch", **started_for("claude-1"))
    assert m.unused_reason("fetch", {})
    monkeypatch.setattr(m, "server_lock", lambda name, timeout=180: __import__("contextlib").nullcontext())
    m.claim_server("fetch")
    assert m.load_state("fetch").get("started_for") is None and m.unused_reason("fetch", {}) is None
    m.claim_server("never-ran")  # (nothing there: nothing made)
    assert not m.state_dir("never-ran").exists()


def test_whatever_stops_one_server_the_others_are_stopped_all_the_same(monkeypatch):
    """A Podman command that fails or times out while one server is stopped (not only an OSError or ValueError) leaves
    that one and goes on: a run's end ends the servers it can."""
    import subprocess
    server("a-one", **started_for("claude-1"))
    server("b-one", **started_for("claude-1"))
    server("c-one", **started_for("claude-1"))
    done = []
    monkeypatch.setattr(m, "server_lock", lambda name, timeout=180: __import__("contextlib").nullcontext())

    def stop(name, timeout=30, quiet=False):
        if name == "a-one":
            raise subprocess.TimeoutExpired("podman", 5)
        if name == "b-one":
            raise RuntimeError("pod gone")
        done.append(name)
    monkeypatch.setattr(m, "stop_locked", stop)
    found = m.stop_unused(runs={}, out=lambda line: None)
    assert done == ["c-one"] and [x["stopped"] for x in found] == [False, False, True]


def test_a_server_whose_launcher_still_prepares_its_start_is_kept_past_the_grace():
    """Review of the leftover ending: the only guard while a start prepares (its servers up, its run not registered
    yet) was ten minutes; a long preparation (a big workspace hashed, Tor's bootstrap, kits) was longer, and gc or the
    daily pass ended the server of a start that had not begun. The launcher that started it is recorded; while it
    runs, the server is its start's."""
    import os
    me = {"pid": os.getpid(), "pid_start": m.net_module().process_start(os.getpid())}
    server("fetch", started_for={"run": "claude-1", "start": None, "launcher": me})
    assert m.unused_reason("fetch", {}) is None, "its launcher runs: still preparing"
    gone = {"pid": 2 ** 22 + 7, "pid_start": 1}
    server("fetch", started_for={"run": "claude-1", "start": None, "launcher": gone})
    assert m.unused_reason("fetch", {}) is not None, "its launcher is gone: nobody uses it"
