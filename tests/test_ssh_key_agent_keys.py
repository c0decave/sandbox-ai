"""Variant 1 inside the rest of the SSH keys (docs/design/ssh-keys.md): the shared record and CLI (`sandbox-ai ssh-keys add
--mode agent [--confirm]`, list, show, attach, log), the start's plug-in point (a key of mode agent has no MCP server; the
launcher's hooks start its key container), and the refusals counted in the throttle of variant 2 (runtime.SshThrottle: three
within ten minutes are a circumvention attempt, the safeguards tell the human). No key is read, no Podman, no network."""
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import threading
import time
from types import SimpleNamespace

import pytest

from ssh_key_agent_helpers import Host, k, public_line, ROOT
from launcher_source import launcher_source  # noqa: E402

SANDBOX = ROOT / "sandbox"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


keys = load("ssh_keys_for_agent_tests", "ssh_keys.py")
L = load("agent_sandbox_for_agent_keys_tests", "agent_sandbox.py")
rt = L.RUNTIME
safeguards = load("safeguards_for_agent_keys_tests", "safeguards.py")
HOST = Host()


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK", "1")


class Said(list):
    def __call__(self, text=""):
        self.append(text)


def run(*words):
    out = Said()
    args = keys.parser().parse_args(list(words))
    status = keys.add(args, out, check_secret=lambda name: None) if args.command == "add" else keys.main(list(words), out)
    return status, "\n".join(out)


def add_agent(*more, name="ag", target="deploy@192.0.2.7"):
    return run("add", name, "--secret", "AG_KEY", "--for", target, "--mode", "agent",
               "--known-host", HOST.line("192.0.2.7"), *more)


# -- the CLI ------------------------------------------------------------------------------------------------------------

def test_add_mode_agent_says_what_it_cannot_do_and_keeps_the_confirm_setting():
    status, text = add_agent("--confirm")
    text = " ".join(text.split())  # (wrapped at the terminal's width since review R4)
    assert status == 0 and "--ssh-key ag" in text
    assert k.LIMIT_NOTICE in text and "only mode mcp" in text
    key = keys.find("ag")
    assert key["mode"] == "agent" and key["confirm"] is True and key["known_hosts"] == [HOST.line("192.0.2.7")]
    assert "not built" not in text and "pinned" not in text.replace("pinned: ", "")  # (a pinned key: no note about it)
    listed = run("list")[1]
    assert "agent socket; asks each signature" in listed  # (list is a table since the cli-tables review)
    shown = " ".join(run("show", "ag")[1].split())  # (show wraps its fields at the terminal's width)
    assert "no MCP server and no rules" in shown and k.LIMIT_NOTICE in shown
    data = json.loads(run("show", "ag", "--json")[1])
    assert data["server"] is None and data["rules"] is None and data["targets_allowed"] == ["192.0.2.7:22"]


def test_add_mode_agent_without_a_pin_says_the_start_will_refuse_it():
    status, text = run("add", "ag", "--secret", "AG_KEY", "--for", "192.0.2.7", "--mode", "agent")
    text = " ".join(text.split())  # (wrapped at the terminal's width since review R4)
    assert status == 0 and "no pinned host key" in text and "refused until every target's host key is pinned" in text
    with pytest.raises(ValueError, match="has no pinned host key"):
        L_start_checks("ag")


def test_confirm_belongs_to_the_mode_agent_only():
    with pytest.raises(ValueError, match="confirm .ask before each signature. is for the mode agent"):
        run("add", "web", "--secret", "K", "--for", "www.example.org", "--confirm")


def test_a_replaced_key_forgets_nothing_else_and_the_record_stays_variant_twos():
    add_agent()
    run("add", "web", "--secret", "K", "--for", "www.example.org", "--mode", "mcp")  # (0.2.78: proxy is the default)
    data = json.loads(keys.path().read_text())
    assert data["version"] == 1 and [entry["name"] for entry in data["keys"]] == ["ag", "web"]
    assert all("confirm" in entry for entry in data["keys"])


def test_attach_of_an_agent_key_is_refused_with_its_reason_and_the_other_kind_still_attaches(monkeypatch, capsys):
    add_agent()
    run("add", "web", "--secret", "K", "--for", "www.example.org", "--mode", "mcp")  # (0.2.78: proxy is the default)
    called = []
    monkeypatch.setattr(keys, "mcp_module", lambda: type("M", (), {"attach_live": staticmethod(
        lambda name, start, out=print, ssh_key=None, **more: called.append(name) or {"server": name})}))
    assert run("attach", "swift-otter", "ag")[0] == 1
    said = capsys.readouterr().err
    assert "a running sandbox's mounts and environment are fixed at its start" in said and "--ssh-key ag" in said
    assert "not built" not in said and called == []
    assert run("attach", "swift-otter", "web")[0] == 0 and called == ["ssh-web"]


def test_the_log_shows_the_signatures_and_refusals_of_a_key_container_beside_variant_twos(monkeypatch):
    add_agent()
    stamp = "2026-12-10T10:00:0"
    file = Path(os.environ["XDG_STATE_HOME"]) / "connections-X-run.jsonl"
    file.parent.mkdir(parents=True)
    records = [
        {"time": stamp + "1Z", "event": "ssh-sign", "ssh_key": "ag", "host": "192.0.2.7", "hostkey": "SHA256:abc",
         "user": "deploy", "reason": "signed by ssh-agent"},
        {"time": stamp + "2Z", "event": "ssh-refused", "ssh_key": "ag", "host": "SHA256:def", "hostkey": "SHA256:def",
         "request": "session-bind", "reason": "the host key SHA256:def is not one this key is pinned to"},
        {"time": stamp + "3Z", "event": "ssh-refused", "ssh_key": "other", "host": "x", "reason": "another key's"},
        {"time": stamp + "4Z", "event": "ssh-circumvention", "ssh_key": "ag", "host": "ag", "refused": 3, "window": 600,
         "until": "2026-12-10T10:15:04Z"},
        {"time": stamp + "5Z", "event": "http", "host": "api.example.org"}]
    file.write_text("".join(json.dumps(record) + "\n" for record in records))
    monkeypatch.setattr(keys, "agent_log_files", lambda run=None, limit=30: [file])
    found = json.loads(run("log", "--json")[1])
    assert [(item["outcome"], item["tool"]) for item in found] == [("allowed", "sign"), ("refused", "session-bind"),
                                                                    ("circumvention", None)]
    assert found[0]["target"] == "192.0.2.7" and "host key SHA256:abc" in found[0]["what"]
    refused = json.loads(run("log", "--refused", "--json")[1])
    assert [item["outcome"] for item in refused] == ["refused", "circumvention"]
    text = run("log")[1]
    assert "ALLOWED" in text and "REFUSED" in text and "CIRCUMVENTION" in text


# -- the start ----------------------------------------------------------------------------------------------------------

def start(tmp_path, *options):
    a = L.parse_args(["claude", *options])
    a.workspaces, a.project_document = [str(tmp_path)], None
    return a


def L_start_checks(name):
    a = L.parse_args(["claude", "--ssh-key", name])
    a.workspaces, a.project_document = ["/work"], None
    L.add_helpers(a)
    return a


def test_a_key_of_mode_agent_is_no_mcp_server_but_a_key_the_launcher_starts(tmp_path):
    add_agent()
    run("add", "web", "--secret", "K", "--for", "www.example.org", "--mode", "mcp")  # (0.2.78: proxy is the default)
    a = start(tmp_path, "--ssh-key", "ag", "--ssh-key", "web")
    L.add_helpers(a)
    assert a.ssh_agent_names == ["ag"] and a.ssh_key_servers == {"web": "ssh-web"}
    assert a.mcp == ["ssh-web"] and list(a.helper_definitions) == ["ssh-web"], "an agent key makes no MCP server"
    # only agent keys: the SSH image of the MCP servers is not looked at
    only = start(tmp_path, "--ssh-key", "ag")
    L.add_helpers(only)
    assert only.mcp == [] and only.helper_definitions == {} and not hasattr(only, "ssh_image")


def test_the_options_hook_gives_the_targets_their_source_and_the_names_their_pins(tmp_path):
    add_agent(target="deploy@192.0.2.7:2222")
    a = start(tmp_path, "--ssh-key", "ag")
    k.network_options(a)
    assert a.allow_tcp == ["192.0.2.7:2222"]
    assert {e["what"]: e["source"] for e in L.reach(a)}["192.0.2.7:2222"] == "ssh key ag"


def test_the_start_hook_reads_the_secret_as_a_key_of_the_shared_form_and_wires_the_throttle(tmp_path, monkeypatch):
    """A secret is one line: the base64 of the key's file (ssh_mcp.key_text), as for mode mcp. The key container is
    started with the throttle class of variant 2 (runtime.SshThrottle), the mounts and the variable of the socket set."""
    import base64
    add_agent("--confirm")
    text = "-----BEGIN " + "OPENSSH PRIVATE KEY" + "-----\nxx\n-----END " + "OPENSSH PRIVATE KEY" + "-----\n"
    secret = base64.b64encode(text.encode()).decode()
    seen = {}
    monkeypatch.setattr(k, "prepare_agent_key", lambda run, record, key, spawn=None: (
        seen.update(run=run, record=record, key=key), {"cleanup": lambda: seen.update(ended=True), "mounts": [("/h", "/run/x", "ro")],
                                                      "env": {"SSH_AUTH_SOCK": "/run/x/agent.sock"},
                                                      "extra_allow_tcp": ["192.0.2.7:22"]})[1])
    a = SimpleNamespace(ssh_key=["ag"], offline=False, run_id="r1", backend="podman", image="localhost/x:latest",
                        podman_url=None, log_dir=None, control_dir=None, kit_mounts=[], ask_timeout=20)
    monkeypatch.setattr(k, "_limit_facts", lambda a: {})
    with contextlib.ExitStack() as cleanup:
        k.start_agent_keys(a, cleanup, None, secret=lambda name: secret, throttle=rt.SshThrottle)
    assert seen["key"] == text.encode() and seen["record"]["confirm"] is True and seen["run"].throttle is rt.SshThrottle
    assert seen["ended"] and a.kit_mounts == [("/h", "/run/x", "ro")] and k.environment(a) == {
        "SSH_AUTH_SOCK": "/run/x/agent.sock"}
    with pytest.raises(ValueError, match="the secret AG_KEY: the key is not given, or is not a private key"):
        with contextlib.ExitStack() as cleanup:
            k.start_agent_keys(a, cleanup, None, secret=lambda name: "not a key", throttle=rt.SshThrottle)


def test_the_launcher_passes_the_throttle_of_variant_two():
    source = launcher_source()
    assert "throttle=RUNTIME.SshThrottle" in source


# -- the refusals, counted as variant 2's are ----------------------------------------------------------------------------

class Logged(list):
    def __call__(self, entry):
        self.append(entry)


def talk(side):
    connection = socket.socket(socket.AF_UNIX)
    connection.connect(side.path)
    stream = connection.makefile("rwb")

    def call(**fields):
        stream.write(json.dumps({"id": 1, **fields}).encode() + b"\n")
        stream.flush()
        return json.loads(stream.readline())
    return call, connection


def side_with_throttle(tmp_path, clock=None):
    import tempfile
    log = Logged()
    directory = tempfile.mkdtemp(prefix="sk-", dir="/tmp")
    clock = clock or (lambda: 1_800_000_000.0)

    class Throttle(rt.SshThrottle):
        def __init__(self, server):
            super().__init__(server, clock=clock)
    return k.HostSide(directory, "ag", log, now=clock, throttle=Throttle), log, directory


def test_three_refusals_of_the_agents_own_doing_are_a_circumvention_attempt_and_the_signatures_pause(tmp_path):
    import shutil
    side, log, directory = side_with_throttle(tmp_path)
    call, connection = talk(side)
    try:
        refusal = dict(op="event", category="ssh-refused", request="session-bind", hostkey="SHA256:def",
                       reason="the host key is not one this key is pinned to")
        call(**refusal)
        call(**refusal)
        assert not [e for e in log if e["event"] == "ssh-circumvention"], "two are no attempt"
        # the human's no, a rate limit, an agent that does not answer: none is the agent's doing, none counts
        call(**{**refusal, "counted": False})
        call(**{**refusal, "counted": False})
        assert not [e for e in log if e["event"] == "ssh-circumvention"]
        # a signature ssh-agent itself refused counts as a third
        call(op="result", ok=False, key="ag", hostkey="SHA256:abc", hosts=["192.0.2.7"],
             reason="ssh-agent refused (the destination constraint)")
        (pause,) = [e for e in log if e["event"] == "ssh-circumvention"]
        assert pause["ssh_key"] == "ag" and pause["host"] == "ag" and pause["refused"] == 3 and pause["window"] == 600
        assert pause["until"] == "2027-01-15T08:15:00Z" and pause["seconds"] == 900
        # paused: the next signature is refused with the throttle's words, before ssh-agent or the human is asked
        answer = call(op="sign", key="ag", hostkey="SHA256:abc", hosts=["192.0.2.7"], user="deploy")
        assert answer["allow"] is False and "paused until 2027-01-15T08:15:00Z" in answer["reason"]
        assert "Do not try variants" in answer["reason"] and "ssh-keys log --refused" in answer["reason"]
        assert log[-1]["event"] == "ssh-refused" and log[-1]["verdict"] == "refused"
        # the safeguards tell the human, as they do for variant 2's pause
        found = safeguards.from_connection({**pause, "event": "ssh-circumvention"}, "r1", safeguards.Redactor())
        assert found["kind"] == "ssh-circumvention" and "the SSH key ag" in found["what"]
        assert "sandbox-ai ssh-keys log --refused" in found["fix"]
    finally:
        connection.close()
        side.close()
        shutil.rmtree(directory, ignore_errors=True)


def test_a_pause_ends_by_itself_and_the_signatures_go_on(tmp_path):
    import shutil
    now = [1_800_000_000.0]
    side, log, directory = side_with_throttle(tmp_path, clock=lambda: now[0])
    call, connection = talk(side)
    try:
        for _ in range(3):
            call(op="event", category="ssh-refused", request="sign", reason="x")
        assert call(op="sign", key="ag", hostkey="h", hosts=[])["allow"] is False
        now[0] += 901
        assert call(op="sign", key="ag", hostkey="h", hosts=[])["allow"] is True
        assert [e["event"] for e in log].count("ssh-resume") == 1
    finally:
        connection.close()
        side.close()
        shutil.rmtree(directory, ignore_errors=True)


def test_the_filter_marks_what_is_no_attempt():
    """Only the agent's own doing counts: the human's no, the rate limit and a missing ssh-agent are marked not counted."""
    from ssh_key_agent_helpers import FakeUpstream, bind_message, sign_request, userauth_data, Client
    seen = []
    blob = k.pack_string("ssh-ed25519") + k.pack_string(os.urandom(32))
    agent = k.Filter(FakeUpstream(blob), [k.parse_known_host(HOST.line())], name="ag", event=seen.append,
                     authorize=lambda record: (False, "the human refused"))
    client = Client(agent)
    client.call(bytes([k.SIGN_REQUEST]) + k.pack_string(blob) + k.pack_string(b"x") + k.pack_u32(0))  # no bind: counts
    session, bind = HOST.bind()
    client.call(bind)
    client.call(sign_request(blob, userauth_data(session, blob, HOST.blob)))  # the human said no: does not count
    client.call(bytes([k.ADD_IDENTITY]))  # a change: counts
    client.close()
    assert [(e["reason"][:20], e["counted"]) for e in seen] == [
        ("no session-bind on t", True), ("the human refused", False), ("add is refused: the ", True)]


def test_activity_shows_a_circumvention_attempt_as_denied():
    activity = load("activity_for_agent_keys_tests", "activity.py")
    assert {"ssh-refused", "ssh-circumvention"} <= set(activity.REFUSED_EVENTS)
