"""User 2026-12-04: a sandbox started before 0.2.61 still refused large binary uploads after the host had the fix - a
running sandbox keeps the proxy and runtime of the sandbox-ai that started it, and nothing said so. `sandbox-ai list`
says, below its table, which running starts an older sandbox-ai started and how to give them the installed one."""
from test_starts import isolated, scenario, st  # noqa: F401
from launcher_source import launcher_source  # noqa: E402


def entry(name, version, state="running"):
    return {"name": name, "id": name, "kind": "session", "agent": "claude", "backend": "podman", "state": state,
            "home": "own", "keep": True, "mode": "medium", "ask": "on", "attachable": True, "run": f"claude-{name}",
            "pid": 1, "started": "2026-12-04T10:00:00Z", "workspace": "/w", "mcp": [], "llm": None,
            "directory": f"/s/{name}", "run_dir": None, **({"version": version} if version is not None else {})}


def test_list_names_the_running_starts_an_older_sandbox_ai_started(monkeypatch):
    monkeypatch.setattr(st, "installed_version", lambda: "0.2.70")
    lines = []
    st.show([entry("old-one", "0.2.60"), entry("new-one", "0.2.70"), entry("unknown", None),
             entry("stopped-old", "0.2.50", state="stopped")], out=lines.append, colour=False, flat=True)
    # (notes below the table wrap at the width since the CLI tables of 0.2.91, each further line indented by 2)
    joined = "\n".join(lines).replace("\n  ", " ").splitlines()
    said = [line for line in joined if "older sandbox-ai" in line]
    assert said == ["old-one runs on an older sandbox-ai (0.2.60; installed: 0.2.70): sandbox-ai resume old-one --restart"]


def test_a_run_without_a_kept_start_is_told_to_be_ended_not_resumed(monkeypatch):
    """resume NAME --restart of a run that is no kept start is refused ("keeps nothing to start again with"): the
    line must not send the human there (review 2026-12-05 r4)."""
    monkeypatch.setattr(st, "installed_version", lambda: "0.2.70")
    lines = []
    plain = {**entry("plain", "0.2.60"), "kind": "run", "directory": None, "keep": False}
    st.show([plain], out=lines.append, colour=False, flat=True)
    said = [line for line in lines if "older sandbox-ai" in line]
    assert len(said) == 1 and "resume" not in said[0] and "sandbox-ai stop plain" in said[0], said


def test_nothing_is_said_when_every_start_runs_the_installed_one(monkeypatch):
    monkeypatch.setattr(st, "installed_version", lambda: "0.2.70")
    lines = []
    st.show([entry("a", "0.2.70"), entry("b", "0.2.71")], out=lines.append, colour=False, flat=True)
    assert not [line for line in lines if "older sandbox-ai" in line]


def test_the_entries_carry_the_version_their_run_records():
    assert st.version_tuple("0.2.61") > st.version_tuple("0.2.60")
    assert st.version_tuple("0.2.100") > st.version_tuple("0.2.99")
    assert st.version_tuple("garbage") is None and st.version_tuple(None) is None


def test_installed_version_is_the_launchers():
    import re
    from pathlib import Path
    text = launcher_source()
    assert st.installed_version() == re.search(r'^__version__ = "([^"]+)"', text, re.M).group(1)
