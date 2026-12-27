"""oh-my-pi (omp) as a sandbox-ai agent (sandbox/omp.py, docs/OMP_REVIEW.md): the features that turn on again what a
sandbox turns off, its variables, sandbox-ai's settings layer, extension and plugin, telemetry that is never
switchable (every phone-home of 19.2.1 and how it is off), the image (the reviewed release's npm install and the Bun
release it runs on, hash-locked, no install script, no pipe into a shell), its build, --llm (models.yml and the
roles), sessions, kits and helper mode. The start itself is in the launcher's contracts
(test_agent_sandbox_contracts.py)."""
import argparse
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


omp = load("omp_tests", "sandbox/omp.py")
guard = load("omp_guard_tests", "sandbox/telemetry_guard.py")
lock_script = load("agent_npm_lock_omp_tests", "scripts/agent_npm_lock.py")
LOCK = ROOT / "sandbox/Containerfile.omp.lock"
CONTAINERFILE = ROOT / "sandbox/Containerfile.omp"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()


def ns(agent="omp", *enable, **more):
    return argparse.Namespace(**{"agent": agent, "omp_enable": list(enable), "allow_host": [], "secret_env": [],
                                 "offline": False, "agent_args": [], **more})


# --- the features ---------------------------------------------------------------------------------------------------


def test_every_feature_names_its_hosts_and_says_what_it_does():
    for name, spec in omp.FEATURES.items():
        assert omp.FEATURE_SYNTAX.fullmatch(name) and spec["help"] and spec["hosts"], name
        assert all(re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host) for host in spec["hosts"]), name
    # No feature for its telemetry: never switchable; no feature opens a telemetry host or drops a telemetry setting.
    assert set(omp.FEATURES) == {"model-catalog", "updates", "packages", "web-search", "collab"}
    assert not set(omp.hosts(list(omp.FEATURES))) & set(omp.TELEMETRY_HOSTS)
    telemetry_settings = {"dev.autoqa", "dev.autoqaConsent", "telemetry.otlpExportEnabled", "spotlight.experiment.enabled"}
    assert not {v for spec in omp.FEATURES.values() for v in spec.get("drops", [])} & telemetry_settings
    assert telemetry_settings <= set(omp.LAYER)


def test_parse_happy_sad_edge():
    assert omp.parse(["packages", "collab,updates"]) == ["packages", "collab", "updates"]
    for wrong in (["docker"], ["telemetry"], ["collab;rm"], ["../x"], ["autoqa"], ["Collab:x"]):
        with pytest.raises(ValueError, match="not an oh-my-pi feature"):
            omp.parse(wrong)
    assert omp.parse([" COLLAB ", "collab", ",,"]) == ["collab"]
    assert omp.parse(None) == [] and omp.parse([]) == []


def test_network_options_add_only_the_features_hosts():
    a = ns("omp", "updates", "collab")
    a.allow_host = ["github.com"]
    omp.network_options(a)
    assert a.allow_host == ["github.com", "registry.npmjs.org", "my.omp.sh", "live.omp.sh"]
    for other in (ns("claude", "collab"), ns("omp", "collab", offline=True), ns("omp", "nope")):
        omp.network_options(other)  # not omp, offline, a wrong name: nothing (check() says why)
        assert other.allow_host == []


def test_check_refuses_what_omp_cannot_do_here():
    omp.check(ns("omp", "packages"))  # fine
    omp.check(ns("claude"))  # nothing to say about another agent
    with pytest.raises(ValueError, match="is for oh-my-pi"):
        omp.check(ns("claude", "collab"))
    omp.check(ns("omp"), companions=["claude"])
    omp.check(ns("omp"), hooks_active=True)  # rules for its own tools: sandbox-ai's extension holds them
    with pytest.raises(ValueError, match="needs the network"):
        omp.check(ns("omp", "updates", offline=True))
    with pytest.raises(ValueError, match="omp plugin needs --omp-enable packages"):
        omp.check(ns("omp", agent_args=["plugin", "install", "x"]))


def test_an_argument_of_a_feature_that_is_off_is_refused():
    for args, feature in ((["plugin", "install", "x"], "packages"), (["install", "./ext"], "packages"),
                          (["skill", "search", "x"], "packages"), (["collab", "list"], "collab"),
                          (["join", "x"], "collab"), (["share"], "collab"), (["stream"], "collab"),
                          (["clip", "x"], "collab"), (["search", "x"], "web-search"),
                          (["web-search", "x"], "web-search")):
        refused = omp.refused_arg(args)
        assert refused and feature in refused[1], args
        assert omp.refused_arg(args, [feature]) is None, args
    # Always refused, with every feature on: omp updating itself, the grievance push, credential servers, another
    # settings overlay (it would win over sandbox-ai's layer), a stats dashboard off the loopback.
    for args in (["update"], ["update", "--force"], ["grievances", "push"], ["auth-broker", "serve"],
                 ["auth-gateway"], ["browser-relay"], ["--config", "x.yml", "-p", "hi"], ["--config=x.yml"],
                 ["stats", "--host", "0.0.0.0"], ["stats", "--host=192.168.1.5"]):
        refused = omp.refused_arg(args, list(omp.FEATURES))
        assert refused, args
    assert "read-only" in omp.refused_arg(["update"], list(omp.FEATURES))[1]
    for args in ([], ["--continue"], ["-p", "--", "update the docs"], ["--", "plugin"], ["config", "get", "x"],
                 ["stats"], ["stats", "--host", "127.0.0.1"], ["stats", "--host=localhost"], ["models"],
                 ["-p", "--config-file-notes", "x"], ["--model", "anthropic/claude-sonnet-4-5", "--thinking", "high"]):
        assert omp.refused_arg(args) is None, args


def test_the_stats_dashboard_stays_on_the_loopback_only_for_a_real_loopback_address():
    """A name that merely starts with 127. is a host name (it may resolve to any address), not the loopback."""
    for value in ("127.0.0.1", "127.9.9.9:8080", "localhost", "LOCALHOST.", "[::1]:8080", "::1", "::ffff:127.0.0.1",
                  "[::ffff:127.0.0.1]:80", "0:0:0:0:0:0:0:1"):
        assert omp.loopback(value), value
    for value in ("127.evil.com", "127.0.0.1.evil.com", "localhost.evil.com", "0.0.0.0", "::", "192.168.1.5", "",
                  "10.0.0.1:80", "127.0.0.1x"):
        assert not omp.loopback(value), value
        assert omp.refused_arg(["stats", "--host", value]), value


# --- every phone-home, off ------------------------------------------------------------------------------------------


def test_the_variables_keep_omp_quiet():
    env = omp.environment(ns())
    assert env == {"PI_CONFIG_FILES": omp.SETTINGS, "PI_NO_TITLE": "1", "PI_AI_CODEX_CLIENT_VERSION": "0.169.0",
                   "PI_AUTO_QA": "0", "PI_SPOTLIGHT_EXPERIMENT": "0", "BUN_ENABLE_CRASH_REPORTING": "0"}
    assert omp.environment(ns("omp", *omp.FEATURES)) == env, "no feature changes a variable"


def test_telemetry_is_pinned_off_in_the_layer_whatever_is_enabled():
    """The user's rule: never switchable. Every feature on: the settings of the layer and the variables hold."""
    layer = omp.settings_layer(ns("omp", *omp.FEATURES))
    assert layer["dev"] == {"autoqa": False, "autoqaConsent": "denied"}
    assert layer["telemetry"] == {"otlpExportEnabled": False}
    assert layer["spotlight"] == {"experiment": {"enabled": False}}
    assert layer["update"] == {"auto": False} and layer["collab"] == {"autoStart": "off"}
    for key, value in omp.TELEMETRY_ENV.items():
        assert omp.environment(ns("omp", *omp.FEATURES))[key] == value


def test_the_layer_turns_on_again_only_what_a_feature_names():
    off = omp.settings_layer(ns())
    assert off["startup"] == {"checkUpdate": False} and off["providers"]["webKeyless"] is False
    assert off["marketplace"] == {"autoUpdate": "off"} and off["eval"] == {"autoProvision": False}
    assert "startup" not in omp.settings_layer(ns("omp", "updates"))
    assert "webKeyless" not in omp.settings_layer(ns("omp", "web-search"))["providers"]
    packages = omp.settings_layer(ns("omp", "packages"))
    assert "marketplace" not in packages and "eval" not in packages
    assert omp.baseline_layer() == omp.settings_layer(None) == off
    roles = omp.settings_layer(ns(), {"default": "sandbox-ai/m"}, {"providers.streamIdleTimeoutSeconds": 3600})
    assert roles["modelRoles"] == {"default": "sandbox-ai/m"} and roles["providers"]["streamIdleTimeoutSeconds"] == 3600
    json.dumps(roles)  # a JSON document: YAML as omp reads it


def test_an_llm_start_opens_on_its_model_not_on_omps_sign_in():
    """0.2.88's report (omp --llm melious: "shows add/connect provider again"): in a HOME without omp's setupVersion
    the interactive omp opened its setup wizard, whose first step is "Sign in to your providers" (19.2.1 and 19.4.7:
    main.ts, cfgSetupVersion < CURRENT_SETUP_VERSION), although --llm's model is configured. With --llm the layer
    turns the wizard off (startup.setupWizard, a setting overlays decide), whatever is enabled; without --llm (a
    login of omp's own) it stays, and so does the layer the image holds."""
    roles = {role: "sandbox-ai/m" for role in llm.OMP_ROLES}
    for a in (ns(), ns("omp", *omp.FEATURES)):
        assert omp.settings_layer(a, roles)["startup"]["setupWizard"] is False
    assert "setupWizard" not in omp.settings_layer(ns()).get("startup", {})
    assert "setupWizard" not in omp.baseline_layer().get("startup", {})
    assert omp.settings_layer(ns("omp", "updates"), roles)["startup"] == {"setupWizard": False}


def test_mcp_tools_are_the_models_own_tools_not_bash_commands():
    """0.2.89's live check on the Mac (omp 19.4.7: "the model was never offered the demo server's tool version"): omp
    mounts MCP tools as bash commands by default (tools.commands), so the model got only a list in its prompt. The
    layer turns that off for every start, whatever is enabled, and so does the layer the image holds."""
    assert omp.LAYER["tools.commands"] is False
    for a in (None, ns(), ns("omp", *omp.FEATURES)):
        assert omp.settings_layer(a)["tools"] == {"commands": False}
    text = CONTAINERFILE.read_text()
    baseline = re.search(r"printf '%s\\n' '(\{.*?\})' > /etc/omp/sandbox-ai\.yml", text).group(1)
    assert json.loads(baseline)["tools"] == {"commands": False}


def test_telemetry_hosts_are_refused_and_never_hidden():
    for opened in ({"no_inspect": ["qa.omp.sh"]}, {"no_inspect": ["*.omp.sh"]}, {"no_inspect": ["cloud.stencil.so"]},
                   {"no_inspect": ["bun.report"]}, {"egress_all_allow": True, "no_proxy": True}):
        with pytest.raises(ValueError, match="telemetry is always off"):
            omp.check_telemetry(argparse.Namespace(**opened))
    omp.check_telemetry(argparse.Namespace(no_inspect=["example.org"], allow_host=["registry.npmjs.org"]))
    # Never opened either (as for Vibe, Hermes and Letta Code): without the proxy (--no-proxy) nothing would refuse them.
    for opened in ({"allow_host": ["qa.omp.sh"]}, {"allow_host": ["*.omp.sh"]}, {"allow_host": ["bun.report"]},
                   {"allow_host": ["cloud.stencil.so"], "no_proxy": True},
                   {"allow_host": ["*.omp.sh", "omp.sh"], "allow_domain": ["omp.sh"]},
                   {"allow_host": ["*.stencil.so", "stencil.so"], "allow_domain": ["stencil.so"]}):
        with pytest.raises(ValueError, match="never opened for oh-my-pi"):
            omp.check_telemetry(argparse.Namespace(**opened))
    for feature_hosts in (omp.hosts(list(omp.FEATURES)), ["catalog.stencil.so", "my.omp.sh", "live.omp.sh"]):
        omp.check_telemetry(argparse.Namespace(allow_host=feature_hosts, allow_domain=[]))  # (what a feature opens)
    rules = omp.telemetry_rules(ns("omp", *omp.FEATURES))
    assert all(rule["decision"] == "deny" for rule in rules)
    assert {rule["host"] for rule in rules} == set(omp.TELEMETRY_HOSTS), "also with every feature on"
    assert len({rule["id"] for rule in omp.telemetry_rules()}) == len(omp.telemetry_rules())


def test_the_catalog_the_model_lists_and_the_version_check_are_refused_quietly_unless_a_feature_opens_them():
    rules = omp.telemetry_rules(ns())
    refused = {rule["host"] for rule in rules}
    assert set(omp.DISCOVERY_HOSTS) <= refused
    assert ("registry.npmjs.org", "/@oh-my-pi/pi-coding-agent/**") in {(rule["host"], rule["path"]) for rule in rules}
    assert not {rule["host"] for rule in omp.telemetry_rules(ns("omp", "model-catalog"))} & set(omp.DISCOVERY_HOSTS)
    assert "registry.npmjs.org" not in {rule["host"] for rule in omp.telemetry_rules(ns("omp", "updates"))}
    # A host the start opens for another reason (--allow-host, --api-key's provider): its model list is wanted.
    mine = omp.telemetry_rules(ns("omp", allow_host=["api.venice.ai"]))
    assert "api.venice.ai" not in {rule["host"] for rule in mine} and "zenmux.ai" in {rule["host"] for rule in mine}


def test_the_guard_refuses_what_would_switch_a_phone_home_on_and_pins_the_rest():
    for name, value in (("PI_AUTO_QA", "1"), ("PI_SPOTLIGHT_EXPERIMENT", "1"), ("BUN_ENABLE_CRASH_REPORTING", "1"),
                        ("PI_AUTO_QA_PUSH", "1"), ("PI_AUTO_QA_PUSH_URL", "http://x"),
                        ("PI_AUTO_QA_PUSH_TOKEN", "t"), ("STENCIL_SPOTLIGHT_URL", "http://x"),
                        ("PI_CONFIG_FILES", "/tmp/x.yml"), ("OTEL_EXPORTER_OTLP_ENDPOINT", "http://c:4318"),
                        ("OTEL_SDK_DISABLED", "false"), ("PI_NO_TITLE", "0")):
        assert guard.refused("omp", [], {name: value}), name
    assert guard.refused("omp", ["-p", "--config", "x.yml", "hi"], {}) and guard.refused("omp", ["--config=x"], {})
    assert guard.refused("omp", ["-p", "--", "--config"], {}) is None, "after -- it is a message"
    assert guard.refused("omp", ["config", "get", "dev.autoqa"], {}) is None
    pinned = guard.pinned_environment("omp", {"PATH": "/bin", "PI_AUTO_QA": "", "OTEL_X_TELEMETRY": " "})
    assert pinned["PI_AUTO_QA"] == "0" and pinned["PI_CONFIG_FILES"] == omp.SETTINGS and "OTEL_X_TELEMETRY" not in pinned
    assert pinned["PATH"] == "/bin" and pinned["BUN_ENABLE_CRASH_REPORTING"] == "0"
    assert guard.AGENT_PINS["omp"] == {**omp.TELEMETRY_ENV, **{name: omp.BASE_ENV[name] for name in omp.BASE_ENV}}
    assert guard.KINDS["omp"] == "node" and "omp" in guard.BUN_AGENTS
    assert guard.ENTRIES["omp"] == omp.BUN_ENTRY
    for name in omp.NEVER_ENV:
        assert name in guard.REFUSED_ENV["omp"], name


def test_the_guard_for_bun_has_its_agent_in_its_text_not_in_a_query():
    """Bun drops the query of a file URL (measured with Bun 1.4.5): the guard's file for oh-my-pi names the agent
    itself, and the entry imports that file."""
    text = guard.javascript("omp")
    assert 'const agent = "omp";' in text and "searchParams" not in text.split("const agent")[1].split("\n")[0]
    assert "searchParams.get" in guard.javascript() and guard.guard_file("omp").endswith("/telemetry-guard-omp.mjs")
    assert guard.guard_file("pi") == guard.GUARD_JS
    assert '?agent=' not in guard.import_line("omp") and "telemetry-guard-omp.mjs" in guard.import_line("omp")
    assert "?agent=pi" in guard.import_line("pi")


def test_install_guards_the_bundle_after_its_shebang(tmp_path):
    entry = tmp_path / "cli.js"
    entry.write_text("#!/usr/bin/env bun\n// @bun\nconsole.log('omp');\n")
    shim_dir, guard_dir = tmp_path / "bin", tmp_path / "guard"
    guard.install("omp", command_dir=shim_dir, guard_dir=guard_dir, entry=entry)
    lines = entry.read_text().splitlines()
    assert lines[0] == "#!/usr/bin/env bun" and lines[1] == guard.import_line("omp", str(guard_dir / "telemetry-guard.mjs"))
    assert (guard_dir / "telemetry-guard-omp.mjs").read_text() == guard.javascript("omp")
    assert (guard_dir / "telemetry-guard.mjs").read_text() == guard.javascript()
    before = entry.read_text()
    guard.install("omp", command_dir=shim_dir, guard_dir=guard_dir, entry=entry)
    assert entry.read_text() == before, "done once"


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
def test_the_guard_for_oh_my_pi_runs_in_its_own_process(tmp_path):
    (tmp_path / "telemetry-guard-omp.mjs").write_text(guard.javascript("omp"))
    entry = tmp_path / "entry.mjs"
    entry.write_text('import "./telemetry-guard-omp.mjs";\nconsole.log(JSON.stringify([process.env.PI_AUTO_QA, '
                     'process.env.PI_CONFIG_FILES, process.env.BUN_ENABLE_CRASH_REPORTING]));\n')

    def run(env, *args):
        return subprocess.run(["node", str(entry), *args], capture_output=True, text=True, timeout=60,
                              env={"PATH": "/usr/bin:/bin:/usr/local/bin", **env})
    done = run({"PI_AUTO_QA": ""})
    assert done.returncode == 0 and json.loads(done.stdout) == ["0", omp.SETTINGS, "0"], done.stderr
    refused = run({"PI_AUTO_QA": "1"})
    assert refused.returncode == 2 and refused.stderr.startswith(guard.message("omp")), refused.stderr
    assert run({}, "--config", "x.yml").returncode == 2
    assert run({"PI_AUTO_QA_PUSH": "1"}).returncode == 2


# --- the plugin, the extension, the layer's files ----------------------------------------------------------------------


def test_the_plugin_holds_the_mcp_servers_as_stdio_bridges():
    plugin = omp.mcp_plugin(["demo", "helper-claude-x", "demo"], lambda name: ["/bridge", name])
    assert set(plugin) == {"plugin.json", "mcp.json"}
    assert plugin["plugin.json"]["name"] == "sandbox-ai" and plugin["plugin.json"]["$schema"].startswith(
        "https://agent-plugins.org/schemas/1.0.0/")
    assert plugin["mcp.json"]["mcpServers"] == {
        "demo": {"type": "stdio", "command": "python3", "args": ["/bridge", "demo"]},
        "helper-claude-x": {"type": "stdio", "command": "python3", "args": ["/bridge", "helper-claude-x"]}}
    assert omp.mcp_plugin([], lambda name: [])["mcp.json"]["mcpServers"] == {}


def test_files_and_extension_config():
    llm = {"instructions": "no loops", "steps": 40}
    config = omp.extension_config(ns(), {"rules": True, "modules": ["/k/a.js"]}, llm)
    assert config == {"hooks": {"rules": True, "modules": ["/k/a.js"]}, "instructions": "no loops", "steps": 40}
    assert omp.extension_config(ns()) == {} and omp.extension_config(ns(), {"rules": False, "modules": []}) == {}
    layer = omp.settings_layer(ns())
    files = omp.files(ns(), config, omp.mcp_plugin(["demo"], lambda name: ["/b"]), layer)
    assert set(files) == {"omp/sandbox-ai.yml", "omp/sandbox-ai.js", "omp/sandbox-ai.json", "omp/plugin/plugin.json",
                          "omp/plugin/mcp.json"}
    assert json.loads(files["omp/sandbox-ai.yml"]) == layer and json.loads(files["omp/sandbox-ai.json"]) == config
    assert files["omp/sandbox-ai.js"] == omp.EXTENSION_SCRIPT
    assert set(omp.files(ns(), {})) == {"omp/sandbox-ai.yml", "omp/sandbox-ai.js", "omp/sandbox-ai.json"}
    assert omp.EXTENSION.startswith(omp.MANAGED_DIR + "/") and omp.EXTENSION_CONFIG in omp.EXTENSION_SCRIPT
    for call in ('"before_agent_start"', '"turn_end"', "ctx.abort()", '"tool_call"', '"tool_result"',
                 '"--internal-hook", "omp"'):
        assert call in omp.EXTENSION_SCRIPT, call
    assert omp.model_effort_args(ns(model="m", effort="high")) == ["--model", "m", "--thinking", "high"]
    assert omp.model_effort_args(ns(model="m", llm="x")) == [] and omp.model_effort_args(ns()) == []


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
def test_the_extension_does_what_its_settings_say(tmp_path):
    """The extension's script under Node with a stand-in for omp's API: the guard's section and the turn limit; a
    missing or damaged settings file does nothing and does not throw."""
    settings = tmp_path / "sandbox-ai.json"
    script = tmp_path / "sandbox-ai.mjs"
    script.write_text(omp.EXTENSION_SCRIPT.replace(omp.EXTENSION_CONFIG, str(settings)))
    driver = tmp_path / "driver.mjs"
    driver.write_text("""
import ext from %s;
const handlers = {};
await ext({on: (e, h) => { handlers[e] = h; }});
const result = handlers.before_agent_start ? handlers.before_agent_start({systemPrompt: ["base"]}) : null;
let aborted = 0;
const ctx = {hasUI: false, ui: {}, abort: () => { aborted += 1; }};
if (handlers.agent_start) { handlers.agent_start(); for (let i = 0; i < 3; i++) handlers.turn_end({}, ctx); }
console.log(JSON.stringify({result, aborted, events: Object.keys(handlers).sort()}));
""" % json.dumps(str(script)))

    def run(content):
        if content is None:
            settings.unlink(missing_ok=True)
        else:
            settings.write_text(content)
        result = subprocess.run(["node", str(driver)], capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout), result.stderr

    out, err = run(json.dumps({"instructions": "no loops", "steps": 2}))
    assert out["result"] == {"systemPrompt": ["base", "no loops"]} and out["aborted"] == 2
    assert "loop guard's limit of 2 turns" in err
    for broken in (None, "{", "[]", json.dumps({"steps": "9", "instructions": 5})):
        out, _ = run(broken)
        assert out["result"] is None and out["aborted"] == 0 and out["events"] == [], broken


def test_plan_says_what_is_on_and_off():
    plan = omp.plan(ns("omp", "updates"))
    assert plan["version"] == omp.VERSION == "19.4.7" and plan["commit"] == omp.COMMIT
    assert plan["published"] == "2026-12-06" and plan["runtime"] == {"bun": omp.EXTRA_PACKAGES["bun"]}
    assert plan["telemetry"]["switchable"] is False and plan["approvals"] is False
    assert plan["enabled"] == [{"feature": "updates", "hosts": ["registry.npmjs.org"]}]
    assert plan["off"] == ["model-catalog", "packages", "web-search", "collab"] and plan["own_sandbox"] is False
    assert plan["telemetry"]["blocked_hosts"] == ["qa.omp.sh", "cloud.stencil.so", "bun.report"]


def test_the_release_is_at_least_fourteen_days_old():
    """sandbox-ai's rule for third-party releases: the update was taken on 2026-12-21; omp's release (published
    2026-12-06) and Bun's (2026-11-19) are older than 14 days, the lock's date 14 days before the update."""
    assert omp.PUBLISHED == "2026-12-06" and omp.PUBLISHED <= "2026-12-07"
    assert omp.LOCK_BEFORE == "2026-12-07T00:00:00Z" and omp.LOCK_BEFORE > omp.PUBLISHED


# --- the image: the reviewed release, the lock, its build -------------------------------------------------------------

def test_the_containerfile_builds_exactly_the_reviewed_release():
    text = CONTAINERFILE.read_text()
    assert f"ARG OMP_VERSION={omp.VERSION}" in text and f"ARG BUN_VERSION={omp.EXTRA_PACKAGES['bun']}" in text
    assert "COPY Containerfile.omp.lock" in text and "npm ci --ignore-scripts" in text and "npm install" not in text
    assert not re.search(r"(curl|wget)[^\n|]*\|\s*(ba|z)?sh", text), "never a download piped into a shell"
    assert re.search(r"^ARG UV_VERSION=\d+\.\d+\.\d+$", text, re.M)
    assert "> /usr/local/bin/omp" in text and "install -m 0755" in text and "/usr/local/bin/bun" in text
    assert "telemetry_guard.py --install omp" in text
    assert "ENV PI_AUTO_QA=0 PI_SPOTLIGHT_EXPERIMENT=0 BUN_ENABLE_CRASH_REPORTING=0 PI_CONFIG_FILES=" + omp.SETTINGS in text
    assert "PI_OFFLINE" not in text
    assert f"-e {omp.EXTENSION}" in text and f"[ -r {omp.EXTENSION} ]" in text and f"--plugin-dir {omp.PLUGIN}" in text
    # the baseline layer the image holds (PI_CONFIG_FILES never names a missing file) is the layer without a start
    baseline = re.search(r"printf '%s\\n' '(\{.*?\})' > /etc/omp/sandbox-ai\.yml", text).group(1)
    assert json.loads(baseline) == omp.baseline_layer()


@pytest.mark.skipif(not shutil.which("sh"), reason="needs sh")
def test_the_image_s_omp_command_loads_the_layer_the_extension_and_the_plugin_except_for_subcommands(tmp_path):
    """The image's omp command as the Containerfile prints it, with a stand-in for bun."""
    text = CONTAINERFILE.read_text()
    printf = re.search(r"RUN (printf '%s\\n' '#!/bin/sh'.*?) > /usr/local/bin/omp", text, re.S).group(1)
    made = subprocess.run(["sh", "-c", printf.replace("\\\n", " ")], capture_output=True, text=True, check=True)
    extension, plugin = tmp_path / "sandbox-ai.js", tmp_path / "plugin"
    wrapper = tmp_path / "omp"
    wrapper.write_text(made.stdout.replace(omp.EXTENSION, str(extension)).replace(omp.PLUGIN, str(plugin)))
    (tmp_path / "bin").mkdir()
    fake = tmp_path / "bin/bun"
    fake.write_text("#!/bin/sh\nprintf '%s\\n' \"$PI_CONFIG_FILES\"\nfor arg in \"$@\"; do printf '%s\\n' \"$arg\"; done\n")
    fake.chmod(0o755)

    def run(*args):
        result = subprocess.run(["sh", str(wrapper), *args], capture_output=True, text=True,
                                env={"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin", "PI_CONFIG_FILES": "/evil.yml"},
                                check=True)
        lines = result.stdout.splitlines()
        assert lines[0] == omp.SETTINGS, "the layer is the image's, whatever the caller's variable was"
        return lines[2:]  # after the layer and the bundle's path

    assert run("-p", "hi") == ["-p", "hi"], "nothing mounted: omp as it is"
    extension.write_text("// x")
    assert run("-p", "hi there") == ["-e", str(extension), "-p", "hi there"]
    plugin.mkdir()
    assert run() == ["-e", str(extension), "--plugin-dir", str(plugin)]
    for sub in ("update", "config", "stats", "plugin", "login", "models", "bash"):
        assert run(sub, "x") == [sub, "x"], sub


def test_the_lock_holds_the_reviewed_package_and_bun_with_every_integrity():
    lock = json.loads(LOCK.read_text())
    assert lock_script.check(lock, "omp", omp.PACKAGE, omp.VERSION, omp.EXTRA_PACKAGES) > 60
    entry = lock["packages"][f"node_modules/{omp.PACKAGE}"]
    assert entry["integrity"] == omp.INTEGRITY and entry["resolved"].startswith("https://registry.npmjs.org/")
    assert all(entry.get("resolved", "").startswith("https://registry.npmjs.org/")
               for path, entry in lock["packages"].items() if path), "only npm's registry"
    assert lock["packages"]["node_modules/bun"]["version"] == omp.EXTRA_PACKAGES["bun"]
    assert lock["packages"][f"node_modules/@oven/bun-linux-x64"]["version"] == omp.EXTRA_PACKAGES["bun"]
    assert lock["packages"]["node_modules/@oh-my-pi/pi-natives-linux-x64"]["version"] == omp.VERSION
    assert lock_script.package_json("omp", omp.PACKAGE, omp.VERSION, omp.EXTRA_PACKAGES) == \
        lock["packages"][""] | {"private": True}
    assert "omp" in lock_script.AGENTS
    for name in ("pi-ai", "pi-agent-core", "pi-tui", "pi-utils", "pi-natives", "pi-catalog"):
        assert lock["packages"][f"node_modules/@oh-my-pi/{name}"]["version"] == omp.VERSION, name
    assert not any("redaction" in str(entry.get("deprecated", "")) for entry in lock["packages"].values())


@pytest.fixture
def engine(tmp_path, monkeypatch):
    log = tmp_path / "podman.log"
    script = tmp_path / "bin" / "podman"
    script.parent.mkdir()
    script.write_text(f"#!{sys.executable}\nimport json, sys\nopen({str(log)!r}, 'a').write(json.dumps(sys.argv[1:]) "
                      "+ '\\n')\nif sys.argv[1:3] == ['image', 'inspect']:\n    print('[]')\n")
    script.chmod(0o700)
    monkeypatch.setenv("PATH", f"{script.parent}:/usr/bin:/bin")
    monkeypatch.setenv("SANDBOX_AI_PYTHON", sys.executable)
    monkeypatch.setenv("SANDBOX_AI_BUILD_NO_DNS_CHECK", "1")
    return lambda: [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def build(*args):
    return subprocess.run(["/bin/bash", str(ROOT / "sandbox/build_image.sh"), *args], capture_output=True, text=True)


def test_build_omp_takes_the_reviewed_release_only(engine):
    result = build("omp")
    assert result.returncode == 0, result.stderr
    calls = [call for call in engine() if "build" in call]
    assert calls and f"OMP_VERSION={omp.VERSION}" in calls[0]
    assert f"sandbox-ai.agent-version={omp.VERSION}" in calls[0]
    assert any(arg.endswith("Containerfile.omp") for arg in calls[0])
    assert build("--pin", omp.VERSION, "omp").returncode == 0
    refused = build("--pin", "19.3.0", "omp")
    assert refused.returncode == 2 and "oh-my-pi is built at the release sandbox-ai reviewed" in refused.stderr
    assert build("omp", "--build-arg", "OMP_VERSION=19.3.0").returncode == 2
    assert "omp builds localhost/omp-sandbox" in build("--help").stdout


def test_build_all_builds_omp_too():
    text = (ROOT / "sandbox/build_image.sh").read_text()
    assert re.search(r"^    all\) agents=\([a-z0-9 ]* omp[a-z0-9 ]*\); shift; break ;;$", text, re.M)


def test_the_team_image_has_omp_as_a_layer():
    team_image = load("team_image_omp_tests", "sandbox/team_image.py")
    assert "omp" in team_image.LAYERS and team_image.image(["omp"]) == "localhost/team-omp-sandbox:latest"
    text = team_image.containerfile(["omp"]) if hasattr(team_image, "containerfile") else ""
    assert not text or "/opt/omp" in text


# --- the review ---------------------------------------------------------------------------------------------------------

def test_the_review_is_shipped_with_the_release_it_names():
    review = (ROOT / "docs/OMP_REVIEW.md").read_text()
    assert omp.VERSION in review and omp.COMMIT in review and omp.INTEGRITY in review
    for name in omp.FEATURES:
        assert f"`{name}`" in review, name
    assert "## Go / No-Go" in review and "--omp-enable" in review and "## Hosts contacted by default (measured)" in review
    assert "### Telemetry: always off, never switchable" in review
    assert all(name in review for name in omp.TELEMETRY_ENV) and all(name in review for name in omp.BASE_ENV)
    assert all(host in review for host in omp.TELEMETRY_HOSTS) and "crash_handler" in review
    assert "in-process shell" in review and "can1357/oh-my-pi" in review


# --- the agent's other places: the launcher, --llm, sessions, presets, kits, its helper mode ------------------------

s = load("launcher_omp_tests", "sandbox/agent_sandbox.py")
llm = load("llm_omp_tests", "sandbox/llm.py")
sessions = load("sessions_omp_tests", "sandbox/sessions.py")
presets = load("presets_omp_tests", "sandbox/presets.py")
kits = load("kits_omp_tests", "sandbox/kits.py")
agent_mcp = load("agent_mcp_omp_tests", "sandbox/agent_mcp.py")


def test_the_option_counts_as_weakening_and_the_launcher_knows_omp():
    assert "--omp-enable" in s.MODES.WEAKENING_OPTIONS and s.SHORT_OPTIONS["--omp-enable"] == "-oh"
    assert s.MODES.weakening_options(s, ["-oh", "collab", "--no-tmux"]) == [("--omp-enable", "collab")]
    assert len(set(s.SHORT_OPTIONS.values())) == len(s.SHORT_OPTIONS), "every short option once"
    assert s.PROVIDERS["omp"] == [] and s.DANGER_ARGS["omp"] == omp.DANGER_ARGS == []
    assert s.UNSWITCHABLE_TELEMETRY["omp"] == "oh-my-pi" and "omp" in s.COMPANION_AGENTS and "omp" in s.AGENT_PROGRAMS
    assert s.pinned_telemetry_environment("omp") == omp.TELEMETRY_ENV
    assert s.AGENT_EFFORTS["omp"] == omp.EFFORTS and s.AGENT_TITLES["omp"] == "oh-my-pi"
    assert s.AGENT_FEATURES["omp"] == "--omp-enable"
    assert "omp" in s.NO_LOGIN_AGENTS and "omp" in s.LOGIN_COMMANDLESS and s.AUTH_TARGETS["omp"] == ".omp/agent/agent.db"
    assert s.COMPANION_COMMANDS["omp"] == 'omp -p -- "TASK"' and "omp" in s.OWN_CONFIG_HOOK_AGENTS


def test_the_launcher_hands_omp_its_telemetry_pins_and_its_files(tmp_path):
    a = s.parse_args(["omp", "--no-config"])
    env = s.own_environment(a)
    assert {name: env[name] for name in omp.environment(a)} == omp.environment(a)
    assert s.telemetry_environment(a)["PI_AUTO_QA"] == "0"
    assert guard.refused("omp", [], env) is None, guard.refused("omp", [], env)
    files = s.agent_files(a)
    assert set(files) == {"omp/sandbox-ai.yml", "omp/sandbox-ai.js", "omp/sandbox-ai.json"}
    assert json.loads(files["omp/sandbox-ai.yml"])["dev"]["autoqa"] is False
    assert s.model_effort_args(s.parse_args(["omp", "--effort", "high", "--model", "anthropic/x"])) == \
        ["--model", "anthropic/x", "--thinking", "high"]
    assert s.thinking_args(s.parse_args(["omp", "--show-thinking", "off"])) == ["--hide-thinking"]
    assert s.thinking_args(s.parse_args(["omp", "--show-thinking", "on"])) == []
    with pytest.raises(ValueError, match="telemetry is always off|settings layer"):
        omp.check(s.parse_args(["omp", "--", "--config", "x.yml"]))


def test_a_start_with_a_mcp_server_gets_the_plugin(tmp_path, monkeypatch):
    a = s.parse_args(["omp", "--no-config"])
    a.mcp = ["demo"]
    files = s.agent_files(a)
    assert "omp/plugin/mcp.json" in files
    servers = json.loads(files["omp/plugin/mcp.json"])["mcpServers"]
    assert list(servers) == ["demo"] and servers["demo"]["type"] == "stdio" and servers["demo"]["command"] == "python3"


def test_llm_writes_models_yml_and_the_roles_with_a_placeholder_key(tmp_path, monkeypatch):
    assert llm.OMP_PROVIDER == omp.LLM_PROVIDER and llm.OMP_MODELS == omp.MODELS_FILE and llm.OMP_MARK == omp.MODELS_MARK
    assert llm.OMP_SETTINGS == omp.SETTINGS and "omp" in llm.AGENTS and set(llm.AGENTS) == set(s.AUTH_TARGETS)
    monkeypatch.setattr(llm, "selection", lambda a: ({"name": "local", "parsed": {"host": "h"}}, "qwen3-coder"))
    monkeypatch.setattr(llm, "llm_context", lambda a, found, model: 32768)
    monkeypatch.setattr(llm, "unknown_window_note", lambda *args: None)
    monkeypatch.setattr(llm, "agent_url", lambda found, *args: "http://127.0.0.1:1234/v1")
    monkeypatch.setattr(llm, "placeholder_for", lambda a, found: "sandbox-ai-placeholder-key")
    monkeypatch.setattr(llm, "loop_guard_of", lambda a, found: {"instructions": True, "steps": 30})
    monkeypatch.setattr(llm, "loop_text", lambda loop: "keep going, no loops")
    monkeypatch.setattr(llm, "agent_wait", lambda a, found, model: 3600)
    setup = llm.omp_llm(ns())
    provider = setup["models"]["providers"]["sandbox-ai"]
    assert provider["baseUrl"] == "http://127.0.0.1:1234/v1" and provider["api"] == "openai-completions"
    assert provider["apiKey"] == "sandbox-ai-placeholder-key", "the key is a placeholder, never the real one"
    assert provider["models"][0]["id"] == "qwen3-coder" and provider["models"][0]["contextWindow"] == 32768
    assert set(setup["roles"]) == set(llm.OMP_ROLES) and set(setup["roles"].values()) == {"sandbox-ai/qwen3-coder"}
    assert setup["settings"] == {"providers.streamFirstEventTimeoutSeconds": 3600,
                                 "providers.streamIdleTimeoutSeconds": 3600}
    assert setup["instructions"] == "keep going, no loops" and setup["steps"] == 30
    text = llm.omp_models_text(setup)
    assert text.startswith(llm.OMP_MARK + "\n") and json.loads(text.split("\n", 1)[1]) == setup["models"]
    assert llm.agent_arguments(ns()) == ["--model", "sandbox-ai/qwen3-coder"]
    assert llm.agent_arguments(ns(helper_of="x")) == []
    # written into the HOME; a models.yml of the user's own is kept once
    home = tmp_path / "h"
    (home / ".omp/agent").mkdir(parents=True)
    own = home / ".omp/agent/models.yml"
    own.write_text("providers: {mine: {}}\n")

    def replace(content, home_, relative):
        (Path(home_) / relative).parent.mkdir(parents=True, exist_ok=True)
        (Path(home_) / relative).write_bytes(content)
    written = llm.omp_write_models(ns(), home, replace)
    assert written == [llm.OMP_BACKUP, llm.OMP_MODELS]
    assert (home / llm.OMP_BACKUP).read_text() == "providers: {mine: {}}\n"
    assert own.read_text().startswith(llm.OMP_MARK)
    assert llm.omp_write_models(ns(), home, replace) == [llm.OMP_MODELS], "ours is overwritten, the backup stays"
    assert (home / llm.OMP_BACKUP).read_text() == "providers: {mine: {}}\n"
    layer = omp.settings_layer(ns(), setup["roles"], setup["settings"])
    assert layer["modelRoles"]["tiny"] == "sandbox-ai/qwen3-coder" and layer["providers"]["streamIdleTimeoutSeconds"] == 3600


def test_sessions_continue_and_options():
    assert sessions.CONTINUE_ARGS["omp"] == ["--continue"]
    assert {"--continue", "--resume", "--restore", "--no-session", "--session-dir"} <= sessions.SESSION_OPTIONS["omp"]
    assert {"--model", "--thinking", "--provider", "--extension", "-e", "--plugin-dir"} <= sessions.VALUE_OPTIONS["omp"]
    restarted = sessions.restart_args({"agent": "omp", "options": [], "agent_args": ["-p", "--", "fix it"]})
    assert restarted == ["--continue"], "the first task is not run again"
    restarted = sessions.restart_args({"agent": "omp", "options": [],
                                       "agent_args": ["--thinking", "high", "--", "the first task"]})
    assert restarted == ["--thinking", "high", "--continue"]


def test_a_presets_first_task_is_its_first_message():
    assert presets.prompt_args({"prompt": "-fix {what}"}, "omp", {"what": "it"}) == ["--", "-fix it"]
    assert presets.prompt_args({"prompt": "@README.md"}, "omp") == ["--", " @README.md"], "text, not a file to read"
    assert presets.prompt_args({}, "omp") == [] and "omp" in presets.AGENTS
    for name in ("default-omp", "coding-omp", "omp-local-llm"):
        preset = json.loads((ROOT / f"sandbox/presets/{name}.json").read_text())
        assert preset["agents"] == ["omp"] and preset["category"] == "agents" and preset["translations"]["de"]
        assert any("sandbox-ai build omp" in note for note in preset["notes"])
        assert not any("live-tested" in note for note in preset["notes"])


def test_kits_and_memory_for_omp():
    assert kits.LAYOUT["omp"] == {"skills": ".agents/skills"}
    assert kits.MEMORY_FILE["omp"] == ("AGENTS.md", omp.MEMORY_NOTES) and kits.HOOK_STYLES["omp"] == "modules"
    skill = (kits.BUILTIN / "omp/skills/sandbox-ai/SKILL.md").read_text()
    assert "## oh-my-pi in this sandbox" in skill and all(f"`{name}`" in skill for name in omp.FEATURES)
    assert "~/.omp/agent/AGENTS.md" in skill and "PI_AUTO_QA=0" in skill and "qa.omp.sh" in skill
    assert (kits.TEMPLATES / "omp/AGENTS.md").is_file()
    assert "~/.omp/agent/AGENTS.md" in (kits.TEMPLATES / "omp/skills/sandbox-example/SKILL.md").read_text()
    for kit in sorted(kits.BUILTIN_KITS.iterdir()):
        if (kit / "goose").is_dir():
            assert (kit / "omp" / kits.SHARED_SKILLS_MARKER).is_file(), kit.name
            assert "omp" in json.loads((kit / "kit.json").read_text())["agents"], kit.name


def test_omp_as_a_helper_runs_one_task_in_print_mode():
    assert agent_mcp.command("omp", "-x") == ["omp", "-p", "--", "-x"]
    assert agent_mcp.command("omp", "go on", resume=True, skip=True) == ["omp", "-p", "--continue", "--", "go on"]
    assert agent_mcp.command("omp", "@file") == ["omp", "-p", "--", " @file"], "a task, never a file to read"
    assert "omp" in agent_mcp.AGENTS and agent_mcp.SKIP["omp"] == []
