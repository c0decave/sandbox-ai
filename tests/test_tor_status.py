"""The Tor status of a Tor start, read from tor itself through its control socket (vpn_runtime.py: TorControl,
tor_status, tor_command; the torrc's ControlSocket): bootstrap phase, circuits with their relays and countries,
streams, version, tor's own warnings, a new identity (NEWNYM), tor's log. A fake tor control port (fake_tor_control.py)
speaks the control protocol on a Unix socket; no tor, no network. Nothing here asks a service on the internet."""
import importlib.util
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fake_tor_control import FP_EXIT, FP_GUARD, FP_MIDDLE, FakeTorControl  # noqa: E402


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("vpn_runtime_tor_status_test", "vpn_runtime.py")

LOG = """Nov 29 10:00:00.000 [notice] Tor 0.4.8.12 running on Linux.
Nov 29 10:00:01.000 [notice] Bootstrapped 5% (conn): Connecting to a relay
Nov 29 10:00:02.000 [warn] Your system clock just jumped 12 seconds forward; assuming established circuits no longer work.
Nov 29 10:00:03.000 [notice] Bootstrapped 100% (done): Done
Nov 29 10:00:04.000 [warn] Problem bootstrapping. Stuck at 10%
Nov 29 10:00:05.000 [err] Could not bind to 127.0.0.1:9040: Address already in use
"""


@pytest.fixture
def tor(tmp_path):
    """A fake tor control socket and tor's log in a folder of the test."""
    (tmp_path / "tor.log").write_text(LOG)
    with FakeTorControl(tmp_path / "control.sock") as fake:
        fake.log = tmp_path / "tor.log"
        yield fake


def command(fake, *argv):
    """tor_command's one JSON line and its exit status."""
    out = io.StringIO()
    status = rt.tor_command(list(argv), out, path=fake.path, log=fake.log, drop=False)
    return status, json.loads(out.getvalue())


# --- the control protocol ----------------------------------------------------------------------------------------

def test_the_control_client_reads_single_line_multi_line_and_data_block_replies(tor):
    control = rt.TorControl(tor.path)
    try:
        assert control.getinfo("version").startswith("0.4.8.12")
        assert control.getinfo("circuit-status").count("\n") == 2  # three lines in a data block
        assert control.getinfo("stream-status").startswith("21 SUCCEEDED")
        with pytest.raises(rt.TorControlError, match="refused"):
            control.getinfo("no/such/key")
        code, lines = control.command("SIGNAL NEWNYM")
        assert code == 250 and lines == [("OK", None)]
    finally:
        control.close()
    assert tor.commands[0] == "AUTHENTICATE"


def test_a_control_command_is_one_line_never_two(tor):
    control = rt.TorControl(tor.path)
    try:
        with pytest.raises(ValueError, match="one line"):
            control.command("GETINFO version\r\nSETCONF ControlPort=9051")
    finally:
        control.close()
    assert not any(line.startswith("SETCONF") for line in tor.commands)


def test_a_missing_socket_says_the_start_is_older_not_that_tor_is_down(tmp_path):
    with pytest.raises(rt.TorControlError) as error:
        rt.TorControl(tmp_path / "nothing.sock")
    assert error.value.code == "no-control" and "older sandbox-ai" in str(error.value)


def test_a_tor_that_wants_a_password_is_an_auth_error(tmp_path):
    with FakeTorControl(tmp_path / "c.sock", {"authenticate": False}) as fake:
        with pytest.raises(rt.TorControlError) as error:
            rt.TorControl(fake.path)
    assert error.value.code == "auth"


def test_a_dead_socket_file_is_unreachable(tmp_path):
    import socket
    dead = tmp_path / "dead.sock"
    holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    holder.bind(str(dead))
    holder.close()  # (a socket file nothing listens on: what tor leaves when it was killed)
    with pytest.raises(rt.TorControlError) as error:
        rt.TorControl(dead)
    assert error.value.code == "unreachable"


# --- what is read -----------------------------------------------------------------------------------------------

def test_bootstrap_phase_is_parsed_with_its_quoted_summary():
    done = rt.parse_bootstrap('NOTICE BOOTSTRAP PROGRESS=100 TAG=done SUMMARY="Done"')
    assert done == {"percent": 100, "tag": "done", "summary": "Done", "warning": None}
    stuck = rt.parse_bootstrap('WARN BOOTSTRAP PROGRESS=10 TAG=conn_done SUMMARY="Connected to a relay" '
                               'WARNING="Connection timed out" REASON=TIMEOUT')
    assert stuck["percent"] == 10 and stuck["warning"] == "Connection timed out"
    assert rt.parse_bootstrap("garbage")["percent"] == 0 and rt.parse_bootstrap("PROGRESS=999")["percent"] == 100


def test_circuits_are_parsed_with_their_hops_flags_and_purpose():
    found = rt.parse_circuits(f"7 BUILT ${FP_GUARD}~Guardian,${FP_MIDDLE}=Middleman BUILD_FLAGS=ONEHOP_TUNNEL,IS_INTERNAL "
                              "PURPOSE=GENERAL TIME_CREATED=2026-11-29T10:00:00.000000\n8 LAUNCHED PURPOSE=GENERAL\n\n")
    assert [c["id"] for c in found] == ["7", "8"]
    assert found[0]["hops"] == [{"fingerprint": FP_GUARD, "nickname": "Guardian"},
                                {"fingerprint": FP_MIDDLE, "nickname": "Middleman"}]
    assert found[0]["flags"] == ["ONEHOP_TUNNEL", "IS_INTERNAL"] and found[0]["purpose"] == "GENERAL"
    assert found[1]["hops"] == [] and found[1]["status"] == "LAUNCHED"


def test_a_circuit_line_cannot_carry_markup_or_a_bad_fingerprint_into_the_status():
    found = rt.parse_circuits(f"1 BUILT $ZZ~bad,${FP_GUARD}~<b>x</b> PURPOSE=GENERAL")
    assert found[0]["hops"] == [{"fingerprint": FP_GUARD, "nickname": "bxb"}]  # (a nickname: letters and digits only)


def test_streams_are_counted_per_circuit_without_their_targets():
    counts = rt.parse_streams("21 SUCCEEDED 11 198.51.100.9:443\n22 SUCCEEDED 11 example.org:443\n23 NEW 0 x:80\n")
    assert counts == {"11": 2, "0": 1}


# --- tor_command: the document the launcher gets ------------------------------------------------------------------

def test_status_of_a_bootstrapped_tor_with_circuits(tor):
    status, answer = command(tor, "tor-status")
    assert status == 0 and answer["ok"] is True
    assert answer["state"] == "ready" and answer["version"] == "0.4.8.12"
    assert answer["bootstrap"]["percent"] == 100 and answer["circuit_established"] is True
    assert answer["circuits_built"] == 2 and answer["streams"] == 3
    assert answer["traffic"] == {"read": 123456, "written": 7890}
    assert "circuits" not in answer, "the relays are looked up only when asked for (--circuits)"
    assert not any(c.startswith("GETINFO ns/") or c.startswith("GETINFO ip-to-country") for c in tor.commands)


def test_status_with_circuits_names_each_hop_with_its_country(tor):
    status, answer = command(tor, "tor-status", "--circuits")
    assert status == 0
    first = answer["circuits"][0]
    assert first["purpose"] == "GENERAL" and first["status"] == "BUILT" and first["streams"] == 2
    assert [(h["nickname"], h["address"], h["country"]) for h in first["hops"]] == [
        ("Guardian", "203.0.113.10", "de"), ("Middleman", "203.0.113.20", "nl"), ("Exiter", "203.0.113.30", None)]
    assert "Guard" in first["hops"][0]["flags"] and "Exit" in first["hops"][2]["flags"]
    assert answer["circuits"][2]["hops"] == [] and answer["circuits"][2]["status"] == "LAUNCHED"
    # a relay is asked once, however many circuits go through it
    assert tor.commands.count(f"GETINFO ns/id/{FP_GUARD}") == 1


def test_a_bridge_is_no_relay_of_the_consensus_and_has_no_country(tor):
    tor.state["relays"].pop(FP_GUARD)
    _, answer = command(tor, "tor-status", "--circuits")
    guard = answer["circuits"][0]["hops"][0]
    assert guard["nickname"] == "Guardian" and guard["address"] is None and guard["country"] is None


def test_status_of_a_tor_that_is_still_bootstrapping(tor):
    tor.state.update(bootstrap='NOTICE BOOTSTRAP PROGRESS=45 TAG=loading_descriptors SUMMARY="Loading relay descriptors"',
                     established="0", circuits=[], streams=[])
    _, answer = command(tor, "tor-status")
    assert answer["state"] == "bootstrapping" and answer["bootstrap"]["percent"] == 45
    assert answer["bootstrap"]["summary"] == "Loading relay descriptors" and answer["circuits_built"] == 0


def test_a_bootstrapped_tor_without_a_circuit_is_not_ready(tor):
    tor.state.update(established="0", circuits=["13 LAUNCHED PURPOSE=GENERAL"], streams=[])
    _, answer = command(tor, "tor-status")
    assert answer["state"] == "no-circuits" and answer["circuits_built"] == 0


def test_status_carries_tors_own_warnings_newest_last(tor):
    _, answer = command(tor, "tor-status")
    assert [w.split("] ")[0].split("[")[1] for w in answer["warnings"]] == ["warn", "warn", "err"]
    assert "Address already in use" in answer["warnings"][-1]
    assert not any("[notice]" in w for w in answer["warnings"])


def test_warnings_do_not_carry_keys_or_account_numbers(tor):
    tor.log.write_text("Nov 29 10:00:00.000 [warn] bridge cert=" + "A" * 43 + "= failed for 1234567890123456\n")
    _, answer = command(tor, "tor-status")
    text = " ".join(answer["warnings"])
    assert "A" * 43 not in text and "1234567890123456" not in text and "[secret]" in text


def test_a_tor_that_is_gone_says_so_with_its_last_warnings(tmp_path):
    (tmp_path / "tor.log").write_text(LOG)
    out = io.StringIO()
    status = rt.tor_command(["tor-status"], out, path=tmp_path / "gone.sock", log=tmp_path / "tor.log",
                            drop=False)
    answer = json.loads(out.getvalue())
    assert status == 1 and answer["ok"] is False and answer["code"] == "no-control"
    assert "Address already in use" in answer["warnings"][-1]


def test_the_warnings_are_read_before_the_process_becomes_tors_user(tor, monkeypatch):
    """Root reads tor's log (/run/vpn is root's); once the exec has become debian-tor it cannot: the warnings of a
    status that fails after that are the ones read before."""
    def becomes_tor(path):
        tor.log.rename(tor.log.with_name("unreadable.log"))  # (what tor's user sees of root's folder: nothing)
        raise rt.TorControlError("cannot become tor's user to reach its control socket: Operation not permitted")
    monkeypatch.setattr(rt, "drop_to_owner", becomes_tor)
    out = io.StringIO()
    assert rt.tor_command(["tor-status"], out, path=tor.path, log=tor.log) == 1
    answer = json.loads(out.getvalue())
    assert answer["ok"] is False and "Address already in use" in answer["warnings"][-1]


def test_new_identity_sends_newnym_and_nothing_else(tor):
    status, answer = command(tor, "tor-newnym")
    assert status == 0 and answer["ok"] is True and answer["wait"] == 0
    assert tor.state["newnyms"] == 1
    assert [c for c in tor.commands if c.startswith("SIGNAL")] == ["SIGNAL NEWNYM"]
    assert not any(c.startswith(("SETCONF", "RESETCONF", "SETEVENTS", "TAKEOWNERSHIP")) for c in tor.commands)


def test_new_identity_says_how_long_tor_makes_it_wait_and_tolerates_an_older_tor(tor):
    tor.state["newnym_wait"] = 7
    assert command(tor, "tor-newnym")[1]["wait"] == 7
    tor.state["newnym_wait"] = None  # (a tor that does not know GETINFO newnym-wait)
    assert command(tor, "tor-newnym")[1]["wait"] == 0


def test_the_log_look_gives_the_newest_lines_then_only_what_came_after(tor):
    _, first = command(tor, "tor-log", "--lines", "3")
    assert first["ok"] and len(first["lines"]) == 3 and first["lines"][-1].endswith("Address already in use")
    assert first["end"] == len(LOG.encode()) and first["restarted"] is False
    _, none = command(tor, "tor-log", "--since", str(first["end"]))
    assert none["lines"] == [] and none["end"] == first["end"]
    with open(tor.log, "a") as stream:
        stream.write("Nov 29 10:01:00.000 [notice] Heartbeat: Tor's uptime is 6:00 hours\nunfinished li")
    _, more = command(tor, "tor-log", "--since", str(first["end"]))
    assert more["lines"] == ["Nov 29 10:01:00.000 [notice] Heartbeat: Tor's uptime is 6:00 hours"]
    assert more["end"] < len(tor.log.read_bytes()), "an unfinished last line waits for the next look"
    tor.log.write_text("Nov 29 11:00:00.000 [notice] Tor 0.4.8.12 opening log file.\n")  # rotated
    _, rotated = command(tor, "tor-log", "--since", str(more["end"]))
    assert rotated["restarted"] is True and len(rotated["lines"]) == 1


def test_a_log_of_many_megabytes_is_read_by_its_end_only(tor):
    tor.log.write_text("".join(f"Nov 29 10:00:00.000 [notice] line {n} " + "x" * 80 + "\n" for n in range(20000)))
    _, answer = command(tor, "tor-log", "--lines", "5")
    assert len(answer["lines"]) == 5 and "line 19999" in answer["lines"][-1] and answer["skipped_bytes"] > 0
    assert tor.log.stat().st_size > 5 * rt.LOG_LOOK


def test_a_bad_option_is_refused_not_guessed(tor):
    out = io.StringIO()
    assert rt.tor_command(["tor-log", "--since", "x"], out, log=tor.log) == 1
    assert json.loads(out.getvalue())["ok"] is False


def test_an_answer_of_tor_that_is_no_control_reply_is_an_error_not_a_hang(tmp_path):
    import socket
    import threading
    path = tmp_path / "odd.sock"
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    server.listen(1)

    def talk():
        conn, _ = server.accept()
        conn.recv(100)
        conn.sendall(b"HTTP/1.1 400 Bad Request\r\n")
        conn.close()
    threading.Thread(target=talk, daemon=True).start()
    with pytest.raises(rt.TorControlError, match="no control reply"):
        rt.TorControl(path)
    server.close()


# --- the torrc and the container -----------------------------------------------------------------------------------

def tor_profile():
    return {"type": "tor", "tor": {}}


def test_tors_control_port_stays_closed_and_its_control_socket_lies_in_the_containers_own_folder():
    lines = rt.tor_config({}).splitlines()
    assert "ControlPort 0" in lines, "a TCP control port would be the agent's too (the pod shares loopback)"
    assert f"ControlSocket {rt.TOR_CONTROL_SOCKET}" in lines and "ControlSocketsGroupWritable 0" in lines
    assert not any(line.startswith(("HashedControlPassword", "CookieAuthentication")) for line in lines)
    assert str(rt.TOR_CONTROL_SOCKET).startswith("/run/"), "the container's own tmpfs: the agent's container has no /run of it"


def test_the_control_folder_is_tors_alone(tmp_path, monkeypatch):
    """Live (0.2.87 matrix, a Mac): `sandbox-ai tor status` said 'tor has no control socket here (this Tor start is
    from an older sandbox-ai)' for a start of a minute ago - tor 0.4.9 had refused the folder: '/run/tor-control is
    not owned by this user (debian-tor, 950) but by root (0)' (it was root's, 1777). tor makes its control socket only
    in a folder of its own user that nobody else may enter (0700, checked against its User even while it is root);
    root makes it so before tor starts: its mode first (no CAP_FOWNER once it is debian-tor's)."""
    folder = tmp_path / "tor-control"
    owned, real_chmod = [], rt.os.chmod

    def chmod(path, mode):  # as in the container: no CAP_FOWNER, so no chmod once the folder is debian-tor's
        if owned:
            raise PermissionError(1, "Operation not permitted", str(path))
        real_chmod(path, mode)
    monkeypatch.setattr(rt.os, "chown", lambda path, uid, gid, follow_symlinks=True:
                        owned.append((str(path), uid, gid, follow_symlinks)))
    monkeypatch.setattr(rt.os, "chmod", chmod)
    rt.make_control_directory(rt.TOR_UID, folder)
    assert owned == [(str(folder), rt.TOR_UID, rt.TOR_UID, False)]
    assert (folder.stat().st_mode & 0o7777) == 0o700


def test_the_exec_becomes_tors_user_before_it_connects(monkeypatch, tmp_path):
    socket_file = tmp_path / "c.sock"
    socket_file.write_text("")
    calls = []

    class Stat:
        st_uid, st_gid = 950, 950
    monkeypatch.setattr(rt.os, "getuid", lambda: 0)
    monkeypatch.setattr(rt.os, "stat", lambda path: Stat())
    monkeypatch.setattr(rt.os, "setgroups", lambda groups: calls.append(("groups", groups)))
    monkeypatch.setattr(rt.os, "setgid", lambda gid: calls.append(("gid", gid)))
    monkeypatch.setattr(rt.os, "setuid", lambda uid: calls.append(("uid", uid)))
    rt.drop_to_owner(socket_file)
    assert calls == [("groups", []), ("gid", 950), ("uid", 950)], "groups and group first: setuid takes the right away"


def test_the_exec_looks_at_tors_folder_not_into_it(monkeypatch, tmp_path):
    """The control socket's folder is tor's alone (0700): root without CAP_DAC_OVERRIDE cannot look into it - a stat of
    the socket itself failed with 'Permission denied'. The exec becomes the folder's owner; whether the socket is
    there is seen as tor's user."""
    folder = tmp_path / "tor-control"
    folder.mkdir()
    looked, calls = [], []

    def stat_of(path, *a, **k):
        looked.append(Path(path))
        if Path(path) != folder:
            raise PermissionError(13, "Permission denied", str(path))
        return SimpleNamespace(st_uid=950, st_gid=950)
    monkeypatch.setattr(rt.os, "getuid", lambda: 0)
    monkeypatch.setattr(rt.os, "stat", stat_of)
    monkeypatch.setattr(rt.os, "setgroups", lambda groups: calls.append(("groups", groups)))
    monkeypatch.setattr(rt.os, "setgid", lambda gid: calls.append(("gid", gid)))
    monkeypatch.setattr(rt.os, "setuid", lambda uid: calls.append(("uid", uid)))
    rt.drop_to_owner(folder / "control.sock")
    assert looked == [folder] and calls == [("groups", []), ("gid", 950), ("uid", 950)]


def test_a_refused_change_of_user_is_said_not_raised(monkeypatch, tmp_path):
    class Stat:
        st_uid, st_gid = 950, 950
    monkeypatch.setattr(rt.os, "getuid", lambda: 0)
    monkeypatch.setattr(rt.os, "stat", lambda path: Stat())

    def refused(*_):
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(rt.os, "setgroups", refused)
    with pytest.raises(rt.TorControlError, match="cannot become tor's user"):
        rt.drop_to_owner(tmp_path / "c.sock")


def test_the_runtime_main_routes_the_three_commands(tmp_path, monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(rt, "tor_command", lambda argv, out: seen.append(argv) or 0)
    for word in ("tor-status", "tor-newnym", "tor-log"):
        assert rt.main([word, "--circuits"]) == 0
    assert [argv[0] for argv in seen] == ["tor-status", "tor-newnym", "tor-log"]


def test_the_status_asks_nothing_outside(tor, monkeypatch):
    """The brief: 'a Tor check WITHOUT revealing that it comes from sandbox-ai' - everything comes from the local tor
    process: no DNS lookup, no TCP or HTTP connection, no check.torproject.org."""
    import socket

    def refuse(*_a, **_k):
        raise AssertionError("the status asked the network")
    for name in ("create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, refuse)
    monkeypatch.setattr(rt.http.client.HTTPConnection, "connect", refuse)
    monkeypatch.setattr(rt.http.client.HTTPSConnection, "connect", refuse)
    for argv in (["tor-status", "--circuits"], ["tor-newnym"], ["tor-log"]):
        command(tor, *argv)


# --- the launcher's side (tor_live.py): what an exec says is made safe before it is shown ----------------------------

tl = load("tor_live_for_status_test", "tor_live.py")
ESC = chr(27)
BEL = chr(7)


def exec_said(stdout="", stderr="", returncode=0):
    import subprocess
    return lambda command, **kw: subprocess.CompletedProcess(command, returncode, stdout, stderr)


def test_what_the_container_says_is_cleaned_before_it_is_shown():
    hostile = {"ok": True, "state": "evil", "version": "0.4.8" + ESC + "[31m",
               "bootstrap": {"percent": 9999, "tag": "x" * 500, "summary": "a" + BEL + "b"},
               "circuits_built": -5, "streams": "many", "traffic": {"read": "x", "written": 7},
               "warnings": ["line" + ESC + "]0;evil" + BEL, 5, None], "circuits": [
                   {"id": "1" * 100, "status": "BUILT",
                    "hops": [{"nickname": "n" + ESC + "[0m", "address": "not an ip", "country": "GERMANY",
                              "flags": ["Exit", 7]}] * 20},
                   "junk"]}
    clean = tl.clean_status(hostile)
    assert clean["state"] == "down" and clean["bootstrap"]["percent"] == 100 and len(clean["bootstrap"]["tag"]) == 60
    assert clean["circuits_built"] == 0 and clean["streams"] == 0 and clean["traffic"] == {"read": 0, "written": 7}
    text = json.dumps(clean)
    assert ESC not in text and BEL not in text, "control characters are shown escaped, never as they are"
    assert len(clean["warnings"]) == 1 and len(clean["circuits"]) == 2
    hop = clean["circuits"][0]["hops"][0]
    assert len(clean["circuits"][0]["hops"]) == 8 and hop["address"] is None and hop["country"] is None
    assert hop["flags"] == ["Exit"]


def test_an_exec_that_fails_or_says_nothing_is_a_refusal_with_a_code():
    import subprocess
    record = {"vpn_container": "agent-web-vpn"}

    def timed_out(command, **kw):
        raise subprocess.TimeoutExpired(command, 1)
    old = "sandbox-ai vpn runtime: internal entry point; use sandbox-ai vpn"
    for run, code in ((timed_out, "failed"), (exec_said("not json at all\n"), "failed"),
                      (exec_said("", old, 2), "old-container"),
                      (exec_said(json.dumps({"ok": False, "code": "unreachable", "error": "gone"}), "", 1),
                       "unreachable"),
                      (exec_said(json.dumps({"ok": False, "code": "weird", "error": "x"}), "", 1), "failed")):
        with pytest.raises(tl.Refused) as refused:
            tl.ask(record, ["tor-status"], run)
        assert refused.value.code == code, (run, refused.value)


def test_the_exec_is_a_plain_podman_exec_into_the_start_s_tor_container_never_a_shell():
    import subprocess
    seen = []

    def run(command, **kw):
        seen.append((command, kw))
        return subprocess.CompletedProcess(command, 0, json.dumps({"ok": True, "wait": 0}) + "\n", "")
    tl.ask({"vpn_container": "agent-web-vpn", "podman_url": "ssh://u@h/run/podman.sock"}, ["tor-newnym"], run)
    command, kw = seen[0]
    assert command == ["podman", "--remote", "--url", "ssh://u@h/run/podman.sock", "exec", "agent-web-vpn",
                       "/usr/bin/python3", "-I", "/vpn/vpn_runtime.py", "tor-newnym"]
    assert "shell" not in kw and kw["timeout"] == tl.EXEC_TIMEOUT
