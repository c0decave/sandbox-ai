# Performance + RAM 0.2.92 - area mcp, round p1

Setup: isolated HOME/XDG, 76 catalog servers added without a pull (every published entry), 6 remote ones (no login,
API key), a state folder for each (an instance of every eighth), 17 instances "running" (fake supervisors), refusals,
releases and safeguard records. No Podman here: relays measured with a command server (mcp_demo.py) on its socket.
Numbers: median of >= 7 runs, base (ea17e9f18) and branch interleaved; RSS = max RSS (wait4) or VmRSS.

## Measured top costs

| what | base | cost found |
|---|---|---|
| `mcp list --json`, 83 servers | 330 ms, 46 MiB | definitions loaded the launcher (agent_sandbox.py + runtime.py, ~60 ms, 12 MiB) for `MCP_NAME`; vpn_runtime.py (~22 ms) for the hosts' checks; per server the 30 KB catalog cache parsed 3x, recommended limits and egress defaults read again, the state folder listed 5x (406 listings, 40000 Path objects) |
| `mcp show NAME` | 250 ms, 41 MiB | the whole listing of every server, then one picked |
| `mcp list` (text, off a terminal) with fixes to offer | 300 ms, 45 MiB | the launcher loaded to find there is no terminal to ask on |
| each connection's watch (`mcp.py --internal-watch`) | 14.3 MiB, 50 ms CPU at start | all of mcp.py (5 parts, 11000 lines) loaded for 280 lines |
| each running server's log reader (`mcp.py --internal-log`) | 15.4 MiB | the same |
| relay (`runtime.py --internal-mcp-serve`) | 26 MiB idle, 0 wakeups, 3 threads per connection, +20 KB per 15 connections (flat after 10 rounds) | no leak; nothing to cut here |

## Changed

- mcp_01 `validated`: the name checked with `MCP_NAME_PATTERN` (= agent_sandbox.MCP_NAME, test). Hosts, targets and
  networks of a definition checked by `definition_host/endpoint/network` (vpn_runtime's code, parity test on 37
  inputs); `read_released` takes them too (mcp_egress, defaults unchanged for the relay's watch).
- mcp_01 `listing_reads`/`read_once`/`json_read_once`: inside `server_list` the catalog cache, the recommended limits,
  the egress defaults and the state folder's names are read once (thread-local; outside a listing every read as before).
  `instances` filters names before making paths.
- mcp_05 `server_list(only=)`: each server's instances listed once (alive, every) and handed to `older_instances`,
  `refused_records`, the releases and last problems; `mcp show` lists only its server.
- mcp_05 `list_fixes_offered`: no terminal (`asked_here` = fixes.on_terminal, test) -> nothing asked, no launcher.
- New part `mcp_06_watch_log_reader.py` (split_log, log_main, the container watch moved unchanged from parts 4 and 5):
  as a part it runs in mcp.py's namespace (tests patch the same globals); as a program it is all the log reader and the
  watch load (`LOG_READER`); `mcp.py --internal-log/--internal-watch` still run the same code.

Results: `mcp list --json` 330 -> 160 ms, 46 -> 33 MiB; `mcp show` 250 -> 90 ms, 41 -> 26 MiB; `mcp list` off a
terminal 300 -> 170 ms, 45 -> 33 MiB; watch 14.3 -> 11.7 MiB, 50 -> 36 ms; log reader 15.4 -> 13.9 MiB. Output of
`mcp list [--json]`, `mcp show` (text, --json, remote, running, unknown) byte-identical to base (install path aside),
on a terminal too (the same questions).

Guards: tests/test_perf_092_mcp_p1.py (reads and listings counted per listing, launcher/vpn_runtime not loaded, show's
instances asked of one server, the files the watch and the log reader open, parity of every copied check).

## Left (for p2)

- mcp_http.py imports http.client and ssl at the top, mcp_oauth.py http.server, hashlib, secrets: a listing with a
  remote, Burp or endpoint server loads them for URL checks (~14 ms, ~2 MiB). Making them lazy touches the relay's TLS
  code (PublicHTTPSConnection at module level) - under 10% now.
- `serving()` -> starts.entries lists every MCP state folder again with a status each (~20 ms at 99 folders):
  sessions/starts area.
- mcp's argparse parser is built whole for every command (~14 ms).
- `mcp catalog` downloads both catalogs and runs ssh-keygen 4x each time (network bound; a cache would change what is
  verified when).
- A connection's watch that records an end loads runtime.py through safeguards' Redactor (activity.py): only after a
  failed connection, short-lived.
- Not measurable here: `mcp check/selftest` (start servers: Podman), the macOS VM side.
