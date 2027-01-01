# Performance + RAM round p1 of 0.2.92: the start (`sandbox-ai claude ...` to the agent's sandbox)

Measured with live_fakes' host (fake Podman; tracer: audit hook on spawns/opens/imports, spy on loads by path,
main-thread `Thread.join` waits, VmRSS at the sandbox's `podman run --pod`), 12 interleaved A/B runs, medians; live on
the Mac (isolated XDG/HOME, CONTAINER_HOST at the machine's API socket, NO_AUTO_BUILD and NO_IMAGE_CHECK set: the
image questions are off there, the rest of the round shows).

## Top costs found

- T1 (time): the main thread waited 65-80 ms per launcher for Podman: `image exists` (begun at validate's start, needed
  ~30 ms later) and then `image inspect` + the build hash of image_refresh (begun only when validate needed it). A
  session's start pays it twice (its terminal's launcher and its supervisor).
- T2 (time): a new session's `podman volume ls` (sessions.new_key, ARTEX's volumes) ran after the checks, serially.
- T3 (spawns): `git config --global --get user.email` twice per start (privacy_context for the proxy files and the
  hooks' rules).
- R1 (RAM): second copies of modules the run has, held for the whole run: sessions.py + liveness.py (starts.py's),
  images.py + doctor.py (image_refresh's), statedirs.py (the daily compaction's), team.py (mcp.py's), lint.py
  (workspace_review's); devices.py loaded by every start without devices. 90 loads by path before the sandbox ran.

## Changed

- launcher_03 prefetch_image_check / refresh_check / image_refresh.look_ahead: both questions begun once the options
  are settled (launch_once, after confirm_shared_wildcards; validate takes them, asked once per start), the refresh's
  row asked ahead, its note and build begun where they were. Main-thread waits 65-80 -> 0 ms; `--no-tmux` start to the
  sandbox 462 -> 388 ms; a session's terminal process to its supervisor 246 -> 224 ms. Same spawns.
- launcher_08 prefetch_new_key + sessions artex_volume_keys (a lock: a call while one asks waits for its answer):
  a new session's volume question asked during its checks (only where the launcher runs as the program).
- launcher_05 privacy_context: the host's values once per start (git spawns 2 -> 1; on the Mac too).
- RAM: starts.py takes the run's sessions.py (starts._sources), image_refresh the run's images.py, the daily compaction
  the run's statedirs.py, mcp.py the run's team.py (_team_source), workspace_review the run's lint.py (_lint_source);
  devices.py only with --device/--gpu. Loads before the sandbox 90 -> 81; VmRSS at the sandbox's run 52.1 -> 49.8 MiB
  (Linux fakes), Mac maxRSS 57.4 -> 55.9 MiB, loads 89 -> 82, stderr identical but for the run id.
- Guards: tests/test_perf_092_start_p1.py (order and thread of the image questions, counts of image/git spawns, one
  copy of each module, no devices.py, <= 84 loads, look_ahead's row used once, the volume question's lock, starts'
  sources); contracts: tests/test_agent_sandbox_contracts_38_perf_092_start.py.

## Left (for p2 or a decision)

- The terminal's launcher of an attached session stays for the whole session (it relays the terminal): ~46 MiB with
  everything validate loaded; an attach-only process holds ~31 MiB. Exec'ing into `attach` after the start would save
  ~15 MiB per attached terminal, but changes the process's end path (main's log lines, signal handlers, remote
  connections it opened): not byte-identical, left.
- The host lookup container (Mac: ~220 ms of ~530 ms before the sandbox) is serial; overlapping it with prepare_home /
  the kits would print their lines (and make a checkpoint) before a refusal of a required name: left.
- run_pod's own `image exists` right before `pod create` (its guard against an implicit pull) kept, though validate
  asked ~0.3 s before.
- image_refresh's build hash (agent_view: ast + tokenize of telemetry_guard.py) costs ~19 ms CPU per launcher, held
  under the GIL even in its thread; a persistent cache keyed by the file's hash would cut it.
- runtime.py's 23 parts (~7.6 MiB in the launcher) and mcp.py (~1.9 MiB, loaded for the exchange folders' clean-up
  of every start) stay: the launcher uses many of their names; splitting is a larger change.
