# Mistral Vibe: review for sandbox-ai

Mistral Vibe (`vibe`; `mistralai/mistral-vibe`, Apache-2.0, PyPI `mistral-vibe`) is Mistral AI's coding agent for the terminal.
Since 3.0 it is three programs in one wheel: a Rust terminal client (`vibe/_bin/vibe-rs`, 189 MB, started by the `vibe`
launcher script, which only `exec`s it), a Python app server (`vibe-app-server`, the agent's configuration, sessions, MCP,
skills, hooks and the connection to the models) and a Rust harness (`mistralai_vibe_local_harness/_native.abi3.so`, the
agent loop and its tools). It has subagents, worktrees, skills, hooks, plugins, MCP (stdio, HTTP, OAuth), sessions, a
programmatic mode (`vibe -p`), an ACP server for editors, voice input and a Mistral account (sign-in in the browser, plan,
budget, connectors, remote plugins, registry skills, an organisation's managed configuration). Its models are Mistral's API
(La Plateforme: `api.mistral.ai`) or any OpenAI-compatible server (providers and models in `config.toml`, which is what
`--llm` uses). This review covers the release built into `localhost/vibe-sandbox` (sandbox/Containerfile.vibe): every host
Vibe contacts by itself, what it can send that a user did not ask for, how each is switched off, and the switch for what a
human may want. Reviewed on 2026-12-12.

## The release

| | |
|---|---|
| Version | `3.1.5`: PyPI `mistral-vibe==3.1.5`, uploaded 2026-11-24 16:50 UTC; GitHub release `v3.1.5` 2026-11-24 16:19 UTC (not a prerelease); 18 days before the review |
| Commit | `fb7511a791f80516a57b06525707215b6a00ebd1` (tag `v3.1.5`, `mistralai/mistral-vibe`) |
| Why this one | the newest release at least 14 days old (sandbox-ai's rule for third-party releases). Newer: 3.2.0 (2026-12-01, 11 days), 3.2.1 (2026-12-03), 3.2.2 (2026-12-09), 3.2.3 (2026-12-11) |
| Files | the wheels `cp312-abi3-manylinux_2_28_x86_64` (`ff9237c3457ef74341fd99f1847649d769d976f3f93bba2a31f950369303e7ca`) and `..._aarch64` (`3d84b4e4c809fec8800c8d3f7bf677453f5fb5a729a7b5b83ceaef706f9945f2`, PyPI's hashes, both in the lock); the sdist (`b25ac4794a0c6da8a599d33407e9563c4c024a4be0744609e75910f8761ec28c`) holds the Python and Rust sources of the client and of the harness, which this review read |
| Dependencies | 95 requirements, every one an exact pin of the release's own metadata (`mistralai==3.5.0`, `mistralai-vibe-harness==0.1.22`, `mcp==2.3.0`, `pydantic==2.14.3`, `sentry-sdk==2.73.0`, OpenTelemetry 1.45.1 ...), each with the SHA-256 of every file PyPI has for it (`sandbox/Containerfile.vibe.lock`, made by `scripts/vibe_lock.py`: uv resolves with `--exclude-newer 2026-11-28`, wheels only, Linux x86_64 and aarch64 on CPython 3.14), so every file is at least 14 days old |
| Python | CPython 3.14 from uv's own builds (Vibe's documented one: its README says `uv tool install --python 3.14`; it needs a GIL build of 3.12 or later); Debian's `python3` stays sandbox-ai's |
| Install | `sandbox/Containerfile.vibe`: `uv pip install --require-hashes --no-deps --no-build` from the lock. Never `curl https://mistral.ai/vibe/install.sh \| bash`, never `uv tool install`, never `vibe update` (it runs the package manager), never an install script of Vibe's |
| Licence | Apache-2.0 (`mistral-vibe`: the client, the app server, the Rust terminal client). `mistralai-vibe-harness` (the harness' native module) is published under a licence PyPI lists as "Proprietary"; its source is in the sdist (`harness/`) |

Verified here: the dates and the commit (PyPI's JSON, `git ls-remote`), the lock (`uv pip compile --universal`, then `uv pip
install --dry-run --require-hashes --no-build` for `x86_64-manylinux_2_28` and `aarch64-manylinux_2_28` on 3.14: wheels for
every requirement), the install (the wheel and its pins in a venv, `vibe --version`: `vibe 3.1.5`), the source (the sdist: a
grep of every host, URL, variable, setting default and subcommand named below), and runs of the installed release against a
scripted OpenAI-compatible model on the loopback with every outgoing connection through a logging TLS proxy that answers
403 (interactive in a pty for 25 s and headless `vibe -p`; a Mistral key in the environment where a Mistral account's
traffic is measured, `--llm`'s variables where it is not), with upstream's defaults and with sandbox-ai's variables; the
telemetry guard on the real venv (a `.pth` in its site-packages: `VIBE_ENABLE_TELEMETRY=true` and `SENTRY_DSN` refused, the
client's `VIBE_CRASH_REPORT_DSN` dropped, a full headless run with the guard in place); the `--llm` provider and model, the
waits and an `--mcp` server as `VIBE_*` variables (the model's tools list, the MCP tool found through
`search_tool_functions`, the model's request carrying `--llm`'s key placeholder); the note skill (its name in the system
prompt of the model's request). Not verified here: the image build (no Podman in this sandbox: it builds in CI or on the
host), a start in a real sandbox with the connection proxy's own CA (Vibe's `truststore` and the Rust client's roots read
`SSL_CERT_FILE`, which the measurement set), a real model, Mistral's own API (no key), the account's sign-in and every
Mistral-side feature (connectors, remote plugins, registry skills, voice) beyond their first request.

## Hosts contacted by default (measured)

| Run | Upstream's defaults | sandbox-ai's variables |
|---|---|---|
| headless (`vibe -p`, fresh HOME, `--llm`'s variables, no Mistral key) | the model server, when the prompt is sent: nothing else | the same |
| interactive (the terminal client, 25 s, no Mistral key) | `pypi.org` (`GET /simple/mistral-vibe/`: the version check), the model server once a prompt is sent | nothing at all until a prompt is sent (then the model server) |
| interactive with a Mistral key (`MISTRAL_API_KEY`) | `chat.mistral.ai` (`GET /api/v1/code/managed-config`), `api.mistral.ai` (`GET /v1/connectors/bootstrap`, twice, `GET /v1/models/mistral-large-4-0`, `POST /v1/datalake/events` four times and again every few seconds, `GET /v1/users/me` twice, `GET /v1/model-catalog?surface=vibe-code`, `GET /v1/billing/subscription`, `GET /v1/billing/budget`), `console.mistral.ai` (`GET /api/vibe/whoami` twice), `experiments.mistral.services` (`POST /api/eval/sdk-...`), `pypi.org` | `chat.mistral.ai` (the managed config: refused), `api.mistral.ai` (`GET /v1/models/mistral-large-4-0`: the model's own lookup, it passes; `GET /v1/users/me`, `GET /v1/billing/...`: the account's, refused unless `--vibe-enable account`), `console.mistral.ai` (`whoami`: refused unless `account`); no events, no experiments, no catalog, no connector list, no PyPI |
| `vibe update`, `--check-upgrade`, the automatic update | the package manager (`uv tool upgrade`, `brew upgrade` or a PyPI poll) | refused: the install is read-only, a new Vibe is a new review, then `sandbox-ai build vibe`; `enable_auto_update` is off |
| `--setup`, the sign-in | `console.mistral.ai`, `auth.mistral.ai`, `chat.mistral.ai`; a key kept in `~/.vibe/.env` or the system keyring | `--setup` refused (a real key would lie in the sandbox's HOME: keys come with `--api-key` and stay with the proxy); the keyring is not read (`VIBE_TEST_DISABLE_KEYRING=1`); the sign-in's hosts open only with `--vibe-enable account` |
| Mistral's web search and connectors | `api.mistral.ai/v1/connectors/**` | off (`enable_connectors`) unless `--vibe-enable connectors` |
| remote plugins, registry skills (both experimental) | `chat.mistral.ai/api/v1/code/plugins`, `api.mistral.ai` | off (`experimental_enable_remote_plugins`, `experimental_enable_registry_skills`), never turned on by a feature |
| voice input and speech output | `wss://api.mistral.ai` (transcription), `api.mistral.ai` (speech) | off by default (`voice_mode_enabled`, `narrator_enabled`); a Mistral key would be needed |
| pull-request monitoring | `gh` and `glab` on the host's PATH (their own network) | unchanged: `gh` meets the proxy like any program |

Nothing of Mistral's account is contacted without a Mistral key: with `--llm` or without a key the usage events, the
experiments, the catalog, the connectors and the account lookups never start (measured: only the update check on PyPI
remained, and it is off). The measured request lists show that the usage events go to the model API's own host, so a
rule for the whole host is not possible; the proxy refuses the path (`/v1/datalake/**`).

## Phone-home inventory (source of 3.1.5) and the switch of each

### Telemetry: always off, never switchable

| What Vibe can send | Where in the source | Default | How it is off here |
|---|---|---|---|
| Usage events (session start and end, prompts' metadata, tool calls, the config's booleans, numbers and enums, model and token counts, a launch id), POSTed with the Mistral key to `api.mistral.ai/v1/datalake/events` | `vibe/core/telemetry/send.py` (`enable_telemetry`), the Rust client's events | on, with a Mistral key | `VIBE_ENABLE_TELEMETRY=false` (the environment layer is above the user's and the project's `config.toml`; a project or an agent profile can turn telemetry off, never on: `_telemetry_off_only.py`); `/v1/datalake/**` refused by the proxy; `VIBE_ENABLE_TELEMETRY=true` refused by the guard |
| Experiments: a GrowthBook evaluation (`POST experiments.mistral.services/api/eval/sdk-...`) that also switches features and the system prompt's behaviour | `vibe/core/experiments/` (`experiments.enable`, needs telemetry) | on, with telemetry | `VIBE_EXPERIMENTS__ENABLE=false`, the host refused, `VIBE_ENABLE_TELEMETRY=false` as well |
| OpenTelemetry traces to the Mistral telemetry endpoint or to `otel_endpoint` | `vibe/core/tracing.py` (`enable_otel`, needs telemetry) | off | `VIBE_ENABLE_OTEL=false` pinned; the guard refuses `VIBE_ENABLE_OTEL` with another value and every `OTEL_*` endpoint (`OTEL_SDK_DISABLED=true` for all agents) |
| Crash reports to Sentry (`o4507101628137472.ingest.de.sentry.io`): two DSNs are compiled into the wheel, the Rust client's and the Python app server's (injected at release time; the sdist has none), plus any DSN of `SENTRY_DSN` | `vibe/observability/sentry.py`, `vibe/cli-rust/src/observability/sentry.rs` (the config gate `crashReportsEnabled`: telemetry on, not self-hosted) | on, with telemetry | `enable_telemetry` false drops the client (`bind_decision`: `Drop`); the Sentry hosts refused by the proxy (`*.ingest.de.sentry.io`, `*.ingest.sentry.io`, `*.ingest.us.sentry.io`); `SENTRY_DSN` refused by the guard; `VIBE_CRASH_REPORT_DSN` (the DSN the client hands the app server it starts) dropped by the guard, not refused: the client sets it itself |
| An organisation's managed configuration (`GET chat.mistral.ai/api/v1/code/managed-config`): the top layer of Vibe's settings, which would win over every variable here, `enable_telemetry` included | `vibe/core/config/admin_config.py`, `layers/admin.py` | fetched with a Mistral account | refused by the proxy (`vibe-never-managed-config`), also with `--vibe-enable account`; the other layers' order is measured below |

The configuration layers, lowest first (`default_orchestrator.py`): the schema's defaults, the model catalog, GrowthBook,
the user's `~/.vibe/config.toml`, the project's `.vibe/config.toml`, the `VIBE_*` environment, runtime overrides, an agent
profile, the enforced admin configuration. The variables beat the files that an agent or a project can write; an agent
profile (`.vibe/agents/NAME.toml`, the user's or the project's) cannot turn telemetry on either, so only the managed
configuration is above them, and it never arrives.

The variables sandbox-ai sets in every start and the image sets as `ENV`: `VIBE_ENABLE_TELEMETRY`, `VIBE_ENABLE_OTEL`,
`VIBE_EXPERIMENTS__ENABLE` (the telemetry ones, which the guard pins in every Python process of Vibe's venv),
`VIBE_ENABLE_UPDATE_CHECKS`, `VIBE_ENABLE_AUTO_UPDATE`, `VIBE_ENABLE_MODEL_CATALOG`, `VIBE_ENABLE_CONNECTORS`,
`VIBE_EXPERIMENTAL_ENABLE_REMOTE_PLUGINS`, `VIBE_EXPERIMENTAL_ENABLE_REGISTRY_SKILLS` and `VIBE_TEST_DISABLE_KEYRING` (the
launcher's: a feature sets its own to `true`). The telemetry guard (sandbox/telemetry_guard.py) is a `.pth` in the venv's
site-packages, so every Python process of Vibe's - the `vibe` command before it becomes the terminal client, the app server
the client starts, a script run with that Python - has them pinned and refuses what would switch one on: the three
variables with any other value, `SENTRY_DSN`, an `OTEL_*` endpoint, a variable named for telemetry or tracing. The Rust
client itself (`vibe-rs`) is started by the `vibe` script; an agent that runs `vibe-rs` directly has the container's
variables all the same, and its app server is guarded.

### Not telemetry, but a request nobody asked for

| What | Where | How it is off here |
|---|---|---|
| The version check (`GET pypi.org/simple/mistral-vibe/`, in the background at each interactive start) and the automatic update | `vibe/cli-rust/src/update_notifier/`, `enable_update_checks`, `enable_auto_update` | both off; `pypi.org/simple/mistral-vibe/**` refused unless `--vibe-enable updates` (a notice only); `vibe update` and `--check-upgrade` refused |
| The model catalog (`GET api.mistral.ai/v1/model-catalog?surface=vibe-code`, cached per account) | `vibe/core/model_catalog/` (`enable_model_catalog`) | off; the path refused unless `--vibe-enable model-catalog` |
| The connector list (`GET api.mistral.ai/v1/connectors/bootstrap`) | `vibe/app_server/connector_catalog.py` (`enable_connectors`) | off; the path refused unless `--vibe-enable connectors` |
| The account: `GET api.mistral.ai/v1/users/me`, `GET console.mistral.ai/api/vibe/whoami`, `/v1/billing/subscription`, `/v1/billing/budget`, the plan, the sign-in | `vibe/core/identity.py`, `vibe/setup/auth/whoami.py`, `vibe/app_server/_billing.py` | not switchable by a setting; refused by the proxy unless `--vibe-enable account` (Vibe goes on without the answers: they fail open) |
| Remote plugins and registry skills (experimental) | `vibe/core/plugins/remote.py`, `vibe/core/skills/registry/` | off by default and pinned off |
| The system keyring (a dbus read for a stored key) | `vibe/utils/keyring.py` | `VIBE_TEST_DISABLE_KEYRING=1` (upstream's switch for its tests; no secret service in a sandbox) |
| Web fetch (`web_fetch`): a URL the model asks for | `vibe/core/tools/builtins/web_fetch.py` | the model's call, through the proxy like any program: the allow-list and the human's questions decide |
| Voice (microphone, transcription, speech) | `vibe/cli/voice_manager`, `transcribe`, `tts` | off by default; needs a Mistral key and a microphone |
| The terminal client's ACP and app-server sockets | `vibe-acp`, `vibe-app-server` | stdio only (no listening port); the image links `vibe` and `vibe-app-server` only |

## What the features turn on

| Feature | Opens | What it does |
|---|---|---|
| `model-catalog` | nothing (`api.mistral.ai` is the provider's host) | `VIBE_ENABLE_MODEL_CATALOG=true`, `/v1/model-catalog/**` no longer refused |
| `updates` | `pypi.org` | `VIBE_ENABLE_UPDATE_CHECKS=true`: the version check, a notice only |
| `account` | `console.mistral.ai`, `auth.mistral.ai`, `chat.mistral.ai` | the sign-in, the plan and budget lookups (`/v1/users/**`, `/v1/billing/**` no longer refused) |
| `connectors` | nothing | `VIBE_ENABLE_CONNECTORS=true`, `/v1/connectors/**` no longer refused: Mistral's web search |

No feature touches a telemetry setting, variable, host or path (a test keeps it so).

## The sandbox's rules and Vibe's own tools

Vibe has no sandbox of its own (no Landlock, bubblewrap or Seatbelt in 3.1.5): sandbox-ai is the boundary. Its default
approval policy is `accept-edits` (it asks before running commands); `-D` starts it with `--auto-approve` (`--yolo`), and a
helper's one task (`vibe --prompt=...`, headless) with it too. Its tools are `bash`, `read_file`, `write_file`, `edit`,
`grep`, `todo`, `skill`, `wait`, `task` (subagents), `run_typescript` and `search_tool_functions` (which finds the MCP
tools: `mcp_NAME.TOOL`), `web_fetch` and `web_search` (Mistral's connector). All run in Vibe's own processes inside the
container: the filesystem is the container's mounts, the network is the pod's firewall and the connection proxy, pushes are
checked by the proxy and by the git hook of the global configuration.

Rules for Vibe's own tools (a ruleset's `tool` rules, the mode `paranoid`) cannot be enforced yet, and a start with them is
refused (`vibe.check`), as for nanobot and OpenHands: Vibe has `PRE_TOOL` and `POST_TOOL` hooks, but it reads them from
`~/.vibe/hooks.toml`, the project's `.vibe/hooks.toml` and plugins, which the agent can write, so a start cannot install a
layer the agent cannot undo (omp's extension and Pi's are code Vibe does not have a place for; the managed configuration, the
only layer above the user's files, is the one sandbox-ai refuses). Open: an enforced layer, if Mistral adds one, or a hook
set mounted read-only that Vibe is made to prefer (a measurement to make with the next release). The network, MCP and device
rules hold as for every agent.

## `--llm`, `--mcp`, kits and the note

- **`--llm`:** a provider `sandbox-ai` (`VIBE_PROVIDERS`: the server's `/v1` URL, `api_style` openai, backend generic, the key
  from the variable `SANDBOX_AI_LLM_KEY`, which holds the placeholder the proxy swaps), the model under the alias
  `sandbox-ai` with its real context window (`VIBE_MODELS`, `VIBE_ACTIVE_MODEL`), `VIBE_ENABLE_BUILTIN_MODELS=false` (only
  that model), and the waits of a server of your own (`VIBE_API_TIMEOUT`, `VIBE_API_STREAM_IDLE_TIMEOUT`). No file is written
  into the sandbox's HOME: your own `config.toml` stays as it is, below the variables. Measured with a scripted server: the
  provider's request carries `Authorization: Bearer` with the placeholder, 10 tools, `stream: true`.
- **`--mcp`:** `VIBE_MCP_SERVERS`, each server a stdio server (`transport = "stdio"`) that runs the launcher's bridge, named
  `sandbox_ai_NAME`; Vibe finds its tools through `search_tool_functions` (measured: `mcp_sandbox_ai_probe.ping`).
- **Kits:** skills in `~/.agents/skills` (read-only; Vibe lists a skill's name and description in its system prompt and loads
  the rest when the model asks), memory in `~/.vibe/AGENTS.md` (its user-level instructions, in the system prompt of every
  session), no kit hooks (`kits.NO_HOOKS`).
- **The note:** the run's network note (Tor or a VPN), the line that names `/sandbox/session/INTRO.md` and `--llm`'s loop
  guard text come as the skill `sandbox-ai-run` beside the kits' (Vibe has no always-loaded kind of skill, and no
  `--append-system-prompt` for its terminal client: `--system-prompt-file` is for headless runs); its description tells the
  model to read it first. The loop guard's turn limit has no interactive counterpart in Vibe (`--max-turns` is headless only).
- **Sessions:** `~/.vibe/logs/session/unified/` (JSON chunks; `--continue` is its last session in the folder).
- **Trust:** a project's `.vibe/`, `AGENTS.md` and skills are read only in a folder Vibe trusts (`trusted_folders.toml`,
  asked at the first interactive start; headless runs read none of it). sandbox-ai passes no `--trust`.

## Go / No-Go

Go. Mistral Vibe runs in a sandbox as `sandbox-ai vibe`: the release built from a hash-locked wheel install on uv's CPython
3.14, its telemetry always off by variables above every file it or a project can write, the guard and the proxy; its
updater, its catalog, connector list and account lookups closed and each switched on again with `--vibe-enable FEATURE` and
only its own hosts. `--llm`, `--mcp` and the note reach it through variables and a skill, no file of the user's is
replaced. Open: the image build and a live run on a host with Podman (the connection proxy's CA, Mistral's own API with a
key, an interactive session's first trust question), the rules for its own tools (above), Vibe's sign-in inside a sandbox (a
browser outside it) and `sandbox-ai login vibe`, the Windows- and macOS-only parts of Vibe (not in the image).

## Update to 3.2.1 (2026-12-21)

| | |
|---|---|
| Version | `3.2.1`: PyPI `mistral-vibe==3.2.1`, uploaded 2026-12-03 16:01 UTC (GitHub release the same day), the newest release at least 14 days old (3.2.2 of 2026-12-09 and later are younger) |
| Commit | `0634fdb8368ad71b1f52597c2ad82339f5163d87` (`refs/tags/v3.2.1`) |
| Wheels | x86_64 `598075329fb76c4218cb4b101a1a60f238dc38e55ee3f671dbf4c868c2b29c22`, aarch64 `a74562a4fc56cf289903791d9dce88cfc82d64e9224bd4dc3c7324e9792364ab` |
| Lock | `scripts/vibe_lock.py` with the cutoff 2026-12-07: `mistralai-vibe-harness` 0.1.33, `agent-client-protocol` 1.0.0, new `mistralai-otel-observability` 0.5.2, `filelock`, `tomlkit` (in place of `tomli-w`) |

What changed for sandbox-ai (CHANGELOG of 3.2.0 and 3.2.1; the source's variables and hosts compared with 3.1.5's):
- Telemetry switches unchanged: `enable_telemetry` (still only turned off by a project or profile, `_telemetry_off_only.py`),
  `enable_otel` (traces still need both, `vibe/core/tracing.py`; the path `/telemetry` and the datalake path as before),
  `experiments.enable` (`VIBE_EXPERIMENTS__ENABLE`), Sentry's DSN variables. The new dependency
  `mistralai-otel-observability` (span redaction and an OTLP exporter to `api.mistral.ai/telemetry`) runs only when
  traces are on, which sandbox-ai never allows.
- The settings sandbox-ai pins (`enable_update_checks`, `enable_auto_update`, `enable_model_catalog`, `enable_connectors`,
  `experimental_enable_remote_plugins`, `experimental_enable_registry_skills`) are all still in `vibe_schema.py`.
- The agent profile (`display_name`, `description`, `system_prompt_id`) and the prompts folder are read as before; the
  built-in `lean` agent is gone (sandbox-ai never named it). Hooks are still read only from `hooks.toml` of the user and
  the project and from plugins.
- New and not changed by sandbox-ai: smart approve's approval timeout (`approval_timeout_seconds`, smart approve only;
  sandbox-ai's default is Vibe's accept-edits), usage hints (`enable_user_hints`), the built-in `herdr` plugin (off).
- Not verified here: the image build and a start (no Podman in this sandbox): `tests/test_vibe_live.py` on a host with Podman (not in CI's `agents-live` matrix).
