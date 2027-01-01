# Review 0.2.92 - security, round 1

Scope: approvals*, modes.py, pentest_mode.py, privacy.py (push check), canary, safeguards, secrets/secret_store,
logins (session_login, login*, claude_token, git/publish logins), telemetry guard, kill switch / mode switch
(runtime_13). Base work/0.2.92 (8679fd85c). Tests: tests/test_review_092_security_r1.py.

## Findings

| # | Sev | Where | Scenario | Status |
|---|-----|-------|----------|--------|
| S1 | medium | sandbox/session_login.py:1017 (rc_assignments), :1060 (rc_without) | A session HOME's `~/.bashrc` with `export PATH=$PATH:~/bin ANTHROPIC_API_KEY=sk-...`: only an assignment at the line's start was seen, so `login --status` said the login was in use while the key won, and `--unshadow` left the key. And once seen, taking out the last assignment of such a line removed the whole line, PATH with it | fixed: every assignment of an export or `declare -x` line is read; the line goes only when it assigns nothing else |
| S2 | low | sandbox/session_login.py:1006 (SHELL_VALUE) | `export ANTHROPIC_API_KEY="$(pass show "api key")"`: the value was read only up to the inner quote, and `--unshadow` left `export ANTHROPIC_API_KEY= key")"`, a broken rc line that errors in every new shell | fixed: inside "..." a `$(...)` or a backquoted part is read whole. The alternatives do not overlap, so the time is linear (an unclosed `"$(a` repeated 20000 times: 0.5 ms) |
| S3 | low | sandbox/secret_store.py:2766 | `sandbox-ai secrets list --json` without --run printed the text table, or "no secrets", so no script could read it | fixed: a JSON list of {"name", "store"}, never a value |
| S4 | low | sandbox/claude_token.py:133 (describe) | Setup token kept on 2026-07-01T00:00:00Z with TZ=Europe/Berlin: "ends_about" came out as 2027-06-30T23:00:00Z, an hour early in summer time (mktime less time.timezone) | fixed: calendar.timegm |
| K1 | low | sandbox/session_login.py:1000 (SHADOW_LINE) | A plain `ANTHROPIC_API_KEY=x` in an rc file, without export, counts as a shadow, though a child process does not get it unless something exported it before. `--unshadow` takes the line out | kept: on the safe side. An earlier `export ANTHROPIC_API_KEY` or `set -a` does make it reach Claude Code |
| K2 | low | sandbox/session_login.py:1017 | An assignment after `;` or `&&` on a line (`x; export ANTHROPIC_API_KEY=...`) is still not seen | kept: rare. Reading it right means parsing the shell's command lists |
| K3 | low | sandbox/privacy.py:473 (host_kind) | A remote host with no dot is "private", and a numeric one (`https://2354212867/...`, which glibc resolves as 140.82.112.3) gets no privacy check in the in-sandbox pre-push hook | kept: the proxy checks the verified origin (the address when unverified, which is "custom", so public), and the hook is only advisory |
| K4 | low | sandbox/approvals_01_questions_store_rules.py:1052 (approved_store) | The temporary approved.json is written with the umask's mode and only then set to 0600 | kept: its folder is 0700, and it holds hosts, not secrets |

Read and attacked without a finding:
- privacy push verdict: deletions, tag peeling, commits in no workspace, push options, canary needles in hex, UTF-16 and base64 at three offsets.
- remote_is_public: IPv4-mapped and NAT64 addresses, a trailing dot, case.
- domain_levels: public suffixes, shared services.
- auto_answer: canary and malicious package left to the human.
- RunMode.switch: policy min_mode and the start's floor, the same as modes.switch_refusal.
- mode_base_within: nothing wider than the start.
- control_peer_refused.
- telemetry_guard: Codex `-c` keys incl. profiles, quotes and blanks; refused variables.
- secret_store: KDF parameter bounds, seal and unseal, the delete order.
- login: name validation, path traversal, the named stores' folder modes.
- canary file planting: no link followed.
- transfer_canary gates.

CLI probes run with an isolated HOME and XDG folders: secrets, canaries, safeguards (--json is JSON Lines, and empty means no records), login --status --json, approvals, privacy-check (--json exit status 1 on blocking findings), mode, pentest, git-logins, publish-logins.
