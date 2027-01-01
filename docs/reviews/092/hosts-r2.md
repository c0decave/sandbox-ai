# Review 0.2.92 - area hosts, round 2

Scope: what r1 did not run - image_refresh (against a fake Podman machine), doctor's checks and fixes (isolated
HOME, no terminal and on a pty answering No), scripts/release.py's stages (the fake world of test_release_script:
fake gh, Gitea, PyPI, privacy check; never the real ones) - and mcp-r2's host routing (main.py HOST_RUN_PLACES,
MCP_HOST_RUN, mcp_on_host) with its ssh quoting and option passing, live through a stand-in ssh into an isolated
"remote" HOME.

## Fixed

- F1 (medium) sandbox/main.py:1454/1480 - `--fix` of a command whose start is HOST:NAME (`resume nas:web --fix`,
  `mode nas:web open --fix`, `mcp attach demo nas:web --fix`, `kits attach nas:web k --fix`, every FIX_ANSWERS
  command routed by on_host) was taken here by fix_answer (SANDBOX_AI_FIX=1 in this process) and the command ran
  there without it - ssh carries no such variable (live: the host got `mcp attach srv web`, `net show web`); a
  script's answer given ahead was lost, the host asked nobody and refused. Now put back before a "--"
  (fix_for_host). Tests: test_e2e_fix_of_a_hosts_start_reaches_that_host (5 commands through ./sandbox-ai),
  test_a_fix_not_given_is_never_added_for_the_host.
- F3 (medium) sandbox/hosts_02_install_cli.py:1416 - `hosts run nas -- claude --fix -- -p hi`: argparse takes the
  "--" after NAME away, so fix_option read the words up to the command's own "--" as hosts run's options and took
  the start's `--fix` as the connection's (live: the host ran `claude -- --model x`). Also hit F1's routed words.
  Only hosts run's own leading options count now. Test: test_hosts_run_takes_only_its_own_leading_fix.
- F2 (medium) sandbox/image_refresh.py:362/401 - a second background rebuild while the first one's new image had
  not started yet moved IMAGE:previous from the image last known to run onto the new one; when that build failed (or
  changed nothing) the name was untagged as well and the earlier image queued as "replaced": removed in the same run
  (fake Machine: removed ['aaaaaaaaaaaa'], tags {}), so "podman tag IMAGE:previous IMAGE:latest puts it back" had
  nothing left. Now the earlier previous is given its name and state back (restore_previous). Test:
  test_a_failed_second_rebuild_keeps_the_image_before_as_previous.
- F4 (low) scripts/release.py:1276 - github-push took a privacy check report of no repository (`[]`, `{}`: a
  configured privacy_check that checked nothing) as clean and pushed the snapshot to GitHub unchecked; a report that
  is no list of objects (`{"checked": true}`, `["clean"]`) ended in a traceback. Exactly one report object counts
  now, else refused, nothing pushed. Test: test_a_privacy_check_that_checked_nothing_pushes_nothing (5 shapes, in
  the fake world).

## Kept (low, with why)

- K1 sandbox/main.py:mcp_on_host - `mcp start demo -fnas:web` and `--fo=nas:web` (an attached short option, an
  abbreviated long one) are parsed as the host's start but not found in the words to rewrite: the command stays
  here and says "nothing named nas:web". `--for nas:web`, `--for=nas:web`, `-f nas:web` work; rare spellings.
- K2 sandbox/main.py:main - `--color`/`--no-color` before a command routed to a host is not handed to it (the host
  decides by its own output, a pipe over ssh: no colour); the same for an explicit `hosts run`; cosmetic.
- K3 sandbox/doctor.py:fix_lines - "copy these lines" lists `git config --global user.name` without a value (the
  Git identity's fix asks for the values first, live audit r3 R9); typed as shown it only reads the setting.
  Wording; the terminal's and the app's Fix ask.
- K4 sandbox/doctor.py:cli - `doctor --fix --json` prints the checks and runs no fix (--json returns first). The
  app and the web read `--json` only and run fixes through their own Fix; a script gets the plan in "fix".
- Checked without a finding: neutral_command/remote_command quoting (shlex.quote per word, every byte outside
  printable ASCII as \0NNN; `'`, `"`, `$`, `!`, backticks, spaces, a tab, ü€ arrive as typed over the stand-in ssh), placed_start
  and mcp_on_host never take a target (`--allow-host nas:443`, `--skill nas:dir`), doctor's checks with damaged
  state files (each in its own try), `doctor --fix` without a terminal (only sandbox-ai's own builds; nothing here),
  `doctor` on a pty answering No (lines to copy, nothing run), release.py's Gitea login (https or loopback only,
  token deleted in finally), gh with its own empty GH_CONFIG_DIR, release_check's JSON readiness with osv.

Note: the doctor runs here inherited this sandbox's CODEX_HOME and stat'ed `/root/.codex/auth.json` for its
"Login codex" row (read only, nothing written or copied); later runs had CODEX_HOME unset.
