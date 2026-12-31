"""Copy/move review round 3 (2026-12-29: concurrency and atomicity), through the real entry point (./sandbox-ai, users
as machines: live_fakes.py).

- R3-1: a resume of a session while its move runs started it here again (the move left it running here and there).
- R3-4: an export (`session export`, a relayed move's `export - --hold`) of a session whose move runs went ahead.
- R3-2: a relayed move holds the session paused on its host (export --hold) until it runs at the target; the next
  export, import or duplicate of any session on that host gave the pause back (its marker's owner had ended), while
  the relay was still importing and starting it there.
- R3-3: a second transfer of that held session went ahead: two moves of one session, each started at its target.
- R3-8: the project's MCP servers an import registered stayed registered when the import then failed."""
import json
import shutil
import subprocess
import time

import pytest

from live_fakes import Host
from test_copymove_r1_live import hosts3, listed, leftovers, wrap  # noqa: F401

HELD_IMPORT = 'touch {dir}/arrived; while [ ! -e {dir}/go ]; do sleep 0.1; done; exec $REAL "$@"'


def wait_for(check, seconds=60):
    deadline = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < deadline, "waited in vain"
        time.sleep(0.05)


def said(done):
    return " ".join((done.stdout + done.stderr).split())


def test_a_resume_or_an_export_while_its_move_runs_is_refused_and_names_the_move(hosts3):
    here, one, _, _ = hosts3
    wrap(one, HELD_IMPORT.format(dir=one.directory))
    move = here.popen("session", "move", "s1", "ct1")
    try:
        wait_for(lambda: (one.directory / "arrived").exists() or move.poll() is not None)
        assert move.poll() is None, move.communicate()
        resumed = here.run("resume", "s1", env={"FAKE_PODMAN_RUN": "0:0"})
        text = said(resumed)
        assert resumed.returncode != 0, text
        assert "a move to ct1 of s1 runs" in text and f"pid {move.pid}" in text, text
        assert "Traceback" not in text and not [c for c in here.calls() if c[:2] == ["pod", "create"]][1:], text
        exported = here.run("session", "export", "s1", str(here.directory / "s1.tar.gz"))
        text = said(exported)
        assert exported.returncode != 0 and "a move to ct1 of this session is running already" in text, text
        assert not (here.directory / "s1.tar.gz").exists()
    finally:
        (one.directory / "go").touch()
        move.communicate(timeout=600)
    assert listed(here)["s1"]["state"] == "stopped" and leftovers(here) == []


@pytest.fixture
def held(tmp_path):
    """The session r1 of qwen running on this user's machine (a real supervisor; the fakes' pod), then held for a
    relayed move as its host holds it (`session export r1 - --hold`, its archive sent elsewhere), and a stopped
    session s2 beside it."""
    from test_live_regressions import Relay, wait_for as waited
    host = Host(tmp_path)
    host.add_image("localhost/qwen-sandbox:latest")
    env = {"FAKE_PODMAN_RUN": "0:120"}
    directory = host.home / ".local/state/sandbox-ai/sessions/r1"
    start = host.popen("qwen", "--session", "r1", env=env)
    waited(lambda: any(call[:2] == ["pod", "create"] for call in host.calls()))
    relay = Relay(directory / "tmux/relay/attach.sock")
    _, err = start.communicate(timeout=120)
    assert start.returncode == 0, err
    waited(lambda: "r1" in host.run("net", "list", env=env).stdout)
    project = host.home / "src" / "proj"
    project.mkdir(parents=True)
    other = host.run("claude", "--name", "s2", "--workspace", str(project), env={"FAKE_PODMAN_RUN": "0:0"})
    assert other.returncode == 0, other.stderr[-2000:]
    with open(tmp_path / "sent.tar.gz", "wb") as sink:
        exported = subprocess.run(host.command("session", "export", "r1", "-", "--hold", "--json"),
                                  cwd=host.workspace, env=host.env, stdin=subprocess.DEVNULL, stdout=sink,
                                  stderr=subprocess.PIPE, text=True, timeout=300)
    assert exported.returncode == 0, exported.stderr[-2000:]
    assert json.loads(exported.stderr.strip().splitlines()[-1])["held"] is True
    assert listed(host)["r1"]["state"] == "paused"
    yield host, env, tmp_path
    host.run("stop", "r1", env=env)
    relay.close()


def test_a_relayed_moves_hold_is_not_given_back_by_another_sessions_export(held):
    host, env, folder = held
    other = host.run("session", "export", "s2", str(folder / "s2.tar.gz"), env=env)
    assert other.returncode == 0, said(other)
    assert listed(host)["r1"]["state"] == "paused", "the relay still imports and starts it at its target"
    assert not [call for call in host.calls() if call[:2] == ["pod", "unpause"]], host.calls()[-6:]


def test_a_second_transfer_of_a_held_session_is_refused_and_its_resume_gives_the_hold_back(held):
    host, env, folder = held
    again = subprocess.run(host.command("session", "export", "r1", "-", "--hold", "--json"), cwd=host.workspace,
                           env={**host.env, **env}, stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
    text = " ".join((again.stderr.decode(errors="replace")).split())
    assert again.returncode != 0 and not again.stdout, text
    assert "r1 is held paused for a move to another host" in text and "sandbox-ai resume r1" in text, text
    duplicated = host.run("session", "duplicate", "r1", "r1-2", env=env)
    assert duplicated.returncode != 0 and "held paused for a move" in said(duplicated), said(duplicated)
    assert "r1-2" not in listed(host)
    resumed = host.run("resume", "r1", env=env)
    assert resumed.returncode == 0, said(resumed)
    assert listed(host)["r1"]["state"] == "running" and leftovers(host) == []
    exported = host.run("session", "export", "r1", str(folder / "r1.tar.gz"), env=env)
    assert exported.returncode == 0, said(exported)


def test_an_import_that_fails_takes_back_the_mcp_servers_it_registered(tmp_path):
    from test_session_transfer_project_mcp import SERVERS, mcp_json
    here, there = Host(tmp_path / "here"), Host(tmp_path / "there")
    for machine in (here, there):
        machine.add_image("localhost/claude-sandbox:latest", "localhost/codex-sandbox:latest")
    project = here.home / "src" / "proj"
    project.mkdir(parents=True)
    started = here.run("claude", "--name", "s1", "--workspace", str(project), env={"FAKE_PODMAN_RUN": "0:0"})
    assert started.returncode == 0, started.stderr[-2000:]
    path = project / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "claude", "options": ["--mcp", "fetch", "--mcp", "search"],
                                "mcp_servers": SERVERS}))
    assert here.run("wizard", "trust", "--yes", str(path)).returncode == 0
    archive = tmp_path / "s1.tar.gz"
    assert here.run("session", "export", "s1", str(archive)).returncode == 0
    # (no --map: the folders it names are not on that machine - refused after its servers were registered; the two
    # users share one disk here, so they are taken away)
    shutil.rmtree(project)
    shutil.rmtree(here.workspace)
    imported = there.run("session", "import", str(archive), "--yes")
    assert imported.returncode != 0 and "is not on this machine" in said(imported), said(imported)
    assert mcp_json(there) == {}, "an import that kept nothing registers nothing"
    assert "s1" not in listed(there)
    again = there.run("session", "import", str(archive), "--map", f"{project}={there.workspace}", "--yes")
    assert again.returncode == 0 and "registered here: fetch, search" in said(again), said(again)
    assert sorted(mcp_json(there)) == ["fetch", "search"]


# --- R3-9 (R2-7): ARTEX's data goes along -------------------------------------------------------------------------------

FINDINGS = b"PGDATA: the engagement's findings\n"


def with_artex(host, name="s1"):
    """The session NAME of HOST has ARTEX's data (its kept volume, labelled as services.artex_volume makes it)."""
    import hashlib
    root = host.home / ".local/state/sandbox-ai/sessions"
    owner = json.loads((root / name / "session.json").read_text()).get("volume_id")
    volume = f"sandbox-ai-svc-{name}_artex-0"
    labels = {"sandbox-ai.service-volume": name,
              "sandbox-ai.service-volume-state": hashlib.sha256(str(root).encode()).hexdigest()[:16],
              **({"sandbox-ai.service-volume-owner": owner} if owner else {})}
    host.store.mkdir(parents=True, exist_ok=True)
    (host.store / "fake-volumes.json").write_text(json.dumps([{"Name": volume, "Labels": labels}]))
    (host.store / "fake-volume-data").mkdir(exist_ok=True)
    (host.store / "fake-volume-data" / volume).write_bytes(FINDINGS)
    return volume


def artex_of(host, key):
    """{volume: labels} of HOST's ARTEX volumes of the session KEY, and their content."""
    import hashlib
    rows = json.loads((host.store / "fake-volumes.json").read_text()) if (host.store / "fake-volumes.json").exists() \
        else []
    root = host.home / ".local/state/sandbox-ai/sessions"
    found = {}
    for row in rows:
        labels = row.get("Labels") or {}
        if labels.get("sandbox-ai.service-volume") == key:
            assert labels["sandbox-ai.service-volume-state"] == hashlib.sha256(str(root).encode()).hexdigest()[:16]
            owner = json.loads((root / key / "session.json").read_text()).get("volume_id")
            assert labels.get("sandbox-ai.service-volume-owner") == owner, "never a volume of another session"
            found[row["Name"]] = (host.store / "fake-volume-data" / row["Name"]).read_bytes()
    return found


def test_artex_data_goes_along_with_a_copy_a_duplicate_and_a_relay(hosts3):
    here, one, two, _ = hosts3
    with_artex(here)
    copied = here.run("session", "copy", "s1", "ct1", timeout=600)
    text = said(copied)
    assert "ARTEX's data of s1 (its findings) went along: s1 on ct1 starts with it" in text, text
    assert "is not copied" not in text and "Traceback" not in text, text
    assert artex_of(one, "s1") == {"sandbox-ai-svc-s1_artex-0": FINDINGS}
    assert (one.home / ".local/state/sandbox-ai/sessions/s1/artex-volume").read_text().strip() == \
        "sandbox-ai-svc-s1_artex-0"
    duplicated = here.run("session", "duplicate", "s1", "s1-2", timeout=600)
    text = said(duplicated)
    assert duplicated.returncode == 0 and "ARTEX's data (its findings) went along" in text, text
    assert artex_of(here, "s1-2") == {"sandbox-ai-svc-s1-2_artex-0": FINDINGS}
    relayed = here.run("session", "copy", "ct1:s1", "ct2", timeout=600)
    text = said(relayed)
    assert "ARTEX's data of s1 (its findings) went along: s1 on ct2 starts with it" in text, text
    assert artex_of(two, "s1") == {"sandbox-ai-svc-s1_artex-0": FINDINGS}
    again = here.run("session", "copy", "s1", "ct1", "--replace", timeout=600)
    assert "Traceback" not in said(again), said(again)


def test_artex_data_to_a_session_that_has_its_own_is_refused_and_nothing_changes(hosts3):
    here, one, _, _ = hosts3
    with_artex(here)
    imported = here.run("session", "copy", "s1", "ct1", timeout=600)
    assert "went along" in said(imported), said(imported)
    sent = subprocess.run(one.command("artex", "data", "receive", "s1"), input=b"other findings\n", env=one.env,
                          cwd=one.workspace, capture_output=True, timeout=120)
    words = sent.stderr.decode()
    assert sent.returncode != 0 and "s1 has ARTEX's data of its own already" in words, words
    assert artex_of(one, "s1") == {"sandbox-ai-svc-s1_artex-0": FINDINGS}
    none = subprocess.run(one.command("artex", "data", "send", "nothing-here"), env=one.env, cwd=one.workspace,
                          capture_output=True, timeout=120)
    assert none.returncode != 0 and not none.stdout


def test_artex_data_to_an_older_host_is_said_with_how_to_take_it_along(hosts3):
    here, one, _, _ = hosts3
    with_artex(here)
    wrapper = one.home / ".local/bin/sandbox-ai"
    real = wrapper.resolve()
    wrapper.unlink()
    wrapper.write_text(f"""#!/bin/sh
case "$1 $2 $3" in "artex data receive")
  echo "sandbox-ai artex: error: argument action: invalid choice: 'receive' (choose from 'list', 'delete')" >&2
  exit 2 ;; "version --verbose ")
  echo "sandbox-ai 0.2.1"; exit 0 ;; esac
exec {real} "$@"
""")
    wrapper.chmod(0o755)
    copied = here.run("session", "copy", "s1", "ct1", timeout=600)
    text = said(copied)
    assert "ARTEX's data of s1 did not go along: the sandbox-ai on ct1 is older and does not take it (sandbox-ai " \
           "hosts update ct1)" in text, text
    assert "Traceback" not in text and artex_of(one, "s1") == {}, text
    assert "s1 was imported on ct1 as s1" in text, "the copy itself goes on"
