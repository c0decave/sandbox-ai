"""address_by_name: the setting (follow, the default since 0.2.84; verified; ask) through the real entry points - a start's option, your
defaults, a trusted project file, `sandbox-ai defaults`, doctor, the start's summary, completion - and what the run
shows of what passed by name: `sandbox-ai net show` (text and JSON) and the report's reason."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


launcher = load("agent_sandbox_address_by_name", "agent_sandbox.py")
net = load("net_address_by_name", "net.py")
completion = load("completion_address_by_name", "completion.py")
rt = launcher.RUNTIME


@pytest.fixture
def host(tmp_path, monkeypatch):
    home = tmp_path / "host-home"
    (home / ".config" / "sandbox-ai").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    for name in ("XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR"):
        (tmp_path / name).mkdir()
        monkeypatch.setenv(name, str(tmp_path / name))
    return home


def env_of(host):
    return {**os.environ, "HOME": str(host), "XDG_CONFIG_HOME": str(host / ".config")}


def dry_run(host, *options, cwd=None):
    """The real entry point's dry run (sandbox-ai AGENT ... -n): its plan."""
    work = cwd or host / "work"
    work.mkdir(exist_ok=True)
    return subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/main.py"), "claude", "--workspace", str(work),
                           *options, "-n"], env=env_of(host), cwd=str(work), capture_output=True, text=True,
                          timeout=120)


def test_the_values_are_the_same_everywhere():
    assert launcher.ADDRESS_BY_NAME == rt.ADDRESS_BY_NAME == ("follow", "verified", "ask")
    assert load("webui_address_by_name", "webui.py").ADDRESS_BY_NAME == launcher.ADDRESS_BY_NAME
    assert "address_by_name" in launcher.DEFAULTS_KEYS


def test_the_option_your_default_and_the_project_file_choose_it(host, tmp_path):
    plan = dry_run(host)
    assert plan.returncode == 0, plan.stderr
    assert json.loads(plan.stdout)["address_by_name"] == "follow"  # the default
    (host / ".config/sandbox-ai/defaults.json").write_text(json.dumps({"version": 1, "address_by_name": "ask"}))
    assert json.loads(dry_run(host).stdout)["address_by_name"] == "ask"  # your default
    assert json.loads(dry_run(host, "-ab", "verified").stdout)["address_by_name"] == "verified"  # the option wins
    assert json.loads(dry_run(host, "--no-proxy").stdout)["address_by_name"] is None  # nothing passes by name
    project = tmp_path / "project"
    project.mkdir()
    (project / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "claude",
                                                          "options": ["--address-by-name", "verified"]}))
    trusted = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/main.py"), "wizard", "trust",
                              str(project / ".sandbox-ai.json")], env=env_of(host), input="y\n", capture_output=True,
                             text=True, timeout=60)
    assert trusted.returncode == 0, trusted.stderr
    plan = dry_run(host, cwd=project)
    assert plan.returncode == 0, plan.stderr
    assert json.loads(plan.stdout)["address_by_name"] == "verified"  # a trusted project file's option wins
    (host / ".config/sandbox-ai/defaults.json").write_text(json.dumps({"version": 1, "address_by_name": "maybe"}))
    refused = dry_run(host)
    assert refused.returncode != 0 and "address_by_name is one of follow, verified, ask" in refused.stderr


@pytest.mark.parametrize("mode", ["high", "paranoid"])
def test_the_strict_modes_keep_it(host, mode):
    """A name released in a strict mode stays the human's (or the mode's own): by name opens nothing wider."""
    for value in ("follow", "verified", "ask"):
        plan = dry_run(host, "--mode", mode, "--address-by-name", value)
        assert plan.returncode == 0, plan.stderr
        assert json.loads(plan.stdout)["address_by_name"] == value


def test_defaults_set_checks_the_value(host):
    cli = [sys.executable, "-I", str(ROOT / "sandbox/main.py"), "defaults"]
    done = subprocess.run([*cli, "set", "address_by_name", "ask"], env=env_of(host), capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    shown = subprocess.run([*cli, "show", "--json"], env=env_of(host), capture_output=True, text=True)
    assert '"address_by_name"' in shown.stdout and '"verified"' in shown.stdout  # its value and its choices
    bad = subprocess.run([*cli, "set", "address_by_name", "always"], env=env_of(host), capture_output=True, text=True)
    assert bad.returncode != 0 and "address_by_name is one of follow, verified, ask" in bad.stderr
    assert subprocess.run([*cli, "unset", "address_by_name"], env=env_of(host), capture_output=True).returncode == 0


def test_the_summary_and_doctor_say_it(host, tmp_path):
    a = launcher.parse_args(["claude", "--workspace", str(tmp_path), "--address-by-name", "ask"])
    a.run_id, a.start_name = "claude-1", "n"
    assert "address by name ask" in launcher.start_summary(a)
    a = launcher.parse_args(["claude", "--workspace", str(tmp_path), "--no-proxy"])
    a.run_id, a.start_name = "claude-1", "n"
    assert "address by name" not in launcher.start_summary(a)
    doctor = load("doctor_address_by_name", "doctor.py")
    level, title, text, _ = doctor.check_address_by_name(tmp_path)
    assert (level, title) == ("ok", "Address by name") and text.startswith("follow (the default)")
    (host / ".config/sandbox-ai/defaults.json").write_text(json.dumps({"version": 1, "address_by_name": "ask"}))
    level, _, text, fix = doctor.check_address_by_name(tmp_path)
    assert text.startswith("ask (defaults address_by_name)") and "defaults set address_by_name follow" in fix


def test_completion_offers_the_values_and_the_name_answer():
    assert {"follow", "verified", "ask"} <= set(completion.complete(["claude", "--address-by-name", ""]))
    assert "--address-by-name" in completion.complete(["claude", "--address-by"])
    assert "--name" in completion.complete(["approvals", "allow", "1-2-3", "--na"])


def test_net_show_lists_what_passed_by_name_apart(capsys):
    result = {"https": [], "tcp": [], "nets": [], "dns": [], "host_ports": [],
              "by_name": [{"address": "93.184.216.34", "port": 443, "names": ["cdn.example.com"]}]}
    net.show(result, run="claude-1", started=[])
    text = capsys.readouterr().out
    assert "Passed by name (not released by you)" in text and "93.184.216.34" in text and "cdn.example.com" in text
    before_allowed = text.index("Passed by name") < text.index("allowed during this run")
    assert before_allowed and "nothing beyond its start options" in text  # (nothing of it counts as yours)
    net.show(result, run="claude-1", as_json=True)
    assert json.loads(capsys.readouterr().out)["by_name"] == [{"address": "93.184.216.34", "port": 443,
                                                                "names": ["cdn.example.com"]}]
    net.show({**result, "by_name": []}, run="claude-1", started=[])
    assert "Passed by name" not in capsys.readouterr().out


def test_the_report_says_why_a_connection_passed_by_name():
    report = load("report_address_by_name", "report.py")
    cls = next(value for value in vars(report).values() if isinstance(value, type) and hasattr(value, "allowed_reason"))
    said = cls.allowed_reason(object.__new__(cls), {"event": "http", "by_name": {
        "name": "cdn.example.com", "proof": "certificate", "released": "pinned"}}, {}, "cdn.example.com")
    assert said == "passed by name: cdn.example.com is released for the run; this address proven by its certificate"
    said = cls.allowed_reason(object.__new__(cls), {"event": "tls-passthrough", "by_name": {
        "name": "cdn.example.com", "proof": "resolver", "answered": "run"}}, {}, "cdn.example.com")
    assert said == "passed by name: you allowed the name cdn.example.com (run); proven by the host's resolver"
