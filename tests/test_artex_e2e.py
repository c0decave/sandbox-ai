"""ARTEX as a part of its own (--artex), end to end: the real ./sandbox-ai entry point as a user runs it, with only
Podman, tmux and npm faked (tests/live_fakes.py). The dry run shows ARTEX's container beside the agent, its loopback
listeners, the console's forward and its LLM; a start makes its configuration (no secret in it), its folder only the
user's and its container's podman line (the password only in podman's environment); the preset expands to it; what
the launcher refuses is said.

The user: "check if we can integrate artex ... but check for backdoors of it. if none we add it." and "they claim they
have removed the backdoors spreaded with other versions, we still have to be careful"."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import time

import pytest

import live_fakes as F

ARTEX = "localhost/sandbox-ai-artex:latest"
_spec = importlib.util.spec_from_file_location("artex_for_e2e", Path(__file__).resolve().parents[1] / "sandbox/artex.py")
_artex = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_artex)
BUILD_HASH = _artex.build_hash()  # what `sandbox-ai build artex` labels the image with


@pytest.fixture
def host(tmp_path):
    found = F.Host(tmp_path)
    found.add_image("localhost/claude-sandbox:latest", "localhost/codex-sandbox:latest")
    found.add_image(ARTEX, labels={"sandbox-ai.role": "artex", "sandbox-ai.build-hash": BUILD_HASH})
    return found


def plan(host, *args):
    done = host.run(*args, *([] if "--dry-run" in args else ["--dry-run"]))
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout), done.stderr


def test_the_dry_run_shows_artex_beside_the_agent_on_the_loopback(host):
    found, said = plan(host, "claude", "--artex", "--allow-tcp", "10.10.10.5:80")
    artex = found["artex"]
    assert artex["container"].endswith("-service-artex") and artex["image"] == ARTEX and artex["user"] == "1000:1000"
    assert artex["commit"] == "253a8eeac3b278cd4ff383674a31a0edcc34e143"
    assert artex["tree"] == "025c3c32839ed2a54c07031d530b69ac395cafc9" and artex["licence"] == "AGPL-3.0"
    assert artex["listens"] == ["127.0.0.1:8787 (console and API)", "127.0.0.1:8788 (its recording proxy)"]
    assert artex["console"]["host"] == "http://127.0.0.1:8787" and artex["console"]["user"] == "ARTEX"
    assert "no port of the pod is published" in artex["console"]["how"]
    assert artex["read_only"] and "none" in artex["capabilities"] and "removed at the build" in artex["self_update"]
    # (a start is kept by default: ARTEX's data with it, in its volume - see the tests of its data below)
    assert artex["data"]["kind"] == "session" and artex["data"]["volume"].startswith("sandbox-ai-svc-")
    # Section 9.6: no host folder beyond its data: only read-only files of sandbox-ai's.
    assert set(artex["host_files"]) <= {"/etc/resolv.conf", "/etc/hosts", "/sandbox-artex/artex_runtime.py",
                                        "/sandbox-artex/pid1.py", "/sandbox-artex/config.json", "/sandbox-artex/ca"}
    assert "configure it in ARTEX's console" in artex["llm"]
    assert "ARTEX in its own container beside the agent" in said and "sandbox-ai artex console" in said
    assert "its targets are only what this start's allow-list opens" in said


def test_with_llm_artex_gets_the_server_and_a_placeholder_never_a_key(host):
    added = host.run("llm", "add", "lab", "--kind", "ollama", "--url", "http://127.0.0.1:11434", "--model", "qwen3")
    assert added.returncode == 0, added.stderr
    found, said = plan(host, "claude", "--artex", "--llm", "lab")
    llm = found["artex"]["llm"]
    assert llm == {"ARTEX_LLM_PROVIDER": "openai", "ARTEX_LLM_BASE_URL": "http://127.0.0.1:11434/v1",
                   "ARTEX_LLM_MODEL": "qwen3", "OPENAI_API_KEY": "sandbox-ai-artex-llm-key-placeholder"}
    assert "its LLM is the --llm server" in said


def test_kept_data_is_a_volume_of_the_session(host):
    found, said = plan(host, "claude", "--artex", "--artex-data", "session", "--session", "lab")
    assert found["artex"]["data"]["kind"] == "session" and "sandbox-ai-svc-" in found["artex"]["data"]["where"]
    assert "kept with the session" in said


def test_kept_data_works_in_a_session_run_in_tmux_and_in_a_kept_named_start(host, tmp_path):
    """Check of ARTEX out of the box (2026-12-17): --artex-data session was refused in every start a terminal or the
    app makes - a session run under tmux. Its supervisor's run (--tmux-socket-dir, --start-id, the kept HOME as
    --state-dir: sessions.check_start) has keep_home False, so services.volume_key found no key ("this start keeps
    none"), and the session failed to start. A kept named start (-N NAME, kept by default) was refused in its plan
    too. Its data is the session's volume, named by the session's key (sandbox-ai delete removes it by that key)."""
    home = tmp_path / "kept-home"
    home.mkdir(mode=0o700)  # (a session's HOME is 0700: the launcher refuses another mode)
    found, said = plan(host, "claude", "--artex", "--artex-data", "session", "--tmux-socket-dir",
                       str(tmp_path / "tmux"), "--start-id", "lab", "--state-dir", str(home))
    assert found["artex"]["data"] == {"kind": "session", "volume": "sandbox-ai-svc-lab_artex-0",
                                      "where": "the Podman volume sandbox-ai-svc-lab_artex-0, kept with the session (its delete asks "
                                               "about it)"}
    assert "kept with the session" in said
    found, _ = plan(host, "claude", "--artex", "--artex-data", "session", "--name", "lab2", "--keep")
    assert "sandbox-ai-svc-lab2_artex-0" in found["artex"]["data"]["where"]
    # A session as a terminal starts it (--session NAME, in tmux): its checks pass (only the fake tmux ends it here).
    done = host.run("claude", "--artex", "--artex-data", "session", "--session", "lab3", "--tmux")
    assert "keeps none" not in done.stderr, done.stderr
    # Not kept: still refused, and said.
    done = host.run("claude", "--artex", "--artex-data", "session", "--no-keep", "--dry-run")
    assert done.returncode != 0 and "keeps none" in done.stderr, done.stderr


def test_its_data_is_kept_with_the_session_by_default(host, tmp_path):
    """The human (0.2.84): "wir brauchen artex mit persistenten sessions" - ARTEX's database, findings and skills
    survive with the session unless fresh is asked for: every start a terminal or the app makes (a session's run in
    tmux), a session (--session), a kept named start (-N NAME); a start that keeps nothing has fresh data, and says
    so; the start says where the data lives and how to back it up."""
    found, said = plan(host, "claude", "--artex", "--session", "lab")
    assert found["artex"]["data"]["kind"] == "session" and found["artex"]["data"]["volume"] == "sandbox-ai-svc-lab_artex-0"
    assert "the Podman volume sandbox-ai-svc-lab_artex-0" in said and "podman volume export" in said
    home = tmp_path / "kept-home"
    home.mkdir(mode=0o700)  # (a session's HOME is 0700: the launcher refuses another mode)
    found, _ = plan(host, "claude", "--artex", "--tmux-socket-dir", str(tmp_path / "tmux"), "--start-id", "lab",
                    "--state-dir", str(home))
    assert found["artex"]["data"]["volume"] == "sandbox-ai-svc-lab_artex-0", "the session's run: the same volume"
    found, _ = plan(host, "claude", "--artex", "--name", "lab2")
    assert found["artex"]["data"]["volume"] == "sandbox-ai-svc-lab2_artex-0"
    found, said = plan(host, "claude", "--artex", "--no-keep")
    assert found["artex"]["data"] == {"kind": "fresh", "volume": None,
                                      "where": "a tmpfs in its container: new at every start, gone with the run"}
    assert "ARTEX's data is new at every start" in said
    found, _ = plan(host, "claude", "--artex", "--artex-data", "fresh", "--session", "lab")
    assert found["artex"]["data"]["kind"] == "fresh", "fresh on request"


def test_the_preset_keeps_its_data_and_the_command_line_wins(host):
    found, _ = plan(host, "claude", "--preset", "artex-pentest", "--preset-value", "target=10.10.10.5", "--session",
                    "pentest")
    assert found["artex"]["data"]["volume"] == "sandbox-ai-svc-pentest_artex-0"
    found, _ = plan(host, "claude", "--preset", "artex-pentest", "--preset-value", "target=10.10.10.5",
                    "--artex-data", "fresh")
    assert found["artex"]["data"]["kind"] == "fresh"
    done = host.run("claude", "--preset", "artex-pentest", "--preset-value", "target=10.10.10.5", "--no-keep",
                    "--dry-run")
    assert done.returncode != 0 and "--artex-data fresh" in done.stderr, done.stderr


VOLUME_LABEL = "sandbox-ai.service-volume"
STATE_LABEL = "sandbox-ai.service-volume-state"


def volumes(host, *rows):
    host.store.mkdir(parents=True, exist_ok=True)
    (host.store / "fake-volumes.json").write_text(json.dumps(list(rows)))


def volume_names(host):
    return [row if isinstance(row, str) else row["Name"]
            for row in json.loads((host.store / "fake-volumes.json").read_text())]


def own_state(host):
    """STATE_LABEL of the fake host's sandbox-ai state (services.state_id of its sessions' folder)."""
    sessions = host.home / ".local/state/sandbox-ai/sessions"
    return {STATE_LABEL: hashlib.sha256(str(sessions).encode()).hexdigest()[:16]}


def test_a_session_whose_first_start_failed_never_takes_an_earlier_artex_volume(host):
    """The session is removed again when its first start fails (sessions.discard_unready): only ARTEX's data it made
    itself goes with it. A volume of its name it did not make - no record of it (its removal failed, a folder removed
    by hand, a version before) - is an earlier engagement's findings: the new session gets another key (never that
    volume), and the volume stays (review of ARTEX r1, 2026-12-19)."""
    volumes(host, {"Name": "sandbox-ai-svc-lab3_artex-0", "Labels": {VOLUME_LABEL: "lab3", **own_state(host)}},
            {"Name": "sandbox-ai-svc-other_artex-0", "Labels": {VOLUME_LABEL: "other"}}, "my-data")
    done = host.run("claude", "--artex", "--session", "lab3", "--tmux")
    assert "its first start failed" in done.stderr, done.stderr
    assert volume_names(host)[:3] == ["sandbox-ai-svc-lab3_artex-0", "sandbox-ai-svc-other_artex-0", "my-data"]
    assert len(volume_names(host)) == 3, "what it made itself is gone again"


def test_gc_keeps_artex_s_data_whose_session_is_gone_and_names_it(host):
    """What a delete could not remove (Podman did not answer then) of a --service's keep=yes data: `sandbox-ai gc` (and
    its daily pass) removes it - only volumes of this user's sandbox-ai state whose session is gone. ARTEX's data (its
    findings) is never removed by gc: the human keeps or removes it (sandbox-ai artex data), gc names it."""
    sessions = host.home / ".local/state/sandbox-ai/sessions"
    (sessions / "lab").mkdir(parents=True)
    state = {STATE_LABEL: hashlib.sha256(str(sessions).encode()).hexdigest()[:16]}
    point = host.store / "gone-artex"  # (its mount point: its size is counted)
    point.mkdir(parents=True)
    (point / "findings").write_bytes(b"x" * 3072)
    volumes(host, {"Name": "sandbox-ai-svc-gone_db-0", "Labels": {VOLUME_LABEL: "gone", **state}},
            {"Name": "sandbox-ai-svc-gone_artex-0", "Labels": {VOLUME_LABEL: "gone", **state},
             "Mountpoint": str(point)},
            {"Name": "sandbox-ai-svc-lab_artex-0", "Labels": {VOLUME_LABEL: "lab", **state}}, "my-data")
    dry = host.run("gc", "--dry-run", "--json")
    assert dry.returncode == 0, dry.stderr[-2000:]
    result = json.loads(dry.stdout)
    assert result["service_volumes"] == ["sandbox-ai-svc-gone_db-0"]
    assert result["artex_data_kept"] == ["sandbox-ai-svc-gone_artex-0"]
    assert len(volume_names(host)) == 4, "a dry run removes nothing"
    done = host.run("gc")
    assert done.returncode == 0, done.stderr[-2000:]
    assert "removed 1 data volume(s) of starts that are gone: sandbox-ai-svc-gone_db-0" in done.stdout, done.stdout
    assert "left alone: 1 volume(s) of ARTEX's data (findings) whose session was deleted (3.0 KiB in all): " \
        "sandbox-ai-svc-gone_artex-0; see them: sandbox-ai artex data list" in done.stdout, done.stdout
    assert volume_names(host) == ["sandbox-ai-svc-gone_artex-0", "sandbox-ai-svc-lab_artex-0", "my-data"]


def stopped_session(host, key):
    folder = host.home / ".local/state/sandbox-ai/sessions" / key
    (folder / "home").mkdir(parents=True)
    (folder / "session.json").write_text(json.dumps({
        "name": key, "agent": "claude", "options": ["--artex"], "agent_args": [], "backend": "podman",
        "workspace": str(host.workspace), "cwd": "/", "created": "2026-12-18T10:00:00Z", "pod": f"agent-session-{key}"}))
    return folder


def test_deleting_a_session_keeps_artex_s_data_unless_told_and_says_so(host):
    """The human (0.2.84): a session's delete never removes ARTEX's data silently. Without a terminal and without an
    answer it stays - said, with the volume, how to back it up and how to remove it -, and sandbox-ai list marks the
    session as one with ARTEX (the app and the web page ask then); --artex-data delete takes it along."""
    stopped_session(host, "lab")
    stopped_session(host, "lab2")
    state = own_state(host)
    volumes(host, {"Name": "sandbox-ai-svc-lab_artex-0", "Labels": {VOLUME_LABEL: "lab", **state}},
            {"Name": "sandbox-ai-svc-lab_db-0", "Labels": {VOLUME_LABEL: "lab", **state}},
            {"Name": "sandbox-ai-svc-lab2_artex-0", "Labels": {VOLUME_LABEL: "lab2", **state}}, "my-data")
    listed = host.run("list", "--json", "-a")
    assert listed.returncode == 0, listed.stderr[-2000:]
    rows = json.loads(listed.stdout)
    rows = rows.get("starts", rows) if isinstance(rows, dict) else rows
    assert {row["name"]: row.get("artex") for row in rows if row["name"] in ("lab", "lab2")} == \
        {"lab": True, "lab2": True}
    # A session whose options do not run ARTEX (any more) but whose start made its volume: asked about too (review r1:
    # the app and the web page asked only by the saved options).
    folder = stopped_session(host, "lab4")
    data = json.loads((folder / "session.json").read_text())
    (folder / "session.json").write_text(json.dumps({**data, "options": []}))
    listed = host.run("list", "--json", "-a")
    rows = json.loads(listed.stdout)
    rows = rows.get("starts", rows) if isinstance(rows, dict) else rows
    assert [row.get("artex") for row in rows if row["name"] == "lab4"] == [False]
    (folder / "artex-volume").write_text("sandbox-ai-svc-lab4_artex-0\n")
    listed = host.run("list", "--json", "-a")
    rows = json.loads(listed.stdout)
    rows = rows.get("starts", rows) if isinstance(rows, dict) else rows
    assert [row.get("artex") for row in rows if row["name"] == "lab4"] == [True]
    asked = host.run("delete", "lab")
    assert asked.returncode != 0 and "is kept unless you add --artex-data delete" in asked.stderr, asked.stderr
    done = host.run("delete", "lab", "--yes")
    assert done.returncode == 0, done.stderr[-2000:]
    assert "kept ARTEX's data of lab (its findings): the Podman volume sandbox-ai-svc-lab_artex-0" in done.stderr
    assert "podman volume export sandbox-ai-svc-lab_artex-0" in done.stderr
    assert volume_names(host) == ["sandbox-ai-svc-lab_artex-0", "sandbox-ai-svc-lab2_artex-0", "my-data"]
    done = host.run("session", "delete", "lab2", "--yes", "--artex-data", "delete")
    assert done.returncode == 0, done.stderr[-2000:]
    assert volume_names(host) == ["sandbox-ai-svc-lab_artex-0", "my-data"]
    # A new session called lab never takes over the kept volume.
    found, _ = plan(host, "claude", "--artex", "--session", "lab")
    assert found["artex"]["data"]["volume"].startswith("sandbox-ai-svc-lab-") and \
        found["artex"]["data"]["volume"] != "sandbox-ai-svc-lab_artex-0"


def test_artex_data_lists_the_kept_volumes_and_removes_one_only_when_its_session_is_gone(host):
    """`sandbox-ai artex data list` names every volume of ARTEX's data with its session - in use, kept after its
    session was deleted (when, and its name then), or left without a record; `delete VOLUME` removes a kept one (asked
    first: --yes without a terminal), never one whose session is there (that goes with its delete)."""
    state = host.home / ".local/state/sandbox-ai"
    (state / "sessions" / "lab").mkdir(parents=True)
    (state / "sessions" / "lab" / "session.json").write_text(json.dumps({"name": "lab", "agent": "claude",
                                                                         "options": []}))
    (state / "artex-kept.json").write_text(json.dumps({"sandbox-ai-svc-old_artex-0": {
        "key": "old", "name": "pentest-old", "deleted": "2026-12-18T10:00:00Z"}}))
    own = own_state(host)
    volumes(host, {"Name": "sandbox-ai-svc-old_artex-0", "Labels": {VOLUME_LABEL: "old", **own}},
            {"Name": "sandbox-ai-svc-lab_artex-0", "Labels": {VOLUME_LABEL: "lab", **own}},
            {"Name": "sandbox-ai-svc-stray_artex-0", "Labels": {VOLUME_LABEL: "stray", **own}},
            # another installation's (another XDG_STATE_HOME): never listed, never removed from here
            {"Name": "sandbox-ai-svc-theirs_artex-0", "Labels": {VOLUME_LABEL: "theirs", STATE_LABEL: "f" * 16}},
            {"Name": "sandbox-ai-svc-lab_db-0", "Labels": {VOLUME_LABEL: "lab", **own}}, "my-data")
    listed = host.run("artex", "data", "list", "--json")
    assert listed.returncode == 0, listed.stderr
    found = {entry["volume"]: entry for entry in json.loads(listed.stdout)}
    assert set(found) == {"sandbox-ai-svc-old_artex-0", "sandbox-ai-svc-lab_artex-0", "sandbox-ai-svc-stray_artex-0"}
    assert found["sandbox-ai-svc-lab_artex-0"]["state"] == "in use" and found["sandbox-ai-svc-lab_artex-0"]["session"] == "lab"
    assert found["sandbox-ai-svc-old_artex-0"] == {"volume": "sandbox-ai-svc-old_artex-0", "key": "old",
                                                   "session": "pentest-old", "state": "kept",
                                                   "deleted": "2026-12-18T10:00:00Z", "bytes": None}
    assert found["sandbox-ai-svc-stray_artex-0"]["state"] == "left"
    plain = host.run("artex", "data", "list")
    # (a table VOLUME SIZE STATE SESSION: cli tables 2026-12-30)
    assert re.search(r"^sandbox-ai-svc-old_artex-0 +- +kept +pentest-old \(deleted", plain.stdout, re.M), plain.stdout
    assert "podman volume export" in plain.stdout
    refused = host.run("artex", "data", "delete", "sandbox-ai-svc-lab_artex-0", "--yes")
    assert refused.returncode != 0 and "sandbox-ai delete lab --yes --artex-data delete" in refused.stderr
    unasked = host.run("artex", "data", "delete", "sandbox-ai-svc-old_artex-0")
    assert unasked.returncode != 0 and "repeat with --yes" in unasked.stderr
    done = host.run("artex", "data", "delete", "sandbox-ai-svc-old_artex-0", "--yes")
    assert done.returncode == 0 and "removed ARTEX's data: sandbox-ai-svc-old_artex-0" in done.stdout, done.stderr
    assert "sandbox-ai-svc-old_artex-0" not in volume_names(host)
    assert json.loads((state / "artex-kept.json").read_text()) == {}
    theirs = host.run("artex", "data", "delete", "sandbox-ai-svc-theirs_artex-0", "--yes")
    assert theirs.returncode != 0 and "no volume of ARTEX's data here" in theirs.stderr, theirs.stderr
    assert "sandbox-ai-svc-theirs_artex-0" in volume_names(host)


def test_a_delete_or_gc_whose_listing_of_artex_s_data_fails_keeps_it(host):
    """The blocker of the review (r1, 2026-12-19): a delete took a listing that failed for "no ARTEX data" and removed
    every labelled volume of the session - ARTEX's findings too, with --artex-data keep and at gc's expiry of unused
    starts. Now the delete stops with Podman's silence said first, and gc skips that start; nothing is removed."""
    stopped_session(host, "lab")
    state = own_state(host)
    volumes(host, {"Name": "sandbox-ai-svc-lab_artex-0", "Labels": {VOLUME_LABEL: "lab", **state}},
            {"Name": "sandbox-ai-svc-lab_db-0", "Labels": {VOLUME_LABEL: "lab", **state}})
    silent = {"FAKE_PODMAN_VOLUME_LS_FAIL": "1"}
    done = host.run("delete", "lab", "--yes", "--artex-data", "keep", env=silent)
    assert done.returncode != 0 and "Podman did not answer" in done.stderr and "not deleted" in done.stderr, \
        done.stderr
    gc = host.run("gc", "--older-than", "0", "--json", env=silent)
    assert gc.returncode == 0, gc.stderr[-2000:]
    result = json.loads(gc.stdout)
    assert [entry["name"] for entry in result["skipped"]] == ["lab"] and not result["removed"], result
    assert volume_names(host) == ["sandbox-ai-svc-lab_artex-0", "sandbox-ai-svc-lab_db-0"]
    assert (host.home / ".local/state/sandbox-ai/sessions/lab/session.json").exists()
    listed = host.run("artex", "data", "list", env=silent)
    assert listed.returncode != 0 and "Podman did not answer" in listed.stderr, "never \"none\" when it is not known"


def test_a_new_session_never_gets_the_key_of_an_artex_volume_without_a_record(host):
    """A volume of ARTEX's data whose record is gone (its removal failed, artex-kept.json not written, its session's
    folder removed by hand, another installation's): a new session of that name gets another key - never that
    volume (its findings are an earlier engagement's). The start's own check of the volume's labels is
    tests/test_artex_data.py's (this fake Podman stops every start at its pod)."""
    volumes(host, {"Name": "sandbox-ai-svc-lab_artex-0", "Labels": {VOLUME_LABEL: "lab", **own_state(host)}},
            {"Name": "sandbox-ai-svc-theirs_artex-0", "Labels": {VOLUME_LABEL: "theirs", STATE_LABEL: "f" * 16}})
    for name in ("lab", "theirs"):
        found, _ = plan(host, "claude", "--artex", "--session", name)
        assert found["artex"]["data"]["volume"].startswith(f"sandbox-ai-svc-{name}-"), found["artex"]["data"]
    found, _ = plan(host, "claude", "--artex", "--session", "fresh")
    assert found["artex"]["data"]["volume"] == "sandbox-ai-svc-fresh_artex-0"


def test_the_start_makes_artex_s_files_its_folder_and_its_container_line(host, tmp_path):
    hold, tmp = tmp_path / "hold", tmp_path / "tmp"
    tmp.mkdir()
    started = host.popen("claude", "--artex", "--allow-tcp", "10.10.10.5:80", "--no-tmux",
                         env={"FAKE_PODMAN_POD_HOLD": str(hold), "TMPDIR": str(tmp)})
    try:
        for _ in range(1200):
            if host.stopped_at() or started.poll() is not None:
                break
            time.sleep(0.05)
        assert host.stopped_at() is not None, started.communicate(timeout=60)
        runs = host.runtime / "sandbox-ai" / "runs"
        [folder] = list(runs.glob("*.artex"))
        assert folder.is_dir() and folder.stat().st_mode & 0o777 == 0o700, "only the user's"
        [session] = [p for p in tmp.glob("agent-sandbox-*") if (p / "config.json").exists()]
        own = json.loads((session / "artex.json").read_text())
        assert own == {"port": 8787, "proxy_port": 8788, "data": "/var/lib/artex", "llm": {}}
        supervisor = json.loads((session / "config.json").read_text())
        [entry] = [s for s in supervisor["services"] if s["name"] == "artex"]
        assert entry["ready"] == 8787 and entry.get("ca") is True
        assert supervisor["env"]["SANDBOX_AI_ARTEX"] == "http://127.0.0.1:8787"
        assert not any("ARTEX_PASSWORD" in key for key in supervisor["env"]), "never the agent's"
        [record] = [json.loads(p.read_text()) for p in runs.glob("*/run.json")]
        assert record["artex"]["server"] == "http://127.0.0.1:8787"
        assert record["artex"]["console"] == "sandbox-ai artex console"
    finally:
        hold.write_text("")
        started.communicate(timeout=120)
    assert not list((host.runtime / "sandbox-ai" / "runs").glob("*.artex")), "its folder goes with the run"


def test_the_pentest_preset_asks_the_target_and_opens_only_it(host):
    found, _ = plan(host, "claude", "--preset", "artex-pentest", "--preset-value", "target=10.10.10.5")
    assert found["artex"]["container"].endswith("-service-artex")
    assert found["allow_tcp"] == ["10.10.10.5:80"], "the scope: exactly the target's port"
    done = host.run("claude", "--preset", "artex-pentest", "--dry-run")
    assert done.returncode != 0 and "target" in done.stderr, done.stderr


@pytest.mark.parametrize("args, said", [
    (("claude", "--artex", "--backend", "bwrap"), "--artex needs the Podman backend"),
    (("claude", "--artex-data", "session"), "add --artex"),
    (("claude", "--artex-port", "9000"), "add --artex"),
    (("claude", "--artex", "--artex-port", "80"), "1024 to 65535"),
    (("claude", "--artex", "--mode", "paranoid"), "--artex"),
    (("claude", "--artex", "--allow-host-port", "8787"), "port 8787"),
])
def test_what_is_refused_is_said(host, args, said):
    done = host.run(*args, "--dry-run")
    assert done.returncode != 0 and said in done.stderr, done.stderr


def test_without_its_image_the_start_names_the_build(tmp_path):
    host = F.Host(tmp_path)
    host.add_image("localhost/claude-sandbox:latest")
    done = host.run("claude", "--artex", "--dry-run")
    assert done.returncode == 0, done.stderr
    assert f"the image {ARTEX} is not built for this user yet: the start builds it first (sandbox-ai build artex)" \
        in done.stderr
    done = host.run("claude", "--artex", "--dry-run", env={"SANDBOX_AI_NO_AUTO_BUILD": "1"})
    assert done.returncode != 0 and "sandbox-ai build artex" in done.stderr and ARTEX in done.stderr


@pytest.mark.parametrize("labels", [{"sandbox-ai.role": "artex"}, {"sandbox-ai.role": "artex",
                                                                    "sandbox-ai.build-hash": "0" * 64}])
def test_an_image_built_from_other_files_is_refused_with_the_one_command(tmp_path, labels):
    """Review round 1 of 0.2.84 (finding 3): an ARTEX image built before this version's patches (no build hash, or
    another one) was used silently. The start refuses it, naming the build, before anything is made."""
    host = F.Host(tmp_path)
    host.add_image("localhost/claude-sandbox:latest")
    host.add_image(ARTEX, labels=labels)
    done = host.run("claude", "--artex", "--no-tmux")
    assert done.returncode != 0, done.stderr
    assert "--artex: ARTEX's image is outdated" in done.stderr and "sandbox-ai build artex" in done.stderr, done.stderr
    assert host.stopped_at() is None and not any(call[:2] == ["pod", "create"] for call in host.calls()), \
        "no pod was made"


def test_the_console_command_says_where_and_the_password(host):
    runs = host.runtime / "sandbox-ai" / "runs"
    (runs / "brisk-otter").mkdir(parents=True)
    (runs / "brisk-otter" / "run.json").write_text(json.dumps({"name": "lab", "artex": {"server": "x"}}))
    (runs / "brisk-otter.artex").mkdir(mode=0o700)
    (runs / "brisk-otter.artex" / "console.json").write_text(json.dumps(
        {"url": "http://127.0.0.1:8788", "user": "ARTEX", "password": "pw-1234567890", "container": "c"}))
    done = host.run("artex", "console")
    assert done.returncode == 0, done.stderr
    assert "http://127.0.0.1:8788" in done.stdout and "pw-1234567890" in done.stdout and "ARTEX" in done.stdout
    done = host.run("artex", "console", "other")
    assert done.returncode == 1 and "no running start with ARTEX's console named other" in done.stderr


def test_the_live_flow_s_start_is_the_preset_s_mode_all_scoped_to_its_target(host, tmp_path):
    """Review of ARTEX r5 (finding 4): the live flow (tests/devtools/artex_flow.py) starts as a user does - the preset
    artex-pentest with mode=all; its own start line, dry run here: ARTEX, both ports of the target and nothing else,
    pentest-all for the target only, ARTEX's model the flow's."""
    spec = importlib.util.spec_from_file_location("artex_flow_for_e2e", Path(__file__).resolve().parent / "devtools" /
                                                  "artex_flow.py")
    flow_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(flow_module)
    added = host.run("llm", "add", flow_module.LLM_NAME, "--kind", "openai-compatible", "--url",
                     "http://127.0.0.1:18080", "--model", flow_module.MODEL)
    assert added.returncode == 0, added.stderr
    flow = flow_module.Flow.__new__(flow_module.Flow)
    flow.name, flow.address, flow.llm, flow.closed = "artex-flow-e2e", "192.0.2.10", None, 18082
    flow.target = type("Target", (), {"port": 18081})()
    work = tmp_path / "flow-work"
    work.mkdir()
    args = [str(arg) for arg in flow.start_args(work)]
    tail = args.index("--")  # (the agent's own arguments after it: the dry run goes before)
    found, said = plan(host, *args[:tail], "--dry-run", *args[tail:])
    assert found["artex"]["container"].endswith("-service-artex"), said
    assert found["artex"]["llm"]["ARTEX_LLM_MODEL"] == flow_module.MODEL
    assert sorted(found["allow_tcp"]) == ["192.0.2.10:18081", "192.0.2.10:18082"]
    profile = found["pentest_profile"]["profile"]
    assert profile["all"] is True and profile["scope"] == ["192.0.2.10"], found["pentest_profile"]
