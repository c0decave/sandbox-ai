# Review 0.2.92 - area mcp, round 1

Scope: mcp*.py, bridge*.py, transfer_mcp, kits/kitctl, catalog, OAuth/remote MCP, services (service_*.py, ready DB
services). Read: mcp_http (remote and LAN relay, mirrored headers, token scrubbing), mcp_oauth (discovery, client,
catcher, tokens, broker), oauth_relay, mcp_remote, mcp_exchange, mcp_pins with the gateway's vet_list, mcp_budget,
the catalog signature path, mcp_change, transfer_mcp naming, kitctl pack/receive, service_ready, service_live
files/get/logs, the bridge's Pentest Mode code. Run: the mcp/kits/service/bridge CLI in an isolated home (remote and
API-key servers added, set, export/import, check, selftest, pull, tools, exchange, a dry-run start with --mcp-limits),
kits receive with crafted packs, discover() with a crafted resource. No Podman here: no live service start.

## Fixed

- F1 (medium) sandbox/mcp_03_add_pull_start.py:502 - `mcp set REMOTE --memory 2g` (also --cpus/--pids/--tmp/
  --recommended) wrote container limits into a remote or endpoint server's definition and said "limits now 2g, 2 CPUs,
  64 processes" although no container of it runs (engine "host": mcp_http.py); --mount/--env said "add it again (mcp
  add)", which a remote server of your URL cannot be. Now refused, naming the flags; only --tool-timeout is set.
  Test: tests/test_review_092_mcp_r1.py (set_of_a_remote_server_*).
- F2 (low) sandbox/mcp_03_add_pull_start.py:1982 - `mcp pull REMOTE` said "its image (none) is not pinned by its
  digest ... sandbox-ai mcp remove r1 && sandbox-ai mcp add r1" (a dead end: no catalog entry r1). Now says it has no
  image to pull. Test: test_pull_of_a_remote_server_says_it_has_no_image.
- F3 (low) sandbox/mcp_oauth.py:219 - discover() took the resource metadata's "resource" as a plain string prefix of
  the server's URL: resource https://h/v1 passed for https://h/v1mcp. Now the URL itself or a path above it.
  Test: test_the_resource_of_a_login_is_the_url_or_a_path_above_it.

## Kept (low, with why)

- K1 sandbox/mcp_01_definitions_egress_checks.py:950 - a start's `--mcp-limits r1:memory=1g` for a remote server
  makes an instance of its own (r1.02e1cd11, seen in a dry run) with limits nothing holds. Harmless (one more relay
  process); refusing it at a start would be a new refusal on the start path (launcher area) - left for its owner.
- K2 sandbox/mcp_05_list_logs_watch.py:189 (and mcp show/logs/export/remove/check) - with --json an error is a text
  line on stderr with exit 1, while `service ... --json` answers {"ok": false, ...}. The mcp commands do so
  throughout and the app reads stderr; a CLI-wide convention question (cli area), not changed here.
- K3 sandbox/kitctl.py:1579 - `kits receive` of a pack with both claude/a (a file) and claude/a/b ends with
  "[Errno 17] File exists: .../.import-zz-.../claude/a"; nothing is left behind (staging removed). Only a hand-made
  pack does this (`kits pack` never makes one).
- K4 projects/sandbox-ai-app/sandbox_ai_app/mcp_fields.py:1012 - the app's MCP settings dialog disables the network
  of an endpoint server but still offers its limit fields; after F1 a change there is refused with the reason
  instead of written. Disabling the fields is app2's area.
