# Design: an allowed name follows its addresses

Status: built on branch feature/name-follows-ips (from work/0.2.84). The user's request (2026-12-19): "wir müssen die
freigaben so umbauen, dass wir im normalfalls wenn ein HOSTNAME / DNS name freigegeben worden ist die nächste/andere
IP auf die er zeigt automatisch erlaubt wird. warum? weil viele hosts mehrere ips haben und wir uns sonst die finger
wund freigeben".

It builds on [address-by-name.md](address-by-name.md) (`verified`: an address passes once the connection proves the
name, HTTPS on 443 only). `follow` is the new default of `address_by_name` (`follow` | `verified` | `ask`).

## 1. What follows, and where

| Name | Ports it follows on | Addresses it may open |
|---|---|---|
| `--allow-tcp NAME:PORT` (start, `net allow`, project file, preset) | that port (each such option adds one) | public, private (`FOLLOW_PRIVATE`: 10/8, 172.16/12, 192.168/16, CGNAT 100.64/10, ULA fc00::/7) |
| `--allow-host NAME` given by you (start options, project file, `net allow`) | 443 (HTTPS, named only: the proxy still checks the TLS name) | public, private (as above) |
| any other pinned name open on 443: a host set's, the provider's, an approved lookup's, one below a wildcard | 443 | public only |

Public is `is_global` and none of `FOLLOW_NEVER`. Never, whatever the name: loopback, link-local (the clouds' metadata
services among them, also 100.100.100.200, fd00:ec2::254), multicast, reserved, NAT64, IPv4-mapped, 6to4 (2002::/16)
and Teredo (2001::/32) - both carry any IPv4 address, 2002:a9fe:a9fe:: is the metadata service -, site-local
(fec0::/10), 0/8, the documentation ranges (192.0.2/24, 198.51.100/24, 203.0.113/24, 2001:db8::/32, 3fff::/20),
anything neither public nor private (198.18/15 ...), the sandbox's own addresses, networks and gateways (config.json
`follow.own`: `--subnet`/`--subnet6`; `/proc` of the supervisor: its interfaces, route gateways; the start and `net
allow` check the same: `own_networks`, `run_own` - this computer's `/proc`, which pasta copies), what the kill switch
cuts, what the administrator's `allow_within` leaves out.

Bounded (review L2): at most 64 addresses per name (`FOLLOW_PER_NAME`); 2048 address and port pairs per run for the
names you gave (`FOLLOW_TARGETS`), a share of 512 of its own for every other name (`FOLLOW_TARGETS_OTHER`: names below a
wildcard, which the agent can multiply, never use up yours); what fits of a batch opens. An address no answer (stub,
this host's resolver) gave its name for `FOLLOW_KEEP` (30 min) is closed (`NameFollow.expire`, from the watch); pins
never expire.

"Given by you" is decided by the launcher (`follow_config`): a name of the start's tokens or the project file, never a
wildcard, never one another option implies (`implied_allows`: a Git login's, an API key's), never one approved
"always" from an agent's question (approved hosts are agent-requested). A preset's options count as yours: you chose
the preset.

## 2. Where the addresses come from (proofs)

| Proof | When | How promptly |
|---|---|---|
| `pinned` | the start resolves the name (all A and AAAA records) and pins it in `/etc/hosts`; `net allow` likewise | before the agent runs |
| `stub` | the sandbox's DNS stub forwards a lookup of the name (`net allow --dns`) | the addresses are in the nft sets before the answer goes back (`NameFollow.learn` in `dns_logger.forwarded`) |
| `resolver` | the agent connects to an address no allowed name explains (its own resolver, DoH, a cached answer): the SYN gate's question first asks this computer's resolver for the names that could own it (hinted by the stub first, then names near the address, then explicit names; 32 at most, 8 lookups at once, 2 s). A connection that names its server (TLS SNI, Host) is checked against that name alone: another name at an address a followed name points to is asked about (review 2026-12-20, F3: any name passed there) | the connection's SYN is held meanwhile; on a match it opens and the client's retransmitted SYN passes |

A pinned name the stub answers is also looked up on this computer at most once a minute (`FOLLOW_REFRESH`), so a
CDN's rotation is followed without the agent's own resolver.

## 3. What stays

- The allow-list for everything unnamed; the SYN gate's question for an address no allowed name points to.
- DNS rebinding: a name you did not give follows to public addresses only.
- `ask` still asks about every address; `verified` is the 0.2.83 behaviour.
- `paranoid` follows nothing (a DNS answer is weaker than the certificate paranoid wants); a mode made stricter during
  the run drops what followed (the start's pins remain as the mode leaves them).
- A "deny for this run" (and "block always") of an address and port beats following (review M1): `NameFollow.learn`
  skips a pair the broker denied or the SYN gate refuses (`denies`), the followed pairs never hold a refused one
  (`with_followed`, `allow_followed`), `set_refused` takes one back at once and the watch closes what was denied after
  the name followed there (`drop_denied`). The chain order (`gate` before `refused`) stays: an explicit `net allow` of
  a pair still wins over an earlier deny.
- Dial first applies to followed addresses as to any `--allow-tcp` pair (they are in the same set).
- Audit: `dns.jsonl` records each opening (`{"host", "followed", "proof", "ports", "follow_refused"}`); `net show`
  lists *Names that follow their addresses*; the start says `--allow-tcp NAME:PORT → addresses, followed`.

## 4. Taking it back

`net revoke --allow-tcp NAME:PORT` closes the pinned addresses on that port and what the name followed to there;
`net revoke --allow-host NAME` stops the name following on 443 alone - its `--allow-tcp` ports stay (review L5) - and
holds whatever `/etc/hosts` and the start's sets still say (`NameFollow.revoked`, review L4); a name with neither an
`--allow-host` (config.json `follow.hosts`) nor an `--allow-tcp` port left is no longer yours. A name taken out of
`/etc/hosts` stops following (`NameFollow.watch` prunes within a second). (The CLI refuses `net revoke --allow-host`
for a name the start gave - "was not allowed during this run"; the supervisor's side holds for every revoke.)

## 5. For the UDP relay

`NameFollow.udp` ({name: ports}, config.json `follow.udp`), `NameFollow.addresses(name)` and `listeners`
(`callable(name, added, removed)`) give the UDP relay (feature/udp-relay, `--allow-udp NAME:PORT`) the same addresses
without a second mechanism.

## 6. What CI and a live run must prove

The real nft sets on Linux and in the podman machine (macOS); the launcher's lookup watch answering `resolver`
lookups; a real CDN name followed across a rotation; the web interface's version gate for the value `follow` on an
older host.
