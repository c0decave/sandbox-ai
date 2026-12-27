# SSH keys the agent never sees

[Deutsch](de/ssh.md) · [Guide](README.md)

An SSH key kept with `sandbox-ai ssh-keys` stays in a container's memory, never the agent's. Default since 0.2.78: the **SSH proxy** - plain `ssh`, `scp`, `sftp`, `git`; everything recorded, watched live, typed into and ended by you.

- [The three modes](#the-three-modes)
- [Quick start](#quick-start)
- [What is recorded: everything, not redacted](#what-is-recorded-everything-not-redacted)
- [Watch, type, end: live](#watch-type-end-live)
- [Shells and forwards](#shells-and-forwards)
- [Host keys and cryptography](#host-keys-and-cryptography)
- [How it works](#how-it-works)
- [Limits](#limits)

## The three modes

| Mode | What the agent gets | What you see |
|---|---|---|
| `proxy` (default) | plain `ssh`, `scp`, `sftp`, `git`, `rsync -e ssh` for the key's targets, no tool, no key | everything: typed input and output, commands, files, forwards; live view, typing and ending |
| `mcp` | the tools `ssh_exec`, `ssh_upload`, `ssh_download`, ... of an MCP server ([MCP servers](mcp.md#ssh-keys-the-agent-never-sees-sandbox-ai-ssh-keys)) | every call, with rules and questions (what only reads runs at once, the rest is asked) |
| `agent` | an SSH agent socket ([key container](mcp.md#ssh-keys-mode-agent-a-key-container-with-an-agent-socket-opt-in)) | each signature; not the session (it is encrypted) |

- A key kept before 0.2.78 keeps its mode; a record without one takes `proxy`. Change it with `ssh-keys add ... --replace --mode ...`.
- `ssh-keys add NAME --secret SECRET --for TARGET --key-file FILE` keeps the key's file as that secret itself (no `base64 … | secrets set` first); a secret of that name that is kept already is refused.
- A key's mode is one choice per key; one start can use keys of different modes.

## Quick start

```bash
base64 < ~/.ssh/deploy_ed25519 | tr -d '\n' | sandbox-ai secrets set DEPLOY_KEY    # the private key, kept as a secret (no passphrase)
sandbox-ai ssh-keys add deploy --secret DEPLOY_KEY --for deploy@www.example.org \
    --known-host "www.example.org ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIExampleExampleExampleExampleExampleExample"
sandbox-ai build ssh                                                    # the image, once (asyncssh, liboqs)
sandbox-ai claude --ssh-key deploy                                      # inside: ssh www.example.org, scp, git ... as usual
```

- The agent writes `ssh www.example.org` and nothing else changes for it: its sandbox has two read-only files, `/etc/ssh/ssh_config.d/sandbox-ai.conf` (each target's name goes to `127.0.0.1:221NN`) and `/etc/ssh/ssh_known_hosts` (the proxy's key of this run).
- A start needs Podman (the proxy is a container in the sandbox's pod; Bubblewrap and `--podman-url` have no pod: use mode `mcp` there) and the run's log directory.
- The targets are opened on their ports for the proxy and the agent as `--allow-tcp` entries (source "ssh key NAME" in Approvals › Allowed now); a public Git host is never a target (HTTPS with a [Git login](network.md#git-logins-in-the-proxy-sandbox-ai-git-logins) is the way there).

## What is recorded: everything, not redacted

- **Shells and commands:** typed input *and* output, as an [asciicast v2](https://docs.asciinema.org/manual/asciicast/v2/) file per session (`s0001.cast`; `asciinema play` plays it). A password typed at a prompt is not in it (a terminal does not echo it); a secret the target prints is.
- **Commands (`ssh host cmd`, `git` over ssh):** the command, its output, its input, its exit status.
- **SFTP and `scp`:** every operation, and each file **once** (path, upload or download, bytes, seconds), not each chunk; the content is not kept.
- **Forwards:** each request and connection, and the bytes each way when it ends; the content is not kept.
- **Not redacted, not even with `redact_activity` on.** This is a decision: everything, no masking. The recordings are files of your user in the run's log directory (`ssh-TIME-RUN/`, beside `connections-TIME-RUN.jsonl`), hidden from the sandbox as that log is, and they stay on this computer.
- A session's recording is capped (16 MiB; the rest is counted, an event says so) and so is a run's (1 GiB) and its number of recordings (5000: a loop of sessions would fill the disk with small files). The proxy takes 64 connections of the agent at once; the next is refused.
- What a terminal gets of a recording (`watch`, `replay`) passes the sandbox's strict terminal filter as one stream: no title, clipboard, link or report the target printed, however it is cut into chunks.
- `sandbox-ai ssh-keys log [RUN]` lists the uses (logins, commands, transfers, forwards, the questions you answered).

## Watch, type, end: live

```bash
sandbox-ai ssh-keys sessions brisk-otter-lantern                  # live and ended sessions (also of an ended run; no name: every running sandbox)
sandbox-ai ssh-keys watch brisk-otter-lantern s0001               # what the session shows, from its start, then live
sandbox-ai ssh-keys watch brisk-otter-lantern s0001 --type        # ... and what you type goes into it (Ctrl-] leaves)
sandbox-ai ssh-keys inject brisk-otter-lantern s0001 "ls -l" --enter
sandbox-ai ssh-keys kill brisk-otter-lantern s0001                # or --all
sandbox-ai ssh-keys replay brisk-otter-lantern s0001 --speed 2    # or --text: a transcript
```

- What you type is **marked as yours** in the recording (a marker before it; `replay --text` says "human typed").
- The app's Sessions page has an **SSH sessions** box (shown while a running sandbox has an SSH proxy with sessions): Watch, Watch and type and Replay open a terminal tab of the app each, Type… puts one line into the session, End session… ends it; the right-click menu has the same commands. The web interface has an **SSH sessions** page: it lists the sessions and replays a recording (as text, without control sequences); Watch and Watch and type open a terminal tab of the page, Type… and End… are there too.
- A replay writes the recorded text to your terminal without the sequences that make a terminal do things (titles, clipboard); `--raw` writes it as it is.
- Ending a session closes the agent's ssh (it sees a closed connection); ending nothing leaves everything as it was.

## Shells and forwards

- Interactive shells, `-L`, `-D` and `-R` are **all allowed and only recorded**: no question, no refusal.
- A `-L` or `-D` connection is opened **from the target's side** (not from the sandbox): the agent reaches what the target can reach.
- A `-R` forward makes the **target listen**; what connects to it reaches into the sandbox's loopback (what the agent's ssh connects to there). Both are recorded as such.
- Refused: agent forwarding, X11 forwarding, any subsystem but `sftp`, and unix-socket listeners.
- A `ProxyJump`/`ProxyCommand` of the agent's own is its own business; sandbox-ai's two files set none.

## Host keys and cryptography

- The target's host key is **pinned** with `--known-host "HOST KEYTYPE KEY"` (what `ssh-keyscan` prints). Without one, the first connection asks you with the fingerprint (`ssh-pin-host`; kept for the run): never trust on first use without a question.
- **Modern only by default.** Key exchange `mlkem768x25519-sha256`, `sntrup761x25519-sha512` (via liboqs), `curve25519-sha256`; ciphers `chacha20-poly1305@openssh.com`, `aes256-gcm@openssh.com`, `aes128-gcm@openssh.com`; host keys ed25519, ecdsa, `rsa-sha2-512/256`.
- The proxy's container has a folder of its own for its questions, not the run's approvals folder: the launcher carries its two kinds (`ssh-pin-host`, `ssh-legacy-crypto`) over under IDs of the run's own and your answer back, so a compromised proxy cannot answer the questions of the connection proxy or of the supervisor.
- A **legacy target** (no curve25519 key exchange or no AEAD cipher) is **asked once per run and host** (kind `ssh-legacy-crypto@HOST`); allowed, it is talked to with SHA-2, ECDH/DH and AES-CTR only (never SHA-1 or CBC) and every connection is logged with a warning.
- The agent's side has **no login** (the proxy listens on the sandbox's own loopback only); its login to the target is made with the real key when the agent's ssh connects, so a failing login is a failing connection for the agent.

## How it works

- One container per key (`POD-service-sp-NAME`) of the SSH image beside the agent: read-only root, no capabilities, no new privileges, on the sandbox's network (its firewall, allow-list, kill switch and VPN hold for it).
- The key arrives in the container's environment at its start, is read into memory and removed from the environment; it is never a file of this computer or of the sandbox.
- The recordings and a control socket are folders of this computer mounted into that container only; on macOS the control socket lies in the container's own tmpfs (no socket can be made in a folder shared into the VM), so the commands go through `podman exec`.
- The proxy is [asyncssh](https://github.com/ronf/asyncssh) (EPL-2.0 OR GPL-2.0+), pinned by hash with `cryptography`; liboqs is built from its pinned release ([THIRD-PARTY.md](../../THIRD-PARTY.md)). Design: [docs/design/ssh-proxy.md](../design/ssh-proxy.md).

## Limits

- The proxy parses what the agent sends (SSH, SFTP, scp); asyncssh is a young dependency with frequent security fixes, so the image is rebuilt (`sandbox-ai build ssh`) when one is pinned.
- A shell cannot be judged command by command: you decide per session (watch, type, end).
- SFTP extensions (copy-data, hardlink) are not passed on (clients fall back); no `ProxyJump` through the proxy; keys with a passphrase and hardware keys are not supported.
- `ssh-keys attach` cannot give a running sandbox a proxy (its pod and mounts are fixed at its start): start again with `--ssh-key NAME`, or use mode `mcp`.
- One recording folder per run; ended runs' recordings stay with the log directory until you delete it.
