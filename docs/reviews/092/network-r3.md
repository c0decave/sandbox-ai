# Review 0.2.92 - network, round 3

Scope: away from r1 (DNS stub parsers, TCP asker) and r2 (RuntimeNetwork.change, deny of scan questions, host-port
revoke, HOST:NAME, broken gzip). This round ran live: a real start on the Mac (rootless Podman machine, the existing
localhost/claude-sandbox image, isolated XDG dirs, SANDBOX_AI_NO_AUTO_BUILD=1), every finding then proved here with a
failing test first. Base: work/0.2.92 (ad54cf2c9).

## Findings

1. medium, FIXED - approvals_02_answers_notifications.py:2180 (watch). A lookup the agent made before the human
   released its domain stayed unanswered after the release. Live: `curl https://de.wikipedia.org` asked "look up
   de.wikipedia.org", then `net allow --allow-domain wikipedia.org`. fr.wikipedia.org resolved at once, but
   de.wikipedia.org got SERVFAIL, then a 3 s timeout: each lookup reopened the old question (tries 2), and the host's
   watch never looked at it again because it had seen the file before the wildcard came. `approvals list` still asked
   about it. Fix: the watch keeps the lookups it asked of the human and looks at them again when the run's
   wildcards.json changes (again_below_wildcards). Answered or gone ones are left alone, and nothing is announced
   twice. Live after: the same flow resolves at once and the question is gone. Tests:
   test_a_lookup_asked_before_its_domain_is_released_is_answered_once_it_is,
   test_a_lookup_the_watch_answered_below_a_wildcard_is_not_answered_twice.
2. low, FIXED (r1 #3 in part) - runtime_19_name_follow.py:808 (dns_tcp_front.via_udp). With `net allow --dns`,
   a truncated answer's retry over TCP got the same truncated answer. Live before: `dig +bufsize=512 TXT google.com`
   gave "Truncated, retrying in TCP mode" and TC again. glibc sends no EDNS, so every answer over 512 bytes failed.
   Fix: the front asks the UDP stub with an EDNS size of 1232 at least (dns_edns_widened), and takes an added OPT
   out of the answer (dns_edns_stripped). Live after: +bufsize=512 and +noedns both get the whole 1 KB answer (14
   records). Tests: test_a_truncated_answers_retry_over_tcp_gets_the_whole_answer[without-edns|edns-512],
   test_dns_edns_widened_and_stripped, contracts test_dns_edns_widened/test_dns_edns_stripped.
   Still KEPT: answers over the nameserver's UDP size (microsoft.com TXT, 4.9 KB, TC from a 1232 resolver) need the
   stub to ask over TCP, which the runtime chain allows only for marked UDP (r1's firewall change).
3. low, FIXED - net_03_relay_parser_keep_main.py:1741 (net allow/revoke table). Live: after `net revoke nr3
   --allow-host example.org`, the table said "its start's own allowances are not recorded: it was started by an older
   sandbox-ai", about a run this very version had started. show() got no `started`. Fix: an empty marker for a run
   with "reach" (the start's table stays net show's). Test: test_net_allow_does_not_call_a_run_of_this_sandbox_ai_an_older_ones.
4. low, FIXED - net_02_ask_git_logins_api_keys_hosts_show.py:985. The take-back line under "Host ports (relayed)"
   named every option but `--allow-host-port`. Test: test_the_take_back_line_names_the_host_ports_it_lists.

## Kept

5. low, KEPT - runtime_11_proxy_server.py:1218 (handle, asker). A connection held on an unanswered question keeps
   its thread and its place (PROXY_CONNECTIONS 512, PROXY_PER_ADDRESS 256) until the question times out (60 s by
   default), even after its client gave up. Live: 200 half requests to 1.1.1.1:80, which had an open question. 4 s
   after all of them closed, 214 proxy threads remained; about 60 s later the count was back to 11. The caps bound
   it and nothing leaks. Fixing it needs the synchronous asker call to watch its client while it waits.
6. low, KEPT - runtime_04_proxy_memory_tls.py:1552 (first_bytes_state). A client whose first segment is 1 to 10
   letters with no line end (b"ping") is taken for the start of an HTTP method and held up to 31 s before its
   destination is dialed. Live: an echo through the host-port relay timed out with "ping" and answered at once with
   "ping\n". This is by design (never waved through as something else). No common protocol starts like this.

## Live on the Mac (proven), beside the findings

- net allow/revoke --allow-host: 200, then the name fails to resolve again. --allow-tcp NAME:PORT (followed addresses),
  --allow-domain, --allow-udp 1.1.1.1:53 (relayed, recorded): each opens, then closes on revoke.
- Scan question (r2 F2): connect 1.1.1.1:853 and :8080 gave one question for both ports. Allow for the run opened
  both; `approvals deny` refused both, and `net show` tcp was [].
- DNS question: allowed for the run, it resolved and gave 200. Denied, the name was unpinned and the connection
  failed again.
- DNS over TCP (r1 F1): `dig +tcp` gave a question "asked by dig (pid 106, /usr/bin/dig)", not the supervisor.
- Host ports: `net allow --allow-host-port 18731` reached the Mac's 127.0.0.1:18731 (200). Revoke refused it, and an
  open relayed connection ended. Revoke of a port never relayed said "was not relayed during this run" (r2 F3).
- Kill switch: api, remote, local, all and off each gave exactly the expected reach of api.anthropic.com,
  example.org and the host port.
- Mode open live: example.com gave 200, DNS over UDP and TCP worked, TCP 853 was open. Back to medium all were
  closed, and an open TLS connection and a raw TCP connection both ended.
- Canary block: a broken gzip body with the token got 403 and the run went on (r2 F4). A plain gzip body with the
  token got 403, the canary event was "body, plain+gzip" and the run stopped.
- Proxy under load: four rounds of 200 parallel TLS connections. Threads went 14 -> 214 -> 14, fds 284 -> 286, and
  RSS stayed flat at about 55 MB across rounds. 700 idle connections hit the cap (512 + 32 reserved), the refusal was
  logged, threads went back to 11 and the proxy kept serving.
- Domain fronting (Host: another site on an allowed name) got 403. Another SNI on an allowed address was asked about,
  and a connection without SNI was held. ping was not permitted. The VM gateway, its forwarder API and the metadata
  address were unreachable.

## Noted for other areas (not network)

- `sandbox-ai mode RUN open` prints its metadata-service warnings with the prefix "sandbox-ai net:".
- `logs RUN`: the proxy's "more than 512 connections" records have an empty heading (they have no destination).
