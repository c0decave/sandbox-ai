"""`sandbox-ai tor status|new-identity|log` end to end through ./sandbox-ai (live_fakes.Host: only Podman faked): a
running session behind a Tor profile (its run.json names its Tor container), `podman exec` of the Tor container runs the
real vpn_runtime.py (tor-status ...) against a fake tor control port (fake_tor_control.py) - the real client, the real
protocol parsing, the real launcher side. Also the torrc a Tor start writes (ControlSocket, ControlPort 0) and that
nothing in all of it asks the network.

User (2026-11-29): "It is unclear, when you use the browser behind Tor for example, whether Tor really works right
now - how do we solve that?" and "with the Tor network: somehow / somewhere a Tor check, but WITHOUT revealing that it
comes from sandbox-ai - e.g. show Tor in the Board's tools or logs, or the currently connected circuits"."""
import json
from pathlib import Path
import sys
import tempfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fake_tor_control import FP_EXIT, FP_GUARD, start_session_behind_tor  # noqa: E402
from live_fakes import Host  # noqa: E402

@pytest.fixture
def running():
    """A running session "web" behind the Tor profile "anon" whose Tor container's tor is a fake control port."""
    short = Path(tempfile.mkdtemp(prefix="tse-", dir="/tmp"))
    host = Host(short)
    fake, host.record_path, host.record, supervisor = start_session_behind_tor(host, short)
    host.fake = fake
    yield host
    fake.close()
    supervisor.kill()
    supervisor.wait()


def tor(host, *words, env=None):
    return host.run("tor", *words, env=env)


def test_e2e_status_says_what_tor_says_bootstrap_circuits_streams_version_and_warnings(running):
    result = tor(running, "status", "web")
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()  # (the start and its tor's state, then its figures as aligned fields)
    assert lines[:5] == ["web  Tor ready", "  bootstrapped  100% (Done)", "  circuits      2 built", "  streams       3",
                         "  version       tor 0.4.8.12"], result.stdout
    assert "read 120.6 KiB, written 7.7 KiB" in result.stdout
    assert "Your guard Guardian is failing" in result.stdout
    execs = (running.directory / "tor-container" / "execs.jsonl").read_text().splitlines()
    assert json.loads(execs[0])[-2:] == ["/vpn/vpn_runtime.py", "tor-status"] or "tor-status" in json.loads(execs[0])
    assert "agent-session-web-vpn" in json.loads(execs[0])


def test_e2e_status_json_with_circuits_has_the_relays_and_their_countries(running):
    result = tor(running, "status", "web", "--circuits", "--json")
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["ok"] is True and data["state"] == "ready" and data["profile"] == "anon" and data["streams"] == 3
    hops = data["circuits"][0]["hops"]
    assert [(h["nickname"], h["country"], h["address"]) for h in hops] == [
        ("Guardian", "de", "203.0.113.10"), ("Middleman", "nl", "203.0.113.20"), ("Exiter", None, "203.0.113.30")]
    assert hops[0]["fingerprint"] == FP_GUARD and hops[2]["fingerprint"] == FP_EXIT
    text = tor(running, "status", "web", "--circuits").stdout
    row = next(line for line in text.splitlines() if line.split()[:1] == ["11"])  # (the circuits: a table)
    assert row.split()[:4] == ["11", "GENERAL", "BUILT", "2"] and "1. Guardian (DE) 203.0.113.10 guard" in text
    assert "3. Exiter (?) 203.0.113.30 exit" in text


def test_e2e_a_bootstrapping_tor_is_said_to_be_bootstrapping(running):
    running.fake.state.update(bootstrap='NOTICE BOOTSTRAP PROGRESS=40 TAG=loading_status SUMMARY="Loading networkstatus"',
                              established="0", circuits=[], streams=[])
    data = json.loads(tor(running, "status", "web", "--json").stdout)
    assert data["state"] == "bootstrapping" and data["bootstrap"]["percent"] == 40 and data["circuits_built"] == 0


def test_e2e_new_identity_is_tors_newnym_and_only_that(running):
    result = tor(running, "new-identity", "web")
    assert result.returncode == 0, result.stderr
    assert "web: tor was asked for a new identity" in result.stdout and "new circuits" in result.stdout
    assert running.fake.state["newnyms"] == 1
    assert [c for c in running.fake.commands if not c.startswith("GETINFO") and c != "AUTHENTICATE"] == ["SIGNAL NEWNYM"]


def test_e2e_the_log_is_tors_own_and_a_look_follows_on(running):
    first = json.loads(tor(running, "log", "web", "--json").stdout)
    assert first["ok"] and len(first["lines"]) == 3 and "Bootstrapped 100%" in first["lines"][1]
    with open(running.directory / "tor-container" / "run" / "tor.log", "a") as stream:
        stream.write("Nov 29 10:05:00.000 [notice] Heartbeat: Tor's uptime is 6:00 hours\n")
    more = json.loads(tor(running, "log", "web", "--json", "--since", str(first["end"])).stdout)
    assert [line.split("] ")[1][:9] for line in more["lines"]] == ["Heartbeat"]
    plain = tor(running, "log", "web", "--lines", "1").stdout
    assert plain.splitlines() == [more["lines"][0]]


def test_e2e_a_session_that_does_not_run_behind_tor_is_refused_with_the_way(running):
    record = {**running.record, "vpn_profile": "corp", "vpn_type": "wireguard"}
    running.record_path.write_text(json.dumps(record))
    result = tor(running, "status", "web", "--json")
    assert result.returncode == 1
    data = json.loads(result.stdout)
    assert data["ok"] is False and data["code"] == "not-tor" and "sandbox-ai vpn add NAME --tor" in data["error"]
    plain = tor(running, "status", "web")
    assert "does not run behind Tor" in plain.stderr and "the VPN corp" in plain.stderr


def test_e2e_a_tor_container_of_an_older_sandbox_ai_is_said_not_failed(running):
    """The Tor container's runtime is the file mounted at its start: an older one knows no tor-status."""
    result = tor(running, "status", "web", "--json", env={"FAKE_TOR_EXEC_OLD": "1"})
    data = json.loads(result.stdout)
    assert result.returncode == 1 and data["code"] == "old-container" and "restart the start" in data["error"]


def test_e2e_a_tor_start_without_a_control_socket_is_down_with_the_reason_and_its_last_warnings(running):
    running.fake.close()  # (a Tor start of an older sandbox-ai: its torrc had no ControlSocket)
    result = tor(running, "status", "web", "--json")
    data = json.loads(result.stdout)
    assert result.returncode == 0 and data["state"] == "down" and data["problem"]["code"] == "no-control"
    assert "older sandbox-ai" in data["problem"]["error"]
    plain = tor(running, "status", "web").stdout
    assert plain.splitlines()[0] == "web  Tor does not answer", plain  # (why: below it, red on a terminal)
    assert plain.splitlines()[1].startswith("  tor has no control socket here"), plain


def test_e2e_an_unknown_start_and_a_stopped_one_are_refused(running):
    result = tor(running, "status", "nobody", "--json")
    assert result.returncode == 1 and json.loads(result.stdout)["ok"] is False


def test_e2e_the_status_and_its_log_never_name_a_check_service(running):
    """No request to an outside service: the commands run no connection of their own (podman exec is the only thing
    the launcher starts), and what they print and log names none."""
    for words in (("status", "web", "--circuits"), ("new-identity", "web"), ("log", "web")):
        result = tor(running, *words)
        assert "torproject" not in result.stdout + result.stderr
    calls = running.calls()
    assert all(call[0] in ("exec", "ps", "inspect", "info", "version", "pod", "container") for call in calls), calls
    assert all(call[0] != "run" for call in calls), "no container is started for it"
    import ast
    tree = ast.parse((Path(__file__).resolve().parents[1] / "sandbox" / "tor_live.py").read_text())
    docs = {id(node.body[0].value) for node in ast.walk(tree) if isinstance(node, (ast.Module, ast.FunctionDef))
            and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
    strings = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)
               and id(node) not in docs]
    assert not any("torproject" in text or text.startswith(("http://", "https://")) for text in strings), \
        "the code names no outside service (only its docstrings explain that it asks none)"


def test_e2e_the_tor_container_writes_tors_control_socket_into_its_torrc_never_a_control_port():
    """A start that runs: the Tor container's real vpn_runtime.py writes the torrc - ControlSocket in the container's
    own folder, ControlPort still 0 (a TCP port would be the agent's too: the pod shares loopback)."""
    short = Path(tempfile.mkdtemp(prefix="tsc-", dir="/tmp"))
    host = Host(short)
    host.add_image("localhost/sandbox-ai-tor:latest", "localhost/claude-sandbox:latest")
    assert host.run("vpn", "add", "tor-test", "--tor", "--check-url", "https://check.torproject.org/api/ip",
                    "--no-dns-probe").returncode == 0
    done = [[[1, 50, "Loading relay descriptors"], [3, 100, "Done"]]]
    result = host.run("claude", "--vpn", "tor-test", env={
        "FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_KEEP": str(short / "kept"), "FAKE_TOR_SCHEDULE": json.dumps(done),
        "FAKE_TOR_SPEED": "20", "FAKE_TOR_DNS": "{}"})
    torrc = (host.directory / "tor-container" / "run" / "torrc").read_text().splitlines()
    assert "ControlPort 0" in torrc and any(line.startswith("ControlSocket /") and line.endswith("control.sock")
                                            for line in torrc), result.stderr
    assert not any(line.startswith(("ControlPort 9", "HashedControlPassword", "CookieAuthentication")) for line in torrc)
    # (tor's own folder, 0700 - tor 0.4.9 refuses a control folder of another owner, root's 1777 too: 3465a868e)
    assert (host.directory / "tor-container" / "control").stat().st_mode & 0o7777 == 0o700
