# Review 0.2.92 - web, round 1

Scope: webui*.py (auth, CSRF, sessions, rate limit, actions, WebSockets, uploads/downloads, the HTTP server),
artex_web_proxy.py (ARTEX's console behind the web login), sandbox/web/app.js + i18n. Base work/0.2.92 (dca4adca0).
Tests: tests/test_review_092_web_r1.py.

## Findings

| # | Sev | Where | Scenario | Status |
|---|-----|-------|----------|--------|
| W1 | medium | sandbox/artex_web_proxy.py:200 (serve), :76 | Two ARTEX consoles open through the web interface (ports 8444, 8445; e.g. two sandboxes). The page of one (served from inside its sandbox) does `fetch("https://box:8444/api/...", {method: "POST", credentials: "include"})`: cookies do not tell ports apart and both are the same site, so the web login's SameSite=Strict cookie goes along, the proxy lets it through and rewrites the Origin to the other console's own - its own origin check sees nothing, and the request acts on that console with the user's login. The same for its WebSocket, an `<img>` GET, and the console framed by another page | fixed: an Origin other than https://HOST, or Sec-Fetch-Site same-site/cross-site without a top-level navigation, is refused (403) and never reaches the console. The web interface's Open console (a new tab) and links still open it |
| W2 | medium | sandbox/webui_05_server_handler_cli.py:1588 (SECRET_FIELDS) | VPN profile added with the configuration chosen on the browser's computer (`file_text`): the audit log (audit.jsonl) kept the WireGuard configuration's first 500 characters - its `PrivateKey` line; Tor's `bridges_text` likewise | fixed: both fields are left out of the audit log as the other secrets are |
| W3 | low | sandbox/webui_05_server_handler_cli.py:1851 (answer), :1223 (upload) | A request with `Transfer-Encoding: chunked` got 411, but the connection stayed open and its body was read as the next request (a reverse proxy in front: another client's bytes after it). Two different Content-Length headers took the first; `+5`, `1_0` were accepted as numbers | fixed: 411 ends the connection; several or non-numeric Content-Length: 400 and the connection ends (uploads too) |
| W4 | low | sandbox/artex_web_proxy.py:183 (accept), :200 | Without a login, anyone who reaches the console proxy's port held a thread per connection without limit, and one byte every 29 s kept a head (and a TLS handshake) going without end | fixed: at most 64 connections per console proxy (one more is closed at once); handshake and head within 10 s in all (the TLS socket's, once wrapped) |
| W5 | low | sandbox/webui_05_server_handler_cli.py:1024 (uploaded), :1038 (drop_upload) | Two web logins: the second could use or drop the first's upload by its id (the docstring said "another login's" is refused; nobody passed the user) | fixed: an upload is its login's (the request's login), for its use and its drop |
| W6 | low | sandbox/webui_05_server_handler_cli.py:1380, :1433 | Service listening on IPv6: each address of a client's /64 had its own failed-login throttle (FREE tries each), though its connections are counted per /64 | fixed: the address keys of the login throttle (and the TOTP add) are the /64, as address_key counts connections |
| K1 | low | sandbox/webui_05_server_handler_cli.py:1112 (take_download) | A prepared download (GET /api/downloads/ID) is not bound to the login that prepared it | kept: the id is 192 random bits, given only to that page, valid once and for 60 s |
| K2 | low | sandbox/artex_web_proxy.py (pipe) | A console WebSocket opened stays after the web login ends (logout, idle); a terminal of the service ends with it | kept: the console has its own login; each new request is checked |
| K3 | low | sandbox/webui_02_api_changes_secrets_llm.py:589 (ssh_session_type) | The text typed into a sandbox's SSH session goes into the audit log (500 characters) | kept: it is recorded as the human's in the session's recording anyway; the audit log is the service user's 0600 file |

Read and attacked without a finding: login (scrypt, TOTP once per counter, the serialised check and its throttle by
address, address+user and user), sessions (idle and lifetime, the record's fingerprint, X-Background polls), the
CSRF token and same-origin check of every change, the Host check and `reached_at` (an address only, never a name),
the WebSocket framing (masking, fragments, control frames, 1 MiB) and the terminal limit under its lock, the
terminal kinds' checks (nothing starts with "-"), uploads (size, disk room, the half file at a deadline) and
downloads (Sec-Fetch-Site, the chunked stream, a failure before the first byte), static files (fixed lists, ETag),
the audit log's redaction of the other secret fields, the page's `el()` (textContent only) and `safeUrl` links,
the new limits `--keep` route and the monitor's "not measured" cells.
