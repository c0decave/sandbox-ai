# Review 0.2.92 - security, round 3

Scope: a security pass over what this gate changed since v0.2.91 (75 commits): new code paths that handle secrets,
logins, network allowances, approvals and files from a sandbox; ssh/host routing (HOST:NAME forwarding in main.py:
on_host, mcp_on_host, net_placed_start, fix_for_host, host_run_here; hosts run's ran_there/passed_on); the web UI's new
parameters (allow_downgrade, the kits detach question, agent restart accept); the app's new actions. r1 (S1-S4, K1-K4)
and r2 (S5, S6) not repeated. Base work/0.2.92 (ea17e9f18). Tests: tests/test_review_092_security_r3.py,
projects/sandbox-ai-app/tests/test_review_092_security_r3.py.

## Findings

| # | Sev | Where | Scenario | Status |
|---|-----|-------|----------|--------|
| T1 | medium | sandbox/kits_live.py:946 (restart_agent), sandbox/workspace_review.py:507 (accept_start); web agent_restart, app kits_live_view.restart, kitctl cmd_restart_agent | restart-agent refuses while files the agent runs at its start changed in the workspace and lists them (`.mcp.json (added)`). The agent keeps running while the human reads the list (web page, app dialog, the CLI's question). It then writes `.claude/settings.json` with a SessionStart hook. *Accept and restart* sent a bare `--accept-workspace-changes`: the restart took the workspace as it was by then, the hook included, and accept_start saved that state as the start's record, so later restarts no longer named the hook either | fixed: the refusal's JSON carries `digest`, the SHA-256 of the listed changes including each file's current content digest. The app, the web page and the CLI's question accept with `--accepted-changes DIGEST`. If the changes are different by then, nothing is recorded and the new list is shown with its own digest. The comparison and the new record come from one look at the workspace. A host before 0.2.92 sends no digest, so the plain accept is sent as before. A bare `--accept-workspace-changes` typed on the command line still accepts what is there |
| K5 | low | sandbox/kits_live.py:974 (respawn after accept_start) | A process the agent left running in the sandbox writes a hook after the accepted record is saved but before the restarted agent reads its settings (the agent's boot, a second or so). The new agent loads it. The next restart names it, because it differs from the new record | kept: closing this would mean freezing the workspace across the agent's start. The window is the agent's own start-up |
| K6 | low | sandbox/kitctl.py:2595 (cmd_restart_agent) | `kits restart-agent START --accept-workspace-changes`, typed without having looked, still accepts whatever is there | kept: the human typed it and the option says so. The question flow on a terminal now passes the digest |

Read and attacked without a finding:
- Argument passing to ssh: hosts.remote_command quotes every word (shlex), REMOTE_ENV values have a fixed shape.
  mcp_on_host, net_placed_start and fix_for_host rewrite only a word that matches HOST:NAME (no leading `-`, HOST one
  of yours). `--fix` goes back only when the human gave it here.
- host_run_here / service_live.get_on_host: the file is written with O_EXCL (a link planted there refuses). A
  replacement goes through a temporary file. Only the human's FILE/--to name the path; the host's data is only the
  content.
- passed_on: the host's standard error reaches this terminal as it did with subprocess.run. In launcher.log it goes
  through the same redaction as any said text.
- json_failure / json_error: the error repeats standard error's last message, which the same reader already sees.
  launcher.log keeps it redacted, and the web audit log keeps requests, never answers.
- The home record in session archives (sessions r2): read_archive takes only regular files listed in the manifest,
  in a private staging folder. adopt keeps only a valid record. put_back checks every path with watched() and writes
  through O_NOFOLLOW folder fds with mode & 0o777, so a crafted record cannot write outside the HOME or set
  setuid/setgid.
- Web allow_downgrade: a boolean, asked through host-install; refused with from_here. The update terminal's
  allow_downgrade runs in a terminal the human watches.
- Web kits/plugins detach and service routes through live_json: refusals said, codes passed only as listed.
- approvals again_below_wildcards: answers only lookups that a wildcard the human added covers; one answered or gone
  is dropped.
- prepare_home's reused-HOME skip of --copy/--auth-file uses lexists only and never follows a link planted there.
  validate's check of TOOLCHAINS_TARGET and the --copy destination: no `..`, nothing absolute.
- DnsRelayedWho: the stub's ports are bound by the supervisor without SO_REUSEPORT/SO_REUSEADDR (network area: r1).

CLI probes with an isolated HOME and XDG folders: `kits restart-agent --help`, `--accepted-changes zz --json` (exit 2,
JSON error), `update --help`.
