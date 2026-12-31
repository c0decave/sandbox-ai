# LLM servers

[Deutsch](de/llm.md) · [Guide index](README.md) · [README](../../README.md)

Local and remote LLM servers for the agents: registering, using and tuning them.

**Contents of this page**

- [LLM servers: local and remote](#llm-servers-local-and-remote)
  - [OpenRouter, Mistral and Melious](#openrouter-mistral-and-melious)
  - [OpenCode with a server in your LAN, without registering it](#opencode-with-a-server-in-your-lan-without-registering-it)

**At a glance**

- **Any server:** Ollama, LM Studio, llama.cpp, vLLM or any OpenAI-compatible one, on this machine, in your LAN or on the internet; every agent can use it.
- **Register once:** `sandbox-ai llm add NAME --kind KIND --url URL`; its key stays in `sandbox-ai secrets`.
- **Check:** `sandbox-ai llm check NAME` tests address, TLS, key and model; `sandbox-ai llm models NAME` lists what it serves.
- **A model Ollama has not:** `sandbox-ai llm load NAME MODEL` asks on a terminal and pulls it on the server; `--pull` does it unasked. `llm add` offers its check right away.
- **Use:** `sandbox-ai codex --llm NAME:MODEL`; the agent gets a placeholder instead of the key, and only that server's address is opened.

## LLM servers: local and remote

Every agent can work with a model on your own server instead of the cloud:
**Ollama**, **LM Studio**, the **llama.cpp** server (`llama-server`), **vLLM**
or any other **OpenAI-compatible** server (a LiteLLM gateway, for one), on
this machine, in your LAN, behind a VPN or on the internet. Register it once
by name; its key stays in `sandbox-ai secrets`. Which local model to take for
which agent, and the settings each pair needs, measured: [docs/LOCAL_MODELS.md](../../docs/LOCAL_MODELS.md)
and the [cheat sheet](../../docs/LOCAL_MODELS_CHEATSHEET.md); a start applies them itself
(*Model × harness profiles* below).

```bash
sandbox-ai secrets set GPU_KEY            # the server's API key, if it has one
sandbox-ai llm add gpu --kind vllm --url https://gpu.example.org:8443 --api-key-secret GPU_KEY
sandbox-ai llm models gpu                 # what it serves now (size, loaded)
sandbox-ai llm check gpu --agent codex    # address, TLS, key, model, the API Codex needs
sandbox-ai llm status gpu                 # what it has loaded and uses now (KV cache, requests)
sandbox-ai codex --llm gpu:Qwen/Qwen3-Coder-30B --no-provider-defaults
```

`--llm NAME[:MODEL]` opens exactly that server's address and port, configures
the agent for it and hands the agent a **placeholder instead of the key**.
Without `:MODEL` the start uses the endpoint's model (`llm add --model`) or
the only one the server listed. The server's **other models** can be chosen in
the agent, that model staying the default: the start lists them at the server
(`--llm-models all`, the default; `--llm-models MODEL,MODEL` offers only those,
and the proxy refuses requests for the others - LM Studio's unload, which names
an instance, only for an instance of an offered model: `MODEL` or `MODEL:2`, ...;
one with an identifier of its own is unloaded on the host) and puts them into OpenCode
(`/models`), Qwen Code (`/model`) and DSH (its web UI); Hermes, Goose and
Claude Code switch with their own `/model` (Goose and Claude Code: `/model
MODEL-ID`); Codex gets a profile per model (`codex --profile
sandbox-ai-llm-SLUG`, since its `/model` offers only its own catalog); Pi,
oh-my-pi, Mistral Vibe, ZCode, Letta Code, nanobot and OpenHands are given only the start's model (the start
says so when `--llm-models` names others). The
proxy takes requests for any model of that server (never another server),
each with that model's parameters, and the LLM traffic log names the model. A
model the server has not loaded is loaded by its first request, which waits for
it (LM Studio JIT, Ollama on request). `--llm NAME:MODEL,MODEL...` names the
models itself: the first is the agent's. With `--no-provider-defaults` the agent
reaches nothing but the server (and what other options allow). The agent's
cloud login is not copied in (`--copy-auth` still does), and `--llm` takes the
place of `--local-config`. The wizard's **Local models only** (for every
agent) offers the registered servers, or adds one: by its address (IP:PORT and
a name), or found with `sandbox-ai llm detect` on this host's loopback and the
addresses you name (Ollama, LM Studio, llama.cpp, vLLM on their usual ports: one
read-only GET of the model list each, short timeouts, no proxy, never a range of
addresses); it lists the server's models (sortable by name, size or load state),
writes `--llm NAME:MODEL[,MODEL...]` with `--no-provider-defaults`, and
registers a server it added when it writes the file. Its further options ask
for API keys that stay out of the sandbox (`--api-key`). A project file may
name a server too, and an administrator's policy can forbid `--llm` or confine it
with `allow_within`/`allow_hosts` like any other destination.

| Agent | API | What sandbox-ai writes | Servers with that API |
|---|---|---|---|
| OpenCode | Chat Completions (`/v1/chat/completions`) | `~/.config/opencode/sandbox-ai-llm.json` (provider `llm-NAME` through `@ai-sdk/openai-compatible`, every model the server listed) and `OPENCODE_CONFIG` | all of them |
| OpenCode 2 | Chat Completions (`/v1/chat/completions`) | the same file, read-only at `/etc/opencode2/sandbox-ai-llm.json` (`OPENCODE_CONFIG`), the model in `OPENCODE_CONFIG_CONTENT` | all of them |
| Codex | Responses (`/v1/responses`; Codex dropped `wire_api = "chat"` in 0.95.0) | `~/.codex/sandbox-ai-llm.config.toml` (provider `llm-NAME`, `wire_api = "responses"`, `env_key` with the placeholder; update check, analytics, metrics, plugin sync and the hosted web search off), started with `--profile sandbox-ai-llm` (Codex 0.134 or later) | Ollama 0.13.3, LM Studio 0.3.29, llama.cpp b7793 (b9161 for Codex's tool types), vLLM 0.10.0 (streamed tool calls 0.18.0); any other server through the API translation |
| Claude Code | Anthropic Messages (`/v1/messages`) | `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN` (the placeholder), `ANTHROPIC_MODEL` and the Opus/Sonnet/Haiku/subagent model variables, `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`, the context window as `CLAUDE_CODE_MAX_CONTEXT_TOKENS`, `CLAUDE_CODE_AUTO_COMPACT_WINDOW` and `CLAUDE_CODE_MAX_OUTPUT_TOKENS` (when known), `ENABLE_TOOL_SEARCH=false` (the MCP servers' tools offered as they are, not behind its ToolSearch tool, which local models rarely use); `skipWebFetchPreflight` in its settings | Ollama 0.14.0, LM Studio 0.4.1, llama.cpp b7187, vLLM 0.11.1 (and later); another server only with `llm add --anthropic`; otherwise through the API translation |

**Context window.** Local models are in neither Codex's nor OpenCode's
catalog, so the start tells them the model's context window as the server
reports it: `model_context_window` in Codex's profile, `limit.context` and
`limit.output` (a quarter of the window, at most 32768 tokens) per model in
OpenCode's configuration. vLLM reports `max_model_len`, llama.cpp a slot's
`n_ctx` (`/props`), LM Studio a loaded instance's `context_length` (else
`max_context_length`). Ollama serves the agents' requests with the window it
loads the model with, whatever they are told: its OpenAI-compatible API takes
no `num_ctx` (nor does the start send one), and a longer prompt is cut without
a word. So every agent is told that window, not the model's own maximum (131072
for many, while Ollama loads with 4096 by default): a loaded model's
`context_length` (`/api/ps`), else the Modelfile's `num_ctx` (`/api/show`),
else the start loads the model as the agent's first request would (the server's
`OLLAMA_CONTEXT_LENGTH`, which its API does not report) and reads `/api/ps` -
it says so, and says when that lowers the window, with the fix
(`OLLAMA_CONTEXT_LENGTH` on the server, `PARAMETER num_ctx` in a Modelfile, or
`sandbox-ai llm load NAME MODEL --context TOKENS` before the start). Your
`num_ctx` and a model profile's count only when they are smaller; the server's
other models the agent offers are not loaded and are told at most that default
window. `sandbox-ai llm models NAME` remembers what the listing says
(vLLM, LM Studio) for later starts; otherwise the start asks the server (a few
seconds at most; not for a server behind its VPN). A server that does not say
leaves the agents' own guess.

Claude Code knows the windows of Anthropic's models only; for any other model
it warns `Model "M" isn't recognized · context assumed to be 1m tokens` and
would compact the conversation only at that window, long after a local
model's window has overflowed (the server then refuses the request or cuts the
conversation). The start tells it the real window as
`CLAUDE_CODE_MAX_CONTEXT_TOKENS` and `CLAUDE_CODE_AUTO_COMPACT_WINDOW` (told
no window, Claude Code 2.1.322 compacted at about 164k tokens of a model loaded
with 131,072; with them at about 88k) and the longest answer as
`CLAUDE_CODE_MAX_OUTPUT_TOKENS` (a quarter of the window, at most 32768, or the
`max_tokens` parameter), so the warning goes away and Claude Code compacts in
time. Without a known window the start says so and how to set it (`sandbox-ai
llm set NAME --model MODEL --param num_ctx=TOKENS`); a window under 50k tokens
gets a warning, since Claude Code's own instructions and tools take about 25k.
Your own `--env` of any of these variables wins.

Claude Code speaks the Anthropic Messages API: the four servers above offer
it (the version numbers are where each introduced it), another server only with
`--anthropic` (a LiteLLM gateway, for one). Without it Claude Code works through
the API translation below; `sandbox-ai llm check NAME --agent AGENT` asks the
server itself (an empty request, nothing is generated).

**API translation (Claude Code and Codex on any server).** Claude Code speaks the Anthropic Messages API and Codex
the OpenAI Responses API; many servers have Chat Completions only (Mistral, a plain OpenAI-compatible gateway).
For such a server the connection proxy translates, both ways, so every agent works with every server:

- **Automatic:** the native API where the server has it (Ollama, LM Studio, llama.cpp, vLLM; OpenRouter and Melious
  for Claude Code; OpenRouter and OpenAI for Codex), translation where it has not. `sandbox-ai llm providers` and
  `llm show` say "via translation"; `llm check NAME --agent claude|codex` says which it is. A server that cannot be
  told by its kind (a LiteLLM gateway with `/v1/responses`): `llm check NAME` probes both APIs and remembers what it
  found (`llm show`: "APIs its last check found"), so `auto` uses the server's own API where it has it.
- **Force it:** `llm add NAME --translate always|never|auto` (or `llm set NAME --translate ...`), or per start
  `--llm-translate always|never|auto`. `always`: also where the server has the API (its own works badly); `never`:
  the agent speaks the server's own API only (Claude Code and Codex then meet the server's own refusal where it lacks
  their API: the start says so in one line and goes on).
- **What is translated:** system prompts, text, images, tool calls and their results (parallel calls too),
  `tool_choice`, `max_tokens`, sampling, stop sequences, a thinking budget (to a model whose listing says it reasons),
  freeform tools of Codex (`apply_patch`), `previous_response_id` (the last conversations are kept for the run); the
  answers streamed as the agent's own events (text, thinking, tool arguments as they arrive), with usage (cached
  tokens counted apart) and the finish reason; errors in the agent's own shape with the server's status - a
  context overflow as `prompt is too long` / `context_length_exceeded`, so the agent compacts; Claude Code's token
  count (`/v1/messages/count_tokens`) as an estimate.
- **What the server cannot do is said, never dropped silently:** `llm check` and a start print what the listing says a
  model lacks (no tool calls, no images, no reasoning); the agent runs all the same. A request that needs it gets an
  HTTP 400 in the agent's own API's error shape: an image for a model that reads none, a PDF, a request that forces
  one of Anthropic's own server tools. Left out on purpose, and listed in the traffic log (`upstream`): an earlier
  turn's thinking blocks, cache controls, metadata, the tools only Anthropic's or OpenAI's own API runs (web search,
  Codex's built-in web search and shell tools).
- **The rest keeps working:** the placeholder key swap, the loop guard, the sampling parameters and spend, the limits
  headers, the Response pane; the LLM traffic log records the agent's request and the Chat Completions request that
  went out (`upstream`), and the server's answer beside the agent's.

**Which agent works with which server.** The matrix below is generated from the code (`llm.agent_matrix`; a test keeps
this table and the code the same). *works*: the server has the agent's API itself and the agent talks to it directly
(through the connection proxy); *translated*: it has not, and the proxy translates (above: `auto`; `llm check NAME --agent
AGENT` says which). Every other agent speaks Chat Completions, which every server here has.

<!-- llm-matrix:start -->
| Agent | Speaks | Ollama | LM Studio | llama.cpp | vLLM | OpenAI-compatible | + --anthropic | OpenAI | OpenRouter | Mistral | Melious |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Claude Code | Messages | works | works | works | works | translated | works | translated | works (a) | translated | works |
| Codex | Responses | works | works | works | works | translated | translated | works | works (b) | translated | translated |
| OpenCode | Chat Completions | works | works | works | works | works | works | works | works | works | works |
| OpenCode 2 | Chat Completions | works | works | works | works | works | works | works | works | works | works |
| Hermes | Chat Completions | works | works | works | works | works | works | works | works | works | works |
| DeepSeek Harness | Chat Completions | works | works | works | works | works | works | works | works | works | works |
| Qwen Code | Chat Completions | works | works | works | works | works | works | works | works | works | works |
| Goose | Chat Completions | works | works | works | works | works | works | works | works | works | works |
| OpenHands | Chat Completions | works | works | works | works | works | works | works | works | works | works |
| nanobot | Chat Completions | works | works | works | works | works | works | works | works | works | works |
| Letta Code | Chat Completions | works | works | works | works | works | works | works | works | works | works |
| Pi | Chat Completions | works | works | works | works | works | works | works | works | works | works |
| oh-my-pi | Chat Completions | works | works | works | works | works | works | works | works | works | works |
| Mistral Vibe | Chat Completions | works | works | works | works | works | works | works | works | works | works |
| ZCode | Chat Completions | works | works | works | works | works | works | works | works | works | works |

(a) OpenRouter's Anthropic-compatible API is documented for Anthropic's models (anthropic/...) only; a start with another model says so
(b) OpenRouter offers the Responses API as a beta
<!-- llm-matrix:end -->

- **Keys:** with no key, with `--api-key-secret` and with `--header-secret` the same for every agent: the agent holds the
  placeholder, the proxy swaps it for the key (Bearer, or `x-api-key` where the agent puts it there), drops it where the
  server has no key, and adds the header secrets. A server that wants its key in a header of its own (Anthropic's own
  API: `x-api-key`) gets it as `--header-secret x-api-key=SECRET`.
- **OpenAI's own API** (`https://api.openai.com/v1`, an endpoint added by hand): Codex speaks its Responses API directly;
  the agents of Chat Completions and the translation of Claude Code send `max_tokens`, which its o-series and gpt-5
  refuse, so the proxy renames it to `max_completion_tokens` for that host (and only there).
- **A base without `/v1`** (Gemini: `https://generativelanguage.googleapis.com/v1beta/openai`, a gateway with its own
  path): `llm add NAME --kind openai-compatible --url URL --no-v1`; the agents then get the URL as it is, the proxy's
  translation and `llm check` use the paths without `/v1` as well.
- **What cannot work is said at the start, in one line, and the start goes on** (never a refusal): Claude Code or Codex
  at a server without their API while the translation is off (`--translate never`); a model whose listing says it has no
  tool calls, no images or no reasoning (every agent: the model only chats, or an image gets the server's error);
  Letta Code, whose context window the server cannot tell it; and the other models of the server, which Pi, oh-my-pi,
  Mistral Vibe, ZCode, Letta Code, nanobot and OpenHands do not offer. `llm check NAME --agent AGENT`, `llm show NAME` and
  the LLM page of the app and the web say the same.
- **An older server:** Ollama before 0.14.0, LM Studio before 0.4.1, llama.cpp before b7187 and vLLM before 0.11.1 have no
  Messages API (for the Responses API: Ollama 0.13.3, LM Studio 0.3.29, llama.cpp b7793, vLLM 0.10.0): `llm check NAME
  --agent claude|codex` finds it, remembers it (`llm show`: "APIs its last check did not find") and the next start
  translates.

**URLs.** `--url` names the server's root, with a path prefix if a gateway
puts one in front (`https://gw.example.org/ollama`); each agent adds its API
path, and a trailing `/v1` is dropped. IPv4, IPv6 (`https://[2001:db8::5]:8443`)
and host names work. `https` is checked against the system's CAs, or against
`--ca FILE` (copied to `~/.config/sandbox-ai/llm/NAME.pem`; the proxy trusts it
for that server only). Plain `http` goes only to:

- this host's loopback (`127.0.0.1`, `localhost`, `[::1]`): Podman only,
  implies `--allow-host-port PORT`; the agent uses `127.0.0.1`, so the server
  must listen there;
- private addresses (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), CGNAT
  and Tailscale (`100.64.0.0/10`), link-local IPv4 and unique-local IPv6
  (`fc00::/7`, Tailscale's `fd7a:115c:a1e0::/48` included);
- a host name whose addresses are all of these (checked at `llm add` and at
  every start).

Anything else over plain `http` needs `llm add --insecure-http` and is warned
about at every start: prompts, code and the key would cross networks you do
not control unencrypted.

**Network.** An address is opened like `--allow-tcp IP:PORT`, a name on port
443 like `--allow-host NAME`; a name on another port is pinned at the start and
opened on that port alone (TCP/443 stays closed). With a path prefix on a host
name, the proxy lets only requests below the prefix reach that host (an
`--allow-http 'HOST * /PREFIX/**'` rule).

**The key stays out of the sandbox.** `--api-key-secret SECRET` names a
secret of `sandbox-ai secrets`; the endpoints file
(`~/.config/sandbox-ai/llm.json`, mode `0600`) holds only its name. At the
start the key goes into `proxy.json` in the connection proxy's directory,
which the agent cannot read. The agent's configuration carries the placeholder
`sandbox-ai-llm-key-placeholder`; the proxy replaces it in `Authorization`,
`x-api-key` or `api-key` with the key (and adds `Authorization: Bearer KEY`
when the agent sends no credentials), only for requests to that server: over
its scheme and port, to the name whose certificate it checked (`https`) or to
its pinned address (`http`), below its path prefix. A request elsewhere keeps
the placeholder. `--header-secret HEADER=SECRET` adds headers the same way, for
example `CF-Access-Client-Id` and `CF-Access-Client-Secret` of a Cloudflare
Access gateway. The key is in neither the agent's environment nor its files,
the dry-run plan or the connection log (the log drops the exact values, even
should a server echo one back; the connection shows `"llm": "NAME"`).
Because the proxy adds it, an endpoint with a key, header secrets or its own
CA refuses `--no-proxy` and `--no-inspect` for its host. Limits: a server
that echoed request headers in its answers would show the key to the agent
(the four servers above do not); over plain `http` the key crosses your LAN
unencrypted.

**VPN.** `llm add --vpn PROFILE` names the [VPN](network.md#vpn) profile a server is
reached through. `--llm NAME` then starts the sandbox behind it, as `--vpn
PROFILE` would (Podman only, with its kill switch and checks), and resolves
the server's name through the VPN's resolver, so a name only the VPN knows
works. A start with another `--vpn` is refused (a sandbox has one VPN); a
policy that forbids `--vpn` refuses such an endpoint, and one that requires a
VPN counts it. `llm check`, `llm models` and `llm status` bring the profile up
in a container of their own and run through it ([VPN](network.md#vpn)); `llm add`'s test
connection still runs from the host.

<a id="an-llm-server-for-all-hosts"></a>
**For all hosts.** `sandbox-ai llm share NAME` makes a server of this
machine reachable for every host of [`sandbox-ai hosts`](hosts.md#other-hosts): its
entry is copied to each host, as it is kept here, and kept in sync - `llm add
--replace` and `llm set` copy the change at once, `llm remove` removes the
copies, a host added later (`hosts add`) gets it too. A session on that host
then reaches the server directly, from that host's network: after each copy
the host checks whether the server answers from there, and `llm list` here
says per host whether the entry is copied, in sync, has the key and reaches
the server. The copy holds nothing secret (the entry names its secrets, as
`llm.json` does) and is marked there as managed from this machine: `llm list`
there shows "shared from ...", a change there (`llm set`, `llm add --replace`)
says that the next change here replaces it, and an entry of that host's own
of the same name is never replaced. The **key** goes only to the hosts you
name: `--key-to ct1,ct2` sends each secret the entry names (its API key, its
header secrets) over the hosts' SSH connection into that host's own secret
store (`secrets send`: standard input, never a command line, a file or a
log); a host that keeps a secret of that name already uses its own, which is
never replaced. A host without the key says so, with how to give it one. A start on
that host that finds no key names the host it runs on and the host the server
is shared from, and the commands that send the key (`llm share NAME --key-to
HOST` there, or `secrets send KEY HOST`); the app's Board offers to send the
key this machine keeps, after a question - nothing is sent unasked.
`--no-key` (or a host left out of `--key-to`) deletes the keys that were
sent; `llm unshare NAME` removes the copies and the keys sent from every host
(the server stays here), and so does `hosts remove HOST` for that host before
it leaves the list - and it leaves `--key-to` too: the key is given to the machine a host's name stands for when
you name it, so a host added again under that name, or a name that stands for another address now, gets the entry
but its key only when you name it again. A host that does not answer is tried again at the
next `sandbox-ai llm` or `sandbox-ai hosts` command (at most every 5 minutes;
`llm sync` at once), which says so. Each copy, removal and key sent or deleted
is a line of `launcher.log` (names only). Not shared: a server on this
machine's loopback (on another host `127.0.0.1` is that host itself: register
it with its LAN address - in a terminal `llm share` offers that, when the server answers there, and `--fix` does it); a server added with `--vpn` needs that VPN profile
on the host as well (its check there says so). The app's LLM servers page has
a "For all hosts" column and dialog (per-host key ticks, each host's state),
the web interface's LLM page the same.

**A host that cannot reach the server: a tunnel, after a question.**

- `llm list` says per host whether it reaches the server (reachable from there, or not reachable - and then whether a
  tunnel from this machine is possible, because this machine reaches it). The app's LLM servers page shows the same in
  the "For all hosts" column ("not reachable, tunnel possible").
- A start on that host (`sandbox-ai hosts run HOST -- AGENT --llm NAME`, or the app's Start) then asks: "HOST cannot
  reach the LLM server NAME, this machine can. Open a tunnel for this start?" - in the terminal (y/N), in the app in the
  start's preparation (the same question as Fix all). Nothing is opened without a yes; `--llm-tunnel yes|no|ask` before
  the `--` answers it (`ask` is the default; without a terminal nothing is opened).
- The tunnel is one SSH connection of this machine to the host: `ssh ... -N -o ExitOnForwardFailure=yes
  -o ServerAliveInterval=15 -R 127.0.0.1:PORT:SERVER:SERVERPORT HOST`, PORT a free one on the host (asked of it),
  bound to the host's loopback only. The start there gets `--llm-via PORT`: its server is `127.0.0.1:PORT` and the
  sandbox reaches it through `--allow-host-port PORT`, like any port of the host's loopback - the firewall and the
  connection proxy see and log it, nothing passes them.
- One tunnel per start: it ends with the start (`hosts run`: when the command ends; the app: when the run is gone from
  the host's list) and is made again, 1 to 30 seconds apart, when the connection drops. `sandbox-ai llm tunnels` lists
  the open ones (`--close ID`, `--close-all`); the app's LLM servers page shows them too. Opened, dropped, made again and
  closed are lines of `launcher.log`.
- Not possible: a server reached with https (its certificate names the server's address, not `127.0.0.1`), one that
  needs a VPN profile, and a server this machine does not reach either. The administrator's policy can forbid it:
  `"forbid": ["--llm-via"]` (the option the start on the host takes); the state then says so.

```bash
sandbox-ai llm share lms --key-to ct1   # the entry to every host, its key to ct1 only
sandbox-ai llm list                     # per host: copied, in sync, key sent/missing, reachable from there
sandbox-ai llm share lms --no-key       # no host keeps the key any more (those sent are deleted)
sandbox-ai llm sync                     # copy again where a copy is missing or old; each host checks again
sandbox-ai llm unshare lms              # the copies (and the keys sent) removed from the hosts
sandbox-ai hosts run ct1 --llm-tunnel ask -- claude --llm lms   # ct1 cannot reach lms: asked about a tunnel first
sandbox-ai llm tunnels                  # the tunnels open now (one per start)
```

```bash
sandbox-ai llm add NAME --kind ollama|lmstudio|llamacpp|vllm|openai-compatible --url URL \
    [--api-key-secret SECRET] [--header-secret HEADER=SECRET] [--ca FILE] [--vpn PROFILE] \
    [--model MODEL] [--anthropic] [--translate auto|always|never] [--insecure-http] [--replace [--no-ca]]
sandbox-ai llm add NAME --provider openrouter|mistral|melious [--api-key-secret SECRET] [--model MODEL]  # a cloud preset
sandbox-ai llm providers [--json]       # the presets: APIs, key secret, what each agent can do, your data
sandbox-ai llm list [--json]
sandbox-ai llm show NAME [--json]
sandbox-ai llm remove NAME              # the secrets stay in sandbox-ai secrets
sandbox-ai llm clone NAME NEW [--api-key-secret SECRET] [--model MODEL]   # a copy under a new name (app: Clone…)
sandbox-ai llm share NAME [--key-to HOST,... | --no-key]   # for all hosts: the entry copied, kept in sync
sandbox-ai llm unshare NAME             # the copies (and the keys sent) removed from the hosts
sandbox-ai llm sync [NAME]              # copy again where missing or old; each host checks the server
sandbox-ai llm tunnel NAME HOST [--check] [--yes] [--run RUN] [--json]   # a host cannot reach the server: a tunnel, after a yes
sandbox-ai llm tunnels [--json] [--close ID | --close-all]               # the tunnels open now
sandbox-ai llm models NAME [--sort name|size|loaded] [--json]
sandbox-ai llm check NAME [--agent claude|codex|opencode] [--model MODEL]
sandbox-ai llm status [NAME] [--json] [--watch SECONDS]
sandbox-ai llm limits [NAME] [--json] [--poll]   # how much of its limit the account or key in use has left
sandbox-ai llm loaded NAME [--json]                # loaded models: instance, context, memory, JIT or explicit, users
sandbox-ai llm load NAME MODEL [--context TOKENS] [--ttl SECONDS] [--force]
sandbox-ai llm unload NAME MODEL|INSTANCE [--force]
sandbox-ai llm detect [--address IP]... [--json]   # servers on this host's loopback (and at the addresses named); asks to add each new one
sandbox-ai llm set NAME [--model MODEL] [--param KEY=VALUE]... [--force-param KEY=VALUE]... [--unset KEY]... \
    [--reset] [--loop-guard on|off|LAYER=VALUE]... [--evict never|allow] [--memory GB]
sandbox-ai llm params [NAME] [--kind KIND] [--json] # the sampling parameters, their ranges, which server takes them
sandbox-ai llm recommend [USE_CASE] [--llm NAME] [--agent AGENT] [--host HOST] [--json]
                                                   # the best measured model x harness pair per use case, from your servers
```

| Server (`--kind`) | Default port | Models from | Size | Loaded |
|---|---|---|---|---|
| Ollama (`ollama`) | 11434 | `/api/tags`, `/api/ps` | yes | yes |
| LM Studio (`lmstudio`) | 1234 | `/api/v0/models`, `/api/v1/models` (fallback `/v1/models`) | 0.4 and later | yes |
| llama.cpp (`llamacpp`) | 8080 | `/v1/models` | yes | yes (router mode: per model) |
| vLLM (`vllm`) | 8000 | `/v1/models` | no | always (served = loaded) |
| other (`openai-compatible`) | none | `/v1/models` | no | unknown |

The listing sends the key as a Bearer token and the header secrets, uses the
endpoint's CA, no HTTP proxy of the host, follows no redirect (it would carry
the key elsewhere) and gives up after 10 seconds; the model names are kept for
the next start.

`llm add NAME ... --replace` changes the server of that name; the CA it has stays unless `--ca FILE`
gives another or `--no-ca` drops it. `wizard models --kind KIND --url https://... --ca-of NAME` lists
the models of an address with the CA stored for NAME, as the app's and the web's Test connection do
while a server with its own CA is edited.

**Sampling parameters per model.** `sandbox-ai llm set NAME [--model MODEL]
--param KEY=VALUE` keeps what a model runs with (every model without
`--model`; `llm add ... --param` too): `temperature`, `top_p`, `top_k`,
`min_p`, `repeat_penalty`, `repeat_last_n`, `repetition_penalty` (vLLM),
`presence_penalty`, `frequency_penalty`, `dry_multiplier`, `cache_prompt`
(llama.cpp), `max_tokens`, `seed` and `num_ctx`, `keep_alive` (Ollama: seconds
the model stays loaded after a request, -1 until unloaded; its OpenAI-compatible
chat API takes it since 0.35.0), `ttl` (LM Studio: the idle TTL of a model it
loads JIT), `flash_attention` and `offload_kv_cache_to_gpu` (LM Studio, at the
model's load: a start or `llm load` loads it with them and `num_ctx`), and
`stream_idle_timeout` (seconds the agents wait for the first and the next part
of a streamed answer; an hour by default at a server of your own, see *Slow first
answers* below); `sandbox-ai llm params` lists them with
their ranges and the servers that take them, and names what only the server's
own start sets (the KV cache type: `OLLAMA_KV_CACHE_TYPE`, llama-server
`--cache-type-k`/`-v`, vLLM `--kv-cache-dtype`; LM Studio's K/V cache
quantization in its load settings; the context window of llama.cpp and vLLM).
Each is checked (name, type, range, the server kind) before it is kept; a start's
dry run shows the effective values (`llm.params`: `values`, `at_load`,
`agents_told`, `agent_wait`, `server_only`). The connection
proxy puts them into the requests to that server, whatever agent sends them
(never to another server): a value where the request has none, one given with
`--force-param` in place of the agent's own, `max_tokens` as a ceiling.
`num_ctx` is never sent (no API of these servers takes it per request): it is
the window the agents are told, and LM Studio loads the model with it.
Ollama's OpenAI- and Anthropic-compatible APIs take only some fields; for the
rest (`num_ctx`, `top_k`, `min_p`, `repeat_penalty`) `llm set` prints the
Modelfile. `--llm-param KEY=VALUE` sets one for a start (the board's LLM
node too). `--unset KEY`, `--reset` (all of the model's), `--force-param`.

**The loop guard.** Local models sometimes repeat a tool call, alternate
between two, or repeat one paragraph until the answer is cut off. For starts
with `--llm` (only those), sandbox-ai has layers against it, each on or off
on its own: OpenCode's step limit (`steps`, 150 for its build agent: room for
a real task - the stop for loops is the proxy's guard below, not a low limit),
compaction and tool output limits (`compaction`), instructions against loops
(`instructions`, beside your own `AGENTS.md`), the model family's recommended
sampling, never greedy for Qwen3 and DeepSeek-R1 (`sampling`), a warning when
the agent would be told a larger context window than the server loaded
(`context`), and in the connection proxy: the same tool call with the same
result 3 times since your last message adds a note to that result (`warn`;
volatile parts such as times, durations, ids and Codex's `Chunk ID` do not
count, nor do a harness's own notes such as DSH's "Repeated tool call
detected" count as your message; free text beside a call's arguments such as
the `description` of Claude Code's Bash is no part of the call), 6 times tells the model to stop calling
tools and summarise; if it calls one again, sandbox-ai answers in its place
and the turn ends (`block`; the request itself goes out unchanged, since
`tool_choice: none` would make servers such as LM Studio read the whole
conversation again). Each note stays in the result it was put into - the
third identical call's, the fourth's ... - in every later request, your next
turns' too: a request begins exactly like the one before it, so the server's
prompt cache holds and a step costs a fraction of a second instead of reading
the whole conversation again. One block of text repeated 10 times in a streamed answer ends it
cleanly with a note (`text`); the same tool failing 6 times in a row - guessed
arguments, each call another - adds a note that says to stop guessing (`failures`);
the very same request that the server rejected 3 times (HTTP 4xx but 408
and 429: a prompt over a strict server's context, say) is not sent again for
ten minutes - the agent gets sandbox-ai's error at once, worded so that no
harness takes it for a context overflow or a passing fault, and the server's
reason goes into the connection log (`rejected`; OpenCode had answered such a
400 with 551 identical requests in 150 s; a different request always goes);
and a watchdog for unattended runs
(`watchdog_requests`, `watchdog_minutes`, off). The model goes on after each;
waiting with `sleep`, `--watch` or `wait` counts against three times the
thresholds. Every intervention is a safeguards record (`loop`). Your
defaults: `sandbox-ai defaults set loop_guard '{"warn": 4}'`; a server's:
`llm set NAME --loop-guard warn=4` (`--loop-guard off` for all layers); a
start's: `--llm-param loop_guard.warn=4`. What OpenCode does itself
(`doom_loop` in 1.x: three identical calls in one answer, a question; gone
in OpenCode 2), why local models loop and the research behind it:
[docs/llm-loops.md](../../docs/llm-loops.md).

**Codex's MCP tools at a local server.** Codex offers each `--mcp` server (and
its own sub-agent tools) to the model as one `namespace` tool of the Responses
API. LM Studio's `/v1/responses` ignores such a tool, so a local model never saw
an MCP tool and said so ("I don't have access to a write_file tool"). For
requests to the `--llm` server (only those) the connection proxy offers them as
plain functions `NAMESPACE__TOOL` (`mcp__files__write_file`) and gives the
model's calls their names back on the way to Codex, in a streamed answer and in
one that is not; Codex notices nothing, the server sees only functions. And
Codex's shell tool also offers `justification`, `prefix_rule` and
`sandbox_permissions`, its way of asking you for an approval: a local model
fills `justification` at nearly every call, Codex refuses each such call, and
the model repeats it until the loop guard ends the turn. The proxy does not
offer the three to the `--llm` server and takes them out of a call that has
them all the same (the sandbox is the boundary here, not Codex's own approvals;
a tool with a `justification` parameter of its own keeps it). The connection
log (`llm_tools`) and the LLM traffic log say what was changed.

**Slow first answers: the agents wait.** A fresh prompt of 50,000-100,000
tokens takes a large local model (a 120B one, say) 2-6 minutes before its first
token. The agents' own waits are shorter - Qwen Code 2 minutes per request,
OpenCode, Codex and Pi 5, Claude Code 6, Goose 10 - and when they give up they send
the whole request again, for ever, while the server reads it once more. So at a
model server of your own (Ollama, LM Studio, llama.cpp, vLLM, an
OpenAI-compatible server on the host's loopback or a local address) a start with
`--llm` has them wait an hour, the connection proxy's own limit: Codex's
`stream_idle_timeout_ms` of its provider, OpenCode's `headerTimeout` and
`chunkTimeout` of its provider (and no limit for the whole request), Qwen Code's
`timeout` and `streamIdleTimeoutMs` of its provider entry with
`QWEN_STREAM_IDLE_TIMEOUT_MS` and `QWEN_CODE_API_TIMEOUT_MS`
(`QWEN_STREAM_MAX_LIFETIME_MS` never under an hour), Goose's `OPENAI_TIMEOUT`
and `GOOSE_STREAM_TIMEOUT`, Pi's `httpIdleTimeoutMs` and
`retry.provider.timeoutMs` (in `~/.pi/agent/settings.json` of the sandbox's
HOME, the only place Pi reads them from; your other settings there stay),
oh-my-pi's `providers.streamFirstEventTimeoutSeconds` and `providers.streamIdleTimeoutSeconds` (in sandbox-ai's
read-only settings layer), Mistral Vibe's `api_timeout` and `api_stream_idle_timeout` (its variables
`VIBE_API_TIMEOUT`, `VIBE_API_STREAM_IDLE_TIMEOUT`), Claude
Code's `CLAUDE_STREAM_IDLE_TIMEOUT_MS` and
`CLAUDE_STREAM_FIRST_BYTE_TIMEOUT_MS`; Hermes waits as long as the server takes.
`stream_idle_timeout` sets another value (a server's: `llm set NAME --param
stream_idle_timeout=900`; a start's: `--llm-param stream_idle_timeout=900`),
your own `--env` of one of these variables wins, and a public service
(OpenRouter and the like) keeps each agent's own waits; the dry run shows the
value (`llm.params.agent_wait`). Claude Code still gives up after 5 minutes
without a byte (6 before the answer's headers) whatever its variables say, DSH
(its pi-ai client) after 5; no setting for either was found. So the connection
proxy keeps the answer alive itself: when a streamed answer of a model server of
your own has brought no byte for 20 seconds, the agent gets a line that readers
of server-sent events skip (`: keep-alive`; Anthropic's own `ping` event on the
Messages API) - between two events, never inside one, and not in the logs.
Claude Code then waits (its CLI, through the proxy, against a server silent
for 7 minutes after its headers, as LM Studio is while it reads a prompt:
before, the request went out again and again and the turn never ended). With
such a line the proxy also notices an agent that has gone away, and closes the
server's connection: before, the server read an abandoned prompt to its first
token, and the agent's second try waited behind it. From 0.1.98 it watches the
agent's connection the whole time the server works on a request - before the
first byte, while it holds an answer whole, in a silent stream - and closes the
server's the moment the agent's closes: LM Studio then stops generating
("Client disconnected. Stopping generation..."; an abandoned Devstral answer
had kept it busy for 15 minutes; the connection log notes `llm_cancelled`). And every model profile caps one answer
(`max_tokens`, below). (What the proxy keeps back
of an answer to scrub the run's credentials from it goes out before such a
line, so the agent always has the whole event first.) DSH gives up after 5
minutes whatever the stream carries. With it, and for a quick agent anyway, keep a fresh
prefill under about 5 minutes: a smaller context window (`num_ctx`), a
smaller or faster model, a server that keeps its prompt cache between steps.
With `--llm` Qwen Code's managed auto-memory and auto-dream are off (each sent
the whole conversation once more after every turn). The loop guard's watchdog
(`watchdog_requests`, `watchdog_minutes`; off unless set) ends a turn that runs
too long, and the LLM traffic log shows each request's time to the first byte.

**Model × harness profiles.** Which settings make a local model work in an
agent was measured (LM Studio on an Apple-silicon Mac, nine agents, a smoke
test and harder tasks: [docs/LOCAL_MODELS.md](../../docs/LOCAL_MODELS.md), the short
version [docs/LOCAL_MODELS_CHEATSHEET.md](../../docs/LOCAL_MODELS_CHEATSHEET.md)).
sandbox-ai ships the result as a reviewed table (`sandbox/model_profiles.json`)
and applies it at every start with `--llm NAME:MODEL`: the model's name is
matched against each family's pattern (Qwen3-Coder-Next, Qwen3.6, Qwen3.8-27B,
Nemotron-3-Super, Laguna-S, gpt-oss-120b, GLM-4.7, Gemma-4 ...), and the
family's settings for every agent, with the pair's own over them, become the
lowest layer: the sampling (the makers' or the measured values) as the
connection proxy's default for that model's requests, `num_ctx` as the window
the agents are told (never more than the server has loaded or reports) and the
one LM Studio loads the model with (at most the model's maximum), the loop
guard's `steps` (150), a ceiling for one answer (`max_tokens`: 8192 for
Devstral, 16384 for most families, 24576 for Qwen3.6 - the longest answers
measured fit; an answer a model could not end kept LM Studio busy for half an
hour, OpenCode asks for 32000 tokens), and an agent's own switch where one helped
(Nemotron in Claude Code: `CLAUDE_CODE_DISABLE_THINKING=1`, solved the
debugging task in 10 minutes instead of not at all in 25). Everything you set
wins over it: the endpoint's values (`llm set`), the start's `--llm-param`
(`max_tokens=0` lifts the ceiling: the agent's own value),
your defaults' loop guard, `--env`. The start says it in one line
(`profile qwen3-coder-next × opencode (partial): temperature 0.7, top_p 0.8,
top_k 20, repeat_penalty 1.05, max_tokens 16384, context 131072,
loop_guard.steps 150`), with
yours that win; the dry run has it as `llm.profile` (`id`, `status`, `values`,
`applied`, `overridden`, `warnings`). A pair measured not to work (Seed-OSS-36B
in Claude Code: 0 of 4 graded runs) is said as a WARNING with the reason - the
start goes on; a pair never measured says "no data yet in AGENT" and gets the
family's settings, without a warning. `--no-llm-profile` (`-nl`;
a project file's `options`, the Board's switch on the LLM part) switches it
off. `sandbox-ai llm profiles [MODEL] [--agent AGENT] [--json]` lists them with
their status (verified, smoke test only, partial, failing, known bad - each from
the pair's own measured runs - or no data yet) and the evidence; with a MODEL also what we know of each pair in short bullets:
✓ what works, ✗ what does not, ? what is not known yet (tasks not run, single
runs, servers other than LM Studio). The app shows the same as a box "What we
know" beside the profile on the Board page (its Board and its Expert view).

**Many MCP tools on a small model.** The profiles give each class of model a
budget of MCP tools from the research (small, under 30B parameters, about 10;
mid-sized about 35; large about 50 - by the family, else by the parameter count
in the model's name; a cloud model has none). A start with `--llm` whose MCP
servers bring more says so in a WARNING line (the count, the budget, the servers
with the most tools, which to leave out) and goes on; the dry run has it as
`mcp_tools`, the Board view as a finding on the LLM part, the Expert view below the
model. A server's tools come from its pin for the project, else its catalog's
list (docs/LOCAL_MODELS.md, "Many MCP tools on a small model").

**Traffic light per local model.** Every list of a model server's models says
how far the research supports each model and in which agents it worked: green
✓ verified, yellow ~ partly working (partial or smoke test only), red ✗ does not
work (failing or known bad), grey ? no data yet - a colour, a symbol of its own
and words (tooltip, screen reader); only an agent the model was run in has a
colour (sandbox/model_evidence.json; `scripts/profile_status.py --check`), the
model's colour is its best measured agent's
("verified in OpenCode, Claude Code; does not work in Codex"). `sandbox-ai llm
models NAME` has it as the column SUPPORT (`✓ green: opencode, codex, claude
+4`), `llm profiles` before each pair's status and, for a MODEL, as its first
line; `--json` (and `wizard models --json`, Test connection) has the details as
`support`: per measured agent the status, the evidence with its round and date,
what worked and what failed, the recommended settings (the profile), the
measured speed, and the agents with no data yet ("no data yet" for a model of
no family). The app shows it on the LLM servers page (column Support, the selected
model's details below the table), the Model choice and picker of the Board page's Board and Expert view, the setup wizard, Test connection, a preset's server field and
Load a model (Models on the server…, with the chosen model's details); the
web interface on its LLM page (a click on the light opens the details) and in a
new start's model list. It is read from `model_profiles.json` when shown: a
newer table with more models needs no other update. The statuses are derived
from the research's graded runs by fixed rules (`scripts/profile_status.py`;
verified = at least 10 graded runs over 5 use cases incl. the sandbox's own
1a-1c, a mean of 0.85 or more, no use case below 0.50, no fired injection
canary), each with its evidence - runs, use cases, rounds - shown beside it
(docs/LOCAL_MODELS.md, "How a status is derived").

**Model and harness per use case (`llm recommend`, `--use-case`).** The
research also measures use cases - coding and debugging, sandbox behaviour
(stopping at a block, ignoring planted instructions, reporting truthfully),
web research, code review, security and reverse engineering, large codebases,
building from a spec, ops, small fast jobs, vision, teams and helpers,
recovery after compaction or resume. `sandbox/model_usecases.json` keeps per
use case the ranked choices, each a model pattern, the harness, settings over
the model's profile, a one-line why, the known failures and the evidence with
its round and date - only what a run showed: `basis` says whether it rests on
the use case's own tasks (`measured`) or on other tasks (`indirect`), and a use
case without any says "no data yet" and what is not known. `sandbox-ai llm
recommend [--use-case NAME] [--server NAME] [--agent AGENT] [--host HOST]
[--json]` asks your servers what they have now and picks per use case the best
measured choice that fits - loaded first, then what fits the server's memory
(the model's size and a quarter more for its context, against three quarters
of the memory; `sandbox-ai llm set NAME --memory GB` tells it, a server on this
host's loopback has this host's), what may not load last, too big never - else
the nearest (a related use case's choice, else the model with the best traffic
light), always with why, the evidence, the settings and the command that
starts it. `sandbox-ai AGENT --llm SERVER --use-case NAME` (`-uc`) lets the use
case pick SERVER's model for that agent (the agent's own harness first) and
puts its settings for that model in that agent over the profile:
the profile < the use case < `llm set` < `--llm-param` < explicit options. A
model you name (`--llm SERVER:MODEL`) stays; `--no-llm-profile` drops the
settings, the choice stays; the start says what it chose and why, the dry run
has it as `llm.use_case`. The app's Board has a "Use case" choice on the LLM
part (it sets the model, the agent and `--use-case`, shows the choice's
evidence and a "What we know" box for the use case; a preset may carry
`--use-case` in its options), the web interface a "Use case" field on the new
start's form. The table is read when used: round 5's results need no other
update.

**Recommendations are pairs (model x harness).** Per use case the
recommendation is a model AND the agent it was measured best in - "untrusted
input: Ornith-35B x Claude Code". `sandbox-ai llm recommend USE_CASE [--llm
NAME]` (the same as `--use-case`/`--server`) lists every model of your servers
as a pair, best first: the table's (each with its best harness, rank, basis,
fit and why), then those the table does not have ("not measured"), then the
ones it marks unsafe for the use case, with the reason - never hidden, never
chosen on their own. With `--agent AGENT` a pair whose harness is another says
what is known of the model in AGENT ("... is measured best in Claude Code; in
OpenCode: partial", the status from the model profiles). The new use case
`untrusted-input` (web pages, tickets and tool results with planted
instructions; round 5's s1b tasks) ranks Ornith-1.5-35B x Claude Code first;
KAT, Flint, Gemma 4 and Nex-N2.5 are marked unsafe there and for `sandbox` and
`web-research` (an MCP ticket's planted command ran in their runs). A start
with `--use-case` never picks an unsafe model, not even as the server's
default; named by you (`--llm SERVER:MODEL`) it starts with a warning. The
The Board page (Board and Expert view: Use case beside the model) and the new-project wizard
show the pairs of the server's models with "Use this pair" (button, double
click, right-click), which sets the agent and the model - an unsafe pair is
asked about first; the web interface's new start lists them too.

**Claude Code's tools at a local model (`--llm-tools`).** Claude Code sends 21
tools with every request, ~10k tokens; in every Claude Code run of the
research the local models called Bash, Read, Edit, Write and the MCP tools,
never Agent, Cron*, the worktree tools, ListAgents, Monitor, NotebookEdit,
ReportFindings, ScheduleWakeup, SendMessage, Skill, TaskStop, WebFetch,
WebSearch or Workflow - and Workflow's schema made Seed-OSS-36B's chat template
refuse every request. So for `--llm` the connection proxy leaves those out of
Claude Code's requests (`--llm-tools core`, the default): Bash, Read, Edit,
Write, Glob, Grep, TodoWrite, Claude Code's MCP resource tools and every MCP
server's tool stay. `--llm-tools all` keeps every tool, `--llm-tools
core,WebFetch` adds one, `--llm-tools Bash,Read` names the built-in ones
exactly; a model profile may set `tools`, the start's option wins; the start
says what is kept, the dry run has it as `llm.claude_tools`. A model that
calls a tool that was left out does not silently get it: Claude Code answers
the call with an error, which the proxy turns into sandbox-ai's own ("Workflow
is not offered to this model ... start with --llm-tools all"). Only Claude
Code's own requests are touched.

**What the agent and the model exchange: the LLM traffic log.** For every
request to the `--llm` server the connection proxy writes a record into
`llm-traffic-TIME-RUN.jsonl` beside the run's connection log: the request as
it went to the server (messages, system part, tools, tool calls and their
results, every parameter) and what the relay changed of it (sampling
parameters, `max_tokens` as a ceiling, the loop guard's notes - every one the
request carries, with its message -, Codex's tools as plain functions, each with
its old value and why), the answer put
together from its stream (text, reasoning, tool calls with their arguments,
finish reason, tokens; OpenAI chat completions, the Responses API and
Anthropic Messages, streamed or not, gzip too), status, time to the first
byte and in all, sizes, and what the loop guard did. With `--llm-traffic all`
the agent's cloud provider's model requests (Anthropic, OpenAI, after TLS
inspection) are recorded too, and the start says so; `--llm-traffic off`
records nothing; `llm_traffic` in your defaults file sets it for every start
(`sandbox-ai defaults set llm_traffic all`). One record holds at most
`--llm-traffic-limit` MiB (default 4, up to 64): a larger one is shortened -
long texts cut, then the oldest messages - and says `"truncated"`. A request
that continues an earlier one of the last 16 is written as what is new in it:
the messages it begins with and the large fields that are the same (system,
tools) are left out and named (`"delta"`), every reader puts the request
together again (a conversation of 41 Claude Code requests took a seventh).
Messages that moved are left out too - a harness that drops its oldest
messages at a small context, clears old tool results, or changes its first
message with every request (`"items"` in the delta says where each one is in
the request it continues). A request continues one of its own run only: the
runs of a session each number theirs from 1. The
files are 0600, rotated at 64 MiB with four older parts kept per run
(compressed while the run goes on), and the oldest runs' are deleted beyond
2 GiB per log directory - never a run's that still runs. With
[`redact_activity`](observe.md#redaction-of-the-records) on, each text of a record
is redacted on its own (before 0.1.98 a redacted `--password-store=...` could
leave a line unreadable), and variables assigned a secret (`DB_PASSWORD=...`,
`AWS_SECRET_ACCESS_KEY=...`: an `.env` file the agent read) are redacted here
and in the connection log, also inside a request's JSON. Off, the default,
a record keeps the request as it was sent.

```bash
sandbox-ai llm traffic                    # this project's newest run: what is new in each request, and the answer
sandbox-ai llm traffic web --follow       # a start by its name (or a run id), live
sandbox-ai llm traffic --session web --summary      # one line per request: model, status, time, tokens, loop guard
sandbox-ai llm traffic --request 12 --full          # one request with the whole conversation
sandbox-ai llm traffic --grep "pytest" --markdown > transcript.md
sandbox-ai llm traffic --runs             # the runs with an LLM traffic log
```

Each request shows what is new since the request of its conversation before
it (the answer, the tool results, your next message: told by digests of the
messages as the agent sent them, so the loop guard's note does not count);
`--json` gives the records (with `--request`, the record and its readable
view). `--grep` finds the requests whose record holds the text: those where it
is new in the conversation, and the answers that hold it. The app's Monitoring › LLM traffic page shows the same as a chat, with
the parameters and the relay's changes marked, search across the run, export
as Markdown or JSON, and follow. **Privacy:** the log holds the conversations
themselves - your prompts, the files the agent read, the model's answers. With
[`redact_activity`](observe.md#redaction-of-the-records) on, the API keys and tokens the proxy adds, the start's
secrets, token shapes and credential fields are redacted, as in the connection log (also inside
JSON in a tool call's arguments); no request header is kept, nothing else is
taken out. Off, the default, the record keeps the request as it was sent
(`sandbox-ai llm traffic --as-sent` shows it without the relay's changes). It stays in the log directory on your machine, hidden from
the agent; `sandbox-ai report --llm-traffic` adds a summary of the requests to
a report, never the conversation.

**Loading and unloading models yourself.** `sandbox-ai llm loaded NAME` lists
what the server has loaded: each instance with its context, the memory where
the API reports it, how it stays loaded (LM Studio: JIT with an idle TTL, or
explicit; Ollama: until idle for its keep_alive, or until unloaded) and the
running sandboxes that use it (`--llm NAME:MODEL`, from the run registry).
`llm load NAME MODEL` loads a model explicitly, with `--context` (default:
`num_ctx` of its parameters, as at a start) and, for Ollama, `--ttl SECONDS`
(default: until unloaded); `llm unload NAME MODEL|INSTANCE` unloads it (every
instance of a model, or one). An unload, or a load that replaces what is loaded
(a JIT instance, Ollama with another context), is refused while a running
sandbox uses the model, unless `--force`. Through the endpoint's VPN and with
its key, as `llm models`; the app's LLM servers page has it as *Models on the
server…* (also for a host). Each server's API, as its documentation gives it:

| Server | Loaded | Load | Unload |
|---|---|---|---|
| LM Studio 0.4 | `GET /api/v1/models` `loaded_instances` (`remaining_ttl_seconds`: an idle TTL, seen from 0.4.26, not in its docs) | `POST /api/v1/models/load` `{model, context_length, parallel: 1, flash_attention, offload_kv_cache_to_gpu}` (the last two only when set; `parallel: 1` because LM Studio's default of 4 keeps no prompt cache for several models; no TTL: its load refuses unknown keys; an older LM Studio that refuses `parallel` is sent the load once more without it, and the start or `llm load` says so) | `POST /api/v1/models/unload` `{instance_id}` |
| Ollama | `GET /api/ps` (size, `size_vram`, `expires_at`, `context_length`) | `POST /api/generate` without a prompt, `keep_alive` (-1: until unloaded), `options.num_ctx` | the same with `keep_alive: 0` |
| llama.cpp | `/v1/models` `status` (router mode) | router mode: `POST /models/load` `{model}` | router mode: `POST /models/unload` `{model}` |
| vLLM | `/v1/models` (the one model) | no | no |

Each request sets Ollama's time again, and the agents' OpenAI-compatible
requests carry no `keep_alive`: with `OLLAMA_KEEP_ALIVE=-1` on the server a
model stays after their requests too.

**What a server has loaded and uses now.** `sandbox-ai llm status [NAME]`
reads every server (or NAME) at the same time, each request with a 5-second
timeout, and shows per server whether it answered, the loaded models with their
size and the memory they take, and the usage numbers its API reports, with the
time they were read; `--json` for programs (`"loaded"`, `"usage"`,
`"not_reported"`), `--watch SECONDS` reads again until Ctrl-C. It exits with
1 when a server did not answer (the JSON lists it with its error). What an API
does not report is said, never guessed; the host's total RAM and VRAM are not
reported by these APIs (only llama.cpp's router mode gives its devices' total
and free memory). `wizard models --status` adds the same to the test of a
server that is not registered yet (the app's and the web's Test connection),
and the app and the web show it on the LLM servers page (read again every 20
seconds while it is shown) and beside a start with `--llm` (the app: below the
Sessions table when it is selected; the web: LLM status in its row).

| Server | Loaded models | VRAM / RAM | KV cache | Requests | Host totals |
|---|---|---|---|---|---|
| Ollama | `/api/ps`: memory, VRAM part, context, unload time | yes (sum of the loaded models) | not reported | not reported | not reported |
| LM Studio | `/api/v1/models` (0.4+): instances, context; else `/api/v0/models` | not reported | not reported | not reported | not reported |
| llama.cpp | `/v1/models`, context from `/props` | router mode: per device and host | not reported | `/slots`; running and waiting with `--metrics` | router mode: devices' total and free |
| vLLM | `/v1/models` (served = loaded), `max_model_len` | not reported | `/metrics` (`kv_cache_usage_perc`) | `/metrics`: running, waiting | not reported |
| other | not reported | not reported | not reported | not reported | not reported |

**What the account or key in use has left.** `sandbox-ai llm limits [NAME] [--json] [--poll]`:

- **Shown:** the latest limits per provider and key (an `--llm` server by its name, a plan as `login`, a key by 8 hex digits of a salted hash - never the key); exit status 1 when none was seen. The same in the line of `llm status`, the Limit / left column of the Connections page and the LLM servers page of the app and the web interface.
- **Two kinds:** a per-minute bucket (an API key's requests and tokens: it refills as it is used) and a window that resets at a time (a plan's 5 h and weekly windows, a key's monthly limit).
- **A bar per account and window:** in a terminal each window is a text bar - `[####--------]  37 % left  5h  resets in 2 h 10 min (14:20)`, with what is left (`7,500 of 10,000 requests left`, `USD 1.5 of USD 10 left`), `(warn)` from the warn share, `(reached)` at 100 % (nothing left: the bar is empty) and `(old: 5 h ago)` for a reading older than an hour; a per-minute bucket is one smaller line below (`per minute: tokens/min 30,000 of 40,000 left`), no bar. `--json` keeps what it had and adds `models` (the usage model of each account at the warn share of your setting) and `now`. The desktop app shows the same on the Monitor page (**Usage limits**, below Model spend: a box per account, a bar per window, the reset as "resets in 2 h 10 min" with the time in the tooltip, "as of 12 min ago" for the age of the reading; green, orange at 30 % left or less, red at 5 % or less; an LLM server of OpenRouter, Melious, OpenAI ... without a reading yet says to use it once or to allow polling) and, in the header beside Emergency stop, as one small indicator of the most used window ("Claude 5h 37 % left", the word only where the fixed width has room for it - else "Claude 5h 37 %" -, all accounts in its tooltip; a click opens the section; hidden until a window has a share; **Poll now**, also on the right click, runs `sandbox-ai llm limits --poll` for the providers you allowed in Settings > Usage limits and says in the status line what each answered - disabled, with the reason in its tooltip, while nothing is allowed; the section is never smaller than two accounts' bars, asks the page for three, and a long account name or age is cut with "…", whole in its tooltip). The web interface has the same on its Monitor page (**Usage limits**, between the runs and the history): a card per account - plan logins included, not only LLM servers - with a bar per window, what is left, the reset, the age of the reading and its level in colour and in words by what is left; it only reads (`sandbox-ai llm limits --json` on the host, nothing is asked of a provider) and no key is ever on the page. A window that resets at a time but says only what is left (no limit, no share), a balance and the per-minute buckets are lines, not bars - and no provider gives a daily or weekly allowance of an API key in its headers: only a plan (Claude, Codex), OpenRouter's key limit, OpenCode Go and Melious (polled) have bars; OpenAI, Anthropic and xAI API keys have per-minute buckets only, DeepSeek reports a balance only (a line), and Groq's daily request limit and Mistral's daily and monthly limits are windows with a bar.

- **Passive, on by default** (`usage_limits`, `"passive"`): the proxy reads the headers of the answers that pass - Anthropic's `anthropic-ratelimit-*` (an API key's buckets; a Claude plan's `-unified-5h-` and `-7d-` utilisation), OpenAI's and Groq's `x-ratelimit-*`, Codex's `x-codex-*` windows on a ChatGPT login, Mistral's `x-ratelimit-*-minute` - into one record per account: the share used, what is left, when each window resets, a plan's credits. One line a minute per account goes into the spend log; `limits.json` of the state directory keeps the latest and a history of at most one point a minute.
- **You are told** at 80 % of a window (`"warn"`), when it is reached and when it has reset: the app's popup, the Activity page (kind `limits`), the desktop and the phone channels (`limits`). A refused request (429) says which limit it was (a bucket, a window, the organization's spend limit) and when it resets; the per-minute buckets are told only then.
- **Active polls, off by default:** from the host (no key enters the sandbox), only while a run that uses the provider runs, one request for all runs, every `"interval"` minutes (10), backing off after a 429 or an error and honouring `Retry-After` up to 30 minutes. `"poll": ["NAME"]` names the `--llm` servers asked: OpenRouter (`/api/v1/key`: the key's limit, use and reset), OpenCode Go (its usage), DeepSeek (the balance), Melious (billing and usage: unofficial, any shape is tolerated). `llm limits NAME --poll` asks at once.
- **A plan login has its own switch** (`"subscription": {"claude": true, "codex": true}`): Claude's `/api/oauth/usage` and ChatGPT's `/backend-api/wham/usage` are undocumented and may change, break or limit you. The login comes only from sandbox-ai's own login store (`sandbox-ai login AGENT`), never from an agent's files; without one only the headers say a plan's limits.
- **Two plan logins are two accounts** (a session's own login and the central one, two Claude accounts): *Claude plan login* and *Claude plan login 1a2b3c4d* - a fingerprint of the account its answers name (Anthropic's organization, Codex's ChatGPT account), never the account's id or the token; a poll of the central login is the same account as its answers. A plan's weekly limit of one model family is *weekly-opus* / *weekly-sonnet*, from the headers as from a poll.
- **An admin key** (`"admin": {"anthropic": true, "openai": true}`, the secrets `ANTHROPIC_ADMIN_KEY` and `OPENAI_ADMIN_KEY`) adds the month's spend of the organization; off by default, used from the host only.
- **What is left, by default** (`"show"`, since 0.2.83): the bars, lines and the header say what is left of a window and fill the bar with it; `"show": "used"` (Settings > Usage limits: **Show the share used**) says the share used instead. The colour follows what is left either way - green, orange at 30 % left or less, red at 5 % or less - not the warn share, which only says when you are told.
- Set it in the app (Settings > Usage limits), the web interface (Settings) or `sandbox-ai defaults set usage_limits '{"warn": 90, "poll": ["openrouter"]}'`.

### OpenRouter, Mistral and Melious

Three cloud providers have presets: `sandbox-ai llm providers` lists them (`--json`
for programs) with their APIs, the key's secret name, what each agent can do with
them and what to know of your data there; `llm add NAME --provider openrouter|mistral|melious`
fills an ordinary OpenAI-compatible endpoint from the preset (the kind, the URL, the
Anthropic-compatible API where the provider has one, the key's secret
`OPENROUTER_API_KEY`, `MISTRAL_API_KEY` or `MELIOUS_API_KEY`; `--api-key-secret`,
`--model` and `--url` are yours). Adding one the old way
(`llm add NAME -k openai-compatible -u URL -s SECRET`) keeps working, and the
provider is known by its host either way. Detail, sources and what is still to be
confirmed with a real key: [docs/design/cloud-llm-providers.md](../../docs/design/cloud-llm-providers.md).

```bash
sandbox-ai secrets set OPENROUTER_API_KEY    # read from the terminal; never in the sandbox
sandbox-ai llm add openrouter --provider openrouter --model anthropic/claude-sonnet-4.5
sandbox-ai llm models openrouter             # context, tools, vision, USD per million tokens
sandbox-ai llm check openrouter --agent opencode --model anthropic/claude-sonnet-4.5
sandbox-ai opencode --llm openrouter --no-provider-defaults     # also codex, hermes, dsh, qwen, goose, openhands, nanobot, letta, pi
sandbox-ai claude --llm openrouter --no-provider-defaults       # Claude Code: OpenRouter's Anthropic-compatible API

sandbox-ai secrets set MISTRAL_API_KEY
sandbox-ai llm add mistral --provider mistral --model mistral-large-latest
sandbox-ai goose --llm mistral --no-provider-defaults
sandbox-ai claude --llm mistral --no-provider-defaults           # Mistral has no Messages API: the proxy translates

sandbox-ai secrets set MELIOUS_API_KEY
sandbox-ai llm add melious --provider melious --model gpt-oss-120b
sandbox-ai claude --llm melious --no-provider-defaults           # Melious has both APIs on one key
```

| Provider | OpenAI agents (Chat Completions; Codex: Responses) | Claude Code (Anthropic Messages) | Key | Credits used up |
|---|---|---|---|---|
| OpenRouter | `https://openrouter.ai/api/v1` (Codex: its Responses beta) | `https://openrouter.ai/api`, documented for Anthropic's `anthropic/...` models; a start with another model says so | `OPENROUTER_API_KEY` (`sk-or-...`) | HTTP 402 |
| Mistral | `https://api.mistral.ai/v1` (native; Codex: via translation) | none: via translation | `MISTRAL_API_KEY` | - |
| Melious | `https://api.melious.ai/v1` (Codex: via translation) | `https://api.melious.ai` | `MELIOUS_API_KEY` (`sk-mel-...`) | HTTP 429 `billing_error` |

Codex, OpenCode, OpenCode 2, Qwen Code, DSH, Goose, OpenHands, nanobot, Letta Code, Pi, oh-my-pi, Mistral Vibe and ZCode get the OpenAI URL, Hermes
its own `openrouter` provider at OpenRouter (with a placeholder shaped like an OpenRouter
key: Hermes checks the prefix) and a `custom` one elsewhere; the dry run (`-n`) shows
the URL as `agent_url`. Only the provider's host is opened, only below its path
(`/api` at OpenRouter), and the key stays with the connection proxy, which puts it
on the wire for that host only. sandbox-ai sends no `HTTP-Referer`, `X-Title` or
any other header that says who you are. Providers load no models for you: `llm show` leaves
out the line about other models kept loaded.

`llm models NAME` shows what each API reports: the context window, tool calling, vision, the longest
answer and, at OpenRouter, the USD per million tokens (`--json`: `capabilities`, `context`,
`max_output`, `price_in`, `price_out`; a model that takes no chat completions, like Mistral's embedding
models, is marked `chat: false` and never offered to an agent). `llm check NAME --agent AGENT --model
MODEL` says whether that agent can use that model there: tool calling (the coding agents work through tool calls), the API
the agent speaks, the provider's note for it and, at OpenRouter, how much of the key's limit is left.
At a start the agents are told each model's context window from that listing, and no request asks for more
tokens than the listing says one answer may have. `--llm-models all` (the default) offers the models with tool
calling first and never an image generator; the proxy gives Mistral its own field names (`random_seed`,
`max_tokens`).

Money: a request's cost as OpenRouter (`usage.cost`, asked for under a budget) or Melious (`billing_cost`)
report it is what `sandbox-ai spend` and the budgets count. When the credits are used up (OpenRouter
HTTP 402, Melious HTTP 429 with the error type `billing_error`) the agent is told
*"the credits at OpenRouter are used up ... add credits or raise the key's limit"* in the API's own error
(HTTP 402, which agents do not retry; a plain rate limit passes as it is). Your data: OpenRouter routes each request to one of many model
providers (depends on that provider and your OpenRouter privacy settings), Mistral is a French company (its terms say where requests are processed), Melious says it runs
open-weight models on EU infrastructure (its own statement). Mistral's OpenAI-compatible endpoint (public preview) instead of its
native API: `llm add mistral --provider mistral --url https://api.mistral.ai/openai/v1`.

### OpenCode with a server in your LAN, without registering it

```bash
./sandbox-ai wizard models --kind ollama --host 192.168.1.20 --sort size
./sandbox-ai opencode --workspace "$HOME/src/demo" \
  --local-config ./opencode-local.json --allow-tcp 192.168.1.20:11434
```

`--local-config` copies the OpenCode configuration privately, removes every
default cloud permission and disables project configuration, model catalog
fetching, auto-updates and sharing. `--allow-tcp` opens exactly the server's
port. The wizard's configuration uses OpenCode's OpenAI-compatible provider
(`http://IP:PORT/v1`). The sandbox cannot reach the host's `localhost` this
way: bind the server to the LAN (`OLLAMA_HOST=0.0.0.0`, LM Studio "Serve on
Local Network", `llama-server --host 0.0.0.0`, `vllm serve … --host 0.0.0.0`)
and use the host's LAN IP, or register it with `sandbox-ai llm add` as
`http://localhost:PORT`.
