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
| `--allow-tcp NAME:PORT` (start, `net allow`, project file, preset) | that port (each such option adds one) | public, private, ULA, CGNAT |
| `--allow-host NAME` given by you (start options, project file, `net allow`) | 443 (HTTPS, named only: the proxy still checks the TLS name) | public, private, ULA, CGNAT |
| any other pinned name open on 443: a host set's, the provider's, an approved lookup's, one below a wildcard | 443 | public only |

Never, whatever the name: loopback, link-local (the clouds' metadata services among them, also 100.100.100.200,
fd00:ec2::254), multicast, reserved, NAT64, IPv4-mapped, the sandbox's own addresses, networks and gateways
(config.json `follow.own`: `--subnet`/`--subnet6`; `/proc` of the supervisor: its interfaces, route gateways), what
the kill switch cuts, what the administrator's `allow_within` leaves out. At most 64 addresses per name, 2048 address
and port pairs per run.

"Given by you" is decided by the launcher (`follow_config`): a name of the start's tokens or the project file, never a
wildcard, never one another option implies (`implied_allows`: a Git login's, an API key's), never one approved
"always" from an agent's question (approved hosts are agent-requested). A preset's options count as yours: you chose
the preset.

## 2. Where the addresses come from (proofs)

| Proof | When | How promptly |
|---|---|---|
| `pinned` | the start resolves the name (all A and AAAA records) and pins it in `/etc/hosts`; `net allow` likewise | before the agent runs |
| `stub` | the sandbox's DNS stub forwards a lookup of the name (`net allow --dns`) | the addresses are in the nft sets before the answer goes back (`NameFollow.learn` in `dns_logger.forwarded`) |
| `resolver` | the agent connects to an address no allowed name explains (its own resolver, DoH, a cached answer): the SYN gate's question first asks this computer's resolver for the names that could own it (hinted by the stub first, then names near the address, then explicit names; 32 at most, 8 lookups at once, 2 s) | the connection's SYN is held meanwhile; on a match it opens and the client's retransmitted SYN passes |

A pinned name the stub answers is also looked up on this computer at most once a minute (`FOLLOW_REFRESH`), so a
CDN's rotation is followed without the agent's own resolver.

## 3. What stays

- The allow-list for everything unnamed; the SYN gate's question for an address no allowed name points to.
- DNS rebinding: a name you did not give follows to public addresses only.
- `ask` still asks about every address; `verified` is the 0.2.83 behaviour.
- `paranoid` follows nothing (a DNS answer is weaker than the certificate paranoid wants); a mode made stricter during
  the run drops what followed (the start's pins remain as the mode leaves them).
- A "deny for this run" of an address beats following.
- Dial first applies to followed addresses as to any `--allow-tcp` pair (they are in the same set).
- Audit: `dns.jsonl` records each opening (`{"host", "followed", "proof", "ports", "follow_refused"}`); `net show`
  lists *Names that follow their addresses*; the start says `--allow-tcp NAME:PORT → addresses, followed`.

## 4. Taking it back

`net revoke --allow-tcp NAME:PORT` closes the pinned addresses on that port and what the name followed to there;
`net revoke --allow-host NAME` stops the name following on 443. A name taken out of `/etc/hosts` stops following
(`NameFollow.watch` prunes within a second).

## 5. For the UDP relay

`NameFollow.udp` ({name: ports}, config.json `follow.udp`), `NameFollow.addresses(name)` and `listeners`
(`callable(name, added, removed)`) give the UDP relay (feature/udp-relay, `--allow-udp NAME:PORT`) the same addresses
without a second mechanism.

## 6. What CI and a live run must prove

The real nft sets on Linux and in the podman machine (macOS); the launcher's lookup watch answering `resolver`
lookups; a real CDN name followed across a rotation; the web interface's version gate for the value `follow` on an
older host.
