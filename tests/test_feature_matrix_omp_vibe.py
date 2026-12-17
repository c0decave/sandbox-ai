"""Split out of test_feature_matrix.py: test_feature_matrix_omp_vibe."""
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import types  # noqa: F401
from pathlib import Path  # noqa: F401
from test_feature_matrix import (  # noqa: F401
    fake_dev, m, omm, pm, s, scenarios, vbm,
)
from test_feature_matrix_network_git import (  # noqa: F401
    APPROVALS, GIT, NETWORK, PROXY,
)
from test_feature_matrix_kits_state_devices import (  # noqa: F401
    DEVICES, KITS, LIMITS, STARTS, STATE,
)
from test_feature_matrix_display_policy_llm import (  # noqa: F401
    AGENT, DISPLAY, LLM, LLM_KEY, LOGS, MCP, PLACEHOLDER, POLICY, PROJECT, SUBNET, llm_endpoint,
)
from test_feature_matrix_vpn_presets import (  # noqa: F401
    PRESETS_TABLE, VPN, table_test,
)
from test_feature_matrix_goose_openhands_nanobot import (  # noqa: F401
    goose_denied,
)


# --- oh-my-pi: its settings layer, plugin and extension, its features, telemetry (every phone-home), --llm, presets ---

OMP, omp_scenario = scenarios()
OMP_MODULE = s.load_omp_module()


def omp_layer(run):
    return json.loads(run.managed["omp"]["sandbox-ai.yml"])


def omp_extension(run):
    return json.loads(run.managed["omp"]["sandbox-ai.json"])


@omp_scenario
def omp_starts_with_sandbox_ai_s_layer_extension_and_plugin(pm):
    """A plain start: no provider host of its own, the telemetry variables and the layer's name set, the layer (every
    phone-home's setting off), the extension and the settings read-only at /etc/omp, omp itself as the command (the
    image's omp loads the layer, the extension and the plugin), the proxy's refusals of its telemetry hosts, its model
    lists and its version check."""
    plan = pm.plan()
    assert plan["https_hosts"] == [] and plan["image"] == "localhost/omp-sandbox:latest"
    assert plan["omp"]["enabled"] == [] and plan["omp"]["approvals"] is False and plan["omp"]["runtime"] == {"bun": "1.4.5"}
    assert set(plan["omp"]["off"]) == set(OMP_MODULE.FEATURES) and plan["omp"]["version"] == OMP_MODULE.VERSION
    run = pm.run()
    for key, value in OMP_MODULE.environment(types.SimpleNamespace(agent="omp", omp_enable=[])).items():
        assert run.env[key] == value, key
    assert run.env["OTEL_SDK_DISABLED"] == "true" and "PI_OFFLINE" not in run.env
    assert ("dst=/etc/omp,ro" if pm.backend == "podman" else "/omp /etc/omp") in run.joined
    assert run.managed["omp"]["sandbox-ai.js"] == OMP_MODULE.EXTENSION_SCRIPT
    layer = omp_layer(run)
    assert layer["dev"] == {"autoqa": False, "autoqaConsent": "denied"} and layer["startup"] == {"checkUpdate": False}
    assert layer["telemetry"] == {"otlpExportEnabled": False} and "modelRoles" not in layer
    assert omp_extension(run) == {}
    command = run.config["command"]
    assert command[0].endswith("omp") and command[1:] == []
    refused = goose_denied(run, "telemetry-omp-")
    assert {"qa.omp.sh", "cloud.stencil.so", "bun.report"} <= set(refused)
    assert set(OMP_MODULE.DISCOVERY_HOSTS) <= set(goose_denied(run, "omp-catalog-"))
    assert "registry.npmjs.org" in goose_denied(run, "omp-updates")


@omp_scenario
def omp_features_open_only_their_hosts(pm):
    """--omp-enable: each feature's hosts pinned like --allow-host, its settings no longer in the layer, its refusals
    lifted."""
    plan = pm.plan("--omp-enable", "updates")
    assert plan["https_hosts"] == ["registry.npmjs.org"] and plan["omp"]["enabled"] == [
        {"feature": "updates", "hosts": ["registry.npmjs.org"]}]
    run = pm.run("--omp-enable", "updates")
    assert "startup" not in omp_layer(run) and "omp-updates" not in " ".join(goose_denied(run, "omp-"))
    run = pm.run("-oh", "model-catalog")
    assert goose_denied(run, "omp-catalog-") == [] and "catalog.stencil.so" in pm.plan("-oh", "model-catalog")["https_hosts"]
    assert "webKeyless" not in omp_layer(pm.run("--omp-enable", "web-search"))["providers"]
    assert pm.plan("--omp-enable", "collab")["https_hosts"] == ["my.omp.sh", "live.omp.sh"]
    assert "skills.omp.sh" in pm.plan("--omp-enable", "packages")["https_hosts"]
    pm.refused("--omp-enable", "autoqa", match="not an oh-my-pi feature")
    pm.refused("--omp-enable", "updates", "--offline", match="needs the network")
    pm.refused("--omp-enable", "packages", "--mode", "high", match="widens the security mode high")


@omp_scenario
def omp_refuses_what_it_cannot_do_here(pm):
    """An argument of a feature that is off, omp updating itself, another settings overlay; rules for its own tools
    hold through sandbox-ai's extension (the mode paranoid starts)."""
    rules = pm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = pm.run("--rules", str(rules))
    assert omp_extension(run)["hooks"] == {"rules": True, "modules": []} and run.config["hooks"]["agent"] == "omp"
    for args, why in ((["update"], "read-only"), (["plugin", "install", "x"], "--omp-enable packages"),
                      (["grievances"], "telemetry"), (["--config", "x.yml"], "settings layer"),
                      (["collab"], "--omp-enable collab"), (["stats", "--host", "0.0.0.0"], "loopback")):
        with pytest.raises(ValueError, match=why):
            pm.run(agent_args=args)
    pm.run(agent_args=["-p", "--", "update the readme"])  # a word of the task is no subcommand
    pm.run("--omp-enable", "packages", agent_args=["plugin", "install", "x"])
    assert pm.plan("--with", "codex")["companions"] == ["codex"]


@omp_scenario
def omp_telemetry_is_never_switchable(pm):
    """The user's rule: oh-my-pi's telemetry is always off. With every feature on and --telemetry on the variables, the
    layer and the proxy's refusals of its hosts (also with the others opened) hold; what would hide them is
    refused."""
    every = ",".join(OMP_MODULE.FEATURES)
    plan = pm.plan("--omp-enable", every, "--telemetry", "on")
    assert plan["omp"]["telemetry"]["switchable"] is False
    assert not set(OMP_MODULE.TELEMETRY_HOSTS) & set(plan["https_hosts"])
    run = pm.run("--omp-enable", every, "--telemetry", "on")
    for key, value in OMP_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    layer = omp_layer(run)
    assert layer["dev"]["autoqa"] is False and layer["spotlight"] == {"experiment": {"enabled": False}}
    assert layer["telemetry"] == {"otlpExportEnabled": False} and layer["collab"] == {"autoStart": "off"}
    rules = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
             if rule["id"].startswith("telemetry-omp-")]
    listed = lambda value: value if isinstance(value, list) else [value]  # noqa: E731
    assert {host for rule in rules for host in listed(rule["host"])} >= set(OMP_MODULE.TELEMETRY_HOSTS)
    assert all(rule["decision"] == "deny" for rule in rules)
    for host in ("qa.omp.sh", "cloud.stencil.so", "bun.report"):
        pm.refused("--no-inspect", host, match="telemetry")
    pm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@omp_scenario
def omp_gets_the_mcp_servers_through_its_plugin(pm):
    run = pm.run("--mcp", "demo")
    servers = json.loads(run.managed["omp"]["plugin/mcp.json"])["mcpServers"]
    assert list(servers) == ["demo"] and servers["demo"]["type"] == "stdio"
    assert servers["demo"]["args"] == s.mcp_bridge_args("demo") and "--mcp-config" not in run.config["command"]
    assert json.loads(run.managed["omp"]["plugin/plugin.json"])["name"] == "sandbox-ai"


@omp_scenario
def omp_model_effort_thinking_skip_permissions_and_api_keys(pm):
    """--model as omp's own, --effort as its --thinking, --show-thinking off as --hide-thinking, -D adds nothing (omp
    asks before nothing), an Anthropic key as a placeholder."""
    run = pm.run("--model", "anthropic/claude-sonnet-4-5", "--effort", "high", "--show-thinking", "off",
                 "--dangerously-skip-permissions")
    command = run.config["command"]
    assert command[1:] == ["--hide-thinking", "--model", "anthropic/claude-sonnet-4-5", "--thinking", "high"] or \
        command[1:] == ["--model", "anthropic/claude-sonnet-4-5", "--thinking", "high", "--hide-thinking"], command
    pm.refused("--effort", "huge", match="--effort for omp is one of")
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    run = pm.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
    assert run.env["ANTHROPIC_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], "a placeholder, the key on the wire only"


@omp_scenario
def omp_with_a_local_model(pm):
    """--llm: the models.yml sandbox-ai writes (OpenAI chat completions at the server's /v1 URL, the placeholder as
    key, the model's context window), every model role the model in the read-only layer, --model sandbox-ai/MODEL,
    the loop guard's instructions and turn limit in the extension."""
    if pm.backend == "bwrap":
        llm_endpoint(pm, url="http://10.0.0.5:11434", contexts={"qwen3:8b": 32768})
    else:
        llm_endpoint(pm, url="http://127.0.0.1:11434", contexts={"qwen3:8b": 32768})
    plan = pm.plan("--llm", "gpu", "--llm-param", "loop_guard=on")
    assert plan["llm"]["config"].startswith("/etc/omp/sandbox-ai.yml") and plan["llm"]["api"] == "openai-chat"
    run = pm.run("--llm", "gpu", "--llm-param", "loop_guard=on")
    command = run.config["command"]
    assert command[command.index("--model") + 1] == "sandbox-ai/qwen3:8b"
    text = run.home_text[".omp/agent/models.yml"]
    assert text.startswith(OMP_MODULE.MODELS_MARK + "\n")
    provider = json.loads(text.split("\n", 1)[1])["providers"]["sandbox-ai"]
    assert provider["baseUrl"] == plan["llm"]["agent_url"] and provider["apiKey"] == PLACEHOLDER
    assert provider["api"] == "openai-completions" and provider["models"][0]["id"] == "qwen3:8b"
    assert provider["models"][0]["contextWindow"] == 32768, "the model's real context window"
    layer = omp_layer(run)
    assert set(layer["modelRoles"].values()) == {"sandbox-ai/qwen3:8b"} and "default" in layer["modelRoles"]
    assert layer["providers"]["streamIdleTimeoutSeconds"] >= 600, "a server of your own is waited for"
    extension = omp_extension(run)
    assert extension["instructions"] and extension["steps"] > 0, "the loop guard"
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed) + text


@omp_scenario
def omp_has_no_login_of_its_own_to_copy(pm):
    """omp keeps its logins in a database of its own in the sandbox's HOME: nothing of the host's is copied in."""
    assert s.AUTH_TARGETS["omp"] == ".omp/agent/agent.db" and "omp" in s.NO_LOGIN_AGENTS
    assert pm.run().auth is None


@omp_scenario
def omp_presets_start(pm):
    """oh-my-pi (default), Coding with oh-my-pi (Anthropic's API by its key, PyPI, npm, GitHub) and oh-my-pi with a
    local model (only the server): a dry run and a whole start each."""
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    assert pm.plan("--preset", "default-omp")["https_hosts"] == ["api.anthropic.com"]
    plan = pm.plan("--preset", "coding-omp")
    assert "api.anthropic.com" in plan["https_hosts"] and "pypi.org" in plan["https_hosts"]
    assert not set(OMP_MODULE.TELEMETRY_HOSTS) & set(plan["https_hosts"])
    command = pm.run("--preset", "coding-omp").config["command"]
    assert command[command.index("--model") + 1].startswith("anthropic/")
    if pm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = pm.plan("--preset", "omp-local-llm")
    assert plan["https_hosts"] == []
    run = pm.run("--preset", "omp-local-llm")
    provider = json.loads(run.home_text[".omp/agent/models.yml"].split("\n", 1)[1])["providers"]["sandbox-ai"]
    assert provider["baseUrl"] == "http://127.0.0.1:1234/v1"
    assert run.config["command"][run.config["command"].index("--model") + 1] == "sandbox-ai/qwen/qwen3-coder-30b"


@pytest.mark.parametrize("scenario", list(OMP))
def test_omp(scenario, omm):
    OMP[scenario](omm)


# --- Mistral Vibe: its variables (no file), its features, telemetry (every phone-home), --llm, --mcp, presets ---

VIBE, vibe_scenario = scenarios()
VIBE_MODULE = s.load_vibe_module()


def vibe_denied_paths(run):
    """{(host, path)} the proxy's ruleset telemetry refuses in this run (a rule's host and path are lists in proxy.json)."""
    listed = lambda value: value if isinstance(value, list) else [value]  # noqa: E731
    return {(host, path) for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
            if rule["decision"] == "deny" for host in listed(rule["host"]) for path in listed(rule.get("path", "/**"))}


@vibe_scenario
def vibe_starts_with_variables_and_no_file_of_its_own(pm):
    """A plain start: Mistral's API as its provider, every telemetry and lookup variable set, nothing mounted at /etc/vibe
    and nothing written into the HOME's ~/.vibe, vibe itself as the command (the image's `vibe` becomes the terminal
    client), the proxy's refusals of its telemetry hosts, its usage events' path and an organisation's managed config."""
    plan = pm.plan()
    assert plan["https_hosts"] == ["api.mistral.ai"] and plan["image"] == "localhost/vibe-sandbox:latest"
    assert plan["vibe"]["enabled"] == [] and plan["vibe"]["configuration"].startswith("variables")
    assert set(plan["vibe"]["off"]) == set(VIBE_MODULE.FEATURES) and plan["vibe"]["version"] == VIBE_MODULE.VERSION
    run = pm.run()
    for key, value in VIBE_MODULE.environment(types.SimpleNamespace(agent="vibe", vibe_enable=[])).items():
        assert run.env[key] == value, key
    assert run.env["OTEL_SDK_DISABLED"] == "true" and "SENTRY_DSN" not in run.env
    assert "/etc/vibe" not in run.joined and run.managed["vibe"] == {}, "no managed directory"
    assert not [name for name in run.home_files if name.startswith(".vibe/") and name != ".vibe/AGENTS.md"]
    command = run.config["command"]
    assert command[0].endswith("vibe") and command[1:] == []
    refused = goose_denied(run, "telemetry-vibe-")
    assert {"experiments.mistral.services", "o4507101628137472.ingest.de.sentry.io", "ingest.sentry.io"} <= set(refused)
    paths = vibe_denied_paths(run)
    assert ("api.mistral.ai", "/v1/datalake/**") in paths and ("chat.mistral.ai", "/api/v1/code/managed-config/**") in paths
    assert ("api.mistral.ai", "/v1/model-catalog/**") in paths and ("pypi.org", "/simple/mistral-vibe/**") in paths


@vibe_scenario
def vibe_features_open_only_their_hosts_and_set_only_their_variables(pm):
    """--vibe-enable: each feature's hosts pinned like --allow-host, its variables true, its refusals lifted."""
    plan = pm.plan("--vibe-enable", "updates")
    assert plan["https_hosts"] == ["api.mistral.ai", "pypi.org"] and plan["vibe"]["enabled"] == [
        {"feature": "updates", "hosts": ["pypi.org"]}]
    run = pm.run("--vibe-enable", "updates")
    assert run.env["VIBE_ENABLE_UPDATE_CHECKS"] == "true" and run.env["VIBE_ENABLE_AUTO_UPDATE"] == "false"
    assert ("pypi.org", "/simple/mistral-vibe/**") not in vibe_denied_paths(run)
    assert pm.plan("-vx", "account")["https_hosts"][1:] == ["console.mistral.ai", "auth.mistral.ai", "chat.mistral.ai"]
    run = pm.run("--vibe-enable", "model-catalog,connectors")
    assert run.env["VIBE_ENABLE_MODEL_CATALOG"] == "true" and run.env["VIBE_ENABLE_CONNECTORS"] == "true"
    pm.refused("--vibe-enable", "telemetry", match="not a Mistral Vibe feature")
    pm.refused("--vibe-enable", "updates", "--offline", match="needs the network")
    pm.refused("--vibe-enable", "account", "--mode", "high", match="widens the security mode high")


@vibe_scenario
def vibe_refuses_what_it_cannot_do_here(pm):
    """Vibe updating itself, its own key setup, and rules for its own tools (no layer a start can install)."""
    rules = pm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    with pytest.raises(ValueError, match="cannot be enforced for Mistral Vibe"):
        pm.run("--rules", str(rules))
    for args, why in ((["update"], "read-only"), (["--check-upgrade"], "read-only"), (["--setup"], "--api-key")):
        with pytest.raises(ValueError, match=why):
            pm.run(agent_args=args)
    pm.run(agent_args=["--prompt=update the readme"])  # a word of the task is no subcommand
    pm.run(agent_args=["mcp", "add", "x"])
    assert pm.plan("--with", "codex")["companions"] == ["codex"]


@vibe_scenario
def vibe_telemetry_is_never_switchable(pm):
    """The user's rule: Mistral Vibe's telemetry is always off. With every feature on and --telemetry on the variables
    and the proxy's refusals of its hosts hold; what would hide them is refused."""
    every = ",".join(VIBE_MODULE.FEATURES)
    plan = pm.plan("--vibe-enable", every, "--telemetry", "on")
    assert plan["vibe"]["telemetry"]["switchable"] is False
    assert not set(VIBE_MODULE.rule_hosts()) & set(plan["https_hosts"])
    run = pm.run("--vibe-enable", every, "--telemetry", "on")
    for key, value in VIBE_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    rules = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
             if rule["id"].startswith("telemetry-vibe-")]
    listed = lambda value: value if isinstance(value, list) else [value]  # noqa: E731
    assert {host for rule in rules for host in listed(rule["host"])} >= set(VIBE_MODULE.rule_hosts())
    assert all(rule["decision"] == "deny" for rule in rules)
    for host in ("experiments.mistral.services", "api.mistral.ai", "o4507101628137472.ingest.de.sentry.io"):
        pm.refused("--no-inspect", host, match="telemetry")
    pm.refused("--allow-host", "experiments.mistral.services", match="telemetry is always off")
    pm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@vibe_scenario
def vibe_gets_the_mcp_servers_as_a_variable(pm):
    run = pm.run("--mcp", "demo")
    servers = json.loads(run.env["VIBE_MCP_SERVERS"])
    assert [server["name"] for server in servers] == ["sandbox_ai_demo"] and servers[0]["transport"] == "stdio"
    assert servers[0]["args"] == s.mcp_bridge_args("demo") and "--mcp-config" not in run.config["command"]
    assert "VIBE_MCP_SERVERS" not in pm.run().env


@vibe_scenario
def vibe_model_effort_thinking_skip_permissions_and_api_keys(pm):
    """--model as one of its aliases, --effort as its --thinking, --show-thinking off as show_thinking_nodes, -D as
    --auto-approve, a Mistral key as a placeholder."""
    run = pm.run("--model", "mistral-medium-3.5", "--effort", "high", "--show-thinking", "off",
                 "--dangerously-skip-permissions")
    command = run.config["command"]
    assert command[0].endswith("vibe") and "--auto-approve" in command and "--yolo" not in command
    assert command[command.index("--model") + 1] == "mistral-medium-3.5"
    assert command[command.index("--thinking") + 1] == "high"
    assert run.env["VIBE_SHOW_THINKING_NODES"] == "false"
    assert "VIBE_SHOW_THINKING_NODES" not in pm.run().env
    pm.refused("--effort", "huge", match="--effort for vibe is one of")
    s.load_secret_store_module().main(["set", "MISTRAL_API_KEY", "--from-env", "GOOSE_FAKE_BOT"], out=lambda line: None)
    run = pm.run("--api-key", "api.mistral.ai=MISTRAL_API_KEY")
    assert run.env["MISTRAL_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], "a placeholder, the key on the wire only"


@vibe_scenario
def vibe_with_a_local_model(pm):
    """--llm: a provider and the model as variables (OpenAI chat completions at the server's /v1 URL, the placeholder as
    key, the model's context window, only that model), no --model, the waits of a server of your own, no file written,
    the loop guard's text as a skill."""
    if pm.backend == "bwrap":
        llm_endpoint(pm, url="http://10.0.0.5:11434", contexts={"qwen3:8b": 32768})
    else:
        llm_endpoint(pm, url="http://127.0.0.1:11434", contexts={"qwen3:8b": 32768})
    plan = pm.plan("--llm", "gpu", "--llm-param", "loop_guard=on")
    assert plan["llm"]["config"].startswith("environment (VIBE_PROVIDERS") and plan["llm"]["api"] == "openai-chat"
    run = pm.run("--llm", "gpu", "--llm-param", "loop_guard=on")
    assert "--model" not in run.config["command"]
    [provider] = json.loads(run.env["VIBE_PROVIDERS"])
    assert provider["api_base"] == plan["llm"]["agent_url"] and provider["api_key_env_var"] == "SANDBOX_AI_LLM_KEY"
    assert provider["api_style"] == "openai" and provider["backend"] == "generic"
    assert run.env["SANDBOX_AI_LLM_KEY"] == PLACEHOLDER
    [model] = json.loads(run.env["VIBE_MODELS"])
    assert model["name"] == "qwen3:8b" and model["max_context_length"] == 32768 and model["provider"] == provider["name"]
    assert run.env["VIBE_ACTIVE_MODEL"] == model["alias"] and run.env["VIBE_ENABLE_BUILTIN_MODELS"] == "false"
    assert float(run.env["VIBE_API_STREAM_IDLE_TIMEOUT"]) >= 600, "a server of your own is waited for"
    assert not [name for name in run.home_files if name.startswith(".vibe/") and name != ".vibe/AGENTS.md"]
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.env) + json.dumps(run.managed)


@vibe_scenario
def vibe_has_no_login_of_its_own_to_copy(pm):
    """Its key comes with --api-key (the proxy puts it on the wire): nothing of the host's is copied in."""
    assert s.AUTH_TARGETS["vibe"] == ".vibe/.env" and "vibe" in s.NO_LOGIN_AGENTS
    assert pm.run().auth is None


@vibe_scenario
def vibe_presets_start(pm):
    """Mistral Vibe (default), Coding with Mistral Vibe (Mistral's API by its key, PyPI, npm, GitHub) and Mistral Vibe with
    a local model (only the server): a dry run and a whole start each."""
    s.load_secret_store_module().main(["set", "MISTRAL_API_KEY", "--from-env", "GOOSE_FAKE_BOT"], out=lambda line: None)
    assert pm.plan("--preset", "default-vibe")["https_hosts"] == ["api.mistral.ai"]
    plan = pm.plan("--preset", "coding-vibe")
    assert "api.mistral.ai" in plan["https_hosts"] and "pypi.org" in plan["https_hosts"]
    assert not set(VIBE_MODULE.rule_hosts()) & set(plan["https_hosts"])
    command = pm.run("--preset", "coding-vibe").config["command"]
    assert command[command.index("--model") + 1] == "mistral-large-4-0"
    if pm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = pm.plan("--preset", "vibe-local-llm")
    assert plan["https_hosts"] == []
    run = pm.run("--preset", "vibe-local-llm")
    [provider] = json.loads(run.env["VIBE_PROVIDERS"])
    assert provider["api_base"] == "http://127.0.0.1:1234/v1"
    assert json.loads(run.env["VIBE_MODELS"])[0]["name"] == "qwen/qwen3-coder-30b"


@pytest.mark.parametrize("scenario", list(VIBE))
def test_vibe(scenario, vbm):
    VIBE[scenario](vbm)


test_network = table_test(NETWORK)
test_proxy = table_test(PROXY)
test_approvals = table_test(APPROVALS)
test_git = table_test(GIT)
test_kits = table_test(KITS)
test_state_dir_and_sessions = table_test(STATE)
test_every_start = table_test(STARTS)
test_devices = table_test(DEVICES)
test_limits = table_test(LIMITS)
test_display = table_test(DISPLAY)
test_logs = table_test(LOGS)
test_mcp = table_test(MCP)
test_policy = table_test(POLICY)
test_project_file = table_test(PROJECT)
test_sandbox_subnet = table_test(SUBNET)
test_workspaces_and_agent_options = table_test(AGENT)
test_llm_servers = table_test(LLM)
test_vpn = table_test(VPN)
test_presets = table_test(PRESETS_TABLE)


def test_a_launcher_holds_no_descriptor_of_a_run_it_ended(m):
    """Review 3 (robustness): every start took its run's supervisor.lock and never closed it - a launcher that goes
    on after a run (a team's, this suite's: ~950 descriptors) ran into select()'s limit of 1024. Once the run's
    directory is gone, its lock is let go of and its descriptor closed; repeated starts open none for good."""
    m.run()  # (the first start loads what is loaded once)
    before = len(os.listdir("/proc/self/fd"))
    for _ in range(3):
        m.run()
    assert len(os.listdir("/proc/self/fd")) <= before
