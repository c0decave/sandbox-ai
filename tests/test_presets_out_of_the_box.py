"""Every preset works out of the box - for a fresh user, on this machine and on a remote host (user, 2026-11-29: "Grosser
Review ALLER Presets: sie MUESSEN out of the box mit perfekten Default-Configs funktionieren, lokal und auf Remote-Hosts;
wenn etwas fehlt oder nicht funktioniert, muss sandbox-ai es fixen koennen, damit das Preset benutzbar ist"; "alle MCP
server muessen PER DEFAULT funktionieren").

A fresh user is a live_fakes.Host: an empty HOME, Podman with no image, no MCP server added, no toolchain, no LLM
server, no VPN profile, no secret; only the published catalogs are read (stand-ins of every entry, test_presets_all.py's
fresh_catalogs: no network). The real ./sandbox-ai, Podman and ssh faked. For every built-in preset, with its first agent:

  1. static: every name the preset refers to is defined - an MCP server of a catalog (also the one a hint says "mcp add"
     for), a service image of sandbox-ai's own Containerfiles, a toolchain of the catalog, an image variant with a
     recipe, a ruleset file;
  2. the dry run of its start (what the app's and the web interface's checks read) is accepted, or refused in words, and
  3. `--fix-plan`, the plan of that dry run, is a plan that covers every lack: each fix says what is missing, and is either offered with
     sandbox-ai's own commands, or shown as the human's (with what to do), or refused by the security mode with the
     laxer mode named; no name of it is undefined (an MCP server of no catalog, an image nobody can build);
  4. the plan is complete: `--fix` does what it offers (and, as the human's yes, `--fix-only` the choices and the
     licenses), the human gives what only they have (a task, a target, an API key, an LLM server's address - the test
     does it with the very command the plan names), and then the start goes on as far as its pod. What was left after
     the fixes is a fix of the plan, and so was it before.

Each of it on this machine ("local") and as a start on another host over ssh (`sandbox-ai hosts run HOST -- ...`: the
launcher of that user, its own HOME and Podman store), both fresh."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402
import test_presets_all as TA  # noqa: E402
import toolchain_fakes as TF  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PRESETS = TA.PRESETS
P = TA.P
# What the human gives on a fresh install (a preset's value of this kind that has no default).
HUMAN_VALUES = {"text": "a task for the test", "host": "192.0.2.44", "llm": "api", "vpn": "anon",
                "folder": None}
# The commands of sandbox-ai a fix may be (fixes.COMMANDS): what the app and the web interface run of a plan.
OWN_COMMANDS = ("build", "images", "mcp", "toolchain", "identities", "login", "vpn", "plugins", "kits", "hosts", "llm",
                "secrets", "publish-logins", "folder", "wizard")
# Fixes that only the human can do: said with their command (never run by --fix).
HUMAN = {"value", "llm", "vpn", "service", "secret", "login"}
SECRET_ENV = "SANDBOX_AI_TEST_PRESET_SECRET"
# An MCP server a preset names that is no entry of a catalog on purpose: the human's own endpoint (an x64dbg VM).
OWN_SERVERS = {"x64dbg"}


def _module(name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"oob_{name}", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def values_of(preset):
    """{name: spec} of the values a human must give: required, no default."""
    return {name: spec for name, spec in preset.get("values", {}).items()
            if not spec.get("optional") and spec.get("kind") != "session" and spec.get("default") in (None, "")}


def defaults_of(preset):
    return {key: str(spec["default"]) for key, spec in preset.get("values", {}).items() if "default" in spec}


# --- 1. every name a preset refers to is defined ------------------------------------------------------------------

def catalog_refs(text):
    """[(prefix or "", name)] of every `mcp add mcp:NAME` / `mcp add NAME` / mcp:NAME / hub:NAME in TEXT."""
    found = [(m["prefix"], m["name"]) for m in re.finditer(r"\b(?P<prefix>mcp|hub):(?P<name>[a-z0-9][a-z0-9-]*)", text)]
    found += [("", m["name"]) for m in re.finditer(r"sandbox-ai mcp add (?!mcp:|hub:|applies)(?P<name>[a-z][a-z0-9-]*)\b", text)]
    return found


@pytest.mark.parametrize("name", sorted(PRESETS))
def test_every_name_a_preset_refers_to_is_defined(name):
    preset = PRESETS[name]
    everything = TA.CATALOG_ENTRIES["mcp"] | TA.CATALOG_ENTRIES["hub"]
    text = json.dumps({key: value for key, value in preset.items() if key not in ("translations", "prompt")})
    for prefix, entry in catalog_refs(text):
        if entry in OWN_SERVERS or entry in ("NAME", "ENTRY"):
            continue
        assert entry in (TA.CATALOG_ENTRIES[prefix] if prefix else everything), \
            f"{name}: names the MCP server {prefix + ':' if prefix else ''}{entry}, which no catalog has"
    defaults = defaults_of(preset)
    # (service images: sandbox-ai's own Containerfiles, or yours by name - never a name nobody can build)
    services = TA.s.load_services_module()
    own = set(services.builtin_images())
    for value, _ in P.option_values(preset, defaults, "--service"):
        spec = services.parse_spec(value)
        assert spec["image"] in own, f"{name}: the service {spec['name']} needs an image {spec['image']} nobody builds"
    toolchains = set(TF.TOOLCHAINS)
    for value, _ in P.option_values(preset, defaults, "--toolchain"):
        assert value.split("@")[0] in toolchains, (name, value)
    images = _module("images")
    for value, _ in P.option_values(preset, defaults, "--image-variant"):
        assert value in images.RECIPES or value in {variant for variant, _ in images.variants()}, (name, value)
    if preset.get("rules"):
        assert (ROOT / "sandbox/presets" / preset["rules"]).is_file(), (name, preset["rules"])


# --- 2.-4. a fresh user's start of every preset, here and on another host ------------------------------------------

def registry_of(catalogs):
    """The references the fake Podman's `pull` finds: every image of the stand-in catalogs (by digest) and every base
    image the Containerfiles of sandbox-ai's own (services, Cairn, the browser, Tor) are built FROM."""
    refs = []
    for folder in catalogs.iterdir():
        path = folder / "catalog.json"
        if path.is_file():
            refs += [f"{entry['image']}@{entry['digest']}" for entry in json.loads(path.read_text())["entries"]]
    for containerfile in [*(ROOT / "sandbox/service-images").glob("*/Containerfile"),
                          *(ROOT / "sandbox").glob("Containerfile.*")]:
        text = containerfile.read_text()
        args = dict(re.findall(r"^ARG\s+(\w+)=(\S+)", text, re.MULTILINE))  # (their defaults: the build's own)
        for ref in re.findall(r"^FROM\s+(\S+)", text, re.MULTILINE):
            ref = re.sub(r"\$\{(\w+)\}", lambda m: args.get(m[1], m[0]), ref)
            refs.append(ref)
            # (a FROM pinned as NAME:TAG@DIGEST - the database services of 0.2.91 - is pulled as NAME@DIGEST, as
            # services.build_user_image does)
            pinned = re.fullmatch(r"(.+?/[^/:@]+)(?::[^@/]+)?@(sha256:[0-9a-f]{64})", ref)
            if pinned:
                refs.append(f"{pinned[1]}@{pinned[2]}")
    return refs


def fresh_world(root, where):
    """A fresh user: (the Host it starts on, the Host whose HOME it is, the argv that runs a start there)."""
    TA.fresh_catalogs(root / "catalogs")
    registry = root / "registry.json"
    registry.write_text(json.dumps(registry_of(root / "catalogs")))
    if where == "local":
        made = F.Host(root / "h")
        made.env.update(SANDBOX_AI_LOCAL_CATALOGS=str(root / "catalogs"), FAKE_PODMAN_REGISTRY=str(registry),
                        SANDBOX_AI_SECRETS="file", **{SECRET_ENV: "sk-ant-not-a-key"})
        return made, made, []
    here, there = F.Host(root / "here"), F.Host(root / "there", user="other")
    there.env.update(SANDBOX_AI_LOCAL_CATALOGS=str(root / "catalogs"), FAKE_PODMAN_REGISTRY=str(registry),
                     SANDBOX_AI_SECRETS="file", **{SECRET_ENV: "sk-ant-not-a-key"})
    here.route_ssh("other@coding-101", there)
    assert here.run("hosts", "add", "coding-101", "other@coding-101").returncode == 0
    return here, there, ["hosts", "run", "coding-101", "--"]


def plan_of(out):
    return json.loads(out[out.index("{"):])


def given(values):
    return [word for name, text in values.items() for word in ("--preset-value", f"{name}={text}")]


def journey(name, where, tmp):
    """The whole of one fresh user's start of preset NAME: every step's (status, stdout, stderr)."""
    preset = PRESETS[name]
    agent = preset.get("agents", TA.AGENTS)[0]
    try:
        return _journey(name, where, tmp, preset, agent)
    finally:
        # What the journey's starts left (an MCP server's relay outlives its start by design) ends with the journey, also
        # when it failed: eighty journeys of 8 at a time must never pile up their servers (2026-11-29: ~170 of them, ~8
        # GiB, ended the sandbox's own processes).
        F.end_everything(tmp)


def _journey(name, where, tmp, preset, agent):
    runner, user, via = fresh_world(tmp, where)
    start = [agent, "--preset", name, "--no-tmux"]
    run = lambda *argv, **kw: runner.run(*via, *argv, **kw)  # noqa: E731
    out = {"agent": agent, "user": user, "runner": runner}

    def step(key, *argv, **kw):
        done = run(*argv, **kw)
        out[key] = (done.returncode, done.stdout, done.stderr)
        return done
    step("dry", *start, "--dry-run")
    step("plan", *start, "--fix-plan")
    # The human's values, asked for by the plan; then the plan of the whole start.
    plan = plan_of(out["plan"][1]) if out["plan"][0] == 0 else {"fixes": []}
    typed = {}
    for item in plan["fixes"]:
        if item["kind"] == "value":
            spec = preset["values"][item["name"]]
            typed[item["name"]] = HUMAN_VALUES.get(spec.get("kind", "text")) or "x"
    out["typed"] = typed
    start += given(typed)
    step("plan2", *start, "--fix-plan")
    plan = plan_of(out["plan2"][1]) if out["plan2"][0] == 0 else {"fixes": []}
    # The toolchains' catalog here is a stand-in nobody signed (the published one is signed: no test reads it): the
    # human's own --unsigned does what the plan's command does; every other fix is done by --fix itself.
    for item in plan["fixes"]:
        if item["kind"] == "toolchain" and item["verdict"] == "offered" and not item["terms"]:
            user.run(*item["commands"][0][1:], "--unsigned")
    step("fixed", *start, "--fix")
    # The yes of the human to what only they choose (a Tor profile, a license), then what only they have.
    chosen = [item["id"] for item in plan["fixes"] if item["verdict"] == "offered" and (item["choice"] or item["terms"])
              and not item.get("options")]
    out["chosen"] = chosen
    if chosen:
        step("chosen", *start, "--fix", *[word for ident in chosen for word in ("--fix-only", ident)])
    step("after", *start, "--fix-plan")
    left = plan_of(out["after"][1])["fixes"] if out["after"][0] == 0 else []
    out["left"] = left
    for item in left:
        if item["kind"] == "secret":
            user.run("secrets", "set", item["name"], "--from-env", SECRET_ENV)
        elif item["kind"] == "llm" and item["verdict"] == "manual" and item["id"].endswith(":model"):
            # the server is there and lists no model: the human names one, as the item says (llm add ... --model)
            name = item["id"].split(":")[1]
            record = json.loads((user.home / ".config/sandbox-ai/llm.json").read_text())["endpoints"][name]
            user.run("llm", "add", name, "--kind", record["kind"], "--url", record["url"], "--model", "a-model",
                     "--replace")
        elif item["kind"] == "llm" and item["verdict"] == "manual":
            user.run("llm", "add", item["name"], "--kind", "openai-compatible", "--url", "http://192.168.1.21:4000",
                     "--model", "qwen3")
    step("final", *start)
    return out


# How many fresh users start at once (each one's start has its servers and ~50 MiB per MCP relay; the sandbox has 8 GiB).
MAX_JOURNEYS = int(os.environ.get("SANDBOX_AI_TEST_JOURNEYS") or 4)


def combos():
    return [(name, where) for name in sorted(PRESETS) for where in ("local", "remote")]


@pytest.fixture(scope="module")
def journeys(request, tmp_path_factory):
    """The journeys of the tests selected, run at once (MAX_JOURNEYS at a time: each is its own fresh user)."""
    root = tmp_path_factory.mktemp("presets-oob")
    keys = sorted({(item.callspec.params["name"], item.callspec.params["where"]) for item in request.session.items
                   if item.module is request.module and "where" in getattr(getattr(item, "callspec", None), "params", {})})
    jobs = {key: (key[0], key[1], root / f"{key[0]}-{key[1]}") for key in keys}
    pool = ThreadPoolExecutor(max(2, min(MAX_JOURNEYS, os.cpu_count() or 2)))
    try:
        return dict(zip(jobs, pool.map(lambda job: journey(*job), jobs.values())))
    finally:  # (an interrupted run does not wait for the journeys not yet begun; each ends its own servers)
        pool.shutdown(wait=True, cancel_futures=True)
        F.end_everything(root)


@pytest.mark.parametrize("name,where", combos())
def test_a_fresh_user_starts_every_preset(journeys, name, where):
    found = journeys[(name, where)]
    for key in ("dry", "plan", "plan2", "fixed", "after", "final"):
        status, stdout, stderr = found[key]
        assert "Traceback" not in stderr + stdout, (key, stderr[-3000:])
    # 2. the dry run (what the app's and the web interface's checks read) is accepted or refused in words as it
    # always was; --fix-plan is its plan (HELPFUL_FIXES.md): every lack of it is a fix, below.
    status, stdout, stderr = found["dry"]
    assert status == 0 or "agent-sandbox:" in stderr, stderr[-1500:]
    # 3. the plan covers every lack: nothing without a text, an offer with sandbox-ai's own commands, the human's
    # with what to do, a mode's refusal with the mode that takes it.
    status, stdout, stderr = found["plan"]
    assert status == 0, stderr[-3000:]
    plan = plan_of(stdout)
    assert [item["id"] for item in plan["fixes"]] == list(dict.fromkeys(item["id"] for item in plan["fixes"]))
    for item in plan["fixes"]:
        assert item["missing"] and (item["text"] or item["title"]), item
        if item["verdict"] == "offered":
            assert item["commands"] or item["options"], item
            # (a fix of this host's own setup - R29's loginctl enable-linger where the limits would not hold - is
            # no lack of the preset: shown with its command in the app, run by the CLI's --fix)
            assert item["kind"] == "host" or all(command[0] == "sandbox-ai" and command[1] in OWN_COMMANDS
                                                 for command in item["commands"]), item
        elif item["verdict"] == "manual":
            assert item["why"] and (item["commands"] or item["title"]), item
        else:
            assert item["verdict"] == "refused" and "--mode" in item["why"], item
    # 4. complete: what remains after the fixes is the human's alone, and said as a fix; then the start goes on.
    for item in found["left"]:
        assert not item["needed"] or item["kind"] in HUMAN or item["terminal"] or item["verdict"] == "refused" \
            or item["terms"], (name, where, item)
    status, stdout, stderr = found["final"]
    assert found["user"].stopped_at() is not None or any(
        item["needed"] and (item["verdict"] != "offered" or item["terms"]) for item in found["left"]), \
        (name, where, stderr[-3000:])


# --- what only the human can say: asked once on a terminal, a fix of the plan without one ---------------------------

QUESTION = "[Y]es, all / [c]hoose / [n]o:"


def test_a_preset_value_only_you_can_give_is_asked_once_on_a_terminal(tmp_path):
    """User, 2026-11-29: "wenn etwas fehlt oder nicht funktioniert, muss sandbox-ai es fixen koennen, damit das Preset
    benutzbar ist". The question of the preset time-capsule is yours alone: asked on the terminal, put into the start as
    --preset-value, and the image that is missing too is then the one question of the fix plan - the start goes on."""
    from test_fixes_e2e import on_terminal
    made = F.Host(tmp_path / "h")
    status, said = on_terminal(made, "claude", "--preset", "time-capsule", "--no-tmux",
                               answers=[("question: ", "why does this line exist"), (QUESTION, "")])
    text = " ".join(said.split())
    assert "the preset time-capsule needs What to find out" in text, said[-2000:]
    assert "the image of claude" in text and text.count(QUESTION) == 1, said[-2000:]
    assert made.stopped_at() is not None, said[-1500:]  # (the start went on: as far as its pod)


def test_without_a_terminal_a_missing_value_is_listed_with_everything_else_and_the_command(tmp_path):
    """The refusal of a start without a terminal names every lack at once (the image too, not only the value) and
    ends with the commands: the value's own, as the start's command line."""
    made = F.Host(tmp_path / "h")
    done = made.run("claude", "--preset", "research-memory", "--no-tmux")
    text = " ".join(done.stderr.split())
    assert done.returncode != 0 and "preset research-memory needs: --preset-value question=..." in text, text
    assert "Everything that is missing:" in text and "the image of claude" in text, text
    assert "sandbox-ai claude --preset research-memory --no-tmux --preset-value question=VALUE" in text, text


def test_every_service_that_lacks_its_image_is_in_the_plan_at_once(tmp_path):
    """database-services has two services (PostgreSQL and Redis): the plan listed the first one's image and the
    second one only once the first was built. Both are fixes of the one plan, sandbox-ai's own Containerfiles."""
    made = F.Host(tmp_path / "h")
    done = made.run("claude", "--preset", "database-services", "--no-tmux", "--fix-plan")
    assert done.returncode == 0, done.stderr[-1500:]
    fixes = {item["id"]: item for item in plan_of(done.stdout)["fixes"]}
    assert fixes["service:postgres"]["commands"] == [["sandbox-ai", "images", "build-image", "postgres", "--builtin",
                                                      "postgres"]]
    assert fixes["service:redis"]["commands"] == [["sandbox-ai", "images", "build-image", "redis", "--builtin",
                                                   "redis"]]


def test_an_llm_server_named_for_its_kind_is_added_at_its_usual_address(tmp_path):
    """sandbox-ai --preset ollama on a fresh install: "no LLM endpoint ollama" was only shown (its kind and address
    yours to name). The preset names the kind: added at Ollama's usual address on this host, said with its SECURITY
    line; a raw API server (local-api's `api`) stays the human's, with the command. A server that lists no model is
    one more fix of the plan (the human names the model), not a bare refusal."""
    made = F.Host(tmp_path / "h")
    done = made.run("claude", "--preset", "ollama", "--no-tmux", "--fix-plan")
    fixes = {item["id"]: item for item in plan_of(done.stdout)["fixes"]}
    assert fixes["llm:ollama"]["verdict"] == "offered"
    assert fixes["llm:ollama"]["commands"] == [["sandbox-ai", "llm", "add", "ollama", "--kind", "ollama", "--url",
                                                "http://127.0.0.1:11434"]]
    assert "port 11434" in fixes["llm:ollama"]["security"]
    assert made.run("llm", *fixes["llm:ollama"]["commands"][0][2:]).returncode == 0
    refused = made.run("claude", "--preset", "ollama", "--no-tmux", "--fix-plan")
    assert refused.returncode == 0, refused.stderr[-1500:]
    model = {item["id"]: item for item in plan_of(refused.stdout)["fixes"]}["llm:ollama:model"]
    assert model["verdict"] == "manual" and "--llm ollama:MODEL" in model["why"], model
    done = made.run("claude", "--preset", "local-api", "--no-tmux", "--fix-plan")
    fixes = {item["id"]: item for item in plan_of(done.stdout)["fixes"]}
    assert fixes["llm:api"]["verdict"] == "manual" and "address are yours to name" in fixes["llm:api"]["why"]


def test_a_variant_that_is_not_made_is_made_before_its_image_is_built(tmp_path):
    """qt-cpp (image variant gcc) on a fresh install: the plan built the variant's image first ("gcc is not a usable
    variant") and made the variant after it. The variant's fix makes and builds it: its image's own fix is not
    one more step."""
    made = F.Host(tmp_path / "h")
    done = made.run("claude", "--preset", "qt-cpp", "--no-tmux", "--fix-plan")
    ids = [item["id"] for item in plan_of(done.stdout)["fixes"]]
    assert "variant:gcc" in ids and not any(ident.startswith("image:localhost/claude-sandbox-gcc") for ident in ids), ids


def test_every_default_folder_of_a_preset_is_one_the_start_makes_itself(tmp_path):
    """A folder a preset asks for has a default below ~/sandbox-ai/PRESET/NAME that the start makes (empty), on this
    machine and on another host: no value to give, nothing to create by hand."""
    for name, preset in PRESETS.items():
        for key, spec in preset.get("values", {}).items():
            if spec.get("kind") == "folder" and not spec.get("optional"):
                assert spec.get("create") is True and spec.get("default") == f"~/sandbox-ai/{name}/{key}", (name, key)


@pytest.mark.parametrize("agent,preset", [("opencode2", "python"), ("hermes", "python"), ("dsh", "python"),
                                          ("qwen", "python"), ("goose", "python"), ("goose", "node"), ("dsh", "rust")])
def test_the_language_presets_start_with_every_agent(tmp_path, agent, preset):
    """Live matrix 2026-12-21 (macOS): `sandbox-ai hermes --preset python` (opencode2, dsh, qwen, goose) was refused -
    "preset python is for claude, codex, opencode" - though its options (the python toolchain, PyPI, GitHub) gave
    each of them python3, uv and pip. The language presets are for every agent (qt-cpp: its image variant)."""
    made = F.Host(tmp_path / "h")
    done = made.run(agent, "--preset", preset, "--no-tmux", "--fix-plan")
    assert "is for" not in done.stderr and done.returncode == 0, done.stderr[-1500:]
    assert f"toolchain:{preset}" in {item["id"] for item in plan_of(done.stdout)["fixes"]}, done.stdout[-1500:]
