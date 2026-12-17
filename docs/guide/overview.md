# Overview

[Deutsch](de/overview.md) · [Guide index](README.md) · [README](../../README.md)

What sandbox-ai is, who it is for, and a look at the app.

**Contents of this page**

- [A look at the app](#a-look-at-the-app)
  - [First steps in the app](#first-steps-in-the-app)
  - [Why](#why)
  - [Get it](#get-it)

## A look at the app

| | |
|---|---|
| ![The Board page](../../docs/screenshots/board.png) **Board** (its default view): a sandbox as parts you drag and connect, with a security score | ![The Board page's Expert view](../../docs/screenshots/launch.png) **Board, Expert view**: the same start as fields and its command line, to edit or paste |
| ![Sessions](../../docs/screenshots/sandboxes.png) **Sessions**: everything that runs, however it was started | ![Approvals](../../docs/screenshots/approvals.png) **Approvals**: what the agents ask, answered in one click |
| ![Connections](../../docs/screenshots/connections.png) **Connections**: every request with the process behind it | ![Activity](../../docs/screenshots/activity.png) **Activity**: prompts, tool calls, files and network per run |
| ![Terminals](../../docs/screenshots/terminals.png) **Terminals**: attach to any running session in a tab | ![Kits and plugins](../../docs/screenshots/kits.png) **Kits & plugins**: skills, plugins and hooks for every agent |
| ![Hosts](../../docs/screenshots/hosts.png) **Hosts**: other machines over SSH, in the same window | ![Help](../../docs/screenshots/help.png) **Help**: every page and concept explained, in English, German, Polish and Finnish, with tours |
| ![Notifications in the theme](../../docs/screenshots/notifications.png) **Notifications** in your theme: warnings and errors in its colours | ![The web interface](../../docs/screenshots/web.png) **Web interface**: the same from a browser, with password and TOTP |

Screenshots show staged demo data (a project in a temporary folder and a run with two open questions).

### First steps in the app

In the app: open the project folder; on the **Board** drag the setup together, or switch to its **Expert** view
(F6) and set the agent and options as fields or type the command line - both views show one start. Press **Start**,
and answer what the agent asks under **Approvals**. **Help → Tours ▸** walks you through
your first start, your own preset, approvals and the rest; F1 starts the tour of the page you are on.

Linux launchers that run each of the fifteen agents (**Claude Code**, **Codex**, **OpenCode** and the others above)
inside two sandbox layers, with a default-deny network:

```text
Host user → rootless Podman pod or Bubblewrap → Firejail → agent
```

`sandbox-ai AGENT` (each of the fifteen agents) runs the host launcher `sandbox/agent_sandbox.py`; only
`sandbox/runtime.py` (with its parts, `runtime_NN_topic.py`, and two small helpers) is mounted into the sandbox, read-only, as its bootstrap.
Before the agent starts, a guard verifies that
Firejail created additional mount and PID namespaces, dropped all five
capability sets and enabled NoNewPrivs and Seccomp; any failed check aborts.
Outbound traffic is limited by nftables to the agent's own provider unless you
widen it.

### Why

An agent with shell access runs whatever it decides is a good idea, with your
user's rights: it can read `~/.ssh`, push to any remote, or send your code to
any host. sandbox-ai gives it only the project directory and the network
destinations you name, and makes this checkable rather than promised:

- **Verified confinement.** The run aborts if the guard cannot confirm the
  namespaces, capabilities, NoNewPrivs and Seccomp; no silent fallback.
- **Default-deny egress** with per-host allows, and a connection proxy that
  logs every request and checks every `git push` over HTTP(S) for secrets and
  private data before the server sees it.
- **Ask instead of fail.** A connection the options do not allow becomes a
  question on your desktop (`sandbox-ai approvals`), naming the sandbox that
  asks; you allow it once, for the run or for the project.
- **Your agent as it is.** Each of the fifteen agents with its own
  login, plugins and MCP servers, in a terminal, a tmux session you can detach
  from, or the [desktop app](interfaces.md#desktop-app).

Use something else if you need protection against kernel exploits (use a VM),
run on Windows, or cannot use rootless Podman or Bubblewrap. On macOS the
sandboxes run in a rootless `podman machine`, so far with
[limits](troubleshooting.md#limits-and-remaining-work).

### Get it

```bash
git clone https://github.com/c0decave/sandbox-ai && cd sandbox-ai
./install.sh --from .      # commands in ~/.local/bin; update later: git pull && ./install.sh --from .
sandbox-ai doctor          # what is missing on this host, with the command that fixes it
sandbox-ai build claude    # the agent image (or: codex, opencode, all)
sandbox-ai login claude    # unless you are logged in to Claude Code on this host
cd ~/src/myproject && sandbox-ai claude
```

The [quickstart](../../QUICKSTART.md) walks through this in fifteen minutes; the [learning video](../../docs/video/README.md) shows the whole platform in fourteen chapters (English and German).

No clone needed: [sandbox-ai.pyz, the AppImage or the macOS app](install.md#four-ways-to-install), ready to start.
