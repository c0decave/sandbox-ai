"""Copy/move review round 1 (2026-12-29), through the real entry point (./sandbox-ai, three users as machines:
live_fakes.py): copies and moves that end badly on the way end in a clear state - never a half-copied session there,
never anything lost or left paused where it came from - and say what happened in words that fit it."""
import json

import pytest

from live_fakes import Host


@pytest.fixture
def hosts3(tmp_path):
    here, one, two = Host(tmp_path / "here"), Host(tmp_path / "one"), Host(tmp_path / "two")
    project = here.home / "src" / "proj"
    project.mkdir(parents=True)
    (project / "a.txt").write_text("one")
    started = here.run("claude", "--name", "s1", "--workspace", str(project), env={"FAKE_PODMAN_RUN": "0:0"})
    assert started.returncode == 0, started.stderr
    here.route_ssh("user@192.0.2.9", one)
    here.route_ssh("user@192.0.2.10", two)
    assert here.run("hosts", "add", "ct1", "user@192.0.2.9").returncode == 0
    assert here.run("hosts", "add", "ct2", "user@192.0.2.10").returncode == 0
    return here, one, two, project


def listed(host):
    done = host.run("list", "--all", "--json")
    assert done.returncode == 0, done.stderr
    return {entry["name"]: entry for entry in json.loads(done.stdout)}


def leftovers(host):
    root = host.home / ".local/state/sandbox-ai/sessions"
    return [p.name for p in root.iterdir() if p.name.startswith((".transfer-", ".import-"))] if root.is_dir() else []


def wrap(host, body):
    """`sandbox-ai session import - ...` (not a --check) on HOST does BODY (sh; $REAL: the real one) instead."""
    wrapper = host.home / ".local/bin/sandbox-ai"
    wrapper.parent.mkdir(parents=True, exist_ok=True)
    real = (wrapper.resolve() if wrapper.exists() else None) or __import__("live_fakes").ROOT / "sandbox-ai"
    wrapper.unlink(missing_ok=True)
    wrapper.write_text(f"""#!/bin/sh
REAL={real}
case " $* " in
  *" import - "*)
    case " $* " in *" --check "*) exec $REAL "$@" ;; esac
    {body} ;;
esac
exec $REAL "$@"
""")
    wrapper.chmod(0o755)


DROP = 'head -c 4096 >/dev/null; echo "client_loop: send disconnect: Broken pipe" >&2; exit 255'
TRUNCATED = 'head -c 3000 | $REAL "$@"; exit $?'


def test_a_move_whose_connection_ends_on_the_way_leaves_the_session_here_as_it_was(hosts3):
    here, one, _, project = hosts3
    wrap(one, DROP)
    target = one.home / "proj-there"
    moved = here.run("session", "move", "s1", "ct1", "--with-workspace", f"--map={project}={target}", timeout=600)
    text = moved.stdout + moved.stderr
    assert moved.returncode == 1, text
    assert "the connection to ct1 ended (exit status 255) while the state was on its way" in text, text
    assert "here the session is as it was" in text and "Traceback" not in text, text
    assert "s1" not in listed(one) and not target.exists()
    assert listed(here)["s1"]["state"] == "stopped" and (project / "a.txt").read_text() == "one"
    assert leftovers(here) == [] and leftovers(one) == []


def test_a_state_cut_short_is_refused_there_and_nothing_of_it_is_kept(hosts3):
    here, one, _, project = hosts3
    wrap(one, TRUNCATED)
    target = one.home / "proj-there"
    copied = here.run("session", "copy", "s1", "ct1", "--with-workspace", f"--map={project}={target}", timeout=600)
    text = copied.stdout + copied.stderr
    assert copied.returncode == 1 and "the archive is damaged" in text, text
    assert "--map LOCAL=REMOTE" not in text, "no hint at folders: no folder stopped it (C4)"
    assert "s1" not in listed(one) and not target.exists() and leftovers(one) == []


def test_a_relayed_move_whose_connection_to_the_target_ends_keeps_it_at_its_host(hosts3):
    here, one, two, _ = hosts3
    here.run("session", "copy", "s1", "ct1", timeout=600)  # (its start there fails with the fakes: it is kept there)
    assert "s1" in listed(one)
    wrap(two, DROP)
    moved = here.run("session", "move", "ct1:s1", "ct2", timeout=600)
    text = moved.stdout + moved.stderr
    assert moved.returncode == 1, text
    assert "cannot be imported" not in text, text
    assert "the connection to ct2 ended (exit status 255) while the state was on its way" in text, text
    assert "on ct1 the session is as it was" in text, text
    assert "s1" in listed(one) and "s1" not in listed(two)
    assert leftovers(one) == [] and leftovers(two) == []


def test_a_relayed_move_whose_start_fails_there_names_that_hosts_commands_and_keeps_the_source(hosts3):
    here, one, two, _ = hosts3
    here.run("session", "copy", "s1", "ct1", timeout=600)
    moved = here.run("session", "move", "ct1:s1", "ct2", timeout=600)
    text = moved.stdout + moved.stderr
    # (the fakes' Podman stops every start at its pod: the start there fails after the import there)
    assert moved.returncode == 1 and "s1 was imported on ct2 as s1, but its start there failed" in text, text
    assert "check the host with: sandbox-ai hosts run ct2 -- doctor" in text, text
    assert "s1 stays on ct1 as it was" in text and listed(one)["s1"]["state"] == "stopped"
