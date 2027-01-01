# Other hosts

[Deutsch](de/hosts.md) · [Guide index](README.md) · [README](../../README.md)

Managing other machines and LXC containers over SSH.

**Contents of this page**

- [Other hosts](#other-hosts)
  - [Updating the hosts](#updating-the-hosts)
  - [Uninstalling on a host](#uninstalling-on-a-host)

**At a glance**

- **Add a host:** `sandbox-ai hosts add NAME user@host`, then `sandbox-ai hosts test NAME` checks SSH, its sandbox-ai version and its doctor.
- **Change a host:** `sandbox-ai hosts set NAME --ssh user@new --port N --identity FILE --description TEXT` (`""` takes an optional one out); `hosts add` of a name already there asks whether to change it.
- **A host that does not answer:** `sandbox-ai hosts test NAME` names what keeps it (a refused or locked key, a changed or unknown host key, no sandbox-ai there); on a terminal it asks once, fixes it and tests again, `--fix` does it unasked, `--json` carries the fix.
- **Every command that reaches a host does the same:** `hosts run`, `hosts update`, `session copy|move`, `presets`, `mcp copy`, `secrets send`, `login`, `kits`, `monitor` ask once, fix the connection (key, host key, sandbox-ai there) and run again; `hosts run NAME --fix -- …` does it unasked. A host without sandbox-ai is said as "not installed", not as an SSH failure.
- **Its keys:** `sandbox-ai hosts trust-key NAME` shows the old and the new host key's fingerprint and asks (`--seen FINGERPRINT` trusts exactly the one you saw, `--json` only shows); `sandbox-ai hosts key NAME` unlocks your key or puts it onto the host.
- **What a host lacks:** `hosts run NAME -- AGENT …`, `session copy` and `session move` (`--fix` unasked) make it there - an image, a toolchain, an MCP server, an identity - and send a secret only after its own question; `secrets send` sets the host's primary password on the spot.
- **Folders there:** `sandbox-ai hosts ls NAME [PATH]` lists a folder of the host (its HOME by default; `--files`, `--hidden`, `--json`) - what the app's and the web's Choose… show for a path on that host; links are named, never followed.
- **Work there:** `sandbox-ai hosts run NAME -- list` runs any `sandbox-ai` command on it, `attach` and `shell` open a terminal over SSH.
- **A host's start as HOST:NAME:** `attach`, `shell`, `pause`, `resume`, `stop`, `delete`, `rename`, `why`, `keep`, `limits`, `usage`, `devices`, `checkpoint`, `service` and `session attach|pause|resume|stop|delete|status|options|parts|duplicate|memory|files` run on the host for `HOST:NAME` (`sandbox-ai stop ct1:web` is `hosts run ct1 -- stop web`); so do `net` (`net allow ct1:web --allow-host H`), `secrets give|revoke|list --run`, `git-logins give|revoke|list --run`, `approvals blocked|decided|kinds|profile|all|allow|deny|history`, `mode` and `login give` (its `--host`). Only the start's own name counts, never an option's value (`--allow-host ct1:8443`); root's `stop USER:NAME` of a user of this machine stays that user's start.
- **Install and update:** `sandbox-ai hosts install NAME` puts sandbox-ai onto it, `sandbox-ai hosts update NAME` (or `--all`) updates it ([Updating the hosts](#updating-the-hosts)).
- **The app and the web interface** show every host's sessions and approvals next to your own.

## Other hosts

`sandbox-ai hosts` manages other machines (or Proxmox LXC containers, see
[PROXMOX_LXC.md](../../PROXMOX_LXC.md)) whose sandbox-ai this one controls over SSH.
The desktop app and the web interface use the same list.

```bash
sandbox-ai hosts add ct1 user@ct1.lan --description "Proxmox 101"
sandbox-ai hosts test ct1                 # SSH, its sandbox-ai version, its doctor
sandbox-ai hosts run ct1 -- list          # sandbox-ai list on ct1
sandbox-ai hosts run ct1 -- attach web    # into a session there (a terminal over SSH)
sandbox-ai hosts run ct1 -- shell web     # a shell of yours in it, under its rules
sandbox-ai hosts list                     # each host's sandbox-ai version and whether an update is there
sandbox-ai hosts install ct1              # sandbox-ai onto ct1 (this machine's copy; --download: its signed release)
sandbox-ai hosts install ct1 --system     # for every user there: as root over SSH, else with sudo
sandbox-ai hosts update ct1               # sandbox-ai update on ct1: old -> new version
sandbox-ai hosts update --all             # every host of the list, one after the other, and a summary
sandbox-ai hosts update ct1 --from-here   # this machine's copy instead of the release (no release server needed)
sandbox-ai hosts update ct1 --mode auto  # ct1's own update mode (sandbox-ai update mode there); hosts list shows it
sandbox-ai hosts uninstall ct1 --installation user   # the user's own sandbox-ai there; a system one stays
sandbox-ai hosts remove ct1
sandbox-ai llm share lms --key-to ct1   # an LLM server of this machine for every host ([For all hosts](#an-llm-server-for-all-hosts))
```

<a id="a-session-to-another-host"></a>
**A session to another host, with its state.** `sandbox-ai session copy NAME
HOST` takes a session to a host of the list in one command, so that the agent
continues its conversation there: its configuration (its options with what its
trusted project file added, passed with `--no-config`, so exactly this starts
there), its HOME with the agent's own session files, the project's agent memory
(`CLAUDE.md`, `AGENTS.md`, ..., Claude's auto memory), the checkpoints of its
workspace (`--no-checkpoints`: not) and its network approvals. A running
session is paused (frozen) for the moment of the snapshot, so that all of it is
consistent. The archive goes over SSH as the standard input of `sandbox-ai
session import -` on the host (it needs only sshd and a sandbox-ai with
`session import`, 0.1.193 on - no rsync or scp), which checks it as below with
its own dry run first, and `session resume` starts it there. `session move`
does the same, keeps the session paused here until it runs there, then stops it
here (its HOME stays until `sandbox-ai session delete`); a move that fails
there thaws it again. `--as NAME`: another name there. Folders that lie
elsewhere there are mapped with `--map /home/me/src=/srv/src` (repeatable; each
folder of a `--workspace` list, mounts, copies, rulesets and a preset's folders
alike). The workspace is mapped by default (the folder of that path there, a
clone or a shared folder); `--with-workspace` takes its files along (links,
sockets and devices left out and listed) into a folder there that is not there
yet or is empty. Logins and keys go along only with `--include-secrets`, asked
each time (`--yes` for scripts): whoever has them can log in as you; otherwise
the host uses its own login (`sandbox-ai hosts run HOST login AGENT`). The
network approvals - what you allowed with `sandbox-ai net allow` and the
approvals answered for its run, and what was allowed "always" for its project -
are shown and granted again there only with `--grant-approvals` (asked; as
`--allow-host` and `--allow-tcp` options of that one session, never for the
project there). What its run released *for the run* and the stop did not save
(the list its next resume asks about) goes along as well and is asked about at
the next `resume` there (`--again` releases it, `--no-again` forgets it).
`--check` only checks, and it is light: a small archive of the configuration goes (never the HOME) with the sizes
that are coming, and the host looks at the folders it needs (the one that stops it is named, not a bare
"Permission denied: '/mnt/ext'" of a folder far above), the room on its disks (what is needed and what is free), the
name and the launcher's dry run, in a time that is bounded (180 s); nothing is paused, nothing kept there. The real
copy does the same check first, before the session is paused or a byte of its HOME is sent. The state is packed and
sent in one pass (no archive is kept here, so no room is needed here; a transfer that stops moving for ten minutes is
ended); `--via-file` writes it into a file here first - the room for it is measured, and the session stays paused only
while it is written. What the tools fetch or build again - the download caches (`~/.cache/pip`, uv ..., npm,
Cargo's registry, Go modules, Gradle downloads) and build output (`node_modules`, `__pycache__` ...) - is not copied
(the bulk of a big HOME): the command says how much it left out, `--include-caches` takes it along. Models (Hugging
Face, PyTorch hub) and toolchains (uv's Pythons, rustup, nvm, the test tools' browsers ...) do go along, as the host may be offline, and
`gc` keeps them unless asked. A HOME that `gc --pack` packed is unpacked first. `--progress json`
says the phase (checking, transferring, importing, starting, cleaning) and the bytes and files done on standard error,
one object a line (`{"event": "progress", "phase": ..., "bytes_done": ..., "bytes_total": ...}`), as the desktop app
reads it for its progress bar; `--progress text` is the default on a terminal. On the host, `session import
--expect-bytes N --expect-workspace-bytes M` checks the room first. One copy or move of a session runs at a
time; ended with SIGTERM or Ctrl-C (the app's Cancel) it ends the connection and everything it started there, removes
its partial files and thaws the session, and what a killed one left (a staging folder, a pause) is taken away by the
next copy, move, import or duplicate. A session of that name on the host is refused; `--replace` deletes it
there first (a stopped one), its HOME there too. `--config-only` copies only the configuration, as before
0.1.193: started afresh there, a new conversation, nothing of its HOME (`session
plan NAME --json` shows what it starts with and the host paths it names); a
start there that fails leaves no session behind.

What its start names goes along too (0.2.91) - the copy starts there with `--no-config`, so nothing of it is left to the other machine's project file:

- **The project's own MCP servers** (`"mcp_servers"` of its trusted `.sandbox-ai.json` that its start names with `--mcp`) are registered there as that user's (`mcp import`, checked as `mcp add` checks one) before its check: under their own name, or `NAME-PROJECT` when that host has another server of the name (never replaced; the copy's `--mcp` and `--mcp-*` options name it so). One defined the same there is used as it is. Said: `registered on HOST: fetch, search`.
- **Your own MCP servers** (`mcp.json`) the start names are registered there when that host has none of the name.
- Their folders follow your `--map`; an image server's image is pulled there by its digest, or sent from here when it cannot be pulled; a secret they need is offered as the start's own (sent after its own question, or typed there).
- **The project's ruleset** and a `--rules` file of this machine (a Board start's) are kept there (`rules receive`) and given as `--rules`.
- `--check` plans the servers there and registers nothing (its dry run leaves them out). An archive (`session export`, a copy relayed from another host) carries them: its import registers them where it keeps the session (archive version 4: an older sandbox-ai refuses it, and a copy offers its update).

Where its folders go there is settled before anything is sent (0.2.87):

- The target host is asked about every folder the session names (`session import - --place`, nothing made).
- A folder that cannot lie at its path there (no such disk, not writable) gets a place below that user's HOME: the same path below HOME when it lay below yours, else its last parts; a folder there that has files is never taken for `--with-workspace` - a free one beside it (`NAME-2`) is proposed.
- On a terminal: one question with every place, Enter takes them, or `PATH` types another (checked on that host again).
- Without a terminal: a place that is clear and writable is taken and said in one line; otherwise nothing is sent and the one `--map` is named.
- `--plan-folders` only prints the plan as JSON; `--map` settles a folder beforehand (scripts).
- The same copy or move run again (after a break, or with `--replace`) goes to the place its first run made, never to a second folder beside it: the import notes that place (`transfer-places.json` in the state folder); `--replace` replaces the workspace's files there, the files that were there come back when it fails; a folder with anything else in it is never filled.
- The workspace's schedules (`sandbox-ai schedule`, workdir in or below it) go along once the session runs there: a move adds them there and pauses them here (one that was paused stays paused), a copy adds them paused; one of that name there stays; a board's, a preset's or one that waits for pushes elsewhere is named with what adds it; a timer that is off there is turned on with `--fix` or a yes.
- A workspace's files keep who may read and run them (never setuid, within your umask there; they belong to the user who imports); a file with holes (a disk image) stays one.
- A host whose sandbox-ai is too old for it (up to 0.2.86 without `session export -`/`import -`) is updated in place: one question on a terminal, `--fix` without one, then the same copy or move goes on; the app and the web interface offer Update there.
- Network approvals to grant again are named in the question, and what is asked again there (answers "for the run") is said.
- A disk too small says what did not fit, how much is free and what leaves it out (`--map PATH=FOLDER`, `--no-checkpoints`).
- A session of that name there: asked on a terminal (another name, or replace); without one refused before anything is sent (`--as`, `--replace`).
- `session move --delete-source` deletes the session here once it runs there (every file was checked there); a terminal is asked at the end, No first; a script leaves it stopped here.
- Links that stay inside the workspace or HOME go along as links; one that points outside, an unreadable file and a name the target's disk does not tell from another (macOS: `Case.txt`, `case.txt`) are named.
- `session move --delete-source` keeps a HOME whose entries did not all go along: asked on a terminal with that said, stopped and kept without one.
- `session move|copy ... --finish` starts what an earlier move or copy imported there and did not start (its start failed, or the connection ended), then a move stops it here; nothing is sent again.
- Its kits (`--kit NAME`) go along: packed where the session is (`kits pack NAME --json`), kept by the target (`kits receive --json`); a kit of that name there with other content stays and is said.
- `HOST:NAME`: a secret only the session's host keeps is sent from there after its own question (`secrets send NAME TARGET --from HOST`: a pipe of this machine between `secrets relay NAME` there and `secrets set` at the target - never this machine's disk, arguments or logs). A locked store there and a missing primary password at the target are asked and done by the send.
- A locked secret store at the target is opened before anything is sent (its password typed here, into that host); without a terminal: refused with that host's `secrets unlock`.
- A relayed move holds the session paused on its host until it is stopped there (`session export NAME - --hold`); when anything fails it is thawed again.
- An older sandbox-ai: a source before 0.2.87 cannot send a state and is refused before anything runs (`hosts update HOST`); an older target keeps the state but makes no links - said.
- What the host says while the session starts there (an image built first) is passed on as it comes.
- App: the dialog's fields show the places proposed, changeable or chosen from the host's folders (…). Move offers *Delete it here afterwards*. Web: Starts, To host… - the same plan, a field per folder with Choose… (the target's folders), then Copy or Move; lacking secrets, a locked store and an older host are fixed in the card, then it goes on.

**Does a sandbox on a host go on when the app is gone?** Yes. A start on a host
(the app's terminal tab is `ssh -tt HOST sandbox-ai AGENT ...`, a copy or move
resumes it with `session resume`) runs as a session: its supervisor is started in a
session of its own, with no terminal and no pipe of the connection (its output goes
to its `supervisor.log`), and the tab only attaches to its tmux. Closing the app,
the tab or the connection hangs up the attach, never the sandbox; `sandbox-ai
hosts run HOST -- list` shows it running, `attach` brings the terminal back. Only
a start that is not a session (`--no-tmux`, a one-shot `-p` task) ends with its
terminal. What can still end one is the host itself: without *linger* systemd
stops your user session at the last logout there - and rootless Podman with it.
A start made over SSH on such a host says so once (`loginctl enable-linger USER`
on that host fixes it; `sandbox-ai doctor` there checks it too).

State is the default of copy and move because "move a sandbox to another
system" means the agent goes on where it was: a copy of only its configuration
starts a new conversation and leaves the memory and checkpoints behind.

The conversation goes on by itself where the agent has a "continue the last
one" of its own (`sandbox-ai resume`: Claude Code, Codex, OpenCode, OpenCode 2,
Hermes, Qwen Code, Goose, Pi, oh-my-pi, Mistral Vibe, ZCode; Letta Code goes on with the project's last one
anyway). DeepSeek Harness, OpenHands and nanobot have none: their sessions go
along in the HOME and are listed in their own session list there, to be chosen.

<a id="a-session-as-an-archive"></a>
**A session as an archive, imported anywhere.** `sandbox-ai session export
NAME OUT.tar.gz` writes the same state into one archive (see below; for a
session with its configuration, memory, checkpoints, approvals and, with
`--with-workspace`, its workspace's files) with a `manifest.json` that names
its version and every file with its size and SHA-256. `sandbox-ai session
import FILE [--as NAME] [--map LOCAL=REMOTE]...` takes it on any machine, also
one that is not in your hosts (`-` reads the standard input), as a stopped
session that `sandbox-ai resume NAME` continues, conversation and all. The
archive is untrusted input, wherever it came from: it is read as a stream and
never extracted by tar itself - only folders and regular files below its one
top folder are taken (an absolute path, `..`, a link, hard link, device, FIFO or
sparse file refuses the whole archive); each file is written with `O_EXCL` and
`O_NOFOLLOW` into a private staging folder, its mode cut to your own
read/write/execute bits (no setuid, setgid or sticky bit), within the export's
limits (one file 4 GiB, 64 GiB and 500 000 files in all, tar headers 1 MiB) and
keeping 512 MiB free on the disk; every file must match the manifest, and every
checkpoint's content its SHA-256 name. Its configuration is checked as a start
is: an agent this sandbox-ai has, options that parse, no option a session never
saves (`--state-dir`, sockets, its pod, its name: refused), its folders mapped,
and the launcher's own dry run (the administrator's policy, the security mode,
private locations, devices, the network) before anything is kept. Options that
give the sandbox secrets of this machine (`--api-key`, `--env`,
`--secret-env`, `--git-token-*`, `--auth-file`, `--copy`, ...) or folders of it
other than its workspace are listed and asked first (`--yes` for scripts).
The memory goes into the project's memory store there where that has none of a
file (one the project has differently there stays: it is the project's, and
named); the checkpoints into that project's checkpoint store as the new
session's (`sandbox-ai checkpoint list NAME`). `--check` checks and keeps
nothing; `--no-workspace` leaves the archive's workspace files out (it starts
on the folder there); `--replace` replaces a stopped session of that name;
`--grant-approvals` as above. The canaries planted in its HOME never go along
(the sandbox there gets its own).

<a id="a-duplicate-of-a-session"></a>
**A duplicate here.** `sandbox-ai session duplicate NAME NEW` makes a second
session of this machine from the state of NAME, through the same export and
import: its own HOME (a copy, with the agent's session files: it continues the
same conversation) and name, its memory and checkpoints; both can run. What one
changes, the other does not see: the HOME, the conversation, the saved options
(`resume`, `session options`), the checkpoints and the agent's memory are each
one's own (a duplicate that works in the original's folder keeps a memory of its
own, copied from the project's; the original's and the project's stay as they
are). The working folder is your choice (the dialogs and the web offer the three):
the same folder, shared (the default; one line on standard error says that both
agents change the same files); `--with-workspace` copies it (beside it as
`WORKSPACE-NEW`, or `--folder DIR`); `--folder DIR` alone uses another folder,
nothing copied. A folder that is not there is made first, before anything is
paused, and removed again if the duplicate fails; what named the old folder
(`--workspace`, `--mount`, `--mcp-mount`, `--preset-value`) follows. Shared, as
long as both work in one folder, is what belongs to the *folder*: its files, its
project file `.sandbox-ai.json` (what the Board's Apply writes), and the
project's always-approvals and allow-lists; the start says so. The Board shows
each of two sessions of one folder with a board of its own, made from the options
it starts with. Not started: `sandbox-ai resume NEW`. Logins and approvals as
above (`--include-secrets`, `--grant-approvals`, asked).

The desktop app's Sessions page and Board have *Copy to host…*, *Move to
host…* (the check box *With its state*), *Duplicate…*, *Export with state…* and *Import…*; the web
interface's start rows *Duplicate* and *Export*, its sessions list *Import*.

```bash
sandbox-ai session move web ct1 --map /home/me/src=/srv/src   # conversation, memory, checkpoints there; stopped here
sandbox-ai session copy web ct1 --with-workspace --check      # its files along too: only checked
sandbox-ai session copy web ct1 --config-only                 # only its configuration, a new conversation there
sandbox-ai session copy ct1:web local                         # a host's session to this machine (relayed here: export there | import here)
sandbox-ai session move ct1:web ct2 --as web2                 # host to host through this machine: neither needs the other's key
sandbox-ai session export web ~/web.tar.gz --with-workspace
sandbox-ai session export web - | ssh box sandbox-ai session import -   # OUT -: the archive on standard output
sandbox-ai session import ~/web.tar.gz --as web --map /home/me/src=/srv/src --check
sandbox-ai session import ~/web.tar.gz --as web --yes --checked SHA256   # exactly the archive the check read (its manifest_sha256)
sandbox-ai session import ~/web.tar.gz --as web --map /home/me/src=/srv/src --grant-approvals
sandbox-ai session duplicate web web-try --with-workspace     # a second one beside it
sandbox-ai session duplicate web web-try --folder ~/work/web-try   # works there (made if missing), no copy
```

<a id="a-new-sandbox-from-a-session"></a>
**A new sandbox, or a preset, from a session.** What a session started with - its
agent, options, what its trusted project file adds, MCP servers, toolchains, kits,
limits, workspaces - is its settings. `sandbox-ai session new-from NAME` prints
the command line of a *new* session with them (a HOME and conversation of its
own: `duplicate` takes those along): `--name NEW` (default `NAME-2` ...), the
workspaces of NAME, or `--without-workspaces` (it works in the folder you start
it in), or `--workspace DIR` (repeatable) instead of NAME's; `--start` starts it.
The project file is not read again (`--no-config`: its settings are in the line).
Left out and said: what belongs to the old run (its name, sockets, pod, HOME
folder); a VPN lent by another run is refused. `sandbox-ai session preset NAME
--as ID` writes a preset of yours (`~/.config/sandbox-ai/presets/ID.json`) from the
same start: each folder - the workspaces (not with `--without-workspaces`), mounts,
MCP servers' folders - becomes a value (`{workspace}`, `{mount}` ...) with this
machine's path as its default, so it starts as it is here and asks for another
folder elsewhere; a ruleset is kept beside it (`ID.rules.json`). Never in it: logins
and what a preset may not set, a value that looks like a credential (a secret is
named, never given); what is left out is said and noted in the preset. Both take
`--host HOST`: the session there, the new session or preset there, and `--json`.
In the desktop app the right click on a session (Sessions page) or a terminal tab
has *New from this sandbox*: the same two, a new project on the Board seeded with
its start, and *Save as preset…*. The web interface has *New from…* on a session's row: its
command line first, then *Start it* (its workspaces or one folder there) or *Save as preset*.

```bash
sandbox-ai session new-from web --workspace ~/src/other --name web-other      # a line to run, or add --start
sandbox-ai session preset web --as web-setup --title "Web setup"               # then: sandbox-ai codex --preset web-setup
```

<a id="a-sessions-memory-and-files"></a>
**A session's memory and files.** Read only, for a start that runs, is paused,
or stopped with its HOME kept (`sandbox-ai list`); the same in the app (the
Sessions page: *Memory…*, *Session files…*) and the web interface (a start's
row: *Memory*, *Session files*).

- `sandbox-ai session memory NAME` lists the agent's memory: its memory file
  (`CLAUDE.md`, `AGENTS.md`, `QWEN.md`, ...) and its auto memory (Claude's
  `MEMORY.md` index and each memory file), with size and time. While the start
  runs or is paused it is the live copy in its HOME; once it stopped, what went
  back to the project's memory store (`~/.local/state/sandbox-ai/memory/`); the
  first line says which. `--from home|store` chooses, `--file F` shows one file
  (its name as listed), `--all` every one, `--raw` only the text, `--json` all
  of it as JSON.
- `sandbox-ai session files NAME` lists the agents' own session files in its
  HOME: Claude Code's `~/.claude/projects/*/*.jsonl`, Codex's
  `~/.codex/sessions`, OpenCode's database and storage, Pi's
  `~/.pi/agent/sessions` - and, marked as not verified (the folder each one's
  review names, the files taken as they look), DeepSeek Harness, nanobot,
  Letta Code, OpenHands, Hermes, Qwen Code and Goose. `--file F` shows one as a
  conversation: user, assistant, tool calls and results with their times, long
  tool input and output shortened unless `--full`; `--raw` the file as it is.
- `sandbox-ai session files NAME --search PATTERN [--text TEXT] [--case]`
  searches them where the start is (with `--host` there): the names by the
  desktop app's file manager's patterns - `*` any characters, `?` one, `[abc]`
  one of them, `**` any folders (`.claude/**/*.jsonl`), a part of the name
  without a wildcard - and with `--text` the files that hold it, each with its
  line and the part of it around the text. Bounded (1000 files, 16 MiB of one
  file, 256 MiB in all, 60 s; each limit reached is said), binary files not
  looked into, a file marked as a login or key found by its name only. The web
  interface's *Session files…* has the search.
- **Logins and keys are visible by default.** A file that looks like one - by
  its name (`~/.git-credentials`, `.netrc`, an agent's login file, gh's,
  Docker's and Kubernetes' logins, Letta's provider keys, a name with token,
  secret, credential or password in it) or, in the memory, by its content (a
  private key, a placeholder of a secret the launcher gave) - is listed like
  every other file, with its name, size and date, and marked (*LOGIN OR KEY*,
  `"secret"` in the JSON: why). Its text is shown only when you ask:
  `--file F --show-secret` (`--raw` too; without it a terminal, the app and the
  web interface ask first, No first, with a warning). `--hide-secrets`, or `sandbox-ai defaults set
  hide_secrets true` (Settings > Privacy: *Hide logins and keys in file
  views*, in the app and the web interface), leaves them out of the lists as
  before; the list says how many. The app's *Files* page always lists every
  file of a folder, logins and keys included.
- `sandbox-ai session export NAME OUT.tar.gz` writes the start's
  `session.json`, `exit.json`, `supervisor.log` and its kept HOME into a new
  archive (never over a file that is there) - for a session also its state:
  its configuration, memory, checkpoints (`--no-checkpoints`: not), network
  approvals, with `--with-workspace` its workspace's files, and a
  `manifest.json` with every file's SHA-256 ([a session as an
  archive](#a-session-as-an-archive); a running session is paused for the
  moment, logins and keys left out of the checkpoints too: skipped there, so a
  restore keeps them). An archive is made to be passed
  on, so by default left out, and listed by name in the output and the
  archive's `export.json`: the agents' logins, keys and anything named like a
  login, files holding a placeholder of a secret the launcher gave - and
  always links, sockets and FIFOs. `--include-secrets` takes the logins and
  keys in (asked first at the terminal; `--yes` for scripts; the app's and the
  web's *With logins and keys* ask too): whoever has such an archive can log
  in as you.
- `--host HOST`: a start of a host of `sandbox-ai hosts` (export: OUT is
  written there).

The HOME is the agent's: it is read without following a link (every
component opened with `O_NOFOLLOW`), regular files only, within limits per file
(16 MiB shown), in total and in number; every text is shown with its control
characters escaped, never as markup; `--file` takes a name of the listing,
never a path.

```bash
sandbox-ai session memory web                                   # its memory files
sandbox-ai session memory web --file .claude/CLAUDE.md --raw    # one, as it is
sandbox-ai session files web --file .claude/projects/-work/1f2e.jsonl --full
sandbox-ai session files web --file .letta/lc-local-backend/providers/auth.json --show-secret
sandbox-ai session export web ~/web-session.tar.gz
sandbox-ai session export web ~/web-full.tar.gz --include-secrets   # asks first
```

<a id="a-board-or-session-as-one-file"></a>
**A board or session as one file.** `sandbox-ai board export --session NAME
OUT` (or `--board FILE`: a board file, e.g. the app's board) writes one file, a
bundle, that recreates on another machine - or this one after a reinstall -
everything the start needs that exists only here, without this machine:

- the start (agent, options with what the trusted project file adds, agent
  arguments) and, for the app's board, the board itself (parts, places, labels,
  bridges, team);
- every folder as a placeholder `<folder:NAME>` with its path as the default,
  asked for at the import (`--map OLD=NEW`), never its contents;
- what it uses of yours: presets, MCP servers (as `mcp export` writes them,
  images pinned by digest; a project's own servers become yours), LLM servers
  (without a key), rulesets (their contents), kits (their files), image variants
  (their extension, not the image), your images' records, the loop guard of your
  defaults;
- by name only: secrets, host variables (`--env`), identities, VPN profiles;
- with `--images`: the MCP servers' and your images (`podman save`), so it works
  offline - then the bundle is a tar archive (`bundle.json` first, then
  `images/N.tar`); the agents' own images never (each machine builds them).

Format: one JSON document `{"schema": "sandbox-ai-bundle", "version": 1, "start",
"board", "folders", "values", "secrets", "env", "by_name", "withheld", "parts",
"images", ...}`. Never in it: a secret's value, a token, a password, a login
(`--copy-auth`, `--auth-file`, `--git-credentials`, `--git-token-file`,
`--local-config` and a login file copied in are left out and named), a sealed
VPN file, cookies or a HOME's contents; a value that looks like a credential is
withheld (`<text:NAME>`) and asked for at the import (`--value NAME=VALUE`). It
does hold this machine's paths and names: pass it on knowingly.

`sandbox-ai board import FILE` takes it in as passed on, not as yours: what a
passed-on preset may not carry is refused (a login or token read from a file, a
start's internal options, `--llm-traffic all`, `--vpn-bypass-*`, hidden
characters, a folder that is no placeholder, a ruleset path), MCP servers are
checked as `mcp import` checks them, archive members are data (only
`bundle.json` and `images/N.tar`, regular files, sizes and digests checked; no
path of their own, no link), and an image archive that names other images than
its own is never loaded. The plan comes first (`--check` writes nothing): what
is created, reused (the same is here), replaced, which secrets, identities, VPN
profiles and images this machine lacks (with the command to give each), and a
warning for each secret this machine has that the start hands on, and where to
(`--api-key` to a host, `--git-token-secret` for a server, `--secret-env` into
the sandbox, `--mcp-env`, `--service`, the key of an LLM server it brings): the
bundle's maker chose those hosts. Nothing is written before it is confirmed (`--yes` where nothing can ask). A part of the
same name that is defined otherwise is refused unless renamed (`--rename
mcp:OLD=NEW`) or replaced (`--replace mcp:NAME`); a folder whose default is a
private location only when you give it yourself (`--map`, warned about). The
imported board lies in `~/.config/sandbox-ai/boards/NAME.json`: `board list`,
`board show NAME` (its command line; `--check`: the launcher's dry run there),
`board delete NAME`; the app's Board shows it. `--host HOST` exports a host's
session (the file is written here) or imports on a host.

```bash
sandbox-ai board export --session web web.json             # a session, running or not
sandbox-ai board export --session web web.tar --images     # with its images: works offline
sandbox-ai board import web.json --check                   # the plan: nothing is written
sandbox-ai board import web.json --map '<folder:proj>=/srv/proj' --yes
sandbox-ai board show web --check                          # its command line and dry run here
```

The list lies in `~/.config/sandbox-ai/hosts.json`, next to `local` (this
machine). Each host is reached with your SSH keys:

- `BatchMode`: never a password prompt that hangs;
- the host key is learnt at the first contact (in
  `~/.config/sandbox-ai/known_hosts`, `~/.ssh/known_hosts` is read too) and
  checked strictly after that;
- each argument is quoted on its own, for `/bin/sh` started by path: the
  line ssh hands your login shell there is `/bin/sh -c '...'` with the
  script inside in characters every shell reads alike (the others as
  `\0NNN`, which sh's own `printf %b` turns back), so a login shell that is
  not POSIX (fish, csh, tcsh) never parses an argument;
- `--identity FILE` picks a key, `--port N` a port.

ssh refuses a key file that others can read ("UNPROTECTED PRIVATE KEY
FILE"). `hosts add` and `hosts test` (and the Hosts pages of the app and the
web interface) make such a key private (`chmod 600`), say which file and its
old mode, and try the connection again: the host's `--identity`, else your
`~/.ssh/id_*`, and a key ssh names as too open. Only regular files you own
are changed, never through a symbolic link (that one is named, with the
command); a `~/.ssh` that others can write to is named, not changed.

Nothing listens on the network on the hosts: they need sshd and sandbox-ai
only. Every command for a host runs `~/.local/bin/sandbox-ai` there when it
exists (the SSH user's own installation, where `install.sh` puts it), else the
`sandbox-ai` on the PATH of the SSH command: a terminal there finds the same
one, since `install.sh`'s PATH block in `~/.bashrc` puts `~/.local/bin` first -
but a non-interactive SSH command reads no `~/.bashrc` and found a system
installation in `/usr/local/bin` instead, so the app's commands and its Update
went to another sandbox-ai than the one a terminal there runs. `--command
PATH` names another place.

**Several installations on a host.** A host can have the user's own
installation and a system one (`install.sh` as root: `/usr/local/lib/sandbox-ai`,
its commands in `/usr/local/bin`), or a pip, pipx or package one beside them.
`hosts list` names each (`--json`: `installations`, each with its kind,
version and place, which one a terminal there runs and which one the commands
run; `differ` when those are two different ones): the version column is the
one the commands run, the others follow, e.g. `0.1.188 (user), up to date;
system 0.1.234`, and a terminal that runs another one is said.

### Updating the hosts

`sandbox-ai hosts update NAME...` (or `--all`) runs each host's own
`sandbox-ai update`: install.sh's update, checked against the release keys
of the installation there, as the same kind of installation. It prints the
old and the new version per host, what went wrong, and a summary;
`--version X.Y.Z` picks a release (an older one than the installed: with
`--allow-downgrade`, asked once on a terminal), `--jobs N` updates N hosts at a time,
`--json` is for programs. `hosts list` shows each host's version and whether
a newer release is there (the host's own `update --check`, kept for 10
minutes; `--refresh` asks now, `--cached` asks no host). After an update the
host's version is read again and kept at once: `hosts list --cached`, the
app's Hosts page and the web interface show the new one (before, the column
stayed empty until the next look). A host with the user's own and a system
installation updates the one its commands run (the user's own, as a terminal
there finds it); `--installation user|system` takes the other, `--installation
all` both; each result names the installation it updated.

| Installation on the host | What `hosts update` does |
|---|---|
| install.sh for a user (`~/.local/share/sandbox-ai`) | `sandbox-ai update --user` as that user |
| install.sh as root (`PREFIX/lib/sandbox-ai`) | `sudo -n sandbox-ai update --system --prefix PREFIX` with `--sudo` or the host's setting (`hosts set NAME --update-sudo on`, or `hosts add ... --update-sudo`); without it, it says so |
| a git checkout | `sandbox-ai update --yes` there, as its user: `git pull --ff-only`, then `./install.sh --from .` (no `--version`: a checkout follows its branch) |
| pip, a package (pyz, AppImage) that replaces itself | its own `sandbox-ai update`; one that does not: nothing - it names the installation and the way to update it (pip, the release page), or to install it with install.sh |

`sudo -n` never asks for a password. When sudo there wants one, `hosts
update` says so and, from a terminal, runs the update there with `ssh -t ...
sudo`, where sudo asks; the app and the web interface open it in a terminal
tab. A rule in sudoers (`NOPASSWD` for that one command) spares the
question. `--no-sudo` never uses sudo, whatever the host's setting (`hosts update` skips it anyway when the SSH user is root), and
`hosts install NAME --dry-run` only says what it would do: for the user or the system, as root or with sudo. This machine updates with `sandbox-ai update` (`--all` leaves it
out).

`sandbox-ai hosts update NAME --from-here` installs this machine's copy of
sandbox-ai there instead of the signed release, as the same kind of
installation (the user's own, or for every user under its prefix, with sudo as
above): for a host that cannot reach the release server, or before a release
is published. It takes no `--version` (it is this machine's version); `hosts
install NAME --from-here` is the same for a host without sandbox-ai. When this machine's copy
is a pip installation (no install.sh tree to send), the signed release of its version is
downloaded and checked here and sent instead (`--download`: its install.sh and keys).

On a terminal, `hosts update` asks once and goes on when the host needs sudo
(`--sudo`) or has no published release to take (`--from-here`); `--mode` on a
host without update modes updates it first. `hosts install` installs the tools
the host lacks (bash, tar, gzip, python3) with its package manager after one
question; `hosts test` and `hosts add` offer the fixes the host's doctor found,
`hosts list` the fixes of the SSH problems it shows.

### Uninstalling on a host

`sandbox-ai hosts uninstall NAME` removes sandbox-ai there with the host's
own `sandbox-ai uninstall`, run by the command of the installation chosen (so
that exactly that one goes): `--installation user` the SSH user's own (its
command links, its folder, its PATH block in `~/.bashrc`; a system
installation is left and is the one that runs from then on),
`--installation system` the system one (root's: with `sudo -n` when the SSH
user is no root; when sudo wants a password, from a terminal it asks there,
and the app and the web interface open a terminal tab). A host with one
installation needs no `--installation`; with two, it names both and removes
nothing. First the host's own table of what goes (its `uninstall --dry-run`;
`--dry-run` shows only that), then a question here (`--yes` answers it; without
a terminal nothing is removed unless `--yes`). `--purge`, `--secrets`,
`--mcp-data` and `--stop-running` are the host's own `uninstall` options:
`--purge` removes the SSH user's sandbox-ai data there too, `--secrets` (with
`--purge`) its secrets and logins, which cannot be recovered; `--purge` is
refused with sudo (it would remove root's data). The host stays in the list
(install again with `hosts install`) unless `--remove-from-list`. This machine
is never removed this way (the app runs from it): `sandbox-ai uninstall` in a
terminal here. In the app: Uninstall… on the Hosts page (and in the list's
right-click menu), with the installation, the options and the host's table in
one dialog; in the web interface: Uninstall… in the host's row. A host whose
sandbox-ai is a pip installation or a package only: its own `sandbox-ai uninstall` runs there
in a terminal (asked once; it asks before it removes the program).
