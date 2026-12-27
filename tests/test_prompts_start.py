"""--instructions and --prompt at a start (the prompt library, sandbox/prompts.py): where each of the fifteen agents reads the
user's instructions - appended beside sandbox-ai's own note, or replacing its built-in prompt where the agent has a way
(verified per agent, prompts.REPLACE) -, that sandbox-ai's note is always there too, and the first prompt in each agent's own
form. The golden shape of every agent's generated configuration where the instructions land."""
import json
import os
import re
import tempfile
from pathlib import Path

import pytest

import test_feature_matrix as fm
from test_feature_matrix import make_matrix

s = fm.s
P = s.load_prompts_module()
AGENTS = tuple(sorted(s.NOTE_PLACES))
TEXT = "Answer in German.\nNever touch the tests."
REPLACING = ("claude", "codex", "opencode", "qwen", "pi", "omp", "letta", "dsh", "vibe")
APPENDING_ONLY = ("opencode2", "hermes", "goose", "openhands", "nanobot")
INSTRUCTIONS_PATH = "/sandbox/session/instructions.md"


@pytest.fixture
def home(tmp_path, monkeypatch):
    for name, sub in (("HOME", "home"), ("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data")):
        (tmp_path / sub).mkdir()
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    P.save({"name": "Rules", "kind": "instructions", "text": TEXT, "description": "House rules."})
    P.save({"name": "Rules replace", "kind": "instructions", "text": TEXT, "replace": True})
    P.save({"name": "Say hi", "kind": "task", "text": "Say hi to the human."})
    return tmp_path


def begin(agent, *options, intro=True):
    """A start of AGENT with OPTIONS as main() sets it up: parsed, the prompt library applied, the run id the files need."""
    a = s.parse_args([agent, "--backend", "podman", "--intro" if intro else "--no-intro", *options])
    s.apply_prompt_library(a)
    a.run_id = f"{agent}-r1"
    return a


def seen(a):
    """What the start gives the agent: (session files, command, environment)."""
    files = dict(s.note_files(a))
    if s.hermes_managed(a):
        files.update(s.hermes_files(a))
    if s.agent_managed(a):
        files.update(s.agent_files(a))
    return files, s.agent_command(a, a.agent), s.agent_environment(a)


# --- appended: beside the note, in each agent's own place ---------------------------------------------------------------

@pytest.mark.parametrize("agent", AGENTS)
def test_instructions_are_appended_beside_the_note_where_each_agent_reads_it(home, agent):
    a = begin(agent, "--no-intro", "--instructions", "Rules")
    assert s.instructions_on(a) and not s.instructions_replace(a)
    assert s.start_note(a) == TEXT  # (no intro, no network note: the instructions alone)
    files, command, env = seen(a)
    if agent == "claude":  # Claude Code's managed CLAUDE.md (read-only at /etc/claude-code)
        assert files["claude-code/CLAUDE.md"] == TEXT
        assert s.hook_mount(a, Path("/s")) == (Path("/s/claude-code"), "/etc/claude-code")
        assert "--system-prompt" not in command
    elif agent == "codex":
        assert command[command.index("developer_instructions=" + s.toml_string(TEXT)) - 1] == "-c"
        assert not any("model_instructions_file" in str(word) for word in command)
    elif agent in ("opencode", "opencode2"):
        assert json.loads(env["OPENCODE_CONFIG_CONTENT"])["instructions"] == [P_INTRO().NOTE_PATH]
        assert files["agent-note.md"] == TEXT and "agent" not in json.loads(env["OPENCODE_CONFIG_CONTENT"])
    elif agent == "qwen":
        assert command[command.index("--append-system-prompt") + 1] == TEXT
        assert "QWEN_SYSTEM_MD" not in env
    elif agent == "dsh":
        rows = json.loads(files["dsh/sandbox-ai.patch.yml"])
        config = next(row for row in rows if row.get("id") == "system-prompt")["config"]
        assert config["personaPrefix"].startswith("You are a coding agent") and config["personaPrefix"].endswith(
            "\n\n" + TEXT) and "includeHarnessIdentity" not in config
    elif agent == "goose":
        goose = s.load_goose_module()
        assert env["GOOSE_MOIM_MESSAGE_FILE"] == goose.LOOP_FILE
        assert files[f"goose/{goose.LOOP_FILE.rsplit('/', 1)[1]}"] == TEXT
    elif agent == "hermes":
        hermes = s.load_hermes_module()
        assert files[f"hermes/skills/{hermes.NOTE_SKILL}/SKILL.md"].endswith(TEXT)
    elif agent == "openhands":
        settings = json.loads(files["openhands/settings.json"])
        assert settings["agent_settings_diff"]["agent_context"]["system_message_suffix"] == TEXT
    elif agent == "nanobot":
        assert TEXT in s.load_nanobot_module().note_skill(s.start_note(a))
    elif agent == "letta":
        assert json.loads(files["letta/sandbox-ai-start.json"])["note"] == P_INTRO().NOTE_PATH
        assert files["agent-note.md"] == TEXT and "--system-custom" not in command
    elif agent == "zcode":  # a skill of sandbox-ai's (its description in ZCode's system prompt, the text where it is loaded)
        assert TEXT in s.load_zcode_module().note_skill(s.start_note(a))
    elif agent == "vibe":  # a skill of sandbox-ai's (its description in Vibe's system prompt, the text where it is loaded)
        vibe = s.load_vibe_module()
        assert TEXT in vibe.note_skill(s.start_note(a)) and "VIBE_DEFAULT_AGENT" not in env
        assert s.vibe_instructions_mounts(a, home / "staging") == [] and not (home / "staging").exists()
    elif agent == "pi":
        assert json.loads(files["pi/sandbox-ai.json"])["instructions"] == TEXT and "--system-prompt" not in command
    elif agent == "omp":
        assert json.loads(files["omp/sandbox-ai.json"])["instructions"] == TEXT and "--system-prompt" not in command
    assert "instructions.md" not in files  # (nothing is replaced)


def P_INTRO():
    return s.load_intro_module()


@pytest.mark.parametrize("agent", AGENTS)
def test_the_notes_and_the_instructions_share_the_place_and_the_note_comes_first(home, agent):
    a = begin(agent, "--instructions", "Rules")  # (the intro is on by default: its line is the note)
    assert s.start_note(a) == P_INTRO().LINE + "\n\n" + TEXT
    assert s.note_files(a)["agent-note.md"] == P_INTRO().LINE + "\n\n" + TEXT


def test_the_network_note_the_intro_line_and_the_instructions_are_one_note_in_that_order(home):
    v = s.load_vpn_module()
    v.main(["add", "anon", "--tor", "--force"])
    a = begin("claude", "--vpn", "anon", "--instructions", "Rules")
    v.validate(a)
    assert s.start_note(a) == v.agent_note(a).rstrip("\n") + "\n\n" + P_INTRO().LINE + "\n\n" + TEXT
    assert s.note_files(a)["claude-code/CLAUDE.md"] == s.start_note(a) and s.note_files(a)[v.NOTE_FILE] == v.agent_note(a)


# --- replaced: where the agent has a way, and the note stays ------------------------------------------------------------

@pytest.mark.parametrize("agent", REPLACING)
def test_instructions_that_replace_take_the_built_in_prompts_place_and_the_note_stays(home, agent):
    a = begin(agent, "--instructions", "Rules replace")
    assert s.instructions_replace(a) and s.instructions_appended(a) is None
    assert s.start_note(a) == P_INTRO().LINE  # sandbox-ai's own note, without the instructions
    files, command, env = seen(a)
    words = list(map(str, command))
    if agent == "claude":
        assert command[command.index("--system-prompt") + 1] == TEXT
        assert files["claude-code/CLAUDE.md"] == P_INTRO().LINE and TEXT not in files["claude-code/CLAUDE.md"]
    elif agent == "codex":
        assert command[command.index("model_instructions_file=" + s.toml_string(INSTRUCTIONS_PATH)) - 1] == "-c"
        assert files["instructions.md"] == TEXT
        assert "developer_instructions=" + s.toml_string(P_INTRO().LINE) in words  # (the note, a developer message)
    elif agent == "opencode":
        content = json.loads(env["OPENCODE_CONFIG_CONTENT"])
        assert content["agent"] == {"build": {"prompt": "{file:" + INSTRUCTIONS_PATH + "}"},
                                    "plan": {"prompt": "{file:" + INSTRUCTIONS_PATH + "}"}}
        assert content["instructions"] == [P_INTRO().NOTE_PATH] and files["agent-note.md"] == P_INTRO().LINE
        assert files["instructions.md"] == TEXT
    elif agent == "qwen":
        assert env["QWEN_SYSTEM_MD"] == INSTRUCTIONS_PATH and files["instructions.md"] == TEXT
        assert command[command.index("--append-system-prompt") + 1] == P_INTRO().LINE
    elif agent in ("pi", "omp"):
        assert command[command.index("--system-prompt") + 1] == INSTRUCTIONS_PATH and files["instructions.md"] == TEXT
        assert json.loads(files[f"{agent}/sandbox-ai.json"])["instructions"] == P_INTRO().LINE
    elif agent == "letta":
        assert command[command.index("--system-custom") + 1] == TEXT
        assert json.loads(files["letta/sandbox-ai-start.json"])["note"] == P_INTRO().NOTE_PATH
        assert files["agent-note.md"] == P_INTRO().LINE
    elif agent == "vibe":  # an agent profile (VIBE_DEFAULT_AGENT) with the prompt file, read-only in ~/.vibe; the note stays a skill
        vibe = s.load_vibe_module()
        assert env["VIBE_DEFAULT_AGENT"] == vibe.INSTRUCTIONS_AGENT
        staging = home / "staging"
        staging.mkdir()
        mounts = s.vibe_instructions_mounts(a, staging)
        assert [target for _, target in mounts] == ["/root/.vibe/agents", "/root/.vibe/prompts"]
        profile = (mounts[0][0] / "sandbox-ai.toml").read_text()
        assert f'system_prompt_id = "{vibe.INSTRUCTIONS_PROMPT}"' in profile and TEXT not in profile
        assert (mounts[1][0] / f"{vibe.INSTRUCTIONS_PROMPT}.md").read_text() == TEXT + "\n"
        assert TEXT not in vibe.note_skill(s.start_note(a)) and P_INTRO().LINE in vibe.note_skill(s.start_note(a))
    elif agent == "dsh":
        rows = json.loads(files["dsh/sandbox-ai.patch.yml"])
        config = next(row for row in rows if row.get("id") == "system-prompt")["config"]
        assert config == {"personaPrefix": TEXT + "\n\n" + P_INTRO().LINE, "includeHarnessIdentity": False}
    if agent in P.REPLACE_FILE:
        assert files["instructions.md"] == TEXT
    else:  # (given as an argument, or in the agent's own configuration)
        assert "instructions.md" not in files
    # the text is where the agent replaces its prompt and nowhere else (not in the note, not appended a second time)
    holders = [name for name, text in files.items() if TEXT in text and name != "instructions.md"]
    assert holders == [], holders


@pytest.mark.parametrize("agent", APPENDING_ONLY)
def test_an_agent_without_a_way_to_replace_gets_them_appended_and_the_start_says_so(home, agent):
    a = begin(agent, "--no-intro", "--instructions", "Rules replace")
    assert s.instructions_on(a) and not s.instructions_replace(a) and s.instructions_appended(a) == TEXT
    assert s.start_note(a) == TEXT
    level, note = s.instructions_notes(a)[0]
    assert level == "warning" and "appended" in note and f"{agent} cannot" in note
    assert P.replace_support(agent)["why"] in note
    assert "instructions.md" not in s.note_files(a)


def test_instructions_that_only_append_are_a_note_and_the_plan_says_where(home):
    a = begin("claude", "--instructions", "Rules")
    (level, note), = s.instructions_notes(a)
    assert level == "note" and "Rules (" in note and "from the prompt library: Rules" in note
    assert "/etc/claude-code/CLAUDE.md" in note
    plan = s.instructions_plan(a)
    assert plan["mode"] == "appended" and plan["bytes"] == len(TEXT) and plan["applied"] and not plan["replace_asked"]


def test_with_replace_the_plan_says_replaced_and_what_stays(home):
    plan = s.instructions_plan(begin("codex", "--instructions", "Rules replace"))
    assert plan["mode"] == "replaced" and plan["replace_asked"]
    assert "model_instructions_file" in plan["where"] and "developer message" in plan["where"]


# --- who is told --------------------------------------------------------------------------------------------------------

def test_a_probe_a_helper_an_mcp_servers_sandbox_and_a_binary_get_none_of_it(home):
    for extra in (["--probe"], ["--helper-of", "x"], ["--mcp-socket-dir", "/tmp/x"]):
        a = begin("claude", "--instructions", "Rules replace", *extra)
        assert not s.instructions_on(a) and s.start_note(a) is None or TEXT not in (s.start_note(a) or "")
        assert s.instructions_arguments(a) == [] and s.instructions_notes(a) == []
    a = begin("claude", "--instructions", "Rules replace", "--binary", "/bin/true")
    assert not s.instructions_on(a) and s.instructions_replacement(a) is None  # (not the agent: sandbox-ai tells it nothing)


def test_without_instructions_nothing_changes(home):
    a = begin("claude", "--no-intro")
    assert a.instructions_doc is None and s.start_note(a) is None and s.instructions_plan(a) is None
    assert s.instructions_arguments(a) == [] and s.instructions_notes(a) == []


# --- a name, a file, your defaults, a project file ----------------------------------------------------------------------

def test_a_file_is_read_once_and_a_name_that_is_none_stops_the_start(home, tmp_path):
    rules = tmp_path / "rules.md"
    rules.write_text("Run the tests first.\n")
    a = begin("claude", "--no-intro", "--instructions", str(rules))
    assert s.start_note(a) == "Run the tests first." and a.instructions_doc["source"] == str(rules)
    rules.write_text("changed")  # (read at the start, once: the agent gets what was read)
    assert s.start_note(a) == "Run the tests first."
    with pytest.raises(ValueError, match="--instructions: no prompt 'Nothing'"):
        begin("claude", "--instructions", "Nothing")
    with pytest.raises(ValueError, match="is a prompt of kind task"):
        begin("claude", "--instructions", "Say hi")


def test_a_file_of_instructions_is_held_to_the_trees_the_agent_cannot_write_like_every_file_the_launcher_reads(home, tmp_path):
    """What the agent is told is the human's decision: a file in a workspace is one the agent can rewrite before the next
    start (replace: true: its own system prompt), so --instructions FILE is among host_sources like --rules and
    --upstream-ca (warned at the start); a library prompt is no file."""
    rules = tmp_path / "work" / "rules.md"
    rules.parent.mkdir()
    rules.write_text("Stay in scope.\n")
    a = begin("claude", "--no-intro", "--instructions", str(rules))
    assert (str(rules), "--instructions") in [(str(path), label) for path, label in s.host_sources(a)]
    assert "which the agent can change" in s.check_host_source(a, rules, "--instructions", trees=[rules.parent],
                                                              warn=lambda text: None)
    library = begin("claude", "--no-intro", "--instructions", "Rules")
    assert "--instructions" not in [label for _, label in s.host_sources(library)]


def test_a_file_in_a_private_location_is_not_what_an_agent_is_told(home):
    key = Path(os.environ["HOME"]) / ".ssh" / "notes.md"
    key.parent.mkdir()
    key.write_text("secret")
    with pytest.raises(ValueError, match="not for an agent to be told"):
        begin("claude", "--instructions", str(key))


@pytest.mark.parametrize("relative", [".config/gh/hosts.yml", ".cargo/credentials.toml", ".config/gcloud/credentials.db",
                                      ".composer/auth.json", ".password-store/work.gpg", ".m2/settings.xml",
                                      "projects/deploy.pem"])
def test_a_file_of_logins_or_tokens_is_not_what_an_agent_is_told(home, relative):
    """The user (2026-12-13): token files are refused too - beyond the private places (~/.ssh, ~/.aws), a file of logins,
    tokens or keys anywhere (its text would go to the model provider), however the start names it."""
    found = Path(os.environ["HOME"]) / relative
    found.parent.mkdir(parents=True, exist_ok=True)
    found.write_text("token: t0ps3cret\n")
    with pytest.raises(ValueError, match="not for an agent to be told"):
        begin("claude", "--instructions", str(found))


def test_an_ordinary_instructions_file_is_still_read(home):
    found = Path(os.environ["HOME"]) / "notes" / "house-rules.md"
    found.parent.mkdir()
    found.write_text("Write tests first.\n")
    a = begin("claude", "--instructions", str(found))
    assert "Write tests first." in (s.instructions_given(a) or {}).get("text", "")


def test_your_defaults_name_instructions_for_every_start_and_the_option_wins(home):
    path = Path(os.environ["XDG_CONFIG_HOME"]) / "sandbox-ai" / "defaults.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "instructions": "Rules"}))
    path.chmod(0o600)
    a = s.parse_args(["claude", "--backend", "podman", "--no-intro"])
    defaults = s.load_user_defaults(a)
    s.apply_prompt_library(a, defaults)
    assert s.start_note(a) == TEXT
    b = s.parse_args(["claude", "--backend", "podman", "--no-intro", "--instructions", "Code review"])
    s.apply_prompt_library(b, defaults)
    assert s.start_note(b) == P.find("Code review")["text"]
    for bad in (5, "", ["x"], "../not-absolute.md"):
        path.write_text(json.dumps({"version": 1, "instructions": bad}))
        with pytest.raises(ValueError, match="instructions"):
            s.load_user_defaults(s.parse_args(["claude", "--no-config"]))
    path.write_text(json.dumps({"version": 1, "instructions": "Gone"}))
    c = s.parse_args(["claude", "--backend", "podman"])
    with pytest.raises(ValueError, match="your default instructions names it"):
        s.apply_prompt_library(c, s.load_user_defaults(c))


def test_dsh_cannot_hold_double_braces_it_reads_them_as_a_variable(home):
    P.save({"name": "Braces", "kind": "instructions", "text": "Use {{name}} here."})
    with pytest.raises(ValueError, match="DeepSeek Harness reads"):
        begin("dsh", "--instructions", "Braces")
    assert s.start_note(begin("claude", "--no-intro", "--instructions", "Braces")) == "Use {{name}} here."


# --- --prompt: the first prompt in each agent's own form ----------------------------------------------------------------

FIRST = {"claude": ["Say hi to the human."], "codex": ["Say hi to the human."],
         "opencode": ["--prompt", "Say hi to the human."], "opencode2": ["--prompt", "Say hi to the human."],
         "hermes": ["chat", "--query=Say hi to the human."], "qwen": ["--prompt-interactive=Say hi to the human."],
         "goose": ["run", "--interactive", "--text=Say hi to the human."], "openhands": ["task", "--text=Say hi to the human."],
         "letta": ["-p", "--", "Say hi to the human."], "pi": ["--", "Say hi to the human."],
         "omp": ["--", "Say hi to the human."], "vibe": ["--", "Say hi to the human."],
         "zcode": ["--prompt=Say hi to the human."], "dsh": ["headless", "Say hi to the human."]}


@pytest.mark.parametrize("agent", AGENTS)
def test_prompt_by_name_is_the_agents_own_first_prompt(home, agent):
    a = begin(agent, "--prompt", "Say hi")
    if agent == "nanobot":
        assert a.agent_args[0] == "agent" and a.agent_args[1].endswith("\n\nSay hi to the human.")
    else:
        assert a.agent_args == FIRST[agent]
    assert a.prompt_task == {"text": "Say hi to the human.", "name": "Say hi"}


def test_prompt_text_stays_text_one_that_starts_with_a_dash_too(home):
    a = begin("claude", "--prompt=-fix the build\nthen stop")
    # (a space first: Claude Code's CLI reads an argument that starts with "-" as its options)
    assert a.agent_args == [" -fix the build\nthen stop"] and a.prompt_task == {"text": "-fix the build\nthen stop",
                                                                                 "name": None}
    assert begin("opencode", "--prompt", "Say hi, then wait.").agent_args == ["--prompt", "Say hi, then wait."]


def test_agent_arguments_after_the_dashes_win_and_it_is_said(home, capsys):
    a = s.parse_args(["claude", "--backend", "podman", "--prompt", "Say hi", "--", "-p", "other"])
    s.apply_prompt_library(a)
    assert a.agent_args == ["-p", "other"] and "agent arguments after -- are its own" in capsys.readouterr().err
    assert a.prompt_task["text"] == "Say hi to the human."


def test_a_resume_does_not_give_the_first_prompt_again(home):
    a = s.parse_args(["claude", "--backend", "podman", "--prompt", "Say hi", "--no-first-prompt"])
    s.apply_prompt_library(a)
    assert a.agent_args == [] and a.prompt_task is None
    with pytest.raises(ValueError, match="empty prompt"):
        begin("claude", "--prompt", "  ")


def test_the_resume_of_a_session_passes_the_internal_option_only_after_the_first_start():
    import inspect
    sessions = fm.s.load_sessions_module()
    launch = inspect.getsource(sessions.launch)
    assert '*(["--no-first-prompt"] if event != "start" else [])' in launch
    assert "--no-first-prompt" in s.CONFIG_FORBIDDEN  # (a project file cannot set it)


# --- the whole start: project file, preset, plan, the files the sandbox gets --------------------------------------------

@pytest.fixture(params=AGENTS)
def one(request, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    return make_matrix(request.param, "podman", tmp_path, monkeypatch, capsys)


def library(one):
    for entry in (("Rules", "instructions", False), ("Rules replace", "instructions", True)):
        P.save({"name": entry[0], "kind": entry[1], "text": TEXT, "replace": entry[2]})
    P.save({"name": "Say hi", "kind": "task", "text": "Say hi to the human."})


def test_a_whole_start_puts_the_instructions_in_the_session_directory(one):
    library(one)
    run = one.run("--instructions", "Rules replace")
    assert "applied" not in run.err and "instructions Rules replace (" in run.err
    if one.agent in REPLACING:
        assert ("instructions.md" in run.files) == (one.agent in P.REPLACE_FILE)
        assert run.files.get("instructions.md", TEXT) == TEXT and "replaces" in run.err
    else:
        assert "instructions.md" not in run.files and "warning: instructions Rules replace" in run.err
    plan = one.plan("--instructions", "Rules replace")["instructions"]
    assert plan["name"] == "Rules replace" and plan["mode"] == ("replaced" if one.agent in REPLACING else "appended")


def test_a_project_file_and_a_preset_carry_the_options(one):
    library(one)
    one.project_file({"options": ["--instructions", "Rules", "--prompt", "Say hi"]})
    plan = one.plan()
    assert plan["instructions"]["name"] == "Rules" and plan["first_prompt"]["name"] == "Say hi"
    assert plan["instructions"]["source"] == "the prompt library: Rules"
    # the command line's own win over the file's
    assert one.plan("--instructions", "Code review")["instructions"]["name"] == "Code review"


def test_a_project_file_may_not_hold_the_internal_option_nor_a_relative_file(one):
    one.project_file({"options": ["--no-first-prompt"]})
    with pytest.raises(ValueError, match="not allowed in a project configuration"):
        one.plan()
    one.project_file({"options": ["--instructions", "docs/rules.md"]})
    with pytest.raises(ValueError, match="use absolute paths"):
        one.plan()


def test_a_dry_run_without_the_library_has_none(one):
    plan = one.plan()
    assert plan["instructions"] is None and plan["first_prompt"] is None


# --- golden files: what each agent's generated configuration holds where the instructions land -------------------------------

GOLDEN = Path(__file__).resolve().parent / "golden" / "prompts"
MARKER = "Answer in German, one line."


def landing(a):
    """The parts of what the start gives the agent that hold the instructions (or say where the replacement is): the session
    files, the agent's own arguments and the environment - the configuration each agent reads them from."""
    files, command, env = seen(a)
    words = [str(word) for word in command]
    wanted = [word for index, word in enumerate(words)
              if MARKER in word or "instructions" in word.lower() or word in ("--system-prompt", "--system-custom")
              or (index and words[index - 1] in ("--system-prompt", "--system-custom"))]
    found = {"files": {name: text for name, text in sorted(files.items()) if MARKER in text or name == "instructions.md"},
             "command": wanted,
             "env": {name: value for name, value in sorted(env.items())
                     if MARKER in value or name in ("QWEN_SYSTEM_MD", "OPENCODE_CONFIG_CONTENT", "VIBE_DEFAULT_AGENT")}}
    if s.vibe_replaced(a):  # Vibe: a profile and its prompt file, staged and mounted read-only (not session files)
        with tempfile.TemporaryDirectory() as folder:
            found["staged"] = {target: {path.name: path.read_text() for path in sorted(source.iterdir())}
                               for source, target in s.vibe_instructions_mounts(a, Path(folder))}
    if a.agent == "vibe" and s.start_note(a):  # (the skill sandbox-ai-run, staged beside the kits': prepare_kits)
        found["skill"] = s.load_vibe_module().note_skill(s.start_note(a))
    if a.agent == "zcode" and s.start_note(a):  # (the same: a skill beside the kits')
        found["skill"] = s.load_zcode_module().note_skill(s.start_note(a))
    return found


def golden(name, document):
    text = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    path = GOLDEN / name
    if os.environ.get("UPDATE_GOLDEN"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    assert path.exists(), f"{name} has no golden file (UPDATE_GOLDEN=1 writes it)"
    assert text == path.read_text(), f"{name} differs from its golden file (UPDATE_GOLDEN=1 rewrites it)"


@pytest.fixture
def one_line_library(home):
    P.save({"name": "Gold", "kind": "instructions", "text": MARKER})
    P.save({"name": "Gold replace", "kind": "instructions", "text": MARKER, "replace": True})


@pytest.mark.parametrize("agent", AGENTS)
def test_golden_appended(one_line_library, agent):
    golden(f"{agent}.appended.json", landing(begin(agent, "--no-intro", "--instructions", "Gold")))


@pytest.mark.parametrize("agent", AGENTS)
def test_golden_replacing(one_line_library, agent):
    """(An agent without a way to replace has its prompt appended: its golden file is the appended one.)"""
    golden(f"{agent}.replacing.json", landing(begin(agent, "--no-intro", "--instructions", "Gold replace")))
