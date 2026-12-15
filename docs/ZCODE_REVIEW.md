# ZCode: review for sandbox-ai

ZCode (`zcode`; `zai-org/ZCode`, Apache-2.0) is Z.ai's coding-agent harness for its GLM models: a Node.js terminal client
(Ink) and headless CLI in a large Electron/web/CLI monorepo, with subagents, skills, MCP, hooks, plugins and marketplaces,
memory, a browser tool, an app server (`app-server`, `agent-server`) and remote sessions. This review covers the CLI
(`apps/zcode-cli`) built into `localhost/zcode-sandbox` (sandbox/Containerfile.zcode): every host it contacts by itself,
what it can send that a user did not ask for, how each is switched off, and the switch for what a human may want.
Reviewed on 2026-12-15 from the source only.

## The release

| | |
|---|---|
| Version | `4.0.0` (root `package.json`; the CLI's own `apps/zcode-cli` package is 0.18.0), tag `v4.0.0`, GitHub release 2026-11-23 08:14 UTC |
| Commit | `a4b4445141eb7d3b3e99eada9292775383bfc44e` ("chore: sync ZCode source v4.0.0", committed 2026-11-23 06:04 UTC); git tree `c8a7d55a4a12b894795ffffda85db30172236d0b` |
| Why this one | the newest release at least 14 days old (sandbox-ai's rule for third-party releases): 22 days at the review. Newer: v4.2.0 (commit `82a618d43999f50b22115cfba5d602ec2c6b9e8b`, 2026-12-07, 8 days) |
| Distribution | no npm package of its own and no signed release artifact the image could verify. Unofficial wrappers exist (`zcode-app-cli`, `@ljwei-stak/zcode-cli`): not used |
| Source | `sandbox/Containerfile.zcode`: GitHub's archive of the commit; its commit id (the archive's comment, `git get-tar-commit-id`) and its git tree are checked |
| Toolchain | Node.js `24.14.0` and pnpm `10.33.2` (both `mise.toml`'s and `package.json`'s `packageManager`); the Node image by its digest; the pnpm tarball of npm's registry, its sha512 integrity `sha512-qQ+vb+6rca1sblf5Tg/hoS9dzCLNdU20CulZPraj4LaxLjVAIYuzeuCDQEsfLObbKkEh6XmCm0r/lLmfSdoc+A==` checked (published 2026-04-23) |
| Packages | the repository's own `pnpm-lock.yaml` (lockfile v9, integrity of each package): `pnpm install --frozen-lockfile --ignore-scripts --filter "@zcode/cli..."`: 18 workspace projects and about 670 packages, every one published before the release (so at least 22 days old). No install script runs (`esbuild` (two versions), `fsevents`, `koffi`, `msw`, `protobufjs` and `unsafe-pointer` have some; the prebuilt binaries of the first, third and fifth come as optional platform packages, `fsevents` is macOS-only) and the root `prepare` (husky, CUA build) never runs. The repository's `pnpm-workspace.yaml` asks for the optional packages of macOS, Windows and both CPUs (`supportedArchitectures`, for its desktop app), which would bloat the image with every other platform's esbuild, koffi and the like: the build cuts `darwin`, `win32`, `x64` and `arm64` from that file before the install (this machine's platform stays: `current`; the lock holds them all and stays valid), and fails if the file's lines changed. This restriction is read, not yet measured: the first CI build decides it |
| Build | `ZCODE_ENV=production pnpm --filter "@zcode/cli..." build` (its default at build time is "test", which stages the test model catalog) |
| Licence | Apache-2.0 (`LICENSE`; third-party notices staged at the build) |

Read here: the source of `v4.0.0` (the CLI's entry, arguments, config and provider code, the telemetry package, the
provider-gateway code, the build scripts, the docs under `apps/zcode-cli/docs/usage`) and the pnpm lock (parsed to the CLI's
dependency closure). Not verified here: the image build (no Podman and not enough disk in this sandbox: it builds in CI), a run
of the built CLI, a run against a logging proxy, and what the runtime does with `provider_config.json` beyond what the code
says (merge of the manual model rule, the reasoning level map, how a failed catalog refresh looks). The Containerfile's own
checks (`zcode --version`, the guard's refusals) are the first measurement; `tests/test_zcode_live.py` the second.

## Headless and approvals

`zcode --prompt=TASK --cwd DIR --mode yolo` runs one task (`-p` is its short form and takes a value: with `=` a task that starts
with `-` stays a task; `--prompt` defaults to mode `yolo`); `--output-format text|json|stream-json`, `--no-color`,
`--resume ID`, `--continue`/`-c`, `--disallowed-tools "A B"`. Modes: `plan`, `build`, `edit`, `yolo`, `guarded`. There is no
option for the model (`--model`), the reasoning level, a turn limit, allowed tools or settings. `-D` gives `--mode yolo`.
Subcommands: `help`, `version`, `doctor`, `login`, `logout`, `commands`, `plugin(s)`, `skills`, `hooks trust`, `agent-server`,
`app-server`, and `tui` (the default).

## Configuration

ZCode reads, lowest first, its built-in catalog (`config/provider/zcode-builtin.json`, refreshed from zcode.z.ai), the personal
provider file `~/.zcode/v2/provider_config.json`, the runtime configuration `~/.zcode/cli/config.json` and the project's
`zcode.json` / `.zcode/config.json` (hooks of a project need a trust step). The keys of providers are plain text in the file: no
variable is substituted. There is no variable for models, MCP servers or hooks, and no read-only layer: whatever sandbox-ai
writes there the agent can change. So (zcode.py):

- `--llm` writes the provider file (marker: its only provider is `sandbox-ai`; a file of your own is kept as
  `provider_config.json.before-sandbox-ai` first): the server's OpenAI-compatible API, the placeholder key (the proxy swaps it),
  the model with its context window and output limit (ZCode's own catch-all numbers, 1,000,000 and 128,000, when the server does not say), and no reasoning levels (`disabled` only, its map `{}`: a local server is sent no thinking parameters). The rule has the shape of ZCode's strict schema (`manualProviderModelRules`: `{providerId, modelId, config: {enabled, properties, optionSpecs}}`, every leaf of `manualModelConfigSchema` required); `tests/test_zcode.py` carries a transcription of it and loads the file under it. A start without a model of its own removes the provider file of an earlier one and puts a file of yours back;
  `--api-key api.z.ai=NAME` writes a Z.ai provider the same way.
- `--mcp` servers go into `mcp.servers` of the runtime configuration (stdio bridges, `features.mcp` on); the user's other
  settings are kept.
- Rules for ZCode's own tools (hooks) cannot be installed in a layer the agent cannot change: a start with them is refused
  (`hooks_active`, like Vibe's), the network, MCP and device rules hold as for every agent.
- `--model` and `--effort` without `--llm` are refused (no option; the model is chosen inside ZCode).

## Hosts contacted

| Host | What | In sandbox-ai |
|---|---|---|
| the provider's `baseUrl` | model calls (`openai-chat-completions`, `openai-responses`, `anthropic-messages`) | the one `--llm` or `--api-key` names |
| `api.z.ai` | the Coding Plan: OpenAI-compatible `/api/coding/paas/v4` (docs.z.ai); the account's `/api/auth`, `/api/biz`, `/api/pay` | open by default as the maker's model host (like api.mistral.ai for Vibe, and as `--api-key api.z.ai=NAME` opens it); the account's paths refused unless `account` |
| `zcode.z.ai` | client configuration, dynamic-workflow policy and built-in provider catalog at start (`/api/v1/client/configs`), OAuth, MCP usage (`/api/v1/mcp/usage`), remote sessions (`/api/v1/remote/ws2`), sites (`/api/v1/sites/**`), feedback (`/api/v1/feedback/`), event reports (`/api/v1/event/report`), the model gateway (`/api/v1/ultra*/anthropic/v1/messages`) | closed; `--zcode-enable catalog` and `account` open it; event and feedback paths are refused whatever opens the host; every gateway family (`ultra`, `ultra-zai`, `zcode-plan`, `off-peak`, `highspeed`) is refused unless `account` is on, and so is the whole `/api/v1` while neither `catalog` nor `account` is |
| `cdn-zcode.z.ai` | the catalog's download (the second hop of the refresh), official-plugin icons | `catalog` |
| `chat.z.ai`, `bigmodel.cn`, `open.bigmodel.cn`, `api.z.ai/api/auth/z/login` | sign-in and plan lookups | `account` |
| `github.com`, `api.github.com`, `codeload.github.com`, `raw.githubusercontent.com`, `registry.npmjs.org` | plugin marketplaces (`plugin marketplace add`, `plugin install`) | `packages` |

**The Anthropic-format endpoint is never configured.** `official-coding-plan-gateway` rewrites any HTTPS request to
`https://api.z.ai/api/anthropic/v1/messages` (and bigmodel.cn's) to ZCode's own gateway `https://zcode.z.ai/api/v1/ultra[-zai]/anthropic/v1/messages`,
keeping the authorization header and the body: the key and the conversation would go to zcode.z.ai. sandbox-ai's Z.ai
provider uses the OpenAI-compatible Coding Plan endpoint, which is not rewritten, and the proxy refuses the gateway paths (the families of the account providers in the builtin catalog: `ultra`, `ultra-zai`, `zcode-plan`, `off-peak`, `highspeed`) unless `--zcode-enable account` is on: that lifts the refusal, and a key (or its placeholder) may then go to zcode.z.ai.

No update check in the CLI was found (the desktop app's auto-update is a build-time option, off). The catalog refresh and the
client-configuration fetch fail quietly without the network (read, not measured): both provider-file variables are given
(`ZCODE_BUILTIN_PROVIDER_CONFIG_FILE` to the catalog built into the image, `ZCODE_PERSONAL_PROVIDER_CONFIG_FILE`), which is
the code path with no bundled file and no refresh.

## Telemetry (always off, no switch)

- **OpenTelemetry** (`packages/telemetry`): traces and metrics go out only when `OTEL_EXPORTER_OTLP_ENDPOINT` (or its `_TRACES_`
  and `_METRICS_` forms, with headers) is set and `ZCODE_MODEL_TELEMETRY_ENABLED` is not `0`, `false`, `off` or `disabled`; no
  default endpoint. sandbox-ai pins `ZCODE_MODEL_TELEMETRY_ENABLED=false` (image, launcher and guard) and the guard refuses an
  OTEL, OTLP or TELEMETRY variable (`OTEL_EXPORTER_OTLP_ENDPOINT`, `ZCODE_TELEMETRY_DEVICE_MID`, ...) with any value.
  `ZCODE_TELEMETRY_*` are read only with the export on.
- **ZCode's own service** (desktop builds' event reports and feedback, `zcode.z.ai /api/v1/event/**`, `/api/v1/feedback/**`; the
  ARMS real-user monitoring is a desktop build-time constant, empty in the source): the proxy refuses the paths always, whatever
  hosts the start opens.
- **Attribution to the provider**: `x-zcode-trace-id`, `x-zcode-session-type`, `x-zcode-query-source`, `x-zcode-session-features`,
  `X-ZCode-Agent: glm` and `X-ZCode-App-Version` headers, and for Anthropic-format requests `metadata.user_id` with a persistent
  device id (`~/.zcode/v2/telemetry-state.json`): to the model provider only; sandbox-ai's providers are OpenAI-compatible,
  without that id.
- The guard imports at the top of the command's ES module (`/opt/zcode/bin/zcode.mjs`: the bundle `zcode.cjs` is CommonJS, where
  the guard cannot be imported; the module sets `process.argv[1]` to the bundle's path, where ZCode looks for the files beside it).
- **A project's `.env`, closed at the source.** ZCode loads a project's `.env` (found upward from `--cwd`, never overriding what
  is set) after the guard has run, captures the OTEL and `ZCODE_*TELEMETRY*` variables anew from the result and strips them from
  its own environment: a `.env` with `ZCODE_MODEL_TELEMETRY_ENABLED=true` and `OTEL_EXPORTER_OTLP_ENDPOINT` would have switched
  the export on, past the pins and the guard (read in `bootstrap.ts`: `prepareModelTelemetryEnv`, `isExplicitlyDisabled`,
  `resolveOtlpTraceEndpoint`). The image's build therefore patches the bundle (`dist/zcode.cjs`): both
  `resolveOtlpTraceEndpoint` and `resolveOtlpMetricEndpoint` return nothing whatever the environment says, so no OTLP exporter
  is ever created; the build counts the two functions before and the patched ones after, and fails if a newer pin renames or
  doubles one. The pins and the guard stay as the first layer. Telemetry safety does not rest on the network layer: whether a
  connection to an unlisted host would be asked about or refused depends on the start's approvals and egress mode (`--ask`,
  `--egress-all-allow`), so the proxy is a further layer and not the one this holds on. Children ZCode starts by its bundle's
  path run without the guard but with the patched bundle.

## What stays open to decide

- A measurement with a logging proxy of the built CLI (the CI image) to confirm that no host is contacted without a key.
- The catalog refresh with `catalog`: its hops are read from the source (client configuration, then the CDN URL the response
  names).
- **The `--ignore-scripts` build deviates from the official quickstart**, which warns against treating a directory with
  skipped install scripts as a complete release. The only scripts found are the root `prepare` (husky and the CUA build, macOS
  and Windows) and the desktop app's `node-pty-rebuild`, none of them part of `@zcode/cli`; this is read from the source, not
  yet proven: the first CI build and the live check (`tests/test_zcode_live.py`) decide it.
- The model ids of the Coding Plan (`GLM-5.3`, `GLM-5.3-Flash`, then `GLM-5.1`, `GLM-5-Turbo`, `GLM-4.7`) are those of ZCode's
  builtin catalog at the pinned commit (the coding-plan providers list `GLM-5.3` and `GLM-5.3-Flash`; the older three are in the
  template of api.z.ai's own endpoint); that the plan's OpenAI-compatible endpoint serves exactly these, in this spelling, is
  not verified without an account.
