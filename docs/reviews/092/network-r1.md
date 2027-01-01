# Review 0.2.92 - network, round 1

Scope: runtime_*.py network parts (proxy, TLS, DNS stub UDP+TCP, SYN gate/dial first, UDP/QUIC relays, attribution),
net*.py, tor_live.py. Base work/0.2.92 (8679fd85c). Method: reading the newest changes (perf/RAM rounds of 0.2.91, P1-P5,
--allow-net own address), fuzzing the pure parsers (40000 inputs: client_hello_sni, first_bytes_state, dns_*,
udp_protocol, parse_head, wire_protocol ...: no unexpected exception), live runs of the DNS stub (UDP+TCP) in-process with
the real Attribution and a client in its own process.

## Findings

1. medium, FIXED - runtime_19_name_follow.py:794 (dns_tcp_front.via_udp) + runtime_03 dns_logger: a lookup over TCP
   outside the mode open is asked of the UDP stub from the supervisor's own socket; the stub's who.lookup found that
   socket's holder, so egress-denied.jsonl, the "dns" question and a canary alarm named sandbox-ai's supervisor
   (python ... runtime.py) as the program that looked the name up. Scenario: `dig +tcp nowhere.lab` from a process of
   the agent -> record "process": the supervisor's PID (proved: pytest's PID, not the client's). Fix: the front lists
   each of its UDP sockets with the TCP client's attribution (DNS_TCP_ASKERS), the stub asks through DnsRelayedWho.
   Tests: test_a_lookup_over_tcp_names_the_program_that_asked_not_the_supervisor, ..._forgotten_once_answered.
2. low, FIXED - runtime_03_nested_logging.py:1983 dns_query_names (and the TCP front's refused_names): in the mode open a query the stub cannot
   read is forwarded as it came with "every name it holds looked at for a canary token and a DNS blocklist" - but a
   name behind a compression pointer was cut at the pointer and only the first 16 questions were read. Scenario: two
   questions, the second "x" + a pointer into the first's label bytes = x.telemetry.lab to a nameserver that follows it
   -> forwarded although telemetry.lab is listed. Fix: dns_wire_name follows pointers (16 hops, a loop ends); the
   as-is paths read every question (DNS_QUESTIONS_READ). Unreadable queries are still forwarded (P2's decision).
   Tests: test_in_the_mode_open_a_blocklisted_name_behind_a_pointer_is_not_forwarded, ..._more_questions_...,
   test_an_unreadable_query_is_still_forwarded_in_the_mode_open; contract test_dns_wire_name.
3. low, KEPT - runtime_19 dns_tcp_front / runtime_03 forward_dns: outside the mode open the TCP front answers with what
   the UDP stub got over UDP, so with `net allow --dns` a truncated (TC) answer retried over TCP is the same truncated
   answer (the comment names "a truncated answer's retry" as the front's purpose). Why kept: the fix needs the stub to
   ask the nameservers over TCP, which the firewall's runtime chain allows only for marked UDP ("the stub asks nothing
   over TCP"): a firewall change that cannot be proven here without nft privileges - for a round with a live sandbox.
4. low, KEPT - runtime_19 via_udp: a TCP query over 4096 bytes reaches the UDP stub cut (recvfrom(4096)) and is refused
   FORMERR outside the mode open. No ordinary query is that large; noted only.

Checked without a finding: Attribution's line filters of the perf round (port/inode/state tags match /proc's format;
scan(until=) keeps a partial cache only with a rescan on a miss), SynProbe.may_want against every branch of wanted(),
the TLS session read once (resumed vs full handshake), quic_admit's gates against handle()'s, the mode open's live
switch (the DNS and QUIC flags follow RunMode's record in place), tor_live's output cleaning.
