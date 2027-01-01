# Review 092 - app1, round 2

Scope (after r1, which covered the new Sessions/limits/monitor code): Terminals tabs and panes (attach, Reconnect,
split, close, kept tabs at the next start), the start page (Expert view, its agent arguments and command line vs. the
start it runs), the Hosts page (add, test, update/install, the new `hosts update --allow-downgrade`, errors shown), and
the app's call() dropping cli-r1's `{"ok": false, ...}` answer. Read, then attacked with offscreen Qt tests on the
real pages (fake sandbox-ai answers, a stand-in host ct1) and a live run of the real CLI with an isolated HOME/XDG.
r1's F1/F2 and K1-K4 not repeated.

## Fixed

- F1 (medium, dead end of a 0.2.92 option) projects/sandbox-ai-app/sandbox_ai_app/hosts_page.py:2018 (updated),
  :2142 (offer_collected), backend_02_projects_hosts.py:2363 (host_update) - `hosts update` hands a host's own
  `--allow-downgrade` on since 0.2.92 and answers `"fix": "downgrade"` when the host refused an older release (a
  release taken back, an old one served again; the CLI asks it on a terminal). The Hosts page's Update showed
  "ct1: not updated: ...; sandbox-ai hosts update ct1 --allow-downgrade installs it anyway" - a line to copy, nothing
  to press; host_update had no such option. Now asked in place (destructive, Cancel the default; Update all: once
  at the end for all such hosts, their installation kept), then done with `--allow-downgrade` (also in the sudo
  terminal); the line to copy is left out. Tests: test_an_older_release_refused_is_offered_in_place_and_installed_
  once_asked, ..._and_declined_is_not_installed, test_update_all_asks_once_for_the_hosts_that_refused_an_older_
  release, test_host_update_passes_allow_downgrade.
- F2 (low, data loss of the kept tabs) projects/sandbox-ai-app/sandbox_ai_app/terminal.py:2218 (reopen_listed),
  :2152 (remembered) - at the app's start a host that did not answer (a laptop off the VPN) had nothing said of its
  kept tabs, and the save right after the other tabs were attached wrote the list without them: at the next start,
  with the host back, those sessions' tabs were never attached again. Kept now until a start where the host answers
  (not twice when that start got a tab meanwhile). Test: test_the_kept_tabs_of_a_host_that_did_not_answer_stay_kept.
- F3 (medium, another start than on screen) projects/sandbox-ai-app/sandbox_ai_app/start_link.py:353 (StartLink.start)
  - the Expert view's agent arguments with a quotation mark not closed (`--append-system-prompt Don't touch prod`), or
  a command line that cannot be read: the note below the line said so, and Start started the board's start before -
  without those arguments, with the old values (`--memory 2g` while `--memory '4g` was shown). Now refused with the
  reason ("Not started"); mended, it starts with them. Test: test_a_start_whose_line_or_arguments_cannot_be_read_does_
  not_start_something_else[arguments, line].
- F4 (low) projects/sandbox-ai-app/sandbox_ai_app/terminal.py:2449 (ask_close) - closing the tab of a running session
  asks Close tab / Stop session / Cancel and said nothing of the shells in its panes and inside it, which end with the
  tab whatever is chosen (a build running in a sandbox shell beside the agent); a tab whose session had ended did ask
  about them. Now named in the question. Test: test_closing_a_running_sessions_tab_names_the_shells_that_end_with_it.

## Checked, no finding

- call()'s leaving out of cli-r1's shared `{"ok": false, "error", "status"}` answer (backend_01_core.py:19): live
  with the real CLI (`logs/why/checkpoint list nosuch --json`, `hosts run nas -- list --json`, host_json) - stdout
  empty, the error words from standard error as before; the app's other readers of --json in this area (AsyncCommand:
  update --check has no --json; llm tunnel reads `ok` itself) are not affected.
- Option building of the start page vs. the launcher's parser: every option's kind matches (only --browser takes an
  optional value; the app gives it a choice, which the parser takes); values starting with "-" are joined with "=".

## Kept (low, with why)

- K1 hosts_page.py downgrade question: the web's Hosts page shows the same refusal as text too (web area, not
  changed here; its lines come from hosts update's own error).
- K2 terminal.py attach_key: a remote attach is keyed by its whole ssh command line, which carries
  SANDBOX_AI_TERMINAL_FILTER only once the host's version (>= 0.2.80) is known; a tab attached before and one after
  that could be two tabs of one start. Not reproduced (the version is usually known from the kept status); a second
  attach of a tmux session is harmless.
- K3 ui_launch.py:1298 agent_arguments of the unlinked LaunchPage (no Board: tests, an app without the window) drops
  arguments it cannot read silently; the window always links it (F3 covers what the human uses).
