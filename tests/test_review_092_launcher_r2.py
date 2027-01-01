"""Review 0.2.92, area launcher, round 2: the findings fixed (docs/reviews/092/launcher-r2.md)."""
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_runtime_review_092_launcher_r2", "sandbox/runtime.py")


# G1 (medium, live on the Mac): --tmp-size SIZE (default: half the memory limit) gave /tmp and /var/tmp of the
# container that size, but Firejail mounts a /var/tmp of its own over it (no size: half the VM's memory) - the agent
# and its shells saw `df /var/tmp` 3.9G with --tmp-size 1g --memory 2g, and files there ran into the memory limit (the
# OOM killer) instead of a full /var/tmp. --keep-var-tmp leaves the container's sized one, --writable-var keeps it
# writable (Firejail remounts /var read-only otherwise; the rest of /var is the read-only image's either way).

def firejail_with(monkeypatch, text):
    monkeypatch.setattr(rt.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, text, ""))
    return rt.firejail_command({})


def test_firejail_keeps_the_sized_var_tmp_of_the_container(monkeypatch):
    command = firejail_with(monkeypatch, "  --keep-var-tmp - /var/tmp directory is untouched.\n"
                                         "  --writable-var - /var directory is writable.\n  --shell=none\n")
    assert "--keep-var-tmp" in command and "--writable-var" in command  # (else Firejail makes it read-only)
    assert command.index("--keep-var-tmp") < command.index("--internal-guard")


def test_an_older_firejail_without_the_option_starts_as_before(monkeypatch):
    assert "--keep-var-tmp" not in firejail_with(monkeypatch, "  --shell=none\n")


# G2 (low, r1's K5 said): `resume NAME --auth-file NEW` (or --copy NEW:DEST, --import-codex-auth NEW) of a kept HOME
# that has the file already keeps the HOME's (prepare_home, r1 F4) - the resume said only "set: --auth-file NEW, kept
# for its later starts", and the agent went on with the old login. Now one line says so, with what replaces it.

def resume_env(tmp_path, monkeypatch, agent="codex", options=()):
    state = tmp_path / "state"
    for key, value in (("XDG_STATE_HOME", state), ("XDG_CONFIG_HOME", tmp_path / "config"),
                       ("XDG_RUNTIME_DIR", tmp_path / "run"), ("HOME", tmp_path / "home")):
        Path(value).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(key, str(value))
    (tmp_path / "project").mkdir()
    directory = state / "sandbox-ai" / "sessions" / "web"
    (directory / "home").mkdir(parents=True)
    (directory / "session.json").write_text(json.dumps({"agent": agent, "options": list(options), "name": "web",
                                                        "workspace": str(tmp_path / "project"),
                                                        "cwd": str(tmp_path / "project")}))
    sessions = load("sandbox_sessions_review_092_launcher_r2", "sandbox/sessions.py")
    for name, value in (("status", lambda *a: "stopped"), ("keeps_home", lambda data: True),
                        ("check_keep_policy", lambda shown: None), ("check_start_folder", lambda *a: None),
                        ("check_start", lambda *a, **k: None), ("check_servers", lambda *a, **k: None),
                        ("review_home", lambda *a: None), ("fix_first", lambda *a: None),
                        ("effective", lambda data: (None, {})), ("restart_args", lambda *a: [])):
        monkeypatch.setattr(sessions, name, value)
    monkeypatch.setattr(sessions, "launch", lambda *a, **k: 0)
    return sessions, directory / "home"


def test_a_resume_with_a_new_auth_file_says_the_homes_login_stays(tmp_path, monkeypatch, capsys):
    sessions, home = resume_env(tmp_path, monkeypatch)
    (home / ".codex").mkdir()
    (home / ".codex/auth.json").write_text("{}")
    new = tmp_path / "new-auth.json"
    new.write_text("{}")
    sessions.resume_locked("web", options=["--auth-file", str(new)])
    said = capsys.readouterr().err
    assert f"--auth-file {new}: its kept HOME has ~/.codex/auth.json already, which stays" in said
    assert "sandbox-ai login give web" in said


def test_a_resume_with_a_new_copy_says_the_homes_file_stays(tmp_path, monkeypatch, capsys):
    sessions, home = resume_env(tmp_path, monkeypatch)
    (home / ".npmrc").write_text("registry=old\n")
    new = tmp_path / "npmrc"
    new.write_text("registry=new\n")
    sessions.resume_locked("web", options=[f"--copy={new}:.npmrc"])
    said = capsys.readouterr().err
    assert f"--copy {new}:.npmrc: its kept HOME has ~/.npmrc already, which stays" in said
    assert "sandbox-ai shell web" in said


def test_a_resume_whose_home_lacks_the_file_says_nothing_more(tmp_path, monkeypatch, capsys):
    sessions, _ = resume_env(tmp_path, monkeypatch)
    new = tmp_path / "npmrc"
    new.write_text("registry=new\n")
    sessions.resume_locked("web", options=["--copy", f"{new}:.npmrc", "--memory", "2g"])
    assert "already, which stays" not in capsys.readouterr().err  # (it is copied in: nothing to say)


# G3 (low, hand-over of web r2): `sandbox-ai mcp start --vpn P REMOTE` of a server reached at its endpoint (a remote
# server: no container of it runs here) said "runs under Bubblewrap only, where no VPN can be put in front of it ...
# Add its Podman form" - a form it has none of. Now as `mcp set --vpn` says it since mcp r1: the VPN does not apply.

REMOTE = {"remote": {"url": "https://mcp.example.org/mcp", "transport": "http", "login": "none"},
          "endpoint": "https://mcp.example.org/mcp", "network": "none",
          "description": "remote MCP server at https://mcp.example.org/mcp"}


def test_a_vpn_for_a_server_reached_at_its_endpoint_does_not_apply(tmp_path, monkeypatch):
    import test_mcp as tm
    m = tm.m
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    config = m.config_file()
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps({"open1": REMOTE}))
    monkeypatch.setattr(m.launcher(), "load_vpn_module", lambda: (_ for _ in ()).throw(AssertionError("no VPN")))
    with __import__("pytest").raises(ValueError) as refused:
        m.ensure_running("open1", tm.s.parse_args(["codex"]), "wg1")
    said = str(refused.value)
    assert "MCP server open1 is reached at its endpoint (https://mcp.example.org/mcp): it runs no container here" \
        in said and "--vpn does not apply" in said
    assert "Bubblewrap" not in said and "Podman form" not in said


# G4 (medium, r1 F4's other side): two --copy to one destination (a preset's or the project file's and yours, or a
# session's saved one and the one its resume added) - the first was copied in, the later one skipped without a word
# as "the HOME has it" (before r1 F4: refused "Refusing to overwrite existing sandbox file"). As for --mount (r1 F2):
# the later one wins, the replaced one is never read; the dry run's "copies" names the one copied.

def test_the_later_copy_of_one_destination_wins(tmp_path, monkeypatch, capsys):
    import test_mcp as tm
    s = tm.s
    monkeypatch.setenv("HOME", str(tmp_path / "hosthome"))
    (tmp_path / "hosthome").mkdir()
    first, later = tmp_path / "first", tmp_path / "later"
    first.write_text("registry=first\n")
    later.write_text("registry=later\n")
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    argv = ["codex", "--no-auth", "--copy", f"{first}:.npmrc", "--copy", f"{later}:./.npmrc", "--state-dir", str(home)]
    s.main([*argv, "--dry-run"])
    assert json.loads(capsys.readouterr().out)["copies"] == [f"{later}:./.npmrc"]
    a = s.parse_args(argv)
    s.validate(a)
    assert s.prepare_home(a, home) == [(later, "./.npmrc")]
    assert (home / ".npmrc").read_text() == "registry=later\n"
