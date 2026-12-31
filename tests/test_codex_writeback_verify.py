"""A refreshed Codex login is taken back into the login store only when OpenAI signed it (review 0.2.80 B, user
2026-12-13): the agent writes its own auth.json, so with the stored account_id it could put another account's tokens into
the store for every later sandbox. The id_token (and an access token that is a JWT) is checked on the host against the
keys of the issuer's JWKS - here a local fake issuer and self-made RSA keys, never OpenAI's host.

The permanent regression tests."""
import importlib.util
import json
import os
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import codex_jwt_rig as rig  # noqa: E402
import home_guard  # noqa: E402

home_guard.ensure()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_codex_verify_tests", "sandbox/agent_sandbox.py")
sl = s.load_session_login_module()


@pytest.fixture
def issuer(monkeypatch, tmp_path):
    sl._redeemed.clear()  # (one redeem per refresh token and process: a test starts without the last one's)
    with rig.Issuer(monkeypatch, tmp_path) as found:
        yield found


def merge(stored, sandbox):
    said = []
    return s.merge_refreshed("codex", stored, sandbox, said.append), said


def test_a_refresh_signed_by_the_issuer_for_the_stored_account_is_taken(issuer):
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    merged, said = merge(stored, rig.login(issuer.tokens(refresh="r2", exp=2000), "t1"))
    # (the host redeemed r2: what is taken back is the issuer's answer, not the agent's tokens)
    assert said == [] and merged["tokens"]["refresh_token"] == "fresh-1-acct" and merged["last_refresh"] == "t1"
    assert merged["tokens"]["id_token"] != stored["tokens"]["id_token"] and len(issuer.redeemed) == 1


def test_tokens_of_another_account_with_the_stored_account_id_are_not(issuer):
    """The review's hole: the agent's own account, written under the stored account_id."""
    stored = rig.login(issuer.tokens(refresh="r1"))
    mine = issuer.tokens(account="attacker", refresh="evil", exp=2000)
    mine["account_id"] = "acct"  # what it claims
    merged, said = merge(stored, rig.login(mine))
    assert merged is None and len(said) == 1 and "another account" in said[0] and "kept the stored login" in said[0]
    unsigned = {"id_token": "a.b.c", "access_token": "x", "refresh_token": "evil", "account_id": "acct"}
    merged, said = merge(stored, rig.login(unsigned))
    assert merged is None and len(said) == 1 and "id_token is no JWT" in said[0]


def test_a_token_the_issuer_did_not_sign_is_not(issuer):
    stored = rig.login(issuer.tokens(refresh="r1"))
    forger = rig.Key(2)  # an attacker's own key, under the real key's name
    for forged in (issuer.token(key=forger, exp=2000),
                   rig.jwt(forger, issuer.claims(exp=2000), kid="no-such-key"),
                   rig.jwt(issuer.key, issuer.claims(exp=2000), alg="none", signature=b""),
                   rig.jwt(issuer.key, issuer.claims(exp=2000), alg="HS256", signature=b"x" * 32)):
        sandbox = issuer.tokens(refresh="r2", exp=2000)
        sandbox["id_token"] = forged
        merged, said = merge(stored, rig.login(sandbox))
        assert merged is None and len(said) == 1, forged
    sandbox = issuer.tokens(refresh="r2", exp=2000)  # a claim changed after it was signed
    head, body, signature = sandbox["id_token"].split(".")
    changed = json.loads(rig.base64.urlsafe_b64decode(body + "=="))
    changed[rig.AUTH]["chatgpt_account_id"] = "other"
    sandbox["id_token"] = f"{head}.{rig.b64(json.dumps(changed).encode())}.{signature}"
    merged, said = merge(stored, rig.login(sandbox))
    assert merged is None and "signature" in said[0]


def test_a_token_of_another_issuer_user_or_age_is_not(issuer):
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    cases = {"issued by": issuer.token(exp=2000, iss="https://evil.example"),
             "another user": issuer.token(exp=2000, user="user-2"),
             "another user (sub)": issuer.token(exp=2000, sub="auth0|2"),
             "older": issuer.token(exp=500)}
    for word, forged in cases.items():
        sandbox = issuer.tokens(refresh="r2", exp=2000)
        sandbox["id_token"] = forged
        merged, said = merge(stored, rig.login(sandbox))
        assert merged is None and len(said) == 1 and word.split(" (")[0] in said[0], (word, said)


def test_another_refresh_token_with_the_old_signed_tokens_is_not(issuer):
    """The agent keeps the stored (valid) id and access tokens and swaps in the refresh token of its own account."""
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    sandbox = json.loads(json.dumps(stored))
    sandbox["tokens"]["refresh_token"] = "evil"
    merged, said = merge(stored, sandbox)
    assert merged is None and "without a newer signed token" in said[0]
    sandbox["tokens"]["id_token"] = issuer.token(exp=900)  # an older valid one it had from an earlier run
    merged, said = merge(stored, sandbox)
    assert merged is None and "older" in said[0]


def test_an_opaque_access_token_is_taken_with_a_newer_id_token(issuer):
    stored = rig.login({**issuer.tokens(refresh="r1", exp=1000), "access_token": "opaque-1"})
    sandbox = rig.login({**issuer.tokens(refresh="r2", exp=2000), "access_token": "opaque-2"})
    merged, said = merge(stored, sandbox)
    assert said == [] and merged is not None  # (the answer's own access token is what is taken)


def test_the_issuers_keys_come_from_the_host_are_kept_and_asked_again_when_old(issuer, monkeypatch):
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    fresh = rig.login(issuer.tokens(refresh="r2", exp=2000))
    assert merge(stored, fresh)[0] is not None and issuer.hits == 1
    assert merge(stored, fresh)[0] is not None and issuer.hits == 1  # kept
    cache = sl.jwks_file()
    assert cache.parent == Path(os.environ["XDG_CACHE_HOME"]) / "sandbox-ai" and oct(cache.stat().st_mode & 0o777) == "0o600"
    data = json.loads(cache.read_text())
    data["fetched"] -= sl.JWKS_FRESH + 5  # too old to stand on its own
    cache.write_text(json.dumps(data))
    assert merge(stored, fresh)[0] is not None and issuer.hits == 2
    # the issuer cannot be reached: the older keys stand in for a week, then nothing does
    issuer.up = False
    data = json.loads(cache.read_text())
    data["fetched"] -= sl.JWKS_FRESH + 5
    cache.write_text(json.dumps(data))
    assert merge(stored, fresh)[0] is not None
    data["fetched"] -= sl.JWKS_STALE
    cache.write_text(json.dumps(data))
    merged, said = merge(stored, fresh)
    assert merged is None and len(said) == 1 and "could not be checked" in said[0] and "kept the stored login" in said[0]


def test_an_issuer_that_cannot_be_reached_keeps_the_stored_login_and_fails_nothing(issuer):
    issuer.up = False
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    merged, said = merge(stored, rig.login(issuer.tokens(refresh="r2", exp=2000)))
    assert merged is None and "HTTP 503" in said[0]


def test_the_keys_are_asked_over_https_at_openais_issuer_unless_a_test_says_otherwise(monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_CODEX_ISSUER", raising=False)
    assert sl.jwks_url() == "https://auth.openai.com/.well-known/jwks.json"
    with pytest.raises(OSError, match="https only"):
        sl.fetch_jwks("http://evil.example/jwks.json")
    with pytest.raises(OSError, match="https only"):
        sl.fetch_jwks("file:///etc/passwd")


def test_store_writeback_keeps_the_login_and_says_why(issuer, tmp_path):
    """Through the real write-back: the planted login never reaches the store, one line says so, nothing raises."""
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    store = tmp_path / "store"
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    (store / ".codex").mkdir(parents=True)
    (store / ".codex/auth.json").write_text(json.dumps(stored))
    (store / ".codex/auth.json").chmod(0o600)
    (home / ".codex/auth.json").write_text(json.dumps(stored))
    original = s.auth_store
    s.auth_store = lambda agent, name=None: store  # (named logins, 0.2.91: auth_store(agent, name))
    try:
        a = s.parse_args(["codex"])
        before = s.store_writeback_state(a, home)
        assert before is not None
        planted = issuer.tokens(account="attacker", refresh="evil", exp=2000)
        planted["account_id"] = "acct"
        (home / ".codex/auth.json").write_text(json.dumps(rig.login(planted)))
        message = s.store_writeback(home, a, before)
        assert message.startswith("the stored codex login was kept: ") and "another account" in message
        assert json.loads((store / ".codex/auth.json").read_text()) == stored
        (home / ".codex/auth.json").write_text(json.dumps(rig.login(issuer.tokens(refresh="r2", exp=2000), "t1")))
        assert "written back" in s.store_writeback(home, a, before)
        assert json.loads((store / ".codex/auth.json").read_text())["tokens"]["refresh_token"] == "fresh-1-acct"
    finally:
        s.auth_store = original


# --- the host redeems a changed refresh token (review 0.2.80 F, user 2026-12-13: "Redeem it on the host") ---------

def store_and_home(tmp_path, stored, monkeypatch):
    home, store = tmp_path / "home", tmp_path / "store"
    for folder in (home, store):
        (folder / ".codex").mkdir(parents=True)
        (folder / ".codex/auth.json").write_text(json.dumps(stored))
        (folder / ".codex/auth.json").chmod(0o600)
    monkeypatch.setattr(s, "auth_store", lambda agent, name=None: store)
    a = s.parse_args(["codex"])
    return home, store, a, s.store_writeback_state(a, home)


def test_the_host_redeems_the_refresh_token_once_and_the_sandbox_gets_the_fresh_tokens(issuer, tmp_path, monkeypatch):
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    home, store, a, before = store_and_home(tmp_path, stored, monkeypatch)
    refreshed = rig.login(issuer.tokens(refresh="r2", exp=2000), "t1")
    refreshed["extra"] = "the agent's own key"
    (home / ".codex/auth.json").write_text(json.dumps(refreshed))
    message = s.store_writeback(home, a, before)
    assert message == "refreshed codex login written back to sandbox-ai's login store"
    kept = json.loads((store / ".codex/auth.json").read_text())
    given = json.loads((home / ".codex/auth.json").read_text())
    assert kept["tokens"]["refresh_token"] == "fresh-1-acct" and kept["last_refresh"] == "t1"
    assert "extra" not in kept and kept["tokens"]["account_id"] == "acct"
    assert given["tokens"] == kept["tokens"] and given["extra"] == "the agent's own key"  # the sandbox's login keeps working
    # the host's one request: Codex's client id, the refresh grant, the agent's token in the body (never in a command line)
    assert issuer.redeemed == [{"client_id": rig.CLIENT_ID, "grant_type": "refresh_token", "refresh_token": "r2",
                                "scope": "openid profile email"}]
    assert oct((home / ".codex/auth.json").stat().st_mode & 0o777) == "0o600"


def test_another_accounts_refresh_token_behind_a_genuine_refresh_is_refused(issuer, tmp_path, monkeypatch):
    """Review F: the agent refreshes for real (a genuine signed id_token of the stored account), then swaps in the refresh
    token of ANOTHER account. Redeemed, it names the other account: the store keeps its login."""
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    home, store, a, before = store_and_home(tmp_path, stored, monkeypatch)
    genuine = issuer.tokens(refresh="r2", exp=2000)
    issuer.tokens(account="victim", refresh="victims-refresh", exp=1000)
    genuine["refresh_token"] = "victims-refresh"
    (home / ".codex/auth.json").write_text(json.dumps(rig.login(genuine, "t1")))
    message = s.store_writeback(home, a, before)
    assert message.startswith("the stored codex login was kept: ") and "another account" in message
    assert "victims-refresh" not in message and len(issuer.redeemed) == 1
    assert json.loads((store / ".codex/auth.json").read_text()) == stored


def test_the_same_user_check_covers_another_user_of_the_account_and_no_login_of_the_store_is_changed(issuer):
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    mine = issuer.tokens(refresh="r2", exp=2000)
    issuer.accounts["r2"] = ("acct", "user-2")  # the refresh token is of the same account but another user
    merged, said = merge(stored, rig.login(mine))
    assert merged is None and len(said) == 1 and "another user" in said[0]


def test_an_issuer_that_is_down_keeps_the_store_and_says_so(issuer, tmp_path, monkeypatch):
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    home, store, a, before = store_and_home(tmp_path, stored, monkeypatch)
    (home / ".codex/auth.json").write_text(json.dumps(rig.login(issuer.tokens(refresh="r2", exp=2000), "t1")))
    issuer.refresh_up = False
    message = s.store_writeback(home, a, before)
    assert message.startswith("the stored codex login was kept: ") and "could not be redeemed on the host" in message
    assert "r2" not in message
    assert json.loads((store / ".codex/auth.json").read_text()) == stored


def test_a_refresh_token_the_issuer_refuses_keeps_the_store(issuer):
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    sandbox = rig.login(issuer.tokens(refresh="r2", exp=2000))
    issuer.accounts.clear()  # (r2 is none the issuer knows: used up, revoked)
    merged, said = merge(stored, sandbox)
    assert merged is None and len(said) == 1 and "HTTP 400" in said[0] and "kept the stored login" in said[0]


def test_at_most_one_redeem_per_refresh_token(issuer):
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    sandbox = rig.login(issuer.tokens(refresh="r2", exp=2000))
    first, _ = merge(stored, sandbox)
    second, _ = merge(stored, sandbox)  # (a second write-back of the same refresh: the answer is kept, not asked again)
    assert first is not None and first == second and len(issuer.redeemed) == 1
    issuer.accounts.clear()
    other = rig.login(issuer.tokens(refresh="r3", exp=2500))
    issuer.accounts.pop("r3")
    merged, said = merge(stored, other)  # a refused one is not asked again either
    assert merged is None
    assert merge(stored, other)[0] is None and len(issuer.redeemed) == 2


def test_an_unchanged_refresh_token_is_not_redeemed(issuer):
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    sandbox = rig.login({**issuer.tokens(refresh="r1", exp=2000)})
    merged, said = merge(stored, sandbox)
    assert said == [] and merged["tokens"]["refresh_token"] == "r1" and issuer.redeemed == []


@pytest.mark.parametrize("flaw", ["no id_token", "another audience", "expired", "unsigned", "another issuer", "list audience ok"])
def test_the_answer_is_proven_before_anything_is_taken(issuer, monkeypatch, flaw):
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    sandbox = rig.login(issuer.tokens(refresh="r2", exp=2000))
    now = 4_000_000_000
    claims = {"no id_token": None, "another audience": issuer.claims(exp=now, aud="app_other"),
              "expired": issuer.claims(exp=1500), "unsigned": issuer.claims(exp=now),
              "another issuer": issuer.claims(exp=now, iss="https://evil.example"),
              "list audience ok": issuer.claims(exp=now, aud=["x", rig.CLIENT_ID])}[flaw]
    answer = {"access_token": issuer.token(exp=now), "refresh_token": "fresh"}
    if claims is not None:
        answer["id_token"] = rig.jwt(rig.Key(2) if flaw == "unsigned" else issuer.key, claims)
    monkeypatch.setattr(sl, "redeem_refresh_token", lambda token: answer)
    merged, said = merge(stored, sandbox)
    if flaw == "list audience ok":
        assert said == [] and merged["tokens"]["refresh_token"] == "fresh"
    else:
        assert merged is None and len(said) == 1 and "kept the stored login" in said[0], said


def test_the_token_endpoint_is_asked_over_https_only_without_redirects(monkeypatch):
    monkeypatch.setenv(sl.ISSUER_ENV, "http://evil.example")
    with pytest.raises(OSError, match="https only"):
        sl.redeem_refresh_token("r")
    assert sl.TOKEN_PATH == "/oauth/token" and sl.CODEX_CLIENT_ID == "app_EMoamEEZ73f0CkXaXp7hrann"
    monkeypatch.delenv(sl.ISSUER_ENV)
    assert sl.codex_issuer() + sl.TOKEN_PATH == "https://auth.openai.com/oauth/token"


def test_sandbox_with_tokens_gives_back_only_what_was_redeemed(issuer):
    stored = rig.login(issuer.tokens(refresh="r1", exp=1000))
    sandbox = rig.login(issuer.tokens(refresh="r2", exp=2000), "t1")
    merged, _ = merge(stored, sandbox)
    given = json.loads(s.sandbox_with_tokens("codex", merged, sandbox))
    assert given["tokens"] == merged["tokens"] and given["last_refresh"] == "t1"
    assert s.sandbox_with_tokens("codex", merged, {**sandbox, "tokens": merged["tokens"]}) is None  # nothing to give
    assert s.sandbox_with_tokens("opencode", merged, sandbox) is None and s.sandbox_with_tokens("codex", merged, "x") is None
