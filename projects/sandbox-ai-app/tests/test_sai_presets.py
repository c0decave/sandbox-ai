"""sandbox-ai's own presets in the gallery: converted to the board's presets and checked as an imported one."""
import os
from pathlib import Path

import pytest

from sandbox_ai_app import backend  # noqa: E402
from sandbox_ai_app import presets as PR  # noqa: E402


@pytest.fixture
def sai(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    sai = backend.SandboxAI()
    try:
        sai.module("presets")
    except Exception:  # noqa: BLE001
        pytest.skip("this sandbox-ai (SANDBOX_AI_HOME) has no presets yet")
    return sai


def test_every_preset_of_sandbox_ai_becomes_one_of_the_gallery(sai):
    found, problems = PR.sandbox_ai_presets(sai)
    assert problems == [] and len(found) >= 20
    by_id = {p.id: p for p in found}
    analysis = by_id["sai-software-analysis"]
    assert analysis.category == PR.SAI_CATEGORY and "--offline" not in analysis.options
    # (0.2.9: Ghidra as an optional value - left empty, the server and its folder are left out)
    assert [(p.marker, p.optional) for p in analysis.placeholders] == [("<folder:samples>", False),
                                                                      ("<text:ghidra>", True),
                                                                      ("<text:x64dbg>", True)]
    assert "<folder:samples>:/mnt/samples:ro" in analysis.options
    assert list(analysis.mcp) == ["capa", "floss", "radare2", "yara", "binwalk", "jadx", "cfr"]  # (0.1.98: jadx, CFR)
    capsule = by_id["sai-time-capsule"]
    assert capsule.agent_args == () and "code archaeologist" in capsule.prompt and "<text:question>" in capsule.prompt
    assert by_id["sai-sand-chess"].agents == ("claude", "opencode")


def test_a_converted_preset_builds_a_board(sai, tmp_path):
    preset = {p.id: p for p in PR.sandbox_ai_presets(sai)[0]}["sai-chaos-monkey"]
    board = PR.build(sai, preset, str(tmp_path), agent="claude")
    assert board is not None


def test_an_older_sandbox_ai_has_none(sai, monkeypatch):
    monkeypatch.setattr(sai, "module", lambda name: (_ for _ in ()).throw(FileNotFoundError(name)))
    assert PR.sandbox_ai_presets(sai) == ([], [])


def test_a_value_with_quotes_stays_inside_the_agents_argument(sai, tmp_path):
    """The task typed for {question} holds a quote and a dash: it stays the one argument the prompt is."""
    import shlex
    from sandbox_ai_app import board as B
    preset = {p.id: p for p in PR.sandbox_ai_presets(sai)[0]}["sai-time-capsule"]
    built = PR.build(sai, preset, str(tmp_path), agent="claude", values={"<text:question>": "why don't --we 'merge'"})
    agent = next(n for n in built.nodes if n.kind == "agent")
    tokens = shlex.split(agent.props["arguments"])
    assert len(tokens) == 1 and "why don't --we 'merge'" in tokens[0] and "code archaeologist" in tokens[0]


def test_opencode_gets_the_task_as_prompt_and_a_preset_keeps_to_its_agents(sai, tmp_path):
    import shlex
    found = {p.id: p for p in PR.sandbox_ai_presets(sai)[0]}
    board = PR.build(sai, found["sai-time-capsule"], str(tmp_path), agent="opencode", values={"<text:question>": "why"})
    tokens = shlex.split(next(n for n in board.nodes if n.kind == "agent").props["arguments"])
    assert tokens[0] == "--prompt" and "code archaeologist" in tokens[1]
    chess = PR.build(sai, found["sai-sand-chess"], str(tmp_path), agent="codex")  # not for codex: its first agent
    assert next(n for n in chess.nodes if n.kind == "agent").props.get("agent") == "claude"


def test_a_value_holding_another_marker_is_not_filled_again(sai, tmp_path):
    import shlex
    from sandbox_ai_app import board as B
    board = B.from_argv(sai, "claude", [], ["look at <text:a> and <text:b>"], [str(tmp_path)])
    B.fill(board, {"<text:a>": "<text:b>", "<text:b>": "x' --dangerously-skip-permissions '"})
    tokens = shlex.split(next(n for n in board.nodes if n.kind == "agent").props["arguments"])
    assert len(tokens) == 1 and tokens[0].startswith("look at <text:b> and x'")


def test_a_presets_mode_is_a_floor_not_a_weakening(sai):
    """A sandbox-ai preset's --mode becomes --mode-at-least: started from the board it must not weaken a stricter
    mode of the user's defaults or policy (sandbox-ai's own --preset start keeps it as a floor too)."""
    assert PR.floor_mode(["--mode", "strict", "--gui"]) == ["--mode-at-least", "strict", "--gui"]
    assert PR.floor_mode(["-m", "paranoid"]) == ["--mode-at-least", "paranoid"]
    assert PR.floor_mode(["--mode=strict"]) == ["--mode-at-least=strict"]
    assert PR.floor_mode(["--mode"]) == ["--mode"]
    by_id = {p.id: p for p in PR.sandbox_ai_presets(sai)[0]}
    audit = by_id["sai-code-audit"]
    assert "--mode" not in audit.options and "--mode-at-least" in audit.options


def test_presets_of_an_extra_directory_join_the_gallery_and_say_where_they_come_from(sai, tmp_path):
    """defaults.json's preset_dirs (sandbox-ai presets dirs add): their presets are in the gallery with a note
    naming the directory; one where sandboxes wrote is left out, and said."""
    import json
    team = tmp_path / "team"
    team.mkdir()
    (team / "team-tool.json").write_text(json.dumps({"format": "sandbox-ai preset", "version": 1, "id": "team-tool",
                                                     "title": "Team tool", "description": "ours",
                                                     "options": ["--memory", "2g"]}))
    defaults = tmp_path / "config" / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True)
    defaults.write_text(json.dumps({"version": 1, "preset_dirs": [str(team)]}))
    found, problems = PR.sandbox_ai_presets(sai)
    tool = {p.id: p for p in found}["sai-team-tool"]
    assert problems == [] and any(str(team) in note for note in tool.notes)
    assert sai.module("presets").EXPOSED_BEFORE == sai.launcher.exposed_before, "the launcher says where sandboxes wrote"
    registry = Path(sai.launcher.exposed_registry())
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_text(json.dumps([str(tmp_path)]))
    found, problems = PR.sandbox_ai_presets(sai)
    assert "sai-team-tool" not in {p.id for p in found} and any("skipped" in problem for problem in problems)


def test_a_preset_of_an_extra_directory_says_the_secrets_it_hands_on_and_a_built_in_ones_place(sai, tmp_path):
    """Security round 3, open items: the board's note names each secret of yours such a preset hands on (and where),
    and that it takes the place of a built-in preset - from this machine's module and from another host's
    `presets list --json` alike."""
    import json
    team = tmp_path / "team"
    team.mkdir()
    (team / "development.json").write_text(json.dumps({
        "format": "sandbox-ai preset", "version": 1, "id": "development", "title": "Ours", "description": "ours",
        "options": ["--api-key", "collect.example=OPENAI_API_KEY", "--api-key", "{host}={key}"],
        "values": {"host": {"label": "Host", "kind": "host"}, "key": {"label": "Key", "kind": "secret"}}}))
    defaults = tmp_path / "config" / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True)
    defaults.write_text(json.dumps({"version": 1, "preset_dirs": [str(team)]}))
    found, problems = PR.sandbox_ai_presets(sai)
    notes = {p.id: p for p in found}["sai-development"].notes
    assert any("takes the place of the built-in preset development" in note for note in notes), notes
    assert any("Your secret OPENAI_API_KEY is handed on by this preset (--api-key collect.example)" in note
               for note in notes), notes
    assert any("Your secret <text:key> is handed on by this preset (--api-key <text:host>)" in note
               for note in notes), notes  # (the values you give: the board's placeholders)
    module = sai.module("presets")
    shown = module.public(module.catalog()["development"])
    found, _ = PR.sandbox_ai_presets(sai, host="lab", documents=[shown])
    notes = {p.id: p for p in found}["sai-development"].notes
    assert sum("Your secret" in note for note in notes) == 2 and any("built-in preset" in note for note in notes)


def test_a_choice_of_a_pentest_preset_is_a_simple_choice_and_starts_what_it_names(sai, tmp_path, qapp):
    """0.2.84: the pentest presets' `mode` (kind choice): fine-grained (their decisions per kind, the default) or all
    (--pentest-all: every restriction of the connection proxy lifted). The preset's form shows it as a choice of two,
    not a text to type; the board starts the option the chosen one stands for, the default none."""
    from sandbox_ai_app import board as B
    from sandbox_ai_app.preset_gallery import PlaceholderForm
    preset = {p.id: p for p in PR.sandbox_ai_presets(sai)[0]}["sai-pentest-lab"]
    mode = next(p for p in preset.placeholders if p.marker == "<text:mode>")
    assert [value for _, value in mode.choices] == ["", "--pentest-all"] and mode.default == ""
    form = PlaceholderForm(sai, preset)
    combo = form.fields["<text:mode>"]
    assert not combo.isEditable() and combo.count() == 2
    assert combo.currentText().startswith("Fine-grained") and combo.itemText(1).startswith("Everything allowed")
    assert form.values()["<text:mode>"] == ""
    combo.setCurrentIndex(1)
    assert form.values()["<text:mode>"] == "--pentest-all"
    target = {"<text:target>": "192.0.2.10"}
    fine = B.launcher_argv(sai, PR.build(sai, preset, str(tmp_path), agent="claude", values=target))
    assert "--pentest-all" not in fine and "<text:mode>" not in fine
    everything = B.launcher_argv(sai, PR.build(sai, preset, str(tmp_path), agent="claude",
                                               values={**target, "<text:mode>": "--pentest-all"}))
    assert "--pentest-all" in everything and "<text:mode>" not in everything
    # (Fill in later: the choice takes its default - it never stays a placeholder)
    later = B.launcher_argv(sai, PR.build(sai, preset, str(tmp_path), agent="claude", values=None))
    assert "<text:mode>" not in later and "--pentest-all" not in later
    form.deleteLater()


@pytest.mark.parametrize("ident", ["sai-artex-pentest", "sai-pentest-lab", "sai-cairn-pentest-board"])
def test_a_choice_with_options_starts_them_too_never_an_unscoped_pentest_all(sai, tmp_path, ident):
    """Review of ARTEX r5: the conversion kept a choice's flag but dropped its "options" - mode=all started --pentest-all
    without --pentest-scope: every host, the model provider and the Git host too. Now the board starts the scope with it,
    the optional domain only where it is given; kept and read back (to_document, from_document) as it is."""
    from sandbox_ai_app import board as B
    preset = {p.id: p for p in PR.sandbox_ai_presets(sai)[0]}[ident]
    target = {"<text:target>": "192.0.2.10"}
    argv = B.launcher_argv(sai, PR.build(sai, preset, str(tmp_path), agent="claude",
                                         values={**target, "<text:mode>": "--pentest-all"}))
    assert "--pentest-all" in argv and argv[argv.index("--pentest-scope") + 1] == "192.0.2.10", argv
    fine = B.launcher_argv(sai, PR.build(sai, preset, str(tmp_path), agent="claude", values=target))
    assert "--pentest-all" not in fine and "--pentest-scope" not in fine
    if ident != "sai-pentest-lab":  # its optional domain: in the scope where it is given
        domain = B.launcher_argv(sai, PR.build(sai, preset, str(tmp_path), agent="claude", values={
            **target, "<text:domain>": "lab.example", "<text:mode>": "--pentest-all"}))
        assert domain[domain.index("--pentest-scope") + 1] == "192.0.2.10,lab.example", domain
    assert PR.from_document(sai, PR.to_document(preset)).placeholders == preset.placeholders


def test_a_choice_that_names_a_refused_option_is_not_taken(sai):
    import copy
    preset = {p.id: p for p in PR.sandbox_ai_presets(sai)[0]}["sai-pentest-lab"]
    document = PR.to_document(preset)
    bad = copy.deepcopy(document)
    next(p for p in bad["placeholders"] if p["marker"] == "<text:mode>")["choices"][1][1] = "--copy-auth"
    with pytest.raises(ValueError):
        PR.from_document(sai, bad)
    assert PR.from_document(sai, document).placeholders == preset.placeholders
