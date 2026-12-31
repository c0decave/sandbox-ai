"""Copy/move review round 3 (2026-12-29: concurrency and atomicity) - what the end-to-end tests
(test_copymove_r3_live.py) cannot stage on the fakes.

- R3-5: a relayed move whose session runs at the target already resumed it on its source in its clean-up when the
  stop there failed (or the relay was ended): two running copies, while it said "could not be stopped".
- R3-6: a relayed move stopped (and with --delete-source deleted) its source even when it had been resumed there
  meanwhile: what it did since its state was sent was thrown away without a word.
- R3-7 (R2-9): `session import --replace` deleted the old session before the new one was kept: a failure in between
  (a full disk, a cancel) left neither.
- R3-10: `session move NAME HOST --finish` and a config-only move took no transfer lock: one ran beside the move it
  finishes."""
import errno
import json
import sys

import pytest

from test_session_state import isolated, m, make_session, put, st  # noqa: F401
from test_session_state_transfer import _relay_rig


def held_rig(tmp_path, st, monkeypatch, answers):
    """_relay_rig, its source's export a stand-in that sends a real archive and says it held the session paused
    (`export - --hold`); ANSWERS {(host, verb): (status, stdout, stderr)} of `session VERB` there."""
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    archive = tmp_path / "held.tar.gz"
    st.export_state(m, "work", str(archive))
    sender = tmp_path / "sender.py"
    sender.write_text(f"import sys, json\nsys.stdout.buffer.write(open({str(archive)!r}, 'rb').read())\n"
                      "print(json.dumps({'held': True, 'left_out': []}), file=sys.stderr)\n")

    def argv_held(host, words):
        if words[:2] == ["session", "export"]:
            return [sys.executable, str(sender)]
        return argv(host, words)

    def run_held(host, words, timeout=120, **kw):
        answer = answers.get((host, words[1])) if words[:1] == ["session"] and len(words) > 1 else None
        if answer is not None:
            ran.append((host, list(words)))
            return answer
        return run(host, words, timeout, **kw)
    return argv_held, run_held, ran


def verbs(ran, host):
    return [words[1] for there, words in ran if there == host and words[:1] == ["session"]]


def test_r3_5_a_relayed_move_that_runs_there_never_resumes_its_source_when_its_stop_failed(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    paused = (0, json.dumps({"state": "paused", "id": "work"}), "")
    argv, run, ran = held_rig(tmp_path, st, monkeypatch, {("far", "stop"): (1, "", "podman does not answer\n"),
                                                          ("far", "status"): paused})
    said = []
    assert st.relay(m, "far", "work", "near", move=True, argv=argv, run=run, out=said.append) == 1
    text = "\n".join(said)
    assert "work runs on near as work, but it could not be stopped on far" in text, text
    assert "resume" not in verbs(ran, "far"), "it runs on near: never resumed on far as well"
    assert "may still be paused" not in text, text


def test_r3_6_a_relayed_move_whose_source_was_resumed_meanwhile_never_stops_or_deletes_it(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    running = (0, json.dumps({"state": "running", "id": "work"}), "")
    argv, run, ran = held_rig(tmp_path, st, monkeypatch, {("far", "status"): running})
    said = []
    assert st.relay(m, "far", "work", "near", move=True, delete_source=True, argv=argv, run=run,
                    out=said.append) == 1
    text = "\n".join(said)
    assert "stop" not in verbs(ran, "far") and "delete" not in verbs(ran, "far"), ran
    assert "work was resumed on far while its state was on its way" in text, text
    assert "sandbox-ai session move far:work near --finish" in text, text


# --- R3-7: --replace keeps the old session until the new one is kept -------------------------------------------------

def replacing(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    put(home, "notes.txt", "the old one's\n")
    out = tmp_path / "state.tar.gz"
    st.export_state(m, "work", str(out))
    put(home, "notes.txt", "the old one's, newer\n")
    monkeypatch.setattr(m, "lost", lambda key, data: False)
    return home, out


def kept_names():
    return sorted(m.display(p.name, json.loads((p / "session.json").read_text())) for p in m.root().iterdir()
                  if (p / "session.json").exists())


@pytest.mark.parametrize("failing", ["save", "released"])
def test_r3_7_a_replace_that_fails_before_the_new_one_is_kept_leaves_the_old_one(tmp_path, st, monkeypatch, failing):
    home, out = replacing(tmp_path, st, monkeypatch)

    def full(*args, **kwargs):
        raise OSError(errno.ENOSPC, "No space left on device")
    if failing == "save":  # (its record written on a full disk: before 0.2.91 m.save, now beside the old one)
        monkeypatch.setattr(m, "save", full)
        monkeypatch.setattr(st.module("transfer_atomic"), "write_pending", full)
    else:
        monkeypatch.setattr(st.module("keep"), "write_released", full)
    with pytest.raises(ValueError):
        st.import_archive(m, out, replace=True, yes=True)
    assert kept_names() == ["work"] and (home / "notes.txt").read_text() == "the old one's, newer\n"
    assert not [p for p in m.root().iterdir() if p.name != "work" and not p.name.startswith(".")], \
        "nothing of the new one is left"


def test_r3_7_a_delete_of_the_old_one_that_fails_after_it_is_gone_still_keeps_the_new_one(tmp_path, st, monkeypatch):
    _, out = replacing(tmp_path, st, monkeypatch)
    real = m.delete

    def half(key, yes=False, **kwargs):
        real(key, yes=yes)
        raise OSError(errno.EIO, "Input/output error")
    monkeypatch.setattr(m, "delete", half)
    result = st.import_archive(m, out, replace=True, yes=True)
    assert result["imported"] and kept_names() == ["work"]
    assert (m.session_dir(result["id"]) / "home" / "notes.txt").read_text() == "the old one's\n"
    assert any("the session that was here before" in item for item in result["warnings"]), result["warnings"]


def test_r3_7_a_delete_of_the_old_one_that_is_refused_keeps_it_and_none_of_the_new(tmp_path, st, monkeypatch):
    home, out = replacing(tmp_path, st, monkeypatch)

    def refused(key, yes=False, **kwargs):
        raise ValueError("A copy, move or duplicate of work runs and reads its HOME")
    monkeypatch.setattr(m, "delete", refused)
    with pytest.raises(ValueError, match="reads its HOME"):
        st.import_archive(m, out, replace=True, yes=True)
    assert kept_names() == ["work"] and (home / "notes.txt").read_text() == "the old one's, newer\n"


# --- R3-10: --finish and a config-only move hold the session's transfer lock -----------------------------------------

HOLD = """import fcntl, json, os, sys, time
fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o600)
fcntl.flock(fd, fcntl.LOCK_EX)
os.pwrite(fd, json.dumps({"pid": os.getpid(), "what": "move to ct1"}).encode(), 0)
print("held", flush=True)
time.sleep(120)
"""


@__import__("contextlib").contextmanager
def moving_lock():
    """Another process holds the transfer lock of the session work (its move to ct1 runs)."""
    import subprocess
    holder = subprocess.Popen([sys.executable, "-c", HOLD, str(m.session_dir("work") / "transfer.lock")],
                              stdout=subprocess.PIPE, text=True)
    assert holder.stdout.readline().strip() == "held"
    yield holder
    holder.kill()
    holder.wait()


def test_r3_10_finish_of_a_move_that_still_runs_is_refused(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    asked = []
    with moving_lock() as holder:
        with pytest.raises(ValueError, match=f"a move to ct1 of this session is running already \\(pid {holder.pid}\\)"):
            st.module("transfer_finish").finish(m, "work", "ct1", move=True,
                                                run=lambda *a, **k: asked.append(a) or (0, "{}", ""))
    assert asked == [], "nothing asked of the host while the move runs"


def test_r3_10_a_config_only_move_while_a_move_runs_is_refused(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    asked = []
    with moving_lock():
        with pytest.raises(ValueError, match="a move to ct1 of this session is running already"):
            m.copy_to_host("work", "ct1", move=True, run=lambda *a, **k: asked.append(a) or (0, "{}", ""),
                           out=lambda line: None)
    assert asked == []
