# Review 0.2.92 - area mcp, round 2

Scope as r1 (mcp*.py, bridge*.py, transfer_mcp, kits/kitctl, catalog, OAuth/remote MCP, services). r1's findings
(docs/reviews/092/mcp-r1.md) not repeated. Read this time: mcp_copy (export/import/copy), transfer_mcp.settle,
mcp_bridge (the agent's stdio bridge), mcp_terms, the mcp CLI dispatcher (every --json path), services.parse_spec /
spec_text, service_live get, kitctl's copy paths, main.on_host for this area's commands. Run (isolated HOME/XDG, fake
ssh for a host `nas`): every mcp/service/kits/bridge/images subcommand with --json (each stdout checked to be exactly
one JSON document after cli-r1's shared {"ok": false} answer: all were), remote and API-key servers added, logged in
and out, exported and imported, binwalk added as a rootfs, dry-run starts with --mcp-mount of sandbox-ai's own
folders (warned, as the human decides), HOST:START forms of the attach commands, service get of a host's start.

## Fixed

- F1 (medium) sandbox/mcp_copy.py:678 (plan_remote), sandbox/transfer_mcp.py:246 (settle) - a remote server's login is
  the secret MCP_KEY_/MCP_OAUTH_ of its name in capitals, '-' as '_'. `mcp add` refuses a name that shares it (final
  review 0.2.91); `mcp import` (so `mcp copy` and a session's copy/move, which import on the target) did not:
  `mcp import other.json --as w_gh` beside w-gh (API key for https://a...) wrote w_gh for https://b... and said
  "an API key, kept" - its relay would send w-gh's key to b; `mcp remove w_gh` deleted w-gh's key (seen live). Now a
  problem of kind name (fix --as NEWNAME; shared helper login_sharing in mcp_03); settle renames a session's server
  there (NAME-PROJECT) and takes one of yours for "theirs" only where that host has the name.
  Tests: test_import_refuses_a_name_that_shares_a_remote_servers_login,
  test_a_sessions_own_remote_server_is_renamed_where_its_name_would_share_a_login.
- F2 (medium, remote parity) sandbox/main.py:176/1305 (HOST_RUN_PLACES, MCP_HOST_RUN, mcp_on_host) - `mcp attach demo
  nas:web --live`, `mcp detach/change`, `mcp start demo --for nas:web`, `mcp exchange nas:web`, `kits attach|detach|
  restart-agent nas:web`, `plugins attach|detach nas:web` said "nothing named nas:web runs or is kept" with nas a host
  of `sandbox-ai hosts` (service, limits, stop ... run there since R19/R22/R25; the app and web run these there; the
  built-in skill says every command of its table takes HOST:NAME). Now run there; the mcp start found by mcp's own
  parser (never a server's name or an --allow-host target). Tests: test_the_start_of_a_host_runs_the_mcp_and_kits_
  commands_there (13 forms), test_what_is_no_start_of_a_host_stays_here, e2e through ./sandbox-ai with a fake ssh.
- F3 (medium, remote parity) sandbox/service_live.py:590 (get_on_host), sandbox/main.py:1295 (host_run_here) -
  `service get nas:web pcap/a.pcap --to PATH` ran the whole command on nas: the file was written there and
  "pcap/a.pcap -> PATH" named that host's path; nothing arrived here (fake ssh: the command ran remotely, no file).
  Now fetched piece by piece (`service get web FILE --json --offset N` there, as the app does) and written here (an
  existing file asked/refused as before, a failure leaves nothing); --json stays the host's answer.
  Tests: test_service_get_of_a_hosts_start_*, test_main_fetches_service_get_*; live with the fake host.
- F4 (low) sandbox/mcp_03_add_pull_start.py:713 - `mcp set REMOTE --tool-timeout 30` (the one change r1 left it)
  said "limits now 512m, 10 CPUs, 128 processes, /tmp 64m". Test: test_set_of_a_remote_servers_tool_timeout_names_no_limits.
- F5 (low) sandbox/mcp_05_list_logs_watch.py:343 - `mcp logs NAME --follow --json` printed the JSON document, then
  raw log lines (no JSON). Now JSON lines: the document on one line, then {"instance", "line"}.
  Test: test_mcp_logs_follow_json_is_json_lines.

## Kept (low, with why)

- K1 sandbox/mcp_05_list_logs_watch.py:602 - `mcp check REMOTE --json` rows say "kind": "command" for a remote or
  endpoint server; nothing reads the field (app and web take server/result/tools/reason/fix).
- K2 sandbox/mcp_05_list_logs_watch.py:89 - `mcp show/list REMOTE --json` carry "limits" (512m ...) of a server
  that runs no container; the text output leaves them out ("-"), and the app reads the field for its rows - a shape
  change for the app2 area.
- K3 `mcp stop nope` (no such server) says "MCP server nope is not running", exit 0, and leaves an empty state
  folder nope/ with a .lock (also NAME.HASH of any 8 hex digits); harmless litter, nothing lists it.
- K4 `kits attach nas:web --skill DIR` now runs there, so DIR is that host's folder (as `hosts run nas -- kits
  attach web --skill DIR` always was); a folder of this machine is not sent - the host says when it lacks it.
