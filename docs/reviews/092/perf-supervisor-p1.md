# Performance round 0.2.92 - area supervisor, round p1

Measured offline with the real watches (sandbox/agent_sandbox.py's ResourceWatch, monitor.Recorder, approvals.watch,
limits.LimitsWatch, endcause.EndWatch) over a cgroup tree as the kernel shows it (rootless Podman: pod slice, the
container's scope, crun's leaf `container`, limits on scope and leaf) and a /proc of 200 processes of the run and 1000 of
the host; simulated ticks for an hour (ResourceWatch 1800 looks, Recorder 360, approvals 3600, LimitsWatch 720,
EndWatch 1800). Counts through an audit hook (opens, listdirs, renames, spawns) and wrappers (stat, readlink); thread
CPU per tick; tracemalloc over the hour. Interleaved A/B: 10 alternating runs per side, medians. Live on the Mac
(isolated HOME and XDG dirs, CONTAINER_HOST at the machine's socket, SANDBOX_AI_NO_AUTO_BUILD=1, existing image): a
claude session idle for 9 minutes per side, `podman` calls counted by a wrapper on PATH, PID 1 of the sandbox read
with `podman exec` every minute.

## Measured (base)

| watch (interval) | per look | per minute of a run | what costs |
|---|---|---|---|
| memory watch, ResourceWatch (2 s) | 16 cgroup files; every 10 s the comm of each of the run's processes (200) and the status of its supervisor; 0.84 ms | 30 wakeups, 27 ms CPU | pathlib and a file object per process (supervisor_rss) |
| monitor, Recorder (10 s), io.stat there | 27 opens, 3 listdirs, 1 rename; 0.9 ms | 6 wakeups, 5.4 ms | series appends, the live record |
| monitor, Recorder, no io controller (systemd's user services: the rootless default), /proc/PID/io | 227 opens; 4.0 ms | 24 ms | one /proc/PID/io per process through pathlib + a file object + decoding |
| monitor, Bubblewrap without a scope (tree_counters) | 1401 opens (every /proc/*/stat of the host, the tree's again, its io); 20 ms | 134 ms | each tree member's stat read twice, pathlib per file |
| monitor's host series (the lock holder) | 9 opens; 0.6 ms | 3.7 ms | - |
| approvals.watch (1 s; 0.2 s with --ask allow) | 3 stats (+1 read with mode-live.json); 0.1 ms | 60 wakeups, 6 ms | already quiet-folder skipping (0.2.68) |
| usage-limits watch, LimitsWatch (5 s) | lock, read, parse, write and rename of limits.json (36 KB: 4 accounts, 4 h of history); 1.3 ms | 12 rewrites, 16 ms | reset_notes() wrote the store back at every look, also without a file (it made an empty one) |
| EndWatch (2 s), no network helper found (rootful Podman, a network of its own) | listdir /proc + the comm of every host process (1000 opens); 16 ms | 30 looks, 490 ms; 1.8 M opens and 30 s CPU an hour | it looked for the whole run; without a memory watch (no limits) each look also ran `podman ps` + `podman inspect` |
| MemoryGuard in the sandbox's supervisor (30 s) | malloc_trim + /proc/self/status | 2 | - |
| record_oom_kills | one memory.events read at the agent's end | - | - |

RAM over the simulated hour: ResourceWatch, Recorder, LoadWatch, approvals and LimitsWatch hold bounded state (events
capped at 200, spark at 90, history deques by window, seen sets intersected with the folder); tracemalloc growth was
sys.intern's table (once) and the 200 capped events - no leak.

Live on the Mac (base, idle claude session, 9 minutes): the launcher 77.8 MB RSS, flat; 2 `podman` calls a minute
(`podman stats` every 30 s: no cgroup seen from macOS); limits.json in the isolated state dir rewritten every 5 s
(its mtime 3-4 s old at each sample). The sandbox's supervisor (PID 1, 16 threads): RSS 29.5 MB flat (HWM 35.9 MB),
~2200-2300 context switches a minute - three threads at ~5/s (0.2 s polls), the rest 1-4/s; those threads are the
proxy's, the logs' and the network's (other areas), none of this area's (MemoryGuard: 2 a minute).

## Changed

- sandbox/monitor.py: proc_bytes() (os.open/os.read on a text path, as runtime's proc_bytes); descendants() and
  tree_counters() share each stat (descendants(..., stats)); proc_io() and netns_of() without pathlib. A/B medians:
  Recorder with /proc/PID/io 4.03 -> 2.03 ms a look (-50 %), tree_counters 20.2 -> 6.7 ms (-67 %), 1401 -> 1201 opens.
- sandbox/launcher_08_pods_processes_bwrap.py ResourceWatch.supervisor_rss(): comm and status read through
  monitor.proc_bytes. Memory watch 0.84 -> 0.49 ms a look (-41 %), 27 -> 15 ms CPU a minute.
- sandbox/limits.py LimitsWatch.reset_notes(): the store read again only when its stamp changed or the first reset of
  a told window (first_reset_told) has come; written only when one did (as before, under the lock). 1.34 -> 0.012 ms a
  look, 12 rewrites a minute -> 0, no empty store made where there was none. Live on the Mac (same session, this
  branch, 9 minutes): limits.json's inode and mtime the same at every sample (base: rewritten every 5 s); the
  launcher 77.8 -> 77.9 MB, 2 `podman` calls a minute, PID 1 29.5 MB / ~2200 switches a minute - as the base.
- sandbox/endcause.py EndWatch: no helper in HELPER_LOOKS (5) looks with the sandbox's PID - none is looked for any
  more (the helper holds the namespace before the sandbox's first process runs). An hour without a helper: 1.8 M -> 5000
  opens, 29.6 s -> 0.08 s CPU; a helper found is watched as before.
- Guards: tests/test_perf_092_supervisor_p1.py (each stat read once by tree_counters, no file object per process in
  tree_counters/proc_io/supervisor_rss, figures unchanged; the store read once and never written in 120 looks, written
  once at a reset, read again after another writer; no store made; EndWatch stops after HELPER_LOOKS, a helper that
  goes is still told). Six of its seven tests fail on the base.

## Left, and why

- ResourceWatch's 16 cgroup files a look through pathlib (~0.25 ms of 0.49): reading them as text paths would save
  ~3 ms CPU a minute per run - micro, in the code that decides what to end.
- approvals.watch reads mode-live.json each second while it exists (Pentest Mode / a mode set live): skipping the read
  while its stamp is the same saves one small read a second, only in that mode - micro.
- `podman stats` every 30 s on macOS/--podman-url (2 spawns a minute): the only way to see the run's figures there.
- EndWatch and the memory watch spawn `podman ps` + `podman inspect` every 2 s until the agent's container is seen
  (a start's first seconds); EndWatch's locate() keeps doing so if the container is never seen - kept, not seen live.
- With --gpu nvidia a Bubblewrap run without a scope scans /proc twice a look (tree_counters and descendants for
  nvidia-smi's PIDs): rare; sharing the scan would change read()'s shape.
- The sandbox's supervisor's ~37 wakeups a second (0.2 s and 0.5-1 s polls of the proxy, process log, denied and SYN
  watches): those threads belong to the proxy/logging/network areas.
- `stats usage` reading every series file of the window (up to 32 MiB each) and `top`'s 1 s measure: one-shot CLI
  reads, for p2.
