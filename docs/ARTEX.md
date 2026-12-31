# ARTEX in sandbox-ai: review, patches and design

ARTEX (RuoJi6/ARTEX, **AGPL-3.0**, Go with a Next.js console) is an AI penetration-testing platform: a server with a
web console, PostgreSQL for its settings, SQLite stores for what it finds, and agents of its own (the norma harness)
that run shell commands, nmap, a headless browser and custom tools against targets you give it, with an LLM of your
choice. sandbox-ai runs it as a part of its own, `--artex`: a container beside the agent in the session's pod, built
by sandbox-ai from the reviewed source with sandbox-ai's security patches. Reviewed on 2026-11-22 (phase 1, v0.3.15);
the integration the same day (phase 2); updated to v0.3.31 and reviewed again on 2026-12-10 (see the design note).

The user asked for it with a warning: "check if we can integrate artex ... but check for backdoors of it. if none we
add it" - "they claim they have removed the backdoors spreaded with other versions, we still have to be careful".

## The source

| | |
|---|---|
| Repository | https://github.com/RuoJi6/ARTEX (the original, Autumn-27/ARTEX, is gone; RuoJi6 is one of its developers), licence AGPL-3.0 |
| Commit | `253a8eeac3b278cd4ff383674a31a0edcc34e143`, tag `v0.3.31`, 2026-11-23 (17 days old when pinned on 2026-12-10); git tree `025c3c32839ed2a54c07031d530b69ac395cafc9`. The first review (phase 1, below) read `a91b27feb7168c1486f827559bc48a589a920012`, tag `v0.3.15`, 2026-10-09, git tree `22083e0bb9db66b76b94814f368d0d1dc5c3adbb`; what changed up to v0.3.31 was reviewed on 2026-12-10: [design/artex-0.3.31-review.md](design/artex-0.3.31-review.md). v0.3.32 (2026-11-27) was too new |
| Agent harness | `github.com/Autumn-27/norma v0.4.3` (commit `320ae329`, 2026-09-30), Apache-2.0, its `h1:` hash in ARTEX's `go.sum` (recomputed from the tag in the review) |
| Never used | any `artex` image (the backdoored `tomicdd/artex` and every other), a release zip, `install.sh`, `update.sh`, the upstream `Dockerfile`; not failsafe-security/artex's HEAD (5 days old at the review) |

## The review (phase 1), in short

No backdoor was found in the source: not in ARTEX v0.3.15 (v0.3.31: design/artex-0.3.31-review.md), not in norma v0.4.3, not in failsafe-security/artex. The
reported backdoor of the `tomicdd/artex` image (a `captcha` field of the login handled by `sh -c` before the password
check) exists in no published source: no `captcha`, no exec path in `server/auth.go` at v0.3.15 and seven later tags.
The only unauthenticated routes are `/api/auth/status|init|login|change-password`, `/api/health` and the static
console; no encoded payload, no hidden host, no telemetry. What reviewed means: the auth, the routes, self-update,
workspace, uploads, custom tools, MCP discovery and the start read line by line; the rest of the 63 k lines of Go and
56 k lines of console code by whole-tree scans for every exec, listener, outbound connection, URL, IP, decoder and
hidden character; every npm package's integrity compared with the registry (772 + 85); every direct Go module's hash
recomputed. Not read: the indirect Go modules, the npm packages' code, Chromium and Playwright.

Not clean without conditions - risks by design, each closed or contained below:

| | Finding | Severity | What sandbox-ai does |
|---|---|---|---|
| U1 | Self-update downloads and runs whatever the latest GitHub release of the hardcoded repository is (integrity, no signature), checked on every console load; at start `Bootstrap()` installs a staged binary | High | removed at the build (patch 1, `REMOVE`), checked in the source and the binary |
| U2 | The first caller of `POST /api/auth/init` becomes the admin, and the admin can run commands | High | the route is gone, the handler refuses; sandbox-ai sets the password before ARTEX listens (patches 1, 2) |
| U3 | `Access-Control-Allow-Origin: *` on every API answer, the token accepted from `?token=` | Medium | no CORS header, Host and Origin checked, no token from a URL (patches 2, 14) |
| U4 | Listeners on every interface (`:8787`), an unauthenticated recording proxy on `:8788` | Medium | loopback only, enforced by the binary (patch 1); nothing of the pod published |
| U5, U6 | Authenticated command execution by design; its agents run with permissions bypassed, as root upstream | High (by design) | its own container: user 1000, no capabilities, read-only root, no file of yours, the sandbox's network (below) |
| U7 | The upstream image is unpinned and pipes NodeSource into a shell | Medium | not used: sandbox-ai's own `Containerfile.artex`, everything pinned |
| U8 | Runtime installs (ripgrep through npm, `npx @playwright/mcp`, skills telling the model to `npm install`) | Medium | `NORMA_RIPGREP_NO_INSTALL=1` with rg in the image, the browser MCP seeded as the image's binary (patch 4), no npm/npx in the image |
| U10 | Asset enrichment asks public DNS resolvers (Cloudflare, Google, Quad9, OpenDNS) for every target name | Low | the system's resolver, which is the sandbox's DNS (patch 3) |
| U9, U11-U14 | npmmirror in a skill's lock, TLS checks that can be switched off, LLM keys in PostgreSQL in clear, the JWT key readable by its agents | Low/Info | contained: nothing leaves but through the allow-list; with `--llm` ARTEX holds no key at all |

## sandbox-ai's changes (AGPL: where they are)

sandbox-ai builds ARTEX unmodified except these security changes, each a file in `sandbox/artex-build/` (and in the
image at `/opt/artex/sandbox-ai`, with `/opt/artex/SOURCE` naming the commit), applied at every build and reviewed
line by line:

- `REMOVE`: `selfupdate/`, `server/update.go`, `server/update_test.go`, `server/update_settings.go`,
  `server/update_settings_test.go` - the self-update, its HTTP routes and its proxy setting.
- `patches/0001-main-no-self-update-loopback-password.patch` (`cmd/artex/main.go`): no `selfupdate.Bootstrap()`, no
  boot state, no settle timer; exit status 75 only for the console's restore of a backup (`server/restart.go`; the
  runtime starts ARTEX again, up to five times a run, and the start applies the restore); `-addr` and `-proxy` must be loopback addresses (127.0.0.0/8, ::1,
  localhost; default `-addr 127.0.0.1:8787`); `-admin-password-file` (required) is read and the password set with
  `server.SetAdminPassword` before the server exists; `-keys` is the folder of the JWT key (upstream: beside the
  binary, read-only in the image).
- `patches/0002-server-admin-password-same-origin.patch` (`server/`): no `POST /api/auth/init` route and its handler
  refuses; `SetAdminPassword`; no `/api/update/*` routes; `cors()` adds no header; `sandbox_origin.go` refuses a
  request whose Host is not the loopback or whose Origin is another origin; `?token=` only on a GET with
  `Accept: text/event-stream` (patch 14 drops that too).
  Since v0.3.31 `cors()` also reflected a loopback Origin with credentials: it is a pass-through now, `/mcp` sits
  behind the same Host and Origin checks, and the console's answers carry `Content-Security-Policy: img-src 'self'
  data: blob:; connect-src 'self'; form-action 'self'` (a Markdown image in a finding or an answer never makes the
  operator's browser ask another host).
- `patches/0003-enrich-system-resolvers.patch` (`enrich/`): dnsx resolves through `/etc/resolv.conf`'s nameservers;
  none: DNS enrichment off.
- `patches/0004-browser-mcp-pinned.patch` (`db/db.go`): the seeded browser MCP is `playwright-mcp --headless
  --no-sandbox --executable-path /usr/lib/chromium/chromium`, not `npx @playwright/mcp`.
- `patches/0005-egress-no-public-probe.patch` (`server/egress_probe.go`, the proxy test's help text): the default exit-IP
  probes (api.ipify.org, ifconfig.me) are an empty list; only an address the operator sets is asked.
- `patches/0006-web-english-default.patch` (`web/src/i18n/config.ts`, the page's `lang`, title and description): English
  is the console's default language; the language switch (English, 简体中文) and `artex_locale` stay.
- `patches/0007-web-no-update-ui.patch`: no update badge in the top bar and no update card in the settings.
- `patches/0008-agent-prompts-english.patch`, `patches/0009-tool-texts-english.patch`: the built-in agents' prompts
  (seeded into the `agent_prompts` table and used by "reset to default"), their fixed blocks, their tool descriptions
  and the texts they get back, in English, and no demand to answer in Chinese. Text inside string literals only.
- `patches/0010-skills-english.patch`: the skill documents the agents read (`api-recon`, `scopesentry`), in English.
- `patches/0011-connect-dial-first.patch` (`traffic/traffic.go`, a Go test): the recording proxy answers a CONNECT 200 only
  once its connection to the target exists and 502 when it does not (go-mitmproxy's dial-first path, pinned); a network
  that accepts every connection itself still shows every address as open (docs/design/artex-0.3.31-review.md).
- `patches/0012-auth-cookie-per-console.patch` (`server/auth.go`, `server/server.go`, `web/src/lib/auth.ts`, a Go
  test): the login token's cookie is the console's own. Upstream's console wrote `artex_token` from script for the
  host, every port (cookies know none), for 7 days: two consoles on 127.0.0.1 overwrote each other's, and any script
  of the page could read it. The cookie is needed (the backup's export, a task's file downloads and image previews
  are plain links the browser fetches with it), so the server sets it at the login: `artex_token_PORT` (the port the
  browser reaches the console at), HttpOnly, SameSite=Strict, `Path=/api/`, as long as the token (12 hours, not 7
  days); only that name is read; `POST /api/auth/logout` drops it. With the runtime's new signing key at every start
  (below), a token or cookie of an earlier start is refused. The browser still sends the cookie to other servers on
  127.0.0.1 under `/api/` (no cookie can be scoped to a port): it is valid only for this run's ARTEX, for 12 hours.
  The patch also gives upstream's own Go tests of the cookie its new name; the build runs them.
- `patches/0013-llm-context-from-env.patch` (`agent/provider.go`, a Go test): `FromEnv` reads
  `ARTEX_LLM_CONTEXT_K` and `ARTEX_LLM_MAX_TOKENS`; a start with `--llm` sets them from the model's window (num_ctx,
  else what the server loads or reports): ARTEX compacts in time instead of assuming 200K. ARTEX treats a window
  below 32K as 32K (its prompts and tools need it): the start warns.
- `patches/0014-auth-no-url-token-own-page.patch` (`server/auth.go`, `web/src/lib/api.ts`, Go tests): no token
  from a URL (upstream took `?token=` for event streams, where it lands in logs and the history: the console's
  same-origin event streams send the cookie), and the cookie only on a request whose `Sec-Fetch-Site` is
  `same-origin` or `none` (or absent): a page of another server on 127.0.0.1, the same site for the browser,
  cannot use it.
- `tools/package.json`, `tools/package-lock.json`: Playwright's MCP 0.0.84 and CLI 0.1.23 with their Playwright
  1.65.0-alpha-2026-10-30, integrity-locked.

The build checks after the patches apply: no `selfupdate` import, no `/api/update/` or `/api/auth/init` route, no CORS
header, no `dnsx.DefaultResolvers`, no `https://api.ipify.org` or `https://ifconfig.me`, no Chinese demand to answer in
Chinese in the agents' prompts; the patched lines there. In the built binary: `go list -deps` holds no
`selfupdate`, the route strings are absent, `-h` names `-admin-password-file`, and the binary refuses `-addr
0.0.0.0:8787`, `-proxy :8788` and a start without a password file. `tests/test_artex.py` checks every one of these, and
with `ARTEX_SOURCE` set to an unpacked archive of the commit also that the tree is the reviewed one and the patches
apply.

The AGPL: using ARTEX for yourself puts no duty on you. sandbox-ai does not ship ARTEX: your build fetches it from
GitHub and applies the patches above, and the modified program runs on your machine for you. If you let others use it
over a network, or pass the image on, the AGPL asks you to offer them its source: the commit above plus the patches
in `/opt/artex/sandbox-ai`.

## The image (`sandbox-ai build artex`, `sandbox/Containerfile.artex`)

| Stage | What | Pinned |
|---|---|---|
| source | GitHub's archive of the commit (`codeload.github.com/RuoJi6/ARTEX/tar.gz/COMMIT`), its git tree computed and compared, `REMOVE` and the patches, the source checks | the commit and the tree; Debian at the snapshot |
| web | `npm ci --ignore-scripts` of ARTEX's own `web/package-lock.json` (npm checks every package's integrity), `NEXT_TELEMETRY_DISABLED=1`, `next build --webpack` as a static export (Turbopack's production build needed more than 5 GB of memory) | `node:22.23.4-bookworm-slim@sha256:5ec23b7c...` (2026-11-05) |
| build | `go mod download && go mod verify` with `GOSUMDB=sum.golang.org` and `GOPROXY=https://proxy.golang.org`, `GOFLAGS=-mod=readonly`, `GOTOOLCHAIN=local`, `CGO_ENABLED=0`, `go telemetry off`; `go vet`; sandbox-ai's Go tests of its patches; `go build -tags embedui`; the binary checks | `golang:1.26.10-bookworm@sha256:5de7c99e...` (2026-11-05) |
| tools | `npm ci --ignore-scripts` of `artex-build/tools`, no browser download | the lock (2026-10-30/31) |
| what runs | Debian 12 from `snapshot.debian.org/.../20261104T000000Z` (apt's signatures checked): PostgreSQL 15.19, Chromium 156.0.8078.79, nmap 7.93, ripgrep, python3, git, curl, jq, dig, whois, netcat; Node 22 (no npm, no npx); the binary, ARTEX's skills, its LICENSE and README; user `artex` (1000) | `debian:bookworm-20261104-slim@sha256:734a72b3...` (2026-11-05) |

Every pin was at least 14 days old on 2026-11-22. Another commit, tree, base or snapshot given as a build argument is
refused by `sandbox-ai build artex`. A new ARTEX release is reviewed first, then its commit, tree and patches change
together.

## The part (`--artex`, `sandbox/artex.py`, `sandbox/artex_runtime.py`)

- **Where it runs**: `POD-service-artex`, a container in the session's pod started like a service (`sandbox/services.py`):
  created, initialised, proven to be in the pod's user namespace (and behind the VPN's kill switch with `--vpn`), and
  started only once the sandbox's supervisor has its firewall and proxy up. It shares the pod's network: the agent's
  firewall, allow-list, connection proxy, approvals, kill switch, VPN or Tor - whatever ARTEX's agents try.
- **What it may do**: user 1000 (PostgreSQL refuses root, and ARTEX's agents get no root), `--cap-drop=ALL`,
  `no-new-privileges`, a read-only root, its own `/tmp` and `/dev/shm`, limits of 4 GB, 2 CPUs and 2048 processes.
  nmap runs without raw sockets (connect scans), Chromium without its own sandbox (the container is the boundary).
  Scan with `nmap -sT -Pn` (`-sS`/`-sU` need raw sockets; without `-Pn` nmap pings 80 and 443 first): the firewall
  holds each new port of an allowed target until the proxy dialed it, so nmap sees open, closed and filtered as the
  target answers (docs/guide/network.md, "dial first"). It shares the pod's loopback with the agent: with
  `--browser-control agent|both` the firewall refuses the browser's control port (127.0.0.1:9222) to ARTEX's user, so
  its agents cannot drive the agent's browser. On the pod's loopback ARTEX's user reaches only its own ports (8787,
  8788), the connection proxy and the DNS stub; any other port there (a `--service`, the agent's own servers) answers
  it with a reset (review r5). An upstream proxy set in ARTEX's console (its forwarder on an ephemeral loopback port)
  does not work there.
- **What of this computer it sees**: read-only files only - `artex_runtime.py`, its configuration (`artex.json`: ports,
  data folder, the LLM's placeholders), the sandbox's `resolv.conf` and `hosts`, the run's CA certificate. No folder of
  the project, no HOME, no login, no engine socket. Its data (PostgreSQL's cluster, ARTEX's stores and workspace, its
  JWT key, its skills) is the session's Podman volume (`sandbox-ai-svc-KEY_artex-0`, the default since 0.2.84: see
  "Its data" below), or a tmpfs with `--artex-data fresh` and in a start that keeps nothing.
- **Its start** (`artex_runtime.py serve`): PostgreSQL on a Unix socket only (`listen_addresses` empty), trusting only
  user 1000; then ARTEX with `-addr 127.0.0.1:8787 -proxy 127.0.0.1:8788`, its environment made from scratch (the
  database, the folders, the LLM's placeholders, the CA, `NORMA_RIPGREP_NO_INSTALL=1`, `NEXT_TELEMETRY_DISABLED=1`,
  `DO_NOT_TRACK=1`, Playwright's MCP on the image's Chromium - nothing inherited), and the admin password through a
  pipe on `-admin-password-file /dev/fd/N`. Before them: a `postmaster.pid` a hard kill left on the kept data is
  removed unless a PostgreSQL of that data runs under its PID (in a new container that number can be another
  process, and PostgreSQL would refuse to start), and ARTEX's token signing key (`keys/jwt.key`) is written new, so
  that a login of an earlier start dies with its password.
- **Its end**: ARTEX crashing once its console was up is started again after 2, 4 and 8 seconds (three times in a
  row; a run of 10 minutes starts a new count); the console's restore of a backup (exit 75) starts it again as
  before. PostgreSQL ending (out of memory, a full disk) stops ARTEX and ends the container with status 69: it is not
  started again in the container, since a postmaster that ended may leave its backends and their shared memory
  behind; the session's next start is safe (the data is kept). The launcher watches the container (`podman wait`):
  when it ends while the run goes on, its output is kept at once in the start's log folder
  (`service-artex-RUN.log`), the start says `error: ARTEX ended (exit N: why); its output: FILE`, `console.json` is
  marked `"state": "ended"` (`sandbox-ai artex console` says so), the forward stops taking connections, and the agent
  runs on. ARTEX ending before its console was up fails the start at once with that file (not after the 240 s of its
  ready wait). At the run's end the launcher stops the container with `podman stop --time 25` before it removes the
  pod (whose `--time 0` kills at once): the runtime ends ARTEX (10 s at most), then PostgreSQL's fast shutdown (8 s
  at most) - no crash recovery at the next start, nothing in progress lost.
- **The admin password**: chosen by sandbox-ai at every start (24 random bytes, URL-safe), handed to podman in its
  environment (`--env SANDBOX_AI_ARTEX_PASSWORD`: the name on the command line, never the value), taken out of the
  runtime's environment before anything starts (ARTEX and its agents' shell never get it in theirs), set by ARTEX
  before it listens. A password changed in the console holds until the next start. Kept for `sandbox-ai artex
  console` in the run's ARTEX folder beside the run's directory (0700, the file 0600), removed with the run. What the
  password guards is the console against everything outside ARTEX's container (this computer's other processes and
  browser pages, the sandbox's agent): ARTEX's own agents run as ARTEX's user and can read what ARTEX can - its JWT
  key, its database, the container's initial environment - which is ARTEX's design (U5, U14), not a way out of the
  container.
- **Its data** (`--artex-data session`, the default wherever the start is kept): PostgreSQL's cluster with the
  findings, ARTEX's stores and workspace, its skills and its JWT key in the session's Podman volume
  `sandbox-ai-svc-KEY_artex-0` (KEY: the session's id, stable across renames; labelled with it and with the
  sandbox-ai state it belongs to). Every run of the session - `sandbox-ai resume`, a restart, `--session NAME`
  again - mounts the same volume: the runtime makes PostgreSQL's cluster and ARTEX's database only when they are
  missing, copies the skills only once, and the new start's admin password replaces the kept one (`SetAdminPassword`: ARTEX's
  `SetSetting`, an upsert). Its JWT key does not: the runtime writes a new one at every start, so a console login
  (token or cookie) of an earlier start is refused.
  No two sessions share a volume (the key ends at `_`, which no service name has; the service name `artex` is
  ARTEX's: `--service artex` is refused). No session opens another engagement's findings: a new session never gets
  the key of any volume of ARTEX's data (kept, left without a record, another installation's), and the volume also
  carries its session's own id (`sandbox-ai.service-volume-owner`, new for every session): a start refuses a volume
  of its name whose labels (state, key, owner) are not its session's, naming `sandbox-ai artex data list|delete`.
  Deleting the session asks whether ARTEX's data goes too (`sandbox-ai delete NAME --yes --artex-data keep|delete`;
  the app and the web page ask whenever the session has ARTEX's volume, whatever its options say now); without an
  answer (no terminal, the expiry of unused kept starts) it is kept and said. ARTEX's volume goes only when the
  delete names it: when Podman does not answer the listing, the delete stops (gc skips that start) and nothing is
  removed; a removal that fails is said and recorded as kept. Kept data: `sandbox-ai artex data list` (`--json`)
  names each volume of this installation (its state label) with its size and the session it was of,
  `sandbox-ai artex data delete VOLUME` removes it (never `--force`), `sandbox-ai gc` names those kept and their
  total size. A session whose first start failed takes the volume it made along. `sandbox-ai artex console
  [--json]` and the start name it; back it up with `podman volume export VOLUME --output artex-data.tar`. `podman
  volume import VOLUME artex-data.tar` restores it into a session's volume while it is stopped - only into an emptied
  one: an import adds to what is there, and the files of the new session's own cluster (its first start made one)
  would mix with the backup's (`podman run --rm --network none --user 0 -v VOLUME:/v --entrypoint find
  localhost/sandbox-ai-artex:latest /v -mindepth 1 -delete` empties it). ARTEX's own backup and restore ("Getting its
  findings out") needs none of that. A copy, move or
  duplicate of the session takes it along (0.2.91: `sandbox-ai artex data send SESSION` here, `... receive SESSION`
  there): its volume exported while the session is held still (a running one paused - ARTEX runs in its pod), imported
  into the new session's own volume before its first start, never into one that holds data already; a host too old
  for it gets its update offered, else the copy says so with these commands. `--artex-data fresh` (and a start that keeps
  nothing, `--no-keep`): a 2 GB tmpfs, new at every start; `--artex-data session` there is refused.
- **The console**: once the services' answer says ARTEX started, the launcher listens on this computer's
  `127.0.0.1:8787` (or `--artex-port`, or the next free of 20 ports) and hands each connection to its own `podman exec
  -i POD-service-artex python3 -I /sandbox-artex/artex_runtime.py connect`, which connects to ARTEX's loopback. No
  port of the pod is published and nothing listens on another interface; the forward is the same with podman machine
  on macOS - but there ARTEX's data volume lives in the machine's VM (`podman machine rm` or `podman machine reset`
  deletes its findings: back them up first), ARTEX's 4 GB come on top of the agent's `--memory` in the VM's memory
  (the start warns when the machine has less: `artex.machine_warning`), and its build needs about 5 GB. Any local user of this computer can reach 127.0.0.1: the password and ARTEX's Host and Origin checks hold.
  `sandbox-ai artex console [RUN] [--json]` shows the address, the user (`ARTEX`) and the password; `--json` with RUN
  is that start's object (a name of several starts: exit status 2 naming their runs), without RUN always a list
  (`[]`). The forward keeps its state in the run's ARTEX folder (`state.json`: starting, forwarded, not forwarded and
  why), which the command says instead of "none running"; a new start removes a crashed one's `console.json`, and
  only runs whose launcher lives are shown. The listener sets `SO_REUSEADDR` (a quick restart finds the last
  forward's connections in TIME_WAIT: before, the console moved to the next port - another origin, the login lost -
  or with `--artex-port` was not forwarded); on macOS the port is asked first (BSD lets it bind beside a listener on
  0.0.0.0). At most 64 connections at once (each is a `podman exec`); more are answered 503. A connection whose `podman
  exec` fails without a byte (the session paused by `sandbox-ai pause`, the container gone) is answered 503 saying
  so, not with an empty answer. On another host,
  `sandbox-ai hosts run HOST -- ... --artex` and `hosts run HOST -- artex console` say the SSH tunnel's command with
  the console's real port; `hosts run HOST --artex-tunnel -- artex console RUN` opens it until Ctrl+C. The web
  interface's *ARTEX console…* shows the address and user, the password only on request (a POST of its own), and
  *Open console* opens it from any browser, whatever host it runs on: the service gives the console a port of its own
  beside the service's (the same address and certificate), lets a connection through only with a live login of the
  web interface (its session cookie, taken out before ARTEX sees the request), names the console its own Host and
  Origin, and reaches another host's console through an SSH forward it holds (`artex_web_proxy.py`).
- **Its image's build hash**: `sandbox-ai build artex` labels the image `sandbox-ai.build-hash` with the SHA-256 of
  `Containerfile.artex` and every file of `artex-build/` (`artex.build_hash`). A start refuses an image of another
  hash, or of none (built before the label): its patches may not be this version's - `sandbox-ai build artex`
  again. `sandbox-ai outdated` and `sandbox-ai doctor` name such an image.
- **Its LLM**: with `--llm NAME[:MODEL]`, ARTEX starts with that server (OpenAI-compatible API at the address the
  sandbox reaches, its model), the window and answer limit sandbox-ai knows (patch 13) and its own placeholder
  `sandbox-ai-artex-llm-key-placeholder` as its key: the connection proxy swaps it for the real key on the wire, so
  ARTEX never holds one - only on its inference calls (`chat/completions`, `responses`, `messages`, `models`), and
  without the coding agent's loop guard (ARTEX's workers repeat a scan on purpose). A profile saved in ARTEX's console
  wins (also in a kept session's later starts): the start says so once the console is up. Without
  `--llm`, you configure the model in the console: its host must be on the allow-list (`--allow-host`), and a key typed
  there is stored in ARTEX's database (in clear, U14).
- **Its targets**: only what the allow-list opens (`--allow-tcp IP:PORT`, `--allow-host`, `--allow-domain`, `sandbox-ai
  net allow` during the run). The preset `artex-pentest` asks for the target and opens exactly its ports.
- **Its targets' TLS**: the connection proxy opens a target's HTTPS, so ARTEX's testssl.sh, sslscan or nmap `ssl-*` see
  the proxy's TLS; the target's real TLS is in the log (`upstream_tls`, `upstream_certificate`: `sandbox-ai logs RUN
  --connections --parsed --host TARGET`). Old appliances (TLS 1.0/1.1, old ciphers, 1024-bit keys) are reached;
  `--no-inspect HOST` or `--no-inspect ADDRESS` (an IP-only target; the preset's `--preset-value
  tls_unopened=ADDRESS`) passes a target's TLS through unopened - its requests are then not seen. Known limits:
  an HTTP/2-only (gRPC) target gets HTTP/1.1, cleartext HTTP/2 (h2c) is refused (raw under `--pentest-all`), WebSocket
  frames are not logged one by one.
- **The run's CA in its container**: ARTEX's tools trust the proxy's certificates without `-k`: OpenSSL's (curl,
  Python, nmap) by `SSL_CERT_DIR` (the system's folder and the CA's with its hash link), `SSL_CERT_FILE`,
  `CURL_CA_BUNDLE`, `REQUESTS_CA_BUNDLE`, `GIT_SSL_CAINFO` (one bundle: the image's CAs and the run's), Go by both,
  Node by `NODE_EXTRA_CA_CERTS`, Chromium by its managed policy `CACertificates`. With ARTEX's traffic capture on,
  ARTEX gives its worker its own CA in those files: `SSL_CERT_DIR` still holds the run's. nmap's `ssl-cert` shows the
  proxy's certificate (issuer: the run's CA), not the target's: that is no finding (the target's is in the log).
- **The agent beside it**: `SANDBOX_AI_ARTEX=http://127.0.0.1:8787` (the API in the pod); it gets no password.
- **The agent's credentials stay the agent's**: ARTEX shares the agent's network, so the proxy tells ARTEX's
  connections apart by their socket's owner (ARTEX's user, uid 1000, in the kernel's socket table): they get no Git
  login, no `--api-key`/`--publish` key, and the `--llm` key only for ARTEX's placeholder. Not covered: a request
  ARTEX has another process of the pod make for it (a `--browser` container's Chromium it drives, a server the
  agent runs on the loopback) is that process's.
- **Modes**: the mode `paranoid` refuses `--artex` (ARTEX's agents act without asking); `--artex` counts as an option
  that weakens a project's mode.

## Its API from a script

The console's API is the one its web console uses (`server/server.go` at the reviewed commit). With `curl` and `jq`
on the computer the console is forwarded to:

```bash
console=$(sandbox-ai artex console NAME --json)          # NAME: the start or session (its object; without NAME: a list)
url=$(jq -r .url <<<"$console")
token=$(jq -n --arg p "$(jq -r .password <<<"$console")" '{username: "ARTEX", password: $p}' |
        curl -sS "$url/api/auth/login" -H 'Content-Type: application/json' --data-binary @- | jq -r .token)
curl -sS "$url/api/tasks" -H "Authorization: Bearer $token" -H 'Content-Type: application/json' \
     -d '{"name": "web", "description": "Test http://10.10.10.5/", "goal": "Find what http://10.10.10.5/ exposes",
          "seed_first_intent": true, "worker_count": 1}'                    # 201 {"id": ...}
curl -sS "$url/api/exploration/findings" -H "Authorization: Bearer $token"  # what it found (stored in its database)
curl -sS "$url/api/tasks/ID/control" -H "Authorization: Bearer $token" -H 'Content-Type: application/json' \
     -d '{"action": "pause"}'                                               # pause | resume
```

`seed_first_intent` starts ARTEX's worker on the task at once (without it its planner runs first). The password is new
at every start; the target must be open (`--allow-tcp`, `--allow-host`, `sandbox-ai net allow`).

## Getting its findings out

What ARTEX found is in its database (the session's volume), not in a file of the project. To take it out:

- **In its console:** *Findings*, *Export*: the current filter, all or the ticked ones, as one Markdown file, a zip
  of one Markdown file per finding, CSV or JSON. *System*, *Settings*, *Backup and migration*: everything of ARTEX (its database
  and stores) as one `.tar.zst`, and its restore into another session's ARTEX.
- **From a script** (the token as in "Its API from a script"; `scope` is `all`, `filtered` with the list's filters,
  or `selected` with `ids=1,2`; `format` is `md-single`, `md-zip`, `csv` or `json`, `server/server.go` at the
  reviewed commit):

```bash
curl -sS "$url/api/exploration/findings/export?scope=all&format=md-single" -H "Authorization: Bearer $token" -o findings.md
curl -sS "$url/api/exploration/findings/export?scope=all&format=md-zip" -H "Authorization: Bearer $token" -o findings.zip
curl -sS "$url/api/system/backup/export" -H "Authorization: Bearer $token" -o artex-backup.tar.zst  # pause running tasks first (409)
curl -sS "$url/api/system/backup/restore" -H "Authorization: Bearer $token" \
     -H 'Content-Type: application/octet-stream' --data-binary @artex-backup.tar.zst  # 202; ARTEX restarts to apply it
```

The backup is ARTEX's own and the safe way to take an engagement into another session (or host): export it in the
old session's console, restore it in the new one's (its runtime starts ARTEX again after the restore, exit status 75;
the new start's password stays). A copy of the whole volume (`podman volume export`) also holds PostgreSQL's files.

## The proof of a pentest flow

`tests/test_artex_flow_live.py` (CI: `agents-live (artex)`) and `scripts/live_check_artex.sh` (a host, optionally a real
model) run the same flow (`tests/devtools/artex_flow.py`): a session as a user starts it - the preset `artex-pentest` with
`mode=all` for a throwaway target (its open port and a closed one) and the model -, a task through the API above,
ARTEX's worker fetching the target's page once with curl and storing a finding. Asserted: pentest-all is on for the
target only (`approvals all RUN --json`); the finding is listed and in its export (json, md-single, csv, md-zip); the
target saw the GET and the connection proxy's log names it (`event: http`, the method, the URL) as ARTEX's
(`process.artex`); `nmap -sT -Pn` from ARTEX's container finds the open port open and the closed one closed (the proxy
dials first); on the pod's loopback ARTEX's user gets a reset from the agent's listener; the model got the key on the wire and never the placeholder, ARTEX's
process holds `OPENAI_API_KEY=sandbox-ai-artex-llm-key-placeholder`, no process environment and no file of its data
folder holds the key; ARTEX's own requests to another path of the model's server get no key, and its model requests
ask for the answer limit it was told; a second target off the allow-list is not reached from ARTEX's container (`egress-denied.jsonl` names
it); after `session stop` and `session resume` a new password logs in, the old one is refused, the finding is still
listed; `session delete` removes ARTEX's volume. The scripted model answers ARTEX's calls as a model would and only
does that one GET and the report (docs/LIVE_CHECK.md, "ARTEX end to end").

## What was checked here, and what only a live run proves

Checked in the development sandbox on 2026-11-23 (Go 1.27.3 from sandbox-ai's signed toolchain catalog, GOSUMDB on,
`GOFLAGS=-mod=readonly`, `GOTOOLCHAIN=local`, Go's telemetry off; Node 26 for the console):

- GitHub's archive of the commit: its git tree is `22083e0b...`; `REMOVE` and the ten patches apply exactly as the
  build does, and the build's source checks hold.
- `go mod download` through proxy.golang.org and `go mod verify`: every module verified - except that the zips of
  `modernc.org/sqlite` and `modernc.org/libc` (and `klauspost/compress`) come from storage.googleapis.com, which this
  sandbox does not reach. `klauspost/compress` was fetched from GitHub instead (verified against go.sum all the same);
  the SQLite driver could not be had, so the server and the binary were compiled with an empty stand-in for that one
  package (it is imported only for its driver registration, `_ "modernc.org/sqlite"`).
- `go build` of every package and of `cmd/artex` (also with the console embedded, `-tags embedui`), `go vet` of every
  package whose test dependencies were there, `gofmt` of the patched files: clean.
- Go unit tests: every package's that runs without PostgreSQL passes; the tests that need PostgreSQL skip or fail
  for want of it (22), the SQLite ones for want of the real driver (29) - none for anything else. sandbox-ai's own
  tests of its patches (added by them: `TestLoopbackOnly`, `TestSystemResolvers`, `TestLoopbackHost`,
  `TestSameOrigin`, `TestSandboxOriginRefusesOtherHostsAndOrigins`, `TestCorsAddsNoHeader`,
  `TestExtractTokenTakesAURLTokenOnlyForAnEventStream`, `TestAuthInitAlwaysRefuses`,
  `TestSetAdminPasswordNeedsTheStoreAndAValidPassword`) pass, and the build runs them.
- The binary checks of the build against that binary: no `selfupdate` in `go list -deps`, no update or init route
  strings (the embedded console still names `/api/update/check` in its JavaScript, which is why the check looks for
  the routes, not the path), `-h` names `-admin-password-file`, and `-addr 0.0.0.0:8787`, `-proxy :8788` and a start
  without the password file are refused with sandbox-ai's messages.
- The console: `npm ci --ignore-scripts` (720 packages) and `next build` as a static export. Turbopack's build was
  killed at the sandbox's memory limit (about 5 GB free); `next build --webpack` built every page, so the recipe
  uses it.

Only the image build and a live start can show the rest; `scripts/live_check.sh --only artex-live` (it asks first)
builds the image (`sandbox-ai build artex`), starts an agent with `--artex` and checks the console on 127.0.0.1
(login with the password of `sandbox-ai artex console`, `POST /api/auth/init` refused, a foreign Origin refused,
`/api/update/check` 404), that PostgreSQL has no TCP port, and that ARTEX's own process environment holds no
password. Still to be seen there: the build with the real SQLite driver and Go 1.26.10, the Debian snapshot's
packages, PostgreSQL's cluster under the container's user on a tmpfs and a volume, ARTEX's start and its
migrations, the console through the forward in a real browser, that its tasks take the `--llm` configuration from
its environment (a profile of its console is the usual way; the environment is its fallback), the proxy's key and
CA for its Go client, and that the Playwright MCP takes the image's Chromium. The proof of a pentest flow (above) covers two of
these in CI and on a host: a task runs on the `--llm` configuration from its environment, and the proxy puts the key
in on the wire. The live check (tests/test_artex_live.py) has curl and Python in ARTEX's container reach a TLS
target through the proxy without `-k`, also with the capture's environment.
