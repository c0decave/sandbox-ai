# Testing, troubleshooting and limits

[Deutsch](de/troubleshooting.md) · [Guide index](README.md) · [README](../../README.md)

How to test an install, what to do when something fails, and what does not work yet.

**Contents of this page**

- [Testing](#testing)
- [Troubleshooting](#troubleshooting)
- [Limits and remaining work](#limits-and-remaining-work)

**At a glance**

- **Something fails:** run `sandbox-ai doctor` first; it names what is missing and the command that fixes it ([Troubleshooting](#troubleshooting)).
- **A newer release on a git checkout:** the doctor's Updates check carries `sandbox-ai update` as its fix (it asks, then pulls and installs).
- **The doctor fixes, too:** on a terminal `sandbox-ai doctor` asks once, does what it found a command for and checks again; `--fix` unasked; `--json` has a fix for every hint that names a command. A command without Podman names the package line; an unknown command names the nearest one.
- **Testing an install:** the test suites and the live checks, from unit tests to real sandboxes ([Testing](#testing)).
- **What does not work yet:** known limits, macOS included ([Limits and remaining work](#limits-and-remaining-work)).

## Testing

```bash
# Unit, contract, matrix and end-to-end tests (no sandbox started)
python3 -m pytest tests/test_agent_profiles.py tests/test_agent_sandbox.py \
  tests/test_agent_sandbox_{contracts,matrix,edges}.py tests/test_sessions.py tests/test_starts.py \
  tests/test_home_review.py tests/test_feature_matrix.py tests/test_wizard.py tests/test_modes.py \
  tests/test_mcp.py -q

# Live tests: real Podman/Bubblewrap sandboxes
python3 -m pytest tests/test_agent_sandbox_live.py --agent-live -q
# Every live check the development sandbox cannot run, in one command, with one redacted report in live-check/
# (your own sandbox-ai untouched; never root): docs/LIVE_CHECK.md
scripts/live_check.sh [--list] [--only NAME] [--build] [--host NAME] [--llm NAME]
# Every live suite that needs no login, with a report (on the host, not in a sandbox):
scripts/live_check.py [--backend podman|bwrap] [--vpn-profile NAME] [--build] [--quick]
# Hermes, Qwen Code, DSH, Goose, OpenHands, nanobot, Letta Code, OpenCode 2, Pi, oh-my-pi, Mistral Vibe, ZCode, Cairn and the sandbox's browser with
# your Podman: their images built, each against a scripted model on this host (no provider, no key), one MCP tool,
# its switches' hosts, no telemetry; prints a report
scripts/live_check_agents.sh [--no-build] [hermes|qwen|dsh|goose|openhands|nanobot|letta|opencode2|pi|cairn|browser ...]
# … plus real model requests, internet downloads, a local LLM server
python3 -m pytest tests/test_agent_sandbox_live.py --agent-live --agent-provider-tests \
  --agent-network-tests --local-llm ollama:192.168.1.20:11434 -q
```

Every launcher function has happy, sad and edge contracts; a manifest test
rejects new functions without them. Matrices combine agents, backends, auth
modes and workspace states; the wizard end-to-end test drives the real
`sandbox-ai wizard` script against a local Ollama-compatible HTTP server and
checks the launcher plan that results; the MCP test carries real JSON-RPC
through the socket server and the bridge to the demo server with two
concurrent clients. Live tests cover isolation, auth copies
and mounts, the firewall in every mode, multiple workspaces, logs, GUI/VNC,
Wayland (when present), tmux, MCP servers in their own sandbox, the full
session lifecycle (pause really
freezes, resume continues, stop keeps state), image tools, and, opt-in,
practical model runs, Playwright and a local LLM. Options:
`--agent-backend podman|bwrap`, `--agent-image`, `--agent-podman-url`,
`--codex-model`, `--claude-model`, `--free-model`, `--opencode-model`.
Practical model runs write their reports to `evidence/` (not versioned, so
reports always belong to the code that produced them).

`tests/devtools/` holds helpers for these tests, each optional
(`tests/test_devtools.py`): `wm_check.py` runs a program on Xvfb under
spectrwm and fails when one of its windows bypasses the window manager (the
app's floated panels: `projects/sandbox-ai-app/tests/test_wm_live.py`);
`fake_internet.py` is an HTTP and HTTPS echo and a DNS server with fixed names
for egress tests without the internet; `model_mock.py` an OpenAI- and
Ollama-compatible model server with canned answers, streams and connections
closed while idle; `distro_matrix.sh` runs the installer (or an AppImage) on
Debian, Ubuntu, Fedora and Arch in containers; `gitea.sh` starts a throwaway
Gitea on loopback. With `--nested-containers` the agent runs the container
ones inside its sandbox ([containers inside](security.md#containers-inside-the-sandbox)).

`tests/test_hosts_ssh.py` drives `sandbox-ai hosts` end to end: the real
OpenSSH client against an SSH server on 127.0.0.1 (asyncssh's, so no sshd is
needed: `pip install asyncssh`; skipped without it). It checks public-key
login with BatchMode, arguments with quotes, `$(...)` and globs through a real
remote shell, exit status, stderr, standard input and large output, a terminal
for attach (`ssh -tt`), the host key learnt once and a changed key refused,
an unknown key or user refused at once, nobody listening, a host's own
command, and the `sandbox-ai hosts` command line.

`tests/test_live_e2e.py` (also `--agent-live`) checks the features of 0.1.20
and later on a real host: the proxy behind the real NAT redirect with real TLS,
pushes to a Git server on the host refused and accepted, SSH refused, network
changes and approvals (connection, lookup, browser request) while a sandbox
runs, devices, MCP catalog containers, resource limits in the container's
cgroup, secrets as variables and the process log. The GitHub Actions workflow
`e2e` runs them, with the image builds, on Ubuntu 24.04 with rootless Podman
and with Bubblewrap; failures are written as annotations of the job.

## Troubleshooting

Start with `sandbox-ai doctor`: it checks every requirement and prints the
command that fixes each problem.

A start or resume that failed says why in its first line (red and bold on a terminal; in the app the message
box's first line in the theme's error colour): `Session failed to start: CAUSE`, for the firewall e.g. `the firewall
could not be set up: nft refused its rules (netlink: Error: Could not process rule: Message too long); call 4 of
50: the addresses of start_https6 (256 elements), 8265 bytes; nft's batch was larger than this container's netlink
socket sends (net.core.wmem_max 212992) - a bug of sandbox-ai: please report this message` - which call of the
firewall nft refused, what it held and its size. Only the
warnings that matter for this start follow, each once (at most five, then `+N more warnings in the log`), and the log's
path; the notes and progress of the start are in that log. The hint to load the NAT modules (`sudo modprobe -a
nft_chain_nat nft_redir`, or start with `--no-proxy`) comes only when nft itself says NAT support is missing. The
app's *Why…* window (`sandbox-ai why NAME --json`, on the start's host too) is built the same way: the cause first in
the theme's error colour (bold), its warnings below in the warning colour, the rest plain; a host with an older
sandbox-ai shows its text as it is.

A sandbox that ended when you did not expect it: `sandbox-ai why NAME` says when
it ended, by what (its agent's own exit, a signal, the kernel's OOM killer,
sandbox-ai's memory guard, a stop - or "unknown" with what was seen), the last
lines of its supervisor and what to do. `sandbox-ai why` alone lists every start
that ended in the last hour, and says it when several ended within a few seconds
of each other - a cause outside them - with what this host shows now (its boot
time, your user session and linger, memory pressure, whether Podman and DNS
answer). `sandbox-ai list --json` has it as `ended_by` and `ended_evidence`.

All my sandboxes ended at once: run `sandbox-ai why` (or `sandbox-ai why
--hosts` to ask every host of `sandbox-ai hosts` too). What each start can say:

- its network helper (pasta, slirp4netns) ended first: the sandbox runs on
  without a network - said at once in its supervisor.log, and as its cause;
- its pod was gone (`podman pod rm`, `podman system reset` or `migrate`);
- the supervisor got SIGTERM or SIGHUP: its last words (in the start's folder
  in `~/.local/state`, which a logout keeps) name its parent and whether the
  system (a shutdown) or your user session (a logout without linger:
  `loginctl enable-linger`) was stopping;
- a suspend during the run, and Podman's program changed (an update);
- the provider: its run's last answers from its model API (401: log in
  again; 429: a rate or usage limit; refused or timed out connections);
- a supervisor that ended without a word: the machine booted after the run
  started, else what proves it - its `crash.log` (a fatal signal or an error of
  its own, with file and line), the kernel's OOM killer, systemd-oomd, earlyoom
  or nohang, the systemd unit it ran in being stopped (and which unit that
  was: its own, a terminal's or the app's, a login session), a logout, a
  coredump, a kill sandbox-ai itself sent (`kills.jsonl` in
  `~/.local/state/sandbox-ai`: `stop`, the app's and the web's terminals); on
  a Mac its crash report and macOS's memory kills. What found nothing is named
  as ruled out, and when it was last seen alive (its heartbeat every 15 s:
  its memory, the host's memory and pressure). A system journal you cannot
  read is said, and adding you to the group `systemd-journal` is offered
  (asked once; the app and the web open a terminal where sudo asks).

Starts on different hosts that ended within a minute of each other point at
something between them - the network or the provider. The app sends one
notification for several ends (Why… opens the text); its Sessions page (right
click › Look inside › Why…), the Operator window and a terminal tab's last line
say the cause (the tab's right-click menu has Why… too); the web interface's row
too (Why…).

A program in the sandbox that fails with "Operation not permitted" on `io_uring`,
`unshare` or `bwrap`, "Address family not supported" on a socket, or "Function
not implemented" on a call of a new kernel has met the sandbox's own system
call filter ([The sandbox's isolation](security.md#the-sandboxs-isolation)): namespaces
need `--nested-containers`; for the rest `SANDBOX_AI_SYSCALL_FILTER=off` starts
once without the filter (not in the modes `high` and `paranoid`). A start that
ends with "sandbox-ai's own system call filter ... does not hold" names what
the kernel did not refuse; the same variable starts without it.

What a start was asked, what it decided and why it was refused or ended is in
`~/.local/state/sandbox-ai/launcher.log` (each session's own output also in its
`supervisor.log`), as is every other command that changes something (`stop`,
`net cut`, `mcp attach`, ...) with how it ended, and the notes of an action that
worked (a risk you chose and what it means, where to look, what was kept), which a
command says only in debug mode; start with `SANDBOX_AI_DEBUG=1` (or put
`--debug` before or after the command) to see those notes and to add every
Podman, SSH and build command with its time and exit status (said on standard
error too). The log is rotated at 2 MiB (three older files kept), a
state that does not change is said once, and nothing secret is written: tokens,
keys, passwords in URLs and every value from `sandbox-ai secrets` are taken out.

The desktop app writes `~/.local/state/sandbox-ai/app.log` (rotated at 5 MiB):
what each Start was asked, what it waits for or why it was refused, every
`sandbox-ai` command it runs with its time and exit status, every message and
question with its answer, secrets masked. Its **log window** at the bottom of
every page (Help > *Show the log* for the file itself; Ctrl+Shift+L in a window
of its own) shows the entries from a level and of one area (the Board,
commands, terminals, approvals, a page). **Copy for a bug report** there puts
the versions, the system and the last 400 lines of `app.log` and
`launcher.log` on the clipboard, every secret masked and your home folder
written as `~` - paste that into a report. `sandbox-ai-app --debug` (or
`SANDBOX_AI_APP_DEBUG=1`) adds every step.

- **The app hangs or you want its state:** `kill -USR1 PID` (the PID is in `app.log`'s start line) writes the
  stack of every thread into `app.log`; the app runs on. A crash writes them by itself; a kill from outside or the
  out-of-memory killer is reported at the next start.

| Symptom | Check |
|---|---|
| Claude "not logged in" / "Login expired · Please run /login" | `sandbox-ai login --status` shows the login sandboxes get. `sandbox-ai login claude` gives them their own, independent of the host's (recommended when Claude also runs on the host: both refreshing one login logs one of them out). Refresh needs `console.anthropic.com`/`platform.claude.com`, allowed by default. |
| Login code or OAuth token rejected although copied correctly | In tmux the agent's interface takes the mouse, so a plain selection copies nothing or a wrapped piece: hold Shift while selecting (Option/Alt in some macOS terminals) and paste the code as one line. `sandbox-ai login claude` logs in without tmux. |
| `Project configuration … is not trusted` | Review the file, then `./sandbox-ai wizard trust FILE`, or start with `--no-config`; a kept start: `sandbox-ai resume NAME --last-config` (the file as its last start read it). |
| LLM server unreachable or refused | `sandbox-ai llm check NAME --agent AGENT` (address, TLS, key, model, API); without `sandbox-ai llm`: server bound to the LAN, host LAN IP used, `--allow-tcp IP:PORT` matches. |
| `Unknown MCP server` / server fails to start | `./sandbox-ai mcp list` (the message names the servers defined and, for a project's own server, whether the start reads no project file: `--no-config`); a kept start without it: `sandbox-ai resume NAME --drop-option mcp=SERVER`; read `~/.local/state/sandbox-ai/mcp/NAME/supervisor.log`. |
| `-T`, `--tmux needs an interactive terminal` | Drop `--tmux` (tmux is the default in a terminal anyway) or use `--session` for background runs. |
| `The trusted project configuration … is missing` | Restore the file, start with `--no-config`, or `./sandbox-ai wizard forget FILE`. |
| `… is a symlink; refusing` | Project files and sandbox credentials must be regular files; replace the link. |
| `inotify watch limit reached` | Raise `fs.inotify.max_user_watches` or watch fewer directories. |
| A build fails with `sd-bus call: Permission denied` | No systemd user session (an LXC container, a login without systemd): since 0.1.30 `sandbox-ai build` uses `--cgroup-manager=cgroupfs` then by itself. For limits and the systemd cgroup manager: `sudo loginctl enable-linger $USER` and log in again (a container needs systemd as its init); `sandbox-ai doctor` shows the session. |
| A start says "The start is refused: ... does not resolve" or "No DNS in Podman's network" | The names it cannot work without did not resolve where the sandbox's network looks them up. "This host resolves them, Podman's network does not": pasta forwards DNS to the resolvers of `/etc/resolv.conf`; a stub on 127.0.0.53 (systemd-resolved) or a VPN that took the resolver is the usual cause - name the upstream resolvers (`resolvectl status`) in `~/.config/containers/containers.conf` (`[containers]` `dns_servers`). "No answer from the resolver" for one name while the others resolved: a short outage, try again. `sandbox-ai doctor` (*DNS*) checks this host and Podman's network. A session's failed start says its cause first, in one block; a traceback goes to `launcher.log` only. |
| A build fails with `Temporary failure resolving 'deb.debian.org'` or `lookup proxy.golang.org: i/o timeout` | Podman's build network reaches no resolver on this machine (often a local one such as systemd-resolved's 127.0.0.53 or dnsmasq). Since 0.1.90 `sandbox-ai build` checks names in a container first and builds with the host's network (`--network=host`) when only that resolves; when nothing resolves it stops and says so. A resolver of your choice: `sandbox-ai build all --dns IP`. |
| `pasta failed with exit code 1: Failed to open() /dev/net/tun` (exit status 127) | pasta needs `/dev/net/tun`; an LXC or Proxmox container has none unless its host passes it in: `lxc.cgroup2.devices.allow: c 10:200 rwm` and `lxc.mount.entry: /dev/net/tun dev/net/tun none bind,create=file` in `/etc/pve/lxc/ID.conf`, then restart the container. On a host: `sudo modprobe tun`. `sandbox-ai doctor` checks it with pasta. |
| Codex nested UID-map error | Another explicit Codex sandbox mode re-enables its native sandbox. |
| In a Proxmox or LXC container, anything | [PROXMOX_LXC.md](../../PROXMOX_LXC.md): what the host and a container template need, and the problems of a first setup. |
| `Podman failed (exit status 125)`, `newuidmap: write to uid_map failed: Operation not permitted` (an unprivileged LXC or Proxmox container) | The delegated IDs in `/etc/subuid` lie outside the container's own (usually only 0-65535; `cat /proc/self/uid_map`). On the host: `root:100000:1065536` in `/etc/subuid` and `/etc/subgid`, `lxc.idmap: u 0 100000 1065536` and `lxc.idmap: g 0 100000 1065536` in `/etc/pve/lxc/ID.conf`, `features: nesting=1,keyctl=1,fuse=1`; restart the container, then `podman system migrate`. Images pulled or built before still carry the old IDs: a build then fails with `Permission denied` (apt on `/var/cache/apt/archives/partial`) until `podman system reset` (it removes this user's images and containers) and a new `sandbox-ai build`. If the reset itself fails with `unlinkat ... permission denied` (files of IDs that are no longer yours), root removes the storage: `sudo rm -rf ~/.local/share/containers/storage`, then `podman system migrate`. The host also loads `nft_chain_nat` and `nft_redir` for the proxy. `sandbox-ai doctor` checks the ranges. A smaller range that fits inside the container's own IDs (e.g. `user:10000:50000`) is no way out: Podman starts, but every image build fails in apt (`setgroups 65534 failed - Invalid argument`), which needs the ID 65534; only more IDs for the container help. |
| `newuidmap`/`newgidmap` fails | Helpers, delegated ranges, host policy. |
| A start you still use shows as `stopped` or `orphaned`, or `workspace add`/`net allow` say `no running sandbox`, while `podman ps` shows its container `agent-RUN-agent` up | Its supervisor (the launcher on the host) ended unexpectedly (killed, out of memory) while Podman kept the sandbox running; the sandbox's control socket went with it, so approvals, `net allow` and `workspace add` cannot reach it, and it cannot be brought back. Since 0.1.78 `sandbox-ai list` shows it `orphaned` (with its run) and keeps its run directory. Since 0.1.98 its network is cut then, and `sandbox-ai list` and `sandbox-ai doctor` say when and why its supervisor ended; `net cut` still reaches it (else stops its pod), `net show`, `approvals list` and `usage` read it, and what would widen its access is refused with this advice. Save your work in it (a session's terminal: `sandbox-ai attach NAME`), then `sandbox-ai stop NAME` (stops its pod, records the end) and `sandbox-ai resume NAME` (HOME and conversation continue; `resume` alone does both). With a version before 0.1.78: `podman pod stop -t 30 agent-RUN && podman pod rm agent-RUN`, then `sandbox-ai resume NAME` (RUN: the container's name without `agent-` and `-agent`; `sandbox-ai list --json` shows the session's name). |
| `podman ps -a` lists many `…-infra` containers `Exited (0) 292 years ago` | Pods of sandboxes whose launcher was killed or that ran at a reboot. `sandbox-ai gc --dry-run` names them, `sandbox-ai gc` removes them (only sandbox-ai's own `agent-…` pods that nothing runs in). |
| Missing image | A start builds sandbox-ai's own images itself (not in a dry run or with `--podman-url`); otherwise `./sandbox-ai build AGENT` (or `build all`) or `--image`. |
| `The image of AGENT ... is not built on this host (Podman's image store: PATH, user NAME)` although you built it | Rootless Podman keeps one image store per user: an image built as root or as another user is not seen. Run `sandbox-ai build AGENT` as the user who starts the sandboxes (under sudo, `build`, `outdated`, `update --all` and the `mcp`, `images` and `toolchain` commands that pull or build run as that user by themselves). |
| A session shows `running (starting)` for long, or `running (no terminal: see its log)` | Its start is still going (a start through Tor or with several MCP servers may take minutes; `attach` waits for it) or failed without its terminal: `sandbox-ai list --json` has the end of its `supervisor.log` (`terminal_log`); `sandbox-ai stop NAME`, then `sandbox-ai resume NAME`. |
| You press Start in the app and nothing seems to happen | The Board's panel above its verdict says what the start prepares and how far (a click opens its terminal tab); the log window (and `app.log`) says what the Start was asked, what it waits for and why it was refused. For a report: *Copy for a bug report* in the log window. |
| Copy target exists | Omit repeated copy options with a reused `--state-dir`. |

## Limits and remaining work

1. **P1 — State separation:** `/`, HOME, the temporary directory,
   `XDG_RUNTIME_DIR` and the launcher's own directory are given as workspaces
   only with a warning that names the risk (you decide); a `--state-dir` is
   locked by the run that uses it, a second run on it is refused.
2. **P1 — macOS:** the sandboxes run in a rootless `podman machine`. The host
   side is ported in code; against a real `podman machine` it is checked by the
   live check's macOS steps (`macos-doctor`, `macos-devices`, `macos-app`,
   `macos-update`: `scripts/live_check.sh` on a Mac, docs/LIVE_CHECK.md), whose
   results are not recorded here yet, and the CI job `macos` checks the process
   lookups, the Keychain and install.sh on a real Mac. An interactive start is a tmux session you can detach from, as on
   Linux; attaching, `sandbox-ai net allow|revoke` and `limits`
   reach the sandbox through `podman exec` (Unix sockets do not cross the VM's
   shared folders; `workspace add|remove`, `usage` and `devices` during a run are
   Linux only for now); `--allow-host-port` and `--llm` reach the Mac's own loopback
   through podman machine's host address (`SANDBOX_AI_MACHINE_HOST` if yours
   differs from 192.168.127.254); `xdg-open` in the sandbox asks you as on
   Linux and opens with `open`; notifications come from `osascript`;
   `sandbox-ai secrets` keeps values in the login Keychain. Claude Code keeps its
   Mac login in the Keychain, which a sandbox cannot use: log in once with
   `sandbox-ai login claude`. `--backend bwrap`, `--device`, `--gpu dri|rocm`
   and `--gui-wayland` are refused; MCP servers from catalog images and
   `sandbox-ai mcp attach --live` are not supported on macOS yet; a toolchain is given at a start only
   (`toolchain attach` keeps it for `sandbox-ai resume NAME --restart`).
   ARTEX (`--artex`) on a Mac: its data volume lives in podman machine's VM, so
   `podman machine rm` or `podman machine reset` deletes its findings (back them
   up first: `podman volume export VOLUME --output artex-data.tar`, or ARTEX's own
   backup); it needs 4 GB of the VM's memory on top of the agent's `--memory`
   (the start warns when the machine has less), and its build
   (`sandbox-ai build artex`) about 5 GB.
3. **P2 — Host coverage:** the `e2e` workflow runs the live tests on Ubuntu
   24.04 with both backends; other distributions and kernels, and hardware
   (devices, GPUs, Wayland), are covered by unit and contract tests only.
4. **P2 — Operational bounds:** resource limits need a systemd user session;
   without one sandboxes start unlimited. The logs are bounded per log
   folder, rotated during a run and kept 30 days (`log_days`); a `--log-dir`
   outside the state directory has only the in-run limits.
5. **P2 — Claude lifecycle:** the live login sync is tested against a fake
   OAuth endpoint and a client that refreshes like Claude Code 2.1.317
   (`tests/test_login_keepalive.py`); no data yet over a long session against
   the real service, nor on the account binding of written-back tokens.
6. **P2 — Isolation beyond the filters:** the agent and the commands it runs are
   one user with one HOME; sandboxes are not confined by AppArmor or SELinux unless
   the administrator names a profile (none is shipped); the supervisor keeps its
   capabilities for the run (it changes the firewall); nothing but a watch limits
   what a run writes to disk; the images' Firejail is the distribution's (0.9.72
   in Debian 12), not upstream's latest; a sandbox's mount table names the host
   paths of its folders. A real start with the filters of 0.1.121 is tested by
   `tests/test_agent_sandbox_live.py -k isolation` (`--agent-live`), not by the
   ordinary suite. Details: `docs/reviews/security-review-fixes-B.md`.
7. **P3 — Reproducible builds:** builds take the newest releases by design;
   `--pin`, `--uv` and `--node` fix agent, uv and base image, apt packages are
   not pinned.

Passing functional tests is not a kernel-escape audit or a guarantee for every
host configuration. Firejail runs with `--noprofile` and the launcher's own
options; personal Firejail profiles are not loaded.
