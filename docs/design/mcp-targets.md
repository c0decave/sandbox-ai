# Design: MCP servers reach only us and the targets you released

Status: built for 0.2.25 (branch feature/mcp-targets). The user's rule (2026-11-27): an MCP server talks to sandbox-ai
and to the targets the human released - at the start or while it runs - and to nothing else; everything else is
refused and logged.

## 1. Inventory: what a server reached before this change

"Us" is the relay: every server talks MCP over the stdin and stdout of its connection (the bridge, the gateway with
the start's MCP rules, the records). That is no network connection; the modes below are about everything else.

| Server / network mode | What its container reached | What was refused | Where a refusal was logged |
|---|---|---|---|
| image, `none` (offline) | nothing (`--network=none`; a link of `--mcp-service`: `127.0.0.1:PORT` = one port of one service) | everything | nowhere (no interface; a refused link connection: `mcp_link` on stderr = supervisor.log) |
| image, `full` (egress-all) | every public address on any port, DNS to its namespace's resolvers on port 53 | private, CGNAT, loopback, link-local and metadata, documentation and reserved networks, multicast, this host's addresses | **nowhere**: nft `reject`, no record |
| image, `allowlist` | its catalog entry's hosts (pinned when each connection begins, public answers only), TCP on their ports | everything else, DNS | **nowhere** (a dropped private DNS answer: one line in supervisor.log) |
| image, `lan` | everything but the metadata services | the metadata services | **nowhere** |
| any of them + `--allow-private`, `--allow-tcp` | also what those name (accepted before the refusals - even a metadata address) | as above | nowhere |
| image behind a VPN or Tor (`vpn`, the start's `--vpn`) | as its kind, through the VPN container's namespace (its kill switch; the table loaded there; lookups redirected to the tunnel's resolver or Tor) | as its kind, and everything outside the tunnel | nowhere (the kill switch drops silently) |
| Bubblewrap form (rootfs) | as its kind, through slirp4netns (no host loopback) | as its kind | nowhere |
| endpoint (Burp host mode, `mcp_http.py`) | nothing of its own: the relay on the host speaks to `127.0.0.1:PORT` only (checked URL) | any other URL at add | `mcp add` refuses it |
| command server (`"command"`, team boards, demo) | what its launcher options give its own agent-style sandbox (team boards and demo: `--offline`) | what its firewall and proxy refuse | its run `mcp-NAME`: egress-denied.jsonl and the connection log of its log directory, `sandbox-ai approvals blocked mcp-NAME`; asks like an agent's sandbox (`--ask`) |
| helper (`--helper`) | its agent's provider, in a sandbox of its own (the lead's mode) | as that sandbox | as an agent's run |

So the six catalog servers whose target is the human's own (frida, burp, gitea, grafana, kubernetes, imap) ran
`full`: the whole internet, for one address they need - no mode said "only the target you name", and none of the
refusals left a trace.

## 2. The mode `targets`

Stored and shown as `targets` (as `allowlist` and `lan`: the word is the stored value). The server reaches:

- the relay (stdio), and loopback of its own container (a `--mcp-service` link's port);
- `--allow-tcp IP:PORT` (TCP to that address and port), `--allow-private CIDR` (any protocol to that network: also a
  public one, `/32` for one address), `--allow-host NAME:PORT` (only for `targets`: looked up when each connection
  begins, pinned in its rules and in its `/etc/hosts`, answers in your network kept - you named it - never a metadata
  service);
- nothing else: no DNS of its own (its names are in `/etc/hosts`), no other address, port or protocol.

Why names are pinned as `allowlist` pins them, with private answers allowed: the human's own target is often a name in
the LAN (`gitea.lan:3000`) or behind a CDN. A rebinding answer can only point to an address of the name the human
released; the metadata services stay refused. A name is looked up by this host's resolver (behind a VPN: the
tunnel's, through `vpn_runtime resolve`), never by the server.

Released at the start: `mcp add NAME --allow-tcp ... --allow-host ...`, `mcp set NAME --network targets --allow-...`
(the definition: every start). `mcp add` gives an own-target catalog server `targets` by default (section 6); with
nothing released it reaches nothing, and `mcp add`, `mcp list`, `doctor` say how to release its target.

The rules (vpn_runtime.egress_rules, one table for every kind): loopback, marked packets (the VPN's own), neighbour
discovery, then **the metadata services refused first** (for every kind: whatever is opened after this, a network of
yours, an address, a release, never reaches them - before, `--allow-private 169.254.0.0/16` opened them), then the
chain `released` (run-time releases), then `--allow-tcp`, `--allow-private`, the pins, then the refusal.

## 3. Every refusal is logged

Every kind's table has two dynamic sets (`refused4`, `refused6`: address . protocol . port, 4096 each) and before
each refusal a rule that adds the packet's destination (TCP and UDP). A watch per connection reads them:
`vpn_runtime.py egress-watch` runs in the server's network namespace with CAP_NET_ADMIN there (Podman: `podman
unshare nsenter --net=NS`, as the rules are loaded; Bubblewrap: in the sandbox's namespaces; behind a VPN: `podman
exec` in the VPN container, whose namespace the connections share) and prints each new destination once. The
launcher's side (`mcp_egress.Watch`, in the guard of the connection) writes one JSON line per destination to the
server's `egress-refused.jsonl` (state directory, 0600, at most 8 MiB) and one line to its stderr (supervisor.log):

    sandbox-ai mcp: egress: frida: refused 192.168.1.40:5037/tcp - your local network; release it: sandbox-ai mcp allow frida --allow-tcp 192.168.1.40:5037

Fields: time, server (its instance), kind, address, protocol, port, why (a metadata service - never released; a DNS
lookup of its own; this host; your local network; not one of its hosts; not released), release (the command, or none).
Shown by `sandbox-ai logs` (a section per server, JSON `mcp_refused`), `sandbox-ai mcp show NAME` (the newest 20,
JSON `refused`), `sandbox-ai mcp list` (the newest, with its command; JSON: the newest 5), the app's MCP page
(Properties) and the web interface's MCP page (the server's network cell). ICMP is refused but not recorded. The record is the
launcher's own file: the server never writes it (its stderr reaches supervisor.log only prefixed). A watch that does
not start costs the record, never the rules: the connection runs with its rules and says so.

## 4. Release while a server runs

    sandbox-ai mcp allow NAME --allow-tcp IP:PORT | --allow-private CIDR | --allow-host NAME:PORT [--keep] [--json]

Writes the instance's `egress-released.json` for every running instance of NAME; each connection's watch reads it
every second and adds the rules to the chain `released` (after the metadata refusal), names pinned and appended to
the container's `/etc/hosts` in place (its bind mount holds the file's inode); a new connection opens it before the
server runs. It lasts until the instance stops (its stop and its next start remove the file). `--keep` writes it into
the definition too (mcp set; a start from then on gets an instance with it). Refused: a metadata service, every
address, a command server (its sandbox is the run `mcp-NAME`: `sandbox-ai net allow mcp-NAME`), an offline server
(no interface to open), a server that does not run (without `--keep`).

The modes high and paranoid: refused while any start the server serves runs in them (the run's mode record refuses
`--allow-tcp`, `--allow-net`, `--allow-host` - modes.runtime_refusal, as `sandbox-ai net allow` is refused). What
holds there: what the definition released at the server's start.

The app: the MCP page's context menu and button "Release a target..." (the address or name, "keep for every start").

Asking (like the agent's own connections): not built. What it would take: a refused connection of an MCP server is a
SYN the kernel rejects at once - nothing waits for an answer. Asking would need the watch to hold packets (an NFQUEUE
listener in the namespace, a netlink socket with CAP_NET_ADMIN: Python's standard library has the socket but no
verdict protocol, so a reviewed implementation of it), questions written to the server's `approvals/` with a new kind
(the approvals of MCP servers are tool calls today: runtime.McpGateway), and their answers (once, run, always: always
= `mcp allow --keep`) fed back to the watch. The record and `mcp allow` give the same decision one step later: the
refusal says the command, the human runs it, the server's next try reaches the target.

## 5. Linked servers (--mcp-service)

For that start a linked server reaches the link and what you released for it, never more: `egress-all`, `allowlist`
and `lan` run as `targets` with its own `--allow-*` (an allowlist's hosts are no target you released); `targets` and
offline stay. The start says it ("beside it only what you released, targets (...) - for this start (its own
egress-all stays for its other starts)"); the definition is unchanged. The mode high (allowed since 0.2.25, the
user's decision): the linked server has no network of its own for that start - the link alone. paranoid refuses the
link (no services there). High takes no device of a service, though: the Android emulator (`device=/dev/kvm`) does not
start there, so android-debugging in high runs with `--preset-value kvm=` (the refusal says so) and frida needs a
real device. The start's line of a server names its network as that start runs it (`network: targets (...)`). See docs/design/mcp-service-link.md.

## 6. The catalog

Own-target servers (each checked by its code and PROVENANCE.md: one endpoint the human configures, no other host):

| Server | Its target | Released with |
|---|---|---|
| frida | `FRIDA_DEVICE` (a frida-server) or `FRIDA_ADB_SERVER` (an adb server); with the preset, the emulator's link | `--allow-tcp IP:27042` / `IP:5037`; the link needs nothing |
| gitea | `GITEA_HOST` (`/api/v1` only; no telemetry, no update check) | `--allow-host gitea.example.org:443` or `--allow-tcp IP:3000` |
| grafana | `GRAFANA_URL` | `--allow-host grafana.example.org:443` or `--allow-tcp IP:3000` |
| kubernetes | the kubeconfig's API server (exec plugins and auth providers refused; telemetry off unless configured) | `--allow-tcp IP:6443` or `--allow-host api.cluster.example:6443` |
| imap | `IMAP_HOST` (`IMAP_PORT`) | `--allow-host imap.example.org:993` or `--allow-tcp IP:993` |
| burp (container mode) | the scope you test; Professional activates its licence at portswigger.net once | `--allow-private 192.168.56.0/24`, `--allow-host app.example.org:443`, `--allow-host portswigger.net:443` (host mode: no network of its own) |

Compatibility: the entries keep `"network": "full"` - axross and a sandbox-ai older than this read it (axross refuses
an unknown network; sandbox-ai's `definition_from_entry` refused one too: the server would be lost) and add the server
as before. A new key of sandbox-ai's own, `"targets": {"note": TEXT}`, marks the entry: axross reads only the keys it
knows, sandbox-ai before 0.2.25 ignores keys it does not use (catalog_entries keeps the entry; the CI's
`make_catalog.py --check --sandbox-ai` with an older checkout proves it), and this version adds the server with
`targets` and says the note when nothing is released. `make_catalog.py` checks the key ({"note"}, a text of at most
600 characters, only with `"network": "full"`).

Before the user signs the new catalog: sandbox-ai's `OWN_TARGET_SERVERS` (mcp.py) names the six ids of
sandbox-ai-mcp's catalog, and `mcp add` gives them `targets` already. That needs no trust in unsigned data: it only
tightens what a signed entry asks for; an unsigned catalog's `"targets"` key is taken too (it can only narrow). A
definition added before keeps its network (it might reach a public target the human did not release by name);
`mcp list`, `mcp add` and `doctor` say "reaches the whole internet, while it needs only its own target: sandbox-ai mcp
set NAME --network targets".

The other `full` entries, unchanged (a proposal; each needs its own review before a change):

| Server | What it really reaches | Proposal |
|---|---|---|
| searxng | only `SEARXNG_URL/search` (your instance) | `targets` (an own-target server like gitea) |
| signal | Signal's service (chat.signal.org, storage, CDNs) | `allowlist` of Signal's hosts, once listed from signal-cli's code |
| telegram-user | Telegram's data centres by address (MTProto, 149.154.160.0/20, 91.108.0.0/16), or `TELEGRAM_MTPROXY` | `targets` with those networks named in the entry's note, or stays `full` |
| whatsapp | WhatsApp's web socket and media hosts (many CDN names) | `allowlist` if the hosts can be listed; else stays `full` |
| yt-dlp | any video site and its CDNs | stays `full` (its targets are the URLs the agent gives) |
| web-fetch, playwright, chrome-devtools, gowitness, whatweb | any web page the agent names | stay `full` (a browser's purpose) |
| maigret, osint-mcp, openosint | hundreds of sites and registries | stay `full` (or `allowlist` for openosint's fixed services) |
| onion-search | Ahmia and DuckDuckGo, only behind Tor | `allowlist` (ahmia.fi:443, html.duckduckgo.com:443) behind Tor |

## 7. The target you configured, released (follow-up, 2026-11-27)

**The key's shape.** `"targets": {"note": TEXT, "from": [SPEC, ...]}`; each SPEC names one variable of the entry:

| form | the variable holds | the target | example |
|---|---|---|---|
| `url` | `http(s)://HOST[:PORT][/...]` | HOST and PORT, else 443 (https) or 80 (http) | gitea `GITEA_HOST`, grafana `GRAFANA_URL` |
| `host-port` | `HOST:PORT`, `[IPV6]:PORT` | itself | frida `FRIDA_DEVICE`, `FRIDA_ADB_SERVER` |
| `host` | HOST alone; `"port"` the default, `"port_variable"` another one, `"port_by": {"variable", "ports": {VALUE: PORT}}` | HOST and the port so chosen | imap `IMAP_HOST`, 993, `IMAP_PORT`, `IMAP_TLS=starttls`: 143 |

kubernetes names none (its API server is in `KUBECONFIG_DATA`, a secret: never read; the note says to release it),
burp none (its targets are the scope you test). `make_catalog.py` checks the shape (a variable of the entry, a known
form, ports only with `host`) and sandbox-ai's own reading (`checked_target_specs`); an older sandbox-ai ignores the
key (0.2.22's reader accepts all 59 entries). `OWN_TARGET_SERVERS` (mcp.py) is the same table for the time before the
signed catalog says it.

**What is derived.** A value given with `-e VAR=VALUE` (the definition's `env_values`): an IP becomes `--allow-tcp
IP:PORT` (one in your network said with the warning `--allow-tcp` carries), a name with a dot `--allow-host
NAME:PORT`; loopback and localhost (the server's own container), a metadata address, a name without a dot and a value
that is no URL or address are said, never released. `-e VAR@SECRET`: the secret is never read for this; `-e VAR`
(your environment at each start): not known at add. Both: the note names `--allow-host NAME:PORT` to give instead.
A start's `--mcp-env VAR=VALUE` is not released by itself (a start's options can come from a board or a preset):
the start's note names the command with that address.

**Where it is asked.**
- `mcp add NAME -e VAR=...` and `mcp set NAME -e VAR=...` (or `--network targets`) of such a server, with nothing
  released: on a terminal one question, `gitea may reach gitea.example.org:443, the address you gave it as GITEA_HOST?
  [Y/n]` (your `fix_questions`: `each` asks per address); without a terminal the exact command (`sandbox-ai mcp set
  gitea --allow-host gitea.example.org:443`); `--allow-given` takes it unasked, `--no-allow-given` asks nothing;
  `--allow-*` given: nothing asked.
- The app's Add and Properties dialogs, the web interface's add form: a checked box `Release HOST:PORT, the address you
  gave it` (OK adds `--allow-given`).
- A start with a targets server that has nothing released and no link: `MCP server gitea reaches nothing (--network
  targets, nothing released): sandbox-ai mcp allow gitea --allow-host gitea.example.org:443 while it runs (the address
  you gave it as GITEA_HOST), or sandbox-ai mcp set gitea --allow-host gitea.example.org:443 for every start`.

**The switch of a definition from before** (egress-all, one of the own-target servers, in your mcp.json, not linked
for this start): a fix of kind `mcp-network` (fixes.py), `MCP server frida reaches the whole internet but needs only
192.168.1.33:27042` - `Keep it to that (--network targets)? [Y/n]` on a terminal (your fix_questions), the command
without one, done by `--fix` or `--fix-only mcp-network:frida`, listed by `--fix-plan` (the app and the web interface
ask from it). Its command is `sandbox-ai mcp set frida --network targets --allow-tcp 192.168.1.33:27042` with the
definition's own `--allow-*` beside. Where no target is known it is manual - shown with the placeholder command,
never taken: the server would reach nothing. `doctor` and `mcp list` name the same command. Never switched without
the human's answer or `--fix`.

## 8. What only a live run proves

nft's dynamic sets and `add @set` from the packet path in a rootless network namespace; `podman unshare nsenter
python3 vpn_runtime.py egress-watch` listing them; a refused SYN recorded once; `sandbox-ai mcp allow` opening a
target within a second for a connection that runs, its `/etc/hosts` appended in place; the same in a VPN container
(`podman exec`) and under Bubblewrap: `scripts/live_check.sh mcp-targets-live`.
