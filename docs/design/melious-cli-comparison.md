# The Melious CLI compared with sandbox-ai's Melious preset

Decision (user, 2026-12-12): no Melious CLI as a launcher in sandbox-ai; compare what it writes for each of its five coding
agents with what `sandbox-ai ... --llm NAME` (a server added with `llm add NAME --provider melious`) gives the same agent,
and adopt what is clearly better. Read on 2026-12-12 from the public pages of melious.ai/docs/cli (launch, tools,
configuration, reference) and melious.ai/docs/integrations (Claude Code, Codex, OpenCode, Pi, Mistral Vibe), and from
Melious' public model listing (`GET https://api.melious.ai/v1/models?include_meta=true`, a request without any key). The
CLI itself is not public (the install script and binary come from cdn.melious.ai; no source repository), so this is its
documentation, not its code. No request carrying a key was sent; nothing here was checked against Melious with a key.

sandbox-ai's side: `sandbox/cloud_providers.py` (the preset: URL, Anthropic root, key secret `MELIOUS_API_KEY`, prefix
`sk-mel-`, the listing's metadata), `sandbox/llm.py` (what each agent is given for a server), `tests/test_cloud_providers.py`.
Melious' CLI has three model tiers (main, secondary, lightweight; defaults at the time of reading `glm-5.2`, `minimax-m3`,
`deepseek-v4-flash`, changed remotely by Melious) and a routing preset (`balanced`, `speed`, `price`, `eco`, appended to the
model id as a flavor); sandbox-ai has one model per start (`--llm NAME:MODEL`) and names no model of its own.

## The same

| What | Melious CLI | sandbox-ai |
|---|---|---|
| OpenAI base URL | `https://api.melious.ai/v1` | the same (`cloud_providers.PROVIDERS["melious"]["url"]`) |
| Anthropic base URL (Claude Code) | `https://api.melious.ai`, no `/v1` | the same (`anthropic_url`) |
| Key | `sk-mel-...` in `MELIOUS_API_KEY`, only in the variable the agent reads | the secret `MELIOUS_API_KEY` stays outside; the agent sees a placeholder and the proxy puts the key on the wire, only for `api.melious.ai` |
| Claude Code's variables | `ANTHROPIC_AUTH_TOKEN` (the key), `ANTHROPIC_API_KEY` empty, `ANTHROPIC_MODEL`, the opus/sonnet/haiku slots, `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` | the same names, the placeholder as token; every slot is the one model |
| OpenCode | a generated `opencode.json`: Melious the only enabled provider, main model and `small_model`, the models of the live `/v1/models` with their limits | `--no-provider-defaults` (`enabled_providers`), `model` and `small_model` the start's model, the server's models with `limit.context` and `limit.output` from the listing |
| Codex's context window | `model_context_window` from `_meta.context_length` | the start's window (the listing's, or your `num_ctx`) |
| Pi's telemetry and version check | `PI_TELEMETRY=0`, `PI_SKIP_VERSION_CHECK=1` | `PI_TELEMETRY=0` and `PI_OFFLINE=1` (which stops the version check and every other automatic request), pinned by the guard |
| Vibe's provider | `[[providers]]` `melious`, `api_style = "openai"`, `backend = "generic"`, `api_key_env_var = "MELIOUS_API_KEY"` | the same shape as variables (`VIBE_PROVIDERS`), the key variable `SANDBOX_AI_LLM_KEY` holding the placeholder |

## Adopted

| What | Why | Where, test |
|---|---|---|
| Claude Code: `ANTHROPIC_SMALL_FAST_MODEL` is the start's model, as the other slots | The CLI pins it; it is the name older Claude Code releases read for background and agent-spawn calls. Unset, those calls go to whatever the server maps to haiku (on Melious its default for the tier, not the model of the run: another model, another price). sandbox-ai pinned every other slot, this one was the gap | `llm.claude_environment`; `tests/test_melious_cli_comparison.py::test_claude_code_gets_every_slot_the_model_pinned_small_fast_model_too` |
| A Melious model id with a routing flavor (`gpt-oss-120b:eco`, `:speed`, `:price`) is the plain model for everything the listing knows: its context window, its answer limit, `llm check`'s "is listed" | Melious documents the flavor as a suffix of the model id; the listing holds the plain ids only. `--llm mel:gpt-oss-120b:eco` already worked (the id is sent as typed), but the agent was told no window (Melious' own Pi page warns of the numbers a flavored id borrows) and `llm check` said "not listed" | `llm.listed_name`, `ROUTING_FLAVORS`; `test_listed_name_strips_a_melious_routing_flavor_and_only_there`, `test_a_flavored_model_is_told_the_window_of_the_plain_one` |

## Claude Code

| Setting | Melious CLI | sandbox-ai | Verdict |
|---|---|---|---|
| `ANTHROPIC_SMALL_FAST_MODEL` | the lightweight model | now the start's model | Adopted |
| `API_TIMEOUT_MS` | `3000000` (50 minutes) | not set; for a server of yours `CLAUDE_STREAM_IDLE_TIMEOUT_MS` and `CLAUDE_STREAM_FIRST_BYTE_TIMEOUT_MS` (`agent_wait`: 3600 s), which sandbox-ai's local-model research measured against a silent prefill | Not adopted: a guess for Melious' own models, where sandbox-ai's waits come from measured runs. A start that wants it: `--env API_TIMEOUT_MS=3000000` |
| Three tiers (`opus` main, `sonnet` secondary, `haiku` lightweight) | three models | one model in every slot (`CLAUDE_CODE_SUBAGENT_MODEL` too) | Not adopted: one model per start is sandbox-ai's rule (`--llm NAME:MODEL`; a second model is another agent's or a later start's); the Melious CLI's secondary falls back to the main model where unset anyway |
| The Messages endpoint | native (`/v1/messages`, no `billing_cost` or `environment_impact` in its answers) | native too (`anthropic: true`) | Same. The spend meter reads `billing_cost` of Chat Completions answers (`SPEND_REPORTING`), which this path never carries: a Claude Code run at Melious is metered by tokens only |
| Extended thinking, `xhigh` and `max` folded to `high` except on `glm-5.3` and `glm-5.3-flash` | Melious says so (its docs) | sandbox-ai's `--effort` list per model (`sandbox-ai models`) | Nothing to adopt: the server folds, the agent's level is sent as asked |

## Codex

| Setting | Melious CLI | sandbox-ai | Verdict |
|---|---|---|---|
| The provider | `--config` overrides: a provider `melious`, `base_url = https://api.melious.ai/v1`, `env_key = MELIOUS_API_KEY`, `wire_api = "responses"`, `--model` the main model; no file | a profile file in the HOME (`~/.codex/sandbox-ai-llm.config.toml`), `base_url` the same, `env_key` the placeholder's variable, `wire_api = "responses"` | Same effect; sandbox-ai keeps its own profile so that Codex's own config stays and the placeholder never names Melious' variable |
| Where Responses requests go | Melious' own `/v1/responses` ("designed for Codex CLI": stateless, `store` always false, no `billing_cost`) | the connection proxy translates them to Chat Completions (the preset says Melious has no Responses API: `responses: false`), which keeps `billing_cost` for the spend meter | Not adopted: the native route needs a live check with a key before it is the default (`sandbox-ai llm check NAME --agent codex` probes `/v1/responses` and remembers the answer; `llm set NAME --translate never` uses it), and the translation keeps the cost in the meter. The preset's statement "no Responses API" is out of date as a fact about Melious and stays as the reason for the default; see the open item below |
| Routing flavor suffix | `MODEL:speed`, `:price`, `:eco` | accepted as typed; now read as the plain model for the listing | Adopted (above) |

## OpenCode

| Setting | Melious CLI | sandbox-ai | Verdict |
|---|---|---|---|
| Config | generated `opencode.json` under `~/.melious/tool-configs/opencode/`, `OPENCODE_CONFIG` names it | `~/.config/opencode/sandbox-ai-llm.json` (OpenCode 2: read-only `/etc/opencode2`), `OPENCODE_CONFIG` | Same |
| A project's own config redirecting the key | `OPENCODE_CONFIG_CONTENT` overlay pins the base URL and key reference | not needed: the proxy swaps the placeholder only on a request to the server's host (and path prefix), so a redirected request carries nothing | Not adopted |
| Models | the live `/v1/models` | the listing read at the start (`offer_names`), limited to `--llm-models` | Same |

## Pi

| Setting | Melious CLI | sandbox-ai | Verdict |
|---|---|---|---|
| Provider entry | `models.json`: `api: openai-completions`, `baseUrl`, `apiKey: "$MELIOUS_API_KEY"`, per model `contextWindow`, `maxTokens`, `reasoning` | sandbox-ai's extension registers the provider (`api: openai-completions`, placeholder key, `contextWindow` when known, `reasoning: false`) | Same shape |
| `compat.supportsDeveloperRole: false` | set (Melious rejects the `developer` role: `Invalid role 'developer'`) | not set | Not adopted, open: not measured here whether Pi 1.4.0 sends the `developer` role for a model registered with `reasoning: false` (sandbox-ai's own Pi runs use servers that take either role), nor whether its provider entry takes `compat` (Melious' page documents it for `models.json` of Pi 0.84.1, which is not read in Pi 1.4.0's source here). Melious rejects the role, so this is the thing to check with a key: a Pi run at Melious that fails with `Invalid role 'developer'` |
| `maxTokens` per model | the context window (`maxTokens: 203000`) | not set (Pi's own default, 16384 per answer) | Not adopted: Pi takes `maxTokens` out of the window, so the CLI's value would leave no room; sandbox-ai's relay caps answers with `max_tokens` from the model profile where one exists |
| `PI_CODING_AGENT_DIR` a directory of its own | yes (`~/.melious/tool-configs/pi/`) | no: the extension is read-only at `/etc/pi`, Pi's HOME is the sandbox's | Not applicable |
| Model flavor `melious/glm-5.1:eco` | works with a warning and borrows the first entry's numbers | the flavored id gets the plain model's window (above) | Adopted |

## Mistral Vibe

| Setting | Melious CLI | sandbox-ai | Verdict |
|---|---|---|---|
| Where the config lives | a generated `config.toml` in its own directory, found through `VIBE_HOME` (Vibe's whole home moves there) | variables of the environment layer (`VIBE_PROVIDERS`, `VIBE_MODELS`, `VIBE_ACTIVE_MODEL`); the HOME's `~/.vibe` stays the user's | Not adopted: a `VIBE_HOME` of its own would move sessions, trust, history and skills out of the sandbox's HOME; the environment layer is above the user's and the project's files without it (docs/VIBE_REVIEW.md) |
| `temperature = 0.2` on the model | set | not set (Vibe's own default, 1.0) | Not adopted: 0.2 is Melious' choice for its own models; sandbox-ai's sampling parameters are the relay's (`llm set NAME --param temperature=0.2`, a model profile's), which override what any agent sends on the wire for every server. A start that wants it: `--llm-param temperature=0.2` |
| `max_context_length` | not set in the documented config | the real window when known | sandbox-ai is ahead |
| Telemetry | "Melious sets nothing for Vibe": its own policy applies | always off (variables, the guard, the proxy) | sandbox-ai is ahead |
| One model only | the main model | the start's model | Same |

## Open

- Melious now documents a stateless `/v1/responses` for Codex. If a live check with a key (`llm check NAME --agent codex`) shows it
  works with sandbox-ai's Codex profile, `cloud_providers.PROVIDERS["melious"]["responses"]` can become true; the cost of those runs
  would then come from the usage block only (the Responses answers carry no `billing_cost`).
- Melious' model defaults and their remote changes are the CLI's; sandbox-ai's example model for the preset (`gpt-oss-120b`) is in
  the listing today.
- Nothing of Melious' environment-impact numbers (`environment_impact`) is read from the Messages and Responses answers (they have
  none); the Chat Completions ones are already in the traffic log.
