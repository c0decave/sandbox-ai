# Network approvals: from a released question to packets, locally and on another host

Status: reviews 1 and 2 of the network release (user 2026-12-10: in a remote sandbox "Auflösen freigeben" was set, yet
the agent said it did not work). Review 1 is the core side - the machine where the sandbox runs (sections 1 to 5);
review 2 is the answering side - the app, the web interface and the command line as they reach a sandbox on another
host (section 6). Tests: `tests/test_network_approvals_local_remote.py` (a real DNS stub, a real
broker and a real `approvals allow`; only the host's resolver and the firewall are fakes).

## 1. The path of a name lookup, step by step

Everything below happens on the machine that runs the sandbox. An answer given on another machine is only a command
run there (section 2); nothing of it is applied by the machine that was clicked.

1. The agent looks a name up. libc reads the sandbox's `/etc/hosts` first (`hosts: files dns`): a pinned name never
   reaches the DNS stub. An unpinned one goes to the stub (`runtime.dns_logger`, resolv.conf `nameserver 127.0.0.1`).
2. The stub refuses at once with NXDOMAIN (no SOA record: resolvers do not cache it), writes `egress-denied.jsonl`
   and files the question `ID.json` in the run's `approvals` directory without waiting (`ApprovalBroker.ask(wait=
   False)`). A further lookup of the same name while the question is open files nothing; a lookup after its time
   (`--ask-timeout`, 60 s) opens the same question again (`.state` "open", "tries" + 1). Names below a released
   wildcard, and names released at the start that did not resolve then, are different: the stub waits for the host
   (`held`) and answers with the addresses itself.
3. The launcher's watch (and the app, the web interface, a phone) shows the question. The human answers with
   `sandbox-ai approvals allow ID --scope once|run|always` (`approvals.answer`), on this machine or over SSH on the
   host.
4. `answer` resolves the name **on the host** (through the run's VPN, never past it), keeps the public addresses,
   writes `ID.answer` ({"decision", "scope", "addresses"}) and, **after** the supervisor wrote `ID.done` (its firewall
   change is made), pins the name in the sandbox's `/etc/hosts` (`net.update_hosts`: the same inode, so the bind
   mount sees it at once). "Once" becomes "run" for a name (it stays pinned). "Always" waits for `.done` too and then
   writes `approved.json` of the project.
5. The supervisor (`ApprovalBroker._settle`, every 0.2 s; `_late_loop`, every second, for a question that timed out)
   reads the answer, caps its scope (mode, policy) and applies it: `RuntimeNetwork.change({"op": "allow", "https":
   addresses})` - nft runtime chain and the proxy's allow list, **port 443 of those addresses only** - and writes
   `.done`. A late answer (after the 60 s) is applied the same; only "once" of a connection is kept for the next try.
6. The next lookup finds the name in `/etc/hosts`: libc answers from it, the stub (Chromium, c-ares, Go) answers from
   `HostsPins`: A and AAAA with the pinned addresses, NOERROR without answers for any other type.
7. The connection to the address on port 443 passes the firewall; another address of the same name passes where it
   proves the name (`--address-by-name verified`, docs/design/address-by-name.md); another port (80, 22, 8443) is not
   open: it is asked on its own, and the question says it is a port of a released name (`https_only`). Nothing is
   refused silently.

`net allow --allow-host NAME` is the other way in and has the order right already: firewall first, `/etc/hosts` after.

`net allow --dns` (the Allow… dialog's DNS entry, profile `dns`; probably what "Auflösen freigeben" was) is something else: the stub forwards
every unpinned name to 1.1.1.1 / 8.8.8.8 (marked packets, `DNS_STUB_MARK`) and logs it. It opens no address: the
connection to a resolved address is asked about as any other (a connection question, 60 s wait).

## 2. An answer given on another machine

The app's Approvals page, the Blocked list and the web interface keep every question with its host
(`(run, question id, host)`) and send the answer as `sandbox-ai approvals allow ID --scope S` over SSH to that host
(`SandboxAI.host_run`, `hosts run HOST --`). So the run directory, `run.json`, the session's `hosts` file, the control
socket, `approved.json` and the resolver that looks the name up are those of the host the sandbox runs on.

- Run ids are per host (`claude-1` may exist twice); the question id is `time-token-serial` (the token is random per
  run), and `approvals allow` searches the runs of its own host only. Two hosts never meet in one command.
- "Always" is remembered in the `approved.json` of the host that runs the sandbox (its workspace path), which is the one
  its later starts read.
- A question that timed out is still listed (`approvals list --state all`) and answerable; the answer is applied
  as in 1.5 and the name resolves from then on (test `a_late_once_stays_for_every_later_lookup`).
- Times: a question's `time` and `.state` are UTC strings written by the supervisor's clock and only shown; whether a
  question has timed out is decided by the supervisor itself (monotonic clock) and the `.state` file. `answered_at`
  uses file times on the host. No expiry compares two machines' clocks.
- The CLI refuses an allow for an orphaned run (fail closed) and says why.

## 3. Findings

| # | Severity | Where | What | Fixed |
|---|---|---|---|---|
| 1 | high | `runtime.dns_logger` (pinned name) | A lookup of a name that is pinned, for any type but A and AAAA (HTTPS 65, SVCB 64, TXT, MX ... what Chromium and c-ares ask), got NXDOMAIN: "the name does not exist". Such resolvers give the whole lookup up on it. Now NOERROR without answers (`dns_pinned_reply`). | yes |
| 2 | high | `approvals.answer` | The name was pinned in `/etc/hosts` (the agent's next lookup works) **before** the supervisor had opened its addresses (it reads the answer every 0.2 s, every second for a question that timed out): the retry connected into a closed firewall. Now pinned after `.done` (`PIN_WAIT`, 3 s at most); where the supervisor did not apply the answer ("could not be applied"), nothing is pinned and the output says so. Names below a wildcard pin at once (the supervisor hands their addresses to the held lookup itself, in order). | yes |
| 3 | high | `runtime.dns_logger` (`forwarded`) | With `net allow --dns`, nameservers that did not answer (a host whose network lets no DNS to 1.1.1.1/8.8.8.8 leave, which is common on servers and in companies) came back as NXDOMAIN: "Name or service not known" - the agent reports that resolving does not work, the human sees a log line `no nameserver answered` they never read. Now SERVFAIL ("Temporary failure in name resolution"). | yes |
| 4 | medium | `runtime.dns_logger` (`held`) | A lookup below a released wildcard that nobody answered in time (`NOT_ANSWERED`) was NXDOMAIN, as a refusal is. Now SERVFAIL. | yes |
| 5 | medium | `sandbox/intro.py`, skill | The agent was told "refused" only after it loaded the skill; the intro (read at the start) said nothing of lookups, the skill did not say that the failure looks like a missing name, that a late allow works, and that only port 443 opens. Both now say it. | yes |
| 6 | low (open) | `runtime.dns_logger` | The stub listens on UDP only. An upstream answer that does not fit 512 bytes comes back with TC set, and the client's retry over TCP to 127.0.0.1:53 finds nobody (only with `net allow --dns`, names with very many records). Not fixed: needs a TCP listener. | no |

## 4. Checked and fine

- After an answer (once, run, always) the next lookup works at once (A, AAAA, the other types now too), also the 2nd and
  3rd: "once" is not consumed by the first lookup that works - for a name it is "run" already on the host, and
  the supervisor's own `.answer` carries "run".
- Retrying before the answer files no second question; after the timeout the same question is reopened (same id); a
  late answer opens the firewall and the next lookup works; a denied name is not asked again until `ask-again`
  (new question), and a name that does not exist (NXDOMAIN on the host) closes its question with its reason and says so.
- Negative caching: the stub's NXDOMAIN has no SOA, so resolvers have no TTL to cache; libc has no cache (no nscd in
  the image); `/etc/hosts` is read at every `getaddrinfo`. Positive answers carry TTL 30. Runtimes with a resolver or
  cache of their own (a long-lived Bun or a Java VM with `networkaddress.cache.negative.ttl` = 10 s) were not
  measured here; the longest to expect is their own default.
- Allowing the name opens 443 only (supervisor `_apply`, nft `https`); port 80, 22 or any other asks a connection
  question with the "port of a released name" note (`https_only`), never a silent refusal (broker tests).
- CNAME chains: the host's `getaddrinfo` gives the final addresses of the asked name, which are pinned under the asked
  name; the agent never asks for the chain's other names. Addresses that rotate (CDNs) pass by the name when the
  certificate proves it (address-by-name). IPv6 addresses are pinned and opened as the IPv4 ones.
- A name with only non-public addresses (the LAN, loopback, NAT64) is refused with the reason; the question stays open.
- `net allow --allow-host` (and the Blocked list's Allow for a "lookup of NAME" row, which calls it with
  `--public-only`): firewall first, then `/etc/hosts`.
- `ask_timeout` is the run's own (config.json), read by the supervisor; the human's late answer is independent of it.
- The control socket and every file of an answer are on the host that runs the sandbox; no code path updates the
  firewall of the machine the human clicked on.

## 5. What the agent sees

| Case | Lookup result | What the agent can learn |
|---|---|---|
| name not allowed (asked) | NXDOMAIN at once | the intro and skill: "as if the name did not exist; asked in the background: retry for a minute or two" |
| allowed, address open | works | - |
| allowed, another port | connection waits for its own question, then "not answered yet - the human may still allow it; retry later" (with the question id) | the broker's `why` text |
| `--dns` released, nameservers silent | SERVFAIL ("Temporary failure in name resolution") | this document (a network problem of the host: the human sees `no nameserver answered` in dns.jsonl) |
| denied by the human | NXDOMAIN, no new question | `approvals ask-again ID` |

## 6. The answering side (review 2): the app, the web interface and the CLI, locally and on another host

"Auflösen freigeben" is no string of the app. What the user meant is one of: a lookup question's Allow buttons
(`Einmal erlauben`, `Für diesen Lauf erlauben`, `Immer erlauben`; the question reads "den Namen NAME auflösen (erlaubt
öffnet HTTPS (Port 443) seiner Adressen; ein anderer Port fragt erneut)") or Allow… › DNS (`Echte DNS-Abfragen (jede
protokolliert; Adressen bleiben zu)`). They are different things: the first releases a name (lookup and HTTPS to its
public addresses), the second only lets lookups through - the connection to an address they give is the next
question.

### Which command each button runs (host = the machine that runs the sandbox)

| Where | Button | Command, run on the question's host (`hosts run HOST --`; this machine's own sandbox-ai only for "local") |
|---|---|---|
| Approvals, Questions window, right-click menu, notification | Allow once / for this run / always | `approvals allow ID --scope once\|run\|always` (a lookup: pinned for the run at least; `--no-open` for a page opened here) |
| same | Allow the name once / run / always | `approvals allow ID --scope S --name` |
| same | Release more (domain) | `approvals allow ID --scope S --domain D [--yes]` |
| same | Deny once / for this run / Block always | `approvals deny ID --scope once\|run\|always` |
| same | Allow / Deny all of this kind | `approvals allow\|deny ID --scope run --all-of-kind [--host --keep]` |
| same | Undo, Ask again | `approvals ask-again ID` (or the opposite answer) |
| Inspection › Blocked | Allow for this run / always of a lookup question | `approvals allow QID --scope run\|always` (never `net allow --allow-host`) |
| Blocked, a refusal without a question | Allow for this run / always | `net allow RUN --allow-host\|--allow-tcp\|--allow ... [--public-only] [--keep]` |
| Inspection › Allowed now | Revoke / Keep for later starts / Allow everything | `net revoke RUN ...` / `net show RUN --keep[-all]` / `net allow RUN --allow-net ... --dns` - all on the host: `--keep` writes the project file of the host's run |
| Sessions › Allow… | DNS | `net allow RUN --dns` (real lookups, addresses stay closed) |
| web interface | the same buttons | `POST /api/hosts/HOST/approvals/ID` -> the same commands there |

The question key is `(host, run, id)` everywhere (the table, answers on their way, "answered there", gone questions, a
notification's toast): two hosts' questions with the same id are two rows and each answer goes to its own host. The id
is `time-token-serial` with a token random per run, so a list read before a run restarted holds ids that match nothing
on the host: its answer is "no open question" and the page says "No longer open", quietly, never as an error.

### Confirmed back

An answer the page shows as allowed is one the host's sandbox applied: `approvals allow` waits for the supervisor's
`.done` (`PIN_WAIT`, 3 s) - for a lookup, a name and a connection - and **exits with an error** when the sandbox did not
apply it ("not allowed - the sandbox did not apply it (could not be applied: ...); nothing was opened"). Before, only a
note said so, with exit status 0, and the app, the web interface and a phone all showed "Allowed for this run": the
agent said it did not work, the human had been told it did. A remote host's failure (SSH, an older sandbox-ai, a
refused answer) is the command's non-zero status and text, shown as "Not answered: ..." in the page's note and in a
notice, with the question still answerable. A host that runs a sandbox-ai from before this change still says exit 0 for
a refused allow: update it (Hosts › Update).

### Findings (review 2)

| # | Severity | Where | What | Fixed |
|---|---|---|---|---|
| 7 | high | `approvals.answer` | An allow the sandbox refused (`.done`: deny, "could not be applied": the kill switch, nft) exited 0 with only a note (lookups, names, always) - or said nothing at all (a connection for the run, once the question had not timed out): every client showed "Allowed". Now an error for lookups, names and connections; a connection is confirmed by `.done` too. | yes |
| 8 | medium | `backend.host_answer` | Undo and Ask again on a question of another host failed with "not an answer" (only allow and deny were sent): taking an answer back never worked there. | yes |
| 9 | medium | `backend.host_answer` | `--name`, `--domain`, `--yes`, `--all-of-kind`, `--host`, `--keep` were sent to a host without checking its sandbox-ai knows them (only `--no-open` was): an older host answered "unrecognized arguments" - read as a wrong answer. Now "too old: update the host" and nothing is sent. | yes |
| 10 | low | `AllowedSection` | Rows read of a start on another host: when that start left the list of starts meanwhile, Revoke / Keep / Untaint went to THIS machine's sandbox-ai with "HOST:NAME" as the run name. The target is kept with the rows. | yes |
| 11 | medium | UI / `net allow --dns` | Allow… › DNS said "addresses stay closed" but not what follows: nothing in the dialog, the confirmation or the command's output says the next step (the connection to an address is its own question; or release the name). Now said in the checkbox's tooltip, in the confirmation and as a line of `net allow --dns`. | yes |
| 12 | low | `tests/test_address_by_name_questions.py` | Review 1's "pinned after `.done`" made this test fail (it read the hosts file at once); it waits for the pin now. | yes |

### Checked and fine

- Every answer, Undo, Allow the name, Release more, kind answers and the notification's buttons use `host_answer` /
  `host_run(host, ...)` for a remote key; this machine's `sai.answer` / `sai.call` only when `host == "local"`
  (tests/test_approvals_answering_remote.py with fakes that record every command and its host).
- The scope of a lookup's buttons is `once` / `run` / `always` as clicked; its note says what the name opened (HTTPS,
  port 443; another port asks again) and, after an answer that closed it (the name does not exist), says so instead.
- A question that timed out is listed under "Timed out", answerable (a late answer opens the firewall: review 1), and
  is answered on its host like an open one.
- The long poll (`approvals watch`) is re-read at once after an answer (`poll_remote([host])`); until a read that began
  after the answer no longer lists the question, it is held back as "answered there" (no second answer to it).
- The web interface: `POST /api/hosts/HOST/approvals/ID` runs the command on HOST; a failing command is a 502 with the
  host's text (never `closed`/`output`), the page's rows are keyed by host and id, the version gates refuse options an
  older host lacks (`NEWER`).
- Keep for later starts / Allow always of a remote run write the project file of the HOST (`net show RUN --keep`,
  `approvals allow --scope always` run there); this machine's `.sandbox-ai.json` is never touched for a remote run.
