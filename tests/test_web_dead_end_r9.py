"""The web interface and the dead ends of round 9 (slice 6, exhaustive over sandbox/webui_*.py and sandbox/web/*.js):
a login without TOTP gets one from the page itself (the page named `web user reset NAME` on the server), `web serve`
on an address in use or not its own asks for a free port and goes on, a users.json readable by others is made
private after one question, a login without TOTP is offered one at the service's start; the page offers what its
refusals named (a VPN profile gone, a host gone, a project not known: for this run), the Kits page installs the
plugins it names, an uninstall that left no sandbox-ai offers Install right there, a refused install or update shows
its fix. Through the service's real routes and the page's own JS; a scan per pattern so that a new site fails."""
import errno
import json
from pathlib import Path
import re
import shutil
import socket

import pytest

from test_web import FAKE_DOM, FAST, HEADERS, add_user, code, cookie_of, home, login, run_driver, service, w  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
APP = (ROOT / "sandbox" / "web" / "app.js").read_text()
WEB_PY = {path.name: path.read_text() for path in sorted((ROOT / "sandbox").glob("webui_0*.py"))}
PASSWORD = "correct horse battery"


def no_totp_user(name="bob"):
    with w.users_locked() as users:
        users[name] = {"password": w.hash_password(PASSWORD, **FAST), "totp": None, "totp_counter": None}


def session_of(svc, user="bob", password=PASSWORD, code_=""):
    status, headers, body = svc.handle("POST", "/api/login", HEADERS, json.dumps(
        {"user": user, "password": password, "code": code_}).encode(), "192.0.2.1")
    assert status == 200, body
    body = json.loads(body)
    ok = {**HEADERS, "Cookie": cookie_of(dict(headers)), "X-CSRF-Token": body["csrf"]}

    def call(method, path, data=None):
        status, out_headers, out = svc.handle(method, path, ok, json.dumps(data).encode() if data is not None
                                              else b"", "192.0.2.1")
        return status, json.loads(out), dict(out_headers)
    return call, body


# --- a login without TOTP: its TOTP app added from the page ----------------------------------------------------------

def test_a_login_without_totp_adds_its_totp_app_in_the_page(home):
    no_totp_user()
    svc = service()
    call, body = session_of(svc)
    assert body["second_factor"] is False
    status, out, _ = call("POST", "/api/me/totp", {"password": "not the password!"})
    assert status == 403 and out.get("code") == "login-wrong", out
    status, out, _ = call("POST", "/api/me/totp", {"password": PASSWORD})
    assert status == 200 and out["uri"].startswith("otpauth://totp/sandbox-ai%3Abob?secret=") and out["secret"], out
    secret = out["secret"]
    assert w.load_users()["bob"]["totp"] is None, "nothing is saved before the app's code matched"
    status, out, _ = call("POST", "/api/me/totp", {"password": PASSWORD, "code": "000000" if code(secret) != "000000"
                                                   else "111111"})
    assert status == 400 and out.get("code") == "login-wrong", out
    status, out, headers = call("POST", "/api/me/totp", {"password": PASSWORD, "code": code(secret)})
    assert status == 200 and out == {"done": True}, out
    assert "Max-Age=0" in headers.get("Set-Cookie", ""), "this session ends: the login is another one now"
    record = w.load_users()["bob"]
    assert record["totp"] == secret and w.check_password(PASSWORD, record["password"]), "the password stays"
    assert call("GET", "/api/me")[0] == 401
    status, _, body = login(svc, secret, user="bob", offset=1)  # (the code just given counts once)
    assert status == 200 and body["second_factor"] is True
    events = [json.loads(line)["event"] for line in (w.state_dir() / "audit.jsonl").read_text().splitlines()]
    assert "user-totp-added" in events
    assert secret not in (w.state_dir() / "audit.jsonl").read_text()


def test_a_login_with_totp_is_not_given_another_one(home):
    secret = add_user("alice")
    svc = service()
    call, _ = session_of(svc, "alice", code_=code(secret))
    status, out, _ = call("POST", "/api/me/totp", {"password": PASSWORD})
    assert status == 409 and out.get("code") == "totp-there" and out.get("params") == {"user": "alice"}, out
    assert w.load_users()["alice"]["totp"] == secret


def test_adding_totp_without_its_secret_shown_first_is_refused(home):
    no_totp_user()
    call, _ = session_of(service())
    status, out, _ = call("POST", "/api/me/totp", {"password": PASSWORD, "code": "123456"})
    assert status == 409 and "again" in out["error"] and out.get("code") == "totp-secret-gone", out


def test_wrong_passwords_for_the_totp_app_are_throttled(home):
    no_totp_user()
    call, _ = session_of(service())
    statuses = [call("POST", "/api/me/totp", {"password": f"wrong password {n}"})[0] for n in range(7)]
    assert statuses[-1] == 429, statuses


@NODE
def test_the_login_toast_offers_the_totp_app_in_place(tmp_path):
    source = FAKE_DOM + r"""
(async () => {
  const result = {};
  let added = false;
  answer = (method, path, body) => {
    if (path === "/api/login") return { user: "bob", csrf: "c", second_factor: false };
    if (path === "/api/me") return added ? { __status: 401 } : { user: "bob", csrf: "c", terminals: false };
    if (path === "/api/me/totp") { const b = JSON.parse(body); if (!b.code) return { uri: "otpauth://totp/sandbox-ai%3Abob?secret=ABC", secret: "ABC" }; added = true; return { done: true }; }
    if (path === "/api/hosts") return [{ name: "local", kind: "local" }];
    return [];
  };
  const form = vm.runInContext("loginView(null)", context);
  app.append(form);
  form.all().find(n => n.id === "user").value = "bob";
  form.all().find(n => n.id === "password").value = "correct horse battery";
  form.fire("submit"); await settle();
  result.toast = toasts().join("|");
  const offer = body.all().find(n => n.tagName === "button" && n.textContent === "Add a TOTP app…");
  result.offer = Boolean(offer);
  if (offer) {
    offer.fire("click"); await settle();
    const card = document.getElementById("totp-card");
    result.card = Boolean(card);
    card.all().find(n => n.id === "totp-password").value = "correct horse battery";
    button(card, "Show its secret").fire("click"); await settle();
    result.shown = card.textContent.includes("otpauth://totp/sandbox-ai%3Abob?secret=ABC");
    card.all().find(n => n.id === "totp-code").value = "123456";
    button(card, "Add it").fire("click"); await settle();
    result.sent = calls.filter(c => c.path === "/api/me/totp").map(c => JSON.parse(c.body));
    result.after = app.textContent;
  }
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""
    result = run_driver(tmp_path, source, "totp-offer")
    assert "web user reset" not in result["toast"], result["toast"]
    assert result["offer"] and result["card"] and result["shown"], result
    assert result["sent"][-1] == {"password": "correct horse battery", "code": "123456"}, result["sent"]
    assert "Log in" in result["after"], "the login again, with its code"


@NODE
def test_the_totp_cards_refusals_offer_their_fix_in_place(tmp_path):
    """The secret shown is not kept any more: Show its secret again, in the notice, shows a new one; a login that has
    a TOTP app already: the card goes, said in a toast (0.2.89 green run: both were refusals without a code)."""
    source = FAKE_DOM + r"""
(async () => {
  const result = {};
  let shown = 0, there = false;
  answer = (method, path, body) => {
    if (path !== "/api/me/totp") return [];
    if (there) return { __status: 409, __code: "totp-there", __params: { user: "bob" }, __error: "bob has a TOTP app already" };
    const b = JSON.parse(body);
    if (!b.code) { shown++; return { uri: `otpauth://totp/sandbox-ai%3Abob?secret=S${shown}`, secret: `S${shown}` }; }
    return { __status: 409, __code: "totp-secret-gone", __error: "the secret shown is not kept any more: show it again" };
  };
  const main = document.createElement("div");
  app.append(main);
  let card = vm.runInContext("totpCard", context)(main);
  card.all().find(n => n.id === "totp-password").value = "correct horse battery";
  button(card, "Show its secret").fire("click"); await settle();
  card.all().find(n => n.id === "totp-code").value = "123456";
  button(card, "Add it").fire("click"); await settle();
  result.gone = card.textContent.includes("not kept any more") && !card.textContent.includes("secret=S1");
  button(card, "Show its secret again").fire("click"); await settle();
  result.again = [shown, card.textContent.includes("secret=S2")];
  there = true;
  card = vm.runInContext("totpCard", context)(main);
  card.all().find(n => n.id === "totp-password").value = "correct horse battery";
  button(card, "Show its secret").fire("click"); await settle();
  result.closed = !document.getElementById("totp-card");
  result.toast = toasts().join("|");
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""
    result = run_driver(tmp_path, source, "totp-refusals")
    assert result["gone"] and result["again"] == [2, True], result
    assert result["closed"] and "bob has a TOTP app already: log in with its code." in result["toast"], result


# --- web serve: an address in use, a users.json readable by others, a login without TOTP ------------------------------

def test_serve_on_an_address_in_use_asks_for_a_free_port_and_goes_on(home, monkeypatch):
    add_user()
    taken = socket.socket()
    taken.bind(("127.0.0.1", 0))
    taken.listen()
    port = taken.getsockname()[1]
    served, asked = [], []

    def fake_serve(listen, *rest, **_):
        served.append(listen)
        if len(served) == 1:
            raise OSError(errno.EADDRINUSE, "Address already in use")
    monkeypatch.setattr(w, "serve", fake_serve)
    monkeypatch.setattr(w, "typing_possible", lambda: True)
    monkeypatch.setattr(w.module("fixes"), "answer", lambda question, read=None: asked.append(question) or "y")
    try:
        assert w.cli(["serve", "--listen", f"127.0.0.1:{port}"], out=lambda *_: None) == 0
    finally:
        taken.close()
    assert served[0] == f"127.0.0.1:{port}" and len(served) == 2, served
    other = int(served[1].rsplit(":", 1)[1])
    assert other != port and other > port, served
    assert asked and f"127.0.0.1:{other}" in asked[0], asked


def test_serve_on_an_address_in_use_without_a_terminal_says_so(home, monkeypatch, capsys):
    add_user()

    def fake_serve(*_, **__):
        raise OSError(errno.EADDRINUSE, "Address already in use")
    monkeypatch.setattr(w, "serve", fake_serve)
    monkeypatch.setattr(w, "typing_possible", lambda: False)
    assert w.main(["serve", "--listen", "127.0.0.1:8443"]) == 1
    assert "is in use" in capsys.readouterr().err


def test_a_users_file_readable_by_others_is_made_private_after_one_question(home, monkeypatch):
    add_user()
    w.users_file().chmod(0o644)
    asked, said = [], []
    monkeypatch.setattr(w, "typing_possible", lambda: True)
    monkeypatch.setattr(w.module("fixes"), "answer", lambda question, read=None: asked.append(question) or "")
    assert w.cli(["user", "list"], out=said.append) == 0
    assert asked and "readable by others" in asked[0], asked
    assert w.users_file().stat().st_mode & 0o777 == 0o600
    assert any(line.startswith("admin  since ") for line in said), said


def test_a_users_file_readable_by_others_stays_refused_without_a_terminal(home, monkeypatch):
    add_user()
    w.users_file().chmod(0o644)
    monkeypatch.setattr(w, "typing_possible", lambda: False)
    with pytest.raises(ValueError, match="readable by others"):
        w.cli(["user", "list"], out=lambda *_: None)
    assert w.users_file().stat().st_mode & 0o777 == 0o644


def test_a_users_file_writable_by_others_is_never_made_private_by_itself(home, monkeypatch):
    """(a file others could write may hold a login they planted: that is the human's to look at)"""
    add_user()
    w.users_file().chmod(0o666)
    monkeypatch.setattr(w, "typing_possible", lambda: True)
    monkeypatch.setattr(w.module("fixes"), "answer", lambda question, read=None: "y")
    with pytest.raises(ValueError, match="readable by others"):
        w.cli(["user", "list"], out=lambda *_: None)
    assert w.users_file().stat().st_mode & 0o777 == 0o666


def test_serve_offers_a_login_without_totp_its_app_once(home, monkeypatch):
    no_totp_user()
    served, asked, said = [], [], []
    monkeypatch.setattr(w, "serve", lambda *args, **_: served.append(args))
    monkeypatch.setattr(w, "typing_possible", lambda: True)
    monkeypatch.setattr(w.module("fixes"), "answer", lambda question, read=None: asked.append(question) or "y")
    secrets = []
    real = w.new_totp_secret
    monkeypatch.setattr(w, "new_totp_secret", lambda: secrets.append(real()) or secrets[-1])
    monkeypatch.setattr("builtins.input", lambda prompt="": code(secrets[-1]))
    assert w.cli(["serve"], out=said.append) == 0
    assert served and asked and "bob" in asked[0] and "[y/N]" in asked[0], asked
    record = w.load_users()["bob"]
    assert record["totp"] == secrets[-1] and w.check_password(PASSWORD, record["password"]), "the password stays"


def test_serve_without_a_terminal_only_warns_about_a_login_without_totp(home, monkeypatch):
    no_totp_user()
    monkeypatch.setattr(w, "serve", lambda *args, **_: None)
    monkeypatch.setattr(w, "typing_possible", lambda: False)
    assert w.cli(["serve"], out=lambda *_: None) == 0
    assert w.load_users()["bob"]["totp"] is None
    assert not any("sandbox-ai web user reset" in line for line in w.no_totp_warnings(w.load_users(), "0.0.0.0:8443"))


# --- the page's refusals offer what they name -------------------------------------------------------------------------

def test_a_team_start_with_a_vpn_profile_gone_names_no_command(home):
    with pytest.raises(w.Refused) as refused:
        w.team_vpn_args("local", ["claude"], {"vpn": "gone"}, runner=lambda *a, **k: (0, "[]", ""))
    assert refused.value.code == "no-vpn-profile" and "sandbox-ai vpn list" not in str(refused.value)


def offer_driver(code_, params, path_answers="return [];"):
    return FAKE_DOM + r"""
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "local"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@192.0.2.10" }];', context);
  answer = (method, path, body) => { __ANSWERS__ };
  const e = vm.runInContext(`new ApiError(409, "", null, "__CODE__", __PARAMS__)`, context);
  context.__e = e;
  const box = vm.runInContext("errorNotice(__e)", context);
  main.append(box);
  const buttons = box.all().filter(n => n.tagName === "button").map(n => n.textContent);
  vm.runInContext("show = (page) => { globalThis.__page = page; }", context);
  const first = box.all().find(n => n.tagName === "button");
  if (first) { first.fire("click"); await settle(); }
  console.log(JSON.stringify({ buttons, text: box.textContent, page: vm.runInContext("globalThis.__page || null", context), host: vm.runInContext("state.host", context), prefill: vm.runInContext("state.vpnName || null", context) }));
})().catch(e => { console.error(e.stack); process.exit(1); });
""".replace("__CODE__", code_).replace("__PARAMS__", json.dumps(params)).replace("__ANSWERS__", path_answers)


@NODE
def test_a_vpn_profile_gone_offers_to_add_it_on_its_host(tmp_path):
    result = run_driver(tmp_path, offer_driver("no-vpn-profile", {"host": "ct1", "profile": "home"}), "vpn-offer")
    assert result["buttons"] == ["Add the VPN profile home on ct1…"], result
    assert result["page"] == "vpn" and result["host"] == "ct1" and result["prefill"] == "home", result


@NODE
def test_a_host_gone_offers_the_hosts_page(tmp_path):
    result = run_driver(tmp_path, offer_driver("no-host", {"host": "ct9"}), "no-host-offer")
    assert result["buttons"] == ["Open Hosts"] and result["page"] == "hosts", result


@NODE
def test_a_project_not_known_allows_for_this_run_in_place(tmp_path):
    source = FAKE_DOM + r"""
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "local"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@192.0.2.10" }];', context);
  answer = (method, path, body) => {
    if (path.endsWith("/keep")) return { __status: 409, __error: "the project of web is not known on ct1: allow it for this run", __code: "project-unknown", __params: { run: "web", host: "ct1" } };
    if (path === "/api/hosts/ct1/approvals/q1") return { output: "allowed" };
    return [];
  };
  const cell = vm.runInContext('guardKeepButton({ id: "q1", run: "web", host: "ct1", state: "open" }, "sandbox-ai packages allow pypi:requests")', context);
  main.append(cell);
  button(cell, "Allow in every run of this project").fire("click"); await settle();
  button(cell, "Yes, allow it").fire("click"); await settle();
  const offer = body.all().find(n => n.tagName === "button" && n.textContent === "Allow for this run");
  const result = { offer: Boolean(offer), toast: toasts().join("|") };
  if (offer) { offer.fire("click"); await settle(); }
  result.sent = calls.filter(c => c.path === "/api/hosts/ct1/approvals/q1").map(c => JSON.parse(c.body));
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""
    result = run_driver(tmp_path, source, "project-unknown")
    assert result["offer"], result["toast"]
    assert result["sent"] and result["sent"][-1]["decision"] == "allow" and result["sent"][-1]["scope"] == "run", result


def test_the_kits_page_installs_the_plugins_it_names():
    body = APP[APP.index("Use a kit with {option} (Options of a new start)"):]
    body = body[:body.index("Open Logins")]
    assert "{command} on that host" not in body, "a command named for the human"
    assert 'kind: "plugins"' in body and "Install the kits' plugins" in body, body


def test_an_uninstall_that_left_nothing_offers_install_in_place():
    body = APP[APP.index("function uninstallCard("):]
    body = body[:body.index("\n}\n")]
    assert "install it again: Install…" not in body
    assert "installCard(" in body, "Install… right where it says nothing is left"


def test_an_answer_the_page_cannot_read_from_a_host_offers_its_update():
    body = APP[APP.index("function olderFailed("):]
    body = body[:body.index("\n}\n")]
    assert '"answer-unreadable"' in body, body


# --- refusals shown as bare text where their fix was not offered (step 2 of the round) ------------------------------

@NODE
def test_an_install_refused_with_a_changed_host_key_offers_the_look_at_it(tmp_path):
    source = FAKE_DOM + r"""
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "local"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@192.0.2.10" }];', context);
  answer = (method, path) => {
    if (path === "/api/hosts/ct1/install") return { __status: 409, __error: "the SSH host key of ct1 changed", __code: "host-key-changed", __params: { host: "ct1" } };
    return [];
  };
  const status = new Node("div"); main.append(status);
  context.__status = status;
  await vm.runInContext('runInstall({ name: "ct1", ssh: "root@192.0.2.10" }, { source: "here" }, __status, null, null)', context); await settle();
  const buttons = status.all().filter(n => n.tagName === "button").map(n => n.textContent);
  console.log(JSON.stringify({ buttons, text: status.textContent }));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""
    result = run_driver(tmp_path, source, "install-key")
    assert "Look at the new key…" in result["buttons"], result


def test_no_refusal_is_shown_without_its_fix():
    """(a refusal is errorNotice'd or failed()'d: its words AND its fix - never e.message or errorText alone)"""
    assert not re.findall(r'notice\(`\$\{[a-z.]+\}: \$\{e\.message\}`', APP)
    assert not re.findall(r'toast\("error"[^;\n]*errorText\(e\)\)', APP)
    assert not re.findall(r'notice\(t\("\{host\}: not installed: \{error\}", \{ host: name, error: e\.message \}\)', APP)


# --- scans: no new site names a command for the human --------------------------------------------------------------

# The page's texts that name a sandbox-ai command (or {command}) for the human to do: none but these.
POINTER = re.compile(r"(?:on the server|lists? what|\(see \{command\}|installed with \{command\}|install it again|"
                     r"Add one on the server|see: sandbox-ai|see sandbox-ai|with: sandbox-ai|in a terminal there with "
                     r"sandbox-ai)")
PAGE_POINTERS_OK = {
    # (the login page: nobody is logged in, a login can only be made where the service runs - web serve asks for it)
    "A login is made on the server: {command}",
    # (said with the button that fetches it: vendorButton)
    "Terminals need xterm.js on the server.",
}


def page_texts():
    return re.findall(r'\bt\("((?:[^"\\]|\\.)*)"', APP) + re.findall(r'\bN_\("((?:[^"\\]|\\.)*)"', APP)


def test_no_text_of_the_page_points_at_a_command_to_type():
    found = sorted({text for text in page_texts() if POINTER.search(text)} - PAGE_POINTERS_OK)
    assert not found, found


SERVICE_POINTER = re.compile(r"(?:see:? sandbox-ai|; see: |gives a login TOTP|remove it in a terminal there)")


def test_no_refusal_of_the_service_points_at_a_command_to_type():
    """(left: the routes the page never sends for this machine - Install, Uninstall, from-here are not offered for it -
    say what to do there in words a script reads; none of them is a "see ...")"""
    found = sorted({(name, line.strip()) for name, text in WEB_PY.items() for line in text.splitlines()
                    if SERVICE_POINTER.search(line) and not line.lstrip().startswith("#")})
    assert not found, found


def test_every_error_text_that_names_a_way_out_has_its_offer():
    """ERROR_TEXTS whose words name another step (add it, allow it for this run, on the page): a button for that
    code (fixOffer's, or one of the flows that meet it)."""
    texts = dict(re.findall(r'^  "([a-z-]+)": N_\("((?:[^"\\]|\\.)*)"\)', APP, re.M))
    named = {key for key, text in texts.items() if re.search(r"add it|allow it for|on the page", text)}
    offer = APP[APP.index("function fixOffer("):]
    offer = offer[:offer.index("\n}\n")]
    handled = set(re.findall(r'e\.code (?:===|!==) "([a-z-]+)"', APP))
    missing = sorted(key for key in named if key not in handled)
    assert not missing and "vpnOffer" in offer and "noHostOffer" in offer, missing
