# Performance round 0.2.92 - area web, round p2

After p1 (merged: unchanged polls write nothing, a background tab reads no safeguards). Measured in an isolated
HOME/XDG under /root/.cache: the service (`webui.serve`) with a stand-in runner answering 1500 starts on one host,
driven by the sandbox's Chromium over CDP (a node client: Performance metrics, the CPU profiler, Memory.getDOMCounters,
Runtime.getHeapUsage, screenshots); the polled commands' CPU from getrusage of their processes (10 alternating runs,
median). The base and the change were served side by side (two services, the same answers) for the screenshots.

## Measured (base = work/0.2.92 with p1)

| what | cost | what costs |
|---|---|---|
| Sessions page, 1500 starts: first draw | 2.6-2.9 s to the first frame (A/B, 5 alternating visits each; task time 3.3-4.9 s) | 187k nodes, 30k listeners: 24 buttons per row (13 with an SVG icon), 64-96 elements in each row's actions cell. CPU profile: script ~500 ms, the rest style/layout/paint. Forced style+layout of the table alone: 1000 ms; without the action buttons 330 ms |
| Sessions page, 1500 starts: scrolling | 276-290 ms per screen (40 steps of 600 px) | painting the full table |
| Sessions page, 1500 starts: renderer memory | 187k DOM nodes, 30k listeners, JS heap 8.3 MiB | the same buttons |
| Other pages, 1500 starts | Terminals 50 ms, Activity 80 ms, Approvals 30 ms, Hosts 10 ms | - |
| Polled commands, this machine (CPU each) | `approvals list --json` 40 ms, `list --json` 44 ms, `safeguards` 37 ms; `--version` 21 ms | the interpreter's start (~21 ms) and the command's own imports |
| A Sessions visit's form lists (CPU each) | presets 50, categories 41, vpn 51, llm list 45, llm recommend 64, mcp list 60, models 42, schedule list 44 ms | asked side by side (Promise.all), ~400 ms CPU per visit |
| ARTEX console proxy (this gate's r1-r3 additions) | a Timer thread and a semaphore per connection | per connection, not per request; nothing measurable |

## Changed

- sandbox/web/app.js startRow()/updateStartRows(): a row's buttons are made when the row comes within 1500 px of the
  view (an IntersectionObserver on the page's main, which scrolls); the first 60 rows of each listing get theirs at
  once, so the view is never drawn without them and the columns take the same widths. A row's buttons needed at once
  (an orphan's toast presses its Stop or Resume) are made then (fillRow); a row filled while its host does not answer
  gets its buttons switched off as markRowStale does; rows that go are no longer watched, and a new visit disconnects
  the last visit's observer. Without IntersectionObserver every row is filled at once, as before.
  Sessions page, 1500 starts: first draw 2.6-2.9 s -> 0.95-1.24 s (median 2.81 -> 1.08 s; task time 3.3-4.9 -> 1.2-1.4 s);
  187k -> 52k nodes, 30k -> 2.4k listeners, JS heap 8.3 -> 5.6 MiB; scrolling 276-290 -> 95-101 ms per screen (rows
  filled on the way included). Screenshots of the base and of the change (top, and scrolled to 30 %) are byte-identical;
  scroll height (824892 px) and column widths are the same. Each poll unchanged (p1's guard: nothing written).
- Guard: tests/test_perf_092_web_p2.py (200 starts: 60 rows filled, 140 watched by one observer rooted at main; a row
  brought near is filled and no longer watched; an unchanged poll fills or watches nothing anew; rows that go are
  unwatched; a row filled while its host is stale has its buttons off; a new visit disconnects the old observer; without
  an observer every row is filled; an orphan's toast presses the Stop of a row far from the view). The lazy guards fail
  on the base.

## Left, and why

- The rest of the first draw (1.0 s for 1500 starts, 52k nodes): the browser's auto table layout of 2616 rows whose
  text columns are squeezed by the actions column (`white-space: nowrap`, 1612 px for 24 buttons) into rows up to
  500 px tall. Changing that is a change of the table's look (table-layout, the row's buttons in a menu), not ours.
- A jump far into the table (dragging the scrollbar, Ctrl-End) shows the rows there one frame without their buttons
  (the observer's answer comes after the frame); a scroll by wheel or keys stays inside the 1500 px margin. A screen
  reader that walks the table without scrolling it finds the buttons of far rows only once they are near the view.
- Answering polls in the service's process instead of spawning `sandbox-ai` (approvals list 40 ms CPU, list 44 ms,
  12 each a minute per open tab): the commands' modules are written for one short process - they keep what they read
  for the process's life (this gate's rounds added more of that, e.g. mcp list's catalog and state folder read once),
  which would go stale in a service that runs for days; after `sandbox-ai update` a running service would answer with the old code while every spawned
  command runs the new; and a command's own launcher.log line, its debug notes (X-Debug) and its refusal words come
  from main.py's dispatch. Not byte-identical without re-implementing that dispatch - kept.
- The 9 lists a Sessions visit asks for (~400 ms CPU, side by side): as p1 - reusing them across visits shows stale
  lists; the cost is per visit, not per poll.
- The polled commands' own cost over the interpreter (approvals list 19 ms, list 23 ms, safeguards 16 ms): their
  imports and reads are the CLI's and the approvals' code (other areas' rounds).
- ARTEX console proxy: one TLS handshake and three threads per connection (`Connection: close` upstream); nothing
  above 10 % of a console page's load without changing how connections are kept.
