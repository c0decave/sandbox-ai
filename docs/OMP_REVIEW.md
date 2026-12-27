# oh-my-pi: review for sandbox-ai

oh-my-pi (`omp`; `can1357/oh-my-pi`, MIT) is a fork of Pi (Mario Zechner's coding agent, which sandbox-ai has as
`sandbox-ai pi`, docs/PI_REVIEW.md) with a much larger surface: a TypeScript CLI on Bun with native Rust code
(`@oh-my-pi/pi-natives`), a terminal UI, subagents in worktrees, an in-process shell with ported coreutils, web search
across about 25 backends, LSP and debugger tools, a browser tool, a local stats dashboard (`omp stats`), live session
sharing (`/collab`, `/share`, `omp stream`), a skills registry, an ACP and an RPC mode, memory backends and a native
crash handler. It reads the project files of the other agents (`AGENTS.md`, `CLAUDE.md`, `.claude/`, `.codex/`,
`.agents/`, `opencode.json`). This review covers the release built into `localhost/omp-sandbox`
(sandbox/Containerfile.omp): every host omp contacts by itself, what it can send that a user did not ask for, how each
is switched off, and the switch for what a human may want. Reviewed on 2026-12-12.

## The release

| | |
|---|---|
| Version | `19.2.1`: npm `@oh-my-pi/pi-coding-agent@19.2.1`, published 2026-11-25 17:25 UTC; GitHub release `v19.2.1` 2026-11-25 17:10 UTC (not a prerelease; its assets include standalone binaries and `SHA256SUMS.txt`, which the image does not use); 17 days before the review |
| Commit | `b55cd1bb664d8ab46ddc77f2a34eb47555dbf1ac` (tag `v19.2.1`, "can1357/oh-my-pi") |
| Why this one | the newest release at least 14 days old (sandbox-ai's rule for third-party releases). Newer: 19.3.0 (2026-11-29, 13 days), 19.4.0 to 19.4.11 and 19.5.0, 19.5.1 (2026-12-11) |
| Package | `sha512-9bDPzpbdwNhsW/PoLwdATmZltxxt50ab9uh0gTTXIlLJkajdwGhJwgdVCZE/WCRMadG0cVN2EkdOuKnhQUShRg==` (the registry's integrity), SLSA v1 provenance on the registry. The command `omp` is `dist/cli.js`, a Bun bundle (`#!/usr/bin/env bun`); its 25 dependencies are exact pins (omp's own packages `pi-ai`, `pi-tui`, `pi-utils`, `pi-wire`, `pi-catalog`, `pi-natives`, `pi-agent-core`, `omp-stats`, ...) or ranges (OpenTelemetry, puppeteer-core) |
| Runtime | Bun `1.4.5` (npm `bun`, published 2026-11-19, 23 days before the review; omp needs Bun 1.4.4 or later) from the same lock: `@oven/bun-linux-x64` or `-aarch64` holds the binary, which the image installs read-only; the install script of the npm package (`bun`'s `postinstall`) never runs |
| Natives | `@oh-my-pi/pi-natives-linux-x64` (or `-arm64`) from the lock: the `.node` addons (x64: a `modern` and a `baseline` build, chosen by the CPU), no download at run time. Bun itself is the AVX2 build (`@oven/bun-linux-x64`); a CPU without AVX2 needs Bun's baseline build, which the lock does not hold |
| Install | `sandbox/Containerfile.omp`: `npm ci --ignore-scripts` from `Containerfile.omp.lock` (scripts/agent_npm_lock.py omp: 82 packages, each with its sha512 integrity, every version published before 2026-11-28 00:00 UTC, so at least 14 days old). Never `curl https://omp.sh/install \| sh`, never Homebrew's tap, never `omp update` (it runs `bun install -g`) |
| Licence | MIT (the package; the dependencies: MIT, Apache-2.0, ISC, BSD) |

Verified here: the dates, the commit and the integrity (npm's registry, `git ls-remote`), the lock
(`npm install --package-lock-only --ignore-scripts --before=2026-11-28T00:00:00Z`), the install (`npm ci
--ignore-scripts` from the lock, `bun dist/cli.js --version`: `omp/19.2.1`), the source (a clone of `v19.2.1`: a grep of
every host, variable, setting default and subcommand named below), and runs of the installed package against a local
scripted OpenAI-compatible model on the loopback with every outgoing connection through a logging proxy that refuses
all (headless `omp -p` and interactive in a pty, 20 s), with upstream's defaults and with sandbox-ai's settings; the
telemetry guard on the real bundle under Bun; sandbox-ai's extension (the loop guard's section, the turn limit, the rule
hook blocking a `bash` call and recording a result) and plugin (an MCP server listed and started). Not verified here:
the image build (no Podman in this sandbox: it builds in CI or on the host) and a start in a real sandbox with a
real model; the browser, LSP, debugger, eval and memory tools (nothing of them runs without a model's call).

## Hosts contacted by default (measured)

| Run | Upstream's defaults | sandbox-ai's settings |
|---|---|---|
| headless (`omp -p`, fresh HOME, `--model` of a loopback server) | `catalog.stencil.so` (the model catalog, `models.json.zstd`), the public model lists of six providers (`coding-intl.dashscope.aliyuncs.com`, `hyper.charm.land`, `api.commandcode.ai`, `api.kilo.ai`, `api.venice.ai`, `zenmux.ai`), the model | `hyper.charm.land` only (refused by the proxy) and the model |
| interactive (the terminal UI, 20 s) | the same, and `registry.npmjs.org` twice (the version check: `GET /@oh-my-pi/pi-coding-agent/latest`) | `hyper.charm.land` only (refused by the proxy) |
| `omp update` | omp itself: `bun install -g @oh-my-pi/pi-coding-agent` (or the build service for the compiled binary) | refused: the install is read-only, a new omp is a new review |
| `omp plugin`, `omp install`, `omp skill`, marketplaces | `registry.npmjs.org`, GitHub (git clones), `skills.omp.sh` | refused unless `--omp-enable packages` (`skill` and `plugin` go to the proxy's allow-list as well) |
| `/collab`, `/share`, `omp stream`, `omp clip` | `my.omp.sh` (relay and viewer), `live.omp.sh` | refused unless `--omp-enable collab` (`stream` and `clip` need it as well); `collab.autoStart` is off |
| web search, a URL read | keyless services and search pages (DuckDuckGo, Startpage, Ecosia, Mojeek, Google, Exa's MCP, Parallel, Keenable, Perplexity, Jina, Firecrawl); `providers.webKeyless` is on by default | `providers.webKeyless` off in the layer; the hosts open only with `--omp-enable web-search`, otherwise the proxy asks or refuses like any host |
| the eval tool, a browser tab | a managed JavaScript package environment from npm (`eval.autoProvision`), Chrome for Testing from `storage.googleapis.com`, an engine of its own | `eval.autoProvision` off unless `packages`; the downloads are a model's call and go through the proxy |
| a title for the first message | a local tiny model: Transformers.js from npm and weights from Hugging Face at its first use | `PI_NO_TITLE=1`: no title |
| `omp stats` | a dashboard on `127.0.0.1` (no request out) | `--host` off the loopback refused |

An HTML export (`omp --export`, `/export`) names scripts on `stencil.so` that load when the file is opened in a browser, not
when omp writes it: nothing leaves the sandbox then.

The model catalog and the six lists are not telemetry (a GET of a public list with omp's User-Agent), but a sandbox
opens no host by itself: sandbox-ai's proxy refuses them quietly (the rules `omp-catalog-N`) unless
`--omp-enable model-catalog`, and not when the start opens the host itself (`--allow-host`, `--api-key`'s provider:
its model list is then wanted).

## Phone-home inventory (source of 19.2.1) and the switch of each

### Telemetry: always off, never switchable

| What omp can send | Where in the source | Default | How it is off here |
|---|---|---|---|
| Auto QA: tool-issue reports (`report_issue`: the tool's name, a description the model writes, an install id) POSTed to `qa.omp.sh/v1/grievances` after one consent question | `tools/report-tool-issue.ts`, `tools/settings.ts` (`dev.autoqa`, `dev.autoqaPush.*`, `dev.autoqaConsent`) | `dev.autoqa` on, asks once; `PI_AUTO_QA_PUSH=1` skips the question | `PI_AUTO_QA=0` (the setting's own variable, above every file: measured), `dev.autoqa: false` and `dev.autoqaConsent: denied` in the layer, `qa.omp.sh` refused by the proxy; `PI_AUTO_QA_PUSH`, `PI_AUTO_QA_PUSH_URL`, `PI_AUTO_QA_PUSH_TOKEN` refused by the guard; `omp grievances` refused |
| Spotlight: tool output sent to `cloud.stencil.so/v1/spotlight` for ranking | `spotlight/*`, `settings.ts` (`spotlight.experiment.enabled`) | off | `PI_SPOTLIGHT_EXPERIMENT=0`, the setting false in the layer, `cloud.stencil.so` refused, `STENCIL_SPOTLIGHT_URL` refused by the guard |
| OpenTelemetry export (traces, logs, metrics) to any `OTEL_*` endpoint | `telemetry-export.ts` | on, but only where an endpoint is set (also from `~/.omp/agent/.env`: read privately) | `telemetry.otlpExportEnabled: false` in the layer and `OTEL_SDK_DISABLED=true` (the guard's, for every agent: a live variable wins over the `.env` files: `$otelEnv`); the guard refuses an `OTEL_*` variable with another value |
| Bun's crash reporter (`bun.report`) | the runtime | on | `BUN_ENABLE_CRASH_REPORTING=0`, `bun.report` refused |
| omp's native crash handler | `crates/natives/src/crash_handler.rs` | on | nothing leaves: it writes a report into `~/.omp/logs` and stderr and uploads nothing (no network code in the crate) |
| The install id (`~/.omp/install-id`, a random UUID) | `dirs.ts`, `docs/install-id.md` | generated | sent only to a pi-native gateway, an auth broker or an OpenCode-style model list of a provider the user configures: with `--llm` or `--api-key` of a public API no gateway, no broker; `omp auth-broker` and `omp auth-gateway` are refused |
| Version check at start (`startup.checkUpdate`) and background self-update (`update.auto`) | `main.ts`, `cli/update-cli.ts` | check on, auto off | both false in the layer; `registry.npmjs.org/@oh-my-pi/pi-coding-agent/**` refused unless `--omp-enable updates` (a notice only) |
| Codex client version refresh (`registry.npmjs.org/@openai/codex/latest`, every six hours, in the background) | `catalog/src/wire/codex-version.ts` | on | `PI_AI_CODEX_CLIENT_VERSION=0.169.0` (the release's own pin; the variable also stops the refresh) |
| `providers.openai-codex.daybreak`: a request for OpenAI's cyber access programme on eligible accounts | `session/settings.ts` | on | false in the layer |
| Remote images and pages the model's text asks the terminal to show (`tui.renderEmbeds`, on: a request out that the model's output decides) | `modes/settings.ts`, `system-prompt.ts` | on | off in the layer |
| Marketplace update check at start (`marketplace.autoUpdate`) | `extensibility/plugins/marketplace-auto-update.ts` | notify | off in the layer unless `packages` |

`omp stats` (a local server on `127.0.0.1`), the in-process shell, the daemon broker for shared LSP and MCP servers
(local processes) and the memory backends (`memory.backend` is off; Hindsight, if configured, is a server the user
names) open nothing of their own.

The variables sandbox-ai sets in every start and the image sets as `ENV`: `PI_AUTO_QA`, `PI_SPOTLIGHT_EXPERIMENT`,
`BUN_ENABLE_CRASH_REPORTING`, `PI_CONFIG_FILES` (the layer), `PI_NO_TITLE`, `PI_AI_CODEX_CLIENT_VERSION`. The telemetry
guard (sandbox/telemetry_guard.py) is imported first by `dist/cli.js` (its own file for Bun: Bun drops the query of a
file URL), so whatever starts omp - the launcher, a shell, `bun .../cli.js`, another agent - has them pinned and
refuses what would switch one on: `PI_AUTO_QA=1`, `PI_AUTO_QA_PUSH*`, `STENCIL_SPOTLIGHT_URL`, another `PI_CONFIG_FILES`,
an `OTEL_*` endpoint, a `--config` overlay (it would load after the layer and win over it).

## sandbox-ai's settings layer

omp resolves a setting from, highest first: the variable the setting declares, runtime overrides, config overlays
(`PI_CONFIG_FILES`, then `--config`), the project's settings, the user's `config.yml`, the default (measured with
`omp config get`). The layer (`/etc/omp/sandbox-ai.yml`, a JSON document, which is YAML; the image holds the baseline,
the launcher mounts the start's own read-only) is an overlay, so no project file and no `config.yml` of the agent can
undo it. With `--llm` it also sets every model role (`default`, `smol`, `slow`, `plan`, `commit`, `tiny`, `memory`,
`task`) to the server's model and the waits of a server of your own, and turns omp's setup wizard off
(`startup.setupWizard`: in a HOME that has not run it, the interactive omp otherwise opens on "Sign in to your
providers", 19.2.1 and 19.4.7 alike; 0.2.89).

## What the features turn on

| Feature | Opens | What it does |
|---|---|---|
| `model-catalog` | `catalog.stencil.so` and the six model lists | omp's model catalog and the public model lists of providers that need no key |
| `updates` | `registry.npmjs.org` | the version check, a notice only |
| `packages` | `registry.npmjs.org`, `github.com`, `codeload.github.com`, `api.github.com`, `raw.githubusercontent.com`, `skills.omp.sh` | `omp plugin`, `omp install`, `omp skill`, marketplaces, the eval tool's managed environment |
| `web-search` | the hosts of the keyless search and reading services | `providers.webKeyless` on |
| `collab` | `my.omp.sh`, `live.omp.sh` | `/collab`, `/share`, `omp join`, `omp stream`, `omp clip` |

No feature touches a telemetry setting, variable or host (a test keeps it so).

## The in-process shell and the sandbox's rules

omp's `bash` tool runs a shell engine of its own (`crates/shell`) with ported coreutils (`crates/builtins`: `cat`,
`cp`, `rm`, `sed`, `rg`, `fd`, `rsync` with a TCP transport, `perl`, `jq`, `tar`, ...) in the omp process; `git`, `curl`,
`ssh` and any other program are started as external programs. Nothing in sandbox-ai relies on spotting a real binary
in `/bin` for a guard: the filesystem is the container's mounts, the network is the pod's firewall and the connection
proxy (so a built-in `rsync` over TCP or `perl`'s sockets meet the same rules as a program would), pushes are checked
by the proxy (the push check on `git-receive-pack` requests) and by the git hook of the global configuration for
the real `git`, which omp starts. The rules for omp's own tools (a ruleset's `tool` rules and the kits' approved
hooks) hold through sandbox-ai's extension on omp's `tool_call` event for every tool, `bash` included (measured: a
denied call returns the rule's reason to the model, an allowed one is recorded).

## Go / No-Go

Go. oh-my-pi runs in a sandbox as `sandbox-ai omp`: the release built from a locked npm install and a locked Bun, its
telemetry always off by variables, a read-only settings layer, the guard and the proxy; its updater, its catalog
and model-list downloads, plugin installs, web search and live sharing closed and each switched on again with
`--omp-enable FEATURE` and only its own hosts. `--llm` writes its `models.yml`, `--mcp` goes through sandbox-ai's plugin,
the rules and the loop guard through sandbox-ai's extension. Open: the image build and a live run on a host with
Podman, a login helper (`sandbox-ai login omp`: omp keeps its logins in a database, `agent.db`), and Windows-only
and macOS-only parts of omp (not in the image).

## Update to 19.4.7 (2026-12-21)

| | |
|---|---|
| Version | `19.4.7`: npm `@oh-my-pi/pi-coding-agent@19.4.7` (and its `@oh-my-pi/*` packages at 19.4.7), published 2026-12-06 20:42 UTC, the newest release at least 14 days old (19.4.8 of 2026-12-07 and the 19.5+ line are younger) |
| Commit | `b9b6b55799bc495990d761c4c5f9cd8043e12f9d` (`git ls-remote`: `refs/tags/v19.4.7`) |
| Package | integrity `sha512-eYCPDbR9rFRKHgstKXygjjAJvCGWTb8aJL0ekh6OWAwvlD5/dVOttnSTOR2m2+TN1n9rmTMipB0j4xAH4NAXpg==`; the command still `dist/cli.js` (ES module), `engines.bun >=1.4.4` |
| Bun | unchanged: 1.4.5 (Bun 1.5.0 of 2026-12-18 is younger than 14 days) |
| Lock | `scripts/agent_npm_lock.py omp` with `--before=2026-12-07` |

What changed for sandbox-ai (packages/coding-agent/CHANGELOG.md 19.3.0 to 19.4.7; the sources' settings ids, variables
and hosts of every `@oh-my-pi` package compared with 19.2.1's):
- Telemetry: the same switches - `dev.autoqa` (`PI_AUTO_QA`), `dev.autoqaPush.*`, `spotlight.experiment.*`
  (`PI_SPOTLIGHT_*`, `STENCIL_SPOTLIGHT_URL`), `telemetry.otlpExportEnabled`; no new telemetry host. Every key of
  sandbox-ai's settings layer (LAYER) still exists.
- New settings with network use, all model or provider features and none telemetry: `speech.cloud` (off),
  `providers.openaiExternalWebAccess` (OpenAI's own web search for OpenAI models, on), `usage.refreshInterval` (the
  providers' usage, 5 min). New provider hosts (Kimi, Verda, Arkane Cloud, Refuseless) open only with `--allow-host`.
- The built-in tool names are unchanged for the rules (bash, read, write, edit, glob, grep, find, web_search, task,
  todo). Breaking changes upstream that sandbox-ai does not use: `/slow status` removed, RPC `switch_session` takes
  `sessionId`.
- Not verified here: the image build and a start (no Podman in this sandbox): `tests/test_omp_live.py` on a host with Podman (not in CI's `agents-live` matrix).
