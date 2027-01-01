# Performance round 0.2.92 - area web, round p1

Measured in an isolated HOME/XDG under /root/.cache: the real `sandbox-ai web serve` (its commands for this machine
spawned for real) and the same service with a stand-in runner answering 1500 starts on one host (and 300 open
questions for the Approvals page), driven by the sandbox's Chromium over CDP (a node client: Performance metrics,
the CPU profiler, a trace, MutationObserver records). Service CPU from /proc/PID/stat (with its reaped children),
RSS/HWM from /proc/PID/status. Interleaved A/B of the Sessions page's poll: 6 alternating runs per side, 5 polls each.

## Measured (base)

| what | cost | what costs |
|---|---|---|
| Sessions page, 1500 starts: each 5-s poll | 330-450 ms main thread (quiet machine), median 685 ms under load; layout 60-90 ms; 3351 new nodes per poll | the 1116 fold buttons drawn again (clear + a new span, 3 attributes) and the host's header texts set again with the same words: every poll laid the whole 2616-row table out anew. Script itself 30-40 ms |
| Sessions page, 1500 starts: first draw | 2.3-3.2 s (layout 870 ms, paint+prepaint 1070, style 360, script 640: startRow/svgIcon) | ~190k nodes (70 per row: icon buttons with SVG) |
| Terminals page, 1500 starts (1000 running): each poll | 12-31 ms | kept table (unchanged: not drawn) |
| Approvals page, 300 open questions: each poll / each 1-s tick | 10-25 ms / 5 ms + 10-30 ms layout | countdowns change every second (needed); class writes are noise (A/B: no difference) |
| A tab in the background, per minute | 12x `approvals list --json` + 6x `safeguards --json --tail 500` (local: 61 + 79 ms CPU each) | the safeguards read only feeds toasts, which a hidden tab shows nobody |
| Service per request (stand-in runner) | /api/me 0.3 ms, /api/approvals 1.7 ms, /api/hosts/local/starts (1500 starts, 470 KB) 13 ms, /api/starts 17 ms, /static/app.js (1.3 MB, read + SHA-256) 3.7 ms | json loads/dumps of the host's answer; nothing above 10% that is ours |
| Service per poll (real commands, this machine) | approvals 61 ms, list 74 ms, safeguards 79 ms CPU | each is one `sandbox-ai` process (interpreter ~28 ms + the command's own parser and reads) |
| Service RSS over hours | idle 26 MiB; 40 logins 28.2 -> 28.4 MiB (HWM 61: scrypt's 32 MiB per login); 1350 polls of 1500 starts 62.1 -> 62.1 MiB | no growth: sessions, limiter, FanOut, SAID_FIXES/FIXES_SEEN/DOCTOR_SEEN, PASTED_STATES all bounded or expiring |
| web-r1..r3 additions (Origin/Content-Length checks, connection caps, upload binding per login, audit masks, live_json reads) | < 0.1 ms per request | per-header Deadline/Reaper wake-ups: ~20 per request, negligible |

## Changed

- sandbox/web/app.js showFold(): a fold that says what it says already is left as it is (button.foldShown);
  hostHeader(): its where/counts/answer texts, class and title written only when they change (keepText).
  Sessions page, 1500 starts, each 5-s poll: 330-450 -> 32-132 ms (quiet), median 685 -> 278 ms under load
  (A/B, 30 polls each); layout 60-90 -> 0-2 ms; 3351 -> 0 new nodes per poll. A changed start, a fold click and
  a host's new counts are still written at once.
- sandbox/web/app.js pollSafeguards(): a tab in the background reads no safeguards (flag safeguardsMissed); shown
  again (visibilitychange: startsShownAgain), it reads them at once. Background tab: 18 -> 12 commands per minute
  on its host (live: 21 s hidden asked 4x approvals and no safeguards; shown again, safeguards within 1.5 s).
- Guards: tests/test_perf_092_web_p1.py (an unchanged poll writes no attribute or text into the starts table and
  keeps every fold's drawing; a change is still written; a fold click says it; a hidden tab reads no safeguards,
  one read when shown again, every other poll after).

## Left, and why

- The first draw of 1500 starts (2.3-3.2 s): the browser's layout/paint of ~190k nodes. Only fewer nodes would help
  (rows drawn as they scroll into view, buttons made on demand) - a rewrite of the table, not a round's change;
  cloning the icons instead of building them would save ~150 ms of 2.5 s (< 10%).
- The commands of the polls themselves (`approvals list`, `list`, `safeguards`: 25-40 ms of their own over the
  interpreter's start): their parsers and reads are the CLI's and the approvals' code (other areas' rounds).
- The starts page asks 9 lists each time it is drawn (the new start's form: llm, presets, categories, vpn, mcp,
  models, llm recommend; schedules; the list): reusing them across visits would show stale lists (a preset just
  added); deferring the Schedules list to its tab saves one command (~10%) at the price of a wait on that tab - kept.
- Static files: read and hashed per request (3.7 ms for app.js, 304s too); caching them costs ~2.7 MiB of RSS for
  ~8 ms per page load - not worth it. No compression: a transport change for a one-time 2.6 MB load (304s after).
- Two tabs poll approvals separately (FanOut shares only a request in flight): sharing a result younger than a few
  seconds would halve that with two tabs, but changes how fresh each tab's list is - kept.
