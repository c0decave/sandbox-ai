# Review 0.2.92 - area cli, round 2

Scope as r1 (main.py, textout/helpstyle, completion, the commands' output, --json everywhere), beyond r1: r1's shared
{"ok": false} answer at its edges (closed/broken standard output, Ctrl-C, refusals before a command runs, --json given
alone or to a command without it, streaming commands), every help page's examples parsed by its own parser (about
1600 lines, 0 wrong), `--help` of every command and subcommand through ./sandbox-ai (1 traceback), every subcommand
with `--json` alone, completion of the 0.2.92 options (--keep, --tmp-size, --allow-downgrade: offered) in a real bash
in a pty, exit statuses. Isolated HOME/XDG under /root/.cache, a host nas on 127.0.0.1:1 (refused), no Podman.

## Fixed

- F1 (high) sandbox/main.py:1485 - `sandbox-ai update`, `update --help`, `update --check` (every form but --all and the
  update mode's) ended in "UnboundLocalError: cannot access local variable 'here'": mcp r2's `here =
  host_run_here(...)` made the module's here() a local name of all of main(). Renamed (done_here); a test checks that
  main() assigns no name of a function of its module. Tests: test_update_help_runs_without_a_traceback,
  test_main_names_no_local_that_hides_a_function_of_its_module.
- F2 (medium) sandbox/main.py:__main__ (interrupted) - Ctrl-C on a command run in the dispatcher's process
  (`list --json --watch`, any slow command without its own handler) printed Python's KeyboardInterrupt traceback. Now
  quiet: what is buffered written, then the process ends by SIGINT as Python's own end does (a shell loop stops).
  Test: test_ctrl_c_ends_a_command_by_its_signal_without_a_traceback.
- F3 (low) sandbox/main.py:standard_streams, json_failure - with standard output closed (`sandbox-ai why x --json >&-`,
  also `list --json`, `why x`) a traceback: 'NoneType' object has no attribute 'write'/'flush' (r1's json_failure and
  the flush at the end). Closed standard streams now point at /dev/null at the start (a file opened later never takes
  their number). Test: test_a_closed_standard_output_is_no_traceback[3].
- F4 (low) sandbox/main.py:refused - a --json command refused by the dispatcher before it ran said it on standard
  error only, without r1's shared answer: `logs|report --user U NAME --json` of a user not here, `folder own ... --json`
  without Podman (NEEDS_TOOLS), the shell's folder gone, sudo's for_sudo_user refusal. Tests:
  test_a_json_command_refused_before_it_runs_answers_json, test_a_json_command_lacking_a_host_tool_answers_json.
- F5 (low) sandbox/main.py:LISTED_ALONE - `mcp --json`, `hosts --json`, `llm --json`, `secrets --json` ... (24 commands
  that list alone; policy, stats, cairn that show alone) said "the following arguments are required: command" (status
  2) - the message cli review R3 removed for the bare command. --json (or -j) alone now runs that listing.
  Test: test_a_command_that_lists_alone_lists_as_json_with_json_alone[4].
- F6 (low) sandbox/completion.py:BASH - bash splits a word at = and : (COMP_WORDBREAKS): `sandbox-ai list
  --color=al<Tab>`, `claude --mode=h<Tab>` reached __complete as "--color" "=" "al" and got nothing (zsh, fish fine).
  The script joins the pieces COMP_LINE has without a space and leaves out what precedes the last = or : of each
  answer. Live in bash (pty): --color=al -> always, --color= -> auto always never, --mode=h -> high.
  Test: test_bash_completes_an_option_value_after_its_equals_sign.
- F7 (low) sandbox/main.py:help, completion.py:complete - `sandbox-ai help mcp add` showed mcp's page; a Tab after
  `help` offered files. Now the subcommand's page; Tab offers commands, then their subcommands.
  Tests: test_help_of_a_subcommand_is_its_own_page, test_a_tab_after_help_offers_the_commands_and_their_subcommands.

## Kept (low, with why)

- K1 exit status of a wrong value is 2 (argparse, usage, logs, stats, top) or 1 (safeguards --tail -1, activity/report
  --since bogus, resume NAME --json) - both a failure to a program; changing the 1s means touching each module's
  ValueError path and its tests, for no different behaviour of a caller.
- K2 `plugins --json` (parse_known_args: launcher options passed on) prints its table, status 0; plugins is the mcp
  area's (kits/plugins) and has no --json of its own.
- K3 completion offers no HOST:NAME for a start (stop, resume, why ...): a host's starts are asked over SSH, never on a
  Tab (as mcp copy); bridge's HOST: prefix stays. With F6 a typed `nas:` no longer breaks the word in bash.
- K4 `--json` with SSH failing (`why nas:web --json`): status 255, ssh's own, passed through as hosts run does for every
  remote status.
- K5 `safeguards --json` with nothing found prints nothing: it is JSON lines (one record each), zero records.
