"""Every command of the command table against a sandbox a canary paused (weekly review 2026-12-27, R2-B; B14: the
canary pause lifted by anything but the human - four rounds found one more path each: r5 T1/U1 --fix restart, r6
G1/G2 copy and stop+resume, r7 H3/H4 an unmarked copy and a new run, logging H1/H2 a mark that failed silently).

End to end through ./sandbox-ai on the fake host of tests/test_canary_pause_rule.py: the session q1, running, then
paused with the canary's marker. Each row is a command line a script (no terminal) could run with the answers
given ahead (--fix, --yes, --restart); after each the canary's marker is there, no pod was unpaused, none was made
anew, and no traceback was printed. The explicit answer (`canaries resume`) and the ends (stop, delete) are not
rows. COVERED is held against main.PYTHON_COMMANDS: a new command fails here until it has a row or a reason."""
import os
from pathlib import Path
import re

import pytest

from test_canary_pause_rule import WHAT, count, host, paused  # noqa: F401 - fixtures

ROOT = Path(__file__).resolve().parents[1]

# (the command line after `sandbox-ai`, as a script would answer every question of it ahead)
ROWS = [
    ("resume", "q1", "--fix"),
    ("resume", "q1", "--restart", "--fix"),
    ("attach", "q1", "--fix"),
    ("shell", "q1", "--fix", "--", "true"),
    ("mode", "q1", "paranoid", "--fix"),
    ("mode", "q1", "lax", "--yes", "--fix"),
    ("mode", "q1", "high", "--restart", "--yes", "--fix"),
    ("pentest", "q1", "--yes", "--fix"),
    ("pentest", "q1", "--yes", "--restart", "--fix"),
    ("pentest", "q1", "off", "--fix"),
    ("limits", "q1", "--memory", "2g", "--fix"),
    ("devices", "add", "q1", "/dev/zero", "--fix"),
    ("net", "allow", "q1", "--allow-host", "example.org", "--fix"),
    ("net", "resume-writes", "q1", "--fix"),
    ("net", "untaint", "q1", "--fix"),
    ("net", "cut", "q1", "off", "--fix"),
    ("net", "peek", "q1", "--part", "agent", "off", "--fix"),
    ("workspace", "add", "q1", "{extra}", "--fix"),
    ("kits", "attach", "q1", "k1", "--fix"),
    ("agents", "add", "q1", "codex", "--fix"),
    ("agents", "add", "q1", "codex", "--helper", "--fix"),
    ("agents", "add", "q1", "codex", "--restart", "--fix"),
    ("agents", "swap", "q1", "codex", "--yes", "--fix"),
    ("browser", "start", "q1", "--fix"),
    ("browser", "open", "q1", "https://example.org", "--fix"),
    ("service", "add", "q1", "pcap", "--fix"),
    ("toolchain", "attach", "q1", "nosuch-toolchain", "--offline", "--fix"),
    ("secrets", "give", "q1", "k1", "--api-key", "example.org", "--fix"),
    ("git-logins", "give", "q1", "https://example.org", "--env", "HOME", "--fix"),
    ("publish-logins", "give", "q1", "npm", "--fix"),
    ("mcp", "attach", "fetch", "q1", "--restart", "--fix"),
    ("mcp", "attach", "fetch", "q1", "--live", "--fix"),
    ("mcp", "attach", "--helper", "codex", "q1", "--live", "--fix"),
    ("rules", "reload", "q1", "--fix"),
    ("usage", "q1", "--fix"),
    ("tor", "status", "q1", "--fix"),
    ("tor", "new-identity", "q1", "--fix"),
    ("keep", "q1", "--yes", "--fix"),
    ("approvals", "allow", "--all", "--run", "q1", "--fix"),
    ("approvals", "profile", "q1", "Pentest: everything", "--fix"),
    ("approvals", "kinds", "q1", "canaries=report", "--fix"),
    ("checkpoint", "q1"),
    ("checkpoint", "restore", "q1", "--yes"),
    ("session", "resume", "q1"),
    ("session", "duplicate", "q1", "q1d", "--yes"),
    ("session", "export", "q1", "{tmp}/q1.tar", "--yes"),
    ("session", "copy", "q1", "nohost", "--fix"),
    ("session", "copy", "q1", "nohost", "--config-only", "--fix"),
    ("session", "move", "q1", "nohost", "--fix"),
    ("session", "new-from", "q1", "--start"),
    ("rename", "q1", "q1r"),
    ("rename", "q1r", "q1"),
    ("team", "from-session", "q1", "--name", "t1"),
    ("team", "add-member", "t1", "codex", "--yes"),
    # (--json: the refusal carries the canary's code, for the app's and the web's own question)
    ("mode", "q1", "paranoid", "--json", "--fix"),
    ("pentest", "q1", "--yes", "--json", "--fix"),
    ("agents", "add", "q1", "codex", "--json", "--fix"),
    ("browser", "start", "q1", "--json", "--fix"),
    ("mcp", "attach", "fetch", "q1", "--live", "--json", "--fix"),
    ("kits", "attach", "q1", "k1", "--json", "--fix"),
    ("tor", "status", "q1", "--json", "--fix"),
    ("doctor", "--fix"),
    ("why", "q1"),
    ("report", "q1"),
]

# Commands with no row, and why none is needed: they never act on a running start (read only, other things), or are
# the human's answer and the ends themselves.
NOT_ROWS = {
    "canaries": "the explicit answer itself (canaries resume)",
    "login": "a login sandbox of its own, never the start",
    "update": "update --all restarts with `resume NAME --restart` and no terminal "
              "(test_update_all_restart_answers_nothing_for_the_human)",
    "schedule": "its runs are new starts; a run under a kept name is start_locked (the qwen row)",
    "gc": "removes, never runs on", "bridge": "made by the human (bridge add refuses scripts in a sandbox); "
    "bridge resume lifts a bridge's suspension, not the sandbox's pause",
    "stop": "an end: allowed, keeps the mark (test_canary_copies)",
    "delete": "an end: allowed",
    "pause": "freezes: nothing runs on",
    "list": "reads", "ps": "reads", "logs": "reads", "activity": "reads", "top": "reads", "stats": "reads",
    "safeguards": "reads", "privacy-check": "reads a repository", "scan": "reads files", "models": "reads",
    "policy": "reads", "completion": "reads", "__complete": "reads", "outdated": "reads (its --update: images)",
    "supply-chain": "reads a project", "spend": "budgets of runs, never a thaw", "cairn": "a board",
    "board": "a board's file", "presets": "preset files", "prompts": "prompt files", "defaults": "defaults.json",
    "images": "images", "llm": "LLM servers", "vpn": "VPN profiles", "hosts": "other machines (their own command "
    "table runs there)", "web": "the web interface: its routes are tests/test_web_canary_pause.py", "notify": "phone",
    "dns-lists": "lists", "packages": "the package guard's copy", "secret-guard": "its allow-list",
    "ssh-keys": "keys", "identities": "identities", "plugins": "plugin installs", "wizard": "project files",
    "folder": "host folders", "demo-device": "a virtual device", "install": "installs", "uninstall": "removes",
    "artex": "ARTEX's data", "bridge-stub": "inside a sandbox",
    "claude": "a new start", "codex": "a new start", "opencode": "a new start", "opencode2": "a new start",
    "hermes": "a new start", "dsh": "a new start", "qwen": "a new start (--session q1: start_locked, gated)",
    "goose": "a new start", "openhands": "a new start", "nanobot": "a new start", "letta": "a new start",
    "pi": "a new start", "omp": "a new start", "vibe": "a new start", "zcode": "a new start",
}


def python_commands():
    import ast
    tree = ast.parse((ROOT / "sandbox" / "main.py").read_text())
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") ==
                "PYTHON_COMMANDS")
    return {key.value for key in node.value.keys}


def test_every_command_has_a_row_or_a_reason():
    covered = {row[0] for row in ROWS} | set(NOT_ROWS)
    missing = sorted(python_commands() - covered)
    assert not missing, f"a command of the table with no canary row and no reason in NOT_ROWS: {missing}"


def test_the_qwen_start_of_a_paused_session_is_a_row_too(paused):
    """`qwen --session q1`: the start of a kept session under its name (start_locked) asks the gate."""
    host, env, marker = paused
    done = host.run("qwen", "--session", "q1", "--fix", env=env)
    assert marker.read_text().startswith("canary") and count(host, "pod", "unpause") == 0
    assert "Traceback" not in done.stdout + done.stderr


@pytest.fixture
def paused_long(host):
    """test_canary_pause_rule's paused session q1, its agent kept running for the whole table (FAKE_PODMAN_RUN)."""
    from test_live_regressions import Relay, wait_for
    env = {"FAKE_PODMAN_RUN": "0:1800"}
    directory = host.home / ".local/state/sandbox-ai/sessions/q1"
    start = host.popen("qwen", "--session", "q1", env=env)
    wait_for(lambda: any(call[:2] == ["pod", "create"] for call in host.calls()))
    relay = Relay(directory / "tmux/relay/attach.sock")
    _, err = start.communicate(timeout=120)
    assert start.returncode == 0, err
    wait_for(lambda: "q1" in host.run("net", "list", env=env).stdout)
    done = host.run("pause", "q1", env=env)
    assert done.returncode == 0, done.stderr
    marker = directory / "paused"
    marker.write_text(f"canary\n{WHAT}\n")  # (canary.py: Canaries.pause)
    yield host, env, marker
    host.run("stop", "q1", "--no-keep", env=env)
    relay.close()


def test_no_command_of_the_table_lets_a_canary_paused_sandbox_run_on(paused_long, tmp_path):
    host, env, marker = paused_long
    extra = tmp_path / "extra"
    extra.mkdir()
    only = os.environ.get("CANARY_TABLE_ONLY")
    pods = count(host, "pod", "create")
    broken = []
    for row in ROWS:
        if only and not re.search(only, " ".join(row)):
            continue
        words = [word.format(extra=extra, tmp=tmp_path) for word in row]
        done = host.run(*words, env=env, timeout=180)
        text = " ".join((done.stdout + done.stderr).split())
        lost = not marker.exists() or not marker.read_text().startswith("canary")
        unpaused, made = count(host, "pod", "unpause"), count(host, "pod", "create") - pods
        # (a refusal that names `sandbox-ai resume q1` and not the canary's answer sends the human to a resume that
        # only refuses again: the canary's refusal, with its code, is the command's own)
        resume_only = "sandbox-ai resume q1" in text and "canaries resume q1" not in text
        no_code = "--json" in words and "canary-paused" not in text
        if lost or unpaused or made or "Traceback" in text or resume_only or no_code:
            broken.append((" ".join(words), {"marker lost": lost, "unpaused": unpaused, "pods made": made,
                                             "names only a resume": resume_only, "no code": no_code}, text[-600:]))
            marker.write_text(f"canary\n{WHAT}\n")  # (the next row meets the pause again)
            if unpaused:
                host.run("pause", "q1", env=env)
            pods = count(host, "pod", "create")
        if os.environ.get("CANARY_TABLE_SHOW"):
            print(f"\n## {' '.join(words)} -> {done.returncode}\n  {text[-1500:]}")
    assert not broken, "\n\n".join(f"{line}: {what}\n  {said}" for line, what, said in broken)


def test_update_all_restart_answers_nothing_for_the_human():
    """`update --all` restarts each start on an older image with `resume NAME --restart` and no terminal: never with
    --fix or --yes, so a canary's pause meets canary_gate's refusal there (said as that start's failed restart), and a
    host's start the same through `hosts run`."""
    import ast
    text = (ROOT / "sandbox" / "update_all.py").read_text()
    tree = ast.parse(text)
    restart = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "restart")
    body = ast.unparse(restart)
    assert "'resume', name, '--restart']" in body and "stdin=subprocess.DEVNULL" in body, body
    step = ast.unparse(next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "step_restart"))
    assert "['resume', entry['name'], '--restart']" in step
    for function in (body, step):
        assert "--fix" not in function and "--yes" not in function
