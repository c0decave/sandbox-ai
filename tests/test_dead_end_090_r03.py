"""Dead-end round R03 of the 0.2.90 gate (sessions, 2026-12-28): what a session command refused with only a line to
copy is asked about once on a terminal and done right there. Through the real ./sandbox-ai with a fake host."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402
from test_cli_direct_fix_r4 import stopped_session  # noqa: E402
from test_fixes_e2e import flat, on_terminal  # noqa: E402


@pytest.fixture
def host(tmp_path):
    return F.Host(tmp_path / "h")


# --- delete on a terminal: asked, not "repeat with --yes" ----------------------------------------------------------

@pytest.mark.parametrize("words", [("delete", "web"), ("session", "delete", "web")])
def test_delete_on_a_terminal_asks_instead_of_naming_yes(host, words):
    directory = stopped_session(host)
    status, said = on_terminal(host, *words, answers=[("[y/N]", "y")], timeout=120)
    assert status == 0 and not directory.exists(), said[-1500:]
    assert "repeat with --yes" not in flat(said) and "deleted" in said


def test_delete_on_a_terminal_declined_keeps_it(host):
    directory = stopped_session(host)
    status, said = on_terminal(host, "delete", "web", answers=[("[y/N]", "")], timeout=120)
    assert status != 0 and directory.is_dir(), said[-1500:]


def test_delete_without_a_terminal_still_names_yes(host):
    directory = stopped_session(host)
    done = host.run("delete", "web")
    assert done.returncode != 0 and "--yes" in done.stderr and directory.is_dir(), done.stderr


def supervisor(directory):
    """A process that stands for the session's supervisor (its command line names the session's tmux folder, as
    sessions.alive looks for), recorded in its session.json; ended by SIGTERM as the real one."""
    import json
    import subprocess
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", str(directory / "tmux")])
    data = json.loads((directory / "session.json").read_text())
    data["pid"] = process.pid
    (directory / "session.json").write_text(json.dumps(data))
    return process


def test_delete_of_a_running_session_offers_stop_then_delete(host):
    directory = stopped_session(host)
    process = supervisor(directory)
    try:
        done = host.run("delete", "web", "--yes")
        assert done.returncode != 0 and "Stop session web" in done.stderr and process.poll() is None, done.stderr
        status, said = on_terminal(host, "delete", "web", answers=[("stop it now, then delete it? [y/N]", "y")],
                                   timeout=120)
        assert status == 0 and not directory.exists(), said[-1500:]
        assert process.wait(timeout=10) is not None
    finally:
        if process.poll() is None:
            process.kill()


def test_a_damaged_start_is_deleted_after_one_question_on_a_terminal(host):
    directory = host.home / ".local/state/sandbox-ai/sessions" / "broken"
    (directory / "home").mkdir(parents=True)
    (directory / "session.json").write_text("{ not json")
    status, said = on_terminal(host, "delete", "broken", "--damaged", answers=[("Delete it now? [y/N]", "y")],
                               timeout=120)
    assert status == 0 and not directory.exists(), said[-1500:]


def test_a_damaged_start_whose_process_runs_offers_to_end_it(host):
    import subprocess
    directory = host.home / ".local/state/sandbox-ai/sessions" / "broken"
    (directory / "home").mkdir(parents=True)
    (directory / "session.json").write_text("{ not json")
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", str(directory / "tmux")])
    try:
        done = host.run("delete", "broken", "--damaged", "--yes")
        assert done.returncode != 0 and "a process still runs" in done.stderr and process.poll() is None
        status, said = on_terminal(host, "delete", "broken", "--damaged", "--yes",
                                   answers=[("end it now? [y/N]", "y")], timeout=120)
        assert status == 0 and not directory.exists(), said[-1500:]
        assert process.wait(timeout=10) is not None
    finally:
        if process.poll() is None:
            process.kill()


@pytest.mark.parametrize("words", [("rename", "broken", "fresh"), ("shell", "broken")])
def test_rename_and_shell_of_a_damaged_start_offer_its_removal(host, words):
    directory = host.home / ".local/state/sandbox-ai/sessions" / "broken"
    (directory / "home").mkdir(parents=True)
    (directory / "session.json").write_text("{ not json")
    done = host.run(*words)
    assert done.returncode != 0 and "sandbox-ai delete broken --damaged --yes" in flat(done.stderr), done.stderr
    assert "remove that directory" not in done.stderr
    status, said = on_terminal(host, *words, answers=[("Remove it with its directory now? [y/N]", "y")], timeout=120)
    assert status == 0 and not directory.exists(), said[-1500:]


def test_a_copy_to_this_machine_offers_the_duplicate(host):
    """`session copy NAME local` named `session duplicate NAME NEW` as the line to type; on a terminal it is offered
    (under a free name, or --as NAME) and done right there."""
    stopped_session(host)
    done = host.run("session", "copy", "web", "local")
    assert done.returncode != 0 and "session duplicate" in done.stderr, done.stderr
    status, said = on_terminal(host, "session", "copy", "web", "local",
                               answers=[("sandbox-ai session duplicate web web-2)? [Y/n]", ""),
                                        ("continue web-2 now", "n")], timeout=180)
    assert (host.home / ".local/state/sandbox-ai/sessions" / "web-2" / "session.json").is_file() or \
        any(json_name(path) == "web-2" for path in (host.home / ".local/state/sandbox-ai/sessions").iterdir()), \
        said[-2500:]
    assert status == 0, said[-2500:]


def json_name(directory):
    import json
    try:
        return json.loads((directory / "session.json").read_text()).get("name")
    except (OSError, ValueError):
        return None


def test_resume_with_a_workspace_of_a_running_session_offers_the_restart(host):
    """`resume NAME --workspace DIR` of a running session said "add --restart"; on a terminal the restart is asked
    (No first: what runs in it ends) and done right there."""
    directory = stopped_session(host)
    process = supervisor(directory)
    extra = host.directory / "extra"
    extra.mkdir()
    try:
        done = host.run("resume", "web", "--workspace", str(extra))
        assert done.returncode != 0 and "add --restart" in done.stderr, done.stderr
        status, said = on_terminal(host, "resume", "web", "--workspace", str(extra),
                                   answers=[("restart it with it now", "n")], timeout=120)
        assert status != 0 and "restart it with it now" in said and process.poll() is None, said[-1500:]
        status, said = on_terminal(host, "resume", "web", "--workspace", str(extra),
                                   answers=[("restart it with it now", "y")], timeout=180)
        assert "add --restart" not in flat(said), said[-2500:]
    finally:
        if process.poll() is None:
            process.kill()


# --- board import on a terminal: what it needs from the human is asked, not "resolve: --as / --value ..." ---------

def bundle_file(host, tmp_dir):
    """A bundle of a board with one value withheld (it looked like a secret) - written as `board export` writes one."""
    import json
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_board_bundle import bundle_of
    document = bundle_of(["--service", "db:image=postgres,env=POSTGRES_PASSWORD=<text:db-postgres-password>"],
                         values=[{"marker": "<text:db-postgres-password>", "label": "db POSTGRES_PASSWORD"}])
    path = tmp_dir / "demo.bundle.json"
    path.write_text(json.dumps(document))
    return path, document["name"]


def test_board_import_on_a_terminal_asks_what_it_needs(host, tmp_path):
    path, name = bundle_file(host, tmp_path)
    done = host.run("board", "import", str(path), "--yes")
    assert done.returncode == 1 and "--value db-postgres-password=VALUE" in done.stdout + done.stderr, done.stdout
    status, said = on_terminal(host, "board", "import", str(path),
                               answers=[("its value (not shown", "dev-only"), ("with these parts? [y/N]", "y"),
                                        ("start it now", "n")], timeout=120)
    assert status == 0 and "imported" in said, said[-2500:]
    # a second time: the name is taken - another name typed right there
    status, said = on_terminal(host, "board", "import", str(path),
                               answers=[("a new name", "demo-two"), ("its value (not shown", "dev-only"),
                                        ("with these parts? [y/N]", "y"), ("start it now", "n")], timeout=120)
    assert status == 0 and "demo-two imported" in said, said[-2500:]
    assert (host.home / ".config/sandbox-ai/boards/demo-two.json").is_file()


# --- team delete on a terminal: asked, not "add --yes" -------------------------------------------------------------

def test_team_delete_on_a_terminal_asks_instead_of_naming_yes(host):
    board = host.home / ".local/state/sandbox-ai/teams/crew/board"
    board.mkdir(parents=True)  # (a team whose record is damaged: its board folder is left)
    done = host.run("team", "delete", "crew")
    assert done.returncode != 0 and "add --yes" in done.stderr and board.is_dir(), done.stderr
    status, said = on_terminal(host, "team", "delete", "crew", answers=[("[y/N]", "y")], timeout=120)
    assert status == 0 and not board.parent.exists(), said[-2000:]
    assert "add --yes" not in said


# --- a delete while Podman does not answer (a Mac after a reboot: its machine is stopped) ---------------------------

def test_a_delete_while_podmans_machine_is_stopped_offers_its_start(tmp_path, monkeypatch):
    """`delete NAME` said "Podman does not answer ... try again once Podman answers": on a Mac whose machine is
    stopped its start (podman machine start NAME) is asked once on a terminal and run, then the delete goes on."""
    import importlib.util
    from types import SimpleNamespace
    spec = importlib.util.spec_from_file_location("sessions_r03_machine", Path(__file__).resolve().parents[1]
                                                  / "sandbox" / "sessions.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    key = "web"
    for path in (m.session_dir(key), m.session_dir(key) / "home"):
        path.mkdir(parents=True, exist_ok=True)
    m.save(key, {"agent": "codex", "options": [], "agent_args": [], "backend": "podman", "workspace": "/srv/w",
                 "cwd": "/", "created": "2026-12-18T10:00:00Z", "pod": "agent-session-web", "ready": True})
    started = []
    monkeypatch.setattr(m, "lost", lambda name, data: False if started else None)
    monkeypatch.setattr(m, "artex_volumes_of", lambda key, strict=False: [])
    launcher = m.launcher()
    fix = launcher.FIXES.fix("engine", "podman-machine", "Podman's machine podman-machine-default is stopped",
                             "start it (podman machine start)", [["podman", "machine", "start",
                                                                  "podman-machine-default"]])
    monkeypatch.setattr(launcher, "machine_fix", lambda a, platform=None, machine=None: fix)
    fixes = launcher.FIXES
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "y")
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: started.append(command) or (0, []))
    assert m.delete(key, yes=True) == 0
    assert started == [["podman", "machine", "start", "podman-machine-default"]]
    assert not m.session_dir(key).exists()
    # without a terminal: the refusal as before, with the machine's start named
    started.clear()
    (m.session_dir(key) / "home").mkdir(parents=True)
    m.save(key, {"agent": "codex", "options": [], "agent_args": [], "backend": "podman", "workspace": "/srv/w",
                 "cwd": "/", "created": "2026-12-18T10:00:00Z", "pod": "agent-session-web", "ready": True})
    monkeypatch.setattr(fixes, "on_terminal", lambda: False)
    with pytest.raises(ValueError, match="Podman does not answer.*podman machine start podman-machine-default"):
        m.delete(key, yes=True)
