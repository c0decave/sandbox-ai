"""Review 0.2.92, area hosts, round 3 (docs/reviews/092/hosts-r3.md): what was found and fixed."""
import json
import os
from pathlib import Path
import plistlib
import pty
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


# F1: a --json command run on a host (`hosts run nas -- why web --json`, `why nas:web --json`, `hosts run nas
# --send-file F -- ... --json`) that failed printed the host's answer and then a second one of this machine's, with an
# empty error ({"ok": false, "error": "", "status": 1}): the host's output went straight to this terminal, so the
# shared answer (main.json_failure) never saw it - two documents, no reader parses them (live on a Mac). And with
# standard input a terminal (a script's `... --json > out.json`, `| jq` typed on a terminal) ssh got -tt: the host's
# standard error, coloured, came in the same stream as its answer.

def fake_host(tmp_path, answer=True):
    """A stand-in ssh for host nas whose sandbox-ai fails a --json command as 0.2.92 does (ANSWER: its shared answer
    on standard output, the error on standard error, exit 1) - or as an older one (only standard error)."""
    home = tmp_path / "home"
    (home / ".config/sandbox-ai").mkdir(parents=True)
    (home / ".config/sandbox-ai/hosts.json").write_text(json.dumps({"version": 1, "hosts": {"nas": {"ssh": "u@host"}}}))
    bin_dir, log = tmp_path / "bin", tmp_path / "ssh.log"
    bin_dir.mkdir()
    said = '{"ok": false, "error": "nothing named web runs or is kept", "status": 1}'
    (bin_dir / "ssh").write_text(
        f"#!{sys.executable}\nimport sys\nopen({str(log)!r}, 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
        "if '-O' in sys.argv: sys.exit(1)\n"
        + (f"print({said!r})\n" if answer else "")
        + "bold, plain = ('\\x1b[1m', '\\x1b[0m') if '-tt' in sys.argv else ('', '')  # (a terminal there: colour)\n"
        "print(bold + 'sandbox-ai why:' + plain + ' nothing named web runs or is kept', file=sys.stderr)\n"
        "sys.exit(1)\n")
    (bin_dir / "ssh").chmod(0o755)
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SANDBOX_AI", "XDG_", "CODEX"))}
    env.update(HOME=str(home), PATH=f"{bin_dir}:{env.get('PATH', '/usr/bin:/bin')}", SANDBOX_AI_UPDATE_MODE="off",
               SANDBOX_AI_NO_AUTO_BUILD="1", SANDBOX_AI_SSH_MULTIPLEX="0")
    return env, log


def on_a_terminal(argv, env):
    """ARGV run with standard input a terminal and standard output a pipe (a script's redirect typed on a terminal)."""
    master, slave = pty.openpty()
    try:
        return subprocess.run(argv, env=env, stdin=slave, capture_output=True, text=True, timeout=120)
    finally:
        os.close(slave)
        os.close(master)


@pytest.mark.parametrize("argv", [["why", "nas:web", "--json"], ["hosts", "run", "nas", "--", "why", "web", "--json"]])
def test_e2e_a_failing_json_command_of_a_host_answers_one_document(tmp_path, argv):
    env, log = fake_host(tmp_path)
    done = on_a_terminal([str(ROOT / "sandbox-ai"), *argv], env)
    assert done.returncode == 1, (done.stdout, done.stderr)
    assert json.loads(done.stdout) == {"ok": False, "error": "nothing named web runs or is kept", "status": 1}, \
        done.stdout
    sent = [line for line in log.read_text().splitlines() if "why" in line]
    assert sent and all(" -tt " not in f" {line} " for line in sent), sent  # (no terminal there: stderr stays apart)
    assert "nothing named web" in done.stderr


def test_e2e_an_older_hosts_failing_json_command_gets_this_machines_answer_with_its_error(tmp_path):
    env, _ = fake_host(tmp_path, answer=False)
    done = subprocess.run([str(ROOT / "sandbox-ai"), "hosts", "run", "nas", "--", "why", "web", "--json"], env=env,
                          capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    assert done.returncode == 1
    assert json.loads(done.stdout) == {"ok": False, "error": "nothing named web runs or is kept", "status": 1}


def test_e2e_a_sent_files_failing_json_command_answers_one_document(tmp_path):
    env, _ = fake_host(tmp_path)
    sent = tmp_path / "board.json"
    sent.write_text("{}")
    done = subprocess.run([str(ROOT / "sandbox-ai"), "hosts", "run", "nas", "--send-file", str(sent), "--", "board",
                           "import", str(sent), "--json"], env=env, capture_output=True, text=True, timeout=120,
                          stdin=subprocess.DEVNULL)
    assert done.returncode == 1
    assert json.loads(done.stdout)["error"] == "nothing named web runs or is kept", done.stdout


def test_a_start_on_a_host_keeps_its_terminal(tmp_path):
    """No --json: a start (or anything else) typed on a terminal still gets one there (-tt)."""
    env, log = fake_host(tmp_path)
    on_a_terminal([str(ROOT / "sandbox-ai"), "hosts", "run", "nas", "--", "attach", "web"], env)
    assert any(" -tt " in f" {line} " and "attach" in line for line in log.read_text().splitlines())


# F2: the update timer (a systemd user unit, a LaunchAgent on macOS) ran `update --scheduled` with PATH only: with
# XDG_CONFIG_HOME/XDG_STATE_HOME/XDG_DATA_HOME set, `update mode auto` wrote its mode into that defaults.json, while
# the timer's run read ~/.config/sandbox-ai's (mode notify: never updated; its log written into the other state folder
# meanwhile). launchd hands a job no shell variable (live on a Mac); systemd only what its manager has.

def schedule_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("schedule_for_hosts_r3", ROOT / "sandbox" / "schedule.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_update_timer_runs_with_the_xdg_folders_it_was_made_with(tmp_path, monkeypatch):
    schedule = schedule_module()
    for key in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(key, str(tmp_path / key.lower()))
    timer = {**schedule.schedule_timer(), "command": ["python3", "main.py", "update", "--scheduled"],
             "log": str(tmp_path / "update.log")}
    plist = plistlib.loads(schedule.launchd_plist(timer=timer, path="/usr/bin:/bin"))
    assert plist["EnvironmentVariables"] == {"PATH": "/usr/bin:/bin",
                                             **{key: str(tmp_path / key.lower()) for key in
                                                ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME",
                                                 "XDG_CACHE_HOME")}}
    service = schedule.systemd_units(timer=timer, path="/usr/bin:/bin")[f"{timer['name']}.service"]
    assert f'Environment="XDG_CONFIG_HOME={tmp_path / "xdg_config_home"}"' in service


def test_the_update_timer_names_no_xdg_folder_not_set_or_relative(monkeypatch):
    schedule = schedule_module()
    for key in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("XDG_CACHE_HOME", "relative/cache")  # (the XDG spec: a relative path is ignored)
    timer = {**schedule.schedule_timer(), "command": ["python3", "main.py"], "log": "/x/update.log"}
    assert plistlib.loads(schedule.launchd_plist(timer=timer, path="/usr/bin"))["EnvironmentVariables"] == \
        {"PATH": "/usr/bin"}
    assert "XDG_" not in schedule.systemd_units(timer=timer, path="/usr/bin")[f"{timer['name']}.service"]
