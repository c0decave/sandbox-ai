# Part 1 of 3 of sandbox/vpn.py: not a module. vpn.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of vpn.py.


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


def runtime_parts():
    """The files of vpn_runtime.py's own code (vpn_runtime_NN_topic.py, beside it): it runs them in its namespace.
    Not a load of vpn_runtime.py; tests/test_vpn_runtime_parts.py holds this to its VPN_RUNTIME_PARTS."""
    return sorted(path.name for path in HERE.glob("vpn_runtime_[0-9][0-9]_*.py"))


def runtime_mounts():
    """The `--mount` arguments that put the runtime into a VPN or Tor container, read-only at /vpn: vpn_runtime.py and
    every part it runs (it needs them beside itself, as runtime.py's)."""
    mounts = []
    for name in ("vpn_runtime.py", *runtime_parts()):
        mounts += ["--mount", f"type=bind,src={HERE / name},dst=/vpn/{name},ro"]
    return mounts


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
    if not secret and prompt is getpass.getpass and not fixes_module().on_terminal():
        # (no terminal to type it on: the flag that gives it, not getpass's EOFError traceback - audit r2, C16)
        raise ValueError("no terminal to type the Mullvad account number on: give --account-secret NAME (a secret "
                         "with the account number: sandbox-ai secrets set NAME)")
    value = secret_store().get(secret) if secret else prompt("Mullvad account number (not shown): ")
    if value is None:
        raise ValueError(f"no secret {secret}; keep the account number with: sandbox-ai secrets set {secret}")
    value = re.sub(r"\s", "", value)
    for _ in range(0 if secret else 2):  # (typed: a slip is asked again, twice - not the end; audit r4, Q13)
        if re.fullmatch(r"[0-9]{16}", value) or not value:
            break
        print("sandbox-ai vpn: a Mullvad account number has 16 digits; type it again (Enter: cancel)", file=sys.stderr)
        value = re.sub(r"\s", "", prompt("Mullvad account number (not shown): ") or "")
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
                   *runtime_mounts(),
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
    command += [*runtime_mounts(),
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
