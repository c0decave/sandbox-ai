# Review 0.2.92 - web, round 2

Scope: what r1 (server side: ARTEX console proxy, audit log, request framing) did not cover - the page (app.js) in a
real browser: every page on this machine and on a host, the Sessions row actions (several at once), the Resources
card (limits with Keep, kits, services, browser, agents), the MCP page, the Hosts page's update, XSS of names and log
lines, error display, and the refusals the commands print as JSON reaching the page. Base work/0.2.92 (a7c07851a,
merged up to 1e67fb682). Tests: tests/test_review_092_web_r2.py.

Live: `sandbox-ai web serve` on 127.0.0.1 in an isolated HOME/XDG under /root/.cache, Chromium over CDP (the
Playwright MCP's browser has its own loopback: refused), a host `nas` whose ssh is a stand-in that runs the remote
command here with its own HOME/XDG, its sandbox-ai a stand-in answering chosen JSON and handing the rest to this
worktree's sandbox-ai.

## Findings

| # | Sev | Where | Scenario | Status |
|---|-----|-------|----------|--------|
| F1 | medium | sandbox/webui_04_api_starts_agents.py:2499 (service_restart), :2508 (service_files), :2513 (service_logs); app.js:1610, :1621, :1644 | What runs → a service: the host's `service restart|files --json`, `logs RUN --service --json` refuse with their own `{"ok": false, "error", ...}` (exit status 1: the start stopped meanwhile, no such service). agents_json handed it on as the answer: live, Restart toasted "✓ The service db was restarted", Logs… showed an empty log without a word, Captures… said "Its services wrote no files yet." | fixed: read as live_json (the refusal said, with Try again) |
| F2 | medium | :2337 (kits_live_detach); app.js kits Take out… | Take out… of a skill of a kit the start keeps: `kits detach --json` refuses naming `--this-run` / `--whole-kit` as JSON, exit 1. json_of took it as the answer: the page toasted "one taken out of web" and never asked its "Only this run / The whole kit" question (review 2026-12-02 r5-5's fix only ever fired on an exception); any other refusal (plugins detach too) read as done | fixed: live_json - the refusal reaches the page's catch, which asks; verified live |
| F3 | medium | :2368 (agent_restart); app.js:6730 (restartInside) | Start the agent again (after a kit or an MCP server that needs it): `kits restart-agent --json` refuses when files the agent runs or reads at a start changed in the workspace (G-02: maybe planted by the agent), `{"ok": false, "code": "workspace-changes", "changes"}`. The page toasted "✓ The agent of web started again": nothing was started, the changed files never shown, and the service's `accept_workspace_changes` was reachable from no button (dead end) | fixed: the files are named in the card, *Start it again with these changes…* asked first (Cancel the focus) sends accept_workspace_changes; any other refusal is said. Verified live |
| F4 | low | :2465 (browser_stop); app.js "Stop it and start this one" | The browser's stop refused (`{"ok": false}`, exit 1): the page went on to start the new browser, which refused again with "has a browser already" - the same offer again, the stop's reason never said | fixed: live_json, "Could not stop the browser" with why |
| F5 | low | sandbox/webui_03_api_settings_presets_images.py:1454 (vpn_show) | A VPN profile removed meanwhile (another tab, the CLI): Show/Change… rendered `{"ok": false, "error": ...}` as the profile's facts | fixed: live_json |
| F6 | low | app.js:839 (confirmIn) | A question answered (Yes, stop it): while its action ran (a stop: up to minutes) its Cancel stayed live; clicking it cancelled nothing but put the row's buttons back - Pause, Delete, Rename beside the stop that still ran (the desktop app holds the row) | fixed: Cancel is held with Yes until the action ends |
| F7 | low | app.js:14336 (MCP startForm) | Start… of an MCP server hosted on the internet or reached at its endpoint offered Backend and VPN profile; with a VPN `mcp start` refused "runs under Bubblewrap only ... add its Podman form" (no container of it runs). 0.2.92 took those fields out of the app's forms for such servers | fixed: not offered for them |
| F8 | medium | :855 (update_host); sandbox/webui_05_server_handler_cli.py:150 (terminal kind update); app.js:12971 (updateHost), Update all (hand-over from app1 r2) | A host's update refused an older release (`"fix": "downgrade"`): the Hosts page showed "... sandbox-ai hosts update nas --allow-downgrade installs it anyway" - a line to copy, nothing to click | fixed: the refusal without the line, *Install the older release…* asked first (Cancel the focus) sends `allow_downgrade` (confirmed as host-install; refused with from_here); the sudo terminal takes it too; Update all asks once for all hosts that refused. Verified live |

## Out of area (reported, not changed)

- cli: `sandbox-ai hosts run nas -- stop alpha --json` with the host's command failing prints two documents on
  standard output - the host's `{"ok": false, "error": "alpha: ...", "status": 1}` and then this side's
  `{"ok": false, "error": "", "status": 1}` (empty error). The web never runs `hosts run` (hosts.run in process, which
  leaves the shared answer out), so the page is not affected; a program reading `hosts run ... --json` is.
- mcp: `mcp start --vpn P rem` of a remote server says "runs under Bubblewrap only ... Add its Podman form" - misleading
  for a server with no container at all (F7 keeps the page from asking it).

## Kept

- K4 (low) the page's failure text repeats the command ("sandbox-ai stop failed on nas (exit status 1)." then
  "sandbox-ai stop on nas: exit status 1: sandbox-ai stop: ..."): the page's words plus the service's detail is the
  design of errorNotice (errors first); short enough, one notice.
- K5 (low) web parity gaps that are features, not bugs: no multi-select/Stop all on the web's Sessions, no /tmp size in
  the Resources card's limits (the app has none either; the CLI's `limits --tmp-size` offers the restart).

Read and attacked without a finding: every page on this machine and on a host loaded (no error but the real ones -
podman missing, no malicious-package list), names, workspaces, MCP names and command words with `<img onerror>` /
`<b>` shown as text everywhere (el() only, no innerHTML, safeUrl links, t() one pass), the Sessions rows while another
row's action runs (a row is rebuilt only when its signature changes: the busy button stays held), the Resources card's
limits with Keep (disabled without a kept start or on an older host), the monitor's "not measured" cells and texts
(monitor.py's four texts all mapped), the shared `{"ok": false, "error", "status"}` answer of cli-r1 (left out by
hosts.run, run_with_file, run_lines, run_with_stream for every reader of the service), the commands that print their
own refusal JSON (net allow|revoke through live_answer, kits|plugins attach through live_json, agents add, browser
start, service add/remove, team: their pages read `ok`).
