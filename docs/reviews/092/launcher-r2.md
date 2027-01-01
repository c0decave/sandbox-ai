# Review 0.2.92 - area launcher, round 2

Scope: what r1 did not reach. That means live starts on the Mac (Podman machine, isolated folder and XDG dirs,
SANDBOX_AI_NO_AUTO_BUILD=1, the existing localhost/claude-sandbox and codex-sandbox images): a real start, stop and
resume of a kept start with --copy (r1 F4), --mount override (r1 F2), the CPU count (cpus.sh) after a live
`limits --cpus --keep` and a restart, --tmp-size, and limits --keep then restart. Also r1's K5 trade-off, Codex's
config.toml written into a crafted kept HOME, every agent's prepare_home run twice on one HOME (with --llm, --with,
--show-thinking: nothing changes the second time), a link planted at each of the agents' configuration folders (no
write outside the HOME), Bubblewrap-only options with --backend bwrap, the preset/project file/command line order,
and the hand-over of web r2 (`mcp start --vpn` of a remote server).

## Fixed

- G1 (medium, live on the Mac) sandbox/runtime_04_proxy_memory_tls.py:193 firejail_command: `--tmp-size 1g --memory
  2g` gave the container's /tmp and /var/tmp 1G each, but Firejail mounts a /var/tmp of its own (no size). In the
  agent and its shells `df /var/tmp` said 3.9G (half the VM), so files there ran into the memory limit (the OOM
  killer) instead of filling /var/tmp. Now `--writable-var --keep-var-tmp` (where Firejail has them; without
  --writable-var Firejail remounts /var, the kept /var/tmp too, read-only, and the rest of /var is the read-only
  image's either way). Live: `df /var/tmp` 256M with --tmp-size 256m, writable, the agent starts.
  Tests: test_firejail_keeps_the_sized_var_tmp_of_the_container, test_an_older_firejail_without_the_option_...
- G2 (low, r1's K5 said to the user) sandbox/sessions_02_start_attach_resume_swap.py kept_home_files, resume_locked:
  `resume NAME --copy NEW:.npmrc` (or --auth-file, --import-codex-auth) on a kept HOME that has the file said only
  "added: --copy ..., kept for its later starts", and the agent kept the old file (live: the old registry). Now
  one line: "...: its kept HOME has ~/.npmrc already, which stays (change it there: sandbox-ai shell NAME)". For a
  login it names `sandbox-ai login give NAME`. Tests: test_a_resume_with_a_new_auth_file_says_..., ..._copy_...,
  ..._lacks_the_file_says_nothing_more.
- G3 (low, hand-over of web r2) sandbox/mcp_03_add_pull_start.py:1361 server_network: `sandbox-ai mcp start --vpn
  wg1 open1` (a remote server) said "runs under Bubblewrap only ... Add its Podman form". Now it gives the same
  words as mcp set: "reached at its endpoint (URL): it runs no container here, so --vpn does not apply - start it
  without --vpn". The CLI was checked before and after. A start's --vpn never reaches this: an endpoint server has
  network none. Test: test_a_vpn_for_a_server_reached_at_its_endpoint_does_not_apply.
- G4 (medium, r1 F4's other side) launcher_04:21 later_copies_win, used in validate and launch_once: two --copy to
  one file of the HOME (a preset's and yours, or a session's saved one and the one its resume added, then a fresh
  HOME after `agents swap`) copied the first one in and skipped the later one silently as "the HOME has it" (before
  F4 the start was refused). Now the later one wins, as for --mount (`.npmrc` and `./.npmrc` count as one file). The
  dry run's "copies" names that one. Live: the later file is in the HOME. Tests:
  test_the_later_copy_of_one_destination_wins, contract test_later_copies_win.

## Kept (with why)

- K1 live: resume of a kept start with --copy works (r1 F4), a later --mount at /mnt/x wins (r1 F2: `cat /mnt/x/f`
  is the second folder's), `limits --cpus 3 --memory 3g --keep` reaches the cgroup (cpu.max 300000, memory.max 3g)
  and the restart keeps both, and new login shells get 3 CPUs (cpus.sh). No bug.
- K2 `bash -ic` in `sandbox-ai shell NAME` still says the start's CPU count after a live `limits --cpus`. An
  interactive non-login bash reads neither BASH_ENV nor profile.d, and it inherits the environment it was started
  with. tmux's windows and the agents' `bash -lc` read cpus.sh (r1 K1: "a running process keeps its count").
- K3 `limits RUN --tmp-size S --keep` applies and keeps the other limits, then refuses --tmp-size with the restart
  offered, so --tmp-size is not kept. This is cli/limits (devices.restart_limits), by design: offered on a terminal,
  and the block says it otherwise.
- K4 `--memory 12g` on an 8 GiB podman machine passes the dry run without a word. By design: offer_machine_room says
  it at the start (not in a dry run), and --fix-plan lists the machine's enlargement.
- K5 Preset order: project file < preset < command line (merge_config puts the file's options first). So a preset's
  --memory wins over the project file's. The guide says only "the command line wins over the preset"; consistent
  with --mount and --copy (later wins).
- K6 "auth copied: SRC -> /root/./.npmrc" for any --copy (wording, low).
- K7 Bubblewrap: --tmp-size, --nested-containers, --allow-host-port, --subnet6 and --browser with --backend bwrap are
  refused in the dry run, each with the Podman start offered. Its /var/tmp has no size (documented: --tmp-size is
  Podman's).
- K8 Codex's config.toml in a crafted kept HOME (analytics.enabled = true, [tui] notification_method, profiles):
  telemetry keys replaced, the bell's missing key added below [tui], the rest kept. prepare_home of all 15 agents
  twice on one HOME changes nothing the second time. A link at .codex, .claude, .config, .local/share, .cache,
  .config/opencode, .hermes, .config/goose, .dsh, .qwen, .claude.json or .codex/config.toml makes no write outside
  the HOME (180 cases).
