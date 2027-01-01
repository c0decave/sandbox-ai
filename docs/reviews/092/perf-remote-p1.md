# Performance round 0.2.92 - area remote, round p1

Measured in an isolated HOME/XDG under /root/.cache: a local user and three hosts (nas, ct1, ct2: live_fakes users,
each with its own sandbox-ai and fakes) behind a stand-in ssh that plays OpenSSH's multiplexing - a master
(ControlMaster=yes, its socket made), `-O check|stop|exit` answered locally, a session through a live master
1 round trip, a connection of its own 6 round trips (TCP, key exchange, login, channel, exec) - with a round trip of
100 ms; the remote command runs as that host's user. Each call logged (kind, begin, end, bytes of the command line
and of the answer). Interleaved A/B (base work/0.2.92 vs this branch, 10 alternating runs, median), "cold" (no master)
and "warm" (masters alive from the run before). In-process: hosts.run as the web interface calls it, with an audit
hook for spawns and opens. Live: the user's Mac over the LAN with real OpenSSH (an isolated sandbox-ai copy and XDG
folders there, removed afterwards).

## Measured (base)

| what | cost | what costs |
|---|---|---|
| `why --hosts`, 3 hosts | 2.8 s cold, 0.93 s warm | the hosts asked one after another (each master start, each session waited for the one before) |
| `update --all --hosts --dry-run`, 3 hosts | 4.0 s cold, 2.2 s warm | the hosts' own plans asked one after another, and only after this machine's plan was read |
| `outdated --hosts`, 3 hosts | 3.1 s | one after another, each on a connection of its own (run_lines: a stream) |
| hosts.run (web: every read of a host; llm tunnel's look at its run every 15 s; hosts list's update check) | 2 ssh per command: `-O check`, then the session; ~6 ms of this process's CPU | the master asked before every command, also one that carried the command before it a moment ago |
| `hosts run nas -- CMD`, HOST:NAME commands | 1 connection of its own each (6 round trips: 0.6 s of 0.8 s) | `hosts run` never uses the shared connection (a terminal must not; without one it is the same command line) |
| `hosts list --refresh`, 3 hosts | 1.5 s; 12 ssh (3 masters, 3 checks, 6 sessions) | already side by side (0.2.91 round), version and probe beside each other |
| `hosts test nas` | 2.4 s | version, then doctor (the doctor needs the version's answer) |
| bytes sent per command | ~1.2 KB command line (neutral_command: PATH_HEAD + \0NNN escapes), the probe ~5.9 KB per host every 10 min | nothing worth a change next to a round trip |
| RAM | `hosts run` 19.6 MiB, `hosts list --refresh` 20.4, `why --hosts` 22.7, `outdated --hosts` 25.7, `update --all --hosts --dry-run` 42 (VmHWM of the command itself); 450 hosts.run in one process: +0.4 MiB once (pathlib's interned names), no growth | `update --all`'s 42 MiB is this machine's plan (update_all, the launcher's image reads), not the hosts' part |

## Changed

- sandbox/why.py other_hosts(): the hosts asked side by side (at most 8), the answer in the list's order as before.
  3 hosts: cold 2.77 -> 1.02 s, warm 0.93 -> 0.42 s (A/B, 10 runs each). Same JSON and text.
- sandbox/update_all.py make_plan(): the hosts' `update --all --dry-run --json` asked side by side and beside this
  machine's own plan (host_plans, own_plan); the rows in the same order, the same notes. 3 hosts: cold 4.03 -> 2.36 s,
  warm 2.24 -> 1.94 s. The update itself (step 4) stays one host after another (its progress lines, its questions).
- sandbox/outdated.py on_hosts(): the listing's hosts asked side by side; the first host's lines said as they come,
  each other host's (kept meanwhile) once the ones before it are said - the same lines in the same order; a too old
  sandbox-ai's update question only from the command's own thread (on_host(first=...)); Ctrl+C ends every host's
  command (each runs in a session of its own, which the terminal's Ctrl+C does not reach). 3 hosts: 3.10 -> 2.35 s
  here (the three hosts' sandbox-ai run on this one machine and slow each other: on three machines the gain is larger;
  each host's session alone 1.0 s -> all three 1.4 s). `outdated --update --hosts` stays one after another.
- sandbox/hosts.py run(): a shared connection that carried a command of this process less than MASTER_TRUSTED (30 s,
  as the app's backend) ago is used without `ssh -O check` (master_carried / note_carried; forgotten on a failure,
  "Control socket connect(" in ssh's words, stop_master; its socket gone: started again). A dead master is still left
  for a connection of its own as before. In process: 2 -> 1 ssh per command, own CPU 6.5 -> 3.9 ms per command. Live
  on the Mac (real OpenSSH, 8 commands): 16 -> 9 ssh processes, 77 -> 67 ms per command (median, both runs).
- tests/test_hosts.py, tests/test_perf_091_remote.py: their exact ssh sequences lose the `-O check` that is no longer
  made (the dead-master test: the same stop and retry; the 0.2.91 guards: 5 -> 4 calls per host, still one login).
- Guards: tests/test_perf_092_remote_p1.py (a master trusted for 5 commands: 1 ssh each; too old, socket gone, a
  failed command, stop_master, multiplexing off: asked as before; why --hosts, update --all's plans and outdated
  --hosts meet at a barrier - side by side - and keep their order; outdated's lines in host order, its question in
  the main thread; Ctrl+C ends the other hosts' commands; an e2e of outdated --hosts --json with two routed hosts).
  They fail on the base (4 failed, 4 errors).

## Left, and why

- `hosts run` (and so every HOST:NAME command) through the shared connection: 0.6 -> 0.1 s per command with a live
  master. A terminal never uses it (the rule since multiplexing came, 2026-11-08: a dead master would end it), and without a terminal the output goes
  straight through, so a master that refuses the session (mux_refused) could not be told from the command's own 255
  and retried as hosts.run does - a command may then fail where it ran before. The app and the web build their own
  ssh command lines with the shared connection already; scripts are left as they are.
- `outdated --hosts` through the shared connection: run_lines is a connection of its own on purpose (a stream of
  hours: a start that builds); side by side gives most of the gain.
- `update --all --hosts` step 4 (the hosts' own updates) and `outdated --update --hosts`: kept one after another -
  their progress lines would interleave or wait for hours, and they may ask.
- `hosts test`: the doctor waits for the version's answer by design.
- hosts.json read twice per hosts.run (run and argv): < 0.1 ms. The neutral_command encoding (~4x the script's
  size): bytes, not round trips.
- The app's polls: already one ssh per command (its backend's MASTER_TRUSTED, its own argv) - nothing of this area
  left there; which pages poll how often is the app pages' round.
