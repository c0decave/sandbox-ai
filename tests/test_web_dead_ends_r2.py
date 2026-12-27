"""No dead ends in the web interface (dead-end audit round 2, 0.2.87; user: "Wir wollen immer direkt aus der App eine
Lösung haben! Keine Sackgassen mehr."): what the service refuses carries a code the page has a fix for, the fix is
offered where the refusal is shown, and what was asked for runs again by itself afterwards.

- W1: a host whose key changed or that refuses the key: the key reviewed and trusted, the key login set up, from
  the notice, the toast and the Hosts row (never "Install…" there).
- W10: every refusal knows what to do again (the action it came from, else the request itself)."""
import json
import shutil
import types

import pytest

from test_web import FAKE_DOM, home, logged_in, run_driver  # noqa: F401 - the fixtures
import test_web as tw

w = tw.w
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
CHANGED = ("@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@\r\n@    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @\r\n"
           "The fingerprint for the ED25519 key sent by the remote host is\nSHA256:abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG.\r\n"
           "Offending ED25519 key in /home/u/.ssh/known_hosts:3\r\n  remove with:\r\n  ssh-keygen -f x -R ct1\r\n"
           "Host key verification failed.\r\n")
REFUSED = "admin@192.0.2.10: Permission denied (publickey,password).\r\n"


def add_host(name="ct1"):
    hosts = w.module("hosts")
    hosts.save({name: hosts.check(name, {"ssh": "admin@192.0.2.10"})})
    return hosts


# --- W1: what ssh refused has a code, short words and its fix --------------------------------------------------

@pytest.mark.parametrize("status, err, code", [(255, CHANGED, "host-key-changed"), (255, REFUSED, "key-refused"),
                                                (127, "sh: 1: exec: sandbox-ai: not found\n", "not-installed"),
                                                (255, "ssh: connect to host 192.0.2.10 port 22: No route to host\n",
                                                 "host-unreachable")])
def test_a_failed_command_of_a_host_says_what_ssh_refused(logged_in, status, err, code):
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (status, "", err)
    got, said = logged_in("GET", "/api/hosts/ct1/llm")
    assert got == 502 and said["code"] == code and said["params"]["host"] == "ct1", said
    assert "ssh-keygen" not in said["error"] and "@@@" not in said["error"] and "\\x0d" not in said["error"], said


def test_this_machine_is_never_an_ssh_problem(logged_in):
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (255, "", REFUSED)
    got, said = logged_in("GET", "/api/hosts/local/llm")
    assert said["code"] == "command-failed", said


def test_a_hosts_test_names_the_problem_in_short_words(logged_in):
    add_host()
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (255, "", CHANGED)
    got, said = logged_in("POST", "/api/hosts/ct1/test", {})
    assert got == 200 and said["problem"] == "host-key-changed" and "authorized_keys" not in said["error"], said
    assert "the SSH host key of ct1 changed" in said["error"]
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (255, "", REFUSED)
    got, said = logged_in("POST", "/api/hosts/ct1/test", {})
    assert said["problem"] == "key-refused", said


def test_the_changed_key_is_reviewed_and_trusted_only_as_seen(logged_in, monkeypatch):
    hosts = add_host()
    review = {"name": "ct1", "host": "192.0.2.10", "old": [{"type": "ED25519", "fingerprint": "SHA256:old", "mine": False}],
              "new": [{"type": "ED25519", "fingerprint": "SHA256:newnewnew"}], "known": False}
    trusted = []
    monkeypatch.setattr(hosts, "review_host_key", lambda name: {**review, "name": name})

    def trust(name, seen):
        if seen != ["SHA256:newnewnew"]:
            raise ValueError(f"{name} shows another key now than the one you saw: nothing was trusted")
        trusted.append((name, seen))
        return {"name": name, "host": "192.0.2.10", "trusted": seen}
    monkeypatch.setattr(hosts, "trust_host_key", trust)
    got, said = logged_in("GET", "/api/hosts/ct1/host-key")
    assert got == 200 and said["new"][0]["fingerprint"] == "SHA256:newnewnew", said
    got, said = logged_in("POST", "/api/hosts/ct1/host-key", {})
    assert got == 400 and not trusted, "nothing is trusted that was not seen"
    got, said = logged_in("POST", "/api/hosts/ct1/host-key", {"seen": ["SHA256:another1"]})
    assert got == 502 and "another key" in said["error"] and not trusted, said
    got, said = logged_in("POST", "/api/hosts/ct1/host-key", {"seen": ["SHA256:newnewnew"]})
    assert got == 200 and trusted == [("ct1", ["SHA256:newnewnew"])], said
    for method, path in (("GET", "/api/hosts/local/host-key"), ("GET", "/api/hosts/nohost/ssh-key")):
        assert logged_in(method, path)[0] in (400, 404)


def test_the_key_login_is_set_up_with_the_password_typed_once(logged_in, monkeypatch):
    hosts = add_host()
    done = []
    monkeypatch.setattr(hosts, "key_state", lambda name: {"identity": "/home/u/.ssh/id_ed25519", "locked": True, "public": True})

    def install(name, password, create=False):
        if password != "fake-login-password":
            raise ValueError("wrong password")
        done.append(("install", name, create))
        return "/home/u/.ssh/id_ed25519"

    def unlock(key, passphrase):
        if passphrase != "fake-passphrase":
            raise ValueError("wrong passphrase")
        done.append(("agent", key))
        return True
    monkeypatch.setattr(hosts, "install_key", install)
    monkeypatch.setattr(hosts, "add_to_agent", unlock)
    got, said = logged_in("GET", "/api/hosts/ct1/ssh-key")
    assert got == 200 and said["locked"] is True, said
    got, said = logged_in("POST", "/api/hosts/ct1/ssh-key", {"password": "not-it"})
    assert got == 403 and said["code"] == "ssh-secret-wrong" and said["params"] == {"host": "ct1"}, said
    assert "not-it" not in json.dumps(said)
    got, said = logged_in("POST", "/api/hosts/ct1/ssh-key", {"password": "fake-login-password", "create": True})
    assert got == 200 and done == [("install", "ct1", True)], said
    got, said = logged_in("POST", "/api/hosts/ct1/ssh-key/unlock", {"passphrase": "no"})
    assert got == 403 and said["code"] == "ssh-secret-wrong", said
    got, said = logged_in("POST", "/api/hosts/ct1/ssh-key/unlock", {"passphrase": "fake-passphrase"})
    assert got == 200 and done[-1] == ("agent", "/home/u/.ssh/id_ed25519"), said
    assert logged_in("POST", "/api/hosts/ct1/ssh-key", {"password": "a\nb"})[0] == 400


def test_the_ssh_fix_routes_need_a_login():
    svc = tw.service()
    for method, path in (("GET", "/api/hosts/ct1/host-key"), ("POST", "/api/hosts/ct1/host-key"),
                         ("GET", "/api/hosts/ct1/ssh-key"), ("POST", "/api/hosts/ct1/ssh-key"),
                         ("POST", "/api/hosts/ct1/ssh-key/unlock")):
        status, _, body = svc.handle(method, path, tw.HEADERS, b'{"seen": ["SHA256:xxxxxxxx"]}', "192.0.2.1")
        assert status in (401, 403), (path, body)


SSH_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "admin@192.0.2.10" }];', context);
  let trusted = false, keyed = false, tries = 0;
  const sent = [];
  answer = (method, path, body) => {
    sent.push([method, path, JSON.parse(body || "{}")]);
    if (path === "/api/hosts/ct1/host-key" && method === "GET") return { name: "ct1", host: "192.0.2.10", old: [{ type: "ED25519", fingerprint: "SHA256:old" }], new: [{ type: "ED25519", fingerprint: "SHA256:new" }], known: false };
    if (path === "/api/hosts/ct1/host-key") { trusted = true; return { name: "ct1", trusted: ["SHA256:new"] }; }
    if (path === "/api/hosts/ct1/ssh-key" && method === "GET") return { identity: "/home/u/.ssh/id_ed25519", locked: false, public: true };
    if (path === "/api/hosts/ct1/ssh-key") { if (JSON.parse(body).password !== "fake-pw") return { __status: 403, __error: "wrong password", __code: "ssh-secret-wrong", __params: { host: "ct1" } }; keyed = true; return { name: "ct1" }; }
    if (path === "/api/hosts/ct1/vpn/home/check") {
      tries++;
      if (!trusted) return { __status: 502, __error: "the SSH host key of ct1 changed", __code: "host-key-changed", __params: { host: "ct1" } };
      if (!keyed) return { __status: 502, __error: "ct1 refused the SSH key", __code: "key-refused", __params: { host: "ct1" } };
      return { ok: true };
    }
    return { __status: 404 };
  };
  const api = vm.runInContext('api', context), failed = vm.runInContext('failed', context);
  const check = async () => { try { await api("POST", "/api/hosts/ct1/vpn/home/check", {}); result.done = true; } catch (e) { failed("Could not check")(e); } };
  context.__check = check;
  // a click handler made by el(): what it did is done again by itself after the fix (no `again` named anywhere)
  const button = vm.runInContext('el("button", { onclick: () => __check() }, "Check")', context);
  button.fire("click"); await settle();
  const box = document.getElementById("toasts");
  result.first = box.textContent;
  const look = box.all().find(n => n.tagName === "button" && n.textContent === "Look at the new key…");
  result.look = Boolean(look);
  look.fire("click"); await settle();
  result.review = box.textContent.includes("SHA256:old") && box.textContent.includes("SHA256:new") && box.textContent.includes("attack");
  box.all().find(n => n.tagName === "button" && n.textContent === "Trust this key").fire("click"); await settle();
  result.seen = sent.find(x => x[0] === "POST" && x[1] === "/api/hosts/ct1/host-key")[2];
  result.afterTrust = tries;
  // the same action ran again and met the refused key: its fix in the new toast
  const setup = box.all().find(n => n.tagName === "button" && n.textContent === "Set up the key login…");
  result.setup = Boolean(setup);
  setup.fire("click"); await settle();
  const field = box.all().find(n => n.tagName === "input" && /^ssh-offer-/.test(n.id || ""));
  field.value = "nope";
  box.all().find(n => n.tagName === "button" && n.textContent === "Go on").fire("click"); await settle();
  result.wrong = box.textContent.includes("Wrong password or passphrase for ct1.");
  field.value = "fake-pw";
  box.all().find(n => n.tagName === "button" && n.textContent === "Go on").fire("click"); await settle();
  result.cleared = field.value === "";
  result.tries = tries; result.finished = result.done === true;
  // the Hosts row of a refused key: its fix, never "Install…"
  const offer = vm.runInContext('sshOffer({ params: { host: "ct1" } }, null, "key-refused")', context);
  result.row = offer.all().filter(n => n.tagName === "button").map(n => n.textContent);
  result.none = vm.runInContext('sshOffer({ params: { host: "ct1" } }, null, null)', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_changed_host_key_and_a_refused_key_are_fixed_in_the_toast_then_the_action_runs_again(tmp_path):
    result = run_driver(tmp_path, SSH_DRIVER, "ssh-offer")
    assert result["look"] and result["review"], result
    assert result["seen"] == {"seen": ["SHA256:new"]} and result["afterTrust"] == 2, result
    assert result["setup"] and result["wrong"] and result["cleared"], result
    assert result["tries"] == 3 and result["finished"] is True, result
    assert result["row"] == ["Set up the key login…"] and result["none"] is None, result
    assert "ssh-keygen" not in result["first"], result


def test_the_hosts_row_offers_the_ssh_fix_not_install():
    script = (tw.ROOT / "sandbox" / "web" / "app.js").read_text()
    row = script.split("const showVersions = (found) => {", 1)[1].split("const afterInstall", 1)[0]
    assert row.index("sshOffer(") < row.index('t("Install…")'), "the SSH fix is tried first"
    assert 'v.missing || v.problem === "not-installed"' in row, "Install… only where sandbox-ai is missing"


# --- W10: every refusal knows what to do again ------------------------------------------------------------------

AGAIN_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  let locked = true, sends = 0, draws = 0;
  answer = (method, path, body) => {
    if (path === "/api/hosts/ct1/vault/unlock") { locked = false; return { output: "" }; }
    if (path === "/api/hosts/ct1/notify/x/test") { sends++; return locked ? { __status: 502, __error: "the secrets are locked", __code: "secrets-locked", __params: { host: "ct1" } } : { output: "sent" }; }
    if (path === "/api/hosts/ct1/poll") return { __status: 502, __error: "locked", __code: "secrets-locked", __params: { host: "ct1" } };
    return { __status: 404 };
  };
  const api = vm.runInContext('api', context), failed = vm.runInContext('failed', context), errorNotice = vm.runInContext('errorNotice', context);
  const box = () => document.getElementById("toasts");
  const unlock = async (root) => {
    const field = root.all().find(n => n.tagName === "input" && /^unlock-offer-password-/.test(n.id || ""));
    field.value = "fake-primary-pw";
    root.all().find(n => n.tagName === "button" && /^Unlock/.test(n.textContent)).fire("click"); await settle();
  };
  // 1. a handler that does not return its work, with busy(): done again as a whole (its result is handled)
  context.__work = async () => { try { const r = await api("POST", "/api/hosts/ct1/notify/x/test", {}); result.handled = r.output; } catch (e) { failed("Could not send")(e); } };
  const b1 = vm.runInContext('el("button", { onclick: (ev) => { busy(ev.target, __work); } }, "Test")', context);
  b1.fire("click"); await settle();
  result.field = box().all().some(n => n.tagName === "input");   // the password field is there at once (W19)
  result.words = box().textContent;
  await unlock(box());
  result.sends = sends; result.first = result.handled;
  // 2. no action at all (a request of its own): the same request once more, then the page drawn again
  locked = true; sends = 0; result.handled = null;
  vm.runInContext('pages.starts = async () => { globalThis.__draws = (globalThis.__draws || 0) + 1; }; state.page = "starts";', context);
  let err = null;
  try { await api("POST", "/api/hosts/ct1/notify/x/test", {}); } catch (e) { err = e; }
  const note = errorNotice(err);
  await unlock(note);
  result.replayed = sends; result.draws = context.__draws || 0;
  // 3. a poll of the page's own: nothing is done again
  err = null;
  try { await api("GET", "/api/hosts/ct1/poll", undefined, { background: true }); } catch (e) { err = e; }
  result.background = err.again;
  // 4. a GET outside an action draws the page again
  err = null;
  try { await api("GET", "/api/hosts/ct1/poll"); } catch (e) { err = e; }
  const before = context.__draws || 0;
  await err.again(); await settle();
  result.redrawn = (context.__draws || 0) - before;
  // 5. the page-level handler keeps the heading and draws the page again after the fix
  locked = true;
  vm.runInContext('pages.vpn = async () => { await api("POST", "/api/hosts/ct1/notify/x/test", {}); globalThis.__vpn = true; }; show("vpn");', context);
  await settle();
  result.heading = main.all().filter(n => n.tagName === "h1").map(n => n.textContent);
  await unlock(main);
  result.pageAgain = context.__vpn === true;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_after_unlock_the_action_goes_on_by_itself_whoever_showed_the_refusal(tmp_path):
    result = run_driver(tmp_path, AGAIN_DRIVER, "again")
    assert result["field"] is True and "do it again" not in result["words"], result
    assert result["sends"] == 2 and result["first"] == "sent", result
    assert result["replayed"] == 2 and result["draws"] >= 1, result
    assert result["background"] is None and result["redrawn"] == 1, result
    assert result["heading"] == ["VPN profiles"] and result["pageAgain"] is True, result


def test_every_refusal_shown_goes_through_the_one_place_that_offers_the_fix():
    script = (tw.ROOT / "sandbox" / "web" / "app.js").read_text()
    notice = script.split("function errorNotice(e, prefix, again) {", 1)[1].split("\n}\n", 1)[0]
    toast = script.split("function failed(title, again) {", 1)[1].split("\n}\n", 1)[0]
    assert "fixOffer(e, again)" in notice and "fixOffer(e, again)" in toast
    offer = script.split("function fixOffer(e, again) {", 1)[1].split("\n}\n", 1)[0]
    assert "e.again" in offer, "a caller that names nothing gets what the request knows to do again"
    for name in ("updateOffer", "unlockOffer", "secretsOffer", "sshOffer", "installOffer", "passwordOffer", "buildOffer",
                 "reloadOffer", "retryOffer"):
        assert f"{name}(e" in offer, name


# --- W5: a secret on a host without a primary password ------------------------------------------------------------

NO_PASSWORD = ("sandbox-ai secrets: no primary password is set: these private files would hold the secret unencrypted. "
               "Set one first: sandbox-ai secrets password set, then repeat the command; or keep plain files, your "
               "choice: sandbox-ai secrets set NAME --plain, or SANDBOX_AI_SECRETS_PLAIN=1 in front of the command")
THERE = ("sandbox-ai secrets: ct2 did not keep it: no primary password is set there, and its private files would hold "
         "the secret unencrypted. Set one there first: sandbox-ai hosts run ct2 -- secrets password set (its password "
         "typed there, or --password-stdin), then send it again")


def test_keeping_a_secret_without_a_primary_password_has_its_code_and_the_host_it_is_missing_on(logged_in):
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (3, "", NO_PASSWORD)
    got, said = logged_in("POST", "/api/hosts/ct1/secrets/TOKEN", {"secret": "fake-value"})
    assert got == 502 and said["code"] == "no-primary-password" and said["params"]["host"] == "ct1", said
    assert "fake-value" not in json.dumps(said)
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (3, "", THERE)
    got, said = logged_in("POST", "/api/hosts/local/secrets/TOKEN/send", {"host": "ct2", "confirm": True})
    assert said["code"] == "no-primary-password" and said["params"]["host"] == "ct2", said
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (3, "", "no logs here")
    assert logged_in("GET", "/api/hosts/ct1/llm")[1]["code"] == "command-failed", "exit status 3 alone is not it"


def test_a_missing_image_and_a_missing_token_have_their_codes(logged_in):
    said = "sandbox-ai mcp: MCP server ssh: the image of the SSH key's server is not built yet: sandbox-ai build ssh"
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (1, "", said)
    got, out = logged_in("GET", "/api/hosts/ct1/llm")
    assert out["code"] == "image-missing" and out["params"]["target"] == "ssh" and out["params"]["host"] == "ct1", out
    said = "MCP server gh: it runs in the image of codex (latest), which is not built here: sandbox-ai build codex"
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (1, "", said)
    assert logged_in("GET", "/api/hosts/ct1/llm")[1]["params"]["target"] == "codex"
    said = "MCP server gitea: its token is not set: sandbox-ai secrets set GITEA_TOKEN"
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (1, "", said)
    out = logged_in("GET", "/api/hosts/ct1/llm")[1]
    assert out["code"] == "secrets-missing" and out["params"]["names"] == "GITEA_TOKEN", out
    assert w.terminal_command({"host": "local", "kind": "build", "target": "ssh"})[1][-2:] == ["build", "ssh"]


PASSWORD_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  let password = null; const kept = [], opened = [];
  answer = (method, path, body) => {
    const sent = JSON.parse(body || "{}");
    if (path === "/api/hosts/ct1/vault/new") { password = sent.password; return { output: "" }; }
    if (path === "/api/hosts/ct1/secrets/TOKEN") { if (!password) return { __status: 502, __error: "no primary password is set", __code: "no-primary-password", __params: { host: "ct1" } }; kept.push(sent.secret); return { output: "" }; }
    if (path === "/api/hosts/ct1/mcp/ssh/start") return { __status: 502, __error: "not built yet: sandbox-ai build ssh", __code: "image-missing", __params: { host: "ct1", target: "ssh" } };
    return { __status: 404 };
  };
  // the secrets a resume lacks, typed in its offer: kept after the password is set, with the value that was typed
  let resumed = 0;
  const offer = vm.runInContext('secretsOffer', context)(new (vm.runInContext('ApiError', context))(409, "x", null, "secrets-missing", { host: "ct1", names: "TOKEN", here: "" }), async () => { resumed++; });
  main.append(offer);
  const field = offer.all().find(n => n.tagName === "input");
  field.value = "fake-token-value";
  offer.all().find(n => n.tagName === "button" && n.textContent === "Keep on ct1 and go on").fire("click"); await settle();
  result.said = offer.textContent.includes("ct1 has no primary password yet");
  result.command = offer.textContent.includes("sandbox-ai secrets password set, then repeat");
  result.stays = field.value;
  const inputs = offer.all().filter(n => n.tagName === "input" && /^password-offer-/.test(n.id || ""));
  result.fields = inputs.length;
  inputs[0].value = "fake-primary-1"; inputs[1].value = "fake-primary-2";
  const set = offer.all().find(n => n.tagName === "button" && n.textContent === "Set it and go on");
  set.fire("click"); await settle();
  result.mismatch = offer.textContent.includes("The two passwords do not match.") && password === null;
  inputs[0].value = "fake-primary-1"; inputs[1].value = "fake-primary-1";
  set.fire("click"); await settle();
  result.password = password; result.kept = kept; result.resumed = resumed;
  // an image that is not built: Build it in a terminal, then the same again
  vm.runInContext('openTerminal = (params, title, onClose) => { globalThis.__opened.push(params); if (onClose) onClose(); };', context);
  context.__opened = opened;
  let starts = 0;
  const start = async () => { starts++; try { await vm.runInContext('api', context)("POST", "/api/hosts/ct1/mcp/ssh/start", {}); } catch (e) { if (starts < 2) vm.runInContext('failed', context)("Could not start", start)(e); } };
  await start(); await settle();
  const build = document.getElementById("toasts").all().find(n => n.tagName === "button" && n.textContent === "Build it");
  result.build = Boolean(build);
  build.fire("click"); await settle();
  result.opened = opened; result.starts = starts;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_primary_password_is_set_where_the_secret_was_refused_and_the_typed_value_is_kept(tmp_path):
    result = run_driver(tmp_path, PASSWORD_DRIVER, "password-offer")
    assert result["said"] is True and result["stays"] == "fake-token-value" and result["fields"] == 2, result
    assert result["mismatch"] is True, result
    assert result["password"] == "fake-primary-1" and result["kept"] == ["fake-token-value"] and result["resumed"] == 1, result
    assert result["build"] and result["opened"] == [{"kind": "build", "host": "ct1", "target": "ssh"}] and result["starts"] == 2, result


# --- W2: the doctor's podman machine problems have a Fix button -----------------------------------------------------

@pytest.mark.parametrize("hint, commands", [
    ("podman machine init --rootful=false && podman machine start",
     [["podman", "machine", "init", "--rootful=false"], ["podman", "machine", "start"]]),
    ("podman machine start podman-machine-default", [["podman", "machine", "start", "podman-machine-default"]]),
    ("sandbox-ai needs rootless Podman: podman machine stop m1; podman machine set --rootful=false m1",
     [["podman", "machine", "stop", "m1"], ["podman", "machine", "set", "--rootful=false", "m1"],
      ["podman", "machine", "start", "m1"]]),
    ("add a volume: podman machine stop; podman machine set -v /Users:/Users (or init with -v)",
     [["podman", "machine", "stop"], ["podman", "machine", "set", "-v", "/Users:/Users"], ["podman", "machine", "start"]]),
    ("podman machine stop; podman machine set --memory 12288 (or start sandboxes with --memory 4g)",
     [["podman", "machine", "stop"], ["podman", "machine", "set", "--memory", "12288"], ["podman", "machine", "start"]]),
])
def test_a_podman_machine_check_gets_its_commands_as_its_fix(hint, commands):
    check = {"check": "podman machine", "status": "fail", "detail": "m1 is stopped", "hint": hint}
    assert w.machine_fix(check)["fix"]["commands"] == commands
    assert all(command[0] in w.DOCTOR_FIX_WORDS for command in commands)


def test_only_the_machines_own_commands_become_a_fix():
    inspect = {"check": "podman machine", "status": "warn", "detail": "x", "hint": "podman machine inspect; a workspace outside"}
    assert "fix" not in w.machine_fix(inspect)
    other = {"check": "Podman", "status": "fail", "detail": "x", "hint": "podman machine start; rm -rf /"}
    assert w.machine_fix(other) is other
    evil = {"check": "podman machine", "status": "fail", "detail": "x", "hint": "podman machine start $(reboot) `id`; curl x | sh"}
    assert w.machine_fix(evil)["fix"]["commands"] == [["podman", "machine", "start"]], "words only, never a shell's"
    fine = {"check": "podman machine", "status": "ok", "detail": "x", "hint": "podman machine start"}
    assert "fix" not in w.machine_fix(fine)


def test_the_machines_fix_runs_in_the_doctor_fix_terminal_of_that_host(logged_in, monkeypatch):
    checks = [{"check": "podman machine", "status": "fail", "detail": "m1 is stopped", "hint": "podman machine start m1"}]
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (1, json.dumps(checks), "")
    got, said = logged_in("GET", "/api/hosts/local/doctor")
    assert got == 200 and said[0]["fix"]["commands"] == [["podman", "machine", "start", "m1"]], said
    host, argv = w.terminal_command({"host": "local", "kind": "doctor-fix", "check": "podman machine"})
    assert host == "local" and argv == ["sh", "-c", "podman machine start m1"], argv


def test_the_machines_fix_on_a_mac_over_ssh_finds_homebrews_podman(logged_in, monkeypatch):
    """Live on the Mac: ssh's PATH there is /usr/bin:/bin:/usr/sbin:/sbin - no /opt/homebrew/bin, "podman: command not
    found". The fix's line runs in sh whatever the login shell is, with Homebrew's folders after the host's own."""
    hosts = w.module("hosts")
    monkeypatch.setattr(w, "DOCTOR_SEEN", {})
    monkeypatch.setattr(hosts, "load", lambda path=None: {"mac": {"ssh": "u@mac.example", "port": 22}})
    checks = [{"check": "podman machine", "status": "fail", "detail": "m1 is stopped", "hint": "podman machine start m1"}]
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (1, json.dumps(checks), "")
    assert logged_in("GET", "/api/hosts/mac/doctor")[0] == 200
    host, argv = w.terminal_command({"host": "mac", "kind": "doctor-fix", "check": "podman machine"})
    assert host == "mac" and argv[0] == "ssh" and argv[-2] == "u@mac.example", argv
    # (the one place for the CLI, the app and the web interface: hosts.PATH_HEAD, put in front by neutral_command)
    assert hosts.neutral_script(argv[-1]) == "podman machine start m1", argv[-1]
    assert hosts.neutral_script(argv[-1], head=True) == hosts.PATH_HEAD + "podman machine start m1"
    assert "/opt/homebrew/bin" in hosts.PATH_HEAD


# --- W9: a check whose hint is a sandbox-ai command the page has an action for ---------------------------------------

DOCTOR_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = []; let again = 0;
  answer = (method, path, body) => { sent.push([method, path, JSON.parse(body || "{}")]); return { output: "", synced: [] }; };
  const item = (check, hint, extra) => vm.runInContext('doctorItem', context)(Object.assign({ status: "warn", check, detail: "d", hint, command: hint, fix: null }, extra || {}), "ct1", () => { again++; });
  const names = (node) => node.all().filter(n => n.tagName === "button").map(n => n.textContent);
  const explained = (node) => node.all().filter(n => (n.className || "").split(" ").includes("explain")).length;
  const unlock = item("Secrets", "sandbox-ai secrets unlock");
  result.unlock = [names(unlock).includes("Unlock and go on"), explained(unlock)];
  const field = unlock.all().find(n => n.tagName === "input"); field.value = "fake-primary";
  unlock.all().find(n => n.tagName === "button" && n.textContent === "Unlock and go on").fire("click"); await settle();
  result.unlocked = [sent[0][1], again];
  const lists = item("DNS blocklists", "sandbox-ai dns-lists sync");
  lists.all().find(n => n.tagName === "button" && n.textContent === "Load the ticked lists").fire("click"); await settle();
  result.lists = [sent[sent.length - 1][1], again];
  const timer = item("Updates", "make the timer: sandbox-ai update mode notify");
  timer.all().find(n => n.tagName === "button" && n.textContent === "Fix it").fire("click"); await settle();
  result.timer = sent[sent.length - 1].slice(1);
  const token = item("MCP servers", "sandbox-ai secrets set GITEA_TOKEN");
  result.token = names(token).includes("Keep on ct1 and go on");
  result.trust = names(item("Project configuration", "sandbox-ai wizard trust '/home/u/my project/.sandbox-ai.json'"));
  // the podman machine: Fix it (a doctor-fix terminal), its command an explanation only
  const machine = item("podman machine", "podman machine start m1", { status: "fail", fix: { kind: "host", name: "podman-machine", commands: [["podman", "machine", "start", "m1"]], verdict: "offered" } });
  result.machine = [names(machine).includes("Fix it"), explained(machine)];
  // no action known: the command stays as it was
  const plain = item("Packages", "sandbox-ai packages update");
  result.plain = [names(plain), explained(plain)];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_doctor_page_does_what_its_hint_names_right_in_the_check(tmp_path):
    result = run_driver(tmp_path, DOCTOR_DRIVER, "doctor-own")
    assert result["unlock"] == [True, 1] and result["unlocked"] == ["/api/hosts/ct1/vault/unlock", 1], result
    assert result["lists"] == ["/api/hosts/ct1/dns-lists/sync", 2], result
    assert result["timer"] == ["/api/hosts/ct1/update-mode", {"mode": "notify", "confirm": True}], result
    assert result["token"] is True and "Review and trust…" in result["trust"], result
    assert result["machine"] == [True, 1], result
    assert result["plain"][1] == 0 and "Copy" in result["plain"][0], result


# --- W3 / W12 / W13: the fix plan of a team's start, a failed plan, what the start does not do itself -----------------

TEAM = {"team": "duo", "agents": "claude,codex", "workspace": "/srv/x", "options": "[]"}
PLAN = {"fixes": [{"id": "image:codex", "kind": "image", "name": "codex", "missing": "the image of codex", "title": "build it",
                   "command": "sandbox-ai build codex", "commands": [["sandbox-ai", "build", "codex"]], "needed": True,
                   "verdict": "offered", "members": ["codex"]},
                  {"id": "host:subids", "kind": "host", "missing": "ID ranges", "title": "give them",
                   "command": "sudo usermod x", "commands": [["sudo", "usermod", "x"]], "needed": True, "verdict": "manual",
                   "why": "it needs root"},
                  {"id": "host:update", "kind": "host", "missing": "an older sandbox-ai", "title": "update it", "here": True,
                   "command": "sandbox-ai hosts update ct1", "commands": [["sandbox-ai", "hosts", "update", "ct1"]],
                   "needed": True, "verdict": "offered"}],
        "questions": "all", "mode": "medium"}


def test_a_teams_fix_plan_is_asked_with_the_words_of_its_start(logged_in, monkeypatch):
    monkeypatch.setattr(w, "team_agents", lambda: ["claude", "codex"])
    logged_in.runner.answers[("team", "start")] = (0, json.dumps(PLAN), "")
    got, said = logged_in("POST", "/api/hosts/ct1/fix-plan", {"team": TEAM})
    assert got == 200 and said["before"] is True, said
    host, args = [call for call in logged_in.runner.calls if call[1][:2] == ["team", "start"]][-1]
    assert host == "ct1" and args[2] == "--fix-plan" and "duo" in args and "--agents=claude,codex" in args, args
    assert args.index("--fix-plan") < args.index("--"), "an option of team start, not of its members"
    by_id = {fix["id"]: fix for fix in said["fixes"]}
    assert by_id["image:codex"]["steps"] == 1 and by_id["image:codex"]["members"] == ["codex"], said
    assert by_id["host:subids"]["steps"] == 0 and by_id["host:update"]["steps"] == 0, "root's and this machine's: not run there"
    # the chosen fix runs in a terminal on that host: the plan's own command, never the browser's
    hosts = w.module("hosts")
    monkeypatch.setattr(hosts, "argv", lambda host, args, tty=False, **kw: ["ssh", host, *args])
    assert w.terminal_command({"host": "ct1", "kind": "plan-fix", "id": "image:codex", "step": "0"}) == \
        ("ct1", ["ssh", "ct1", "build", "codex"])
    for query in ({"id": "image:codex", "step": "1"}, {"id": "host:subids"}, {"id": "host:update"}, {"id": "nope:x"}):
        with pytest.raises(w.Refused):
            w.terminal_command({"host": "ct1", "kind": "plan-fix", **query})
    with pytest.raises(w.Refused) as refused:
        w.terminal_command({"host": "ct2", "kind": "plan-fix", "id": "image:codex"})
    assert refused.value.code == "doctor-again"


def test_a_team_the_launcher_refuses_says_so_and_a_bad_team_query_is_refused(logged_in, monkeypatch):
    monkeypatch.setattr(w, "team_agents", lambda: ["claude", "codex"])
    logged_in.runner.answers[("team", "start")] = (1, json.dumps({"fixes": [], "error": "duo: the workspace is missing"}), "")
    got, said = logged_in("POST", "/api/hosts/ct1/fix-plan", {"team": TEAM})
    assert got == 200 and said["fixes"] == [] and "workspace is missing" in said["error"], said
    assert logged_in("POST", "/api/hosts/ct1/fix-plan", {"team": {"team": "duo", "agents": "claude"}})[0] == 400
    assert logged_in("POST", "/api/hosts/ct1/fix-plan", {"team": ["x"]})[0] == 400


PLAN_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const opened = []; context.__opened = opened;
  vm.runInContext('openTerminal = (params, title, onClose) => { globalThis.__opened.push(params); if (onClose) onClose(); };', context);
  const askFixPlan = vm.runInContext('askFixPlan', context);
  const bodies = [];
  let plan = { fixes: [{ id: "image:codex", missing: "the image of codex", title: "build it", command: "sandbox-ai build codex", needed: true, verdict: "offered", steps: 1 },
    { id: "mcp:gh", missing: "the MCP server gh", title: "add it", command: "sandbox-ai mcp add gh", needed: true, verdict: "offered", steps: 2 }], questions: "all", before: true };
  answer = (method, path, body) => { bodies.push(JSON.parse(body)); return plan; };
  // a team's start: asked like a start's, the chosen fixes run in terminals first, then nothing is left for the start
  const query = { kind: "team-start", host: "ct1", team: "duo", agents: "claude,codex", workspace: "/srv/x", options: "[]" };
  let asking = askFixPlan(main, "ct1", query, () => {});
  await settle();
  result.sent = bodies[0];
  main.all().find(n => n.tagName === "button" && n.textContent === "Fix all and start").fire("click");
  result.team = await asking;
  result.terminals = opened.slice();
  // a plan that cannot be read for a reason with a fix (the host too old): its Update right there, never swallowed
  answer = () => ({ __status: 409, __error: "too old", __code: "host-too-old", __params: { host: "ct1", version: "0.1.9", what: "the fix plan" } });
  const box = new Node("div"); main.append(box);
  let again = 0;
  result.refused = await askFixPlan(box, "ct1", { agent: "claude", name: "", workspace: "/w", options: "[]" }, () => { again++; });
  result.update = box.all().filter(n => n.tagName === "button").map(n => n.textContent);
  // another failure: the start's terminal says it
  answer = () => ({ __status: 502, __error: "boom", __code: "command-failed", __params: { host: "ct1" } });
  result.other = await askFixPlan(box, "ct1", { agent: "claude", name: "", workspace: "/w", options: "[]" }, () => {});
  // what the start does not do itself: run in a terminal, then the plan is asked again by itself
  opened.length = 0;
  answer = () => ({ fixes: [{ id: "host:subids", missing: "ID ranges", title: "give them", command: "sudo usermod x", needed: true, verdict: "manual", why: "it needs root", steps: 0 },
    { id: "weird id", missing: "a kit", title: "add it", command: "sandbox-ai kits add x", needed: true, verdict: "manual", why: "", steps: 1 }], questions: "all" });
  const box2 = new Node("div"); main.append(box2);
  asking = askFixPlan(box2, "ct1", { agent: "claude", name: "", workspace: "/w", options: "[]" }, () => { again++; });
  await settle();
  result.lines = box2.textContent.includes("not done for you");
  const run = box2.all().filter(n => n.tagName === "button" && n.textContent === "Run it in a terminal");
  result.runButtons = run.length;
  run[1].fire("click");
  result.manual = [await asking, opened.slice(), again];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_asks_a_teams_plan_runs_its_fixes_first_and_never_swallows_a_plan_with_a_fix(tmp_path):
    result = run_driver(tmp_path, PLAN_DRIVER, "team-plan")
    assert result["sent"] == {"team": {"team": "duo", "agents": "claude,codex", "workspace": "/srv/x", "options": "[]"}}, result
    assert result["team"] == [], "nothing left for the team's terminal to fix"
    assert result["terminals"] == [{"host": "ct1", "kind": "plan-fix", "id": "image:codex", "step": "0"},
                                   {"host": "ct1", "kind": "plan-fix", "id": "mcp:gh", "step": "0"},
                                   {"host": "ct1", "kind": "plan-fix", "id": "mcp:gh", "step": "1"}], result
    assert result["refused"] is None and "Update ct1 now" in result["update"], result
    assert result["other"] == [], result
    assert result["lines"] is False and result["runButtons"] == 2, result
    answer, opened, again = result["manual"]
    assert answer is None and opened == [{"host": "ct1", "kind": "plan-fix", "id": "weird id", "step": "0"}] and again == 1, result


def test_the_team_page_asks_the_plan_before_its_terminal():
    script = (tw.ROOT / "sandbox" / "web" / "app.js").read_text()
    team = script.split('query = { kind: "team-start"', 1)[1].split('t("Start the team in a terminal")', 1)[0]
    assert team.index("askFixPlan(status, host, query") < team.index("openTerminal(query"), "the plan first"


# --- W4: a start that ended for lack of memory is continued with more ---------------------------------------------------

def test_a_resume_takes_more_memory_asked_first(logged_in):
    got, said = logged_in("POST", "/api/hosts/ct1/starts/web/resume", {"memory": "16g"})
    assert got == 400 and said["confirm"] == "limits-raise", said
    got, said = logged_in("POST", "/api/hosts/ct1/starts/web/resume", {"memory": "16g", "confirm": True})
    assert got == 200, said
    args = [args for _, args in logged_in.runner.calls if args[:1] == ["resume"]][-1]
    assert "--memory=16g" in args, args
    for bad in ("lots", "16g; reboot", "-1g", 16):
        assert logged_in("POST", "/api/hosts/ct1/starts/web/resume", {"memory": bad, "confirm": True})[0] == 400


WHY_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "x"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  answer = (method, path, body) => {
    if (path.endsWith("/why")) return { output: "ended by the kernel's OOM killer\nwhat to do: sandbox-ai resume web --memory 16g" };
    if (path.endsWith("/review")) return { review: null };
    if (path.endsWith("/again") || path.endsWith("/kept")) return { items: [] };
    if (path.endsWith("/resume")) { sent.push(JSON.parse(body)); return { output: "resumed" }; }
    return { __status: 404 };
  };
  const whyCard = vm.runInContext('whyCard', context);
  await whyCard(main, { name: "web", host: "ct1", state: "stopped", ended_by: "oom" });
  await settle();
  const card = document.getElementById("why-card");
  result.buttons = card.all().filter(n => n.tagName === "button").map(n => n.textContent);
  const memory = card.all().find(n => n.tagName === "input" && n.id === "why-memory");
  result.preset = memory.value;
  memory.value = "24g";
  card.all().find(n => n.tagName === "button" && n.textContent === "Resume with more memory").fire("click");
  await settle(); await settle();
  result.sent = sent;
  result.closed = document.getElementById("why-card") === null;
  await whyCard(main, { name: "web", host: "ct1", state: "stopped", ended_by: "signal" }); await settle();
  result.plain = document.getElementById("why-card").all().filter(n => n.tagName === "button").map(n => n.textContent);
  await whyCard(main, { name: "web", host: "ct1", state: "running" }); await settle();
  result.running = document.getElementById("why-card").all().filter(n => n.tagName === "button").map(n => n.textContent);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_why_card_resumes_with_more_memory(tmp_path):
    result = run_driver(tmp_path, WHY_DRIVER, "why")
    assert result["buttons"] == ["Resume with more memory", "Resume", "Close"] and result["preset"] == "16g", result
    assert result["sent"] == [{"memory": "24g", "confirm": True}] and result["closed"] is True, result
    assert result["plain"] == ["Resume", "Close"] and result["running"] == ["Close"], result


# --- W6 / W8 / W18: MCP check, a live agent, an MCP copy: the fix as a button ---------------------------------------------

def test_an_agent_whose_image_is_not_built_answers_with_the_words_of_its_build(logged_in):
    said = {"ok": False, "code": "refused", "error": "codex cannot help web now: it runs in the image of codex (latest), "
            "which is not built here: sandbox-ai build codex"}
    logged_in.runner.answers[("agents", "add")] = (1, json.dumps(said), "")
    got, out = logged_in("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "codex", "dry_run": True})
    assert got == 200 and out["build"] == ["build", "codex"], out
    logged_in.runner.answers[("agents", "add")] = (1, json.dumps({"ok": False, "error": "codex is there already"}), "")
    assert "build" not in logged_in("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "codex", "dry_run": True})[1]


MCP_FIX_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const opened = []; context.__opened = opened;
  vm.runInContext('openTerminal = (params, title, onClose) => { globalThis.__opened.push(params); if (onClose) onClose(); };', context);
  let again = 0; const sent = [];
  answer = (method, path, body) => { sent.push([path, JSON.parse(body || "{}")]); return { output: "" }; };
  const mcpFix = vm.runInContext('mcpFix', context);
  const names = (nodes) => nodes.flatMap(n => n.all()).filter(n => n.tagName === "button").map(n => n.textContent);
  const build = mcpFix("sandbox-ai build ssh", "ct1", () => { again++; });
  result.build = names(build);
  build.flatMap(n => n.all()).find(n => n.tagName === "button" && n.textContent === "Build it").fire("click"); await settle();
  result.built = [opened.slice(), again];
  result.words = (build[0].className || "").split(" ").includes("explain");
  const token = mcpFix("sandbox-ai secrets set GITEA_TOKEN", "ct1", () => { again++; });
  const box = new Node("div"); box.append(...token);
  box.all().find(n => n.tagName === "input").value = "fake-token";
  box.all().find(n => n.tagName === "button" && n.textContent === "Keep on ct1 and go on").fire("click"); await settle();
  result.kept = [sent[0], again];
  const plain = mcpFix("see the server's log: sandbox-ai mcp show gh", "ct1", () => {});
  result.plain = [plain.length, (plain[0].className || "").split(" ").includes("explain"), plain[0].textContent];
  result.none = mcpFix("", "ct1", () => {}).length;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_an_mcp_servers_fix_is_a_button_then_the_check_runs_again(tmp_path):
    result = run_driver(tmp_path, MCP_FIX_DRIVER, "mcp-fix")
    assert result["build"] == ["Build it"] and result["words"] is True, result
    assert result["built"] == [[{"kind": "build", "host": "ct1", "target": "ssh"}], 1], result
    assert result["kept"] == [["/api/hosts/ct1/secrets/GITEA_TOKEN", {"secret": "fake-token"}], 2], result
    assert result["plain"] == [1, False, "Fix: see the server's log: sandbox-ai mcp show gh"] and result["none"] == 0, result


def test_the_rows_that_said_a_fix_in_words_go_through_its_buttons():
    script = (tw.ROOT / "sandbox" / "web" / "app.js").read_text()
    assert script.count('t("Fix: {fix}"') == 1, "only mcpFix writes the words; the check, the last failure and a copy use it"
    assert script.count("...mcpFix(") >= 3
    live = script.split("const agSaid = (r, again) => {", 1)[1].split("};", 1)[0]
    assert "liveFixes(" in live, "a live agent's refusal gets Build it / Restart with it as a live browser's does"
    assert "keep it on the page Secrets of {host} (its value is typed there" not in script


# --- W11: a refused terminal says its code, the page offers the fix and opens it again ---------------------------------

def test_a_refused_terminal_names_its_code_in_the_close_reason():
    assert w.refusal_reason(w.Refused(409, "x", code="doctor-again")) == "refused:doctor-again::"
    assert w.refusal_reason(w.Refused(429, "x", code="too-many-terminals", params={"count": 8})) == "refused:too-many-terminals::8"
    assert w.refusal_reason(w.too_old("ct1", "0.2.1", "x")) == "refused:host-too-old:ct1:0.2.1"
    assert w.refusal_reason(w.Refused(400, "kind is attach")) == "refused: kind is attach"
    assert len(w.refusal_reason(w.Refused(502, "x", code="image-missing", params={"host": "h" * 32, "target": "t" * 64})).encode()) <= 123


def test_a_team_with_a_vpn_profile_that_is_gone_has_its_code(monkeypatch):
    monkeypatch.setattr(w, "team_vpn_profiles", lambda host, runner=None: {"home": {}})
    with pytest.raises(w.Refused) as refused:
        w.team_vpn_args("ct1", ["claude", "codex"], {"vpn": "work"})
    assert refused.value.code == "no-vpn-profile" and refused.value.params == {"host": "ct1", "profile": "work"}


REFUSAL_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const refusal = vm.runInContext('terminalRefusal', context), offer = vm.runInContext('terminalRefusalOffer', context), errorText = vm.runInContext('errorText', context);
  const many = refusal("refused:too-many-terminals::8", "ct1");
  result.many = [many.code, errorText(many)];
  vm.runInContext('state.terminals = [{ title: "web", dismissed: false, box: { classList: { add() {} } }, closed: true }, { title: "gone", dismissed: true }]; closeTerminal = (entry) => { entry.dismissed = true; };', context);
  let again = 0;
  const buttons = offer(many, () => { again++; }, null).all().filter(n => n.tagName === "button");
  result.manyButtons = buttons.map(n => n.textContent);
  buttons[0].fire("click");
  result.manyAgain = again;
  const doctor = refusal("refused:doctor-again::", "ct1");
  let refreshed = 0;
  const check = offer(doctor, () => {}, async () => { refreshed++; });
  check.all().find(n => n.tagName === "button").fire("click"); await settle();
  result.doctor = [errorText(doctor), check.all().filter(n => n.tagName === "button").map(n => n.textContent), refreshed, offer(doctor, () => {}, null)];
  const vpn = refusal("refused:no-vpn-profile:ct1:work", "x");
  result.vpn = errorText(vpn);
  const key = refusal("refused:key-refused:ct1:", "x");
  result.key = offer(key, () => {}, null).all().filter(n => n.tagName === "button").map(n => n.textContent);
  result.plain = [refusal("refused: kind is attach", "ct1"), refusal("refused:no-such-code:a:b", "ct1")];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_says_a_refused_terminal_in_its_words_with_its_fix(tmp_path):
    result = run_driver(tmp_path, REFUSAL_DRIVER, "terminal-refusal")
    assert result["many"] == ["too-many-terminals", "At most 8 terminals at once."], result
    assert result["manyButtons"] == ["Close web and open it"] and result["manyAgain"] == 1, result
    assert result["doctor"] == ["Check the doctor of this host again first.", ["Check again and open it"], 1, None], result
    assert result["vpn"] == "ct1 has no VPN profile work." and result["key"] == ["Set up the key login…"], result
    assert result["plain"] == [None, None], result


# --- W14 / W15 / W16 / W17 / W21 -----------------------------------------------------------------------------------------

def test_a_restart_may_name_artex_port_and_a_burp_extension_has_its_terminal(logged_in):
    assert w.restart_with([["--artex-port", "8444"]]) == ["--artex-port=8444"]
    host, argv = w.terminal_command({"host": "local", "kind": "burp-extension", "name": "burp"})
    assert argv[-5:] == ["mcp", "burp", "extension", "--as", "burp"], argv
    with pytest.raises(w.Refused):
        w.terminal_command({"host": "local", "kind": "burp-extension", "name": "--x"})


def test_a_board_is_imported_from_a_file_on_that_host(logged_in):
    plan = {"problems": [], "create": []}
    logged_in.runner.answers[("board", "import")] = (0, json.dumps(plan), "")
    got, said = logged_in("POST", "/api/hosts/ct1/board-import", {"path": "/home/u/board.tar.gz", "check": True})
    assert got == 200, said
    assert logged_in.runner.calls[-1] == ("ct1", ["board", "import", "/home/u/board.tar.gz", "--json", "--check"])
    for bad in ("board.tar.gz", "/home/u/../x", "-", "--yes"):
        assert logged_in("POST", "/api/hosts/ct1/board-import", {"path": bad, "check": True})[0] == 400, bad
    got, said = logged_in("POST", "/api/hosts/ct1/board-import", {"path": "/home/u/board.tar.gz", "check": False})
    assert got == 400 and said["confirm"] == "board-import", "writing it is asked first, as a document's import"


CARDS_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "x"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const opened = []; context.__opened = opened;
  vm.runInContext('openTerminal = (params, title, onClose) => { globalThis.__opened.push(params); if (onClose) onClose(); };', context);
  const sent = [];
  let said = "error: web: ARTEX's console is not forwarded: the port is taken; start again with --artex-port PORT (a free one)";
  answer = (method, path, body) => {
    sent.push([method, path, JSON.parse(body || "{}")]);
    if (path.endsWith("/artex")) return { console: null, said };
    if (path.endsWith("/update")) return { name: "ct1", error: "sudo wants a password", needs_password: true, mode: "system" };
    if (path.endsWith("/gc")) return { damaged: ["/home/u/.local/state/sandbox-ai/sessions/old-one"] };
    return { output: "" };
  };
  // ARTEX's console not forwarded: a port and Restart, in the card
  await vm.runInContext('artexCard', context)(main, { name: "web", host: "ct1" }); await settle();
  const card = document.getElementById("artex-card");
  const port = card.all().find(n => n.tagName === "input" && n.id === "artex-port");
  port.value = "8444";
  card.all().find(n => n.tagName === "button" && n.textContent === "Restart for a new ARTEX…").fire("click"); await settle();
  said = "web: ARTEX is running";
  card.all().find(n => n.tagName === "button" && n.textContent === "Yes, restart it").fire("click"); await settle();
  result.artex = sent.find(x => x[1].endsWith("/resume"));
  // sudo wants a password: after its terminal, what needed the update goes on
  let again = 0;
  const update = vm.runInContext('updateButton', context)("ct1", () => { again++; });
  main.append(update);
  update.all().find(n => n.tagName === "button").fire("click"); await settle();
  update.all().find(n => n.tagName === "button" && n.textContent === "Update in a terminal (sudo asks there)").fire("click"); await settle();
  result.update = [opened.slice(-1)[0].kind, again];
  const help = update.all().find(n => (n.className || "").split(" ").includes("password-help"));
  const hidden = help.all().filter(n => (n.className || "").split(" ").includes("explain"));
  result.help = [hidden.length, hidden[0].textContent.includes("sandbox-ai hosts update ct1 --sudo")];
  // a Burp extension of the Outdated list: its button, not its command
  const burp = vm.runInContext('outdatedButton', context)({ kind: "burp", name: "burp", command: "sandbox-ai mcp burp extension --as burp" }, "ct1");
  burp.all().find(n => n.tagName === "button").fire("click");
  result.burp = opened.slice(-1)[0];
  // a damaged start in the clean-up's preview: Delete… in its line
  const gc = vm.runInContext('gcCard', context)(main, "ct1");
  document.getElementById("gc-days").value = "";
  document.getElementById("gc-card").all().find(n => n.tagName === "button" && n.textContent === "Preview").fire("click"); await settle();
  const gcCard = document.getElementById("gc-card");
  result.byHand = gcCard.textContent.includes("by hand");
  gcCard.all().find(n => n.tagName === "button" && n.textContent === "Delete…").fire("click"); await settle();
  gcCard.all().find(n => n.tagName === "button" && n.textContent === "Yes, delete it").fire("click"); await settle();
  result.deleted = sent.slice(-1)[0];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_cards_do_what_they_named_in_words(tmp_path):
    result = run_driver(tmp_path, CARDS_DRIVER, "cards")
    assert result["artex"] == ["POST", "/api/hosts/ct1/starts/web/resume",
                               {"restart": True, "confirm": True, "restart_with": [["--artex-port", "8444"]]}], result
    assert result["update"] == ["update", 1] and result["help"] == [1, True], result
    assert result["burp"] == {"host": "ct1", "kind": "burp-extension", "name": "burp"}, result
    assert result["byHand"] is False, result
    assert result["deleted"] == ["POST", "/api/hosts/ct1/starts/old-one/delete", {"confirm": True}], result


def test_the_uncoded_refusals_are_input_checks():
    """Every refusal a fix exists for carries a code (ERROR_CODES); what stays without one are checks of what a
    request holds (HTTP 400) and a handful that have nothing to offer - counted, so a new one is looked at."""
    import ast
    other = []
    for path in sorted((tw.ROOT / "sandbox").glob("webui_0*.py")):
        source = path.read_text()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "Refused" and \
                    not any(k.arg == "code" for k in node.keywords):
                status = node.args[0].value if isinstance(node.args[0], ast.Constant) else None
                if status != 400:
                    other.append((path.name[6:8], status, ast.get_source_segment(source, node)[:60]))
    # The 8 left, none with a fix the page could offer: 421 unknown host name (twice: the page and its terminal's
    # WebSocket - a request for a name the service was not started for, it has no page there to offer anything in),
    # 415 send JSON and 405 method not allowed (no page sends those), 409 hosts.json's lock waited for too long
    # (another writer holds it: the action again is the only answer, the message says so), 409 no key file here for
    # the host (the Hosts page asks GET .../ssh-key first: Unlock only for a key that is there, else the key set
    # up), the 404/400 of an update refused by the host's own check (its words are the fix: a host gone or a version
    # refused) and the 400/502 of an uninstall that failed there (what the host said is all there is). The TOTP
    # card's two (an app there already, the secret shown not kept any more) and the host's own count of wrong
    # primary passwords have their codes since the 0.2.89 green run.
    assert len(other) <= 8, other
