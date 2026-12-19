# Network allowances: what a sandbox may reach, and why

Status: analysis of 0.1.242 (todos 2026-11-24, "Netzwerkfreigaben ... organisch gewachsen"), the clear wins built
first (section 4), and the bigger changes, decided by the user on 2026-11-24 and built (section 5). Sections 1-3
describe the state before section 5. Nothing here weakens a rule or a default.

## 1. Concepts today

Everything below opens something for the agent's sandbox. What only narrows it is listed apart (1.4).

### 1.1 What a start opens (start allowances)

| Concept | How it is given | Port / scope |
|---|---|---|
| The agent's provider | always, per agent (`PROVIDERS`), off with `--no-provider-defaults` or `--local-config`; `--with` adds each companion's | names, TCP/443 |
| `--frontier` | option; network profiles `development`, `frontier` | OpenAI + Anthropic names, TCP/443 |
| Network profile `--profile NAME` | option | `development` = provider + `--allow-pypi --allow-github --frontier`; `dns`; `egress-all`; `offline` |
| Host set `--allow-pypi`, `-github`, `-gitlab`, `-kernel-org`, `-duckduckgo`, `-npm` (code and help call them "presets") | option | fixed names, TCP/443 |
| `--allow-host NAME`, `--allow-host '*.DOMAIN'` | option | name pinned, TCP/443; a wildcard opens each name below as it is looked up |
| `--allow-domain DOMAIN` | option | = `--allow-host DOMAIN --allow-host '*.DOMAIN'` |
| `--allow-shared-wildcard '*.DOMAIN'` | option (the risk confirmed) | a wildcard below a shared service |
| `--allow-tcp IP:PORT` | option | one TCP port of one address |
| `--allow IP_OR_CIDR` | option | every port and protocol of an address or network |
| `--allow-host-port PORT` | option (Podman) | the host's 127.0.0.1:PORT through a relay |
| `--dns`, `--nameserver IP` | option, profile `dns` | real lookups (each logged); addresses stay closed |
| `--egress-all-allow` | option, profile `egress-all` | every outbound destination (+ DNS) |
| `--offline` | option, profile `offline` | nothing (wins over every other) |
| `--vpn-bypass-host-ports`, `--vpn-bypass-tcp` | option (Tor) | named ports past Tor |
| Project file `.sandbox-ai.json` "options" | file, trusted by hash (`wizard trust`) | every start of the project |
| Approvals "always" (`approved.json`) | an answer "Allow always" | names and TCP targets, every start of the project |
| Implied by other options | `--toolchain` (its registries, unless `--toolchain-offline`), `--git-token-*`/`--git-credentials` (its server; github.com: `--allow-github`), `--api-key HOST=...`, publish logins, `--llm` (its server), `--AGENT-enable` features | the names/ports each needs |
| Your defaults `defaults.json` | file | no allowances: only `subnet`/`subnet6`, `mode`, `ask_timeout` ... |
| Preset (`--preset NAME`, ready setups) | option | its options join the start's (any of the above) |
| A released name's other addresses (`--address-by-name verified`, the default) | any name above, its port 443 | an address nobody released passes once it proves the name (certificate and Host, or the host's resolver); listed apart as *passed by name* ([address-by-name.md](address-by-name.md)) |

### 1.2 What is added while it runs (run allowances)

| Concept | Where | Holds |
|---|---|---|
| `sandbox-ai net allow RUN ...` (the same options as the start, plus Git logins and `--api-key`) | CLI; app: Sandboxes page › Allow…; web: Network card › Allow… | until it ends; with `--keep` also written into the project file |
| `net revoke` | CLI; app: Sandboxes › Revoke…, Approvals › Allowed now › Revoke…; web: Network card › Revoke | takes back what the run added (never the start's) |
| An answer to a question: Allow once / Allow for this run / Allow always (the project) | app: Approvals › Questions, the Questions window, notifications; web: Approvals; CLI `approvals allow --scope` | once, the run, or `approved.json` |
| Blocked list: Allow for this run / Allow always… / Ask again / Deny for this run | app: Approvals (Refused tab); web: Network card › Refused during this run, Approvals | the run, or the project (file or ruleset exception) |
| `net show --keep` / `--keep-all` | CLI; app: What it may reach… › Keep for later starts…; web: Network card › Keep for later starts… | moves the run's allowances into the project file |
| `net allow --public-only --keep` | CLI | into `approved.json`, not the project file |
| `git-logins give`, `secrets give --api-key` | CLI; app: Credentials › Give to a running sandbox… | the run (`--keep`: later starts) |
| `toolchain attach`, `mcp attach --live`, `workspace add` | CLI; app: Sandboxes › Add… | open their own registries/servers for the run |

### 1.3 Where it is shown (before this branch)

| Place | Shows | Missing |
|---|---|---|
| `sandbox-ai net list` | profile, VPN, approvals waiting, names added, cut | the start's allowances |
| `sandbox-ai net show RUN` | what was added during the run, kill switch, taint | **the start's allowances and every source** |
| `sandbox-ai --dry-run` plan | `https_hosts`, `allow`, `allow_tcp`, `host_ports`, `nameservers`, profiles | sources |
| `sandbox-ai approvals remembered` | `approved.json` per project | - |
| App › Board › Network part (and VPN, Toolchains, LLM parts) | the start's own options, before it starts | what other parts imply (toolchain registries, Git server, LLM), sources |
| App › Start (Expert) › groups Network, Proxy & privacy | the options as fields | as above |
| App › Sandboxes › Allowed during the run | `net show` text (added during the run only) | start allowances |
| App › Approvals › Allowed now | added during the run, Revoke | start allowances; its explanation sent the user to the Board |
| App › Approvals › Remembered | `approved.json`, Forget… | the project file's allowances |
| Web › Starts › Network… card | added during the run (Revoke each), refused (Allow…), Keep | start allowances |

### 1.4 What only narrows (never opens)

Administrator policy (`forbid`, `allow_hosts`/`allow_within` ceilings, `max_approval_scope`, `mcp_network`), the
security mode (high/paranoid refuse options that open hosts, cap the approval scope), the kill switch (`net cut`, File ›
Emergency stop), the taint (untrusted content), Tor/VPN (everything through the tunnel), rulesets and `--allow-http`
(per request), the package guard, the secret guard, `--ask off`.

### 1.5 MCP servers

Each server's sandbox has its own network, in other words: `--network none|full|allowlist|lan`, `--allow-private
CIDR`, `--allow-tcp IP:PORT` (`mcp add`, `mcp set`; app: MCP servers › Add/Settings; Board › MCP part). It is not
part of the agent's allowances and is not listed with them.

## 2. Problems found

1. **No place answers "what can this sandbox reach, and why".** `net show`, the app's "Allowed during the run" and
   "Allowed now" and the web's Network card list only what the run added; the start's allowances (the larger part,
   and the ones a user cannot remember: provider, profile, project file, approvals kept always, toolchain registries,
   a Git server) were visible only as options before the start (Board, Expert page), never with a source, never for
   a running sandbox. The Approvals page explained "What its start options allow is on the Board (Network)" - the
   Board shows the options, not what they mean, and not those of a start made elsewhere (CLI, web, a team).
2. **One word, two scopes.** The questions' "Always allow" is for the run (user's wording, 2026-11-19); the Blocked
   list's "Allow always…" was for the project - in German both read "Immer erlauben". The run scope itself has two
   labels: "Always allow" (questions) and "Allow for this run" (Blocked list). (Fixed 2026-11-27: Allow once /
   Allow for this run / Allow always everywhere - docs/reviews/released-holds-2026-11-27.md, proposal 1.)
3. **Two stores keep "for later starts"**: the project file (`net allow --keep`, `net show --keep`, the Blocked
   list's "always" for a destination) and `approved.json` (an answer "Allow always", `net allow
   --public-only --keep`). They are shown in different places (the file nowhere as allowances; `approved.json` under
   Remembered), forgotten in different ways (edit and re-trust the file; Forget…), and a user cannot tell which one
   holds a destination.
4. **"Preset" means two things**: `--allow-PRESET` (a fixed set of host names; `net allow --help` and the app's Allow…
   dialog call them presets) and `--preset NAME` (a ready setup of a whole start, the Presets window).
5. **"Profile" means four things**: network profiles (`--profile`), model profiles (`llm profiles`), VPN profiles
   (`--vpn PROFILE`), browser profiles (`--browser-profile`).
6. **Several entry points for the same allowance during a run**: a Git login or API key can be given by Allow… (Git
   login field; the web card also has an API key field, the app's dialog has none), Credentials › Give to a running
   sandbox…, `git-logins give`, `secrets give`, `net allow --git-token-*`/`--api-key`.
7. **Two views of the same list in the app**: Sandboxes › "Allowed during the run" (text, with Untaint… and Keep…)
   and Approvals › Allowed now (table, with Revoke…).
8. **The MCP servers' network** uses other words (`none|full|allowlist|lan`) than the agent's (`offline`,
   `egress-all`, `--allow-host`, `--allow` for a network).
9. **`--allow` alone** opens every port and protocol of an address or network: the broadest per-address option has
   the least telling name, next to `--allow-host` (443 only) and `--allow-tcp` (one port).
10. **`--dns`** reads as "the network is open" but only makes lookups real (addresses stay closed): the app and help
    say so, the option name does not.

## 3. The proposed clear model

Few concepts, one place:

- **Start allowances** - what the start opens, each with a **source**: the agent's provider, a network profile, a
  host set, the start's own options, the project file, approvals kept always, or another option that needs it (a
  toolchain's registries, a Git login's server, an API key's host, `--llm`, an agent feature).
- **Run allowances** - what was added while it runs (Allow…, an answer once or for the run); Revoke takes it back;
  Keep for later starts moves it into the start allowances of the project.
- **How long each holds** - this start, every start of the project (project file, approvals always), until the run
  ends (run allowances).
- **Limits that only narrow** - policy, security mode, kill switch, taint, VPN/Tor, request rules, guards: named as
  notes, never as allowances.
- **One place** - "What it may reach": every allowance of a running sandbox with source and how long it holds, the
  run's with Revoke - the same list in the CLI (`sandbox-ai net show`), the app (Approvals › Allowed now; Sandboxes ›
  What it may reach…) and the web (Network card).

## 4. Built first (no product decision needed)

- `agent_sandbox.reach(a)`: every allowance of a start with its source (`provider`, `frontier`, `profile`,
  `project`, `option`, `approved`, `toolchain`, `git-login`, `api-key`, `publish`, `llm`, `feature`), a detail (the
  agent, the profile, the project file's path, the toolchains) and, where it outlasts the start, its scope. What other
  options open is recorded where they open it (`parse_args`: `note_opened`), so nothing is guessed afterwards. It only
  explains: a failure lists nothing and never stops a start (`recorded_reach`).
- `run.json` "reach" and the dry run's plan "reach" carry it.
- `sandbox-ai net show RUN`: "what it may reach from its start" (KIND, SOURCE, HOLDS FOR, WHAT) above "allowed during
  this run"; `--json` adds `started`. A run of an older sandbox-ai says its start is not recorded.
- App › Approvals › **Allowed now**: the start's allowances below the run's, with the columns Why and Holds for; they
  are never revoked from there. The explanation says what the list is instead of pointing at the Board.
- App › Sandboxes: "Allowed during the run" is **What it may reach…** (the whole `net show`), also in a terminal tab's
  "While it runs" menu and the help.
- Web › Network card: **From its start** (Kind, What, Why, Holds for) above "Allowed during this run".
- The project scope's button reads **Allow always…** (before 2026-11-27: Always, also for later sessions…) in the Blocked list as on the questions
  (problem 2's collision; English and German).

## 5. Decided (user, 2026-11-24)

| # | Proposal | Decision | What was built (branch feature/net-proposals) |
|---|---|---|---|
| A | Call `--allow-PRESET` **host sets** | approved | "Host set" / "Host-Set" in `--help` ("Host set: allow ..."), `net allow --help` and `net`'s usage (`--allow-SET`), the app (Allow… dialog: a "Host sets (TCP/443)" heading; the setup wizard's row; the Help), the web (Network card: "Host sets"), the READMEs, the skill source (scripts/skill_source) and the tours; the options are unchanged. "Preset" now means only a start template (`--preset NAME`). The video narration source (docs/video/storyboard.py) is updated; the videos `network`, `app-web` and the app-pages series' `approvals` need a re-render |
| B | One run-scope label | rejected then; **built 2026-11-27** (the user's complaint): Allow for this run everywhere, Allow always the project's | feature/answers-scope |
| C | One store for "later starts" | **rejected**: `approved.json` stays | - |
| D | Git logins and API keys during a run only from Credentials | approved | The app's Allow… dialog has no Git login field; its *Git login or API key…* closes it (what was typed is kept as a draft) and opens Credentials for the host. Credentials › Git logins › Give to a running sandbox… with no login chosen gives one whose token is in a variable, a secret or a file (`git-logins give --env/--secret/--file`): nothing the dialog could do is lost. The web's Network card has no Git login or API key fields; its *Git login or API key…* opens the page Logins at *Give to a running sandbox* (a Git login, an API key, for a running start, that start chosen; the same `net allow` request as before, with the into-the-sandbox question). `sandbox-ai net allow --git-token-*`/`--api-key` stay on the command line |
| E | One app view of what a sandbox may reach | approved | Sessions › What it may reach… (and a terminal tab's While it runs) opens Approvals › Inspection › Allowed now for that run (this machine's or a host's start); it has Revoke…, Untaint… (only for a tainted run), Keep for later starts…, Keep everything for later starts… and Copy as text (the plain text of `sandbox-ai net show RUN`, read on its host). The separate text window is gone |
| F | `--allow-net IP_OR_CIDR` as the documented name of `--allow` | approved | `--allow-net` is the first long name in `--help`, `net allow\|revoke --help` and the READMEs; `--allow` stays an alias everywhere: argparse takes both, `canonical_options` writes `--allow` (what project files, presets, kept starts, MCP definitions, board bundles, the app's fields and older hosts read), completion offers both, the security modes name `--allow-net` |
| G | MCP servers' network in the agents' words | approved | `mcp add\|set --network offline\|egress-all\|allowlist\|lan`; `none` and `full` are taken as aliases (command line, catalog entries, `mcp.json`, the app, the web) and shown in the new words (`mcp list`/`show`, `mcp catalog`, doctor, the app's combo boxes and catalog table, the web's MCP page). Stored as before (`none`, `full`) so an older sandbox-ai, its app and a host read them |
| H | Board › Network part shows what other parts open | to the board agent | - |

Besides (same day, the user): the app's Approvals page has two tabs, **Questions** (the questions of every host, as
before; its title counts the open ones) and **Inspection** (which sandbox, Allowed now, Remembered, each with the
whole height). Its questions are no longer a panel above the page. It opens on Questions; the tab chosen stays while
the app runs; a new question never switches it; every way to a lower section (Sessions › What it may reach…, a
refusal's "Inspection › Remembered › Forget") opens Inspection there; the answer keys act only on Questions.

## 6. Not changed

No rule, default, check or ceiling: `reach()` reads what the start already decided; the app and the web only show
more. The kill switch, the taint, the policy and the mode are named as narrowing, not listed as allowances.

## 7. The SYN gate: a destination that is not allowed never completes a handshake (review 2026-12-10)

The firewall redirects every TCP connection of the agent to the connection proxy. Until this change the kernel therefore
completed the handshake with the proxy for **any** destination: a connect scan saw every port open, an HTTP proxy
inside the sandbox answered `200 Connection Established` for `1.1.1.1:443`, and only after that came silence (a question
was open) or a reset. The user's rule: *a connection to a destination that is not allowed must never become
established.*

Now the first packet of a redirected connection (its SYN) is judged by the destination the agent meant (`ct original`),
in the firewall's chain `proxied` (`agent_sandbox.firewall_rules(gate=...)`, `runtime.gate_matches`, `gate_rules`):
(Since 0.2.83 the allow-lists these chains look at are in named nft sets, `runtime.SET_LAYOUT`, one rule per set: a rule per
address made a long list a batch nft could not send, "Message too long".)

| destination | what happens |
|---|---|
| allowed (the start's allowances, the chain `gate` with what is allowed during the run, a relayed host port, once) | the redirect is accepted: the handshake completes with the proxy, which then checks as before |
| the human denied it for the run (chain `refused`) | `reject with tcp reset`: a closed port |
| nobody decided, questions on | **dropped**: the client's TCP stack sends the SYN again (1, 3, 7 ... 63 s); the supervisor asks the human (`runtime.SynWatch` reads the sockets in SYN_SENT of `/proc/net/tcp`, files a `connect` question without waiting); once allowed, the next SYN goes through |
| nobody decided, questions off (`--ask off`) | the destination is **recorded**, then `reject with tcp reset` at once (below) |

**What `--ask off` records (fix 0.2.81).** Without questions the proxy never sees the refused connection, so its
`connections-*.jsonl` cannot hold it (it held an `event: denied` before the gate). The chain `proxied` therefore adds
the destination the agent **meant** to the sets of dropped destinations right before the reset
(`runtime.gate_record_rules`: `meta nfproto ipv4 meta l4proto tcp add @denied4 { ct original ip daddr . meta l4proto .
ct original proto-dst }`, the same for `ip6`/`@denied6`; nft types `ct original proto-dst` as a port only after a match
of one transport protocol in the same rule, so each rule names `tcp` first - the redirect to the proxy is TCP only; the packet's own destination is the proxy's loopback port by then, so the
output chain's recording would name that). The supervisor reads those sets as it reads every dropped destination
(`runtime.poll_denied`, each destination once) into `egress-denied.jsonl` - `{"address", "protocol": "tcp", "port"}`
and the process whose socket is still in `/proc/net/tcp`, or why none - which the activity timeline (a `denied` network
event "denied: tcp to ADDRESS:PORT", the app's Activity page), the Blocked list (with Allow), the safeguards,
`sandbox-ai logs` (refusals, summary, with the `--allow-tcp` suggestion) and the report already read. No second format; the refusal is
**not** in `connections-*.jsonl`, which only holds what reached the proxy. With questions the question is the record
(the chain only drops). A destination the human denied (chain `refused`) was recorded by its question. The mode chain
(`sandbox-ai mode`) records what a stricter mode took away the same way: it recorded the proxy's loopback port before.
Fail-safe: these rules only add to a set, so a firewall nft refuses with them is loaded again without them
(`runtime.gate_record_less`: in `inner_bootstrap` and in the nft call of `RuntimeNetwork`), with a warning on standard
error; the verdicts are the same, those refusals are then not recorded.

What follows from it, for the owners of these parts:

- An open connection is accepted by state (`ct state established ... tcp`) and is ended by the proxy itself when its
  destination is taken back (`net revoke`, `mode`, the kill switch).
- "Allow once" opens the destination for `RuntimeNetwork.ONCE_GATED_SECONDS` (70 s, was 30 s): a client's SYN comes
  again after at most 32 s. Other connections to the same address and port may pass the gate in that window; the proxy
  still asks for them (`once_allowed`).
- **The proxy no longer sees a connection to an undecided destination**, so what it learned from the first bytes is
  missing from such a question: the question names address and port only (no TLS server name, no "Allow NAME" offer),
  and an address cannot pass **by name** (`address_by_name`: the certificate or the host's resolver proving the name)
  - the names are opened by their pinned addresses, and a name below a wildcard when its lookup is answered by the stub.
  The one combination that needs the handshake first - a wildcard with real DNS (`--dns`, `--nameserver`), whose
  addresses only the connection proves - runs **without** the gate (`agent_sandbox.syn_gate`).
- **The question's name hint (decision 2026-12-14).** The question may name what this run's own DNS answered for the
  address: the stub (`runtime.dns_logger`: a pinned name, one below a wildcard, a forwarded lookup) notes
  `name -> addresses` in `runtime.DnsHints` (bounded: 5 minutes, 4 names per address, 2048 addresses, a name at most
  253 characters, one short lock - a flood of lookups costs a fixed amount of memory and never blocks a lookup);
  `SynWatch` adds up to 3 names and the count of the rest as `dns_hint` (`approvals.dns_hint_note`: "from this run's DNS:
  api.example.com (a hint, not a proof)"; escaped everywhere, the agent chose the name; only a plain host name is
  named - a forwarded lookup's label is any bytes, and one with a comma read as two names). No name known (a fixed
  address, real DNS, DoH): the address only. **A hint is never a proof**: Allow opens the ADDRESS and port, and the
  name the connection really asks for (its TLS server name) is judged by the proxy when it arrives (`name_gate`: a
  name that is new on an address the human opened is asked again) - `tests/test_syn_gate_hint.py` holds that a hint
  naming one site and a connection naming another leads to that second question.
- **A wildcard with real DNS** (decision 2026-12-14): the gate stays off for the run (`agent_sandbox.syn_gate`); the
  start says it in one line (`wildcard_dns_note`, in the launcher's and the run's log); nothing is asked or refused at
  the handshake.
- A host port forwarded by pasta (`--allow-host-port`) is accepted by `oifname "lo"` before the gate (the redirected
  packet still leaves by the loopback); the proxy checks it as before.
- The kill switch's chain comes first; the mode chain gates the redirect by what the mode leaves reachable.

**Dial first (review of ARTEX r2, finding 1, 0.2.84).** An allowed destination's handshake still completed with the
proxy before anything was known about the target, so a connect scan of an allowed address (nmap -sT, ARTEX's agents) saw
all 65535 ports open - a closed one reset only after `connect()` had succeeded - and each filtered port held a proxy
connection for 30 s. Now the chain `proxied` (and `gate`) sends what an address range or an address and port let
through, and everything with `--egress-all-allow`, to the chain `probe` (`runtime.gate_lines`, `PROBE_CHAIN`); HTTPS of
an allowed name, the nameservers' TCP 53 and the host's ports are accepted before it, as they were. The chain looks the
connection up in the sets `probe_open*`, `probe_closed*`, `probe_unreachable*` (elements with timeouts, 30 s; open 3600
s) and drops it otherwise. The proxy (`runtime.SynProbe`, one thread, non-blocking dials, 256 at once) reads the sockets
in SYN_SENT of `/proc/net/tcp` every 20 ms while a scan may be on (60 s after a dial, or after a connection the firewall
let through at once reached the proxy - that one wakes the look too), every 0.2 s else (each look walks the kernel's
whole table of connections, about 1 ms on a large host) - not its own user's, only what its allow-list holds for a dial
(`SynProbe.wanted`: the same kinds as `gate_lines`, plus "once" and a proven name) - dials each destination, and tells
the supervisor the answer over its channel (`probed`); the supervisor (`runtime.ProbeResults`) puts the answers that
come within 5 ms into the sets in one call to nft (`probe_script`: out of the other two sets, then into its own). The
client's next SYN gets the destination's answer - nmap -sT's second one, after its min_rtt_timeout (100 ms, 50 ms with
-T5) once a port answered at once: nmap closes the first socket then, Linux's own SYN retransmit after 1 s never comes
(CI 15 of 0.2.84: with a look every 0.2 s a closed port was "filtered"); a client that waits gets it with that
retransmit: the redirect (the proxy takes the connection it dialed, `SynProbe.take`: one connection at the target, not a
dial and then another; an unused one is closed with a FIN after 10 s), `reject with tcp reset`, `reject with icmpx type
host-unreachable`, or the drop (no answer within 5 s: filtered, nothing is put into a set). The proxy's own dial that is
refused later corrects an open answer (`SynProbe.correct`). Each dial is one record in the connection log (`event:
probe`, or `event: error`, `stage: probe` with its failure). A probe answer opens nothing: the chain is reached only
through an allowance. Should nft refuse the answers, or the proxy not read `/proc/net/tcp`, the chain `probe` accepts
everything from then on (`PROBE_OFF`) - said on standard error and as a safeguard. Cost: the first connection to a new
address and port waits about a second, one per hour for an open one. macOS: the sandbox runs in podman machine's Linux
VM with the same firewall and proxy - the same behaviour. Bubblewrap (slirp4netns) completes handshakes itself: no
change there (above). Not possible in the sandbox: SYN and UDP scans (no raw sockets, `--cap-drop=ALL`) - `nmap -sT -Pn`
is the scan. Tests: `tests/test_dial_first.py` (the proxy's dial with real sockets, the supervisor's batching, the
channel), `EgressDefaultDenyTests.test_dial_first_*` (by packets), `tests/test_syn_gate_live.py` (the kernel: open,
refused, EHOSTUNREACH, held, switched off).

**pasta's resets (CI 16 of 0.2.84).** A pasta before 2025_01_21 (Ubuntu 24.04's passt 0.0~git20240220) answers a
connection the host refuses with a RST without the ACK flag; a socket in SYN_SENT drops that (RFC 9293 3.10.7.3), so
the proxy's dial of a closed port waited its 5 s and ended "filtered" - the ARTEX flow's nmap -sT saw the closed port
filtered, and without the proxy a refused connection hung the same way. pasta's fix (passt db2c91ae) sets ACK on every
RST; a sandbox on pasta's network (config.json `pasta_rst`, not behind a VPN) gets the same from the table
`agent_sandbox_rst` (`runtime.pasta_rst_text`: prerouting, priority -300 - before conntrack -, a bare RST from the link
gets ACK; its acknowledgement number is already the SYN's). Loaded after the firewall, best effort: nft refusing it is
a warning (`pasta_rst_start`). Tests: `tests/test_pasta_rst.py`.

Live proof (needs a namespace with CAP_NET_ADMIN, skipped here): `tests/test_syn_gate_live.py`. Without a kernel:
`tests/test_agent_sandbox.py: EgressDefaultDenyTests` (every protocol, family and address class, through `tests/nft_sim.py`),
`tests/test_syn_gate.py` (the supervisor's side).
