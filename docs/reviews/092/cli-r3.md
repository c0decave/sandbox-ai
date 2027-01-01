# Review 0.2.92 - area cli, round 3

Scope as r1/r2 (main.py, textout/helpstyle, completion, the commands' output, --json everywhere), beyond them: the
hand-over from web r2 (two JSON documents from a host), the --json contract once more across every command and
subcommand (no argument, a name, a HOST:NAME of a reachable host: 0 broken documents but K1/K2 of r1/r2), stdin of
commands that ask (a terminal on standard input and error with standard output piped, closed standard input, piped
answers, --yes), odd values in every positional (300 characters, a line break, an escape sequence, "-", "", spaces,
non-ASCII, "../..", "%s%n", HOST:NAME 200 long, a:b:c - about 6000 command lines: no traceback, no hang), the
SANDBOX_AI_* variables documented against those read. Isolated HOME/XDG under /root/.cache, a stand-in ssh that runs
this checkout's sandbox-ai as the host, no Podman (live_fakes for a start and its checkpoint).

## Fixed

- F1 (medium) sandbox/hosts_02_install_cli.py:1332 (ran_there) - `sandbox-ai hosts run nas -- stop alpha --json`, and
  every HOST:NAME routed there (`stop nas:alpha --json`, `why`, `net show`, `mcp exchange` ...), printed TWO JSON
  documents when the command failed on the host: the host's own answer, then this side's {"ok": false, "error": "",
  "status": N} - the host's output went to the inherited standard output, past r1's view of it. A --json command run
  there now has its standard output passed on through this process's (as it comes, bytes as they are): one document;
  a host that answered nothing (a sandbox-ai there before 0.2.92) gets the shared answer with what failed, never an
  empty error. Tests: tests/test_review_092_cli_r3.py (test_a_json_command_that_fails_on_a_host_answers_once[5],
  ..._works_on_a_host_answers_once, ..._never_reached_its_host_answers_once_from_here,
  test_a_host_that_answered_nothing_gets_the_answer_from_here_with_what_failed).
- F2 (medium) sandbox/main.py:1822 (prompts_where_seen), sandbox/checkpoints.py:2258 - Python's input(PROMPT) writes
  PROMPT to standard output: `sandbox-ai checkpoint restore NAME --json | jq` on a terminal put "Put these back ...?
  [y/N] Nothing changed." into its answer (no JSON), and the human saw no question, only a cursor (also kits hooks
  approve, mode, agent swap, approvals release, mcp remove, hosts uninstall - every input(PROMPT) of a dispatched
  command). A prompt now goes to standard error when that is a terminal (else standard output when that is one), as
  fixes.answer asks; the restore's "Nothing changed." goes to standard error with --json, so the shared answer
  follows. Test: test_a_question_on_a_terminal_never_goes_into_a_json_answer (pty on standard input and error).
- F3 (medium) sandbox/hosts_02_install_cli.py:1268 - `hosts run` asks ssh for a terminal there (-tt) whenever standard
  input is one; a terminal has one stream, so `why nas:x --json > out.json` typed on a terminal got the host's messages
  (and questions) in its answer, with \r\n line ends. A --json command whose answer goes to a pipe or a file runs there
  without a terminal (-T); any other command, and a --json one whose answer is shown on the terminal, keep -tt.
  Test: test_a_json_command_whose_answer_is_piped_gets_no_terminal_on_the_host.
- F4 (low) sandbox/main.py:1509 - `sandbox-ai version --json` said "unknown argument" on standard error only; now with
  the shared answer. Test: test_version_refusing_an_argument_answers_json_too.

## Kept (low, with why)

- K1 escape sequences typed into a positional are echoed raw in refusals (argparse's "unrecognized arguments: ...",
  `approvals allow ID`, 155 of the odd-value lines): the human's own typed argument back on their terminal; sandbox-ai
  colours its own messages in the same stream, so no central filter can tell them apart, and names from elsewhere
  (starts, hosts, servers) are printable()-ed where they are shown.
- K2 the launcher's own questions (agent starts: "build it? [y/N]", "allow anyway?") run in agent_sandbox.py's own
  process, outside F2's dispatcher; an agent start prints for a human (its --dry-run plan asks nothing).
- K3 a question with standard input not a terminal (piped "y", closed standard input) is never answered from the pipe:
  "nothing can ask here: add --yes" (checkpoint, kits, mode ...) - by design, every such command has --yes.
- K4 SANDBOX_AI_* documented vs read: every documented one is read (the app's in projects/sandbox-ai-app); the ~70 read
  and not documented are internal (between processes: _FD, _VIA_HOST, _SUDO_SELF_DONE ...) or test hooks.
- K5 r1 K2/r2 K5 still hold: `plugins --json` prints its table, `safeguards --json` with nothing found prints nothing.
