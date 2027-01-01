# Performance + RAM 0.2.92 - sandbox, round 2

Scope: what runs inside the sandbox after p1 (docs/reviews/092/perf-sandbox-p1.md): the leads it left (`-S` for the
hook, `--internal-guard` / `--internal-bootstrap` at ~300 ms, /etc/profile's `id -u`), runtime.py's other entry points
that still compiled all 24 parts, and what this gate's review rounds added inside the sandbox (the CPU count for the
agent's tools: cpus.sh, JAVA_TOOL_OPTIONS ...). Base: work/0.2.92 (f30121b2d).

Measured: here (Python 3.11.2, Debian bookworm, a loaded machine: CPU from wait4, medians of 10-40 interleaved runs)
with runtime.py's parts compiled from source as in a sandbox (SANDBOX_ROOTS pointed at the copy), and on the Mac in
the real image (podman machine, localhost/claude-sandbox, its python3 3.11.2, old files read-only at
/sandbox-browser, new at /sandbox - both compiled from source - 10 runs each, a quiet machine). The guard also ran its
whole way here, inside this sandbox's Firejail: verify, own_filter (Seccomp_filters 7 -> 8, the same from both), exec.

## Measured top costs (before)

| what | when | cost here / Mac |
|---|---|---|
| `runtime.py --internal-guard` (all 24 parts: 232 ms of it is compiling them) | every start, inside Firejail, on the way to the agent | 310 / 141 ms CPU, 35 / 34 MiB |
| `runtime.py --untrusted -- CMD` (all parts) | every command the agent confines with it (the skill says to, for code it does not trust) | 320 / 139 ms CPU, 35 / 34 MiB |
| `runtime.py --internal-control-client` (all parts) | macOS: every `net`, `mode`, `approvals`, `spend`, `keep`, `mcp attach` ... of a running sandbox (`podman exec`) | 310 / 142 ms CPU, 35 / 34 MiB |
| `agent_helpers.py --internal-hook ... PreToolUse` | every tool call while rules hold | 26 / 10.9 ms CPU, 14.9 / 14.1 MiB; hashlib's `_hashlib` (OpenSSL's libcrypto) 2.5 ms and 3.4 MiB of it |
| the `ssl` preload of runtime.py's `__main__` | every entry point, also those of one or two parts | 6 ms, 1.3 MiB |
| `-S` on the hook | per hook | 1.4-1.9 ms of 25 (5-8 %): site imports mostly what the hook imports anyway |
| cpus.sh (the CPU count for new shells) | every shell | POSIX sh builtins only, no fork; nothing where SANDBOX_AI_CPUS already is the limit (p1) |

## Changed

1. `--internal-guard` runs parts 0-4 and the last (runtime.py GUARD_ENTRIES, GUARD_PARTS): everything inner_guard
   calls - verify_inner, own_filter and the seccomp filter (part 2), check_mounts, enter_nested_userns (part 3),
   tmux_command, toolchain_env (part 4), the windows' names (part 23) - is in them, no part left out defines any of it
   again or changes it at load time. Here 310 -> 115 ms CPU, 35 -> 28 MiB; Mac in the image 141 -> 53 ms,
   33.8 -> 27.4 MiB. Once per start, before the agent.
2. `--untrusted` runs part 0 and the last: its section (UNTRUSTED_*, untrusted_plan ... untrusted) moved unchanged out
   of the end of part 15 to the end of part 23, beside the Landlock it uses (nothing else referred to it). Here
   320 -> 60 ms, 35 -> 21 MiB; Mac 139 -> 22 ms, 34.1 -> 20.4 MiB, before every confined command.
3. `--internal-control-client` runs part 0 alone (TERMINAL_ENTRIES): control_client and the five constants it uses
   (CONTROL_DIR, VM_CONTROL_DIR, CONTROL_NOT_UP, CONTROL_REQUEST_LIMIT, CONTROL_LIMIT) moved to part 0, which runs
   first, so every part after it sees them as before (EXEC_TOKEN stays in part 12). Here 310 -> 50 ms, 35 -> 21.5 MiB;
   Mac 142 -> 22 ms, 33.8 -> 20.4 MiB, in the VM for every such command of the host.
4. The entry points of one or a few parts (the terminal's, the windows', --untrusted, the guard, the control client)
   no longer preload ssl: none of their code opens TLS (the parts' functions import ssl where they use it; the
   preload is there so that the supervisor and the proxy have it before anything is restricted - they still do).
   `--internal-confine-agent` 50 -> 48 ms, 22.5 -> 21.4 MiB (Mac 21.5 -> 21.0 ms, 21.4 -> 20.4 MiB).
5. The agents' hook takes the interpreter's built-in sha256 (agent_helpers.sha256: _sha256, _sha2 from 3.12,
   hashlib's where neither is built in) for the digest that binds an answer to the call: the same hex digest, no
   OpenSSL loaded. PreToolUse 26 -> 23 ms CPU, 14.9 -> 11.4 MiB; Mac 10.9 -> 9.7 ms, 14.1 -> 10.9 MiB.

Guards (tests/test_perf_092_sandbox_p2.py): test_the_entry_points_of_a_few_parts_are_named_and_apart,
test_each_entry_point_needs_nothing_of_the_parts_it_leaves_out (static, for each of the three: load-time names,
the call closure all the way down, no later definition, no load-time change by a part left out),
test_the_control_client_from_part_0_alone_answers_as_from_all_parts (no socket, bad lines, a supervisor that answers),
test_untrusted_from_part_0_and_the_last_alone_does_as_from_all_parts (--check, a confined command without the secret
and TMUX that cannot read a login, bad calls), test_the_guard_from_parts_0_to_4_and_the_last_alone_does_as_from_all_parts
(probe, the whole way with its filter and exec, bad JSON), test_the_entry_points_of_a_few_parts_load_no_ssl_the_others_do,
test_the_pre_tool_use_hook_loads_no_openssl_and_sends_the_same_digest, test_sha256 (built-in, _sha2, hashlib).
The probes of p1's and 0.2.91's tests for "another entry point needs all parts" use --internal-bootstrap now (the
control client no longer does).

Behaviour, security: unchanged. The guard's checks, its filter, Landlock and the untrusted executor are the same lines;
what runs is what ran, minus code that was compiled and never called.

## Left, with why

- `-S` for the hook and the other agent helpers: measured again, 1.4-1.9 ms of ~25 (5-8 %) - below the bar, and the
  command is written into every agent's managed configuration and plugins and recognised by letta.py's OWN_COMMANDS;
  a kept HOME's configs name the old one.
- `--internal-bootstrap` (the supervisor, PID 1) and `--internal-proxy`, `--internal-mcp-serve`: they use nearly every
  part; once per start, long-running.
- The hook's `socket` module (1.5 ms: its IntEnum classes and selectors) could be `_socket`: below the bar.
- /etc/profile's `$(id -u)` (Debian's file, 2 ms of a `bash -lc`): needs an image change, as p1 said.
- runtime.py's header imports ~40 modules for every entry point (~25 ms of the ~50 of a part-0 entry); most are
  needed by part 0 itself, the rest would be a lazy-import rewrite of every part.
