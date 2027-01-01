# Review 092 - sessions, round 3

Scope as r1/r2 (sessions*.py, starts*.py, keep, checkpoints, resume/restart/stop/delete, transfer, statedirs/gc,
workspace review, supervisor lifecycle, why/endcause). r1 (F1-F5, K1-K5) and r2 (G1-G2, K6-K8) not repeated.
This round ran the lifecycle live on the Mac (Podman machine, the existing localhost/claude-sandbox image, an
isolated folder with its own XDG dirs, SANDBOX_AI_NO_AUTO_BUILD=1; nothing built, pulled, pruned or retagged;
images and volumes the same before and after, the folder removed).

## Proven live (Mac, Podman)

- start --keep -> pause -> pause again (refused, exit 1) -> resume (thaw) -> rename while running -> checkpoint
  create / restore of the renamed start without a terminal (the note) and on a terminal (the pause offered, taken,
  resumed: r2 G2 holds live) -> stop -> `--review-home` (a .bashrc line and a settings.json written by the agent named)
  -> resume (asked, started again; also detached without a terminal) -> export of a running and of a paused start
  (the paused one stays paused) -> import with the HOME record (r2 G1 holds live: the agent's .bashrc line and hook
  named at the import's first resume) -> duplicate (running and paused source) -> three starts side by side on one
  workspace -> `gc` with them running (only logs of ended runs compressed; no pod, volume or other start touched) ->
  `stop --all` (refused without --yes with the list; with --yes 3 of 3, 3 s) -> `stop --all` racing a resume still
  starting (both stopped, no pod left) -> delete (asked, --yes) -> `why` -> `workspace review` after a run that
  added a VS Code task and a package.json script.
- Only with fakes: copy/move to another host (no second host here), a killed supervisor (orphaned).

## Fixed

- H1 (medium) sandbox/session_state.py:add_home_record, session_inspect.py:Exporter.leave, home_review.py:without/
  adopt - the first resume of every imported, copied, moved or duplicated session (r2 G1's record) named false HOME
  changes and asked "start it anyway?": its canaries "removed" (.netrc, .git-credentials, .ssh/id_ed25519_prod - an
  export never takes them, the other end plants its own), every login the export left out without --include-secrets
  "removed", and every start file and folder of the usual modes a "mode" change (0o644 -> 0o600, 0o755 -> 0o700: the
  import writes the owner's bits only). Live: a duplicate of an unchanged HOME listed 6 changes. Now the record
  leaves out what the export left out of the HOME, and the import's record carries the modes the import gave; a real
  change (a line, a file made runnable, a file removed) is still named. Tests:
  test_an_exported_session_does_not_name_its_canaries_as_removed, test_a_duplicate_of_an_unchanged_home_names_nothing,
  test_what_the_export_left_out_of_a_home_is_not_named_but_a_removal_by_its_agent_is. Live after the fix: duplicate
  and export/import of the same start say "nothing changed".
- H3 (medium) sandbox/workspace_review.py:main (runs_named, located, where_decided) - `sandbox-ai workspace review NAME`
  with a start's name (as `list` shows it; renamed or not) looked for a run whose id is NAME: "No run of PROJECT
  changed a file the host runs or trusts", while its run had added a VS Code task (`curl ...|sh`, flagged by the
  hidden-text check) and a package.json postinstall. A run's id asked from another folder than its project said
  the same (the project is the current folder), and `--restore PATH --yes` there was refused. Now a start's name or id
  stands for its runs (its history), and a run is found in its own project's log folder unless --project/--log-dir
  say where. Tests: test_a_workspace_review_of_a_start_by_its_name_shows_its_runs_changes,
  test_a_workspace_review_restores_by_the_starts_name. Live after the fix: `workspace review x2` from another folder
  lists both changes; `--restore /work/package.json --yes` removed it.
- H2 (low) sandbox/starts_01_names_history_gc.py:check_free - a start `--name sr3a` while the running start started
  as sr3a is called x2 now: "The name sr3a is in use (running session) ... see: sandbox-ai list" - the list shows no
  sr3a. Now "... in use (running session) by x2: sr3a is its id, the name it was started with" (as r1's stopped case).
  Test: test_a_name_in_use_by_a_renamed_running_start_names_that_start. Live after the fix: said so.

## Kept (low, not fixed)

- K9 sandbox/sessions_02_start_attach_resume_swap.py:pause_locked - `pause` of a paused start: "is paused, not
  running", exit 1 (tests rely on it). It says the state; nothing is left to do.
- K10 `stop --all` racing a resume that is still starting: the resume's own terminal says "x1dup is running" after
  the stop ended it (its pod is gone, the list says stopped). Only the late line of the starting command.
- K11 `why NAME` of a start ended by `stop --all` says "stopped by sandbox-ai stop NAME" (stop_all stops each with
  the plain stop; passing a BY would ask the canary's restart question). True in effect.
- K12 `checkpoint list` shows a checkpoint's START by the name it had when taken (after a rename: the old name);
  restore by the start's name now finds it (r2 G2). Cosmetic.
- K13 an import or duplicate on the same workspace copies its checkpoints as its own (the list holds each one per
  session): by design of transfer (each session's undo history), cheap (the objects are shared).
