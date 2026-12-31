"""Every line a command prints that names its next step as a command to copy ("build it: sandbox-ai ...", "start
with: ...", "check it with: ...") either runs that step itself - asked once on a terminal (fixes.next_offered) or by
a flag for scripts - or is listed below with why it stays a line (user 2026-12-26: "warum gibt es nicht einen
befehl der das direkt macht??"). A new such line in a function not listed fails here: offer the step, or list it
with its reason. Refusals (raise) are the dead-end class of their own: their fixes go through fixes/offer_fixes."""
import ast
from collections import Counter
from pathlib import Path
import re

SANDBOX = Path(__file__).resolve().parents[1] / "sandbox"
PHRASE = re.compile(r"(?i)\b(?:build it(?: with)?:?|start (?:it )?with:?|then run:?|run:|use:|next:|change it with:?"
                    r"|with:)\s*`?sandbox-ai\b")
# A call that offers the step a line names (asked once on a terminal and run here), right after that line.
OFFERS = ("next_offered(", "built_and_started(", "talk_offered(", "fix_there(", "update_offered(", "on_terminal()")

# (file, function or None for a module's table): (how many such lines, why they stay lines)
EMPTY = "an empty list's way to add the first: it needs the human's own values (NAME, URL, SECRET ...)"
LATER = "a way for later, said with what was done - not the next step of this command"
ENDED = "why a run ended or what ended with it: whether to continue it is the human's"
CHOICE = "two or more ways (or a removal): the human's choice - next_offered's default yes is not for that"
NOTE = "a note during a start that goes on (nothing waits for it); the pages show it with their own buttons"
AGENT = "said to the agent in the sandbox, which cannot run sandbox-ai: its human does"
NO_TERMINAL = "the branch without a terminal: the one with a terminal above does it"
ALLOWED = {
    ("agents_live.py", "add_companion"): (1, LATER),
    ("approvals_02_answers_notifications.py", "desktop_question"): (1, "a notification's way to read it in full"),
    ("checkpoints.py", "restore_main"): (1, "the undo of what was just done - not a next step"),
    ("completion.py", None): (1, "a shell completion's description"),
    ("endcause.py", None): (7, ENDED),  # (crash: its supervisor crashed, 0.2.91)
    ("fixes.py", None): (1, "the refusal's words it recognises, to offer that fix itself (setup_token_fix, R15)"),
    ("fixes.py", "canary_refusal"): (1, "the canary's refusal: its resume is the human's after looking (canary_gate)"),
    ("git_logins.py", "run_command"): (1, EMPTY),
    ("hostkits.py", "render"): (1, "a listing: what to import is the human's choice of KIT and IDs"),
    ("hostkits.py", "skill_files"): (1, "a comment written into a skill's file"),
    ("hosts_02_install_cli.py", "cli"): (2, NO_TERMINAL + "; or an empty list (" + EMPTY + ")"),
    ("identities.py", "run_command"): (1, EMPTY),
    ("images.py", "containerfile"): (1, "a comment written into a generated Containerfile"),
    ("images.py", "resolve"): (1, "a refusal with its variant (error.variant): images extend asks and creates it"),
    ("kitctl.py", "read_only_reason"): (1, "a refusal's text (a kit that is not there)"),
    ("kitctl.py", "use_hint"): (1, LATER),
    ("kitctl.py", "cmd_new"): (2, "a new kit is empty: it is filled first (FOLDER, SKILL are the human's)"),
    ("kitctl.py", "cmd_add_skill"): (1, "for a run of the human's choice (START)"),
    ("kitctl.py", "render"): (3, "a listing of kits (and the key a kit needs: its secret is the human's)"),
    ("kitctl.py", "render_list"): (2, EMPTY),
    ("kitctl.py", "cmd_add_marketplace"): (1, "which PLUGIN of it is the human's"),
    ("launcher_02_args_network_git.py", "project_way_out"): (1, "trusting a project file is the human's after reading it"),
    ("launcher_02_args_network_git.py", "load_project_config"): (1, CHOICE),
    ("launcher_03_fixes_mcp_checks.py", "problems"): (1, "a check's report: doctor is offered by the start's fix plan"),
    ("launcher_04_validate_telemetry_logins.py", None): (1, "DOCTOR_HINT, the doctor's words: doctor_fix offers it with them"),
    ("launcher_06_guards_spend_intro.py", "plugin_hook_notes"): (1, NOTE),
    ("launcher_07_limits_traffic_environment.py", "opencode2_plugins"): (1, NOTE),
    ("launcher_07_limits_traffic_environment.py", "codex_plugins"): (1, NOTE),
    ("launcher_07_limits_traffic_environment.py", "kit_hook_notes"): (1, NOTE),
    ("launcher_09_manifests_presets_errors.py", "check_mcp_name"): (1, "a refusal's text (a name that is not a server)"),
    ("launcher_09_manifests_presets_errors.py", "launch_once"): (1, ENDED + "; " + CHOICE),
    ("llm_02_params_profiles_models.py", "start_context"): (1, NOTE),
    ("llm_03_agents_relay_config.py", "recommend"): (1, EMPTY),
    ("llm_04_harness_files_cli.py", "show_status"): (1, EMPTY),
    ("llm_04_harness_files_cli.py", "add"): (1, NO_TERMINAL + " (secret_offered keeps it)"),
    ("llm_04_harness_files_cli.py", "main"): (1, EMPTY),  # (R10: llm detect adds what it found)
    ("llm_share.py", "host_leaving"): (1, "on another host, which shared it: the human's choice there"),
    ("net_01_runs_cut_orphans_resolve.py", None): (6, ENDED),  # r9: 3 had nothing to take back
    ("net_01_runs_cut_orphans_resolve.py", "cut_runs"): (1, "the cut holds as asked: lifting it is the human's"),
    ("packages.py", "status_lines"): (1, "the package guard's own (packages.py: not this round's)"),
    ("plugins.py", "sync"): (1, "a listing to look at"),
    ("presets.py", "dirs_main"): (1, EMPTY),
    # (check's "keep it with: sandbox-ai secrets set NAME": secret_offered asked it on a terminal before - CLI tables C)
    ("publish_logins.py", "run_command"): (3, EMPTY + " (list, check); " + NO_TERMINAL + " (secret_offered keeps it)"),
    ("privacy.py", "check_after_run"): (1, "findings to fix first: checking again comes after the human's fix"),
    ("runtime_03_nested_logging.py", "start_audio"): (1, NOTE + " (images recipe builds and offers the start)"),
    ("runtime_04_proxy_memory_tls.py", "agent_end_note"): (1, ENDED),
    ("runtime_14_approvals_publish.py", "waiting_why"): (1, AGENT),
    ("runtime_14_approvals_publish.py", "remembered"): (1, AGENT),
    ("sessions_02_start_attach_resume_swap.py", "busy_text"): (3, "a refusal's text (a session that is not free)"),
    ("sessions_02_start_attach_resume_swap.py", "restart_failed"): (1, "that start failed: why comes first"),
    ("sessions_03_stop_delete_list_transfer_cli.py", "list_sessions"): (1, EMPTY),
    ("sessions_03_stop_delete_list_transfer_cli.py", "stop_orphaned"): (1, ENDED),
    ("starts_02_packs_list_commands.py", "show_gc"): (1, "left alone on purpose: gc ends nothing that runs"),
    ("starts_02_packs_list_commands.py", "show"): (2, "a start's details: what to do with it is the human's"),
    ("team.py", "from_session"): (1, "which AGENT joins is the human's"),
    ("team.py", "leftover_removed"): (1, "the refusal's words it knows, to offer that removal itself"),
    ("team.py", "start_existing"): (1, CHOICE),
    # (the unnamed login's line and a named login's, --name NAME: auth review R3)
    ("team.py", "logins_first"): (2, NO_TERMINAL + ": a login is the human's, in its own terminal"),
    ("team.py", "start"): (2, CHOICE),
    ("team.py", "main"): (2, EMPTY + "; " + CHOICE),
    ("toolchains.py", "refuse_live"): (1, "a refusal with its restart (error.restart): the callers offer it"),
    ("toolchains.py", "detach"): (1, "a refusal with its restart (error.restart): the callers offer it"),
    ("vpn_01_profiles_tunnels_checks_container.py", "load_profile"): (1, "a refusal's text (a profile that is not there)"),
    ("vpn_03_mcp_servers_command.py", "list_command"): (1, EMPTY),
    ("webui_01_users_pages_checks.py", None): (1, "the pattern that reads detach's refusal, to offer its restart"),
    ("wizard.py", "ask_new_kits"): (2, LATER),
    ("wizard.py", "ask_secret_name"): (1, "a question's hint while the human types"),
    ("wizard.py", "run"): (1, EMPTY),
}


def text_of(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
    return None


def offered_after(source, node, within=6):
    """The step is offered right after its line: a call of OFFERS in the next WITHIN lines, before a return."""
    for line in source.splitlines()[node.lineno - 1:(node.end_lineno or node.lineno) + within]:
        if any(word in line for word in OFFERS):
            return True
        if line.strip().startswith(("return", "raise")):
            return False
    return False


def next_step_lines():
    """{(file, function): [line numbers]} of the lines that name a next step to copy, outside refusals, help and
    docstrings, where it is not offered right after."""
    found = {}
    for path in sorted(SANDBOX.glob("*.py")):
        source = path.read_text()
        tree = ast.parse(source)
        parent = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if isinstance(parent.get(node), ast.JoinedStr) or not PHRASE.search(text_of(node) or ""):
                continue
            skip, function, up = False, None, node
            while up in parent:
                up = parent[up]
                if isinstance(up, ast.keyword) and up.arg in ("help", "description", "epilog") or \
                        isinstance(up, ast.Raise) or isinstance(up, ast.Expr) and up.value is node:
                    skip = True
                if isinstance(up, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    function = function or up
            if skip or offered_after(source, node):
                continue
            found.setdefault((path.name, function.name if function else None), []).append(node.lineno)
    return found


def test_every_next_step_line_is_offered_or_listed_with_its_reason():
    found = next_step_lines()
    unlisted = {key: lines for key, lines in found.items() if key not in ALLOWED}
    assert not unlisted, ("lines that name a next step to copy: offer it (fixes.next_offered) or list it with why: "
                          f"{unlisted}")
    grown = {key: (len(lines), ALLOWED[key][0]) for key, lines in found.items() if len(lines) != ALLOWED[key][0]}
    assert not grown, f"a listed function has more or fewer such lines than listed (found, listed): {grown}"
    gone = [key for key in ALLOWED if key not in found]
    assert not gone, f"listed but no longer there (take them off the list): {gone}"
    assert all(reason for _, reason in ALLOWED.values())


def test_the_scan_sees_a_new_line_to_copy(tmp_path, monkeypatch):
    (tmp_path / "new_command.py").write_text('def main(out=print):\n    out("done; start it with: sandbox-ai claude")\n')
    (tmp_path / "offered.py").write_text('def main(out=print, fixes=None):\n    out("done; start it with: sandbox-ai '
                                         'claude")\n    fixes.next_offered("start it", ["sandbox-ai", "claude"])\n')
    monkeypatch.setattr(__import__(__name__), "SANDBOX", tmp_path)
    assert next_step_lines() == {("new_command.py", "main"): [2]}
    assert Counter(PHRASE.search(t) is not None for t in ("build it: sandbox-ai build x", "then run: sandbox-ai y",
                                                          "use: sandbox-ai stop z", "nothing to do")) == {True: 3,
                                                                                                         False: 1}
