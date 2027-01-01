# Part 20 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it, so that the names are the ones of runtime.py. (The publish check, its throttle and
# the agent's pre-check of a text: part 14 until 0.2.85, when the approvals outgrew one part.)

# --- the publish check: what the agent publishes through an API, checked with the privacy rules ---------------------
#
# A push is the push check's. Everything else that publishes - an issue, a pull request, a comment or review, a
# release, a gist or snippet, a wiki page, a discussion, a commit status, a file written through the contents API, a
# package's upload with its README - goes as the body of a write (POST, PUT, PATCH) to a forge's or a registry's API.
# The proxy takes the texts out of such a body (publish_texts: JSON, GraphQL, forms, multipart, a crate's metadata;
# gzip and deflate undone, base64 file contents decoded) and asks the text checker - privacy.py serve, beside the push
# checker, the one process with the rules (yours included) - which of them a rule finds. A destination is checked as a
# push to it is (privacy.text_checked: public and custom hosts, not loopback, private networks or your own Git
# servers; every one with --privacy-check always); the run's model provider never (its requests are the agent's
# conversation).
#
# A blocking finding refuses the request: a 403 naming the rule's id, its reason and the line of the agent's own
# text, never the pattern; nothing of the request is sent. A warning on a publishing endpoint (PUBLISH_PATHS) is
# put to the human, whose question shows the matching line; with --ask off it is recorded, as a push's warnings are.
# Nothing is ever changed on the wire. What cannot be read (too large, an encoding the proxy does not undo) is
# refused on a publishing endpoint and recorded on any other write. Every finding is a record ("privacy" of the
# request's line in the connection log): host, kind, rule ids and severities, never the matched text.

PUBLISH_RULESET = "privacy-check"   # the "ruleset" of its questions and refusals
PUBLISH_LIMIT = RULE_BODY_LIMIT     # bytes of a body read before it is sent
PACKAGE_UPLOAD_LIMIT = 32 << 20     # the same for a package upload (an archive with its metadata and README)
PUBLISH_BINARY_START = 64 << 10    # what of a larger body is read to see that it is binary (publish_binary)
PUBLISH_SECONDS = AGENT_HELPERS.PUBLISH_SECONDS  # the text checker's answer, at most; else the request is refused
PUBLISH_TEXTS = 2000                # texts taken out of one body at most; a body with more is unreadable
PUBLISH_SHOWN = 8                   # findings a refusal and a question name (the rest are counted)
PUBLISH_BASE64 = LazyRegex(rb"\A[A-Za-z0-9+/=\r\n]{16,}\Z")
PUBLISH_ESCAPE = LazyRegex(r"\\u([0-9a-fA-F]{4})")
PUBLISH_WRITES = ("POST", "PUT", "PATCH", "DELETE")  # (a DELETE with a body: privacy_writes every only)
# Which writes warnings are asked about (--privacy-writes, defaults privacy_writes; the default first): every write the
# check covers (every), or only the publishing endpoints' (publish: 0.2.21's scope - other writes' warnings recorded,
# a DELETE not read). Blocking findings refuse in both.
PRIVACY_WRITES = ("every", "publish")
# What a write publishes, by its path (the normal path: decoded, dots resolved), first match wins. GitHub's REST API
# (also GitHub Enterprise's below /api/v3), GitLab's (/api/v4), Gitea's, Forgejo's and Codeberg's (/api/v1),
# Bitbucket's (/2.0), GraphQL (GitHub, GitLab), and the package registries' uploads.
_REPO = r"(?:/api/v3)?/repos/[^/]+/[^/]+|/repositories/[0-9]+"
_GITLAB = r"/api/v4/projects/[^/]+(?:/[^/]+)*?"
_GITEA = r"/api/v1/repos/[^/]+/[^/]+"
_BITBUCKET = r"/2\.0/repositories/[^/]+/[^/]+"
PUBLISH_PATHS = [(LazyRegex(pattern), kind) for pattern, kind in (
    (r"(?:/api/v3)?/graphql|/api/graphql", "GraphQL request"),
    (rf"(?:{_REPO}|{_GITEA})/(?:issues|pulls)/comments(?:/.*)?|(?:{_REPO}|{_GITEA})/(?:issues|pulls)/[^/]+/comments",
     "comment"),
    (rf"(?:{_REPO})/pulls/[^/]+/reviews(?:/.*)?|{_GITEA}/pulls/[^/]+/reviews(?:/.*)?", "review"),
    (rf"(?:{_REPO}|{_GITEA})/(?:commits/[^/]+/comments|comments/[^/]+)", "commit comment"),
    (rf"(?:{_REPO}|{_GITEA})/issues(?:/[^/]+)?", "issue"),
    (rf"(?:{_REPO}|{_GITEA})/pulls(?:/[^/]+)?", "pull request"),
    (rf"(?:{_REPO}|{_GITEA})/releases(?:/.*)?", "release"),
    (rf"(?:{_REPO}|{_GITEA})/contents/.+", "file"),
    (rf"(?:{_REPO})/git/(?:blobs|trees|commits|tags)", "Git object"),
    (rf"(?:{_REPO}|{_GITEA})/statuses/[^/]+", "commit status"),
    (rf"(?:{_REPO})/check-runs(?:/.*)?", "check run"),
    (rf"(?:{_REPO})/discussions(?:/.*)?", "discussion"),
    (rf"(?:{_REPO})/(?:milestones|labels)(?:/.*)?|{_GITEA}/(?:milestones|labels)(?:/.*)?", "label or milestone"),
    (rf"{_GITEA}/wiki(?:/.*)?|(?:{_REPO})/pages(?:/.*)?", "wiki page"),
    (r"(?:/api/v3)?/gists(?:/.*)?", "gist"),
    (rf"{_GITLAB}/(?:issues|merge_requests|epics)/[^/]+/(?:notes|discussions)(?:/.*)?", "comment"),
    (rf"{_GITLAB}/issues(?:/[^/]+)?", "issue"), (rf"{_GITLAB}/merge_requests(?:/[^/]+)?", "merge request"),
    (rf"{_GITLAB}/releases(?:/.*)?", "release"), (rf"{_GITLAB}/repository/files/.+", "file"),
    (rf"{_GITLAB}/repository/commits(?:/.*)?", "commit"), (rf"{_GITLAB}/wikis(?:/.*)?", "wiki page"),
    (rf"{_GITLAB}/snippets(?:/.*)?|/api/v4/snippets(?:/.*)?", "snippet"),
    (rf"{_GITLAB}/(?:packages|uploads)(?:/.*)?", "package"),
    (rf"{_GITLAB}/statuses/[^/]+", "commit status"),
    (rf"{_BITBUCKET}/issues(?:/[^/]+)?(?:/comments(?:/.*)?)?", "issue"),
    (rf"{_BITBUCKET}/pullrequests(?:/.*)?", "pull request"), (rf"{_BITBUCKET}/src(?:/.*)?", "file"),
    (rf"{_BITBUCKET}/downloads(?:/.*)?", "release"), (r"/2\.0/snippets(?:/.*)?", "snippet"),
    (r"(?:/api/v3)?/user/repos|(?:/api/v3)?/orgs/[^/]+/repos|/api/v1/user/repos|/api/v4/projects", "repository"),
    (r"/api/v1/crates/new", "package"), (r"/legacy", "package"),
)]
# Package uploads by host (their paths are general: an npm publish is a PUT of the package's name).
PUBLISH_HOSTS = {"registry.npmjs.org": "package", "uploads.github.com": "release"}


class PublishRefused(Exception):
    """A request the publish check refuses: nothing of it reaches the server."""

    def __init__(self, reason, record=None):
        super().__init__(reason)
        self.reason, self.record = reason, record or {}


def publish_kind(host, method, path):
    """What the write METHOD PATH to HOST publishes ("issue", "comment", "package" ...) and whether it is a publishing
    endpoint (True: an unreadable body is refused, one not read in full asked: unread_write), or ("write", False) for
    any other write. A DELETE is a "write"."""
    if str(method).upper() not in PUBLISH_WRITES:
        return None, False
    if str(method).upper() == "DELETE":
        return "write", False
    host = str(host or "").lower().rstrip(".")
    if host in PUBLISH_HOSTS:
        return PUBLISH_HOSTS[host], True
    path = path or "/"
    for pattern, kind in PUBLISH_PATHS:
        if pattern.fullmatch(path.rstrip("/") or "/"):
            if kind == "package" and path.rstrip("/") == "/legacy" and not host.endswith("pypi.org"):
                continue
            return kind, True
    return "write", False


def publish_header(headers, name):
    """The value of header NAME as the publish check reads it: its one value, or None. A header named twice with
    different values is ValueError: servers read the first (Go, Node) or the last or both, so that what the check reads
    is no longer what arrives (a JSON type first and octet-stream last: "binary" here, JSON there)."""
    values = {value.strip().lower() for key, value in headers if key.lower() == name}
    if len(values) > 1:
        raise ValueError(f"its request names {name} twice")
    return header(headers, name)


class PublishUnread(ValueError):
    """A body the proxy does not read in full, read as the server will (larger than it reads once unpacked, an encoding it
    does not undo, more texts than it checks): on a publishing endpoint the human's question (unread_write), never a pass
    of its own. Any other ValueError of a body - one the proxy cannot read the way the server will - stays a refusal."""


def publish_plain_headers(headers):
    """Whether HEADERS name the body's type and encoding once each (publish_header): what a server reads of them is
    what the proxy reads."""
    try:
        publish_header(headers, "content-type")
        publish_header(headers, "content-encoding")
    except ValueError:
        return False
    return True


def publish_decoded(data, headers):
    """DATA (a body as sent) with its Content-Encoding undone (gzip, deflate); ValueError naming one that is not."""
    encoding = (publish_header(headers, "content-encoding") or "identity").strip().lower()
    if encoding in ("", "identity"):
        return data
    if encoding in ("gzip", "x-gzip", "deflate"):
        inflate = zlib.decompressobj(47)
        try:
            plain = inflate.decompress(data, PACKAGE_UPLOAD_LIMIT + 1)
        except zlib.error as exc:
            raise ValueError(f"its {encoding} body does not unpack ({exc})") from None
        if len(plain) > PACKAGE_UPLOAD_LIMIT or inflate.unconsumed_tail:
            raise PublishUnread(f"its {encoding} body unpacks to more than {PACKAGE_UPLOAD_LIMIT >> 20} MiB")
        return plain
    raise PublishUnread(f"its body is {printable_text(encoding, 40)}-encoded, which the proxy does not undo")


def publish_text_of(data):
    """DATA (bytes) as text, or None when it is binary (a NUL in its start, or not UTF-8 mostly)."""
    if b"\0" in data[:8192]:
        return None
    text = data.decode("utf-8", "replace")
    return None if text.count("�") > max(8, len(text) // 50) else text


def publish_text_type(content_type, kind=None):
    """True when CONTENT_TYPE (a Content-Type value) names text a server reads: text/*, JSON, multipart, XML (its own
    type or a +xml one) and forms - except a form label on a release asset (KIND "release"), whose endpoint stores
    the bytes as they are (`curl --data-binary @FILE` labels every body a form). A type that only has "xml" or "form"
    in its name (application/vnd.openxmlformats-..., an Office file: a zip) is no text type."""
    base = str(content_type or "").split(";")[0].strip().lower()
    if not base:
        return False
    if base.startswith(("text/", "multipart/")) or "json" in base or base.endswith(("/xml", "+xml")):
        return True
    return base == "application/x-www-form-urlencoded" and kind != "release"


def publish_asset(kind, path):
    """KIND ("release") when the write PATH is a release asset's upload (.../assets, Bitbucket's .../downloads), where a
    form label means nothing (publish_text_type): the same kind's other writes (a release's own JSON, edited through
    the API) are read as the forms and JSON they are. None otherwise."""
    segments = str(path or "").split("?")[0].rstrip("/").split("/")
    return "release" if kind == "release" and segments[-1] in ("assets", "downloads") else None


def publish_binary(data, headers, path="/", kind=None):
    """True for a body (DATA, what was read of it, as sent) that is binary - a release asset, an archive: no text at any
    size, as a smaller one is not (publish_texts' SKIPPED): its start is binary and so is the whole of what was read
    (a junk start before a large text is no binary). Never for an encoded body, a type that holds text
    (publish_text_type: JSON, a form - but on a release asset, KIND -, multipart, text, XML) or a crate (PATH: cargo's
    upload starts with a length, its metadata is text the rules read): those are read or refused."""
    try:
        encoding = (publish_header(headers, "content-encoding") or "identity").strip().lower()
        content_type = publish_header(headers, "content-type")
    except ValueError:
        return False  # (a header named twice: read as text, or refused - never passed as binary)
    if encoding not in ("", "identity") or publish_text_type(content_type, publish_asset(kind, path)) \
            or str(path or "").rstrip("/").endswith("/api/v1/crates/new"):
        return False
    return publish_text_of(data[:PUBLISH_BINARY_START]) is None and publish_text_of(data) is None


def publish_texts(data, headers, path="/", skipped=None, kind=None):
    """[{"label", "path", "text"}]: the texts the body DATA (as sent, HEADERS its own) publishes, each named by where
    it is (a JSON field's path, a form field's or a multipart part's name), with base64 strings that hold text decoded
    and JSON escapes undone (json.loads; \\uXXXX inside a GraphQL query too). PATH: the request's normal path (a
    contents API names the file: its allow rules' path_glob). ValueError for a body that cannot be read. SKIPPED (a
    list): gets what was not read because it is no text (a binary body). KIND: what the write publishes (publish_kind)."""
    body = publish_decoded(data, headers)
    content_type = (publish_header(headers, "content-type") or "").lower()
    file_path = ""
    found = re.search(r"/contents/(.+)$|/repository/files/(.+?)(?:/raw)?$", path or "")
    if found:
        file_path = urllib.parse.unquote(found.group(1) or found.group(2) or "")
    pieces = []

    def add(label, text, where=file_path):
        if len(pieces) >= PUBLISH_TEXTS:
            raise PublishUnread(f"its body holds more than {PUBLISH_TEXTS} texts")
        pieces.append({"label": label[:200], "path": where, "text": text})
        if "\\u" in text:
            pieces.append({"label": label[:200], "path": where, "text": PUBLISH_ESCAPE.sub(
                lambda m: chr(int(m.group(1), 16)), text)})
        raw = text.encode("utf-8", "replace")
        if len(raw) >= 16 and PUBLISH_BASE64.match(raw.strip()):
            with contextlib.suppress(binascii.Error, ValueError):
                plain = base64.b64decode(b"".join(raw.split()), validate=True)
                decoded = publish_text_of(plain)
                if decoded is not None and decoded.strip():
                    pieces.append({"label": f"{label[:180]} (base64)", "path": where, "text": decoded})

    def walk(value, label, depth=0):
        if depth > 64:
            raise ValueError("its JSON is nested deeper than 64")
        if isinstance(value, str):
            add(label or "body", value)
        elif isinstance(value, dict):
            for key, item in value.items():
                name = f"{label}.{key}" if label else str(key)
                if isinstance(key, str) and key.strip():
                    add(f"{name} (name)", key) if len(key) > 2 and not key.isidentifier() else None
                walk(item, name, depth + 1)
        elif isinstance(value, list):
            for index, item in enumerate(value):
                walk(item, f"{label}[{index}]", depth + 1)

    if "json" in content_type or (not content_type and body[:1] in (b"{", b"[")):
        try:
            document = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError) as exc:
            raise ValueError(f"its JSON body does not read ({type(exc).__name__})") from None
        walk(document, "")
    elif content_type.startswith("application/x-www-form-urlencoded") and \
            not (publish_asset(kind, path) and publish_text_of(body) is None):  # (a binary asset's form label: publish_text_type)
        text = publish_text_of(body)
        if text is None:
            raise ValueError("its form body is not text")
        for key, value in urllib.parse.parse_qsl(text, keep_blank_values=True):
            add(key or "field", value)
    elif content_type.startswith("multipart/"):
        boundary = re.search(r'boundary="?([^";]+)"?', header(headers, "content-type") or "")
        if not boundary:
            raise ValueError("its multipart body names no boundary")
        for part in body.split(b"--" + boundary.group(1).encode("latin-1"))[1:]:
            if part.startswith(b"--"):
                break
            head, _, content = part.lstrip(b"\r\n").partition(b"\r\n\r\n")
            content = content[:-2] if content.endswith(b"\r\n") else content
            name = re.search(rb'name="([^"]*)"', head)
            label = name.group(1).decode("utf-8", "replace") if name else "part"
            text = publish_text_of(content)
            if text is not None:
                add(label, text)
            elif re.search(rb"(?i)content-type:\s*application/json", head):
                raise ValueError(f"its multipart part {label} is not text")
            # (a binary part: an archive or a picture; nothing in it is read)
    elif content_type in ("application/octet-stream", "") and path.rstrip("/").endswith("/api/v1/crates/new") \
            and len(body) >= 4:
        # cargo publish: a little-endian length, the metadata (JSON: description, readme ...), then the .crate
        size = int.from_bytes(body[:4], "little")
        if size > len(body) - 4:
            raise ValueError("its crate metadata is cut off")
        try:
            walk(json.loads(body[4:4 + size].decode("utf-8")), "metadata")
        except (ValueError, UnicodeDecodeError, RecursionError):
            raise ValueError("its crate metadata does not read") from None
    else:
        text = publish_text_of(body)
        if text is not None:
            add("body", text)
        elif skipped is not None:
            skipped.append(f"its body is not text ({len(body)} bytes)")
    return pieces


def publish_label(finding):
    """Where a finding is, in the agent's own text: "line 3 of body", "line 1 of title"."""
    return f"line {int(finding.get('line') or 0)} of {printable_text(finding.get('label') or 'the text', 200)}"


def publish_lines(findings):
    """The findings as the agent is told them: where, rule id, severity and reason - never the line itself."""
    lines = [f"  {publish_label(f)}: [{printable_text(f.get('id'), 120)}] {printable_text(f.get('severity'), 10)}: "
             f"{printable_text(f.get('reason'), 300)}" for f in findings[:PUBLISH_SHOWN]]
    return lines + ([f"  ... and {len(findings) - PUBLISH_SHOWN} more"] if len(findings) > PUBLISH_SHOWN else [])


def publish_reason(kind, host, findings, blocking):
    """The refusal or the question's reason, as the agent may read it."""
    article = "an" if str(kind)[:1] in "aeiouAEIOU" else "a"
    head = (f"privacy: this {kind} to {host} was not sent: it holds what must stay private:" if blocking else
            f"privacy: this {kind} to {host} holds what may be private:")
    return "\n".join([head, *publish_lines(findings)]) + (
        "\nChange the text itself (not its encoding, nor sent another way: every try is logged) and send it again; "
        "sandbox-ai-privacy-check FILE checks a text first." if blocking else "")


def publish_record(host, kind, decision, findings, **more):
    """The request's "privacy" record: never the matched text."""
    return {"host": host, "kind": kind, "decision": decision,
            "findings": [{"where": publish_label(f), "id": printable_text(f.get("id"), 120),
                          "severity": f.get("severity")} for f in findings[:PUBLISH_SHOWN]],
            **({"more": len(findings) - PUBLISH_SHOWN} if len(findings) > PUBLISH_SHOWN else {}), **more}


def checker_ended(process, wait=0):
    """The refusal once PROCESS - the privacy check (privacy.py serve) - has ended (waiting up to WAIT s for it to
    end), None while it runs. The proxy cannot start it again (it has no privileges left), so from then on every push
    and checked write of the run is refused: said as such, with the way back, never as "Broken pipe"."""
    code = process.poll()
    if code is None and wait:
        with contextlib.suppress(subprocess.TimeoutExpired):
            code = process.wait(wait)
    if code is None:
        return None
    how = f"exit {code}"
    if code < 0:
        try:
            how = signal.Signals(-code).name
        except ValueError:
            how = f"signal {-code}"
    return (f"the privacy check has ended ({how}; usually when the sandbox's memory ran full) and cannot start again "
            "within this run, so every push and checked write is refused until the sandbox starts again: "
            "sandbox-ai resume RUN --restart (RUN: this sandbox's name; the conversation is kept)")


class TextChecker:
    """The pipe to the text checker (privacy.py serve, its own process with the rules): one request at a time, an
    answer within PUBLISH_SECONDS or a refusal; a late answer is read and dropped before the next request, as the push
    checker's (ProxyServer.ask_checker)."""

    def __init__(self, process, seconds=PUBLISH_SECONDS):
        self.process, self.seconds = process, seconds
        self.lock, self.buffer, self.owed, self.hosts = threading.Lock(), b"", 0, {}

    def line(self, deadline):
        fd = self.process.stdout.fileno()
        while b"\n" not in self.buffer:
            if not wait_ready([fd], (), max(0.0, deadline - time.monotonic()))[0]:
                return None
            chunk = os.read(fd, 65536)
            if not chunk:
                line, self.buffer = self.buffer, b""
                return line
            self.buffer += chunk
        line, _, self.buffer = self.buffer.partition(b"\n")
        return line

    def ask(self, request):
        """The checker's answer to REQUEST; ValueError when there is none (busy, too slow, gone)."""
        with self.lock:
            while self.owed:
                if self.line(time.monotonic()) is None:
                    raise ValueError("the privacy check is still busy with an earlier text that took too long")
                self.owed -= 1
            ended = checker_ended(self.process)
            if ended:
                raise ValueError(ended)
            try:
                self.process.stdin.write((json.dumps(request) + "\n").encode())
                self.process.stdin.flush()
            except (OSError, ValueError) as exc:
                raise ValueError(checker_ended(self.process, wait=2)
                                 or f"the privacy check is not available ({exc})") from None
            line = self.line(time.monotonic() + self.seconds)
            if line is None:
                self.owed += 1
                raise ValueError(f"the privacy check did not answer within {self.seconds} s")
            if not line:
                raise ValueError(checker_ended(self.process, wait=2) or "the privacy check ended without an answer")
        try:
            answer = json.loads(line or b"null")
        except (ValueError, RecursionError):
            answer = None
        if not isinstance(answer, dict) or answer.get("error") or not isinstance(answer.get("findings"), list):
            raise ValueError("the privacy check failed" + (f": {answer['error']}" if isinstance(answer, dict)
                                                          and answer.get("error") else ""))
        return answer

    def checked(self, host):
        """A write to HOST is checked (as a push to it would be); asked once per host."""
        if host not in self.hosts:
            self.hosts[host] = bool(self.ask({"host": host}).get("checked"))
        return self.hosts[host]


# "Allow always" of a privacy warning (approvals.py: approved.json "privacy_warnings", per project): this rule's id to
# this host - never the whole rule set, never every host. A rule id that is no plain name is allowed at most for the run.
PRIVACY_ENTRY = LazyRegex(r"privacy:([A-Za-z0-9][A-Za-z0-9_.:/+-]{0,119})@([a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?)")
PRIVACY_ALWAYS_REASON = "allowed always for this project (sandbox-ai approvals remembered; forget takes it back)"


def privacy_entry(rule, host):
    """The entry "Allow always" remembers for warnings of RULE (an id) to HOST, or None when it cannot be named."""
    entry = f"privacy:{rule}@{str(host or '').lower().rstrip('.')}"
    return entry if PRIVACY_ENTRY.fullmatch(entry) else None


# "Allow always" of a push with privacy warnings (approvals.py: approved.json "push_warnings", per project): the
# REPOSITORY pushed to (its normalized URL) and the id of each warning's rule - never the whole rule set, never every
# repository of a host. "push:RULE@SCHEME://HOST[:PORT]/PATH": the host in lower case, the default port left out, no
# login, no trailing slash or .git, and a path of plain segments only (a URL that cannot be named so is allowed at
# most for the run). A push with a warning of another rule, or to another repository, is asked about again.
PUSH_ENTRY = LazyRegex(r"push:([A-Za-z0-9][A-Za-z0-9_.:/+-]{0,119})@((?:https?|ssh|git)://"
                       r"(?:[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?|\[[0-9a-f:.]{2,45}\])(?::[0-9]{1,5})?"
                       r"(?:/(?!\.{1,2}(?:/|\Z))[A-Za-z0-9._~%+-]{1,200}){1,16})")
PUSH_ALWAYS_REASON = "allowed always for this repository and these warnings (sandbox-ai approvals remembered; forget " \
                     "takes it back)"
PUSH_DEFAULT_PORTS = {"http": 80, "https": 443}
PUSH_REMEMBERED = 256  # entries a run adds from answers while it runs (the project's own are loaded at its start)


def push_repository(url):
    """The normalized URL of the repository a push goes to - scheme://host[:port]/path: the scheme and the host in
    lower case (a final dot dropped), the port left out where it is the scheme's own, no login (user and password are
    no part of where the push goes), no trailing slash and no .git - or None where the URL cannot be named exactly:
    no host, a query or fragment, an empty, "." or ".." path segment, a space, control or non-ASCII character, a
    backslash (a parser that reads it as a slash names another host than this one does), a scheme other than http,
    https, ssh and git. The path keeps its case: another case is another repository (asked again, never allowed by
    mistake)."""
    if not isinstance(url, str) or not url.isascii() or re.search(r"[\s\\\x00-\x1f\x7f]", url) or "?" in url or "#" in url:
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https", "ssh", "git") or not host:
        return None
    host = host.rstrip(".")
    if ":" in host:
        host = f"[{host}]"
    path = parts.path.rstrip("/")
    path = path[:-4] if path.endswith(".git") else path
    if not path.startswith("/") or any(segment in ("", ".", "..") for segment in path[1:].split("/")):
        return None
    named = f"{scheme}://{host}" + (f":{port}" if port is not None and port != PUSH_DEFAULT_PORTS.get(scheme) else "") + path
    return named if PUSH_ENTRY.fullmatch(f"push:x@{named}") else None


def push_entry(rule, url):
    """The entry "Allow always" remembers for warnings of RULE (an id) of a push to URL, or None when it cannot be
    named (a rule that is no plain name, a URL push_repository does not name)."""
    repository = push_repository(url)
    entry = f"push:{rule}@{repository}" if isinstance(rule, str) and repository else None
    return entry if entry and PUSH_ENTRY.fullmatch(entry) else None


def push_details(repository, verdict, rememberable=True):
    """The "push" part of the question about a push with warnings: {"repository": its normalized URL, "ids": the ids
    of the rules whose warnings the check found, "remember": what "Allow always" remembers - one push_entry per rule}.
    Without "remember" where "always" cannot name it exactly: the checker did not say which rules (an older one), a
    rule or the URL that is no plain name, or the push carries a canary token the run allows (--canary-block off: that
    is never a standing approval) or the agent's Host header names another site than the server the push goes to
    (REMEMBERABLE False: a server that routes by it may take the push for that one - review 2026-12-02 r1-2). {} when
    the check named no rule."""
    rules = verdict.get("rules")
    ids = sorted({printable_text(rule, 120) for rule in rules if isinstance(rule, str) and rule}) \
        if isinstance(rules, list) else []
    if not ids:
        return {}
    remember = [push_entry(rule, repository) for rule in ids]
    return {"push": {"repository": printable_text(push_repository(repository) or "", 2000), "ids": ids,
                     **({"remember": remember} if all(remember) and not verdict.get("canary") and rememberable
                        else {})}}


def publish_request(server, target, headers, parts, entry, record, origin, method, authority, path, url,
                    provider=False, named=None):
    """PARTS of the write ENTRY records on its way to ORIGIN, under the publish check: unchanged, or PublishRefused.
    NAMED: the connection's own name where ORIGIN is not it (ProxyServer.proven_origin: a name nobody proved is judged by
    its address) - what the Host header is compared with.
    The body is read (up to PUBLISH_LIMIT, a package upload's up to PACKAGE_UPLOAD_LIMIT) before anything goes on.
    privacy_writes (proxy.json): every (the default) asks about warnings on every write; publish only on publishing
    endpoints (and leaves a DELETE unread), as 0.2.21. While the run's writes are paused (PrivacyThrottle) each one
    the check covers is refused unread."""
    checker = getattr(server, "text_checker", None)
    if checker is None or provider or "push" in entry or str(method).upper() not in PUBLISH_WRITES:
        return parts
    every = (getattr(server, "config", None) or {}).get("privacy_writes", PRIVACY_WRITES[0]) != "publish"
    if str(method).upper() == "DELETE" and not every:
        return parts
    host = secret_host(origin)
    kind, strict = publish_kind(host, method, path)
    if kind is None:
        return parts
    try:
        if not checker.checked(host):
            return parts
    except ValueError as exc:
        raise PublishRefused(f"privacy: this {kind} to {host} cannot be checked ({exc}), so it is refused",
                             publish_record(host, kind, "deny", [], error=str(exc)[:300])) from None
    throttle = privacy_throttle(server)
    paused = throttle.paused()
    if paused:
        entry.update(decision="deny", rule="paused", ruleset=PUBLISH_RULESET)
        raise PublishRefused(throttle.refusal(kind, host, paused),
                             publish_record(host, kind, "paused", [], paused_until=utc_stamp(paused)))
    limit = PACKAGE_UPLOAD_LIMIT if kind in ("package", "release") else PUBLISH_LIMIT
    early, data, size = [], [], 0
    parts = iter(parts)
    for raw, payload in parts:
        early.append((raw, payload))
        data.append(payload)
        size += len(payload)
        if size > limit:
            break
    rest = itertools.chain(early, parts)
    if not size:
        return rest  # (no body: nothing it publishes)
    why = f"its body is larger than {limit >> 20} MiB" if size > limit else None
    # (a body over the limit, or PublishUnread: what the human may let pass unread - not one whose headers servers read
    # differently: a type or an encoding named twice stays a refusal)
    unread = why is not None and publish_plain_headers(headers)
    if why and publish_binary(b"".join(data), headers, path, kind):
        # binary from its start (an AppImage, a disk image): no text the rules read at any size, as a smaller one
        entry["privacy"] = publish_record(host, kind, "allow", [], unchecked=f"its body is not text (more than "
                                          f"{limit >> 20} MiB)", binary=True)
        return rest
    pieces, skipped = [], []
    if why is None:
        try:
            pieces = publish_texts(b"".join(data), headers, path, skipped, kind)
        except PublishUnread as exc:
            why, unread = str(exc), True
        except ValueError as exc:
            why = str(exc)
    if why:
        if strict and unread:
            return unread_write(server, entry, record, rest, host, kind, why, (target, headers, method, url, authority,
                                                                              path, named or origin, data))
        if strict:
            raise PublishRefused(f"privacy: this {kind} to {host} cannot be checked ({why}), so it is refused; send "
                                 "it in a form the proxy reads, or ask the user to publish it",
                                 publish_record(host, kind, "deny", [], unchecked=why))
        entry["privacy"] = publish_record(host, kind, "allow", [], unchecked=why)
        return rest
    if not pieces:
        if skipped:  # a binary body (an image, an archive): no text the rules read, never passed unsaid
            entry["privacy"] = publish_record(host, kind, "allow", [], unchecked=skipped[0], binary=True)
        return rest
    try:
        answer = checker.ask({"host": host, "texts": pieces})
    except ValueError as exc:
        raise PublishRefused(f"privacy: this {kind} to {host} cannot be checked ({exc}), so it is refused",
                             publish_record(host, kind, "deny", [], error=str(exc)[:300])) from None
    findings = [f for f in answer["findings"] if isinstance(f, dict)]
    if not findings:
        return rest
    blocking = [f for f in findings if f.get("severity") == "block"]
    rule = ",".join(sorted({str(f.get("id")) for f in (blocking or findings)}))[:200]
    entry.update(rule=rule, ruleset=PUBLISH_RULESET)
    if blocking:
        entry["decision"] = "deny"
        until, during = throttle.counted(host, kind)
        if during:  # (checked while the pause began: refused as a paused one, naming no rule; the log keeps the ids)
            raise PublishRefused(throttle.refusal(kind, host, during),
                                 publish_record(host, kind, "paused", findings, paused_until=utc_stamp(during)))
        reason = publish_reason(kind, host, blocking, True)
        if until:
            reason += "\n" + throttle.pause_said(until)
        raise PublishRefused(reason, publish_record(host, kind, "deny", findings,
                                                    **({"paused_until": utc_stamp(until)} if until else {})))
    reason = publish_reason(kind, host, findings, False)
    key, setting = server.decision_scope("pushes", host, host_claimed(headers, named or origin)) if strict or every \
        else ("pushes", "ask")
    if setting != "ask":
        # The run decides every warning on a write it asks about (--decide pushes, pushes@HOST for its host): no
        # question; recorded.
        entry["approval"] = decide_answer([(key, setting)])
        if setting == "deny":
            entry["decision"] = "deny"
            raise PublishRefused(f"{reason}; refused without a question ({decide_text(key, 'deny')})",
                                 publish_record(host, kind, "deny", findings))
        entry["privacy"] = publish_record(host, kind, "ask", findings, approved=True, decided=f"{key}=allow")
        return rest
    if not (strict or every) or server.asker is None:
        entry["privacy"] = publish_record(host, kind, "report", findings)
        return rest
    entry["decision"] = "ask"
    ids = sorted({str(f.get("id")) for f in findings})
    remember = [privacy_entry(rule_id, host) for rule_id in ids]
    answer = server.http_ask(
        {"rule": rule, "ruleset": PUBLISH_RULESET, "reason": reason}, method, url, authority, path or "/", None,
        server.asked_by(record), exact=[target, header(headers, "host"), [p.get("text") for p in pieces]],
        more={"category": "pushes", "privacy": {"host": host, "kind": kind, "found": [
            {"where": publish_label(f), "id": printable_text(f.get("id"), 120), "severity": f.get("severity"),
             "reason": printable_text(f.get("reason"), 300), "line": str(f.get("shown") or "")[:200]}
            for f in findings[:PUBLISH_SHOWN]], "ids": ids, **({"remember": remember} if all(remember) else {})}})
    entry["approval"] = approval_record(answer)
    if answer.get("decision") != "allow":
        raise PublishRefused(not_approved(answer, reason), publish_record(host, kind, "ask", findings))
    entry["privacy"] = publish_record(host, kind, "ask", findings, approved=True,
                                      **({"remembered": True} if answer.get("reason") == PRIVACY_ALWAYS_REASON
                                         else {}))
    return rest


def unread_write(server, entry, record, rest, host, kind, why, request):
    """REST of a publishing write the check cannot read in full (WHY): asked as a warning is (--decide pushes, pushes@HOST
    first; "unchecked" in the question and the record), refused where nobody can be asked - never passed unsaid (review
    round 1, R4-3). REQUEST: (target, headers, method, url, authority, path, the name the Host header is judged by, the
    pieces of the body read)."""
    target, headers, method, url, authority, path, named, data = request
    reason = f"privacy: this {kind} to {host} cannot be checked ({why})"
    key, setting = server.decision_scope("pushes", host, host_claimed(headers, named))
    entry.update(rule="unchecked", ruleset=PUBLISH_RULESET)
    if setting != "ask":
        entry["approval"] = decide_answer([(key, setting)])
        if setting == "deny":
            entry["decision"] = "deny"
            raise PublishRefused(f"{reason}; refused without a question ({decide_text(key, 'deny')})",
                                 publish_record(host, kind, "deny", [], unchecked=why))
        entry["privacy"] = publish_record(host, kind, "ask", [], unchecked=why, approved=True, decided=f"{key}=allow")
        return rest
    if server.asker is None:
        raise PublishRefused(f"{reason}, so it is refused; send it in a form the proxy reads, or ask the user to publish "
                             "it", publish_record(host, kind, "deny", [], unchecked=why))
    entry["decision"] = "ask"
    read = hashlib.sha256(b"".join(data)).hexdigest()  # (what was read of it: the question is about this request)
    answer = server.http_ask({"rule": "unchecked", "ruleset": PUBLISH_RULESET, "reason": reason}, method, url, authority,
                             path or "/", None, server.asked_by(record), exact=[target, header(headers, "host"), read],
                             more={"category": "pushes", "privacy": {"host": host, "kind": kind, "unchecked": why}})
    entry["approval"] = approval_record(answer)
    if answer.get("decision") != "allow":
        raise PublishRefused(not_approved(answer, reason), publish_record(host, kind, "ask", [], unchecked=why))
    entry["privacy"] = publish_record(host, kind, "ask", [], unchecked=why, approved=True)
    return rest


def utc_stamp(seconds):
    """SECONDS (since the epoch) as the logs write a time: 2026-11-27T10:15:00Z."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


# --- the throttle: refused writes pause the run's checked writes ---------------------------------------------------
#
# Each refusal names the rule's id, its reason and the line: an agent that tries variants of a text one after another
# would learn what a rule looks for. So PRIVACY_THROTTLE[0] writes or pushes refused for blocking findings (any rule
# set's: built-in, derived, the human's own - one count) within PRIVACY_THROTTLE[1] seconds pause every write and push
# the check covers for PRIVACY_PAUSE seconds: refused unread, with a text that says until when (and nothing about any
# rule; a push gets it as git's error text, push_rejection), the agent's pre-check refused too. The pause is a record of the
# connection log once ("privacy-pause": the launcher's safeguards notify the human, the app and the web show it); the
# human lifts it early (sandbox-ai net resume-writes RUN: the supervisor writes PRIVACY_RESUME_FILE, which the proxy
# reads). A human's "no" to a warning and the pre-check's findings do not count: neither is the agent trying its luck
# against the rules (the pre-check has its own limits, PRECHECK_RATE).
PRIVACY_THROTTLE = (3, 300)    # refused writes and pushes, seconds
PRIVACY_PAUSE = 900            # seconds the checked writes stay refused
PRIVACY_RESUME_FILE = "privacy-resume.json"  # in PROXY_RUN: written by the supervisor (net resume-writes)
PRIVACY_PAUSE_FILE = "privacy-pause.json"    # in PROXY_RUN: written by the proxy, read by the supervisor (net show)
SSH_THROTTLE = (3, 600)        # refused calls of an SSH key's tools, seconds (docs/design/ssh-keys.md)
SSH_PAUSE = 900                # seconds the key's tools stay paused after that


class PrivacyThrottle:
    """One run's refused writes (the proxy's), and its pause. The counting - so many refusals within so many seconds
    pause everything the throttle guards, a pause the human can lift, an event when it begins and one when it ends - is
    the code of SshThrottle too (the refused calls of an SSH key: a class of its own, below): its pause, events and files
    are class attributes."""
    PAUSE = PRIVACY_PAUSE
    PAUSE_EVENT, RESUME_EVENT = "privacy-pause", "privacy-resume"
    PAUSE_FILE, RESUME_FILE = PRIVACY_PAUSE_FILE, PRIVACY_RESUME_FILE

    def __init__(self, server, clock=time.time, run_dir=None, limit=PRIVACY_THROTTLE):
        self.server, self.clock, self.limit = server, clock, limit
        self.run_dir = Path(run_dir) if run_dir is not None else None
        self.lock, self.times, self.until, self.since, self.pauses, self.resume_seen = \
            threading.Lock(), collections.deque(), None, None, 0, None

    def resumed(self):
        """When the human last lifted a pause (PRIVACY_RESUME_FILE's "time"), or None."""
        if self.run_dir is None:
            return None
        path = self.run_dir / self.RESUME_FILE
        try:
            mtime = path.stat().st_mtime_ns
            if self.resume_seen is None or self.resume_seen[0] != mtime:
                value = json.loads(path.read_bytes()[:4096]).get("time")
                self.resume_seen = (mtime, float(value) if isinstance(value, (int, float)) else None)
        except (OSError, ValueError, AttributeError, RecursionError):
            return None
        return self.resume_seen[1]

    def paused(self):
        """The end of the run's pause (seconds since the epoch) while it lasts, else None."""
        with self.lock:
            if self.until is None:
                return None
            now, lifted = self.clock(), self.resumed()
            if now < self.until and not (lifted is not None and lifted >= self.since):
                return self.until
            by = "the human (sandbox-ai net resume-writes)" if now < self.until else "its end"
            self.until, self.since = None, None
            self.times.clear()
        self.server.log({"event": self.RESUME_EVENT, "by": by})
        self.write_state(None)
        return None

    def refused(self, host, kind):
        """A write to HOST was refused for blocking findings: counted; the end of the pause it starts, or None."""
        return self.counted(host, kind)[0]

    def counted(self, host, kind):
        """A write or push to HOST was refused for blocking findings: (the end of the pause it starts or None, the end
        of the pause that was on already when it was refused or None). Writes sent at once all pass paused() before the
        text checker (one at a time) answers the first: one refused while a pause is on must be refused as a paused one
        is, naming no rule - else the agent learns a rule per write it sends at once (review 24h 1)."""
        self.paused()  # (a pause that ended or was lifted is over first)
        with self.lock:
            now = self.clock()
            if self.until is not None and now < self.until:
                return None, self.until
            while self.times and now - self.times[0] >= self.limit[1]:
                self.times.popleft()
            self.times.append(now)
            if self.until is not None or len(self.times) < self.limit[0]:
                return None, None
            self.until, self.since, self.pauses = now + self.PAUSE, now, self.pauses + 1
            until, count = self.until, len(self.times)
        self.server.log({"event": self.PAUSE_EVENT, "until": utc_stamp(until), "refused": count,
                         "window": self.limit[1], "seconds": self.PAUSE, "pauses": self.pauses,
                         "host": printable_text(host, 200), "kind": printable_text(kind, 40)})
        self.write_state(until)
        return until, None

    def write_state(self, until):
        if self.run_dir is None:
            return
        with contextlib.suppress(OSError):
            write_new(self.run_dir / self.PAUSE_FILE, json.dumps(
                {"paused": until is not None, **({"until": utc_stamp(until)} if until else {}),
                 "pauses": self.pauses}), 0o644)

    @staticmethod
    def pause_said(until):
        return (f"Writes are paused until {utc_stamp(until)}: {PRIVACY_THROTTLE[0]} writes or pushes were refused by "
                f"the privacy check within {PRIVACY_THROTTLE[1] // 60} minutes. Every write and push it covers is "
                "refused until then, unread; the user can lift it (sandbox-ai net resume-writes).")

    def refusal(self, kind, host, until):
        """The text of a write refused during the pause: until when and why, nothing about any rule."""
        return (f"privacy: this {kind} to {host} was not sent and not checked: the run's writes are paused until "
                f"{utc_stamp(until)} ({PRIVACY_THROTTLE[0]} writes or pushes were refused by the privacy check within "
                f"{PRIVACY_THROTTLE[1] // 60} minutes). Do not try variants of the text; change what the refusals "
                "named, wait, or ask the user to lift the pause (sandbox-ai net resume-writes).")


class McpCallLog:
    """What a throttle writes its events to (server.log): the call log of an MCP gateway."""

    def __init__(self, gateway):
        self.gateway = gateway

    def log(self, record):
        self.gateway.emit("sandbox-ai-mcp-call", record)


class SshThrottle(PrivacyThrottle):
    """The refused calls of one SSH key's MCP server (sandbox-ai ssh-keys; docs/design/ssh-keys.md) counted as the privacy
    check's refused writes are: SSH_THROTTLE[0] refusals within SSH_THROTTLE[1] seconds are a circumvention attempt - an
    event "ssh-circumvention" in the server's call log (the safeguards tell the human; sandbox-ai ssh-keys log --refused)
    - and every call of the key's tools is refused for SSH_PAUSE seconds. The agent is told that, never which rule it met."""
    PAUSE = SSH_PAUSE
    PAUSE_EVENT, RESUME_EVENT = "ssh-circumvention", "ssh-resume"
    PAUSE_FILE, RESUME_FILE = "ssh-pause.json", "ssh-resume.json"

    def __init__(self, server, clock=time.time, run_dir=None, limit=None):
        super().__init__(server, clock, run_dir, limit or SSH_THROTTLE)

    def refusal(self, tool, until):
        """The text of a call refused during the pause: until when and why, nothing about any rule."""
        return (f"ssh-refused ssh-paused: the SSH tools of this key are paused until {utc_stamp(until)}: "
                f"{self.limit[0]} calls were refused within {max(1, self.limit[1] // 60)} minutes, which looks like an "
                "attempt to get round the rules. Do not try variants; say what you need from the target, wait, or ask the "
                "user (sandbox-ai ssh-keys log --refused shows what was refused).")

    def pause_said(self, until):
        return (f"{self.limit[0]} calls were refused within {max(1, self.limit[1] // 60)} minutes: an attempt to get round the "
                f"rules. The SSH tools of this key are paused until {utc_stamp(until)}.")


THROTTLE_MADE = threading.Lock()


def privacy_pause_state(run_dir):
    """{"until", "pauses"} of the run's pause while it lasts (PRIVACY_PAUSE_FILE, the proxy's), else None."""
    try:  # (written by the proxy's user: never through a link)
        fd = os.open(Path(run_dir) / PRIVACY_PAUSE_FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as stream:
            state = json.loads(stream.read(4096))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(state, dict) or not state.get("paused") or not isinstance(state.get("until"), str):
        return None
    try:
        import calendar
        ends = calendar.timegm(time.strptime(state["until"], "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return None
    if ends <= time.time():
        return None
    return {"until": printable_text(state["until"], 40),
            "pauses": state["pauses"] if isinstance(state.get("pauses"), int) else 1}


def resume_writes(run_dir, clock=time.time):
    """Lift the pause of the run's checked writes: PRIVACY_RESUME_FILE in the proxy's RUN_DIR, which the proxy reads at
    the next write. {"was": the pause as it was, or None}."""
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        raise ValueError("this sandbox runs without the connection proxy: nothing pauses its writes")
    was = privacy_pause_state(run_dir)
    write_new(run_dir / PRIVACY_RESUME_FILE, json.dumps({"time": clock()}), 0o644)
    return {"was": was}


def privacy_throttle(server):
    """SERVER's PrivacyThrottle (made at its first use; its run directory holds the resume and the state file)."""
    throttle = getattr(server, "privacy_throttle_", None)
    if throttle is None:
        with THROTTLE_MADE:
            throttle = getattr(server, "privacy_throttle_", None)
            if throttle is None:
                throttle = server.privacy_throttle_ = PrivacyThrottle(server, run_dir=getattr(server, "run_dir", None))
    return throttle


def publish_refusal(server, client, refused, entry, headers):
    """Answer a write the publish check refused (a 403 in the shape forges' clients read: "message", GraphQL's
    "errors") and log it."""
    message = f"sandbox-ai: {refused.reason}"
    body = json.dumps({"message": message, "errors": [{"message": message}]}).encode() + b"\n"
    send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: application/json\r\nConnection: close\r\n"
             + f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
    entry.setdefault("ruleset", PUBLISH_RULESET)
    entry.setdefault("decision", "deny")
    server.log({**entry, "event": "denied", "reason": refused.reason, "privacy": refused.record,
                "request": {"headers": record_headers(headers)}})


# --- the agent's pre-check of a text: sandbox-ai-privacy-check -------------------------------------------------------
#
# The agent may ask before it sends: `sandbox-ai-privacy-check FILE` (the session's bin folder) hands a text to the
# proxy over PRECHECK_SOCKET, the proxy asks its text checker (the rules stay with it, outside the sandbox) and answers
# per finding the line of the text, the rule's id, severity and reason - never the pattern, never the matched text.
# That makes it an oracle for the rules: at most PRECHECK_LIMIT bytes a call and PRECHECK_RATE calls a minute, every
# call a record in the connection log (event "privacy-precheck", with the run's count), which Activity, Safeguards and
# the report show. Without the proxy (--no-proxy) or with the privacy check off there is no socket: the command says
# so.

PRECHECK_DIR = Path(AGENT_HELPERS.PRECHECK_DIR)
PRECHECK_SOCKET = Path(AGENT_HELPERS.PRECHECK_SOCKET)
PRECHECK_LIMIT = AGENT_HELPERS.PRECHECK_LIMIT      # bytes of one text
PRECHECK_UNAVAILABLE = AGENT_HELPERS.PRECHECK_UNAVAILABLE
PRECHECK_RATE = (30, 60)       # calls, seconds
# Per caller (the peer process of the socket, SO_PEERCRED) and in text: one process cannot use up the run's calls, and
# what may be asked is bounded in size too - the answer names a rule per line, so a text of many guesses is a way to learn
# what a rule holds (the user's security check 2026-12-13, LP-8). The totals are the run's, as the calls are.
PRECHECK_CALLERS = 256                 # processes kept in the table
PRECHECK_CALLER_RATE = (20, 60)       # calls of one process, seconds
PRECHECK_BYTES_RATE = (256 << 10, 60)  # bytes of text in all, seconds
PRECHECK_SECONDS = 10          # how long the proxy waits for a caller's text
PRECHECK_AT_ONCE = 4           # calls answered at once; more are refused at once


def peer_process(connection):
    """The process id of the peer of the Unix socket CONNECTION (SO_PEERCRED), or None where the kernel does not say (0:
    a process of another PID namespace)."""
    try:
        pid = struct.unpack("3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))[0]
    except (OSError, struct.error, AttributeError):
        return None
    return pid or None


class Precheck:
    """The proxy's side of the pre-check: the rate limit, the run's count, the answers."""

    def __init__(self, server, clock=time.monotonic):
        self.server, self.clock, self.calls, self.times = server, clock, 0, collections.deque()
        self.callers, self.sizes = {}, collections.deque()  # {process: its call times}, (time, bytes) of the answered
        self.lock, self.slots = threading.Lock(), threading.BoundedSemaphore(PRECHECK_AT_ONCE)

    def limit(self, now, size, caller):
        """The reason a call of SIZE bytes by CALLER (a process id, or None: not known) at NOW is over a limit, else None;
        a call within them is counted. Under the lock."""
        while self.times and now - self.times[0] >= PRECHECK_RATE[1]:
            self.times.popleft()
        while self.sizes and now - self.sizes[0][0] >= PRECHECK_BYTES_RATE[1]:
            self.sizes.popleft()
        times = self.callers.get(caller) if caller is not None else None
        while times and now - times[0] >= PRECHECK_CALLER_RATE[1]:
            times.popleft()
        if len(self.times) >= PRECHECK_RATE[0]:
            return f"more than {PRECHECK_RATE[0]} checks in {PRECHECK_RATE[1]} s"
        if times is not None and len(times) >= PRECHECK_CALLER_RATE[0]:
            return (f"more than {PRECHECK_CALLER_RATE[0]} checks in {PRECHECK_CALLER_RATE[1]} s from one process (the "
                    "run's other processes may still ask)")
        if sum(n for _, n in self.sizes) + size > PRECHECK_BYTES_RATE[0]:
            return f"more than {PRECHECK_BYTES_RATE[0] >> 10} KiB of text in {PRECHECK_BYTES_RATE[1]} s"
        self.times.append(now)
        self.sizes.append((now, size))
        if caller is not None:
            if caller not in self.callers and len(self.callers) >= PRECHECK_CALLERS:
                self.callers.pop(next(iter(self.callers)))  # (the oldest: the table stays small)
            self.callers.setdefault(caller, collections.deque()).append(now)
        return None

    def answer(self, data, cut=False, caller=None):
        """{"ok", "findings": [{"line", "id", "severity", "reason"}], "refused"?} for the text DATA (CUT: it was longer
        than PRECHECK_LIMIT; CALLER: the process asking, if known); every call logged."""
        with self.lock:
            now = self.clock()
            self.calls += 1
            calls = self.calls
            limited = self.limit(now, len(data), caller)
        record = {"event": "privacy-precheck", "calls": calls, "bytes": len(data)}
        refused, findings = None, []
        paused = privacy_throttle(self.server).paused()
        if paused:
            refused = (f"the run's writes are paused until {utc_stamp(paused)} ({PRIVACY_THROTTLE[0]} writes or "
                       f"pushes were refused by the privacy check within {PRIVACY_THROTTLE[1] // 60} minutes), and so is this "
                       "check; the user can lift it (sandbox-ai net resume-writes)")
        elif cut:
            refused = f"the text is larger than {PRECHECK_LIMIT >> 10} KiB; check it in parts of at most that"
        elif limited:
            refused = f"{limited}; wait, then check again (every check is logged)"
        else:
            text = publish_text_of(data)
            if text is None:
                refused = "the text is not UTF-8 text"
            else:
                try:
                    found = self.server.text_checker.ask({"precheck": True,
                                                          "texts": [{"label": "text", "path": "", "text": text}]})
                    findings = [{"line": f.get("line"), "id": printable_text(f.get("id"), 120),
                                 "severity": f.get("severity"), "reason": printable_text(f.get("reason"), 300)}
                                for f in found["findings"] if isinstance(f, dict)]
                except (ValueError, AttributeError) as exc:
                    refused = f"the privacy check is not available ({exc})"
        record.update(found=len(findings), blocking=sum(f["severity"] == "block" for f in findings),
                      **({"refused": refused} if refused else {}))
        self.server.log(record)
        return {"ok": refused is None, "findings": findings, **({"refused": refused} if refused else {})}

    def handle(self, connection):
        try:
            connection.settimeout(PRECHECK_SECONDS)
            data = b""
            while len(data) <= PRECHECK_LIMIT:
                chunk = connection.recv(65536)
                if not chunk:
                    break
                data += chunk
            cut = len(data) > PRECHECK_LIMIT
            answer = self.answer(data[:PRECHECK_LIMIT], cut, peer_process(connection))
            connection.sendall((json.dumps(answer) + "\n").encode())
        except OSError:
            pass
        finally:
            connection.close()
            self.slots.release()

    def serve(self, listener):
        """Answer pre-checks on LISTENER (bound by proxy_main while it may) until it is closed."""
        while True:
            try:
                connection, _ = listener.accept()
            except OSError as exc:
                if accept_transient(exc):
                    continue
                return
            if not self.slots.acquire(blocking=False):
                with contextlib.suppress(OSError):
                    connection.sendall(json.dumps({"ok": False, "findings": [], "refused": (
                        f"more than {PRECHECK_AT_ONCE} checks at once")}).encode() + b"\n")
                connection.close()
                continue
            try:
                threading.Thread(target=self.handle, args=(connection,), daemon=True).start()
            except RuntimeError:  # no thread to be had (the pids limit): this connection only, its slot given back
                connection.close()
                self.slots.release()
                time.sleep(0.1)


def precheck_listener(path=PRECHECK_SOCKET):
    """The pre-check's socket, bound as root before the proxy drops its privileges: a folder of its own (made new, not
    taken over), the socket open to the sandbox's users (each call is limited and logged); None where it cannot be."""
    directory = Path(path).parent
    try:
        with contextlib.suppress(FileExistsError):
            directory.mkdir(mode=0o755)
        info = os.lstat(directory)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            return None
        os.chmod(directory, 0o755)
        listener = listen_unix(str(path))
        os.chmod(path, 0o666)
        return listener
    except OSError:
        return None


def privacy_precheck(arguments, socket_path=PRECHECK_SOCKET, out=None, err=None, stdin=None):
    """sandbox-ai-privacy-check [FILE|-] in the sandbox (agent_helpers.py: the one implementation)."""
    return AGENT_HELPERS.privacy_precheck(arguments, socket_path, out, err, stdin)
