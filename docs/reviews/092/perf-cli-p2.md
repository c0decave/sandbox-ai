# Performance round 0.2.92 - area cli, round p2

After p1 (docs/reviews/092/perf-cli-p1.md; nothing of it redone). Measured in an isolated HOME/XDG under /root/.cache:
56 kept starts (stopped, 2000-line supervisor.logs), a host nas behind a stand-in ssh, three Podman stand-ins that
write down each call - one answering at once, one taking 50 ms an answer and 0.4 s for a `podman run` (images present,
the lookup container answering), one the same without any agent image. Interleaved A/B runs against an untouched
copy of work/0.2.92 (>= 8 alternating runs, median); an audit hook for module execs, spawns, opens, listings; cProfile;
max RSS from getrusage.

## Measured (base)

| command | time | max RSS | what costs |
|---|---|---|---|
| `doctor` (no images, 50 ms Podman) | 1.31 s | 46 MiB | check_dns: 15 `podman image exists` one after the other (805 ms) - image_checks had just asked every image |
| `doctor` (images, 50 ms Podman, 0.4 s run) | 0.96 s | 46 MiB | check_dns' lookup container (474 ms) while nothing else runs; the checks after it ~250 ms |
| `doctor` (fast Podman) | 190 ms | 46-47 MiB | mcp.py loaded 4 times (each MCP check: load_mcp_module + server_list, team.py with it): 3 x 1.5 MiB, ~25 ms |
| `session status NAME` (`--json`) | 51-54 ms | 22-23 MiB | the session parser built every subcommand: session_state.py (tarfile, gzip), session_inspect, session_parts, session_new, transfer_canary/progress - 14 modules |
| `resume nas:web` | 99 ms | 35 MiB | start_named -> launcher_long_forms loaded the launcher (agent_sandbox + runtime, 61 modules) with no short option to rewrite |
| `stop|attach nas:web` | +3-8 ms over `why nas:web` | +1 MiB | starts.py's parser (3 ms built, 8 ms the first time) |
| `why nas:web` and the other HOST:NAME commands | 45-55 ms | 21 MiB | hosts.py loaded twice (~5 ms, 0.7 MiB) |
| `logs NAME` (stopped start) | 124 ms | 38 MiB | the launcher for its options (as p1 said), report.start_entries 44 ms (all 56 starts to find one), sessions.py and net.py loaded twice (~1 MiB) |
| `list`, `ps`, `--json` | 55-60 ms | 19 MiB | per start: launchlog.changed (lock + read of launcher.states.json, ~5% real), exit.json twice, liveness, paused - spread thin, none >= 10% |
| `outdated`, `images` (fast Podman) | 75-90 ms | 21-24 MiB | images.user_bus loads doctor.py (5 ms, 1 MiB); launchlog.redact's patterns (12 ms, the redaction of a logged line) |
| `why NAME` | 71 ms | 22 MiB | starts.entries of all starts (find needs every entry: a name must be unique) |
| `stats usage --json --series --by run` (the app's poll), `stats`, `__complete`, `completion` | 20-31 ms | 17 MiB | nothing that is ours |
| `top` | 540 ms | 17 MiB | its own 0.5 s CPU sample (by design) |
| `list --json --watch` (10 s) | - | 23 MiB | 3 full listings, stamps every 0.25 s (tuned in an earlier round), no growth |

## Changed

- sandbox/doctor.py: image_checks(podman_url, seen) notes the agents whose image Podman has (only when the inspects
  were asked of the same Podman check_dns asks - not SUDO_USER's store); check_dns(images=...) takes them instead of
  15 `podman image exists`. dns_ahead(): with the images known, check_dns runs in a thread of its own while the
  checks after it run, its row at its place (checks() asks each callable row at the end); a stand-in check_dns, or
  images unknown, runs as before. checks() -> all_checks() inside a run scope: mcp_listed() loads mcp.py and its
  server_list() once for the four MCP checks (an error of either said by each as before; called alone, each asks anew).
  `doctor`: no images 1.31 -> 0.49 s, images 0.96 -> 0.78 s; 46-47 -> 42-43 MiB; spawns 21 -> 20 (fast Podman).
- sandbox/sessions_03_stop_delete_list_transfer_cli.py: cli_parser(argv) - with a PLAIN_COMMANDS word first
  (list, attach, pause, resume, stop, delete, status, plan, options) only this file's parsers are made.
  `session status NAME --json`: 53.5 -> 39.5 ms, 22 -> 18 MiB (55 -> 41 modules); text form 51 -> 41 ms, 23 -> 18 MiB.
- sandbox/starts_02_packs_list_commands.py: launcher_long_forms loads the launcher only for a short option resume has
  not. `resume nas:web`: 99 -> 56 ms, 35 -> 22 MiB (111 -> 50 modules); a local resume loads it anyway.

Outputs compared byte for byte (paths normalised): `doctor`, `--json`, `--plain` with the three Podman stand-ins
(also the DNS "ok" path); 19 forms of `session ...` (status, --help, errors, unknown and near-miss words, -V, copy,
memory); the remote command line of `resume nas:web [-me 4g|--fix-plan]`. Guards: tests/test_perf_092_cli_p2.py (44
tests: what `session status` and `resume nas:web` load, every plain session argv read as by the whole parser, the long
forms equal to the former algorithm, the images image_checks notes and not under sudo, check_dns' row equal with no
image exists asked, dns_ahead in a thread with its row in place and its error raised, one MCP listing per run).

## Left

- `logs NAME` (summary, --list, --mcp-calls) of a stopped start: the launcher stays (its options and project file
  decide the log folder, see p1); report.start_entries lists every start because find_entry needs a name to be unique.
  Sharing starts' sessions.py/net.py with activity.py saved ~1 MiB, no time: not done.
- doctor: the artex image inspect (one podman call, ~7-9% of a real run) could join the image batch, but p1's guard
  counts that batch's calls exactly; `podman info`, pasta and init stay one after the other (each needs the one
  before: whether Podman answers). once_per_run inside doctor's launcher saved 3 MiB / 10 ms but also changes start
  behaviour (RUN_MODULES gates detaching): not done.
- `stop|attach HOST:NAME`' starts parser (3-8 ms) and hosts.py's second load (~5 ms) against an ssh round trip: below 10%.
- `list`'s per-start launchlog.changed (~5% real), exit.json read twice: below 10%.
- launchlog.redact's pattern compile (12 ms the first logged line of a process): the redaction is a guard, kept.
