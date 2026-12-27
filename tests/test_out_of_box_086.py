"""The "every MCP server" test start out of the box (0.2.86, user report 2026-12-21: "das hat bisher noch NIE
funktioniert"): OpenCode 2 on a Melious model (--llm, GLM 5.3) with every catalog MCP server and a long first task,
through the launcher's real entry point (launch: a dry run and a whole start, the backend a recorder)."""
import json
import os
import re
from pathlib import Path

import pytest

import test_feature_matrix as fm

s = fm.s
# A long task of several lines, as the mcp-all preset's.
TASK = ("This sandbox has every MCP server of the catalogs, to test each of them. Go through them one by one:\n"
        "list the servers and their tools, then call one harmless tool of each server (read-only: a \"lookup\").\n\n"
        "Write what you find to /work/mcp-check.md as a table - one row per server, the failures first. ") * 8
# The catalogs' servers (sandbox-ai-mcp, axross-mcp-hub) as the mcp-all preset names them, the hub's three under
# names of their own: 58 servers.
CATALOG = ("hub-binwalk hub-capa hub-radare2 dnstwist exiftool ffuf floss gitleaks john mcpcap nuclei sleuthkit sqlmap "
           "tshark yara binwalk capa radare2 chrome-devtools code-search context7 duckduckgo engram exec files "
           "filesystem gowitness memory openosint osint-mcp playwright sequential-thinking tasks web-fetch whatweb "
           "arxiv axross calculator cfr codec duckdb frida ghidra github jadx lsp-go lsp-python maigret markitdown "
           "onion-search osv shodan smali terraform time wikipedia youtube-transcript yt-dlp").split()
WRITABLE = ("exec", "files", "filesystem", "tasks")


@pytest.fixture
def om2(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("GOOSE_FAKE_BOT", "sk-mel-not-a-key")
    return fm.make_matrix("opencode2", "podman", tmp_path, monkeypatch, capsys)


def catalog_servers(m):
    """Every server as `sandbox-ai mcp add` keeps a catalog image: a /work of its own (read-only), no network."""
    path = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "mcp.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    servers = {}
    for name in CATALOG:
        folder = m.tmp / "exchange" / name
        folder.mkdir(parents=True)
        servers[name] = {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-{name}@sha256:" + "a" * 64, "network": "none",
                         "mounts": [{"target": "/work", "host": str(folder), "mode": "rw" if name in WRITABLE else "ro"}]}
    path.write_text(json.dumps(servers))


def melious(m):
    """--llm melious: Melious added as `sandbox-ai llm add melious --provider melious --model GLM-5.3` keeps it."""
    llm = s.load_llm_module()
    assert llm.main(["add", "melious", "--provider", "melious", "--model", "GLM-5.3"], out=lambda line: None) == 0
    llm.load_secret_store_module().FileStore().set("MELIOUS_API_KEY", os.environ["GOOSE_FAKE_BOT"])
    return llm


def options():
    argv = ["--llm", "melious", "--no-provider-defaults"]
    for name in CATALOG:
        argv += ["--mcp", name]
    argv += ["--mcp-mount", "*:/work=workspace"]
    for name in WRITABLE:
        argv += ["--mcp-mount", f"{name}:/work=workspace:rw"]
    return [*argv, "--prompt", TASK]


def test_opencode2_on_melious_with_every_mcp_server_and_a_long_task(om2):
    catalog_servers(om2)
    melious(om2)
    plan = om2.plan(*options())
    assert plan["llm"]["config"] == "/etc/opencode2/sandbox-ai-llm.json" and plan["llm"]["api"] == "openai-chat"
    assert sorted(entry["name"] for entry in plan["mcp"]) == sorted(CATALOG)
    run = om2.run(*options())
    # The task: OpenCode 2.2.5's root command's --prompt (its one positional argument is the project directory).
    assert run.config["command"] == ["opencode2", "--prompt", TASK]
    # The model and provider in the form OpenCode 2 reads: provider/model in its configuration layer, the provider
    # in its (v1-shaped) file - Melious' OpenAI-compatible /v1, the key a placeholder (the proxy sets it).
    content = json.loads(run.env["OPENCODE_CONFIG_CONTENT"])
    assert content["model"] == "llm-melious/GLM-5.3"
    config = json.loads(run.managed["opencode2"]["sandbox-ai-llm.json"])
    provider = config["provider"]["llm-melious"]
    assert config["model"] == "llm-melious/GLM-5.3" and provider["npm"] == "@ai-sdk/openai-compatible"
    assert provider["options"]["baseURL"].startswith("https://api.melious.ai/v1") and "GLM-5.3" in provider["models"]
    assert os.environ["GOOSE_FAKE_BOT"] not in json.dumps(run.config) + json.dumps(run.managed)
    # Every server in its configuration, as a direct tool (no code mode) through the bridge.
    servers = content["mcp"]["servers"]
    assert sorted(servers) == sorted(CATALOG)
    assert all(server["command"] == ["python3", *s.mcp_bridge_args(name)] for name, server in servers.items())
    # Sizes: one variable is at most MAX_ARG_STRLEN (128 KiB) on Linux, the whole environment and argv together at
    # most ARG_MAX; the start keeps well below both.
    assert max(len(f"{k}={v}") for k, v in run.env.items()) < 64 * 1024
    assert sum(len(f"{k}={v}") + 1 for k, v in run.env.items()) + sum(len(w) + 1 for w in run.command) < 512 * 1024
    # Each server's tool calls get their own timeout; no server is dropped for their number.
    assert all(server["timeout"]["execution"] > 0 for server in servers.values())


# --- the first task in each agent's own form (OpenCode 2 read a bare one as its project directory) -----------------

# Where each agent's CLI reads its first task (its pinned release's own CLI): never a positional argument that the CLI
# reads as a path (OpenCode and OpenCode 2: [directory]/[project]).
FORMS = {"claude": [TASK], "codex": [TASK], "opencode": ["--prompt", TASK], "opencode2": ["--prompt", TASK],
         "hermes": ["chat", "--query=" + TASK], "qwen": ["--prompt-interactive=" + TASK],
         "goose": ["run", "--interactive", "--text=" + TASK], "openhands": ["task", "--text=" + TASK],
         "letta": ["-p", "--", TASK], "pi": ["--", TASK], "omp": ["--", TASK], "vibe": ["--", TASK],
         "zcode": ["--prompt=" + TASK], "dsh": ["headless", TASK]}


def contains(words, part):
    return any(words[i:i + len(part)] == part for i in range(len(words) - len(part) + 1))


@pytest.mark.parametrize("agent", sorted(s.NOTE_PLACES))
def test_a_long_task_reaches_each_agent_the_way_its_cli_takes_it(agent, tmp_path, monkeypatch):
    for name, sub in (("HOME", "home"), ("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data")):
        (tmp_path / sub).mkdir()
        monkeypatch.setenv(name, str(tmp_path / sub))
    a = s.parse_args([agent, "--backend", "podman", "--no-intro", "--prompt", TASK])
    s.apply_prompt_library(a)
    a.run_id = f"{agent}-r1"
    command = [str(word) for word in s.agent_command(a, a.agent)]
    if agent == "nanobot":
        assert contains(command, ["agent"]) and any(w.startswith("--message=") and w.endswith("\n\n" + TASK)
                                                     for w in command)
    elif agent == "dsh":  # (DSH's own --patch between its subcommand and the task)
        assert command[1] == "headless" and command[-1] == TASK
    else:
        assert contains(command, FORMS[agent]), (agent, [w[:30] for w in command])
    assert command.count(TASK) <= 1


# --- a folder of its own below ~/.local: no warning (user 2026-12-21: "was soll einem diese Meldung sagen???") -------

@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    monkeypatch.setattr(s.Path, "home", classmethod(lambda cls: home))
    monkeypatch.setenv("PATH", f"{home}/.local/bin:/usr/bin")
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(name, raising=False)
    return home


def test_a_servers_data_folder_below_local_share_gives_no_warning(home):
    """The memory server's own folder of the mcp-all preset (--mcp-mount memory:/data=...): it sees that folder
    alone - not ~/.local/bin, autostart entries or keys."""
    said = []
    for folder in (home / ".local/share/sandbox-ai-mcp-all/brain", home / ".local/state/some-tool/cache",
                   home / ".local/share/sandbox-ai-mcp/exchange/memory"):
        assert s.check_private_location(folder, "MCP server memory: mount /data", said.append) is None, folder
    assert said == []


@pytest.mark.parametrize("where, risk", [
    (".local", "runs as you"), (".local/bin", "runs on this host"), (".config", "runs as you"),
    (".local/share", "runs as you"), (".local/share/applications/x", "runs as you"),
    (".local/lib/python3.12", "runs as you"), (".config/autostart", "runs as you"), (".ssh", "keys"), ("", "keys")])
def test_a_sensitive_place_or_one_that_holds_it_still_warns_in_one_sentence(home, where, risk):
    said = []
    if where:
        s.check_private_location(home / where, "--mount", said.append)
    else:  # HOME, a parent of ~/.ssh (and of sandbox-ai's own folders: said first)
        s.check_private_location(home, "--mount", said.append)
    assert said, where
    text = said[0]
    assert risk in text or "sandbox-ai itself" in text, text  # (one that holds sandbox-ai's own folders: said so)
    assert "(settings, keys), and where it may write" not in text, "one sentence that names the risk"
    assert "sandbox-ai itself" in text or len(text.replace(str(home), "~")) < 200, text


# --- a first task that starts with "-" (review 2026-12-21): never the agent's CLI options -------------------------

@pytest.mark.parametrize("agent", sorted(s.NOTE_PLACES))
def test_a_task_that_starts_with_a_dash_is_never_read_as_options(agent, tmp_path, monkeypatch):
    """"-v is wrong in the README: fix it" through the launcher's real --prompt: Claude Code's and Codex's argument
    (commander, clap) and OpenCode's --prompt value (yargs) read a word that starts with "-" as options; every agent
    gets it as text - after "--", as an option's own value (--x=...), or with a space first."""
    for name, sub in (("HOME", "home"), ("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data")):
        (tmp_path / sub).mkdir()
        monkeypatch.setenv(name, str(tmp_path / sub))
    task = "-v is wrong in the README: fix it"
    a = s.parse_args([agent, "--backend", "podman", "--no-intro", f"--prompt={task}"])
    s.apply_prompt_library(a)
    a.run_id = f"{agent}-r1"
    command = [str(word) for word in s.agent_command(a, a.agent)]
    (word,) = [w for w in command if "fix it" in w]
    index = command.index(word)
    assert not word.startswith("-") or command[index - 1] == "--" or re.match(r"--[a-z-]+=", word), (agent, word)
    assert word.endswith(task)


@pytest.mark.parametrize("where", [".local/share/direnv/allow", ".local/share/uv/tools", ".local/share/pipx/venvs",
                                   ".local/share/mise/installs", ".local/share/pnpm", ".local/share/fnm",
                                   ".local/share/gem", ".local/share/JetBrains"])
def test_a_data_folder_of_what_runs_as_you_still_warns(home, where):
    """Review 2026-12-21: below ~/.local/share also live the tools you run (uv's and pipx's tool environments, mise's
    and fnm's runtimes, gems, IDE plugins) and direnv's allow list: what the agent writes there runs as you."""
    said = []
    s.check_private_location(home / where, "--mount", said.append)
    assert said and "runs as you" in said[0], (where, said)
