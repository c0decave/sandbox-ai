"""The proxy program's own pieces without a network: the algorithm lists, the pinned host keys' text, the recordings and their
caps, the questions. (They need asyncssh, the image's library: skipped where it is not installed.)"""
import asyncio
import importlib.util
import json
from pathlib import Path
import sys

import pytest

pytest.importorskip("asyncssh")
ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("ssh_proxy_server_under_test", ROOT / "sandbox" / "ssh_proxy_server.py")
S = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(S)


def test_the_modern_lists_are_the_decided_ones_in_their_order():
    algs, missing = S.algorithms()
    assert algs["encryption_algs"] == ["chacha20-poly1305@openssh.com", "aes256-gcm@openssh.com", "aes128-gcm@openssh.com"]
    wanted = [a for a in ("mlkem768x25519-sha256", "sntrup761x25519-sha512", "sntrup761x25519-sha512@openssh.com",
                          "curve25519-sha256") if a not in missing]
    assert algs["kex_algs"] == wanted and algs["kex_algs"][0] == "mlkem768x25519-sha256" and algs["kex_algs"][-1] == "curve25519-sha256"
    assert set(missing) <= {"sntrup761x25519-sha512", "sntrup761x25519-sha512@openssh.com"}   # (only liboqs adds these)
    assert S.WANT_HOSTKEYS == ["ssh-ed25519", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521",
                               "rsa-sha2-512", "rsa-sha2-256"]
    assert algs["compression_algs"] == ["none"]


def test_legacy_adds_sha2_ecdh_dh_and_ctr_and_never_sha1_or_cbc():
    modern, _ = S.algorithms()
    legacy, _ = S.algorithms(True)
    assert legacy["kex_algs"][:len(modern["kex_algs"])] == modern["kex_algs"]
    assert "diffie-hellman-group14-sha256" in legacy["kex_algs"] and "aes256-ctr" in legacy["encryption_algs"]
    everything = " ".join([*legacy["kex_algs"], *legacy["encryption_algs"], *legacy["mac_algs"], *S.WANT_HOSTKEYS])
    for old in ("sha1", "cbc", "3des", "ssh-rsa", "diffie-hellman-group1-sha1", "diffie-hellman-group-exchange-sha1", "arcfour", "md5"):
        assert old not in everything
    assert "hmac-sha2-256" in legacy["mac_algs"] and legacy["mac_algs"] != modern["mac_algs"]


def test_a_pinned_host_on_another_port_is_also_written_the_way_known_hosts_has_it():
    line = "host.example.org ssh-ed25519 AAAA"
    assert S.pins_text({"port": 22, "known_hosts": [line]}) == line + "\n"
    assert S.pins_text({"port": 2200, "known_hosts": [line]}).splitlines() == [line, "[host.example.org]:2200 ssh-ed25519 AAAA"]
    assert S.pins_text({"port": 2200, "known_hosts": ["[host.example.org]:2200 ssh-ed25519 AAAA"]}).splitlines() == [
        "[host.example.org]:2200 ssh-ed25519 AAAA"]
    assert S.pins_text({"port": 22, "known_hosts": []}) == "" and S.pins_text({"port": 22, "known_hosts": ["short"]}) == ""


def session(tmp_path, clock=lambda: 100.0):
    records = S.Records(str(tmp_path / "rec"), run="r", key="k", clock=clock)
    return records, S.Session(records, "shell", "c1", "tester", "h:22", "127.0.0.1:1", pty=True, size=(100, 30), term="xterm")


def test_a_cast_is_asciicast_v2_with_input_output_resize_and_the_humans_marker(tmp_path):
    ticks = iter(range(100, 200))
    records, one = session(tmp_path, clock=lambda: float(next(ticks)))
    one.start_cast()
    one.feed("o", "héllo".encode())
    one.feed("i", b"ls\n")
    one.feed("i", b"echo hi\n", by="human")
    one.resized(120, 40)
    one.finish(0, "closed")
    lines = (tmp_path / "rec" / "s0001.cast").read_text().splitlines()
    header = json.loads(lines[0])
    assert header["version"] == 2 and header["width"] == 100 and header["height"] == 30 and header["env"] == {"TERM": "xterm"}
    assert header["sandbox_ai"]["kind"] == "shell" and header["sandbox_ai"]["user"] == "tester"
    events = [json.loads(line) for line in lines[1:]]
    assert [(e[1], e[2]) for e in events][:5] == [("o", "héllo"), ("i", "ls\n"), ("m", "human"), ("i", "echo hi\n"), ("r", "120x40")]
    assert all(isinstance(e[0], float) for e in events) and events[-1][1] == "m" and "end: closed" in events[-1][2]


def test_a_multibyte_character_split_over_two_chunks_is_one_character(tmp_path):
    records, one = session(tmp_path)
    one.start_cast()
    data = "é".encode()
    one.feed("o", data[:1])
    one.feed("o", data[1:])
    text = "".join(json.loads(line)[2] for line in (tmp_path / "rec" / "s0001.cast").read_text().splitlines()[1:])
    assert text == "é"


def test_the_events_carry_the_run_the_key_and_what_the_caller_said_and_leave_out_nothing_but_none(tmp_path):
    records, _ = session(tmp_path)
    records.event("exec", command="ls", pty=False, nothing=None)
    event = json.loads((tmp_path / "rec" / "events.jsonl").read_text().splitlines()[-1])
    assert event["type"] == "exec" and event["run"] == "r" and event["key"] == "k" and event["command"] == "ls"
    assert event["pty"] is False and "nothing" not in event


def test_a_session_over_its_cap_is_counted_not_kept_and_says_so_once(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "SESSION_CAP", 2000)
    records, one = session(tmp_path)
    one.start_cast()
    for _ in range(50):
        one.feed("o", b"x" * 200)
    assert one.bytes_out == 10000 and one.cast.capped
    assert (tmp_path / "rec" / "s0001.cast").stat().st_size <= 2000
    capped = [json.loads(line) for line in (tmp_path / "rec" / "events.jsonl").read_text().splitlines()
              if json.loads(line)["type"] == "recording-capped"]
    assert len(capped) == 1 and capped[0]["session"] == "s0001"


def test_the_run_cap_holds_over_every_session(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "RUN_CAP", 1500)
    records = S.Records(str(tmp_path / "rec"))
    for _ in range(3):
        one = S.Session(records, "exec", "c", "u", "h:22", "p")
        one.start_cast()
        one.feed("o", b"y" * 400)
    assert records.size <= 1500 and any(e["type"] == "recording-capped" for e in
                                         (json.loads(l) for l in (tmp_path / "rec" / "events.jsonl").read_text().splitlines()))


def test_a_watcher_gets_what_is_recorded_after_it_subscribed_and_the_end(tmp_path):
    records, one = session(tmp_path)
    one.start_cast()
    queue = asyncio.Queue()
    one.subscribers.append(queue)
    one.feed("o", b"after")
    one.finish(3, "closed")
    first, last = queue.get_nowait(), None
    assert first[1:] == ("o", "after")
    items = []
    while not queue.empty():
        items.append(queue.get_nowait())
    assert items[-1] is None and one.info()["status"] == 3 and one.info()["live"] is False and one.info()["input"] is False


def test_a_kill_keeps_its_reason_whatever_ends_the_session_later(tmp_path):
    records, one = session(tmp_path)
    ended = []
    one.close_hook = lambda: ended.append(1)
    one.start_cast()
    one.kill()
    one.finish(None, "the connection ended")
    assert ended == [1] and one.reason == S.KILLED


def test_a_question_without_an_approvals_folder_is_no_and_with_no_answer_is_no(tmp_path):
    assert asyncio.run(S.Asker(None).ask("ssh-pin-host", host="h")) == (False, "the human cannot be asked (no approvals folder)")
    now = [1000.0]
    asker = S.Asker(str(tmp_path / "ap"), timeout=3, clock=lambda: now[0], sleep=lambda s: _advance(now))
    allowed, why = asyncio.run(asker.ask("ssh-legacy-crypto", host="h", problem="x"))
    assert allowed is False and "no answer within 3 s" in why
    question = json.loads(next(p for p in (tmp_path / "ap").glob("*.json") if not p.name.startswith(".")).read_text())
    assert question["kind"] == "ssh-legacy-crypto" and question["host"] == "h" and question["timeout"] == 3
    assert list((tmp_path / "ap").glob("*.done"))


async def _advance(now):
    now[0] += 1.0


def test_the_proxy_refuses_to_start_without_its_keys_in_the_environment(tmp_path, monkeypatch, capsys):
    (tmp_path / "c.json").write_text(json.dumps({"targets": []}))
    monkeypatch.delenv("SANDBOX_AI_SSH_KEY", raising=False)
    monkeypatch.delenv("SANDBOX_AI_SSH_HOSTKEY", raising=False)
    assert S.main(["serve", "--config", str(tmp_path / "c.json")]) == 2
    assert "SANDBOX_AI_SSH_KEY" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        S.main(["serve"])
