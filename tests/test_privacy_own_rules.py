"""Your own privacy rules as a default (sandbox-ai defaults set privacy_rules DIR), read in scrub_guard's file shape.

Every rule here is invented for the test; the regexes name nothing real.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_privacy_own_rules", ROOT / "sandbox/privacy.py")
p = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(p)

needs_toml = pytest.mark.skipif(p._toml_module() is None, reason="no TOML reader (Python 3.11 or tomli)")

# scrub_guard's exact shape: [meta], [[pattern]] with an optional replacement, [[allow]] with an optional path_glob,
# [[exclude]] (its export's, never detection's).
GLOBAL = """\
[meta]
version = 1
owner = "nobody"

[[pattern]]
id = "codename-orca"
regex = '(?i)\\borca-7\\b'
severity = "block"
reason = "codename of an invented product"
replacement = "[codename]"

[[pattern]]
id = "ticket"
regex = 'TCK-[0-9]{4}$'
severity = "warn"
reason = "an invented internal ticket"

[[allow]]
id = "orca-docs"
regex = 'orca-7-public'
reason = "the invented public name"
path_glob = "docs/*"

[[exclude]]
id = "drafts"
path_glob = "drafts/**"
reason = "never exported"
"""
PROJECT = """\
[[pattern]]
id = "harbor-host"
regex = 'harbor\\.example\\.invalid'
severity = "block"
reason = "an invented internal host"
"""


@pytest.fixture(autouse=True)
def isolated_host(tmp_path, monkeypatch):
    home = tmp_path / "host-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    return home


def gate(folder):
    """A folder laid out as scrub_guard's: global, a project, and a project that is an alias of it."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "global.rules.toml").write_text(GLOBAL)
    (folder / "dockyard.rules.toml").write_text(PROJECT)
    (folder / "dockyard-public.rules.toml").symlink_to("dockyard.rules.toml")  # relative, in the same folder
    return folder


@needs_toml
def test_scrub_guard_files_are_read_unchanged(tmp_path):
    folder = gate(tmp_path / "not-public")
    rules = p.user_rules(folder, "dockyard")
    assert [x.id for x in rules.patterns] == ["codename-orca", "ticket", "harbor-host"]
    assert [x.id for x in rules.allows] == ["orca-docs"]
    # The project file is chosen by the workspace's directory name; another project gets the global rules only.
    assert [x.id for x in p.user_rules(folder, "elsewhere").patterns] == ["codename-orca", "ticket"]
    # replacement changes nothing here: findings are refused or asked, never rewritten.
    found = p.scan_text("see ORCA-7 now", rules, "src/a.txt", lambda n: f"a:{n}")
    assert [(f.where, f.pattern.id) for f in found] == [("a:1", "codename-orca")]
    # [[exclude]] is scrub_guard's export only: a file it names is still checked.
    assert p.scan_text("orca-7", rules, "drafts/x.md", str)
    assert p.scan_text("orca-7-public", rules, "docs/x.md", str) == []


@needs_toml
def test_an_alias_in_the_same_folder_is_followed_once(tmp_path):
    folder = gate(tmp_path / "not-public")
    assert [x.id for x in p.user_rules(folder, "dockyard-public").patterns][-1] == "harbor-host"
    # A link out of the folder, or to a link, is refused: whoever made it would choose the rules.
    (tmp_path / "outside.rules.toml").write_text(PROJECT)
    (folder / "far.rules.toml").symlink_to(tmp_path / "outside.rules.toml")
    with pytest.raises(p.RulesUnavailable, match="out of its folder"):
        p.user_rules(folder, "far")
    (folder / "chain.rules.toml").symlink_to("dockyard-public.rules.toml")
    with pytest.raises(p.RulesUnavailable, match="links to a symlink"):
        p.user_rules(folder, "chain")
    (folder / "dotdot.rules.toml").symlink_to("../outside.rules.toml")
    with pytest.raises(p.RulesUnavailable, match="out of its folder"):
        p.user_rules(folder, "dotdot")


def test_a_crlf_line_meets_an_anchored_rule(tmp_path):
    rules = p.Rules(patterns=[p.Pattern("ticket", p.re.compile(r"TCK-[0-9]{4}$"), p.WARN, "ticket")])
    assert [f.where for f in p.scan_text("x TCK-1234\r\nok\r\n", rules, "a", str)] == ["1"]


@needs_toml
def test_rules_dir_status_counts_and_names_the_broken_file(tmp_path):
    folder = gate(tmp_path / "not-public")
    assert p.rules_dir_status(folder) == (3, None)
    assert p.rules_dir_status(tmp_path / "gone")[1].endswith("does not exist")
    (folder / "broken.rules.toml").write_text("[[pattern]]\nid = 'x'\n")
    count, why = p.rules_dir_status(folder)
    assert count == 4 and "broken.rules.toml" in why and "missing 'regex'" in why


def test_the_defaults_key_chooses_the_folder(tmp_path, isolated_host):
    config = isolated_host / ".config" / "sandbox-ai"
    assert p.chosen_rules_dir() == (None, "none")
    (config / "privacy").mkdir(parents=True)
    assert p.chosen_rules_dir() == (config / "privacy", "the built-in default folder")
    (config / "defaults.json").write_text(json.dumps({"version": 1, "privacy_rules": str(tmp_path / "mine")}))
    assert p.chosen_rules_dir() == (tmp_path / "mine", "defaults privacy_rules")
    assert p.chosen_rules_dir(tmp_path / "given") == (tmp_path / "given", "--privacy-rules")
    (config / "defaults.json").write_text("{broken")
    assert p.chosen_rules_dir()[1] == "the built-in default folder"


@needs_toml
def test_defaults_set_checks_the_folder_and_privacy_check_uses_it(tmp_path, isolated_host):
    folder = gate(tmp_path / "not-public")
    env = {**os.environ, "HOME": str(isolated_host), "XDG_CONFIG_HOME": str(isolated_host / ".config")}
    sandbox_ai = [sys.executable, "-I", str(ROOT / "sandbox/main.py")]
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "global.rules.toml").write_text("[[pattern]]\nid = 'x'\n")
    refused = subprocess.run([*sandbox_ai, "defaults", "set", "privacy_rules", str(broken)], env=env,
                             capture_output=True, text=True)
    assert refused.returncode == 2 and "missing 'regex'" in refused.stderr
    done = subprocess.run([*sandbox_ai, "defaults", "set", "privacy_rules", str(folder)], env=env,
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "3 rule file(s)" in done.stdout
    shown = subprocess.run([*sandbox_ai, "defaults"], env=env, capture_output=True, text=True)
    assert f'privacy_rules' in shown.stdout and str(folder) in shown.stdout
    # The check by hand on the host uses the default folder, with the project file of the directory's name.
    repo = tmp_path / "dockyard"
    repo.mkdir()
    git = ["git", "-C", str(repo), "-c", "user.name=A", "-c", "user.email=a@example.org"]
    subprocess.run([*git, "init", "-q"], check=True)
    (repo / "notes.txt").write_text("deploy to harbor.example.invalid\n")
    check = subprocess.run([*sandbox_ai, "privacy-check", str(repo)], env=env, capture_output=True, text=True)
    assert check.returncode == 1 and "  block  harbor-host  " in check.stdout, check.stdout + check.stderr
    # A folder that went away is a refusal, never a pass.
    gone = tmp_path / "gone"
    (isolated_host / ".config" / "sandbox-ai" / "defaults.json").write_text(
        json.dumps({"version": 1, "privacy_rules": str(gone)}))
    check = subprocess.run([*sandbox_ai, "privacy-check", str(repo)], env=env, capture_output=True, text=True)
    assert check.returncode == 2 and "does not exist" in check.stderr


@needs_toml
def test_doctor_names_the_folder_and_whether_it_reads(tmp_path, isolated_host, monkeypatch):
    spec = importlib.util.spec_from_file_location("sandbox_doctor_own_rules", ROOT / "sandbox/doctor.py")
    doctor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(doctor)
    workspace = tmp_path / "dockyard"
    workspace.mkdir()
    assert doctor.check_privacy_rules(workspace)[0] == "ok"
    assert "none" in doctor.check_privacy_rules(workspace)[2]
    folder = gate(tmp_path / "not-public")
    config = isolated_host / ".config" / "sandbox-ai"
    config.mkdir(parents=True, exist_ok=True)
    (config / "defaults.json").write_text(json.dumps({"version": 1, "privacy_rules": str(folder)}))
    level, _, text, _ = doctor.check_privacy_rules(workspace)
    assert level == "ok" and str(folder) in text and "3 rule file(s)" in text and "defaults privacy_rules" in text
    (folder / "global.rules.toml").write_text("[[pattern]]\n")
    level, _, text, fix = doctor.check_privacy_rules(workspace)
    assert level == "fail" and "a start stops there" in text and fix


def test_the_defaults_key_is_checked_by_the_launcher(tmp_path, isolated_host):
    spec = importlib.util.spec_from_file_location("sandbox_launcher_own_rules", ROOT / "sandbox/agent_sandbox.py")
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    config = isolated_host / ".config" / "sandbox-ai"
    config.mkdir(parents=True)
    args = launcher.parse_args(["claude", "--no-config", "--workspace", str(tmp_path)])
    for bad in ("relative/dir", "", 7, ["x"]):
        (config / "defaults.json").write_text(json.dumps({"version": 1, "privacy_rules": bad}))
        with pytest.raises(ValueError, match="privacy_rules is the absolute path"):
            launcher.load_user_defaults(args)
    (config / "defaults.json").write_text(json.dumps({"version": 1, "privacy_rules": "~/rules"}))
    assert launcher.load_user_defaults(args)["privacy_rules"] == "~/rules"


def test_coding_presets_keep_the_check_on_and_say_so():
    """Every coding and development preset keeps the privacy check on (none passes --privacy-check off) and its
    description says so in one sentence, in English and German."""
    found = 0
    for path in sorted((ROOT / "sandbox/presets").glob("*.json")):
        if path.name.endswith(".rules.json"):
            continue
        preset = json.loads(path.read_text())
        options = preset.get("options", [])
        assert not any(option in ("--privacy-check=off",) for option in options), path.name
        assert not any(a == "--privacy-check" and b == "off" for a, b in zip(options, options[1:])), path.name
        if preset.get("category") == "development" or preset["id"].startswith("coding-") or \
                preset["id"] == "code-audit":
            found += 1
            assert "privacy rules" in preset["description"], path.name
            assert "Datenschutzregeln" in preset["translations"]["de"]["description"], path.name
    assert found >= 30


# --- B: a text checked as a published one is ----------------------------------------------------------------------

@needs_toml
def test_privacy_check_text_checks_a_text_as_an_issue_is(tmp_path, isolated_host):
    folder = gate(tmp_path / "not-public")
    env = {**os.environ, "HOME": str(isolated_host), "XDG_CONFIG_HOME": str(isolated_host / ".config")}
    command = [sys.executable, "-I", str(ROOT / "sandbox/main.py"), "privacy-check", "--rules-dir", str(folder),
               "--project", "dockyard", "--text", "-"]
    found = subprocess.run(command, input="Release notes\nnow on harbor.example.invalid\r\nsee TCK-1234\n",
                           env=env, capture_output=True, text=True, cwd=tmp_path)
    assert found.returncode == 1, found.stderr
    lines = found.stdout.splitlines()  # (a heading with the counts, the findings a table)
    assert lines[0].startswith("-  1 blocking, 1 warning(s)") and lines[1].split() == ["WHERE", "LEVEL", "RULE", "WHAT"]
    assert lines[2].split() == ["line", "2", "block", "harbor-host", "an", "invented", "internal", "host", "|", "now",
                                "on", "harbor.example.invalid"]
    assert lines[3].split() == ["line", "3", "warn", "ticket", "an", "invented", "internal", "ticket", "|", "see",
                                "TCK-1234"]
    clean = subprocess.run(command, input="nothing here\n", env=env, capture_output=True, text=True, cwd=tmp_path)
    assert clean.returncode == 0 and "0 blocking, 0 warning(s)" in clean.stdout
    text = tmp_path / "comment.md"
    text.write_text("the ORCA-7 build\n")
    as_json = subprocess.run([*command[:-1], str(text), "--json"], env=env, capture_output=True, text=True)
    assert as_json.returncode == 1
    assert json.loads(as_json.stdout)["findings"] == [{"line": 1, "id": "codename-orca", "severity": "block",
                                                      "reason": "codename of an invented product",
                                                      "shown": "the ORCA-7 build"}]
    broken = subprocess.run([*command[:-1], str(tmp_path / "gone.md")], env=env, capture_output=True, text=True)
    assert broken.returncode == 2 and "REFUSED" in broken.stderr


def test_text_verdict_checks_a_destination_as_a_push_to_it():
    own = p.rules_document(p.builtin_rules().add(p.Rules(patterns=[
        p.Pattern("codename-orca", p.re.compile(r"orca-7"), p.BLOCK, "an invented codename")])))
    config = {"mode": "public", "own_hosts": ["git.mine.example"],
              "workspaces": [{"path": "/work", "rules": own}, {"path": "/workspaces/b", "rules": own}]}
    assert p.text_verdict(config, {"host": "api.github.com"}) == {"checked": True, "findings": []}
    for host in ("gitea.home.lan", "127.0.0.1", "192.168.1.5", "git.mine.example", "localhost", ""):
        assert p.text_verdict(config, {"host": host})["checked"] is False, host
    assert p.text_verdict(dict(config, mode="always"), {"host": "gitea.home.lan"})["checked"] is True
    answer = p.text_verdict(config, {"host": "git.example.org", "texts": [
        {"label": "body", "text": "a orca-7\nb"}, {"label": "title", "text": "fine"}]})
    # (one finding per line and rule, whatever the number of workspaces with the same rules; Unicode separators
    # count as line breaks, as scrub_guard counts them)
    assert answer == {"checked": True, "findings": [{"label": "body", "line": 2, "id": "codename-orca",
                                                     "severity": "block", "reason": "an invented codename",
                                                     "shown": "orca-7"}]}
    # without a workspace: the publish rules
    assert p.text_verdict({"mode": "public", "publish_rules": own}, {"host": "gitlab.com", "texts": [
        {"label": "x", "text": "orca-7"}]})["findings"][0]["id"] == "codename-orca"
    # the agent's pre-check is answered as for a public host
    assert p.text_verdict(config, {"precheck": True, "texts": [{"label": "text", "text": "orca-7"}]})["findings"]


def test_a_secret_rule_is_masked_in_the_line_the_human_sees():
    token = "gh" + "p_" + "Q1w2E3r4" * 5
    found = p.scan_texts([{"label": "body", "text": f"use {token} here"}], [p.builtin_rules()])
    assert found[0]["id"] == "github-token" and token not in found[0]["shown"] and "[github-token]" in found[0]["shown"]
