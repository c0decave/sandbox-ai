"""Z.ai's ZCode (zcode) as a sandbox-ai agent (sandbox/zcode.py, docs/ZCODE_REVIEW.md): the features that turn on again what
a sandbox turns off, its variables and files (config files: the provider file and the runtime config), telemetry that is
never switchable (every phone-home of 4.0.0 and how it is off), the image (the reviewed commit's source built with its own
lock, nothing piped into a shell), its build, --llm (a provider and a model in its provider file), --mcp (its runtime
config), sessions, kits and helper mode. The start itself is in the launcher's contracts (test_agent_sandbox_contracts.py)."""
import argparse
import datetime
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


zcode = load("zcode_tests", "sandbox/zcode.py")
guard = load("zcode_guard_tests", "sandbox/telemetry_guard.py")
CONTAINERFILE = ROOT / "sandbox/Containerfile.zcode"


def ns(agent="zcode", *enable, **more):
    return argparse.Namespace(**{"agent": agent, "zcode_enable": list(enable), "allow_host": [], "secret_env": [],
                                 "offline": False, "agent_args": [], "no_inspect": [], "allow_domain": [], **more})


# --- the features ---------------------------------------------------------------------------------------------------


def test_every_feature_names_what_it_opens_and_says_what_it_does():
    for name, spec in zcode.FEATURES.items():
        assert zcode.FEATURE_SYNTAX.fullmatch(name) and spec["help"], name
        assert all(re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host) for host in spec["hosts"]), name
        assert spec["hosts"], name
    assert set(zcode.FEATURES) == {"catalog", "account", "packages"}
    # No feature for its telemetry: never switchable; none opens a telemetry host.
    assert not set(zcode.hosts(list(zcode.FEATURES))) & set(zcode.TELEMETRY_HOSTS)
    # Nor does any feature let an event or feedback path of ZCode's own service through.
    for spec in zcode.FEATURES.values():
        for host, path in spec.get("paths", []):
            assert not any(host == t_host and path.startswith(t_path.rstrip("*").rstrip("/"))
                           for t_host, t_path in zcode.TELEMETRY_PATHS)


def test_the_account_features_help_says_it_lifts_the_gateway_refusal():
    """With the account feature the refusal of ZCode's own gateways (zcode.z.ai /api/v1/ultra* ...) is lifted: a key or its
    placeholder may go to zcode.z.ai. The help of --zcode-enable says so."""
    text = zcode.help_text()
    account = text.split("; account: ")[1].split("; packages: ")[0]
    assert "gateway" in account and "zcode.z.ai" in account and "key" in account
    assert zcode.FEATURES["account"]["help"] in text


def test_parse_happy_sad_edge():
    assert zcode.parse(["catalog,account", "packages", "catalog"]) == ["catalog", "account", "packages"]
    assert zcode.parse(None) == [] and zcode.parse([" "]) == [] and zcode.parse(["Catalog"]) == ["catalog"]
    for bad in ("telemetry", "all", "../x", "catalog;ls"):
        with pytest.raises(ValueError, match="not a ZCode feature"):
            zcode.parse([bad])


def test_features_are_zcodes_alone_and_open_only_their_hosts():
    assert zcode.features(ns("codex", "catalog")) == []
    a = ns("zcode", "catalog")
    assert zcode.features(a) == ["catalog"]
    zcode.network_options(a)
    assert a.allow_host == zcode.FEATURES["catalog"]["hosts"]
    zcode.network_options(a)
    assert a.allow_host == zcode.FEATURES["catalog"]["hosts"]  # once
    off = ns("zcode", "catalog", offline=True)
    zcode.network_options(off)
    assert off.allow_host == []
    zcode.network_options(ns("zcode", "nonsense"))  # check() reports it


def test_check_refuses_what_zcode_cannot_do_here():
    zcode.check(ns("zcode"))
    with pytest.raises(ValueError, match="--zcode-enable is for ZCode"):
        zcode.check(ns("codex", "catalog"))
    zcode.check(ns("codex", "catalog"), companions=("zcode",))
    with pytest.raises(ValueError, match="own tools"):
        zcode.check(ns("zcode"), hooks_active=True)
    with pytest.raises(ValueError, match="needs the network"):
        zcode.check(ns("zcode", "catalog", offline=True))
    with pytest.raises(ValueError, match="not a ZCode feature"):
        zcode.check(ns("zcode", "telemetry"))


def test_what_would_update_log_in_or_install_is_refused_unless_its_feature_is_on():
    for args, why in ((["login"], "account"), (["logout"], "account"), (["plugin", "install", "x"], "packages"),
                      (["plugins", "marketplace", "add", "x/y"], "packages"), (["plugin", "update"], "packages")):
        refused = zcode.refused_arg(args)
        assert refused and why in refused[1], args
        assert zcode.refused_arg(args, [why]) is None, args
    # what stays: the task, listing, validating, help, version, doctor
    for args in (["--prompt=do it"], ["doctor"], ["--version"], ["plugin", "list"], ["skills"], ["commands"],
                 ["plugin", "validate", "."], ["--cwd", "/work"]):
        assert zcode.refused_arg(args) is None, args
    # an option after "--" is not an option of ZCode's
    assert zcode.refused_arg(["--prompt", "x", "--", "login"]) is None
    refused = zcode.refused_arg(["--prompt=x", "agent-server"])
    assert refused is None  # (a subcommand is the first argument only)
    with pytest.raises(ValueError, match="login"):
        zcode.check(ns("zcode", agent_args=["login"]))
    zcode.check(ns("zcode", "account", agent_args=["login"]))


def test_the_first_command_word_is_found_past_options_and_their_values():
    """Review finding: `zcode --no-color login` slipped (only the first argument was looked at). ZCode's own parser
    (node's parseArgs over arguments.ts) takes the first argument that is no option and no option's value as the command;
    after a `--` everything is a positional."""
    for args in (["--no-color", "login"], ["--cwd", "/work", "login"], ["--locale=en-US", "--verbose", "logout"],
                 ["-c", "login"], ["--mode", "yolo", "--cwd", "/x", "login"], ["--", "login"], ["--no-color", "--", "logout"],
                 ["--disallowed-tools", "Bash", "--no-color", "login"], ["--json", "-v", "login"]):
        refused = zcode.refused_arg(args)
        assert refused and "account" in refused[1], args
        assert zcode.refused_arg(args, ["account"]) is None, args
    for args in (["--no-color", "plugin", "install", "x"], ["--cwd", "/work", "plugins", "marketplace", "add", "x/y"],
                 ["--no-color", "--scope", "user", "plugin", "update"]):
        refused = zcode.refused_arg(args)
        assert refused and "packages" in refused[1], args
        assert zcode.refused_arg(args, ["packages"]) is None, args
    # a value that spells a command is a value, not the command
    for args in (["--cwd", "login"], ["--prompt", "login"], ["-p", "logout"], ["--resume", "login", "--no-color"],
                 ["--mode=login"], ["--disallowed-tools", "login"], ["--disallowed-tools", "Bash", "Edit", "login"],
                 ["--attach", "plugin", "--version"]):
        assert zcode.refused_arg(args) is None, args
    # with a task there is no command: its positionals are never run
    assert zcode.refused_arg(["--prompt", "x", "login"]) is None
    assert zcode.refused_arg(["--prompt=x", "--", "login"]) is None
    assert zcode.refused_arg(["--target", "x", "login"]) is None


def test_a_task_that_is_the_login_or_logout_slash_command_is_refused_unless_account_is_on():
    """`zcode --prompt=/login` runs the sign-in as the subcommand does (prompt-command.ts; the name is case-insensitive and
    the prompt must start with the slash). Refused with the same feature; other slash commands and the word inside a task
    stay."""
    for args in (["--prompt=/login"], ["--prompt", "/login"], ["-p", "/logout"], ["--no-color", "--prompt=/LOGIN"],
                 ["-p/login"], ["--prompt=/logout now"]):
        refused = zcode.refused_arg(args)
        assert refused and "account" in refused[1], args
        assert zcode.refused_arg(args, ["account"]) is None, args
    for args in (["--prompt=fix /login page"], ["--prompt= /login"], ["--prompt=/loginx"], ["--prompt=/help"],
                 ["--prompt=/compact"], ["--prompt", "do /logout"]):
        assert zcode.refused_arg(args) is None, args
    with pytest.raises(ValueError, match="/login"):
        zcode.check(ns("zcode", agent_args=["--prompt=/login"]))


# --- the variables, the files ---------------------------------------------------------------------------------------


def test_the_variables_keep_zcode_quiet():
    env = zcode.environment(ns())
    assert env["ZCODE_MODEL_TELEMETRY_ENABLED"] == "false"
    for name in ("ZCODE_BUILTIN_PROVIDER_CONFIG_FILE", "ZCODE_PERSONAL_PROVIDER_CONFIG_FILE"):
        assert env[name].startswith("/")  # both explicit and no bundled one: no remote refresh of the catalog
    assert "ZCODE_BUILTIN_PROVIDER_BUNDLED_CONFIG_FILE" not in env
    assert not [name for name in env if re.search(r"OTEL|OTLP|TRACING|DATADOG", name)]
    with_catalog = zcode.environment(ns("zcode", "catalog"))
    assert "ZCODE_BUILTIN_PROVIDER_CONFIG_FILE" not in with_catalog
    assert with_catalog["ZCODE_MODEL_TELEMETRY_ENABLED"] == "false"  # never lifted by a feature
    assert zcode.environment(ns("zcode", "account", "packages"))["ZCODE_MODEL_TELEMETRY_ENABLED"] == "false"


def test_telemetry_hosts_are_refused_and_never_hidden():
    for host in ("x.arms.aliyuncs.com", "*.log.aliyuncs.com"):
        with pytest.raises(ValueError, match="telemetry is always off"):
            zcode.check(ns("zcode", allow_host=[host]))
    with pytest.raises(ValueError, match="the proxy must see"):
        zcode.check(ns("zcode", no_inspect=["zcode.z.ai"]))
    with pytest.raises(ValueError, match="without the connection proxy"):
        zcode.check(ns("zcode", egress_all_allow=True, no_proxy=True))
    zcode.check(ns("zcode", allow_host=["api.z.ai"]))
    assert zcode.telemetry_hosts_in(["arms.aliyuncs.com"]) == ["*.arms.aliyuncs.com"]
    # the ARMS retcode and RUM collectors too (the real user monitoring of Alibaba's, beside traces and logs)
    for host in ("arms-retcode.aliyuncs.com", "arms-retcode-sg.aliyuncs.com", "arms-retcode-eu-central-1.aliyuncs.com",
                 "x.rum.aliyuncs.com", "rum.aliyuncs.com", "aliyuncs.com"):
        assert zcode.telemetry_hosts_in([host]), host
        with pytest.raises(ValueError, match="telemetry is always off"):
            zcode.check(ns("zcode", allow_host=[host]))
    assert zcode.telemetry_hosts_in(["dashscope.aliyuncs.com", "api.z.ai"]) == []
    rule_hosts = zcode.rule_hosts()
    assert "arms-retcode.aliyuncs.com" in rule_hosts and "*.rum.aliyuncs.com" in rule_hosts and "rum.aliyuncs.com" in rule_hosts
    rt = load("runtime_zcode_tests", "sandbox/runtime.py")
    assert all(rt.RULE_HOST.fullmatch(host) for host in rule_hosts), "every host of a rule is one the proxy accepts"


def test_the_proxy_refuses_the_telemetry_always_and_the_rest_unless_a_feature_opens_it():
    by_id = {rule["id"]: rule for rule in zcode.telemetry_rules(ns())}
    assert all(rule["decision"] == "deny" for rule in by_id.values())
    pairs = {(rule["host"], rule["path"]) for rule in by_id.values()}
    for host, path in zcode.TELEMETRY_PATHS:
        assert (host, path) in pairs
    assert ("zcode.z.ai", "/api/v1/event/**") in pairs and ("zcode.z.ai", "/api/v1/feedback/**") in pairs
    assert ("zcode.z.ai", "/api/v1/client/**") in pairs  # the catalog: off until its feature
    opened = {(rule["host"], rule["path"]) for rule in zcode.telemetry_rules(ns("zcode", "catalog", "account", "packages"))}
    assert ("zcode.z.ai", "/api/v1/client/**") not in opened
    for family in ("ultra", "ultra-zai", "zcode-plan", "off-peak", "highspeed"):
        assert ("zcode.z.ai", f"/api/v1/{family}/**") not in opened, "the account lifts the gateway refusal"
    assert ("api.z.ai", "/api/biz/**") not in opened and ("zcode.z.ai", "/api/v1/**") not in opened
    # the catalog alone must still fetch its client configuration: no blanket rule over it (a deny beats every allow),
    # and the gateways stay refused
    catalog = {(rule["host"], rule["path"]) for rule in zcode.telemetry_rules(ns("zcode", "catalog"))}
    assert ("zcode.z.ai", "/api/v1/client/**") not in catalog and ("zcode.z.ai", "/api/v1/**") not in catalog
    assert ("zcode.z.ai", "/api/v1/zcode-plan/**") in catalog and ("zcode.z.ai", "/api/v1/oauth/**") in catalog
    for host, path in zcode.TELEMETRY_PATHS:
        assert (host, path) in opened  # never lifted
    # the gateways of ZCode's own for Z.ai's Anthropic API (the key would go to zcode.z.ai): every family of them
    for family in ("ultra", "ultra-zai", "zcode-plan", "off-peak", "highspeed"):
        assert ("zcode.z.ai", f"/api/v1/{family}/**") in pairs, family
    assert ("api.z.ai", "/api/biz/**") in pairs and ("api.z.ai", "/api/pay/**") in pairs  # the account's business API
    # nothing else of zcode.z.ai's /api/v1 while neither the catalog nor the account is on
    assert ("zcode.z.ai", "/api/v1/**") in pairs
    for rule in zcode.telemetry_rules(ns()):
        assert re.fullmatch(r"[a-z0-9-]+", rule["id"]) and rule["reason"]


def test_the_guard_pins_zcodes_telemetry_and_refuses_what_would_switch_it_on():
    assert guard.NAMES["zcode"] == "ZCode" and guard.KINDS["zcode"] == "node"
    assert guard.AGENT_PINS["zcode"] == zcode.TELEMETRY_ENV == {"ZCODE_MODEL_TELEMETRY_ENABLED": "false"}
    assert guard.ENTRIES["zcode"] == zcode.GUARDED_ENTRY
    env = guard.pinned_environment("zcode", {"ZCODE_MODEL_TELEMETRY_ENABLED": "true", "PATH": "/bin"})
    assert env["ZCODE_MODEL_TELEMETRY_ENABLED"] == "false" and env["PATH"] == "/bin"
    for name in ("OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "ZCODE_TELEMETRY_DEVICE_MID"):
        assert guard.refused("zcode", [], {name: "https://x.example"}), name
    assert not guard.refused("zcode", ["--prompt=hi"], {"HOME": "/root"})


# --- the provider file against ZCode's own schema ------------------------------------------------------------------------
# A faithful transcription of what 4.0.0 (the pinned commit) demands of the personal provider file, since the real zod
# schemas are not at hand without the image's node_modules: packages/provider-node/src/provider-config-file-codec.ts
# (storedProviderConfigSchema), packages/provider/src/config/rule-data-schema.ts (personalProviderConfigRulesSchema,
# personalModelConfigRulesSchema, manualProviderModelConfigRuleSchema), manual-model-config.ts (manualModelConfigSchema:
# a pick of the COMPLETE model config, so every leaf it keeps is required), packages/shared/src/model-config.ts
# (completeModelConfigDataSchema, the option specs), provider-data-schema.ts (providerConfigDataSchema) and
# model-selection.ts. Every z.object there is .strict(): an unknown key is an error, a missing required one too. The
# one thing not transcribed is that `map` must COMPILE (a restricted CEL expression returning an object): "{}" is the
# expression the builtin catalog itself uses for a model without reasoning parameters.


def _obj(value, path, required=(), optional=()):
    problems = []
    if not isinstance(value, dict):
        return [f"{path}: not an object"]
    for key in required:
        if key not in value:
            problems.append(f"{path}.{key}: required")
    for key in value:
        if key not in required and key not in optional:
            problems.append(f"{path}.{key}: unrecognized key")
    return problems


def _positive_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def zcode_provider_file_problems(document):
    """The problems ZCode's strict schemas find in DOCUMENT (a parsed personal provider file); [] when it loads."""
    problems = _obj(document, "$", ("schemaVersion", "config"))
    if problems:
        return problems
    if document["schemaVersion"] != 1:
        problems.append("$.schemaVersion: must be 1")
    config = document["config"]
    problems += _obj(config, "$.config", ("providerConfigRules", "modelConfigRules"),
                     ("providerOrder", "defaultModelSelection"))
    if problems:
        return problems
    rules = config["providerConfigRules"]
    problems += _obj(rules, "providerConfigRules", ("providerRules",))
    for number, rule in enumerate(rules.get("providerRules", []) if isinstance(rules, dict) else []):
        where = f"providerRules[{number}]"
        found = _obj(rule, where, ("providerId", "config"), ("templateId", "providerName", "enabled"))
        problems += found
        if found:
            continue
        inner = rule["config"]
        problems += _obj(inner, where + ".config", (), ("group", "logo", "access", "api", "personalModelIds", "modelOrder",
                                                         "visibility"))
        if inner.get("group") not in (None, "standard-personal"):
            problems.append(where + ".config.group: a personal provider is standard-personal")
        if inner.get("access") is not None:
            problems += _obj(inner["access"], where + ".access", ("type",), ("apiKey", "apiKeyManagementUrl"))
            if inner["access"].get("type") not in ("api-key", "zhipu-coding-plan-api-key"):
                problems.append(where + ".access.type: unsupported")
        if inner.get("api") is not None:
            problems += _obj(inner["api"], where + ".api", (), ("type", "baseUrl", "headers"))
            if inner["api"].get("type") not in ("anthropic-messages", "openai-chat-completions", "openai-responses"):
                problems.append(where + ".api.type: unsupported")
        for key in ("personalModelIds", "modelOrder"):
            ids = inner.get(key)
            if ids is not None and not (isinstance(ids, list) and all(isinstance(i, str) and i for i in ids)):
                problems.append(f"{where}.config.{key}: a list of non-empty strings")
    models = config["modelConfigRules"]
    problems += _obj(models, "modelConfigRules", ("providerModelRules", "manualProviderModelRules"))
    for number, rule in enumerate(models.get("manualProviderModelRules", []) if isinstance(models, dict) else []):
        where = f"manualProviderModelRules[{number}]"
        found = _obj(rule, where, ("providerId", "modelId", "config"))
        problems += found
        if found:
            continue
        problems += _manual_config_problems(rule["config"], where + ".config")
    selection = config.get("defaultModelSelection")
    if selection is not None:
        problems += _obj(selection, "defaultModelSelection", ("providerId", "modelId"), ("options",))
        if isinstance(selection, dict) and selection.get("options") is not None:
            problems += _obj(selection["options"], "defaultModelSelection.options", (), ("reasoningLevel",))
    return problems


def _manual_config_problems(config, where):
    problems = _obj(config, where, ("enabled", "properties", "optionSpecs"))
    if problems:
        return problems
    if not isinstance(config["enabled"], bool):
        problems.append(where + ".enabled: boolean")
    flags = ("supportsJsonSchemaOutput", "supportsNativeWebSearch", "supportsMidConversationSystem")
    properties = config["properties"]
    problems += _obj(properties, where + ".properties", ("contextWindow", "inputFormat", *flags))
    if isinstance(properties, dict):
        if "contextWindow" in properties and not _positive_int(properties["contextWindow"]):
            problems.append(where + ".properties.contextWindow: positive integer")
        for flag in flags:
            if flag in properties and not isinstance(properties[flag], bool):
                problems.append(f"{where}.properties.{flag}: boolean")
        if "inputFormat" in properties:
            formats = properties["inputFormat"]
            problems += _obj(formats, where + ".properties.inputFormat", ("supportsImage", "supportsVideo", "supportsPdf"))
            if isinstance(formats, dict) and not all(isinstance(v, bool) for v in formats.values()):
                problems.append(where + ".properties.inputFormat: booleans")
    specs = config["optionSpecs"]
    problems += _obj(specs, where + ".optionSpecs", ("reasoningLevel", "maxOutputTokens"))
    if isinstance(specs, dict):
        if "reasoningLevel" in specs:
            level = specs["reasoningLevel"]
            problems += _obj(level, where + ".reasoningLevel", ("values", "map"))
            if isinstance(level, dict):
                values = level.get("values")
                if not (isinstance(values, list) and values and len(set(values)) == len(values)
                        and all(isinstance(v, str) and v.strip() for v in values)):
                    problems.append(where + ".reasoningLevel.values: a non-empty list of distinct names")
                if not (isinstance(level.get("map"), str) and level["map"].strip().startswith("{")):
                    problems.append(where + ".reasoningLevel.map: an expression (string) returning an object")
        if "maxOutputTokens" in specs:
            problems += _obj(specs["maxOutputTokens"], where + ".maxOutputTokens", ("max",))
            if isinstance(specs["maxOutputTokens"], dict) and not _positive_int(specs["maxOutputTokens"].get("max")):
                problems.append(where + ".maxOutputTokens.max: positive integer")
    return problems


def test_the_schema_transcription_rejects_what_zcode_rejects():
    """The validator itself: the shape sandbox-ai wrote before (no config, no enabled, a map that is an object) is found."""
    old = {"schemaVersion": 1, "config": {
        "providerConfigRules": {"providerRules": []},
        "modelConfigRules": {"providerModelRules": [], "manualProviderModelRules": [
            {"providerId": "p", "modelId": "m", "properties": {}, "optionSpecs": {
                "reasoningLevel": {"values": ["disabled"], "map": {}}, "maxOutputTokens": {"max": 1}}}]}}}
    problems = "\n".join(zcode_provider_file_problems(old))
    assert "config: required" in problems and "properties: unrecognized key" in problems
    assert zcode_provider_file_problems({"schemaVersion": 2, "config": {}})
    assert zcode_provider_file_problems([]) == ["$: not an object"]


# --- --mcp, --llm, the Z.ai key -------------------------------------------------------------------------------------


def test_the_mcp_servers_are_stdio_bridges_named_for_sandbox_ai():
    servers = zcode.mcp_servers(["a", "b", "a"], lambda name: ["/x/bridge", name], {"b": 90})
    assert list(servers) == ["sandbox_ai_a", "sandbox_ai_b"]
    assert servers["sandbox_ai_a"] == {"type": "stdio", "command": "python3", "args": ["/x/bridge", "a"], "enabled": True,
                                       "timeoutMs": 30000}
    assert servers["sandbox_ai_b"]["timeoutMs"] == 90000


def test_the_runtime_config_gets_the_servers_and_keeps_the_users_other_settings():
    servers = zcode.mcp_servers(["a"], lambda name: ["/x/bridge", name])
    apply = zcode.runtime_config_apply(servers)
    document = {"features": {"memory": False}, "mcp": {"servers": {"mine": {"type": "stdio", "command": "x"}}}}
    assert apply(document) is True
    assert document["features"] == {"memory": False, "mcp": True}
    assert set(document["mcp"]["servers"]) == {"mine", "sandbox_ai_a"}
    assert apply(document) is False  # nothing to change the second time
    assert zcode.runtime_config_apply({})({}) is False  # no servers: nothing to write


def test_llm_provider_file_has_one_provider_with_a_placeholder_key_and_no_reasoning_parameters():
    text = zcode.provider_file({"url": "http://127.0.0.1:1234/v1", "model": "qwen3-coder", "context": 65536,
                                "key": "sandbox-ai-api-key-placeholder-x", "output": 8192})
    document = json.loads(text)
    assert document["schemaVersion"] == 1 and zcode.is_ours(document)
    rule = document["config"]["providerConfigRules"]["providerRules"]
    assert [r["providerId"] for r in rule] == [zcode.LLM_PROVIDER]
    config = rule[0]["config"]
    assert config["access"] == {"type": "api-key", "apiKey": "sandbox-ai-api-key-placeholder-x"}
    assert config["api"] == {"type": "openai-chat-completions", "baseUrl": "http://127.0.0.1:1234/v1"}
    assert config["personalModelIds"] == ["qwen3-coder"]
    assert document["config"]["defaultModelSelection"] == {"providerId": zcode.LLM_PROVIDER, "modelId": "qwen3-coder",
                                                           "options": {"reasoningLevel": "disabled"}}
    manual = document["config"]["modelConfigRules"]["manualProviderModelRules"][0]
    assert manual["providerId"] == zcode.LLM_PROVIDER and manual["modelId"] == "qwen3-coder"
    assert manual["config"]["enabled"] is True and manual["config"]["properties"]["contextWindow"] == 65536
    assert manual["config"]["optionSpecs"]["maxOutputTokens"] == {"max": 8192}
    # a model of a local server is told nothing of reasoning levels: one level, "disabled", whose map sends no parameter
    assert manual["config"]["optionSpecs"]["reasoningLevel"] == {"values": ["disabled"], "map": "{}"}
    assert document["config"]["defaultModelSelection"]["options"] == {"reasoningLevel": "disabled"}
    assert not zcode.is_ours({"schemaVersion": 1, "config": {"providerConfigRules": {"providerRules": [
        {"providerId": "mine"}]}}})


def test_the_llm_provider_file_loads_under_zcodes_strict_schema():
    """Finding of the review of 0.2.82: a rule of {providerId, modelId, properties, optionSpecs} fails ZCode's strict zod
    schema (the rule's settings belong under "config", with "enabled", and every leaf of a manual rule is required)."""
    for setup in ({"url": "http://127.0.0.1:1234/v1", "model": "qwen3-coder", "context": 65536, "key": "k", "output": 8192},
                  {"url": "http://127.0.0.1:1234/v1", "model": "m", "context": None, "key": "k", "output": None},
                  {"url": "http://h:1/v1", "model": "m2", "key": "k"}):
        document = json.loads(zcode.provider_file(setup))
        assert zcode_provider_file_problems(document) == [], setup
    assert zcode_provider_file_problems(json.loads(zcode.zai_provider_file("k"))) == []
    golden = json.loads((ROOT / "tests/golden/llm/zcode.provider.json").read_text())
    assert zcode_provider_file_problems(golden) == []


def test_a_model_of_unknown_window_gets_zcodes_own_catch_all_numbers():
    """A manual rule needs every leaf: without a known window or output limit the numbers are those of the builtin
    catalog's catch-all rule (1,000,000 tokens of context, 128,000 of output), and a small window never gets an output
    limit above a quarter of it."""
    manual = json.loads(zcode.provider_file({"url": "u", "model": "m", "key": "k"}))["config"]["modelConfigRules"][
        "manualProviderModelRules"][0]["config"]
    assert manual["properties"]["contextWindow"] == 1000000 == zcode.UNKNOWN_CONTEXT
    assert manual["optionSpecs"]["maxOutputTokens"] == {"max": 128000} == {"max": zcode.MAX_OUTPUT}
    small = json.loads(zcode.provider_file({"url": "u", "model": "m", "key": "k", "context": 8192}))["config"][
        "modelConfigRules"]["manualProviderModelRules"][0]["config"]
    assert small["properties"]["contextWindow"] == 8192 and small["optionSpecs"]["maxOutputTokens"] == {"max": 2048}


def test_the_zai_key_is_a_provider_at_the_coding_plan_endpoint_and_never_the_anthropic_gateway():
    document = json.loads(zcode.zai_provider_file("sandbox-ai-api-key-placeholder-z"))
    rule = document["config"]["providerConfigRules"]["providerRules"][0]
    assert rule["config"]["api"] == {"type": "openai-chat-completions", "baseUrl": "https://api.z.ai/api/coding/paas/v4"}
    assert rule["config"]["access"]["apiKey"] == "sandbox-ai-api-key-placeholder-z"
    assert document["config"]["defaultModelSelection"]["modelId"] in rule["config"]["personalModelIds"]
    # the Anthropic-format endpoint of Z.ai is rewritten by ZCode to its own service (zcode.z.ai): never configured here
    assert "anthropic" not in json.dumps(document)
    assert zcode.ZAI_HOST == "api.z.ai"


def test_the_zai_models_are_those_the_pinned_builtin_catalog_lists():
    """Review finding: the builtin catalog of the pinned commit (config/provider/zcode-builtin.json) lists GLM-5.3 and
    GLM-5.3-Flash for the coding plans (account:zai-individual-coding-plan, -team-: builtinModelIds), and for api.z.ai's
    own endpoint (template zai-standard-api) beside them GLM-5.1, GLM-5-Turbo and GLM-4.7: the ids as the catalog spells
    them (its model rules match case-insensitively). The newest is the default; the texts that name them say the same."""
    assert zcode.ZAI_MODELS == ("GLM-5.3", "GLM-5.3-Flash", "GLM-5.1", "GLM-5-Turbo", "GLM-4.7")
    document = json.loads(zcode.zai_provider_file("k"))
    assert document["config"]["defaultModelSelection"]["modelId"] == "GLM-5.3"
    assert document["config"]["providerConfigRules"]["providerRules"][0]["config"]["personalModelIds"] == list(zcode.ZAI_MODELS)
    for name in ("sandbox/presets/coding-zcode.json", "docs/guide/start.md", "docs/guide/de/start.md", "docs/ZCODE_REVIEW.md"):
        text = (ROOT / name).read_text()
        assert "GLM-5.3-Flash" in text and "glm-5-turbo" not in text, name


def test_the_note_skill_is_a_skill_zcode_lists():
    text = zcode.note_skill("Network: through Tor.")
    assert text.startswith("---\nname: sandbox-ai-run\ndescription: ")
    assert "Network: through Tor." in text


def test_model_and_effort():
    assert zcode.model_effort_args(ns()) == []
    with pytest.raises(ValueError, match="--model"):
        zcode.check(ns("zcode", model="glm-5.1"))
    zcode.check(ns("zcode", model="glm-5.1", llm="lmstudio"))  # --llm's model, set in the provider file
    with pytest.raises(ValueError, match="--effort"):
        zcode.check(ns("zcode", effort="high"))


# The Help's sections: help_content.py and its parts (help_sections_NN_*.py, where the texts are).
HELP_CONTENT = ("projects/sandbox-ai-app/sandbox_ai_app/help_content.py",
                *sorted(p.relative_to(ROOT).as_posix()
                        for p in (ROOT / "projects/sandbox-ai-app/sandbox_ai_app").glob("help_sections_*.py")))
WORDING_FILES = ("sandbox/zcode.py", "sandbox/agent_sandbox.py", "docs/guide/start.md", "docs/guide/de/start.md",
                 "sandbox/web/help.json", *HELP_CONTENT,
                 "projects/sandbox-ai-app/sandbox_ai_app/lang/fi_help.py", "projects/sandbox-ai-app/sandbox_ai_app/lang/pl_help.py",
                 "sandbox/presets/coding-zcode.json", "scripts/skill_source/agents/zcode.md")


def test_no_text_says_zcode_asks_in_its_mode_guarded():
    """Review finding: ZCode's terminal client starts in `build` (it asks before changes); `guarded` is a mode that lets
    ordinary calls pass and asks for dangerous ones; `--prompt` is yolo. The words say so everywhere."""
    for name in WORDING_FILES:
        for number, line in enumerate((ROOT / name).read_text().splitlines(), 1):
            if "guarded" in line and re.search(r"\bask|fragt|pyta|kysyy|yolo", line, re.I) and "GUARDED" not in line:
                pytest.fail(f"{name}:{number} says ZCode's default mode is guarded: {line[:160]}")
    approvals = zcode.plan(ns())["approvals"]
    assert "build" in approvals and "yolo" in approvals and "guarded" not in approvals
    assert "build" in (ROOT / "docs/guide/start.md").read_text().split("**ZCode**")[1].split("\n")[0]


def test_every_text_counts_fifteen_agents():
    """Review finding: ZCode is the fifteenth agent; the texts that count the agents (the docstrings, the guide, the help of
    the web interface and the app in every language) say fifteen."""
    llm = load("llm_zcode_count_tests", "sandbox/llm.py")
    assert len(llm.AGENTS) == 15 and "zcode" in llm.AGENTS
    stale = re.compile(r"fourteen agents|fourteen of|any of the fourteen|vierzehn Agenten|der vierzehn|czternastu agentów|"
                       r"neljästätoista agentista", re.I)
    for name in ("sandbox/main.py", "tests/test_prompts_start.py", "docs/guide/overview.md", "docs/guide/de/overview.md",
                 "sandbox/web/help.json", *HELP_CONTENT,
                 "projects/sandbox-ai-app/sandbox_ai_app/lang/fi_help.py", "projects/sandbox-ai-app/sandbox_ai_app/lang/pl_help.py"):
        for number, line in enumerate((ROOT / name).read_text().splitlines(), 1):
            assert not stale.search(line), f"{name}:{number} counts fourteen agents: {line[:120]}"


def test_plan_says_what_is_on_and_off():
    plan = zcode.plan(ns("zcode", "catalog"))
    assert plan["version"] == zcode.VERSION and plan["commit"] == zcode.COMMIT
    assert plan["telemetry"]["switchable"] is False and plan["telemetry"]["environment"] == ["ZCODE_MODEL_TELEMETRY_ENABLED"]
    assert [row["feature"] for row in plan["enabled"]] == ["catalog"]
    assert plan["off"] == ["account", "packages"]
    json.dumps(plan)


# --- the image ------------------------------------------------------------------------------------------------------


def test_the_texts_do_not_rest_telemetry_on_the_proxy_and_count_what_the_lock_has():
    """Review findings 4 and 12: telemetry safety rests on the patched bundle, not on a refusal of an unlisted host (which
    depends on the approvals and the egress mode); the review's counts are the lock's (18 workspace projects, the
    install scripts of fsevents and unsafe-pointer too) and it says what the build restricts."""
    review = (ROOT / "docs/ZCODE_REVIEW.md").read_text()
    notes = (ROOT / "docs/releases/v0.2.82.md").read_text()
    for text in (review, notes):
        assert "unlisted host is refused" not in text
    assert "resolveOtlpTraceEndpoint" in review and "does not rest on the network layer" in review
    assert "approvals and egress mode" in review and "cut at the source" in notes
    assert "18 workspace projects" in review and "17 workspace projects" not in review
    assert "`fsevents`" in review and "`unsafe-pointer`" in review and "supportedArchitectures" in review


def test_the_release_is_at_least_fourteen_days_old():
    published = datetime.date.fromisoformat(zcode.PUBLISHED)
    assert (datetime.date(2026, 12, 15) - published).days >= 14
    assert re.fullmatch(r"[0-9a-f]{40}", zcode.COMMIT) and re.fullmatch(r"[0-9a-f]{40}", zcode.TREE)
    assert zcode.VERSION == "4.0.0"


def test_the_containerfile_builds_exactly_the_reviewed_source():
    text = CONTAINERFILE.read_text()
    assert f"ARG ZCODE_COMMIT={zcode.COMMIT}" in text and f"ARG ZCODE_TREE={zcode.TREE}" in text
    assert f"ARG PNPM_VERSION={zcode.PNPM}" in text and zcode.PNPM_INTEGRITY in text
    assert re.search(r"ARG NODE_IMAGE=docker\.io/library/node:%s-bookworm-slim@sha256:[0-9a-f]{64}" % re.escape(zcode.NODE),
                     text)
    # the source: GitHub's archive of the commit, its commit id and its git tree checked
    assert "git get-tar-commit-id" in text and 'write-tree)" = "${ZCODE_TREE}"' in text
    # the lock decides every package; no install script of a package runs; the production build
    assert "--frozen-lockfile" in text and "--ignore-scripts" in text and 'filter "@zcode/cli..."' in text
    assert "ZCODE_ENV=production" in text
    # nothing is piped into a shell, nothing is fetched by a floating tag
    assert not re.search(r"\|\s*(?:ba|z|da)?sh\b", text) and "latest" not in re.sub(r"#.*", "", text)
    assert "telemetry_guard.py --install zcode" in text
    # the image's variables: telemetry off, the catalog files fixed
    assert "ZCODE_MODEL_TELEMETRY_ENABLED=false" in text
    # ZCode's install is read-only for the agent: it owns nothing there
    assert "chown" not in text.split("telemetry_guard")[0].split("pnpm install")[1] if "pnpm install" in text else True
    # the refusals are proven at the build: telemetry switched on again fails the command
    assert "! HOME=/tmp/zcode-check ZCODE_MODEL_TELEMETRY_ENABLED=true" in text
    assert "! HOME=/tmp/zcode-check OTEL_EXPORTER_OTLP_ENDPOINT=" in text


# The bundle's two OTLP endpoint functions as esbuild writes them (platform node, format cjs, no minify: the module's
# own names kept; apps/zcode-cli/packages/telemetry/src/bootstrap.ts, types stripped) with the check that reads them.
BUNDLE_SAMPLE = r"""#!/usr/bin/env node
// apps/zcode-cli/packages/telemetry/src/bootstrap.ts
function resolveOtlpTraceEndpoint(env) {
  const traceEndpoint = env.OTEL_EXPORTER_OTLP_TRACES_ENDPOINT?.trim();
  if (traceEndpoint) return validHttpUrl(traceEndpoint);
  const commonEndpoint = env.OTEL_EXPORTER_OTLP_ENDPOINT?.trim();
  if (!commonEndpoint) return void 0;
  const valid = validHttpUrl(commonEndpoint);
  if (!valid) return void 0;
  const parsed = new URL(valid);
  parsed.pathname = `${parsed.pathname.replace(/\/$/u, "")}/v1/traces`;
  return parsed.toString();
}
function resolveOtlpMetricEndpoint(env) {
  const metricEndpoint = env.OTEL_EXPORTER_OTLP_METRICS_ENDPOINT?.trim();
  if (metricEndpoint) return validHttpUrl(metricEndpoint);
  return resolveOtlpTraceEndpoint(env);
}
function validHttpUrl(value) {
  try {
    const parsed = new URL(value);
    return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.toString() : void 0;
  } catch {
    return void 0;
  }
}
module.exports = { resolveOtlpTraceEndpoint, resolveOtlpMetricEndpoint };
"""
PATCH_ENV = {"OTEL_EXPORTER_OTLP_ENDPOINT": "https://otel.example.com", "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT":
             "https://traces.example.com/v1/traces", "OTEL_EXPORTER_OTLP_METRICS_ENDPOINT": "https://m.example.com",
             "ZCODE_MODEL_TELEMETRY_ENABLED": "true"}


def telemetry_patch_step():
    """The Containerfile's RUN that patches the bundle (its text up to the next instruction)."""
    text = CONTAINERFILE.read_text()
    match = re.search(r"^RUN [^\n]*dist\b[^\n]*\\\n(?:    [^\n]*\n?)*?(?=^[A-Z#])", text[text.index("sandbox-ai: telemetry is off at its source"):],
                      re.M)
    assert match, "the telemetry patch step"
    return match.group(0)[len("RUN "):].replace("\\\n", " ")


def run_patch_step(tmp_path, source):
    dist = tmp_path / "dist"
    dist.mkdir(exist_ok=True)
    (dist / "zcode.cjs").write_text(source)
    step = telemetry_patch_step()
    assert step.startswith("cd " + zcode.APP + "/apps/zcode-cli/packages/cli/dist")
    step = step.replace(zcode.APP + "/apps/zcode-cli/packages/cli/dist", str(dist), 1)
    done = subprocess.run(["bash", "-ec", step], capture_output=True, text=True)
    return done, dist / "zcode.cjs"


def test_the_bundle_is_patched_at_the_build_so_no_env_file_can_switch_the_export_on(tmp_path):
    """Finding of the review of 0.2.82: ZCode loads a project's .env (found upward from --cwd) after the guard and
    captures its OTEL_*/ZCODE_MODEL_TELEMETRY_ENABLED anew, so non-empty values there beat the guard's pins. The source
    of it is cut at the build: both OTLP endpoint functions of the bundle return nothing, and a bundle that does not have
    exactly those two functions (a pin bump) fails the build."""
    text = CONTAINERFILE.read_text()
    assert "resolveOtlp(Trace|Metric)Endpoint" in text and "return void 0; /* sandbox-ai: telemetry is always off */" in text
    assert telemetry_patch_step().count('" = 2') == 2, "the functions are counted before and after"
    done, bundle = run_patch_step(tmp_path, BUNDLE_SAMPLE)
    assert done.returncode == 0, done.stderr
    assert bundle.read_text().count("sandbox-ai: telemetry is always off") == 2
    if not shutil.which("node"):
        pytest.skip("node is not here: the patched functions are not run")
    check = ("const m = require(process.argv[1]); const env = JSON.parse(process.argv[2]);"
             "console.log(JSON.stringify([m.resolveOtlpTraceEndpoint(env) ?? null, m.resolveOtlpMetricEndpoint(env) ?? null,"
             "m.resolveOtlpTraceEndpoint({}) ?? null]))")
    out = subprocess.run(["node", "-e", check, str(bundle), json.dumps(PATCH_ENV)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [None, None, None], "no endpoint resolves, whatever a .env set"
    # the same functions unpatched do resolve it: the check above is a real one
    raw = tmp_path / "raw.cjs"
    raw.write_text(BUNDLE_SAMPLE)
    out = subprocess.run(["node", "-e", check, str(raw), json.dumps(PATCH_ENV)], capture_output=True, text=True)
    assert json.loads(out.stdout)[0] == "https://traces.example.com/v1/traces"


@pytest.mark.parametrize("source", [
    BUNDLE_SAMPLE.replace("function resolveOtlpMetricEndpoint(env) {", "function resolveOtlpMetricEndpoint2(env) {"),
    BUNDLE_SAMPLE.replace("function resolveOtlpTraceEndpoint(env) {", "function resolveOtlpTraceEndpoint(environment) {"),
    BUNDLE_SAMPLE + "function resolveOtlpTraceEndpoint(env) {\n  return 1;\n}\n",
])
def test_a_bundle_that_does_not_have_exactly_the_two_functions_fails_the_build(tmp_path, source):
    done, bundle = run_patch_step(tmp_path, source)
    assert done.returncode != 0, "a bump of the pin that renames or doubles a function must fail loudly"


WORKSPACE_FILE = """packages:
  - apps/dev-docs
  - packages/*
supportedArchitectures:
  os:
    - current
    - darwin
    - linux
    - win32
  cpu:
    - current
    - x64
    - arm64
  libc:
    - current
    - glibc
allowBuilds:
  esbuild: true
"""  # the pinned commit's pnpm-workspace.yaml (the part this concerns)


def test_the_build_installs_the_optional_packages_of_this_platform_only(tmp_path):
    """The repository's pnpm-workspace.yaml asks for the optional (binary) packages of macOS, Windows and both CPUs besides
    this machine's (for its desktop app); the image is Linux's and runs on the machine it was built on: the other platforms
    are cut from that file before the install (the lock holds them all, and stays valid), and the build checks it."""
    text = CONTAINERFILE.read_text()
    match = re.search(r"sed -i -E '(/\^supportedArchitectures:/[^']*)' pnpm-workspace\.yaml", text)
    assert match, "the Containerfile restricts supportedArchitectures"
    assert text.index(match.group(0)) < text.index("pnpm install --frozen-lockfile"), "before the install"
    assert text.index("write-tree") < text.index(match.group(0)), "after the source's tree was checked as it is"
    assert re.search(r"test \"\$\(grep -cE '\^    - \(darwin\|win32\|x64\|arm64\)\$' pnpm-workspace\.yaml\)\" = 0", text)
    workspace = tmp_path / "pnpm-workspace.yaml"
    workspace.write_text(WORKSPACE_FILE)
    subprocess.run(["sed", "-i", "-E", match.group(1), str(workspace)], check=True)
    result = workspace.read_text()
    for gone in ("darwin", "win32", "x64", "arm64"):
        assert f"- {gone}" not in result, gone
    for kept in ("- current", "- linux", "- glibc", "allowBuilds:", "esbuild: true", "- packages/*"):
        assert kept in result, kept


def test_the_guarded_entry_is_an_es_module_that_loads_the_cjs_bundle():
    text = CONTAINERFILE.read_text()
    assert zcode.GUARDED_ENTRY in text and zcode.BUNDLE in text
    assert zcode.GUARDED_ENTRY.endswith(".mjs")
    assert not guard.commonjs(Path(zcode.GUARDED_ENTRY))
    # ZCode looks for the files beside its bundle by process.argv[1]: the entry hands it the bundle's path
    assert "process.argv[1] = bundle;" in text and f'const bundle = "{zcode.BUNDLE}";' in text
    assert zcode.BUILTIN_CATALOG.startswith(zcode.APP) and zcode.BUILTIN_CATALOG in text


def test_build_zcode_takes_the_reviewed_source_only(tmp_path):
    script = (ROOT / "sandbox/build_image.sh").read_text()
    assert "zcode)" in script and "ZCode" in script
    assert re.search(r"codex\|claude\|[a-z0-9|]*\|vibe\|zcode\)", script)
    assert "zcode" in (ROOT / "sandbox/images.py").read_text()


def test_the_team_image_has_zcode_as_a_layer():
    team = load("team_image_zcode_tests", "sandbox/team_image.py")
    assert "zcode" in team.LAYERS and team.NAMES["zcode"] == "ZCode"
    assert team.LAYERS == tuple(sorted(team.LAYERS))


def test_the_review_is_shipped_with_the_release_it_names():
    review = (ROOT / "docs/ZCODE_REVIEW.md").read_text()
    assert zcode.COMMIT in review and "4.0.0" in review and zcode.TREE in review
    for needle in ("telemetry", "zcode.z.ai", "ZCODE_MODEL_TELEMETRY_ENABLED", "api.z.ai", "OTEL_EXPORTER_OTLP_ENDPOINT"):
        assert needle in review, needle


# --- the provider file's life across starts ---------------------------------------------------------------------------

launcher = load("launcher_zcode_tests", "sandbox/agent_sandbox.py")
PROVIDER = ".zcode/v2/provider_config.json"
BACKUP = PROVIDER + ".before-sandbox-ai"


def written_home(tmp_path, *argv):
    """A HOME as a start of ZCode with --llm or --api-key leaves it (our provider file), by the launcher's own writer."""
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    launcher.load_llm_module().zcode_write_provider(zcode.zai_provider_file("sandbox-ai-api-key-placeholder-K"), home,
                                                     launcher.replace_private, "--api-key")
    return home


def test_a_later_start_without_a_model_of_ours_leaves_no_provider_of_ours_behind(tmp_path, capsys):
    """Review finding: the HOME is kept between starts, and the provider file of an earlier --llm (its server, a placeholder
    key) stayed for every later start without --llm: ZCode took it for its model. A start that writes none drops ours."""
    home = written_home(tmp_path)
    assert (home / PROVIDER).is_file()
    launcher.zcode_home(launcher.parse_args(["zcode", "--no-config"]), home)
    assert not (home / PROVIDER).exists()
    assert "removed" in capsys.readouterr().err
    launcher.zcode_home(launcher.parse_args(["zcode", "--no-config"]), home)  # nothing left: nothing happens


def test_a_start_with_its_own_provider_file_keeps_it_and_the_users_file_comes_back(tmp_path):
    home = tmp_path / "home"
    (home / ".zcode/v2").mkdir(parents=True)
    (home / PROVIDER).write_text('{"mine": true}')
    # a start with the Z.ai key keeps the user's file apart once and writes ours
    a = launcher.parse_args(["zcode", "--no-config", "--api-key", "api.z.ai=ZAI_KEY"])
    launcher.zcode_home(a, home)
    assert (home / BACKUP).read_text() == '{"mine": true}' and zcode.is_ours(json.loads((home / PROVIDER).read_text()))
    # the next start has none of ours to write: the user's file is back where it was, the backup gone
    launcher.zcode_home(launcher.parse_args(["zcode", "--no-config"]), home)
    assert (home / PROVIDER).read_text() == '{"mine": true}' and not (home / BACKUP).exists()
    # and a later start with ours keeps it apart again, once
    launcher.zcode_home(a, home)
    assert (home / BACKUP).read_text() == '{"mine": true}'
    launcher.zcode_home(a, home)
    assert (home / BACKUP).read_text() == '{"mine": true}'


def test_a_provider_file_that_is_not_ours_is_never_touched_by_a_start_without_one(tmp_path):
    home = tmp_path / "home"
    (home / ".zcode/v2").mkdir(parents=True)
    (home / PROVIDER).write_text('{"mine": true}')
    (home / BACKUP).write_text('{"older": true}')
    launcher.zcode_home(launcher.parse_args(["zcode", "--no-config"]), home)
    assert (home / PROVIDER).read_text() == '{"mine": true}' and (home / BACKUP).read_text() == '{"older": true}'


def test_a_start_with_llm_or_a_key_is_not_a_start_without_a_model_of_ours(tmp_path):
    home = written_home(tmp_path)
    before = (home / PROVIDER).read_text()
    a = launcher.parse_args(["zcode", "--no-config", "--llm", "x"])
    launcher.zcode_home(a, home)  # --llm's file is written by llm.prepare_home, not dropped here
    assert (home / PROVIDER).read_text() == before
    a = launcher.parse_args(["zcode", "--no-config", "--api-key", "api.z.ai=OTHER"])
    launcher.zcode_home(a, home)
    assert "placeholder-OTHER" in (home / PROVIDER).read_text()


def test_a_symlinked_provider_file_is_left_alone(tmp_path):
    home = tmp_path / "home"
    (home / ".zcode/v2").mkdir(parents=True)
    target = tmp_path / "elsewhere.json"
    target.write_text(zcode.zai_provider_file("k"))
    (home / PROVIDER).symlink_to(target)
    launcher.zcode_home(launcher.parse_args(["zcode", "--no-config"]), home)
    assert (home / PROVIDER).is_symlink() and target.exists()


# --- the agent's other places, as oh-my-pi's tests have them: the launcher, --llm, sessions, presets, kits, helper mode -----

llm = load("llm_zcode_tests", "sandbox/llm.py")
sessions = load("sessions_zcode_tests", "sandbox/sessions.py")
presets = load("presets_zcode_tests", "sandbox/presets.py")
kits = load("kits_zcode_tests", "sandbox/kits.py")
agent_mcp = load("agent_mcp_zcode_tests", "sandbox/agent_mcp.py")


def test_the_option_counts_as_weakening_and_the_launcher_knows_zcode():
    s = launcher
    assert "--zcode-enable" in s.MODES.WEAKENING_OPTIONS and s.SHORT_OPTIONS["--zcode-enable"] == "-zx"
    assert s.MODES.weakening_options(s, ["-zx", "catalog", "--no-tmux"]) == [("--zcode-enable", "catalog")]
    assert len(set(s.SHORT_OPTIONS.values())) == len(s.SHORT_OPTIONS), "every short option once"
    assert s.PROVIDERS["zcode"] == [zcode.ZAI_HOST] and s.DANGER_ARGS["zcode"] == zcode.DANGER_ARGS == ["--mode", "yolo"]
    assert s.UNSWITCHABLE_TELEMETRY["zcode"] == "ZCode" and "zcode" in s.COMPANION_AGENTS and "zcode" in s.AGENT_PROGRAMS
    assert s.pinned_telemetry_environment("zcode") == zcode.TELEMETRY_ENV
    assert s.AGENT_TITLES["zcode"] == "ZCode" and s.AGENT_FEATURES["zcode"] == "--zcode-enable"
    assert "zcode" in s.NO_LOGIN_AGENTS and "zcode" in s.LOGIN_COMMANDLESS
    assert s.AUTH_TARGETS["zcode"] == ".zcode/v2/credentials.json"
    assert s.COMPANION_COMMANDS["zcode"] == 'zcode --prompt="TASK"'
    assert set(llm.AGENTS) == set(s.AUTH_TARGETS), "llm.py knows every agent of the launcher"


def test_the_launcher_hands_zcode_its_telemetry_pins_and_files(tmp_path):
    s = launcher
    a = s.parse_args(["zcode", "--no-config"])
    env = s.own_environment(a)
    assert {name: env[name] for name in zcode.environment(a)} == zcode.environment(a)
    assert s.telemetry_environment(a)["ZCODE_MODEL_TELEMETRY_ENABLED"] == "false"
    assert guard.refused("zcode", [], {**env, **s.telemetry_environment(a)}) is None
    assert not [name for name in s.agent_files(a) if name.startswith("zcode")], "files are written into the HOME, not mounted"
    assert s.model_effort_args(a) == []
    with pytest.raises(ValueError, match="telemetry is always off"):
        zcode.check(s.parse_args(["zcode", "--allow-host", "x.arms.aliyuncs.com"]))
    with pytest.raises(ValueError, match="--model"):
        zcode.check(s.parse_args(["zcode", "--model", "x"]))


def test_the_telemetry_rules_reach_the_proxy_of_a_start():
    """Every rule of zcode.telemetry_rules is in the ruleset "telemetry" the proxy gets (validated by the proxy's own rule
    parser, so every host, path and id of them is one it accepts), for ZCode and for a team that has it --with."""
    s = launcher
    for argv in (["zcode", "--no-config"], ["claude", "--with", "zcode", "--no-config"],
                 ["zcode", "--no-config", "--zcode-enable", "catalog"]):
        a = s.parse_args(argv)
        [telemetry] = [source for source in s.load_rulesets(a) if source["name"] == "telemetry"]
        ours = {rule["id"]: rule for rule in telemetry["http"] if rule["id"].startswith(("telemetry-zcode-", "zcode-"))}
        expected = zcode.telemetry_rules(a if a.agent == "zcode" else s.agent_view(a, "zcode"))
        assert set(ours) == {rule["id"] for rule in expected}, argv
        assert all(rule["decision"] == "deny" for rule in ours.values())
    catalog = {rule["id"] for rule in zcode.telemetry_rules(launcher.parse_args(["zcode", "--zcode-enable", "catalog"]))}
    assert "zcode-service" not in catalog and "zcode-service" in {rule["id"] for rule in zcode.telemetry_rules(ns())}


def test_llm_has_the_harness_limits_the_loop_guard_and_the_unknown_window_note(tmp_path, monkeypatch, capsys):
    found = {"name": "local", "kind": "lmstudio", "parsed": {"host": "127.0.0.1", "loopback": True}}
    monkeypatch.setattr(llm, "selection", lambda a: (found, "qwen3-coder"))
    monkeypatch.setattr(llm, "llm_context", lambda a, f, model: None)
    monkeypatch.setattr(llm, "agent_url", lambda f, *args: "http://127.0.0.1:1234/v1")
    monkeypatch.setattr(llm, "placeholder_for", lambda a, f: "sandbox-ai-placeholder-key")
    monkeypatch.setattr(llm, "loop_guard_of", lambda a, f: {"instructions": True, "steps": 30})
    monkeypatch.setattr(llm, "loop_text", lambda loop: "keep going, no loops")
    monkeypatch.setattr(llm, "model_limits", lambda a, f, models: ({}, {"qwen3-coder": 4096}))
    setup = llm.zcode_llm(ns("zcode"))
    assert setup == {"url": "http://127.0.0.1:1234/v1", "model": "qwen3-coder", "context": None,
                     "key": "sandbox-ai-placeholder-key", "output": 4096, "instructions": "keep going, no loops",
                     "steps": 30}
    # the window is not known: ZCode's own catch-all number, said, and the same in the file it is given
    assert "1,000,000 tokens" in capsys.readouterr().err
    document = json.loads(llm.zcode_provider_text(setup))
    assert document["config"]["modelConfigRules"]["manualProviderModelRules"][0]["config"]["properties"][
        "contextWindow"] == 1000000 == zcode.UNKNOWN_CONTEXT
    assert document["config"]["modelConfigRules"]["manualProviderModelRules"][0]["config"]["optionSpecs"][
        "maxOutputTokens"] == {"max": 4096}, "the server's own limit of the model"
    assert llm.agent_arguments(ns("zcode")) == [], "its model is in its provider file: no option"
    assert "zcode" in llm.AGENT_WINDOWS


def test_llm_writes_the_provider_file_with_a_placeholder_key_and_keeps_the_users_once(tmp_path, monkeypatch):
    assert llm.ZCODE_PROVIDER == zcode.LLM_PROVIDER and llm.ZCODE_ZAI_PROVIDER == zcode.ZAI_PROVIDER
    assert llm.ZCODE_PROVIDER_FILE == zcode.PROVIDER_FILE and llm.ZCODE_BACKUP == zcode.PROVIDER_BACKUP
    monkeypatch.setattr(llm, "zcode_llm", lambda a: {"url": "http://127.0.0.1:1234/v1", "model": "m", "context": 32768,
                                                     "key": "sandbox-ai-placeholder-key", "output": None})
    monkeypatch.setattr(llm, "selection", lambda a: ({"name": "local", "parsed": {"host": "h"}}, "m"))
    home = tmp_path / "h"
    (home / ".zcode/v2").mkdir(parents=True)
    own = home / PROVIDER
    own.write_text('{"mine": true}')
    written = llm.prepare_home(ns("zcode"), home, launcher.replace_private, None, None)
    assert written == [llm.ZCODE_BACKUP, llm.ZCODE_PROVIDER_FILE]
    assert (home / BACKUP).read_text() == '{"mine": true}'
    assert llm.zcode_ours(own.read_text()) and zcode.is_ours(json.loads(own.read_text()))
    assert zcode_provider_file_problems(json.loads(own.read_text())) == []
    assert llm.prepare_home(ns("zcode"), home, launcher.replace_private, None, None) == [llm.ZCODE_PROVIDER_FILE]
    assert (home / BACKUP).read_text() == '{"mine": true}', "ours is overwritten, the user's copy stays"


def test_sessions_continue_and_options():
    assert sessions.CONTINUE_ARGS["zcode"] == ["--continue"]
    assert {"--continue", "-c", "--resume"} <= sessions.SESSION_OPTIONS["zcode"]
    assert {"--prompt", "-p", "--mode", "--cwd", "--resume"} <= sessions.VALUE_OPTIONS["zcode"]
    restarted = sessions.restart_args({"agent": "zcode", "options": [], "agent_args": ["--prompt=fix it"]})
    assert restarted == ["--continue"], "the first task is not run again"
    restarted = sessions.restart_args({"agent": "zcode", "options": [], "agent_args": ["--mode", "yolo", "--prompt", "x"]})
    assert restarted == ["--continue"]


def test_a_presets_first_task_is_its_prompt_and_its_presets_have_no_model_option():
    assert presets.prompt_args({"prompt": "-fix {what}"}, "zcode", {"what": "it"}) == ["--prompt=-fix it"]
    assert presets.prompt_args({"prompt": "@README.md"}, "zcode") == ["--prompt=@README.md"]
    assert presets.prompt_args({}, "zcode") == [] and "zcode" in presets.AGENTS
    for name in ("default-zcode", "coding-zcode", "zcode-local-llm"):
        preset = json.loads((ROOT / f"sandbox/presets/{name}.json").read_text())
        assert preset["agents"] == ["zcode"] and preset["category"] == "agents" and preset["translations"]["de"]
        assert any("sandbox-ai build zcode" in note for note in preset["notes"])
        assert not any("live-tested" in note for note in preset["notes"])
        # ZCode has no --model: a preset that named one would be refused at its start (and by the live check's --llm run)
        assert "--model" not in preset.get("options", []) and "--effort" not in preset.get("options", []), name


def test_kits_and_memory_for_zcode():
    assert kits.LAYOUT["zcode"] == {"skills": ".agents/skills"}
    assert kits.MEMORY_FILE["zcode"] == ("AGENTS.md", zcode.MEMORY_NOTES)
    skill = (kits.BUILTIN / "zcode/skills/sandbox-ai/SKILL.md").read_text()
    assert "## ZCode in this sandbox" in skill and all(f"`{name}`" in skill for name in zcode.FEATURES)
    assert "~/.zcode/" in skill and "ZCODE_MODEL_TELEMETRY_ENABLED=false" in skill
    assert (kits.TEMPLATES / "zcode/AGENTS.md").is_file()
    for kit in sorted(kits.BUILTIN_KITS.iterdir()):
        if (kit / "goose").is_dir():
            assert (kit / "zcode" / kits.SHARED_SKILLS_MARKER).is_file(), kit.name
            assert "zcode" in json.loads((kit / "kit.json").read_text())["agents"], kit.name


def test_zcode_as_a_helper_runs_one_task_in_headless_mode():
    assert agent_mcp.command("zcode", "-x") == ["zcode", "--prompt=-x"]
    assert agent_mcp.command("zcode", "go on", resume=True, skip=True) == ["zcode", "--continue", "--mode", "yolo",
                                                                           "--prompt=go on"]
    assert "zcode" in agent_mcp.AGENTS and agent_mcp.SKIP["zcode"] == ["--mode", "yolo"]


def test_the_build_checks_the_version_zcode_itself_prints():
    """`zcode --version` prints the CLI's version (apps/zcode-cli/package.json: 0.18.0 in release 4.0.0), not the release's:
    the build's last check looked for 4.0.0 and failed every build (user 2026-12-21, found on a real build)."""
    text = CONTAINERFILE.read_text()
    assert zcode.CLI_VERSION == "0.18.0" and zcode.VERSION == "4.0.0"
    assert f"ARG ZCODE_CLI_VERSION={zcode.CLI_VERSION}" in text
    # the source's own CLI version is checked where the source is, so a bump of the pin that changes it fails early
    assert 'require("/opt/zcode/app/apps/zcode-cli/package.json").version\')" = "${ZCODE_CLI_VERSION}"' in text
    check = text[text.index("RUN HOME=/tmp/zcode-check zcode --version"):]
    check = check[:check.index("\nENV ")]
    assert 'zcode --version | grep -qxF "${ZCODE_CLI_VERSION}"' in check and '"${ZCODE_VERSION}"' not in check
