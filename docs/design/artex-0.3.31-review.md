# ARTEX v0.3.15 to v0.3.31: what changed, what was checked, what sandbox-ai patches

Date: 2026-12-10. Extends [docs/ARTEX.md](../ARTEX.md) (the review of v0.3.15 and the integration). The user decided: update
to **v0.3.31** (released 2026-11-23, the newest release at least 14 days old on 2026-12-10; v0.3.32 of 2026-11-27 was
too new), review everything that changed, English by default for the console and for the built-in agents.

## The pin

| | |
|---|---|
| Tag | `v0.3.31` (annotated tag object `4774ba578da7def78731fa43f129e617e1da0914`) |
| Commit | `253a8eeac3b278cd4ff383674a31a0edcc34e143`, committed 2026-11-23 10:44 UTC (17 days old on 2026-12-10) |
| Git tree | `025c3c32839ed2a54c07031d530b69ac395cafc9`, computed as the Containerfile does (`git init`, `add --all --force`, `write-tree` of GitHub's archive); the same method gives the reviewed v0.3.15's `22083e0b...` |
| How it was fetched | `git ls-remote` for the tag, `codeload.github.com/RuoJi6/ARTEX/tar.gz/<commit>`, the commit id read from the archive's header (`git get-tar-commit-id`'s source) and compared; the sources were kept in a folder of their own and nothing of them was run |
| Licence | unchanged (`LICENSE` is byte-identical, AGPL-3.0). The README now says the repository is maintained by ChainReactors and offers a commercial licence; a contribution is licensed under both. That changes nothing for sandbox-ai's use |

The change from v0.3.15: 381 files differ (168 new, none removed), about 21 300 lines added and 7 600 removed in the
diff; Go (without tests) 63 k to 84 k lines, the console 56 k to 76 k lines; 70 new HTTP routes.

## What changed that matters for security, and the verdict

Everything below was read, not only searched for: the diff of the two trees (`diff -rq`, then the files named), the
registrations of every HTTP route of both trees, every hard-coded host of the non-test Go code and of the console, every
`net.Listen` and `exec`, `go.mod`/`go.sum` and the npm lock, upstream's scripts and workflows. Not read: the norma SDK
(`github.com/Autumn-27/norma v0.4.3`, unchanged: it runs the agents' tools), the npm packages' code, Chromium.

| Area | What is new in 0.3.31 | Verdict |
|---|---|---|
| Outbound calls with a hard-coded host | `api.ipify.org` and `ifconfig.me` (the exit-IP probe: proxy test, the proxy pool, a task paused by its proxy, and the console's exit-IP banner, which is off by default); `api.typesafe.ai` (the "JEV" judge, only for an LLM profile of format `jev` the admin creates, with its key); `api.deepseek.com/v1/tools` (web search, off by default, only with a DeepSeek key); `generativelanguage.googleapis.com` (a Gemini LLM profile). `notify/*` is byte-identical. No telemetry, no version or licence check, no error reporting, no analytics, no CDN, no run-time font or script fetch in the Go code or the console (fonts are local, `next/font/local`) | the exit-IP probe **patched out** (patch 5); the others run only when the admin configures them, to the host the admin names or the vendor's, and the sandbox's allow-list still decides whether the host is reachable |
| Self-update | the same package, but 0.3.31 adds `server/update_settings.go` (a proxy for the update's downloads, `GET/PUT /api/update/settings`, uses `selfupdate.ParseProxy` and `NewClient`) and the console calls `/api/update/check` at every page load and in the settings (the badge, the card) | `REMOVE` extended by `update_settings.go` and its test; routes gone (patch 2); the badge and the card are not rendered (patch 7). No other updater, no "upgrade" endpoint, no host upgrade command generator, no docker-socket-proxy use, no `update.sh` path that the server runs (`update.sh`, `install.sh`, `start.sh`, `reset-password.sh` are byte-identical to 0.3.15 and not in the image) |
| Backup and restore (`server/system_backup.go`, `db/backup.go`) | the console exports the database, the data folder and the skills, and restores such a package: the upload is checked and unpacked beside the data (no absolute path, no `..`, no symlink, only regular files and folders, size and count limits, table and column names checked against the live schema), and the **next start** replaces data and tables; the process ends with status 75 to be started again. It also asked the update hub (removed) and used `RestartRequested` of `update.go` | kept, admin-only; the build would not have compiled without `restart.go` (patch 2); the runtime now starts ARTEX again on status 75, at most five times a run. A restored package can replace the skills the agent runs and the settings (keys, password hash): restore only your own packages |
| New listeners | `server/forward_proxy.go`: `127.0.0.1:0` (a random port), a credential-free forward proxy to the current upstream proxy or direct, for ARTEX's own tools. The main listener's default is still `:8787`, the recording proxy `127.0.0.1:8788` | loopback only: nothing to patch for the new one; `-addr` and `-proxy` stay checked by patch 1 and the binary. In the pod it adds no reach the agent did not have (its network is the sandbox's) |
| Auth | `/mcp` (an MCP server for external agents: `GET`/`POST`, token-authenticated, **off by default**: 404 while off; Bearer header only; scopes `read`, `task:create`, `task:control`; Origin and source-IP checks; no file, shell or settings tools); optional HTTP Basic Auth gate (`server/basic_auth.go`, off by default, bcrypt, its own cookie); `GET /api/basic-auth/check` (204, public); `/api/version` (JWT). **No `/api/internal/*`**. `authInit` is still the first caller's; the public routes are `/api/auth/*`, `/api/health`, `/api/basic-auth/check`, the static console and `/mcp` | patch 2 keeps `authInit` refused and wraps `/mcp` too in the loopback Host and same-origin check; leave `/mcp` and Basic Auth off (a readiness probe of `/api/health` would need the Basic credentials when it is on) |
| CORS | `cors()` was rewritten: still `Access-Control-Allow-Origin: *`, now also `Authorization` as an allowed header, and it **reflects a loopback Origin with `Allow-Credentials: true`** on any port (so any page on any loopback port could read the API with the admin's cookie) | **patched** (patch 2): a pass-through; the Host must be the loopback and the Origin the request's own origin, for the API, the console and `/mcp` |
| Browser-side exfiltration | the console renders Markdown from findings and agent answers, remote images allowed, no `Content-Security-Policy` | **patched** (patch 2): `img-src 'self' data: blob:; connect-src 'self'; form-action 'self'`, so a prompt-injected image never makes the operator's browser ask another host |
| Shell and process execution | the Go side is as before: `os/exec` only in `customtool.go` (admin-created tools) and the removed updater. New `intercept/*` parses the agent's shell and Python commands for the approval layer (new module `mvdan.cc/sh/v3`: parse and expand, no execution). No Docker or Podman socket use anywhere | OK |
| Files | `task_files.go` (a task's files: `os.Root`, no traversal or symlink escape), `workspace/preview` (images; follows a symlink an agent made, admin only), the Repeater (`/api/repeater/send`: the pentest tool; blocks loopback and link-local, dial-time guard only on the direct path), `internal/webfetch` (the agent's fetch, retries direct when a proxy fails), credentials and intelligence (off by default; harvested credentials go to the configured LLM when on) | OK for an authenticated admin in a container with the sandbox's network; the Repeater and WebFetch can reach what the sandbox allows, nothing more |
| `internal/httpidentity` | every outbound request carries a random browser User-Agent (`ARTEX_HTTP_USER_AGENT` fixes one) | informational: ARTEX's traffic is no longer attributable by User-Agent |
| Dependencies, Go | `go 1.26.3` to `1.26.10` (the pinned image's version); new `mvdan.cc/sh/v3 v3.10.0` (2024, a mainstream parser); `go-mitmproxy` 1.9.2 to 1.9.5 (2026-11-12); `golang.org/x/{crypto 0.58, net 0.61, text 0.43, mod 0.41, sync 0.24, sys 0.49, tools 0.51}` (2026-08 to 2026-10); norma unchanged; no `replace`; 9 module versions new in `go.sum`, every one at least 28 days old on 2026-12-10, checked by the build against go.sum and the checksum database | OK |
| Dependencies, npm | 26 new packages, all CodeMirror 6 / Lezer (`@codemirror/*`, `@lezer/*`, `crelt`, `style-mod`, `w3c-keyname`, `@marijn/find-cluster-break`) and `i18next` 27.1.0, `react-i18next` 18.0.1, `html-parse-stringify`; none changed or removed; every `resolved` is `registry.npmjs.org` with an `integrity` hash, none has an install script (`sharp` has one, as in 0.3.15, and the build runs `npm ci --ignore-scripts`); the newest is `i18next` of 2026-11-09 (31 days old) | OK, the lock is used (`npm ci`) |
| Upstream's Docker and CI | the Dockerfile adds `tzdata` and `TZ=Asia/Shanghai`; `release.yml` changed; a new `demo.yml` (a Vercel mock build); `vercel.json` | not used (sandbox-ai builds from the source with its own Containerfile; nothing is downloaded that the Containerfile does not pin) |
| Language | the console has i18n (`web/src/i18n`): `DEFAULT_LOCALE = "zh-CN"`, `en`, `localStorage` key `artex_locale`; the Go side picks no language (its errors carry a stable `code` the console translates, the message stays Chinese); the schedules' default zone is Asia/Shanghai unless the schedule says "system"; the agents' prompts, tool descriptions and the texts they get back are Chinese and some ask for Chinese answers | patches 6, 8, 9 and 10 below |

Findings that need no patch but are worth knowing: the JWT of the console is also accepted from a cookie that the
console's JavaScript sets (not HttpOnly, SameSite=Lax; as in 0.3.15); the Basic Auth gate has no rate limit (as the
login has none); the MCP server is an agent-to-agent path (an external agent can start tasks against targets), so it
stays off.

## What sandbox-ai patches (11 patches and `REMOVE`)

| | What | Rebased? |
|---|---|---|
| `REMOVE` | `selfupdate/`, `server/update.go`, `server/update_test.go`, **new:** `server/update_settings.go`, `server/update_settings_test.go` | extended |
| 1 `main` | no self-update, loopback-only `-addr`/`-proxy`, `-admin-password-file`, `-keys`; **new:** status 75 only for the backup restore (`exitRestart`) | rewritten for the new `main.go` (the restore step moved the code the old patch anchored on) |
| 2 `server` | no `POST /api/auth/init`, `SetAdminPassword`, no `/api/update/*` routes, no CORS, loopback Host and same origin, a token in a URL only for event streams; **new:** `restart.go`, the update hub out of `backupRestore`, the CSP, `/mcp` under the same checks (`sandboxOrigin(top)`), the new `cors()` replaced | rewritten (`cors()`, the routes, `Handler()`'s end changed) |
| 3 `enrich` | the system's resolvers | applies unchanged (offsets only) |
| 4 `db` | the seeded browser MCP is the image's pinned `playwright-mcp` | applies unchanged (offsets only) |
| 5 `egress` | no default exit-IP probes; the settings' help text | new |
| 6 `web` | English is the console's default language | new |
| 7 `web` | no update badge, no update card | new |
| 8 `agent`, `sidequestion` | the built-in agents' prompts in English | new |
| 9 tool texts | the tool descriptions, the texts the agents get back, the finding workflow's prompts, the judge's prompt, the intercept rules' messages, the platform's block message, in English | new |
| 10 `skills` | the three skill documents the agents read (`api-recon`, `scopesentry`), in English | new |
| 11 `traffic` | the recording proxy keeps go-mitmproxy's dial-first CONNECT (`UpstreamCert` true on every client connection) and a Go test of it | new |

The build checks each in the source after the patches apply and, for the listeners, the password and the update routes, in
the built binary (`sandbox/Containerfile.artex`); `tests/test_artex.py` pins the Containerfile, the patches' content and
their structure.

### English by default (patch 6)

`web/src/i18n/config.ts`: `DEFAULT_LOCALE = "en"`, `SUPPORTED_LOCALES = ["en", "zh-CN"]`; `resolveLocale` returns
`zh-CN` for a saved `zh`, `zh-CN`, `zh-TW` and so on and `en` for everything else (an unknown or a missing value
too). The first render, `i18next`'s `lng` and fallback, the page's `lang` attribute, title and description are English.
The language switch (`language-switcher.tsx`), the storage key `artex_locale` and every Chinese message stay; a user who
chose 简体中文 keeps it. Text the console has not put through i18n stays Chinese (its `PAGE-AUDIT.md` lists what the
authors' own audit left open); the Go side's error messages stay Chinese with a code the console translates. No Go
or shell code of the image picks a language by time zone (upstream's Dockerfile sets `TZ=Asia/Shanghai`; the image does
not use it).

### The agents in English (patches 8, 9 and 10)

ARTEX's built-in agents (Auto, asset mapping, solo pentest, the default assistant, goals, main agent, planner, worker,
reporter, retester), their fixed blocks and their skills were Chinese and asked for Chinese answers. The patches translate the text
inside string literals and nothing else: the line structure of every file is unchanged, tool names, JSON keys,
template placeholders (`{{.Goal}}`), format verbs and escapes are the same on every line, and the authorised-scope rules
and the OPSEC and constraint blocks keep their force. A demand to answer in Chinese became a demand to answer in
English. Strings that code matches stay as they are (listed in the patch's header).

The prompts are seeded into the table `agent_prompts` (`seedPrompts`, only when no version exists) and "reset to
default" and the one-time reseeds of the orchestration take `BuiltinPromptSeeds()`: all of them read the patched text.
A **fresh database** is English. A database kept with `--artex-data session` from an older ARTEX keeps the prompts it
seeded (and the tool texts), until you press "reset to default" for the agent in the console; sandbox-ai does not
rewrite what a user may have edited.

**What stays Chinese in what the agents read, and why:**

- The judge of the approval layer (`intercept/prompt.go`) still has to write the three labels `实际操作：`, `成功后的后果：`
  and `命中规则：` of its comment in Chinese, because `ParseVerdict` splits on them; its prompt says so and asks for the
  text after each label in English. The `[模型]` prefix of its decisions and the token `超过` of the script-reference limit
  are matched by code and by the console. The judge's 120-character limit became 80 words. A database that saved the old
  Chinese judge prompt as its own keeps it (the English output contract is appended after it).
- The keyword list of one grep in the `api-recon` skill (it must match Chinese messages in a target's JavaScript), the
  aliases of the report's section names, the quota-error markers of the LLM providers, the legacy texts the seeds
  compare with, the seeded agents' names and descriptions (the console maps them to English), and the rule names of the
  built-in intercept rules (seed keys). A rule's message, which the agent reads when it blocks, is English.
- Not translated (open): the errors of `db/` that a tool passes on to the model (the list_assets query language, the scope
  tools, finding lookups), the MCP server's tool errors (for external clients), the Jev judge's request texts
  (`intercept/jev`, only with a `jev` profile), and the console-API errors and activity texts that only a human reads.
- Upstream's tests that pin Chinese text (a dozen in `agent/` and `server/`) would fail against the patched text; the
  build runs only sandbox-ai's own tests.

### The recording proxy's CONNECT (patch 11; a live pentest of 2026-12-10)

**Finding.** An agent's pentest of the recording proxy (`127.0.0.1:8788`) reported "the proxy answers 200 Connection
Established before the connection to the remote end exists": `CONNECT 1.1.1.1:443` got 200 and no byte ever came,
while a name that does not resolve got 502. An agent that reads the 200 as "port open" writes a false positive.

**Where the 200 is.** The proxy is go-mitmproxy v1.9.5 (`proxy/entry.go`, `handleConnect`) with ARTEX's addon
(`traffic/traffic.go`); ARTEX sends no CONNECT answer itself. The module has two ways for an intercepted CONNECT:
with `ClientConn.UpstreamCert` true (its default) `httpsDialFirstAttack` opens the connection to the target first
(`httpsDial`) and answers 200 only if that worked, else 502; the passthrough path (`directTransfer`) dials first the
same way; with `UpstreamCert` false `httpsDialLazyAttack` answers 200 first and dials after the client's first bytes.
ARTEX never sets it false, so its proxy is dial-first as RFC 9110 9.3.6 asks. This was run, not only read: against
the built package a CONNECT to a closed loopback port gets `502`, to a listening server `200` and a tunnel that carries
bytes, plain and intercepted; with a later addon forcing `UpstreamCert=false` the same closed port gets `200
Connection Established` (so the tests tell the two paths apart).

**Why the 1.1.1.1 case still gives 200.** In the development sandbox every TCP connection to any address completes at
once (checked with plain sockets to `1.1.1.1:443`, `203.0.113.9:443`, `10.254.254.254:22`: connected in under a
millisecond, nothing ever answers), because the sandbox's network accepts the SYN before anything is asked of the
destination. The proxy's dial therefore succeeds and the 200 is true to what the proxy can know: the TCP connection
exists, the target behind it does not answer. The closed-port and unresolvable cases are refused as they should be,
every other address looks open. No proxy can see past that: the client sends its first bytes only after the 200. This
belongs to the sandbox's network, not to ARTEX (the pod's network was not measured here, only this development
sandbox's); a tunnel counts as open only once the target's own protocol answers (a TLS handshake, an HTTP response).

**The patch** (`0011-connect-dial-first.patch`) is therefore not a rewrite of the CONNECT handling: it pins the
behaviour that is right. `sink.ClientConnected` sets `UpstreamCert = true` on every client connection, so the lazy
path (which would answer 200 for any target) cannot be switched on by another addon's setting, and
`traffic/connect_dial_test.go` brings the tests (`TestConnectDialFirstRefused`: a closed port gets 502 and never 200;
`...PlainTunnel`, `...Intercepted`: a listening server gets 200 and the tunnel carries bytes, plain and TLS-intercepted;
`...IsPinned`). The build vets `./traffic`, runs them (`-run TestConnectDialFirst`) and greps for the pin.
go-mitmproxy is neither patched nor vendored (no `replace`; `go.mod` and `go.sum` stay upstream's, so the module's checksum
check stays whole).

**Open.** (1) A dial that times out is answered 502, not 504 (go-mitmproxy answers 502 for every dial error and its
direct dialer has no timeout of its own: the operating system's connect timeout or the client's own ends it); a 504
or a dial deadline would need a patched copy of the module through a `replace` into the tree. Not done: it does not
change what a client learns, and a vendored fork of a proxy library is more to keep than the gain. (2) A network
that accepts every connection (above) has to be told apart at its own layer.

## What was checked here, and what not

- The tree of the tag was computed and compared; `REMOVE` and all eleven patches apply to it with `git apply` (the
  test `tests/test_artex.py` does it with `ARTEX_SOURCE` set to an unpacked archive of the commit).
- The translated files were compared with the originals with their string literals emptied: identical code (a small
  lexer of Go's literals, comments and runes); every line has the same format verbs, placeholders and escapes.
- **Not compiled and not built:** this machine has neither Go nor Podman, and no toolchain was downloaded. The
  patched Go and the console are checked by reading, by the lexical comparison and by the build's own checks, which
  run at `sandbox-ai build artex`: `go vet` of the patched packages, sandbox-ai's Go tests, `go build`, the binary's
  checks. A live start (the server on the loopback, the console in English, 401 without a login) still has to be
  shown by `scripts/live_check.sh --only artex-live` after the image is built.
- Tests of upstream that pin Chinese text (for example `agent/terminalreason_test.go`, `prompt_test.go`, side-question
  tests) will not pass against the patched text; the build runs only sandbox-ai's own tests, not upstream's.
