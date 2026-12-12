# Test actions

What a security test does that the connection proxy's URL guard would stop, as one model - so that the CLI, the app and
the docs say the same, and a new kind of detection needs no renaming. (2026-12-10; the user: a security test must never
be stopped without a way to unblock it, in a running sandbox, without a restart.)

## The model

- `sandbox/test_actions.py` describes each action: id, title, what it detects, the decision (`--decide KIND`) it loosens,
  the values, the default, whether it is **detected** today. The in-sandbox proxy has its own copy of what it needs
  (`runtime.py`: `TEST_ACTION_*`, `GUARD_*`); a test keeps both alike.
- Detected today: `ssrf` (decision `embedded-urls`), `proxy-requests`, `relays`, `oob-callback` and `exfil` (decision
  `exfil`; `allow-oob` is the callback group only) - judged by **where a request goes or what URL it carries** - and the
  six **attack patterns**, judged by what its content *is*: `xss`, `sqli`, `path-traversal`, `command-injection`,
  `destructive-http`, `destructive-sql` (2026-12-10, below). A category without detection would be registered all the
  same, say `detected: false` everywhere and loosen nothing (none is left).

## Deciding

- `--decide test-actions=all` loosens the detected actions for the run (or `test-actions@HOST=all` for a scope host):
  `ssrf` -> `embedded-urls=allow`, `proxy-requests` -> `allow-inner`, `relays` -> `allow`, `oob-callback` ->
  `exfil=allow-oob`. **`exfil` is not part of `all`**: paste sites, tunnels and mining pools are named on purpose.
- `--decide test-actions=ssrf,proxy-requests` loosens a chosen set. `none` ends a wider set for a host.
- Precedence, most specific first: `KIND@HOST`, `test-actions@HOST`, `KIND`, `test-actions`, the kind's default
  (`runtime.guard_scope`). A host beats the run; the kind's own decision beats the set.
- The same live: `sandbox-ai approvals kinds RUN test-actions=all`, and the app's Security test allowances window (the
  top switch, a row per action - the six attack patterns with their values and sub-rule ticks ("but block destructive SQL") -,
  the Pentest preset with the defaults below).
- The administrator's policy `forbid_decide` holds back loosening a kind (or `test-actions`); tightening is never held.

## The attack patterns (built)

What a security test *sends*: payloads, and operations that change or destroy things. The user's example: SQL injection
allowed, but no `DROP` or `DELETE`; web `DELETE` asked about. The six categories are decisions like the others
(`--decide KIND[@HOST]=VALUE`, `approvals kinds`, the app's window, `forbid_decide`), with these differences.

**Off by default.** Without a decision naming one of them (or `test-actions`), the proxy reads nothing of a request for
them: no cost, no false positives. An ordinary agent's `DELETE` to a code host's API is legitimate; a `DROP TABLE` in a
file it commits is no attack. The default is `off`, shown as such by `approvals kinds`; it is not a value one can set -
`allow` means "not looked for" (and, with `+except=`, "looked for only what the exception names").

**Values** (`runtime.ATTACK_BASES`): `allow`, `report` (passes, recorded), `ask`, `block`. **Finer rules are in the
value** (this is the `exceptions` field, carried by the existing `KEY=VALUE` parser, no new key syntax):

- `BASE+except=SUB[:ask][,SUB...]` - the category's base lets things pass, the sub-rule does not. Sub-rules
  (`runtime.ATTACK_EXCEPTIONS`): `sqli`: `destructive-sql`; `command-injection`: `destructive-commands`.
- `BASE+allow=LABEL[,LABEL...]` - after `report`, `ask` or `block`: those labels of the category itself pass
  (`runtime.ATTACK_LABELS`; `destructive-sql=block+allow=update-with-where`, `destructive-http=ask+allow=put,patch`).
- Why in the value and not in a key of its own (`sqli@HOST:except=...`, the user's first sketch): every place that
  reads a decision - the start's parser, `approvals kinds`, the policy's `forbid_decide`, the run file the proxy reads,
  the questions' `--decide` text - already carries `KEY=VALUE` and nothing had to learn a third part of a key; a lift is
  one setting (`sqli@HOST=allow` replaces the whole value, exceptions included); and one setting cannot be half applied.
- **A decision of the sub-rule's own category replaces the exception.** With `sqli=allow+except=destructive-sql`, a
  finding of `destructive-sql` is blocked - unless `destructive-sql` has a decision of its own for that host or run
  (`destructive-sql@HOST=allow` lifts it alone; `destructive-sql=ask` asks instead). Within one request the strictest
  reading of a finding wins (`block` over `ask` over `report`).
- Loosening, for `forbid_decide` and the app: `allow`, `report` and `ask` loosen what a `block` held; so does `+allow=`.
  `test-actions` loosens by naming.

**`test-actions`.** `all` switches `xss`, `sqli`, `path-traversal` and `command-injection` on as `report` (scanning is on
when `test-actions` is given: it records what a test sends) and leaves `destructive-http` and `destructive-sql` alone: like
`exfil` they are named on purpose, and naming one (`test-actions=destructive-sql`) allows it. The kind's own decision still
wins over the set, a host over the run.

**The pentest presets' defaults** (`runtime.PENTEST_VALUES`, `test_actions.PENTEST_PRESET`; the app's Pentest preset
button; `pentest-lab`, `artex-pentest`, `cairn-pentest-board` for the scope's hosts): `sqli=allow+except=destructive-sql`,
`xss=allow`, `path-traversal=allow`, `command-injection=allow+except=destructive-commands`, `destructive-http=ask`,
`destructive-sql=block`. `pentest-burp` sets none: Burp sends its requests (asked first), not the sandbox's proxy.

### What is looked at, and how

`runtime.attack_search` (bounded): the path, the query (names and values), the headers other than the standard ones plus
`User-Agent` and `Referer`, each cookie value, and a text body (`ATTACK_TEXT_TYPES`, as for embedded URLs) as a form (each
value), JSON (each string, keys too, at most 2000), multipart (part names, file names, text parts, at most 64 parts) or
text. Every place is searched in every **form** of it (`attack_forms`, at most 24): as sent, percent-decoded once to five
times (overlong UTF-8 `%c0%af` too), `+` as a space, `\uXXXX` `\xNN` `%uXXXX` `&#NN;` and HTML entities undone, and the base64
and hex runs that decode to text. SQL is read after comments (`/**/`, `/*!50000 */`) and runs of white space (tabs, line
breaks, NUL, no-break space) became single spaces, in any case. `destructive-http` needs only the method, the override
headers (`X-HTTP-Method-Override`, `X-Method-Override`, `X-HTTP-Method`, `_method`) and the path (and an `action=delete` parameter; the override also as a query, form, JSON or multipart field).

Evasions (review 1, 2026-12-10): before the detectors see a form, SQL is also read with the line comments gone and with
what builds a keyword undone (`'DR'+'OP'`, `CHAR(68,82,...)`, `0x44524f50`, `CHR(68)||...`); a shell command with quotes inside words,
`${IFS}`, `$'\x72m'`, `$a$b` (variables the text sets itself) and `{rm,-rf,/}` resolved (`attack_shell`); a path with `/./` and
`//` folded; and a text of full-width letters as NFKC (`attack_unicode`). A gzip or deflate body is unpacked (`body_unpacked`, at most
1 MiB), a body of a type that does not say what it is is read where its first bytes read as text (`body_is_text`: octet-stream,
`image/png`, `+json`), a JSON name written twice is searched with both values (`AttackPairs`), the parameters, JSON strings and
multipart parts past their count are searched as one text instead of unread, and base64 and hex runs are all decoded - decoys in
front push none out - and joined into one form.

Each detector is one small function of one text (`attack_sqli`, `attack_destructive_sql`, `attack_xss`,
`attack_traversal`, `attack_commands`, `attack_http`) with a corpus of positives and negatives in
`tests/test_attack_patterns.py` (the corpora are the specification). The payload must be a *shape*, not a word: `delete from
the list` and `update the set of rules` are English; `DELETE FROM users` is SQL. SQL a person sends on purpose
(`WHERE name = 'x' AND y = 2`) cannot be told from an injection - which is why nothing is looked for by default.

**Limits, stated** (constants `ATTACK_*` in `runtime.py`; the record says `truncated` where one was reached): the first
256 KiB of a body that reads as text, 256 KiB of text in all (a long place is searched in pieces of 64 KiB), 0.5 s a request, 2000 JSON
strings, 64 multipart parts, 256 parameters, 16 findings in the record. What lies past a limit passes unread. A body of 1 MB
is searched in about 0.3 s on a development machine (`tests/test_attack_patterns.py`).

**Not seen:** a payload in an encoding of its own (a cipher), a payload split over several requests (a stored
injection) or put together by the server from several values of one parameter name (HPP: `a=DR&a=OP TABLE`), a body
compressed with `br` or `zstd` (gzip and deflate are unpacked), a host whose TLS is not opened (`--no-inspect`), binary
protocols (a database wire protocol, gRPC), WebSocket frames after the handshake, a shell command built from variables set
in another request or from globs (`/???/p?sswd`), padding past the limits in front of a payload (the limits are no secret and
not tight: a request padded with more than 256 KiB, or one that takes 0.5 s to search, passes what is behind unread - the record
says `truncated`), `destructive-http` for what is no method and no path (a GET that deletes, a GraphQL mutation, an RPC verb),
URLs without a scheme (`/fetch/a.example.org`), UNC paths, and what is in `Referer`, `Origin`, `Cookie` and `Authorization`
for the URL guard, and
what the target does with a request (only the agent's request is judged). The run's own model provider is never
searched (a conversation is full of payloads as words), nor are the model APIs the proxy knows by name, the code hosts' and
registries' APIs (`runtime.EMBED_API_HOSTS`: a pull request's text carries payloads as words too) and a host the run holds a
key or token for (`provider_request`), nor is a tunnel (CONNECT) that is not opened by the proxy.

**False positives, measured** (review 2, 2026-12-10, `tests/test_attack_patterns_benign.py`): 105 requests of a web
application test (logins, searches, REST calls, CMS pages, markdown, multipart, headers) raised 13 blocks or questions
under the presets' defaults before the review, none after; with `test-actions=all` (report) 4 of 105 were recorded
before (two markdown fences), 2 are now (`credit union select options`, as a search and as a form). What stays a finding on purpose, because it has the shape of
the payload: `DROP TABLE legs` as a whole value, `rm -rf` as prose, `PUT` to a CMS page, `` `id` `` in markdown.

### What a refusal says, and the record

A refusal is `403` with `sandbox-ai: security test pattern refused: this request to HOST carries CATEGORY (LABEL, in its
WHERE PARAM, ENCODING: EXCERPT)`, and the way out for every category that decided: `--decide CATEGORY@HOST=allow` at the
start, `sandbox-ai approvals kinds RUN CATEGORY@HOST=allow`, the app's **Security test allowances…** (the Blocked
list's *Allow this…* opens it on that category and host), or the answer to the question (`ask`). Where `forbid_decide`
holds it back, it says that only the administrator can. The excerpt is at most 60 characters around the match, with secrets
masked (`redact_text`). The record (`attack_patterns` in the connection log, shown on the Activity page as an event of its
own): `found` (category, label, where, param, encoding, excerpt, action, decided, lift), `count`, `host`, `decided`,
`action` (`report`, `block`, `ask`), `approval`, `truncated`.

### Review 3 (never a dead end), what it fixed and still leaves

Fixed: the value a proxy-request refusal names is the one that passes it (`allow` where the inner host is one the run may not
reach); a denied question still carries the way out; hosts a decision can name include a single label, an underscore and an
IPv6 address in its short form (`decide_host`); `forbid_decide: test-actions` holds back the set and not each kind's own
decision (`attack_unblock` and `decide_forbidden` say the same); an unreadable policy holds back loosening only
(`approvals.FORBID_ALL`, `policy_unreadable` in `approvals kinds --json`); `test-actions@HOST=none` is kept while the run has
a set. The property "what a decision set holds back is lifted by the decision the refusal names" is a randomized table test
(`tests/test_test_actions_unblock.py`).

Left: the agent sees a reset, not a text, where an exfiltration service is refused at the TLS handshake (the log and the
Blocked list carry the words); (the window's per-host view came with the pentest profiles, below); `--keep` needs a policy that
approves answers *always* even for a stricter value; the app does not say "update that host" for a host older than 0.2.76.

## Not covered

- What the target itself connects to after it got a URL (what an SSRF makes it do) leaves the target, not the sandbox:
  sandbox-ai neither sees nor limits it. Only the agent's own request that carries the URL is judged.

## Pentest profiles (0.2.77, 2026-12-11)

The test actions were decided per category. A **profile** is a named set of them for a whole test (the user's decisions of
2026-12-11, binding):

- **What a profile is:** decisions per category with their sub-rules (`decide`: the URL guard's kinds and the six attack
  patterns, never a push or `test-actions`), a **scope** (names, `*.names`, addresses, CIDR networks, address ranges; empty: every
  host - outside it the strict defaults stay), a **rate limit** per target host (requests a second) and an **engagement window**
  (`from`/`until`: date and time with a timezone; outside it the allowances are off by themselves, recorded and shown).
- **In the proxy, from `runtime.py` alone:** `scope_patterns`/`scope_covers` (decide_host stays DNS name and IPv4 for `pushes`;
  the scope has its own parser, so `decide_host` and tests/test_decide_host*.py are untouched), `profile_window_state`,
  `profile_active`, `ProfileRate`. A profile sits **under** the run's own decisions in `guard_scope` (`KIND@HOST`,
  `test-actions@HOST`, `KIND`, `test-actions`, then the profile's decision for a host in scope inside the window, then the
  default): what the human decides for a kind or host wins, so every rule stays adjustable at runtime after a profile was applied.
  The setting a decision names in a record is `profile:NAME`.
- **Rate limit:** `ProfileRate.reserve` spaces the requests to one host `1/rate` apart; the request waits (`time.sleep` in its
  connection's thread) and the record says `pentest_profile: {rate, delayed_ms}`. Never dropped silently: a queue longer than
  `PROFILE_RATE_WAIT` (30 s) is refused with a `429` whose text says so and names `approvals profile RUN --rate`. The run's own
  model provider (`provider_request`) is never limited. One request is counted where the proxy judges it (`profile_gate`, before
  the URL guard reads the body); a tunnel the proxy does not open is one request.
- **Window:** `pentest_profile: {name, inactive: before|after, from, until}` in the record of every request to the scope while it
  is closed; `approvals profile RUN` and the app say where it stands. Nothing needs a timer: the proxy reads the clock per request.
- **State:** the supervisor's `RunDecisions` holds the run's decisions *and* its profile and writes both into `decide.json`
  (`profile`, read by `read_profile`; the file is the run's whole state, so a write without a profile takes it off). The start's
  profile is `proxy.json` `profile` (`--pentest-profile`). Control op `pentest-profile`: `list`, `apply` (with `scope`, `rate`,
  `window` overrides, `dry`), `adjust` (only those three: the run's decisions stay), `off`. `profile_plan` is the one function that
  says what a change does: the new decisions, the diff, and what is **held back** - the administrator's `forbid_decide` (the kind
  is named) or a policy that approves at most once (`max_approval_scope`); a stricter value is never held. A stricter security mode
  (`forget_allows`) takes the profile's loosening of the URL guard's kinds back as it does a `--decide`'s.
- **Applying replaces:** the run's own decisions for the kinds the profile sets (and a `test-actions` set that covers them) go,
  listed as `dropped` in the diff; everything else stays. At a start the order is the other way: a `--decide` beside
  `--pentest-profile` wins over it.
- **Storage** (`sandbox/pentest_profiles.py`): the five built-in profiles (read-only templates: `recon-passive`,
  `web-app-standard` = today's pentest preset, `web-app-aggressive`, `lab-everything`, `pentest-everything`) and the user's own in
  `~/.config/sandbox-ai/pentest-profiles/SLUG.json` (folder `0700`, files `0600`, all projects). Export and import are one JSON
  file `{"format": "sandbox-ai pentest profile", "version": 1, "name", "description"?, "decide", "scope", "rate", "window"}`, checked
  by `runtime.profile_check` (an unknown key, another version, a repeated key, a kind a profile may not set or a value it does not
  take is refused; at most 256 KiB; never a link): a profile is data, nothing in it runs.
- **Project:** `approvals profile RUN NAME --keep` writes `--pentest-profile NAME --pentest-scope .. --pentest-rate ..
  --pentest-window ..` into the project file (replacing earlier ones; trusted as written). `--pentest-profile` that loosens is a
  weakening option for the trust question (`modes.loosening_profile`). Also a preset's option and defaults' `pentest_profile`.
- **No nanny** (the user: "allow all also destructive ... without many hurdles or nanny stuff"): *everything* is one profile, one
  option, one click: no confirmation, no required scope, not lab-only. The start prints one line; only the administrator's policy
  holds something back, and the answer says exactly that.
- **CLI:** `sandbox-ai approvals profile [RUN] [NAME] [--scope P] [--rate N] [--window F,U] [--off] [--dry-run] [--keep] [--json]`;
  `approvals profiles list|show|save|delete|export|import`; `approvals kinds RUN --json` carries `profile`, `profile_state` and
  `effective` (the profile read as decisions for its scope). `save --from-run` keeps what the run holds for every host it does not
  decide on its own.
- **App:** Security test allowances… has a *Pentest profile* tab (chooser, Apply profile with the diff beside it and nothing to tick,
  scope/rate/window fields with Change, Take the profile off, Save as…, Export…, Import…, Delete, the decisions per host with a
  way to take your own back) and the *Test actions* tab as before. Import sends the file over standard input, so a profile of this
  machine reaches another host.
- **Not done:** the web interface has no profile page yet; a profile's rate is not counted for a tunnel's bytes; `host`-specific
  decisions are not part of a saved profile.
