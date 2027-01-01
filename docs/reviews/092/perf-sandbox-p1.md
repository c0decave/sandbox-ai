# Performance + RAM 0.2.92 - sandbox, round 1

Scope: what runs inside the sandbox for the agent besides the proxy: the tmux windows' helpers (the agent's
confinement behind Firejail, the shell window's exclusive terminal, the agent's exit and the session's end), the
agents' hook and Git's credential helper (agent_helpers.py), what every shell reads (/opt/toolchains/env.sh with
cpus.sh and secret-env.sh, /etc/profile.d), the session script's end watch, the long-running helpers (relays, MCP
bridges, cairn relay). Base: work/0.2.92 (a3166a8a1).

Measured: here (Python 3.11.2, Debian bookworm, a loaded machine: CPU from wait4, medians of interleaved runs) with
runtime.py's parts compiled from source as in a sandbox (part_code under /sandbox/), and live on the Mac in the real
image (podman machine, localhost/claude-sandbox, its python3, the files mounted read-only at /sandbox, 5 runs each,
old and new side by side; a quiet machine). Process counts and context switches from /proc of a running session.

## Measured top costs (before)

| what | when | cost (here / Mac) |
|---|---|---|
| `runtime.py --internal-confine-agent` (all 23 parts compiled from source) | every agent's start, a companion's, a restart's - on the way to the agent | 300-330 / 135 ms CPU, 35 / 34 MiB |
| `runtime.py --internal-agent-exit`, `--internal-record-end` | the agent's end, the session's end | 300-330 / 140 ms CPU, 35 / 34 MiB each |
| `runtime.py --internal-exclusive-tty` | the shell window, with SANDBOX_AI_EXCLUSIVE_SHELL=1 | 300-330 / 135 ms CPU, 35 / 34 MiB |
| `agent_helpers.py --internal-hook` (python3 -I) | twice per tool call while rules hold; Git's helper per login | 33 / 12.5 ms CPU, 15.7 / 14.8 MiB; json 6 ms, pathlib 5 ms (urllib.parse, ipaddress), site 3 ms, socket 2 ms, hashlib 2 ms |
| `bash -lc true` | Codex runs every command so | 4.2 ms; 2 of it Debian's /etc/profile (`$(id -u)`: a fork), env.sh read twice |
| `bash -c true` with BASH_ENV (env.sh, cpus.sh) | every `bash -c` of the agent | 2.1 ms against 1.7 without: 0.35 ms, no fork (cpus.sh is POSIX sh builtins only) |
| idle wakeups | a session nobody is attached to | the end watch: one `timeout 30 tmux wait-for` and a `has-session` per 30 s (~12 context switches a minute); relays, MCP bridges, cairn relay: 0 a minute idle |
| long-running helpers' RSS | for the session's life | relays ~15 MiB each (0.2.91 round), MCP bridges ~3.7 MiB each, cairn relay 3.6 + 5.1 MiB |

## Changed

1. The tmux windows' entry points run part 0 and a new last part alone (runtime.py WINDOW_ENTRIES): the agent's
   confinement, Landlock (shared with `--untrusted`), the agent's exit, the session's end and the exclusive shell
   window moved unchanged out of parts 4 and 15 into runtime_23_windows_landlock.py (byte-identical code, checked line
   by line); runtime.py runs PARTS[0] and PARTS[-1] for them, every other entry point all parts. The command lines in
   the session script are the same (`/sandbox/runtime.py --internal-confine-agent ...`), so a sandbox's windows of
   an older start keep working. Same output and exit status (tested from a folder without parts 1-22, against all
   parts). Here 300-330 -> 55-60 ms CPU, 35 -> 22.5 MiB; Mac in the image 135-140 -> 21-24 ms CPU, 34 -> 21.4 MiB, for
   each of the four. Per session: the agent starts ~0.27 s (Mac ~0.11 s) of CPU sooner, its end and the session's end
   ~0.5 s less. Guards (tests/test_perf_092_sandbox_p1.py): test_the_windows_entry_points_are_those_of_the_last_part,
   test_the_windows_entry_points_run_from_part_0_and_the_last_part_alone,
   test_the_windows_part_needs_nothing_of_parts_1_to_22_for_those_entry_points (static: what the four entry points
   call, all the way down, and the part's load-time names are runtime.py's header's, part 0's or its own).
2. agent_helpers.py loads no pathlib: its five paths are strings (runtime.py makes them Path objects again, parts 12,
   15, 20). Hook client 33 -> 28 ms CPU here (interleaved, 30 rounds), Mac 12.5 -> 11 ms; 15.7 -> 14.8 MiB. Guards:
   test_the_agents_hook_loads_no_pathlib (-X importtime: no pathlib, urllib.parse, ipaddress for the hook and the Git
   helper), test_the_paths_are_strings_in_the_helpers_and_path_objects_in_runtime_py.

3. Test hygiene (seen while counting wakeups): a dozen `sh -c 'set -m; (while :; do echo x; sleep 0.1; done) & exit
   0'` orphans in this sandbox, each waking 10 times a second - left by every run of the app's
   test_terminal_hotfix_090 (its talker wrote on into a closed terminal). The loop is `while echo x` now: it ends with
   its terminal (checked on a pty: alive after the close before, gone after; the test passes, 13 of 13, nothing left).
   The orphans already running are other runs' processes and were left alone.

Behaviour, security: unchanged. Landlock's code and the confinement are the same lines in another file; the hook's
socket, the precheck socket and the Git logins' file are the same paths.

## Left, with why

- `-S` for the hook and the other agent helpers (`/usr/bin/python3 -I -S /sandbox/agent_helpers.py ...`): another
  2.7 ms of ~28 (site's import) per hook call. The command is written into every agent's managed configuration and
  plugins (HOOK_COMMAND, KIT_HOOK_COMMAND, the OpenCode/Pi/DSH/OpenCode 2/Letta/Hermes hooks, the Git helper, the
  shims) and pinned by a dozen tests: below the bar alone. For p2 together with the next item.
- The hook's remaining cost is the interpreter (10-13 ms) and json with re (6 ms), both needed; hashlib's OpenSSL
  load (2 ms, PreToolUse only) could be the builtin sha256 module, a private module name that changed in 3.12.
- `--internal-guard` and `--internal-bootstrap` still compile all parts (~300 ms each, once per start): they need
  nearly all of them (seccomp, mounts, the proxy). A bytecode cache is not possible: the image's Python (3.11) is not
  the host's, and in the sandbox none may be read (part_code).
- /etc/profile's `$(id -u)` (Debian's file) is 2 ms of a 4.2 ms `bash -lc`: changing it means changing every image
  (a rebuild for every user) - not for a perf round; with the next image change it could be `${EUID:-$(id -u)}`.
- env.sh read twice by a login shell (profile.d and BASH_ENV): 0.1-0.2 ms, no fork; cpus.sh changes nothing where
  SANDBOX_AI_CPUS already holds the limit (the usual case: one test).
- The end watch's 30 s fallback timeout (4 processes a minute idle): the hook makes it event-driven already; a longer
  timeout delays the end where tmux lost the hook. Cheap.
- Skill files (SKILL.md ~56 KiB per agent) are read by the agent only when it uses the skill; their size is content,
  not a cost of sandbox-ai's code.
- The telemetry guard's exec shim (`claude`, `opencode`, `goose`: python3 -IS telemetry_guard.py, ~15 ms over the
  interpreter) runs once per agent start; the .pth of the Python agents loads the guard in every process of their
  venv, but those processes import json/re/pathlib themselves anyway (~2 ms of their own start).
