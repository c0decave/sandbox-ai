# Performance round 0.2.92 - area supervisor, round p2

p1 (perf-supervisor-p1.md) cut the running watches (monitor, memory watch, limits, end watch). p2 went after what it
left for later - `stats usage` and `top` - and the root-code leads of app-start p1: the states file locked and read for
each session of a listing, the states file written per new session, every process's cmdline read per look; and the
code this gate's reviews added to the area (CPU count, `limits --keep`, phone at 95 %).

Measured offline: fixtures under /root/.cache (isolated HOME and XDG dirs), an audit hook counting opens, renames and
spawns, cProfile, tracemalloc, `ru_maxrss`; interleaved A/B (5-10 alternating runs, medians) against a copy of
work/0.2.92 (572cb9051). A full test run and other agents ran beside it: CPU times are noisy, counts are not.

## Measured (base)

| what | size | cost | what costs |
|---|---|---|---|
| `stats usage --since 7d --json --series` (the app's System monitor asks it again every minute) | 8 runs of a week + 30 short, a host series (64 MiB of series) | 2.9-3.0 s CPU, 102 MiB max RSS, tracemalloc peak 98 MiB | clean_record() per line (a Python loop over its 34 keys with number()/measured(): 58 % of the profile), json.loads, summarise/detail; json.loads makes each line's own 34 key strings (~1.9 KB per sample); usage() held a run's samples while the next run was read (two runs at once) |
| the same, `--since 24h` | raw tier | 0.6 s, 40 MiB | as above |
| a listing of the sessions (sessions.rows(): the app's Sessions page every few seconds, `session list`), 100 stopped sessions | | 11 ms a look, 500 opens: 200 of session.json, 200 of launcher.states.json (+ its lock) | changed() locked and read the states file for each session to find the same state (38 % of a look), each record read twice (prune's look and the row), states_path() through pathlib per call (12 %) |
| the same, 1000 sessions | | 144-149 ms a look, 5000 opens | as above, superlinear (the states dict copied per call) |
| `sandbox-ai session list`, 100 sessions (a process each) | | 557 opens | as above |
| the first listing of 100 (1000) new sessions | | 40 (600) ms, 100 (1000) rewrites of launcher.states.json | one write per new state (O(n^2) JSON), once per state change |
| app: launcher_processes() (every look of the Sessions page) | 130 processes | 1.3 ms a look | pathlib stat/read and the split and decoding of every process's arguments |
| `top` | | 1 s measure of runs without a fresh record, 0.5 s for the host without its series | by design (rates need two looks) |
| this gate's additions: CPU count (cpu_count.py), `limits --keep`, phone only at 95 % | | no per-tick read, spawn or thread: written once at a start / a `limits` call, the 95 % warning once per episode | - |

## Changed

- sandbox/monitor.py clean_record(): a record of numbers only (a sample, a rollup: nearly every line) checked at C
  speed (plain_numbers: types, key lengths, min/max/sum bound every value, no nan, the positive keys) and kept whole -
  the same dict the loop made; anything else goes through the loop as before. number() takes an exact int or float
  first. A file's samples share one copy of each key name (read_series passes a dict per file). usage() lets a run's
  samples go before the next run is read. `stats usage --since 7d --json --series`: 2.9-3.0 -> 2.0 s CPU,
  102 -> 46 MiB max RSS (tracemalloc peak 98 -> 49 MiB); 24 h: 0.6 -> 0.48 s, 40 -> 30 MiB. Output byte-identical
  (md5 of --json for 1h, 24h, 7d, 30d the same).
- sandbox/launchlog.py changed()/state(): a state that stays the same is answered from this process' last reading of
  launcher.states.json while the file is the one read - its stamp (device, inode, size, mtime_ns, ctime_ns from
  fstat of the file read) unchanged; a file modified within STAMP_SLACK (2 s: FAT/HFS+ timestamp granularity) of its
  reading is never trusted, nor one just written by this process. A change, another process' write or a rewrite in
  place goes the locked way as before. states_path() made once per XDG_STATE_HOME/HOME.
- sandbox/sessions_03 listing() + sessions_01 prune(data=): each session's record read once per look (prune's first,
  unlocked look gets it; what it removes is read again under the lock, as before; an id or record load() refuses is
  refused). Listing of 100 sessions: 11 -> 5.5 ms a look, 500 -> 200 opens (0 of the states file); 1000 sessions:
  144-149 -> 58 ms, 5000 -> 2000 opens; `session list` 557 -> 257 opens.
- projects/sandbox-ai-app backend_05 launcher_processes(): text paths, and only a process whose arguments hold
  `agent_sandbox.py` is split and decoded. 1.3 -> 0.47 ms a look at 130 processes; the same launchers found.
- Guards: tests/test_perf_092_supervisor_p2.py (no open of the states file in three looks of 50 states; another
  process' change, a same-size rewrite with its mtime put back and a removed file seen at once; a file modified just
  before its reading read again; each record opened once per listing; prune(data=) refuses what load() refuses;
  clean_record equal to the loop for nan, inf, -0.0, bools, big ints, long and non-text keys, > 80 keys, texts;
  one key object per name in a file's samples; a run's samples let go before the next run is read);
  projects/sandbox-ai-app/tests/test_perf_092_supervisor_p2.py (only launchers' arguments split, no pathlib read).

## Left, and why

- The first listing of many new sessions still writes launcher.states.json once per new state (1000 new: ~0.6 s,
  once): a write per change is what keeps two processes from both saying it; deferring it would say some lines twice.
  It happens once per state change, not per look.
- json.loads per line (~0.6 s of the 7 d window's 2.0 s): one parse of the joined lines is ~35 % faster but a damaged
  line (the log folder is the sandbox's) could shift what the others parse into; kept.
- detail()/summarise() of `--series` (~0.6 s together): per-sample loops over their keys; precomputing the peak names
  gained ~10 % of detail() (2 % overall) - micro, reverted.
- `top`'s 1 s (and the host's 0.5 s) measure without a fresh record: two looks make a rate.
- The memory watch's 16 cgroup files through pathlib, approvals' mode-live.json read: micro (p1).
- launcher_processes still stats and reads every process (a process may exec into a launcher: no cache by PID).
