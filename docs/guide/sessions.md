# Sessions and project setup

[Deutsch](de/sessions.md) · [Guide index](README.md) · [README](../../README.md)

Names, detaching, keeping and resuming a start; tmux mode; project configuration and the wizard.

**Contents of this page**

- [Every start: names, detach, keep, resume](#every-start-names-detach-keep-resume)
  - [How sessions are identified](#how-sessions-are-identified)
  - [Disk space: what sandbox-ai keeps, and gc](#disk-space-what-sandbox-ai-keeps-and-gc)
  - [Adding to a running sandbox](#adding-to-a-running-sandbox)
- [tmux mode](#tmux-mode)
- [Project configuration and wizard](#project-configuration-and-wizard)

**At a glance**

- **Every start has a name** and is listed by `sandbox-ai list`; Ctrl-b d (or closing the terminal) detaches, the agent keeps working, `sandbox-ai attach NAME` goes back in.
- **Stop and resume:** `sandbox-ai stop NAME` ends a start but keeps its HOME and options; `sandbox-ai resume NAME` brings it back, and the agent continues its conversation. `sandbox-ai delete NAME` removes it (on a terminal asked once - a running one is stopped first after its own question; `--yes` in a script).
- **What a resume lacks:** `sandbox-ai resume NAME --fix-plan` prints it as JSON (as a start's `--fix-plan`, with the resume's options; nothing made or started). The app and web interface ask once before Resume, fix it on that host, then resume.
- **A session that does not run:** `attach`, `shell` and the live commands (`net`, `mode`, `workspace add`, `toolchain attach` …) ask once on a terminal, resume or start it, then go on; `--fix` answers yes without a terminal, `--json` names the words that start it. The same for a paused sandbox (`browser`, `tor`, `kits`, `mcp start`, `bridge`, `secrets`, `usage`, `net show`). A start under a paused session's name continues that session.
- **Paused by a canary:** `list` says `paused by a canary` (`--json`: `paused_by`, `canary`). Resuming or restarting it is your explicit answer: a terminal question that names the canary (No first), or `sandbox-ai canaries resume NAME`; never `--fix`, `--yes` or a script (`canary-paused`). `stop` and `delete` end it as ever; after a `stop` the mark stays (`stopped; a canary had paused it`) and the next `resume` still asks. A copy, move, duplicate or export asks the same question, and the copy arrives marked. It never resumes the paused session: only the canary answer does. `session new-from` and `session copy --config-only` take its settings alone (no conversation, no HOME): one line says a canary had paused the source, and with `--start` the question comes before the start. See [canary files](security.md#canary-files).
- **Only a restart gives it:** a live attach that needs a new start asks "restart it now?" (No first) and restarts right there; a kept start whose folder is gone offers to make it again, empty.
- **A newer image:** a running session keeps the image it started with; it is never restarted unasked. Once its image is built anew (the update timer, `outdated --update`, which asks once to restart them), `list` says "runs on an older image" (`older_image` in `--json`) and `sandbox-ai resume NAME --restart` takes the new one; the app and web interface have **Restart with it** (a canary's pause is asked about first).
- **`session import` asks** on a terminal when a session of that name is here (replace it, or another name) or its workspace's path is not (the folder it lies in here); scripts: `--replace`, `--as NAME`, `--map WORKSPACE=FOLDER`.
- **A folder that overlaps the workspace** is refused by `workspace add` for a stopped start too; a resume with one kept from before offers to start without it (`workspace:DIR` in the plan).
- **A project file that is not trusted:** `keep` and `rules reload` show it and ask to trust it in place, then go on.
- **What you kept "always" and a restart:** a session started with `--no-config` (or another `--config`, or restarted with `--last-config`) does not read the project file, so its restart lacks what `net allow --keep` kept there; it says so and `resume NAME --restart --take-kept` takes it in for that start (`--no-take-kept` starts without; the app and web interface ask). `sandbox-ai keep NAME --kept-always` lists it.
- **Disk space:** kept starts pile up; `sandbox-ai gc` removes the old ones ([Disk space](#disk-space-what-sandbox-ai-keeps-and-gc)); `--no-keep` leaves nothing for scripts.
- **A project's settings** live in `.sandbox-ai.json`; `sandbox-ai wizard` writes it ([Project configuration and wizard](#project-configuration-and-wizard)).

## Every start: names, detach, keep, resume

Every start of an agent has a name, is listed by `sandbox-ai list` and can be
managed by that name. Its HOME is kept, so a stopped start can be brought back
later: a new sandbox with the same options and HOME, in which the agent
continues its last conversation.

```bash
sandbox-ai claude -w ~/src/app                    # brisk-otter-lantern: in tmux, this terminal attached
# Ctrl-b d or closing the terminal detaches; the agent works on.
sandbox-ai list                                    # what runs or is paused, and the kept starts (also: ps)
sandbox-ai attach brisk-otter-lantern              # back into it
sandbox-ai shell brisk-otter-lantern               # a shell of yours in it, under the agent's rules
sandbox-ai shell brisk-otter-lantern -- git status # one command there; its exit status is the command's
sandbox-ai rename brisk-otter-lantern app          # another name; the run id stays
sandbox-ai pause app                               # freeze every process
sandbox-ai resume app                              # thaw it
sandbox-ai stop app                                # end it; HOME, options and logs are kept
sandbox-ai resume app                              # later: reborn, the agent continues its conversation
sandbox-ai resume app --restart -w ~/src/lib       # stopped and started again with /workspaces/lib added (kept)
sandbox-ai list --history app                      # start, exit, pause, resume, stop, rebirth, rename
sandbox-ai list --folders                          # the folders of every running and kept start: workspaces, HOME
sandbox-ai delete app --yes                        # remove it with its HOME
sandbox-ai gc --older-than 30 --dry-run            # kept starts unused for 30 days, and what would go
sandbox-ai claude --no-keep -- -p "review the diff"   # for scripts: the HOME goes when it ends
```

**Names.** A start without `--name` gets a codename of three words,
adjective-animal-thing, such as `brisk-otter-lantern` or `calm-heron-tulip`
(about 11 million of them, chosen with Python's `secrets`; one in use, kept, or
with a history, and a team's name, are skipped, and after a few tries a short
`-xxxx` is added). The workspace stays visible in `sandbox-ai list` (column
WORKSPACE). `--name-style project`, or `"name_style": "project"` in
`~/.config/sandbox-ai/defaults.json` (`sandbox-ai defaults set name_style
project`), names it `AGENT-PROJECT-xxxx` (`claude-app-3f9a`) as before: PROJECT
is `--project-name`, else the project file's `"name"`, else the main
workspace's folder name made fit for a name; `xxxx` is random. Existing starts
keep their names. `--name NAME` chooses the whole name. Team members keep
their names (`TEAM-AGENT`, the team's name is yours), and so do helpers and MCP
servers. Names have 1-40 letters, digits, `_`, `.` or `-` and
start with a letter or digit; `mcp-…` belongs to the MCP server sandboxes. A
name in use by a running, paused or kept start is refused with a hint
(`sandbox-ai resume NAME`, `delete`, or another name). `sandbox-ai rename OLD
NEW` changes only the name (`sandbox-ai rename OLD`, or `--codename`, gives it a
fresh codename): the run id (the sandbox's `$SANDBOX_AI_RUN`, its
control socket, connection logs, approvals and activity) stays. Every command
takes the name or the run id, and everything that shows a run shows its name
(`net list`, approvals, `activity`).

**Interactive starts are sessions.** A start from a terminal that runs the
agent's own interface (no prompt, no subcommand) runs as a detachable session
([tmux mode](#tmux-mode)): a supervisor in the background runs the sandbox,
your terminal attaches to tmux inside it (window `agent`, window `shell`).
Ctrl-b d or closing the terminal detaches; the agent works on, and
`sandbox-ai attach NAME` brings the terminal back. When the agent ends, the
command returns with its exit status.

Starting a session that runs already attaches to it: `sandbox-ai AGENT
--session NAME` on a terminal (and the app's Start) opens its terminal instead
of failing; a script still gets the error, and a paused one is told
`sandbox-ai resume NAME`. A second start while the first still waits for its
terminal attaches too (it waits with it). A start that is refused names what
it saw and what helps - `Session NAME is running with claude, not codex;
attach with: ..., stop it first: ..., or start under another name (seen: a
session of claude, in tmux, its supervisor (PID N) runs, its terminal is
there)`; one in the foreground of another terminal says that there is nothing
to attach to. A session that is listed as running without an agent (its tmux
session ended, its supervisor still runs) is stopped and started again by a
start of its name. `sandbox-ai session status NAME [--json]` shows the same
without starting anything. The desktop app looks before every start under a
session's name, on this machine or the start's host: the same agent's running
session is attached; another agent's, a paused one or one in the foreground is
said first, with *Attach to it* (*Continue it*), *Stop it and start*, *Start
as* a fresh name, or Cancel - and when the launcher refuses a start all the
same, its words stand in the line above the terminal and on the Board, with
the same buttons. Attaching to a session that still starts waits for
its terminal for as long as its start goes on (its supervisor says a new step
within 90 s - a start through Tor may take minutes). `sandbox-ai list` tells a
running session without its terminal apart: *running (starting)* while its
start goes on, *running (no terminal: see its log)* when it stays without one,
and *running (no agent: its tmux session ended; see its log)* - `--json` has
`"terminal": "starting" | "missing" | "ended"`, `attachable`, `attach_why` and
the end of its `supervisor.log` (`terminal_log`). When the agent's tmux session
ends, its sandbox ends too and records the agent's exit status; `attach` to it
says why it ended and how to continue it.

#### A shell in a running start

`sandbox-ai shell NAME` opens a shell of yours in the running start NAME, beside
the agent and without taking its terminal; `sandbox-ai shell NAME -- COMMAND
...` runs one command there and returns its exit status (`-n`/`--no-tty`: no
terminal there, for scripts and pipes: input to its end, output and error
output apart; the default when this terminal has none). The shell is under
**exactly the agent's rules**: it is started inside the sandbox by a small relay
that runs where the agent's tmux windows run (the same Firejail confinement,
seccomp filter and user namespace), so it has the user, `/work`, environment,
firewall, connection proxy and CA, mounts and resource limits of the agent's
own window `shell`, no capability, nothing of the host and no secret the agent
does not have. Nothing is `podman exec`'d into the container (which would carry
the supervisor's capabilities) and nothing runs privileged: only the
terminal's bytes and the exit status cross, as with `attach`. On macOS the
relay's client runs in podman machine's VM through `podman exec`, as attach's
does. Every shell is noted in the start's activity timeline ("shell opened by
the human", with COMMAND when one was given, and its end with the exit status),
so `sandbox-ai activity`, the report and Monitoring show it. It works for the
starts `attach` reaches (a start in tmux, running, Podman or Bubblewrap); a task
in the foreground has none, a paused start is resumed first, and a start made
by a sandbox-ai before 0.1.97 has its tmux window `shell` (`sandbox-ai attach
NAME`, Ctrl-b 1) until it is restarted (`sandbox-ai resume NAME --restart`).
Another host's start: `sandbox-ai hosts run HOST -- shell NAME`. The desktop
app's Sessions page and the web interface have a **Shell** button beside
Attach, which opens it in a terminal tab.

**Shells on the session's tab.** In the desktop app one small magic wand stands
right of the name on a session's terminal tab, before its [x]. Its menu (a
click on it, or Ctrl+Shift+T; the same entries are in the right click of the tab
and of a terminal, under *Shells, file managers and panes*) has:

- *Shell in the sandbox*: `sandbox-ai shell` (a shell *in* the sandbox, under the
  agent's rules);
- *Shell on the host* (its `>_` in red; the older name is **Session HOST Shell**):
  a shell *outside* the sandbox, with all your rights, on the host where it runs
  and in the folder the sandbox's process is in;
- *File manager: /work* and *File manager: ~/*: the app's file manager at the
  session's /work (its first workspace) and at its HOME.

An entry that cannot work is greyed out and says why (a session that does not
run, a host whose sandbox-ai is too old). A shell opens inside that same tab:
the agent's window stays the default view, each further shell adds one small
numbered icon after the wand (a host shell's red), a click on an icon shows
that shell, a click on the tab's title the agent again (Ctrl+Shift+S goes round
them), and a right click on an icon closes it or opens it in a window or a tab
of its own.

**Panes.** A terminal of the desktop app - a session's tab, a shell in the sandbox,
a host shell - can be split into panes, side by side and one below the other, again
and again: *Split right* (Ctrl+Shift+E) and *Split down* (Ctrl+Shift+U) in the wand's
menu and in the right click of the tab and of a terminal. The new pane is a shell
in the sandbox of the same session; *Split right with a shell on the host* (and
*down*) opens a shell on the host instead. Each pane has its own focus (its border
is in the accent colour; click it, or Ctrl+Shift+P goes to the next pane), its own
copy, paste and messages, and closes on its own (*Close pane*, Ctrl+Shift+W, or when
its shell ends well); the session's own terminal stays until its tab closes, the
last pane that closes closes the tab, and closing the tab ends every pane. Up to 12
panes in a view. Panes are not restored after a restart of the app (the session's
tab is).

**Moving panes.** The line between two panes lights up under the mouse: drag it to
resize them, double-click it to make them equal. Each pane has a grip (six dots: in a
shell's header, else at the top right of the terminal): drag it onto another pane's
edge to put it there, onto its middle to swap the two, or onto a pane of another tab
(the tab under the mouse opens). A click on the grip, and the right click, have *Move
left/right/up/down*, *Swap with…*, *Move to a new tab* and *Move to a new window*;
from there *Put back into TAB* (or the grip dragged back) returns it. The shell keeps
running all the way; the session's own terminal stays in its tab.

**What the sandbox may do on your terminal.** `sandbox-ai attach` and
`sandbox-ai shell` write what the sandbox sends to *your* terminal, whose
parser then acts on it. A filter on your side stands between the two
(`runtime.TerminalFilter`): text, colours, the cursor, erasing, scrolling,
modes and character sets pass, as do colours set or reset and the questions
a terminal answers with numbers or its own name
(the cursor's position, device attributes, a mode's state, the window's size, a
colour: interfaces wait for them). A clipboard text *set* (OSC 52) is held back
like the question for it, and said at the end of the command ("the sandbox
tried to put text on your clipboard 1 time"): what the sandbox puts there is
what you paste into a shell next. `SANDBOX_AI_TERMINAL_FILTER=clipboard` passes
it on to a terminal that asks or that you trust (the desktop app's terminal
tabs choose it, and ask you). Everything else is dropped whole and never
reaches the terminal: a question for the clipboard's text or the window's title,
titles, hyperlinks (OSC 8), notifications, the directory of the next tab (OSC
7), iTerm2's file transfer (OSC 1337), the font (OSC 50), printer and window
operations, every DCS, APC, PM and SOS string (Sixel, Kitty graphics, tmux
passthrough, DECRQSS, XTGETTCAP), C1 control characters, the answerback, and
sequences that are too long, malformed or cut off. When the sandbox asked for
your clipboard, the command says so at its end ("the sandbox asked your
terminal for the clipboard's text 2 times (OSC 52); the request was not passed
on"). `=strict` passes no question at all and no
clipboard text (an interface that waits for the cursor's position may then
stall); `=off` passes the bytes as they come, for a terminal you trust with
them. Output that goes into a file or a pipe is never changed (`sandbox-ai
shell NAME -- cat FILE > COPY`): only a terminal is a parser. A start in the
foreground (a task, `--no-tmux`, `sandbox-ai login`) has Podman's terminal, not
this filter.

**A command the agent's own are kept from.** The agent and every command it
runs are one user in one sandbox: a project's test suite, a build script or a
package's install script can read the agent's login (`~/.codex/auth.json`,
`~/.claude`), its transcripts and settings, and reach its terminal (tmux), its
hooks and its MCP relays as the agent itself does. File modes do not part a
user from itself. In the sandbox,

```bash
python3 -I /sandbox/runtime.py --untrusted -- npm test
python3 -I /sandbox/runtime.py --untrusted --write /data/out --env CI -- make check
sandbox-ai shell NAME -- python3 -I /sandbox/runtime.py --untrusted -- ./configure   # from the host
```

runs the command confined by the kernel (Landlock), for good and with
everything it starts: no access to the agents' state and the credentials below
HOME (`.codex`, `.claude`, `.config/gh`, `.ssh`, `.git-credentials`, `.netrc`,
`.npmrc`, `.aws` ...) nor to `/sandbox` and the supervisor's folders; the rest
of HOME read-only (what the agent's shell reads at its next start cannot be
changed by it); writable are the workspaces, `/tmp`, and what `--write PATH`
names; no way into the processes outside it (`/proc/PID/environ`, memory,
descriptors; from Linux 6.12 no signals either); where the kernel has the right
(Landlock's access right for a Unix socket's path), no connection to tmux, the
hooks or the MCP relays; and an environment without the run's secrets and
without anything named like a key, token or password (`--env NAME` keeps one). Files in HOME called like a secret (`key.pem`, `api-key.txt`, `token_cache`, `.env`, `id_*` ...: [what is searched, and what is not](security.md#the-sandboxs-isolation)) are searched for at the command's start and are no more readable than the fixed paths.
Its network is the sandbox's. `--check` in place of the command says what
holds on this kernel, and `sandbox-ai doctor` ("Landlock (--untrusted)") says
it for the host's kernel, which every sandbox shares. A kernel without Landlock, or one that still lets the command read the environment of the agent's processes (asked of the kernel when the command starts): the command is **not run**
("not run - the command cannot be confined"), never unconfined; what an older
kernel cannot keep it from is said in one line. How many files HOME holds
does not matter: only the folders on the way to the protected ones (`/`, HOME,
`~/.config` ...) are listed, never what lies below their other entries. Of one
such folder at most 10000 entries are made readable (dot entries and folders
first); a HOME with more has the rest unreadable for the command, said in one
line (`--check`: `"unreadable"`). A HOME reached through a link is protected
where it really is. This is the executor: whether
an agent sends its commands through it is the agent's choice (its copy of the
sandbox-ai skill tells it to, for code it cannot vouch for).

**Tasks stay in the foreground.** `-p`, `codex exec`, `opencode run`, a start
without a terminal (piped, from a script), `--no-tmux`, `--probe` and
`--dry-run` run as before: in the foreground, with their output and exit
status. They are listed while they run, can be paused, resumed and stopped by
name, and have a history; they cannot be attached. Their HOME is kept too (not a
probe's or a plan's), so
`sandbox-ai resume NAME` can continue such a task's conversation interactively.

**The HOME is kept.** By default a start keeps its HOME, its options and its
logs in `~/.local/state/sandbox-ai/sessions/ID/` when it ends: `home/` (the
sandbox's `/root`: conversations, settings, logins, what was installed there),
`session.json` (agent, options, agent arguments, name, run), `supervisor.log`
(a session's launcher output), `exit.json` (the last run's exit status),
`home-manifest.json` (see below). `--no-keep` (or `"keep": false` in the
project file) discards the HOME when the start ends, as every start did before
0.1.30: a fresh HOME each time means a compromised agent cannot leave anything
for the next start. It suits scripts and one-off tasks. `--keep` is the
default made explicit (it overrides a project file's `"keep": false`).
`--state-dir DIR` is a HOME of your own: it stays anyway, and the start keeps
no second one. Probes, plans and MCP servers keep nothing. The
[security mode](security.md#security-modes) `paranoid` keeps no HOME at all: every start
discards it, `--keep` and `--session` are refused, and a kept HOME is not
brought back under it; `high` keeps HOMEs. A kept HOME keeps its
[canary files](security.md#canary-files) from run to run (the same files and tokens).

`sandbox-ai gc` removes what is left over (sessions that ended without keeping
their HOME, and the MCP servers started for a start that has ended which no start uses any more - `--dry-run`
lists them first, a server you started yourself with `mcp start` is never one of them),
`sandbox-ai gc --older-than DAYS` also the stopped kept starts
unused for that long and the histories of names that are gone; `--dry-run` only
lists, `--json` for programs. With `"keep_days": N` in
`~/.config/sandbox-ai/defaults.json` kept starts expire: every new start removes
the stopped ones unused for more than N days (and says so), and `sandbox-ai gc`
uses N when no `--older-than` is given. **Without `keep_days`, kept starts expire
after 90 days unused**: `sandbox-ai gc` and its daily pass remove the stopped
ones with their HOME - never one that runs, is paused or orphaned, never one
whose last use is unknown - but only 14 days after that was first said
(`expiry.json` in the state directory): until then `gc` and `gc --dry-run` list
them ("will be removed from DATE on"), `gc --usage` and the app's Disk usage name
them, and a start says it once a day. To keep them: resume them, or
`sandbox-ai defaults set keep_days 0` (never expire).
`gc` also removes sandbox-ai's own pods that nothing runs in any more (left by a killed launcher or a
reboot), what such a start left of its [lent VPN tunnel](network.md#mcp-lent-tunnel) (its folder with the run's token;
macOS: its volume) and, on a Mac, its Cairn relay's volume (`sandbox-ai-cairn-RUN`, also one Podman kept while a
container still used it; never one of a live run), and names the running pods no start knows, with the command that ends them
(`sandbox-ai stop POD`). A start whose supervisor is gone while its pod still runs is **orphaned** in
`sandbox-ai list`: a session's terminal can still be attached to, `sandbox-ai stop NAME` stops and removes
its pod, and `sandbox-ai resume NAME` continues it with its HOME and its last conversation. Such a sandbox never
runs on with its network open: the sandbox's own supervisor watches its launcher (a lock in the run directory) and
cuts its network (the kill switch `all`) once the launcher is gone or its run directory was removed; a launcher whose
pod Podman cannot remove at its end (a full disk) cuts it itself, else kills the pod, and keeps the run directory;
the terminal that started a session does the same when its supervisor ends. Each says so (terminal, desktop,
`launcher.log`), and `sandbox-ai list` (below the table; `orphaned_why` in `--json`) and `sandbox-ai doctor` say
when and why the supervisor ended and whether the network was cut.

A session's supervisor runs in a session of its own and, on Linux where a systemd manager answers, in a systemd
unit of its own (`sandbox-ai-supervisor-RUN.scope`; root's in the system manager): closing the app, its terminal
window or the SSH connection it was started from, a restart of the web service or systemd-oomd ending one of those no
longer takes it along. Where no manager answers (a container, macOS) it starts as before. What still ends it is
your user manager at your last logout when linger is off: a start over SSH or from the app says that once and offers
`loginctl enable-linger`. A stop that has to kill a supervisor also kills what is left in that run's own unit.

The kill switch still reaches an orphaned run: `sandbox-ai net cut NAME MODE` (and `--all-runs`, the app's emergency
stop) asks the supervisor inside the sandbox through its control socket; when nothing answers there, the pod is
stopped instead, said and recorded - a cut or stop is reported only once confirmed. Lifting its cut (`off`) is
refused. `net show`, `approvals list` and `usage` work on it, marked as orphaned. What would widen its access
(`net allow`, `workspace add`, `approvals allow`, `git-logins give`, `secrets give`, ...) is refused with the reason
and the fix, since nothing supervises it: save your work, `sandbox-ai stop NAME`, then `sandbox-ai resume NAME`.

### How sessions are identified

A start is known by several names, each kept in a place of **the user who
started it**:

- **Its run id** (`claude-3f9a1c2b`, the sandbox's `$SANDBOX_AI_RUN`): one per
  run, new at every start and resume. The running launcher registers it in
  `$XDG_RUNTIME_DIR/sandbox-ai/runs/RUN/run.json` (`/run/user/UID/...`; without a
  runtime directory in the state directory's `runs/`): its PID, agent, workspace,
  name and Podman pod. Its control socket, connection logs, approvals and
  activity are filed under it.
- **Its start id and name**: a kept start (a session, or a task that keeps its
  HOME) has a directory `~/.local/state/sandbox-ai/sessions/ID/` with
  `session.json` (agent, options, name, its current run, its pod), `exit.json`
  (the end of its last run) and `home/`. The id is the name it was started with
  and never changes; `rename` changes only `"name"`. Every command takes the
  name, the start id or the run id. An MCP server sandbox is
  `~/.local/state/sandbox-ai/mcp/NAME/mcp.json` (`mcp-NAME` in the list).
  A renamed session's directory keeps the old name. The app shows it (*Session folder* in the row's tooltip and in the
  line below the list; `sandbox-ai list --json`: `directory`), running or stopped, on a host too, and offers *Look
  inside › Open in the file manager › Session folder* (this machine) and *Copy session folder path* (also for a host's
  session: its path there). A stopped session lists its workspaces and HOME there as well.
- **Its Podman pod**: `agent-RUN` (an MCP server: `agent-mcp-NAME`), labelled
  `sandbox-ai.run=RUN` and, for a session, `sandbox-ai.session=ID`, in **the
  user's own rootless Podman** (its storage in `~/.local/share/containers`, its
  runtime in `/run/user/UID`). `podman pod ps --filter label=sandbox-ai.run`
  shows them - as that user.

So everything is per user: `sandbox-ai list` reads your state directory, your
runtime directory and your Podman, and **root's `sandbox-ai list` sees only
root's own starts**, not those a user started (root's Podman is another store).
For root there is a view of every user:

```bash
sudo sandbox-ai list --all-users             # every user's starts that run, a USER column first
sudo sandbox-ai list --all-users --stopped   # also the kept ones (--mcp, -a and --json as in plain list)
sudo sandbox-ai list --user alice -a --json  # alice's alone ("user" and "uid" in each object)
sudo sandbox-ai stop alice:brisk-otter       # act as alice on her start (also: stop --user alice NAME)
sudo sandbox-ai logs alice:brisk-otter       # her start's blocked egress and file access
sudo sandbox-ai report --user alice brisk-otter -o /tmp/report.md
sudo sandbox-ai list --history alice:brisk-otter
```

`--all-users` and `--user` are refused for anybody but root, with the reason
(your own: `sandbox-ai list`). The users are those of the user database
(`/etc/passwd`, macOS's directory) that have a `~/.local/state/sandbox-ai`; a
user's own `XDG_STATE_HOME` elsewhere is not seen. The filters are those of
plain `list`: what runs, is paused or orphaned by default, `--stopped`,
`--mcp`, `-a` (`--all`), `--json`, `--no-trunc`.

How root stays safe while it looks:

The desktop app and the web interface run as their user and show that user's
starts; they have no all-users view. As root, completion offers the other
users' starts as `USER:NAME` after `stop` and `report`.

### Disk space: what sandbox-ai keeps, and gc

`sandbox-ai gc --usage` (`--json` for programs; the app: **Disk usage…** on the Sessions page) measures what
sandbox-ai keeps on this computer, without reading a file and within a time budget: every start with its HOME and
the HOME's biggest folders, the logs of each project by kind, the MCP servers, histories, `launcher.log`, the data,
cache and configuration folders, Podman (`podman system df`, and the images of sandbox-ai's a rebuild left without
a name) - and what each `gc` would free. It starts with a summary - one row per part, biggest first, with its
share, what `gc --caches --images` would free of it and how - then a table per part and what each `gc` command
frees, with the total; sizes are right-aligned, colour only on a terminal (`--no-color`, `NO_COLOR`):

```text
What sandbox-ai keeps here: 98 GiB (38 GiB in its folders, 60 GiB in Podman)  measured in 3.1 s

Summary  biggest first; RECLAIMABLE: what sandbox-ai gc --caches --images frees
  CATEGORY                SIZE  SHARE  RECLAIMABLE  HOW
  Podman images       58.9 GiB  60.0%      9.8 GiB  sandbox-ai gc --images (sandbox-ai's images a rebuild left
                                                      without a name); Podman counts 56.7 GiB reclaimable, ...
  Starts (kept HOMEs) 26.0 GiB  26.5%      7.2 GiB  sandbox-ai gc --caches; --older-than 7 frees 13.8 GiB
  Logs                 6.0 GiB   6.1%      4.2 GiB  sandbox-ai gc (compresses ended runs' logs)
  Podman volumes       1.1 GiB   1.1%            -  Podman counts 1.1 GiB reclaimable: podman volume prune ...
  Data                 1.0 GiB   1.0%            -  -
  ...
  --------------------------------------------------------------------------------------------------------
  Total               98.2 GiB   100%     21.2 GiB

Starts: 26.0 GiB in 34 start(s)  ~/.local/state/sandbox-ai/sessions
  NAME                 STATE             SIZE   CACHES  LAST USED    EXPIRES     BIGGEST IN HOME
  brisk-otter-lantern  stopped, kept   11 GiB  721 MiB  2 days ago   2027-02-12  proto-rerun 2.3 GiB, ...
  ...
What gc would free  nothing goes before you run the command
      SIZE  COMMAND                          WHAT
   9.8 GiB  sandbox-ai gc --images           8 image(s) of sandbox-ai's that a rebuild left without a name
   7.2 GiB  sandbox-ai gc --caches           the download caches (pip, uv, npm ...) in 25 stopped kept HOME(s)
   4.2 GiB  sandbox-ai gc                    about this much by compressing 5.6 GiB of logs ...
  13.8 GiB  sandbox-ai gc --older-than 7     or: 8 stopped kept start(s) unused for that long, with their HOME
  --------------------------------------------------------------------------------------------------------
  21.2 GiB  sandbox-ai gc --caches --images  Total: all of the above but the "or:" choices
```

`sandbox-ai gc --pack [--older-than DAYS] [--home NAME]` packs the HOMEs of stopped kept starts (opt-in; listed and
asked, or `--yes`) into one archive each beside it (`home.tar.zst` with zstd installed, else `home.tar.xz`): written,
read back whole and compared by a digest of every entry before the HOME is removed - links stay links, nothing is
followed. `resume`, `resume --review-home`, `resume --restore-home` and a start of that name unpack it first under the
start's lock (`gc --unpack NAME` by hand; `session files` and `session memory` ask to unpack it, and the app's and the web's Session files offer it); an archive that does not read back as packed stays and the start stops -
it never starts with an empty HOME. `gc --usage` marks a packed start and names what `--pack --older-than 30` would
pack.

**Transcripts compacted instead of deleted.** `sandbox-ai gc --compact-transcripts DAYS [--home NAME]` compresses
the agents' transcripts older than DAYS days in place - Claude Code's (`~/.claude/projects`, its subagents' too),
Codex's (`~/.codex/sessions`, `archived_sessions`) and Pi's: `FILE.jsonl` becomes `FILE.jsonl.gz` beside it (gzip
level 6: in every Python and `zcat`; real transcripts shrink about 4.7 times and read back at about 300 MB/s - xz
would save a quarter more but reads three times slower, and zstd is only in Python 3.14's standard library). Never
the newest of a conversation (the one resume continues) nor anything else there (Claude's auto memory stays as it
is); each file is written aside, read back whole and compared by length and SHA-256, and the original goes only while
it is still the same, unchanged file. That makes it safe for a running start too - its agent only appends to the
newest of a conversation, and a file written meanwhile is left as it was. `sandbox-ai session files` (the app's and
the web's Session files…), the export and resume read a compacted one as before; resume puts the newest back where
only a compacted one is left; `gunzip FILE.jsonl.gz` puts one back by hand. OpenCode's conversations are a SQLite
database: not compacted. Listed and asked first (or `--yes`).

**The storage check.** `sandbox-ai gc --check [--json]` measures what sandbox-ai keeps and lists what could be freed
- each with how much, the exact command and whether it is safe while starts run (empty the caches, remove build
output or toolchains, compact the transcripts, pack a stopped kept start unused for 30 days, what plain gc frees,
sandbox-ai's unnamed images, log folders not written for half a year) - and each start's growth since the last
check (a small history in the state folder; `sandbox-ai list --json` says each start's size then as `"storage"`).
Above `storage_threshold_gb` (5) it says "12.4 GiB could be freed …"; a start that grew more than `storage_growth_gb`
(2) since the check before is named. `--dry-run` applies and records nothing; `--home NAME` is the storage of that
start alone: its HOME by kind, the logs and checkpoints of its project, its growth, and every action for it (also
remove its transcripts older than 90 days, unpack, remove its project's log files not written for 14 days:
`gc --only --logs-older-than DAYS --home NAME`). Each command of the plan is a `gc --only ...` (that and nothing
else: no leftovers, no expiry, no log compression) or `gc --pack --home NAME`; in a terminal the check then asks which
to free (their numbers, `a` for all) and runs them. The app runs the check by itself at
its start and then weekly (`storage_check`: off, weekly, daily) and shows a notice above the threshold that opens
**Optimize…** (Sessions, and per host on the Hosts page): the plan with a checkbox per item and one
**Apply selected**, asked first. **Storage…** (an icon of a session's row, and its right-click menu) is the
`--home NAME` view of one start, also of another host's.

**What is precious, what is made again** (`sandbox-ai gc --report [--json]`). A kept HOME grows with what the tools
fetch, not with what matters: in a real one the download caches (uv, pip, npm, Cargo's registry, Go's module cache,
Playwright's browsers ...), models, toolchains and `node_modules` were most of 7.5 GiB, the conversations and memory
a few MiB. `gc --report` measures where the space is, per project and per start, and says for each what it is:
*precious* (conversations, memory, settings, logins, the shell's files - never removed by any cleanup), *the agent's
work*, and what the tools make again - *caches*, *models*, *toolchains*, *build output* - plus the archives of packed
HOMEs; below it what each `gc` command would free. The one classification behind it is `sandbox/state_classes.py`
(a path is regenerable only when it is named there, never inside anything precious, whatever its name); gc, packing
and the copying of a start use it.

- `gc --caches` empties the download caches of the stopped kept starts (the list is `state_classes.CACHES`; also what
  Go leaves read-only), `gc --caches --models` also the downloaded models (Hugging Face, PyTorch hub: large, slow to
  fetch again - listed first and asked, or `--yes`). A start that runs, or whose HOME is yours (`--state-dir`), is
  left alone.
- **Prune by default** (`prune_caches`, true; `sandbox-ai defaults set prune_caches false` keeps them): the caches a
  start made are dropped when it ends (the tools fetch them again at its resume), plain `gc` empties them in the
  HOMEs of the stopped starts, the daily pass in those unused for a week, and `gc --pack` leaves them out of the
  archive. A start ended by `sandbox-ai stop` (the app's Stop too) keeps them until plain `gc` or the daily pass: the stop
  holds the start's lock, and a start's end only cleans a HOME it can lock. A login a tool keeps inside such a folder
  (Hugging Face's token) stays when the folder is emptied. Why caches stayed before: only nine folders were named,
  opt-in (`gc --caches`, or `storage_caches_days` set), packing took them along, and Go's read-only module cache never
  went.
- `gc --keep-per-project N [--min-age DAYS]` removes, of each project's kept starts (by workspace), those beyond the
  newest N that are stopped and unused for `--min-age` days (14): listed with date, rank and size and asked first (or
  `--yes`; `--dry-run` only lists) - with their HOME, so their conversations too. Never a start that runs, is paused
  or orphaned, one on your own folder, or one without a project. The storage check offers it as an item (the newest 3,
  never ticked by itself); the app's **Optimize…** shows `gc --report` below the plan, per project.

`sandbox-ai gc --logs-older-than DAYS` removes the log folders nothing was written into for that long - projects that
are gone, or not used - with their reports; never one a registered run logs into (checked again right before each
goes). `--dry-run` names each with its project where a start or a history knows it, and whether that folder is gone;
`gc --usage` says what 30, 90 and 180 days would free. `gc` also removes the MCP root file systems
(`~/.local/share/sandbox-ai/mcp-rootfs/SHA256`) that no server definition, team or server state names and that are
older than a week - each is unpacked again from its checked archive when a server needs it. An MCP server's
`supervisor.log` and `mcp-calls.jsonl` rotate at 32 MiB while it runs (`NAME.TIME.gz` beside them, 256 MiB of those
per log); `gc` and its daily pass do the same for a server that does not run, and remove its decided approvals older
than 30 days. The web interface's `audit.jsonl` rotates at 16 MiB.

**Logs are kept 30 days.** `sandbox-ai gc` and its daily pass remove every log file nothing was written into for
longer than `log_days` days (default 30): the older parts, the logs of runs that ended, the shared logs of a project no
run uses - each file's last write is its newest record. Never the log a running run writes (its older parts do go),
and only under the state directory (a `--log-dir` elsewhere is yours). Without `log_days` in your defaults this starts
14 days after it was first said to you - by `gc`, `gc --usage`, the app's clean-up overview, or a start (once a day,
while the 14 days run); the daily pass in the background only notes that it found such logs (`state/log-days.json`).
`sandbox-ai defaults set log_days 90` keeps them longer, `log_days 0` until their size limits. A kept start keeps
its HOME longer (`keep_days`, 90) than its logs: `activity` and `report` of a start resumed after 30 days begin
then. The logs hold what the agent sent and received (bodies, conversations, commands), so a shorter time is also a
privacy choice. `gc --usage` says what compressing would free, measured on a sample of each kind of log. How much
less the logs take since 0.1.98 (reads summed, repeated bodies and downloads by reference, LLM requests as deltas):
[review 1](../../docs/reviews/state-logs-review-1.md), [review 2](../../docs/reviews/state-logs-review-2.md),
[review 3](../../docs/reviews/state-logs-review-3.md) (with the numbers behind "no database").

**Rebirth.** `sandbox-ai resume NAME` thaws a paused start; on a stopped kept
start it creates a new sandbox with the same options and HOME (a *rebirth*,
with a new run id, linked to the name in its history), and the agent continues
its last conversation: `claude --continue`, `codex resume --last`,
`opencode --continue` (each limited to `/work`, the same for every start), and
`--continue` for OpenCode 2, Hermes, Qwen Code, Pi, oh-my-pi, Mistral Vibe and ZCode, `goose session --resume`;
Letta Code goes on by itself, DSH, OpenHands and nanobot list their own sessions
to choose from. The
original agent options (from the command line, else the project file's
`agent_args`, e.g. `--model sonnet`) are kept before them up to the first
prompt; prompts, one-shot tasks (`-p`, `exec`, `run`) and conversation choices
(`--resume`) are not repeated. With `--binary` the original arguments are used
again. The project's `.sandbox-ai.json` is read again at every start.
`--session NAME` (the older form) starts a kept, named session, or brings a
stopped one of that name back; options given then are not applied (the
launcher warns and names them). With `--state-dir DIR` (given, or from the
project file) the session keeps that folder as its HOME, at every resume, instead
of one of its own; `--probe` starts no session, and the refusal names the option
and where it came from (the start's options, the project file, a preset). **Running processes are not checkpointed:**
what survives is `home/` and the workspaces. Processes, `/tmp`, the tmux
scrollback and files written elsewhere in the container are gone; a dev server
or a build the agent had started must be started again. "Last conversation" is
the most recent one in that HOME, so one started by hand in the `shell` window
takes precedence.

**A rebirth's options.** `sandbox-ai resume NAME` with launcher options after
the name changes the start's saved options for this rebirth and its later ones:
`sandbox-ai resume web --gui --cpus 4 --allow-host docs.example.org`. An option
with one value (`--cpus`, `--memory`, `--gui`, `--mode`, `--canaries` /
`--no-canaries` ...) replaces the saved one; a list option (`--allow-host`,
`--env`, `--rules`, `--allow-pypi` ...) adds its value (once). `--drop-option
OPTION` takes every value of OPTION out (a single one goes back to its
default), `--drop-option allow-host=example.org` one value; a mount or MCP
server added earlier can be dropped too. Host paths are made absolute from where
you run it. Before anything is saved, the start gets the checks of a new start
(the launcher's `--dry-run` with the changed options: the administrator's
policy, the security mode, private locations, the project file and its trust,
devices); refused, nothing changes, and a running start (`--restart`) is checked
before it is stopped. Not changed by a rebirth: its name, HOME (`--keep`,
`--state-dir`), backend and Podman service, `--config`, and its workspaces
(`--workspace` adds one, as `--mount` and `--mcp` add theirs). What the project
file sets is not among the saved options: change the file. A start whose saved
`--mcp` servers are no longer defined on this machine (taken out of
`~/.config/sandbox-ai/mcp.json`, or a project's own servers with `--no-config` saved) is refused
before anything starts, naming them and the way back without them: `sandbox-ai
resume NAME --drop-option mcp=SERVER`. On a terminal the resume adds them from
the catalogs (asked) or, No first, resumes without them; the app's and the web's question before a resume offer the same (`session options NAME --drop-option mcp=SERVER`). Every start refuses an MCP server that
no catalog defines up front (its dry run too), and a new session whose first
start fails is not kept: the same start, once fixed, simply runs again.

**What changed in the HOME.** A kept HOME is the one thing a compromised agent
could use to reach its next start: a line in `.bashrc`, a hook in
`.claude/settings.json`, a plugin or skill, an MCP server in `~/.claude.json`,
a git alias, an SSH configuration, a `.pth` file Python runs. So at every start
of a kept HOME the launcher records a manifest of these files (hashes, modes,
link targets, and the text of small files that hold no keys or tokens) in the
start's directory, outside the HOME, where the sandbox cannot reach it. When
the start is reborn, the HOME is compared with it and every change since the
last start is named before the sandbox starts; in a terminal you confirm with
Enter (or stop with `n`). `sandbox-ai resume NAME --review-home` shows the
differences instead of starting (`--json` for the app: `changes` with `path`,
`change`: added, removed, changed, mode or type, and `diff`). The manifest goes along with `session export`, `copy`/`move` with its state and `duplicate`: the first resume at the other end names what changed since the last start here. Changes you made
yourself, or that the agent made at your request (a setting, a plugin), are
expected; anything else is a reason to look before going on. Keys and tokens
(`~/.ssh/id_*`, `.git-credentials`, `.netrc`, ...) are compared by hash only
and never shown. What an agent's first start writes itself is not named: an
empty folder, OpenCode's `~/.config/opencode/.gitignore`, Hermes' default
`SOUL.md` and sandbox-ai's telemetry answer in its `config.yaml`, Qwen Code's
first `settings.json` and `extensions/extension-enablement.json`, nanobot's
workspace templates (`SOUL.md`, `USER.md`, `AGENTS.md`, `HEARTBEAT.md`,
`cron/jobs.json`), Pi's first `settings.json`,
Mistral Vibe's first `trusted_folders.toml`,
sandbox-ai's own note mod of Letta Code; Letta Code's report of loading its
mods (`mods/diagnostics/latest.json`) is never named, its `settings.json` is
compared without who it used last, the models chosen and the agents' ids;
nanobot's `config.json` is compared with what sandbox-ai's own settings make
of it at the start; a later change of them is.

**Pause and stop.** `sandbox-ai pause NAME` freezes the whole Podman pod (cgroup freezer) or,
with Bubblewrap, sends SIGSTOP to every process of the sandbox tree (for a
foreground task: below its launcher, which keeps your terminal); `sandbox-ai resume NAME`
thaws it; `sandbox-ai list` shows it as paused meanwhile. `stop` sends SIGTERM to the supervisor (or the task's launcher),
which runs the normal cleanup, including the Claude credential write-back;
MCP server sandboxes (`mcp-NAME` in the list) are stopped the same way.
Commands that change a start hold a lock, so a second one at the same time
fails with a message instead of launching twice. After a crash, `kill -9` or a
reboot the supervisor could not remove its Podman pod; the next rebirth
removes it, but only if the pod carries this start's label
(`sandbox-ai.session`); any other pod of that name is left alone and the
error names the `podman pod rm --force` command.

**History.** Each name has a small history in
`~/.local/state/sandbox-ai/history/NAME.jsonl` (start, exit with status,
pause, resume, stop, rebirth, rename, delete; time and run id each), shown by
`sandbox-ai list --history NAME` (`--json` for programs). A rename moves the
start's entries to the new name.

**The listing.** `sandbox-ai list` (or `sandbox-ai ps`) shows what runs or is
paused, every start whose HOME is kept (stopped ones too) and the running MCP
server sandboxes; `--all` (`-a`) adds the MCP servers that do not run. Each
start is followed by what belongs to it, indented with `├─`/`└─`: the MCP
servers and helpers it was started with or reaches, and a helper's own run
below its lead. A server several starts use is shown once, below the start it
was started for (else the first that uses it), and names the others (`also
serves NAME`); the MCP servers no listed start uses follow the starts.
`--flat` (`-f`) lists every row on its own. Running starts come first, the
newest first; STARTED says how long ago, as `docker ps` does; your HOME is
written `~`, and a workspace too long for the terminal is cut in its middle,
its start and last folder kept (`~/.local/…/work`, below on a terminal of 140
columns; whole with `--no-trunc` or `--wide`). MODE is the security mode
(`pentest` in Pentest Mode, `ask allow` after it for `--ask allow`, both red);
VERSION the sandbox-ai that started it - an older one than the installed is
yellow, and one line below the table says how to restart them (a running start
keeps the proxy and runtime of the version that started it). `--json` is unchanged:
every field, full paths and UTC times, in the registry's order.

```
NAME                           KIND     AGENT     STATE    MODE    VERSION  STARTED       HOME  WORKSPACE
opencode-tor-network-a3fb      session  opencode  running  medium  0.2.91   2 hours ago   kept  ~/c0de/tor-network
├─ mcp-search                  mcp      -         running  -       -        2 hours ago   -     ~/.local/state/…/work
└─ mcp-fetch                   mcp      -         running  -       -        2 hours ago   -     ~/.local/…/work  (also serves claude-sandbox-ai-public-20c7)
claude-sandbox-ai-public-20c7  session  claude    running  high    0.2.90   21 hours ago  kept  ~/c0de/sandbox-ai-public
peers-ng-session               session  claude    stopped  -       0.2.88   2 weeks ago   kept  ~/c0de/peers-ng
└─ mcp-yara                    mcp      -         stopped  -       -        12 days ago   -     -
mcp-demo                       mcp      -         running  -       -        an hour ago   -     ~/.local/state/…/work
claude-sandbox-ai-public-20c7 runs on an older sandbox-ai (0.2.90; installed: 0.2.91): sandbox-ai resume claude-sandbox-ai-public-20c7 --restart
```

On a terminal the table is coloured: the headers bold, NAME and KIND by kind
(session cyan, run blue, MCP server magenta, helper violet), STATE by state
(running green, paused yellow, orphaned and damaged red, stopped grey). `--no-color` (`-nc`,
or `--color=never`) turns colour off, `--color=always` keeps it when piped; a
pipe, `NO_COLOR` ([no-color.org](https://no-color.org)) and `TERM=dumb` mean
none, and `--json` is never coloured. A server records the start it was started
for in its `mcp.json` (`started_for`, since 0.1.78; older servers are placed by
the starts that use them). The members of a team (`sandbox-ai team`) are
shown below their lead. `list --json` gives each row's `listed_under` (the
start it is shown below, or `null`), a team member's `lead` (the lead's name),
and an MCP server's `serves` (the start it was started for first),
`started_for` (that start's name, or `null`) and `owner_recorded` (whether its
`mcp.json` says whom it was started for: `false` for a server of a version
before 0.1.78).

**The older forms** stay: `--session NAME` and `sandbox-ai session
list|attach|pause|resume|stop|delete` work as before, on the same starts (the
single command `sandbox-session` is removed).

Attaching never runs a tmux client on the host: the tmux server belongs to the
agent and could tell a connected client to execute commands. Instead a relay
inside the sandbox, behind Firejail, runs `tmux attach` on its own
pseudo-terminal, and `sandbox-ai attach` only exchanges terminal bytes and the
window size with it over `tmux/relay/attach.sock`. `sandbox-ai shell` works the
same way over `tmux/relay/shell.sock`: a second relay there starts the shell (or
the command) and only its bytes and exit status cross. The two sockets are
bound by the supervisor before the sandbox starts, in a folder that is
read-only inside it, and handed to the relays as open descriptors: no program
of the sandbox can put a socket of its own under their names and take your
keys or your command (the session's `tmux/` folder itself is the sandbox's to
write, and until 0.1.116 the sockets lay there). A relay that was ended leaves
a socket nobody answers on: attach and shell fail, they never reach another
process. A session started before 0.1.117 that still runs keeps its sockets
where they were. Each relay serves a bounded number of connections at once (16
attached terminals, 32 shells). `--session` cannot be combined with
`--state-dir` or `--probe`.

### Adding to a running sandbox

What a start option gives can mostly be given while the sandbox runs - by the
human only (the commands reach the run's supervisor over its control socket,
which nothing in the sandbox reaches). What would weaken a guarantee of a start
or come out different from a start is not offered live: its command says so in
one sentence and names the restart that gives it, **Restart with it**:
`sandbox-ai resume NAME --restart OPTION...` (checked as a new start first, a
start that would fail leaves it running; the HOME and the conversation are
kept). The app asks one question for it wherever it refuses a component for a
running session: "NAME needs a restart for X: restart it now with X? Its state
is kept; the agent continues." The full inventory with both ratings:
[docs/design/runtime-components.md](../../docs/design/runtime-components.md).

What a running start's sandbox has now, part by part, and each option's verdict:
`sandbox-ai session parts NAME [--json]`, `sandbox-ai session parts --all --json` (every running start in one process: `{"starts": [...]}`, the app asks a host this way) - each part as the start option it is
(`--toolchain go`), from its start (`start`, recorded in run.json at the start:
its command line with its project file's; a value of `--env` and `--mcp-env` is
never recorded) or given while it runs (`added`); what was taken out again is
not listed. The app's **Board** shows it on its parts while the project runs:
each value is **in the sandbox now** (●), **only in the options** (○, with
**Add now**: the Sessions page's own call and question for that kind), or
**waits for a restart** (◌, with why); one button, **Restart NAME with
them…**, asks the one restart question naming every value that waits for it.
What the sandbox got while it runs that no part holds is listed on the Agent
part (and the part of its kind) with **Remove now**. Nothing of it changes the
Board (what Apply writes).

| Start option | While it runs | Verdict |
|---|---|---|
| `--browser` (`--browser-control`, `--browser-profile`) | `sandbox-ai browser start NAME [KIND] [--control C] [--profile P] [--keep]`, `browser stop NAME` | live; the agent was started without it (with agent control its intro names it) |
| `--mcp`, `--helper` | `mcp attach NAME START --live`, `mcp attach --helper AGENT START --live` | live; some harnesses read their servers only at their start |
| `--with AGENT` | `agents add START AGENT` | live where the image holds the agent; else `--restart` |
| `--kit`, a plugin | `kits attach`, `plugins attach` | live; what loads only at a start is said |
| `--toolchain` | `toolchain attach` | live; an older shell reads `/opt/toolchains/env.sh` |
| `--workspace`, `--mount` | `workspace add DIR\|FILE [--ro] [--name N]` | live, at `/workspaces/NAME` |
| `--allow-*`, `--dns`, `--nameserver`, `--allow-host-port` | `net allow` | live |
| `--offline` | `net cut NAME all` | live (it only takes away) |
| `--api-key`, `--git-token-*` | `secrets give`, `git-logins give` | live |
| `--device`, `--gpu dri` | `devices add` | live |
| `--memory`, `--cpus`, `--pids` | `limits` | live |
| `--mode`, `--rules`, `--budget`, `--name` | `mode`, `rules reload`, `spend raise`, `rename` | live |
| `--service` | `sandbox-ai service add NAME SPEC [--keep]`, `service remove NAME SERVICE` | live; `$SANDBOX_AI_SERVICES` is the start's (its intro names it) |
| `--mcp-limits`, `--mcp-mount` of an attached server | `mcp change NAME START [--limits ...] [--mount ...] [--keep]` | live: only that start's instance restarts (a call open on it ends with an error that says so) |
| `--cairn`, `--artex`, `--tmp-size` | `sandbox-ai resume NAME --restart --artex` (`--cairn`, `--tmp-size SIZE`) | restart: Cairn's workers get their setup at their start; ARTEX's console forwarder is the launcher's; `/tmp`'s size is not certain in every mount namespace (the inventory says why) |
| `--secret-env` | `sandbox-ai secrets give NAME SECRET --env [--as VARIABLE] [--keep]`, `secrets revoke NAME VARIABLE` | live, limit: new shells get it (`bash -c`, login shells); the running agent's own environment cannot change |
| `--vpn`, `--vpn-bypass-*`, `--profile egress-all`, `--no-inspect`, `--no-proxy`, `--nested-containers`, `--gui-wayland` | none | restart: adding it while the agent runs would weaken what a start guarantees (connections made before a tunnel were outside it) |
| `--gui`, `--audio`, `--gpu nvidia\|rocm`, `--identity`, `--llm`, `--env`, `--image`, `--backend`, `--subnet`, `--network` | none | restart: fixed when the sandbox or the agent starts (its environment, its image, its network) |

## tmux mode

tmux is the default, and with it every interactive start is detachable:
whenever stdin and stdout are a terminal, the start runs as a
[session](#every-start-names-detach-keep-resume). A supervisor in the background
runs the sandbox, the agent runs in tmux inside it with window `agent` and
window `shell` (both behind the same Firejail and firewall), and your terminal
attaches. **Ctrl-b d or closing the terminal detaches**; the agent works on, and
`sandbox-ai attach NAME` brings it back. When the agent exits, the shell
stays; leaving the last window ends the sandbox and the command returns with
the agent's exit status. The start's name (a codename or `--name`) is
printed when it begins and shown by `sandbox-ai list`.

tmux is used only when the agent arguments are options alone (`claude`,
`claude --model opus`); a subcommand, prompt or print-and-exit option
(`claude -p`, `claude mcp list`, `codex exec`, `opencode run`, `--version`)
runs in the foreground without tmux, so its output and exit status stay
visible. It also stays off for probes, MCP servers, `--binary` and with
`--backend bwrap` when the host has no tmux. Such starts are tracked (listed
while they run, paused and stopped by name, with a history) but cannot be
attached. `--no-tmux` runs the agent in the foreground too; `--tmux` insists
(and fails without a terminal).

## Project configuration and wizard

```bash
./sandbox-ai wizard                  # interactive setup, writes .sandbox-ai.json
./sandbox-ai wizard edit [DIR]       # change the existing configuration of a project
./sandbox-ai wizard trust FILE       # review and trust a configuration
./sandbox-ai wizard forget FILE      # remove it from the trusted list
```

What a running sandbox got (hosts allowed, folders, MCP servers ...) can go into
this file when it ends: [saving what a run got](network.md#saving-what-a-run-got-when-it-ends).

The wizard asks for the project directory, the [security mode](security.md#security-modes)
(Enter keeps the inherited one: nothing is written then; later questions offer
only what the mode allows), extra workspaces, agent, backend,
network (or an LLM server registered with `sandbox-ai llm`, for every agent;
for OpenCode also a local server directly), permission-free mode, GUI, tmux and
logs. Network is one of `default` (the agent's provider only), `development`
(plus PyPI, GitHub and the OpenAI and Anthropic APIs), `frontier`, `dns`,
`egress-all` or `offline`; unless offline, an advanced question (default no)
then sets the sandbox's own addresses (`--subnet`, with Podman `--subnet6`),
checked against this host's routes as they are typed. Answers can be edited like in a shell (Backspace,
arrow keys, Ctrl-A/E/U, history with Up), and Tab completes paths. Three
optional blocks follow, each behind one yes/no question:

- **Further network destinations**: host sets (`--allow-github`, ...),
  `--allow-host`, `--allow-tcp`, `--allow-net` and, with Podman,
  `--allow-host-port` (a service on this host, e.g. a local Gitea).
- **Git**: `--git-identity` and push tokens for github.com and your own
  servers (e.g. a local Gitea). Type the token (input hidden; it is kept as
  the secret `GIT_TOKEN_HOST` of `sandbox-ai secrets`) or name a host variable
  (default `SANDBOX_GH_TOKEN`, or `GH_TOKEN`/`GITHUB_TOKEN` if set). It offers a token for the project's `origin` remote,
  read as text from `.git/config` without running git, only behind an
  explicit yes (default no): the agent can rewrite that file. Only variable
  names are stored, never tokens; the wizard notes variables that are not
  set yet.
- **Further options**: `--workspace-ro`, `--state-dir` (a HOME of your own in
  a fixed folder, shared by the project's starts; every start keeps a HOME of
  its own anyway), `--mount`, `--env`, `--mcp`, `--gui-screen`, `--gui-vnc`, a
  free field for any other launcher option, checked by the launcher's own
  parser, and the project keys `"name"` (the PROJECT part of the automatic
  start names) and `"keep"` (no: each start's HOME is discarded at its end).

**Editing.** `sandbox-ai wizard edit [DIR|FILE]` (or `new` on a project that has a
configuration, answering `edit`) loads the existing `.sandbox-ai.json` and
shows its parts as a menu: agent, backend, workspaces, network, behaviour
(permission prompts, display, tmux, logging), network extras, Git, further
options, agent arguments, start names and HOME (`"name"`, `"keep"`), and all
launcher options as one line for experts. Each part asks its questions again with the current values as defaults: Enter
keeps a value, `-` empties a list, and in a terminal a line of options is shown
ready to edit. Existing push tokens can be kept one by one; options the wizard
does not ask about stay in the free options line; description, agent arguments,
MCP definitions, `"name"` and `"keep"` are kept. Before writing, the wizard shows the new file and
what changed (`- old option`, `+ new option`). A file that is not trusted (new,
or changed since: the agent can write it) is shown in full first and used only
after an explicit yes; writing then trusts exactly the reviewed result.

Every entry is validated as it is typed, and the finished configuration
through the launcher's checks; if it would refuse to start (for example
because a token variable is not exported yet), the wizard says why before
writing. It then shows the result and writes `.sandbox-ai.json` into the
project. For a
local LLM, the OpenCode configuration goes to
`~/.config/sandbox-ai/opencode/`, outside the workspace: the launcher refuses
`--local-config`, `--copy`, `--auth-file` and `--mount` sources the agent
could replace with a symlink.

A launcher then reads `.sandbox-ai.json` from the main workspace automatically;
`--config FILE` selects another file and `--no-config` ignores it. **The directory you start in decides:** when
it holds a `.sandbox-ai.json`, it is the project — the main workspace (`/work`) and the file that applies — and
what `--workspace` names follows it as further workspaces (`/workspaces/NAME`); without a project file there,
the first `--workspace` is the main workspace as before. A `--workspace` that names this directory again (`.`,
`$PWD/`) is listed once; one inside it or around it (`--workspace packages/web` from a monorepo's root) is the
folder you chose, and the order you gave stands. Every start prints which folder `/work` is and which
configuration applies. (Starts sandbox-ai builds itself, from the app, the web interface, `team start`, `resume`
and `restart`, give their workspaces as they are: a project file that appears later in the directory they run
from never takes them over.) Options with
a value given on the command line override the file's, an auth choice
(`--copy-auth`, `--no-auth`, `--auth-file`, `--import-codex-auth`, a `--copy`
of a credential file) replaces the file's, and agent arguments after `--` replace the saved ones; a switch the file
sets (e.g. `--offline`) cannot be unset from the command line, so use
`--no-config` for that. **A project file only takes effect once you trust it:** a cloned
repository could otherwise widen the sandbox (`--egress-all-allow`,
`--mount ~/.ssh:…`). The SHA-256 of each trusted file is kept in
`~/.config/sandbox-ai/trusted.json`; the wizard trusts what it writes, and any
change requires `sandbox-ai wizard trust` again, which trusts exactly the bytes it
showed you. `wizard trust FILE --show [--json]` only shows the file and its SHA-256, `--digest SHA256`
then trusts it without a question if it still has exactly that content (what the app and the web do
after showing it), and `wizard trust --list [--json]` lists the trusted files. The file is hashed and parsed from a single read, must be a
regular file and is refused if it is a symlink. Deleting a trusted file does
not silently drop its restrictions: the launcher stops with an error until it is
restored, `--no-config` is given, or `sandbox-ai wizard forget FILE` removes it from
the trusted list.

**A running sandbox keeps the project file its start read.** Its agent can
write `/work/.sandbox-ai.json`. So the start keeps the file's bytes and hash
where no sandbox reaches (its run's folder and its kept start's folder), and
everything that acts on the running sandbox uses that copy, never the file as it
is now: `agents add`, helpers, `team from-session`, `mcp attach --live`,
`browser start`, `service add`, `kits attach`, `mcp change`, a bridge's side, an
MCP server restarted for it, and the plan of `sandbox-ai mode`. A file that
appeared, changed or was removed since (and is not one you trusted) changes
nothing for the run: the command says so in its answer ("… changed while it
runs (by its agent?)") and it is recorded once as a safeguard of the run. A run
of an older sandbox-ai kept no copy: it gets the file only while it is exactly
the one you trusted (a file never trusted: none, as its start had none), else
the addition is refused with the ways out. A new start of
a kept start (`resume`, `--restart`) reads the file as it is now, so the trust
check holds; its refusal names `sandbox-ai wizard trust FILE` and `sandbox-ai
resume NAME --last-config`, which starts it once with the file as its last start
read it (while that file is still in your trusted list). The file cannot set `--workspace` (the main workspace is where
the file lives), `--session`, `--config` or internal options, and option names
must be written in full (no abbreviations). Paths (`workspaces`, `--mount`,
`--state-dir`, token files ...) must be absolute or start with `~`, so the file
means the same wherever the launcher is started. The key `"rules"` holds a
[ruleset](approvals.md#rulesets), hashed with the file; it can only narrow what your own
rulesets allow. `--rules` cannot be set in a project file: a rules file
elsewhere would not be covered by the hash. `"log_debug": true` is the same as
`--log-debug`. `"mode": "high"` chooses the project's
[security mode](security.md#security-modes) (`--mode` on the command line wins). `"name": "shop"` is the PROJECT part of the automatic names
of `--name-style project` (`claude-shop-1a2b`; default: the main workspace's folder name; `--project-name`
on the command line wins); `--name` and `--project-name` cannot be set in
`options`. `"keep": false` discards the HOME of the project's starts at the end
(`--no-keep`; `--keep` on the command line wins). `"budget": 5` is the most a
start of the project may spend on its model requests in USD (`--budget`, which
wins; [spend limits](approvals.md#spend-limits-sandbox-ai-spend---budget)).

```json
{
  "version": 1,
  "agent": "opencode",
  "options": ["--local-config", "/home/me/.config/sandbox-ai/opencode/app-1a2b3c4d5e6f.json",
              "--allow-tcp", "192.168.1.20:11434", "--no-tmux"],
  "workspaces": ["/home/me/src/shared-lib"],
  "agent_args": []
}
```
