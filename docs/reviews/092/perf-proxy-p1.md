# Performance + RAM 0.2.92 - proxy, round 1

Scope: the connection proxy and DNS stub inside a run (sandbox/runtime_*.py): a request body's way through the proxy
(TLS inspection, the canary search, the secret guard with gzip/deflate and this gate's broken-stream handling, the
embedded-URL check, the record of what the proxy changed), DNS_TCP_ASKERS, the approvals watch's look again on a
wildcard change. Base: work/0.2.92 (cb1c0c9e6).

Measured in-process with a real proxy, real TLS on both sides and the fixture servers of test_egress_dlp
(tests/bench_proxy_092.py, not committed): CPU per MiB of upload, cProfile of the connection threads, tracemalloc peaks
of one request, RSS over 12 uploads of 16 MiB (flat: no growth). Interleaved A/B, medians of 12 rounds, for timings.

## Measured top costs (before)

| what | cost |
|---|---|
| a 4 MiB upload, memory held by the proxy | ~17 MiB: SentBody's pieces, a Capture copy of the forwarded body, both joined again at the end |
| a gzip body that packs well (16 MiB of JSON in 64 KiB), one connection | 15.3 MiB peak (secret guard 16 MiB, canary 12 MiB for 64 MiB of zeros): Unpacker steps of 4 MiB, each copied with the tail |
| embedded-URL check of a 256 KiB JSON body (before it goes out) | 14-18 ms; attack_runs 60 % of it, embed_printable's character loop and base64.b64decode's wrapper a third of that |
| secret guard, plain body | 10-13 ms/MiB (shape pivots 3-8, known-value grams 2-3) next to 8-9 ms/MiB of the proxy without it |
| TLS read and write | ~3 ms/MiB |

## Changed

1. runtime_05 SentBody / runtime_10 exchange: the body as it went on is kept as its pieces (SentBody.add), not copied
   into a Capture; SentBody.changes returns [] at once where the pieces that went on are the very ones the agent sent
   (no step rewrote one - the usual request), and joins both only otherwise (body_changes as before). A 4 MiB upload:
   traced peak of the whole test process 24.7 -> 12.4 MiB (8 MiB of it the test's client and server): the proxy's
   ~17 -> ~4 MiB. Guards: test_a_body_that_went_on_unchanged_is_not_copied_or_put_together_to_tell_its_changes,
   test_what_a_step_changed_is_told_as_before, test_through_the_proxy_an_unchanged_body_is_never_compared.
2. runtime_14 CANARY_INFLATE 4 MiB -> 256 KiB (the Unpacker's step for the canary search and the secret guard): every
   byte is still searched, each step with the end of the one before; the 256 MiB bomb cap and the broken-stream
   handling (network r2 F4, security r2) are untouched. Per connection 15.3 -> 2.4 MiB (2.4 MiB is the embedded-URL
   check's 1 MiB unpack, unchanged); 64 MiB of zeros: secret scan 16.1 -> 1.1 MiB, canary 12.1 -> 0.9 MiB; CPU the same
   (3.7-4.1 ms/MiB). Guard: test_a_body_that_packs_well_is_unpacked_a_quarter_mebibyte_at_a_time.
3. runtime_09 embed_printable counts printable bytes with bytes.translate (was a generator over every character),
   attack_runs decodes with binascii.a2b_base64 (what base64.b64decode calls, without its wrapper). Fuzzed equal
   (200 000 byte strings, 100 000 runs, attack_runs on 40 texts). embedded_urls of 256 KiB: 13.8 -> 10.9 ms (look-alike
   JSON), 18.0 -> 15.3 ms (source code in JSON). Guard:
   test_a_body_s_base64_runs_are_decoded_and_judged_without_a_python_step_per_character.

Behaviour: same records, same decisions. The only difference of 2: where one network piece of a gzip body unpacks to
more than 256 KiB holding several findings, they may be listed in another order (as a plain body's 16 KiB pieces
already are), and a shape past its 64th match in one step is looked at too (more, never fewer).

## Left, with why

- Secret guard shape pivots (SecretShapes.every, 3 ms/MiB on code, 8 ms/MiB on the look-alike test body): a
  lookbehind of the characters before the pivot gave 0.6 ms/MiB (6 % of the guard), one in front of the pivot made it
  ten times slower (no literal search any more). Below the bar for a change to a security matcher. For p2.
- Known-value grams (SecretMatcher.every, isdisjoint over a memoryview, 1.5-3 ms/MiB): tolist() and a regex of the
  grams were not faster.
- A gzip body is unpacked twice (canary search and secret guard, each 1-2 ms/MiB): sharing it needs one unpack layer
  under both generators. For p2.
- DNS_TCP_ASKERS: an entry is popped in via_udp's finally - at most DNS_TCP_CONNECTIONS at once, no growth.
- The approvals watch (network r3): one stat a second; the look again runs only on a change of wildcards.json, over at
  most LOOKUPS_LOOKED_AGAIN questions. Host side, cheap.
- Per idle TLS connection (network r3: 200 parallel, ~55 MB flat): the TLS contexts are cached already; a thread
  waiting on a question for up to 60 s is behaviour, not overhead.
- Over 12 uploads of 16 MiB the proxy's RSS stays flat (115 MiB +- 0.1): no leak.
