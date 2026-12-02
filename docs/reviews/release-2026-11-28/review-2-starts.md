# Review 2 before the release: starts, run-time components, the end of a run (2026-11-28)

One of three reviews of the features of the last 24 hours (0.2.23 to 0.2.44) before a release. This one: what a
start records about itself, what a running sandbox gets while it runs (browser, service, mcp change, secrets give
--env, session parts and the Board's three states), the per-name lookup and the restart pre-check, why a sandbox
ended, and a running sandbox's configuration being what it started with.

Branch `review/24h-starts` from `i18n/all` at ac9203a4 (0.2.44), not merged, not pushed. Every fix has a test that
failed before it (each run against the file as it was, then against the fix); the one open finding is an
xfail(strict) test.

Severity: **M** medium, **L** low.

## Findings

| # | Sev | Kind | What | State |
|---|-----|------|------|-------|
| 1 | M | correctness | `service add` and `browser start`: a supervisor that failed while the container came up (its "ready" answer: no answer, an error) ended the command with a refusal and left the container running - not in run.json, not in the hosts file, not in `session parts`, not removable with `service remove` / `browser stop` | fixed 81a56c3c |
| 2 | M | correctness | `service add START localhost:...` (or the pod's own name): `service remove` takes the name off the loopback lines of the sandbox's /etc/hosts, and with it `localhost` - after it the file read `127.0.0.1 agent-session-web` | fixed 9cd0ee3c (refused at add) |
| 3 | M | security/correctness | `secrets give --env`: two at once (two answers of the app, two terminals) - the one that finished first was overwritten: its variable gone from new shells, its value gone from secret-env.json, which the activity log redacts by | fixed 59c30757 (a lock per run) |
| 4 | M | correctness | `mcp change`: the new instance is started before the supervisor's switch; a switch it refused (policy, mode, no answer, detached meanwhile) left that instance running for nobody. The existing test "every refusal ... changes nothing" checked run.json only | fixed c11fa0e0 |
| 5 | M | text | `sandbox-ai why`: the provider's help replaced the cause's help whenever the last answers of the model API were no success - a run the kernel's OOM killer ended was told "log in again" (and the agent can make those answers itself) | fixed 0592412a |
| 6 | L | correctness | `session parts`: a start's `--helper AGENT` was listed a second time as `--mcp helper-AGENT-HASH` "added" - the Board offered "Remove now" for the start's own helper | fixed e2d4b156 |
| 7 | L | correctness | `session parts`: the folder a start was started in is on no command line; for every plain start (start_options without --workspace) the main workspace was listed as "added" while it runs | fixed e2d4b156 |
| 8 | L | text | `why`: exit status 126 and 127 were said to be "Podman's own failure, not the agent's"; the supervisor passes the agent's status on, and they are a shell's "cannot run" / "not found" too | fixed 3d44e7d5 |
| W1 | L | security/correctness | `why` (and `list`'s ended_by): tmux/ended is written inside the sandbox (the agent can write it); with this run's facts and no end recorded by the launcher it decides "the agent ended by itself" over a reboot after the run's start or a supervisor that ended without a word | reported, xfail 72959416 |

### Proofs

1. `tests/test_service_runtime.py::test_review24_a_supervisor_that_fails_while_the_service_comes_up_leaves_no_container`
   and `tests/test_browser_runtime.py::test_review24_a_supervisor_that_fails_while_the_browser_comes_up_leaves_no_container`
   failed before: `podman start` was called, no `podman rm`. A short-lived failure of the control socket is enough;
   the run's end removes the pod with it, so the leftover lives as long as the run.
2. Probe (the test fixture, add then remove): `HOSTS AFTER: '127.0.0.1 agent-session-web\n::1 agent-session-web\n'`.
   Test: `test_review24_a_service_named_as_the_sandbox_itself_takes_nothing_of_its_hosts_file_with_it[localhost|agent-session-web]`.
   A start's own `--service localhost` is harmless (the start writes the hosts file once); only the live add/remove
   pair took the name away. Fix: a name already on the loopback lines, `localhost`, `agent-sandbox` or the pod's name
   is refused at add.
3. `tests/test_secret_env_live.py::test_review24_two_gives_at_once_keep_both_variables` failed before:
   `{'OPENAI_API_KEY': ...}` only, GH_TOKEN lost. The supervisor's redaction lists kept both values (they are never
   forgotten); the activity log and the shells' file lost the second. Fix: `secret-env.lock` in the run's
   directory, around checks and writes of give and revoke.
4. `tests/test_mcp_change_live.py::test_review24_an_instance_started_for_a_change_the_supervisor_refuses_is_stopped_again`
   failed before (`live.stopped == []`). An instance another running start reaches is not stopped (tested too).
5. `tests/test_why_ended.py::test_review24_the_providers_answers_do_not_replace_the_help_of_an_end_that_was_not_the_agents`
   (e2e through `./sandbox-ai why NAME --json` with the fakes) failed before: help "its provider refused its login:
   log in again ...". The provider's line stays in the evidence (a fact); its help only for agent-exit and unknown
   (`endcause.PROVIDER_ENDS`).
6. and 7. `tests/test_session_parts.py::test_review24_a_helper_of_the_start_is_its_helper_not_an_mcp_server_added_since`,
   `::test_review24_the_folder_it_was_started_in_is_a_part_of_its_start_not_added`: both failed before. The app's
   `live_parts.not_on_board` lists every "added" part with a removal as "Remove now" (`--mcp` is in REMOVE).
8. `tests/test_why_ended.py::test_review24_exit_status_126_and_127_are_not_said_to_be_podmans_own_failure` failed before.
W1. `tests/test_why_ended.py::test_review24_the_sandboxs_own_end_record_does_not_outweigh_what_the_host_shows`
   (xfail strict). The code's own comment says the host reads tmux/ended "as the sandbox's word, never as more";
   `endcause.explain` takes it before `without_end`. A decision for the lead: let a run with facts (0.2.38 on) and no
   launcher end say what the host shows first and the sandbox's record as its word (ended_by unknown), or keep it.
   Impact is small - the agent can only make an end the host caused look like its own (it then also leaves the
   "ended together" groups, which skip OWN causes).

## The brief's questions

**Is anything a start records about itself writable from inside the sandbox, and what trusts it?**
- run.json, project-file.json (the run's copy), secret-env.json, the approvals: the run's directory, mounted at
  /sandbox/control and blacklisted for the agent by Firejail (runtime.firejail_command); the control socket refuses a
  peer whose PID shows in the sandbox. Not reachable by the agent - as long as Firejail's blacklist holds (the agent and
  the supervisor are the same user in the container: that is the boundary, not file modes).
- project-file.json (the kept start's copy), exit.json, run-facts.json, last-words.json, start-error.txt,
  released-for-run.json: the start's folder in ~/.local/state/sandbox-ai/sessions/ID; only its home/ and tmux/ are
  mounted. read_project_record checks the text against its hash; read_record does not follow links and reads at most
  8 KiB. Sound.
- The per-run session folder (/sandbox/session: config.json, hosts, secret-env.sh) is mounted read-only.
- tmux/ended and tmux/agent-exit are written inside the sandbox: see W1 (only `why`'s and `list`'s cause trust them).
- start_options: what trusts it - `secrets give`'s "taken" check (a run without it: nothing taken, but such a run's
  supervisor refuses op secret-env, so the restart is offered), `session parts`, `team` (lead_inherited, falls back to
  the saved options), `mcp.run_arguments` (the bridge's half without a kept start: only its relay rules are taken from
  it). `--env` and `--mcp-env` values are not recorded (`--env` takes names only anyway; a project file's values go
  through recorded_options). A recorded `--mcp-env SERVER:VAR` parses again in run_arguments (checked: no error, and
  the bridge uses only the rules).

**Does every run-time addition equal a start with the option, refuse what it refuses, and leave nothing behind?**
browser start and service add compare their podman create with the start's (tests exist and pass); their refusals
are the start's check plus the supervisor's op "component". What was left behind: findings 1, 2, 4 (fixed); the
secret file and record on a guard that cannot be told: already handled (tested). `service add`'s port check in the
supervisor is a check-then-act (a program of the agent may bind the port after it): not fixed - it needs the agent to
guess the port at that moment, and a start has the same order.

**A run started by 0.2.22** (no start_options, no project-file.json, no components_live): browser/service refuse with
the restart words; mcp change needs mcp_switch (restart); secrets give: the old supervisor refuses the op (restart
offered); session parts takes the saved options and says so; started_project reads the file now only while it is
exactly what you trusted (and refuses otherwise); `why` without facts falls back as before. Nothing crashed or opened
more in what I read and ran.

**Can `why` mislead?** Findings 5, 8, W1. The rest holds: a stop comes first, exit.json of an earlier run is not
taken for this one (facts' run), last words only of this run.

**The restart pre-check.** check_required_lookup looks the required names up as the start does (Podman's network,
skipped with --vpn or --offline); the dry run's timeout (120 s) covers the lookup's (45 s). A Podman failure of the
lookup container refuses the restart, as the start itself would refuse; nothing is stopped before. I found no case
where it stops a session it cannot then start for a reason it checks - but it checks only the required names, not
everything a start can fail on (only a live restart proves the rest).

**A secret given as a variable.** The existing test greps every file below the test's folders after give, list,
revoke (three forms of the value) and every process started: sound. Finding 3 was the gap (the redaction record
itself). Values shorter than 6 characters are not redacted (the supervisor's rule, the same as at a start).

## Checked and found sound

- secrets give --env: the order (supervisor's redaction lists, the run's record, the proxy's guard, only then the
  shells' file), its checks against a start's (SANDBOX_OWNED, taken, policy, mode - again in the supervisor), --keep
  (checked before, only a trusted unchanged file is written and trusted), revoke.
- project-file.json and started_project / last_project_config / project_way_out, keep_in_project's trust rule,
  rules reload and privacy reading only trusted files.
- name_lookup.py: per-name answers, the budget holds (a dead name cannot use up the others' time), no traceback;
  unresolved_names: required names refuse in one block, no DNS in one message; the texts say the problem and the way.
- endpoints / mcp_http: the URL check (loopback or one private address as digits, no user/query/fragment, plain
  path), the token only in the Authorization header and its 401 text without it.
- released-for-run.json: only network items of the run, never once/always/auto, plain values.
- The app's Board lineage (one level, the original's number carried through every edit and Undo step) - read only.
- The web's Why… renders as text (textContent), the app's why_view through printable_text.

## Not done, or unsure

- App: nothing run (only read: why_view, live_parts, the Board's lineage, the promise check). Not looked at: the
  Operator's folding left bar (0.2.31), the message dialog (0.2.40), "no QMessageBox outside widgets.py" beyond its
  test's existence, the restart question of mcp change in the app, the click guard x Questions window.
- Not read in depth: EndWatch (the network helper's watch), the memory-guard path of exit.json, doctor's DNS check,
  `why --hosts` over SSH beyond its test, x64dbg's files/check commands.
- The 3 s safety net (prerequisites.promise_check): whether a slow remote start (terminal after more than 3 s with
  nothing "under way") is announced as failed - not verified.
- Live only: Firejail's blacklist of /sandbox/control as the boundary for every record above; the hosts file changed
  in place reaching the agent and each service; a real supervisor that stops answering mid-add (findings 1, 4);
  Podman's 126/127 vs the agent's; pasta's end and EndWatch.

## Tests run (one process at a time, --basetemp /root/tt-rev2)

- tests/test_browser_live.py, test_browser_runtime_e2e.py, test_live_project_file.py, test_mcp_vpn.py,
  test_secret_env_live.py, test_keep.py, test_session_parts.py, test_mcp_change_live.py, test_service_runtime.py,
  test_browser_runtime.py, test_why_ended.py, test_web_why.py: 882 passed, 7 skipped, 1 xfailed (W1); after the last
  two fixes test_service_runtime.py (14 passed) and test_secret_env_live.py (17 passed) again.
- Guards: test_completion.py, test_docs_every_option.py, test_main_help.py: 126 passed, 2 skipped.
- Python 3.9: every changed file compiles.
