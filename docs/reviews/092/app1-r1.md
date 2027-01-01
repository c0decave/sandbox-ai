# Review 092 - app1, round 1

Scope: desktop app - Sessions (row_work, the parallel row commands of 0.2.92, bulk, Stop all, kill switch), Terminals
(tabs, reconnect, close/stop, rename, restart), start page (launcher / Expert view, session_start), Limits dialog
(--keep), System monitor (unmeasured IO/net, Raise of a warning, stop, spend), Hosts page (remove, stop all, defaults,
updates), window close/quit. Read, then attacked with offscreen Qt tests on the real pages (fake sandbox-ai answers;
a remote host ct1 beside this machine). No live sandbox start here.

## Fixed

- F1 (medium, 0.2.92 regression of its promise) projects/sandbox-ai-app/sandbox_ai_app/row_work.py:50 - `page_busy`
  counted every background call the page owns (`_background`) minus the rows' own: a READ of the page held it too.
  The Sessions page reads what runs for each start (`session parts`, session_components.py:352/364, owner=page, up to
  240 s from a slow host) every little while: meanwhile every row's Rename, History, Copy/Move/Export and, for a
  start of a host, Stop, Pause, Resume, Restart were greyed "A command runs." - no command ran (and 0.2.92 says every
  other start can be stopped meanwhile). Now only work counts (`_work`, background's WORK; a row's own work
  subtracted as before); a read the human started holds its own button (its SOURCE). Tests:
  test_a_read_of_the_page_never_holds_the_rows_buttons (the real read_components_of with a slow session_parts),
  test_a_non_row_work_still_holds_the_page.
- F2 (low) projects/sandbox-ai-app/sandbox_ai_app/ui_dialogs.py:736 - Limits… of a start of this machine whose
  limits could not be read (`limits --show` failed: current None) had *Keep for later starts* ticked; for a run
  without a kept start (a task, --no-keep) `limits RUN ... --keep` refuses the whole change before it is made
  (devices.limits_set: "--keep: nothing to keep them in") - the raise asked for was not made. Now offered, not
  ticked, when not known (the web greys it then); known to have a kept start: ticked as before. Test:
  test_limits_not_read_offer_keep_unticked.

## Kept (low, not fixed)

- K1 terminal.py:2578 - Reconnect (and Attach again) of a tab whose session was renamed since runs the tab's old
  argv (`attach OLD`): the CLI's act() says "OLD was renamed to NEW: attach NEW now? [Y/n]" in that terminal - one
  Enter, no dead end.
- K2 terminal.py:2808 - "Stop and close" closes the tab before the Stop question (read first in the background) is
  answered: Cancel leaves the session running with its tab closed (attach again from Sessions). Pre-existing, as
  designed (the menu entry closes the tab).
- K3 a timed-out row command (row_work.start/each: done got TimeoutError) frees its row while its thread runs on;
  its work still counts, so the whole page is held "A command runs." until it really ends - as before 0.2.92, never
  a second run of it on that row.
- K4 monitor_page.py:1486 and the Terminals' Restart/Rename do not mark the Sessions row (they run beside a row
  command on the same start): a second stop of a start that stops already, said by the CLI's own answer.
