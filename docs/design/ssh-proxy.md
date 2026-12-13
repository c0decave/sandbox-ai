# SSH proxy: variant 3 of "SSH keys the agent never sees" (research 2026-12-11, built 2026-12-12, 0.2.78)

Status: **built** (branch `feature/ssh-proxy`; user guide: [docs/guide/ssh.md](../guide/ssh.md)). The sections below the "As built"
part are the research of 2026-12-11 and its prototype (`research/ssh-proxy-prototype/`); where they differ from the decisions
(the policy, the recording, injection, forwards, the default), **the decisions and "As built" hold**. Sources are cited inline;
"age" is counted from 2026-12-11 (rule: pin releases at least 14 days old).

## Decisions of 2026-12-12 (binding; they override the proposals below)

1. **Default mode.** `proxy` is the default of `ssh-keys add` and `--ssh-key NAME` (modes `proxy`, `mcp`, `agent` stay selectable). A key
   kept before keeps its stored mode; a record without one takes `proxy` (said in the release notes).
2. **Record everything, redact nothing.** Typed input and output of interactive sessions (asciicast v2 `i` and `o`), exec commands with
   their output, SFTP and scp per file (not per chunk), forwards. Not redacted, not even with `redact_activity` on; said at `ssh-keys add`
   and in the docs.
3. **Live: watch, inject, kill** (app, CLI `sessions|watch|inject|kill|replay`; web: list and replay). Injected input is marked as the human's.
4. **Forwards and shells: all allowed, only recorded** (no nanny, no asks). A `-L`/`-D` connection is opened from the target's side, a
   `-R` forward makes the target listen and reach into the sandbox's loopback: both recorded as such.
5. **asyncssh 2.24.2 + cryptography 50.0.2** pinned by hash in the image, **liboqs 0.16.0** built for `sntrup761x25519-sha512`. Kex order
   `mlkem768x25519-sha256`, `sntrup761x25519-sha512`, `curve25519-sha256`; ciphers chacha20-poly1305, aes256-gcm, aes128-gcm; host keys
   ed25519, ecdsa, rsa-sha2-512/256.
6. **Upstream crypto: modern only**; a legacy target is **asked once** (`ssh-legacy-crypto@HOST`) and then allowed with a warning in the log.
7. **Agent to proxy: no login** (the proxy listens only on the sandbox's own loopback); pinned upstream host keys as variants 1 and 2 (an
   unpinned one is asked once with its fingerprint: `ssh-pin-host`, never trust on first use).

## As built (0.2.78)

| Piece | File | What |
|---|---|---|
| the proxy program | `sandbox/ssh_proxy_server.py` | asyncssh server per target port + client upstream; `Records` (events.jsonl, caps), `Cast` (asciicast v2), `Session` (watch, inject, kill), `ProxySFTP` (per-file aggregation), `ProxyProcess` (shell/exec), forwards, `Control` (JSON lines on a unix socket), `Asker` (approval files) |
| the host side | `sandbox/ssh_proxy.py` | record -> members (`check`), ports, the per-run Ed25519 host key (pure Python, RFC 8032), the agent's two files, `create_command`, plan/notes/record, the CLI (`sessions`, `watch`, `inject`, `kill`, `replay`), recordings finder |
| the launcher | `agent_sandbox.py`, `services.py` | `check_ssh_proxy`, `load_ssh_proxy_module`; the proxy is a **member** of the pod like ARTEX/Cairn (created, initialised, proven to be in the pod's user namespace, started after the supervisor's firewall and proxy are up; the supervisor waits for its first port) |
| the image | `sandbox/Containerfile.ssh`, `.lock`, `build_image.sh` | venv with the locked wheels, liboqs built in a stage of its own, build check `sntrup_available and mlkem_available`, build-hash label over the four files |
| questions | `approvals.py` | words for `ssh-legacy-crypto` and `ssh-pin-host` (category `KIND@HOST`) |

- **Where it runs:** one container per key (`POD-service-sp-NAME`), `--user 0:0` (root of the pod's user namespace = the host user), no
  capabilities, no-new-privileges, read-only root, `/tmp` tmpfs, on the pod's network (the sandbox's firewall, allow-list, kill switch,
  VPN). The targets are opened on their ports (`--allow-tcp`, source "ssh key NAME").
- **The key:** the secret becomes an environment variable of `podman create` (never an argument or a file), the per-run host key too; the
  proxy removes both from its environment at start.
- **The agent's files:** `/etc/ssh/ssh_config.d/sandbox-ai.conf` and `/etc/ssh/ssh_known_hosts` (read-only mounts of files in the
  session folder; no private key in the session folder, which the agent can read).
- **Recordings:** `<log dir>/ssh-TIME-RUN/` (`events.jsonl`, `sNNNN.cast`), mounted rw into the proxy container only; the agent's container
  has the log directory at `/sandbox/log` where Firejail hides it, as it hides `connections-*.jsonl`. Caps: 16 MiB a session, 1 GiB a run,
  256 MiB of events, 5000 recordings (.cast files) a run (the rest is counted, an event says so). Also bounded: 64 connections of the
  agent at once (the next is refused, `refused` what=connection), 20000 sessions kept in memory (the oldest ended ones go; events.jsonl
  keeps them), one SFTP read answered with at most 1 MiB, one question at a time per host (a refused host key is not asked again for 5 min).
- **SFTP:** every operation (hardlink and lsetstat included) goes to the target or is refused; none is served from the proxy container's own
  file system (review 0.2.78 B: the two extensions were, from asyncssh's base class).
- **Control:** `<run folder>.ssh/ctl/ctl.sock` (0700, the host's folder, mounted into the proxy container only); ops `hello`, `sessions`, `watch`,
  `inject`, `kill`. Where a unix socket does not cross to the engine (macOS), the CLI uses `podman exec -i CONTAINER python -I
  ssh_proxy_server.py ctl`, which bridges to the same socket.
- **Events** (`events.jsonl`): `proxy-start`, `connection`, `login`, `upstream-ok` (kex, cipher, legacy), `upstream-failed`, `legacy-crypto`, `pin-asked`,
  `session-start`/`session-end` (shell, exec, sftp, scp, forward), `sftp-op`, `sftp-file`, `forward`, `forward-failed`, `pty-resize`, `signal`, `inject`,
  `kill`, `refused`, `recording-capped`.
- **Cast details:** header `sandbox_ai` (session, kind, target, user, command, pty, peer, run); events `o` `i` `r` (resize) `m` (marker: `human` before an
  injected `i`; `end: REASON` last). Players that know only `o`/`i` ignore the others.
- **Tests:** end to end with the real `ssh`, `scp`, `sftp` against the real proxy process and an asyncssh test upstream (no `sshd` in the sandbox the
  tests were written in): `tests/test_ssh_proxy_e2e.py`, `test_ssh_proxy_live.py` (forwards, questions, control), `test_ssh_proxy_cli.py`,
  `test_ssh_proxy_host.py`, `test_ssh_proxy_start.py`, `test_ssh_proxy_server_unit.py`.
- **Not verified here (needs Podman):** the image build (liboqs, the lock), the pod member's start (`podman create/init/start`, the user namespace check),
  the supervisor's firewall with the proxy's connections, `sntrup761x25519` against an OpenSSH 9.0-9.8 target, macOS.

## Goal

- The agent uses **plain `ssh`, `scp`, `sftp`, `git` over ssh, `rsync -e ssh`** - no MCP tools, no key, no agent socket.
- sandbox-ai **terminates** SSH (per-run host key, trusted inside the sandbox like the TLS CA), logs in upstream with the
  real key (key auth, pinned upstream host keys), and sees everything: PTY transcript, live view, exec commands, SFTP/SCP
  operations, forward requests.
- Policy of variant 2 applies (read-free / ask, transfer rules, circumvention throttle); everything lands in the run's logs.
- Crypto: kex `mlkem768x25519-sha256`, `sntrup761x25519-sha512`, `curve25519-sha256`; ciphers `chacha20-poly1305@openssh.com`,
  `aes256-gcm@openssh.com`, `aes128-gcm@openssh.com`; MACs etm only; host keys ed25519, ecdsa, `rsa-sha2-512/256`.

## Comparison

| | **asyncssh** | **ssh-mitm** | **sshpiper** | warpgate / Teleport | OpenSSH ProxyJump |
|---|---|---|---|---|---|
| What | Python SSH client+server library | MITM audit tool (CLI app) on paramiko | Go reverse proxy, plugins (gRPC) | bastion products with web UI/DB | client feature |
| Licence | EPL-2.0 OR GPL-2.0+ | **GPL-3.0** | MIT | warpgate Apache-2.0; Teleport AGPL-3.0 | BSD |
| Latest | 2.24.2 (2026-11-27, 14 d), 2.24.1 (2026-10-04), 2.24.0 (2026-06-27) | 6.0.1 (2026-10-14), 6.0.0 (2026-09-10), before that 5.0.1 (2025-01-22) | v1.6.3 (2026-12-04, 7 d - too young), v1.6.2 (2026-11-20, 21 d), v1.6.1 (2026-08-06) | warpgate v0.32.0 (2026-12-08); Teleport 18.11.10 (2026-11-16) | - |
| Upstream login with OWN key | yes (`client_keys`, `agent_path`) | yes (`--auth-key`, remoteauth) but built around passing the client's creds through | yes (plugin returns a mapped private key) | yes | no (client's own key, end-to-end) |
| Pin upstream host keys | yes (`known_hosts` object, in memory) | only fingerprints (`--remote-fingerprints`; without them it accepts and warns) | yes (`known_hosts_data` in yaml/lua plugin, `VerifyHostKey` RPC) | yes | n/a |
| kex | **mlkem768x25519 (pyca, no liboqs, since 2.24.0)**, curve25519; sntrup only with liboqs | paramiko pinned `==5.0.0`: no mlkem (5.1.0, 2026-10-17, adds it), **no sntrup** | Go x/crypto 0.59: mlkem768x25519 yes, **no sntrup761** | russh / Go | OpenSSH's |
| ciphers | **chacha20-poly1305**, aes-gcm | **no chacha20-poly1305** (paramiko: aes-ctr/cbc/gcm), no sntrup | chacha20, aes-gcm | yes | yes |
| Sees PTY | yes (own handlers) | yes: mirror shell, logs (`script` + asciinema formats) | yes: asciicast / typescript files, admin gRPC live stream | yes, own formats + web replay | **no** |
| Sees exec commands | yes (`exec_requested`) | yes | only as raw channel data | yes | no |
| Sees SFTP / scp ops | **yes**: our own `SFTPServer` subclass sees each op; `allow_scp` serves legacy `scp -O` through it | yes (SFTP/SCP interceptors, replace/store files) | **no** (channel is piped, no parsing) | partly | no |
| Forward requests | callbacks per request | interception (tunnels, SOCKS) | piped | yes | tunnels the whole encrypted stream |
| Policy hook | in-process Python, async, exactly where we need it | plugin entry points, but paramiko monkeypatches (`workarounds/`), threads | auth-time only (gRPC plugin); no per-command hook | their own RBAC | none |
| Fit for our container | library, our code, our policy | separate program, adapter needed | separate program, adapter needed | too big (DB, web UI, accounts) | cannot see anything |

Facts behind the table:

- **ssh-mitm** (https://github.com/ssh-mitm/ssh-mitm, https://pypi.org/project/ssh-mitm/6.0.1/): requires Python 3.11+, 14 runtime
  dependencies (aiohttp, textual, lxml, protobuf, pyte, ...), `paramiko==5.0.0`, `cryptography>=50.0.0`. It replaces
  paramiko internals (`Transport._send_kex_init`, `patch_thread`, `patch_channel` in `sshmitm/cli.py`), so every paramiko
  update risks breaking it. Terminal logs: `ScriptLogFormat` (`script`/`scriptreplay`) and `AsciinemLogFormat`
  (`.cast`). Mirror shell: a local port per session; reads and injects. Its purpose is auditing foreign clients
  (password capture, "accept the client's key", FIDO phishing) - most of the code is irrelevant or unwanted for us.
  Install of 6.0.1 here stopped at the package guard (a dependency younger than 14 days) - the tree of unpinned
  dependencies is itself a maintenance cost. Not run.
- **GPL-3.0**: running it unchanged as a separate program in its own container is "mere aggregation"; sandbox-ai (MIT) would
  talk to it only by files/sockets/CLI. But our policy hooks would have to be **plugins loaded into its process = GPL-3.0
  code**, and shipping the container image means offering its source. Doable, but the licence follows every adapter.
- **asyncssh** (https://github.com/ronf/asyncssh, changelog https://asyncssh.readthedocs.io/en/stable/changes.html):
  2.24.0 moved ML-KEM to the `cryptography` package; **sntrup761 still needs liboqs** (found via `ctypes`); chacha20 and
  Ed25519 via `cryptography` since 2.22.0; requires `cryptography>=48.0.1`, Python 3.10+. Security-fix cadence is high
  (2.23.1, 2.24.1, 2.24.2: SFTP/SCP path and chroot escapes, packet-length limits, auth race, decompression limit) -
  good that it is maintained, but it means the server side is attack surface (see Risks). EPL-2.0 is file-level
  copyleft: using it as a library from MIT code is fine; changes to asyncssh's own files must be published; keep the
  GPL-2.0+ alternative in mind; add to `THIRD-PARTY.md`.
- **sshpiper** (https://github.com/tg123/sshpiper, MIT, v1.6.2 `go.mod`: x/crypto v0.59.0): per-connection routing and
  key mapping are the product; recording is `--screen-recording-dir` with `asciicast` or `typescript` (PTY channels
  only; `cmd/sshpiperd/asciicast.go` reads `pty-req`, `env`, `window-change`, `shell`/`exec`); no SFTP/scp parsing anywhere
  in the Go code; the admin gRPC API (off by default) streams terminals live. A good "terminal recorder", too coarse
  for "sees SFTP ops and applies read-free/ask".
- **warpgate** (https://github.com/warp-tech/warpgate, Apache-2.0, Rust/russh) and **Teleport**
  (https://github.com/gravitational/teleport, AGPL-3.0): complete bastions with users, SQLite/cluster state, web UI.
  They record and replay, but carry accounts, a database and a web admin - far from a small component.
- **ProxyJump/ProxyCommand**: the jump host only forwards the client's TCP stream (`direct-tcpip` / stdio); the client
  still does the whole SSH handshake end to end with its own key. Nothing to see, nothing to decide. (Useful only as the
  mechanism that points ssh at the proxy, see below.)
- **paramiko 5.1.0** (2026-10-17), source read: ciphers aes-ctr/cbc/gcm + 3des; kex ecdh, dh-group*, curve25519, mlkem768x25519;
  **no chacha20-poly1305, no sntrup761**. Anything built on paramiko cannot meet the cipher list.

## Recommendation

- **asyncssh as a library in our own proxy**, in a container like the other ssh containers (`sandbox/Containerfile.ssh`
  style): it is the only candidate that gives all three at once - the crypto list (except sntrup without liboqs), a
  server API that sees exec/shell/SFTP/scp/forward requests in-process, and a client API for the upstream leg with pinned
  host keys. License works with MIT sandbox-ai; no GPL plugin question; our policy code (`ssh_keys.py` rules) runs
  in-process.
- **sshpiper** is the runner-up if time matters more than control: transcript + live view within a day, but
  SFTP/exec policy would be missing, so it would only ever replace the recording half.
- **Do not build on ssh-mitm**: wrong purpose, GPL-3.0 plugins, paramiko = no chacha20/sntrup, fragile monkeypatching.
- Pin: asyncssh **2.24.1** now (the package guard refused 2.24.2, exactly 14 days old; take 2.24.2 from 2026-12-12 on,
  it carries more security fixes) with `cryptography==50.0.2` (2026-09-30); Debian bookworm's `python3-asyncssh` is 2.11
  (no ML-KEM, no recent fixes) - install a hashed wheel in the image instead. Linux and macOS: pure Python + wheels,
  runs in the same Podman/Bubblewrap container kinds as variant 1/2.
- Algorithm reality check: this sandbox's OpenSSH client is 9.2 (offers sntrup761x25519, no mlkem; mlkem arrived in OpenSSH
  9.9, default in 10.0). Without liboqs the proxy and a 9.2 client negotiate `curve25519-sha256` (plus
  chacha20-poly1305). The agent hop is loopback, so a post-quantum kex there matters little. It matters on the
  **upstream hop**: the proxy (as client) offers mlkem768x25519 to servers >= 9.9 and, with liboqs, sntrup761x25519 to
  servers 9.0-9.8 (Debian 12's sshd) - decide whether curve25519 is an allowed fallback there (question 8).

## Architecture

```
agent sandbox (netns N)                      ssh-proxy container (shares N, like a "service")        target
  ssh/scp/sftp/git ---- 127.0.0.1:P(target) --> [asyncssh server: per-run host key, no client auth]
  ssh_config + known_hosts (read-only)            policy -> recorder -> [asyncssh client: real key, pinned host key] --> sshd
                                                    events.jsonl + *.cast  --> run log, app (live view / replay)
```

- **Where the key lives**: sandbox-ai's secret store -> the proxy container's tmpfs (0400, read once, as in variant 1/2).
  Never in the agent's sandbox. The proxy's own network reaches only the targets (`ssh-keys` targets, `mcp_egress` as variant 2).
- **How the agent's ssh is pointed at it** (no `ProxyCommand` needed): one loopback port per target, the container shares
  the sandbox's network like today's "services". Written read-only into the sandbox:
  `/etc/ssh/ssh_config.d/sandbox-ai.conf`
  ```
  Host db1.example.com
      HostName 127.0.0.1
      Port 22101
      HostKeyAlias db1.example.com
      StrictHostKeyChecking yes
      ForwardAgent no
      ForwardX11 no
      IdentityFile none
      PreferredAuthentications none
  ```
  and `/etc/ssh/ssh_known_hosts`: `db1.example.com ssh-ed25519 <per-run proxy host key>`. So `ssh db1.example.com`, `scp`,
  `git clone ssh://db1.example.com/repo` work unchanged by name. This is the same trust story as the TLS CA: a per-run
  key, valid only for this run's proxy. A target outside the list: connection refused (no listener).
- **Auth toward the proxy**: none (`begin_auth` returns False; loopback only, the sandbox's own network). The upstream login
  is made inside `begin_auth`, so an upstream failure is an auth failure for the agent (tested). The agent's user name
  is passed upstream unless the key record pins a user.
- **Upstream**: `asyncssh.connect(..., client_keys=[key], agent_path=None, config=None, known_hosts=<pinned object>,
  preferred_auth=publickey, same algorithm lists)`. Host key not pinned => the existing `ssh_pin_host` question, never
  trust-on-first-use.
- **Per channel**: shell/exec -> `create_process` upstream with pty size, env, window changes and signals forwarded, exit
  status passed through; `sftp` subsystem and `scp -t/-f` (legacy) -> our `SFTPServer` subclass replays every operation on
  an upstream SFTP client (open/read/write/close/stat/rename/remove/mkdir/listdir/...); other subsystems, `direct-tcpip`,
  `tcpip-forward`, streamlocal, agent and X11 forwarding -> refused and logged.

## Policy and logging

- **Exec**: variant 2's classes (`READ_FREE`, `KEY_LIKE_COMMAND`, ask) before the command goes upstream; refusals are
  `ssh-refused` records and count in `runtime.SshThrottle` (3 in 10 minutes = circumvention, 15 minutes pause) - the
  same code paths, new sources: refused forward, key-like SFTP path, unknown subsystem.
- **Interactive shell**: commands typed in a shell cannot be classified; policy is per session, not per command:
  *ask once at open* (target, user, who), then record + live view + a "kill session" button. This is the honest gap
  against variant 2 - say so in the docs.
- **SFTP/scp**: per operation: key-like paths refused (also `stat`/`lstat`: existence leaks), size limit per transfer,
  uploads checked by the secret guard (needs staging the file on the proxy's tmpfs, then forwarding; prototype streams
  without it), writes outside an allowed directory optional. Logged per file (open/close with bytes), not per chunk
  (the prototype logs chunks: 264 events in the demo, 140 of them `write` chunks - far too noisy).
- **`rsync -e ssh`, `git-upload-pack`**: arrive as an exec; the command is judged, the byte stream is not parsed (git
  pushes to non-public hosts only; rsync content not inspectable - same limit as variant 2's exec).
- **Logs**: `events.jsonl` (JSON lines: login, upstream-ok/failed, exec, shell, sftp, scp-legacy, pty-resize, signal,
  session-end, forward-refused, subsystem-refused, connection-end) into the run's connection log; one `.cast` per
  shell/exec-with-pty session (asciicast v2: https://docs.asciinema.org/manual/asciicast/v2/).
- **Recording content**: output only by default. Passwords typed at a no-echo prompt are not in the output (the terminal
  does not echo them), so they are not recorded; input recording is an option (`"i"` events) with the risk named below.
  Run secrets (`redaction_values`/guard) are masked in `.cast` text and in logged commands.

## What the app shows

- Run > Activity > "SSH sessions": one row per session (target, user, kind shell/exec/sftp/scp, start, duration, exit,
  refused count); right-click: Replay, Copy command, Kill session (every list's commands also on right-click).
- **Replay**: `.cast` rendered with a terminal emulator widget (pyte-style, speed control, search); the file also plays with
  `asciinema play`.
- **Live view (mirror)**: the proxy exposes a read-only event stream on a unix socket (the prototype's recorder already
  fans out output chunks to subscribers and flushes the `.cast` per line - `tail -f` shows a running session, measured: the
  file grew after each typed line); the app renders it; `sandbox-ai ssh-keys watch RUN` does the same in a terminal.
- **Exec/SFTP/forward**: table of events with the verdict; the refused ones highlighted as evidence.

## Prototype results (`research/ssh-proxy-prototype/`, run on Debian 12 / OpenSSH_9.2p1, asyncssh 2.24.1, cryptography 50.0.2)

- Files: `sshproxy_proto.py` (proxy), `upstream_testd.py` (test upstream: **no `sshd` is installed in this sandbox**, so an
  asyncssh server with real bash on a PTY, SFTP, scp plays the target), `run_demo.py` (drives `ssh`, `scp`, `scp -O`, `sftp -b`,
  a PTY session), `pq_client.py`, `demo-output.json`. Run: `python run_demo.py WORKDIR` in a venv with asyncssh.
- **ssh, scp (SFTP mode and `-O`), sftp batch, exec with stdin/stdout streams, interactive PTY, exit status, window size: all work.**
  The client directory held only `config` and `known_hosts`; the real key was read only by the proxy process.
- `ssh -vv` negotiated: `kex: algorithm: curve25519-sha256` (9.2 has no mlkem; sntrup dropped: no liboqs), `host key algorithm:
  ssh-ed25519`, `cipher: chacha20-poly1305@openssh.com MAC: <implicit>`, `Authenticated ... using "none"`; the proxy also offers
  `ext-info-s` and strict-kex (Terrapin mitigation). Upstream leg: ed25519 key, pinned host key, chacha20-poly1305.
- An asyncssh client offering only `mlkem768x25519-sha256` connects and gets chacha20-poly1305 (ML-KEM works without liboqs);
  `ecdh-sha2-nistp256` and `diffie-hellman-group14-sha256` are refused.
- Legacy refused by the proxy for OpenSSH clients: `diffie-hellman-group14-sha1`, `aes128-cbc`, `ssh-rsa` host key,
  `aes256-ctr`+`hmac-sha2-256` (MACs are moot: the allowed ciphers are all AEAD).
- Recorded: asciicast with the typed command and its output, 4 inputs -> the file grew 4 -> 7 -> 10 -> 12 lines during the session;
  `events.jsonl` has 6 exec events (one refused by policy: `rm -rf`, exit 126 and the message to the agent), SFTP ops
  (`lstat stat open read write fsetstat mkdir listdir rename remove rmdir`), the legacy `scp -t`, a refused `-L`
  (`direct-tcpip`) and `-R` (`tcpip-forward`), and a refused subsystem (`ssh -s netconf`).
- A key-like path via SFTP (`scp host:.ssh/id_rsa`) is refused by the hook and logged `allowed: false` (`stat`/`lstat` checked too; the scp client only prints a generic error).
- Throughput, 30 MB `scp` on loopback: 0.36 s through the proxy vs 0.25 s straight to the (asyncssh) upstream: the Python data path is
  not the bottleneck (~80 MB/s); a 2 MB test file 0.17 s.
- Bugs found while building (so they are not rediscovered): asyncssh's SFTP subsystem sends no `exit-status`, so OpenSSH's
  `scp` (SFTP mode) exits 1 after a correct transfer - fix: `channel.exit(0)` in `SFTPServer.exit()`; an unknown subsystem
  fell through to a shell - fixed by refusing all but `sftp`; the server must use SFTP v3 (`MIN_SFTP_VERSION`), what OpenSSH, Go
  and Paramiko clients speak.
- Not tested: real `sshd`, sntrup (needs liboqs), OpenSSH >= 9.9 clients (mlkem from the agent side), `git` over ssh
  (an exec; same path as the stdin/stdout test), rsync, large directory trees, many parallel sessions, idle/keepalive.

## Risks

- **The proxy parses what a hostile agent sends** (SSH packets, SFTP, scp): asyncssh had many security fixes in 2.23.1-2.24.2.
  A compromise of the proxy process yields the real key (it is in its memory). Mitigations: container with no caps, read-only
  root, no network except the targets, own user; pin and update promptly; later split key from parser: the proxy gets only an
  agent socket of the key container (variant 1's OpenSSH `ssh-agent` + filter) and asks it to sign - **but asyncssh does not do
  `session-bind@openssh.com`, so destination-constrained keys cannot be used there**; the filter alone would constrain it.
- **The shell gap** (see Policy): the human sees everything, but cannot veto a typed command; only the session as a whole.
- **Secrets in the transcript**: output may contain secrets the human types (`cat .env` on the target) - recordings are private
  run data, kept with the run's logs, masked by the guard, deleted with the run.
- **Fidelity**: SFTP extensions not forwarded (copy-data, hardlink, limits - clients fall back); no `ProxyJump` through the
  proxy; agent forwarding/X11 refused; clients that need SFTP v4+ or `keyboard-interactive` upstream not covered;
  `sntrup` needs liboqs in the image (not in Debian 12).
- **Size**: transcripts of busy sessions (`top`, `tail -f`) grow without bound - rotate and cap per run, like logs.
- **Third-party currency**: asyncssh/cryptography are young pins; the package guard (14 days) delays security fixes by two weeks - an
  exception path for security releases is needed.

## Effort (rough)

- Container + proxy (shell, exec, forwards, recorder, host key per run, ssh_config/known_hosts into the sandbox): 3-4 days.
- Policy/throttle integration, secret guard on uploads (staging), approvals, `ssh-keys` mode `proxy`, CLI: 3 days.
- App: sessions list, replay widget, live view, kill: 3-4 days. Tests (real clients against a real `sshd` in CI): 2 days.
- liboqs build for sntrup: 1 day (optional).

## Open questions for the user (answered 2026-12-12: see "Decisions" above; question 3 and 4 as decided, 9 and 10 as built)

1. **Make it default?** Variant 3 would replace variant 1 (same key container idea, strictly more visible); keep 2 for MCP-only agents? Proposal: modes `mcp` (2), `proxy` (3, new default for agents that run ssh themselves), `agent` (1, legacy/opt-in).
2. **Record typed input** (`"i"` events)? Default proposal: **no** (passwords typed at prompts would be in the file); output only. Needed only for live injection/forensics.
3. **Live injection** (human types into the agent's session) or **watch only**? Proposal: watch only first; injection as a later, separate permission.
4. **Port forwarding** (`-L/-R/-D`): refused always (variant 2 rule), or ask per request with a target list? Needed e.g. for DB tunnels. Proposal: ask per forward, off by default.
5. **Interactive shells**: allow with ask-once + kill switch (my proposal), or refuse shells and allow only exec/sftp/scp for `read-free` keys?
6. **Per-target policy defaults**: shell `ask`, exec `read-free`, SFTP read free / write ask / key-like refused, uploads scanned - or the stricter variant-2 default "everything but reads asked"?
7. **Auth toward the proxy**: none on loopback (proposal) or a per-run client key in the sandbox (no real gain, more config)?
8. **Upstream crypto strictness**: refuse targets whose sshd offers no PQ hybrid (OpenSSH < 9.0), or allow `curve25519-sha256` fallback with a warning in the log? And build liboqs for sntrup (Debian 12 targets) or accept curve25519 there?
9. **Uploads and the secret guard**: stage whole file on the proxy's tmpfs and scan before forwarding (delay, size cap), or scan only what fits in a window, or only log?
10. **Recording storage**: where, how long, size cap per run, redaction of run secrets in `.cast` - and may recordings leave the machine (never, as proposed)?
11. **Public Git hosts**: still never (variant 2 rule), now enforced by the proxy's target list - confirm.
12. **Licence of dependencies**: ok to add asyncssh (EPL-2.0 OR GPL-2.0+) to the image and `THIRD-PARTY.md`? Alternative sshpiper (MIT) as a recorder only.
13. **Key split** (key in an agent container, proxy only signs) as phase 2, accepting that destination constraints are impossible there?
