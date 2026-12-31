"""Copy/move review round 2 (2026-12-29), through the real entry point (./sandbox-ai, three users as machines:
live_fakes.py): a move whose start at the target failed is finished by one command (C6); a connection that ended
while the state was on its way is followed by a look at the target - kept there, complete: on with its start (C7)."""
from test_copymove_r1_live import hosts3, listed, leftovers, wrap  # noqa: F401

KEPT_THEN_DROPPED = '$REAL "$@" >/dev/null; echo "client_loop: send disconnect: Broken pipe" >&2; exit 255'


def resumes(host):
    """`sandbox-ai session resume ...` on HOST ends well (its words kept in HOST's folder "resumed"); the rest is real."""
    wrapper = host.home / ".local/bin/sandbox-ai"
    real = wrapper.resolve()
    wrapper.unlink()
    wrapper.write_text(f"""#!/bin/sh
case "$1 $2" in "session resume") echo "$@" > {host.directory}/resumed; exit 0 ;; esac
exec {real} "$@"
""")
    wrapper.chmod(0o755)


def test_a_move_whose_start_failed_there_is_finished_by_one_command(hosts3):
    here, one, _, _ = hosts3
    moved = here.run("session", "move", "s1", "ct1", timeout=600)
    text = moved.stdout + moved.stderr
    # (the fakes' Podman stops every start at its pod: imported there, its start failed)
    assert moved.returncode == 1 and "s1 was imported on ct1 as s1, but its start there failed" in text, text
    assert "start it there and finish the move: sandbox-ai session move s1 ct1 --finish" in text, text
    assert listed(one)["s1"]["state"] == "stopped" and listed(here)["s1"]["state"] == "stopped"
    resumes(one)  # (what stopped its start there is gone: its resume there works - the fakes start no terminal)
    finished = here.run("session", "move", "s1", "ct1", "--finish", timeout=600)
    text = finished.stdout + finished.stderr
    assert finished.returncode == 0, text
    assert "s1 runs on ct1 as s1" in text and "stopped here; its HOME stays until: sandbox-ai session delete s1" in text
    assert "Traceback" not in text and leftovers(here) == [] and leftovers(one) == []
    assert (one.directory / "resumed").read_text().split() == ["session", "resume", "s1"]
    again = here.run("session", "move", "s1", "ct2", "--finish", timeout=600)
    assert again.returncode == 1 and "ct2 has no session s1: nothing of s1 was kept there" in again.stdout + \
        again.stderr, again.stdout + again.stderr


def test_a_state_kept_there_before_the_connection_ended_goes_on_with_its_start(hosts3):
    here, one, _, _ = hosts3
    wrap(one, KEPT_THEN_DROPPED)
    copied = here.run("session", "copy", "s1", "ct1", timeout=600)
    text = copied.stdout + copied.stderr
    assert "ct1 kept it, complete, as s1 (an import keeps a session only once every file is checked): going on " \
           "with its start there" in text, text
    assert "may have kept" not in text and "s1 was imported on ct1 as s1, but its start there failed" in text, text
    assert "s1" in listed(one) and leftovers(one) == []
