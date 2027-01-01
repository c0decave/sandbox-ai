# Review 0.2.92 - area app2, round 2

Scope: the rest of app2 after r1 (MCP dialogs/board): LLM page (list, add/edit, clone, remove, params, models, share,
tunnels), Activity > Canaries and Safeguards, Credentials (logins, sessions' logins, every login, secrets, Given to
sandboxes, identities, VPN), Settings of a host (defaults_on_host), Files page/editor (delete, permissions, owners,
copies, search), help pages. Their actions against their CLI (run in an isolated HOME/XDG under /root/.cache: `llm
add/list/show/status/params/models/loaded/check/clone`, `login --status [--sessions] --json`, `login give ...
--unshadow --json`, `secrets list --run --json`, `net show --json`, `canaries list|log|resume`), what the app reads
from failing --json answers (cli-r1's {"ok": false}: stripped by call(), host_json, checkpoint_json; AsyncCommand and
the Activity page's QProcess read it as no record), remote parity, errors first, context menus against the buttons
(every list of the area: all buttons' commands are on its right click), every `sandbox-ai CMD SUB --option` the app's
help pages name (checked against the CLI's --help: none missing). r1's findings and K1-K3 not repeated.

## Fixed

- F1 (medium) projects/sandbox-ai-app/sandbox_ai_app/canaries_view.py:resumed - Activity > Canaries, *Resume…* of a
  kept start that ended while the canary's pause was on it: `canaries resume RUN` takes the mark off and says "RUN has
  ended; ...: sandbox-ai resume RUN starts it again" (exit 0); the tab said "RUN resumed. RUN has ended ...: sandbox-ai
  resume RUN starts it again" - nothing was resumed, and the command had nothing to press. Now "RUN has ended: the
  canary's pause is taken off it." with *Start it again* beside it (the Sessions page's resume of that start, its row
  shown; the canary not asked again; not listed: said). Tests: tests/test_review_092_app2_r2.py
  (test_resume_of_a_start_that_ended_under_the_pause_*, test_start_it_again_of_a_start_not_listed_says_so,
  test_a_resume_that_worked_is_said_as_before).
- F2 (medium, swallowed failure) projects/sandbox-ai-app/sandbox_ai_app/session_logins_view.py:unshadowed - Credentials
  > Agent logins, *Remove the token from settings.json…*: its result ("Taken out ... its agent was not started again
  (WHY) ... start it again (sandbox-ai kits restart-agent NAME ...)") was replaced at once by the list's refresh ("1
  sessions."), so a failed restart of the agent - which still holds the token - went unsaid. Now the result stays
  through the refresh; a restart that failed is said first, in the error colour, with *Start the agent again* beside
  it (`kits restart-agent` on that host, changed start files shown and accepted first). Tests:
  test_an_agent_not_started_again_after_the_token_is_taken_out_*, test_a_token_taken_out_with_its_agent_started_again_*.
- F3 (medium, swallowed failure) projects/sandbox-ai-app/sandbox_ai_app/credentials_page.py:GivenBox.refresh -
  Credentials > Given to sandboxes: a running sandbox whose `net show RUN --json` failed (its supervisor not answering,
  an SSH hiccup) was listed with nothing and nothing said - read as "given nothing" (or a key taken back). Now "Not read
  for RUN: WHY" first, in the error colour; a run that ended meanwhile is still left out silently. Tests:
  test_a_run_whose_givings_could_not_be_read_is_said_first, test_a_run_that_ended_meanwhile_is_left_out_*.
- F4 (low) projects/sandbox-ai-app/sandbox_ai_app/files_page_05_menus.py (deleted, chmod, owned),
  files_page_04_transfers.py:report - a delete, a change of permissions or owners, a copy or move that failed for an
  item said "1 file(s) and folder(s) deleted." first and the failure below it, plain (the user's rule: the real error
  first, highlighted). Now one helper (files_page_03_frame.say_report): failures first, the error colour for that text
  only (NoticeLabel.notice_once, also MessageArea's), kept when a listing note gives the report back. Tests:
  test_a_delete_that_failed_*, test_a_change_of_permissions_that_failed_*, test_a_result_without_a_failure_*.
- F5 (low) projects/sandbox-ai-app/sandbox_ai_app/file_search.py:translate - the search's `[!]]x` became `[^/]]x` (the
  ] closed the class): it matched neither ax nor ]x; `[!]a]x` likewise. Test: test_a_class_that_begins_with_a_bracket[8].

## Kept (low, with why)

- K1 projects/sandbox-ai-app/sandbox_ai_app/llm_page.py:shared - `llm share` that reaches some hosts and not others
  (exit 1, its report on standard output) is shown as the CLI's report (out, then err), not failures first: the report
  is one line per host with its state, the failed ones named in it; reordering means parsing that report's shape.
- K2 projects/sandbox-ai-app/sandbox_ai_app/settings.py:982 - Settings of a host: the *Administrator policy* tab shows
  this machine's /etc policy (its text says "this machine") and which fields exist (agent_intro, telemetry levels, fix
  questions) is this machine's sandbox-ai's knowledge; an older host refuses `defaults set` and the dialog says its
  words ("Not saved"). A host's policy shown there needs `policy show --json` read per host - a feature.
- K3 projects/sandbox-ai-app/sandbox_ai_app/canaries_view.py:resume - the question before *Resume…* says "resumed, the
  sandbox goes on" also for a run whose start has ended (the list's status does not tell a kept stopped start from an
  ended run); the outcome now says what happened (F1).
- K4 projects/sandbox-ai-app/sandbox_ai_app/widgets_04_tables_menus.py:call_watched - a --json command inside
  watching() that fails shows cli-r1's {"ok": false, ...} line in the job's output area beside its error (the stream
  is handed on before call() strips it); the result handlers get it stripped.
