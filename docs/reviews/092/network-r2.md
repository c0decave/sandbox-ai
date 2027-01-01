# Review 0.2.92 - network, round 2

Scope: away from r1's DNS stub. I looked at the supervisor's live changes (RuntimeNetwork.change, relays, TLS
settings), the approvals' allow, deny and ask-again paths (ApprovalBroker.control/_apply, SynWatch groups), net
allow/revoke/cut/peek/show and their HOST:NAME dispatch (main.on_host), the SYN gate and dial-first chains (gate_parts,
the launcher's proxied chain order), host ports and inbound (pasta -T/-t), the WireGuard kill switch and routes, and
the canary search of request bodies. Base: work/0.2.92 (bbe6b9c8e). Method: reading the code, then for each finding an
in-process proof with the real RuntimeNetwork/ApprovalBroker/control_server/proxy (nft replaced by a recorder), a
failing test first. No Podman here, so there was no live sandbox.

## Findings

1. medium, FIXED - runtime_13_mode_killswitch_control.py:724 (RuntimeNetwork.change): the TLS settings
   (`--no-inspect`, `--upstream-ca`) were set before the host-port relay ran. When the relay refused (a port the start
   forwarded already, more than RELAY_PORTS, a relay socket error), the request was refused but self.tls kept the new
   host. Scenario: `net allow RUN --no-inspect internal.example.com --allow-host-port 8080` with 8080 given at the
   start -> "host port 8080 is forwarded since the start already". The next change of the run (any approval)
   then wrote `tls.no_inspect: [internal.example.com]` into the proxy's allow file, so that host's TLS passed
   unopened and `net show` listed it. The same failure path also lost the no-SSH mark of an approved destination.
   Fix: TLS is checked first, assigned after the relay, and restored with no_ssh on failure. Tests:
   test_an_allow_refused_for_its_host_port_passes_no_tls_unopened_later,
   test_an_allow_that_fails_keeps_the_ssh_refusal_of_an_approved_destination.
2. medium, FIXED - runtime_14_approvals_publish.py:1053 (ApprovalBroker.control deny/forget): "Allow for the run" of
   a SYN gate question for an address opens every port the question showed (_apply, group_ports). `approvals deny ID`
   and ask-again revoked only `details["port"]`. The launcher's proxied chain runs `jump gate` before `jump refused`,
   so the other ports stayed open in the firewall and in the proxy's allow-list, while the answer said "its
   connections are refused again". Scenario: a question for 203.0.113.7 ports 22, 80, 8080, allowed for the run, then
   denied -> 80 and 8080 still allowed (network.allows True). Fix: revoke every group port. Test:
   test_a_deny_of_a_scan_question_allowed_for_the_run_closes_every_port_it_opened[deny|forget].
3. medium, FIXED - net_03_relay_parser_keep_main.py:1552 (net main, revoke): `net revoke --allow-host-port 8080`
   for a port the start forwarded (pasta -T, not a supervisor relay) exited 0, printed the run's table and changed
   nothing. The port stayed reachable. A port never relayed also "worked". This is the class r5 M2 fixed for
   --allow-tcp. Fix: refused through started_refusal, with the restart without it (`--drop-option
   --allow-host-port=8080`, code "restart") where the start's options gave it; a port that was never relayed gets "was
   not relayed during this run". Tests: test_revoke_of_a_host_port_its_start_forwarded_is_refused_with_the_restart,
   test_revoke_of_a_host_port_nothing_relayed_is_refused, ..._relayed_during_the_run_still_works.
4. low, FIXED - runtime_14_approvals_publish.py:2087 (CanaryMatcher.scan): when a gzip or deflate body's stream broke
   (zlib.error), everything after the break went out unsearched, even while the run blocks canaries and refuses an
   unsearchable br/zstd body (the user's P5 decision). Scenario: body = 2 junk bytes + gzip(token) with
   `Content-Encoding: gzip`: before, 201 and no canary event; a server that skips the junk unpacks the token. Fix:
   scan calls `unread` where the stream breaks, and canary_unread_found refuses it under the block (403, "stream
   breaks part of the way"). With canaries=report or the block off it passes, recorded `canary_unread: "gzip
   (broken)"`. A model-provider request is never held. Tests:
   test_a_canary_token_behind_a_broken_gzip_stream_does_not_pass_the_block (real proxy, end to end),
   test_the_scan_calls_unread_where_the_stream_breaks.
5. low, FIXED - main.py:1260 (on_host, placed_start): a net start given as HOST:NAME was recognised only right after
   the subcommand. `net allow --allow-host example.org nas:web`, `net cut --only nas:web all`, `net peek --part agent
   nas:web on`, `net show --json nas:web` and `net stop --wait 3 nas:web` ran on this machine and said "no start named
   nas:web" (a remote-parity gap: the R25 fix covered the first position only). Fix: net_placed_start lets net's own
   parser say which word is the RUN, so an option value (`--allow-tcp nas:22`) is never taken for it. Tests:
   test_a_start_of_a_host_after_net_options_runs_on_that_host[...], test_an_option_value_or_an_unknown_host_is_no_start_of_a_host[...].

## Kept

6. low, KEPT (security area) - runtime_15_secret_guard_untrusted.py:543 (SecretScan.feed): the same broken-stream
   path stops the secret guard's search of the rest of a gzip/deflate body. The canary fix (4) does not touch the
   secret guard, which belongs to the security area. That area's next round should hold a broken stream as it holds
   an unreadable encoding.
7. low, KEPT - runtime_03_nested_logging.py:1807 (SynWatch.groups, SYN_GROUPS_KEPT 4096): a denial covers the ports of
   a scan question only while its group is still kept. After 4096 newer questions, a deny of an old one refuses its
   first port at the gate. Finding 2 makes the broker's own revoke use the question file's ports, so nothing stays
   allowed. Noted only.

Checked without a finding: gate_parts/peek_parts and the proxied chain's order (refused after gate: the reason for
finding 2), RuntimeNetwork._commit/_undo walk-back, set_cut and the relays' cut, allow_once counting, allow_by_name
room by proof, check_within for once/by-name/followed, the WireGuard kill switch (no state accept on output; IPv6
dropped without a tunnel address), route_commands, pod_network's `-t auto` only in the mode open (product decision),
own_address_refusal, net cut's JSON and failure accounting.
