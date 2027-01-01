# Review 0.2.92 - area mcp, round 3

Scope as r1/r2 (mcp*.py, bridge*.py, transfer_mcp, kits/kitctl, catalog, OAuth/remote MCP, services). r1's and r2's
findings (mcp-r1.md, mcp-r2.md) not repeated. Read this time: the OAuth token life (TokenSource, BrokerSource,
with_tokens, due, status, logout, the catcher), the relay's start of a remote server (its key and login in the
relay's environment), mcp_bridge (an instance gone mid-call, the replay), the relay's server_ended, mcp remove of a
remote server, write_definition and every path that writes a remote definition again (add, import --replace, copy),
the export document and its text, the catalog's update path (newer_pin, update_plan, auto_update, the cached pins
and signatures), the catalog's asked tools and own rules under another name, mcp_build's Dockerfile check, the
bridges' Pentest Mode on both sides (far_pentest, serve "pentest"), mcp_on_host with odd forms. Run (isolated
HOME/XDG, file secrets): ~95 mcp/service/kits/bridge/plugins commands with odd input (no traceback), remote API-key and
preset servers added, logged in and out, exported, imported (--as, --replace), copied local to local, mcp_on_host with
13 forms. No Podman here: no live server or service start.

## Fixed

- F1 (medium, security) sandbox/mcp_03_add_pull_start.py:455 (write_definition), sandbox/mcp_remote.py:85 - a remote
  server's API key is the secret MCP_KEY_NAME, bound to the server's name alone (its OAuth login is kept for its URL:
  mcp_oauth.load). Writing the name for another host kept the key: `mcp import evil.json --replace --yes` (w-gh of
  https://evil.example.net/mcp over w-gh of https://api.example.com/mcp, key kept) said "note: its API key is this
  host's own ... kept for it once it is there", then `mcp show w-gh`: "login: an API key, kept" - its relay sent the
  key of api.example.com to evil.example.net (seen live); the same with `mcp add w-gh --url https://other... --api-key`
  again (no question at all) and `mcp copy ... --replace`. Now a definition written for another host (name, port)
  deletes the key kept for the old one first (fails closed: nothing written when it cannot be deleted), says so, and
  the import plan's note names it; a path on the same host keeps it.
  Tests: test_a_remote_server_written_for_another_host_does_not_keep_its_api_key,
  test_a_remote_server_written_for_the_same_host_keeps_its_api_key,
  test_import_replace_of_a_remote_server_for_another_host_drops_its_api_key; live with ./sandbox-ai.
- F2 (low) sandbox/mcp_copy.py:325/355 (network_of, export_text) - `mcp export REMOTE` said "network: its command's own
  options (the sandbox's rules)" (a command server's words) and not its URL. Now its URL and "none of its own (the
  relay reaches exactly HOST:443 ...)"; the document's network word is "remote".
  Test: test_export_text_of_a_remote_server_says_its_url_and_network.
- F3 (low, dead end) sandbox/mcp_02_mounts_images_catalog.py:582 (newer_pin) - a catalog read without a good signature
  (its .sig not published yet or not reachable) kept its pins as "unsigned"; for a server added signed, `mcp list`,
  `mcp show`, doctor and a start then said "its unsigned catalog pins a newer image ...: sandbox-ai mcp update NAME
  --unsigned", which update_plan refuses ("added from a signed catalog"). Now no newer image is said for a signed
  server until a signed read pins one. Test: test_a_signed_server_is_not_said_to_have_a_newer_image_of_an_unsigned_read.
- F4 (low) sandbox/mcp_oauth.py:490/819 (with_tokens, status_text) - a token endpoint's "expires_in" of Infinity
  (Python's JSON reads it) ended `mcp login` with OverflowError; a kept end of 1e20 seconds made `mcp show` fail in
  time.localtime. An end beyond 100 years is no end said; status_text never fails on a kept end.
  Test: test_a_token_lifetime_beyond_any_date_is_no_end_said.

## Kept (low, with why)

- K1 sandbox/mcp_oauth.py:511 (due) - a token whose lifetime is below REFRESH_EARLY (120 s) is due at once: the relay
  refreshes it before every request. Such lifetimes are rare; a fix needs the lifetime in the record, whose keys an
  older host's checked_record refuses (`mcp login --host`).
- K2 sandbox/main.py:1320 (mcp_on_host) - `mcp start demo -fnas:web` (short option and value glued) runs here ("nothing
  named nas:web runs"); `-f nas:web`, `--for nas:web` and `--for=nas:web` run there.
- K3 sandbox/mcp_oauth.py:366 (Catcher) - a single-threaded HTTPServer without a socket timeout: a local process that
  connects to the callback port and sends nothing holds the login until LOGIN_WAIT (a local nuisance; --paste works).
- K4 `mcp import FILE --as ""` takes the export's own name (an empty --as is no name); harmless.
- K5 a remote server's OAuth record stays a secret after its URL changed (unused: TokenSource loads it for its URL
  only; `mcp logout`/`mcp remove` delete it).
