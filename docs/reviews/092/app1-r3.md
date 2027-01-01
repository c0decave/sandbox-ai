# Review 092 - app1, round 3

Scope (after r1 and r2): web-r2's class - a command's own refusal printed as JSON with exit 1 read as the answer -
swept through the backend calls of the app1 pages (Sessions, Terminals, Start/prerequisites, Hosts, System monitor,
Board choosers); the app on macOS vs Linux (platform branches, keys); the main window's keyboard shortcuts on the
Terminals page; a host that answers slowly or not at all (window-thread calls). Read, then attacked with offscreen Qt
tests on the real pages (the checkout's real `top`, `stats usage`, `spend run`; stand-in answers for a failing host) and
a live run of the real CLI (`images --json` without Podman, isolated HOME/XDG). r1's and r2's findings not repeated.

## Fixed

- F1 (low, web-r2's class) projects/sandbox-ai-app/sandbox_ai_app/backend_02_projects_hosts.py:2275 (host_json),
  backend_01_core.py:41 (own_refusal) - host_json returned whatever JSON a command printed, also its own refusal with
  exit 1: `images --json` on a machine or host without Podman prints `{"ok": false, "error", "refused", "code":
  "fixes", "fixes"}`. The Board's choosers said "sandbox-ai images --json: not a list of images" (the reason lost);
  the start's check of its image variants (prerequisites.py:1111 variants()) iterated the refusal's keys, found no
  variant made and offered to make/build it instead of saying Podman is missing. Now such a refusal (only a refusal's
  keys, exit != 0) is the ValueError in its words; a failing command's real answer (`{"ok": false, "problems"}`) stays
  the answer. Live: before "not a list of images", now "sandbox-ai images: podman is not installed here". Tests:
  test_host_json_says_a_refusal_printed_as_json_never_returns_it, test_own_refusal_tells_a_refusal_from_an_answer.
- F2 (low, wrong output) projects/sandbox-ai-app/sandbox_ai_app/monitor_page.py:1259 (spend_done, show_spend) - any
  failure of `spend run RUN --json` (a host that did not answer in 60 s, an older sandbox-ai there) showed "No model
  request of web counted yet (the connection proxy counts them)": a run that spent money looked as if it spent
  nothing. Now said as "Could not read what the model requests of web cost: ..."; exit 1 "no spend log of a run" still
  reads as none counted. Test: test_a_spend_read_that_failed_is_said_never_as_none_counted.
- F3 (low, wrong output) monitor_page.py:674 (history_done) - the window changed (24 hours -> 30 days) and its
  `stats usage --since 30d` failed (a slow host): the 24 hours' history stayed and was shown as "Model requests of the
  last 30 days: USD 1.25" and in charts titled "the last 30 days". Now nothing of the other window is shown and the
  next look reads it again; the same window's history stays on a failed re-read. Test:
  test_a_history_not_read_for_the_window_chosen_is_not_the_one_before.
- F4 (low-medium, keyboard) projects/sandbox-ai-app/sandbox_ai_app/ui_window_chrome.py:776 (page_changed) - on the
  Terminals page Ctrl+W, Ctrl+Tab, Alt+Left/Right are released to the terminal, Ctrl+Q was not: typed in a terminal
  (XON, Emacs' quoted-insert) it quit the app - with only session tabs open without a question, every tab closed.
  There Quit is Ctrl+Shift+Q now (as a terminal emulator's), Ctrl+Q on every other page; macOS keeps Cmd+Q (Qt's
  Ctrl+Q, never a terminal program's key). Test: test_ctrl_q_on_the_terminals_page_is_the_terminals.

## Checked, no finding

- Every `json.loads(out` / `json_part(out` in the app1 pages and the backend reads the status or `ok` first (an AST
  scan of every function); live actions (devices add, toolchain/mcp attach, workspace add, `net allow|revoke`) go
  through live_run/live_fixes; kits/plugins/mcp change through agents_json (reads `ok`); `login give --dry-run`,
  `top`, `stats usage`, `install --list` check the status. The shared `{"ok", "error", "status"}` answer is left out
  by call() (r2).
- Platform branches of the app1 files: tab keys (Meta+digit on macOS), Cmd+W closes a tab (r16), host shell windows'
  Cmd+W, copy/paste names, notifications; Esc of a host shell window stays the shell's (tested).
- Window-thread calls to a host on the app1 pages: launch argv, redaction, as-given read kept state only (no SSH);
  host_of reads the kept version; every SSH read is in background() with its timeout.

## Kept (low, with why)

- K1 ui_window_chrome.py:880 tooltip "Quit sandbox-ai-app (Ctrl+Q)" of the header's button also on the Terminals page (where the
  key is Ctrl+Shift+Q): a translated string in every language; the menu shows the key that holds.
- K2 Ctrl+1 ... Ctrl+9 (pages) stay the window's on the Terminals page: few terminal programs read Ctrl+digit (xterm.js
  sends nothing for most of them).

## Out of area (reported, not changed)

- app2: tests/test_r5_canary_refusal.py::test_no_app_code_sends_a_resume_or_a_restart_except_the_reviewed_senders
  fails on work/0.2.92 already - canaries_view.py (e1524cbce) sends a resume/--restart not in its REVIEWED list.
