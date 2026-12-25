# Design: an address is released because its name is

Status: built on branch feature/address-by-name (from i18n/all, 0.2.25). The user's request (2026-11-27): "IP wird
freigegeben, weil der Name freigegeben wurde. Ansonsten haben wir ständig massig Bestätigungen bei z.B. CDNs" - and a
minute later "sowas wie Name immer freigegeben": one answer releases the NAME, and no address of it asks again, in
this run and at later starts.

## 1. Inventory: where a connection to a released name ends at an address nobody released (before this change)

A name is *released* when the human (or the start) gave it: `--allow-host NAME` and `--allow-domain`, a host set, the
agent's provider, `--llm`'s server, a name allowed during the run (`net allow`, an answered lookup), a name below a
host wildcard once it is looked up, names approved always (`approved.json`, `--allow-host` at the next start).

| Way | What happened | Asked? What the question showed |
|---|---|---|
| Pinned at the start | the launcher resolves each name once (`resolve_hosts`: getaddrinfo on the host, port 443; Podman: `resolve_pod_hosts` in a container of the engine's network) and writes the answers into the sandbox's `/etc/hosts` and the firewall (HTTPS to those addresses) | no, while a program reads `/etc/hosts` (glibc, Go, Java, Node's `dns.lookup`, Chromium): it gets the pins |
| A CDN's rotation during the run | the pins never move; the CDN keeps serving the pinned addresses mostly, but not always | no question; a connection may fail when an old address stops serving |
| The sandbox's DNS stub (`--log-dir`, the default) | answers every name with NXDOMAIN except names below a wildcard (held, asked on the host); a pinned name too | a program that skips `/etc/hosts` (c-ares, `dig`, Node's `dns.resolve*`) fails, no question |
| `--dns`, `--nameserver IP` (also the profile `dns`) | `resolv.conf` names the real nameservers: a program that asks DNS itself gets the CDN's current answers, which are not pinned | **yes, one question per address**: `connect to 151.101.1.6:443 (tls), named cdn.example.com by the agent (not verified); Allow always: cdn.example.com if its certificate proves it on this connection, else 151.101.1.6:443 (address only)` |
| A tool's own resolver, DoH (to an allowed DoH host), a pinned address list in a tool | the same: addresses the pins do not hold | **yes, per address**, as above |
| Names released during the run (`net allow --allow-host`, a lookup allowed) | pinned with the host's answer at that moment | as a start's pins |
| A wildcard (`--allow-host '*.example.com'`) | a name below it is pinned with the host's answer when the sandbox's stub is asked; a program with its own resolver never asks the stub | **yes, per address** (and the name is not pinned at all) |
| `--allow-domain` | the domain pinned at the start, the names below as a wildcard | as the two above |
| `--allow-domain` (a wildcard) with `--dns`/`--nameserver` | refused at the start before this change ("lookups would go past the sandbox's DNS stub"): the stub never sees a lookup, so nothing opens a name below it | since this change (2026-11-27, `agent_sandbox.wildcard_with_dns`): allowed with `address_by_name verified` - each name below it opens as its connection proves it (section 2: the certificate, unopened the host's resolver; port 443 only), said once at the start; refused with `address_by_name ask`, with the ways out as fixes of the start (drop real DNS, `--address-by-name verified`, the hosts by name) and where each came from; `net allow` keeps to the same rule |
| Addresses a program keeps after the pins moved | a later start (resume) pins anew; a cache in the kept HOME (a browser profile, a tool's own DNS cache) holds the old addresses | **yes, per address** |
| IPv4 / IPv6 | the host's getaddrinfo answer decides which families are pinned; a program that resolves itself gets AAAA records the host did not pin (or the other way round) | **yes, per address**; with no IPv6 route it fails |
| A redirect to another name of the same CDN (`github.com` -> `objects.githubusercontent.com`) | a name in no release: a lookup question (stub), or with `--dns` a connection question per address | **yes**: the name is not released - point 4 below |
| HTTP/3 (`alt-svc: h3`), QUIC | UDP/443: no firewall rule opens UDP to a released name; dropped and logged (`egress-denied.jsonl`); clients fall back to TCP | no |
| The proxy itself | never resolves a name: it connects to the address the agent dialled (`SO_ORIGINAL_DST`) | - |
| `--no-proxy` | the firewall alone decides, by address | asked by address (no name is seen) |
| `--egress-all-allow` | every address is allowed | no |

So the questions came from programs that resolve on their own (DoH, `--dns`, c-ares), from wildcards, from kept
caches and from rotations - each address a question of its own, although the human had released the name. An
"Allow always" kept the name for later starts only when proven, and opened only the address in this run (until
0.2.85: section 4b).

## 2. The rule

A connection to an address that is not released passes without a question when the name it is for is released for
that port (443: the port `--allow-host` opens) **and** the name is proven for this connection - never on the agent's
word alone: the TLS server name and the Host header are the agent's, and an agent naming a released name to reach
any address must gain nothing.

Where: the connection proxy (`runtime.ProxyServer.handle`) peeks at the connection's first bytes, takes the claimed
name (SNI, or the Host of plain HTTP) and asks the supervisor (`runtime.NameRelease.decide`, over the proxy's channel:
kind `by-name`). The supervisor decides from what the agent cannot change: the sandbox's `/etc/hosts` (the pins, read
again when it changes: names released during the run count, a revoked one no more), the run's wildcards, the run's
security mode, the kill switch, the administrator's `allow_within`, the run's canaries.

**Which names are asked about (the fix of 0.2.29's regression).** The proxy asks the supervisor only about a
claimed name the run releases. The supervisor writes them into the proxy's allow file with the allow-list
(`allow.json` `"names"`: `{"pinned": {NAME: [its public pinned addresses]}, "wildcards": [SUFFIX, ...]}`;
`NameRelease.names_for`): a pinned name while one of its pinned addresses is still allowed on 443, the wildcard
suffixes while the mode never narrowed the run, nothing with `address_by_name` ask. It is written with every change of
the allow-list (a release, a revoke, `sandbox-ai mode`) and again when `/etc/hosts` or the run's wildcards change
(`NameRelease.watch`, every 0.5 s: `net allow` pins a name after it opened its addresses); the proxy re-reads the file
by inode, size and time (0.2.28's `written_anew`). A claimed name outside it, or a port other than 443, is handled
exactly as before the rule: no request to the supervisor, no wait - asked about its address, or refused at once
(measured: 2 ms, 4 ms at most; 200 connections with made-up names: 0 requests).

**How long the proxy waits for the verdict.** `BY_NAME_WAIT_KNOWN` = 1 s when the address lies next to one the name
is pinned to (the certificate proof: no lookup, only the firewall to open; answered in about 1 ms), else
`BY_NAME_WAIT` = `BY_NAME_RESOLVE_WAIT` (3 s: the launcher's watch looks every second) + 0.5 s. A supervisor that does
not answer in time is no refusal of its own: the connection goes on as without the rule - its question about the
address (the human decides), or with `--ask off` a refusal at once (`by_name_refused`: "the supervisor did not
answer within 1 s"). Meanwhile the agent's connection is accepted and its first bytes unanswered, as while a question
waits. For comparison: `PEEK_TIMEOUT` (1 s) is how long the proxy waits for a silent client, `ATTRIBUTION_WAIT`
(0.25 s) and `REFUSAL_WAIT` (0.2 s) bound the process lookup for a record; the question itself waits `--ask-timeout`.

### The proofs, strongest first

| Connection | Before anything is sent there | On the connection |
|---|---|---|
| TLS the proxy opens (the default) | the address is one the host's resolver gives the name now, or lies next to one (the same /24 or /48 as an address the name is pinned to or resolves to), while fewer than 8 certificates failed in the run | the server's certificate must verify for the name against the host's CA store (`ProxyServer.intercept`: `wrap_socket(server_hostname=NAME)`, `CERT_REQUIRED` and `check_hostname`; a failure closes the connection - fail closed - and closes the address for the name again); every request on it must name that same name as its Host (`by_name_host`, the same comparison as the credentials' Host check: `host_agrees`) |
| TLS left unopened (`--no-inspect HOST`, a program with pinned certificates) | the host's resolver must give the name this address now | as for any unopened connection to a `--no-inspect` host: its certificate must verify for the name (`serves_name`); what is inside is not seen |
| Plain HTTP | the host's resolver must give the name this address now | every request must name the name as its Host. Only on port 443 (no name is released for port 80: asked as before) |
| Anything else (SSH, raw TCP) | - | never by name: nothing names it |

**The host's resolver** is the launcher's (`approvals.answer_lookup`, through the run's VPN where it has one:
`name_lookup`), never the sandbox's answer. The supervisor writes `ID.lookup` into the run's approvals directory, the
launcher's watch answers `ID.resolved` within a second (the supervisor waits 3 s at most) (`runtime.HostLookups`, kept 60 s, 256 names); it is no
question, nobody is told, nothing lists it. A run with `--ask off` has no watch: the resolver proof is unavailable
there (refused as before) and the certificate path keeps to the addresses next to the pins.

**Never by name**: an address that is not public (private, loopback, link-local with the clouds' metadata service,
CGNAT, NAT64, documentation and reserved ranges: `public_address`) - DNS rebinding; unless the human released that
address itself, which then passes as released. Anything the kill switch cuts (checked first, by the proxy and again
by the supervisor). A name with a canary token of the run. A name the agent's own lookup "released" (with `--dns` a
lookup releases nothing). A port other than 443. `--address-by-name ask`. A run without the proxy.

**Modes and policies**: lax to high take both proofs: a name released there is the human's (or the mode's own
network: high releases only the provider), and by name opens nothing wider than that name. `paranoid` takes the
certificate only (a DNS answer is weaker evidence than a certificate). The administrator's `allow_within` holds for
every address opened by name (`RuntimeNetwork.check_within`), `allow_hosts` for every name the human allows from a
question. A stricter mode switched during the run (`sandbox-ai mode` with its reset) takes the addresses opened by
name back with everything else allowed during the run; a mode that narrowed what the start opened leaves its names in
`/etc/hosts`, so a pinned name counts as released only while one of its pinned addresses is still allowed, and a name
below a wildcard only while the mode never narrowed the run (`NameRelease.released`).

### The firewall side

What passes opens that address and port in the firewall's runtime chain (the proxy must reach it), tied to the name
in the proxy's allow-list (`allow.json` `by_name`: `[[address, port, [names]]]`, never under `tcp`):
`allowed_destination` still says no for it, so every later connection there - another process, another name -
proves its own name again (the supervisor's verdict each time; the certificate on each connection). The narrowest
that ends the questions: one rule per address, not per connection, because a CDN connection pool opens many. At most
1024 addresses per run (`BY_NAME_TARGETS`). A certificate that fails takes the name off that address again
(`by-name-failed`). A revoked name (`net revoke --allow-host NAME`) lets no new connection pass; the rule stays until
the run ends and opens nothing by itself (the agent's TCP is redirected to the proxy).

## 3. Recorded and visible

- The connection log: each such connection's record has `by_name`: `{"name", "proof": "certificate"|"resolver",
  "released": "pinned"|"*.SUFFIX", "checked": "near"|"resolver"}` (an answered name: `"answered": SCOPE`); a refusal
  that would have passed by name but did not says why (`by_name_refused`: `{"name", "why"}`); a Host that differs:
  `denied`, rule `(by-name)`.
- `sandbox-ai net show RUN`: *Passed by name (not released by you)* (address, port, names), apart from what was
  allowed during the run; `--json` `by_name`. The app: Approvals › Inspection › Allowed now (kind *passed by name*,
  never revoked there), the web interface: the Network card.
- `sandbox-ai report`: why a destination was allowed: `passed by name: NAME is released for the run; this address
  proven by its certificate`.
- The setting: `address_by_name` = `verified` (the default) | `ask` - `--address-by-name` (`-ab`, also in a
  project file's options), `sandbox-ai defaults set address_by_name ask`, the app's Settings (Approvals tab:
  *Addresses of released names*), the web interface's Defaults, `doctor` (*Address by name*), the start's summary
  (launcher.log: `address by name verified`), `run.json`, the dry run's plan.

## 4. The question still asked: the NAME offered

A name that is not released (a second CDN name, a wildcard's sibling) still asks - per address. Where its name can be
proven for this connection, the question offers the name (`name_offer`: `{"name", "proof", "claimed"}`, computed by
the supervisor: the same refusal checks as `decide`, without the release): *Allow the name* once, until this sandbox stops (a stopped session asks again when it is resumed) or
always, beside the address's answers:

- `sandbox-ai approvals allow ID --name [--scope once|run|always]` (`approvals list --json`: `name_offer`);
- the app: Approvals page (a button with a menu of the three, also in the table's right-click menu), the Questions
  window, a question's notification (the name for the run and always);
- the web interface's Approvals page (three buttons);
- the desktop notification (libnotify buttons: the name for the run, always).

Once: this connection passes and must prove the name; nothing is kept. For the run: the host looks the name up and
pins it as a lookup's answer is (`/etc/hosts`, HTTPS to its addresses), this address is opened for the name, and from
then on every address of it passes by name (section 2). Always: also `approved.json` `hosts` (its later starts get
`--allow-host NAME`, which pins it; `approvals remembered`: "name, allowed as a name from a connection question").
The question says which was proven and which is the agent's word: `connect to 151.101.1.6:443 (tls), named
cdn.example.com by the agent (not verified) ...; Allow the name: cdn.example.com at every address that proves to be
it (its certificate, checked on this connection)`. A name proven by the resolver is looked up when the human answers:
an answer for a name whose host answer lacks the question's address is refused (the question stays open). The
supervisor refuses an answer that names another name than the question offered. The caps of the address's scope hold
(policy, mode: paranoid allows the name once only). A wildcard or a domain is never offered as an answer button: it is
the human's own choice (section 4a).

## 4a. Release more: the name, the domain, anything else - from a question (2026-11-28)

The user (2026-11-28, on 0.2.22): "bei freigaben ist es so, dass oft der gleiche hostname nochmal kommt und man ihn
wieder und wieder und wieder freigibt, weil er z.b. eine andere ip hat. es soll im freigabe bereich rechte maustaste
auf die anfrage geben: alle ips zu namen freigeben, alle ips zu domain / subdomain freigeben, freigabe hinzufuegen".

**What changed.** A question's right-click menu (the app's Approvals page, its Questions window, the Operator's
Approvals pane; an answered question, a Blocked row with its question; the web's row: *Release more* at its end) has
the group *Release more* where *Allow the name* stood:

| Entry | Sends | What it does |
|---|---|---|
| All addresses of NAME > once, for this run, always | `approvals allow ID --name --scope S` | offered name: as section 4 (the button's own entry, one, not two). A name only claimed (no offer: section 2's proofs fail for this connection now - another port, setting ask, paranoid with plain HTTP, a broker without NameRelease): for the run or always only, as `net allow RUN --allow-host NAME --public-only` (always: `approved.json` as an offered name's); once is refused - it would let this connection pass on the claim |
| The domain DOMAIN and every name below it > for this run, always | `approvals allow ID --domain DOMAIN --scope S [--yes]` | `net allow RUN --allow-domain DOMAIN` (the same code: `net.main`, its checks - the policy's ceiling, `forbid_shared_wildcards`, the security mode, a run that asks, real DNS with `address_by_name ask`); always adds `--keep` (the project's trusted `.sandbox-ai.json`: `approved.json` holds plain host names only); below a shared service `--allow-host D --allow-shared-wildcard '*.D'` once its risk is confirmed (`--yes`, the app's and the web's second question) |
| Add a release… | the Sessions page's *Allow…* dialog (the web: its network card) | prefilled with the name (port 443) or ADDRESS:PORT, the domain field empty |

**The levels** (`approvals.domain_levels`): the name's parents from the nearest to its registrable domain -
`a.b.cdn.example.com` gives `b.cdn.example.com`, `cdn.example.com`, `example.com`; a name that is a registrable
domain itself gives itself (`example.com`, `example.co.uk`). Never a public suffix or anything at or above one (the
list's ICANN and PRIVATE sections: `co.uk`, `github.io`), never a top-level domain; a level below a shared service
(`someone.github.io`) is offered with its risk. A bare address, a one-label name, a name at a public suffix: none.

**Why it is the human's explicit choice.** A domain opens names the agent chooses (every label below it), so it is
never an answer the question offers by itself, never automatic: it is a menu entry the human picks, asked first with
what it opens ("every name below example.com, as its connection proves it (HTTPS)"), with the same checks as the
command line. The proof rule of section 2 is unchanged: a name below the domain - and a name released only on the
agent's claim - passes only where its connection proves it (certificate, this host's resolver); nothing passes on a
claim alone.

**The waiting connection** (`runtime.ApprovalBroker.covered`, every 0.5 s while a connection question waits): its
address allowed meanwhile for any connection (`net allow --allow-tcp`, `--allow`, Add a release…) or for its claimed
name (that name pinned to it) -> it goes on (`released meanwhile: its address`). Such an answer is nobody's answer
for its name: on an address the human opened, the name is asked about as a new one there (`name_gate`), and one let
through for its name pinned there is held to it as every connection of an address open only for names is (a Host
naming another site is refused; review round 2 of 0.2.85: a stranger rode on another name's answer, and fronted
another site). An address open only for OTHER names
(a released name's on 443, one a name follows to, one opened by name: `RuntimeNetwork.allows_directly` is false) covers
nothing: the proxy asks about such a connection precisely because its name is none of the run's (until 0.2.85 the
question was closed as allowed within half a second, nobody having answered, and asked again on the next connection:
review 2026-12-20, F1). Its claimed name released (pinned, below a wildcard) and proven now (`NameRelease.decide`, which opens
the address for that name) -> it goes on by name (`released meanwhile: NAME (*.example.com)`); else it waits for
the human. A question that timed out is closed when a release covers it (`released_late`), so it is not listed open
any more; the request's next try passes by the release itself. A domain released from a question that offers its
name, whose connection did not go on within a few seconds, is answered with the name once (as Allow the name once:
the connection must prove it).

**A connection allowed once** (`once_allowed`, the proxy's `tracked["once"]`) is that connection, for the name its
question showed: its address is in no list, yet `name_gate` judges it as an address the human opened - the shown name
is allowed with the answer (`host`), any other name a request on it gives in its Host (keep-alive, plain HTTP or inside
the TLS) is asked about as a new name there, and refused unless allowed (review R4 of 0.2.85, P1: it was served
unasked; *Allow for this run* asked already, its address being open). The proxy asks the server for, and checks its
certificate against, a server name without the dot of its absolute form (`cdn.example.com.`): the name the questions
and the rules judged (R4, P2: "Hostname mismatch" upstream).

**Again.** The supervisor counts a run's connection questions per claimed name and per destination once each question
is filed (`again`: count, addresses, here, address_only, released, allowed; 1024 names; an address literal is no
name): the 2nd and later question for a name, or one whose name is released or was allowed in another question, says
`NAME again, at another address: use Allow the name to end these questions (the 2nd address for this name)`, or `NAME
again at this address: ... (the 2nd question for it at this address)` for the same destination; on a port a name does
not open (`address_only`: not 443, or UDP) `... a name opens HTTPS (port 443) only, so this address has to be allowed
itself` (a released name: `... at an address that did not prove to be it (the name is released)`). The name offer is
said right after the claimed name, before the again note and what Allow always remembers (a list that cuts its cells
still shows it). From the 2nd question for a name that offers it, *Allow the name* for this run is the main answer
(approvals.name_first: the app's emphasis and Enter, the notifications' first button); the address buttons stay.

**What holds now**: `net show` *Released from a question* (`--json` `from_questions`, `added_wildcards`), the app's
Allowed now (`example.com and below, released from a question`; Revoke = `net revoke RUN --allow-domain DOMAIN`). An
"always" is recorded in `approved.json` as `kept_domains: ["domain:D"]` (no wildcard: only what forget takes out
again): `approvals remembered` lists it, `approvals forget PROJECT domain:D` (the app's Remembered › Forget…, the
web's Remembered answers) takes `--allow-domain D` (below a shared service its `--allow-shared-wildcard '*.D'` and
`--allow-host D`) out of the project file and trusts the result - only while the file is what you trusted
(`net.drop_from_project`); the release's own output names that command. The
run directory's `from-questions.json` records it (written by the host). The web's version gate
(`webui.RELEASE_FROM_QUESTION_SINCE`) is set by the lead at the merge.

## 4b. "Allow always" of an address releases the name it proved (0.2.85)

The user's app (2026-12-20, S1): `mobile.events.data.microsoft.com` asked 83 times in one run, at one address after
another, every answer "Allow always" - and beside each a second question, "a new name on an address you opened", about
the very name the first one showed. Three causes, all fixed:

- **The second question.** The answer opened the address (`tcp`), so the proxy's `name_gate` judged the name the
  connection sent as new on an address the human opened, and asked about it - on the same connection, which then held
  the TLS: the certificate was never checked, `await_proof` gave up after 15 s, and the "always" was remembered as the
  address (and the host's answer waited those seconds per click). Now the name the question showed counts as allowed
  at that destination with the answer: the proxy adds it to the connection's names (only when the broker's answer
  names it - `host`, given for the human's answer to the question that showed this very name, never for one
  closed by a release meanwhile or by the run's decision another name's question made), and the broker keeps the name
  question's decision for the run (`ApprovalBroker.name_with`: `name` at `[destination, name]`, "allowed with its
  connection question"). Another server name at the address is still asked about. Also for "Allow for this run".
- **The running run.** A name the approved connection's certificate proves is released for the run too: the host
  (`approvals.answer`, after the `.done` says `remember: {"host", "verified": "certificate"}`) releases it as "Allow
  the name for this run" does (`release_remembered` -> `release_from_question`: `net allow RUN --allow-host NAME
  --public-only`, the policy, the mode and the run's canaries checked again; `from-questions.json` lists it). Its
  other addresses then pass by name where each proves it on its own connection (section 2: pinned, next to a pin, this
  host's resolver; the certificate checked every time, a failure closes); one far from all is still asked about. The
  same for a name question answered always (nothing proved its name before the answer: its note says it is only the
  agent's word). "Allow for this run" of an address releases no name: the question offers
  "Allow the name" for that.
- **A late "always".** Answered after the question timed out, nothing proved the name (the approved connection had
  gone): the address was remembered. Now the request's next try passes on the answer (its name allowed there with
  it), its certificate is reported as for an approved connection, and the name is remembered and released when it
  proves it within `VERIFY_SECONDS`. A try that arrives while the answer is applied waits for it and goes on before
  the proof is awaited: it is the connection that proves the name (until round 2 it was held until the proof timed
  out).

S2 (the same address asked 66 times, "Allow the name for this run" among the answers): the answer opened that
address for the name (`by_name`), but the next connection went through `NameRelease.decide` again, whose
`reachable` refused a CDN address outside the /24 of this host's resolver answer - and before the host's pin landed
the proxy did not ask the supervisor at all (`by_name_asks`: no released name yet). Now an address open for the
claimed name passes by it (`ProxyServer.by_name_pass`, `NameRelease.reachable`/`opened_for`): the address was
reached by the human's own answer, the certificate is still checked on every connection, and a failure closes it for
the name again. A sibling name at the address is asked about.

Tests: `tests/test_allow_always_name.py` (the real proxy with TLS upstreams, broker, NameRelease, control server and
`approvals.answer`).

## 5. Threat model: what an agent can and cannot do with a released name

- **Reach another tenant of a CDN (domain fronting).** Through an address that passed by name, every request must
  name the released name as its Host; HTTP/2 is not negotiated (ALPN http/1.1), absolute targets and CONNECT are
  refused, a second Host header is refused. A server that routes by SNI alone sees the released name. Not covered:
  an unopened (`--no-inspect`) connection, whose content the proxy never sees - as before for that host's pinned
  addresses.
- **Reach any address by naming a released name.** The address must prove the name: a certificate a CA the host
  trusts issued for it (an attacker cannot get one), or the host's resolver. An agent cannot make the proxy contact an
  address of its own choosing either: before anything is sent, the address must be the resolver's or next to the
  name's own (/24, /48). Within that neighbourhood a failed handshake is the only contact (the proxy's own
  ClientHello with the released name), and after 8 failed certificates per run only the resolver's addresses are
  tried: a channel out through the choice of address is a few bits at most, and needs an attacker in the name's own
  /24.
- **Rebinding.** A public name never opens a private, loopback, link-local, CGNAT, NAT64 or metadata address, whatever
  any resolver says; the human's own release of such an address is the only way, as before.
- **A name below a wildcard.** The agent chooses the labels: each must still prove itself (certificate for that very
  name), the 1024 addresses cap holds, a name with a canary token is refused (the stub refuses it as before; the proxy
  stops a canary in the SNI before its handshake).
- **A compromised or lying resolver.** The certificate path: a lying resolver can only widen which addresses are
  *tried*; the certificate still decides. The resolver path (unopened TLS, plain HTTP): the host's resolver is
  trusted as it is at every start for the pins (`resolve_hosts`) - a resolver that lies points the name anywhere
  public, as it would at the next start. `paranoid` does not take it. The sandbox's DNS is never used.
- **A certificate authority that misissues.** As for every TLS connection the proxy opens: the host's CA store
  decides.
- **Exhaustion.** 1024 addresses per run, one lookup per name per minute, 256 names kept; a question per name at
  most as before (questions are capped per run).
- **Supervisor load.** An agent that opens connections with made-up names costs the supervisor nothing: only a name in
  the allow file's `names` is asked about (one request each, in the supervisor's channel thread). Names below a
  wildcard are the agent's to choose: each is asked about, but the host's resolver is asked for at most
  `BY_NAME_LOOKUPS` (256) of them per run, and the proxy waits at most `BY_NAME_WAIT` for any.
- **What it does not change.** Nothing that was refused by rule, mode, policy, kill switch or the privacy check passes
  now; the rulesets, the package guard, the secret guard and the push check hold for these connections as for any;
  an address the human released stays as it was.

## 6. MCP servers

The network `targets` and `allowlist` pin `--allow-host NAME:PORT` (the catalog's hosts, the names released) when
each connection begins, in the server's own `/etc/hosts`, and have no DNS of their own. A CDN's changing addresses
are therefore not refused during a connection's life - the server resolves only from its `/etc/hosts`, which holds
the pins; a refusal there comes from a resolver of its own (DoH through an allowed host), a hard-coded address or a
redirect to an address (`egress-refused.jsonl` says it). The re-pin is small and safe, so it is built
(`mcp_egress.Watch.repin`): a refused TCP connection to an address that one of the server's names for that port has
now, as this host's resolver gives it (through the VPN for a server behind one), is opened for that name's port with
the checks of its pins at the start (an allowlist server: public answers only; targets: your network too, never a
metadata service), logged (`"repinned": NAME`) and said. At most 64 addresses per connection, a name looked up at most
every 5 s; UDP never. The first packet was refused: the client's retry passes.

## 6a. A wildcard with real DNS: when it works

A name below a wildcard is never pinned with real DNS (the stub is not asked), so only the proofs of section 2 open
it. Proven in `tests/test_domain_with_dns.py` through the real proxy and supervisor:

| Case | Opens by name? |
|---|---|
| HTTPS the proxy opens, at an address this host's lookup gives the name or next to one (/24, /48) | yes (certificate) |
| HTTPS at an address far from what this host resolves | no: asked about (the agent's DNS and this host's disagree) |
| `--no-inspect` host below the domain (`NAME` or `*.DOMAIN`) | yes, where this host's lookup gives that very address; not in paranoid |
| Plain HTTP on port 80, any other port | never: asked about, address by address |
| `address_by_name ask` | never: refused at the start |
| `--ask off`, `--no-proxy`, a probe | refused at the start (no lookup of this host, no proxy) |
| Security modes | lax: `--egress-all-allow`, nothing to open; low, medium: as above; high, paranoid refuse `--dns` and `--allow-domain` themselves; a mode switched stricter during the run releases no name below a wildcard |
| A VPN | this host's lookup goes through the run's VPN (`approvals.name_lookup`); `--nameserver` is refused with `--vpn` |
| Tor | `--dns` resolves through tor's DNSPort; this host's lookup goes through the Tor container: exits may answer differently, so more is asked about |

## 7. Tests

`tests/test_address_by_name.py` (the real proxy, real TLS, a fake upstream with a certificate for the name and one
for another, the real supervisor side over the real channel, a resolver stub), `tests/test_address_by_name_questions.py`
(the broker's offer, `approvals.answer --name` once, run, always, pinning, the CLI, the launcher's lookups),
`tests/test_address_by_name_setting.py` (option, defaults, project file, modes, doctor, summary, completion, net show,
report), `tests/test_release_from_question.py` (section 4a: the levels, the domain and a claimed name through the real
net allow and supervisor, the waiting connection, again), `tests/test_mcp_targets.py` (re-pin), the app's
`tests/test_approvals_name.py` and `tests/test_approvals_release.py`, the web's `tests/test_web_release_from_question.py`
and its matrix
(`tests/test_web_address_by_name.py`), `tests/test_allow_always_name.py` (section 4b). What only the live check proves (`scripts/live_check.sh`, check
`address-by-name-live`, optional): a real CDN name, one release, a second address of it reached without a question.

## 8. Open points and decisions for the user

- Decided here: the certificate path tries an address only next to the name's own or the resolver's (instead of
  any address the agent names); otherwise the agent could have the proxy dial addresses of its choosing before the
  certificate decides. A CDN whose addresses for the agent's resolver are far from the host's answers is asked then
  (with *Allow the name* offered, which pins the host's answers).
- Decided here: `paranoid` takes no resolver proof; high and the laxer modes take both.
- Decided here: by name holds only on port 443 (`--allow-host`'s port); plain HTTP on 80 stays asked.
- The release number the web interface's version gate names (`webui.ADDRESS_BY_NAME_SINCE`, now `(0, 2, 25, 1)`: "the
  first release after 0.2.25") is set by the lead at the merge.
