# sandbox-ai-app

A desktop front end (Python, Qt/PySide6) for [sandbox-ai](https://github.com/c0decave/sandbox-ai): every option in a window, with the isolation left to sandbox-ai itself.

[Deutsch](README_DE.md)

![The Board: a sandbox put together as parts you drag and connect](docs/screenshots/board.png)

| | |
|---|---|
| ![Approvals](docs/screenshots/approvals.png) **Approvals**: what the agents ask, answered in one click | ![Connections](docs/screenshots/connections.png) **Connections**: every request with its full record |

## Why

- **Every option.** The form is built from the launcher's own parser: a new sandbox-ai option appears without a new app.
- **Two views of one start.** *Board* (parts you drag and connect, with a security score) or *Expert* (fields and the whole command line); a change in one shows in the other.
- **Nothing the CLI cannot do.** Every action runs the `sandbox-ai` command itself; its checks apply to all of it.
- **Approvals in one click.** Connections, lookups, pushes and URLs the sandboxes ask for: allow once, for this run or always, or deny; notifications in your theme.
- **See what happened.** Connections, Activity (prompts, tool calls, files, network) and Statistics (tokens, hosts, refusals) per run or project.
- **Files in and out.** A two-pane file manager for sandbox folders, this machine and remote systems over SSH, with editor and Markdown view.
- **Presets.** A gallery of ready boards (simple to complex) with placeholders for what only you know; save your own.
- **Everything around it.** Sessions, terminal tabs, images, kits and plugins, MCP and LLM servers, credentials and secrets, teams, other hosts.
- **Operator mode.** A window of its own per sandbox: its agents, files, network, questions and an emergency stop.
- **Easy to learn.** Help and tours for every page, 22 themes, English, German, Polish and Finnish, accessible reading fonts.

## Quickstart

```bash
cd sandbox-ai && ./install.sh --from .      # installs the app too (a release: curl ... install.sh | bash)
sandbox-ai-app                              # start the window
pipx install 'sandbox-ai-app[gui]'          # or from PyPI, with the command line of the same release
sandbox-ai-app --self-test                  # builds the window, loads the launcher, exits 0 on success
sandbox-ai-app --version                    # app version, its folder and the sandbox-ai it loads
sandbox-ai-app --operator NAME[@HOST]       # the window for one sandbox
sandbox-ai-app --debug                      # log every page switch and command (also SANDBOX_AI_APP_DEBUG=1)
```

- Ready-made: the AppImage (Linux) and `sandbox-ai.app` (macOS) from [sandbox-ai's releases](https://github.com/c0decave/sandbox-ai/releases).
- Tests: `SANDBOX_AI_HOME=/path/to/sandbox-ai QT_QPA_PLATFORM=offscreen python -m pytest`
- Licence: MIT (PySide6 is LGPL-3.0 and a separate package; xterm.js is MIT).

## More

| Topic | File |
|---|---|
| Install: every way, one app per user, where it finds sandbox-ai | [docs/INSTALL.md](docs/INSTALL.md) |
| Pages, one row each, and Operator mode | [docs/PAGES.md](docs/PAGES.md) |
| Window: projects, tabs, controls, keys, panels, what is kept | [docs/WINDOW.md](docs/WINDOW.md) |
| Presets: the gallery and your own | [docs/PRESETS.md](docs/PRESETS.md) |
| Themes, fonts, notifications | [docs/THEMES.md](docs/THEMES.md) |
| Terminal tabs and xterm.js | [docs/TERMINALS.md](docs/TERMINALS.md) |
| The log and the bug report | [docs/LOG.md](docs/LOG.md) |
| Tests and CI | [docs/TESTS.md](docs/TESTS.md) |
| Alles auf Deutsch (ausführlich) | [docs/DE.md](docs/DE.md) |
