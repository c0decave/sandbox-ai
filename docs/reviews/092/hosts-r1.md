# Review 0.2.92 - area hosts, round 1

Scope: hosts*.py, remote runs, install/update/outdated/doctor, package_update, image_refresh, allusers/sudo,
scripts/release*.py and make_dist. Read: hosts.py (entry checks, ssh_base, remote_command/neutral_command, host keys,
key install, version/installation parsing), hosts_01 (installations probe, host_status, statuses and their lock,
update, update_mode, checkout update), hosts_02 (install/uninstall, update_many, the CLI, run/send-file/tunnels,
reached_again), update_all (plan, hosts step), outdated --hosts, package_update (release, signatures, verified_tree),
image_refresh (build/keep/clean), allusers (copy check, sudo hand-over), make_dist, publish_release, release_notes.
Run live: a stand-in ssh to an isolated "remote" HOME (everything under /root/.cache, env -i on the remote side): hosts
add/list/test/run/install --user/uninstall --dry-run/update (newest, --version older, --allow-downgrade, back),
update --mode, outdated --hosts, update --all --dry-run --hosts, install --dry-run/--plan. No Podman here: no image
build or image_refresh run.

## Fixed

- F1 (medium) sandbox/hosts_01_installations_status.py:664 - `hosts update nas --version 0.2.90` (older than the
  installed 0.2.91) said "install.sh: ... --allow-downgrade installs it anyway"; `hosts update ... --allow-downgrade`
  was "unrecognized arguments" (a dead end, live). hosts update takes --allow-downgrade now (handed to the host's own
  update; refused with --from-here, --mode and for a checkout), the error names the whole command, and on a terminal
  the downgrade is asked once (No first, choice_asked) and done. Live: 0.2.91 -> 0.2.90 -> 0.2.91 on the stand-in.
  Tests: test_hosts_update_of_an_older_release_names_an_option_it_takes,
  test_an_older_release_is_offered_on_a_terminal_and_never_taken_unasked,
  test_allow_downgrade_is_refused_where_it_means_nothing.
- F2 (low) sandbox/outdated.py:823 - `outdated --hosts nas` listed under "on nas:" nas's commands as nas types them
  ("TAKE IT WITH: sandbox-ai mcp update fetch", "change: sandbox-ai defaults set ..."; live): typed here they act on
  this machine. Now `sandbox-ai hosts run nas -- ...` (via_host.rewritten). Test:
  test_outdated_of_a_host_names_its_commands_as_typed_here.
- F3 (low) sandbox/hosts_02_install_cli.py:1031 - `hosts update --all --json` (and `--mode M --json`) with no hosts
  printed a sentence on stdout (live). Now `[]`. Test: test_hosts_update_all_json_with_no_hosts_is_json.
- F4 (low) sandbox/hosts_01_installations_status.py:516 - update_mode read-modify-wrote hosts-status.json outside
  status_lock: a status the app's poll or another hosts update kept meanwhile was put back (R2B-5's race). Now under
  the lock. Test: test_the_update_mode_kept_for_a_host_never_puts_back_an_older_status.
- F5 (low) sandbox/update_all.py:737 - update --all --hosts a,b: when b's `update --all` could not be asked (hosts run
  raised), its error was a's output (`locals()` kept the loop's earlier err). Test:
  test_update_all_names_each_hosts_own_failure.
- F6 (low) sandbox/hosts_01_installations_status.py:720 - "nas: 0.2.91 -> 0.2.90 / installation: the user's own
  (.../versions/0.2.91)" named the folder of the version before (live). Now the new version's folder. Test:
  test_the_installation_an_update_names_is_the_new_version_s_folder.

## Kept (low, with why)

- K1 sandbox/hosts_02_install_cli.py (ls/test/update/uninstall) - with --json an error (no such host, a bad option)
  is a text line on stderr, exit 1: the same for every command (mcp-r1 K2); a CLI-wide decision, not this area's.
- K2 sandbox/hosts_02_install_cli.py:uninstall - `hosts uninstall nope --json` says "add --yes" before "no host nope":
  the order of two refusals, both right; with --yes it names the host.
- K3 sandbox/update_all.py:599 - the plan's host line always says "its own update, then:" also when that host is up to
  date (its step 1 is left out): the run does call its own update, which then says "up to date"; wording only.
- K4 sandbox/hosts_01_installations_status.py:update_terminal - a pip or package installation's terminal update runs
  with `sudo` (kind not user/checkout); reached only after --sudo was asked for and sudo wanted a password: the
  human's choice.
- K5 sandbox/hosts.py:installation - an install.sh data folder of a user outside /home, /root, /Users, /var/home with
  XDG_DATA_HOME=~/lib reads as a system installation (prefix ~): no such layout seen; install.sh's default is
  ~/.local/share.
- Not reviewed in depth (no live run possible here or no finding in a read): image_refresh (no Podman), doctor.py
  beyond hosts test, scripts/release.py's stages (maintainer's run; read the header, the redirect/token handling of
  publish_release and package_update - token only to its host, never over plain http but loopback).
