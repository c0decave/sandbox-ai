# Storage: overview, cleanup, idle sessions, disk watch (design, 2026-12-30)

## Intent
The user's machines fill up: one host measured 108 GiB of sandbox-ai data (`gc --usage`), 84 GiB of it Podman
images, 9.1 GiB in 59 kept starts, 6.1 GiB data, 4.6 GiB checkpoints, 2.9 GiB logs - and a disk at 99 %. They want
(user's words, 2026-12-29/30): a regular cleanup system; an overview "z.b. unter Statistiken" of how much space is
used and what can be freed; options to keep what matters (pack sessions/images, export data, then delete images);
all of it usable in the app; idle sessions shown ("welche session seit 7 tagen läuft und in ihr nichts passiert
ist"); per session which containers and data it binds, to explore where the space really goes; a watch when the disk
is nearly full that finds where space can be gained; remote hosts supported.

**The rule above all (user):** "wenn in der session was lief duerfen wir die daten nicht verlieren, wenn es nur podman
images sind OK, aber datenverlust was generiert wurde darf nicht passieren."

## Goals
1. One storage model, extended from what exists (`statedirs.usage`, `gc --usage/--report/--check --json`), read by
   CLI, app and web, for this machine and every host of `sandbox-ai hosts`.
2. Per-start bindings: for every start (kept or running) what it holds - its image (+ variant, `:previous`), its
   volumes (ARTEX, Strix images, the kept data of services such as `--service postgres:keep=yes` - Podman volumes
   `sandbox-ai-svc-KEY_NAME-N`, label `sandbox-ai.service-volume`, generated data: click only -, others by label), its HOME by kind (caches, toolchains, agent state/transcripts,
   build output, other work), its packed archive, its project's checkpoints and logs, its MCP servers. Shared things
   (an image several starts use, a project's checkpoints) counted once, with who uses them.
3. Idle sessions: a running or paused session with no activity for N days (default 7) is marked "idle since ..."
   on the Sessions page (app, web, `list`), and listed under Statistics. Activity = the newest of: an LLM request
   (llm-traffic), terminal input, a workspace file change (files.jsonl), a proxy connection, an agent/tool event
   (activity.jsonl). Idle sessions are only marked; Pause, Stop, Stop-and-pack are offered on the row.
4. Disk watch: every ~15 min (and at each start, cheaply) the free space of the file systems holding the state
   dir, the data dir and Podman's graphroot, per host. Below a threshold (default: < 10 % or < 10 GiB free; critical
   < 2 GiB) a notice with the computed plan ("nas: 4 GB free - 23 GB can be freed: unnamed images 6, unused images
   12, caches of stopped sessions 5") and a "Free space…" action that opens the plan with checkboxes. Critical =
   error first. A start that lacks space is offered the plan in place (no dead end).
5. Regular cleanup on a timer independent of the app (systemd user timer on Linux, launchd agent on macOS; set up by
   the installer/doctor, offered where missing; remote hosts the same), daily, doing only the automatic class below.
6. Image archive on the same disk: `podman save` of an image | zstd into the data dir, verified (load into a temp
   name or checksum of the saved layers) before the image is removed; a start that needs it loads it back in place
   (offered, then done). Sessions: the existing `gc --pack` (verified, lossless) for stopped kept starts.
7. App: Statistics page gets a Storage part (host chooser): totals by category, the disk's free space, a drill-down
   tree total > category > start/image > folder, sizes, shared-by, idle mark, and on each row its actions (pack,
   archive image, remove image, empty caches ... - each the exact `gc`/`images` command, asked first where it
   touches data). Reuse storage_view.py (Optimize…/Storage…) and storage_hosts.py (background check of hosts)
   rather than a second implementation. Web: the same in a Storage card.

## Classes of action (binding)
- **Automatic** (timer, disk watch, no question): only lossless or rebuildable things - images without a name;
  `:previous` older than 14 days; images no kept start uses (rebuilt when needed); compressing logs of ended runs;
  splitting large shared logs (existing); packing stopped kept starts' HOMEs unused for N days (lossless, verified,
  unpacked on resume).
- **Only on a click / --yes**: everything a session generated or holds - HOMEs, workspaces, checkpoints,
  transcripts, ARTEX data, volumes; also caches, build output, toolchains, models inside HOMEs (careful: they were
  produced in a session); stopping/pausing sessions; removing images of kept starts.
- **Deleting generated data** only after an export/pack of it exists and was read back and compared.
- Running starts are never touched except by the user's click (existing QUIET/lock rules stay).
- **Every packing has its unpacking (user, 2026-12-30: "wenn wir sachen gepackt haben z.b. transcripts auch in der
  lage sein, wenn die session wieder reaktiviert wird, diese zu entpacken").** Whatever is packed - a whole HOME
  (`gc --pack`), compressed transcripts (`--compact-transcripts`, every agent: Claude, Codex, Pi, and the others
  that keep conversations), an archived image, a compressed log - is restored by itself, in place and before the
  agent needs it, whenever the session is reactivated: resume, restart, attach to a paused one, `session copy/move/
  duplicate/export`, `team from-session`, Board starts, on this machine and on hosts, CLI/app/web alike. The agent
  must find its conversation exactly as it left it (it continues it). Each packing form gets an e2e round-trip test
  (pack -> reactivate -> identical bytes, the agent's resume reads it) and a test that fails when a new packing form
  has no unpacking path. An unpack that cannot happen (disk full, archive damaged) is a problem said first, with its
  fix offered (free space plan; the archive kept, never deleted).

## Constraints
- Remote parity (hosts via `hosts run`, older hosts offered their update); macOS mandatory (launchd, podman
  machine's disk = the VM's disk image: measure both the Mac's disk and the VM's free space).
- Quiet on success; problems first; de/fi/pl; never a dead end; TDD with e2e through `./sandbox-ai`, app offscreen,
  web driver; module size limit; standard library only in sandbox/ (Python 3.9).
- Measuring stays bounded (existing time/entry budget, "partial").

## Approaches (decided: A)
- **A (chosen):** extend `gc`/`statedirs` and the existing storage check; one JSON model; timers run `gc --auto`
  (+ disk watch) per host; app/web read the JSON. Reuses packing, compaction, image cleanup, report, storage rules.
- B: a long-running storage service with a live index - faster, but a new process on every host to install, update
  and keep alive. Rejected: data need not be fresher than minutes.
- C: app-only - no CLI/web/remote parity. Rejected.

## Decided by the user (2026-12-30)
1. **Every automatic deletion of generated data becomes packing/compressing.** The default expiry (90 days),
   `keep_days`, `keep_per_project`, the log age limit (`log_days` 30: connections, LLM traffic, files, processes)
   and the checkpoint limits (`checkpoint_days` 30 / `checkpoint_count` 50 / `checkpoint_gb` 10) no longer delete:
   sessions are packed (lossless, unpacked on reactivation), logs and checkpoints beyond their limits go into
   compressed archives (verified before the originals go). Deleting any of it is only a click / an explicit `gc`
   command with --yes. Old approval answers: kept compressed likewise.
2. **Download caches** in stopped sessions' HOMEs stay emptied automatically (downloads, not work). Consequence:
   the pack round-trip test compares everything but those emptied caches (skip_in_pack stays).
3. **Images of kept starts unused for 30 days** are archived (podman save, zstd - xz fallback as gc --pack does),
   verified, then removed, automatically; the next start that needs one loads it back in place (offered, then
   done); an image whose archive cannot be written (no space) is left as it is and said in the plan.

## Calls of mine (the user may correct them)
- Disk watch: a second, cheap user timer per host (systemd/launchd, reusing schedule.timer_files and the update
  timer's code) every 15 min that only reads free space (statvfs of state dir, data dir, Podman graphroot; on macOS
  also the podman machine VM's free space) and writes a small state file; a desktop notification (notify-send /
  osascript, the existing notify path) when a threshold is crossed; app and web show the state file's result and
  the plan; the app's existing storage_hosts background check reads hosts' state files instead of polling hard.
- The daily pass: keep the after-a-start trigger (statedirs.auto) and add the timer; both share the once-a-day stamp;
  the pass applies the storage rules too.
- Packing default: `storage_pack_days` 30 (PACK_DAYS), on by default.
- Transcripts: reactivation restores every file the agent's resume can pick (not only the newest); the daily pass
  compacts again later. Compaction stays for agents whose conversations are plain JSONL (Claude, Codex, Pi today;
  others added where their format allows), each with its unpack path and round-trip test.
- Idle: terminal input recorded as a timestamp only (no content); a paused session is idle from its pause.
- `:previous`: the existing release rule (image_refresh.release_previous) stays; the 14-day rule is an extra
  automatic step for `:previous` tags whose release never happened.
- Image archive verification: checksum of the saved archive against the layers' digests (podman save's manifest),
  not a second load (no double space on a full disk).
- Web: a Storage page of its own (the web has no Statistics page), same model and actions as the app.
- Reuse: board_bundle.py's podman save, gc --pack's archive format and verification, storage_view.py,
  storage_hosts.py, statedirs.usage; nothing re-implemented.

## What exists already (builder check, 2026-12-30)
gc --usage/--report/--check/--pack/--unpack/--compact-transcripts/--images=old, the storage rules in defaults
(storage_pack_days off by default), statedirs.auto (daily compaction after a start), the app's Optimize…/Storage…
(storage_view.py) and background host checks (storage_hosts.py), image_refresh.release_previous, the update timer.
New are: per-start bindings with shared counting, idle marks, the disk watch and its timer, image archives, the
Statistics/Storage UI with drill-down, and the change of every automatic deletion into packing.

## Left to the builder
Exact JSON field names, thresholds' setting names (defaults.json), the drill-down widget, the image archive file
layout and verification method, the activity sources' reading order, timer unit names.
