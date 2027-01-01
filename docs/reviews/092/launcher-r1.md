# Review 0.2.92 - area launcher, round 1

Scope: the start path - sandbox/agent_sandbox.py and launcher_01..09 (options and their checks, validate, the
HOME's preparation, limits at start, the agent's environment, mounts, manifests/dry run, presets), with the hand-over
of mcp r1 (K1: `--mcp-limits` of an endpoint server) and the fresh CPU count (cpu_count.py, its wiring). Run: dry
runs of `sandbox-ai claude` in an isolated home with every option attacked (limits, mounts, copies, workspaces,
state/log dirs, secrets, presets with crafted values, remote MCP servers), cpus.sh under dash and bash (start, live
change, `none`, your own variables, JAVA_TOOL_OPTIONS), prepare_home twice on one HOME. No Podman here: no live start.

## Fixed

- F1 (low, hand-over mcp r1 K1) sandbox/mcp_01_definitions_egress_checks.py:1000, launcher_03_fixes_mcp_checks.py:
  check_mcp_names, mcp_plan - `--mcp open1 --mcp-limits open1:memory=1g` of a remote server made an instance
  open1.4f3c88e2 (a relay of its own) with limits nothing holds; the dry run's plan said limits 8g/10 CPUs. Now no
  instance, a line "its limits are not used", plan limits null. Not refused: a saved start or board with them still
  starts. Tests: test_limits_of_a_start_for_an_endpoint_server_make_no_instance, test_a_dry_run_says_...
- F2 (medium) launcher_04_validate_telemetry_logins.py:6 later_mounts_win, also before check_mounts (launcher_09) -
  two `--mount` at one destination (a preset's `{evidence}:/mnt/evidence:ro` and yours, which "the command line
  wins" promises) were both handed on: Podman refuses "duplicate mount destination" deep in the start, Bubblewrap
  took the later quietly, the intro listed /mnt/evidence twice. Now the later one wins; the replaced one's folder is
  never made or asked for. Tests: test_the_later_mount_of_one_destination_wins, ..._never_asked_for, contract 36.
- F3 (low) launcher_04:192 validate - `--mount X:/opt/toolchains[/...]` was taken although every start mounts its
  toolchains folder there (duplicate destination; below it a mount point in a read-only folder). Refused with where
  else. Test: test_a_mount_on_the_toolchains_folder_is_refused.
- F4 (high) launcher_05_codex_config_logins.py:322 prepare_home - a kept start with `--copy SRC:.npmrc` (also
  `--auth-file`, `--import-codex-auth`) could never be resumed: resume passes the saved options with --state-dir of
  its HOME, which has the file, and copy_private refused "Refusing to overwrite existing sandbox file: .npmrc; omit
  --copy-auth/--copy when reusing state" (--copy is not droppable). Proven by prepare_home twice on one HOME. Now the
  reused HOME's file is kept, as --copy-auth keeps a login there; its source may be gone (validate skips it too).
  Tests: test_a_reused_home_keeps_its_copy, test_a_resume_whose_copied_file_is_gone_keeps_the_homes_copy.
- F5 (medium) launcher_04:231 validate - `--copy /etc/passwd` (no colon), `--copy F:/etc/x`, `--copy F:../x`, a source
  not there or a folder passed the dry run (the app's and Board's check); the start refused them after the VPN and
  lent MCP servers were up. Now refused in validate. Test: test_a_dry_run_refuses_the_copy_the_start_refuses.
- F6 (low) launcher_05:1834 resource_limits - `--memory 100` (bytes), `1k`, `5m` passed: Podman refuses below 6 MB deep in
  the start, a Bubblewrap scope with MemoryMax=100 kills the agent. Refused below 6m.
  Test: test_a_memory_limit_below_podmans_smallest_is_refused.
- F7 (low) launcher_04:172 validate - `--secret-env PATH=S` (HOME, CODEX_HOME ...) passed the dry run (`--env PATH` is
  refused there); refused only by secret_environment late. A secret not kept is still left to late_fixes (offered,
  asked). Test: test_a_dry_run_refuses_a_sandbox_owned_secret_env.
- F8 (medium) launcher_04:954 check_host_sources - `--state-dir DIR` made with mkdir (0755) passed the dry run; the
  start refused "--state-dir must be owned by you and have mode 0700" after its session was made, no way on (a file:
  Errno 17). Now refused in validate, same words, with the fix `chmod 700 -- DIR` (docs/guide/start.md table,
  EN+DE). Test fixtures that ran a dry run on a 0755 HOME (one no real start takes) made 0700: test_sessions
  make_session, test_kits, contracts_03/_08, test_artex_e2e, test_git_credentials, test_live_regressions,
  test_mounts_you_decide. Tests: test_a_state_dir_that_is_not_private_is_refused_with_its_fix, ..._a_file_...
- F9 (low) launcher_04:963 check_host_sources - `--log-dir FILE` passed the dry run, the start ended "[Errno 17] File
  exists". Refused. Test: test_a_log_dir_that_is_a_file_is_refused.
- (test) tests/test_mcp_vpn.py:436 failed on work/0.2.92 since mcp r1: ENDPOINT_UNUSED's ("vpn", "--vpn") at module
  level read as a run line; the AST check now passes that pair.

## Kept (with why)

- K1 cpu_count.py / launcher_07 cpu_environment: read and run (dash, bash: start 2, live 3.5, own GOMAXPROCS, none,
  JAVA_TOOL_OPTIONS of yours kept and its option swapped) - no bug found. The count is only given where the limit is
  enforced (no systemd user session: none) - by design (cpu_limit docstring).
- K2 launcher_05:1842 `--cpus 1.555` says "expects a number from 0.01 to 20" although it is in range (only two
  decimals are taken) - wording only.
- K3 `--workspace /` or `$HOME`, `--mount /:/mnt/root:ro`, `--state-dir` = the workspace, `--mount X:/opt:rw` over
  /opt/toolchains: the human's choice (mounts-human-decides; risk notes only with --debug).
- K4 `--mcp-mount` of a remote server says "the server mounts no folder, not /work" - true, if less direct than mcp
  set's endpoint wording; refused before anything starts.
- K5 F4's other side: `resume NAME --auth-file NEW` (or `--copy NEW:DEST`) to replace a file of a kept HOME now keeps
  the HOME's (before: refused). A saved option and a new one cannot be told apart there; replacing would overwrite
  what the agent changed (a refreshed login) at every resume. `sandbox-ai login`/`login give` replace a login.
