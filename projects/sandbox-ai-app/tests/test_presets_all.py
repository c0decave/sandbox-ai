"""Every preset of the gallery - the app's own (presets.PRESETS) and sandbox-ai's (sandbox-ai presets, as the gallery
converts them) - with every agent it is for: built into a board with its placeholders filled in (VPN profiles of every
kind, Tor included, and LLM servers of every kind registered for real with sandbox-ai's own commands in a private
configuration), its argv dry-run through the launcher. Claude Code with a server without the Anthropic Messages API is
refused by the launcher, and the Model choice of the launch page and the board (wizard_llm) gives --llm and drops
--model. Nothing is contacted: profiles and endpoints are only written."""
import json
import base64
import os

import pytest

from sandbox_ai_app import backend, board as B, presets as PR, wizard_llm as WL

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
AGENTS = ("claude", "codex", "opencode")
WG_PEER = "xTIBA5rboUvnH4htodjb6e697QjLERt1NAB4mZqp8Dg="
SERVERS = (("ollama", "ollama", "http://127.0.0.1:11434", "qwen3-coder:30b"),
           ("lmstudio", "lmstudio", "http://127.0.0.1:1234", "qwen/qwen3-coder-30b"),
           ("llamacpp", "llamacpp", "http://127.0.0.1:8080", "qwen3-coder"),
           ("vllm", "vllm", "http://192.168.1.20:8000", "Qwen/Qwen3-Coder-30B"),
           ("api", "openai-compatible", "http://192.168.1.21:4000", "qwen3"))
ANTHROPIC = {"ollama", "lmstudio", "llamacpp", "vllm", "gateway", "gpu"}


@pytest.fixture(scope="module")
def registered(tmp_path_factory):
    """A sandbox-ai configuration of its own with VPN profiles (WireGuard, Tailscale, Tor) and LLM servers of every
    kind (a raw OpenAI-compatible API, one with the Anthropic API, a vLLM behind the Tailscale profile)."""
    root = tmp_path_factory.mktemp("presets-all")
    patch = pytest.MonkeyPatch()
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state")):
        patch.setenv(name, str(root / sub))
    patch.setenv("SANDBOX_AI_SECRETS", "file")
    # The keys a preset's --api-key names (coding-goose: Anthropic's), kept as a user keeps them.
    patch.setenv("SANDBOX_AI_TEST_API_KEY", "sk-ant-not-a-key")
    sai = backend.SandboxAI()
    conf = root / "wg.conf"
    conf.write_text(f"[Interface]\nPrivateKey = {base64.b64encode(os.urandom(32)).decode()}\nAddress = 10.66.0.2/32\n"
                    f"DNS = 10.66.0.1\n\n[Peer]\nPublicKey = {WG_PEER}\nEndpoint = 198.51.100.7:51820\n"
                    "AllowedIPs = 0.0.0.0/0\n")
    conf.chmod(0o600)
    commands = [("vpn", "add", "home", "--wireguard", str(conf)), ("vpn", "add", "ts", "--tailscale"),
                ("vpn", "add", "anon", "--tor", "--socks"),
                ("llm", "add", "gateway", "--kind", "openai-compatible", "--url", "https://192.168.1.22:4000/litellm",
                 "--anthropic", "--model", "qwen3"),
                ("llm", "add", "gpu", "--kind", "vllm", "--url", "http://100.100.1.5:8000", "--vpn", "ts", "--model",
                 "Qwen/Qwen3-Coder")]
    commands += [("llm", "add", name, "--kind", kind, "--url", url, "--model", model) for name, kind, url, model in SERVERS]
    # the keys the presets name (--api-key HOST=NAME): Goose, Letta and OpenHands take Anthropic's, DSH DeepSeek's,
    # Mistral Vibe's presets Mistral's, ZCode's Z.ai's
    commands += [("secrets", "set", name, "--from-env", "SANDBOX_AI_TEST_API_KEY")
                 for name in ("ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY", "MISTRAL_API_KEY", "ZAI_API_KEY")]
    for command in commands:
        status, out, err = sai.call(*command)
        assert status == 0, out + err
    # The toolchains the language presets bring (--toolchain), in the store as `sandbox-ai toolchain add` puts them:
    # stand-ins, from a catalog nobody signed (the launcher's dry run refuses a toolchain that is not there).
    catalog = toolchain_catalog(root / "toolchain-catalog")
    for name in TOOLCHAINS:
        status, out, err = sai.call("toolchain", "add", name, "--catalog", catalog, "--unsigned")
        assert status == 0, out + err
    yield sai, root
    patch.undo()
    for folder, dirs, _ in os.walk(root):  # (unpacked read-only: writable again, to be removed)
        for name in dirs:
            if not os.path.islink(os.path.join(folder, name)):
                os.chmod(os.path.join(folder, name), 0o700)


# The toolchains of sandbox-ai-mcp's catalog, as stand-ins: {name: (commands, the toolchains it requires)}.
TOOLCHAINS = {"zig": (["zig"], []), "cc": (["cc", "c++"], ["zig"]), "rust": (["cargo", "rustc"], ["cc"]),
              "go": (["go"], []), "jdk": (["java", "mvn"], []), "dotnet": (["dotnet"], []), "node": (["node", "npm"], []),
              "python": (["python3", "uv"], []), "pyside6": (["pyside6-uic"], ["python"]),
              "qt": (["qmake", "moc"], ["pyside6"]),
              # (in the published catalog a recipe built on the host from Google's downloads; here an archive too)
              "android-sdk": (["adb", "aapt2"], ["jdk"])}


def toolchain_catalog(folder):
    """A toolchains.json in FOLDER with an archive of empty commands for each of TOOLCHAINS; its path."""
    import hashlib
    import io
    import platform
    import tarfile
    folder.mkdir(parents=True)
    entries = []
    for name, (commands, requires) in TOOLCHAINS.items():
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:xz") as tar:
            for command in commands:
                data = b"#!/bin/sh\n"
                info = tarfile.TarInfo(f"bin/{command}")
                info.size, info.mode = len(data), 0o755
                tar.addfile(info, io.BytesIO(data))
        (folder / f"{name}.tar.xz").write_bytes(buffer.getvalue())
        machine = {"amd64": "x86_64", "arm64": "aarch64"}.get(platform.machine().lower(), platform.machine().lower())
        entries.append({"name": name, "version": "1.0", "arch": machine, "url": str(folder / f"{name}.tar.xz"),
                        "sha256": hashlib.sha256(buffer.getvalue()).hexdigest(), "size": len(buffer.getvalue()),
                        "unpacked": 4096, "title": name, "description": f"a stand-in of {name}", "license": "MIT",
                        "homepage": "https://example.org", "commands": {c: f"bin/{c}" for c in commands}, "env": {},
                        "caches": {}, "hosts": [], "allow": [], "needs": {"glibc": None, "libraries": []},
                        "requires": requires, "sources": []})
    path = folder / "toolchains.json"
    path.write_text(json.dumps({"schema": "sandbox-ai-toolchains", "version": 1, "toolchains": entries}))
    return str(path)


def every_preset():
    sai = backend.SandboxAI()
    return list(PR.PRESETS) + PR.sandbox_ai_presets(sai)[0]


PRESETS = every_preset() if os.environ.get("SANDBOX_AI_HOME") or backend.shutil.which("sandbox-ai") else []


def value_for(preset, placeholder, root, agent):
    """What a user fills in for PLACEHOLDER of PRESET with AGENT ("" leaves an optional one out)."""
    kind, name = B.PLACEHOLDER.fullmatch(placeholder.marker).groups()
    if placeholder.default and kind != "llm":  # sandbox-ai's presets: what the form offers first (a port)
        return placeholder.default
    if kind == "folder":
        folder = root / f"value-{name}"
        folder.mkdir(exist_ok=True)
        return str(folder)
    if kind == "vpn":
        return {"tor": "anon", "tailnet": "ts", "fetch": "ts"}.get(name, "home")
    if kind == "llm":
        server = {"remote": "gpu", "api": "api"}.get(name, "ollama")
        if preset.id in ("sai-local-api",):
            server = "api"
        return "gateway" if agent == "claude" and server not in ANTHROPIC else server
    if kind == "mcp":
        return "" if placeholder.optional else "demo"
    if kind == "gpu":
        return "dri"
    if name == "target":  # pentest-lab: the lab machine's address
        return "192.0.2.44"
    return "" if placeholder.optional else "a task for the test"


def registered_servers(root, board):
    """The MCP servers BOARD names that a user registers (sandbox-ai mcp add, e.g. from the private catalog), not the
    project's own: defined in this configuration as small stand-ins, as `mcp add` would have (the launcher refuses
    a start whose --mcp servers are unknown, dry runs too)."""
    import json as _json
    path = root / "config" / "sandbox-ai" / "mcp.json"
    document = _json.loads(path.read_text()) if path.is_file() else {}
    own = set(B.project_servers(board))
    for node in board.included():
        name = node.props.get("name") if node.kind == "mcp" else None
        if name and name not in own and name not in document and name in FOLDERS:
            # A catalog server with a folder of its own (engram, memory at /data; the file-analysis servers at /work):
            # an image server, as `mcp add NAME --mount TARGET=DIR` writes it, so that a preset's --mcp-mount can give
            # it the start's folder.
            targets = FOLDERS[name] if isinstance(FOLDERS[name], tuple) else (FOLDERS[name],)
            mounts = []
            for target in targets:  # (smali and frida: the APKs at /work and their output at /out)
                folder = root / f"folder-{name}{target.replace('/', '-')}"
                folder.mkdir(exist_ok=True)
                mounts.append({"target": target, "host": str(folder), "mode": "rw"})
            document[name] = {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-{name}@sha256:" + "a" * 64,
                              "network": "none", "mounts": mounts}
        elif name and name not in own and name not in document and name != "demo":
            document[name] = {"command": ["python3", "-I", "-c", "pass"], "options": ["--offline"],
                              "description": "stand-in of a registered server (tests)"}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_json.dumps(document))
    # The images a preset's services name, as `sandbox-ai images pull REFERENCE --as NAME` records them (unchecked).
    images = {name: {"kind": "pulled", "image": f"docker.io/library/{name}@sha256:" + digit * 64,
                     "id": "sha256:" + digit * 64, "user": user}
              for name, digit, user in (("postgres", "1", "999:999"), ("redis", "2", "999:1000"), ("web", "3", "101:101"),
                                        ("showcase-web", "4", "101:101"))}
    # sandbox-ai's own Containerfiles for services a preset starts (the Android emulator, an adb server), built.
    for digit, name in (("5", "android-emulator"), ("6", "adb")):
        images[name] = {"kind": "built", "image": f"localhost/sandbox-ai-image-{name}:latest", "builtin": name,
                        "id": "sha256:" + digit * 64, "user": "0:0", "ports": [], "os": {}}
    (path.parent / "user-images.json").write_text(_json.dumps({"version": 1, "images": images}))


FOLDERS = {"engram": "/data", "memory": "/data",  # catalog servers a preset gives a folder of its own (--mcp-mount)
           "binwalk": "/work", "capa": "/work", "radare2": "/work", "floss": "/work", "yara": "/work",
           "jadx": "/work", "cfr": "/work", "smali": ("/work", "/out"), "frida": ("/work", "/out"),
           "axross": ("/work", "/axross", "/ssh"),
           "gitleaks": "/work", "bandit": "/work", "semgrep": "/work",  # (code-audit gives them the project)
           "sleuthkit": "/work", "exiftool": "/work", "tshark": "/work", "mcpcap": "/work"}


@pytest.mark.parametrize("agent", AGENTS)
@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.id)
def test_every_preset_with_every_agent_passes_a_dry_run(registered, preset, agent):
    sai, root = registered
    project = root / f"project-{preset.id}-{agent}"
    project.mkdir()
    values = {p.marker: value_for(preset, p, root, agent) for p in preset.placeholders}
    board = PR.build(sai, preset, project, agent=agent, values=values)
    assert B.placeholders(board) == []
    used = B.values(board)[0]
    assert used == (preset.agent or (agent if not preset.agents or agent in preset.agents else preset.agents[0]))
    registered_servers(root, board)
    argv = B.check_argv(sai, board)
    for variant in (argv[i + 1] for i, word in enumerate(argv[:-1]) if word == "--image-variant"):
        # a variant the user made once (sandbox-ai images recipe NAME --from AGENT): android-development's
        # android-dev; the dry run checks its recipe, not a built image
        recipe = root / "config" / "sandbox-ai" / "images" / variant
        recipe.mkdir(parents=True, exist_ok=True)
        (recipe / "image.json").write_text(json.dumps({"version": 1, "agent": used, "apt": [], "npm": [], "pip": [],
                                                       "files": []}))
    plan, message = sai.dry_run(used, argv)
    if plan is None and "--gpu dri: no /dev/dri" in message:  # this machine has no GPU: only that may be refused
        without = B.Board.from_state(board.state())
        without.first("devices").props.pop("--gpu")
        plan, message = sai.dry_run(used, B.check_argv(sai, without))
    if plan is None and "--device /dev/kvm: No such file" in message and not os.path.exists("/dev/kvm"):
        # no KVM here (android-development's emulator): only that may be refused, the rest is checked without it
        without = B.Board.from_state(board.state())
        devices = without.first("devices").props
        devices["--device"] = [d for d in devices.get("--device", []) if d != "/dev/kvm"]
        if not devices["--device"]:
            devices.pop("--device")
        plan, message = sai.dry_run(used, B.check_argv(sai, without))
    if plan is None and "its device /dev/kvm: No such file" in message and not os.path.exists("/dev/kvm"):
        # no KVM here (android-development's emulator, a service with /dev/kvm for itself): only that may be refused,
        # the rest is checked without the emulator
        without = B.Board.from_state(board.state())
        for node in [n for n in without.of_kind("service") if n.props.get("name") == "android-emulator"]:
            without.remove(node.id)
        plan, message = sai.dry_run(used, B.check_argv(sai, without))
    assert plan is not None, message
    assert plan["agent"] == used
    llm = next((v for m, v in values.items() if m.startswith("<llm:") and v), None)
    if llm:
        assert plan["llm"]["name"] == llm.split(":", 1)[0]
    tor = values.get("<vpn:tor>")
    if tor:
        assert plan["vpn"]["profile"] == tor and plan["vpn"]["type"] == "tor"


def test_the_tor_and_raw_api_presets_are_in_the_gallery():
    tor, api = PR.BUILTIN["tor"], PR.BUILTIN["local-api"]
    assert tor.category == "privacy" and "--vpn" in tor.options and [p.marker for p in tor.placeholders] == ["<vpn:tor>"]
    assert api.category == "llm" and api.options == ("--llm", "<llm:api>", "--no-provider-defaults")


@pytest.mark.parametrize("server", ["api", "api:qwen2.5-coder:7b"])
def test_claude_with_a_raw_api_is_translated_unless_that_is_off_and_then_says_why(registered, server):
    """A server with Chat Completions only: the connection proxy translates for Claude Code by default (--llm-translate
    auto, since 0.2.78); with --llm-translate never the start says so (a WARNING) and goes on."""
    sai, root = registered
    project = root / f"raw-{server.replace(':', '-')}"
    project.mkdir(exist_ok=True)
    board = PR.build(sai, PR.BUILTIN["local-api"], project, agent="claude", values={"<llm:api>": server})
    argv = B.check_argv(sai, board)
    plan, message = sai.dry_run("claude", argv)
    assert plan is not None, message
    plan, message = sai.dry_run("claude", [*argv, "--llm-translate", "never"])
    assert plan is not None, message  # (said in a WARNING, and the start goes on: the user's rule)


# -- the Model choice beside the agent (launch page and board, without Qt) --

def test_the_model_choice_lists_the_provider_and_every_server_with_its_models(registered):
    sai, _ = registered
    endpoints = sai.llm_endpoints()
    choices = WL.model_choices(endpoints + [{"name": "listed", "kind": "ollama", "models": ["a:7b", "b"]}], "claude",
                               sai)
    assert choices[0][1] == "" and "provider" in choices[0][0]
    values = [value for _, value, _ in choices]
    assert {"api", "gateway", "gpu", "ollama", "listed:a:7b", "listed:b"} <= set(values)
    assert "listed" not in values, "several models and no default: the launcher needs NAME:MODEL"
    hints = {value: hint for _, value, hint in choices}
    assert hints["api"] == "" and hints["gateway"] == "" and hints["ollama"] == "", \
        "a raw API: Claude Code is served by the translation of the connection proxy (--llm-translate auto)"
    assert all(hint == "" for _, _, hint in WL.model_choices(endpoints, "codex", sai))


@pytest.mark.parametrize("agent", AGENTS)
@pytest.mark.parametrize("value,only", [("ollama", True), ("vllm:Qwen/Qwen3-Coder-30B", False), ("gpu", True),
                                        ("api:qwen2.5-coder:7b", True), ("gateway", False)])
def test_a_model_server_chosen_on_the_launch_page_gives_llm_and_no_model(registered, agent, value, only):
    sai, root = registered
    options = sai.options()
    project = root / "launch-page"
    project.mkdir(exist_ok=True)
    values, _ = backend.values_from_argv(options, ["--model", "sonnet", "--workspace", str(project)],
                                         sai.launcher.canonical_options)
    chosen = WL.form_values(values, WL.choice_of(value, only))
    argv = backend.argv_from_values(options, chosen)
    assert "--model" not in argv and argv[argv.index("--llm") + 1] == value
    assert ("--no-provider-defaults" in argv) == only
    assert WL.from_values(chosen) == WL.choice_of(value, only)
    plan, message = sai.dry_run(agent, argv)
    assert plan is not None, message  # (a raw API too: Claude Code's requests are translated, --llm-translate auto)
    assert plan["llm"]["name"] == value.split(":")[0]
    # back to the agent's provider: neither --llm nor --no-provider-defaults
    again = backend.argv_from_values(options, WL.form_values(chosen, None))
    assert "--llm" not in again and "--no-provider-defaults" not in again and WL.from_values(
        WL.form_values(chosen, None)) is None


@pytest.mark.parametrize("agent", AGENTS)
def test_a_model_server_chosen_on_the_board_gives_llm_and_no_model(registered, agent):
    sai, root = registered
    project = root / "board"
    project.mkdir(exist_ok=True)
    board = B.from_argv(sai, agent, ["--model", "some-model"], [], [str(project)])
    WL.apply(board, WL.choice_of("ollama:qwen3-coder:30b", True))
    argv = B.launcher_argv(sai, board)
    assert "--model" not in argv and "--llm" in argv and "--no-provider-defaults" in argv
    plan, message = sai.dry_run(agent, argv)
    assert plan is not None, message
    WL.clear(board)
    assert "--llm" not in B.launcher_argv(sai, board)


@pytest.mark.parametrize("agent", AGENTS)
@pytest.mark.parametrize("server", [entry[0] for entry in SERVERS] + ["gateway"])
@pytest.mark.parametrize("ident", ["local-llm", "mixed-llm", "remote-llm", "local-api"])
def test_the_llm_presets_with_every_kind_of_server_and_model(registered, ident, server, agent):
    """The gallery's LLM presets with a server of each kind (Ollama, LM Studio, llama.cpp, vLLM, a raw
    OpenAI-compatible API, one with the Anthropic API), as NAME and as NAME:MODEL: every agent with any; Claude Code
    with a server without the Anthropic Messages API by the proxy's translation (--llm-translate never: said, and it starts)."""
    sai, root = registered
    preset = PR.BUILTIN[ident]
    marker = next(p.marker for p in preset.placeholders if p.kind == "llm")
    for value in (server, f"{server}:qwen2.5-coder:7b", f"{server}:org/Model-GGUF"):
        project = root / f"llm-{ident}-{agent}-{value.replace(':', '-').replace('/', '-')}"
        project.mkdir()
        values = {marker: value, **({"<vpn:tailnet>": "ts"} if ident == "remote-llm" else {})}
        board = PR.build(sai, preset, project, agent=agent, values=values)
        used = B.values(board)[0]
        argv = B.launcher_argv(sai, board)
        assert argv[argv.index("--llm") + 1] == value and "--model" not in argv
        plan, message = sai.dry_run(used, argv)
        assert plan is not None, message  # (Claude Code with a raw API too: translated by the proxy, auto)
        assert plan["llm"]["name"] == server
        if used == "claude" and server not in ANTHROPIC:
            plan, message = sai.dry_run(used, [*argv, "--llm-translate", "never"])
            assert plan is not None, message  # (a WARNING says it, the start goes on)
