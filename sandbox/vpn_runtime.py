#!/usr/bin/env python3
"""The VPN container's runtime: tunnel, kill switch and checks. Standard library only.

Runs as `python3 -I /vpn/vpn_runtime.py serve|check` in localhost/sandbox-ai-vpn (Containerfile.vpn; a Tor
profile in localhost/sandbox-ai-tor, Containerfile.tor), in the network namespace of the agent's pod (or of its
own container for `sandbox-ai vpn check` and MCP image servers). The launcher (vpn.py) loads this file by path too, for what both sides share: the DNS client, the
address echo and the kill-switch rules.

The launcher writes one JSON line to stdin: the profile with its secrets, the names to resolve and the
checks. Secrets arrive that way only, never as arguments, environment or files outside this container's
private /run. Events go to stdout as JSON lines ({"event": "progress" | "login" | "ready" | "error" | "down"}).
`serve` keeps the tunnel until stdin closes; `check` exits after the checks. `killswitch` (podman exec in a serving
container) says whether the kill switch is in place: MCP servers start in its namespace only when it is. In a Tor
container `tor-status`, `tor-newnym` and `tor-log` (podman exec) read what tor itself says through its control socket.

Order: the endpoints are resolved first (the only lookups outside the tunnel), then the kill switch is
loaded, and only then is the tunnel brought up: nothing leaves unencrypted while it is being set up, and a
tunnel that dies leaves the kill switch behind (fail closed).

Tor has no tunnel interface: the kill switch lets only tor's own user (debian-tor, TOR_UID) out, over IPv4 TCP
(to its bridges alone when it has some), and a NAT chain hands every other TCP connection of the namespace to
tor's TransPort and every lookup on port 53 to its DNSPort; other UDP and all IPv6 are dropped.

A start's tunnel lent to its own MCP servers (a WireGuard key, Mullvad's too, or a persistent Tailscale node works in
one sandbox at a time): the start's VPN container lends it (payload "lend": a Unix socket, LEND_SOCKET), and each such
server's VPN container borrows it (payload "borrow": no tunnel of its own, a kill switch through which nothing leaves
but over loopback, and a relay to the lender) - see "the start's tunnel, lent" below.
"""
import base64
import contextlib
import errno
import hmac
import importlib.util
import http.client
import ipaddress
import json
import os
from pathlib import Path
import pwd
import re
import stat
import secrets
import select
import shutil
import signal
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.parse


VPN_RUNTIME_PARTS = (
    "vpn_runtime_01_dns_killswitch_tunnels_tor.py",
    "vpn_runtime_02_runner_mcp_egress_dns_tls.py",
    "vpn_runtime_03_lend_tunnels_requests_main.py",
)


# Where a container has this code (/vpn; the agent's /sandbox and the browser's, as runtime.py's SANDBOX_ROOTS): there a
# cache beside it could be one the container put there, so its parts run from their source alone.
SANDBOX_ROOTS = ("/sandbox/", "/sandbox-browser/", "/vpn/")


def part_code(path):
    """The code of the source file PATH, as runtime.py's part_code: in a container (SANDBOX_ROOTS) compiled from the
    source alone (no bytecode cache read or written), elsewhere cached like an import's."""
    path = str(path)
    if path.startswith(SANDBOX_ROOTS):
        return compile(Path(path).read_bytes(), path, "exec", dont_inherit=True)
    from importlib.machinery import SourceFileLoader
    name = Path(path).stem
    return SourceFileLoader(name, path).get_code(name)


class VpnRuntimeParts:
    """This file's code is in parts (VPN_RUNTIME_PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace (its code: part_code, cached on the host alone)."""
        exec(part_code(Path(__file__).resolve().with_name(file)), globals())

    @classmethod
    def run_all(cls):
        for file in VPN_RUNTIME_PARTS:
            cls.run_part(file)


VpnRuntimeParts.run_all()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
