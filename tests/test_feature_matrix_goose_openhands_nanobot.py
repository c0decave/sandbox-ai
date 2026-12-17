"""Split out of test_feature_matrix.py: test_feature_matrix_goose_openhands_nanobot."""
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
from pathlib import Path  # noqa: F401
from test_feature_matrix import (  # noqa: F401
    fake_dev, gm, nm, om, s, scenarios,
)
from test_feature_matrix_display_policy_llm import (  # noqa: F401
    LLM_KEY, PLACEHOLDER, llm_endpoint,
)


# --- Goose (experimental): its variables, its system configuration, its features, telemetry, local models ----------

GOOSE, goose_scenario = scenarios()
GOOSE_MODULE = s.load_goose_module()


def goose_config(run):
    return json.loads(run.managed["goose"]["config.yaml"])


def goose_denied(run, prefix=""):
    """The hosts the proxy's ruleset telemetry refuses in this run (its rules' ids starting with PREFIX)."""
    return [host for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
            if rule["decision"] == "deny" and rule["id"].startswith(prefix)
            for host in (rule["host"] if isinstance(rule["host"], list) else [rule["host"]])]


@goose_scenario
def goose_starts_with_its_system_configuration(gm):
    """A plain start: no provider host of its own (Goose has no maker's model), the system configuration read-only
    at /etc/goose with the sandbox's mode and no keyring, the telemetry variables set, Goose itself as the command
    (no background part), the model catalog's download refused quietly by the proxy."""
    plan = gm.plan()
    assert plan["https_hosts"] == [] and plan["image"] == "localhost/goose-sandbox:latest"
    assert "experimental" not in plan["goose"] and plan["goose"]["enabled"] == [] and plan["goose"]["background"] == []
    assert set(plan["goose"]["off"]) == set(GOOSE_MODULE.FEATURES) and plan["goose"]["version"] == GOOSE_MODULE.VERSION
    run = gm.run()
    config = goose_config(run)
    assert config["GOOSE_MODE"] == "smart_approve" and config["GOOSE_TELEMETRY_ENABLED"] is False
    assert "extensions" not in config and "GOOSE_PROVIDER" not in config
    assert run.env["GOOSE_TELEMETRY_OFF"] == "1" and run.env["GOOSE_DISABLE_KEYRING"] == "1"
    assert "GOOSE_MODE" not in run.env, "the sandbox's mode is the configuration's; -D sets auto"
    assert ("dst=/etc/goose,ro" if gm.backend == "podman" else "/goose /etc/goose") in run.joined
    command = run.config["command"]
    assert command[0].endswith("goose") and command[1:] == []
    assert "models.dev" in goose_denied(run), "its model catalog's download: refused quietly"
    assert "live-tested" not in run.err


@goose_scenario
def goose_features_open_only_their_hosts(gm):
    """--goose-enable: each feature's hosts pinned like --allow-host, the Telegram gateway's bot token from its
    secret, the background parts started before Goose (goose serve on the loopback, the gateway), the rest off."""
    plan = gm.plan("--goose-enable", "local-inference,model-catalog")
    assert plan["https_hosts"] == [*GOOSE_MODULE.FEATURES["local-inference"]["hosts"], "models.dev"]
    assert [entry["feature"] for entry in plan["goose"]["enabled"]] == ["local-inference", "model-catalog"]
    assert "api.telegram.org" not in plan["https_hosts"] and "github.com" not in plan["https_hosts"]
    run = gm.run("--goose-enable", "model-catalog")
    assert "models.dev" not in goose_denied(run), "opened: no longer refused"
    gm.refused("--goose-enable", "docker", match="not a Goose feature")
    gm.refused("--goose-enable", "updates", "--offline", match="needs the network")
    gm.refused("--goose-enable", "updates", "--mode", "high", match="widens the security mode high")


@goose_scenario
def goose_runs_its_scheduler_and_gateway_in_the_background(gm):
    s.load_secret_store_module().main(["set", "goose_telegram", "--from-env", "GOOSE_FAKE_BOT"], out=lambda line: None)
    plan = gm.plan("--goose-enable", "scheduler,gateway:telegram")
    assert plan["https_hosts"] == ["api.telegram.org"] and plan["goose"]["background"] == ["gateway", "serve"]
    run = gm.run("--goose-enable", "scheduler", "--goose-enable", "gateway:telegram", agent_args=["session"])
    command = run.config["command"]
    assert command[:2] == ["/bin/sh", "-c"] and command[3].endswith("goose") and command[4:] == ["session"]
    script = command[2]
    assert 'serve --host 127.0.0.1 --port 3284' in script and 'gateway start --bot-token "$TELEGRAM_BOT_TOKEN"' in script
    assert script.rstrip().endswith('exec "$0" "$@"') and "GOOSE_SERVER__SECRET_KEY=" in script
    assert run.env["TELEGRAM_BOT_TOKEN"] == os.environ["GOOSE_FAKE_BOT"], "the secret, as --secret-env gives it"


@goose_scenario
def goose_refuses_what_it_cannot_do_here(gm):
    """Rules for its own tools (the mode paranoid), --goose-enable for another agent, a subcommand of a feature that
    is off, goose serve on another address; a real start needs no opt-in."""
    rules = gm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = gm.run("--rules", str(rules))  # rules for its own tools: sandbox-ai's plugin in /etc/goose
    hooks = json.loads(run.managed["goose"]["sandbox-ai-hooks/hooks/hooks.json"])["hooks"]
    assert hooks["PreToolUse"][0]["hooks"][0]["command"].endswith("--internal-hook goose PreToolUse")
    assert run.config["hooks"]["agent"] == "goose"
    for args, why in ((["update"], "needs --goose-enable updates"), (["local-models", "search", "x"], "local-inference"),
                      (["gateway", "start", "telegram"], "gateway:telegram"),
                      (["serve", "--host", "0.0.0.0"], "loopback only"),
                      (["serve", "--dangerously-unauthenticated"], "keeps its key")):
        with pytest.raises(ValueError, match=why):
            gm.run(agent_args=args)
    gm.run(agent_args=["run", "--text", "update the readme"])  # a word of the task is no subcommand
    gm.run("--goose-enable", "updates", agent_args=["update"])
    assert "experimental" not in gm.plan()["goose"]
    assert "live-tested" not in gm.run().err


@goose_scenario
def goose_telemetry_is_never_switchable(gm):
    """The user's rule: Goose's telemetry is always off. With every feature on and --telemetry on the plan opens no
    telemetry host; the variables and the proxy's refusal hold; what would open or hide them is refused."""
    s.load_secret_store_module().main(["set", "goose_telegram", "--from-env", "GOOSE_FAKE_BOT"], out=lambda line: None)
    every = ",".join(GOOSE_MODULE.FEATURES)
    plan = gm.plan("--goose-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"]:
        assert not any(GOOSE_MODULE.host_matches_any(host, telemetry) for telemetry in GOOSE_MODULE.TELEMETRY_HOSTS)
    assert plan["goose"]["telemetry"]["switchable"] is False
    assert plan["goose"]["telemetry"]["blocked_hosts"] == list(GOOSE_MODULE.TELEMETRY_HOSTS)
    run = gm.run("--goose-enable", every, "--telemetry", "on")
    for key, value in GOOSE_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    assert goose_config(run)["GOOSE_TELEMETRY_ENABLED"] is False
    assert sorted(goose_denied(run, "telemetry-goose-")) == sorted(GOOSE_MODULE.rule_hosts())
    gm.refused("--allow-host", "us.i.posthog.com", match="telemetry is always off")
    gm.refused("--allow-host", "*.posthog.com", match="telemetry is always off")
    gm.refused("--no-inspect", "us.i.posthog.com", match="telemetry")
    gm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@goose_scenario
def goose_gets_the_mcp_servers_as_extensions(gm):
    run = gm.run("--mcp", "demo")
    extension = goose_config(run)["extensions"]["demo"]
    assert extension["type"] == "stdio" and extension["cmd"] == "python3"
    assert extension["args"] == s.mcp_bridge_args("demo") and extension["enabled"] is True
    assert "--mcp-config" not in run.config["command"]


@goose_scenario
def goose_model_effort_skip_permissions_and_api_keys(gm):
    """--model and --effort as Goose's variables (no option of its own at the top), -D its mode auto, an Anthropic
    key's start with the provider anthropic in the system configuration."""
    run = gm.run("--model", "claude-sonnet-4-5", "--effort", "high", "--dangerously-skip-permissions")
    assert run.env["GOOSE_MODEL"] == "claude-sonnet-4-5" and run.env["GOOSE_THINKING_EFFORT"] == "high"
    assert run.env["GOOSE_MODE"] == "auto" and "--model" not in run.config["command"]
    gm.refused("--effort", "xhigh", match="--effort for goose is one of")
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    run = gm.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
    assert goose_config(run)["GOOSE_PROVIDER"] == "anthropic"
    assert run.env["ANTHROPIC_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], "a placeholder, the key on the wire only"


@goose_scenario
def goose_with_a_local_model(gm):
    """--llm: Goose's OpenAI provider at the server's /v1 URL with the model, the placeholder as key, the loop
    guard's turn limit and its instructions in every turn (a read-only file in /etc/goose); nothing in the HOME."""
    if gm.backend == "bwrap":
        llm_endpoint(gm, url="http://10.0.0.5:11434")
    else:
        llm_endpoint(gm, url="http://127.0.0.1:11434")
    plan = gm.plan("--llm", "gpu")
    assert plan["llm"]["config"].startswith("environment") and plan["llm"]["api"] == "openai-chat"
    run = gm.run("--llm", "gpu")
    url = plan["llm"]["agent_url"]
    assert run.env["GOOSE_PROVIDER"] == "openai" and run.env["GOOSE_MODEL"] == "qwen3:8b"
    assert run.env["OPENAI_BASE_URL"] == url and run.env["OPENAI_API_KEY"] == PLACEHOLDER
    assert int(run.env["GOOSE_MAX_TURNS"]) > 0 and run.env["GOOSE_MOIM_MESSAGE_FILE"] == GOOSE_MODULE.LOOP_FILE
    assert run.managed["goose"]["sandbox-ai-loop-guard.md"] == s.load_llm_module().LOOP_TEXT
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)
    off = gm.run("--llm", "gpu", "--llm-param", "loop_guard=off")
    assert "GOOSE_MAX_TURNS" not in off.env and "GOOSE_MOIM_MESSAGE_FILE" not in off.env
    assert "sandbox-ai-loop-guard.md" not in off.managed["goose"]


@goose_scenario
def goose_presets_start(gm):
    """Coding with Goose (Anthropic's API by its key, PyPI, npm, GitHub) and Goose with a local model (only the
    server, the loop guard on): a dry run and a whole start each."""
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    plan = gm.plan("--preset", "coding-goose")
    assert "api.anthropic.com" in plan["https_hosts"] and "pypi.org" in plan["https_hosts"]
    assert goose_config(gm.run("--preset", "coding-goose"))["GOOSE_PROVIDER"] == "anthropic"
    if gm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = gm.plan("--preset", "goose-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"].startswith("environment")
    run = gm.run("--preset", "goose-local-llm")
    assert run.env["OPENAI_BASE_URL"] == "http://127.0.0.1:1234/v1" and run.env["GOOSE_MODEL"] == "qwen/qwen3-coder-30b"


@goose_scenario
def goose_at_openrouter(gm):
    """--llm at OpenRouter: Goose's OpenAI provider at https://openrouter.ai/api/v1; only OpenRouter's /api is open,
    the key on the wire only."""
    llm_endpoint(gm, name="openrouter", kind="openai-compatible", url="https://openrouter.ai/api/v1",
                 model="anthropic/claude-sonnet-5.5")
    plan = gm.plan("--llm", "openrouter", "--no-provider-defaults")
    assert plan["https_hosts"] == ["openrouter.ai"] and plan["llm"]["agent_url"] == "https://openrouter.ai/api/v1"
    run = gm.run("--llm", "openrouter", "--no-provider-defaults")
    assert run.env["OPENAI_BASE_URL"] == "https://openrouter.ai/api/v1" and run.env["GOOSE_PROVIDER"] == "openai"
    assert run.proxy["llm"][0]["placeholder"] == PLACEHOLDER and run.proxy["llm"][0]["key"] == LLM_KEY
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)


# --- OpenHands (experimental): its settings, its variables, its features, telemetry, local models ------------------

OPENHANDS, openhands_scenario = scenarios()
OPENHANDS_MODULE = s.load_openhands_module()


def openhands_settings(run):
    return json.loads(run.managed["openhands"]["settings.json"])


@openhands_scenario
def openhands_starts_its_canvas_with_its_settings(om):
    """A plain start: no provider host of its own, the settings its start applies read-only at /etc/openhands (the
    approvals on, the consent denied), the variables that pin the reviewed release, the local runtime and its
    telemetry, and the Canvas on the sandbox's loopback as the command."""
    plan = om.plan()
    assert plan["https_hosts"] == [] and plan["image"] == "localhost/openhands-sandbox:latest"
    assert "experimental" not in plan["openhands"] and plan["openhands"]["enabled"] == []
    assert set(plan["openhands"]["off"]) == set(OPENHANDS_MODULE.FEATURES)
    assert plan["openhands"]["web_ui"] == "http://127.0.0.1:8000/" and plan["openhands"]["runtime"] == "local"
    run = om.run()
    settings = openhands_settings(run)
    assert settings["conversation_settings_diff"] == {"confirmation_mode": True, "security_analyzer": "llm"}
    assert settings["misc_settings_diff"]["telemetry"] == {"consent": "denied", "managed": True}
    assert settings["agent_settings_diff"] == {}
    assert run.env["OH_CONVERSATION_RUNTIME"] == "local" and run.env["DO_NOT_TRACK"] == "1"
    assert run.env["OH_AGENT_SERVER_VERSION"] == OPENHANDS_MODULE.SERVER_VERSION
    assert "SANDBOX_AI_OPENHANDS_AUTOMATIONS" not in run.env
    assert ("dst=/etc/openhands,ro" if om.backend == "podman" else "/openhands /etc/openhands") in run.joined
    command = run.config["command"]
    assert command[0].endswith("openhands") and command[1:] == ["--host", "127.0.0.1", "--port", "8000"]
    assert "live-tested" not in run.err
    task = om.run(agent_args=["task", "--text=fix the tests"])
    assert task.config["command"][1:] == ["task", "--text=fix the tests"]


@openhands_scenario
def openhands_features_open_only_their_hosts(om):
    """--openhands-enable: model-catalog opens only raw.githubusercontent.com, automations opens nothing and starts
    the automation backend (a variable for the image's uvx); the rest off."""
    plan = om.plan("--openhands-enable", "automations,model-catalog")
    assert plan["https_hosts"] == ["raw.githubusercontent.com"]
    assert [entry["feature"] for entry in plan["openhands"]["enabled"]] == ["automations", "model-catalog"]
    run = om.run("--openhands-enable", "automations")
    assert run.env["SANDBOX_AI_OPENHANDS_AUTOMATIONS"] == "1" and run.env["LITELLM_LOCAL_MODEL_COST_MAP"] == "True"
    assert om.plan("--openhands-enable", "automations")["https_hosts"] == []
    om.refused("--openhands-enable", "docker", match="not an OpenHands feature")
    om.refused("--openhands-enable", "model-catalog", "--offline", match="needs the network")
    om.refused("--openhands-enable", "model-catalog", "--mode", "high", match="widens the security mode high")


@openhands_scenario
def openhands_refuses_what_it_cannot_do_here(om):
    """Rules for its own tools (the mode paranoid), --openhands-enable for another agent, the Canvas' public mode or
    another address, another automation source; a real start needs no opt-in."""
    om.refused("--mode", "paranoid", match="cannot be enforced for OpenHands: its agent server 1.58.1 takes hooks only with each conversation")
    for args, why in ((["--public"], "no public mode"), (["--host", "0.0.0.0"], "loopback only"),
                      (["--automation-ref", "main"], "reviewed release only")):
        with pytest.raises(ValueError, match=why):
            om.run(agent_args=args)
    om.run(agent_args=["task", "--text=--public is not an option here"])  # a task's text is no option
    assert "experimental" not in om.plan()["openhands"]
    assert "live-tested" not in om.run().err


@openhands_scenario
def openhands_telemetry_is_never_switchable(om):
    """The user's rule: OpenHands' telemetry is always off. With every feature on and --telemetry on the plan opens
    no telemetry host; the variables, the consent and the proxy's refusal hold; what would open or hide them is
    refused."""
    every = ",".join(OPENHANDS_MODULE.FEATURES)
    plan = om.plan("--openhands-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"]:
        assert not any(OPENHANDS_MODULE.host_matches_any(host, telemetry)
                       for telemetry in OPENHANDS_MODULE.TELEMETRY_HOSTS)
    assert plan["openhands"]["telemetry"]["switchable"] is False
    assert plan["openhands"]["telemetry"]["blocked_hosts"] == list(OPENHANDS_MODULE.TELEMETRY_HOSTS)
    run = om.run("--openhands-enable", every, "--telemetry", "on")
    for key, value in OPENHANDS_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    assert openhands_settings(run)["misc_settings_diff"]["telemetry"]["consent"] == "denied"
    assert sorted(goose_denied(run, "telemetry-openhands-")) == sorted(OPENHANDS_MODULE.rule_hosts())
    om.refused("--allow-host", "us.i.posthog.com", match="telemetry is always off")
    om.refused("--allow-host", "z.openhands.dev", match="telemetry is always off")
    om.refused("--allow-domain", "openhands.dev", match="telemetry is always off")
    om.refused("--no-inspect", "api.lmnr.ai", match="telemetry")
    om.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@openhands_scenario
def openhands_gets_the_mcp_servers_in_its_settings(om):
    run = om.run("--mcp", "demo")
    settings = openhands_settings(run)
    server = settings["agent_settings_diff"]["mcp_config"]["demo"]
    assert server["transport"] == "stdio" and server["command"] == "python3"
    assert server["args"] == s.mcp_bridge_args("demo") and settings["sandbox_ai"] == {"mcp": ["demo"]}


@openhands_scenario
def openhands_model_effort_skip_permissions_and_api_keys(om):
    """--model and --effort in its settings (no option of the Canvas), -D its confirmation mode off, an Anthropic
    key's start with LiteLLM's anthropic/ model and the placeholder as the LLM's key."""
    run = om.run("--model", "claude-sonnet-4-5", "--effort", "high", "--dangerously-skip-permissions")
    settings = openhands_settings(run)
    assert settings["agent_settings_diff"]["llm"] == {"model": "claude-sonnet-4-5", "reasoning_effort": "high"}
    assert settings["conversation_settings_diff"]["confirmation_mode"] is False
    assert "--model" not in run.config["command"]
    om.refused("--effort", "max", match="--effort for openhands is one of")
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    run = om.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY", "--model", "claude-opus-5-5")
    llm_settings = openhands_settings(run)["agent_settings_diff"]["llm"]
    assert llm_settings["model"] == "anthropic/claude-opus-5-5"
    assert llm_settings["api_key"] == run.env["ANTHROPIC_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], \
        "a placeholder, the key on the wire only"


@openhands_scenario
def openhands_with_a_local_model(om):
    """--llm: LiteLLM's OpenAI provider at the server's /v1 URL with the model, the placeholder as key, the loop
    guard's turn limit and instructions, all in the settings its start applies; nothing in the HOME."""
    if om.backend == "bwrap":
        llm_endpoint(om, url="http://10.0.0.5:11434")
    else:
        llm_endpoint(om, url="http://127.0.0.1:11434")
    plan = om.plan("--llm", "gpu")
    assert plan["llm"]["config"] == OPENHANDS_MODULE.SETTINGS and plan["llm"]["api"] == "openai-chat"
    run = om.run("--llm", "gpu")
    settings = openhands_settings(run)
    llm_settings = settings["agent_settings_diff"]["llm"]
    assert llm_settings["model"] == "openai/qwen3:8b" and llm_settings["base_url"] == plan["llm"]["agent_url"]
    assert llm_settings["api_key"] == PLACEHOLDER
    assert settings["conversation_settings_diff"]["max_iterations"] > 0
    assert settings["agent_settings_diff"]["agent_context"]["system_message_suffix"] == \
        s.load_llm_module().LOOP_TEXT
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)
    off = openhands_settings(om.run("--llm", "gpu", "--llm-param", "loop_guard=off"))
    assert "max_iterations" not in off["conversation_settings_diff"]
    assert "agent_context" not in off["agent_settings_diff"]


@openhands_scenario
def openhands_presets_start(om):
    """Coding with OpenHands (Anthropic's API by its key, PyPI, npm, GitHub, its UI on the loopback) and OpenHands with
    a local model (only the server, the loop guard on): a start and a dry run."""
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    plan = om.plan("--preset", "coding-openhands")
    assert "pypi.org" in plan["https_hosts"] and plan["openhands"]["web_ui"]
    assert "api.anthropic.com" in plan["https_hosts"]
    assert openhands_settings(om.run("--preset", "coding-openhands"))["conversation_settings_diff"]["confirmation_mode"]
    if om.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = om.plan("--preset", "openhands-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"] == OPENHANDS_MODULE.SETTINGS


@openhands_scenario
def openhands_at_openrouter(om):
    """--llm at OpenRouter: LiteLLM's OpenAI provider at https://openrouter.ai/api/v1; only OpenRouter is open,
    the key on the wire only."""
    llm_endpoint(om, name="openrouter", kind="openai-compatible", url="https://openrouter.ai/api/v1",
                 model="anthropic/claude-sonnet-5.5")
    plan = om.plan("--llm", "openrouter", "--no-provider-defaults")
    assert plan["https_hosts"] == ["openrouter.ai"] and plan["llm"]["agent_url"] == "https://openrouter.ai/api/v1"
    run = om.run("--llm", "openrouter", "--no-provider-defaults")
    llm_settings = openhands_settings(run)["agent_settings_diff"]["llm"]
    assert llm_settings["base_url"] == "https://openrouter.ai/api/v1"
    assert llm_settings["model"] == "openai/anthropic/claude-sonnet-5.5"
    assert run.proxy["llm"][0]["placeholder"] == PLACEHOLDER and run.proxy["llm"][0]["key"] == LLM_KEY
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)


# --- nanobot (experimental): sandbox-ai's settings for it, its features, telemetry, local models -----------------------

NANOBOT, nanobot_scenario = scenarios()
NANOBOT_MODULE = s.load_nanobot_module()


def nanobot_settings(run):
    return json.loads(run.managed["nanobot"]["sandbox-ai.json"])


@nanobot_scenario
def nanobot_starts_with_its_settings(nm):
    """A plain start: no provider host of its own, sandbox-ai's settings and the script that lays them over nanobot's
    file read-only at /etc/nanobot (its own bwrap sandbox off, its servers on the loopback, no scheduled turns), the
    telemetry variables set, nanobot itself as the command, its update check refused quietly by the proxy."""
    plan = nm.plan()
    assert plan["https_hosts"] == [] and plan["image"] == "localhost/nanobot-sandbox:latest"
    assert "experimental" not in plan["nanobot"] and plan["nanobot"]["enabled"] == []
    assert set(plan["nanobot"]["off"]) == set(NANOBOT_MODULE.FEATURES)
    assert plan["nanobot"]["version"] == NANOBOT_MODULE.VERSION and plan["nanobot"]["own_sandbox"] == "off"
    run = nm.run()
    settings = nanobot_settings(run)
    assert settings["tools"]["exec"]["sandbox"] == "" and settings["gateway"]["host"] == "127.0.0.1"
    assert settings["gateway"]["heartbeat"]["enabled"] is False
    assert settings["agents"]["defaults"]["dream"]["enabled"] is False and "mcpServers" not in settings["tools"]
    assert run.managed["nanobot"]["pin_config.py"] == NANOBOT_MODULE.PIN_SCRIPT
    assert run.env["NANOBOT_TUI_NO_DOWNLOAD"] == "1" and run.env["LANGFUSE_SECRET_KEY"] == ""
    assert ("dst=/etc/nanobot,ro" if nm.backend == "podman" else "/nanobot /etc/nanobot") in run.joined
    command = run.config["command"]
    assert command[0].endswith("nanobot") and command[1:] == []
    denied = goose_denied(run, "nanobot-updates-")
    assert denied == ["raw.githubusercontent.com", "pypi.org"], "its update check: refused quietly"
    assert "live-tested" not in run.err


@nanobot_scenario
def nanobot_features_open_only_their_hosts(nm):
    """--nanobot-enable: each feature's hosts pinned like --allow-host and its settings, the rest off."""
    plan = nm.plan("--nanobot-enable", "web-search,web-reader")
    assert plan["https_hosts"] == [*NANOBOT_MODULE.FEATURES["web-search"]["hosts"],
                                   *NANOBOT_MODULE.FEATURES["web-reader"]["hosts"]]
    assert [entry["feature"] for entry in plan["nanobot"]["enabled"]] == ["web-search", "web-reader"]
    assert "api.telegram.org" not in plan["https_hosts"] and "pypi.org" not in plan["https_hosts"]
    run = nm.run("--nanobot-enable", "updates,scheduler")
    assert not goose_denied(run, "nanobot-updates-"), "opened: no longer refused"
    settings = nanobot_settings(run)
    assert settings["gateway"]["heartbeat"]["enabled"] is True and settings["agents"]["defaults"]["dream"]["enabled"]
    nm.refused("--nanobot-enable", "docker", match="not a nanobot feature")
    nm.refused("--nanobot-enable", "updates", "--offline", match="needs the network")
    nm.refused("--nanobot-enable", "updates", "--mode", "high", match="widens the security mode high")


@nanobot_scenario
def nanobot_telegram_channel_gets_its_token_from_a_secret(nm):
    s.load_secret_store_module().main(["set", "nanobot_telegram", "--from-env", "NANOBOT_FAKE_BOT"],
                                      out=lambda line: None)
    plan = nm.plan("--nanobot-enable", "gateway:telegram")
    assert plan["https_hosts"] == ["api.telegram.org"]
    run = nm.run("--nanobot-enable", "gateway:telegram")
    assert nanobot_settings(run)["channels"]["telegram"] == {"enabled": True, "token": "${TELEGRAM_BOT_TOKEN}"}
    assert run.env["TELEGRAM_BOT_TOKEN"] == os.environ["NANOBOT_FAKE_BOT"], "the secret, as --secret-env gives it"
    assert os.environ["NANOBOT_FAKE_BOT"] not in json.dumps(run.managed), "never in a file"


@nanobot_scenario
def nanobot_refuses_what_it_cannot_do_here(nm):
    """Rules for its own tools (the mode paranoid), a subcommand of a feature that is off, a server on another
    address, another configuration file; a real start needs no opt-in."""
    nm.refused("--mode", "paranoid", match="cannot be enforced for nanobot: version 0.4.0 has hooks only for Python programs")
    for args, why in ((["update"], "needs --nanobot-enable updates"), (["gateway", "--background"], "scheduler"),
                      (["serve", "--host", "0.0.0.0"], "loopback only"), (["--config", "/work/x.json"], "laid over")):
        with pytest.raises(ValueError, match=why):
            nm.run(agent_args=args)
    nm.run(agent_args=["agent", "-m", "update the readme"])  # a word of the task is no subcommand
    nm.run("--nanobot-enable", "updates", agent_args=["update", "--check"])
    assert nm.run(agent_args=["webui"]).config["command"][1:] == ["webui", "--no-open"]
    assert "live-tested" not in nm.run().err


@nanobot_scenario
def nanobot_telemetry_is_never_switchable(nm):
    """The user's rule: nanobot's telemetry is always off. With every feature on and --telemetry on the plan opens no
    telemetry host; the variables and the proxy's refusal hold; what would open or hide them is refused."""
    s.load_secret_store_module().main(["set", "nanobot_telegram", "--from-env", "NANOBOT_FAKE_BOT"],
                                      out=lambda line: None)
    every = ",".join(NANOBOT_MODULE.FEATURES)
    plan = nm.plan("--nanobot-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"]:
        assert not any(NANOBOT_MODULE.host_matches_any(host, telemetry) for telemetry in NANOBOT_MODULE.TELEMETRY_HOSTS)
    assert plan["nanobot"]["telemetry"]["switchable"] is False
    assert plan["nanobot"]["telemetry"]["blocked_hosts"] == list(NANOBOT_MODULE.TELEMETRY_HOSTS)
    run = nm.run("--nanobot-enable", every, "--telemetry", "on")
    for key, value in NANOBOT_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    assert sorted(goose_denied(run, "telemetry-nanobot-")) == sorted(NANOBOT_MODULE.rule_hosts())
    nm.refused("--allow-host", "cloud.langfuse.com", match="telemetry is always off")
    nm.refused("--allow-host", "*.sentry.io", match="telemetry is always off")
    nm.refused("--no-inspect", "us.i.posthog.com", match="telemetry")
    nm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@nanobot_scenario
def nanobot_gets_the_mcp_servers_through_the_bridge(nm):
    run = nm.run("--mcp", "demo")
    server = nanobot_settings(run)["tools"]["mcpServers"]["demo"]
    assert server["type"] == "stdio" and server["command"] == "python3" and server["args"] == s.mcp_bridge_args("demo")
    assert "--mcp-config" not in run.config["command"]


@nanobot_scenario
def nanobot_model_effort_and_api_keys(nm):
    """--model and --effort as settings (nanobot has no such options), -D changes nothing (it asks nothing), an
    Anthropic key's start with the provider anthropic and the placeholder as its key."""
    run = nm.run("--model", "claude-sonnet-4-5", "--effort", "high", "--dangerously-skip-permissions")
    defaults = nanobot_settings(run)["agents"]["defaults"]
    assert defaults["model"] == "claude-sonnet-4-5" and defaults["reasoningEffort"] == "high"
    assert "--model" not in run.config["command"] and run.config["command"][1:] == []
    nm.refused("--effort", "minimal", match="--effort for nanobot is one of")
    nm.run("--model", "x", agent_args=["agent", "-m", "hi"])  # its -m is a message, not a second model
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "NANOBOT_FAKE_BOT"],
                                      out=lambda line: None)
    run = nm.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
    settings = nanobot_settings(run)
    assert settings["agents"]["defaults"]["provider"] == "anthropic"
    assert settings["providers"]["anthropic"]["apiKey"] == run.env["ANTHROPIC_API_KEY"]
    assert os.environ["NANOBOT_FAKE_BOT"] not in json.dumps(run.managed) + json.dumps(run.env)


@nanobot_scenario
def nanobot_with_a_local_model(nm):
    """--llm: nanobot's custom provider at the server's /v1 URL with the model, the placeholder as key, the loop
    guard's step limit; nothing in variables or the HOME."""
    if nm.backend == "bwrap":
        llm_endpoint(nm, url="http://10.0.0.5:11434")
    else:
        llm_endpoint(nm, url="http://127.0.0.1:11434")
    plan = nm.plan("--llm", "gpu")
    assert plan["llm"]["config"] == NANOBOT_MODULE.SETTINGS and plan["llm"]["api"] == "openai-chat"
    run = nm.run("--llm", "gpu")
    settings = nanobot_settings(run)
    assert settings["providers"]["custom"] == {"apiBase": plan["llm"]["agent_url"], "apiKey": PLACEHOLDER}
    assert settings["agents"]["defaults"]["provider"] == "custom"
    assert settings["agents"]["defaults"]["model"] == "qwen3:8b"
    assert settings["agents"]["defaults"]["maxToolIterations"] > 0
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)
    off = nm.run("--llm", "gpu", "--llm-param", "loop_guard=off")
    assert "maxToolIterations" not in nanobot_settings(off)["agents"]["defaults"]


@nanobot_scenario
def nanobot_presets_start(nm):
    """Coding with nanobot (Anthropic's API by its key, PyPI, npm, GitHub) and nanobot with a local model (only the
    server, the loop guard on): a dry run and a whole start each."""
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "NANOBOT_FAKE_BOT"],
                                      out=lambda line: None)
    plan = nm.plan("--preset", "coding-nanobot")
    assert "api.anthropic.com" in plan["https_hosts"] and "pypi.org" in plan["https_hosts"]
    assert nanobot_settings(nm.run("--preset", "coding-nanobot"))["agents"]["defaults"]["provider"] == "anthropic"
    if nm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = nm.plan("--preset", "nanobot-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"] == NANOBOT_MODULE.SETTINGS
    settings = nanobot_settings(nm.run("--preset", "nanobot-local-llm"))
    assert settings["providers"]["custom"]["apiBase"] == "http://127.0.0.1:1234/v1"
    assert settings["agents"]["defaults"]["model"] == "qwen/qwen3-coder-30b"


@nanobot_scenario
def nanobot_at_openrouter(nm):
    """--llm at OpenRouter: nanobot's custom provider at https://openrouter.ai/api/v1; only OpenRouter's /api is open,
    the key on the wire only."""
    llm_endpoint(nm, name="openrouter", kind="openai-compatible", url="https://openrouter.ai/api/v1",
                 model="anthropic/claude-sonnet-5.5")
    plan = nm.plan("--llm", "openrouter", "--no-provider-defaults")
    assert plan["https_hosts"] == ["openrouter.ai"] and plan["llm"]["agent_url"] == "https://openrouter.ai/api/v1"
    run = nm.run("--llm", "openrouter", "--no-provider-defaults")
    assert nanobot_settings(run)["providers"]["custom"]["apiBase"] == "https://openrouter.ai/api/v1"
    assert run.proxy["llm"][0]["placeholder"] == PLACEHOLDER and run.proxy["llm"][0]["key"] == LLM_KEY
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)


@pytest.mark.parametrize("scenario", list(NANOBOT))
def test_nanobot(scenario, nm):
    NANOBOT[scenario](nm)
