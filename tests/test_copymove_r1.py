"""Copy/move review round 1 (2026-12-29): what a copy or move met on the way ends in a clear state, with its fix
offered in place.

- C1: a move of an orphaned session (its supervisor gone, its pod and agent running on) took its snapshot while the
  agent kept working, and stopped it only once it ran at the other end: what the agent did in between was lost, and
  two agents ran at once. Now it is stopped first (it cannot be paused without its supervisor): all of it goes along.
- C2: a host whose sandbox-ai refused the archive as one of a newer sandbox-ai (an archive that carries the project's
  MCP servers or ruleset, version 4: a host of 0.2.89 - the last release) was said as "cannot be imported ... update
  this one (sandbox-ai update)" - that host's own words, read here as this machine's update. Now its update is
  offered there and then, and the check runs again, for a copy of this machine's session and for a relay.
- C3: a relay whose connection to the target ended while the state was on its way (exit status 255) was said as
  "cannot be imported on HOST: client_loop: ..." - now as a copy of this machine's session says it: the connection
  ended, where to look, the source as it was."""
import json

from test_session_state import isolated, m, make_session, put, st  # noqa: F401
from test_session_state_transfer import HELP, StreamHost, _relay_rig

NEWER = (1, "", "sandbox-ai session: it was made by a newer sandbox-ai (0.2.90, archive version 4): update this one "
               "(sandbox-ai update)\n")


class Answers(StreamHost):
    """A StreamHost whose `session import -` answers come from a list, one per call (the last one stays)."""

    def __init__(self, answers, **kwargs):
        super().__init__(**kwargs)
        self.answers = list(answers)

    def run_stream(self, host, args, writer, timeout=7200, idle=600, on_event=None):
        self.imported = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        return super().run_stream(host, args, writer, timeout, idle, on_event)


# --- C1: an orphaned session is stopped before the snapshot of a move ------------------------------------------------

def test_c1_a_move_of_an_orphaned_session_stops_it_before_its_snapshot(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    states, calls = ["orphaned"], []
    monkeypatch.setattr(m, "status", lambda key, data: states[-1])
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause"))
    host = StreamHost()
    # (stopped while its state is packed - before the snapshot -, never once it runs there)
    monkeypatch.setattr(m, "stop", lambda key: calls.append(("stop", host.calls[-1][:3])) or states.append("stopped"))
    lines = []
    assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    assert calls == [("stop", ["session", "import", "-"])], calls
    assert "--check" not in host.calls[-2] and host.calls[-1] == ["session", "resume", "work"]


def test_c1_a_copy_of_an_orphaned_session_leaves_it_running(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    calls = []
    monkeypatch.setattr(m, "status", lambda key, data: "orphaned")
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause"))
    monkeypatch.setattr(m, "stop", lambda key: calls.append("stop") or 0)
    host = StreamHost()
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lambda line: None) == 0
    assert calls == [], "a copy ends nothing here"


def test_c1_a_relayed_moves_export_stops_an_orphaned_session_first(tmp_path, st, monkeypatch):
    """`session export NAME - --hold` (the source's half of a relayed move): as a move here."""
    make_session(tmp_path)
    states, calls = ["orphaned"], []
    monkeypatch.setattr(m, "status", lambda key, data: states[-1])
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause"))
    monkeypatch.setattr(m, "stop", lambda key: calls.append("stop") or states.append("stopped") or 0)
    import io
    sink = io.BytesIO()
    result = st.export_state(m, "work", None, stream=sink, keep_paused=True, hold=True)
    assert calls == ["stop"] and result["held"] is False and result["snapshot"] == "stopped", (calls, result)


# --- C2: a host that refuses the archive as a newer one's gets its update offered ------------------------------------

def test_c2_a_host_that_refuses_the_archive_as_newer_gets_its_update_and_the_check_again(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    host = Answers([NEWER, (0, '{"asked": [], "warnings": []}', "")], probe=(0, HELP + " [--place]", ""))
    updates = []
    monkeypatch.setattr(m.hosts(), "fix_there", lambda name, message, fixes, **kw: updates.append(
        (name, message, fixes[0]["commands"])) or ["done"])
    lines = []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0, lines
    [(name, message, commands)] = updates
    assert name == "ct1" and commands == [["sandbox-ai", "hosts", "update", "ct1"]]
    assert "older" in message and "sandbox-ai update)" not in message, message
    checks = [call for call in host.calls if call[:3] == ["session", "import", "-"] and "--check" in call]
    assert len(checks) == 2, "checked again after the update"
    assert not any("update this one" in line for line in lines), lines


def test_c2_declined_it_names_the_hosts_update_never_this_machines(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    host = Answers([NEWER], probe=(0, HELP + " [--place]", ""))

    def declined(name, message, fixes, **kw):
        raise ValueError(f"{message}\n  update it: sandbox-ai hosts update {name}")
    monkeypatch.setattr(m.hosts(), "fix_there", declined)
    lines = []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    text = "\n".join(lines)
    assert "sandbox-ai hosts update ct1" in text and "update this one" not in text, text
    assert "--map" not in text, "no hint at folders: they are not what stopped it"
    assert len([c for c in host.calls if c[:3] == ["session", "import", "-"]]) == 1, "nothing but the check was sent"


def test_c2_a_relay_to_a_host_that_refuses_a_marked_archive_as_newer_gets_its_update(tmp_path, st, monkeypatch):
    """The relay knew only the MCP servers' version (4): a canary's mark (3) went to the bare refusal."""
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    receiver = tmp_path / "receiver.py"
    receiver.write_text("import sys\nsys.stdin.buffer.read()\nprint('sandbox-ai session: it was made by a newer "
                        "sandbox-ai (0.2.90, archive version 3): update this one (sandbox-ai update)', file=sys.stderr)"
                        "\nsys.exit(1)\n")
    updated = []
    monkeypatch.setattr(st.module("transfer_parts"), "update_there",
                        lambda s, host, message, command, fix=False, hooks=None: updated.append((host, message)) or True)
    said = []
    assert st.relay(m, "far", "work", "near", argv=argv, run=run, out=said.append) == 1
    [(host, message)] = updated  # (once: the relay ran once more after it, and the refusal that stayed is said)
    assert host == "near" and "too old to keep that mark" in message, message
    assert not any("(sandbox-ai update)" in line for line in said), "never this machine's update"
    assert any("sandbox-ai hosts run near -- update" in line for line in said), said


# --- C3: a relay's connection that ended on the way --------------------------------------------------------------------

def test_c3_a_relay_whose_connection_to_the_target_ended_says_so(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    receiver = tmp_path / "receiver.py"
    receiver.write_text("import sys\nsys.stdin.buffer.read(10)\nprint('client_loop: send disconnect: Broken pipe', "
                        "file=sys.stderr)\nsys.exit(255)\n")
    said = []
    assert st.relay(m, "far", "work", "near", move=True, argv=argv, run=run, out=said.append) == 1
    text = "\n".join(said)
    assert "cannot be imported" not in text, text
    assert "the connection to near ended (exit status 255) while the state was on its way" in text, text
    # (the target asked whether it kept it - here it does not answer: said, with how to tell; R2 C7)
    assert "hosts run near -- session status work" in text and "on far the session is as it was" in text, text
    assert not [call for call in ran if call[1][:2] == ["session", "stop"]], "nothing stopped at the source"


# --- C4: the host's words name its own commands as this machine types them --------------------------------------------

def test_c4_a_refusal_and_a_failed_start_there_name_that_hosts_commands(tmp_path, st):
    """"-> check the host with: sandbox-ai doctor" and "sandbox-ai gc --pack" are the host's: said as
    `sandbox-ai hosts run HOST -- ...` (before: as this machine's own commands, which check and free this one)."""
    make_session(tmp_path)
    host, lines = StreamHost(imported=(1, "", "sandbox-ai session: no room: free space there (sandbox-ai gc --pack)\n")), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    assert any("(sandbox-ai hosts run ct1 -- gc --pack)" in line for line in lines), lines
    host, lines = StreamHost(resumed=(1, "", "Session failed to start\n  -> check the host with: sandbox-ai doctor\n")), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    assert any("check the host with: sandbox-ai hosts run ct1 -- doctor" in line for line in lines), lines


def test_c4_a_damaged_archive_there_gets_no_hint_at_folders(tmp_path, st):
    make_session(tmp_path)
    host, lines = StreamHost(imported=(1, "", "sandbox-ai session: the archive is damaged (unexpected end of data)\n")), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    assert "damaged" in " ".join(lines) and not any("--map" in line for line in lines), lines
    host, lines = StreamHost(imported=(1, "", "sandbox-ai session: /srv/x is not on this machine\n")), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    assert any("--map LOCAL=REMOTE" in line for line in lines), "a folder's refusal keeps its hint"
