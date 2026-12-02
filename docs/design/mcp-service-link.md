# Design: an MCP server reaches one port of one service of its start (--mcp-service)

Status: built for 0.2.21 (branch feature/frida-emulator); 0.2.25: a linked server reaches the link and its released
targets only, the link is allowed in the mode high (docs/design/mcp-targets.md). First user: the frida MCP server
against the Android emulator service (preset android-debugging).

## Problem

A service (`--service`) runs in the agent's Podman pod: it shares the sandbox's network namespace, the agent reaches
it at `localhost:PORT`. An MCP image server runs per connection in a container of its own (`podman run`,
`--network=none` or pasta without the host's loopback, its egress rules loaded first: mcp_egress.py). The two never
meet. So the signed server `mcp:frida`, which talks to exactly one adb server (`FRIDA_ADB_SERVER=HOST:PORT`), cannot
reach the emulator sandbox-ai starts beside the agent; only a device with an address in your network.

Joining the server to the pod's network namespace would give it the agent's ports, every service, the connection
proxy and the run's network: far too much. A port published on the host would give it to everything on the host.

## The option

    --mcp-service NAME:VAR=SERVICE:PORT        e.g. frida:FRIDA_ADB_SERVER=android-emulator:5039

Named as `--mcp-env NAME:VAR=VALUE` and `--mcp-mount NAME:TARGET=HOST`: the server NAME of this start (`--mcp NAME`)
gets the variable VAR = `127.0.0.1:PORT`, and at that address of its own container the port PORT of the service
SERVICE of the same start. One link per server; PORT must be one of the service's ports (`port=`, or its template's).
Generic: any image server, any service; the variable tells the server where it is.

## How it works

1. The start checks the link (mcp.start_links, agent_sandbox.check_mcp_services, after the services): the server is
   one of the start's image servers (not a command server, helper or team board; its Podman form), the service and
   its port are the start's, the mode is not paranoid, the server is not behind a VPN, the variable is a
   plain one (no code variable, nothing a secret's name, not one sandbox-ai sets).
2. The variable is the human's where the human set it: a start's `--mcp-env NAME:VAR=...` or the definition's own
   value (`mcp add/set --env VAR=...`, `VAR@SECRET`, a required `VAR`) wins; the link is then not made (said).
3. The server runs in an instance of this run alone, `NAME.HASH` (HASH of its definition with the link and the run),
   recorded with `linked_run` and stopped when the run ends (mcp.stop_linked) - never shared with another start, so
   one start's service is never reached from another start's agent.
4. Each connection goes through mcp_egress.py's guard (also for a server without network): created, initialised,
   its egress rules loaded where it has network, then the link opened, then started. The link:
   - the service's container is found by its labels (`sandbox-ai.run=RUN`, `sandbox-ai.service=SERVICE`), exactly
     one, running; its PID 1 and ID from `podman container inspect`;
   - a forwarder (mcp_link.py, `podman unshare`: it is root in rootless Podman's user namespace, nothing more)
     binds `127.0.0.1:PORT` in the connection container's network namespace, then moves itself into the service's
     network namespace (`/proc/PID/ns/net`) and stays there; it says "ready" and only then the server starts;
   - for each TCP connection it checks that the service still runs (a pidfd of its PID 1) and that every socket
     listening on PORT for 127.0.0.1 is held by a process of the service's container (`/proc/net/tcp` of that
     namespace, the fds of the container's process tree); only then it connects to `127.0.0.1:PORT` there and copies
     bytes both ways. At most 16 connections at once. It ends with the connection (its stdin closes) or the service.
5. Its network for that start (mcp.linked_network): the link and what you released for it, never more -
   egress-all, allowlist and lan become `targets` with its own --allow-tcp, --allow-private and --allow-host (an
   allowlist's hosts are no target you released); targets and offline stay as they are. In the mode high it has no
   network of its own: the link alone. The start says so; the server's definition, and its network at other starts,
   stay as they are.
6. Tool rules (the gateway), the relay, the records and the taint are unchanged; what its rules refuse is logged
   (egress-refused.jsonl, sandbox-ai logs) as for every server.

## What a linked server reaches

- Can: TCP to `127.0.0.1:PORT` of its own container, which is the service's PORT, and nothing more of the run;
  beside it only the targets you released for it (network targets for that start; the mode high: none at all).
- Cannot: the agent's ports, other ports or services, the connection proxy, the run's DNS, the host, another start's
  services, the pod's network. No packet of the link leaves a network interface: it goes loopback to loopback through
  the forwarder, so neither through a VPN tunnel nor around it.

## Refusals

- the server is not one of the start's (`--mcp`), is a command server, a helper, a team's board, runs under
  Bubblewrap only, or has two links;
- the server is reached at its endpoint (Burp's host mode, an endpoint entry such as x64dbg in your Windows VM): no
  container of it runs here, so there is nothing to link; the relay reaches exactly that address and port;
- the service is not the start's, or PORT is none of its ports (services refuse Bubblewrap, `--podman-url` and Tor,
  so a link does too);
- the security mode paranoid (it has no services at all). The mode high allows it (the user, 2026-11-27): the
  linked server then reaches the link alone, no network of its own. (High takes no device of a service: the
  emulator, which needs /dev/kvm, does not start there - android-debugging in high: --preset-value kvm=, said by
  the refusal);
- the server reaches the network behind a VPN (the start's or its own): its connections share the VPN container's
  network namespace, where one connection's port cannot be kept to that connection. A server without network in a
  start with `--vpn` is linked (the link stays inside the run);
- live attach (`mcp attach --live`, `mcp start --for`): a linked server comes up with its start;
- the variable is a code variable (PATH, LD_*, ...), a secret's name or one sandbox-ai sets.

## Threat model

A compromised or steered linked server gains the one port: what the service answers there. For the adb server of
the emulator that is the emulator (shell, install, push - what the agent can do there itself) and the adb server's
own commands (`adb connect HOST:PORT` makes it connect from the run's network, through the run's firewall, as any
service does). It gains nothing of the agent's sandbox, the host or the other services.

The other way round is new too: the agent controls the service (it reaches the same port), so what the service sends
the server can come from the agent (an adb server told to connect to a fake device). A server whose client code (here
frida's adb client) can be exploited that way would then act with the server's own network and folders. That is why
a linked server keeps no more network than the targets you released (the user's decision, 2026-11-27: an MCP server
talks to sandbox-ai and its released targets only), none at all in the mode high, and why the start says what it
reaches beside the link. Its folders stay its own (/out of frida: what it exports).

The service's port is checked per connection: if the service ends and the agent binds that port, the forwarder
refuses (the listener is not the service's).

## The presets

- android-debugging: the value `kvm` (`/dev/kvm` by default; empty: no emulator, said with a warning; a host without
  /dev/kvm leaves it out and says how to start without it) adds `--service android-emulator:device={kvm}`,
  and `--mcp-service frida:FRIDA_ADB_SERVER=android-emulator:5039` links frida to the emulator's own adb server.
- android-development: frida is optional; its link is `--mcp-service {frida}:FRIDA_ADB_SERVER=android-emulator:5039`.
- A link of a preset whose service the preset left out (no `kvm`, or no /dev/kvm on the host) goes with it
  (presets.expand, the board's drop), never refused.

The emulator's image keeps the adb server that waited for its boot running at port 5039 (with emulator-5554 on it):
the adb service at 5038 does not see the emulator by itself (its one scan of the local ports runs while the emulator
still boots, and the emulator announces itself to port 5039 only). The image is built anew for it.

## What only a live run proves

pasta and `--network=none` namespaces as Podman makes them, `podman unshare` entering both namespaces, the pidfd and
`/proc` checks under rootless Podman's user namespaces, frida 17 reading `ANDROID_ADB_SERVER_ADDRESS/PORT`, the
emulator image's adb server at 5039: `scripts/live_check.sh frida-emulator-live`.
