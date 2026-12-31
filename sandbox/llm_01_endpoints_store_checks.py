# Part 1 of 4 of sandbox/llm.py: not a module. llm.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of llm.py.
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


_filelock = None


def settings_lock(file, timeout=None):
    """The lock of a read-modify-write of the settings file FILE (filelock.py): commands that run at the same time
    never lose each other's change. TIMEOUT: seconds to wait for it (filelock's own by default)."""
    global _filelock
    if _filelock is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_filelock", HERE / "filelock.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _filelock = loaded
    return _filelock.locked(file) if timeout is None else _filelock.locked(file, timeout)
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode")  # the launcher's agents (a test keeps both the same)
SECRET = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
HEADER = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,63}")
VPN_PROFILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")  # as sandbox-ai vpn names them (vpn.PROFILE_NAME)
# Model ids as servers report them ("qwen2.5-coder:7b", "org/Model-GGUF"); ASCII, so they fit every config format.
MODEL_NAME = re.compile(r"[\w.:/@+-]{1,200}", re.ASCII)
# Headers the proxy cannot set for a server: they frame the request or route it.
RESERVED_HEADERS = {"host", "content-length", "transfer-encoding", "connection", "upgrade", "te", "trailer",
                    "expect", "keep-alive", "proxy-authorization", "proxy-connection"}
KINDS = {
    "ollama": {"label": "Ollama", "port": 11434},
    "lmstudio": {"label": "LM Studio", "port": 1234},
    "llamacpp": {"label": "llama.cpp server", "port": 8080},
    "vllm": {"label": "vLLM", "port": 8000},
    "openai-compatible": {"label": "OpenAI-compatible server", "port": None},
}
# Plain http is accepted to these (and the host's loopback): private, CGNAT (Tailscale), link-local IPv4,
# unique-local IPv6 (Tailscale's fd7a:115c:a1e0::/48 too).
LOCAL_NETWORKS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
                                                     "100.64.0.0/10", "169.254.0.0/16", "fc00::/7")]
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
STORE_LIMIT = 1 << 20
CA_LIMIT = 1 << 20
RESPONSE_LIMIT = 8 << 20
TIMEOUT = 10


def printable(text):
    """TEXT safe for a terminal: control, bidi and other non-printable characters escaped."""
    return "".join(c if c in "\n\t" or c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256
                   else f"\\u{ord(c):04x}" for c in str(text))


def load_secret_store_module():
    spec = importlib.util.spec_from_file_location("sandbox_secret_store_llm", HERE / "secret_store.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_traffic_module():
    spec = importlib.util.spec_from_file_location("sandbox_llm_traffic_llm", HERE / "llm_traffic.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_providers = None


def providers_module():
    """cloud_providers.py (OpenRouter, Mistral and Melious as presets, listings and errors), loaded once."""
    global _providers
    if _providers is None:
        with LOADING:
            if _providers is None:
                spec = importlib.util.spec_from_file_location("sandbox_cloud_providers_llm",
                                                              HERE / "cloud_providers.py")
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _providers = loaded
    return _providers


_limits = None


def limits_module():
    """limits.py (the limits an account or API key has left), loaded once."""
    global _limits
    if _limits is None:
        with LOADING:
            if _limits is None:
                spec = importlib.util.spec_from_file_location("sandbox_limits_llm", HERE / "limits.py")
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _limits = loaded
    return _limits


def provider_of(endpoint):
    """The cloud provider (openrouter, mistral, melious) an endpoint points at, by its host, else None."""
    return providers_module().provider_of(endpoint)


def load_vpn_module():
    spec = importlib.util.spec_from_file_location("sandbox_vpn_llm", HERE / "vpn.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- URLs and addresses --------------------------------------------------------------------------------

URL = re.compile(r"(https?)://(\[[0-9A-Fa-f:.]{2,45}\]|[A-Za-z0-9.-]{1,253})(?::([0-9]{1,5}))?(/[A-Za-z0-9._~/-]{0,200})?")


def address_kind(ip):
    """"loopback", "local" (plain http allowed), "public" or "invalid" for an IP address."""
    ip = ipaddress.ip_address(ip)
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_loopback:
        return "loopback"
    # A link-local IPv6 address needs a scope ID, which no URL here carries.
    if ip.is_unspecified or ip.is_multicast or (ip.version == 4 and ip.is_reserved) or \
            (ip.version == 6 and ip.is_link_local):
        return "invalid"
    if any(ip.version == net.version and ip in net for net in LOCAL_NETWORKS):
        return "local"
    return "public"


def parse_url(url, keep_v1=False):
    """The parts of an endpoint URL: scheme, host (lower case; IPv6 without brackets), hostform (as in a URL),
    port, prefix ("" or "/a/b"), address (an IP literal, else None), loopback, origin and url (normalized),
    note (what was changed). KEEP_V1 (an endpoint added with --no-v1: the URL is the OpenAI base itself): a trailing
    /v1 stays in the prefix. ValueError names what is wrong."""
    match = URL.fullmatch(url) if isinstance(url, str) else None
    if not match:
        raise ValueError(f"expected http(s)://HOST[:PORT][/PREFIX], without user, query or fragment: "
                         f"{printable(url)!r}")
    scheme, host, port, path = match[1], match[2].lower(), match[3], match[4] or ""
    address = None
    if host.startswith("["):
        host = host[1:-1]
        try:
            address = ipaddress.IPv6Address(host)
        except ValueError:
            raise ValueError(f"invalid IPv6 address: {printable(url)!r}") from None
        host = str(address)
    elif re.fullmatch(r"[0-9.]+", host):
        try:
            address = ipaddress.IPv4Address(host)
        except ValueError:
            raise ValueError(f"invalid IPv4 address: {printable(url)!r}") from None
        host = str(address)
    elif any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part) for part in host.split(".")):
        raise ValueError(f"invalid host name: {printable(url)!r}")
    default = 443 if scheme == "https" else 80
    port = int(port) if port else default
    if not 1 <= port <= 65535:
        raise ValueError(f"port out of range: {printable(url)!r}")
    segments = [part for part in path.split("/") if part]
    if any(part in (".", "..") for part in segments):
        raise ValueError(f"the path may not contain . or .. segments: {printable(url)!r}")
    note = None
    if segments and segments[-1] == "v1" and not keep_v1:
        # The root is kept; each agent adds the API path it needs (/v1 for OpenAI's API, /v1/messages ...).
        segments, note = segments[:-1], "the trailing /v1 was dropped: the URL names the server's root"
    prefix = "".join("/" + part for part in segments)
    loopback = host == "localhost" or (address is not None and address_kind(address) == "loopback")
    if loopback and host not in LOOPBACK_HOSTS:
        raise ValueError(f"only 127.0.0.1, ::1 or localhost reach the host's loopback: {printable(url)!r}")
    if address is not None and address_kind(address) == "invalid":
        raise ValueError(f"not an address a server can have: {printable(url)!r}")
    hostform = f"[{host}]" if ":" in host else host
    origin = f"{scheme}://{hostform}" + ("" if port == default else f":{port}")
    return {"scheme": scheme, "host": host, "hostform": hostform, "port": port, "prefix": prefix,
            "address": str(address) if address is not None else None, "loopback": loopback,
            "origin": origin, "url": origin + prefix, "note": note}


def plain_http_problem(parsed, addresses=None):
    """Why plain http to this endpoint is refused (None if it is fine): only the host's loopback and local
    addresses (private, CGNAT, unique-local) get it. ADDRESSES are a host name's resolved addresses; a name
    that is not resolved yet is checked when it is."""
    if parsed["scheme"] != "http" or parsed["loopback"]:
        return None
    candidates = [parsed["address"]] if parsed["address"] else list(addresses or [])
    public = [a for a in candidates if address_kind(a) != "local"]
    if public:
        return (f"plain http to {', '.join(public)} would cross networks you do not control unencrypted; use "
                "https, or --insecure-http if you accept that")
    return None


def plain_http_resolved(parsed, resolver=None):
    """(why plain http to PARSED is refused or None, whether its name did not resolve): plain_http_problem with a
    host name resolved here first, as `llm add` and the "test connection" before it check it. A name that does not
    resolve now is checked again at every start."""
    if parsed["scheme"] != "http" or parsed["loopback"] or parsed["address"]:
        return plain_http_problem(parsed), False
    try:
        addresses = (resolver or resolve)(parsed["host"], parsed["port"])
    except OSError:
        return None, True
    return plain_http_problem(parsed, addresses), False


# --- the store -----------------------------------------------------------------------------------------

def config_dir():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai"


def store_path():
    return config_dir() / "llm.json"


def ca_dir():
    return config_dir() / "llm"


def read_private(path, limit, what):
    """Bytes of a regular file of ours that only we can write; never through a symlink."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        raise
    except OSError as exc:
        reason = "it is a symlink" if exc.errno == 40 else exc.strerror
        raise ValueError(f"{what} {path}: {reason}") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"{what} {path} is not a regular file")
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise ValueError(f"{what} {path} must belong to you and be writable by you only")
        data = os.read(fd, limit + 1)
    finally:
        os.close(fd)
    if len(data) > limit:
        raise ValueError(f"{what} {path} is larger than {limit >> 10} KiB")
    return data


def write_private(path, data):
    """Replace PATH atomically with DATA (mode 0600) in a 0700 directory; a symlink at PATH is replaced, not
    followed."""
    import tempfile
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    fd, temporary = tempfile.mkstemp(prefix=".llm-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(data)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def load_store(path=None):
    """{"version": 1, "endpoints": {NAME: record}}; empty without a file."""
    path = Path(path or store_path())
    try:
        data = read_private(path, STORE_LIMIT, "The LLM endpoints file")
    except FileNotFoundError:
        return {"version": 1, "endpoints": {}}
    try:
        store = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        raise ValueError(f"The LLM endpoints file {path} is not valid JSON") from None
    if not isinstance(store, dict) or store.get("version") != 1 or not isinstance(store.get("endpoints"), dict):
        raise ValueError(f"The LLM endpoints file {path}: expected version 1 with an object \"endpoints\"")
    return store


def save_store(store, path=None):
    write_private(Path(path or store_path()), (json.dumps(store, indent=2, sort_keys=True) + "\n").encode())


def check_record(name, record):
    """A stored endpoint, checked field by field (the file may have been edited by hand) and with its URL's
    parts under "parsed"; ValueError names the endpoint and the field."""
    where = f"LLM endpoint {printable(name)}"
    if not NAME.fullmatch(name) or not isinstance(record, dict):
        raise ValueError(f"{where}: invalid entry")
    known = {"kind", "url", "api_key_secret", "headers", "ca", "vpn", "model", "anthropic", "insecure_http",
             "models", "checked", "contexts", "vision", "params", "forced", "loop_guard", "evict", "memory_gb",
             "shared_from", "translate", "native", "native_not", "no_v1"}
    if set(record) - known:
        raise ValueError(f"{where}: unknown fields {sorted(set(record) - known)}")
    if not isinstance(record.get("kind"), str) or record["kind"] not in KINDS:  # (a list in a file edited by hand)
        raise ValueError(f"{where}: kind is one of {', '.join(KINDS)}")
    try:
        parsed = parse_url(record.get("url"), keep_v1=record.get("no_v1") is True)
    except ValueError as exc:
        raise ValueError(f"{where}: url: {exc}") from None
    secret = record.get("api_key_secret")
    if secret is not None and (not isinstance(secret, str) or not SECRET.fullmatch(secret)):
        raise ValueError(f"{where}: api_key_secret names a secret (letters, digits, _)")
    headers = record.get("headers", {})
    if not isinstance(headers, dict) or not all(
            isinstance(k, str) and HEADER.fullmatch(k) and k.lower() not in RESERVED_HEADERS and
            isinstance(v, str) and SECRET.fullmatch(v) for k, v in headers.items()):
        raise ValueError(f"{where}: headers maps header names to secret names")
    lowered = [k.lower() for k in headers]
    if len(set(lowered)) != len(lowered):
        raise ValueError(f"{where}: a header is named twice")
    if secret and {"authorization", "x-api-key"} & set(lowered):
        raise ValueError(f"{where}: the key goes into Authorization or x-api-key already; drop that header secret")
    ca = record.get("ca")
    if ca is not None and (not isinstance(ca, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}\.pem", ca)):
        raise ValueError(f"{where}: ca is the name of a file in {ca_dir()}")
    vpn = record.get("vpn")
    if vpn is not None and (not isinstance(vpn, str) or not VPN_PROFILE.fullmatch(vpn)):
        raise ValueError(f"{where}: vpn names a VPN profile")
    model = record.get("model")
    if model is not None and (not isinstance(model, str) or not MODEL_NAME.fullmatch(model)):
        raise ValueError(f"{where}: model is a model name")
    for flag in ("anthropic", "insecure_http", "no_v1"):
        if not isinstance(record.get(flag, False), bool):
            raise ValueError(f"{where}: {flag} is true or false")
    models = record.get("models", [])
    if not isinstance(models, list) or not all(isinstance(m, str) and MODEL_NAME.fullmatch(m) for m in models):
        raise ValueError(f"{where}: models is a list of model names")
    contexts = record.get("contexts", {})
    if not isinstance(contexts, dict) or not all(isinstance(m, str) and MODEL_NAME.fullmatch(m) and context_value(n)
                                                 for m, n in contexts.items()):
        raise ValueError(f"{where}: contexts maps model names to their context window (tokens)")
    vision = record.get("vision", [])
    if not isinstance(vision, list) or not all(isinstance(m, str) and MODEL_NAME.fullmatch(m) for m in vision):
        raise ValueError(f"{where}: vision is a list of model names (the models that read images)")
    check_params(where, record["kind"], record.get("params", {}), record.get("forced", {}), record.get("loop_guard"))
    if record.get("evict", "never") not in EVICT:
        raise ValueError(f"{where}: evict is never or allow")
    if record.get("translate", "auto") not in TRANSLATE:
        raise ValueError(f"{where}: translate is one of {', '.join(TRANSLATE)}")
    native = record.get("native", [])
    if not isinstance(native, list) or not all(api in ("messages", "responses") for api in native):
        raise ValueError(f"{where}: native lists the APIs a check found at the server (messages, responses)")
    native_not = record.get("native_not", [])
    if not isinstance(native_not, list) or not all(api in ("messages", "responses") for api in native_not):
        raise ValueError(f"{where}: native_not lists the APIs a check did not find at the server (messages, responses)")
    if record.get("memory_gb") is not None and memory_value(record["memory_gb"]) is None:
        raise ValueError(f"{where}: memory_gb is the server's memory in GB (a number from 1 to {MEMORY_MAX_GB})")
    shared_from = record.get("shared_from")
    if shared_from is not None and (not isinstance(shared_from, str) or
                                    not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", shared_from)):
        raise ValueError(f"{where}: shared_from names the machine that shares the server (llm share there)")
    if parsed["scheme"] == "http" and not record.get("insecure_http"):
        problem = plain_http_problem(parsed)
        if problem:
            raise ValueError(f"{where}: {problem}")
    return {"name": name, "kind": record["kind"], "url": parsed["url"], "api_key_secret": secret,
            "headers": dict(headers), "ca": ca, "vpn": vpn, "model": model,
            "anthropic": record.get("anthropic", False), "insecure_http": record.get("insecure_http", False),
            "models": list(models), "checked": record.get("checked"), "contexts": dict(contexts),
            "vision": list(vision), "params": {scope: dict(values) for scope, values in record.get("params", {}).items()},
            "forced": {scope: list(keys) for scope, keys in record.get("forced", {}).items()},
            "loop_guard": dict(record.get("loop_guard") or {}), "evict": record.get("evict", "never"),
            "memory_gb": record.get("memory_gb"), "shared_from": shared_from, "parsed": parsed,
            "translate": record.get("translate", "auto"), "native": [api for api in ("messages", "responses")
                                                                      if api in native],
            "native_not": [api for api in ("messages", "responses") if api in native_not and api not in native],
            "no_v1": record.get("no_v1", False)}


MEMORY_MAX_GB = 65536


def memory_value(value):
    """VALUE (GB) as the store keeps a server's memory (a whole number when it is one), or None when it is none."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 1 <= value <= MEMORY_MAX_GB:
        return None
    return int(value) if float(value).is_integer() else round(float(value), 1)


def missing_error(message, *args, **kwargs):
    """The refusal MESSAGE as a ValueError that carries what fixes it (fixes.fix(*ARGS, **KWARGS)): a start lists it
    with everything else it lacks (fixes.py)."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_fixes", HERE / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    error = ValueError(message)
    error.fixes = [fixes.fix(*args, **kwargs)]
    return error


def endpoint(name, path=None):
    """The checked endpoint NAME; ValueError if there is none."""
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError(name_refusal(name))
    store = load_store(path)
    if name not in store["endpoints"]:
        known = ", ".join(sorted(store["endpoints"])) or "none yet"
        usual = KINDS.get(name) or {}
        if usual.get("port"):
            # A server named for its kind (ollama, lmstudio, llamacpp, vllm), the way every LLM preset names its own:
            # added at the kind's usual address on this host's loopback - the server runs here. Another address (a
            # machine of your network) is yours to name with llm add, the text says so.
            url = f"http://127.0.0.1:{usual['port']}"
            raise missing_error(
                f"no LLM endpoint {name} (known: {known}); add one with: sandbox-ai llm add {name} --kind {name} "
                f"--url {url} (or the address of your server)",
                "llm", name, f"the LLM server {name} is not added on this host",
                f"add it at its usual address on this host, {url} ({usual['label']} must run here; a server at "
                f"another address: sandbox-ai llm add {name} --kind {name} --url URL; its model is the one it lists "
                "when it lists exactly one, else yours to name: --llm NAME:MODEL)",
                [["sandbox-ai", "llm", "add", name, "--kind", name, "--url", url]], duration="seconds",
                security=f"the sandbox may reach port {usual['port']} of this host's loopback (that one port, "
                         "Podman only): the server there answers the agent's requests")
        raise missing_error(
            f"no LLM endpoint {name} (known: {known}); add one with: sandbox-ai llm add {name} --kind KIND --url URL",
            "llm", name, f"the LLM server {name} is not added on this host", "add it with its kind and address",
            [["sandbox-ai", "llm", "add", name, "--kind", "KIND", "--url", "URL"]],
            manual="its kind (ollama, lmstudio, llamacpp, vllm, openai ...) and address are yours to name")
    return check_record(name, store["endpoints"][name])


def record_of(endpoint):
    """The stored form of a checked endpoint."""
    record = {key: endpoint[key] for key in ("kind", "url", "api_key_secret", "headers", "ca", "vpn", "model",
                                              "anthropic", "insecure_http", "models", "checked", "contexts",
                                              "vision", "params", "forced", "loop_guard", "evict", "no_v1")
              if key in endpoint and (key != "evict" or endpoint[key] != "never")}
    kept = {key: value for key, value in record.items() if value is not None and value is not False
            and value != {} and value != []}
    return kept


def ca_text(endpoint):
    """The PEM text of the endpoint's own CA (copied into ca_dir() by `llm add`), or None. A test of a server that
    is not registered yet (discover_url) carries the text itself, not a file of the store."""
    if endpoint.get("ca_text"):
        return endpoint["ca_text"]
    if not endpoint.get("ca"):
        return None
    try:
        return read_private(ca_dir() / endpoint["ca"], CA_LIMIT, f"The CA of LLM endpoint {endpoint['name']}").decode()
    except FileNotFoundError:
        raise ValueError(f"LLM endpoint {endpoint['name']}: its CA {ca_dir() / endpoint['ca']} is missing; add the "
                         "endpoint again with --ca FILE") from None
    except UnicodeDecodeError:
        raise ValueError(f"LLM endpoint {endpoint['name']}: its CA is not PEM text") from None


def check_ca(text, source):
    """TEXT holds PEM certificates the TLS library accepts as CAs."""
    if "-----BEGIN CERTIFICATE-----" not in text:
        raise ValueError(f"--ca {source}: no PEM certificate (-----BEGIN CERTIFICATE-----)")
    import ssl
    try:
        ssl.create_default_context().load_verify_locations(cadata=text)
    except (ssl.SSLError, ValueError) as exc:
        raise ValueError(f"--ca {source}: not a usable CA certificate: {printable(exc)}") from None


def secret_trouble(endpoint, name, why=None):
    """The words for a secret NAME of ENDPOINT that is not there ("no secret NAME; keep one with: ..." - the refusal's
    shape that the fixes and the app offer to keep it from): on which host, where else it may be (the system keyring
    that a start from here cannot reach; the host the server is shared from, whose key was never sent here)."""
    import socket
    named = f"LLM endpoint {endpoint['name']}: no secret {name}"
    text = f"{named} for the header {why}; keep it with: " if why else f"{named}; keep one with: "
    text += f"sandbox-ai secrets set {name}"
    host = socket.gethostname()
    text += f" (on this host, {host})" if host else " (on this host)"
    origin = endpoint.get("shared_from")
    if isinstance(origin, str) and origin:
        text += (f"; this server is shared from {origin}, which sent its key here only if it was asked to: there, "
                 f"sandbox-ai llm share {endpoint['name']} --key-to THIS_HOST (this host's name in sandbox-ai "
                 f"hosts there), or sandbox-ai secrets send {name} THIS_HOST")
    try:
        text += getattr(load_secret_store_module(), "missing_text", lambda _name: "")(name)
    except (OSError, ValueError, ImportError):
        pass
    return text


def locked_trouble(endpoint, name):
    return (f"LLM endpoint {endpoint['name']}: the secret {name} is kept in the encrypted private files, and they are "
            "locked (nothing here holds the primary password's key): sandbox-ai secrets unlock")


def read_secret(endpoint, get, name):
    """The value of the secret NAME: None when it is not kept; ValueError (locked: its own words) else."""
    try:
        return get(name)
    except ValueError as exc:
        if type(exc).__name__ == "Locked":
            raise ValueError(locked_trouble(endpoint, name)) from None
        raise


def secret_values(endpoint, get=None):
    """(key or None, [(header, value)]) from sandbox-ai secrets; values are checked to be one header line and are
    never part of an error message."""
    get = get or load_secret_store_module().get
    key = None
    if endpoint.get("api_key_secret"):
        name = endpoint["api_key_secret"]
        key = read_secret(endpoint, get, name)
        if key is None:
            raise ValueError(secret_trouble(endpoint, name))
        key = key.strip()
        # One header value, no spaces: what API keys look like, and nothing that could add a header.
        if not re.fullmatch(r"[\x21-\x7e]{1,4096}", key):
            raise ValueError(f"LLM endpoint {endpoint['name']}: the secret {name} does not look like an API key "
                             "(one word of printable ASCII)")
    headers = []
    for header, name in sorted(endpoint.get("headers", {}).items()):
        value = read_secret(endpoint, get, name)
        if value is None:
            raise ValueError(secret_trouble(endpoint, name, header))
        value = value.strip()
        if not re.fullmatch(r"[\x21-\x7e](?:[\x20-\x7e]{0,4094}[\x21-\x7e])?", value):
            raise ValueError(f"LLM endpoint {endpoint['name']}: the secret {name} is not one line of printable ASCII")
        headers.append((header, value))
    return key, headers


# --- talking to a server from the host (models, check) ---------------------------------------------------
# urllib.request, http.client and ssl are loaded where a request is made: they take about 20 ms to load, half of an
# `llm list` (which the app asks every host for), which talks to no server.

_handlers = None


def handlers():
    """(NoRedirect, PinnedHTTPConnection, PinnedHTTPHandler), made once, at the first request."""
    global _handlers
    if _handlers is None:
        with LOADING:
            if _handlers is None:
                _handlers = http_handlers()
    return _handlers


def http_handlers():
    import socket
    import http.client
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        """A redirect would carry the key to wherever the server points; never followed."""

        def redirect_request(self, req, fp, code, msg, headers, newurl):
            raise urllib.error.HTTPError(req.full_url, code, f"redirect to {printable(newurl)[:200]} not followed",
                                         headers, fp)

    class PinnedHTTPConnection(http.client.HTTPConnection):
        """A plain http connection to ADDRESS, the address checked (plain_http_problem) for the URL's host name: not
        one the name resolves to a moment later."""

        def __init__(self, host, address=None, **kwargs):
            super().__init__(host, **kwargs)
            self.pinned = address

        def connect(self):
            self.sock = socket.create_connection((self.pinned, self.port), self.timeout, self.source_address)

    class PinnedHTTPHandler(urllib.request.HTTPHandler):
        def __init__(self, address):
            super().__init__()
            self.address = address

        def http_open(self, req):
            return self.do_open(lambda host, **kwargs: PinnedHTTPConnection(host, address=self.address, **kwargs), req)

    return NoRedirect, PinnedHTTPConnection, PinnedHTTPHandler


def __getattr__(name):
    """llm.NoRedirect, llm.PinnedHTTPConnection and llm.PinnedHTTPHandler, made on first use."""
    names = ("NoRedirect", "PinnedHTTPConnection", "PinnedHTTPHandler")
    if name in names:
        return handlers()[names.index(name)]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def tls_context(endpoint):
    import ssl
    context = ssl.create_default_context()
    ca = ca_text(endpoint)
    if ca:
        context.load_verify_locations(cadata=ca)
    return context


OPENAI_PATHS = ("/v1/models", "/v1/chat/completions", "/v1/responses", "/v1/completions", "/v1/embeddings")


def api_path(endpoint, path):
    """PATH (as the callers write it: /v1/models, /v1/chat/completions ...) as ENDPOINT has it: an endpoint added with
    --no-v1 (its URL is the OpenAI base itself, Gemini's .../v1beta/openai) has the OpenAI API's paths without the /v1;
    every other path (Anthropic's /v1/messages, a server's own /api/...) stays."""
    if endpoint.get("no_v1") and any(path == known or path.startswith((known + "?", known + "/"))
                                     for known in OPENAI_PATHS):
        return path[3:]
    return path


class Client:
    """Requests to one endpoint from the host, with its key and headers, its CA, no proxy, no redirects. A key or
    header secret goes over plain http only where `llm add` accepts it: the host's loopback and local addresses, or an
    endpoint added with --insecure-http. The name is resolved and checked for every request, and the request goes to
    the address checked."""

    def __init__(self, endpoint, get=None, timeout=TIMEOUT, opener=None):
        self.endpoint, self.timeout = endpoint, timeout
        key, headers = secret_values(endpoint, get)
        self.secret = bool(key or headers)
        self.headers = {"Accept": "application/json", "User-Agent": "sandbox-ai"}
        if key:
            self.headers["Authorization"] = f"Bearer {key}"
        self.headers.update(dict(headers))
        parsed = endpoint["parsed"]
        self.pinned = bool(key or headers) and parsed["scheme"] == "http" and not parsed["loopback"] \
            and not endpoint.get("insecure_http")
        context = tls_context(endpoint) if parsed["scheme"] == "https" else None
        self.given = opener
        import urllib.request
        # A remote server must not be reached through the host's HTTP proxy variables.
        self.opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({}), handlers()[0](),
                                                            urllib.request.HTTPSHandler(context=context))

    def checked_opener(self, resolver=None):
        """The opener for a request: for a keyed plain http one, after the host's addresses were checked now, one that
        connects to the address checked; ValueError where the key would cross networks unencrypted."""
        if not self.pinned:
            return self.opener
        parsed = self.endpoint["parsed"]
        try:
            addresses = [parsed["address"]] if parsed["address"] else (resolver or resolve)(parsed["host"],
                                                                                             parsed["port"])
        except OSError as exc:
            raise ValueError(f"{parsed['host']} does not resolve: {printable(exc)}") from None
        problem = plain_http_problem(parsed, addresses)
        if problem or not addresses:
            raise ValueError(f"{problem or 'no address'} (the API key would go with it; nothing was sent)")
        import urllib.request
        no_redirect, _, pinned_handler = handlers()
        return self.given or urllib.request.build_opener(urllib.request.ProxyHandler({}), no_redirect(),
                                                         pinned_handler(addresses[0]))

    def call(self, path, body=None):
        """(status, bytes) of GET PATH (POST with BODY, a dict) below the endpoint's root; OSError when there is no
        answer at all; ValueError for a key that would go over plain http to a public address."""
        import urllib.request
        data = None if body is None else json.dumps(body).encode()
        headers = dict(self.headers, **({"Content-Type": "application/json"} if data is not None else {}))
        path = api_path(self.endpoint, path)
        request = urllib.request.Request(self.endpoint["url"] + path, data=data, headers=headers,
                                         method="GET" if data is None else "POST")
        opener = self.checked_opener()
        try:
            with opener.open(request, timeout=self.timeout) as response:
                return response.status, response.read(RESPONSE_LIMIT + 1)[:RESPONSE_LIMIT]
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, exc.read(65536) if exc.fp else b""

    def text(self, path):
        """The text answer of GET PATH (Prometheus' /metrics); ValueError as json() says it."""
        return self.json(path, parse=lambda data: data.decode("utf-8"))

    def json(self, path, parse=json.loads, body=None):
        """The JSON answer of GET PATH (POST with BODY, a dict); ValueError says what went wrong (never with a
        secret)."""
        import ssl
        begun = time.monotonic()
        path = api_path(self.endpoint, path)
        where = f"{'POST' if body is not None else 'GET'} {self.endpoint['url']}{path}"
        try:
            status, data = self.call(path, body)
        except (OSError, ssl.SSLError) as exc:
            # (polled by the app's model server page: said once until it answers again)
            LOG.changed(("llm reached", self.endpoint["url"]), False, "llm",
                        f"{where}: no answer after {time.monotonic() - begun:.1f} s: "
                        f"{printable(getattr(exc, 'reason', exc))}", "WARNING")
            raise ValueError(f"{self.endpoint['url']}{path}: {printable(getattr(exc, 'reason', exc))}") from None
        if LOG.state(("llm reached", self.endpoint["url"])) is False:
            LOG.changed(("llm reached", self.endpoint["url"]), True, "llm", f"{self.endpoint['url']} answers again")
        LOG.log("DEBUG" if status == 200 else "INFO", "llm",
                f"{where}: HTTP {status} after {time.monotonic() - begun:.1f} s")
        if status in (401, 403):
            raise ValueError(f"{self.endpoint['url']}{path}: the server refused the key (HTTP {status})")
        if 300 <= status < 400:
            raise ValueError(f"{self.endpoint['url']}{path}: HTTP {status}, a redirect, which is not followed (it "
                             "would carry the key elsewhere); register the URL it points to")
        if status != 200:
            raise ValueError(f"{self.endpoint['url']}{path}: HTTP {status}")
        try:
            return parse(data)
        except (ValueError, RecursionError):
            raise ValueError(f"{self.endpoint['url']}{path}: the answer is not "
                             f"{'JSON' if parse is json.loads else 'text'}") from None


class VPNClient(Client):
    """Requests to an endpoint added with --vpn: sent through that profile's tunnel (a container of its own,
    vpn.channel), the name resolved by the VPN's resolvers. The same rules as from the host: the key over plain http
    only to a local address (the address checked in the tunnel), unless --insecure-http; no redirect followed."""

    def __init__(self, endpoint, tunnel, get=None, timeout=TIMEOUT):
        super().__init__(endpoint, get, timeout, opener=object())  # (no opener: every request goes through TUNNEL)
        self.tunnel = tunnel

    def call(self, path, body=None):
        import base64
        data = None if body is None else json.dumps(body).encode()
        headers = dict(self.headers, **({"Content-Type": "application/json"} if data is not None else {}))
        path = api_path(self.endpoint, path)
        try:
            answer = self.tunnel.request(
                "http", wait=self.timeout + 15, timeout=self.timeout, url=self.endpoint["url"] + path,
                method="GET" if data is None else "POST", headers=headers,
                body=base64.b64encode(data).decode() if data is not None else None,
                ca=ca_text(self.endpoint) or None, secret=self.secret, limit=RESPONSE_LIMIT,
                plain_networks=None if self.endpoint.get("insecure_http") else [str(n) for n in LOCAL_NETWORKS])
        except ValueError as exc:
            raise OSError(f"through the VPN {self.endpoint.get('vpn')}: {exc}") from None
        return answer["status"], base64.b64decode(answer.get("body") or "")


@contextlib.contextmanager
def through_vpn(endpoint, podman_url=None):
    """The endpoint's VPN tunnel (vpn.channel) while the block runs, or None for an endpoint without --vpn."""
    if not endpoint.get("vpn"):
        yield None
        return
    with load_vpn_module().channel(endpoint["vpn"], podman_url) as tunnel:
        yield tunnel


def model_date(value):
    """The date of a model as its server gives it (OpenAI's "created": seconds since 1970; Ollama's "modified_at": ISO
    8601), as YYYY-MM-DD; "" when there is none."""
    if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value < 32503680000:
        return time.strftime("%Y-%m-%d", time.gmtime(value))
    if isinstance(value, str) and re.match(r"\d{4}-\d{2}-\d{2}", value):
        return value[:10]
    return ""


def with_date(details, value):
    """DETAILS with the model's date (its version as the server knows it) appended."""
    date = model_date(value)
    return ", ".join(part for part in (details, date) if part)


def lmstudio_native(fetch):
    """{key: model} of LM Studio's own REST API (0.4 and later: GET /api/v1/models, {"models": [{key, type,
    size_bytes, params_string, quantization: {name}, max_context_length, loaded_instances: [{id, config:
    {context_length}}]}]}); {} where it has none (older, or behind a gateway)."""
    try:
        listed = fetch("/api/v1/models")["models"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    if not isinstance(listed, list):
        return {}
    return {m["key"]: m for m in listed if isinstance(m, dict) and isinstance(m.get("key"), str)}


def lmstudio_quantization(model):
    value = model.get("quantization")
    return value.get("name") if isinstance(value, dict) else None


def discover_raw(kind, fetch, provider=None):
    """Models of a server as [{name, size, loaded, details}] (untrusted: see clean_models). FETCH(PATH) returns the
    JSON of GET PATH below the server's root."""
    if kind == "ollama":
        tags = fetch("/api/tags")["models"]
        try:
            loaded = {model["name"] for model in fetch("/api/ps")["models"]}
        except (OSError, ValueError, KeyError, TypeError):
            loaded = None
        return [{"name": m["name"], "size": m.get("size"), "loaded": None if loaded is None else m["name"] in loaded,
                 "details": with_date(" ".join(v for v in (m.get("details", {}).get("parameter_size"),
                                                          m.get("details", {}).get("quantization_level")) if v),
                                      m.get("modified_at")),
                 "arch": m.get("details", {}).get("family"), "parameters": m.get("details", {}).get("parameter_size"),
                 "quantization": m.get("details", {}).get("quantization_level"),
                 # (its families: clip for a vision model, bert for an embedding model)
                 "families": m.get("details", {}).get("families")}
                for m in tags]
    if kind == "lmstudio":
        # LM Studio 0.4's own REST API (/api/v1/models) has each model's size (size_bytes) and its loaded instances;
        # the v0 API (state loaded/not-loaded, no size) names the models as before. Either may be missing.
        native = lmstudio_native(fetch)
        try:
            data = fetch("/api/v0/models")["data"]
            return [{"name": m["id"], "size": (native.get(m["id"]) or {}).get("size_bytes"),
                     "loaded": m.get("state") == "loaded",
                     "details": m.get("quantization", ""), "type": m.get("type"), "arch": m.get("arch"),
                     "parameters": (native.get(m["id"]) or {}).get("params_string"),
                     "quantization": m.get("quantization"), "context": m.get("max_context_length"),
                     "capabilities": ["vision"] if m.get("type") == "vlm" or (native.get(m["id"]) or {}).get("vision")
                     else []}
                    for m in data if m.get("type") in ("llm", "vlm")]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        if native:
            return [{"name": key, "size": m.get("size_bytes"), "loaded": bool(m.get("loaded_instances")),
                     "details": "", "type": m.get("type"), "arch": m.get("architecture"),
                     "parameters": m.get("params_string"), "quantization": lmstudio_quantization(m),
                     "context": m.get("max_context_length"),
                     "capabilities": ["vision"] if m.get("vision") or (m.get("capabilities") or {}).get("vision")
                     is True else []}
                    for key, m in native.items() if m.get("type") == "llm"]
        # Older LM Studio, or one behind a gateway: the OpenAI-compatible listing only.
        return [{"name": m["id"], "size": None, "loaded": None, "details": with_date("", m.get("created"))}
                for m in fetch("/v1/models")["data"]]
    if kind == "vllm":
        # vLLM serves exactly the models it has loaded.
        return [{"name": m["id"], "size": None, "loaded": True,
                 "details": with_date(f"max_model_len {m['max_model_len']}" if m.get("max_model_len") else "",
                                      m.get("created")), "context": m.get("max_model_len")}
                for m in fetch("/v1/models")["data"]]
    if kind == "llamacpp":
        answer = fetch("/v1/models")
        result = []
        for m in answer["data"]:
            meta = m.get("meta") if isinstance(m.get("meta"), dict) else {}
            status = m.get("status") if isinstance(m.get("status"), dict) else {}
            # A single model is loaded; the router mode reports a status per model.
            loaded = status["value"] == "loaded" if isinstance(status.get("value"), str) else (True if not status else None)
            result.append({"name": m["id"], "size": meta.get("size"), "loaded": loaded,
                           "details": with_date(f"n_ctx_train {meta['n_ctx_train']}" if meta.get("n_ctx_train")
                                                else "", m.get("created")),
                           "parameters": params_text(meta.get("n_params"))})
        return result
    if kind == "openai-compatible":
        return openai_listing(fetch, provider)
    raise ValueError(f"Unknown server type: {kind}")


def openai_listing(fetch, provider=None):
    """The models of an OpenAI-compatible server (its /v1/models): OpenRouter names each model's modalities
    (architecture: input/output), context, prices (USD per token) and supported parameters (tools), Mistral its
    max_context_length and capabilities (function_calling, vision, completion_chat), Melious the metadata of
    ?include_meta=true (cloud_providers.py's readers take what they know and leave out the rest). PROVIDER (a cloud
    provider's id): Melious is asked for its metadata first."""
    reader = providers_module()
    answer = None
    if provider == "melious":
        try:
            answer = fetch("/v1/models?include_meta=true")
        except ValueError:
            answer = None  # (the plain listing then: the names at least)
    answer = answer if isinstance(answer, dict) and isinstance(answer.get("data"), list) else fetch("/v1/models")
    result = []
    for m in answer["data"]:
        if not isinstance(m, dict) or "id" not in m:
            continue
        found, chat = reader.listing_capabilities(m)
        price_in, price_out = reader.listing_prices(m, provider)
        entry = {"name": m["id"], "size": None, "loaded": None, "details": with_date("", m.get("created")),
                 "capabilities": list(dict.fromkeys(modality_capabilities(m.get("architecture")) + found)),
                 "context": reader.listing_context(m), "max_output": reader.listing_output(m),
                 "price_in": price_in, "price_out": price_out}
        if chat is False:
            entry["chat"] = False
        result.append(entry)
    return result


CAPABILITIES = ("text", "code", "vision", "image", "embedding", "reasoning", "tools")


def params_text(value):
    """A parameter count the server gives as a number (llama.cpp's n_params): "7.2B", "350M"; None otherwise."""
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        return None
    return f"{value / 1e9:.1f}B" if value >= 1e9 else f"{value / 1e6:.0f}M"


def modality_capabilities(architecture):
    """The capabilities an OpenAI-compatible listing's ARCHITECTURE (OpenRouter: input_modalities, output_modalities,
    modality "text+image->text") names: vision for an image input, image for an image output."""
    if not isinstance(architecture, dict):
        return []
    inputs = architecture.get("input_modalities") if isinstance(architecture.get("input_modalities"), list) else []
    outputs = architecture.get("output_modalities") if isinstance(architecture.get("output_modalities"), list) else []
    modality = architecture.get("modality") if isinstance(architecture.get("modality"), str) else ""
    given, _, made = modality.partition("->")
    found = []
    if "image" in inputs or "image" in given:
        found.append("vision")
    if "image" in outputs or "image" in made:
        found.append("image")
    if "text" in outputs or "text" in made:
        found.append("text")
    return found


def clean_models(models):
    """Server answers are untrusted: keep well-typed entries, make text terminal-safe."""
    result = []
    for model in models:
        name = model.get("name") if isinstance(model, dict) else None
        if not isinstance(name, str) or not MODEL_NAME.fullmatch(name):
            continue
        size, loaded, details = model.get("size"), model.get("loaded"), model.get("details")
        context = model.get("context")

        def word(key, limit=40):  # a short, terminal-safe text field the server may or may not give
            value = model.get(key)
            return printable(value)[:limit] if isinstance(value, str) and value.strip() else None
        entry = {"name": name,
                 "size": size if isinstance(size, int) and not isinstance(size, bool) and size >= 0 else None,
                 "loaded": loaded if isinstance(loaded, bool) else None,
                 "details": printable(details)[:80] if isinstance(details, str) else ""}
        # The columns a front end shows when the server gives them (LM Studio, Ollama): only when known.
        def tokens(key):  # a count of tokens a cloud provider reports (its answer's longest output)
            value = model.get(key)
            return value if isinstance(value, int) and not isinstance(value, bool) and 0 < value < 1 << 31 else None

        def price(key):  # USD per million tokens, as a cloud provider's listing says
            value = model.get(key)
            return round(float(value), 6) if isinstance(value, (int, float)) and not isinstance(value, bool) \
                and 0 <= value < 1e6 else None
        extra = {"type": word("type", 20), "arch": word("arch"), "parameters": word("parameters", 20),
                 "quantization": word("quantization", 20),
                 "context": context if isinstance(context, int) and not isinstance(context, bool)
                 and 0 < context < 1 << 31 else None,
                 "max_output": tokens("max_output"), "price_in": price("price_in"), "price_out": price("price_out"),
                 "chat": False if model.get("chat") is False else None}
        # What the server says the model can do (a list of CAPABILITIES' words), and Ollama's families (short words)
        capabilities = model.get("capabilities") if isinstance(model.get("capabilities"), list) else []
        extra["capabilities"] = [c for c in dict.fromkeys(capabilities) if c in CAPABILITIES] or None
        families = model.get("families") if isinstance(model.get("families"), list) else []
        extra["families"] = [printable(f)[:20] for f in families[:8] if isinstance(f, str) and f.strip()] or None
        result.append({**entry, **{key: value for key, value in extra.items() if value is not None}})
    return result


def discover(kind, fetch, provider=None):
    """Models of a server, checked (see clean_models); ValueError when the listing fails. PROVIDER: the cloud
    provider an openai-compatible server is (provider_of), whose listing carries more."""
    try:
        return clean_models(discover_raw(kind, fetch, provider))
    except (OSError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"unexpected answer from the {KINDS[kind]['label']}: {printable(exc)}") from None


# --- what a server has loaded and uses now (llm status, wizard models --status) -----------------------------------
#
# Only what each server's API reports, never a guess:
#   Ollama     /api/ps: the loaded models, the memory each takes ("size") and how much of it is in VRAM ("size_vram"),
#              their context ("context_length") and when they are unloaded ("expires_at"). No KV cache, no requests,
#              no totals of the host.
#   LM Studio  /api/v1/models (0.4 and later): the loaded instances with their context; /api/v0/models: loaded or
#              not. No memory use, no KV cache, no requests.
#   llama.cpp  /v1/models (its size; in router mode its status and the memory a loaded model allocated per device,
#              with the devices' total and free memory), /props (slots, context), /slots (which slots process a
#              request), /metrics with --metrics (requests processing and deferred). No KV cache use.
#   vLLM       /v1/models (it serves what it has loaded), /metrics: KV cache use (kv_cache_usage_perc; before V1
#              gpu_cache_usage_perc and cpu_cache_usage_perc), requests running and waiting. No memory, no sizes.
#   any other OpenAI-compatible server: /v1/models only - what is loaded and what it uses is not reported.

STATUS_TIMEOUT = 5  # seconds per request of a status read
STATUS_BUDGET = 12  # seconds after which a status read asks nothing more (what it has is shown)
USAGE_KEYS = ("vram_bytes", "ram_bytes", "vram_total_bytes", "vram_free_bytes", "kv_cache_percent",
              "cpu_kv_cache_percent", "requests_running", "requests_waiting", "slots_total")
# What a front end says "not reported" for, when the status lacks it.
REPORTABLE = ("loaded", "memory", "kv_cache", "requests", "totals")
METRIC = re.compile(r"([A-Za-z_:][A-Za-z0-9_:]*)(?:\{[^}\n]{0,2000}\})?[ \t]+([^ \t]+)")


def parse_metrics(text, names):
    """{name: [value, ...]} of the Prometheus text exposition TEXT, for NAMES only (one value per sample: labels set
    apart engines and models); finite numbers only."""
    found = {}
    for line in str(text or "").splitlines()[:50000]:
        if not line or line.startswith("#"):
            continue
        match = METRIC.match(line)
        if not match or match[1] not in names:
            continue
        try:
            value = float(match[2])
        except ValueError:
            continue
        if value == value and abs(value) != float("inf"):
            found.setdefault(match[1], []).append(value)
    return found


def count(value):
    """VALUE if it is a whole number of bytes (or of anything) a server may report, else None."""
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 1 << 62 else None


def metric_count(values):
    """The sum of a metric's samples VALUES as a count (count()), else None: the sum of finite samples can still be
    inf (two near 1e308: int() raised OverflowError), negative or beyond any count."""
    total = sum(values)  # (math.fsum raises at an overflow; sum gives inf)
    return count(int(total)) if math.isfinite(total) and total.is_integer() else None


class Remembered:
    """FETCH(PATH), each path asked once (the listing and the status read share the answers), and after DEADLINE
    (time.monotonic()) nothing more is asked: what the status has then is shown."""

    def __init__(self, fetch, deadline=None):
        self.fetch, self.deadline, self.kept = fetch, deadline, {}

    def __call__(self, path):
        if path not in self.kept:
            if self.deadline is not None and time.monotonic() > self.deadline:
                raise ValueError(f"{path}: not asked, the server took too long already")
            try:
                self.kept[path] = (True, self.fetch(path))
            except Exception as exc:  # noqa: BLE001 - kept and raised again for every asker
                self.kept[path] = (False, exc)
        ok, value = self.kept[path]
        if ok:
            return value
        raise value


def optional(fetch, path, default=None):
    """FETCH(PATH), or DEFAULT where the server does not answer it (an API it lacks, an option it was not started
    with)."""
    try:
        return fetch(path)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, UnicodeDecodeError):
        return default


def status_raw(kind, fetch, fetch_text, models):
    """{"loaded": [{name, size?, memory_bytes?, vram_bytes?, ram_bytes?, context?, expires_at?}] or None (not
    reported), "usage": {...}, "reported_by": [...]} of a server of KIND whose MODELS (clean_models) were just
    listed with FETCH; FETCH_TEXT(PATH) reads a text answer (/metrics). Untrusted: see clean_status."""
    sizes = {m["name"]: m["size"] for m in models}
    usage, by = {}, []
    loaded = None
    if kind == "ollama":
        running = optional(fetch, "/api/ps")
        if isinstance(running, dict) and isinstance(running.get("models"), list):
            loaded, by = [], ["Ollama /api/ps"]
            for m in running["models"]:
                if not isinstance(m, dict):
                    continue
                memory, vram = count(m.get("size")), count(m.get("size_vram"))
                loaded.append({"name": m.get("name"), "size": sizes.get(m.get("name")), "memory_bytes": memory,
                               "vram_bytes": vram, "ram_bytes": memory - vram if memory is not None and
                               vram is not None and memory >= vram else None,
                               "context": m.get("context_length"), "expires_at": m.get("expires_at")})
            for key in ("vram_bytes", "ram_bytes"):
                values = [entry[key] for entry in loaded if entry[key] is not None]
                if values or not loaded:
                    usage[key] = sum(values)
    elif kind == "lmstudio":
        native = lmstudio_native(fetch)
        if native:
            loaded, by = [], ["LM Studio /api/v1/models"]
            for key, m in native.items():
                for instance in m.get("loaded_instances") or []:
                    if isinstance(instance, dict):
                        config = instance.get("config") if isinstance(instance.get("config"), dict) else {}
                        loaded.append({"name": instance.get("id") or key, "size": count(m.get("size_bytes")),
                                       "context": config.get("context_length"),
                                       # an idle TTL: loaded JIT, which Auto-Evict may unload for another model
                                       "jit": instance_ttl(instance) is not None})
        elif any(m["loaded"] is not None for m in models):
            loaded, by = [{"name": m["name"], "size": m["size"], "context": None} for m in models if m["loaded"]], \
                ["LM Studio /api/v0/models"]
    elif kind == "llamacpp":
        listing = optional(fetch, "/v1/models", {})
        raw = {m.get("id"): m for m in (listing.get("data") if isinstance(listing, dict) else None) or []
               if isinstance(m, dict)}
        loaded, by = [], ["llama.cpp /v1/models"]
        devices = {}
        for m in models:
            if m["loaded"] is not True:
                continue
            entry = {"name": m["name"], "size": m["size"], "context": None}
            memory = raw.get(m["name"], {}).get("memory")
            effective = memory.get("effective") if isinstance(memory, dict) else None
            if isinstance(effective, dict) and isinstance(effective.get("devices"), list):
                # Router mode: what the instance allocated, per device (GPU) and on the host (RAM).
                vram = ram = 0
                for device in effective["devices"]:
                    if not isinstance(device, dict):
                        continue
                    used = sum(count(device.get(k)) or 0 for k in ("model", "context", "compute"))
                    if device.get("kind") == "host":
                        ram += used
                    else:
                        vram += used
                        if isinstance(device.get("name"), str) and count(device.get("total")) is not None:
                            devices[device["name"]] = (count(device["total"]), count(device.get("free")))
                entry.update(vram_bytes=vram, ram_bytes=ram, memory_bytes=vram + ram)
                if isinstance(effective.get("n_ctx"), int):
                    entry["context"] = effective["n_ctx"]
            loaded.append(entry)
        if any("vram_bytes" in entry for entry in loaded):
            usage["vram_bytes"] = sum(entry.get("vram_bytes") or 0 for entry in loaded)
            usage["ram_bytes"] = sum(entry.get("ram_bytes") or 0 for entry in loaded)
        if devices:
            usage["vram_total_bytes"] = sum(total for total, _ in devices.values())
            if all(free is not None for _, free in devices.values()):
                usage["vram_free_bytes"] = sum(free for _, free in devices.values())
        props = optional(fetch, "/props")
        if isinstance(props, dict):
            by.append("llama.cpp /props")
            if count(props.get("total_slots")):
                usage["slots_total"] = props["total_slots"]
            settings = props.get("default_generation_settings")
            n_ctx = settings.get("n_ctx") if isinstance(settings, dict) else None
            if len(loaded) == 1 and loaded[0]["context"] is None and isinstance(n_ctx, int):
                loaded[0]["context"] = n_ctx
        slots = optional(fetch, "/slots")
        if isinstance(slots, list) and slots:
            by.append("llama.cpp /slots")
            usage["slots_total"] = len(slots)
            usage["requests_running"] = sum(1 for s in slots if isinstance(s, dict) and s.get("is_processing") is True)
        metrics = parse_metrics(optional(fetch_text, "/metrics", ""),
                                {"llamacpp:requests_processing", "llamacpp:requests_deferred"})
        if metrics:
            by.append("llama.cpp /metrics")
            for name, key in (("llamacpp:requests_processing", "requests_running"),
                              ("llamacpp:requests_deferred", "requests_waiting")):
                if name in metrics and metric_count(metrics[name]) is not None:
                    usage[key] = metric_count(metrics[name])
    elif kind == "vllm":
        listing = optional(fetch, "/v1/models", {})
        raw = {m.get("id"): m for m in (listing.get("data") if isinstance(listing, dict) else None) or []
               if isinstance(m, dict)}
        loaded, by = [{"name": m["name"], "size": None, "context": raw.get(m["name"], {}).get("max_model_len")}
                      for m in models], ["vLLM /v1/models"]
        metrics = parse_metrics(optional(fetch_text, "/metrics", ""), {
            "vllm:num_requests_running", "vllm:num_requests_waiting", "vllm:kv_cache_usage_perc",
            "vllm:gpu_cache_usage_perc", "vllm:cpu_cache_usage_perc"})
        if metrics:
            by.append("vLLM /metrics")
            for name, key in (("vllm:num_requests_running", "requests_running"),
                              ("vllm:num_requests_waiting", "requests_waiting")):
                if name in metrics and metric_count(metrics[name]) is not None:
                    usage[key] = metric_count(metrics[name])
            # A fraction (1 is 100 %); with several engines the fullest one.
            cache = metrics.get("vllm:kv_cache_usage_perc") or metrics.get("vllm:gpu_cache_usage_perc")
            if cache:
                usage["kv_cache_percent"] = round(100 * max(cache), 1)
            if metrics.get("vllm:cpu_cache_usage_perc"):
                usage["cpu_kv_cache_percent"] = round(100 * max(metrics["vllm:cpu_cache_usage_perc"]), 1)
    return {"loaded": loaded, "usage": usage, "reported_by": by if loaded is not None or usage else []}


def clean_status(status):
    """A status_raw answer checked (a server's answer is untrusted): names as models are named, numbers only where
    numbers belong, texts terminal-safe; "not_reported" names what the server's API does not tell (REPORTABLE)."""
    loaded = None
    if isinstance(status.get("loaded"), list):
        loaded = []
        for entry in status["loaded"][:200]:
            name = entry.get("name") if isinstance(entry, dict) else None
            if not isinstance(name, str) or not MODEL_NAME.fullmatch(name):
                continue
            item = {"name": name}
            for key in ("size", "memory_bytes", "vram_bytes", "ram_bytes"):
                if count(entry.get(key)) is not None:
                    item[key] = entry[key]
            context = entry.get("context")
            if isinstance(context, int) and not isinstance(context, bool) and 0 < context < 1 << 31:
                item["context"] = context
            if isinstance(entry.get("expires_at"), str) and entry["expires_at"].strip():
                item["expires_at"] = printable(entry["expires_at"].strip())[:40]
            if entry.get("jit") is True:
                item["jit"] = True
            loaded.append(item)
    usage = {}
    raw = status.get("usage") if isinstance(status.get("usage"), dict) else {}
    for key in USAGE_KEYS:
        value = raw.get(key)
        if key.endswith("_percent"):
            if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 100:
                usage[key] = round(float(value), 1)
        elif count(value) is not None:
            usage[key] = value
    missing = []
    if loaded is None:
        missing.append("loaded")
    if "vram_bytes" not in usage and "ram_bytes" not in usage:
        missing.append("memory")
    if "kv_cache_percent" not in usage:
        missing.append("kv_cache")
    if "requests_running" not in usage and "requests_waiting" not in usage:
        missing.append("requests")
    if "vram_total_bytes" not in usage:
        missing.append("totals")
    return {"loaded": loaded, "usage": usage,
            "reported_by": [printable(v)[:60] for v in status.get("reported_by") or [] if isinstance(v, str)][:8],
            "not_reported": missing}


def now_text():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def discover_status(kind, fetch, fetch_text, budget=STATUS_BUDGET):
    """(models, status) of a server of KIND: its models (as discover lists them; ValueError when it does not answer)
    and what it has loaded and uses now (clean_status, with "read_at"). Each path is asked once; after BUDGET
    seconds nothing more is asked."""
    deadline = time.monotonic() + budget
    fetch, fetch_text = Remembered(fetch, deadline), Remembered(fetch_text, deadline)
    models = discover(kind, fetch)
    try:
        status = clean_status(status_raw(kind, fetch, fetch_text, models))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        raise ValueError(f"unexpected answer from the {KINDS[kind]['label']}: {printable(exc)}") from None
    return models, dict(status, read_at=now_text())


def endpoint_status(endpoint, get=None, client=None):
    """What the registered ENDPOINT has loaded and uses now, as `llm status --json` gives it per server: {name, kind,
    url, reachable, error, read_at, models (how many it lists), loaded, usage, reported_by, not_reported}. Never
    raises for the server: what went wrong is its "error". The models are not remembered (a watch reads often)."""
    base = {"name": endpoint["name"], "kind": endpoint["kind"], "url": endpoint["url"]}
    try:
        client = client or Client(endpoint, get, timeout=STATUS_TIMEOUT)
        models, status = discover_status(endpoint["kind"], client.json, client.text)
    except (OSError, ValueError) as exc:
        return {**base, "reachable": False, "error": printable(exc)[:600], "read_at": now_text(), "models": None,
                "loaded": None, "usage": {}, "reported_by": [], "not_reported": list(REPORTABLE)}
    return {**base, "reachable": True, "error": None, "models": len(models), **status}


def vpn_status(endpoint, get=None):
    """endpoint_status, through the endpoint's VPN when it was added with --vpn (a tunnel brought up for the
    reading: some seconds); a VPN that does not come up is the reading's error."""
    if not endpoint.get("vpn"):
        return endpoint_status(endpoint, get)
    try:
        with through_vpn(endpoint) as tunnel:
            return endpoint_status(endpoint, get, client=VPNClient(endpoint, tunnel, get, timeout=STATUS_TIMEOUT))
    except (OSError, ValueError) as exc:
        return {"name": endpoint["name"], "kind": endpoint["kind"], "url": endpoint["url"], "reachable": False,
                "error": printable(f"VPN {endpoint['vpn']}: {exc}")[:600], "read_at": now_text(), "models": None,
                "loaded": None, "usage": {}, "reported_by": [], "not_reported": list(REPORTABLE)}


def status_lines(entry):
    """`llm status` as text for one server (ENTRY: endpoint_status, or a status of wizard models --status)."""
    head = f"{entry['name']}: {KINDS[entry['kind']]['label']} at {entry['url']}" if entry.get("name") else None
    lines = [head] if head else []
    shown_time = textout().zoned_local_time  # (times to the minute, here: not ISO with its fractions and zone)
    when = f" (read {shown_time(entry['read_at'])})" if entry.get("read_at") else ""
    if entry.get("reachable") is False:
        return [printable(line) for line in lines + [f"  not reachable{when}: {entry.get('error') or '?'}"]]
    loaded, usage = entry.get("loaded"), entry.get("usage") or {}
    if entry.get("models") is not None:
        shown = f"{len(loaded)} loaded" if loaded is not None else "what is loaded is not reported"
        lines.append(f"  reachable{when}: {entry['models']} model(s), {shown}")
    elif entry.get("read_at"):
        lines.append(f"  read {shown_time(entry['read_at'])}")
    for model in loaded or []:
        parts = []
        if model.get("memory_bytes") is not None:
            split = [f"{format_size(model[k])} {label}" for k, label in (("vram_bytes", "VRAM"), ("ram_bytes", "RAM"))
                     if model.get(k) is not None]
            parts.append(f"{format_size(model['memory_bytes'])} in memory" + (f" ({', '.join(split)})" if split else ""))
        elif model.get("size") is not None:
            parts.append(f"size {format_size(model['size'])}")
        if model.get("context"):
            parts.append(f"context {model['context']}")
        if model.get("expires_at"):
            parts.append(f"unloaded at {shown_time(model['expires_at'])}")
        if model.get("jit"):
            parts.append(f"JIT: {JIT_WARNING}")
        lines.append(f"  loaded: {model['name']}" + (f"  {', '.join(parts)}" if parts else ""))
    numbers = []
    if "vram_bytes" in usage:
        total = f" of {format_size(usage['vram_total_bytes'])}" if "vram_total_bytes" in usage else ""
        numbers.append(f"VRAM {format_size(usage['vram_bytes'])}{total}")
    if "ram_bytes" in usage:
        numbers.append(f"RAM {format_size(usage['ram_bytes'])}")
    if "vram_free_bytes" in usage:
        numbers.append(f"{format_size(usage['vram_free_bytes'])} VRAM free")
    if "kv_cache_percent" in usage:
        numbers.append(f"KV cache {usage['kv_cache_percent']}%")
    if "cpu_kv_cache_percent" in usage:
        numbers.append(f"CPU KV cache {usage['cpu_kv_cache_percent']}%")
    if "requests_running" in usage or "requests_waiting" in usage:
        numbers.append("requests " + ", ".join(f"{usage[k]} {word}" for k, word in (
            ("requests_running", "running"), ("requests_waiting", "waiting")) if k in usage))
    if "slots_total" in usage:
        numbers.append(f"{usage['slots_total']} slot(s)")
    if numbers:
        lines.append(f"  usage: {', '.join(numbers)}")
    for account in entry.get("limits") or []:  # (the limits the proxy read out of its answers: llm limits)
        lines.append(f"  limits: {account.get('line') or 'none seen'}" + (f" (seen {account['age']})" if account.get("age") else ""))
    words = {"loaded": "loaded models", "memory": "VRAM/RAM use", "kv_cache": "KV cache", "requests": "requests",
             "totals": "the host's total RAM/VRAM"}
    missing = [words[k] for k in entry.get("not_reported") or [] if k in words]
    if missing:
        lines.append(f"  not reported by its API: {', '.join(missing)}")
    if entry.get("kind") == "llamacpp" and "requests_waiting" not in usage:
        lines.append("  (llama-server --metrics also reports the requests waiting)")
    return [printable(line) for line in lines]


def sort_models(models, key):
    if key == "name":
        return sorted(models, key=lambda m: m["name"])
    if key == "size":
        return sorted(models, key=lambda m: (m["size"] is None, -(m["size"] or 0), m["name"]))
    if key == "loaded":
        return sorted(models, key=lambda m: ({True: 0, False: 1, None: 2}[m["loaded"]], m["name"]))
    raise ValueError("Sort by name, size or loaded")


def format_size(value):
    if value is None:
        return "-"
    for unit, factor in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if value >= factor:
            return f"{value / factor:.1f} {unit}"
    return f"{value} B"


def price_text(value):
    """A price (USD per million tokens) as the table shows it: "-" when the listing gives none, 0 as "free"."""
    if value is None:
        return "-"
    return "free" if value == 0 else f"{value:.2f}" if value >= 0.01 else f"{value:.4f}"


NAME_WIDTH = 48  # a longer model name is cut in the table (with "…"); --json and NAME:MODEL keep it whole


def model_table(models):
    """Aligned lines: a column only when some model has a value for it (LM Studio has no sizes, vLLM no
    quantization ...), the name column no wider than NAME_WIDTH."""
    # (a listing that says "tools" for any model is a cloud provider's: only then are capabilities a column)
    cloud = any("tools" in (m.get("capabilities") or []) for m in models)
    columns = [("NAME", lambda m: m["name"] if len(m["name"]) <= NAME_WIDTH else m["name"][:NAME_WIDTH - 1] + "…"),
               ("LOADED", lambda m: {True: "yes", False: "no", None: ""}[m["loaded"]]),
               ("TYPE", lambda m: m.get("type") or ""),
               ("PARAMS", lambda m: m.get("parameters") or ""),
               ("QUANT", lambda m: m.get("quantization") or ""),
               ("CONTEXT", lambda m: f"{m['context'] // 1024}k" if m.get("context") else
                f"{m['served_context'] // 1024}k" if m.get("served_context") else
                "default" if m.get("served_how") == "default" else ""),
               ("SIZE", lambda m: format_size(m["size"]) if m["size"] is not None else ""),
               # a cloud provider's listing (OpenRouter, Mistral, Melious): what it says of tools, vision, prices
               ("CAPS", lambda m: ",".join(c for c in ("tools", "vision", "reasoning") if c in (m.get("capabilities")
                                                                                              or []))
                if cloud else ""),
               ("PRICE $/M in/out", lambda m: f"{price_text(m.get('price_in'))}/{price_text(m.get('price_out'))}"
                if m.get("price_in") is not None or m.get("price_out") is not None else ""),
               ("DETAILS", lambda m: m["details"] if m["details"] != (m.get("quantization") or "") else ""),
               # the traffic light of the local-model research (model_support): only with a usable table
               ("SUPPORT", lambda m: profiles_module().support_cell(m["support"]) if m.get("support") else "")]
    shown = [(title, cell) for index, (title, cell) in enumerate(columns)
             if index == 0 or any(cell(m) for m in models)]
    rows = [["#", *[title for title, _ in shown]]]
    rows += [[str(i), *[cell(m) for _, cell in shown]] for i, m in enumerate(models, 1)]
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    lines = ["  ".join(v.ljust(width) for v, width in zip(row, widths)).rstrip() for row in rows]
    return lines if models else [lines[0], "(no models found)"]


def model_support(models):
    """MODELS (llm models' entries) each with its "support": how far the local-model research supports it, per
    harness (model_profiles.support: the colour, the harnesses of each, what worked and failed); none when the
    profiles cannot be read."""
    table = profile_table()
    if table is None:
        return models
    module = profiles_module()
    for model in models:
        model["support"] = module.support(model["name"], table)
    return models


def name_refusal(name):
    """Why NAME is no name for an LLM endpoint, in words that name the offending character (front ends show this)."""
    if not isinstance(name, str) or not name:
        return "an LLM endpoint's name is 1-32 letters, digits, _ or -"
    if len(name) > 32:
        return f"an LLM endpoint's name is at most 32 characters; {printable(name)!r} has {len(name)}"
    if not re.fullmatch(r"[A-Za-z0-9]", name[0]):
        return (f"an LLM endpoint's name starts with a letter or a digit, not {printable(name[0])!r} "
                f"({printable(name)!r})")
    bad = sorted({c for c in name[1:] if not re.fullmatch(r"[A-Za-z0-9_-]", c)})
    if bad:
        shown = ", ".join(repr(printable(c)) for c in bad[:4])
        return (f"an LLM endpoint's name takes letters, digits, _ and -; {printable(name)!r} has {shown} "
                f"(try {printable(re.sub(r'[^A-Za-z0-9_-]', '-', name)[:32])!r})")
    return f"an LLM endpoint's name is 1-32 letters, digits, _ or -: {printable(name)!r}"


def discover_url(kind, url, get=None, client=None, ca=None, api_key_secret=None, insecure_http=False, resolver=None,
                 ca_text=None, with_status=False):
    """The models a server of KIND at URL lists, before it is registered anywhere (the "test connection" of the app
    and the web): the URL is checked as `llm add` checks it, nothing is stored. The key of API_KEY_SECRET is sent
    only where `llm add` would accept the URL: plain http to a public address (or a name that resolves to one)
    needs INSECURE_HTTP, as `llm add --insecure-http`. CA_TEXT: a CA's PEM text already checked (a registered
    server's own, ca_text), in place of the file CA. WITH_STATUS: (models, what it has loaded and uses now:
    discover_status), each request with STATUS_TIMEOUT."""
    if kind not in KINDS:
        raise ValueError(f"Unknown server type: {printable(kind)}")
    parsed = parse_url(url)
    if api_key_secret is not None and not SECRET.fullmatch(str(api_key_secret)):
        raise ValueError("the API key's secret is named with letters, digits and _")
    if insecure_http and parsed["scheme"] != "http":
        raise ValueError("--insecure-http is for plain http URLs")
    if api_key_secret is not None and not insecure_http:
        problem, _ = plain_http_resolved(parsed, resolver)  # a name that does not resolve is not reached either
        if problem:
            raise ValueError(f"{problem} (the API key would go with it)")
    text = ca_text
    if ca is not None:
        text = read_private(Path(ca).expanduser(), CA_LIMIT, f"--ca {ca}").decode("ascii", "strict")
        check_ca(text, ca)
    endpoint = {"name": "test", "kind": kind, "url": parsed["url"], "parsed": parsed,
                "api_key_secret": api_key_secret, "headers": {}, "ca": None, "ca_text": text, "vpn": None,
                "model": None, "anthropic": False, "insecure_http": bool(insecure_http)}
    if with_status:
        client = client or Client(endpoint, get, timeout=STATUS_TIMEOUT)
        return discover_status(kind, client.json, client.text)
    return discover(kind, (client or Client(endpoint, get)).json, provider_of(endpoint))


def endpoint_models(endpoint, get=None, client=None):
    """The models the endpoint lists now, checked; remembered in the store for later starts, with the context window
    of those whose listing gives one (vLLM, LM Studio)."""
    client = client or Client(endpoint, get)
    models = discover(endpoint["kind"], client.json, provider_of(endpoint))
    remember_models(endpoint["name"], [m["name"] for m in models],
                    {m["name"]: m["context"] for m in models if m.get("context")}, reads_images(models))
    return models


def reads_images(models):
    """The names of the listed MODELS that read images (their capabilities name vision), in their order."""
    return [m["name"] for m in models if "vision" in (m.get("capabilities") or [])]


MODELS_KEPT = 2000  # models of one server kept (OpenRouter lists more than 500; 500 cut its later ones off)


def remember_models(name, names, contexts=None, vision=None):
    """The models NAME lists now, in its record (with CONTEXTS, {model: tokens}, the context windows known, and VISION,
    the models that read images): read and written back under the store's lock, and only while NAME is still there
    (an `llm remove` meanwhile is never undone)."""
    with settings_lock(store_path()):
        store = load_store()
        record = store["endpoints"].get(name)
        if isinstance(record, dict):
            record["models"] = names[:MODELS_KEPT]
            record["checked"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            known = {model: value for model, value in (contexts or {}).items()
                     if model in record["models"] and context_value(value)}
            if known:
                record["contexts"] = known
            else:
                record.pop("contexts", None)
            if vision is not None:
                seeing = [model for model in vision if model in record["models"]]
                if seeing:
                    record["vision"] = seeing
                else:
                    record.pop("vision", None)
            save_store(store)


# --- the context window --------------------------------------------------------------------------------------------
#
# Local models are in neither Codex's nor OpenCode's catalog: without a context window the agents guess (and compact
# too late, or cut what the server would have taken). What each server reports for a model, the window it serves:
#   vLLM       /v1/models: max_model_len
#   llama.cpp  /props: default_generation_settings.n_ctx (a slot's context); in router mode /v1/models' n_ctx first
#   LM Studio  /api/v1/models: a loaded instance's context_length, else max_context_length (also /api/v0/models)
#   Ollama     /api/ps: a loaded model's context_length, else /api/show: num_ctx of its parameters, else the
#              model's own <arch>.context_length
CONTEXT_TIMEOUT = 3          # seconds per request at a start (never fatal: the agent's own guess then)
CONTEXT_RANGE = (512, 1 << 24)
OUTPUT_LIMIT = 32768         # tokens OpenCode may ask for in one answer, at most a quarter of the window


def context_value(value):
    """VALUE when it is a plausible context window (tokens), else None (the answers are untrusted)."""
    if isinstance(value, int) and not isinstance(value, bool) and CONTEXT_RANGE[0] <= value <= CONTEXT_RANGE[1]:
        return value
    return None


def output_limit(context):
    """OpenCode's limit.output for a window of CONTEXT tokens: a quarter of it, at most OUTPUT_LIMIT."""
    return max(256, min(OUTPUT_LIMIT, context // 4))


def model_context(kind, fetch, model, post=None):
    """The context window (tokens) a server of KIND reports for MODEL, or None. FETCH(PATH) is the JSON of GET PATH,
    POST(PATH, BODY) of a POST (Ollama's /api/show)."""
    def listed(answer, key, id_key="id"):
        entries = answer.get(key) if isinstance(answer, dict) else None
        return [m for m in entries if isinstance(m, dict) and m.get(id_key) == model] \
            if isinstance(entries, list) else []
    if kind == "vllm":
        for m in listed(optional(fetch, "/v1/models", {}), "data"):
            return context_value(m.get("max_model_len"))
    elif kind == "llamacpp":
        for m in listed(optional(fetch, "/v1/models", {}), "data"):
            memory = m.get("memory") if isinstance(m.get("memory"), dict) else {}
            effective = memory.get("effective") if isinstance(memory.get("effective"), dict) else {}
            if context_value(effective.get("n_ctx")):
                return effective["n_ctx"]
        props = optional(fetch, "/props", {})
        settings = props.get("default_generation_settings") if isinstance(props, dict) else None
        if isinstance(settings, dict) and context_value(settings.get("n_ctx")):
            return settings["n_ctx"]
        return context_value(props.get("n_ctx")) if isinstance(props, dict) else None
    elif kind == "lmstudio":
        native = lmstudio_native(fetch).get(model) or {}
        for instance in native.get("loaded_instances") or []:
            config = instance.get("config") if isinstance(instance, dict) else None
            if isinstance(config, dict) and context_value(config.get("context_length")):
                return config["context_length"]
        if context_value(native.get("max_context_length")):
            return native["max_context_length"]
        for m in listed(optional(fetch, "/api/v0/models", {}), "data"):
            return context_value(m.get("loaded_context_length")) or context_value(m.get("max_context_length"))
    elif kind == "ollama":
        for m in listed(optional(fetch, "/api/ps", {}), "models", "name"):
            if context_value(m.get("context_length")):
                return m["context_length"]
        if post is None:
            return None
        try:
            shown = post("/api/show", {"model": model})
        except (OSError, ValueError):
            return None
        if not isinstance(shown, dict):
            return None
        parameters = shown.get("parameters")
        found = re.search(r"^num_ctx\s+(\d{1,9})\s*$", parameters, re.MULTILINE) if isinstance(parameters, str) \
            else None
        if found and context_value(int(found.group(1))):
            return int(found.group(1))
        info = shown.get("model_info") if isinstance(shown.get("model_info"), dict) else {}
        values = [context_value(v) for k, v in info.items() if isinstance(k, str) and k.endswith(".context_length")]
        return next((v for v in values if v), None)
    return None


def context_window(endpoint, model, get=None, client=None, behind_vpn=False):
    """The context window of MODEL at ENDPOINT for a start: the one remembered (llm models), else what the server
    reports now (CONTEXT_TIMEOUT per request); None when neither says (or the server sits behind its VPN, which
    the host does not reach). BEHIND_VPN (a start with --vpn): never asked from this host, whose own address the
    server would see beside the sandbox's VPN (Tor) exit. Never raises: the agent's own guess stays then."""
    known = context_value((endpoint.get("contexts") or {}).get(model))
    if known or endpoint.get("vpn") or behind_vpn or os.environ.get("SANDBOX_AI_LLM_NO_CONTEXT_FETCH") == "1":
        return known
    try:
        client = client or Client(endpoint, get, timeout=CONTEXT_TIMEOUT)
        return model_context(endpoint["kind"], client.json, model,
                             lambda path, body: client.json(path, body=body))
    except Exception as exc:  # noqa: BLE001 - a server that cannot say leaves the agents' defaults
        LOG.info("llm", f"the context window of {model} at {endpoint.get('name')} is not known: the agent's own "
                        "default stays", exc)
        return None


# --- sampling parameters and the loop guard ------------------------------------------------------------------------
#
# What a model is run with (temperature, top_k, repeat_penalty, ...) is kept per endpoint and model ("params": {"*" or
# MODEL: {KEY: VALUE}}; "forced": {"*" or MODEL: [KEY]}) and applied by the connection proxy (runtime.llm_request) to
# the request bodies that go to that endpoint, whatever agent sends them - never to any other server. A value is set
# where the request has none; a forced one replaces the agent's own; max_tokens is a ceiling (lowered to it, never
# raised). num_ctx is the model's context window: never sent (no API of these servers takes it per request), written
# into the agents' configurations instead (OpenCode limit.context, Codex model_context_window).
#
# Which field reaches which server and API (the servers' documentation: Ollama docs/api/openai-compatibility and
# anthropic-compatibility, LM Studio's OpenAI-compatible chat completions, llama.cpp tools/server, vLLM's extra
# sampling parameters); a kind accepts a few the proxy cannot send (Ollama's Modelfile ones), shown with the hint.
STANDARD_FIELDS = ("temperature", "top_p", "presence_penalty", "frequency_penalty", "max_tokens", "seed")
KEEP_ALIVE_MAX = 365 * 86400  # seconds (a year: -1 keeps a model for good)
# (type, minimum, maximum, help)
PARAMS = {
    "temperature": (float, 0.0, 2.0, "randomness; 0 is greedy (prone to loops in long answers)"),
    "top_p": (float, 0.0, 1.0, "nucleus sampling: the smallest set of tokens with this probability mass"),
    "top_k": (int, 0, 1000, "sample from the K most likely tokens (0: all)"),
    "min_p": (float, 0.0, 1.0, "drop tokens below this share of the most likely one's probability"),
    "repeat_penalty": (float, 0.5, 2.0, "penalty for tokens of the last repeat_last_n (1.0: none; 1.05-1.15 "
                                        "against loops)"),
    "repeat_last_n": (int, -1, 131072, "how many recent tokens repeat_penalty looks at (-1: the context, 0: off)"),
    "repetition_penalty": (float, 0.5, 2.0, "vLLM's repetition penalty (1.0: none)"),
    "presence_penalty": (float, -2.0, 2.0, "penalty for tokens that occurred at all (OpenAI's)"),
    "frequency_penalty": (float, -2.0, 2.0, "penalty growing with how often a token occurred (OpenAI's)"),
    "dry_multiplier": (float, 0.0, 5.0, "llama.cpp's DRY sampler against repeated sequences (0: off; 0.8 typical)"),
    "max_tokens": (int, 16, 1 << 20, "the most tokens of one answer: a ceiling, the agent's own lower value stays "
                                      "(0: no ceiling - the agent's own value, over a model profile's)"),
    "seed": (int, 0, (1 << 31) - 1, "a fixed seed (reproducible answers)"),
    "num_ctx": (int, CONTEXT_RANGE[0], CONTEXT_RANGE[1], "the context window (tokens) the agents are told; the "
                                                         "server must load the model with at least this much "
                                                         "(Ollama: at most the window it serves is told)"),
    "cache_prompt": (bool, None, None, "llama.cpp: reuse the KV cache of the previous request (default on)"),
    # Keeping the model loaded, per request: Ollama's keep_alive (its OpenAI-compatible chat API takes it since
    # Ollama 0.35.0, openai/openai.go ChatCompletionRequest.KeepAlive; older ones ignore it), LM Studio's ttl (its
    # docs, "Idle TTL and Auto-Evict": the request's ttl sets the idle TTL of a model JIT-loaded by it).
    "keep_alive": (int, -1, KEEP_ALIVE_MAX, "Ollama: seconds the model stays loaded after each request (-1: until "
                                            "it is unloaded, 0: unloaded at once; the server's OLLAMA_KEEP_ALIVE, 5 "
                                            "minutes, else)"),
    "ttl": (int, 1, KEEP_ALIVE_MAX, "LM Studio: seconds a JIT-loaded model stays loaded while idle (its idle TTL; "
                                    "default 60 minutes). A model a start loads explicitly stays until unloaded"),
    # At the model's load (LM Studio's POST /api/v1/models/load: context_length - num_ctx -, flash_attention,
    # offload_kv_cache_to_gpu; its REST API has no KV cache quantization): when a start or `llm load` loads it.
    "flash_attention": (bool, None, None, "LM Studio, at the model's load: Flash Attention (less memory, faster)"),
    "offload_kv_cache_to_gpu": (bool, None, None, "LM Studio, at the model's load: the KV cache in GPU memory (false: "
                                                  "in RAM, slower, more room for the model)"),
    # The agents' wait for a slow server (a large local model may be silent for minutes before its first token):
    # Claude Code CLAUDE_STREAM_IDLE_TIMEOUT_MS and CLAUDE_STREAM_FIRST_BYTE_TIMEOUT_MS (2.1.322), Codex
    # stream_idle_timeout_ms of its provider (0.169.0), OpenCode chunkTimeout and headerTimeout of its provider
    # (1.19.5), Qwen Code its provider entry's timeout and streamIdleTimeoutMs (0.26.4), Goose OPENAI_TIMEOUT and
    # GOOSE_STREAM_TIMEOUT (1.57.0), Pi httpIdleTimeoutMs and retry.provider.timeoutMs of its settings (1.4.0).
    # Unset: LOCAL_WAIT for a model server of your own (agent_wait).
    "stream_idle_timeout": (int, 10, 86400, "seconds an agent waits for the first and the next part of a streamed "
                                            "answer before it gives up (default: an hour for a server of your own; "
                                            "never sent to the server)"),
}
# A ceiling that 0 lifts: max_tokens=0 (your value, the start's or the endpoint's) leaves the agent's own value, over
# the model profile's ceiling (every family has one: an answer a local model cannot end blocks the server).
NO_CEILING = ("max_tokens",)
# Never sent with a request: at the model's load (LOAD_ONLY, by the start or `llm load`), or into the agents'
# configurations (AGENT_ONLY).
LOAD_ONLY = {"lmstudio": ("num_ctx", "flash_attention", "offload_kv_cache_to_gpu"), "ollama": ("num_ctx",)}
AGENT_ONLY = ("num_ctx", "stream_idle_timeout")
# What only the server's own start or settings decide (shown as information, never set by sandbox-ai): (setting,
# where it is set). The servers' documentation: Ollama's FAQ (OLLAMA_CONTEXT_LENGTH, OLLAMA_KV_CACHE_TYPE with
# OLLAMA_FLASH_ATTENTION, OLLAMA_KEEP_ALIVE), LM Studio's REST load (no KV cache quantization there), llama.cpp's
# tools/server README (--ctx-size, --cache-type-k/-v, --flash-attn), vLLM's engine arguments (--max-model-len,
# --kv-cache-dtype).
SERVER_ONLY = {
    "ollama": (("context window of every model", "OLLAMA_CONTEXT_LENGTH on the server (or a Modelfile's PARAMETER "
                                                 "num_ctx; `sandbox-ai llm load` loads with num_ctx)"),
               ("KV cache type", "OLLAMA_KV_CACHE_TYPE=f16|q8_0|q4_0 with OLLAMA_FLASH_ATTENTION=1 on the server"),
               ("kept loaded by default", "OLLAMA_KEEP_ALIVE and OLLAMA_MAX_LOADED_MODELS on the server")),
    "lmstudio": (("KV cache quantization", "the model's load settings in LM Studio (K and V cache quantization): "
                                           "its REST API has no field for it"),),
    "llamacpp": (("context window", "llama-server --ctx-size N"),
                 ("KV cache type", "llama-server --cache-type-k and --cache-type-v (f16, q8_0, q4_0 ...)"),
                 ("Flash Attention", "llama-server --flash-attn")),
    "vllm": (("context window", "vllm serve --max-model-len N"),
             ("KV cache type", "vllm serve --kv-cache-dtype (auto, fp8 ...)")),
    "openai-compatible": (("context window, KV cache", "the server's own settings"),),
}
