# Performance round 0.2.92 - area app-start, round p1

Measured with the real `sandbox_ai_app.main.main()` offscreen (QT_QPA_PLATFORM=offscreen, the app test env: Python
3.12, PySide6 6.12), in an isolated HOME/XDG under /root/.cache with intro and tour off; 0, 10 and 100 kept (stopped)
sessions; 0, 1 and 3 hosts whose ssh refuses at once (silent hosts); a podman stand-in that writes down each call.
Counted with an audit hook (subprocess spawns, file opens), an application event filter (timer wakeups, paints),
per-call thread CPU of every background() call and of the GUI thread's deliveries, a sampling of the GUI thread's
stack, tracemalloc, /proc/self/smaps_rollup, `-X importtime`; interleaved A/B runs against a copy of work/0.2.92.
An idle hour was simulated with the window's periodic timers sped up 40x (3590 approvals scans, 300 Sessions reads).

## Measured (base)

| what | measured | what costs |
|---|---|---|
| launch to the first window (event loop's first turn) | 1.1-1.5 s, 215 MiB RSS (130 MiB anonymous) | imports 0.4 s (ui_window 200 ms, 399 modules), the window 0.7 s (Expert view's 184 option rows 0.29 s, the style sheet 0.37 s): spread, nothing above 10% that is not the window itself |
| the pages made after the first paint (17, in idle time) | +1.7 s of the GUI thread in seconds 2-5, 215 -> 306 MiB | Qt widget creation (addWidget, setWidget, tables), the pages' modules (code objects: 53 MiB of the heap are bytecode) - by design since 0.1.82 (see Left) |
| commands the app starts in its first 20 s | 9 (1.1-1.35 s CPU), 16 Podman calls | **`update mode --json` (the update check's read) taken for a command that changes images** (image_changes: every `update ...`): the Board read its images and asked the launcher again (a 2nd dry run, 0.24 s CPU, 44 MiB), the outdated check ran at once (instead of after 180 s; its 6-hour rule skipped), Podman was asked about each agent's image. Also at every later read of the update mode (Settings > Updates, a host's mode, a due check) |
| one look of the Sessions page (instances()), 100 stopped sessions | 27-29 ms, 1100 opens (500 of session.json) | each record read 5 times: listing and prune (sandbox-ai), session_ids, session_exit, foreground_start (the app) |
| idle, 0 sessions, 0 hosts | 0.6-0.75 s CPU per minute (GUI thread 0.4 s), ~190 Python timer wakeups/min, 1 command/min | approvals scan every second (the user's approvals_interval) 1.5 ms + 1 ms delivery, safeguards every 3 s, heartbeat every 5 s, `llm limits --json` every 60 s (0.07 s, 23 MiB), garbage collection negligible |
| idle, 100 sessions | +0.25 s CPU per minute | the Sessions page's look (backed off to ~5 per minute while nothing changes) |
| idle, 1-3 silent hosts | ~4-6 ssh per host per minute | approvals watch, starts' watch, bridges, the shared connection - each backed off (15, 24, 35 s ...) |
| RSS over 5 idle minutes / a simulated hour | 306 -> 310 MiB, Python objects flat (108-113k), widgets flat (5416), threads 3-7 | no growth |
| German vs English | +0.2 s, +3 MiB | in the noise |
| this gate's additions (row_work holds, own_refusal, Ctrl+Q's shortcut per page, kept tabs of silent hosts) | < 1 us per call | a dict per row in work; no new reads, spawns or threads |

## Changed

- sandbox_ai_app/image_changes.py: `update mode ...` (a read, or setting the mode) is no change of images; `update`,
  `--apply`, `--install`, `--rollback`, `--all` still are. Start (10 sessions): 9 -> 7 commands, 16 -> 0 Podman calls,
  2 -> 1 dry run of the Board, the outdated check at 180 s as designed; CPU of the commands started 1.08/1.35/1.30 ->
  0.75/0.92/0.85 s (3 interleaved pairs); 3 silent hosts: 49 -> 33 stand-in calls, 24 -> 22 commands.
- sandbox_ai_app/backend_01_core.py: instances() keeps what session_ids read in this look (LOOK.records, this thread
  only, never an earlier look's); session_exit, foreground_start and an orphaned one's keep take it (session_record:
  the same ValueError for a damaged record as sessions.load). 100 sessions: 500 -> 300 reads of session.json per look,
  1100 -> 900 opens, 27-29 -> 22-23 ms (median of 7, 2 interleaved pairs). Rows compared field by field against every
  record read again.

Guards: projects/sandbox-ai-app/tests/test_perf_092_app_start_p1.py (which `update` words change images, also on a
host; no follower hears the update mode's read; at most 3 reads of a record per look; the same rows as with every
record read again, the foreground and exit status of a record, a damaged one; an earlier look's records never taken).

## Left (for p2)

- The pages made in idle time after the first paint (BUILD_ORDER, since 0.1.82): ~90 MiB RSS (215 -> 306) and ~1.7 s
  of the GUI thread at every start, also for pages never opened. Made when first shown instead, a page would take its
  30-190 ms then (and the header's usage limits need the System monitor's feed); a design decision for the human, not
  changed here.
- `sandbox-ai llm limits --json` every minute (the System monitor's usage feed, the header's indicator): a Python start
  (0.07 s, 23 MiB) each minute, also with no account; it exits 1 then. Backing off would delay a new account's limits.
- launchlog.changed (sandbox-ai's status of each session: lock and read of launcher.states.json, twice per session per
  look - listing and prune): ~0.1 ms each, the CLI's code; a stat before the read would spare the read.
- launcher_processes reads every process's /proc/N/cmdline per look (~5 looks a minute): 500 processes = 2500 reads a
  minute on a desktop.
- The first listing of 100 new sessions writes launcher.states.json once per session (O(n^2) JSON) - once per new
  state, the CLI's code.
