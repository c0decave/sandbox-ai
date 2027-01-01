# Review 0.2.92 - web, round 3

Scope: what r1 (server: ARTEX console proxy, audit log, request framing) and r2 (the page in a browser, refusals as
JSON of services, kits, the agent restart, the browser, VPN, host update) did not cover - r2's class (a command that
prints its own refusal as JSON with exit status 1, read as the answer) swept through every web API handler
(sandbox/webui_0*.py: all 179 json_of/agents_json/file_json/mode_json reads and the 46 raw runs), the login and
session handling (expiry, logout, CSRF of every change), the WebSocket terminals (resize, close, reconnect, eight at
once), large lists and back/refresh on every page. Base work/0.2.92 (ce4455ac5). Tests: tests/test_review_092_web_r3.py.

Live: `sandbox-ai web serve` on 127.0.0.1 in an isolated HOME/XDG under /root/.cache, Chromium over CDP (a node
client), a host `nas` whose ssh is a stand-in running the remote command here, its sandbox-ai a stand-in answering
400 and 1500 sessions, 5000-line logs and an `attach` that reports its terminal size on SIGWINCH.

## Findings

| # | Sev | Where | Scenario | Status |
|---|-----|-------|----------|--------|
| W1 | medium | sandbox/webui_04_api_starts_agents.py:2192 (mcp_attach); app.js attachControls | MCP servers → *Attach to…* a kept start: `mcp attach NAME START --json` refuses with launcher.live_refused's own JSON, exit 1 (the start deleted meanwhile in another tab or the CLI; a running macOS start that takes it only with a restart). json_of took it as the answer: live, HTTP 200 `{"ok": false, "error": "nothing named gone-start runs ..."}`, the page toasted success "demo → undefined" | fixed: read as live_json - the refusal is said (502 with the host's words), `code: restart` becomes restart-needed (*Restart with it*); verified live |
| W2 | medium | app.js:2236 (logout) | *Log out* whose request failed was swallowed: with the token of an earlier login of this browser (two tabs, both logged in again after the session ended: the cookie names the later session) the POST got 403 page-outdated, and render() read /api/me with the cookie - the page showed itself logged in again, nothing said, the session alive. The service not reached: the login form shown over a session that lives on (a reload is logged in). Live: Log out, then /api/me 200 and a reload logged in | fixed: page-outdated ends the session the cookie names with its own token (GET /api/me, POST /api/logout again); any other failure but 401 is said (*Could not log out*, Try again) and the page stays; verified live (/api/me 401 after it) |
| W3 | low | app.js:3994 (logsCard read) | A start's Logs card with Follow: one read that failed (the host did not answer once) put its error there and never read again - Follow stayed ticked, the log stood still for good | fixed: the next read stays due; its words go once a read works |
| W4 | low | app.js:2492 (show) | An address without its host - a link or bookmark `#doctor`, the bare address - was made whole with a step of history of its own (`#doctor` → `#doctor@nas`): Back from the next page led to the same page again, and that press did nothing. Live: Back, Back from Logs → Doctor, Doctor | fixed: made whole in place (history.replaceState); another page or host stays a step of Back; verified live (Logs → Doctor → Help) |

## Kept

- K6 (low) GET routes are not CSRF-checked: none of the 132 GET routes changes anything (reads, dry runs, the ARTEX
  console's address); the session cookie is SameSite=Strict and every change needs the token and the Origin.
- K7 (low) 1500 sessions on one host: each 5-second poll costs the page 200-335 ms of script (400 sessions: none
  noticeable); the first draw 1.5 s, a Rename field keeps its focus and text across the polls. Usable; no change.
- K8 (low) a service restart ends every web login (sessions live in memory): the open terminals end with it and the
  login says "The session ended"; by design (r1: the record's fingerprint, idle and lifetime).

Read and attacked without a finding: every web handler's JSON reading - the shared `{"ok": false, "error", "status"}`
answer is left out by hosts.run for every command run by the service (verified for net, approvals, workspace,
devices, toolchain, limits, mcp detach, session, gc, folder, logs, canaries, kits, llm, presets, identities); the
commands with JSON of their own on a refusal (team, agents list/add/remove, service, browser, mode/pentest,
wizard trust --show, mcp copy, board import, keep, net cut's runs, mcp check/restart, privacy-check) are read by
their pages through `ok`, `error`, `problems`, `runs` or a status list; `mcp start` (with or without --for), kits,
plugins, toolchain, workspace and net allow through live_json/live_answer. The terminals live: eight open, the
ninth refused with *Close X and open it* for each, resize (SIGWINCH, 109x28 → 67x16), a hidden tab refitted when
chosen, typing, the session's end closing them (1008), a service restart. Back/forward and reload on all 29 pages
(page and host kept; no exception). The session banner, sessionEnded on a 401 poll, X-Background polls.
