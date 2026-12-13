# Design: cloud model providers for `--llm` (OpenRouter, Mistral, Melious)

Status: built in 0.2.72 (branch work/0.2.72). The user's request (2026-12-07): "Wie stark ist unser OpenRouter-Support?
Unser Support fuer Mistral online und https://melious.ai? Bitte genau pruefen und einbauen - wir brauchen in-depth
support."

The code: `sandbox/cloud_providers.py` (presets, the per-agent matrix, listing readers, the credit rule),
`sandbox/llm.py` (`llm add --provider`, `llm providers`, `llm models`, `llm check`, the notes of a start),
`sandbox/runtime.py` (the proxy: credits used up, the cost the providers report, the budgets), tests in
`tests/test_cloud_providers.py` (recorded answers and fake servers; no network).

## 1. Provider facts

Researched 2026-12-07 from the providers' documentation (openrouter.ai/docs, docs.mistral.ai/api, melious.ai/docs).
What no document says is marked **open** (it needs a real key; section 6).

| | OpenRouter | Mistral (La Plateforme) | Melious (Melious AI GmbH) |
|---|---|---|---|
| OpenAI Chat Completions | `https://openrouter.ai/api/v1/chat/completions` | native `https://api.mistral.ai/v1/chat/completions`; a dedicated OpenAI-compatible endpoint (public preview) `https://api.mistral.ai/openai/v1` | `https://api.melious.ai/v1/chat/completions` |
| OpenAI Responses (Codex) | beta, `/api/v1/responses` | not known to exist (Mistral has its own Conversations API) - **open** | not documented - **open** |
| Anthropic Messages (Claude Code) | `https://openrouter.ai/api` (no `/v1`; the client adds `/v1/messages`); Claude Code: `ANTHROPIC_BASE_URL`, key as `ANTHROPIC_AUTH_TOKEN` (Bearer), `ANTHROPIC_API_KEY` empty; documented for Anthropic's models, other models are not supported through it | none: Claude Code works with Mistral through the connection proxy's API translation (0.2.78) | `https://api.melious.ai` (no `/v1`), same key |
| Key | `Authorization: Bearer`, keys `sk-or-v1-...` | `Authorization: Bearer` | `Authorization: Bearer` (`x-api-key` also), keys `sk-mel-...` |
| Models | `GET /api/v1/models`: `context_length`, `architecture` (modalities), `pricing` (USD per token as text), `top_provider.max_completion_tokens`, `supported_parameters` (`tools`, `reasoning` ...); `GET /api/v1/key`: the key's limit and use | `GET /v1/models`: `max_context_length`, `capabilities` (`completion_chat`, `function_calling`, `vision`, `completion_fim` ...) | `GET /v1/models?include_meta=true`: metadata (field names **open**) |
| Cost in answers | `usage.cost` when the request has `usage: {include: true}` | none | `billing_cost` and `environment_impact` in the response |
| Credits used up | HTTP **402** | - | HTTP **429** with error type `billing_error` (a plain 429 is a rate limit) |
| Known incompatibilities | none known for OpenAI clients | the native API: tool-call ids of 9 alphanumeric characters, OpenAI parameters it rejects | - |
| Data | routes each request to one of many model providers; depends on that provider and your OpenRouter privacy settings | French company; the processing location is in its terms | EU inference of open-weight models |
| Attribution headers | optional `HTTP-Referer`, `X-Title` | - | - |

## 2. Audit: what worked before, what is wrong, what was built

"Before" is 0.2.71 (the docstring's way: `llm add NAME -k openai-compatible -u URL -s SECRET -m MODEL [-a]`).
Where each agent's URL comes from: `llm.agent_url(endpoint, api)` - the stored URL's root (a trailing `/v1` is dropped
when it is stored) plus `/v1` for the OpenAI APIs, the root for Anthropic's. For the three providers that is exactly
right by construction: OpenRouter's root is `https://openrouter.ai/api` (a path prefix the proxy matches), Melious'
`https://api.melious.ai`, Mistral's `https://api.mistral.ai`. The key header is a Bearer token for every agent (Claude
Code: the placeholder in `ANTHROPIC_AUTH_TOKEN`), and the proxy swaps the placeholder only at the endpoint's own
host and below its prefix (`runtime.llm_head`).

### 2.1 Per agent and provider

| Agent (API) | OpenRouter before | after | Mistral before | after | Melious before | after |
|---|---|---|---|---|---|---|
| claude (Messages) | worked only if added with `-a`; without it refused as "no Anthropic API" although OpenRouter has it; no word on non-Anthropic models | works as added by the preset or by hand (the host says it has the API); a start with a model that is not `anthropic/...` notes that OpenRouter does not support it through this API; **default tools stay `core`** (`--llm-tools all` is yours: WebSearch and other server tools are no use at these providers) | refused with the generic text for servers without the API | refused with the reason (Mistral has no Messages API) and the way out: an OpenAI-speaking agent, an Anthropic-compatible provider, "OpenRouter's Mistral models are not usable with Claude Code either" | worked only with `-a` | as OpenRouter's, no note needed |
| codex (Responses) | worked in principle (OpenRouter's beta), no word | a start notes that the API is a beta there; `llm check --agent codex` probes `/v1/responses` | no check: the start failed at its first request (404) | start note that Mistral is not known to offer the API; the probe of `llm check --agent codex` is the truth | no check | start note (not documented); probe |
| opencode, opencode2 | `@ai-sdk/openai-compatible`, `baseURL .../api/v1` | same; context window, tool calling, vision and prices now known from the listing | same URL `.../v1`; the context window was not read (`max_context_length`); embedding models were offered as chat models | context read; models without chat (`completion_chat: false`) are not offered; `vision` known | same URL; no metadata | metadata read (`include_meta`) |
| goose, qwen, dsh, nanobot, openhands, letta, pi | Chat Completions at `.../api/v1` | same | as above | as above | as above | as above |
| hermes | its own `openrouter` provider with an `sk-or-v1-` placeholder (Hermes ignores an OpenRouter key without the prefix) | unchanged | provider `custom` at `.../v1` | unchanged | `custom` | unchanged |

Mistral's two base URLs: the preset uses the native `https://api.mistral.ai/v1` for every OpenAI-speaking agent. It
is the documented, stable API, its `/models` listing is the one with capabilities, and no request adaptation layer
exists for `--llm` beyond the sampling parameters and, since review B (section 2.3), Mistral's own field names and
9-character tool-call ids (`runtime.llm_provider_fields`). Its known incompatibilities (parameters the API does not
take besides those) are **open** until a real key shows how each agent fares. The OpenAI-compatible endpoint is one flag away:
`llm add NAME --provider mistral --url https://api.mistral.ai/openai/v1` (the agents then get
`https://api.mistral.ai/openai/v1`; `llm models` may not list there - name the model yourself).

### 2.2 Money and errors

| | before | after |
|---|---|---|
| Spend host map (`runtime.SPEND_HOSTS`) | `openrouter.ai`, `api.mistral.ai`; Melious missing | + `api.melious.ai` |
| Secret guard (`secret_guard.ENV_HOSTS`) | `OPENROUTER_API_KEY`, `MISTRAL_API_KEY`; Melious missing | + `MELIOUS_API_KEY` -> `api.melious.ai` |
| Cost of a request | priced by the price table, which has none of these models; under a budget every request was counted at the table's highest price (USD 20 in / 120 out per million tokens) | OpenRouter's `usage.cost` and Melious' `billing_cost` count as they are (`spend_reported`; the log line says `"reported": true`); under a budget every OpenRouter request asks for it (`usage.include`); Mistral without a reported cost stays at the fallback |
| Stream usage under a budget | `stream_options.include_usage` added to every streamed chat request | the same, except for Mistral (its streams carry the usage; an option its API may not know is not risked) |
| Credits used up | the agent got OpenRouter's 402 as it came, or Melious' 429 - which agents treat as a rate limit and retry | the proxy answers HTTP 402 (never retried) in the API's own error shape: "sandbox-ai: the credits at OpenRouter are used up or too low for this request (HTTP 402 from the provider; a request whose max_tokens costs more than the key has left gets the same status): add credits or raise the key's limit (openrouter.ai/settings/credits) or ask for fewer tokens, then go on - the request was not repeated. OpenRouter says: ..."; the connection log has `llm_credits`; a Melious 429 of another type passes as it came; the loop guard's "rejected" layer does not count it |
| `llm check` | reachability, key, listing, API probes | + whether the model has tool calling (the coding agents work through tool calls) and chat, its context, output and prices, the agent's note, OpenRouter's key limit (`GET /api/v1/key`) |

### 2.3 Review B (0.2.72): what reached the agents

| Found | Fix |
|---|---|
| A freshly added endpoint remembers no window and a cloud provider has no per-model call, so the first start told the agent **no window for its own model** (the other models got theirs from the listing it read) | `start_context` takes the window of the listing read at the start when the record has none |
| OpenCode asks for up to 32768 tokens per answer, Claude Code 32000 of a model it does not know, whatever the model may give (OpenRouter: `top_provider.max_completion_tokens`, 8192 for claude-3.5-haiku) | the listed limit is a ceiling in the relay (`max_tokens` preset of the model, under yours) and OpenCode's `limit.output` |
| Claude Code knows only IDs that start with `claude-`; OpenRouter's are `anthropic/claude-sonnet-4.5` (a vendor and dots), which the old test (`"claude"` anywhere) took as known, so it assumed a window of its own | the window variables are set for every ID that does not start with `claude-` |
| Mistral's Chat Completions has `random_seed` and `max_tokens` (it refuses `seed` and `max_completion_tokens` as unknown fields) | the relay renames them for Mistral (`llm set --param seed=`, and an agent's own) |
| Mistral refuses a tool call id that is not 9 letters and digits (a session begun at another model, a harness that makes its own `call_...`) | the relay gives such ids 9 characters of their SHA-256 (base 36), in the call and in the tool's answer, the same in every request |
| The model profiles (local-model research) set `max_tokens` 8192-16384 to keep a slow local server from generating for minutes; at a cloud provider that only cuts a long file in two | at OpenRouter, Mistral and Melious a profile's sampling applies, its answer ceiling does not (`llm.profile_params`); the listing's own limit does |
| `--llm-models all` at OpenRouter: hundreds of models, a third without tool calling, image generators among them; the Codex profiles are cut at 100 | image generators are never offered; OpenRouter's and Mistral's tool-capable models come first, so the cut and the pickers keep the ones that can work |

## 3. Decisions

1. **Presets, not a new kind.** `--provider` fills an ordinary `openai-compatible` endpoint (kind, URL, `anthropic`, key
   secret). The store has no new field: the provider is known by the URL's host (`cloud_providers.provider_of`), so an
   endpoint added the old way is the provider's too, and `llm list/show --json` has `"provider"`.
2. **No identifying headers.** sandbox-ai's own requests carry `User-Agent: sandbox-ai`, `Accept` and the key, nothing
   else. `HTTP-Referer` and `X-Title` are not sent (a test keeps it so). An agent may send its own application
   attribution (Hermes and Goose at OpenRouter); that names the product, not the user, and is the agent's - the
   proxy leaves it.
3. **Refuse only what cannot work.** Since 0.2.78 Claude Code at Mistral (no Messages API) is no longer refused: the connection proxy translates (llm.translation); with `--translate never` it is refused with the reason; everything
   uncertain (Codex's Responses API, a non-Anthropic model through OpenRouter's Messages API) is a note at the start and
   a probe in `llm check`: what a provider offers may change.
4. **The provider's own cost counts.** The bill is the truth: a reported cost replaces the price table's guess, only for
   a provider that reports it and only at its own host.
5. **402 for "credits used up", never 429.** Agents retry a 429; Melious' billing error is answered as 402.
6. **Default tools stay `core` for Claude Code** with these providers: the trimming is not only for small local models -
   Claude Code's server-side tools (WebSearch ...) have no counterpart at them.

## 4. Data and privacy

- **OpenRouter** routes each request to one of many model providers (the model's name says the family, not the place it
  runs); what happens to prompts depends on that provider and on your OpenRouter privacy settings
  (openrouter.ai/settings/privacy). No residency is promised.
- **Mistral** is a French company; Mistral's own terms say where requests are processed and how long they are kept
  (not verified here).
- **Melious** says it runs open-weight models on EU infrastructure (its own statement, not verified here) and reports the environmental impact of each answer.
- For all three the key never enters the sandbox (a placeholder does); `llm providers`, `llm show` and `llm add` say
  this about the data in one line each.

## 5. CLI and JSON

```
sandbox-ai llm providers [--json]          # also: llm add --provider list
sandbox-ai llm add NAME --provider openrouter|mistral|melious [--api-key-secret SECRET] [--model MODEL] [--url URL]
sandbox-ai llm models NAME [--json]        # context, capabilities, max_output, price_in, price_out, chat
sandbox-ai llm check NAME --agent AGENT --model MODEL
sandbox-ai llm show|list NAME --json       # + "provider": "openrouter"|"mistral"|"melious"|null
```

`llm providers --json`: a list of `{id, label, kind, url, host, anthropic, anthropic_url, api_key_secret, key_prefix,
example_model, docs, data, credits_error: {status, type}, reports_cost, agents: {AGENT: {api: chat|responses|messages,
status: ok|note|no, note}}}`. `llm models --json` entries keep their fields and gain, where the listing says them:
`capabilities` (`tools`, `vision`, `reasoning`, `text`, `image`), `context`, `max_output` (tokens), `price_in` and
`price_out` (USD per million tokens; OpenRouter only), `chat: false` (a model that takes no chat completions).

## 6. Open: needs a real key

- Melious: the field names of `?include_meta=true` (context, tool calling, prices), the unit of `billing_cost`, whether
  `/v1/responses` exists (Codex), whether `usage` carries the cost too.
- Mistral: whether the native API takes `stream_options`, `parallel_tool_calls` and the other fields the agents send;
  how each agent fares with 9-character tool-call ids; whether `/openai/v1/models` lists. (Review B, 0.2.72: Mistral's
  Chat Completions has `random_seed` and `max_tokens` where OpenAI's has `seed` and `max_completion_tokens`; the relay
  renames both for Mistral - `runtime.LLM_PROVIDER_FIELDS` - so `llm set --param seed=` and an agent that sends either
  OpenAI name reach it in Mistral's. That the API refuses an unknown field (HTTP 422) is from its documentation and
  other gateways' behaviour, not seen with a key.)
- OpenRouter: whether `usage.cost` arrives without `usage.include` (the proxy asks under a budget either way); the
  Responses API's tool-call behaviour with Codex.

## 7. App and web interface

Built on top of 0.2.72's CLI (the desktop app: `projects/sandbox-ai-app/sandbox_ai_app/llm_page.py`, `wizard_llm.py`;
the web interface: `sandbox/web/app.js`, `sandbox/webui.py`):

- **Add dialog / form**: a "Cloud provider" choice (none, OpenRouter, Mistral, Melious) reads `llm providers --json` on the
  chosen host once (an older sandbox-ai: "needs 0.2.72 or newer", web code `host-too-old`), fills kind, URL, Anthropic
  API and the key's secret name, shows the provider's data note and its per-agent table (ok / note / cannot, the note in
  the tooltip), and saves with `llm add NAME --provider P` plus only what differs from the preset (`--url`, the secret).
  The key typed goes through the existing secret flow (`secrets set`, standard input), never into an argv or the POST.
  Web: `GET /api/hosts/H/llm-providers`; `POST /llm` takes `provider` (kind and `anthropic` of the preset are not sent).
- **Lists**: a Provider column; the models table shows tool calling, vision, reasoning, context, output and prices; a
  model with `chat: false` is greyed (and never the default), one without tool calling (only judged for a provider's
  listing, whose capabilities are complete) is marked.
- **Model choice** (Board, start form): a model without tool calling is marked in its label and tooltip; an agent a
  provider cannot serve (Claude Code at Mistral) is greyed with the provider's own reason (`agents.claude.note`, read
  with `llm providers` by `SandboxAI.host_llm_servers`).
- **Credits used up**: the activity record of the proxy's connection log carries `llm_credits` (`activity.py` passes it
  through, and says "credits used up at PROVIDER" in the summary); the app's Connections page shows the row as
  "credits used up" in the warning colour and a notice above the table naming each provider; the web's Activity page
  shows the same notice. A desktop-notification kind in `safeguards.py` would be the next step (open).
