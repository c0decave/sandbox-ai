"""Dead-end round 9, slice 1 (the start, the launcher, its fix plan, resume and restart of a start): every step the
software can do is offered and done right there - through each command's own entry point - and a SCAN per pattern
fixed, so that a new site of it that is not offered fails here (class-review/r9/slice1-classified.md)."""
import ast
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402
from test_starts import isolated, make_start, sessions, st  # noqa: E402,F401  (isolated: autouse, a state of its own)

home_guard.ensure()
ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def terminal(monkeypatch, fixes, answers):
    """FIXES (a loaded fixes.py) on a terminal whose human answers ANSWERS in turn; the questions it was asked."""
    asked, queue = [], list(answers)
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: asked.append(question) or queue.pop(0))
    monkeypatch.setattr(fixes, "say", lambda text: asked.append(text))
    return asked


# --- starts: a renamed start, a damaged one ----------------------------------------------------------------------------

def test_a_command_for_an_old_name_is_done_on_the_new_one_after_one_question(monkeypatch, capsys):
    """`sandbox-ai resume OLD` of a start renamed since: asked once on a terminal, then resumed under its name now -
    not "OLD was renamed to NEW: sandbox-ai resume NEW" to copy. Without a terminal that line stands; --fix: unasked."""
    make_start("s1")
    st.rename("s1", "s1x", lambda line: None)
    st.rename("s1x", "newname", lambda line: None)
    fixes = st.module("fixes")
    resumed = []
    monkeypatch.setattr(sessions, "resume", lambda key, *rest, **more: resumed.append(key) or 0)
    assert st.main(["resume", "s1x"]) == 1  # (no terminal: the line, nothing done)
    assert "s1x was renamed to newname: sandbox-ai resume newname" in capsys.readouterr().err and resumed == []
    asked = terminal(monkeypatch, fixes, ["y"])
    assert st.main(["resume", "s1x"]) == 0 and resumed == ["s1"]  # (its key: the start directory keeps its id)
    assert "s1x was renamed to newname: resume newname now? [Y/n]" in asked[0]
    asked = terminal(monkeypatch, fixes, ["n"])
    assert st.main(["resume", "s1x"]) == 1 and resumed == ["s1"]
    # stop and delete: No first
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: read(question))  # (READ answers)
    questions = []
    assert st.renamed_asked("s1", "newname", "stop", read=lambda question: questions.append(question) or "",
                            terminal=True) is False
    assert questions[0].endswith("stop newname now? [y/N]")
    monkeypatch.setenv(fixes.FIX_ENV, "1")
    assert st.renamed_asked("s1", "newname", "resume", terminal=False) is True
    assert st.renamed_asked("s1", "newname", "stop", terminal=False) is False, "--fix never stops a start"


def test_a_damaged_start_is_removed_after_one_question(monkeypatch, capsys):
    """`sandbox-ai resume NAME` of a start whose session.json cannot be read: on a terminal asked (No first) and
    removed right there - not only "remove that directory with: sandbox-ai delete NAME --damaged --yes"."""
    make_start("broken")
    (sessions.session_dir("broken") / "session.json").write_text("{not json")
    removed = []
    monkeypatch.setattr(sessions, "delete_damaged", lambda key, yes=False: removed.append((key, yes)) or 0)
    assert st.main(["resume", "broken"]) == 1 and removed == []
    assert "sandbox-ai delete broken --damaged --yes" in capsys.readouterr().err
    asked = terminal(monkeypatch, st.module("fixes"), [""])  # (a bare Enter is a no)
    assert st.main(["resume", "broken"]) == 1 and removed == [] and "[y/N]" in asked[0]
    terminal(monkeypatch, st.module("fixes"), ["y"])
    assert st.main(["resume", "broken"]) == 0 and removed == [("broken", True)]


# --- board import / show, presets check: the start offered ---------------------------------------------------------

@pytest.fixture
def here(tmp_path, monkeypatch):
    for key, folder in (("HOME", "home"), ("XDG_CONFIG_HOME", "home/.config"), ("XDG_DATA_HOME", "home/.local/share"),
                        ("XDG_STATE_HOME", "home/.local/state"), ("XDG_CACHE_HOME", "home/.cache")):
        monkeypatch.setenv(key, str(tmp_path / folder))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK", "1")
    (tmp_path / "home").mkdir(exist_ok=True)
    return tmp_path


def test_an_imported_board_is_started_after_one_question(here, monkeypatch):
    """`board import FILE` ended with "start it: sandbox-ai board show NAME - or: COMMAND"; on a terminal its start is
    asked about now and run right here (what it lacks the start offers itself). `board show NAME` alike."""
    bb = load("sandbox_board_bundle_r9", "board_bundle.py")
    document = {"schema": "sandbox-ai-bundle", "version": 1, "name": "given", "source": {"kind": "board", "name": "x"},
                "start": {"agent": "claude", "options": ["--offline"], "agent_args": []},
                "folders": [], "values": [], "secrets": [], "env": [], "by_name": {}, "withheld": [], "images": [],
                "parts": {"presets": [], "mcp": [], "llm": [], "rules": [], "kits": [], "variants": [], "images": [],
                          "settings": {}}, "notes": []}
    bundle = here / "given.json"
    bundle.write_text(json.dumps(document))
    fixes = bb.launcher().FIXES
    ran = []
    monkeypatch.setattr(fixes, "run_one", lambda command, on_terminal=False: ran.append(command) or (0, []))
    said = []
    assert bb.main(["import", str(bundle), "--yes"], out=said.append) == 0 and ran == []  # (no terminal)
    assert "start it: sandbox-ai board show given" in said[-1]
    asked = terminal(monkeypatch, fixes, ["y"])
    assert bb.main(["import", str(bundle), "--yes", "--replace", "board:given"], out=said.append) == 0
    assert ran == [["sandbox-ai", "claude", "--no-config", "--offline"]] and "start it now" in asked[-1]
    asked = terminal(monkeypatch, fixes, ["y"])
    assert bb.main(["show", "given"], out=said.append) == 0 and ran[-1] == ran[0] and len(ran) == 2
    terminal(monkeypatch, fixes, ["n"])
    assert bb.main(["show", "given"], out=said.append) == 0 and len(ran) == 2
    assert bb.main(["show", "given", "--json"], out=said.append) == 0 and len(ran) == 2, "--json: never asked"


def test_a_checked_preset_is_started_after_one_question(here, monkeypatch, capsys):
    """`presets check NAME` named what is missing (or "ready; start with: ...") and ended: on a terminal the start is
    asked about now and run right here - it offers what it lacks (a value, an MCP server) itself."""
    p = load("sandbox_presets_r9", "presets.py")
    fixes = p._module("fixes")
    loaded = Mock(on_terminal=lambda: True)
    started = []
    loaded.next_offered = lambda what, command: started.append((what, command)) or 0
    monkeypatch.setattr(p, "_module", lambda name: loaded if name == "fixes" else load(f"r9_{name}", f"{name}.py"))
    assert p.main(["check", "time-capsule", "--agent", "claude"]) == 0
    assert "missing:" in capsys.readouterr().out
    assert started[-1] == ("start it (it offers what it lacks)", ["sandbox-ai", "claude", "--preset", "time-capsule"])
    assert p.main(["check", "time-capsule", "--agent", "claude", "--value", "question=why"]) == 0
    assert "ready; start with: sandbox-ai claude --preset time-capsule --preset-value question=why" in \
        capsys.readouterr().out
    assert started[-1][1][-2:] == ["--preset-value", "question=why"]
    loaded.next_offered = lambda what, command: None  # (no terminal, or a no: as before)
    assert p.main(["check", "time-capsule", "--agent", "claude"]) == 1
    assert fixes.next_offered("x", ["sandbox-ai", "x"], terminal=False) is None


# --- the wizard ----------------------------------------------------------------------------------------------------------

def scripted(answers, asked=None):
    queue = list(answers)

    def prompt(text):
        if asked is not None:
            asked.append(text)
        assert queue, f"unexpected question: {text}"
        return queue.pop(0)
    return prompt


class NewOne(Exception):
    pass


def test_the_wizards_edit_makes_a_file_that_is_not_there_or_cannot_be_edited(tmp_path, monkeypatch):
    """`wizard edit` of a folder without a project file said "create one with: sandbox-ai wizard new"; one that is no
    JSON "create a new one instead (sandbox-ai wizard new)". Asked now, and the new one's questions follow."""
    w = load("sandbox_wizard_r9", "wizard.py")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setattr(w, "ask_new", Mock(side_effect=NewOne))
    project = tmp_path / "proj"
    project.mkdir()
    out, asked = [], []
    assert w.run(prompt=scripted(["n"], asked), out=out.append, project=project, mode="edit") is None
    assert "create one now" in asked[0] and "create one with: sandbox-ai wizard new" in out[-1]
    with pytest.raises(NewOne):
        w.run(prompt=scripted([""]), out=out.append, project=project, mode="edit")  # (Enter: yes)
    (project / ".sandbox-ai.json").write_text("{not json")
    asked.clear()
    assert w.run(prompt=scripted([""], asked), out=out.append, project=project, mode="edit") is None  # (No first)
    assert "Replace it with a new one now" in asked[0]
    with pytest.raises(NewOne):
        w.run(prompt=scripted(["y"]), out=out.append, project=project, mode="edit")


def test_the_wizard_offers_a_secret_it_does_not_keep_yet(tmp_path, monkeypatch):
    """A secret named for a Git token that is not kept: its token is offered to be typed now (kept with the file),
    not only "keep it with: sandbox-ai secrets set NAME" in the question."""
    w = load("sandbox_wizard_r9b", "wizard.py")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    prompter = w.make_prompter(scripted(["MY_TOKEN", "y"]), lambda line: None, lambda text: "ghp_" + "a" * 36)
    pending = []
    assert w.ask_secret_name(prompter, "github.com", "GH_PUSH", pending) == "MY_TOKEN"
    assert pending == [("MY_TOKEN", "ghp_" + "a" * 36)]
    prompter = w.make_prompter(scripted(["MY_TOKEN", "n"]), lambda line: None, lambda text: "unused")
    pending = []
    assert w.ask_secret_name(prompter, "github.com", "GH_PUSH", pending) == "MY_TOKEN" and pending == []


def test_the_wizards_trust_of_a_file_not_written_yet_writes_it(tmp_path, monkeypatch):
    """`wizard trust .sandbox-ai.json` in a folder without a project file said "sandbox-ai wizard new writes one"; on a terminal
    that is asked now and run right here (this folder's: wizard new writes the current folder's)."""
    w = load("sandbox_wizard_r9c", "wizard.py")
    fixes = w.launcher().FIXES
    monkeypatch.chdir(tmp_path)
    ran, out = [], []
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: out.append(question) or "")
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal: ran.append(command) or (0, ""))
    assert w.trust(Path(".sandbox-ai.json"), out=out.append) == 0 and ran == [["sandbox-ai", "wizard", "new"]]
    assert "write one now" in out[-1]
    ran.clear()
    assert w.trust(tmp_path / "elsewhere" / ".sandbox-ai.json", out=out.append) == 1 and ran == []  # (not this folder)


# --- the launcher: refusals with their fix -------------------------------------------------------------------------------

@pytest.fixture
def s():
    from test_agent_sandbox_contracts import s as launcher
    return launcher


def test_a_start_under_a_name_in_use_offers_a_free_one(s, monkeypatch):
    """--name NAME of a stopped kept start: refused with "continue it with: sandbox-ai resume NAME ...; or choose
    another name" - now with its way on, the start under NAME-2 (a choice of the plan, never --fix's)."""
    starts = Mock(check_free=Mock(side_effect=ValueError("The name work belongs to a kept start")),
                  names_taken=lambda found=None: {"work"})
    monkeypatch.setattr(s, "load_starts_module", lambda: starts)
    a = s.parse_args(["claude", "--name", "work"])
    with pytest.raises(s.FIXES.Missing) as refused:
        s.name_start(a)
    (item,) = refused.value.fixes
    assert item["title"] == "start it as work-2" and item["options"]["add"] == ["--name", "work-2"]
    assert s.FIXES.start_options(["claude", "--name", "work"], [item]) == ["claude", "--name", "work-2"]


def test_a_last_config_no_longer_trusted_is_offered_to_be_trusted(s, monkeypatch, tmp_path):
    """resume NAME --last-config after `wizard forget`: the refusal named `sandbox-ai wizard trust FILE` to copy; now
    the plan's fix (wizard trust shows it and asks), as a refused project file's is."""
    path = tmp_path / ".sandbox-ai.json"
    monkeypatch.setattr(s, "kept_start_key", lambda a: "web")
    monkeypatch.setattr(s, "read_project_record", lambda file: {"path": str(path), "sha256": "0" * 64, "text": "{}"})
    monkeypatch.setattr(s, "trusted_configs", lambda: {})
    with pytest.raises(s.FIXES.Missing, match="no longer in your trusted list") as refused:
        s.last_project_config(s.parse_args(["claude"]))
    assert [item["commands"] for item in refused.value.fixes] == [[["sandbox-ai", "wizard", "trust", str(path)]]]
    assert refused.value.early


def test_podman_and_dns_failures_offer_the_doctor_or_the_tunnel_check(s, monkeypatch):
    """"check the host with: sandbox-ai doctor", "Check the tunnel (sandbox-ai vpn check PROFILE)": the start's
    fix now (the doctor on this terminal, the tunnel by its own name), offered with the plan."""
    a = s.parse_args(["claude"])
    failed = {name: {"error": "no_answer", "text": "timeout"} for name in s.required_hosts(a)}
    with pytest.raises(s.FIXES.Missing) as refused:
        s.unresolved_names(a, s.Unresolved({}, failed, "on this host"), say=lambda line: None)
    assert refused.value.fixes[0]["commands"] == [["sandbox-ai", "doctor"]]
    a.vpn = "work"
    with pytest.raises(s.FIXES.Missing) as refused:
        s.unresolved_names(a, s.Unresolved({}, failed, "through the VPN"), say=lambda line: None)
    assert refused.value.fixes[0]["commands"] == [["sandbox-ai", "vpn", "check", "work"]]
    assert "vpn check work" in str(refused.value) and "PROFILE" not in str(refused.value)
    run = Mock(side_effect=s.subprocess.TimeoutExpired(["podman"], 45))
    monkeypatch.setattr(s.subprocess, "run", run)
    with pytest.raises(s.FIXES.Missing, match="sandbox-ai doctor") as refused:
        s.resolve_pod_hosts(s.parse_args(["claude"]), ["a.example"], image="localhost/claude-sandbox:latest")
    assert refused.value.fixes[0]["id"] == "host:doctor"


def test_copy_auth_without_a_login_offers_the_login(s, monkeypatch, tmp_path):
    """--copy-auth with no login to copy ended deep in the start with "log in with `sandbox-ai login AGENT`": the
    login is a fix of the plan before the sandbox is made (late_fixes), done in this terminal."""
    monkeypatch.setattr(s, "auth_sources", lambda agent: [(tmp_path / "none.json", ".codex/auth.json")])
    monkeypatch.setattr(s, "lacking_tools", lambda a: [])
    a = s.parse_args(["codex", "--copy-auth", "--backend", "podman"])
    (item,) = s.late_fixes(a)
    assert item["commands"] == [["sandbox-ai", "login", "codex", "--backend", "podman"]] and item["terminal"]
    assert s.late_fixes(a, known={"login:codex"}) == []
    (tmp_path / "none.json").write_text("{}")
    assert s.late_fixes(a) == []


def test_an_llm_for_model_the_server_did_not_list_offers_to_read_its_models_again(s):
    """The refusal's own text named `sandbox-ai llm models NAME` to read them again: that is its fix now."""
    source = (ROOT / "sandbox" / "launcher_03_fixes_mcp_checks.py").read_text()
    at = source.index("if choice and known and choice not in known:")
    assert "FIXES.Missing(" in source[at:at + 300] and '["sandbox-ai", "llm", "models", name]' in source[at:at + 1200]


def test_a_mode_change_whose_rest_needs_a_restart_asks_for_it(monkeypatch):
    """`mode NAME MODE`: what changes while it runs is done; what needs a restart was only a line ("restart it with
    the new mode: sandbox-ai mode NAME MODE --restart") - asked now (No first), then restarted right here."""
    mode_cmd = load("sandbox_mode_cmd_r9", "mode_cmd.py")
    change = {"name": "web", "mode": "high", "was": "medium", "refused": None, "restart": [{"text": "limits"}],
              "can_restart": True, "can_live": True, "live": [], "closes": [], "opens": [], "confirm": False,
              "direction": "stricter", "applied": {"live": False, "restart": False}, "drop": ["gui"],
              "restart_error": None, "notes": []}
    monkeypatch.setattr(mode_cmd, "running", lambda name: {"run": "run-web"})
    monkeypatch.setattr(mode_cmd, "awake", lambda record, read: None)
    monkeypatch.setattr(mode_cmd, "prepare", lambda record, target: {**change, "applied": dict(change["applied"])})
    monkeypatch.setattr(mode_cmd, "apply_live", lambda record, change, out: change["applied"].update(live=True))
    restarted = []
    monkeypatch.setattr(mode_cmd, "restart", lambda record, change, drops, out, again=None, take_kept=None:
                        restarted.append(drops) or change["applied"].update(restart=True) or 0)
    asked = []
    done = mode_cmd.switch("web", "high", read=lambda question: asked.append(question) or "y")
    assert restarted == [["gui"]] and done["applied"] == {"live": True, "restart": True}
    assert "the rest of high holds only after a restart (limits)" in asked[0] and "[y/N]" in asked[0]
    done = mode_cmd.switch("web", "high", read=lambda question: "")
    assert len(restarted) == 1 and done["applied"]["restart"] is False
    assert any("sandbox-ai mode web high --restart --drop-option gui" in line for line in mode_cmd.text_lines(done, False))


# --- SCAN: a new site of a pattern fixed here fails --------------------------------------------------------------------

SLICE = ["launcher_01_help_checks.py", "launcher_02_args_network_git.py", "launcher_03_fixes_mcp_checks.py",
         "launcher_04_validate_telemetry_logins.py", "launcher_05_codex_config_logins.py",
         "launcher_06_guards_spend_intro.py", "launcher_07_limits_traffic_environment.py",
         "launcher_08_pods_processes_bwrap.py", "launcher_09_manifests_presets_errors.py", "starts_01_names_history_gc.py",
         "starts_02_packs_list_commands.py", "board_bundle.py", "presets.py", "wizard.py", "mode_cmd.py", "fixes.py",
         "main.py", "modes.py", "model_usecases.py", "projectfile.py", "model_profiles.py"]


def plain_refusals(file):
    """[(function, line, text)] of each `raise ValueError(...)` in FILE whose words name a `sandbox-ai COMMAND`: a
    refusal that carries no fix of its own."""
    tree = ast.parse((ROOT / "sandbox" / file).read_text())
    found = []
    for function in [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]:
        for node in ast.walk(function):
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and \
                    isinstance(node.exc.func, ast.Name) and node.exc.func.id == "ValueError":
                text = "".join(part.value for part in ast.walk(node.exc) if isinstance(part, ast.Constant)
                               and isinstance(part.value, str))
                match = re.search(r"sandbox-ai ([a-z][\w-]*)", text)
                if match:
                    found.append((function.name, match.group(1)))
    return found


# Each plain refusal naming a command, reviewed in round 9 (class-review/r9/slice1-classified.md): a typo or a choice
# only the human has (OK-help), or one a mechanism offers on the way (OK-offered: fixes.recognised for "keep one with:
# sandbox-ai secrets set", resume_offered, project_refusal ...). A new one fails until it is offered or listed here.
REVIEWED = {
    "board_bundle.py:checked_bundle:has",
    "board_bundle.py:delete_main:board",
    "board_bundle.py:export_bundle:secrets",
    "board_bundle.py:export_from_host:board",
    "board_bundle.py:import_on_host:board",
    "board_bundle.py:kept_board:board",
    "board_bundle.py:parse_json:board",
    "board_bundle.py:read_board_file:has",
    "board_bundle.py:read_bundle_bytes:board",
    "board_bundle.py:source_of_board:board",
    "board_bundle.py:there:board",
    "launcher_01_help_checks.py:check:kits",
    "launcher_01_help_checks.py:kit_check:kits",
    "launcher_01_help_checks.py:load_policy:mcp",
    "launcher_01_help_checks.py:load_policy:update",
    "launcher_02_args_network_git.py:git_token_credential:secrets",
    "launcher_02_args_network_git.py:git_token_value:secrets",
    "launcher_02_args_network_git.py:host_ports:web",
    "launcher_02_args_network_git.py:last_project_config:resume",
    "launcher_02_args_network_git.py:last_project_config:wizard",
    "launcher_02_args_network_git.py:load_user_defaults:approvals",
    "launcher_02_args_network_git.py:load_user_defaults:dns-lists",
    "launcher_02_args_network_git.py:load_user_defaults:gc",
    "launcher_02_args_network_git.py:load_user_defaults:mcp",
    "launcher_02_args_network_git.py:load_user_defaults:prompts",
    "launcher_02_args_network_git.py:load_user_defaults:session",
    "launcher_03_fixes_mcp_checks.py:check_host_source:does",
    "launcher_04_validate_telemetry_logins.py:check_codex_telemetry_args:sets",
    "launcher_04_validate_telemetry_logins.py:validate:fills",
    "launcher_04_validate_telemetry_logins.py:validate:llm",
    "launcher_04_validate_telemetry_logins.py:validate:takes",
    "launcher_05_codex_config_logins.py:api_key_entries:secrets",
    "launcher_05_codex_config_logins.py:check_platform:runs",
    "launcher_05_codex_config_logins.py:check_login:login",
    "launcher_05_codex_config_logins.py:prepare_home:login",
    "launcher_05_codex_config_logins.py:secret_environment:secrets",
    "launcher_06_guards_spend_intro.py:check_dns_lists:dns-lists",
    "launcher_06_guards_spend_intro.py:pentest_profile_given:defaults",
    "launcher_06_guards_spend_intro.py:spend_config:spend",
    "launcher_07_limits_traffic_environment.py:check_log_days:gc",
    "launcher_07_limits_traffic_environment.py:register_run:net",
    "main.py:installation_mode:update",
    "mode_cmd.py:running:mcp",
    "model_profiles.py:check_settings:stores",
    "model_usecases.py:use_case:llm",
    "presets.py:check_vpn_types:vpn",
    # (a folder sandboxes can write: asked on a terminal first, No first; refused only after a No or without one - the
    # human's choice, --writable; dead-end R14)
    "presets.py:dirs_add:presets",
    "presets.py:dirs_remove:presets",
    "presets.py:host_presets:presets",
    "presets.py:load:presets",
    "presets.py:remove:presets",
    "starts_01_names_history_gc.py:act:delete",
    "starts_01_names_history_gc.py:act:list",
    "starts_01_names_history_gc.py:act:stop",
    "starts_01_names_history_gc.py:check_free:liststatekind",
    "starts_01_names_history_gc.py:check_free:resume",
    "starts_01_names_history_gc.py:chosen_homes:list",
    "starts_01_names_history_gc.py:find:list",
    # (OK-offered, round R03: a damaged start's removal is asked first - damaged_end_asked)
    "starts_01_names_history_gc.py:rename:delete",
    "starts_01_names_history_gc.py:shell:delete",
    "starts_01_names_history_gc.py:shell:shell",
    "starts_01_names_history_gc.py:shell:stop",
    "starts_02_packs_list_commands.py:home_entry:list",
    "starts_02_packs_list_commands.py:main:gc",
    "starts_02_packs_list_commands.py:main:list",
}


def test_scan_no_new_plain_refusal_names_a_command():
    found = {f"{file}:{function}:{command}" for file in SLICE for function, command in plain_refusals(file)}
    assert found <= set(REVIEWED), "a new refusal names a command to copy - offer it (fixes.Missing, an asked " \
                                   f"step) or review it: {sorted(found - set(REVIEWED))}"


def calls_in(file, function):
    tree = ast.parse((ROOT / "sandbox" / file).read_text())
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == function)
    return {ast.unparse(n.func).split(".")[-1] for n in ast.walk(node) if isinstance(n, ast.Call)}


# The functions that only word a refusal whose fix their caller attaches: podman_failure's words go with
# podman_refusal's podman_fixes.
WORDS_ONLY = {"podman_failure"}


@pytest.mark.parametrize("file,pattern,helper", [
    # "check the host with: sandbox-ai doctor" (DOCTOR_HINT) only with the doctor's fix
    ("launcher_04_validate_telemetry_logins.py", r"check the host with: sandbox-ai doctor|DOCTOR_HINT",
     {"doctor_refusal", "doctor_fix", "podman_fixes", "Missing"}),
    ("launcher_08_pods_processes_bwrap.py", r"DOCTOR_HINT|sandbox-ai doctor", {"doctor_fix", "Missing"}),
    # "renamed to NEW: sandbox-ai COMMAND NEW" only after renamed_asked
    ("starts_01_names_history_gc.py", r"was renamed to .*: sandbox-ai", {"renamed_asked"}),
    # "start it: sandbox-ai board show" / "ready; start with" only with the start offered
    ("board_bundle.py", r"start it: sandbox-ai board show", {"next_offered"}),
    ("presets.py", r"ready; start with", {"next_offered"}),
    # "create one with: sandbox-ai wizard new" / "create a new one instead" only with it asked
    ("wizard.py", r"create one with: sandbox-ai wizard new", {"yes"}),
    ("wizard.py", r"create a new one instead", {"replaced_asked"}),
    ("wizard.py", r"sandbox-ai wizard new writes one", {"next_offered"}),
    # "restart it with the new mode: sandbox-ai mode" only where switch asks it (ask_restart)
    ("mode_cmd.py", r"only a restart changes its mode - sandbox-ai mode", {"ask_restart"}),
])
def test_scan_each_pattern_fixed_is_offered_where_it_is_said(file, pattern, helper):
    tree = ast.parse((ROOT / "sandbox" / file).read_text())
    for function in [n for n in tree.body if isinstance(n, ast.FunctionDef)]:
        text = ast.get_source_segment((ROOT / "sandbox" / file).read_text(), function) or ""
        body = text.split('"""', 2)[-1] if text.count('"""') >= 2 else text  # (its docstring may name it)
        if re.search(pattern, body) and function.name not in WORDS_ONLY:
            assert calls_in(file, function.name) & helper, f"{file}:{function.name} says {pattern!r} without " \
                                                          f"offering it ({sorted(helper)})"
