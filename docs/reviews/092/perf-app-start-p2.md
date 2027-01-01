# Performance round 0.2.92 - area app-start, round p2

Measured as p1 did (its harness, copied): the real `sandbox_ai_app.main.main()` offscreen (QT_QPA_PLATFORM=offscreen,
Python 3.12, PySide6 6.12), an isolated HOME/XDG under /root/.cache, intro and tour off; 0 and 3 hosts whose ssh
refuses at once (silent hosts); a podman/ssh stand-in that writes down each call. Counted with an audit hook
(subprocess spawns with their callers' stacks), per-call thread CPU of every background() call and delivery, the
children's CPU, /proc/self/status, cProfile of the GUI thread (start and idle), a timed `re._compile` at import.
Idle: 15 s warm-up, then 180 s. A/B: a copy of work/0.2.92 against this branch.

## Measured (base: what p1 left)

| what | measured | what costs |
|---|---|---|
| idle, 0 hosts | 0.43-0.47 s CPU per minute (app) + 1 command a minute | `sandbox-ai llm limits --json` every 60 s (the header's usage indicator, UsageFeed HEADER_MS): 58 ms CPU, 30 MiB peak each, also with no account (exit 1); the approvals scan every second (user's approvals_interval) ~1 ms + 0.8 ms delivery; the rest spread (safeguards 3 s, heartbeat 5 s, Sessions look, the approvals' hosts list every 5 s 0.4 ms) |
| idle, 3 silent hosts | 45 ssh per 3 min (5 per host per minute) | the Sessions page's bridges box asked each host for its bridges every 30 s with no back-off: 21 of the 45 (15 reads + 6 tries at the shared connection); the approvals watch 15 (its 30 s cap, REMOTE_BACKOFF in pages_01_helpers); the Sessions page's look 6 (its own back-off to 300 s) |
| imports to the first window | ~0.28 s, 344-399 modules | spread; regex compiles at import 43 ms in 281 patterns (decide_field 9 ms the largest); PySide6's enum creation (its own, ~480 classes) |
| window build to the first window | ~0.64 s (profiled) | Expert view 0.28 s (OptionsForm: 184 option rows in all its tabs at once, 0.22 s), the style sheet at the end 0.23-0.33 s (one polish of all widgets, already the cheapest order: built without the sheet, p1 and 0.1.82), Sessions 0.1 s |

## Changed

- sandbox_ai_app/usage_read.py (here): the read of this machine's limits runs in the app's process - sandbox-ai's own
  limits module, limits.show with the arguments the command takes (what `llm limits --json` runs without --poll,
  llm.show_limits), as local_list_json does for `list --json`. 58 ms CPU and a 30 MiB process each minute -> 0.5 ms;
  0 hosts, 180 idle seconds: 5 -> 2 commands (the 2 left are the one-off gc and outdated checks), RSS flat over 600 reads,
  no module more loaded (463 at warm-up both). The answer compared with the command's: no store, an account, the
  usage_limits settings (used, warn 70), a damaged store - the same status, the same JSON but the clock ("now", ages,
  resets_in), nothing on standard error. A poll, another host, a runner of the tests and a module that cannot do it
  (no show, a raise, SystemExit, no output) still run the command.
- sandbox_ai_app/bridges_view.py (BridgesBox.backing_off), ui_sessions.py: a host whose bridges could not be read is
  asked again after HOSTS_EVERY * 2^failures (60, 120, 240, at most HOSTS_BACKOFF 300 s - the Sessions page's own
  REMOTE_BACKOFF), at once when the Sessions page read its sandboxes since it failed (remote_seen), and at once on a
  click (refresh(hosts_now=True): an action on a bridge). 3 silent hosts, 150 idle seconds: bridges' ssh 21 -> 6; all
  ssh of the idle minutes 45 -> 33 (5 -> 3.7 per host per minute), all commands 50 -> 35. A host that answers: every
  30 s as before.

Tests fixed (a race, no behaviour): tests/test_usage_bars_app.py's four Poll now tests wrote the usage_limits setting
after the page's first read had started and relied on the command being slower than the write; they now wait for the
first read (read_done), as tests/test_usage_review_app.py's do. The app's own path (Settings > Usage limits changed)
asks with refresh(user=True), which queues behind a read in flight - unchanged.

Guards: projects/sandbox-ai-app/tests/test_perf_092_app_start_p2.py (no process for the local read, the command's
answer in 4 setups, 60 reads of an hour: no process and no module more; a poll, another host, a test runner and 4
kinds of broken module run the command; the bridges of a silent host: <= 8 reads in 20 minutes instead of 41, a click
asks every host, answering on the Sessions page again: asked at the next read, then every 30 s).

## Left (and why)

- The approvals watch of a silent host (2 ssh a minute each, REMOTE_BACKOFF 30 s): its cap is how late a question of a
  host that comes back is seen - a sandbox may wait on it; a longer back-off would delay the answer. Left as designed.
- The approvals scan every second (the user's approvals_interval, default 1 s): ~1 ms in the thread (net.run_dirs: 4
  realpaths) + 0.8 ms of delivery that already returns at once when nothing changed - ~0.1 s CPU a minute; the
  remaining items are below 10% each.
- The Expert view's OptionsForm builds all 184 rows of all its tabs at start (0.22 s of the 0.64 s window build). A
  tab built when first shown would save most of it, but every caller reads `widgets`/values of all options (the
  command line, presets, the Board's sync, mark_dangerous): a rework, not a round's change - a lead for 0.2.93.
- The pages made in idle time after the first paint (the human's design, not changed): per page, time of the GUI
  thread and RSS as measured (base, 0 sessions): activity 170 ms, credentials 221 ms/1 MiB, files 219 ms/10 MiB,
  images 169 ms/7 MiB, hosts 120 ms/8 MiB, connections 113 ms/4 MiB, kits 111 ms/2 MiB, monitor 64 ms/6 MiB,
  statistics 59 ms/3 MiB, traffic 52 ms, system 48 ms, team 40 ms/3 MiB, help 39 ms, llm 35 ms, mcp 33 ms, prompts
  30 ms, terminals 7 ms - about 1.5 s and 50 MiB in the pages themselves (RSS 230 -> 305-337 MiB overall from the first
  window to the end of the warm-up, the rest the heap and modules that come with them); a page never opened would
  save its share.
- Imports: regex compiles 43 ms spread over 281 patterns; no single module above ~3% of the import time.
- The video offer's lookup at each start (one HTTPS request for the release's headers, in the background) - by design.
