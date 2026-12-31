"""sandbox-ai defaults (sandbox/defaults_cmd.py): defaults.json without editing it; each value checked by the
launcher itself before the file is replaced, the other keys kept, a broken file never overwritten. The web
interface and the app set other hosts' defaults (the agents' telemetry among them) through it."""
import importlib.util
import json
import os
import re
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("defaults_for_tests", ROOT / "sandbox" / "defaults_cmd.py")
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path / "config/sandbox-ai/defaults.json"


def run(*args):
    lines = []
    return d.cli(list(args), out=lines.append), lines


def test_show_set_unset(config):
    status, lines = run("show", "--json")
    shown = json.loads(lines[0])
    assert status == 0 and shown["values"] == {} and "telemetry" in shown["keys"]
    assert shown["telemetry_levels"] == ["off", "strict"] and "paranoid" in shown["modes"]
    assert shown["canary_default"] == ["credentials", "home"]
    assert run("set", "telemetry", "strict")[0] == 0
    assert run("set", "mode", "high")[0] == 0
    assert run("set", "canaries", '["credentials"]')[0] == 0
    assert run("set", "keep_days", "90")[0] == 0
    assert json.loads(config.read_text()) == {"version": 1, "telemetry": "strict", "mode": "high",
                                              "canaries": ["credentials"], "keep_days": 90}
    assert oct(config.stat().st_mode & 0o777) == "0o600"
    assert run("unset", "mode")[0] == 0 and "mode" not in json.loads(config.read_text())
    assert run("unset", "mode")[1] == ["mode was not set"]
    assert not list(config.parent.glob(".defaults.json.*")), "no checking copy left behind"


@pytest.mark.parametrize("key, value, why", [
    ("telemetry", "maybe", "telemetry is one of"), ("mode", "extreme", "security mode"),
    ("canaries", '["passwords"]', "categories"), ("keep_days", "-1", "keep_days"), ("nothing", "1", "no key"),
    ("subnet", "8.8.8.0/24", "subnet"), ("hide_secrets", '"yes"', "hide_secrets is true or false"),
])
def test_what_the_launcher_refuses_is_never_written(config, key, value, why):
    assert run("set", "telemetry", "strict")[0] == 0
    before = config.read_text()
    with pytest.raises(ValueError, match=why) as refused:
        d.cli(["set", key, value])
    assert config.read_text() == before
    assert ".check" not in str(refused.value)  # review 5 (correctness L5): never the name of the checking copy


def test_hide_secrets_is_a_default(config):
    """Settings > Hide logins and keys in file views: hide_secrets true leaves them out of sandbox-ai session files
    and memory (the app's and the web interface's file views); without it they are listed and marked."""
    assert run("set", "hide_secrets", "true")[0] == 0
    assert json.loads(config.read_text())["hide_secrets"] is True
    assert "hide_secrets" in json.loads(run("show", "--json")[1][0])["keys"]
    assert run("unset", "hide_secrets")[0] == 0 and "hide_secrets" not in json.loads(config.read_text())


def test_a_broken_file_is_left_alone(config):
    config.parent.mkdir(parents=True)
    config.write_text("{broken")
    with pytest.raises(ValueError, match="fix or remove it first"):
        d.cli(["set", "telemetry", "off"])
    assert config.read_text() == "{broken"


def test_the_command_line(config):
    env = {**os.environ, "SANDBOX_AI_NO_DEPRECATION": "1"}
    main = ROOT / "sandbox" / "main.py"
    done = subprocess.run([sys.executable, "-I", str(main), "defaults", "set", "telemetry", "strict"],
                          capture_output=True, text=True, env=env, timeout=120)
    assert done.returncode == 0, done.stderr
    done = subprocess.run([sys.executable, "-I", str(main), "defaults", "set", "telemetry", "on"], capture_output=True,
                          text=True, env=env, timeout=120)
    assert done.returncode == 2 and "telemetry is always off" in done.stderr, "on is gone: never written"
    done = subprocess.run([sys.executable, "-I", str(main), "defaults", "set", "telemetry", "loud"],
                          capture_output=True, text=True, env=env, timeout=120)
    assert done.returncode == 2 and "telemetry is one of" in done.stderr
    done = subprocess.run([sys.executable, "-I", str(main), "defaults"], capture_output=True, text=True, env=env,
                          timeout=120)
    assert re.search(r"^  telemetry +yours +strict", done.stdout, re.M), done.stdout



def test_two_changes_at_once_keep_both(config, monkeypatch):
    """Review round 2: `defaults set` read the file, checked the value (a launcher run: seconds) and wrote back what
    it had read - a second `set` meanwhile (the app, the web interface, the CLI) was lost (a security mode set, then
    dropped by the other's write). Both changes now hold the file's lock from reading to writing."""
    import threading
    assert run("set", "telemetry", "strict")[0] == 0
    original, inside = d.check, threading.Event()

    def slow_check(document, path):
        inside.set()
        threading.Event().wait(0.5)  # the other command reads meanwhile
        return original(document, path)

    monkeypatch.setattr(d, "check", slow_check)
    first = threading.Thread(target=run, args=("set", "mode", "high"))
    first.start()
    assert inside.wait(30)
    monkeypatch.setattr(d, "check", original)
    assert run("set", "keep_days", "90")[0] == 0
    first.join(60)
    assert json.loads(config.read_text()) == {"version": 1, "telemetry": "strict", "mode": "high", "keep_days": 90}


def test_an_old_on_in_the_file_is_ignored_and_never_written(config, capsys):
    """Telemetry is always off (0.1.95): `set telemetry on` is refused; a file that still says on is read (and its
    other keys changed) as if it did not."""
    with pytest.raises(ValueError, match="telemetry is always off"):
        d.cli(["set", "telemetry", "on"])
    assert not config.exists()
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps({"version": 1, "telemetry": "on"}))
    assert run("set", "mode", "high")[0] == 0
    assert json.loads(config.read_text())["mode"] == "high"
    assert run("unset", "telemetry")[0] == 0 and "telemetry" not in json.loads(config.read_text())


def test_the_update_keys_are_shown_but_set_by_update_mode(config):
    """update_mode, update_window and update_source belong to `sandbox-ai update mode`, which makes or removes the
    update timer with them: `defaults set` names it; a file with a wrong value is refused by the launcher's check."""
    import pytest as _pytest
    with _pytest.raises(ValueError, match="set by sandbox-ai update mode"):
        run("set", "update_mode", "auto")
    with _pytest.raises(ValueError, match="set by sandbox-ai update mode"):
        run("unset", "update_window")
    assert "update_mode" in json.loads(run("show", "--json")[1][0])["keys"]
    document, path = d.read()
    with _pytest.raises(ValueError, match="update_mode is one of off, notify, download, auto"):
        d.check({**document, "update_mode": "sometimes"}, path)


# `sandbox-ai defaults` without a file showed "-" for every key (the user, 2026-12-21: "wieso zeigt die liste überall
# - ?"): what was not set said nothing of what holds. Each key now shows sandbox-ai's own value, marked as the default.

def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_key_has_sandbox_ais_own_value():
    assert set(d.keys()) <= set(d.BUILTIN), sorted(set(d.keys()) - set(d.BUILTIN))
    assert set(d.BUILTIN) <= set(d.keys()), "no default for a key that is none"


def test_without_a_file_each_key_says_what_holds(config):
    status, lines = run()
    assert status == 0 and lines[0].endswith("(none yet)")
    assert lines[1].split() == ["KEY", "FROM", "VALUE"], "a table: one row a key (cli tables 2026-12-30)"
    rows = {line.split()[0]: line for line in lines[2:] if not line.startswith("    ")}
    assert set(rows) == set(d.keys())
    for key, line in rows.items():
        assert not line.rstrip().endswith(" -"), line
        assert line.split()[1] == "default", line
    assert rows["desktop_notifications"].split()[2:] == ["all"] and rows["mode"].split()[2:] == ["medium"]
    assert "chosen at each start" in rows["subnet"]
    assert rows["canaries"].split(None, 2)[2] == "credentials, home", "a list as its items, never JSON"
    assert rows["decide"].split()[2:] == ["none"]


def test_a_set_key_shows_its_value_unmarked(config):
    run("set", "desktop_notifications", "alarms")
    rows = {line.split()[0]: line for line in run()[1][2:] if not line.startswith("    ")}
    assert rows["desktop_notifications"].split()[1:] == ["yours", "alarms"]
    assert rows["mode"].split()[1] == "default"


def test_the_json_carries_the_defaults(config):
    shown = json.loads(run("show", "--json")[1][0])
    assert shown["builtin"]["desktop_notifications"] == "all" and shown["values"] == {}


def test_the_defaults_are_the_codes_own():
    """The table says what the code does: each value that has a constant in the code is that constant."""
    assert d.BUILTIN["mode"] == load("modes_for_defaults", "modes.py").DEFAULT
    assert d.BUILTIN["canaries"] == list(load("canary_for_defaults", "canary.py").DEFAULT_CATEGORIES)
    storage = load("storage_for_defaults", "storage.py")
    assert {k: d.BUILTIN[k] for k in storage.DEFAULTS} == storage.DEFAULTS
    checkpoints = load("checkpoints_for_defaults", "checkpoints.py")
    assert {k: d.BUILTIN[k] for k in checkpoints.SETTINGS} == checkpoints.SETTINGS
    updates = load("updates_for_defaults", "updates.py")
    assert d.BUILTIN["update_window"] == updates.DEFAULT_WINDOW and d.BUILTIN["update_source"] == updates.DEFAULT_SOURCE
    starts = load("starts_for_defaults", "starts.py")
    assert d.BUILTIN["keep_days"] == starts.DEFAULT_KEEP_DAYS
    approvals = load("approvals_for_defaults", "approvals.py")
    assert d.BUILTIN["desktop_notifications"] == approvals.desktop_level("/nonexistent/defaults.json")


# What decides each key in the code while the file does not set it (class review R2-11: about 25 values of the table
# were literals no test held against the code). Each key is checked one of three ways; a key in none fails.
def _code_text():
    return "\n".join(path.read_text(encoding="utf-8") for path in sorted((ROOT / "sandbox").glob("*.py")))


def test_every_default_of_the_table_is_the_codes_own():
    """`sandbox-ai defaults` shows BUILTIN as "(default)": each value is what the code does without the key - read
    from the code's constant, asked of the code's own function, or (where the code writes it in place) found as the
    fallback in the code's text. A key with none of these fails: a new key needs its check."""
    import types
    L = load("agent_sandbox_for_defaults", "agent_sandbox.py")
    R = L.RUNTIME
    starts = load("starts_for_defaults2", "starts.py")
    session_inspect = load("session_inspect_for_defaults", "session_inspect.py")
    egress = load("mcp_egress_for_defaults", "mcp_egress.py").settings(read=lambda: {})
    nobody = types.SimpleNamespace()
    constants = {
        "again_at_resume": L.AGAIN_AT_RESUME[0], "keep_at_stop": L.KEEP_AT_STOP[0],
        "packages_sync": L.PACKAGES_SYNC[0],
        "images_refresh": L.IMAGES_REFRESH[0], "privacy_writes": L.PRIVACY_WRITES[0],
        "mcp_egress_default": egress["egress"], "mcp_tls_check": egress["tls_check"],
        "ask_timeout": L.ASK_TIMEOUT_DEFAULT, "fix_questions": L.FIXES.QUESTIONS[0],
        "response_body_limit": R.RESPONSE_LIMIT >> 10, "tcp_capture_limit": R.CAPTURE_LIMIT >> 10,
        "response_media": L.answer_settings(nobody)["response_media"],
        "tls_debug": L.answer_settings(nobody)["tls_debug"],
        "llm_traffic": L.llm_traffic_mode(types.SimpleNamespace(no_proxy=False, offline=False)), "llm_traffic_limit": R.LLM_TRAFFIC_RECORD >> 20,
        "package_min_age_days": R.PACKAGE_DEFAULTS["min_age_days"],
        "monitor_interval": int(load("monitor_for_defaults", "monitor.py").INTERVAL),
        "log_days": load("statedirs_for_defaults", "statedirs.py").LOG_DAYS,
        "name_style": starts.NAME_STYLES[0], "redact_activity": L.redact_activity(nobody),
        "mcp_auto_update": L.mcp_auto_update_on(nobody),
        "mcp_update_mode": load("outdated_for_defaults", "outdated.py").DEFAULT_MODE,
        "toolchain_update_mode": load("outdated_for_defaults2", "outdated.py").DEFAULT_MODE,
        "update_mode": load("updates_for_defaults2", "updates.py").DEFAULT_MODE,
        "pcap_limit": load("services_for_defaults", "services.py").PCAP_LIMIT_DEFAULT,
    }
    # The code writes the fallback where it reads the key: that text, with BUILTIN's value in it.
    texts = {
        "address_by_name": 'cfg.get("address_by_name", {value})',
        "agent_intro": '"intro_default", None) is not False' if d.BUILTIN["agent_intro"] is True else "-",
        "file_reads": 'user_defaults.get("file_reads") or {value}',
        "connection_bodies": 'user_defaults.get("connection_bodies") or {value}',
        "prune_caches": 'data.get("prune_caches", {value}) is True',
        "telemetry": 'DEFAULT_MODE, DEFAULT_TELEMETRY = "medium", {value}',
        "hide_secrets": "data.get(HIDE_KEY) is True" if d.BUILTIN["hide_secrets"] is False else "-",
    }
    # Nothing set, nothing done: an empty list or table, or None with its words (WORDS).
    empty = {"decide", "package_registries", "preset_dirs", "safeguard_mute", "upstream_ca"} | set(d.WORDS)
    assert session_inspect.HIDE_KEY == "hide_secrets"
    code = _code_text()
    already = {"mode", "canaries", "keep_days", "desktop_notifications", "update_window", "update_source"} | set(
        load("storage_for_defaults2", "storage.py").DEFAULTS) | set(
        load("checkpoints_for_defaults2", "checkpoints.py").SETTINGS)  # (test_the_defaults_are_the_codes_own)
    wrong, unchecked = [], []
    for key, value in d.BUILTIN.items():
        if key in constants:
            if constants[key] != value:
                wrong.append(f"{key}: the table says {value!r}, the code {constants[key]!r}")
        elif key in texts:
            if texts[key].replace("{value}", json.dumps(value) if isinstance(value, str) else repr(value)) not in code:
                wrong.append(f"{key}: the code's fallback is not {value!r} ({texts[key]})")
        elif key in empty:
            if value not in (None, [], {}) or (value is None and key not in d.WORDS):
                wrong.append(f"{key}: {value!r} is no empty default")
        elif key not in already:
            unchecked.append(key)
    assert not wrong, wrong
    assert not unchecked, f"keys of the table no test holds against the code: {unchecked}"
