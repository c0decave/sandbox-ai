#!/usr/bin/env python3
"""The runtime of sandbox-ai's ARTEX container (Containerfile.artex; --artex, artex.py): mounted read-only at
/sandbox-artex at every start with its configuration, run by the image's python3 as the image's user artex (1000), so
that a new sandbox-ai needs no rebuild of the image.

  artex_runtime.py serve     (the container's command) PostgreSQL, then ARTEX, until the run ends
  artex_runtime.py connect   one connection of the console's forward: this process's standard input and output to
                             ARTEX's console on the container's loopback (artex.py runs it with podman exec for each
                             connection to the host's 127.0.0.1:PORT)

serve, in this order:
- the data folder (DATA: a tmpfs, or the session's Podman volume with --artex-data session): pg (PostgreSQL's cluster),
  data (ARTEX's -data: its SQLite stores, its workspace), keys (the JWT signing key, outside the workspace ARTEX's file
  manager shows), skills (ARTEX's skills, copied from the image the first time), home;
- PostgreSQL 15 of the image, on a Unix socket only (listen_addresses empty: no TCP port in the pod, the agent
  reaches none of it), trusting only this user;
- ARTEX on 127.0.0.1:PORT (its console and API) and 127.0.0.1:PROXY_PORT (its recording proxy), with sandbox-ai's
  build's -admin-password-file: the password sandbox-ai chose reaches ARTEX through a pipe that only ARTEX reads,
  never its environment, and is set before ARTEX listens; the console is ready (the port the sandbox waits for)
  only then. ARTEX's environment is made here, not inherited: its LLM's placeholders (never a key: the connection
  proxy adds it on the wire), the run's CA, the switches that keep its tools from installing anything, and nothing
  else of the container's.

Before PostgreSQL: a postmaster.pid a hard kill left on the kept data is removed unless a postgres of this data
folder runs (clear_stale_lock). Before ARTEX: its token signing key (keys/jwt.key) is new at every start, so that the
tokens of the last run die with its password (rotate_signing_key).

ARTEX's exit status 75 (the console's restore of a backup, applied by the next start) starts it again, up to five
times in a run. ARTEX ending otherwise once its console was up (a crash, out of memory) starts it again too, after
CRASH_BACKOFF seconds, twice as long each time, at most CRASH_RESTARTS times (a run of CRASH_STABLE seconds starts a
new count); ending before its console was up ends the run at once with its status (128 + N for signal N), so that the
launcher fails the start with its output.

PostgreSQL ending (out of memory, a full disk) stops ARTEX and ends the run with PG_ENDED_STATUS. It is not started
again here: a postmaster that ended may leave its backends and their shared memory behind, and a new one on the same
data is not safe then; the session's next start is (its data kept).

SIGTERM (the run ends: podman stop, through pid1.py) stops ARTEX (ARTEX_STOP_WAIT seconds), then PostgreSQL (its fast
shutdown, PG_STOP_WAIT seconds): both within artex.STOP_SECONDS, the stop's time. Any end of the runtime ends the
container; the launcher watches it (artex.watch) and says why.

Standard library only (Python 3.9 or later; the image's is Debian's 3.11).
"""
import base64
import contextlib
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import string
import signal
import socket
import subprocess
import sys
import threading
import time

MOUNT = Path("/sandbox-artex")
CONFIG = MOUNT / "config.json"
CA = MOUNT / "ca"  # the run's CA certificate (ca.pem and its <subject hash>.0) when the proxy runs, mounted by artex.py
SYSTEM_BUNDLE = Path("/etc/ssl/certs/ca-certificates.crt")  # the image's CAs (Debian's ca-certificates)
SYSTEM_CERTS = "/etc/ssl/certs"  # their folder, with OpenSSL's hash links
TRUST = Path("/tmp/sandbox-ai-trust")  # the bundle of both, made at the start (trust_store): the root is read-only
BINARY = Path("/opt/artex/bin/artex")
SKILLS = Path("/opt/artex/skills")
POSTGRES = Path("/usr/lib/postgresql/15/bin")
SOCKET_DIR = Path("/tmp/artex-pg")
DATABASE = "artex"
DB_USER = "artex"
PASSWORD_ENV = "SANDBOX_AI_ARTEX_PASSWORD"  # artex.PASSWORD_ENV: podman create --env NAME, its value from podman's
PASSWORD_MIN = 8  # ARTEX's own (server/auth.go minPasswordRunes)
PG_WAIT = 90
RESTART_STATUS = 75  # ARTEX's exit status after the console's restore of a backup (EX_TEMPFAIL): started again to apply it
RESTARTS = 5  # at most this many such restarts in a run
CRASH_RESTARTS = 3  # ARTEX ending otherwise once its console was up: started again at most this often in a row
CRASH_BACKOFF = 2  # seconds before the first such start, doubled for each further one
CRASH_STABLE = 600  # a run of ARTEX this long (seconds) starts a new count
PG_ENDED_STATUS = 69  # the runtime's status when PostgreSQL ended (EX_UNAVAILABLE; artex.ENDED_WHY)
ARTEX_STOP_WAIT = 10  # at the run's end: ARTEX's own shutdown (its HTTP server's 5 s, its stores), at most
PG_STOP_WAIT = 8  # then PostgreSQL's fast shutdown, at most
SIGNING_KEY = "jwt.key"  # ARTEX's token signing key in its -keys folder (server/auth.go jwtKeyFilename)
CHROMIUM = "/usr/lib/chromium/chromium"
# What ARTEX's environment holds besides its LLM's and the CA's (environment()): nothing of the container's.
FIXED = {
    "PATH": "/usr/local/bin:/usr/bin:/bin",
    "LANG": "C.UTF-8",
    # norma installs ripgrep with npm when rg is missing (tool/ripgrep.go); the image has rg, and this keeps it so.
    "NORMA_RIPGREP_NO_INSTALL": "1",
    # Nothing that reports usage: Next.js (only at the build), and the general switch some tools honour.
    "NEXT_TELEMETRY_DISABLED": "1",
    "DO_NOT_TRACK": "1",
    # The image's Playwright MCP and CLI on the image's Chromium, headless; Chromium's own sandbox needs user
    # namespaces the container does not give (the container is the boundary, with sandbox-ai's around it).
    "PLAYWRIGHT_MCP_EXECUTABLE_PATH": CHROMIUM,
    "PLAYWRIGHT_MCP_HEADLESS": "1",
    "PLAYWRIGHT_MCP_SANDBOX": "0",
    "PLAYWRIGHT_BROWSERS_PATH": "/nonexistent",  # never a browser download of Playwright's own
    "PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD": "1",
}
# What sandbox-ai's start may give ARTEX of its LLM (artex.llm_environment): placeholders and addresses only.
LLM_KEYS = ("ARTEX_LLM_PROVIDER", "ARTEX_LLM_MODEL", "ARTEX_LLM_BASE_URL", "ANTHROPIC_API_KEY", "OPENAI_API_KEY",
            "ARTEX_LLM_CONTEXT_K", "ARTEX_LLM_MAX_TOKENS")
# Of those, the numbers (patch 0013: the model's context window in K tokens, the answer limit): digits only.
LLM_NUMBERS = ("ARTEX_LLM_CONTEXT_K", "ARTEX_LLM_MAX_TOKENS")


def say(text):
    print(f"sandbox-ai artex: {text}", file=sys.stderr, flush=True)


def load_config(path=CONFIG):
    config = json.loads(Path(path).read_text())
    for key in ("port", "proxy_port"):
        if not isinstance(config.get(key), int) or not 1 <= config[key] <= 65535:
            raise ValueError(f"config.json: {key} is no port")
    if not isinstance(config.get("data"), str) or not config["data"].startswith("/"):
        raise ValueError("config.json: data is no absolute path")
    llm = config.get("llm") or {}
    if not isinstance(llm, dict) or any(key not in LLM_KEYS or not isinstance(value, str) for key, value in llm.items()):
        raise ValueError(f"config.json: llm holds only {', '.join(LLM_KEYS)}")
    for key in LLM_NUMBERS:
        if key in llm and not (llm[key].isascii() and llm[key].isdigit() and 0 < int(llm[key]) < 1 << 24):
            raise ValueError(f"config.json: llm {key} is no positive number")
    return config


def folders(data):
    """The data folder's parts, made (0700) when missing."""
    data = Path(data)
    found = {name: data / name for name in ("pg", "data", "keys", "skills", "home")}
    for path in found.values():
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return found


def seed_skills(target, source=None):
    """ARTEX's skills from the image into the data folder, once (an emptied folder stays as you left it then)."""
    target, source = Path(target), Path(source or SKILLS)
    marker = target / ".sandbox-ai-seeded"
    if marker.exists() or not source.is_dir():
        return False
    for entry in source.iterdir():
        destination = target / entry.name
        if destination.exists():
            continue
        if entry.is_dir():
            shutil.copytree(entry, destination, symlinks=True)
        else:
            shutil.copy2(entry, destination)
    marker.touch()
    return True


def dsn(socket_dir):
    """ARTEX_PG_DSN: PostgreSQL over its Unix socket (pgx takes a host that is a folder as one)."""
    return f"host={socket_dir} user={DB_USER} dbname={DATABASE} sslmode=disable"


# DER string types OpenSSL's canonical name encoding (x509_name_canon) turns into lowercased UTF8String, with how
# their bytes are characters: UTF8String, PrintableString, T61String, IA5String, VisibleString, UniversalString, BMP.
CANON_STRINGS = {0x0c: "utf-8", 0x13: "latin-1", 0x14: "latin-1", 0x16: "latin-1", 0x1a: "latin-1",
                 0x1c: "utf-32-be", 0x1e: "utf-16-be"}
SPACE = b" \t\n\v\f\r"


def der_items(data, start=0, end=None):
    """[(tag, the whole item, its content)] of the DER items in DATA[START:END]; ValueError when they do not parse."""
    end = len(data) if end is None else end
    found, at = [], start
    while at < end:
        if at + 2 > end or data[at] & 0x1f == 0x1f:
            raise ValueError("not DER")
        tag, length, head = data[at], data[at + 1], at + 2
        if length & 0x80:
            count = length & 0x7f
            if not 0 < count <= 4 or head + count > end:
                raise ValueError("not DER")
            length, head = int.from_bytes(data[head:head + count], "big"), head + count
        if head + length > end:
            raise ValueError("not DER")
        found.append((tag, data[at:head + length], data[head:head + length]))
        at = head + length
    return found


def der(tag, content):
    size = len(content)
    if size < 0x80:
        return bytes([tag, size]) + content
    count = (size.bit_length() + 7) // 8
    return bytes([tag, 0x80 | count]) + size.to_bytes(count, "big") + content


def canonical_value(tag, content):
    """One attribute's value as OpenSSL's canonical encoding has it: a string's text trimmed, its runs of white space
    one space, ASCII lowercased, as a UTF8String; any other value as it is."""
    if tag not in CANON_STRINGS:
        return der(tag, content)
    text = content.decode(CANON_STRINGS[tag]).encode("utf-8").strip(SPACE)
    out, at = bytearray(), 0
    while at < len(text):
        byte = text[at]
        if byte in SPACE:
            out.append(0x20)
            while at < len(text) and text[at] in SPACE:
                at += 1
            continue
        out.append(byte + 32 if 0x41 <= byte <= 0x5a else byte)
        at += 1
    return der(0x0c, bytes(out))


def certificate_der(pem):
    """The DER of the first certificate in PEM (bytes or text); ValueError when there is none."""
    text = pem.decode("ascii", "replace") if isinstance(pem, bytes) else str(pem)
    begin, end = "-----BEGIN CERTIFICATE-----", "-----END CERTIFICATE-----"
    if begin not in text or end not in text.split(begin, 1)[1]:
        raise ValueError("no certificate")
    try:
        data = base64.b64decode("".join(text.split(begin, 1)[1].split(end, 1)[0].split()), validate=True)
    except ValueError as exc:
        raise ValueError(f"not a certificate: {exc}") from None
    if not data:
        raise ValueError("no certificate")
    return data


def subject_hash(pem):
    """OpenSSL's subject hash of the first certificate in PEM (bytes): the name of its link in a CA folder (`<hash>.0`,
    what `openssl x509 -hash` says), computed here - a Mac's openssl is LibreSSL, and a host may have none. ValueError
    when PEM holds no certificate."""
    data = certificate_der(pem)
    try:
        (tag, _, certificate), = der_items(data)
        tbs = der_items(certificate)[0]
        fields = der_items(tbs[2])
        if fields and fields[0][0] == 0xa0:  # [0] version
            fields = fields[1:]
        subject = fields[4]  # serial, signature, issuer, validity, subject
        if tag != 0x30 or tbs[0] != 0x30 or subject[0] != 0x30:
            raise ValueError("not a certificate")
        canonical = b""
        for rdn_tag, _, rdn in der_items(subject[2]):
            if rdn_tag != 0x31:
                raise ValueError("not a name")
            entries = []
            for _, _, ava in der_items(rdn):
                (_, oid, _), (value_tag, _, value) = der_items(ava)
                entries.append(der(0x30, oid + canonical_value(value_tag, value)))
            canonical += der(0x31, b"".join(sorted(entries)))  # (DER's SET OF: in order of their encodings)
    except (ValueError, IndexError, UnicodeDecodeError, TypeError) as exc:
        raise ValueError(f"not a certificate: {exc}") from None
    return f"{int.from_bytes(hashlib.sha1(canonical).digest()[:4], 'little'):08x}"


def trust_store(ca_dir=CA, target=TRUST, system=SYSTEM_BUNDLE):
    """TARGET/ca-bundle.pem: the image's CAs (SYSTEM) and the run's (CA_DIR/ca.pem) in one file, for the tools that
    take one (SSL_CERT_FILE, CURL_CA_BUNDLE, REQUESTS_CA_BUNDLE); its path, or None without the run's CA."""
    try:
        ca = (Path(ca_dir) / "ca.pem").read_bytes()
    except OSError:
        return None
    try:
        known = Path(system).read_bytes()
    except OSError:
        known = b""
    if known and not known.endswith(b"\n"):
        known += b"\n"
    target = Path(target)
    target.mkdir(mode=0o755, parents=True, exist_ok=True)
    bundle = target / "ca-bundle.pem"
    temporary = target / f".ca-bundle.{os.getpid()}.tmp"
    temporary.write_bytes(known + ca)
    temporary.chmod(0o644)
    os.replace(temporary, bundle)
    return bundle


def environment(config, socket_dir=None, ca_dir=CA, bundle=None):
    """ARTEX's whole environment: FIXED, its database, its folders, its LLM's placeholders and the run's CA (BUNDLE:
    trust_store's, the image's CAs and the run's)."""
    parts = {name: Path(config["data"]) / name for name in ("data", "keys", "skills", "home")}
    env = dict(FIXED)
    env.update({"HOME": str(parts["home"]), "ARTEX_PG_DSN": dsn(socket_dir or SOCKET_DIR),
                "ARTEX_SKILL_DIR": str(parts["skills"]), "ARTEX_CONFIG": str(parts["home"] / "config.json")})
    env.update(config.get("llm") or {})
    ca = Path(ca_dir) / "ca.pem"
    if ca.is_file():
        # OpenSSL (curl, Python, nmap) and Go read every folder of SSL_CERT_DIR (split at ':'), OpenSSL by the hash
        # link artex.trust_files wrote: the one that is left when ARTEX's capture gives its worker its own CA in
        # SSL_CERT_FILE and both bundles. Node takes the run's CA on top of its own; Chromium has the policy.
        env.update({"SSL_CERT_FILE": str(bundle or SYSTEM_BUNDLE), "SSL_CERT_DIR": f"{SYSTEM_CERTS}:{ca_dir}",
                    "NODE_EXTRA_CA_CERTS": str(ca)})
        if bundle:  # (git's libcurl reads no SSL_CERT_*: its own variable)
            env.update({name: str(bundle) for name in ("CURL_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "GIT_SSL_CAINFO")})
    return env


def command(config, data_parts, password_fd):
    """ARTEX's command line: both listeners on the loopback, the password through the inherited pipe."""
    return [str(BINARY), "-addr", f"127.0.0.1:{config['port']}", "-proxy", f"127.0.0.1:{config['proxy_port']}",
            "-data", str(data_parts["data"]), "-keys", str(data_parts["keys"]),
            "-admin-password-file", f"/dev/fd/{password_fd}"]


def init_cluster(pgdata, run=subprocess.run):
    """PostgreSQL's cluster in PGDATA, once: its superuser this user (artex), only local connections, trusted
    (the socket's folder is this user's alone)."""
    if (Path(pgdata) / "PG_VERSION").exists():
        return False
    done = run([str(POSTGRES / "initdb"), "-D", str(pgdata), "-U", DB_USER, "--auth=trust", "--encoding=UTF8",
                "--locale=C.UTF-8", "--no-instructions"], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"initdb failed: {(done.stderr or done.stdout or '').strip()[-400:]}")
    return True


def postgres_command(pgdata, socket_dir):
    return [str(POSTGRES / "postgres"), "-D", str(pgdata), "-k", str(socket_dir), "-c", "listen_addresses=",
            "-c", "unix_socket_permissions=0700", "-c", "dynamic_shared_memory_type=mmap",
            "-c", "logging_collector=off", "-c", "max_connections=60"]


def psql(sql, socket_dir, database="postgres", run=subprocess.run):
    return run([str(POSTGRES / "psql"), "-h", str(socket_dir), "-U", DB_USER, "-d", database, "-Atqc", sql],
               stdin=subprocess.DEVNULL, capture_output=True, text=True)


def await_postgres(process, socket_dir, run=subprocess.run, sleep=time.sleep, clock=time.monotonic,
                   wait=PG_WAIT):
    """PostgreSQL answers on its socket (within WAIT seconds), and the database ARTEX uses is there."""
    end = clock() + wait
    while True:
        if process.poll() is not None:
            raise RuntimeError(f"PostgreSQL ended at its start (exit status {process.returncode})")
        if (Path(socket_dir) / ".s.PGSQL.5432").exists() and psql("SELECT 1", socket_dir, run=run).returncode == 0:
            break
        if clock() > end:
            raise RuntimeError(f"PostgreSQL did not answer within {wait} s")
        sleep(0.5)
    found = psql(f"SELECT 1 FROM pg_database WHERE datname = '{DATABASE}'", socket_dir, run=run)
    if found.returncode == 0 and found.stdout.strip() == "1":
        return False
    made = run([str(POSTGRES / "createdb"), "-h", str(socket_dir), "-U", DB_USER, DATABASE],
               stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if made.returncode != 0:
        raise RuntimeError(f"createdb failed: {(made.stderr or '').strip()[-400:]}")
    return True


def clear_stale_lock(pgdata, proc=Path("/proc")):
    """PGDATA's postmaster.pid removed when no postgres of PGDATA runs under the PID it names (True), else kept
    (False; and when there is none). A hard kill leaves it on the kept data; PostgreSQL ignores it only when that PID
    is no process, and in a new container that number can be another one (then: "lock file already exists")."""
    lock = Path(pgdata) / "postmaster.pid"
    try:
        first = lock.read_text(errors="replace").split("\n", 1)[0].strip()
    except FileNotFoundError:
        return False
    except OSError:
        first = ""
    if first.isdigit():
        try:
            words = (Path(proc) / first / "cmdline").read_bytes().split(b"\0")
        except OSError:
            words = []
        if words and os.path.basename(words[0]) == b"postgres" and str(pgdata).encode() in words:
            return False
    with contextlib.suppress(FileNotFoundError):
        lock.unlink()
    say(f"removed the stale postmaster.pid (PID {first or '?'}: no PostgreSQL of this data runs)")
    return True


def rotate_signing_key(keys, data):
    """ARTEX's token signing key (KEYS/jwt.key) new, 0600; its old place in the workspace (DATA/jwt.key, which ARTEX
    would move back) removed. A token of an earlier run - its cookie in a browser, one copied - is refused then."""
    alphabet = string.ascii_letters + string.digits
    key = "".join(secrets.choice(alphabet) for _ in range(48))
    path = Path(keys) / SIGNING_KEY
    temporary = path.with_name(f".{SIGNING_KEY}.{os.getpid()}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        handle.write(key)
    os.replace(temporary, path)
    with contextlib.suppress(FileNotFoundError):
        (Path(data) / SIGNING_KEY).unlink()
    return path


def port_open(port, timeout=1.0):
    """True once something accepts TCP connections on 127.0.0.1:PORT (ARTEX's console is up)."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def status_of(returncode):
    """A shell's exit status of a Popen's returncode (128 + N for signal N)."""
    return 128 - returncode if returncode < 0 else returncode


def take_password(environ):
    """The password sandbox-ai chose, taken out of ENVIRON (never handed on); ValueError when there is none."""
    password = environ.pop(PASSWORD_ENV, "") or ""
    if len(password) < PASSWORD_MIN or "\n" in password or "\r" in password:
        raise ValueError(f"no usable admin password in {PASSWORD_ENV}")
    return password


def password_pipe(password):
    """A pipe holding PASSWORD (then closed for writing): its read end, for ARTEX's -admin-password-file."""
    read, write = os.pipe()
    try:
        os.write(write, password.encode())
    finally:
        os.close(write)
    return read


def stop(process, how=signal.SIGTERM, wait=20):
    if process is None or process.poll() is not None:
        return
    with contextlib.suppress(ProcessLookupError):
        process.send_signal(how)
    try:
        process.wait(timeout=wait)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        process.wait()


def serve(config_path=CONFIG, environ=None, popen=subprocess.Popen, run=subprocess.run, sleep=time.sleep,
          clock=time.monotonic, opened=port_open):
    environ = os.environ if environ is None else environ
    try:
        password = take_password(environ)
        config = load_config(config_path)
    except (OSError, ValueError) as exc:
        say(f"not started: {exc}")
        return 2
    parts = folders(config["data"])
    seed_skills(parts["skills"])
    sockets = SOCKET_DIR
    sockets.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        bundle = trust_store()
    except OSError as exc:
        say(f"the run's CA bundle was not made ({exc}): SSL_CERT_DIR alone holds the run's CA")
        bundle = None
    postgres = artex = None
    ending = threading.Event()

    def end(_number, _frame):
        ending.set()
    previous = {number: signal.signal(number, end) for number in (signal.SIGTERM, signal.SIGINT)}

    def pause(seconds):
        """SECONDS of waiting, cut short by the run's end: False then."""
        until = clock() + seconds
        while not ending.is_set() and clock() < until:
            sleep(min(0.5, max(until - clock(), 0.01)))
        return not ending.is_set()
    try:
        if init_cluster(parts["pg"], run=run):
            say("PostgreSQL's cluster made")
        clear_stale_lock(parts["pg"])
        rotate_signing_key(parts["keys"], parts["data"])
        postgres = popen(postgres_command(parts["pg"], sockets), stdin=subprocess.DEVNULL,
                         env={"PATH": FIXED["PATH"], "LANG": "C.UTF-8"})
        await_postgres(postgres, sockets, run=run, sleep=sleep)

        def launch():
            read = password_pipe(password)
            try:
                return popen(command(config, parts, read), stdin=subprocess.DEVNULL,
                             env=environment(config, sockets, bundle=bundle),
                             cwd=str(parts["home"]), pass_fds=(read,))
            finally:
                os.close(read)
        artex = launch()
        say(f"ARTEX started on 127.0.0.1:{config['port']} (its recording proxy on 127.0.0.1:{config['proxy_port']})")
        restarts = crashes = 0
        up, since = False, clock()
        while not ending.is_set() and postgres.poll() is None:
            if artex.poll() is None:
                if not up and opened(config["port"]):
                    up = True
                sleep(0.5)
                continue
            if artex.returncode == RESTART_STATUS and restarts < RESTARTS:
                # The console's restore of a backup: ARTEX ended itself to apply it before anything opens its data.
                restarts += 1
                say("ARTEX ended to apply a restored backup: started again")
            elif artex.returncode != RESTART_STATUS and up:
                if clock() - since >= CRASH_STABLE:
                    crashes = 0  # (a long quiet run: no crash loop)
                if crashes >= CRASH_RESTARTS:
                    break
                crashes += 1
                delay = CRASH_BACKOFF * 2 ** (crashes - 1)
                say(f"ARTEX ended (exit status {status_of(artex.returncode)}): started again in {delay} s "
                    f"({crashes} of {CRASH_RESTARTS})")
                if not pause(delay):
                    break
            else:
                break
            artex = launch()
            up, since = False, clock()
        if ending.is_set():
            return 0
        if postgres.poll() is not None:
            say(f"PostgreSQL ended (exit status {status_of(postgres.returncode)}): ARTEX is stopped too; its data "
                "stays - start the session again")
            return PG_ENDED_STATUS
        say(f"ARTEX ended (exit status {status_of(artex.returncode)})"
            + ("" if up else " before its console was up"))
        return status_of(artex.returncode)
    except (OSError, RuntimeError) as exc:
        if ending.is_set():
            return 0
        say(f"not started: {exc}")
        return 1
    finally:
        stop(artex, wait=ARTEX_STOP_WAIT)
        stop(postgres, signal.SIGINT, wait=PG_STOP_WAIT)  # PostgreSQL's fast shutdown
        for number, handler in previous.items():
            with contextlib.suppress(TypeError, ValueError):
                signal.signal(number, handler if handler is not None else signal.SIG_DFL)


def connect(config_path=CONFIG, stdin=0, stdout=1, create=socket.create_connection):
    """One connection of the console's forward: standard input to ARTEX's console, its answer to standard output."""
    try:
        port = load_config(config_path)["port"]
        sock = create(("127.0.0.1", port), timeout=10)
    except (OSError, ValueError) as exc:
        say(f"no connection to the console: {exc}")
        return 1
    sock.settimeout(None)

    def upstream():
        try:
            while True:
                data = os.read(stdin, 65536)
                if not data:
                    break
                sock.sendall(data)
        except OSError:
            pass
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_WR)
    threading.Thread(target=upstream, daemon=True).start()
    try:
        while True:
            data = sock.recv(65536)
            if not data:
                break
            view = memoryview(data)
            while view:
                view = view[os.write(stdout, view):]
    except OSError:
        pass
    finally:
        sock.close()
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv in ([], ["serve"]):
        return serve()
    if argv == ["connect"]:
        return connect()
    say("usage: artex_runtime.py [serve|connect]")
    return 2


if __name__ == "__main__":
    sys.exit(main())
