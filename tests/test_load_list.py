"""User 2026-12-30: warnings when a sandbox keeps working at its limits. `sandbox-ai list` marks a running start that
works at 80 % or more of its memory, swap or CPU limit for most of the last 10 minutes (the system monitor's live
record, load_watch.py) - "load" in --json, ", at limit" by its state and one short line below the table with the
command that raises the limit; `session status` says it too. Quiet when nothing is at a limit."""
import json
import time

from test_starts import isolated, make_start, register, sessions, st  # noqa: F401
from cli_render_helpers import coloured, plain, terminal

GIB = 1 << 30


def live(run, *warnings, updated=None):
    """The monitor's live record of RUN (its recorder's) with WARNINGS."""
    folder = st.state_root() / "monitor" / "live"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{run}.json").write_text(json.dumps({
        "run": run, "updated": int(updated or time.time()), "interval": 10, "sample": {"mem": 7 * GIB},
        "warnings": list(warnings)}))


def load_warning(run, resource="memory", percent=91.0, limit=8 * GIB, critical=False, option="--memory", value="12g"):
    kind = f"load-{resource}" + ("-95" if critical else "")
    return {"kind": kind, "level": "error" if critical else "warning", "since": int(time.time()) - 600,
            "values": {"percent": percent, "limit": limit, "seconds": 540, "window": 600},
            "text": f"web worked at {percent:.0f} % of its {resource} limit", "advice": "raise it",
            "argv": ["limits", run, option, value]}


def listed(argv=()):
    lines = []
    assert st.main(["list", *argv], out=lines.append) == 0
    return lines


def test_list_json_carries_the_load_of_a_running_start(tmp_path):
    register("claude-0000aaaa", name="web")
    register("claude-1111bbbb", name="calm")
    live("claude-0000aaaa", load_warning("claude-0000aaaa"),
         load_warning("claude-0000aaaa", "cpu", 97.0, 2.0, True, "--cpus", "4"),
         {"kind": "memory", "level": "warning", "since": 1, "values": {"used": 1}})
    live("claude-1111bbbb", {"kind": "memory", "level": "warning", "since": 1, "values": {"used": 1}})
    found = {e["name"]: e for e in json.loads("\n".join(listed(["--json"])))}
    load = found["web"]["load"]
    assert [(entry["resource"], entry["level"]) for entry in load] == [("memory", "warning"), ("cpu", "critical")]
    assert load[1]["argv"] == ["limits", "claude-0000aaaa", "--cpus", "4"] and load[1]["percent"] == 97.0
    assert found["calm"]["load"] == []
    # --watch (the app's and the web's) carries it too
    lines = []
    assert st.main(["list", "--json", "--watch", "--timeout", "0"], out=lines.append) == 0
    (entry,) = [e for e in json.loads("\n".join(lines))["entries"] if e["name"] == "web"]
    assert entry["load"][0]["resource"] == "memory"


def test_a_stale_live_record_is_no_load(tmp_path):
    register("claude-0000aaaa", name="web")
    live("claude-0000aaaa", load_warning("claude-0000aaaa"), updated=time.time() - 3600)
    (entry,) = json.loads("\n".join(listed(["--json"])))
    assert entry["load"] == []


def test_the_table_marks_it_by_its_state_and_says_the_command_below(tmp_path, monkeypatch):
    terminal(monkeypatch, True, columns=120)
    register("claude-0000aaaa", name="web")
    register("claude-1111bbbb", name="calm")
    live("claude-0000aaaa", load_warning("claude-0000aaaa", critical=True, percent=97.0))
    lines = listed()
    text, shown = "\n".join(lines), [plain(line) for line in lines]
    [row] = [line for line in shown if line.startswith("web ") and "running" in line]
    assert "running, at limit" in row
    [calm] = [line for line in shown if line.startswith("calm ")]
    assert "at limit" not in calm
    said = [line for line in shown if "works at" in line]
    assert len(said) == 1 and said[0].startswith("web works at 97 % of its memory limit"), shown
    assert "sandbox-ai limits web --memory 12g" in said[0]
    assert coloured(text, "31", "web works at")  # (95 % and more: red)


def test_quiet_when_nothing_works_at_a_limit(tmp_path, monkeypatch):
    terminal(monkeypatch, False, columns=120)
    register("claude-0000aaaa", name="web")
    shown = listed()
    assert not any("at limit" in line or "works at" in line for line in shown)


def test_session_status_says_it_with_the_command(tmp_path, monkeypatch):
    terminal(monkeypatch, False, columns=120)
    make_start("web", tmp_path, pid=4321, run="claude-0000aaaa")
    live("claude-0000aaaa", load_warning("claude-0000aaaa", "swap", 88.0, 2 * GIB, option="--swap", value="3g"))
    lines = []
    found = sessions.details("web")
    assert [entry["resource"] for entry in found["load"]] == ["swap"]
    lines = []
    sessions.show_status("web", out=lines.append)
    text = "\n".join(plain(line) for line in lines)
    assert "at limit" in text and "swap 88 %" in text and "sandbox-ai limits web --swap 3g" in text
    # nothing at a limit: no such line
    live("claude-0000aaaa")
    lines = []
    sessions.show_status("web", out=lines.append)
    assert "at limit" not in "\n".join(lines)
