#!/usr/bin/env python3
"""sandbox-ai vpn: a VPN in front of a sandbox, with a kill switch and IP/DNS checks.

  sandbox-ai vpn add NAME --wireguard FILE          any wg-quick configuration (Proton, IVPN, AirVPN, your own server)
  sandbox-ai vpn add NAME --openvpn FILE [--auth-secret SECRET]
  sandbox-ai vpn add NAME --mullvad [--account-secret SECRET] [--location se-sto]
  sandbox-ai vpn add NAME --tailscale [--auth-key-secret SECRET] [--exit-node HOST] [--login-server URL]
  sandbox-ai vpn add NAME --tor [--bridges FILE | --bridge-secret SECRET] [--exit-country CC] [--socks]
                             [--bootstrap-timeout SECONDS] [--bootstrap-attempts N] [--bootstrap-stall SECONDS]
  sandbox-ai vpn set NAME [--provider NAME] [--auth-secret SECRET] [--account-secret SECRET]
                          [--auth-key-secret SECRET] [--exit-node HOST] [--login-server URL] [--hostname NAME]
                          [--exit-country CC] [--bootstrap-timeout SECONDS] [--bootstrap-attempts N]
                          [--bootstrap-stall SECONDS]      change a profile in place (what fits its type)
  sandbox-ai vpn list | show NAME | remove NAME | check NAME
  sandbox-ai vpn rotate NAME [--account-secret SECRET]   a Mullvad profile: a new WireGuard key for its device

Then: sandbox-ai claude --vpn NAME (also in .sandbox-ai.json), an MCP server's options or `sandbox-ai mcp add
... --vpn NAME`. The tunnel runs in its own container (localhost/sandbox-ai-vpn, `sandbox-ai build vpn`; Tor in
localhost/sandbox-ai-tor, `sandbox-ai build tor`: Tor is not a VPN and shares no software with it) in the network
namespace of the agent's pod: there nothing leaves except through the tunnel and the tunnel's own packets to its
endpoints, over IPv4 and IPv6; a family the tunnel does not carry is blocked. Before the agent starts, the
address the internet sees (IPv4 and IPv6 separately) must differ from this host's own, the provider must confirm
the VPN where it can (Mullvad), and DNS must go to the VPN's resolvers through the tunnel; a failed check stops the
start (--vpn-check warn only warns). The checks run again during the run every "recheck" seconds (checks.json,
default 600); a leak ends it. Names allowed during a run are looked up by the VPN's resolvers. Tor has no tunnel: every TCP connection goes to tor's TransPort, every lookup
to its DNSPort (.onion names included), only tor's own connections leave, and the exit must be one by the Tor
Project's check. Whether the tor of a running Tor start works now - its bootstrap, its circuits - is read from tor itself:
sandbox-ai tor status NAME (nothing is asked of a service on the internet).

Keys, account numbers, passwords and auth keys live in sandbox-ai secrets, an OpenVPN profile's file (with the client's
key) encrypted like them (docs/SECRETS_DESIGN.md); they reach only the VPN container, through its standard input,
never the agent's or an MCP server's files, environment, logs or the dry-run plan. Profiles: ~/.config/sandbox-ai/vpn. Standard library only.
"""
import argparse
import base64
import contextlib
import fcntl
import getpass
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import select
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse


VPN_PARTS = (
    "vpn_01_profiles_tunnels_checks_container.py",
    "vpn_02_lent_tunnel_hooks_llm.py",
    "vpn_03_mcp_servers_command.py",
)


class VpnParts:
    """This file's code is in parts (VPN_PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace. Its bytecode is cached like an import's (this file is run
        by many commands, so no part is compiled anew)."""
        from importlib.machinery import SourceFileLoader
        path = str(Path(__file__).resolve().with_name(file))
        exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), globals())

    @classmethod
    def run_all(cls):
        for file in VPN_PARTS:
            cls.run_part(file)


VpnParts.run_all()


if __name__ == "__main__":
    try:
        if len(sys.argv) > 5 and sys.argv[1] == "--internal-mcp-vpn" and sys.argv[5] == "--":
            sys.exit(mcp_wrapper(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[6:]))
        if len(sys.argv) > 6 and sys.argv[1] == "--internal-mcp-borrow" and sys.argv[6] == "--":
            sys.exit(mcp_wrapper(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[7:], lent_by=sys.argv[5]))
        if len(sys.argv) > 4 and sys.argv[1] == "--internal-mcp-guard" and sys.argv[3] == "--":
            sys.exit(mcp_guard(sys.argv[2], sys.argv[4:]))
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"sandbox-ai vpn: {exc}", file=sys.stderr)
        sys.exit(1)
