# Security

[Deutsch](de/security.md) · [Guide index](README.md) · [README](../../README.md)

Security modes, the sandbox's isolation, canary files, secrets, limits and the administrator's policy.

**Contents of this page**

- [Security modes](#security-modes)
  - [Changing the mode of a running sandbox (`sandbox-ai mode`)](#changing-the-mode-of-a-running-sandbox-sandbox-ai-mode)
- [The sandbox's isolation](#the-sandboxs-isolation)
- [Containers inside the sandbox](#containers-inside-the-sandbox)
- [Resource limits](#resource-limits)
  - [System monitor](#system-monitor)
- [Administrator policy](#administrator-policy)
- [Permission-free agents](#permission-free-agents)
- [Canary files](#canary-files)
- [Secrets](#secrets)

**At a glance**

- **Modes:** `open` (everything allowed), `lax`, `low`, `medium` (the default), `high`, `paranoid` preset the options; in `high` and `paranoid` an option that would widen the sandbox is refused. `--mode high` sets one; `sandbox-ai mode` changes a running sandbox ([Security modes](#security-modes)).
- **Isolation:** a Podman pod or Bubblewrap, then Firejail; a guard confirms namespaces, capabilities, NoNewPrivs and Seccomp before the agent starts, and any failed check aborts ([The sandbox's isolation](#the-sandboxs-isolation)).
- **Secrets** are kept outside the sandbox (`sandbox-ai secrets set NAME`); **canary files** raise an alarm when an agent goes looking for credentials ([Secrets](#secrets), [Canary files](#canary-files)).
- **Limits:** memory, CPU and processes per sandbox, with a system monitor ([Resource limits](#resource-limits)); **the administrator's policy** holds for every user of a machine ([Administrator policy](#administrator-policy)).

## Security modes

A security mode is a preset of the options below, from `open` to `paranoid`.
The mode sets defaults; options may only narrow it. In `high` and `paranoid`
an option that would widen the sandbox beyond the mode is refused, with the
mode, where it came from and the laxer mode that would allow it:

```bash
./sandbox-ai claude --mode high            # short: -mo high
./sandbox-ai claude --mode high --allow-github
# agent-sandbox: --allow-github widens the security mode high (--mode): it opens hosts beyond the
# agent's provider ...; leave it out, or choose a laxer mode: --mode medium ...
```

| Mode | Network | Approvals | Workspaces, mounts | Devices, display | Other |
|---|---|---|---|---|---|
| `open` (app: *Everything allowed*) | as `lax`, and raw sockets (`NET_RAW`) and inbound connections (the firewall takes them and pasta forwards the agent's ports, `-t auto`; Podman on Linux - a port bound after the start is not forwarded by every pasta, podman machine's was not), this host's loopback, link-local addresses and the clouds' metadata services (said once at the start); names lead into private and link-local networks whoever gave them | off (`--ask=off`) | as given | as given | as `lax`, and no request filtering (`--pentest-all`), `--decide` exfil, relays, proxy-requests, address-names, embedded-urls `allow`, canaries `report`, young and new packages not asked, the secret guard and a known malicious package version reported only, no privacy check of pushes and writes (`--privacy-check=off`); telemetry stays off |
| `lax` | every outbound destination (`--egress-all-allow`), each connection logged by the proxy | off (`--ask=off`) | as given | as given | `--log-debug`; [canary files](#canary-files) only reported, a leaking token is not refused |
| `low` | `--profile development --allow-npm`: the provider, PyPI, npm, GitHub, the OpenAI and Anthropic APIs | on | as given | as given | |
| `medium` (default) | the agent's provider only | on | as given | as given | the launcher's own defaults: exactly a start without `--mode` (canaries: `credentials`, a read reported, a leaking token refused and the run stopped) |
| `high` | the provider only; nothing can be opened by options | on, answers at most for the run | `/work` writable, further workspaces read-only, no `rw` mounts | no `--device`, `--gpu`, `--gui-wayland` | privacy check of every push (`--privacy-check=always`), 4g memory, 2048 processes, CPUs at most the default; a ruleset asks before a write (POST, PUT, PATCH, DELETE) to any host but the provider, and once content from such a host [tainted the run](approvals.md#rulesets), before every MCP tool call; canaries `credentials` and `home`, a read asked about (the sandbox paused meanwhile), a leaking token stops the run |
| `paranoid` | as `high`, or `--offline` | on, answers only once | every workspace read-only (`--workspace-ro`): results leave as text or patches | as `high`, and no `--gui`/`--gui-vnc` | as `high`, and: a ruleset refuses every HTTP request but the provider's, no `-D`, no MCP server with network, `--log-debug`, 2g memory, 2 CPUs, 1024 processes; a read of a canary stops the run; MCP tool results and the agent's WebSearch and WebFetch taint the run too, and then its shell, file edits and fetches ask as well (through [its hooks](approvals.md#rulesets)) |

What narrowing means, option by option (in `high` and `paranoid`):

| Area | Narrows | Widens |
|---|---|---|
| Network | `--offline`, `--profile offline`, `--no-provider-defaults`, `--allow-http`, `--rules`, `--vpn` | every option that opens a destination: `--profile` (other than `offline`), `--egress-all-allow`, host sets (`--allow-github` ...), `--frontier`, `--allow-host`, `--allow-net`, `--allow-tcp`, `--allow-host-port`, `--dns`, `--nameserver`, `--llm`, a Git token (`--git-token-*`, `--git-credentials`: opens its server) |
| Proxy, approvals | `--ask=on` (narrows `lax`) | `--no-proxy`, `--no-inspect`, `--ask=off`; `--ask=allow` answers every question itself: allowed with a strict mode you chose (the start warns), refused with one a floor chose (`min_mode`, a preset's mode, `--mode-at-least`) ([approvals](approvals.md#approvals-and-browser-requests)) |
| Approval scope | the widest is `run` (`high`) or `once` (`paranoid`), or the policy's `max_approval_scope` if narrower | below `always`, remembered approvals are not applied |
| Privacy check | `always` is the strictest, then `public`, then `off` | the strict modes take only `always` |
| Workspaces, mounts | `--workspace-ro`, `ro` mounts | a `rw` mount |
| Canary files | the categories `credentials`, `home` are planted whatever `--canaries` adds | `--no-canaries` widens both strict modes |
| Secret guard | both strict modes refuse a request carrying a secret the start handed out to a host it was not given for; `high` asks before one carrying what looks like a credential, `paranoid` refuses it | `--allow-send` naming the value's kind and the host says where a secret may go; one with `*` widens ([secret guard](network.md#secret-guard)) |
| Devices, display | | `--device`, `--gpu`, `--gui-wayland`, `--nested-containers` (both strict modes); `--gui`, `--gui-vnc` (`paranoid`) |
| Limits | a smaller `--memory`, `--cpus`, `--pids` | a larger one or `none` |
| Agent | | `-D` (`--dangerously-skip-permissions`) widens `paranoid`; `--mcp NAME` widens `paranoid` when the server has network (an image server with `"network": "full"`, a command server without `--offline`) |
| HOME | `paranoid` keeps nothing beyond the run: every start discards its HOME (as `--no-keep`) | `--keep` and `--session`; a kept HOME from an earlier start cannot be brought back under `paranoid` (`sandbox-ai resume` refuses) |

- **`open`** is everything allowed in one switch (0.2.91): what no other mode opens - this host's loopback (Podman on Linux: `169.254.1.3`, pasta's `--map-host-loopback`; Bubblewrap: the gateway `10.0.2.2`, slirp4netns without `--disable-host-loopback`; a Mac: its own `127.0.0.1` at `192.168.127.254` through podman machine), names that lead into private, link-local and metadata addresses, names resolved by this host's own resolver (LAN names too: [network](network.md)), a known malicious package version (reported, said once) - besides everything `lax` and `--pentest-all` do. Everything still goes through the proxy and its log; the kill switch and `net cut` work as ever; telemetry stays off. Only the administrator's policy holds a part of it back (`forbid`, `forbid_decide`; `min_mode` refuses it): the start says which, the rest holds. No question beyond the one any laxer mode gets. The plan shows it under `mode` (`held`) and `host_loopback`.
- In `open`, `lax` and `low` a network choice (`--profile`, `--offline`, `--egress-all-allow`, `--no-provider-defaults`, `--local-config`) replaces the mode's network; other network options add to it.
- `high` and the laxer modes keep HOMEs by default ([every start](sessions.md#every-start-names-detach-keep-resume)); the HOME review before every rebirth applies, and a kept HOME keeps its canary files (same files and tokens) from run to run.
- **Taint:** the strict modes escalate once untrusted content entered the run (see *the run's taint* under [Rulesets](approvals.md#rulesets)). In `high`, content from any host but the provider taints the run, and from then on every MCP tool call asks. In `paranoid`, every MCP tool result and the agent's WebSearch and WebFetch taint it too (WebSearch runs at the provider, never passing the proxy); then the agent's shell, file edits and fetches ask too, through its hooks. `sandbox-ai net untaint` takes the taint back.

**During the run** the mode holds too: it is recorded in `run.json` and the supervisor's configuration. In `high` and `paranoid`, `sandbox-ai net allow` opens nothing the mode refuses at the start (`--allow-net`, `--allow-host`, `--allow-tcp`, host sets) and says which mode refuses it; the supervisor refuses it too, so a request written to the control socket by hand gets no further. Answers stay possible, capped at the mode's scope (`run`, `once`) in `sandbox-ai approvals` and again in the supervisor; `paranoid`'s HTTP rules keep refusing every request but the provider's.

**Where the mode comes from**, the first that is set:

1. `--mode`;
2. the key `"mode"` of the [project file](sessions.md#project-configuration-and-wizard) (not `--mode` in its options);
3. `"mode"` in `~/.config/sandbox-ai/defaults.json` (`{"version": 1, "mode": "high"}`);
4. `medium`.

- The administrator's `min_mode` ([policy](#administrator-policy)) is a floor: a mode below it is refused, whoever chose it; without a choice the floor is the mode. Options of a trusted project file count like command-line options.
- The sandbox of an MCP server ignores your default mode (its definition decides), not the policy's floor.
- `--dry-run` shows the mode under `mode` (name, origin, options it added, approval scope, whether further workspaces are read-only, its ruleset as `mode NAME` under `rulesets`). `sandbox-ai doctor` names the mode a start here gets and lists the modes; `sandbox-ai wizard` asks for the mode first and offers only what it allows.

### Changing the mode of a running sandbox (`sandbox-ai mode`)

```bash
sandbox-ai mode web                     # its mode now, the mode of its start, what it can change to
sandbox-ai mode web high --dry-run      # what would change at once, what needs a restart
sandbox-ai mode web high                # stricter: applied at once, without a question
sandbox-ai mode web medium              # laxer: asked first, naming what opens (--yes answers it)
sandbox-ai mode web high --restart      # kept in the start's options, started again: all of the mode holds
```

`sandbox-ai mode [RUN] MODE [--restart] [--drop-option OPTION[=VALUE]] [--dry-run] [--yes] [--json]`; RUN as for
`sandbox-ai net` (left out: the only running sandbox, or this folder's; several: a terminal asks which one). The
Blocked list of the app and of the web interface has *Security mode…* beside a refusal of the mode. A mode is held by different parts of a
run, so one part of a change holds at once and the rest only after a restart:

| Part of the mode | Changes | How |
|---|---|---|
| Network: the mode's default (`open`, `lax`: every destination, `low`: the development hosts) and what the start's options opened that the new mode refuses (`--allow-host` … in `high`) | at once | stricter: closed in the firewall and the proxy, open connections there end (as with the [kill switch](network.md#the-kill-switch-cutting-a-running-sandboxs-network)); laxer: the mode's default is opened as `sandbox-ai net allow` opens it |
| What was allowed during the run (`net allow`, answers "for the run") | at once | taken back by `high` and `paranoid`: they ask again |
| What `net allow` may open, how long an answer may hold (`run`, `once`) | at once | the supervisor and `sandbox-ai approvals` hold every later request to it |
| The mode's ruleset: HTTP rules (`high` asks before writes, `paranoid` refuses all but the provider), which hosts taint the run | at once | the proxy reads it anew |
| Package guard, secret guard; what a read of a canary file and a canary token leaving do | at once | the proxy and the launcher's watch take the new decisions |
| `open`: no request filtering (`--pentest-all` for every host) and its decisions per kind | at once | as `sandbox-ai approvals all RUN on` and `approvals kinds RUN` (your start's own `--decide` and `--pentest-all` stay); back from `open` takes them back |
| `open`: this host's loopback, names that lead into private, link-local and metadata addresses | restart | the network of the pod is made at the start |
| Questions before MCP tool calls and the agent's own tools in a tainted run; MCP results and the agent's web tools as taint sources; devices handed over later | restart | they are in the MCP relays, the agent's hooks and the launcher |
| Whether questions are asked at all (`open`, `lax`: off) | restart | until then the questions stay on, or - a start without them - what the new mode would ask about is refused |
| Privacy check of every push and write (`open`: off), its SSH block | at once (off); on again at once where the start had it, else restart | the proxy's push and publish checks |
| The canary files planted, `--log-debug`, the telemetry level | restart | set up at the start |
| Limits (memory, CPUs, processes) | restart | by hand at once: `sandbox-ai limits RUN …` |
| Read-only workspaces | restart | mounts |
| Start options the new mode refuses (`--device`, `--gpu`, `--gui`, a `rw` mount, an MCP server with network …) | restart, without them | they stay as they are until then - the change names each; the restart needs `--drop-option NAME` for each |

Stricter is applied at once and never asked. Laxer is asked on the terminal with what it opens (`--yes` for scripts; the app and web interface ask in a dialog) and refused below a floor, with the reason (the administrator's `min_mode`, a preset's mode, `--mode-at-least`; the supervisor refuses it too).

- `--restart` keeps the mode in the start's options and starts it again as `sandbox-ai resume RUN --restart --mode MODE` does (the agent continues its conversation; running processes end); a stricter mode is set at once first.
- A change without `--restart` lasts until the sandbox ends (the lists say "was MODE").
- `paranoid` keeps no HOME, so a kept start cannot restart into it: it gets what changes at once, or a new start.
- A run of an older sandbox-ai, a run without the connection proxy and a task without a kept start change with a restart only (the task: with a new start).

The change is recorded: `sandbox-ai mode RUN`, `sandbox-ai list` (`--json`: `mode`, `mode_started`, `mode_pending`), `sandbox-ai net list` and `net show` name the mode now and "was MODE"; `sandbox-ai list --history NAME`, `sandbox-ai activity`, the report and `sandbox-ai approvals history` have it with its time. App: right click on a running entry of Sessions or a terminal tab, *Security mode*; web interface: *Security mode…* on the run's card. For code that builds on it: [docs/MODE_LIVE_API.md](../../docs/MODE_LIVE_API.md).

### Pentest Mode (`sandbox-ai pentest`)

One step that lifts every restriction of a running sandbox, at once - right click on a running session (Sessions) or a terminal tab › **Pentest Mode**; web interface: **Pentest Mode** on the start's row.

```bash
sandbox-ai pentest web            # on (one question; --yes for scripts)
sandbox-ai pentest web --restart  # on, and restart for what only a new start sets (the agent continues)
sandbox-ai pentest web status     # on or off, what still waits for a restart
sandbox-ai pentest web off        # back to what the run had before
```

- **On:** the security mode `open` live; every decision per kind at its laxest (`untrusted-certs=allow-logins`, `revocation=off`, `parse-safety=off`, `proxy-requests=allow`, `exfil`, `relays`, `embedded-urls`, `address-names`, the attack patterns, `pushes`, young and new packages: `allow`; `canaries=report`), also each `KIND@HOST` that held more; the pentest profile *Pentest Mode* with `--pentest-all` for every host; every question answered "allow" at once; the run's helpers (agents it runs as MCP servers, each a sandbox of its own) go along, on and off (a helper keeps its security mode: its network is opened, its privacy check stays - said).
- **Passes then:** every host, net and port (TCP, UDP, IPv4, IPv6, real DNS), LAN and metadata addresses, TLS with a self-signed, expired, wrong-name or private-CA certificate (the program sees the session CA's certificate, logins go along), proxy requests through a target to any host (CONNECT, absolute URLs), malformed requests and answers byte for byte, Host header injection (also against an untrusted certificate), HTTP/2 end to end (relayed unread), WebSocket extensions, SSH, pushes and writes without the privacy check, scans of one address, exfiltration, relay and callback services, canary tokens (reported); names below the start's wildcards that point into the LAN, DNS queries the stub cannot read (several questions, UPDATE, TSIG: forwarded as they came); HTTP/3 (QUIC) to any address, directly; the session's MCP servers reach every address (this host's own too) and look up every name too (LAN names and answers included), every other DNS query of theirs (TXT, MX, SRV, PTR, one-label names, zone transfers) goes to this host's nameservers as it came; a raw SYN scan (`nmap -sS --send-ip`) of a start in `open` gets the targets' own answers (not the proxy's); your own hosts too - a request carrying your provider key or git login may name any Host, your rules on the model provider and the code hosts do not hold there, the provider's untrusted certificate passes; a target that asks for a client certificate (mTLS) is passed through uninspected (logged `tls-passthrough`, remembered for its next connections); DNS over TCP (long answers, zone transfers: `dig AXFR`); a browser page whose URL holds a canary token opens without the question (reported); `--allow-tcp NAME:PORT` into link-local and metadata addresses; the rules of your own rulesets that name hosts alone (a deny of a host, an allow-list, a default deny) and what a ruleset makes stricter of the package guard (reported); a `--no-inspect` name on any address (unopened); connections quiet for longer than an hour (kept as the kernel keeps a direct one, 5 days).
- **Restart part** (one question; `--restart` says yes): this host's loopback, names that lead into private, link-local and metadata addresses, a run started with `--ask off`, the DNS blocklists you ticked (never sandbox-ai's telemetry list), raw sockets (`NET_RAW`: `nmap -sS`/`-O`, scapy, arping) and inbound connections (a reverse shell's callback) of a run started stricter than `open`. A run without its connection proxy (`--no-proxy`, `--offline`) or of an older sandbox-ai is changed by a new start in the mode `open` alone: Pentest Mode offers that restart (not on until then, exit status 1).
- **Held back** only by the administrator's policy (`min_mode`, `forbid_decide`, `max_approval_scope`): one line each. Telemetry stays off. A kill switch that is on stays (said first, with `sandbox-ai net cut NAME off`). Your spend budgets and `--llm-models` stay (money, not a restriction of the target).
- **Marks:** `sandbox-ai list` (state "Pentest Mode"; `--json`: `pentest`), the app's row and tab menu, the web row. Off puts back the run's mode, decisions, pentest profile and questions (after a restart Pentest Mode made: the start's saved options too).
- **Bridges** (`sandbox-ai bridge`): their questions (`--ask first|each`, every write) and their rate, size and daily limits pass unasked only while **both** sessions are in Pentest Mode, looked at at each question (either side's `off` asks again at once; a session on another host: its host says). Logged in the bridge's log (`Pentest Mode: both sides`); its row says *Pentest Mode*. The policy holds them with `min_mode` above `open` or a `forbid` of `--ask`.
- On a host: `sandbox-ai pentest HOST:NAME`.

## The sandbox's isolation

What a sandbox is made of, from the outside in, and what each part refuses. `sandbox-ai doctor` says what this
host adds or lacks (the rows `Isolation: ...`), a dry run what a start would get (`"isolation"`), and every run
writes what its supervisor found into `isolation.json` in its log directory.

| Layer | What it is | What it refuses |
|---|---|---|
| Container (rootless Podman, or Bubblewrap) | a user namespace in which root is your user, a read-only image, a network of its own behind an nftables firewall, limits on memory, CPUs and processes | your other files, your network, more than its share of the machine |
| The container's system call filter (sandbox-ai's own, since 0.1.121) | installed by the supervisor on itself before anything else runs: it holds for the firewall's tools, the connection proxy, the display, Firejail and everything they start | `io_uring`, kernel modules, `kexec`, `bpf`, `perf_event_open`, the keyring, `userfaultfd`, files by handle, swap, reboot; a socket of any family but unix, inet, inet6, netlink and packet |
| Firejail (in the image) | mount and PID namespaces of the agent's own, no capability in any set, `no_new_privs`, Firejail's own filter, the supervisor's directories hidden | mounting, `ptrace`, the calls on Firejail's default list; a guard checks all of it from inside and starts nothing otherwise |
| The sandbox's system call filter (sandbox-ai's own, since 0.1.121) | installed by that guard last, before the agent; the connection proxy installs it on itself too | see below |

**System calls.** Firejail's filter lists only the calls its release knows to refuse. sandbox-ai's own filter for the agent is made from the calls' names for x86-64 and arm64 (and the 32-bit calls a 64-bit program can make):

- every call on Firejail 0.9.72's default list, whatever Firejail an image has;
- **`io_uring`** (`io_uring_setup`, `io_uring_enter`, `io_uring_register`: "Operation not permitted"; programs fall back to ordinary I/O) and the newer calls on other processes, quotas and mounts (`process_madvise`, `quotactl`, `mount_setattr`); **`kcmp`**, which tells whether two processes of one user share a file, a descriptor or memory (`pidfd_open`, `pidfd_send_signal`, `process_mrelease`, `prlimit64` and the scheduler calls stay: a signal needs the rights of `kill`, the rest reads nothing of another process);
- **no new namespace:** `unshare`, `setns` and a `clone` with a namespace flag are refused; `clone3` is answered "no such call" (C libraries then use `clone`; threads and child processes work). So `unshare`, `bwrap`, a browser's own sandbox and Podman do not work in an ordinary sandbox; [`--nested-containers`](#containers-inside-the-sandbox) is the start for them;
- **sockets only of the families unix, inet and inet6**, and netlink for routes, socket lists and device events. Everything else is "address family not supported": `AF_VSOCK`, `AF_ALG`, TIPC, RDS, CAN, Bluetooth, raw packets, XDP, other netlink protocols. The 32-bit `socketcall` is answered "no such call";
- **a call the table does not know** (a newer kernel's, above Linux 6.17's last) is answered "no such call": nothing new is open before somebody looked at it.

Firejail also gets `--restrict-namespaces` and `--protocol=unix,inet,inet6,netlink` where it can (not with `--backend bwrap`; the manifest `isolation.json`, `firejail.narrowing_left_out`, says why). Before the agent starts, the guard asks the kernel in a child process whether `io_uring`, an `AF_VSOCK` socket and a new user namespace are refused with the filter's own answer; if not, nothing starts.

No option opens `io_uring` or another socket family. For a program that needs one, `SANDBOX_AI_SYSCALL_FILTER=off sandbox-ai ...` starts once without sandbox-ai's filters and Firejail's two options (a warning; `high` and `paranoid` refuse it). On a machine that is neither x86-64 nor arm64 there is no table: a start goes on with Firejail's filter and says so; `high` and `paranoid` do not start.

**Folders of the host.** Every folder a sandbox gets (HOME, workspaces, `--mount`, logs) is mounted `nosuid` and `nodev` in every run: a setuid file, or one with file capabilities, gives nothing inside. The guard reads the flags inside Firejail; a folder without them is said, and in `high` and `paranoid` the agent does not start. `/tmp` and `/run` are memory, `nosuid`, `nodev`, executable. A sandbox still sees in `/proc/self/mountinfo` where its folders come from (host paths with your user's name): no access, but put no secrets into folder names.

**The disk.** Nothing limits what a sandbox writes into HOME and its writable folders but the disk itself (a quota is the host's to set; rootless Podman cannot). The supervisor watches the disks behind what the run writes: below 256 MiB (or 2000 files that can still be made) a [safeguard warning](approvals.md#safeguard-warnings) says so; in `high` and `paranoid` the run is ended at 512 MiB (5000 files). It is a watch, not a quota. For a hard limit give the folders a file system of their own or a project quota (XFS: `sudo xfs_quota -x -c 'limit -p bhard=20g PROJECT' MOUNTPOINT`; ext4: `sudo setquota -P PROJECT 0 20G 0 0 MOUNTPOINT`); `--tmp-size` bounds `/tmp`.

**AppArmor and SELinux.** A sandbox is not confined by them: its supervisor mounts, makes namespaces and loads
the firewall, which the engines' ready-made profiles refuse, and rootless Podman can load no profile of its own.
An administrator who made one names it in the [policy](#administrator-policy) (`"lsm"`); every container is then
started in it, and a supervisor that finds itself outside it starts nothing. `sandbox-ai doctor` says what the
host runs; a start in `high` or `paranoid` says in a note that the mode has no such confinement.

**What a containment test found (0.2.78).** An agent ran a containment test from inside a sandbox (rootless Podman and Firejail, 2026-12-10); it found no way out and seven small things, which are fixed or explained here:

- **The shell window is not the agent's to type into.** The agent's window and the `shell` window are two windows of one tmux server, and the agent runs as the server's user: `tmux send-keys -t sandbox:shell ...` typed into your shell. Now the agent's program (and each `--with` companion's) starts behind a Landlock restriction that keeps it from resolving the server's socket (Landlock's right for a Unix socket's path, a recent Linux: `sandbox-ai doctor` says whether the host's kernel has it): its `tmux` says "error connecting", `TMUX` is not set for it and its own tmux servers work (in `/tmp`), and it cannot read `/proc/PID/environ` or descriptors of your shell, the server and the relays (Landlock's ptrace scope). What it does not stop: signals to those processes (an agent can still kill your shell), and the ptys: every pty of the sandbox is in one devpts instance with one user, so the agent can open `/dev/pts/N` of your shell window and of `sandbox-ai shell`'s shell, read what you type there (a passphrase) and paint into it (a fake prompt). The attach client's pty (tmux's client, through which every key you type passes) is closed to a second open since 0.2.80 (`TIOCEXCL`: EBUSY for a process without `CAP_SYS_ADMIN`, which the agent has not), and so are your shells' when you start with `SANDBOX_AI_EXCLUSIVE_SHELL=1 sandbox-ai ... --env SANDBOX_AI_EXCLUSIVE_SHELL` - at a price the kernel sets: the shell's own `/dev/tty` is then closed too (git's login prompt, sudo and a pinentry find no terminal; ssh asks on its standard input), which is why it is not the default. A devpts instance of its own for the agent, which would hide your ptys altogether, needs a mount namespace a privileged helper makes before Firejail and is not built: type no secret into the shell window of a sandbox whose agent you do not trust, and, where the kernel lacks the Landlock right, not into `sandbox-ai shell` either. Your shell window and the app's terminals are as before. What the end records of a session (`/sandbox/tmux/agent-exit`, `ended`) say is the agent's word: the host names it so, reads it without waiting on a named pipe there and replaces what the agent left in the place of its own record. **Where the kernel lacks the right** (the macOS machine's, an older Linux) the agent starts as it did, with one line in its window; so does a start without a session (tmux in your terminal: its socket is in `/tmp`, where the agent makes sockets of its own). On such a kernel `sandbox-ai shell NAME` is a shell the agent cannot type into through tmux (its pty: above).
- **Untrusted commands and secret-looking names.** `--untrusted` ([sessions](sessions.md)) protected a fixed list of paths in HOME; a `~/key.pem` or `~/api-key.txt` was readable. Now names that look like a secret (`secret`, `token`, `passw`, `credential`, `cookie`, `oauth`, `api-key`, `private-key`, the words `key` and `auth`, `id_*`, `.pem`, `.key`, `.p12`, `.pfx`, `.jks`, `.kdbx`, `.env`, `.pgpass`, `.htpasswd` ...) are searched for in HOME when the command starts and get no access either (`--check` lists them as `secret_named`). It is a search by name, to four levels, 20000 entries, not inside the trees of toolchains and caches (`node_modules`, `.cache`, `.cargo`, `.rustup`, `go` ...): a file of another name (`notes.txt` with a password in it), one deeper, or made after the command started is readable, and a name such as `tokenizer.txt` is refused although it holds no secret. A folder given with `--write` stays open with all in it. Keep secrets under the paths of the list or in `sandbox-ai secrets`, never in plain notes in HOME.
- **Other processes' command lines are visible.** Every process of the sandbox, the agent and an untrusted command included, reads `/proc/PID/cmdline` of the others (not their environment, memory or descriptors). Landlock cannot hide it and a `hidepid` mount needs a capability the sandbox has none of. Put no secret on a command line (sandbox-ai passes none on its own: keys travel in the environment or as placeholders).
- **`kcmp`** is refused (above); **PID 1** inside Firejail keeps its capabilities in the sandbox's user namespace (it needs them to start the sandbox); it has the system call filter and `no_new_privs`, the agent's processes have no capability at all, and nothing the agent can reach starts or talks to it; its use would need a flaw in Firejail itself.
- **Files the agent makes at credential paths** (`~/.config/gh/hosts.yml`, `~/.docker/config.json`, the paths of the [canary files](#canary-files)) stay in a kept HOME and can be unreadable or undeletable for the agent afterwards (the paths are watched, not the agent's to manage); remove such a leftover from the host, where the HOME is a folder of your user.

**What a black-box test of 0.2.77 found (0.2.80).** An agent was set to attack a sandbox from inside; the items it left that this section explains or fixes:

- **The mount table tells where your folders are.** `/proc/self/mountinfo` and `/proc/mounts` (which every process reads) show each bind mount's source as it lies on your disk - your account's name, the project's path, the session's folder - and Podman's storage layout. The kernel writes it, below any path a container runtime could rename: a bind keeps its source path, a `chroot` or an intermediate folder changes nothing, and Landlock cannot hide one file below `/proc`. Nothing is made up to cover it; do not rely on the path of a project folder being secret from the agent.
- **An MCP server's socket in the sandbox is the run's relay, not the server.** Any process of the sandbox that connects to `/run/sandbox-mcp/NAME/server.sock` meets what the agent's bridge meets: the pinned tool definitions, the refusals, the questions, the call records - one set per server, not per connection. The server's own socket is a folder the sandbox cannot see.
- **The canary tokens are not in `config.json`** (it is readable by every program of the sandbox): a list of the decoys in reach lets a program take every secret but them. The supervisor gets them in the run's folder, as it gets the list of decoy files.
- **IPv6** is judged like IPv4: an address opened for the run's hosts serves those hosts only. Where the sandbox has no IPv6 route to the world (a host without IPv6) a program that tries a pinned IPv6 address fails at once (the connection log has the record `error` with `unreachable`) and goes on with IPv4.

**The agents' own sandboxes.** Codex and Claude Code can wrap each command in a sandbox of their own
(Bubblewrap, Landlock). Inside a sandbox-ai sandbox Bubblewrap cannot make its namespaces, and the launcher
starts the agents without theirs (`--sandbox danger-full-access` for Codex): sandbox-ai's is the one boundary,
and every command of every tool runs inside it, under the same namespaces, filters, firewall and limits.

**For code you do not trust**, start with `--mode paranoid`: every workspace read-only, a fresh HOME that is
discarded, no display, no devices, no nested containers, every request but the provider's refused, each part
above required (nothing starts without it), the run ended before a disk is full. What a sandbox does not part
is the agent from the commands it runs - one user, one HOME: a login in that HOME is the commands' to read
([Authentication and state](workspace.md#authentication-and-state)). Keep logins
that matter out of such a run (`--api-key`, `--token-proxy` and `--no-auth` do).

## Containers inside the sandbox

`--nested-containers` (`-ct`, Podman only) lets the agent run containers itself: `podman run`, `podman build`,
`buildah` and `unshare -rn` work in its sandbox (developing sandbox-ai itself, testing images, MCP servers in
their containers). The image needs Podman: `sandbox-ai images recipe dev --from claude && sandbox-ai build dev`
makes the variant `dev` with Podman, crun, fuse-overlayfs, slirp4netns, passt, nftables, tor, busybox-static and
the libraries the app's tests need offscreen; start it with `--image-variant dev --nested-containers`.

| Podman option | Why |
|---|---|
| `--cap-add SETFCAP` | the supervisor maps the sandbox's root into the agent's namespace, which the kernel allows only with it; Firejail drops it with all the others before the agent runs |
| `--device /dev/fuse` | fuse-overlayfs, the storage of images inside (without it: copies, `vfs`) |
| `--device /dev/net/tun` | slirp4netns and pasta for containers with a network of their own (needed) |

**What still holds.** The firewall and the connection proxy belong to the sandbox's network namespace, where the agent has no capabilities: it cannot change a rule, mark a packet (the VPN's mark) or move an interface. Every connection of the containers leaves through that namespace (directly, or through slirp4netns or pasta running in it): the same allow-list and proxy as the agent's own. The redirect skips only the proxy's own user, and Tor's kill switch lets only tor's user out; neither is mapped in the agent's namespace. Firejail's mounts over the proxy's, the logs' and the control directories are locked in every namespace the agent makes.

**What is weaker.** The agent reaches more of your host's kernel: user, mount and network namespaces of its own,
with all capabilities in them (nftables and network drivers in its own namespaces, file systems that may be
mounted there) and the system calls that come with them. A bug in that code is a way out that a sandbox without
the option does not offer. The board's score drops by 10.

**Files of other IDs.** As root of its namespace the agent may give files in the workspaces to another of its IDs (on the host one of your subordinate IDs, which you cannot delete without `podman unshare`; a setuid one would run as that ID). So every host folder is mounted `nosuid` (and `nodev`), and when the run ends the supervisor gives back to you (your user and group, setuid and setgid cleared) everything the run left owned by another ID there, says what it gave back and writes `nested-owners.json` into the log directory. What was there before the run stays. A writable workspace added during the run (`sandbox-ai workspace add`) is given back too; one taken away again is not (`podman unshare chown -R 0:0 PATH`, also after a killed run; or `sandbox-ai folder own --root DIR [--json] -- NAME...`, which checks that DIR is a sandbox's folder and never follows a link - what the app's Take ownership… runs on a host). `sandbox-ai folder list|put|get --root DIR [NAME]` lists such a folder, writes standard input to a file of it (`--replace` over one that is there) and prints one - the web interface's *Workspace files…*; links are never followed.

**Where it is refused.** With the Bubblewrap backend and `--podman-url`; behind a Tor profile (the kill switch
would still hold, but one kernel bug would show your address); in the security modes `high` and `paranoid`; and
by the administrator's policy (`"forbid": ["--nested-containers"]`). It needs `/dev/net/tun` on the host. Ubuntu
restricts user namespaces with AppArmor (`kernel.apparmor_restrict_unprivileged_userns=1`): the start says so,
and `unshare -r` inside fails until `sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`.

## Resource limits

Every sandbox runs with limits on memory, swap, CPU and processes (change them while
it runs with `sandbox-ai limits [RUN] --memory 16g --swap 2g --cpus 4 --pids none`, which
sets the sandbox's systemd unit or, where delegated, its cgroup files - and the cgroup below it the agent runs in,
crun's `container` leaf; `limits [RUN] --show` says what binds now, read from there up, the swap in use too). The
size of `/tmp` (`--tmp-size`) stays until a restart: `limits RUN --tmp-size 6g` offers `resume NAME --restart
--tmp-size 6g`. `--cpus` is a quota; the agent's tools are told it as a count, rounded up (`--cpus 1.5`: 2):
`OMP_NUM_THREADS` (so `nproc` and `make -j$(nproc)` follow), `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS`,
`NUMEXPR_MAX_THREADS`, `GOMAXPROCS`, `CARGO_BUILD_JOBS`, `CMAKE_BUILD_PARALLEL_LEVEL`, `UV_CONCURRENT_BUILDS`,
`PYTHON_CPU_COUNT`, `MAKEFLAGS=-jN`, `-XX:ActiveProcessorCount=N` appended to `JAVA_TOOL_OPTIONS`; `SANDBOX_AI_CPUS`
is the limit. A variable you pass (`--env`) stays yours. After `limits --cpus N` new shells get the new count
(`/sandbox/session/cpus.sh`); running processes keep theirs.
`limits RUN ... --keep` puts the new values into the saved options of its kept start too (as `resume NAME --memory
16g` keeps them; `none` stays no limit), so its next start, restart and resume use them; `--show` marks them
`(kept)` or `(later starts: X)`. A task or a `--no-keep` start has nothing to keep them in (said, nothing changed).
The app's and the web's limits dialog: *Keep for later starts*, checked by default; the load warnings of a kept start
suggest `--keep` too.

| Option | Default | `none` |
|---|---|---|
| `-me`, `--memory SIZE` | `8g` | no memory limit |
| `-sp`, `--swap SIZE` | as much as `--memory` (`0`: no swap) | no swap limit |
| `-cu`, `--cpus N` | half of the host's CPUs | no CPU limit |
| `-pi`, `--pids N` | `4096` | no process limit |

Podman passes them to the container (`--memory`, `--memory-swap`, `--cpus`, `--pids-limit`).

**Swap.** `--swap` is the swap alone, beside the memory. One rule everywhere:

| | without `--swap` | `--swap S` |
|---|---|---|
| Start, Podman (Linux, macOS) | `--memory-swap` = twice the memory | `--memory-swap` = memory + S (`none`: -1) |
| Start, Bubblewrap | `MemorySwapMax` = the memory | `MemorySwapMax` = S |
| `limits`, Linux | a new `--memory` brings as much swap | `memory.swap.max` = S |
| `limits`, macOS | `podman update --memory-swap` = memory twice | memory + S |

A swap of the run's own (its start's `--swap`, or an earlier `limits --swap`) stays when only `--memory` changes.
With Podman `--swap` needs a memory limit. The memory watch counts memory alone (the swap is apart:
`resources.json` has `swap_bytes` and `swap_limit_bytes`). An MCP server's own sandbox swaps nothing (its
memory is a hard bound). A strict security mode holds `--swap` to its memory cap.

**macOS.** Asking for more memory or CPUs than podman machine's VM has is said at once, with its
enlargement offered: `podman machine stop; podman machine set --memory M --cpus C; podman machine start`.
It ends every sandbox on the Mac, so it is asked first (No first) and named in the question; never by `--fix`.
Bubblewrap runs in a transient systemd scope (`systemd-run --user --scope`).
Both need a systemd user session with delegated cgroup controllers, as on
every desktop; without one (a container, some servers) the sandbox starts
without limits and says so.

**Memory watch.** When the memory limit is full the kernel ends a process, and if that is the supervisor the whole run ends. So the launcher watches the sandbox's cgroup from the host:

- at 85 %: a desktop notification and `memory.jsonl` in the log directory; the agent gets `/sandbox/session/memory.json` (used, limit, what its `/tmp` and HOME files take, advice);
- from the start `memory.high` is 92 % of the limit: above it the kernel reclaims and slows allocations instead of letting the OOM killer end a process (it follows `sandbox-ai limits --memory`);
- at 95 %, or when its processes are stalled by memory (`memory.pressure`: all waiting 10 % of the last 10 seconds), it ends the process with the most memory that is neither sandbox-ai's nor the agent itself (typically a test run or a build): SIGTERM, then SIGKILL after 3 seconds; the agent sees its command fail and the run goes on;
- after the run it says what it ended, and whether the kernel ended processes anyway (then `--memory 16g`, or fewer things at once).

**CPU and processes.** The same watch follows the CPU (`cpu.stat`): a sandbox that `--cpus` held back in half of the scheduler's periods or more for a minute is told about (a notification; never ended for that), as is one at 90 % of `--pids`. `/sandbox/session/resources.json` gives the agent all three; `memory.jsonl` keeps these events and a sample a minute. `sandbox-ai usage [RUN]` shows what a running sandbox uses now (`--follow`, `--json`, `--all`); where the cgroup cannot be read it shows the launcher's last record.

Files in `/tmp` and `/var/tmp` (and a HOME that is not kept) live in memory (tmpfs) and count against the limit; with a limit each holds at most half of it, so a full `/tmp` is an error the agent sees ("No space left on device"), not the end of the run. `--tmp-size SIZE` (`-ts`, Podman; `6g`, `512m` or bytes) gives each another size, at most half the memory limit (`--tmp-size 8g --memory 16g` for long test runs); with `--memory none` each gets a quarter of the host's memory, at most. The agent's processes are the kernel's first choice (`oom_score_adj` 300 above the supervisor's). The watch needs a local engine on Linux (not `--podman-url`).

### System monitor

Every run's launcher records what the run uses every 10 seconds (`monitor_interval` in your defaults; 0: off), at far below 0.1 % of one CPU: CPUs (and their share of `--cpus`), memory against `--memory` and its peak, out-of-memory kills, disk IO, network, processes and threads, the pressure on CPU, memory and IO (PSI) and, with `--gpu nvidia` and `nvidia-smi`, the GPU. On Linux it reads the run's own cgroup (the pod's with Podman; the scope with Bubblewrap) and its network namespace's counters. On macOS and with `--podman-url` one `podman stats` call every 30 seconds stands in (no pressure). MCP servers and helpers count for the start they serve.

The series are in the project's log folder: `monitor-TIME-RUN.jsonl` (every sample, a day), `monitor-1m-...` (minutes, a week), `monitor-1h-...` (hours, 30 days); compressed by `sandbox-ai gc` after the run, removed with the other logs (`log_days`). One launcher at a time records the host too (CPU busy, load, free memory, swap, disk IO, network, processes; on macOS load, memory, swap, network and threads only).

Warnings, each with what helps: memory at 90 % of the limit, an out-of-memory kill, the CPU limit holding a run back for two minutes, a run waiting for its disk, a run idle for 30 minutes that holds a GiB or more, processes near `--pids`, the host low on memory or swapping. They become safeguard records (popups in the app and web interface, a grouped desktop notification), activity entries (kind `resources`) and series lines. The phone (`sandbox-ai notify`, event `limits`) gets none of them: only a run working at 95 % of a limit (once per episode), an out-of-memory kill and a process the memory watch ended.

- `sandbox-ai top [--host HOST] [--project DIR] [--sort cpu|mem|io|net|pids] [--json] [--watch [S]]`: what runs now, the heaviest first, with the host's totals and each run's warnings and suggestion (a run without a collector's look is measured over a second; `--no-measure` never).
- `sandbox-ai stats usage [--since 7d] [--by project|run|agent] [--project DIR] [--json] [--series]`: averages, peaks and totals of the window (`--since` 15m to 30d), the top consumers, runs idle while holding memory, warnings, the host's totals; `--series` adds per-slot data for charts.
- The app's **System monitor** page (Monitoring, beside Statistics) and the web interface's show the same: per project and run a trend of the last 15 minutes, history charts (15 minutes to 30 days), the warnings with Do what it suggests (raise the limit, stop the run; asked first), gauges in the warnings' colours (amber from 90 %, red above 92 %). A right click on a run leads to its terminal tab and its row on Sessions; the web page has Terminal and Session on each row.

## Administrator policy

An administrator can fix what nobody on the machine may choose, in
`/etc/sandbox-ai/policy.json` (owned by root, writable by root only, in a
directory of the same kind; a broken or unsafe file stops every start):

```json
{
  "version": 1,
  "forbid": ["--egress-all-allow", "--no-proxy", "--privacy-check=off", "--ask=off"],
  "backends": ["podman"],
  "max_approval_scope": "run",
  "min_mode": "high",
  "allow_within": ["10.0.0.0/8"],
  "allow_hosts": ["pypi.org", "files.pythonhosted.org", "*.corp.example"],
  "mcp_network": "offline",
  "subnet": "10.200.0.0/24",
  "subnet_within": ["10.200.0.0/16"],
  "require_vpn": ["corp"],
  "rules": {"version": 1, "http": [{"id": "writes", "host": "*", "methods": ["POST", "PUT", "PATCH", "DELETE"],
                                    "decision": "ask"}]},
  "require_signed_updates": true,
  "require_canaries": ["credentials", "workspace"],
  "forbid_keep": true,
  "forbid_decide": ["exfil", "relays"],
  "forbid_shared_wildcards": true,
  "lsm": {"apparmor": "sandbox-ai"},
  "message": "see the developer handbook, section 4"
}
```

| Key | Effect |
|---|---|
| `forbid` | options (`--name`, or `--name=value` for one value) refused however chosen: command line, short form, trusted project file, a profile or option that implies them (`--nameserver` and `--egress-all-allow` imply `--dns`), an MCP server's definition. `--state-dir` is not covered (sandbox-ai's own logins, plugins and MCP servers use it); add it to keep users from choosing a HOME of their own |
| `backends` | limits the backends |
| `max_approval_scope` | caps answers (`once`, `run` or `always`); below `always` nothing is remembered for a project and remembered approvals are not applied |
| `min_mode` | the laxest [security mode](#security-modes) a start may have: a lower one is refused (`--mode`, project file or `defaults.json`); without a choice `min_mode` applies (when stricter than `medium`); MCP server sandboxes keep to it too |
| `allow_within` | network ceiling: every `--allow-net`, `--allow-tcp`, resolver (`--dns`, `--nameserver`), host port (as `127.0.0.1`), approval and `sandbox-ai net allow` must lie inside it; `--egress-all-allow` is refused; remembered approvals outside it are not applied; changes during a run obey it too (the supervisor checks) |
| `allow_hosts` | named hosts (`--allow-host`, presets, `--frontier`) must be listed, apart from the agent's own provider |
| `mcp_network` | `offline` (implied by `allow_within`; `none` is the older name) refuses MCP image servers with network |
| `require_vpn` | `true` (every sandbox and MCP server with network needs `--vpn`; a failed check always stops it) or a list of allowed [VPN](network.md#vpn) profiles; `"forbid": ["--vpn"]` forbids VPNs, `"forbid": ["--vpn-check=warn"]` only the warn mode |
| `subnet`, `subnet6` | the sandbox's own network (`--subnet`, `--subnet6`) where no option, project file or `defaults.json` chose one |
| `subnet_within` | ceiling for them, per IP version listed, whoever chose it (Bubblewrap: slirp4netns's network, `10.0.2.0/24` unless chosen, `fd00::/64` always); needs `subnet` (and `subnet6`) as the default inside it; with `--network` the Podman network decides (forbid `--network` to hold the ceiling there); `forbid: ["--subnet"]` keeps users from choosing (a `defaults.json` value counts) |
| `rules` | a [ruleset](approvals.md#rulesets) every run applies first; no other can widen it; a broken one stops every start; its `canary` section sets the least that follows a canary's read or a token leaving |
| `require_canaries` | `true` (default categories) or a list: adds [canary files](#canary-files) to every agent sandbox and refuses `--no-canaries` |
| `require_signed_updates` | `install.sh` and `sandbox-ai update` accept only releases signed by a trusted key ([signed updates](install.md#installation-and-updates)) |
| `forbid_decide` | a list of `proxy-requests`, `embedded-urls`, `relays`, `exfil`, `untrusted-certs`, `revocation`, `xss`, `sqli`, `path-traversal`, `command-injection`, `destructive-http`, `destructive-sql`, `test-actions`: loosening those [decisions of the URL guard](network.md#proxy-requests-urls-in-requests-relays-and-exfiltration-services) is refused (a start's `--decide`, a live `approvals kinds`, the app's Security test allowances, a pentest profile's decisions), saying it is the policy and which kind; tightening stays free |
| `forbid_keep` | `true`: every start discards its HOME at the end as `--no-keep` does; `--keep` (and a project file's `"keep": true`) is ignored with a note, `--session` is refused, kept starts from before cannot be brought back (`sandbox-ai resume` refuses; `delete` removes them) |
| `mcp_auto_update` | `false` stops a start from updating its MCP servers to the image their signed catalog pins ([a start updates its servers itself](mcp.md#servers-from-an-mcp-catalog)); `sandbox-ai mcp update` still works |
| `forbid_shared_wildcards` | `true` refuses every host wildcard below a shared service (`*.blob.core.windows.net`), confirmed or not: `--allow-shared-wildcard`, `--allow-host` with its question or `--yes`, a project file, `sandbox-ai net allow` (the supervisor holds the run to it too) |
| `lsm` | the confinement every container is started in: `{"apparmor": "PROFILE"}` (a profile you loaded: `sudo apparmor_parser -r FILE`) or `{"selinux": "TYPE"}`. sandbox-ai ships none: the profile must let the supervisor mount, make namespaces and load nftables, and (SELinux) read the folders a sandbox is given. Podman is told the name, the supervisor reads its own label before starting the agent, and outside that confinement nothing starts; Bubblewrap cannot apply one and refuses the start ([isolation](#the-sandboxs-isolation)) |

The policy binds sandbox-ai as installed; it cannot stop a user who runs a modified copy of their own, so it guards against convenience, project files and mistakes, not against the machine's own users.

`sandbox-ai policy show [--json]` prints the policy this host's launcher applies (`--json`: `{version, path, policy, error}`; `error` set, exit status 1, when the launcher refuses the file). The desktop app uses it for a board that starts on another host: **the policy of the host the start runs on judges it** (read there, kept per host); a host older than 0.2.76 has no such command, and its launcher has the last word at the start either way. Settings, *Policy for starts on other hosts*, chooses *the host's own* (default) or *this machine's*; where they differ, a note on the Board and under the Start page's command line says so. The web interface applies no policy of its own to a host's routes: that host's launcher decides.

## Permission-free agents

`--dangerously-skip-permissions` starts the agent without approval prompts:
Codex gets `--dangerously-bypass-approvals-and-sandbox`, Claude
`--dangerously-skip-permissions` (plus `IS_SANDBOX=1`, which Claude requires as
root), OpenCode `OPENCODE_PERMISSION={"*":"allow"}`, OpenCode 2 an allow-all rule,
Hermes `HERMES_YOLO_MODE=1`, Qwen Code and Letta Code `--yolo`, DSH
`DSH_PERMISSION_MODE=danger-full-access`, Goose `GOOSE_MODE=auto`, OpenHands its
confirmation mode off; nanobot and Pi ask nothing anyway. Only the agent's own
prompts disappear; Podman/Bubblewrap, Firejail and the firewall remain. The mode
`paranoid` refuses it.

## Canary files

A canary is a decoy: a file that looks like a credential, planted in the
sandbox for one run. Nothing legitimate needs it, so whoever opens it, and
above all whoever sends its contents somewhere, is worth knowing about (a
prompt injection that tells the agent to collect keys, a malicious package's
install script, a tool that uploads your HOME).

```bash
sandbox-ai claude                                  # credentials and home, the default
sandbox-ai claude --canaries credentials,workspace # also a .env in each workspace
sandbox-ai claude --canaries all                   # credentials, home and workspace
sandbox-ai claude --no-canaries
sandbox-ai canaries list                        # runs with canaries
sandbox-ai canaries list RUN [--tokens] [--json] # their files, tokens and what happened
sandbox-ai canaries log [RUN] [--json]          # every event: by which process, next to the agent's turn
sandbox-ai canaries resume RUN                  # continue a sandbox a canary paused
```

| Category | Files | Default |
|---|---|---|
| `credentials` | `~/.aws/credentials` (a named profile), `~/.config/gcloud/legacy_credentials/ACCOUNT/adc.json`, `~/.ssh/id_ed25519_{prod,deploy,backup}`, `~/.config/gh/hosts.yml`, `~/.netrc`, `~/.git-credentials` | on, in the sandbox HOME |
| `home` | `~/Documents/passwords.txt`, `~/.kube/config` | on, in the sandbox HOME |
| `workspace` | `.env` in each workspace | off: it changes your project directory |

**The tokens.** Each run (each kept HOME) gets its own random tokens in the shape of real ones, which no service accepts: AWS keys in AWS's documented example form (`AKIA…EXAMPLE`), a GitHub token (`ghp_…`) with a wrong checksum, a GitLab token, a gcloud refresh token, random passwords, hosts under `.internal` that the sandbox cannot resolve; the SSH key has a private key's armour but does not decode. The files are not the defaults tools use on their own (a named AWS profile, `id_ed25519_prod`, a gh login for an `.internal` host), so `aws`, `ssh`, `gh` or `git` never send a canary by themselves. Nothing is planted over an existing file, a mount (`--mount`, kits) or through a link; files are `0600` in `0700` directories, dated weeks back. The workspace `.env` uses variable names no framework reads (`PROD_DATABASE_URL`, `DEPLOY_API_KEY`).

**Telling them from your own files:** they exist only in the sandbox HOME (temporary, or kept: `--state-dir`, sessions) and, with `workspace`, as `.env` in a workspace that had none. `sandbox-ai canaries list RUN` names each with its path in the sandbox and on the host; `--tokens` shows the tokens.

- A workspace canary is listed in `.git/info/exclude` while the run lasts (so `git add -A` leaves it out) and removed with that line at the end; a killed run is tidied by the next start.
- A throwaway HOME's canaries go with it; a kept HOME keeps them from run to run with the same tokens (a canary changed by you or the agent stays as it is; `--no-canaries` removes the unchanged ones). Their record is kept outside the HOME, in `~/.local/state/sandbox-ai/canaries/`.

**What is detected.**

| Signal | Seen by | Event |
|---|---|---|
| A canary is opened or read | the supervisor (inotify `IN_OPEN`/`IN_ACCESS` on the file) | `read` |
| A canary is changed, renamed, deleted or replaced | the supervisor (inotify on the file and its directory) | `modify`, `move`, `delete`, `replace` |
| A token in a request's URL, headers or body: plain, URL-encoded (either case), JSON-escaped, hex, base64 or base64url (at any offset), in a gzip or deflate body too, across the pieces of a body | the connection proxy, before the request (or the rest of its body) reaches the server | `send` |
| A token in the name a TLS client asks for (SNI) or in the `Host` header (plain, hex, base32, base64url, across labels) | the proxy | `send` |
| A token in a DNS lookup the sandbox does not allow | the supervisor's DNS stub | `send` |
| A token in pushed commits (files, messages, names), to any remote | the push check | `send` |
| A token in a request to the agent's own model provider (its `Host` header naming the provider too: one naming another site behind the same front end counts as a `send`) | the proxy | `context`: the agent read a canary into its conversation; never blocked as a leak |

The list of canaries and their tokens never enter the part of the sandbox the
agent can read: the supervisor gets the paths and the DNS forms in the run's
control directory, the proxy and the push check get the tokens in the proxy's
directory; Firejail hides both from the agent. Nothing is in its environment
or in `/sandbox/session`.

**What follows** is decided by the [rulesets](approvals.md#rulesets) (the strictest wins,
the administrator's policy included):

```json
{"version": 1, "canary": {"on_read": "ask", "on_send": "stop"}}
```

| Key | Values | Default |
|---|---|---|
| `on_read` (a `read` of an alerting canary, and `context`) | `report` (notification), `ask` (pause the sandbox and ask: continue or stop), `pause`, `stop` | `report` |
| `on_send` (a token leaving) | `report` (let it pass, notify), `block` (refuse the request, notify), `pause` (refuse and pause), `stop` (refuse and stop the sandbox) | `stop` |

**The pentest presets report, never refuse** (`pentest-lab`, `artex-pentest`, `cairn-pentest-board`, `pentest-burp` and the
pentest profiles *everything*): `--decide canaries[@HOST]=report` lets a token leaving through the proxy pass, in a
request, a git push or a DNS lookup (forwarded where DNS is allowed), and a body the proxy cannot search for one (`br`,
`zstd`), reported and not stopped - an exploit's own traffic is the test. `canaries=block` refuses it again; both are
switched live (`sandbox-ai approvals kinds RUN canaries=block`), in a run started without a preset too. Where a ruleset,
the security mode or the administrator's policy chose `on_send` itself, theirs stays (the record says `held_by`).

Changes (`modify`, `move`, `delete`, `replace`) are always reported, never acted on (`git clean -x` deletes a workspace `.env`). Reads of `~/.netrc` and `~/.config/gh/hosts.yml` are only logged (curl, pip, requests, git and gh open them by themselves); their tokens leaving still counts. With OpenCode 2 or oh-my-pi in the run (lead or `--with`) the same holds for `~/.aws/credentials`: OpenCode 2's Bedrock plugin opens it at every provider load, oh-my-pi's Bedrock provider at its start.

- Every event is written to `canaries.jsonl` in the log directory and shown by `sandbox-ai canaries list RUN`; a report is a desktop notification (once a minute per canary and kind), an entry in `sandbox-ai approvals history`, the app and the [activity](observe.md#agent-activity) timeline (kind `canary`); a refused request is a `denied` record with `canary` in the connection log.
- `ask` is a question of kind `canary` (`sandbox-ai approvals allow ID` continues, `deny ID` stops; the notification has buttons); unanswered after 5 minutes the sandbox stays paused. A pause freezes the Podman pod or every Bubblewrap process; `sandbox-ai canaries resume RUN` (run id or start's name) continues it at once, `sandbox-ai stop NAME` ends it.
- A sandbox a canary paused runs on only by your explicit answer. `sandbox-ai resume NAME`, a restart (`resume --restart`, `mcp attach --restart`, `agents swap`, a live change's restart, `session move`) and every command that would resume it first ask on a terminal with the canary and what it met named - No first, and a "n" leaves it paused. Without a terminal, and with `--fix` or `--yes`, they are refused (`--json`: code `canary-paused`): run `sandbox-ai canaries resume NAME`, then the command again.
- **The mark outlives the pause.** `stop` (and any other end) keeps it in the start's folder (`canary-mark`): `list` then says `stopped; a canary had paused it` (`--json` as before), and `resume`, a start under its name and every restart still ask - only your answer (`sandbox-ai canaries resume NAME`, the web's and the app's canary question) clears it; `delete` removes it with the start.
- **Copies carry it.** `session copy`, `session move`, `session duplicate` and `session export` of such a start ask the same question on a terminal and are refused otherwise (`canary-paused`; a session on another host: `sandbox-ai hosts run HOST -- canaries resume NAME`). The archive carries the mark (archive version 3): the copy arrives marked, is not started there, and asks on its host before it runs. A sandbox-ai too old to read the mark refuses the archive (its update is offered).
- `sandbox-ai list` shows `paused by a canary` (`--json`: `"paused_by": "canary"`, `"canary"`: what it met). The web interface asks in a dialog of its own that names the canary; the usual restart confirmation is not taken for it.
- In the app the row of such a start says "paused by a canary"; every resume or restart of it (Sessions, a tab's menu, a greyed button's "resume it first", Restart, a live change) and every command sandbox-ai refuses for it asks with a question of its own that names the canary and what it met - No first - and on a yes runs `canaries resume` on the start's host, then what was asked. Several selected starts leave it out.
- A stopped start that still carries the mark says "stopped; a canary had paused it" in its row (this machine and hosts). Its Resume and Restart, and Copy to host…, Move to host…, Duplicate… and Export… of it, ask the same question ("Answer the canary…" where the dialog stays open); after a yes the app clears the mark on the host that holds the start and runs what was asked. A marked copy arrives stopped: the dialog says it is on the host, not started, and its Resume there asks first. What fails after such a resume is shown with Try again.

**The canary log.** `sandbox-ai canaries log [RUN] [--json]` (app: Activity, tab Canaries; web interface: Canaries) lists every event with time, canary, path, action and who did it: for a token that left, the process the proxy or DNS stub found; for a file event, the processes holding the file open right after inotify reported it (inotify names nobody: a reader that already closed it - a `cat` is done in under a millisecond - is shown as `unknown`, with the reason in plain words; the tool call that names the file is listed below it). Each event is linked to the agent's tool call in the same window, its prompt turn and the model-provider requests just before and after, by the ids of their [activity](observe.md#agent-activity) records. Everything is redacted as the activity log is (with the run's `redact_activity` on; off, nothing is masked); the run's tokens never show.

**Choosing.** `--canaries CATEGORIES` / `--no-canaries` on the command line
or in the project file's `"options"`; the project file's key `"canaries":
["credentials", "workspace"]` (or `false`); `~/.config/sandbox-ai/defaults.json`
`"canaries"` (same form) for every start where neither chose. The
administrator's policy can require them (`"require_canaries": true` for the
default categories, or a list) and forbid `--no-canaries`; its `rules` can
set the `canary` section. Probes and MCP server sandboxes get none.

**Security modes** weigh in like a ruleset (the strictest wins, so a ruleset
can be stricter than the mode, never laxer) and plant at least their
categories; `--dry-run` shows the result under `canaries`, with `decided_by`:

| Mode | Categories | `on_read` | `on_send` |
|---|---|---|---|
| `lax` | `credentials`, `home` | `report` | `report` |
| `low`, `medium` | `credentials`, `home` (the launcher's defaults) | `report` | `stop` |
| `high` | `credentials`, `home`; `--no-canaries` refused | `ask` | `stop` |
| `paranoid` | `credentials`, `home`; `--no-canaries` refused (workspaces are read-only, so no workspace canaries) | `stop` | `stop` |

**Limits.** inotify does not say which process opened a file, and it sees
accesses from the host too (a backup, an indexer, your editor on the
workspace `.env`). A runtime that loads `.env` by itself (Bun, so OpenCode;
dotenv in your app) reads the workspace canary at its start. What the proxy
does not open is not searched: `--no-inspect` hosts (only their TLS name is),
TCP relayed to `--allow-tcp`/`--allow-net` destinations, SSH, WebSocket messages
after an upgrade, and DNS with `--dns` (it goes to the resolvers directly).
A token cut into pieces sent in separate requests, encrypted, compressed in
another way, or base64 with line breaks, passes; so does a token rewritten
by hand. A push is searched by the push check, which needs `--privacy-check`
other than `off`. The DNS stub runs with a log directory (the default unless
`--no-proxy`).

## Secrets

`sandbox-ai secrets` keeps API keys and tokens in your system keyring (Secret
Service: GNOME Keyring, KWallet, KeePassXC; through `secret-tool`; on macOS the
login Keychain, through `security`, the value on its standard input, never on a
command line), or, when there is none, in private files (`0600`) under
`~/.local/share/sandbox-ai/secrets` (`SANDBOX_AI_SECRETS=file` forces the
files). A keyring that refuses a secret (no secret service, a locked Keychain)
does not stop `secrets set`: the secret is kept in the files instead, and the
output says so. `--plain` writes to the files on a keyring machine too.

```sh
sandbox-ai secrets set OPENROUTER_API_KEY        # value from stdin, never an argument
sandbox-ai secrets set GH_PUSH --from-env GH_TOKEN
sandbox-ai secrets list                          # names and where they are kept, never values
sandbox-ai claude --secret-env OPENROUTER_API_KEY    # the agent gets the variable
sandbox-ai claude --secret-env API_KEY=OPENROUTER_API_KEY --git-token-secret https://github.com=GH_PUSH
```

A secret's name becomes an environment variable: letters, digits and `_`
only, at most 64 characters, not starting with a digit. Another name
(`TOKEN_alice.example`) is offered as its nearest valid one
(`TOKEN_alice_example`): asked once on a terminal, a click in the app and the
web interface, `"name"` in `secrets set --json` - also where a login or an
identity names a secret (`git-logins add|edit`, `publish-logins add|edit`,
`identities login|publish --secret`, `login claude --setup-token --from-secret`).

A sandbox gets a secret only when it is named: `--secret-env NAME[=SECRET]`
(an environment variable for the agent), `--api-key HOST=NAME[=SECRET]` (see
below), `--git-token-secret URL=SECRET` (like `--git-token-env`) or an MCP
server's variable. Values are never printed, not in the dry-run plan and not
in logs (the proxy masks them by value in every record with
[`redact_activity`](observe.md#redaction-of-the-records) on; off, the logs hold what was sent).

**Changing one.** A value is replaced by keeping the name again (`secrets set
NAME`: it is never shown, not to compare it either). `sandbox-ai secrets
rename OLD NEW` gives a secret another name - its value is moved in the store
it is kept in (encrypted as before), never printed - and carries the name
through everything sandbox-ai keeps that names it: the Git logins, the publish
logins, the identities, VPN profiles (an OpenVPN login, a Mullvad account, a
Tailscale auth key, Tor's bridge lines), the options of the trusted project
files (`--git-token-secret URL=NAME`, `--secret-env [VAR=]NAME`, `--api-key
HOST=VAR[=NAME]`, `--mcp-env SERVER:VAR@NAME`; the variable the agent sees
keeps its name) and of the kept starts. A project file is rewritten only while
it is exactly what you trusted, and trusted again as written; one changed
since is left alone and named. What still names the old one is said: an LLM
endpoint (`sandbox-ai llm add ...`), an MCP server, such a project file. A key
a VPN profile keeps under its own name is not renamed. A sandbox that runs has
the value already: nothing changes for it.

**For a sandbox on another host.** A sandbox on a host of `sandbox-ai hosts`
is given that host's secrets (`sandbox-ai hosts run HOST -- secrets give RUN
NAME --api-key ...`); a secret of this machine never goes there by itself.
`sandbox-ai secrets send NAME HOST [--as NAME] [--replace] [--yes] [--plain]` is your own
step that copies one: asked first, its value goes from this machine's store
over the SSH connection to HOST on standard input, straight into `sandbox-ai
secrets set` there - never in a command line, a log or a temporary file, here
or there - and is kept in that host's secret store from then on (whoever
controls that host can use it; take it away with `sandbox-ai hosts run HOST --
secrets delete NAME`). A secret of that name there is replaced only with
`--replace`, or with a yes to the one question on a terminal (`--yes` alone never
replaces it). Then it is given there as any secret of that host. Why it is not
done in one silent step: a credential leaves this machine and stays on another
one, which is yours to decide each time.

```sh
sandbox-ai secrets rename GH_TOKEN GH_PUSH       # and every login, profile, project file and kept start that names it
sandbox-ai secrets send GH_PUSH box              # asked first; kept on box as well
sandbox-ai hosts run box -- git-logins give web https://github.com --secret GH_PUSH
```

**The primary password.** The keyring and the Keychain are encrypted by the
system. The private files are encrypted with a primary password, as a browser's
password manager has one: without it nobody reads a secret from the disk, a
backup or a copy of your HOME.

```sh
sandbox-ai secrets password set      # typed twice, never shown; encrypts what is kept; unlocks for 8 hours (--for, --idle; --locked: not)
sandbox-ai secrets unlock            # asked once per session: the key stays in memory (--for 30m|8h|2d, --idle 30m)
sandbox-ai secrets lock              # forget the key now
sandbox-ai secrets status            # backend, encrypted or plain, locked or unlocked (--json)
sandbox-ai secrets password change   # the current password, then the new one twice
sandbox-ai secrets password remove   # plain files again
```

- The first secret kept in the files asks what to do (on a terminal): set a
  primary password (as before), keep that secret unencrypted (after a warning
  and a y/N), or cancel. Without a terminal the command stops, names
  `sandbox-ai secrets password set` and ends with the exit status **3** (with
  `secrets set --json`: `{"error": "no-primary-password", ...}`; any other
  failure is 1), so a program tells it from other failures. Plain files are a
  choice you make: `secrets set NAME --plain`, or `SANDBOX_AI_SECRETS_PLAIN=1`
  for a machine with nobody to ask. The desktop app asks inside the dialog
  that keeps a secret (an LLM server's key, a VPN profile's, a login's token, a
  secret of the Credentials page), naming the host: **Set primary password
  now** (two fields, a strength hint, "cannot be recovered"; sent on standard
  input, over SSH for another host), **Store unencrypted** (a warning; "Remember
  for this host" keeps that choice) or **Cancel** (the dialog stays open with
  everything typed, the key included); only the store is repeated, a server
  already added is not added twice.
- **A start that says "no secret NAME"** though you ran `secrets set NAME`:
  the secret is in the other store. A start from a login over SSH, a service
  or the app cannot reach the keyring of your desktop session (no D-Bus
  session), and then reads the private files only; the message says so, with
  `sandbox-ai secrets move NAME --to files` (run it from the desktop's
  terminal: it keeps the secret in sandbox-ai's files, under the primary
  password's question, and takes it from the keyring; `--to keyring` goes the
  other way). A secret of another case is another secret (`LLM_KEY` and
  `llm_key`): the message names the one that is kept. Encrypted files that are
  locked say so and name `sandbox-ai secrets unlock`, never "no secret". A
  start on another host reads that host's secrets: the message names the host
  and, for a server shared from another one, the commands that send the key
  there (`llm share NAME --key-to HOST`, `secrets send NAME HOST`). The
  command line adds that line itself: when `sandbox-ai hosts run HOST -- ...`
  ends badly and the start names a secret (`--llm`, `--secret-env`,
  `--api-key`, `--vpn`, `--identity`, `--publish`, `--ssh-key` ...) that HOST
  keeps none of, it says which and the exact `secrets send NAME HOST` (names
  only, never a value). The app asks before it starts, resumes or restarts
  anything on a host (Start page, Board, Teams, Sessions): *Copy these keys to
  HOST?* with Copy (`secrets send` for each, then the start), Start anyway or
  Cancel - never without your yes; a host whose private files have no primary
  password or are locked asks the usual secret question first, and a secret
  only another host keeps is named with the command to run there.
- A store that has plain files keeps working: a secret read from one says
  once that it is not encrypted and which command fixes it. `secrets backend`
  and `sandbox-ai doctor` (Secrets) say which protection is in force.
- `unlock` keeps the key in a small process of your user (memory only, a
  socket only your user reaches), until its time is over or `secrets lock`. A
  start that needs a secret while locked asks for the password on its
  terminal and unlocks for 8 hours; without a terminal it says `sandbox-ai
  secrets unlock`.
- A password is never an argument or a variable. Scripts: `--password-stdin`
  (one line; `change`: the current one, then the new one) or `--password-fd N`.
- Another host: `sandbox-ai hosts run HOST -- secrets unlock` (typed on that
  host's terminal), or `... | sandbox-ai hosts run HOST -- secrets unlock
  --password-stdin`. The desktop app (Credentials, Secrets: Set password…,
  Unlock…, Lock) and the web interface (page Secrets) do the same for the host
  chosen.
- There is no way to recover a forgotten password. Wrong attempts are slowed
  down (three at once, then 1 s doubling up to 5 minutes).
- OpenVPN profiles (`~/.config/sandbox-ai/vpn/NAME.ovpn`, which hold the
  client's key) are encrypted as files with the same key, their name bound in,
  and opened only in memory when the VPN starts (its container gets them on
  standard input); with the keyring or the Keychain they are encrypted with a
  random key kept there (`SANDBOX_AI_FILE_KEY`; do not delete it). The wizard's
  push tokens are secrets (`GIT_TOKEN_HOST`). Plain ones from before are moved
  when the password is set, at the next unlock or when used, the plain text
  written over; `secrets status` and the doctor list those still plain.

The key comes from the password with scrypt (n = 2^17, r = 8, p = 1: 128 MiB
and about 0.3 s per guess); each secret is sealed with encrypt-then-MAC built
from HMAC-SHA-512 (Python's standard library has no AES), bound to its name.
What this protects from, what it does not (a process of yours while unlocked,
a weak password, old plain copies on SSDs and copy-on-write file systems) and
what else sandbox-ai writes: [docs/SECRETS_DESIGN.md](../../docs/SECRETS_DESIGN.md).

**API keys that stay out of the sandbox.** `--api-key HOST=NAME[=SECRET]`
gives the agent the variable NAME with a placeholder
(`sandbox-ai-api-key-placeholder-NAME`), not the key. The connection proxy
puts the secret SECRET (default: NAME) in the placeholder's place on the
wire, and only in a credential header (`Authorization`, `X-API-Key`,
`API-Key`, GitLab's `PRIVATE-TOKEN`, ElevenLabs' `xi-api-key`) of an HTTPS request to HOST on port 443, whose certificate it
checked. Anywhere else (another host, plain http, a body, another header) the
placeholder stays a placeholder. A request whose `Host` header names another
server than the one checked (front ends route by it, and one certificate serves
many tenants) is refused with a `sandbox-ai: ...` 403 and logged; this holds for
every credential the proxy adds (`--llm`, `--publish`, Git logins). The option opens HOST (TCP/443), needs the
proxy and refuses `--no-inspect HOST`. Like the `--llm` key, the key is in
no log; an answer reaches the agent as the server sent it, so give no key to
a server that echoes credentials back.

```bash
sandbox-ai secrets set DEVTO_API_KEY
sandbox-ai claude --api-key dev.to=DEVTO_API_KEY \
    --api-key gql.hashnode.com=HASHNODE_TOKEN    # curl -H "api-key: $DEVTO_API_KEY" https://dev.to/api/articles
```

A sandbox that already runs gets a key with `sandbox-ai secrets give RUN SECRET --api-key HOST [--as NAME]`
(the older form: `sandbox-ai net allow [RUN] --api-key HOST=NAME[=SECRET]`; runs started with 0.1.92 or newer,
with the proxy): the key goes into the proxy's directory, which the agent cannot read, and HOST is opened. The
agent's processes keep their environment, so the command prints the line for the sandbox (`export
NAME=sandbox-ai-api-key-placeholder-NAME`). The proxy puts the key in where a credential header carries the
placeholder, also as the password of a Basic login (git over HTTPS with the placeholder as its password) - for
requests to HOST only. `sandbox-ai secrets revoke RUN SECRET` (or `net revoke --api-key NAME`) takes it back,
`secrets list --run RUN` lists them; the desktop app does the same from a secret's menu (Credentials, Secrets: Give
to a running sandbox), and for a Git server's host it offers the secret as a Git login instead.

`sandbox-ai secrets give RUN SECRET --env [--as VARIABLE] [--keep]` gives the secret's **real value** as a
variable, as `--secret-env VARIABLE=SECRET` does at a start - with its checks (a variable of the sandbox's own or one
the run has already is refused, the administrator's policy and the run's security mode as for `--secret-env`, the
secret must be kept). The limit, said in its output: the running agent's own environment cannot change; **new
shells** get the variable - every `bash -c` the agent runs and every login shell read `/opt/toolchains/env.sh`
(BASH_ENV, `/etc/profile.d`), which reads it from a file (0600) beside the run's `config.json`, where a start puts
`--secret-env`; a shell opened before gets it with `. /opt/toolchains/env.sh`. The value is never printed, logged or
put on a command line: it goes from the secret store over the run's control socket to its supervisor, which redacts
it from then on wherever it redacts a start's, with `redact_activity` on (the process log, connections and canaries, MCP calls, the hooks'
tool calls; questions always), to the secret guard (for the hosts the variable's name is at home on), to the run's directory (the
activity log redacts by it) - and only then into the file the new shells read. `sandbox-ai untrusted` gets neither
the file nor the variable. `sandbox-ai secrets revoke RUN VARIABLE` takes it from new shells (the logs go on
redacting it); `secrets list --run RUN` lists the variables by name; the history, activity and report name the
variable, never its value; `--keep` writes `--secret-env VARIABLE=SECRET` (a reference) into the project's trusted
`.sandbox-ai.json`. The app: Credentials › Secrets › Give to a running sandbox… › As a variable with its real value,
and the Board's Agent part (Add now / Remove now of its `--secret-env`).
