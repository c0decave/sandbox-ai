"""`sandbox-ai prompts` (list, show, save, edit, delete, copy, export, import, agents) through its own main(), the real store in
a temporary configuration folder, and as the dispatcher runs it (./sandbox-ai prompts ...) with the built-in templates."""
import importlib.util
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("prompts_cli_test", ROOT / "sandbox" / "prompts.py")
P = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(P)


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def run(*argv, stdin=None):
    lines = []
    if stdin is not None:
        sys.stdin = io.TextIOWrapper(io.BytesIO(stdin.encode()))
    try:
        status = P.main(list(argv), out=lines.append)
    finally:
        sys.stdin = sys.__stdin__
    return status, "\n".join(lines)


def test_list_shows_the_templates_first_and_json_has_no_text(capsys):
    status, out = run("list")
    # (REPLACES only once a prompt replaces an agent's own: no column of dashes - cli review R2 2026-12-30)
    assert status == 0 and out.splitlines()[0].split()[:3] == ["NAME", "KIND", "FROM"]
    assert "Code review" in out and "built-in" in out
    status, out = run("list", "--kind", "task", "-j")
    rows = json.loads(out)
    assert all(row["kind"] == "task" for row in rows) and "text" not in rows[0] and rows[0]["builtin"] is True


def test_save_with_a_text_then_show_list_and_delete():
    status, out = run("save", "House rules", "--kind", "instructions", "--description", "Mine.", "--text", "Be brief.",
                      "--replaces-builtin")
    assert status == 0 and "kept House rules" in out
    status, out = run("show", "house-rules")
    assert "House rules  (instructions, replaces the built-in prompt; yours)" in out and out.endswith("Be brief.")
    status, out = run("list", "-j")
    assert [row for row in json.loads(out) if row["name"] == "House rules"][0]["replace"] is True
    assert run("delete", "House rules") == (0, "deleted House rules")
    assert run("show", "House rules")[0] == 1


def test_save_reads_the_text_from_a_file_or_standard_input_and_refuses_what_is_no_prompt(tmp_path, capsys):
    source = tmp_path / "t.md"
    source.write_text("From a file.\n")
    assert run("save", "One", "--file", str(source), "--kind", "task")[0] == 0
    assert P.find("One")["text"] == "From a file." and P.find("One")["kind"] == "task"
    assert run("save", "Two", "--kind", "task", stdin="From stdin.\n")[0] == 0 and P.find("Two")["text"] == "From stdin."
    assert run("save", "Three", "--text", "x\x1b[2Jy")[0] == 1
    assert "no control, format or invisible" in capsys.readouterr().err
    assert run("save", "One", "--text", "again")[0] == 1  # (kept already: --force)
    assert "is kept already" in capsys.readouterr().err
    assert run("save", "One", "--text", "again", "--force")[0] == 0 and P.find("One")["text"] == "again"
    assert run("save", "Code review", "--text", "x")[0] == 1
    assert "built-in prompt (read-only)" in capsys.readouterr().err


def test_save_from_a_template_adapts_it_under_another_name():
    assert run("save", "Strict review", "--from", "Code review", "--replaces-builtin")[0] == 0
    adapted, original = P.find("Strict review"), P.find("Code review")
    assert adapted["text"] == original["text"] and adapted["replace"] is True and not adapted["builtin"]
    assert run("save", "Pentest tasks", "--from", "Code review task", "--description", "Mine.")[0] == 0
    assert P.find("Pentest tasks")["kind"] == "task" and P.find("Pentest tasks")["replace"] is False


def test_show_with_an_agent_says_where_it_reads_it_appended_or_replaced():
    run("save", "Rep", "--text", "T.", "--replaces-builtin")
    status, out = run("show", "Rep", "--agent", "claude")
    assert "claude: replaces the agent's built-in prompt: --system-prompt" in out
    status, out = run("show", "Rep", "--agent", "goose", "-j")
    effect = json.loads(out)["agent"]
    assert effect["mode"] == "appended" and effect["asked"] and "goose cannot" in effect["text"]
    assert effect["replace"]["mode"] == "none"
    status, out = run("show", "Code review task", "--agent", "codex")
    assert "first message" in out
    assert run("show", "Rep", "--agent", "nothing")[0] == 1


def test_copy_export_and_import_round_trip_as_md_files(tmp_path, capsys):
    assert run("copy", "Security audit", "My audit")[0] == 0
    target = tmp_path / "audit.md"
    assert run("export", "My audit", str(target))[0] == 0
    assert target.read_text().startswith("---\nname: My audit\n")
    assert run("export", "My audit", str(target))[0] == 1  # (it must not exist)
    run("delete", "My audit")
    status, out = run("import", str(target))
    assert (status, out) == (0, "kept My audit")
    assert run("import", str(target))[0] == 1 and "is kept already" in capsys.readouterr().err
    assert run("import", str(target), "--name", "Audit two")[0] == 0 and P.find("Audit two")
    assert run("import", str(target), "--force")[0] == 0


def test_an_import_of_a_bad_file_keeps_nothing_and_says_why(tmp_path, capsys):
    bad = tmp_path / "bad.md"
    bad.write_text("---\nname: Bad\nkind: instructions\nreplace: true\nreplace: false\n---\nx\n")
    assert run("import", str(bad))[0] == 1 and "written twice" in capsys.readouterr().err
    assert P.saved() == []


def test_edit_changes_a_prompt_through_the_editor_and_refuses_a_template(tmp_path, monkeypatch, capsys):
    run("save", "Edited", "--text", "Before.")
    editor = tmp_path / "ed.sh"
    editor.write_text("#!/bin/sh\nsed -i 's/Before/After/' \"$1\"\n")
    editor.chmod(0o700)
    monkeypatch.setenv("VISUAL", str(editor))
    assert run("edit", "Edited") == (0, "kept Edited") and P.find("Edited")["text"] == "After."
    assert run("edit", "Code review")[0] == 1 and "built-in prompt (read-only)" in capsys.readouterr().err
    rename = tmp_path / "rename.sh"
    rename.write_text("#!/bin/sh\nsed -i 's/^name: Edited/name: Other/' \"$1\"\n")
    rename.chmod(0o700)
    monkeypatch.setenv("VISUAL", str(rename))
    assert run("edit", "Edited")[0] == 1 and "prompts copy" in capsys.readouterr().err
    failing = tmp_path / "fail.sh"
    failing.write_text("#!/bin/sh\nexit 3\n")
    failing.chmod(0o700)
    monkeypatch.setenv("VISUAL", str(failing))
    assert run("edit", "Edited")[0] == 1 and P.find("Edited")["text"] == "After."


def test_agents_lists_every_agent_with_how_it_replaces_or_why_it_cannot():
    status, out = run("agents", "-j")
    rows = {row["agent"]: row for row in json.loads(out)}
    assert len(rows) == 15 and rows["claude"]["mode"] == "full" and rows["goose"]["mode"] == "none" and rows["goose"]["why"]
    status, out = run("agents")
    assert out.splitlines()[0].split()[:2] == ["AGENT", "REPLACE"]


def test_the_dispatcher_runs_it_and_the_help_names_the_command(tmp_path):
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "config"), "HOME": str(tmp_path), "NO_COLOR": "1"}
    done = subprocess.run([str(ROOT / "sandbox-ai"), "prompts", "list", "--kind", "instructions"], env=env,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and "Security audit" in done.stdout and "Security audit task" not in done.stdout
    helped = subprocess.run([str(ROOT / "sandbox-ai"), "--help"], env=env, capture_output=True, text=True, timeout=60)
    assert "prompts" in helped.stdout and "The prompt library" in helped.stdout
