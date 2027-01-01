# Performance + RAM 0.2.92 - area mcp, round p2

Setup: p1's isolated HOME/XDG copied (83 servers: 76 catalog ones without a pull, 6 remote, Burp in host mode; 100
state folders), then 17 fake supervisors "running". Base = work/0.2.92 at 716ea80e8, branch interleaved, >= 10 runs
each, medians; RSS = max RSS (wait4) or VmRSS; in-process phase times with perf_counter around the functions.

## Measured top costs (after p1)

| what | base | cost found |
|---|---|---|
| `mcp list --json` | 135 ms, 30 MiB (cli 83 ms in-process) | parser 14 ms (28 commands, 150 options, sessions.py for start/attach); definitions 22 ms of which ~15 ms http.client + ssl + email (mcp_http.py), http.server + hashlib + secrets (mcp_oauth.py, endpoints.py) for the URL checks of Burp and the remote servers; serving() 17 ms: starts.entries loaded a SECOND mcp.py (6 parts, 2.6 MiB) for the servers' status, then every status was looked up again for the rows |
| `mcp show NAME` | 89 ms, 26 MiB | the same parser and definitions costs (cli 42 ms in-process) |
| `mcp exchange [--json]` | 109 ms, 34 MiB | `launcher().load_sessions_module()`: agent_sandbox.py + runtime.py loaded to find the start directories |
| each running server's log reader | 23.2 MiB VmRSS, 60 wakeups/min | approvals.py (7000 lines) loaded at its start for a watch of questions most servers never ask (without it: 11.4 MiB) |
| each connection's watch | 11.6 MiB, 30 wakeups/min | at the floor: python + subprocess + json + pathlib is 11.1 MiB |
| a failed connection's watch | 131 ms, 27.7 MiB peak (clean end: 42 ms, 11.5 MiB) | its end record's redaction (safeguards -> activity.Redactor -> runtime.redact_text) loads runtime.py |

## Changed

- mcp_http.py: http.client and ssl imported at the first connection (https_connection_class, module `__getattr__` for
  PublicHTTPSConnection; Bridge.connection/sent import them); mcp_oauth.py: hashlib, secrets, http.server in pkce,
  the login and the callback server; endpoints.py: hashlib in sha256_of. definitions() 22 -> 10 ms in-process.
- mcp_04 starts_module(): the starts get this mcp.py as their module("mcp") (this_module: where sys.modules names it,
  `sandbox-ai mcp` = __main__); loaded by path alone nothing changes.
- mcp_03 status(): once per server while a listing runs (read_once; looked_up_status does the work); `mcp list` runs
  serving() and server_list() in one listing_reads. Outside a listing every status is looked up as before.
- mcp_05 parser(only=) / command_parser(argv): the command named first gets its parser, every other add_parser is a
  SkippedParser (its arguments, and sessions.py/mcp_change.py for them, not made); no command first, an unknown one
  or `mcp --help`: the whole parser (its choices name the closest command). parser 14 -> 2.6 ms; 222 argv cases
  (every command's --help, missing/extra/unknown arguments, nested burp/endpoint commands, top-level errors) give the
  same namespace, output and exit as the whole parser (test).
- mcp_06 log_main: an open question at start -> approvals.watch at once, as before; else questions_watch looks at
  approvals/ every second (as watch did) and loads approvals.py at the first ID.json/ID.lookup (also those of the
  egress guard, mcp_session_egress.Questions, which writes there itself); its watch's first look is at once (LookNow),
  so the first question is told no later than before. 23.2 -> 11.5 MiB idle; 24 MiB once a question was asked.
- mcp_02 exchange_rows: sessions.py through starts_module() (its launcher loaded only where it needs it).

Results (interleaved A/B, medians): `mcp list --json` 135 -> 100 ms, 30.4 -> 25.6 MiB (with 17 running: 150 -> 114
ms, 33 -> 27 MiB); `mcp list` 134 -> 100 ms; `mcp show binwalk` 89 -> 58 ms, 26.1 -> 17.6 MiB; `mcp show r1 --json`
87 -> 58 ms; `mcp logs` 71 -> 62 ms; `mcp tools` 64 -> 49 ms; `mcp stop` 63 -> 52 ms; `mcp exchange --json` 109 ->
50 ms, 34 -> 17 MiB; log reader 23.2 -> 11.5 MiB. Output byte-identical to base for 34 commands (list, list --json,
show of image/remote/Burp/built-in/unknown servers, every tested --help, `mcp`, `mcp bogus`, `mcp lisst`, `mcp list
--bogus`, `mcp show`, -V, logs, tools, exchange with a kept start's and a run's folders, export, stop), stopped and
with 17 running ("free" bytes of exchange aside: the disk changes between two runs).

Guards: tests/test_perf_092_mcp_p2.py (modules loaded by definitions(), the class made at first use, the starts'
module("mcp"), statuses looked up once per listing, one parser per command and the same parse for 200+ argv, no
sessions.py for `show`'s parse, no approvals.py without a question and the first question's look at once, no launcher
for `mcp exchange`). p1's log reader guard now puts an open question in approvals/ (approvals.py is loaded for it).

## Left

- A failed connection's watch: its end record loads runtime.py for runtime.redact_text (activity.Redactor): 90 ms and
  16 MiB once per failed connection, after the connection ended. A lighter redaction means splitting the runtime's
  secret patterns out of runtime.py - a security function shared by every redaction; not for a rare path.
- procinfo.py imports ctypes (+ ctypes.util, tempfile) at the top for the macOS structures: ~3 ms of each listing,
  every sandbox-ai module that reads a process; shared code, under 10% here.
- serving() still reads each MCP server's mcp.json in starts.mcp_entries (and once more in status): ~1.5 ms at 100.
- `mcp export` loads the launcher for `__version__` (120 ms, 34 MiB): rarely run.
- `mcp catalog` / `mcp add`: network bound (both catalogs and their signatures each time) - unchanged, as p1 said.
- Relay (runtime.py --internal-mcp-serve) and the agents' bridge (mcp_bridge.py): no change (p1: flat; bridge loads
  only the standard library it uses).
