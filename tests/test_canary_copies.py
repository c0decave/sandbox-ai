"""What a canary paused runs on only after the human's explicit canary answer - in this start or in any copy of it
(live audit round 6: G1, G2). Through ./sandbox-ai on fake hosts (tests/live_fakes.py), with the paused session of
tests/test_canary_pause_rule.py: a stop keeps the canary's mark on the kept start (the list says so, its resume asks
the gate), and a copy, a duplicate or an export goes through the gate and arrives marked wherever it is imported."""
import json

import pytest

from live_fakes import Host
from test_canary_pause_rule import WHAT, count, host, paused, refusal  # noqa: F401 - fixtures

MARK = "canary-mark"


def row(machine, name, env=None):
    rows = json.loads(machine.run("list", "--all", "--json", env=env or {}).stdout)
    found = [entry for entry in rows if entry.get("name") == name]
    return found[0] if found else None


def refused(done, name="q1"):
    text = " ".join((done.stdout + done.stderr).split())
    assert done.returncode != 0, text[-800:]
    assert "paused by a canary" in text and f"canaries resume {name}" in text and "Traceback" not in text, text[-1500:]
    return text


# --- G2: stop, then resume -------------------------------------------------------------------------------------

def test_a_stop_keeps_the_canarys_mark_and_the_list_says_so(paused):
    machine, env, marker = paused
    assert machine.run("stop", "q1", env=env).returncode == 0
    assert not marker.exists() and (marker.parent / MARK).read_text().startswith("canary")
    found = row(machine, "q1", env)
    assert found["state"] == "stopped" and found["paused_by"] == "canary" and found["canary"] == WHAT, found
    shown = machine.run("list", "--all", env=env).stdout
    assert "stopped; a canary had paused it" in shown, shown


@pytest.mark.parametrize("words", [("resume", "q1"), ("resume", "q1", "--fix"), ("qwen", "--session", "q1"),
                                   ("resume", "q1", "--restart", "--fix")])
def test_after_a_stop_nothing_but_the_answer_starts_it_again(paused, words):
    machine, env, marker = paused
    assert machine.run("stop", "q1", env=env).returncode == 0
    pods = count(machine, "pod", "create")
    text = refused(machine.run(*words, env=env))
    assert count(machine, "pod", "create") == pods, text
    assert row(machine, "q1", env)["paused_by"] == "canary"


def test_after_a_stop_a_terminal_asks_with_the_canary_named(paused):
    from test_fixes_e2e import flat, on_terminal
    machine, env, marker = paused
    assert machine.run("stop", "q1", env=env).returncode == 0
    pods = count(machine, "pod", "create")
    status, said = on_terminal(machine, "resume", "q1", answers=[("[y/N]", "n")], env=env)
    text = flat(said)
    assert status != 0 and "paused by a canary" in text and WHAT in text and "start it again now?" in text, said[-1500:]
    assert count(machine, "pod", "create") == pods and (marker.parent / MARK).exists()


def test_the_explicit_answer_takes_the_mark_off_a_stopped_start(paused):
    machine, env, marker = paused
    assert machine.run("stop", "q1", env=env).returncode == 0
    done = machine.run("canaries", "resume", "q1", env=env)
    assert done.returncode == 0 and "has ended" in done.stdout, done.stdout + done.stderr
    assert not (marker.parent / MARK).exists() and not row(machine, "q1", env).get("paused_by")


def test_the_answer_while_it_is_paused_takes_the_mark_off_too(paused):
    machine, env, marker = paused
    (marker.parent / MARK).write_text(f"canary\n{WHAT}\n")  # (canary.py writes both)
    assert machine.run("canaries", "resume", "q1", env=env).returncode == 0
    assert not marker.exists() and not (marker.parent / MARK).exists()
    assert machine.run("stop", "q1", env=env).returncode == 0
    assert not row(machine, "q1", env).get("paused_by")


def test_the_humans_own_pause_leaves_no_mark_at_a_stop(paused):
    machine, env, marker = paused
    marker.write_text("")
    assert machine.run("stop", "q1", env=env).returncode == 0
    assert not (marker.parent / MARK).exists() and not row(machine, "q1", env).get("paused_by")


# --- G1: a copy never runs unasked ------------------------------------------------------------------------------

@pytest.fixture
def there(paused, tmp_path):
    machine, env, marker = paused
    other = Host(tmp_path / "there")
    other.add_image("localhost/qwen-sandbox:latest")
    machine.route_ssh("user@192.0.2.9", other)
    assert machine.run("hosts", "add", "ct1", "user@192.0.2.9", env=env).returncode == 0
    return other


@pytest.mark.parametrize("words", [("session", "copy", "q1", "ct1"), ("session", "copy", "q1", "ct1", "--yes", "--fix"),
                                   ("session", "move", "q1", "ct1", "--yes", "--fix")])
def test_a_copy_to_a_host_is_refused_without_a_terminal(paused, there, words):
    machine, env, marker = paused
    text = refused(machine.run(*words, f"--map={machine.workspace}={there.workspace}", env=env, timeout=600))
    assert row(there, "q1") is None, text
    assert marker.read_text().startswith("canary") and count(machine, "pod", "unpause") == 0


def test_a_copy_of_a_stopped_marked_session_is_refused_too(paused, there):
    machine, env, marker = paused
    assert machine.run("stop", "q1", env=env).returncode == 0
    refused(machine.run("session", "copy", "q1", "ct1", f"--map={machine.workspace}={there.workspace}", "--yes",
                        "--fix", env=env, timeout=600))
    assert row(there, "q1") is None


def test_a_duplicate_is_refused_without_a_terminal(paused):
    machine, env, marker = paused
    refused(machine.run("session", "duplicate", "q1", "q2", env=env, timeout=600))
    assert row(machine, "q2", env) is None


def test_an_export_is_refused_without_a_terminal(paused, tmp_path):
    machine, env, marker = paused
    archive = tmp_path / "q1.tar.gz"
    refused(machine.run("session", "export", "q1", str(archive), env=env, timeout=600))
    assert not archive.exists()


def exported_on_a_terminal(machine, env, archive):
    from test_fixes_e2e import flat, on_terminal
    status, said = on_terminal(machine, "session", "export", "q1", str(archive), answers=[("[y/N]", "y")], env=env)
    text = flat(said)
    assert status == 0 and "paused by a canary" in text and WHAT in text, said[-1500:]
    return text


def test_an_export_on_a_terminal_asks_and_the_import_arrives_marked_and_gated(paused, tmp_path):
    machine, env, marker = paused
    other = Host(tmp_path / "other")
    other.add_image("localhost/qwen-sandbox:latest")
    archive = tmp_path / "q1.tar.gz"
    exported_on_a_terminal(machine, env, archive)
    assert marker.read_text().startswith("canary"), "the source stays paused"
    done = other.run("session", "import", str(archive), f"--map={machine.workspace}={other.workspace}", "--yes")
    assert done.returncode == 0, done.stderr[-1500:]
    assert "a canary had paused it" in done.stdout + done.stderr, done.stdout + done.stderr
    found = row(other, "q1")
    assert found["state"] == "stopped" and found["paused_by"] == "canary" and found["canary"] == WHAT, found
    pods = count(other, "pod", "create")
    refused(other.run("resume", "q1", "--fix", env={"FAKE_PODMAN_RUN": "0:0"}))
    assert count(other, "pod", "create") == pods
    assert other.run("canaries", "resume", "q1").returncode == 0 and not row(other, "q1").get("paused_by")


def test_a_duplicate_on_a_terminal_asks_and_its_resume_is_gated(paused):
    from test_fixes_e2e import flat, on_terminal
    machine, env, marker = paused
    status, said = on_terminal(machine, "session", "duplicate", "q1", "q2", answers=[("[y/N]", "y")], env=env)
    assert status == 0 and "paused by a canary" in flat(said), said[-1500:]
    found = row(machine, "q2", env)
    assert found["state"] == "stopped" and found["paused_by"] == "canary", found
    pods = count(machine, "pod", "create")
    refused(machine.run("resume", "q2", env=env), "q2")
    assert count(machine, "pod", "create") == pods and marker.read_text().startswith("canary")


def test_a_marked_archive_is_one_an_older_import_refuses(paused, tmp_path):
    """The mark travels as the archive's version: an import that does not know it reads "made by a newer sandbox-ai
    ... update this one" (its own check of the version) instead of keeping an unmarked copy."""
    import io
    import tarfile
    machine, env, marker = paused
    archive = tmp_path / "q1.tar.gz"
    exported_on_a_terminal(machine, env, archive)
    with tarfile.open(archive) as tar:
        member = next(m for m in tar.getmembers() if m.name.endswith("/manifest.json"))
        manifest = json.loads(tar.extractfile(member).read())
    assert manifest["version"] == 3 and manifest["parts"]["canary"]["said"] == WHAT, manifest["version"]
    assert io  # (kept simple: the version is what an older import compares)


def test_a_copy_on_a_terminal_arrives_marked_and_is_not_started_there(paused, there):
    from test_fixes_e2e import flat, on_terminal
    machine, env, marker = paused
    status, said = on_terminal(machine, "session", "copy", "q1", "ct1", f"--map={machine.workspace}={there.workspace}",
                               answers=[("[y/N]", "y")], env=env, timeout=600)
    text = flat(said)
    assert "paused by a canary" in text and WHAT in text, said[-2000:]
    found = row(there, "q1")
    assert found and found["state"] == "stopped" and found["paused_by"] == "canary", (found, said[-2000:])
    assert count(there, "pod", "create") == 0, "never started there"
    assert "canaries resume q1" in text and status == 0, said[-2000:]
    assert marker.read_text().startswith("canary")


def test_a_relayed_copy_from_the_host_is_refused_and_names_that_host(paused, tmp_path):
    """`session copy HOST:NAME local` (the app's and the web's way too): the export on HOST has nobody to ask - its
    refusal comes back with the canary named and the answer's command for that host; nothing is imported here."""
    machine, env, marker = paused
    driver = Host(tmp_path / "driver")
    driver.route_ssh("user@192.0.2.8", machine)
    assert driver.run("hosts", "add", "src", "user@192.0.2.8").returncode == 0
    done = driver.run("session", "copy", "src:q1", "local", "--yes", "--fix", timeout=600)
    text = " ".join((done.stdout + done.stderr).split())
    assert done.returncode != 0 and "paused by a canary" in text and WHAT in text, text[-1500:]
    assert "hosts run src -- canaries resume q1" in text, text[-1500:]
    assert row(driver, "q1") is None and marker.read_text().startswith("canary")


# --- live round 7 (H4): a fresh run from a marked session's settings is allowed, but said - and asked before a start

NOTE = "a canary had paused q1"


def sessions(machine, env=None):
    return sorted(entry["name"] for entry in json.loads(machine.run("list", "--all", "--json", env=env or {}).stdout))


def test_new_from_of_a_marked_session_says_the_canary_and_starts_nothing(paused):
    """Its settings as a command line: no conversation, no HOME - allowed, with one line that names the canary."""
    machine, env, marker = paused
    pods = count(machine, "pod", "create")
    done = machine.run("session", "new-from", "q1", env=env)
    said = " ".join((done.stdout + done.stderr).split())
    assert done.returncode == 0 and NOTE in said and WHAT in said and "not started" in said, said[-1500:]
    assert said.count(NOTE) == 1
    plan = json.loads(machine.run("session", "new-from", "q1", "--json", env=env).stdout)
    assert plan["canary"] == WHAT and plan["started"] is False, plan
    assert count(machine, "pod", "create") == pods and marker.read_text().startswith("canary")
    marker.write_text("")  # (the human's own pause: nothing said, nothing in the plan)
    done = machine.run("session", "new-from", "q1", "--json", env=env)
    assert "canary" not in json.loads(done.stdout) and "canary" not in done.stderr, done.stdout + done.stderr


@pytest.mark.parametrize("more", [(), ("--json",)])
def test_new_from_with_start_is_refused_without_a_terminal(paused, more):
    machine, env, marker = paused
    pods, before = count(machine, "pod", "create"), sessions(machine, env)
    text = refused(machine.run("session", "new-from", "q1", "--start", *more, env={**env, "SANDBOX_AI_FIX": "1"}))
    assert "start a new run with its settings" in text, text[-1500:]
    assert count(machine, "pod", "create") == pods and sessions(machine, env) == before, "a new run was started"
    assert marker.read_text().startswith("canary")
    assert machine.run("stop", "q1", env=env).returncode == 0  # (stopped with the mark on it: the same)
    refused(machine.run("session", "new-from", "q1", "--start", *more, env=env))
    assert count(machine, "pod", "create") == pods and sessions(machine, env) == before


def test_new_from_with_start_on_a_terminal_asks_once_and_a_no_starts_nothing(paused):
    from test_fixes_e2e import flat, on_terminal
    machine, env, marker = paused
    pods, before = count(machine, "pod", "create"), sessions(machine, env)
    status, said = on_terminal(machine, "session", "new-from", "q1", "--start", answers=[("[y/N]", "n")], env=env)
    text = flat(said)
    assert status != 0 and "q1 is paused by a canary" in text and WHAT in text, said[-1500:]
    assert "start a new run with its settings now? [y/N]" in text and text.count("[y/N]") == 1, said[-1500:]
    assert count(machine, "pod", "create") == pods and sessions(machine, env) == before
    assert marker.read_text().startswith("canary")


def test_new_from_with_start_on_a_terminal_starts_the_new_run_after_a_yes_and_the_source_stays_paused(paused):
    from test_fixes_e2e import flat, on_terminal
    machine, env, marker = paused
    pods = count(machine, "pod", "create")
    status, said = on_terminal(machine, "session", "new-from", "q1", "--start", "--name", "q9",
                               answers=[("[y/N]", "y")], env={**env, "FAKE_PODMAN_RUN": "0:0"}, timeout=300)
    text = flat(said)
    assert "start a new run with its settings now? [y/N]" in text and text.count("[y/N]") == 1, said[-2000:]
    # (the fake sandbox ends at once, so the start says so: what counts is that it was begun, as a run of its own)
    assert count(machine, "pod", "create") == pods + 1 and "starting the sandbox" in text, said[-2000:]
    assert marker.read_text().startswith("canary") and count(machine, "pod", "unpause") == 0, "the source ran on"
    assert not (row(machine, "q9", env) or {}).get("paused_by")  # (nothing of the paused one in it)
    assert row(machine, "q1", env)["paused_by"] == "canary"


@pytest.mark.parametrize("words", [("--config-only",), ("--config-only", "--yes", "--fix")])
def test_a_config_only_copy_is_refused_without_a_terminal(paused, there, words):
    """`session copy NAME HOST --config-only` starts a new run there with its settings: asked first, never --fix's."""
    machine, env, marker = paused
    text = refused(machine.run("session", "copy", "q1", "ct1", *words, f"--map={machine.workspace}={there.workspace}",
                               env=env, timeout=600))
    assert "start a new run with its settings" in text, text[-1500:]
    assert row(there, "q1") is None and count(there, "pod", "create") == 0
    assert marker.read_text().startswith("canary") and count(machine, "pod", "unpause") == 0


def test_a_config_only_check_says_the_canary_and_starts_nothing(paused, there):
    machine, env, marker = paused
    done = machine.run("session", "copy", "q1", "ct1", "--config-only", "--check",
                       f"--map={machine.workspace}={there.workspace}", env=env, timeout=600)
    said = " ".join((done.stdout + done.stderr).split())
    assert done.returncode == 0 and "checked, not started" in said, said[-1500:]
    assert said.count(NOTE) == 1 and WHAT in said, said[-1500:]
    assert count(there, "pod", "create") == 0


def test_a_config_only_copy_on_a_terminal_asks_once_and_starts_a_run_of_its_own_there(paused, there):
    from test_fixes_e2e import flat, on_terminal
    machine, env, marker = paused
    status, said = on_terminal(machine, "session", "copy", "q1", "ct1", "--config-only",
                               f"--map={machine.workspace}={there.workspace}", answers=[("[y/N]", "n")], env=env,
                               timeout=600)
    assert status != 0 and "start a new run with its settings now? [y/N]" in flat(said), said[-1500:]
    assert count(there, "pod", "create") == 0 and row(there, "q1") is None
    status, said = on_terminal(machine, "session", "copy", "q1", "ct1", "--config-only",
                               f"--map={machine.workspace}={there.workspace}", answers=[("[y/N]", "y"), ("[Y/n]", "n")],
                               env=env, timeout=600)  # ([Y/n]: no login there - logging in there is offered)
    text = flat(said)
    # (the fake Podman there stops at the pod: what counts is that the start there was begun, after one question)
    assert text.count("[y/N]") == 1 and "starting it on ct1" in text, said[-2000:]
    assert count(there, "pod", "create") == 1 and not (row(there, "q1") or {}).get("paused_by")
    assert marker.read_text().startswith("canary") and count(machine, "pod", "unpause") == 0


def test_a_fresh_run_is_gated_where_its_settings_are_read():
    """Both makers of a fresh run from a session's settings ask transfer_canary.fresh before anything starts."""
    import ast
    from test_canary_pause_rule import ROOT
    for file, function, before in (("session_new.py", "run_new_from", "subprocess.run("),
                                   ("sessions_03_stop_delete_list_transfer_cli.py", "copy_to_host_steps", "run(host")):
        text = (ROOT / "sandbox" / file).read_text()
        node = next(n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef) and n.name == function)
        body = "\n".join(text.splitlines()[node.lineno - 1:node.end_lineno])
        assert "transfer_canary" in body and ".fresh(" in body and body.index(".fresh(") < body.index(before), \
            f"{function}: the canary is asked about before {before}"


# --- live round 7, the low findings: a host's hints as this machine types them, no hint at a refused resume -------

@pytest.fixture
def driver(paused, tmp_path):
    """Another machine that knows the paused session's machine as its host src."""
    machine, env, marker = paused
    made = Host(tmp_path / "driver")
    made.route_ssh("user@192.0.2.8", machine)
    assert made.run("hosts", "add", "src", "user@192.0.2.8").returncode == 0
    return made


def test_a_hosts_refusal_names_its_answer_as_this_machine_types_it(paused, driver):
    """`session new-from NAME --host HOST --start` (and every `session ... --host HOST` that host refuses): the
    refusal named `sandbox-ai canaries resume NAME` - typed here, that asks this machine about a session it has not."""
    machine, env, marker = paused
    pods = count(machine, "pod", "create")
    done = driver.run("session", "new-from", "q1", "--host", "src", "--start", timeout=600)
    text = " ".join((done.stdout + done.stderr).split())
    assert done.returncode != 0 and "paused by a canary" in text and WHAT in text, text[-1500:]
    assert "sandbox-ai hosts run src -- canaries resume q1" in text, text[-1500:]
    assert "sandbox-ai canaries resume q1" not in text, text[-1500:]
    assert count(machine, "pod", "create") == pods and marker.read_text().startswith("canary")


def test_a_refused_move_from_a_host_names_no_resume(paused, driver):
    """The relayed move of a session a canary paused is refused there; "may still be paused on src: ... session resume
    q1" came after it - the command the rule refuses, for a pause this move never made."""
    machine, env, marker = paused
    done = driver.run("session", "move", "src:q1", "local", "--yes", "--fix", timeout=600)
    text = " ".join((done.stdout + done.stderr).split())
    assert done.returncode != 0 and "paused by a canary" in text, text[-1500:]
    assert "hosts run src -- canaries resume q1" in text, text[-1500:]
    assert "may still be paused" not in text and "session resume q1" not in text, text[-1500:]
    assert marker.read_text().startswith("canary") and count(machine, "pod", "unpause") == 0


def test_an_import_that_replaces_a_marked_session_says_so(paused, tmp_path):
    """`session import FILE --replace` over a session that was stopped with a canary's mark: allowed (a delete is),
    and said - before, the mark went without a word."""
    machine, env, marker = paused
    marker.write_text("")  # (an archive of the session without a mark: the human's own pause)
    archive = tmp_path / "plain.tar.gz"
    done = machine.run("session", "export", "q1", str(archive), env=env, timeout=600)
    assert done.returncode == 0, done.stderr[-1500:]
    marker.write_text(f"canary\n{WHAT}\n")
    assert machine.run("stop", "q1", env=env).returncode == 0
    assert row(machine, "q1", env)["paused_by"] == "canary"
    done = machine.run("session", "import", str(archive), "--replace", "--yes", env=env, timeout=600)
    said = " ".join((done.stdout + done.stderr).split())
    assert done.returncode == 0, said[-1500:]
    assert "had been paused by a canary" in said and WHAT in said and "its mark went with it" in said, said[-1500:]
    assert not row(machine, "q1", env).get("paused_by")
