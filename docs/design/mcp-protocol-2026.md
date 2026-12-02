# Design: MCP revisions 2025-11-25 and 2026-07-28, and the SDKs 2.x

Status: analysis (2026-11-25). The changes it leads to are listed at the end ("What sandbox-ai does").

User, 2026-11-25: "seems like there is a new MCP version out from Anthropic 2.0 we might want to improve as well".
"2.0" is the SDKs' major version (python-sdk v2.0.0 shipped on 2026-07-28, the day of the protocol revision
2026-07-28; typescript-sdk 2.x speaks it too); the protocol itself has two revisions sandbox-ai did not know yet.

## Sources (read 2026-11-25, GitHub)

- The specification repository `modelcontextprotocol/modelcontextprotocol`, branch main:
  `docs/specification/2025-11-25/changelog.mdx`, `docs/specification/2026-07-28/changelog.mdx`, and the pages they
  point to (`basic/versioning.mdx`, `basic/index.mdx`, `basic/transports/stdio.mdx`,
  `basic/transports/streamable-http.mdx`, `basic/patterns/mrtr.mdx`, `basic/patterns/subscriptions.mdx`,
  `server/discover.mdx`, `client/elicitation.mdx` of both revisions, `basic/utilities/tasks.mdx` of 2025-11-25,
  `deprecated.mdx`), `schema/2025-11-25/schema.ts`, `schema/2026-07-28/schema.ts`, `docs/extensions/*/overview.mdx`
  (tasks, apps, skills, events) and the blog post "Exploring File Uploads and Downloads in MCP" (2026-11-10).
- python-sdk: releases v2.0.0 (2026-07-28) .. v2.3.0 (2026-10-02), v1.29.0/v1.29.1/v1.30.0 (maintained line,
  v1.30.0 2026-09-07); `docs/migration.md`, `docs/protocol-versions.md` at v2.3.0; `src/mcp/types.py`,
  `shared/session.py`, `server/session.py` at v1.30.0.
- typescript-sdk: releases 2.4.0 and 1.32.2 (2026-10-23); `docs/protocol-versions.md`.
- Claude Code 2.1.325 as installed here (its bundle, read with grep): it carries the TypeScript SDK 2.x.

## Where sandbox-ai speaks MCP today (all 2025-06-18)

| Part | Role | File |
|---|---|---|
| The gateway/relay (McpGateway, McpConnection): between every agent and every MCP server | relay: reads both directions line by line, judges the agent's requests, filters tools/list, holds the handshake | `sandbox/runtime.py` |
| The demo server (`--mcp demo`) | server, standard library | `sandbox/mcp_demo.py` |
| A helper agent as a server (`--helper`) | server, standard library | `sandbox/agent_mcp.py` |
| A team's board, a bridge between two sessions | servers, standard library | `sandbox/team_board.py`, `sandbox/bridge.py` |
| `sandbox-ai mcp check` | client: initialize, tools/list through runtime.py's bridge | `sandbox/mcp.py` |
| The build smoke (`sandbox-ai mcp add --build`, CI) | client: initialize, tools/list, the smoke calls | `sandbox/mcp_build.py` |
| The Streamable HTTP bridge (Burp's MCP extension) | stdio to HTTP pass-through on the host | `sandbox/mcp_http.py`, `sandbox/burp.py` |
| The signed catalog (MCP repo) | 29 Python servers on `mcp==1.30.0`, 2 on `mcp==2.3.0` (osint-mcp, time), the rest Node, Go, C or their own | MCP repo `servers/*` |

Our own servers answer `initialize` with whatever version the client asked for (they echo it); the clients offer
2025-06-18. The relay rewrites nothing about versions: it passes what each side says.

What the relay does with a message it does not know, today:

- **From the agent**, a request whose method is not `initialize`, `ping`, `logging/setLevel`, `*/list` or a
  notification is an "act": it is judged by the server's MCP rules under its method's name, like a tool call
  (`McpConnection.acts`; without rules: allowed and recorded). Notifications pass.
- **From the server**, everything that is not the answer to a request the relay tracks passes unread: requests of the
  server to the agent (`sampling/createMessage`, `elicitation/create`, `roots/list`), notifications, anything else.
  The agent's answers to such requests pass back unread too. **This is the gap the new revisions widen.**

## Revision 2025-11-25

| Change | What | The relay today | Security meaning | Decision |
|---|---|---|---|---|
| URL mode elicitation (SEP-1036) | `elicitation/create` with `mode: "url"`, `url`, `elicitationId`; the client opens the URL in the human's browser after consent; `notifications/elicitation/complete`; error `-32042` URLElicitationRequired with the elicitations in `error.data` | passes the request, the notification and the error unread | a server sends the human to a page of its choice (phishing, a login that hands a token to the server, a payment); the agent's UI is the only check | **rule: ask** (see "Server requests" below); the URL's host is in the question; `-32042` errors are judged the same way |
| Form elicitation: titled/untitled single and multi-select enums, defaults (SEP-1330, SEP-1034) | schema shapes of `requestedSchema` | passes | a form the human fills in; the spec forbids asking for secrets in form mode, nothing enforces it | **rule: ask** (with the form's message and fields in the question) |
| Sampling with tools (SEP-1577) | `sampling/createMessage` takes `tools` and `toolChoice`: the server drives a tool loop on the client's model | passes | the server spends the human's model budget and steers the model; with `includeContext: "thisServer"/"allServers"` (soft-deprecated) the client puts its conversation, or every server's context, into a prompt the server reads | **rule: ask**; the question says when `includeContext` asks for context |
| Tasks, experimental (SEP-1686) | `tasks/get`, `tasks/result` (blocks until done), `tasks/list`, `tasks/cancel`, `notifications/tasks/status`; a request is "task-augmented" with `params.task`; also the server may make task-augmented requests to the client and poll the client | `tasks/*` from the agent are "acts" (judged by name: a strict allow-list ruleset refuses them); the result of a task arrives as the answer to `tasks/result`, which the relay counts as a call of a tool named `tasks/result` | **an untrusted tool's result came in without tainting the run** (the taint rule names the tool, the answer named `tasks/result`) | **implement**: a task's id is tied to the call that made it; its result is recorded and taints as that tool's; an unknown task's result taints as any untrusted tool of the server would; `tasks/*` bookkeeping passes (the call itself was judged) |
| Icons on tools, resources, templates, prompts (SEP-973) | `icons: [{src, mimeType, sizes, theme}]`; `src` is an https or data: URL | the pinned definition (McpToolPins) leaves `icons` out | a client that shows icons fetches the URL (a tracking pixel; a data: SVG); a server can change them after it was trusted | **pin**: `icons` and `execution` join the pinned keys (absent keys change no digest: existing pins stay valid) |
| Tool name guidance (SEP-986) | names 1-128 of `A-Z a-z 0-9 _ - .` | the relay's TOOL_NAME already allows these plus `:` and `/` | none new | pass |
| `Implementation.description` | text in `serverInfo` | passes | display only | pass |
| JSON Schema 2020-12 default dialect (SEP-1613) | `inputSchema` without `$schema` is 2020-12 | the relay does not validate schemas | none for the relay | pass |
| Input validation errors as tool errors (SEP-1303) | servers answer `isError: true` instead of `-32602` | recorded as before | none | pass |
| OIDC discovery, incremental scope (`WWW-Authenticate`), Client ID Metadata Documents, RFC 9728 alignment | HTTP authorization | sandbox-ai runs no remote HTTP server behind OAuth: its servers are stdio (containers) and Burp's loopback endpoint (no auth). An agent's own remote MCP servers go through the network proxy, not the relay | the agent's OAuth flows: a browser question, the callback relay (`oauth_relay.py`), as before | pass (nothing in the relay); noted for oauth_relay: a CIMD client id is a URL, nothing changes for the callback |
| 403 for an invalid Origin (Streamable HTTP) | server side | `mcp_http.py` sends no Origin | none | pass |
| SSE polling (SEP-1699, #1847) | an HTTP server may close a response stream before the answer and expects the client to resume with GET and `Last-Event-ID` | `mcp_http.py` reads one answer; a request whose stream ends without its answer was never answered (the agent waits for its own timeout) | availability | **implement**: such a request is answered with an error that says why; resumption is not implemented (Burp's extension does not poll) |

## Revision 2026-07-28 (current)

The big one: MCP becomes stateless. Every request carries its version and the client's capabilities in `_meta`;
there is no `initialize`; servers answer `server/discover`; server-to-client requests are gone, replaced by results
that ask for input (MRTR) and a retry of the request.

| Change | What | The relay today | Security meaning | Decision |
|---|---|---|---|---|
| No handshake (SEP-2575) | `_meta["io.modelcontextprotocol/protocolVersion"]` and `.../clientCapabilities` on every request (required, else `-32602`), `.../clientInfo` optional; results carry `.../serverInfo` in `_meta`; `UnsupportedProtocolVersionError` `-32022` with `data.supported` | requests pass; the capability check of the handshake (hiding resources/prompts a server advertises and lists nothing for: the local-model fix) never runs | none, but the local-model fix is lost for modern clients | **implement**: the same check on the answer to `server/discover`, with the relay's questions carrying the client's own `_meta` |
| `server/discover` (SEP-2575) | servers MUST answer it: `supportedVersions`, `capabilities`, `instructions`, `ttlMs`, `cacheScope` | an "act": judged by the rules as a tool named `server/discover`, recorded as a call; refused while the kill switch holds for a server with its own network | none (it describes the server, as `initialize` does) | **pass** like `initialize` (no rule, no record as a call; passes the kill switch); the answer's capabilities are checked as above |
| The stdio era probe | a dual-era client sends `server/discover` first; a legacy server answers an error (python-sdk 1.30: `-32602`) and the client falls back to `initialize`; some legacy servers exit on any request before `initialize` (rmcp, per the TypeScript SDK's docs) | passes; a server that exits ends the agent's connection | availability: a server that dies on the probe dies for every connection | **implement**: once a server's answer (or end) showed it legacy, the relay answers later probes of that run itself (`-32601`), so the server is not killed again |
| MRTR, `InputRequiredResult` (SEP-2322) | `tools/call`, `resources/read`, `prompts/get` may answer `resultType: "input_required"` with `inputRequests` (`elicitation/create`, `sampling/createMessage`, `roots/list` as objects) and an opaque `requestState`; the client retries the request (new id) with `inputResponses` and `requestState` | passes as a normal result (recorded as the call's result) | **the same requests as the old server-to-client ones, now inside a result**: unjudged | **rule: ask** for every input request (as the legacy requests); refused, the agent gets the call's error instead of the requests; the retry of an allowed call with the server's `requestState` is not asked again |
| `resultType` required on results | `"complete"`, `"input_required"`, extensions add more (`"task"`, the files extension's `"upload_required"`) | passes | an unknown `resultType` is a new way for a server to make the client act | the relay's own answers carry `resultType: "complete"` on modern requests; results with a `resultType` the relay does not know are recorded |
| `subscriptions/listen` (SEP-2575) | one long-lived request; the server acknowledges (`notifications/subscriptions/acknowledged`) and tags each notification with `_meta["io.modelcontextprotocol/subscriptionId"]`; replaces `resources/subscribe` and HTTP GET | an "act" (judged by name, like `resources/subscribe`), its notifications pass; the relay's own `notifications/tools/list_changed` (sent when a late "allow" brings tools back) has no subscription id, so a modern client ignores it | none new | **pass as an act** (unchanged); the relay's list-changed notice goes, tagged, on each listen stream that asked for `toolsListChanged` |
| Removed: `ping`, `logging/setLevel`, `notifications/roots/list_changed`; log level per request (`_meta .../logLevel`) | | `ping`, `logging/setLevel` pass (still in use by legacy clients) | none | pass |
| Tasks moved to the extension `io.modelcontextprotocol/tasks` (SEP-2663) | `CreateTaskResult` (`resultType: "task"`), `tasks/get` (status, `inputRequests` when `input_required`, the `result` when completed), `tasks/update` (the client's `inputResponses`), `tasks/cancel`; `tasks/result` and `tasks/list` gone | as for 2025-11-25 | as for 2025-11-25, plus input requests inside `tasks/get` | **implement**: as for 2025-11-25; `inputRequests` in a task's status are judged like MRTR's |
| `x-mcp-header` (SEP-2243), `Mcp-Method`, `Mcp-Name` | HTTP: tool parameters mirrored into `Mcp-Param-*` headers; standard headers required; `HeaderMismatch` `-32020` | stdio relay: not concerned. `mcp_http.py` sends none of these | a header value from a tool argument; the spec's rules (token syntax, no CR/LF, primitives only) are the client's to enforce | `mcp_http.py`: **implement** `MCP-Protocol-Version` from `_meta`, `Mcp-Method`, `Mcp-Name`, no session id for modern requests; `x-mcp-header` **not** implemented (Burp's tools have none; a server that needs them answers `-32020`, which reaches the agent); the annotations are part of `inputSchema`, so a change of them is a changed pinned definition (asked) |
| No sessions, no `Mcp-Session-Id`, no resumability (SEP-2567, SEP-2575) | HTTP | `mcp_http.py` keeps the session of legacy clients | none | modern requests carry no session header |
| HTTP era fallback | a modern client reads the body of a `400`: a modern JSON-RPC error means "modern server" | `mcp_http.py` turns every non-200 answer into its own `-32603` error, so a modern error (`-32022`) became an unrecognized one and the client fell back to `initialize` against a modern-only server | availability | **implement**: a 4xx answer whose body is a JSON-RPC error for the request is passed on as it came |
| `ttlMs`, `cacheScope` on list and discover results (SEP-2549) | caching hints | pass; the relay may take tools out of a list (denied, changed): the agent may keep its list for `ttlMs`; the relay's list-changed notice (above) asks it to list again | none (the relay judges every call anyway) | pass |
| Resource not found `-32602` (was `-32002`) | | passes | none | pass |
| Error code ranges | `-32000..-32019` legacy, `-32020..-32099` the spec's | the relay answers with `-32000` (implementation-defined, allowed) | none | keep `-32000` |
| `iss` validation, `application_type`, credentials per issuer, DCR deprecated in favour of CIMD | HTTP authorization | not in the relay | the agent's own OAuth | pass |
| Deprecated: Roots, Sampling, Logging (SEP-2577), HTTP+SSE, `includeContext` values | still in force for at least twelve months | | | the rules for sampling and roots stay (ask) |
| `$ref` resolution rules, bounds for composition keywords (SEP-2106) | a client must not fetch a network `$ref` | the relay does not resolve schemas | none for the relay | pass |
| OpenTelemetry `traceparent`/`tracestate`/`baggage` in `_meta` (SEP-414) | trace context in requests | passes | a client with a tracer would send trace ids to servers; python-sdk 2.x always creates spans (no-op without an OpenTelemetry SDK, which no catalog image installs) | pass; telemetry stays off: no catalog image installs an OpenTelemetry SDK or exporter (the python-sdk 2.x lock carries `opentelemetry-api` only) |

## Lists and contents: pinned and tainted like tools (decision 2026-12-01)

The user, 2026-12-01: what a server lists as prompts, resources and resource templates is as much text for the model as a
tool's description, and what it gives when they are read is as much its text as a tool's result. Both eras
(2024-11-05..2025-11-25 and 2026-07-28) have the same methods and the same result keys; the 2026-07-28 ones add
`resultType` and the `_meta` of the request, which changes nothing here.

| Method | What the relay does with the answer | Pinned / tainted |
|---|---|---|
| `tools/list` | as before | pinned: name, title, description, input and output schema, annotations, icons, execution |
| `prompts/list` | each page checked as a `tools/list` page (names and descriptions, the arguments' schemas) | **pinned** per project: name, title, description, arguments, icons |
| `resources/list` | the same | **pinned**: uri, name, title, description, mimeType, annotations, icons (not `size`: a file grows) |
| `resources/templates/list` | the same | **pinned**: uriTemplate, name, title, description, mimeType, annotations, icons |
| `prompts/get`, `resources/read` | the act is judged as before; its result (also an error's text) is recorded | **taints** the run when the server is untrusted (some rule marks results of one of its tools untrusted, whatever the tool pattern: its contents are not a tool's result) |
| `notifications/message` (logging), `notifications/progress` (its `message`), `notifications/resources/updated` (anything beside `uri` and `_meta`: contents, title) | passes | **taints** as above, before the agent reads it; a notification without text (`list_changed`, a bare `uri`) taints nothing |

A list is pinned like the tools': the first list of a server passes and is pinned after the run (trust on first use; a
list the server gave **empty is pinned empty**, so an entry that appears later is new and asked about - also the one the
relay's own capability question at the handshake saw empty); a later new or changed entry, or one the hidden-text
checker finds something in, is asked about (approval kind `mcp-tools`, with `list` naming the kind, the definitions
before and after); denied, the entry leaves the list and `prompts/get` of it, `resources/read` of the resource (or of any
URI that starts with a refused template's fixed part) are refused; "Allow always" pins the new list for the project.
Pages (`nextCursor`) are noted as one list, as for tools. The pins are files of their own beside the tools' pin
(`NAME.prompts.json`, `NAME.resources.json`, `NAME.resourceTemplates.json`; `sandbox-ai mcp tools NAME` shows them,
`--repin` pins the last-seen lists of every kind, `--forget` drops them all).

## Extensions (negotiated in `capabilities.extensions`)

| Extension | What | Security meaning | Decision |
|---|---|---|---|
| `io.modelcontextprotocol/tasks` | above | above | above |
| `io.modelcontextprotocol/ui` (MCP Apps) | a tool's `_meta.ui.resourceUri` names an HTML resource the host renders in a sandboxed frame | server-made HTML in the client; terminal agents render none | resource reads are acts (judged) as before; pass |
| `io.modelcontextprotocol/skills` | `skills/list`, `skills/get`, `resources/directory/read`: SKILL.md instructions for the model | instructions into the model's context, like a tool description, but not pinned | acts (judged by name, recorded) as before; pinning skills like tool definitions is left open |
| `io.modelcontextprotocol/events` | `events/list`, subscriptions with arguments; deliveries by stream, poll or webhook | content of upstream systems into the agent (untrusted, like a tool result); a webhook is a URL the server calls | acts (judged by name) as before; open: taint on event deliveries |
| `io.modelcontextprotocol/files` (experimental, File Uploads working group; **Claude Code 2.1.325 implements its uploads over 2026-07-28**) | a tool argument marked `x-mcp-file` is filled by the client (metadata, or inline base64 `data`); the server answers `resultType: "upload_required"` with upload URLs, headers and `requestState`; the client PUTs or POSTs the file there and retries | **the client sends a file of the human's to a URL the server chose, outside JSON-RPC**; inline data goes in the call's arguments (which the relay shows and judges) | **rule: ask** on `upload_required` (the hosts and file names in the question); refused, the agent gets the call's error; the upload itself still goes through the sandbox's network proxy (its allow-list), a second barrier |
| Auth extensions (client credentials, enterprise-managed) | HTTP authorization | not in the relay | pass |

## Version negotiation through the relay

The relay is transparent: it neither offers nor rewrites versions. What happens is decided by the two ends:

| Agent (client) | Server | Through the relay |
|---|---|---|
| legacy (offers 2025-06-18 or 2025-11-25 in `initialize`) | legacy (python-sdk 1.30: knows 2024-11-05 .. 2025-11-25) | works; the server answers the offered version if it knows it, else its newest (1.30: 2025-11-25) |
| legacy | dual-era (python-sdk 2.x `MCPServer`, our own servers after this change) | works: `initialize` selects legacy semantics |
| dual-era (python-sdk 2.x `Client` default `mode="auto"`; TypeScript SDK `versionNegotiation: {mode: "auto"}`) | legacy | the probe `server/discover` passes (no longer judged as a tool); python-sdk 1.30 answers `-32602`, the client falls back to `initialize`: works. A server that exits on the probe: the first connection of the run ends (the TypeScript SDK probes on a sibling process, so it survives); afterwards the relay answers the probe itself and the server is not killed again |
| dual-era | dual-era or modern | works statelessly; the relay judges calls as before, judges MRTR input requests and uploads (new), checks the discover answer's capabilities |
| modern only (a pin, `mode: {pin: "2026-07-28"}`) | legacy | fails, as the spec's matrix says (the server rejects requests without `initialize`, or the probe fails); nothing the relay can fix without speaking legacy to the server on the agent's behalf, which it does not |

Agents: Claude Code 2.1.325 bundles the TypeScript SDK 2.x (it knows `2026-07-28`, `server/discover`, the tasks,
ui, skills and files extensions; its handshake list is 2025-11-25 .. 2024-10-07; the SDK's default negotiation is
legacy - whether Claude Code switches it to `auto` for stdio servers could not be read from the bundle). Codex
(rmcp), OpenCode, the others: not determined here. Either way the relay now handles both eras.

## Server requests: the security decision

Everything a server asks the agent's side to do - legacy requests on the server's stream, MRTR `inputRequests`,
`-32042` URL elicitations, a task's `inputRequests`, the files extension's `upload_required` - is judged by the
server's MCP rules under the request's method (`elicitation/create`, `sampling/createMessage`, `roots/list`,
`files/upload` for an upload; `tasks/*`, `ping` and notifications are bookkeeping and pass):

- Only rules whose tool pattern names such a method count (the pattern has a `/`: `elicitation/create`,
  `sampling/*`); a rule for `*` (every tool) does not, because the human who allowed every tool of a server did not
  thereby allow it to send them to a web page or to drive their model.
- **When no rule decides, the human is asked** (kind `mcp`, the server's name, the request's method as the "tool",
  its parameters as the arguments, a reason that says what the server wants: "opens https://host/... in your browser",
  "has your model answer, with its conversation as context", "a list of your folders"). "Allow once" and "Allow
  for this run" work as for tool calls; "for this run" covers the same server, kind and host for the run.
- **"Allow always" remembers it for the project** (the human's decision, 2026-11-25): exactly that server and that
  kind - `mcp:SERVER:METHOD`; for a URL elicitation or an upload also the one host of its URL
  (`mcp:SERVER:METHOD@HOST`, never a wildcard of hosts; a URL that parsers read differently - a user part, a
  backslash, blanks - or an upload to several hosts cannot be named so and is allowed at most for the run);
  sampling and roots the kind only. It goes where "always" answers go (`~/.config/sandbox-ai/approved.json`,
  `mcp_requests` of the project), is listed under Approvals > Inspection > Remembered (app), Remembered answers
  (web) and `sandbox-ai approvals remembered`, and is forgotten there (Forget, `sandbox-ai approvals forget PROJECT
  ENTRY`). At the project's later starts the run's relay lets such a request through where no rule decided (a rule
  that denies or asks holds over it); records name it rule `(remembered)`, ruleset `approved.json`.
- **One judging point: the run's relay.** An agent's MCP traffic passes the server's own gateway (`mcp_serve` on the
  host) and then its run's relay (the supervisor's, with the run's broker, taint and project). Server requests are
  judged in the run's relay only: the launcher gives it the rules naming such methods (`request_rules`) and the
  project's remembered entries; the server's own end records them (`decision: pass`) and passes them on - judging
  there too would ask twice, and without an approvals folder of its own (no ruleset with MCP rules) it refused
  them all.
- A ruleset whose MCP default is `deny` denies them.
- Recorded in `mcp-calls.jsonl` (event `server-request`: method, decision, rule, the question) and with it in the
  run's report; the agent's answer to an allowed legacy request is recorded too (event `server-answer`: bytes, an
  elicitation's action; never the content).
- Refused: a legacy request is answered by the relay (an elicitation with `{"action": "decline"}`, the others with an
  error naming sandbox-ai and the reason); an MRTR or upload result is replaced by the call's error (a tool call: an
  `isError` result; others: a JSON-RPC error), so the agent does not see what was refused.
- Lines from the server the relay cannot read (not one JSON message, a key given twice in a message with a method)
  that could carry a request are not passed on; a JSON-RPC batch from the server with a request in it is not passed on
  (MCP has no batches since 2025-06-18). Only the run's relay drops them (the server's own end passes them to it).
  An unreadable line still taints the run for the untrusted calls open then (fail closed); with exactly one request
  open, that one is answered at once ("the server's answer could not be read (too deep or too long) and was not
  passed on"), with several none (their answers may still come) and each the server leaves open gets that reason
  when it ends. Recorded (event `dropped`, the open ids) and counted in the report.

## What sandbox-ai does (this change)

1. The relay (runtime.py): the decisions above - `server/discover` passes and is checked like `initialize`, era
   memory, server requests judged (legacy and MRTR, `-32042`, tasks' input requests, `upload_required`), task results
   taint as their tool's, `tasks/*` bookkeeping passes, the list-changed notice on listen streams, `resultType` on the
   relay's own modern answers, `icons` and `execution` pinned.
2. Our servers (demo, helper, team board, bridge): dual-era - `initialize` answered with the client's version when
   they know it (2025-11-25, 2025-06-18, 2025-03-26, 2024-11-05), else 2025-11-25; modern requests (2026-07-28 in
   `_meta`) answered statelessly with `resultType`, `serverInfo` in `_meta`, `ttlMs`/`cacheScope` on lists;
   `server/discover`; an unknown modern version `-32022` with the supported list; a modern request without its
   required `_meta` `-32602`.
3. Our clients (`mcp check`, the build smoke): offer 2025-11-25 (the newest handshake revision; servers answer their
   own) and say which version the server answered.
4. `mcp_http.py`: modern headers, 4xx JSON-RPC errors passed on, an answer stream that ends early answered.
5. Lists and contents (decision 2026-12-01, "Lists and contents" above): `prompts/list`, `resources/list` and
   `resources/templates/list` are pinned like `tools/list` (`McpGateway.vet_list`, the host's `mcp_pins.py`, the pin
   store's `NAME.KIND.json`), changes asked about as a changed tool is; the results of `resources/read` and `prompts/get`
   and the text of `notifications/message`, `/progress` and `/resources/updated` taint the run of an untrusted server.
6. The catalog: see "SDK 2.x" below.

## SDK 2.x

### python-sdk (v2.0.0 2026-07-28 .. v2.3.0 2026-10-02; v1.30.0 maintained)

What breaks a v1 server (migration guide, "changes almost every project hits"): `mcp.server.fastmcp.FastMCP` is
`mcp.server.mcpserver.MCPServer`; camelCase fields are snake_case (`inputSchema` -> `input_schema`); `mcp.types` moved
to `mcp-types` (re-exported) and lost aliases; `McpError` -> `MCPError`; resource URIs are `str`; `httpx`/`httpx-sse`
replaced by `httpx2` (a server that imports `httpx` itself must now require it); transport parameters (`host`,
`port`, `stateless_http`, ...) moved from the constructor to `run()`; the constructor's positional order changed
(`MCPServer("x", "instructions")` silently sets the title); sync handlers run on a worker thread; `MCP_*`
environment variables are no longer read; `ctx.elicit()`/sampling raise `NoBackChannelError` on 2026-07-28
connections; lowlevel `Server` decorators replaced by `on_*` constructor parameters; default server name
`mcp-server`, empty version unless given; OpenTelemetry API is a dependency (spans no-op without an SDK; no switch for
`traceparent` injection when a tracer provider is configured). An `MCPServer` serves both eras on stdio (it answers
`initialize` and `server/discover`).

### typescript-sdk (2.4.0; 1.32.2 maintained)

Split into `@modelcontextprotocol/server`, `/client`, `/core`, `/node`, `server-legacy` and a codemod; the client's
negotiation default is legacy (`versionNegotiation: {mode: "auto"}` probes, on stdio with a sibling process);
`createMcpHandler` serves both eras. The catalog's Node servers pin upstream packages with their own SDK lock; they
stay as they are (their upstreams decide when to move).

### The catalog's plan

Per server in the MCP repo's `docs/sdk2-plan.md` (branch feature/mcp-sdk2). In short: calculator, tasks and exec
moved to `mcp==2.3.0` (the reviewed lock of servers/osint-mcp: the same versions and hashes); their `tools/list` is
byte-identical to 1.30's, so pins in sandbox-ai stay valid. What made the rest more than a rename, found by running
them: 2.x hides the text of every tool exception but `ToolError` ("Error executing tool NAME"), so each server's own
error class must become a `ToolError` too; 13 servers import `httpx`, which 2.x no longer installs; `files` and
`code-search` bound regular expressions with `SIGALRM`, which does not work in 2.x's worker threads for sync tools;
`binwalk` and `capa` use the lowlevel `Server`, whose API changed. Those stay on 1.30 (maintained) until their step is
done; the network and binary-heavy ones move one CI run at a time. Also found: a 2.x server keeps a stdio process in
the era of its first request (an `initialize` after a modern request is refused with `-32022`) - no matter for the
relay, which starts one server process per agent connection.

## What CI and live runs must prove

- An agent that probes (`server/discover`) reaches a 1.30 server and a 2.3 server through the relay (the e2e tests
  here use recorded message sequences; a live run with Claude Code 2.1.325 and with the python-sdk 2.3 client is the
  proof against real ends).
- Elicitation, sampling, roots and uploads from a real server reach the human as questions (the app's and the web's
  approval pages show kind `mcp` with the method as the tool: no new page, but the reason text is new).
- The catalog's migrated servers pass their smoke in CI (built images).
