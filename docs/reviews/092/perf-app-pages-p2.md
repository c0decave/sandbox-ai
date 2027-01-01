# Performance round 0.2.92 - area app pages, round p2

Measured offscreen (Qt 6.12, PySide 6.12, Python 3.12) in the app test env (isolated HOME/XDG, no inherited login
variables): the real SandboxesPage and the whole MainWindow with every page made, 1500 starts of this machine (each
with a session folder, memory.json, an MCP server and a pod) and 4 hosts with 50 starts each - 5105 rows. Each
window page shown in turn (Sessions, Hosts, Approvals, Activity, Statistics, Monitor, Board, System, Terminals) and
counted per look (file opens, directory lists, sockets, spawns, background() calls). A/B interleaved in one process
(the old code put back by monkeypatch, 3-6 runs per side, medians). p1's changes (memory.json, local_time,
session_folder, cells set in place, row_work's index) are not touched.

## Measured (base)

| what | cost | what costs |
|---|---|---|
| a host's answer that changes nothing (long poll, every few seconds per host) | 59 ms | every host's plan built again (start_row of 5100 rows): what p1 left (see Left) |
| **a host's answer with a new (or gone) start there** | **260 ms** | the whole tree taken down and built again (5105 add_row), also this machine's 4500 rows that did not change |
| **the same with 300 rows selected** | **1030 ms** | each selected row found again by find_item - a walk over all 5105 rows per row |
| **300 selected rows' commands (row_work.each): each end** | **17.5 ms, 5.1 s over 300** | update_buttons read the selection three times (bulk buttons, kill switch, report), each a walk over all 5105 rows; bulk_why made 1000 "stopping... - its buttons work again" sentences per end for rows held anyway |
| **Activity, a timeline of 20 000 events (KEEP) with ~1.5 KB details each** | **92 MiB of Python objects held**, reading it 2.2 s (noisy) | each event's search text (summary, words, agent, kind, the details' JSON up to 4000 characters, lower case) made at its read and kept - 33 MiB - for a filter that mostly stays empty |
| a look of this machine (3 s), per window page shown | 69-80 ms, 2-2.6 opens, 0 spawns, 1-2 background() (bridges) | the Sessions page itself; no other page adds reads or spawns per look (Monitor: its own history read, as designed) |
| RSS over 40 host answers with a changed start / 40 unchanged looks | 234 -> 234 MiB | flat, nothing kept per rebuild |
| this gate's additions (row_work holds, ask_first, limits --keep, unmeasured io/net texts, Ctrl+Shift+Q) | no per-look reads, spawns or timers | row_work's per-end update_buttons: above |

## Changed

- start_tree StartTree.fill_tops(): when the tree holds the plan's host rows in their order and no column sorts it
  (the default), only the hosts whose rows changed are built again - outside the tree, then put in at their place -
  the others' cells set in place as before. Every group then opened or closed as the page remembers (as after a whole
  build) and no row current before the page selects again. A host come or gone, another theme, a column sorted by the
  human: the whole tree as before. A host's answer with a new start there: 260 -> 82 ms.
- start_tree StartTree.find_item(): by fill()'s index of its rows (a walk only without one). 300 selected rows kept
  over that rebuild: 1030 -> 117 ms.
- start_tree StartTree.selected_in_order() (the selection's ranges, top to bottom as a walk lists them, hidden and
  folded ones too) for SandboxesPage.selected_starts(); update_buttons() reads the rows selected once for all its
  buttons (selected_kept, only while it runs); update_bulk_buttons leaves out a held row (row_work.held) before making
  its words. 300 selected, each end: 17.5 -> 7.5 ms; the 300 ends 5.1 -> 2.1 s; walks over the tree 903 -> 0.
- activity_page Entry.search: made when the filter first asks for it (then kept), from the record and the words
  shown at its read (the language of that moment), not at each event's read. 20 000 events: 92 -> 59 MiB held
  (-33 MiB), the read ~25 % less (2.2 -> 1.7 s, noisy); the first filter typed takes them once (73 -> 160 ms), the
  next as before (~35 ms). The same rows found.
- Guards: projects/sandbox-ai-app/tests/test_perf_092_app_pages_p2.py (a host's new start makes that host's rows
  alone, the others' items stay, and the tree - cells, sort values, tooltips, colours, folds - equals one built anew;
  folds, selection and current row as after a whole build; a sorted column, a host gone build all; 300 selected kept
  over a rebuild with at most 4 walks; find_item and selected_in_order equal a walk, also hidden, folded and sorted;
  50 ends of 300 selected rows walk no tree; an Activity event's search text made only once the filter asks, the
  same text and rows found as before for every kind). 8 of its 10 fail on the base (the other two hold what a whole
  build did).

## Left, and why

- A host's answer that changes nothing still builds every host's plan (59 ms at 1500 starts): a plan of a host
  depends on a dozen things outside its rows (asking, bridges, row_work, its last answer and the clock, the language,
  the project, folds, components) - as p1 said, a memo would be fragile for what it saves.
- A column the human sorts by: the whole tree is built as before - Qt's sort of rows kept in place would break ties
  by their earlier order, a whole build by the plan's; identical order first.
- A new start of this machine (4500 of 5105 rows here) rebuilds this machine's rows: 75 -> 68 ms, the rows are new.
- update_buttons with 300 selected still asks bulk_why/cut_why/report_why of each row (7.5 ms): what the buttons
  say ("3 of the 300 selected").
- Activity: the records themselves (54 of the 59 MiB at 20 000 events) are what Details, Export and the jumps show;
  KEEP (20 000) is a user-facing amount.
- The other pages once shown (Hosts, Approvals, Statistics, Monitor, Board, System, Terminals) add no reads, spawns or
  timers per look of the Sessions page; page switching was flat in p1.
