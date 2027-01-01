# Review 092 - sessions, round 1

Scope: sessions*.py, starts*.py, keep, checkpoints, resume/restart/stop/delete, transfer, statedirs/gc, workspace
review, supervisor lifecycle, why/endcause. Read, run (an isolated state: fake stopped sessions, export/import/
duplicate/--replace, rename, options --drop-option, checkpoint take/diff/restore with type changes, session files,
why/keep/gc/list --json) and attacked. No live sandbox start here (root, no Podman/bwrap): starts proven by tests.

## Fixed

- F5 (medium) sandbox/starts_01_names_history_gc.py:1963,2211,2539 + sessions_03_stop_delete_list_transfer_cli.py:494 -
  gc's removals of kept starts (default expiry - also the daily pass spawned after a start -, keep_days/--older-than,
  --keep-per-project) take what the listing calls stopped, then `delete(yes=True)`; one listed stopped only because
  Podman did not answer then (its store locked by the start beside it) and orphaned at its delete had its running pod
  stopped and its HOME deleted (delete --yes stops an orphaned one first). Now delete(stopped_only=True): left, said in
  skipped. Test: test_gc_never_stops_a_start_that_turned_out_orphaned[3].
- F2 (medium) sandbox/starts_01_names_history_gc.py:1677 - `stop --all` counted only an exception as a failed stop: a
  stop that returned 1 (a run's launcher still there after --wait, net.stop; a session whose killed supervisor left a
  pod not labelled its own) was "stopped N of N", exit 0, while it ran on. Test:
  test_stop_all_counts_a_stop_that_said_it_did_not_end[1,2], test_stop_all_takes_none_and_zero_as_stopped.
- F3 (medium, 0.2.92 regression) sandbox/starts_01_names_history_gc.py:1667 - `stop --all` asked keep's question of
  each start ("Save the ticked ones into FILE? [Y/n/choose]") with OUT=lines.append: the list it asks about was held
  back until after all stops - the question came alone on the terminal. Now said at once. Tests:
  test_stop_all_shows_what_it_asks_about_before_its_question, test_stop_all_a_refused_question_still_names_that_start_not_stopped.
- F1 (low) sandbox/endcause.py:55 - `sandbox-ai why NAME` of an end nothing recorded told "sandbox-ai session show NAME":
  no such command (usage error, exit 2). Now `sandbox-ai logs NAME --supervisor` (as the orphan's help). Test:
  test_why_unknown_end_names_a_command_that_exists.
- F4 (low) sandbox/sessions_03_stop_delete_list_transfer_cli.py:942 - `session list` showed BACKEND "None" for an
  imported/duplicated session that has not started yet. Now "-". Test: test_session_list_says_no_backend_as_a_dash.

## Kept (low, not fixed)

- K1 sandbox/session_state.py:2728 - a move's stop here ignores stop's exit status 1 (only the case of a killed
  supervisor whose pod is another state directory's: stop_locked already says it as an error); the move says "stopped
  here". Rare; stop_locked's own error line is printed.
- K2 sandbox/sessions_02_start_attach_resume_swap.py:2024 - `agents swap` ignores stop's exit status 1 (same rare case)
  and parks the HOME without re-checking the state under the lock.
- K3 sandbox/starts_01_names_history_gc.py:1672 - stop --all side by side: what sessions.stop prints itself (stderr:
  "session X stopped") comes in the order the stops end, not the list's; the summary and exit status are right.
- K4 sandbox/session_state.py:1352 - duplicate/new-from on the same machine save the project file's options merged in
  and add --no-config: a later change (or trust) of the shared project file does not reach the copy; an untrusted
  file's options are left out with a note. Design of transfer (exactly this configuration starts); safe direction.
- K5 `session import --json`, `session status NAME --json` refusals are plain stderr text (exit 1), not JSON (the cli
  area's convention; transfer_finish relies on the stderr text).
