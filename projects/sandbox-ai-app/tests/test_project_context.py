"""Where the cursor is in a project file and what fits there (project_context.py: the logic of Ctrl+Space; no Qt), against
sandbox-ai's own listing (projectfile.listing(): `sandbox-ai wizard options`)."""
import os

import pytest

from sandbox_ai_app import backend, project_context as PC

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture(scope="module")
def listing():
    return backend.SandboxAI().projectfile().listing()


def at(text, listing, marker="|"):
    offset = text.index(marker)
    return PC.context_at(text.replace(marker, "", 1), offset, listing)


def test_inside_the_options_list_a_string_is_an_option(listing):
    context = at('{"agent": "claude", "options": ["--a|"]}', listing)
    assert (context.kind, context.prefix, context.in_string) == ("option", "--a", True)
    assert context.lead == ""


def test_the_value_of_an_option_that_takes_one_is_its_value(listing):
    context = at('{"options": ["--allow-host", "ex|"]}', listing)
    assert (context.kind, context.option, context.prefix) == ("value", "--allow-host", "ex")
    assert at('{"options": ["--yes", "|"]}', listing).kind == "option", "a flag takes none"
    assert at('{"options": ["--allow-host=a.org", "|"]}', listing).kind == "option", "a value attached already"
    assert at('{"options": ["-A", "|"]}', listing).option == "--allow-host", "the short form too"


def test_after_a_finished_item_a_comma_leads_the_choice(listing):
    assert at('{"options": ["--yes"|]}', listing).lead == ", "
    assert at('{"options": ["--yes", |]}', listing).lead == ""
    assert at('{"options": [|]}', listing).lead == ""
    assert at('{"agent": "claude"|}', listing).lead == ",\n  "


def test_the_keys_of_the_file_complete_but_not_twice(listing):
    context = at('{"version": 1, "ke|"}', listing)
    assert context.kind == "key" and context.keys_present == {"version"}
    names = [item.name for item in PC.items_for(context, listing)]
    assert "keep" in names and "version" not in names


def test_an_option_already_there_is_not_offered_again_unless_it_may_repeat(listing):
    context = at('{"options": ["--backend", "podman", "--allow-host", "a.org", "--|"]}', listing)
    names = [item.name for item in PC.items_for(context, listing)]
    assert "--backend" not in names and "--allow-host" in names


def test_another_agents_enable_options_are_left_out(listing):
    context = at('{"agent": "codex", "options": ["--|"]}', listing)
    names = [item.name for item in PC.items_for(context, listing)]
    assert "--hermes-enable" not in names and "--allow-host" in names
    context = at('{"agent": "hermes", "options": ["--|"]}', listing)
    assert "--hermes-enable" in [item.name for item in PC.items_for(context, listing)]


def test_a_chosen_option_comes_with_the_example_selected(listing):
    context = at('{"options": ["--allow-h|"]}', listing)
    item = next(i for i in PC.items_for(context, listing) if i.name == "--allow-host")
    assert item.insert == '"--allow-host", "example.org"'
    assert item.insert[item.select[0]:item.select[1]] == "example.org"
    flag = next(i for i in PC.items_for(at('{"options": ["--ye|"]}', listing), listing) if i.name == "--yes")
    assert flag.insert == '"--yes"' and flag.select is None


def test_values_of_the_agent_and_mode_keys(listing):
    items = PC.items_for(at('{"agent": "co|"}', listing), listing)
    assert [i.name for i in items] == ["codex"]
    assert [i.name for i in PC.items_for(at('{"mode": "|"}', listing), listing)] == ["open", "lax", "low", "medium", "high", "paranoid"]


def test_the_scanner_survives_half_typed_text(listing):
    for text in ('{"options": ["--a|', '{"options": ["x\\|', '|', '{|', '["|', '{"options": [{"a": [|'):
        PC.items_for(at(text, listing), listing)  # never raises


def test_the_help_is_that_of_the_option_the_cursor_is_on(listing):
    text = '{"options": ["--allow-host", "example.org"]}'
    info = PC.help_at(text, text.index("--allow-ho") + 4, listing)
    assert info["title"].startswith("--allow-host") and info["example"] == '"--allow-host", "example.org"'
    value = PC.help_at(text, text.index("example") + 2, listing)
    assert value["title"].startswith("--allow-host"), "its value has the option's help"
    assert PC.help_at(text, 0, listing) is None
