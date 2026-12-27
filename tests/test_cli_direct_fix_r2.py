"""Dead-end audit round 2, the command line (2026-12-25): a fixable problem is asked about once and fixed on the spot,
then the original command goes on; --fix does it unasked; without a terminal the refusal names the way; programs get
a machine-readable fix. End to end through the real ./sandbox-ai (tests/live_fakes.py fakes Podman, tmux, npm, ssh)."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402
from test_fixes_e2e import flat, login, on_terminal, CLAUDE, QUESTION  # noqa: E402


@pytest.fixture
def host(tmp_path):
    return F.Host(tmp_path / "h")


def project_file(host, options=("--allow-host", "example.org")):
    path = host.workspace / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "claude", "options": list(options)}))
    return path.resolve()


def trusted(host):
    path = host.home / ".config/sandbox-ai/trusted.json"
    return json.loads(path.read_text()) if path.exists() else {}


# --- C1: a project file that is not trusted ------------------------------------------------------------------------

def test_an_untrusted_project_file_is_shown_trusted_and_the_start_goes_on(host):
    host.add_image(CLAUDE)
    login(host)
    path = project_file(host)
    status, said = on_terminal(host, "claude", answers=[(QUESTION, ""), ("Trust this configuration", "y")])
    text = flat(said)
    assert f"the project file {path} is not trusted" in text
    assert f"look at it and trust it (it is shown first); SECURITY: " in text
    assert '"--allow-host"' in said, "the file is shown before it is trusted"
    assert str(path) in trusted(host), said[-1500:]
    assert "what the start lacked is there now: it goes on" in text
    assert host.stopped_at() is not None, said[-1500:]
    assert said.count(QUESTION) == 1 and "start without the project file? [y/N]" not in text


def test_an_untrusted_project_file_can_be_left_out_instead(host):
    host.add_image(CLAUDE)
    login(host)
    path = project_file(host)
    status, said = on_terminal(host, "claude", answers=[(QUESTION, "c"), ("? [Y/n]", "n"),
                                                        ("start without the project file: --no-config? [y/N]", "y")])
    assert str(path) not in trusted(host)
    assert "going on as: sandbox-ai claude --no-config" in flat(said), said[-1500:]
    assert host.stopped_at() is not None, said[-1500:]


def test_fix_plan_of_an_untrusted_project_file_is_json_with_the_fix(host):
    host.add_image(CLAUDE)
    path = project_file(host)
    done = host.run("claude", "--fix-plan")
    assert done.returncode == 0, done.stderr
    plan = json.loads(done.stdout)
    by = {item["id"]: item for item in plan["fixes"]}
    trust = by[f"project:{path}"]
    assert trust["commands"] == [["sandbox-ai", "wizard", "trust", str(path)]] and trust["terminal"]
    assert trust["verdict"] == "offered" and trust["needed"]
    assert by["option:no-config"]["options"]["add"] == ["--no-config"]
    assert by["option:no-config"]["start"] == "sandbox-ai claude --no-config"
    # a dry run (the app's and the web's check): the refusal as before, its fixes as one JSON line
    dry = host.run("claude", "--dry-run")
    assert dry.returncode == 1 and "is not trusted. Review it, then run: sandbox-ai wizard trust" in dry.stderr
    line = json.loads(dry.stdout.strip().splitlines()[-1])
    assert [item["id"] for item in line["fixes"]] == [f"project:{path}", "option:no-config"]


def test_without_a_terminal_the_untrusted_file_is_refused_with_both_ways_and_fix_trusts_nothing_unseen(host):
    host.add_image(CLAUDE)
    path = project_file(host)
    for args in (("claude",), ("claude", "--fix")):
        done = host.run(*args)
        lines = [line.strip() for line in done.stderr.splitlines()]
        assert done.returncode == 1 and str(path) not in trusted(host) and host.stopped_at() is None
        at = lines.index("What fixes it (copy these lines), then start again:")
        assert lines[at + 1] == f"sandbox-ai wizard trust {path}"
        assert "Or start again on a terminal: sandbox-ai asks there, then does it." in lines
        assert lines[lines.index("Start it this way instead:") + 1] == "sandbox-ai claude --no-config"


def test_fix_on_a_terminal_shows_the_file_and_asks_only_whether_to_trust_it(host):
    host.add_image(CLAUDE)
    login(host)
    path = project_file(host)
    status, said = on_terminal(host, "claude", "--fix", answers=[("Trust this configuration", "y")])
    assert QUESTION not in said and str(path) in trusted(host) and host.stopped_at() is not None, said[-1500:]


def test_a_trusted_project_file_that_is_gone_is_a_choice_never_taken_by_fix(host):
    host.add_image(CLAUDE)
    login(host)
    path = project_file(host)
    assert host.run("wizard", "trust", path, "--yes").returncode == 0
    path.unlink()
    done = host.run("claude", "--fix")
    assert done.returncode == 1 and "is missing; restore it" in done.stderr and str(path) in trusted(host)
    plan = json.loads(host.run("claude", "--fix-plan").stdout)
    assert [(item["id"], bool(item["choice"])) for item in plan["fixes"]] == [
        (f"project:{path}", True), ("option:no-config", True)]
    status, said = on_terminal(host, "claude", answers=[("which one? [a/b], or [n]one:", "a")])
    assert str(path) not in trusted(host) and host.stopped_at() is not None, said[-1500:]


# --- C2: SSH failures to a host ------------------------------------------------------------------------------------

REFUSED_SSH = '''#!/bin/sh
for a in "$@"; do [ "$a" = -G ] && { printf 'hostname ct1\\nuser user\\nport 22\\n'; exit 0; }; done
echo "user@ct1: Permission denied (publickey,password)." >&2
exit 255
'''


def hosts_module(monkeypatch, tmp_path):
    import importlib.util
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    spec = importlib.util.spec_from_file_location("hosts_for_r2cli", F.ROOT / "sandbox" / "hosts.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.save({"box": module.check("box", {"ssh": "user@ct1", "port": 22})})
    return module


def test_hosts_test_names_the_fix_of_a_refused_key_and_json_carries_it(host):
    (host.bin / "ssh").write_text(REFUSED_SSH)
    assert host.run("hosts", "add", "box", "user@ct1").returncode == 0
    done = host.run("hosts", "test", "box")
    assert done.returncode == 1
    lines = [line.strip() for line in done.stderr.splitlines()]
    assert "box refused the SSH key (Permission denied (publickey,password))" in done.stdout  # (as before)
    assert lines[lines.index("What fixes it (copy these lines), then test it again:") + 1] == "sandbox-ai hosts key box"
    assert "Or test it again on a terminal: sandbox-ai asks there, then does it." in lines
    result = json.loads(host.run("hosts", "test", "box", "--json").stdout)
    assert result["problem"] == "key-refused" and result["fix"]["commands"] == [["sandbox-ai", "hosts", "key", "box"]]
    assert result["fix"]["terminal"] and result["fix"]["verdict"] == "offered" and result["fix"]["kind"] == "host"
    refused = host.run("hosts", "key", "box")
    assert refused.returncode != 0 and "needs a terminal" in refused.stderr


def test_hosts_test_asks_once_fixes_what_ssh_refused_and_tests_again(tmp_path, monkeypatch):
    """A new host that lacks everything: its changed key trusted, this machine's key put there, sandbox-ai installed
    - each asked once, done, and the test goes on to the next."""
    h = hosts_module(monkeypatch, tmp_path)
    state = {"left": ["host-key-changed", "key-refused", "not-installed"], "ran": []}

    def fake_test(name, **_kw):
        if state["left"]:
            return {"name": name, "ssh": False, "version": None, "doctor": None, "fixed": [], "warnings": [],
                    "problem": state["left"][0], "error": f"{name}: {state['left'][0]}"}
        return {"name": name, "ssh": True, "version": "sandbox-ai 0.2.87", "doctor": [], "error": None, "fixed": [],
                "warnings": []}

    def ran(argv, out=print):
        state["ran"].append(argv)
        state["left"].pop(0)
        return 0
    monkeypatch.setattr(h, "test", fake_test)
    real_cli = h.cli
    monkeypatch.setattr(h, "cli", ran)
    asked, said = [], []
    result = h.tested("box", said.append, terminal=True, read=lambda prompt: asked.append(prompt) or "y")
    assert result["ssh"] and state["ran"] == [["trust-key", "box"], ["key", "box"], ["install", "box"]]
    assert len(asked) == 3 and all("Do it now and go on?" in prompt for prompt in asked)
    # declined: refused with the command and the flag; --fix: unasked
    state.update(left=["not-installed"], ran=[])
    with pytest.raises(ValueError, match="sandbox-ai hosts install box"):
        h.tested("box", said.append, terminal=True, read=lambda prompt: "n")
    assert state["ran"] == []
    assert h.tested("box", said.append, fix=True, terminal=False)["ssh"] and state["ran"] == [["install", "box"]]
    # --json: nothing asked, the fix in the result
    state.update(left=["host-key-changed"], ran=[])
    result = h.tested("box", said.append, as_json=True)
    assert result["fix"]["command"] == "sandbox-ai hosts trust-key box" and result["fix"]["security"]
    monkeypatch.setattr(h, "cli", real_cli)


def test_hosts_trust_key_shows_both_fingerprints_and_trusts_only_what_was_seen(tmp_path, monkeypatch):
    h = hosts_module(monkeypatch, tmp_path)
    review = {"name": "box", "host": "ct1", "known": False,
              "old": [{"file": "k", "line": 1, "type": "ED25519", "fingerprint": "SHA256:old", "mine": True}],
              "new": [{"type": "ED25519", "fingerprint": "SHA256:new"}]}
    trusted_with = []
    monkeypatch.setattr(h, "review_host_key", lambda name: review)
    monkeypatch.setattr(h, "trust_host_key", lambda name, seen: trusted_with.append(seen) or {
        "name": name, "host": "ct1", "trusted": list(seen)})
    said = []
    with pytest.raises(ValueError, match="--seen SHA256:new"):  # (no terminal: the flag is named)
        h.cli(["trust-key", "box"], said.append)
    assert "  known:     ED25519 SHA256:old" in said and "  shows now: ED25519 SHA256:new" in said and not trusted_with
    assert h.cli(["trust-key", "box", "--seen", "SHA256:new"], said.append) == 0 and trusted_with == [["SHA256:new"]]
    monkeypatch.setattr(h.FIXES(), "on_terminal", lambda: True)
    monkeypatch.setattr(h.FIXES(), "answer", lambda question, read=None: "")  # (Enter: No is the default)
    assert h.cli(["trust-key", "box"], said.append) == 1 and said[-1] == "nothing trusted" and len(trusted_with) == 1
    monkeypatch.setattr(h.FIXES(), "answer", lambda question, read=None: "y")
    assert h.cli(["trust-key", "box"], said.append) == 0 and len(trusted_with) == 2


def test_hosts_key_unlocks_a_locked_key_or_puts_it_on_the_host(tmp_path, monkeypatch):
    h = hosts_module(monkeypatch, tmp_path)
    calls, said = [], []
    monkeypatch.setattr(h, "agent_keys", lambda *a, **k: set())
    monkeypatch.setattr(h, "add_to_agent", lambda key, secret: calls.append(("agent", key, secret)))
    monkeypatch.setattr(h, "install_key", lambda name, secret, create=False: calls.append(
        ("install", name, secret, create)) or "/k/id_ed25519")
    monkeypatch.setattr(h, "key_state", lambda name: {"identity": "/k/id", "locked": True, "public": True})
    args = type("A", (), {"name": "box"})()
    assert h.key_cli(args, said.append, ask=lambda prompt: "fake-passphrase") == 0
    monkeypatch.setattr(h, "key_state", lambda name: {"identity": None, "locked": False, "public": False})
    assert h.key_cli(args, said.append, ask=lambda prompt: "fake-password") == 0
    assert calls == [("agent", "/k/id", "fake-passphrase"), ("install", "box", "fake-password", True)]
    assert "fake-pass" not in " ".join(said)


# --- C3: what the other host lacks is made ON that host -----------------------------------------------------------

@pytest.fixture
def two(tmp_path):
    here, there = F.Host(tmp_path / "here"), F.Host(tmp_path / "there")
    assert here.run("identities", "add", "work").returncode == 0
    started = here.run("claude", "--name", "s1", "--identity", "work", env={"FAKE_PODMAN_RUN": "0:0"})
    assert started.returncode == 0, started.stderr
    here.route_ssh("user@192.0.2.9", there)
    assert here.run("hosts", "add", "ct1", "user@192.0.2.9").returncode == 0
    return here, there


@pytest.mark.parametrize("config_only", [True, False])
def test_a_copy_names_what_the_other_host_lacks_as_commands_for_that_host(two, config_only):
    here, there = two
    done = here.run("session", "copy", "s1", "ct1", "--check", *(["--config-only"] if config_only else []))
    said = done.stdout + done.stderr
    assert done.returncode == 1 and "work" not in identities_of(there), said
    lines = [line.strip() for line in said.splitlines()]
    assert any("on ct1: the identity work is not" in line for line in lines), said
    at = lines.index("What fixes it (copy these lines), then copy it again:")
    assert lines[at + 1] == "sandbox-ai hosts run ct1 -- build claude"
    assert lines[at + 2].startswith("sandbox-ai hosts run ct1 -- identities add"), lines[at + 2]
    assert "Or copy it again with --fix: sandbox-ai does it first, without asking." in lines
    assert not any(line.startswith("sandbox-ai identities add") for line in lines), "never a command for this machine"


@pytest.mark.parametrize("config_only", [True, False])
def test_a_copy_with_fix_makes_it_on_the_other_host_and_goes_on(two, config_only):
    here, there = two
    done = here.run("session", "copy", "s1", "ct1", "--check", "--fix", *(["--config-only"] if config_only else []))
    assert done.returncode == 0, done.stdout + done.stderr
    assert "work" in identities_of(there) and "can start on ct1" in done.stdout


def test_a_copy_on_a_terminal_asks_once_and_makes_it_there(two):
    here, there = two
    status, said = on_terminal(here, "session", "copy", "s1", "ct1", "--check", "--config-only",
                               answers=[(QUESTION, "")])
    assert status == 0 and "work" in identities_of(there), said[-2000:]
    assert "the start on ct1 needs what is not there yet:" in flat(said) and said.count(QUESTION) == 1


def identities_of(host):
    path = host.home / ".config/sandbox-ai/identities.json"
    return json.loads(path.read_text())["identities"] if path.exists() else {}


def test_a_fix_of_another_hosts_plan_runs_there_or_is_named_for_it(tmp_path, monkeypatch):
    h = hosts_module(monkeypatch, tmp_path)
    offered = h.there_fix("box", {"id": "image:claude", "kind": "image", "name": "claude", "verdict": "offered",
                                  "missing": "the image of claude is not built on this host", "title": "build it",
                                  "commands": [["sandbox-ai", "build", "claude"]], "needed": True})
    assert offered["commands"] == [["sandbox-ai", "hosts", "run", "box", "--", "build", "claude"]]
    assert offered["missing"] == "on box: the image of claude is not built" and offered["verdict"] == "offered"
    # the host's package line is never a command for this machine; a command that is no fix of sandbox-ai neither
    for commands in ([["sudo", "apt", "install", "-y", "podman"]], [["sandbox-ai", "delete", "x", "--yes"]],
                     [["rm", "-rf", "/"]]):
        manual = h.there_fix("box", {"id": "tool:podman", "kind": "tool", "name": "podman", "verdict": "offered",
                                     "missing": "podman is not installed on this host", "title": "install it",
                                     "commands": commands, "needed": True})
        assert manual["verdict"] == "manual" and manual["commands"] == [] and manual["title"].startswith("on box: ")
        assert "yours to do on box" in manual["why"]
    assert h.there_fix("box", {"kind": "option", "options": {"add": ["--no-config"]}}) is None
    assert h.there_fix("box", {"kind": "folder", "commands": [["sandbox-ai", "folder", "make", "/x"]]}) is None
    with pytest.raises(ValueError, match="yours to do on box"):  # (nothing sandbox-ai can do: said for that host)
        h.fix_there("box", "refused", [manual], terminal=False)
    sent, typed = h.secret_fixes("box", [("api", "--secret-env", True), ("new", "--api-key", False)])
    assert sent["commands"] == [["sandbox-ai", "secrets", "send", "api", "box", "--yes"]] and sent["choice"]
    assert sent["security"] and typed["terminal"]
    assert typed["commands"] == [["sandbox-ai", "hosts", "run", "box", "--", "secrets", "set", "new"]]


def test_hosts_run_offers_the_secrets_the_host_lacks_and_says_when_it_has_them(tmp_path, monkeypatch):
    """C13: after a start on a host failed for a secret it keeps none of - sent after a yes of its own (No first),
    or typed and kept there; True then: the start runs again."""
    h = hosts_module(monkeypatch, tmp_path)
    monkeypatch.setattr(h, "missing_secrets", lambda name, args: [("api", "--secret-env API", True)])
    ran, asked = [], []
    run_command = lambda command, terminal: (ran.append(command) or 0, [])  # noqa: E731
    assert h.secrets_brought("box", ["claude"], terminal=True, read=lambda prompt: asked.append(prompt) or "",
                             run_command=run_command) is False and ran == []  # (Enter: not sent)
    assert asked and asked[-1].rstrip().endswith("[y/N]") and "SECURITY: its value goes over SSH" in asked[-1]
    assert h.secrets_brought("box", ["claude"], terminal=True, read=lambda prompt: "y", run_command=run_command)
    assert ran == [["sandbox-ai", "secrets", "send", "api", "box", "--yes"]]
    said = []
    monkeypatch.setattr(h, "secrets_note", lambda name, args, missing=None: said.append(missing))
    assert h.secrets_brought("box", ["claude"], terminal=False) is False and said == [[("api", "--secret-env API", True)]]


# --- C12: secrets send to a host without a primary password --------------------------------------------------------

def test_secrets_send_sets_the_hosts_primary_password_on_the_spot_and_sends_again(tmp_path, monkeypatch):
    import importlib.util
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    spec = importlib.util.spec_from_file_location("secret_store_for_r2cli", F.ROOT / "sandbox" / "secret_store.py")
    ss = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ss)
    monkeypatch.setattr(ss, "get", lambda name: "fake-value")
    state = {"password": False, "sets": 0, "ran": []}

    class Hosts:
        LOCAL = "local"

        @staticmethod
        def load():
            return {"box": {}}

        @staticmethod
        def run(host, args, input=None, timeout=None):
            if args[:2] == ["secrets", "list"]:
                return 0, "NAME STORE\n", ""
            state["sets"] += 1
            return (0, "api kept\n", "") if state["password"] else (ss.EXIT_NO_PASSWORD, "", "no primary password")

    def typed_there(command, **_kw):
        state["ran"].append(command[3:])
        state["password"] = True
        return type("Done", (), {"returncode": 0})()
    real = ss.password_set_there
    asked = []
    # without a terminal: refused as before, with the command for this machine
    with pytest.raises(ss.NoPrimaryPassword, match="sandbox-ai hosts run box -- secrets password set"):
        ss.send("api", "box", print, yes=True, hosts=Hosts)
    monkeypatch.setattr(ss, "password_set_there", lambda host, ask=None, yes=False: real(
        host, ask=lambda question: asked.append(question) or True, run=typed_there, terminal=True))
    said = []
    assert ss.send("api", "box", said.append, yes=True, hosts=Hosts) == 0
    assert state["ran"] == [["hosts", "run", "box", "--", "secrets", "password", "set"]] and len(asked) == 1
    assert state["sets"] == 3 and said[0].startswith("api sent to box"), said
    assert "fake-value" not in " ".join(said + asked)


# --- C4: no Podman ------------------------------------------------------------------------------------------------

def without_podman(host):
    (host.bin / "podman").unlink()
    host.env["PATH"] = str(host.bin)  # (no /usr/bin: this machine's own podman, if any, is not found either)
    for tool in ("sh", "bash", "env", "id", "uname", "python3", "cat", "dirname", "readlink", "mkdir", "rm", "sed",
                 "grep", "sort", "date", "tr", "head", "awk", "basename", "ls", "stat", "mktemp", "cp", "mv", "tmux"):
        import shutil
        found = shutil.which(tool)
        if found and not (host.bin / tool).exists():
            (host.bin / tool).symlink_to(found)


def package_line(done):
    lines = [line.strip() for line in done.stderr.splitlines()]
    at = next((i for i, line in enumerate(lines) if line.startswith("What fixes it (copy these lines)")), None)
    return lines[at + 1] if at is not None else None


def test_without_podman_build_and_vpn_name_the_package_fix(host):
    import importlib.util
    spec = importlib.util.spec_from_file_location("hostinit_for_r2cli", F.ROOT / "sandbox" / "hostinit.py")
    hostinit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hostinit)
    command = hostinit.install_command(["podman"])
    if not command:
        pytest.skip("this machine's package manager is not known to hostinit")
    import shlex
    without_podman(host)
    build = host.run("build", "claude")
    assert build.returncode == 1 and "Podman is not installed on this host" in build.stderr, build.stderr
    assert package_line(build) == shlex.join(command), build.stderr
    assert "command not found" not in build.stderr and "sandbox-ai doctor" not in build.stderr
    spec = importlib.util.spec_from_file_location("vpn_for_r2cli", F.ROOT / "sandbox" / "vpn.py")
    vpn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vpn)
    import unittest.mock
    with unittest.mock.patch("shutil.which", lambda tool, *a, **k: None):
        with pytest.raises(ValueError, match="Podman is not installed here; this needs it") as raised:
            vpn.need_podman(["podman"])
    assert shlex.join(command) in str(raised.value) and raised.value.fixes[0]["kind"] == "tool"
    vpn.need_podman(["podman", "--remote", "--url", "ssh://x"])  # (a remote engine's client: not this check's)


def test_need_tools_refuses_with_the_package_fix_and_goes_on_when_they_are_there():
    import importlib.util
    spec = importlib.util.spec_from_file_location("fixes_for_r2cli", F.ROOT / "sandbox" / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    assert fixes.need_tools(["sh"], "refused") == []
    with pytest.raises(fixes.Missing, match="^no podman here") as raised:
        fixes.need_tools(["podman"], "no podman here", which=lambda tool: None, terminal=False)
    (item,) = raised.value.fixes
    assert item["kind"] == "tool" and item["name"] == "podman"
    if item["commands"]:
        assert fixes.command_text(item["commands"][0]) in str(raised.value)


# --- C6, C7: the doctor asks, fixes, checks again; --json carries a fix for a hint's own command -------------------

def doctor_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("doctor_for_r2cli", F.ROOT / "sandbox" / "doctor.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_doctor_json_carries_a_fix_for_a_hint_that_names_a_command():
    d = doctor_module()
    fix = d.fix_of("warn", "Package guard", "no copy", "build it now: sandbox-ai packages update")
    assert fix["commands"] == [["sandbox-ai", "packages", "update"]] and fix["verdict"] == "offered"
    assert not fix["terminal"] and not fix["needed"]
    fix = d.fix_of("warn", "Secrets", "2 plain", "sandbox-ai secrets unlock")
    assert fix["commands"] == [["sandbox-ai", "secrets", "unlock"]] and fix["terminal"]
    fix = d.fix_of("warn", "Updates", "timer off", "turn it on again: sandbox-ai update mode notify (or systemctl "
                                                   "--user enable --now sandbox-ai-update.timer)")
    assert fix["commands"] == [["sandbox-ai", "update", "mode", "notify"]] and not fix["terminal"]
    for hint, command in (("sudo modprobe tun", ["sudo", "modprobe", "tun"]),
                          ("sudo modprobe -a nft_chain_nat nft_redir (persist in /etc/modules-load.d/), or start "
                           "with --no-proxy", ["sudo", "modprobe", "-a", "nft_chain_nat", "nft_redir"]),
                          ("sudo sysctl dev.tty.legacy_tiocsti=0 (kernel 6.2+), or use --backend podman",
                           ["sudo", "sysctl", "dev.tty.legacy_tiocsti=0"])):
        fix = d.fix_of("fail", "X", "y", hint)
        assert fix["commands"] == [command] and fix["verdict"] == "manual", hint
    # a hint with a placeholder, or with no command, names no fix
    for hint in ("git config --global user.name ...; needed only for --git-identity", "sandbox-ai mcp add NAME",
                 "install nftables and util-linux (nft, nsenter)", "sandbox-ai resume ... --restart", ""):
        assert d.fix_of("warn", "X", "y", hint) is None, hint


def test_doctor_on_a_terminal_asks_does_it_and_never_runs_an_optional_fix_unasked(monkeypatch):
    d = doctor_module()
    f = d.fixes()
    plan = [f.fix("image", "claude", "Image claude: not built", "build it", [["sandbox-ai", "build", "claude"]]),
            f.fix("login", "codex", "Login codex: none", "log in", [["sandbox-ai", "login", "codex"]], terminal=True,
                  needed=False),
            f.tool_fix(["podman"], manager=("apt", ["sudo", "apt", "install", "-y"]))]
    ran = []
    run_command = lambda command, terminal: (ran.append(command) or 0, [])  # noqa: E731
    # --fix without a terminal: the build alone, as before
    assert d.fixed(plan, True, False, run_command=run_command) == ["image:claude"] and len(ran) == 1
    # a terminal: one question for what is needed, then the optional login with its own, No first
    ran.clear()
    asked = []
    answers = iter(["c", "y", "y", "n"])  # (the sudo line is asked about too, C5: declined here)
    done = d.fixed(plan, False, True, read=lambda prompt: asked.append(prompt) or next(answers),
                   run_command=run_command)
    assert done == ["image:claude", "login:codex"] and len(asked) == 4 and asked[2].rstrip().endswith("[y/N]")
    assert not any(command[0] == "sudo" for command in ran)
    # declined: nothing runs; only optional ones: each asked
    ran.clear()
    assert d.fixed(plan, False, True, read=lambda prompt: "n", run_command=run_command) == [] and ran == []
    assert d.fixed(plan[1:2], False, True, read=lambda prompt: "y", run_command=run_command) == ["login:codex"]
    assert d.fixed(plan[2:], True, False) is None  # (nothing of sandbox-ai's own)


# --- C8: a live command for a stopped start ------------------------------------------------------------------------

def net_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("net_for_r2cli", F.ROOT / "sandbox" / "net.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_command_for_a_stopped_start_offers_to_start_it_and_goes_on(monkeypatch):
    net = net_module()
    entry = {"name": "web", "state": "stopped", "kind": "session"}
    record = {"run": "r1", "start": "web", "agent": "claude"}
    monkeypatch.setattr(net, "not_running", lambda name, runs, command=None: net.NotRunning(
        "web is stopped: start it first", entry, restart=["resume", "web"] if net.resumable(entry, command) else None))
    ran, asked = [], []
    state = {"runs": {}}

    def run_command(command, terminal):
        ran.append(command)
        state["runs"] = {"r1": record}
        return 0, []
    error = net.not_running("web", {}, "net allow")
    assert error.code == "restart" and error.restart == ["resume", "web"]  # (for --json: launcher.live_refusal)
    found = net.resumed(error, "net allow", terminal=True, read=lambda prompt: asked.append(prompt) or "",
                        run_command=run_command, again=lambda: state["runs"], sleep=lambda seconds: None)
    assert found is record and ran == [["sandbox-ai", "resume", "web"]]
    assert asked == ["agent-sandbox: web is stopped: start it again now and go on with net allow? [Y/n] "]
    # declined, no terminal, a command that only looks, or one with its own way for a stopped start: nothing is started
    ran.clear()
    assert net.resumed(error, "net allow", terminal=True, read=lambda prompt: "n", run_command=run_command) is None
    assert net.resumed(error, "net allow", terminal=False, run_command=run_command) is None
    for command in ("workspace add", "workspace remove", None, "net cut"):
        other = net.not_running("web", {}, command)
        assert net.resumed(other, command, terminal=True, read=lambda prompt: "y", run_command=run_command) is None
    assert ran == []
    # (dead-end audit r4, Q6: `usage` and `net show` named the resume and never asked - they go on once it runs too)
    # (round 9: what is listed while it runs goes on too - workspace, git-logins, secrets and devices list)
    for command in ("net allow", "limits", "devices add", "git-logins give", "secrets give", "publish-logins give",
                    "usage", "net show", "workspace list", "git-logins list", "secrets list", "devices list"):
        assert net.resumable(entry, command), command
    assert not net.resumable({**entry, "kind": "mcp"}, "net allow")
    assert not net.resumable({**entry, "state": "orphaned"}, "net allow")


def test_json_refusal_of_a_live_command_for_a_stopped_start_carries_the_words_that_start_it(host):
    started = host.run("claude", "--name", "s1", env={"FAKE_PODMAN_RUN": "0:0"})
    assert started.returncode == 0, started.stderr
    done = host.run("devices", "add", "s1", "/dev/null", "--json")
    refusal = json.loads(done.stdout)
    assert done.returncode == 1 and refusal["code"] == "restart" and refusal["restart"] == ["resume", "s1"], refusal
    assert "s1 is stopped: start it first (sandbox-ai resume s1)" in refusal["error"]


# --- C9: attach and shell on a stopped or paused session ----------------------------------------------------------

def test_attach_to_a_stopped_session_asks_once_and_resumes_it(host):
    started = host.run("claude", "--name", "s1", env={"FAKE_PODMAN_RUN": "0:0"})
    assert started.returncode == 0, started.stderr
    refused = host.run("attach", "s1")  # (no terminal: the one command that does it, as before)
    assert refused.returncode != 0 and "Session s1 is stopped" in refused.stderr
    assert "resume it with: sandbox-ai resume s1" in refused.stderr  # (the words of e0e0f63e0)
    before = len(host.calls())
    status, said = on_terminal(host, "attach", "s1", answers=[("resume it now and attach? [Y/n]", "n")])
    assert status != 0 and "resume it with: sandbox-ai resume s1" in said and len(host.calls()) == before  # (declined)
    status, said = on_terminal(host, "attach", "s1", answers=[("resume it now and attach? [Y/n]", "")],
                               env={"FAKE_PODMAN_RUN": "0:0"})
    assert "Session s1 is stopped" in said and said.count("resume it now and attach? [Y/n]") == 1
    assert any(call[:2] == ["pod", "create"] for call in host.calls()[before:]), said[-1500:]  # (it was started again)


# --- C22: an orphaned run that keeps no start ----------------------------------------------------------------------

def test_a_command_for_an_orphaned_run_offers_to_end_it_no_first(monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("starts_for_r2cli", F.ROOT / "sandbox" / "starts.py")
    starts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(starts)
    asked = []
    assert starts.orphan_end_asked("web", "attach", terminal=False) is False
    assert starts.orphan_end_asked("web", "attach", read=lambda p: asked.append(p) or "", terminal=True) is False
    assert starts.orphan_end_asked("web", "attach", read=lambda p: "y", terminal=True) is True
    assert asked[0].rstrip().endswith("End it now (its pod is stopped)? [y/N]") and "attach cannot reach it" in asked[0]


# --- C10, C23: team start ------------------------------------------------------------------------------------------

def test_team_start_names_what_its_members_lack_with_the_flag_and_fix_makes_it(host):
    for agent in ("claude", "codex"):
        login(host, agent)
    args = ("team", "start", "t1", "--agents", "claude,codex", "-w", host.workspace)
    done = host.run(*args, "--", "--identity", "work")
    said = done.stdout + done.stderr
    lines = [line.strip() for line in said.splitlines()]
    assert done.returncode == 1 and "work" not in identities_of(host), said
    assert any(line.startswith("sandbox-ai team: no member of t1 was started:") for line in lines), said
    at = lines.index("What fixes it (copy these lines), then start it again:")
    assert any(line.startswith("sandbox-ai identities add") for line in lines[at + 1:at + 4]), lines[at:at + 5]
    assert "Or start it again with --fix: sandbox-ai does it first, without asking." in lines
    assert not (host.home / ".local/state/sandbox-ai/teams/t1").exists()  # (nothing is left of the name)
    fixed = host.run(*args, "--fix", "--", "--identity", "work")
    assert "work" in identities_of(host), fixed.stdout + fixed.stderr


def test_team_start_asks_once_about_what_a_failed_start_left_no_first(tmp_path, monkeypatch):
    import importlib.util
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    spec = importlib.util.spec_from_file_location("team_for_r2cli", F.ROOT / "sandbox" / "team.py")
    team = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(team)
    deleted, asked = [], []
    monkeypatch.setattr(team, "delete", lambda name, yes, out, run: deleted.append((name, yes)) or 0)
    left = team.Exists("team t1 exists without its record (a start that was ended before it wrote it): remove it "
                       "with: sandbox-ai team delete t1 --yes")
    assert team.leftover_removed("t1", left, print, terminal=False) is False
    assert team.leftover_removed("t1", left, print, terminal=True, read=lambda p: asked.append(p) or "") is False
    assert deleted == [] and asked[0].rstrip().endswith("and start? [y/N]") and "sandbox-ai team delete" not in asked[0]
    assert team.leftover_removed("t1", left, print, terminal=True, read=lambda p: "y") is True
    assert team.leftover_removed("t1", left, print, yes=True, terminal=False) is True and len(deleted) == 2
    other = team.Exists("team t1 exists; see: sandbox-ai team show t1, or delete it first")
    assert team.leftover_removed("t1", other, print, yes=True) is False  # (a team that is there: never removed so)


# --- C11, C16: a secret that is not kept, outside the start --------------------------------------------------------

def fixes_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("fixes_for_r2cli_b", F.ROOT / "sandbox" / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    return fixes


def test_a_secret_that_is_not_kept_is_asked_about_and_kept_on_the_spot():
    fixes = fixes_module()
    ran, asked = [], []
    run_command = lambda command, terminal: (ran.append((command, terminal)) or 0, [])  # noqa: E731
    assert fixes.secret_offered("GH", terminal=False, run_command=run_command) is False and ran == []
    assert fixes.secret_offered("GH", read=lambda p: asked.append(p) or "n", terminal=True,
                                run_command=run_command) is False and ran == []
    assert fixes.secret_offered("GH", "the LLM server x", read=lambda p: "", terminal=True, run_command=run_command)
    assert ran == [(["sandbox-ai", "secrets", "set", "GH"], True)]
    assert asked[0] == ("agent-sandbox: there is no secret GH: keep it now: its value is asked in this terminal, "
                        "never shown? [Y/n] ")


def test_git_logins_add_keeps_the_missing_secret_when_asked_and_notes_it_without_a_terminal(host):
    done = host.run("git-logins", "add", "https://git.example.org", "--user", "me", "--secret", "GH")
    assert done.returncode == 0 and "note: the secret GH is not kept yet: sandbox-ai secrets set GH" in done.stdout
    status, said = on_terminal(host, "git-logins", "add", "https://git2.example.org", "--user", "me", "--secret",
                               "GH2", answers=[("never shown? [Y/n]", "n")])
    assert status == 0 and "note: the secret GH2 is not kept yet" in said  # (declined: the note, as before)
    assert said.count("[Y/n]") == 1


def test_vpn_add_mullvad_without_a_terminal_names_the_flag_instead_of_a_traceback(host):
    done = host.run("vpn", "add", "m1", "--mullvad")
    assert done.returncode != 0 and "Traceback" not in done.stderr and "EOFError" not in done.stderr, done.stderr
    assert "give --account-secret NAME" in done.stderr


def test_ssh_keys_add_takes_the_key_file_and_keeps_the_secret_itself(host, tmp_path):
    import shutil
    if not shutil.which("ssh-keygen"):
        pytest.skip("needs ssh-keygen")
    key = tmp_path / "id_test"
    import subprocess
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    refused = host.run("ssh-keys", "add", "k1", "--secret", "K1", "--for", "user@host.example.org")
    assert refused.returncode != 0 and "add --key-file FILE" in refused.stderr
    done = host.run("ssh-keys", "add", "k1", "--secret", "K1", "--for", "user@host.example.org", "--key-file", key,
                    env={"SANDBOX_AI_SECRETS_PLAIN": "1"})
    assert done.returncode == 0, done.stdout + done.stderr
    assert "K1: the private key of" in done.stdout and "PRIVATE KEY" not in done.stdout + done.stderr
    assert "k1" in host.run("ssh-keys", "list").stdout
    again = host.run("ssh-keys", "add", "k2", "--secret", "K1", "--for", "user@host.example.org", "--key-file", key,
                     env={"SANDBOX_AI_SECRETS_PLAIN": "1"})
    assert again.returncode != 0 and "the secret K1 is kept already" in again.stderr


# --- C17: JSON refusals that were empty or carried no way on -------------------------------------------------------

def test_json_refusals_of_toolchain_attach_mode_and_resume_fix_plan_are_json_with_the_way_on(host):
    started = host.run("claude", "--name", "s1", env={"FAKE_PODMAN_RUN": "0:0"})
    assert started.returncode == 0, started.stderr
    done = host.run("toolchain", "attach", "s1", "go", "--json")
    refusal = json.loads(done.stdout)
    assert done.returncode == 1 and refusal["ok"] is False and "s1 is stopped" in refusal["error"], refusal
    assert refusal["code"] == "restart" and refusal["restart"] == ["resume", "s1"]
    done = host.run("mode", "s1", "high", "--json")
    refusal = json.loads(done.stdout)
    assert done.returncode == 1 and "s1 is stopped" in refusal["error"] and refusal["restart"] == ["resume", "s1"]
    nothing = host.run("toolchain", "attach", "nosuch", "go", "--json")
    assert json.loads(nothing.stdout)["code"] == "refused"
    # resume --fix-plan of a session whose project file changed since: {"fixes": [], "error"}, not an empty output
    (host.workspace / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "claude", "options": []}))
    for words in (("resume", "s1", "--fix-plan"), ("session", "resume", "s1", "--fix-plan")):
        done = host.run(*words)
        if done.returncode == 0:
            assert isinstance(json.loads(done.stdout)["fixes"], list)
        else:
            plan = json.loads(done.stdout)
            assert plan["fixes"] == [] and plan["error"], (words, done.stdout, done.stderr)


# --- C14: "only a restart gives it" is asked on a terminal and done -------------------------------------------------

def test_a_refusal_only_a_restart_lifts_asks_once_no_first_and_runs_the_restart():
    fixes = fixes_module()
    error = ValueError("s1 runs with Bubblewrap ...: sandbox-ai resume s1 --restart --backend podman --browser")
    error.code, error.restart = "restart", ["resume", "s1", "--restart", "--backend", "podman", "--browser"]
    ran, asked = [], []

    def run(command, terminal):
        ran.append((command, terminal))
        return 0, []
    assert fixes.restart_offered(error, terminal=False, run_command=run) is None and ran == []
    for no in ("", "n"):  # (No first: the agent's sandbox starts again)
        assert fixes.restart_offered(error, terminal=True, read=lambda q: no, run_command=run) is None
    assert ran == []
    done = fixes.restart_offered(error, terminal=True, read=lambda q: asked.append(q) or "y", run_command=run)
    assert done == 0 and ran == [(["sandbox-ai", *error.restart], True)]
    assert "restart it now" in asked[0] and "[y/N]" in asked[0] and "resume s1 --restart" in asked[0]
    plain = ValueError("refused")  # (the caller's words where the refusal names none; none: nothing asked)
    assert fixes.restart_offered(plain, terminal=True, read=lambda q: pytest.fail("asked")) is None
    assert fixes.restart_offered(plain, ["resume", "s1", "--restart"], terminal=True, read=lambda q: "y",
                                 run_command=run) == 0


def test_toolchain_attach_runs_the_restart_it_names_when_asked(monkeypatch, capsys):
    import importlib.util
    spec = importlib.util.spec_from_file_location("r2_toolchains", F.ROOT / "sandbox" / "toolchains.py")
    t = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(t)
    fixes, ran = t.module("fixes"), []
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "y")
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: (ran.append(command) or 0, []))
    net = t.module("net")
    monkeypatch.setattr(net, "running", lambda: {})
    monkeypatch.setattr(net, "choose", lambda runs, run, command=None: {"run": "r1"})

    def restart_only(record, value, **kw):
        t.refuse_live(record, value, "runs in podman machine's VM", keeper=lambda record, value: True)
    monkeypatch.setattr(t, "session_of", lambda record: "s1")
    monkeypatch.setattr(t, "attach_offered", restart_only)
    assert t.main(["attach", "s1", "go"]) == 0
    assert ran == [["sandbox-ai", "resume", "s1", "--restart"]]
    assert "restart it now with: sandbox-ai resume s1 --restart" in capsys.readouterr().err
    ran.clear()
    assert t.main(["attach", "s1", "go", "--json"]) == 1 and ran == []  # (--json: nobody is asked)


# --- C15, C27: update of a git checkout; an unknown command names the near one ----------------------------------------

def main_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("r2_main", F.ROOT / "sandbox" / "main.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def test_update_of_a_git_checkout_pulls_and_installs_when_asked_or_with_yes(tmp_path, capsys):
    main, ran = main_module(), []

    def run(command):
        ran.append(command)
        return 0
    assert main.checkout_updated(tmp_path, [], terminal=False, run=run) is None and ran == []
    assert "--yes" in capsys.readouterr().err  # (without a terminal: the one flag that does it)
    assert main.checkout_updated(tmp_path, [], terminal=True, read=lambda q: "n", run=run) is None and ran == []
    asked = []
    assert main.checkout_updated(tmp_path, [], terminal=True, read=lambda q: asked.append(q) or "", run=run) == 0
    assert ran == [["git", "-C", str(tmp_path), "pull", "--ff-only"],
                   ["bash", str(tmp_path / "install.sh"), "--from", str(tmp_path)]]
    assert "[Y/n]" in asked[0] and "git pull --ff-only" in asked[0]
    ran.clear()
    assert main.checkout_updated(tmp_path, ["--yes"], terminal=False, read=lambda q: pytest.fail("asked"),
                                 run=run) == 0 and len(ran) == 2
    ran.clear()  # (a pull that fails stops it: nothing is installed from a tree that did not move)
    assert main.checkout_updated(tmp_path, ["--yes"], run=lambda command: ran.append(command) or 1) == 1
    assert len(ran) == 1 and "exit status 1" in capsys.readouterr().err


def test_an_unknown_command_names_the_near_one(host):
    done = host.run("docter")
    assert done.returncode == 2 and "unknown command 'docter' (did you mean doctor?)" in done.stderr
    done = host.run("qqqqzz")
    assert done.returncode == 2 and "did you mean" not in done.stderr and "__complete" not in done.stderr


# --- C18: `mcp add` of a server the catalog has not published yet goes on into the build's question -------------------

def test_mcp_add_of_an_unpublished_server_goes_into_the_build_question_on_a_terminal(monkeypatch, capsys):
    import importlib.util
    spec = importlib.util.spec_from_file_location("r2_mcp", F.ROOT / "sandbox" / "mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    with pytest.raises(ValueError, match="no digest for it yet") as refused:
        m.definition_from_entry({"name": "axross", "kind": "oci", "image": "example.org/x"})
    assert refused.value.code == "build"
    built = []

    def not_published(*args, **kwargs):
        raise refused.value
    monkeypatch.setattr(m, "add", not_published)
    monkeypatch.setattr(m, "build_cli", lambda a, sources: built.append((a.name, a.build)) or 0)
    with pytest.raises(ValueError, match="--build builds it here"):  # (no terminal: the refusal names the flag)
        m.cli(["add", "axross"])
    assert built == []
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True, raising=False)
    assert m.cli(["add", "axross"]) == 0 and built == [("axross", True)]
    assert "no digest for it yet (not published)" in capsys.readouterr().err


# --- C21: an MCP server that runs otherwise than this start needs it: its stop is a fix (a choice) --------------------

def test_a_server_running_otherwise_carries_its_stop_as_a_choice_never_taken_by_fix():
    import importlib.util
    spec = importlib.util.spec_from_file_location("r2_mcp_stop", F.ROOT / "sandbox" / "mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    said = "MCP server demo is running with a different definition or other rules; stop it first: sandbox-ai mcp stop demo"
    error = m.stop_first(said, "demo")
    assert str(error) == said
    (item,) = error.fixes
    assert item["id"] == "mcp-stop:demo" and item["commands"] == [["sandbox-ai", "mcp", "stop", "demo"]]
    assert item["choice"] and item["security"] and item["verdict"] == "offered"
    fixes, ran = m.launcher().FIXES, []

    def run(command, terminal=False):
        ran.append(command)
        return 0, []
    with pytest.raises(ValueError) as refused:  # (--fix never takes a choice: the starts that use it would lose it)
        fixes.resolve(said, error.fixes, mode="standard", fix_all=True, terminal=False, run_command=run,
                      out=lambda text: None)
    assert ran == [] and "mcp stop demo" in str(refused.value)
    done = fixes.resolve(said, error.fixes, mode="standard", only=["mcp-stop:demo"], terminal=False, run_command=run,
                         out=lambda text: None)
    assert ran == [["sandbox-ai", "mcp", "stop", "demo"]] and done == ["mcp-stop:demo"]
    assert fixes.plan_json(error.fixes, "standard", "all")["fixes"][0]["id"] == "mcp-stop:demo"


# --- C25: a model Ollama has not is pulled on its server (asked, or --pull) ------------------------------------------

def test_llm_load_pulls_a_model_ollama_has_not_when_asked_or_with_pull(monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("r2_llm", F.ROOT / "sandbox" / "llm.py")
    llm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(llm)

    class Client:
        timeout = 10

        def __init__(self):
            self.calls, self.timeouts = [], []

        def json(self, path, body=None):
            self.calls.append((path, body))
            self.timeouts.append(self.timeout)
            return {"status": "success"}
    client = Client()
    assert llm.ollama_pulled(client, "m:1", terminal=False) is False and client.calls == []
    assert llm.ollama_pulled(client, "m:1", terminal=True, read=lambda q: "") is False and client.calls == []
    asked = []
    assert llm.ollama_pulled(client, "m:1", terminal=True, read=lambda q: asked.append(q) or "y", out=lambda t: None)
    assert client.calls == [("/api/pull", {"model": "m:1", "stream": False})] and "[y/N]" in asked[0]
    assert client.timeouts == [llm.PULL_TIMEOUT] and client.timeout == 10
    assert llm.ollama_pulled(client, "m:2", pull=True, read=lambda q: pytest.fail("asked"), out=lambda t: None)
    client.json = lambda path, body=None: {"error": "pull model manifest: file does not exist"}
    with pytest.raises(ValueError, match="did not pull m:3: pull model manifest"):
        llm.ollama_pulled(client, "m:3", pull=True, out=lambda t: None)


# --- C24: images: a base image or a variant that is not there is made after one question ------------------------------

def test_images_makes_the_base_image_it_lacks_when_asked_and_goes_on(monkeypatch, capsys):
    import importlib.util
    spec = importlib.util.spec_from_file_location("r2_images", F.ROOT / "sandbox" / "images.py")
    images = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(images)
    error = images.made_by(ValueError("no base image x: run sandbox-ai build claude"), "build it", "build", "claude")
    assert error.makes == {"title": "build it", "command": ["sandbox-ai", "build", "claude"]}
    calls, ran, answers = [], [], ["y"]

    def packages(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise error
        return [("apt", "git", "2.43")]

    class Fixes:
        YES = ("", "y", "yes", "j", "ja")
        terminal = True

        def on_terminal(self):
            return self.terminal

        def answer(self, question, read=None):
            return answers.pop(0)

        def run_one(self, command, terminal=False):
            ran.append(command)
            return 0, []
    fixes = Fixes()
    monkeypatch.setattr(images, "fixes_module", lambda: fixes)
    monkeypatch.setattr(images, "packages", packages)
    assert images.main(["packages", "claude"], out=lambda text: None) == 0  # (asked, built, tried again)
    assert ran == [["sandbox-ai", "build", "claude"]] and len(calls) == 2
    assert "no base image x" in capsys.readouterr().err
    calls.clear(), ran.clear(), answers.append("n")
    assert images.main(["packages", "claude"], out=lambda text: None) == 1 and ran == []  # (declined: it stands)
    calls.clear()
    fixes.terminal = False
    assert images.main(["packages", "claude"], out=lambda text: None) == 1 and ran == []  # (no terminal: the line)
    fixes.terminal = True
    calls.clear()
    assert images.main(["--json", "packages", "claude"], out=lambda text: None) == 1 and ran == []  # (--json: unasked)


# --- S33: a kept start whose folder is gone: made again after one question (No first) --------------------------------

def test_a_kept_start_whose_folder_is_gone_offers_to_make_it_again(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("r2_sessions", F.ROOT / "sandbox" / "sessions.py")
    sessions = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sessions)
    gone = tmp_path / "project" / "deep"
    data = {"cwd": str(gone), "name": "web"}
    with pytest.raises(ValueError, match="mkdir -p"):  # (no terminal: the lines as before)
        sessions.check_start_folder("web", data, terminal=False)
    with pytest.raises(ValueError, match="sandbox-ai resume"):
        sessions.check_start_folder("web", data, terminal=True, read=lambda q: "")  # (No first)
    assert not gone.exists()
    asked = []
    sessions.check_start_folder("web", data, terminal=True, read=lambda q: asked.append(q) or "y")
    assert gone.is_dir() and "[y/N]" in asked[0] and "not there any more" in asked[0]
    sessions.check_start_folder("web", data, terminal=True, read=lambda q: pytest.fail("asked"))  # (there: nothing)


# --- C26: the next step a command names is asked about and run on a terminal ------------------------------------------

def test_the_next_step_is_asked_once_and_run_on_a_terminal_only():
    fixes, ran = fixes_module(), []

    def run(command, terminal):
        ran.append(command)
        return 3, []
    words = ["sandbox-ai", "llm", "check", "box"]
    assert fixes.next_offered("check it", words, terminal=False, run_command=run) is None and ran == []
    assert fixes.next_offered("check it", words, terminal=True, read=lambda q: "n", run_command=run) is None
    asked = []
    assert fixes.next_offered("check it", words, terminal=True, read=lambda q: asked.append(q) or "",
                              run_command=run) == 3
    assert ran == [words] and "check it now (sandbox-ai llm check box)? [Y/n]" in asked[0]


# --- S29: bash 4 on a Mac with Homebrew is installed after one question -----------------------------------------------

def test_a_mac_without_bash_4_installs_it_with_brew_when_asked_and_goes_on():
    main, versions, offered = main_module(), {"/bin/bash": (3, 2)}, []

    def which(name):
        return {"bash": "/bin/bash", "brew": "/opt/homebrew/bin/brew"}.get(name)

    def offer(what, command):
        offered.append(command)
        versions["/opt/homebrew/bin/bash"] = (5, 2)  # (what brew installs)
        return 0
    import os
    real = os.access
    os.access = lambda path, mode: path in versions or real(path, mode)
    try:
        assert main.find_bash(which, versions.get, offer=offer) == "/opt/homebrew/bin/bash"
        assert offered == [["brew", "install", "bash"]]
        del versions["/opt/homebrew/bin/bash"]
        with pytest.raises(SystemExit, match="brew install bash"):  # (declined, or no terminal: the line stands)
            main.find_bash(which, versions.get, offer=lambda what, command: None)
    finally:
        os.access = real
