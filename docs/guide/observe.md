# Logs, activity and privacy

[Deutsch](de/observe.md) · [Guide index](README.md) · [README](../../README.md)

What you can see of a run (logs, activity, reports), schedules, telemetry, and the privacy check before a push.

**Contents of this page**

- [Egress and file access logs](#egress-and-file-access-logs)
  - [A start's own logs](#a-starts-own-logs)
- [Agent activity](#agent-activity)
- [Telemetry of the agents](#telemetry-of-the-agents)
- [Privacy check before publishing](#privacy-check-before-publishing)
  - [What the agent publishes through an API](#what-the-agent-publishes-through-an-api)
  - [The agent's pre-check](#the-agents-pre-check)
- [Reports](#reports)
- [Scheduled runs](#scheduled-runs)

**At a glance**

- **Logs:** `--log-dir DIR` writes JSON lines of every dropped destination (`egress-denied.jsonl`), every process (`processes.jsonl`) and every file change (`files.jsonl`) ([Egress and file access logs](#egress-and-file-access-logs)).
- **Activity:** prompts, tool calls, files and network per run ([Agent activity](#agent-activity)); `sandbox-ai report` writes a report as Markdown, HTML or PDF ([Reports](#reports)).
- **Privacy check:** every `git push` and every publication is scanned for secrets and private data before the server sees it ([Privacy check](#privacy-check-before-publishing)).
- **Telemetry** of the agents is always off ([Telemetry](#telemetry-of-the-agents)); `sandbox-ai schedule` starts an agent on a timetable or a trigger ([Scheduled runs](#scheduled-runs)).

## Egress and file access logs

`--log-dir DIR` (mode `0700`, outside workspaces) writes JSON lines (the
proxy's `connections-*.jsonl` is described in
[Connection proxy](network.md#connection-proxy); without `--log-dir` it, and the
egress log, go to `~/.local/state/sandbox-ai/logs/PROJECT-HASH`, but file
access is not logged):

- `egress-denied.jsonl`: each dropped destination (address, TCP/UDP, port;
  first occurrence) and each lookup of a name that is not allowed. With
  logging, lookups go to a stub on `127.0.0.1:53` inside the sandbox that
  records the name and answers NXDOMAIN.
- `processes.jsonl`: every process that appears in the sandbox with its
  PID, parent and command line (polled twice a second, so very short-lived
  processes can be missed). Written whenever a log directory is in use,
  including the default one. With [`redact_activity`](#redaction-of-the-records)
  on, command lines are masked by value for every `--env` and `--secret-env`
  variable and the canary tokens, and redacted like the
  connection log (token formats, passwords in URLs, `--token`/`--password`-style
  options); off they are as the process had them;
  rotated at 128 MiB during the run ([disk space](sessions.md#disk-space-what-sandbox-ai-keeps-and-gc)).
- `files.jsonl`: `write`, `create`, `delete`, `move-from`, `move-to` per file
  under the workspaces, `/root`, `/tmp` and every mount (inotify; the same
  action on a path again within 30 seconds is not logged again; rotated at
  128 MiB). Reads are summed: one record per folder and 30 seconds
  (`{"action": "read", "folder", "reads", "files", "names"}` - the first five
  names); they were 99 % of the log. `sandbox-ai defaults set file_reads files`
  logs each file's read as before, `off` none. inotify has no process ID; `/usr` and
  `/etc` reads are not recorded. Watches count against the host user's
  `fs.inotify.max_user_watches`; when exhausted, one error is logged.
- `tools.jsonl`: every call of the agent's own tools with its decision, when
  rulesets have rules for them ([rulesets](approvals.md#rulesets)); rotated at 128 MiB.

The collectors run in the supervisor outside Firejail; the directory is
hidden from the agent. With real DNS (`--dns`) names resolve, so they no
longer appear as denied lookups. The logs that grow are rotated and compressed while a run runs, and `sandbox-ai gc` compresses those of ended runs ([disk space](sessions.md#disk-space-what-sandbox-ai-keeps-and-gc)). `activity.jsonl` holds the timeline of what the agents did (see
[Agent activity](#agent-activity)).

**Who was refused.** Every record of the connection log, every refused
lookup and every packet the firewall dropped names the process behind it:

- `process`: `pid` as the sandbox's supervisor sees it and `ns_pid` as the
  agent's own tools show it, `comm`, `argv` (at most 32 arguments and 2,000
  characters, redacted like `processes.jsonl`), `exe`, `cwd`, `uid`,
  `parents` (the names of up to four ancestors, for example `bash`,
  `claude`, `tmux: server`) and `start`, the start time that tells the
  process apart from a later one with the same PID.
- `sandbox`: the run, the agent, the backend, the role (`agent`, or
  `mcp-server` for an MCP server's sandbox) and the pod or session, if any.

**What was sent.** A refused connection also records what the client sent:
the server name (`sni`) and `alpn` of a TLS ClientHello, or the
`request_line` and `http_host` of plain HTTP. A refused HTTP request records
its headers (the logins masked only with redaction on). `--log-debug` (or
`"log_debug": true` in the project file) adds more: the bodies of refused
requests up to the body limit, the ClientHello's TLS versions, cipher count
and extensions, and for the process its whole chain of ancestors with their
command lines and the sockets it holds. Redaction applies in debug mode too.

The MCP gateway records the calling process only where its relay runs on the
host, as it does for catalog image servers: the kernel names the process at
the other end of the socket (`SO_PEERCRED`). A relay inside a server's own
sandbox sees no process of another sandbox, and which agent sandbox connected
is not known there.

`sandbox-ai logs` (default: the wizard's log directory of the current project)
counts blocked targets and file events and proposes, for each blocked target,
the option that would allow it: a host set for known hosts, `--profile frontier`
for model APIs, `--allow-host` for other names, `--allow-tcp IP:PORT`,
`--allow-host-port` for this host's loopback, or `--allow-net IP`. Every
suggestion widens the sandbox, so review it first. Names and paths come from
the agent: they are shown with every control character escaped, and a name
that is not a valid host name gets no suggestion.

It also summarizes what the connection log and `processes.jsonl` recorded:
HTTP requests per host, pushes checked and refused, model API calls with the
token usage they reported (Anthropic and OpenAI-style responses, streamed or
not), which credential headers went to which host (names only; values are
redacted in the log), refused connections, the programs started, and the tool
calls of the MCP servers started with `sandbox-ai mcp` (from their
`mcp-calls.jsonl`, with how many were not allowed outright). It ends with the
newest refusals: what, why, the process and its command line, the sandbox and
what the client sent.

A connection the sandbox allowed that the host could not make - its
destination refused it, did not answer, reset it, or was unreachable from the
host - is no refusal: the proxy records how it failed (`"failure"`: refused,
timed out, reset, unreachable; `"errno"`: `ECONNREFUSED` ...) and the run's
pinned names of the address (`"names"`), and `sandbox-ai logs`, the activity
timeline, the report and the app's Connections page say "did not answer from
the host (connection refused: ECONNREFUSED) - not refused by the sandbox",
with the address as `18.190.81.45:443 (upload.pypi.org)`. Look for the cause on
the host's network (its firewall, routing, the destination itself), not in a
rule of the sandbox. A record from before 0.2.5 is read the same by its
`connect: ...` error.

### Redaction of the records

- By default the records keep exactly what the agent sent and received: the
  connection log, the LLM traffic log, the MCP calls, `processes.jsonl` and the
  Activity timeline show a request to a model API as it was sent - a
  `session_id`, a `signature` or a `max_tokens` given as a string included - and
  the `Authorization`, `Cookie` and `Set-Cookie` headers and any token in a body
  as they are (before 0.2.77 the login headers were masked even then). **The
  logs then hold credentials in clear text.** They are files of your own on the
  host, hidden from the sandbox (the agent's Firejail blacklists the log
  directory); turn redaction on if that is too much.
- `sandbox-ai defaults set redact_activity true` redacts them: token shapes,
  values under key names such as `api_key`, `session_id`, `signature` or
  `cookie`, and login headers become `[redacted]`. In the app: Settings,
  *Redact the activity records*; in the web interface: Defaults. One start:
  `--redact-activity`, or `--no-redact-activity` against your default. The
  app passes its setting on to a start on another host.
- Redaction off means **nothing** is masked, in no record (since 0.2.78 the
  timeline and the process log too): also the keys and
  tokens the proxy adds (`--llm`, `--api-key`, `--publish`, Git logins - the
  upstream view shows them as they went out), the start's secrets
  (`--secret-env`, Git tokens, MCP secret variables, logins given while it
  runs), tokens the secret guard found and the canary tokens - in the connection
  log, the LLM traffic, the MCP calls (their error texts and the hooks' record
  too), the Activity timeline (the events of a session's shell, a browser or a
  bridge follow the run's setting too), `processes.jsonl`, the process behind
  a connection, and the canary log. With redaction on they are masked in every
  form the secret guard searches. The MCP server's own error output
  (`supervisor.log`) stays masked, as does the launcher's own log.
- A change applies from the next start. Records already written stay as they
  were; turning redaction on hides more from then on, turning it off shows more
  from then on. Never a record, so redacted either way: questions and approval
  texts (also the command line of the process that asks), safeguard warnings,
  notifications, the launcher's own log, error messages, `sandbox-ai report`
  (an export you may hand on), and what the agent is told.
- The app (Activity, Connections, LLM traffic), the web interface and the
  command line show the records as stored.

### The server's answer, and the TLS proxy

- The connection log keeps each answer beside its request: status line,
  headers and body, gzip and deflate unpacked (`br` and `zstd` where Python has
  a module for them; else as received, base64), the size on the wire kept. A
  body is kept up to **512 KiB** (`response_body_limit`, in KiB, 1 to 65536);
  a longer one is cut and says so (`"truncated"`, `"limit"`), its size kept.
  Binary bodies are kept up to that too; **images, video and audio** only with
  `sandbox-ai defaults set response_media true` - else the record holds their
  type, size and SHA-256 and why (found by `Content-Type` and by the first
  bytes). A stream is kept as it passes, never held back; the answers kept at
  once are bounded.
- The app's Connections page shows the request, the **Response** pane (status,
  headers, body: JSON indented, event streams as events, binary as a hex dump;
  search, copy, *Save body as...*; the box *Response* hides it) and, with
  `tls_debug`, the **TLS proxy** pane. Command line:
  `sandbox-ai logs DIR --connections --response`; the web interface: Logs,
  *Requests and answers*.
- `sandbox-ai defaults set tls_debug true` (off by default; from the next
  start) adds to each record `tls_proxy`: what the proxy negotiated with the
  server and the agent (version, cipher, ALPN, the certificate chain and how it
  was checked), its decisions, what it changed in the request, the timings
  (the proxy does not resolve names: `dns_ms` is null) and the exact answer
  where the proxy answered the agent itself (a 403, a 402, a reset); `--proxy`
  shows them.

### A request as the agent sent it

A record of the connection log holds the request as it went on: the body after
the proxy's own steps (the `--llm` server's sampling parameters, the budget's
`stream_options.include_usage`, OpenRouter's `usage.include`, the loop guard's
edits), the agent's own headers (a placeholder key; the key the proxy put in
is in the record only with redaction off) and sandbox-ai's own fields (run, rule, verdict, timing, ...). It also keeps
the minimal difference the proxy applied - `request.changes` for the body,
`request.header_changes` for the headers, the LLM traffic log's `changes` (a
login's value is `[redacted]` with redaction on). Three views:

- **As recorded:** the record as written.
- **As the agent sent it:** the agent's own request - its headers and its body
  with every change of the proxy taken back - and none of sandbox-ai's own
  fields.
- **As forwarded upstream:** the body that went on, with the proxy's changes
  named (`proxy_changes`, `proxy_headers`).

The app's Connections (with *Parsed* on) and LLM traffic pages have a *Show the
request* box for them (the choice is kept for the next start); on the command line:
`sandbox-ai logs DIR --connections [--as-sent | --upstream | --response | --proxy] [-n N]`
and `sandbox-ai llm traffic ... --as-sent | --upstream`. What the proxy adds is
shown as it went out (masked only with redaction on); a record written before 0.2.76 keeps no changes, and its view says
so.

### The wire view, search and Copy as

Since 0.2.84 each request and its answer are shown as they went over the wire
by default - the app's Connections page, the web interface's *Requests and
answers* and `sandbox-ai logs DIR --connections`:

- The request line, the headers in the order and spelling the proxy wrote them
  to the server (its own changes in), duplicates kept, the body as sent with
  its chunk framing; the answer likewise, `100 Continue` heads first. *All*
  (the default), *Headers* or *Body* (`--part all|headers|body`).
- The credentials the proxy put in (`--api-key`, Git logins) are stars of the
  same length in the wire record, whatever `redact_activity` says; with it on,
  the secret headers read `[redacted]`.
- Not byte for byte, and said so: a body cut at the log's limit, one the log
  keeps decoded from gzip or deflate (shown decoded), text with bytes that are
  no UTF-8, an answer the model relay rewrote, a record before 0.2.84 (rebuilt
  from the parsed record: header order and spelling as parsed). Binary bodies
  are a hex dump with their size.
- *Parsed* (the app, the web; `--parsed`, `--as-sent`, `--upstream`): sandbox-ai's
  own representation instead, kept as your choice. `--wire`: the wire view as
  JSON lines.

**Search and filters:** the search looks for a text in the whole wire message of
request and answer (case-insensitive; a regular expression and match case on
request), marks it in the panes ("in this request: 1 of 3", the requests found),
steps across the requests (Next, F3, Shift+F3) and with *only matching* narrows
the table. The filter bar: a text (every word in the row; `-word` or `!word`
hides, `*.example.org` and `host:NAME` are hosts), Outcome (allowed, refused,
asked, passed by pentest-all, error, *problems*: every red and amber row),
Method (a connection's protocol too), Status (`404`, `4xx`, `none`), Kind (HTTP,
connections, TCP captures, UDP, DNS); *More filters*: protocol, content type,
size (`10k-2M`, `>10k`) and time (`10:15-11:00`, a time of day from the log's
start on, past midnight too). The active filters are chips above the table (×
removes one, *Reset filters* all), with "N of M shown". Ctrl+F: the search,
Ctrl+L: the filter, Esc empties a field. Kept across starts.
`sandbox-ai logs DIR --connections --grep TEXT [--regex] [--case] [--host H]
[--method M] [--status S] [--outcome O] [--kind K] [--content-type T]
[--size RANGE] [--time RANGE]` (`-n` counts what passed).

**Copy as curl command, Python script, Ruby script** (right-click, the request
pane's *Copy as...*, the web's buttons, `sandbox-ai logs DIR --connections
--as curl|python|ruby [--id ID]`; the id `CONNECTION.N` is on the `===` line):
the request as it went over the wire, ready to run - straight to the target,
not through the sandbox (its first comment says so).

- curl: one line, every body byte kept (`printf` into `--data-binary @-`),
  `--http1.1`, curl's own headers switched off, `--compressed` only where the
  request asked for it, `--insecure` only where the proxy did not verify the
  server either. Python: `http.client`, order, spelling and duplicates kept.
  Ruby: the request's bytes written to the socket as they were (Net::HTTP would
  change the names), the answer read with `Net::HTTPResponse`.
- A chunked body is sent whole with its `Content-Length`; a cut body is sent as
  far as kept, its length made to fit - both said in a comment.
- The credentials the proxy put in stay stars; a comment names each header to
  fill in. A real secret never reaches the clipboard.
- *Copy as hex dump* (`--as hex`): the request's bytes as offset, hex and ASCII.

### Connections that are no HTTP

Since 0.2.84 the proxy records what it relays without reading it as HTTP -
databases (PostgreSQL, MySQL/MariaDB, MSSQL, Redis, MongoDB), LDAP, SMB, FTP,
SMTP, POP3, IMAP, SSH, any TCP - plain, inside TLS it opened with the session
CA, and what parse safety off relays raw. What is allowed does not change.

- **Both directions, turn after turn**, with the time of each: the default view
  (the app's Connections page, the web's *Requests and answers*, `sandbox-ai
  logs DIR --connections`), text as it is, anything else as a hex dump.
  *Parsed* (on request): a light reading - PostgreSQL, MySQL and MSSQL queries,
  Redis commands, the lines of the mail and FTP protocols, MongoDB commands.
- **Labelled** (`protocol`): by the first bytes, else the port (said so).
  Filter: *protocol* in the app and the web, `--protocol postgres,redis`; the
  search reads the captured bytes too.
- **Copy as Python script** (a socket script that sends the client's bytes
  again, TLS where the proxy opened it) or **hex dump**: right-click, the web's
  buttons, `--as python|hex --id ID`.
- **Kept**: the first 256 KiB each way per connection (`sandbox-ai defaults
  set tcp_capture_limit KIB`, 0 to 65536; `0` records nothing; from the next
  start), cut and said so beyond. The bytes are in `capture-TIME-RUN.bin` beside
  the run's connection log (1 GiB per run, 1 GiB of such files per log folder;
  `sandbox-ai gc` ages them out with their run).
- What sandbox-ai put in itself (an `--llm` key, a Git login) is stars of the
  same length there, always; with `redact_activity` on, its patterns too.
- Not recorded: a connection passed through unopened (`--no-inspect`: only its
  encrypted bytes went by).

### UDP flows

The flows of the UDP relay (`--allow-udp`, see [UDP targets](network.md#udp-targets)) are records of their own
(`event` `udp`): the client, the pair, what it spoke (`protocol`: by the first bytes, else the port), the datagrams
and bytes each way, and each datagram as it went (`chunks`: direction, milliseconds since the flow began, its bytes).
A long flow is recorded in parts (each 30 s, or after a second of quiet).

- **The default view**: each datagram with who sent how many bytes when, then a hex dump (offset, hex, ASCII);
  *Parsed* (on request) reads SNMP - version, community or v3 user, PDU, request id, the OIDs and their values - and
  DNS - id, question, answers.
- **Search and filters** as for any connection: the search reads the datagrams and what *Parsed* says (a community,
  an OID, a DNS name); `--host`, `--outcome`, the size and time filters apply.
- **Copy as Python script** (a socket script that sends the client's datagrams to the target again, in order, and
  prints each answer) or **hex dump**: right-click, the web's buttons, `--as python|hex --id ID`.
- **Kept**: the first 256 KiB each way per flow (the setting `tcp_capture_limit`); a datagram beyond it is counted,
  one cut at it is kept in part - both said. An ICMP error to the relay's datagram (a closed port) is noted.
- **Who sent it**: the agent, or ARTEX (its own user), as for TCP.

### A start's own logs

`sandbox-ai logs NAME --supervisor` prints the newest lines of the start NAME's
`supervisor.log` (what its launcher and agent said: a session's, in
`~/.local/state/sandbox-ai/sessions/ID/`, or an MCP server's), `--launcher`
those of this machine's `launcher.log` (every sandbox-ai command writes it; no
NAME needed) and `--mcp-calls` the MCP tool calls one row each (time, server,
event, tool, decision, why, arguments: an MCP server's own, else those of the
start's log directory, which the runs of its project share). `--lines N` sets
how many (default 200; `0`: all that was read), `--errors` shows only the
errors and warnings of `--launcher` or `--supervisor`, `--follow` (`-f`) goes on
printing what is written until Ctrl+C, also across a rotation. A look reads at
most the last 8 MiB of a log and says so; what looks like a secret is masked as
in `launcher.log`, and every control character (bidi controls too) is shown
escaped. `--json` gives one look as JSON (`lines`, `size`, `end`,
`skipped_bytes`, `restarted`), and `--since BYTES` (an earlier look's `end`)
only what was written after it: how the app's and the web interface's log views
follow a log, also on a host over SSH. `sandbox-ai logs NAME --list` says which
of its logs a start has, where, and why not - a run without a kept start writes
to its terminal and has no `supervisor.log`, the approvals history is there
only while it runs (`sandbox-ai approvals history NAME`).

```bash
sandbox-ai logs brisk-otter --supervisor -f      # follow a session's supervisor.log
sandbox-ai logs --launcher -n 50                 # the newest 50 lines of launcher.log
sandbox-ai logs --launcher --errors              # only its errors and warnings
sandbox-ai logs mcp-fetch --mcp-calls            # an MCP server's tool calls as rows
sandbox-ai logs brisk-otter --list               # which logs it has, and why not
```

In the desktop app the right click on a start in *Sessions* (*Look inside >
Logs*) and on a terminal tab (*Logs*) opens each of these in a log viewer: the
supervisor log, the launcher log, the connection log, the MCP calls, the blocked
egress and file access (`sandbox-ai logs NAME`) and the approvals history; a log
the start does not have is greyed out with why. The viewer follows the end while
the log grows (*Follow*), finds with Ctrl+F (F3 and Shift+F3: next and
previous), wraps on request, copies, saves a copy and opens the run directory in
the file manager (this machine only); one window per start and log, raised when
it is open already. A start on a host is read there over SSH (a bounded tail; a
host whose sandbox-ai does not know these options yet is said to need an
update). The web interface's starts page has the same list (*Logs…*), read
only.

Beside it, *Look inside › Open in the file manager ▸* (a terminal tab: *File manager ▸*) opens one of the start's
folders on the Files page: each workspace, its HOME, its run directory - for a start on a host over SFTP there.

## Agent activity

`sandbox-ai activity` shows what the agents did in a sandbox as one timeline:
your prompts, their replies, every tool call with its arguments, result and
duration, the shell commands, file changes, connections allowed and refused,
approvals, MCP tool calls, the session's start, pause, resume, attach and end,
and the tokens of each turn. Subagents (Claude's Task/Agent tool, the agents
Codex spawns, OpenCode's task sessions) appear under their own name.

While an agent sandbox with a log directory runs (`--log-dir`, or the default
one the connection proxy keeps unless `--no-proxy`), the launcher collects the
timeline into `activity.jsonl` in that directory. It reads the agents' own
transcripts in the sandbox HOME and sandbox-ai's logs:

| Source | Read from | Format checked against |
|---|---|---|
| Claude Code | `~/.claude/projects/*/SESSION.jsonl`; subagents in `SESSION/subagents/agent-*.jsonl` | 2.1.317 |
| Codex | `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`, `~/.codex/archived_sessions/` (legacy and paginated history) | rust-v0.77.0 to rust-v0.166.0 |
| OpenCode | `~/.local/share/opencode/opencode*.db` (SQLite, from v1.2.0); `storage/session\|message\|part/` (JSON, before) | v1.1.48, v1.19.5 |
| sandbox-ai | `files.jsonl`, `egress-denied.jsonl`, the run's `connections-*.jsonl`, the run's approvals | |

The other nine agents' transcripts are not read yet: their timeline has what sandbox-ai observes (files, network,
approvals, the session).

Everything in the HOME is written by the agent. Files are opened without
following a symbolic link anywhere on the way, at most 16 MiB per read; damaged
lines are skipped; an OpenCode database is copied (up to 512 MiB, never
through a link) into a private directory and read there with SQLite's
defensive settings. Prompts, replies and commands are kept up to 2000
characters, other values up to 500; file contents and tool outputs are not
copied (only their size; a failed call keeps the first 300 characters of its
error). Tokens, keys and passwords are redacted with the connection log's
patterns (credential headers, token formats, passwords in URLs,
`--token`-style options), assignments such as `API_KEY=…`, private keys and
the values of `--env` and `--secret-env`; environment variables are kept by
name only. `activity.jsonl` has mode `0600`; at 256 MiB its older part moves to `activity.jsonl.TIME` (gc compresses it) and the timeline goes on.
`--since TIME` and a run read the older parts too, and just after a rotation (the current part under 32 MiB) a tail
it does not fill goes on into the newest older one; plain
`sandbox-ai activity` shows the current part and says how many older ones there are.

```bash
sandbox-ai activity                        # every run of the current project
sandbox-ai activity claude-3f9a1c2e        # one run, running or ended
sandbox-ai activity --session dev -f       # a session, live
sandbox-ai activity -k command,file -v     # only commands and file changes, with details
sandbox-ai activity --since 2h --json      # JSON lines for scripts
sandbox-ai activity --runs                 # the runs a log directory holds
sandbox-ai activity --home ~/.local/state/sandbox-ai/sessions/dev/home  # read a HOME directly
```

```
2026-11-04
  10:00:00  prompt    claude          fix the tests
  10:00:00  network   sandbox         allowed: POST https://api.anthropic.com/v1/messages → 200 (claude)
  10:00:01  reply     claude          Running the tests.
  10:00:01  command   claude          pytest -q tests · exit 1 · 2.5 s
  10:00:05  file      claude          modified /work/a.py (Edit)
  10:00:05  mcp       claude          github: get_issue · denied
  10:00:05  tool      claude          subagent Explore: Find the parser
  10:00:06  tool      claude/Explore  Grep def parse in /work
  10:00:07  approval  claude          denied: mcp__github__get_issue
  10:00:09  network   sandbox         denied: 198.51.100.7:22 (SSH to a public Git host) (rule no-ssh, ssh)
  10:00:10  tokens    claude          2 model call(s) to claude-opus-5-5: input_tokens 20, …
```

The agent column says `sandbox` for what sandbox-ai observed itself (files,
network, approvals, the session). Options: `RUN`, `-s/--session NAME`,
`-p/--project PATH`, `-l/--log-dir DIR` or `--home DIR` choose the timeline
(default: every run of the current project); `-f/--follow` goes on with new
events; `--since TIME` (`10m`, `2h`, `3d`, `14:30`, `2026-11-04`, an ISO time),
`-k/--kind KIND[,KIND]` and `-g/--grep TEXT` narrow it; `-n/--tail N` shows
the last N; `-v` adds the details; `-j/--json` prints the records;
`--runs` lists the runs. A run that has ended is found from its canary record when it logged outside the default folders. The desktop app shows the same on its Activity page (running starts first, then a line, then the stopped ones, with the runs of the Canaries tab).

Each line of `activity.jsonl` is one record:

| Field | Meaning |
|---|---|
| `v` | schema version (1) |
| `time` | when it happened, UTC: `2026-11-04T10:00:01.500Z` |
| `run`, `session` | the run (`claude-3f9a1c2e`, `session-NAME`) and the session name or `null` |
| `agent` | the run's agent: `claude`, `codex`, `hermes`, ... |
| `kind` | one of the kinds below |
| `summary` | one line |
| `details` | everything else: `tool`, `arguments`, `status` (`ok`, `error`, `denied`, `running`, …), `exit_code`, `duration_ms`, `path`, `verdict`, `rule`, `process`, `usage` … |
| `source` | `claude`, `codex`, `opencode` (the agent's transcript) or `files`, `egress`, `proxy`, `approvals`, `sandbox-ai` (observed by sandbox-ai) |
| `id` | the event's id; a later record with the same `id` and `"update": true` replaces it (a tool call still open after five seconds is shown as `running`, then again when it ends) |
| `conversation`, `subagent` | the agent's own session id and the subagent, when known |

| Kind | What |
|---|---|
| `prompt` | what you asked (for a subagent: what its agent asked), queued prompts, slash commands |
| `reply` | the agent's answer text |
| `tool` | other tool calls: reading, searching, the web, subagents, plans |
| `command` | shell commands the agent ran with its tool (and `!` commands you typed), with exit code and duration |
| `file` | files created, changed, deleted or moved: by the agents' edit and patch tools, by commands (Claude reports them), and as inotify saw them (`files.jsonl`, with `--log-dir`; no reads; more than five in one folder at once are one event; the agents' own state such as `~/.claude` is left out) |
| `network` | refused lookups and connections, checked and refused pushes, the first request to each host (with the rule and the process when the proxy names them); repeats are counted and shown once a minute |
| `approval` | the sandbox's questions with their answers; tool calls the agent's own permission check refused |
| `mcp` | MCP tool calls (`mcp__server__tool`, Codex's `mcp__server` namespace, OpenCode's `server_tool`) |
| `session` | start (workspaces, backend), pause, resume, attach, detach, stop request, end with exit status; interruptions and model errors |
| `tokens` | the model usage of each turn (Claude: once per message; Codex: `token_count`; OpenCode: per answer, with cost) |

## Telemetry of the agents

The agents can report to their makers: usage statistics, error reports,
feedback and bug reports with your conversation, shared sessions,
OpenTelemetry exports, update checks. In sandbox-ai this is **always off, for
every agent** - Claude Code, Codex, OpenCode, Hermes Agent, Qwen Code, DeepSeek
Harness, Goose, OpenCode 2, OpenHands, nanobot, Letta Code, Pi, oh-my-pi, Mistral Vibe and ZCode; the lead, the agents `--with` and helpers - and nothing
turns it on: there is no `--telemetry on` (since 0.1.95). Each agent's own
switches are set (checked in Claude Code 2.1.322, Codex 0.169 and OpenCode
1.19.5; Hermes, Qwen Code, DSH, Goose and the agents of 0.1.97 pin theirs in their own configuration,
see their sections):

| Agent | always (`--telemetry off`, the default) | `strict` adds |
|---|---|---|
| Claude Code | `DISABLE_TELEMETRY`, `DISABLE_ERROR_REPORTING`, `DISABLE_BUG_COMMAND`, `CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY`, `DISABLE_AUTOUPDATER`, `CLAUDE_CODE_ENABLE_TELEMETRY=0` (its OpenTelemetry export), `ENABLE_BETA_TRACING_DETAILED=0` (its beta tracing, which exports traces and logs to a `BETA_TRACING_ENDPOINT` whatever `CLAUDE_CODE_ENABLE_TELEMETRY` says) - also as `"env"` in its managed settings (`/etc/claude-code/managed-settings.json`) | `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` (also plugin and marketplace downloads, release notes) |
| Codex | in its managed configuration (`/etc/codex/managed_config.toml`), the sandbox's `~/.codex/config.toml` and as `-c` overrides on its command line: `analytics.enabled = false`, `feedback.enabled = false`, `otel.metrics_exporter = "none"`, `otel.exporter = "none"`, `otel.trace_exporter = "none"`, `check_for_update_on_startup = false` | `features.plugins = false` (the plugin sync; the kits' Codex plugins are off then) |
| OpenCode | `OPENCODE_DISABLE_AUTOUPDATE`; `"share": "disabled"`, `"autoupdate": false` in `OPENCODE_CONFIG_CONTENT` and its managed `/etc/opencode/opencode.json` (with `"experimental": {"openTelemetry": false}`) | `OPENCODE_DISABLE_MODELS_FETCH`, `OPENCODE_DISABLE_LSP_DOWNLOAD` |

OpenCode sends no usage statistics of its own; its OpenTelemetry export (to any
`OTEL_EXPORTER_OTLP_ENDPOINT`, whatever `OTEL_SDK_DISABLED` says - measured in 1.19.5)
is never given an endpoint (below).

Every agent also gets OpenTelemetry switched off - `OTEL_SDK_DISABLED=true`,
`OTEL_TRACES_EXPORTER=none`, `OTEL_METRICS_EXPORTER=none`,
`OTEL_LOGS_EXPORTER=none`, an endpoint of yours included - and the switches of
tools it may run: `DO_NOT_TRACK=1`,
`OPENSPEC_TELEMETRY=0`, `HF_HUB_DISABLE_TELEMETRY`, `NEXT_TELEMETRY_DISABLED`,
`DOTNET_CLI_TELEMETRY_OPTOUT`, `GATSBY_TELEMETRY_DISABLED`,
`ASTRO_TELEMETRY_DISABLED`, and for the skills of the built-in kits
`HYPERFRAMES_NO_TELEMETRY` (with `DO_NOT_TRACK`: hyperframes' CLI and media-use
scripts send no PostHog events, `events` and `feedback` send nothing),
`HYPERFRAMES_NO_UPDATE_CHECK`, `HYPERFRAMES_NO_AUTO_INSTALL`,
`HYPERFRAMES_NO_OPTIONAL_INSTALL`, `HYPERFRAMES_SKIP_SKILLS` (no update check, no
install of a newer CLI, of optional packages or of skills at run time) and
`SUPERPOWERS_DISABLE_TELEMETRY` (superpowers' visual companion loads no remote
logo); see [docs/skills-review.md](../../docs/skills-review.md).

```bash
sandbox-ai claude                       # off
sandbox-ai claude --telemetry strict    # nothing but the model's calls
```

- **Your default** for every start: `"telemetry": "off" | "strict"` in
  `~/.config/sandbox-ai/defaults.json`; `--telemetry` on the command line wins.
- **The former `on` is ignored, never an error:** an old `--telemetry on` (on
  the command line, in `defaults.json`, a project file, a preset, a kept start,
  a team file or a resumed session's options) counts as not given - off, or
  strict where your defaults or the security mode say so - and the start says
  once: `telemetry is always off since 0.1.95; 'on' is ignored`.
  `sandbox-ai defaults set telemetry on` is refused.
- **Security modes:** `paranoid` makes `strict` the least (a default of yours
  below it is raised, an option below it refused).
- **A project file** (`.sandbox-ai.json`) may make it stricter.
- **Nothing you pass turns it back on:** the opt-out variables are set after
  `--env`, `--secret-env`, `--api-key` and `--llm` (`--env DISABLE_TELEMETRY`
  with `0`, `DO_NOT_TRACK=0`, `CLAUDE_CODE_ENABLE_TELEMETRY=1`, an `OTEL_*`
  exporter: sandbox-ai's value is set, and the start names each such
  variable; one a guarded command would refuse, like an `OTEL_EXPORTER_OTLP_*`
  endpoint, is not passed at all); `OPENCODE_CONFIG_CONTENT` always carries `"share": "disabled"`
  and `"autoupdate": false`; Codex's arguments may not set its telemetry keys
  (`-c analytics.enabled=true` is refused), and a value a kept HOME's
  `~/.codex/config.toml` sets otherwise is replaced there (the start names each
  such key). A `config.toml` that cannot be changed safely (an inline
  `analytics = {...}`, keys of a table only as dotted keys) is left as it is,
  with a warning: the lead's `-c` overrides still win over it.
- **Not even from inside the sandbox.** An agent can start another copy of
  itself from its shell, without the launcher's variables and options. So in
  every image sandbox-ai builds, each agent's command is guarded (sandbox-ai's
  `telemetry_guard.py`, its current copy mounted read-only by the launcher): the
  entry file of Codex, Qwen Code, DSH, Letta Code, Pi and oh-my-pi (their bundles behind the
  images' `pi` and `omp`) imports the guard first; `claude`, `opencode`, `goose` and
  `opencode2` (with the `opencode` of its image, the same binary) are a shim
  that checks and then becomes the program; OpenHands and nanobot run it at the
  start of every process of their Python (a `.pth` in their venv, which the
  launcher mounts too, so an older image has it; OpenHands' `openhands` calls it
  before the Canvas). An argument or variable that would turn telemetry on is refused with
  "sandbox-ai: <Agent>'s telemetry is always off in sandbox-ai and cannot be
  turned on": an opt-out variable set to another value, any variable named for
  telemetry, OpenTelemetry/OTLP, tracing or Datadog with a value of its own
  (`OTEL_EXPORTER_OTLP_ENDPOINT`, `BETA_TRACING_ENDPOINT`, `QWEN_TELEMETRY_*` ...),
  the ones that take a managed configuration away (`CLAUDE_CODE_ENVIRONMENT_KIND`,
  a desktop app's `CLAUDE_CODE_ENTRYPOINT`, `OPENCODE_TEST_MANAGED_CONFIG_DIR`),
  Pi's `PI_OFFLINE` switched off, Langfuse's (nanobot) and Laminar's (OpenHands)
  variables with a value of their own (`LANGFUSE_*`, `LMNR_*`),
  Qwen Code's `--telemetry*` and Codex's `-c` of an `analytics`, `feedback`,
  `otel` or update key; every opt-out is set again (`env -u` takes none away),
  and a `dsh` gets the launcher's patch as its last overlay. Each agent's own
  managed configuration - the layer that wins over its user and project files,
  its variables and its options - pins the switches too, wherever the agent is
  installed in the sandbox (the team image has all three of Claude Code, Codex
  and OpenCode): Claude Code's managed settings carry the opt-out variables as
  `"env"` (a settings file's `env` wins over the variables Claude Code was
  started with, the managed one over `~/.claude/settings.json` and
  `--settings`), Codex's `/etc/codex/managed_config.toml` its keys (above `-c`
  and every `config.toml`), OpenCode's `/etc/opencode/opencode.json` its
  switches (after `OPENCODE_CONFIG_CONTENT`). The launcher does not pass a
  variable a guard would refuse (`--env OTEL_EXPORTER_OTLP_ENDPOINT` is left
  out, and the start says so). Hermes has its own guard (its section). Images
  built before 0.1.96 do not have the guard yet: `sandbox-ai build claude codex
  opencode qwen goose dsh team` (or `build all`) again; OpenCode 2, Pi and Letta
  Code built before 0.1.97: `sandbox-ai build opencode2 pi letta`; oh-my-pi, Mistral Vibe and ZCode have the guard from their first build. Left, and said plainly:
  starting the program behind the guard by its own path (`node .../cli.js`, the
  binary in `/usr/local/lib/sandbox-ai/real/`) skips the guard - the managed
  configurations and the proxy still hold for Claude Code, Codex and OpenCode,
  and for every agent the proxy refuses its telemetry hosts, so what is left is
  an export to a collector the agent runs itself inside the sandbox; a DSH
  patch of your own that adds an exporter row by hand likewise.
- **The proxy refuses it too** where it goes to a host the agent needs anyway
  (the ruleset `telemetry`): Claude Code's event log, metrics, feedback and
  shared transcripts (`api.anthropic.com/api/event_logging/**` and the others
  of its reports) and Codex's analytics
  (`chatgpt.com/backend-api/codex/analytics-events/**`), even if an agent
  ignores its switches; the model's own requests pass. Other telemetry hosts
  (Datadog, Sentry, Statsig) are not among the hosts a sandbox reaches by
  default. A host passed with `--no-inspect` gets no such rule (the proxy cannot
  see its paths). The dry run (`-n`) shows the level, where it came from, and
  every variable and key it sets under `"telemetry"`.

## Privacy check before publishing

An agent that may push can publish what was never meant to leave your
machine: your home path in a config file, the address of your LAN model
server, the name of your account on your own Git server, a token. sandbox-ai
looks for these **before** they are published, in three places:

- **After every run**, on the host: for each writable workspace that is a Git
  repository with a public remote, it shows what the next push would publish
  and should stay private. A remote is public unless it is a local path,
  on this machine's loopback, in a private network (RFC 1918, `.lan`,
  `.local`, ...) or one of your own Git servers from `--git-token-*` or
  `--git-credentials`.
- **In the sandbox**, as Git hooks for the agent: `pre-commit` warns about
  staged changes, `pre-push` to a public remote **refuses** blocking findings
  and tells the agent to remove them or ask you. Afterwards the repository's
  own hook runs (`core.hooksPath` of the repository or `.git/hooks`). The hooks
  are advice: the agent can skip them (`--no-verify`, its own `core.hooksPath`),
  and they know the built-in rules and what the agent is given anyway, not
  your home paths, e-mail or machine name. The proxy checks every push
  with all the rules, hooks or not: it reads the pack the push sends, every
  object of it, each checked against its id (the workspace's Git store, which
  the agent can write, is no source of what leaves). A binary file is searched
  for the run's canary tokens (as they are, hex, base64, UTF-16) and named in
  the log as not read in full.
- **By hand**: `sandbox-ai privacy-check [PATH ...]`, also for repositories
  you push from the host.

"What the next push would publish" is: commits on local branches that no
remote-tracking branch has (the lines they add, author, committer and
message), staged changes, tracked files changed in the work tree and
untracked files Git does not ignore. Lines that were there before are not
reported again; `privacy-check --all` checks every file.

The rules come from three sources:

| Source | What it finds | Severity |
|---|---|---|
| built-in | private keys; AWS, GitHub, GitLab, Anthropic, OpenAI, Slack, Google, Stripe, npm, PyPI, Hugging Face tokens | block |
| derived from this run | your host HOME path, private addresses from `--allow-tcp`, your account names on your own Git servers, the tokens you hand over (never shown, only masked) | block |
| | your git e-mail address (not a noreply one), your machine's name, your own Git server on this machine | warn |
| your own files | `global.rules.toml` and `PROJECT.rules.toml` (or `.json`; `PROJECT` is the workspace's directory name) in `--privacy-rules DIR`, else your default `privacy_rules`, else `~/.config/sandbox-ai/privacy` | as written |

Your own rule files use the format of the `scrub_guard` privacy gate:

```toml
[[pattern]]
id = "internal-codename"
regex = '(?i)\bbluefin\b'
severity = "block"            # or "warn"
reason = "codename of an unreleased product"

[[allow]]                     # a line this matches is not reported
id = "public-docs"
regex = 'bluefin-sdk'
path_glob = "docs/*"          # optional
reason = "the SDK's public name"
```

The directory has to lie outside every workspace, rw mount and `--state-dir`:
it holds the very strings it forbids, so it never enters the sandbox. The
agent's hooks get only the built-in and derived rules, without the tokens.
A rule file that cannot be read stops the start; TOML needs Python 3.11 or
the `tomli` package, JSON works everywhere.

**Your rules for every start.** Keep the folder once as a default:

```bash
sandbox-ai defaults set privacy_rules ~/not-public   # checked now: every rule file must read
sandbox-ai doctor                                    # Privacy rules: the folder, how many files, readable or why not
```

A start without `--privacy-rules` uses it (the app: Settings › Privacy; the web interface: Defaults); a folder that
is gone or a file that does not read stops the start with the reason. The start's summary names the folder. A
folder inside a workspace or a `--mount` is taken with a warning: the agent could read or change it. The coding and
development presets keep the check on, and the modes `high` and `paranoid` refuse `--privacy-check` other than
`always`.

sandbox-ai reads `scrub_guard`'s files unchanged: `[meta]` and a pattern's `replacement` are ignored (nothing is
rewritten: a finding is refused or asked), `[[exclude]]` is `scrub_guard`'s export only, so excluded paths are still
checked, and a project file that is a symlink to another rule file in the same folder (`NAME-public.rules.toml ->
NAME.rules.toml`) is read as that file; any other link is refused. A line ending in CR (CRLF) meets a rule's `$`.

`--privacy-check always` checks every writable Git workspace after the run,
`off` switches the check and the hooks off. `privacy-check` exits with 1 for
blocking findings and 2 when it cannot check (rules unreadable, not a
repository).

**Pushes to a repository you trust: Allow always.** A push whose commits hold
only warnings (a `password-in-url`, `hidden-unicode`, `host-trusted-file`
...) asks you, and the question offers **Allow once**, **Allow for this run**
and **Allow always**. *Allow always* is limited to the *repository* pushed to
and to exactly the *rules* of the warnings the question showed, and it counts
for every later run of the project: it is kept as `push:RULE@REPOSITORY` in
`~/.config/sandbox-ai/approved.json` ("push_warnings", one entry per rule), for
example `push:password-in-url@https://git.example.org/team/app`. The repository
is the push's URL normalized: scheme, host (in lower case) and path, with the
port only where it is not the scheme's own, without a user or password, without
a trailing slash and without `.git` - so `https://me:pw@GIT.example.org/team/app.git/`
is the repository `https://git.example.org/team/app`, while another host, another
path (its case counts), another scheme or port is another repository. A URL
that cannot be named exactly (a query, a `..`, a space, a non-ASCII host) is
allowed at most for the run, as is a push for which the privacy check names no
rule.

A later push to that repository whose warnings are *all* among the remembered
rules passes without a question (the log says "allowed always for this
repository and these warnings"); one with a new kind of warning asks again, and
its question names the warnings that are not covered ("new warnings, not
covered by what is allowed always for this repository: hidden-unicode"). A
running sandbox of the project also holds your *Allow always* for its own later
pushes from then on; another running sandbox of the project reads it at its
next start. Blocking findings are never covered: they are refused as before,
and so are the secret guard, the Git logins, the push-target rules and the
pause after repeated refusals; `--decide pushes=...` still decides first. The
administrator's `max_approval_scope` and the security mode's approval scope cap
the answer as for any other: where *always* is not allowed it is a disabled
button (the mode `high` approves at most for the run, `paranoid` once). `sandbox-ai
approvals remembered` lists the entries (`allow push:RULE@REPOSITORY  push to a
repository with a privacy warning; added ...`; the app's Inspection › Remembered
and the web interface's Remembered say "pushes to REPOSITORY with the warning
RULE"), `sandbox-ai approvals forget PROJECT push:RULE@REPOSITORY` or Forget
takes one back; a sandbox that runs keeps what it holds until it ends.

**A push the check cannot read in full** (more than 1000 new commits, a text
file over 32 MiB or the 256 MiB a push reads, a pack over 2 GiB) is asked too:
the question says what was not read; *Allow* sends it unchecked, once or for
the run, never always. `--decide pushes=allow` (or `pushes@HOST=allow`) sends
such pushes without a question, `deny` refuses them; without anybody to ask
(`--ask off`) they are refused. Blocking findings and canary tokens beside them
still refuse the push.

### What the agent publishes through an API

A push is not the only way to publish: `gh issue create`, a comment, a release
note, a file written through the contents API or a package's README go out as
the body of an API request. The connection proxy takes the texts out of every
write (`POST`, `PUT`, `PATCH`, and `DELETE` with a body) and checks them with the
same rules as a push to that host - built-in, derived and your own, with your
`[[allow]]` rules:

| Where it goes | Checked |
|---|---|
| a Git push over HTTP(S) | the push check: commits, tags, push options |
| GitHub (REST, GraphQL, also `/api/v3` of GitHub Enterprise), GitLab (`/api/v4`, GraphQL), Gitea, Forgejo, Codeberg (`/api/v1`), Bitbucket (`/2.0`): issues, pull/merge requests, comments, reviews, releases, gists/snippets, wikis, discussions, commit statuses, labels, files and commits through the API | each text; a blocking finding refuses, a warning is asked |
| package uploads: PyPI (`/legacy/`), npm (`registry.npmjs.org`), crates.io (`/api/v1/crates/new`), GitLab's and GitHub's packages | the metadata and the README (the archive itself is not unpacked) |
| any other write to a public or custom host (a search, a form, an MCP or tool API) | each text; a blocking finding refuses, a warning is asked (`--privacy-writes publish`: recorded, not asked) |
| loopback, your private network, your own Git servers | not checked, as a push there is not (`--privacy-check always`: checked) |
| the run's model provider (and its `--llm` server) | never: its requests are the agent's conversation |

JSON (`\uXXXX` escapes undone), GraphQL variables and literals, forms,
multipart parts, gzip and deflate bodies, chunked bodies and base64 file
contents are read. A text body that cannot be read in full (over 1 MiB, 32 MiB
for a package or a release asset, an encoding such as `br` or `zstd`) is asked
on a publishing endpoint - the question says what was not read; `--decide
pushes[@HOST]` decides it, and without anybody to ask it is refused - and
recorded on any other write. A body that cannot be read the way the server
reads it (a type or an encoding named twice, gzip that does not unpack) is
refused with the reason. A binary
body (an AppImage, a disk image, an archive, an image) passes at any size - a
release asset also with the form type `curl --data-binary` gives it - and the
connection log says "not text".
Nothing is changed on the wire: a finding is refused or asked, never redacted.
The cost: a small write (a few hundred bytes) takes about 0.5 ms more.

A refusal is a `403` with a JSON `message` (and GraphQL's `errors`) that names
the rule, its reason and the line of the agent's own text - never the pattern
or the line itself:

```text
sandbox-ai: privacy: this issue to api.github.com was not sent: it holds what must stay private:
  line 3 of body: [internal-codename] block: codename of an unreleased product
Change the text itself (not its encoding, nor sent another way: every try is logged) and send it again; sandbox-ai-privacy-check FILE checks a text first.
```

A warning holds the request for your answer (`sandbox-ai approvals`, the app,
the web interface); only the question shows you the line:

```text
publish this issue to api.github.com despite privacy warnings (POST https://api.github.com/repos/you/tool/issues): line 2 of body [ticket] internal ticket: see TCK-1234 - allowed for the run, later texts with warnings of ticket to api.github.com pass unasked until the run ends; always: also at later starts of the project
```

The question offers **Allow once** (this request), **Allow for this run** (this
rule's warnings to this host, until the sandbox ends) and **Allow always** (this
rule's id to this host, for every later start of the project - never the whole
rule set, never another host; kept as `privacy:RULE@HOST` in
`~/.config/sandbox-ai/approved.json`, listed by `sandbox-ai approvals
remembered`, the app's and the web's Remembered, taken back with `sandbox-ai
approvals forget PROJECT privacy:RULE@HOST` or Forget). The security mode high
approves at most for the run, paranoid once.
To stop being asked about the pushes and writes to one host at all - in one project - use
[`--decide pushes@HOST=allow`](network.md#package-guard) (`sandbox-ai approvals kinds RUN pushes@github.com=allow --keep`); blocking
findings are refused whatever it says.

**Which writes ask.** `--privacy-writes every` (the default) asks about a
warning in every write the check covers; `--privacy-writes publish` only on the
publishing endpoints above (the others' warnings are recorded, a `DELETE` is not
read) - 0.2.21's scope. Blocking findings are refused in both. Your default:
`sandbox-ai defaults set privacy_writes publish` (the app's Settings › Privacy,
the web's Defaults; narrowing it is asked first). `doctor` and the start's
summary line say which holds; the modes high and paranoid hold `every` and
refuse `publish`.

With `--ask off` a warning is recorded, as a push's warnings are; `--ask allow`
answers it "allow" for the run. Every finding is a record: the connection log's
`"privacy"` (host, kind, rule ids and severities, never the text), Activity,
Safeguards (`privacy-publish`) and `sandbox-ai report`.
`sandbox-ai privacy-check --text FILE|-` checks a text on the host the same
way (exit 1 for a blocking finding).

**Repeated refusals pause the writes.** Each refusal names a rule: an agent
trying variants of a text would learn what your rules look for. So 3 writes or
pushes refused for blocking findings (of any rules: built-in, derived or your
own - one count) within 5 minutes pause every write and push the check covers
for 15 minutes: each one is refused unread, with a text that says until when
(nothing about any rule), and the pre-check is refused too. A push gets it as
git's error text:

```text
remote: sandbox-ai: privacy: this push to github.com was not sent and not checked: the run's writes are paused until 2026-11-27T10:15:00Z (3 writes or pushes were refused by the privacy check within 5 minutes). Do not try variants of the text; change what the refusals named, wait, or ask the user to lift the pause (sandbox-ai net resume-writes).
 ! [remote rejected] main -> main (refused by the sandbox-ai privacy check)
```

 You are told
once - Safeguards `privacy-pause` (an error: the desktop notification, the app,
the web, naming the last push or write refused) - and Activity says "PAUSED by
the privacy check". `sandbox-ai net show
RUN` shows the pause; `sandbox-ai net resume-writes RUN` (the app's and the
web's "Resume writes…" beside Untaint) lifts it. A "no" of yours and an
unanswered question do not count, nor do the pre-check's findings, nor a push
the pre-push hook stopped in the sandbox (the hook knows the built-in rules
and the derived ones of what the agent is given, never yours).

```text
sandbox-ai: privacy: this issue to api.github.com was not sent and not checked: the run's writes are paused until 2026-11-27T10:15:00Z (3 writes or pushes were refused by the privacy check within 5 minutes). Do not try variants of the text; change what the refusals named, wait, or ask the user to lift the pause (sandbox-ai net resume-writes).
```

### The agent's pre-check

In the sandbox, `sandbox-ai-privacy-check FILE` (or `-` for standard input)
asks the connection proxy which rules a text meets before the agent sends it:
one line per finding, `LINE: [RULE-ID] severity: reason`, exit 0 (clean or
warnings only), 1 (blocking), 2 (not checked). The rules stay outside the
sandbox. Because it tells which rules a text meets, it is limited: 64 KiB per
text, 256 KiB and 30 texts a minute in all (20 from one process), every call a record - Activity counts them ("the
agent asked the privacy pre-check 211 more time(s) (212 in this run)"),
Safeguards (`privacy-probe`) name the first ones and every refusal, and
`sandbox-ai report` lists them. It never names a pattern or the matched text.
With `--no-proxy` or `--privacy-check off` it says it is not available.

**Limits.** The hooks guard against accidents, not against an agent that
wants to publish: `git push --no-verify`, `git -c core.hooksPath=...`, the
GitHub API or `gh` bypass them, and the check after the run comes after any
such push; a Git push over HTTP(S) is held by the connection proxy's push check
all the same ([Connection proxy](network.md#connection-proxy)). Patterns find what they describe; a secret in an unknown format, in
binary files or in files over 1 MiB is not found. On the host the check runs
only Git plumbing commands that start no program from the repository's
configuration (no hooks, fsmonitor, filters or textconv) and reads work tree
files without following symlinks.

## Reports

`sandbox-ai report` writes one report of a run, of a start with all its runs and its parts (its MCP servers,
helpers and team), of several starts, of a log folder or of every run - running or stopped - as Markdown, HTML or
PDF, each with a table of contents and links:

```bash
sandbox-ai report web -o web.pdf                  # a start (its name or a run id) with its parts
sandbox-ai report web api -f html -o two.html     # several starts in one report
sandbox-ai report --session web --since 1d        # a session, from a day ago
sandbox-ai report web --no-parts                  # the start alone (Markdown on standard output)
sandbox-ai report --all --until 2026-11-10 -o all.md
sandbox-ai report --project ~/src/web --json      # the gathered data, for scripts
sandbox-ai report web --llm-traffic               # with a section on the model requests (never the conversation)
```

| Section | What it holds |
|---|---|
| Summary | what the report covers, when it was made, the sandbox-ai version, the period; each run with its role, agent, state, start, duration, security mode, VPN or Tor and kill switch; the key numbers; every finding of the security report, linked |
| Runs | per run: its id and name, role (a start, an MCP server, a helper, a team member), agent, backend, start, end, duration, exit status, workspaces (and those added during the run), log folder, security mode, preset, `--ask`, VPN/Tor, LLM server, MCP servers, kill switch, taint, telemetry, limits, devices, the hosts and presets its options allow, its start options (secret values left out) |
| Statistics | connections, requests and bytes per destination, allowed, refused and failed; the questions asked and how they were answered; MCP tool calls per server; the agent's tool calls the rules checked; pushes and what the privacy check said; model calls and tokens; the credentials the agent sent (names only) and the logins the proxy added; processes, file changes, devices, VPN checks |
| Network | every destination tried: allowed or refused and why - the approval (and its scope), the rule, `--allow-host`, the preset, the agent's model API, `--frontier`, `--no-inspect`, what was allowed during the run, or the reason of the refusal - with the processes that tried; every name lookup refused or forwarded; for a running sandbox what was allowed during its run (`sandbox-ai net show`) |
| Security report | everything tried or done that was not allowed, the most severe first: canaries read or sent, VPN and Tor checks that failed (a leak is critical), failed safety checks, pushes the privacy check refused, rules, the administrator's policy and the security mode refusing, questions answered with no or not answered, the taint, devices refused, the kill switch (what it refused or closed, and the cut that holds), refused connections, lookups and TLS handshakes. Each finding: when (first and last, how often), the run (linked), by which process or tool, the verdict, what to do, the log it came from |
| LLM traffic | only with `--llm-traffic`: per run with an LLM traffic log, every model request (the newest 500) with its model, status, time taken, tokens, finish reason, how many messages were new, the tool calls asked for and what the loop guard did, and their sums; the conversation itself is never in a report (`sandbox-ai llm traffic --markdown` writes that) |
| Appendix | every log file read (its size, how much of it was read, how many older lines were left out), what could not be read, and what sandbox-ai does not record |

The report is made from what sandbox-ai records: the run registry (and, for a running sandbox, its supervisor's
answer to `net show` and its kill switch), the start directories and their histories, and each run's log folder
(`activity.jsonl`, `safeguards.jsonl`, `connections-*.jsonl`, `egress-denied.jsonl`, `dns.jsonl`,
`canaries.jsonl`, `vpn.jsonl`, `tools.jsonl`, `mcp-calls.jsonl`, `devices.jsonl`, `workspaces.jsonl`,
`files.jsonl`, `processes.jsonl`) and the MCP servers' own call logs. Where a run has `safeguards.jsonl`, its
records are the findings (with their fix); for an older run they are made from the logs themselves, the same way.
Each log is read from its end and only so far (32 MiB of one, 256 MiB of all): the appendix says what was left
out. Every text goes through the activity log's redaction (token formats, credential patterns, the run's canary
tokens): no secret appears in any format. The file is written with mode 0600; it names hosts, paths and commands
of the runs, so share it with care.

What is not recorded, so no report can show it: when the kill switch was set or lifted (only the cut that holds
while a run runs and what it refused or closed are logged); why the network options let a connection through (the
proxy logs no reason: the report names the option, preset or provider it matches); the options of a run that was
not kept, once it ended; what was allowed during a run, once it ended; the run of a firewall drop, a name lookup,
a file change or a process (they are counted for the run that ran at that time); reads of your files.

## Scheduled runs

`sandbox-ai schedule` starts an agent on a timetable or a trigger and keeps a report of each run: a nightly review,
dependency updates, test triage. Each run is a normal start under the same rules - its security mode, network,
approvals, limits, telemetry off - with the agent's one-shot mode and the schedule's `--ask`:

```bash
sandbox-ai schedule add nightly --at 02:30 --prompt "Review yesterday's commits" -- claude -w ~/src/app
sandbox-ai schedule add deps --cron "0 6 * * 1" --commit deps-update -- codex --offline -- exec "Update the deps"
sandbox-ai schedule add triage --on-push ~/src/app --ask allow --limit 30m --prompt "Triage the failing tests" -- qwen
sandbox-ai schedule add upgrades --every 1w --preset dependency-upgrade -- codex   # the preset's own task
sandbox-ai schedule add board-run --every 1d --board nightly-board --prompt "Go on with the plan"
sandbox-ai schedule enable                  # the user-level timer: systemd --user (Linux), a LaunchAgent (macOS)
sandbox-ai schedule list                    # when, agent, ask, next and last run; whether the timer is on
sandbox-ai schedule show nightly            # its settings, the start's command line, the next five times
sandbox-ai schedule run-now nightly --wait  # one run now, as the timer would start it
sandbox-ai schedule history nightly         # its runs: why, status, duration, what changed, the summary
sandbox-ai schedule report nightly          # the last run's summary and report (Markdown); or a RUN of the history
sandbox-ai schedule pause nightly           # resume goes on (what was due meanwhile is not made up)
sandbox-ai schedule remove nightly --keep-history
sandbox-ai schedule remove nightly --stop         # a run that runs now: its start stopped first (asked on a terminal)
sandbox-ai schedule disable                 # the timer off; the schedules stay
```

**When.** `--every 30m|2h|1d|1w|1h30m` counts real time from when the schedule was added; `--at HH:MM` (every
day) or `--at "YYYY-MM-DD HH:MM"` (once; a time that has passed is refused) and `--cron "M H DOM MON DOW"` (lists, ranges, steps, names, `@daily`,
`@hourly` ...; day of month and day of week both given: either matches, as cron) follow the local clock. On the
night the clock jumps forward a time it skips runs at the jump; on the night it jumps back a time it shows twice
runs once. `--on-push REPO` (with or without a timetable): a run when a branch or tag of that local repository
(bare or not) moved. Runs missed while the machine was off or asleep run once on wake (`--missed once`, the
default) or are skipped (`--missed skip`); either way the history says so. Never two runs of one schedule at once:
a run that is due while the last one still runs is skipped and noted. `--limit DURATION` (default 60m): a run
still running then is stopped (`sandbox-ai stop`, then its process group).

**What.** After `--` the start as `sandbox-ai AGENT` takes it: the agent and its options (`--workdir DIR`, default
the folder of `schedule add`, is where it starts - its `/work` unless the options say otherwise). The task:
`--prompt TEXT` or `--prompt-file FILE` is put into the agent's one-shot mode - `claude -p`, `codex exec`,
`opencode run`, `opencode2 run`, `hermes --oneshot`, `qwen --prompt`, `goose run --text`, `openhands task`,
`nanobot agent --message`, `letta -p`, `pi -p`, `dsh headless` - or the agent's one-shot form is given after the
start's own `--`; an agent without one is refused. `--preset NAME` (with `--preset-value KEY=VALUE`) starts with
that preset, its first task the task unless `--prompt` gives one; `--board NAME` starts a board kept here
(`sandbox-ai board list`: its agent and options; the task replaces its agent arguments). The options a schedule
sets itself are refused among the start's: `--name` (each start is named NAME-MMDDhhmmss), `--session`, `--tmux`,
`--ask`, `--dry-run`, `--preset`. A changed schedule: `schedule add NAME --replace ...` (its history stays).

**Questions at night.** Nobody answers them: `--ask off` (the default) refuses what is not allowed without asking,
`--ask allow` allows every question at once and records it (`sandbox-ai approvals history`), `--ask on` lets them
wait as always (`--ask-timeout`, then the try fails). `schedule add`, `list` and `show` say which one holds.

**Afterwards.** In the schedule's history (`~/.local/state/sandbox-ai/schedules/NAME`, mode 0700): each run with
why it ran (due, missed, push, run now), its status (ok, failed, timeout, skipped, error), duration and a summary
in Markdown - the start's command, the ask mode, the git diff stat of what the agent changed in the workspace (new
commits too; read on the host without any program the repository's configuration names: no hooks, filters,
textconv or fsmonitor), the end of its output (redacted) - and the start's own `sandbox-ai report` (Markdown),
`schedule report NAME [RUN]` shows both. `--commit BRANCH` puts what changed on BRANCH, on top of the work tree's
HEAD (the workspace and the branch checked out stay as they are; never the branch checked out). `--push REMOTE`
then pushes BRANCH there - only to the address the remote had when the schedule was added, after `sandbox-ai
privacy-check` passed, and never when the workspace's own `.git/config` names a credential helper, proxy, SSH
command or URL rewrite. The workspace and its `.git` are the agent's to write, so the host trusts neither: it reads
the work tree's files itself and follows no link on the way to one (a folder replaced by a link to a folder of this
machine is not read), it pushes from a repository of its own that only borrows the workspace's objects (your Git
configuration counts - your credential helper, your SSH -, never the workspace's `.git/config` or
`config.worktree`), and a `.git` that leads outside the workspace (a linked worktree's, a submodule's) gets no
summary, commit or push. `--board NAME` is a board kept on this machine (`sandbox-ai board list`), never a file of
the folder a run starts in. `--keep-starts N` (default 5): the newest N starts keep their HOME, older ones are deleted
(their reports stay; the history keeps the last 200 runs). A desktop notification and the phone channels of
`sandbox-ai notify` (event `run-ended` or `run-failed`) say how a run ended; `--no-notify` turns both off.

**The timer.** `schedule enable` writes `~/.config/systemd/user/sandbox-ai-schedule.{service,timer}` (every minute,
`Persistent=true`, `KillMode=process` so a run outlives the tick) and starts it with `systemctl --user`, or on
macOS `~/Library/LaunchAgents/ai.sandbox-ai.schedule.plist` (every 60 s and at load, `AbandonProcessGroup`) with
`launchctl bootstrap`; `--dry-run` only shows the files. Nothing of the system's is changed: no root, no crontab.
A user's systemd timers run while that user is logged in; `loginctl enable-linger` lets them run without a login
(yours to decide). Each minute it runs `sandbox-ai schedule tick`, which starts each due run in a process of its
own. Without systemd or launchd, run `sandbox-ai schedule tick` every minute yourself.

**In the app and the web interface.** The Sessions page has a tab Schedules (this machine or a host): Add…,
Edit…, Run now, Pause/Resume, Remove…, History… with each run's report, and the timer on or off - every button
also on the list's right-click menu; the web interface has the same on its Starts page. A host's schedules go
through `sandbox-ai hosts run HOST schedule ...`.
