# Starting an agent

[Deutsch](de/start.md) · [Guide index](README.md) · [README](../../README.md)

Every way to start an agent and every start option, with examples.

**Contents of this page**

- [Starting an agent](#starting-an-agent)
  - [What a start lacks: offered, not only refused](#what-a-start-lacks-offered-not-only-refused)
  - [Cloud models and their effort (sandbox-ai models)](#cloud-models-and-their-effort-sandbox-ai-models)
  - [Hermes Agent](#hermes-agent)
  - [Qwen Code](#qwen-code)
  - [DeepSeek Harness](#deepseek-harness)
  - [Goose](#goose)
  - [OpenHands](#openhands)
  - [nanobot](#nanobot)
  - [Letta Code](#letta-code)
  - [OpenCode 2](#opencode-2)
  - [Pi](#pi)
  - [oh-my-pi](#oh-my-pi)
  - [Mistral Vibe](#mistral-vibe)
  - [ZCode](#zcode)
  - [Cairn: a board for several agents (experimental)](#cairn-a-board-for-several-agents-experimental)
  - [ARTEX: an AI pentest platform beside the agent](#artex-an-ai-pentest-platform-beside-the-agent)
  - [Presets](#presets)

**At a glance**

- **One command:** `sandbox-ai claude -w DIR` starts an agent on a project; every agent has its own section below (login, defaults, switches).
- **Arguments after `--`** go to the agent unchanged; `--dry-run` prints the whole plan and creates nothing.
- **A start that lacks something** (an image, an MCP server, a toolchain) lists everything and asks once; `--fix` does it without asking ([What a start lacks](#what-a-start-lacks-offered-not-only-refused)).
- **Also offered there:** a project file that is not trusted (shown, then trusted - or the start without it, `--no-config`), kit hooks that are not approved (optional: `--fix-only kit-hooks:KIT`), an MCP server that runs with another definition (its stop, a choice), Podman's own failures (migrate, linger, the doctor).
- **Before anything starts:** a host tool that is missing (Podman; also for `--browser`, `--service`, `--artex`, `--cairn`, the SSH proxy) is part of the same question and of `--fix-plan` (`tool:podman`; root's line only after a typed y); a locked secret store a `--secret-env` needs asks its primary password right there (`secrets:unlock` in the plan).
- **Models:** cloud models and their effort with `sandbox-ai models` ([Cloud models](#cloud-models-and-their-effort-sandbox-ai-models)); a local or remote server with `--llm NAME[:MODEL]` ([LLM servers](llm.md#llm-servers-local-and-remote)).
- **Ready-made starts:** [Presets](#presets); how much the agent may do: `--mode` ([Security](security.md#security-modes)); names, detaching and resuming: [Sessions](sessions.md#every-start-names-detach-keep-resume).

## Starting an agent

```bash
./sandbox-ai claude --workspace "$HOME/src/demo"
./sandbox-ai codex --workspace "$HOME/src/demo" \
  -- exec --skip-git-repo-check 'Create hello.txt containing Hello.'
./sandbox-ai opencode --workspace "$HOME/src/demo" --dry-run   # show the plan only
./sandbox-ai codex --workspace "$HOME/src/demo" --offline --probe   # verify isolation
```

- Arguments after `--` go to the agent unchanged.
- `--dry-run` prints the full plan (workspaces, network, auth copies, GUI, session). It reads no credentials, resolves no names and creates nothing.

**Claude** defaults to `claude-opus-5-5` with effort `high`:

- The launcher writes both into the sandbox HOME's `~/.claude/settings.json` where not already set; a `--state-dir` keeps your choice. Override per run: `-- --model sonnet --effort medium`.
- From the host's `~/.claude.json` only the account part is copied (`oauthAccount`, `userID`, onboarding state, theme). MCP server definitions (often with API keys) and the host's project list stay on the host.
- Tokens Claude refreshes in the sandbox go back to their source during the run (same account only, checked with Anthropic). A newer login in the source reaches the running sandbox the same way (see **Claude login** below).
- At the next start the source's login always replaces the sandbox's.

**Codex** gets `--sandbox danger-full-access` by default:

- Explicit `--sandbox`, `-s` and `--dangerously-bypass-approvals-and-sandbox` are kept.

### What a start lacks: offered, not only refused

A start that lacks something sandbox-ai can provide lists **everything** it lacks, with what it would do for each, and asks once:

```text
agent-sandbox: this start needs what is not there yet:
  1. the image of claude (localhost/claude-sandbox:latest) is not built on this host
     -> build it: sandbox-ai build claude (~5 min)
  2. the toolchain go is not in the store
     -> add it from the signed catalog: sandbox-ai toolchain add go (a download)
  3. the MCP server jadx is not added on this host
     -> build it here from its reviewed source (the catalog's repository at the catalog's commit) and add it,
        UNSIGNED; SECURITY: nobody signed the image that is built here ...: sandbox-ai mcp add jadx --build --yes
agent-sandbox: Do these 3 now and go on? [Y]es, all / [c]hoose / [n]o:
```

- **Enter** does them all, one after the other with their own output (`fix 2/3: ...`); the start goes on.
- **`c`** asks about each one; what the start needs and you decline is said again with its command, and the start waits for it.
- **`n`** refuses the start, now with the commands.
- With `sandbox-ai defaults set fix_questions each` every fix is asked on its own (app: Settings > Polling; web interface: Defaults).

What is offered:

| Kind | What happens |
|---|---|
| **Built** | The agent's image and sandbox-ai's other images; an image variant with a recipe (made, then built). |
| **Added** | An MCP server (from its signed catalog; built here from its reviewed source where the catalog has no signed image, or taken from an unsigned catalog: both named `UNSIGNED`) and a toolchain (signed catalog). |
| **Made, empty** | An identity and a kit. |
| **Optional** | The start goes on without them, so "all" and `--fix` leave them; `c` or `--fix-only` choose them: the agent's login, the plugins of the start's kits, a Git login whose secret is no access token. |
| **`--service` image** | One of sandbox-ai's own Containerfiles (built; named UNCHECKED, its FROM is a third party's), or one Podman no longer has (pulled again by its digest). |
| **A secret not kept** | `--secret-env`, `--api-key`, a service's, a VPN profile's, an LLM server's key: asked on the terminal, never shown. |
| **A publish login** | For `--publish KIND`: token kept as `KIND_TOKEN`, login added; named SECURITY: the agent can publish as you. |
| **A gone MCP image** | Pulled again by its digest (the very image of a signed catalog). One added unsigned or named by a project file is said UNSIGNED; in `high` and `paranoid` only shown with its command. |
| **A `--mount` folder not there** | Made empty, 0700, with its parents: `sandbox-ai folder create -- DIR`. |
| **A `--state-dir` not private** | Made yours alone: `chmod 700 -- DIR` (the agent's HOME is 0700). |

Details of the offers:

- **What sandbox-ai cannot do for you** is listed with its command: a host package (`sudo apt install -y catatonit`, sshfs; on a terminal asked about, then run - **sudo asks for the password itself**; never by `--fix` alone), a device's udev rule, an LLM server's kind and address, your own `--service` image. An LLM server that does not answer is named with `sandbox-ai llm check NAME`; the start goes on.
- **A workspace below a folder only root can write** (`/srv/project` with `/srv` root's): `sudo install -d -o YOU -g YOUR-GROUP DIR`, asked on a terminal, run in a terminal by the app and the web.
- **A missing `--mount` folder:**
  - A source that reads like a file (`~/.npmrc`, `data.json`) is shown, not made; whether it is a file or a folder is yours to say.
  - Made without a question: sandbox-ai's own `~/sandbox-ai/PRESET/NAME`, a preset's default folder (`android-debugging`: `~/sandbox-ai/android-debugging/apks` and `.../out`; the preset's value says `"create": true`). The start makes it, empty (0700), and says so; a dry run and `--fix-plan` make nothing. Never through a link that leads out of `~/sandbox-ai`.
- **A way only you choose** is asked on its own, default No: a Tor profile for a VPN profile that is not there (`sandbox-ai vpn add NAME --tor`; your own VPN's command beside it); for Bubblewrap without the agent's executable, the same start with `--backend podman`. "all" and `--fix` never take it; `--fix-only vpn:NAME` does.
- **A choice between ways to start** is offered where a start names what its own options do not give it: `--cairn-workers claude` in a session without claude, an `--AGENT-enable` without that agent.
  - And where its own options do not go together: an option that widens the security mode (`--mode paranoid --gui`: the start in `high`, or without `--gui`), one of the other backend (`--backend bwrap --allow-host-port 3000`: with Podman, or without it), one that needs the proxy beside `--no-proxy` (with the proxy, or without it), `--gui-wayland` without Wayland (`--gui`). An option of the project file or a preset is left out there (named, not done for you).
  - "all" and `--fix` never choose; `--fix-only option:with-claude` names one. Without a terminal the refusal ends with each way as a whole command line (`Start it one of these ways instead:`).

Rules:

- **Without a terminal** (script, CI, background job) nothing is asked: the start is refused, and the refusal ends with the complete block of fixing commands, one per line, to copy.
  - `--fix` runs them first, without asking, then starts.
  - `--fix-only ID` runs exactly the ones named (`image:...`, `mcp:jadx`; repeat or separate with commas) and refuses the rest.
- **The security mode is never widened by an offer.** In `high` and `paranoid` a fix that would add something unsigned or open network is not offered and not run by `--fix`; the message names the laxer mode (`--mode medium`). Building a local image and adding an entry of a signed catalog stay offered.
- **A fix that fails** stops the start with the last lines of its output and the command that retries it. No fix is tried twice in one start.
- **`--fix-plan`** prints the plan as JSON and makes nothing: `{"fixes": [{"id", "kind", "missing", "title", "commands", "duration", "unsigned", "security", "needed", "verdict": "offered"|"manual"|"refused", "why"}], "questions", "mode"}`. The app's dialog and the web interface's start form ask about it.
- `--fix`, `--fix-only` and `--fix-plan` are for the command line: not allowed in a project configuration, not kept by a session for its later runs.

**In the app:**

- Where the launcher refused the Board's start, Start reads the whole plan from the start's host and asks about everything at once (a `--mount` folder, a service's image, an MCP server).
- The web interface offers "Update HOST now" in every refusal that says a host is too old.

The whole list (what can be missing, what was said before, what is offered, where) is in [docs/HELPFUL_FIXES.md](../../docs/HELPFUL_FIXES.md).

### Cloud models and their effort (sandbox-ai models)

Every agent starts with a provider model (`--model`) and an effort level (`--effort`). One table, `sandbox/cloud_models.json`, shipped with sandbox-ai, says which models each agent knows (grouped by provider), which effort levels each takes (in the agent's own words), its default and its context size:

```bash
sandbox-ai models                    # every agent's models, grouped by provider
sandbox-ai models --agent claude     # Claude Code's: aliases (fable, opus, ...) and full ids
sandbox-ai models --agent hermes --json   # the same as JSON (the app and the web interface read this)
```

- It lists what each agent can use with its own login or an API key:

| Agent | Models |
|---|---|
| Claude Code | aliases and ids |
| Codex | GPT-5.x and GPT-6 |
| OpenCode, OpenCode 2 | `provider/model` (Anthropic, OpenAI, Google, OpenCode Zen, xAI, DeepSeek, Mistral, Z.AI, Moonshot AI, Alibaba, OpenRouter) |
| Hermes | the Nous Portal's |
| Qwen Code | Qwen OAuth's and DashScope's |
| Pi, oh-my-pi | `provider/id` |
| Mistral Vibe | its model aliases (`mistral-large-4-0`, `mistral-medium-3.5`; yours under `[[models]]`) |
| ZCode | none: the model is the provider file's (`GLM-5.3`, `GLM-5.3-Flash`, `GLM-5.1`, `GLM-5-Turbo`, `GLM-4.7` with `--api-key api.z.ai=...`; with `--llm` the server's) |
| Goose, nanobot, Letta Code | their own |
| OpenHands | LiteLLM's `provider/model` |
| DSH | DeepSeek's two |

- A model's levels are a list (`[]`: it takes none) or `null`: not known per model, the agent's own levels apply (Qwen Code and Pi clamp a level to the model's; Goose maps its levels itself).

The launcher, the app's Board and wizard and the web interface's start form use this one table:

- `--effort` must be one of the agent's levels.
  - For a listed model, a level the table says it does not take is warned of, not refused (the table may lag behind the agent): `sandbox-ai claude --model claude-opus-4-6 --effort xhigh` says `warning: --effort for claude-opus-4-6 in Claude Code is one of low, medium, high, max: 'xhigh'` and starts. The Board shows the same words.
- Codex takes `none`, `minimal` ... `xhigh`, `max` and `ultra` (GPT-6 reaches `max` and `ultra`).
- OpenCode, OpenCode 2, DSH and Letta Code set the effort per model in their own configuration: `--effort` is refused for them, their models are listed all the same.

The models of a server of yours are chosen with `--llm NAME:MODEL` instead (`sandbox-ai llm models`).

### Which model source each agent starts with

One rule for every agent (a test walks the table through the launcher): **the start gives the agent what it reads at its first prompt, nothing is to be set up inside it afterwards.** The order the start follows: `--llm` (a server of yours; no provider of the cloud is reached, no login copied) over `--api-key` (a provider's key that stays out of the sandbox) over the agent's own login (copied or kept by sandbox-ai).

| Agent | Login | `--llm NAME[:MODEL]` | `--api-key HOST=NAME` (providers) |
|---|---|---|---|
| Claude Code | yes (your Claude login; with `ANTHROPIC_API_KEY` its setup and the key question are answered) | environment | Anthropic: the variable |
| Codex | yes (ChatGPT or key) | `--profile` file | OpenAI: the variable |
| OpenCode, OpenCode 2 | OpenCode: yes; OpenCode 2: none | provider file | the providers' variables (OpenCode picks the model) |
| Hermes, DSH, Qwen Code | yes | managed configuration | Hermes: the variables; DSH: DeepSeek; Qwen Code: DashScope, OpenAI, OpenRouter written into its settings with the model |
| Pi | yes (`sandbox-ai login pi`) | `--model sandbox-ai/MODEL` | the variables (Pi picks the model) |
| oh-my-pi | none | `~/.omp/agent/models.yml` and every model role | the variables (oh-my-pi picks the model; `--model provider/id` names it) |
| Goose, OpenHands, nanobot | none | variables, settings | the provider and **a model** written into their configuration (`--model` names another) |
| Letta Code | none | `--model llama-cpp/MODEL` | Anthropic, OpenAI: `--model` handle (its table's first, else yours) |
| Mistral Vibe, ZCode | none | variables, provider file | Mistral's key, Z.ai's key (their own provider) |

- A key and no `--model` for Goose, OpenHands, nanobot, Letta Code and Qwen Code: the start takes the first model its table lists for that provider (Claude Code's own default where the table has it), says so and `--model` names another.
- An agent with no login of its own and no source in the start says so (`note: oh-my-pi has no login ... gets no model from this start`): give `--llm` or `--api-key`, or sign in inside it (kept only with `--state-dir`). OpenCode 2 is the exception: its free OpenCode Zen models need no account.
- Not possible with the agent itself: a Claude or Codex subscription for any agent but Claude Code and Codex (sandbox-ai takes no subscription token into another agent; oh-my-pi and Pi have their own `/login`); another provider's key for Claude Code, Codex, DSH, Vibe, ZCode (use `--llm`, which translates the API where it must).
- `--with` and `--helper` follow the same table; Codex, Letta Code and Pi as `--with` in a run with `--llm` are refused with the way out (`--helper`), never started without a model.
- The app (Board) offers the same sources: Model beside the agent (an LLM server: `--llm`), the API key lines of the agent part (`--api-key`), a preset. A model with an LLM server, a login from a session for an agent that takes none, or a copied login for one with no login of its own is an error on the Board at once.

### Hermes Agent

**Hermes Agent** (Nous Research, MIT) is the fourth agent, `sandbox-ai hermes`. Its image first:

```bash
sandbox-ai build hermes        # Hermes v0.23.6 as reviewed: its tag checked against its commit,
                               # its Python dependencies hash-pinned (sandbox/Containerfile.hermes.lock)
sandbox-ai login hermes        # its Nous Portal login (device code), kept for every Hermes sandbox
sandbox-ai hermes -w ~/src/app
sandbox-ai hermes --llm openrouter --no-provider-defaults
sandbox-ai hermes --api-key api.anthropic.com=ANTHROPIC_API_KEY
```

**Pinned** in Hermes' managed scope `/etc/hermes/config.yaml` (read-only; `hermes config set` refuses those keys):

- The terminal runs locally, in the sandbox. Docker, SSH, Modal, Daytona and Vercel would run commands outside it and cannot be turned on (no SDKs, no Docker socket, hosts closed).
- **Telemetry is always off, with no switch:**
  - Hermes' metrics and OTLP exports are pinned off; its opt-out variables are set (`CUA_DRIVER_RS_TELEMETRY_ENABLED=0`, `OTEL_SDK_DISABLED=true`, `DO_NOT_TRACK=1`).
  - `telemetry.nousresearch.com`, `*.posthog.com`, `*.sentry.io` are never opened and refused by the proxy in every Hermes run; a start that would open them is refused.
- No update, plugin or model-catalog checks, no anonymous Nous account (free tier), no keyless web search, no installs at run time, no borrowed Claude Code or Codex logins; MCP sampling off.
- Hermes cannot update itself (read-only install); a newer Hermes is reviewed, then built (`sandbox-ai build hermes`).

`--hermes-enable FEATURE[,FEATURE...]` (`-he`) turns a part on again for a start, a preset or a project file and opens only that part's hosts; the dry run's `"hermes"` lists what is on and what stays off:

| Feature | What it turns on | Hosts it opens |
|---|---|---|
| `gateway:telegram`, `gateway:discord`, `gateway:slack` (`gateway:all`) | control Hermes from there; the bot token is the secret `hermes_telegram`, `hermes_discord`, `hermes_slack` (+ `hermes_slack_app`), given as its variable; who may talk to it: Hermes' pairing | the platform's API hosts |
| `kanban` | the Kanban dispatcher in Hermes' gateway (workers are local `hermes` processes) | none |
| `skills-hub` | `hermes skills search/install` | GitHub, skills.sh, ClawHub |
| `web-search` | web search without a key of yours (Exa's, Parallel's and Keenable's free endpoints) | mcp.exa.ai, search.parallel.ai, api.keenable.ai |
| `tool-gateway` | the Nous Tool Gateway and connectors (paid Nous Portal) | the portal and `*-gateway.nousresearch.com` (not Modal's) |
| `free-tier` | the anonymous Nous account | the portal, welcome-api.nousresearch.com |
| `model-catalog` | Hermes' model lists (its catalog, models.dev) | hermes-agent.nousresearch.com, models.dev |
| `updates` | update and plugin update checks | github.com, api.github.com |
| `lazy-installs` | packages on demand from PyPI and npm | pypi.org, files.pythonhosted.org, registry.npmjs.org |

**Model:**

- The Nous Portal (`portal.nousresearch.com`, `inference-api.nousresearch.com`; open by default as Hermes' provider), an API key that stays out of the sandbox (`--api-key HOST=NAME`), or `--llm NAME` (see [OpenRouter](llm.md#openrouter-mistral-and-melious)).
- With `--llm`, Hermes gets the server, the context window and the loop guard's layers in its managed configuration.
  - Hermes needs a window of at least 64,000 tokens; a start that would tell it less is refused with the fix: load the model with more, e.g. `--llm-param num_ctx=65536`.
- `--model` and `--effort` (`none` to `max`, Hermes' `--reasoning`) work as for the others; `-D` sets `HERMES_YOLO_MODE=1`.

**Also:**

- `--with` works both ways (Hermes beside another agent or the reverse: the team image with its layer, `sandbox-ai build team --with hermes`), as do `--helper` and teams.
- Presets: `hermes-claude` (Hermes orchestrates, Claude Code is its helper), `hermes-local-llm`, `hermes-kanban` (watch the board with `hermes kanban watch` in the tmux window `shell`).
- The review of every default: [docs/HERMES_REVIEW.md](../../docs/HERMES_REVIEW.md).

### Qwen Code

**Qwen Code** (QwenLM/qwen-code, Apache-2.0, a fork of Gemini CLI) is `sandbox-ai qwen`. It is made for local models: LM Studio, Ollama, vLLM, llama.cpp with `--llm`.

```bash
sandbox-ai build qwen          # Qwen Code 0.29.5 as reviewed: npm's package and its optional native
                               # packages hash-locked (sandbox/Containerfile.qwen.lock), npm ci --ignore-scripts
sandbox-ai llm add lmstudio --kind lmstudio --url http://127.0.0.1:1234 --model qwen/qwen3-coder-30b
sandbox-ai qwen --llm lmstudio --no-provider-defaults
sandbox-ai qwen --preset qwen-local-llm --preset-value llm=ollama
sandbox-ai login qwen          # Qwen OAuth in its /auth dialog (device code), kept for every Qwen Code sandbox
sandbox-ai qwen --api-key dashscope.aliyuncs.com=DASHSCOPE_API_KEY
```

**Pinned** in its read-only system settings `/etc/qwen-code/settings.json` (laid over the user's and the workspace's):

- Its own sandbox (Docker, Podman, Seatbelt) is off, as it would run Qwen Code outside this one; `--sandbox`/`-s` in its arguments is refused.
- No IDE connection, no update check, no models.dev download.
- **Telemetry is always off, with no switch:**
  - `*.rum.aliyuncs.com` and `play.googleapis.com` are never opened and refused by the proxy.

`--qwen-enable FEATURE[,FEATURE...]` (`-qe`, the form of `--hermes-enable`) turns a part on again with only its own hosts:

| Feature | What it turns on | Hosts it opens |
|---|---|---|
| `updates` | the update check and its notice (the install stays read-only) | registry.npmjs.org |
| `model-catalog` | the daily models.dev refresh | models.dev |
| `extensions` | `qwen extensions install` from GitHub, Git and npm | GitHub's hosts, registry.npmjs.org |

**With `--llm`:**

- Qwen Code gets OpenAI-compatible auth with the server's `/v1` URL, the model and its context window in its system settings; the key is a placeholder.
- A slow model at your own server is waited for an hour without a byte (`stream_idle_timeout`: *Slow first answers* under LLM servers).
- A session is limited to 120 turns (`model.maxSessionTurns`; the loop guard's steps where you set them).

**Also:**

- `--model`, `--effort` (`none` to `max`, `model.reasoningEffort`) and `-D` (YOLO: `--yolo` and `tools.approvalMode`, folder trust off) work.
- `--with` and `--helper` work both ways (`sandbox-ai build team --with qwen`).
- The review: [docs/QWEN_CODE_REVIEW.md](../../docs/QWEN_CODE_REVIEW.md).

### DeepSeek Harness

**DeepSeek Harness** (`dsh`, deepseek-ai/deepseek-harness, MIT, DeepSeek's own agent harness, a developer preview) is `sandbox-ai dsh`.

**The chat:** its release ships no terminal chat (profiles: `web`, `headless`, `acp`, `sdk`, `sdk-minimal`), so **sandbox-ai brings one**, a line-based chat in the agent's terminal window (`/etc/dsh/chat.py`, read-only).

- Each message runs DSH's `headless` profile once (`--json`, message on standard input); later messages continue the conversation with DSH's `--session-id`. Model, `--mcp` servers, `-D`, `--llm` with its loop guard and the telemetry pins hold as for every DSH run.
- **Approvals cannot be answered in the chat:** DSH's headless mode has no one to ask, so an action it would ask about (outside its `workspace-write` confinement) is refused and shown as a failed tool result. With `-D` it asks nothing; the web UI asks you.
- A conversation of an earlier start (the chat prints its id at the end): `sandbox-ai dsh -- chat --session-id ID`.

**The web UI** is on the sandbox's own loopback (`127.0.0.1:3080`; 3081 and on when the host's port 3080 is relayed in, by `--allow-host-port 3080` or a git login there). No browser outside the sandbox reaches it (no port is published on the host); the sandbox's own browser does:

- `sandbox-ai dsh --browser` (app: the Board's Browser part): **both**, the chat in the terminal and the web UI, which opens by itself in the session browser (the app's Browser tab, already signed in; a conversation of its own).
- `sandbox-ai dsh --browser -- web`: the web UI alone, its log in the window.
- One task, then the window ends: `sandbox-ai dsh -- headless "TASK"`.

```bash
sandbox-ai build dsh           # DSH 0.3.0-rc.1 as reviewed: 738 npm packages hash-locked
                               # (sandbox/Containerfile.dsh.lock), npm ci --ignore-scripts
sandbox-ai dsh --api-key api.deepseek.com=DEEPSEEK_API_KEY             # the chat in the terminal
sandbox-ai dsh --browser --api-key api.deepseek.com=DEEPSEEK_API_KEY   # the chat and the web UI
sandbox-ai dsh --llm ollama --no-provider-defaults -- headless "run the tests"
```

**Configuration and security:**

- DSH reaches nothing by default but its model (`api.deepseek.com`, `platform.deepseek.com`), so there is no `--dsh-enable`.
- **Telemetry is always off, with no switch:**
  - `dsh-otel-collector.deepseeksvc.com` is never opened and refused by the proxy.
- `--llm` gives it a route of its own as the default model; `--mcp` servers become patch rows; `--model` sets its default model; `-D` sets `DSH_PERMISSION_MODE=danger-full-access` (no approvals; else its own Landlock confinement runs inside the sandbox).
- Rules for its own tools hold through sandbox-ai's Cordis plugin, which the patch inserts (so also for a `dsh` typed in the sandbox); kit hooks do not run for DSH.
- Memory: `~/.dsh/AGENTS.md`; kits' skills in `~/.agents/skills`. The review: [docs/DSH_REVIEW.md](../../docs/DSH_REVIEW.md).

### Goose

**Goose** (aaif-goose/goose, formerly block/goose, Apache-2.0, a Rust CLI of the Agentic AI Foundation) is `sandbox-ai goose`. It brings recipes, a scheduler, subagents and MCP extensions. It has no model service of its own: give it a key or a model server.

```bash
sandbox-ai build goose         # Goose 1.62.0 as reviewed: the release's binary, checked against its
                               # SHA-256 (sandbox/Containerfile.goose.lock); never a script piped into a shell
sandbox-ai secrets set ANTHROPIC_API_KEY
sandbox-ai goose --api-key api.anthropic.com=ANTHROPIC_API_KEY
sandbox-ai goose --preset goose-local-llm --preset-value llm=ollama
sandbox-ai goose --llm openrouter --no-provider-defaults -- run --text "fix the tests"
```

- Mode `smart_approve` (asks before changing something; `-D` gives it upstream's `auto`), no keyring.

**Telemetry is always off, with no switch:**

- Its PostHog usage data (opt-in upstream, but asked at first start with "Yes" preselected) and its OpenTelemetry export are off by `GOOSE_TELEMETRY_OFF=1`, `GOOSE_TELEMETRY_ENABLED=false`, `OTEL_SDK_DISABLED=true` and the `OTEL_*_EXPORTER=none` variables, which win over a user's own file (measured).
- `*.posthog.com` is never opened and refused by the proxy in every Goose run.

`--goose-enable FEATURE[,FEATURE...]` (`-gx`, the form of `--hermes-enable`) turns a part on again with only its own hosts:

| Feature | What it turns on | Hosts it opens |
|---|---|---|
| `scheduler` | `goose serve` with its scheduler in the background on 127.0.0.1:3284 (a key of its own per start): the recipes of `goose schedule add` run while the sandbox runs | none |
| `gateway:telegram` | the Telegram gateway in the background, its bot token from the secret `goose_telegram` (`goose gateway pair telegram` decides who may talk to it) | api.telegram.org |
| `local-inference` | `goose local-models search\|download` (Goose's own llama.cpp, the sandbox's processors only) | huggingface.co and its download hosts |
| `model-catalog` | the models.dev download at every start | models.dev |
| `updates` | `goose update` fetches and checks the newest release (the read-only install cannot be replaced: a new review, then `sandbox-ai build goose`) | GitHub's release and attestation hosts |

- `goose update`, `goose local-models`, `goose gateway` in Goose's arguments are refused without their feature; `goose serve` off the loopback or without its key always.
- **With `--llm`:** Goose gets its OpenAI provider with the server's `/v1` URL, the model and its context window as variables, the key a placeholder. The loop guard's turn limit becomes `GOOSE_MAX_TURNS`; its instructions reach the model every turn (`GOOSE_MOIM_MESSAGE_FILE`, read-only in `/etc/goose`).
- `--model` and `--effort` (`off` to `max`) are `GOOSE_MODEL` and `GOOSE_THINKING_EFFORT`.
- `--with` and `--helper` work both ways (`goose run --quiet --text=...` runs one task).
- The review: [docs/GOOSE_REVIEW.md](../../docs/GOOSE_REVIEW.md).

### OpenHands

**OpenHands** (OpenHands/OpenHands and OpenHands/software-agent-sdk, MIT) is `sandbox-ai openhands`: the **Agent Canvas**, a web UI for OpenHands' coding agent, with the agent server behind it, in the sandbox.

- Its interactive surface is the web UI on the sandbox's loopback (`http://127.0.0.1:8000/`), seen in the sandbox's own browser (`--browser`, the app's Browser button; Podman), like DSH's.
- It has no model service of its own: give it a key or a model server.

```bash
sandbox-ai build openhands     # Agent Canvas 1.54.0 with Agent Server 1.69.0 as reviewed: npm and
                               # Python both hash-locked (Containerfile.openhands.lock,
                               # Containerfile.openhands-python.lock); nothing fetched at start
sandbox-ai secrets set ANTHROPIC_API_KEY
sandbox-ai openhands --browser --api-key api.anthropic.com=ANTHROPIC_API_KEY --model claude-opus-5-5
sandbox-ai openhands --browser --preset openhands-local-llm --preset-value llm=ollama
sandbox-ai openhands --llm openrouter --no-provider-defaults -- task "fix the tests"   # no UI
```

**How it runs:**

- The agent runs **locally** in the sandbox: its Docker runtime is refused; there is no editor server and no browser tool in the image.
- Settings live in `~/.openhands`, written through its API. The start's settings (`/etc/openhands/settings.json`, read-only) are applied once the agent server answers:
  - confirmation mode with the LLM security analyzer (asks before risky actions; `-D` turns it off);
  - the model of `--llm`, `--api-key` with `--model`, or `--model` alone (`--effort`: `none` to `xhigh`);
  - the `--mcp` servers.

**Telemetry is always off, with no switch:**

- Off: the Canvas page's PostHog analytics (through OpenHands' proxy `z.openhands.dev`, with an install event upstream sends before any consent), the agent server's and automation backend's PostHog exporters, browser-use's telemetry and Laminar/OpenTelemetry tracing. Set by `AGENT_CANVAS_DISABLE_TELEMETRY=1`, `DO_NOT_TRACK=1`, `OH_TELEMETRY_EXPORTER=none`, `ANONYMIZED_TELEMETRY=false` and the tracing variables.
- `z.openhands.dev`, `*.posthog.com` and `api.lmnr.ai` are never opened and refused by the proxy (measured: nothing, also after a consent granted).

`--openhands-enable FEATURE[,FEATURE...]` (`-ox`, the form of `--goose-enable`) turns a part on again with only its own hosts:

| Feature | What it turns on | Hosts it opens |
|---|---|---|
| `automations` | the Canvas' automation backend on the sandbox's loopback: scheduled and on-demand automations run while the sandbox runs | none |
| `model-catalog` | LiteLLM's model catalog (context windows, prices), downloaded when the agent server starts | raw.githubusercontent.com |

- The Canvas' `--public`, an address off the loopback and another automation source are refused.
- One task without the UI: `sandbox-ai openhands -- task "TEXT"` (`--resume` goes on in the last one; also the `--helper openhands` form).
- `--with` and `--helper` work both ways (`openhands task --text=...` runs one task).
- **Rules for its own tools cannot be enforced:** its agent server takes hooks only with each conversation; such a start is refused, also with OpenHands `--with`.
- The review: [docs/OPENHANDS_REVIEW.md](../../docs/OPENHANDS_REVIEW.md).

### nanobot

**nanobot** (HKUDS/nanobot, MIT, a Python agent with a terminal client and a WebUI) is `sandbox-ai nanobot`. A light personal agent with memory ("Dream" consolidation), goals, subagents, MCP and chat channels. It has no model service of its own: give it a key or a model server.

```bash
sandbox-ai build nanobot       # nanobot 0.5.0 as reviewed: its PyPI wheel and every dependency hash-pinned
                               # (sandbox/Containerfile.nanobot.lock, files at least 14 days old)
sandbox-ai secrets set ANTHROPIC_API_KEY
sandbox-ai nanobot --api-key api.anthropic.com=ANTHROPIC_API_KEY
sandbox-ai nanobot --preset nanobot-local-llm --preset-value llm=ollama
sandbox-ai nanobot --browser --llm ollama -- webui --yes  # its WebUI on 127.0.0.1:8765: open the link
                                                          # it prints in the sandbox's own browser
```

**Pinned:** nanobot reads and writes one file, `~/.nanobot/config.json`. sandbox-ai writes each start's settings to `/etc/nanobot/sandbox-ai.json` (read-only); the image's `nanobot` command lays them over that file before nanobot starts (your other keys stay):

- nanobot's own command sandbox (bubblewrap) off (it runs inside sandbox-ai's).
- The `--mcp` servers; the provider of a single `--api-key` (`api.anthropic.com=ANTHROPIC_API_KEY` starts it with Anthropic, key a placeholder).

**Telemetry:** nanobot sends none; still it is **always off, with no switch**: Langfuse tracing off (`LANGFUSE_SECRET_KEY` empty, package not installed), `OTEL_SDK_DISABLED=true`, and `*.langfuse.com`, `*.posthog.com`, `*.sentry.io` never opened and refused by the proxy in every nanobot run. Its update check is refused quietly.

`--nanobot-enable FEATURE[,FEATURE...]` (`-nb`, the form of `--hermes-enable`) turns a part on again with only its own hosts:

| Feature | What it turns on | Hosts it opens |
|---|---|---|
| `scheduler` | the heartbeat (every 30 minutes) and Dream (every 2 hours) turns in its gateway while the sandbox runs, and `nanobot gateway` | none |
| `gateway:telegram` | the Telegram channel, its bot token from the secret `nanobot_telegram` (nanobot's pairing decides who may talk to it) | api.telegram.org |
| `web-search` | `web_search` without a key of yours: DuckDuckGo | duckduckgo.com, html. and lite.duckduckgo.com |
| `web-reader` | `web_fetch` through Jina Reader | r.jina.ai, s.jina.ai |
| `updates` | its update check (the read-only install cannot be replaced: a new review, then `sandbox-ai build nanobot`) | pypi.org, raw.githubusercontent.com |

- `nanobot update` and `nanobot gateway` in nanobot's arguments are refused without their feature; a server off the loopback (`serve --host`) and another configuration file (`--config`, `--home`) always.
- **With `--llm`:** nanobot gets its custom provider with the server's `/v1` URL, the model and its context window, key a placeholder. The loop guard's step limit becomes `agents.defaults.maxToolIterations`.
- `--with` and `--helper` work both ways (`nanobot agent --message=...` runs one task).
- **Rules for its own tools cannot be enforced:** nanobot has hooks only for programs using its SDK; such a start is refused, also with nanobot `--with`.
- The review: [docs/NANOBOT_REVIEW.md](../../docs/NANOBOT_REVIEW.md).

### Letta Code

**Letta Code** (letta-ai/letta-code, Apache-2.0, a TypeScript CLI from the makers of MemGPT) is `sandbox-ai letta`. Its agents keep a long-term memory they rewrite themselves (memory blocks in a git-tracked folder), learn skills, dream between turns and call each other.

- In a sandbox it runs on its **local backend only**: agents, memory and conversations live in `~/.letta/lc-local-backend` of the start's HOME (kept with the start, `sandbox-ai resume NAME`).
- Never in Letta Cloud (its upstream default); Letta Cloud is an explicit opt-in.

```bash
sandbox-ai build letta         # Letta Code 0.34.93 as reviewed: npm's package with every dependency
                               # hash-locked (sandbox/Containerfile.letta.lock), no install script
sandbox-ai secrets set ANTHROPIC_API_KEY
sandbox-ai letta --api-key api.anthropic.com=ANTHROPIC_API_KEY --model anthropic/claude-sonnet-4-5
sandbox-ai letta --preset letta-local-llm --preset-value llm=ollama
sandbox-ai letta --llm openrouter --no-provider-defaults -- -p -- "fix the tests"
```

**Pinned** as variables of its process (it keeps settings in the user's files only):

- Local backend (`LETTA_LOCAL_BACKEND_EXPERIMENTAL=1`).
- **Telemetry is always off, with no switch:** upstream it is on, also with the local backend (to `api.letta.com/v1/metadata/telemetry`, measured); here off by `LETTA_CODE_TELEM=0` and `DO_NOT_TRACK=1`. The proxy refuses its telemetry and feedback paths on api.letta.com in every run (also with Letta Cloud opened) and Scarf's install analytics (`*.scarf.sh`; its install script never runs).

`--letta-enable FEATURE[,FEATURE...]` (`-lx`, the form of `--hermes-enable`) turns a part on again with only its own hosts:

| Feature | What it turns on | Hosts it opens |
|---|---|---|
| `cloud` | Letta Cloud as its backend: `/login` (kept in the sandbox's HOME), `--backend cloud`, remote computers (`letta server`, `--computer`, `letta teleport`) | api.letta.com, app.letta.com |
| `updates` | its update check at every start (the read-only install cannot be replaced: a new review, then `sandbox-ai build letta`) | registry.npmjs.org |
| `skills-install` | `letta install`, `letta skills install` from GitHub, ClawHub and npm | GitHub's hosts, clawhub.ai, registry.npmjs.org |

- Those subcommands and options are refused in Letta Code's arguments without their feature; its channels (`letta server --channels`; they install runtimes from npm at start) and an App Server off the loopback always.
- **MCP servers:** Letta Code keeps them per agent. sandbox-ai's start script (`/etc/letta/sandbox-ai-start.py`, read-only) lays the `--mcp` servers into its agents' settings before it starts, and creates the first agent on a first start, so they are there from its first turn.
- `--model` is Letta Code's own (a handle such as `anthropic/claude-sonnet-4-5`), `-D` its `--yolo`; no `--effort`.
- `--with` and `--helper` work both ways (`letta -p -- TASK` runs one task). Beside another agent, the start script lays the run's `--mcp` servers and rule hooks in when the sandbox starts; the sandbox does not start when it cannot.
- The review: [docs/LETTA_REVIEW.md](../../docs/LETTA_REVIEW.md).

### OpenCode 2

**OpenCode 2** (anomalyco/opencode, MIT; npm `@opencode/cli`) is `sandbox-ai opencode2`: the next major line of OpenCode, a new package beside OpenCode 1 (`opencode-ai`, still maintained) with a new plugin and server API and a background server of its own.

- **`sandbox-ai opencode` stays OpenCode 1**, unchanged. OpenCode 2 is an agent of its own with its own image, HOMEs and switches, because:
- Why, and every host measured: [docs/OPENCODE2_REVIEW.md](../../docs/OPENCODE2_REVIEW.md).

```bash
sandbox-ai build opencode2     # OpenCode 2.5.1 as reviewed: the platform package's tarball from npm's
                               # registry, checked against its sha512 (sandbox/Containerfile.opencode2.lock)
sandbox-ai opencode2           # OpenCode Zen on opencode.ai, as for OpenCode 1
sandbox-ai opencode2 --api-key api.anthropic.com=ANTHROPIC_API_KEY --model anthropic/claude-sonnet-4-5
sandbox-ai opencode2 --preset opencode2-local-llm --preset-value llm=ollama
sandbox-ai opencode2 -D -- run "fix the tests"
```

**Pinned:** OpenCode 2 reads `OPENCODE_CONFIG_CONTENT` last, above every file of its own and the project's. sandbox-ai puts there what must hold for a start:

- No update check (`"update": "disable"`).
- The `--mcp` servers, as its direct tools (`codemode: false`), not behind its Code Mode.
- `-D` (an allow-all rule).
- **Telemetry is always off, with no switch:** OpenCode 2 sends none (measured); Bun's crash reporter and OpenTelemetry are pinned off (`DO_NOT_TRACK=1`, `BUN_ENABLE_CRASH_REPORTING=0`, `OTEL_SDK_DISABLED=true`, exporters `none`) and the proxy refuses `bun.report` in every run. Measured: OpenCode 2 reaches nothing but its model.

`--opencode2-enable FEATURE[,FEATURE...]` (`-oe`, the form of `--hermes-enable`) turns a part on again with only its own hosts:

| Feature | What it turns on | Hosts it opens |
|---|---|---|
| `models-catalog` | the model catalog at every start (models.dev data) | models.opencode.ai |
| `updates` | its update check and notice (the read-only install cannot be replaced: a new review, then `sandbox-ai build opencode2`; `opencode upgrade` is refused) | opencode.ai (its `/update` path is refused without it) |
| `plugins` | plugins from npm: the configuration's `plugins`, `opencode plugin add\|update\|check` | registry.npmjs.org |
| `web-search` | its web search tool's providers (a provider's key with `--api-key`) | mcp.exa.ai, mcp.firecrawl.dev, search.parallel.ai, api.tavily.com, agent.tinyfish.ai |

- **Refused in its arguments:** `opencode upgrade`, `update` and `uninstall` (always); plugin installs without `plugins`; `opencode pair --remote` (always: it exposes the server to the internet through OpenTunnel, whose host is never opened); `opencode serve` off the loopback.
- **With `--llm`:** OpenCode 1's provider file, read-only (`/etc/opencode2/sandbox-ai-llm.json`, the v1 shape it reads), with the loop guard's steps, compaction and instructions.
- `--with` and `--helper` work both ways (`opencode2 run -- TASK` runs one task). In the team image it is `opencode2` only; `opencode` stays OpenCode 1, and the two never share a sandbox (same folders).
- Not yet: `--effort`. Rules for its own tools and kit hooks hold through sandbox-ai's V2 plugin.

### Pi

**Pi** (earendil-works/pi, MIT; Mario Zechner's coding agent, formerly `badlogic/pi-mono`, npm `@earendil-works/pi-coding-agent`) is `sandbox-ai pi`. A small terminal agent: four tools (`read`, `bash`, `edit`, `write`), sessions kept as trees, compaction, skills, prompt templates, extensions and MCP. It asks before nothing (its design): the sandbox is the boundary, and `-D` changes nothing for it.

```bash
sandbox-ai build pi            # Pi 1.8.0 as reviewed: npm's package with every dependency
                               # hash-locked (sandbox/Containerfile.pi.lock), no install script
sandbox-ai secrets set ANTHROPIC_API_KEY
sandbox-ai pi --api-key api.anthropic.com=ANTHROPIC_API_KEY --model anthropic/claude-sonnet-4-5 --effort high
sandbox-ai pi --preset pi-local-llm --preset-value llm=ollama
sandbox-ai login pi            # or Pi's own /login (a subscription or a key), kept for every Pi sandbox
```

**Pinned** as variables of its process (it keeps settings in the user's files only):

- No automatic network activity (`PI_OFFLINE=1`: no model catalog refresh, version check, package update check, install of missing packages or download of `fd`/`ripgrep`); no version check (`PI_SKIP_VERSION_CHECK=1`).
- **Telemetry is always off, with no switch:** its install report (`pi.dev/api/report-install` at a HOME's first start and after every update) and provider attribution are off by `PI_TELEMETRY=0`. The proxy refuses the report and `/bug`'s uploads to `radius.pi.dev` in every Pi run, also where a feature opens pi.dev.

`--pi-enable FEATURE[,FEATURE...]` (`-px`, the form of `--hermes-enable`) turns a part on again with only its own hosts:

| Feature | What it turns on | Hosts it opens |
|---|---|---|
| `model-catalog` | its model catalogs (at start and in `/model`, `pi update --models`) | pi.dev |
| `updates` | its version check, a notice only (`pi update` of Pi itself stays refused: a read-only install, a new review, then `sandbox-ai build pi`) | pi.dev |
| `packages` | `pi install`, `pi update --extensions`, `-e npm:`/`git:` sources: Pi packages from npm and GitHub, run in the sandbox | registry.npmjs.org, github.com, codeload.github.com |
| `share` | `/share` as a secret GitHub gist through `gh` (without it the proxy refuses creating gists in Pi's runs) | api.github.com |

- Those subcommands and options are refused in Pi's arguments without their feature.
- **What changes per start** is code Pi loads read-only: sandbox-ai's extension (`/etc/pi/sandbox-ai.js`, loaded with `-e` by the image's `pi` command).
  - With `--llm` it adds a provider `sandbox-ai` (OpenAI chat completions at the server's `/v1` URL, key a placeholder, the model's real context window), started with `--model sandbox-ai/MODEL`.
- `--model` is Pi's own (`provider/model`), `--effort` its `--thinking`.
- Login is Pi's `auth.json` (OpenCode's form): `sandbox-ai login pi` keeps it once for every Pi sandbox.
- Rules for its own tools and kit hooks hold through sandbox-ai's extension.
- `--with` and `--helper` work both ways (`pi -p -- TASK` runs one task).
- The review: [docs/PI_REVIEW.md](../../docs/PI_REVIEW.md).

### oh-my-pi

**oh-my-pi** (`can1357/oh-my-pi`, MIT; a fork of Pi, npm `@oh-my-pi/pi-coding-agent`, the command `omp`) is `sandbox-ai omp`. A large terminal agent on Bun: sessions, subagents in worktrees, an in-process shell with ported coreutils, LSP and debugger tools, a browser tool, web search, skills, plugins and MCP. Its default approval mode is yolo: the sandbox is the boundary, and `-D` changes nothing for it.

```bash
sandbox-ai build omp           # oh-my-pi 19.4.7 and the Bun it runs on, as reviewed: npm's packages
                               # hash-locked (sandbox/Containerfile.omp.lock), no install script
sandbox-ai secrets set ANTHROPIC_API_KEY
sandbox-ai omp --api-key api.anthropic.com=ANTHROPIC_API_KEY --model anthropic/claude-sonnet-4-5 --effort high
sandbox-ai omp --preset omp-local-llm --preset-value llm=ollama
```

**Pinned** by a read-only settings layer (`/etc/omp/sandbox-ai.yml`, an overlay no project or user file can undo) and variables of its process:

- No automatic update or catalog activity: no version check, plugin update check, model catalog or model-list download at start, no title from a local model, no managed eval environment.
- **Telemetry is always off, with no switch:** its tool-issue reports (`qa.omp.sh`), Spotlight (`cloud.stencil.so`), OpenTelemetry export and Bun's crash reporter are off by `PI_AUTO_QA=0`, `PI_SPOTLIGHT_EXPERIMENT=0`, `BUN_ENABLE_CRASH_REPORTING=0`, the layer and `OTEL_SDK_DISABLED`, and the proxy refuses their hosts in every omp run. The image's `omp` refuses another `--config` overlay, the guard `PI_AUTO_QA=1` and the report push's variables.

`--omp-enable FEATURE[,FEATURE...]` (`-oh`, the form of `--pi-enable`) turns a part on again with only its own hosts:

| Feature | What it turns on | Hosts it opens |
|---|---|---|
| `model-catalog` | its model catalog and the public model lists of providers that need no key | catalog.stencil.so and six provider hosts |
| `updates` | its version check, a notice only (`omp update` stays refused: a read-only install, a new review, then `sandbox-ai build omp`) | registry.npmjs.org |
| `packages` | `omp plugin`, `omp install`, `omp skill`, marketplaces, the eval tool's managed environment | registry.npmjs.org, github.com, codeload.github.com, api.github.com, raw.githubusercontent.com, skills.omp.sh |
| `web-search` | web search and URL reading by third parties without a key | the search pages' and services' hosts |
| `collab` | `/collab` live sessions, `/share`, `omp stream`, `omp clip` | my.omp.sh, live.omp.sh |

- Those subcommands are refused in omp's arguments without their feature.
- **What changes per start** is read-only: sandbox-ai's plugin (`/etc/omp/plugin`: the `--mcp` servers, loaded with `--plugin-dir`) and extension (`/etc/omp/sandbox-ai.js`, loaded with `-e`: the loop guard, the rules for its own tools, the kits' hooks), both added by the image's `omp` command.
  - With `--llm` sandbox-ai writes its `~/.omp/agent/models.yml` (a provider `sandbox-ai`: OpenAI chat completions at the server's `/v1` URL, key a placeholder, the model's real context window; your own models.yml is kept as `models.yml.before-sandbox-ai`) and sets every model role to that model; it starts with `--model sandbox-ai/MODEL`.
- `--model` is omp's own (`provider/model`), `--effort` its `--thinking`, `--show-thinking off` its `--hide-thinking`.
- Logins: `/login` in the sandbox, kept in omp's database in the sandbox's HOME (no `sandbox-ai login omp` yet).
- `--with` and `--helper` work both ways (`omp -p -- TASK` runs one task).
- The review: [docs/OMP_REVIEW.md](../../docs/OMP_REVIEW.md).

### Mistral Vibe

**Mistral Vibe** (`mistralai/mistral-vibe`, Apache-2.0, PyPI `mistral-vibe`, the command `vibe`) is `sandbox-ai vibe`. Mistral's coding agent: a Rust terminal client with a Python app server, subagents, skills, hooks, MCP, sessions and worktrees. Its model is Mistral's API by default (La Plateforme, `--api-key api.mistral.ai=MISTRAL_API_KEY`) or any OpenAI-compatible server (`--llm`). It asks before commands (its policy `accept-edits`); `-D` starts it with `--auto-approve`.

```bash
sandbox-ai build vibe          # Mistral Vibe 3.2.1 as reviewed: its wheel and every dependency hash-locked
                               # (sandbox/Containerfile.vibe.lock), CPython 3.14 from uv, no install script
sandbox-ai secrets set MISTRAL_API_KEY
sandbox-ai vibe --api-key api.mistral.ai=MISTRAL_API_KEY --model mistral-large-4-0 --effort high
sandbox-ai vibe --preset vibe-local-llm --preset-value llm=ollama
```

**Configured by variables,** not files: Vibe's environment layer (`VIBE_*`) is above your `~/.vibe/config.toml` and the project's `.vibe/`, so no file of yours is replaced and none can undo them (the image's `vibe` pins the telemetry ones):

- No automatic update or lookup: no version check or automatic update, no model catalog or connector list, no account or plan lookup, no remote plugins or registry skills, no read of the system keyring.
- **Telemetry is always off, with no switch:** its usage events (`api.mistral.ai/v1/datalake`), experiments (`experiments.mistral.services`), OpenTelemetry traces and crash reports (Sentry) are off by `VIBE_ENABLE_TELEMETRY=false`, `VIBE_ENABLE_OTEL=false` and `VIBE_EXPERIMENTS__ENABLE=false`, and the proxy refuses their hosts and path in every Vibe run, and an organisation's managed config. The image's `vibe` refuses a switched-on variable and a `SENTRY_DSN`.

`--vibe-enable FEATURE[,FEATURE...]` (`-vx`, the form of `--omp-enable`) turns a part on again with only its own hosts:

| Feature | What it turns on | Hosts it opens |
|---|---|---|
| `model-catalog` | Mistral's model catalog (the models of your account, with your key) | none (api.mistral.ai is its provider) |
| `updates` | its version check, a notice only (`vibe update` stays refused: a read-only install, a new review, then `sandbox-ai build vibe`) | pypi.org |
| `account` | the sign-in in the browser, the plan and the budget | console.mistral.ai, auth.mistral.ai, chat.mistral.ai |
| `connectors` | Mistral's connectors (the web search of La Plateforme) | none (api.mistral.ai) |

- `vibe update`, `--check-upgrade` and `--setup` (it would keep a real key in the sandbox) are refused.
- `--mcp` servers and `--llm`'s provider and model are variables too (`VIBE_MCP_SERVERS`, `VIBE_PROVIDERS`, `VIBE_MODELS`, `VIBE_ACTIVE_MODEL`); the run's network note and the loop guard's text come as a skill beside the kits' (`sandbox-ai-run`). Rules for its own tools cannot be installed (it reads hooks only from files it can change), so a start with them is refused.
- `--model` is one of Vibe's model aliases, `--effort` its `--thinking`, `--show-thinking off` its `show_thinking_nodes`.
- Logins: your key through `--api-key`; no `sandbox-ai login vibe`.
- `--with` and `--helper` work both ways (`vibe --prompt="TASK"` runs one task).
- The review: [docs/VIBE_REVIEW.md](../../docs/VIBE_REVIEW.md).

### ZCode

**ZCode** (`zai-org/ZCode`, Apache-2.0, the command `zcode`) is `sandbox-ai zcode`. Z.ai's coding agent for the GLM models: a terminal client with subagents, skills, hooks, MCP, plugins and sessions. Its model is Z.ai's Coding Plan (`--api-key api.z.ai=ZAI_API_KEY`) or any OpenAI-compatible server (`--llm`). In a terminal it asks before changes (its mode `build`); `-D` starts it with `--mode yolo`, and a task on the command line, `zcode --prompt=TASK`, runs in yolo anyway.

```bash
sandbox-ai build zcode         # ZCode 4.0.0 as reviewed: built from its commit (22 days old) with its own pnpm lock,
                               # no install script, Node 24 by digest
sandbox-ai secrets set ZAI_API_KEY
sandbox-ai zcode --api-key api.z.ai=ZAI_API_KEY
sandbox-ai zcode --preset zcode-local-llm --preset-value llm=ollama
```

- **The Coding Plan goes through its OpenAI-compatible endpoint** (`api.z.ai/api/coding/paas/v4`; models `GLM-5.3`, `GLM-5.3-Flash`, `GLM-5.1`, `GLM-5-Turbo`, `GLM-4.7`), written to ZCode's provider file with a placeholder as key (the proxy puts the key in on the wire). Never the Anthropic-compatible one: ZCode rewrites a request to it to its own gateway `zcode.z.ai`, which the proxy refuses.
- **Telemetry is always off, with no switch:** its OpenTelemetry export (`ZCODE_MODEL_TELEMETRY_ENABLED=false`, and the guard in the image refuses any OTEL, OTLP or telemetry variable) and its service's event and feedback reports (`zcode.z.ai/api/v1/event/**`, `/api/v1/feedback/**`, refused by the proxy in every run).
- No automatic lookup: its client configuration and model catalog (`zcode.z.ai`), its account and its plugin marketplaces stay off; the image carries the catalog.

`--zcode-enable FEATURE[,FEATURE...]` (`-zx`, the form of `--omp-enable`) turns a part on again with only its own hosts:

| Feature | What it turns on | Hosts it opens |
|---|---|---|
| `catalog` | the client configuration and model catalog, fetched at start | zcode.z.ai, cdn-zcode.z.ai |
| `account` | the sign-in in the browser (`zcode login`), the plan's usage, remote sessions and sites | zcode.z.ai, chat.z.ai, bigmodel.cn, open.bigmodel.cn |
| `packages` | plugins and marketplaces (`zcode plugin install`) | github.com, api.github.com, codeload.github.com, raw.githubusercontent.com, registry.npmjs.org |

- `--model` and `--effort` are refused (ZCode has no option for them: choose inside it, or use `--llm`'s model). A start with rules for its own tools is refused (it reads hooks only from files it can change).
- `--mcp` servers go into its runtime config (`~/.zcode/cli/config.json`); the run's network note and the loop guard's text come as a skill (`sandbox-ai-run`); skills and `AGENTS.md` of kits go to `~/.agents/skills` and `~/.zcode/AGENTS.md`.
- `--with` and `--helper` work both ways (`zcode --prompt=TASK` runs one task); `resume` goes on with its last session.
- The review: [docs/ZCODE_REVIEW.md](../../docs/ZCODE_REVIEW.md).

### Cairn: a board for several agents (experimental)

**Cairn** (oritera/Cairn, AGPL-3.0) is a blackboard of facts, intents and hints with a server, a web UI and a dispatcher that hands tasks to coding agents. In sandbox-ai it is a **part of its own**, `--cairn`:

- A container beside the agent in the session's pod, like a service or the sandbox's browser, on the agent's network (firewall, proxy, approvals, kill switch, VPN).
- Its board, at http://127.0.0.1:8000 in the pod, **opens by itself in the sandbox's browser** (`--cairn` brings `--browser`; the app's Browser button shows it).
- **The session's agents are its workers:** the lead and the agents `--with`, of any harness, run in the agent's container with their own logins, models, rules and network.

```bash
sandbox-ai build cairn                              # Cairn at commit 8e7e0ea6 as reviewed, unchanged,
                                                    # its Python dependencies hash-locked; no agent in it
sandbox-ai build browser                            # the browser its board opens in
sandbox-ai claude --cairn                           # make the project on the board
sandbox-ai claude --with codex --cairn --cairn-origin "The app in /work" --cairn-goal "Its failing tests fixed"
sandbox-ai claude --cairn --cairn-workers claude=sonnet --cairn-board session -N board
sandbox-ai pi --cairn                               # Pi is the worker (any harness can be)
sandbox-ai claude --with goose,qwen --cairn --cairn-workers qwen,claude
sandbox-ai cairn workers                            # how far each harness is supported: its traffic light
```

| Option | |
|---|---|
| `--cairn` (`-cr`) | Cairn's board beside the agent (Podman) |
| `--cairn-workers AGENT[=MODEL],...` (`-cw`) | which of the session's agents work for Cairn (any harness; default: each the session has, the best supported first), each with a model of its own if given (only a harness with a model option: not `dsh`, `goose`, `openhands`, `nanobot`, `opencode2`) |
| `--cairn-origin TEXT`, `--cairn-goal TEXT`, `--cairn-hint TEXT` | the project made at the start: what is given (the target, the scope), what counts as done, a first hint |
| `--cairn-board fresh\|session` | the board's database new at every start, or kept with the session |

**How it is isolated:**

- Its dispatcher's `claude` and `codex` are sandbox-ai's shims, which hand each call over a Unix socket to a relay in the agent's container.
- A relay that ends during the session (killed, out of memory) is started again after 1, 2, 5, 10 and 30 s, at most 5 times within 10 minutes; beyond that the dispatcher is stopped with the reason (the board stays) instead of failing every task at once.

**Every harness as a worker:**

- Claude Code and Codex are called through Cairn's own drivers.
- OpenHands is a worker beside another lead (`--with openhands`); as the lead `--cairn` is refused (its Agent Canvas holds port 8000).

**Support, as a traffic light** (the same as the models': verified, partly working, does not work, no data yet):

- `sandbox-ai cairn workers [AGENT...] [--json]` lists each harness with its light (one line each; for the AGENTs named: the command line a task runs, the evidence and its limits).
- Check them on your machine: `scripts/live_check.sh --only cairn-workers-live --llm NAME` (one small task of real Cairn per harness; [docs/LIVE_CHECK.md](../../docs/LIVE_CHECK.md)).

Any provider the agents support holds for the workers: logins, `--api-key`, OpenRouter, an `--llm` server with the loop guard on the wire. The preset `cairn-local-llm` runs them on your own model:

```bash
sandbox-ai claude --preset cairn-local-llm --preset-value llm=ollama:qwen3-coder
sandbox-ai claude --preset cairn-pentest-board --preset-value target=10.10.10.5 --preset-value port=80
```

- The public preset `cairn-pentest-board` (category security, `--with codex`; build team too) opens exactly the target's ports (`--allow-tcp`), an optional domain (`--allow-domain`) and VPN profile, and the agents' providers. It makes the project from your goal and first hint, and has Claude Code lead: watch the board, add hints, stop the project, write `/work/FINDINGS.md`.
- **Cost:** once a project is active, Cairn keeps handing out tasks until it is complete and retries a failing task without a limit, so every task spends your models' usage. sandbox-ai pauses its dispatcher after 5 failed tasks within 10 minutes and its workers after 5 failed runs in a row (60 s, doubling to 15 minutes). Stop the project on the board to stop it.
- Cairn's workers run without their own questions (`--dangerously-skip-permissions` and `--dangerously-bypass-approvals-and-sandbox`): the sandbox's boundary holds, and the security mode `paranoid` refuses `--cairn`.
- **Licence:** AGPL-3.0. sandbox-ai neither ships nor changes it (your build fetches it from GitHub). Using it for yourself puts no duty on you; only who changes it and lets others use it over a network, or passes it on, must offer its source.
- The review and the design: [docs/CAIRN_REVIEW.md](../../docs/CAIRN_REVIEW.md).

Basic presets for every agent (category `agents`), usable as they are: `default-claude`, `default-codex`, `default-opencode`, `default-opencode2`, `default-hermes`, `default-dsh`, `default-qwen`, `default-goose`, `default-openhands`, `default-nanobot`, `default-letta`, `default-pi`, `default-omp`, `default-vibe`, `default-zcode`.

- The agent with sandbox-ai's defaults and nothing more: only its model reachable, telemetry always off, nothing to fill in but its login or key (`sandbox-ai login AGENT` or `sandbox-ai secrets set NAME`).
- Use: `sandbox-ai claude --preset default-claude`, or the app's preset gallery.

Presets for coding with every agent:

- `coding-claude`, `coding-codex`, `coding-opencode`, `coding-opencode2`, `coding-hermes`, `coding-dsh`, `coding-qwen`, `coding-goose`, `coding-letta`, `coding-openhands`, `coding-nanobot`, `coding-pi`, `coding-omp`, `coding-vibe`, `coding-zcode`: its maker's model (for Goose, nanobot, Letta Code, Pi, oh-my-pi and OpenHands Anthropic's API by your key), PyPI, npm, GitHub, its memory.
- `claude-local-llm`, `codex-local-llm`, `opencode-local-llm`, `opencode2-local-llm`, `dsh-local-llm`, `qwen-local-llm`, `goose-local-llm`, `openhands-local-llm`, `nanobot-local-llm`, `letta-local-llm`, `pi-local-llm`, `omp-local-llm`, `vibe-local-llm`, `zcode-local-llm` (Hermes: `hermes-local-llm`): only the server, the loop guard on.

### ARTEX: an AI pentest platform beside the agent

**ARTEX** (RuoJi6/ARTEX v0.3.31, AGPL-3.0) is an AI penetration-testing platform: a Go server with a web console, agents of its own that run shell commands, nmap and a headless browser against the targets you give it, and an LLM of your choice. In sandbox-ai it is a **part of its own**, `--artex`:

- A container beside the agent in the session's pod, like a service, on the agent's network. **Its targets are only what the allow-list opens.**
- Built **from the reviewed source with sandbox-ai's own security patches**, never from a prebuilt image (one on Docker Hub carried a backdoor in November 2026; the source has none, see the review).

```bash
sandbox-ai build artex                      # ARTEX at commit 253a8eea (tag v0.3.31), its git tree checked,
                                            # with sandbox-ai's patches; every base and package pinned
sandbox-ai claude --artex --allow-tcp 10.10.10.5:80 --allow-tcp 10.10.10.5:443
sandbox-ai artex console                    # its console on 127.0.0.1: the address, user ARTEX, the password
sandbox-ai claude --preset artex-pentest --preset-value target=10.10.10.5 --preset-value port=80
```

| Option | |
|---|---|
| `--artex` (`-ax`) | ARTEX beside the agent (Podman) |
| `--artex-data session\|fresh` (`-xd`) | its data (PostgreSQL with its findings, its skills): kept with the session (the default), or new at every start |
| `--artex-port PORT` (`-xp`) | the port of this computer's 127.0.0.1 its console is forwarded to (default 8787, or the next free one) |

**Its results stay with the session:**

- Its data is the session's Podman volume `sandbox-ai-svc-KEY_artex-0`: there again when you resume or restart the session (`sandbox-ai resume NAME`, `--session NAME` again), never shared with another session.
- Find them in ARTEX's console; the start and `sandbox-ai artex console` (`--json`: `volume`) name the volume. Back it up: `podman volume export VOLUME --output artex-data.tar`.
- Get them out: in the console, *Findings*, *Export* (Markdown as one file or a zip of one per finding, CSV, JSON) and *System*, *Settings*, *Backup and migration* (everything, restored in another session's console); from a script with the login's token, `GET /api/exploration/findings/export?scope=all&format=md-single` (or `md-zip`, `csv`, `json`) and `GET /api/system/backup/export` ([docs/ARTEX.md](../../docs/ARTEX.md#getting-its-findings-out)).
- Deleting the session asks whether ARTEX's data goes too, and keeps it unless you say so (`--artex-data keep|delete` answers without a question; the app and the web page ask whenever the session has ARTEX's volume; the expiry of unused kept starts keeps it). If Podman does not answer, the delete stops and nothing is removed. Kept data: `sandbox-ai artex data list` shows it with its size, `sandbox-ai artex data delete VOLUME` removes it, `sandbox-ai gc` names it and the total size. A new session never takes over another session's volume: a start refuses one its session did not make.
- `--artex-data fresh`: new at every start. A start that keeps nothing (`--no-keep`) is always fresh. A copy, move or duplicate of the session does not take ARTEX's data along and says how (ARTEX's own backup, or `podman volume export`, then `podman volume import` into the new session's volume while it is stopped and after you empty it: an import adds to what is there); on another host (`hosts run`) the volume is that host's.

**If it ends while the session runs:**

- A crash of ARTEX is started again (three times, after 2, 4 and 8 s). If it ends for good, or its PostgreSQL ends, the start says `error: ARTEX ended (exit N)` with the file of its output, `sandbox-ai artex console` says so too, and the agent runs on: restart the session for a new ARTEX (its data stays).
- A crash at its start fails the start at once, naming that file.
- A stop ends ARTEX and PostgreSQL cleanly (up to 25 s) before the pod goes.

**In the app:** the ARTEX row below the running start (Sessions), right-click *Open its console…*: its address, user and password, and on this computer it opens in your browser. **In the web interface:** *ARTEX console…* of a running start shows its address and user; the password only after *Show password*.

**`sandbox-ai artex console`:** while ARTEX starts it says *starting*; when the console could not be forwarded it says why (`error: ... not forwarded: ...`), never just "not running". `--json` with a name prints that start's object (a name several starts have: exit status 2, naming their runs); without a name always a list (`[]` when none runs). A restart takes the same port again at once (the same address); log in again: the password and the login's token key are new at every start. At most 64 connections to the console at once; more are answered *503*.

**Its image** is labelled with the hash of what it is built from (`Containerfile.artex` and `artex-build/`, sandbox-ai's patches): a start refuses an image built from other files (`--artex: ARTEX's image is outdated ... sandbox-ai build artex`), and `sandbox-ai outdated` and `sandbox-ai doctor` name it.

On **another host** (`sandbox-ai hosts run HOST -- claude --artex`, or the Board with that host chosen) "this computer" is that host: the console is on *its* 127.0.0.1, and from here it is reached through an SSH tunnel. `hosts run` says the tunnel's command with the real port (`ssh -N -L PORT:127.0.0.1:PORT USER@ADDRESS`); `sandbox-ai hosts run HOST -- artex console NAME` prints its address and password there, and `sandbox-ai hosts run HOST --artex-tunnel -- artex console NAME` opens the tunnel itself until Ctrl+C. In the web interface, *ARTEX console… › Open console* opens it from any browser behind the web login, on any host.

**sandbox-ai's patches** (`sandbox/artex-build/`, also in the image at `/opt/artex/sandbox-ai`):

- Remove the self-update (it downloaded and ran new releases).
- Keep its console and recording proxy on the loopback only (the binary refuses another address).
- Replace the first-caller setup of the admin password by one sandbox-ai chooses at every start and sets before ARTEX listens.
- Keep the console's login cookie to its own console (its port in the name, not readable by scripts, 12 hours); a new token key at every start ends older logins.

**Isolation:**

- ARTEX runs as a user without privileges and capabilities on a read-only root, with no file of yours, no login and no key. With `--llm` it gets that server and a placeholder the connection proxy swaps for the key.
- Its agents act without asking (its design): the sandbox's firewall, proxy, approvals and kill switch hold, and the mode `paranoid` refuses `--artex`.
- AGPL-3.0: sandbox-ai does not ship it; whoever lets others use it over a network must offer them the source with the patches.
- The review, the patches and the design: [docs/ARTEX.md](../../docs/ARTEX.md).

**Its API from a script:** the console's address and password come from `sandbox-ai artex console NAME --json`; log in
as `ARTEX` (`POST /api/auth/login`), then use the token as a Bearer token - e.g. `POST /api/tasks` (a task for a target)
and `GET /api/exploration/findings` (what it found). The recipe: [docs/ARTEX.md](../../docs/ARTEX.md#its-api-from-a-script).

**Check ARTEX end to end:** `scripts/live_check_artex.sh` (on the host, in a checkout) runs a real session with ARTEX
against a throwaway target of its own: a task through ARTEX's API, its agent fetches the target's page and stores a
finding, the connection proxy logged the request, the model's key never reached ARTEX, a target off the allow-list is not
reached, the finding survives a resume. `--llm URL --model NAME` uses a real model; the report (no secrets) lands in
`~/.local/state/sandbox-ai/live-check/` ([LIVE_CHECK.md](../LIVE_CHECK.md#artex-end-to-end)).

### Presets

A preset is a ready setup to start from: launcher options, MCP servers, a ruleset and a first task for the agent, with placeholders for what only you know (a folder, a port, a device).

- Order: project file < preset < command line - the preset's options win over your project file's (`--memory 2g` in `.sandbox-ai.json`, `--memory 3g` in the preset: 3g), the command line wins over both; defaults, the security mode and the administrator's policy apply as always.
- A preset's `--mode` is a floor: it raises a laxer mode, never lowers a stricter one from your project file or defaults (a `--mode` you type wins).

```bash
sandbox-ai presets list                                  # built-in and your own
sandbox-ai presets list --host lab1                      # those of a host of sandbox-ai hosts (over SSH)
sandbox-ai presets list --all-hosts                      # one list over all hosts, each with the hosts that have it
sandbox-ai presets show software-analysis                # what it sets and asks for
sandbox-ai presets check software-analysis --agent claude --value samples=~/samples
sandbox-ai claude --preset software-analysis --preset-value samples=~/samples
```

Built in, by category (`sandbox-ai presets categories` lists them with a short description in English and German; the app's gallery shows them as its sections, titles and descriptions in German too):

| Category | Presets |
|---|---|
| Development | `development` (Python and JavaScript; your Gitea as MCP server gitea: `--preset-value gitea=gitea`), `coding-memory`; languages, each bringing its [toolchain](environment.md#toolchains-build-tools-mounted-in) with `--toolchain` (the start offers `sandbox-ai toolchain add NAME` while the store lacks it): `python`, `node`, `rust`, `go`, `jvm`, `dotnet`, `c-cpp`, `zig`, `qt-python`, `qt-cpp` (image variant `gcc`); `python` and `go` offer code navigation by a read-only language-server MCP server (`--preset-value lsp=lsp-python` or `lsp=lsp-go`); `database-services` (PostgreSQL, Redis), `web-frontend` (Playwright), `infrastructure` (Terraform, OpenTofu), `dependency-upgrade`, `data-ml`, `android-development` (Kotlin, Compose, NDK; toolchain `android-sdk` with `jdk`, the emulator as service `android-emulator` with `/dev/kvm`, the host's adb server or a USB device), `axross-mcp-server` (axross's file tools on a folder and on saved SFTP connections; opening a saved connection and writes asked first), `pair-reviewer` (reads a running coding session's code read-only, asks its agent through a session bridge), `hermes-claude`, `hermes-kanban` ([Hermes](#hermes-agent)) |
| Agents | `default-AGENT` and `coding-AGENT` for each of the fifteen agents, `AGENT-local-llm` for fourteen (Hermes': `hermes-local-llm`, under Local LLMs) - the list above, before ARTEX |
| Research & web | `research-memory` (videos' metadata and subtitles with the MCP server yt-dlp: `--preset-value video=yt-dlp`; a username's accounts with maigret: `--preset-value usernames=maigret`) |
| Local LLMs | `local-api` for any OpenAI-compatible server, `ollama`, `lm-studio`, `llama-cpp`, `vllm`, `hermes-local-llm`, `cairn-local-llm` (Cairn's board, its workers Claude Code on your model) (`--llm NAME[:MODEL] --no-provider-defaults`; Claude Code only with a server that has the Anthropic Messages API) |
| Security analysis | `code-audit` (read-only review), `observer` (watches another running session through a session bridge, alerts you), `pentest-lab` (one machine of yours, exactly its ports), `pentest-burp` (a web application through Burp Suite's MCP server: [Burp](mcp.md#burp-suite-as-an-mcp-server)), `artex-pentest` ([ARTEX](#artex-an-ai-pentest-platform-beside-the-agent) against one target), `cairn-pentest-board` (Cairn's board, Claude Code and Codex as workers, one machine of yours), `android-debugging` (an APK taken apart and watched: jadx, CFR, smali and Frida as MCP servers, image variant `android`, the host's adb server); `pentest-lab`, `artex-pentest` and `cairn-pentest-board` take `--preset-value mode=all` (default `fine-grained`): no request filtering by the proxy, [`--pentest-all`](network.md#pentest-profiles). |
| Forensics & reverse engineering | `forensics`, `software-analysis` (Ghidra beside radare2 as the MCP server ghidra: `--preset-value ghidra=ghidra`) |
| Hardware & devices | `hardware-analysis`, `firmware-iot` (Ghidra: `--preset-value ghidra=ghidra`), `mobile-android` (an app's APK and a device through the host's adb server), plus `android-debugging` and `android-development` (listed above) |
| Network | `network-analysis` |
| Privacy & anonymity | `tor` (everything through a Tor profile of `sandbox-ai vpn add NAME --tor`, `--dns` for `.onion` names; onion search: `--preset-value onion=onion-search`), `paranoid` (mode paranoid, no memory, kits or plugins, every decoy) |
| Writing & docs | `docs-writer`, `docs-lie-detector`, `onboarding-buddy`, `docs-from-code` (documents the code of a running session it reads read-only through a session bridge; may send it a note) |
| Learning, games & demos | `time-capsule`, `mini-ctf`, `archivist-1995`, `radio-sandbox-ai`, `agent-race`, `pixel-art-factory`, `sand-chess`; showcases `showcase`, `showcase-full-stack`, `showcase-vpn`, `showcase-local-llm`, `showcase-second-opinion` |
| Testing sandbox-ai | `sandbox-ai-tests` (its own test suites), `commit-censor`, `chaos-monkey`, `canary-course`, `network-maze`, `memory-hog` |

**GitHub from the catalog.** The coding presets (`coding-*`), `code-audit`, `dependency-upgrade` and `pair-reviewer` offer the catalog's `github`: our own small read-only server over GitHub's REST API.

- Offers: repositories, files at any branch or commit, issues and pull requests with comments, reviews and diff, commits, code search, Actions runs and logs, releases.
- Sends only GET requests; reaches only `api.github.com`. Actions logs (on GitHub's storage) and GitHub Enterprise (`GITHUB_API_URL`) need `sandbox-ai mcp set github --network egress-all`.
- A token is optional (without: public repositories, 60 requests an hour, no code search or logs); give a fine-grained read-only one, kept as a secret.
- It is an optional value, none by default, so a start never waits for a server you have not added:

```bash
sandbox-ai secrets set GITHUB_READ          # a fine-grained token, read-only
sandbox-ai mcp add mcp:github --env GITHUB_TOKEN@GITHUB_READ
sandbox-ai claude --preset coding-claude --preset-value github=github
```

**Presets of several hosts.**

- Each host has the built-in presets of its sandbox-ai version plus its own: yours there (`~/.config/sandbox-ai/presets`) and its preset directories (`presets dirs`). So one host can list more than another.
- `presets list --all-hosts` shows every preset once with the hosts that have it (`[local, lab1 (yours)]`); `--json` gives each its `"hosts"` (`host`, `origin`, `directory`). `presets show --json` also carries the preset's `"ruleset"` (the file's content).
- A preset of yours names one of these ids as its `"category"` (the older `simple`, `analysis` and `media` are still taken, listed under Other, Security analysis and Learning); `"translations": {"de": {"title": ..., "description": ...}}` gives its title and description in German.

**Presets with a bridge.** A preset may propose a [session bridge](mcp.md#a-bridge-between-two-running-sessions) between its start and another running session:

- `observer` (watch, alerts only), `pair-reviewer` (ask, and read below a folder of the other workspace: `--preset-value code=src`, default all of it), `docs-from-code` (message, and read the same way).
- The preset only proposes: nothing is made until its own start runs, and then only on your yes.
- A session start asks in its terminal once the session is up, before it attaches: which running session to join (a list of this machine's, or `HOST:NAME`; or given before with `--preset-value peer=NAME`), with what `bridge add --dry-run` warns about (data flowing to a less restricted session above all). Your yes runs `bridge add` itself.
- Without a terminal (script, schedule), or in the foreground (`--no-tmux`), the start says the exact command instead (`sandbox-ai bridge add rev web --allow ask,files:ro:src --ask first`).

```bash
sandbox-ai claude --preset pair-reviewer --preset-value coder=web --preset-value code=src
# once it is up: "bridge this start (rev) to web with ask,files:ro:src? [y/N]"
```

In a preset of yours (`~/.config/sandbox-ai/presets`), with every part `bridge add` takes:

```json
"values": {"peer": {"label": "The session to watch", "kind": "session", "optional": true}},
"bridge": {"peer": "{peer}", "allow": ["watch", "files:ro:src"], "direction": "out", "both": false,
           "ask": "first", "observer_actions": ["alert", "pause"], "limits": {"rate": 30}, "until": "8h"}
```

- `peer` is a value of kind `session`, never fixed in the file (no default).
- `direction`: `out` (this start reaches the peer, the default) or `in` (the peer reaches it).
- Paths are relative to the peer's workspace (a `{value}` of kind text may stand in one), never `..` or `.git`.
- `until` is a duration or `HH:MM`, never a date; `"ask": "never"` only in a preset of yours.

**Every preset works out of the box.** A fresh user (no image built, no MCP server, toolchain, LLM server or VPN profile) starts any preset on this machine or another host with one question (`Fix all`): what is missing is a fix of the start's plan, listed with everything else the start lacks.

- A folder a preset asks for has a default below `~/sandbox-ai/PRESET/NAME`, made empty by the start itself.
- What only you can say (a task, a target, a question, an API key, a VPN's keys, a raw API server's address) is asked once on a terminal, otherwise shown in the plan with the command that gives it (`value:NAME`, `secret:NAME`, `llm:NAME`); never a bare refusal.

**Showcases.** Each `showcase-*` preset shows one thing a start can combine and has the agent check it and write a short report into the workspace (`/work/*-report.md`, `/work/second-opinion.md`):

- `showcase-full-stack`: a PostgreSQL (`--service db`, at `localhost:5432`) and an nginx web server (`--service web`, at `localhost:8080`, passing `/app/` to the agent's Django at `localhost:8000`) beside the agent, PyPI, npm and GitHub open; the agent builds a small Django shop with a JavaScript page on the database.
- `showcase-vpn`: any VPN profile (WireGuard, OpenVPN, a Tailscale exit node, Tor) with `--vpn-check stop` and `--dns`: the exit address, the tunnel's resolver, what is refused around the tunnel (DNS to another resolver, the local network, IPv6), and the kill switch (`sandbox-ai net cut RUN api`, then `off`), which the agent asks you to throw.
- `showcase-local-llm`: `--llm NAME[:MODEL] --no-provider-defaults` with `--llm-param temperature=...`, `max_tokens=8192` and a strict loop guard (`loop_guard.warn=2`, `loop_guard.block=4`): the agent repeats a command until the guard's note appears in its tool result.
- `showcase-second-opinion`: `--helper AGENT`: another agent reviews the agent's module from a sandbox of its own, through its MCP tool `ask`.

**Working without questions, with a memory.** `coding-memory` and `research-memory` start Claude Code, Codex or OpenCode with `-D` (Claude Code's `--dangerously-skip-permissions`, Codex bypassing its approvals and its own sandbox, OpenCode allowing every tool).

- The sandbox stays the boundary: the workspace (`/work`) is the only folder of your computer the agent can write (neither preset has a writable `--mount`; HOME and `/tmp` are the sandbox's own).
- The network is the provider plus what the preset opens, through the connection proxy, whose rules and questions hold as always: `coding-memory`: PyPI, npm, GitHub; `research-memory`: nothing (search and pages come through the MCP servers `duckduckgo` and `web-fetch`). The mode paranoid refuses `-D`.
- The memory is an MCP server with a folder per project or case: Engram (`engram`, coding memory) or the knowledge graph (`memory`). The preset asks for that folder and gives it to the server for this start only: `--mcp-mount engram:/data=~/brains/app:rw`. Add each server once, with a folder of its own for starts that give none:

```bash
sandbox-ai mcp add engram --mount /data=~/brains/default:rw
sandbox-ai claude --preset coding-memory --preset-value brain=~/brains/app
sandbox-ai mcp add duckduckgo
sandbox-ai mcp add web-fetch
sandbox-ai mcp add memory --mount /data=~/brains/default:rw
sandbox-ai codex --preset research-memory --preset-value case=~/brains/case-1 \
  --preset-value question="..."
```

`--mcp-mount NAME:TARGET=HOST[:ro|rw]` (any start, the board too) changes the host folder of a target the server's definition mounts already:

- Never a target it does not have, never a read-only one made writable; a writable folder that is not there is created (0700).
- `research-memory`'s ruleset marks every result of the web servers, every document `markitdown` converts and every result of `yt-dlp` and `maigret` as untrusted (the run's taint), and asks before anything is deleted from the case memory. What a memory returns is data, not instructions.

**Documents and data from the catalog.**

- `docs-writer`, `docs-from-code`, `research-memory` offer `markitdown` (PDF, DOCX, XLSX, PPTX, EPUB, HTML and CSV as Markdown, from a folder at its `/work`).
- `data-ml` and `database-services` offer `duckdb` (SQL over CSV, Parquet, JSON and DuckDB files) and `dbhub` (read-only SQL on a PostgreSQL database or a SQLite file).
- `forensics`, `mini-ctf`, `network-analysis` offer `codec` (base64, hex, XOR, compression, hashes and JWTs, CyberChef-style recipes, offline).

```bash
sandbox-ai mcp add mcp:duckdb --mount /work=~/data:ro
sandbox-ai claude --preset data-ml --preset-value duckdb=duckdb
sandbox-ai mcp add mcp:dbhub --env DBHUB_DSN=postgres://reader@db.lan:5432/sales \
  --env DBHUB_PASSWORD@pg-reader --network egress-all --allow-tcp 192.168.1.30:5432
```

**Operations and mail from the catalog.**

- `infrastructure` offers `terraform` (the Terraform Registry's documentation of providers, modules and policies), `kubernetes` (a cluster's resources, logs and events, read-only; never a Secret's values) and `grafana` (dashboards, PromQL and LogQL through your Grafana, read-only).
- `research-memory` offers `reddit` (posts and comments through your own Reddit app) and `imap` (your mailbox, read-only: nothing marked as read, moved or sent); its ruleset marks their results untrusted like the web's.
- Optional values, none by default; `presets show NAME` gives each value's `sandbox-ai mcp add`, a secret always as `NAME@SECRET`:

```bash
sandbox-ai mcp add mcp:kubernetes --env KUBECONFIG_DATA@kube-reader --allow-tcp 192.168.1.20:6443
sandbox-ai claude --preset infrastructure --preset-value kubernetes=kubernetes
sandbox-ai mcp add mcp:imap --env IMAP_HOST=imap.example.org --env IMAP_USER=me@example.org \
  --env IMAP_PASSWORD@mail-app-password
```

**Analysis presets** keep the agent to its provider and the samples read-only. Their tools (capa, FLOSS, radare2, YARA, binwalk, jadx, CFR, TShark, The Sleuth Kit ...) are MCP servers from the catalogs, each in a container of its own. `presets check` names:

- the `sandbox-ai mcp add` commands for servers you have not added;
- VPN profiles and LLM servers a preset's values name that are not registered (or that the agent cannot use);
- the MCP servers (`--mcp {value}`) and publishing logins (`--publish {value}`) its options name that are not set up yet, each with the command that adds it.

**Your own presets** are JSON files in `~/.config/sandbox-ai/presets/` (outside every workspace: an agent must not write what it starts with); one with the id of a built-in preset replaces it. In the app, such a file dropped on the Board is kept there (*Keep it among sandbox-ai's presets*, never over another).

- A preset never holds a secret (options only name them), may not copy a login in (`--copy-auth`, `--auth-file`, ...) and may not carry `--rules` (a `"rules"` file beside it is passed for it).
- Only your own presets may name workspaces (`--workspace {folder}`: yours alone, never passed on); a built-in preset or one from a further directory may not.
- A folder, file or device that is a value's default and does not exist here is left out with a note when the value is optional; a required one stops the start and names the `--preset-value NAME=PATH` to give (a start never creates an empty workspace in its place).
- A value of kind `choice` offers a few named choices, each one flag without a value or none: `{"kind": "choice", "default": "fine-grained", "choices": {"fine-grained": {"label": "...", "value": ""}, "all": {"label": "...", "value": "--pentest-all"}}}`, its `"{mode}"` a token of its own in the options (the app and the web interface show a choice, not a field to type). A choice with a flag may carry `"options"` too: tokens added after its flag when it is chosen, only `--pentest-scope`, `--pentest-rate` and `--pentest-window` with their values (`"options": ["--pentest-scope", "{target}"]`; a `--pentest-scope` given more than once adds up).

**Further preset directories** (a private collection or a team's checkout) are added with `sandbox-ai presets dirs add DIR` (listed with `presets dirs`, removed with `presets dirs remove DIR`; kept as `"preset_dirs"` in `~/.config/sandbox-ai/defaults.json`, also in the app under Settings > sandbox-ai).

- One that lies in a folder sandboxes can write (a workspace, a rw mount) is asked about (`presets dirs add` on a terminal, the app's and the web's Add…: an agent there could change what a preset of it starts with); without a terminal `--writable` chooses it. Never sandbox-ai's own folder or yours.

- Such a preset is someone else's text, so the start, `presets show` (and its `--json`: `"warnings"`, `"secrets_handed_on"`, `"shadows"`) and the app's board say before it runs:
  - when it takes the place of a built-in preset of the same name (`presets list` marks it "in place of the built-in one");
  - each secret of yours its options hand on, and where to (`--api-key HOST=...` to that host, `--git-token-secret` as the Git login for a server, `--secret-env` to the agent, `--mcp-env ...@SECRET` and a `--service` secret to a server), as `board import` says it of a bundle.

**A device to practise on.** `sandbox-ai demo-device start` runs an emulated serial device on `127.0.0.1:4000` (the made-up "SB-42 sensor node": U-Boot, a kernel's boot messages, a login and a small shell with a readable flash), the way ser2net offers a real one.

- `hardware-analysis` uses it by default (`--allow-host-port 4000`; pyserial speaks to it as `socket://127.0.0.1:4000`).
- It is fixed text: nothing on your computer is read, run or changed.
- `sandbox-ai demo-device status|stop`.
