# Performance + RAM 0.2.92 - proxy, round 2

Scope: what p1 (perf-proxy-p1.md) left of the connection proxy and the DNS stub inside a run (sandbox/runtime_*.py):
a gzip or deflate body unpacked twice, the TLS handshake path, the approvals broker's cost per question, the DNS stub's
cost per lookup, the log per request. Base: work/0.2.92 (1eccc1f97).

Measured in-process (not committed: benches under /root/.cache): the real proxy with real TLS on both sides and the
fixture servers of test_egress_dlp, the handler threads' CPU (thread_time) and cProfile of them; dns_logger on a
loopback port with a real HostsPins file, the CPU of its thread per lookup; tracemalloc peaks; interleaved A/B runs
against the base worktree, medians.

## Measured top costs (before)

| what | cost |
|---|---|
| a small HTTPS POST, the proxy's CPU | 4.6-4.9 ms; the two TLS handshakes about half of it, the run's decision checks (decisions() 16x, everything/profile_shielded/guard_value) ~5 %, the log record ~3 % |
| a 6.3 MiB JSON upload in 1.4 MiB of gzip, canaries and the secret guard on | ~110 ms CPU; zlib 31 % of the profile - the body unpacked twice in full (canary search, secret guard) plus the first MiB for the embedded-URL check |
| DNS stub, a pinned name, up to 2 s after /etc/hosts was written | 150-160 us a lookup with 40 pins, 1.06 ms with 400 (each lookup parsed the whole file: written_anew reads a file written < RACY_NS ago at every look) |
| DNS stub after that | 30 us a pinned name, 57 us a refused one (its record written) |
| approvals broker, an open question | one failed read of its .answer every 0.2 s: ~50 us/s per question, 1 ms/s at OPEN_QUESTIONS |
| proxy RSS over 1500 sequential requests | flat (the growth tracemalloc showed was the test's own list of what reached its server) |

## Changed

1. runtime_14 SharedUnpack, runtime_15 SecretPlain/secret_follow/secret_where, runtime_10 exchange: a gzip or deflate
   body the secret guard searches is unpacked once. The canary search, first on the body's way, leads; each step of
   what a piece unpacks to is handed to the guard's follower, searched at once, its findings kept with the piece until
   the guard reads that piece (SecretScan.feed: before it goes on where the run holds requests, after it went out
   where it reports). The follower is made before the canary search (exchange: secret_follow), so what the steps
   between read ahead (embedded URLs 256 KiB, body rules 1 MiB) is followed too. Same findings in the same order, same
   broken-stream handling (secret_error, canary_unread), same records. Safety: a piece the guard reads that is not the
   one unpacked (the body changed on its way: no step does that to a packed body) is an error of the search (held where
   the run holds requests) - never a piece let pass unsearched; a guard that has read nothing while 4 MiB of pieces
   wait (an --llm endpoint's model check reads 32 MiB ahead) unpacks the body itself, as before; secret_request lets
   the follower go where it searches nothing (a push, an inactive guard): none of the body kept for it. The 6.3 MiB
   upload: 2 -> 1 unpack of every byte, 110 -> 96 ms CPU per request (medians of 6 interleaved runs); 64 MiB of zeros
   searched by both: 1.3 -> 1.1 MiB traced peak. Guards: test_a_gzip_body_is_unpacked_once_for_the_canary_search_and_the_secret_guard,
   test_what_is_found_in_a_packed_body_is_the_same_unpacked_once (9 bodies x report/block, with and without the
   shared unpack, end to end), test_the_guard_reads_what_the_canary_search_unpacked_as_if_it_had_unpacked_it_itself
   (random piece sizes, gzip, members, zlib and raw deflate, a broken stream, the provider's way),
   test_a_search_that_fails_fails_at_the_same_piece, test_a_guard_that_falls_behind_before_it_reads_unpacks_the_body_itself,
   test_a_body_the_guard_does_not_read_is_never_held_for_it.
2. runtime_14 Unpacker.feed: an empty piece gives nothing and leaves the stream as it was. It took the first look of a
   deflate body before, and a raw deflate stream after an empty piece was taken for a broken one by the canary search
   (fed every piece: "unread (broken)", refused where canaries block - the token itself never searched) while the
   secret guard (which skips empty pieces) read it. Found by the equality test of 1; base confirmed. Guard:
   test_an_empty_piece_before_a_raw_deflate_body_is_no_broken_stream.
3. runtime_03 HostsPins: a file read again as it was (same digest) is not parsed again. DNS stub, pinned name in the
   two seconds after a pin: 150-160 -> 27-37 us a lookup with 40 pins, 1058 -> 55 us with 400. Also the proxy's and
   NameFollow's looks at /etc/hosts. Guard: test_a_hosts_file_read_again_as_it_was_is_not_parsed_again.

## Left, with why

- TLS handshakes (half of a small request): EC P-256 keys, the contexts per host cached, upstream sessions resumed
  (remember_session), idle upstream connections pooled - what is left is the cryptography.
- The run's decision checks per request (decisions() stats DECIDE_FILE through pathlib 16 times a request, 5 us each;
  everything/profile_shielded/guard_value): ~250 us of 4.7 ms, under the bar each.
- The log per request (labelled, resolve, logged_secrets, json, append_locked under the file's lock): ~3 %.
- The approvals broker's poll (0.2 s per open question, bounded by OPEN_QUESTIONS): ~0.1 % of a core at its most.
- The embedded-URL check's own unpack of a packed body's first 256 KiB (body_unpacked: a stack of encodings, cut at
  1 MiB - another reading than the searches'): 2.6 of 96 ms. attack_runs over that MiB (p1 left it): next cost of a
  large packed upload.
- The secret guard's matchers per MiB (p1 left them: SecretShapes.every, SecretMatcher.every).
- A gzip push (git does not pack receive-pack bodies so) is searched by the follower while the push check reads it,
  and let go when secret_request sees the push: CPU only, at most SECRET_PLAIN_BEHIND of its pieces referenced.
