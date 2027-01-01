# Performance round 0.2.92 - area app pages, round p1

Measured offscreen (Qt 6.12, PySide 6.12, Python 3.12) with an isolated HOME/XDG under /root/.cache and no inherited
login variables: the real SandboxesPage and the whole MainWindow, 1500 starts of this machine (two thirds sessions,
each with a session folder and a memory.json as the launcher's watch writes it, an MCP server and a pod: 4501 rows),
the window's real pages switched for minutes (every sandbox-ai command and QProcess counted), the Files page on a
folder of 21 000 entries. A/B: base 1483fb55e against this branch, interleaved, 3-4 runs per side, 6 looks each,
medians.

## Measured (base)

| what | cost | what costs |
|---|---|---|
| Sessions, 1500 starts: each look (sandboxes_interval 3 s shown, 12 s hidden), a third of the rows with a new memory share | 165 ms GUI thread (window) | start_row 117 ms of it: memory.json opened and parsed for each start (39 ms, 1650 opens a look), local_time of each start/end (20 ms, 3000 a look), session_folder (22 ms: session_dir + Path + a character check per start); fill 32 ms (every changed row's 12 cells set again) |
| Sessions, 1500 starts: a look that changes nothing | 146 ms (window), 135 ms (page alone) | the same reads; the tree itself is left alone already (0.2.8x) |
| Sessions: a command on 300 selected rows (Stop, Pause ...: row_work.mark/unmark) | 885 ms to hold them, 871 ms to free them | row_work.shown found each row by StartTree.find_item, a walk over all 4501 rows: O(rows x selected) |
| Page switching, 8 pages x 7 cycles (Sessions, Terminals, Monitor, MCP, Files, Activity, Credentials, Hosts) | widgets 5419 -> 5419, QObjects 435 -> 433, RSS 285.8 -> 286.8 MiB (flat after the first cycle), Python objects flat | no growth: nothing to cut |
| Commands per page shown (12 s each, empty account) | Monitor 5 (top x2, llm limits, llm list, stats usage), Files 1 (llm limits), the others 0 | the Monitor's own reads (top every INTERVAL_MS) - as designed |
| Files, a folder of 21 000 entries | 200-285 ms to list (in a thread), show_rows 84 ms | spread (stat, date_time, fold, sort key): nothing >= 10 % that is one thing |
| Activity: rows bounded (KEEP 20 000), fit_columns samples 200 rows; Terminals: Python side bounded (BACKLOG_LIMIT, ACK_LIMIT), xterm.js scrollback 10 000 lines (in the web engine) | - | nothing unbounded found |

## Changed

- backend_05 memory_share(): memory.json read again only when its look (inode, device, size, mtime) changed - the
  watch replaces it (a new inode) every 10 s or at a change; at most MEMORY_SHARES_KEPT paths. Opens a look:
  1650 -> 500 (a third rewritten) / 0 (none). Same values, None for the same files as before.
- widgets_01 local_time(): its words kept per (text, seconds, language, time zone as tzset set it), at most
  LOCAL_TIMES_KEPT; a text longer than a time is never kept.
- backend_02 session_folder(): this machine's folder kept per (module, its root(), id) - XDG_STATE_HOME or HOME
  changed: a new root, a new folder -, the clipboard check of a path kept per path (up to 1024 characters).
- start_tree StartTree.fill/update_cells(): a row whose colour, tooltip, bold, icon and fold are the same has only the
  cells that changed set (set_cells(columns=...)); any other change sets the whole row as before.
- row_work.shown(): the row found by the tree's own index (items_by_id), and the tree's record of what it shows
  (StartTree.plan) is told the State cell it wrote - the next look compares each cell with what is really shown.
  300 rows held: 885 -> 16 ms, freed: 871 -> 12 ms.
- Together, the window with 1500 starts: a look 165 -> 98 ms (a third changed), 146 -> 84 ms (nothing changed).
- Guards: projects/sandbox-ai-app/tests/test_perf_092_app_pages_p1.py (memory.json read once per writing and the
  values as before; an unchanged look reads no file and sets no cell, the tree the same; a changed share sets that
  cell alone and the tree equals one built anew; a colour change sets the row; 300 rows held without a walk and the
  next look right; local_time the same in 3 time zones x 2 languages; session folder follows a new root; every cache
  bounded). 7 of its 9 fail on the base.

## Left, and why

- start_row's own work (~35 ms a look with 1500 starts: ~12 tr() calls, record checks per start) and host_plan's
  part rows, owners() and related() (~30 ms): spread over many small steps; a memo of a row would depend on a dozen
  things outside the instance (asking, bridges, a command on the row, its host's last answer and the clock, the
  language) - fragile for what it saves.
- show_instances runs for each host's answer too (merge_remote): putting it off while the page is hidden would change
  what the other pages and the tests read from the tree at once - kept.
- The first build of the tree (1500 starts: ~300 ms, add_row of 4501 items): once per change of the rows.
- The Monitor's reads while shown (top every few seconds, the history every HISTORY_MS): what the page shows.
- Terminals: the scrollback lives in each tab's web engine (xterm.js, 10 000 lines) - a user-facing amount, not ours.
