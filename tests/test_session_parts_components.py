"""sandbox-ai session parts: what RUNS for a running start (components) - the agent's container, the proxy, the VPN or
Tor container, the browser, Cairn, the services, MCP servers, helpers, toolchains, workspaces, its display - from its
run's record and the containers of its pod as Podman lists them (a fake Podman here: none runs in the tests).

The user's case (2026-11-28): a session ran Cairn's container (127.0.0.1:8000 in its browser) and the app showed it
nowhere. `session parts` names it, and a container of its pod that no option names is said ("expected": false)."""
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

from test_keep import keep, rewrite, run  # noqa: F401  (fixtures)
from test_net import fake_resolver, net, no_login_runtime, sandbox  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
POD = "agent-codex-1234abcd"


@pytest.fixture
def parts(keep):  # noqa: F811
    spec = importlib.util.spec_from_file_location("parts_components_test", ROOT / "sandbox/session_parts.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    loaded._modules["keep"] = keep
    return loaded


def podman(parts, containers, calls=None, fail=None):
    """A fake Podman whose `ps -a --filter pod=POD --format json` lists CONTAINERS ([(name, state, service label)])."""
    def runner(command, **_):
        if calls is not None:
            calls.append(command)
        if fail is not None:
            raise fail
        assert command[:4] == ["podman", "ps", "-a", "--filter"] and command[4] == f"pod={POD}", command
        rows = [{"Names": [f"{POD}-infra"], "State": "running", "IsInfra": True, "Labels": {}, "StartedAt": 1}]
        rows += [{"Names": [name], "State": state, "IsInfra": False, "StartedAt": 1795852800,
                  "Labels": {"sandbox-ai.service": service} if service else {}} for name, state, service in containers]
        return subprocess.CompletedProcess(command, 0, json.dumps(rows), "")
    parts.RUNNER = runner


def by_kind(data):
    return {(item["kind"], item["name"]): item for item in data["components"]}


def podman_run(run, **fields):  # noqa: F811
    rewrite(run, backend="podman", pod=POD, started="2026-11-28T09:12:00Z", **fields)


def test_every_part_that_runs_is_listed_with_its_state_its_fact_and_the_option_that_names_it(parts, run):  # noqa: F811
    podman_run(run, start_options=["--cairn", "--browser=chromium", "--browser-control", "both", "--vpn", "work",
                                   "--service", "db:postgres:16", "--mcp", "github", "--toolchain=rust", "--gui",
                                   "--llm", "lab"],
               proxy=True, vpn_container=f"{POD}-vpn", vpn_profile="work", vpn_type="wireguard",
               browser={"kind": "chromium", "control": "both", "container": f"{POD}-service-browser"},
               cairn={"board": "http://127.0.0.1:8000", "container": f"{POD}-service-cairn", "workers": ["claude"]},
               services=[{"name": "db", "image": "postgres:16", "ports": [5432], "container": f"{POD}-service-db"}],
               mcp_servers=["github", "helper-qwen-1a2b3c4d"], companions=["opencode"], llm="lab")
    (run["dir"] / "toolchains.json").write_text(json.dumps({"version": 1, "toolchains": [
        {"name": "rust", "version": "1.80.0", "source": "start", "state": "attached", "manifest": {}}]}))
    podman(parts, [(f"{POD}-agent", "running", None), (f"{POD}-vpn", "running", None),
                   (f"{POD}-service-browser", "running", "browser"), (f"{POD}-service-cairn", "running", "cairn"),
                   (f"{POD}-service-db", "running", "db")])
    data = parts.read("codex-1234abcd")
    found = by_kind(data)
    cairn = found[("cairn", "Cairn")]
    assert cairn["state"] == "running" and cairn["option"] == ["--cairn"] and cairn["how"] == "start"
    assert cairn["detail"]["port"] == "8000" and "loopback" in cairn["fact"] and cairn["expected"]
    assert cairn["container"] == f"{POD}-service-cairn" and cairn["since"] == "2026-11-28T08:00:00Z"
    assert found[("agent", "codex")]["container"] == f"{POD}-agent"
    assert found[("proxy", "proxy")]["state"] == "running"
    assert found[("vpn", "work")]["option"] == ["--vpn", "work"]
    assert found[("browser", "chromium")]["detail"]["control"] == "both"
    assert found[("service", "db")]["option"] == ["--service", "db:postgres:16"]
    assert found[("mcp", "github")]["option"] == ["--mcp", "github"]
    assert ("helper", "qwen") in found and ("companion", "opencode") in found
    assert found[("toolchain", "rust")]["option"] == ["--toolchain", "rust"]
    assert ("gui", "display") in found and ("llm", "lab") in found
    assert all(item["expected"] for item in data["components"]), data["components"]
    assert data["started"] == "2026-11-28T09:12:00Z" and data["backend"] == "podman"


def test_the_users_case_cairn_runs_and_is_named_even_when_no_option_of_the_start_names_it(parts, run):  # noqa: F811
    """2026-11-28: Cairn ran in the session's pod and nothing showed it. Its run records it: listed; a container of
    the pod no option names (and no record): listed too - both in the warning colour of the app ("expected": false)."""
    podman_run(run, start_options=["--gui"],
               cairn={"board": "http://127.0.0.1:8000", "container": f"{POD}-service-cairn", "workers": []})
    podman(parts, [(f"{POD}-agent", "running", None), (f"{POD}-service-cairn", "running", "cairn"),
                   (f"{POD}-service-mystery", "running", "mystery")])
    found = by_kind(parts.read("codex-1234abcd"))
    cairn = found[("cairn", "Cairn")]
    assert cairn["state"] == "running" and cairn["option"] is None and cairn["expected"] is False
    assert "no option" in cairn["why"]
    other = found[("container", f"{POD}-service-mystery")]
    assert other["expected"] is False and other["detail"]["service"] == "mystery"
    assert ("container", f"{POD}-infra") not in found  # (the pod's own: not a part)


def test_a_part_the_options_name_that_does_not_run_is_said_with_why(parts, run):  # noqa: F811
    podman_run(run, start_options=["--cairn", "--service", "db:postgres:16"],
               services=[{"name": "db", "image": "postgres:16", "ports": [], "container": f"{POD}-service-db"}])
    podman(parts, [(f"{POD}-agent", "running", None), (f"{POD}-service-db", "exited", "db")])
    found = by_kind(parts.read("codex-1234abcd"))
    assert found[("cairn", "Cairn")]["state"] == "not running" and "records none" in found[("cairn", "Cairn")]["why"]
    assert found[("service", "db")]["state"] == "not running" and "exited" in found[("service", "db")]["why"]


def test_a_paused_start_says_its_parts_are_paused(parts, run, keep, monkeypatch):  # noqa: F811
    podman_run(run, start_options=[])
    podman(parts, [(f"{POD}-agent", "paused", None)])
    target = keep.target
    monkeypatch.setattr(keep, "target", lambda name: ({**target(name)[0], "state": "paused"}, target(name)[1]))
    assert by_kind(parts.read("codex-1234abcd"))[("agent", "codex")]["state"] == "paused"


def test_bubblewrap_has_no_pod_its_agent_is_a_process_and_podman_is_never_asked(parts, run):  # noqa: F811
    rewrite(run, backend="bubblewrap", pod=None, start_options=["--gui"], proxy=True)
    calls = []
    podman(parts, [], calls)
    data = parts.read("codex-1234abcd")
    found = by_kind(data)
    assert calls == []
    assert found[("agent", "codex")]["container"] is None and "process" in found[("agent", "codex")]["fact"]
    assert ("proxy", "proxy") in found and ("gui", "display") in found, sorted(found)


def test_podman_that_does_not_answer_is_said_and_the_record_stands(parts, run):  # noqa: F811
    podman_run(run, start_options=["--cairn"],
               cairn={"board": "http://127.0.0.1:8000", "container": f"{POD}-service-cairn", "workers": []})
    podman(parts, [], fail=subprocess.TimeoutExpired(["podman"], 10))
    data = parts.read("codex-1234abcd")
    assert by_kind(data)[("cairn", "Cairn")]["state"] == "running"
    assert any("Podman was not asked" in note for note in data["notes"])


def test_an_older_run_without_start_options_still_lists_what_runs(parts, run, keep, monkeypatch):  # noqa: F811
    rewrite(run, backend="podman", pod=POD,
            cairn={"board": "http://127.0.0.1:8000", "container": f"{POD}-service-cairn", "workers": []})
    monkeypatch.setattr(keep, "session_options", lambda entry: ["--cairn"])
    podman(parts, [(f"{POD}-agent", "running", None), (f"{POD}-service-cairn", "running", "cairn")])
    data = parts.read("codex-1234abcd")
    assert by_kind(data)[("cairn", "Cairn")]["option"] == ["--cairn"]
    assert any("recorded no start options" in note for note in data["notes"])


def test_what_was_taken_out_while_it_runs_is_listed_as_removed(parts, run):  # noqa: F811
    podman_run(run, start_options=["--mcp", "github", "--mcp", "detached"], mcp_servers=["github"])
    podman(parts, [(f"{POD}-agent", "running", None)])
    data = parts.read("codex-1234abcd")
    assert data["removed"] == [["--mcp", "detached"]]


def test_the_terminal_answer_to_what_runs_lists_every_part(parts, run):  # noqa: F811
    podman_run(run, start_options=["--gui"],
               cairn={"board": "http://127.0.0.1:8000", "container": f"{POD}-service-cairn", "workers": []})
    podman(parts, [(f"{POD}-agent", "running", None), (f"{POD}-service-cairn", "running", "cairn")])
    out = []
    assert parts.run(type("A", (), {"name": "codex-1234abcd", "json": False})(), out=out.append) == 0
    text = "\n".join(out)
    assert "Runs for it now:" in text
    assert "! cairn Cairn: running" in text and "no option names it" in text
    assert "agent codex: running" in text



def test_r4_artex_names_its_console_s_port_on_this_computer_and_says_when_it_ended(parts, run):  # noqa: F811
    """Review round 4 of 0.2.84 (findings 1 and 10): ARTEX's part said "its console on this sandbox's loopback" -
    the console is forwarded to this computer's 127.0.0.1, at the port its forward took (its console.json). An ARTEX
    that ended is not running, with why: its exit status and its output's file."""
    podman_run(run, start_options=["--artex"], artex={"server": "x", "container": f"{POD}-service-artex",
                                                       "console": "sandbox-ai artex console", "data": "session"})
    folder = run["dir"].with_name(run["dir"].name + ".artex")
    folder.mkdir()
    console = {"url": "http://127.0.0.1:8790", "user": "ARTEX", "password": "pw-secret", "container": "c",
               "port": 8790}
    (folder / "console.json").write_text(json.dumps(console))
    podman(parts, [(f"{POD}-agent", "running", None), (f"{POD}-service-artex", "running", "artex")])
    item = by_kind(parts.read("codex-1234abcd"))[("artex", "ARTEX")]
    assert item["state"] == "running" and item["detail"]["port"] == "8790", item
    assert "this computer's 127.0.0.1:8790" in item["fact"] and "loopback" not in item["fact"], item
    assert "pw-secret" not in json.dumps(item)
    (folder / "console.json").write_text(json.dumps({**console, "state": "ended", "exit": 69,
                                                     "log": "/logs/service-artex-x.log"}))
    podman(parts, [(f"{POD}-agent", "running", None), (f"{POD}-service-artex", "exited", "artex")])
    item = by_kind(parts.read("codex-1234abcd"))[("artex", "ARTEX")]
    assert item["state"] == "not running", item
    assert "ARTEX ended (exit 69" in item["why"] and "/logs/service-artex-x.log" in item["why"], item


def test_a_service_that_ended_says_its_exit_status_and_last_words_and_its_capabilities(parts, run):  # noqa: F811
    podman_run(run, start_options=["--service", "pcap"],
               services=[{"name": "pcap", "image": "pcap", "ports": [], "container": f"{POD}-service-pcap",
                          "caps": ["NET_RAW"], "files": "/logs/service-files/x/pcap-20261226-100000"}])

    def runner(command, **_):
        if command[:4] == ["podman", "ps", "-a", "--filter"] and command[4] == f"pod={POD}":
            rows = [{"Names": [f"{POD}-service-pcap"], "State": "exited", "IsInfra": False, "Labels": {}}]
        elif command[1:2] == ["ps"]:
            rows = [{"Names": [f"{POD}-service-pcap"], "State": "exited", "ExitCode": 1}]
        else:
            assert command[1:2] == ["logs"]
            return subprocess.CompletedProcess(command, 0, b"", b"tcpdump: any: You don't have permission\n")
        return subprocess.CompletedProcess(command, 0, json.dumps(rows), "")
    parts.RUNNER = runner
    found = by_kind(parts.read("codex-1234abcd"))[("service", "pcap")]
    assert found["state"] == "not running" and found["why"] == "it ended (exit 1): tcpdump: any: You don't have permission"
    assert found["detail"]["caps"] == ["NET_RAW"] and found["detail"]["exit"] == 1
    assert found["detail"]["service_state"] == "exited" and found["detail"]["files"].endswith("pcap-20261226-100000")
