# Network, VPN and the proxy

[Deutsch](de/network.md) · [Guide index](README.md) · [README](../../README.md)

What the agent may reach: network policy, VPN and Tor, and the connection proxy that checks every request.

**Contents of this page**

- [Network policy](#network-policy)
  - [Git logins in the proxy (sandbox-ai git-logins)](#git-logins-in-the-proxy-sandbox-ai-git-logins)
  - [Publishing to registries and forges (sandbox-ai publish-logins, --publish)](#publishing-to-registries-and-forges-sandbox-ai-publish-logins---publish)
  - [Identities (sandbox-ai identities, --identity)](#identities-sandbox-ai-identities---identity)
  - [Changing the network of a running sandbox](#changing-the-network-of-a-running-sandbox)
  - [Saving what a run got when it ends](#saving-what-a-run-got-when-it-ends)
  - [The kill switch: cutting a running sandbox's network](#the-kill-switch-cutting-a-running-sandboxs-network)
- [VPN](#vpn)
- [Connection proxy](#connection-proxy)
  - [Package guard](#package-guard)
  - [Supply chain check](#supply-chain-check)
  - [DNS blocklists](#dns-blocklists)
  - [Secret guard](#secret-guard)

**At a glance**

- **Default deny:** each start has its own network namespace with nftables; only the agent's provider hosts are allowed, on TCP/443, and there is no DNS ([Network policy](#network-policy)).
- **Open more, by option:** `--allow-pypi`, `--allow-github`, `--allow-npm`, `--allow-host NAME`, `--allow-domain DOMAIN`, or a bundle with `--profile development`; `--offline` closes everything, `--egress-all-allow` opens everything.
- **Anything else becomes a question** on your desktop instead of a silent failure ([Approvals](approvals.md#approvals-and-browser-requests)).
- **A running sandbox:** change its network without a restart ([Changing the network of a running sandbox](#changing-the-network-of-a-running-sandbox)); cut it at once with the [kill switch](#the-kill-switch-cutting-a-running-sandboxs-network).
- **Tor and VPN** profiles: [VPN](#vpn). **The connection proxy** logs every request, checks every `git push` and adds secrets on the wire: [Connection proxy](#connection-proxy).

## Network policy

Each invocation gets its own network namespace with nftables, **default
deny**. Only the agent's provider hosts are resolved at start, pinned in
`/etc/hosts` and allowed on **TCP/443**. There is no DNS inside by default.

| Agent | Default HTTPS hosts |
|---|---|
| Codex | `api.openai.com`, `chatgpt.com`, `auth.openai.com` |
| Claude | `api.anthropic.com`, `console.anthropic.com`, `claude.ai`, `claude.com`, `platform.claude.com` |
| OpenCode, OpenCode 2 | `opencode.ai` |
| Hermes | `portal.nousresearch.com`, `inference-api.nousresearch.com` |
| DSH | `api.deepseek.com`, `platform.deepseek.com` |
| Qwen Code | `chat.qwen.ai`, `portal.qwen.ai`, `dashscope.aliyuncs.com`, `dashscope-intl.aliyuncs.com` |
| Mistral Vibe | `api.mistral.ai` (its account hosts console, auth and chat on mistral.ai: `--vibe-enable account`) |
| ZCode | `api.z.ai` (the Coding Plan's OpenAI-compatible API; `--zcode-enable catalog\|account\|packages` open `zcode.z.ai`, `cdn-zcode.z.ai`, its login hosts, GitHub and npm for plugins - never its event and feedback paths) |
| Goose, OpenHands, nanobot, Letta Code, Pi, oh-my-pi | none: their model comes with `--api-key` or `--llm`, which open its host |

Whenever `api.anthropic.com` is allowed, Anthropic's published ingress ranges
`160.79.104.0/23` and `2607:6bc0::/48` are allowed on TCP/443 too, so the API
stays reachable if DNS rotates during a long session. OpenAI publishes no
stable ranges; its hosts stay DNS-pinned.

| Option | Effect |
|---|---|
| `-p`, `--profile NAME` | A named bundle (repeatable): `development` = provider + PyPI + GitHub + OpenAI and Anthropic APIs; `frontier` = `--frontier`; `dns`, `egress-all`, `offline` = the options below. The wizard uses the same profiles. |
| `-f`, `--frontier` | Also allow all OpenAI and Anthropic hosts above, for any agent. |
| `-y`, `--allow-pypi` | `pypi.org`, `files.pythonhosted.org` |
| `-g`, `--allow-github` | `github.com`, `api.github.com`, `codeload.github.com`, `raw.githubusercontent.com`, `objects.githubusercontent.com`, `release-assets.githubusercontent.com` |
| `-gl`, `--allow-gitlab` | `gitlab.com`, `registry.gitlab.com` |
| `-ak`, `--allow-kernel-org` | `kernel.org`, `www.kernel.org`, `git.kernel.org`, `cdn.kernel.org`, `mirrors.kernel.org`, `lore.kernel.org` |
| `-dd`, `--allow-duckduckgo` | `duckduckgo.com`, `html.duckduckgo.com`, `lite.duckduckgo.com`, `links.duckduckgo.com`, `api.duckduckgo.com` |
| `-an`, `--allow-npm` | `registry.npmjs.org` |
| `-A`, `--allow-host NAME` | Resolve and pin a name; allow TCP/443. Names are case-insensitive (`Example.org` is `example.org`). `*.DOMAIN` allows every name below DOMAIN (see below). |
| `-ad`, `--allow-domain DOMAIN` | DOMAIN and every name below it: exactly `--allow-host DOMAIN --allow-host '*.DOMAIN'`, with the same checks (see below). |
| `-sw`, `--allow-shared-wildcard '*.DOMAIN'` | A wildcard below a shared service where anyone can rent a name (`*.blob.core.windows.net`): giving it here is your confirmation of that risk (see below). |
| `-ys`, `--yes` | Answer the start's risk question with yes, for scripts (a wildcard below a shared service given with `--allow-host`). |
| `-a`, `--allow-net IP_OR_CIDR` | Every port and protocol of an address or network; `--allow` is its older name (still taken everywhere: the command line, project files, presets, board files). |
| `-t`, `--allow-tcp IP:PORT` | Exactly one TCP port on one address (IPv6: `[ADDR]:PORT`). `NAME:PORT`: that port on every address the name points to, now and later (it follows the name; a private address too, you named it). |
| `-u`, `--allow-udp IP:PORT` | One UDP port on one address (`[ADDR]:PORT`; `IP:FIRST-LAST`, up to 64 ports), through the connection proxy's UDP relay: every datagram recorded (see [UDP targets](#udp-targets)). |
| `-P`, `--allow-host-port PORT` | Podman: `127.0.0.1:PORT` in the sandbox reaches the same port on the host's loopback (repeatable). |
| `-R`, `--dns` | Real DNS via `1.1.1.1` and `8.8.8.8` (UDP/TCP 53 to them only). |
| `-ns`, `--nameserver IP` | Use this resolver instead (repeatable; implies `--dns`). |
| `-E`, `--egress-all-allow` | Allow every outbound destination and port; implies `--dns`. |
| `-nd`, `--no-provider-defaults` | Drop the agent's default hosts. |
| `-o`, `--offline` | No external network at all. |
| `-sn`, `--subnet CIDR` | The sandbox's own IPv4 network on the default network (both backends): the sandbox `.100`, gateway `.2`; see below. |
| `-s6`, `--subnet6 CIDR` | Podman: the sandbox's own IPv6 `/64` (`::100`, gateway `::2`). |
| `-nw`, `--network NAME`, `-ip`, `--ip`, `-i6`, `--ip6` | Podman: existing private network, static addresses. |

**A name that does not resolve at the start.** Each allowed name is looked up on its own (asked again a few times, about 12 seconds in all). Then:

- **Needed names** (the agent's provider hosts, an `--api-key`'s host, the `--llm` server): the start is refused in one block. It says which names, the error in words ("no answer from the resolver", "the name does not exist"), whether the others resolved, and what helps.
- **Every other allowed name** (`--allow-host`, a host set, the project file, names approved always): the start goes on and says once "N of M allowed names do not resolve now".
  - The name is released but not pinned. At the agent's first lookup the launcher resolves it on the host and pins it (public addresses only; with `--ask off` nothing answers, so `net allow` opens it).
  - `net show` and the app's *Allowed now* mark it "not resolved yet".
  - A name that does not exist (NXDOMAIN) is said as such (typo or gone host) and not looked up again in the run.
- **No name resolves:** no DNS in Podman's network (or on this host). One message, saying whether this host's own resolver answers (then pasta cannot reach it: a 127.0.0.53 stub, a VPN that took the resolver). `sandbox-ai doctor` checks both (*DNS*).

A restart (`resume --restart`, the app's Restart, `mode --restart`, `agents add --restart`) looks up the needed names before it stops the running session; if they do not resolve, it keeps running as it was.

**Widening, in short**

- `--dns` resolves names but opens no addresses. Resolvers can carry data out in query names, so it is a deliberate widening.
- `--egress-all-allow` keeps inbound traffic and forwarding closed and this host itself hidden, but the local network is reachable, including services the host offers on its LAN addresses.
- **This host itself, in every mode but `open`:** its loopback and the addresses that lead to it - Podman's `host.containers.internal` (`169.254.1.2`), slirp4netns's gateway (`10.0.2.2`, the `.2` of `--subnet`), on a Mac podman machine's `192.168.127.254` (the Mac's own `127.0.0.1`) and its gateway `192.168.127.1` (gvproxy, whose API forwards ports to the Mac). Neither `--egress-all-allow` nor a range (`--allow 0.0.0.0/0`, at the start or during the run) reaches them, for the agent, the proxy and the session's MCP servers alike: only `--allow-host-port PORT` and a pair you name (`--allow-tcp ADDRESS:PORT`, an answered question) do. A refusal is a closed port, recorded in `egress-denied.jsonl`.
- **Names in mode `open`** resolve with this host's own resolver, as on the host (LAN names too): pasta's forwarder `169.254.1.1` (in podman machine the VM's resolver, gvproxy, which asks the Mac's), slirp4netns's `10.0.2.3` (with `--subnet` its `.3`); each sends the lookup to this host's `/etc/resolv.conf` nameservers, a systemd-resolved `127.0.0.53` too. `--nameserver` wins; `lax` and `--dns` ask `1.1.1.1` and `8.8.8.8`. The plan shows it as `host_resolver`.
- The security mode `open` shows the host's loopback too: `169.254.1.3` with Podman on Linux (pasta 2024_08_21 or later), the gateway `10.0.2.2` with Bubblewrap, `192.168.127.254` (the Mac's own `127.0.0.1`) through podman machine ([security modes](security.md#security-modes)).
- `127.0.0.1` is the sandbox itself, except ports opened with `--allow-host-port`.
- IP filtering cannot tell apart domains that share CDN addresses; the connection proxy does: a TLS connection to an address opened for the run's hosts must name one of them (another name is asked about or refused), and so must each request's Host header. On an address you opened yourself (`--allow-tcp`, `--allow-net`, a connection you approved) a name that is new on it (the TLS server name, or the Host of plain HTTP; not the name the approved connection's question showed) is asked about once - Allow once, for this run or always (always remembers the name, not the address); a refusal is said to the client (`403`, `sandbox-ai: refused: ...`; for TLS inside a handshake of the session CA), never a bare close. `--decide address-names[@ADDRESS]=allow` lets every name there pass without a question, recorded (the pentest profiles *everything* set it: a Host header injection is the test), and the question offers it for its address (`sandbox-ai approvals allow ID --all-of-kind --host`, for the run or kept with `--keep`); with `--ask off`, `--ask allow` or everything outbound allowed nothing is asked, and the connection log names each name used there. Without the proxy (`--no-proxy`) the address alone decides.
- Podman uses `pasta`, Bubblewrap `slirp4netns`; no ports are published.
- **A destination nobody allowed never completes a handshake with the proxy** (the SYN gate): its SYN is held while you are asked (`connecting`, never `established`) and answered with a reset once denied or not asked. Without questions (`--ask off`) the refusal is still recorded: the destination is in `egress-denied.jsonl` (the Activity page, `sandbox-ai logs`) - not in the proxy's connection log, which never saw it. With a wildcard and real DNS (`--dns`, `--nameserver`) the gate is off for the run and the start says so.
- **A scan of an address nobody allowed is one question** (0.2.84): the ports waiting there at that moment are one question for the address (the answer, also "always", covers each port it names; one that comes while it is open is asked about with the next), and the gate keeps at most 8 questions open, so a request or a push of the run is still asked. Past the 512 lookups asked below one wildcard (subdomain enumeration), the next names there fail (`SERVFAIL`, not "no such name") and the run's Blocked list says so once.
- **A port scan of an allowed address sees each port's own state** (dial first, 0.2.84): a connection to what `--allow-net`, `--allow-tcp` or an approved address and port let through is held until the proxy has dialed the destination itself - open: the handshake completes (the proxy uses its own dial, the target sees one connection); closed: `connection refused`; unreachable: `no route to host`; no answer within 5 s: it stays held (filtered). Each answer is kept 30 s (open: an hour, corrected by the next refused dial). The first connection to a new address and port waits about a second (the client's SYN comes again); HTTPS of a name you allowed, `--llm`'s server, nameservers and host ports are not dialed first, and a run behind Tor has no dial first (tor answers every handshake itself). No raw sockets: `nmap -sS`/`-sU` cannot run, use `nmap -sT -Pn` (without `-Pn` nmap first pings ports 80 and 443). Without the gate (wildcard with real DNS, see above) every allowed port shows open.
- **A scan cannot take the model's connection's place** (0.2.84): the proxy serves 512 connections at once; 32 of them are kept for the run's named destinations (an allowed name's HTTPS - the model provider's -, `--allow-tcp`, host ports) and one address holds 256 at most. Beyond that a connection is reset at once, the connection log says how many, and the first time a resource warning says it (Safety checks). Keep scanners below it (fewer parallel probes for nmap, fewer threads for ffuf or gobuster).
- **A range that holds this computer's own address is said at the start** (0.2.84): `--allow 192.168.1.0/24` with this computer at 192.168.1.11 (a second address, a container bridge) lets the sandbox reach what listens there on this computer, past `--allow-host-port`. The start warns, naming both; narrow the range if that is not meant.
- **A cloud's metadata service you open is said** (0.2.91): `--allow-net 169.254.0.0/16` (any range or notation that holds 169.254.169.254, fd00:ec2::254 or another cloud's metadata address) and `--allow-tcp 169.254.169.254:80` stay open - you named them - with a warning at the start, at `net allow` and in the app's and web interface's confirmation: on a cloud VM the sandbox can take this host's cloud credentials there (its instance role, tokens). A name is never followed there. MCP servers follow the same rule (see the MCP guide).
- **A successful `connect()` is no proof of reachability** (a finding of the 2026-12 containment test, PENT-02). With `slirp4netns` (Bubblewrap) the TCP handshake is finished locally, so `connect()` to a forbidden address or port succeeds - but no byte reaches the destination: the firewall and the connection proxy refuse it behind the handshake; slirp4netns's local handshake is its own, not the proxy's. A port scanner inside reports every port open; check with data (`curl`, a read), and read the Blocked list for what was refused.

**A name follows its addresses (`-ab follow`, the default, 0.2.84).** Many hosts have several addresses, and a CDN changes them. A name you allowed opens every address it points to, now and later, for what it was allowed for (HTTPS on 443 for `--allow-host`, the port of `--allow-tcp NAME:PORT`) - you allow the name once, not each address:

- **Where the addresses come from:** the start (every A and AAAA record, pinned), each answer the sandbox's DNS stub forwards for the name (opened before the answer reaches the agent), and this computer's resolver when the agent connects to an address it found itself (asked through the launcher, within 2 s; with `--ask off` only what was learned).
- **Private addresses** (exactly 10/8, 172.16/12, 192.168/16, ULA fc00::/7, CGNAT 100.64/10) only for a name *you* gave by name: `--allow-host NAME`, `--allow-tcp NAME:PORT`, the project file, `net allow`. A name below a wildcard, a host set's, the provider's, an approved lookup's: public addresses only (DNS rebinding).
- **Never, except mode open:** in the security mode `open` any name follows into private and link-local addresses and to the clouds' metadata services (the start says it once); the rest of this line holds there too. Elsewhere never: loopback, link-local, the clouds' metadata services (169.254.169.254, fd00:ec2::254 ...), NAT64, 6to4 (2002::/16), Teredo (2001::/32), site-local (fec0::/10), 0/8, the documentation ranges, the sandbox's own addresses, networks and gateway (at the start and `net allow` too), what the kill switch cuts, what the administrator's `allow_within` leaves out. Mode `paranoid` and a mode made stricter during the run follow nothing; your "deny for this run" (or "block always") of an address and port holds over following, also one given after the name followed there.
- **Bounded:** at most 64 addresses per name; 2048 address and port pairs per run for the names you gave, a share of 512 of its own for any other name (below a wildcard, a host set's), so those never use up yours. An address no answer gave its name for 30 minutes is closed again (a pin stays).
- **Taken back with the name:** `net revoke --allow-tcp NAME:PORT` closes what it followed to on that port, `--allow-host NAME` on 443 alone (its `--allow-tcp` ports stay).
- **Where to see it:** the start says `--allow-tcp NAME:PORT → addresses, followed`; `sandbox-ai net show` lists *Names that follow their addresses* (`NAME → addresses, followed`, with how each was learned: pinned, its DNS answer, this computer's resolver); each opening is in `dns.jsonl` (`followed`, `proof`).
- An address no allowed name points to is still asked about (the SYN gate), and dial first applies to followed addresses too.
- `--address-by-name verified` (or `address_by_name` in your defaults, the app's Settings, the web Defaults) turns following off; `ask` asks about every such address. Design: [docs/design/name-follows-addresses.md](../../docs/design/name-follows-addresses.md).

**Addresses of a released name (`-ab verified`).** With `verified` a released name (`--allow-host`, a host set, a wildcard, the provider's, one allowed during the run) is pinned to the addresses it had then. A CDN gives a name many changing addresses, and a program with its own resolver (DoH, `--dns`) gets others. A connection to such an address passes without a question once it proves the name (with `follow` this check applies to what following does not open):

| Connection | What must hold |
|---|---|
| TLS the proxy opens | The address is one this host's resolver gives the name now, or lies next to one (same /24 or /48 as a pinned or resolved address); nothing is sent elsewhere. The server's certificate verifies for the name (else the connection is closed). Every request names it as `Host` (no domain fronting). After 8 certificates in a run that did not prove their name, only resolver addresses pass. |
| TLS left unopened (`--no-inspect`), plain HTTP | This host's resolver gives that address for the name now (asked through the launcher, kept a minute; with `--ask off` no launcher watches, so it is refused). |

- **Never by name** (the mode `open` opens every address anyway): private, loopback, link-local, CGNAT, NAT64 or metadata addresses (DNS rebinding), what the kill switch cuts, a name with a canary token, a port other than 443, a run without the proxy. Mode `paranoid` takes the certificate only.
- The address opens for that name alone; every later connection proves its own name again.
- **Where to see it:** the connection log records each pass (`by_name`: the name, how it was proven); `sandbox-ai net show` lists them under *Passed by name (not released by you)* (app: Approvals › Inspection › Allowed now; web: Network card); `sandbox-ai report` says why. `doctor` and the start's summary name the setting. `ask` asks about every such address.
- Design and threat model: [docs/design/address-by-name.md](../../docs/design/address-by-name.md).

**Host wildcards.** `--allow-host '*.example.com'` (at the start, or `sandbox-ai net allow` during the run) allows every name below `example.com` (`api.example.com`, `a.b.example.com`), not `example.com` itself: give both for both.

- Nothing is pinned at the start. At the agent's lookup the DNS stub holds it and files a question; the launcher answers on the host at once (public addresses only, inside the administrator's `allow_hosts`), the stub hands the addresses back, and the name is pinned and open for the run.
- Needs two labels below it (`*.com` is refused) and a sandbox that asks (not `--ask off`, not `--no-proxy`).
- `net revoke` takes a wildcard back; names already opened below it stay open for the run.

**Wildcards and real DNS.** With `--dns`, `--nameserver` or the profile `dns` the agent asks the real nameservers, never the stub, so no lookup opens a wildcard name. With `address_by_name follow` (default) or `verified` the proxy opens it instead: a connection to `api.example.com` passes once it proves the name (HTTPS on 443; the name's certificate, or for a `--no-inspect` host this host's own lookup; at an address this host's lookup gives or next to one). The start says so once.

- Other ports and plain HTTP (80) are never opened by name: they are asked about, address by address.
- With `address_by_name ask` nothing opens those addresses, so the start refuses the wildcard with real DNS and names the ways out: drop `--dns`, name the hosts (`--allow-host api.example.com`), or `--address-by-name verified`. On a terminal it asks which; the app's Board offers buttons.
- The refusal says where the domain, the DNS and the setting came from (start options, a session's options, the project file, your defaults).
- `sandbox-ai net allow` keeps the same rule during the run.

**Wildcards below a shared service.** Anyone can rent a name below a hosting, cloud or tunnel service: `*.blob.core.windows.net` reaches every Azure storage account, so the agent could open any server rented there and send data to it. Such a wildcard needs your confirmation of that risk. It is one of:

- a suffix of the Public Suffix List's PRIVATE section;
- one of sandbox-ai's own list of hosting, tunnel and request-catcher services;
- a name above one, such as `*.amazonaws.com`.

How to confirm:

| Where | How |
|---|---|
| Start | `--allow-shared-wildcard '*.blob.core.windows.net'` (the option is the confirmation); or `--allow-host` on a terminal, which says the risk and asks "allow anyway? [y/N]" (`--yes` answers yes, for scripts). Elsewhere `--allow-host` refuses, naming `--allow-shared-wildcard`. |
| Running | `sandbox-ai net allow RUN` takes the same options; the app and the web interface ask first, naming the shared suffix. |

- The start warns; the run records it (`run.json` `shared_wildcards`); `net show` marks it with its risk; `sandbox-ai report` lists it as a finding.
- The security modes high and paranoid refuse it (as every `--allow-host`). The administrator's policy can forbid it (`forbid_shared_wildcards: true`, or `--allow-shared-wildcard` in `forbid`), however it is given.
- Always refused, confirmed or not: a top-level domain (`*.com`), a registry's public suffix (the list's ICANN section: `*.co.uk`, `*.kyoto.jp`), and every wildcard while the list cannot be read.
- `--allow-domain` of a shared service stays refused (name the wildcard yourself).

**Whole domains.** `--allow-domain example.com` is `--allow-host example.com --allow-host '*.example.com'`: the domain and every name below it.

- It is expanded right after the options are read, so it is checked, shown and enforced like the two (`net show` and the plan list the name and the wildcard).
- The value is a lower-case ASCII domain (other scripts in `xn--` form); `*.example.com`, `.example.com` and `example.com.` mean `example.com` too.
- Refused, as the wildcard is: a public suffix (`com`, `co.uk`) and a shared hosting service (`github.io`, `herokuapp.com`, a name below one).
- The strict modes (high, paranoid) refuse it like `--allow-host`, and so does a policy that forbids `--allow-host`.
- It works wherever `--allow-host` does: command line, project file, preset, `sandbox-ai net allow` and `revoke` (`--keep` writes `--allow-domain DOMAIN` into the project file).

**Several in one value.** `--allow-net`, `--allow-host`, `--allow-domain`, `--allow-tcp`, `--allow-host-port`, `--nameserver`, `--no-inspect` and `--vpn-bypass-tcp` take one or more items in one value, separated by commas and/or spaces (quote a value with spaces):

- `--allow-host "pypi.org, files.pythonhosted.org *.example.com"`
- `--allow-tcp 10.0.0.5:22,[2001:db8::5]:443`
- `--allow "10.0.0.0/8 192.168.1.0/24"`
- `--allow-host-port 8080,11434`

Rules:

- Same as the option once per item: each item is checked alone, one bad item refuses the whole option and names it (`--allow-host "pypi.org,*.co.uk"` is refused for `*.co.uk`), a repeated item counts once, empty items (`a,,b`) are dropped.
- It holds everywhere these options are read: command line, project file (`.sandbox-ai.json`), a preset's options, an MCP server's options, `sandbox-ai resume`, `sandbox-ai net allow` and `revoke` (`--keep` writes one option per item), the app's fields (one or more per line), the web network card.
- Options whose values contain a comma or space by meaning stay one value each: `--api-key HOST=NAME[=SECRET]`, `--allow-http 'HOST METHODS PATH'` (`GET,HEAD`), paths and mounts (`--mount`, `--copy`, `--rules`), `NAME=VALUE` pairs, `--profile` (repeat it).
- Every option takes exactly one word: `--allow-host a.example b.example` does not add `b.example` (the start refuses the extra word; in `sandbox-ai net allow -A a.example RUN` the next word is the run). Quote the list.

**Services on your own host** (a local Git server, a database): `pasta` gives the sandbox the host's own IP address, so that address leads back into the sandbox (this avoids clashes with other machines but hides the host). An `--allow-tcp` or `--allow-net` of exactly that address (or an allowed host that resolves to it) gets the sandbox a network of its own instead - `10.231.0.0/24` or the next free one, said at the start, as if `--subnet` had chosen it - so that the named port (every port, for `--allow-net`) is reached on the host; an `--allow-net` range holding it leaves the host hidden. `sandbox-ai net allow RUN --allow-net ADDRESS` (or `--allow-tcp`, `--allow-udp`) of that address on a running sandbox without such a network says so and offers the restart that gets it one (its conversation continues). On ports 80 and 443 of an allowed address only HTTP and TLS pass (another protocol there would carry HTTP past the checks); the refusal names the switch that passes it, `sandbox-ai approvals kinds RUN parse-safety@ADDRESS=off`. UDP to port 443 goes to the HTTP/3 gateway; another protocol there needs `--allow-udp ADDRESS:443`. For the host's loopback use `--allow-host-port PORT`:

- pasta forwards `127.0.0.1:PORT` in the sandbox to the same port on the host's loopback; nothing else on the host becomes reachable.
- A remote such as `http://localhost:3080/...` works unchanged. With `--podman-url` "the host" is that machine.
- Only the Podman backend with its default network; conflicts with `--offline`, `--network` and `--backend bwrap`.

```bash
./sandbox-ai claude --workspace "$HOME/src/demo" --allow-host-port 3080
```

**The sandbox's own addresses** (`--subnet`, `--subnet6`). Without them Podman's `pasta` gives the sandbox the host's addresses, and Bubblewrap's `slirp4netns` uses `10.0.2.0/24` (sandbox `10.0.2.100`, gateway `10.0.2.2`, DNS forwarder `10.0.2.3`) and `fd00::/64`.

- `-sn`, `--subnet CIDR`: another IPv4 network on either backend (for example when a VPN or LAN uses `10.0.2.0/24`). Laid out as slirp4netns does: sandbox `.100`, gateway `.2`, DNS forwarder `.3` (Podman: `pasta -a .100 -n PREFIX -g .2 --dns-forward .3`; Bubblewrap: `slirp4netns --cidr`).
- `-s6`, `--subnet6 CIDR`: the same for IPv6 with Podman, a `/64` in `fc00::/7` (sandbox `::100`, gateway `::2`). slirp4netns always uses `fd00::/64`, so Bubblewrap refuses it.

```bash
./sandbox-ai claude --subnet 10.20.0.0/24 --subnet6 fd20::/64
```

Refused:

- networks outside the private ranges (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `100.64.0.0/10`, `fc00::/7`), so also loopback, link-local and multicast;
- an address instead of the network (`10.20.0.100/24`);
- IPv4 prefixes outside `/8` to `/25` (the sandbox takes the 100th address) and IPv6 prefixes other than `/64`;
- a network that overlaps one this host routes to (`/proc/net/route`, `/proc/net/ipv6_route`; not checked with `--podman-url`, whose routes are another machine's);
- a network that holds a destination the run allows (`--allow-net`, `--allow-tcp`, a resolver, a pinned host's address): it would reach the sandbox's own link, gateway or DNS forwarder instead. The one exception is `--nameserver` at `.3`, the backend's forwarder to the host's resolvers.

Also:

- Remembered approvals inside the network are skipped with a note; `sandbox-ai net allow` refuses destinations inside it.
- `--subnet` conflicts with `--offline`; with `--network NAME` the Podman network decides (use `--ip`/`--ip6`).
- The firewall, the connection proxy (it redirects to loopback), `/etc/resolv.conf` and `--allow-host-port` stay the same.
- With `--subnet` Podman's sandbox no longer shares the host's address: the host's LAN address leads to the host (as with Bubblewrap), reachable only where the options allow.
- The `--dry-run` plan shows the addresses as `sandbox_network`; the start names a chosen network.

**Your defaults:** `~/.config/sandbox-ai/defaults.json` sets the network for every start that does not choose one (options and project files win):

```json
{"version": 1, "subnet": "10.20.0.0/24", "subnet6": "fd20::/64", "keep_days": 90}
```

| Key | Effect |
|---|---|
| `log_days` | Logs older than this many days are removed (default 30, 0: never). |
| `file_reads` | `folders` (default), `files` or `off`. |
| `connection_bodies` | `all` (default): binary answers are logged up to `response_body_limit` like text ones; `text`: only their size, SHA-256 and first bytes. |
| `response_body_limit` | KiB of an answer's body the connection log keeps, 1 to 65536 (default 512). |
| `response_media` | `true`: images, video and audio answers are stored too; `false` (default): their type, size and SHA-256 only. |
| `tls_debug` | `true`: the TLS proxy's debug record in each record of the connection log (TLS details, decisions, timings, its own answers); `false` (default). From the next start ([observe](observe.md#the-servers-answer-and-the-tls-proxy)). |
| `redact_activity` | `false` (default) or `true`: redact the records (connection log, LLM traffic, MCP calls, processes, Activity), the proxy's keys, the start's secrets and the canary tokens too; off, they are as sent. From the next start; `--redact-activity` and `--no-redact-activity` win ([observe](observe.md#redaction-of-the-records)). |
| `keep_days` | Stopped starts unused that many days are removed by every new start and by `sandbox-ai gc` (without `--older-than`). Unset: `gc` and its daily pass use 90 days, 14 days after that was first said. `0` keeps them until you remove them. |
| `name_style` | `"codename"` (default) or `"project"`: starts without `--name` are named `AGENT-PROJECT-xxxx` as before 0.1.78. |
| `mode` | The [security mode](security.md#security-modes) of every start that does not choose one. |
| `usage_limits` | The limits an account or API key has left: an object `{"passive", "warn", "interval", "show", "poll", "subscription", "admin"}` ([usage and limits](llm.md)). |
| `pentest_profile` | The name of a [pentest profile](#pentest-profiles) every start without `--pentest-profile` applies. |
| `instructions` | The name of a [prompt of your library](prompts.md) (or the absolute path of a `.md` file) every start without `--instructions` is told. |

- See [disk space](sessions.md#disk-space-what-sandbox-ai-keeps-and-gc), [every start](sessions.md#every-start-names-detach-keep-resume) and [the logs](observe.md#egress-and-file-access-logs).
- It is read only if it lies outside every workspace, rw mount and `--state-dir`, and it is not used with `--offline` or `--network`; on Bubblewrap `subnet6` is left out.
- The administrator's policy can set a default and a ceiling ([Administrator policy](security.md#administrator-policy)).

**Pushing to GitHub:** `--git-token-env https://github.com=NAME` hands the token in the host variable `NAME` to Git for `https://github.com` only (a credential helper set through `GIT_CONFIG_*`; also as `GH_TOKEN` for `gh`) and implies `--allow-github`.

- Nothing is written to the sandbox HOME; helpers from a `~/.gitconfig` there are ignored for GitHub.
- `--git-identity` commits as the host's `user.name` and `user.email`.
- **The agent can read the token** and could pass it on over GitHub itself (a gist, say). Use a **fine-grained token** for the needed repositories only, with `Contents: Read and write` only and a short expiry; protect important branches.
- To keep the token from the sandbox: `--token-proxy` (below) or [`sandbox-ai git-logins`](#git-logins-in-the-proxy-sandbox-ai-git-logins).
- Still open: that proxy on the host instead of in the sandbox's pod, and a ref policy (which branches a push may change); see [TODO.md](../../TODO.md).

```bash
export SANDBOX_GH_TOKEN=github_pat_...   # fine-grained, selected repositories only
./sandbox-ai claude --git-token-env https://github.com=SANDBOX_GH_TOKEN --git-identity
```

**Pushing to your own Git server** (Gitea, Forgejo, GitLab, ...): `--git-token-env URL=NAME` hands the token in `NAME` to Git for exactly that `URL` (scheme, host, port, no path; repeatable).

- Write the user as `https://USER@HOST:PORT`; without one Git sends `x-access-token`, which Gitea, Forgejo and GitLab accept with a token.
- **Loopback** (`localhost`, `127.0.0.1`, `[::1]`): implies `--allow-host-port PORT`, needs Podman with its default network; plain `http` is accepted only there.
- **Other hosts:** `https` only; implies `--allow-host HOST` (pinned, TCP/443); a different port also needs `--allow-tcp IP:PORT`.
- The URL must match the remote's host exactly: a token for `http://localhost:3080` does not answer for `http://127.0.0.1:3080`.
- Helpers from a `~/.gitconfig` in the sandbox are ignored for that URL. The agent can read the token (as `SANDBOX_GIT_TOKEN_0`, ...): limit it to the needed repositories.

```bash
export SANDBOX_GITEA_TOKEN=...   # Gitea: Settings -> Applications, scope repository
./sandbox-ai claude --git-token-env https://alice@git.example.internal=SANDBOX_GITEA_TOKEN --git-identity
```

**Other token sources**

- `--git-token-file URL=FILE`: a file that belongs to you, mode `0600`, not a symlink, outside every workspace (a plain file: the start says so once).
- `--git-token-secret URL=NAME`: kept encrypted in `sandbox-ai secrets`.
- A token typed into `sandbox-ai wizard` (input hidden) is kept as the secret `GIT_TOKEN_HOST` since 0.1.98; the project configuration names only the secret, never the token.
- Token files an older wizard wrote under `~/.config/sandbox-ai/tokens/` move into the secrets (with a primary password: at the next unlock; else at first use). Each file then names its secret, so a project file with `--git-token-file` keeps working, and the start says once which `--git-token-secret` to write instead.

**Tokens the agent never sees:** with `--token-proxy` (`-tp`) the tokens of `--git-token-env`, `--git-token-file` and `--git-token-secret` stay out of the sandbox.

- They go only to the connection proxy (its directory is unreadable to the agent). It adds them to Git's own requests (`info/refs`, `git-upload-pack`, `git-receive-pack`) to exactly the HTTPS server whose certificate it checked.
- The agent clones and pushes as usual, through the privacy check, but cannot read a token, use it for the server's API or send it elsewhere. The token never appears in the connection log.
- Plain `http` only to a server on this host's loopback (a local Gitea, via `--allow-host-port`). `--git-credentials` is not supported this way; `gh` gets no `GH_TOKEN`.

```bash
sandbox-ai claude --git-token-secret https://github.com=GH_PUSH --token-proxy --git-identity
```

**Your existing Git logins:** `--git-credentials FILE` takes logins from a file in the format of Git's `store` helper, usually `~/.git-credentials` (one URL per line: `https://` then `USER:PASSWORD@HOST[:PORT]`).

- Each login answers for its server like a `--git-token-*` option, with the same network rules: `http://localhost:3080` implies `--allow-host-port 3080`, `https://github.com` implies `--allow-github` and `GH_TOKEN`, others `--allow-host HOST`.
- The file belongs to you, has mode `0600`, is not a symlink, lies outside every workspace; it is read on the host and never mounted.
- As in Git, the first line for a server wins and a path does not narrow it; a `--git-token-*` option for the same server wins over the file.
- Unusable lines (plain `http` to another host, a loopback server without the Podman default network, malformed) are skipped with a note naming the line number, never its content. A file without any usable login is refused.
- **The agent can read every login it is given** (`SANDBOX_GIT_USER_0`/`SANDBOX_GIT_TOKEN_0`, ...): keep only tokens in that file, not account passwords, or use a separate file.

```bash
./sandbox-ai claude --git-credentials ~/.git-credentials --git-identity
```

### UDP targets

Since 0.2.84 a run reaches UDP ports you name: SNMP (161), DNS to a target's own nameserver, NTP, TFTP, SIP, IKE, any
unicast UDP. `--allow-udp 192.0.2.10:161` at the start (several: `192.0.2.10:161,192.0.2.53:53`, a short range
`192.0.2.10:5060-5061`), `sandbox-ai net allow RUN --allow-udp IP:PORT` while it runs (`net revoke` takes it back;
the app's and the web's network card: *IP:PORT (UDP)*), the pentest presets' `--preset-value udp=161,53`.

- **Through the relay, recorded**: the firewall redirects each pair's datagrams to a port of its own on the proxy's
  loopback (15100 on, 128 pairs at most; the relay binds them all when the proxy starts, and only it may answer from
  them); the relay sends them on from its own socket and the answers back. Every datagram is in the connection log
  with its direction, time and bytes (`event` `udp`, the first 256 KiB each way per flow: the setting
  `tcp_capture_limit`; at most 4096 datagrams per flow and 16 MiB for every flow together until written - beyond,
  counted as `not_kept`) - the Connections page, the web's *Requests and answers* and `sandbox-ai logs
  --connections` show each flow's datagrams as a hex dump, *Parsed* reads SNMP (version, community, PDU, OIDs and
  values) and DNS (question, answers); a flow is labelled `snmp`, `dns`, `ntp`, `tftp`, `sip`, `ike`, `dtls`, `quic`
  by its first bytes, else by the port. *Copy as Python script* sends the client's datagrams again.
- **Nothing else of UDP leaves**: not another port, not another address, not the relay's own to a port that is no
  pair. ARTEX's datagrams take the same way and are labelled ARTEX.
- **The kill switch, a stricter mode and a revoke** close a pair at once (the relay checks the kill switch for each
  datagram too); `high` and `paranoid` refuse `--allow-udp` as they refuse `--allow-tcp`.
- **Not with** `--no-proxy`, the Bubblewrap backend (it has no proxy) or Tor (Tor carries no UDP): the start says so.
  `--pentest-all` does not widen the targets. The DNS stub is unchanged.
- **`--allow-net` ranges**: UDP to an allowed network still goes directly, not through the relay, and is not recorded
  (the relay must know its target in advance: the proxy has no rights to read where else a datagram was going). For
  recorded UDP to such a host, name its ports with `--allow-udp` as well: the pair is then relayed.
- No broadcast or multicast, no loopback; a reply from another port or address than the pair's does not reach the
  agent (a TFTP data transfer from a new port of the server: allow that port too).
- **A pair on port 443** is relayed as raw datagrams and recorded like any other pair; the rest of UDP/443 is HTTP/3's
  (HTTP/3 under [Connection proxy](#connection-proxy): the gateway, or *port unreachable*).

### Git logins in the proxy (sandbox-ai git-logins)

Your Git servers' logins can live outside every sandbox. List each server once; every sandbox's connection proxy adds its token on the wire to Git's smart HTTP requests to that server (clone, fetch, push) and nowhere else.

- The agent's Git needs no credentials; no token enters the sandbox; the privacy check of pushes knows the tokens.
- Git's requests are told by their whole form: `info/refs?service=...`, or a `POST` to `git-upload-pack` or `git-receive-pack` with Git's own `Content-Type`, never below the server's `/api/` (Gitea's contents API writes a file named `git-upload-pack` at such a URL, and that commit would pass no privacy check).
- Git LFS requests get no login: an LFS upload to a server that wants one fails, so its files never leave unchecked.

```bash
sandbox-ai secrets set GITEA_TOKEN                        # the token, from standard input
sandbox-ai git-logins add http://localhost:3080 --secret GITEA_TOKEN --user you
sandbox-ai secrets set GH_PUSH
sandbox-ai git-logins add https://github.com --secret GH_PUSH
sandbox-ai git-logins list | check | remove URL
sandbox-ai git-logins edit https://github.com --user you --secret GH_NEW   # change one in place
sandbox-ai git-logins edit http://localhost:3080 --url http://localhost:3081
```

- `git-logins edit URL [--url NEW [--replace]] [--user USER] [--secret NAME]` changes the server's address, the user, or which secret holds the token (a new address that has a login already: that one is replaced after a question, or with `--replace`). The token is the secret's: `sandbox-ai secrets set NAME` replaces its value, `sandbox-ai secrets rename OLD NEW` its name, everywhere.
- It applies to later starts. A running sandbox keeps the login its proxy started with; `edit` names those that run, with the command that gives one the current login (`git-logins give`). When the address changes it says what else names the old one (an identity, a project file's or a kept start's `--git-token-*`).
- `publish-logins edit KIND [--secret NAME] [--url URL|default]` and `vpn set NAME ...` (below) do the same for their kinds.
- **The list** (`~/.config/sandbox-ai/git-logins.json`, mode `0600`) holds servers, users and secret names, never a token.
- **Plain http** is for this host's loopback only (a local Gitea). The proxy adds that token only to the loopback port, reached as the host's (`--allow-host-port 3080`, or during the run `sandbox-ai net allow --allow-host-port 3080`). An HTTPS login goes only to the server whose certificate the proxy checked.
- The logins do not open the servers: they must be reachable as usual (`--allow-github`, `--allow-host`).
- A `--git-token-*` option for the same server wins for its start. `--git-logins off` starts without them. Runs without the connection proxy and MCP servers' sandboxes never get them. With `--token-proxy` the `--git-token-*` tokens join them in the proxy, the local Gitea's included.

### Publishing to registries and forges (sandbox-ai publish-logins, --publish)

npm, PyPI, TestPyPI, crates.io, GitLab and GitHub work the same way: the token stays with you, the proxy adds it on the wire. Unlike Git logins, a start uses them only when it says so, because a published package cannot be taken back:

```bash
sandbox-ai secrets set PYPI_TOKEN
sandbox-ai publish-logins add pypi --secret PYPI_TOKEN
sandbox-ai publish-logins add gitlab --secret GL_TOKEN --url https://git.example.org   # your own server
sandbox-ai publish-logins kinds                       # what each kind opens, sets and asks about
sandbox-ai claude --publish pypi,npm                  # this start may publish there
```

- `--publish KIND[,KIND]` opens that kind's upload and API hosts. The agent's tools get their usual variables holding only a placeholder: `TWINE_USERNAME`/`TWINE_PASSWORD`, `UV_PUBLISH_TOKEN`, `POETRY_PYPI_TOKEN_PYPI`, `HATCH_INDEX_AUTH`, `FLIT_PASSWORD` (PyPI), `NPM_TOKEN` with an npm configuration that uses it, `CARGO_REGISTRY_TOKEN`, `GITLAB_TOKEN`, `GH_TOKEN`.
- The proxy swaps in the token only in a credential header of HTTPS requests to that kind's hosts (PyPI's Basic login included).
- The ruleset `publish` asks before every request that publishes or takes something back:
  - an upload, an npm publish, dist-tag or unpublish, a crate publish, yank or owner change, a GitHub or GitLab release or package;
  - a file or commit written through the API, which a push's privacy check would not see (the REST API, a GraphQL mutation such as `createCommitOnBranch` or `commitCreate`, a GitLab project named by its path `group%2Fproject`, a GitHub Enterprise server's `/api/v3`);
  - a repository or project made public.
- With `--ask off` these requests are refused.
- `--publish github` together with a `--git-token-*` option for github.com needs `--token-proxy` (that option would give the agent `GH_TOKEN` itself).
- The list (`~/.config/sandbox-ai/publish-logins.json`, mode `0600`) holds kinds, hosts and secret names, never a token.
- `publish-logins edit KIND [--secret NAME] [--url URL|default]` changes a login (`default`: the service's public server).
- **Not to a running sandbox:** its tools' variables are set at start, and the questions before every upload are rules of that start. `publish-logins give RUN KIND` says so, with the restart that brings the login (`sandbox-ai resume NAME --restart --publish KIND`) and how to give the token alone as an API key of the running sandbox (`secrets give`), without those questions.

### Identities (sandbox-ai identities, --identity)

An identity is who a sandbox works as: a commit name and address, Git logins and publish logins under one name. Choose it per start, in a preset or in the project's `.sandbox-ai.json` (`"options": ["--identity", "c0decave"]`):

```bash
sandbox-ai identities add c0decave --name dash --email c0decave@users.noreply.github.com
sandbox-ai identities login c0decave https://github.com --secret GH_C0DECAVE --user c0decave
sandbox-ai identities publish c0decave pypi --secret PYPI_C0DECAVE
sandbox-ai identities add investigation --description "OSINT, no accounts"
sandbox-ai identities list | show NAME | check | logout NAME URL | unpublish NAME KIND | remove NAME
sandbox-ai claude --identity c0decave --publish pypi
```

| Start | Works as |
|---|---|
| Without `--identity` | `default`: the logins of `sandbox-ai git-logins` and `publish-logins`; with `--git-identity` your host's `user.name` and `user.email`. |
| `--identity NAME` | NAME only: its commit name and address (as `GIT_CONFIG_*`, so `--git-identity` is refused alongside), its Git logins instead of default's, and with `--publish` its publish logins. |

- An identity without logins has none at all: an investigation sandbox carries none of your accounts. Two accounts on one server are two identities.
- Tokens stay in `sandbox-ai secrets` and reach only the connection proxy. The list (`~/.config/sandbox-ai/identities.json`, mode `0600`) holds names, addresses, servers and secret names.
- A URL with a password in it is refused wherever a Git server is named.

**Answers.** When the proxy has added a credential (a Git login, an `--llm` or `--api-key` key, a publish token), it asks for an uncompressed answer and masks the credential in it (headers and body, chunked too) with stars of the same length. A server that compresses anyway gets its answer passed on as it came; the log notes it as `unscrubbed`.

### Changing the network of a running sandbox

Network options are read at the start, but a running sandbox can be given more (or less) without a restart:

```bash
sandbox-ai net list                                    # running sandboxes: what each may reach, in short
sandbox-ai net allow --allow-host pypi.org --allow-github
sandbox-ai net allow --allow-domain example.com          # example.com and every name below it
sandbox-ai net allow --allow-shared-wildcard '*.blob.core.windows.net'   # below a shared service: your confirmation
sandbox-ai net allow claude-1a2b3c4d --allow-tcp 192.0.2.10:5432
sandbox-ai net show                                    # what it may reach and why: its start, then the run
sandbox-ai net revoke --allow-host pypi.org
sandbox-ai net allow --dns                             # real DNS lookups (or --nameserver IP)
sandbox-ai git-logins give claude-1a2b3c4d http://localhost:3080 --secret GITEA_TOKEN   # a Git login
sandbox-ai secrets give claude-1a2b3c4d DEVTO_API_KEY --api-key dev.to   # an API key the proxy puts in (see Secrets)
sandbox-ai net allow --allow-host-port 3080                               # the host's 127.0.0.1:3080
sandbox-ai stop claude-1a2b3c4d                        # end it; its launcher cleans up
sandbox-ai net untaint claude-1a2b3c4d                 # take back the run's taint (see Rulesets)
sandbox-ai net allow --allow-host api.osv.dev --keep   # and for the next starts too (.sandbox-ai.json)
sandbox-ai net allow --allow-host files.example.org --public-only   # only the name's public addresses
```

- **RUN:** the run id or the start's name (`$SANDBOX_AI_RUN` in the sandbox, `list` shows it). It may be left out when only one sandbox runs (or one for the current directory); with several, a terminal asks which one (`mode`, `secrets give`, `git-logins give`, `approvals blocked` ... alike).
- Only you can do this: the control socket lies in `$XDG_RUNTIME_DIR/sandbox-ai/runs/RUN` (mode `0700`), hidden from the agent.
- `--allow-host` names are resolved on the host and added to `/etc/hosts`; the supervisor adds the addresses to the firewall and the proxy.
- Changes last until the sandbox ends; the options that keep them are printed with `--debug`. What needs a restart (a wildcard in a run without questions or with real DNS) is offered on a terminal, as a button in the app and the web, and as JSON with `--json` (`net allow|revoke`). Connections already open to what a `revoke` takes back end too (the proxy's, within a second). A name its start opened stays until the run ends: `revoke` says what opened it (its options, its project file, an approval "always", its resume) and, for its own options, offers the restart without it (`resume NAME --restart --drop-option --allow-host=NAME`).
- `--public-only` (with `--allow-host NAME` alone: no wildcard, no other option) opens just the name's public addresses, as an answered lookup does: a name the agent chose may point at this host, your network or a VPN, and those stay closed; none is refused. With `--keep` it is remembered as an approval (`approved.json`: the name's public addresses at every start), not in the project file.

**`net show RUN`** answers what the sandbox may reach, and why.

- First what its start opened, each with source and duration: the agent's provider, a network profile, a host set like `--allow-github`, the start's own options, the project file, approvals kept always, or what another option needs (a toolchain's registries, a Git login's server, an API key's host, `--llm`, an agent feature). Then what was allowed during the run.
- `--json` adds `started`. A run started by an older sandbox-ai did not record its start's allowances (said so).
- The app (Approvals › Inspection › Allowed now, opened by Sessions › What it may reach…, with Untaint…, Keep for later starts… and Copy as text) and the web Network card show the same list.
- The administrator's policy, the security mode, the kill switch and the taint only narrow it. Analysis and model: [docs/design/network-allowances.md](../../docs/design/network-allowances.md).

**`net list`** is one line per running sandbox, newest first: security mode, network profiles, VPN, approvals (with questions waiting), hosts given since its start and, while a kill switch holds somewhere, the cut. `--wide` adds run id and workspace; `net show RUN` has the details; `--json` is unchanged.

```
NAME          AGENT   MODE    PROFILE      VPN             APPROVALS      ADDED    CUT  STARTED
review-otter  codex   high    development  home-tor (tor)  on, 1 waiting  3 hosts  api  5 minutes ago
web           claude  medium  provider     -               on             -        -    2 hours ago
```

**Logins and keys for a running sandbox** have their own commands:

- `sandbox-ai git-logins give RUN URL --secret NAME|--env VAR|--file PATH [--user USER] [--keep] [--in-sandbox]`, `git-logins revoke RUN URL`, `git-logins list --run RUN`;
- `sandbox-ai secrets give RUN NAME --api-key HOST [--as VARIABLE] [--keep]`, `secrets revoke RUN NAME`, `secrets list --run RUN`.
- They are the same step as the older `sandbox-ai net allow RUN --git-token-env|--git-token-secret|--git-token-file URL=REF` and `--api-key HOST=NAME=SECRET`, which keep working. `net show` lists what a run was given; every message names the run id and start name.
- The login or key is written before the network is changed and taken back when that fails: never half of it.

Every kind of credential, for a sandbox that runs:

| Kind | Given with | Where it is then |
|---|---|---|
| Git login | `git-logins give RUN URL --secret NAME` | with the run's connection proxy, which logs in on the wire; no token in the sandbox |
| API key | `secrets give RUN NAME --api-key HOST` | with the run's connection proxy; the agent sends a placeholder |
| A secret as a variable (`--secret-env`) | `secrets give RUN NAME --env [--as VARIABLE]` | its real value, for the sandbox's new shells (the running agent's environment cannot change); the logs redact it |
| Agent login (Claude, Codex, OpenCode, Hermes, Qwen Code, Pi) | `login give RUN [AGENT] [--from-session NAME]` | in the sandbox's HOME, as a start puts it there ([logins of sessions](workspace.md#logins-of-sessions-from-a-session-into-the-login-store-or-a-new-start)) |
| A secret of this machine, for a sandbox on another host | `secrets send NAME HOST`, then `hosts run HOST -- secrets give ...` (or `git-logins give ...`) | in that host's secret store (asked first), then as above there ([secrets](security.md#secrets)) |
| Publish login | not while it runs: `publish-logins give RUN KIND` says why and what to do | restart with `--publish KIND`; its token alone as an API key (`secrets give`), without the questions before an upload |
| Identity | not while it runs | restart with `--identity NAME`; one of its Git logins: `git-logins give` |
| VPN profile | not while it runs | restart with `--vpn PROFILE` (the tunnel and its kill switch are set up before the agent starts) |

**In the app** the Credentials page is the one place for Git logins and API keys while a sandbox runs (the Sessions page's Allow… dialog has no fields for them; its *Git login or API key…* leads here):

- *Give to a running sandbox…* on every tab (greyed out, with the reason, where the kind cannot be given while it runs). With no Git login chosen it gives one whose token is in a variable, a secret or a file (`--env`, `--secret`, `--file`).
- *Give to a sandbox on another host…* for the secrets and Git logins of this machine or of the host chosen - a host's secret is sent from that host (right click, and in the Give dialog).
- The tab *Given to sandboxes*: what each running sandbox was given, each taken back with Revoke… (Sessions › Secrets and logins… opens it for the selected start).
- Nothing runs on that host: the Board's start is offered right there - a VPN, an identity or a publish login put onto its start line - and a Git login or API key is given once a session runs; the web offers *Start one with it…* (the new start's form with the option).
- The web interface has the same on its page Logins (*Give to a running sandbox*; a start's Network card leads there) and Secrets.

**`--keep`** also writes the options into the project's `.sandbox-ai.json` (in the run's main workspace) and trusts the new file at once, so the next start has them.

- Only while that file is exactly the one you trusted (the agent can write the workspace; its change is never trusted along), or it creates one for the run's agent. When it cannot, nothing changes, not even the run.
- A Git login is kept as its reference (`--git-token-env URL=VAR`), never as a token.
- A token file (`--file PATH`, `--git-token-file URL=FILE`) is held as a start holds it: one reached through a link in a folder a sandbox could write is refused, one inside a workspace is given with a warning, a relative path is kept (and named in the hint) as the file it named.
- `sandbox-ai net show [RUN] --keep` keeps what the run was given so far: what you gave with `net allow`, wildcards, networks, DNS, host ports, devices, added workspaces, and what was approved "always". What a question opened only once or for the run is left out (and named); `--keep-all` keeps it too. Both print every option before writing, and both are refused while the administrator's policy caps answers below "always".
- Git logins and API keys given during the run are not kept this way (a note names each key with the option that brings it back): give them with their own `--keep`.
- A stop asks about the same and more ([saving what a run got](#saving-what-a-run-got-when-it-ends)).

**Real DNS during the run:** `--dns` (or `--nameserver IP`, repeatable) makes the sandbox's DNS stub forward every name that is not pinned to those nameservers and log each lookup (`dns.jsonl` in the log directory).

- Only the stub's own questions reach them (UDP 53); the addresses the names resolve to stay closed unless you allow them too.
- A name that carries a canary token is never forwarded - unless the run's `canaries=report` lets it pass (the pentest presets): reported, it then goes on as any name. The stub forwards only queries that carry the one name it looked at: several questions, a compressed or over-long name, or records beside the question are refused (`FORMERR`, logged in `egress-denied.jsonl`, every name searched for canary tokens).
- A program that asks those nameservers itself (`dig @SERVER`, UDP or TCP) is refused. The agent runs as the supervisor's user, so the firewall knows the stub's questions by a mark on its sockets (only a process with `CAP_NET_ADMIN` sets one; the agent has none), and the connection proxy does not list them.
- Names can still leave through the stub, logged. It needs the stub, which every run with the connection proxy or `--log-dir` has.
- `--dns` at the start is another thing: `resolv.conf` names the nameservers themselves, and they are open to it.

**Host ports during the run:** `--allow-host-port PORT` (repeatable) lets the running sandbox reach the host's `127.0.0.1:PORT` through a relay (pasta cannot add a forward to a running sandbox).

- A small process on the host listens on a Unix socket in the run's directory (mode `0700`, hidden from the agent) and connects each connection to `127.0.0.1:PORT` of the host, never elsewhere. In the sandbox the supervisor listens on `127.0.0.1:PORT` and `[::1]:PORT`.
- Connections pass the connection proxy first, as at the start (a push to a local Git server meets the privacy check).
- Only you can start a relay. At most 16 ports and 64 connections per port at a time. `revoke --allow-host-port PORT` ends it; it ends with the run.
- Refused: a port forwarded since the start, or one something in the sandbox listens on already. For runs started with sandbox-ai 0.1.37 or newer. The administrator's policy and the modes `high` and `paranoid` refuse it as they refuse the start option.

**A Git login during the run:** `--git-token-env URL=NAME`, `--git-token-file URL=FILE` and `--git-token-secret URL=SECRET` read the token on the host (your variable, a file of yours with mode `0600`, or `sandbox-ai secrets`) and hand it through the supervisor to the run's connection proxy, as a `git-logins` entry is at a start.

- The proxy adds it on the wire to Git's smart HTTP requests to that server until the run ends. No token enters the sandbox; the agent's Git needs none.
- For a server the run already has a login for (the list's, an identity's, `--token-proxy`'s) the one given is used, as a start's `--git-token-*` wins over the list.
- The run's own list is a private file in its run directory (mode `0600`, hidden from the agent, gone with the run). `show` lists servers and users, never the token; `revoke --git-token-env URL=ANY` takes a login back.
- A run started with `--token-proxy` takes a login for its proxy too (refused before 0.1.99).
- `gh` does not see a login added this way (`GH_TOKEN` is set at the start only). The privacy check of pushes knows its token only by its shape.
- The server opens as at the start: `https://github.com` the GitHub host set, another HTTPS server its name. A loopback server (`http://localhost:3080`) is reached if the run forwards its port (`--allow-host-port`, or a login for it at the start) or relays it (`net allow --allow-host-port PORT`).
- A run in the mode `high` or `paranoid` is given nothing its mode refuses ([security modes](security.md#security-modes)).

**Where the proxy cannot log in** (a run without the connection proxy `--no-proxy`, a server the run does not inspect `--no-inspect HOST`, a run started by an older sandbox-ai): a login can be written into the run's session directory instead (read-only for the sandbox, removed when the run ends); a Git helper that every start configures answers Git with it.

- **The agent can read the token there.** It is refused unless you say so: `git-logins give ... --in-sandbox` (`net allow ... --git-token-in-sandbox`); the app and the web interface ask a second question that says it.
- `net show` and `git-logins list --run` mark such a login ("in the sandbox").

**Stopping:** `sandbox-ai stop NAME` ends a sandbox from another terminal, whatever kind of start (run, session, MCP server).

- For a run it sends SIGTERM to the launcher, which cleans up as after a normal exit, once it has checked that the PID still is that launcher (yours, with the recorded start time, running `agent_sandbox.py`), and waits up to `--wait SECONDS` (default 30).
- `sandbox-ai stop --all` stops every start of yours on this host that runs, is paused or runs on without its launcher (sessions, runs, tasks; not MCP servers), one after another with the same cleanup, after asking with the list (`--yes`: without asking; refused inside a sandbox). It ends with how many stopped and exits non-zero when one did not.
- `sandbox-ai net stop RUN` is the older form for runs; for a session or an MCP server it runs `sandbox-ai stop NAME` or `mcp stop NAME`.
- `list` also finds sandboxes started with another `XDG_RUNTIME_DIR` (or none, e.g. from cron or `su`): it reads `/run/user/UID/sandbox-ai/runs` and `~/.local/state/sandbox-ai/runs` too.

### Saving what a run got when it ends

What you give a sandbox while it runs lasts until it ends. When you stop it, sandbox-ai lists what it got that its project file (`.sandbox-ai.json` of its first workspace) lacks, and asks whether to save it there:

```text
$ sandbox-ai stop web
web: what it got during its run that /home/me/app/.sandbox-ai.json lacks
  [x] host pypi.org (net allow)  id host:pypi.org
  [ ] host cdn.example (approved once)  id host:cdn.example
  [x] MCP server fetch (mcp attach; also kept in the session)  id mcp:fetch
  never saved: security mode low (mode): laxer than at its start (medium): ...
Save the ticked ones into /home/me/app/.sandbox-ai.json? [Y/n/choose]
```

| Group | Items |
|---|---|
| **Ticked** (given on purpose for the run or longer) | `net allow`, approvals answered "for the run" or "always", devices, workspaces, MCP servers and helpers, companions (`agents add`), kits, toolchains, limits (`sandbox-ai limits`), a stricter security mode |
| **Listed, not ticked** | what an approval allowed "once", what `--ask allow` allowed by itself, what has no record of who opened it (`choose` asks about each) |
| **Never saved** (listed with why) | Git logins, API keys and other secrets; a laxer security mode; a wildcard below a shared service you did not confirm; a file or read-only folder added as a workspace; a folder or plugin that is no kit; options the administrator's policy forbids |

- A policy that approves at most "for the run" saves nothing. In the modes `high` and `paranoid` anything the mode refuses at a start is not offered (it would stop the next start). With nothing to save, nothing is asked.
- The file is written as `sandbox-ai net show --keep` writes it: only while it is exactly what you trusted (or as a new file for the run's agent), and trusted again after. The line after the write says how to take it back.
- **Default `keep_at_stop`:** `ask` (default), `save` (the ticked items, unasked, said in one line) or `off` (nothing). Set it with `sandbox-ai defaults set keep_at_stop save` or in the app's Settings. Without a terminal `ask` saves nothing and says how.
- `sandbox-ai stop NAME --keep` saves the ticked items; `--no-keep` saves nothing, whatever the setting.
- The same question comes at the end of a terminal start whose agent ended by itself, and with `net stop` and `session stop`. The app's and web interface's Stop show the list with a tick box per item (for a start on another host, its file there). The emergency stop asks nothing.
- **`sandbox-ai keep NAME`** shows the list of a running start at any time (`--json` for programs). `--yes` saves the ticked items, `--only ID` exactly the items named (also unticked), `--all` every item offered.
- **Teams:** `sandbox-ai keep TEAM --team` lists every member of a running team (lead first, an item two members got listed once). `sandbox-ai team stop TEAM` asks once for all members (the file named once, the items per member); `team remove-member` asks for the member it stops; both take `--keep` and `--no-keep`.

**What a run released "for the run"** (an answer *Allow for this run*, `net allow` without `--keep`: hosts, names, addresses, networks, DNS (`--dns`, `--nameserver IP`), host ports) and the stop did not save is kept with the session (its own directory, never the project file). Its next resume or restart asks once:

```text
web: its last run released these for the run (not saved):
  host cdn.example.net (approved for the run)  id host:cdn.example.net
  address 93.184.216.34:8443 (approved for the run)  id address:93.184.216.34:8443
Release these again for this run? [Y/n/choose]
```

- Yes releases them for this run alone, as start options of that run (never saved into the session's options; asked again at the resume after it). *choose* asks item by item; no forgets them.
- Without a terminal nothing is released again and a line names `sandbox-ai resume NAME --again` (`--again-only ID` for some, `--no-again` forgets them). `mcp attach --restart`, `mode --restart`, `agents add --restart` and `agents swap` take the same three words. The app's and web interface's Resume and Restart ask the same; a restart in a terminal tab asks on that terminal.
- **Never offered:** what was allowed once, by `--ask allow` or without a record; a login, key or other secret; a device, workspace or MCP server; what the administrator's policy forbids; what the security mode refuses at a start (`high` and `paranoid` refuse `--allow-host` and `--allow-tcp`: each is listed with why).
- `sandbox-ai keep NAME --last-run [--json]` lists it for a stopped session (for a running or paused one: what its restart would offer, read from its run folder).
- Your default `again_at_resume` decides when no option does: `ask` (default), `yes` (released again unasked, said) or `off` (nothing).
- What was released again: the session's history (`sandbox-ai list --history NAME`) and the launcher's log.

### What you kept "always" that a start does not read

- Two places keep an "always": the project file (`net allow --keep`, Allow always: `--allow-host`, `--allow-tcp`, a decision kind, a TLS exception ...) and `approved.json` (Allow always of a question). `approved.json` applies to every start of the project; the project file only to a start that **reads** it.
- A start that does not read it - `--no-config`, another `--config`, `resume NAME --last-config` (the file as its last start read it) - lacks what the file kept. It **says so**: "N allowances you kept 'always' for this project are not part of this start (why): ...", with the exact options that add them. `--take-kept` takes them in for this start (never saved, the file is not changed), `--no-take-kept` starts without them and without the note.
- `sandbox-ai resume NAME [--restart]` on a terminal asks once (Y takes them in); without a terminal the supervisor says it. Every restart takes `--take-kept` / `--no-take-kept` too: `mode --restart`, `mcp attach|start --restart`, `agents add --restart`, `agents swap`. The app (Restart, Resume, Resume with..., Resume of several, a mode change or an MCP server with a restart, an agent added with a restart or swapped) and the web interface ask the same, once: Take them in, Start without, Cancel. A host whose sandbox-ai is older than these answers gets the restart without them (in a terminal tab its own questions), and the app and web interface say it is older.
- `sandbox-ai keep NAME --kept-always [--json]` lists what was kept for a session's project and whether its next start has it; `sandbox-ai net show RUN` (and the app's network allowances window) list it for a run, with why a run lacks one.
- A project file changed since you trusted it refuses the start; the refusal names what you kept in it (from the copy its last start made) and the ways out. A mode or policy that approves less than always holds back what was approved always (said at the start); a strict mode refuses the file's `--allow-host` naming the option. A keep whose project file cannot be written says "not kept: it holds for this run only".

### The kill switch: cutting a running sandbox's network

`sandbox-ai net cut` cuts the network of a running sandbox at once, for every preset and agent, without a restart:

```bash
sandbox-ai net cut claude-1a2b3c4d remote   # cut the internet: only the local network and the host's ports stay
sandbox-ai net cut claude-1a2b3c4d local    # cut the local network and the host's ports: only the internet stays
sandbox-ai net cut claude-1a2b3c4d api      # only the model API stays (its provider, or its --llm server)
sandbox-ai net cut claude-1a2b3c4d all      # everything, the model API too
sandbox-ai net cut claude-1a2b3c4d off      # lifted: it reaches again what it may reach
sandbox-ai net cut --all-runs all           # the emergency stop: every running sandbox of yours at once
sandbox-ai net cut --all-runs off
```

**What a cut does**

- It only takes away: each mode keeps a part of what the run may reach (start options, what was allowed during the run, what approvals opened), never more. `off` gives back exactly that.
- `api` keeps the provider's hosts with the addresses the start pinned (a TLS connection to such an address must name one of those hosts: another name behind the same CDN is refused), or the `--llm` server by its address and port, or on the host's port it listens on.
- Lookups count as the internet: `remote`, `api` and `all` stop them, except for names the start pinned.
- Behind Tor only the `--vpn-bypass-tcp` target is the local network; everything else lies past Tor, and `api` is the provider through Tor. Nothing is ever opened past Tor or a VPN.

**Where it holds (outside the agent's reach, three times)**

- The supervisor's firewall: a chain of its own, checked before every other rule, judging each packet by the destination its connection was opened to, so open connections stop too, UDP included.
- The connection proxy: refuses new connections and closes the open ones the cut forbids.
- Its own relays of host ports and its DNS stub. Questions about what the cut forbids are refused without asking.
- Only you reach the control socket; changing the firewall needs a capability the agent lacks; the proxy's files are hidden from it.

**Whom it covers**

- The run's MCP servers, helpers and team members (each has its own sandbox and supervisor; `--only` leaves them out), also those that join later (`mcp attach --live`): cut before their agent runs.
- A lent WireGuard, Mullvad or Tailscale tunnel ([one key, one tunnel](#mcp-lent-tunnel)): the VPN container's connections for the MCP servers meet the cut like the agent's own to the same place; open ones end at once.
- A catalog MCP server (an image with network, a container per connection, behind a VPN or not) has no supervisor a cut reaches: while the run is cut (any mode) the run's relay refuses its requests (tool calls, resources; handshake and lists pass). Servers without network go on.
- A server two runs share stays cut as long as one of them is (only what every cut keeps stays reachable, e.g. `remote+api`); lifting one cut says which other still holds there, and on a terminal asks once whether to lift that one too. `net cut --all-runs off` lifts every one.
- A paused sandbox keeps the cut for its resume, which sets it before it returns.

**Duration and visibility**

- It lasts until lifted or the run ends. `net list` and `sandbox-ai list --json` show it (`cut`); `net show` names it.
- Runs started by a sandbox-ai older than 0.1.94, or with more than 64 host ports or 512 model API addresses, have no kill switch (the start says so): stop them or start them again.
- **App:** Sessions › Kill switch (also for several selected). File › Emergency stop (`Ctrl+Shift+X` from every window, the button in the header) cuts every sandbox here and on every host of `sandbox-ai hosts` at once, without a question, and names every host or sandbox it did not reach. File › Lift every cut… asks first.
- **Web interface:** a start's Network… card has the kill switch (a mode and Cut, or Lift the cut while one holds); its Refused during this run list lifts a cut, a taint or an answer of yours (Lift the cut, Untaint…, Ask again) and opens the security mode (Security mode…) from the row.

## VPN

A VPN can sit in front of a sandbox (Podman backend):

- The tunnel runs in a container of its own in the pod's network namespace.
- A **kill switch** lets nothing else out (IPv4 and IPv6).
- Before the agent starts, the addresses and DNS seen from outside are **checked**.
- sandbox-ai's own firewall, connection proxy and approvals work as always; their connections leave through the tunnel.

```bash
sandbox-ai build vpn                                        # once: localhost/sandbox-ai-vpn (WireGuard, OpenVPN, Tailscale)
sandbox-ai build tor                                        # once, for Tor profiles: localhost/sandbox-ai-tor
sandbox-ai vpn add home --wireguard ~/Downloads/wg-home.conf  # any wg-quick file: your own server, Proton, IVPN, AirVPN ...
sandbox-ai vpn add mv --mullvad --location se-sto           # asks for the account number (not shown, not kept)
sandbox-ai vpn add office --openvpn office.ovpn --auth-secret OFFICE_LOGIN
sandbox-ai vpn add ts --tailscale --auth-key-secret TS_KEY --exit-node exit-1
sandbox-ai vpn add anon --tor --socks --exit-country de     # Tor; --bridges FILE for obfs4 bridges
sandbox-ai vpn list                                         # also: show NAME, remove NAME, --json
sandbox-ai vpn set ts --exit-node exit-2 --auth-key-secret TS_NEW   # change a profile in place (its keys stay)
sandbox-ai vpn check mv                                     # bring it up alone, check it, take it down
sandbox-ai claude --vpn mv                                  # or "options": ["--vpn", "mv"] in .sandbox-ai.json
```

**`sandbox-ai vpn set NAME`** changes a profile in place (keys stay, never shown):

| Profile | Options |
|---|---|
| any | `--provider NAME` |
| OpenVPN | `--auth-secret SECRET` |
| Mullvad | `--account-secret SECRET` |
| Tailscale | `--auth-key-secret SECRET`, `--exit-node HOST`, `--login-server URL`, `--hostname NAME` |
| Tor | `--exit-country CC` and bootstrap settings |

- `none` clears a value that may be missing; what does not fit the profile's type is refused.
- For later starts: a VPN is set up before the agent starts, so a running sandbox keeps its VPN (restart it with `--vpn PROFILE`).
- A new key or configuration file: `vpn add NAME ... --force`.
- `vpn show NAME --json` names what `set` changes under `"settings"` (the app's and web interface's Edit… fill their fields from it).

| Type | Profile from | Tunnel |
|---|---|---|
| WireGuard | `--wireguard FILE`: any wg-quick configuration: several peers, endpoints as names or IPv4/IPv6 addresses, `AllowedIPs` subsets (a split tunnel), `PresharedKey`, `PersistentKeepalive`, `MTU`, `DNS`. Refused: `PreUp`/`PostUp`/`PreDown`/`PostDown` (wg-quick runs them as root), `Table`, `SaveConfig = true` | `wg0`: the kernel's WireGuard when the host has its module loaded, else wireguard-go through `/dev/net/tun` (an image built without wireguard-go says so: load the module with `sudo modprobe wireguard`) |
| Mullvad | `--mullvad [--account-secret SECRET] [--location se\|se-sto\|RELAY] [--no-ipv6] [--endpoint-ipv6]`: a new WireGuard key is registered with Mullvad's API (a device of your account), a relay chosen from its list. The account number comes from `sandbox-ai secrets` or is typed in, is used for that one request and is never written or printed; `sandbox-ai vpn rotate NAME` gives the device a new key | as WireGuard, DNS `10.64.0.1`; the check asks `am.i.mullvad.net`, which confirms a Mullvad exit |
| Proton VPN | Proton has no simple key API (its login is SRP): download a WireGuard configuration in your Proton account and add it with `--wireguard` | as WireGuard |
| OpenVPN | `--openvpn FILE [--auth-secret SECRET] [--split]`: a client `.ovpn`. Files it names beside it (`ca`, `cert`, `key`, `tls-auth`, `tls-crypt` ...) are taken in; a user name and password (`auth-user-pass FILE` beside it, or inline) move to `sandbox-ai secrets` as `USER:PASSWORD`. Refused: whatever runs programs (`up`, `down`, `script-security`, `plugin` ...), reads or writes other files (`config`, `log`, `management`, `askpass` ...), proxies, tap devices, `<connection>` blocks and unknown directives | `tun0`, a full tunnel unless `--split` (then the server's routes; the rest stays blocked) |
| Tailscale, Headscale | `--tailscale [--auth-key-secret SECRET] [--exit-node HOST] [--login-server URL] [--ephemeral] [--tailnet-allow CIDR]` | `tailscale0`: tailscaled in tun mode |
| Tor | `--tor [--bridges FILE \| --bridge-secret SECRET] [--exit-country CC[,CC]] [--socks] [--bootstrap-timeout SECONDS] [--bootstrap-attempts N] [--bootstrap-stall SECONDS]`: bridges are obfs4 or plain lines as bridges.torproject.org gives them, from a `0600` file (kept in `sandbox-ai secrets`) or a secret of yours | no interface: tor's TransPort takes every TCP connection, its DNSPort every lookup ([Tor](#tor)) |

**How it runs.** The launcher creates the pod; the VPN container joins it: `localhost/sandbox-ai-vpn` (WireGuard tools, wireguard-go, OpenVPN, Tailscale, nftables), or for Tor `localhost/sandbox-ai-tor` (tor, obfs4proxy, nftables).

- Read-only; no capability but `NET_ADMIN` (plus `NET_RAW` for tailscaled; for Tor `SETUID`, `SETGID` and `NET_BIND_SERVICE` instead of `/dev/net/tun`: tor binds port 53, then becomes `debian-tor`), `/dev/net/tun`, and nothing of the host but its runtime script (and Tailscale's node state). Profile and keys arrive on its standard input.
- Order: resolve the endpoints once, load the kill switch, bring the tunnel up, run the checks, resolve the agent's allowed host names through the VPN's resolver; then the agent's container starts in the same pod. The tunnel lasts until the agent ends.

**Kill switch** (nftables table `sandbox_ai_vpn`, IPv4 and IPv6 alike):

- Packets leave only over `lo`, the tunnel's interface, and as the tunnel's own packets (marked: WireGuard's fwmark and OpenVPN's `--mark` `0xca6c`; tailscaled's `0x80000`) to the endpoint addresses, ports and protocols resolved at the start. Setting a mark needs `CAP_NET_ADMIN`, which neither the agent nor the proxy has. The endpoint's name is not looked up again.
- A connection is not let through by its state: nothing that went through the tunnel continues over the uplink when the tunnel goes away.
- A family the tunnel has no address of (an IPv4-only VPN) is blocked, not leaked. A split tunnel routes only its networks; the rest is refused.
- A tunnel that dies leaves the kill switch behind (the run says so); nothing gets out until the sandbox ends.
- Tailscale with an exit node lets tailscaled's marked traffic (coordination server, DERP relays, peers) go anywhere; everything else only through `tailscale0`.

**Checks** before the agent starts (and with `sandbox-ai vpn check NAME`), for IPv4 and IPv6 separately, from inside the namespace:

- **Address:** what the echo services see (default `api64.ipify.org` and `ifconfig.co`; for Mullvad `am.i.mullvad.net` first) must differ from this host's own public address, asked from the host at the same time (with `--podman-url`: the engine machine's, asked there from a plain container of the VPN image). Mullvad must confirm its exit. A family the tunnel does not carry must stay unreachable.
- **DNS:** every VPN resolver must be reached through the tunnel's interface and answer; `whoami.akamai.net` (answers with the address of the resolver that asked) must not show this host's own address (a DNS leak).

How a failed check behaves:

- It stops the start with the reasons; `--vpn-check warn` only warns. A VPN that ends where this host is (your own server at home, used from home) fails the address check by design: use `--vpn-check warn`.
- Results go to the terminal and to `vpn.jsonl` in the run's log directory (no keys).
- Echo services per profile: `vpn add ... --check-url URL`, `--no-dns-probe`; `--provider mullvad` adds Mullvad's own check (guessed from a WireGuard file's resolver). For every profile: `~/.config/sandbox-ai/vpn/checks.json` (`{"urls": [...], "dns_probe": "whoami.akamai.net", "timeout": 8, "recheck": 600, "attempts": 2}`).
- A tunnel that just came up may not answer at once: the address check tries again (`attempts`, 1-6; default 2, with Tor 4; 3, 6 and 12 s apart, within the start's wait) after a failed exchange or no answer in time. Never for what the kill switch or a missing route refuses (behind Tor after any error but a missing address), and never past an answer.

**During the run** the address and resolvers are checked again every `recheck` seconds (default 600, `0`: only at the start) against this host's public address as it is then; each check goes to `vpn.jsonl` (`"recheck": true`).

- A leak (this host's address seen outside, an address of a family the tunnel does not carry, a resolver reached past the tunnel) ends the run; `--vpn-check warn` only says so.
- A tunnel that stalls is said, not stopped: the kill switch keeps everything in.
- These checks (and lookups of names allowed during the run) pass the agent's own firewall: their sockets carry the mark `0xca6d` (only a process with `CAP_NET_ADMIN` can set it), so they measure the tunnel, not the proxy or allow-list; the kill switch holds them like everything else.
- With Tor the first check comes a minute after the start, `recheck` `0` counts as the default, an address that is no Tor exit is a leak, and this host asks check.torproject.org nothing during the run.

**DNS.** Without `--dns` the allowed names stay pinned, resolved through the VPN at the start. With `--dns` the sandbox's resolvers are the VPN's, reached through the tunnel: the configuration's `DNS`, Mullvad's `10.64.0.1`, what the OpenVPN server pushes, Tailscale's `100.100.100.100`. `--nameserver` conflicts with `--vpn`; choose others in the profile (`vpn add NAME ... --dns IP --force`).

**Tailscale.**

- With `--exit-node` every connection goes through the exit node. Without one only the tailnet goes through Tailscale: the agent may reach `100.64.0.0/10` and `fd7a:115c:a1e0::/48` (or what `--tailnet-allow` names; the tailnet's ACLs apply too); everything else follows the sandbox's own rules over the normal network, with no address check.
- The node's state is kept per profile in `~/.local/share/sandbox-ai/vpn/NAME` (only the VPN container mounts it), so a profile runs once at a time. `--ephemeral` (with an auth key) gives every start a node of its own.
- Without an auth key the first start prints a login URL. `--login-server` uses a Headscale server.

<a id="tor"></a>**Tor.** Tor is not a VPN: it runs as a client in a container of its own, `localhost/sandbox-ai-tor` (`sandbox-ai build tor`; obfs4proxy and GeoIP files; no VPN software), in place of the VPN container.

*How traffic goes*

- No tunnel interface: every TCP connection of the namespace is redirected to tor's TransPort (`127.0.0.1:9040`). The agent's own reach the connection proxy first, so allow-list, approvals, TLS inspection and the connection log apply.
- Every lookup on port 53 goes to tor's DNSPort (`127.0.53.1`), IPv4 answers only (an AAAA question gets no address: nothing here reaches IPv6).
- Everything leaves through Tor, the agent's own API connections included.
- `.onion` names resolve into `10.192.0.0/10` (AutomapHostsOnResolve), which the sandbox may reach unless the policy's `allow_within` excludes it: with `--dns` every `.onion` the agent looks up, without it the `.onion` names of its allow-list.
- Behind a Tor profile only, the agent's sandbox, a command server's and an MCP server's container get `SANDBOX_AI_TOR=1` and `SANDBOX_AI_TOR_VIRTUAL_NETWORK=10.192.0.0/10`, so a fetcher that refuses private addresses takes exactly that network.

*Kill switch*

- Only tor's own user may leave (`debian-tor`, uid 950, fixed in the image; only a process with `CAP_SETUID` could take it on), over IPv4 TCP, to its bridges alone when it has some. Other UDP and all IPv6 are dropped.
- An MCP server behind a tor profile whose image runs as uid 950, a tor user name, or a name its own `/etc/passwd` maps to uid 950 is refused (it would share that exemption). The file is read from the image without starting it; a name whose uid cannot be found is refused too.

*SocksPort*

- `--socks` adds a SocksPort at `127.0.0.1:9050` in the sandbox (`IsolateDestAddr`) for programs that speak SOCKS: Chromium or Playwright with `--proxy-server=socks5://127.0.0.1:9050`, `curl --socks5-hostname`, torsocks.
- What goes through it passes the connection proxy by (no allow-list, approvals or connection log; Tor alone carries it), so it is off unless asked for.
- Tor Browser needs none of it: `--browser torbrowser` puts it beside the agent on a SocksPort of its own that the agent cannot reach ([Tor Browser](environment.md#tor-browser---browser-torbrowser)).

*Bootstrap and checks*

- The bridges never appear in the profile, the plan, the logs or a message, only their number.
- Tor must bootstrap to 100%. Each attempt has 300 s, up to twice that while its percentage still rises. One that shows no new percentage for 90 s has stalled: tor starts again in its container (a new guard, fresh circuits) behind the same kill switch, which stays loaded between attempts. 3 attempts in all, each said ("Tor bootstrap stalled at 69% (Loading relay descriptors) for 90 s; trying again (2 of 3)"); on a terminal the start's bar shows tor's percentage and the attempt.
- Then the error says what was tried, the last bootstrap line and what helps (bridges, another network, the host's clock).
- Settings are the profile's: `vpn add NAME --tor ... --bootstrap-timeout SECONDS --bootstrap-attempts N --bootstrap-stall SECONDS`, or `sandbox-ai vpn set NAME --bootstrap-timeout 600 --bootstrap-attempts 5` (`default` resets one).
- A session's start waits as long as it says new steps (tor says its percentage, and every 30 s one that stays) and gives up only after 120 s without one or 20 minutes in all (more when the profile allows), saying which. An MCP server behind a Tor of its own is waited for the same way.
- Then: `check.torproject.org/api/ip` must answer `"IsTor": true` for the address seen outside; tor's DNSPort must answer and map an `.onion` name; a lookup sent to `1.1.1.1` must reach it too; a literal IPv6 address must stay unreachable.
- The Tor container's own lookups (these checks, the checks during the run, a name allowed during the run) go to tor's DNSPort directly, not through the resolver in front of it, which takes 256 of the sandbox's lookups at once: an agent that floods DNS (`--dns`) cannot starve them. A check during the run says how many lookups that resolver dropped; a failed check is said and logged; only a leak ends the run.

*Limits*

- Nothing is needed in the agent's image: the Tor container carries everything (for pages: the sandbox's own browser, `--browser`).
- TCP only (no UDP, so no QUIC: browsers fall back to TCP; no ping or NTP), IPv4 only, slower. Many sites, the agent's provider among them, may refuse or challenge Tor exits.
- The exit relay sees what is not encrypted: use HTTPS. The connection proxy still opens TLS for inspection inside the sandbox (a program behind the SocksPort meets the real certificates).
- `--no-proxy` is refused.
- tor's DNSPort is closed to the agent unless the start has `--dns` or `--egress-all-allow`. `sandbox-ai net allow --dns` during a run does not open it; a name allowed during a run is looked up through tor in the run's Tor container. For `.onion` names start with them, or with `--dns`.

<a id="using-tor"></a>**How to use Tor in a Tor run.** Nothing to set up: Tor is transparent, no proxy to configure, no need for `127.0.0.1:9050`.

- Every TCP connection in the sandbox (the agent's, plain `curl`, `git`, `pip` or `npm`, MCP servers, the session browser) goes through tor's TransPort by itself, after the connection proxy (allow-list, approvals and log as always). `https://check.torproject.org/api/ip` answers `"IsTor": true`.
- Lookups go through tor; `.onion` names resolve (every one with `--dns`, else those on the allow-list) and are connected to as usual.
- No UDP but DNS, no IPv6: no ping, traceroute, NTP or QUIC. Tor accepts a connection before its exit reaches the target, so a closed port shows as a reset, not "connection refused".
- The SocksPort `socks5h://127.0.0.1:9050` exists only with a profile's `--socks` (`curl --socks5-hostname`, torsocks) and passes the connection proxy by.
- **Every agent is told this from its start:** a short note with the run's own facts (SocksPort or none, `.onion` lookups, `--vpn-bypass-tcp`, the exit check), also as `/sandbox/session/network.md`; a VPN profile gets a two-line note. The dry run shows it (`network_note`). Where each agent gets it:

| Agent | Carrier |
|---|---|
| Claude Code | managed `/etc/claude-code/CLAUDE.md` |
| Codex | `-c developer_instructions` (joined after yours of `config.toml`) |
| OpenCode, OpenCode 2 | `instructions` |
| Qwen Code | `--append-system-prompt` |
| DSH | system prompt |
| Goose | Top Of Mind file |
| Hermes | a skill loaded in every session |
| OpenHands | system message suffix |
| Pi | a section of its system prompt |
| oh-my-pi | a section of its system prompt |
| Mistral Vibe | a skill `sandbox-ai-run` (its name and description are in Vibe's system prompt) |
| ZCode | a skill `sandbox-ai-run` (its name and description are in ZCode's system prompt) |
| nanobot | an always-loaded skill (in its system prompt every turn) |
| Letta Code | a mod of sandbox-ai's (a system reminder before the first message of each conversation) |

<a id="tor-status"></a>**Is Tor working right now?** `sandbox-ai tor status NAME [--circuits] [--json]` asks the tor of a running Tor start, from tor itself, never from a service on the internet: its bootstrap phase (`Bootstrapped 100%`), whether a circuit is built, its streams, version and the newest warnings of its own log. `--circuits` adds each circuit's purpose and the relay of every hop (nickname, address, country from tor's own GeoIP file).

| `state` | Meaning |
|---|---|
| `ready` | bootstrapped, a circuit built |
| `bootstrapping` | not yet |
| `no-circuits` | bootstrapped, none built: the network went away |
| `down` | tor does not answer (the reason and tor's last warnings come with it) |

- `sandbox-ai tor new-identity NAME` sends tor `SIGNAL NEWNYM`: connections opened from now on use new circuits (an open page keeps its own until reloaded; tor limits it to one signal per 10 s, and says so).
- `sandbox-ai tor log NAME [--lines N] [--since END] [--json]` shows tor's own log lines.
- On another machine: `sandbox-ai hosts run HOST -- tor status NAME` (the app does that for a host's starts).
- Nothing of this reaches the internet: no `check.torproject.org` from the app or sandbox-ai, nothing that would mark a request as sandbox-ai's. (A check of your own from the sandbox's browser, `https://check.torproject.org`, is yours to open; the start's own address check goes through Tor, see above.)
- tor's `ControlPort` stays closed (`ControlPort 0`): the agent shares the pod's loopback, so a TCP control port would be its too. tor's `ControlSocket` is a Unix socket in the Tor container's own tmpfs, which the agent's container cannot reach; `sandbox-ai tor ...` uses `podman exec` into that container as tor's own user.
- A Tor start of an older sandbox-ai has no control socket (tor runs but cannot be asked): the status says so, and `sandbox-ai resume NAME --restart` gives it one.

**In the app:** behind Tor a small round icon sits in the browser view's title strip: green tor works, amber starting or no circuit, red it does not answer, grey not known. Its tooltip says how far tor is bootstrapped and how many circuits it has; the Sessions page's Tor row says it too, and the Board's VPN part on an active board.

- A click opens the Tor window: each circuit with the relay of every hop (entry, middle, exit) and its country, tor's warnings, **New circuits** (`tor new-identity`) and **Tor log** (also Look inside > Logs).
- Tor Browser's own *New identity* (which also restarts the browser and empties its profile) stays the browser view's button.

<a id="nothing-past-tor"></a>**Nothing past Tor.** A Tor start reaches nothing from your own address.

- Its MCP servers that reach the network run behind Tor too (below; also for `mcp start --for` and `mcp attach --live`).
- No URL of the agent opens in your browser: the sandbox's `xdg-open` reaches no relay (open the page in Tor Browser: `--browser torbrowser`).
- Names allowed during the run are looked up through tor. The launcher asks no `--llm` server for its context window from this host.
- **Host loopback ports are refused:** `--allow-host-port`, an `--llm` server on this machine, a Git server on localhost, and `sandbox-ai net allow --allow-host-port` during the run, since whatever listens there (a proxy, your own Tor or VPN client, a URL-fetching server) reaches the internet from your address. `--vpn-bypass-host-ports` lets them in when you mean it.
- **An `--llm` server in your local network** is refused (Tor's exits refuse private addresses, and nothing else leaves) unless `--vpn-bypass-tcp ADDRESS:PORT` names it: exactly that IPv4 address and TCP port (10/8, 172.16/12, 192.168/16, 169.254/16) is then reached past Tor, through the connection proxy as everything else. The rest of your network stays closed; whatever listens there could reach the internet from your address.
- **Still from your own address:** the start's baseline (one request to check.torproject.org, to compare with) and what you run yourself: `sandbox-ai llm status` (the app's status of the start's `--llm` server; add an internet server with `llm add ... --vpn PROFILE` to have it read through that profile), `mcp add` and `build` pulling images.

**Secrets.** Private and preshared keys, OpenVPN credentials and auth keys live in `sandbox-ai secrets` (keyring or `0600` files); the profiles in `~/.config/sandbox-ai/vpn` (`0600`) hold the rest, and an OpenVPN profile's configuration with its client key (`0600` too).

- Only the VPN container gets them, on its standard input: never the agent's or an MCP server's files, environment, logs or the dry-run plan (which shows profile, endpoints, interface and checks).
- Once there are profiles, no workspace, mount (read-only too), kit, `--copy` or file option may show these directories or secret files to a sandbox; a workspace or mount that would let the agent change a profile is refused.

**MCP servers.** With `--vpn` the start's MCP servers that reach the network run behind its VPN too, each in a container of its own.

- A server without network needs none. One with a VPN of its own keeps it (with Tor it must be a Tor profile too). A Bubblewrap-only server with network is refused. One that already runs without the start's VPN must be stopped first: `sandbox-ai mcp stop NAME`.
- `mcp start NAME --for START` and `mcp attach NAME START --live` put them behind the start's VPN as well. A server put behind it stops on a failed check whatever its own `--vpn-check` says.
- A server with a command takes `--vpn PROFILE` in its `options`; a catalog server with network gets one with `sandbox-ai mcp add NAME --network egress-all --vpn PROFILE` (or `"vpn": "PROFILE"` in `mcp.json`); `sandbox-ai mcp start NAME --vpn PROFILE` puts one in front for that start.
- A catalog server's containers join the VPN container's namespace (`--network container:...`); a failed check stops the server. Its network is held there as without a VPN: the VPN container loads its egress rules (the internet, not the networks beside or behind the tunnel such as a tailnet's addresses or the provider's; an allowlist server's hosts resolved and pinned through the tunnel), and each connection checks them.

<a id="mcp-lent-tunnel"></a>**One key, one tunnel: the start lends its tunnel.** A WireGuard key (Mullvad's too) and a persistent Tailscale node work in one sandbox at a time. So a networked MCP server behind such a `--vpn` brings up no tunnel of its own (the same key twice): the start's VPN container lends its tunnel. `sandbox-ai claude --vpn mullvad --mcp fetch` brings up one tunnel; the agent and its servers leave through it.

*How it works*

- The server keeps its own sandbox, firewall and rules; only its way out is the start's tunnel.
- Its VPN container borrows it: no tunnel, key or tun device; a kill switch through which nothing leaves but over loopback (as behind Tor: every IPv4 TCP connection goes to its relay, every port-53 lookup to the relay's resolver; other UDP and IPv6 are dropped).
- The relay hands each connection through a Unix socket in a private folder that only these VPN containers mount to the start's VPN container, which opens it through the tunnel to public IPv4 addresses only (never the start's own sandbox, loopback or the networks beside the tunnel).
- The socket serves only the run's own servers: every request carries the run's token (256 random bits, new per run, handed to these containers on standard input, never in environment, command line or log). One without it (a container another run left behind, anything else that got the folder) is denied and ends.
- On macOS the socket's folder is a Podman volume in podman machine's VM, where all these containers run.

*Lifecycle*

- Such a server comes up once the start's tunnel is up, is an instance of that run alone (`NAME.HASH`, never shared with another start) and stops when the start ends; without the tunnel it reaches nothing.
- The same holds for a server whose own definition names the start's profile, and for `mcp start NAME --for START` and `mcp attach NAME START --live` while START runs (for a START that does not run, the server comes up with its next start).
- A server whose definition names another profile keeps a tunnel of its own of that one; so do Tor (each sandbox its own Tor), OpenVPN and an ephemeral Tailscale profile.
- `mcp start NAME --vpn PROFILE` with a profile another sandbox holds is refused and names the holder (start it `--for` that start instead).
- If the start's VPN container cannot lend (its socket cannot be made), a start with such servers is refused (they would reach nothing); a start without them goes on with a warning. A server attached later (`mcp attach NAME START --live`, `mcp start NAME --for START`) is refused with that reason until the start is restarted.
- A start killed (SIGKILL, a reboot) leaves `~/.local/share/sandbox-ai/vpn/.lend/RUN` (macOS: the volume `sandbox-ai-lend-RUN` too): `sandbox-ai gc` removes those of ended runs, never of a run that still runs.

*What a lent tunnel carries, and limits*

- TCP connections to public IPv4 addresses (any port) and lookups through the tunnel's resolver. No other UDP, no IPv6, none of the private, carrier-grade NAT (a tailnet's), link-local, multicast or reserved networks.
- One server's relay hands the start's VPN container at most 256 connections and lookups at once (the start serves 512 for all its servers; the rest is closed or dropped). A connection with one side closed is closed after 120 s of silence.
- A start whose connections are all in use is busy, not gone: its servers stay up. It still answers a server's VPN container that looks for it (8 places of its own), so a starting server comes up. One whose look is refused asks again (after 0.5, 1, 2, 4, then every 5 s, up to 60 s) and then says the start's tunnel is busy, not that it is not lent.

*The kill switch (`sandbox-ai net cut`) and a lent tunnel*

- Lent connections are held like the agent's own traffic to the same place: they pass the start's firewall only after its cut chain.
- `all` and `remote` stop them. `api` keeps only those to the start's own model API, so a helper with another provider loses its network while that cut holds (the firewall judges a lent connection by its address; `api`'s name check is the connection proxy's, which a command server and a helper have in their own sandbox).
- `local` leaves them, except a lookup where the tunnel's resolver has a private address (Mullvad's `10.64.0.1`): that is the local network to the kill switch, for the agent's own lookups too.
- An open lent connection ends at once (the cut answers its packets with a reset; one that says nothing ends at its next keepalive probe, within about 15 s). New ones and lookups are refused; `off` gives everything back.
- The cut reaches such a server as any other of the run: a server with a command and a helper are cut in their own sandbox too, a catalog server through the run's relay, which refuses its requests.

<a id="mcp-behind-tor"></a>**MCP servers behind Tor.** Tor is transparent there: every TCP connection goes to tor's TransPort (which accepts at once, then has an exit try the destination); every port-53 lookup goes to its DNSPort, which answers A, AAAA (never with an address) and PTR only; nothing else gets out (no UDP, ICMP or raw sockets). Each catalog server is held to this (`tests/test_mcp_tor_matrix.py`; a newer catalog entry says its own, as `tor` in `mcp catalog --json`):

| Behind Tor | Servers |
|---|---|
| Work (TCP only) | bluesky, brave-search, duckduckgo, gowitness, playwright, signal, telegram, telegram-user, web-fetch, whatsapp, whatweb, youtube, crtsh, ffuf, sqlmap |
| Work in part (`mcp add ... --vpn TOR`, `mcp set --vpn TOR` and each start say what does not) | osint-mcp, openosint, dnstwist, nuclei: DNS for other record types (MX, TXT, NS ...) is not answered by tor's resolver; nuclei's network templates would see every port open. searxng: needs a `SEARXNG_URL` a Tor exit can reach (a public or `.onion` instance, not one of your network) |
| Refused, with the reason | nmap: its connect scans through tor's TransPort would see every port open, so no port state it reported were right (put a VPN profile of another type in front instead) |

Servers without network get no VPN at all.

**What is guaranteed, and how it is checked.** An MCP server whose VPN is its own, the start's or `mcp start --vpn`'s reaches the network only through that VPN, on every way it comes up (a start's `--mcp`, a helper, a team member, `mcp start [--for]`, `mcp attach [--live]`, a restart, a server shared by several starts, the app and the board), or it does not run.

- One function decides every server's network (`mcp.server_network`); every command that starts one is built from it.
- **Catalog server:** its connection is a container created, not started, in its VPN container's namespace by that container's ID (not name). Only while the VPN container runs with its kill switch, only when `podman inspect` shows exactly `container:ID` as its network, and checked once more after its start; anything else removes it unstarted.
- **Server with a command (or a helper):** runs in a pod with the VPN container; after its start `podman inspect` must show the server and the VPN container in the pod's namespace, with the kill switch in place, or the server is stopped.
- A server that runs already is checked again before another start uses it. When its VPN container ends or its tunnel goes down, the server is stopped (the kill switch keeps everything in meanwhile; no fallback to another network).
- Its lookups go to the VPN's resolver through the tunnel, whatever resolver it asks. IPv6 and the host's loopback or forwarded ports are not reached. A Tailscale profile without an exit node (it carries only the tailnet) is refused as a server's way out.
- An instance with limits of its own (`--mcp-limits`, `NAME.HASH`) has a VPN container and pod of its own, proven the same way. A service (`--service`) in a start with `--vpn` must show the VPN container's namespace with the kill switch once started, or it is removed and the run does not start.
- **Tests:** every way up x server kind x VPN kind (`tests/test_mcp_vpn.py`, every test run); a WireGuard tunnel in the kernel between network namespaces (`tests/test_mcp_vpn_live.py`); real containers with a stand-in VPN container, a command server's pod and a Tor profile end to end (`tests/test_mcp_vpn_podman_live.py`) in CI's killswitch job, which fails when they are skipped.

**LLM servers.** An [LLM server](llm.md#llm-servers-local-and-remote) added with `sandbox-ai llm add NAME ... --vpn PROFILE` brings its VPN along: `--llm NAME` implies `--vpn PROFILE`, and the server's name is resolved through the tunnel like other allowed names. `sandbox-ai llm check|models|status NAME` bring the profile up in a container of their own (checked as at a start) and send lookups, connections and requests through it: a server only the VPN reaches is checked from where the agent will reach it.

**Limits.**

- Bubblewrap is not supported (`--vpn` with `--backend bwrap` is refused, see TODO.md).
- `--allow-host-port` still reaches the host's loopback, past the tunnel, as asked (with Tor only with `--vpn-bypass-host-ports`).
- Names allowed during a run (`sandbox-ai net allow --allow-host`, approvals) are looked up by the VPN's own resolvers, in its running container.
- On the desktop app's board these options are the VPN part (`--vpn`, `--vpn-check`, `--vpn-bypass-host-ports`, `--vpn-bypass-tcp`).

## Connection proxy

Every TCP connection of the agent passes a proxy that sandbox-ai starts with the sandbox. It is on by default; `--no-proxy` switches it off (`--offline` has nothing to proxy).

- **Transparent:** the firewall redirects each connection (nftables NAT in the sandbox's namespace); programs need no proxy settings. The proxy connects to the original destination itself, still behind the firewall's allow-list, and refuses at once what the network options do not allow.
- **TLS is opened** with a CA made for this run alone (key and certificates stay in the proxy's private directory and vanish with the run).
  - The agent trusts it through the system bundle and `SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE`, `CURL_CA_BUNDLE`, `GIT_SSL_CAINFO`, `PIP_CERT`, `CARGO_HTTP_CAINFO`, `NODE_EXTRA_CA_CERTS` and similar.
  - The proxy checks the real server against the system's CAs. Only HTTP/1.1 is offered over TCP; WebSockets work; HTTP/3 see below.
- **HTTP/3 (QUIC, UDP port 443):**
  - Every backend: UDP to port 443 the run does not allow is answered at once with *port unreachable*, so a program that tries HTTP/3 first falls back to HTTPS over TCP at once (where the proxy and the approvals see it). Each attempt is a refused packet with `"quic": true`.
  - Podman on this machine, once the gateway's packages are here: the proxy takes HTTP/3 too. `sandbox-ai build` and `sandbox-ai doctor --fix` fetch them (aioquic and what it needs, pinned by SHA-256 in `sandbox/quic.lock`) into `~/.local/share/sandbox-ai/extras/quic-HASH/`, checked at each start file by file against those wheels (anything changed, added or missing: fetched again, else the fallback) and mounted read-only; without them a start says so once and stays with the fallback.
  - A gateway process of the proxy ends QUIC with the session CA; each request goes through the same rules, checks, credentials and records as over TCP and on to the server as HTTP/1.1 over TLS. Records have `"protocol": "h3"`; the wire view shows the HTTP/3 frames first, then what was sent on. A request's `:authority` is its Host header: on an address open for the run's names alone, one naming another site than the server name is a 403, as over TCP.
  - Nothing is asked over QUIC: a connection that would be asked or refused is closed at once (a QUIC CONNECTION_CLOSE, `quic-refused`) and the program falls back to TCP, where it is asked.
  - The gateway runs as a user of its own (uid 952, started by a spawner the proxy starts while it may still change users), which the firewall gives no network at all and which can read nothing of the proxy's (keys, allow-list, logins) nor signal it; it is confined by Landlock (read-only the Python and its packages, nothing writable), is not dumpable and its own seccomp filter (whatever `SANDBOX_AI_SYSCALL_FILTER` says: no io_uring, no new namespaces, no call the filter does not know) allows no socket but the one to the proxy; a machine without a table of its calls has no gateway. If it dies more than 3 times in 10 minutes, the run stays with the fallback. Not with Bubblewrap, Tor or a remote Podman; the browser keeps QUIC on only when the gateway is there.
- **Logged:** every HTTP request (method, full URL, status, headers, bodies: the request's first 64 KiB, the answer's first 512 KiB, gzip/deflate unpacked), every other connection (destination, bytes, duration) and everything refused.
  - **On the wire:** each request's head exactly as the proxy wrote it to the server and each answer's head as it came, with their bodies' chunk framing: the default view (app, web, `sandbox-ai logs DIR --connections`), searchable and filterable, and *Copy as curl / Python / Ruby*. The credentials the proxy put in are stars there ([the wire view](observe.md#the-wire-view-search-and-copy-as)).
  - A body the log already holds (a model request repeats its system prompt and tools) is a reference (`"same_as"`: connection, time, digest). A binary answer (a download) is logged up to the same limit; images, video and audio only by type, size and SHA-256 unless `response_media` is true; `connection_bodies text` keeps downloads by their size, digest and first 64 bytes only. What was sent (a binary upload) is logged up to 64 KiB.
  - Redacted with `redact_activity` on (off by default: the records keep exactly what was sent and received, logins, the proxy's own keys and the start's secrets included - the logs then hold credentials in clear text, in files the sandbox cannot reach, [see](observe.md#redaction-of-the-records)): the keys and tokens the proxy adds, the start's secrets, the canary tokens, headers named like keys, tokens or secrets, token-like query parameters and JSON fields, known token formats.
  - File: `connections-TIME-RUN.jsonl` in `--log-dir`, else `~/.local/state/sandbox-ai/logs/PROJECT-HASH`; one per run, the oldest deleted beyond 1 GiB. After the run sandbox-ai prints a summary.
- **Push check on the network:** a Git push over HTTP(S) is held until the privacy check has seen it.
  - The proxy reads the ref updates; a checker (no capability, outside Firejail) finds the commits in the workspaces and scans what the remote lacks, with the full rules including your own (which the agent never sees).
  - A blocking finding refuses the push as a Git server would, findings shown as `remote:` lines. Hooks, `--no-verify` or another `core.hooksPath` make no difference.
  - A push the checker cannot check (commits from a clone outside the workspaces, an unknown format, more than 100 push options) is refused too. Push options (`git push -o`; GitLab turns them into merge request titles and descriptions) are checked like commits.
  - Only what a ref update reaches is scanned: objects in the pack that no pushed ref reaches (a dangling commit or blob) are stored by the server unchecked.
- **Publish check:** what the agent publishes through an API instead of a push (issues, pull and merge requests, comments, reviews, releases, gists, snippets, wiki pages, commit statuses, files written through a contents API, package uploads) meets the same rules, yours too ([what the agent publishes through an API](observe.md#what-the-agent-publishes-through-an-api)).
- **Git LFS uploads** (`git lfs push`, the pre-push hook of `git lfs install`) send the files before Git's push, which carries only pointer files: the check never reads them. While it is on, an upload (a batch request of operation `upload`, a `PUT` of an object to Gitea's, GitHub's or GitLab's LFS paths) is asked (`--ask`; refused with `--ask off`); downloads go on. `--privacy-check off` lets uploads go unasked.
- **SSH** is refused except to ranges allowed with `--allow-net` and to the port given with `--allow-tcp IP:PORT` (at the start or with `sandbox-ai net allow`). Never to a public Git host or a range containing one, and never to what was only approved: a push over SSH would bypass the check. With `--privacy-check off` neither pushes nor SSH are checked.

The push check finds what its rules describe; it stops accidental publication, not a determined agent: data deliberately encoded (base64, an archive, encryption) passes any pattern check. The connection log records what was sent either way.

**Programs that pin certificates or bring their own CA list** reject the session CA; the proxy logs such a connection as `tls-refused` with a hint. A program that only went away during the handshake (a short command ending with a request open: reset or EOF, no TLS alert) is logged as `tls-refused` with `"abandoned": true`; it refused nothing and needs no exemption.

`--no-inspect HOST` (or `'*.example.org'`) passes TLS to that host unopened:

- Only its name and the bytes are logged; pushes to it are not checked, so public Git hosts cannot be exempted while the privacy check is on.
- The name the program gives (SNI) must be that host's: the address is one the run pinned for it (`--allow-host`), or the host's own lookup gives it, or - as a last resort - its certificate proves it (the system's CAs, `--upstream-ca`). The request inside names the site, and a front end serving other sites too (a CDN) carries the connection on to any of them; the start says so.
- A server whose certificate the system does not trust (self-signed, an internal CA) passes this way once its host is allowed: nothing about the certificate is needed to know the address.
- Live: `sandbox-ai net allow RUN --no-inspect HOST` (new connections; `net revoke` takes it back), with the start's checks (no public Git host with the privacy check on, no host with a key or rules).

**A server whose certificate the system does not trust** (self-signed, expired, another name, a private CA) no longer resets the program. The proxy shows it a certificate of a second per-run CA that nothing trusts, with the server's own names: a program that checks fails as it would on the server itself (`curl`: certificate verify failed), `curl -k` works and the request is inspected as any. The log says why (`tls-upstream-failed`: self-signed, expired, hostname mismatch, unknown issuer; the certificate's subject, issuer, validity, sha256; `mirrored`). Not for the model provider, an `--llm` server (its own `--ca`) or a host the proxy holds a key for, unless you opt in (below). You lift it per host or for the whole run, at the start or while the run goes on (no restart):

- **Allow it:** `--decide untrusted-certs@HOST=allow` (or `sandbox-ai approvals kinds RUN untrusted-certs@HOST=allow`, `--keep` for later starts; `ask` puts a question; `deny`, the default, mirrors). The program is shown a certificate of the session CA, so it works without `-k`; nothing then checks that server. The administrator's policy can hold it back (`forbid_decide`).
- **Every host of the run:** `--decide untrusted-certs=allow` (live `sandbox-ai approvals kinds RUN untrusted-certs=allow`); a decision for one host wins over it.
- **With logins and keys:** `allow` adds no Git login, `--api-key` or `--llm` key to such a server (a request that needs one gets a `403` saying so), and a host the proxy holds one for stays checked. `--decide untrusted-certs@HOST=allow-logins` (or `untrusted-certs=allow-logins` for every host; live `sandbox-ai approvals kinds RUN untrusted-certs@HOST=allow-logins`, `--keep`) allows it and adds them as for a verified server. The start and the change print one warning line; `forbid_decide` holds it back too.
- **The model provider or an `--llm` server:** only where the decision names that very host: `--decide untrusted-certs@api.example.com=allow` (its traffic goes to the unverified server), `allow-logins` sends the proxy's key for it too. The run-wide value and a domain above it never cover it. One warning line at the start and on the change.
- **Trust its CA:** `--upstream-ca HOST=FILE` (a PEM file of yours; the project file, the default `upstream_ca`, or `sandbox-ai net allow RUN --upstream-ca HOST=FILE`, `net revoke RUN --upstream-ca HOST`): the host is verified for real. The file is copied into the proxy's directory, never into the sandbox.
- **Pass it unopened:** `--no-inspect HOST`, above.
- In the app: Network allowances › Certificates and TLS… (also in Terminals › While it runs), the Blocked list and the right-click menu of a Connections record; the Board's Connection proxy part for later starts.

**A certificate its CA withdrew (revoked).** Python and most programs check no revocation, so a revoked certificate that is otherwise valid would pass. The proxy asks the CA (`revocation` decision): the OCSP responder named in the certificate (the request is made and the response is checked with `openssl`, against the issuer alone), else the CRL of its distribution points (verified, kept by URL until its next update). It fetches only the addresses the certificate names (http, https; 5 seconds, 64 KiB for a response, 8 MiB for a CRL; a private address only for a server that is on one itself, never a link-local one such as the cloud metadata service, never a NAT64 one), never through your allow-list's decisions and never seen by the agent; every fetch is a `revocation-fetch` record in the connection log (its lookups of those names are never asked about and never allowed for the agent: a name that is not allowed is refused for the proxy at once, the status is unknown, and `dns.jsonl` records it as the proxy's own), and a status is kept per certificate (sha256) until the response's next update, at most a day (an unknown one for five minutes).

- **Revoked** is mirrored like an untrusted certificate (`why`: `revoked (keyCompromise, since ...)`): every client fails with its own certificate error and decides with its own switch; `untrusted-certs@HOST=allow` lifts it (the question says "revoked").
- **Unknown** (nobody answers, no address in the certificate) passes like a browser's soft-fail, and the record says `revocation: unknown (why)`. `--decide revocation@HOST=hard` (or `revocation=hard` for the run; live `sandbox-ai approvals kinds RUN revocation@HOST=hard`, `--keep`) makes it a failure too; `off` asks the CA nothing. A *must-staple* certificate whose status is unknown fails even when soft: the proxy cannot see a stapled response. The model provider, an `--llm` server and a host the proxy holds a key for are never held up by it, unless you chose `hard` for them. In the app: Certificates and TLS… › Revocation.
- **Every client, not only curl:** the mirror is at the TLS layer, so curl, wget, git, `openssl s_client`, Python (`urllib`, `requests`) and Node each get their own certificate error for a self-signed, expired, wrong-name, unknown-issuer or revoked certificate and decide with their own switch (`curl -k`, `wget --no-check-certificate`, `git -c http.sslVerify=false`, `s_client` without `-verify_return_error`, `verify=False`, `NODE_TLS_REJECT_UNAUTHORIZED=0`); with `untrusted-certs@HOST=allow` they work without one.
- **What the interception hides** is recorded instead: the server's TLS version and cipher, a weak signature (SHA-1, MD5), a short key (RSA under 2048 bits) in the request record (`upstream_tls`) and in the TLS debug pane. **Certificate pinning inside a program cannot work through an opened connection** (it sees the proxy's certificate): use `--no-inspect HOST` for such a program's host.

**Requests per host.** Allowing a host allows every request to it: with `--allow-github` an agent could also create gists or issues through `api.github.com`. `--allow-http 'HOST METHODS PATH'` narrows that:

- Once a host (or `*.DOMAIN`) has rules, only matching requests reach it; everything else gets a `403` the agent can read and a `denied` line in the log.
- In the path `*` matches within one segment, `**` across segments. Paths are compared as the server resolves them: decoded, without query and `;parameters`, `..` and repeated slashes resolved. A request with two `Host` headers is refused.

```bash
sandbox-ai claude --allow-github \
  --allow-http 'api.github.com GET,HEAD /**' \
  --allow-http 'api.github.com POST /repos/me/app/pulls'
```

- Rules hold for every name a request could reach: the verified server name, the `Host` header (one certificate often covers many names; servers such as GitHub route by `Host`) and the host's pinned addresses. Another name or the bare IP is no way around them; a `Host` other than the verified name is refused where rules apply.
- They need the proxy; a host under `--no-inspect` cannot have them.
- `--allow-http` is one [ruleset](approvals.md#rulesets) among others: rules files add `deny` and `ask`, conditions on query, headers and JSON body, and rule IDs in the log.

| Logged as | Meaning |
|---|---|
| `http` | One request and its response (`push` holds the check's verdict) |
| `tls-passthrough` | TLS passed through unopened (`--no-inspect`) |
| `tls`, `tcp` | Other protocols, inside TLS or plain: `protocol` (postgres, mysql, mssql, redis, mongodb, ldap, smb, ftp, smtp, pop3, imap, ssh, tcp; by the first bytes, else the port) and `capture`: both directions as they went ([the capture](observe.md#connections-that-are-no-http)) |
| `upgraded` | A WebSocket after the upgrade |
| `denied` | Not allowed by the network options or a rule, or SSH refused; with the process and what the client sent ([logs](observe.md#egress-and-file-access-logs)) |
| `revocation-fetch` | The proxy's own question to a CA (OCSP responder, CRL server): `method`, `url`, `status`, `bytes`, `ms`, the `host` and `connection` it was for |
| `tls-refused`, `tls-upstream-failed` | The program rejected the session CA, or the server's certificate is not trusted (`why`, `certificate`, `mirrored`; a request on it carries `upstream_certificate`) |

**The proxy process** runs as its own user in the sandbox, without capabilities and with `no_new_privs`; the firewall's redirect skips only that user. It parses what the agent sends but stays inside the sandbox's namespaces. It needs the nftables NAT modules on the host (`nft_chain_nat`, `nft_redir`; loaded on most systems, else `sudo modprobe -a nft_chain_nat nft_redir`) and `openssl` in the image (included) or, with Bubblewrap, on the host.

### Package guard

Agents install packages (`npm install`, `pip install`, `cargo add`, `go get`). A malicious package, a typosquat, or a made-up name an attacker registered ("slopsquatting": models invent names) runs its install scripts in the sandbox: contained, but with the workspace and every allowed host in reach. The proxy therefore judges what is downloaded from:

- **npm** (`registry.npmjs.org`, `registry.yarnpkg.com`, `registry.npmjs.com`): npm, pnpm, yarn, bun;
- **PyPI** (`pypi.org`, `files.pythonhosted.org`): pip, uv, poetry;
- **crates.io** (`index.crates.io`, `static.crates.io` and its CDN names `fastly-static.crates.io`, `cloudfront-static.crates.io`, `crates.io`): cargo;
- **Go's module proxy** (`proxy.golang.org`) - and a listed module's repository, when Go fetches it directly;
- **RubyGems** (`rubygems.org`, `index.rubygems.org`, `bundler.rubygems.org`): gem, bundler;
- **NuGet** (`api.nuget.org`, `www.nuget.org`, `globalcdn.nuget.org`, `packages.nuget.org`): dotnet, nuget;
- **Maven repositories** (`repo1.maven.org`, `repo.maven.apache.org`, `plugins.gradle.org`, `plugins-artifacts.gradle.org`, Google's `dl.google.com/dl/android/maven2` and its mirrors of Maven Central, `maven-central[-eu|-asia].storage-download.googleapis.com`): mvn, gradle;
- **Packagist** (`repo.packagist.org`) and Composer's archives at GitHub (`api.github.com/repos/.../zipball`, `codeload.github.com`, `github.com/.../archive/...`);
- **common public mirrors** of them (npmmirror, the TUNA, Aliyun, Tencent, Huawei and USTC mirrors, goproxy.io/.cn, test.pypi.org ...) and the **registries you name** (`--package-registry`, below).

A registry's other host names are judged as the registry itself (one table: `PACKAGE_REGISTRY_TABLE`). The URL shapes are those the real clients ask for: recorded from each client behind the proxy and kept as test fixtures (`tests/fixtures/package_clients`, `scripts/record_package_clients.py`).

It tells the package and version from the request and checks them before anything is fetched:

| Check | What | What happens |
|---|---|---|
| Known malicious | the version is in OSV's malicious-package advisories (`MAL-...`, and advisories marked as embedded malicious code) or, for npm and PyPI, in Datadog's malicious-software-packages-dataset - in the **offline copy on this machine** | refused, with the advisory, or with "Datadog's malicious-software-packages-dataset" where the verdict is its. You may allow that one download in its question: once, never for the run or always, never by `--ask allow` or a list |
| Minimum release age | the version is younger than 14 days (the project's own rule for pinned releases) | asked, with the age ("released 2 days ago") |
| New or unknown name | the registry does not know the name (404), or the package's first release is younger than 30 days | recorded as a possibly hallucinated or slopsquatted name ([safeguards](approvals.md#safeguard-warnings), kind `package`); its download is asked about in the modes `high` and `paranoid` |

**Nothing is looked up about a registry's packages.** Malicious packages are searched in the local copy only. Release dates are read from the registry's own answers to the agent's requests as they pass (npm's package document, PyPI's JSON index, the crates.io index, Go's `.info`). No request leaves that the agent did not make; no package name goes anywhere it was not going. So that those answers carry dates, an npm client's request for the short package document is sent on as one for the full document (same request, another `Accept` header).

**The one question the guard asks itself** is which Composer package an archive of GitHub is that no answer of Packagist named - `composer install` from a lock file asks Packagist nothing. It asks GitHub, where the archive comes from: `GET api.github.com/repos/OWNER/REPO/contents/composer.json?ref=REF`, naming what the agent's own request names (for `api.github.com` to the same address, with the request's own `Authorization`; for `codeload.github.com` only where the run may reach `api.github.com`). Each such archive is asked about once, only while the copy lists Packagist packages, and logged as `package-lookup`.

```sh
sandbox-ai packages                         # the copy: its age, entries, who signed it
sandbox-ai packages update [--source URL] [--if-missing|--if-due] [--json]   # build or refresh the copy now
sandbox-ai packages sync                    # fetch the signed copy and check it
sandbox-ai packages check npm:left-pad@1.3.0 pypi:requests    # on the list? looked up here, nothing is sent
sandbox-ai packages allow npm:left-pad@1.3.2                  # this project: not asked about again
sandbox-ai packages allow pypi:idna@3.22 --everywhere         # this exact version in every project
sandbox-ai packages list [--all] | forget SPEC
sandbox-ai claude --allow-package pypi:requests@2.32.0        # this start only
sandbox-ai claude --no-package-guard                          # this start without the guard
```

A package is `ECOSYSTEM:NAME` or `ECOSYSTEM:NAME@VERSION`, the ecosystem one of `npm`, `pypi`, `crates`, `go`, `rubygems`, `nuget`, `maven`, `packagist`: `npm:@scope/name@1.2.3`, `crates:serde`, `go:github.com/x/y@v1.2.3`, `rubygems:rake@13.0.6`, `nuget:Newtonsoft.Json@13.0.3`, `maven:org.apache.commons:commons-lang3@3.14.0`, `packagist:monolog/monolog@3.5.0`.

**Mirrors and registries of your own**

```sh
sandbox-ai claude --package-registry nexus.example.org/repository/npm-all=npm   # HOST[/PREFIX]=ECOSYSTEM, repeatable
sandbox-ai defaults set package_registries '{"pkgs.example.org/pypi": "pypi"}'  # for every start
```

- The guard then reads that host (below the prefix, where it serves more than packages) as that ecosystem's registry. The app (start options) and the web interface (Defaults) have the field.
- It opens no host (`--allow-host` does), and the host's TLS must be inspected (not `--no-inspect`).
- **A registry whose TLS passes unopened is not seen by the guard.** That is yours to decide, so it is done and said: by the start (`--no-inspect`), by `sandbox-ai net allow RUN --no-inspect HOST` during the run in the same words, and once per run and host in the record (`sandbox-ai safeguards`, `not-seen`; the connection's record: `"package": {"unseen": true}`).
- A registry the guard knows stays what it is: `registry.npmjs.org=pypi` is refused.
- A download from a host the guard does not know as a registry is not judged: name it.
- A registry of yours with download addresses of its own (not the ecosystem's usual ones): the guard also judges the addresses its package lists name (npm's `dist.tarball`). A download there it cannot attribute to a package is **not judged** - said at the start and once per run in the record (`sandbox-ai safeguards`, `not-judged`; the download's record: `"unjudged": true`).

**What is judged, and what is not**

| Ecosystem | Judged | Not judged |
|---|---|---|
| npm, PyPI, crates.io | name and version of every download; a bounded range of an advisory marks the versions in it, not every version | packages from a git URL or another host |
| Go | modules from the module proxy, a listed module under any capitalisation of its path; a **listed** module's repository (`.../info/refs?service=git-upload-pack`, `?go-get=1` - also for a path of one part, `HOST/NAME` - and its archive at GitHub) when the proxy answers 404/410 or `GOPROXY=direct`: by name, any version | the versions of a direct fetch (Git names none); repositories over SSH; hosts whose TLS is not inspected |
| RubyGems | `.gem` downloads by name and version | gems from a git source |
| NuGet | `.nupkg` from the flat container, the v2 API (`api/v2/package/NAME[/VERSION]`, read without case; without a version any advisory of the name refuses) and `/packages/NAME.VERSION.nupkg` | - |
| Maven | every file of a version folder (`.jar`, `.aar`, an `.exe` or `.so` of a classifier ...) by `GROUP:ARTIFACT` and version; `.pom`/`.module` are metadata, checksums and signatures are neither | repositories you did not name (JitPack, a company's Nexus: `--package-registry`) |
| Packagist | GitHub archives, as the version Packagist's answer named for that commit (an abbreviated commit too). Without that answer - a lock file's install, a tag, a branch -: by name, any version refused (a `refs/tags/VERSION` reference says its version) - the repository's own name, the package Packagist's answers named for the repository, else the package the repository's `composer.json` at that reference names, which the guard asks GitHub for. Where GitHub does not answer (no route, a rate limit, a timeout), the archive is **not judged**: asked about (`not-judged`; an answer for the run covers the run's further ones) and recorded. A tag that reads as a version Packagist's answer named is that version, judged as the archive by its commit (its age too); while an archive is refused in the run, every other reference of its repository that names no such version (a branch, another tag) is refused with it. Git first (`--prefer-source`): a repository that Packagist's answers of the run named for a package with a release younger than the minimum age is judged as that release - Git names no version -, and a yes covers the clone. Git over HTTPS (Composer's fallback after a refused archive, `--prefer-source`): the repository of a listed package - as Packagist's answers of this run named it - is refused, and so is the repository of an archive refused or denied in this run (a young package too), with the same reason and a record | archives from other hosts (GitLab, Bitbucket); an archive whose `composer.json` at that reference names another package than the listed one (a fork under another name); single files (`raw.githubusercontent.com`); a clone of a package that is not listed, has no young release in Packagist's answers of the run and whose archive was not refused; a clone before any answer of Packagist passed (a plain `git clone`); an archive by a branch or by a tag no answer named, of a young release, while nothing of it was refused; Git over SSH; hosts whose TLS is not inspected |

- **How many are listed** differs a lot: npm about 233,000 entries, PyPI 13,600, RubyGems 4,400, NuGet 270, crates.io 34, Go 27, Maven 2, Packagist 2 (one package) (2026-12-25). Few entries mean few known cases in OSV, not a safe ecosystem.
- **Datadog's dataset** (Apache-2.0, `github.com/DataDog/malicious-software-packages-dataset`) is mixed into the npm and PyPI lists of the published copy: a package made as malware is listed whole, a compromised version of a real package only as that version; what OSV already lists is not listed twice. A copy built on this machine (`--osv`) holds OSV's entries only.

**The copy** lies in `~/.local/share/sandbox-ai/osv-malicious`: `osv-malicious.json` (when it was made, the SHA-256 of each list), its signature and one sorted list per ecosystem, searched in place (no load time, no memory of its own).

- `sandbox-ai packages sync` takes it from the release source (`update_source`, as `sandbox-ai update`; `--source URL` or `--from DIR` for another place; a private source (a Gitea that shows its releases only to a login) is read with `SANDBOX_AI_TOKEN`: every request goes without it first, and only a 404 of the source's own host is asked again with it, to that host and no other). It takes nothing on trust: the signature must be a release key's (in a namespace of its own, so a release's signature is none of a copy's), every list must match its checksum in the signed file and be sorted, and a copy older than the one here is refused.
- `sandbox-ai packages update` builds or refreshes the copy now: the signed copy if the release source publishes a newer one, otherwise built from OSV's dumps. `packages sync` fetches the signed copy and checks it.
- **Your own copy** that no release key signed (a mirror in your network, made with `packages build`) is taken only when you name the SHA-256 of its `osv-malicious.json` yourself (`--sha256 HEX`), and is shown as "not signed". Under an administrator's `require_signed_updates` only the signed copy is taken: `--sha256` and `--osv` are refused.
- `sandbox-ai packages sync --osv` builds the copy on this machine from OSV's own dumps (`osv-vulnerabilities.storage.googleapis.com/ECOSYSTEM/all.zip`, each a whole ecosystem: no package of yours is named; `--osv --from DIR` reads dumps you fetched). Nobody signs those: `sandbox-ai packages`, `sandbox-ai doctor` and the app say "not signed".
- **Without a copy, or without the list of an ecosystem, downloads are not looked up - and that is said:** a start that opens a registry fetches the signed copy there and then (with `packages_sync` off it asks once), says what it could not get, and the first such download of a run is a safeguard record (`no-list`); every download's record carries `"malicious_checked": false`. `sandbox-ai packages check` answers `NOT CHECKED` and exits 2; on a terminal it offers to build the copy and checks again (`--fix`: without asking), as `packages status` does. A release source that publishes no copy: `packages sync` offers the build from OSV's dumps.
- **The copy is verified whenever it is read:** `sandbox-ai packages`, `check`, a start and the proxy compare every list with the checksum in the signed file. A list changed after its sync is "damaged": said, not searched, and fetched again by the next start or update. The proxy cannot check the signature inside the sandbox: the start hands it the manifest it read and what it found (`proxy.json` `packages.copy`), so a copy changed together with its manifest, or one whose manifest cannot be read, is said by the guard too (`"unchecked": "damaged"`).
- A signed copy older than 30 days is not taken by a sync (`--old` takes it), nor is one of format 1 over a good copy of format 2 (`--old`: it has four lists less and no ranges), nor any copy dated more than a day ahead of this machine's clock, nor one older than the newest copy this machine took (kept beside the copy: also after that one was damaged or removed; `--old` takes it); a copy built here never replaces a signed one younger than 14 days, nor one with far more entries (`--shrink` says otherwise).
- **Two formats are published side by side.** `osv-malicious-2.json` (format 2: version ranges, eight ecosystems, Datadog's entries) is what this version takes. `osv-malicious.json` (format 1: npm, PyPI, crates.io, Go; OSV's `MAL-` advisories; a range as "every version") stays for sandbox-ai up to 0.2.86, which refuses a format it does not know. A newer client asks for format 2 first and falls back to format 1.
- `sandbox-ai doctor` shows the copy's age and warns when it is older than 14 days.
- Maintainers: `sandbox-ai packages build --from DUMPS --out DIR --sign KEY`. Every sandbox-ai release publishes the signed copy as the release `osv-malicious` (`scripts/publish_osv.py`).

**Built and refreshed by itself**

- **At installation:** a user install builds the copy if there is none (`packages update --if-missing`, as the user). A system install leaves it to each user. Skipped with `--no-packages`, `SANDBOX_AI_NO_PACKAGES=1` or `packages_sync` off.
- **Daily:** the update timer (a systemd user timer or a LaunchAgent, every 15 minutes) refreshes it at most once a day, whatever the update mode. In update mode `off` the timer stays for this and asks the network nothing else.
- **Setting `packages_sync`** in `defaults.json`: `daily` (default) or `off` (`sandbox-ai defaults set packages_sync off`).
- **On failure** (offline, a bad dump, a full disk): the old copy is kept and the attempt recorded (last try, last success, last error; shown by `sandbox-ai packages` and doctor). Retried after 1 hour; a success waits 24 hours.
- **Resources:** the dumps are read one at a time and each deleted after use. About 2 GiB must be free. One build runs at a time (a lock).
- **Replacement:** the new copy replaces the old in one step. A running sandbox keeps the lists it mapped; the next start sees the new copy.
- `SANDBOX_AI_OSV_DUMPS` names your own mirror of the dumps.
- A start without a copy fetches the signed one itself; where it cannot (offline), it says so and when the next try is.

**The questions** come like every other ([approvals](approvals.md#approvals-and-browser-requests)): the app's Approvals page, the web interface and `sandbox-ai approvals list` show package, version, age, advisory and the command that allows it for the project.

- A young version or a new name can be allowed once or for the run; "for the run" covers that version (every file of it from that registry), not only the one URL. "Always" puts that exact version on the allow-list of every project (`sandbox-ai packages allow SPEC@VERSION --everywhere`; per project: `sandbox-ai packages allow SPEC`; both kept in `~/.config/sandbox-ai/packages.json`, outside every workspace): a version you checked once is not asked about in another project. An allow-list entry never covers a version on the malicious list.

**One decision for many questions.** `--decide CATEGORY=VALUE` decides a whole kind of question for the run, so a hundred packages or a series of pushes need not be answered one by one.

| Category | Kind of question |
|---|---|
| `young-packages` | a version younger than the minimum age |
| `new-packages` | a name whose first release is new, where new names are asked about |
| `pushes` | a Git push or publishing write that the [privacy check](observe.md#privacy-check-before-publishing) has warnings about |

Values: `ask` (default: you are asked), `allow` (passes without a question), `deny` (refused without one).

- Every pass and refusal is recorded: the connection log says `"approval": {"decide": "young-packages", ...}`, the refusal names the setting, and the run's end lists them ("proxy: 100 young-packages passed without a question (--decide young-packages=allow): ...").
- `pushes=allow` only removes the question: the privacy check's blocking findings, the secret guard, the Git logins and the push-target rules hold as before.

```sh
sandbox-ai claude --decide young-packages=allow --decide pushes=deny      # repeatable; -dk is the short form
sandbox-ai defaults set decide '{"young-packages": "allow"}'              # the base of every start
sandbox-ai approvals allow ID --all-of-kind                               # this answer for every question of its kind
sandbox-ai approvals kinds RUN [young-packages=ask ...]                   # a running sandbox's decisions: look, change
sandbox-ai claude --decide pushes@github.com=allow                        # pushes to github.com never asked (below)
sandbox-ai approvals kinds RUN pushes@github.com=allow --keep             # the same, now, and kept in the project file
sandbox-ai approvals allow ID --all-of-kind --host --keep                 # what the push question's third answer does
sandbox-ai approvals allow ID --scope run --name --every-address        # a CDN name at every address (each proves its certificate)
sandbox-ai approvals allow ID --scope run --address                     # every port of the question's address (port scans)
```

**Pushes to one host, never asked.** `--decide pushes@HOST=allow|deny|ask` limits the decision to one host: a push whose repository is on HOST or below it, and a publishing write to it (`pushes@github.com` covers `api.github.com` and `uploads.github.com`, not `evilgithub.com`).

- HOST is a lower-case DNS name without scheme, port or path (an IPv4 address covers only itself). It wins over plain `pushes` for its host, the longest covering name first: `--decide pushes=ask --decide pushes@github.com=allow` asks about every push but those to GitHub; `pushes=allow` with `pushes@gitlab.com=ask` asks about GitLab only.
- Untouched: the privacy check's blocking findings, the secret guard, the Git logins, the network allow-list, the taint rules. Only the question about warnings goes.
- Taken wherever `--decide` is: command line, project file, preset, your defaults' `decide` (`{"pushes@github.com": "allow"}`: every project) and, during a run, `sandbox-ai approvals kinds RUN pushes@github.com=allow` (which also answers the open questions to that host).
- **`--keep` makes it good for this sandbox:** the decision is also written into the run's project file as `--decide pushes@github.com=allow` (trusted as written, said in one line). Refused first, nothing changed, where the administrator's policy approves less than always or the file is not what you trusted. Every later start of the project then never asks about those pushes.
- A push question (and a publishing write's) offers it as one more answer, **Allow pushes to HOST without asking (this project)**, beside Allow all of this kind in this run: `sandbox-ai approvals allow ID --all-of-kind --host --keep` (the app's All of this kind menu, the right click and the notification; the web interface's question).
- Take it back for the run with `approvals kinds RUN pushes@HOST=ask`, for good by taking the option out of `.sandbox-ai.json`.

**Where to set it**

- A project file or preset: one of its `options` (`"--decide", "young-packages=allow"`; an `allow` is a weakening, which the trust question marks).
- The app: a drop-down per kind (Ask / Allow / Deny) in the Start page and the Board's Approvals and rules part. Every question of a kind has Allow all of this kind in this run and Deny all of this kind in this run (button menu, right click, notification; the web interface too): it answers the question, the other open ones of its kind and the rest of the run at once; the proxy reads the change without a restart.
- `sandbox-ai net show` and the Approvals page's Allowed now list the run's decisions.

**Nothing weakens the rest:** a known malicious package (`MAL-...`) is never covered, its own question stays; a ruleset's or the mode's `deny` and an administrator's policy that approves only once (`max_approval_scope`) stay stricter (the start says which wins). In the modes `high` and `paranoid` an `allow` is not refused (you decide), but the start warns in a line of its own (the Board shows it as a finding).

**The decisions** are a ruleset section of their own, so your rules, the project's, the administrator's policy and the security mode can tighten them (the strictest wins, none can loosen another):

```json
{"version": 1, "packages": {"malicious": "deny", "min_age": "ask", "min_age_days": 14, "new_names": "report"}}
```

| Key | Values |
|---|---|
| `malicious` | `deny` (refused unless you allow that one download) or `block` (refused, never asked) |
| `min_age`, `new_names` | `report` (recorded only), `ask` or `deny` |
| `min_age_days` | 0 to 3650, the longest of all rulesets. Base 14, or `package_min_age_days` of your `defaults.json` (`sandbox-ai defaults set package_min_age_days 7`; `0`: no age check). An audit ruleset's section is recorded as what it would decide |

- The modes `high` and `paranoid` set `new_names` to `ask`, keep the minimum age at 14 days at least and refuse `--no-package-guard`.
- The mode `lax`, which asks nothing, records a young version instead of holding it (a known malicious one is refused there too). With `--ask off` in another mode, what would be asked is refused, as for every rule that asks.
- Every download's record in the connection log carries `package`: `{"ecosystem", "name", "version", "age_days", "malicious"}`. `sandbox-ai safeguards --kind package` lists what was held; `sandbox-ai report` counts it.

**Limits**

- Only registry downloads are judged: a Git dependency, a tarball URL, a vendored package or a registry mirror the proxy does not know (`--allow-host` of a mirror) is not. A host under `--no-inspect` is not seen (the start says so).
- A download whose metadata the proxy did not see in this run (a cached lockfile install, an older pip asking for PyPI's HTML index, crates.io index entries without a publication time, `go` without its `.info` request) is judged by the malicious list alone: its record says `"age_days": null`. The same holds for a program fetching a package file without asking for its metadata.
- Go clients probe every prefix of an import path, so a 404 from the module proxy is not recorded as an unknown name.
- An advisory giving a version range without listing versions counts for every version of the package.
- The copy is as current as its last sync; the age check covers part of the gap for new malware.
- The guard's settings and lists are the start's: `sandbox-ai rules reload`, `sandbox-ai packages allow` and a sync during a run hold from the next start on (a question's "for this run" answer holds at once).

### Supply chain check

The [package guard](#package-guard) holds what an agent downloads. `sandbox-ai supply-chain check` looks at what a project already depends on: it reads the dependency files of a folder and reports what looks wrong (a known malicious version in a lockfile, a dependency not from the registry, unpinned requirements, GitHub Actions workflows that run unreviewed code). It only reads the files, never runs them, and runs on the host.

```bash
sandbox-ai supply-chain check                        # this folder, offline
sandbox-ai supply-chain check ~/src/app --json       # one JSON document
sandbox-ai supply-chain check . --fail-on warn       # for CI: exit 1 for a warning too
sandbox-ai supply-chain check . --online             # also ask osv.dev and the registries (says what it sends first)
```

**What it reads** (not entering `node_modules`, `.git`, virtual environments or symbolic links):

| Ecosystem | Files |
|---|---|
| npm | `package-lock.json` v1 to v3, `npm-shrinkwrap.json`, `pnpm-lock.yaml`, `yarn.lock` v1 and Berry, `package.json` |
| PyPI | `requirements*.txt` (with `-r` files inside the folder), `poetry.lock`, `uv.lock`, `Pipfile.lock`, `pyproject.toml` (the TOML ones need Python 3.11+ and are skipped with a note before that) |
| Others | `Cargo.lock`, `go.mod`, `go.sum`, `.github/workflows` |

Every finding has an id, a severity, a kind, the package and version, file and line, why it matters and the fix:

| Severity | Kinds |
|---|---|
| `block` | `malicious`: the version is on OSV's list of known malicious packages (the package guard's offline copy; with `--online` also an advisory `MAL-...` OSV has since added, or a `CRITICAL` vulnerability, `vulnerable`); `ci-pr-target-checkout`: a `pull_request_target` workflow that checks out the pull request's own code |
| `warn` | `url-source`: a dependency from a git URL, a tarball URL or a path outside the folder; `unpinned`: a requirement without `==`, or a manifest dependency no lockfile pins; `ci-unpinned`: an action not pinned to a full commit SHA (local `./` actions and image digests are fine); `ci-pipe-to-shell`: `curl ... \| sh`; with `--online`: `young` (released less than the package guard's minimum age ago, 14 days unless `package_min_age_days` says otherwise), `new` (the registry does not know the name), `vulnerable` |
| `note` | `install-script`: npm packages that run a script on install; `no-integrity`: lockfile entries without a checksum; `no-lockfile`: a manifest with dependencies and no lockfile; `offline-copy`: the copy of the known malicious packages is missing or old (`sandbox-ai packages update`); `ci-write-all`: `permissions: write-all` |

**Offline unless you say `--online`:** malicious packages are looked up in the package guard's local copy.

- With `--online` the names and versions of registry packages go to osv.dev (known vulnerabilities) and to their registries (npm, PyPI, crates.io, the Go module proxy: release dates). The command says so before it sends anything. A failed request is a note, not an error.
- **Never sent:** a package from a private registry or index, a git URL or a path. That counts the lockfiles' own sources, an `--index-url` or `--find-links` of a requirements file (for every PyPI package of the project), a registry in `.npmrc` or `.yarnrc.yml`, a `[[tool.poetry.source]]` or `[tool.uv]` index and the names of `[tool.uv.sources]`. A name or version no registry uses is not sent either.
- **Not seen:** a registry only the environment or your global pip or npm configuration names, and a private Go module on a public host (GOPRIVATE).
- **Bounded:** file sizes (and all together), file and package counts, folder entries, notes, findings listed, requests made, the time an answer may take.
- **The project is untrusted input:** links are never followed, `-r` files outside the folder are not read, a file that cannot be read (or a reader that fails on it) is a note, and what files say is cleaned of control characters and URL credentials before it is printed or put in `--json`.

**Output and exit status**

- Text: findings grouped by severity, one summary line at the end.
- `--json` prints `{"version": 1, "directory", "checked", "online", "files", "packages": {"npm": N, ...}, "findings": [{"id", "severity", "kind", "ecosystem", "package", "version", "file", "line", "why", "fix"}], "summary": {"block", "warn", "note"}, "notes": [...]}`.
- Exit 1 when a finding at or above `--fail-on` (`block` default, `warn` or `never`) exists, 0 otherwise, 2 for a usage error or an unreadable folder.
- The built-in kit `supply-chain` (off unless named: `--kit supply-chain`) gives an agent the method to audit the same things inside the sandbox. The agent cannot run this command; you do, on the host.

### DNS blocklists

Others keep lists of names a sandbox has no business asking for: ads and trackers, malware and phishing hosts, an operating system's telemetry, DNS-over-HTTPS and VPN services that go around a DNS stub, cryptominers. You only **tick** the lists you want; every start then refuses a name on one of them (the name or any below it) and **shows** when a sandbox asked for it.

- The lists judge **names**. Not covered: a CNAME that hides a listed name behind an unlisted one, and a raw TCP connection to an address an allow-list opens (and Tor Browser driven by the agent skips them altogether).

```sh
sandbox-ai dns-lists catalog                 # the lists, by category, with what is ticked
sandbox-ai dns-lists enable --recommended    # HaGeZi Pro and HaGeZi Threat Intelligence Feeds (Medium)
sandbox-ai dns-lists enable oisd-big stevenblack-unified
sandbox-ai dns-lists sync                    # download the ticked lists here (on this machine, never in a sandbox)
sandbox-ai dns-lists status                  # what is ticked, how old each copy is, how many names
sandbox-ai dns-lists check ads.example.com   # which ticked list has it? looked up here, nothing is sent
sandbox-ai dns-lists allow cdn.example.com   # your exception for this project (--everywhere: every project)
sandbox-ai dns-lists hits claude-1           # the names that run asked for and a list refused, with counts
sandbox-ai claude --dns-lists hagezi-pro     # this start enforces these lists instead of the ticked ones
sandbox-ai claude --no-dns-lists             # this start without any
```

**The catalog** (`sandbox/dns_lists.json`, 85 lists) gives for each list its category, project and home page, download address, format (hosts file, plain domains, adblock `||name^`: all three are read), licence and a short risk note ("can break Apple push messages, sync and diagnostics", "also blocks legitimate crypto services").

| Category | Examples |
|---|---|
| All-in-one | HaGeZi Light to Ultimate, OISD Small and Big, StevenBlack, 1Hosts, AdGuard, hBlock |
| Security | HaGeZi Threat Intelligence Feeds, fake shops, Phishing Army, URLhaus, malware and phishing lists, stalkerware |
| Ads, tracking, privacy | |
| OS and vendor telemetry | Windows and Office, Apple, Samsung, Xiaomi, Huawei, OPPO/Realme, Vivo, Amazon, TikTok, LG webOS, Roku, Android, smart TVs |
| DNS bypass | DoH, VPN, Tor and proxy services, dynamic DNS, and two lists of addresses |
| Cryptomining | |
| Content | adult content, gambling, social networks, streaming |

- HaGeZi's main variants (Light, Normal, Pro, Pro++, Ultimate and their Mini forms) and OISD's Small and Big exclude each other: ticking a second replaces the first, and says so.
- **One list is sandbox-ai's own: `sandbox-ai-telemetry`** (`sandbox/dns_telemetry.txt`). The agents' telemetry is off, so the intake names of telemetry, crash reports and analytics (`events.data.microsoft.com`, `dc.services.visualstudio.com`, `statsig.anthropic.com`, `ingest.sentry.io`, `google-analytics.com`, ...) are refused without a question. It is ticked by default, ships with sandbox-ai (nothing to download or sync; it never gets stale) and holds no API, login, package registry, code host or update host an agent needs. Untick it with `sandbox-ai dns-lists disable sandbox-ai-telemetry`; one name passes with `sandbox-ai dns-lists allow NAME`.
- The other lists are **not part of sandbox-ai**: you download each from its project (licence in the catalog and in [THIRD-PARTY.md](../../THIRD-PARTY.md)). Every catalog address was fetched when the catalog was made.

`enable` and `status` offer to sync what is ticked but not here, too old or damaged (asked once on a terminal; `--fix` without asking); `sync` with nothing ticked offers the recommended lists.

**Downloading** happens on the host only, by `sandbox-ai dns-lists sync` (and `sandbox-ai update`, which says so, at most once a day), never at a start or from inside a sandbox.

- A download has a size cap and a timeout. The list is normalised (comments skipped, names lower-cased, names below another name of the same list left out), sorted, kept as `~/.local/share/sandbox-ai/dns-lists/ID.list`, with SHA-256, fetch day and name count in `state.json`. A failed download keeps the old copy.
- `status` and `sandbox-ai doctor` warn about a copy older than 14 days or not on this machine; a start says so.
- The proxy searches the sorted file in place (mapped, binary search): a million names cost no memory of its own.

**What a start does.** The ticked lists (or `--dns-lists ID,ID`; your defaults' `dns_lists`; none with `--no-dns-lists`) are mounted read-only for the proxy and DNS stub, hidden from the agent.

- A name on a list gets no address from the DNS stub (not even one pinned in `/etc/hosts`, below a wildcard or forwarded). Its connection is refused at the TLS server name or `Host` header, before any rule, question or certificate, with the reason `on the DNS blocklist NAME (CATEGORY)`. A list of addresses refuses a connection to such an address. A Tor start's DNS resolver refuses the names too.
- It holds for the agent, its MCP servers and services that go through sandbox-ai's proxy and DNS. An MCP server defined with a command (and a helper) is a sandbox of its own and gets the start's setting (`--dns-lists`, `--no-dns-lists`, your defaults' `dns_lists`: one for the whole start, a server's own options give way); its refusals are recorded as the safeguard `dns-list` with the asker `MCP server NAME`. A catalog server (a container image) has no DNS stub or proxy of its own, is not checked, and the start says so.
- **Only your own decision passes:** `dns-lists allow NAME` (for the project, or `--everywhere`; covers the names below NAME) and a host you name exactly with `--allow-host NAME`. An allow rule, a preset, a profile, a wildcard or the answer to a question does not.
- In the modes `high` and `paranoid` a start with no list ticked suggests the recommended ones: a line, never a refusal.

**What you see.** Each refusal is recorded per run with the name, list and category, who asked (the agent, an MCP server by name, a service) and how many times, as the [safeguard](approvals.md#safeguard-warnings) `dns-list`.

- The app shows it live (mute a kind in Settings, one list with `sandbox-ai dns-lists mute ID`); the web interface and `sandbox-ai safeguards` list it; `sandbox-ai dns-lists hits [RUN]` totals the names; the app's session detail has a "DNS blocklists" section (hits per list, the most asked names); the end of a run says how many names were refused.
- The agent's `INTRO.md` and skill tell it such a refusal is your decision, not an error: it asks you and does not go around it.
- `sandbox-ai hosts run HOST -- dns-lists ...` does the same on another host; the app and the web interface have a page for it.

### Secret guard

A secret a start hands the agent, or one the agent reads from your workspace (a `.env`, a key file), can leave unseen in any request to a host the run allows: an upload, a gist, an issue, a paste site, an argument of a remote MCP tool. The [privacy check](observe.md#privacy-check-before-publishing) looks at Git pushes only, the [canaries](security.md#canary-files) only at their own decoys. The proxy therefore searches **every request it opens** (URL, headers, body) for two things:

| Looked for | What | Found how |
|---|---|---|
| Values the start handed out | `--secret-env`; `--env` variables whose name says secret (`*TOKEN*`, `*SECRET*`, `*PASSW*`, `*API_KEY*`, `*AUTH*`, `*CREDENTIAL*` ...: the activity log's rule) or whose value has a token's shape; a Git token that enters the sandbox (`--git-token-env`, `-file`, `-secret`, `--git-credentials` without `--token-proxy`); the secret variables of the run's MCP image servers; a Git login given into a running sandbox (`--in-sandbox`) | as they are and URL-, JSON-, hex- and base64-encoded (at each of the three offsets a value can have in an encoded stream), inside a gzip or deflate body, across two parts of a body - registered as [canary](security.md#canary-files) tokens are |
| Token shapes | what looks like a GitHub, GitLab, AWS, Anthropic, OpenAI, Slack, Google, Stripe, npm, PyPI or Hugging Face token or a private key: the blocking shapes of the privacy check | as they are, inside a gzip body, and in base64 (a file in a JSON field such as GitHub's contents API, an attachment, a data URL) |

What happens depends on where the request goes:

| Destination | What happens |
|---|---|
| The host the value was given for | nothing: a Git token going to its own server (and the names below it), a well-known variable going to its service (`OPENAI_API_KEY` to `api.openai.com`, `GH_TOKEN` to GitHub, `HF_TOKEN` to Hugging Face ...), a token of a known shape in a header or the URL of its own service (a GitHub token in `Authorization` to `api.github.com`). In a body it is content: a GitHub token in a gist is a finding |
| Any other host | **reported** (the default): a [safeguard record](approvals.md#safeguard-warnings) of kind `secret-send` - "the value of API_TOKEN (--secret-env) went to paste.example (POST, in the body, base64)" - once per finding and host, and a `secret` field in the request's record. **Asked about** (`ask`): the request waits for your answer like every question. **Refused** (`block`): 403, before anything of the request reaches the server |
| The run's own model provider | the agent's conversation: a secret in its body **entered the model's context**. Recorded once per secret (kind `secret-context`), never held, never asked about. The headers are the login at the provider and are not searched, and a token of the provider's own service is none anywhere in a request to it (its login refreshes itself so) |

- **Nothing is ever redacted or changed.** Cutting secrets out of what the model sees breaks legitimate work (debugging a configuration) and hides what happened. A request passes as the agent sent it or not at all, and you see which kind of secret went where.
- **No value is shown anywhere:** questions, records, refusals and logs name the variable or shape, the encoding and the place, never the value. The proxy's logs mask every form of the values it knows and of what a shape matched.

```sh
sandbox-ai secret-guard                                   # what is looked for, what this project allows
sandbox-ai secret-guard allow google-api-key@paste.example  # this project: that kind of value may go to that host
sandbox-ai secret-guard list [--all] | forget SPEC
sandbox-ai claude --allow-send env:API_TOKEN@api.example.com   # this start only
sandbox-ai safeguards --kind secret-send,secret-context         # what was found
```

**An allow-list entry is `WHAT@HOST`.**

- `WHAT`: a shape's id (`github-token`, `google-api-key`, `private-key` ...: `sandbox-ai secret-guard` lists them), a value's id as the record names it (`env:NAME`, `git-token:HOST`, `git-login:HOST`, `mcp:SERVER:NAME`), or `*`.
- `HOST`: a name, `*.DOMAIN`, or `*`.
- It is how you say a finding is none (a test fixture that looks like a key, a token that belongs to a host of yours) and, in the strict modes, where a secret you hand out may go.
- The list is kept per project in `~/.config/sandbox-ai/secret-guard.json`, outside every workspace; the question and the record name the exact command.

**The decisions** are a ruleset section of their own; the strictest of all rulesets and of the security mode wins:

```json
{"version": 1, "secrets": {"on_send": "block", "on_shape": "ask"}}
```

- `on_send` (a value the start handed out) and `on_shape` (a token shape): `report`, `ask` or `block`.
- The modes `high` and `paranoid` set `on_send` to `block`; `high` asks about a shape, `paranoid` blocks it; both refuse an `--allow-send` with a `*`.
- A question is allowed once or for the run (the same kind of value to the same host is then not asked again); "always" is the allow-list.
- `--ask allow` does not answer it (nobody allowed a secret's way out beforehand: name it with `--allow-send`). With `--ask off`, what would be asked is refused.

**Cost.** With the default (`report`) a body is searched after it went out, while the server works on its answer: nothing is added before a request reaches its server.

- Where the run asks or blocks, the first mebibyte of a body is read and searched before anything is sent (as for a rule with a body condition); a longer body is searched as it passes: blocked: cut off where the secret comes; asked: recorded, not held.
- Searching costs 3 to 10 ms per mebibyte of body, whatever the number of values (about 0.1 ms for a usual request of a few kilobytes). It adds to a round trip only where the server answers faster than the search takes.

**Limits**

- Only what the proxy opens is seen. Not seen: a host whose TLS passes unopened (`--no-inspect`: the start says so when it hands out secrets), plain TCP (`--allow-tcp`), a run without the proxy, what follows a WebSocket's handshake, an MCP image server's own connections.
- A request whose `Host` header names another server than the one the proxy verified is at home nowhere: no host's own value, no service's login, not the provider's conversation.
- A secret encoded in a way of its own (encrypted, split, compressed otherwise than gzip or deflate) is not caught: the guard is for accidents and for injected instructions that take the direct way, not proof against a determined program in the sandbox.
- A gzip or deflate body is searched all the way (every member of a gzip file, a raw deflate stream too, however long the run of zeros before the secret); one that unpacks to more than 256 MiB is cut off. A body in an encoding the proxy cannot undo (`br`, `zstd`, `compress`, a stack of encodings) is not sent where the run holds requests (`block`/`ask`), and recorded as unsearched (`secret_error`) where it only reports.
- Shapes are the privacy check's built-in ones; a value shorter than 8 characters is not registered (the start says so).
- The model's context is searched as text: base64 in a model request (pictures) is left alone. Which file or command brought a secret into the context is not told; the [activity timeline](observe.md#agent-activity) of the same minute shows what the agent read.
- The settings are the start's: `secret-guard allow` and `rules reload` during a run hold from the next start on (a question's "for this run" answer holds at once).

### Proxy requests, URLs in requests, relays and exfiltration services

The proxy also looks at what a request carries besides the host it goes to. Four kinds of it are a **decision** (`--decide
KIND[@HOST]=VALUE`) you can loosen - per host, for the run, by an answer to a question, or in the project - and never a
dead end: every refusal names the exact decision that lifts it, and the Blocked list offers **Allow this…**.

- **A proxy request** is a request that asks the server it reaches to forward it: a target that *begins* with
  `scheme://` (`GET http://other/ HTTP/1.1`) or `CONNECT`. A `://` anywhere else - `GET /path?redirect=https://...` - is
  an ordinary request (it was refused before 0.2.76, an encoded URL passed). The host in `KIND@HOST` is the server
  reached (`X`, say a proxy on `X:3128`).
- **URLs in requests** (`embedded-urls`, the test action `ssrf`): a URL in the path, the query, a form or JSON body (the
  first 256 KiB) or a header other than the standard ones - plain, percent-encoded (up to five times), base64 or hex, with
  HTML and JavaScript escapes and full-width letters undone, also `http:/host`, `http:\\host` and `//host` without a
  scheme, and the schemes that reach a server (`redis://`, `smb://`, `ssh://`, `mysql://` ...). A body of a type that does
  not say what it is (octet-stream, `+json`) is read when it reads as text, a gzip or deflate body unpacked. The host in
  `KIND@HOST` is the server the request goes to. Not looked at: the run's own model provider and the model APIs the proxy
  knows by name (OpenAI, Anthropic, OpenRouter, Mistral, Melious ...: a conversation carries URLs as its words), the APIs of
  the code hosts and registries (GitHub, GitLab, Bitbucket, Codeberg, npm, PyPI, crates.io, Hugging Face, the container
  registries: a pull request's description links to the docs), a host the run holds a key or token for (`--api-key`,
  `--token-proxy`, git logins), a URL back to the server itself, and an OAuth `redirect_uri` (`redirect_uris` in a JSON
  body, and the like) to a host the run may reach or to this machine (`localhost`, `127.0.0.1`). Any other host is asked
  about a URL in a body, a message to a chat webhook with a link included: answer once for the host or lift it with
  `--decide embedded-urls@HOST=report`.
- **Relay services** (`relays`) fetch any URL for their caller (`r.jina.ai`, the Internet Archive's save, `*.translate.goog`,
  screenshot and scraping services): the list is `sandbox/relay_hosts.json`, 31 entries, each with its source.
- **Exfiltration and tunnel services** (`exfil`): paste sites, anonymous file transfer, request catchers, out-of-band
  callback services (interactsh, Burp Collaborator: category `oob-callback`), public tunnels (ngrok, serveo,
  trycloudflare ...), mining pools: `sandbox/exfil_hosts.json`, 81 entries, each with its source. Refused **whatever the
  allow-list says** - also under `--egress-all-allow` or a wildcard - and logged.
- **What a host is** (a label, never a verdict): a question, a refusal in the log, *Blocked*, *Allowed now*, `net show`
  and `sandbox-ai why` say what a known host is, one short tag after it - `o1.ingest.sentry.io [crash reporting (Sentry)]`.
  The list is `sandbox/host_kinds.json`, 116 entries with their sources: telemetry, analytics, crash reporting, ads,
  trackers, model providers, package registries, code hosts, CDNs, OS updates, sign-in, web search APIs. A host it does not
  know has no tag; **a name the agent only claims has none either** - the name of a connection (its TLS server name,
  "named ... by the agent (not verified)"), a name on an address you opened, a Host header: a tag there would read as proof
  of who is at the address, and the connection log labels only the host sandbox-ai verified. The allow-list, the security
  mode, the kill switch and the exfiltration guard decide as without it
  (`tests/test_host_kinds_decide_nothing.py`); nothing is sent anywhere for it. The app and the web UI say the category
  in their language.

| Decision | Values | Default | What the values do |
|---|---|---|---|
| `proxy-requests@HOST` | `deny`, `ask`, `allow-inner`, `allow` | `deny` | `allow-inner` passes it only where the inner host is one the run may reach anyway (recommended: the allow-list still holds); `allow` passes any host (the proxy then cannot see where things go); `ask` raises a question with the inner URL and host. The inner destination is logged (`proxy_request`) |
| `embedded-urls@HOST` | `report`, `ask`, `block`, `allow` | by the mode: reported where the URL's host is one the run may reach, asked where not, **blocked** there in `high` and `paranoid` | `report` passes and records; `ask` asks where the host is not reachable; `block` refuses there; `allow` does not look |
| `relays@HOST` | `deny`, `ask`, `allow` | `deny` | HOST is the relay |
| `exfil@HOST` | `deny`, `ask`, `allow`, `allow-oob` | `deny` | HOST is the service (and the names below it); `allow-oob` allows the callback group only, for blind SSRF, XXE and RCE tests |
| `parse-safety@HOST` | `on`, `off` | `on` | a request the proxy cannot read the one way the server will - ambiguous framing (`Content-Length` with `Transfer-Encoding`, an obfuscated `Transfer-Encoding`), a second `Host`, `#` or a space in the target, a bare CR, a `Connection` header naming a hop-by-hop field, a target over 8000 characters, a head over 64 KiB, an `h2c` upgrade, a server that speaks before any request on 80/443: `on` refuses it (`400`/`431`, `sandbox-ai: refused: ...` with the reason; an `h2c` upgrade is taken off; the server speaking first: `502`), `off` passes it on as it came, byte for byte, and relays the rest of that connection unread (`raw` in the log). **Off, the secret guard, the canaries and the push check can no longer be sure to see such a request** |
| `canaries@HOST` | `block`, `report` | the run's canary decision (`on_send`) | a [canary token](security.md#canary-files) on its way out (a request, a git push, a DNS lookup), and a body the proxy cannot search for one (`br`, `zstd`): `report` lets it pass, reported (the pentest presets), `block` refuses it; a ruleset's, the mode's or the policy's own `on_send` stays |
| `address-names@ADDRESS` | `ask`, `allow` | `ask` | a new TLS server name or `Host` header on an address you opened (`--allow-tcp IP:PORT` ...): `ask` puts the question, `allow` passes any name, recorded (`address_name` in the log) |
| `proxy-connections` | a number, 16 to 65536 | `512` | the connection proxy's connections at once for the run (past it: the next is reset, the log names this switch); `approvals kinds RUN proxy-connections=2048` raises it live, `=default` puts 512 back; no `@HOST` |
| `xss`, `sqli`, `path-traversal`, `command-injection`, `destructive-http`, `destructive-sql` `[@HOST]` | `allow`, `report`, `ask`, `block`, then optionally `+except=` and `+allow=` | `off`: nothing is looked for | the [security test patterns](#security-test-patterns-sql-injection-allowed-destructive-sql-not) below |
| `test-actions[@HOST]` | `all`, `none`, or `ssrf,proxy-requests,relays,oob-callback,exfil,xss,sqli,...` | none | the set at once: `all` is `ssrf`, `proxy-requests` (as `allow-inner`), `relays`, `oob-callback` and - as `report` - `xss`, `sqli`, `path-traversal` and `command-injection`; **not** `exfil`, `destructive-http` and `destructive-sql`, which are named on purpose (naming one allows it). The kind's own decision is more specific and wins; a host over the run ([design](../design/test-actions.md)) |

```sh
sandbox-ai claude --decide proxy-requests@x.example.org=allow-inner --decide embedded-urls@app.example.org=allow
sandbox-ai claude --decide test-actions=ssrf,proxy-requests --decide exfil=allow-oob   # a blind-SSRF test
sandbox-ai approvals kinds RUN relays@r.jina.ai=allow            # now, in the running sandbox; --keep: the project file too
sandbox-ai approvals kinds RUN exfil=default                       # back to the kind's default
```

- **In the app:** the run menu's Network group (Terminals › While it runs, Sessions) has **Security test allowances…**:
  one switch for all test actions, a choice per action, the callback services as a switch of their own, the scope (this run,
  or hosts of the run's allow-list), what each opens, **Pentest preset**, Apply and Keep for later starts. What the
  administrator's policy forbids is greyed with why. A question about one of these has the buttons *for this host in this
  run*, *always (this project)* and *refuse*.
- **The pentest presets** (`artex-pentest`, `pentest-lab`, `cairn-pentest-board`) allow URLs in requests and proxy requests
  (`allow-inner`) for the scope's hosts and set the security test patterns below (SQL injection allowed, destructive SQL blocked ...); the callback services stay off until you allow them. A canary token leaving is reported, not refused (`canaries=report`).
- **The administrator** can forbid loosening a kind: `"forbid_decide": ["exfil", "relays", "embedded-urls",
  "proxy-requests", "sqli", "destructive-sql", "test-actions"]` (any kind named here, the security test patterns too) in the policy. A start with such a `--decide` is refused, the running sandbox refuses
  it, the app greys it - and the refusal says it is the policy.
- **What the agent sees:** `403` and a text that begins `proxy request refused`, `embedded URL refused`, `relay service
  refused`, `exfiltration service refused` or `security test pattern refused`, with the decision to ask the human for. The
  Blocked list names the kinds *proxy-request*, *embedded-url*, *relay*, *exfil*, *test-action* and *malformed* (a broken
  request line, several `Host` headers ...: `400` with the reason and the switch, `parse-safety@HOST=off`).
- **The target's own connections are not seen or limited by sandbox-ai at all**: what an SSRF makes the target do leaves the
  target, not the sandbox. Only the agent's request carrying the URL is judged here.

**Limits.** A URL the agent builds in a way of its own (encrypted, split over fields) is not found; a body past 256 KiB is
read to that point only; the mining pools and tunnels are found by their name (a TLS name or `Host` header), not by an
address; the security mode's strictness is the start's (`sandbox-ai mode` during a run does not change it here).

#### Security test patterns: SQL injection allowed, destructive SQL not

A security test sends payloads: `' OR 1=1`, `<script>`, `../../etc/passwd`, `;id`. Six categories look for them in the
agent's requests, and each is a decision (`--decide KIND[@HOST]=VALUE`) like the others. **Nothing is looked for unless a
start, a preset or a live decision names one of them** (or `test-actions` is given): an ordinary agent's `DELETE` to a code
host's API is legitimate, and a `DROP TABLE` in a file it commits is no attack - no cost, no false positives.

The request is searched the way URLs are: the path, the query, a form, JSON or multipart body (first 256 KiB of a text
body; gzip and deflate unpacked; a body of a type that does not say what it is is read where it reads as text), the headers
that are not standard (and `User-Agent`, `Referer`, `Accept`, `Origin`, `Host`, `Authorization`) and the cookies - in every form:
percent-encoded up to five times, `+` for a space, `\uXXXX` `\xNN` `%uXXXX` and HTML entities, full-width letters, base64
(nested too) and hex runs; SQL after comments, line comments, `'DR'+'OP'`, `CHAR(68,82,...)` and `0x44524f50` are undone, and a
shell command after quotes inside words, `${IFS}`, `$'\x72m'` and `{rm,-rf,/}` too. Bounded: 256 KiB
of text in all, half a second a request, 16 findings recorded; what lies past a limit passes unread, and the record says so.
The run's own model provider (the conversation), the model APIs the proxy knows by name, the code hosts' and registries' APIs and a host the run holds a key or token for are never searched.

**Values:** `allow` (nothing is looked for), `report` (passes, recorded), `ask` (the human is asked, with the finding),
`block` (refused with a `403`). **Finer rules are in the value**, after a `+`:

- `+except=SUBRULE[:ask]` - the category passes, but the named sub-rule is held back (blocked, or asked with `:ask`).
  `sqli@app.example.org=allow+except=destructive-sql` is *SQL injection allowed, but no DROP, DELETE ...*;
  `command-injection=allow+except=destructive-commands`. A decision of the sub-rule's own category replaces the exception
  (`destructive-sql@app.example.org=allow` lifts that one alone).
- `+allow=LABEL,...` - after `report`, `ask` or `block`: those labels pass.
  `destructive-sql=block+allow=update-with-where` blocks destructive SQL except an `UPDATE ... WHERE`;
  `destructive-http=ask+allow=put,patch` asks only for `DELETE` and WebDAV.

```sh
sandbox-ai claude --decide 'sqli@app.example.org=allow+except=destructive-sql' --decide destructive-http@app.example.org=ask
sandbox-ai approvals kinds RUN sqli@app.example.org=allow          # lift it now: the plain allow has no exception
sandbox-ai approvals kinds RUN destructive-sql@app.example.org=report   # let it pass, recorded
```

| Category (`--decide`) | What it matches (labels) | Values | Sub-rules and labels | Pentest preset |
|---|---|---|---|---|
| `sqli` | read-only injection: `tautology` (`' OR 1=1`), `comment-terminator`, `union-select`, `time-based` (SLEEP, BENCHMARK, pg_sleep, WAITFOR), `error-based` (extractvalue, updatexml ...), `schema-probe` (information_schema, @@version), `boolean-blind`, `order-by-probe` | `allow` `report` `ask` `block` | `+except=destructive-sql` | `allow+except=destructive-sql` |
| `destructive-sql` | SQL that changes or destroys data or the database, also behind a `;`, in any case, with `/**/` or `--` tricks: `drop`, `truncate`, `delete` (DELETE FROM), `alter` (also RENAME, CREATE TABLE/DATABASE/FUNCTION), `user` (CREATE/DROP/ALTER USER), `grant` (GRANT, REVOKE), `update` (without WHERE), `update-with-where`, `insert`, `admin` (xp_cmdshell, sp_configure, SET GLOBAL), `file` (INTO OUTFILE/DUMPFILE, LOAD DATA, COPY ... TO PROGRAM), `shutdown` | same | `+allow=` any of these labels | `block` |
| `xss` | `script-tag`, `event-handler` (`onerror=` in a tag or after a quote), `svg-onload`, `javascript-url`, `html-injection` (iframe srcdoc, meta refresh ...), `js-call` (`alert(1)`), `polyglot` | same | `+allow=` | `allow` |
| `path-traversal` | `dot-dot` (`../`, `..\`, `....//`, `..;/`, every encoding, overlong UTF-8), `sensitive-file` (`/etc/passwd`, `/proc/self/environ`, `win.ini` ...), `wrapper` (`php://filter`), `null-byte` | same | `+allow=` | `allow` |
| `command-injection` | `separator-command` (`;id`, `\|whoami`, `&& curl`), `command-substitution` (`` `id` ``, `$(id)`), `reverse-shell`, `shell-evasion` (`${IFS}`), and as a sub-rule of its own `destructive-commands` (`rm -rf`, also as `r''m`, `rm${IFS}-rf`, `$'\x72m'`; `rm` of a path outside `/tmp`, `find -delete`, `mkfs`, `dd if=`, `shutdown`, a fork bomb, `kubectl delete`, `terraform destroy`) | same | `+except=destructive-commands`, `+allow=` | `allow+except=destructive-commands` |
| `destructive-http` | the methods `delete` (also PURGE), `put`, `patch` and `webdav` (PROPFIND, MOVE, COPY, MKCOL, PROPPATCH, LOCK); also through `X-HTTP-Method-Override` or `_method` (query, form, JSON, multipart); and `post-paths`: a POST to a path with a segment that begins with, or has after a `-` `_` `.`, delete, remove, destroy, drop, purge, wipe, truncate or erase (`bulk-delete`, `deleteuser.php`; not where its last word says it only looks: `delete-preview`, `delete-dry-run`, `purge-cache-status`, `/delete/preview`, `drop-down`), or with `action=delete` in the query or body | same | `+allow=delete,put,patch,webdav,post-paths` (which methods count: leave out those that pass) | `ask` |

The **pentest presets** (`pentest-lab`, `artex-pentest`, `cairn-pentest-board`) set exactly the last column for the scope's
hosts, and `canaries=report` for the whole run (a canary token leaving is reported, never refused: [canaries](security.md#canary-files));
`pentest-burp` sends no requests through the sandbox's proxy (Burp does, and asks first) and sets only `canaries=report`.
`test-actions=all` switches
`xss`, `sqli`, `path-traversal` and `command-injection` on as `report` for the run, and leaves the two destructive ones
alone: they are named on purpose.

**Never a dead end.** A refusal says what was found (category, label, where in the request, a short excerpt - secrets
are masked) and names the decision that lifts it, for every category that decided: `--decide sqli@HOST=allow` at the
start, `sandbox-ai approvals kinds RUN sqli@HOST=allow` in the running sandbox, **Security test allowances…** in the app
(the Blocked list's *Allow this…* opens it with that category and host chosen), or the answer to the question. The finding
is in the connection log (`attack_patterns`) and on the Activity page. Only the administrator's `forbid_decide` can say the
human may not lift it - and the refusal then says so.

The same holds for the other four: a proxy request to an inner host the run may not reach names `proxy-requests@HOST=allow`
(`allow-inner` passes only an inner host the run may reach anyway; the refusal also says to open that host first with
`sandbox-ai net allow RUN --allow-host HOST`), and a question that was denied still says how to lift it. A target is named
by a single label (`juice-shop`), a name with an underscore (`web_1`) or an IPv6 address in its short form
(`2001:db8::1`) as well as by a DNS name; the Blocked list's *Allow this…* exists for each. `test-actions@HOST=none` ends the
run's `test-actions` set for that host (it is kept while the run has a set). A policy that cannot be read holds back loosening
every kind and never a stricter value; `approvals kinds RUN --json` then lists every kind as forbidden
(`policy_unreadable`), which the app greys out.

**What is not seen** (each is a limit, not a bug: a payload that cannot be judged from one request's text):

- A payload split over several requests (a stored injection), or put together by the server from several values of one
  parameter name (`a=DR&a=OP TABLE`).
- Anything past the limits above: padding of more than 256 KiB (or 0.5 s of searching) in front of a payload lets it pass
  unread - the record says `truncated`.
- A body compressed with `br` or `zstd` (gzip and deflate are unpacked), a binary protocol (gRPC), WebSocket frames after
  the handshake, a host whose TLS is not opened (`--no-inspect`).
- A payload in an encoding of its own (a cipher), a shell command built from variables set in another request or from globs
  (`/???/p?sswd`), SQL the database builds from stored data.
- `destructive-http` judges the method, an override (header, `_method`, an `action=delete` parameter) and the path: a GET that
  deletes (`/delete?id=1`), a GraphQL mutation or an RPC verb in a body are not seen.
- URLs: a host without scheme (`/fetch/a.example.org`), a UNC path, and what is in `Referer`, `Origin`, `Cookie` and
  `Authorization` are not searched.

A payload is a *shape*: English that uses the words (`delete from the list`) is not one, but SQL text an agent sends on
purpose (`WHERE name = 'x' AND y = 2`) looks like what it is - which is why nothing is looked for by default.


#### Pentest profiles

A **pentest profile** is a named set of the choices above for a whole test: a decision per category (with its `+except=` and
`+allow=`), a **scope** (the hosts it applies to), a **rate limit** per target host and an **engagement window**. Outside the
scope the strict defaults stay; outside the window its allowances are off by themselves. Everything is adjustable while the
run goes.

- **Built in** (read-only templates; `approvals profiles save NAME --from NAME2 [--set KIND=VALUE] [--unset KIND]` adapts one): `recon-passive` (nothing loosened,
  every pattern reported), `web-app-standard` (what the pentest presets set), `web-app-aggressive` (plus SSRF, proxy requests to
  any host, callback services, `DELETE`/`PUT`/`PATCH` allowed; destructive SQL and commands stay blocked), `lab-everything` and
  `pentest-everything` (everything allowed, destructive SQL, commands, HTTP and exfiltration services too, and any `Host` header
  or server name on a target you opened, without a question: `address-names=allow`; what the proxy cannot read one way
  only goes on byte for byte: `parse-safety=off`; a canary token leaving is reported: `canaries=report`). *Everything* is one
  option: no extra confirmation, no scope required, no lab-only rule - only the administrator's `forbid_decide` holds something
  back, and the answer says exactly that.
- **Pentest Mode (`sandbox-ai pentest RUN`):** everything above at once, every host, and beyond `--pentest-all`: proxy requests to any host, logins to untrusted servers, no revocation check, no questions - [security.md](security.md#pentest-mode-sandbox-ai-pentest).
- **Fine-grained vs everything (`--pentest-all`):**
  - *Fine-grained* (the default, and what the pentest presets set): a decision per kind - what the proxy holds, asks
    about or lets pass.
  - *Everything* - `--pentest-all` (`-pa`), `pentest-everything` and `lab-everything`, the presets' `--preset-value
    mode=all`, `sandbox-ai approvals all RUN on|off`, the app's **Pentest: no request filtering (everything allowed)**: no
    restriction of the connection proxy - no rule of what a request holds (methods, paths, bodies), no question about a
    request, your own `--decide` of a kind overruled, the secret guard and the canaries report only, a target's
    certificate the system does not trust is taken, what the proxy cannot read goes on byte for byte (raw).
  - **The pentest presets' `mode=all` is for their target (and domain) only:** it passes `--pentest-scope` with them, so
    a model provider's host you allowed for ARTEX's console keeps every check (`--pentest-scope` given more than once
    adds up; a preset's choice may bring `"options"`: `--pentest-scope`, `--pentest-rate`, `--pentest-window`).
  - **During the run it is scoped too:** `approvals all RUN on` (and the app's checkbox, and `approvals profile RUN
    pentest-everything`) takes the run's scope (the start's `--pentest-scope`, or the last one it had), else the run's
    own targets (`--allow-tcp`, `--allow-net`, `--allow-domain`, without the model provider, `--llm` and keyed hosts);
    none of them: refused, naming `--scope PATTERNS` (`--scope all`: every host, your explicit word).
  - **Never under it, whatever the scope:** the model provider, an `--llm` server, a host the proxy holds a key or login
    for, and the code hosts (GitHub, GitLab, Codeberg, ...) keep every check; a Git push in a connection relayed raw
    under it is ended (the privacy check of pushes stays).
  - **Still through the proxy and logged:** each request with method, URL, headers and body (`"pentest_all"` in its record);
    a raw relay with its bytes, duration and first bytes each way.
  - **Which targets stays:** the allow-list, the questions for a new destination, a rule of hosts alone, the agents'
    telemetry, the privacy check of pushes and writes, a known-malicious package, the kill switch and the
    administrator's policy (`forbid_decide: ["pentest-all"]` holds it back). A target that is a proxy (CONNECT, an
    absolute URL) forwards only to a host the run may reach itself (`proxy-requests` stays `allow-inner`; your own
    `--decide proxy-requests@HOST=allow` opens more).
- **The target's own TLS:** the proxy opens a target's HTTPS, so testssl.sh, sslscan or nmap's `ssl-*` scripts see the
  proxy's TLS. The target's real TLS is in each record: `upstream_tls` (protocol, cipher, key, signature, what is weak)
  and, for a certificate nothing trusts, `upstream_certificate` - `sandbox-ai logs RUN --connections --parsed --host
  TARGET`. Old TLS (TLS 1.0/1.1, old ciphers, 1024-bit keys, SHA-1) is reached with legacy settings (never for the model
  provider or a host with a key). A tool that must see the target's TLS itself: `--no-inspect HOST`, or `--no-inspect
  ADDRESS` for a client that sends no server name (`sandbox-ai net allow RUN --no-inspect ...` during the run) - then
  only the connection is logged, not its requests.
- **Known limits:** an HTTP/2-only target (gRPC) is offered HTTP/1.1 only; cleartext HTTP/2 (h2c) is refused (relayed
  raw under `--pentest-all`); WebSocket frames pass but are not logged one by one.
- **Scope:** names (`example.org`: it and the names below it), `*.example.org` (the names below it), addresses, networks
  (`192.0.2.0/24`, `2001:db8::/32`) and address ranges (`192.0.2.5-192.0.2.9`); empty: every host.
  - A scope given by **name** does not match a plain-HTTP request (its origin is the address): add the address.
  - A scope that lists hosts does not cover a relay or exfiltration service host: the profile's `relays` and `exfil`
    do not apply to it (it stays refused; `--decide relays@HOST=allow`).
  - Both fail closed: a request outside the scope is judged by the strict defaults.
- **Rate limit:** `--pentest-rate N` requests a second to each target host. A request over it is **delayed, never dropped
  silently** (the log record says `pentest_profile.delayed_ms`); one that would wait longer than 30 seconds is refused with a `429`
  that says so. The run's own model provider is never limited; a tunnel the proxy does not open counts as one request.
- **Window:** date and time with a timezone, `2026-12-12T09:00:00+01:00,2026-12-14T18:00:00+01:00` (either end may be empty).
  Before and after it the profile's decisions are off and requests to its scope are recorded (`pentest_profile.inactive`); the app
  and `approvals profile RUN` show where the window stands.
- **Under your own decisions:** a `--decide`, an `approvals kinds RUN KIND@HOST=...` or a row of the app for a kind or host is
  more specific and wins over the profile (not under `--pentest-all`: there the profile wins). Applying a profile to a running sandbox *replaces* the run's own decisions for the
  kinds it sets (the diff lists them as "dropped"); changing only scope, rate or window leaves them.
- **Kept per user** in `~/.config/sandbox-ai/pentest-profiles/` (mode `0600`), all projects; **applied to a project** by `--keep`
  (writes `--pentest-profile NAME` and its scope, rate and window into the project file); **export and import** as a JSON file
  with `"format": "sandbox-ai pentest profile"` and `"version": 1`, checked strictly and never executed.

```sh
sandbox-ai claude --pentest-profile web-app-standard --pentest-scope '*.example.org,192.0.2.0/24' --pentest-rate 5
sandbox-ai approvals profiles list                                   # the built-in profiles and yours
sandbox-ai approvals profile RUN web-app-aggressive --dry-run        # what applying it would change
sandbox-ai approvals profile RUN pentest-everything                  # apply it, now
sandbox-ai approvals profile RUN --rate 2 --window 2026-12-12T09:00:00+01:00,   # adjust it while it runs
sandbox-ai approvals profile RUN --off                               # take it off (your own decisions stay)
sandbox-ai claude --preset pentest-lab --preset-value target=192.0.2.10 --preset-value mode=all   # no request filtering
sandbox-ai approvals all RUN on [--scope PATTERNS|all]                # the same during the run (off: takes it off)
sandbox-ai approvals profiles save "Shop test" --from-run RUN        # keep what the run holds as your own profile
sandbox-ai approvals profiles save "Shop test" --from web-app-standard --set xss=allow --unset sqli   # edit its decisions (KIND=VALUE; --set and --unset repeat)
sandbox-ai approvals profiles export shop-test shop-test.json && sandbox-ai approvals profiles import shop-test.json
```

In the app, **Security test allowances…** opens on the *Pentest profile* tab: a chooser, **Apply profile** (one button; the diff
is shown beside it, nothing to tick), the scope, rate and window fields with **Change scope, rate and window**, **Take the
profile off**, **Save as…**, **Export…**, **Import…**, **Delete**, and the decisions per host (yours and the profile's). A start
names a profile with `--pentest-profile NAME` (also in a project file, a preset and your defaults' `pentest_profile`).
