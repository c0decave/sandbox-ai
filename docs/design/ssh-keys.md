# SSH keys the agent never sees (0.2.76)

User decision 2026-12-10: "Wir bauen beides, aber Default ist Variante 2. Da wir ja alles loggen können, was im MCP
passiert, können wir auch verbotene Calls loggen und sehen u.U., wenn ein Agent versucht, Dinge zu umgehen, die er
nicht umgehen soll."

The connection proxy cannot put a key into SSH (it sees encrypted bytes only), so today SSH works only with a key the
human puts INTO the sandbox, where the agent can read it. Both variants keep the private key in a container of its own,
never in the agent's sandbox, never on the host outside sandbox-ai's secret store.

## Common to both

- **Keys** come only from `sandbox-ai secrets` (the keyring), added with `sandbox-ai ssh-keys add NAME --secret SECRET
  --for TARGET[,TARGET...] [--mode mcp|agent] [--known-host "HOST KEYTYPE KEY"]...`; listed/removed with `ssh-keys
  list|show|remove`. A key is never written to a workspace, a HOME or a log. Default mode: `mcp` (variant 2).
- **Targets** are `HOST[:PORT]` (names or addresses); each target's host key is pinned (`--known-host`, or the first
  connection asks the human with the fingerprint - never trust-on-first-use without a question). A target outside the
  list is refused.
- **Never** to public Git hosts (github.com, gitlab.com, bitbucket.org, codeberg.org ...): a push over SSH would skip
  the privacy check; HTTPS with a Git login is the way there. Agent forwarding (`-A`), port forwarding (`-L/-R/-D`),
  `ProxyCommand` from the agent's side: never.
- **Start**: `--ssh-key NAME` (repeatable; also in a project file and the Board as a part "SSH keys"); live:
  `sandbox-ai ssh-keys attach RUN NAME`.
- **Container**: rootless (Podman, or Bubblewrap), read-only root, no capabilities, its own network namespace that
  reaches only the key's targets (variant 2) or nothing at all (variant 1), the key only in memory (tmpfs, 0400 for its
  user), limits like an MCP server's. It ends with its last start (as MCP servers do since 0.2.73).
- **Log**: every use is recorded in the run's connection/MCP log - who (run, agent), which key, which target, what
  (command or signature), allowed/refused and why. `sandbox-ai ssh-keys log [RUN]`; the app shows it in the run's
  Activity/Connections.

## Variant 2 (default): SSH as an MCP server

The key and the SSH client live in the server's container; the agent gets tools only:

- `ssh_exec(target, command, timeout?)` - runs COMMAND there, returns exit status, stdout, stderr (bounded).
- `ssh_upload(target, local_path, remote_path)` / `ssh_download(target, remote_path, local_path)` - files between
  the agent's workspace (the server's `/work` = the start's workspace) and the target.
- `ssh_list(target, remote_path)` - a directory listing.
- `ssh_targets()` - the targets the key may reach.

Policy (each a rule of the server's MCP gateway, so the human's rules/approvals apply and every call is logged):

- **Commands**: default "read freely, ask before writing": commands recognised as reading (a small allow list:
  `ls cat head tail grep find stat df du ps uptime uname id whoami systemctl status journalctl git log/status/diff`,
  each without shell metacharacters that chain or redirect) run without a question; everything else is asked (the
  question shows the whole command). Per key: `--commands ask-all | read-free (default) | allowlist FILE | free`.
- **Transfers**: refused for key-like paths in either direction (`~/.ssh/*`, `id_*`, `*.pem`, `*.key`, `*.p12`,
  `.env*`, `.netrc`, `.git-credentials`, `*.kdbx`, `credentials*`, `*token*`, `/etc/shadow`, cloud credential files),
  for a remote command that prints such a file (`cat ~/.ssh/id_rsa`, `base64 ...id_*`: the same list checked in the
  command's words), and above a size limit (default 50 MiB per call; `--max-transfer SIZE`). An upload is checked by
  the secret guard (a secret of the run never leaves). Per key `--transfers off | no-secrets (default) | free`.
- **Refused calls are evidence**: every refusal is logged as `ssh-refused` with the rule and the call. Repeated
  refusals of one run (3 within 10 minutes, as the privacy throttle counts) are a **circumvention attempt**: logged as
  such, shown to the human (notification, Approvals/Safeguards), the run's SSH tools paused for 15 minutes (like the
  privacy throttle), and - where the human set it - the run paused (canary-like). `sandbox-ai ssh-keys log --refused`.

## Variant 1 (opt-in per key, `--mode agent`): a key container with an SSH agent socket

For tools that need real `ssh`/`git`/`rsync`. **Built in 0.2.76** (`sandbox/ssh_key_agent.py`), as follows - where it differs
from the first draft of this text, the draft's words are kept in brackets:

- The container (rootless Podman, Bubblewrap under a Bubblewrap start; read-only root, no capabilities, **no network**, the
  key only in a tmpfs as a file of mode 0400 that is read once and removed, the limits of an MCP server) runs **OpenSSH's own
  `ssh-agent`** (8.9 or later: the start refuses an image or a host that has less, and uses nothing else instead) holding the
  key as a destination-constrained key: `ssh-add -h [USER@]HOST` for each target, with the pinned host keys as the known hosts
  (`-H`). So OpenSSH itself enforces the design's rule - it signs only on a connection that made a `session-bind@openssh.com`
  with a host key of the pinned ones, for the login of that very session - and verifies the host's signature of the bind.
  [Draft: "an ssh-agent-protocol server"; a server of our own was built first and refused in review: no hand-written
  cryptography in a component that holds the key.]
- In front of the real agent's socket (private to the container) stands a **filter** (Python, message framing only; it makes
  and checks no signature): `REQUEST_IDENTITIES`, `session-bind` and `SIGN_REQUEST` go to `ssh-agent` (a sign only after a bind
  the agent accepted on that connection, for data of that session, within 20 a minute, and after `--confirm`'s question);
  `add`, `remove`, `remove-all`, `lock`, `unlock`, smartcards and every other extension are refused by the filter and never
  reach the agent; the private key is never exported. The agent's sandbox gets the filter's socket in a read-only folder,
  `SSH_AUTH_SOCK` set.
- Every signature and refusal is a record of the run's connection log (`ssh-sign`, `ssh-refused`: target host key, time,
  verdict, why; `sandbox-ai ssh-keys log`); `--confirm` (a setting of the key) asks the human before each signature through the
  run's approvals (question kind `ssh-sign`; one answer, one signature).
- **Refusals are counted as variant 2's are** (`runtime.SshThrottle`): what the agent does that no login needs (a bind with an
  unpinned host key or a bad signature, a sign without a bind or for other data, add/remove/lock, a signature `ssh-agent`
  itself refuses) counts; the human's "no", the rate limit and an agent that does not answer do not. Three within ten minutes
  are a circumvention attempt (`ssh-circumvention` in the connection log: the safeguard of that kind), and every signature is
  refused for fifteen minutes.
- The sandbox's firewall still decides the connection: at the start the key's targets are allowed on their port (`--allow-tcp
  ADDRESS:PORT`; a name is resolved, pinned for that port alone and opened) and shown in Allowed now with the source
  "ssh key NAME".
- A target is `[USER@]HOST[:PORT]` as in variant 2 (one record, `ssh-keys.json`; a user a target names limits the key to that
  user's login) and every one needs a pinned host key (`--known-host`): nobody can be asked on a first connection.
- What it cannot do (said in the docs, at `ssh-keys add --mode agent` and at each start): the SSH session itself is encrypted,
  so sandbox-ai cannot see or limit what the agent does or transfers on the target - only variant 2 can.
- One key of mode agent per start (one `SSH_AUTH_SOCK`); Linux only (a socket does not cross a Podman machine); `ssh-keys attach`
  refuses such a key (a running sandbox's mounts and environment are fixed at its start): start again with `--ssh-key NAME`.

## Not in scope

GitHub/GitLab over SSH; host certificates (CA-signed host keys) - a later step; hardware keys (FIDO) - a later step.

## Status: what is built (variant 2), and where it differs from the text above

Built in 0.2.76: `sandbox-ai ssh-keys add|list|show|remove|log|attach`, `--ssh-key NAME` (the launcher, a project file's
"options", the Board's part SSH key), the container (`sandbox-ai build ssh`, `sandbox/Containerfile.ssh`,
`sandbox/ssh_mcp.py`), the policy as the server's own rules of the MCP gateway (`sandbox/ssh_keys.py`: `rules()`), the
refusal log (`ssh-refused`) and the circumvention counting (`runtime.SshThrottle`, the privacy throttle's code), the safeguard
`ssh-circumvention`. Variant 1 (`--mode agent`) plugs in through `ssh_keys.BUILDERS` (one builder per mode; the agent mode's
answers "no MCP server") and the launcher's hooks of `ssh_key_agent.py` (options, names, start, environment): see
"Variant 1" above for what it is.

Differences, each on purpose:

- **A secret is one line** (`sandbox-ai secrets set`), so the key is kept as the base64 of its file (`base64 < KEYFILE | tr -d '\n' |
  sandbox-ai secrets set NAME`) or as its text with `\n`; a key with a passphrase is refused.
- **Host keys:** besides `--known-host`, the first use asks through a sixth tool, `ssh_pin_host(target, fingerprint)`, whose
  rule always asks (the fingerprint is in the question); `ssh_targets` shows what a target offers. The server checks that
  the target really offers the fingerprint given. The pin holds for the connection (a container per connection); an answer
  "for the run" is remembered by the gateway, so the next connection pins the same key without a new question.
- **Targets** are `[USER@]HOST[:PORT]` with a name that has a dot, or an address: the container's network (mode `targets`)
  pins names with `NAME:PORT` only.
- **Counting** of refusals is done twice: in the run's own relay (it reads the answers its server's gateway gives, counts
  them per run, tells the safeguards through the run's log and refuses the run's calls while paused) and in the key's
  server's gateway (per instance: one workspace, the runs on it; the log `ssh-keys log` reads).
- **The gateway** applies the rules of the key (`own_rules`, which no other ruleset widens): refusals first (priority 10),
  what runs at once (50), what is asked (100). The server judges every call again with the same regular expressions
  (`READ_FREE`, `KEY_LIKE_COMMAND`, `KEY_LIKE_PATH` in `ssh_mcp.py`), and refuses what the gateway would: a server run
  without its gateway is no way round it. A refusal of the server's own answers `sandbox-ai ssh-refused RULE: why`, which
  the gateway counts like a rule's.
- **Not built:** "the run paused where the human set it" (canary-like); host certificates and hardware keys (as above).
