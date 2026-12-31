"""The project file's checker and completion data (sandbox/projectfile.py; `sandbox-ai wizard check|options`): an editor
shows every problem of the text where it is, offers the options a project file may hold with help and an example, and
the checks are the launcher's own."""
import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()
SPEC = importlib.util.spec_from_file_location("sandbox_projectfile_test", ROOT / "sandbox/projectfile.py")
pf = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pf)


def text_of(**document):
    base = {"version": 1, "agent": "claude"}
    base.update(document)
    return json.dumps(base, indent=2)


def messages(text, **kwargs):
    return [entry["message"] for entry in pf.check(text, **kwargs)["errors"]]


def test_a_good_file_has_no_problem():
    report = pf.check(text_of(options=["--allow-host", "example.org", "--memory", "4g", "--yes"],
                              workspaces=["~/src/lib"], mode="high", keep=True, budget=5, name="billing"))
    assert report["ok"] and not report["problems"]


def test_the_skeleton_is_a_good_file():
    for agent in ("claude", "codex", "hermes"):
        assert pf.check(pf.skeleton(agent))["ok"]
    assert json.loads(pf.skeleton("codex")) == {"version": 1, "agent": "codex", "options": []}


def test_json_syntax_error_has_its_line_and_column():
    text = '{\n  "version": 1,\n  "agent": "claude",\n  "options": ["--yes", ]\n}\n'
    report = pf.check(text)
    assert not report["ok"] and len(report["errors"]) == 1
    entry = report["errors"][0]
    # (Python 3.13+ names the trailing comma itself, older ones the bracket after it: either is where the error is)
    assert (entry["line"], entry["column"]) in ((4, 24), (4, 22))
    assert text.splitlines()[3][entry["column"] - 1] in "],"
    assert "not valid JSON" in entry["message"]


@pytest.mark.parametrize("text", ["", "   \n", "{", '{"version": 1,}', "nope"])
def test_broken_json_is_one_error_not_a_crash(text):
    report = pf.check(text)
    assert not report["ok"] and len(report["errors"]) == 1


@pytest.mark.parametrize("text", ["[" * 3000 + "]" * 3000, '{"a":' * 3000 + "1" + "}" * 3000,
                                  '{"version": 1, "agent": "claude", "options": ' + "[" * 3000 + "]" * 3000 + "}",
                                  '{"version": 1, "agent": "claude", "rules": ' + '{"a":' * 3000 + "1" + "}" * 3000 + "}"])
def test_a_text_nested_deeper_than_the_checker_walks_is_an_error_not_a_crash(text):
    """A project file of a repository nobody trusted yet is opened in the editors: from Python 3.12 on json.loads reads
    thousands of levels (its C reader has a limit of its own), and the walk for the positions ended the check with a
    RecursionError - `wizard check` with a traceback, the editor without its problems."""
    report = pf.check(text)
    assert not report["ok"] and report["errors"], report
    assert "nested too deep" in report["errors"][0]["message"]


def test_not_an_object():
    assert "one JSON object" in messages("[1]")[0]


def test_several_problems_at_once_each_in_its_place():
    text = text_of(agent="clauds", extra=1, options=["--allow-hots", "x", "--backend", "lxc"], keep="yes")
    report = pf.check(text)
    found = {entry["path"] or entry["message"]: entry for entry in report["errors"]}
    assert len(report["errors"]) >= 5
    lines = text.splitlines()
    for entry in report["errors"]:
        piece = text[entry["offset"]:entry["end"]]
        assert piece, entry
        assert lines[entry["line"] - 1].startswith(text.splitlines()[entry["line"] - 1][:0])
    assert text[found["agent"]["offset"]:found["agent"]["end"]] == '"clauds"'
    assert text[found["extra"]["offset"]:found["extra"]["end"]] == '"extra"'
    assert text[found["keep"]["offset"]:found["keep"]["end"]] == '"yes"'
    assert "did you mean claude" in found["agent"]["message"]


def test_missing_version_and_agent_are_said_at_the_opening_brace():
    report = pf.check('{\n  "options": []\n}')
    assert [entry["message"][:7] for entry in report["errors"]] == ["missing", "missing"]
    assert {(entry["line"], entry["column"]) for entry in report["errors"]} == {(1, 1)}


def test_version_must_be_the_number_one():
    assert any("version is 1" in m for m in messages('{"version": "1", "agent": "claude"}'))
    assert any("version is 1" in m for m in messages('{"version": true, "agent": "claude"}'))
    assert any("version is 1" in m for m in messages('{"version": 2, "agent": "claude"}'))


def test_unknown_key_suggests_the_closest():
    found = messages(text_of(workspace=["~/x"]))
    assert any('unknown key "workspace"' in m and "workspaces" in m for m in found)


def test_duplicate_key_is_a_warning():
    report = pf.check('{"version": 1, "agent": "claude", "keep": true, "keep": false}')
    assert report["ok"] and any("twice" in w["message"] for w in report["warnings"])


def test_options_must_be_a_list_of_strings():
    assert any("list of strings" in m for m in messages(text_of(options="--yes")))
    assert any("strings only" in m for m in messages(text_of(options=["--yes", 3])))
    assert any("list of strings" in m for m in messages(text_of(agent_args={"a": 1})))


@pytest.mark.parametrize("options, fragment", [
    (["--allow-hots", "x"], 'unknown option "--allow-hots" (did you mean --allow-host?)'),
    (["--allow-host"], "--allow-host needs a value (HOST)"),
    (["--allow-host", "--yes"], "--allow-host needs a value"),
    (["--yes=1"], "--yes takes no value"),
    (["example.org"], "is no option"),
    (["--backend", "lxc"], '"lxc" is not one of podman, bwrap'),
    (["--mode", "high"], 'the key "mode" chooses the security mode'),
    (["--workspace", "/x"], '"workspaces"'),
    (["--no-config"], "not allowed in a project file"),
    (["--llm-traffic", "all"], "--llm-traffic all is not allowed"),
    (["--llm-traffic=all"], "--llm-traffic all is not allowed"),
    (["--mount", "rel:/mnt/x"], "absolute path"),
    (["--"], "agent_args"),
])
def test_each_refused_option_is_named_where_it_stands(options, fragment):
    text = text_of(options=options)
    found = pf.check(text)["errors"]
    assert any(fragment in entry["message"] for entry in found), found
    entry = next(entry for entry in found if fragment in entry["message"])
    assert text[entry["offset"]:entry["end"]].startswith('"')
    assert entry["path"].startswith("options[")


def test_the_value_error_points_at_the_value_not_the_option():
    text = text_of(options=["--backend", "lxc"])
    entry = pf.check(text)["errors"][0]
    assert text[entry["offset"]:entry["end"]] == '"lxc"'
    assert entry["path"] == "options[1]"


def test_launchers_own_type_check_is_used():
    # --budget takes USD: the launcher's own function says what is wrong
    text = text_of(options=["--budget", "lots"])
    assert pf.check(text)["errors"], "the launcher's type function must refuse it"


def test_a_value_attached_with_equals_and_short_forms_are_read_as_the_launcher_reads_them():
    assert pf.check(text_of(options=["--allow-host=example.org", "-ncp", "-A", "example.org"]))["ok"]
    assert pf.check(text_of(options=["--browser"]))["ok"]  # the bare form (--browser=chromium)


def test_remote_leaves_out_what_depends_on_this_machines_files():
    text = text_of(options=["--git-credentials", "/nowhere/credentials"])
    assert pf.check(text, remote=True)["ok"]


def test_mode_budget_name_canaries_keep_and_log_debug_are_checked_as_a_start_checks_them():
    assert any("security mode" in m for m in messages(text_of(mode="loose")))
    assert any("USD" in m for m in messages(text_of(budget="lots")))
    assert any("name" in m for m in messages(text_of(name="-x")))
    assert any("canaries" in m for m in messages(text_of(canaries="all")))
    assert any("categories" in m for m in messages(text_of(canaries=["credentials", "nope"])))
    assert any("true or false" in m for m in messages(text_of(keep=1)))
    assert any("true or false" in m for m in messages(text_of(log_debug="yes")))
    assert pf.check(text_of(canaries=False, log_debug=True))["ok"]


def test_workspaces_are_absolute_without_commas():
    found = messages(text_of(workspaces=["relative", "/a,b"]))
    assert any("absolute" in m for m in found) and any("comma" in m for m in found)


def test_rules_and_mcp_servers_are_checked():
    assert any(pf.check(text_of(rules={"nonsense": 1}))["errors"])
    assert any("mcp_servers" in m or "object" in m for m in messages(text_of(mcp_servers=[1])))


def test_a_large_file_is_refused_like_a_start_does():
    big = text_of(description="x" * 1_100_000)
    assert any("longer than" in m for m in messages(big))


def test_positions_are_characters_so_the_editor_can_place_them():
    text = '{"version": 1, "agent": "claude", "description": "ä😀", "keep": 7}'
    entry = pf.check(text)["errors"][0]
    assert text[entry["offset"]:entry["end"]] == "7"
    assert entry["column"] == entry["offset"] + 1


def test_every_problem_has_the_fields_an_editor_needs():
    for entry in pf.check(text_of(extra=1, options=["--x"]))["problems"]:
        assert set(entry) == {"severity", "message", "line", "column", "end_line", "end_column", "offset", "end", "path"}
        assert entry["line"] >= 1 and entry["column"] >= 1 and entry["end"] >= entry["offset"]


# -- the listing --

def test_listing_has_every_option_a_project_file_may_hold_with_help_and_an_example():
    data = pf.listing()
    launcher = pf.launcher()
    names = {entry["name"] for entry in data["options"]}
    assert {"--allow-host", "--allow-domain", "--memory", "--vpn", "--llm", "--allow-net"} <= names
    assert not names & set(launcher.CONFIG_FORBIDDEN)
    assert "--help" not in names and "--mode" not in names
    for entry in data["options"]:
        assert entry["help"], entry["name"]
        assert entry["kind"] in ("flag", "choices", "names", "path", "free")
        if entry["kind"] == "flag":
            assert entry["tokens"] == [entry["name"]]
        else:
            assert entry["example"], f"{entry['name']} has no example"
            assert entry["tokens"] == [entry["name"], entry["example"]]


def test_every_example_is_accepted_by_the_checker():
    """An example that the launcher would refuse would teach the wrong thing."""
    for entry in pf.listing()["options"]:
        report = pf.check(text_of(options=entry["tokens"]), remote=True)
        assert report["ok"], (entry["name"], report["errors"])


def test_listing_marks_what_takes_choices_a_value_or_none():
    by_name = {entry["name"]: entry for entry in pf.listing()["options"]}
    assert by_name["--backend"]["kind"] == "choices" and by_name["--backend"]["choices"] == ["podman", "bwrap"]
    assert by_name["--yes"]["kind"] == "flag" and by_name["--yes"]["value"] is None
    assert by_name["--allow-host"]["value"] == "HOST" and by_name["--allow-host"]["repeatable"]
    assert by_name["--allow-http"]["value"] == "HOST METHODS PATH"  # (no quotes of the usage text)
    assert by_name["--browser"]["optional_value"]
    assert "-A" in by_name["--allow-host"]["short"]


def test_listing_has_the_keys_with_an_example_that_is_valid_json():
    keys = {entry["name"]: entry for entry in pf.listing()["keys"]}
    assert set(keys) == set(pf.launcher().CONFIG_KEYS)
    for entry in keys.values():
        json.loads(entry["example"])
        assert entry["help"]
    assert keys["version"]["required"] and keys["agent"]["required"] and not keys["options"]["required"]


def test_listing_has_the_words_of_the_agent_mode_and_canaries_keys():
    data = pf.listing()
    assert "claude" in data["agents"] and data["modes"] == ["open", "lax", "low", "medium", "high", "paranoid"]
    assert data["categories"] == ["credentials", "home", "workspace"]
    for mode in data["modes"]:
        assert pf.check(text_of(mode=mode))["ok"]


def test_candidates_are_names_never_markers():
    found = pf.candidates("--vpn")
    assert isinstance(found, list) and all(isinstance(name, str) and not name.startswith("__") for name in found)
    assert pf.candidates("--no-such-option") == []


# -- the command line --

def run_cli(*argv, stdin=""):
    return subprocess.run([sys.executable, str(ROOT / "sandbox/main.py"), "wizard", *argv], input=stdin,
                          capture_output=True, text=True, timeout=120)


def test_wizard_check_reads_stdin_and_says_line_and_column():
    done = run_cli("check", stdin=text_of(options=["--allow-hots"]))
    assert done.returncode == 1
    assert done.stdout.startswith("stdin:") and 'unknown option "--allow-hots"' in done.stdout
    assert run_cli("check", stdin=text_of()).returncode == 0


def test_wizard_check_json_and_a_file(tmp_path):
    path = tmp_path / ".sandbox-ai.json"
    path.write_text(text_of(options=["--yes"]))
    done = run_cli("check", "--json", str(path))
    data = json.loads(done.stdout)
    assert done.returncode == 0 and data["ok"] and data["problems"] == []
    assert run_cli("check", str(tmp_path / "missing.json")).returncode == 2


def test_wizard_options_lists_by_prefix_with_example():
    done = run_cli("options", "--json", "--", "--allow-h")
    data = json.loads(done.stdout)
    assert {entry["name"] for entry in data["options"]} >= {"--allow-host", "--allow-host-port", "--allow-http"}
    assert all(entry["name"].startswith("--allow-h") for entry in data["options"])
    assert data["keys"] == []
    text = run_cli("options", "--", "--allow-host").stdout
    assert '["--allow-host", "example.org"]' in text


def test_wizard_options_values():
    assert run_cli("options", "--values=--mode-at-least").returncode == 0
    assert json.loads(run_cli("options", "--values=--vpn", "--json").stdout) is not None
