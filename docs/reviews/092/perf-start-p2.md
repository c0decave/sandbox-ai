# Performance + RAM round p2 of 0.2.92: the start (`sandbox-ai claude ...` to the agent's sandbox)

After p1 (perf-start-p1.md), never redoing it. Measured with live_fakes' host (fake Podman; tracer: audit hook on
spawns, loads by path, thread starts and joins, stderr lines; VmRSS and the launcher's own CPU at the sandbox's
`podman run --pod`; 10-12 interleaved A/B runs, medians; a host with 40 kept starts, as a user has) and live on the
Mac (isolated HOME and XDG dirs, CONTAINER_HOST at the machine's API socket, SANDBOX_AI_NO_AUTO_BUILD=1 and
SANDBOX_AI_MCP_NO_IMAGE_CHECK=1, the existing localhost/claude-sandbox image, `-- --version`; 10 interleaved runs;
nothing of the user's store touched: `podman ps -a`, pods and volumes the same before and after).

## Top costs found

- T1 (time, Mac): the lookup of the allowed names in Podman's network (one container) ran after the start's checks,
  alone: ~170-190 ms of ~530 ms before the sandbox; validate (podman machine's questions) ran ~110 ms before it.
- T2 (CPU, every launcher - a session's start has two): image_refresh's look at the start's image read the telemetry
  guard's rows per agent (agent_view: ast + tokenize, ~13-17 ms) and loaded doctor.py (10 ms, ~1 MiB) for its
  6-line user-bus test: `row_for` 37 ms CPU, in a thread, under the GIL.
- R1 (RAM + loads, every launcher): the parser of every start loaded eleven agents' modules (hermes with its guard,
  qwen, goose, openhands, nanobot, letta, opencode2, pi, omp, vibe, zcode) only for the help of --AGENT-enable;
  starts.py loaded its own copies of endcause.py, fixes.py and browser.py for a new start's name (read with every
  kept start's entry). 84 loads by path before the sandbox ran (40 kept starts), 50.2 MiB VmRSS there.

## Changed

- launcher_09 lookup_ahead / taken_lookup / settle_lookup (+ lookup_groups, lookup_key): the lookup is begun right
  before validate, in a thread (with a copy of the options), where the start looks the names up itself (Podman, no
  --vpn, no dry run / --fix-plan, not a session's terminal, not root, every name a host name - validate's own pattern:
  nothing is asked of DNS for a name it refuses). Taken at the old place only when the names, Podman's command, the
  network and the image are the same then (else waited for and asked as before); its wait comes after the "looking up
  N allowed host names" line as before; launch waits for one not taken on a refusal, and on Ctrl+C or a signal (the
  start ends now) ends its client and removes its container at once, as resolve_pod_hosts does on the main thread (its
  options' copy has a lookup_run, resolve_pod_hosts runs the client with it and lookup_ahead keeps it) - no lookup
  outlives the start (tests/test_review_092_launcher_r3.py's Ctrl+C test). The MCP servers' look-ahead takes it too.
  Mac: 532 -> 420 ms to the sandbox's run (after all changes 548 -> 441, again later 578 -> 462: -107 to -116 ms, ~20
  %). With the isolated HOME validate asks `podman info` too (no machine config there); with the user's own config
  validate is ~45 ms shorter, the gain ~75 ms. Linux fakes: no change (the fake lookup is ~40 ms); real Podman on
  Linux: its container start overlaps validate likewise.
- images.py build_hash: kept between processes in $XDG_CACHE_HOME/sandbox-ai/build-hashes.json, keyed by the bytes
  of the Containerfile and every file it copies, the agent, images.py's own bytes and the Python (64 kept; a file not
  ours, writable by others, a link or of another shape counts as none; written atomically, 0600; same values for all
  15 agents). images.user_bus is the doctor's test itself (doctor.py not loaded). `row_for` 37 -> 12 ms CPU (hit
  0.2 ms vs 13 ms per hash); `images`, `outdated`, doctor read the hashes too.
- launcher_01 LazyHelpAppend + StartParser: the eleven --AGENT-enable helps are read where shown (same text: `claude
  --help`, `hermes --help`, the refusals compared byte for byte on Python 3.11 and the Mac's 3.15, whose
  add_argument formats helps - StartParser skips that check for these).
- launcher_07 load_starts_module: starts.py takes the run's endcause.py, fixes.py, browser.py (as p1 did sessions.py).
- Loads before the sandbox 84 -> 69 (Mac 82 -> 68); VmRSS at the run 50.2 -> 48.9 MiB (Linux), Mac maxRSS 66.9 ->
  65.9 MiB; the launcher's own CPU to the run unchanged within noise (~360 ms, a loaded machine).
- Guards: tests/test_perf_092_start_p2.py (the lookup's thread begun before check_login's line and its container
  asked once in it; a start refused by validate joins it; an invalid name begins none; no agent module for the
  parser, no copies for starts, no doctor.py; <= 72 loads; the help read only where shown; the build hash kept,
  equal to the one reckoned, changed by a row of its own agent only, bounded, only ours; user_bus = doctor's);
  contracts: tests/test_agent_sandbox_contracts_39_perf_092_start_p2.py.

## Left (with why)

- The attached terminal's launcher (~46 MiB for the session's life): gc + malloc_trim frees 0.5 MiB only (the heap is
  code objects: 24.6 of 30.6 MiB traced); exec'ing into `attach` skips atexit's cleanups (p1's reason) - left.
- runtime.py's parts in the launcher (~7.6 MiB): the launcher names things of 20 of the 24 parts directly (179 names
  in 34 files, one getattr); only parts 6, 7, 10, 11 (~1.7 MiB) are never named, and proving that nothing reaches
  them at load or call time is a static closure over 2.3 MB of code - not for a perf round before a release.
- `pod create` (~35 ms Mac) could overlap the kits and the proxy files (~90 ms): it would make the pod before a
  refusal there - a side effect earlier than now; left.
- nanobot.py is still loaded by record_home_manifest (its settings' path) for every start (37 KB of bytecode).
- --internal-guard / --internal-bootstrap compile every part in the sandbox (~300 ms each): perf-sandbox-p1's reason
  holds (no bytecode may be read there, the image's Python is not the host's).
- run_pod's own `image exists` before `pod create` (p1: its guard against an implicit pull) kept.
