# Part 9 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
# ---- The URL guard: proxy requests, URLs inside a request, relay services, exfiltration and tunnel services ----
# What a request can carry besides the host it goes to: a request that asks the server it reaches to forward it to
# another one (a proxy request: absolute-form target, CONNECT), a URL in its path, query, body or headers (what an SSRF
# makes a server fetch), a service that fetches any URL for its caller (a relay), a service that takes what the agent
# sends and hands it to someone else (a paste site, a request catcher, a tunnel, a mining pool). Each is a decision
# (--decide KIND[@HOST]=VALUE; GUARD_VALUES) - never a dead end: the human can allow it for a host, for the run, by an
# answer, or in the project; only an administrator's policy (forbid_decide) can forbid loosening one. The proxy sees
# only what the AGENT sends: what a target does after it got a URL leaves the target, not the sandbox.
URL_GUARD_RULESET = "url-guard"  # the "ruleset" of its questions and records; its "rule" is one of URL_GUARD_RULES
URL_GUARD_RULES = ("proxy-request", "embedded-url", "relay", "exfil")
ABSOLUTE_TARGET = LazyRegex(r"[A-Za-z][A-Za-z0-9+.-]*://")  # a request target that names a server: a proxy request
EMBED_URL = LazyRegex(r"(?i)(?<![a-z0-9+.-])((?:https?|ftps?|wss?|gopher|dict|ldaps?|sftp|tftp|redis|rediss|memcached|mysql|"
                      r"postgres(?:ql)?|mongodb|amqps?|smb|ssh|tcp|udp|telnet|imaps?|pop3s?|smtps?|nfs|rtsp)):[/\\]{1,4}"
                      r"([^\s\"'<>\\^`{|}]{1,2000})")  # (http:/host and http:\\host too: what a client takes for http://host)
# //host/path, a URL without its scheme (what a fetcher or a browser completes): after a quote, a space, "=" or "(", with a
# name that has a dot (a dotted address or a name) - "a//b" and a comment "//todo" are none
EMBED_RELATIVE = LazyRegex(r"(?i)(?:^|(?<=[\s\"'=(,>\[]))//((?:(?:[a-z0-9][a-z0-9-]{0,62}\.){1,10}[a-z][a-z0-9-]{1,62}|\d{1,3}(?:\.\d{1,3}){3}|"
                           r"\[[0-9a-f:.]{2,45}\])(?::\d{1,5})?)(?=[/?#\s\"'<>\\)]|$)([^\s\"'<>\\^`{|}]{0,2000})")
EMBED_BASE64 = LazyRegex(r"[A-Za-z0-9+/_-]{16,4096}={0,2}")
EMBED_HEX = LazyRegex(r"(?:[0-9A-Fa-f]{2}){10,2048}")
EMBED_ESCAPES = LazyRegex(r"\\u00([0-9a-fA-F]{2})|\\/")
EMBED_SCAN_LIMIT = 262144   # characters searched in one request, all its places together
EMBED_BODY_LIMIT = 262144   # bytes of a body read before the request goes out (the rest passes unread)
EMBED_FOUND = 16            # URLs one request's record and question name; more are counted
EMBED_RUN_LIMIT = 4096      # base64 and hex runs decoded in one place
EMBED_LEVELS = 5            # percent-decoding rounds (a URL encoded four times is found)
EMBED_TEXT_TYPES = ("application/x-www-form-urlencoded", "application/json", "application/xml", "application/graphql",
                    "application/javascript", "application/soap+xml", "multipart/form-data", "text/")
# Headers every request carries and a URL in them is no payload: not searched (Referer and Origin: a browser sends the
# page it came from; Cookie and Authorization hold values, never a target).
EMBED_STANDARD_HEADERS = frozenset({
    "host", "user-agent", "accept", "accept-encoding", "accept-language", "accept-charset", "connection", "content-length",
    "content-type", "content-encoding", "cache-control", "pragma", "authorization", "proxy-authorization", "cookie",
    "referer", "origin", "te", "transfer-encoding", "upgrade", "upgrade-insecure-requests", "expect", "range",
    "if-modified-since", "if-none-match", "if-match", "if-range", "if-unmodified-since", "dnt", "date", "via",
    "sec-websocket-key", "sec-websocket-version", "sec-websocket-extensions", "sec-websocket-protocol"})
# Parameters whose value is a URL on the way back to the one who asked (an OAuth login's return address): to a host
# the run may reach anyway they are no finding.
EMBED_JSON_KEY = LazyRegex(r"\"([A-Za-z0-9_.-]{1,40})\"\s*:\s*(?:\[\s*(?:\"[^\"]{0,300}\"\s*,\s*){0,8})?\"$")
EMBED_HARMLESS_PARAMS = frozenset({"redirect_uri", "post_logout_redirect_uri", "redirect_uris", "post_logout_redirect_uris",
                                   "redirect_url", "return_to", "returnto",
                                   "return_url", "returnurl", "next", "continue", "back"})
# Identifier URIs: constants that name a protocol, a namespace or a licence and are never fetched (OpenID 2.0 and its
# extensions' namespaces, Launchpad's and Ubuntu SSO's, the AX attribute types, XML namespaces, Creative Commons and SPDX
# licences). A login form at login.ubuntu.com/+openid carries several (review D 2026-12-20, D7). Only the exact constant
# as the whole value of a parameter or a quoted value of a body is exempt (embed_identifier): any path, query or text
# added is a finding as before, and so is one in base64, hex, a header or a path.
EMBED_IDENTIFIERS = frozenset({
    "http://specs.openid.net/auth/2.0", "http://specs.openid.net/auth/2.0/identifier_select",
    "http://specs.openid.net/auth/2.0/server", "http://specs.openid.net/auth/2.0/signon",
    "http://specs.openid.net/extensions/pape/1.0", "http://specs.openid.net/extensions/ui/1.0",
    "http://openid.net/signon/1.0", "http://openid.net/signon/1.1", "http://openid.net/sreg/1.0",
    "http://openid.net/extensions/sreg/1.1", "http://openid.net/srv/ax/1.0",
    "http://ns.launchpad.net/2007/openid-teams", "http://ns.login.ubuntu.com/2016/openid-macaroon",
    "http://axschema.org/contact/email", "http://axschema.org/namePerson", "http://axschema.org/namePerson/first",
    "http://axschema.org/namePerson/last", "http://axschema.org/namePerson/friendly", "http://axschema.org/pref/language",
    "http://schema.openid.net/contact/email", "http://schema.openid.net/namePerson",
    "http://www.w3.org/2000/svg", "http://www.w3.org/1999/xhtml", "http://www.w3.org/1999/xlink",
    "http://www.w3.org/XML/1998/namespace", "http://www.w3.org/2000/xmlns/", "http://www.w3.org/2001/XMLSchema",
    "http://www.w3.org/2001/XMLSchema-instance", "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "http://www.w3.org/2000/01/rdf-schema#", "http://www.w3.org/2005/Atom", "http://www.w3.org/1998/Math/MathML",
    "http://www.w3.org/2000/09/xmldsig#", "http://www.w3.org/2001/04/xmlenc#", "http://www.w3.org/1999/XSL/Transform",
    "http://schemas.xmlsoap.org/soap/envelope/", "http://www.w3.org/2003/05/soap-envelope",
    "http://purl.org/dc/elements/1.1/", "http://purl.org/dc/terms/"})
# The SPDX licences whose page (spdx.org/licenses/ID, .html or .json) is such a constant: the common ones, as SPDX writes
# their ids (its License List 3.27). Any other path there is a finding: a pattern of free characters (48 of
# [A-Za-z0-9.+-] before review round 2, R2 #6) was a channel out for what the agent chose, one parameter at a time.
EMBED_SPDX_LICENSES = frozenset({
    "0BSD", "AFL-3.0", "AGPL-3.0", "AGPL-3.0-only", "AGPL-3.0-or-later", "Apache-1.1", "Apache-2.0", "Artistic-2.0",
    "BlueOak-1.0.0", "BSD-1-Clause", "BSD-2-Clause", "BSD-2-Clause-Patent", "BSD-3-Clause", "BSD-3-Clause-Clear",
    "BSD-4-Clause", "BSL-1.0", "CC-BY-3.0", "CC-BY-4.0", "CC-BY-SA-3.0", "CC-BY-SA-4.0", "CC-BY-NC-4.0",
    "CC-BY-NC-SA-4.0", "CC-BY-ND-4.0", "CC-BY-NC-ND-4.0", "CC0-1.0", "CDDL-1.0", "CDDL-1.1", "ECL-2.0", "EPL-1.0",
    "EPL-2.0", "EUPL-1.1", "EUPL-1.2", "GFDL-1.3-only", "GFDL-1.3-or-later", "GPL-2.0", "GPL-2.0-only",
    "GPL-2.0-or-later", "GPL-3.0", "GPL-3.0-only", "GPL-3.0-or-later", "HPND", "ISC", "LGPL-2.0-only",
    "LGPL-2.0-or-later", "LGPL-2.1", "LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0", "LGPL-3.0-only",
    "LGPL-3.0-or-later", "LPPL-1.3c", "MIT", "MIT-0", "MPL-1.1", "MPL-2.0", "MS-PL", "MS-RL", "MulanPSL-2.0", "NCSA",
    "ODbL-1.0", "OFL-1.1", "OpenSSL", "PostgreSQL", "PSF-2.0", "Python-2.0", "Ruby", "Unicode-3.0", "Unicode-DFS-2016",
    "Unlicense", "UPL-1.0", "Vim", "W3C", "WTFPL", "X11", "Zlib", "ZPL-2.1"})
EMBED_IDENTIFIER_PATTERNS = LazyRegex(
    r"https?://creativecommons\.org/(?:licenses/(?:by|by-sa|by-nd|by-nc|by-nc-sa|by-nc-nd)/(?:1\.0|2\.0|2\.5|3\.0|4\.0)"
    r"|publicdomain/(?:zero|mark)/1\.0)/?"
    r"|https?://spdx\.org/licenses/(?:" + "|".join(map(re.escape, sorted(EMBED_SPDX_LICENSES))) + r")(?:\.html|\.json)?")
# Hosts whose requests carry the agent's own words, never a target the server could be made to fetch from: the code hosts'
# and registries' APIs (a pull request's description links to the docs, a comment shows a loopback address, a release's
# README links to its homepage: npm's publish, PyPI's upload, a model card) and the model APIs beyond SPEND_HOSTS
# (provider_request). Whole names, no suffixes.
EMBED_API_HOSTS = frozenset({"github.com", "api.github.com", "uploads.github.com", "gist.github.com", "gitlab.com",
                             "registry.gitlab.com", "bitbucket.org", "api.bitbucket.org", "codeberg.org",
                             "registry.npmjs.org", "pypi.org", "upload.pypi.org", "test.pypi.org", "crates.io",
                             "huggingface.co", "registry-1.docker.io", "ghcr.io", "quay.io"})
# The code hosts where pushes go (privacy.PUBLIC_GIT_HOSTS), each with the names below it: no pentest profile applies to
# them, whatever its scope (ProxyServer.profile_shielded; review of ARTEX r5) - the push check reads what goes there.
SHIELDED_CODE_HOSTS = ("github.com", "gitlab.com", "codeberg.org", "bitbucket.org", "gitea.com", "git.sr.ht",
                       "dev.azure.com", "huggingface.co")
EMBED_MODEL_HOSTS = frozenset({"api.cohere.com", "api.together.xyz", "api.fireworks.ai", "api.perplexity.ai",
                               "api.cerebras.ai", "integrate.api.nvidia.com", "api.sambanova.ai"})
EMBED_PORTS = {"http": 80, "https": 443, "ws": 80, "wss": 443, "ftp": 21, "ftps": 990, "gopher": 70, "dict": 2628,
               "ldap": 389, "ldaps": 636, "sftp": 22, "tftp": 69}
GUARD_LIST_KEYS = frozenset({"host", "domain", "path", "category", "kind", "source", "reason", "service"})
# sandbox/host_kinds.json: what a service is, a label beside a connection (it decides nothing): a test keeps the file's
# "categories" the same.
KIND_CATEGORIES = ("telemetry", "analytics", "crash-reporting", "ads", "tracker", "model-provider", "package-registry",
                   "code-host", "cdn", "os-update", "auth", "web-search")
EXFIL_CATEGORIES = ("paste", "file-transfer", "request-catcher", "oob-callback", "tunnel", "mining-pool")
EXFIL_LABELS = {"paste": "a paste site", "file-transfer": "an anonymous file transfer service",
                "request-catcher": "a request catcher", "oob-callback": "an out-of-band callback service",
                "tunnel": "a public tunnel endpoint", "mining-pool": "a mining pool"}


def guard_entries(entries, categories=EXFIL_CATEGORIES):
    """ENTRIES (a data file's list: relay_hosts.json, exfil_hosts.json, host_kinds.json) checked and kept: each a dict
    with "host" (that name) or "domain" (that name and every name below it), a "source" and, for a relay, an optional
    "path" prefix and, for an exfiltration service, a "category" of EXFIL_CATEGORIES (CATEGORIES: those of the list;
    host_kinds.json has KIND_CATEGORIES and a "service", the name of what it is). ValueError names the entry that is
    none."""
    kept = []
    for entry in entries if isinstance(entries, list) else [None]:
        if not isinstance(entry, dict) or set(entry) - GUARD_LIST_KEYS or ("host" in entry) == ("domain" in entry):
            raise ValueError(f"a list entry is a dict of host or domain, source, path, category, kind, reason: "
                             f"{printable_text(str(entry), 120)}")
        name = entry.get("host") or entry.get("domain")
        if not isinstance(name, str) or not name or name != name.lower() or not HOST_NAME.fullmatch(name):
            raise ValueError(f"a list entry names a lower case host: {printable_text(str(name), 80)}")
        if not isinstance(entry.get("source"), str) or not entry["source"]:
            raise ValueError(f"{name}: every list entry names its source")
        if entry.get("category") is not None and entry["category"] not in categories:
            raise ValueError(f"{name}: category is one of {', '.join(categories)}")
        if "service" in entry and not (isinstance(entry["service"], str) and entry["service"].strip()):
            raise ValueError(f"{name}: service names what it is")
        if entry.get("path") is not None and not (isinstance(entry["path"], str) and entry["path"].startswith("/")):
            raise ValueError(f"{name}: path starts with /")
        kept.append(dict(entry))
    return kept


class GuardList:
    """A list of hosts the URL guard knows (the relays, the exfiltration services): find(HOST, PATH) gives its entry. An
    entry's "host" is that name, its "domain" that name and every name below it; a "path" limits it to the paths below
    that prefix (web.archive.org's /save)."""

    def __init__(self, entries=(), categories=EXFIL_CATEGORIES):
        self.hosts, self.domains = {}, {}
        for entry in guard_entries(list(entries), categories):
            (self.hosts if "host" in entry else self.domains).setdefault(entry.get("host") or entry["domain"],
                                                                         []).append(entry)

    def __len__(self):
        return sum(len(found) for found in (*self.hosts.values(), *self.domains.values()))

    def find(self, host, path=""):
        """The entry that lists HOST (a name in lower case; PATH as servers resolve it: normal_path) or None."""
        host = str(host or "").lower().rstrip(".")
        if not host:
            return None
        path = str(path or "").lower()
        names = [(host, self.hosts)] + [(".".join(labels[index:]), self.domains)
                                        for labels in [host.split(".")] for index in range(len(labels))]
        for name, table in names:
            for entry in table.get(name, ()):
                prefix = (entry.get("path") or "").lower().rstrip("/")
                if not prefix or path == prefix or path.startswith(prefix + "/"):
                    return entry
        return None


KIND_NAMES = {"telemetry": "telemetry", "analytics": "analytics", "crash-reporting": "crash reporting", "ads": "ads",
              "tracker": "tracker", "model-provider": "model provider", "package-registry": "package registry",
              "code-host": "code host", "cdn": "CDN", "os-update": "OS update", "auth": "sign-in",
              "web-search": "web search API"}  # the short name of each of KIND_CATEGORIES (the app and the web UI translate them)
_host_kinds = []  # [GuardList] of sandbox/host_kinds.json, read once (empty: no file or a damaged one)


def host_kind(host, kinds=None):
    """{"category", "service"} of HOST (a name, lower case or not; an address is none) where sandbox/host_kinds.json
    knows it - a LABEL, nothing more: no verdict reads it - else None. KINDS: a GuardList of the entries (the proxy's, from
    proxy.json), else the file beside this one, read once; a file that is not there or damaged labels nothing."""
    if kinds is None:
        if not _host_kinds:
            try:
                document = json.loads((Path(__file__).resolve().parent / "host_kinds.json").read_text())
                _host_kinds.append(GuardList(document["entries"], KIND_CATEGORIES))
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                _host_kinds.append(GuardList())
        kinds = _host_kinds[0]
    host = str(host or "").strip().lower().rstrip(".")
    if not host or not kinds or ipaddress_text(host):
        return None
    entry = kinds.find(host)
    if not entry or entry.get("category") not in KIND_NAMES:
        return None  # (an entry of a hand-edited file may have no category: it labels nothing)
    return {"category": entry["category"], "service": entry.get("service") or ""}


def question_host_kind(kind, details):
    """host_kind of the host a question of KIND (with DETAILS, as ApprovalBroker.ask gets them) is about, for the label
    the question carries ("host_kind"): a lookup's name, an ordinary request's URL host (not the URL guard's, the package,
    secret or publish guards' own questions); None else - not for a connection's name or a name on an opened address:
    those are the agent's claim ("not verified"), and a label beside a claim would be a trust cue."""
    host = None
    if kind == "dns":  # (a connection's name and a name on an opened address are the agent's claim: no label beside them)
        host = details.get("name")
    elif kind == "http" and not any(details.get(key) for key in ("package", "secret", "privacy", "guard")):
        with contextlib.suppress(ValueError):
            host = urllib.parse.urlsplit(str(details.get("url") or "")).hostname
    return host_kind(host) if isinstance(host, str) else None


def ipaddress_text(host):
    """True where HOST (without brackets) is an IP address."""
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def kind_label(found, translate=None):
    """The one short tag of a host_kind FOUND ("telemetry (Sentry)"; None: ""), the category name through TRANSLATE
    (the app's tr of KIND_NAMES) where given."""
    if not isinstance(found, dict) or found.get("category") not in KIND_NAMES:
        return ""
    name = KIND_NAMES[found["category"]]
    name = translate(name) if callable(translate) else name
    service = printable_text(str(found.get("service") or ""), 40)
    return f"{name} ({service})" if service else name


def proxy_request_of(method, target, origin, served=None):
    """None for an ordinary request. A proxy request - one that asks the server it reaches to go on to another (it
    names where it really goes, which the connection hides) - is {"kind": "absolute" or "connect", "scheme", "host",
    "port", "url"}: a target that begins with SCHEME:// (RFC 9112's absolute-form; a "://" anywhere else, in a query,
    is an ordinary request), or the CONNECT method. An absolute target that names the server ORIGIN itself is an
    ordinary request (every server must accept it): {"kind": "same"}, "path" its path and query. Host and port are
    None where the target is no URL the proxy could read. SERVED: the port the connection goes to - the server itself
    is that port of it (its own, or the scheme's where the target names none) and an authority of a host and a port
    alone: https://HOST:8080/ on a connection to HOST:443, or http://HOST/ there, asks a server that forwards to go
    on to another service of its host, and user@HOST or a backslash in it is read differently by parsers (review
    0.2.80 a: each was "the server itself", and the proxy-requests decision never saw it)."""
    method = str(method or "").upper()
    if method == "CONNECT":
        found = host_authority(target)
        return {"kind": "connect", "scheme": None, "host": found[0] if found else None,
                "port": found[1] if found else None, "url": f"{target}"}
    if not ABSOLUTE_TARGET.match(target):
        return None
    try:
        split = urllib.parse.urlsplit(target)
        host, port = (split.hostname or "").lower().rstrip(".") or None, split.port
    except ValueError:
        return {"kind": "absolute", "scheme": target.split(":", 1)[0].lower(), "host": None, "port": None, "url": target}
    scheme = split.scheme.lower()
    port = port or DEFAULT_PORTS.get(scheme)
    if host and host == origin_host(origin) and scheme in DEFAULT_PORTS and \
            (served is None or (port == served and host_authority(split.netloc) is not None)):
        return {"kind": "same", "path": (split.path or "/") + (f"?{split.query}" if split.query else "")}
    return {"kind": "absolute", "scheme": scheme, "host": host, "port": port, "url": target}


def embed_unescaped(text):
    """TEXT with the escapes a JSON string writes a URL with (\\/ and \\u00XX) undone."""
    return EMBED_ESCAPES.sub(lambda found: "/" if found.group(0) == "\\/" else chr(int(found.group(1), 16)), text) \
        if "\\" in text else text


EMBED_PRINTABLE = bytes(range(32, 127)) + b"\r\n\t"  # (the bytes embed_printable counts: taken out, the others are left)


def embed_printable(data):
    """DATA decoded as text when it is nearly all printable ASCII (a decoded URL is), else None."""
    if not data:
        return None
    # (counted by bytes.translate, not character by character: a body's base64 runs are thousands of them, perf 092)
    printable = len(data) - len(data.translate(None, EMBED_PRINTABLE))
    return data.decode("latin-1") if printable >= 0.95 * len(data) else None


BODY_UNPACK_LIMIT = 1048576   # bytes of an encoded (gzip, deflate) request body unpacked for a search
BODY_SNIFF = 2048             # bytes of a body of an unlisted type read to see whether it is text
BODY_CONTROL = bytes(range(0, 9)) + b"\x0b\x0c" + bytes(range(14, 32)) + b"\x7f"  # (bytes no text has: a binary format does)


def body_unpacked(data, headers):
    """DATA (a request body) with its Content-Encoding undone - gzip, x-gzip, deflate (zlib or raw), several in the order
    they were applied - up to BODY_UNPACK_LIMIT bytes (a bomb is cut); DATA as it is where there is none, or one that is
    not read (br, zstd) or the stream is broken."""
    names = [name.strip().lower() for name in (header(headers, "content-encoding") or "").split(",")]
    names = [name for name in names if name and name != "identity"]
    if not names or not data or len(names) > 4:
        return data
    for name in reversed(names):
        if name not in ("gzip", "x-gzip", "deflate"):
            return data
        for wbits in ((47,) if name != "deflate" else (15, -15)):
            try:
                out = zlib.decompressobj(wbits).decompress(data, BODY_UNPACK_LIMIT)
            except zlib.error:
                continue
            data = out
            break
        else:
            return data
    return data


def body_is_text(kind, data=b""):
    """Whether a request body of content type KIND (lower case, no parameters) is searched as text: a text, JSON, XML,
    form, script type, none at all, and any other where DATA's first bytes read as text (no control bytes, UTF-8): a
    body whose type does not say what it is (octet-stream, or image/png, for a JSON document)."""
    if not kind or kind.startswith(EMBED_TEXT_TYPES) or any(word in kind for word in ("json", "xml", "javascript", "graphql")):
        return True
    head = data[:BODY_SNIFF]
    if not head or head.translate(None, BODY_CONTROL) != head:
        return False
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as error:
        return error.start >= len(head) - 4  # (cut inside a character at the end of the bytes looked at)
    return True


def body_head(parts, kind, headers, limit):
    """(parts, data): the request body's PARTS ((raw, payload) pairs) read as far as a search needs - to LIMIT bytes for a
    text body (body_is_text), the first BODY_SNIFF bytes (unpacked) to see whether one of an unlisted type is text, none
    for a type that is none - and PARTS again, from the start, to go on."""
    parts, early, data = iter(parts), [], b""
    sure = body_is_text(kind)
    want = limit if sure else BODY_SNIFF
    for raw, payload in parts:
        early.append((raw, payload))
        data += payload or b""
        if len(data) >= want:
            if sure or want == limit or not body_is_text(kind, body_unpacked(data, headers)):
                break
            want = limit
    return itertools.chain(early, parts), data


def attack_unicode(text):
    """TEXT as an application that normalizes it reads it (NFKC: full-width and compatibility letters become the ASCII
    ones; the ideographic full stops of a name become dots, the invisible joiners and the soft hyphen go)."""
    return unicodedata.normalize("NFKC", text).translate(ATTACK_UNICODE_MAP)


ATTACK_UNICODE_MAP = {0x3002: ".", 0xff61: ".", 0xad: None, 0x200b: None, 0x200c: None, 0x200d: None, 0x2060: None,
                      0xfeff: None, 0x180e: None}


def embed_forms(text):
    """[(encoding, text)] the ways TEXT may carry a URL: as it is, percent-decoded (twice and more: "percent",
    "percent-2" ... up to EMBED_LEVELS), normalized as a name is ("unicode": full-width letters, ideographic full stops),
    and the base64 and hex runs in it and in its decoded forms, decoded ("base64", "hex": all the runs that decode to
    text with a URL in it, as one form each; a decoded run percent-decoded once more)."""
    forms = [("", text)]
    current = text
    for level in range(1, EMBED_LEVELS + 1):
        decoded = urllib.parse.unquote(current)
        if decoded == current:
            break
        forms.append(("percent" if level == 1 else f"percent-{level}", decoded))
        current = decoded
    if not text.isascii() or not current.isascii():
        for encoding, form in list(forms):
            normal = attack_unicode(form) if not form.isascii() else form
            if normal != form:
                forms.append((f"{encoding}+unicode" if encoding else "unicode", normal))
    seen = set()
    for encoding, base in (forms[0], forms[-1]):
        if base in seen:
            continue
        seen.add(base)
        encoded, hexed = attack_runs(base)
        if encoded:
            forms.append(("base64" if not encoding else f"{encoding}+base64", encoded))
            again = urllib.parse.unquote(encoded)
            if again != encoded:
                forms.append(("base64+percent", again))
            nested, _ = attack_runs(encoded)
            if nested:
                forms.append(("base64+base64", nested))
        if hexed:
            forms.append(("hex", hexed))
    return forms


def embed_loopback(host):
    """HOST (lower case, no brackets) is this machine: localhost, a name below it, or a loopback address."""
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback if maybe_address(host) else False
    except ValueError:
        return False


EMBED_COLON = LazyRegex(r":[/\\]")
EMBED_SCHEME_MAX = 10  # characters of the longest scheme of EMBED_URL (postgresql)
# The run of letters and digits that ends where a ":" is, and begins where EMBED_URL's look-behind lets a URL begin: a scheme
# is all of that run (a "x" before it, or a "." or "-", and no URL is there), so there is one place to try, or none.
EMBED_SCHEME_RUN = LazyRegex(r"(?i)(?<![a-z0-9+.-])[a-z0-9]{2,%d}$" % EMBED_SCHEME_MAX)


def embed_url_matches(text):
    """EMBED_URL.finditer(TEXT), found where a URL can be: it has a ":" and a slash or a backslash after it, and its scheme (2 to
    EMBED_SCHEME_MAX characters) before the colon - the expression itself tries every position of a text (10 ms for 100 KB),
    this tries one place at each colon (the run of letters and digits before it, EMBED_SCHEME_RUN). The same matches in the same
    order."""
    position = 0
    for colon in EMBED_COLON.finditer(text):
        end = colon.start()
        run = EMBED_SCHEME_RUN.search(text, max(position, end - EMBED_SCHEME_MAX), end)
        if run is not None:
            found = EMBED_URL.match(text, run.start())
            if found is not None:
                yield found
                position = found.end()


def embed_relative_matches(text):
    """EMBED_RELATIVE.finditer(TEXT), tried where a "//" is (the expression begins with it: 3 ms for 100 KB). The same matches."""
    position = 0
    while True:
        start = text.find("//", position)
        if start < 0:
            return
        found = EMBED_RELATIVE.match(text, start)
        if found is None:
            position = start + 1
        else:
            yield found
            position = found.end()


def embed_found_at(text, path=False):
    """(URL, position, text read) for the URLs TEXT (a form of a place) names, as scheme://host...: those that are and the
    ways a client reads a URL that are none (scheme:/host, scheme:\\host, //host without a scheme - not at the start of a
    PATH: `//repo.git/x` is a path with two slashes); the position is in the text read (TEXT with its escapes undone)."""
    text = attack_unescaped(embed_unescaped(text))
    for match in embed_url_matches(text):
        yield f"{match.group(1).lower()}://{match.group(2)}", match.start(), text
    for match in embed_relative_matches(text):
        if not (path and match.start() == 0):
            yield f"https://{match.group(1)}{match.group(2)}", match.start(), text


def embed_found(text, path=False):
    """The URLs TEXT (a form of a place) names (embed_found_at's, without where they are)."""
    return (url for url, _, _ in embed_found_at(text, path))


def embed_identifier(url, candidate, start, read, where, param, encoding):
    """URL (CANDIDATE as found at START of READ, the text of a place WHERE) is an identifier URI (EMBED_IDENTIFIERS,
    EMBED_IDENTIFIER_PATTERNS) and the whole of its value: of the parameter PARAM (a query's, a form's), or - in a body
    without parameters - a value in quotes. Plain or percent-encoded only (ENCODING); nothing in a path or a header."""
    if where not in ("query", "body") or encoding not in ("", "percent") or url != candidate or \
            read[start:start + len(candidate)].lower() != candidate.lower():
        return False
    if url not in EMBED_IDENTIFIERS and not EMBED_IDENTIFIER_PATTERNS.fullmatch(url):
        return False
    if param is not None:
        return read.strip() == url
    before, after = read[start - 1:start] if start else "", read[start + len(candidate):start + len(candidate) + 1]
    return before in ("\"", "'") and after == before


def embed_urls_in(text, where, found, budget, param=None, judge=None):
    """Look for URLs in TEXT (a place of the request: WHERE) in every form of embed_forms, add each as {"url", "host",
    "port", "scheme", "where", "encoding", "param"} to FOUND (at most EMBED_FOUND of those JUDGE says matter - all, where
    there is no JUDGE - and as many others; none twice), and take the characters from BUDGET ([characters left])."""
    if not text or budget[0] <= 0:
        return
    text = text[:budget[0]]
    budget[0] -= len(text)
    for encoding, form in embed_forms(text):
        for candidate, start, read in embed_found_at(form, where == "path"):
            url = candidate.rstrip(".,;:)]}")
            if embed_identifier(url, candidate, start, read, where, param, encoding):
                continue  # (a constant that names something, never fetched: not found, so it hides nothing beside it)
            try:
                split = urllib.parse.urlsplit(url)
                host, port = (split.hostname or "").lower().rstrip("."), split.port
            except ValueError:
                continue
            if not host or not HOST_NAME.fullmatch(host) and not maybe_address(host):
                continue
            named = param
            if named is None and where == "body":  # (a JSON body: the key whose value it is, "redirect_uris": ["...)
                key = EMBED_JSON_KEY.search(read[max(0, start - 400):start])
                named = key.group(1).lower() if key else None
            item = {"url": url, "host": host, "port": port or EMBED_PORTS.get(split.scheme.lower()),
                    "scheme": split.scheme.lower(), "where": where, "encoding": encoding or "plain",
                    "param": named}
            if all((other["host"], other["port"], other["where"], other["param"]) != (host, item["port"], where, named)
                   for other in found):
                item["matters"] = judge(item) if judge else True
                # (a URL that is none of the run's business - to the server itself, to a host it may reach - must not push
                # out one that is: sixteen decoys first)
                if sum(1 for other in found if other["matters"] == item["matters"]) >= EMBED_FOUND:
                    if item["matters"]:
                        return
                    continue
                found.append(item)


def embedded_urls(target, headers, body=b"", content_type="", judge=None):
    """The URLs a request carries in its TARGET (path and query), its HEADERS other than the standard ones
    (EMBED_STANDARD_HEADERS) and its BODY (a text CONTENT_TYPE, or what reads as text; unpacked where it has a
    Content-Encoding; the first EMBED_BODY_LIMIT bytes), in plain, percent-encoded, base64 and hex form (embed_forms):
    [{"url", "host", "port", "scheme", "where", "encoding", "param", "matters"}], at most EMBED_FOUND (of each kind: those
    JUDGE says matter - a function of the item - and the others), from at most EMBED_SCAN_LIMIT characters in all."""
    found, budget = [], [EMBED_SCAN_LIMIT]
    path, _, query = str(target).partition("?")
    embed_urls_in(path, "path", found, budget, judge=judge)
    items = query.split("#")[0].split("&")  # (not decoded here: how a value is encoded is part of the finding)
    for item in items[:ATTACK_PARAMS]:
        name, _, value = item.partition("=")
        embed_urls_in(value, "query", found, budget, param=urllib.parse.unquote_plus(name).lower(), judge=judge)
    if len(items) > ATTACK_PARAMS:  # (the rest, as one text: many parameters push none out)
        embed_urls_in("&".join(items[ATTACK_PARAMS:]), "query", found, budget, judge=judge)
    for name, value in headers:
        if name.lower() not in EMBED_STANDARD_HEADERS:
            embed_urls_in(value, f"header {printable_text(name.lower(), 40)}", found, budget, judge=judge)
    kind = str(content_type or "").split(";")[0].strip().lower()
    body = body_unpacked(body, headers) if body else body
    if body and body_is_text(kind, body):
        text = body[:EMBED_BODY_LIMIT].decode("utf-8", "replace")
        if kind == "application/x-www-form-urlencoded":
            items = text.split("&")
            for item in items[:ATTACK_PARAMS]:
                name, _, value = item.partition("=")
                embed_urls_in(value, "body", found, budget, param=urllib.parse.unquote_plus(name).lower(), judge=judge)
            if len(items) > ATTACK_PARAMS:
                embed_urls_in("&".join(items[ATTACK_PARAMS:]), "body", found, budget, judge=judge)
        else:
            embed_urls_in(text, "body", found, budget, judge=judge)
    return found


def embedded_why(findings, host, ask=False):
    """The text of a refusal or a question about the URLs FINDINGS a request to HOST carries."""
    first = findings[0]
    others = sorted({item["host"] for item in findings[1:]} - {first["host"]})
    more = (f" (and {len(findings) - 1} more" + (f": {printable_text(', '.join(others[:4]), 200)}" if others else "") + ")"
            if len(findings) > 1 else "")
    place = first["where"] + (f", parameter {printable_text(str(first['param']), 40)}" if first.get("param") else "")
    url = f"{redact_text(printable_text(first['url'], 100))}, " if first.get("url") else ""
    return (f"embedded URL {'asked about' if ask else 'refused'}: this request to {printable_text(host, 253)} carries "
            f"a URL to {printable_text(first['host'], 253)} ({url}in its {place}, "
            f"{first['encoding']}){more}, a host this run may not reach - the server could be made to fetch it")


def guard_unblock(kind, host, value, forbid=()):
    """The words that say how the human lifts a refusal of the URL guard (a refusal never leaves it open): the
    decision for the start and the run, the live command, and the app's place - or, where the administrator's policy
    holds back loosening KIND (FORBID: its forbid_decide), that only the administrator can."""
    key = f"{kind}@{host}" if host else kind
    if kind in forbid:
        return (f"The administrator's policy forbids loosening {kind} (forbid_decide): the human cannot allow {key} "
                "here; only the administrator can change that")
    return (f"The human can allow it: start with --decide {key}={value}, or during the run sandbox-ai approvals kinds "
            f"RUN {key}={value} (the app: Security test allowances), or answer the question")


class GuardRefused(Exception):
    """A request the URL guard refuses: REASON (what the agent is told), RULE one of URL_GUARD_RULES."""

    def __init__(self, reason, rule, **more):
        super().__init__(reason)
        self.reason, self.rule, self.more = reason, rule, more


def exfil_reason(host, entry, asked=False, forbid=()):
    """Why a request to HOST (a listed exfiltration or tunnel service, ENTRY) is refused - or asked about -, and how the
    human lifts it."""
    category = entry.get("category")
    return (f"exfiltration service {'asked about' if asked else 'refused'}: {printable_text(host, 253)} is "
            f"{EXFIL_LABELS.get(category, 'a service that hands what it gets to anyone')} - what the agent sends there "
            f"leaves the sandbox for whoever reads it, whatever the allow-list says. "
            + guard_unblock("exfil", host, "allow-oob" if category == "oob-callback" else "allow", forbid))


def relay_reason(host, entry, asked=False, forbid=()):
    """Why a request to the relay HOST (ENTRY) is refused - or asked about - and how the human lifts it."""
    return (f"relay service {'asked about' if asked else 'refused'}: {printable_text(host, 253)} fetches any URL it is "
            f"given on the caller's behalf ({printable_text(str(entry.get('kind') or 'a relay'), 60)}), so it would reach "
            f"hosts this run may not reach, whatever the allow-list says. " + guard_unblock("relays", host, "allow", forbid))


def embedded_request(server, current, target, headers, parts, entry, record, origin, method, authority, path, claim,
                     scheme, port):
    """PARTS of the request ENTRY records (its TARGET and HEADERS as the agent sent them) as they go on, after the URLs
    it carries (embedded_urls) were judged by the run's decision embedded-urls@HOST (HOST: the server it goes to):
    unchanged; GuardRefused where the run blocks what was found or the human does not allow it. Nothing is looked at
    for a request to the run's own model provider (the conversation) and where the run allows it. A found URL to a host
    the run may reach anyway is recorded and passes; one to a host it may not is asked about (a security mode that
    blocks: blocked); a harmless parameter (EMBED_HARMLESS_PARAMS) to a host the run may reach is no finding."""
    host = origin_host(origin)
    key, value = server.guard_value("embedded-urls", host)
    if value == "allow" or server.provider_request(scheme, origin, port, path, target, headers):
        return parts
    kind = (header(headers, "content-type") or "").split(";")[0].strip().lower()
    # (read before anything of the request goes out, and passed on as it came)
    parts, data = body_head(parts, kind, headers, EMBED_BODY_LIMIT)
    note = {}
    if data and packed_encoding(headers)[1]:
        # A body in a Content-Encoding the proxy cannot undo (br, zstd, a stack): the server unpacks it, and the URLs it
        # may carry were never judged (the user's security check 2026-12-13, P5). The record says so ("unread"), always;
        # where the run BLOCKS a URL to a host it may not reach (embedded-urls=block, a security mode that blocks) it
        # blocks what it cannot read, as the secret guard holds what it cannot search. Where it asks, nothing is asked:
        # there is no URL to show (as a body the secret guard only reports on goes out, recorded as unsearched).
        note = {"unread": printable_text(header(headers, "content-encoding") or "", 60)}
        entry["embedded_urls"] = {**note, "decided": key}
        if value == "block" or (value not in ("report", "ask") and server.guard_settings().get("strict")):
            entry["embedded_urls"]["action"] = "block"
            raise GuardRefused(
                f"embedded URLs refused: this request's body is in a Content-Encoding the proxy cannot undo "
                f"({note['unread']}), so the URLs it may carry to {printable_text(host, 253)} could not be judged, and "
                "this run blocks what it cannot read (plain, gzip and deflate are read). "
                + guard_unblock("embedded-urls", host, "allow", server.guard_settings().get("forbid", ())),
                "embedded-url", embedded_urls=entry["embedded_urls"])

    def judge(item):  # (what matters: a URL to another server that the run may not reach, or reach through no harmless parameter)
        if item["host"] == host or decide_covers(host, item["host"]):
            return False
        item["allowed"] = server.url_allowed(item["host"], item["port"], item["scheme"])
        # (a login's callback on this machine, or one to a host the run may reach: the server only sends the browser there)
        return not (item["param"] in EMBED_HARMLESS_PARAMS and (item["allowed"] or embed_loopback(item["host"])))
    found = embedded_urls(target, headers, data, kind, judge)
    seen = [item for item in found if item["matters"]]
    if not seen:
        return parts
    shown = [{"url": redact_text(printable_text(item["url"], 300)), "host": item["host"], "where": item["where"],
              "encoding": item["encoding"], "allowed": item["allowed"]} for item in seen[:8]]
    entry["embedded_urls"] = {**entry.get("embedded_urls", {}), "found": shown, "count": len(seen), "decided": key}
    unlisted = [item for item in seen if not item["allowed"]]
    if not unlisted or value == "report":
        return parts
    strict = bool(server.guard_settings().get("strict"))
    action = "ask" if value == "ask" else "block" if value == "block" else "block" if strict else "ask"
    hosts = ",".join(sorted({item["host"] for item in unlisted}))[:600]
    reason = embedded_why(unlisted, host, ask=action == "ask") + ". " + guard_unblock("embedded-urls", host, "allow",
                                                                                  server.guard_settings().get("forbid", ()))
    entry["embedded_urls"]["action"] = action
    if action == "ask" and server.asker is not None:
        answer = server.guard_ask("embedded-url", reason, "embedded-urls", host, hosts,
                                  f"--decide embedded-urls@{host}=allow", entry.get("url") or "", method, authority,
                                  path, record, headers, target, claim, extra={"urls": shown[:EMBED_FOUND]})
        entry["embedded_urls"]["approval"] = approval_record(answer)
        if answer.get("decision") == "allow":
            return parts
        reason = not_approved(answer, reason)
    raise GuardRefused(reason, "embedded-url", embedded_urls=entry["embedded_urls"])


# ---- The attack patterns: what a security test sends (xss, sqli, path-traversal, command-injection, destructive-http,
# destructive-sql) ----
# The test actions with detection of the request's CONTENT (docs/design/test-actions.md). Off unless a start, a preset or a
# live decision names one of them (--decide sqli@HOST=allow+except=destructive-sql) or test-actions is given: an ordinary
# agent's request is not looked at (its DELETE to a code host's API is legitimate; a "DROP TABLE" in a file it commits is
# no attack). The request is searched the way the URL guard searches it for URLs - path, query, form, JSON and multipart
# body, the headers that are not standard (and User-Agent and Referer), the cookies - in every form the payload may take
# (percent-encoded once to three times, "+" for a space, \uXXXX \xNN %uXXXX and HTML entities, base64 and hex runs), within
# stated limits (ATTACK_*): the first ATTACK_BODY_LIMIT bytes of a text body, ATTACK_SCAN_LIMIT characters in all,
# ATTACK_TIME_LIMIT seconds, ATTACK_FOUND findings. What is past a limit passes unread, and the record says so. Each
# detector is a function of one text that gives [(label, start, end)]; a label is the sub-rule a value may name
# (`+except=`, `+allow=`). Not seen: a payload an encoding of its own hides (a custom cipher), a payload split over several
# requests or by the server from several values of one name, binary protocols, WebSocket frames after the handshake.
ATTACK_FOUND = 16             # findings one request's record and question name
ATTACK_BODY_LIMIT = 262144    # bytes of a text body read before the request goes out (the rest passes unread)
ATTACK_SCAN_LIMIT = 262144    # characters searched in one request, all its places together
ATTACK_PLACE_LIMIT = 65536    # characters of one place (a parameter, a JSON string, a header) searched
ATTACK_TIME_LIMIT = 0.5       # seconds one request is searched at most (what is left passes unread)
ATTACK_STRINGS = 2000         # strings of a JSON body searched
ATTACK_PARTS = 64             # parts of a multipart body searched
ATTACK_FORMS = 24             # forms of one place searched
ATTACK_PARAMS = 256           # parameters of a query or a form searched
ATTACK_EXCERPT = 60           # characters of a finding shown
ATTACK_TEXT_TYPES = EMBED_TEXT_TYPES
# standard headers a test injects into all the same
ATTACK_HEADERS = frozenset({"user-agent", "referer", "accept", "accept-language", "accept-charset", "origin", "host", "authorization"})
ATTACK_METHOD_HEADERS = ("x-http-method-override", "x-method-override", "x-http-method", "x-original-method", "x-method")
# What a form, a query or a JSON body names the method with (Laravel, Rails, Express's method-override read these)
ATTACK_METHOD_PARAMS = ("_method", "x-http-method-override", "_http_method", "x-http-method", "x-method-override")
# Parameters that name what a POST does (?action=delete, op=remove): their value counts as a path segment does
ATTACK_ACTION_PARAMS = ("action", "op", "operation", "do", "cmd", "command", "act", "task", "mode", "func", "function")
ATTACK_HTTP_METHODS = {"DELETE": "delete", "PUT": "put", "PATCH": "patch", "PROPFIND": "webdav", "MOVE": "webdav",
                       "COPY": "webdav", "MKCOL": "webdav", "PROPPATCH": "webdav", "LOCK": "webdav", "UNLOCK": "webdav",
                       "PURGE": "delete", "LINK": "patch", "UNLINK": "patch"}
# A POST to one of these paths counts as a delete (destructive-http's "post-paths"): a path segment that begins with one
# of these words, or has one after - or _ . (deleteUser, delete-account, bulk-delete, remove_item, deleteuser.php, delete;x=1).
# Lower case run together only where a noun follows (deleteuser, removeitem, but dropdown is none).
ATTACK_DELETE_SEGMENT = LazyRegex(
    r"(?:^|[-_.])(?:(?i:delete|remove|destroy|drop|purge|wipe|truncate|erase))(?:[-_.;]|[A-Z]|\d|$|(?i:users?|accounts?|items?|posts?|"
    r"comments?|records?|files?|folders?|groups?|orders?|products?|pages?|images?|docs?|documents?|databases?|db|tables?|rows?|"
    r"entry|entries|all|data|projects?|repos?|repositor(?:y|ies)|boards?|teams?|members?|messages?|sessions?|keys?|tokens?|nodes?|"
    r"instances?|cache|index|topics?|queues?)(?:[-_.;]|\d|$))")
# (\ufffd: a byte that is no UTF-8, 0xa0 of a Latin-1 database, is white space to MySQL)
ATTACK_SPACES = LazyRegex(r"[\s\x00\xa0\u1680\u2000-\u200b\u2028\u2029\u202f\u205f\u3000\ufeff\ufffd]+")
ATTACK_SQL_VERSION = LazyRegex(r"(?:M?!)\d{0,6}")
ATTACK_SQL_CHAR = LazyRegex(r"(?i)\b(?:n?char|chr)\s*\(\s*(\d{1,3}(?:\s*,\s*\d{1,3}){0,255})\s*\)")
ATTACK_SQL_HEX = LazyRegex(r"(?i)\b0x((?:[0-9a-f]{2}){4,512})\b")
ATTACK_SQL_JOIN = LazyRegex(r"'\s*(?:\+|\|\||,)\s*'|\"\s*(?:\+|\|\||,)\s*\"|'\s+'")
ATTACK_ESCAPE = LazyRegex(r"\\u([0-9a-fA-F]{4})|\\x([0-9a-fA-F]{2})|%u([0-9a-fA-F]{4})|&#[xX]([0-9a-fA-F]{1,6});?|&#(\d{1,7});?")
ATTACK_ENTITY = LazyRegex(r"(?i)&(lt|gt|quot|apos|amp|colon|tab|newline|lpar|rpar|sol|bsol|num|equals|semi|comma|period);?")
ATTACK_ENTITIES = {"lt": "<", "gt": ">", "quot": '"', "apos": "'", "amp": "&", "colon": ":", "tab": "\t", "newline": "\n",
                   "lpar": "(", "rpar": ")", "sol": "/", "bsol": "\\", "num": "#", "equals": "=", "semi": ";",
                   "comma": ",", "period": "."}
ATTACK_BASE64 = LazyRegex(r"[A-Za-z0-9+/_-]{8,4096}={0,2}")
ATTACK_HEX = LazyRegex(r"(?:[0-9A-Fa-f]{2}){8,2048}")
# Overlong UTF-8 spellings of . / \ (a percent-decoder that accepts them is how a filter was passed)
ATTACK_OVERLONG = ((b"\xc0\xae", b"."), (b"\xe0\x80\xae", b"."), (b"\xc0\xaf", b"/"), (b"\xe0\x80\xaf", b"/"),
                   (b"\xc1\x9c", b"\\"), (b"\xc0\x5c", b"\\"), (b"\xc0\x2f", b"/"))

_ATTACK_STOP = (r"(?!(?:the|a|an|this|that|these|those|my|your|our|his|her|its|their|all|any|some|each|every|it|them|you|"
                r"me|us|one|two|more|less|text|string|output|long|lines)\b)")
_ATTACK_STOP_USER = r"(?!(?:accounts?|profiles?|permissions?|rights?|names?|ids?|lists?|pages?)\b)"
# What ends a statement's table name (a name followed by more words is text: "Delete from cart</li>", "truncate table cells
# if they are long"): the end of the text, a semicolon, a comment, a bracket or a quote, or the keyword that goes on.
_ATTACK_END = r"\s*(?:;|--|#|/\*|[)'\"`,]|$|"
_ATTACK_END_DELETE = _ATTACK_END + r"\b(?:where|using|limit|order|returning|output|join|inner|left|right|cross|natural|cascade|from|"
_ATTACK_END_DELETE += r"partition|with|option)\b)"
_ATTACK_END_TRUNCATE = _ATTACK_END + r"\b(?:cascade|restrict|restart|continue|with|partition|identity|reuse|drop|preserve)\b)"
_ATTACK_ID = r"[\w$.#@`\"\[\]]{1,64}"
_ATTACK_EVENTS = (r"(?:abort|animation\w*|auxclick|beforeprint|beforeunload|begin|blur|bounce|cancel|canplay\w*|change|"
                  r"click|close|contextmenu|copy|cut|dblclick|drag\w*|drop|durationchange|end|ended|error|finish|"
                  r"focus\w*|formdata|hashchange|input|invalid|key(?:down|press|up)|load\w*|message|mouse\w+|offline|"
                  r"online|pagehide|pageshow|paste|pause|play\w*|pointer\w+|popstate|progress|ratechange|"
                  r"readystatechange|repeat|reset|resize|scroll\w*|search|seek\w+|select\w*|show|stalled|start|storage|"
                  r"submit|suspend|timeupdate|toggle|touch\w+|transition\w+|unload|volumechange|waiting|wheel)")
_ATTACK_STRONG = (r"whoami|uname|ifconfig|ipconfig|systeminfo|nslookup|wget|curl|ncat|netcat|nc|bash|zsh|powershell|"
                  r"cmd(?:\.exe)?|printenv|tasklist|certutil|bitsadmin|chmod|chown|nohup|mkfifo|busybox|socat|"
                  r"python[23]?|perl|php|ruby|telnet|scp")
_ATTACK_WEAK = r"id|ls|cat|pwd|echo|sleep|ping|env|ps|sh|dig|sed|awk|ssh|ftp|mkdir|hostname|xargs|sudo|eval|exec"
_ATTACK_CMD = rf"(?:{_ATTACK_STRONG}|{_ATTACK_WEAK})"


def attack_sql(text):
    """TEXT as an SQL injection hides it: comments (/**/, /*x*/, /*!50000 */ - the last one's words are SQL, the
    others' are none) as the spaces they are for the server, every run of white space (tabs, line breaks, a no-break
    space, a NUL) as one space."""
    if "/*" in text:
        out, position = [], 0
        while True:  # (a scan with find: a regular expression over "/*/*/*..." would be quadratic)
            start = text.find("/*", position)
            end = text.find("*/", start + 2) if start >= 0 else -1
            if end < 0:
                break
            inner = text[start + 2:end]
            out.append(text[position:start])
            out.append(" " + ATTACK_SQL_VERSION.sub("", inner, count=1) + " " if inner[:1] == "!" or inner[:2] == "M!" else " ")
            position = end + 2
        text = "".join(out) + text[position:]
    return ATTACK_SPACES.sub(" ", text)


def attack_sql_forms(text):
    """[text] the ways an injection may spell SQL (attack_sql's form first): with the line comments (-- ..., # ...)
    gone, which is how DROP -- x NEWLINE TABLE users reads; and with what builds a keyword undone - 'DR'+'OP', 'DR'||'OP',
    CONCAT('DR','OP'), CHAR(68,82,79,80), CHR(68)||CHR(82), 0x44524f50 - the joined text. The searched forms are
    of the same length class as TEXT."""
    plain = attack_sql(text)
    forms = [plain]
    if ("--" in plain or "#" in plain) and ("\n" in text or "\r" in text):
        lines = []
        for line in re.split(r"[\r\n]+", text):
            cut = [index for index in (line.find("--"), line.find("#")) if index >= 0]
            lines.append(line[:min(cut)] if cut else line)
        forms.append(attack_sql(" ".join(lines)))
    base = forms[-1]
    low = base.lower()
    if "char" in low or "chr" in low or "0x" in low or "'" in base or '"' in base:
        built = ATTACK_SQL_CHAR.sub(lambda found: "'" + "".join(chr(min(int(n), 255)) for n in found.group(1).split(",")) + "'",
                                    base) if "char" in low or "chr" in low else base
        if "0x" in low:
            built = ATTACK_SQL_HEX.sub(lambda found: "'" + embed_printable(bytes.fromhex(found.group(1))) + "'"
                                       if embed_printable(bytes.fromhex(found.group(1))) else found.group(0), built)
        built = ATTACK_SQL_JOIN.sub("", built)
        if built != base:
            forms.append(built)
    return forms


# -- gates: the patterns that cannot match are not run --
# A pattern is run over the whole text of a request's place (up to ATTACK_PLACE_LIMIT characters, in every form of it), most
# of them in a few hundred nanoseconds a character: 400 ms for a 100 KB body of code. Each pattern below that names words it
# cannot match without (ATTACK_*_GATES: label -> the literals one of which every match contains, lower case) is run only
# where the text has one - on a text that is ASCII, where lower case is what a case-insensitive pattern compares (a
# non-ASCII text goes unfiltered: "\u0131" matches "i" in a regular expression and is no "i" lower cased). A gate only
# ever says "cannot match"; what is found is what the pattern finds (tests/test_attack_gates.py compares the two).
def attack_ascii_low(text):
    """TEXT lower case where a literal found in it says what a case-insensitive pattern would find (TEXT is ASCII), else None."""
    return text.lower() if text.isascii() else None


def attack_gated(low, gates, label):
    """False where the pattern LABEL cannot match the text whose lower case (attack_ascii_low) is LOW."""
    needles = gates.get(label) if low is not None else None
    return needles is None or any(needle in low for needle in needles)


# -- sqli: the read-only patterns of an injection --
ATTACK_SQLI = (
    ("union-select", LazyRegex(r"(?i)\bunion\b\s*(?:all\s+|distinct\s+)?\(?\s*select\b")),
    ("tautology", LazyRegex(
        r"(?i)\b(?:or|and|xor)\b\s*\(?\s*(['\"`]?)(\w{1,30})\1\s*(?:=|like\b)\s*\(?\s*\1\2"
        r"|\b(?:or|and)\s*(['\"])\3\s*=\s*\3"
        r"|\b(?:or|and)\s+\d{1,6}\s*(?:=|<>|!=|<=|>=|<|>)\s*\d{1,6}\b"
        r"|['\"`)]\s*(?:or|and|\|\||&&)\s+(?:true|false|\d{1,6})\s*(?:--|#|/\*|;|$|\))"
        r"|['\"`]\s*\)?\s*(?:or|and|\|\||&&)\s+\(?\s*['\"`]?\w{1,30}['\"`]?\s*(?:=|<|>|\blike\b)")),
    ("comment-terminator", LazyRegex(r"(?i)['\"`)]\s*;?\s*(?:--\s*-?\s*$|#\s*$|/\*\s*$)")),
    ("time-based", LazyRegex(
        r"(?i)\b(?:sleep\s*\(\s*\d+(?:\.\d+)?\s*\)|benchmark\s*\(\s*\d{3,}\s*,|pg_sleep\s*\(\s*\d|waitfor\s+delay\s+['\"]"
        r"|dbms_pipe\s*\.\s*receive_message\s*\(|dbms_lock\s*\.\s*sleep\s*\(|randomblob\s*\(\s*\d{6,}"
        r"|generate_series\s*\(\s*1\s*,\s*\d{6,})")),
    ("error-based", LazyRegex(
        r"(?i)\b(?:extractvalue|updatexml)\s*\(|\bfloor\s*\(\s*rand\s*\(|\bexp\s*\(\s*~\s*\("
        r"|\bconvert\s*\(\s*int\s*,\s*(?:@@|\(\s*select|db_name|user\b|system_user)|\butl_inaddr\s*\.\s*\w+\s*\("
        r"|\bctxsys\s*\.\s*drithsx\b|\bgtid_subset\s*\(|\bxmltype\s*\(\s*chr\b")),
    ("schema-probe", LazyRegex(
        r"(?i)\binformation_schema\s*\.\s*\w+|\bsqlite_master\b|@@(?:version|datadir|hostname|basedir|servername)\b"
        r"|\b(?:sys|master)\s*\.\s*(?:sysobjects|sysdatabases|syslogins|databases|tables|columns)\b|\ball_tables\b"
        r"|\buser_tables\b|\bv\$version\b|\bpg_catalog\s*\.\s*\w+|\bpg_tables\b|\bpg_shadow\b|\bmysql\s*\.\s*user\b")),
    ("boolean-blind", LazyRegex(
        r"(?i)\b(?:and|or)\s*\(?\s*(?:ascii|ord|length|char_length|substr(?:ing)?|mid|count|exists|select)\s*\("
        r"|\bif\s*\(\s*[^,()]{1,60}\s*,\s*(?:sleep|benchmark|\d)|\bcase\s+when\s+[^;]{1,120}?\s+then\s+(?:sleep|\d|'|\(select)")),
    ("order-by-probe", LazyRegex(r"(?i)['\"`)\d]\s*order\s+by\s+\d{1,3}\s*(?:--|#|/\*|;|$)")),
)
ATTACK_SQLI_GATES = {
    "union-select": ("union",), "comment-terminator": ("--", "#", "/*"),
    "time-based": ("sleep", "benchmark", "waitfor", "dbms_", "randomblob", "generate_series"),
    "error-based": ("extractvalue", "updatexml", "floor", "exp", "convert", "utl_inaddr", "ctxsys", "gtid_subset", "xmltype"),
    "schema-probe": ("information_schema", "sqlite_master", "@@", "sys", "master", "all_tables", "user_tables", "v$version",
                     "pg_", "mysql"),
    "boolean-blind": ("and", "or", "if", "case"), "order-by-probe": ("order",)}
ATTACK_SQLI_WORDS = ("or", "and", "union", "sleep", "benchmark", "waitfor", "extractvalue", "updatexml", "floor", "exp", "convert",
                     "information_schema", "sqlite_master", "@@", "sys", "master", "all_tables", "user_tables", "v$version",
                     "pg_", "mysql", "case", "if", "order", "--", "#", "/*", "||", "&&", "xmltype", "ctxsys", "utl_inaddr",
                     "randomblob", "generate_series", "dbms_", "gtid_subset", "xor")


# -- destructive-sql: SQL that changes or destroys data or the database --
ATTACK_DESTRUCTIVE_SQL = (
    ("drop", LazyRegex(r"(?i)\bdrop\s+(?:temporary\s+)?(?:table|database|schema|view|index|trigger|procedure|function|"
                       r"sequence|tablespace|extension|materialized\s+view|aggregate|publication|subscription|collation|"
                       r"foreign\s+(?:table|data\s+wrapper)|event\s+trigger|text\s+search\s+\w+|access\s+method)\b\s*"
                       r"(?:if\s+exists\s+)?[\w$.#@`\"\[]"
                       r"|\bdrop\s+owned\s+by\s+[\w$.\"`]"
                       r"|\bdrop\s+(?:type|domain|rule|policy|server|event|logfile\s+group|language|cast|operator)\s+"
                       r"(?:if\s+exists\s+)?" + _ATTACK_STOP + _ATTACK_ID + r"\s*(?:;|--|#|\)|,|$|cascade\b|restrict\b|on\b|engine\b)")),
    ("truncate", LazyRegex(r"(?i)\btruncate\s+table\s+(?:only\s+)?(?:if\s+exists\s+)?" + _ATTACK_ID + r"(?:\s*,\s*" + _ATTACK_ID + r")*"
                           + _ATTACK_END_TRUNCATE + r"|\btruncate\s+(?:only\s+)?" + _ATTACK_STOP + _ATTACK_ID +
                           r"\s*(?:;|--|\)|$|cascade\b|restart\b|continue\b)")),
    ("delete", LazyRegex(r"(?i)\bdelete\s+(?:(?:low_priority|quick|ignore)\s+)*from(?:\s+|(?=[\"`\[]))" + _ATTACK_STOP + _ATTACK_ID
                         + r"(?:\s*,\s*" + _ATTACK_ID + r")*(?:\s+(?:as\s+)?(?!(?:where|using|limit|order|returning|output|join)\b)[a-z_]\w{0,30})?"
                         + _ATTACK_END_DELETE
                         + r"|\bdelete\s+(?:(?:low_priority|quick|ignore)\s+)*(" + _ATTACK_ID + r")(?:\.\*)?\s+from\s+" + _ATTACK_ID
                         + r"\s*(?:;|--|#|$|\)|\b(?:where|join|inner|left|right|cross|natural|using|limit|order)\b)"
                         + r"|\bdelete\s+" + _ATTACK_ID + r"\.\*\s+from\s+" + _ATTACK_ID)),
    ("alter", LazyRegex(r"(?i)\balter\s+(?:table|database|schema|view|index|sequence|system|procedure|function|tablespace|"
                        r"trigger|event|server)\s+(?:if\s+exists\s+)?[\w$.#@`\"\[]"
                        r"|\brename\s+(?:table|user)\s+(?:if\s+exists\s+)?" + _ATTACK_ID + r"\s+to\s+" + _ATTACK_ID + r"(?=\s*(?:;|--|#|\)|,|$))"
                        + r"|\bcreate\s+(?:or\s+replace\s+)?(?:temporary\s+|temp\s+)?table\s+(?:if\s+not\s+exists\s+)?"
                        + _ATTACK_ID + r"\s*(?:\(|as\s+select\b|like\b)"
                        r"|\bcreate\s+(?:database|schema)\s+(?:if\s+not\s+exists\s+)?" + _ATTACK_ID + r"\s*(?:;|--|#|\)|$)"
                        r"|\bcreate\s+(?:or\s+replace\s+)?(?:aggregate\s+)?function\s+" + _ATTACK_ID
                        + r"\s*(?:\([^)]{0,100}\)\s*)?(?:returns\b|soname\b|language\b|as\s+['$])"
                        r"|\bcreate\s+extension\s+(?:if\s+not\s+exists\s+)?" + _ATTACK_STOP + _ATTACK_ID + r"\s*(?:;|--|#|\)|$|with\b|schema\b)")),
    ("user", LazyRegex(
        r"(?i)\b(?:drop|alter)\s+(?:user|role|login)\s+(?:if\s+exists\s+)?(?:" + _ATTACK_ID + r"|'[^']{1,64}'(?:@'[^']{0,64}')?)(?<!\.)"
        r"\s*(?:;|--|#|@|\)|$|cascade\b|with\b|identified\b|password\b|rename\b|set\b|superuser\b)"
        r"|\bcreate\s+(?:user|role|login)\s+(?:if\s+not\s+exists\s+)?" + _ATTACK_STOP + _ATTACK_STOP_USER +
        r"(?:" + _ATTACK_ID + r"|'[^']{1,64}'(?:@'[^']{0,64}')?)(?<!\.)\s*(?:;|--|#|@|\)|$|identified\b|with\b|password\b|"
        r"superuser\b|createdb\b|login\b|nologin\b|encrypted\b|set\b|from\b)")),
    ("grant", LazyRegex(
        r"(?i)\b(?:grant|revoke)\s+(?:(?:select|insert|update|delete|execute|usage|create|drop|alter|references|trigger|"
        r"file|process|super|reload|shutdown|index)(?:\s*\([^)]{0,80}\))?\s*,?\s*)+(?:on|to|from)\b"
        r"|\b(?:grant|revoke)\s+(?:dba|sysdba|sysadmin|connect|resource|all(?:\s+privileges)?\s+on)\b")),
    ("update", LazyRegex(r"(?i)\bupdate\s+(?:(?:low_priority|ignore|only)\s+)*" + _ATTACK_STOP + _ATTACK_ID
                         + r"(?:\s*,\s*" + _ATTACK_ID + r"){0,4}(?:\s+(?:as\s+)?(?!set\b)\w{1,30})?\s+set(?:\s+|(?=[\"`\[(]))(?:"
                         + _ATTACK_ID + r"\s*=|\([^)]{1,100}\)\s*=)")),
    ("insert", LazyRegex(
        r"(?i)\binsert\s+(?:(?:low_priority|delayed|high_priority|ignore)\s+)*(?:or\s+(?:replace|ignore)\s+)?(?:(?:all|first)\s+)?"
        r"into(?:\s+|(?=[\"`\[]))(?:only\s+)?" + _ATTACK_STOP + _ATTACK_ID + r"\s*(?:\(|values\b|select\b|set\b|default\b|partition\b)"
        r"|\breplace\s+into(?:\s+|(?=[\"`\[]))" + _ATTACK_STOP + _ATTACK_ID + r"\s*(?:\(|values\b|select\b|set\b)"
        r"|\b(?:insert|replace)\s+(?:(?:low_priority|delayed|high_priority|ignore)\s+)*" + _ATTACK_STOP + _ATTACK_ID
        + r"\s*(?:\([^)]{1,200}\)\s*)?(?:values\s*\(|select\s)"
        r"|\bmerge\s+into\s+" + _ATTACK_STOP + _ATTACK_ID + r"(?:\s+(?:as\s+)?\w{1,30})?\s+using\s+\S{1,100}(?:\s+(?:as\s+)?\w{1,30})?\s+on\b")),
    ("admin", LazyRegex(
        r"(?i)\bxp_(?:cmdshell|regwrite|regdeletekey|servicecontrol)\b"
        r"|\bsp_(?:configure|addlogin|addsrvrolemember|adduser|password|makewebtask|oacreate|oamethod|addextendedproc|"
        r"execute_external_script)\b|\bset\s+global\s+\w+\s*=|\bpg_(?:terminate_backend|reload_conf|rotate_logfile)\s*\("
        r"|\bdbms_scheduler\s*\.\s*create_job|\bsys_exec\s*\(|\bsys_eval\s*\(|\bload_extension\s*\("
        r"|\bset\s+password\s+for\s+(?!the\b)['\"`]?[\w.-]{1,64}['\"`]?(?:@|\s*=)|\bflush\s+privileges\b|\bexec(?:ute)?\s+master\s*\.\s*\.\s*xp_")),
    ("file", LazyRegex(
        r"(?i)\binto\s+(?:out|dump)file\b|\bload\s+data\s+(?:local\s+)?infile\b|\bcopy\b[^;]{0,200}?\b(?:to|from)\s+program\s*['\"$]"
        r"|\bcopy\b[^;]{0,200}?\bto\s+['\"]/|\blo_(?:export|import)\s*\(|\battach\s+database\b")),
    ("shutdown", LazyRegex(
        r"(?i)(?:[;'\")]|--)\s*shutdown\s*(?:with\s+nowait\b|immediate\b|abort\b|transactional\b|normal\b|;|--|#|$)"
        r"|\bshutdown\s+(?:with\s+nowait|immediate|abort|transactional)\b")),
)
ATTACK_WHERE = LazyRegex(r"(?i)\bwhere\b")
ATTACK_SQL_WORDS = ("drop", "truncate", "delete", "alter", "user", "role", "login", "grant", "revoke", "update", "insert",
                    "replace", "xp_", "sp_", "global", "pg_", "dbms_", "sys_", "load_extension", "outfile", "dumpfile",
                    "infile", "copy", "lo_", "attach", "shutdown", "rename", "create", "merge", "flush", "password", "exec")


def attack_sqli(text):
    """[(label, start, end)] the read-only SQL injection patterns in TEXT (attack_sql's form of it): a tautology
    (' OR 1=1), a comment that ends the statement, UNION SELECT, a time delay, an error-raising function, a probe of
    the schema, a blind comparison, ORDER BY n."""
    low = text.lower()
    if not any(word in low for word in ATTACK_SQLI_WORDS):
        return []
    found, ascii_low = [], low if text.isascii() else None
    for label, pattern in ATTACK_SQLI:
        if not attack_gated(ascii_low, ATTACK_SQLI_GATES, label):
            continue
        match = pattern.search(text)
        if match:
            found.append((label, match.start(), match.end()))
    return found


def attack_destructive_sql(text):
    """[(label, start, end)] the SQL in TEXT (attack_sql's form of it) that changes or destroys data or the database:
    DROP, TRUNCATE, DELETE FROM, ALTER, CREATE/DROP/ALTER USER, GRANT/REVOKE, UPDATE ... SET ("update-with-where" where
    a WHERE follows in the same statement, else "update"), INSERT INTO, xp_cmdshell and sp_configure, INTO OUTFILE and
    DUMPFILE, LOAD DATA, COPY ... TO PROGRAM, SHUTDOWN. A keyword alone is no finding: the words after it make the
    statement ("delete from the list" is English)."""
    low = text.lower()
    if not any(word in low for word in ATTACK_SQL_WORDS):
        return []
    found = []
    for label, pattern in ATTACK_DESTRUCTIVE_SQL:
        match = pattern.search(text)
        if not match:
            continue
        if label == "update":
            tail = text[match.end():match.end() + 400].split(";", 1)[0]
            label = "update-with-where" if ATTACK_WHERE.search(tail) else "update"
        found.append((label, match.start(), match.end()))
    return found


# -- xss --
ATTACK_XSS = (
    ("script-tag", LazyRegex(r"(?i)<\s*/?\s*script\b")),
    ("svg-onload", LazyRegex(r"(?i)<\s*svg\b[^>]{0,300}?[\s/\"'`]on" + _ATTACK_EVENTS + r"\s*=")),
    ("event-handler", LazyRegex(
        r"(?i)<[a-z][\w:-]*(?:[^>]{0,300}?[\s/\"'`])?on" + _ATTACK_EVENTS + r"\s*=|[\"'`][\s/]+(?:[\w:-]{1,30}(?:\s*=\s*(?:\"[^\"]{0,100}\"|'[^']{0,100}'|[^\s>\"']{0,100}))?[\s/]+){0,4}on"
        + _ATTACK_EVENTS + r"\s*=\s*[\"'`]?[\w$.(]|[\"'`]on" + _ATTACK_EVENTS + r"\s*=\s*[\"'`]?[\w$.(]")),
    ("javascript-url", LazyRegex(
        r"(?i)(?:^|[\s\"'=(<>`])(?:j[\t\n\r\x00]*a[\t\n\r\x00]*v[\t\n\r\x00]*a[\t\n\r\x00]*s[\t\n\r\x00]*c[\t\n\r\x00]*r"
        r"[\t\n\r\x00]*i[\t\n\r\x00]*p[\t\n\r\x00]*t|vbscript|livescript)[\t\n\r\x00 ]*:[\t\n\r\x00 ]*"
        r"(?:[a-z_$][\w$.]*[\t\n\r ]*\(|alert|eval|document|window|void|top\.|self\.|location|fetch|//|/\*|[`'\"(]|\d)"
        r"|\bdata\s*:\s*text/html\b|\bdata\s*:\s*image/svg\+xml\b[^\"'>]{0,40}?[,;]")),
    ("html-injection", LazyRegex(
        r"(?i)<\s*(?:iframe|object|embed|applet|meta|base|link|form|img|video|audio|body|math|details|marquee|input|"
        r"isindex|style)\b[^>]{0,300}?(?:\bsrcdoc\s*=|\b(?:src|href|data|action|formaction|background)\s*=\s*[\"'`]?\s*"
        r"(?:javascript|vbscript|data)\s*:|http-equiv\s*=\s*[\"'`]?refresh|expression\s*\(|@import\b)"
        r"|<\s*(?:img|video|audio|source|body|input)\b[^>]{0,200}?\bsrc\s*=\s*[\"'`]?(?:x|1|0|#|/x)[\"'`]?[\s/][^>]{0,80}?on\w+\s*=")),
    ("js-call", LazyRegex(
        r"(?i)(?<![\w.$])(?:alert|prompt|confirm)\s*(?:\(|`)\s*(?:\d{1,6}|[`'\"][^`'\")]{0,40}[`'\"]|document\.(?:cookie|domain)"
        r"|window\.\w+)?\s*(?:\)|`)|\bdocument\.(?:cookie|location|write)\b[^\n]{0,40}?(?:=|\()|\bString\.fromCharCode\s*\(\s*\d")),
    ("polyglot", LazyRegex(r"(?i)javascript:\s*/\*|--!>\s*[<\\]|\*/\s*/\*[\s\S]{0,40}?\*/\s*\(|'\s*\)\s*;\s*alert\s*\(")),
)
ATTACK_XSS_GATES = {
    "script-tag": ("script",), "svg-onload": ("svg",), "js-call": ("alert", "prompt", "confirm", "document.", "fromcharcode"),
    "polyglot": ("javascript:", "--!>", "*/", "alert")}
ATTACK_XSS_WORDS = ("<", "javascript", "vbscript", "livescript", "data:", "alert", "prompt", "confirm", "document.", "fromcharcode",
                    "on", "--!>", "expression")


def attack_xss(text):
    """[(label, start, end)] the cross-site scripting payloads in TEXT: a script tag, an event handler attribute (in a
    tag, or after a quote that breaks out of an attribute), svg with one, a javascript: URL (with tabs and line breaks
    inside), an element that loads a URL or code (iframe srcdoc, img src=x onerror, meta refresh ...), alert()/prompt()/
    confirm() with a harmless argument, a polyglot."""
    low = text.lower()
    if not any(word in low for word in ATTACK_XSS_WORDS):
        return []
    found, ascii_low = [], low if text.isascii() else None
    for label, pattern in ATTACK_XSS:
        if not attack_gated(ascii_low, ATTACK_XSS_GATES, label):
            continue
        match = pattern.search(text)
        if match:
            found.append((label, match.start(), match.end()))
    if any(label == "svg-onload" for label, _, _ in found):
        found = [item for item in found if item[0] != "event-handler" or "svg" not in text[item[1]:item[2]].lower()]
    return found


# -- path traversal --
ATTACK_TRAVERSAL = (
    ("dot-dot", LazyRegex(r"(?<![\w.-])\.\.\.*(?:[/\\]|;/)|(?:(?<=[/\\])|^)\.\.\Z")),
    ("sensitive-file", LazyRegex(
        r"(?i)(?:^|[^\w])(?:/etc/(?:passwd|shadow|group|gshadow|hosts|hostname|issue|sudoers|fstab|crontab|motd|os-release|"
        r"shells|resolv\.conf|environment|ssh/|ssl/private|mysql/|apache2/|nginx/)"
        r"|/proc/(?:self|\d{1,7})/(?:environ|cmdline|maps|status|fd|cwd|mem|root|exe)|/proc/(?:version|cpuinfo|net/)"
        r"|/var/log/|/root/\.|/home/[^/\s]{1,32}/\.(?:ssh|bash_history|aws|netrc|gnupg)|/\.htpasswd|/\.htaccess)"
        r"|\.ssh/(?:id_[a-z0-9]+|authorized_keys)|/\.git/(?:config|HEAD)\b|WEB-INF/web\.xml|\bwp-config\.php\b"
        r"|(?:^|[^\w])(?:[a-z]:)?[/\\]{1,4}(?:windows|winnt)[/\\]{1,4}(?:win\.ini|system\.ini|system32[/\\]{1,4}(?:config|drivers)|repair[/\\]{1,4}sam)"
        r"|\b(?:boot|win)\.ini\b|\binetpub[/\\]|/etc/master\.passwd|/\.env\b|\.aws/credentials|\.ht(?:access|passwd)\b")),
    ("wrapper", LazyRegex(r"(?i)\b(?:php://(?:filter|input|fd|memory)|expect://|zip://|phar://|glob://|"
                          r"data://text/plain|file:///)|(?<![\w\\:])\\\\[\w.$-]{1,100}\\[\w$]")),
    ("null-byte", LazyRegex(r"\x00")),
)


ATTACK_TRAVERSAL_GATES = {
    "dot-dot": ("..",),
    "sensitive-file": ("/etc/", "/proc/", "/var/log/", "/root/.", "/home/", ".ht", ".ssh/", "/.git/", "web-inf/web.xml",
                       "wp-config.php", "windows", "winnt", ".ini", "inetpub", "/.env", ".aws/credentials"),
    "wrapper": ("://", "\\\\")}
ATTACK_PATH_DOTS = LazyRegex(r"/(?:\./|/)+")
ATTACK_SLASHES = {0x2215: "/", 0x2044: "/", 0x29f8: "/", 0xff0f: "/", 0x2216: "\\", 0x29f5: "\\", 0xff3c: "\\"}


def attack_traversal(text):
    """[(label, start, end)] in TEXT (a form of one place): ../ in any spelling (..\\, ....//, ..;/ - the encodings are
    undone before), an absolute path to a sensitive file (/etc/passwd, /proc/self/environ, win.ini, ...), a file wrapper
    (php://filter, expect://), a NUL byte."""
    found, low = [], attack_ascii_low(text)
    for label, pattern in ATTACK_TRAVERSAL:
        if not attack_gated(low, ATTACK_TRAVERSAL_GATES, label):
            continue
        match = pattern.search(text)
        if match:
            found.append((label, match.start(), match.end()))
    return found


def attack_flat_forms(text):
    """[text] TEXT, and as a path is read: /etc/./passwd and /etc//passwd are /etc/passwd; U+2215 and U+2216 are slashes
    to IIS."""
    if "/" not in text and "\\" not in text and "\u2215" not in text and "\u2216" not in text:
        return [text]
    flat = ATTACK_PATH_DOTS.sub("/", text.translate(ATTACK_SLASHES))
    return [text, flat] if flat != text else [text]


def attack_shell_forms(text):
    """[text] TEXT, and as the shell reads it (attack_shell) where that differs."""
    shell = attack_shell(text)
    return [text, shell] if shell != text else [text]


# -- command injection --
ATTACK_COMMANDS = (
    ("separator-command", LazyRegex(
        r"(?i)(?:;|&&|\|\||\|(?!\s*\|)|\n|\r)(?=(?P<gap>\s{0,64}))(?P=gap)(?:sudo\s+)?(?:" + _ATTACK_CMD.replace("|id|", "|id(?!=)|") +
        r")(?=\s|$|[;|&)`'\"<>])(?!\s*\|(?!\|))|(?:^|[;&|\s])(?:sh|bash|zsh)\s+-c\s")),
    ("command-substitution", LazyRegex(r"(?i)\$\(\s*" + _ATTACK_CMD + r"(?=[\s)])|(?<!``)`\s*" + _ATTACK_CMD + r"(?=[\s`])")),
    ("reverse-shell", LazyRegex(
        r"(?i)\b(?:nc|ncat|netcat)\b[^\n;|]{0,40}?\s-[a-z]*e\b|/dev/(?:tcp|udp)/[\w.\[\]-]+/\d|\bbash\s+-i\b|\bsh\s+-i\b"
        r"|\bmkfifo\b|\bsocat\b[^\n]{0,80}?\bexec\b|\bpython[23]?\s+-c\s+['\"]?import\s+(?:socket|pty|os)"
        r"|\bperl\s+-e\s+['\"]?use\s+socket|\bphp\s+-r\b[^\n]{0,60}?fsockopen"
        r"|\bpowershell\b[^\n]{0,80}?(?:-enc(?:odedcommand)?\b|downloadstring|\biex\b|invoke-expression)"
        r"|\b(?:curl|wget)\b[^\n|]{0,200}?\|\s*(?:ba|z)?sh\b")),
    ("shell-evasion", LazyRegex(
        r"(?i)\$\{?IFS\b\}?|\{(?:cat|ls|id|whoami|nc|curl|wget),[^}]{0,60}\}|\$'\\x[0-9a-f]{2}|\bwh['\"]{2}oami\b"
        r"|\bc['\"]{2}at\s|\bca\\t\s")),
    # (the commands that begin with a word share one \b in front: the regular expression engine then skips, by the first
    # letter, a position no command begins at - the alternatives each with a \b of their own cost twice as much on prose)
    ("destructive-commands", LazyRegex(r"(?i)\b(?:" + "|".join((
        r"rm\s+(?:-[-\w]+\s+)*-(?:[a-z]*r[a-z]*|-recursive)\b", r"mkfs(?:\.\w+)?\b",
        r"dd\s+(?:[^\n|;&]{0,60}\s)?(?:if|of)=\s*/", r"shred\s+-", r"shred\s+(?:-\w+\s+)*[/~*]", r"wipefs\b",
        r"fdisk\s+/dev",
        r"chmod\s+(?:-\w+\s+)*[0-7]{3,4}\s+/(?:\s|$|[;&|])", r"chmod\s+-R\s+\d+\s+/", r"chmod\s+(?:-\w+\s+)*0{3,4}\s+/",
        r"chown\s+-R\s+\S+\s+/(?:\s|$|\*|[;&|])",
        r"shutdown\s+(?:-[a-zA-Z]|now\b|/[sr]\b)", r"(?:tel)?init\s+[06]\b", r"systemctl\s+(?:poweroff|halt|reboot)\b",
        r"format\s+[a-z]:", r"del\s+(?:/[fsqa]\s*)+", r"del\s+(?:/\w+\s+)*[a-z]:\\", r"erase\s+/[fsqa]\b",
        r"rd\s+/s\b", r"rmdir\s+/s\b", r"reg\s+delete\b", r"sc\s+delete\b", r"net\s+user\s+\S+\s+/delete\b",
        r"vssadmin\s+delete\b", r"wevtutil\s+cl\b", r"cipher\s+/w\b", r"bcdedit\s+/delete\b", r"diskpart\b",
        r"kill\s+-9\s+(?:-1|1)\b", r"killall\s+-9\b", r"killall5\b", r"pkill\s+-9\b",
        r"userdel\b", r"deluser\b", r"delgroup\b", r"groupdel\b", r"passwd\s+-d\b", r"crontab\s+-r\b",
        r"iptables\s+-[FXP]\b", r"ufw\s+(?:disable|reset)\b", r"nft\s+flush\b", r"setenforce\s+0\b",
        r"truncate\s+-s\s*0\b", r"remove-item\b[^\n]{0,60}-recurse",
        r"(?<!git )(?<!svn )(?<!hg )(?<!bzr )(?<!docker )(?<!podman )rm\s+(?:-[-\w]+\s+)*(?!/tmp/)(?!\*\.(?:o|obj|a|lo|pyc|class|log|tmp|swp|orig|rej)(?:\s|$|[;&|)`'\"]))[/~*]",
        r"(?:unlink|rmdir)\s+(?:-[-\w]+\s+)*(?!/tmp/)[/~*]",
        r"mv\s+(?:-\S+\s+)*(?:/|/(?:etc|bin|sbin|lib64?|usr|boot|root|home|var|opt)/?)\s+\S",
        r"find\b[^\n|;&]{0,200}?(?:\s-delete\b|\s-exec(?:dir)?\s+(?:rm|shred|unlink)\b)",
        r"xargs\b[^\n|;&]{0,40}?\b(?:rm|shred|unlink|rmdir)\b",
        r"(?:python[23]?|perl|ruby|php|node|nodejs|lua)\s+-[ecr]\b[^\n]{0,200}?(?:rmtree|unlink|os\.remove|os\.rmdir|rm_rf|"
        r"rmSync|rimraf|fs\.rm|fs\.unlink|rmdir|\brm\s+-)",
        r"flush(?:all|db)\b", r"kubectl\s+delete\b", r"terraform\s+destroy\b", r"aws\s+s3\s+(?:rm|rb)\b",
        r"gsutil\s+rm\b", r"docker\s+(?:system\s+prune|volume\s+(?:rm|prune)|rm\s+-\w*f)", r"git\s+clean\s+-\w*f",
        r"git\s+push\s+[^\n]{0,60}--force\b", r"rsync\b[^\n]{0,100}?--delete\b")) + r")"
        + "|" + "|".join((
            r"(?<!\w)(\w{1,20}|:)\s*\(\)\s*\{\s*(?::|\1)\s*\|\s*(?::|\1)\s*&\s*\}",
            r">\s*/dev/(?:sd[a-z]|nvme\d|hd[a-z]|vd[a-z])",
            r"(?<![\w\"'/>=-])>\s*/(?:etc|boot|bin|sbin|lib|lib64|usr|root|opt|srv|var/log|var/www|home)/\S",
            r"(?:[;&|`(\n]|\$\()(?=(?P<wait>\s{0,64}))(?P=wait)(?:sudo\s+)?(?:poweroff|halt|reboot)(?:\s|$|;)",
            r"^\s*(?:sudo\s+)?(?:poweroff|halt|reboot)\s*$"))))
)
# Gates (see attack_gated): command-substitution needs "$(" or a backtick. The two long alternations of command words are
# run where the text has a word one of their alternatives begins with - every one of them is a whole word (a \\b before it, a
# \\s, \\b or "." after it: ATTACK_WORD finds the words of the lower case text) - or the other text they look for: a
# "/dev/" (reverse-shell), "()" (a fork bomb), a ">" before a "/" (destructive-commands' writes into a device or /etc).
ATTACK_WORD = LazyRegex(r"[a-z0-9_]+")
ATTACK_REDIRECT = LazyRegex(r">\s*/")
ATTACK_COMMAND_GATES = {"command-substitution": ("$(", "`")}
ATTACK_COMMAND_FIRST_WORDS = {
    "reverse-shell": frozenset(("nc", "ncat", "netcat", "bash", "sh", "mkfifo", "socat", "python", "python2", "python3", "perl",
                                "php", "powershell", "curl", "wget")),
    "destructive-commands": frozenset((
        "rm", "mkfs", "dd", "shred", "wipefs", "fdisk", "chmod", "chown", "shutdown", "init", "telinit", "systemctl", "format",
        "del", "erase", "rd", "rmdir", "reg", "sc", "net", "vssadmin", "wevtutil", "cipher", "bcdedit", "diskpart", "kill",
        "killall", "killall5", "pkill", "userdel", "deluser", "delgroup", "groupdel", "passwd", "crontab", "iptables", "ufw",
        "nft", "setenforce", "truncate", "remove", "unlink", "mv", "find", "xargs", "python", "python2", "python3", "perl",
        "ruby", "php", "node", "nodejs", "lua", "flushall", "flushdb", "kubectl", "terraform", "aws", "gsutil", "docker", "git",
        "rsync", "poweroff", "halt", "reboot"))}
ATTACK_COMMAND_GATES_OR = {"reverse-shell": ("/dev/",), "destructive-commands": ("()",)}


def attack_command_may(label, low, words):
    """False where the pattern LABEL of ATTACK_COMMANDS cannot match the ASCII text whose lower case is LOW. WORDS: [] before
    the first call, then [the set of the words of LOW] (kept across the calls of one text)."""
    if label in ATTACK_COMMAND_GATES:
        return any(needle in low for needle in ATTACK_COMMAND_GATES[label])
    first = ATTACK_COMMAND_FIRST_WORDS.get(label)
    if first is None:
        return True
    if not words:
        words.append(set(ATTACK_WORD.findall(low)))
    return (not words[0].isdisjoint(first) or any(needle in low for needle in ATTACK_COMMAND_GATES_OR.get(label, ()))
            or (label == "destructive-commands" and ATTACK_REDIRECT.search(low) is not None))


ATTACK_COMMAND_WORDS = (";", "&&", "||", "|", "\n", "\r", "`", "$(", "nc", "/dev/", "bash", "sh -", "mkfifo", "socat", "python", "perl",
                        "php", "powershell", "curl", "wget", "ifs", "{", "rm ", "mkfs", "dd ", "shred", "wipefs", "fdisk",
                        ":()", "chmod", "poweroff", "halt", "reboot", "shutdown", "init ", "systemctl", "format", "del ",
                        "rd ", "rmdir", "kill", "userdel", "crontab", "iptables", "truncate", "remove-item", "wh''", "()",
                        "unlink", "mv ", "> /", ">/", "find ", "xargs", "node", "ruby", "lua", "flush", "kubectl", "terraform",
                        "aws ", "gsutil", "docker", "git ", "rsync", "reg ", "sc ", "net ", "vssadmin", "wevtutil", "cipher",
                        "bcdedit", "diskpart", "erase", "deluser", "delgroup", "groupdel", "passwd", "ufw", "nft", "setenforce",
                        "chown", "$", "'", '"', "\\")
ATTACK_SHELL_ANSI = LazyRegex(r"\$'((?:[^'\\\n]|\\.){0,300})'")
ATTACK_SHELL_ESCAPE = LazyRegex(r"\\x([0-9a-fA-F]{1,2})|\\([0-7]{1,3})|\\u([0-9a-fA-F]{4})|\\(.)", re.S)
ATTACK_SHELL_IFS = LazyRegex(r"\$\{IFS[^}]{0,20}\}|\$IFS(?:\$\d)?")
ATTACK_SHELL_EMPTY = LazyRegex(r"\$(?:\{[A-Za-z_][A-Za-z0-9_]{0,30}\}|[@*]|\d|\(\s*(?:true|:|false)?\s*\))|(?<!`)`\s*(?:true|:)?\s*`(?!`)|\$\{[@*]\}|\$\{\}")
ATTACK_SHELL_ECHO = LazyRegex(r"\$\(\s*(?:echo|printf)\s+(?:-\w+\s+)*['\"]?([\w./=-]{1,100})['\"]?\s*\)"
                              r"|`\s*(?:echo|printf)\s+['\"]?([\w./=-]{1,100})['\"]?\s*`")
ATTACK_SHELL_ASSIGN = LazyRegex(r"(?:^|[;&|\s])([A-Za-z_]\w{0,20})=['\"]?([\w./-]{0,60})['\"]?(?=[;&|\s]|$)")
ATTACK_SHELL_VAR = LazyRegex(r"\$(?:\{(\w{1,21})\}|(\w{1,21}))")
ATTACK_SHELL_BRACE = LazyRegex(r"\{([^{}\s,]{1,200}(?:,[^{}\s,]{0,200}){1,30})\}")
ATTACK_SHELL_CHARS = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v", "e": "\x1b"}


def attack_shell(text):
    """TEXT as a shell reads it, where that differs from how it is written: $'\\x72m' (ANSI-C quoting) decoded, r''m, r\\m,
    "rm" and 'rm' without their quotes, ${IFS} and $IFS$9 as spaces, an unset or empty expansion in a word (r$@m, r${u}m,
    r$()m, r``m) gone, a variable the text sets itself ($a, with a=rm before), $(echo rm), and {rm,-rf,/} as the
    words it stands for. TEXT itself where none of these is in it."""
    if not any(mark in text for mark in "$'\"\\{`"):
        return text

    def one(item):
        if item.group(1):
            return chr(int(item.group(1), 16))
        if item.group(2):
            return chr(int(item.group(2), 8) % 256)
        if item.group(3):
            return chr(int(item.group(3), 16))
        return ATTACK_SHELL_CHARS.get(item.group(4), item.group(4))
    if "$'" in text:
        text = ATTACK_SHELL_ANSI.sub(lambda found: ATTACK_SHELL_ESCAPE.sub(one, found.group(1)), text)
    text = ATTACK_SHELL_IFS.sub(" ", text)
    text = ATTACK_SHELL_ECHO.sub(lambda found: found.group(1) or found.group(2), text)
    if "=" in text and "$" in text:
        names = dict(ATTACK_SHELL_ASSIGN.findall(text)[:16])
        if names:
            text = ATTACK_SHELL_VAR.sub(lambda found: names.get(found.group(1) or found.group(2), found.group(0)), text)
    text = ATTACK_SHELL_EMPTY.sub("", text)
    text = text.replace("\\\r\n", "").replace("\\\n", "")
    text = ATTACK_SHELL_ESCAPE.sub(lambda found: found.group(4) if found.group(4) is not None else found.group(0), text)
    text = text.replace("'", "").replace('"', "")
    if "{" in text:
        text = ATTACK_SHELL_BRACE.sub(lambda found: found.group(1).replace(",", " "), text)
    return text


def attack_commands(text):
    """[(label, start, end)] in TEXT: a shell separator followed by a command (;id, |whoami, && curl, a new line and a
    command), a command in `...` or $(...), a reverse shell (nc -e, bash -i, /dev/tcp/H/P, curl | sh), shell evasion
    (${IFS}, {cat,/etc/passwd}), and - as their own label, "destructive-commands" - rm -r, mkfs, dd if=/of=, a fork bomb,
    shutdown/reboot/halt after a separator, chmod -R 777 /, format c:, find -delete, and the like. A command word alone is
    no finding. (The search is also made in TEXT as the shell reads it: attack_shell_forms.)"""
    low = text.lower()
    spaced = ATTACK_SPACES.sub(" ", low)  # ("rm<TAB>-rf" is "rm -rf")
    if not any(word in low or word in spaced for word in ATTACK_COMMAND_WORDS):
        return []
    found, ascii_low, words = [], attack_ascii_low(text), []
    for label, pattern in ATTACK_COMMANDS:
        if ascii_low is not None and not attack_command_may(label, ascii_low, words):
            continue
        match = pattern.search(text)
        if match:
            found.append((label, match.start(), match.end()))
    return found


ATTACK_DETECTORS = {"xss": attack_xss, "sqli": attack_sqli, "path-traversal": attack_traversal,
                    "command-injection": attack_commands, "destructive-sql": attack_destructive_sql}


def attack_http(method, target, headers, post_paths=True, fields=()):
    """[(label, where)] what the request's METHOD and TARGET say about a destructive HTTP request: DELETE, PUT, PATCH
    ("delete", "put", "patch"), WebDAV's PROPFIND, MOVE, COPY, MKCOL, PROPPATCH, LOCK ("webdav"), the same asked through a
    method override header (X-HTTP-Method-Override: DELETE), a _method parameter of the query or - in FIELDS, the
    (name, value) pairs of the form or JSON body - of the body, and - where POST_PATHS - a POST to a path one of whose
    segments begins with delete, remove, destroy, drop, purge, wipe, truncate or erase ("post-paths")."""
    found, method = [], str(method or "").upper()
    if method in ATTACK_HTTP_METHODS:
        found.append((ATTACK_HTTP_METHODS[method], "method"))
    overrides = [(f"header {name.lower()}", value) for name, value in headers if name.lower() in ATTACK_METHOD_HEADERS]
    path, _, query = str(target).partition("?")
    actions = []
    for item in query.split("#")[0].replace(";", "&").split("&")[:ATTACK_PARAMS]:
        name, _, value = item.partition("=")
        name = urllib.parse.unquote_plus(name).strip().lower()
        if name in ATTACK_METHOD_PARAMS:
            overrides.append((f"query {name}", urllib.parse.unquote_plus(value)))
        elif name in ATTACK_ACTION_PARAMS:
            actions.append((f"query {name}", urllib.parse.unquote_plus(value)))
    for name, value in fields:
        (overrides if name in ATTACK_METHOD_PARAMS else actions).append((f"body {name}", value))
    if post_paths and method == "POST":
        for where, value in actions:
            if ATTACK_DELETE_SEGMENT.match(str(value).strip()) and not attack_looks_only(str(value).strip()):
                found.append(("post-paths", where))
                break
    for where, value in overrides:
        for word in str(value).split(",")[:4]:  # ("DELETE, GET": a list is read by some servers)
            label = ATTACK_HTTP_METHODS.get(word.strip().upper())
            if label:
                found.append((label, where))
                break
    if post_paths and method == "POST":
        text = path.split("#")[0]
        for _ in range(3):  # (a path encoded twice is one to a server that decodes twice)
            decoded = urllib.parse.unquote(text)
            if decoded == text:
                break
            text = decoded
        segments = text.replace("\\", "/").split("/")[:64]
        if any(ATTACK_DELETE_SEGMENT.search(segment) and not attack_looks_only(segment, segments[index + 1:])
               for index, segment in enumerate(segments)):
            found.append(("post-paths", "path"))
    return found


ATTACK_LOOKING_WORDS = frozenset({"preview", "check", "validate", "validation", "info", "status", "estimate", "options",
                                  "help", "form", "page", "dryrun"})
ATTACK_UI_WORDS = frozenset({"down", "zone", "in", "off"})


def attack_looks_only(segment, following=()):
    """The path SEGMENT (it begins with delete, remove, drop ...; FOLLOWING: the segments after it) names something that
    only looks or is no data at all: its last word is preview, check, info, status ... (delete-preview, purge-cache-status,
    deleteUserPreview, delete-dry-run), the one segment after it is such a word (/delete/preview), or it is a user
    interface's drop-down, drop-zone. delete-all, remove-item, purge-cache and delete-preview-and-run still delete."""
    words = [word.lower() for word in re.split(r"[-_.]+|(?<=[a-z0-9])(?=[A-Z])", segment) if word]
    if len(words) > 1 and (words[-1] in ATTACK_LOOKING_WORDS or words[-2:] == ["dry", "run"]
                           or words[0] == "drop" and words[1] in ATTACK_UI_WORDS):
        return True
    return len(following) == 1 and following[0].lower().replace("-", "").replace("_", "") in ATTACK_LOOKING_WORDS | {"dryrun"}


def attack_unquote(text):
    """TEXT percent-decoded (as UTF-8; the overlong spellings of . / \\ that a lenient decoder takes - %c0%ae, %c0%af - as
    what they stand for)."""
    if "%" not in text:
        return text
    raw = urllib.parse.unquote_to_bytes(text)
    for bad, good in ATTACK_OVERLONG:
        if bad in raw:
            raw = raw.replace(bad, good)
    return raw.decode("utf-8", "replace")


def attack_unescaped(text):
    """TEXT with the escapes undone that a script, a JSON string or an HTML attribute reads: \\uXXXX, \\xNN, %uXXXX, &#NN;,
    &#xNN; and the HTML entities of ATTACK_ENTITIES (&lt; &colon; ...)."""
    if "\\" not in text and "%u" not in text and "&" not in text:
        return text

    def one(found):
        number = int(found.group(found.lastindex), 10 if found.lastindex == 5 else 16)
        return chr(number) if 0 < number < 0x110000 else "\x00" if number == 0 else ""
    text = ATTACK_ESCAPE.sub(one, text)
    return ATTACK_ENTITY.sub(lambda found: ATTACK_ENTITIES[found.group(1).lower()], text) if "&" in text else text


def attack_runs(base):
    """(base64, hex): the base64 and the hex runs of BASE (a form of a place) that decode to text, each as the decoded
    runs joined by line breaks - all of them (at most EMBED_RUN_LIMIT of each), so that decoys in front push none out -
    "" where there is none."""
    decoded = []
    for run in ATTACK_BASE64.findall(base)[:EMBED_RUN_LIMIT]:
        padded = run.rstrip("=").replace("-", "+").replace("_", "/")
        try:
            # (binascii as base64.b64decode calls it, without its wrapper: the run is ASCII, ATTACK_BASE64)
            found = embed_printable(binascii.a2b_base64(padded + "=" * (-len(padded) % 4)))
        except (ValueError, binascii.Error):
            continue
        if found:
            decoded.append(found)
    hexed = []
    for run in ATTACK_HEX.findall(base)[:EMBED_RUN_LIMIT]:
        try:
            found = embed_printable(bytes.fromhex(run))
        except ValueError:
            continue
        if found:
            hexed.append(found)
    return "\n".join(decoded)[:ATTACK_PLACE_LIMIT], "\n".join(hexed)[:ATTACK_PLACE_LIMIT]


def attack_forms(text):
    """[(encoding, text)] the ways TEXT may carry a payload: as it is; percent-decoded once to EMBED_LEVELS times
    ("percent", "percent-2" ...); with "+" read as a space ("plus"); with the script, JSON and HTML escapes undone
    ("escaped"); as an application that normalizes reads it ("unicode": full-width letters ...); and the base64 and hex
    runs of the plain and the fully percent-decoded form that decode to text ("base64", "hex"; a decoded run percent-decoded
    once more, and base64 inside base64). At most ATTACK_FORMS."""
    forms, seen = [("", text)], {text}

    def add(name, found):
        if found and found not in seen and len(forms) < ATTACK_FORMS:
            seen.add(found)
            forms.append((name, found))
    current, last = text, ""
    for level in range(1, EMBED_LEVELS + 1):
        decoded = attack_unquote(current)
        if decoded == current:
            break
        last = "percent" if level == 1 else f"percent-{level}"
        add(last, decoded)
        current = decoded
    bases = [("", text)] + ([(last, current)] if current != text else [])
    for name, base in bases:
        if "+" in base:
            add(f"{name}+plus" if name else "plus", base.replace("+", " "))
    for name, base in list(forms)[:6]:
        add(f"{name}+escaped" if name else "escaped", attack_unescaped(base))
    for name, base in list(forms)[:8]:
        if not base.isascii():
            add(f"{name}+unicode" if name else "unicode", attack_unicode(base))
    for name, base in bases:
        encoded, hexed = attack_runs(base)
        if encoded:
            add(f"{name}+base64" if name else "base64", encoded)
            add("base64+percent", attack_unquote(encoded))
            again, _ = attack_runs(encoded)
            add("base64+base64", again)
        add("hex", hexed)
    return forms


class AttackScan:
    """What one request's search for the attack patterns holds: WANTED (detector names: ATTACK_DETECTORS), the findings
    ([{"category", "label", "where", "param", "encoding", "excerpt"}], at most ATTACK_FOUND, none twice; COUNT all), the
    characters left of ATTACK_SCAN_LIMIT, the time left (ATTACK_TIME_LIMIT) and TRUNCATED: why a part of the request was
    not searched (None where all was)."""

    def __init__(self, wanted, clock=time.monotonic, limit=ATTACK_TIME_LIMIT):
        self.wanted, self.found, self.count, self.truncated, self.stopped = tuple(sorted(wanted)), [], 0, None, False
        self.budget, self.clock, self.deadline = ATTACK_SCAN_LIMIT, clock, clock() + limit
        self.keys = set()

    def done(self):
        """No more is searched: the time or the characters are used up."""
        if not self.stopped and self.clock() > self.deadline:
            self.stopped, self.truncated = True, "time"
        return self.stopped

    def text(self, text, where, param=None):
        """Search TEXT (a place of the request: WHERE, a parameter PARAM) in every form of attack_forms; a long one in
        pieces of ATTACK_PLACE_LIMIT characters (each overlapping the last by 512), as far as the limits go."""
        start = 0
        while text and start < len(text) and not self.done():
            if self.budget <= 0:
                self.stopped, self.truncated = True, self.truncated or "size"
                return
            piece = text[start:start + min(ATTACK_PLACE_LIMIT, self.budget)]
            self.budget -= len(piece)
            self.piece(piece, where, param)
            start += len(piece) - 512 if start + len(piece) < len(text) and len(piece) > 512 else len(piece)
            if start < len(text) and self.budget <= 0:
                self.stopped, self.truncated = True, self.truncated or "size"

    def piece(self, text, where, param):
        """Search the TEXT of one piece of a place."""
        for encoding, form in attack_forms(text):
            sql = None
            for category in self.wanted:
                detector = ATTACK_DETECTORS.get(category)
                if detector is None:
                    continue
                if category in ("sqli", "destructive-sql"):
                    sql = attack_sql_forms(form) if sql is None else sql
                for searched in sql if category in ("sqli", "destructive-sql") else \
                        attack_shell_forms(form) if category == "command-injection" else \
                        attack_flat_forms(form) if category == "path-traversal" else (form,):
                    for label, start, end in detector(searched):
                        key = (category, label, where, param)
                        if key in self.keys:
                            continue
                        self.keys.add(key)
                        self.count += 1
                        if len(self.found) < ATTACK_FOUND:
                            shown = searched[max(0, start - 8):end + 8][:ATTACK_EXCERPT]
                            self.found.append({"category": category, "label": label, "where": where, "param": param,
                                               "encoding": encoding or "plain",
                                               "excerpt": redact_text(printable_text(shown, ATTACK_EXCERPT))})
            if self.done():
                return


def attack_multipart(body, content_type):
    """[(name, filename, content type, content)] the parts of the multipart BODY (at most ATTACK_PARTS, then one more
    without name that holds all the rest, headers and all; [] where CONTENT_TYPE names no boundary)."""
    found = re.search(r"boundary=(?:\"([^\"]{1,200})\"|([^;\s]{1,200}))", content_type or "", re.I)
    if not found:
        return []
    delimiter, parts = b"--" + (found.group(1) or found.group(2)).encode("latin-1", "replace"), []
    chunks = body.split(delimiter)[1:]
    for chunk in chunks[:ATTACK_PARTS]:
        if chunk.startswith(b"--"):
            break
        head, separator, content = chunk.partition(b"\r\n\r\n")
        if not separator:
            head, separator, content = chunk.partition(b"\n\n")
        text = head.decode("utf-8", "replace")
        name = re.search(r"(?i)\bname=(?:\"([^\"]{0,200})\"|([^;\s]{1,200}))", text)
        filename = re.search(r"(?i)\bfilename\*?=(?:\"([^\"]{0,500})\"|([^;\s]{1,500}))", text)
        kind = re.search(r"(?im)^content-type:\s*([^\r\n;]+)", text)
        parts.append(((name.group(1) or name.group(2) or "") if name else "",
                      (filename.group(1) or filename.group(2) or "") if filename else "",
                      kind.group(1).strip().lower() if kind else "", content))
    else:
        if len(chunks) > ATTACK_PARTS:  # (many small parts: the rest as one text, not unread)
            parts.append(("", "", "", delimiter.join(chunks[ATTACK_PARTS:])))
    return parts


class AttackPairs(list):
    """The members of a JSON object as (name, value) pairs in the order written, a name twice kept twice (a server that
    keeps the first reads another value than json.loads, which keeps the last)."""


ATTACK_STRINGS_ALL = 50000  # strings of a JSON body taken from the parsed document, at most; ATTACK_STRINGS searched one by one


def attack_json_strings(value):
    """[(key, string)] the strings of a parsed JSON document (its keys too; every value of a name written twice; nested
    to any depth): at most ATTACK_STRINGS, the last of them the rest of the strings, one after the other, as one text."""
    found, rest, stack, taken = [], [], [(None, value)], 0
    while stack and taken < ATTACK_STRINGS_ALL:
        key, item = stack.pop()
        if isinstance(item, str):
            if len(item) >= 2:
                taken += 1
                (found if len(found) < ATTACK_STRINGS - 1 else rest).append((key, item))
        elif isinstance(item, (dict, AttackPairs)):
            for name, inner in item.items() if isinstance(item, dict) else item:
                if isinstance(name, str) and len(name) >= 2:
                    taken += 1
                    (found if len(found) < ATTACK_STRINGS - 1 else rest).append((str(name)[:40], name))
                stack.append((str(name)[:40], inner))
        elif isinstance(item, list):
            stack.extend((key, inner) for inner in item)
    if rest:
        found.append((None, "\n".join(string for _, string in rest)[:ATTACK_SCAN_LIMIT]))
    return found


def attack_json(text):
    """The JSON document in TEXT with its objects as AttackPairs (None where it is none, or nested past what Python reads)."""
    with contextlib.suppress(ValueError, RecursionError):
        return json.loads(text, object_pairs_hook=AttackPairs)
    return None


def attack_fields(kind, data, content_type=""):
    """[(name, value)] what the body DATA (bytes; of CONTENT_TYPE, KIND without its parameters) names the method or the
    action with (ATTACK_METHOD_PARAMS: _method=DELETE; ATTACK_ACTION_PARAMS: action=delete) - in a form, a JSON object's
    members, a multipart's part names, or in any text that holds them as a form."""
    text = data.decode("utf-8", "replace")
    if "=" not in text and ":" not in text:
        return []
    found = []
    document = attack_json(text) if "json" in kind or text.lstrip()[:1] in ("{", "[") else None
    if isinstance(document, AttackPairs):
        found += [(name.lower(), value) for name, value in document if isinstance(name, str) and isinstance(value, str)]
    if kind == "multipart/form-data":
        found += [(name.lower(), content.decode("utf-8", "replace").strip()) for name, _, _, content in
                  attack_multipart(data, content_type)]
    for item in text.split("&")[:ATTACK_PARAMS * 4]:
        name, _, value = item.partition("=")
        found.append((urllib.parse.unquote_plus(name).strip().lower(), urllib.parse.unquote_plus(value)))
    return [(name, value) for name, value in found if name in ATTACK_METHOD_PARAMS or name in ATTACK_ACTION_PARAMS][:16]


def attack_search(method, target, headers, body=b"", content_type="", wanted=(), post_paths=True, clock=time.monotonic,
                  limit=ATTACK_TIME_LIMIT):
    """(findings, count, truncated): what the request - METHOD, TARGET (path and query as sent), HEADERS, and its BODY
    (the first ATTACK_BODY_LIMIT bytes; a text CONTENT_TYPE, or one of a type that does not say what it is where the body
    reads as text; unpacked where it has a Content-Encoding) - carries of the attack patterns WANTED (detector names:
    ATTACK_DETECTORS, and destructive-http), in every form attack_forms gives, in its path, query, cookies, the
    headers that are not standard (EMBED_STANDARD_HEADERS; User-Agent and Referer too), and its body as a form, JSON,
    multipart or text. The finding: {"category", "label", "where", "param", "encoding", "excerpt"}. TRUNCATED: "size" or
    "time" where a limit left a part unread (the rest passes), else None."""
    scan = AttackScan({item for item in wanted if item in ATTACK_DETECTORS}, clock, limit)
    kind = str(content_type or "").split(";")[0].strip().lower()
    body = body_unpacked(body, headers) if body else body
    textual = bool(body) and body_is_text(kind, body)
    if "destructive-http" in wanted:
        fields = attack_fields(kind, body[:ATTACK_BODY_LIMIT], content_type) if textual and str(method).upper() == "POST" else []
        for label, where in attack_http(method, target, headers, post_paths, fields):
            scan.count += 1
            scan.found.append({"category": "destructive-http", "label": label, "where": where, "param": None,
                               "encoding": "plain", "excerpt": printable_text(f"{str(method).upper()} {target}"[:ATTACK_EXCERPT],
                                                                              ATTACK_EXCERPT)})
    if not scan.wanted:
        return scan.found, scan.count, None
    path, _, query = str(target).partition("?")
    scan.text(path, "path")
    items = query.split("#")[0].split("&")
    for item in items[:ATTACK_PARAMS]:
        name, _, value = item.partition("=")
        param = urllib.parse.unquote_plus(name).lower()[:40]
        scan.text(name, "query")
        scan.text(value, "query", param=param)
    if len(items) > ATTACK_PARAMS:  # (many parameters: the rest as one text, not unread)
        scan.text("&".join(items[ATTACK_PARAMS:]), "query")
    for name, value in headers:
        low = name.lower()
        if low == "cookie":
            for item in value.split(";")[:ATTACK_PARAMS]:
                cookie, _, content = item.strip().partition("=")
                scan.text(cookie, "cookie name")
                scan.text(content, "cookie", param=cookie[:40])
        elif low not in EMBED_STANDARD_HEADERS or low in ATTACK_HEADERS:
            scan.text(value, f"header {printable_text(low, 40)}")
    if textual:
        data = body[:ATTACK_BODY_LIMIT]
        if len(body) > ATTACK_BODY_LIMIT:
            scan.truncated = "size"
        if kind == "multipart/form-data":
            parts = attack_multipart(data, content_type)
            for name, filename, part_kind, content in parts or [("", "", "", data)]:  # (no boundary read: the body as text)
                scan.text(name, "body", param="name")
                scan.text(filename, "body filename", param=name[:40])
                if body_is_text(part_kind, content):
                    scan.text(content.decode("utf-8", "replace"), "body", param=name[:40] or None)
        elif kind == "application/x-www-form-urlencoded":
            text = data.decode("utf-8", "replace")
            items = text.split("&")
            for item in items[:ATTACK_PARAMS]:
                name, _, value = item.partition("=")
                scan.text(name, "body")
                scan.text(value, "body", param=urllib.parse.unquote_plus(name).lower()[:40])
            if len(items) > ATTACK_PARAMS:
                scan.text("&".join(items[ATTACK_PARAMS:]), "body")
            if text.lstrip()[:1] in ("{", "["):  # (a JSON document sent as a form: read as JSON, too)
                strings = attack_json_strings(attack_json(text))
                for key, string in strings:
                    scan.text(string, "body", param=key)
        else:
            text = data.decode("utf-8", "replace")
            document = attack_json(text) if "json" in kind or text.lstrip()[:1] in ("{", "[") else None
            if document is not None:
                for key, string in attack_json_strings(document):
                    scan.text(string, "body", param=key)
            else:
                scan.text(text, "body")
    return scan.found, scan.count, scan.truncated


def attack_value(category, value):
    """(base, excepts, allows) of VALUE, a value of the attack CATEGORY: a base - allow (not looked for), report (passes,
    recorded), ask or block - and, after "+", `except=ID[:ask],ID...` (sub-rules held back though the base lets the
    category pass: block, or ask where ID has ":ask"; ATTACK_EXCEPTIONS) and `allow=LABEL,...` (labels of the category
    that pass though the base would ask or block; ATTACK_LABELS). {ID: "block"|"ask"} and a tuple. ValueError says what
    it takes."""
    base, *modifiers = str(value).split("+")
    if base not in ATTACK_BASES:
        raise ValueError(f"{category} takes {', '.join(ATTACK_BASES)}, then optionally +except=SUBRULE[:ask],... or "
                         f"+allow=LABEL,...; not {printable_text(str(value), 80)}")
    excepts, allows = {}, ()
    for modifier in modifiers:
        word, _, items = modifier.partition("=")
        names = [item for item in items.split(",") if item]
        if word == "except" and names and not excepts:
            for name in names:
                ident, _, action = name.partition(":")
                if ident not in ATTACK_EXCEPTIONS.get(category, {}) or action not in ("", "ask", "block"):
                    raise ValueError(f"{category} can hold back {', '.join(ATTACK_EXCEPTIONS.get(category, {})) or 'nothing'} "
                                     f"(+except=SUBRULE or SUBRULE:ask); not {printable_text(name, 60)}")
                excepts[ident] = action or "block"
        elif word == "allow" and names and not allows and base != "allow":
            if any(name not in ATTACK_LABELS[category] for name in names):
                raise ValueError(f"{category}'s labels are {', '.join(ATTACK_LABELS[category])}; "
                                 f"not {printable_text(items, 80)}")
            allows = tuple(dict.fromkeys(names))
        else:
            raise ValueError(f"{category}: {printable_text(modifier, 60)} is no modifier here (+except=SUBRULE[:ask],... "
                             "after a base, +allow=LABEL,... after report, ask or block)")
    return base, excepts, allows


def attack_plan(decided, host, profile=None):
    """{CATEGORY: {"key", "base", "except", "allow", "explicit"}} for each attack category under DECIDED and HOST
    (guard_scope: the kind's own decision, the host's first, then test-actions, then the pentest PROFILE that applies):
    "base" is ATTACK_OFF where nothing decides it; "explicit" whether the category has a decision of its own (not only
    test-actions; a profile's decision for it is one)."""
    plan = {}
    for category in ATTACK_CATEGORIES:
        key, value = guard_scope(decided, category, host, profile)
        try:
            base, excepts, allows = (ATTACK_OFF, {}, ()) if value == ATTACK_OFF else attack_value(category, value)
        except ValueError:  # (a value the run's files should never hold: what cannot be read is held, not let pass)
            base, excepts, allows = "block", {}, ()
        plan[category] = {"key": key, "base": base, "except": excepts, "allow": allows,
                          "explicit": key == category and category in decided or key.startswith(category + "@")
                          or key.startswith(PROFILE_KEY)}
    return plan


def attack_wanted(plan):
    """The detectors (ATTACK_CATEGORIES' names) a PLAN (attack_plan) needs: a category that reports, asks or blocks, and the
    category each of its exceptions names."""
    wanted = set()
    for category, info in plan.items():
        if info["base"] in ("report", "ask", "block"):
            wanted.add(category)
        wanted.update(ATTACK_EXCEPTIONS[category][name][0] for name in info["except"])
    return wanted


ATTACK_RANK = {"block": 3, "ask": 2, "report": 1}


def attack_judge(plan, findings):
    """FINDINGS (attack_search's) each with "action" (block, ask, report; none for a finding the plan lets pass: dropped),
    "decided" (the setting that decided it) and "lift" (the category whose decision lifts it), strictest reading: the
    category's own base (unless its label is in the base's +allow=), and the exceptions of the other categories that
    name it (+except=destructive-sql) - which a decision of the sub-rule's own category replaces (destructive-sql@HOST=allow
    lifts it alone). The judged findings, in order."""
    judged = []
    for item in findings:
        info, options = plan[item["category"]], []
        if info["base"] in ("report", "ask", "block") and item["label"] not in info["allow"]:
            options.append((info["base"], info["key"], item["category"]))
        for category, other in plan.items():
            for name, action in other["except"].items():
                detector, label = ATTACK_EXCEPTIONS[category][name]
                if detector == item["category"] and (label is None or label == item["label"]) and not (
                        label is None and info["explicit"]):
                    options.append((action, other["key"], category))
        if options:
            action, key, lift = max(options, key=lambda option: ATTACK_RANK[option[0]])
            judged.append({**item, "action": action, "decided": key, "lift": lift})
    return judged


def attack_unblock(judged, host, forbid=()):
    """The words that say how the human lifts what the attack patterns held (it is never a dead end): the decision for
    each category that decided - start with --decide, the live command, the app's window, the answer - or, where the
    administrator's policy holds back loosening it (FORBID: forbid_decide), that only the administrator can."""
    lifts = list(dict.fromkeys(item["lift"] for item in judged if item["action"] in ("block", "ask")))
    held = [kind for kind in lifts if kind in forbid]  # (forbidding test-actions holds back the set, not a kind's own: decide_forbidden)
    if held:
        return (f"The administrator's policy forbids loosening {', '.join(held)} (forbid_decide): the human cannot allow "
                "it here; only the administrator can change that")
    words = ", ".join(f"{kind}@{host}=allow" for kind in lifts)
    # a finding held back by another category's +except=...: the category's own allow lifts only that
    own = list(dict.fromkeys(item["category"] for item in judged if item["action"] in ("block", "ask")
                             and item.get("category") not in (None, item["lift"])))
    alone = (f"; to allow only {', '.join(own)}: {', '.join(f'{kind}@{host}=allow' for kind in own)}" if own else "")
    return (f"The human can allow it: start with --decide {words}, or during the run sandbox-ai approvals kinds RUN {words}"
            f" (the app: Security test allowances), or answer the question (allow = the decision without "
            f"+except/+allow; {lifts[0]}@{host}=report lets it pass, recorded{alone})")


def attack_why(judged, host, ask=False, truncated=None):
    """The text of a refusal or a question about the attack patterns JUDGED (attack_judge) a request to HOST carries."""
    shown = [item for item in judged if item["action"] == ("ask" if ask else "block")] or judged
    first = shown[0]
    more = f" (and {len(shown) - 1} more)" if len(shown) > 1 else ""
    place = first["where"] + (f" {printable_text(str(first['param']), 40)}" if first.get("param") else "")
    held = (f"which {first['decided']} holds back as its +except={first['category']}"
            if first.get("lift") and first["lift"] != first["category"] else f"which {first['decided']} does not let pass")
    return (f"security test pattern {'asked about' if ask else 'refused'}: this request to {printable_text(host, 253)} "
            f"carries {first['category']} ({first['label']}, in its {place}, {first['encoding']}: "
            f"{printable_text(first.get('excerpt') or '', ATTACK_EXCERPT)}){more}, {held}")


def attack_request(server, current, target, headers, parts, entry, record, origin, method, authority, path, claim, scheme,
                   port):
    """PARTS of the request ENTRY records as they go on, after the attack patterns (xss, sqli, path-traversal,
    command-injection, destructive-http, destructive-sql) it carries were judged by the run's decisions for HOST (the
    server it goes to; attack_plan): unchanged where nothing is on for them (the default: nothing is looked at), the
    request is recorded (entry["attack_patterns"]) where a decision reports, and GuardRefused where a decision blocks or
    the human does not allow what it asks. Nothing is looked at for a request to the run's own model provider."""
    host = origin_host(origin)
    plan = attack_plan(server.decisions(), host, server.profile_for(host))
    wanted = attack_wanted(plan)
    if not wanted or server.provider_request(scheme, origin, port, path, target, headers):
        return parts
    kind = (header(headers, "content-type") or "").split(";")[0].strip().lower()
    data = b""
    if wanted - {"destructive-http"} or str(method).upper() == "POST":  # (a POST may ask for DELETE in its body: _method)
        # (read before anything of the request goes out, and passed on as it came)
        parts, data = body_head(parts, kind, headers, ATTACK_BODY_LIMIT + 1)
    post_paths = "post-paths" not in plan["destructive-http"]["allow"]
    found, count, truncated = attack_search(method, target, headers, data, header(headers, "content-type") or "", wanted,
                                            post_paths)
    judged = attack_judge(plan, found)
    if not judged:
        return parts
    entry["attack_patterns"] = {
        "found": [{key: item[key] for key in ("category", "label", "where", "param", "encoding", "excerpt", "action", "lift",
                                              "decided")} for item in judged[:8]],
        "host": host, "count": count, "decided": sorted({item["decided"] for item in judged}),
        **({"truncated": truncated} if truncated else {})}
    refused = [item for item in judged if item["action"] == "block"]
    asked = [item for item in judged if item["action"] == "ask"]
    if not refused and not asked:
        entry["attack_patterns"]["action"] = "report"
        return parts
    action = "block" if refused else "ask"
    entry["attack_patterns"]["action"] = action
    reason = attack_why(judged, host, ask=action == "ask") + ". " + attack_unblock(
        refused + asked, host, server.guard_settings().get("forbid", ()))
    if action == "ask" and server.asker is not None:
        what = ",".join(sorted({f"{item['category']}:{item['label']}" for item in asked}))[:600]
        answer = server.guard_ask("test-action", reason, asked[0]["lift"], host, what,
                                  f"--decide {asked[0]['lift']}@{host}=allow", entry.get("url") or "", method, authority, path,
                                  record, headers, target, claim, extra={"findings": entry["attack_patterns"]["found"]})
        entry["attack_patterns"]["approval"] = approval_record(answer)
        if answer.get("decision") == "allow":
            return parts
        reason = not_approved(answer, reason)
    raise GuardRefused(reason, "test-action", attack_patterns=entry["attack_patterns"])


def guard_refusal(server, client, refused, entry, headers=None, status=403):
    """Answer a request the URL guard (GuardRefused) stopped and log it as denied, with its rule and ruleset. A refusal
    may carry its own status (the rate limit's 429)."""
    message = f"sandbox-ai: {refused.reason}\n".encode()
    status = refused.more.get("status", status)
    with contextlib.suppress(OSError):
        send_all(client, f"HTTP/1.1 {status} {'Too Many Requests' if status == 429 else 'Forbidden'}\r\n"
                 "Content-Type: text/plain\r\nConnection: close\r\n".encode()
                 + f"Content-Length: {len(message)}\r\n\r\n".encode() + message)
    for name in ("token_added", "llm", "api_keys"):
        entry.pop(name, None)  # nothing more went to the server
    more = {key: value for key, value in refused.more.items() if key not in entry and key != "status"}
    server.log({**entry, **more, "event": "denied", "reason": refused.reason, "rule": refused.rule,
                "ruleset": URL_GUARD_RULESET, "decision": "deny", **({"request": {"headers": record_headers(headers)}} if headers else {})})


def untrusted_named(key, host):
    """KEY (the decision guard_scope found for untrusted-certs) names HOST itself - untrusted-certs@HOST, not the run's
    value and not one of a domain above it: the only kind of decision that lets the untrusted certificate of the model
    provider or an --llm server pass (user 2026-12-25: named explicitly)."""
    return isinstance(key, str) and isinstance(host, str) and bool(host) and \
        key == "untrusted-certs@" + host.strip().lower().rstrip(".").strip("[]")


def untrusted_warning(key, value, models=()):
    """The one warning line the decision KEY=VALUE of untrusted-certs is said with (at the start, on a change during the
    run), or None: what now goes to a server whose certificate nobody verified - the model provider's traffic where KEY
    names one of MODELS (the provider's and --llm's hosts) itself, and logins and keys (allow-logins)."""
    try:
        kind, host = decide_split(key)
    except ValueError:
        return None
    if kind != "untrusted-certs" or value not in UNTRUSTED_ALLOWS:
        return None
    logins = value == UNTRUSTED_LOGINS
    if host and any(untrusted_named(key, model) for model in models or () if isinstance(model, str)):
        return (f"{key}={value}: the model provider {host} is reached without a verified certificate - prompts, code "
                "and answers go to whoever answers there" + (", and its key with them" if logins else ""))
    if logins:
        return (f"{key}={value}: the proxy adds logins and keys (Git logins, --api-key) to "
                + (f"{host} and the names below it" if host else "every host")
                + " though nobody verified the server's certificate - whoever answers there gets them")
    return None
