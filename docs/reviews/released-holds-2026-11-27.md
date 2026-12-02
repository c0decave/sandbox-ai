# Does what you released stay released? (2026-11-27)

The user, 2026-11-27: "bitte prüfe mal ob freigegebene IPs und Namen wirklich für die Session dann freigegeben sind,
ich habe das Gefühl da funktioniert was nicht" - and, the same day, that CDNs cause masses of confirmations.

Every cell below comes from a test that ran against the real code: the supervisor's `RuntimeNetwork` (the nft text
it applies, judged packet by packet by an oracle written in the test), its `ApprovalBroker` and control socket, the
connection proxy (`ProxyServer` with its allow-list file, fed by the supervisor's real channel), the sandbox's
`/etc/hosts` and DNS stub (`dns_logger`), and the host's `sandbox-ai net` and `sandbox-ai approvals` (harness:
`tests/released_holds_harness.py`; tests: `tests/test_released_holds.py`, the app's
`projects/sandbox-ai-app/tests/test_released_holds_app.py`). What no fake can prove (the kernel's nft, Podman, pasta,
a real resolver) is the live check `releases-live` (`scripts/live_check.sh --only releases-live`), which probes from
inside a real sandbox and prints this table for the machine it runs on.

## The matrix

Columns: what the firewall lets pass (FW), what the proxy's allow-list holds and decides (Proxy), what the
sandbox's names resolve to (DNS), what `net show` / the app's *Allowed now* says (Shown), how long it holds, what
takes it back. "asks" = a new question; "refused" = refused without one.

| Release | FW | Proxy | DNS | Shown | Same address:port again | Other port / other address / IPv6 | Holds until | Taken back by |
|---|---|---|---|---|---|---|---|---|
| Connection question, **Allow once** | that address:port, TCP, 30 s, for the waiting connection | `once` list: only the connection(s) that waited pass | - | nothing (`decided` empty) | **asks** | asks | that connection | 30 s timer (firewall) |
| Connection question answered late, **Allow once** | opened at the next try | that next try only | - | `decided`: "next try" | next try passes, the one after **asks** | asks | one try | - |
| Connection question, **Allow for this run** (`--scope run`) | that address:port, TCP only (no UDP) | `tcp` list | - | TCP row, source approval, scope run | passes, unasked (any process, any number) | asks (port 443 of the same address, its IPv6) | the sandbox stops (no timer, no refusal cache) | `approvals deny ID` (refused unasked), `approvals ask-again ID`, `net revoke --allow-tcp`, Allowed now › *Revoke…* (asked again); a connection open then lives on, as their notes say |
| Connection question, **Allow always** | as run | as run | - | as run; `approvals remembered` | passes | asks | every later start (`--allow-tcp` at the start) | `approvals forget` |
| Lookup question, **Allow once** | = for the run (a name stays pinned for the run: its button says so) | | | | | | | |
| Lookup question, **Allow for this run** | TCP 443 of every public address the host found, IPv4 and IPv6 | `https` list, both families | pinned in /etc/hosts; the DNS stub answers A/AAAA from the pins (fixed, F3) | HTTPS rows under the name | 443 passes unasked, IPv4 and IPv6 | port 80, 8443, UDP 443 (QUIC): asks | the sandbox stops | `approvals deny ID` / `ask-again ID` unpin it and close its addresses; `net revoke --allow-host NAME` (an address another allowed name needs stays open) |
| Lookup question, **Allow always** | as run | as run | as run | as run; remembered | | | every later start: the name looked up again then, public addresses only | `approvals forget` |
| Lookup question, **deny for the run** | - | - | refused (NXDOMAIN) | `decided` | refused, no new question | | the run | `approvals ask-again ID` |
| `net allow --allow-host NAME` | TCP 443, both families | `https` | pinned, resolves | HTTPS rows | passes | other port asks | the sandbox stops | `net revoke --allow-host` (all layers) |
| Another address of a released name (`address_by_name` verified, the default) | that address, TCP 443, for that name | `by_name`, never `tcp`: each connection proves its name (certificate and Host, or the host's resolver) | - | *Passed by name (not released by you)* | passes, unasked, when it proves the name; another name there asks | another port asks; a private address never | the sandbox stops | `net revoke --allow-host NAME` (closes it), `--address-by-name ask` (asks as before) |
| `net allow --allow-domain D` | D as --allow-host; names below opened one by one as looked up (answered on the host) | `https` per name | each name pinned when looked up | per name | passes | | the sandbox stops (`net revoke` of the wildcard leaves the names opened, as it says) | `net revoke` |
| `net allow --allow-tcp IP:PORT` (IPv4, `[IPv6]:PORT`) | exactly that, TCP | `tcp` | - | TCP row | passes | asks | the sandbox stops | `net revoke --allow-tcp` |
| `net allow --allow-net CIDR` | every port **and protocol** (UDP too), as its help says | `nets` | - | "all ports" | passes | the network only | the sandbox stops | `net revoke --allow-net` |
| `net allow --dns` / `--nameserver` | UDP 53 of the nameservers for the DNS stub's mark alone (not the agent's own packets, not TCP) | not listed | the stub forwards unpinned names | DNS row | | | the sandbox stops | `net revoke --nameserver` |
| `net allow ... --keep` | as without | | | | | | the project file: every later start and resume | edit the project file |
| A start option / the project file / a remembered "always" | the start's own chain | the start's allow-list | `cfg["pinned"]` and /etc/hosts | start rows | passes | | the run; every start | the option |
| The kill switch (`net cut`) | cut chain over everything | `cut` in the list; open connections ended | lookups refused | cut | refused, **not asked** | | until `net cut off` - then every release holds again | |
| A stricter strict mode (`sandbox-ai mode high`) | mode chain drops what it takes away (open flows too) | ends what the list no longer holds | | | | | | it takes back what was allowed during the run (reset) and the decisions (tests/test_mode_live.py) |
| Paused and resumed (`sandbox-ai pause` / `resume` of a paused one) | everything holds (the same run) | | | | | | | |
| **Stopped and resumed, or restarted** (`sandbox-ai stop` + `resume`, `--restart`) | a new run: start options, the project file, remembered "always" - and, **offered** in one question at the resume (built 2026-11-27), what the last run released for the run and the stop did not save, as start options of the new run alone | | | | yes: passes; no / no terminal: **asks again** | | | at the stop, `keep` offers it, ticked, for the project file; at the resume, *Release these again for this run? [Y/n/choose]* (`--again`, `--again-only ID`, `--no-again`) |
| A companion (`--with`, `agents add`) | the same sandbox, supervisor and proxy: every release holds for it too | | | | | | | |
| A helper, a team member, an MCP server's sandbox | a sandbox of its own: its own supervisor and questions (an MCP server's targets: `mcp allow`) - nothing released for the lead holds there, nor the other way round (by construction; not run as separate cells here) | | | | | | | |
| Another host (the app's and the web's remote path) | the same `sandbox-ai approvals allow|deny ID --scope S` and `net allow|revoke` over `sandbox-ai hosts run` (SSH) - the same argv as here | | | | | | | |

The answer paths and the scope each sends (tested: tests/test_approvals_buttons.py, tests/test_web.py's button driver,
tests/test_approvals.py, and end to end through the real `sandbox-ai` in test_released_holds_app.py):

| Where | Label | Sends | Matches |
|---|---|---|---|
| App: Approvals page, Questions window, Operator, toast, terminal-tab prompt | Allow once / Allow for this run / Allow always (before 2026-11-27: Allow once / Always allow / Always, also for later sessions) | `approvals allow ID --scope once / run / always` | yes - one name per scope everywhere since proposal 1 was built |
| App: Blocked list › Allow for this run / Allow always | | `approvals allow Q --scope run` (a question), else `net allow RUN --allow-tcp/--allow-host --public-only [--keep]` + `approvals ask-again Q` | yes |
| App: Allowed now › Revoke… | Revoke… | `net revoke RUN --allow-tcp/--allow-host ...` | yes (after F2: also the run's decision) |
| Web: Approvals | Allow once / Allow for this run / Allow always (a, r, p) | POST `{"decision": "allow", "scope": "once/run/always"}` -> `approvals allow ID --scope S` | yes |
| Desktop notification (no app or web watching) | Allow for this run (first on a connection or lookup) / Allow once / Allow always / Deny for this run / Block always (before: ... / Block / Block always) | the same scopes | yes - the same words as the app since proposal 1 |
| `sandbox-ai approvals allow ID` | - | once on an open question, run on an answered one (decided 2026-11-27: kept - a script's narrowest; its help says it, and every answer's output names how long it holds in the buttons' words) | as its help says |

## Findings

**F1 - the proxy could miss a new allow-list: a destination allowed for the run was refused, every later try too.**
The proxy re-read its allow-list only when its mtime changed. Two changes within one tick of a coarse file clock (Linux
before 6.13, 4 ms at HZ 250; e.g. two questions answered together, a multi-select "Allow for this run") left it
with the older list: the second destination was refused although allowed ("not approved (answered)"), and every
later try as well, without a question (the broker had it as decided), until something else changed the list. Fixed:
`written_anew` - inode, size and mtime count, and a file read less than 2 s after it was written is read again (as
Git treats a racily clean entry). Test: `test_the_proxy_reads_every_new_allow_list_also_within_one_tick_of_the_clock`
(the coarse clock simulated: each write keeps the time of the file it replaces). Commit 8b2ccf5b.

**F2 - `net revoke` (and Allowed now › Revoke…) of an approval left the run's decision: refused for good, unasked,
while `approvals decided` listed it allowed.** The firewall and the proxy closed it, but the broker still had
"allow for the run": the next connection was refused with "not approved (answered)" and never asked. Fixed: a revoke
drops the decisions it closed (`ApprovalBroker.revoked`, also checked lazily at each question): the next connection
is asked again. Tests: `test_taking_a_connection_back_closes_every_layer...[net revoke]`, and through the app's real
`sandbox-ai net revoke` (`test_the_allowed_now_revoke_closes_an_approval...`). Commit 8b2ccf5b.

**F3 - a name pinned during the run was logged as refused, and the DNS stub answered nothing for it.** The stub knew
only the names pinned at the start. A name pinned by an answer or `net allow --allow-host` that reached the stub again
(an AAAA query for a name with IPv4 only, a program with its own resolver: dig, c-ares) got NXDOMAIN and a line
"lookup of NAME: not in allowed hosts" - which the Blocked list showed with an Allow button. With `--dns` such a name
was forwarded to the nameserver (other addresses than the pinned, open ones). Fixed: the stub reads /etc/hosts'
pins (`HostsPins`, re-read when written anew) and answers a pinned name with its addresses (A, AAAA; NOERROR without
a record of the other family), never forwarded, never logged as refused, never asked about. Start names are answered
the same way now (they got NXDOMAIN from the stub before; getaddrinfo found them in /etc/hosts). Test:
`test_a_name_released_during_the_run_is_not_logged_as_refused_when_looked_up_again`. Commit 8b2ccf5b.

**F4 - "Always allow" promised "this run (this session)"; a stopped session that is resumed asks again.** A resume
of a stopped session (or `--restart`) is a new run with a new supervisor: what was allowed for the run is gone
(`test_what_was_released_for_the_run_ends_with_the_run`). The user reads "session" as the kept session of the
Sessions page. The tooltip, the note after the answer, the (?) text and the Help (app, web; en, de, pl, fi) now say
"until this sandbox stops; a stopped session asks again when it is resumed"; the READMEs say how long each answer
holds. Commit 8567fe9f.

**F5 - the same coarse-clock miss for the run's taint.** Untainted (`net untaint`) and tainted again within one tick
left the proxy untainted: the rules for tainted runs did not hold until the next change. Fixed with `written_anew`
(the local taint of a supervisor that did not answer is kept as before). Test:
`test_the_proxy_reads_a_new_taint_also_within_one_tick_of_the_clock`. Commit 6df8dd63.

Not changed, same pattern but failing closed: `net resume-writes` twice within one tick (the second is not seen: the
pause stays); `rules reload` twice within one tick (the older rules stay until the next reload). The MCP resource
mirror (not a security decision).

## By design, but surprising

- **Allow once is one connection.** A page that opens ten connections to one address asks ten times when each is
  allowed once (SAI-15: "once" let every connection of the sandbox through for 30 s before). Without the proxy
  (`--no-proxy`) the firewall's 30 s are all there is, as the question's help says.
- **A released name opens HTTPS only.** Its port 80 (or 8443, or QUIC over UDP) asks again, as a connection question
  for each address. `--allow-host`'s help says TCP/443; the lookup question's text ("look up NAME") does not.
- **Another address of the same name** (a CDN that answers with other addresses later, or to another resolver):
  with `address_by_name` = `verified` (the default, feature/address-by-name: docs/design/address-by-name.md) a
  connection to it that names the released name passes **without a question** once the name is proven there - its
  certificate checked by the proxy (TLS it opens; the address must first be one the host's resolver gives the name, or
  next to one), or the host's resolver giving the name that address (unopened TLS, plain HTTP) - and the address is
  opened for that name alone (`net show` / *Allowed now*: *Passed by name (not released by you)*); a connection there
  that names another host asks; `net revoke --allow-host NAME` closes what passed by it. With `ask` it asks again,
  per address, as before. Never by name: a private address, another port than 443, what the kill switch cuts
  (tests/test_released_holds.py::test_another_address_of_the_same_name). A name that is not released (a second CDN
  name) still asks; its question offers *Allow the name* (once, until this sandbox stops, always).
- **Denied for the run is refused without a question**, also after `net allow` of the same destination is revoked;
  `approvals ask-again ID` lifts it.
- **A revoke leaves open connections open** (the firewall's established flows, the proxy's open relays); the kill
  switch and a stricter mode end them.

## Proposals - built (2026-11-27, branch feature/answers-scope)

1. **One name per scope everywhere - built.** *Allow once* (this one connection), *Allow for this run* (until this
   sandbox stops), *Allow always* (this project, later starts too) in the app (Approvals page, Questions window,
   Operator, the toast, right-click menus, the Blocked list's *Allow always…*), the web interface, the desktop
   notification, the CLI's help and outputs (`approvals allow` says how long the answer holds in these words), the
   Help, tours, tips, README and README_DE; *Allow the name once / for this run / always* likewise. The deny side:
   *Deny for this run* (the desktop's and the toast's *Block* before), *Deny once*, *Block always*. German *Immer
   erlauben* is the project's scope now (it was the run's); Polish and Finnish had one word for both (*Zawsze
   zezwalaj*, *Salli aina*): *Zezwól na czas tego przebiegu* / *Salli tälle ajolle* is the run's. Guard:
   tests/test_answer_scopes.py (no old name left where a human reads it).

   | Question kind | Allow once | Allow for this run | Allow always | Before (app and web) |
   |---|---|---|---|---|
   | connection (`connect`) | this one connection | that address:port until the sandbox stops | the project (the name when proven, else the address) | Allow once / Always allow / Always, also for later sessions; desktop: Allow once / Allow for this run / Allow always |
   | Allow the name (a connection whose name is proven) | Allow the name once | Allow the name for this run | Allow the name always | ... once / ... until this sandbox stops / ... always |
   | lookup (`dns`) | = for the run (a name stays pinned; its button says so) | the name, HTTPS (port 443) of its addresses | the project | as connection |
   | request (`http`: a rule asks, the package guard, the secret guard) | this request | every same request of the run | an exception rule (package, secret: their allow-list command); a known malicious version: once only | as connection |
   | privacy warning (a push, a write with warnings) | this one | that rule to that host for the run | `privacy:RULE@HOST` for the project (a push: at most for the run) | as connection |
   | MCP tool call / server request (`mcp`, `tool`) | this call | the same call for the run | an exception rule / `mcp:SERVER:METHOD` (else at most the run) | as connection |
   | MCP tool definitions (`mcp-tools`) | this list, this time | for the run | pins the new list | as connection |
   | device | this attach | for the run | (a device rule) | as connection |
   | browser (a page to open) | *Open* / *Open here and allow* | - | - | unchanged |
   | canary alarm | *Continue* | - | - | unchanged |

2. **Allow for this run as the main button - built.** On a connection or lookup question it is the first, primary
   button (Allow once beside it, Allow always after) on the Approvals page, in the Questions window, the Operator,
   the web interface; first on the toast and the desktop notification (neither has a default action). Everything
   else keeps Allow once first. What holds for a stray key (tests/test_answer_main_button.py): Enter in a list
   answers with the first button only in a list the human chose (a click, Tab, the questions' key) - never with the
   focus a window gets when it opens (the Questions window comes up by itself over a dialog: a stray Enter there
   allowed once before); the Questions window has no answer as its default button (QDialog made its first
   auto-default button, Allow once, the default); Space and Enter after a click on a toast's text answer nothing;
   the desktop notification's body has no default action; the web interface's browser notification opens the
   page; a web row takes a/r/p/d only once focused, never by itself. Ctrl+Enter stays once, Ctrl+Shift+Enter the
   run, Ctrl+Shift+A always - a key is a scope, never "the first button". `approvals allow ID` without `--scope`
   stays once on an open question (a script's narrowest); its help says so.
   *2026-11-28 (user: "verrutscht das Fenster immer"):* in the app (Approvals page, Questions window, Operator) the
   main button is emphasised in its place - the order stays Allow once, Allow for this run, Allow always - since a
   button that changed places with the kind of question moved under the mouse; the toast still lists it first (a
   toast's buttons never change). Guard: tests/test_approvals_steady.py.

3. **A resumed session offered what its last run released for the run - built.** At the stop (`stop`, `session
   stop`, `net stop`, the app's and the web's Stop) and before a restart, what the run released for the run (an
   approval answered for the run, `net allow` without `--keep`: hosts, names, addresses, networks, DNS, host ports)
   and that was not saved is kept with the session: `released-for-run.json` in its own directory (never the project
   file; the sandbox reaches only `home/` and `tmux/` there; values checked again when read back). Its next resume or
   restart asks once: *Release these again for this run? [Y/n/choose]* on a terminal, the same list with a tick per
   item in the app's Sessions › Resume and the web interface's Resume. Yes: start options of that run alone (never
   saved into the session's options; offered again at the next resume), no: forgotten; without a terminal nothing
   and a line names `--again`. Never offered: once, `--ask allow`, unrecorded, a login, key or secret, a device,
   workspace or MCP server, what the policy forbids, what the mode refuses at a start - `high` and `paranoid` refuse
   `--allow-host` and `--allow-tcp` there, so nothing is offered in them (each listed with why). `again_at_resume`
   (ask | yes | off) is the setting, as `keep_at_stop`. The session's history (`list --history`: *released again
   for this run: ...*) and the launcher's log say it. Tests: tests/test_released_holds.py (yes/choose/no/no
   terminal, modes, policy, never offered), tests/test_resume_again.py (the real `sandbox-ai keep --last-run`,
   `resume --again ...`, the new run's options), tests/test_web_keep.py, the app's test_resume_again_app.py.

4. **The lookup question says what it opens - built.** "look up NAME (allowing opens HTTPS (port 443) of its
   addresses only)" in the CLI, the desktop notification and the web interface; the app's question, its buttons'
   tooltips and the note after the answer say *A name opens HTTPS (port 443) of its addresses; another port asks
   again.* A connection question to another port (or UDP) of an address of a released name says *NAME is released
   for HTTPS (port 443) only: this port asks* (the supervisor's `https_only`).

5. **Keep "for the run" in the session - built as 3** (the session keeps it, its resume asks).

## What only the live check proves

`releases-live` (optional; Podman or Bubblewrap, the codex image, the internet): from inside a real sandbox - the
kernel's firewall with the runtime chain loaded by nft, the proxy behind the real redirect, glibc's resolver over
/etc/hosts and the DNS stub - before (refused), `net allow --allow-tcp` (open; port 80 and the name's IPv6 refused),
`net revoke` (refused), a question allowed once (open; the next asks), for the run (open; the next unasked; port 80
refused), denied for the run (refused unasked), a lookup allowed (resolves inside to the host's addresses; HTTPS
open), and after `stop` + `resume` of the same session: `--keep` open, the lookup's run release asked again. It
prints the table. Not run here (no Podman, no nft, no kernel namespaces in this sandbox).

## Smaller depth (part D): recorded = effective = shown, taken back = gone

Covered by their own tests, run green for this review: host ports (`net allow --allow-host-port`, tests/test_net.py),
MCP servers' targets (`mcp allow`, tests/test_mcp_targets.py, test_mcp_targets_given.py), devices (`devices add`,
tests/test_devices.py add/list/remove), workspaces (`workspace add`, tests/test_workspaces.py add/list/remove),
Git logins and given credentials (tests/test_git_logins.py, test_credentials_give.py), the security mode
(tests/test_mode_live.py, test_mode_cmd.py: reset takes back), untaint (tests/test_taint.py; F5), a lifted privacy
pause (`net resume-writes`, tests/test_privacy_writes.py). Not re-proved here cell by cell through the harness.
