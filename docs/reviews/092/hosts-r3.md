# Review 0.2.92 - area hosts, round 3

Scope: what r1/r2 left to stand-ins, run against a real macOS host (Apple silicon, macOS 27, Podman 6 machine): the
Mac added as a host over real SSH, its remote commands run with a HOME and XDG folders of their own (an isolated
folder there, SANDBOX_AI_NO_AUTO_BUILD=1; the Mac's installed sandbox-ai and the user's configuration never used).
Releases 0.2.90 and 0.2.91 built from this tree with a throwaway signing key (tests/release_kit.py) and served on the
Mac's 127.0.0.1 (tests/local_releases.py, SANDBOX_AI_SOURCE); nothing reached GitHub, Gitea or PyPI.

Live on the Mac: hosts add/test/list/ls (HOME, a file, a missing path, an unreadable one), install --from-here (and
--dry-run, --system/--download --dry-run), hosts run with odd words (none, a lone `--`, --version after NAME, quotes,
`$`, a line break, `--json` before the command, an unknown host), --send-file with a path holding a space and a
quote, update to the newest, `--version 0.2.90` (refused, names `--allow-downgrade`: r1 F1), `--allow-downgrade`
(0.2.91 -> 0.2.90 -> 0.2.91, also while a session ran there: it kept running), `--from-here` from an older copy,
`--mode auto/off`, `outdated --hosts mac` (text and --json; images found outdated there were not built),
`update --all --dry-run --hosts mac`, uninstall --dry-run and the real uninstall of the isolated copy. A real start
there (`hosts run mac -- claude --name r3a --offline -nt -- --version`, the existing claude image) and an interactive
one detached in tmux (r3b); HOST:NAME of attach (detach Ctrl-b d), pause, resume (running and stopped), stop, delete,
why, limits, mode, net show/allow, session status, kits attach, mcp attach and mcp start --for; `--fix` reached the
host for mode/mcp/kits (r2 F1 live). Fakes (stand-in ssh, a fake host) only in the tests below.

## Fixed

- F1 (medium) sandbox/hosts_02_install_cli.py:1268 (hosts run) and :2111 (send_file_cli) - a --json command run on a
  host that failed (`why mac:x --json`, `resume mac:r3b --json`, `hosts run mac -- stop x --json`, `hosts run mac
  --send-file F -- board import F --json`) printed the host's answer and then this machine's second one with an empty
  error (`{"ok": false, "error": "", "status": 1}`): the host's output went straight to the terminal, so main's
  shared answer never saw it - two documents, `json.loads` fails (live). cli-r1 K2 took it that hosts run captures;
  it does not. And with standard input a terminal (`... --json > out.json`, `| jq` typed there) ssh got -tt: the
  host's standard error, coloured, came in the answer's stream (live: `\x1b[1msandbox-ai why:...\r\n{...}`). Now a
  --json command there runs without -tt and its output is passed on through this process (passed_on): the host's
  answer alone; an older host that printed none gets this machine's answer with the host's error words.
  Tests: test_e2e_a_failing_json_command_of_a_host_answers_one_document[2],
  test_e2e_an_older_hosts_failing_json_command_gets_this_machines_answer_with_its_error,
  test_e2e_a_sent_files_failing_json_command_answers_one_document, test_a_start_on_a_host_keeps_its_terminal.
- F2 (medium) sandbox/schedule.py:1808/1826 (systemd_units, launchd_plist) - the update timer (and the schedules'
  tick) ran with PATH only: with XDG_CONFIG_HOME/XDG_STATE_HOME/XDG_DATA_HOME set, `update mode auto` saved its mode
  in that defaults.json while the timer's run read ~/.config/sandbox-ai's (notify: never an update; images_refresh
  and packages_sync of the other configuration). launchd hands a job no shell variable (live: the LaunchAgent
  `hosts update mac --mode auto` made had PATH only). Now the XDG folders set (absolute ones) go into the unit and
  the plist. Tests: test_the_update_timer_runs_with_the_xdg_folders_it_was_made_with,
  test_the_update_timer_names_no_xdg_folder_not_set_or_relative (tests/test_schedule.py::test_launchd_plist follows).

## Kept (low, with why)

- K1 sandbox/schedule.py:launchd_path - the LaunchAgent is written under $HOME/Library/LaunchAgents and bootstrapped
  into the user's real launchd session: with HOME pointing elsewhere it runs now but is not loaded again at the next
  login. Only with a HOME that is not the account's; no such setup seen.
- K2 sandbox/doctor.py (podman machine) - on macOS with XDG_CONFIG_HOME/XDG_DATA_HOME elsewhere `podman machine list`
  finds no machine ("FAIL podman machine none") while its connection answers (images listed): podman itself reads
  its machines there, so the check says what podman says.
- K3 `hosts ls mac /private/var/root` - "cannot be read: Permission denied", exit status 0: the listing is the answer
  (the chooser shows it), not a failure of the command.
- K4 inside the agent's tmux window on a host: "the agent starts again with: sandbox-ai resume NAME --restart (on the
  host)" - a placeholder, not `hosts run mac -- resume r3b --restart`; written in the sandbox, which via_host does
  not reach (launcher area).
- K5 `hosts install mac --download --dry-run` on a host that has the same version says "would install"; the real run
  says up to date. Wording of a dry run.

Note: `hosts update mac --mode auto` of this round bootstrapped its LaunchAgent (the isolated copy's) into the Mac
user's launchd session for about a minute; it never ran (no log written, nothing of the user's real configuration or
state changed - checked); booted out, its plist removed with `--mode off` after images_refresh/packages_sync off.
The Mac's podman images, volumes and pods are as before; the containers that changed meanwhile are another round's.
