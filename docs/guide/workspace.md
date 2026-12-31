# Workspaces, logins and kits

[Deutsch](de/workspace.md) · [Guide index](README.md) · [README](../../README.md)

What the agent sees (mounts), how it logs in, and the kits, memory and plugins it gets.

**Contents of this page**

- [Workspaces and mounts](#workspaces-and-mounts)
  - [What the agent is told: INTRO.md](#what-the-agent-is-told-intromd)
  - [Checkpoints: undo what an agent did](#checkpoints-undo-what-an-agent-did)
  - [Hiding files from the agent](#hiding-files-from-the-agent)
- [Authentication and state](#authentication-and-state)
  - [Login store for sandboxes](#login-store-for-sandboxes)
  - [Logins of sessions: from a session into the login store, or a new start](#logins-of-sessions-from-a-session-into-the-login-store-or-a-new-start)
  - [Logins inside a sandbox: device codes and the one relayed callback](#logins-inside-a-sandbox-device-codes-and-the-one-relayed-callback)
- [Kits, project memory and plugins](#kits-project-memory-and-plugins)
  - [Third-party skills: built-in kits for every agent](#third-party-skills-built-in-kits-for-every-agent)
  - [Managing kits: `sandbox-ai kits`](#managing-kits-sandbox-ai-kits)
  - [The plugin marketplaces: `sandbox-ai plugins marketplaces`](#the-plugin-marketplaces-sandbox-ai-plugins-marketplaces)
  - [While a sandbox runs: `sandbox-ai kits attach`, `plugins attach`](#while-a-sandbox-runs-sandbox-ai-kits-attach-plugins-attach)
  - [From your agents: `sandbox-ai kits host-list`](#from-your-agents-sandbox-ai-kits-host-list)
  - [Hooks in kits](#hooks-in-kits)

**At a glance**

- **What the agent sees:** `--workspace PATH` appears at `/work`, writable unless `--workspace-ro`; further folders with `--mount`. You decide every path; a risky one is said, never refused ([Workspaces and mounts](#workspaces-and-mounts)).
- **Undo:** workspace checkpoints take back what an agent did ([Checkpoints](#checkpoints-undo-what-an-agent-did)); `--hide GLOB` keeps files such as `.env` from it ([Hiding files](#hiding-files-from-the-agent)).
- **Logins:** `sandbox-ai login claude` stores a login for sandboxes; sessions and a sandbox's own login are covered below ([Authentication and state](#authentication-and-state)).
- **Kits** bring skills, hooks, plugins and project memory to every agent; `sandbox-ai kits` manages them ([Kits](#kits-project-memory-and-plugins)).

## Workspaces and mounts

`--workspace PATH` appears at `/work`, the agent's working directory, writable unless `--workspace-ro`.

- Without `--workspace` the directory you start in is `/work`. If it holds a `.sandbox-ai.json`, it is `/work` in any case and `--workspace` adds further workspaces (see [Project configuration](sessions.md#project-configuration-and-wizard)). Every start prints which folder `/work` is.
- Relative paths resolve from the invocation directory; missing directories are created (an existing one gives a warning).
- `root:root` inside is expected: namespace UID 0 maps to your user. No `chmod 777` needed.

**You decide what a sandbox gets.** Every host path you choose is given, also where risky: `--workspace`, `--mount`, `--state-dir`, `--copy`, `--log-dir`, `--gui-vnc`, a workspace added during the run, an MCP server's folder (`mcp add --mount`, `--mcp-mount`), the project file you trusted, a preset of your own, the app's and web page's folder choices. It worked, so sandbox-ai says only the result; what the agent can do there, and that read-only (`--ro`, a `--mount` with `:ro`) is safer, is a note: always in `launcher.log`, on standard error only in debug mode (`sandbox-ai --debug ...`, `SANDBOX_AI_DEBUG=1`; the app's setting Debug mode, the web page's Debug mode). The same holds for every note of an action that worked (where to look, what was kept); errors, refusals, problems and questions are always shown.

| Path | What the agent can do |
|---|---|
| your HOME or `/` | change your shell start files, credentials and sandbox-ai's trust store: everything you can do here (read-only: it still reads all of it) |
| sandbox-ai's own folders (`~/.config/sandbox-ai`, `~/.local/share/sandbox-ai`, `~/.local/state/sandbox-ai`, `~/.cache/sandbox-ai`) | change sandbox-ai itself: approvals, network rules and policy, the trust store, its own run's records (read-only: read them, incl. request logs with bodies, approvals, logins) |
| sandbox-ai's own launcher (a checkout, a venv, the package it runs from), writable | change the code that runs on your host as you |
| the temporary directory, `XDG_RUNTIME_DIR`, a folder of your sockets or a tree with a live socket, a socket itself (`/var/run/docker.sock`) | connect to what listens there and act as you, even through a read-only mount |
| `/proc`, `/sys`, `/dev` or a kernel file system (a chroot's `proc`) | get the host's processes, devices or control files. If Podman or Bubblewrap cannot bind it, the start fails with the engine's message and says which tree: the one refusal left, because it cannot be done (a device node itself: `--device`) |
| a file the launcher reads or writes inside a workspace, rw mount or `--state-dir` (trust store, your rules, `--privacy-rules`, a kit, the login store, a token file) | change what the launcher reads; a link it puts there could make the launcher act on another file of yours |
| `~/.config`, `~/.ssh`, `~/.gnupg`, a directory on your `PATH`, other private locations | as before |

**What stays refused** is what you did not choose: a link a sandbox may have planted.

- sandbox-ai records every tree a sandbox could write (`~/.local/state/sandbox-ai/exposed.json`). A workspace, mount, `--state-dir`, `--log-dir` or a file the launcher reads whose path passes a symlink inside such a tree is refused (an agent may have planted it to get another directory mounted or file read): give the real path.
- Remembered approvals in a tree the agent can write are not read for that start. A preset passed on to you (a team's directory, an imported file) still may not mount or copy a private location it names itself.
- Your own links elsewhere (`~/src -> /data/src`) are fine.
- A workspace may contain a directory on your `PATH` only if it is the project's own `.venv/bin`, `venv/bin`, `node_modules/.bin` or `$VIRTUAL_ENV/bin`. That is convenience, not protection (the agent can put a `git` there that your shell runs next): sandbox-ai warns after the run when programs there were added or changed.
- A workspace's `.git/hooks` and `.git/config` run code when you use git on the host: review them after a run.

**Several workspaces.** Repeat `--workspace` or separate entries with commas.

- The **first entry is `/work`** (unless the directory you start in is a project). Each further one appears at `/workspaces/<directory name>` (`-2`, `-3` … for repeated names), so no mount points appear inside the main repository on the host.
- Duplicate or nested workspaces are rejected; `--workspace-ro` applies to all.
- Claude Code edits outside its working directory only after approval: pass `-- --add-dir /workspaces/<name>` or use `--dangerously-skip-permissions`.

```bash
./sandbox-ai claude --workspace "$HOME/src/app,$HOME/src/shared-lib" --workspace "$HOME/notes"
#   /work = app, /workspaces/shared-lib, /workspaces/notes
```

**A workspace added while the sandbox runs.** `sandbox-ai workspace add [RUN] DIR [--ro] [--name NAME]` mounts DIR at `/workspaces/<name>` without a restart; `workspace list` shows the run's workspaces; `workspace remove [RUN] DIR|NAME` takes an added one away (a session browser that has the folder mounted is made again without it, its tabs closed - said in one line).

- **Checks:** DIR gets the checks of `--workspace` at a start. Given with a warning: HOME, the temporary or run directory, sandbox-ai's own folders, a private location, a file the launcher reads inside it, a directory that holds one of your PATH directories (a `.venv/bin`; nothing checks those after the run, a start does). Refused: a link a sandbox may have planted, an overlap with the run's workspaces, mounts and HOME, the administrator's policy.
- **Read-only** with `--ro` and whenever `--workspace-ro` or the security mode keeps further workspaces read-only.
- **How:** nothing runs in the sandbox for it. A helper of your user checks that the directory it opened is the one that was checked (device and inode, so a swapped-in symlink mounts nothing), enters the sandbox's user namespace and mounts a clone in each of its mount namespaces (the agent's under Firejail included; Linux 5.2+, read-only 5.12+), never into a namespace the agent made itself.
- **`remove`** freezes the sandbox for a moment (where its cgroup is its own), refuses while a process there works in it or has a file open or mapped there, refuses while the agent holds a copy in a user and mount namespace of its own (`unshare`) that the mount tables show, and unmounts strictly: the kernel refuses too while a process in the sandbox's namespaces still holds the tree. `--force` detaches it anyway (on a terminal the refusal asks it once, No first); what is still open stays usable (also for writing) until closed. A copy the agent detached and keeps only through an open descriptor shows in no table: only a restart takes a workspace away for sure.
- **In a session:** the workspace is kept in its options, so `sandbox-ai resume NAME --restart` starts with it at the same place. One added with `--ro` is not kept (it would come back writable), unless the run keeps every further workspace read-only.
- The file log (`--log-dir`) watches it from then on; since 0.1.78 the push check takes its commits with the run's rules and its project's own (a note in debug mode; where it cannot, the command says so and pushes to a public remote stay refused); the privacy check after the run looks at it too.
- Runs started by 0.1.75 or older: restart them with `resume NAME --restart --workspace DIR`.

**RUN** is the name `sandbox-ai list` (`ps`) shows, also after a `rename`, or the run id; this holds for every command that changes a running sandbox (`workspace`, `net`, `limits`, `devices`, `approvals history`, `canaries resume`).

- A name that does not run says what it is and what to do: `claude-axross-de39 is stopped: start it with the folder: sandbox-ai resume claude-axross-de39 --workspace DIR` (for `net allow`, `limits` and `devices`: start it first, then change it); `no start named X; running: ...` lists the running ones by the names `list` shows (a run id in parentheses only where two share a name).
- For a **stopped** kept start, `workspace add NAME DIR [--name AS]` keeps DIR for its next start (as `resume NAME --workspace DIR` would; nothing is mounted now, the next `sandbox-ai resume NAME` mounts it with the checks of a start). `workspace remove NAME DIR|AS` takes it out again. A file or `--ro` waits for a running start.

**`--name NAME`** puts it at `/workspaces/NAME` instead of its directory's name (1-64 letters, digits, `_`, `.`, `-`, starting with a letter or digit; refused when a workspace of the run holds that name, or a workspace the session keeps gets it back at a restart). A session keeps the name (`--workspace DIR --workspace-name NAME=DIR` in its options).

**A single regular file as DIR:**

- It gets the same checks (the file and the folders it lies in: a private location with a warning, sandbox-ai's own folders too). A socket, FIFO or device is never taken.
- It is mounted on an empty file the helper makes at `/workspaces/NAME` (the kernel mounts a file only on a file).
- It lasts for the run: a start takes no file as a workspace, so it is not kept for the session, and the file log, push check and privacy check after the run look at directories only.
- An editor that saves by writing a new file and renaming it over the old one changes the name on the host, not the mounted file: the sandbox keeps the file it was given (add it again).
- `workspace list --json` gives each workspace's `kind` (`dir` or `file`) and, for an added one, whether it was `named`.

```bash
sandbox-ai workspace add claude-1a2b3c4d ~/src/shared-lib --ro
#   added /home/me/src/shared-lib to claude-1a2b3c4d at /workspaces/shared-lib (ro)
sandbox-ai workspace add claude-1a2b3c4d ~/data/2026 --name data
sandbox-ai workspace add claude-1a2b3c4d ~/notes/todo.md --ro
#   added the file /home/me/notes/todo.md to claude-1a2b3c4d at /workspaces/todo.md (ro)
sandbox-ai workspace remove claude-1a2b3c4d shared-lib
```

**Extra mounts:** `--mount SOURCE:DESTINATION:ro|rw`, repeatable.

- Sources must exist; destinations must lie under `/work`, `/mnt` or `/opt`. Commas are rejected.
- A device file cannot be used through a mount (the engines mount with `nodev`): give it with `--device` ([Hardware](environment.md#hardware-devices-and-gpus)).
- A socket file is mounted with a warning (whoever connects gets what runs behind it), and so is a directory with live sockets: mount only what the agent needs.

**Folders of another machine (sshfs).** A workspace, a mount or a folder added during the run may be a folder of another machine:

- `--workspace sshfs://[USER@]HOST[:PORT]/PATH`
- `--mount sshfs://[USER@]HOST[:PORT]/PATH:DEST:ro|rw`
- `sandbox-ai workspace add [RUN] sshfs://... [--ro] [--name NAME]`

PATH is absolute on that machine; `/~/DIR` is a folder in its HOME; without a PATH its HOME is mounted. HOST is an SSH destination as for `ssh` (your `~/.ssh/config` with aliases, `User`, `Port`, `IdentityFile`, `ProxyJump`, and your ssh-agent's keys). A HOST without `USER@` and `:PORT` that names a host of `sandbox-ai hosts` is reached as that host is (its user, port, `--identity` and sandbox-ai's known_hosts).

- sandbox-ai runs `sshfs` on this host as you (never in the sandbox), mounts the folder in its own state folder (`~/.local/state/sandbox-ai/remote/RUN/N/NAME`, only yours) and gives the sandbox that folder exactly as a local workspace or mount: every check and warning, read-only (`:ro`, `--ro`, `--workspace-ro`, the security mode) and the workspace push check apply.
- The agent never gets `/dev/fuse`, an SSH key, the SSH agent or the connection, only the files. Their traffic goes from this host over SSH, not through the sandbox's proxy.
- **Writable, the agent changes and deletes files on that machine** (the start says so); read-only is safer.
- The host key is always checked (never `StrictHostKeyChecking=no`; a host of `sandbox-ai hosts` learns its first key as `sandbox-ai hosts` does).
- **Passwords:** in a terminal ssh may ask for a password or passphrase. A session's start in a terminal opens the connection there first (its supervisor runs in the background, never asks, and reuses that connection for two minutes). A start of the app, web interface or a script uses keys only and says what to do when the login fails.
- **Unmounting:** when the run ends (after its pod; also what `workspace add` mounted, and by `workspace remove`). A kept start keeps the source and mounts it again on `sandbox-ai resume`. When a killed launcher's sandbox runs on, the folder stays mounted until the run has ended (`sandbox-ai stop`); `sandbox-ai gc` unmounts what ended runs left. Nothing below that folder is ever deleted recursively.
- Without `sshfs` the start and `sandbox-ai doctor` say how to install it (Debian/Ubuntu `apt install sshfs`, Fedora `dnf install fuse-sshfs`, Arch `pacman -S sshfs`).
- **macOS:** the Mac's sshfs (macFUSE or FUSE-T) mounts it in your HOME, which podman machine shares with its VM; whether the VM's file sharing passes a FUSE mount through depends on that provider (no data yet: no live check step covers it).
- **App:** **Other machine…** in Add workspace, **sshfs…** beside the Board's project folder and extra folder. The web interface's folder field takes `sshfs://...` too.

```bash
sandbox-ai claude --workspace sshfs://dev@build1/srv/project
sandbox-ai claude --mount sshfs://build1/~/datasets:/mnt/data:ro
sandbox-ai workspace add claude-1a2b3c4d sshfs://dev@build1:2222/srv/shared --ro
sandbox-ai workspace remove claude-1a2b3c4d sshfs://dev@build1:2222/srv/shared
```

**NFS and SMB.** `nfs://SERVER[:PORT]/EXPORT[/PATH]` and `smb://[[DOMAIN;]USER@]SERVER[:PORT]/SHARE[/PATH][?secret=NAME]` work in the same places (`--workspace`, `--mount ...:DEST:ro|rw`, `workspace add`; quote a source with `;` or `?` in a shell).

| Protocol | How it is mounted |
|---|---|
| NFS | Without root by `fuse-nfs` when installed (or `?mount=fuse`); else, or with `?mount=sudo`, by the kernel client through `sudo mount -t nfs` (`nosuid,nodev`, `ro` for read-only, `port=`, `?vers=3\|4\|4.1\|4.2`). Soft: a gone server makes a call fail after 15 s x 3 instead of hanging launcher, supervisor and app (`soft,timeo=150,retrans=3`; `?hard=1` for a hard mount, NFS's own default). |
| SMB | By the kernel client through `sudo mount -t cifs` with your user's uid and gid. The password comes from the sandbox-ai secret `?secret=NAME` names (`sandbox-ai secrets set NAME`), written for the mount into a file only you can read in sandbox-ai's remote folder and removed right after: never on a command line, never in the sandbox. Without a secret: mounted as guest. |

- sudo asks for your password in the terminal of a foreground start (`--no-tmux`). A session's supervisor and the app run `sudo -n`, which never asks: there it needs a sudoers rule letting your user run `mount` and `umount` without a password (or `fuse-nfs` for NFS), else the start says so.
- Unmounted the same way (`sudo umount`). `sandbox-ai doctor` names what mounts NFS and SMB here. On macOS only sshfs is supported so far.

```bash
sandbox-ai claude --no-tmux --mount 'nfs://nas/export/datasets?vers=4.2:/mnt/data:ro'
printf '%s' 'the password' | sandbox-ai secrets set NAS_PW
sandbox-ai claude --no-tmux --workspace 'smb://CORP;alice@nas/projects/web?secret=NAS_PW'
```

**Trust dialogs.** Claude and Codex ask on their first start in a directory whether you trust it. You chose the workspaces, so sandbox-ai marks `/work` and every `/workspaces/NAME` as trusted in the sandbox HOME (`hasTrustDialogAccepted` in `~/.claude.json`, `trust_level = "trusted"` in `~/.codex/config.toml`); a decision already stored there is kept.

<a id="what-the-agent-is-told-intromd"></a>
### What the agent is told: INTRO.md

An agent cannot use what it does not know it has. Every start writes `/sandbox/session/INTRO.md` (read-only in the sandbox): each folder, toolchain, MCP server, service and device of the run, with where it is in the sandbox and how to use it. For a toolchain: its commands and whether its registries are open or closed (and why: the security mode, `--toolchain-offline`, offline). It names sandbox paths only: no host path, no secret, no variable.

The agent reads one line at its start that names the file, where its harness reads instructions, never in a file of your repository:

| Agent | Where the line is |
|---|---|
| Claude Code | managed `/etc/claude-code/CLAUDE.md` |
| Codex | `-c developer_instructions` (joined after your own `developer_instructions` of `config.toml`) |
| OpenCode, OpenCode 2 | `instructions` |
| Qwen Code | `--append-system-prompt` |
| DSH | system prompt |
| Goose | Top Of Mind file |
| Hermes | a skill loaded in every session |
| OpenHands | system message suffix |
| Pi | a section of its system prompt |
| oh-my-pi | a section of its system prompt |
| Mistral Vibe | a skill (`sandbox-ai-run`) beside the kits' |
| ZCode | a skill (`sandbox-ai-run`) beside the kits' |
| nanobot | an always-loaded skill |
| Letta Code | a mod of sandbox-ai's |

With a VPN or Tor the [network note](network.md#using-tor) comes first, the line after it.

The file is written again when something is added or removed while the sandbox runs: `sandbox-ai toolchain attach|detach`, `mcp attach|detach --live`, `devices add|remove`, `workspace add|remove` (each says so).

```bash
sandbox-ai claude --toolchain go --mount ~/data:/mnt/data:ro --dry-run   # "intro": the file's text, where the agent reads the line
sandbox-ai claude --no-intro                 # this start without it
sandbox-ai defaults set agent_intro false    # no start tells its agent; --intro turns it on for one
SANDBOX_AI_INTRO=0 sandbox-ai claude         # the same for one environment (a script, a CI job)
```

- `--intro` and `--no-intro` win over `SANDBOX_AI_INTRO` (`0` or `1`), which wins over `agent_intro` in your defaults.
- On the Board the Agent part has the check box *Tell the agent what its sandbox has* (on); Settings > New projects turns the default off for every start.

<a id="checkpoints-undo-what-an-agent-did"></a>
### Checkpoints: undo what an agent did

When a start begins, sandbox-ai checkpoints its writable workspaces on the host, before the agent can write: the checkpoint runs while the start prepares everything else (image checks, MCP servers, proxy, kits) and finishes before the agent runs, so no agent write can slip in. `sandbox-ai checkpoint restore NAME` puts back everything as it was when NAME's last start began: every file, folder, symbolic link, permission and the project's own `.git` (a `git reset --hard`, `git clean -fdx` or `rm -rf` of the agent is undone like any other change).

```bash
sandbox-ai checkpoint restore web --dry-run    # what would change: M changed, A added, D deleted
sandbox-ai checkpoint restore web              # the same, asked, then put back
sandbox-ai checkpoint web --label "before the refactoring"   # one more, now (also while it runs)
sandbox-ai checkpoint list web                 # the checkpoints of web, newest first
sandbox-ai checkpoint diff ID                  # what changed since one (or `diff ID ID2`)
sandbox-ai checkpoint restore ID --path src/app.py    # only that file (or folder)
sandbox-ai checkpoint show ID [--files]        # when, why, its folders and sizes
sandbox-ai checkpoint delete ID [--yes]
```

- A restore shows what it changes and asks (`--yes` where nothing can ask; `--dry-run` only shows). Before writing it checkpoints the state now, so a restore can be undone with the id it names.
- `--path P` restores only P (relative to `/work`, or `/work/...`, `/workspaces/NAME/...`, or the host path; repeatable).
- A start that runs while you restore gets a note: pause it first (`sandbox-ai pause NAME`).

| Start option | Effect |
|---|---|
| `--no-checkpoint` | none at this start |
| `--checkpoint-every MINUTES` | one every so many minutes while it runs (only when something changed) |
| `--checkpoint-mounts` | includes the rw `--mount` folders |

| Default (`sandbox-ai defaults set KEY VALUE`) | Meaning |
|---|---|
| `checkpoint_start` | true |
| `checkpoint_every` | 0: none |
| `checkpoint_mounts` | false |
| `checkpoint_exclude` | names or relative paths never checkpointed nor touched by a restore; default `node_modules`, `.venv`, `target`, `__pycache__` and other build caches |
| `checkpoint_days`, `checkpoint_count`, `checkpoint_gb` | limits per project: 30 days, 50 checkpoints (periodic ones go first), 10 GiB of content |

- Limits are applied after every new checkpoint and by `sandbox-ai gc`; the newest checkpoint of a project always stays. `sandbox-ai gc --usage` shows the stores' size.
- A checkpoint never fills the disk: it stops before less than a 100th of the disk (1 to 4 GiB) is free, says so, and removes what it wrote at once (the start goes on without it; a folder whose first checkpoint cannot fit is said before anything is copied). One ended mid-way leaves nothing behind.

**How they are kept**

- One store per project (its main workspace) in `~/.local/state/sandbox-ai/checkpoints/`: sandbox-ai's own state, which no sandbox gets, so an agent can neither read, change nor delete a checkpoint.
- Each file's content is kept once (by SHA-256), however many checkpoints and folders hold it; a file unchanged since the last checkpoint (same size, mtime, ctime, inode) is not read again.
- Large files are cloned where the file system can (reflinks on btrfs and XFS, clonefile on APFS), else copied; never a hard link into a workspace.
- Symbolic links are kept as links and never followed (also not on the way to a file). A restore writes only inside the folder it restores: every folder on the way is opened without following a link (a link the agent put where a folder was is replaced by the folder), each file is written beside its place and renamed onto it, its content checked against its digest first.
- **Not kept:** owners, extended attributes, hard links between files (restored as separate files), sockets, FIFOs and devices (named as skipped), folders of another file system inside a workspace (named as skipped), remote folders (sshfs, NFS, SMB).
- **Measured** on ext4 with 1 GB in 100,000 files: first checkpoint 7 s (every file copied once), next ones 1.4 s, full restore 5 s. A start waits only for what is left when it is ready to run its agent.
- Remote hosts: `sandbox-ai hosts run HOST checkpoint ...`; the app and web interface offer Checkpoints… for the starts of every host.

### Hiding files from the agent

`--hide GLOB` keeps files of the workspaces out of the agent's sight, such as a `.env` an agent would read and send to its model. At the start every workspace is searched for what the globs match, and an empty read-only file (or folder) is mounted over each match, after the workspace itself (Podman and Bubblewrap the same way). The agent reads an empty file and cannot write it; the host file is untouched.

```bash
sandbox-ai claude --hide .env --hide '.env.*' --hide '*.pem' --hide 'config/secrets/**'
sandbox-ai claude --hide .env --dry-run    # "hidden": what would be hidden now
```

- A glob without `/` matches a name anywhere (`.env`, `*.pem`, `id_*`); one with `/` a path from the workspace's top (`**` across folders). `node_modules` and `.git` are not searched.
- The project file's `"options"` and the Board take it too. The wizard and the Board suggest `.env`, `.env.*`, `*.pem`, `*.key`, `id_rsa`, `id_ed25519`, `id_ecdsa`, `credentials*.json`, `.npmrc`, `.pypirc`, `.netrc`, `.git-credentials`.
- **Limits, said at the start:** a file made after the start is not hidden; a symlink is never followed, so a matching link is named, not hidden; a hidden file Git tracks is still in the repository's objects (`git show HEAD:.env`), which is named too; the agent's tests see the empty file.
- **The agent moves a hidden file's folder** (into `node_modules`, under another name): every hidden file is remembered by device and inode in sandbox-ai's host state (never in a workspace); the next start (also `resume --restart`) looks for each one no longer at its place in every folder and hides it where it lies, as long as its first path still matches a `--hide` (drop the `--hide` and it is let go). It says what it hid again. Where that is impossible (a comma or line break in the new path, the search's limits hit before it was found) the start is refused, with the way out: rename it back, or drop the `--hide`.
- **A directory added during the run** (`sandbox-ai workspace add`) gets the same: the run's globs are searched there and blanks put over the matches before the sandbox sees the folder (the add's helper mounts it in a mount namespace of its own first); `workspace remove` takes them out with it. A single file added that a glob matches is added, with a warning (you chose it).
- The run's canary `.env` (`--canaries workspace`) is planted after the search, so it is never hidden. `builtin:secret-files` (see [Rulesets](approvals.md#rulesets)) asks before the agent reads such files instead.

## Authentication and state

Without an auth option the agent's existing credential files are copied privately (mode `0600`) into the sandbox HOME whenever it has no login yet (a new start's HOME always; a kept start, `--state-dir` or returning session keeps its own). Missing files do not stop the start.

- The source is the [login store](#login-store-for-sandboxes) if it holds a login for the agent, otherwise the host files below.
- Every copy is reported on stderr with source and target, never contents; `--dry-run` lists planned copies under `auth_copies`.

| Agent | Host source | Sandbox target |
|---|---|---|
| Codex | `~/.codex/auth.json` (`CODEX_HOME`) | `/root/.codex/auth.json` |
| Claude | `~/.claude/.credentials.json` (`CLAUDE_CONFIG_DIR`) | `/root/.claude/.credentials.json` |
| Claude metadata | `~/.claude.json` (account part only) | `/root/.claude.json` |
| OpenCode | `~/.local/share/opencode/auth.json` (`XDG_DATA_HOME`) | `/root/.local/share/opencode/auth.json` |
| Hermes | `~/.hermes/auth.json` (`HERMES_HOME`) | `/root/.hermes/auth.json` |
| DSH | `~/.dsh/.credentials.yaml` (`DSH_HOME`) | `/root/.dsh/.credentials.yaml` |
| Qwen Code | `~/.qwen/oauth_creds.json` (`QWEN_HOME`) | `/root/.qwen/oauth_creds.json` |
| Pi | `~/.pi/agent/auth.json` (`PI_CODING_AGENT_DIR`) | `/root/.pi/agent/auth.json` |

OpenCode 2, Goose, OpenHands, nanobot and Letta Code have no login sandbox-ai takes in: nothing of the host's is copied for them (`--copy-auth` is refused); give them a key (`--api-key`) or a model server (`--llm`).

| Option | Effect |
|---|---|
| `-ca`, `--copy-auth` | Require the copy; a missing primary file is an error. A login already in a reused sandbox HOME is kept. |
| `-na`, `--no-auth` | Copy nothing. |
| `-af`, `--auth-file FILE` | Copy this file to the agent's auth target. |
| `-as`, `--auth-from-session NAME` | Copy the login of the session NAME (same agent) into the sandbox; see [logins of sessions](#logins-of-sessions-from-a-session-into-the-login-store-or-a-new-start). |
| `-st`, `--auth-setup-token` | Claude Code: log in with the setup token kept by `sandbox-ai login claude --setup-token`; see [Claude setup token](#claude-setup-token-claude-setup-token). |
| `-ic`, `--import-codex-auth FILE` | OpenCode only: convert Codex ChatGPT OAuth into an OpenCode login. |
| `-cp`, `--copy SRC:DEST` | Copy any file to `DEST` relative to the sandbox HOME. |
| `-S`, `--state-dir DIR` | Persistent sandbox HOME (owned by you, mode `0700`, outside the workspace); one run at a time (locked). |

- OS keyrings are not exported: an agent that keeps its login only in a keyring needs a file-based login first.
- Of Claude's `.credentials.json` only the `claudeAiOauth` login crosses, not the OAuth tokens of your MCP servers.
- Host files are read only if they lie outside every workspace, rw mount and `--state-dir` (`CODEX_HOME`, `CLAUDE_CONFIG_DIR`, `XDG_DATA_HOME` included).

**Claude login.** The launcher also prints how long the copied access token is valid. An expired access token is no reason to log in again: Claude refreshes it with the refresh token at its first request. Its token endpoint (`platform.claude.com`, `console.anthropic.com` for older versions) is one of Claude's provider hosts, open in every security mode, so a sandbox left idle for hours refreshes too.

**Keeping the rotating refresh token in step.** Anthropic rotates OAuth refresh tokens: the side that refreshes last holds the only valid pair, which must reach every other holder before it refreshes with the used-up token. With automatic copying or `--copy-auth` the launcher keeps the sandbox's `.credentials.json` and its source (host or login store) in step **while the sandbox runs**: it looks at both files every two seconds (`lstat` only) and, when one changed, compares them under a lock every sandbox-ai process on the host shares (`~/.local/state/sandbox-ai/claude-login.lock`):

| Situation | Result |
|---|---|
| The sandbox refreshed; the source still holds the login the two last shared | The new pair goes to the source at once (a sandbox started afterwards gets it, not the used-up one), but only if it belongs to the same account as the source's login (below). |
| The source holds another login (another sandbox's refresh, Claude on the host, a new `sandbox-ai login claude`); the sandbox has not refreshed since | It goes into the sandbox. Before refreshing, Claude rereads its credentials file and takes a newer pair from it instead of sending its used-up refresh token. |
| Both changed | The source wins. This compare-and-swap means a stale pair never replaces a newer one. |

**Same account only.** The credentials file names no account, so the launcher asks Anthropic, on the host and not from inside the sandbox, as Claude Code itself does (`GET https://api.anthropic.com/api/oauth/profile` with the access token, TLS verified, no redirect, five-second timeout), which account and organization the sandbox's new access token belongs to.

- The source's account comes from its own `~/.claude.json` (`oauthAccount`, read only; for the login store the store's), or, if that names none, from the same question with the source's access token while valid, at most once per run.
- Only when both are known and equal is the pair written back. A `/login` with another account inside the sandbox, or tokens an agent planted, stay in the sandbox, and the source keeps its own login: "the sandbox holds a Claude login of another account (or one that could not be checked): not written back to the host; the host keeps its own login".
- If Anthropic cannot be asked (network, rate limit), nothing is written back either; it is asked again at the next change (at most once a minute) and once more at the end of the run. Tokens never appear in these notes.

**Details of the write-back**

- What happened is reported after the run (the agent's terminal is busy during it); the same comparison runs once more at the end. Before the start the source's login replaces the one in a reused state directory.
- Only a pair newer than the source's goes back, and only if the source had a login when the run started. Only the login counts, not the whole file: Claude on the host rewrites the file for other reasons (MCP OAuth tokens), and refusing the write-back then would leave the host with a refresh token the sandbox already used up ("Login expired" at the next start).
- If a run with a persistent HOME (`--state-dir`, sessions) was killed before writing back, the next start notices from a private record of token digests (`~/.local/state/sandbox-ai/login-sync.json`, no tokens) and writes the newer pair back first. A run that did not share the login (`--no-auth`, another account) clears that record.
- Only typed token fields (`accessToken`, `refreshToken`, `expiresAt`, `refreshTokenExpiresAt`) cross back, atomically with mode `0600`, and only from a regular file of bounded size that is not a symlink, with an expiry no more than 31 days ahead. Symlinks planted in a reused sandbox HOME are refused. While the agent runs, the sandbox file is read and replaced through directory descriptors without following any link (the agent can change its HOME at any moment).
- Tokens are never printed or logged; the lock and `login-sync.json` hold none. A failed write-back is reported but never changes the agent's exit status.
- `--no-auth` or `--auth-file` keep the host file untouched. Other agents' host files are never written.
- **Residual risks:** two holders of one login that refresh within the same two seconds still race for its refresh token; a compromised agent that refreshes the login itself could pair the new access token of the right account with a refresh token of another account (Anthropic offers no way to check a refresh token without using it up), and the source would switch to that account at its next refresh; a refresh Anthropic cannot be asked about is not written back, and the source then holds a used-up refresh token.

**Before the start** the launcher checks the login the sandbox will get. If it is missing it says so (`sandbox-ai login AGENT`); if Claude's refresh token has expired, it asks in a terminal whether to log in now inside a sandbox, keeping that login in the login store for all later sandboxes. The desktop app asks before a start on any host: *Log in now* runs `sandbox-ai login AGENT` there in a terminal and the start goes on when it ends with a login; *Start without a login* starts as it is.

**Codex without a login signs in first.** An interactive Codex start whose sandbox has no login (none in the login store or on the host, none in its kept HOME) and for which nothing else is configured (no `--no-auth`, `--auth-file`, `--copy-auth`, `--auth-from-session`, `--llm`, `--api-key`, no `OPENAI_API_KEY` in its environment, not `--offline`) runs Codex's device sign-in in its terminal first: the page (`https://auth.openai.com/codex/device`) and a one-time code. Ctrl-C leaves it out (Codex then shows its own sign-in menu). That login stays in the start's HOME; `sandbox-ai login codex` on the host keeps one for every Codex sandbox.

### Login store for sandboxes

Host and sandboxes that share one login also share its rotating refresh token: whichever refreshes second with the same token is logged out. For Claude the launcher passes each refresh on while sandboxes run (above); Codex and OpenCode logins are written back only when a run ends - a refreshed Codex login only when its id_token (and an access token that is a JWT) carries OpenAI's signature (checked on the host against OpenAI's published keys, kept for a few hours; never from the sandbox) and names the stored account and user, and a changed refresh token comes with a newer signed token. A refresh token that is not the stored one is redeemed once on the host, at the token endpoint Codex itself uses (TLS verified, bounded time and size): the login is taken back only when the answer's id_token verifies (signature, issuer, audience, expiry) and names the stored account and user, and the answer's fresh tokens - not the agent's - go into the store and into the sandbox's own `~/.codex/auth.json` (or the kept HOME of the session), so its login keeps working; another account's refresh token, a refusal or an issuer that cannot be reached keeps the stored login, one line says so, and the run does not fail. `sandbox-ai login AGENT` gives the sandboxes a login of their own:

```bash
sandbox-ai login claude            # runs `claude auth login` inside a sandbox; open the link it shows
sandbox-ai login codex             # `codex login --device-auth` (no localhost callback needed)
sandbox-ai login opencode          # `opencode auth login`, with the frontier hosts allowed
sandbox-ai login claude -- auth login --console   # other login arguments after --
sandbox-ai login                   # every login of every agent in one table (= login --status)
sandbox-ai login --status claude   # only Claude's
sandbox-ai login --status --host nas      # those of a host of sandbox-ai hosts
sandbox-ai login --status --all-hosts     # this computer's and every host's, asked at once (a HOST column)
sandbox-ai login claude --logout   # forget it; sandboxes use the host's login again
sandbox-ai login claude --name work       # a second account beside it, kept as the login "work"
sandbox-ai claude --login work            # a start with that login (-lg; "login": "work" in .sandbox-ai.json)
sandbox-ai login give web claude --name work   # give it to the session web (its later starts keep it)
sandbox-ai login --status --json   # the same for programs (the desktop app reads it before a start)
```

**Every login at a glance.** `sandbox-ai login` (or `login --status [AGENT]`) lists, one row each: the central login, this computer's own, the Claude setup token, secrets and variables of your environment that hold an agent's key or token, and the login in the HOME of each running or kept session. Columns: where it lives, the account as its file says, the kind, how long it lasts (`5.0 h, renew 27 d`), its fingerprint (never a token) and its use:

- `in use: new starts` - what a new start without login options gets (the central login, else this computer's); a session's own: `in use: this session`.
- `shadowed` - there, but something else wins: this computer's login beside a central one; a Claude session's login file beside a token or key it got (Claude Code's order: a cloud provider switched on - `CLAUDE_CODE_USE_BEDROCK`, `_VERTEX`, `_FOUNDRY` -, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, an `apiKeyHelper`, `CLAUDE_CODE_OAUTH_TOKEN`, then `~/.claude/.credentials.json`).
- `on request` - used only by a start that names it (`--auth-setup-token`, `--secret-env CLAUDE_CODE_OAUTH_TOKEN=NAME`, `--api-key ...=NAME`, `--env NAME`), and then it wins over the login file.
- A token or key in a session's HOME wins over its login file too (`CLAUDE_CODE_OAUTH_TOKEN`, `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` or a cloud provider's `CLAUDE_CODE_USE_*` switched on in `~/.claude/settings.json` "env", `~/.claude.json` or an rc file - `=0` is off -, an `apiKeyHelper` in `~/.claude/settings.json`), and so does one in its project's `/work/.claude/settings.json` or `settings.local.json` (all but `CLAUDE_CODE_OAUTH_TOKEN`, which Claude Code takes not from there; `~/.claude/settings.local.json` it does not read): the row says which and where, in Claude Code's order (cloud provider, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, `apiKeyHelper`, `CLAUDE_CODE_OAUTH_TOKEN`), a real token also as `a real token, readable by the agent`. `sandbox-ai login give RUN --unshadow` takes only that key out (asked) - the rest of the file, its mode, and the rest of an rc file's line stay - and restarts the agent; `login give` offers the same.
- One given to a running Claude session with `sandbox-ai secrets give RUN SECRET --env --as CLAUDE_CODE_OAUTH_TOKEN` (or `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`) wins too - its new shells and a Claude Code started again in one have it: the row says `CLAUDE_CODE_OAUTH_TOKEN of secrets give --env`; `login give RUN claude` (or `--unshadow`) revokes it and empties it in the session's managed settings.
- A token its project file gives at each start (`--secret-env CLAUDE_CODE_OAUTH_TOKEN=NAME`, kept by `secrets give ... --keep`) wins as well: `login give` takes it from the running Claude Code and names the file to take it out of. A start with `--llm` uses that model server, never a login: `login give` offers its start without `--llm` (`resume RUN --restart --drop-option llm`).
- A login given to a running session (`login give RUN`) is that session's from then on: what it refreshes goes back into the login given (the central one, or the named one), never over this computer's own login or the start's earlier one; another session's login (`--from-session`) is refreshed in it alone.
- Claude's `/status` with a token (`CLAUDE_CODE_OAUTH_TOKEN`, a setup token) shows `Managed settings (remote): fetch failed (403)` and `Organization policy: Couldn't refresh (403)`: such a token is for inference only (scope `user:inference`), Anthropic refuses it those two lookups. Not the connection proxy.
- Named logins: `sandbox-ai login AGENT --name NAME` keeps another account of the agent beside the unnamed one (`default`), in its own store; `--logout --name NAME` forgets it alone. A start uses it with `--login NAME` (or `"login": "NAME"` in the project file or `sandbox-ai defaults set login NAME`; per agent `{"claude": "work"}`); what it refreshes goes back into that login, never another. A start whose named login is not kept gets none (it is offered), never another account. Once one is kept, the table has a LOGIN column. An agent `--with` takes the login named for its agent (`{"claude": "work"}` in the project file or the defaults; a plain name is the lead's, as `--login`), a team member the one its start takes. `login give RUN AGENT` without `--name` gives the unnamed login and keeps `--login default` for its later starts when the project file or the defaults name another. A setup token can be kept under a name too (`login claude --setup-token --name NAME`, used with `--auth-setup-token --login NAME`). A session kept with a named login keeps its HOME's copy after `--logout --name NAME` (the logout names it).
- On a Mac, Claude Code's own login is in the Keychain: the row says `in the Keychain` - sandboxes cannot use it, `sandbox-ai login claude` gives them one. On a terminal too narrow for the table each login takes lines of its own. `session options NAME` warns when something in the session wins over its login.
- `--all-hosts` asks every host at once; one that does not answer is one red row with why, an older sandbox-ai there gets its update offered on a terminal (App: Credentials › Agent logins › Every login, *Every host*; web: Logins › *Every login on every host*).

**A device sign-in opens in your browser.** Codex's login is a device sign-in (so are Hermes' Nous Portal login and Qwen OAuth): the agent prints a page and a one-time code and waits until the code was entered there.

- On a terminal `sandbox-ai login codex` says both again on lines of their own (the code alone on its line) and, with a desktop here, opens the page after one key (`open it in your browser now? [Y/n]`, Enter is yes) through `$BROWSER` (one program, never a shell line), `xdg-open` or macOS's `open`.
- `SANDBOX_AI_LOGIN_BROWSER=open` opens it without the question, `=no` never. Over SSH (no display) nothing opens there: open the link on the machine you sit at.
- Only a device page of the agent's own provider hosts counts; a link anything else printed is never opened.
- **App:** the page opens by itself in the system browser and a small window shows the code, large, with *Copy the code*, the address and *Open again*; it closes when the terminal's sign-in ends well. The code comes from the terminal (of another host too), the browser is this computer's. Settings › *A device sign-in opens its page in* chooses the app's own login browser instead. A run behind Tor or a VPN never opens its page on this computer.
- A start's tab takes a device sign-in for the start's own only when the launcher said, on the host before the sandbox ran, that its agent has no login, and only at the beginning of its output: what a sandbox prints later is the agent's to choose, and a code shown beside the provider's real page would be someone else's sign-in (device codes are a common phishing target).

**How the store is made**

- The login runs in a sandbox with a fresh HOME, no copied credentials, no project configuration and the agent's provider hosts allowed; launcher options such as `--backend bwrap` or `--podman-url URL` are passed on.
- Afterwards only the login is taken from that HOME (for Claude the `claudeAiOauth` block and the account part of `.claude.json`), without following symlinks, and kept in `~/.local/share/sandbox-ai/auth/AGENT/` (directories `0700`, files `0600`).
- From then on every sandbox of that agent gets its login from there, and tokens a sandbox refreshes go back there; the host's own login is neither used nor changed.
- For Codex and OpenCode only the refreshed tokens of the stored account go back (Codex: `access_token`, `refresh_token`, `id_token` with the same `account_id`; OpenCode: OAuth tokens of providers already stored), never an API key, another account or a new provider. A store without the agent's structure is ignored.
- A persistent HOME (`--state-dir`, session) that still holds the login it got from the store takes over newer tokens another sandbox wrote back.
- A workspace that contains the store is given with a warning (the agent can change the login every later sandbox gets). Residual risk: sandboxes of one agent share the stored login, so an agent could replace it for later sandboxes.
- Two Codex or OpenCode sandboxes running at the same time still race for one refresh token; Claude sandboxes only when they refresh within the same two seconds.
- `sandbox-ai login --status` shows how long a Claude login can still be renewed, if Claude stored the provider's figure (`refreshTokenExpiresAt`).

### Logins of sessions: from a session into the login store, or a new start

A session that is logged in (typed in its terminal, or got from the host) holds that login in its HOME. sandbox-ai shows which login each session uses, takes one as the central login, or gives a new start the login of a session:

```bash
sandbox-ai login --status --sessions           # per running or kept session: where its login came from, the account
sandbox-ai login --status --sessions --json    #   as the file says, kind, expiry, last refresh, a fingerprint
sandbox-ai login claude --from-session web     # web's login as the central Claude login: its account shown, then asked
sandbox-ai login codex --from-session web --yes --replace   # without asking; replacing a login of another account
sandbox-ai login claude --from-session web --host box        # a session on a host of sandbox-ai hosts, its store there
sandbox-ai claude --auth-from-session web      # a new start with web's login (copied in)
```

**`--status --sessions`** lists every running or kept session of an agent the login store takes (Claude Code, Codex, OpenCode, Hermes, Qwen Code, Pi):

- where its login came from (the central login, this computer's own, a login file, `from session X`, none);
- the account as the file says (Claude: email and organization of `.claude.json`'s `oauthAccount` and the subscription type; Codex: the `account_id` and the email of the `id_token`'s claims, decoded but not verified);
- subscription or API key, when the access token expires, when the login was last refreshed.
- Never a token: a login is named by its fingerprint (first 8 hex characters of the SHA-256 of its tokens), so sessions sharing one can be seen to (one sharing the central login says so).

**`login AGENT --from-session NAME`** shows that account first and asks (`--yes` does not ask, `--dry-run` only shows).

- A central login of another account, or of one whose account cannot be told (an API key), is replaced only with `--replace`.
- `--expect FINGERPRINT` imports only the login that was shown (the app and the web interface pass it after their confirmation).
- Claude takes the `claudeAiOauth` block and the account part of `.claude.json` (each value of its type), as `sandbox-ai login` does.
- A session that still runs keeps its copy: when it refreshes there, the central copy can stop working (a note says so). A stopped Codex, OpenCode, Qwen Code or Pi session takes the central login's newer tokens at its next start.

**`sandbox-ai login give RUN [AGENT] [--from-session NAME]`** gives a login to a sandbox that runs already (RUN: its start's name or run id): the central login of its agent, or with `--from-session NAME` the one another session has in its HOME.

- It is put into RUN's HOME as a start puts it there: the same checked form, the same files, mode `0600`, written beside the file and renamed over it through directory descriptors, never through a link the agent could have made. Claude's credentials file keeps what else it holds (its MCP servers' OAuth tokens); its `~/.claude.json` is left to Claude.
- The login is shown first (its account as the file says, its fingerprint, what it replaces; a login of ANOTHER account is said so), then asked (`--yes` does not ask, `--dry-run` only shows, `--expect FINGERPRINT` gives only the login that was shown).
- Claude Code reads its login file again before its next request. Codex, OpenCode, Hermes, Qwen Code and Pi read theirs when they start, so the agent is started again inside the sandbox: asked, or `--restart` (`sandbox-ai kits restart-agent RUN`; the conversation continues); without it the note names that command.
- `--host HOST` does it on a host of `sandbox-ai hosts`, with that host's logins.
- No token is shown, logged or passed as an argument. The two then share the login (the rotating-token note above holds); the central store never takes another account from a sandbox.
- A stopped start (its HOME kept) takes the login at its next start: put into its kept HOME now (a setup token into its saved options).
- `--setup-token` (Claude) gives the central setup token instead; see [Claude setup token](#claude-setup-token-claude-setup-token).

```bash
sandbox-ai login give web                       # the central login of web's agent, shown, then asked
sandbox-ai login give api codex --from-session web --yes --restart   # web's login; codex started again inside api
sandbox-ai login give web --host box --dry-run  # on a host of sandbox-ai hosts: only shown
```

**`--auth-from-session NAME`** copies NAME's login into the new sandbox (a resumed start keeps the login in its HOME).

- Subscription logins rotate their refresh tokens: two sandboxes refreshing one login outside the login store can log each other out, so the start warns once and names the safer way (import it as the central login).
- At the end of the run the refreshed tokens go back into NAME's kept HOME only when NAME does not run then (stopped, HOME kept, under its session lock), NAME's login is still the one copied in, and the refreshed login is of the same account (Codex: same `account_id`; OpenCode and Pi: same providers and accounts; Qwen Code: same resource; Claude: Anthropic names the same account for both). A running or paused session's HOME is never written.
- A project file may not set `--auth-from-session` (a session is this machine's, not the project's).

### Claude setup token (`claude setup-token`)

`claude setup-token` makes a long-lived OAuth token (about a year, inference only: no Remote Control, no claude.ai connectors). Claude Code reads it from `CLAUDE_CODE_OAUTH_TOKEN`. sandbox-ai keeps one as a Claude login of its own and gives it through the connection proxy: the sandbox never holds it.

```bash
sandbox-ai login claude --setup-token                  # asked on the terminal (not shown); or on standard input
sandbox-ai login claude --setup-token --make           # none at hand: claude setup-token runs in a sandbox, its token kept
sandbox-ai login claude --setup-token --from-secret MY_TOKEN   # taken from a secret of sandbox-ai secrets
sandbox-ai login claude --setup-token --host box       # kept on a host of sandbox-ai hosts
sandbox-ai login claude --setup-token --logout         # forgotten
sandbox-ai claude --auth-setup-token                   # a new start that uses it
sandbox-ai login give web claude --setup-token         # a session uses it: running at once, stopped at its next start
sandbox-ai login give web                              # back to the central login file (Claude Code started again)
sandbox-ai login --status --sessions                   # which token or login file each session uses (fingerprints)
```

An API key of the Claude Console (`sk-ant-api...`) given instead is no setup token: on a terminal sandbox-ai offers to keep it as the secret `ANTHROPIC_KEY` (the next free `ANTHROPIC_KEY_N` where that name is taken), the app and the web interface with one button; a start then uses it with `--api-key api.anthropic.com=ANTHROPIC_API_KEY=ANTHROPIC_KEY`.

No token at hand: `--make` (or Enter alone at the question) runs `claude setup-token` in a sandbox on this terminal: sign in with the link it shows, and the token it prints is kept, never shown again. The app's **Claude setup token… › Make one now…** and the web's **Make one now…** run it in a terminal tab, also on a host.

**What Claude Code does** (checked with Claude Code 2.1.358 and its documentation):

- `CLAUDE_CODE_OAUTH_TOKEN` wins over the login file `~/.claude/.credentials.json`; only `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, an `apiKeyHelper` and the cloud providers come before it.
- So a token kept with `sandbox-ai secrets set` alone changes no session: it keeps the login it has until it is given the token (`login give`). A session given a token as `--secret-env CLAUDE_CODE_OAUTH_TOKEN=NAME` keeps that one: `--status --sessions` shows it by fingerprint, and another one than the central setup token is said so.
- Claude Code sends it as `Authorization: Bearer` (with the beta header `oauth-2025-04-20`) to `api.anthropic.com`. The sandbox gets a placeholder; the proxy puts the token in there, as for `--api-key`.
- It reads the variable from its settings while it runs: sandbox-ai sets it in the session's managed settings (`/etc/claude-code`, read-only to the agent), which win over its environment. A running Claude Code takes a token at its next request, no restart.
- Back to a login file the variable is made empty and Claude Code is started again (asked, or `--restart`; the conversation continues).

**Kept and given:**

- Kept in `~/.local/share/sandbox-ai/auth/claude-setup-token/` (folder `0700`, file `0600`), apart from `sandbox-ai login claude` (its `--logout` leaves the token). Never shown, logged or put on a command line; named by its fingerprint (first 8 hex characters of its SHA-256).
- An API key (`sk-ant-api...`) is refused with its own way (`--api-key api.anthropic.com=ANTHROPIC_API_KEY=NAME`).
- A start with `--auth-setup-token` while none is kept asks for it once (terminal; `--fix-only login:claude-setup-token`; the app's and the web's terminal) and goes on; `--from-secret NAME` of a secret not kept asks for that secret first.
- `--auth-setup-token` needs the connection proxy (no `--no-proxy`, no `--no-inspect api.anthropic.com`) and goes without `--llm`, an `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` (Claude Code would take those first) and a `CLAUDE_CODE_OAUTH_TOKEN` of its own.
- `login give RUN claude --setup-token` saves `--auth-setup-token` in the session's options and drops the options that gave it another token or an API key; giving a login file back drops `--auth-setup-token`.
- A session whose proxy cannot take the token while it runs (no proxy, a sandbox-ai older than 0.1.92) is started again with it, asked once (`sandbox-ai resume NAME --restart --auth-setup-token`).
- `resume NAME --secret-env VAR=SECRET` and `--api-key HOST=VAR=SECRET` add to the saved options as every other option of a rebirth.
- App: **Login…** on the right click of a Claude start's terminal tab and of its row on Sessions (what it uses now, then the central login, the setup token or another session's; shown, asked, the agent started again where needed). Credentials › Agent logins › **Claude setup token…** keeps or replaces it; for a new start, Board › HOME and login › Login from › **Claude setup token** (`--auth-setup-token`; none kept yet: it is asked for first). Web: **Login…** on a start's row, the **Claude setup token** card on Logins. The same for a host of `sandbox-ai hosts`.

**How a session's login file is read:** it was written by its agent, so without following a link (the HOME, every folder on the way and the file), regular files only, at most 1 MiB (`.claude.json` 64 MiB), checked with the same structure checks as `sandbox-ai login`; every value shown is one escaped line. Not taken: DSH, Goose, OpenHands, nanobot, Letta Code and OpenCode 2 (they have no login sandbox-ai keeps).

### Logins inside a sandbox: device codes and the one relayed callback

A login started *inside* a sandbox (typed in its terminal, or run by the agent) cannot use a browser callback to the sandbox's own loopback: the human's browser runs outside the pod, and its `127.0.0.1:1455` is not the pod's. So:

- `codex login` (without `--device-auth`, `--with-api-key` or `--with-access-token`) runs Codex's device-code login in a sandbox and says so in one line on stderr. `SANDBOX_AI_LOGIN_CALLBACK=1 codex login` keeps the browser login (its callback is relayed as below).
- `gh auth login` and Qwen OAuth are device logins already; OpenCode's `auth login` and Hermes pick a provider's device or "headless" method where it has one.

**The one relayed callback.** A login page the agent opens with `xdg-open` (a browser question, see approvals) whose URL sends the browser back to `http://127.0.0.1|localhost|[::1]:PORT/PATH` (a `redirect_uri`, `redirect_url` or `callback` parameter): the question says so, and when you allow it, sandbox-ai starts a one-shot catcher on the machine where the browser opens (the CLI and the app here; the app's *Open here* for another host's sandbox on the app's machine; the web interface for a browser on its own machine; for a browser on another machine the web interface asks for the address the browser ended on and hands that one request to the sandbox, checked the same way).

- It listens on `127.0.0.1:PORT` only and takes exactly one request to `PATH` within 10 minutes: a top-level navigation with the right `Host` and, when the login URL has one, the login's own `state`. Other paths, scripts' requests, another state and a second request are refused, and it keeps waiting for the login's own (nothing else can use it up).
- It hands the request to that sandbox only, through the run's control socket (another host: `sandbox-ai approvals callback ID` over its SSH connection), which sends it to the sandbox's `127.0.0.1:PORT` and follows the agent's own redirects there. It shows the agent's page (inert: no script runs; the browser's cookies never go in), then closes.
- The host side checks again: an allowed browser question of a running sandbox, the same port and path, once (`approvals/ID.callback`, shown in `sandbox-ai activity` and the report). No tunnel, no other port. If the port is busy on your machine (or the request cannot be forwarded), the answer says to use the device-code login instead.
- **In the sandbox** the callback goes to the socket that listened on that port when you allowed the login, and to no other. The answer to your "allow" names the process ("in the sandbox codex (pid 12) takes it"); the supervisor keeps that socket (`approvals/ID.listener`); a process that takes the port afterwards, or listens on the port's other loopback address beside it, is handed nothing ("more than one process listens on the callback's port" / "another socket listens ... than when you allowed the login": start the login again).
- Every program of the sandbox runs as the agent's user, so one that listens *before* the agent and asks for the login itself is not told apart: look at the process the answer names, and prefer the device-code login when you run code you do not trust.

## Kits, project memory and plugins

Every sandbox can bring the agent's skills, agents, commands and prompts, keep the agent's memory per project and enable plugins, without exposing the host's own `~/.claude`, `~/.codex` or `~/.config/opencode`.

**Kits.** A kit is a directory with one subdirectory per agent:

```text
~/.local/share/sandbox-ai/
  home/claude/                  default kit: part of every Claude sandbox
    skills/sandbox-example/SKILL.md
    agents/  commands/  CLAUDE.md  marketplaces.json
  home/codex/                   skills/  prompts/  AGENTS.md
  home/opencode/                skills/  agents/  commands/  AGENTS.md  marketplaces.json
  kits/review/claude/           --kit review
  kits/review/codex/
```

| In the kit | Claude | Codex | OpenCode |
|---|---|---|---|
| `skills/NAME/SKILL.md` | `~/.claude/skills` | `~/.agents/skills` | `~/.config/opencode/skills` |
| `agents/NAME.md` | `~/.claude/agents` | — | `~/.config/opencode/agents` |
| `commands/NAME.md` | `~/.claude/commands` | — | `~/.config/opencode/commands` |
| `prompts/NAME.md` | — | `~/.codex/prompts` | — |
| memory template | `CLAUDE.md` | `AGENTS.md` | `AGENTS.md` |
| `marketplaces.json` | marketplaces and plugins | — (not yet) | npm plugins |
| `hooks/` ([once approved](#hooks-in-kits)) | `hooks.json` and the scripts it runs | `hooks.json` and the scripts it runs | plugin modules (`*.js`, `*.mjs`, `*.ts`) |

OpenCode 2 takes a kit's skills, agents and commands as OpenCode does; the other eight agents take its `skills/` (each agent's section above names its folder) and a memory template.

- The first start of an agent creates its default kit from sandbox-ai's templates: an example skill (`sandbox-example`, which explains the sandbox to the agent), a memory template and, for Claude, the official Anthropic marketplace and sandbox-ai's demo plugin. Edit or delete them; an existing default kit is never changed again, a deleted example stays deleted.
- **Built-in skill `sandbox-ai`** in every sandbox (shipped in `sandbox/builtin/AGENT`, updated with sandbox-ai): how to work in the sandbox, what is shared, how network, security mode (also one changed while it runs), proxy, privacy check, canaries, hardware, displays, toolchains, MCP servers, other agents (also those added while it runs), bridges and sessions behave, and which start option or `sandbox-ai` command the human needs for what (the table at its end; every command line in it parses with sandbox-ai's own parsers). Each agent beside the lead (`--with AGENT`, or `agents add` where its folder is mounted) gets its own copy as `sandbox-ai-AGENT` where it reads skills; a resume mounts the current one again, and a start on an older host (`hosts run`) says that it gets that host's skill and offers its update. A skill named `sandbox-ai` in one of your kits replaces it.
- The fifteen agents' copies and example skills are written from one source, `scripts/skill_source/` (shared text once, each agent's facts in `agents.json`, its own section in `agents/AGENT.md`), by `scripts/gen_skills.py` (`--check` lists a copy that differs). The generated files are committed, at most 560 lines and 54 KiB each (an agent reads it at every start: short and precise).

```bash
sandbox-ai claude                             # default kit only
sandbox-ai claude --kit review --kit python   # plus two named kits
sandbox-ai codex --kit-dir ~/my-kits          # plus ~/my-kits/codex
sandbox-ai claude --no-default-kit --kit review
```

**Merging and safety**

- Entries of all kits are merged. The same skill, agent, command or prompt name from two kits, or two memory templates, stop the start with a message naming both kits; nothing is replaced silently.
- sandbox-ai copies the entries into a private snapshot and mounts it **read-only**: the agent can use, not change them.
- A kit entry may be a symlink (handy for a skill kept in a Git checkout); below an entry no link is followed (the copy holds the entry's own files).
- Neither a kit nor a link target may lie in a workspace, a rw mount or the `--state-dir`, nor may one of those lie inside a kit or store.
- A kit entry, memory template, `marketplaces.json` or `--kit-dir` is followed one link at a time, and the start stops at a link that lies in a folder a sandbox can or could write (a workspace of this or an earlier run, of a sandbox running now or of a kept session): an agent working in your checkout could have replaced the skill's folder with a link to `~/.ssh`. The message names the link; check it, then let the kit point at the real folder or copy the skill into the kit (`sandbox-ai kits add-skill`). A link to a real folder in such a checkout still works, with a note that what an agent writes there reaches every sandbox given the kit.
- Loops, more than 5000 files or 64 MiB stop the start. Names that only work for another agent (e.g. `prompts/` in a Claude kit) are reported and ignored. Directory names `--kit` accepts: letters, digits, `_`, `.`, `-`.

**Project memory.** The agent's memory file (`~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.config/opencode/AGENTS.md`) and Claude's auto memory (`~/.claude/projects/-work/memory/`) are kept per project (the first workspace) in `~/.local/state/sandbox-ai/memory/NAME-HASH/AGENT/`.

- The first run of a project starts from the kit's memory template; from then on the file belongs to the project.
- The agent works on a copy. After the run the files it changed or deleted are taken back into the project's memory, never into a kit or the host's own memory. Symlinks, special files and more than 1000 files or 16 MiB are not taken back.
- Two sandboxes of one project keep both of their changes: only files a run changed are written, and a deleted file is removed only if nobody changed it meanwhile.
- All of this reads and writes the HOME without following a symlink the agent planted, also one swapped in while copying.
- If the launcher dies before saving, a persistent HOME (a kept start, `--state-dir`, session) keeps the changes for its next start; a HOME discarded at the end (`--no-keep`) loses them.
- `--no-memory` starts without project memory; `sandbox-ai doctor` shows the memory of the project in the current directory.

**Claude plugins.** Marketplaces and plugins are declared in a kit's `claude/marketplaces.json`, in the format of Claude's `extraKnownMarketplaces` plus a list of plugins:

```json
{
  "marketplaces": {
    "claude-plugins-official": {"source": {"source": "github", "repo": "anthropics/claude-plugins-official"}},
    "sandbox-ai": {"source": {"source": "directory", "path": "/sandbox/marketplace"}}
  },
  "plugins": ["sandcastle@sandbox-ai"]
}
```

- Sources: `github` (`repo`), `git` and `url` (`https://` only), and sandbox-ai's own marketplace (`/sandbox/marketplace`).
- `sandbox-ai plugins claude` installs everything the default kit and all kits declare into the plugin store `~/.local/share/sandbox-ai/plugins/claude`: it runs `claude plugin marketplace add` and `claude plugin install` in a sandbox with no login, no project and network access to the marketplace's host only (GitHub host set, or the host of a `git`/`url` source).
- Every Claude sandbox then gets the store's `cache` and `marketplaces` read-only and enables exactly the plugins its kits list; a plugin installed for another kit stays off.
- Marketplaces do not update themselves in a sandbox; `sandbox-ai plugins claude --update` does.

```bash
sandbox-ai plugins claude             # install what the kits declare
sandbox-ai plugins claude --update    # also update marketplaces and plugins
sandbox-ai plugins claude --kit egm   # also what the built-in kit egm declares
sandbox-ai plugins --status           # declared vs. installed, per kit
sandbox-ai plugins claude -- list     # any `claude plugin ...` command on the store
```

- The demo plugin `sandcastle@sandbox-ai` adds `/sandcastle`: a robot building sandcastles in its sandbox. A Claude sandbox started before `sandbox-ai plugins claude` ran says which declared plugins are missing.

**`egm@sandbox-ai`:** Google's [Elephant-Goldfish Model](https://github.com/google/elephant-goldfish-model) (Apache-2.0), from sandbox-ai's marketplace: skills and reviewer subagents to draft a design spec and have it reviewed by subagents without the conversation's context (`/egm:egm-brainstorm`, `/egm:egm-draft`, `/egm:egm-review`).

- Off unless a kit lists it. The **built-in kit `egm`** (in `sandbox/builtin/kits/egm/claude`; a kit `egm` of your own replaces it) does, so choosing it takes no file of your own:

```bash
sandbox-ai plugins claude --kit egm   # install it: fetches the pinned commit from GitHub
sandbox-ai claude --kit egm              # enable it (or name kit egm in sandbox-ai wizard edit, part k)
```

- Pinned to one upstream commit; installing fetches it from GitHub (plain `sandbox-ai plugins claude` leaves built-in kits out, so it never reaches GitHub for them). It uses the sandbox's own model and login, no extra service or key.
- For every Claude sandbox add `"egm@sandbox-ai"` to `plugins` in the default kit's `claude/marketplaces.json`.
- Claude only: kits give Codex plugins now (below), but egm's pinned commit (2026-11-03) has not been reviewed for Codex; its OpenCode adapter is experimental, bound to one OpenCode release and installed into a separate configuration rather than as an npm plugin.

**`superpowers@sandbox-ai`:** [obra/superpowers](https://github.com/obra/superpowers) 7.0.1 (MIT) as a Claude plugin pinned to the commit of its tag, with its SessionStart hook (it prints the `using-superpowers` skill as context, nothing else; it runs only once you approve it with `sandbox-ai plugins claude trust-hooks`).

- No kit enables it: name it in a kit of yours (`sandbox-ai kits add-plugin mine superpowers@sandbox-ai`). The built-in kit `superpowers` brings the same skills without plugin or hook, for every agent (below).
- More tools asked for (MCP servers, kits, services) and where each stands: [INTEGRATIONS.md](../../INTEGRATIONS.md).

### Third-party skills: built-in kits for every agent

sandbox-ai ships reviewed copies of third-party skills as **built-in kits**, the same files for every agent.

- Each kit holds the files of one upstream commit, unchanged and at least 14 days old (`kit.json` lists every file with its SHA-256 and git blob id; `NOTICE` and the upstream `LICENSE` beside it).
- A start copies its skills read-only into the agent's skills folder (`~/.claude/skills`, `~/.agents/skills`, ...): nothing is installed or fetched at run time.
- **`superpowers`, `security-audit` and `hallmark` are part of every start of every agent** (their `kit.json` says `"default": "on"`). Leave one out with `--skip-kit NAME`, all of them with `--no-default-kit`; a skill of your own kit with the same name replaces theirs (the start says so). `--kit superpowers-plugin` replaces the copy of superpowers.
- The others are **off** until a start names them: each skill's description steers every session, and some are security-testing tools or bring services.

| Kit | Skills | Upstream (licence) |
|---|---|---|
| `hallmark` | hallmark: web pages and UIs that look designed, not generated (sloplint) | Nutlope/hallmark (MIT) |
| `hallmark-hook` | Hallmark's edit-time lint hook, Claude only; runs once approved | (sandbox-ai's wiring of hallmark's hook) |
| `superpowers` | brainstorming, writing-plans, executing-plans, test-driven-development, systematic-debugging, requesting/receiving-code-review, using-git-worktrees, subagent-driven-development and more (14) | obra/superpowers 7.0.1 (MIT) |
| `playwright-skill` | playwright-skill: browser automation with Playwright scripts | lackeyjb/playwright-skill (MIT) |
| `hyperframes` | hyperframes, hyperframes-cli, hyperframes-registry, media-use, figma, slideshow, remotion-to-hyperframes: video from HTML | heygen-com/hyperframes 0.8.214 (Apache-2.0) |
| `security-audit` | security-audit: guidance and full source audits | cloudflare/security-audit-skill (MIT) |
| `design-system` | design-system: audit, document, extend a design system | anthropics/knowledge-work-plugins (Apache-2.0) |
| `ffuf` | ffuf-web-fuzzing: the web fuzzer ffuf in authorised tests | jthack/ffuf_claude_skill (MIT per README) |
| `tdd` | tdd: test-driven development (overlaps superpowers' test-driven-development) | mattpocock/skills (MIT) |
| `bughunter` | 83 skills and 15 commands for bug-bounty and external red-team work: recon, one skill per vulnerability class, OSINT, validation, reporting (default off; authorised targets only) | elementalsouls/Claude-BugHunter 2.1.0 (MIT code, CC BY 4.0 content) |
| `cloudflare` | 24 skills for building on Cloudflare: Workers, Wrangler and the `cf` CLI, Durable Objects, Agents SDK, storage and data products, Cloudflare One, Turnstile, email, web performance (default off; mostly maps to the live documentation) | cloudflare/skills 1.0.4 (Apache-2.0) |
| `trailofbits` | 75 skills of Trail of Bits: static analysis (Semgrep, CodeQL, SARIF), the fuzzing handbook, smart-contract audits, constant-time and crypto review, YARA, dependency and CI audits, Trailmark code graphs (default off; the tools they drive are not installed; CC BY-SA 4.0, share-alike) | trailofbits/skills (CC BY-SA 4.0) |
| `specterops` | 60 skills: Windows/macOS/Linux tradecraft, Cobalt Strike/Mythic/Outflank C2 development, BOF and Electron payload work, offensive infrastructure, OSINT, report drafting/timelines, reverse engineering (Binary Ninja/Ghidra MCP), SCCM, CWE/OWASP/OpenSSF/Go/C++ code review (default off; authorised testing only) | SpecterOps/skills (Apache-2.0) |
| `osint` | osint-autopilot (one run of the whole external OSINT pipeline for a domain, ending in a findings table and a workbook) and six runbooks: cloud, e-mail, identity provider, organisation, risk score, monitoring (default off; authorised targets only) | elementalsouls/Claude-OSINT (MIT code, CC BY 4.0 content) |
| `elevenlabs` | 13 skills for ElevenLabs' voice APIs: text to speech, speech to text, voice agents, Speech Engine, Realtime models, sound effects, music, voice changer, voice isolator, dubbing, a migration from OpenAI speech, onboarding, API key setup (default off; needs your API key) | elevenlabs/skills (MIT) |

```bash
sandbox-ai claude --kit hallmark                    # or any other agent; several --kit at once
sandbox-ai codex --kit tdd                          # and superpowers' TDD skill: different names, each switchable
sandbox-ai claude --skip-kit hallmark               # every start's kits but hallmark
sandbox-ai kits show hyperframes                    # what it brings per agent
```

- **For a project:** `"options": ["--kit", "NAME"]` in its `.sandbox-ai.json`. In the app select the kit on the Kits & plugins page and choose *Use in the current project* (the Board's Apply writes it). Remove the `--kit` to switch it off.
- **Hooks** stay off: no kit runs one, except `hallmark-hook` after `sandbox-ai kits trust-hooks hallmark-hook`.
- **Telemetry** of these skills is off in every sandbox (see [Telemetry of the agents](observe.md#telemetry-of-the-agents)).
- The tools some skills drive are not in the agent images and are never downloaded by a sandbox; build them once into a variant:

```bash
sandbox-ai images recipe hyperframes --from claude && sandbox-ai build hyperframes   # the hyperframes CLI 0.8.214
sandbox-ai claude --image-variant hyperframes --kit hyperframes                      # (and hallmark's render tier)
sandbox-ai images recipe playwright --from claude && sandbox-ai build playwright     # Playwright 1.65.2
sandbox-ai claude --image-variant playwright --kit playwright-skill
```

- Both recipes install from sandbox-ai's own lockfiles (`sandbox/recipes/`, every npm package pinned by SHA-512, `npm ci --ignore-scripts`) with Chromium and FFmpeg from Debian. The signed MCP server `playwright` is the other way to a browser.
- ffuf: `sandbox-ai images extend AGENT --add-apt ffuf`.
- bughunter (`--kit bughunter`) is for hosts you may test: allow only those (`--allow-host`). Its commands are for Claude Code and OpenCode; `sandbox-ai mcp add burp` and the catalog's ffuf, nuclei, nmap and sqlmap servers fit its skills; what it tells the agent to install goes through the package guard (its review lists the names to distrust).
- cloudflare (`--kit cloudflare`) reads Cloudflare's documentation and calls its API, so a start needs the hosts it should reach (`--allow-host`): `developers.cloudflare.com` for every skill; `api.cloudflare.com` (with a token you give, `--secret-env`) for `wrangler`, `cf-cli`, `basin`, `cloudflare-email-service` and `turnstile-spin`'s scripts; `challenges.cloudflare.com` and `dash.cloudflare.com` for `turnstile-spin`; `api.sql.cloudflarestorage.com` for `basin` SQL; `--allow-npm` for `cf` and `wrangler`; `github.com` for `nextjs-on-cloudflare`. Cloudflare's own MCP server (`https://mcp.cloudflare.com/mcp`, which several skills use if it is there) is not part of the kit: add it with `sandbox-ai mcp` and the network it needs. Left out: turnstile-spin's `persist-skill.sh` (it clones upstream's HEAD at run time); skip its step 11, which would also install a hosted `prompt.md` from the web.
- trailofbits (`--kit trailofbits`): the skills expect tools that are not installed (semgrep, codeql, uv, trailmark, clang, AFL++, slither, yara-x, Burp Suite, apktool, gh, codex or agy ...): add what you need with `sandbox-ai images extend` or the package guard, and allow only the hosts a task needs. Skills that need their plugin's own subagents, scripts or workflows (19, for example patching-bugs, regression-hunt, c-review, rust-review, zeroize-audit) are left out, as are `supply-chain-risk-auditor` (it reads the `gh` login with `gh auth token` and sends it to api.github.com on every run, without asking) and `yara-rule-authoring` (it points at a README that is not in the kit); `semgrep-rule-variant-creator` works by hand (its plugin workflow is not vendored) and `{baseDir}` in about a dozen skills is expanded only by Claude Code (elsewhere it is the skill's own folder); `firebase-apk-scanner` probes a Firebase project's endpoints, for authorised targets only; the files are CC BY-SA 4.0 (share-alike), see `THIRD-PARTY.md`.
- specterops (`--kit specterops`) is for hosts and systems you may test, same as bughunter. 21 of the upstream's 81 skills are left out (`docs/skills-review.md`#specterops): `go-review`, the `bloodhound`/`openhound` family (`bloodhound-analysis` too) and the five phishing/vishing pretext skills with `phishing-campaign-builder` point at files of their plugin that a flat kit cannot carry; the Cobalt Strike Aggressor function documentation (`cobalt-strike-aggressor-development`) and the Malleable C2 references (`cobalt-strike-malleable-c2-development`) are Fortra's and not openly licensed, so they are not redistributed; 13 OWASP-based summaries are CC BY-SA 4.0 (`NOTICE`); the `bloodhound-development` skills are installers for a private SpecterOps repository. `com-proxy-triage` is missing its upstream `.exe`/`.dll` binaries (never vendored) - build them yourself from monoxgas/Koppeling.
- osint (`--kit osint`) is for domains you may test: allow only the hosts of the target and of the lookups it makes (`--allow-host`; rdap.org, crt.sh, api.certspotter.com, login.microsoftonline.com, cavalier.hudsonrock.com). It scans and probes without asking, apart from Stage 6, which it never runs. It brings seven skills: osint-autopilot and six runbooks (cloud-saas-exposure, continuous-exposure-monitoring, email-domain-security, exposure-risk-quantification, identity-provider-recon, org-attack-surface); their descriptions over 1024 characters are shortened in the copy for every agent but Claude Code (the launch says which). Name bughunter too for the companions osint-methodology and offensive-osint (`--kit osint --kit bughunter`). Two things about its vendored scripts: the nmap target list comes from DNS answers (a CNAME such as `169.254.169.254.nip.io.` is scanned; the sandbox's firewall is the only scope) and the workbook takes the target's `Server` and `Location` headers as cell text (a value starting with `=` becomes a formula: open it with formulas off). Its tools (subfinder, gau, ffuf, nmap ...) are not in the images.
- elevenlabs (`--kit elevenlabs`) calls api.elevenlabs.io with your key: `sandbox-ai secrets set ELEVENLABS_API_KEY`, then `--api-key api.elevenlabs.io=ELEVENLABS_API_KEY` (the agent gets a placeholder, the proxy puts the key into the `xi-api-key` header and opens the host; a start with the kit and without the key says so and offers the option - terminal, `--fix-only`, the app and the web -, `sandbox-ai kits show elevenlabs` too). The text-to-speech WebSocket examples that send the key inside the first message need the header form or `--secret-env ELEVENLABS_API_KEY --allow-host api.elevenlabs.io`. The SDKs and the CLI (`npx -y @elevenlabs/cli@latest`, unpinned) come from npm or PyPI (`--allow-npm`, `--allow-pypi`); skip `onboarding`'s browser sign-in and the `curl ... | sh` installer it names as a fallback. Every request spends your credits; `agents` can place real phone calls; audio and video you hand to dubbing, voice changer, voice isolator or speech to text go to ElevenLabs. Its MCP server: [MCP](mcp.md) (the catalog's `elevenlabs`, or the hosted endpoint).
- security-audit's full audits write into `~/security-audit-skill/`, i.e. the start's kept HOME (`~/.local/state/sandbox-ai/sessions/ID/home/` on the host); with `--no-keep` or the mode `paranoid` give it a git-ignored folder of the workspace instead.
- **Not shipped:** **claude-d3js-skill** has no licence, so it may not be redistributed; add your own copy with `sandbox-ai kits new d3js` and `sandbox-ai kits add-skill d3js PATH --as d3-viz`. The full review of every file (what runs, what it tells the agent, what goes to the network, what was left out): [docs/skills-review.md](../../docs/skills-review.md).

**OpenCode** gets the npm packages listed in `opencode/marketplaces.json` (`{"plugins": ["name@1.2.3"]}`) as its `plugin` setting; OpenCode installs them itself, which needs `--allow-host registry.npmjs.org`.

**Codex and OpenCode 2 plugins.** A kit's `codex/marketplaces.json` and `opencode2/marketplaces.json` take the same format as Claude's: marketplaces in Claude's format and plugins as `NAME@MARKETPLACE`.

- One plugin store for all three agents: `sandbox-ai plugins codex` (or `opencode2`, `claude`, `all`) installs what the kits declare into it, with Claude Code in the store's sandbox as above. Nothing is fetched at a start; a plugin of sandbox-ai's own marketplace is the pinned commit.
- Each sandbox gets only its kits' plugins, read-only, as the reviewed release reads them.

```bash
sandbox-ai kits add-plugin mine superpowers@sandbox-ai --agent codex
sandbox-ai plugins codex                    # install what the kits declare for Codex
sandbox-ai codex --kit mine
sandbox-ai plugins codex trust-hooks superpowers@sandbox-ai      # a Codex plugin's hooks, once reviewed
sandbox-ai plugins opencode2 trust-hooks superpowers@sandbox-ai  # an OpenCode 2 plugin, once reviewed
```

**Codex** (checked against Codex 0.169.0, `codex-rs/core-plugins`; older than 0.169.0 is refused for a start with kit plugins):

- The plugin's installed folder is mounted read-only at `~/.codex/plugins/cache/MARKETPLACE/NAME/local` (the version Codex prefers to any other, so a copy planted beside it is never taken) and enabled in Codex's managed configuration (`/etc/codex/managed_config.toml`, above every `config.toml` and `-c`).
- Codex reads `.codex-plugin/plugin.json`, else `.claude-plugin/plugin.json`: the plugin's skills, hooks, MCP servers and ChatGPT apps.
- Its requirements (`/etc/codex/requirements.toml`, read-only) restrict marketplace sources to the ones sandbox-ai names, so Codex fetches no other marketplace at the start, not even OpenAI's curated one. Plugins of the ChatGPT account stay off (`features.remote_plugin`: they would be downloaded unpinned).
- **Hooks** run only once approved with `sandbox-ai plugins codex trust-hooks PLUGIN` (the whole installed folder, like a Claude plugin's). While one of the start's plugins has hooks, only managed hooks run (`allow_managed_hooks_only`); the approved ones join them after the rule and kit hooks.
- **MCP servers** of a plugin do not run (Codex's requirements allow none): sandbox-ai runs MCP servers only behind its gateway, so define one with `sandbox-ai mcp` and give it with `--mcp`.
- **ChatGPT apps** (connectors, which run at chatgpt.com) are not given.
- With `--telemetry strict` (and the mode `paranoid`) Codex's plugin system is off (`features.plugins`), and so are the kits' plugins.
- Slash commands a plugin brings are not converted for Codex (Codex does that only when it installs a plugin itself).

**OpenCode 2** (checked against 2.5.1): a plugin is a V2 plugin folder whose `server` or `index` module (or `package.json` `exports`) OpenCode 2 loads in its own process with the whole plugin context (tools and their hooks, skills, sessions, MCP servers, the shell).

- So the **whole plugin** runs only once you approved it: `sandbox-ai plugins opencode2 trust-hooks PLUGIN` shows the module and the files it imports in full; any change takes the approval away.
- An approved plugin is mounted read-only at `/sandbox/plugins/MARKETPLACE/NAME` and named in `OPENCODE_CONFIG_CONTENT` after sandbox-ai's rule plugin: the rules check each call first and freeze it, and each plugin is an activation of its own, so one that fails is switched off alone, never the rule plugin.

**Built-in kit `superpowers-plugin`:** upstream's Superpowers 7.0.1 plugin (`superpowers@sandbox-ai`, the commit of its tag) for Claude Code, Codex and OpenCode 2. Codex gets its skills through upstream's Codex manifest (which declares no hooks); OpenCode 2 gets upstream's V2 plugin, which registers the skills and adds the `using-superpowers` bootstrap to a session's first message, once approved. Use it or the kit `superpowers` (same skills, vendored, no plugin), not both.

```bash
sandbox-ai plugins all --kit superpowers-plugin    # fetches the pinned commit from GitHub once
sandbox-ai opencode2 --kit superpowers-plugin
```

- Kits, memory and plugins are left out of `--probe`, MCP server sandboxes and the login sandbox. `--copy` into a path they fill is refused.
- A kit or store inside a workspace is given with a warning (the agent can change what every sandbox gets from it).
- Residual risk: a plugin runs code in every sandbox that enables it (hooks, MCP servers); install only plugins you trust.

### Managing kits: `sandbox-ai kits`

`sandbox-ai kits` shows every kit and changes your own ones without editing files by hand:

```bash
sandbox-ai kits                                  # every kit and what it brings, per agent
sandbox-ai kits show review                      # one kit (also: default, built-in, a built-in kit)
sandbox-ai kits new review                       # kits/review/AGENT/skills; --agent A for fewer agents
sandbox-ai kits new elevenlabs --from elevenlabs   # a copy of yours of a built-in kit (it then replaces it)
sandbox-ai kits add-skill review ~/skills/lint   # copy a skill folder (SKILL.md at its top); --as NAME, --allow-findings
sandbox-ai kits new-skill review lint-fix --description "Fixes lint errors; use after edits"
sandbox-ai kits add-plugin review sandcastle@sandbox-ai           # declares sandbox-ai's marketplace too
sandbox-ai kits add-plugin review tool@team --source team/plugins # declares the marketplace team (GitHub)
sandbox-ai kits add-plugin review some-plugin@1.2.3 --agent opencode
sandbox-ai kits add-marketplace review team https://git.example.org/team/plugins.git
sandbox-ai kits import-marketplace review acme --with-plugins     # one Claude already knows here, with its plugins
sandbox-ai kits disable-plugin review lint@acme  # declared (and installed) but off; enable-plugin turns it on
sandbox-ai kits remove-marketplace review acme --with-plugins
sandbox-ai kits add-plugin default tool@team     # the default kit's plugins and marketplaces change too
sandbox-ai kits remove-skill review lint-fix     # remove-plugin review PLUGIN works alike
sandbox-ai kits add-hook review ~/hooks/check.sh --matcher Bash   # a PreToolUse hook (--event, --timeout)
sandbox-ai kits trust-hooks review               # review the kit's hooks, then approve them
sandbox-ai kits delete review --yes
```

- **`list --json` and `show NAME --json`** print the inventory for programs (the desktop app reads it): every kit with its kind (`always` for the built-in skill, `default`, `builtin`, `user`), path and whether `sandbox-ai kits` may change it; per agent its skills, agents, commands, prompts, memory template, marketplaces, plugins (enabled, and `disabled`: declared but off), notes and errors; sandbox-ai's own marketplace with the kits that list each plugin; what the plugin store holds. A damaged kit is reported for that agent and does not stop the listing.
- **What changes:** only your kits in `~/.local/share/sandbox-ai/kits` and the default kit's plugins and marketplaces (the plugin and marketplace commands take `default`; it is created from its examples first when missing). The built-in kits and skill are read-only (a kit of yours of the same name replaces a built-in kit for its agents: `kits new NAME --from NAME` makes that copy, and a change of a built-in kit or of a kit that does not exist offers it on a terminal, the app's and the web's Remove too); the rest of the default kit is edited by hand.
- **Symlinks:** nothing is changed through one. A kit, agent directory, `skills/` directory or `marketplaces.json` that is a symlink (to a checkout, say) is refused: change it where it lives. `delete` and `remove-skill` remove only such a link.
- **`add-skill` takes a snapshot:** the folder itself must not be a symlink; inside it, symlinks, FIFOs, sockets and devices are skipped with a note, never followed or opened (`.git` is left out too). The kit limits (5000 files, 64 MiB, 16 levels) apply, and the copy appears only once complete. When the folder lies in a workspace or another folder a sandbox can or could write, the command says so: review the copy, an agent may have written it.
- `marketplaces.json` is checked as at a start and written atomically; `$comment` and other entries stay.
- **A marketplace source** is `OWNER/REPO` (GitHub), `https://...` (Git, or the URL of a `marketplace.json`) or `sandbox-ai`. A folder on this machine is refused (sandboxes get only sandbox-ai's own marketplace as a directory): publish yours on a Git server or GitHub.
- The plugin and marketplace commands take `--agent codex` or `--agent opencode2` for those agents' plugins (Claude's format, the same store).

### The plugin marketplaces: `sandbox-ai plugins marketplaces`

`sandbox-ai plugins marketplaces` lists every plugin marketplace on this machine with its plugins and each plugin's state: sandbox-ai's own, the ones the kits declare (yours, the default kit's, the built-in kits'), the ones in sandbox-ai's plugin store, the default kit's suggestions, and the ones the agents already know themselves:

- **Claude**: `~/.claude/plugins/known_marketplaces.json` (with the copies Claude fetched), `extraKnownMarketplaces` and `enabledPlugins` in `~/.claude/settings.json`, `~/.claude/plugins/installed_plugins.json` (`CLAUDE_CONFIG_DIR` is honoured).
- **Codex**: `[marketplaces.NAME]` and `[plugins."NAME@MARKETPLACE"] enabled` in `~/.codex/config.toml`, the copies under `~/.codex/.tmp/marketplaces`, the curated marketplace under `~/.codex/.tmp/plugins` and the installed plugins under `~/.codex/plugins/cache` (`CODEX_HOME` is honoured), shown as Codex has them; a Git marketplace whose copy is in Claude's format can be imported. A kit gives Codex plugins of the marketplaces in Claude's format instead (sandbox-ai's own, the kits'): their plugins show which kits enable them for Codex and OpenCode 2 too (`agent_kits` in `--json`).
- **OpenCode** has no marketplaces: its plugins are npm packages (`plugin` in `opencode.json` or `opencode.jsonc`), listed with the kits that name them, and the plugin modules in its `plugin/` folder (a kit takes one as a hook).

```bash
sandbox-ai plugins marketplaces                 # every marketplace, its plugins in use
sandbox-ai plugins marketplaces acme            # one marketplace with every plugin and its description
sandbox-ai plugins marketplaces --agent codex   # only Codex's; --json for programs (the web and the app)
sandbox-ai plugins claude --marketplaces-only   # fetch the kits' marketplaces, so their plugin lists show
```

- Nothing is fetched, run or changed by the listing, the agents' own configuration included: their files are only read (a regular file, at most 4 MiB, a marketplace's list at most 16 MiB; one missing or damaged is a note, never a failure).
- A plugin list comes from a copy fetched before (sandbox-ai's own, the plugin store's, or the agent's own). `sandbox-ai plugins claude --marketplaces-only` fetches the kits' marketplaces in the plugin store's sandbox with network access to their hosts only, and installs nothing.
- What you pick changes a kit with the commands above: `add-plugin`, `remove-plugin`, `enable-plugin`, `disable-plugin`, `add-marketplace`, `remove-marketplace` and `import-marketplace KIT MARKETPLACE [--from claude|codex] [--with-plugins]` (declares a marketplace the agent knows with the source it has there; `--with-plugins`: and the plugins the agent enables from it). A marketplace in a folder on this machine cannot go into a kit (the listing says why).
- A kit's `marketplaces.json` lists in `plugins` what it enables and in `disabled` what it keeps declared but off: `sandbox-ai plugins claude` installs both, a start enables only the first. Of the kits of a start the last that names a plugin decides, so a kit given with `--kit` can turn off a plugin the default kit enables (`sandbox-ai kits disable-plugin KIT PLUGIN`).
- The web's Kits page is a browser on top of it: pick a marketplace, see its plugins with their state, add one to a kit, enable, disable or remove it there, add or remove a marketplace, or import one Claude or Codex knows on that host.

### While a sandbox runs: `sandbox-ai kits attach`, `plugins attach`

A start's kits reach its sandbox as a read-only snapshot: each kind (skills, subagents, commands, prompts) is copied into the run's folder on this host and bind-mounted read-only at its place in the sandbox's HOME (Podman and Bubblewrap alike, every kind of the agent's layout, an empty folder where the kits have none). A kit changed afterwards does not reach a running sandbox by itself; these commands do:

```bash
sandbox-ai kits attach api review                       # the kit review's skills, subagents, commands
sandbox-ai kits attach api --skill ~/skills/pdf         # one skill folder (with its SKILL.md)
sandbox-ai kits attach api --command ~/review.md        # a command (Codex: a prompt)
sandbox-ai kits attach api --agent-file ~/tester.md     # a subagent
sandbox-ai kits attach api review --keep                # also for its later starts (--kit review in its options)
sandbox-ai kits detach api pdf                          # out again (a kit's name: all it gave)
sandbox-ai kits detach api one --this-run               # one part of a kept kit: out of this run only (or --whole-kit)
sandbox-ai plugins attach api sandcastle@sandbox-ai     # a plugin of the plugin store, enabled now
sandbox-ai plugins detach api sandcastle@sandbox-ai
sandbox-ai kits restart-agent api                       # the agent started again inside the sandbox
```

- **The checks of a start:** the kit is read as a start reads it, nothing below an entry is followed as a symlink, a link in a folder a sandbox can write is refused, the kits' size limits count the whole snapshot, and a name the sandbox has already is never replaced. The copy is made whole first and then moved into the read-only folder in one step. The agent can neither change nor remove what arrives.
- **Hidden text:** what is given passes the hidden-text checker (see [Hidden text in what agents read](approvals.md#hidden-text-in-what-agents-read)). With findings `kits attach` and `plugins attach` refuse it, listed with escapes, unless `--allow-findings` (a plugin is in the store then, but not enabled). The app shows the findings and asks whether to give it anyway; the web interface has a box for it. A built-in kit is never checked (pinned by its `kit.json` hashes and reviewed in docs/skills-review.md, as `--kit` at a start takes it); that goes by where its files are, so a kit of yours with a built-in kit's name is checked, and the output says so for a built-in one.
- **Not given while it runs:** a kit's hooks (part of the agent's managed configuration, set at a start, run only once approved), its memory template and its plugins (`plugins attach` for those). A kit with only these (the built-in `hallmark-hook` has only a hook) is refused with what it brings and why; with `--keep` it goes into the start's options, and the next start (`sandbox-ai resume START --restart`) gives them.
- **`--keep`:** a kit goes into the start's options (`--kit KIT`); a single skill, command, subagent or plugin into your kit `start-NAME`, which the start's options then name. `detach` takes it out of both again. One part of a kit kept so (`detach START NAME` with the part's own name) asks: `--this-run` takes it out of this run only (the kit stays in later starts, which give it again), `--whole-kit` takes the kit out of later starts too; without either it is refused, naming both. The app's Remove skills/plugins… asks the same.
- **Plugins:** Claude Code's sandbox has the whole plugin store mounted read-only, so `plugins attach` installs the plugin there if needed (the store's own install, in its own sandbox with the marketplace's hosts only), shows what it brings and enables it in the sandbox HOME's `~/.claude/settings.json` (written by sandbox-ai, not the agent). A plugin whose hooks are not approved is refused where Claude Code would run them itself (a run without managed hooks); with managed hooks they do not run until a start. Codex and OpenCode 2 get each plugin as a mount of its own at their start, and so does a Claude start without the store: `plugins attach START P` offers `--keep` (kept in its kit `start-NAME`), then `sandbox-ai resume START --restart` brings it in.
- **`kits restart-agent START`** (or `--restart` on attach and detach) starts the agent again in its tmux window, inside the sandbox, through the sandbox's shell relay: the sandbox, its network, MCP servers and kits stay, the conversation continues (the start wrote the command with the agent's continue flags to `/sandbox/session/agent-restart.sh`). Only when asked; for a kept start with a terminal (not a task or `--no-tmux`).
- **Not possible for:** a start with `--no-default-kit` and no `--kit` (no kit folder is mounted, so the HOME's own folders stay the agent's), one on another machine (`--podman-url`), one started by an older sandbox-ai.

What each agent makes of an addition while it runs (from its documentation or source, at the version sandbox-ai pins):

| Agent | Skills | Subagents, commands, prompts | Plugins |
|---|---|---|---|
| Claude Code | by itself (it watches `~/.claude/skills`) | subagents by themselves; commands: type `/reload-skills` | type `/reload-plugins` |
| Codex | by itself | prompts: restart the agent | restart the sandbox (`resume --restart`) |
| OpenCode, OpenCode 2 | restart the agent | restart the agent | OpenCode 2: restart the sandbox |
| Hermes | type `/reload-skills` (the conversation's skill index: `/new` or a restart) | - | - |
| DeepSeek Harness, Qwen Code, nanobot, Letta Code | by themselves | - | - |
| Goose, oh-my-pi, Mistral Vibe, ZCode | restart the agent | - | - |
| OpenHands | start a new conversation (a resumed one keeps its skills) | - | - |
| Pi | type `/reload` | - | - |

- On a Mac (podman machine) a change on the Mac raises no file event in the VM: Claude Code then needs `/reload-skills` for a skill and a restart for a subagent. The answer of each command says it (`--json`: `reload`).
- **App:** the Kits page's **Give to a running sandbox…** (a kit, or a skill or plugin chosen in What it brings, to a running start of this machine or a host) and the Sessions page's **Add skills/plugins…** and **Remove skills/plugins…** (also on the right click), each asked first, with the agent's restart offered where it needs one; with nothing running there, its **Start a session…** starts the Board there (a kit put onto the start) and the dialog comes back once it runs. **Web:** a running start's card, **Skills and plugins**.

### From your agents: `sandbox-ai kits host-list`

Your agents on this machine have skills, commands, subagents and memory of their own. `sandbox-ai kits host-list` shows them, read only, and `host-import` copies the parts you name into a kit of yours or into a project's memory:

```bash
sandbox-ai kits host-list                       # per agent and kind, each part with an id AGENT:KIND:NAME
sandbox-ai kits host-show claude:skill:pdf      # its files, scripts, secret-looking lines (masked), text, conversions
sandbox-ai kits host-import claude:skill:pdf claude:command:review --kit mine        # --new creates the kit
sandbox-ai kits host-import claude:command:review --kit mine --agent codex           # as a Codex prompt
sandbox-ai kits host-import claude:memory:-home-me-app/feedback.md --project ~/app   # into that project's memory
sandbox-ai kits host-list --host build1         # a host of `sandbox-ai hosts`, over SSH; host-import --host too
```

What is read, per agent (its own folder; `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `HERMES_HOME`, `DSH_HOME` and `XDG_CONFIG_HOME` honoured):

| Agent | Imported part by part | Shown only |
| --- | --- | --- |
| Claude Code (`~/.claude`) | `skills/`, `commands/` (subfolders too), `agents/`, `CLAUDE.md`, auto memory `projects/*/memory/*.md` | `output-styles/`, hooks in `settings.json` and `settings.local.json`, installed plugins, known marketplaces, MCP servers in `~/.claude.json` |
| Codex (`~/.codex`) | `skills/`, `prompts/`, `AGENTS.md`, `AGENTS.override.md` | MCP servers in `config.toml` |
| shared (`~/.agents/skills`) | skills (into the kit's agents) | |
| OpenCode 1 and 2 (`~/.config/opencode`) | `skills/`, `agents/`, `commands/` (also the singular folders), `AGENTS.md`; `plugins/` modules into the kit's hooks | MCP servers in `opencode.json` |
| Qwen Code (`~/.qwen`), Gemini CLI (`~/.gemini`) | `skills/`, `commands/*.toml`, `agents/`, `QWEN.md` / `GEMINI.md` | hooks and MCP servers in `settings.json` |
| Hermes (`~/.hermes`) | `skills/` (in category folders), `memories/MEMORY.md`, `memories/USER.md` | |
| DeepSeek Harness, Goose, OpenHands, Letta Code | `skills/`, `AGENTS.md` (Goose: also `.goosehints`) | |
| nanobot (`~/.nanobot/workspace`) | `skills/`, `memory/MEMORY.md`, `AGENTS.md`, `USER.md`, `SOUL.md` | |
| Pi (`~/.pi/agent`) | `skills/`, `prompts/`, `AGENTS.md`; `extensions/` modules (`.js`, `.mjs`) into the kit's hooks | |
| oh-my-pi (`~/.omp/agent`) | `skills/`, `AGENTS.md` | |
| Mistral Vibe (`~/.vibe`) | skills (into `~/.agents/skills`), `AGENTS.md` | |
| ZCode (`~/.zcode`) | skills (into `~/.agents/skills`), `AGENTS.md` | |

- **Nothing is imported unless named**, and listing changes nothing. Hooks, plugins, marketplaces and MCP servers run programs of this machine: they are shown with their commands, never imported (a kit's hook is added with `add-hook`; a marketplace with `import-marketplace`). A plugin module goes into the kit's hooks, which run only after `sandbox-ai kits trust-hooks`; a skill's, command's or subagent's own `hooks:` are taken out (a skill keeps them as `hooks.disabled.yaml`, which nothing runs). Skills that hold scripts say so.
- **Symlinks:** an entry that is a symlink counts only when it leads to a place inside the same agent folder; one that leads out is listed as refused and never opened. Inside a part nothing is followed. The kit limits apply (5000 files, 64 MiB, 16 levels; a single file 1 MiB).
- **Secrets:** lines that look like credentials (the privacy check's built-in rules, and `KEY = value` lines with a secret-sounding key and a literal value) are counted in the list, masked in `host-show`, and refuse the import unless `--allow-secrets`. Memory and instructions files are marked private: they may hold notes about you and your projects, and a kit's copy reaches every sandbox of that kit.
- **Hidden text:** what the hidden-text checker finds (invisible or bidirectional characters, tag characters spelling out hidden ASCII, instruction phrasing aimed at the model; see [Hidden text in what agents read](approvals.md#hidden-text-in-what-agents-read)) is counted in the list, shown with escapes and the decoded hidden text in `host-show`, and refuses the import unless `--allow-findings`. `kits add-skill` refuses such a skill folder the same way.
- **Conversion:** a skill goes to any agent's kit as it is. A command or prompt goes to Claude's or OpenCode's commands or Codex's prompts where the formats map (front matter kept or dropped with a note; `{{args}}` and `$@` become `$ARGUMENTS`); one that runs shell commands (`` !`...` ``, `!{...}`) or injects files (`@{...}`) stays with the agents that can, and the refusal says so. A subagent that limits its tools is not converted (the agents name tools differently: the limit would be lost). `host-show` lists what a part becomes in each agent's kit.
- **Memory:** into a kit, a memory part is appended to the kit's memory template (`CLAUDE.md`, `AGENTS.md`, ...; it seeds a project's memory at its first start with the kit). With `--project DIR` it goes into the memory sandbox-ai keeps for that project: Claude's auto memory as files of the sandbox's `~/.claude/projects/-work/memory` with a line in its `MEMORY.md`, anything else appended to the agent's memory file; a file of that name with other content is never replaced. Every later start or resumed session of that project has it (one running now keeps its copy until it ends); a project without memory yet still gets its kits' template at its first start.
- **A host:** `--host HOST` lists, shows and imports from a host of `sandbox-ai hosts` over SSH (its sandbox-ai 0.1.98 or later); the parts it sends are checked as data here, into this machine's kit or project. The desktop app's Kits & plugins page has a tab for it (This machine's agents, or the host chosen above), the web's Kits page a section.

### Hooks in kits

A kit can carry the agent's hooks in `AGENT/hooks/`. They run only after you have reviewed and approved them, and only as long as nothing in them changes.

| Agent | Hook format |
|---|---|
| Claude Code, Codex | `hooks.json` in the format of the `"hooks"` object of Claude Code's settings, next to the scripts they run. A command names a file of the folder as `${HOOK_DIR}/FILE`. Only `"type": "command"` hooks run from a kit. |
| Qwen Code, Letta Code, Goose, Hermes | the same `hooks.json`. Each agent gets the events it has (Hermes: `PreToolUse`, `PostToolUse`, `SessionStart`, `SessionEnd`, `SubagentStart`, `SubagentStop`, as its shell hooks `pre_tool_call` and so on). A `matcher` is the agent's own tool names (`run_shell_command`, `terminal`, `developer__shell`, `Bash`); each hook gets the agent's own hook input. |
| OpenCode | plugin modules (`*.js`, `*.mjs`, `*.ts`) at the top of the folder, with their helper files beside them |
| OpenCode 2, Pi, oh-my-pi | modules (`*.js`, `*.mjs`) at the top of the folder: an OpenCode 2 V2 plugin (`export default {id, setup}`) or a Pi or oh-my-pi extension (`export default function (pi)`); sandbox-ai's own plugin or extension loads them after its rule check |
| DeepSeek Harness, OpenHands, nanobot | no kit hooks (DSH's bridge for Claude Code hooks is experimental and not in its image; OpenHands takes hooks only per conversation from its client; nanobot only from programs using its SDK). Such a folder is an error that names this. |

```json
{"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
  {"type": "command", "command": "${HOOK_DIR}/check.sh", "timeout": 30}]}]}}
```

**`sandbox-ai kits add-hook KIT FILE`** adds a hook:

- a script, with `--event` (default `PreToolUse`), `--matcher` (default: every tool) and `--timeout`;
- a `.json` file of hook definitions;
- a plugin module (OpenCode, OpenCode 2, Pi).

A hook of that name in the kit is replaced with `--replace` (on a terminal it is asked; the app and the web ask too). `remove-hook KIT FILE` takes a hook out again. `kits show KIT` lists each hook (event, matcher, command, the files it runs) and whether it is approved. `list --json` and `show --json` carry the same under `"hooks"`: `hooks`, `files` (with size, SHA-256 and executable bit), `sha256`, `trusted`, `notes`, `errors`.

**Approval.** `sandbox-ai kits trust-hooks KIT` shows every hook and the full text of every file in the folder. After you confirm (or with `--yes`) it records the SHA-256 of the whole folder: every file's path, content and executable bit. KIT is a kit's name, `default` or a `--kit-dir` folder. `--revoke` takes the approval back.

- Approvals are kept in `~/.config/sandbox-ai/trusted-hooks.json`, next to your rules. A start refuses a configuration directory a sandbox can write.
- Any change to the folder takes the approval away, whoever makes it.
- An approval holds for its kit only: the same hooks in another kit (a project's `--kit-dir`, say) need their own.
- A symlink or special file in the folder means its hooks never run and cannot be approved.
- Nothing in a kit or a project file approves anything: a project file with an approval of its own is refused like any unknown key.

**At the start** each kit's hooks folder is copied into the run and the copy hashed: what runs is exactly what was approved, even if the kit changes while the run starts. Hooks without approval do not run; the start names them with the command that approves them:

```text
agent-sandbox: kit review: 1 hook(s) for claude not approved (new, or changed since they were
approved): they do not run; review and approve them with: sandbox-ai kits trust-hooks review --agent claude
```

Approved hooks become part of the agent's managed configuration, the same place as the [hooks of the rules for its own tools](approvals.md#rulesets):

| Agent | Where |
|---|---|
| Claude Code | `/etc/claude-code/managed-settings.json` |
| Codex | `/etc/codex/requirements.toml` (a Codex older than 0.131.0 would ignore it, so the start is refused, with or without tool rules) |
| OpenCode | its plugin list |
| Qwen Code | its system settings `/etc/qwen-code/settings.json` |
| Hermes | its managed configuration `/etc/hermes/config.yaml` (shell hooks) |
| Letta Code | `~/.letta/settings.json`, laid in by sandbox-ai's start, the kits' `PreToolUse` hooks before the rule hook |
| Goose | sandbox-ai's plugin `/etc/goose/sandbox-ai-hooks` |
| OpenCode 2, Pi, oh-my-pi | loaded by sandbox-ai's plugin or extension |

- `${HOOK_DIR}` becomes the read-only copy in the run. The rule hooks come first, then the kits' hooks in kit order.
- Kit hooks run whether or not there are tool rules: one mechanism. The agent's own settings run no hooks then (`allowManagedHooksOnly`, `allow_managed_hooks_only`; for Hermes every other shell-hook event is empty in its managed configuration).

**A rewritten tool input is checked by the rules too.** A kit hook may answer with `updatedInput`, a new input for the tool.

- With tool rules each kit `PreToolUse` hook runs through a wrapper (`runtime.py --internal-kit-hook`): it runs the hook within its own timeout and asks the rules about the new input before the agent gets it. If the rules refuse it, the call is blocked. An answer that names `updatedInput` but cannot be read is refused too.
- OpenCode: the rule plugin runs a second time after the kits' plugins, asking again only for a call whose arguments a plugin changed.
- sandbox-ai's plugin for OpenCode 2 and its extension for Pi do the same after the kits' modules, then freeze the call. In Hermes sandbox-ai's guard asks again for arguments a hook's `modify` changed.

**Hooks of Claude plugins.** A plugin's own hooks (`hooks/hooks.json`, or `"hooks"` in `.claude-plugin/plugin.json`) do not run while the managed hooks are on. `sandbox-ai plugins claude trust-hooks NAME@MARKETPLACE` approves them like a kit's hooks:

- It shows every hook and the full text of the files its commands name, and records the SHA-256 of the plugin's whole installed folder, its links included (their targets, never followed).
- The start then puts them after the kits' hooks, with `CLAUDE_PLUGIN_ROOT` set as Claude Code sets it: to a copy of the plugin's folder made for the run (`/sandbox/session/kits/plugin-hooks/N`, read again and approved by its own hash), never the plugin store, which can change after the start checked it. A plugin that changed while it was copied does not run.
- Only `"type": "command"` hooks can be approved. Without managed hooks Claude Code runs a plugin's hooks itself, as before.

**Hooks of Codex plugins, OpenCode 2 plugins.** A Codex plugin's hooks (as Codex reads them: `"hooks"` in its manifest, else `hooks/hooks.json`) never run unapproved.

- A start whose kits give Codex a plugin with hooks turns managed hooks on (`allow_managed_hooks_only`). `sandbox-ai plugins codex trust-hooks NAME@MARKETPLACE` approves them, with `PLUGIN_ROOT`, `CLAUDE_PLUGIN_ROOT`, `PLUGIN_DATA` and `CLAUDE_PLUGIN_DATA` set as Codex sets them.
- An OpenCode 2 plugin is code in OpenCode 2's own process: `sandbox-ai plugins opencode2 trust-hooks NAME@MARKETPLACE` approves the whole plugin; until then it is not loaded at all.
- An approval for one agent does not approve the plugin for another ([Codex and OpenCode 2 plugins](#kits-project-memory-and-plugins)).
- An approved Codex plugin with hooks and an approved OpenCode 2 plugin reach the sandbox as a copy made and checked at the start, as Claude's do.

**Limits**

- Claude Code runs the hooks that match a call in parallel. A kit hook may therefore run for a call the rules refuse, but its answer never overrides a refusal.
- OpenCode plugins run inside the agent's process and can do anything it can. The second check catches changed arguments, not a plugin that works around it. Approve only hooks you trust.
