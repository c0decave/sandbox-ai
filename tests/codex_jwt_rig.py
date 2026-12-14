"""Test rig for the signature check of a refreshed Codex login (session_login.codex_refresh_problem): self-made RSA keys
(pure Python, no library), RS256 tokens, and a local fake JWKS server standing in for the issuer - no real OpenAI host.

    with Issuer(monkeypatch) as issuer:           # issuer.key signs, the server publishes it, the launcher trusts it
        tokens = issuer.tokens(account="acct", refresh="r2", exp=2000)
"""
import base64
import hashlib
import http.server
import json
import random
import threading
import time

SHA256_INFO = bytes.fromhex("3031300d060960864801650304020105000420")
AUTH = "https://api.openai.com/auth"
CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"   # Codex's own client id (openai/codex, login/src/auth/manager.rs)
_SMALL = [p for p in range(3, 2000, 2) if all(p % q for q in range(3, int(p ** 0.5) + 1, 2))]


def probable_prime(number, rng):
    if any(number % p == 0 for p in _SMALL):
        return number in _SMALL
    odd, shifts = number - 1, 0
    while odd % 2 == 0:
        odd //= 2
        shifts += 1
    for _ in range(12):
        x = pow(rng.randrange(2, number - 1), odd, number)
        if x in (1, number - 1):
            continue
        for _ in range(shifts - 1):
            x = pow(x, 2, number)
            if x == number - 1:
                break
        else:
            return False
    return True


def prime(bits, rng):
    while True:
        candidate = rng.getrandbits(bits) | (1 << (bits - 1)) | (1 << (bits - 2)) | 1
        if probable_prime(candidate, rng):
            return candidate


class Key:
    """An RSA key of 2048 bits made from SEED (the same seed, the same key)."""
    cache = {}

    def __new__(cls, seed):
        if seed not in cls.cache:
            rng = random.Random(seed)
            while True:
                p, q = prime(1024, rng), prime(1024, rng)
                phi = (p - 1) * (q - 1)
                if p != q and (p * q).bit_length() == 2048 and phi % 65537:
                    break
            self = object.__new__(cls)
            self.n, self.e, self.d, self.kid = p * q, 65537, pow(65537, -1, phi), f"key-{seed}"
            cls.cache[seed] = self
        return cls.cache[seed]

    def sign(self, message):
        size = (self.n.bit_length() + 7) // 8
        info = SHA256_INFO + hashlib.sha256(message).digest()
        block = b"\x00\x01" + b"\xff" * (size - len(info) - 3) + b"\x00" + info
        return pow(int.from_bytes(block, "big"), self.d, self.n).to_bytes(size, "big")

    def jwk(self):
        def number(value):
            return b64(value.to_bytes((value.bit_length() + 7) // 8, "big"))
        return {"kty": "RSA", "kid": self.kid, "use": "sig", "alg": "RS256", "n": number(self.n), "e": number(self.e)}


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def jwt(key, claims, kid=None, alg="RS256", signature=None):
    head = b64(json.dumps({"alg": alg, "typ": "JWT", "kid": kid or key.kid}).encode())
    body = b64(json.dumps(claims).encode())
    signed = key.sign(f"{head}.{body}".encode()) if signature is None else signature
    return f"{head}.{body}.{b64(signed)}"


class Issuer:
    """A fake issuer on 127.0.0.1 publishing KEY's public half; the launcher is pointed at it (SANDBOX_AI_CODEX_ISSUER) and
    its cache of keys at a folder of the test."""

    def __init__(self, monkeypatch, tmp_path, seed=1):
        self.key, self.hits, self.up, self.monkeypatch, self.tmp_path = Key(seed), 0, True, monkeypatch, tmp_path
        self.extra = []
        self.refresh_up = True       # False: the token endpoint answers 503
        self.accounts = {}           # refresh token -> (account, user): who it belongs to (single use, like OpenAI's)
        self.redeemed = []           # the JSON bodies the token endpoint was asked
        self.lifetime = 3600
        issuer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                issuer.hits += 1
                if not issuer.up or self.path != "/.well-known/jwks.json":
                    self.send_response(503 if not issuer.up else 404)
                    self.end_headers()
                    return
                body = json.dumps({"keys": [issuer.key.jwk(), *issuer.extra]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
                except ValueError:
                    body = {}
                issuer.redeemed.append(body)
                if self.path != "/oauth/token" or not issuer.refresh_up:
                    return self.reply(503 if not issuer.refresh_up else 404, {})
                owner = issuer.accounts.pop(body.get("refresh_token"), None) \
                    if body.get("grant_type") == "refresh_token" and body.get("client_id") == CLIENT_ID else None
                if owner is None:
                    return self.reply(400, {"error": "invalid_grant"})
                account, user = owner
                exp = int(time.time()) + issuer.lifetime
                fresh = f"fresh-{len(issuer.redeemed)}-{account}"
                issuer.accounts[fresh] = owner
                self.reply(200, {"id_token": issuer.token(account=account, user=user, exp=exp, aud=CLIENT_ID),
                                 "access_token": issuer.token(account=account, user=user, exp=exp),
                                 "refresh_token": fresh})

            def reply(self, status, document):
                body = json.dumps(document).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        monkeypatch.setenv("SANDBOX_AI_CODEX_ISSUER", self.url)
        monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()

    def claims(self, account="acct", user="user-1", sub="auth0|1", exp=2000, iss=None, aud=CLIENT_ID):
        return {"iss": iss or self.url, "sub": sub, "aud": aud, "exp": exp, "iat": exp - 3600,
                AUTH: {"chatgpt_account_id": account, "chatgpt_user_id": user}}

    def token(self, key=None, **more):
        return jwt(key or self.key, self.claims(**more))

    def tokens(self, account="acct", refresh="r1", exp=1000, key=None, **more):
        """A Codex login's "tokens" as the issuer signed them. Their refresh token belongs to ACCOUNT at the token
        endpoint (redeemable once)."""
        self.accounts[refresh] = (account, more.get("user", "user-1"))
        return {"id_token": self.token(key, account=account, exp=exp, **more),
                "access_token": self.token(key, account=account, exp=exp, **more),
                "refresh_token": refresh, "account_id": account}


def login(tokens, refreshed="t0"):
    return {"OPENAI_API_KEY": None, "last_refresh": refreshed, "tokens": tokens}
