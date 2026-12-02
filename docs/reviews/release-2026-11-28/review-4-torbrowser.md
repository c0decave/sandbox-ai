# Review 4: Tor Browser at run time and the browser's resize path (2026-11-28)

Branch `review/torbrowser-runtime` from `i18n/all` at 99e89d9d (0.2.50). Scope: the merge of `feature/browser-view`
(5099ded5, 76ececb8, b140980a, 42e6f389, ac6e1a4c). That covers four things. (1) Tor Browser's SocksPort
(127.0.0.1:9150 in the pod) is now open in every agent Tor start, guarded by group 951. (2) Tor Browser can be started
while the run goes on (`browser start NAME torbrowser`). (3) The display can be resized (`x11_size.py`, the size
request, Xvfb at 2560x1600, x11vnc `-xrandr`, the RFB client). (4) The session records which browser was chosen
(`browser_chosen`, `browser_preset`), and the web asks for confirmation. Every finding has a test that fails on
the original sources (`tests/test_review_torbrowser_runtime.py`, `projects/sandbox-ai-app/tests/test_review_torbrowser_runtime_app.py`,
and one each in `tests/test_browser_runtime.py` and `tests/test_web_browser_choice.py`). The lead decided findings
1, 2, 3 and 7 (below); all eight are fixed on this branch.

## Findings

| # | Severity | Kind | What | Proof | State |
|---|---|---|---|---|---|
| 1 | high | security | **The agent can become the X server of the sandbox's browser.** Abstract Unix socket names belong to the network namespace, and the agent shares the pod's. The browser's Xvfb runs with `-nolisten local`, so the agent cannot connect to it. But the agent can bind `@/tmp/.X11-unix/X42` itself (for example by running `Xvfb :42` in its own container, with no privilege). libxcb (bookworm's 1.15, as in the browser images) tries that abstract name *before* the file socket. From then on, every X client of the browser's container connects to the agent: the browser at each of its restarts (a closed window, New identity, a URL handed over, a display restart) and x11vnc at its start. The agent then sees and types everything. For Tor Browser, the agent drives "your" Tor Browser: an uninspected, unlogged way out past the connection proxy through 127.0.0.1:9150, which is exactly what the group-951 guard was meant to rule out. For Chromium and Firefox with control `human`, the agent reads what you type (passwords) and see. Because x11vnc also connects to the agent, the app's genuine frame can show a screen the agent paints. Present since the browser container exists; Tor Browser at run time makes it reachable in every Tor start. | `test_an_x_client_takes_an_abstract_socket_of_its_displays_name_before_the_servers_own_socket` (the cause, with this machine's libX11 1.8.4 / libxcb 1.15); the fix: `test_the_private_display_holds_its_abstract_name_from_before_xvfb_starts`, `test_the_private_display_is_not_started_while_another_process_holds_its_name`, `test_the_proof_fails_once_the_name_is_no_longer_the_runtimes`, `test_with_the_guard_a_real_x_client_reaches_the_servers_file_socket`, `test_the_browsers_runtime_says_a_refused_display_and_starts_no_browser_on_it[start,browser]`; app: `test_a_display_its_runtime_refused_is_said_and_not_waited_for`; live: `browser-x-socket-live` | fixed (design: below) |
| 2 | low | security | Tor Browser's SocksPort, with its firewall rules and kill-switch entry, opens in a Tor start in the mode `high` or `paranoid` too (`vpn.tor_browser_wanted` ignores the mode). Both modes refuse Tor Browser at a start and at run time, so the port is surface without a use there. The same holds under a policy that forbids `--browser`, with `--podman-url` and on macOS (Tor Browser is yours alone, and its view is this Linux host's only). | `test_a_strict_modes_tor_start_opens_no_tor_browser_port[high,paranoid]`, `test_a_policy_that_forbids_tor_browser_leaves_its_port_closed`, `test_where_the_browsers_view_cannot_be_shown_tor_browser_has_no_port`, `test_a_run_without_the_port_says_why_its_restart_helps` | fixed |
| 3 | low | text / correctness | A Tor Browser started while the run goes on says (`browser.TOR_BROWSER_NOTE`, the run-time start's notes) that "the connection log says once: Tor Browser, not inspected". Only a start with `--browser torbrowser` writes that record (`proxy.json` "tor_browser", `runtime.log_tor_browser`). The session's history says "not inspected" (`note_event`); the connection log did not. | `test_the_supervisor_records_a_tor_browser_added_while_it_runs`, `test_the_start_and_the_run_time_record_are_the_same`; e2e: `tests/test_browser_runtime.py::test_tor_browser_starts_while_a_tor_run_runs_its_socks_port_ready` (the record in the connection log through the real supervisor's control socket) | fixed |
| 4 | low | correctness / DoS | DeepSeek Harness with `--browser torbrowser`: `dsh_session_browser` handed DSH's web UI URL (pod loopback) to Tor Browser, which cannot reach it (only Tor's SocksPort; tor refuses an internal address). The runtime also starts Tor Browser anew for each URL handed over, so the sandbox's side (the browser socket, `dsh.BROWSER_OPENS` = 5 times) could close the human's Tor Browser and its tabs. | `test_dsh_hands_its_web_ui_to_chromium_or_firefox_never_to_tor_browser` | fixed |
| 5 | low | security (DoS of the app / launcher) | The VNC folder is the browser container's to write too (a page that took the browser over). The launcher and the app wrote each request through a temporary file of a guessable name (`.size.req.PID`, `.open.url.PID`, `.new-identity.PID`) opened without `O_EXCL`. A FIFO put there held the write, and the app's window, forever. `display.json` was checked and then read by name, so a FIFO swapped in between held the app's poll the same way. | `test_a_request_never_waits_on_a_fifo_the_browsers_container_put_in_its_place[size.req,open.url,new-identity]`, `test_the_display_state_is_never_read_from_a_fifo`; app: `test_a_size_request_never_waits_on_a_fifo_at_its_temporary_name`, `test_a_new_identity_never_waits_on_a_fifo_at_its_temporary_name`, `test_the_display_state_is_never_read_from_a_fifo_swapped_in_after_its_check` | fixed |
| 6 | low | security | `browser start` (CLI, app, web) leaves the defaults out of its own options (no `--browser-control human`, no `--browser-profile fresh`, no security level). The project file the start read is merged *before* them (`merge_config`: the command line wins only where it says something), so a file with `--browser-control agent` replaced the human's "you drive it". Chromium then came with DevTools for the agent, while the app's question, the terminal's numbered choice and the web's confirmation had said "you". (A file the agent writes later is not obeyed: `mcp.start_arguments` uses the file the start read.) | `tests/test_browser_runtime.py::test_the_humans_choice_of_who_drives_it_is_not_the_project_files[given0,given1]` | fixed |
| 7 | low | text | Web, running start, "Start its browser now": when the session predefines a kind chosen earlier with the agent driving it (`browser_chosen` {"control": "agent"}), the control list still offers "Its own (else you only)", and the confirmation names no driver. The browser starts agent-driven (said only in the answer). The confirmation itself is still asked (NEEDS_CONFIRM "browser-start"). | `tests/test_web_browser_choice.py::test_a_session_whose_own_browser_the_agent_drives_names_the_driver[agent,both,human]` | fixed |
| 8 | low | security (DoS of the app) | The app's RFB client took any display size up to 8192x8192 (`MAX_SIZE`). The browser's display never exceeds 2560x1600 (its Xvfb is started at that size), but a server that names more (a container taken over by a page) made the app allocate 256 MiB per DesktopSize message, as often as it sent one. | `test_the_viewer_refuses_a_display_larger_than_the_browsers_can_be` | fixed |

Also fixed (from the lead's run, `tests/test_error_lines.py::test_no_message_goes_through_the_names_printable`): the app's New identity error went through `printable()` (a name's escaping) instead of `printable_text()`; no other message of the browser's new code does.

Proofs before the fixes (each run against i18n/all's code from this worktree): see "Tests" below.

## The fixes

**revtb 1, the browser's display (lead's decision: close it for all three browsers).** The runtime holds the name.
This is neither a relay (option A) nor a cookie (option B):

- `runtime.hold_display_name` binds `@/tmp/.X11-unix/X42` itself **before Xvfb starts**, and holds it for as long as
  the browser's runtime runs. It is bound and **never listening**. The runtime is the first process the container's
  PID 1 (`pid1.py`) starts, and the container ends with it.
- An X client's first try, the abstract name, is therefore refused (`ECONNREFUSED`). libxcb then goes on to the file
  socket `/tmp/.X11-unix/X42` (libxcb 1.15 `_xcb_open`: it falls back on `ENOENT`/`ECONNREFUSED` only). That socket is
  in the container's own `/tmp`, a tmpfs of its mount namespace, which no other container reaches.
- No other process can bind the name while it is held (`EADDRINUSE`). The agent's connection there is refused.
- Xvfb keeps `-nolisten local`, so it has no abstract socket of its own.
- There is nothing to impersonate and no way in: the agent can neither listen where the clients look first nor
  connect to anything but the refusing guard.
- A cookie (B) would not have closed it. A client that reached the agent's listener would have sent the cookie to the
  agent, and with an abstract listener of Xvfb's the agent could then have used it to reach the real display. A relay
  (A) costs a copy of every X message. With the guard, a cookie is not needed at all.

How it is proven and refused:

- **Taken already** (the agent bound the name before a browser started while the run goes on): `start_gui` raises
  `DisplayTaken` before anything runs. Nothing of the display starts and no browser starts. `display.json` says
  `"refused": true` and why: "a process of the sandbox's pod holds the name of this display's X socket
  (@/tmp/.X11-unix/X42) - the agent can, ...". The container's log says it, `browser status` (text and `--json`
  "display") says it, and the app's view says "Its display was not started: ..." at once, without waiting for a VNC
  socket and without connecting anywhere (en/de/pl/fi).
- **Proven** after each start of Xvfb before x11vnc connects, and before every start of the browser and of a second
  Chromium handing a URL over (`runtime.prove_display`): the guard is still bound to the name, a connection there is
  refused, and Xvfb answers on its file socket. Otherwise the same refusal follows.
- There is no race: the name is held from before Xvfb until the runtime ends, Xvfb's restarts included (the same
  guard), so nobody else can ever listen there while a client connects. `x11_size.py` connects to the file socket
  only.

**The other displays.** The agent's own display (`--gui`, `--gui-vnc`: Xvfb `:99`, started by the supervisor in the
agent's container before the agent) keeps its abstract socket and needs no guard. Every client of it is the agent's
or x11vnc's view of the agent's own screen. An agent that took `:99` would only show its own windows, which it does
anyway, and it can connect to that display already. The browser's display is the only X display of ours whose
clients are not the agent's and which shares a network namespace with an agent. No other Xvfb exists (Cairn's
browser is the browser container; ARTEX has none).

**The follow-up, option C (not built): Tor Browser in a network namespace of its own.** Tor Browser's processes would
run in a network namespace without the pod's: its abstract names would be its own, it would have no TCP at all, and
127.0.0.1:9150 and group 951 would leave the pod. It needs:

- tor `SocksPort unix:/run/tor-browser/socks` (with Tor Browser's flags) in a folder that only the Tor container and
  Tor Browser's container mount, made per run beside the run's directory (never the agent's);
- Firefox's `network.proxy.socks` = `file:///run/tor-browser/socks` and `TOR_SOCKS_IPC_PATH`, which Tor Browser
  supports for its own tor;
- the container started with `--network none`. Then the kill switch can no longer hold its traffic in the pod's
  table: the Tor container must cut that socket (tor's `SocksPort` closed, or the folder's socket removed) at `net cut`;
- a live check that Tor Browser 16 takes a Unix SocksPort with TOR_PROVIDER=none, and that `net cut` still stops it;
- the firewall's 9150 rules, `TOR_BROWSER_GID`, `services.reserved_gids` and `net.own_port`'s 9150 branch removed
  afterwards.

**revtb 2.** `vpn.tor_browser_wanted` is false in the modes high and paranoid, under a policy that forbids `--browser`
or `--browser=torbrowser`, with `--podman-url` and on macOS (besides an MCP server's and a helper's sandbox). That
covers run.json `tor_browser_socks`, the kill switch's entry, the torrc and the firewall rules. Bubblewrap has no VPN,
hence never a Tor start. A run raised to high later keeps its port, which is harmless because the guard holds. A run
started without the port is offered the restart, which says why.

**revtb 3.** `browser start NAME torbrowser` sends `"tor_browser": {"socks_port": 9150}` with the supervisor's op
"component". The supervisor (`component_control`) checks the port and writes the proxy's own record
(`runtime.tor_browser_record`: "Tor Browser, not inspected", plus `"added": true`) into the run's connection log,
through its Taint under the log's lock.

**revtb 7.** The web names the driver of the session's own browser in the control list ("Its own: The agent") and in
the confirmation ("Start a browser beside NAME now, driven by the agent? Whatever you sign in to there, the agent
can use."), and sends the control. en, de, pl and fi.

## Checked and found sound

- **Port 9150 at the packet level.** In the agent table's output chain, the rules come after the cut chain and before
  `oifname "lo" accept`, the mode chain, the redirect passes, the run-time chain, the allow-list and `allow_all`.
  `net allow --allow-tcp 127.0.0.1:9150`, `--allow 127.0.0.0/8`, `--egress-all-allow` and the profile egress-all
  therefore cannot open it. `--allow-host-port 9150` is refused at a start (`validate_tor`, `check_tor_browser`) and
  while it runs (`net.own_port` with run.json `tor_browser_socks`). IPv4-mapped IPv6 is matched by `ip daddr` (the
  packet is IPv4). tor binds 127.0.0.1 only, so ::1, 127.0.0.2 and the pod's own address reach nothing. Answers on
  9150 other than tor's (uid 950) are reset. Only a process with CAP_NET_ADMIN can mark a packet past the table.
- **Who has group 951 (fsgid, as `meta skgid` reads it in the user namespace of the pod's infra container).** Only Tor
  Browser's container (`--user 0:951`, no capabilities, no-new-privileges). The other parts are:
  - the agent: uid 0 after Firejail's `--caps.drop=all --nonewprivs`, so no setgid and no setgid binary;
  - the proxy: 1:1;
  - tor: 950:950, per `Containerfile.tor`;
  - Chromium/Firefox: 0:0;
  - Cairn: 0:0;
  - ARTEX: 1000:1000;
  - services: refused behind Tor altogether; besides that, gid 951 and port 9150 are refused, and a service is proven
    in the pod's user namespace;
  - `--nested-containers`: refused behind Tor, and 951 is reserved in its map anyway;
  - no `--group-add` anywhere; Bubblewrap has no VPN, hence no Tor and no Tor Browser;
  - MCP servers and helpers: no port of their own (`tor_browser_wanted`), and their own sandboxes do not reach the
    agent pod's loopback.
- **No rebuild loses the guard.** `net cut`, `sandbox-ai mode` and `net allow` fill their own chains. Nothing flushes
  the output chain. `resume --restart` is a new start, and `validate_tor` adds the rules again.
- **The kill switch.** `cut_mode_rules` drops 9150 in remote, api and all, open connections too. Local keeps it
  (only the local network is cut).
- **Stream isolation.** tor never puts streams of different listeners on one circuit (no `SessionGroup` in the torrc),
  so the agent's TransPort/SocksPort traffic and Tor Browser's never share a circuit. Tor Browser's own per-site SOCKS
  credentials isolate further (`KeepAliveIsolateSOCKSAuth`). They share the guard and the one tor process (load
  timing is a side channel only). ControlPort is 0: the agent cannot send NEWNYM or read circuits.
- **An older run.** No `tor_browser_socks` in run.json means a restart is offered (`tor_browser_refusal`); nothing is
  half-made.
- **The image.** sha256 pinned per architecture, then gpgv with `--status-fd`: VALIDSIG must name the pinned primary
  key (BADSIG, ERRSIG, REVKEYSIG, NO_PUBKEY refused), and the key file is pinned by sha256 and fingerprint. Members
  outside `tor-browser/`, absolute paths, `..`, devices and links that leave are refused. Set-ID bits are cleared, its
  own tor and pluggable transports removed.
- **The environment.** `TOR_PROVIDER=none`, `TOR_SKIP_LAUNCH=1`, the policies DisableAppUpdate, DisableTelemetry and
  ExtensionUpdate false (in the read-only image, so no page can change them). No CA of the run. No DevTools, no
  `--marionette`, no remote-debugging argument. `--browser-control agent|both` is refused.
- **The leftover rule.** The run-time start goes through `services.start_member`, which removes a half-made container.
- **The size request.** Bounds are checked on both sides. A link in the folder is refused by the runtime. The agent's
  container has no mount of the VNC folder (Firejail blacklists the agent's own VNC_DIR; the browser's folder is
  beside the run's directory on the host). `x11_size.py` connects to the file socket only, never the abstract name.
- **`browser_chosen`.** Only the launcher writes it (`remember_choice`, after a human's `browser start`). session.json
  lies in the session's folder, whose `home/` alone is the agent's HOME. A project file cannot set it, and a file the
  agent changes during the run is not obeyed (`started_project`).

## Only a live check proves

- **revtb 1 on real Podman: `browser-x-socket-live`** (`tests/test_browser_live.py::test_live_the_agent_cannot_take_the_browsers_display`).
  The agent holds `@/tmp/.X11-unix/X42` first. `browser start NAME chromium` then starts no display and `browser
  status` says why, and nothing of the browser's container connects to the agent. Once the agent lets go, the next
  browser's runtime holds the name: the agent's connection is refused and its bind fails (98). Before the fix, the
  same agent got the connections of the browser and x11vnc.
- **With `--browser-control agent|both`.** Chromium's DevTools `Browser.setDownloadBehavior` can download into
  `/sandbox-browser/vnc` (`size.req`, `open.url`), so "only you and the browser's container write the VNC folder" means
  "and the agent, where it drives Chromium". The effect is small (a size within the bounds, a URL it could open
  anyway).
- **Tor Browser 16.0.1 opens no listening socket** (Marionette or remote debugging), checked with `ss -ltnpu` in its
  container. Through the shared loopback the agent could send into one, one way (the group's answers are refused).
- Whether tor answers SOCKS on 9150 only for Tor Browser's container, from the first packet. The rules are in the
  table before the agent's first process; their effect needs the kernel.
- The memory at 2560x1600: Xvfb, x11vnc and Tor Browser under the container's 2 GiB.

## Tests

**Each new test fails on the original sources.** A detached worktree at 99e89d9d (i18n/all before this branch), with
only this branch's test files copied in:

```text
tests/test_review_torbrowser_runtime.py and the new tests of test_browser_runtime.py / test_web_browser_choice.py:
  21 failed, 5 errors, 6 passed
  failed: test_the_browsers_runtime_says_a_refused_display_and_starts_no_browser_on_it[start,browser],
    test_a_strict_modes_tor_start_opens_no_tor_browser_port[high,paranoid],
    test_a_policy_that_forbids_tor_browser_leaves_its_port_closed[forbid0,forbid1],
    test_where_the_browsers_view_cannot_be_shown_tor_browser_has_no_port, test_a_run_without_the_port_says_why_its_restart_helps,
    test_the_supervisor_records_a_tor_browser_added_while_it_runs, test_the_start_and_the_run_time_record_are_the_same,
    test_dsh_hands_its_web_ui_to_chromium_or_firefox_never_to_tor_browser,
    test_a_request_never_waits_on_a_fifo_the_browsers_container_put_in_its_place[size.req,open.url,new-identity],
    test_the_display_state_is_never_read_from_a_fifo,
    test_browser_runtime.py::test_the_humans_choice_of_who_drives_it_is_not_the_project_files[given0,given1],
    ::test_tor_browser_starts_while_a_tor_run_runs_its_socks_port_ready (no record in the connection log),
    ::test_tor_browser_in_a_tor_run_of_an_older_sandbox_ai_offers_the_restart (the new text),
    test_web_browser_choice.py::test_a_session_whose_own_browser_the_agent_drives_names_the_driver[agent,both]
  errors (runtime.DISPLAY_GUARDS, hold_display_name and prove_display do not exist there): the five guard tests
  passed (they hold on the original too): the cause's proof (an X client takes the squatter's abstract socket),
    the medium Tor start's port, the policy cases that keep it ([--browser=chromium], [--cairn], []), the web's human case
projects/sandbox-ai-app (the same worktree): 7 failed, 1 passed
  test_review_torbrowser_runtime_app.py: all 5 failed (FIFO x3, the 8192x8192 display, the refused display);
  test_error_lines.py::test_no_message_goes_through_the_names_printable and
  test_no_flash.py::test_no_widget_of_the_app_is_shown_before_it_has_a_parent (the lead's two) failed
```

**On this branch** (each one pytest process, `--basetemp /root/tt-revtb/...`, memory below 45 %):

- Browser and Tor Browser files: `test_review_torbrowser_runtime`, `test_torbrowser`, `test_torbrowser_e2e`,
  `test_browser`, `test_browser_display_size`, `test_browser_loopback`, `test_browser_runtime`,
  `test_browser_runtime_e2e`, `test_browser_callback_e2e`, `test_browser_callback_relay`, `test_browser_matrix`,
  `test_dsh`, `test_hotfix_browser`, `test_security_review_services`, `test_verify_tor_browser`,
  `test_web_browser_choice`, `test_live_gaps_script`: 465 passed after one fix of a new test. The libX11 test had used
  the fixture that stands in for `subprocess.Popen`, which ctypes' library lookup calls.
- `test_services`, `test_killswitch`, `test_net`, `test_net_proposals`, `test_net_reach`, `test_vpn`,
  `test_vpn_during_run`, `test_vpn_tor`, `test_nested_containers`, `test_option_help`, `test_completion`,
  `test_docs_every_option`, `test_main_help`, `test_agent_sandbox`, `test_security_review_isolation`,
  `test_security_review_seccomp`: 924 passed, 3 skipped.
- `test_agent_sandbox_contracts`: 3 failed, then 3696 passed. The new runtime functions got their happy/sad/edge
  contracts (`abstract_x_name`, `hold_display_name`, `prove_display`, `tor_browser_record`), and
  `test_dsh_session_browser`'s stand-in browser module got `is_tor_browser` (and a Tor Browser case).
- `test_feature_matrix`, `test_web`, `test_web_l10n`, `test_web_browser_choice`: 2033 passed.
- App, offscreen: `test_review_torbrowser_runtime_app`, `test_browser_click`, `test_browser_frame`,
  `test_browser_start_app`, `test_browser_view`, `test_torbrowser_view`, `test_error_lines`, `test_no_flash`,
  `test_review5`, `test_explanations`: 116 passed. `test_operator_*` (7 files), `test_i18n`, `test_i18n_languages`,
  `test_dialog_sizes`, `test_l10n_layout`: 227 passed.
- Python 3.9 (`/root/venv39`): `test_review_torbrowser_runtime`, `test_torbrowser`, `test_browser`,
  `test_browser_display_size`, `test_browser_runtime`, `test_vpn_tor`, `test_killswitch`, `test_web_browser_choice`,
  `test_live_gaps_script`: 442 passed.
- The four checks: `i18n_coverage --check`, `i18n_web_from_app pl fi`, `export_web_help --check`, `gen_skills --check`:
  all 0.
- After merging i18n/all (fc8584b1 and the release 7a6b7e9a, the lead's fixes of the complete run): the browser, Tor
  Browser, VPN, kill-switch, services, net, web and live-preset files again (997 passed), the four checks again (0),
  and the app's browser, Tor Browser, error-lines, no-flash, review5, explanations, live-regressions-browser and i18n
  files again (134 passed).
