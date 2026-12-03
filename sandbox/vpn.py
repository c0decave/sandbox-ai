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


def _lazy_regex():
    """LazyRegex (lazyre.py: a pattern compiled at its first use, not at import), the one copy of this process."""
    import sys
    loaded = sys.modules.get("sandbox_ai_lazyre")
    if loaded is None:
        import importlib.util
        import os
        spec = importlib.util.spec_from_file_location(
            "sandbox_ai_lazyre", os.path.join(os.path.dirname(os.path.realpath(__file__)), "lazyre.py"))
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_lazyre", loaded)
    return loaded.LazyRegex


LazyRegex = _lazy_regex()

LOADING = threading.RLock()  # the lazily loaded helper modules below

HERE = Path(__file__).resolve().parent


def launch_log():
    """launchlog.py, the one copy of this process (launcher.log; DEBUG lines with SANDBOX_AI_DEBUG=1)."""
    loaded = sys.modules.get("sandbox_ai_launchlog")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launchlog", HERE / "launchlog.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        loaded = sys.modules.setdefault("sandbox_ai_launchlog", module)
    return loaded


LOG = launch_log()
VPN_IMAGE = "localhost/sandbox-ai-vpn:latest"  # WireGuard, OpenVPN, Tailscale (Containerfile.vpn)
TOR_IMAGE = "localhost/sandbox-ai-tor:latest"  # Tor, which is not a VPN (Containerfile.tor)
PROFILE_NAME = r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}"  # = agent_sandbox.VPN_PROFILE_NAME
TYPES = ("wireguard", "openvpn", "tailscale", "tor")
# Address echo services (JSON with "ip", or the bare address). Mullvad's also says whether the address is one of
# its exits. Each is asked over IPv4 and over IPv6 separately; both are dual-stack.
ECHO_GENERIC = ["https://api64.ipify.org/?format=json", "https://ifconfig.co/json"]
ECHO_MULLVAD = ["https://am.i.mullvad.net/json"]
# Answers with the address of the resolver that asked for it: where DNS lookups really reach the internet.
DNS_PROBE = "whoami.akamai.net"
MULLVAD_API = "https://api.mullvad.net"
MULLVAD_DNS = ("10.64.0.1", "fc00:bbbb:bbbb:bb01::1")
MULLVAD_PORT = 51820
READY_TIMEOUT = 120
LOGIN_TIMEOUT = 300
FILE_LIMIT = 1 << 20
_runtime = _launcher = _launcher_source = None  # _launcher_source: starts.py's launcher(), asked only when needed


def runtime():
    """vpn_runtime.py (the container's runtime), whose helpers both sides share."""
    global _runtime
    if _runtime is None:
        spec = importlib.util.spec_from_file_location("sandbox_vpn_runtime", HERE / "vpn_runtime.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _runtime is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _runtime = loaded
    return _runtime


def launcher():
    """The launcher module; agent_sandbox.load_vpn_module() replaces this with the running launcher."""
    global _launcher
    if _launcher is None and _launcher_source is not None:
        _launcher = _launcher_source()
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_vpn", HERE / "agent_sandbox.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _launcher is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _launcher = loaded
    return _launcher


def secret_store():
    spec = importlib.util.spec_from_file_location("sandbox_secret_store_for_vpn", HERE / "secret_store.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- the profile store ------------------------------------------------------------------------------------------

def profiles_dir():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "vpn"


def state_dir(name):
    """Private run-time state of a profile (Tailscale's node keys), mounted into its VPN container only."""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return data / "sandbox-ai" / "vpn" / check_name(name)


def check_name(name):
    if not isinstance(name, str) or not re.fullmatch(PROFILE_NAME, name):
        raise ValueError(f"a VPN profile name is 1-32 letters, digits, '_' or '-': {name!r}")
    return name


def secret_name(profile, suffix):
    """Name of a secret that belongs to PROFILE (sandbox-ai secrets allow letters, digits and _)."""
    return f"VPN_{re.sub(r'[^A-Za-z0-9]', '_', check_name(profile)).upper()}_{suffix}"


def private_dir(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.chmod(0o700)
    return path


def write_private(path, text):
    """Replace PATH by a new private (0600) file with TEXT."""
    private_dir(path.parent)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def read_private(path, limit=FILE_LIMIT):
    """A private file of ours: regular, not a link, owned by us, mode 0600 or stricter."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc.strerror}") from None
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError(f"{path} must be your own private file (chmod 600)")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{path} is larger than {limit} bytes")
    return data.decode("utf-8", "replace")


def profile_path(name):
    return profiles_dir() / f"{check_name(name)}.json"


def fixes_module():
    spec = importlib.util.spec_from_file_location("sandbox_ai_fixes", HERE / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    return fixes


def missing_error(message, *args, **kwargs):
    """The refusal MESSAGE as a ValueError that carries what fixes it (fixes.fix(*ARGS, **KWARGS)): a start lists it
    with everything else it lacks (fixes.py)."""
    error = ValueError(message)
    error.fixes = [fixes_module().fix(*args, **kwargs)]
    return error


def profile_fixes(name):
    """What makes the VPN profile NAME that is not there (fixes.py): two ways, one of them yours to choose - a Tor
    profile of that name (nothing to fill in: offered, asked on its own with No as its default, never taken by --fix,
    since the name may stand for a VPN of yours), or your own VPN profile with its keys or login (shown)."""
    f = fixes_module()
    missing = f"the VPN profile {name} is not on this host"
    return [f.fix("vpn", name, missing, f"make {name} a Tor profile (nothing to fill in; its image is built when the "
                                        "start needs it)", [["sandbox-ai", "vpn", "add", name, "--tor"]],
                  duration="seconds", security="the sandbox's connections go through Tor: its exits see them, not "
                                               "a VPN of yours", choice=f"vpn:{name}"),
            f.fix("vpn", name, missing, "make it with its keys or login",
                  [["sandbox-ai", "vpn", "add", name, "--wireguard", "FILE"]], choice=f"vpn:{name}",
                  ident=f"vpn:{name}:yours",
                  manual="a VPN profile of yours needs keys or a login only you have (--wireguard FILE, --openvpn "
                         "FILE, --mullvad, --tailscale)")]


def load_profile(name):
    path = profile_path(name)
    if not path.exists():
        known = ", ".join(list_profiles()) or "none yet"
        error = ValueError(f"no VPN profile {name} (profiles: {known}); add one with: sandbox-ai vpn add {name} ...")
        error.fixes = profile_fixes(name)
        raise error
    try:
        profile = json.loads(read_private(path))
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"VPN profile {name}: {exc}") from None
    if not isinstance(profile, dict) or profile.get("version") != 1 or profile.get("type") not in TYPES \
            or profile.get("name") != name:
        raise ValueError(f"{path} is not a VPN profile of this sandbox-ai version")
    problem = shape_problem(profile)
    if problem:
        raise ValueError(f"VPN profile {name} is damaged ({problem}): {path}; remove it (sandbox-ai vpn remove "
                         f"{name}) and add it again")
    return profile


TEXT, WORDS = (str, type(None)), "words"  # (WORDS: a list of strings)
# What each type's section of a profile holds (as vpn add writes it); a field missing is left to its reader.
SHAPES = {
    "tor": {"bridges": int, "bridges_secret": TEXT, "bridges_secret_owned": bool, "transports": WORDS,
            "exit_country": WORDS, "socks": bool},
    "tailscale": {"auth_key_secret": TEXT, "exit_node": TEXT, "login_server": TEXT, "hostname": TEXT,
                  "ephemeral": bool, "tailnet_allow": WORDS},
    "openvpn": {"config_file": str, "remotes": list, "auth": bool, "auth_secret": TEXT, "auth_secret_owned": bool,
                "full": bool},
    "wireguard": {"addresses": WORDS, "mtu": (int, type(None)), "listen_port": (int, type(None)),
                  "private_key_secret": str, "preshared_key_secrets": dict, "peers": list},
}


def shaped(value, shape):
    if shape == WORDS:
        return isinstance(value, list) and all(isinstance(item, str) for item in value)
    return isinstance(value, shape)


def shape_problem(profile):
    """What makes PROFILE unusable although it is a JSON object of the right type (edited by hand, damaged): its
    readers ended with an AttributeError or TypeError on it. None when its fields have their shapes."""
    kind = profile["type"]
    section = profile.get(kind)
    if not isinstance(section, dict):
        return f"{kind} is no object"
    for key, shape in SHAPES[kind].items():
        if key in section and not shaped(section[key], shape):
            return f"{kind}.{key} has the wrong shape"
    if kind == "wireguard" and not all(
            isinstance(peer, dict) and shaped(peer.get("allowed_ips", []), WORDS)
            and isinstance(peer.get("endpoint"), (dict, type(None))) for peer in section.get("peers", [])):
        return "wireguard.peers has the wrong shape"
    for key, shape in (("dns", WORDS), ("checks", dict), ("mullvad", dict), ("provider", TEXT), ("public_key", TEXT)):
        if key in profile and not shaped(profile[key], shape):
            return f"{key} has the wrong shape"
    checks = profile.get("checks") or {}
    if "urls" in checks and not shaped(checks["urls"], WORDS):
        return "checks.urls has the wrong shape"
    return None


def save_profile(profile):
    write_private(profile_path(profile["name"]), json.dumps(profile, indent=2) + "\n")


def list_profiles():
    try:
        return sorted(p.stem for p in profiles_dir().glob("*.json") if re.fullmatch(PROFILE_NAME, p.stem))
    except OSError:
        return []


# --- WireGuard ----------------------------------------------------------------------------------------------------

WG_KEY = LazyRegex(r"[A-Za-z0-9+/]{42}[AEIMQUYcgkosw480]=")
HOST = re.compile(r"(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*")
WG_COMMANDS = {"preup", "postup", "predown", "postdown"}


def wg_key(value, what):
    value = value.strip()
    if not WG_KEY.fullmatch(value) or len(base64.b64decode(value)) != 32:
        raise ValueError(f"{what} is not a WireGuard key (44 characters of base64)")
    return value


def parse_endpoint(value, what="Endpoint"):
    """{"host", "port"} of HOST:PORT, IPV4:PORT or [IPV6]:PORT."""
    match = re.fullmatch(r"\[([0-9A-Fa-f:.]+)\]:([0-9]{1,5})|([^\[\]:\s]+):([0-9]{1,5})", value.strip())
    if not match:
        raise ValueError(f"{what} {value!r}: expected HOST:PORT or [IPV6]:PORT")
    host, port = (match[1], match[2]) if match[1] else (match[3], match[4])
    if not 1 <= int(port) <= 65535:
        raise ValueError(f"{what} {value!r}: port out of range")
    try:
        host = str(ipaddress.ip_address(host))
        if "%" in host:
            raise ValueError(f"{what} {value!r}: no scope IDs")
    except ValueError:
        if not HOST.fullmatch(host):
            raise ValueError(f"{what} {value!r}: invalid host") from None
    return {"host": host, "port": int(port)}


def parse_wireguard(text):
    """(wireguard, secrets, notes) of a wg-quick configuration. Keys go to SECRETS, the rest (addresses, DNS, peers
    with their public keys, AllowedIPs and endpoints) to WIREGUARD. Commands (PreUp, PostUp, ...) are refused:
    wg-quick would run them as root; sandbox-ai sets the tunnel up itself and runs nothing from a configuration."""
    section, interface, peers, notes = None, {}, [], []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
            if section == "peer":
                peers.append({})
            elif section != "interface":
                raise ValueError(f"line {number}: unknown section {line}")
            continue
        key, sep, value = line.partition("=")
        name, key, value = key.strip(), key.strip().lower(), value.strip()
        if not sep or section is None:
            raise ValueError(f"line {number}: expected KEY = VALUE inside [Interface] or [Peer]")
        if key in WG_COMMANDS:
            raise ValueError(f"line {number}: {name} would run a command as root (wg-quick does); sandbox-ai runs "
                             "no commands from a configuration: remove the line")
        target = interface if section == "interface" else peers[-1]
        if key in ("address", "dns", "allowedips"):
            target.setdefault(key, []).extend(v.strip() for v in value.split(",") if v.strip())
        elif key in target:
            raise ValueError(f"line {number}: {name} given twice")
        else:
            target[key] = value
    known_interface = {"privatekey", "address", "dns", "mtu", "listenport", "fwmark", "table", "saveconfig"}
    known_peer = {"publickey", "presharedkey", "allowedips", "endpoint", "persistentkeepalive"}
    for key in set(interface) - known_interface:
        raise ValueError(f"[Interface] {key}: not supported")
    if "privatekey" not in interface:
        raise ValueError("[Interface] has no PrivateKey")
    secrets_ = {"private_key": wg_key(interface["privatekey"], "PrivateKey"), "preshared_keys": {}}
    addresses = []
    for value in interface.get("address", []):
        try:
            address = ipaddress.ip_interface(value)
        except ValueError:
            raise ValueError(f"Address {value!r} is not an address with prefix") from None
        addresses.append(str(address))
    if not addresses:
        raise ValueError("[Interface] has no Address")
    dns, search = [], []
    for value in interface.get("dns", []):
        try:
            address = ipaddress.ip_address(value)
            if "%" in value:
                raise ValueError(f"DNS {value!r}: no scope IDs")
            dns.append(str(address))
        except ValueError:
            if not HOST.fullmatch(value):
                raise ValueError(f"DNS {value!r} is neither an address nor a search domain") from None
            search.append(value)
    if search:
        notes.append(f"search domains are not used: {', '.join(search)}")
    if interface.get("fwmark") and interface["fwmark"].lower() not in ("off", "0"):
        notes.append("FwMark is replaced by sandbox-ai's own mark (the kill switch knows the tunnel by it)")
    if interface.get("table", "auto").lower() not in ("auto",):
        raise ValueError("Table: sandbox-ai routes the tunnel itself; remove the line (only auto is accepted)")
    if interface.get("saveconfig", "false").lower() not in ("false", "no"):
        raise ValueError("SaveConfig: remove the line (sandbox-ai never writes the configuration back)")
    mtu = None
    if "mtu" in interface:
        if not interface["mtu"].isdigit() or not 1280 <= int(interface["mtu"]) <= 9000:
            raise ValueError("MTU must be 1280-9000")
        mtu = int(interface["mtu"])
    listen_port = None
    if "listenport" in interface:
        if not interface["listenport"].isdigit() or not 1 <= int(interface["listenport"]) <= 65535:
            raise ValueError("ListenPort must be 1-65535")
        listen_port = int(interface["listenport"])
    result_peers = []
    for index, peer in enumerate(peers):
        where = f"[Peer] {index + 1}"
        for key in set(peer) - known_peer:
            raise ValueError(f"{where} {key}: not supported")
        if "publickey" not in peer:
            raise ValueError(f"{where} has no PublicKey")
        allowed = []
        for value in peer.get("allowedips", []):
            try:
                allowed.append(str(ipaddress.ip_network(value, strict=False)))
            except ValueError:
                raise ValueError(f"{where}: AllowedIPs {value!r} is not a network") from None
        if not allowed:
            raise ValueError(f"{where} has no AllowedIPs")
        keepalive = peer.get("persistentkeepalive", "")
        if keepalive.lower() == "off":
            keepalive = ""
        if keepalive and (not keepalive.isdigit() or not 0 <= int(keepalive) <= 65535):
            raise ValueError(f"{where}: PersistentKeepalive must be 0-65535 or off")
        if "presharedkey" in peer:
            secrets_["preshared_keys"][str(index)] = wg_key(peer["presharedkey"], f"{where} PresharedKey")
        result_peers.append({"public_key": wg_key(peer["publickey"], f"{where} PublicKey"), "allowed_ips": allowed,
                             "endpoint": parse_endpoint(peer["endpoint"], f"{where} Endpoint")
                             if peer.get("endpoint") else None,
                             "keepalive": int(keepalive) if keepalive else None,
                             "preshared": "presharedkey" in peer})
    if not any(peer["endpoint"] for peer in result_peers):
        raise ValueError("no [Peer] has an Endpoint: nothing to connect to")
    families = {ipaddress.ip_interface(a).version for a in addresses}
    allowed_all = [n for peer in result_peers for n in peer["allowed_ips"]]
    if 6 not in families and any(ipaddress.ip_network(n).version == 6 for n in allowed_all):
        notes.append("AllowedIPs name IPv6 networks but the tunnel has no IPv6 address: IPv6 is blocked")
    return ({"addresses": addresses, "dns": dns, "mtu": mtu, "listen_port": listen_port, "peers": result_peers},
            secrets_, notes)


# Curve25519 (RFC 7748) for the public key of a private one, and new keys for Mullvad, without any library.
P25519 = 2 ** 255 - 19


def x25519(scalar, point):
    k = bytearray(scalar)
    k[0] &= 248
    k[31] &= 127
    k[31] |= 64
    k = int.from_bytes(k, "little")
    u = bytearray(point)
    u[31] &= 127
    x1 = int.from_bytes(u, "little")
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    for t in reversed(range(255)):
        bit = (k >> t) & 1
        swap ^= bit
        if swap:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = bit
        a, b = (x2 + z2) % P25519, (x2 - z2) % P25519
        aa, bb = a * a % P25519, b * b % P25519
        e = (aa - bb) % P25519
        c, d = (x3 + z3) % P25519, (x3 - z3) % P25519
        da, cb = d * a % P25519, c * b % P25519
        x3, z3 = (da + cb) ** 2 % P25519, x1 * (da - cb) ** 2 % P25519
        x2, z2 = aa * bb % P25519, e * (aa + 121665 * e) % P25519
    if swap:
        x2, x3, z2, z3 = x3, x2, z3, z2
    return (x2 * pow(z2, P25519 - 2, P25519) % P25519).to_bytes(32, "little")


def public_key(private_key):
    return base64.b64encode(x25519(base64.b64decode(private_key), (9).to_bytes(32, "little"))).decode()


def generate_private_key():
    key = bytearray(secrets.token_bytes(32))
    key[0] &= 248
    key[31] = (key[31] & 127) | 64
    return base64.b64encode(bytes(key)).decode()


# --- OpenVPN --------------------------------------------------------------------------------------------------------

# Directives kept as they are (values checked by OpenVPN itself); everything not named here or below is refused.
OVPN_KEEP = {
    "client", "tls-client", "pull", "nobind", "float", "remote-random", "persist-key", "persist-tun", "connect-retry",
    "connect-retry-max", "connect-timeout", "server-poll-timeout", "explicit-exit-notify", "ping", "ping-restart",
    "ping-exit", "keepalive", "hand-window", "reneg-sec", "reneg-bytes", "reneg-pkts", "fast-io", "sndbuf", "rcvbuf",
    "tun-mtu", "tun-mtu-extra", "link-mtu", "mssfix", "fragment", "mtu-disc", "mute", "mute-replay-warnings",
    "replay-window", "cipher", "data-ciphers", "data-ciphers-fallback", "ncp-ciphers", "ncp-disable", "auth",
    "tls-cipher", "tls-ciphersuites", "tls-groups", "tls-version-min", "tls-version-max", "remote-cert-tls",
    "remote-cert-ku", "remote-cert-eku", "verify-x509-name", "ns-cert-type", "key-direction", "ecdh-curve",
    "tls-timeout", "tran-window", "auth-retry", "push-peer-info", "compress", "comp-lzo", "allow-compression",
    "redirect-gateway", "route", "route-ipv6", "route-delay", "route-metric", "route-nopull", "pull-filter",
    "block-ipv6", "topology", "ifconfig-nowarn", "allow-pull-fqdn", "resolv-retry", "tun-ipv6", "auth-nocache",
    "disable-dco", "peer-fingerprint"}
# Dropped with a note: Windows-only, or replaced by sandbox-ai's own setting.
OVPN_DROP = {"ip-win32", "route-method", "block-outside-dns", "register-dns", "setenv", "ignore-unknown-option",
             "dev", "dev-type", "verb", "mark", "dhcp-option", "proto", "port", "rport", "lport", "bind"}
OVPN_FILES = ("ca", "cert", "key", "tls-auth", "tls-crypt", "tls-crypt-v2", "pkcs12", "extra-certs", "crl-verify")
OVPN_REFUSED = {
    **{name: "runs a program" for name in (
        "up", "down", "route-up", "route-pre-down", "ipchange", "tls-verify", "auth-user-pass-verify",
        "client-connect", "client-disconnect", "learn-address", "plugin", "script-security", "dns-updown",
        "iproute", "up-delay", "up-restart", "down-pre")},
    **{name: "reads or writes files outside the configuration" for name in (
        "config", "cd", "chroot", "log", "log-append", "status", "writepid", "askpass", "secret", "tmp-dir",
        "dev-node", "auth-token-user", "management", "management-client-auth", "management-hold",
        "management-query-passwords", "daemon", "syslog", "user", "group", "mktun", "rmtun", "replay-persist")},
    **{name: "sends the tunnel through a proxy outside the kill switch's endpoints" for name in (
        "http-proxy", "http-proxy-option", "socks-proxy", "http-proxy-user-pass")}}
OVPN_PROTOS = {"udp": "udp", "udp4": "udp", "udp6": "udp", "tcp": "tcp-client", "tcp-client": "tcp-client",
               "tcp4": "tcp-client", "tcp6": "tcp-client", "tcp4-client": "tcp-client", "tcp6-client": "tcp-client"}


def ovpn_quote(value):
    return value if re.fullmatch(r"[A-Za-z0-9_.:/+=,@*!-]+", value) else \
        '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def ovpn_file(directory, value, what):
    """The contents of a file a configuration names: only beside the configuration (or below it), so that an
    imported configuration cannot pick up any other file of yours."""
    if directory is None:
        raise ValueError(f"{what} {value}: put the file's contents inline (<{what}>...</{what}>)")
    base = Path(directory).resolve()
    path = (base / value).resolve()
    if base != path.parent and base not in path.parents:
        raise ValueError(f"{what} {value}: only files beside the configuration are read")
    if not path.is_file():
        raise ValueError(f"{what} {value}: no such file beside the configuration")
    data = path.read_bytes()
    if len(data) > 256 << 10:
        raise ValueError(f"{what} {value}: larger than 256 KiB")
    return data


def blocks_closed_plainly(text):
    """TEXT (a configuration parse_openvpn wrote) has no "<" inside its <tag>...</tag> blocks but their own end line
    - nothing in them can end a block early in OpenVPN (see parse_openvpn) - and no directive it refuses outside
    them (what such a block smuggled in before parse_openvpn checked its blocks)."""
    tag = None
    for line in str(text).split("\n"):
        if tag is None:
            match = re.fullmatch(r"<([a-z0-9-]+)>", line.strip())
            tag = match[1] if match else None
            words = line.split()
            if words and words[0].lower().removeprefix("--") in OVPN_REFUSED:
                return False
        elif line.strip() == f"</{tag}>":
            tag = None
        elif "<" in line or "\0" in line:
            return False
    return True


def directive_shown(word):
    """WORD of a configuration line as an error may quote it: a directive's name, never the first characters of a key
    or certificate that was pasted without its tags."""
    return word if re.fullmatch(r"-{0,2}[A-Za-z][A-Za-z0-9-]{0,39}", word) and not re.fullmatch(r"[A-Za-z0-9]{30,}", word) \
        else "a line that is no directive"


def parse_openvpn(text, directory=None):
    """(configuration, info, credentials, notes) of an OpenVPN client configuration. Only a fixed set of directives
    passes; whatever runs programs, reads or writes other files, or detours the tunnel is refused. Files the
    configuration names (ca, cert, key, tls-auth ...) are taken in as inline blocks; remotes are kept apart (the
    VPN container resolves them once and the kill switch allows exactly those); credentials from auth-user-pass
    come back separately for the secret store."""
    lines, blocks, remotes, notes, dns = [], {}, [], [], []
    port, proto, credentials, needs_auth, full_routes = "1194", "udp", None, False, False
    source = text.splitlines()
    index = 0
    while index < len(source):
        raw = source[index].strip()
        index += 1
        if not raw or raw[0] in "#;":
            continue
        block = re.fullmatch(r"<([a-z0-9-]+)>", raw)
        if block:
            tag, body = block[1], []
            while index < len(source) and source[index].strip() != f"</{tag}>":
                body.append(source[index])
                index += 1
            if index >= len(source):
                raise ValueError(f"<{tag}> is not closed")
            index += 1
            if tag == "auth-user-pass":
                credentials = [line.strip() for line in body if line.strip()][:2]
                needs_auth = True
                continue
            if tag == "connection":
                raise ValueError("<connection> blocks are not supported; use plain remote lines")
            if tag not in OVPN_FILES:
                raise ValueError(f"<{tag}> is not supported")
            blocks[tag] = "\n".join(body)
            continue
        try:
            words = shlex.split(raw, comments=False, posix=True)
        except ValueError:
            raise ValueError(f"cannot read the line {directive_shown(raw.split(None, 1)[0])!r}") from None
        name, args = words[0].lower().removeprefix("--"), words[1:]
        if name in OVPN_REFUSED:
            raise ValueError(f"{name}: not allowed, it {OVPN_REFUSED[name]}")
        if name == "remote":
            if not args or len(args) > 3:
                raise ValueError("remote HOST [PORT] [PROTO]")
            remotes.append(args)
        elif name in ("port", "rport") and args:
            port = args[0]
        elif name == "proto" and args:
            proto = args[0].lower()
        elif name in ("dev", "dev-type") and args and not args[0].lower().startswith("tun"):
            raise ValueError(f"{name} {args[0]}: only tun devices are supported (no layer 2)")
        elif name == "dhcp-option":
            if len(args) == 2 and args[0].upper() in ("DNS", "DNS6"):
                with contextlib.suppress(ValueError):
                    dns.append(str(ipaddress.ip_address(args[1])))
        elif name == "auth-user-pass":
            needs_auth = True
            if args:
                found = ovpn_file(directory, args[0], name).decode("utf-8", "replace").splitlines()
                credentials = [line.strip() for line in found if line.strip()][:2]
        elif name in OVPN_FILES:
            if not args:
                raise ValueError(f"{name} needs a file")
            if args[0] != "[inline]":
                if name == "crl-verify" and args[1:2] == ["dir"]:
                    raise ValueError("crl-verify DIR dir: put the CRL inline")
                data = ovpn_file(directory, args[0], name)
                blocks[name] = base64.b64encode(data).decode() if name == "pkcs12" else data.decode("utf-8", "replace")
            if name == "tls-auth" and len(args) > 1:
                lines.append(f"key-direction {args[1]}")
        elif name in OVPN_DROP:
            if name not in ("dev", "dev-type", "proto", "port", "rport"):
                notes.append(f"{name}: left out (sandbox-ai sets it itself or it is for Windows)")
            if name == "verb" and args and args[0].isdigit():
                lines.append(f"verb {min(int(args[0]), 4)}")  # more would log packet contents
        elif name in OVPN_KEEP:
            if name == "redirect-gateway":
                full_routes = True
            if any("\n" in a or "\0" in a for a in args):
                raise ValueError(f"{name}: invalid value")
            lines.append(" ".join([name, *map(ovpn_quote, args)]))
        else:
            raise ValueError(f"{directive_shown(name)}: not supported by sandbox-ai's OpenVPN import")
    if not remotes:
        raise ValueError("the configuration has no remote")
    if len(remotes) > 16:
        raise ValueError("more than 16 remotes")
    parsed = []
    for args in remotes:
        host = args[0]
        try:
            host = str(ipaddress.ip_address(host))
        except ValueError:
            if not HOST.fullmatch(host):
                raise ValueError(f"remote {host}: invalid host") from None
        remote_port = args[1] if len(args) > 1 else port
        if not remote_port.isdigit() or not 1 <= int(remote_port) <= 65535:
            raise ValueError(f"remote {host}: invalid port {remote_port}")
        remote_proto = (args[2] if len(args) > 2 else proto).lower()
        if remote_proto not in OVPN_PROTOS:
            raise ValueError(f"remote {host}: protocol {remote_proto} is not supported")
        parsed.append({"host": host, "port": int(remote_port), "proto": OVPN_PROTOS[remote_proto]})
    if "ca" not in blocks and "pkcs12" not in blocks and "peer-fingerprint" not in " ".join(lines):
        raise ValueError("the configuration has no CA (ca or <ca>): the server could not be verified")
    for tag, body in blocks.items():
        # OpenVPN ends a block at the first line that starts with its end tag (after leading spaces; a line longer
        # than its buffer is read in pieces): a "<" in a key, certificate or CRL - none has one - could end it
        # early, and what followed would be directives of their own (script-security 2, up ...), never checked here.
        if "<" in body or "\0" in body:
            raise ValueError(f"<{tag}>: its contents hold a '<' (or a NUL), which could end it early in OpenVPN; a "
                             "key, certificate or CRL has none")
        lines += [f"<{tag}>", body.strip("\n"), f"</{tag}>"]
    info = {"remotes": parsed, "auth": needs_auth, "dns": list(dict.fromkeys(dns)), "pushed_routes": full_routes}
    return "\n".join(lines) + "\n", info, credentials, notes


# --- Mullvad ---------------------------------------------------------------------------------------------------------

class Mullvad:
    """Mullvad's API, as its app uses it: an access token for the account number (auth/v1/token), a device for a
    WireGuard public key (accounts/v1/devices) and the relay list (app/v1/relays, else the public WireGuard list).
    The account number is sent to Mullvad only; it is never part of a message, log or file here."""

    def __init__(self, base=MULLVAD_API, context=None, timeout=30):
        self.base, self.context, self.timeout = base.rstrip("/"), context, timeout

    def request(self, method, path, body=None, token=None):
        headers = {"Accept": "application/json", "User-Agent": "sandbox-ai"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        import urllib.request  # here: it loads in about 20 ms (http.client, email), a third of every `vpn list`

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            """A redirect is an answer of its own (HTTP 3xx): urllib would carry the access token along to wherever
            it points, another host or plain http included."""
            def redirect_request(self, *args, **kwargs):
                return None
        request = urllib.request.Request(f"{self.base}/{path}", data=json.dumps(body).encode() if body is not None
                                         else None, method=method, headers=headers)
        opener = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=self.context))
        try:
            with opener.open(request, timeout=self.timeout) as response:
                status, data = response.status, response.read(8 << 20)
        except urllib.error.HTTPError as exc:
            status, data = exc.code, exc.read(64 << 10)
        except (urllib.error.URLError, OSError) as exc:
            raise ValueError(f"Mullvad's API is not reachable: {getattr(exc, 'reason', exc)}") from None
        try:
            return status, json.loads(data) if data else None
        except (ValueError, RecursionError):
            return status, None

    @staticmethod
    def problem(status, document, action):
        code = document.get("code") if isinstance(document, dict) else None
        reasons = {"INVALID_ACCOUNT": "the account number is not valid",
                   "MAX_DEVICES_REACHED": "the account has the maximum number of devices; remove one at "
                                          "https://mullvad.net/account/devices",
                   "TOO_MANY_REQUESTS": "too many requests; wait a minute",
                   "INVALID_ACCESS_TOKEN": "the login expired"}
        reason = reasons.get(code) or (f"{code}" if isinstance(code, str) and re.fullmatch(r"[A-Z_]{1,64}", code)
                                       else f"HTTP {status}")
        return f"Mullvad: could not {action}: {reason}"

    def token(self, account):
        status, document = self.request("POST", "auth/v1/token", {"account_number": account})
        token = document.get("access_token") if isinstance(document, dict) else None
        if status != 200 or not isinstance(token, str):
            raise ValueError(self.problem(status, document, "log in"))
        return token

    def create_device(self, token, key):
        status, document = self.request("POST", "accounts/v1/devices", {"pubkey": key, "hijack_dns": False}, token)
        if status not in (200, 201) or not isinstance(document, dict):
            raise ValueError(self.problem(status, document, "register the key"))
        addresses = []
        for field in ("ipv4_address", "ipv6_address"):
            value = document.get(field)
            if isinstance(value, str) and value:
                addresses.append(str(ipaddress.ip_interface(value)))
        if not addresses:
            raise ValueError("Mullvad: the device has no tunnel address")
        device_id = document.get("id") if isinstance(document.get("id"), str) else None
        return {"id": device_id, "name": str(document.get("name") or ""), "addresses": addresses}

    def rotate_key(self, token, device_id, key):
        """The device's WireGuard key replaced by KEY (accounts/v1/devices/ID/pubkey): its new tunnel addresses."""
        if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", device_id or ""):
            raise ValueError("Mullvad: the profile names no device (add it again with sandbox-ai vpn add --mullvad)")
        status, document = self.request("PUT", f"accounts/v1/devices/{device_id}/pubkey", {"pubkey": key}, token)
        if status not in (200, 201):
            raise ValueError(self.problem(status, document, "replace the key"))
        # Taken: the old key is void now. Addresses that cannot be read are [] (the caller keeps the old ones).
        addresses = []
        for field in ("ipv4_address", "ipv6_address"):
            value = document.get(field) if isinstance(document, dict) else None
            with contextlib.suppress(ValueError, TypeError):
                if isinstance(value, str) and value:
                    addresses.append(str(ipaddress.ip_interface(value)))
        return addresses

    def delete_device(self, token, device_id):
        if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", device_id or ""):
            raise ValueError("Mullvad: no device to remove")
        status, document = self.request("DELETE", f"accounts/v1/devices/{device_id}", token=token)
        if status not in (200, 204, 404):
            raise ValueError(self.problem(status, document, "remove the device"))

    def relays(self):
        status, document = self.request("GET", "app/v1/relays")
        relays = mullvad_relays(document) if status == 200 else ([], {})
        if not relays[0]:
            status, document = self.request("GET", "public/relays/wireguard/v1/")
            relays = mullvad_relays(document) if status == 200 else ([], {})
        if not relays[0]:
            raise ValueError("Mullvad: the relay list could not be read")
        return relays


def mullvad_relays(document):
    """([{hostname, location, public_key, ipv4, ipv6}], {"ipv4": gateway, "ipv6": gateway}) of the active WireGuard
    relays, from the app's list (wireguard.relays) or the public one (countries[].cities[].relays[])."""
    found, gateways = [], {}

    def add(relay, location):
        if not isinstance(relay, dict) or relay.get("active") is False:
            return
        try:
            entry = {"hostname": str(relay["hostname"]), "location": location,
                     "public_key": wg_key(str(relay["public_key"]), "relay key"),
                     "ipv4": str(ipaddress.IPv4Address(relay["ipv4_addr_in"])),
                     "ipv6": str(ipaddress.IPv6Address(relay["ipv6_addr_in"])) if relay.get("ipv6_addr_in") else None}
        except (KeyError, ValueError, TypeError):
            return
        if HOST.fullmatch(entry["hostname"]):
            found.append(entry)

    if not isinstance(document, dict):
        return found, gateways
    wireguard = document.get("wireguard")
    if isinstance(wireguard, dict) and isinstance(wireguard.get("relays"), list):
        for relay in wireguard["relays"]:
            location = relay.get("location") if isinstance(relay, dict) else None
            add(relay, str(location) if isinstance(location, str) else relay_location(relay))
        for family in ("ipv4", "ipv6"):
            with contextlib.suppress(ValueError, TypeError):
                gateways[family] = str(ipaddress.ip_address(wireguard.get(f"{family}_gateway")))
    for country in document.get("countries") or []:
        for city in (country.get("cities") or []) if isinstance(country, dict) else []:
            for relay in (city.get("relays") or []) if isinstance(city, dict) else []:
                codes = (country.get("code"), city.get("code"))
                add(relay, f"{codes[0]}-{codes[1]}" if all(isinstance(c, str) for c in codes) else relay_location(relay))
    return found, gateways


def relay_location(relay):
    """se-sto of se-sto-wg-001."""
    hostname = str(relay.get("hostname", "")) if isinstance(relay, dict) else ""
    return "-".join(hostname.split("-")[:2])


def choose_relay(relays, location=None, choice=secrets.SystemRandom().choice):
    wanted = (location or "").lower()
    matching = [r for r in relays if not wanted or r["hostname"].lower() == wanted
                or r["location"].lower() == wanted or r["location"].lower().startswith(wanted + "-")]
    if not matching:
        known = sorted({r["location"] for r in relays})
        raise ValueError(f"Mullvad has no WireGuard relay at {location}; locations: {', '.join(known[:40])}"
                         + (" ..." if len(known) > 40 else ""))
    return choice(matching)


def read_account(secret=None, prompt=getpass.getpass):
    """The Mullvad account number: from sandbox-ai secrets or typed in (not echoed). Never printed."""
    value = secret_store().get(secret) if secret else prompt("Mullvad account number (not shown): ")
    if value is None:
        raise ValueError(f"no secret {secret}; keep the account number with: sandbox-ai secrets set {secret}")
    value = re.sub(r"\s", "", value)
    if not re.fullmatch(r"[0-9]{16}", value):
        raise ValueError("a Mullvad account number has 16 digits")
    return value


# --- the checks ------------------------------------------------------------------------------------------------------

def check_settings(profile):
    """What the checks ask: the echo services (the profile's, else ~/.config/sandbox-ai/vpn/checks.json, else the
    defaults: Mullvad's own first for Mullvad), the DNS probe and the timeout."""
    configured = {}
    path = profiles_dir() / "checks.json"
    if path.exists():
        try:
            configured = json.loads(read_private(path, 64 << 10))
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"{path}: {exc}") from None
        if not isinstance(configured, dict) or set(configured) - {"urls", "dns_probe", "timeout", "recheck", "attempts"}:
            raise ValueError(f"{path}: expected {{\"urls\": [...], \"dns_probe\": NAME or null, \"timeout\": SECONDS, "
                             "\"recheck\": SECONDS, \"attempts\": N}")
    own = profile.get("checks") or {}
    tor = profile.get("type") == "tor"
    # Tor: the Tor Project's own check, which says whether the address is a Tor exit; over Tor more time.
    defaults = [runtime().TOR_CHECK] if tor else ECHO_MULLVAD + ECHO_GENERIC if profile.get("provider") == "mullvad" \
        else ECHO_GENERIC
    urls = own.get("urls") or (None if tor else configured.get("urls")) or defaults
    for url in urls:
        check_url(url)
    probe = own["dns_probe"] if "dns_probe" in own else configured.get("dns_probe", DNS_PROBE)
    timeout = configured.get("timeout", 30 if tor else 8)
    if not isinstance(timeout, (int, float)) or not 1 <= timeout <= 60:
        raise ValueError("checks: timeout is 1-60 seconds")
    # During a run the address is checked again this often (0: only at the start).
    recheck = own.get("recheck", configured.get("recheck", runtime().RECHECK))
    if isinstance(recheck, bool) or not isinstance(recheck, (int, float)) or not (recheck == 0 or 60 <= recheck <= 86400):
        raise ValueError("checks: recheck is 0 (never) or 60-86400 seconds")
    # How often the address check tries before it says "no connection" (vpn_runtime.echo_retried).
    attempts = own.get("attempts", configured.get("attempts", runtime().TOR_ATTEMPTS if tor else runtime().ATTEMPTS))
    if isinstance(attempts, bool) or not isinstance(attempts, int) or not 1 <= attempts <= 6:
        raise ValueError("checks: attempts is 1-6")
    # How long the launcher waits for the container to be ready: its first check keeps its retries within it
    # (vpn_runtime.check_deadline), so that a failed check says why instead of "did not come up in time".
    ready = ready_timeout(profile)
    if not tor:
        return {"urls": list(urls), "dns_probe": probe, "timeout": timeout, "recheck": recheck, "attempts": attempts,
                "ready_seconds": ready}
    # Tor: never only at the start (0 counts as the default), and the first check during the run soon after it, with
    # the agent's firewall in place.
    recheck = recheck or runtime().RECHECK
    return {"urls": list(urls), "dns_probe": probe, "timeout": timeout, "recheck": recheck, "attempts": attempts,
            "ready_seconds": ready, "first_recheck": min(recheck, runtime().FIRST_RECHECK)}


def check_url(url):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or not HOST.fullmatch(parts.hostname) or parts.username:
        raise ValueError(f"check URL {url!r}: an https URL with a host name")
    return url


def host_baseline(settings, resolve=None, get=None, podman=None, run=None):
    """This host's own public addresses (IPv4, IPv6) and the egress of its resolver, asked outside every sandbox.
    PODMAN with --remote (a remote engine): asked there, from a plain container of the VPN image (no tunnel), since
    the tunnel's exit is to differ from the engine's address, not from the launcher's."""
    rt = runtime()
    if podman and "--remote" in podman:
        command = [*podman, "run", "--rm", "-i", "--pull=never", "--network", launcher().POD_NETWORK, "--read-only",
                   "--cap-drop=ALL", "--security-opt=no-new-privileges", "--log-driver=none",
                   "--mount", f"type=bind,src={HERE / 'vpn_runtime.py'},dst=/vpn/vpn_runtime.py,ro",
                   "--entrypoint=/usr/bin/python3", VPN_IMAGE, "-I", "/vpn/vpn_runtime.py", "baseline"]
        try:
            done = (run or subprocess.run)(command, input=json.dumps(settings), capture_output=True, text=True,
                                           timeout=120)
            answer = json.loads((done.stdout or "").strip().splitlines()[-1])
        except (OSError, subprocess.SubprocessError, ValueError, IndexError, RecursionError) as exc:
            LOG.warning("vpn", "this host's own addresses could not be asked on the other engine (the VPN's checks "
                               "compare with none)", exc)
            answer = {}
        if isinstance(answer, dict) and answer.get("error"):
            LOG.warning("vpn", f"this host's own addresses on the other engine: {answer.get('error')}")
        return {} if not isinstance(answer, dict) or answer.get("error") else answer
    return rt.baseline(settings, resolve or rt.system_resolver, get or rt.fetch)


def baseline_of(settings, podman=None):
    """host_baseline, from the remote engine when PODMAN names one."""
    return host_baseline(settings, podman=podman) if podman and "--remote" in podman else host_baseline(settings)


def evaluate(profile, tunnel, inside, host):
    """{"failures", "warnings", "notes"} of the checks from inside the namespace against this host's own view."""
    failures, warnings, notes, leaks = [], [], [], []
    tailnet = profile["type"] == "tailscale" and not profile["tailscale"].get("exit_node")
    tor = profile["type"] == "tor"
    provider = profile.get("provider") or "the provider"
    if not tailnet:
        for version in (4, 6):
            got, own = inside.get(f"ipv{version}") or {}, host.get(f"ipv{version}")
            carries, full = tunnel.get(f"ipv{version}"), tunnel.get(f"full{version}")
            label = f"IPv{version}"
            if "ip" in got:
                seen = urllib.parse.urlsplit(got.get("url", "")).hostname or "the echo service"
                if own and got["ip"] == own:
                    leaks.append(f"{label}: the internet sees this host's own address {own}: traffic leaves past "
                                 "the VPN")
                    failures.append(leaks[-1])
                elif not carries:
                    leaks.append(f"{label}: {got['ip']} answered although the VPN carries no {label}: traffic leaves "
                                 "past the VPN")
                    failures.append(leaks[-1])
                elif got.get("vpn") is False:
                    failures.append(f"{label}: the Tor Project says {got['ip']} is not a Tor exit" if tor else
                                    f"{label}: {provider} says {got['ip']} is not one of its VPN exits")
                    if tor:  # behind Tor any other address is traffic past Tor, whether this host's own or not
                        leaks.append(failures[-1])
                elif tor and got.get("vpn") is not True:
                    failures.append(f"{label}: {seen} did not confirm that {got['ip']} is a Tor exit (no "
                                    '"IsTor": true)')
                    # Behind Tor only a confirmed exit counts: an answer without it (an echo service of the
                    # profile's that says no IsTor, while this host's own address is not asked during the run) is
                    # treated as traffic past Tor, so a check during the run stops the run for it as well.
                    leaks.append(failures[-1])
                else:
                    confirmed = " (a Tor exit, says the Tor Project)" if tor else \
                        " (the provider confirms the VPN)" if got.get("vpn") else ""
                    notes.append(f"{label}: {got['ip']} seen by {seen}{confirmed}")
                    if not own and not got.get("vpn"):
                        warnings.append(f"{label}: this host's own public address is unknown, so {got['ip']} could not "
                                        "be compared with it")
            elif got:
                error, kind = got.get("error", "no answer"), got.get("kind")
                if carries and full:
                    said = ([f"{got['attempts']} attempts"] if got.get("attempts") else []) + \
                        (["no time for another before the VPN's start would time out"] if got.get("cut_short") else [])
                    tries = (", " + ", ".join(said)) if said else ""
                    (failures if version == 4 else warnings).append(
                        f"{label}: no connection through the VPN ({error}{tries})")
                elif kind == "blocked":
                    notes.append(f"{label}: blocked ({'the VPN carries none' if not carries else 'the echo services lie outside the tunnel'})")
                else:
                    warnings.append(f"{label}: could not be tested ({error})")
    dns = inside.get("dns") or {}
    interface = tunnel.get("interface")
    if not dns.get("configured"):
        warnings.append("DNS: the profile names no resolver; --dns would use "
                        f"{', '.join(runtime().FALLBACK_DNS)} through the tunnel")
    for server, device in (dns.get("routes") or {}).items():
        if device != interface:
            leaks.append(f"DNS: the resolver {server} is reached over {device or 'no route'}, not through the "
                         f"tunnel {interface}")
            failures.append(leaks[-1])
        answer = (dns.get("answers") or {}).get(server)
        if answer is not True:
            failures.append(f"DNS: the resolver {server} does not answer through the tunnel ({answer})")
    if tor:
        failures += tor_dns_failures(dns)
        dropped = front_dropped(dns)
        if dropped and not any("in front of tor was full" in failure for failure in failures):
            warnings.append(f"DNS: {front_full(dns, dropped)}")
    egress = dns.get("egress") or []
    if egress:
        own = {host.get("ipv4"), host.get("ipv6")} - {None}
        if own & set(egress) and not tailnet:
            text = (f"DNS leak: lookups through the VPN's resolver reach the internet from this host's own address "
                    f"{', '.join(sorted(own & set(egress)))}")
            (failures if tunnel.get("full4") else warnings).append(text)
            if tunnel.get("full4"):
                leaks.append(text)
        elif dns.get("configured") and set(egress) & set(host.get("dns_egress") or []) and not tailnet:
            warnings.append(f"DNS: the VPN's resolver reaches the internet from {', '.join(egress)}, like this host's "
                            "own resolver (does it forward to it?)")
        else:
            notes.append(f"DNS: lookups reach the internet from {', '.join(egress)}")
    elif dns.get("egress_error"):
        notes.append(f"DNS: the leak probe found nothing ({dns['egress_error']})")
    # LEAKS: the failures that mean traffic leaves past the VPN (a check during the run stops the run for them).
    return {"failures": failures, "warnings": warnings, "notes": notes, "leaks": leaks}


def tor_dns_failures(dns):
    """Tor's resolver checks: its DNSPort answers, maps an .onion name into the virtual network, and a lookup sent
    to a resolver outside reaches it as well (the redirect): an outside resolver has no answer for .onion."""
    rt = runtime()
    failures = []
    for server in dns.get("servers") or [rt.TOR_DNS]:
        answer = (dns.get("answers") or {}).get(server)
        if answer is not True:
            failures.append(f"DNS: the resolver {server} does not answer (tor's DNSPort; {answer})")
    network = ipaddress.ip_network(rt.TOR_VIRTUAL_NET)
    onion = dns.get("onion") or {}
    dropped = front_dropped(dns)
    for where, what in (("tor", f"tor's DNSPort {rt.TOR_DNS}"),
                        ("outside", f"a lookup sent to {rt.OUTSIDE_RESOLVER} (it must reach tor's DNSPort too)")):
        got = onion.get(where)
        mapped = isinstance(got, list) and bool(got) and all(
            ipaddress.ip_address(address) in network for address in got)
        if not mapped:
            failures.append(f"DNS: {what} did not map {rt.ONION_PROBE[:16]}....onion into {network} "
                            f"({', '.join(got) if isinstance(got, list) and got else got or 'no answer'})"
                            + (f"; {front_full(dns, dropped)}" if where == "outside" and dropped else ""))
    return failures


def front_dropped(dns):
    """The questions the resolver in front of tor dropped for want of a place since the last check (the
    container's "dns.front"), 0 where it says none or nothing readable."""
    front = dns.get("front") if isinstance(dns, dict) else None
    dropped = front.get("dropped") if isinstance(front, dict) else None
    return dropped if isinstance(dropped, int) and not isinstance(dropped, bool) and 0 < dropped < 1 << 40 else 0


def front_full(dns, dropped):
    limit = (dns.get("front") or {}).get("limit")
    places = f"its {limit} places" if isinstance(limit, int) and not isinstance(limit, bool) else "its places"
    return (f"the resolver in front of tor was full: the sandbox's own lookups (--dns) filled {places}, and "
            f"{dropped} questions were dropped since the last check. That is no leak: the kill switch holds, and "
            "the VPN container's own lookups go to tor's DNSPort directly")


def endpoint_text(endpoint):
    host = endpoint["host"]
    return f"[{host}]:{endpoint['port']}" if ":" in host else f"{host}:{endpoint['port']}"


def describe(profile):
    """Short facts of a profile, for list, show, the plan and the logs; never a secret."""
    kind = profile["type"]
    facts = {"profile": profile["name"], "type": kind, "provider": profile.get("provider") or "generic",
             "dns": list(profile.get("dns") or [])}
    if kind == "wireguard":
        wireguard = profile["wireguard"]
        allowed = [n for peer in wireguard["peers"] for n in peer["allowed_ips"]]
        families = {ipaddress.ip_interface(a).version for a in wireguard["addresses"]}
        full4 = 4 in families and runtime().covers_all(allowed, 4)
        facts.update({"interface": "wg0 (the kernel's WireGuard, else wireguard-go)",
                      "endpoints": [endpoint_text(p["endpoint"]) for p in wireguard["peers"] if p.get("endpoint")],
                      "addresses": wireguard["addresses"], "public_key": profile.get("public_key"),
                      "tunnel": "full" if full4 else "split", "ipv6": 6 in families,
                      "allowed_ips": allowed})
    elif kind == "openvpn":
        openvpn = profile["openvpn"]
        facts.update({"interface": "tun0 (OpenVPN)", "endpoints": [f"{r['host']}:{r['port']}/{r['proto']}"
                                                                   for r in openvpn["remotes"]],
                      "tunnel": "full" if openvpn.get("full", True) else "split (the server's routes)",
                      "ipv6": "if the server gives the tunnel an IPv6 address"})
        if not facts["dns"]:
            facts["dns"] = "pushed by the server"
    elif kind == "tor":
        rt, tor = runtime(), profile["tor"]
        count = int(tor.get("bridges") or 0)
        kinds = ", ".join(tor.get("transports") or []) or "plain"
        facts.update({"interface": f"none: tor's TransPort 127.0.0.1:{rt.TOR_TRANS_PORT} and DNSPort {rt.TOR_DNS}:53",
                      "endpoints": [f"{count} bridge{'s' if count != 1 else ''} ({kinds})"] if count
                      else ["the Tor network"],
                      "tunnel": "transparent: every TCP connection through Tor; UDP other than DNS dropped, IPv6 "
                                "blocked", "transparent": True, "ipv6": False, "dns": [rt.TOR_DNS],
                      "socks": f"127.0.0.1:{rt.TOR_SOCKS_PORT} (socks5h; what goes through it passes the connection "
                               "proxy by)" if tor.get("socks") else "off",
                      "onion": f".onion names resolve into {rt.TOR_VIRTUAL_NET} and connect through Tor",
                      "bridges": count, "exit_country": list(tor.get("exit_country") or []) or "any",
                      "bootstrap": bootstrap_text(profile)})
    else:
        tailscale = profile["tailscale"]
        facts.update({"interface": "tailscale0 (tailscaled)",
                      "endpoints": [tailscale.get("login_server") or "the Tailscale coordination server"],
                      "tunnel": f"exit node {tailscale['exit_node']}" if tailscale.get("exit_node") else
                      "tailnet only (other connections follow the sandbox's own rules)",
                      "tailnet_allow": tailscale.get("tailnet_allow", []), "ephemeral": tailscale.get("ephemeral", False),
                      "dns": list(profile.get("dns") or [runtime().QUAD100])})
    facts["settings"] = editable(profile)
    return facts


def editable(profile):
    """What `vpn set` changes of PROFILE, as it is now: {option name without --: value} - names of secrets, hosts,
    countries; never a key. (What the app's and the web's Edit… fill in.)"""
    kind = profile["type"]
    section = profile.get(kind) or {}
    found = {"provider": profile.get("provider")}
    if kind == "openvpn":
        found["auth-secret"] = section.get("auth_secret")
    elif kind == "tailscale":
        found.update({"auth-key-secret": section.get("auth_key_secret"), "exit-node": section.get("exit_node"),
                      "login-server": section.get("login_server"), "hostname": section.get("hostname")})
    elif kind == "tor":
        found["exit-country"] = ",".join(section.get("exit_country") or []) or None
        found.update({key.replace("_", "-"): section.get(key) for key in BOOTSTRAP_OPTIONS})
    if isinstance(profile.get("mullvad"), dict):
        found["account-secret"] = profile["mullvad"].get("account_secret")
    return found


# --- the VPN container ------------------------------------------------------------------------------------------

def openvpn_config(store, config_file):
    """The text of an OpenVPN profile's configuration (NAME.ovpn: the client's key and certificates in it), opened in
    this process's memory - sealed with the secret store's key since 0.1.98; locked: asked on a terminal, else the
    message says how to unlock. A plain one from before is sealed now when that needs nobody (secret_store.py)."""
    path = profiles_dir() / config_file
    name = f"vpn/{config_file}"
    data, sealed = store.read_file(path, name)
    if not sealed:
        store.seal_on_use(path, name)
    return data.decode("utf-8", "replace")


def payload(profile, action, names=(), bypass=(), tor_browser=False, dns_lists=None):
    """The VPN container's standard input: the profile, its secrets, the names to resolve, the checks; BYPASS (a Tor
    profile's --vpn-bypass-tcp targets, "ADDRESS:PORT") for the kill switch; TOR_BROWSER (a Tor profile's start with
    --browser torbrowser): tor opens Tor Browser's SocksPort."""
    store, kind, values = secret_store(), profile["type"], {}

    def secret(name, what):
        value = store.get(name)
        if value is None:
            raise ValueError(f"VPN profile {profile['name']}: the secret {name} ({what}) is missing; add the profile "
                             "again (sandbox-ai vpn add ...) or keep it with: sandbox-ai secrets set " + name)
        return value

    if kind == "wireguard":
        values["private_key"] = secret(profile["wireguard"]["private_key_secret"], "the private key")
        values["preshared_keys"] = {index: secret(name, "a preshared key")
                                    for index, name in (profile["wireguard"].get("preshared_key_secrets") or {}).items()}
    elif kind == "openvpn":
        openvpn = profile["openvpn"]
        values["openvpn_config"] = openvpn_config(store, openvpn["config_file"])
        if not blocks_closed_plainly(values["openvpn_config"]):  # (one imported before the check of parse_openvpn)
            raise ValueError(f"VPN profile {profile['name']}: a block of its OpenVPN configuration holds a '<', which "
                             "could end it early and smuggle in directives; add the profile again from its file "
                             "(sandbox-ai vpn add ... --openvpn FILE), which refuses such a file")
        if openvpn.get("auth_secret"):
            user, sep, password = secret(openvpn["auth_secret"], "user name and password").partition(":")
            if not sep or not user:
                raise ValueError(f"the secret {openvpn['auth_secret']} must hold USER:PASSWORD")
            values["openvpn_auth"] = f"{user}\n{password}"
        elif openvpn.get("auth"):
            raise ValueError(f"VPN profile {profile['name']} needs a user name and password: add it again with "
                             "--auth-secret SECRET")
    elif kind == "tor":
        if profile["tor"].get("bridges_secret"):
            values["tor_bridges"] = secret(profile["tor"]["bridges_secret"], "the bridge lines")
    else:
        if profile["tailscale"].get("auth_key_secret"):
            values["tailscale_auth_key"] = secret(profile["tailscale"]["auth_key_secret"], "the auth key")
    public = {key: value for key, value in profile.items() if key not in ("created",)}
    return {"version": 1, "action": action, "profile": public, "secrets": values, "resolve": list(names),
            "checks": check_settings(profile),
            **({"bypass": [dict(zip(("address", "port"), runtime().bypass_target(value))) for value in bypass]}
               if bypass else {}),
            **({"tor_browser": True} if tor_browser and kind == "tor" else {}),
            # the DNS blocklists the start ticked: a Tor start's resolver refuses their names (vpn_runtime.DnsBlock)
            **({"dns_lists": dns_lists} if dns_lists and kind == "tor" else {})}


def dns_list_hit(a, event):
    """A name the resolver in front of tor refused for a DNS blocklist (vpn_runtime.DnsBlock): one record of the run's
    egress-denied.jsonl, as the supervisor's own DNS stub writes it - the safeguard "dns-list" shows it."""
    try:
        fields = {key: str(event.get(key))[:253] for key in ("list", "list_name", "category", "matched", "asker", "via")
                  if event.get(key) is not None}
        host = str(event.get("host") or "")[:253]
        hits = event.get("hits") if isinstance(event.get("hits"), int) and event["hits"] > 0 else 1
        record = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "host": host,
                  "reason": f"on the DNS blocklist {fields.get('list_name') or fields.get('list')} "
                            f"({fields.get('category')})", "dns_list": {**fields, "host": host, "hits": hits}}
        log_dir = Path(a.log_dir).expanduser()
        if log_dir.is_dir():
            runtime_ = launcher().RUNTIME
            runtime_.append_record(log_dir / "egress-denied.jsonl", (json.dumps(record) + "\n").encode(), 0o600)
    except (OSError, ValueError, AttributeError):
        pass  # (a record that cannot be written never stops the run)


def image(profile):
    """The image of PROFILE's container: Tor's own for a Tor profile, the VPN image for every other type."""
    return TOR_IMAGE if profile["type"] == "tor" else VPN_IMAGE


def build_command(profile_or_image):
    """The command that builds the image of a profile (or the image named)."""
    name = profile_or_image if isinstance(profile_or_image, str) else image(profile_or_image)
    return "sandbox-ai build tor" if name == TOR_IMAGE else "sandbox-ai build vpn"


def container_command(podman, name, profile, action="serve", pod=None, network=None, labels=(), lend=None,
                      dns_lists=None):
    """podman run for the VPN container: only NET_ADMIN (NET_RAW too for tailscaled) and /dev/net/tun, a read-only
    image, nothing of the host but the runtime script and (Tailscale) the profile's own state. No secret is part of
    it: they follow on standard input. Tor needs no tun device; it binds port 53 (NET_BIND_SERVICE) as root and
    then becomes debian-tor (SETUID, SETGID), whose data directory is a tmpfs of its own. LEND (lend_mount): the
    folder of a start's lent tunnel - ("lender", RUN) for the start's own, ("borrower", RUN) for one of its MCP
    servers', which has no tunnel (no tun device) and binds its relay's resolver on port 53 (NET_BIND_SERVICE).
    DNS_LISTS: the folder of the DNS blocklists the start ticked (a Tor start's resolver refuses their names), mounted
    read-only."""
    tor = profile["type"] == "tor"
    borrower = bool(lend) and lend[0] == "borrower"
    command = [*podman, "run", "--rm", "-i", "--pull=never", "--name", name, "--user=0:0", "--read-only",
               "--cap-drop=ALL", "--cap-add=NET_ADMIN", *([] if tor or borrower else ["--device=/dev/net/tun"]),
               "--security-opt=no-new-privileges",
               "--log-driver=none", "--tmpfs=/run:rw,nosuid,nodev,mode=0755", "--tmpfs=/tmp:rw,nosuid,nodev"]
    if borrower:
        command.append("--cap-add=NET_BIND_SERVICE")
    elif tor:
        # The data directory: a tmpfs of its own that the runtime gives to debian-tor (CHOWN) before tor starts -
        # Podman's --tmpfs takes no uid= or gid= option ("unknown mount option").
        command += ["--cap-add=SETUID", "--cap-add=SETGID", "--cap-add=NET_BIND_SERVICE", "--cap-add=CHOWN",
                    "--tmpfs=/var/lib/tor:rw,nosuid,nodev,noexec,mode=0700"]
    if profile["type"] == "tailscale" and not borrower:  # (a borrower has no node: never the node's state)
        command.append("--cap-add=NET_RAW")
        if profile["tailscale"].get("ephemeral"):
            command.append("--tmpfs=/var/lib/tailscale:rw,nosuid,nodev,mode=0700")
        else:
            command += ["--mount", f"type=bind,src={tailscale_state(profile)},dst=/var/lib/tailscale,rw"]
    if lend:
        command += lend_mount(lend[1], lend[2] if len(lend) > 2 else False, lender=not borrower)
    if dns_lists and tor and not borrower:
        command += ["--mount", f"type=bind,src={dns_lists},dst={runtime().DNS_LISTS_DIR},ro"]
    command += ["--pod", pod] if pod else ["--network", network or "none"]
    # Every VPN container names its profile: `vpn rotate` finds whatever uses it (agents, MCP servers, orphans).
    for label in [f"sandbox-ai.vpn-profile={profile['name']}", *labels]:
        command += ["--label", label]
    command += ["--mount", f"type=bind,src={HERE / 'vpn_runtime.py'},dst=/vpn/vpn_runtime.py,ro",
                "--entrypoint=/usr/bin/python3", image(profile), "-I", "/vpn/vpn_runtime.py", action]
    return command


def podman_run(command, **kwargs):
    """Every podman call but the VPN container itself (tests record them); each with its line in launcher.log."""
    words = [part for part in command[1:] if not str(part).startswith("-")][:2]
    return LOG.run("vpn", f"the VPN's podman {' '.join(map(str, words))}", command, runner=subprocess.run,
                   stdin=subprocess.DEVNULL, **kwargs)


def tailscale_state(profile):
    return state_dir(profile["name"]) / "tailscale"


# Whether one profile may run in several sandboxes at once (sessions, MCP servers' own VPNs, the members of a team):
# the lock below, `sandbox-ai team start` and the app's team dialog say the same.
#   shared  Tor (each sandbox starts a Tor of its own: its own circuits, its own exit) and an ephemeral Tailscale
#           profile (a new node per start)
#   once    WireGuard - Mullvad's profiles too - and a persistent Tailscale node: a second start is refused, naming the
#           run that holds it. A start's own MCP servers behind it are no second start: the start lends them its
#           tunnel (lends, below; vpn_runtime "the start's tunnel, lent") - one key, one tunnel.
#   ask     OpenVPN: a second start goes on with a warning (a team asks first: team start --allow-shared-openvpn)
SHARING_WHY = {
    "tor": "each sandbox starts a Tor of its own (its own circuits and its own exit)",
    "wireguard": "a WireGuard key works in one sandbox at a time: the same key twice gets the same tunnel address, and "
                 "the server sends that address's packets to whichever tunnel spoke last, so both tunnels break",
    "openvpn": "many OpenVPN servers take one account or certificate once: a second connection ends the first, unless "
               "the server allows it twice (duplicate-cn)",
    "tailscale": "a Tailscale node runs once at a time",
}
SHARING_FIX = {
    "wireguard": "give each sandbox a profile of its own (Mullvad allows several devices per account, each with a key "
                 "of its own: sandbox-ai vpn add NAME2 --mullvad), or use Tor (sandbox-ai vpn add NAME --tor)",
    "openvpn": "give each sandbox a profile of its own if the first tunnel drops",
    "tailscale": "add an ephemeral profile for parallel use: vpn add ... --ephemeral",
}


def sharing(profile):
    """"shared", "once" or "ask": whether PROFILE may run in several sandboxes at once (see SHARING_WHY)."""
    kind = profile["type"]
    if kind == "tor" or kind == "tailscale" and (profile.get("tailscale") or {}).get("ephemeral"):
        return "shared"
    return "ask" if kind == "openvpn" else "once"


def sharing_text(profile):
    """(why, what to do instead or "") of PROFILE in several sandboxes at once."""
    if profile["type"] == "tailscale" and sharing(profile) == "shared":
        return "an ephemeral Tailscale profile is a new node in each sandbox", ""
    return SHARING_WHY[profile["type"]], SHARING_FIX.get(profile["type"], "")


# --- a start's tunnel, lent to its own MCP servers ----------------------------------------------------------------
#
# A profile that runs in one sandbox at a time (sharing "once") would be the same key twice if a networked MCP server
# of the start brought up a tunnel of its own beside the agent's. Instead the start's VPN container (agent_up) lends
# its tunnel through a Unix socket in lend_socket_dir(RUN) - mounted into it and into its servers' VPN containers only,
# a folder among the private paths no workspace or mount may show (check_paths) - and each such server's VPN container
# borrows it: no tunnel, no key, a kill switch through which nothing leaves but over loopback, and a relay to the
# lender (vpn_runtime.Lender, Borrower). The server's own sandbox, its firewall and its rules stay its own; only its
# way out is the start's tunnel. When the start ends, its VPN container and the lender go: the servers reach nothing,
# their VPN containers end, and the launcher stops them (mcp.stop_lent).
#
# lend_dir(RUN) is the run's own folder, the user's alone: in it the folder of the socket (LEND_SOCKET_DIR: what the
# VPN containers mount - macOS and --podman-url: a Podman volume instead, lend_volume), the run's token
# (LEND_TOKEN_FILE: 256 random bits made for each run, never mounted anywhere; the start's launcher hands it to its
# lender, each server's launcher reads it here and hands it to its borrower - on standard input with the secrets,
# never in the environment, a command line or a log - and the lender serves no request without it), and, where the
# lender could not start for a start that had no such server then, why (LEND_REFUSED_FILE: a server attached to that
# run later is refused with it). The start's launcher holds a lock in the folder while it runs (hold_lend_folder:
# LEND_LOCK_FILE, a lock on a file as the profile's own is - it goes with the launcher's process, however that ends),
# which is how `sandbox-ai gc` tells a folder a killed start left behind from one in use (lend_leftovers).
RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
LEND_SOCKET_DIR = "socket"
LEND_TOKEN_FILE = "token"
LEND_REFUSED_FILE = "not-lent"
LEND_LOCK_FILE = "lock"
LEND_ROOT_LOCK = ".lock"  # in lend_root(): no run's name (RUN_ID)
LEND_VOLUME_PREFIX = "sandbox-ai-lend-"


def lends(profile):
    """Whether a start behind PROFILE lends its tunnel to its own networked MCP servers (instead of each bringing up
    one of its own): a profile that runs once at a time and is a way out for a server (egress_problem: a Tailscale
    profile without an exit node carries only the tailnet)."""
    return isinstance(profile, dict) and profile.get("type") != "tor" and sharing(profile) == "once" and \
        egress_problem(profile) is None


def check_run(run):
    if not isinstance(run, str) or not RUN_ID.fullmatch(run):
        raise ValueError(f"not a run's name: {str(run)[:40]!r}")
    return run


def lend_dir(run):
    """The host folder of the run RUN's lent tunnel (the folder of its socket, its token): below the VPN's private
    state (private_paths)."""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return data / "sandbox-ai" / "vpn" / ".lend" / check_run(run)


def lend_socket_dir(run):
    """The folder of the run RUN's lent tunnel that its VPN containers mount (the lender's socket): in lend_dir(RUN),
    beside the token - which no container ever sees as a file."""
    return lend_dir(run) / LEND_SOCKET_DIR


def lend_volume(run):
    """macOS: the Podman volume of the run RUN's lent tunnel (a socket does not cross podman machine's shared
    folders; the start's and its servers' VPN containers all run in the machine's VM)."""
    return f"{LEND_VOLUME_PREFIX}{check_run(run)}"


def lend_mount(run, machine=False, lender=False):
    """The --mount of the run RUN's lent tunnel for a VPN container: the lender's writable, a borrower's read-only
    (it connects to the socket; it cannot replace it)."""
    target = runtime().LEND_DIR
    if machine:
        return ["--mount", f"type=volume,src={lend_volume(run)},dst={target}" + ("" if lender else ",ro")]
    return ["--mount", f"type=bind,src={lend_socket_dir(run)},dst={target}" + ("" if lender else ",ro")]


def lends_by_volume(a):
    """Whether the start A's lent tunnel lies in a Podman volume (lend_volume) instead of a folder of this host: on
    macOS (podman machine's VM) and with a Podman engine elsewhere (--podman-url), where its VPN containers run."""
    return bool(launcher().on_machine(a) or getattr(a, "podman_url", None))


NOT_LENDING = "it has ended, or it began before its tunnel was lent (restart it); the server comes up with a start " \
              "that runs"


def lent_tunnel_problem(run, machine=False):
    """Why the run RUN does not lend its tunnel now, or None while it does: its lender could not start (the start
    went on without it and wrote down why: note_not_lent), or nothing of it is there (no token, no socket: it has
    ended). In a volume (MACHINE) the socket is out of this host's sight: with the token there, the server's VPN
    container finds it, or says that it is not there."""
    try:
        directory = lend_dir(run)
    except ValueError as exc:
        return str(exc)
    try:
        note = read_private(directory / LEND_REFUSED_FILE, 2000).strip()
    except ValueError:
        note = None
    if note is not None:
        return (f"its VPN container could not lend the tunnel when it started ({launcher().printable(note)[:400]}); "
                "restart that start for a server that reaches the network")
    try:
        lend_token(run)
    except ValueError:
        return NOT_LENDING
    if machine:
        return None
    try:
        if stat.S_ISSOCK((lend_socket_dir(run) / runtime().LEND_SOCKET.name).lstat().st_mode):
            return None
    except OSError:
        pass
    return NOT_LENDING


def lent_tunnel_up(run, machine=False):
    """Whether the run RUN lends its tunnel now (lent_tunnel_problem finds nothing)."""
    return lent_tunnel_problem(run, machine) is None


def note_not_lent(run, why):
    """The run RUN goes on without lending its tunnel: WHY, kept in its folder for whoever would borrow it later
    (lent_tunnel_problem)."""
    write_private(lend_dir(run) / LEND_REFUSED_FILE, str(why)[:1000] + "\n")


def new_lend_token(run):
    """The token of the run RUN's lent tunnel, made now: 256 random bits, kept in the run's folder as a file only
    this user reads (0400; made anew, never through a link) - where the launchers of the run's servers read it
    (lend_token). The folder its VPN containers mount lies beside it: no container sees the file."""
    token = secrets.token_hex(32)
    fd = os.open(lend_dir(run) / LEND_TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    try:
        os.write(fd, token.encode())
    finally:
        os.close(fd)
    return token


def lend_token(run):
    """The token of the run RUN's lent tunnel, for the launcher of one of its servers; ValueError when RUN lends no
    tunnel now (no such file), or the file is not this user's own private one or holds no token - never showing what
    it holds."""
    path = lend_dir(run) / LEND_TOKEN_FILE
    try:
        return runtime().lend_token(read_private(path, 256).strip())
    except ValueError as exc:
        why = str(exc) if str(path) in str(exc) else f"{path} holds no token"
        raise ValueError(f"the run {run} does not lend its tunnel now ({why}): {NOT_LENDING}") from None


def lend_root():
    """The folder of the lent tunnels' folders (lend_dir of each run)."""
    return lend_dir("x").parent


@contextlib.contextmanager
def lend_root_lock(make=False):
    """One at a time among the lent tunnels' folders - a start making its own (prepare_lending), gc removing what
    killed starts left (lend_leftovers) - so that a folder gc found left over is never one a start makes anew in that
    moment. Yields whether the folder is there (MAKE: made as needed, a folder of this user alone and never a link;
    else one that is a link counts as not there: nothing is done through it)."""
    above = lend_root()
    if make:
        above.parent.mkdir(parents=True, exist_ok=True)  # (the VPNs' state folder: as it is)
        if above.is_symlink():
            raise ValueError(f"{above} is a link: the folder of the lent tunnels must be a folder of its own; "
                             "remove it")
        private_dir(above)
    try:
        if above.is_symlink():
            raise OSError("a link")
        fd = os.open(above / LEND_ROOT_LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    except OSError as exc:
        if make:
            raise ValueError(f"{above} cannot be locked ({exc.strerror or exc}): the start's tunnel is not lent "
                             "through it") from None
        yield False
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield True
    finally:
        os.close(fd)


def hold_lend_folder(directory):
    """The lock the start's launcher holds in its lent tunnel's folder DIRECTORY while it runs (LEND_LOCK_FILE: it
    goes with the launcher's process, however that ends): its descriptor. `sandbox-ai gc` never removes a folder
    whose lock is held (lend_leftovers)."""
    try:
        fd = os.open(Path(directory) / LEND_LOCK_FILE, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    except OSError as exc:
        raise ValueError(f"{directory} cannot be held ({exc.strerror or exc}): the tunnel is not lent through "
                         "it") from None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        raise ValueError(f"{directory} is in use by another start of this run's name: the tunnel is not lent "
                         "through it") from None
    return fd


def lend_folder_held(directory):
    """Whether a launcher that runs holds the lent tunnel's folder DIRECTORY (hold_lend_folder's lock)."""
    try:
        fd = os.open(Path(directory) / LEND_LOCK_FILE, os.O_RDWR | os.O_NOFOLLOW)
    except OSError:
        return False  # no folder, or none a start holds (its lock is made with it)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return True
    finally:
        os.close(fd)  # (closing drops the lock taken just now)
    return False


def prepare_lending(a, podman, cleanup):
    """The folder of the start A's lent tunnel (macOS: and the volume of its socket), made now, held (hold_lend_folder)
    and gone with the start (CLEANUP), and the run's token (new_lend_token): (the lend_mount for the start's VPN
    container, the token for its lender). What a killed start of this run's name left goes; a folder another start
    holds - one that runs - is never made anew (its lender's socket and its token would go)."""
    run, machine = check_run(a.run_id), lends_by_volume(a)
    with lend_root_lock(make=True):
        if lend_folder_held(lend_dir(run)):
            raise ValueError(f"the run {run} runs already and lends its tunnel ({lend_dir(run)} is held by its "
                             "launcher): not started twice")
        directory = lend_folder(run)
        held = hold_lend_folder(directory)
    cleanup.callback(os.close, held)  # (after the folder went: callbacks run last in, first out)
    cleanup.callback(shutil.rmtree, directory, True)
    if machine:
        def remove_volume():
            with contextlib.suppress(OSError, subprocess.SubprocessError):  # (gc removes what stays behind)
                podman_run([*podman, "volume", "rm", "--force", lend_volume(run)], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cleanup.callback(remove_volume)
    token = new_lend_token(run)
    a.vpn_lends = True
    return ("lender", run, machine), token


def not_lent(a, profile, ready, required, say):
    """The start A's VPN container came up without lending its tunnel (its "ready" says why): with servers that need
    it now (REQUIRED) the start is refused; else it goes on - its own network needs no lender - with a warning, and
    the reason is kept for a server attached to it later (note_not_lent: refused with it)."""
    why = launcher().printable(str((ready.get("tunnel") or {}).get("lend_error") or
                                   "its VPN container did not say why"))[:300]
    if required:
        raise ValueError(f"the tunnel of the VPN {profile['name']} could not be lent to the start's MCP servers "
                         f"({why}): they would reach nothing")
    a.vpn_lends = False
    note_not_lent(a.run_id, why)
    message = (f"the tunnel of {profile['name']} is not lent to MCP servers ({why}). The start goes on - its own "
               "network is not affected - but an MCP server that reaches the network cannot be attached to it while "
               "it runs (sandbox-ai mcp attach NAME START --live, sandbox-ai mcp start NAME --for START): restart "
               "the start for that")
    LOG.warning("vpn", f"run {a.run_id}: {message}")
    say(f"warning: {message}")


def lend_leftovers(alive, volumes=None, remove=True):
    """What killed starts left of their lent tunnels (`sandbox-ai gc`): the folders in lend_root() - and, with VOLUMES
    (the podman command, where the sockets lie in Podman volumes: macOS), the volumes sandbox-ai-lend-RUN - of runs
    that have ended. Removed unless REMOVE is False; the runs' names. Never one of a live run: not a folder whose
    lock a launcher holds (hold_lend_folder), not one whose run ALIVE(run) says still runs or cannot be judged
    (asked before the lock is taken: it may ask Podman), and a volume is removed without --force, which Podman
    refuses while a container uses it. Only a run's name is ever touched, and never through a link."""
    root = lend_root()
    try:
        folders = {entry.name for entry in os.scandir(root) if RUN_ID.fullmatch(entry.name)}
    except OSError:
        folders = set()
    listed = {}
    if volumes is not None:
        try:
            done = podman_run([*volumes, "volume", "ls", "--format", "{{.Name}}"], capture_output=True, text=True,
                              timeout=60, check=False)
            names = done.stdout.split() if done.returncode == 0 else []
        except (OSError, subprocess.SubprocessError):
            names = []
        for name in names:
            run = name[len(LEND_VOLUME_PREFIX):]
            if name.startswith(LEND_VOLUME_PREFIX) and RUN_ID.fullmatch(run):
                listed[run] = name
    ended = sorted(run for run in folders | set(listed) if not alive(run))
    found = []
    with lend_root_lock() as there:
        for run in ended:
            path = root / run
            if there and (path.is_symlink() or path.exists()):
                if path.is_symlink() or not path.is_dir():
                    if remove:  # (what is no folder is never followed: the entry itself goes)
                        with contextlib.suppress(OSError):
                            path.unlink()
                else:
                    try:
                        if os.lstat(path).st_uid != os.getuid():
                            continue
                    except OSError:
                        continue
                    if lend_folder_held(path):
                        continue  # its start runs (none begins meanwhile: this holds the lock above)
                    if remove:
                        shutil.rmtree(path, ignore_errors=True)
            elif run not in listed:
                continue  # gone meanwhile
            if run in listed and remove:
                with contextlib.suppress(OSError, subprocess.SubprocessError):
                    podman_run([*volumes, "volume", "rm", listed[run]], capture_output=True, text=True, timeout=60,
                               check=False)
            found.append(run)
    if found:
        LOG.info("vpn", f"lent tunnels of ended runs {'removed' if remove else 'found'}: {', '.join(found)}")
    return found


def lend_folder(run):
    """lend_dir(RUN) made anew: a folder of this user alone (0700) with nothing in it but the empty folder of its
    socket (lend_socket_dir, 0700) - what a killed start of this name left goes - and never a link: the lender's
    container mounts the socket's folder writable, and whoever reaches its socket reaches the internet through the
    tunnel, so neither it nor the folders above it are ones that lead elsewhere (a link in its place is removed, not
    followed; the folder above as a link is refused)."""
    directory = lend_dir(run)
    above = directory.parent
    above.parent.mkdir(parents=True, exist_ok=True)  # (the VPNs' state folder: as it is)
    if above.is_symlink():
        raise ValueError(f"{above} is a link: the folder of the lent tunnels must be a folder of its own; remove it")
    private_dir(above)
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        directory.unlink()
    else:
        shutil.rmtree(directory, ignore_errors=True)
    directory.mkdir(mode=0o700, exist_ok=True)
    sockets = directory / LEND_SOCKET_DIR
    sockets.mkdir(mode=0o700, exist_ok=True)
    for place in (above, directory, sockets):
        info = place.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise ValueError(f"{place} is not a folder of yours: the start's tunnel is not lent through it")
    directory.chmod(0o700)
    sockets.chmod(0o700)
    return directory


def lent_agent_rules(dns_open, proxy_uid):
    """Lines for the top of the output chain of a sandbox behind a borrowed tunnel (a command server's or helper's):
    the relay's port takes only what its redirect handed it from the connection proxy (whose connections the proxy
    checked), never the sandbox's programs directly; its resolver only when the start allows DNS (--dns,
    --egress-all-allow) - as with Tor (tor_agent_rules)."""
    rt = runtime()
    rules = [f"ct status dnat ip daddr 127.0.0.1 tcp dport {rt.BORROW_PORT} meta skuid {int(proxy_uid)} accept",
             f"ip daddr 127.0.0.1 tcp dport {rt.BORROW_PORT} drop"]
    if not dns_open:
        rules.append(f"ip daddr {rt.BORROW_DNS} drop")
    return rules


def holder_path(profile):
    return state_dir(profile["name"]) / ".holder"


def held_by(profile):
    """Who holds PROFILE's lock ("the session review-claude, PID 4711"), as its holder wrote it; None if unknown."""
    try:
        data = json.loads(read_private(holder_path(profile), 4096))
        text = f"{str(data['holder'])[:200]}, PID {int(data['pid'])}"
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    return launcher().printable(text)


def profile_holder(profile):
    """Who holds PROFILE now (held_by, else "another sandbox"), or None when nobody does - asked without keeping it."""
    if sharing(profile) == "shared":
        return None
    try:
        fd = os.open(state_dir(profile["name"]) / ".lock", os.O_RDWR | os.O_NOFOLLOW)
    except OSError:
        return None  # never locked
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return held_by(profile) or "another sandbox"
    finally:
        os.close(fd)  # (closing drops the lock taken just now)
    return None


def holder_of(a):
    """What a start A is, for the lock's holder: "the session NAME", else its run."""
    name = getattr(a, "session", None) or getattr(a, "name", None)
    pod = str(getattr(a, "pod_name", None) or "")
    if pod.startswith("agent-mcp-"):  # (mcp.py names a command server's pod so)
        return f"the MCP server {pod[len('agent-mcp-'):]}"
    if getattr(a, "helper_of", None):
        return f"the helper {a.helper_of}"
    if name:
        return f"the session {name}"
    return f"a {getattr(a, 'agent', 'sandbox')} run {getattr(a, 'run_id', None) or ''}".strip()


@contextlib.contextmanager
def profile_lock(profile, holder=None, say=None):
    """One profile in one sandbox at a time where it cannot be in two (sharing: WireGuard - Mullvad too - and a
    persistent Tailscale node, whose key or node state is one): a second start is refused, naming the run that holds
    it (HOLDER, "the session NAME", is written beside the lock). OpenVPN goes on with a warning (SAY); Tor and an
    ephemeral Tailscale profile are each their own."""
    kind = sharing(profile)
    if kind == "shared":
        yield
        return
    directory = private_dir(tailscale_state(profile)).parent if profile["type"] == "tailscale" else \
        private_dir(state_dir(profile["name"]))
    fd = os.open(directory / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    owned = False
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            owned = True
        except BlockingIOError:
            who = held_by(profile)
            where = f"another sandbox ({who})" if who else "another sandbox"
            why, fix = sharing_text(profile)
            if kind == "once":
                LOG.warning("vpn", f"the start is refused: VPN profile {profile['name']} is in use by {where}")
                raise ValueError(f"VPN profile {profile['name']} is in use by {where}; {why} ({fix})") from None
            message = f"VPN profile {profile['name']} (OpenVPN) is in use by {where} as well: {why}; {fix}"
            LOG.warning("vpn", message)
            (say or (lambda text: print(f"sandbox-ai vpn: {text}", file=sys.stderr)))(message)
        if owned:
            with contextlib.suppress(OSError):
                write_private(holder_path(profile), json.dumps({"holder": str(holder or "a sandbox")[:200],
                                                                "pid": os.getpid()}))
        try:
            yield
        finally:
            if owned:
                with contextlib.suppress(OSError):
                    holder_path(profile).unlink()
    finally:
        os.close(fd)


def log_progress(message):
    """What the VPN container says while it comes up, in launcher.log: Tor's bootstrap that stalled and is tried
    again a warning, its 100% (and with which attempt) and the start of each step INFO, its percentages DEBUG."""
    text = runtime().redact(message)[:400]
    if text.startswith("Tor bootstrap "):
        LOG.warning("vpn", text)
    elif text.startswith("tor: bootstrapped 100%") or not text.startswith("tor: "):
        LOG.info("vpn", f"the container says: {text}")
    else:
        LOG.debug("vpn", f"the container says: {text}")


class Tunnel:
    """A running VPN container: the payload goes to its standard input, which stays open as long as the tunnel
    should live; events come back on its standard output."""

    def __init__(self, command, data, say=None):
        self.say = say or (lambda text: print(f"sandbox-ai vpn: {text}", file=sys.stderr))
        self.errors = tempfile.TemporaryFile()
        self.image = TOR_IMAGE if TOR_IMAGE in command else VPN_IMAGE
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors)
        self.buffer = b""
        try:
            self.process.stdin.write(json.dumps(data).encode() + b"\n")
            self.process.stdin.flush()
        except BrokenPipeError:
            pass  # wait_ready reports why it ended

    def next_event(self, deadline):
        while b"\n" not in self.buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError("the VPN did not come up in time")
            if select.select([self.process.stdout], [], [], min(remaining, 1))[0]:
                chunk = os.read(self.process.stdout.fileno(), 65536)
                if not chunk:
                    return None
                self.buffer += chunk
            elif self.process.poll() is not None and not select.select([self.process.stdout], [], [], 0)[0]:
                return None
        line, _, self.buffer = self.buffer.partition(b"\n")
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):  # (RecursionError: nested deeper than Python reads)
            return {"event": "progress", "message": line.decode("utf-8", "replace")[:300]}
        return event if isinstance(event, dict) else {"event": "progress", "message": str(event)[:300]}

    def wait_ready(self, timeout=READY_TIMEOUT):
        deadline = time.monotonic() + timeout
        while True:
            event = self.next_event(deadline)
            if event is None:
                with contextlib.suppress(subprocess.TimeoutExpired):  # (output closed, still alive: close() ends it)
                    self.process.wait(timeout=10)
                self.errors.seek(0)
                tail = runtime().redact(self.errors.read()[-2000:].decode("utf-8", "replace").strip())
                missing = "image not known" in tail or "no such image" in tail.lower()
                hint = f" (build the image: {build_command(self.image)})" if missing else ""
                raise ValueError(f"the VPN container ended before the tunnel was up{hint}: {tail or 'no message'}")
            kind = event.get("event")
            if kind == "ready":
                return event
            if kind == "error":
                raise ValueError(f"the VPN did not come up: {event.get('message')}")
            if kind == "login":
                self.say(f"log the Tailscale node in: {event.get('url')}")
                deadline = max(deadline, time.monotonic() + LOGIN_TIMEOUT)
            elif kind == "progress":
                message = str(event.get("message", ""))
                self.say(message)
                log_progress(message)

    def request(self, op, wait=60, on_event=None, **fields):
        """One request to the serving container (vpn_runtime handle_request), its answer: a dict without "event"
        and "id"; ValueError with its error. Other events on the way go to ON_EVENT. One request at a time, and
        never on a tunnel that follow() reads."""
        self.asked = getattr(self, "asked", 0) + 1
        ident = self.asked
        try:
            self.process.stdin.write(json.dumps({"op": op, "id": ident, **fields}).encode() + b"\n")
            self.process.stdin.flush()
        except (BrokenPipeError, OSError):
            raise ValueError("the VPN container has ended") from None
        deadline = time.monotonic() + wait
        while True:
            try:
                event = self.next_event(deadline)
            except ValueError:
                raise ValueError(f"no answer from the VPN container within {wait:g} s") from None
            if event is None:
                raise ValueError("the VPN container has ended")
            if event.get("event") == "answer" and event.get("id") == ident:
                if event.get("error"):
                    raise ValueError(str(event["error"]))
                return {k: v for k, v in event.items() if k not in ("event", "id")}
            if on_event:
                on_event(event)

    def follow(self, on_event, on_end=None):
        """Report what the container says after it was ready (a tunnel that went down); ON_END once it has ended
        (its output closed: the container is gone)."""
        def read():
            while True:
                try:
                    event = self.next_event(time.monotonic() + 10 ** 9)
                except (OSError, ValueError):
                    event = None
                if event is None:
                    if on_end:
                        on_end()
                    return
                try:
                    on_event(event)
                except Exception as exc:  # noqa: BLE001 - one report not understood: the next ("down") still counts
                    print(f"sandbox-ai: vpn: a report of the VPN container was not understood ({type(exc).__name__}: "
                          f"{str(exc)[:200]})", file=sys.stderr, flush=True)
        threading.Thread(target=read, daemon=True).start()

    def close(self):
        if self.process.poll() is None:
            with contextlib.suppress(OSError):
                self.process.stdin.close()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    self.process.wait(timeout=10)
        self.errors.close()


def in_background(function):
    """FUNCTION started in a thread; the returned getter waits for it (or runs it when no thread ran)."""
    box = {}

    def work():
        try:
            box["value"] = function()
        except Exception as exc:  # noqa: BLE001 - handed to the getter
            box["error"] = exc
    thread = threading.Thread(target=work, daemon=True)
    thread.start()

    def result():
        thread.join(120)
        if not box:
            work()
        if "error" in box:
            raise box["error"]
        return box["value"]
    return result


def report(profile, ready, verdict, say):
    tunnel = ready.get("tunnel") or {}
    endpoints = ", ".join(tunnel.get("endpoints") or []) or "-"
    tailnet = profile["type"] == "tailscale" and not profile["tailscale"].get("exit_node")
    say(f"{profile['name']}: {profile['type']} ({tunnel.get('implementation', '?')}, {tunnel.get('interface')}) "
        f"is up; endpoints {endpoints}; " + ("only the tailnet goes through it" if tailnet else "kill switch on"))
    for line in verdict["notes"]:
        say(f"check: {line}")
    for line in verdict["warnings"]:
        say(f"warning: {line}")
    for line in verdict["failures"]:
        say(f"FAILED: {line}")


def log_record(directory, profile, ready, host, verdict, run=None):
    """One line in DIRECTORY/vpn.jsonl (the run's log directory, hidden from the agent): what was checked and
    seen, never a key."""
    if not directory:
        return
    record = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "run": run, **describe(profile),
              "tunnel": ready.get("tunnel"), "inside": ready.get("checks"), "host": host, **verdict}
    path = Path(directory).expanduser() / "vpn.jsonl"
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW
    with contextlib.suppress(OSError):
        fd = os.open(path, flags, 0o600)
        with os.fdopen(fd, "a") as stream:
            stream.write(json.dumps(record) + "\n")


def mark_expression(profile):
    rt = runtime()
    if profile["type"] == "tailscale":
        return rt.mark_match(*rt.TAILSCALE_MARK)
    if profile["type"] == "tor":
        return f"meta skuid {int(rt.TOR_UID)}"  # tor cannot mark its sockets; its user is its own
    return rt.mark_match(rt.MARK)


def ready_timeout(profile):
    """How long the launcher waits for the container's "ready": tor's bootstrap on top for Tor, every attempt of it
    at its longest (vpn_runtime.bootstrap_seconds) - the container says first why it gave up."""
    if profile["type"] != "tor":
        return READY_TIMEOUT
    rt = runtime()
    return READY_TIMEOUT + rt.bootstrap_seconds(rt.bootstrap_settings(profile.get("tor")))


def bootstrap_text(profile):
    """Tor's bootstrap settings said: "300 s per attempt (up to 600 s while its percentage still rises), 3 attempts,
    tried again after 90 s without a new percentage"."""
    settings = runtime().bootstrap_settings(profile.get("tor"))
    count = settings["attempts"]
    return (f"{settings['timeout']} s per attempt (up to {2 * settings['timeout']} s while its percentage still "
            f"rises), {count} attempt{'s' if count != 1 else ''}, tried again after {settings['stall']} s without a "
            "new percentage")


TOR_ENV = "SANDBOX_AI_TOR"
TOR_NETWORK_ENV = "SANDBOX_AI_TOR_VIRTUAL_NETWORK"


def tor_environment():
    """The environment of whatever runs behind a Tor profile (the agent and a command server: agent_sandbox's
    agent_environment; an image server's container: mcp.image_command): SANDBOX_AI_TOR=1 and the network tor maps
    .onion names into (the torrc's VirtualAddrNetworkIPv4). A fetcher that refuses private addresses takes exactly
    that network behind Tor - an .onion name resolves there - and can say why it refuses another. Never set without
    Tor."""
    return {TOR_ENV: "1", TOR_NETWORK_ENV: str(runtime().TOR_VIRTUAL_NET)}


def tor_browser_wanted(a):
    """Whether the Tor of the start A opens Tor Browser's SocksPort: every agent's Tor start (not an MCP server's or a
    helper's), whether Tor Browser starts with it (--browser torbrowser) or later, while it runs (sandbox-ai browser
    start NAME torbrowser) - ready without a restart. Nothing reaches the port but Tor Browser's container: the agent's
    firewall lets only its group (TOR_BROWSER_GID) there and nothing of that group elsewhere, no process of the pod has
    that group unless Tor Browser runs (the agent and the proxy cannot take it on, a service is refused it:
    services.check_user), and what answers there is tor's alone (tor_browser_rules). Never where Tor Browser can
    never run (review 2026-11-28): the modes high and paranoid (they refuse it, modes.RULES), a policy that forbids
    --browser or --browser=torbrowser, a Podman service elsewhere (--podman-url) or podman machine (macOS): its view is
    this Linux host's only, and Tor Browser is yours alone."""
    if getattr(a, "mcp_socket_dir", None) or getattr(a, "helper_of", None):
        return False
    if getattr(a, "mode", None) in ("high", "paranoid"):
        return False
    forbid = ((getattr(a, "policy", None) or {}).get("forbid") or []) if isinstance(getattr(a, "policy", None), dict) \
        else []
    if any(str(entry) in ("--browser", "--browser=torbrowser") for entry in forbid):
        return False
    return not getattr(a, "podman_url", None) and sys.platform != "darwin"


def tor_browser_rules():
    """Lines for the top of the agent's output chain with Tor Browser (--browser torbrowser): its SocksPort only for its
    container's group (TOR_BROWSER_GID, which only a process with CAP_SETGID could take on, and the agent, the proxy
    and the services have none), refused to everyone else; and nothing of that group but there - not the internet
    (through the connection proxy), not the pod's own loopback (the agent's servers), not a lookup."""
    rt = runtime()
    port, gid = rt.TOR_BROWSER_SOCKS_PORT, rt.TOR_BROWSER_GID
    reject = "reject with icmpx type admin-prohibited"
    # First: what answers on that port is tor's (TOR_UID). The port is free to bind for anyone in the pod while tor
    # does not hold it (before it listens, once it ended): a server of the agent's there would get Tor Browser's
    # connections and see every site you open. Its answers are reset (a handshake's SYN-ACK has no full socket and
    # matches no user: its first data packet is the one refused).
    # The one exception: the answers of its Remote Agent to the agent (--browser-control agent or both: its WebDriver
    # BiDi on CONTROL_PORT) - the reply direction of a connection someone in the pod opened to it, from that port to
    # the loopback, never a connection Tor Browser opens itself. Without --browser-control nothing listens there.
    return [f"ip saddr 127.0.0.1 tcp sport {port} meta skuid ne {int(rt.TOR_UID)} reject with tcp reset",
            f"ip daddr 127.0.0.1 tcp dport {port} meta skgid {gid} accept",
            f"ip daddr 127.0.0.1 tcp dport {port} {reject}",
            f"ip saddr 127.0.0.1 ip daddr 127.0.0.1 tcp sport {CONTROL_PORT} ct direction reply meta skgid {gid} accept",
            f"meta skgid {gid} {reject}"]


CONTROL_PORT = 9222  # browser.CDP_PORT: the sandbox's browser's control port in the pod


def tor_agent_rules(dns_open, proxy_uid):
    """Lines for the top of the agent's output chain (before loopback is accepted) with a Tor profile: tor's
    TransPort takes only what tor's redirect handed it from the connection proxy (whose connections the proxy
    checked), never the agent directly; tor's DNSPort only when the start allows DNS (--dns, --egress-all-allow)."""
    rt = runtime()
    rules = [f"ct status dnat ip daddr 127.0.0.1 tcp dport {rt.TOR_TRANS_PORT} meta skuid {int(proxy_uid)} accept",
             f"ip daddr 127.0.0.1 tcp dport {rt.TOR_TRANS_PORT} drop"]
    if not dns_open:
        rules.append(f"ip daddr {rt.TOR_DNS} drop")
    return rules


NOTE_FILE = "network.md"  # the run's network note in the session directory: /sandbox/session/network.md
NOTE_PATH = "/sandbox/session/" + NOTE_FILE


def agent_note(a):
    """The run's network note: a few lines every agent sees from its start (its system prompt or managed
    instructions; agent_sandbox.network_note says where) on how THIS run reaches the network through its --vpn
    profile, None without one. sandbox-ai's own text: the profile's name (PROFILE_NAME), checked addresses and
    ports, never a secret. A Tor profile: at most 12 lines with this run's facts (SocksPort, .onion lookups, what
    lies past Tor, the exit check); any other VPN: two lines."""
    profile = getattr(a, "vpn_profile", None)
    if not getattr(a, "vpn", None) or not profile:
        return None
    name, kind = profile["name"], profile["type"]
    if kind != "tor":
        if kind == "tailscale" and not profile["tailscale"].get("exit_node"):
            how = ("only its tailnet goes through the tunnel; everything else follows the sandbox's own rules as "
                   "without a VPN")
        else:
            how = ("everything leaves through its tunnel, a kill switch blocks the rest (IPv6 only if the VPN carries "
                   "it), and lookups go to the VPN's resolvers")
        return (f"## Network of this run (sandbox-ai): the VPN {name} ({kind})\n"
                f"- {how}; the allow-list and approvals apply as always. More: the sandbox-ai skill.\n")
    rt, tor = runtime(), profile["tor"]
    dns_open = bool(getattr(a, "dns", False) or getattr(a, "egress_all_allow", False))
    lines = [f"## Network of this run (sandbox-ai): Tor (profile {name})",
             "- Every TCP connection here goes through Tor by itself - curl, git, pip, npm, your MCP servers, the "
             "session browser: no proxy settings or torsocks needed. The allow-list, approvals and the connection "
             "log still apply first.",
             '- https://check.torproject.org/api/ip answers "IsTor": true; an exit that is no Tor exit '
             + ("ends the run." if getattr(a, "vpn_check", "stop") != "warn"
                else "is reported to the human (--vpn-check warn)."),
             "- Lookups go through Tor too. .onion names resolve (to " + rt.TOR_VIRTUAL_NET + ", Tor's stand-ins: "
             "connect as usual): " + ("every one (--dns)." if dns_open else
                                      "only those on the allow-list (no --dns at the start)."),
             "- No UDP but DNS, no IPv6: no ping, traceroute, NTP or QUIC. Tor accepts a connection before its exit "
             "reaches the target: a closed port or dead host shows as a reset or empty reply. Slower; some sites "
             "refuse or challenge Tor.",
             (f"- Tor's SocksPort: socks5h://127.0.0.1:{rt.TOR_SOCKS_PORT}, only for programs that want SOCKS "
              "(curl --socks5-hostname, torsocks); what goes through it passes "
              "the connection proxy by (no allow-list, approvals or log)." if tor.get("socks") else
              f"- No SocksPort in this run (127.0.0.1:{rt.TOR_SOCKS_PORT} is closed); nothing here needs one.")]
    facts = len(lines)
    bypass = list(getattr(a, "vpn_bypass_tcp", None) or [])
    if bypass:
        lines.append(f"- Past Tor, from the human's own address: only TCP to {', '.join(bypass)} "
                     "(--vpn-bypass-tcp, e.g. their model server).")
    if getattr(a, "vpn_bypass_host_ports", False):
        ports = launcher().host_ports(a)
        if ports:
            lines.append(f"- The host's loopback port{'s' if len(ports) > 1 else ''} "
                         f"{', '.join(map(str, ports))} lie{'' if len(ports) > 1 else 's'} past Tor "
                         "(--vpn-bypass-host-ports).")
    lines.append(f"- Nothing {'else ' if len(lines) > facts else ''}leaves past Tor (kill switch). More: the "
                 "sandbox-ai skill.")
    return "\n".join(lines) + "\n"


def bring_up(profile, command, names, say, action="serve", log_dir=None, run=None, warn_only=False, podman=None,
             bypass=(), mcp=False, lend=False, borrow=None, egress=None, tor_browser=False, dns_lists=None):
    """Start the container, wait for the tunnel, run the checks: (tunnel, ready event, verdict). Raises when a
    check fails, unless WARN_ONLY. PODMAN: the engine's command (a remote one: its own address is the baseline).
    BYPASS: the addresses of the local network a Tor start reaches past Tor (--vpn-bypass-tcp). MCP: the container
    of an MCP image server (its lookups go to the VPN's resolver, vpn_runtime.mcp_dns_rules). LEND ({"token": the
    run's, prepare_lending; "required": the start has servers that need it now}): the start's own container lends its
    tunnel to its MCP servers; BORROW (the run that lends it): a server's container borrows it - no tunnel, no secret
    of the profile but that run's token (lend_token), its checks made through the lent tunnel. The token travels with
    the secrets, on the container's standard input only. EGRESS (with MCP): the server's egress rules, loaded in the
    container (vpn_runtime.load_mcp_egress). TOR_BROWSER: a Tor start with Tor Browser (its SocksPort opened)."""
    data = payload(profile, action, names, bypass, **({"tor_browser": True} if tor_browser else {}),
                   **({"dns_lists": dns_lists} if dns_lists else {}))
    if mcp:
        data["mcp"] = True
        if egress is not None:
            data["mcp_egress"] = {key: egress.get(key) or [] for key in ("hosts", "allow_private", "allow_tcp")}
            data["mcp_egress"]["kind"] = egress["kind"]
    if lend:
        data["lend"] = {"required": bool(lend.get("required"))}
        data["secrets"] = {**data["secrets"], "lend_token": runtime().lend_token(lend.get("token"))}
    if borrow:
        data["borrow"] = {"run": check_run(borrow)}
        data["secrets"] = {"lend_token": lend_token(borrow)}  # (the key stays with the start's own container)
    tailnet = profile["type"] == "tailscale" and not profile["tailscale"].get("exit_node")
    baseline = in_background(lambda: {} if tailnet else baseline_of(data["checks"], podman))
    shown = f"the VPN {profile['name']} ({profile['type']}" + (", an MCP server's" if mcp else "") + \
        (f", borrowed from the run {borrow}" if borrow else "") + (f", run {run})" if run else ")")
    LOG.info("vpn", f"{shown}: its container starts ({action}); waiting up to {ready_timeout(profile)} s for its "
                    "tunnel")
    LOG.debug("vpn", f"its container: {LOG.command_line(command)}")
    begun = time.monotonic()
    tunnel = Tunnel(command, data, say)
    try:
        ready = tunnel.wait_ready(timeout=ready_timeout(profile))
        LOG.info("vpn", f"{shown}: its tunnel is up after {time.monotonic() - begun:.1f} s; checking it")
        host = baseline()
        verdict = evaluate(profile, ready.get("tunnel") or {}, ready.get("checks") or {}, host)
        report(profile, ready, verdict, say)
        log_record(log_dir, profile, ready, host, verdict, run)
        # The checks' verdict (which failed and why: the addresses seen inside and on the host) - it was said on the
        # terminal only (a vpn check: on standard output).
        for line in verdict["warnings"]:
            LOG.warning("vpn", f"{shown}: check warning: {line}")
        if verdict["failures"]:
            LOG.log("WARNING" if warn_only else "ERROR", "vpn",
                    f"{shown}: the checks failed" + (" (--vpn-check warn: the start goes on)" if warn_only else
                                                     ", the start is stopped") + ": "
                    + "; ".join(verdict["failures"]))
        else:
            LOG.info("vpn", f"{shown}: the checks passed" + (f" ({'; '.join(verdict['notes'])})"
                                                             if verdict["notes"] else ""))
        if verdict["failures"] and not warn_only:
            raise ValueError(f"VPN {profile['name']}: the checks failed, the start is stopped ("
                             + "; ".join(verdict["failures"]) + "). Start with --vpn-check warn to go on anyway.")
    except BaseException as exc:
        if not (isinstance(exc, ValueError) and str(exc).startswith(f"VPN {profile['name']}: the checks failed")):
            LOG.warning("vpn", f"{shown}: did not come up after {time.monotonic() - begun:.1f} s", exc)
        tunnel.close()
        raise
    return tunnel, ready, verdict


# --- the launcher's hooks -----------------------------------------------------------------------------------------

def private_paths():
    """Where the VPNs' keys and state live: the profiles (OpenVPN configurations hold client keys), Tailscale's node
    state and the secret files."""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai"
    return [profiles_dir(), data / "vpn", secret_store().files_dir()]


def check_paths(paths, option, warn=None):
    """Once there are VPN profiles, a host path you give a sandbox (read-only mounts and copies included) that is,
    contains or lies in a place where their keys are: you decide, so it is given, with a warning (WARN, default: the
    launcher's warner) - the agent can read the keys. [warning] of what was said."""
    if not list_profiles():
        return []
    private = {q for p in private_paths() for q in (Path(os.path.normpath(p.expanduser().absolute())),
                                                     p.expanduser().resolve())}
    said = []
    for raw in paths:
        source = Path(os.path.normpath(Path(raw).expanduser().absolute()))
        place = next((place for candidate in {source, source.resolve()} for place in sorted(private)
                      if candidate == place or candidate in place.parents or place in candidate.parents), None)
        if place is not None:
            said.append(f"{option} {raw} shows the sandbox {place}, where the VPN profiles keep their keys: the agent "
                        "can read them and use your VPN accounts from elsewhere (writable, change the profiles every "
                        "VPN start uses); read-only (--ro, a --mount with :ro) lowers this to reading them, a "
                        "directory beside it is safer")
            launcher().warner(warn)(said[-1])
    return said


def exposed_paths(a, l):
    """Every host path whose contents the agent gets: workspaces, mounts (read-only too), kits, copies, files whose
    contents become credentials or settings in its HOME, and a persistent HOME."""
    paths = list(a.workspaces) + [l.parse_mount(m)[0] for m in a.mount] + list(a.kit_dir)
    paths += [value.rsplit(":", 1)[0] for value in a.copy if ":" in value]
    paths += [l.git_token_credential(value, "file")["file"] for value in a.git_token_file]
    paths += [p for p in (a.local_config, a.auth_file, a.import_codex_auth, a.git_credentials, a.state_dir) if p]
    return paths


def validate(a):
    """Every start: no VPN key within the sandbox's reach. --vpn: the backend, the conflicts, the profile and what it
    adds to the options (Tailscale's networks)."""
    l = launcher()
    check_paths(exposed_paths(a, l), "Workspace, --mount, --copy or file option")
    if not getattr(a, "vpn", None):
        if getattr(a, "vpn_bypass_host_ports", False):
            raise ValueError("--vpn-bypass-host-ports goes with --vpn (a Tor profile)")
        if getattr(a, "vpn_bypass_tcp", None):
            raise ValueError("--vpn-bypass-tcp goes with --vpn (a Tor profile)")
        if getattr(a, "vpn_lent_by", None):
            raise ValueError("--vpn-lent-by goes with --vpn (the profile of the start that lends its tunnel)")
        return
    check_name(a.vpn)
    # An LLM endpoint's VPN (llm.apply_vpn) is named with where it came from.
    option = f"--vpn {a.vpn} (from {a.vpn_origin})" if getattr(a, "vpn_origin", None) else "--vpn"
    if a.backend != "podman":
        raise ValueError(f"{option} needs the Podman backend: the tunnel runs in a container of the pod's network "
                         "namespace (Bubblewrap is not supported yet, see TODO.md)")
    if a.offline:
        raise ValueError(f"{option} needs network; it conflicts with --offline")
    if a.nameserver:
        raise ValueError("--nameserver conflicts with --vpn: lookups go to the VPN's resolvers; choose others in the "
                         f"profile: sandbox-ai vpn add {a.vpn} ... --dns IP --force")
    profile = load_profile(a.vpn)
    # The agent must not be able to change a profile (its endpoint, its DNS) or a node's state through a mount.
    l.check_host_source(a, profiles_dir(), "The VPN profiles (XDG_CONFIG_HOME)")
    if profile["type"] == "tailscale" and not profile["tailscale"].get("ephemeral"):
        l.check_host_source(a, tailscale_state(profile), "The VPN's Tailscale state (XDG_DATA_HOME)")
    a.vpn_profile = profile
    a.vpn_mark = mark_expression(profile)
    a.vpn_check_mark = runtime().CHECK_MARK  # the VPN container's checks during the run pass the agent's firewall
    # A start that lends its tunnel to its own MCP servers: those connections carry a mark of their own, which its
    # firewall accepts only after the kill switch's chain (sandbox-ai net cut holds them too).
    a.vpn_lend_mark = runtime().LEND_MARK if lends(profile) and not getattr(a, "mcp_socket_dir", None) and \
        not getattr(a, "vpn_lent_by", None) else None
    if getattr(a, "vpn_lent_by", None):
        validate_lent(a, profile, option, l)
        return
    if profile["type"] == "tor":
        validate_tor(a, profile, option, l)
        return
    if getattr(a, "vpn_bypass_tcp", None):
        raise ValueError(f"--vpn-bypass-tcp goes with a Tor profile; {option} {a.vpn} is a {profile['type']} profile")
    a.vpn_dns = list(profile.get("dns") or ([runtime().QUAD100] if profile["type"] == "tailscale" else []))
    if a.dns or a.egress_all_allow:
        for server in a.vpn_dns:
            if not l.within_ceiling(a, network=server):
                raise ValueError(f"The VPN's resolver {server} lies outside the networks the administrator's policy "
                                 "allows")
    if profile["type"] == "tailscale":
        for network in profile["tailscale"].get("tailnet_allow", []):
            if not l.within_ceiling(a, network=network):
                raise ValueError(f"The tailnet {network} lies outside the networks the administrator's policy allows")
            if network not in a.allow:
                a.allow.append(network)


def validate_lent(a, profile, option, l):
    """--vpn PROFILE --vpn-lent-by RUN (mcp.py gives it to the sandbox of a networked MCP server or helper behind its
    start's tunnel): the tunnel is the run RUN's, borrowed (lends). Only an MCP server's or helper's sandbox borrows;
    its connections reach the relay through the connection proxy (no --no-proxy), its lookups go to the relay's
    resolver on loopback, and its firewall gets the relay's rules (lent_agent_rules)."""
    rt = runtime()
    check_run(a.vpn_lent_by)
    if not getattr(a, "mcp_socket_dir", None):
        raise ValueError("--vpn-lent-by is for the sandbox of an MCP server behind its start's tunnel")
    if not lends(profile):
        raise ValueError(f"{option} {a.vpn}: a {profile['type']} profile of this kind is not lent (each sandbox brings "
                         "up its own)")
    if getattr(a, "no_proxy", False):
        raise ValueError(f"{option} {a.vpn} is the tunnel of the run {a.vpn_lent_by}, lent: its relay takes the "
                         "connections the connection proxy hands it; drop --no-proxy")
    if getattr(a, "vpn_bypass_tcp", None):
        raise ValueError(f"--vpn-bypass-tcp goes with a Tor profile; {option} {a.vpn} is a {profile['type']} profile")
    if rt.BORROW_PORT in set(l.host_ports(a)):
        raise ValueError(f"--allow-host-port {rt.BORROW_PORT}: the relay of the lent tunnel listens there")
    a.vpn_mark = None  # (no tunnel here: nothing of the sandbox carries the tunnel's own mark)
    a.vpn_dns = [rt.BORROW_DNS]  # on loopback, inside the sandbox: no network to hold against the policy
    a.vpn_firewall = lent_agent_rules(bool(a.dns or a.egress_all_allow), l.PROXY_UID)


def validate_tor(a, profile, option, l):
    """A Tor profile: the connection proxy hands the agent's connections to tor (no --no-proxy), tor's ports stay
    its own, lookups go to its DNSPort on loopback, .onion's virtual network is allowed where the policy allows it,
    and the agent's firewall gets tor's rules."""
    rt = runtime()
    if getattr(a, "no_proxy", False):
        raise ValueError(f"{option} {a.vpn} is a Tor profile, which needs the connection proxy: it hands the agent's "
                         "connections to Tor's TransPort; drop --no-proxy")
    ports = {rt.TOR_TRANS_PORT, *([rt.TOR_SOCKS_PORT] if profile["tor"].get("socks") else []),
             *([rt.TOR_BROWSER_SOCKS_PORT] if tor_browser_wanted(a) else [])}
    for port in sorted(ports & set(l.host_ports(a))):
        raise ValueError(f"--allow-host-port {port}: Tor listens there in the sandbox ({option} {a.vpn})")
    check_tor_host_ports(a, option, l.host_ports(a))
    check_tor_bypass(a, l)
    check_tor_llm(a, option, l)
    a.vpn_dns = [rt.TOR_DNS]  # on loopback, inside the sandbox: no network to hold against the policy
    a.vpn_firewall = tor_agent_rules(bool(a.dns or a.egress_all_allow), l.PROXY_UID) + \
        (tor_browser_rules() if tor_browser_wanted(a) else [])
    if l.within_ceiling(a, network=rt.TOR_VIRTUAL_NET) and rt.TOR_VIRTUAL_NET not in a.allow:
        a.allow.append(rt.TOR_VIRTUAL_NET)


def host_ports_past_tor(ports, option, name):
    """Why the host's loopback PORTS may not be reached in a Tor start: they lie past Tor."""
    listed = ", ".join(str(port) for port in ports)
    return (f"{option} {name} is a Tor profile, and the host's port{'s' if len(ports) > 1 else ''} {listed} would be "
            "reached past Tor (--allow-host-port, an --llm server or a Git server on this host's loopback): whatever "
            "listens there reaches the internet from your own address (a proxy, your own Tor or VPN client, a "
            "server that fetches URLs). Drop them, or accept that with --vpn-bypass-host-ports")


def check_tor_host_ports(a, option, ports):
    """A Tor start reaches the host's loopback (pasta's forwards, the supervisor's relays) only with
    --vpn-bypass-host-ports: everything else it reaches goes through Tor."""
    if ports and not getattr(a, "vpn_bypass_host_ports", False):
        raise ValueError(host_ports_past_tor(ports, option, a.vpn))


def bypass_targets(a):
    """The --vpn-bypass-tcp values of A as "ADDRESS:PORT", checked and without repeats."""
    rt, found = runtime(), []
    for value in getattr(a, "vpn_bypass_tcp", None) or []:
        target = "%s:%d" % rt.bypass_target(value)
        if target not in found:
            found.append(target)
    return found


def check_tor_bypass(a, l):
    """--vpn-bypass-tcp: addresses of the local network reached past Tor, each opened as --allow-tcp (the connection
    proxy still checks and logs every connection), within the administrator's policy."""
    a.vpn_bypass_tcp = bypass_targets(a)
    # It opens what --allow-tcp opens: a policy that forbids that forbids this too (the policy's check ran before).
    forbidden = (getattr(a, "policy", None) or {}).get("forbid", [])
    if a.vpn_bypass_tcp and "--allow-tcp" in forbidden:
        raise ValueError("--vpn-bypass-tcp opens TCP ports as --allow-tcp does, which the administrator's policy "
                         "forbids")
    for target in a.vpn_bypass_tcp:
        if f"--allow-tcp={target}" in forbidden:
            raise ValueError(f"--vpn-bypass-tcp {target}: the administrator's policy forbids --allow-tcp={target}")
        address = target.rpartition(":")[0]
        if not l.within_ceiling(a, network=address):
            raise ValueError(f"--vpn-bypass-tcp {target} lies outside the networks the administrator's policy allows")
        if target not in a.allow_tcp:
            a.allow_tcp.append(target)


def check_tor_llm(a, option, l):
    """An --llm server at an address of your local network cannot be reached from a Tor start: Tor's exits refuse
    private addresses, and nothing else leaves the sandbox. Said before the start, not as a failing agent."""
    if not getattr(a, "llm", None):
        return
    llm = l.load_llm_module()
    try:
        found, _ = llm.selection(a)
    except ValueError:
        return  # llm.validate says why
    parsed = found["parsed"]
    if parsed["address"] and not parsed["loopback"] and llm.address_kind(parsed["address"]) == "local":
        target = f"{parsed['address']}:{parsed['port']}"
        if target in (getattr(a, "vpn_bypass_tcp", None) or []):
            return
        try:
            runtime().bypass_target(target)
            past = (f"Reach exactly this server past Tor with --vpn-bypass-tcp {target} (the rest of your network "
                    "stays closed; whatever listens there could reach the internet from your own address), use ")
        except ValueError:  # IPv6 or carrier-grade NAT: not past Tor
            past = "Use "
        raise ValueError(f"--llm {found['name']}: {found['url']} lies in your local network, which a Tor start "
                         f"cannot reach through Tor ({option} {a.vpn}: everything leaves through Tor, and Tor's exits "
                         f"refuse private addresses). {past}a server on this host's loopback with "
                         "--vpn-bypass-host-ports, one on the internet, or start without Tor")


def check_policy(a, policy, where=""):
    """require_vpn: true (every sandbox with network), or a list of the profiles allowed."""
    required = policy.get("require_vpn", False)
    if not required or a.offline:
        return
    if not getattr(a, "vpn", None):
        raise ValueError(f"The administrator's policy requires a VPN{where}: start with --vpn PROFILE "
                         "(see sandbox-ai vpn list)")
    if isinstance(required, list) and a.vpn not in required:
        raise ValueError(f"--vpn {a.vpn} is not among the VPN profiles the administrator's policy allows "
                         f"({', '.join(required)}){where}")
    profile = getattr(a, "vpn_profile", None)  # (set by validate, which may run later: then the profile is read here)
    if profile is None:
        with contextlib.suppress(ValueError):  # (a profile that is not there or damaged: validate says so)
            profile = load_profile(a.vpn)
    if isinstance(profile, dict) and profile.get("type") == "tailscale" and \
            not (profile.get("tailscale") or {}).get("exit_node"):
        raise ValueError(f"--vpn {a.vpn} is a Tailscale profile without an exit node: only the tailnet goes through "
                         "it and every other connection leaves from this host's own address, which is no VPN in the "
                         f"sense of the administrator's policy{where}: use a profile with an exit node")
    if getattr(a, "vpn_check", "stop") != "stop":
        raise ValueError(f"--vpn-check {a.vpn_check}: the administrator's policy requires a VPN, so a failed check "
                         f"stops the start{where}")


def policy_value_ok(value):
    return isinstance(value, bool) or (isinstance(value, list) and bool(value) and all(
        isinstance(name, str) and re.fullmatch(PROFILE_NAME, name) for name in value))


def plan(a):
    """The dry-run plan's "vpn": profile, endpoints, interface, tunnel and checks; no key, no secret's name."""
    if not getattr(a, "vpn", None):
        return None
    profile = a.vpn_profile
    settings = check_settings(profile)
    tailnet = profile["type"] == "tailscale" and not profile["tailscale"].get("exit_node")
    if profile["type"] == "tor":
        rt = runtime()
        return {**describe(profile), "image": image(profile),
                "kill_switch": f"only tor's own connections leave (user {rt.TOR_USER}, meta skuid {rt.TOR_UID}), over "
                               "IPv4 TCP" + (" to its bridges" if profile["tor"].get("bridges") else "") +
                               "; every other TCP connection goes to its TransPort, port 53 to its DNSPort; other "
                               "UDP and all IPv6 are dropped" + (
                                   "; past Tor, from your own address, only TCP to " +
                                   ", ".join(a.vpn_bypass_tcp) + " (--vpn-bypass-tcp)"
                                   if getattr(a, "vpn_bypass_tcp", None) else ""),
                **({"tor_browser": f"Tor Browser's own SocksPort 127.0.0.1:{rt.TOR_BROWSER_SOCKS_PORT}, only for "
                                   f"its container (group {rt.TOR_BROWSER_GID}); the agent cannot reach it, and Tor "
                                   "Browser reaches nothing else; past the connection proxy (not inspected)"}
                   if tor_browser_wanted(a) else {}),
                "checks": {"on_failure": a.vpn_check, "ip_echo": settings["urls"],
                           "tor": f"bootstrapped to 100% ({bootstrap_text(profile)}); the address seen outside "
                                  'is a Tor exit ("IsTor": true)',
                           "dns_probe": settings["dns_probe"],
                           "dns_route": f"tor's DNSPort {rt.TOR_DNS}; a lookup sent to {rt.OUTSIDE_RESOLVER} must "
                                        f"reach it too (an .onion name maps into {rt.TOR_VIRTUAL_NET})"}}
    if getattr(a, "vpn_lent_by", None):
        rt = runtime()
        return {**describe(profile), "image": image(profile), "lent_by": a.vpn_lent_by,
                "kill_switch": f"no tunnel of its own: the tunnel of the run {a.vpn_lent_by}, lent; nothing leaves "
                               f"but over loopback - every TCP connection over IPv4 goes to the relay "
                               f"(127.0.0.1:{rt.BORROW_PORT}), port 53 to its resolver {rt.BORROW_DNS}; other UDP and "
                               "all IPv6 are dropped",
                "checks": {"on_failure": a.vpn_check, "ip_echo": settings["urls"],
                           "dns_probe": settings["dns_probe"], "dns_route": "the relay's resolver, through the lent "
                                                                            "tunnel"}}
    lent = {"lends": True} if lends(profile) and not getattr(a, "mcp_socket_dir", None) else {}
    return {**describe(profile), "image": image(profile), **lent,
            "kill_switch": "none: only the tailnet goes through the tunnel" if tailnet else
            "only the tunnel and its own packets to its endpoints leave, IPv4 and IPv6",
            "checks": {"on_failure": a.vpn_check, "ip_echo": [] if tailnet else settings["urls"],
                       "dns_probe": settings["dns_probe"], "dns_route": "each resolver through the tunnel"}}


def agent_up(a, session, home, names, cleanup):
    """The VPN for an agent's pod: create the pod, bring the tunnel up in it, check it, and return the agent's
    pinned names resolved through it. CLEANUP (the launcher's ExitStack) removes the pod and the container."""
    l = launcher()
    profile = a.vpn_profile
    podman = l.podman_command(a)
    say = lambda text: print(f"agent-sandbox: vpn: {l.printable(text)}", file=sys.stderr)  # noqa: E731
    needed = image(profile)
    # A missing Tor or VPN image is built now, as the agent's own image is (build_missing_image: as this user, into
    # the store the start uses; not for a dry run, a remote Podman or SANDBOX_AI_NO_AUTO_BUILD=1).
    if podman_run([*podman, "image", "exists", needed]).returncode != 0 and \
            not l.build_missing_image(a, f"the VPN {profile['name']}", needed):
        kind = "Tor" if needed == TOR_IMAGE else "VPN"
        LOG.warning("vpn", f"the start is refused: the image {needed} of the VPN {profile['name']} is missing")
        raise ValueError(f"The {kind} image {needed} is missing; build it with: {build_command(needed)}")
    lent_by = getattr(a, "vpn_lent_by", None)
    lend, token = None, None
    if lent_by:
        # An MCP server's (or helper's) sandbox behind its start's tunnel: borrowed from that start, which holds the
        # profile - no lock of its own, no second tunnel of the key (vpn_runtime "the start's tunnel, lent").
        lend = ("borrower", check_run(lent_by), lends_by_volume(a))
    else:
        cleanup.enter_context(profile_lock(profile, holder_of(a), say))
        if lends(profile) and not getattr(a, "mcp_socket_dir", None) and getattr(a, "run_id", None):
            # Its own networked MCP servers go through its tunnel: lent to them (and to those attached later).
            lend, token = prepare_lending(a, podman, cleanup)
    import uuid  # here: only a start or a check names a container with it
    a.vpn_pod = a.pod_name or f"agent-{getattr(a, 'run_id', None) or a.agent + '-' + uuid.uuid4().hex[:12]}"
    create = l.pod_commands(a, a.vpn_pod, session, home)[0]
    podman_run(create, check=True,
               stdout=subprocess.DEVNULL)

    def remove_pod():
        with l.signals_deferred():
            podman_run([*podman, "pod", "rm", "--force", "--time", "0", a.vpn_pod],
                       check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cleanup.callback(remove_pod)
    plan = getattr(l, "dns_lists_plan", None)  # (an older launcher object, a test's: no lists)
    lists = plan(a)["settings"] if plan and profile["type"] == "tor" else None
    command = container_command(podman, container_name(a.vpn_pod), profile, pod=a.vpn_pod, lend=lend,
                                dns_lists=l.dns_lists_mount(a) if lists else None)
    lending = bool(lend) and lend[0] == "lender"
    # A lender that cannot start stops the start only when it has servers that borrow the tunnel now (the launcher
    # sets vpn_lend_required): any other start goes on without it (not_lent).
    required = bool(getattr(a, "vpn_lend_required", False))
    tunnel, ready, _ = bring_up(profile, command, names, say, log_dir=a.log_dir, run=getattr(a, "run_id", None),
                                warn_only=a.vpn_check == "warn", podman=podman,
                                bypass=getattr(a, "vpn_bypass_tcp", None) or (),
                                tor_browser=tor_browser_wanted(a), dns_lists=lists,
                                lend={"token": token, "required": required} if lending else None,
                                borrow=lent_by if lend and lend[0] == "borrower" else None)
    LOG.info("vpn", f"{profile['name']} ({profile['type']}) is up for the pod {a.vpn_pod}")
    cleanup.callback(tunnel.close)  # before the pod goes (callbacks run last in, first out)
    if lending and (ready.get("tunnel") or {}).get("lends") is not True:
        not_lent(a, profile, ready, required, say)
    ending = []
    cleanup.callback(ending.append, True)  # (runs before tunnel.close: the run's own end is no lost tunnel)

    def follow(event):
        if event.get("event") == "down":
            say(f"the tunnel went down: {event.get('message')}")
            log_record(a.log_dir, profile, {"tunnel": ready.get("tunnel")}, {}, {"failures": [str(event.get("message"))],
                                                                                 "warnings": [], "notes": [],
                                                                                 "event": "down"},
                       getattr(a, "run_id", None))
        elif event.get("event") == "recheck":
            rechecked(a, profile, ready, event, say, baseline=lambda settings: baseline_of(settings, podman))
        elif event.get("event") == "dns-list":
            dns_list_hit(a, event)

    def ended():
        # The VPN container is gone during the run (killed, out of memory, its runtime failed). Its kill switch is a
        # table of the pod's network namespace, which the pod's infra container holds: it stays, and with nothing
        # behind tor's ports (or the tunnel) every connection of the pod is refused - nothing restarts it, nothing
        # falls back. Said and logged, so that the lost network has its reason.
        if ending:
            return
        message = ("the VPN container ended during the run; its kill switch stays in the pod's network namespace, so "
                   "the sandbox has no network now (nothing leaves past " + ("Tor" if profile["type"] == "tor" else
                                                                            "the VPN") + "); restart the start for a new one")
        say(message)
        log_record(a.log_dir, profile, {"tunnel": ready.get("tunnel")}, {}, {"failures": [message], "warnings": [],
                                                                             "notes": [], "event": "ended"},
                   getattr(a, "run_id", None))
    tunnel.follow(follow, on_end=ended)
    dns = (ready.get("tunnel") or {}).get("dns")
    if dns:
        a.vpn_dns = [str(ipaddress.ip_address(server)) for server in dns]
    hosts = ready.get("hosts") or {}
    unresolved = ready.get("unresolved") if isinstance(ready.get("unresolved"), dict) else {}
    if set(hosts) | set(unresolved) != set(names):
        LOG.warning("vpn", f"the VPN's lookup left out: {', '.join(sorted(set(names) - set(hosts) - set(unresolved)))}")
        raise ValueError("the VPN container returned an incomplete host list")
    # Names that did not resolve through the tunnel: the launcher decides by their kind (unresolved_names).
    a.vpn_unresolved = {name: {"error": str(value.get("error") or "failed"), "text": str(value.get("text") or "")[:300]}
                        for name, value in unresolved.items() if name in names and isinstance(value, dict)}
    return {name: sorted({str(ipaddress.ip_address(addr)) for addr in hosts[name]}) for name in names
            if name in hosts}


def rechecked(a, profile, ready, event, say, baseline=None, stop=None):
    """A check during the run (the container's "recheck" every checks.recheck seconds): judged against this host's
    own addresses as they are now, written to vpn.jsonl. A leak (traffic past the VPN) ends the run unless it was
    started with --vpn-check warn (the kill switch keeps everything else in: a tunnel that stalls is only said)."""
    if event.get("error"):
        say(f"the check during the run did not run: {event['error']}")
        return None
    tunnel = ready.get("tunnel") or {}
    tailnet = profile["type"] == "tailscale" and not profile["tailscale"].get("exit_node")
    # Tor: the Tor Project's answer decides (an address that is no Tor exit is a leak), so this host does not ask
    # check.torproject.org from its own address every few minutes beside the sandbox's Tor exit.
    try:
        host = {} if tailnet or profile["type"] == "tor" else (baseline or host_baseline)(check_settings(profile))
    except (OSError, ValueError) as exc:
        LOG.warning("vpn", f"{profile['name']}: the check during the run compares with none of this host's own "
                           "addresses (they could not be asked)", exc)
        host = {}
    verdict = evaluate(profile, tunnel, event.get("checks") or {}, host)
    log_record(getattr(a, "log_dir", None), profile, {"tunnel": tunnel, "checks": event.get("checks")}, host,
               {**verdict, "recheck": True}, getattr(a, "run_id", None))
    for line in verdict["failures"]:
        say(f"check during the run FAILED: {line}")
    if verdict["leaks"] and getattr(a, "vpn_check", None) != "warn":
        say("the run is stopped: traffic leaves past " + ("Tor" if profile["type"] == "tor" else "the VPN")
            + " (start with --vpn-check warn to only be told)")
        (stop or (lambda: os.kill(os.getpid(), signal.SIGTERM)))()
    return verdict


def container_name(pod):
    """The VPN container of the agent's pod POD (agent_up names it so; run.json records it)."""
    return f"{pod}-vpn"


def resolver_for_run(record, run=None):
    """For a run started with --vpn (run.json "vpn_container"): a resolver NAME -> [addresses] that asks the VPN's
    resolvers inside its running container (podman exec), so that a name allowed during the run (sandbox-ai net
    allow, an approved lookup) is not looked up past the VPN; None for any other run."""
    container = record.get("vpn_container") if isinstance(record, dict) else None
    if not isinstance(container, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,250}", container):
        return None
    podman = ["podman", *(["--remote", "--url", record["podman_url"]] if record.get("podman_url") else [])]

    def resolve(name):
        command = [*podman, "exec", "-i", container, "/usr/bin/python3", "-I", "/vpn/vpn_runtime.py", "resolve"]
        try:
            done = (run or subprocess.run)(command, input=json.dumps([name]), capture_output=True, text=True,
                                           timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            raise OSError(f"cannot ask the VPN's resolver: {exc}") from None
        try:
            answer = json.loads((done.stdout or "").strip().splitlines()[-1])
        except (ValueError, IndexError, RecursionError):
            answer = {"error": (done.stderr or "no answer").strip()[-300:]}
        if isinstance(answer, dict) and (answer.get("no_address") is True or str(answer.get("error") or "").startswith(
                "Cannot resolve allowed host ")):
            # NXDOMAIN or no address through the tunnel: definite, as the host's resolver says it (an older
            # container's vpn_runtime.py says it in words only)
            raise socket.gaierror(socket.EAI_NONAME, "no such name or no address through the VPN")
        if not isinstance(answer, dict) or answer.get("error") or not isinstance(answer.get("hosts"), dict):
            raise OSError(f"the VPN's resolver: {answer.get('error') if isinstance(answer, dict) else answer}")
        found = answer["hosts"].get(name) or []
        return sorted({str(ipaddress.ip_address(address)) for address in found})
    return resolve


# --- a tunnel of its own for requests from the host (sandbox-ai llm check|models|status) ------------------------

@contextlib.contextmanager
def channel(name, podman_url=None, say=None):
    """The profile NAME's tunnel in a container of its own (as vpn check), checked, serving requests: yields the
    Tunnel (request("resolve"|"connect"|"http", ...)); taken down at the end. A failed check raises."""
    profile = load_profile(name)
    podman = ["podman", *(["--remote", "--url", podman_url] if podman_url else [])]
    if podman_run([*podman, "image", "exists", image(profile)]).returncode != 0:
        raise ValueError(f"the image {image(profile)} is missing; build it with: {build_command(profile)}")
    say = say or (lambda text: None)
    import uuid  # here: only a start or a check names a container with it
    container = f"sandbox-ai-vpn-req-{uuid.uuid4().hex[:8]}"
    with profile_lock(profile, "a reading of an LLM server through it (sandbox-ai llm)", say):
        command = container_command(podman, container, profile, action="serve", network=launcher().POD_NETWORK)
        settings = dict(check_settings(profile), recheck=0)  # a short use: checked once, at the start
        data = dict(payload(profile, "serve"), checks=settings)
        tailnet = profile["type"] == "tailscale" and not profile["tailscale"].get("exit_node")
        baseline = in_background(lambda: {} if tailnet else baseline_of(settings, podman))
        tunnel = Tunnel(command, data, say)
        try:
            ready = tunnel.wait_ready(timeout=ready_timeout(profile))
            verdict = evaluate(profile, ready.get("tunnel") or {}, ready.get("checks") or {}, baseline())
            if verdict["failures"]:
                raise ValueError(f"VPN {profile['name']}: the checks failed (" + "; ".join(verdict["failures"]) + ")")
            yield tunnel
        finally:
            tunnel.close()


# --- MCP servers -------------------------------------------------------------------------------------------------

def mcp_container(server):
    return f"sandbox-ai-vpn-mcp-{server}"


# How an MCP server's network is proven, not only asked for (mcp.server_network decides it):
#   - an image server's VPN container is checked when it is up (bring_up), its ID is handed to the bridge
#     (MCP_VPN_ID), and each connection's container is created by mcp_guard: the VPN container (by that ID) must run
#     with its kill switch in place, the server's container is created - not started - and must name exactly that ID
#     as its network namespace (podman inspect: HostConfig.NetworkMode), else it is removed unstarted; after its start
#     the VPN container is checked once more (the same start, the kill switch), else the server's container is
#     removed. The VPN container's end stops the whole server (mcp_wrapper).
#   - a command server or helper runs in a pod of its own with the VPN container in it (agent_up): after its start
#     check_pod_vpn proves that the VPN container and the server's container share the pod's network namespace
#     (both container:INFRA-ID) and that the kill switch is in place, else the server is stopped (mcp.py).
MCP_VPN_ID = "SANDBOX_AI_MCP_VPN_ID"  # the bridge's environment: the full ID of its VPN container
# The wrapper's and the bridge's environment (= mcp_egress.EGRESS_ENV): the server's egress (JSON: kind, hosts,
# allow_private, allow_tcp, hosts_file) - its VPN container loads the rules (payload "mcp_egress"), each connection
# checks them before the server runs (check_vpn_egress). Not there: a server that reaches no network.
MCP_EGRESS = "SANDBOX_AI_MCP_EGRESS"
GUARD_WAIT = 15  # seconds mcp_guard waits for a server's container to run before it checks the VPN container again
CONTAINER_ID = LazyRegex(r"[0-9a-f]{64}")
# Options of `podman run|create` that choose or widen a container's network; an MCP server's run line has only its
# one --network=container:ID (mcp_guard refuses any other).
NETWORK_OPTIONS = ("--network", "--net", "--pod", "--pod-id-file", "--publish", "-p", "--publish-all", "-P", "--dns",
                   "--dns-option", "--dns-search", "--add-host", "--http-proxy", "--expose", "--network-alias",
                   "--mac-address", "--ip", "--ip6")


def egress_problem(profile, server=None):
    """Why the VPN profile PROFILE cannot be the way out of an MCP server that reaches the network (or None): a
    Tailscale profile without an exit node carries only the tailnet, and everything else would leave from your own
    address (it has no kill switch)."""
    if profile.get("type") == "tailscale" and not (profile.get("tailscale") or {}).get("exit_node"):
        return (f"the VPN profile {profile.get('name')} (Tailscale without an exit node) carries only the tailnet: "
                + (f"MCP server {server}" if server else "an MCP server") + " would reach everything else from your "
                "own address. Give it an exit node (sandbox-ai vpn add ... --tailscale --exit-node HOST)")
    return None


def checked_podman(run, command, timeout=60):
    """COMMAND (a podman call of a VPN check) run with RUN; a podman that does not answer within TIMEOUT seconds or
    cannot be run is a ValueError, as any other failed check: the callers stop what was not proven on ValueError
    (subprocess.TimeoutExpired went past them: a server left running unproven, a traceback)."""
    try:
        return (run or podman_run)(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ValueError(f"podman did not answer within {timeout} s ({' '.join(command[1:4])})") from None
    except OSError as exc:
        raise ValueError(f"podman cannot be run: {exc}") from None


def inspect_fields(podman, refs, fields, run=None):
    """[{field: value}] of the containers REFS (IDs or names), as `podman container inspect` says them; ValueError
    when one is not there."""
    template = "|".join("{{" + field + "}}" for field in fields.values())
    done = checked_podman(run, [*podman, "container", "inspect", "--format", template, *refs])
    lines = (done.stdout or "").strip().splitlines()
    if done.returncode != 0 or len(lines) != len(refs):
        raise ValueError(f"podman cannot inspect {' '.join(refs)}: {(done.stderr or '').strip()[-300:] or 'no answer'}")
    found = []
    for line in lines:
        values = line.split("|")
        if len(values) != len(fields):
            raise ValueError(f"podman's answer for {' '.join(refs)} is not understood")
        found.append(dict(zip(fields, values)))
    return found


VPN_FIELDS = {"id": ".Id", "running": ".State.Running", "started": ".State.StartedAt", "network": ".HostConfig.NetworkMode",
              "profile": 'index .Config.Labels "sandbox-ai.vpn-profile"'}


def check_vpn_container(podman, ref, profile_name=None, run=None, killswitch=True):
    """The VPN container REF (its ID, or its name) as an MCP server may join it: running, of the profile
    PROFILE_NAME where given, with its kill switch in place (vpn_runtime.py killswitch, run in it). Returns its
    inspect fields (VPN_FIELDS: id, started, network, ...); ValueError for anything else - nothing may start in it.
    KILLSWITCH false (a service in an agent's pod behind a Tailscale profile without an exit node, which loads none:
    only the tailnet goes through it) leaves the kill switch unchecked; every MCP path checks it."""
    try:
        state = inspect_fields(podman, [ref], VPN_FIELDS, run)[0]
    except ValueError as exc:
        raise ValueError(f"the VPN container {ref} is not there ({exc})") from None
    if not CONTAINER_ID.fullmatch(state["id"]) or (CONTAINER_ID.fullmatch(ref) and state["id"] != ref):
        raise ValueError(f"the VPN container {ref} is not the one checked (its ID is {state['id'][:12]})")
    if state["running"] != "true":
        raise ValueError(f"the VPN container {ref} does not run")
    if profile_name is not None and state["profile"] != profile_name:
        raise ValueError(f"the container {ref} is not the VPN of the profile {profile_name} (it says "
                         f"{state['profile'] or 'no profile'})")
    if not killswitch:
        return state
    # The table is listed with the container's nft and judged HERE (runtime().killswitch_problem, this version's
    # rules): the runtime file a running container has mounted can be an older one (a bind-mounted file keeps the
    # inode it had when the container started; an update replaces it), which knew no "killswitch" command - every
    # check of such a container failed and restarted its servers again and again.
    done = checked_podman(run, [*podman, "exec", state["id"], "nft", "list", "table", "inet", runtime().TABLE])
    problem = runtime().killswitch_problem(done.stdout if done.returncode == 0 else "")
    if problem is not None:
        detail = (done.stderr or "").strip()[-300:] if done.returncode != 0 else ""
        raise ValueError(f"the kill switch of the VPN container {ref} is not in place: {problem}"
                         + (f" ({detail})" if detail else ""))
    return state


def egress_of(environ):
    """The MCP server's egress from ENVIRON (MCP_EGRESS), or None; ValueError for one that cannot be read."""
    text = environ.get(MCP_EGRESS)
    if not text:
        return None
    try:
        egress = json.loads(text)
    except (ValueError, RecursionError):
        egress = None
    if not isinstance(egress, dict) or egress.get("kind") not in runtime().EGRESS_KINDS:
        raise ValueError(f"the MCP server's egress ({MCP_EGRESS}) is not readable: nothing starts")
    return egress


def check_vpn_egress(podman, ref, kind, run=None):
    """The egress table of an MCP server (vpn_runtime.load_mcp_egress) is in place in the VPN container REF, as KIND
    needs it; ValueError otherwise - the server does not run in its namespace."""
    done = checked_podman(run, [*podman, "exec", ref, "nft", "list", "table", "inet", runtime().EGRESS_TABLE])
    problem = runtime().egress_problem(done.stdout if done.returncode == 0 else "", kind)
    if problem:
        raise ValueError(f"the VPN container {ref[:12]}: {problem}")


def check_pod_vpn(podman, pod, profile_name=None, run=None, member=None, killswitch=True, member_running=True):
    """A command server's (or helper's) pod POD as its launcher made it with --vpn (agent_up): its VPN container
    POD-vpn runs, of PROFILE_NAME, with its kill switch in place, and the server's container POD-agent runs in the
    same network namespace - both name the pod's infra container (container:INFRA-ID). ValueError otherwise.
    MEMBER: another container of the pod to prove so (a service container beside the agent), for POD-agent.
    KILLSWITCH: see check_vpn_container (false only for a service behind a profile that has none). MEMBER_RUNNING
    false: the member is proven before its start (created and initialised: it must not run yet)."""
    done = checked_podman(run, [*podman, "pod", "inspect", "--format", "{{.InfraContainerID}}", pod])
    infra = (done.stdout or "").strip()
    if done.returncode != 0 or not CONTAINER_ID.fullmatch(infra):
        raise ValueError(f"the pod {pod} is not there or has no infra container: "
                         f"{(done.stderr or '').strip()[-300:] or infra or 'no answer'}")
    vpn = check_vpn_container(podman, container_name(pod), profile_name, run, killswitch)
    member = member or f"{pod}-agent"
    server = inspect_fields(podman, [member], VPN_FIELDS, run)[0]
    if server["running"] != ("true" if member_running else "false"):
        raise ValueError(f"the container {member} does not run" if member_running else
                         f"the container {member} runs already, before it was checked")
    expected = f"container:{infra}"
    for what, state in (("VPN container", vpn), ("server's container", server)):
        if state["network"] != expected:
            raise ValueError(f"the {what} of {pod} is not in the pod's network namespace (its network is "
                             f"{state['network'] or 'none said'}, not {expected})")
    return {"infra": infra, "vpn": vpn["id"], "server": server["id"]}


def guarded_options(command, name):
    """The options of an MCP server's podman run line COMMAND ([podman, run, OPTION..., IMAGE]) with its one network
    option: exactly --network=container:NAME, and nothing else that chooses or widens a network (NETWORK_OPTIONS).
    Returns (podman, options, image, index of that option); ValueError otherwise."""
    try:
        at = command.index("run")
    except ValueError:
        raise ValueError("an MCP server's command must be a podman run line") from None
    podman, options, image = command[:at], command[at + 1:-1], command[-1:]
    if not podman or Path(podman[0]).name != "podman" or not image or image[0].startswith("-"):
        raise ValueError("an MCP server's command must be a podman run line ending in its image")
    wanted = f"--network=container:{name}"
    indexes = []
    for index, token in enumerate(options):
        if not token.startswith("-"):
            raise ValueError(f"an MCP server's run line takes every option as --NAME=VALUE ({token!r})")
        option = token.split("=", 1)[0]
        if option in NETWORK_OPTIONS:
            if token != wanted:
                raise ValueError(f"an MCP server behind a VPN runs with exactly {wanted}, not {token}")
            indexes.append(index)
    if len(indexes) != 1:
        raise ValueError(f"an MCP server behind a VPN runs with exactly one {wanted}")
    return podman, options, image[0], indexes[0]


def mcp_guard(name, command, environ=None, run=None, popen=None, say=None):
    """--internal-mcp-guard NAME -- COMMAND: one connection's container of an MCP image server behind the VPN
    container NAME, fail-closed (see MCP_VPN_ID above). COMMAND is its podman run line with --network=container:NAME
    (guarded_options). Returns the server's exit status; ValueError when anything is not as checked (no container
    of it is left behind then)."""
    environ = os.environ if environ is None else environ
    run = run or podman_run
    say = say or (lambda text: print(f"sandbox-ai mcp: vpn: {text}", file=sys.stderr, flush=True))
    vpn_id = environ.get(MCP_VPN_ID, "")
    if not CONTAINER_ID.fullmatch(vpn_id):
        raise ValueError(f"no VPN container was handed to this MCP server ({MCP_VPN_ID}): nothing starts")
    podman, options, image, at = guarded_options(command, name)
    egress = egress_of(environ)

    def leave(signum, _frame):  # stopped before the server runs: the finally below removes what was created
        raise SystemExit(128 + signum)
    signals = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
    previous = {sig: signal.getsignal(sig) for sig in signals}
    with contextlib.suppress(ValueError):  # (not the main thread: tests)
        for sig in signals:
            signal.signal(sig, leave)
    try:
        return guarded_start(podman, options, image, at, vpn_id, run, popen, say, egress)
    finally:
        with contextlib.suppress(ValueError, TypeError):
            for sig, handler in previous.items():
                signal.signal(sig, handler)


def guarded_start(podman, options, image, at, vpn_id, run, popen, say, egress=None):
    """mcp_guard once the run line is checked: the VPN container checked (with EGRESS, the server's egress rules in
    it too), the server's container created in its namespace, inspected, started, the VPN container checked again;
    removed at the end, whatever happened."""
    before = check_vpn_container(podman, vpn_id, run=run)
    if egress is not None:
        try:
            check_vpn_egress(podman, vpn_id, egress["kind"], run)
        except ValueError as exc:
            say(f"MCP server refused: {exc}")
            raise
    options = [*options[:at], f"--network=container:{vpn_id}", *options[at + 1:]]
    created = run([*podman, "create", *options, image], capture_output=True, text=True, timeout=120)
    server = ((created.stdout or "").strip().splitlines() or [""])[-1]
    if created.returncode != 0 or not CONTAINER_ID.fullmatch(server):
        raise ValueError(f"podman create failed: {(created.stderr or '').strip()[-300:] or server or 'no answer'}")
    process, started, watch = None, [False], None

    def remove():
        run([*podman, "rm", "--force", "--time", "0", server], capture_output=True, timeout=60)
    try:
        network = inspect_fields(podman, [server], {"network": ".HostConfig.NetworkMode"}, run)[0]["network"]
        if network != f"container:{vpn_id}":
            raise ValueError(f"the server's container would run in the network {network!r}, not in its VPN "
                             f"container's (container:{vpn_id[:12]}): removed unstarted")
        process = (popen or subprocess.Popen)([*podman, "start", "--attach", "--interactive", server])
        forward = lambda signum, _frame: process.send_signal(signum)  # noqa: E731  (podman proxies it on)
        with contextlib.suppress(ValueError):  # (not the main thread: tests)
            for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
                signal.signal(sig, forward)
        # Once it runs (or within a few seconds), its VPN container again: the same start, the kill switch in place.
        deadline = time.monotonic() + GUARD_WAIT
        while process.poll() is None and time.monotonic() < deadline:
            with contextlib.suppress(ValueError):
                if inspect_fields(podman, [server], {"running": ".State.Running"}, run)[0]["running"] == "true":
                    started[0] = True
                    break
            time.sleep(0.1)
        after = check_vpn_container(podman, vpn_id, run=run)
        if after["started"] != before["started"]:
            raise ValueError(f"the VPN container {vpn_id[:12]} was started again meanwhile (a namespace without "
                             "its tunnel): the server is stopped")
        if egress is not None and egress.get("log"):
            # What its rules refuse in the VPN container's namespace, logged; what you release while it runs, opened
            # there (mcp_egress.Watch; the names looked up through the tunnel, never past it).
            watch = egress_watch_module().Watch.started(
                egress, [*podman, "exec", "-i", vpn_id, "/usr/bin/python3", "-I", "/vpn/vpn_runtime.py",
                         "egress-watch"], popen=popen,
                lookup=lambda name, _port: resolver_for_run({"vpn_container": vpn_id})(name))
        return process.wait()
    except BaseException as exc:
        if process is not None and process.poll() is None:
            process.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(timeout=10)
        if isinstance(exc, ValueError):
            # Once it ran, a VPN container gone meanwhile ended it (said as the wrapper says it); before, refused.
            say(f"{exc}: MCP server stopped" if started[0] else f"MCP server refused: {exc}")
        raise
    finally:
        if watch is not None:
            watch.close()
        remove()


_egress_watch = None


def egress_watch_module():
    """mcp_egress.py (its Watch of a connection's egress rules), loaded once."""
    global _egress_watch
    if _egress_watch is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_egress_for_vpn", HERE / "mcp_egress.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _egress_watch = module
    return _egress_watch


def mcp_wrapper(profile_name, container, owner, command, lent_by=None):
    """--internal-mcp-vpn: the VPN container of an MCP image server (its own network namespace), checked, then the
    server's bridge, whose connections' containers join that namespace (mcp_guard: by the container's ID, checked).
    The tunnel lives as long as the bridge; a failed check stops the server, and so does the end of the VPN
    container. LENT_BY (--internal-mcp-borrow): the VPN container borrows the tunnel of that run (its start's, which
    holds the profile: no lock here, no second tunnel of the key); the run's end ends it, and the server with it."""
    profile = load_profile(profile_name)
    problem = egress_problem(profile)
    if problem:
        raise ValueError(problem)
    egress = egress_of(os.environ)
    names = [runtime().egress_host(host)[0] for host in egress.get("hosts") or []] \
        if egress is not None and egress["kind"] in runtime().EGRESS_PINNED_KINDS else []
    if lent_by is not None and not lends(profile):
        raise ValueError(f"the VPN profile {profile_name} ({profile['type']}) is not lent: the server brings up a "
                         "tunnel of its own")
    podman = ["podman"]
    # One line per message: the log reader (mcp.py --internal-log) takes lines that start with the relay's
    # markers as its records, and a message can carry what the VPN's server sent.
    say = lambda text: print("sandbox-ai mcp: vpn: " + launcher().printable(text).replace("\n", "\\n"),  # noqa: E731
                             file=sys.stderr, flush=True)
    found = podman_run([*podman, "container", "inspect", "--format", "{{json .Config.Labels}}", container],
                       capture_output=True, text=True)
    if found.returncode == 0:
        try:
            labels = json.loads(found.stdout.strip() or "null") or {}
        except (ValueError, RecursionError):
            labels = {}
        if not isinstance(labels, dict) or labels.get("sandbox-ai.vpn-owner") != owner:
            raise ValueError(f"a container named {container} exists and was not created here")
        podman_run([*podman, "rm", "--force", "--time", "0", container], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    held = contextlib.nullcontext() if lent_by is not None else \
        profile_lock(profile, f"the MCP server {container.removeprefix('sandbox-ai-vpn-mcp-')}", say)
    with held:
        network = launcher().POD_NETWORK
        # (this host's Podman: on macOS podman machine's VM, where the start's lender has its socket in a volume)
        lend = ("borrower", check_run(lent_by), sys.platform == "darwin") if lent_by is not None else None
        tunnel, ready, _ = bring_up(profile, container_command(podman, container, profile, network=network,
                                                               labels=[f"sandbox-ai.vpn-owner={owner}"], lend=lend),
                                    sorted(set(names)), say, mcp=True, borrow=lent_by, egress=egress)
        child = None
        try:
            # Its ID, checked as each connection checks it: the bridge's containers join this container, not
            # whatever has its name later.
            checked = check_vpn_container(podman, container, profile["name"])
            if egress is not None:
                mcp_egress_ready(podman, checked["id"], egress, ready, say)
            child = subprocess.Popen(command, env={**os.environ, MCP_VPN_ID: checked["id"]})
            stop = lambda signum, _frame: child.send_signal(signum)  # noqa: E731
            for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
                signal.signal(sig, stop)
            server = argparse.Namespace(log_dir=None, run_id=None, vpn_check=None)  # a leak stops the server

            def end(why):
                if child.poll() is None:  # (not when the server ended first and the tunnel follows it)
                    say(f"{why}: MCP server stopped")
                    child.terminate()

            def follow(event):
                if event.get("event") == "down":
                    # The kill switch keeps everything in; the server has no way out left: it ends.
                    end(f"the tunnel went down ({event.get('message')})")
                elif event.get("event") == "recheck":
                    rechecked(server, profile, ready, event, say, stop=child.terminate)
            tunnel.follow(follow, on_end=lambda: end("the VPN container ended"))
            return child.wait()
        finally:
            if child and child.poll() is None:
                child.terminate()
            tunnel.close()
            podman_run([*podman, "rm", "--force", "--time", "0", container], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)


def mcp_egress_ready(podman, vpn_id, egress, ready, say, run=None):
    """The VPN container VPN_ID of an MCP server came up with the server's EGRESS rules (its ready event says so, its
    table is there); an allowlist server's /etc/hosts written from the hosts it pinned through the tunnel. ValueError
    otherwise: the server does not start."""
    said = (ready.get("tunnel") or {}).get("egress")
    if not isinstance(said, dict) or said.get("kind") != egress["kind"]:
        raise ValueError("the VPN container did not load the MCP server's egress rules (an older runtime?): "
                         "the server does not start")
    check_vpn_egress(podman, vpn_id, egress["kind"], run)
    for line in said.get("dropped") or []:
        say(f"not pinned (a private address, refused): {line}" if egress["kind"] == "hosts" else
            f"not pinned (a cloud's metadata service, refused): {line}")
    if egress["kind"] in runtime().EGRESS_PINNED_KINDS:
        names = said.get("pins") if isinstance(said.get("pins"), dict) else {}
        path = Path(egress["hosts_file"])
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{os.getpid()}")
        temporary.write_text(runtime().egress_hosts_file({
            str(name): [str(ipaddress.ip_address(address)) for address in addresses]
            for name, addresses in names.items() if runtime().EGRESS_HOST.fullmatch(f"{name}:1")}))
        temporary.chmod(0o644)
        os.replace(temporary, path)


# --- sandbox-ai vpn ----------------------------------------------------------------------------------------------

def store_secret(name, value):
    secret_store().store().set(name, value)


def drop_secrets(profile):
    store = secret_store()
    names = set()
    if profile["type"] == "wireguard":
        names.add(profile["wireguard"]["private_key_secret"])
        names.update((profile["wireguard"].get("preshared_key_secrets") or {}).values())
    if profile["type"] == "openvpn" and profile["openvpn"].get("auth_secret_owned"):
        names.add(profile["openvpn"]["auth_secret"])
    if profile["type"] == "tor" and profile["tor"].get("bridges_secret_owned"):
        names.add(profile["tor"]["bridges_secret"])
    for name in names:
        with contextlib.suppress(ValueError, OSError, subprocess.SubprocessError):
            store.store().delete(name)
            store.FileStore().delete(name)


def new_profile(args, kind, **fields):
    profile = {"version": 1, "name": args.name, "type": kind, "provider": args.provider,
               "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **fields}
    if args.dns:
        profile["dns"] = [str(ipaddress.ip_address(v)) for v in args.dns]
    if args.check_url or args.no_dns_probe:
        profile["checks"] = {**({"urls": [check_url(u) for u in args.check_url]} if args.check_url else {}),
                             **({"dns_probe": None} if args.no_dns_probe else {})}
    return profile


def read_configuration(path, what):
    """The text of the configuration file PATH (WHAT: its kind, for the message); ValueError says why it is none."""
    path = Path(path).expanduser()
    try:
        return path.read_bytes()[:FILE_LIMIT + 1].decode("utf-8")
    except IsADirectoryError:
        raise ValueError(f"{path} is a directory, not a {what} file") from None
    except UnicodeDecodeError:
        raise ValueError(f"{path} is not a {what} file (not text)") from None
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc.strerror or exc}") from None


def need_podman(podman):
    """ValueError when the Podman of PODMAN (its argv) is not installed here (not for a remote engine's client)."""
    if podman and podman[0] == "podman" and "--remote" not in podman and not shutil.which("podman"):
        raise ValueError("Podman is not installed here; this needs it (sandbox-ai doctor says what to install)")


def add_wireguard(args, out):
    text = read_configuration(args.wireguard, "WireGuard (wg-quick)")
    wireguard, values, notes = parse_wireguard(text)
    wireguard["private_key_secret"] = secret_name(args.name, "KEY")
    wireguard["preshared_key_secrets"] = {index: secret_name(args.name, f"PSK{index}")
                                          for index in values["preshared_keys"]}
    dns = wireguard.pop("dns")
    profile = new_profile(args, "wireguard", wireguard=wireguard, public_key=public_key(values["private_key"]))
    profile.setdefault("dns", dns)
    if not profile["provider"]:
        profile["provider"] = "mullvad" if "10.64.0.1" in dns else "proton" if "10.2.0.1" in dns else None
    store_secret(wireguard["private_key_secret"], values["private_key"])
    for index, value in values["preshared_keys"].items():
        store_secret(wireguard["preshared_key_secrets"][index], value)
    for note in notes:
        out(f"note: {note}")
    out(f"the keys are kept in sandbox-ai secrets ({wireguard['private_key_secret']}); you can delete "
        f"{args.wireguard} now")
    return profile


def add_openvpn(args, out):
    path = Path(args.openvpn).expanduser()
    try:
        data = path.read_bytes()
    except IsADirectoryError:
        raise ValueError(f"{path} is a directory, not an OpenVPN (.ovpn) file") from None
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc.strerror or exc}") from None
    if len(data) > FILE_LIMIT:
        raise ValueError(f"{path} is larger than {FILE_LIMIT >> 20} MiB")
    config, info, credentials, notes = parse_openvpn(data.decode("utf-8", "replace"), path.parent)
    auth_secret, owned = args.auth_secret, False
    if credentials and not auth_secret:
        if len(credentials) != 2:
            raise ValueError("auth-user-pass: expected a user name and a password")
        auth_secret, owned = secret_name(args.name, "AUTH"), True
    if info["auth"] and not auth_secret:
        raise ValueError("the configuration asks for a user name and password: keep them as USER:PASSWORD with "
                         "`sandbox-ai secrets set NAME` and add --auth-secret NAME")
    if auth_secret:
        secret_store().check_name(auth_secret)
    # The configuration holds the client's key: sealed with the secret store's key, as a secret is kept (a store
    # without a primary password asks for one on a terminal, else says how; SANDBOX_AI_SECRETS_PLAIN=1: plain).
    config_file = f"{args.name}.ovpn"
    store = secret_store()
    private_dir(profiles_dir())
    store.write_file(profiles_dir() / config_file, f"vpn/{config_file}", config.encode())
    if owned:
        try:
            store_secret(auth_secret, f"{credentials[0]}:{credentials[1]}")
        except BaseException:
            store.wipe_file(profiles_dir() / config_file)
            raise
        out(f"note: the user name and password were moved to sandbox-ai secrets ({auth_secret})")
    for note in notes:
        out(f"note: {note}")
    return new_profile(args, "openvpn", openvpn={
        "config_file": config_file, "remotes": info["remotes"], "auth": info["auth"], "auth_secret": auth_secret,
        "auth_secret_owned": owned, "full": not args.split}, **({"dns": info["dns"]} if info["dns"] and not args.dns
                                                                  else {}))


def add_mullvad(args, out, client=None, prompt=getpass.getpass):
    client = client or Mullvad()
    account = read_account(args.account_secret, prompt)
    private = generate_private_key()
    relays, gateways = client.relays()
    relay = choose_relay(relays, args.location)
    token = client.token(account)
    device = client.create_device(token, public_key(private))
    ipv6 = not args.no_ipv6
    addresses = [a for a in device["addresses"] if ipv6 or ipaddress.ip_interface(a).version == 4]
    dns = [gateways.get("ipv4") or MULLVAD_DNS[0]] + ([gateways.get("ipv6") or MULLVAD_DNS[1]] if ipv6 else [])
    endpoint = relay["ipv6"] if args.endpoint_ipv6 and relay.get("ipv6") else relay["ipv4"]
    wireguard = {"addresses": addresses, "mtu": None, "listen_port": None,
                 "private_key_secret": secret_name(args.name, "KEY"), "preshared_key_secrets": {},
                 "peers": [{"public_key": relay["public_key"], "allowed_ips": ["0.0.0.0/0"] + (["::/0"] if ipv6 else []),
                            "endpoint": {"host": endpoint, "port": MULLVAD_PORT}, "keepalive": None,
                            "preshared": False}]}
    args.provider = "mullvad"
    profile = new_profile(args, "wireguard", wireguard=wireguard, public_key=public_key(private),
                          mullvad={"device": device["name"], "device_id": device["id"], "relay": relay["hostname"],
                                   "location": relay["location"], "account_secret": args.account_secret})
    profile.setdefault("dns", dns)
    store_secret(wireguard["private_key_secret"], private)
    out(f"Mullvad device {device['name'] or device['id']} registered; relay {relay['hostname']} ({relay['location']})")
    return profile


def profile_users(name, run=None):
    """What uses profile NAME now: the running containers labelled with it (sandbox-ai.vpn-profile, 0.1.92 or newer:
    agents, MCP servers, runs whose launcher is gone) and the running sandboxes whose run.json names it."""
    found = set()
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        done = (run or podman_run)(["podman", "ps", "--filter", f"label=sandbox-ai.vpn-profile={name}", "--format",
                                    "{{.Names}}"], capture_output=True, text=True, timeout=30)
        if done.returncode == 0:
            found |= {line.strip() for line in done.stdout.splitlines() if line.strip()}
    try:
        spec = importlib.util.spec_from_file_location("sandbox_net_for_vpn", HERE / "net.py")
        net = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(net)
        runs = net.running()
    except Exception:  # noqa: BLE001 - nothing known: nothing refused
        runs = {}
    found |= {str(record.get("name") or run_id) for run_id, record in runs.items()
              if isinstance(record, dict) and record.get("vpn_profile") == name}
    return sorted(found)


def rotate(name, account_secret=None, out=print, client=None, prompt=getpass.getpass, in_use=None):
    """sandbox-ai vpn rotate NAME: a Mullvad profile's device gets a new WireGuard key (the old one stops working at
    Mullvad at once); the new private key replaces the old in sandbox-ai secrets, the profile takes the device's
    addresses. Not while a sandbox uses the profile."""
    profile = load_profile(name)
    mullvad = profile.get("mullvad") or {}
    if profile["type"] != "wireguard" or profile.get("provider") != "mullvad" or not mullvad.get("device_id"):
        hint = {"wireguard": "a new key comes from its provider's site (then: sandbox-ai vpn add NAME --wireguard FILE "
                             "--force)",
                "openvpn": "a new configuration comes from its provider (then: sandbox-ai vpn add NAME --openvpn FILE "
                           "--force)",
                "tailscale": "Tailscale renews its node key itself (tailscale up, or a new auth key)",
                "tor": "Tor has no key to rotate"}.get(profile["type"], "")
        raise ValueError(f"{name} is not a Mullvad profile: only those get a new key here; {hint}")
    using = (in_use or profile_users)(name)
    if using:
        raise ValueError(f"{name} is in use by {', '.join(using)}: a new key would cut its tunnel at once; rotate it "
                         "when they have ended")
    client = client or Mullvad()
    with profile_lock(profile, "sandbox-ai vpn rotate"):
        account = read_account(account_secret or mullvad.get("account_secret"), prompt)
        private = generate_private_key()
        token = client.token(account)
        addresses = client.rotate_key(token, mullvad["device_id"], public_key(private))
        ipv6 = any(ipaddress.ip_interface(a).version == 6 for a in profile["wireguard"].get("addresses") or [])
        try:
            store_secret(profile["wireguard"]["private_key_secret"], private)
        except Exception as exc:  # noqa: BLE001 - the old key is void at Mullvad already: say what to do
            raise ValueError(f"Mullvad took the new key, but it could not be kept ({exc}): the profile cannot "
                             f"connect until it is added again (sandbox-ai vpn add {name} --mullvad --force)") from None
        addresses = [a for a in addresses if ipv6 or ipaddress.ip_interface(a).version == 4]
        if addresses:
            profile["wireguard"]["addresses"] = addresses
        else:
            out(f"note: Mullvad sent no readable tunnel address; {name} keeps its addresses "
                f"({', '.join(profile['wireguard'].get('addresses') or [])})")
        profile["public_key"] = public_key(private)
        profile["rotated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        save_profile(profile)
    out(f"{name}: new WireGuard key for Mullvad device {mullvad.get('device') or mullvad['device_id']}; "
        f"addresses {', '.join(profile['wireguard']['addresses'])}")
    return 0


def add_tailscale(args, out):
    if args.auth_key_secret:
        secret_store().check_name(args.auth_key_secret)
    if args.exit_node and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:-]{0,252}", args.exit_node):
        raise ValueError("--exit-node expects a node name or tailnet address")
    if args.login_server:
        parts = urllib.parse.urlsplit(args.login_server)
        if parts.scheme != "https" or not parts.hostname or parts.username:
            raise ValueError("--login-server expects an https URL (Headscale, for one)")
    hostname = args.hostname or f"sandbox-ai-{args.name}".lower().replace("_", "-")
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", hostname):
        raise ValueError("--hostname: letters, digits and '-'")
    allow = [str(ipaddress.ip_network(n, strict=False)) for n in (args.tailnet_allow or runtime().TAILNET)]
    if args.ephemeral and not args.auth_key_secret:
        raise ValueError("--ephemeral needs --auth-key-secret: an ephemeral node logs in anew at every start")
    profile = new_profile(args, "tailscale", tailscale={
        "auth_key_secret": args.auth_key_secret, "exit_node": args.exit_node, "login_server": args.login_server,
        "hostname": hostname, "ephemeral": bool(args.ephemeral), "tailnet_allow": allow})
    profile["provider"] = args.provider or ("headscale" if args.login_server else "tailscale")
    if not args.auth_key_secret:
        out("note: no auth key: the first start shows a login URL")
    return profile


def add_tor(args, out):
    """A Tor profile: bridges (obfs4 or plain lines) from a private file, kept in sandbox-ai secrets, or from a
    secret of yours; exit countries; a SocksPort on the sandbox's loopback only with --socks."""
    rt = runtime()
    if args.dns:
        raise ValueError("--dns: a Tor profile resolves through tor's own DNSPort (the exits look the names up)")
    countries = rt.exit_countries([c.strip() for c in args.exit_country.split(",")] if args.exit_country else [])
    text, secret, owned = None, args.bridge_secret, False
    if args.bridges:
        text = read_private(Path(args.bridges).expanduser(), 64 << 10)
    elif secret:
        store = secret_store()
        store.check_name(secret)
        text = store.get(secret)
        if text is None:
            raise ValueError(f"no secret {secret}; keep the bridge lines with: sandbox-ai secrets set {secret}")
    bridges = rt.parse_bridges(text) if text is not None else []
    if text is not None and not bridges:
        raise ValueError("no bridge line found (obfs4 IP:PORT FINGERPRINT cert=... iat-mode=N)")
    if args.bridges:
        secret, owned = secret_name(args.name, "BRIDGES"), True
        store_secret(secret, "".join(rt.bridge_line(bridge) + "\n" for bridge in bridges))
        out(f"note: the bridge lines are kept in sandbox-ai secrets ({secret}); you can delete {args.bridges} now")
    profile = new_profile(args, "tor", tor={
        "bridges": len(bridges), "bridges_secret": secret, "bridges_secret_owned": owned,
        "transports": sorted({b["transport"] or "plain" for b in bridges}), "exit_country": countries,
        "socks": bool(args.socks), **bootstrap_options(args)})
    profile["provider"] = args.provider or "tor"
    if args.socks:
        out(f"note: 127.0.0.1:{rt.TOR_SOCKS_PORT} in the sandbox is Tor's SocksPort: what goes through it passes the "
            "connection proxy by (its allow-list, approvals and connection log)")
    return profile


BOOTSTRAP_OPTIONS = ("bootstrap_timeout", "bootstrap_attempts", "bootstrap_stall")


def bootstrap_options(args):
    """A Tor profile's bootstrap settings given as options (--bootstrap-timeout, --bootstrap-attempts,
    --bootstrap-stall), checked against their limits (vpn_runtime.bootstrap_settings)."""
    given = {key: getattr(args, key, None) for key in BOOTSTRAP_OPTIONS if getattr(args, key, None) is not None}
    try:
        runtime().bootstrap_settings(given)
    except ValueError as exc:
        raise ValueError(str(exc).replace("Tor's bootstrap_", "--bootstrap-")) from None
    return given


SET_OPTIONS = ("provider", "auth_secret", "account_secret", "auth_key_secret", "exit_node", "login_server",
               "hostname", "exit_country")
SET_TYPES = {"auth_secret": "an OpenVPN", "auth_key_secret": "a Tailscale", "exit_node": "a Tailscale",
             "login_server": "a Tailscale", "hostname": "a Tailscale", "exit_country": "a Tor"}


def set_command(args, out=print):
    """sandbox-ai vpn set NAME: change a profile in place, without adding it again (its keys stay): --provider; an
    OpenVPN profile's --auth-secret; a Mullvad profile's --account-secret; a Tailscale profile's --auth-key-secret,
    --exit-node, --login-server, --hostname; a Tor profile's --exit-country and bootstrap settings (--bootstrap-
    timeout, --bootstrap-attempts, --bootstrap-stall; "default" goes back to the default). "none" clears a value
    that may be missing. A new key file or configuration is `vpn add NAME ... --force`."""
    profile = load_profile(args.name)
    kind = profile["type"]
    given = {key: getattr(args, key, None) for key in SET_OPTIONS if getattr(args, key, None) is not None}
    bootstrap = {key: getattr(args, key, None) for key in BOOTSTRAP_OPTIONS if getattr(args, key, None) is not None}
    if not given and not bootstrap:
        raise ValueError("nothing to set: give --provider, --auth-secret (OpenVPN), --account-secret (Mullvad), "
                         "--auth-key-secret, --exit-node, --login-server or --hostname (Tailscale), --exit-country, "
                         "--bootstrap-timeout SECONDS, --bootstrap-attempts N or --bootstrap-stall SECONDS (Tor; each "
                         "also as default)")
    if bootstrap and kind != "tor":
        raise ValueError(f"VPN profile {args.name} is {kind}: the bootstrap settings are a Tor profile's")
    for key, what in SET_TYPES.items():
        if key in given and kind != {"an OpenVPN": "openvpn", "a Tailscale": "tailscale", "a Tor": "tor"}[what]:
            raise ValueError(f"VPN profile {args.name} is {kind}: --{key.replace('_', '-')} is {what} profile's")
    if "account_secret" in given and not isinstance(profile.get("mullvad"), dict):
        raise ValueError(f"VPN profile {args.name} is no Mullvad profile: --account-secret is a Mullvad profile's")
    value = lambda key: None if given[key] in ("", "none") else given[key]  # noqa: E731
    section, changes, notes = dict(profile[kind]), [], []
    for key in ("auth_secret", "account_secret", "auth_key_secret"):
        if key in given and value(key) is not None:
            secret_store().check_name(value(key))
    if "provider" in given:
        if value("provider") is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}", value("provider")):
            raise ValueError("--provider: a name of letters, digits, space and ._- (up to 40)")
        profile["provider"] = value("provider")
        changes.append(f"provider {profile['provider'] or 'generic'}")
    if "auth_secret" in given:
        if value("auth_secret") is None and section.get("auth"):
            raise ValueError("the configuration asks for a user name and password: --auth-secret names the secret "
                             "holding USER:PASSWORD")
        if section.get("auth_secret_owned") and section.get("auth_secret") != value("auth_secret"):
            notes.append(f"the login it kept itself, {section['auth_secret']}, stays in sandbox-ai secrets (sandbox-ai "
                         f"secrets delete {section['auth_secret']})")
        section.update(auth_secret=value("auth_secret"), auth_secret_owned=False)
        changes.append(f"login from the secret {value('auth_secret') or 'none'}")
    if "account_secret" in given:
        profile["mullvad"] = {**profile["mullvad"], "account_secret": value("account_secret")}
        changes.append(f"account number from the secret {value('account_secret') or 'none (asked for)'}")
    if "auth_key_secret" in given:
        if value("auth_key_secret") is None and section.get("ephemeral"):
            raise ValueError("an ephemeral node logs in anew at every start: it needs --auth-key-secret")
        section["auth_key_secret"] = value("auth_key_secret")
        changes.append(f"auth key from the secret {value('auth_key_secret') or 'none (a login URL at the start)'}")
    if "exit_node" in given:
        if value("exit_node") is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:-]{0,252}", value("exit_node")):
            raise ValueError("--exit-node expects a node name or tailnet address")
        section["exit_node"] = value("exit_node")
        changes.append(f"exit node {value('exit_node') or 'none (tailnet only)'}")
    if "login_server" in given:
        if value("login_server") is not None:
            parts = urllib.parse.urlsplit(value("login_server"))
            if parts.scheme != "https" or not parts.hostname or parts.username:
                raise ValueError("--login-server expects an https URL (Headscale, for one)")
        section["login_server"] = value("login_server")
        if profile.get("provider") in ("tailscale", "headscale"):
            profile["provider"] = "headscale" if value("login_server") else "tailscale"
        changes.append("login server " + (value("login_server") or "Tailscale's own"))
    if "hostname" in given:
        hostname = value("hostname") or f"sandbox-ai-{args.name}".lower().replace("_", "-")
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", hostname):
            raise ValueError("--hostname: letters, digits and '-'")
        section["hostname"] = hostname
        changes.append(f"node name {hostname}")
    if "exit_country" in given:
        countries = runtime().exit_countries([c.strip() for c in value("exit_country").split(",")]
                                             if value("exit_country") else [])
        section["exit_country"] = countries
        changes.append(f"exits in {', '.join(countries) or 'any country'}")
    for key, setting in bootstrap.items():
        if setting == "default":
            section.pop(key, None)
        else:
            section[key] = setting
    if bootstrap:
        bootstrap_options(argparse.Namespace(**{key: section.get(key) for key in BOOTSTRAP_OPTIONS}))
    profile[kind] = section
    problem = shape_problem(profile)
    if problem:
        raise ValueError(f"not set: {problem}")
    save_profile(profile)
    if bootstrap:
        changes.append(f"Tor's bootstrap: {bootstrap_text(profile)}")
        LOG.info("vpn", f"{args.name}: its bootstrap settings are now: {bootstrap_text(profile)}")
    LOG.info("vpn", f"{args.name}: set: {'; '.join(changes)}")
    out(f"VPN profile {args.name}: {'; '.join(changes)}")
    for note in notes:
        out(f"note: {note}")
    if given:
        users = []
        with contextlib.suppress(Exception):  # noqa: BLE001 - a note only
            users = profile_users(args.name)
        out("note: this is for the starts from now on" + (f"; {len(users)} running use the profile as it was (a VPN "
                                                           "is set up at the start: restart them for the change)"
                                                           if users else "") + f"; check it: sandbox-ai vpn check "
            f"{args.name}")
    return 0


def bootstrap_value(text):
    """An option's value: a whole number, or "default" (vpn set)."""
    if text == "default":
        return text
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"a whole number, not {text!r}") from None


def remove(name, out=print, client=None):
    try:
        profile = load_profile(name)
    except ValueError as exc:
        # A damaged profile (not JSON, another shape, another version) can be removed too; its secrets, if it had
        # any, cannot be told from it.
        path = profile_path(name)
        if not re.fullmatch(PROFILE_NAME, name) or not (path.exists() or path.is_symlink()):
            raise
        out(f"note: {exc}")
        shutil.rmtree(state_dir(name), ignore_errors=True)
        path.unlink()
        out(f"VPN profile {name} removed; secrets it kept, if any, stay (sandbox-ai secrets list)")
        return 0
    mullvad = profile.get("mullvad") or {}
    if mullvad.get("account_secret") and mullvad.get("device_id"):
        try:
            client = client or Mullvad()
            client.delete_device(client.token(read_account(mullvad["account_secret"])), mullvad["device_id"])
            out(f"Mullvad device {mullvad.get('device') or mullvad['device_id']} removed")
        except ValueError as exc:
            out(f"note: {exc}; remove the device at https://mullvad.net/account/devices")
    elif mullvad:
        out(f"note: remove the Mullvad device {mullvad.get('device')} at https://mullvad.net/account/devices")
    drop_secrets(profile)
    if profile["type"] == "openvpn":  # (written over before it goes: it held the client's key)
        secret_store().wipe_file(profiles_dir() / profile["openvpn"]["config_file"])
    shutil.rmtree(state_dir(name), ignore_errors=True)
    profile_path(name).unlink()
    out(f"VPN profile {name} removed")
    return 0


def check(name, as_json=False, podman_url=None, out=print):
    """sandbox-ai vpn check: the profile's tunnel in a container of its own, checked, then taken down."""
    profile = load_profile(name)
    podman = ["podman", *(["--remote", "--url", podman_url] if podman_url else [])]
    need_podman(["podman"])
    say = (lambda text: None) if as_json else (lambda text: out(f"vpn: {text}"))
    import uuid  # here: only a start or a check names a container with it
    container = f"sandbox-ai-vpn-check-{uuid.uuid4().hex[:8]}"
    with profile_lock(profile, "sandbox-ai vpn check", say):
        command = container_command(podman, container, profile, action="check", network=launcher().POD_NETWORK)
        data = payload(profile, "check")
        tailnet = profile["type"] == "tailscale" and not profile["tailscale"].get("exit_node")
        baseline = in_background(lambda: {} if tailnet else baseline_of(data["checks"], podman))
        tunnel = Tunnel(command, data, say)
        try:
            ready = tunnel.wait_ready(timeout=ready_timeout(profile))
        finally:
            tunnel.close()
        host = baseline()
    verdict = evaluate(profile, ready.get("tunnel") or {}, ready.get("checks") or {}, host)
    if as_json:
        out(json.dumps({**describe(profile), "tunnel": ready.get("tunnel"), "inside": ready.get("checks"),
                        "host": host, **verdict}, indent=2))
    else:
        report(profile, ready, verdict, say)
        say("all checks passed" if not verdict["failures"] else "the checks FAILED")
    return 0 if not verdict["failures"] else 1


def show(name, as_json=False, out=print):
    facts = describe(load_profile(name))
    if as_json:
        out(json.dumps(facts, indent=2))
        return 0
    for key, value in facts.items():
        if key == "settings":  # (what vpn set changes: for the app and the web; its values are in the lines above)
            continue
        out(f"{key}: {', '.join(map(str, value)) if isinstance(value, list) else value}")
    named = {key: value for key, value in facts.get("settings", {}).items() if key.endswith("secret") and value}
    for key, value in named.items():
        out(f"{key.replace('-', ' ')}: {value}")
    return 0


def list_command(as_json=False, out=print):
    rows = []
    for name in list_profiles():
        try:
            facts = describe(load_profile(name))
        except (ValueError, KeyError) as exc:
            facts = {"profile": name, "type": "?", "provider": "?", "endpoints": [], "error": str(exc)}
        rows.append(facts)
    if as_json:
        out(json.dumps(rows, indent=2))
    elif not rows:
        out("no VPN profiles; add one with: sandbox-ai vpn add NAME --wireguard FILE (or --openvpn, --mullvad, "
            "--tailscale, --tor)")
    else:
        for facts in rows:
            out(f"{facts['profile']}  {facts['type']}  {facts['provider']}  {', '.join(facts.get('endpoints') or [])}")
    return 0


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai vpn", description=__doc__.split("\n\n")[0],
                                formatter_class=help_style,
                                epilog="\n\n".join(__doc__.split("\n\n")[1:3]))
    commands = p.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="Add a VPN profile")
    add.add_argument("name")
    kind = add.add_mutually_exclusive_group(required=True)
    kind.add_argument("--wireguard", metavar="FILE", help="A wg-quick configuration (any provider, your own server)")
    kind.add_argument("--openvpn", metavar="FILE", help="An OpenVPN client configuration (.ovpn)")
    kind.add_argument("--mullvad", action="store_true", help="Register a new WireGuard key with your Mullvad account")
    kind.add_argument("--tailscale", action="store_true", help="Tailscale (or Headscale) node in the VPN container")
    kind.add_argument("--tor", action="store_true",
                      help="Tor: every TCP connection through Tor (transparent), DNS through tor, .onion names work")
    add.add_argument("--dns", action="append", default=[], metavar="IP",
                     help="Resolvers to use instead of the configuration's; repeatable")
    add.add_argument("--check-url", action="append", default=[], metavar="URL",
                     help="Address echo service for the checks (https; JSON with \"ip\" or the bare address); "
                          "repeatable, replaces the defaults")
    add.add_argument("--no-dns-probe", action="store_true", help=f"Do not ask {DNS_PROBE} where DNS leaves")
    add.add_argument("--provider", metavar="NAME", help="The provider's name (mullvad enables its own check)")
    add.add_argument("--force", action="store_true", help="Replace an existing profile of that name")
    add.add_argument("--auth-secret", metavar="SECRET", help="OpenVPN: the secret holding USER:PASSWORD")
    add.add_argument("--split", action="store_true",
                     help="OpenVPN: only the server's routes go through the tunnel (the rest stays blocked)")
    add.add_argument("--account-secret", metavar="SECRET",
                     help="Mullvad: the secret holding the account number (else it is asked for, not shown)")
    add.add_argument("--location", metavar="LOC", help="Mullvad: a country (se), city (se-sto) or relay")
    add.add_argument("--no-ipv6", action="store_true", help="Mullvad: no IPv6 in the tunnel (IPv6 is then blocked)")
    add.add_argument("--endpoint-ipv6", action="store_true", help="Mullvad: reach the relay over IPv6")
    add.add_argument("--auth-key-secret", metavar="SECRET", help="Tailscale: the secret holding an auth key")
    add.add_argument("--exit-node", metavar="HOST", help="Tailscale: all egress through this exit node")
    add.add_argument("--login-server", metavar="URL", help="Tailscale: a Headscale server")
    add.add_argument("--hostname", metavar="NAME", help="Tailscale: the node's name (default sandbox-ai-NAME)")
    add.add_argument("--ephemeral", action="store_true",
                     help="Tailscale: a new ephemeral node per start (needs an auth key; parallel starts possible)")
    add.add_argument("--tailnet-allow", action="append", default=[], metavar="CIDR",
                     help="Tailscale: what of the tailnet the agent may reach (default the whole tailnet)")
    bridges = add.add_mutually_exclusive_group()
    bridges.add_argument("--bridges", metavar="FILE",
                         help="Tor: bridge lines (obfs4 or plain) from a private (0600) file; kept in sandbox-ai secrets")
    bridges.add_argument("--bridge-secret", metavar="SECRET", help="Tor: the secret holding the bridge lines")
    add.add_argument("--exit-country", metavar="CC", help="Tor: exits only in these countries (de, or de,nl)")
    add.add_argument("--socks", action="store_true",
                     help="Tor: a SocksPort at 127.0.0.1:9050 in the sandbox (Playwright, curl, torsocks; Tor Browser "
                          "has its own with --browser torbrowser); what goes through it passes the connection proxy "
                          "by")
    setting = commands.add_parser("set", help="change a profile in place (its provider, which secret, exit node ...)",
                                  description="Change the VPN profile NAME in place, without adding it again (its "
                                              "keys stay). \"none\" clears a value that may be missing. For the "
                                              "starts from then on: a sandbox that runs keeps the VPN it was "
                                              "started with. A new key or configuration file: vpn add NAME ... "
                                              "--force.")
    setting.add_argument("name")
    setting.add_argument("--provider", metavar="NAME", help="The provider's name (mullvad enables its own check)")
    setting.add_argument("--auth-secret", metavar="SECRET", help="OpenVPN: the secret holding USER:PASSWORD")
    setting.add_argument("--account-secret", metavar="SECRET", help="Mullvad: the secret holding the account number")
    setting.add_argument("--auth-key-secret", metavar="SECRET", help="Tailscale: the secret holding an auth key")
    setting.add_argument("--exit-node", metavar="HOST", help="Tailscale: all egress through this exit node")
    setting.add_argument("--login-server", metavar="URL", help="Tailscale: a Headscale server")
    setting.add_argument("--hostname", metavar="NAME", help="Tailscale: the node's name")
    setting.add_argument("--exit-country", metavar="CC", help="Tor: exits only in these countries (de, or de,nl)")
    for sub, values in ((add, int), (setting, bootstrap_value)):
        sub.add_argument("--bootstrap-timeout", type=values, metavar="SECONDS",
                         help="Tor: seconds an attempt at the bootstrap has (more while its percentage rises; "
                              "default 300)")
        sub.add_argument("--bootstrap-attempts", type=values, metavar="N",
                         help="Tor: attempts at the bootstrap; one that stalls starts tor again (default 3)")
        sub.add_argument("--bootstrap-stall", type=values, metavar="SECONDS",
                         help="Tor: seconds without a new percentage after which an attempt has stalled (default 90)")
    rotating = commands.add_parser("rotate", help="Mullvad: a new WireGuard key for the profile's device")
    rotating.add_argument("name")
    rotating.add_argument("--account-secret", metavar="SECRET",
                          help="the secret holding the account number (else the profile's, else it is asked for)")
    helps = {"list": "the VPN profiles", "show": "what a profile sets (no key)", "remove": "remove a profile and its keys",
             "check": "bring a profile up in a container of its own and check it"}
    for name in ("list", "show", "remove", "check"):
        sub = commands.add_parser(name, help=helps[name])
        if name != "list":
            sub.add_argument("name")
        if name in ("list", "show", "check"):
            sub.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
        if name == "check":
            sub.add_argument("--podman-url", metavar="URL", help="the URL of the Podman API socket to use instead of the default")
    return p


def main(argv, out=print):
    args = parser().parse_args(argv)
    if args.command == "list":
        return list_command(args.json, out)
    if args.command == "show":
        return show(args.name, args.json, out)
    if args.command == "remove":
        return remove(args.name, out)
    if args.command == "check":
        return check(args.name, args.json, args.podman_url, out)
    if args.command == "rotate":
        return rotate(args.name, args.account_secret, out)
    if args.command == "set":
        return set_command(args, out)
    check_name(args.name)
    if not args.tor and (args.bridges or args.bridge_secret or args.exit_country or args.socks
                         or any(getattr(args, key) is not None for key in BOOTSTRAP_OPTIONS)):
        raise ValueError("--bridges, --bridge-secret, --exit-country, --socks and --bootstrap-* are for --tor")
    if profile_path(args.name).exists() and not args.force:
        raise ValueError(f"a VPN profile {args.name} exists already; add --force to replace it")
    clash = [other for other in list_profiles() if other != args.name and
             secret_name(other, "") == secret_name(args.name, "")]
    if clash:
        raise ValueError(f"{args.name} and {clash[0]} would share their secrets' names; choose another name")
    if args.wireguard:
        profile = add_wireguard(args, out)
    elif args.openvpn:
        profile = add_openvpn(args, out)
    elif args.mullvad:
        profile = add_mullvad(args, out)
    elif args.tor:
        profile = add_tor(args, out)
    else:
        profile = add_tailscale(args, out)
    save_profile(profile)
    facts = describe(profile)
    out(f"VPN profile {args.name} added: {facts['type']}, {facts['provider']}, "
        f"{', '.join(facts.get('endpoints') or [])}; check it with: sandbox-ai vpn check {args.name}")
    return 0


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
