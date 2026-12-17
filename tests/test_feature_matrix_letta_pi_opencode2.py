"""Split out of test_feature_matrix.py: test_feature_matrix_letta_pi_opencode2."""
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
from pathlib import Path  # noqa: F401
from test_feature_matrix import (  # noqa: F401
    dm, fake_dev, gm, lm, om, om2, pm, qm, s, scenarios,
)
from test_feature_matrix_display_policy_llm import (  # noqa: F401
    LLM_KEY, PLACEHOLDER, llm_endpoint,
)
from test_feature_matrix_hermes_qwen_dsh import (  # noqa: F401
    DSH, QWEN,
)
from test_feature_matrix_goose_openhands_nanobot import (  # noqa: F401
    GOOSE, OPENHANDS, goose_denied,
)


# --- Letta Code (experimental): its variables, its start script, its features, telemetry, local models ------------

LETTA, letta_scenario = scenarios()
LETTA_MODULE = s.load_letta_module()


def letta_start(run):
    return json.loads(run.managed["letta"]["sandbox-ai-start.json"])


@letta_scenario
def letta_starts_local_with_its_start_script(lm):
    """A plain start: no provider host of its own, the local backend with Letta Cloud's address closed, the update
    check and its own sandbox off, the telemetry variables set, sandbox-ai's start script read-only at /etc/letta
    becoming Letta Code, the proxy's telemetry rules."""
    plan = lm.plan()
    assert plan["https_hosts"] == [] and plan["image"] == "localhost/letta-sandbox:latest"
    assert "experimental" not in plan["letta"] and plan["letta"]["enabled"] == [] and plan["letta"]["backend"] == "local"
    assert set(plan["letta"]["off"]) == set(LETTA_MODULE.FEATURES) and plan["letta"]["version"] == LETTA_MODULE.VERSION
    run = lm.run()
    assert run.env["LETTA_LOCAL_BACKEND_EXPERIMENTAL"] == "1" and run.env["LETTA_BASE_URL"] == "http://127.0.0.1:9"
    assert run.env["DISABLE_AUTOUPDATER"] == "1" and run.env["LETTA_FS_SANDBOX"] == "0"
    assert run.env["LETTA_CODE_TELEM"] == "0" and run.env["DO_NOT_TRACK"] == "1"
    assert ("dst=/etc/letta,ro" if lm.backend == "podman" else "/letta /etc/letta") in run.joined
    assert run.managed["letta"]["sandbox-ai-start.py"] == LETTA_MODULE.START_SCRIPT
    assert letta_start(run) == {"servers": [], "model": None, "cloud": False, "note": None, "hooks": None,
                              "project_hooks": False}
    command = run.config["command"]
    assert command[:3] == ["python3", "-I", LETTA_MODULE.START] and command[3].endswith("letta") and command[4:] == []
    assert "api.letta.com" in goose_denied(run, "telemetry-letta-path-")
    assert "live-tested" not in run.err


@letta_scenario
def letta_features_open_only_their_hosts(lm):
    """--letta-enable: each feature's hosts pinned like --allow-host and its variables no longer set; Letta Cloud
    opens only its two hosts."""
    plan = lm.plan("--letta-enable", "cloud")
    assert plan["https_hosts"] == ["api.letta.com", "app.letta.com"] and plan["letta"]["backend"] == "cloud"
    run = lm.run("--letta-enable", "cloud", "--letta-enable", "updates")
    assert "LETTA_LOCAL_BACKEND_EXPERIMENTAL" not in run.env and "LETTA_BASE_URL" not in run.env
    assert "DISABLE_AUTOUPDATER" not in run.env and letta_start(run)["cloud"] is True
    plan = lm.plan("--letta-enable", "skills-install")
    assert "clawhub.ai" in plan["https_hosts"] and "api.letta.com" not in plan["https_hosts"]
    lm.refused("--letta-enable", "channels", match="not a Letta Code feature")
    lm.refused("--letta-enable", "updates", "--offline", match="needs the network")
    lm.refused("--letta-enable", "cloud", "--mode", "high", match="widens the security mode high")


@letta_scenario
def letta_refuses_what_it_cannot_do_here(lm):
    """Rules for its own tools (the mode paranoid), --letta-enable for another agent, an argument of a feature that
    is off, channels and an App Server off the loopback; a real start needs no opt-in."""
    rules = lm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = lm.run("--rules", str(rules))  # rules for its own tools: hooks its start lays into the user's settings
    pre = letta_start(run)["hooks"]["PreToolUse"]
    assert pre[-1]["hooks"][0]["command"].endswith("--internal-hook letta PreToolUse") and \
        pre[-1]["hooks"][0]["timeout"] == s.HOOK_AGENT_TIMEOUT * 1000 and run.config["hooks"]["agent"] == "letta"
    assert letta_start(lm.run())["hooks"] is None
    for args, why in ((["update"], "needs --letta-enable updates"), (["--backend", "cloud"], "--letta-enable cloud"),
                      (["install", "x"], "skills-install"), (["server", "--channels", "telegram"], "npm"),
                      (["server", "--listen", "ws://0.0.0.0:4500"], "loopback only")):
        with pytest.raises(ValueError, match=why):
            lm.run(agent_args=args)
    lm.run(agent_args=["-p", "--", "update the readme"])  # a word of the task is no subcommand
    lm.run("--letta-enable", "cloud", agent_args=["--backend", "cloud"])
    assert "experimental" not in lm.plan()["letta"]
    assert "live-tested" not in lm.run().err


@letta_scenario
def letta_telemetry_is_never_switchable(lm):
    """The user's rule: Letta Code's telemetry is always off. With every feature on and --telemetry on the plan opens
    no telemetry host; the variables and the proxy's refusals (also of its paths on api.letta.com, opened for Letta
    Cloud) hold; what would open or hide them is refused."""
    every = ",".join(LETTA_MODULE.FEATURES)
    plan = lm.plan("--letta-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"]:
        assert not any(LETTA_MODULE.host_matches_any(host, telemetry) for telemetry in LETTA_MODULE.TELEMETRY_HOSTS)
    assert plan["letta"]["telemetry"]["switchable"] is False
    assert plan["letta"]["telemetry"]["blocked_hosts"] == list(LETTA_MODULE.TELEMETRY_HOSTS)
    run = lm.run("--letta-enable", every, "--telemetry", "on")
    for key, value in LETTA_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    rules = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
             if rule["id"].startswith("telemetry-letta-")]
    listed = lambda value: value if isinstance(value, list) else [value]  # noqa: E731
    assert {(host, path) for rule in rules for host in listed(rule["host"]) for path in listed(rule["path"])} >= {
        ("api.letta.com", "/v1/metadata/telemetry/**"), ("*.scarf.sh", "/**")}
    assert all(rule["decision"] == "deny" for rule in rules)
    lm.refused("--allow-host", "static.scarf.sh", match="telemetry is always off")
    lm.refused("--allow-domain", "scarf.sh", match="telemetry is always off")
    lm.refused("--no-inspect", "api.letta.com", match="telemetry")
    lm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@letta_scenario
def letta_gets_the_mcp_servers_through_its_start_script(lm):
    run = lm.run("--mcp", "demo")
    assert letta_start(run)["servers"] == [{"name": "demo", "command": "python3", "args": s.mcp_bridge_args("demo")}]
    assert "--mcp-config" not in run.config["command"]


@letta_scenario
def letta_model_skip_permissions_and_api_keys(lm):
    """--model as Letta Code's own (and the model of the agent its start script creates), -D its --yolo, an Anthropic
    key as a placeholder; no --effort."""
    run = lm.run("--model", "anthropic/claude-sonnet-4-5", "--dangerously-skip-permissions")
    command = run.config["command"]
    assert command[4:] == ["--yolo", "--model", "anthropic/claude-sonnet-4-5"] or \
        set(command[4:]) == {"--yolo", "--model", "anthropic/claude-sonnet-4-5"}
    assert letta_start(run)["model"] == "anthropic/claude-sonnet-4-5"
    lm.refused("--effort", "high", match="--effort")
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    run = lm.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
    assert run.env["ANTHROPIC_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], "a placeholder, the key on the wire only"


@letta_scenario
def letta_with_a_local_model(lm):
    """--llm: Letta Code's OpenAI-compatible provider llama-cpp at the server's /v1 URL by variables, the
    placeholder as key, --model llama-cpp/MODEL (also for the agent its start script creates); nothing in the HOME."""
    if lm.backend == "bwrap":
        llm_endpoint(lm, url="http://10.0.0.5:11434")
    else:
        llm_endpoint(lm, url="http://127.0.0.1:11434")
    plan = lm.plan("--llm", "gpu")
    assert plan["llm"]["config"].startswith("environment") and plan["llm"]["api"] == "openai-chat"
    run = lm.run("--llm", "gpu")
    assert run.env["LLAMA_CPP_BASE_URL"] == plan["llm"]["agent_url"] and run.env["LLAMA_CPP_API_KEY"] == PLACEHOLDER
    command = run.config["command"]
    assert command[command.index("--model") + 1] == "llama-cpp/qwen3:8b"
    assert letta_start(run)["model"] == "llama-cpp/qwen3:8b"
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)


@letta_scenario
def letta_presets_start(lm):
    """Coding with Letta Code (Anthropic's API by its key, PyPI, npm, GitHub) and Letta Code with a local model (only
    the server): a dry run and a whole start each."""
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    plan = lm.plan("--preset", "coding-letta")
    assert "api.anthropic.com" in plan["https_hosts"] and "pypi.org" in plan["https_hosts"]
    assert "api.letta.com" not in plan["https_hosts"]
    assert letta_start(lm.run("--preset", "coding-letta"))["model"].startswith("anthropic/")
    if lm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = lm.plan("--preset", "letta-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"].startswith("environment")
    run = lm.run("--preset", "letta-local-llm")
    assert run.env["LLAMA_CPP_BASE_URL"] == "http://127.0.0.1:1234/v1"
    assert letta_start(run)["model"] == "llama-cpp/qwen/qwen3-coder-30b"


# --- Pi (experimental): its variables, sandbox-ai's extension, its features, telemetry, local models, login -------

PI, pi_scenario = scenarios()
PI_MODULE = s.load_pi_module()


def pi_extension(run):
    return json.loads(run.managed["pi"]["sandbox-ai.json"])


@pi_scenario
def pi_starts_with_sandbox_ai_s_extension(pm):
    """A plain start: no provider host of its own, PI_OFFLINE and no version check, the telemetry variable set,
    sandbox-ai's extension and its settings read-only at /etc/pi, Pi itself as the command (the image's pi loads
    the extension), the proxy's telemetry rules and the refusal of gists."""
    plan = pm.plan()
    assert plan["https_hosts"] == [] and plan["image"] == "localhost/pi-sandbox:latest"
    assert "experimental" not in plan["pi"] and plan["pi"]["enabled"] == [] and plan["pi"]["approvals"] is False
    assert set(plan["pi"]["off"]) == set(PI_MODULE.FEATURES) and plan["pi"]["version"] == PI_MODULE.VERSION
    run = pm.run()
    assert run.env["PI_OFFLINE"] == "1" and run.env["PI_SKIP_VERSION_CHECK"] == "1" and run.env["PI_TELEMETRY"] == "0"
    assert ("dst=/etc/pi,ro" if pm.backend == "podman" else "/pi /etc/pi") in run.joined
    assert run.managed["pi"]["sandbox-ai.js"] == PI_MODULE.EXTENSION_SCRIPT
    assert pi_extension(run) == {"servers": []}
    command = run.config["command"]
    assert command[0].endswith("pi") and command[1:] == []
    denied = goose_denied(run, "telemetry-pi-path-")
    assert "pi.dev" in denied and "radius.pi.dev" in denied and "api.github.com" in goose_denied(run, "pi-share")
    assert "live-tested" not in run.err


@pi_scenario
def pi_features_open_only_their_hosts(pm):
    """--pi-enable: each feature's hosts pinned like --allow-host and its variables no longer set; share lifts the
    refusal of gists."""
    plan = pm.plan("--pi-enable", "model-catalog")
    assert plan["https_hosts"] == ["pi.dev"] and plan["pi"]["enabled"] == [{"feature": "model-catalog",
                                                                             "hosts": ["pi.dev"]}]
    run = pm.run("--pi-enable", "model-catalog", "--pi-enable", "updates")
    assert "PI_OFFLINE" not in run.env and "PI_SKIP_VERSION_CHECK" not in run.env and run.env["PI_TELEMETRY"] == "0"
    plan = pm.plan("--pi-enable", "packages")
    assert "registry.npmjs.org" in plan["https_hosts"] and "pi.dev" not in plan["https_hosts"]
    assert pm.plan("-px", "share")["https_hosts"] == ["api.github.com"]
    run = pm.run("-px", "share")
    assert goose_denied(run, "pi-share") == [] and "pi.dev" in goose_denied(run, "telemetry-pi-path-")
    pm.refused("--pi-enable", "radius", match="not a Pi feature")
    pm.refused("--pi-enable", "updates", "--offline", match="needs the network")
    pm.refused("--pi-enable", "packages", "--mode", "high", match="widens the security mode high")


@pi_scenario
def pi_refuses_what_it_cannot_do_here(pm):
    """An argument of a feature that is off, Pi updating itself; rules for its own tools hold through sandbox-ai's
    extension (the mode paranoid starts); a real start needs no opt-in."""
    rules = pm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = pm.run("--rules", str(rules))
    assert pi_extension(run)["hooks"] == {"rules": True, "modules": []} and run.config["hooks"]["agent"] == "pi"
    for args, why in ((["update"], "read-only"), (["install", "npm:@x/y"], "--pi-enable packages"),
                      (["-e", "npm:@x/y"], "--pi-enable packages"), (["update", "--models"], "model-catalog")):
        with pytest.raises(ValueError, match=why):
            pm.run(agent_args=args)
    pm.run(agent_args=["-p", "--", "update the readme"])  # a word of the task is no subcommand
    pm.run("--pi-enable", "packages", agent_args=["install", "npm:@x/y"])
    assert pm.plan("--with", "codex")["companions"] == ["codex"]  # a layer of the team image since 0.1.98
    assert "experimental" not in pm.plan()["pi"]
    assert "live-tested" not in pm.run().err


@pi_scenario
def pi_telemetry_is_never_switchable(pm):
    """The user's rule: Pi's telemetry is always off. With every feature on and --telemetry on the variable and the
    proxy's refusals of its paths (also on pi.dev, opened by model-catalog and updates) hold; what would hide them is
    refused."""
    every = ",".join(PI_MODULE.FEATURES)
    plan = pm.plan("--pi-enable", every, "--telemetry", "on")
    assert plan["pi"]["telemetry"]["switchable"] is False
    assert "radius.pi.dev" not in plan["https_hosts"]
    run = pm.run("--pi-enable", every, "--telemetry", "on")
    for key, value in PI_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    rules = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
             if rule["id"].startswith("telemetry-pi-")]
    listed = lambda value: value if isinstance(value, list) else [value]  # noqa: E731
    assert {(host, path) for rule in rules for host in listed(rule["host"]) for path in listed(rule["path"])} >= {
        ("pi.dev", "/api/report-install/**"), ("radius.pi.dev", "/v1/bug-reports/**")}
    assert all(rule["decision"] == "deny" for rule in rules)
    pm.refused("--no-inspect", "pi.dev", match="telemetry")
    pm.refused("--no-inspect", "radius.pi.dev", match="telemetry")
    pm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@pi_scenario
def pi_gets_the_mcp_servers_through_its_extension(pm):
    run = pm.run("--mcp", "demo")
    servers = pi_extension(run)["servers"]
    assert [server["name"] for server in servers] == ["demo"]
    assert servers[0]["config"]["args"] == s.mcp_bridge_args("demo") and servers[0]["config"]["exposure"] == "direct"
    assert servers[0]["config"]["timeout"] >= 60 and "--mcp-config" not in run.config["command"]


@pi_scenario
def pi_model_effort_skip_permissions_and_api_keys(pm):
    """--model as Pi's own, --effort as its --thinking, -D adds nothing (Pi asks before nothing), an Anthropic key as
    a placeholder."""
    run = pm.run("--model", "anthropic/claude-sonnet-4-5", "--effort", "high", "--dangerously-skip-permissions")
    command = run.config["command"]
    assert command[1:] == ["--model", "anthropic/claude-sonnet-4-5", "--thinking", "high"]
    pm.refused("--effort", "huge", match="--effort for pi is one of")
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    run = pm.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
    assert run.env["ANTHROPIC_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], "a placeholder, the key on the wire only"


@pi_scenario
def pi_with_a_local_model(pm):
    """--llm: the provider sandbox-ai's extension registers (OpenAI chat completions at the server's /v1 URL, the
    placeholder as key, the model's context window), --model sandbox-ai/MODEL, the loop guard's instructions and
    turn limit; nothing in the HOME."""
    if pm.backend == "bwrap":
        llm_endpoint(pm, url="http://10.0.0.5:11434", contexts={"qwen3:8b": 32768})
    else:
        llm_endpoint(pm, url="http://127.0.0.1:11434", contexts={"qwen3:8b": 32768})
    plan = pm.plan("--llm", "gpu", "--llm-param", "loop_guard=on")
    assert plan["llm"]["config"].startswith("/etc/pi/sandbox-ai.json") and plan["llm"]["api"] == "openai-chat"
    run = pm.run("--llm", "gpu", "--llm-param", "loop_guard=on")
    command = run.config["command"]
    assert command[command.index("--model") + 1] == "sandbox-ai/qwen3:8b"
    extension = pi_extension(run)
    provider = extension["provider"]
    assert provider["id"] == "sandbox-ai" and provider["config"]["baseUrl"] == plan["llm"]["agent_url"]
    assert provider["config"]["apiKey"] == PLACEHOLDER and provider["config"]["api"] == "openai-completions"
    assert provider["config"]["models"][0]["id"] == "qwen3:8b"
    assert provider["config"]["models"][0]["contextWindow"] == 32768, "the model's real context window"
    assert extension["instructions"] and extension["steps"] > 0, "the loop guard"
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)
    assert not any(path.startswith(".pi/") and path.endswith("models.json") for path in run.home_files)


@pi_scenario
def pi_login_is_its_auth_json(pm):
    """Pi's /login: its auth.json (OpenCode's form), from sandbox-ai's own store (sandbox-ai login pi) or a file of
    the human's, into the sandbox's HOME at ~/.pi/agent/auth.json; a file of another form is no login of Pi's."""
    assert s.AUTH_TARGETS["pi"] == ".pi/agent/auth.json" and "pi" not in s.NO_LOGIN_AGENTS
    document = json.dumps({"anthropic": {"type": "oauth", "access": "a", "refresh": "r", "expires": 1}})
    login = pm.private_file("pi-auth.json", document)
    assert pm.plan("--auth-file", str(login))["auth_mode"] == "file"
    assert pm.run("--auth-file", str(login)).auth == (document, 0o600)
    target = s.auth_store("pi") / s.AUTH_TARGETS["pi"]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(document)
    target.chmod(0o600)
    assert s.store_login("pi") and s.store_sources("pi") == [(target, ".pi/agent/auth.json")]
    assert not s.login_document_ok("pi", {"anthropic": {"token": "x"}})


@pi_scenario
def pi_presets_start(pm):
    """Pi (default), Coding with Pi (Anthropic's API by its key, PyPI, npm, GitHub) and Pi with a local model (only
    the server): a dry run and a whole start each."""
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    assert pm.plan("--preset", "default-pi")["https_hosts"] == ["api.anthropic.com"]
    plan = pm.plan("--preset", "coding-pi")
    assert "api.anthropic.com" in plan["https_hosts"] and "pypi.org" in plan["https_hosts"]
    assert "pi.dev" not in plan["https_hosts"]
    command = pm.run("--preset", "coding-pi").config["command"]
    assert command[command.index("--model") + 1].startswith("anthropic/")
    if pm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = pm.plan("--preset", "pi-local-llm")
    assert plan["https_hosts"] == []
    run = pm.run("--preset", "pi-local-llm")
    assert pi_extension(run)["provider"]["config"]["baseUrl"] == "http://127.0.0.1:1234/v1"
    assert run.config["command"][run.config["command"].index("--model") + 1] == "sandbox-ai/qwen/qwen3-coder-30b"


@pytest.mark.parametrize("scenario", list(QWEN))
def test_qwen(scenario, qm):
    QWEN[scenario](qm)


@pytest.mark.parametrize("scenario", list(DSH))
def test_dsh(scenario, dm):
    DSH[scenario](dm)


@pytest.mark.parametrize("scenario", list(GOOSE))
def test_goose(scenario, gm):
    GOOSE[scenario](gm)


@pytest.mark.parametrize("scenario", list(OPENHANDS))
def test_openhands(scenario, om):
    OPENHANDS[scenario](om)


@pytest.mark.parametrize("scenario", list(LETTA))
def test_letta(scenario, lm):
    LETTA[scenario](lm)


# --- OpenCode 2 (experimental): its variables, its configuration layer, its features, telemetry, local models -------

OPENCODE2, opencode2_scenario = scenarios()
OPENCODE2_MODULE = s.load_opencode2_module()


def opencode2_content(run):
    """OPENCODE_CONFIG_CONTENT of the start: the layer above every file of OpenCode 2's."""
    return json.loads(run.env["OPENCODE_CONFIG_CONTENT"])


@opencode2_scenario
def opencode2_starts_quiet_with_its_layer(om2):
    """A plain start: OpenCode's own provider host (opencode.ai, as for OpenCode 1), the image of its own, no update
    check and no catalog download, the telemetry variables set, its configuration layer with the update switches, its
    shared background service off in the HOME, opencode2 itself as the command; the proxy refuses bun.report,
    opentunnel.xyz and the update check's path."""
    plan = om2.plan()
    assert plan["https_hosts"] == ["opencode.ai"] and plan["image"] == "localhost/opencode2-sandbox:latest"
    assert "experimental" not in plan["opencode2"] and plan["opencode2"]["enabled"] == []
    assert set(plan["opencode2"]["off"]) == set(OPENCODE2_MODULE.FEATURES)
    assert plan["opencode2"]["version"] == OPENCODE2_MODULE.VERSION and plan["opencode2"]["background_service"] is False
    run = om2.run()
    assert run.env["OPENCODE_DISABLE_AUTOUPDATE"] == "1" and run.env["OPENCODE_DISABLE_MODELS_FETCH"] == "1"
    for key, value in OPENCODE2_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    assert "OPENCODE_PERMISSION" not in run.env and "OPENCODE_CONFIG" not in run.env
    assert opencode2_content(run) == {"update": "disable", "autoupdate": False}
    assert json.loads(run.home_text[OPENCODE2_MODULE.SERVICE_FILE]) == {"disabled": True}
    command = run.config["command"]
    assert command[0].endswith("opencode2") and command[1:] == []
    denied = goose_denied(run)
    assert "bun.report" in denied and "opentunnel.xyz" in denied and "opencode.ai" in denied
    assert "live-tested" not in run.err


@opencode2_scenario
def opencode2_features_open_only_their_hosts(om2):
    """--opencode2-enable: each feature's hosts pinned like --allow-host and its variables no longer set; the update
    check's path is no longer refused with updates; widening is a weakening option."""
    plan = om2.plan("--opencode2-enable", "models-catalog")
    assert plan["https_hosts"] == ["opencode.ai", "models.opencode.ai"]
    run = om2.run("--opencode2-enable", "models-catalog,updates")
    assert "OPENCODE_DISABLE_MODELS_FETCH" not in run.env and "OPENCODE_DISABLE_AUTOUPDATE" not in run.env
    assert opencode2_content(run) == {"update": "notify"}
    assert not [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
                if rule["id"].startswith("opencode2-updates-")]
    plan = om2.plan("--opencode2-enable", "plugins", "--opencode2-enable", "web-search")
    assert "registry.npmjs.org" in plan["https_hosts"] and "mcp.exa.ai" in plan["https_hosts"]
    om2.run("--opencode2-enable", "plugins", agent_args=["plugin", "add", "opencode-acme-plugin"])
    om2.refused("--opencode2-enable", "telemetry", match="not an OpenCode 2 feature")
    om2.refused("--opencode2-enable", "updates", "--offline", match="needs the network")
    om2.refused("--opencode2-enable", "plugins", "--mode", "high", match="widens the security mode high")


@opencode2_scenario
def opencode2_refuses_what_it_cannot_do_here(om2):
    """OpenCode 1's options, an argument that installs OpenCode or a plugin without its feature, remote pairing and a
    server off the loopback; rules for its own tools hold through sandbox-ai's V2 plugin (the mode paranoid starts);
    a real start needs no opt-in."""
    run = om2.run("--mode", "paranoid", "--no-keep")
    assert json.loads(run.env["OPENCODE_CONFIG_CONTENT"])["plugins"] == ["/etc/opencode2/sandbox-ai-hooks"]
    assert run.managed["opencode2"]["sandbox-ai-hooks/server.js"] and run.config["hooks"]["agent"] == "opencode2"
    for args, why in ((["upgrade"], "new review"), (["uninstall"], "read-only"),
                      (["plugin", "add", "x"], "--opencode2-enable plugins"), (["pair", "--remote", "--yes"], "internet"),
                      (["serve", "--hostname", "0.0.0.0"], "loopback only")):
        with pytest.raises(ValueError, match=why):
            om2.run(agent_args=args)
    om2.run(agent_args=["run", "--", "upgrade the readme"])  # a word of the task is no subcommand
    om2.run(agent_args=["serve", "--hostname", "127.0.0.1", "--port", "4096"])
    om2.run(agent_args=["plugin", "list"])
    local = om2.private_file("opencode.jsonc", "{}")
    om2.refused("--local-config", str(local), match="requires OpenCode")


@opencode2_scenario
def opencode2_telemetry_is_never_switchable(om2):
    """The user's rule: OpenCode 2's telemetry is always off. With every feature on and --telemetry on the plan opens
    no telemetry host; the variables and the proxy's refusals hold; what would open or hide them is refused."""
    every = ",".join(OPENCODE2_MODULE.FEATURES)
    plan = om2.plan("--opencode2-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"]:
        assert not OPENCODE2_MODULE.telemetry_hosts_in([host]), host
    assert plan["opencode2"]["telemetry"]["switchable"] is False
    assert plan["opencode2"]["telemetry"]["blocked_hosts"] == list(OPENCODE2_MODULE.TELEMETRY_HOSTS)
    run = om2.run("--opencode2-enable", every, "--telemetry", "on")
    for key, value in OPENCODE2_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    assert {"bun.report", "opentunnel.xyz"} <= set(goose_denied(run, "telemetry-opencode2-") +
                                                   goose_denied(run, "opencode2-never-"))
    om2.refused("--allow-host", "bun.report", match="telemetry is always off")
    om2.refused("--allow-domain", "bun.report", match="telemetry is always off")
    om2.refused("--allow-host", "opentunnel.xyz", match="telemetry is always off")
    om2.refused("--no-inspect", "bun.report", match="telemetry")
    om2.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")
    om2.monkeypatch.setenv("DO_NOT_TRACK", "0")
    om2.monkeypatch.setenv("OTEL_SDK_DISABLED", "false")
    run = om2.run("--env", "DO_NOT_TRACK", "--env", "OTEL_SDK_DISABLED")
    assert run.env["DO_NOT_TRACK"] == "1" and run.env["OTEL_SDK_DISABLED"] == "true", "--env never undoes them"


@opencode2_scenario
def opencode2_gets_the_mcp_servers_as_direct_tools(om2):
    run = om2.run("--mcp", "demo")
    servers = opencode2_content(run)["mcp"]["servers"]
    assert list(servers) == ["demo"] and servers["demo"]["codemode"] is False
    assert servers["demo"]["command"] == ["python3", *s.mcp_bridge_args("demo")]
    assert servers["demo"]["timeout"]["execution"] == s.mcp_tool_timeouts(run.a)["demo"] * 1000
    assert "--mcp-config" not in run.config["command"]


@opencode2_scenario
def opencode2_model_skip_permissions_and_api_keys(om2):
    """--model in its configuration layer (its TUI has no model option), -D an allow-all rule there (it has no
    OPENCODE_PERMISSION), an Anthropic key as a placeholder; no --effort."""
    run = om2.run("--model", "anthropic/claude-sonnet-4-5", "--dangerously-skip-permissions")
    content = opencode2_content(run)
    assert content["model"] == "anthropic/claude-sonnet-4-5"
    assert content["permissions"] == [{"action": "*", "resource": "*", "effect": "allow"}]
    assert run.config["command"][1:] == [] and "OPENCODE_PERMISSION" not in run.env
    om2.refused("--effort", "high", match="--effort")
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    run = om2.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
    assert run.env["ANTHROPIC_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], "a placeholder, the key on the wire only"


@opencode2_scenario
def opencode2_with_a_local_model(om2):
    """--llm: OpenCode 1's provider file (the v1 shape OpenCode 2 reads) without compaction.prune, read-only in
    /etc/opencode2 through OPENCODE_CONFIG with the loop guard's instructions beside it; the model in its configuration
    layer, which no project file overrides; nothing in the HOME."""
    if om2.backend == "bwrap":
        llm_endpoint(om2, url="http://10.0.0.5:11434")
    else:
        llm_endpoint(om2, url="http://127.0.0.1:11434")
    plan = om2.plan("--llm", "gpu", "--llm-param", "loop_guard=on")
    assert plan["llm"]["config"] == "/etc/opencode2/sandbox-ai-llm.json" and plan["llm"]["api"] == "openai-chat"
    run = om2.run("--llm", "gpu", "--llm-param", "loop_guard=on", "--dangerously-skip-permissions")
    assert run.env["OPENCODE_CONFIG"] == OPENCODE2_MODULE.LLM_CONFIG == "/etc/opencode2/sandbox-ai-llm.json"
    assert "OPENCODE_PERMISSION" not in run.env
    assert ("dst=/etc/opencode2,ro" if om2.backend == "podman" else "/opencode2 /etc/opencode2") in run.joined
    assert opencode2_content(run)["model"] == "llm-gpu/qwen3:8b"
    config = json.loads(run.managed["opencode2"]["sandbox-ai-llm.json"])
    assert config["model"] == "llm-gpu/qwen3:8b" and config["provider"]["llm-gpu"]["npm"] == "@ai-sdk/openai-compatible"
    assert "prune" not in config.get("compaction", {}) and config["instructions"] == [OPENCODE2_MODULE.LOOP_FILE]
    assert run.managed["opencode2"]["sandbox-ai-loop-guard.md"].strip()
    assert json.loads(run.managed["opencode2"]["sandbox-ai-layer.json"]) == opencode2_content(run)
    assert not [path for path in run.home_files if "sandbox-ai-llm" in path or "loop-guard" in path]
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.home_text)


@opencode2_scenario
def opencode2_presets_start(om2):
    """OpenCode 2 (default), Coding with OpenCode 2 (PyPI, npm, GitHub) and OpenCode 2 with a local model (only the
    server): a dry run and a whole start each."""
    plan = om2.plan("--preset", "default-opencode2")
    assert plan["https_hosts"] == ["opencode.ai"]
    plan = om2.plan("--preset", "coding-opencode2")
    assert {"opencode.ai", "pypi.org", "registry.npmjs.org", "github.com"} <= set(plan["https_hosts"])
    om2.run("--preset", "coding-opencode2")
    if om2.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = om2.plan("--preset", "opencode2-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"] == "/etc/opencode2/sandbox-ai-llm.json"
    run = om2.run("--preset", "opencode2-local-llm")
    assert opencode2_content(run)["model"] == "llm-ollama/qwen/qwen3-coder-30b"


@pytest.mark.parametrize("scenario", list(OPENCODE2))
def test_opencode2(scenario, om2):
    OPENCODE2[scenario](om2)


@pytest.mark.parametrize("scenario", list(PI))
def test_pi(scenario, pm):
    PI[scenario](pm)
