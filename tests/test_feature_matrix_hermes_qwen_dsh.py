"""Split out of test_feature_matrix.py: test_feature_matrix_hermes_qwen_dsh."""
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
from pathlib import Path  # noqa: F401
from test_feature_matrix import (  # noqa: F401
    TOKEN, dm, fake_dev, hm, qm, s, scenarios,
)
from test_feature_matrix_display_policy_llm import (  # noqa: F401
    LLM_KEY, PLACEHOLDER, llm_endpoint,
)
from test_feature_matrix_vpn_presets import (  # noqa: F401
    PRESETS, register_preset_servers,
)


# --- Hermes (experimental): its managed configuration, the features, its presets ---------------------------------

HERMES, hermes_scenario = scenarios()
HERMES_MODULE = s.load_hermes_module()


def hermes_config(run):
    return json.loads(run.hermes["config.yaml"])


@hermes_scenario
def hermes_starts_with_its_managed_configuration(hm):
    """A plain start: the Nous Portal open (its provider), Hermes' managed configuration in the session directory and
    mounted read-only at /etc/hermes, every switch of the review in it, the terminal local, no installs at run time."""
    plan = hm.plan()
    assert plan["https_hosts"] == s.PROVIDERS["hermes"] and plan["image"] == "localhost/hermes-sandbox:latest"
    assert "experimental" not in plan["hermes"] and plan["hermes"]["enabled"] == [] and plan["hermes"]["gateway"] is False
    assert set(plan["hermes"]["off"]) == set(HERMES_MODULE.FEATURES)
    run = hm.run()
    config = hermes_config(run)
    assert config["terminal"] == {"backend": "local"} and config["nous"] == {"guest": False}
    assert config["auth"] == {"adopt_external_logins": False} and config["updates"] == {"check": False}
    assert config["web"] == {"keyless_fallback": False, "keyless_rescue": False}
    assert config["security"] == {"allow_lazy_installs": False} and config["model_catalog"] == {"enabled": False}
    assert config["kanban"] == {"dispatch_in_gateway": False} and config["skills"]["external_dirs"] == [
        "/root/.agents/skills"]
    assert run.hermes[".env"] == "TERMINAL_ENV=local\n"
    assert run.env["TERMINAL_ENV"] == "local" and run.env["HERMES_DISABLE_LAZY_INSTALLS"] == "1"
    assert run.env["HERMES_HOME"] == "/root/.hermes" and "HERMES_YOLO_MODE" not in run.env
    # Mounted read-only at /etc/hermes, where Hermes reads its managed scope.
    assert ("dst=/etc/hermes,ro" if hm.backend == "podman" else "/hermes /etc/hermes") in run.joined
    # First the answer to Hermes' shared-metrics question (hermes.start_command), then Hermes itself.
    command = run.config["command"]
    assert command[:2] == ["/bin/sh", "-c"] and command[3].endswith("hermes")
    assert f"/etc/hermes/{HERMES_MODULE.TELEMETRY_ANSWER}" in command[2] and command[2].endswith('exec "$0" "$@"')
    assert run.hermes[HERMES_MODULE.TELEMETRY_ANSWER] == HERMES_MODULE.TELEMETRY_ANSWER_SCRIPT
    assert "live-tested" not in run.err


@hermes_scenario
def hermes_features_open_only_their_hosts(hm):
    """--hermes-enable: each feature's hosts pinned like --allow-host, its secrets as variables, its switches in the
    managed configuration; the others stay off."""
    plan = hm.plan("--hermes-enable", "kanban,web-search", "--hermes-enable", "gateway:telegram")
    assert plan["https_hosts"] == [*s.PROVIDERS["hermes"], "mcp.exa.ai", "search.parallel.ai", "api.keenable.ai",
                                   "api.telegram.org"]
    assert plan["secret_env"] == ["TELEGRAM_BOT_TOKEN=hermes_telegram"] and plan["hermes"]["gateway"] is True
    assert [entry["feature"] for entry in plan["hermes"]["enabled"]] == ["kanban", "web-search", "gateway:telegram"]
    assert "skills-hub" in plan["hermes"]["off"] and "github.com" not in plan["https_hosts"]
    # The secret named on the command line wins over the feature's default name.
    assert hm.plan("--hermes-enable", "gateway:telegram", "--secret-env", "TELEGRAM_BOT_TOKEN=mine")["secret_env"] == [
        "TELEGRAM_BOT_TOKEN=mine"]
    hm.refused("--hermes-enable", "docker", match="not a Hermes feature")
    hm.refused("--hermes-enable", "kanban", "--offline", match="needs the network")


@hermes_scenario
def hermes_refuses_what_it_cannot_do_here(hm):
    assert hm.plan("--with", "claude")["companions"] == ["claude"]  # a layer of the team image since 0.1.98
    rules = hm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = hm.run("--rules", str(rules))  # rules for its own tools: shell hooks in its managed configuration
    assert hermes_config(run)["hooks"]["pre_tool_call"][0]["command"].endswith("--internal-hook hermes PreToolUse")
    assert "sandbox-ai-hooks.json" in run.hermes and run.config["hooks"]["agent"] == "hermes"
    hm.refused("--rules", str(rules), agent_args=["--safe-mode"], match="registers no shell hook")
    # A feature that opens a host widens the security mode high like --allow-host; kanban opens none.
    hm.refused("--mode", "high", "--hermes-enable", "gateway:telegram", match="widens the security mode high")
    assert hm.plan("--mode", "high", "--hermes-enable", "kanban")["hermes"]["gateway"]
    # No opt-in and no "not live-tested yet" note (the user, 2026-11-22): choosing it starts it.
    assert "experimental" not in hm.plan()["hermes"]
    assert "live-tested" not in hm.run().err


@hermes_scenario
def hermes_telemetry_is_never_switchable(hm):
    """The user's rule: Hermes' telemetry is always off. With every feature on and --telemetry on the plan opens no
    telemetry host, the managed configuration pins it off, the opt-out variables are set, and the proxy refuses the
    telemetry hosts; a start that would open one, hide it from the proxy or go out without the proxy is refused."""
    every = ",".join(HERMES_MODULE.FEATURES)
    plan = hm.plan("--hermes-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"] + plan["host_wildcards"]:
        assert not any(HERMES_MODULE.host_matches_any(host, telemetry) for telemetry in HERMES_MODULE.TELEMETRY_HOSTS)
    assert plan["hermes"]["telemetry"]["switchable"] is False
    assert plan["hermes"]["telemetry"]["blocked_hosts"] == list(HERMES_MODULE.TELEMETRY_HOSTS)
    hm.monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    for secret in HERMES_MODULE.secrets(list(HERMES_MODULE.FEATURES)).values():  # the bot tokens, as kept
        s.load_secret_store_module().FileStore().set(secret, TOKEN)
    run = hm.run("--hermes-enable", every, "--telemetry", "on")
    assert run.env["TELEGRAM_BOT_TOKEN"] == TOKEN and TOKEN not in json.dumps(run.hermes)
    config = hermes_config(run)
    assert config["telemetry"] == {"shared_metrics": {"enabled": False}}  # the answer: in ~/.hermes (TELEMETRY_ANSWER)
    assert plan["hermes"]["telemetry"]["refused_arguments"] == [
        "setup telemetry", "config set|unset telemetry", "config set|unset monitoring",
        "config set|unset computer_use.cua_telemetry"]
    hm.refused("--", "setup", "telemetry", match="telemetry is always off")
    hm.refused("--", "config", "set", "telemetry.shared_metrics.send", "true", match="telemetry is always off")
    # Inside the sandbox too: the guard, read-only in Hermes' site-packages (tests/test_hermes_telemetry_guard.py).
    assert plan["hermes"]["telemetry"]["guard"] == f"{HERMES_MODULE.SITE_PACKAGES}/{HERMES_MODULE.GUARD_PTH}"
    assert config["monitoring"]["export"]["otlp"]["enabled"] is False and config["computer_use"]["cua_telemetry"] is False
    assert run.env["CUA_DRIVER_RS_TELEMETRY_ENABLED"] == "0" and run.env["OTEL_SDK_DISABLED"] == "true"
    refused = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
               if rule["decision"] == "deny" and rule["id"].startswith("telemetry-hermes-")]
    assert sorted(host for rule in refused for host in (rule["host"] if isinstance(rule["host"], list)
                                                        else [rule["host"]])) == sorted(HERMES_MODULE.rule_hosts())
    hm.refused("--allow-host", "telemetry.nousresearch.com", match="telemetry is always off")
    hm.refused("--allow-host", "us.i.posthog.com", match="telemetry is always off")
    hm.refused("--no-inspect", "*.sentry.io", match="telemetry")  # (the rulesets refuse it first)
    hm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@hermes_scenario
def hermes_gets_the_mcp_servers_through_the_bridge(hm):
    run = hm.run("--mcp", "demo")
    server = hermes_config(run)["mcp_servers"]["demo"]
    assert server["command"] == "python3" and server["args"] == s.mcp_bridge_args("demo")
    assert server["sampling"] == {"enabled": False}


@hermes_scenario
def hermes_model_effort_and_skip_permissions(hm):
    run = hm.run("--model", "anthropic/claude-sonnet-4.5", "--effort", "high", "--dangerously-skip-permissions")
    assert run.config["command"][4:8] == ["--model", "anthropic/claude-sonnet-4.5", "--reasoning", "high"]
    assert run.env["HERMES_YOLO_MODE"] == "1"
    hm.refused("--effort", "ultra-max", match="--effort for hermes is one of")


@hermes_scenario
def hermes_presets_start(hm):
    """The Hermes presets: each a dry run and a whole start with the values a user would give."""
    register_preset_servers(hm)
    endpoint = {"kind": "ollama", "url": "http://127.0.0.1:11434", "model": "qwen3-coder"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    ids = sorted(name for name, preset in PRESETS.catalog().items() if preset.get("agents") == ["hermes"])
    assert ids == ["coding-hermes", "default-hermes", "hermes-claude", "hermes-kanban", "hermes-local-llm"]
    for name in ids:
        preset = PRESETS.catalog()[name]
        if name == "coding-hermes":  # its maker's model (the Nous Portal), PyPI, npm and GitHub
            plan = hm.plan("--preset", name)
            assert set(s.PROVIDERS["hermes"]) <= set(plan["https_hosts"]) and "pypi.org" in plan["https_hosts"]
            continue
        if name == "default-hermes":  # its maker's model only
            plan = hm.plan("--preset", name)
            assert set(s.PROVIDERS["hermes"]) <= set(plan["https_hosts"]) and "pypi.org" not in plan["https_hosts"]
            continue
        if hm.backend == "bwrap" and name == "hermes-local-llm":
            continue  # the host's loopback: Podman only (the start says so)
        plan = hm.plan("--preset", name)
        if name == "hermes-claude":
            assert [entry["name"].split("-")[1] for entry in plan["mcp"]] == ["claude"]
            assert plan["agent_args"][0] == "chat" and plan["agent_args"][1].startswith("--query=You orchestrate")
        elif name == "hermes-kanban":
            assert [e["feature"] for e in plan["hermes"]["enabled"]] == ["kanban"]
            run = hm.run("--preset", name)
            assert hermes_config(run)["kanban"] == {"dispatch_in_gateway": True}
        else:
            assert plan["llm"]["config"] == "/etc/hermes/config.yaml" and plan["https_hosts"] == []
            run = hm.run("--preset", name)
            config = hermes_config(run)
            assert config["model"] == {"provider": "custom", "base_url": "http://127.0.0.1:11434/v1",
                                       "default": "qwen3-coder", "api_key": "sandbox-ai-llm-key-placeholder",
                                       **({"context_length": config["model"]["context_length"]}
                                          if "context_length" in config["model"] else {})}
            assert config["tool_loop_guardrails"]["hard_stop_enabled"] and config["agent"]["max_turns"] > 0
            assert config["skills"]["auto_load"] == ["sandbox-ai-loop-guard"]
            assert "/etc/hermes/skills" in config["skills"]["external_dirs"]
            assert run.hermes["skills/sandbox-ai-loop-guard/SKILL.md"].startswith("---\nname: sandbox-ai-loop-guard")
        assert preset["category"] in PRESETS.CATEGORIES and preset["translations"]["de"]["title"]


@hermes_scenario
def hermes_at_openrouter(hm):
    """--llm at OpenRouter: Hermes' own openrouter provider, its key variable holding a placeholder shaped like an
    OpenRouter key (Hermes requires the prefix), exactly what the proxy swaps; only OpenRouter's /api is open."""
    llm_endpoint(hm, name="openrouter", kind="openai-compatible", url="https://openrouter.ai/api/v1",
                 model="anthropic/claude-sonnet-4.5")
    plan = hm.plan("--llm", "openrouter", "--no-provider-defaults")
    assert plan["https_hosts"] == ["openrouter.ai"] and plan["llm"]["agent_url"] == "https://openrouter.ai/api/v1"
    assert plan["llm"]["placeholder"] == HERMES_MODULE.OPENROUTER_PLACEHOLDER ==         s.load_llm_module().HERMES_OPENROUTER_PLACEHOLDER
    assert plan["llm"]["http_rule"] == "openrouter.ai * /api/**" and plan["llm"]["api"] == "openai-chat"
    run = hm.run("--llm", "openrouter", "--no-provider-defaults")
    assert hermes_config(run)["model"] == {"provider": "openrouter", "base_url": "https://openrouter.ai/api/v1",
                                           "default": "anthropic/claude-sonnet-4.5"}
    assert run.env["OPENROUTER_API_KEY"] == HERMES_MODULE.OPENROUTER_PLACEHOLDER
    entry = run.proxy["llm"][0]
    assert entry["placeholder"] == HERMES_MODULE.OPENROUTER_PLACEHOLDER and entry["key"] == LLM_KEY
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.hermes)


def _hermes_test(table):
    @pytest.mark.parametrize("scenario", list(table))
    def test(scenario, hm):
        table[scenario](hm)
    return test


test_hermes = _hermes_test(HERMES)


# --- Qwen Code (experimental): its system settings, the features, telemetry, local models -----------------------

QWEN, qwen_scenario = scenarios()
QWEN_MODULE = s.load_qwen_module()


def qwen_settings(run):
    return json.loads(run.managed["qwen"]["settings.json"])


@qwen_scenario
def qwen_starts_with_its_system_settings(qm):
    """A plain start: Qwen OAuth and DashScope open (its provider), the system settings in the session directory and
    mounted read-only at /etc/qwen-code (never migrated: the current $version), its own sandbox and IDE off, no
    update check, no model catalog download, telemetry pinned off."""
    plan = qm.plan()
    assert plan["https_hosts"] == s.PROVIDERS["qwen"] and plan["image"] == "localhost/qwen-sandbox:latest"
    assert "experimental" not in plan["qwen"] and plan["qwen"]["enabled"] == [] and plan["qwen"]["own_sandbox"] is False
    assert set(plan["qwen"]["off"]) == set(QWEN_MODULE.FEATURES) and plan["qwen"]["version"] == QWEN_MODULE.VERSION
    run = qm.run()
    settings = qwen_settings(run)
    assert settings["$version"] == 4 and settings["tools"] == {"sandbox": False} and settings["ide"] == {"enabled": False}
    assert settings["general"] == {"enableAutoUpdate": False}
    assert settings["privacy"] == {"usageStatisticsEnabled": False} and settings["telemetry"]["enabled"] is False
    assert run.env["QWEN_CODE_SYSTEM_SETTINGS_PATH"] == "/etc/qwen-code/settings.json"
    assert run.env["QWEN_SANDBOX"] == "false" and run.env["SANDBOX"] == "sandbox-ai"
    assert run.env["QWEN_CODE_MODELS_DEV_REFRESH"] == "off" and run.env["QWEN_USAGE_STATISTICS_ENABLED"] == "false"
    assert ("dst=/etc/qwen-code,ro" if qm.backend == "podman" else "/qwen /etc/qwen-code") in run.joined
    assert run.config["command"][0].endswith("qwen") and "--yolo" not in run.config["command"]
    assert "live-tested" not in run.err


@qwen_scenario
def qwen_features_open_only_their_hosts(qm):
    """--qwen-enable: each feature's hosts pinned like --allow-host, its settings and variables changed, the rest
    stays off."""
    plan = qm.plan("--qwen-enable", "updates,model-catalog")
    assert plan["https_hosts"] == [*s.PROVIDERS["qwen"], "registry.npmjs.org", "models.dev"]
    assert [entry["feature"] for entry in plan["qwen"]["enabled"]] == ["updates", "model-catalog"]
    assert plan["qwen"]["off"] == ["extensions", "extension-hooks"] and "github.com" not in plan["https_hosts"]
    run = qm.run("--qwen-enable", "updates", "--qwen-enable", "model-catalog")
    assert qwen_settings(run)["general"] == {"enableAutoUpdate": True}
    assert "QWEN_CODE_MODELS_DEV_REFRESH" not in run.env
    assert "github.com" in qm.plan("-qe", "extensions")["https_hosts"]
    qm.refused("--qwen-enable", "docker", match="not a Qwen Code feature")
    qm.refused("--qwen-enable", "updates", "--offline", match="needs the network")
    qm.refused("--qwen-enable", "updates", "--mode", "high", match="widens the security mode high")


@qwen_scenario
def qwen_refuses_what_it_cannot_do_here(qm):
    """Rules for its own tools (so the mode paranoid), its own sandbox, --qwen-enable for another agent; a real start
    needs no opt-in."""
    assert qm.plan("--with", "claude")["companions"] == ["claude"]  # a layer of the team image since 0.1.98
    rules = qm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = qm.run("--rules", str(rules))  # rules for its own tools: its hooks in its system settings
    assert qwen_settings(run)["hooks"]["PreToolUse"][0]["hooks"][0]["command"].endswith("--internal-hook qwen "
                                                                                        "PreToolUse")
    assert run.config["hooks"]["agent"] == "qwen" and run.config["hook_agent"] == "qwen"
    # while rules hold no extension loads: their hooks would run after the rule check (backlog A)
    command = run.config["command"]
    assert command[command.index("--extensions") + 1] == "none", command
    assert "--extensions" not in qm.run("--rules", str(rules), "--qwen-enable", "extension-hooks").config["command"]
    assert "--extensions" not in qm.run().config["command"], "no rules: extensions load"
    qm.refused("--rules", str(rules), agent_args=["--bare"], match="loads no hook at all")
    for args in (["--sandbox", "docker"], ["-s"], ["--sandbox=podman"], ["-ys"], ["--sandbox-image", "x"]):
        with pytest.raises(ValueError, match="own sandbox"):
            qm.run(agent_args=args)
    qm.run(agent_args=["--model", "qwen3-coder-plus"])  # an argument of its own is fine
    assert "experimental" not in qm.plan()["qwen"]
    assert "live-tested" not in qm.run().err


@qwen_scenario
def qwen_telemetry_is_never_switchable(qm):
    """The user's rule: Qwen Code's telemetry is always off. With every feature on and --telemetry on the plan opens no
    telemetry host; the pins, variables and the proxy's refusal hold; what would open, hide or turn it on is refused
    (the agent's own --telemetry options too: they win over settings and variables)."""
    every = ",".join(QWEN_MODULE.FEATURES)
    plan = qm.plan("--qwen-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"]:
        assert not any(QWEN_MODULE.host_matches_any(host, telemetry) for telemetry in QWEN_MODULE.TELEMETRY_HOSTS)
    assert plan["qwen"]["telemetry"]["switchable"] is False
    assert plan["qwen"]["telemetry"]["blocked_hosts"] == list(QWEN_MODULE.TELEMETRY_HOSTS)
    run = qm.run("--qwen-enable", every, "--telemetry", "on")
    settings = qwen_settings(run)
    assert settings["privacy"] == {"usageStatisticsEnabled": False}
    assert settings["telemetry"] == {"enabled": False, "logPrompts": False, "includeSensitiveSpanAttributes": False}
    for key, value in QWEN_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    refused = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
               if rule["decision"] == "deny" and rule["id"].startswith("telemetry-qwen-")]
    assert sorted(host for rule in refused for host in (rule["host"] if isinstance(rule["host"], list)
                                                        else [rule["host"]])) == sorted(QWEN_MODULE.rule_hosts())
    qm.refused("--allow-host", "gb4w8c3ygj-default-sea.rum.aliyuncs.com", match="telemetry is always off")
    qm.refused("--allow-host", "*.aliyuncs.com", match="telemetry is always off")
    qm.refused("--allow-host", "play.googleapis.com", match="telemetry is always off")
    qm.refused("--no-inspect", "*.rum.aliyuncs.com", match="telemetry")
    qm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")
    for args in (["--telemetry"], ["--telemetry-target", "gcp"], ["--telemetry-otlp-endpoint=http://x"]):
        with pytest.raises(ValueError, match="telemetry is always off"):
            qm.run(agent_args=args)


@qwen_scenario
def qwen_gets_the_mcp_servers_through_the_bridge(qm):
    run = qm.run("--mcp", "demo")
    command = run.config["command"]
    config = json.loads(command[command.index("--mcp-config") + 1])
    # alwaysLoadTools: declared to the model, not deferred behind Qwen Code's tool_search (qwen.mcp_args).
    assert config == {"mcpServers": {"demo": {"command": "python3", "args": s.mcp_bridge_args("demo"),
                                              "alwaysLoadTools": True,
                                              "timeout": s.DEFAULT_MCP_TOOL_TIMEOUT * 1000}}}


@qwen_scenario
def qwen_model_effort_and_skip_permissions(qm):
    run = qm.run("--model", "qwen3-coder-plus", "--effort", "high", "--dangerously-skip-permissions")
    command = run.config["command"]
    assert "--yolo" in command and command[command.index("--model") + 1] == "qwen3-coder-plus"
    assert "--effort" not in command and qwen_settings(run)["model"] == {
        "reasoningEffort": "high", "maxSessionTurns": QWEN_MODULE.MAX_SESSION_TURNS}
    # -D: YOLO in the system settings too, folder trust off (Qwen Code turns --yolo alone into default in a folder
    # it does not trust); without -D neither.
    assert qwen_settings(run)["tools"] == {"sandbox": False, "approvalMode": "yolo"}
    assert qwen_settings(run)["security"] == {"folderTrust": {"enabled": False}}
    plain = qwen_settings(qm.run("--model", "qwen3-coder-plus"))
    assert plain["tools"] == {"sandbox": False} and "security" not in plain
    qm.refused("--effort", "minimal", match="--effort for qwen is one of")


@qwen_scenario
def qwen_with_a_local_model(qm):
    """--llm: OpenAI-compatible auth in the system settings with the server's /v1 URL and the model, the placeholder
    as key, the loop guard's turn limit and Qwen Code's own loop protection, its instructions appended to the
    system prompt; nothing in the HOME."""
    if qm.backend == "bwrap":
        llm_endpoint(qm, url="http://10.0.0.5:11434")
    else:
        llm_endpoint(qm, url="http://127.0.0.1:11434")
    plan = qm.plan("--llm", "gpu")
    assert plan["llm"]["config"] == "/etc/qwen-code/settings.json" and plan["llm"]["api"] == "openai-chat"
    run = qm.run("--llm", "gpu")
    settings = qwen_settings(run)
    url = plan["llm"]["agent_url"]
    assert settings["security"] == {"auth": {"selectedType": "openai"}} and settings["model"]["name"] == "qwen3:8b"
    entry = settings["modelProviders"]["openai"][0]
    assert entry["id"] == "qwen3:8b" and entry["baseUrl"] == url and entry["envKey"] == "OPENAI_API_KEY"
    # Qwen Code 0.29 removed its loop detection and warns about a file that still names its settings.
    assert "skipLoopDetection" not in settings["model"] and "loopProtection" not in settings["model"]
    assert settings["tools"] == {"sandbox": False, "exclude": ["read_mcp_resource"]}, "a local model's MCP trap"
    assert settings["model"]["maxSessionTurns"] == QWEN_MODULE.MAX_SESSION_TURNS, "the guard's steps only when set"
    # A slow local model: an hour idle and per request in the entry (it wins over model.generationConfig), the same in
    # the variables (llm.agent_wait); no memory extraction after every turn.
    assert {"timeout": 3_600_000, "streamIdleTimeoutMs": 3_600_000, "maxRetries": 2}.items() <= \
        entry["generationConfig"].items()
    assert run.env["QWEN_STREAM_MAX_LIFETIME_MS"] == "3600000" and run.env["QWEN_STREAM_IDLE_TIMEOUT_MS"] == "3600000"
    assert run.env["QWEN_CODE_API_TIMEOUT_MS"] == "3600000"
    assert settings["memory"] == {"enableManagedAutoMemory": False, "enableManagedAutoDream": False}
    assert run.env["OPENAI_API_KEY"] == PLACEHOLDER and run.env["OPENAI_BASE_URL"] == url
    command = run.config["command"]
    assert command[command.index("--append-system-prompt") + 1] == s.load_llm_module().LOOP_TEXT
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)
    off = qm.run("--llm", "gpu", "--llm-param", "loop_guard=off")
    assert "--append-system-prompt" not in off.config["command"]
    assert qwen_settings(off)["model"]["maxSessionTurns"] == QWEN_MODULE.MAX_SESSION_TURNS
    steps = qm.run("--llm", "gpu", "--llm-param", "loop_guard.steps=200")
    assert qwen_settings(steps)["model"]["maxSessionTurns"] == 200


@qwen_scenario
def qwen_presets_start(qm):
    """Coding with Qwen Code (its provider, PyPI, npm, GitHub) and Qwen Code with a local model (only the server, the
    loop guard on): a dry run and a whole start each."""
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = qm.plan("--preset", "coding-qwen")
    assert plan["https_hosts"][:len(s.PROVIDERS["qwen"])] == s.PROVIDERS["qwen"] and "pypi.org" in plan["https_hosts"]
    assert qwen_settings(qm.run("--preset", "coding-qwen"))["privacy"] == {"usageStatisticsEnabled": False}
    if qm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    plan = qm.plan("--preset", "qwen-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"] == "/etc/qwen-code/settings.json"
    settings = qwen_settings(qm.run("--preset", "qwen-local-llm"))
    assert settings["modelProviders"]["openai"][0]["baseUrl"] == "http://127.0.0.1:1234/v1"
    assert settings["model"]["name"] == "qwen/qwen3-coder-30b" and "loopProtection" not in settings["model"]


@qwen_scenario
def qwen_at_openrouter(qm):
    """--llm at OpenRouter: the same OpenAI-compatible auth at https://openrouter.ai/api/v1; only OpenRouter's /api is
    open, the key on the wire only."""
    llm_endpoint(qm, name="openrouter", kind="openai-compatible", url="https://openrouter.ai/api/v1",
                 model="qwen/qwen3-coder")
    plan = qm.plan("--llm", "openrouter", "--no-provider-defaults")
    assert plan["https_hosts"] == ["openrouter.ai"] and plan["llm"]["agent_url"] == "https://openrouter.ai/api/v1"
    assert plan["llm"]["placeholder"] == PLACEHOLDER and plan["llm"]["http_rule"] == "openrouter.ai * /api/**"
    run = qm.run("--llm", "openrouter", "--no-provider-defaults")
    assert qwen_settings(run)["modelProviders"]["openai"][0]["baseUrl"] == "https://openrouter.ai/api/v1"
    assert run.proxy["llm"][0]["placeholder"] == PLACEHOLDER and run.proxy["llm"][0]["key"] == LLM_KEY
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)


# --- DeepSeek Harness (experimental): its patch, its command line, telemetry, local models ----------------------

DSH, dsh_scenario = scenarios()
DSH_MODULE = s.load_dsh_module()


def dsh_patch(run):
    return json.loads(run.managed["dsh"]["sandbox-ai.patch.yml"])


@dsh_scenario
def dsh_starts_its_chat_with_the_patch(dm):
    """A plain start: DeepSeek's API and platform open, sandbox-ai's chat in the terminal (/etc/dsh/chat.py), which
    runs DSH's headless profile for each message with the chat's patch and sandbox-ai's own last, both read-only at
    /etc/dsh with the telemetry rows disabled; the start says what the chat is. -- web: the web UI on the sandbox's
    loopback through its window's script (/etc/dsh/web.py), which says how to reach it (--browser)."""
    plan = dm.plan()
    assert plan["https_hosts"] == s.PROVIDERS["dsh"] and plan["image"] == "localhost/dsh-sandbox:latest"
    assert "experimental" not in plan["dsh"] and plan["dsh"]["profile"] == "chat" and plan["dsh"]["web_ui"] is None
    assert plan["dsh"]["terminal_ui"] is True and plan["dsh"]["note"] == DSH_MODULE.CHAT_NOTE
    run = dm.run()
    command = run.config["command"]
    assert command[:6] == ["python3", "-I", DSH_MODULE.CHAT_SCRIPT, "--notice", DSH_MODULE.CHAT_NOTE, "--"]
    assert command[6].endswith("dsh") and command[7:] == ["headless", "--patch", DSH_MODULE.CHAT_PATCH, "--patch",
                                                         DSH_MODULE.PATCH]
    assert run.managed["dsh"]["chat.py"] == (Path(s.__file__).parent / "dsh_chat.py").read_text()
    assert json.loads(run.managed["dsh"]["sandbox-ai-chat.patch.yml"]) == DSH_MODULE.CHAT_ROWS
    assert f"note: {DSH_MODULE.CHAT_NOTE}" in run.err
    web = dm.run(agent_args=["web"])
    command = web.config["command"]
    assert command[:6] == ["python3", "-I", DSH_MODULE.WEB_SCRIPT, "--notice", DSH_MODULE.WEB_ONLY, "--"]
    assert command[6].endswith("dsh") and command[7:] == ["web", "--patch", DSH_MODULE.PATCH, "--no-open", "--host",
                                                         "127.0.0.1", "--port", "3080"]
    assert web.managed["dsh"]["web.py"] == (Path(s.__file__).parent / "dsh_web.py").read_text()
    assert f"note: {DSH_MODULE.WEB_ONLY}" in web.err
    assert dm.plan(agent_args=["web"])["dsh"]["web_ui"] == DSH_MODULE.WEB_URL
    if dm.backend == "podman":  # the host's port 3080 relayed into the sandbox: the web UI moves aside
        moved = dm.run("--allow-host-port", "3080", agent_args=["web"])
        assert moved.config["command"][-2:] == ["--port", "3081"] and "3080" in moved.firewall
        assert dm.plan("--allow-host-port", "3080", agent_args=["web"])["dsh"]["web_ui"] == "http://127.0.0.1:3081/"
    assert dsh_patch(run) == DSH_MODULE.TELEMETRY_PINNED
    assert run.env["DSH_TELEMETRY_DISABLED"] == "1" and run.env["DSH_HOME"] == "/root/.dsh"
    assert "DSH_PERMISSION_MODE" not in run.env
    assert ("dst=/etc/dsh,ro" if dm.backend == "podman" else "/dsh /etc/dsh") in run.joined
    assert "live-tested" not in run.err
    headless = dm.run(agent_args=["headless", "run the tests"]).config["command"]
    assert headless[1:] == ["headless", "--patch", DSH_MODULE.PATCH, "run the tests"]
    profile = dm.run(agent_args=["--profile", "acp"]).config["command"]
    assert profile[1:] == ["--profile", "acp", "--patch", DSH_MODULE.PATCH]


@dsh_scenario
def dsh_refuses_what_it_cannot_do_here(dm):
    assert dm.plan("--with", "claude")["companions"] == ["claude"]  # a layer of the team image since 0.1.98
    rules = dm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = dm.run("--rules", str(rules))  # rules for its own tools: sandbox-ai's plugin, inserted by the patch
    assert {"id": "sandbox-ai-hooks", "name": DSH_MODULE.HOOKS_PLUGIN, "config": {}} in [
        entry for row in dsh_patch(run) for entry in row.get("insert", [])]
    assert run.managed["dsh"]["sandbox-ai-hooks.mjs"] == DSH_MODULE.HOOKS_SCRIPT
    for args, why in ((["desktop"], "not in a sandbox"), (["plugin", "--profile", "web", "add", "x"], "not in a sandbox"),
                      (["web", "--patch", "mine.yml"], "--patch in DSH's arguments")):
        with pytest.raises(ValueError, match=why):
            dm.run(agent_args=args)
    dm.refused("--effort", "high", match="reasoningEfforts")
    dm.refused("--qwen-enable", "updates", match="is for Qwen Code")
    assert "experimental" not in dm.plan()["dsh"]
    assert "live-tested" not in dm.run().err


@dsh_scenario
def dsh_telemetry_is_never_switchable(dm):
    plan = dm.plan("--telemetry", "on")
    assert not any(DSH_MODULE.host_matches_any(host, telemetry) for host in plan["https_hosts"]
                   for telemetry in DSH_MODULE.TELEMETRY_HOSTS)
    assert plan["dsh"]["telemetry"]["switchable"] is False
    run = dm.run("--telemetry", "on")
    assert dsh_patch(run)[-2:] == DSH_MODULE.TELEMETRY_PINNED
    for key, value in DSH_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    refused = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
               if rule["decision"] == "deny" and rule["id"].startswith("telemetry-dsh-")]
    assert [host for rule in refused for host in (rule["host"] if isinstance(rule["host"], list)
                                                  else [rule["host"]])] == list(DSH_MODULE.TELEMETRY_HOSTS)
    dm.refused("--allow-host", "dsh-otel-collector.deepseeksvc.com", match="telemetry is always off")
    dm.refused("--allow-host", "*.deepseeksvc.com", match="telemetry is always off")
    dm.refused("--no-inspect", "dsh-otel-collector.deepseeksvc.com", match="telemetry")
    dm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@dsh_scenario
def dsh_mcp_model_and_skip_permissions(dm):
    run = dm.run("--mcp", "demo", "--model", "deepseek-pro", "--dangerously-skip-permissions")
    rows = dsh_patch(run)
    assert rows[0] == {"id": "agent-default-model", "config": {"provider": "deepseek-official", "model": "deepseek-pro"}}
    server = rows[1]["insert"][0]
    assert server["name"] == "@deepseek-ai/dsh-mcp-client" and server["config"]["serverName"] == "demo"
    assert server["config"]["command"] == "python3" and server["config"]["args"] == s.mcp_bridge_args("demo")
    assert run.env["DSH_PERMISSION_MODE"] == "danger-full-access" and "--model" not in run.config["command"]


@dsh_scenario
def dsh_presets_start(dm):
    endpoint = {"kind": "ollama", "url": "http://127.0.0.1:11434", "model": "qwen3-coder"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = dm.plan("--preset", "coding-dsh")
    assert set(s.PROVIDERS["dsh"]) <= set(plan["https_hosts"]) and "registry.npmjs.org" in plan["https_hosts"]
    if dm.backend == "bwrap":
        return
    plan = dm.plan("--preset", "dsh-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"] == "/etc/dsh/sandbox-ai.patch.yml"
    rows = {row.get("id"): row for row in dsh_patch(dm.run("--preset", "dsh-local-llm"))}
    assert rows["agent-default-model"]["config"] == {"provider": "sandbox-ai", "model": "qwen3-coder"}


@dsh_scenario
def dsh_with_a_local_model(dm):
    """--llm: a chat-completions route of its own as the default model, the key from SANDBOX_AI_LLM_KEY (the
    placeholder), the loop guard's instructions in the system prompt; nothing in the HOME."""
    llm_endpoint(dm, url="http://10.0.0.5:11434")
    plan = dm.plan("--llm", "gpu")
    assert plan["llm"]["config"] == "/etc/dsh/sandbox-ai.patch.yml"
    run = dm.run("--llm", "gpu")
    rows = {row.get("id"): row for row in dsh_patch(run)}
    route = rows["llm-pi-ai"]["config"]["providers"]["sandbox-ai"]
    assert route["api"] == "openai-completions" and route["baseURL"] == plan["llm"]["agent_url"]
    assert route["apiKeyEnv"] == "SANDBOX_AI_LLM_KEY" and route["models"][0]["id"] == "qwen3:8b"
    assert rows["agent-default-model"]["config"] == {"provider": "sandbox-ai", "model": "qwen3:8b"}
    assert s.load_llm_module().LOOP_TEXT in rows["system-prompt"]["config"]["personaPrefix"]
    assert run.env["SANDBOX_AI_LLM_KEY"] == PLACEHOLDER and LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)
