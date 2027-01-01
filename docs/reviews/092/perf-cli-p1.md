# Performance round 0.2.92 - area cli, round p1

Measured in an isolated HOME/XDG under /root/.cache: 56 kept starts (stopped, 2000-line supervisor.logs), a host nas
with a stand-in ssh, a podman stand-in that writes down each call - once answering at once with nothing there, once
taking 50 ms per answer with the 15 agent images present (labels, build hashes). Interleaved A/B runs (base
work/0.2.92 vs this branch, >= 8 alternating runs, median), an audit hook for module execs, spawns, opens, listings;
cProfile; max RSS from wait4.

## Measured (base)

| command | time | max RSS | what costs |
|---|---|---|---|
| `why NAME` / `--json` | 135 ms | 33 MiB | the launcher (agent_sandbox.py + runtime.py, 15 MiB) loaded for its `printable` of the log's last lines |
| `logs NAME --supervisor` | 160 ms | 37 MiB | start_logs worked out every log of the start, the log folder too (sessions.effective: the launcher's parser and project file) for the one row it shows |
| `outdated` (images present, 50 ms Podman) | 1.4 s | 25 MiB | 15 `podman image inspect` one after the other; build_hash parsed telemetry_guard.py (ast + tokenize, 47 KB) once per agent (~15 x 14 ms) |
| `images` (same) | 1.2 s | 22 MiB | the same |
| `doctor` (same) | 1.8 s | 47 MiB | 15 `podman image inspect` one after the other; images.py loaded anew for each image with a build hash; the same telemetry_guard.py parse per agent |
| `list` / `list --json`, `ps`, `why`, `stats`, `top`, `completion`, `__complete`, `session status` | 17-90 ms | 12-22 MiB | nothing above 10% that is ours: launchlog.changed per start ~9% of `list` (already cached per read), stdlib imports |
| `why nas:web --json`, `net show nas:web`, `session status nas:web` | = `hosts run nas -- ...` | +1 MiB | hosts.py loaded twice (on_host, then the `hosts run` script): ~2 ms |
| `stop|attach|resume nas:web` | +10 ms over `hosts run` | +2 MiB | start_named: starts.py's parser built to see that the word is the start's name |
| cli-r1..r3 additions (json_wanted, Written, LastLines, standard_streams, prompts_where_seen) | < 1 us each | - | per write a list of at most 8 lines; nothing grows |
| `logs NAME --follow`, `top --watch` | flat RSS over 50 s | 21 / 13 MiB | no growth |

## Changed

- sandbox/sessions_01_records_launch_reap.py (log_tail, launcher_lines, failure_warnings), sandbox/sessions_02_start_attach_resume_swap.py
  (log_tail): sessions' own `printable` (a test keeps it equal to the launcher's) instead of the launcher's.
  `why NAME`: 135 -> 75 ms, 33 -> 17 MiB (output identical, also with escapes and bidi characters in the log).
- sandbox/logs.py: supervisor_log(entry), start_logs' supervisor row; log_path takes only it for --supervisor.
  `logs NAME --supervisor`: 160 -> 90 ms, 37 -> 22 MiB.
- sandbox/images.py: inspected() asks podman for every listed image at once (8 at a time, the same calls; an
  exception is raised by image_row in the listing's order); agent_spans() reads a Python table file once per process
  (one entry kept), agent_view builds each agent's view from it (204 -> 24 ms for 15 agents, byte-identical).
  `outdated`: 1.4 s -> 0.35 s, `images`: 1.2 s -> 0.24 s.
- sandbox/doctor.py: image_checks()/images_asked() (not a check_: the tests' stand-ins of every check_ stay one row each) - the 15 image label inspects at once (run(noted=False)); a podman
  that did not answer is noted in AGENTS' order (unanswered), so the images after it say "Podman does not answer"
  as before; images_module() loaded once. `doctor`: 1.8 s -> 0.75 s.

Outputs compared byte for byte (worktree paths normalised): outdated, images, doctor, each with --json, with both
podman stand-ins; why/logs with 56 starts. Guards: tests/test_perf_092_cli_p1.py (no launcher for why/logs
--supervisor, telemetry_guard parsed once, image inspects in flight at once with the same rows/checks, the
not-answering order, images.py loaded once, agent_view equal to the former algorithm).

- tests/test_performance_cli.py (test_exit_status_and_errors_are_the_scripts) and tests/test_why_ended.py (r2c5) were
  red on work/0.2.92 already: they expected an empty standard output of a failing `--json` command, which cli r1's
  shared {"ok": false} answer changed. Both now check that answer (standard error and status as before).

## Left (for p2)

- `logs NAME` (summary, --list, --mcp-calls) of a stopped start: its log folder needs its options as the launcher
  reads them (project file): the launcher stays (37 MiB). A recorded log_dir of its last run would avoid it, but
  would change which folder is shown when the project file changed since.
- `stop|attach|resume HOST:NAME`: start_named builds starts.py's parser (~10 ms); a shortcut would change which
  words count as the start's name.
- hosts.py loaded twice for a HOST:NAME command (~2 ms, 1-2 MiB).
- `usage` with nothing running loads the launcher for printable/live_refused (error path only; a running one needs it).
- `doctor`'s other checks run one after the other (podman info, pasta, DNS, artex, orphans' listing); `top` with
  running sandboxes was not measured here (no Podman).
- `login --status` (2030 opens, launcher) - the logins area's.
