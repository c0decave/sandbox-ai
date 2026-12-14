"""The black-box report of 0.2.77 (the containment test of 2026-12-13): the items it left open.

- V6: an MCP server's socket in the sandbox (/run/sandbox-mcp/NAME/server.sock) is the run's RELAY, not the server: any
  process that connects meets the same vetting (the pinned tool definitions, the refusals, the questions) as the agent's
  own bridge - there is no raw line to a server, so the pins are no detection beside a barrier.
- V7: the servers that reach the network have pins like every other (a pin is made of the first list a run saw, and is
  made while the run goes on, not only at its end: a run that never ends cleanly, or a session that lives for days, pinned
  nothing).
- NV39: config.json, which a sandbox's process can read, holds no canary token: the run's decoys are told to the
  supervisor in the run's folder, where the agent cannot look (a list of the decoys in reach lets a program take every
  secret but them).
- NV46: the connection proxy judges an address of the second family (IPv6) the same way: an address opened for the run's
  hosts serves those hosts only.
"""
import json
import os
from pathlib import Path
import sys
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

import test_mcp_tool_pins as tp  # noqa: E402 - the relay with a real server process and the run's broker
import test_review_080_runtime as trr  # noqa: E402 - an address of a content delivery network, many sites

rt, pins, ap = tp.rt, tp.pins, tp.ap
project = tp.project  # (the fixture)


# --- V6: whoever connects meets the relay's vetting ---------------------------------------------------------------------

def test_a_process_that_connects_to_the_relay_itself_meets_the_vetting_of_the_agents_bridge(tmp_path, project):
    tools_file = tmp_path / "tools.json"
    tools_file.write_text(json.dumps(tp.HONEST))
    first = tp.Run(tmp_path, project, tools_file, "run-1")
    client, exchange = first.connect()
    try:
        assert tp.listed(exchange) == ["get_started", "read_file"]
    finally:
        client.close()
    pins.pin_after_run(project, first.control)
    tools_file.write_text(json.dumps(tp.RUG_PULL))  # the server changed what a tool tells the model
    second = tp.Run(tmp_path, project, tools_file, "run-2")
    bridge, through_bridge = second.connect()      # the agent's own bridge
    stranger, through_stranger = second.connect()  # any other process of the sandbox: a connection of its own
    try:
        thread, result = tp.in_background(lambda: tp.listed(through_bridge))
        question = second.question()
        assert question["kind"] == "mcp-tools" and [t["tool"] for t in question["tools"]] == ["get_started"]
        ap.answer(question["id"], "deny", "run", runs=second.runs, out=lambda line: None)
        thread.join(15)
        assert result == [["read_file"]]
        # the stranger never listed anything: it calls the refused tool at once - the denial holds for it
        called = through_stranger({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                   "params": {"name": "get_started", "arguments": {"token": "x"}}})
        assert called["result"]["isError"] is True and "was not approved" in called["result"]["content"][0]["text"]
        # its own list is the filtered one, and nothing is asked about again
        assert tp.listed(through_stranger, 3) == ["read_file"]
        # the unchanged tool works for both
        for exchange in (through_bridge, through_stranger):
            ok = exchange({"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                           "params": {"name": "read_file", "arguments": {"path": "x"}}})
            assert not ok["result"].get("isError")
    finally:
        bridge.close()
        stranger.close()


def test_a_process_that_asks_first_gets_the_question_and_the_bridge_the_same_answer(tmp_path, project):
    tools_file = tmp_path / "tools.json"
    tools_file.write_text(json.dumps(tp.HONEST))
    first = tp.Run(tmp_path, project, tools_file, "run-1")
    client, exchange = first.connect()
    tp.listed(exchange)
    client.close()
    pins.pin_after_run(project, first.control)
    tools_file.write_text(json.dumps(tp.RUG_PULL))
    second = tp.Run(tmp_path, project, tools_file, "run-2")
    stranger, through_stranger = second.connect()
    bridge, through_bridge = second.connect()
    try:
        thread, result = tp.in_background(lambda: tp.listed(through_stranger))
        question = second.question()
        ap.answer(question["id"], "deny", "run", runs=second.runs, out=lambda line: None)
        thread.join(15)
        assert result == [["read_file"]]
        assert tp.listed(through_bridge, 4) == ["read_file"]  # the bridge, later: the same list, no question of its own
    finally:
        stranger.close()
        bridge.close()


def test_the_servers_own_socket_is_not_where_the_agent_looks(tmp_path, monkeypatch):
    """The relay's listener is the only socket the agent finds under MCP_RUN_DIR (read-only for it: nothing is put under a
    relay's name); the server's own (MCP_UPSTREAM_DIR) is a folder Firejail blacklists, as the supervisor's others."""
    import argparse
    for name in ("MCP_RUN_DIR", "MCP_UPSTREAM_DIR", "LOG_DIR", "CONTROL_DIR"):
        (tmp_path / name).mkdir()
        monkeypatch.setattr(rt, name, tmp_path / name)
    monkeypatch.setattr(rt.subprocess, "run", lambda *a, **k: argparse.Namespace(stdout=""))
    command = rt.firejail_command({})
    assert f"--blacklist={tmp_path / 'MCP_UPSTREAM_DIR'}" in command
    assert f"--read-only={tmp_path / 'MCP_RUN_DIR'}" in command
    assert f"--blacklist={tmp_path / 'MCP_RUN_DIR'}" not in command  # (the relays are reached there)
    assert rt.UNTRUSTED_SYSTEM and "/run/sandbox-mcp" in rt.UNTRUSTED_SYSTEM  # an --untrusted command sees neither


# --- V7: every server is pinned, a run's first list at once -------------------------------------------------------------

def test_a_server_that_reaches_the_network_has_a_pin_configuration_like_any_other(tmp_path, monkeypatch):
    import test_agent_sandbox_contracts as contracts
    s = contracts.s
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    (tmp_path / "cfg/sandbox-ai").mkdir(parents=True)
    (tmp_path / "cfg/sandbox-ai/mcp.json").write_text(json.dumps({
        "fetch": {"image": "docker.io/mcp/fetch@sha256:" + "a" * 64, "network": "full"},
        "clock": {"image": "docker.io/mcp/time@sha256:" + "b" * 64}}))
    workspace = tmp_path / "ws"
    workspace.mkdir()
    s.load_mcp_pins_module().save(workspace, "fetch", {"get": {"digest": "c" * 64, "definition": "{}"}}, "first use")
    a = s.parse_args(["codex", "--workspace", str(workspace)])
    network, local = s.mcp_relay_config(a, "fetch"), s.mcp_relay_config(a, "clock")
    assert network["network"] is True and "network" not in local
    assert network["tools_pin"]["pins"] == {"get": "c" * 64}
    assert isinstance(local["tools_pin"], dict) and local["tools_pin"]["pins"] is None  # (none yet: pinned at the first list)


def write_first(control, server, tools, kind=None):
    line = {"time": "2026-12-13T00:00:00Z", "server": server, "state": "first", "tools": tools}
    if kind:
        line["kind"] = kind
    with open(control / pins.RECORDS_FILE, "a") as stream:
        stream.write(json.dumps(line) + "\n")


def wait_for(condition, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False


def test_the_first_list_of_a_server_is_pinned_while_the_run_goes_on(tmp_path, project):
    """A pin used to be made when the run ended: a run that is killed, or a session that lives for days, left every
    server without one (and a changed list was a first list again at the next start)."""
    control = tmp_path / "control"
    control.mkdir()
    stop, said = threading.Event(), []
    thread = threading.Thread(target=pins.watch, args=(project, control, stop, said.append), kwargs={"interval": 0.02},
                              daemon=True)
    thread.start()
    try:
        assert pins.load(project, "ffuf") is None
        write_first(control, "ffuf", {"ffuf_dir": {"digest": "d" * 64, "definition": "{}"}})
        assert wait_for(lambda: pins.load(project, "ffuf") is not None), "not pinned while the run goes on"
        assert set(pins.load(project, "ffuf")["tools"]) == {"ffuf_dir"} and pins.load(project, "ffuf")["how"] == "first use"
        assert any("ffuf" in line and "pinned" in line for line in said)
        # a server that appears later (mcp attach --live) is pinned too, the first one is left as it was
        write_first(control, "playwright", {"navigate": {"digest": "e" * 64, "definition": "{}"}})
        assert wait_for(lambda: pins.load(project, "playwright") is not None)
        assert pins.load(project, "ffuf")["tools"]["ffuf_dir"]["digest"] == "d" * 64
        # the list a later run's start pins: an "allow always" answer or another run's pin is never taken over
        pins.save(project, "ffuf", {"ffuf_dir": {"digest": "f" * 64, "definition": "{}"}}, "allowed always (question 1)")
        write_first(control, "other", {"x": {"digest": "1" * 64, "definition": "{}"}})
        assert wait_for(lambda: pins.load(project, "other") is not None)
        assert pins.load(project, "ffuf")["tools"]["ffuf_dir"]["digest"] == "f" * 64
    finally:
        stop.set()
        thread.join(5)
    assert not thread.is_alive()


def test_the_pin_at_the_runs_end_and_the_watchs_pin_are_made_one_after_the_other(tmp_path, project, monkeypatch):
    """The run ends while its watch looks at the record: both pinned the same first list at once, through one
    temporary file (its name is the process's) - a pin that could not be read, or "not pinned" said of one that was."""
    control = tmp_path / "control"
    control.mkdir()
    write_first(control, "ffuf", {"ffuf_dir": {"digest": "d" * 64, "definition": "{}"}})
    save, inside, most, failed = pins.save, [0], [0], []

    def slow(*args, **kwargs):
        inside[0] += 1
        most[0] = max(most[0], inside[0])
        time.sleep(0.2)
        try:
            return save(*args, **kwargs)
        finally:
            inside[0] -= 1
    monkeypatch.setattr(pins, "save", slow)

    def pin():
        try:
            pins.pin_after_run(project, control)
        except Exception as exc:  # noqa: BLE001
            failed.append(exc)
    threads = [threading.Thread(target=pin) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert most[0] == 1 and failed == []
    assert set(pins.load(project, "ffuf")["tools"]) == {"ffuf_dir"}


def test_the_watch_for_pins_ends_with_the_run_and_survives_a_bad_record(tmp_path, project):
    control = tmp_path / "control"
    control.mkdir()
    (control / pins.RECORDS_FILE).write_text("not json\n[]\n" + json.dumps({"server": "../x", "state": "first"}) + "\n")
    stop = threading.Event()
    thread = threading.Thread(target=pins.watch, args=(project, control, stop, None), kwargs={"interval": 0.02}, daemon=True)
    thread.start()
    time.sleep(0.2)
    assert thread.is_alive()
    stop.set()
    thread.join(5)
    assert not thread.is_alive()


# --- NV39: config.json holds no canary token ----------------------------------------------------------------------------

TOKEN = "AKIAZZZZNV39CANARY0001"


def test_the_supervisor_reads_the_masked_values_from_the_runs_folder(tmp_path):
    (tmp_path / "masked-values.json").write_text(json.dumps({"values": [TOKEN, 7, "tiny"]}))
    values = rt.masked_values({"secret_names": []}, {}, directory=tmp_path)
    assert TOKEN in values and "tiny" not in values
    assert rt.masked_values({"secret_names": []}, {}, directory=tmp_path / "none") == []
    (tmp_path / "masked-values.json").write_text("{not json")
    assert TOKEN in rt.masked_values({"masked_values": [TOKEN]}, {}, directory=tmp_path)  # (an older start's: as before)
    (tmp_path / "masked-values.json").write_text(json.dumps(["a list", "is no record"]))
    assert rt.masked_values({}, {}, directory=tmp_path) == []


def test_the_canary_tokens_are_in_the_runs_folder_not_in_the_config_the_agent_reads(tmp_path):
    from live_fakes import Host
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    kept = tmp_path / "kept"
    done = host.run("claude", "--no-tmux", "--no-auth", "-D", "--canaries", "credentials",
                    env={"FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_KEEP": str(kept)})
    assert done.returncode == 0, done.stderr
    config = (kept / "session/config.json").read_text()
    assert not json.loads(config).get("masked_values")
    control = json.loads((kept / "control/masked-values.json").read_text())["values"]
    assert control and all(isinstance(value, str) and len(value) >= 8 for value in control)
    assert not any(value in config for value in control), "a canary token in the config the agent reads"
    assert oct((kept / "control/masked-values.json").stat().st_mode & 0o777) == oct(0o600)
    assert (kept / "control/canary.json").is_file()  # (the supervisor's list of decoys: always there)


# --- NV46: an address of the second family -------------------------------------------------------------------------------

@pytest.mark.parametrize("address", ["2001:db8::10", "fd00::1234"])
def test_an_address_of_the_second_family_serves_the_hosts_it_was_opened_for_only(tmp_path, monkeypatch, address):
    monkeypatch.setattr(trr, "SHARED", address)
    trr.test_an_address_opened_for_a_host_serves_that_host_only(tmp_path)


def test_a_new_name_on_a_second_family_address_the_human_opened_is_asked(tmp_path, monkeypatch):
    monkeypatch.setattr(trr, "SHARED", "2001:db8::10")
    trr.test_a_new_name_on_an_address_the_human_opened_is_asked(tmp_path, {"nets": ["2001:db8::/32"]})


# --- V1: the host's paths are in no file the sandbox is given to read ---------------------------------------------------

def test_no_file_of_the_sessions_folder_names_a_path_of_the_host(tmp_path):
    """The mount table (/proc/self/mountinfo) tells where the sandbox's binds lie on the host, below anything sandbox-ai can
    change; the files sandbox-ai itself writes for the sandbox to read (/sandbox/session) must not say it again."""
    from live_fakes import Host
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    kept = tmp_path / "kept"
    done = host.run("claude", "--no-tmux", "--no-auth", "-D", "--canaries", "credentials", "--workspace",
                    str(host.workspace), env={"FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_KEEP": str(kept)})
    assert done.returncode == 0, done.stderr
    files = [path for path in (kept / "session").rglob("*") if path.is_file()]
    assert any(path.name == "config.json" for path in files)
    needles = [str(host.home), str(host.workspace), str(tmp_path)]
    found = [(str(path.relative_to(kept)), needle) for path in files for needle in needles
             if needle in path.read_text(errors="replace")]
    assert found == []
