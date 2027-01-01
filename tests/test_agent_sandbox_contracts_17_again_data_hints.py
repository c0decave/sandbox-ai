"""Happy/sad/edge contracts of the launcher functions 0.2.86/0.2.87 added without one: the names and words a resume
releases again, the domains kept from a question, your data folders' private places and Podman's hints."""
import json
import subprocess
import os  # noqa: F401
from pathlib import Path

from test_agent_sandbox_contracts import (  # noqa: F401
    ROOT, isolated_host, one_claude_account, s, scenario,
)


def test_again_approved(scenario, monkeypatch):
    a = s.parse_args(["claude", "--allow-host", "cdn.example.net", "--allow-host", "mine.example.org"])
    if scenario == "happy":  # an approval's name the resume released again: resolved as a remembered approval
        monkeypatch.setenv(s.AGAIN_APPROVED_ENV, json.dumps(["cdn.example.net"]))
        assert s.again_approved(a) == ["cdn.example.net"]
        assert "cdn.example.net" in a.remembered_hosts and "mine.example.org" not in a.remembered_hosts
        assert s.AGAIN_APPROVED_ENV not in os.environ, "read once"
    elif scenario == "sad":  # damaged JSON, a name the start does not allow, no variable: nothing narrowed
        monkeypatch.setenv(s.AGAIN_APPROVED_ENV, "{not json")
        assert s.again_approved(a) == []
        monkeypatch.setenv(s.AGAIN_APPROVED_ENV, json.dumps(["other.example"]))
        assert s.again_approved(a) == [] and not getattr(a, "remembered_hosts", None)
        assert s.again_approved(a) == []
        monkeypatch.setenv(s.AGAIN_APPROVED_ENV, "[" * 100000 + "]" * 100000)  # deeper than Python reads
        assert s.again_approved(a) == []
    else:  # not a list, or entries that are no names: ignored; earlier remembered names are kept
        monkeypatch.setenv(s.AGAIN_APPROVED_ENV, json.dumps({"cdn.example.net": 1}))
        assert s.again_approved(a) == []
        a.remembered_hosts = ["mine.example.org"]
        monkeypatch.setenv(s.AGAIN_APPROVED_ENV, json.dumps([1, None, "cdn.example.net", "cdn.example.net"]))
        assert s.again_approved(a) == ["cdn.example.net", "cdn.example.net"]
        assert a.remembered_hosts == ["mine.example.org", "cdn.example.net"]


def test_again_released(scenario, monkeypatch):
    a = s.parse_args(["claude"])
    if scenario == "happy":
        monkeypatch.setenv(s.AGAIN_WORDS_ENV, json.dumps(["--allow-tcp", "93.184.216.34:8443"]))
        assert s.again_released(a) == ["--allow-tcp", "93.184.216.34:8443"] == a.again_tokens
        assert s.AGAIN_WORDS_ENV not in os.environ, "read once"
    elif scenario == "sad":  # damaged JSON or no variable: no words, but the attribute is there
        monkeypatch.setenv(s.AGAIN_WORDS_ENV, "[")
        assert s.again_released(a) == [] == a.again_tokens
        assert s.again_released(a) == []
        monkeypatch.setenv(s.AGAIN_WORDS_ENV, "[" * 100000 + "]" * 100000)  # deeper than Python reads
        assert s.again_released(a) == [] == a.again_tokens
    else:  # a JSON object, or entries that are no strings: dropped
        monkeypatch.setenv(s.AGAIN_WORDS_ENV, json.dumps({"a": 1}))
        assert s.again_released(a) == []
        monkeypatch.setenv(s.AGAIN_WORDS_ENV, json.dumps(["--allow-host", 3, None, "x.example"]))
        assert s.again_released(a) == ["--allow-host", "x.example"]


def test_kept_domain_apexes(scenario, tmp_path):
    workspace = tmp_path / "project"
    workspace.mkdir()
    approvals = s.load_approvals_module()
    a = s.parse_args(["claude", "--allow-domain", "attacker.example", "--workspace", str(workspace)])
    if scenario == "happy":  # kept "always" from a question: an approval's name, not the human's
        approvals.remember_domain(workspace, "attacker.example")
        a.start_tokens = []
        assert s.kept_domain_apexes(a) == ["attacker.example"] and "attacker.example" in a.remembered_hosts
    elif scenario == "sad":  # nothing kept, or offline: nothing
        a.start_tokens = []
        assert s.kept_domain_apexes(a) == []
        approvals.remember_domain(workspace, "attacker.example")
        a.offline = True
        assert s.kept_domain_apexes(a) == []
    else:  # typed at this start by the human, or kept but not allowed by this start: left as it is
        approvals.remember_domain(workspace, "attacker.example")
        approvals.remember_domain(workspace, "gone.example")
        a.start_tokens = ["--allow-domain", "attacker.example"]
        assert s.kept_domain_apexes(a) == []
        b = s.parse_args(["claude", "--workspace", str(workspace)])
        b.start_tokens = []
        assert s.kept_domain_apexes(b) == [] and not getattr(b, "remembered_hosts", None)


def test_data_locations(scenario, monkeypatch, tmp_path):
    home = Path.home()
    if scenario == "happy":  # the defaults below HOME
        assert s.data_locations() == [(home / ".local/share").resolve(), (home / ".local/state").resolve()]
    elif scenario == "sad":  # an empty variable is no setting: the default
        monkeypatch.setenv("XDG_DATA_HOME", "")
        assert s.data_locations()[0] == (home / ".local/share").resolve()
    else:  # set elsewhere, through a link: resolved
        real = tmp_path / "real-data"
        real.mkdir()
        (tmp_path / "link").symlink_to(real)
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "link"))
        monkeypatch.setenv("XDG_STATE_HOME", "~/state")
        assert s.data_locations() == [real.resolve(), (home / "state").resolve()]


def test_sensitive_data(scenario):
    base = Path("/home/u/.local/share")
    if scenario == "happy":  # in or below a private place of the data folder
        assert s.sensitive_data(base / "keyrings", base) and s.sensitive_data(base / "gnupg" / "x", base)
    elif scenario == "sad":  # a program's own data folder is not private as such
        assert not s.sensitive_data(base / "myserver", base)
    else:  # the data folder itself holds them; case does not hide one
        assert not s.sensitive_data(base, base)
        assert s.sensitive_data(base / s.SENSITIVE_DATA[0].upper(), base) == (
            s.folded(Path(s.SENSITIVE_DATA[0].upper())).name == s.folded(Path(s.SENSITIVE_DATA[0])).name)


def test_private_risk(scenario):
    home = Path.home().resolve()
    if scenario == "happy":
        assert "keys" in s.private_risk(home / ".ssh")
        assert "PATH" in s.private_risk(home / ".local" / "bin")
        assert "Firefox" in s.private_risk(home / ".mozilla")
    elif scenario == "sad":  # a place with no risk of its own: the general one
        assert s.private_risk(home / ".config").startswith("your programs' settings")
    else:  # any folder on the PATH; the copies sandbox-ai runs from
        assert "PATH" in s.private_risk(Path("/opt/tools"), on_path=True)
        assert "sandbox-ai runs from" in s.private_risk(home / ".cache" / "sandbox-ai")
        assert "login items" in s.private_risk(home / "Library" / "LaunchAgents")


def test_podman_hint(scenario):
    a = s.parse_args(["claude"])
    if scenario == "happy":  # a missing image names the build of the image Podman named
        hint = s.podman_hint(a, "Error: localhost/x-sandbox:latest: image not known")
        assert hint == "the image is not built on this host: " + s.image_fix(a, "claude", "localhost/x-sandbox:latest")
    elif scenario == "sad":  # a message no hint knows
        assert s.podman_hint(a, "Error: something else entirely") is None
    else:  # no image named (Podman's "Error:" is no image): the start's own; another hint reads as typed
        assert s.podman_hint(a, "Error: image not known") == "the image is not built on this host: " + s.image_fix(
            a, "claude", "localhost/claude-sandbox:latest")
        hint = s.podman_hint(a, "no space left on device")
        assert hint and "{agent}" not in hint


def test_podman_fixes(scenario):
    """Podman's own failure before the sandbox started names a cause a command lifts: that command is a fix of the
    start's plan (root's shown, the others run when chosen), not only a hint to read."""
    a = s.parse_args(["claude"])
    if scenario == "happy":
        (migrate,) = s.podman_fixes(a, "Error: cannot re-exec process to join the existing user namespace")
        assert migrate["commands"] == [["podman", "system", "migrate"]] and migrate["verdict"] == "offered"
        (linger,) = s.podman_fixes(a, "Error: XDG_RUNTIME_DIR is not set")
        assert linger["commands"] == [["loginctl", "enable-linger"]] and linger["kind"] == "host"
        (doctor,) = s.podman_fixes(a, "cannot find UID/GID for user u: no subuid ranges found for user")
        assert doctor["commands"] == [["sandbox-ai", "doctor"]] and doctor["terminal"]
    elif scenario == "sad":  # root's: shown, never run unasked
        (tun,) = s.podman_fixes(a, "pasta: open /dev/net/tun: No such file or directory")
        assert tun["commands"] == [["sudo", "modprobe", "tun"]] and tun["verdict"] == "manual"
        (pasta,) = s.podman_fixes(a, 'Error: could not find pasta: exec: "pasta": executable file not found')
        assert pasta["kind"] == "tool" and pasta["name"] == "pasta" and pasta["verdict"] == "manual"
    else:  # a full disk: the storage check on a terminal (what can be freed, freed where chosen - user report
        # 2027-01-01: no room even to remove images); none known: the doctor's (r9 slice 1: not a line to copy);
        # an image Podman does not have: its build
        (room,) = s.podman_fixes(a, "no space left on device")
        assert room["commands"] == [["sandbox-ai", "gc", "--check"]] and room["terminal"]
        (doctor,) = s.podman_fixes(a, "Error: something else entirely")
        assert doctor["commands"] == [["sandbox-ai", "doctor"]] and doctor["missing"] == \
            "Podman failed before the sandbox started"
        (build,) = s.podman_fixes(a, "Error: localhost/claude-sandbox:latest: image not known")
        assert build["commands"] == [["sandbox-ai", "build", "claude"]] and build["id"] == "image:claude"


def test_podman_refusal(scenario):
    a = s.parse_args(["claude"])

    def refused(stderr, status=125):
        return s.podman_refusal(a, subprocess.CalledProcessError(status, ["podman"], output="", stderr=stderr))
    if scenario == "happy":
        error = refused("WARN[0000] x\nError: cannot re-exec process to join the existing user namespace")
        assert str(error) == s.podman_failure(a, subprocess.CalledProcessError(
            125, ["podman"], output="", stderr="Error: cannot re-exec process to join the existing user namespace"))
        assert [item["id"] for item in error.fixes] == ["host:podman-migrate"]
    elif scenario == "sad":  # a cause nobody has seen: the doctor, offered (r9 slice 1)
        error = refused("Error: something nobody has seen")
        assert [item["id"] for item in error.fixes] == ["host:doctor"] and str(error).endswith("sandbox-ai doctor")
    else:  # Podman said nothing: the doctor too
        assert [item["id"] for item in refused("", status=1).fixes] == ["host:doctor"]


def test_machine_fix(scenario):
    a = s.parse_args(["claude"])
    if scenario == "happy":  # a Mac whose Podman machine stopped (after a reboot): started, no root, the start goes on
        fix = s.machine_fix(a, platform="darwin", machine={"Name": "podman-machine-default", "State": "stopped"})
        assert fix["commands"] == [["podman", "machine", "start", "podman-machine-default"]]
        assert fix["kind"] == "engine" and fix["verdict"] == "offered" and "stopped" in fix["missing"]
    elif scenario == "sad":  # Linux, a machine that runs, none at all: no such fix
        assert s.machine_fix(a, platform="linux", machine={"Name": "m", "State": "stopped"}) is None
        assert s.machine_fix(a, platform="darwin", machine={"Name": "m", "State": "running"}) is None
        assert s.machine_fix(a, platform="darwin", machine={}) is None
    else:  # a name that is no plain word is never put into a command; another Podman service builds nothing here
        assert s.machine_fix(a, platform="darwin", machine={"Name": "x; rm -rf ~", "State": "stopped"}) is None
        b = s.parse_args(["claude", "--podman-url", "unix:///run/other.sock"])
        assert s.machine_fix(b, platform="darwin", machine={"Name": "m", "State": "stopped"}) is None
