# Review of the last 24 hours, part 1: network, approvals, privacy (2026-11-28)

Branch `review/24h-network` from `i18n/all` at ac9203a4 (0.2.44). Scope: own privacy rules on every write and the
throttle (0.2.24), MCP `targets` and the re-pin (0.2.25), released-holds fixes (0.2.28), address by name and its
waits (0.2.29, 0.2.35), answer scopes and `resume --again` (0.2.33), `--allow-domain` with real DNS (0.2.34), pending
names (0.2.36), the Approvals page's click guard (0.2.43), and the unmerged branch `feature/approvals-rightclick`
(read only). Every finding was proven by a test that failed before its fix (or is kept as `xfail(strict)`).

## Findings

| # | Severity | Kind | What | State |
|---|---|---|---|---|
| 1 | high | security | Writes (and pushes) sent at once all passed the pause's check before the text checker answered the first, so every one of them got its rule's id, reason and line: 8 writes sent at once named 8 rules, not 3. The throttle's purpose (no learning a blocking pattern by trying) failed for parallel tries. | fixed f8b7188c |
| 2 | medium | correctness | A name released at the start that did not resolve then ("pending", 0.2.36) never passed by name: `NameRelease.released` said "pending", but the allow file's names never held it, so the proxy never asked. Every address was asked about; with `--dns` (no stub to pin it) for the whole run. Its test asserted `released()` only. Fails closed. | fixed d293270e |
| 3 | low | security | `net revoke --allow-host NAME` where another name keeps NAME's address: the supervisor's prune ran before NAME was unpinned, so what passed by NAME stayed in the allow-list (`by_name`): shown as passed, and kept open by a mode change (`close_unallowed`). New connections were already refused (the proxy no longer asks about NAME). | fixed 65321971 |
| 4 | low | correctness (records) | The host's own answers (a pending name's lookup, a name below a wildcard: `approvals.answer_wildcard`) are written like a click: the supervisor records "answered", launcher.log says "answered allow (run)". So `keep` at a stop and `resume --again` count them as your approvals. | reported, xfail 62f7608a |
| 5 | low | security | "Allow for this run" of a privacy warning: the broker's key took the rules' ids joined and cut at 200 characters. With many warnings (nine 28-character ids), a later write with one rule more had the same key and passed without a question. | fixed c20d466e |
| 6 | medium | security (UI) | A question's right-click menu answered whatever question was selected when its entry was clicked. The menu has its own event loop while the list is read again, and a menu click has no press on the buttons, so the 0.6 s guard did not apply. If the right-clicked question went meanwhile (answered elsewhere, timed out), the next one was selected and answered: in the Approvals page, the Questions window and the Operator's pane. The click guard of the Questions window, the Operator's pane and a toast had no test. | fixed a53d2194 (tests for all four) |
| 7 | low | decision for the user | (a) The pre-check (`sandbox-ai-privacy-check`) is an oracle of 30 calls a minute that never counts toward the throttle (3 refusals in 5 minutes), so the throttle bounds only writes. (b) An agent can start a pause on purpose: three writes with any blocking finding stop every checked write and push of the run for 15 minutes, including pushes the human makes from an attached shell. Each pause is an error notification, and it can start again right after `net resume-writes`. Both as designed (privacy-own-rules.md D), not changed. | reported |

Proofs (each run before its fix, from the worktree):

```text
1  tests/test_privacy_writes.py::test_writes_sent_at_once_learn_no_more_rules_than_the_throttle_lets_through
   AssertionError: assert 8 == 3   (8 answers named [codename-orca])
   tests/test_privacy_writes.py::test_a_push_checked_while_the_pause_began_names_no_rule   FAILED (rule in git's text)
2  tests/test_address_by_name.py::test_a_pending_name_passes_by_name_where_the_hosts_resolver_gives_it_the_address
   ConnectionResetError: [Errno 104] Connection reset by peer   (refused, never asked about by name)
3  tests/test_address_by_name.py::test_a_name_revoked_while_another_keeps_its_address_closes_what_passed_by_it
   AssertionError: what passed by the revoked name is closed with it  {('93.184.216.34', 443): {'cdn.example.com'}}
4  tests/test_start_lookup.py::test_a_pending_names_lookup_answered_by_the_host_is_recorded_as_automatic (--runxfail)
   AssertionError: recorded as the human's answer  assert 'answered' != 'answered'
5  tests/test_privacy_writes.py::test_for_the_run_of_many_warnings_does_not_cover_a_rule_more
   AssertionError: a warning of another rule would pass under the first answer (equal keys)
6  projects/sandbox-ai-app/tests/test_review24_click_guard.py::test_a_right_click_menus_answer_goes_to_the_question_
   it_was_opened_for[page|window], ::test_the_operators_approvals_pane_holds_back_a_fresh_click_and_a_stale_menu
   AssertionError: the menu opened for one question answered another  [('allow', 'once', 'q2')]
```

The fixes:

1. `PrivacyThrottle.counted`: a write or push refused while a pause is on gets the pause's text (no rule). The
   connection log keeps the ids (decision `paused`).
2. `names_for` lists pending names with no pin to be near.
3. `NameRelease.watch` prunes when /etc/hosts or the wildcards change.
5. The question carries every id (`privacy.ids`), and the key is built from them.
6. `widgets.context_menu` takes the menu's subject (`view.menu_subject`, set by `pages.guard_menu` from the owner's
   `answers_key`). An entry chosen after the subject changed answers nothing and shows the click guard's text (no new
   text to translate). After the merge, the right-click branch's "Release more" entries (tuples and MenuGroups in the
   same menus) are guarded the same way.

## Checked and found sound

- The agent cannot write the pins. /etc/hosts is a read-only bind of the session's `hosts` on Podman and
  Bubblewrap, and `net` changes it in place.
- The agent cannot forge the resolver proof (`ID.resolved`). The approvals directory is under CONTROL_DIR, which
  Firejail blacklists.
- The agent cannot lift its own pause. `privacy-resume.json` lies in PROXY_RUN, the proxy user's alone.
- Domain fronting through an address opened by name is closed. Every request's Host is checked, and absolute-form
  targets, CONNECT and a second Host header are refused (`exchange`). A failed certificate closes the connection and
  closes the address for the name again.
- Never by name: a private, loopback, metadata or CGNAT address; a port other than 443; a canary name. The kill switch
  is checked in the proxy, in `decide`, in `by_name_allowed` and in the right-click branch's `covered`.
- The proxy contacts no address of the agent's choice. It needs the resolver's answer or the name's neighbourhood
  (/24, /48), and after 8 failed certificates only the resolver's addresses.
- The host's lookups go through the run's VPN, and fail closed when its resolver cannot be asked (`resolver_for_run`).
- A stricter mode (reset) clears `by_name`, and a revoke prunes it. Open connections live on after a plain revoke, as
  the README says. A mode change and the kill switch end them.
- MCP re-pin (`mcp_egress.Watch.repin`) checks the same things as the pins at the start. It uses only the server's
  own names and the names you released, as this host's resolver gives them. A `hosts` server gets public addresses
  only, and no server ever gets a metadata address. It allows 64 addresses per connection and caches each lookup
  for 5 s.
- `written_anew` (inode, size, a re-read of a young file) is used by the proxy's allow file and the pins.
- The right-click branch (core, read only):
  - `ApprovalBroker.covered` decides through `NameRelease.decide` (proof required, scope once for a name) after the
    cut.
  - `release_from_question` refuses `once` and keeps to the policy, the mode's cap, canaries and a shared suffix's
    confirmation.
  - `domain_levels` stops at public suffixes.
  - Its tests ran from its worktree (no file written there): app tests `test_approvals_release`, `_name`, `_buttons`
    and `test_list_menus` (45 passed); core tests `test_release_from_question` and
    `test_address_by_name_questions` (62 passed).

## Not done, or unsure

- Not run: the web interface's texts and four languages for these features; the Board's ways out of 0.2.34 in the
  app; `resume --again` end to end; `mcp allow` under high/paranoid; the catalog's `targets.from` with hostile
  entries; the stray-Enter fix; a 0.2.22 run record against these commands (code read only).
- Not run together: the right-click branch with fix 6. Its menus should pass, but its app tests were not run on a
  merge.
- Finding 4's fix touches the answer protocol (a mark beside `--ask allow`'s AUTO_BY, read by `runtime`,
  `devices` and `net.approval_scopes`). It is left to the lead.

## What only a live check proves

- By name with a real CDN (`address-by-name-live`) and the release matrix (`releases-live`).
- The menu race in a real desktop session: Qt's timers firing during `QMenu.exec`. The tests trigger the menu's
  action after the list changed, without a real menu loop.
- The throttle under real parallel `gh`/`git` clients: proven in-process with the real proxy and text checker.
