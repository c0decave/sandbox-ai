# Presets: the gallery and your own

Part of the [sandbox-ai-app README](../README.md). A preset is a ready board; `New from preset…` opens the gallery.

*New from preset…* on the Board (and the wizard's *Start from* page) offers ready boards, simple and complex, in a
gallery: a card per preset with a picture of its graph in the current theme, its description, difficulty, the
security score it gets, how many values are left to fill in and where it comes from; a search box; Enter or a
double-click creates it, laid out so it reads left to right without *Arrange*. It lists every host's presets together
(each once; *Host* narrows it to one host's) and opens almost as large as the main window, centred on it. A preset
that only another host has starts on the board's host from its definition: its ruleset is read from its host
(`presets show --json` there), secrets are only named and come from the board's host, and what that host cannot do (an
option its older sandbox-ai does not know) is refused with why.

| Category | Presets |
|---|---|
| Simple | Locked down (offline); Development (provider, PyPI, npm and GitHub through the proxy, token proxy); Read-only review |
| Development | Web app with a database on this host (`--allow-host-port 5432`, tmux); Systems programming (kernel.org, GitHub, GitLab, more memory and CPUs) |
| Research | Web research (DuckDuckGo search and page fetching as MCP servers defined in the project, each fetch asked for by a ruleset); Browser automation (`--gui`, a browser MCP server, Playwright noted); Binary analysis, offline (samples read-only, catalog servers such as `hub:binwalk`) |
| Local & remote LLM | Local model only (`--llm`, `--no-provider-defaults`); Remote vLLM behind Tailscale (`--llm` and its `--vpn`); Cloud and local models (OpenCode); Local OpenAI-compatible API (raw: only its address, no cloud) |
| Privacy & VPN | Everything through a WireGuard VPN (checks stop the start, `--dns` through the tunnel); Everything through Tor (`.onion` names, the agent's API connections too); MCP servers behind different VPNs (search through one profile, fetching through another); Tailnet-only internal services; Own subnet and read-only web (`--subnet`, `--subnet6`, a ruleset that refuses every write) |
| Teams & policy | Strict rules for GitHub (no gists, no issue writes, other writes asked; token proxy); Long-running session (tmux, limits, `--log-dir`, `--log-debug`); GPU workstation (`--gpu`, limits, Hugging Face, an image variant) |

What only you know is a placeholder - `<vpn:search>`, `<llm:local>`, `<mcp:browser>`, `<folder:samples>`, `<gpu:kind>`
- asked for in a short form that offers what sandbox-ai knows: the VPN profiles of `sandbox-ai vpn list --json`, the
LLM servers of `sandbox-ai llm list --json` (an LLM server registered with a VPN fills in its VPN profile too) and the
MCP servers of the MCP servers page. *Fill in later* keeps them: each is a problem on the board (the part outlined in
red), and Apply and Start refuse until it is filled in; an optional part left empty is left out. The tests fill every
preset with VPN profiles and LLM servers registered by sandbox-ai's own commands in a private configuration and have
the launcher check each in a dry run.

sandbox-ai's own presets (`sandbox-ai presets list`) follow in sections of sandbox-ai's categories, in its order
(*sandbox-ai: Development*, *Research & web*, *Local LLMs*, *Security analysis*, *Forensics & reverse engineering*,
*Hardware & devices*, *Network*, *Privacy & anonymity*, *Writing & docs*, *Learning, games & demos*, *Testing
sandbox-ai*), each with its description under the heading; in German with sandbox-ai's German titles and
descriptions. A preset that gives an MCP server a folder of its own (`coding-memory`'s brain, `research-memory`'s case)
asks for it as a folder, and preparing the start adds that server with it (`sandbox-ai mcp add engram --mount
/data=FOLDER:rw`). A folder a catalog server requires (binwalk's `/work`) that the start does not give it is not asked
for where the host's sandbox-ai has the folder defaults (0.1.214): `mcp add` there gives it its default - `/work` the
start's workspace, any other a folder of its own. Asked only on a host whose sandbox-ai has none yet, or for a folder
the start names without one (cleared, `--mcp-mount NAME:/work=`, or a preset's folder not filled in).
A preset that proposes a session bridge (`observer`, `pair-reviewer`, `docs-from-code`: its `"bridge"`) gets a
Bridge part on its board with the preset's grant; its other session is chosen on the part (the running sessions are
offered there, never asked in the form), a folder of that session's workspace it reads is a placeholder like the
others, and the Board's own flow makes the bridge once the start runs, after the launcher's dry run and your yes.

*Save as preset…* (on the Board, in its context menu, in the File menu and in the gallery) keeps the board as your own
preset in `~/.config/sandbox-ai/app/presets.json` (0600), listed under *My presets*: a name, a description of several
lines, a category (sandbox-ai's), notes, and by default its folders and the values filled in - the services, MCP
servers with their limits and folders, LLM parameters, the ruleset, the agent's arguments and the layout. Each folder
(the workspaces, the mounts' sources, an MCP server's folder) becomes a placeholder offered with its path of now at
the next use, and a note names what belongs to this computer (paths, devices, names registered here); unticked, the
workspaces are left out and every folder is asked for anew. A board made from a preset of yours replaces it (after
asking) unless unticked; *Rename…* changes a preset's name, description, category and notes. *Export…* and
*Import…* pass presets on as JSON files; a workspace in one is only ever a placeholder, never a path wired in. A preset never holds a secret: an imported file is checked
like untrusted data (the launcher's own parser for the options, sandbox-ai's own checks for MCP definitions and
rulesets, size and types) and refused when anything looks like a token or key, or when it would copy a login in
(`--copy-auth`, `--auth-file`, `--import-codex-auth`, `--git-credentials`).
