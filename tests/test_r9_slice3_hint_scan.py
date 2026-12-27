"""Dead-end round 9, slice 3: the kinds of next step it fixed (a DNS blocklist sync, the package guard's copy, a question
asked again, a decision forgotten, a stop by another command, a restart an older run needs) are done where they are
named - asked once on a terminal, --fix for scripts. Every other literal that names one of them, outside help and
docstrings, in a function that offers none, is listed below with why it stays a line; a new one fails here: offer it
(fixes.step_asked / step_offered / next_offered, restart_refusal, sync_offered, update_offered), or list it."""
import ast
from pathlib import Path
import re

SANDBOX = Path(__file__).resolve().parents[1] / "sandbox"
PATTERNS = {
    "dns-lists sync": re.compile(r"sandbox-ai dns-lists sync\b"),
    "packages update": re.compile(r"sandbox-ai packages update\b"),
    "packages sync --osv": re.compile(r"sandbox-ai packages sync --osv\b"),
    "approvals ask-again": re.compile(r"sandbox-ai approvals ask-again\b"),
    "approvals forget": re.compile(r"sandbox-ai approvals forget\b"),
    "use: stop": re.compile(r"\buse:? sandbox-ai (?:mcp )?stop\b"),
    "start it again with --": re.compile(r"start it again with (?:the )?--"),
}
# A function that offers the step itself (its body calls one of these).
OFFERS = ("step_asked(", "step_offered(", "next_offered(", "restart_refusal(", "restart_offered(", "sync_offered(",
          "update_offered(", "ask_again_offered(", "choice_asked(")

UNDO = "the undo of what was just done or kept - not a next step"
LATER = "for later (once a name exists, the next try): nothing to do now"
NOTE = "a note during a start that goes on (nothing waits for it)"
AGENT = "said to the agent in the sandbox, which cannot run sandbox-ai: its human does"
LISTING = "a listing's or a record's line: the app and the web have the button, the CLI's status command offers it"
CHOICE = "two or more ways, or a widening: the human's choice"
OTHER = "not this slice's file (round 9 slice 4: doctor; slice 6: the web): its own review"
ALLOWED = {
    "dns-lists sync": {
        ("dns_lists.py", "catalog_lines"): (1, "the catalog: which lists to tick is the human's choice"),
        ("dns_lists.py", "entry_status"): (2, LISTING),
        ("dns_lists.py", "start_notes"): (4, NOTE),
        ("doctor.py", "check_dns_lists"): (1, OTHER),
    },
    "packages update": {
        ("doctor.py", "check_packages"): (2, OTHER),
        ("packages.py", "no_copy_hint"): (3, NOTE + " and doctor's line"),
        ("packages.py", "refresh"): (1, "the daily update's own failure: it tries again by itself"),
        ("packages.py", "status_lines"): (5, LISTING),
        ("packages.py", "sync_lines"): (1, LISTING),
        ("packages.py", "update_command"): (2, "the installation's and the timer's step: no terminal, tried again"),
        ("safeguards.py", "from_package"): (1, OTHER + " (the record has Fix in the app)"),
        ("supply_chain.py", "offline_findings"): (1, OTHER + " (a finding's fix field)"),
        ("webui_03_api_settings_presets_images.py", "lowered_default"): (1, OTHER),
    },
    "packages sync --osv": {
        ("packages.py", "sync"): (5, "the refusal sync's caller offers (main: NotPublished); the others are a choice "
                                     "of trust (an old copy, another format, the clock, an older copy served again)"),
        ("packages.py", "sync_osv"): (1, "--shrink takes a build that looks cut: the human's choice of trust"),
    },
    "approvals ask-again": {
        ("approvals_02_answers_notifications.py", "close_missing"): (1, LATER),
        ("approvals_03_browser_guard_profiles_cli.py", "blocked_reason"): (2, LISTING),
        ("approvals_03_browser_guard_profiles_cli.py", "decide_again"): (2, LATER + "; or " + CHOICE),
        ("runtime_14_approvals_publish.py", "control"): (2, "the supervisor's refusal: approvals redecide offers it"),
        ("runtime_14_approvals_publish.py", "remembered"): (1, AGENT),
    },
    "approvals forget": {
        ("approvals_02_answers_notifications.py", "answer"): (1, UNDO),
        ("approvals_02_answers_notifications.py", "kept_text"): (2, UNDO),
        ("approvals_02_answers_notifications.py", "release_from_question"): (2, UNDO),
        ("approvals_03_browser_guard_profiles_cli.py", "decide_again"): (1, UNDO),
        ("keep.py", "offered_again"): (1, "why a release is not offered again (blocked always): the human's to lift"),
        ("runtime_01_terminal_shell_mcp.py", "decide_request"): (1, "a decision's reason in the log: " + UNDO),
    },
    "use: stop": {},
    "start it again with --": {
        ("net_01_runs_cut_orphans_resolve.py", "change_wildcards"): (1, CHOICE + " (the hosts one by one, or a restart "
                                                                              "with another --address-by-name)"),
        ("runtime_13_mode_killswitch_control.py", "change"): (1, "the supervisor's refusal of a run started with "
                                                                 "--no-proxy (no DNS stub): a restart without it is the "
                                                                 "human's"),
    },
}


def text_of(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
    return None


def hint_sites(root=None):
    """{pattern: {(file, function): [line numbers]}} of the literals that name a pattern's step, outside help and
    docstrings, in functions that offer none."""
    found = {}
    for path in sorted(Path(root or SANDBOX).glob("*.py")):
        source = path.read_text()
        tree = ast.parse(source)
        parent = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            text = None if isinstance(parent.get(node), ast.JoinedStr) else text_of(node)
            if not text:
                continue
            for name, pattern in PATTERNS.items():
                if not pattern.search(text):
                    continue
                skip, function, up = False, None, node
                while up in parent:
                    up = parent[up]
                    if isinstance(up, ast.keyword) and up.arg in ("help", "description", "epilog") or \
                            isinstance(up, ast.Expr) and up.value is node:
                        skip = True
                    if isinstance(up, (ast.FunctionDef, ast.AsyncFunctionDef)) and function is None:
                        function = up
                body = ast.get_source_segment(source, function) or "" if function else ""
                if skip or any(offer in body for offer in OFFERS):
                    continue
                found.setdefault(name, {}).setdefault((path.name, function.name if function else None),
                                                      []).append(node.lineno)
    return found


def test_every_such_line_is_offered_or_listed_with_its_reason():
    found = hint_sites()
    for name, allowed in ALLOWED.items():
        sites = found.get(name, {})
        unlisted = {key: lines for key, lines in sites.items() if key not in allowed}
        assert not unlisted, f"{name}: offer it where it is named, or list it with why: {unlisted}"
        grown = {key: (len(lines), allowed[key][0]) for key, lines in sites.items() if len(lines) != allowed[key][0]}
        assert not grown, f"{name}: more or fewer such lines than listed (found, listed): {grown}"
        gone = [key for key in allowed if key not in sites]
        assert not gone, f"{name}: listed but no longer there (take them off the list): {gone}"
        assert all(reason for _, reason in allowed.values())


def test_the_scan_sees_a_new_line_and_an_offer(tmp_path):
    (tmp_path / "new.py").write_text('def main(out=print):\n    out("not synced: sandbox-ai dns-lists sync")\n')
    (tmp_path / "offered.py").write_text('def main(out=print, fixes=None):\n    out("not synced: sandbox-ai dns-lists '
                                         'sync")\n    fixes.step_asked("sync them", ["sandbox-ai"])\n')
    (tmp_path / "help.py").write_text('def main():\n    """Then: sandbox-ai packages update."""\n')
    assert hint_sites(tmp_path) == {"dns-lists sync": {("new.py", "main"): [2]}}
