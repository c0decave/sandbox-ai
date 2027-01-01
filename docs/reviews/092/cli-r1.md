# Review 0.2.92 - area cli, round 1

Scope: main.py (dispatcher, logged_command, colour/debug options, pipes), textout/helpstyle output, completion, the
commands' output (list, ps, why, logs, stats, top, limits, devices, models, llm, usage, report, checkpoint, canaries,
safeguards, activity), --json everywhere. Run: ./sandbox-ai with an isolated HOME/XDG over about 120 command lines -
every --json command failing (unknown names, usage errors, unreachable hosts, a stopped start, an unreachable LLM
server) and succeeding (single JSON document checked), --host with an unknown host, odd values (--since, --timeout,
--watch, --lines, --color), `__complete`, `completion`, `help`, `version`. No Podman here: no running start.

## Fixed

- F1 (medium) sandbox/main.py:638 (json_wanted, Written, json_failure in logged_command) - a command given --json
  that failed printed its error only as text on standard error, nothing a program could parse on standard output:
  `mcp show/logs/export/remove/check`, `net show`, `llm show/models`, `logs`, `why`, `checkpoint list`, `presets`,
  `canaries`, `limits --show`, `devices`, `report`, `outdated --hosts`, `install`, `models`, every argparse refusal
  (`stop NAME --json`: "unrecognized arguments"), `hosts run nas -- ... --json` with no host nas - while `vpn`, `usage`
  and `service` answered {"ok": false, ...}. One shared helper now: every command run by the dispatcher whose own
  words have --json/-j (for `hosts run`, the words run there) and that fails without printing anything on standard
  output answers `{"ok": false, "error": TEXT, "status": N}` (TEXT: what it said last, from its last labelled line,
  the `sandbox-ai CMD:` label left out); a command that printed its own answer is left as it is (vpn: one document);
  standard error says it as before. The readers that took standard output whatever the status and fell back to
  standard error's words (the web interface and the transfers through hosts.run/run_lines/run_with_stream/
  run_with_file, the app's call(): host_json, json.loads(out) in ~140 places) get that shared answer left out
  (sandbox/hosts.py:757 json_failure_left_out; projects/sandbox-ai-app/sandbox_ai_app/backend_01_core.py:19), so
  they say what failed as before instead of reading {"ok": false} as data. Documented in docs/HELPFUL_FIXES.md.
  Tests: tests/test_review_092_cli_r1.py (test_a_failing_json_command_answers_json_on_standard_output[7 commands],
  ..._left_as_it_is, ..._unchanged, ..._after_the_double_dash, test_hosts_run_of_a_json_command_..., the helper,
  test_hosts_run_leaves_the_shared_failure_answer_out_for_its_callers, ..._gives_its_callers_no_stdout);
  projects/sandbox-ai-app/tests/test_review_092_cli_r1.py (call, host_json, own answers kept).
- F2 (medium) sandbox/monitor.py:2227 - `sandbox-ai top --host nas` (also with --watch, and `stats usage --host nas`)
  with no host nas in `sandbox-ai hosts` ended in a Python traceback (hosts.argv's ValueError through on_host). Now
  "sandbox-ai top: no host nas; see: sandbox-ai hosts list", exit status 1 (with --json: F1's answer).
  Test: test_top_and_stats_of_a_host_not_known_say_so_in_one_line[3].
- F3 (low) sandbox/main.py:1371 - `sandbox-ai --color=bogus list`, `sandbox-ai --color list`: the colour option with a
  value it does not know was taken for the command: "unknown command '--color=bogus'". Now "--color takes auto,
  always or never ...", exit status 2. Test: test_a_color_option_with_a_value_it_does_not_know_says_what_it_takes[4].
- F4 (medium, release notes) docs/releases/v0.2.92.md - two merges resolved their conflict on it by dropping
  every line but the covered marker: fe6aa94b2 (feature/092-sessions-parallel) lost the six of limits-keep and
  monitor-io-net and its own five, 31e69d1bf (review/092-security-r1) the two of mcp-r1 and its own four. All
  seventeen restored from the branches' commits (fc9cc2eff, 860b89de6, 618b2780b, 000721b56), with this round's.

## Kept (low, with why)

- K1 version skew: an app or a sandbox-ai older than this one that reads a newer host's failing --json command
  (hosts run over SSH) gets the shared answer on standard output, which the old readers may take as data; the
  readers of this version leave it out. Goes away with the usual update of both sides (update --all --hosts).
- K2 sandbox/main.py:json_wanted - an option value that is the word --json (`logs NAME --grep --json`) counts as
  --json, and an abbreviation (`--js`) does not; both are rare and give at most an extra, or no, JSON line on a
  failure. A command whose child process writes its answer straight to the inherited standard output and then fails
  would get a second line; none found among the --json commands (hosts run captures, `buffer` use counts as output).
- K3 app watching(): a failing --json command run under a progress view shows the shared answer's line among its
  live output (the live text is handed on before the end); the result the caller reads is clean (F1).
- K4 sandbox/devices.py (`limits --memory abc` with nothing running) says "no sandbox is running" before the value
  is checked; with a running start the value is checked first. Order only.
- K5 sandbox/hosts.py run_lines: a remote failing --json command's answer line reaches ON_LINE only if it came on
  standard error; standard output (where the shared answer is) is not streamed - nothing to do.
