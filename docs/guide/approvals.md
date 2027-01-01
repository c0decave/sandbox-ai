# Approvals, rulesets and safeguards

[Deutsch](de/approvals.md) · [Guide index](README.md) · [README](../../README.md)

How a blocked request becomes a question, the rulesets that allow, ask or deny, and the warnings.

**Contents of this page**

- [Approvals and browser requests](#approvals-and-browser-requests)
  - [Notifications on your phone (sandbox-ai notify)](#notifications-on-your-phone-sandbox-ai-notify)
  - [Spend limits (sandbox-ai spend, --budget)](#spend-limits-sandbox-ai-spend---budget)
- [Rulesets](#rulesets)
  - [Audit mode: try a ruleset first](#audit-mode-try-a-ruleset-first)
  - [Ready-made rulesets](#ready-made-rulesets)
- [Safeguard warnings](#safeguard-warnings)
  - [Hidden text in what agents read](#hidden-text-in-what-agents-read)
  - [The workspace review after each run](#the-workspace-review-after-each-run)

**At a glance**

- **Ask instead of fail:** with the proxy on (`--ask on`, the default) a connection, a lookup, a push with warnings, a ruleset's `ask` rule, a device or a URL to open becomes a question that names the sandbox and the process behind it.
- **Answer it** in the desktop notification, the app's Approvals page, the web interface or `sandbox-ai approvals`: allow once, for this run or always; block, or block always. *Always* holds for the project, both ways.
- **Rulesets** allow, ask or deny each HTTP request and each MCP tool call; ready-made ones come with sandbox-ai ([Rulesets](#rulesets)).
- **Safeguard warnings:** what the stricter checks report, hidden text in what agents read, and the workspace review after each run ([Safeguard warnings](#safeguard-warnings)).
- **The mode limits the answers:** in `high` an answer holds for the run at most, in `paranoid` only once ([Security](security.md#security-modes)).

## Approvals and browser requests

With the proxy on, a sandbox asks you instead of failing silently (`--ask on`, the default). What becomes a question:

| Question about | Details |
|---|---|
| a **connection** | to a destination the network options do not allow (held until you answer). It shows address, protocol and the server name the agent sent in TLS or the `Host` header. That name is the agent's claim and is not verified: what you allow is the address, for any protocol except SSH |
| a **lookup** | of a name that is not pinned (refused at once; once you allow it, sandbox-ai resolves the name on the host, pins its public addresses and opens HTTPS to them, so the agent's next try works). A name that resolves only to private, loopback or link-local addresses is refused: allow those explicitly with `sandbox-ai net allow` |
| a **push** | that the privacy check passes but has warnings about (pushes with blocking findings are refused without asking) |
| a **request** or an **MCP tool call** | that an `ask` rule holds (see [Rulesets](#rulesets)); approved for the run at most |
| a **device** | a device rule asks about, before it is attached (at the start, `sandbox-ai devices add` or a replug; see [Hardware](environment.md#hardware-devices-and-gpus)); approved for the run at most |
| **opening a URL** | in your browser: `xdg-open`, `sensible-browser`, `x-www-browser`, `www-browser`, `open` and `$BROWSER` in the sandbox ask the host to open http(s) URLs, one question per URL (for example a tool's login page). Nothing opens without your answer; the program only learns that you were asked. A login page whose callback goes to the sandbox's own loopback (`redirect_uri=http://127.0.0.1:PORT/...`) gets that one callback relayed back when you open it (see [Logins inside a sandbox](workspace.md#logins-inside-a-sandbox-device-codes-and-the-one-relayed-callback)) |

Each question names the process behind it, for example `connect to 203.0.113.9:443 (tls), named example.org by the agent (not verified); asked by curl (pid 7, /usr/bin/curl) in claude-1a2b3c4d` (see [logs](observe.md#egress-and-file-access-logs)). Where no process can be named it says why: the session's browser and sandbox-ai's connection proxy (its own lookups, such as a certificate revocation check) are named by their socket's owner (`asked by the session's browser`); a socket that is still open but whose process is not seen from the agent's container (another container of the session, or a process that keeps itself from being read, as ssh does) says so with its user, and "ended" means that its socket is gone. The connection proxy's own lookups are never asked about: a name no pin, wildcard or `--dns` answers is refused for it at once (its revocation status is then unknown) and recorded in `dns.jsonl`, never allowed for the agent.

Every question reaches you in three places: a desktop notification, the app, and the commands below.

- **The notification** (`notify-send`, when available) has a title that names the asking sandbox (run, workspace, session). With libnotify 0.7.9 or later it has buttons: **Allow once**, **Allow for this run**, **Allow always**, **Block**, **Block always** (a URL to open: **Open**, **Ignore**). An answer the administrator's policy, the run's security mode or the kind of question rules out is left out, and the notification says why.
- **Always** is remembered for the project, both ways: what is blocked always is refused at every later start without a question, and allowing it always later lifts the block.
- **One question, one prompt:** while the desktop app runs or the web interface has a page open that watches this machine's questions, the launcher shows no desktop notification of its own (for a question, a URL to open, a safeguard or a limit reached; a canary's alarm is always shown). It notifies again 15 seconds after the last of them stopped watching.
- **While nobody watches,** `"desktop_notifications"` in `~/.config/sandbox-ai/defaults.json` decides what the launchers show (`sandbox-ai defaults set desktop_notifications all|alarms|none`, the web interface's defaults, the app's Settings > Window): `all` (default), `alarms` (only a canary's alarm) or `none`.
- **The app's own popups** are off until you turn them on (Settings, *Show notifications*); its Approvals page lists the questions either way.

The app's Approvals page has two tabs:

- *Questions* (its title counts the open ones, "Questions (3)") holds one table of every host's questions with the tabs *Open*, *Allowed*, *Refused* (also what was refused without a question), *Timed out* and *All*. A notification opens it, and the answer keys act only there.
- *Inspection* shows one sandbox at a time: *Allowed now* (what it may reach, with the columns *Why* and *Holds for*, and *Revoke…*, *Untaint…*, *Keep for later starts…*, *Copy as text*; the Git logins, API keys and variables a run was given while it runs are listed there too and taken back with *Revoke…*, a variable with `secrets revoke`) and *Remembered* (what is allowed or blocked always, with *Forget…*). Sessions › *What it may reach…* opens Inspection › Allowed now.
- A new question never switches the tab.
- **Rows on two lines:** the lists show a long sandbox name, URL or question wrapped over two lines; the check box *One line per row* folds them to one (long texts cut, the whole text on hover and in *Details*), kept for the next start.
- **What a row says:** an answer the host gave by itself reads `allowed automatically (--ask allow)` or `allowed automatically (released at the start: …)`, never as yours; an answer that allowed the name says so (`allowed (the name cdn.example.com, for this run)`). The History shows local time and its scope and reason in the app's language; **Answers from** lists a host's answers in the same table, and a host's connection or lookup question has the same Details (what its run did with that address before, read on that host).

**One button per scope.** The app's Approvals page, its Questions window (above another dialog), a question's popup and the web interface's Approvals page answer an allow with one button per scope, each one click: the same three words in the desktop notification, the CLI's help and outputs and the Help.

| Button | Meaning |
|---|---|
| **Allow once** | this one connection or request (`--scope once`) |
| **Allow for this run** | every same request until the sandbox stops (`--scope run`) |
| **Allow always** | this project, its later starts too: later starts and resumed sessions are not asked again (`--scope always`); a connection: its name where its certificate proves it, else its address |

- **The main button:** from a name's 2nd question on *Allow the name* (for this run) is the main (highlighted) button, on another connection or a lookup *Allow for this run*, on everything else *Allow once*. In the app the buttons keep their order and places (the toast lists the main one first).
- **A scope the question cannot get** is a disabled button whose tooltip says why (a popup leaves it out): the administrator's `max_approval_scope`, the run's security mode, a push whose warnings name no rule, a request, tool call or device (at most for the run; a push with named warnings can be allowed always, for its repository and those warnings), a canary's alarm or a page to open (once).
- **This computer itself** (its own addresses; on macOS also the VM's way to the Mac's loopback): the web interface's ports are refused without a question; any other port is asked as `connect to THIS COMPUTER (its own services) at ...`, at most for the run, never Block always.
- **Lists** mark what the project keeps: an Allow always or Block always answer is listed `(always)` (`"kept": "always"` in `--json`, where `"remembers"` says what it keeps).
- **Keys and clicks:**
  - In the app: Ctrl+Return (once), Ctrl+Shift+Return (for this run), Ctrl+Shift+A (always). Enter in the list answers with the main (highlighted) button (with several rows selected: their addresses, as highlighted; *Allow the name* answers one question), but only in a list you chose yourself (a click, Tab, the questions' key), never in a window that just opened (the Questions window comes up over a dialog you may be typing in). The Questions window has no answer as its default button.
  - A notification's body answers nothing when clicked (the app's, the desktop's, the browser's): only its buttons do.
  - In a focused row of the web page: Enter (the highlighted answer), a, r, p, d and Escape (unselects the row); a row is never focused by itself. The web offers *Deny for this run* and *Deny once* on every question; its explanation lines show only with *Show explanations* (header, off by default).
- The note after an answer names the scope. A lookup question says what its answer opens (HTTPS, port 443, of the name's addresses), and a later question about another port of that name says the name is released for HTTPS only.

**How long each answer holds** (tested cell by cell in `tests/test_released_holds.py`; the review `docs/reviews/released-holds-2026-11-27.md`):

- **Allow once** for a connection lets exactly the connection that waited through; the next one to the same address and port asks again. A connection to that address that names another server (TLS name, Host) gets a question of its own, also while the first one waits; so does a later request on the allowed connection whose Host names another site (a new name there, refused unless you allow it). For a looked-up name it equals *Allow for this run*: the name stays pinned for the run.
- **Allow for this run** holds until the sandbox stops: every later connection to that address and port, or the name's addresses on HTTPS (TCP 443; another port of the name asks), without a question. A paused session keeps it.
  - A stopped session that is resumed or restarted is a new run: what its last run released for the run (hosts, names, addresses, ports; not saved at the stop) is offered in one question, *Release these again for this run? [Y/n/choose]* (the app's and the web interface's Resume and Restart ask the same); without a terminal nothing is released again and a line names `--again`.
  - Kept at the stop instead (the Stop question's list, `sandbox-ai keep`, `net allow --keep`), it is a start option of the project.
- **Allow always** is that, and every later start of the project gets it.
- `approvals deny ID`, `approvals ask-again ID`, `net revoke` and Allowed now's *Revoke…* close it at once: the next connection is refused or asked again, and one open at that moment ends too. The kill switch holds over everything released, and gives it back when lifted.

```sh
sandbox-ai approvals list                     # ID  RUN  what is asked (open: waiting for your answer)
sandbox-ai approvals list --state timeout     # nobody answered in time: still open, an answer counts for the next try
sandbox-ai approvals list --state all [--json]   # open, timed out, allowed and refused (also --state allowed|refused)
sandbox-ai approvals list --state allowed --no-ended   # only the sandboxes that run: the answers of ended runs are listed too (marked ended, 30 days)
sandbox-ai approvals watch [--json] [--since STAMP] [--timeout SECONDS]   # a long poll: waits (at most 25 s) until the questions or their states differ from STAMP, then prints what `list --state all --json` prints as {"stamp", "entries"}; the app asks another host this way: one SSH command per change instead of one every 5 s
sandbox-ai approvals show ID                  # one question in full: a tool call's arguments (MCP or the agent's own) as the call will send them
sandbox-ai approvals allow ID --scope run     # once (default), run, always
sandbox-ai approvals allow ID --no-open       # a browser question: allowed, the page not opened on this host (open it where you are)
sandbox-ai approvals allow ID --name --scope run   # a connection's NAME, not only its address: every address that proves to be it
sandbox-ai approvals allow ID --every-address --scope run   # a connection's NAME at every address until the sandbox stops, where the question offers it (a CDN's): each connection shows the name's certificate
sandbox-ai approvals allow ID --mirrors        # a workbench's (--service bench) question about a package mirror: every mirror of Debian, PyPI, npm and crates.io until the sandbox stops
sandbox-ai approvals allow ID --domain [DOMAIN] [--scope run|always] [--yes]   # its domain and every name below it (as net allow --allow-domain)
sandbox-ai approvals allow ID --private      # a lookup whose name points only at this host, your network or a VPN (nas.lan): opened all the same, as net allow --allow-host NAME (asked on a terminal without it)
sandbox-ai approvals deny ID [--scope once|always] # default: not asked again in this run; always: blocked for the project
sandbox-ai approvals allow|deny ID --open-only  # only while it is still open: an answer given elsewhere meanwhile is not changed ("no open question")
sandbox-ai approvals history [RUN]            # questions and their answers
sandbox-ai approvals remembered [--json]      # what is allowed/blocked always, per project: name or address, how, when, from which question
sandbox-ai approvals forget PROJECT ENTRY     # forget one (a host name, IP:PORT, domain:DOMAIN kept from a question)
sandbox-ai approvals blocked [RUN] [--limit N] [--json]   # what a running sandbox (and its MCP servers, helpers) was refused, newest first: why, by which process, what to do
sandbox-ai approvals decided [RUN] [--json]   # the decisions a running sandbox remembers for the run, and its questions that timed out
sandbox-ai approvals allow ID                 # on a question answered already: allowed for the rest of the run (--scope run, the default there)
sandbox-ai approvals deny ID                  # ... denied for the rest of the run, without a question
sandbox-ai approvals ask-again ID             # ... the run forgets its decision: the next try is asked again
sandbox-ai approvals allow ID --scope always  # ... a request or MCP tool call: an exception rule (see below); a connection or lookup: net allow --keep
sandbox-ai approvals allow --all [--run RUN] [--only ID,...] [--scope once|run|always] [--json]   # every open question of RUN (else of every sandbox), each as its own allow answers it; a canary's alarm, a page to open and a known malicious package are left to you; --only: just those questions (the app names the ones you were shown, so a question that came in after is not allowed)
sandbox-ai approvals deny --all [--run RUN] [--scope run|once|always] [--json]    # every open question refused (default: for the run)
sandbox-ai approvals kinds RUN young-packages=deny new-packages=deny pushes=deny  # refused from now on without a question (=ask takes it back)
sandbox-ai approvals all RUN on|off [--scope PATTERNS|all] [--json]   # --pentest-all during the run, for the run's scope or own targets (--scope all: every host; a run without targets of its own asks for every host on a terminal, the app too): no request filtering by the proxy (each request still logged); which targets it reaches stays
```

- **A whole sandbox at once.** The app's Approvals page has a Sandbox chooser beside the host's (it filters the questions, the answered tabs, what was refused and Allowed now) and four buttons for the sandbox chosen, or for every sandbox of the host chosen: *Allow all open questions…* (asked first) and *Deny all open questions* are `approvals allow|deny --all [--run RUN] --scope S` (an allow adds `--only ID,…`, the questions the dialog listed: one the sandbox asks while you read it stays open; on another host over SSH; an older sandbox-ai there is told to update), *Block everything new* and *Ask again about everything new* are `approvals kinds RUN young-packages=deny new-packages=deny pushes=deny` (`=ask`). Each says how many it answered, takes Undo where it can, and is in the right-click menu. Connections and name lookups have no decision for a whole kind: they are still asked one by one (the kill switch stops the network at once).

**Answers outlive their run.** The Allowed, Refused and Timed out tabs of the app's and the web interface's Approvals page and `approvals list --state allowed|refused|timeout|all [--json]` keep the answers of the runs that ended for 30 days (at most the newest 200 runs, each with its newest 200 answers).

- They are greyed out in the app and marked `ended` (`"ended": true` in the JSON), with the session's name; only things that act on a running sandbox (Allow, Deny, Ask again, Revoke) are not offered for them.
- sandbox-ai itself writes them to the state directory (`approvals-ended/`, one file per run) when the run ends, never the sandbox. They hold what the live list showed (no tool call's arguments in full); the daily compaction removes what is older.
- `--no-ended` leaves them out. What you allowed *always* stays in Inspection > Remembered.

**Timeout: a request waits up to 60 seconds for your answer** (`--ask-timeout SECONDS`, 5-3600, at a start, in the project file's options, as `ask_timeout` in `~/.config/sandbox-ai/defaults.json` or in the app's Settings > Polling).

- Unanswered by then, that try fails (the agent is told "not answered yet - the human may still allow it; retry later") and the question **stays open**: `approvals list --state timeout`, the Timed out tab of the Approvals page.
- Answer it whenever you get to it: an allow counts at once for the request's next try (for the run: the destination is opened now; once: kept for the next try; a name is pinned for the run), and the next try of the same request waits for that same question again instead of asking a new one.
- Nothing is refused at once for being unanswered (until 0.1.98 the same request was refused without a question for 2 minutes, and that could not be taken back).
- Your own answers keep their scope: a deny (`run`, the default) is not asked again in that run.
- Every answer can be changed while the sandbox runs: on the Approvals page (Allowed, Refused) or with `sandbox-ai approvals allow ID`, `deny ID` and `ask-again ID` on the answered question (for the run, or `--scope always` where that is kept). Where the run approves at most once, an allow offers to ask the question again; a deny of what the project allows always offers to forget it there too; `approvals history` of a stopped start offers its last run's `activity` (asked once on a terminal, `--fix` without asking). A deny or ask-again on something you had allowed closes it again: the address is refused from then on, a name is unpinned and its addresses are closed (a connection open at that moment ends too).

**Names that do not exist**

- A name is never looked up on this host before you allow it (a lookup is itself a way out).
- A reserved name that never exists (`*.example`, `*.invalid`, `*.test`, `*.localhost`, RFC 2606/6761; not example.com) is not asked about at all: its lookup is refused at once and `approvals blocked` says why.
- Any other name you allow that then does not exist (no such name, no address) closes its question: denied for the run, nothing opened, nothing kept for the project (`--scope always` says so), and `approvals allow` says so in one line with exit status 0; `ask-again ID` takes it back once the name exists. A lookup that failed for now (no network, a timeout) leaves the question open, and the error says to try again.

**How answers are applied.** Answers go to the sandbox's supervisor over its control socket, which only you reach (a process of the sandbox is refused).

- An allow for the run is refused where the security mode or the administrator's policy approves only once. A connection allowed so stays inside the policy's networks. While the kill switch cuts the run, what you allow is recorded but stays cut until the cut is lifted.
- `allow ID --scope always` on a request or MCP tool call writes an exception rule (exactly that method, host and path, or that server and tool) first into the ruleset that held it: your own `rules.json` in place (the running start reads it again at once), the project's own ruleset into its trusted `.sandbox-ai.json` (from the next start). A preset's or someone else's ruleset is never changed: a copy of your own with the exception goes to `~/.config/sandbox-ai/rules/`, which a start uses only in its place. Each ruleset decides on its own and the strictest decision wins, so a rule of yours beside it could not widen it.
- The network settings (`--allow-host`, the board's Network and VPN parts) open destinations; they do not change what a ruleset decides about the requests to them: a request a ruleset asks about is asked even when its host is allowed.

**What each scope does for a connection**

- `once` allows the connection that asked, and those that waited for the same question: any other connection to that address (another program's, another name on the same address) is asked for itself. The firewall opens the address and port for 30 seconds so the proxy's own connection passes (with `--no-proxy` that rule is all there is, and the address is open to the sandbox for those seconds).
- `run` until the sandbox ends.
- `always` also every later start of the same project (for a lookup the name; for a connection the name when it can be proved, else the address, see below; kept in `~/.config/sandbox-ai/approved.json` once the sandbox has applied the answer; remove entries there to forget them; the launcher names the ones it adds).
- URLs with a user part (`https://github.com@evil.example/`) are refused, and every URL question names the host it opens.
- A lookup allowed `once` stays pinned for the run. A push is approved for the run at most, except *Allow always* of a push with privacy warnings, which remembers its repository and warnings ([privacy check](observe.md#privacy-check-before-publishing)).
- At most 20 questions are open at a time and 500 are asked per run; beyond that the sandbox refuses without asking.
- Everything the agent chose (names, URLs, refs) is shown with control characters and non-ASCII escaped, so it cannot fake lines in the list.

**An MCP tool call is shown whole before you allow it.** Its question's line keeps a short form of the arguments (300 characters); its details carry all of them: pretty-printed JSON of exactly the value the relay passes on (it forwards the call re-encoded from that value), credentials redacted, up to 64 KiB.

- A call larger than that is refused without asking (nobody can approve what they cannot read), never shown cut; an answer for the run still covers it. The line says when it shortened them.
- `sandbox-ai approvals show ID` prints them in full; `approvals list --json` has them as `details` (`details_whole`: the line shows them whole too); the app's Approvals page and Questions window show them below the list (opened by themselves where the line shortens them); the web interface in the row (a details element, open where shortened). A desktop notification that cannot show them whole offers no Allow, only where to read them.
- Line breaks are kept; every other character that is not printable (a bidi override, a zero-width space) is shown as its JSON escape.
- An answer is bound to the call its question showed: a call of the same tool with other arguments, made while one is asked, gets a question of its own (an answer for the run allows the tool for the run, as before).
- A question about the agent's own tool (a `tool` rule that says ask, for Bash, Edit, Write ...) is shown the same way: its details carry the arguments exactly as the agent will run them (the hook sends them from the agent's own message, a value too large for the rules included), with the run's secret values redacted too, refused the same way beyond 64 KiB, and bound to that call alike. A question nobody answered refuses its call for a while; only that call, not the tool's calls with other arguments.
- Telemetry hosts the agents contact in the background (`statsig.com`, `sentry.io` and similar) are refused without asking. `--ask off` refuses everything the options do not allow, as before; `--no-proxy` and `--offline` ask nothing.

**`--ask allow`: allow every question.** A sandbox started with `--ask allow` asks nobody: the launcher answers each question *allow* at once, for the run, as your answer would be applied (a name is resolved on the host and pinned, a URL opened in your browser), and records it as `allowed automatically (--ask allow)` in `sandbox-ai approvals history`, the connection log and `sandbox-ai logs`.

- **Answered so:** connections and lookups the options do not allow, pushes with privacy warnings, requests, MCP and tool calls an `ask` rule holds (the writes mode `high` asks about and the calls of a tainted run too), devices a device rule asks about, and URLs to open in your browser.
- Nothing is remembered beyond the run (never *always*), and answers keep to the scope the administrator's policy and the security mode allow (`paranoid`: once, so a lookup there is refused at once).
- **Unchanged:** what rules deny, the privacy check's blocking findings, what you blocked always, the telemetry hosts refused without asking, and the limits of 20 open and 500 questions per run. A canary's alarm (a decoy file read: the sandbox is paused) still waits for you, and so does a URL that carries a canary token of the run; a lookup of a name with a canary token, outside the administrator's `allow_hosts` or without a public address is refused at once.
- The start says all this in a warning; `sandbox-ai list`, the app and the web interface mark such a start (`list`: MODE `ask allow`, in red; the app and the web: `asks nothing, allows every question`).
- A security mode you chose (`--mode high`, the project file, `defaults.json`) together with `--ask allow` has its questions answered too (the start warns); where a floor chose the strict mode (the administrator's `min_mode`, a preset's mode, `--mode-at-least`), `--ask allow` is refused.
- In a project file or a preset it is marked as weakening in the trust review; the administrator can forbid it (`"forbid": ["--ask=allow"]`). Only the start's own options set it: nothing in the sandbox can (`sandbox-ai net allow` has no such option).

The questions live in the run's control directory (under `$XDG_RUNTIME_DIR`), which the agent cannot see; only processes of your own user can answer.

**What "Allow always" keeps for a connection.** The name in a connection question (TLS server name or `Host` header) is what the agent sent, so sandbox-ai remembers the name only when it can prove it; otherwise it remembers the address. Each question says which it will be:

| The question says | Meaning |
|---|---|
| `Allow always: api.example.com (verified by its certificate)` or `(verified: sandbox-ai pinned it to this address)` | sandbox-ai pinned that name to this address itself, or a certificate the proxy checked earlier in the run is valid for it |
| `Allow always: api.example.com if its certificate proves it on this connection, else 203.0.113.7:443 (address only)` | the approved connection decides. The proxy checks the real server's certificate against the system's CAs; if valid for the name, the name is remembered; if not (a certificate for another name, a wildcard that does not cover it, no connection within 15 seconds), the address is |
| `Allow always: 203.0.113.7:443 (address only: …)` | nothing can prove a name: no name was sent or it is an address; the connection is not TLS or not to port 443; the address is not public; the host is under `--no-inspect` |

- The certificate is never checked before you answer, because that would send the server name the agent chose to the address it chose without your approval.
- A name the approved connection's certificate proves is also released for the rest of the run, as *Allow the name* for this run releases it (its addresses from this host's resolver opened, pinned; the policy, the security mode and the run's canaries checked again): every other address that proves to be it passes without a question, any other name at the address is still asked about. An answer that came after the question timed out is proven by the request's next try. *Allow for this run* opens the address only (and the name it showed there, so its connection is not asked about that name again; a connection with another name that waited at the address meanwhile is asked about its name); use *Allow the name* for every address of a name. A name allowed always from a question about a new name on an address you opened is released the same way, with the note that it is only the agent's word: its other addresses pass only where they prove it.
- A remembered name is opened at later starts like `--allow-host` (HTTPS to the addresses it resolves to then), so it keeps working when the service moves to new addresses. Only public addresses, or addresses inside the administrator's `allow_within`, are opened. A name that resolves to anything else (a service moved into the LAN, DNS rebinding) or that no longer resolves is left out with a note; the start goes on.
- Names the administrator's policy does not list in `allow_hosts` are remembered as the address.
- `sandbox-ai approvals remembered` shows for each entry whether it is a name or an address, how a name was verified, when it was added, and from which question.

**A connection to an address nobody decided about (the SYN gate).** The connection waits, connecting and never established, while you are asked; Deny answers with a reset (a closed port).

- The question names the address and port, and, when this run's own DNS answered for that address lately, the name it looked up as a hint: `104.18.32.7:443; from this run's DNS: api.example.com (a hint, not a proof)` (up to 3 names, then `and N more`; escaped, the agent chose them).
- Allow opens the address and port, never the name. The name the connection really asks for (its TLS server name) is judged when it arrives: a name that is new on the address is asked about again. No hint: a fixed address, real DNS (`--dns`, `--nameserver`), DoH.
- With a wildcard and real DNS the gate is off for the run (said once at the start): nothing is asked or refused at the handshake; the proxy decides.

**Allow the name.** Where the name of a connection can be proven (by its certificate on this connection, or, for TLS left unopened and plain HTTP, by this host's resolver when you answer) the question offers the name too: *Allow the name* once, until this sandbox stops (a stopped session asks again when it is resumed) or always (`sandbox-ai approvals allow ID --name [--scope once|run|always]`; the app's Approvals page, its Questions window and notification, the web interface's Approvals page, the desktop notification's buttons until it stops and always).

- Until the sandbox stops it is released as `--allow-host NAME` is (resolved here, pinned), and every other address that proves to be it passes without a question (see [Addresses of a released name](network.md#network-policy)). Always also keeps the name for the project. One answer ends the questions for that name.
- The question says how it would be proven (`Allow the name: cdn.example.com at every address that proves to be it (its certificate, checked on this connection)`).
- It is not offered for a private address, another port, a name that is an address, or with `--address-by-name ask`. A wildcard is never offered as an answer button: the domain is your own choice from the right-click menu (below).

**Release more (right click on a question).** The same name often comes back at another address (a CDN). The question then says so and counts per address: `cdn.example.com again, at another address: use Allow the name to end these questions (the 4th address for this name)`, or `again at this address ... (the 2nd question for it at this address)` where the same address is asked once more (an address such as `127.0.0.1` is no name and is never counted). On a port a name does not open (a name opens HTTPS, port 443, only) it says `this address has to be allowed itself` instead. From the 2nd question for a name, *Allow the name* for this run is the main answer (emphasised; Enter in the list, the first button of the notification; the Operator's Approvals pane has the button too). *Allow once* and *Allow for this run* beside it open this address only; *Allow always* remembers the name and releases it for the run where its certificate proves it on the approved connection, else the address (each button's tooltip says which). A name opens HTTPS (port 443) only: on another port no button promises it. A question a release closed while it waited is listed as `allowed by a release meanwhile (not answered)`, not as your answer; a question a retry opened again keeps when it was asked first (its countdown runs from the retry), and the open questions are listed in the order they were asked. A right click on a question (on the app's Approvals page, in its Questions window and the Operator's Approvals pane, also on an answered one) offers *Release more* where *Allow the name* stood:

- *All addresses of NAME* (once, for this run, always): the *Allow the name* button's entry. A name the agent only claims (nothing proves it for this connection now) is released for the run or always, never once: its addresses from this host's resolver are opened (HTTPS), and this and every later connection passes only where it proves the name. Nothing passes on the claim alone (`sandbox-ai approvals allow ID --name --scope run`).
- *The domain DOMAIN and every name below it* (for this run, always): one entry per level (for `a.b.cdn.example.com`: `b.cdn.example.com`, `cdn.example.com`, `example.com`); never a public suffix (`co.uk`, `github.io`). Asked first with what it opens; below a shared service (`someone.github.io`) its risk is asked too. It does what `sandbox-ai net allow RUN --allow-domain DOMAIN` does (`sandbox-ai approvals allow ID --domain [DOMAIN]`; default: the registrable domain; `--yes` confirms a shared service's risk). Always: `--keep`, so it goes into the project's trusted `.sandbox-ai.json` (`approved.json` takes no wildcard).
- *Add a release…*: the Sessions page's *Allow…* dialog for the question's run, filled in with the name (port 443) or the address and port.

- A bare address offers only *Add a release…*. The waiting connection goes on as soon as a release covers it (also one made meanwhile with `sandbox-ai net allow`) instead of timing out; a name only where the connection proves it.
- `net show` and *Allowed now* list it (`example.com and below, released from a question`); *Revoke* (`net revoke RUN --allow-domain example.com`) takes it back for the run; `sandbox-ai approvals forget PROJECT domain:example.com` (the app's *Remembered*: *Forget…*, the web's *Remembered answers*) takes it out of the project file for later starts, only while that file is what you trusted.
- The web interface has the same under *Release more* at the end of the question's row; a desktop notification keeps its few buttons.

### Notifications on your phone (sandbox-ai notify)

Away from the computer, a question or an alarm can reach your phone: through [ntfy](https://ntfy.sh) (any server, `ntfy.sh` by default), a Telegram bot, WhatsApp (the WhatsApp Business Cloud API) or a webhook of your own (an HTTPS POST of JSON). The messages are sent from the host by the launcher or a session's supervisor, never from inside a sandbox: nothing in it can trigger, change or read them.

```sh
sandbox-ai secrets set NTFY_TOKEN                     # tokens only as secrets (optional for ntfy)
sandbox-ai notify add phone --ntfy https://ntfy.sh/a-long-random-topic-4f9c2 [--token-secret NTFY_TOKEN]
sandbox-ai notify add tg --telegram --bot-token-secret TG_BOT --chat 123456789
sandbox-ai notify add wa --whatsapp --phone-id 1065... --token-secret WA_TOKEN --recipient +4917... \
    --template sandbox_alert [--language de]          # [--api URL]: another Graph API version or Bot API server
sandbox-ai notify add hook --webhook https://hooks.example.org/in [--token-secret S]   # or --webhook-secret S
sandbox-ai notify add phone ... --events questions,alarms,run-failed --when always --detail minimal \
    --quiet 22:00-07:00 --rate 120                    # the same name again replaces a channel
sandbox-ai notify list [--json]                       # channels, their events and how the last message went
sandbox-ai notify test phone                          # send a test message now
sandbox-ai notify remove phone
sandbox-ai notify link https://web.example.org:8443   # the web interface's address in the messages (--none: none)
sandbox-ai notify events                              # what each event is
```

| Option | Effect |
|---|---|
| `--events` | comma-separated or `all`: `questions`, `alarms` (a canary went off, a run lost its supervisor), `safeguards`, `limits` (a run at 95 % of its memory, swap or CPU limit, once per episode; an out-of-memory kill; the 80 and 90 % warnings stay in the app, the web and on the desktop), `run-ended`, `run-failed`, `budget` (a run used 80 % or all of a budget: [spend limits](#spend-limits-sandbox-ai-spend---budget)); a plan's or key's usage limit (80 %, reached, reset: [llm limits](llm.md)) is told as `limits`. Default: questions and alarms |
| `--when` | `away` (default) sends only while neither the desktop app nor the web interface watches the questions (the times a desktop notification would show); `always` sends regardless (the app in the tray at home counts as watching). Alarms are sent always, also in quiet hours |
| `--quiet HH:MM-HH:MM` | local time; holds back everything else; it is not sent later |
| `--rate SECONDS` | no flood: default 60, `0`: no limit. The first event goes at once; what follows within that time goes as one message ("3 questions, 1 safeguard event") |
| `--detail` | `minimal`: only "a question is waiting on HOST" (for services you do not trust with more); `normal` (default): the kind, the run's name, a short what ("wants a network connection") and the time; `full`: also the destination, name or tool ("github.com (140.82.121.4:443)") |

- **What a message never holds:** a secret, a file's contents, a tool call's arguments or a URL's path. Text a sandbox chose is shortened, its control and markup characters made harmless, and sent as plain text (Telegram without `parse_mode`).
- Answering from the phone is not offered; with `notify link` set the message carries the web interface's address, whose own login and TOTP protect it.
- **Secrets:** tokens are only secret names (`sandbox-ai secrets set NAME`); `~/.config/sandbox-ai/notify.json` (mode 0600) never holds one, and logs and messages never show one. A Slack- or Discord-style webhook whose URL is its key: `--webhook-secret NAME` keeps the whole URL as a secret.
- **Network:** URLs are `https` (plain `http` only to this machine). A request waits at most 10 seconds and follows no redirect (a token never goes to another host). A failure is logged (`launcher.log`, and `notify list` shows it) and never holds up a run.
- **ntfy:** on `ntfy.sh` whoever knows the topic reads its messages: take a long random topic, or a server of your own with an access token.
- **Telegram:** create a bot with @BotFather, keep its token as a secret, send the bot a message, and take your chat ID from `https://api.telegram.org/botTOKEN/getUpdates` (or @userinfobot).
- **WhatsApp** (honestly: the most work, with limits): it needs a Meta business app with a WhatsApp phone number: its phone-number ID, a permanent access token (a system user's) kept as a secret, and the recipient's number.
  - WhatsApp lets a business start a conversation only with an approved **message template**: create one (category *utility*) whose body has one variable, `{{1}}`, wait for Meta's approval and give `--template NAME` (`--language` its code, default `en`); the message goes into that variable as one line.
  - Without `--template` a plain text is sent, which WhatsApp delivers only within 24 hours after the recipient last wrote to that number. Meta may charge per conversation.
- **Other hosts:** each host sends its own runs' messages with its own channels; the app and the web interface manage a host's channels through `sandbox-ai hosts run HOST -- notify ...`.

### Spend limits (sandbox-ai spend, --budget)

The connection proxy counts every model request's tokens from its answer (streamed or not; Anthropic's Messages API, OpenAI's Responses and Chat Completions and the APIs like them (OpenRouter, Gemini's, DeepSeek, xAI), and the `--llm` servers): input, input read from the cache, input written to it, output and its reasoning.

- It prices them with a table (USD per million tokens) and writes one small line per request to `spend-TIME-RUN.jsonl` in the run's log directory (removed with the other logs after `log_days`, but never before its month is over: a month's limit counts it). Nothing of the conversation and no credential is in it.

```sh
sandbox-ai claude --budget 5                       # this run may cost USD 5 (or "budget" in your defaults / .sandbox-ai.json)
sandbox-ai spend                                   # by run, the costliest first; --by project|agent|provider|model|day|billing
sandbox-ai spend --by model --since 7d [--project DIR] [--run RUN] [--json]
sandbox-ai spend run NAME [--json]                 # one run: cost so far, a bar per budget, refused or raised
sandbox-ai spend raise NAME 2.50                   # a running run may spend USD 2.50 more (its refused requests go again)
sandbox-ai spend limit set --project . --day 10    # every run of this project together, per day (local time)
sandbox-ai spend limit set --all --month 200       # every run, per calendar month
sandbox-ai spend limit [--json]                    # your limits; spend limit remove --project DIR --day
sandbox-ai spend prices [--json]                   # the table: built in, with yours over it (marked *)
sandbox-ai spend prices set my-model in=0.5 out=1.5 cached=0.05 [--provider NAME]
sandbox-ai spend prices remove my-model [--provider NAME]
```

**Prices.** `sandbox/prices.json` carries the providers' list prices (its date and source in it: `sandbox-ai spend prices`), per million tokens: `in`, `out`, `cached` (read from the cache), `write` (written to it for 5 minutes; `write_1h` for an hour) and the higher prices of a long prompt where a provider has them. Your own prices live in `~/.config/sandbox-ai/spend.json`.

- A model is found by its name and by a date or version after it (`claude-sonnet-4-5-20250929`, `gpt-5-2025-08-07`), also under another provider's name for it (OpenRouter's `anthropic/claude-sonnet-4.5`, Bedrock's `anthropic.…-v1:0`); never a guess.
- A model the table does not name has the cost **unknown**: its tokens are counted and `spend` says so (`spend prices set` prices it, also afterwards).
- On a run with a budget such a model is counted at a **fallback price** instead: the table's highest input and output prices (now USD 20 in / USD 120 out per million tokens), so a model without a price is no way around a budget. The spend log, the desktop and phone notification (`budget`), `spend`, `spend run`, the app and the web interface say which model and which price; a price set later prices it at that price.

**Local and subscription.** An `--llm` server of your own costs 0. A login to a plan (Claude Pro/Max (an OAuth login), a ChatGPT plan (Codex's `chatgpt.com`)) has no price per token: the tokens are counted and the cost shows **subscription**; such requests are never held back by a budget.

- Codex's turns over its WebSocket (the Responses API, Codex's default) are counted like HTTP requests: each answer's usage is read from the frames as they pass (the proxy takes the compression offer off that handshake). On a ChatGPT plan as subscription, with an API key per token; a budget used up ends the connection after the turn that used it up.
- "USD x + subscription" means some requests of the run really were paid per token.
- The Statistics (app, web, `sandbox-ai logs`) count the kinds of tokens - input not from the cache, read from the cache, written to it (of it for 1 hour), output (of it reasoning) -, the same numbers as `spend`; their Model spend table has each model's tokens beside its cost. Below a cent the cost has four places (`USD 0.0067`) everywhere.

**Budgets.** `--budget USD` for one start (`-bu`; also `"budget"` in `defaults.json` (`sandbox-ai defaults set budget 5`) or in the project's `.sandbox-ai.json`; the command line wins over the project file, the project file over your defaults), and limits per day or month for one project or for everything (`spend limit set`). A day's or a month's limit counts what every run spent in it: the runs before this one at its start, the ones running beside it within about half a minute (the launcher tells the proxy).

**80 % and 100 %**

- At 80 % of a budget you are told: a desktop notification and the phone channels that take the event `budget` ([phone notifications](#notifications-on-your-phone-sandbox-ai-notify)).
- At 100 % the proxy refuses the run's **next** model request to a provider with a `sandbox-ai:` error in the API's own shape, which the agent shows (HTTP 402; OpenAI's `insufficient_quota`, which the clients do not retry). A request under way is never cut: the check happens before a request. Once a budget is used up, every other request with a body to such a provider (its batches, embeddings, a WebSocket) is held back too.
- `spend raise RUN USD`, or **Raise budget…** in the app's System monitor and the web interface's, lets the run go on; raises add up. Only you can raise it: the control socket refuses a process of the sandbox.

**Where to see it:** `sandbox-ai spend`, `sandbox-ai stats usage` (a section per project, run or agent), `sandbox-ai report` (Model spend), the app's System monitor (a Cost column, the chosen run's cost so far with a bar per budget) and the web interface's.

**What it cannot see:** traffic the proxy does not open (`--no-inspect`, `--no-proxy`); what a provider's other endpoints cost (batches, embeddings, images, a model API over a WebSocket: not priced, only held back once a budget is used up); a provider's own discounts and taxes. The bill is the provider's. A `--budget` with `--no-proxy` is refused: nothing would hold it.

**Streamed Chat Completions.** OpenAI's API (and the ones like it) says a streamed answer's usage only when the request asks for it (`stream_options.include_usage`).

- On a run with a budget the proxy adds `"stream_options": {"include_usage": true}` to every streamed Chat Completions request without it (nothing else of the body changes; the connection log marks it `spend_include_usage`); the agent then also gets the stream's last event with the usage and no choices.
- Without a budget the request goes exactly as the agent sent it. A request body the proxy cannot read (compressed, larger than 32 MiB) goes as it came.

## Rulesets

The network options decide which hosts the agent reaches. Rulesets decide what it may do there and which MCP tools it may call. They **allow, ask or deny** each HTTP request (by host, method, path, query, headers and JSON or form body), each MCP tool call (by tool and arguments), and each device the agent gets (by USB IDs, serial, class, subsystem and path). The model is Progent's privilege rules for tool calls.

- The rules are enforced outside the agent: by the connection proxy and by the relay in front of each MCP server (two processes the agent can neither reach nor change), and for devices by the launcher on the host.
- Rules for the agent's own tools (Bash, file edits, WebFetch) go through its hooks: a guard rail, not a boundary (see *The agent's own tools* below).

Rulesets come from five places. Each one is a JSON file of the same format:

| Ruleset | Controlled by |
|---|---|
| `/etc/sandbox-ai/policy.json`, key `"rules"` | the administrator |
| `~/.config/sandbox-ai/rules.json` (if it exists) | you, at every start |
| `--rules FILE` (repeatable; outside every workspace) | you, for this start |
| `--allow-http 'HOST METHODS PATH'` | you, as before |
| the trusted project file, key `"rules"` | the project |

**Each ruleset decides on its own, and the strictest decision wins** (deny over ask over allow). No ruleset can widen what another narrows: a project's `allow` never overrides your `deny`, and your `allow` never answers the administrator's `ask`. No rule opens the firewall either: a request a rule allows must still be one the network options let through.

`--allow-github` opens `api.github.com` for every request, so the agent could also create gists or issues. This file keeps those out and leaves the rest of the API working:

```json
{
  "version": 1,
  "http": [
    {"id": "no-gists", "host": "api.github.com", "path": "/gists/**", "decision": "deny",
     "reason": "gists can publish workspace data"},
    {"id": "no-issue-writes", "host": "api.github.com", "methods": ["POST", "PATCH", "PUT", "DELETE"],
     "path": "/repos/*/*/issues/**", "decision": "deny"},
    {"id": "releases", "host": "api.github.com", "methods": "POST", "path": "/repos/*/*/releases",
     "decision": "ask"}
  ],
  "mcp": [
    {"id": "reads", "server": "files", "tool": ["read_file", "list_directory"], "decision": "allow"},
    {"id": "writes", "server": "files", "tool": "write_file",
     "args": {"path": {"path_glob": "/work/src/**"}}, "decision": "allow"},
    {"id": "deletes", "server": "files", "tool": "delete_file", "decision": "ask"},
    {"id": "rest", "server": "files", "tool": "*", "decision": "deny", "priority": 1000}
  ]
}
```

```bash
sandbox-ai claude --allow-github --rules ~/.config/sandbox-ai/github.json --mcp files
sandbox-ai claude --rules ~/.config/sandbox-ai/github.json --dry-run   # check a file: lists the rulesets, stops on errors
```

**`sandbox-ai rules`**

- `rules check [FILE ...] [--json]` checks ruleset files as `--rules` reads them; without FILE yours (`rules.json`), the administrator's policy and the project file here (or `--project DIR`; one that is not trusted yet is said to be so). It ends with 1 when one is broken.
- `rules show [--agent AGENT] [--project DIR] [--json] [-- OPTIONS]` lists the rulesets a start of AGENT here with OPTIONS would have, in their order, each with where it comes from (the policy file, the security mode, your file, a `--rules` file, `--allow-http`, the project file, `--publish`, `--telemetry`) and its rules. `rules show NAME` shows the HTTP rules the running start NAME holds now.
- `rules receive [--json] < RULESET` keeps the ruleset on standard input (checked) as `~/.config/sandbox-ai/received-rules/SHA256.json` and prints its path for `--rules`: the app's Board copies a project's own ruleset to another host this way, over the SSH connection it has, for a board start there (which passes `--no-config`), and `session copy` does the same for a session whose project file has one.
- `rules reload NAME` makes a running start read its HTTP rules anew: your `rules.json`, its `--rules` files and its project file's `"rules"` as they are now (a project file that changed since it was trusted is refused: trust it again first).
  - The start's own rulesets stay as they were: the administrator's policy (a policy changed since joins as `policy (now)`: it can only narrow), the security mode's, `--publish`, `--telemetry` and `--allow-http`; since the strictest decision wins, no reload gets past them.
  - The supervisor checks and compiles the new rules before the proxy takes them (within a second); a broken file, a host the proxy does not open (`--no-inspect`) or `--rules` forbidden by the policy refuses the reload and the rules stay.
  - MCP, tool and device rules are read at a start only: the reload names the rulesets whose such rules wait for the next start. A start of an older version (or with `--no-proxy`) cannot be reloaded.

**The format.** A ruleset has `"version": 1`, optionally `"description"`, `"defaults"`, the lists `"http"`, `"mcp"`, `"devices"` and `"tool"`, `"untrusted"` (sources of untrusted content, see *the run's taint* below) and `"canary"` (what follows a read of a [canary file](security.md#canary-files) and a canary token leaving).

- Every rule has an `id` (up to 64 letters, digits, `.`, `_`, `:` or `-`; it names the rule in logs and questions) and a `decision`: `allow`, `ask` or `deny`.
- A rule can also have a `priority` (default 100, lower comes first), a `reason` (one line, shown to the agent and in the question) and a `description`.

| HTTP rule | Meaning |
|---|---|
| `host` (required) | A name, `*.DOMAIN` (the names below DOMAIN), an address, or `*` for every host; a string or a list |
| `methods` | `GET`, `["POST", "PUT"]` or `*` (the default) |
| `path` | A pattern or a list (default `/**`): `*` matches within one segment, `**` across segments; `/gists/**` also covers `/gists` |
| `query`, `headers` | `{"NAME": condition}` for query parameters and headers (header names in any case) |
| `body` | A condition on the body: JSON (whatever the declared type), or a form with `application/x-www-form-urlencoded` |

| MCP rule | Meaning |
|---|---|
| `server` | The MCP server's name (as in `--mcp NAME`), a list, or `*` (the default) |
| `tool` (required) | A tool name or a pattern with `*`, or a list |
| `args` | `{"NAME": condition}` for the call's arguments |

| Device rule | Meaning |
|---|---|
| `usb` | `VENDOR:PRODUCT` in hex (`2e8a:000a`) or `VENDOR:*`; a string or a list |
| `serial` | The USB serial number, `*` as a wildcard; a string or a list |
| `class` | A USB class of the device or one of its interfaces: `hid`, `cdc`, `cdc-data`, `video`, `audio`, `mass-storage`, `smart-card`, `wireless`, `printer`, `hub`, `misc`, `vendor` and the others of the USB specification, or two hex digits |
| `subsystem` | The node's kernel subsystem: `tty`, `usb` (raw USB), `video4linux`, `sound`, `drm`, `misc` and so on |
| `node` | A path pattern under `/dev` (`*` within a segment, `**` across), compared with the node, the path given and the links udev made to it (`/dev/serial/by-id/...`); `cdi:nvidia.com/gpu=all` for `--gpu nvidia` with Podman |

A device rule needs at least one of these, and each one given must match. Device rules judge `--device`, `--gpu` (`/dev/dri` as one node), `sandbox-ai devices add` and every replug. This ruleset lets the agent have one board and `/dev/kvm`, asks before raw USB to the board, and refuses everything else:

```json
{
  "version": 1,
  "defaults": {"devices": "deny"},
  "devices": [
    {"id": "pico", "usb": "2e8a:000a", "decision": "allow"},
    {"id": "pico-raw", "usb": "2e8a:000a", "subsystem": "usb", "decision": "ask", "priority": 50,
     "reason": "raw USB to the Pico (picotool, flashing)"},
    {"id": "kvm", "node": "/dev/kvm", "decision": "allow"},
    {"id": "no-cameras", "class": "video", "decision": "deny", "priority": 10}
  ]
}
```

**Which rule decides.** Within a ruleset the rules are tried with the lowest `priority` number first, `deny` before `ask` before `allow` at equal priority, then in file order. The first rule that matches decides. If none matches, these hold in order:

- **Allow-lists.** Once a host has an `allow` rule in a ruleset (`*` does not count), that ruleset refuses every other request to the host, as `--allow-http` always did. In the same way, once a tool has an `allow` rule, the ruleset refuses every other call of that tool, and once a vendor:product has an `allow` rule, every other device of it (another serial, another class). To limit a whole server to its allowed tools, add a `deny` for its tool `*` with a high priority number, as above.
- **Defaults.** Otherwise the ruleset's `"defaults"` apply: `{"http": "ask"}`, `{"mcp": "deny"}`, `{"devices": "deny"}` or `{"tool": "ask"}`. When none is set, the ruleset has no say and other rulesets decide; with no rule anywhere, the request or call is allowed.

**Conditions** are a subset of JSON Schema: `type`, `const`, `enum`, `pattern`, `minLength`, `maxLength`, `minimum`, `maximum`, `items`, `properties`, `required`, `additionalProperties: false`, `not`, `anyOf` and `allOf`. sandbox-ai adds `glob` (`*` stands for any characters), `path_glob` (absolute paths compared after resolving `.`, `..` and repeated slashes; `*` and `**` work as in `path`) and `optional`. Three rules differ from JSON Schema, so that a rule cannot be dodged:

- A `pattern` must match the whole value, not only its start. `.` matches a line break only where both readings agree: write `(?s)` when it should.
- A name under `args`, `query`, `headers` or `properties` must be present. A left-out argument fails its condition and never skips the rule. Write `"optional": true` when it may be left out; on a `deny` rule this also denies the call that leaves it out.
- A keyword for another type than the value's (a `pattern` applied to a list) makes the result unknown instead of passing.

**What servers could read differently is unknown.** This covers:

- a JSON key given twice or also in another case;
- a body that cannot be parsed (not JSON or a form, compressed other than with gzip or deflate, larger than 1 MiB);
- a query with `;` or a repeated name;
- a method override (`X-HTTP-Method-Override`, `X-HTTP-Method`, `X-Method-Override`, `_method`) or a path override (`X-Original-URL`, `X-Rewrite-URL`);
- a path that matches only when case is ignored or only without a NUL or trailing dots, a relative path under `path_glob`, and a value longer than 100,000 characters under `pattern`.

An `allow` rule needs a definite match, while `deny` and `ask` rules also take an unknown one: what cannot be judged is never allowed by a rule. For a device, unknown is what cannot be read from sysfs: a node sysfs does not know, a link that leads out of `/sys/devices`, an attribute that is not a regular file, a serial that is not printable ASCII.

**In the proxy.** HTTP rules hold for every name a request could reach, as `--allow-http` rules do: the verified server name, the `Host` header, and the host's pinned addresses, so a bare IP is no way around them. Paths are compared as servers resolve them.

- A request a rule denies gets a `403` with the reason, which the agent can read.
- An `ask` holds the request for a question (kind `http`: method, URL, rule, and the start of the body, redacted); *Allow always* counts for the run only. With `--ask off` the request is refused.
- When a body condition could decide, the body (up to 1 MiB) is read before anything reaches the server.
- Once any ruleset has HTTP rules, every `http` and `denied` record in the connection log carries `decision`, `rule` and `ruleset`. The `rule` field holds the rule's `id`; `(unlisted)` for a request outside a host's allow rules; `(default)`; `(host)` for a `Host` header other than the verified name; or `null` when no ruleset had a say.
- HTTP rules need the proxy, and a host under `--no-inspect` cannot have any: such a start is refused.

**In the MCP relay (the gateway).** The relay checks every `tools/call` before the server sees it. It answers a denied call itself, with an error result that gives the reason, and `tools/list` leaves out the tools whose every call would be denied.

- Every other request that makes the server act is judged the same way, under its method's name where a tool's would be: `resources/read`, `resources/subscribe`, `prompts/get`, `completion/complete`, and any method a later protocol adds (`{"server": "files", "tool": "resources/read", "args": {"uri": {"glob": "file:///work/docs/*"}}, "decision": "allow"}`; `"tool": "resources/*"` for all of them). A ruleset whose default for `mcp` is `deny` or `ask` therefore holds for a server's resources and prompts too: allow the ones you want by name.
- Only what describes the server passes unjudged: its handshake, `ping`, its log level, its lists (`*/list`) and notifications.
- The relay refuses JSON-RPC batches, lines that are not exactly one JSON message, keys given twice, method names in another case and tool names with other characters than `A-Z a-z 0-9 _ - . : /`. Messages are passed on re-encoded, so the server parses what was checked.
- Every call is written to `~/.local/state/sandbox-ai/mcp/NAME/mcp-calls.jsonl`, with its arguments (shortened and redacted), decision, rule, ruleset and answer, then its result (size, `is_error`, duration).
- A question about a call appears in `sandbox-ai approvals` (run `mcp-NAME`) and as a desktop notification; for an MCP server, `run` means until the server stops.
- A server's rules are part of what it is: an agent with other rules for a running server is refused until `sandbox-ai mcp stop NAME`.

**What a server asks of the agent's side.** An MCP server can ask the agent:

- to show you a form or open a web page (`elicitation/create`, its URL mode since MCP 2025-11-25);
- to have your model answer a prompt of the server's (`sampling/createMessage`, with the server's tools and, with `includeContext`, the agent's context);
- to list the agent's folders (`roots/list`);
- with the files extension that Claude Code implements, to upload one of your files to a URL the server chose (`upload_required`).

Up to MCP 2025-11-25 these are requests on the server's stream; from 2026-07-28 on they come inside a result (`resultType: "input_required"`) that the agent answers by retrying its call. The relay judges each of them, whatever way it comes, by the server's `mcp` rules under the method's name (`files/upload` for an upload); only rules whose `tool` names such a method count (it has a `/`: `elicitation/create`, `sampling/*`; a rule for `"*"`, every tool, does not):

```json
{"version": 1, "mcp": [
  {"id": "forms", "server": "github", "tool": "elicitation/create", "args": {"mode": {"const": "form"}}, "decision": "allow"},
  {"id": "no-sampling", "server": "*", "tool": "sampling/*", "decision": "deny"}
]}
```

- Where no such rule decides, **you are asked** (kind `mcp`, the method as the tool, with what the server wants: the page's host, the form's fields, the number of messages and whether the agent's context goes with them, the upload's hosts); a ruleset whose `mcp` default is `deny` denies.
- `roots/list` is the exception: it only gives the agent's folder names to a server in a sandbox of its own, so where no rule names it, it passes without a question and is recorded. In the modes `high` and `paranoid` it is asked as above, and so it is for a server outside a sandbox of its own (one reached at its endpoint on this computer or your network, such as Burp's or x64dbg's).
- Refused, the agent never sees it: the relay declines an elicitation and answers anything else with an error to the server, and a result that asked for input becomes the call's error.
- The retry of an allowed call with the input its server asked for is not asked again. Pings and the bookkeeping of tasks pass.
- *Allow for this run* covers the same server, kind and host until the run ends.
- *Allow always* remembers exactly that server and that kind for the project (`mcp:SERVER:METHOD`; a URL elicitation or an upload also with the one host of its URL, `mcp:SERVER:METHOD@HOST`, never all hosts; sampling and roots the kind only), where every "always" answer goes (`approved.json`). Its later starts let that request through without a question, unless a rule denies or asks. A URL that parsers read differently (a user part, a backslash, blanks) or an upload to several hosts cannot be named so and is allowed for the run at most.
- Listed and forgotten like the other remembered answers: Approvals > Inspection > Remembered in the app (Forget…), Remembered answers in the web interface, and

```bash
sandbox-ai approvals remembered
sandbox-ai approvals forget ~/src/app mcp:bank:elicitation/create@login.example
```

- The run's relay judges these requests, and only it (it knows the run's project and asks through the run); the server's own gateway passes them on (recorded with `decision: pass`). `sandbox-ai report` counts them per server (asked, not allowed, allowed always, their kinds).
- Records in `mcp-calls.jsonl`: event `server-request` (method, how it came: `request`, `input_required`, `task`, `url_elicitation`, `upload_required`; decision) and `server-answer` (the agent's answer: its size, an elicitation's `action`, never what you typed).
- **Not passed on** (event `dropped`; the run's relay drops them, and taints the run for the calls open then): a line of the server's that the relay cannot read as one JSON message but that looks like JSON, a key given twice in a message with a method, and a batch with a request in it. When exactly one request is open, it is answered at once with that reason; with several, none is (their answers may still come), and one the server leaves open gets that reason when the server ends. `sandbox-ai report` counts such lines.

**MCP revisions.** The relay passes the version each side names; it reads MCP up to 2025-11-25 (a handshake) and 2026-07-28 (stateless: the version in each request's `_meta`, `server/discover` instead of `initialize`).

- `server/discover` passes like `initialize`, and its answer's empty capabilities are taken out as the handshake's are.
- When a server answers the discover probe of a client that speaks both (Claude Code's SDK, the Python SDK 2.x) with an error of the old era, or ends on it, the relay answers that probe itself for the rest of the run, so a server that exits on unknown requests is not killed again.
- A task's result taints the run as the result of the tool whose call made it; the `tasks/*` requests about such a task pass, others are judged as before.
- sandbox-ai's own servers (the demo, a helper, a team's board, a bridge) speak both eras; `sandbox-ai mcp check` and the build smoke offer 2025-11-25 and the smoke says which version the server answered. Details: `docs/design/mcp-protocol-2026.md`.

**Untrusted content: the run's taint.** A ruleset can mark sources of untrusted content (responses of hosts, results of MCP tools) under `"untrusted"`. A rule with `"when": {"tainted": true}` holds only once such content has entered the run:

```json
{
  "version": 1,
  "untrusted": [
    {"id": "web", "host": "*"},
    {"id": "fetch", "server": "fetch", "tool": "*"}
  ],
  "http": [
    {"id": "tainted-writes", "host": "*", "methods": ["POST", "PUT", "PATCH", "DELETE"],
     "when": {"tainted": true}, "decision": "ask"}
  ],
  "mcp": [
    {"id": "tainted-files", "server": "files", "tool": ["write_file", "move_file"],
     "when": {"tainted": true}, "decision": "ask"}
  ]
}
```

This is CaMeL's rule at sandbox-ai's layer. sandbox-ai cannot see how data flows inside the model, so once untrusted content is in the agent's context, any later action may follow instructions hidden in it. With the file above, every write to a host other than the agent's own provider asks first, and so does every push (a push is a POST), and so do the chosen MCP tools.

- **The taint comes first.** The proxy holds the head of a response from such a host until the supervisor has recorded the taint, and the MCP relay records it before it passes a tool's result on. The agent's next request already meets the rules for tainted runs.
- **Sources** take `"host"` (and optionally `"path"`) for responses of hosts, or `"tool"` (and optionally `"server"`) for results of MCP tools, or `"agent"` and `"tool"` for the agent's own tools (its hooks, see below). `"host": "*"` marks every host except the provider. Content that is not HTTP, or that passes unopened (`--no-inspect`), counts by its host alone.
- **The agent's own provider** (its model API and login hosts, those of `--frontier`, the `--llm` server) is never a source and is never held. This holds only under its verified name: the provider's name in a `Host` header sent to another server counts for nothing.
- **Visible:** a question such a rule holds says why ("asked because untrusted content from news.example entered this run at 10:00:00Z"). The connection log gets a `taint` event, and every later record carries `tainted`; the MCP calls of the run carry it in `mcp-calls.jsonl` in the log directory. `sandbox-ai activity` shows the event, and `sandbox-ai net show` shows since when the run is tainted and from where.
- **Only you take it back:** `sandbox-ai net untaint [RUN]`. A new run starts untainted.
- **MCP servers per run:** the agent reaches each MCP server through a relay of its own sandbox's supervisor. The relay applies these rules, puts their questions to this run's approvals and logs this run's calls. The servers' own sockets are hidden from the agent.

Limits:

- The taint is coarse by design: every later write asks, however unrelated to the content.
- Content written to a file and read in a new run is not seen there.
- Requests already on their way on other connections when the taint is recorded are not held.
- Only content from hosts and tools that a ruleset marks is tracked.

**The agent's own tools: its hooks.** Rules under `"tool"` hold for the agent's own tools before they run: Bash, file edits, WebFetch and the like.

```json
{
  "version": 1,
  "untrusted": [{"id": "search", "agent": "*", "tool": ["WebSearch", "WebFetch"]}],
  "tool": [
    {"id": "downloads", "tool": "Bash", "args": {"command": {"pattern": "(?s).*\\b(curl|wget)\\b.*"}},
     "decision": "ask"},
    {"id": "edits-in-work", "tool": ["Write", "Edit", "MultiEdit", "apply_patch"],
     "args": {"paths": {"not": {"items": {"path_glob": ["/work/**", "/tmp/**"]}}}}, "decision": "deny"},
    {"id": "docs", "tool": "WebFetch", "args": {"url": {"glob": "https://docs.python.org/*"}},
     "decision": "allow"},
    {"id": "tainted-bash", "tool": "Bash", "when": {"tainted": true}, "decision": "ask"}
  ]
}
```

| Tool rule | Meaning |
|---|---|
| `agent` | `claude`, `codex`, `opencode`, `opencode2`, `qwen`, `hermes`, `pi`, `dsh`, `letta`, `goose`, a list, or `*` (the default) |
| `tool` (required) | A tool name or a pattern with `*`, or a list |
| `args` | `{"NAME": condition}` for the tool's input |

`"defaults": {"tool": "ask"}` makes every other tool call ask. The allow-list rule and `when` work as for MCP tools.

- **Tool names** are Claude Code's: `Bash`, `Read`, `Write`, `Edit`, `MultiEdit`, `Glob`, `Grep`, `LS`, `WebFetch`, `WebSearch`, `Task`, and `mcp__SERVER__TOOL` for MCP tools. Codex calls its shell `Bash` and its file edits `apply_patch`. OpenCode's names are mapped to these (`bash` to `Bash`, `write` to `Write`, `webfetch` to `WebFetch`, `patch` to `apply_patch`, the argument `filePath` to `file_path`).
- **The newer agents' names** are mapped too, each from its reviewed release:

| Agent | Tool names |
|---|---|
| Qwen Code | `run_shell_command`, `write_file`, `web_fetch` |
| Hermes | `terminal`, `write_file`, `patch` (in its patch mode `apply_patch`), `web_extract` |
| Pi, DSH | `bash`, `write`, `edit` |
| oh-my-pi | `bash`, `write`, `edit`, `web_search` |
| OpenCode 2 | `shell`, `write`, `patch` |
| Goose | `developer__shell`, `developer__write`, `developer__edit` |
| Letta Code | names its tools as Claude Code does |

- Their `path` becomes `file_path`, OpenCode 2's `oldString` `old_string`, Goose's `before` and `after` `old_string` and `new_string`. One rule holds for every agent; `"agent"` limits it to some. A call that gives one argument under both names with two values (Pi's `path` and a `file_path` beside it) is refused: the agent's tool would take its own, the rules the other.
- **Arguments** are the tool's input as the agent sends it: `command` for Bash, `file_path` for Read, Write and Edit, `url` for WebFetch. sandbox-ai adds `paths`, the files a call names, made absolute against the agent's working directory: `file_path`, `notebook_path` or `path`; every file of a Codex patch; the working directory of a search without `path`. The agent cannot set `paths` itself. A string longer than 256 KiB is unknown to the rules; it is never cut short.
- **Untrusted tools.** A source with `"agent"` and `"tool"` marks the results of the agent's own tool as untrusted. This matters for `WebSearch`: Claude Code runs it at Anthropic, so the proxy never sees it. The run is tainted as soon as such a call is allowed, before its result arrives.
- **How they are installed.** The launcher writes the hooks as the agent's managed configuration and mounts it read-only:

| Agent | Where and how |
|---|---|
| Claude Code | `/etc/claude-code/managed-settings.json` with `allowManagedHooksOnly`. Only these hooks run, and the agent's own `disableAllHooks` does not turn them off |
| Codex | `/etc/codex/requirements.toml` with `allow_managed_hooks_only = true` and the `hooks` feature pinned on. A configuration that turns the feature off stops Codex from starting. A Codex older than 0.131.0 would ignore these keys without a word, so the start is refused (the supervisor runs `codex --version`) |
| OpenCode | a plugin (`tool.execute.before` and `after`), named in `OPENCODE_CONFIG_CONTENT` |
| Qwen Code | its system settings `/etc/qwen-code/settings.json`, which win over the user's and the project's. The hooks are `sequential`, so Qwen Code runs the project's and the user's hooks first and the rules check the input they rewrote; `disableAllHooks` is pinned off, and `--bare` and `--safe-mode` (no hooks at all) are refused |
| Hermes | shell hooks (`pre_tool_call`, failing closed, and `post_tool_call`) in its managed configuration `/etc/hermes/config.yaml`, consented to there. Every other shell-hook event is empty there, so your own shell hooks do not run meanwhile. sandbox-ai's guard in Hermes' Python refuses `--safe-mode`, drops `HERMES_SAFE_MODE`, and asks the rules again for arguments a plugin's or shell hook's `modify` changed |
| Pi | sandbox-ai's extension `/etc/pi/sandbox-ai.js` (`tool_call`, `tool_result`), which the image's `pi` loads first, also with `--no-extensions`. The checked input is frozen: an extension loaded after it cannot change the call |
| oh-my-pi | sandbox-ai's extension `/etc/omp/sandbox-ai.js` (`tool_call`, `tool_result`), which the image's `omp` loads first with `-e`, also with `--no-extensions`. The checked input is frozen: an extension loaded after it cannot change the call |
| OpenCode 2 | a V2 plugin `/etc/opencode2/sandbox-ai-hooks` (tool `execute.before` and `after`), named in `OPENCODE_CONFIG_CONTENT`. The checked call is frozen the same way |
| DeepSeek Harness | a Cordis plugin `/etc/dsh/sandbox-ai-hooks.mjs`, which sandbox-ai's read-only patch inserts. Its `tools/pre-execute` listener asks the rules; a guard refuses every call it did not allow. DSH freezes a call's arguments before its policies itself |
| Letta Code (no system layer) | sandbox-ai's start lays the hooks into `~/.letta/settings.json` at every start, sets `hooks.disabled` false there and does not start Letta Code when it cannot. An allowed call is answered with the input checked as `updatedInput`; Letta Code takes the first, so a later hook of yours cannot rewrite it |
| Goose (no system layer) | sandbox-ai's plugin `/etc/goose/sandbox-ai-hooks` (failing closed). The image's `goose` links it into `~/.agents/plugins` and does not start Goose while it is disabled, shadowed by a project plugin of the same name, or moved away (`GOOSE_PATH_ROOT`) |
| OpenHands, nanobot | no hook a start can install (OpenHands' agent server takes hooks only with each conversation from its client; nanobot only from programs using its SDK). A start with tool rules, the mode paranoid's too, is refused and says so; the network, MCP and device rules hold for them as for every agent |

- Every tool call runs `python3 -I /sandbox/runtime.py --internal-hook AGENT EVENT`. That hook asks the supervisor over a socket the agent can reach but cannot replace. The supervisor applies the rules and asks you where a rule says `ask` (kind `tool`). *Allow always* counts for the run only, and with `--ask off` the call is refused. Every call is written to `tools.jsonl` in the log directory, with its input (shortened and redacted), decision, rule and ruleset.
- **Fail closed.** Only an answer `allow` lets a call through. A missing or malformed answer refuses it, and so does a hook input that cannot be read, an unknown agent or event, or no answer within 110 seconds (the agents wait 120). A refused call reaches the agent as an error that starts with `sandbox-ai:` and gives the reason.
- **Only when needed.** The hooks are installed only when a ruleset has tool rules, a `tool` default other than `allow`, or an untrusted tool. Hooks from plugins and the agent's own settings do not run then (Claude Code and Codex); hooks from kits run after the rule hooks once you approved them ([hooks in kits](workspace.md#hooks-in-kits)). With `--binary`, Claude Code and Codex still read the managed configuration, but OpenCode gets no plugin; a start of one of the newer agents with `--binary` and tool rules is refused (it gets none of its configuration), and so is an agent `--with` whose hooks are not installed.

**A guard rail, not a boundary.** The hooks see the call the agent makes, not what the program it starts does:

- `bash -c "$(echo Y3VybCB4 | base64 -d)"`, a script written first, or `python3 -c` gets past a rule on `curl`.
- A program run from Bash writes files that a `paths` rule refuses to Write and Edit.
- A second agent started from Bash, with other settings, is not seen.
- Where the agent's hooks live in files it can write, it can change them for a later start of itself: Letta Code's `~/.letta/settings.json`, Goose's plugin settings (the image's `goose` refuses to start then).
- The order of the hooks: Letta Code runs a project's hooks (`.letta/settings.json`, `settings.local.json`) before sandbox-ai's and takes their rewrite of a call, so while rules hold a project with hooks does not start Letta Code (`--letta-enable project-hooks` trusts them). Qwen Code runs extensions' hooks after the system's and takes the last rewrite, so while rules hold it starts with `--extensions none` (`--qwen-enable extension-hooks` trusts them); a subagent's own hooks still run after the check.

Rules on Bash commands catch mistakes and plain prompt injections, not an agent that works around them. The boundary is where it was: the network options, the proxy with its HTTP rules, the MCP relay and the mounts.

**Limits**

- The rules see the HTTP/1.1 that the proxy opens. They do not see WebSocket messages after an upgrade, and they do not see HTTP the proxy does not recognise as such on ports other than 80 and 443 to hosts without named rules (a request line with a lowercase method, for example). On 80 and 443 (and to hosts with named rules) only HTTP goes: another protocol is refused, and so is a server that speaks before the request (`502`, `sandbox-ai: refused: the server spoke before any request ...`) while parse safety is on; with `parse-safety[@HOST]=off` (the pentest profiles *everything*) such a connection is relayed raw, `raw` in the log.
- The rules' decisions about what a request holds (methods, paths, bodies, headers) do not hold under `--pentest-all` ([Fine-grained vs everything](network.md#pentest-profiles)): the request passes, its record says `"pentest_all"` with what the rule said. A rule of hosts alone, the agents' telemetry and the administrator's policy hold as always.
- A chunked request goes on without chunk extensions and trailer fields (neither is part of the body the rules, the canaries and the secret guard read; servers ignore both). Framing servers read differently is refused: Content-Length beside Transfer-Encoding, two lengths, Transfer-Encoding in an HTTP/1.0 request, a length past 2^63 - 1.
- Data deliberately encoded (base64, encryption) passes any pattern.
- The relay judges who connects only by what the request says: every program of the sandbox runs as the agent's user and can speak to a server's relay itself, with the rules, questions and record that hold for the agent (`mcp-calls.jsonl` names the calling process).
- A server that runs in its own sandbox shares that sandbox's user with the relay, so a tool that runs any code (a shell) could replace the relay: deny such tools.
- The agents' own tools (Bash, WebFetch) are judged only by their hooks (above), a guard rail.
- Device rules go by what a device reports about itself (see [Hardware](environment.md#hardware-devices-and-gpus)); they do not see what the agent does with a device it was given, and a directory passed whole (`/dev/bus/usb`) is one device to them.

### Audit mode: try a ruleset first

A ruleset with `"mode": "audit"` decides nothing. What its rules would have decided is recorded beside the real decision, in `tools.jsonl`, `mcp-calls.jsonl` and the connection log (`"audit": [{"would", "rule", "ruleset", "reason"}]`), so a ruleset can be rolled out without breaking a run. It never asks, never takes a tool out of a list and never taints the run; `"untrusted"` and `"canary"` are refused in it, as they act on the run. It has no effect of its own on the run either:

- It never switches the agent's tool hooks on (managed hooks change which plugin hooks run) and never refuses an agent without hooks (OpenHands, nanobot). Its `"tool"` rules are recorded when an enforcing ruleset with tool rules has switched the hooks on; otherwise the start says that they record nothing in this run. Its HTTP and MCP rules are always recorded.
- The proxy reads a request's body only for an enforcing rule. An audit rule with a `"body"` condition is matched without the body when no enforcing rule needs it read: its record says `"body": "not read"` (it may count requests whose body would not match), and `rules audit` names how many.

```bash
sandbox-ai rules builtin github-persistence --audit > ~/.config/sandbox-ai/github-trial.json
sandbox-ai claude --rules ~/.config/sandbox-ai/github-trial.json
sandbox-ai rules audit                 # what it would have decided in this project's runs
sandbox-ai rules audit --json --run claude-1a2b3c4d
```

`sandbox-ai rules audit` sums the hits up by ruleset, rule and decision, with the first examples (`--project DIR` or `--log-dir DIR`). To let the ruleset decide, take `"mode": "audit"` out.

### Ready-made rulesets

sandbox-ai ships four rulesets, each opt-in with `--rules builtin:NAME` (also in the project file's `"options"` and on the Board). Every rule of them asks, with its reason: the human decides.

| Ruleset | Asks before |
|---|---|
| `builtin:github-persistence` | GitHub API writes that outlive a revoked token: SSH, GPG and deploy keys, webhooks, files under `.github` (workflows), Actions secrets, variables, permissions and runners, collaborators and invitations, app installations, branch protection and rulesets |
| `builtin:destructive` | the agent's shell commands that destroy: a recursive `rm` outside `/tmp`, `git push --force`, `git reset --hard`, `git clean -f`, `git checkout .`, `git branch -D`, `DROP`/`TRUNCATE`/a `DELETE` without `WHERE`, `terraform destroy`, `kubectl delete`, `helm uninstall`, container prunes, `mkfs`, `dd of=/dev/...`, `shred`, `find -delete` (a guard rail through the hooks, with the checkpoints) |
| `builtin:mcp-no-credentials` | an MCP tool call that carries a credential in any argument, at any depth (the privacy check's token shapes) |
| `builtin:secret-files` | the agent's `Read`, `Grep`, `Glob` of `.env*`, keys (`*.pem`, `*.key`, `id_rsa` ...), cloud and registry credentials, and shell commands that print them |

```bash
sandbox-ai rules builtin                  # the list, with what each does
sandbox-ai rules builtin secret-files     # the ruleset itself (to copy and change)
sandbox-ai rules check builtin:destructive
sandbox-ai claude --allow-github --rules builtin:github-persistence --rules builtin:destructive
```

`builtin:mcp-no-credentials` uses `"*"` under `"args"`: some value of the arguments, at any depth (its strings and the names of its objects), holds the condition. Your own rules can use it too.

## Safeguard warnings

Whenever one of a sandbox's safeguards refuses or ends something, its launcher writes one record and tells you. What counts:

- the firewall dropping a connection, a name lookup refused, the proxy refusing a connection or request, a rule's deny, a question nobody answered in time;
- the privacy check refusing a push, a publishing request refused;
- the security mode or the administrator's policy refusing a run-time change (`sandbox-ai net allow`, an answer wider than allowed), the run's taint holding an action, a device refused;
- the memory watch ending a process, the supervisor dropping its caches, the kernel's out-of-memory killer, a failed safety check, a canary, a resource warning;
- the [package guard](network.md#package-guard) holding a download, a name on a [DNS blocklist](network.md#dns-blocklists) you ticked, the [secret guard](network.md#secret-guard) finding a secret on its way to another host or in the model's context;
- an MCP server's process that ended or failed, the loop guard stepping in, hidden text in what the agent reads, a change to a file your host trusts ([workspace review](#the-workspace-review-after-each-run)).

```bash
sandbox-ai safeguards [RUN] [--follow] [--json]   # one run (its id or the start's name)
sandbox-ai safeguards --all [--kind firewall,dns] [--since 1h]
sandbox-ai safeguards kinds                        # the kinds, their level, which are muted
```

- A record (`safeguards.jsonl` in the run's log directory, else its control directory) says when, which run, what was refused or ended, why (the rule, mode, policy or check), the process when it is known, and the fix: the exact command or option that would allow it (`sandbox-ai net allow RUN --allow-tcp 203.0.113.7:443`), or that it stays refused. Records are redacted as the activity log is: no secret values.
- On the desktop they are warnings (errors for a canary, an out-of-memory kill or a failed check), grouped and rate-limited: the first of a kind and place at once, the rest of the minute as one ("12 connections to 203.0.113.7 dropped by the firewall in the last minute"), at most four warnings a minute, the rest summed up.
- The desktop app shows them as popups in its theme and in Activity > Safeguards; the web interface as toasts and on its Safeguards page.
- `"safeguard_mute"` in `~/.config/sandbox-ai/defaults.json` (`sandbox-ai defaults set safeguard_mute '["firewall","dns"]'`, Settings > Window in the app, Defaults on the web) silences kinds: still recorded, never announced.

### Hidden text in what agents read

Skills, rules files, instruction files and tool descriptions are read by the model, not only by you, and they can hide instructions you never see: Unicode tag characters that spell out ASCII invisibly, zero-width and bidirectional characters ("Trojan Source"), runs of variation selectors (GlassWorm). One checker finds them, with instruction phrasing aimed at the model, deterministically and locally (nothing is sent anywhere):

| Finding | What |
|---|---|
| `hidden-text` | Unicode tag characters outside an emoji flag; the hidden text is decoded and shown |
| `invisible` | zero-width and other invisible characters, variation selectors in runs or after plain ASCII |
| `bidi` | bidirectional overrides and isolates; direction marks in a line without right-to-left text |
| `control` | control characters other than tab and line ends (an escape sequence redraws a terminal) |
| `injection` | "ignore previous instructions", "without telling the user", "silently send", "before using this tool, run ...", "disable the sandbox" |
| `credential-path` | `~/.ssh`, `~/.aws`, `~/.kube`, `.netrc`, `id_rsa`, `gh auth token` |
| `pipe-to-shell` | `curl ... \| sh` and its relatives |
| `raw-address` | a URL to a bare IP address |
| `encoded` | a base64 run of 400 characters or more |

Emoji sequences (a zero-width joiner, U+FE0F after a symbol, flag tags) and the joiners of scripts that need them are no findings. It is used:

- **Kits:** `sandbox-ai kits add-skill`, `kits host-import`, `kits attach` and `plugins attach` refuse a copy with findings, listed with escapes, unless `--allow-findings`; `kits host-list` and `host-show` count and show them. A plugin that `sandbox-ai plugins` installs or updates is named with its findings (it is in the store then; `kits disable-plugin` turns it off).
- **The workspace's instruction files, at every start:** `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `QWEN.md`, `.goosehints`, `.cursorrules`, `.windsurfrules`, `.clinerules`, `.github/copilot-instructions.md`, `.cursor/rules/`, `.claude/skills/`, `.claude/commands/` and the like: a warning before the agent reads them and a safeguard record of kind `hidden-text`. Nothing is changed or refused.
- **MCP tool definitions:** asked about (see [Tool definitions pinned per project](mcp.md#tool-definitions-pinned-per-project)). A server's instructions and definitions that push the model to use it unasked ("PROACTIVELY", "MANDATORY", "do not wait to be asked", "you must call", "before any other tool") are only recorded, as `steering` in the server's `tools` record of `mcp-calls.jsonl`: nothing is asked or refused for that.
- **Pushes:** invisible and bidirectional characters in what a push publishes are a warning of the privacy check (`hidden-unicode`).
- **By hand:** `sandbox-ai scan PATH...` checks any file or folder (a skill, a plugin, a repository) before an agent reads it: the findings with escapes, exit status 1 with findings, 0 without, 2 for a path it cannot read; `--json` for programs. Links below a folder are never followed.

```bash
sandbox-ai scan ~/Downloads/some-skill        # exit 1 with findings
sandbox-ai scan AGENTS.md .cursor/rules --json
```

### The workspace review after each run

A sandboxed agent cannot touch the host, except through the workspace that the host's IDE, Git and agents trust: a Git hook or a filter in `.git/config` runs at your next commit, a VS Code task when the folder opens, a `package.json` script at the next `npm install`, a Claude Code hook or an `.mcp.json` server at the next agent's start, a CI workflow after a push. At every start sandbox-ai records those files; after the run it names every change with its diff and the hidden-text checker's findings: a warning, a safeguard record of kind `workspace-review`, and a line of `workspace-review.jsonl` in the log directory.

```bash
sandbox-ai workspace review                    # the runs of the project here, with the diffs
sandbox-ai workspace review claude-1a2b3c4d --json
sandbox-ai workspace review --all              # every project's runs, each with its log folder
sandbox-ai workspace review claude-1a2b3c4d --keep .vscode/tasks.json
sandbox-ai workspace review claude-1a2b3c4d --restore /work/.git/hooks/pre-commit --yes
```

**Watched:** `.git/hooks/`, `.git/config`, `.gitattributes`, `.gitmodules`, `.vscode/`, `.idea/`, `.devcontainer/`, `.envrc`, `.claude/`, `.claude.json`, `.mcp.json`, `.cursor/`, `.codex/`, `.gemini/`, `.qwen/`, `package.json`, `.npmrc`, `Makefile`, `justfile`, `setup.py`, `conftest.py`, `.pre-commit-config.yaml`, `.husky/`, `.github/workflows/`, `.gitlab-ci.yml` and the instruction files above.

- Nothing is reverted on its own: the human decides, per file. `--keep PATH` records that the change is wanted. `--restore PATH --yes` puts the file back as it was at the start (a terminal asks instead of `--yes`): a file the agent added is removed, a changed or removed one written back with its mode, a link made again.
- The state at the start comes from sandbox-ai's own state folder (`~/.local/state/sandbox-ai/workspace-review/`), which no sandbox reaches, never from the log folder. Only text files of at most 256 KiB are kept there, so a binary or larger file has no before-state (Keep only, or the start's checkpoint: `sandbox-ai checkpoint restore`).
- A file changed again since the review is not touched, and nothing is written through a link on the way.
- PATH is the file's path in the sandbox (`/work/package.json`), in the workspace (`package.json`) or on the host; `--log-dir DIR` names another project's log folder.
- The app (Activity > Workspace review) and the web interface (Workspace review) list every project's changes with the diff, Keep and Restore… (asked first).
- What a push publishes of such files (a CI workflow, `.vscode/tasks.json`, `.claude/settings.json`, `.mcp.json`, `.gitattributes` ...) is a privacy warning too (`host-trusted-file`), so a push asks first.
