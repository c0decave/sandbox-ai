"""Mistral Vibe (vibe) as a sandbox-ai agent (sandbox/vibe.py, docs/VIBE_REVIEW.md): the features that turn on again what
a sandbox turns off, its variables (its whole configuration: no file), telemetry that is never switchable (every
phone-home of 3.1.5 and how it is off), the image (the reviewed release's wheel and its dependencies, hash-locked, wheels
only, no pipe into a shell), its build, --llm (a provider and a model as variables), --mcp, sessions, kits and helper
mode. The start itself is in the launcher's contracts (test_agent_sandbox_contracts.py)."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vibe = load("vibe_tests", "sandbox/vibe.py")
guard = load("vibe_guard_tests", "sandbox/telemetry_guard.py")
lock_script = load("vibe_lock_tests", "scripts/vibe_lock.py")
LOCK = ROOT / "sandbox/Containerfile.vibe.lock"
CONTAINERFILE = ROOT / "sandbox/Containerfile.vibe"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()


def ns(agent="vibe", *enable, **more):
    return argparse.Namespace(**{"agent": agent, "vibe_enable": list(enable), "allow_host": [], "secret_env": [],
                                 "offline": False, "agent_args": [], "no_inspect": [], "allow_domain": [], **more})


# --- the features ---------------------------------------------------------------------------------------------------


def test_every_feature_names_what_it_opens_and_says_what_it_does():
    for name, spec in vibe.FEATURES.items():
        assert vibe.FEATURE_SYNTAX.fullmatch(name) and spec["help"], name
        assert all(re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host) for host in spec["hosts"]), name
        assert all(re.fullmatch(r"VIBE_[A-Z0-9_]+", variable) for variable in spec["env"]), name
        assert spec["hosts"] or spec["env"] or spec.get("paths"), name
    assert set(vibe.FEATURES) == {"model-catalog", "updates", "account", "connectors"}
    # No feature for its telemetry: never switchable; none opens a telemetry host or lifts a telemetry variable.
    assert not set(vibe.hosts(list(vibe.FEATURES))) & set(vibe.TELEMETRY_HOSTS)
    assert not {v for spec in vibe.FEATURES.values() for v in spec["env"]} & set(vibe.TELEMETRY_ENV)
    assert not [path for spec in vibe.FEATURES.values() for host, path in spec.get("paths", [])
                if host == "api.mistral.ai" and path.startswith("/v1/datalake")]


def test_parse_happy_sad_edge():
    assert vibe.parse(["updates,account"]) == ["updates", "account"]
    assert vibe.parse([" ACCOUNT ", "account", ",,", "updates"]) == ["account", "updates"]  # each once, blanks ignored
    assert vibe.parse(None) == [] and vibe.parse([]) == []
    with pytest.raises(ValueError, match="not a Mistral Vibe feature"):
        vibe.parse(["telemetry"])
    with pytest.raises(ValueError, match="not a Mistral Vibe feature"):
        vibe.parse(["updates;rm"])


def test_features_are_vibes_alone_and_open_only_their_hosts():
    assert vibe.features(ns("claude", "updates")) == [] and vibe.features(ns("vibe", "updates")) == ["updates"]
    a = ns("vibe", "updates", "account")
    vibe.network_options(a)
    assert a.allow_host == ["pypi.org", *vibe.ACCOUNT_HOSTS]
    vibe.network_options(a)
    assert len(a.allow_host) == 4, "opened once"
    off = ns("vibe", "updates", offline=True)
    vibe.network_options(off)
    assert off.allow_host == [], "--offline: check() refuses the combination"
    bad = ns("vibe", "nonsense")
    vibe.network_options(bad)
    assert bad.allow_host == [], "errors are left to check()"


def test_check_refuses_what_vibe_cannot_do_here():
    vibe.check(ns("vibe"))
    vibe.check(ns("claude"))  # not Vibe's start: nothing to check
    with pytest.raises(ValueError, match="--vibe-enable is for Mistral Vibe"):
        vibe.check(ns("claude", "updates"))
    vibe.check(ns("claude", "updates"), companions=("vibe",))  # --with vibe: its features count
    with pytest.raises(ValueError, match="needs the network"):
        vibe.check(ns("vibe", "updates", offline=True))
    with pytest.raises(ValueError, match="cannot be enforced for Mistral Vibe"):
        vibe.check(ns("vibe"), hooks_active=True)
    with pytest.raises(ValueError, match="cannot be enforced for Mistral Vibe"):
        vibe.check(ns("claude"), hooks_active=True, companions=("vibe",))
    with pytest.raises(ValueError, match="not a Mistral Vibe feature"):
        vibe.check(ns("vibe", "everything"))


def test_what_would_update_or_keep_a_key_is_refused_always():
    for args, word in ((["update"], "update"), (["--check-upgrade"], "--check-upgrade"), (["--setup"], "--setup"),
                       (["--setup=1"], "--setup"), (["--model", "x", "--check-upgrade"], "--check-upgrade")):
        with pytest.raises(ValueError, match="in Mistral Vibe's arguments"):
            vibe.check(ns("vibe", *vibe.FEATURES, agent_args=args))
    # after a "--" of their own they are the prompt's words
    vibe.check(ns("vibe", agent_args=["--", "update", "--setup"]))
    vibe.check(ns("vibe", agent_args=["--prompt=update"]))
    vibe.check(ns("vibe", agent_args=["mcp", "add", "x"]))


# --- telemetry: never switchable ------------------------------------------------------------------------------------


def test_the_variables_keep_vibe_quiet():
    env = vibe.environment(ns())
    assert {name: env[name] for name in vibe.TELEMETRY_ENV} == {"VIBE_ENABLE_TELEMETRY": "false",
                                                                 "VIBE_ENABLE_OTEL": "false",
                                                                 "VIBE_EXPERIMENTS__ENABLE": "false"}
    for name in ("VIBE_ENABLE_UPDATE_CHECKS", "VIBE_ENABLE_AUTO_UPDATE", "VIBE_ENABLE_MODEL_CATALOG",
                 "VIBE_ENABLE_CONNECTORS", "VIBE_EXPERIMENTAL_ENABLE_REMOTE_PLUGINS",
                 "VIBE_EXPERIMENTAL_ENABLE_REGISTRY_SKILLS"):
        assert env[name] == "false", name
    assert env["VIBE_TEST_DISABLE_KEYRING"] == "1"
    assert set(env) == set(vibe.BASE_ENV) | set(vibe.TELEMETRY_ENV)
    assert not set(env) & set(vibe.NEVER_ENV), "no Sentry DSN, ever"


def test_a_feature_sets_only_its_own_variables_to_true_and_telemetry_is_never_among_them():
    for name, spec in vibe.FEATURES.items():
        env = vibe.environment(ns("vibe", name))
        assert {v for v, value in env.items() if value == "true"} == set(spec["env"]), name
        assert {v: env[v] for v in vibe.TELEMETRY_ENV} == vibe.TELEMETRY_ENV, name
    every = vibe.environment(ns("vibe", *vibe.FEATURES))
    assert every["VIBE_ENABLE_TELEMETRY"] == "false" and every["VIBE_ENABLE_OTEL"] == "false"
    assert every["VIBE_ENABLE_AUTO_UPDATE"] == "false", "no feature turns the automatic update on"


def test_telemetry_hosts_are_refused_and_never_hidden():
    vibe.check_telemetry(ns())
    with pytest.raises(ValueError, match="experiments.mistral.services is never opened"):
        vibe.check_telemetry(ns(allow_host=["experiments.mistral.services"]))
    with pytest.raises(ValueError, match="telemetry is always off"):
        vibe.check_telemetry(ns(allow_host=["*.ingest.de.sentry.io"]))
    with pytest.raises(ValueError, match="drop --allow-domain sentry.io"):
        vibe.check_telemetry(ns(allow_host=["*.sentry.io", "sentry.io"], allow_domain=["sentry.io"]))
    with pytest.raises(ValueError, match="must see api.mistral.ai"):
        vibe.check_telemetry(ns(no_inspect=["api.mistral.ai"]))  # its telemetry is a path on the API's host
    with pytest.raises(ValueError, match="must see .*o4507101628137472.ingest.de.sentry.io"):
        vibe.check_telemetry(ns(no_inspect=["o4507101628137472.ingest.de.sentry.io"]))
    with pytest.raises(ValueError, match="keep the proxy"):
        vibe.check_telemetry(ns(egress_all_allow=True, no_proxy=True))
    vibe.check_telemetry(ns(egress_all_allow=True, no_proxy=False))


def rule_map(a=None):
    return {rule["id"]: rule for rule in vibe.telemetry_rules(a)}


def test_the_proxy_refuses_the_telemetry_always_and_the_rest_unless_a_feature_opens_it():
    rules = rule_map(ns())
    refused = {(rule["host"], rule["path"]) for rule in rules.values()}
    for host in ("o4507101628137472.ingest.de.sentry.io", "experiments.mistral.services", "ingest.sentry.io"):
        assert (host, "/**") in refused, host
    assert ("api.mistral.ai", "/v1/datalake/**") in refused, "the usage events: a path on the model API's host"
    assert ("chat.mistral.ai", "/api/v1/code/managed-config/**") in refused, "an organisation's config wins over ours"
    assert ("api.mistral.ai", "/v1/model-catalog/**") in refused and ("api.mistral.ai", "/v1/users/**") in refused
    assert ("api.mistral.ai", "/v1/billing/**") in refused and ("api.mistral.ai", "/v1/connectors/**") in refused
    assert ("pypi.org", "/simple/mistral-vibe/**") in refused and ("console.mistral.ai", "/**") in refused
    assert all(rule["decision"] == "deny" and rule["reason"] for rule in rules.values())
    assert len(rules) == len(vibe.telemetry_rules(ns())), "every id once"
    # Each feature opens its own and nothing of the telemetry; the ids a companion keeps start with telemetry-vibe-
    # or vibe-never-.
    for name, spec in vibe.FEATURES.items():
        opened = {(r["host"], r["path"]) for r in vibe.telemetry_rules(ns("vibe", name))}
        for pair in spec.get("paths", []):
            assert pair not in opened, (name, pair)
        assert ("api.mistral.ai", "/v1/datalake/**") in opened and ("experiments.mistral.services", "/**") in opened
    assert ("pypi.org", "/simple/mistral-vibe/**") not in {(r["host"], r["path"]) for r in
                                                           vibe.telemetry_rules(ns("vibe", "updates"))}
    always = [rule for rule in rules.values() if rule["id"].startswith(("telemetry-vibe-", "vibe-never-"))]
    assert {rule["host"] for rule in always} >= {"experiments.mistral.services", "chat.mistral.ai"}
    assert all(rule["id"].startswith(("telemetry-vibe-", "vibe-never-", "vibe-")) for rule in rules.values())


def test_the_sentry_wildcards_cover_the_domain_itself_too():
    hosts = vibe.rule_hosts()
    assert "ingest.de.sentry.io" in hosts and "*.ingest.de.sentry.io" in hosts and "ingest.sentry.io" in hosts
    assert vibe.telemetry_hosts_in(["o1.ingest.sentry.io"]) == ["*.ingest.sentry.io"]
    assert vibe.telemetry_hosts_in(["api.mistral.ai", "pypi.org"]) == []


# --- the guard ------------------------------------------------------------------------------------------------------


def test_the_guard_pins_vibes_telemetry_and_refuses_what_would_switch_it_on():
    assert guard.NAMES["vibe"] == "Mistral Vibe" and guard.KINDS["vibe"] == "python"
    assert guard.AGENT_PINS["vibe"] == vibe.TELEMETRY_ENV
    assert guard.SITE_PACKAGES["vibe"] == f"/opt/vibe/venv/lib/python{vibe.PYTHON}/site-packages"
    assert guard.refused("vibe", [], dict(vibe.environment(ns()))) is None
    for name, value in (("VIBE_ENABLE_TELEMETRY", "true"), ("VIBE_ENABLE_OTEL", "1"),
                        ("VIBE_EXPERIMENTS__ENABLE", "true"), ("SENTRY_DSN", "https://k@o1.ingest.sentry.io/1"),
                        ("VIBE_OTEL_ENDPOINT", "http://localhost:4318"), ("OTEL_EXPORTER_OTLP_ENDPOINT", "http://x:1")):
        found = guard.refused("vibe", [], {name: value})
        assert found and name in found[0], (name, found)
    assert guard.message("vibe") == "sandbox-ai: Mistral Vibe's telemetry is always off in sandbox-ai and cannot be turned on"
    # the terminal client hands its app server the DSN compiled into the wheel: dropped there, not refused
    env = {"VIBE_CRASH_REPORT_DSN": "https://k@o1.ingest.de.sentry.io/1", "VIBE_ENABLE_TELEMETRY": "True"}
    assert guard.refused("vibe", [], {"VIBE_CRASH_REPORT_DSN": env["VIBE_CRASH_REPORT_DSN"]}) is None
    pinned = guard.pinned_environment("vibe", {"VIBE_CRASH_REPORT_DSN": env["VIBE_CRASH_REPORT_DSN"], "HOME": "/root"})
    assert "VIBE_CRASH_REPORT_DSN" not in pinned and pinned["HOME"] == "/root"
    assert pinned["VIBE_ENABLE_TELEMETRY"] == "false"
    # no other agent's guard drops it
    assert "VIBE_CRASH_REPORT_DSN" in guard.pinned_environment("nanobot", {"VIBE_CRASH_REPORT_DSN": "x"})


def test_the_python_guard_runs_in_every_process_of_vibes_venv(tmp_path):
    environ = {"VIBE_CRASH_REPORT_DSN": "https://k@o1.ingest.de.sentry.io/1", "VIBE_ENABLE_TELEMETRY": " ",
               "PATH": "/usr/bin"}
    guard.python_guard("vibe", environ=environ)
    assert environ["VIBE_ENABLE_TELEMETRY"] == "false" and "VIBE_CRASH_REPORT_DSN" not in environ
    assert environ["VIBE_ENABLE_OTEL"] == "false" and environ["PATH"] == "/usr/bin"
    said, ended = [], []
    refused = {"SENTRY_DSN": "https://k@o1.ingest.sentry.io/1"}

    class Stream:
        def write(self, text):
            said.append(text)

        def flush(self):
            pass

    guard.python_guard("vibe", environ=refused, stderr=Stream(), exit=ended.append)
    assert ended == [2] and "Mistral Vibe's telemetry is always off" in said[0] and "SENTRY_DSN" in said[0]
    pth = guard.pth_line("vibe")
    assert "python_guard('vibe')" in pth
    made = guard.install("vibe", command_dir=tmp_path / "bin", guard_dir=tmp_path / "guard",
                         site_dir=tmp_path / "site")
    assert made == tmp_path / "site" / guard.PTH and "python_guard('vibe')" in made.read_text()


# --- the variables of the start: --mcp and --llm ------------------------------------------------------------------


def test_the_mcp_servers_are_stdio_bridges_named_for_sandbox_ai():
    servers = vibe.mcp_servers(["demo", "demo", "other"], lambda name: ["/sandbox/agent_helpers.py", "--bridge", name],
                               {"other": 600})
    assert [server["name"] for server in servers] == ["sandbox_ai_demo", "sandbox_ai_other"]
    assert servers[0]["transport"] == "stdio" and servers[0]["command"] == "python3"
    assert servers[0]["args"] == ["/sandbox/agent_helpers.py", "--bridge", "demo"] and "tool_timeout_sec" not in servers[0]
    assert servers[1]["tool_timeout_sec"] == 600 and servers[1]["startup_timeout_sec"] == 30
    env = vibe.environment(ns(), servers)
    assert json.loads(env["VIBE_MCP_SERVERS"]) == servers
    assert "VIBE_MCP_SERVERS" not in vibe.environment(ns())


def test_llm_sets_a_provider_a_model_and_the_waits_as_variables_with_a_placeholder_key():
    setup = {"providers": [{"name": "sandbox-ai", "api_base": "http://127.0.0.1:1234/v1",
                            "api_key_env_var": vibe.LLM_KEY_VARIABLE, "api_style": "openai", "backend": "generic"}],
             "models": [{"name": "qwen3-coder", "provider": "sandbox-ai", "alias": "sandbox-ai",
                         "max_context_length": 32768}],
             "alias": "sandbox-ai", "waits": {"VIBE_API_TIMEOUT": 3600, "VIBE_API_STREAM_IDLE_TIMEOUT": 3600}}
    env = vibe.environment(ns(), None, setup)
    assert json.loads(env["VIBE_PROVIDERS"]) == setup["providers"] and json.loads(env["VIBE_MODELS"]) == setup["models"]
    assert env["VIBE_ACTIVE_MODEL"] == "sandbox-ai" and env["VIBE_ENABLE_BUILTIN_MODELS"] == "false"
    assert env["VIBE_API_TIMEOUT"] == "3600" and env["VIBE_API_STREAM_IDLE_TIMEOUT"] == "3600"
    assert "sk-" not in json.dumps(env) and "api_key" not in env["VIBE_PROVIDERS"].replace("api_key_env_var", "")
    assert vibe.model_effort_args(ns(model="mistral-large-4-0", effort="high")) == \
        ["--model", "mistral-large-4-0", "--thinking", "high"]
    assert vibe.model_effort_args(ns(model="x", effort=None, llm="local")) == []


def test_the_note_skill_is_a_skill_vibe_lists():
    text = vibe.note_skill("## Network of this run\n- Tor")
    head, _, body = text.partition("\n---\n\n")
    assert head.startswith(f"---\nname: {vibe.NOTE_SKILL}\ndescription: ")
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", vibe.NOTE_SKILL)
    description = json.loads(head.split("description: ", 1)[1])
    assert 0 < len(description) <= 1024 and body.endswith("- Tor\n")


def test_the_replacing_instructions_are_an_agent_profile_and_a_prompt_file():
    """Vibe 3.1.5's terminal client has no system prompt option (--system-prompt-file is headless only): the replacement is
    an agent profile (agents/NAME.toml: system_prompt_id names prompts/ID.md), chosen by VIBE_DEFAULT_AGENT."""
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.9 and 3.10: the same parser as a package
        import tomli as tomllib
    profile = tomllib.loads(vibe.instructions_profile())
    assert profile["system_prompt_id"] == vibe.INSTRUCTIONS_PROMPT and set(profile) == {
        "display_name", "description", "system_prompt_id"}
    assert re.fullmatch(r"[A-Za-z0-9_-]+", vibe.INSTRUCTIONS_PROMPT) and re.fullmatch(r"[a-z0-9-]+", vibe.INSTRUCTIONS_AGENT)
    assert vibe.instructions_prompt("\nBe brief.\n\n") == "Be brief.\n"
    ns_ = argparse.Namespace(agent="vibe", vibe_enable=[])
    assert "VIBE_DEFAULT_AGENT" not in vibe.environment(ns_)
    assert vibe.environment(ns_, replaced=True)["VIBE_DEFAULT_AGENT"] == vibe.INSTRUCTIONS_AGENT
    assert (vibe.AGENTS_TARGET, vibe.PROMPTS_TARGET) == (".vibe/agents", ".vibe/prompts")


def test_plan_says_what_is_on_and_off():
    plan = vibe.plan(ns("vibe", "updates"))
    assert plan["version"] == vibe.VERSION and plan["package"] == f"mistral-vibe=={vibe.VERSION}"
    assert plan["telemetry"]["switchable"] is False and "api.mistral.ai/v1/datalake/**" in plan["telemetry"]["blocked_paths"]
    assert [item["feature"] for item in plan["enabled"]] == ["updates"]
    assert plan["off"] == ["model-catalog", "account", "connectors"]
    assert "--vibe-enable" not in vibe.help_text() and all(name in vibe.help_text() for name in vibe.FEATURES)
    assert "telemetry is never switchable" in vibe.help_text()


def test_the_release_is_at_least_fourteen_days_old():
    """sandbox-ai's rule for third-party releases: the review was taken on 2026-12-12; Vibe's release (uploaded to PyPI
    2026-11-24, GitHub release the same day) is older than 14 days, the lock's date 14 days before the review."""
    assert vibe.PUBLISHED == "2026-11-24" and vibe.PUBLISHED <= "2026-11-28"
    assert vibe.LOCK_BEFORE == "2026-11-28T00:00:00Z" == lock_script.CUTOFF and vibe.LOCK_BEFORE > vibe.PUBLISHED
    assert vibe.VERSION == lock_script.VERSION and re.fullmatch(r"[0-9a-f]{40}", vibe.COMMIT)
    assert vibe.PYTHON == lock_script.PYTHON


# --- the image: the reviewed release, the lock, its build ------------------------------------------------------------


def test_the_containerfile_builds_exactly_the_reviewed_release():
    text = CONTAINERFILE.read_text()
    assert f"ARG VIBE_VERSION={vibe.VERSION}" in text and "COPY Containerfile.vibe.lock" in text
    assert "--require-hashes" in text and "--no-build" in text and "--no-deps" in text
    assert re.search(r"uv python install --no-bin " + re.escape(vibe.PYTHON), text)
    assert not re.search(r"(curl|wget)[^\n|]*\|\s*(ba|z)?sh", text), "never a download piped into a shell"
    assert not re.search(r"pip install(?! --user)[^\n]*mistral", text) and "uv tool install" not in text
    assert re.search(r"^ARG UV_VERSION=\d+\.\d+\.\d+$", text, re.M)
    assert "telemetry_guard.py --install vibe" in text and "/opt/vibe/venv/bin/vibe /usr/local/bin/vibe" in text
    env = re.search(r"^ENV (VIBE_ENABLE_TELEMETRY=.*)$", text, re.M).group(1)
    pins = dict(item.split("=", 1) for item in env.split())
    assert pins == {**vibe.BASE_ENV, **vibe.TELEMETRY_ENV}, "the image sets exactly what the launcher sets"
    assert "SENTRY_DSN" in text and "VIBE_ENABLE_TELEMETRY=true" in text, "the build checks the guard refuses them"
    assert text.index("RUN python3 -m pip --version && uv --version") < text.index("COPY Containerfile.vibe.lock")
    assert text.rstrip().endswith("ENV HOME=/root\nWORKDIR /work")


def test_the_lock_holds_the_reviewed_release_and_every_requirement_with_hashes():
    blocks = lock_script.hermes_lock().blocks(LOCK.read_text())
    names = {}
    for block in blocks:
        match = re.match(r"([A-Za-z0-9._-]+)==([^\s;]+)", block[0])
        assert match, block[0]
        names[match[1]] = match[2]
        hashes = [line for line in block if "--hash=sha256:" in line]
        assert hashes and all(re.search(r"--hash=sha256:[0-9a-f]{64}", line) for line in hashes), block[0]
    assert names["mistral-vibe"] == vibe.VERSION and names["mistralai-vibe-harness"] and names["pydantic"]
    assert "pywin32" not in names and "colorama" not in names, "Linux only"
    assert "jeepney" in names and "secretstorage" in names, "Linux's keyring packages"
    assert len(names) > 80
    assert "uv pip install --require-hashes --no-build" in LOCK.read_text().splitlines()[0] + LOCK.read_text().splitlines()[1]


def test_the_lock_script_resolves_wheels_only_before_the_cutoff():
    source = (ROOT / "scripts/vibe_lock.py").read_text()
    assert '"--only-binary", ":all:"' in source and '"--exclude-newer", CUTOFF' in source
    assert '"--generate-hashes"' in source and '"--universal"' in source
    header = lock_script.HEADER
    assert vibe.VERSION in header and "2026-11-28" in header and "CPython 3.14" in header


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


def test_build_vibe_takes_the_reviewed_release_only(engine):
    result = build("vibe")
    assert result.returncode == 0, result.stderr
    calls = [call for call in engine() if "build" in call]
    assert calls and f"VIBE_VERSION={vibe.VERSION}" in calls[0]
    assert f"sandbox-ai.agent-version={vibe.VERSION}" in calls[0]
    assert any(arg.endswith("Containerfile.vibe") for arg in calls[0])
    assert build("--pin", vibe.VERSION, "vibe").returncode == 0
    refused = build("--pin", "3.2.3", "vibe")
    assert refused.returncode == 2 and "Mistral Vibe is built at the release sandbox-ai reviewed" in refused.stderr
    assert build("vibe", "--build-arg", "VIBE_VERSION=3.2.3").returncode == 2
    assert "vibe builds localhost/vibe-sandbox" in build("--help").stdout


def test_build_all_builds_vibe_too():
    text = (ROOT / "sandbox/build_image.sh").read_text()
    assert re.search(r"^    all\) agents=\([a-z0-9 ]* vibe[a-z0-9 ]*\); shift; break ;;$", text, re.M)


def test_the_team_image_has_vibe_as_a_layer():
    team_image = load("team_image_vibe_tests", "sandbox/team_image.py")
    assert "vibe" in team_image.LAYERS and team_image.image(["vibe"]) == "localhost/team-vibe-sandbox:latest"
    assert team_image.NAMES["vibe"] == "Mistral Vibe"
    text = team_image.containerfile(["vibe"]) if hasattr(team_image, "containerfile") else ""
    assert not text or "/opt/vibe" in text


# --- the review ---------------------------------------------------------------------------------------------------------


def test_the_review_is_shipped_with_the_release_it_names():
    review = (ROOT / "docs/VIBE_REVIEW.md").read_text()
    assert vibe.VERSION in review and vibe.COMMIT in review and vibe.PUBLISHED in review
    for name in vibe.FEATURES:
        assert f"`{name}`" in review, name
    assert "## Go / No-Go" in review and "--vibe-enable" in review and "## Hosts contacted by default (measured)" in review
    assert "### Telemetry: always off, never switchable" in review
    assert all(name in review for name in (*vibe.TELEMETRY_ENV, *vibe.BASE_ENV, *vibe.NEVER_ENV))
    assert all(host.lstrip("*.") in review for host in vibe.TELEMETRY_HOSTS) and "/v1/datalake" in review
    assert "mistralai/mistral-vibe" in review and "Apache-2.0" in review


# --- the agent's other places: the launcher, --llm, sessions, presets, kits, its helper mode ------------------------

s = load("launcher_vibe_tests", "sandbox/agent_sandbox.py")
llm = load("llm_vibe_tests", "sandbox/llm.py")
sessions = load("sessions_vibe_tests", "sandbox/sessions.py")
presets = load("presets_vibe_tests", "sandbox/presets.py")
kits = load("kits_vibe_tests", "sandbox/kits.py")
agent_mcp = load("agent_mcp_vibe_tests", "sandbox/agent_mcp.py")


def test_the_option_counts_as_weakening_and_the_launcher_knows_vibe():
    assert "--vibe-enable" in s.MODES.WEAKENING_OPTIONS and s.SHORT_OPTIONS["--vibe-enable"] == "-vx"
    assert s.MODES.weakening_options(s, ["-vx", "account", "--no-tmux"]) == [("--vibe-enable", "account")]
    assert len(set(s.SHORT_OPTIONS.values())) == len(s.SHORT_OPTIONS), "every short option once"
    assert s.PROVIDERS["vibe"] == ["api.mistral.ai"], "its maker's model API; the account's hosts are --vibe-enable's"
    assert s.DANGER_ARGS["vibe"] == vibe.DANGER_ARGS == ["--auto-approve"]
    assert s.UNSWITCHABLE_TELEMETRY["vibe"] == "Mistral Vibe" and "vibe" in s.COMPANION_AGENTS
    assert "vibe" in s.AGENT_PROGRAMS and s.pinned_telemetry_environment("vibe") == vibe.TELEMETRY_ENV
    assert s.AGENT_EFFORTS["vibe"] == vibe.EFFORTS and s.AGENT_TITLES["vibe"] == "Mistral Vibe"
    assert s.AGENT_FEATURES["vibe"] == "--vibe-enable" and "vibe" in s.ENABLE_AGENTS
    assert "vibe" in s.NO_LOGIN_AGENTS and "vibe" in s.LOGIN_COMMANDLESS and s.AUTH_TARGETS["vibe"] == ".vibe/.env"
    assert s.COMPANION_COMMANDS["vibe"] == 'vibe --prompt="TASK"' and "vibe" not in s.OWN_CONFIG_HOOK_AGENTS
    assert s.AGENT_THINKING["vibe"][0] == "on" and "vibe" in s.VARIABLE_AGENTS and "vibe" in kits.NO_HOOKS


def test_the_launcher_hands_vibe_its_variables_and_no_files(tmp_path):
    a = s.parse_args(["vibe", "--no-config"])
    env = s.own_environment(a)
    assert {name: env[name] for name in vibe.environment(a)} == vibe.environment(a)
    assert s.telemetry_environment(a)["VIBE_ENABLE_TELEMETRY"] == "false"
    assert guard.refused("vibe", [], env) is None, guard.refused("vibe", [], env)
    assert s.agent_managed(a) is False and vibe.MANAGED_DIR is None, "nothing is mounted at /etc/vibe"
    assert s.model_effort_args(s.parse_args(["vibe", "--effort", "high", "--model", "mistral-medium-3.5"])) == \
        ["--model", "mistral-medium-3.5", "--thinking", "high"]
    assert s.own_environment(s.parse_args(["vibe", "--show-thinking", "off"]))["VIBE_SHOW_THINKING_NODES"] == "false"
    assert s.own_environment(s.parse_args(["vibe", "--show-thinking", "on"]))["VIBE_SHOW_THINKING_NODES"] == "true"
    assert "VIBE_SHOW_THINKING_NODES" not in env
    assert s.own_environment(s.parse_args(["vibe", "--vibe-enable", "updates"]))["VIBE_ENABLE_UPDATE_CHECKS"] == "true"
    with pytest.raises(ValueError, match="in Mistral Vibe's arguments"):
        vibe.check(s.parse_args(["vibe", "--", "update"]))


def test_a_start_with_a_mcp_server_gets_it_as_a_variable(tmp_path):
    a = s.parse_args(["vibe", "--no-config"])
    a.mcp = ["demo"]
    servers = json.loads(s.own_environment(a)["VIBE_MCP_SERVERS"])
    assert [server["name"] for server in servers] == ["sandbox_ai_demo"] and servers[0]["transport"] == "stdio"
    assert servers[0]["command"] == "python3" and "--internal-mcp-bridge" in servers[0]["args"]
    helper = s.parse_args(["vibe", "--no-config"])
    helper.mcp, helper.helper_of = ["demo"], "claude"
    assert "VIBE_MCP_SERVERS" not in s.own_environment(helper), "a helper's Vibe has no MCP servers of its lead's"


def test_the_agent_with_variables_alone_is_a_companion_without_a_managed_directory():
    a = s.parse_args(["claude", "--with", "vibe", "--no-config"])
    assert s.managed_companions(a) == [] and s.variable_companions(a) == ["vibe"]
    assert s.variable_companions(s.parse_args(["claude", "--no-config"])) == []
    env = s.agent_environment(a)
    assert env["VIBE_ENABLE_TELEMETRY"] == "false" and env["VIBE_ENABLE_UPDATE_CHECKS"] == "false"
    assert s.companion_files(a) == {} and s.companion_managed_mounts(a, tmp := Path("/nonexistent")) == []
    del tmp


def test_llm_gives_vibe_a_provider_and_a_model_with_a_placeholder_key(monkeypatch):
    assert llm.VIBE_PROVIDER == vibe.LLM_PROVIDER and llm.VIBE_KEY_VARIABLE == vibe.LLM_KEY_VARIABLE == llm.KEY_VARIABLE
    assert "vibe" in llm.AGENTS and set(llm.AGENTS) == set(s.AUTH_TARGETS) and "vibe" in llm.ONE_MODEL
    monkeypatch.setattr(llm, "selection", lambda a: ({"name": "local", "parsed": {"host": "h"}}, "qwen3-coder"))
    monkeypatch.setattr(llm, "llm_context", lambda a, found, model: 32768)
    monkeypatch.setattr(llm, "unknown_window_note", lambda *args: None)
    monkeypatch.setattr(llm, "agent_url", lambda found, *args: "http://127.0.0.1:1234/v1")
    monkeypatch.setattr(llm, "placeholder_for", lambda a, found: "sandbox-ai-placeholder-key")
    monkeypatch.setattr(llm, "loop_guard_of", lambda a, found: {"instructions": True, "steps": 30})
    monkeypatch.setattr(llm, "loop_text", lambda loop: "keep going, no loops")
    monkeypatch.setattr(llm, "agent_wait", lambda a, found, model: 3600)
    setup = llm.vibe_llm(ns())
    assert setup["providers"] == [{"name": "sandbox-ai", "api_base": "http://127.0.0.1:1234/v1",
                                   "api_key_env_var": "SANDBOX_AI_LLM_KEY", "api_style": "openai", "backend": "generic"}]
    assert setup["models"] == [{"name": "qwen3-coder", "provider": "sandbox-ai", "alias": "sandbox-ai",
                                "max_context_length": 32768}]
    assert setup["alias"] == "sandbox-ai" and setup["key"] == "sandbox-ai-placeholder-key"
    assert setup["waits"] == {"VIBE_API_TIMEOUT": 3600, "VIBE_API_STREAM_IDLE_TIMEOUT": 3600}
    assert setup["instructions"] == "keep going, no loops"
    assert llm.agent_environment(ns(llm="local"), windows=False) == {"SANDBOX_AI_LLM_KEY": "sandbox-ai-placeholder-key"}
    monkeypatch.setattr(llm, "llm_context", lambda a, found, model: None)
    monkeypatch.setattr(llm, "agent_wait", lambda a, found, model: None)
    unknown = llm.vibe_llm(ns())
    assert "max_context_length" not in unknown["models"][0] and unknown["waits"] == {}


def test_sessions_continue_and_options():
    assert sessions.CONTINUE_ARGS["vibe"] == ["--continue"] and "--prompt" in sessions.ONE_SHOT_OPTIONS["vibe"]
    assert {"--model", "--thinking", "--agent", "--approval-policy", "--prompt", "-p"} <= sessions.VALUE_OPTIONS["vibe"]
    assert {"--continue", "-c", "--resume"} <= sessions.SESSION_OPTIONS["vibe"]


def test_a_presets_first_task_is_its_first_message():
    assert presets.prompt_args({"prompt": "fix it"}, "vibe") == ["--", "fix it"]
    assert presets.prompt_args({"prompt": "-rf"}, "vibe") == ["--", "-rf"]
    assert "vibe" in presets.AGENTS
    for name in ("default-vibe", "coding-vibe", "vibe-local-llm"):
        preset = json.loads((ROOT / f"sandbox/presets/{name}.json").read_text())
        assert preset["agents"] == ["vibe"] and preset["id"] == name and "de" in preset["translations"]
        assert "--api-key" in preset["options"] or "--llm" in preset["options"]


def test_kits_and_memory_for_vibe():
    assert "vibe" in kits.AGENTS and kits.LAYOUT["vibe"] == {"skills": ".agents/skills"}
    assert kits.MEMORY_FILE["vibe"] == ("AGENTS.md", vibe.MEMORY_NOTES) and kits.AGENT_NAMES["vibe"] == "Mistral Vibe"
    assert kits.MEMORY_DIRS["vibe"] == () and "no layer a start can install" in kits.NO_HOOKS["vibe"]
    for kit in sorted((ROOT / "sandbox/builtin/kits").glob("*/kit.json")):
        document = json.loads(kit.read_text())
        assert "vibe" in document["agents"], kit
        assert (kit.parent / "vibe/.shared-skills").is_file(), kit


def test_vibe_as_a_helper_runs_one_task_with_the_prompt_as_an_option_value():
    assert agent_mcp.command("vibe", "-rf the tests") == ["vibe", "--prompt=-rf the tests"]
    assert agent_mcp.command("vibe", "more", resume=True, skip=True) == ["vibe", "--continue", "--auto-approve",
                                                                          "--prompt=more"]
    assert "vibe" in agent_mcp.AGENTS and agent_mcp.SKIP["vibe"] == ["--auto-approve"]
