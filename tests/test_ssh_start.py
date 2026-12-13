"""`--ssh-key NAME` in a start (docs/design/ssh-keys.md): the key's MCP server is one of the run's servers, defined by the launcher
(as a helper's is), with the key's policy as its own rules and a gateway that counts its refusals; a key that cannot be used
(unknown, --mode agent without pinned host keys) stops the start with its reason; the image it needs is a fix of the start's
checks; the administrator's policy and the security mode hold for it as for any MCP server."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_for_ssh_start_tests", "agent_sandbox.py")
keys = s.load_ssh_keys_module()
m = s.load_mcp_module()
IMAGE = "localhost/sandbox-ai-ssh@sha256:" + "d" * 64


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK", "1")
    keys.save([keys.checked_record({"name": "web", "secret": "WEB_KEY", "targets": ["deploy@www.example.org"], "mode": "mcp"}),
               keys.checked_record({"name": "ag", "secret": "AG_KEY", "targets": ["192.0.2.7"], "mode": "agent"})])


def start(tmp_path, *options, image=(IMAGE, True, False)):
    a = s.parse_args(["claude", *options])
    a.workspaces, a.project_document = [str(tmp_path)], None
    a.ssh_image = image
    return a


def test_the_key_becomes_an_mcp_server_of_the_run_defined_by_the_launcher(tmp_path):
    a = start(tmp_path, "--ssh-key", "web", "--ssh-key", "web")
    s.add_helpers(a)
    assert a.mcp == ["ssh-web"] and a.ssh_key_servers == {"web": "ssh-web"}, "named once"
    definition = a.helper_definitions["ssh-web"]
    assert definition["image"] == IMAGE and definition["ssh_key"] == {"name": "web", "mode": "mcp"}
    assert definition["network"] == "targets" and definition["allow_hosts"] == ["www.example.org:22"]
    assert m.start_servers(a)["ssh-web"] is definition, "every part of the start sees it as it sees a helper"
    assert "helper" not in definition, "it is no helper: its start is no helper's"


def test_the_servers_gateway_has_the_keys_rules_and_counts_its_refusals(tmp_path):
    a = start(tmp_path, "--ssh-key", "web")
    s.add_helpers(a)
    config = s.mcp_gateway(a, "ssh-web")
    assert config["ssh"] == {"key": "web"} and config["server"] == "ssh-web"
    rules = {rule["id"] for source in config["rules"] for rule in source["mcp"]}
    assert {"ssh-target-unknown", "ssh-key-like-command", "ssh-exec-reads", "ssh-exec-asks", "ssh-pin-host"} <= rules
    assert any(source["name"] == "ssh-web (its own rules)" for source in config["rules"])
    # the run's relay judges what holds only in tainted runs: no helper taint rule is made for a key's server
    assert all(source["name"] != "helper" for source in s.mcp_relay_config(a, "ssh-web")["rules"])
    assert s.mcp_relay_config(a, "ssh-web")["ssh"] == {"key": "web"}, "the run's relay counts what was refused for the run"


def test_a_key_that_is_not_there_or_not_built_stops_the_start_with_its_reason(tmp_path):
    with pytest.raises(ValueError, match="--ssh-key nope: no SSH key 'nope'.*web"):
        s.add_helpers(start(tmp_path, "--ssh-key", "nope"))
    with pytest.raises(ValueError, match=r"--ssh-key ag: the target 192.0.2.7:22 has no pinned host key"):
        s.add_helpers(start(tmp_path, "--ssh-key", "ag"))
    a = s.parse_args(["claude", "--ssh-key", "web", "--mcp-socket-dir", str(tmp_path / "sock")])
    a.workspaces = [str(tmp_path)]
    with pytest.raises(ValueError, match="--ssh-key is for an agent's start"):
        s.add_helpers(a)


def test_a_start_without_a_key_changes_nothing(tmp_path):
    a = start(tmp_path)
    s.add_helpers(a)
    assert a.mcp == [] and a.helper_definitions == {} and a.ssh_key_servers == {}


def test_the_image_not_built_is_a_problem_of_the_start_with_its_fix(tmp_path):
    a = start(tmp_path, "--ssh-key", "web", image=(f"localhost/sandbox-ai-ssh@{keys.UNBUILT}", False, False))
    s.add_helpers(a)
    fixes = []
    problems = m.start_problems(a, ["ssh-web"], present=lambda image: False, fixes=fixes)[0]
    assert any("not built yet: sandbox-ai build ssh" in text for text in problems), problems
    assert [fix["commands"] for fix in fixes] == [[["sandbox-ai", "build", "ssh"]]] and fixes[0]["kind"] == "mcp-image"
    # built, the secret of the key not kept yet: the start says so, with the command (never a value)
    (problem,) = m.start_problems(a, ["ssh-web"], present=lambda image: True)[0]
    assert "takes SANDBOX_AI_SSH_KEY from the secret WEB_KEY" in problem and "sandbox-ai secrets set WEB_KEY" in problem


def test_the_options_the_policy_the_mode_and_the_project_file_know_it(tmp_path):
    assert s.SHORT_OPTIONS["--ssh-key"] == "-sy" and s.parse_args(["claude", "-sy", "web"]).ssh_key == ["web"]
    modes = load("modes_for_ssh_start_tests", "modes.py")
    assert "--ssh-key" in modes.WEAKENING_OPTIONS, "a project file that names one is a question when it is trusted"
    a = start(tmp_path, "--ssh-key", "web")
    with pytest.raises(ValueError, match="--mcp is not allowed by the administrator's policy"):
        s.check_policy(a, {"forbid": ["--mcp"]})  # (an SSH key's server is an MCP server)
    assert [rule for rule in modes.RULES if rule[1](a, s) and "--ssh-key" in str(rule[1](a, s))][0][0] == ("paranoid",)


def test_a_project_files_options_may_name_a_key(tmp_path):
    document = {"version": 1, "agent": "claude", "options": ["--ssh-key", "web"]}
    a = s.parse_args(["claude"])
    merged = s.merge_config(["claude"], a, {**document, "workspaces": []})
    assert s.parse_args(merged).ssh_key == ["web"]


def test_the_intro_tells_the_agent_what_an_ssh_keys_server_is_and_keeps_the_key_out_of_it(tmp_path):
    intro = load("intro_for_ssh_start_tests", "intro.py")
    a = start(tmp_path, "--ssh-key", "web")
    s.add_helpers(a)
    state = intro.resources(a, s)
    (item,) = [item for item in state["mcp"] if item["name"] == "ssh-web"]
    assert item["ssh"] is True
    text = intro.text(state)
    assert "- ssh-web - an SSH key you never see: its tools ssh_targets, ssh_exec" in text
    assert "do not try variants" in text and "WEB_KEY" not in text and "www.example.org" not in text
    # attached while it runs: the run's record names it
    run = tmp_path / "run"
    run.mkdir()
    (run / "run.json").write_text(json.dumps({"mcp_servers": ["ssh-web"], "mcp_added": [{"name": "ssh-web", "ssh_key": "web"}]}))
    now = intro.current({"directory": str(run)}, {"mcp": []})
    assert now["mcp"] == [{"name": "ssh-web", "ssh": True}]


def test_a_key_attached_while_it_runs_is_a_server_of_its_own_and_kept_as_ssh_key(tmp_path, monkeypatch):
    a = start(tmp_path, "--ssh-key", "web")
    monkeypatch.setattr(m, "start_arguments", lambda data, extra=(), run=None: start(tmp_path, *extra))
    live, name = m.live_arguments({}, {}, ssh_key="web")
    assert name == "ssh-web" and live.helper_definitions["ssh-web"]["ssh_key"]["name"] == "web"
    assert live.ssh_key_servers == {"web": "ssh-web"}
    # the run's record says whose server it is, and `sandbox-ai keep` offers --ssh-key (never --mcp ssh-web)
    run = tmp_path / "run"
    run.mkdir()
    (run / "run.json").write_text(json.dumps({"mcp_servers": []}))
    m.record_server({"directory": str(run)}, "ssh-web", ssh_key="web")
    record = json.loads((run / "run.json").read_text())
    assert record["mcp_servers"] == ["ssh-web"] and record["mcp_added"] == [{"name": "ssh-web", "helper": None, "ssh_key": "web"}]
    keep = load("keep_for_ssh_start_tests", "keep.py")
    (item,) = keep.extra_items({"name": "x"}, record)
    assert item["option"] == ["--ssh-key", "web"] and item["kind"] == "mcp" and item["source"] == "ssh-keys attach"


def test_the_start_keeps_the_key_as_ssh_key_in_its_options(tmp_path, monkeypatch):
    saved = {}

    class Sessions:
        @staticmethod
        @__import__("contextlib").contextmanager
        def session_lock(key):
            yield

        @staticmethod
        def load(key):
            return {"options": ["--mcp", "fetch"]}

        @staticmethod
        def save(key, data):
            saved.update(data)

        @staticmethod
        def added_options(data, mcp=()):
            return [*data["options"], "--mcp", *mcp]
    monkeypatch.setattr(m, "starts_module", lambda: type("S", (), {"module": staticmethod(lambda name: Sessions)}))
    assert m.keep_server("k1", "ssh-web", ssh_key="web") is True
    assert saved["options"] == ["--mcp", "fetch", "--ssh-key", "web"], "the key, not a server that mcp.json does not define"


def test_the_server_that_runs_is_not_listed_twice_in_a_sessions_parts():
    parts = load("session_parts_for_ssh_start_tests", "session_parts.py")
    assert parts.LIVE["--ssh-key"] == "ssh-keys attach"
