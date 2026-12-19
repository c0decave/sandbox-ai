# sandbox-ai

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-wortmarke-dunkel.svg">
    <img src="docs/assets/logo-wortmarke-hell.svg" alt="sandbox-ai" width="320">
  </picture>
</p>

[Deutsch](README_DE.md) · [Quickstart tutorial](QUICKSTART.md) · [Full guide](docs/guide/README.md) · [Learning video](docs/video/README.md)

![The sandbox-ai desktop app: a sandbox put together on the Board](docs/screenshots/board.png)

**One control centre for AI agents: on this machine or on every host you manage, sealed off, watched, and asked
before anything leaves.**

> Make no mistake: this tool is massive - we just hid everything for your first steps ;-)
> All of it is in the [full guide](docs/guide/README.md).

## Why sandbox-ai

1. **Fifteen agents, one place.** Claude Code, Codex, OpenCode, Hermes Agent, Qwen Code, Goose, OpenHands, Pi, oh-my-pi, Mistral Vibe, ZCode and more, each with its own login, kits and MCP servers.
2. **Two sandbox layers, verified.** Rootless Podman or Bubblewrap, then Firejail; the run stops unless the isolation is confirmed. No silent fallback.
3. **Nothing leaves unasked.** Default-deny network, per-host allows, and a question on your desktop for anything else.
4. **Secrets never enter the sandbox.** The proxy adds API keys and Git and registry logins on the wire; the agent sees placeholders.
5. **Every push checked.** Each `git push` and publication is scanned for secrets and private data before the server sees it.
6. **You see everything.** Connections with the process behind them, prompts, tool calls and files, live; decoy files catch an agent hunting for credentials.
7. **Board or text.** Drag a setup together with a security score, or write the exact command line; both views stay in step.
8. **Many machines, one window.** Manage other hosts and LXC containers over SSH, from the app or the web interface (password and TOTP).
9. **Teams and long runs.** Detachable sessions, agent teams, local or remote LLMs, Tor and VPN, GPUs and USB devices by rule, ARTEX beside an agent for pentests.
10. **Safe by default, strict on demand.** Security modes from `lax` to `paranoid`, rulesets, run taint and an administrator's policy.

| | | |
|---|---|---|
| ![Sessions](docs/screenshots/sandboxes.png) **Sessions**: everything that runs | ![Approvals](docs/screenshots/approvals.png) **Approvals**: what agents ask, one click | ![Connections](docs/screenshots/connections.png) **Connections**: every request and its process |

Screenshots show staged demo data.

## Quickstart

Linux (rootless Podman, or Bubblewrap with Firejail) or macOS (a rootless `podman machine`).

```bash
curl -fsSL https://github.com/c0decave/sandbox-ai/releases/latest/download/install.sh | bash   # install (or the AppImage / .app)
sandbox-ai doctor                      # what is missing on this host, with the command that fixes it
sandbox-ai build claude                # the agent's image (or codex, opencode, ... or all)
sandbox-ai install --plan             # or everything at once (images, MCP servers, toolchains): sizes first; install.sh --full
sandbox-ai login claude                # once, unless you are logged in to Claude Code on this host
sandbox-ai claude -w ~/src/myproject   # the agent in its sandbox; Ctrl-b d detaches, it keeps working
sandbox-ai-app                         # the desktop app: Board, Sessions, Terminals, Approvals, Help
```

In the app: open the project folder, drag the setup together on the **Board** (or type it in the **Expert** view), press **Start**, answer what the agent asks under **Approvals**. **Help → Tours ▸** walks you through the first start.

## Documentation

| Read | For |
|---|---|
| [Quickstart tutorial](QUICKSTART.md) | fifteen minutes from install to a running agent |
| [Install and images](docs/guide/install.md) | requirements, four ways to install, updates, images |
| [Starting an agent](docs/guide/start.md) | every start option, with examples |
| [Network, VPN and the proxy](docs/guide/network.md) | what an agent may reach |
| [Approvals and rulesets](docs/guide/approvals.md) | how a blocked request becomes a question |
| [MCP servers](docs/guide/mcp.md) | add, sign and connect local MCP servers |
| [Security](docs/guide/security.md) | modes, isolation, secrets, canary files |
| [Desktop app and web interface](docs/guide/interfaces.md) | the graphical ways to work |
| [Option reference](docs/guide/reference.md) | every launcher option by topic |
| [Troubleshooting](docs/guide/troubleshooting.md) | when something fails, and the known limits |
| [All guide pages](docs/guide/README.md) | hosts, LLM servers, logs, hardware and the rest |

Use something else if you need protection against kernel exploits (use a VM) or run on Windows.

MIT licence. [Releases](https://github.com/c0decave/sandbox-ai/releases) · [Integrations](INTEGRATIONS.md)
