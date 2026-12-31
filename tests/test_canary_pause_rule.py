"""A sandbox a canary paused runs on only by the human's explicit answer (dead-end audit r5: T1, T2, T3; the rule is
fixes.canary_gate, and every path that thaws, resumes or restarts a start goes through it). End to end through
./sandbox-ai on a fake host (tests/live_fakes.py): a real session of qwen that runs, paused, its marker written as
canary.py writes it. Neither --fix nor a script thaws or restarts it; a terminal's "n" leaves it paused; the
explicit answers are the terminal's "y" and `sandbox-ai canaries resume NAME`. Stop and delete stay allowed, and the
human's own pause (an empty marker) is resumed as before."""
import json
from pathlib import Path
import re

import pytest

from live_fakes import Host

ROOT = Path(__file__).resolve().parents[1]
WHAT = "the canary aws-key was read by cat (pid 41)"


@pytest.fixture
def host(tmp_path):
    made = Host(tmp_path)
    made.add_image("localhost/qwen-sandbox:latest")
    return made


@pytest.fixture
def paused(host):
    """The session q1 of qwen, running and then paused by a canary: (host, env, its paused marker)."""
    from test_live_regressions import Relay, wait_for
    env = {"FAKE_PODMAN_RUN": "0:120"}
    directory = host.home / ".local/state/sandbox-ai/sessions/q1"
    start = host.popen("qwen", "--session", "q1", env=env)
    wait_for(lambda: any(call[:2] == ["pod", "create"] for call in host.calls()))
    relay = Relay(directory / "tmux/relay/attach.sock")
    _, err = start.communicate(timeout=120)
    assert start.returncode == 0, err
    wait_for(lambda: "q1" in host.run("net", "list", env=env).stdout)
    done = host.run("pause", "q1", env=env)
    assert done.returncode == 0, done.stderr
    marker = directory / "paused"
    marker.write_text(f"canary\n{WHAT}\n")  # (canary.py: Canaries.pause)
    yield host, env, marker
    host.run("stop", "q1", "--no-keep", env=env)
    relay.close()


def count(host, *words):
    return len([call for call in host.calls() if call[:len(words)] == list(words)])


def still_paused(host, env, marker, pods):
    """Nothing let it run on: the canary's marker is there, no pod was unpaused, none made anew."""
    assert marker.read_text().startswith("canary"), "the canary's marker is gone"
    assert count(host, "pod", "unpause") == 0, host.calls()[-6:]
    assert count(host, "pod", "create") == pods, "it was started again"
    row = [row for row in json.loads(host.run("list", "--json", env=env).stdout) if row.get("name") == "q1"]
    assert row and row[0]["state"] == "paused", row
    return True


def refusal(done):
    text = " ".join((done.stdout + done.stderr).split())
    assert done.returncode != 0, text[-800:]
    assert "paused by a canary" in text and "sandbox-ai canaries resume q1" in text, text[-1200:]
    assert "Traceback" not in text
    return text


# --- T2: resume ------------------------------------------------------------------------------------------------

def test_resume_without_a_terminal_is_refused_and_names_the_canary(paused):
    host, env, marker = paused
    pods = count(host, "pod", "create")
    text = refusal(host.run("resume", "q1", env=env))
    assert "resumed" not in text.replace("canaries resume", "") and still_paused(host, env, marker, pods)


def test_resume_on_a_terminal_names_the_canary_and_a_no_is_honoured(paused):
    from test_fixes_e2e import flat, on_terminal
    host, env, marker = paused
    pods = count(host, "pod", "create")
    status, said = on_terminal(host, "resume", "q1", answers=[("[y/N]", "n")], env=env)
    text = flat(said)
    assert status != 0 and "q1 is paused by a canary" in text and WHAT in text, said[-1500:]
    assert still_paused(host, env, marker, pods)


def test_resume_on_a_terminal_resumes_after_a_yes(paused):
    from test_fixes_e2e import flat, on_terminal
    host, env, marker = paused
    status, said = on_terminal(host, "resume", "q1", answers=[("[y/N]", "y")], env=env)
    assert status == 0 and "session q1 resumed" in flat(said), said[-1500:]
    assert not marker.exists() and count(host, "pod", "unpause") == 1


def test_resume_with_the_fix_flag_is_refused(paused):
    host, env, marker = paused
    pods = count(host, "pod", "create")
    refusal(host.run("resume", "q1", "--fix", env=env))
    assert still_paused(host, env, marker, pods)


# --- T1 (a): a restart by --fix, without a terminal ----------------------------------------------------------------

def test_a_restart_by_the_fix_flag_is_refused(paused):
    host, env, marker = paused
    pods = count(host, "pod", "create")
    text = refusal(host.run("resume", "q1", "--restart", "--fix", env=env))
    assert "stopping it" not in text and still_paused(host, env, marker, pods)


def test_a_restart_without_a_terminal_is_refused(paused):
    host, env, marker = paused
    pods = count(host, "pod", "create")
    text = refusal(host.run("resume", "q1", "--restart", env=env))
    assert "stopping it" not in text and still_paused(host, env, marker, pods)


RADARE2 = {"id": "hub:radare2", "name": "radare2", "title": "radare2 (r2mcp)", "kind": "oci",
           "description": "Reverse engineering with radare2. No network.",
           "image": "ghcr.io/c0decave/axross-mcp-radare2", "tag": "latest", "digest": "sha256:" + "42" * 32,
           "mounts": [{"target": "/work", "description": "The folder with the binaries", "required": True}],
           "network": "none"}


def add_server(host, env):
    """The MCP server radare2 of a catalog in a folder (nothing is read over the network), added for HOST's user."""
    catalogs = host.directory / "catalogs"
    for name, entries in (("axross-mcp-hub", [RADARE2]), ("sandbox-ai-mcp", [])):
        (catalogs / name).mkdir(parents=True)
        (catalogs / name / "catalog.json").write_text(json.dumps(
            {"schema": "axross-mcp-catalog", "version": 1, "entries": entries}))
    env["SANDBOX_AI_LOCAL_CATALOGS"] = str(catalogs)
    folder = host.directory / "samples"
    folder.mkdir()
    done = host.run("mcp", "add", "hub:radare2", "--no-pull", "--unsigned", "--mount", f"/work={folder}:ro", env=env)
    assert done.returncode == 0, done.stderr[-1500:]


def test_an_mcp_attach_restart_by_the_fix_flag_is_refused(paused):
    host, env, marker = paused
    add_server(host, env)
    pods = count(host, "pod", "create")
    text = refusal(host.run("mcp", "attach", "radare2", "q1", "--restart", "--fix", env=env))
    assert "stopping it" not in text and still_paused(host, env, marker, pods)


# --- T1 (b): on a terminal the question names the canary, and "n" is honoured ---------------------------------

def test_a_restart_on_a_terminal_asks_with_the_canary_named_and_honours_no(paused):
    from test_fixes_e2e import flat, on_terminal
    host, env, marker = paused
    pods = count(host, "pod", "create")
    status, said = on_terminal(host, "resume", "q1", "--restart", answers=[("[y/N]", "n")], env=env)
    text = flat(said)
    assert status != 0 and "q1 is paused by a canary" in text, said[-1500:]
    assert "stopping it" not in text and still_paused(host, env, marker, pods)
    assert len(re.findall(r"paused by a canary[^?]*\? \[y/N\]", text)) == 1, text  # (asked once)


def test_an_mcp_attach_restart_on_a_terminal_honours_no(paused):
    from test_fixes_e2e import flat, on_terminal
    host, env, marker = paused
    add_server(host, env)
    pods = count(host, "pod", "create")
    status, said = on_terminal(host, "mcp", "attach", "radare2", "q1", "--restart", answers=[("[y/N]", "n")], env=env)
    text = flat(said)
    assert status != 0 and "paused by a canary" in text, said[-1500:]
    assert "stopping it" not in text and still_paused(host, env, marker, pods)


# --- T1 (c): a live refusal's restart (fixes.restart_offered) ---------------------------------------------------

def restart_words(host):
    folder = host.directory / "more"
    folder.mkdir()
    return ["resume", "q1", "--restart", "--workspace", str(folder)]  # (workspaces.restart_words: a live refusal's)


def test_a_live_refusals_restart_by_the_fix_flag_never_restarts_it(paused, monkeypatch, capfd):
    """`workspace add NAME DIR --fix` and every other live action whose refusal only a new start lifts: the restart
    fixes.restart_offered runs (the real `sandbox-ai resume NAME --restart ...`) is refused for a canary's pause."""
    host, env, marker = paused
    pods = count(host, "pod", "create")
    fixes = load("fixes")
    for name, value in {**host.env, **env, fixes.FIX_ENV: "1"}.items():
        monkeypatch.setenv(name, value)
    status = fixes.restart_offered(None, words=restart_words(host), terminal=False)
    said = " ".join(capfd.readouterr().err.split())
    assert status not in (0, None) and "paused by a canary" in said and "canaries resume q1" in said, said[-1500:]
    assert "stopping it" not in said and still_paused(host, env, marker, pods)


def test_a_live_refusals_restart_on_a_terminal_names_the_canary_and_honours_no(paused):
    """The same restart on a terminal (what restart_offered runs there, typed): the canary is named, "n" stands."""
    from test_fixes_e2e import flat, on_terminal
    host, env, marker = paused
    pods = count(host, "pod", "create")
    status, said = on_terminal(host, *restart_words(host), answers=[("[y/N]", "n")], env=env)
    text = flat(said)
    assert status != 0 and "q1 is paused by a canary" in text and WHAT in text, said[-1500:]
    assert "stopping it" not in text and still_paused(host, env, marker, pods)


# --- the explicit answer without a terminal, and what stays allowed ----------------------------------------------

def test_canaries_resume_is_the_explicit_answer(paused):
    host, env, marker = paused
    done = host.run("canaries", "resume", "q1", env=env)
    assert done.returncode == 0, done.stderr[-1500:]
    assert not marker.exists() and count(host, "pod", "unpause") == 1, done.stdout + done.stderr
    row = [row for row in json.loads(host.run("list", "--json", env=env).stdout) if row.get("name") == "q1"]
    assert row[0]["state"] == "running" and not row[0].get("paused_by"), row


def test_stop_ends_a_canary_paused_sandbox(paused):
    host, env, marker = paused
    done = host.run("stop", "q1", env=env)
    assert done.returncode == 0, done.stderr[-1500:]
    row = [row for row in json.loads(host.run("list", "--json", "--all", env=env).stdout) if row.get("name") == "q1"]
    assert row and row[0]["state"] == "stopped", row


def test_the_humans_own_pause_is_resumed_as_before(paused):
    host, env, marker = paused
    marker.write_text("")
    done = host.run("resume", "q1", env=env)
    assert done.returncode == 0 and "session q1 resumed" in done.stderr, done.stderr[-1500:]
    assert not marker.exists()


def test_the_list_says_who_paused_it(paused):
    host, env, marker = paused
    row = [row for row in json.loads(host.run("list", "--json", env=env).stdout) if row.get("name") == "q1"][0]
    assert row["state"] == "paused" and row["paused_by"] == "canary" and row["canary"] == WHAT, row
    shown = host.run("list", env=env).stdout
    assert "paused by a canary" in shown, shown
    marker.write_text("")
    row = [row for row in json.loads(host.run("list", "--json", env=env).stdout) if row.get("name") == "q1"][0]
    assert row["state"] == "paused" and not row.get("paused_by") and not row.get("canary"), row


# --- T3: resume takes --fix as the fix flag, never as a start option to keep -----------------------------------

def test_resume_never_keeps_the_fix_flag_as_a_start_option(paused):
    host, env, marker = paused
    marker.write_text("")  # (the human's own pause)
    done = host.run("resume", "q1", "--fix", env=env)
    text = " ".join((done.stdout + done.stderr).split())
    assert done.returncode == 0 and "session q1 resumed" in text, text[-1500:]
    assert "kept for its later starts" not in text and "added at a start" not in text, text
    kept = json.loads((marker.parent / "session.json").read_text())["options"]
    assert "--fix" not in kept, kept


# --- the rule itself -----------------------------------------------------------------------------------------------

def load(name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"{name}_for_canary_rule", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_gate_asks_no_first_and_refuses_everything_but_the_humans_answer(tmp_path, monkeypatch):
    fixes = load("fixes")
    assert fixes.canary_gate(tmp_path, "web") is False  # (not paused)
    (tmp_path / "paused").write_text("")
    assert fixes.canary_gate(tmp_path, "web") is False  # (the human's own pause)
    (tmp_path / "paused").write_text(f"canary\n{WHAT}\n\x1b[31mmore\n")
    assert fixes.canary_said(tmp_path) == WHAT
    for environ in ({}, {fixes.FIX_ENV: "1"}):
        for name, value in environ.items():
            monkeypatch.setenv(name, value)
        with pytest.raises(ValueError) as refused:
            fixes.canary_gate(tmp_path, "web", terminal=False)
        assert refused.value.code == "canary-paused" and "sandbox-ai canaries resume web" in str(refused.value)
        assert refused.value.canary == WHAT
        asked = []
        for typed in ("", "n", "no", "x"):
            with pytest.raises(ValueError) as refused:
                fixes.canary_gate(tmp_path, "web", terminal=True, read=lambda prompt: asked.append(prompt) or typed)
            assert refused.value.code == "canary-paused"
        assert len(asked) == 4 and all("web is paused by a canary" in q and WHAT in q and "[y/N]" in q for q in asked)
        assert fixes.canary_gate(tmp_path, "web", terminal=True, read=lambda prompt: "y") is True
    assert fixes.canary_gate(tmp_path, "web", terminal=False, answered=True) is True


# Every place of the launcher that takes a pause away: the marker's unlink, a pod's unpause, SIGCONT. Each is either
# the gate's own path or one of the reviewed exceptions below; a new site fails here until it goes through the gate.
THAWS = re.compile(r'"paused"\)\.unlink|marker\.unlink|pod_freeze\(|"unpause"|SIGCONT')
REVIEWED = {
    # (file, function): why it may
    ("sessions_02_start_attach_resume_swap.py", "pod_freeze"): "the primitive itself",
    ("sessions_02_start_attach_resume_swap.py", "pause_locked"): "it freezes",
    ("sessions_02_start_attach_resume_swap.py", "thaw"): "THE session thaw: canary_gate unless it ends",
    ("sessions_01_records_launch_reap.py", "launch"): "a new start of a stopped session: resume_locked and "
                                                      "start_locked ask the gate before it",
    ("sessions_03_stop_delete_list_transfer_cli.py", "stop_orphaned"): "it has ended: stop is allowed",
    ("sessions_02_start_attach_resume_swap.py", "canary_answered"): "after the gate's yes, right before the launch "
                                                                    "(resume_locked, start_locked)",
    ("starts_01_names_history_gc.py", "pause_run"): "THE run thaw: canary_gate unless it ends",
    ("starts_01_names_history_gc.py", "canary_ended"): "canaries resume of a start that ended: through the gate",
    ("canary.py", "freeze"): "the canary's own pause, and its thaw after the human's answer to its question",
    ("canary.py", "resume"): "after the human's answer (the question, canaries resume)",
    ("runtime_02_mcp_seccomp_isolation.py", None): "inside the sandbox: a stop's signals to the agent's children",
    ("pid1.py", None): "inside the sandbox: the signals PID 1 passes on",
}


def thaw_sites():
    """(file, innermost function, line number, line) of every line of code - no comment, no docstring - that takes
    a pause away."""
    import ast
    found = []
    for path in sorted((ROOT / "sandbox").glob("*.py")):
        text = path.read_text()
        if not THAWS.search(text):
            continue
        tree = ast.parse(text)
        spans = [(node.lineno, node.end_lineno, node.name) for node in ast.walk(tree)
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        said = set()  # the lines of docstrings
        for node in ast.walk(tree):
            body = getattr(node, "body", None)
            if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and \
                    isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                said.update(range(body[0].lineno, body[0].end_lineno + 1))
        for number, line in enumerate(text.splitlines(), 1):
            if number in said or line.lstrip().startswith("#") or not THAWS.search(line.split("  # ")[0]):
                continue
            inside = [span for span in spans if span[0] <= number <= span[1]]
            found.append((path.name, max(inside)[2] if inside else None, number, line.strip()))
    return found


def test_no_site_takes_a_pause_away_beside_the_gate():
    unknown = [site for site in thaw_sites()
               if (site[0], site[1]) not in REVIEWED and (site[0], None) not in REVIEWED]
    assert not unknown, "a pause is taken away here without fixes.canary_gate (route it through sessions.thaw / " \
                        f"starts.pause_run, or review it in REVIEWED): {unknown}"


@pytest.mark.parametrize("file, function", [("sessions_02_start_attach_resume_swap.py", "thaw"),
                                            ("starts_01_names_history_gc.py", "pause_run")])
def test_the_thaws_go_through_the_gate(file, function):
    import ast
    tree = ast.parse((ROOT / "sandbox" / file).read_text())
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == function)
    body = ast.unparse(node)
    assert "canary_gate(" in body, body[:400]
    gate, first = body.index("canary_gate("), min(body.index(word) for word in ("pod_freeze(", "SIGCONT") if word in body)
    assert gate < first, "the gate comes before anything is thawed"


def test_a_start_again_after_it_ended_under_a_canarys_pause_asks_the_gate():
    """Its supervisor killed while a canary's pause was on it (the marker stays): resume and a start under its name
    begin it again only through the gate."""
    import ast
    text = (ROOT / "sandbox" / "sessions_02_start_attach_resume_swap.py").read_text()
    for function, before in (("resume_locked", "stop_orphaned("), ("start_locked", "launch(")):
        node = next(n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef) and n.name == function)
        body = ast.unparse(node)
        assert "canary_gate(" in body and body.index("canary_gate(") < body.rindex(before), function


def test_a_stopped_session_with_a_canarys_marker_is_not_started_again_by_a_script(paused):
    host, env, marker = paused
    assert host.run("stop", "q1", env=env).returncode == 0 and not marker.exists()
    marker.write_text(f"canary\n{WHAT}\n")  # (as a killed supervisor leaves it)
    pods = count(host, "pod", "create")
    text = refusal_of(host.run("resume", "q1", "--fix", env=env), "q1")
    assert count(host, "pod", "create") == pods and marker.exists(), text
    done = host.run("canaries", "resume", "q1", env=env)  # (the explicit answer: the pause off, nothing started)
    assert done.returncode == 0 and "has ended" in done.stdout, done.stdout + done.stderr
    assert not marker.exists() and count(host, "pod", "create") == pods


def refusal_of(done, name):
    text = " ".join((done.stdout + done.stderr).split())
    assert done.returncode != 0 and "paused by a canary" in text and f"sandbox-ai canaries resume {name}" in text, \
        text[-1200:]
    return text


def test_a_stop_for_a_restart_goes_through_the_gate():
    """sessions.stop(NAME, by=...) is the stop of every restart (resume --restart, mcp attach --restart, agents
    swap): with a reason it asks the gate; the human's `sandbox-ai stop` (no reason) ends it."""
    import ast
    text = (ROOT / "sandbox" / "sessions_03_stop_delete_list_transfer_cli.py").read_text()
    node = next(n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef) and n.name == "stop")
    assert "canary_gate(" in ast.unparse(node)


def test_a_move_of_a_canary_paused_session_is_refused(paused):
    """A move starts the session at the other end - a restart by another name: `session export NAME - --hold` (the
    relayed move's sending half, which keeps it paused for the other end) asks the gate before a byte is packed."""
    host, env, marker = paused
    pods = count(host, "pod", "create")
    done = host.run("session", "export", "q1", "-", "--hold", env=env)
    text = refusal(done)
    assert "move it" in text and still_paused(host, env, marker, pods)


# --- live round 6 (G1, G2): every site that starts, resumes, restarts, copies, duplicates, exports or imports ------

# (files, the call, what its function says BEFORE the call - the gate, or what asks it -, the reviewed exceptions)
RUNS_ON = [
    ("sessions_0*.py", r"(?<![A-Za-z_.])launch\(", ("canary_gate(",), {}),
    ("*.py", r"(?<![A-Za-z_])resume_locked\(", ("canary_gate(", "resume_asked("), {
        ("starts_01_names_history_gc.py", "canary_resume"): "`canaries resume`: the explicit answer itself",
        # (dead-end R12: shell restarts an ended sandbox)
        ("sessions_02_start_attach_resume_swap.py", "started_for_shell"): "relay_gone's, after the yes of resume_asked "
            "or agentless_asked: FIXES.resume_asked with the session's directory - a canary's pause is canary_gate's "
            "question there"}),
    ("sessions_0*.py", r"(?<![A-Za-z_])canary_answered\(", ("canary_gate(",), {}),
    ("*.py", r"canary_clear\(", ("canary_gate(",), {
        ("sessions_02_start_attach_resume_swap.py", "canary_answered"): "called after the gate's yes only (above)"}),
    ("*.py", r"si\(\)\.export(?:_stream)?\(", ('module("transfer_canary").gate(',), {}),
    ("*.py", r"(?<![A-Za-z_])start_there\(", ("not_started(",), {}),
    ("session_inspect.py", r"(?<![A-Za-z_.])export\(a\.name", (), {
        ("session_inspect.py", "cli_export"): "not reachable: `sandbox-ai session export` is session_state.run_export "
                                              "(sessions_03 routes it), which goes through export_state"}),
]


def calls(pattern, glob):
    import ast
    found = []
    for path in sorted((ROOT / "sandbox").glob(glob)):
        text = path.read_text()
        if not re.search(pattern, text):
            continue
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            inner = {child for sub in ast.walk(node) if sub is not node and isinstance(
                sub, (ast.FunctionDef, ast.AsyncFunctionDef)) for child in range(sub.lineno, sub.end_lineno + 1)}
            lines = text.splitlines()[node.lineno - 1:node.end_lineno]
            for offset, line in enumerate(lines):
                code = line.split("  # ")[0]
                if line.lstrip().startswith(("#", "def ")) or node.lineno + offset in inner or \
                        not re.search(pattern, code):
                    continue
                found.append((path.name, node.name, node.lineno + offset, "\n".join(lines[:offset + 1])))
    return found


@pytest.mark.parametrize("glob, pattern, before, reviewed", RUNS_ON, ids=[row[1][-22:] for row in RUNS_ON])
def test_every_site_that_lets_a_start_or_a_copy_run_on_asks_the_gate(glob, pattern, before, reviewed):
    sites = calls(pattern, glob)
    assert sites, f"the scanner found no site of {pattern}: it was renamed - name it here again"
    unknown = [(file, function, line) for file, function, line, above in sites
               if (file, function) not in reviewed and not any(word in above for word in before)]
    assert not unknown, f"a start runs on or is copied here without the gate before it ({before}): {unknown}"
    stale = [key for key in reviewed if key not in {(file, function) for file, function, _, _ in sites}]
    assert not stale, f"reviewed, but no such site any more: {stale}"


def test_an_import_keeps_the_mark_and_the_archive_carries_it():
    state = (ROOT / "sandbox" / "session_state.py").read_text()
    assert 'module("transfer_canary").arrive(s, key, parts, result)' in state
    assert 'return module("transfer_canary").marked(s, key, parts)' in state
    # (an import takes every version up to the newest - transfer_mcp's "along" since 2ef3e375a -, a marked one's too)
    assert 'if version > module("transfer_mcp").ARCHIVE_VERSION:' in state
    newest = int(re.search(r"^ARCHIVE_VERSION = (\d+)", (ROOT / "sandbox" / "transfer_mcp.py").read_text(), re.M)[1])
    marked = int(re.search(r"^MARKED_VERSION = (\d+)", (ROOT / "sandbox" / "transfer_canary.py").read_text(), re.M)[1])
    assert newest >= marked, "an archive with a canary's mark is one this version imports"
    assert "parts.get(\"canary\")" in (ROOT / "sandbox" / "session_inspect.py").read_text()


# --- live round 7 (H3): a copy asks the canary's one question, and never resumes what it copies -----------------

def test_inside_a_copy_no_question_and_no_fix_flag_resumes_the_start(tmp_path, monkeypatch):
    """fixes.copying (session export, duplicate, copy, move): resume_offered - the "resume it and go on with the
    change" of every read of a paused sandbox - is off; outside it asks as before."""
    import os
    fixes = load("fixes")
    asked, ran = [], []
    more = {"read": lambda prompt: asked.append(prompt) or "y", "terminal": True, "directory": tmp_path,
            "run_command": lambda command, terminal: ran.append(command) or (0, "")}
    for marker in (f"canary\n{WHAT}\n", ""):  # (a canary's pause, the human's own)
        (tmp_path / "paused").write_text(marker)
        for environ in ({}, {fixes.FIX_ENV: "1"}):
            for name, value in environ.items():
                monkeypatch.setenv(name, value)
            with fixes.copying():
                assert fixes.in_copy()
                assert fixes.resume_offered("web", "paused", "go on with the change", **more) is False
                assert fixes.resume_asked("web is paused", "go on", **{k: more[k] for k in ("read", "terminal",
                                                                                             "directory")}) is False
            monkeypatch.delenv(fixes.FIX_ENV, raising=False)
    assert not asked and not ran and not fixes.in_copy() and fixes.COPY_ENV not in os.environ
    # (a command the copy runs is another process: it asks as ever)
    assert not fixes.in_copy({fixes.COPY_ENV: str(os.getpid() + 1)})
    (tmp_path / "paused").write_text(f"canary\n{WHAT}\n")
    assert fixes.resume_offered("web", "paused", "go on with the change", **more) is True
    assert len(asked) == 1 and "paused by a canary" in asked[0] and ran == [["sandbox-ai", "canaries", "resume", "web"]]


def test_every_command_that_copies_a_start_never_asks_to_resume_it():
    """Every function that asks the copy's gate (transfer_canary.gate: export, duplicate, copy, move) runs inside
    fixes.copying (transfer_canary.copies): a new one without it fails here."""
    import ast
    text = (ROOT / "sandbox" / "session_state.py").read_text()
    gated = [node for node in ast.walk(ast.parse(text)) if isinstance(node, ast.FunctionDef)
             and 'module("transfer_canary").gate(' in "\n".join(text.splitlines()[node.lineno - 1:node.end_lineno])]
    assert {node.name for node in gated} >= {"export_state", "duplicate", "transfer"}, [node.name for node in gated]
    bare = [node.name for node in gated
            if not any("transfer_canary" in ast.unparse(d) and "copies" in ast.unparse(d) for d in node.decorator_list)]
    assert not bare, f"a copy that could ask to resume its source (decorate it: transfer_canary.copies): {bare}"
    fixes = (ROOT / "sandbox" / "fixes.py").read_text()
    node = next(n for n in ast.walk(ast.parse(fixes)) if isinstance(n, ast.FunctionDef) and n.name == "resume_asked")
    body = ast.unparse(node)
    assert body.index("in_copy()") < body.index("paused_by_canary("), "asked before anything else"
    node = next(n for n in ast.walk(ast.parse(fixes)) if isinstance(n, ast.FunctionDef) and n.name == "resume_offered")
    assert ast.unparse(node).index("resume_asked(") < ast.unparse(node).index("run_one"), "nothing runs before it"


def run_directory(host, name="q1"):
    for path in [*host.runtime.rglob("run.json"), *host.directory.rglob("run.json")]:
        record = json.loads(path.read_text())
        if record.get("start") == name:
            return path.parent
    raise AssertionError("no run of " + name)


@pytest.mark.parametrize("words", [("session", "duplicate", "q1", "q2"), ("session", "export", "q1", "{archive}")],
                         ids=["duplicate", "export"])
def test_a_copy_on_a_terminal_asks_once_and_leaves_the_source_paused(paused, tmp_path, words):
    """Live on a macOS host: after the canary's "copy it" a second question came - "resume it and go on with the
    change now?" - whose yes resumed the source and left the copy unmarked. There the run's supervisor is asked
    through the start's paused file (net.ask, podman machine); here the run's own paused file stands in for that."""
    from test_fixes_e2e import flat, on_terminal
    host, env, marker = paused
    (run_directory(host) / "paused").write_text("")
    pods = count(host, "pod", "create")
    archive = tmp_path / "q1.tar.gz"
    words = [word.format(archive=archive) for word in words]
    status, said = on_terminal(host, *words, answers=[("[y/N]", "y"), ("[y/N]", "y"), ("[Y/n]", "y")], env=env)
    text = flat(said)
    assert status == 0 and "copy it" in text, said[-2000:]
    assert "go on with the change" not in text and text.count("[y/N]") == 1 and "[Y/n]" not in text, said[-2000:]
    assert marker.read_text().startswith("canary") and count(host, "pod", "unpause") == 0, "the source was resumed"
    assert count(host, "pod", "create") == pods
    if words[1] == "duplicate":
        row = [row for row in json.loads(host.run("list", "--all", "--json", env=env).stdout) if row.get("name") == "q2"]
        assert row and row[0]["state"] == "stopped" and row[0]["paused_by"] == "canary", row
    else:
        import tarfile
        with tarfile.open(archive) as tar:
            member = next(m for m in tar.getmembers() if m.name.endswith("/manifest.json"))
            assert json.loads(tar.extractfile(member).read())["parts"]["canary"]["said"] == WHAT


def test_the_primary_password_asked_for_a_host_names_that_host(monkeypatch):
    """Live round 7, low 6: `Primary password (sandbox-ai secrets, not shown):` for a host's store, typed at another
    machine - whose own store has another password. Through `hosts run HOST -- ...` it names the host."""
    store = load("secret_store")
    monkeypatch.delenv("SANDBOX_AI_VIA_HOST", raising=False)
    assert store.password_prompt() == "Primary password (sandbox-ai secrets, not shown): "
    monkeypatch.setenv("SANDBOX_AI_VIA_HOST", "mac")
    assert store.password_prompt() == "Primary password on mac (sandbox-ai secrets, not shown): "
    monkeypatch.setenv("SANDBOX_AI_VIA_HOST", "x\x1b[31m y")  # (a name is a name: nothing else is printed)
    assert store.password_prompt() == "Primary password (sandbox-ai secrets, not shown): "
    asked = []
    monkeypatch.setenv("SANDBOX_AI_VIA_HOST", "mac")
    monkeypatch.setattr(store, "ask_hidden", lambda prompt: asked.append(prompt) or "")
    with pytest.raises(Exception):  # noqa: B017, PT011 - not unlocked (Enter alone): its own refusal
        store.ask_unlock(None)
    assert asked == ["Primary password on mac (sandbox-ai secrets, not shown): "], asked
    assert load("via_host").ENV == "SANDBOX_AI_VIA_HOST"
