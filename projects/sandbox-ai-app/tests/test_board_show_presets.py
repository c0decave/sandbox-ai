"""Board review (is a setup SHOWN as it starts): the board of a preset shows what `sandbox-ai AGENT --preset NAME` would
start - sandbox-ai's own expansion of the preset (presets.expand and prompt_args, its values as the board's form gives
them) read as a board is compared with the board the app builds, for every preset of the launcher and each agent it is
for."""
import json
import os

import pytest

from sandbox_ai_app import backend, board as B, presets as PR

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture(scope="module")
def sai():
    sai = backend.SandboxAI()
    try:
        sai.module("presets")
    except Exception:  # noqa: BLE001
        pytest.skip("this sandbox-ai has no presets")
    return sai


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """A home of its own: its folders are the presets' default folders (made by the start), nothing of the real one."""
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()


def sample_values(document, folder):
    """The values a human who fills in only what has no default gives: defaults stay, the rest gets a sample."""
    values = {}
    for name, spec in (document.get("values") or {}).items():
        spec = spec or {}
        if spec.get("kind") == "session":
            continue
        if spec.get("default") not in (None, ""):
            continue  # (the launcher and the board both take the default)
        if spec.get("optional"):
            continue
        values[name] = {"folder": folder, "number": "3", "port": "8080"}.get(spec.get("kind"), "sample")
    return values


def normal(board, sai):
    """A board's start in one spelling: options (lists sorted, paths with ~ expanded), what is in Other options, the
    ruleset and the agent's arguments."""
    agent, found, args = B.values(board, sai)
    home = os.path.expanduser("~")

    def spell(value):
        if isinstance(value, list):
            return sorted(spell(v) for v in value)
        return str(value).replace("~/", home + "/") if isinstance(value, str) else value
    options = {k: spell(v) for k, v in found.items() if v not in (None, "", [], False) and k != "--rules"}
    extra = sorted(spell(t) for t in board.extra)
    approvals = board.first("approvals")
    rules = approvals.props.get("rules") if approvals is not None else None
    return {"agent": agent, "options": options, "extra": extra, "rules": rules, "args": args}


def launcher_board(sai, document, agent, values, folder):
    """The board of what the launcher's own --preset expands to for AGENT."""
    P = sai.module("presets")
    options = P.expand(document, values)
    resolved = P.resolved_values(document, values)  # (what the launcher fills the task with: defaults too)
    # (the launcher takes a preset's mode as a floor, as the app's boards state it: --mode-at-least)
    options = ["--mode-at-least" if o == "--mode" else o for o in options]
    rules = None
    if "--rules" in options:
        index = options.index("--rules")
        with open(options[index + 1]) as stream:
            rules = json.load(stream)
        del options[index:index + 2]
    board = B.from_argv(sai, agent, options, P.prompt_args(document, agent, resolved), [folder])
    if rules is not None:
        (board.first("approvals") or board.add("approvals")).props["rules"] = rules
    return board


def test_every_preset_of_the_launcher_is_the_board_the_launcher_would_start(sai, tmp_path):
    folder = str(tmp_path / "project")
    os.mkdir(folder)
    catalogue = sai.module("presets").catalog()
    found, problems = PR.sandbox_ai_presets(sai)
    by_name = {p.name: p for p in found}
    wrong, compared = [], 0
    for ident, document in sorted(catalogue.items()):
        preset = by_name.get(ident)
        assert preset is not None, f"{ident} is not in the gallery"
        values = sample_values(document, folder)
        markers = {name: marker for marker, name in preset.value_names}
        for agent in [a for a in (document.get("agents") or B.AGENTS) if a in sai.agents]:
            try:
                theirs = normal(launcher_board(sai, document, agent, values, folder), sai)
            except ValueError as exc:
                wrong.append((ident, agent, f"the launcher refuses: {exc}"))
                continue
            ours = normal(PR.build(sai, preset, folder, agent=agent, host="local",
                                   values={markers[n]: v for n, v in values.items() if n in markers}), sai)
            compared += 1
            diff = {k: (theirs[k], ours[k]) for k in theirs if theirs[k] != ours[k]}
            if diff:
                wrong.append((ident, agent, {k: v for k, v in diff.items() if k != "args"} or "arguments"))
    assert compared > 150
    assert not wrong, "\n".join(map(str, wrong[:6]))


def test_a_device_the_preset_guessed_that_this_computer_lacks_is_left_out_as_the_launcher_does(sai, tmp_path, monkeypatch):
    folder = str(tmp_path / "project")
    os.mkdir(folder)
    preset = {p.name: p for p in PR.sandbox_ai_presets(sai)[0]}["android-debugging"]
    markers = {name: marker for marker, name in preset.value_names}
    monkeypatch.setattr(os.path, "lexists", lambda path: False if str(path) == "/dev/kvm" else os.path.exists(path))
    absent = B.values(PR.build(sai, preset, folder, agent="claude", host="local"), sai)[1]
    assert not any("android-emulator" in s for s in absent.get("--service", [])), absent.get("--service")
    assert not [s for s in absent.get("--mcp-service", []) if "android-emulator" in s]
    # the human names a device that is there: kept; a start on another host cannot be judged here: kept
    here = tmp_path / "kvm"
    here.write_text("")
    chosen = B.values(PR.build(sai, preset, folder, agent="claude", host="local",
                               values={markers["kvm"]: str(here)}), sai)[1]
    assert any(f"device={here}" in s for s in chosen["--service"])
    elsewhere = B.values(PR.build(sai, preset, folder, agent="claude", host="lab"), sai)[1]
    assert any("device=/dev/kvm" in s for s in elsewhere["--service"])
    unjudged = B.values(PR.build(sai, preset, folder, agent="claude"), sai)[1]
    assert any("device=/dev/kvm" in s for s in unjudged["--service"])


def test_a_helper_a_presets_value_names_is_a_helper_part_not_an_option_in_other_options(sai, tmp_path):
    folder = str(tmp_path / "project")
    os.mkdir(folder)
    preset = {p.name: p for p in PR.sandbox_ai_presets(sai)[0]}["showcase-second-opinion"]
    board = PR.build(sai, preset, folder, agent="claude", host="local")
    assert [n.props["agent"] for n in board.of_kind("helper")] == ["codex"]
    assert "--helper" not in board.extra and "codex" not in board.extra


def test_an_mcp_servers_variable_a_preset_gives_is_on_its_part_not_in_other_options(sai, tmp_path):
    folder = str(tmp_path / "project")
    os.mkdir(folder)
    preset = {p.name: p for p in PR.sandbox_ai_presets(sai)[0]}["axross-mcp-server"]
    board = PR.build(sai, preset, folder, agent="claude", host="local")
    server = next(n for n in board.of_kind("mcp") if n.props.get("name") == "axross")
    assert server.props.get("variables") == ["AXROSS_WRITE=0"], server.props
    assert "--mcp-env" not in board.extra


def test_the_adopted_values_are_those_from_argv_gives_for_a_server_it_has():
    board = B.Board()
    board.add("agent", agent="claude")
    board.add("mcp", name="srv")
    board.extra = ["--mcp-env", "srv:A=1", "--mcp-limits=srv:memory=1g", "--mcp-env", "other:B=2", "--helper=nope",
                   "--with", "codex,qwen,nobody"]
    B.adopt_links(board)
    B.adopt_agents(board)
    node = board.of_kind("mcp")[0]
    assert node.props["variables"] == ["A=1"] and node.props["limits"] == {"memory": "1g"}
    assert board.extra == ["--mcp-env", "other:B=2", "--helper", "nope", "--with", "nobody"]
    assert sorted(n.props["agent"] for n in board.of_kind("companion")) == ["codex", "qwen"]
