# Design: your own privacy rules for everything that is published

Status: built 2026-11-26 (branch feature/own-rules); every write, the answers' scopes and the throttle built
2026-11-27 (branch feature/privacy-writes: section D). README: Privacy check before publishing (Your rules for every
start; What the agent publishes through an API; The agent's pre-check).

## Problem

The user keeps private "do not publish" rules on the host in `scrub_guard`'s format (`global.rules.toml`,
`PROJECT.rules.toml`: `[[pattern]]`, `[[allow]]`, `[[exclude]]`). sandbox-ai read them only for `git push` (hooks,
the proxy's push check, the check after the run), only from `--privacy-rules DIR` or `~/.config/sandbox-ai/privacy`,
and refused two of the user's files (project aliases made as symlinks). An issue, a comment, a release note, a file
written through the contents API or a package's README went out unchecked.

## A - the rules as a default

- `sandbox-ai defaults set privacy_rules DIR` (the app's Settings › Privacy, the web's Defaults): the folder of every
  start without `--privacy-rules`; the built-in folder is the fallback after it. `defaults set` reads every rule file
  first; at a start a folder that is gone or a file that does not read stops it (fail closed, as before).
- Shown by `sandbox-ai defaults`, `doctor` ("Privacy rules": folder, origin, number of files, readable or why not) and
  the start's summary line. A folder inside a workspace, rw mount or `--state-dir` is warned about as before; a
  read-only `--mount` of it (or of a folder holding it, or below it) is warned about too: the agent could read it.
- Removing or replacing it in the app or the web is a lowering of the defaults (`defaults-lower`): asked first.
- `scrub_guard`'s files are read unchanged: `[meta]` and `replacement` are ignored (nothing is rewritten),
  `[[exclude]]` is `scrub_guard`'s export only (detection ignores it, as `scrub_guard`'s own scan does), and a project
  file that is a symlink is followed once when it names another `*.rules.toml|json` in the same folder (the user's
  `NAME-public.rules.toml -> NAME.rules.toml`); any other link stays refused. A CRLF line meets a rule's `$`.
  Differences that stay: `scrub_guard` requires `global.rules.toml` (sandbox-ai: optional) and ignores unknown
  top-level sections (sandbox-ai refuses them: a typo like `[[patern]]` must not drop rules silently).
- Coding and development presets (35) keep the check on and say so in one sentence; the modes `high` and `paranoid`
  already refuse `--privacy-check` other than `always` and refuse `--no-proxy`.

## B - what is checked where

| Destination | Checked with | Blocking finding | Warning |
|---|---|---|---|
| Git push over HTTP(S) to a public/custom host | push check (commits, tags, push options) | refused | asked |
| Publishing endpoint (`runtime.PUBLISH_PATHS`, `PUBLISH_HOSTS`): GitHub REST + GraphQL (+ `/api/v3`), GitLab `/api/v4` + GraphQL, Gitea/Forgejo/Codeberg `/api/v1`, Bitbucket `/2.0`: issues, PRs/MRs, comments, reviews, releases, gists/snippets, wikis, discussions, commit statuses, check runs, labels/milestones, files/commits/Git objects through the API, repositories | the publish check | refused (403) | asked |
| Package upload: PyPI `/legacy/`, `registry.npmjs.org`, crates.io `/api/v1/crates/new`, GitLab/GitHub packages | the publish check: metadata + README (multipart text parts, npm JSON, the crate's metadata); the archive is not unpacked | refused | asked |
| Any other write (`POST`/`PUT`/`PATCH`, `DELETE` with a body) to a public or custom host | the publish check | refused | asked (`privacy_writes publish`: recorded, a `DELETE` not read) |
| Loopback, private networks, your own Git servers (`--git-token-*`, `--git-credentials`) | nothing (as a push); `--privacy-check always`: as a public host | | |
| The run's model provider and `--llm` server | never | | |

A destination is decided by `privacy.text_checked`, which is `remote_is_public` of the push check (or `mode` always).
The rule set is the push check's: for each workspace its built-in, derived and own rules (global + its project's), each
set with its own allows; a line is a finding when any set finds it. Without a workspace: built-in, derived and your
global rules (`push.json` `publish_rules`).

How it runs: the proxy (`publish_request`, before the Git login, API keys and the secret guard) reads the body
before anything is sent (1 MiB; 32 MiB for packages and release assets), undoes gzip/deflate and chunking, takes the
texts out (`publish_texts`: JSON with its escapes, GraphQL variables and `\uXXXX` in literals, forms, multipart text
parts, a crate's metadata; base64 strings that decode to text, with the contents API's file path for `path_glob`
allows) and asks the text checker: a second `privacy.py serve` beside the push checker (no capabilities, the only
process with the rules), within 60 s or refused. Reads and the provider cost nothing; a write's host is asked once.

- Refusal (the agent's text): `sandbox-ai: privacy: this issue to api.github.com was not sent: it holds what must stay
  private:` / `  line 3 of body: [RULE-ID] block: REASON` / `Change the text itself (not its encoding, nor sent
  another way: every try is logged) and send it again; sandbox-ai-privacy-check FILE checks a text first.` As JSON
  `{"message", "errors": [{"message"}]}`: `gh`, REST and GraphQL clients print it.
- Question (the human's only): `publish this issue to api.github.com despite privacy warnings (POST URL): line 2 of
  body [RULE-ID] REASON: THE LINE`. The question file lies in the control directory; the agent waits. Refused: `not
  approved (answered): privacy: this issue ... holds what may be private: ...` (rule and line number, no text). An
  answer covers these findings to this host only (`ApprovalBroker.key`).
- Unreadable body (too large, `br`/`zstd`, broken JSON): refused on a publishing endpoint, recorded on another write.
- Records: the connection log's `"privacy"` (`host`, `kind`, `decision`, `findings`: where/id/severity, never the
  text), Activity ("REFUSED by the privacy check: issue to HOST (RULE)"), Safeguards kind `privacy-publish`,
  `sandbox-ai report` (high).
- Never redacted on the wire.

`sandbox-ai privacy-check --text FILE|-` checks a text on the host as the proxy does (exit 0/1/2), showing the lines.

## C - the agent's pre-check

`sandbox-ai-privacy-check [FILE|-]` in the session's bin folder (`/sandbox/session/bin`, on the agent's `PATH`) sends
the text to the proxy over `/run/sandbox-privacy/check.sock` (bound by the proxy as root before it drops its
privileges; the folder is read-only for the agent and hidden from `sandbox-ai untrusted`). The proxy asks its text
checker, as for a public host, and answers `LINE: [RULE-ID] severity: reason` per finding; exit 0 (clean or warnings),
1 (blocking), 2 (not checked).

The oracle's limits: 64 KiB per call (the client refuses more, the proxy cuts what a raw caller sends past it); 30
calls per 60 s for the whole sandbox (beyond: refused, said); 4 at once; each call a connection-log record
(`privacy-precheck`: the run's count, bytes, findings, refusal) - Activity says every call (repeats counted per
minute: "the agent asked the privacy pre-check 211 more time(s) (212 in this run)"), Safeguards (`privacy-probe`) the
first 20, every 50th and every refusal, the report counts them. The answer never holds a pattern or the matched text;
it does tell which rule ids and reasons exist for what the agent tries - that is what the limits and the records are
for. With `--no-proxy` or `--privacy-check off` there is no socket: the command says so (exit 2).

The skill tells the agents: a `sandbox-ai: privacy` refusal means change the text, never re-encode, split or send it
another way (every try is logged), and check first with the command.

## D - every write, the answers' scopes and the throttle (2026-11-27)

The user's decisions of 2026-11-27: warnings ask on every write, not only on publishing endpoints - switchable, with
"allow once" and "allow always"; a text meets the global rules and every workspace's (as built); refused publishes
are throttled and the human is told ("Drosseln und melden"): an agent must not learn a blocking pattern by trying.

**What is checked.** Every write the proxy sees - `POST`, `PUT`, `PATCH`, and a `DELETE` with a body (one without has
nothing to check) - to a host `privacy.text_checked` covers. Exempt, as before and for the same reasons: the run's
model provider and its `--llm` server (the agent's conversation; the secret guard watches it), loopback, private
networks and your own Git servers (`--git-token-*`, `--git-credentials`: "treated as a push to them is";
`--privacy-check always` checks them too), reads, and a push (the push check's). The limits of the publish check hold:
a body over 1 MiB (32 MiB for a package or release asset) or one that does not read is refused on a publishing
endpoint and recorded on any other write; a binary body (no text: an image, an archive, an AppImage; at any size since
0.2.61, on a release asset's upload (.../assets) also labelled as a form since 0.2.70; a Content-Type or Content-Encoding
named twice never passes as binary) passes with a line in the
connection log (`"privacy": {"unchecked": "its body is not text (N bytes)", "binary": true}`), not a safeguard (a
picture upload is no oracle and would only be noise). Measured (tests/test_privacy_writes.py, this machine): a write
of a few hundred bytes takes 6.0 ms unchecked and 6.5 ms checked through the real proxy and text checker (+0.5 ms;
about +2 ms while other test runs loaded the machine; the text checker scans each line with each rule set, bounded by
PUBLISH_LIMIT and PUBLISH_TEXTS); a 64 KiB issue under 0.5 s, 1 MiB a few seconds (test_publish_check.py).

**The setting.** `privacy_writes = every | publish` (default every): `--privacy-writes`, `sandbox-ai defaults set
privacy_writes`, the project file's options, the app's Settings › Privacy ("Privacy warnings asked on"), the web's
Defaults; `doctor` (Privacy rules: "writes: every") and the start's summary ("privacy check public (writes: every)").
`publish` is 0.2.21's scope: warnings asked on publishing endpoints only, other writes' warnings recorded, a `DELETE`
not read. A blocking finding refuses in both; where a warning asks, a blocking finding refuses. The modes high and
paranoid add `--privacy-writes=every` and refuse `--privacy-writes=publish` (never weaker than the setting); setting
`publish` as a default is a lowering (asked first in the app and the web, `defaults-lower`). A mode change during a run
names it as a part that needs a restart.

**The answers.** The question offers the approvals' scopes as they are. "Once": this request. "For the run": the
broker's key of a privacy question is now its rule ids and the host (`ApprovalBroker.key`; it was the findings'
lines too): a later write with warnings of the same rules to the same host is not asked again in this run - another
rule beside them, or another host, is. "Always" binds to **this rule's id and this destination host**, per project:
`privacy:RULE@HOST` (`runtime.PRIVACY_ENTRY`; one entry per rule of the question) in approved.json
`"privacy_warnings"` - never the whole rule set, never every host. At a start the launcher hands the project's entries
to the supervisor's broker (`config.json "ask_privacy_allowed"`, only where answers may be kept: not in high, paranoid
or under a policy below always), which passes a write whose warnings are all remembered without a question (recorded:
`approval.reason` "allowed always for this project"). Listed and taken back where the other kept answers are:
`sandbox-ai approvals remembered`, `approvals forget PROJECT privacy:RULE@HOST`, the app's and the web's Remembered
(Forget). A rule id that is no plain name (spaces, `@`) is allowed at most for the run (the question says so).
The question's own text says what an answer covers (`approvals.privacy_text`, shown by the command line, the app and
the web alike): "... - allowed for the run, later texts with warnings of RULES to HOST pass unasked until the run
ends; always: also at later starts of the project".
`--ask off`: warnings recorded, as a push's; `--ask allow`: answered "allow" for the run, as every question.

**The throttle** (`runtime.PrivacyThrottle`, the proxy's, per run): 3 writes or pushes refused for blocking findings
within 5 minutes (`PRIVACY_THROTTLE = (3, 300)`; one count for both) pause every write and push the check covers for
15 minutes (`PRIVACY_PAUSE = 900`). During the pause each such write or push is refused unread - "this issue to HOST
was not sent and not checked: the run's writes are paused until TIME (3 writes or pushes were refused ... within 5
minutes). Do not try variants of the text; ..." - a text that names no rule, so the pause is no better oracle than the
refusals before it; the third refusal itself says that writes are now paused.

*Pushes* (the lead's addition, 2026-11-27: a `git push` is the main publish). A push the proxy's push check refuses
for a blocking finding (privacy.py's verdict `"blocking": true`) counts. **Decision: any blocking finding counts -
built-in (tokens, keys), derived (home paths, private addresses, the run's tokens) and the human's own rules alike.**
Why: one count for "the privacy check refused it" is simpler to say and to reason about; the derived rules name what
sandbox-ai knows of this host, so they are worth hiding too; and a sound agent fixes its commits after one refusal - a
third refusal within 5 minutes is probing or a loop either way. Not counted: a push refused because its commits are in
no workspace or cannot be checked completely (nothing about a rule is said), a push with canary tokens (its own alarm),
a push whose warnings the human said no to, and a push the pre-push hook stopped inside the sandbox (the hook has the
built-in and derived rules only, never the human's own: no oracle for them, and the hook is the agent's to bypass - the
proxy sees and counts the push then). During a pause a push to a host the check covers (`TextChecker.checked`, as a
write; without an answer: held) is refused before the push checker is asked, through the push check's own refusal
path (`push_rejection`: every ref "refused by the sandbox-ai privacy check", the text as git's `remote: sandbox-ai:`
lines):

```text
remote: sandbox-ai: privacy: this push to github.com was not sent and not checked: the run's writes are paused until
TIME (3 writes or pushes were refused by the privacy check within 5 minutes). Do not try variants of the text; change
what the refusals named, wait, or ask the user to lift the pause (sandbox-ai net resume-writes).
 ! [remote rejected] main -> main (refused by the sandbox-ai privacy check)
```

The throttle is the same with `privacy_writes publish` and in every security mode (it guards blocking findings, which
every setting refuses); with `--privacy-check off` there is no checker and nothing to count.

The agent's pre-check is refused while the writes are paused (cheap, and it would be the next oracle); its own
findings do not count (it is the way to fix a text), nor does a human's "no" or an unanswered question. The human is
told once per pause: one connection-log record (`"event": "privacy-pause"`, until, count), which the launcher's
safeguards make a `privacy-pause` record of level error (the desktop notification, the app's and the web's popups),
naming the last refused one ("the last: push to HOST" or "issue to HOST"); the refusals during the pause are no
safeguards of their own (a paused push neither: no `push` record). Activity says "PAUSED by the privacy check: ... the
last: push to HOST", "push REFUSED (writes paused)" and "writes checked again"; the report counts the pause.
`sandbox-ai net show RUN` shows it (`privacy_pause`, read from the proxy's PROXY_RUN/privacy-pause.json, never through
a link); `sandbox-ai net resume-writes RUN` lifts it (the supervisor writes PROXY_RUN/privacy-resume.json, which the
proxy reads at the next write; refused for an orphaned run, as any widening), also "Resume writes…" beside Untaint in
the app's Approvals › Allowed now and in the web's network view.

## Decisions (taken by the implementation, the user's to revisit)

- Warnings are asked on every write (privacy_writes every, 2026-11-27); 0.2.21 asked only on a publishing endpoint
  (a question per search request or MCP call would flood the human: the "run" and "always" answers are what keeps it
  in bounds now). `--ask off` records them, as a push's warnings.
- Any other write that cannot be read (over 1 MiB, an unknown encoding, binary) passes, recorded; on a publishing
  endpoint it is refused (a binary body there too passes: a release asset).
- Pushes count into the throttle and are paused by it (above): every blocking finding, not only the human's own
  rules'.
- A text is checked against every workspace's rule set (a project's own rules apply to whatever it publishes, in any
  repository), not only the repository the URL names.
- The pre-check's socket is mode 0666 (any user of the sandbox may ask; the rate limit is the sandbox's).

## Open

- An archive in a package upload (sdist, wheel, `.tgz`, `.crate`) is not unpacked: its files are not checked.
- Writes over WebSockets, HTTP/2 (not offered) and hosts passed through unopened (`--no-inspect`, `--allow-tcp`) are
  not seen, as for the secret guard.
- A `GET` that carries text in its query is not checked (a `DELETE` with a body is, since 2026-11-27).
