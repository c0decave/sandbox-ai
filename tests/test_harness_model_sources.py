"""Every harness with every model source the start can be given (user report 2026-12-16: "check whether all our
harnesses/agents e.g. omp/pi/... work directly when you have set e.g. claude, codex, an LLM server ... OMP for example
then gets no config"; addendum: the settings must work directly, nothing to configure after the start).

The matrix is walked through the launcher's own preparation (parse_args, agent_files, prepare_home, agent_environment,
agent_command): what a harness would read at its first prompt. Sources: an OpenAI-compatible server (--llm), a cloud
provider's key that stays out of the sandbox (--api-key HOST=NAME), and none (a harness that has no login then says
how it gets a model). A harness that cannot use a source is listed with why (UNSUPPORTED): a new harness has to be
put into one of the two tables, so none ships unconfigured."""
import importlib.util
import json
import os
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("launcher_model_sources", "sandbox/agent_sandbox.py")
llm = load("llm_model_sources", "sandbox/llm.py")
models = load("cloud_models_model_sources", "sandbox/cloud_models.py")
AGENTS = tuple(s.AUTH_TARGETS)
KEY = "sandbox-ai-api-key-placeholder-{name}"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.setenv("HOME", str(tmp_path / "host"))
    (tmp_path / "host").mkdir()
    for name in ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_LLM_NO_CONTEXT_FETCH", "1")


def prepared(tmp_path, *argv):
    """(a, home): the start of ARGV prepared into a sandbox HOME of its own, as the launcher does it."""
    a = s.parse_args([*argv[:1], "--no-config", *argv[1:]])
    home = tmp_path / "sandbox-home"
    home.mkdir(mode=0o700, exist_ok=True)
    s.prepare_home(a, home)
    return a, home


def read_json(path):
    return json.loads(Path(path).read_text())


# --- Claude Code with an Anthropic API key -----------------------------------------------------------------------------

def test_claude_with_an_api_key_starts_without_its_setup_screens_and_the_key_question(tmp_path):
    """--api-key api.anthropic.com=ANTHROPIC_API_KEY: Claude Code got the variable and nothing else - with no login in
    its HOME its first start ran the setup (theme, login) and asked "Do you want to use this API key?" (its answer
    is remembered by the last 20 characters of the key)."""
    a, home = prepared(tmp_path, "claude", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
    state = read_json(home / ".claude.json")
    placeholder = KEY.format(name="ANTHROPIC_API_KEY")
    assert state["hasCompletedOnboarding"] is True and state["theme"]
    assert state["customApiKeyResponses"] == {"approved": [placeholder[-20:]], "rejected": []}
    assert s.agent_environment(a)["ANTHROPIC_API_KEY"] == placeholder


def test_claude_answers_the_key_question_for_a_key_of_env_too_and_keeps_its_own_answers(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fixture-key-for-the-test-0123456789")
    a, home = prepared(tmp_path, "claude", "--env", "ANTHROPIC_API_KEY")
    answers = read_json(home / ".claude.json")["customApiKeyResponses"]
    assert answers["approved"] == ["fixture-key-for-the-test-0123456789"[-20:]]
    # a second start of the same HOME with a key of another start: the earlier answers stay
    (home / ".claude.json").write_text(json.dumps({"customApiKeyResponses": {"approved": ["mine"], "rejected": ["x"]}}))
    a = s.parse_args(["claude", "--no-config", "--env", "ANTHROPIC_API_KEY"])
    s.prepare_home(a, home)
    answers = read_json(home / ".claude.json")["customApiKeyResponses"]
    assert answers["approved"] == ["mine", "fixture-key-for-the-test-0123456789"[-20:]] and answers["rejected"] == ["x"]


def test_claude_without_a_key_or_login_still_gets_its_own_setup(tmp_path):
    a, home = prepared(tmp_path, "claude")
    assert "hasCompletedOnboarding" not in read_json(home / ".claude.json")


def test_a_companion_claude_on_a_start_with_a_key_gets_the_same(tmp_path):
    a = s.parse_args(["goose", "--no-config", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY", "--with", "claude"])
    home = tmp_path / "sandbox-home"
    home.mkdir(mode=0o700)
    s.prepare_home(a, home)
    answers = read_json(home / ".claude.json")["customApiKeyResponses"]
    assert answers["approved"] == [KEY.format(name="ANTHROPIC_API_KEY")[-20:]]


# --- the model of a start that has a provider's key and names no model ---------------------------------------------------

def test_the_default_model_of_a_provider_is_one_the_agent_s_table_lists():
    for agent in ("goose", "openhands", "nanobot", "letta", "qwen"):
        for host in models.KEY_HOSTS:
            found = models.default_model(agent, host)
            if found is not None:
                assert models.find(agent, found) is not None and \
                    models.find(agent, found)["provider"] == models.KEY_HOSTS[host], (agent, host)
    # the launcher's own default for Anthropic's models, where the agent's table has it
    assert models.default_model("goose", "api.anthropic.com", "claude-opus-5-5") == "claude-opus-5-5"
    assert models.default_model("letta", "api.anthropic.com", "claude-opus-5-5") == "anthropic/claude-opus-5-5"
    assert models.default_model("openhands", "api.openai.com") == models.models("openhands")[
        [m["provider"] for m in models.models("openhands")].index("OpenAI")]["id"]
    assert models.default_model("goose", "api.deepseek.com") is None  # (the agent's table has no DeepSeek)
    assert models.default_model("goose", "example.org") is None


def started(agent, *options):
    """(a, files, environment, command): the start of AGENT with OPTIONS as the launcher prepares it for the sandbox."""
    a = s.parse_args([agent, "--no-config", *options])
    files = s.agent_files(a) if s.agent_managed(a) else {}
    return a, files, s.agent_environment(a), s.agent_command(a, agent)


ANTHROPIC = ["--api-key", "api.anthropic.com=ANTHROPIC_API_KEY"]
OPENAI = ["--api-key", "api.openai.com=OPENAI_API_KEY"]


def table_model(agent, host, prefer=None):
    return models.default_model(agent, host, prefer)


def test_goose_with_one_key_and_no_model_starts_with_a_model_of_that_provider(tmp_path):
    a, files, env, command = started("goose", *ANTHROPIC)
    assert env["GOOSE_MODEL"] == "claude-opus-5-5" == table_model("goose", "api.anthropic.com", "claude-opus-5-5")
    assert 'GOOSE_PROVIDER": "anthropic"' in files["goose/config.yaml"]
    assert started("goose", *OPENAI)[2]["GOOSE_MODEL"] == table_model("goose", "api.openai.com")
    assert started("goose", *ANTHROPIC, "--model", "mine")[2]["GOOSE_MODEL"] == "mine"  # your --model wins


def test_openhands_with_one_key_and_no_model_starts_with_a_model_of_that_provider():
    settings = json.loads(started("openhands", *ANTHROPIC)[1]["openhands/settings.json"])["agent_settings_diff"]["llm"]
    assert settings["model"] == "anthropic/claude-opus-5-5" and settings["api_key"] == KEY.format(name="ANTHROPIC_API_KEY")
    settings = json.loads(started("openhands", *OPENAI)[1]["openhands/settings.json"])["agent_settings_diff"]["llm"]
    assert settings["model"] == table_model("openhands", "api.openai.com")


def test_nanobot_with_a_deepseek_key_and_no_model_does_not_start_with_the_anthropic_default():
    config = json.loads(started("nanobot", "--api-key", "api.deepseek.com=DEEPSEEK_API_KEY")[1]["nanobot/sandbox-ai.json"])
    assert config["agents"]["defaults"]["provider"] == "deepseek"
    assert config["agents"]["defaults"]["model"] == table_model("nanobot", "api.deepseek.com")


def test_letta_with_one_key_and_no_model_creates_its_agent_with_a_model_of_that_provider():
    a, files, env, command = started("letta", *ANTHROPIC)
    assert command[-2:] == ["--model", "anthropic/claude-opus-5-5"]
    assert json.loads(files["letta/sandbox-ai-start.json"])["model"] == "anthropic/claude-opus-5-5"


def test_qwen_with_a_dashscope_key_selects_its_openai_auth_with_the_provider_and_a_model():
    a, files, env, command = started("qwen", "--api-key", "dashscope.aliyuncs.com=DASHSCOPE_API_KEY")
    settings = json.loads(files["qwen/settings.json"])
    model = table_model("qwen", "dashscope.aliyuncs.com")
    assert settings["security"]["auth"]["selectedType"] == "openai" and settings["model"]["name"] == model
    entry = settings["modelProviders"]["openai"][0]
    assert entry["id"] == model and entry["envKey"] == "DASHSCOPE_API_KEY"
    assert entry["baseUrl"] == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    assert env["DASHSCOPE_API_KEY"] == KEY.format(name="DASHSCOPE_API_KEY") and command[command.index("--model") + 1] == model
    # OpenAI's key needs a model of your own (Qwen Code's table lists none of OpenAI's): its provider is there all the same
    settings = json.loads(started("qwen", *OPENAI, "--model", "gpt-x")[1]["qwen/settings.json"])
    assert settings["modelProviders"]["openai"][0]["baseUrl"] == "https://api.openai.com/v1"
    assert "modelProviders" not in json.loads(started("qwen", *OPENAI)[1]["qwen/settings.json"])  # no model, no entry


def test_two_keys_an_llm_or_a_key_under_another_variable_choose_no_model():
    assert s.key_model(s.parse_args(["goose", "--no-config", *ANTHROPIC, *OPENAI])) is None
    assert s.key_model(s.parse_args(["goose", "--no-config", "--api-key", "api.anthropic.com=MY_KEY"])) is None
    assert s.key_model(s.parse_args(["claude", "--no-config", *ANTHROPIC])) is None  # (Claude Code chooses its own)


def test_a_companion_takes_its_own_default_and_the_leads_stays_as_named(tmp_path):
    a = s.parse_args(["claude", "--no-config", *ANTHROPIC, "--with", "goose"])
    view = s.companion_view(a, "goose")
    assert s.key_model(view) == "claude-opus-5-5" and getattr(s.keyed_view(a), "model", None) == a.model
    assert s.own_environment(view)["GOOSE_MODEL"] == "claude-opus-5-5"


def test_the_start_says_which_model_it_chose(capsys):
    a = s.parse_args(["goose", "--no-config", *ANTHROPIC])
    s.key_model_note(a)
    err = capsys.readouterr().err
    assert "Goose starts with claude-opus-5-5" in err and "--model" in err and "api.anthropic.com" in err
    s.key_model_note(s.parse_args(["goose", "--no-config", *ANTHROPIC, "--model", "mine"]))
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("host,variable", [("api.openai.com", "OPENAI_API_KEY"), ("openrouter.ai", "OPENROUTER_API_KEY")])
def test_a_key_whose_provider_has_no_default_model_says_the_start_needs_a_model(host, variable, capsys):
    """review 2026-12-17: Qwen Code with only an OpenAI or OpenRouter key and no --model started with no auth type, no
    provider and no model, and the start said nothing (Qwen Code's table lists no model of either)."""
    argv = ["qwen", "--no-config", "--api-key", f"{host}={variable}"]
    assert s.key_model(s.parse_args(argv)) is None
    s.key_model_note(s.parse_args(argv))
    err = capsys.readouterr().err
    assert f"note: Qwen Code starts with no model: {host}'s key has no default model" in err and "--model NAME" in err
    s.key_model_note(s.parse_args([*argv, "--model", "gpt-x"]))
    s.key_model_note(s.parse_args([*argv, "--dry-run"]))
    assert capsys.readouterr().err == ""


# --- a start whose harness has no login of its own and is given no model ---------------------------------------------

NO_LOGIN = tuple(agent for agent in AGENTS if agent in s.NO_LOGIN_AGENTS)


def said(capsys, *argv):
    a = s.parse_args([*argv[:1], "--no-config", *argv[1:]])
    s.no_model_note(a)
    return capsys.readouterr().err


@pytest.mark.parametrize("agent", NO_LOGIN)
def test_a_harness_without_a_login_that_is_given_no_model_says_how_it_gets_one(agent, capsys):
    """`sandbox-ai omp` alone started oh-my-pi with no provider and no word about it (user report 2026-12-16)."""
    err = said(capsys, agent, *(["--no-provider-defaults"] if agent == "opencode2" else []))
    title = s.AGENT_TITLES[agent]
    assert f"note: {title} has no login of its own" in err and "gets no model from this start" in err
    assert f"--llm NAME[:MODEL]" in err and "--api-key HOST=NAME[=SECRET]" in err


@pytest.mark.parametrize("agent", NO_LOGIN)
def test_the_note_is_not_said_where_the_start_gives_a_model_or_the_home_is_kept(agent, capsys, tmp_path):
    llm.main(["add", "gw", "--kind", "openai-compatible", "--url", "https://gw.example.org", "--model", "m"],
             out=lambda line: None)
    assert said(capsys, agent, "--llm", "gw") == ""
    usable = {"opencode2": "api.anthropic.com=ANTHROPIC_API_KEY", "goose": "api.anthropic.com=ANTHROPIC_API_KEY",
              "openhands": "api.anthropic.com=ANTHROPIC_API_KEY", "nanobot": "api.anthropic.com=ANTHROPIC_API_KEY",
              "letta": "api.anthropic.com=ANTHROPIC_API_KEY", "omp": "api.anthropic.com=ANTHROPIC_API_KEY",
              "vibe": "api.mistral.ai=MISTRAL_API_KEY", "zcode": "api.z.ai=ZAI_API_KEY"}[agent]
    assert said(capsys, agent, "--api-key", usable) == ""
    assert said(capsys, agent, "--state-dir", str(tmp_path / "kept")) == ""  # (what its /login kept is there)


def test_opencode_2_has_a_model_without_any_source_opencode_zen_s_free_ones(capsys):
    assert said(capsys, "opencode2") == ""  # its provider (opencode.ai) is open: models that need no account
    assert "OpenCode 2 has no login" in said(capsys, "opencode2", "--no-provider-defaults")


def test_a_key_the_harness_cannot_use_as_its_provider_is_said_too(capsys):
    err = said(capsys, "goose", "--api-key", "api.tavily.com=TAVILY_API_KEY")
    assert "Goose has no login of its own" in err and "api.tavily.com" in err and "api.anthropic.com" in err
    assert said(capsys, "omp", "--api-key", "api.tavily.com=TAVILY_API_KEY") == ""  # (it reads any provider's variable)


def test_harnesses_with_a_login_are_not_told(capsys):
    for agent in set(AGENTS) - set(NO_LOGIN):
        assert said(capsys, agent) == "", agent


# --- the guard: every harness with every source it can use ------------------------------------------------------------
#
# LLM server (--llm): every harness of the launcher (AUTH_TARGETS: a new one is in this test as it is added) gets, in
# what it reads at its first prompt - environment, command line, the session's read-only files, the files written into
# its HOME - the server's address, the model and the placeholder key (never the key), as the agent's own start and as
# an agent --with. The few that cannot be a companion (their model is chosen by an option of their command) are
# refused with the way out, not started unconfigured.

LLM_URL, LLM_MODEL, LLM_SECRET = "gw.example.org", "m1", "real-secret-value-not-for-the-agent-0123"
COMPANION_REFUSED = tuple(s.COMPANION_NEEDS_ARGUMENTS)


def served(*options):
    llm.load_secret_store_module().FileStore().set("GW_KEY", LLM_SECRET)
    lines = []
    assert llm.main(["add", "gw", "--kind", "openai-compatible", "--url", "https://" + LLM_URL, "--model", LLM_MODEL,
                     "--api-key-secret", "GW_KEY", *options], out=lines.append) == 0, lines


def harness_reads(a, home):
    """Everything the harness of the start A reads at its first prompt, as text: its variables, its command, the
    session's files (its read-only configuration) and the files prepare_home wrote into its HOME."""
    s.prepare_home(a, home)
    parts = [json.dumps(s.agent_environment(a), sort_keys=True), json.dumps(s.agent_command(a, a.agent))]
    for files in (s.hermes_files(a) if a.agent == "hermes" else s.agent_files(a) if s.agent_managed(a) else {},):
        parts += [f"{name}\n{text}" for name, text in files.items()]
    parts += [f"{path.relative_to(home)}\n{path.read_text()}" for path in sorted(home.rglob("*"))
              if path.is_file() and path.stat().st_size < 1 << 20 and path.name != s.STATE_LOCK]
    return "\n".join(parts)


@pytest.mark.parametrize("agent", AGENTS)
def test_every_harness_started_with_an_llm_server_reads_its_address_model_and_placeholder(agent, tmp_path):
    served()
    a = s.parse_args([agent, "--no-config", "--llm", "gw:" + LLM_MODEL, "--no-provider-defaults"])
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    text = harness_reads(a, home)
    assert LLM_URL in text, f"{agent}: the server's address is in nothing the harness reads"
    assert re.search(rf"(?<![A-Za-z0-9.-]){LLM_MODEL}(?![A-Za-z0-9.-])", text), f"{agent}: no model"
    assert llm.PLACEHOLDER in text or llm.KEY_VARIABLE in text, f"{agent}: no placeholder key"
    assert LLM_SECRET not in text and "GW_KEY" not in text.replace("SANDBOX_AI_LLM_KEY", ""), f"{agent}: the key reached it"


@pytest.mark.parametrize("agent", AGENTS)
def test_every_harness_with_an_llm_server_as_a_companion_is_configured_or_refused_with_the_way_out(agent, tmp_path):
    served()
    lead = "codex" if agent == "claude" else "claude"
    a = s.parse_args([lead, "--no-config", "--llm", "gw:" + LLM_MODEL, "--no-provider-defaults", "--with", agent])
    if agent in COMPANION_REFUSED:
        with pytest.raises(ValueError, match="cannot join") as refused:
            s.check_companions(a)
        assert "helper" in str(refused.value)  # (the way that works: --helper AGENT)
        return
    s.check_companions(a)
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    s.prepare_home(a, home)
    parts = [json.dumps(s.agent_environment(a), sort_keys=True), json.dumps(s.companion_tab_command(a, agent)),
             *[f"{name}\n{text}" for name, text in s.companion_files(a).items()],
             *[f"{path.relative_to(home)}\n{path.read_text()}" for path in sorted(home.rglob("*"))
               if path.is_file() and path.name != s.STATE_LOCK]]
    text = "\n".join(parts)
    assert LLM_URL in text and LLM_MODEL in text and LLM_SECRET not in text, agent


def test_the_harnesses_that_cannot_join_a_run_with_an_llm_server_are_the_ones_whose_model_is_a_command_option():
    assert set(COMPANION_REFUSED) == {"codex", "letta", "pi"}  # (a helper of their own sandbox works: tests/test_agents_with_llm.py)


# API keys that stay out of the sandbox (--api-key HOST=NAME): the providers each harness claims in the table of its
# models (sandbox-ai models) are the matrix. "native": the harness reads the provider's variable and picks the model
# itself (the start gives the variable, a placeholder, and opens the host); "written": the start also writes the
# provider and a model into the harness's configuration (the harness would otherwise start unconfigured).
KEY_MODE = {"claude": "native", "codex": "native", "opencode": "native", "opencode2": "native", "hermes": "native",
            "dsh": "native", "qwen": "written", "goose": "written", "openhands": "written", "nanobot": "written",
            "letta": "written", "pi": "native", "omp": "native", "vibe": "native", "zcode": "written"}
STANDARD_VARIABLE = {"api.anthropic.com": "ANTHROPIC_API_KEY", "api.openai.com": "OPENAI_API_KEY",
                     "openrouter.ai": "OPENROUTER_API_KEY", "generativelanguage.googleapis.com": "GEMINI_API_KEY",
                     "api.x.ai": "XAI_API_KEY", "api.deepseek.com": "DEEPSEEK_API_KEY",
                     "dashscope.aliyuncs.com": "DASHSCOPE_API_KEY", "api.mistral.ai": "MISTRAL_API_KEY",
                     "api.z.ai": "ZAI_API_KEY", "dashscope-intl.aliyuncs.com": "DASHSCOPE_API_KEY"}


def claimed_hosts(agent):
    """The hosts of the providers the table of cloud models lists for AGENT (the product's own claim)."""
    providers = {m["provider"] for m in models.models(agent)}
    return sorted(host for host, provider in models.KEY_HOSTS.items() if provider in providers)


def test_every_harness_is_in_the_key_matrix_and_every_provider_its_table_claims_has_a_key_route():
    assert set(KEY_MODE) == set(AGENTS), "a new harness: say whether its provider keys are native or written"
    assert set(models.known_ids()) == set(AGENTS)
    for host in models.KEY_HOSTS:
        assert host in STANDARD_VARIABLE, host
    assert {host for agent in AGENTS for host in claimed_hosts(agent)} <= set(STANDARD_VARIABLE)


CLAIMS = [(agent, host) for agent in AGENTS for host in claimed_hosts(agent)]


@pytest.mark.parametrize("agent,host", CLAIMS, ids=[f"{agent}-{host}" for agent, host in CLAIMS])
def test_every_provider_a_harness_claims_reaches_it_with_the_key_s_variable_and_the_host_open(agent, host, tmp_path):
    variable = s.key_hosts(agent).get(host) or STANDARD_VARIABLE[host]
    a = s.parse_args([agent, "--no-config", "--api-key", f"{host}={variable}"])
    env = s.agent_environment(a)
    assert env[variable] == KEY.format(name=variable)  # (the placeholder: the proxy puts the key in on the wire)
    assert host in a.allow_host
    if KEY_MODE[agent] != "written":
        return
    # (ZCode has no --model: its provider file names the model: "defaultModelSelection")
    model = "modelId" if agent == "zcode" else s.keyed_view(a).model
    assert model, f"{agent} with a key of {host} and no --model starts with no model"
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    text = harness_reads(a, home)
    assert KEY.format(name=variable) in text and model in text


def test_the_provider_files_of_zcode_carry_the_z_ai_key(tmp_path):
    a = s.parse_args(["zcode", "--no-config", "--api-key", "api.z.ai=ZAI_API_KEY"])
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    s.prepare_home(a, home)
    text = (home / ".zcode/v2/provider_config.json").read_text()
    assert KEY.format(name="ZAI_API_KEY") in text and "api.z.ai" in text


# --- review 2026-12-16 -----------------------------------------------------------------------------------------------

def test_the_note_names_the_model_a_companion_chose_where_the_lead_has_a_model_of_its_own(capsys):
    """claude --model X --with goose and a key: Goose takes its own default (a companion never has the lead's model),
    and the start says so as it does for a lead (the note looked at the lead's --model)."""
    a = s.parse_args(["claude", "--no-config", "--model", "sonnet", *ANTHROPIC, "--with", "goose"])
    assert s.key_model(s.companion_view(a, "goose")) == "claude-opus-5-5"
    s.key_model_note(a)
    assert "Goose starts with claude-opus-5-5" in capsys.readouterr().err


@pytest.mark.parametrize("agent,where", [("goose", "goose/config.yaml"), ("openhands", "openhands/settings.json"),
                                         ("nanobot", "nanobot/sandbox-ai.json"), ("qwen", "qwen/settings.json")])
def test_a_key_host_written_with_a_trailing_dot_gives_the_provider_and_the_model_together(agent, where):
    """--api-key HOST.=NAME is HOST for the proxy (api_key_values strips the dot): the agent's provider follows the
    same reading as its model (a model of a provider the agent was not given is no start)."""
    host = "dashscope.aliyuncs.com" if agent == "qwen" else "api.anthropic.com"
    variable = "DASHSCOPE_API_KEY" if agent == "qwen" else "ANTHROPIC_API_KEY"
    plain = started(agent, "--api-key", f"{host}={variable}")
    dotted = started(agent, "--api-key", f"{host}.={variable}")
    assert dotted[1][where] == plain[1][where]
    assert dotted[2].get("GOOSE_PROVIDER") == plain[2].get("GOOSE_PROVIDER")
    assert dotted[2].get("GOOSE_MODEL") == plain[2].get("GOOSE_MODEL")
