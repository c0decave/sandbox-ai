#!/usr/bin/env python3
"""Agent logins of sessions: which login each start uses, a session's login as the central login, and a new start's
login taken from a session.

  sandbox-ai login --status --sessions [--json] [--host HOST]
  sandbox-ai login AGENT --from-session NAME [--yes] [--replace] [--dry-run] [--expect FINGERPRINT] [--json]
                   [--host HOST]
  sandbox-ai AGENT --auth-from-session NAME ...
  sandbox-ai login give RUN [AGENT] [--from-session NAME] [--yes] [--restart] [--dry-run] [--expect FINGERPRINT]
                   [--json] [--host HOST]

A session's login file (agent_sandbox.AUTH_TARGETS in its HOME, and Claude's account state ~/.claude.json) was
written by the agent in that sandbox: untrusted. It is read through directory descriptors that never follow a link
(session_inspect's readers: activity.open_file), regular files only, within a size limit, and checked with the same
structure checks `sandbox-ai login` uses (claude_oauth_from, login_document_ok). What it says about its account
(an email, an organization, a plan, an account id - from Claude's .claude.json, from the claims of Codex's id_token,
decoded but not verified) is shown as "as the file says", one line each, escaped. No token value is ever shown,
logged or written into JSON: a login is named by its fingerprint, the first 8 hex characters of the SHA-256 of its
tokens, so two sessions that share one can be seen to.

Importing a session's login as the central one (`sandbox-ai login AGENT --from-session NAME`) is the human's
decision: the account is shown first, then asked (or --yes); a central login of another account (or one whose
account cannot be told) is replaced only with --replace. --expect FINGERPRINT imports only the login that was shown
(the app and the web interface pass it after their confirmation).

--auth-from-session NAME (a start option) copies NAME's login into the new sandbox. Subscription logins rotate their
refresh tokens: two sandboxes that refresh the same login outside the central store can log each other out, so the
start warns once and names the safer way (import it as the central login). When the new sandbox refreshed the login,
its refreshed tokens go back into NAME's kept HOME at the end of the run only when NAME does not run then (stopped,
its HOME kept), NAME's login is still the one that was copied, and the refreshed tokens are of the same account
(merge_refreshed; Claude: Anthropic names the same account). A running (or paused) session's HOME is never written by a write-back.

`sandbox-ai login give RUN [AGENT]` is the human's own step for a sandbox that runs: the central login (or, with
--from-session NAME, another session's) is put into RUN's HOME as a start puts it there - the same checked form, the
same files, mode 0600, written beside the file and renamed over it through directory descriptors (the agent may be
writing its HOME: never through a link). The account is shown first, then asked (or --yes; --expect as above).
Claude Code reads its login file again before its next request; the other agents read theirs when they start, so
the agent must be started again inside the sandbox (asked, or --restart: sandbox-ai kits restart-agent RUN, the
conversation continues). The source keeps its copy: the same rotating-token note as above holds. Nothing changes
in the central store: what a sandbox writes back there is only ever the refreshed tokens of the store's own account.
Standard library only.
"""
import base64
import contextlib
import errno
import hashlib
import hmac
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys
import threading
import time

HERE = Path(__file__).resolve().parent

# The agents whose logins the central store keeps (login.AGENTS): only these are listed, imported and taken from a
# session. The others have no login sandbox-ai takes in (agent_sandbox.NO_LOGIN_AGENTS) or keep it elsewhere (DSH).
AGENTS = ("claude", "codex", "opencode", "hermes", "qwen", "pi")
LOGIN_LIMIT = 1 << 20          # bytes of a login file read (agent_sandbox.CONFIG_LIMIT)
STATE_LIMIT = 64 << 20         # bytes of Claude's ~/.claude.json read (agent_sandbox.CLAUDE_STATE_LIMIT)
TOKEN_LIMIT = 16 << 10         # characters of a JWT whose claims are decoded
TEXT_LIMIT = 200               # characters of a value the file says that are shown
FINGERPRINT = re.compile(r"[0-9a-f]{8}")
RUNNING = ("running", "paused", "orphaned")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
# What a Claude login takes of the session's ~/.claude.json (agent_sandbox.CLAUDE_STATE_KEYS), each with its type:
# anything else, or of another type, is left out.
CLAUDE_STATE_TYPES = {"oauthAccount": dict, "userID": str, "hasCompletedOnboarding": bool,
                      "lastOnboardingVersion": str, "theme": str}
ROTATING_NOTE = ("subscription logins rotate their refresh tokens: two sandboxes that refresh the same login outside "
                 "the central store can log each other out. The safer way: import it as the central login "
                 "(sandbox-ai login {agent} --from-session {name}); every sandbox of {agent} then shares it")

_modules = {}
_LOADING = threading.RLock()


def module(name):
    """sandbox-ai's NAME.py, loaded once by path ("launcher": agent_sandbox.py, unless the launcher gave itself)."""
    with _LOADING:
        if name not in _modules:
            file = "agent_sandbox" if name == "launcher" else name
            spec = importlib.util.spec_from_file_location(f"sandbox_ai_{file}_for_session_login", HERE / f"{file}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _modules[name] = loaded
        return _modules[name]


def launcher():
    return module("launcher")


def inspect():
    """session_inspect.py: the start's HOME (locate), its readers, printable()."""
    return module("session_inspect")


def tokens():
    """claude_token.py (Claude Code's setup token), sharing this module's launcher."""
    with _LOADING:
        if "claude_token" not in _modules:
            loaded = module("claude_token")
            loaded._launcher = launcher()
        return _modules["claude_token"]


def one_line(text):
    return inspect().one_line(text)


def said(value, limit=TEXT_LIMIT):
    """A value a login file says, for display: a string or number in one escaped line of at most LIMIT characters;
    None for anything else."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    text = one_line(str(value)).strip()
    return text[:limit] if text else None


def iso_ms(value):
    """An ISO time (UTC) of the millisecond timestamp VALUE, or None for anything implausible."""
    if not launcher().timestamp_ms(value):
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(value / 1000))


def iso_s(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < 2 ** 40:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(value))


# --- reading a login out of a HOME ------------------------------------------------------------------------------------

def read_file(home, relative, limit):
    """The bytes of the regular file HOME/RELATIVE, opened without following a link anywhere on the way (HOME
    itself included), at most LIMIT of them. FileNotFoundError when it is not there; ValueError (why) for a link,
    a FIFO, a device, a folder or a file over LIMIT."""
    activity = inspect().module("activity")
    try:
        fd, info = activity.open_file(str(home), relative)
    except FileNotFoundError:
        raise
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):  # a link (not followed) on the way or at the end
            raise ValueError(f"~/{relative} is a link or lies behind one (not followed)") from None
        if exc.errno == errno.ENOENT:
            raise FileNotFoundError(relative) from None
        if exc.errno is None:  # (activity.open_file: a FIFO, a device, a folder)
            raise ValueError(f"~/{relative} is not a regular file") from None
        raise ValueError(f"~/{relative} cannot be read ({one_line(exc.strerror or exc)})") from None
    try:
        if info.st_size > limit:
            raise ValueError(f"~/{relative} is larger than {limit} bytes")
        data = activity.read_at(fd, 0, limit + 1)
        if len(data) > limit:
            raise ValueError(f"~/{relative} is larger than {limit} bytes")
        return data
    finally:
        os.close(fd)


def read_file_mode(home, relative, limit):
    """(read_file's bytes, the permission bits of the file) of HOME/RELATIVE: what a file changed in place keeps."""
    activity = inspect().module("activity")
    data = read_file(home, relative, limit)
    with contextlib.suppress(OSError):
        fd, info = activity.open_file(str(home), relative)
        os.close(fd)
        return data, stat.S_IMODE(info.st_mode) & 0o777
    return data, 0o600


def claude_state(data):
    """CLAUDE_STATE_TYPES of the Claude account state DATA (bytes), each of its type (oauthAccount: its plain values
    only), as a dict; {} when DATA is no JSON object."""
    try:
        document = json.loads(data)
    except (ValueError, RecursionError):
        return {}
    if not isinstance(document, dict):
        return {}
    kept = {}
    for key, kind in CLAUDE_STATE_TYPES.items():
        value = document.get(key)
        if not isinstance(value, kind) or (kind is str and len(value) > 400):
            continue
        if kind is dict:
            value = {k: v for k, v in list(value.items())[:64] if isinstance(k, str) and len(k) <= 100
                     and (v is None or isinstance(v, (bool, int, float)) or isinstance(v, str) and len(v) <= 400)}
        kept[key] = value
    return kept


def parse_login(agent, files):
    """(the login's own document, Claude's account state or {}) of FILES ({relative path: bytes}), checked as
    `sandbox-ai login` checks a login (claude_oauth_from, login_document_ok). ValueError: no usable login."""
    l = launcher()
    target = l.AUTH_TARGETS[agent]
    data = files.get(target)
    if data is None:
        raise ValueError("no login")
    if agent == "claude":
        oauth = l.claude_oauth_from(data)
        if oauth is None:
            raise ValueError("no usable Claude login (not a claudeAiOauth block with its tokens)")
        login = {**l.oauth_fields(oauth, l.OAUTH_INFO_FIELDS), **l.oauth_fields(oauth, l.OAUTH_TOKEN_FIELDS)}
        state = claude_state(files[".claude.json"]) if ".claude.json" in files else {}
        return {"claudeAiOauth": login}, state
    try:
        document = json.loads(data)
    except (ValueError, RecursionError):
        raise ValueError(f"~/{target} is not JSON") from None
    if not l.login_document_ok(agent, document):
        raise ValueError(f"~/{target} does not hold a {agent} login of the form sandbox-ai takes")
    return document, {}


def read_login(home, agent):
    """{relative path: bytes} of AGENT's login in HOME as the central store keeps it (Claude: its claudeAiOauth block,
    and the account subset of ~/.claude.json when there is one). FileNotFoundError: no login file; ValueError: not a
    usable one (why)."""
    if agent not in AGENTS:
        raise ValueError(f"{agent} has no login sandbox-ai takes from a session (only {', '.join(AGENTS)})")
    target = launcher().AUTH_TARGETS[agent]
    files = {target: read_file(home, target, LOGIN_LIMIT)}
    if agent == "claude":
        with contextlib.suppress(FileNotFoundError, ValueError):
            files[".claude.json"] = read_file(home, ".claude.json", STATE_LIMIT)
    return stored_form(agent, files)


def stored_form(agent, files):
    """FILES as the central store keeps them: the login checked and written out again (nothing else of the files)."""
    document, state = parse_login(agent, files)
    stored = {launcher().AUTH_TARGETS[agent]: json.dumps(document, indent=2).encode()}
    if agent == "claude" and state:
        stored[".claude.json"] = json.dumps(state, indent=2).encode()
    return stored


# --- what a login says about itself (never its tokens) ----------------------------------------------------------------

def fingerprint(agent, document):
    """The first 8 hex characters of the SHA-256 of the login's tokens (Claude: its token fields; the others: the
    whole login document): the same login in two places has the same one."""
    if agent == "claude":
        document = launcher().oauth_fields(document.get("claudeAiOauth") or {}, launcher().OAUTH_TOKEN_FIELDS)
    data = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()[:8]


def jwt_claims(token):
    """The claims of the JWT TOKEN, decoded WITHOUT checking its signature (what the file says), or {}."""
    if not isinstance(token, str) or len(token) > TOKEN_LIMIT or token.count(".") != 2:
        return {}
    payload = token.split(".")[1]
    try:
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (ValueError, RecursionError, TypeError):
        return {}
    return claims if isinstance(claims, dict) else {}


# --- the signature of a refreshed Codex login (review 0.2.80 B) -------------------------------------------------------
# What the agent writes into its auth.json is its own: with the stored account_id it could put another account's
# tokens into the login store, and every later sandbox would use them. A refreshed Codex login is taken back only when
# its id_token (and its access token, when that is a JWT too) carries OpenAI's signature - checked here, on the host,
# against the keys the issuer publishes (JWKS, fetched with TLS verification, never from the sandbox, kept for a
# bounded time) - and names the stored login's account and user. RS256 only, the issuer pinned, stdlib only.

CODEX_ISSUER = "https://auth.openai.com"
ISSUER_ENV = "SANDBOX_AI_CODEX_ISSUER"      # tests: a loopback http://127.0.0.1:PORT issuer with a fake JWKS (never the agent's)
JWKS_PATH = "/.well-known/jwks.json"
JWKS_FRESH = 6 * 3600                       # seconds a fetched key set is used without asking again
JWKS_STALE = 7 * 86400                      # and the longest an older one stands in when the issuer cannot be reached
JWKS_LIMIT = 1 << 18                        # bytes of the key set read
JWKS_TIMEOUT = 8
RSA_MIN_BITS = 2048
SHA256_INFO = bytes.fromhex("3031300d060960864801650304020105000420")   # DigestInfo of SHA-256 (RFC 8017, 9.2)
AUTH_CLAIM = "https://api.openai.com/auth"


def codex_issuer():
    """The issuer whose signatures count: OpenAI's, or the loopback one a test names."""
    return os.environ.get(ISSUER_ENV) or CODEX_ISSUER


def jwks_url():
    return codex_issuer() + JWKS_PATH


def jwks_file():
    """Where the fetched key set is kept: the host's cache folder, never a folder a sandbox sees."""
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "sandbox-ai" / "codex-jwks.json"


def b64url(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def rsa_sha256_ok(modulus, exponent, message, signature):
    """Whether SIGNATURE (bytes) is an RSASSA-PKCS1-v1_5 signature of MESSAGE with SHA-256 under the public key
    (MODULUS, EXPONENT) - the whole encoded message compared, so a padding forged around the digest does not pass."""
    size = (modulus.bit_length() + 7) // 8
    if modulus.bit_length() < RSA_MIN_BITS or exponent < 3 or exponent % 2 == 0 or exponent >= modulus \
            or len(signature) != size:
        return False
    value = int.from_bytes(signature, "big")
    if value >= modulus:
        return False
    info = SHA256_INFO + hashlib.sha256(message).digest()
    expected = b"\x00\x01" + b"\xff" * (size - len(info) - 3) + b"\x00" + info
    return hmac.compare_digest(pow(value, exponent, modulus).to_bytes(size, "big"), expected)


def parse_keys(document):
    """{kid: (modulus, exponent)} of the RSA signing keys in the JWKS DOCUMENT; what is not one is left out."""
    keys = {}
    for entry in document.get("keys") if isinstance(document, dict) and isinstance(document.get("keys"), list) else []:
        try:
            if entry["kty"] == "RSA" and isinstance(entry["kid"], str) and entry.get("use", "sig") == "sig" \
                    and entry.get("alg", "RS256") == "RS256":
                keys[entry["kid"]] = (int.from_bytes(b64url(entry["n"]), "big"), int.from_bytes(b64url(entry["e"]), "big"))
        except (KeyError, TypeError, ValueError):
            continue
    return keys


def fetch_jwks(url):
    """The key set the issuer publishes at URL, as parse_keys gives it. OSError when it cannot be had: TLS is verified,
    a redirect is not followed, https only (a loopback http one for a test), a size limit."""
    import http.client
    import urllib.error
    import urllib.parse
    import urllib.request
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" and not (parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost", "::1")):
        raise OSError("the issuer's key set is fetched over https only")

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "sandbox-ai"})
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=JWKS_TIMEOUT) as response:
            body = response.read(JWKS_LIMIT + 1)
    except urllib.error.HTTPError as exc:
        exc.close()
        raise OSError(f"the issuer answered the key set with HTTP {exc.code}") from None
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise OSError(f"the issuer's key set could not be fetched ({type(exc).__name__})") from None
    try:
        keys = parse_keys(json.loads(body)) if len(body) <= JWKS_LIMIT else {}
    except (ValueError, RecursionError):
        keys = {}
    if not keys:
        raise OSError("the issuer's key set holds no usable RSA key")
    return keys


def cached_jwks(url):
    """(fetched at, {kid: (modulus, exponent)}) kept for URL, or None."""
    try:
        data = json.loads(jwks_file().read_text())
        if data["url"] != url or not isinstance(data["fetched"], (int, float)):
            return None
        return data["fetched"], {kid: (int(n, 16), int(e, 16)) for kid, (n, e) in data["keys"].items()}
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None


def keep_jwks(url, keys, now):
    """The key set KEYS kept for a while (private, whole or not at all); a cache that cannot be kept costs a fetch later."""
    target = jwks_file()
    try:
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{os.getpid()}")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump({"url": url, "fetched": now, "keys": {kid: [format(n, "x"), format(e, "x")]
                                                              for kid, (n, e) in keys.items()}}, stream)
        os.replace(temporary, target)
    except OSError:
        pass


def signing_key(kid, now=None):
    """(modulus, exponent) of the issuer's key KID, or None when it publishes none of that name. A key set fetched
    less than JWKS_FRESH ago that has KID is used as it is; else the set is fetched again (an issuer that rotated its
    keys), and when that fails one kept for up to JWKS_STALE stands in. OSError when no key set can be had."""
    now = time.time() if now is None else now
    url = jwks_url()
    cached = cached_jwks(url)
    if cached and 0 <= now - cached[0] <= JWKS_FRESH and kid in cached[1]:
        return cached[1][kid]
    try:
        keys = fetch_jwks(url)
    except OSError:
        if cached and 0 <= now - cached[0] <= JWKS_STALE and kid in cached[1]:
            return cached[1][kid]
        raise
    keep_jwks(url, keys, now)
    return keys.get(kid)


def verified_claims(token):
    """(the claims of the JWT TOKEN, None) when OpenAI's key signed it (RS256, the pinned issuer), else (None, why).
    OSError when the issuer's keys could not be had at all (nothing is known then)."""
    if not isinstance(token, str) or len(token) > TOKEN_LIMIT or token.count(".") != 2:
        return None, "is no JWT"
    head, payload, signature = token.split(".")
    try:
        header, claims = json.loads(b64url(head)), json.loads(b64url(payload))
        signature = b64url(signature)
    except (ValueError, RecursionError, TypeError):
        return None, "is no JWT"
    if not isinstance(header, dict) or not isinstance(claims, dict):
        return None, "is no JWT"
    if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
        return None, "is not signed with RS256 under a named key"
    if claims.get("iss") != codex_issuer():
        return None, "was not issued by OpenAI"
    key = signing_key(header["kid"])
    if key is None:
        return None, "is signed with a key OpenAI does not publish"
    if not rsa_sha256_ok(key[0], key[1], f"{head}.{payload}".encode(), signature):
        return None, "does not carry OpenAI's signature"
    return claims, None


# --- redeeming a changed refresh token on the host (review 0.2.80 F, user 2026-12-13: "redeem it on the host") --------
# The agent can refresh for real (a new, genuine signed id_token) and then swap in ANOTHER account's refresh token.
# So a refresh token that differs from the stored one is redeemed ONCE by the host, at the issuer's token endpoint
# (the one Codex uses: <issuer>/oauth/token, JSON, Codex's own client id; openai/codex login/src/auth/manager.rs),
# and the login is taken back only from the answer: its id_token verifies (signature, issuer, audience, expiry) and
# names the stored account and user. The answer's tokens - not the agent's - go into the store (and back into the
# sandbox, since redeeming used up the one the agent held).

CODEX_CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
TOKEN_PATH = "/oauth/token"
TOKEN_TIMEOUT = 15
TOKEN_ANSWER_LIMIT = 1 << 16                # bytes of the issuer's answer read
REDEEM_SCOPE = "openid profile email"
_redeemed = {}                              # sha256 of issuer and refresh token -> its outcome: one redeem per token per process


def redeem_refresh_token(refresh_token):
    """The issuer's answer (a dict of strings) to redeeming REFRESH_TOKEN once at its token endpoint. OSError (no token
    in it) when the answer is not a success: TLS verified, https only (a loopback http one for a test), no redirect
    followed, bounded time and size. The token travels in the request body, never in a command line."""
    import http.client
    import urllib.error
    import urllib.parse
    import urllib.request
    url = codex_issuer() + TOKEN_PATH
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" and not (parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost", "::1")):
        raise OSError("the issuer's token endpoint is used over https only")

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    body = json.dumps({"client_id": CODEX_CLIENT_ID, "grant_type": "refresh_token", "refresh_token": refresh_token,
                       "scope": REDEEM_SCOPE}).encode()
    request = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "sandbox-ai"})
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=TOKEN_TIMEOUT) as response:
            answer = response.read(TOKEN_ANSWER_LIMIT + 1)
    except urllib.error.HTTPError as exc:
        exc.close()
        raise OSError(f"the issuer refused it (HTTP {exc.code})") from None
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise OSError(f"the issuer's token endpoint could not be reached ({type(exc).__name__})") from None
    try:
        document = json.loads(answer) if len(answer) <= TOKEN_ANSWER_LIMIT else None
    except (ValueError, RecursionError):
        document = None
    if not isinstance(document, dict):
        raise OSError("the issuer's answer is no token document")
    return {key: document[key] for key in ("id_token", "access_token", "refresh_token")
            if isinstance(document.get(key), str) and document[key]}


def redeemed_tokens(stored, new):
    """(tokens, None) when the host redeemed NEW's refresh token (the sandbox's "tokens", a refresh token that is not
    the STORED login's) and the issuer's answer is of the stored account and user: {id_token, access_token,
    refresh_token, account_id} - the fresh ones. Else (None, one line why). At most one redeem per refresh token."""
    refresh = new.get("refresh_token")
    if not isinstance(refresh, str) or not refresh or len(refresh) > TOKEN_LIMIT:
        return None, "the sandbox's refresh token is none; kept the stored login"
    key = hashlib.sha256((codex_issuer() + " " + refresh).encode()).hexdigest()
    if key in _redeemed:
        outcome = _redeemed[key]
        return (dict(outcome[0]), None) if outcome[0] else (None, outcome[1])
    tokens, why = None, None
    try:
        answer = redeem_refresh_token(refresh)
    except OSError as exc:
        why = f"the refresh token could not be redeemed on the host ({one_line(exc)}); kept the stored login"
    else:
        why = redeemed_problem(stored, answer, refresh)
        if why is None:
            tokens = {"id_token": answer["id_token"], "access_token": answer.get("access_token") or stored.get("access_token"),
                      "refresh_token": answer.get("refresh_token") or refresh, "account_id": stored.get("account_id")}
    _redeemed[key] = (tokens, why)
    return (dict(tokens), None) if tokens else (None, why)


def redeemed_problem(stored, answer, refresh):
    """None when the issuer's ANSWER to redeeming REFRESH may replace the STORED login (its id_token verifies: signature,
    issuer, audience, not expired; it and a JWT access token name the stored account and user), else one line why."""
    if not answer.get("id_token"):
        return "the issuer's answer to the refresh token has no id_token; kept the stored login"
    try:
        claims, why = verified_claims(answer["id_token"])
    except OSError as exc:
        return f"the issuer's answer could not be checked ({one_line(exc)}); kept the stored login"
    if claims is None:
        return f"the id_token of the issuer's answer {why}; kept the stored login"
    audience = claims.get("aud")
    if not (audience == CODEX_CLIENT_ID or isinstance(audience, list) and CODEX_CLIENT_ID in audience):
        return "the id_token of the issuer's answer is not for Codex; kept the stored login"
    expires = claims.get("exp")
    if not isinstance(expires, (int, float)) or isinstance(expires, bool) or expires <= time.time():
        return "the id_token of the issuer's answer is expired; kept the stored login"
    problem = codex_refresh_problem(stored, {"id_token": answer["id_token"],
                                             "access_token": answer.get("access_token") or stored.get("access_token"),
                                             "refresh_token": answer.get("refresh_token") or refresh})
    if problem:
        return problem.replace("the refreshed", "the redeemed", 1)
    return None


def codex_refresh_problem(stored, new):
    """None when the refreshed Codex tokens NEW (the sandbox's "tokens") may replace the stored login's STORED: the id_token
    (and an access token that is a JWT) carries OpenAI's signature and names the stored account and user, none is older
    than the stored one, and a changed refresh token comes with a newer signed token (the agent cannot sign one: it
    could only pair its own refresh token with tokens it already had). Else one line saying why not - the stored
    login stays; the run does not fail."""
    stored_claims = jwt_claims(stored.get("id_token"))
    stored_auth = stored_claims.get(AUTH_CLAIM) if isinstance(stored_claims.get(AUTH_CLAIM), dict) else {}
    newer = False
    for name in ("id_token", "access_token"):
        token = new.get(name)
        if name == "access_token" and not (isinstance(token, str) and token.count(".") == 2):
            newer = newer or token != stored.get(name)
            continue  # an opaque access token has nothing to check
        try:
            claims, why = verified_claims(token)
        except OSError as exc:
            return f"the refreshed {name} could not be checked ({exc}); kept the stored login"
        if claims is None:
            return f"the refreshed {name} {why}; kept the stored login"
        auth = claims.get(AUTH_CLAIM) if isinstance(claims.get(AUTH_CLAIM), dict) else {}
        if auth.get("chatgpt_account_id") != stored.get("account_id"):
            return f"the refreshed {name} names another account than the stored login's; kept the stored login"
        for key in ("chatgpt_user_id", "user_id"):
            if stored_auth.get(key) is not None and auth.get(key) != stored_auth[key]:
                return f"the refreshed {name} names another user than the stored login's; kept the stored login"
        if name == "id_token" and stored_claims.get("sub") is not None and claims.get("sub") != stored_claims["sub"]:
            return f"the refreshed {name} names another user than the stored login's; kept the stored login"
        if token != stored.get(name):
            before = jwt_claims(stored.get(name)).get("exp")
            now = claims.get("exp")
            if isinstance(before, (int, float)) and isinstance(now, (int, float)):
                if now < before:
                    return f"the refreshed {name} is older than the stored login's; kept the stored login"
                newer = newer or now > before
            else:
                newer = True
    if new.get("refresh_token") != stored.get("refresh_token") and not newer:
        return "the refresh token changed without a newer signed token; kept the stored login"
    return None

def describe(agent, files):
    """What the login FILES ({relative path: bytes}, stored_form) say about themselves, never a token:
    {"agent", "kind" ("subscription", "api-key", "subscription+api-key"), "account": {"email", "organization",
    "plan", "account_id", "providers"} (as the file says; None where it says nothing), "expires" (the access
    token's, ISO), "refresh_expires", "last_refresh" (as the file says), "fingerprint", "identity" (what tells the
    account apart, or None when it cannot be told)}."""
    document, state = parse_login(agent, files)
    account = {"email": None, "organization": None, "plan": None, "account_id": None, "providers": []}
    info = {"agent": agent, "kind": "subscription", "account": account, "expires": None, "refresh_expires": None,
            "last_refresh": None, "fingerprint": fingerprint(agent, document), "identity": None}
    if agent == "claude":
        oauth = document["claudeAiOauth"]
        owner = state.get("oauthAccount") or {}
        account.update(email=said(owner.get("emailAddress")), organization=said(owner.get("organizationName")),
                       plan=said(oauth.get("subscriptionType")), account_id=said(owner.get("accountUuid")))
        info.update(expires=iso_ms(oauth.get("expiresAt")), refresh_expires=iso_ms(oauth.get("refreshTokenExpiresAt")))
        ids = (owner.get("accountUuid"), owner.get("organizationUuid"))
        if all(isinstance(value, str) and value for value in ids):
            info["identity"] = "claude:" + ":".join(ids)
    elif agent == "codex":
        tokens = document.get("tokens") if isinstance(document.get("tokens"), dict) else {}
        key = isinstance(document.get("OPENAI_API_KEY"), str) and bool(document["OPENAI_API_KEY"])
        oauth = isinstance(tokens.get("refresh_token"), str) and bool(tokens.get("refresh_token"))
        info["kind"] = "subscription+api-key" if key and oauth else "api-key" if key else "subscription"
        claims = jwt_claims(tokens.get("id_token"))
        profile = claims.get("https://api.openai.com/profile")
        auth = claims.get("https://api.openai.com/auth")
        email = claims.get("email")
        if not isinstance(email, str) and isinstance(profile, dict):
            email = profile.get("email")
        account.update(email=said(email),
                       plan=said(auth.get("chatgpt_plan_type")) if isinstance(auth, dict) else None,
                       account_id=said(tokens.get("account_id")))
        info["expires"] = iso_s(jwt_claims(tokens.get("access_token")).get("exp"))
        info["last_refresh"] = said(document.get("last_refresh"), 40)
        if oauth and isinstance(tokens.get("account_id"), str):
            info["identity"] = "codex:" + tokens["account_id"]
    elif agent in ("opencode", "pi"):
        kinds, ends, ids = set(), [], []
        for provider, entry in sorted(document.items())[:32]:
            kind = entry.get("type")
            account["providers"].append(f"{said(provider, 40)} ({said(kind, 20)})")
            if kind == "oauth":
                kinds.add("subscription")
                if launcher().timestamp_ms(entry.get("expires")):
                    ends.append(entry["expires"])
                ids.append((provider, entry.get("accountId") if isinstance(entry.get("accountId"), str) else None))
            else:
                kinds.add("api-key")
                ids.append((provider, None))
            if isinstance(entry.get("accountId"), str) and not account["account_id"]:
                account["account_id"] = said(entry["accountId"])
        info["kind"] = "+".join(sorted(kinds, key=lambda k: k != "subscription")) or "subscription"
        info["expires"] = iso_ms(min(ends)) if ends else None
        if ids and all(ident for _, ident in ids):
            info["identity"] = f"{agent}:" + ",".join(f"{p}={i}" for p, i in ids)
    elif agent == "qwen":
        info["expires"] = iso_ms(document.get("expiry_date"))
        account["providers"] = ["Qwen OAuth"]
        resource = said(document.get("resource_url"))
        account["organization"] = resource
    elif agent == "hermes":
        kinds = set()
        for section in ("providers", "credential_pool"):
            entries = document.get(section) if isinstance(document.get(section), dict) else {}
            for provider, entry in sorted(entries.items())[:32]:
                if entry:
                    account["providers"].append(said(provider, 40))
                    kinds.add("subscription" if section == "providers" else "api-key")
        info["kind"] = "+".join(sorted(kinds, key=lambda k: k != "subscription")) or "subscription"
    return info


def public(info):
    """INFO (describe) without what only compares (its identity)."""
    return {key: value for key, value in info.items() if key != "identity"} if info else info


def same_account(new, old):
    """True: the logins NEW and OLD (describe) are of the same account as their files say; False: of another, or it
    cannot be told."""
    return bool(new and old and new["identity"] and new["identity"] == old["identity"])


def info_lines(info, indent="  "):
    """The lines that show a login (describe), every value one escaped line."""
    account = info.get("account") or {}
    lines = []
    for label, key in (("account", "email"), ("organization", "organization"), ("plan", "plan"),
                       ("account id", "account_id")):
        if account.get(key):
            lines.append(f"{indent}{label + ':':14}{one_line(account[key])} (as the file says)")
    if account.get("providers"):
        lines.append(f"{indent}{'providers:':14}{one_line(', '.join(map(str, account['providers'])))}")
    kind = {"subscription": "subscription (OAuth)", "api-key": "API key",
            "subscription+api-key": "subscription (OAuth) and API key",
            "setup-token": "setup token (claude setup-token: a long-lived OAuth token)"}.get(info.get("kind"),
                                                                                           info.get("kind"))
    lines.append(f"{indent}{'kind:':14}{kind}")
    if info.get("expires"):
        past = info["expires"] <= time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        lines.append(f"{indent}{'expires:':14}{info['expires']}" + (" (expired: refreshed on use)" if past else ""))
    if info.get("refresh_expires"):
        lines.append(f"{indent}{'renewable to:':14}{info['refresh_expires']}")
    if info.get("last_refresh"):
        lines.append(f"{indent}{'last refresh:':14}{one_line(info['last_refresh'])}")
    if info.get("stored"):
        lines.append(f"{indent}{'kept:':14}{one_line(info['stored'])}"
                     + (f" (lasts about a year: to {one_line(info['ends_about'])})" if info.get("ends_about") else ""))
    lines.append(f"{indent}{'fingerprint:':14}{info.get('fingerprint')}")
    return lines


# --- the central store ------------------------------------------------------------------------------------------------

def central_files(agent, name=None):
    """{relative path: bytes} of the central store's login of AGENT (sandbox-ai login; NAME: that named login's, else
    the one use_login chose), or None."""
    l = launcher()
    if not l.store_login(agent, name):
        return None
    store = l.auth_store(agent, name)
    files = {}
    for relative in (l.AUTH_TARGETS[agent], *([".claude.json"] if agent == "claude" else [])):
        with contextlib.suppress(OSError, ValueError):
            files[relative] = l.read_config_bytes(store / relative, STATE_LIMIT if relative == ".claude.json"
                                                  else LOGIN_LIMIT)
    return files if l.AUTH_TARGETS[agent] in files else None


def named_token(name):
    """describe() of the Claude setup token kept for the named login NAME (sandbox-ai login claude --setup-token
    --name NAME), or None."""
    return tokens().central(name)


def central(agent, name=None):
    """describe() of the central login of AGENT (NAME: that named login's), or None."""
    files = central_files(agent, name)
    if files is None:
        return None
    try:
        return describe(agent, files)
    except ValueError:
        return None


# --- the sessions -----------------------------------------------------------------------------------------------------

def option_value(options, name):
    """The value of the last NAME in the saved OPTIONS (NAME VALUE or NAME=VALUE), or None."""
    found = None
    for index, token in enumerate(options):
        if not isinstance(token, str):
            continue
        if token == name and index + 1 < len(options) and isinstance(options[index + 1], str):
            found = options[index + 1]
        elif token.startswith(name + "="):
            found = token[len(name) + 1:]
    return found


def saved_options(found):
    """The options a start was started with (its session.json), or []."""
    directory = found.get("directory")
    if not directory:
        return []
    with contextlib.suppress(OSError, ValueError, RecursionError):
        data = json.loads((Path(directory) / "session.json").read_text())
        options = data.get("options") if isinstance(data, dict) else None
        if isinstance(options, list):
            return [token for token in options if isinstance(token, str)]
    return []


def project_options(found):
    """(path, [options]) of the project file the last start of FOUND read (its record, PROJECT_RECORD, in the start's
    folder: the bytes you trusted, never what its agent wrote since) - what each of its starts adds to its saved
    options (a `--keep` of `secrets give --env/--api-key` is kept there); (None, []) without one."""
    directory = found.get("directory")
    if not directory:
        return None, []
    l = launcher()
    with contextlib.suppress(Exception):  # noqa: BLE001 - no record (an older start), or a damaged one: none read
        record = l.read_project_record(Path(directory) / l.PROJECT_RECORD)
        if record and isinstance(record.get("text"), str):
            options = json.loads(record["text"]).get("options")
            if isinstance(options, list):
                return record.get("path"), l.canonical_options([str(token) for token in options])
    return None, []


def project_login(found, agent):
    """The named login the project file the last start of FOUND read gives AGENT's starts (its "login": a name, or
    {AGENT: NAME}; a --login among its options), or None (none named there, or no record)."""
    directory = found.get("directory")
    if not directory:
        return None
    l = launcher()
    with contextlib.suppress(Exception):  # noqa: BLE001 - no record (an older start), or a damaged one: none read
        record = l.read_project_record(Path(directory) / l.PROJECT_RECORD)
        document = json.loads(record["text"]) if record and isinstance(record.get("text"), str) else None
        if isinstance(document, dict):
            value = document.get("login")
            value = value.get(agent) if isinstance(value, dict) else value
            if isinstance(value, str):  # (the file's "login" comes after its options: it wins, as at a start)
                return value
            options = document.get("options")
            if isinstance(options, list):
                return option_value(l.canonical_options([str(token) for token in options]), "--login")
    return None


def defaults_login(agent):
    """The named login your defaults give AGENT's starts ("login" of defaults.json), or None."""
    l = launcher()
    with contextlib.suppress(OSError, ValueError, RecursionError, AttributeError):
        return l.default_login(json.loads(l.read_config_bytes(l.defaults_file(), 1 << 16).decode()), agent)
    return None


def start_login(agent, options, found):
    """The named login a start of AGENT with the saved OPTIONS takes (FOUND: that start), as its launcher chooses it
    (apply_login): --login NAME, else its project file's, else your defaults' - "default" for the unnamed one."""
    l = launcher()
    named = option_value(l.canonical_options([str(o) for o in options]), "--login")
    if named is None:
        named = project_login(found, agent)
    if named is None:
        named = defaults_login(agent)
    return named if isinstance(named, str) and re.fullmatch(l.LOGIN_NAME, named) and ".." not in named \
        else "default"


def source_of(agent, options, login="default"):
    """(source, session) of the login a start with OPTIONS got: "setup-token" (--auth-setup-token: the central setup
    token), "token-secret" (and the secret's name: a CLAUDE_CODE_OAUTH_TOKEN of --secret-env or --api-key), "none"
    (--no-auth, --llm), "session" (and its name:
    --auth-from-session), "file" (--auth-file, --import-codex-auth, a --copy of a login file), "store" (the central
    login: a stored one now), "host" (this machine's own)."""
    l = launcher()
    shorts = {short: name for name, short in l.SHORT_OPTIONS.items()}
    names = [shorts.get(token.split("=", 1)[0], token.split("=", 1)[0]) for token in options]
    chosen = option_value(options, "--auth-from-session") or option_value(options, l.SHORT_OPTIONS.get(
        "--auth-from-session", "--auth-from-session"))
    if agent == "claude" and tokens().uses(options):
        return "setup-token", None
    secret = tokens().secret_of(options) if agent == "claude" else None
    if secret:  # (--secret-env/--api-key CLAUDE_CODE_OAUTH_TOKEN: Claude Code takes it before its login file)
        return "token-secret", secret
    if "--no-auth" in names:
        return "none", None
    if chosen:
        return "session", chosen
    if "--auth-file" in names or "--import-codex-auth" in names:
        return "file", None
    targets = {l.AUTH_TARGETS[agent], ".claude.json"}
    copies = [option_value([token], "--copy") or "" for token in options if token.startswith("--copy=")]
    copies += [options[i + 1] for i, token in enumerate(options[:-1]) if token in ("--copy", "-cp")]
    if any(":" in value and os.path.normpath(value.rsplit(":", 1)[1]) in targets for value in copies):
        return "file", None
    if "--llm" in names:
        return "none", None
    if login not in (None, "", "default"):  # (a named login is that one of the store, or none: never the host's)
        return "store", None
    return ("store" if l.store_login(agent) else "host"), None


def session_entry(entry, found, shared):
    """One row of the logins of the sessions: ENTRY (starts.entries) with what its HOME's login says.
    SHARED: {agent: the central login's fingerprint}."""
    si = inspect()
    agent = entry.get("agent")
    row = {"name": entry.get("name"), "id": entry.get("id"), "agent": agent, "state": entry.get("state"),
           "kind_of_start": entry.get("kind"), "source": None, "source_session": None, "login": False,
           "problem": None, "info": None, "shares_central": False, "modified": None, "uses": None, "token": None,
           "shadows": []}
    try:
        located = si.locate(entry.get("id") or entry.get("name"), found)
    except ValueError as exc:
        row["problem"] = one_line(exc)[:300]
        return row
    options = saved_options(located)
    # (its --login, else its project file's "login", else your defaults' - auth review R3: the last two were "default")
    row["login_name"] = start_login(agent, options, located)
    row["source"], row["source_session"] = source_of(agent, options, row["login_name"])
    if row["login_name"] != "default":  # (its central login is that named one, its setup token too)
        info = central(agent, row["login_name"])
        shared = {**shared, agent: info["fingerprint"]} if info else {k: v for k, v in shared.items() if k != agent}
        if agent == "claude":
            token = named_token(row["login_name"])
            shared = {**shared, "claude-setup-token": token["fingerprint"]} if token else \
                {k: v for k, v in shared.items() if k != "claude-setup-token"}
    if row["source"] == "token-secret":
        row["source_secret"], row["source_session"] = one_line(row["source_session"])[:64], None
    if row["source_session"] is not None:
        row["source_session"] = one_line(row["source_session"])[:128]
    if agent == "claude":  # (what its project file adds at each start counts too: a token kept there wins as well)
        row["uses"], row["token"] = token_use(entry, options + project_options(located)[1],
                                              shared.get("claude-setup-token"))
    if located["home"] is None:
        row["problem"] = one_line(located["home_why"] or "no HOME here")[:300]
        return row
    target = launcher().AUTH_TARGETS[agent]
    try:
        files = read_login(Path(located["home"]), agent)
        info = describe(agent, files)
    except FileNotFoundError:
        row["problem"] = "no login in its HOME"
        row["shadows"] = entry_shadows(entry, located, agent)
        return row
    except ValueError as exc:
        row["problem"] = one_line(exc)[:300]
        return row
    with contextlib.suppress(OSError):
        fd, stat_ = si.module("activity").open_file(located["home"], target)
        os.close(fd)
        row["modified"] = si.iso(stat_.st_mtime)
    if not info["last_refresh"]:
        info["last_refresh"] = row["modified"]
    row.update(login=True, info=public(info), shares_central=shared.get(agent) == info["fingerprint"])
    row["shadows"] = entry_shadows(entry, located, agent)
    return row


def entry_shadows(entry, located, agent):
    """all_shadows of the start LOCATED (ENTRY: its starts.entries row, which names its run while it runs)."""
    record = None
    if agent == "claude" and entry.get("state") in GIVE_STATES and entry.get("run"):
        record = tokens().run_record(entry["run"], inspect().module("net"))
    return all_shadows(located, agent, record or {})


def token_use(entry, options, central_fingerprint=None):
    """(what a Claude start uses, {"fingerprint", "kind", "secret", "central"} of its token or None): "token" (a setup
    token, or a token of a secret: Claude Code takes CLAUDE_CODE_OAUTH_TOKEN before its login file), "api-key" (an
    ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN, taken before both), "file" (its login file). A running start's managed
    settings say it first (what `login give` switched it to while it runs); its saved options otherwise (a stopped
    start: what its next start takes)."""
    t = tokens()
    effect, record = None, None
    if entry.get("state") in RUNNING and entry.get("run"):
        record = t.run_record(entry["run"], inspect().module("net"))
        effect = t.in_effect(record)
    if isinstance(record, dict) and isinstance(record.get("start_options"), list):
        # (what it runs with: its command line and its project file's, as its start read them - auth review R1)
        options = [*options, *(str(token) for token in record["start_options"])]
    if effect and effect[0] == "file":
        return "file", None
    if effect and effect[0] == "token":
        return "token", {"fingerprint": effect[1], "kind": "setup-token", "secret": None,
                         "central": bool(effect[1]) and effect[1] == central_fingerprint}
    if llm_start(options):  # (--llm: Claude Code talks to that model server with its ANTHROPIC_AUTH_TOKEN)
        return "api-key", {"fingerprint": None, "kind": "llm", "secret": None, "variable": "ANTHROPIC_AUTH_TOKEN",
                           "central": False}
    given = t.given_variables(options)
    rival = next((name for name in t.RIVALS if name in given), None)
    if rival:
        return "api-key", {"fingerprint": None, "kind": "api-key", "secret": None, "variable": rival, "central": False}
    if t.uses(options):
        return "token", {"fingerprint": central_fingerprint, "kind": "setup-token", "secret": None,
                         "central": central_fingerprint is not None}
    secret = t.secret_of(options)
    if secret:
        value = None
        with contextlib.suppress(Exception):  # noqa: BLE001 - a store that is locked or not there: not read
            value = launcher().load_secret_store_module().get(secret, ask=False)
        fp = t.fingerprint(value) if isinstance(value, str) and value else None
        return "token", {"fingerprint": fp, "kind": "secret", "secret": one_line(secret)[:64],
                         "central": fp is not None and fp == central_fingerprint}
    return "file", None


def llm_start(options):
    """Whether a start with OPTIONS runs its agent against the model server of --llm (no login file is used)."""
    with contextlib.suppress(Exception):  # noqa: BLE001 - options that do not parse: not an --llm start
        return any(token.split("=", 1)[0] == "--llm"
                   for token in launcher().canonical_options([str(o) for o in options]))
    return False


def refuse_llm(target, uses, used_token):
    """ValueError when the Claude start TARGET runs against the model server of --llm: a login (or setup token)
    given to it would never be used - ANTHROPIC_AUTH_TOKEN of --llm wins - and taking that variable away would send
    the login to that server. With its way out: its next start without --llm."""
    if uses == "api-key" and isinstance(used_token, dict) and used_token.get("kind") == "llm":
        shown = one_line(target["name"])
        again = "--restart " if target.get("state") in GIVE_STATES else ""
        raise ValueError(f"{shown} runs Claude Code against the model server of --llm (its ANTHROPIC_AUTH_TOKEN): a "
                         f"login given to it is not used. Start it without --llm to use its login: sandbox-ai resume "
                         f"{shown} {again}--drop-option llm")


# --- what in a session's HOME wins over its login file (user 2026-12-30, session l4mp3) --------------------------------
# Claude Code's authentication order (claude_token.py): a cloud provider switched on (CLAUDE_CODE_USE_BEDROCK, _VERTEX,
# _FOUNDRY), ANTHROPIC_AUTH_TOKEN, ANTHROPIC_API_KEY, an apiKeyHelper of its settings, CLAUDE_CODE_OAUTH_TOKEN - each
# before its login file -, the variables also from the "env" of its settings and from what a shell rc file exports.
# sandbox-ai never writes them there (its own token goes into the managed settings, a placeholder): one found there was
# put there by the agent or by hand, and the login given to the session is not what it uses. Named by variable (or
# settings key) and file, never a value.
CLOUD_VARIABLES = ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY")
HELPER = "apiKeyHelper"        # (a settings key, not a variable: a command whose output is its API key - auth review R5)
TOKEN_VARIABLE = "CLAUDE_CODE_OAUTH_TOKEN"
SHADOW_VARIABLES = (*CLOUD_VARIABLES, "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY", HELPER,
                    TOKEN_VARIABLE)   # (Claude Code's order: the strongest first)
# Where Claude Code 2.1.358 takes them from, seen on the wire (auth review R4 and the R4/R5 merge: claude -p against a
# test server as ANTHROPIC_BASE_URL / ANTHROPIC_*_BASE_URL, a fresh HOME): ~/.claude/settings.json - all, its
# apiKeyHelper too; ~/.claude.json "env" - all variables, an apiKeyHelper there not ("Not logged in"); the project's
# /work/.claude/settings.json and settings.local.json - all but CLAUDE_CODE_OAUTH_TOKEN ("Not logged in"), their
# apiKeyHelper too, also untrusted under -p; ~/.claude/settings.local.json - not read at all.
SHADOW_SETTINGS = (".claude/settings.json", ".claude.json")
NO_HELPER = (".claude.json",)
SHADOW_PROJECT = (".claude/settings.local.json", ".claude/settings.json")   # (in its workspace: /work)
PROJECT_VARIABLES = tuple(name for name in SHADOW_VARIABLES if name != TOKEN_VARIABLE)
WORK_PREFIX = "/work/"
SHADOW_RC = (".bashrc", ".bash_profile", ".bash_login", ".profile", ".zshrc", ".zshenv", ".zprofile")
SHADOW_LINE = re.compile(r"^[ \t]*(?:export[ \t]+|declare[ \t]+-x[ \t]+)?(?P<name>"
                         + "|".join(name for name in SHADOW_VARIABLES if name != HELPER) + ")=", re.M)
# The value of a shell assignment as the shell reads it: quoted parts (a "..." one may span lines), $(...), ${...},
# `...`, escaped characters and plain ones up to a blank or an operator (auth review R4: \S* took `"a` of X="a b").
# (Inside "...": a $(...) or `...` is read whole, quotes in it included - review 0.2.92 security r1, S2: "$(pass show
# "a b")" was read up to its inner quote and --unshadow left a broken line. The alternatives never overlap: linear.)
SHELL_VALUE = re.compile(r"""(?:'[^']*'|"(?:[^"\\$`]|\\.|\$\([^()]*\)|\$(?!\()|`[^`]*`)*"|\$\([^()]*\)|\$\{[^}]*\}|`[^`]*`|\\."""
                         r"""|[^\s;&|<>()'"`\\])*""", re.S)
# An export of several variables (export PATH=... ANTHROPIC_API_KEY=...): its words after the first (S1).
EXPORT_HEAD = re.compile(r"^[ \t]*(?:export|declare[ \t]+-x)[ \t]+", re.M)
EXPORT_WORD = re.compile(r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?P<eq>=?)")
LINE_HEAD = re.compile(r"[ \t]*(?:(?:export|declare[ \t]+-x)[ \t]+)?")
RC_ENDS = ("", " ", "\t", "\n", "\r", ";", "&", "|", "#")   # what may follow a value that closed
TRUTHY = ("1", "true", "yes", "on")   # (a cloud provider's switch, any case: "0", "false", "2" are off - on the wire)
RC_LIMIT = 1 << 20


def rc_assignments(text):
    """[(name, value, start, end, line)] of SHADOW_VARIABLES assigned at a line's start of the rc file TEXT (an export
    or a plain assignment) or by a later word of an export (export A=1 ANTHROPIC_API_KEY=...: S1): the value as written
    (SHELL_VALUE), START..END its place in TEXT, LINE its line's number. A value that does not close as read (a nested
    $(...), an open quote): the rest of its line, END None."""
    names = {name for name in SHADOW_VARIABLES if name != HELPER}
    found, seen = [], {}   # (seen: a value's place -> its end, None where it did not close)

    def add(name, at, line_start):
        if at in seen:
            return seen[at]
        value = SHELL_VALUE.match(text, at)
        number = text.count("\n", 0, line_start) + 1
        if text[value.end():value.end() + 1] in RC_ENDS:
            found.append((name, value.group(), value.start(), value.end(), number))
            seen[at] = value.end()
        else:
            tail = text.find("\n", at)
            found.append((name, text[at:len(text) if tail < 0 else tail], at, None, number))
            seen[at] = None
        return seen[at]

    for match in SHADOW_LINE.finditer(text):
        add(match["name"], match.end(), match.start())
    for head in EXPORT_HEAD.finditer(text):
        at = head.end()
        while True:
            word = EXPORT_WORD.match(text, at)
            if word is None:
                break
            end = word.end()
            if word["eq"]:
                end = add(word["name"], end, head.start()) if word["name"] in names else \
                    SHELL_VALUE.match(text, end).end()
                if end is None:
                    break
            blanks = re.match(r"[ \t]+", text[end:end + 256])
            if blanks is None:
                break
            at = end + blanks.end()
    return sorted(found, key=lambda entry: entry[2])


def rc_without(text, names, lines=None):
    """The rc file TEXT with the assignments of NAMES (rc_assignments; LINES: only those on these lines, R5) taken out:
    a line that holds nothing else (blanks, a comment) goes; on one with more (export X=... && run), only the value
    goes (an empty X is as none for Claude Code) and the rest of the line stays. One whose value was not read whole
    goes with its line when the line's quotes are balanced (a nested $(...)); one that opens a quote over lines stays
    as it is."""
    for name, _, start, end, number in reversed(rc_assignments(text)):
        if name not in names or (lines is not None and number not in lines):
            continue
        head = text.rfind("\n", 0, start) + 1
        tail = text.find("\n", end if end is not None else start)
        tail = len(text) if tail < 0 else tail
        # (the line goes only when it assigns nothing before NAME: export PATH=... ANTHROPIC_API_KEY=... keeps PATH - S1)
        alone = LINE_HEAD.fullmatch(text, head, start - len(name) - 1) is not None
        if end is None:
            line = text[head:tail]
            if alone and line.count('"') % 2 == 0 and line.count("'") % 2 == 0 and line.count("`") % 2 == 0:
                text = text[:head] + text[tail + 1:]
            continue
        rest = text[end:tail].strip()
        if alone and (not rest or rest.startswith("#")):
            text = text[:head] + text[tail + 1:]
        else:
            text = text[:start] + text[end:]
    return text


def real_value(value):
    """Whether VALUE is a real key or token (not empty, no placeholder of sandbox-ai's, no $REFERENCE)."""
    value = str(value or "").strip().strip("'\"")
    return bool(value) and not value.startswith(("sandbox-ai-api-key-placeholder-", "$"))


def set_value(name, value):
    """Whether the variable NAME set to VALUE takes part in Claude Code's authentication: a cloud provider only when
    switched on (1, true, yes, on - or a $REFERENCE, which may be), anything else when not empty."""
    value = str(value or "").strip().strip("'\"")
    if name in CLOUD_VARIABLES:
        return value.lower() in TRUTHY or value.startswith("$")
    return bool(value)


def shadow_entry(name, file, value, line=None):
    """One shadow: NAME (a variable, or the apiKeyHelper key) in FILE; "real": an agent-readable token or key (a cloud
    provider's switch or a helper's command is none)."""
    real = name not in (*CLOUD_VARIABLES, HELPER) and real_value(value)
    return {"variable": name, "file": file, "line": line, "real": real}


def beats_token(variable):
    """Whether the shadow VARIABLE wins over a token sandbox-ai gives (a setup token, a secret's): everything before
    CLAUDE_CODE_OAUTH_TOKEN in Claude Code's order."""
    return variable in SHADOW_VARIABLES and SHADOW_VARIABLES.index(variable) < SHADOW_VARIABLES.index(TOKEN_VARIABLE)


def shadow_order(entry):
    return SHADOW_VARIABLES.index(entry["variable"]) if entry.get("variable") in SHADOW_VARIABLES else 99


def settings_shadows(root, files, prefix):
    """[shadow] of SHADOW_VARIABLES in the "env" (and an apiKeyHelper) of the JSON FILES below ROOT (named PREFIX +
    file)."""
    found = []
    for relative in files:
        try:
            document = json.loads(read_file(root, relative, STATE_LIMIT))
        except (FileNotFoundError, ValueError, RecursionError):
            continue
        if not isinstance(document, dict):
            continue
        env = document.get("env") if isinstance(document.get("env"), dict) else {}
        for name in SHADOW_VARIABLES:
            value = env.get(name) if name != HELPER else None if relative in NO_HELPER else document.get(HELPER)
            if isinstance(value, str) and set_value(name, value):
                found.append(shadow_entry(name, f"{prefix}{relative}", value))
    return found


def project_shadows(workspace, agent="claude"):
    """[shadow] of the Claude Code project settings in the start's workspace WORKSPACE (its /work: .claude/settings.json
    and .claude/settings.local.json, whose "env" and apiKeyHelper Claude Code takes - PROJECT_VARIABLES, never its
    CLAUDE_CODE_OAUTH_TOKEN (R4, seen on the wire)): "project": True, "file" /work/... (auth review R1). A workspace
    that is no folder here (sshfs://...): none."""
    if agent != "claude" or not isinstance(workspace, str) or not os.path.isabs(workspace) \
            or not os.path.isdir(workspace):
        return []
    return [{**shadow, "project": True} for shadow in settings_shadows(Path(workspace), SHADOW_PROJECT, WORK_PREFIX)
            if shadow["variable"] in PROJECT_VARIABLES]


def home_shadows(home, agent="claude"):
    """[{"variable", "file" (~/...), "line" (an rc file's) or None, "real"}] of what in HOME's files wins over its login
    file for AGENT (Claude only: SHADOW_VARIABLES in the settings' "env" or exported by an rc file); the strongest
    first. Read as every HOME read is (no link followed, bounded); a value is never kept."""
    if agent != "claude" or not home:
        return []
    found = settings_shadows(home, SHADOW_SETTINGS, "~/")
    for relative in SHADOW_RC:
        try:
            text = read_file(home, relative, RC_LIMIT).decode("utf-8", "replace")
        except (FileNotFoundError, ValueError):
            continue
        for name, value, _, _, number in rc_assignments(text):
            if set_value(name, value):
                found.append(shadow_entry(name, f"~/{relative}", value, number))
    return sorted(found, key=shadow_order)


LIVE_SHADOW = "secrets give --env"   # the "file" of a shadow given while it runs (secret_env_live: secret-env.sh)


def live_shadows(record, agent="claude"):
    """[{"variable", "file": LIVE_SHADOW, "line": None, "real": True, "live": True}] of what was given to the running
    sandbox of RECORD (run.json) with `sandbox-ai secrets give RUN NAME --env` that wins over its login file for AGENT
    (Claude only: SHADOW_VARIABLES): its new shells - and a Claude Code started again in one - have the real value
    (user 2026-12-30, l4mp3: invisible to `login give`, `login --status`, `session options`). Never a value."""
    if agent != "claude" or not isinstance(record, dict) or not record.get("directory"):
        return []
    try:
        given = inspect().module("net").secret_env_module().given(record)
    except Exception:  # noqa: BLE001 - its record not readable: nothing given is known
        return []
    names = {entry["name"] for entry in given if not entry.get("revoked")}
    return [{"variable": name, "file": LIVE_SHADOW, "line": None, "real": name not in CLOUD_VARIABLES, "live": True}
            for name in SHADOW_VARIABLES if name in names and name != HELPER]


def run_of(located):
    """The run record (run.json) of the running start LOCATED, or None."""
    if located.get("state") not in GIVE_STATES:
        return None
    with contextlib.suppress(Exception):  # noqa: BLE001 - its run not found: none
        run_id = located.get("run") or inspect().module("starts").find(located["id"] or located["name"]).get("run")
        return tokens().run_record(run_id, inspect().module("net"))
    return None


def all_shadows(located, agent="claude", record=None):
    """What wins over the login file of the start LOCATED for AGENT: what its HOME sets (home_shadows), what its
    workspace's Claude Code project settings set (project_shadows) and what was given to it while it runs
    (live_shadows; RECORD: its run, else looked up), the strongest first."""
    found = home_shadows(Path(located["home"]), agent) if located.get("home") else []
    if agent == "claude":
        found += project_shadows(located.get("workspace"), agent)
        found += live_shadows(record if record is not None else run_of(located), agent)
    return sorted(found, key=shadow_order)


def shadow_text(shadow):
    """One shadow (home_shadows) in words: "CLAUDE_CODE_OAUTH_TOKEN from ~/.claude/settings.json"; one given while it
    runs: "CLAUDE_CODE_OAUTH_TOKEN of secrets give --env"."""
    if shadow.get("live"):
        return f"{shadow['variable']} of {LIVE_SHADOW}"
    where = shadow["file"] + (f" (line {shadow['line']})" if shadow.get("line") else "")
    return f"{shadow['variable']} from {where}"


def remove_shadows(home, shadows, prefix="~/"):
    """Take each of SHADOWS whose file starts with PREFIX (home_shadows: ~/; project_shadows: /work/, HOME then its
    workspace; one given while it runs never: unshadow revokes it) out of its file in HOME: the variable out of the
    settings' "env" (the rest of the file as it was), the rc file's line that exports it. Written as a start writes
    the HOME (beside the file, renamed over it, never through a link). Returns the files changed."""
    l = launcher()
    changed = []
    shadows = [shadow for shadow in shadows if str(shadow.get("file") or "").startswith(prefix)]
    if not shadows:
        return changed
    for relative in dict.fromkeys(shadow["file"][len(prefix):] for shadow in shadows):
        names = {shadow["variable"] for shadow in shadows if shadow["file"] == f"{prefix}{relative}"}
        if relative in (SHADOW_SETTINGS if prefix == "~/" else SHADOW_PROJECT):
            data, mode = read_file_mode(home, relative, STATE_LIMIT)
            document = json.loads(data)
            if not isinstance(document, dict):
                continue
            env = document.get("env") if isinstance(document.get("env"), dict) else {}
            helper = HELPER in names and HELPER in document
            if not names & set(env) and not helper:
                continue
            for name in names:
                env.pop(name, None)
            if helper:
                document.pop(HELPER)
            if isinstance(document.get("env"), dict) and not document["env"]:
                document.pop("env")
            # (the rest as it was: its other keys, their order, text that is no ASCII, the file's mode - R4)
            content = (json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode()
        elif relative in SHADOW_RC and prefix == "~/":
            data, mode = read_file_mode(home, relative, RC_LIMIT)
            text = data.decode("utf-8", "surrogateescape")
            numbers = {shadow.get("line") for shadow in shadows if shadow["file"] == f"{prefix}{relative}"}
            kept = rc_without(text, names, None if None in numbers else numbers)  # (CLAUDE_CODE_USE_X=0 above stays)
            if kept == text:
                continue
            content = kept.encode("utf-8", "surrogateescape")
        else:
            continue
        l.replace_home_file(str(home), relative, content, mode=mode)
        changed.append(f"{prefix}{relative}")
    with contextlib.suppress(Exception):  # noqa: BLE001 - the launcher's log: names, never a value
        l.LOG.info("login", f"took {', '.join(sorted({s['variable'] for s in shadows}))} out of {', '.join(changed)} "
                            f"of {home}")
    return changed


def sessions():
    """{"sessions": [row per running or kept start of an agent the central store takes], "central": {agent:
    describe() of its central login or None}, "claude_setup_token": the central setup token's (claude_token) or
    None}: which login each start uses, as its HOME has it - and, for Claude, whether a token wins over it ("uses")."""
    found = inspect().module("starts").entries(True)
    stored = {agent: central(agent) for agent in AGENTS}
    token = tokens().central()
    shared = {agent: info["fingerprint"] for agent, info in stored.items() if info}
    if token:
        shared["claude-setup-token"] = token["fingerprint"]
    rows = [session_entry(entry, found, shared) for entry in found
            if entry.get("kind") != "mcp" and entry.get("agent") in AGENTS and entry.get("state") != "damaged"]
    return {"sessions": rows, "central": {agent: public(info) for agent, info in stored.items()},
            "claude_setup_token": public(token),
            "named": {agent: launcher().named_logins(agent) for agent in AGENTS if launcher().named_logins(agent)}}


SOURCE_TEXT = {"store": "central login", "host": "this computer's login", "file": "a login file",
               "none": "no login", "setup-token": "the central setup token", None: "?"}


def source_text(row):
    if row.get("source") == "session":
        return f"from session {one_line(row.get('source_session') or '?')}"
    if row.get("source") == "token-secret":
        return f"the token of the secret {one_line(row.get('source_secret') or '?')}"
    return SOURCE_TEXT.get(row.get("source"), one_line(row.get("source")))


def uses_line(row, central_token):
    """What a Claude session uses, in one line (None for another agent's): its login file, a setup token (the central
    one, or an older one: then how to give the newer), a secret's token, an API key."""
    if row.get("agent") != "claude" or not row.get("uses"):
        return None
    name = one_line(row.get("name") or "NAME")
    give = f"sandbox-ai login give {name} claude --setup-token"
    token = row.get("token") if isinstance(row.get("token"), dict) else {}
    newest = (central_token or {}).get("fingerprint")
    if row["uses"] == "file":
        return "  uses: its login file" + (f"; the setup token {newest} is kept (not used here: {give})"
                                           if newest else "")
    if row["uses"] == "api-key" and token.get("kind") == "llm":
        return "  uses: the model server of --llm (ANTHROPIC_AUTH_TOKEN): its login file is not used"
    if row["uses"] == "api-key":
        return (f"  uses: an API key ({one_line(token.get('variable') or 'ANTHROPIC_API_KEY')}): Claude Code takes it "
                "before any login")
    shown = one_line(token.get("fingerprint") or "?")
    if token.get("kind") == "secret":
        where = f"the token of the secret {one_line(token.get('secret') or '?')} ({shown})"
    elif token.get("central"):
        return f"  uses: the setup token {shown} (the central one; Claude Code takes it before its login file)"
    else:
        where = f"an older setup token {shown}"
    if newest and token.get("fingerprint") != newest:
        return f"  uses: {where} (the central one is {newest}: {give})"
    return f"  uses: {where} (Claude Code takes it before its login file)"


def sessions_lines(result):
    rows = result.get("sessions") or []
    if not rows:
        return ["No running or kept session of " + ", ".join(AGENTS) + "."]
    lines = []
    for row in rows:
        head = (f"{one_line(row.get('name') or '?')}  {one_line(row.get('agent') or '?')}  "
                f"{one_line(row.get('state') or '?')}  login: {source_text(row)}")
        lines.append(head)
        if row.get("login") and isinstance(row.get("info"), dict):
            lines += info_lines(row["info"])
            if row.get("shares_central"):
                lines.append("  the same login as the central one")
        else:
            lines.append(f"  {one_line(row.get('problem') or 'no login')}")
        uses = uses_line(row, result.get("claude_setup_token"))
        for shadow in [s for s in row.get("shadows") or [] if isinstance(s, dict) and s.get("variable")][:4]:
            uses = None  # (what its HOME sets wins over what it got)
            lines.append(f"  uses: {one_line(shadow_text(shadow))}, before its login file"
                         + ("; a real token, readable by the agent" if shadow.get("real") else "")
                         )
        if uses:
            lines.append(uses)
    return lines


# --- one session's login: shown, imported as the central login --------------------------------------------------------

def session_login(name, agent=None, found=None):
    """(located start, its login files (stored_form), describe()) of the start NAME. ValueError: no such start, one of
    another agent than AGENT, no HOME here, no usable login."""
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError(f"not a start's name: {one_line(name)[:80]}")
    located = inspect().locate(name, found)
    shown = one_line(located["name"])
    if agent is not None and located["agent"] != agent:
        raise ValueError(f"{shown} is a {one_line(located['agent'])} session: it has no {agent} login")
    if located["agent"] not in AGENTS:
        raise ValueError(f"{shown} runs {one_line(located['agent'])}: sandbox-ai takes no login of it (only "
                         f"{', '.join(AGENTS)})")
    if located["home"] is None:
        raise ValueError(located["home_why"] or f"{shown} has no HOME here")
    try:
        files = read_login(Path(located["home"]), located["agent"])
    except FileNotFoundError:
        raise ValueError(f"{shown} has no {located['agent']} login in its HOME") from None
    except ValueError as exc:
        raise ValueError(f"the login of {shown} is not taken: {one_line(exc)}") from None
    return located, files, describe(located["agent"], files)


def preview(agent, name):
    """What importing NAME's login as the central login of AGENT would do: {"agent", "session": {name, id, state},
    "login": describe, "central": describe of the stored one or None, "same": it is that very login, "same_account",
    "needs_replace", "running"}."""
    located, _files, info = session_login(name, agent)
    stored = central(agent)
    same = bool(stored and stored["fingerprint"] == info["fingerprint"])
    return {"agent": agent, "session": {"name": located["name"], "id": located["id"], "state": located["state"]},
            "login": public(info), "central": public(stored), "same": same,
            "login_name": launcher().chosen_login(agent),  # (--name LOGIN: kept as that named login, not the central)
            "same_account": same or same_account(info, stored),
            "needs_replace": bool(stored) and not same and not same_account(info, stored),
            "running": located["state"] in RUNNING}


def preview_lines(result):
    session = result.get("session") or {}
    lines = [f"The {result.get('agent')} login of {one_line(session.get('name'))} "
             f"({one_line(session.get('state'))}):", *info_lines(result.get("login") or {})]
    stored, named = result.get("central"), result.get("login_name")
    called = imported_as(result.get("agent"), named)
    if result.get("same"):
        lines.append(f"It is {called} already.")
    elif stored:
        lines.append(f"It replaces {called}" + (" of the same account:" if result.get("same_account") else
                                                " of ANOTHER account (or one that cannot be told):"))
        lines += info_lines(stored)
    elif named:
        lines.append(f"No {one_line(result.get('agent'))} login named {one_line(named)} is kept yet: starts with "
                     f"--login {one_line(named)} have none until then.")
    else:
        lines.append(f"No central {result.get('agent')} login is stored yet: sandboxes use this computer's login "
                     "until then.")
    return lines


def imported_as(agent, named=None):
    """What a session's login is kept as: "the central login", or "the AGENT login NAMED" (--name NAMED)."""
    return f"the {one_line(agent)} login {one_line(named)}" if named else "the central login"


def import_login(agent, name, expect=None, replace=False):
    """Make NAME's login of AGENT the central login (login.write_store), only when its fingerprint is EXPECT (when
    given) and, for a stored login of another account, with REPLACE. Returns {"imported", "agent", "session", "login",
    "replaced", "notes"}."""
    if expect is not None and not FINGERPRINT.fullmatch(str(expect)):
        raise ValueError("--expect is the 8 hex characters of a login's fingerprint")
    located, files, info = session_login(name, agent)
    shown = one_line(located["name"])
    if expect is not None and info["fingerprint"] != expect:
        raise ValueError(f"the login of {shown} changed since it was shown (fingerprint {info['fingerprint']} now, "
                         f"not {expect}): look at it again")
    stored = central(agent)
    notes = []
    if stored and stored["fingerprint"] == info["fingerprint"]:
        return {"imported": False, "agent": agent, "session": located["name"], "login": public(info),
                "replaced": None, "notes": [f"it is {imported_as(agent, launcher().chosen_login(agent))} already"]}
    if stored and not same_account(info, stored) and not replace:
        named = launcher().chosen_login(agent)
        raise ValueError(f"{imported_as(agent, named) if named else f'the central {agent} login'} is of another "
                         "account, or its account cannot be told: add --replace to replace it")
    login_module().write_store(agent, files)
    if located["state"] in RUNNING:
        notes.append(f"{shown} still runs with this login: when it refreshes the tokens there, the central copy may "
                     f"stop working (sandbox-ai login {agent} logs in again)")
    elif agent != "claude":
        # Its next start (with the central login) takes the store's newer tokens over the copy in its HOME
        # (agent_sandbox.sync_store_login), as a sandbox whose login came from the store does.
        with contextlib.suppress(OSError, ValueError):
            digest = hashlib.sha256(read_file(Path(located["home"]), launcher().AUTH_TARGETS[agent],
                                              LOGIN_LIMIT)).hexdigest()
            launcher().remember_sync(agent, located["home"], digest)
    return {"imported": True, "agent": agent, "session": located["name"], "login": public(info),
            "replaced": public(stored), "notes": notes}


def login_module():
    loaded = module("login")
    loaded._launcher = loaded._launcher or launcher()
    return loaded


# --- a start's login from a session (--auth-from-session) -------------------------------------------------------------

def copy_into(a, home, warn=None):
    """Prepare the HOME of the start A (--auth-from-session NAME): NAME's login of A's agent copied in, unless HOME
    has one already (a resumed start keeps its own). Returns [(what it came from, relative target)]; sets
    a.session_login, what write_back compares at the end. ValueError: NAME is not a start of that agent with a
    usable login here."""
    l = launcher()
    warn = warn or (lambda line: print(f"agent-sandbox: {line}", file=sys.stderr))
    name, agent = a.auth_from_session, a.agent
    target = l.AUTH_TARGETS[agent]
    a.session_login = None
    if (Path(home) / target).exists() or (Path(home) / target).is_symlink():
        return []
    try:
        located, files, info = session_login(name, agent)
    except ValueError as exc:
        raise ValueError(f"--auth-from-session: {exc}") from None
    if located["home"] and Path(located["home"]).resolve() == Path(home).resolve():
        raise ValueError("--auth-from-session names this very start")
    source = read_file(Path(located["home"]), target, LOGIN_LIMIT)
    copied = []
    for relative in sorted(files, key=lambda path: path == target):  # (Claude's account state first)
        l.replace_private(files[relative], Path(home), relative)
        copied.append((f"session {located['name']}: ~/{relative}", relative))
    a.session_login = {"name": located["name"], "id": located["id"], "agent": agent,
                       "source": hashlib.sha256(source).hexdigest(),
                       "copied": hashlib.sha256(files[target]).hexdigest(), "accounts": {}}
    if info["kind"] != "api-key":
        warn("--auth-from-session: " + ROTATING_NOTE.format(agent=agent, name=one_line(located["name"])))
    if agent == "claude":
        # Which account the copied tokens are, asked now while they are valid (the end of the run compares it).
        oauth = l.claude_oauth_from(files[target])
        state = a.session_login["accounts"]
        threading.Thread(target=lambda: l.claude_token_account(state, oauth, final=True), daemon=True).start()
    return copied


def write_back(a, home):
    """At the end of a run with --auth-from-session: the tokens the agent refreshed in HOME go back into the source
    session's kept HOME - only when the source does not run, its login is still the one copied in, and the refreshed
    login is of the same account. A status line, or None (nothing refreshed)."""
    state = getattr(a, "session_login", None)
    if not state:
        return None
    l = launcher()
    agent, target = state["agent"], l.AUTH_TARGETS[state["agent"]]
    try:
        data = read_file(Path(home), target, LOGIN_LIMIT)
    except (OSError, ValueError):
        return None
    if hashlib.sha256(data).hexdigest() == state["copied"]:
        return None
    shown = one_line(state["name"])
    if l.login_given(getattr(a, "control_dir", None), agent) is not None:
        return (f"the {agent} login was not written back to session {shown}: another login was given to this one "
                "while it ran (sandbox-ai login give)")
    where = f"the HOME of session {shown}"
    try:
        located = inspect().locate(state["id"] or state["name"])
    except ValueError:
        return f"the refreshed {agent} login was not written back: session {shown} is gone"
    if located["state"] in RUNNING:
        return (f"the refreshed {agent} login was not written back to {where}: it runs (a running session's HOME is "
                "never written); it may have to log in again")
    if located["home"] is None:
        return f"the refreshed {agent} login was not written back: {one_line(located['home_why'] or 'no HOME')}"
    sessions = inspect().module("sessions")
    try:
        with sessions.session_lock(located["id"]):
            located = inspect().locate(located["id"])
            if located["state"] in RUNNING or located["home"] is None:
                return f"the refreshed {agent} login was not written back to {where}: it was started meanwhile"
            return merge_back(agent, Path(located["home"]), data, state, where, run_home=Path(home))
    except ValueError as exc:
        return f"the refreshed {agent} login was not written back to {where}: {one_line(exc)}"


def merge_back(agent, source_home, data, state, where, run_home=None):
    """write_back's merge, under the session's lock: DATA (the run's login file) into SOURCE_HOME's. When the host
    redeemed the run's refresh token (merge_refreshed), RUN_HOME (the run's own HOME) gets the fresh tokens too."""
    l = launcher()
    target = l.AUTH_TARGETS[agent]
    try:
        current = read_file(source_home, target, LOGIN_LIMIT)
    except (OSError, ValueError) as exc:
        return f"the refreshed {agent} login was not written back to {where}: {one_line(exc)}"
    if hashlib.sha256(current).hexdigest() != state["source"]:
        return f"the {agent} login in {where} changed since it was copied: kept its own"
    given = None
    if agent == "claude":
        new, old = l.claude_oauth_from(data), l.claude_oauth_from(current)
        if new is None or old is None or not (old["expiresAt"] < new["expiresAt"]
                                              and new["expiresAt"] / 1000 <= time.time() + l.OAUTH_MAX_LIFETIME):
            return None
        accounts = state.setdefault("accounts", {})
        mine, theirs = (l.claude_token_account(accounts, old, final=True),
                        l.claude_token_account(accounts, new, final=True))
        if not (isinstance(mine, (tuple, list)) and isinstance(theirs, (tuple, list)) and tuple(mine) == tuple(theirs)):
            return (f"the refreshed Claude login was not written back to {where}: its account could not be checked "
                    "to be the same")
        content = l.merge_claude_login(current, new)
    else:
        try:
            stored, sandbox = json.loads(current), json.loads(data)
        except (ValueError, RecursionError):
            return None
        problems = []
        merged = l.merge_refreshed(agent, stored, sandbox, problems.append) if isinstance(stored, dict) else None
        if merged is None:
            return f"the refreshed {agent} login was not written back to {where}: {problems[0]}" if problems else None
        content = json.dumps(merged, indent=2).encode()
        given = l.sandbox_with_tokens(agent, merged, sandbox) if run_home is not None else None
    l.replace_home_file(str(source_home), target, content)
    if given is not None:
        try:
            l.replace_home_file(str(run_home), target, given)
        except (OSError, ValueError) as exc:
            return (f"refreshed {agent} login written back to {where} (redeemed on the host; the fresh tokens could "
                    f"not be put into this run's HOME: {one_line(exc)})")
        return f"refreshed {agent} login written back to {where} (redeemed on the host; this run's HOME has the fresh tokens)"
    return f"refreshed {agent} login written back to {where}"


# --- a login given to a sandbox that runs (sandbox-ai login give) -----------------------------------------------------

# Whether the agent reads its login file again by itself while it runs (else it must be started again in its
# sandbox: sandbox-ai kits restart-agent). Claude Code reads ~/.claude/.credentials.json again before a request
# (what the launcher's own sync of a running sandbox relies on, agent_sandbox.claude_login_sync).
READS_AGAIN = {"claude": True}
GIVE_STATES = ("running", "paused")


def companions(located):
    """The agents the start LOCATED runs beside its own (--with A,B of its kept options), each once."""
    options = []
    if located.get("directory"):
        with contextlib.suppress(OSError, ValueError, RecursionError):
            data = json.loads((Path(located["directory"]) / "session.json").read_text())
            options = data.get("options") if isinstance(data, dict) and isinstance(data.get("options"), list) else []
    found, index = [], 0
    while index < len(options):
        flag, sep, joined = str(options[index]).partition("=")
        if flag in ("--with", "-wa"):
            value = joined if sep else str(options[index + 1]) if index + 1 < len(options) else ""
            found += [part.strip() for part in value.split(",") if part.strip()]
            index += 0 if sep else 1
        index += 1
    return list(dict.fromkeys(found))


def make_home_dirs(home, relative):
    """The folders that hold RELATIVE in the sandbox HOME, made where they are missing (0700) - each step through a
    directory descriptor that follows no link (the agent may swap a folder for a link while it runs). ValueError for
    a link or a non-directory on the way."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    parts = Path(relative).parts[:-1]
    if any(part in ("..", "/") for part in Path(relative).parts):
        raise ValueError(f"path outside the sandbox HOME: {relative}")
    fd = os.open(home, flags)
    try:
        for part in parts:
            with contextlib.suppress(FileExistsError):
                os.mkdir(part, 0o700, dir_fd=fd)
            try:
                following = os.open(part, flags, dir_fd=fd)
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                    raise ValueError(f"~/{relative}: a link or no folder on the way (not followed)") from None
                raise
            os.close(fd)
            fd = following
    finally:
        os.close(fd)


def give_source(agent, from_session, target, token=False):
    """(what it is called, its login files (stored_form; None for a setup token), describe()) of the login to give:
    the central one, the central setup token (TOKEN), or the session FROM_SESSION's (not TARGET's own). ValueError:
    none there."""
    if token:
        if agent != "claude" or from_session is not None:
            raise ValueError("--setup-token gives Claude Code's setup token: a claude session, no --from-session")
        info = tokens().central()
        if info is None:
            raise ValueError("no Claude setup token is kept (sandbox-ai login claude --setup-token); give the central "
                             "login without --setup-token, or another session's with --from-session NAME")
        return "the central setup token", None, info
    if from_session is None:
        files, named = central_files(agent), launcher().chosen_login(agent)
        if files is None and named:
            raise ValueError(f"no {agent} login named {named} is kept (sandbox-ai login {agent} --name {named})")
        if files is None:
            raise ValueError(f"no central {agent} login is stored (sandbox-ai login {agent}); give another session's "
                             "with --from-session NAME (sandbox-ai login --status --sessions)")
        try:
            return (f"the login {named}" if named else "the central login"), files, describe(agent, files)
        except ValueError as exc:
            raise ValueError(f"the central {agent} login is not usable ({one_line(exc)}): sandbox-ai login "
                             f"{agent}") from None
    if not isinstance(from_session, str) or not NAME.fullmatch(from_session):
        raise ValueError(f"not a start's name: {one_line(from_session)[:80]}")
    named = inspect().locate(from_session)
    if named["id"] and named["id"] == target["id"] or (
            named["home"] and target["home"] and Path(named["home"]).resolve() == Path(target["home"]).resolve()):
        raise ValueError(f"{one_line(target['name'])} is the session the login is taken from: it has it")
    located, files, info = session_login(from_session, agent)
    return f"the login of session {one_line(located['name'])}", files, info


def give_target(run, agent=None, token=False):
    """(located start, the agent whose login it takes) of the start RUN: one that runs, or a stopped one whose start
    is kept (given for its next start). ValueError names the start: orphaned, another agent's, no HOME on this
    machine (a setup token needs none: it is saved in its options)."""
    located = inspect().locate(run)
    shown = one_line(located["name"])
    stopped = located["state"] == "stopped" and bool(located.get("directory"))
    if located["state"] not in GIVE_STATES and not stopped:
        raise ValueError(f"{shown} does not run ({one_line(located['state'])}): a login is given to a sandbox that "
                         f"runs or to a stopped one. A stopped one takes the central login at its next start by "
                         f"itself, or another session's: sandbox-ai resume {shown} --auth-from-session NAME")
    agent = agent or located["agent"]
    if agent not in AGENTS:
        raise ValueError(f"{shown} runs {one_line(located['agent'])}: sandbox-ai gives no login of it (only "
                         f"{', '.join(AGENTS)})")
    if agent != located["agent"] and agent not in companions(located):
        raise ValueError(f"{shown} is a {one_line(located['agent'])} session and runs no {agent} beside it (--with): "
                         f"it takes no {agent} login")
    if token and agent != located["agent"]:
        raise ValueError(f"{shown}: a setup token is given to a claude session's own Claude Code (not one --with)")
    if located["home"] is None and not (token and stopped):
        raise ValueError(f"{shown}: {one_line(located['home_why'] or 'its HOME is not on this machine')}; a login "
                         "cannot be put into it from here")
    return located, agent


def options_of(located):
    """The saved options of the start LOCATED ([]: none read)."""
    return saved_options(located) if located.get("directory") else []


def in_effect_now(target, agent):
    """(what the Claude start TARGET uses now - token_use -, its token): ("file", None) for another agent."""
    if agent != "claude":
        return "file", None
    entry = {"state": target["state"], "run": None}
    if target["state"] in GIVE_STATES:
        with contextlib.suppress(Exception):  # noqa: BLE001 - its run not found: its options say it
            entry["run"] = inspect().module("starts").find(target["id"] or target["name"]).get("run")
    central_token = tokens().central()
    return token_use(entry, options_of(target) + project_options(target)[1],
                     central_token["fingerprint"] if central_token else None)


def give_preview(run, agent=None, from_session=None, token=False):
    """What `login give RUN` would do, nothing written: {"agent", "run": {name, id, state}, "source", "login":
    describe, "current": describe of the login RUN uses now or None (a token Claude Code takes before its login file:
    that token), "same": it has that very login, "same_account", "reads_again", "restart": whether its agent can be
    started again inside it, "stopped": saved for its next start}."""
    target, agent = give_target(run, agent, token)
    source, files, info = give_source(agent, from_session, target, token)
    uses, used_token = in_effect_now(target, agent)
    refuse_llm(target, uses, used_token)
    current = None
    if uses == "token" and used_token:
        current = {**(tokens().describe({"fingerprint": used_token["fingerprint"] or "?", "stored": None}) or {}),
                   "fingerprint": used_token["fingerprint"], "secret": used_token.get("secret")}
    elif uses == "file" and target["home"]:
        with contextlib.suppress(FileNotFoundError, ValueError):
            current = describe(agent, read_login(Path(target["home"]), agent))
    shadows = all_shadows(target, agent)
    in_file = bool(current and current["fingerprint"] == info["fingerprint"] and (token or uses == "file"))
    same = in_file and not shadows  # (a variable of its HOME's wins over it: not what it uses - session l4mp3)
    stopped = target["state"] not in GIVE_STATES
    live = token or uses == "file"  # (from a token or an API key back to the login file: started again)
    return {"agent": agent, "run": {"name": target["name"], "id": target["id"], "state": target["state"]},
            "source": source, "login": public(info), "current": public(current), "same": same,
            "same_account": same or same_account(info, current),
            "reads_again": bool(READS_AGAIN.get(agent)) and live and not stopped, "stopped": stopped,
            "uses": uses, "restart": False if stopped else can_restart(target), "shadows": shadows,
            "in_file": in_file and not token}


def can_restart(target):
    """Whether `kits restart-agent` can start the agent of the running start TARGET again inside its sandbox."""
    with contextlib.suppress(Exception):  # noqa: BLE001 - asked only to say what comes next
        return bool(module("kits_live").listing(target["name"]).get("restart"))
    return False


def give_lines(result):
    run = result.get("run") or {}
    source = one_line(result.get("source") or "the login")  # (another host's answer: one escaped line, R4)
    lines = [f"{source[:1].upper()}{source[1:]} ({one_line(result.get('agent'))}):",
             *info_lines(result.get("login") or {})]
    shown = one_line(run.get("name"))
    shadows = [shadow for shadow in result.get("shadows") or [] if isinstance(shadow, dict) and shadow.get("variable")]
    if result.get("same"):
        lines.append(f"{shown} has this login already.")
    elif result.get("in_file") and shadows:
        # (its login file holds this very login: what wins over it is what is wrong - said once, never "It replaces
        # the login it has now" with the same account twice: auth review R5)
        if len(shadows) == 1:
            return lines + [f"{shown} has this login in its login file, but {one_line(shadow_text(shadows[0]))} wins "
                            "over it" + (": a real token, readable by the agent" if shadows[0].get("real") else "")]
        return lines + [f"{shown} has this login in its login file, but these win over it:"] + [
            f"  {one_line(shadow_text(shadow))}" + (": a real token, readable by the agent" if shadow.get("real")
                                                     else "") for shadow in shadows[:8]]
    elif result.get("current"):
        lines.append(f"It replaces the login {shown} ({one_line(run.get('state'))}) has now" + (
            " of the same account:" if result.get("same_account") else " of ANOTHER account (or one that cannot be "
                                                                        "told):"))
        lines += info_lines(result["current"])
    else:
        lines.append(f"{shown} ({one_line(run.get('state'))}) has no {result.get('agent')} login now.")
    if result.get("stopped") and not result.get("same"):
        lines.append(f"{shown} is stopped: it takes it at its next start (sandbox-ai resume {shown}).")
    lines += shadow_lines(result, shown)
    return lines


def shadow_lines(result, shown):
    """What in the HOME of the start SHOWN wins over its login file (RESULT's "shadows"), one line each."""
    return [f"{one_line(shadow_text(shadow))} wins over {shown}'s login file"
            + (": a real token, readable by the agent" if shadow.get("real") else "")
            for shadow in (result.get("shadows") or [])[:8] if isinstance(shadow, dict) and shadow.get("variable")]


def save_login_options(target, add=(), drop=()):
    """The saved options of the start TARGET with ADD given and DROP (OPTION=VALUE as saved) taken out
    (sessions.changed_options): what its later starts take. The lines of what changed."""
    sessions = inspect().module("sessions")
    if not target.get("id") or not target.get("directory"):
        return []
    with sessions.session_lock(target["id"]):
        data = sessions.load(target["id"])
        saved = [str(token) for token in data.get("options") or []]
        drop = [spec for spec in drop if spec.split("=", 1)[0].lstrip("-") in
                {option.split("=", 1)[0].lstrip("-") for option in launcher().canonical_options(saved)}]
        if not add and not drop:
            return []
        options, changes = sessions.changed_options(data, list(add), list(drop))
        data["options"] = options
        sessions.save(target["id"], data)
    return changes


def token_options(target):
    """The --drop-option specs of the saved options of TARGET that give Claude Code a token or an API key (they win
    over its login file): CLAUDE_CODE_OAUTH_TOKEN, ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN of --secret-env, --api-key,
    --env. ([specs], [variables])."""
    given = tokens().given_variables(options_of(target))
    return [f"{flag}={value}" for flag, value in given.values()], list(given)


def give_token(target, info, expect, result, restart=False):
    """give_login's half for the central setup token INFO: a running Claude Code switched at once (its proxy, its
    managed settings), a stopped one's options saved; the token-giving options it had dropped."""
    t, shown = tokens(), one_line(target["name"])
    entry = t.stored()
    if entry is None or entry["fingerprint"] != info["fingerprint"]:
        raise ValueError(f"the central setup token changed since it was shown (fingerprint "
                         f"{entry['fingerprint'] if entry else 'none'} now, not {expect}): look at it again")
    drop, variables = token_options(target)
    blank = [name for name in variables if name in t.RIVALS]
    if target["state"] in GIVE_STATES:
        run_id = inspect().module("starts").find(target["id"] or target["name"]).get("run")
        record = t.run_record(run_id, inspect().module("net"))
        why = t.live_refusal(record)
        if why:
            error = ValueError(f"{shown} cannot be switched to the setup token while it runs: {why}; start it again "
                               f"with it: sandbox-ai resume {shown} --restart --auth-setup-token")
            error.restart = ["resume", target["name"], "--restart", "--auth-setup-token"]
            raise error
        t.give_live(record, entry, blank=blank, net_module=inspect().module("net"))
        result["notes"].append("Claude Code takes it at its next request: nothing to restart (its settings say it, "
                               "and they win over its environment)")
    else:
        result["saved"] = True
        result["notes"].append(f"{shown} takes it at its next start (sandbox-ai resume {shown})")
    named = launcher().chosen_login("claude")
    changes = save_login_options(target, add=["--auth-setup-token", *([f"--login={named}"] if named else [])],
                                 drop=drop)
    if drop:
        result["notes"].append("no longer given at its starts: " + ", ".join(one_line(spec) for spec in drop))
    result["given"], result["options"] = True, changes
    with contextlib.suppress(Exception):  # noqa: BLE001 - the launcher's log: names and a fingerprint, never a token
        launcher().LOG.info("login", f"give: the claude setup token {info['fingerprint']} to {shown} "
                                     f"(run {target.get('id')})")
    return result


def give_login(run, agent=None, from_session=None, expect=None, restart=False, token=False):
    """Give the login (central, FROM_SESSION's, or the central setup token: TOKEN) to the start RUN - put into the
    HOME of a running one (only when its fingerprint is EXPECT, when given), or for a stopped one into its kept HOME
    and options, for its next start. Returns {"given", "agent", "run", "name", "source", "login", "replaced",
    "reads_again", "restart_needed", "restarted", "saved", "notes"}; never a token. RESTART: start its agent again
    inside the sandbox when it does not take the login by itself (kits restart-agent)."""
    if expect is not None and not FINGERPRINT.fullmatch(str(expect)):
        raise ValueError("--expect is the 8 hex characters of a login's fingerprint")
    l = launcher()
    target, agent = give_target(run, agent, token)
    shown = one_line(target["name"])
    source, files, info = give_source(agent, from_session, target, token)
    if expect is not None and info["fingerprint"] != expect:
        raise ValueError(f"{source} changed since it was shown (fingerprint {info['fingerprint']} now, not {expect}): "
                         "look at it again")
    running = target["state"] in GIVE_STATES
    uses, used_token = in_effect_now(target, agent)
    refuse_llm(target, uses, used_token)
    result = {"given": False, "agent": agent, "run": target["id"], "name": target["name"], "source": source,
              "login": public(info), "replaced": None, "reads_again": False, "restart_needed": False,
              "restarted": False, "saved": False, "notes": []}
    if token:
        if uses == "token" and used_token and used_token.get("kind") == "setup-token" and \
                used_token.get("fingerprint") == info["fingerprint"] and (running or tokens().uses(options_of(target))):
            result["notes"].append(f"{shown} has this login already")
            return result
        result["reads_again"] = running
        return give_token(target, info, expect, result, restart)
    home = Path(target["home"])
    main = l.AUTH_TARGETS[agent]
    current, data = None, None
    with contextlib.suppress(FileNotFoundError, ValueError):
        data = read_file(home, main, LOGIN_LIMIT)
        current = describe(agent, read_login(home, agent))
    result["replaced"] = public(current)
    reads_again = bool(READS_AGAIN.get(agent)) and uses == "file" and running
    result["reads_again"] = reads_again
    shadows = all_shadows(target, agent)
    result["shadows"] = shadows
    if current and current["fingerprint"] == info["fingerprint"] and uses == "file":
        if shadows:  # (never "it has it already" while a variable of its HOME wins over it - session l4mp3)
            result["notes"].append(f"{shown} has this login in its login file, but {shadow_text(shadows[0])} wins "
                                   "over it")
        else:
            result["notes"].append(f"{shown} has this login already")
        return result
    sessions = inspect().module("sessions")
    lock = sessions.session_lock(target["id"]) if target.get("directory") and target.get("id") else \
        contextlib.nullcontext()
    with lock:  # not while it is being started or stopped (its HOME is being prepared or packed)
        again = inspect().locate(target["id"] or target["name"])
        if (again["state"] in GIVE_STATES) != running or again["home"] != target["home"]:
            raise ValueError(f"{shown} ended, started or was restarted meanwhile: nothing was given")
        if not (current and current["fingerprint"] == info["fingerprint"]):
            written = l.merge_claude_login(data, l.claude_oauth_from(files[main])) if agent == "claude" else files[main]
            if running:  # (before its HOME has it: its refreshes from now on go to this login - adopt_given_claude)
                note_given(target, agent, from_session, written)
            for relative in sorted(files, key=lambda path: path == main):  # (Claude's account state first)
                content = files[relative]
                if agent == "claude" and relative == main:
                    # The login alone: what else its credentials file holds stays (the OAuth tokens of its MCP
                    # servers).
                    content = written
                elif agent == "claude":
                    # ~/.claude.json is Claude's own state while it runs (its projects, its settings): only a HOME
                    # that has none gets the account subset; an existing one is left to Claude, which asks its
                    # account anew.
                    with contextlib.suppress(FileNotFoundError, ValueError):
                        read_file(home, relative, STATE_LIMIT)
                        continue
                make_home_dirs(str(home), relative)
                l.replace_home_file(str(home), relative, content)
    result["given"] = True
    if from_session is None:  # its later starts keep the login given (--login NAME; the unnamed one: none)
        named, saved = l.chosen_login(agent), l.canonical_options([str(o) for o in options_of(target)])
        if named:
            result["options"] = save_login_options(target, add=[f"--login={named}"])
            if running:
                result["notes"].append(f"what it refreshes goes into the login {named} from its next start")
        elif start_login(agent, [], target) != "default":
            # The unnamed login, while its project file or your defaults name another: --login default kept, or its
            # next start would take that one again (auth review R3: "given", then undone by its next start).
            result["options"] = save_login_options(target, add=["--login=default"])
            result["notes"].append(f"its later starts keep the unnamed login (--login default): its "
                                   f"{'project file' if project_login(target, agent) else 'defaults'} name the "
                                   f"login {start_login(agent, [], target)}")
        elif any(option.split("=", 1)[0] == "--login" for option in saved):
            result["options"] = save_login_options(target, drop=["--login"])
    with contextlib.suppress(Exception):  # noqa: BLE001 - the launcher's log: names and a fingerprint, never a token
        l.LOG.info("login", f"give: the {agent} login {info['fingerprint']} ({source}) into the HOME of {shown} "
                            f"(run {target.get('id')})")
    if info["kind"] != "api-key":
        result["notes"].append(
            f"{shown} and {'every sandbox with the central login' if from_session is None else source} now share "
            "this login: subscription logins rotate their refresh tokens, and two sandboxes that refresh the same "
            "one can log each other out (log in again then: sandbox-ai login " + agent + ")")
    if agent == "claude" and uses != "file":
        # A token or an API key wins over the login file (Claude Code's authentication order): taken out of the
        # start's options, and while it runs emptied in its managed settings (they win over its environment) - a
        # variable gone from the settings is not unset in the running process, so its agent is started again.
        drop, variables = token_options(target)
        if running:
            run_id = inspect().module("starts").find(target["id"] or target["name"]).get("run")
            record = tokens().run_record(run_id, inspect().module("net"))
            if record is not None and record.get("session_dir"):
                with contextlib.suppress(ValueError):
                    tokens().take_back_live(record, blank=[name for name in variables if name in tokens().RIVALS],
                                            net_module=inspect().module("net"))
        result["options"] = (result.get("options") or []) + save_login_options(
            target, drop=drop + (["--auth-setup-token"] if tokens().uses(options_of(target)) else []))
        result["notes"].append("Claude Code takes a token before its login file: the token it had is no longer given"
                               + (f" ({', '.join(one_line(spec) for spec in drop)})" if drop else ""))
        path, kept = project_options(target)
        project = tokens().given_variables(kept)
        if project:  # (the project file is yours: its later starts get it again until it is taken out there)
            result["project_tokens"] = {"file": one_line(path or ".sandbox-ai.json")[:300], "options": [
                one_line(f"{flag} {value}")[:200] for flag, value in project.values()]}
            result["notes"].append(f"its project file {one_line(path or '.sandbox-ai.json')} gives "
                                   f"{', '.join(project)} at each start ({'; '.join(result['project_tokens']['options'])}"
                                   f"): its next start takes it again - take it out of that file, then sandbox-ai "
                                   f"wizard trust {one_line(path or '.sandbox-ai.json')}")
    if not running:
        result["saved"] = True
        result["notes"].append(f"{shown} takes it at its next start (sandbox-ai resume {shown})")
        return result
    if reads_again:
        result["notes"].append(f"{agent} reads its login file again before its next request: nothing to restart")
        return result
    result["restart_needed"] = True
    if restart:
        try:
            module("kits_live").restart_agent(target["name"], out=lambda line: None)
            result["restarted"] = True
        except Exception as exc:  # noqa: BLE001 - the login is given; said, with the way that works
            result["notes"].append(f"its agent was not started again ({one_line(exc)[:300]})")
    if not result["restarted"]:
        result["notes"].append(f"{agent} takes the new login when it starts: start it again inside the sandbox "
                               f"(sandbox-ai kits restart-agent {shown}; its conversation continues), or restart the "
                               f"start (sandbox-ai resume {shown} --restart)")
    return result


def note_given(target, agent, from_session, written):
    """Tell the running start TARGET's launcher that AGENT's login in its HOME is a given one from now on (the
    launcher's LOGIN_GIVEN in its run's directory): the central login's file (default or named) with its digest and
    that of WRITTEN (what goes into the HOME), or another session's (FROM_SESSION: no path - its refreshes then stay
    in it). Digests and a path, never a token. Not told (an older run, its record gone): ValueError, nothing given."""
    l = launcher()
    record = run_of(target)
    if not isinstance(record, dict) or not record.get("directory") or not Path(record["directory"]).is_dir():
        raise ValueError(f"{one_line(target['name'])}: its run is not found (has it ended?): nothing was given")
    path = None if from_session is not None else l.auth_store(agent) / l.AUTH_TARGETS[agent]
    entry = {"at": time.time(), "path": str(path) if path else None,
             "store": l.credential_digest(path) if path else None, "sandbox": hashlib.sha256(written).hexdigest()}
    file = Path(record["directory"]) / l.LOGIN_GIVEN
    try:
        data = json.loads(l.read_config_bytes(file, 1 << 16))
    except (OSError, ValueError, RecursionError):
        data = {}
    given = data.get("given") if isinstance(data, dict) and isinstance(data.get("given"), dict) else {}
    l.write_private_file(file, (json.dumps({"version": 1, "given": {**given, agent: entry}}, indent=2) + "\n").encode())


def unshadow(run, agent=None, restart=False):
    """Take what wins over the login file (all_shadows) out of the HOME and the workspace's Claude Code settings of
    the start RUN, and back from its new shells what was given while it runs - the human's step, asked before - and,
    while it runs, start its agent again (RESTART: kits restart-agent; a variable taken out of its settings is not
    unset in the running process). {"name", "agent", "removed": [shadow], "changed": [file],
    "restart_needed", "restarted", "notes"}; never a value."""
    target, agent = give_target(run, agent)
    shown = one_line(target["name"])
    if not target["home"]:
        raise ValueError(f"{shown}: its HOME is not on this machine")
    result = {"name": target["name"], "agent": agent, "removed": [], "changed": [], "restart_needed": False,
              "restarted": False, "notes": []}
    sessions = inspect().module("sessions")
    lock = sessions.session_lock(target["id"]) if target.get("directory") and target.get("id") else \
        contextlib.nullcontext()
    with lock:
        record = run_of(target)
        shadows = all_shadows(target, agent, record or {})
        if not shadows:
            result["notes"].append(f"nothing in {shown}'s HOME, workspace or new shells wins over its login file")
            return result
        result["changed"] = remove_shadows(Path(target["home"]), shadows)
        if any(s.get("project") for s in shadows):  # (its workspace's Claude Code settings: asked as the HOME's are)
            result["changed"] += remove_shadows(Path(target["workspace"]), shadows, WORK_PREFIX)
        result["removed"] = shadows
    live = [shadow["variable"] for shadow in shadows if shadow.get("live")]
    if live and record is not None:
        # (given while it runs, secrets give --env: revoked from its new shells, and emptied in its managed settings,
        # which win over the environment a Claude Code started again in one of them would get)
        secret_env = inspect().module("net").secret_env_module()
        for variable in live:
            with contextlib.suppress(ValueError):
                secret_env.revoke(target["id"] or target["name"], variable)
                result["changed"].append(f"{LIVE_SHADOW} {variable} (revoked)")
        with contextlib.suppress(ValueError, OSError):
            tokens().set_managed_env(record["session_dir"], {name: "" for name in live})
    if target["state"] not in GIVE_STATES:
        result["notes"].append(f"{shown} uses its login file at its next start")
        return result
    result["restart_needed"] = True
    if restart:
        try:
            module("kits_live").restart_agent(target["name"], out=lambda line: None)
            result["restarted"] = True
        except Exception as exc:  # noqa: BLE001 - taken out; said, with the way that works
            result["notes"].append(f"its agent was not started again ({one_line(exc)[:300]})")
    if not result["restarted"]:
        result["notes"].append(f"its running {agent} still has it: start it again (sandbox-ai kits "
                               f"restart-agent {shown}, its conversation continues; or sandbox-ai resume {shown} "
                               "--restart)")
    return result


GIVE_LOGIN = re.compile(r"(?:no central (?P<none>[a-z0-9-]+) login is stored|the central (?P<bad>[a-z0-9-]+) login "
                        r"is not usable|no (?P<named>[a-z0-9-]+) login named \S+ is kept)")
GIVE_LLM = re.compile(r"(?P<name>\S+) runs Claude Code against the model server of --llm")
GIVE_STOPPED = re.compile(r"(?P<name>\S+) does not run \((?:stopped|orphaned)\): a login is given to a sandbox "
                          r"that runs")


def give_offered(error, host, run, from_session=None, run_command=None):
    """What a `login give` refusal ERROR names that this machine can do, asked once on a terminal and done (on HOST
    when given): no central login, or one that is not usable - `sandbox-ai login AGENT` there (its own sign-in on
    this terminal), then the give again; RUN stopped - its start again (`resume RUN`, with --auth-from-session
    FROM_SESSION when another session's login was asked for), which takes that login itself. True once done."""
    fixes = inspect().module("fixes")
    text = str(error)
    via = [] if host is None else ["hosts", "run", host, "--"]
    if "no Claude setup token is kept" in text:
        return fixes.next_offered("keep the Claude setup token (then it is given)",
                                  ["sandbox-ai", *via, "login", "claude", "--setup-token"], run_command=run_command) == 0
    found = GIVE_LOGIN.search(text)
    if found:
        agent = found["none"] or found["bad"] or found["named"]
        named = launcher().chosen_login(agent)
        return fixes.next_offered(f"log in {agent}{f' as {named}' if named else ''} (then it is given)",
                                  ["sandbox-ai", *via, "login", agent, *(["--name", named] if named else [])],
                                  run_command=run_command) == 0
    if GIVE_LLM.search(text):  # (its login is used only without --llm: started again without it, asked)
        again = ["--restart"] if "--restart --drop-option llm" in text else []
        return fixes.next_offered(f"start {one_line(run)} again without --llm (it then uses its login)",
                                  ["sandbox-ai", *via, "resume", str(run), *again, "--drop-option", "llm"],
                                  run_command=run_command) == 0
    stopped = GIVE_STOPPED.search(text)
    if stopped:
        words = ["resume", str(run), *(["--auth-from-session", str(from_session)] if from_session else [])]
        return fixes.next_offered(f"start {one_line(run)} again" + (" with that login" if from_session else
                                                                    " (it takes the central login)"),
                                  ["sandbox-ai", *via, *words], run_command=run_command) == 0
    return False


def give_parser():
    """The parser of `sandbox-ai login give` (its own: `login` hands the launcher's options on; also what completes
    the command, completion.OWN_PARSERS)."""
    import argparse
    parser = argparse.ArgumentParser(
        prog="sandbox-ai login give", allow_abbrev=False,
        description="Give the sandbox RUN (its start's name or run id, sandbox-ai list) an agent login: the central "
                    "login of its agent (sandbox-ai login AGENT), with --from-session NAME the login another session "
                    "has in its HOME, or with --setup-token (claude) the central setup token. A login is put into "
                    "RUN's HOME as a start puts it there (checked, mode 0600, never through a link); no token is "
                    "shown, logged or passed as an argument. A stopped RUN takes it at its next start (its kept HOME "
                    "and options). Claude Code reads its login file again by itself, and a setup token at its next "
                    "request; back from a token to a login file, and for the other agents, the agent is started "
                    "again inside the sandbox (asked, or --restart: sandbox-ai kits restart-agent RUN).")
    parser.add_argument("run", metavar="RUN")
    parser.add_argument("agent", nargs="?", choices=AGENTS, metavar="AGENT",
                        help=f"whose login (default: the agent RUN runs): {', '.join(AGENTS)}")
    parser.add_argument("--from-session", metavar="NAME",
                        help="the login of this session (sandbox-ai login --status --sessions) instead of the central "
                             "one")
    parser.add_argument("--setup-token", action="store_true",
                        help="claude: the setup token kept by sandbox-ai login claude --setup-token instead: a running "
                             "Claude Code takes it at its next request (its proxy puts it in; the sandbox gets a "
                             "placeholder), a stopped one at its next start")
    parser.add_argument("--name", metavar="LOGIN", type=launcher().login_name,
                        help="the named login LOGIN of its agent (sandbox-ai login AGENT --name LOGIN) instead of the "
                             "unnamed one; its later starts keep it (--login LOGIN)")
    parser.add_argument("--unshadow", action="store_true",
                        help="claude: only take out what wins over RUN's login file - CLAUDE_CODE_OAUTH_TOKEN, "
                             "ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN or a cloud provider's CLAUDE_CODE_USE_* in the "
                             "\"env\" of ~/.claude/settings.json or ~/.claude.json (all but the OAuth token also of "
                             "/work/.claude/settings*.json), an apiKeyHelper of ~/.claude/settings.json or "
                             "/work/.claude/settings*.json, exported by a shell rc file, or given to its new shells "
                             "(secrets give --env: revoked) - asked, or --yes; then its agent is started again (asked, "
                             "or --restart)")
    parser.add_argument("--yes", action="store_true", help="give it without asking")
    parser.add_argument("--restart", action="store_true",
                        help="start the agent again inside the sandbox when it does not read the login by itself "
                             "(sandbox-ai kits restart-agent RUN; its conversation continues)")
    parser.add_argument("--dry-run", action="store_true", help="show what would be given, give nothing")
    parser.add_argument("--expect", metavar="FINGERPRINT", help="give only the login with this fingerprint (the one "
                                                                "shown)")
    parser.add_argument("--json", action="store_true", help="as JSON, for programs")
    parser.add_argument("--host", metavar="HOST", help="on this host of sandbox-ai hosts (over SSH): its run, its "
                                                       "logins")
    return parser


def cli_give(argv, out=print, ask=None):
    """sandbox-ai login give RUN [AGENT] [--from-session NAME]: shown, asked (or --yes), given; then whether the
    agent takes it by itself or must be started again (asked, or --restart)."""
    a = give_parser().parse_args(argv)
    if a.expect is not None and not FINGERPRINT.fullmatch(a.expect):
        raise ValueError("--expect is the 8 hex characters of a login's fingerprint")
    if a.setup_token and (a.from_session or a.agent not in (None, "claude")):
        raise ValueError("--setup-token gives Claude Code's setup token: no --from-session, no other agent")
    if local_host(a.host) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}:[A-Za-z0-9][A-Za-z0-9._-]{0,127}", a.run):
        # (a start of a host of yours as HOST:NAME, as bridge, session and net take it: that host's - dead-end round
        # R25; before, "not a start's name: nas:web")
        host, name = a.run.split(":", 1)
        with contextlib.suppress(Exception):  # noqa: BLE001 - no hosts read: the name stays as it was given
            if host in inspect().module("hosts").load():
                a.host, a.run = host, name
    host = None if local_host(a.host) else a.host
    if a.name and a.from_session:
        raise ValueError("--name gives a named login, --from-session another session's: one of them")
    if a.name:
        launcher().use_login(a.name, AGENTS)
    words = [a.run, *([a.agent] if a.agent else []), *([f"--from-session={a.from_session}"] if a.from_session else []),
             *(["--setup-token"] if a.setup_token else []), *([f"--name={a.name}"] if a.name else [])]
    if a.unshadow:
        if a.from_session or a.setup_token or a.dry_run or a.expect:
            raise ValueError("--unshadow only takes out what wins over the login file: no --from-session, "
                             "--setup-token, --dry-run or --expect with it")
        return cli_unshadow(a, host, words, out, ask)

    def preview_of():
        return give_preview(a.run, a.agent, a.from_session, a.setup_token) if host is None else \
            remote(host, ["give", *words, "--dry-run", "--json"])
    try:
        shown = preview_of()
    except ValueError as exc:
        # (no central login to give, or one that is not usable: logged in right here - on that host -, asked once on
        # a terminal, then given; a stopped run: started again with it - dead-end round 9, slice 2)
        if a.json or not give_offered(exc, host, a.run, a.from_session):
            raise
        if "does not run (" in str(exc) or GIVE_LLM.search(str(exc)):  # (started again: it takes its login itself)
            return 0
        shown = preview_of()
    login = shown.get("login") if isinstance(shown.get("login"), dict) else {}
    run = shown.get("run") if isinstance(shown.get("run"), dict) else {}
    where = "" if host is None else f" on {one_line(host)}"
    if a.expect is not None and login.get("fingerprint") != a.expect:
        raise ValueError(f"the login changed since it was shown (fingerprint {one_line(login.get('fingerprint'))} now, "
                         f"not {a.expect}): look at it again")
    if a.dry_run or not a.json:
        if a.json:
            out(json.dumps(shown, indent=2))
        else:
            for line in give_lines(shown):
                out(line)
        if a.dry_run:
            return 0
    if shown.get("same"):
        out(json.dumps({"given": False, "agent": shown.get("agent"), "name": run.get("name"), "login": login,
                        "notes": ["it has this login already"]}, indent=2) if a.json else
            "Nothing to do: it has this login already.")
        return 0
    name = one_line(run.get("name") or a.run)
    shadows = [s for s in shown.get("shadows") or [] if isinstance(s, dict) and s.get("variable")]
    if shadows and not a.json and isinstance(login, dict) and isinstance(shown.get("current"), dict) \
            and shown["current"].get("fingerprint") == login.get("fingerprint"):
        # (its login file holds this login already: what wins over it is what is wrong - taken out, asked)
        return cli_unshadow(a, host, words, out, ask, shadows=shadows, said=True)
    if not a.yes:
        later = " at its next start" if shown.get("stopped") else " from now on"
        if not confirm(f"Give this login to {name}{where}? Its {shown.get('agent')} works as that account{later}.",
                       ask):
            out("Not given.")
            return 1
    restart = a.restart
    if not restart and not a.yes and not shown.get("reads_again") and shown.get("restart"):
        # Asked first, as `kits attach` asks: starting the agent again ends what it does now.
        restart = confirm(f"{shown.get('agent')} takes this login when it starts. Start it again inside {name} now "
                          "(its conversation continues; what it does right now ends)?", ask)
    expect = login.get("fingerprint")
    if host is None:
        try:
            result = give_login(a.run, a.agent, a.from_session, expect=expect, restart=restart, token=a.setup_token)
        except ValueError as exc:
            # (a sandbox that cannot take the token while it runs: started again with it, asked once on a terminal)
            if a.json or not getattr(exc, "restart", None) or inspect().module("fixes").next_offered(
                    f"start {name} again with the setup token", ["sandbox-ai", *exc.restart]) != 0:
                raise
            return 0
    else:
        result = remote(host, ["give", *words, "--yes", f"--expect={expect}", *(["--restart"] if restart else []),
                               "--json"], timeout=240)
    if a.json:
        out(json.dumps(result, indent=2))
        return 0
    shadows = [s for s in result.get("shadows") or [] if isinstance(s, dict) and s.get("variable")]
    if not result.get("given"):
        if shadows:  # (never "nothing to do" while a variable of its HOME wins over its login - session l4mp3)
            return cli_unshadow(a, host, words, out, ask, shadows=shadows, said=True)
        out("Nothing to do: " + "; ".join(one_line(note) for note in result.get("notes") or ["not given"]) + ".")
        return 0
    out(f"Gave {one_line(result.get('source'))} ({one_line(result.get('agent'))}, fingerprint {one_line(expect)}) to "
        f"{name}{where}" + ("; its agent was started again" if result.get("restarted") else "")
        + (" for its next start" if result.get("saved") else ""))
    for note in result.get("notes") or []:
        out(f"note: {one_line(note)}")
    if shadows:  # (given, but what its HOME sets still wins over it: taken out too, asked - or --yes)
        return cli_unshadow(a, host, words, out, ask, shadows=shadows, said=True)
    return 0


def cli_unshadow(a, host, words, out=print, ask=None, shadows=None, said=False):
    """`login give RUN --unshadow` (and what `login give` offers when its HOME sets a variable that wins over the
    login file): what wins named, asked (or --yes), taken out, its agent started again (asked, or --restart)."""
    name = one_line(a.run)
    where = "" if host is None else f" on {one_line(host)}"
    if host is None:
        found = give_target(a.run, a.agent)[0]
        running = found["state"] in GIVE_STATES
        if shadows is None:
            shadows = all_shadows(found, a.agent or found["agent"])
    else:
        seen = remote(host, ["give", *words, "--dry-run", "--json"])
        running = (seen.get("run") or {}).get("state") in GIVE_STATES
        shadows = seen.get("shadows") or [] if shadows is None else shadows
    shadows = [s for s in shadows if isinstance(s, dict) and s.get("variable")]
    if not shadows:
        out(json.dumps({"removed": [], "notes": ["nothing wins over its login file"]}, indent=2) if a.json else
            f"Nothing in {name}'s HOME wins over its login file.")
        return 0
    if not a.json and not said:  # (SAID: login give's preview named them already)
        for line in shadow_lines({"shadows": shadows}, name):
            out(line)
    files = ", ".join(dict.fromkeys(one_line(s["file"]) for s in shadows if not s.get("live")))
    live = [one_line(s["variable"]) for s in shadows if s.get("live")]
    named = ", ".join(dict.fromkeys(one_line(s["variable"]) for s in shadows if not s.get("live")))  # (a host's: R4)
    parts = ([f"{named} out of {files} (the rest of the file stays)"] if files else []) + \
        ([f"{', '.join(live)} back from its new shells ({LIVE_SHADOW})"] if live else [])
    if not a.yes and not confirm(f"Take {' and '.join(parts)} in {name}{where}?", ask):
        out("Not changed.")
        return 1
    restart = a.restart or (running and not a.yes and confirm(f"Start its agent again inside {name} now, so it uses its login "
                                                  "file (its conversation continues; what it does right now ends)?",
                                                  ask))
    if host is None:
        result = unshadow(a.run, a.agent, restart=restart)
    else:
        result = remote(host, ["give", a.run, *([a.agent] if a.agent else []), "--unshadow", "--yes",
                               *(["--restart"] if restart else []), "--json"], timeout=240)
    if a.json:
        out(json.dumps(result, indent=2))
        return 0
    changed = ", ".join(one_line(path) for path in result.get("changed") or []) or "nothing"
    out(f"Took it out of {changed} in {name}{where}" + ("; its agent was started again" if result.get("restarted")
                                                        else ""))
    for note in result.get("notes") or []:
        out(f"note: {one_line(note)}")
    return 0


# --- the command line (login.py's --status --sessions and --from-session) ---------------------------------------------

def remote(host, args, timeout=120):
    """The JSON `sandbox-ai login ARGS` prints on HOST (over SSH); ValueError with what it said."""
    hosts = inspect().module("hosts")
    # (an older sandbox-ai there: its update offered right here, then asked again - hosts.run_updated, r8 C8-4)
    status, out, err = hosts.run_updated(host, ["login", *args], timeout=timeout)
    if status != 0:
        text = one_line((err or out).strip()[-600:])
        if hosts.too_old_there(host, status, out, err):
            raise hosts.too_old_error(host, f"{one_line(host)}: the sandbox-ai there is older and cannot do this: "
                                            f"update it (sandbox-ai hosts update {one_line(host)})")
        raise ValueError(f"{one_line(host)}: {text.removeprefix('sandbox-ai login: ') or f'exit status {status}'}")
    try:
        data = json.loads(out)
    except (ValueError, RecursionError):
        raise ValueError(f"{one_line(host)}: sandbox-ai login printed no JSON") from None
    if not isinstance(data, dict):
        raise ValueError(f"{one_line(host)}: not what sandbox-ai login says")
    return data


def local_host(host):
    return host in (None, "", "local")


def cli_sessions(a, out=print):
    result = sessions() if local_host(a.host) else remote(a.host, ["--status", "--sessions", "--json"])
    if a.json:
        out(json.dumps(result, indent=2))
    else:
        for line in sessions_lines(result):
            out(line)
    return 0


def confirm(question, ask=None):
    """Whether the human says yes to QUESTION on the terminal (ASK: a function of the question, for tests)."""
    if ask is not None:
        return ask(question)
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        raise ValueError("there is no terminal to ask: add --yes")
    print(question + " [y/N] ", end="", file=sys.stderr, flush=True)
    return sys.stdin.readline().strip().lower() in ("y", "yes", "j", "ja")


def cli_import(a, out=print, ask=None):
    """sandbox-ai login AGENT --from-session NAME: shown, asked (or --yes), imported."""
    if a.expect is not None and not FINGERPRINT.fullmatch(a.expect):
        raise ValueError("--expect is the 8 hex characters of a login's fingerprint")
    host = None if local_host(a.host) else a.host
    name = a.from_session
    login_name = getattr(a, "name", None)  # (--name LOGIN: kept as that named login; use_login chose its store)
    named = [f"--name={login_name}"] if login_name else []
    called = f"the {a.agent} login {login_name}" if login_name else f"the central {a.agent} login"
    shown = preview(a.agent, name) if host is None else remote(host, [a.agent, "--from-session", name, *named,
                                                                      "--dry-run", "--json"])
    login = shown.get("login") if isinstance(shown.get("login"), dict) else {}
    if a.expect is not None and login.get("fingerprint") != a.expect:
        raise ValueError(f"the login of {one_line(name)} changed since it was shown (fingerprint "
                         f"{one_line(login.get('fingerprint'))} now, not {a.expect}): look at it again")
    if a.dry_run:
        if a.json:
            out(json.dumps(shown, indent=2))
        else:
            for line in preview_lines(shown):
                out(line)
        return 0
    if not a.json:
        for line in preview_lines(shown):
            out(line)
    if shown.get("same"):
        already = f"it is {imported_as(a.agent, login_name)} already"
        result = {"imported": False, "agent": a.agent, "session": name, "login": login, "replaced": None,
                  "notes": [already]}
        out(json.dumps(result, indent=2) if a.json else f"Nothing to do: {already}.")
        return 0
    if shown.get("needs_replace") and not a.replace:
        question = f"{called} is of another account, or its account cannot be told: replace it with this one"
        if a.json or a.yes or not (ask(question + "?") if ask is not None else
                                   inspect().module("fixes").choice_asked(question)):
            raise ValueError(f"{called} is of another account, or its account cannot be told: add --replace to "
                             "replace it")
        a.replace = True  # (asked, No first: the yes below is not asked again - dead-end round 9, slice 2)
        a.yes = True
    if not a.yes:
        where = "" if host is None else f" on {one_line(host)}"
        question = (f"Import this login as {called}{where}? " + (f"Starts with --login {login_name} use it."
                    if login_name else f"Every {a.agent} sandbox started from now on uses it."))
        if not confirm(question, ask):
            out("Not imported.")
            return 1
    expect = login.get("fingerprint")
    if host is None:
        result = import_login(a.agent, name, expect=expect, replace=a.replace)
    else:
        result = remote(host, [a.agent, "--from-session", name, *named, "--yes", f"--expect={expect}",
                               *(["--replace"] if a.replace else []), "--json"], timeout=180)
    if a.json:
        out(json.dumps(result, indent=2))
        return 0
    if not result.get("imported"):
        out("Nothing to do: " + "; ".join(one_line(note) for note in result.get("notes") or ["not imported"]) + ".")
        return 0
    where = "" if host is None else f" on {one_line(host)}"
    if login_name:
        out(f"Imported the {a.agent} login of {one_line(name)} as the login {login_name}{where} (fingerprint "
            f"{one_line(expect)}): starts with --login {login_name} use it")
    else:
        out(f"Imported the {a.agent} login of {one_line(name)} as the central login{where} (fingerprint "
            f"{one_line(expect)}): every {a.agent} sandbox started from now on uses it")
    for note in result.get("notes") or []:
        out(f"note: {one_line(note)}")
    return 0
