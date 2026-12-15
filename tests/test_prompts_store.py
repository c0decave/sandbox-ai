"""The prompt library's store (sandbox/prompts.py): the strict file format, the built-in templates, the user's own prompts
(user-only permissions), import and export, and what a name or a file resolves to for --instructions and --prompt."""
import importlib.util
import os
import stat
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location("prompts_store_test", ROOT / "sandbox" / "prompts.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


P = load()


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path / "config" / "sandbox-ai" / "prompts"


def doc(**fields):
    return {"name": "Mine", "kind": "instructions", "text": "Be brief.", **fields}


# --- the format ---------------------------------------------------------------------------------------------------------

def test_a_prompt_is_front_matter_and_text_and_reads_back_as_it_was_written():
    text = P.render(doc(description="Short answers.", replace=True))
    assert text == "---\nname: Mine\ndescription: Short answers.\nkind: instructions\nreplace: true\n---\nBe brief.\n"
    assert P.parse(text.encode()) == {"name": "Mine", "description": "Short answers.", "kind": "instructions",
                                      "replace": True, "text": "Be brief."}


def test_a_task_has_no_replace_and_cannot_ask_for_it():
    assert "replace" not in P.render(doc(kind="task"))
    with pytest.raises(ValueError, match="replace goes with instructions"):
        P.check(doc(kind="task", replace=True))
    with pytest.raises(ValueError, match="replace goes with instructions"):
        P.parse(b"---\nname: T\nkind: task\nreplace: true\n---\nGo\n")


@pytest.mark.parametrize("data, why", [
    (b"name: x\nkind: task\n\ntext", "starts with a --- line"),
    (b"---\nname: x\nkind: task\ntext", "no closing"),
    (b"---\nname: x\n---\ntext", "no kind"),
    (b"---\nkind: task\n---\ntext", "no name"),
    (b"---\nname: x\nkind: task\nname: y\n---\ntext", "written twice"),
    (b"---\nname: x\nkind: task\nrun: rm -rf /\n---\ntext", "none of name"),
    (b"---\nname: x\nkind: poem\n---\ntext", "kind is instructions or task"),
    (b"---\nname: x\nkind: instructions\nreplace: yes\n---\ntext", "true or false"),
    (b"---\nname: x\nkind: task\n---\n\n", "empty"),
    (b"---\nname: ../x\nkind: task\n---\ntext", "name"),
    (b"---\nname: x\nkind: task\n---\n" + b"a" * (P.TEXT_LIMIT + 1), "at most 32 KiB"),
    (b"\xff\xfe", "no text"),
])
def test_a_file_that_is_no_prompt_is_refused_with_the_reason(data, why):
    with pytest.raises(ValueError, match=why):
        P.parse(data, "f.md")


@pytest.mark.parametrize("char", ["\x00", "\x1b", "\u202e", "\u200b", "\U000e0041", "\ufeff", "\x7f"])
def test_no_control_invisible_or_bidi_character_is_a_prompts_text(char):
    with pytest.raises(ValueError, match="no control, format or invisible"):
        P.check(doc(text=f"look {char} here"))


def test_newlines_tabs_and_emoji_joiners_are_text_and_crlf_is_one_newline():
    text = P.check(doc(text="a\r\n\tb\r\n\U0001f468\u200d\U0001f469 c"))["text"]
    assert text == "a\n\tb\n\U0001f468\u200d\U0001f469 c"


def test_a_text_that_is_nothing_is_not_a_prompt_and_the_description_is_one_line():
    for text in ("", "  \n\n"):
        with pytest.raises(ValueError, match="empty"):
            P.check(doc(text=text))
    with pytest.raises(ValueError, match="description"):
        P.check(doc(description="a\nb"))


def test_nothing_in_a_file_is_executed_a_shell_line_or_a_template_is_text():
    kept = P.parse(b"---\nname: x\nkind: instructions\n---\n$(touch /tmp/never) {{name}} `id` {file:/etc/passwd}\n")
    assert kept["text"] == "$(touch /tmp/never) {{name}} `id` {file:/etc/passwd}"


# --- the built-in templates ---------------------------------------------------------------------------------------------

def test_the_persistent_assessment_review_is_a_template_of_instructions():
    """The user's evidence-first review prompt (2026-12-15) is a built-in to choose for any agent and model (a local GLM
    through an --llm server too): instructions only, appended, word for word as given."""
    entry = P.find("Persistent assessment review")
    assert entry["builtin"] and entry["kind"] == "instructions" and not entry["replace"]
    text = entry["text"]
    assert text.startswith("You are a persistent assessment review agent.\nYour objective is evidence-based completion")
    for line in ("- Maintain a persistent task ledger outside the conversation.",
                 "- Never equate missing evidence with a negative result.",
                 "- Require human approval for active testing beyond preapproved boundaries.",
                 "- Do not claim exhaustive coverage of unknown possibilities."):
        assert line in text.splitlines()
    assert text.endswith("Do not mark the assessment complete solely because you have generated a report.")


def test_the_templates_are_read_only_checked_and_of_both_kinds():
    found = P.builtins()
    names = [entry["name"] for entry in found]
    assert {"Code review", "Security audit", "Pentest assessment", "Refactoring", "Documentation"} <= set(names)
    assert {"instructions", "task"} == {entry["kind"] for entry in found}
    assert all(entry["builtin"] and P.check(entry) for entry in found)
    assert len({entry["id"] for entry in found}) == len(found)
    for entry in found:
        assert 80 < len(entry["text"]) < 1500 and not entry["replace"]
        assert P.parse(P.render(entry).encode())["text"] == entry["text"]


def test_a_template_cannot_be_saved_over_or_deleted_only_copied():
    with pytest.raises(ValueError, match="built-in prompt .read-only."):
        P.save(doc(name="Code review"))
    with pytest.raises(ValueError, match="built-in prompt .read-only.: it cannot be deleted"):
        P.delete("Code review")
    path = P.copy("Code review", "My review")
    assert P.find("my review")["text"] == P.find("code review")["text"] and path.name == "my-review.md"
    assert not P.find("My review")["builtin"]


# --- the user's own -----------------------------------------------------------------------------------------------------

def test_a_saved_prompt_is_a_user_only_file_in_a_user_only_folder(config):
    path = P.save(doc(name="Be brief (short)", description="Short."))
    assert path == config / "be-brief-short.md"
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600 and stat.S_IMODE(os.stat(config).st_mode) == 0o700
    assert P.saved()[0]["name"] == "Be brief (short)" and P.find("be-brief-short")["id"] == "be-brief-short"


def test_saving_again_replaces_unless_asked_not_to_and_the_limit_holds(config):
    P.save(doc())
    P.save(doc(text="Other."))
    assert P.find("Mine")["text"] == "Other."
    with pytest.raises(ValueError, match="is kept already"):
        P.save(doc(text="Third."), replace=False)
    assert P.find("Mine")["text"] == "Other."
    assert not [p for p in config.iterdir() if p.name.startswith(".prompt-")]  # (no temporary file is left)


def test_delete_removes_one_and_an_unknown_name_says_what_is_known(config):
    P.save(doc())
    assert P.delete("mine") == "Mine" and P.saved() == []
    with pytest.raises(ValueError, match="no prompt 'mine'.*Code review"):
        P.delete("mine")


def test_a_broken_file_in_the_folder_is_left_out_and_reported_never_executed(config):
    P.save(doc())
    (config / "broken.md").write_text("no front matter here")
    (config / "script.sh").write_text("#!/bin/sh\ntouch /tmp/never\n")
    assert [entry["name"] for entry in P.saved()] == ["Mine"]
    assert [item[0] for item in P.problems()] == [str(config / "broken.md")]


def test_a_symlink_or_a_device_is_no_prompt_file(config, tmp_path):
    P.save(doc())
    (tmp_path / "real.md").write_text("---\nname: Linked\nkind: task\n---\ntext\n")
    (config / "linked.md").symlink_to(tmp_path / "real.md")
    with pytest.raises(ValueError):
        P.read_file(config / "linked.md")
    with pytest.raises(ValueError, match="no regular file"):
        P.read_file("/dev/null")
    assert [entry["name"] for entry in P.saved()] == ["Mine"]


def test_kinds_are_listed_apart_and_a_name_of_the_other_kind_says_where_it_goes():
    P.save(doc())
    P.save(doc(name="Go", kind="task", text="Start."))
    assert {e["name"] for e in P.listing("task")} >= {"Go", "Code review task"} and "Mine" not in {
        e["name"] for e in P.listing("task")}
    with pytest.raises(P.WrongKind, match="use it with --prompt"):
        P.find("Go", kind="instructions")
    with pytest.raises(P.WrongKind, match="use it with --instructions"):
        P.find("Mine", kind="task")


# --- export and import --------------------------------------------------------------------------------------------------

def test_export_then_import_is_the_same_prompt_under_the_same_or_another_name(tmp_path):
    P.save(doc(description="Short.", replace=True))
    exported = tmp_path / "out.md"
    exported.write_text(P.export_text("Mine"))
    P.delete("Mine")
    assert P.import_file(exported) == "Mine"
    assert P.find("Mine")["replace"] is True and P.find("Mine")["description"] == "Short."
    assert P.import_file(exported, name="Copy of mine") == "Copy of mine"
    with pytest.raises(ValueError, match="is kept already"):
        P.import_file(exported)
    assert P.import_file(exported, replace=True) == "Mine"


def test_an_import_is_checked_whole_a_bad_one_keeps_nothing(tmp_path, config):
    bad = tmp_path / "bad.md"
    bad.write_text("---\nname: Evil\nkind: instructions\nreplace: true\nrun: x\n---\nhi\n")
    with pytest.raises(ValueError, match="none of name"):
        P.import_file(bad)
    assert P.saved() == []
    big = tmp_path / "big.md"
    big.write_bytes(b"x" * (P.FILE_LIMIT + 1))
    with pytest.raises(ValueError, match="larger than"):
        P.import_file(big)
    assert P.import_file("-", data=b"---\nname: Piped\nkind: task\n---\nGo\n") == "Piped"


# --- what a start takes -------------------------------------------------------------------------------------------------

def test_instructions_resolve_by_name_or_by_file(tmp_path):
    P.save(doc(replace=True))
    assert P.resolve_instructions("mine")["replace"] is True
    assert P.resolve_instructions("Code review")["source"].startswith("the prompt library")
    plain = tmp_path / "rules.md"
    plain.write_text("Always run the tests.\n")
    entry = P.resolve_instructions(str(plain))
    assert entry["text"] == "Always run the tests." and entry["replace"] is False and entry["source"] == str(plain)
    kept = tmp_path / "kept.md"
    kept.write_text(P.render(doc(name="Kept", replace=True)))
    assert P.resolve_instructions(str(kept))["replace"] is True
    task = tmp_path / "task.md"
    task.write_text(P.render(doc(kind="task")))
    with pytest.raises(ValueError, match="task prompt"):
        P.resolve_instructions(str(task))
    with pytest.raises(ValueError, match="no prompt 'nothing'"):
        P.resolve_instructions("nothing")


def test_a_file_for_instructions_is_read_strictly(tmp_path):
    link = tmp_path / "l.md"
    link.symlink_to(tmp_path / "x.md")
    (tmp_path / "x.md").write_text("hi")
    for path in (link, tmp_path / "missing.md", tmp_path):
        with pytest.raises(ValueError):
            P.resolve_instructions(str(path))
    bad = tmp_path / "bad.md"
    bad.write_bytes(b"hello \x1b[2J world")
    with pytest.raises(ValueError, match="no control"):
        P.resolve_instructions(str(bad))


def test_prompt_takes_a_task_by_name_and_any_other_text_stays_as_it_is():
    P.save(doc(name="Fix it", kind="task", text="Fix the failing test."))
    assert P.resolve_task("Fix it") == ("Fix the failing test.", P.find("Fix it"))
    assert P.resolve_task("fix-it")[0] == "Fix the failing test."
    assert P.resolve_task("Fix the failing test in src/app.py, please.") == (
        "Fix the failing test in src/app.py, please.", None)
    assert P.resolve_task("-fix it\nplease") == ("-fix it\nplease", None)
    with pytest.raises(P.WrongKind):  # (a name of instructions: it goes with --instructions)
        P.resolve_task("Code review")


def test_which_agents_can_replace_their_built_in_prompt_and_how():
    for agent in ("claude", "codex", "opencode", "qwen", "pi", "omp"):
        assert P.replace_support(agent)["mode"] == "full" and P.replace_support(agent)["how"]
    assert P.replace_support("letta")["mode"] == "new" and P.replace_support("dsh")["mode"] == "partial"
    for agent in ("opencode2", "hermes", "goose", "openhands", "nanobot"):
        support = P.replace_support(agent)
        assert support["mode"] == "none" and support["why"], agent
    assert P.replace_support("something")["mode"] == "none"


def test_the_effect_says_appended_or_replaced_and_why_not():
    appended = P.effect({"replace": False}, "claude", "/etc/claude-code/CLAUDE.md")
    assert appended["mode"] == "appended" and "/etc/claude-code/CLAUDE.md" in appended["text"] and not appended["asked"]
    replaced = P.effect({"replace": True}, "claude", "x")
    assert replaced["mode"] == "replaced" and "--system-prompt" in replaced["text"] and "note stays" in replaced["text"]
    refused = P.effect({"replace": True}, "goose", "GOOSE_MOIM")
    assert refused["mode"] == "appended" and refused["asked"] and "goose cannot" in refused["text"]


@pytest.mark.parametrize("char", ["\u3164", "\u115f", "\uffa0", "\u034f", "\u2028", "\u2029", "\U000e0100",
                                  "\u2800", "\u180b", "\ufe00\ufe01\ufe02"])
def test_the_invisible_characters_the_hidden_text_checker_finds_are_no_prompts_text_either(char):
    """A hostile .md imported as a prompt must not carry text the human cannot see (Hangul fillers, the variation
    selectors' supplement and runs of variation selectors - GlassWorm's encoding - and the like): the characters
    lint.py reports in a project's files, in the text and in the description."""
    for text, description in ((f"look a{char}b here", ""), ("look", f"a{char}b")):
        with pytest.raises(ValueError, match="no control, format or invisible|description"):
            P.check(doc(text=text, description=description))


def test_an_emoji_presentation_selector_and_a_joiner_between_emoji_stay_text():
    text = "ok \u2764\ufe0f and \U0001f468\u200d\U0001f469"
    assert P.check(doc(text=text))["text"] == text
