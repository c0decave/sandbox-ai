# Web interface and desktop app

[Deutsch](de/interfaces.md) · [Guide index](README.md) · [README](../../README.md)

The two graphical ways to work: the web interface and the desktop app.

**Contents of this page**

- [Web interface](#web-interface)
- [Desktop app](#desktop-app)

**At a glance**

- **Desktop app:** `sandbox-ai-app` (installed by `install.sh`): Board, Sessions, Terminals, Approvals, files, logs, MCP and LLM servers, secrets, hosts, and a Help with tours and short videos ([Desktop app](#desktop-app)).
- **Web interface:** `sandbox-ai web` serves the same in a browser, with a password and TOTP; create a user first with `sandbox-ai web user add NAME` ([Web interface](#web-interface)).
- **Both** manage this machine and every host of `sandbox-ai hosts` over SSH; every action is one `sandbox-ai` command, and the sandboxes do not depend on either.

## Web interface

`sandbox-ai web` is the desktop app's counterpart in the browser, with the same themes. One service on one machine manages it and every host of [`sandbox-ai hosts`](hosts.md#other-hosts) over SSH.

- **Sessions:** attach in a terminal in the page, start, pause, resume, stop, delete (one that runs: stopped first, after one question).
  - While one runs: its network, workspaces, devices and resource limits (a writable workspace, a device or a forced removal is confirmed first).
  - *Security mode...* changes the [security mode](security.md#changing-the-mode-of-a-running-sandbox-sandbox-ai-mode) while it runs or with a restart: what holds at once and what needs the restart is shown first; a laxer mode and a restart are confirmed first.
  - *Workspace files...* looks through its workspace on its host: a file down to your computer, one up (*Replace* when it is there), *Take ownership*.
  - *Session files...*, *Download...* saves the session's archive to your computer; *Import a session...* takes an archive of your computer. Files go as streams: up to 16 GiB, and no more than the service's disk has free (said before anything is sent).
- **Package guard:** the list of known malicious packages (age, source, entries), *Update now*, a package checked, the allowed packages, registries of your own.
- **Prompts:** the host's prompt library: show, save (*Replace* when the name is kept), delete.
- **Other pages:** *Approvals* (badge for open questions), *Terminals*, *Doctor*, *Logs*, *LLM servers* (*For all hosts*), *VPN profiles*, *Bridges*, *SSH sessions* (the SSH proxy's sessions: list and replay), *Kits*, *Canaries*, *Safeguards*, *Workspace review*, *MCP tool pins*, *Secrets*, *Logins*, *Projects*, *MCP servers* (*Check all*, *Update all*), *Presets*, *Teams*, *Images and tools* (an Install card), *Activity*, *System monitor*, *Defaults* (each host's: the agents' telemetry, the security mode, the canaries), *Hosts*, *Help*.
- **A running start's card:** *Agents* (add or remove an agent, *Make it a team...*, *Add member...*), *Logs...*, *Security mode...*, its toolchains, and the Network card's table *From its start* (what it may reach, and why).
- **Terminals** lists every start running on the host, however it began (terminal, desktop app, page, another machine). One click attaches a start in tmux (one tab per start). A start in the foreground (`--no-tmux`, a task, no terminal) has nothing to attach; the page says why (`attach_why` in `list --json`). A tab whose connection ended (the Mac slept, another network) has *Open again*.

```bash
sandbox-ai web user add admin      # a password (12+ characters) and a TOTP app (the otpauth URI is shown once)
sandbox-ai web vendor              # xterm.js for the terminals (pinned, checked against its SHA-512; the page's Get terminals now does the same)
sandbox-ai web serve               # https://127.0.0.1:8443/ (its certificate's fingerprint is printed)
sandbox-ai web serve --listen 0.0.0.0:8443 --hostname box.lan   # reachable from your network
```

| Command | What it does |
|---|---|
| `web user list` | shows the logins |
| `web user reset NAME` | a new password and TOTP secret (a login that is not there: added after one question on a terminal) |
| `web user remove NAME` | deletes the login (its sessions end at their next request) |
| `web user add`, `reset` with `--stdin` | read the password twice and the code from standard input (the app and the web's Hosts page do that in a terminal) |
| `web cert` | prints the certificate's SHA-256 fingerprint |
| `web cert --renew` | makes a new certificate (with the names of `--listen` and `--hostname`, as `serve` would) |

In the web interface, *Web logins…* of each host on the page Hosts lists the logins of that host's web interface, removes one (asked first) and adds one or gives it a new password in a terminal there (password and TOTP typed there, never through the page).

`serve` says when its certificate does not name a name it serves now (a `--hostname` added later) and gives the command.
On a terminal, `serve` on an address in use (or a port below 1024 that is not yours) offers the next free port and goes on; `web serve` and `web user ...` make a `users.json` readable by others private after one question.

Security of the service:

- **HTTPS only**, with a certificate of its own made at the first start (or `--cert`/`--key`); `127.0.0.1` unless `--listen` says otherwise. From elsewhere prefer an SSH tunnel (`ssh -L 127.0.0.1:8443:127.0.0.1:8443 box`) or a reverse proxy of yours.
- **Login: password and TOTP.**
  - `web user add NAME --no-totp` makes a password-only login: your choice, warned about when made, in `web user list`, at service start (louder when it listens beyond this machine; on a terminal `serve` offers its TOTP app once) and at each login, where the page's *Add a TOTP app…* gives it one (its password again, then the app's code); `web user reset NAME` does too.
  - The password is a scrypt hash in `~/.config/sandbox-ai/web/users.json` (0600); a TOTP code counts once.
  - Failed logins slow down per address, and per address and user (doubling waits). Many failures for one user slow every address that fails again, but never lock the owner out. Only the connection's own address counts (`X-Forwarded-For` is never read).
- **Sessions** live in memory: 30 minutes without use (the page's own polls do not count), 12 hours at most. Cookie: `__Host-`, `HttpOnly`, `Secure`, `SameSite=Strict`.
- **Every change** needs the session's CSRF token, a same-origin request and JSON; the `Host` header must be one of the service's names (no DNS rebinding): `--listen` and `--hostname`, and on `0.0.0.0` this machine's name, its `.local` name and every address of it a browser reached (a Mac's browser at the machine's LAN address needs no `--hostname`). Strict Content Security Policy; server text is shown only as text.
- **Limits:** at most 64 connections at once (one without a session is kept 10 seconds), at most 16 from one address (IPv6: its /64); TLS handshake, request line and headers within 10 seconds of the first byte, the body within 30. A connection refused at a limit is said in the audit log (`connection-refused`: its `address`, `why`, `counted_as` when its address's share was the reason, `refused_since_last`) and the service's output, at most once a minute: those refused within the minute are said when it ends, and when the service stops.
- **Every action is one sandbox-ai command**, each argument quoted on its own, on this machine or over SSH: the browser cannot send a shell command. Terminals are a WebSocket into a pty running `sandbox-ai attach`, `sandbox-ai shell` or a start there (`ssh -tt` for a host); closing the tab detaches, the start runs on (a shell's tab ends that shell).
- **An audit log** (`~/.local/state/sandbox-ai/web/audit.jsonl`) records logins, failures, changes and terminals, secrets left out.
- **No sandbox reaches it:** the launcher refuses `--allow-host-port` for the port of a running web service.

`sandbox-ai defaults show|set|unset KEY VALUE` changes `~/.config/sandbox-ai/defaults.json` without editing it (each value checked by the launcher before the file is replaced); the web interface sets other hosts' defaults through it.

## Desktop app

[sandbox-ai-app](https://github.com/c0decave/sandbox-ai-app) is a graphical front end (Python, Qt) for everything above. It only calls `sandbox-ai` commands and reads their files; the sandboxes do not depend on it.

- Start sandboxes with every option, see the running ones, follow what their agents do and their connections, answer approvals, change their network.
- Manage MCP servers, LLM servers, secrets, logins and images.
- Files of the workspaces, HOME and remote systems: a file manager over SSH/SFTP with an editor and a Markdown viewer. Either pane can show this machine or a host, to copy project data between them. Ctrl+Shift+F searches below a pane's folder by name with wildcards (`*.py`, `src/**/test_*.py`) and optionally by content, never through a link, also on a remote system over SFTP.
- The file manager splits like the terminals: *Split right* (Ctrl+Shift+E) and *Split down* (Ctrl+Shift+U) in the menu of a pane's title (a click on it; dragged, the title moves the pane) and in its right click (*Pane*) open a file manager of its own at that pane's folder - this machine, a sandbox's folder or a remote system (one connection shared) - again and again; Ctrl+Shift+W closes it, Ctrl+Shift+P goes to the next. Files dragged from pane to pane are copied (Shift: moved), F5/F6 go into the pane used last. The panes resize, move and swap as the terminals' do (the line between them, the title dragged, *Move left/right/up/down*, *Swap with…*), go into a tab or window of their own and back (*Put back into Files*); the page's own two panes move but stay.
- A file opened in the file manager is a window of its own with minimize and maximize buttons; *Dock* (Ctrl+Shift+D, a double click on its header) puts it into a tab below the panes - text, undo history and unsaved changes stay - and *Undock* makes it a window again where it was.
- The project file `.sandbox-ai.json` in an editor of its own (*Edit project file…*: a Terminals tab's and a Sessions row's right click, the file manager on a folder or the file, Ctrl+Shift+J; on a session's host too): every error is underlined where it is while you type - the JSON, then the keys and each option as the launcher reads it (`sandbox-ai wizard check`) - Ctrl+Space after `--a` lists the options from `--a` with their help and an example value (`sandbox-ai wizard options`), and after a save one bar offers *Restart now with this file* (a running session), *Start it now* or *Reload the rules*.
- Terminals of the sandboxes, a browser of its own to sign in to cloud subscriptions, and a short video about each page (spoken in German, with subtitles; Help).
- The project tabs under the header (*+* opens a project, session or sandbox) are on the Board, Statistics and Kits pages by default; on the other pages the row is gone and the page has its height, the current project still applies there. Settings > Window > *Project tabs on these pages* (or View > *Show the project tabs on this page*) puts them on any page at once, *Restore the old pages* on all nine they were on before.

Installation: `install.sh` installs it with sandbox-ai (from a release, or from a checkout that contains `projects/sandbox-ai-app`) as the `sandbox-ai-app` command and a desktop menu entry "sandbox-ai".

- It needs PySide6: when `python3` has none, the installer puts `PySide6-Essentials` from PyPI into an environment of its own (`~/.local/share/sandbox-ai/app-env`), never into the system's Python.
- Qt needs the system's OpenGL/EGL, xkbcommon and fontconfig libraries (Debian/Ubuntu: `libegl1 libgl1 libxkbcommon0 libfontconfig1`); the command says so when they are missing.
- Its pages: [projects/sandbox-ai-app/README.md](../../projects/sandbox-ai-app/README.md).

```bash
./install.sh --from .                   # sandbox-ai and the app
sandbox-ai-app                          # start it (or from the desktop menu); from a terminal it goes into the background
sandbox-ai-app --foreground             # stay in this terminal (--debug: also Qt's debug output)
sandbox-ai-app --version                # the app's version and folder, and the sandbox-ai it loads
sandbox-ai-app --operator web@lab       # the operator window of the sandbox web on the host lab (NAME[@HOST])
./install.sh --from . --no-app-terminal # without terminal tabs (they need QtWebEngine and xterm.js)
./install.sh --from . --no-app-deps     # never download PySide6 (use the distribution's python3-pyside6)
./install.sh --from . --no-app          # without the app
./sandbox-ai-app                        # from a checkout, without installing
```

**One app per user.** After an update the app that still runs (open window, tray, start at login) is the older one:

- Starting `sandbox-ai-app` again asks it to quit as its own Quit does (its questions; the Board's unapplied changes are kept), and the new version starts - also when the older one is busy and answers late.
- If it stays (you kept it, or it does not end within 15 seconds) or is too old to be asked (before 0.1.99), the start says which version runs, from where, and how to quit it (process ID too). A start for the tray (`--hidden`) never takes over.
- At its end `install.sh` says when an app of yours runs another version, when your PATH finds another installation's commands first (a system install in `/usr/local/bin` before `~/.local/bin`: both versions, and how to remove or update that one), when a command link was left out for a foreign file, and, as root, when your own installation in `~/.local/share/sandbox-ai` stays at its version.
- `sandbox-ai doctor` checks the PATH too (*Commands in PATH*). Help > About and the version at the bottom right name the folder the app runs from.

**Board: one page, two views.** *Board* is one navigation entry and one start in two views (switch above the page: *Board* | *Expert*, F6; Ctrl+1 opens the view chosen last, Ctrl+2 the Board view):

- *Board* (default): the start as parts and connections with their properties, a security score and findings.
- *Expert*: the same start as text: the agent, every launcher option as a field, the agent's arguments, and the whole command line (`sandbox-ai AGENT --option ... -- AGENT-ARGS`) in a field you can edit or paste into.

How the views stay one start:

- A change in one is in the other at once. A typed command line is taken whole once it reads as a shell reads it (short options too): every part keeps its place, a needed part is added, a folder, mount, MCP server or service it no longer names goes.
- A line that cannot be read (quote not closed, no agent, unknown option, option without value) changes nothing and says why below the field, where the launcher's verdict of the board's background dry run is shown too.
- Options no part represents (security mode, canaries, a session's name, checkpoints, a preset, a token of another version) are on the part *Other options*, so `argv -> board -> argv` is the same line (parser's order; Other options last).
- Switching loses nothing; *Undo* and *Redo* are one history; *Start*, *Dry run*, *Copy command* work in both; the view is kept (`start_view` in the app's `state.json`; a new installation opens the Board).
- *Resume with...* (Sessions) has *On the Board page...*: the session's whole start with what the dialog adds, to look at, change and start as a new start.
- *Show on the Board* (Sessions, a terminal tab's menu) opens the Board on that session's tab and project, its Agent part selected.

**Active board** of a session that runs (or is paused): what it runs with now (its start's options as its run recorded them, with what was added or taken out since: `sandbox-ai session parts NAME`), under the banner *Active board of NAME: what this session runs with now (started HH:MM, N changes since)*.

- When the project's saved board differs, the banner says what is only in the session and what only on the saved board; *Show the saved board* and *Show the active board* switch between the two.
- An edit of the active board is what the live parts make of it (*Add now*, *Remove now*, a restart). Nothing is written to the project file unless you save, and Save says so.
- When the session ends, the banner says so and the board stays as what it ran with.
- A run of an older sandbox-ai recorded no start options: the session's saved options stand for them, said in the banner.
- The web interface has no Board: its *New start* form is the text view (agent, model, preset and the options as on a command line).

**Lists and notices:**

- Every list has a right-click menu with its page's commands for the selected rows.
- What only says that something is done is a short notice that fades out by itself; errors, decisions and questions stay dialogs (Settings > Window > *Show short notices (toasts)*, on by default).
- The pages' intro lines and hints show only with Settings > Appearance > *Show explanations* (off by default); warnings, errors and status lines always show.
- The log window at the bottom of every page says what the app did and why; see [Troubleshooting](troubleshooting.md#troubleshooting) for it, `app.log` and *Copy for a bug report*.

***Sessions*** has two tabs, *Sessions* (the tree of starts) and *Schedules* (the scheduled runs); the tab shown is kept.

- The actions on the selected start are two rows of icons above the tree, *Session* then *While it runs*; pointing shows a name and what it does. Settings > Appearance > *Show button texts beside the icons* (off by default) shows the names.
- The right-click menu keeps the names, grouped: the ways to it (*Show on the Board*, *Operator mode*, attach, shell), its run (resume, pause, stop, *Kill switch*, *Security mode*), then the submenus *Network*, *Add...* and *Remove...* (MCP server, skills/plugins, toolchain, workspace, device), *Agents*, *Look inside* (checkpoints, memory, files, history, report, *Logs*, *Open in the file manager*), *Copy, move, export* and *Manage*.
- Every drop-down that lists sessions, sandboxes or runs (Approvals' *Sandbox*, Activity, Traffic, Logs, Canaries, the *Give to a running sandbox* dialogs, *Attach to…*, bridges, the file manager's sandbox folders) has what runs or is paused first, A-Z without regard to case, a separator line, then the stopped ones, A-Z; the choice stays when the list changes.
- Opened below a running (or paused) start, every part that runs for it is a row of its own: the agent's container, the connection proxy, a VPN or Tor, the sandbox's browser, Cairn (its port on the sandbox's loopback), ARTEX, services, toolchains, kits, workspaces, devices, the LLM server, the display, beside its MCP servers, helpers and agents. Each has an icon, one short fact and its state as its host reports it (`sandbox-ai session parts NAME`: its run's record and the containers of its pod).
  - A part the options name that does not run says *not running*; one that runs and no option names is in the warning colour.
  - Its right-click menu has what its kind has elsewhere and *Show on the Board* (selects that part on the active board); the Operator window's header names the parts too.
  - In the terminal: `sandbox-ai session parts NAME` ("Runs for it now:").
- The web interface's starts page has the same: the tabs *Sessions* and *Schedules* (a host's own; with all hosts the starts), the same icons with tooltips, *Show button texts beside the icons* (kept in the browser), and *Parts...* of a running start.

**Operator mode: one window for one sandbox.** Open it from a start in *Sessions* (button and right-click menu), a terminal tab's menu, the Board's agent part, the tray, or `sandbox-ai-app --operator NAME[@HOST]`. One window per sandbox, several at once (one per monitor); the main window goes on beside them. Nothing in a window is of another sandbox, and closing it never stops the sandbox.

- **Header:** the sandbox, its host, agent and security mode; a strip with its questions, a *Layout* menu, *Security mode*, its *Kill switch* and the *Emergency stop* (every sandbox, Ctrl+Shift+X). Paused or stopped, *Resume* is in the strip too.
- **Folding sections on the left:**
  - *Agents*: the lead, its companions (`--with`), helpers, team members, with *Add agent...*, *Make it a team...*, *Add member...*, *Remove member...* and a task for all.
  - *Files* (file manager, a shell) and *Network* (what it may reach, *What it refused* with *Allow for this run*).
  - *Approvals* and *Browser*.
  - *Security*: its mode, kill switch, safeguards and canary alarms.
  - *Resources* (Add.../Remove... and Limits as in Sessions) and *Monitoring* (connection log, charts, *Logs*: supervisor, launcher, MCP calls, refusals, approvals).
  - *Session & evidence*: *Pause*, *Resume*, *Stop...*, checkpoints, report, memory, files, history, export.
- **Work area:** panes you drag, split, tab and float: an agent's terminal with a task field (typed into the lead's terminal, a companion's one-shot run, a member's task on the team board), a shell, its browser, the file manager on its folders only, what it may reach (Revoke..., Untaint...), its open questions (Ctrl+Return, Ctrl+Shift+Return, Ctrl+Shift+A and Delete answer there), its connection log, and CPU, memory, disk and network charts. A terminal whose command ended has *Attach again*.
- **Layouts** and folded sections are kept per sandbox; *Layout* has four ready ones (*Agent + Shell*, *Agent + Browser*, *Analysis: Agent + Files + Network*, *Team: all agents*) and lists every pane, a closed one to bring back.
- **Keyboard:** the agent's terminal has the keys first; Alt+Q (macOS: Control+Q) goes to its questions, also from its terminal (Return allows once, Delete denies; once none waits the keys go back); Ctrl+Tab and Ctrl+Shift+Tab move between panes; F1 shows its Help. A new question opens its pane below the others, hiding nothing and taking no keys.
- **Adding an agent:** *Add agent...* says per agent whether it can join now, only with a restart, or why not.
  - *In this sandbox* it runs live in the same container with the same rules, workspace, proxy and approvals, and must be in its image; if not, the window offers a restart with it (`sandbox-ai agents add NAME AGENT --restart`, asked first).
  - Before a live add, the hosts it opens are said and it joins only on your yes.
  - *As a helper* it gets a sandbox of its own (`sandbox-ai agents add NAME AGENT --helper`, asked first).
  - *Send to all* names its recipients before it sends.
- **Other hosts:** their sandboxes work the same over SSH; what a host's sandbox-ai cannot do yet is greyed with "update it".

**The start animation.** Settings > Appearance > *Intro animation*: *A different one at each start* (default, never the same twice in a row), *Classic*, *Glass cube*, *Night city* or *Vault*; Help > Videos > *Watch the intro again* plays the next one.

**Help pages.** The Help menu has *Tours* (*Area tours*, *Tours through a task*) and *Videos*. Each section has the same pattern:

- One sentence of what it is for; a screenshot of its page with numbered callouts pointing at the real controls (made on demand from your own window, theme, language and fonts; nothing stored or shipped).
- A legend with *Show me* (shows the page and outlines the control, as its tour does); "How do I..." in short numbered steps with each command as a block to copy; the details folded away below.
- Text in Atkinson Hyperlegible Next, about 1.2 times the app's font size, lines 1.5 apart, at most about 78 characters a line, centred; commands in Atkinson Hyperlegible Mono; every colour pair keeps WCAG AA contrast.
- Settings > Appearance > *Reading font* puts a reading font on all the app's text and the Help at once: Atkinson Hyperlegible Next (easy to tell apart), OpenDyslexic (for dyslexia) or Lexend (wide spacing); terminals, code and logs keep the monospace font.
- The fonts come with the app (about 770 KB, SIL Open Font License; checked against their SHA-256 before loading, the theme's font when a file is missing). The web interface has the same help pattern and *Reading font* in its Fonts panel, from its own folder (about 380 KB of woff2). See [THIRD-PARTY.md](../../THIRD-PARTY.md).
