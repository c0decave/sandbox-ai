"""Locked secrets in the web interface (user 2026-12-14: "when the secrets are still locked you cannot say 'unlock'").

A command of a page that needs a secret while the host's encrypted store is locked is refused with the words of
secret_store (the LLM endpoint's and the SSH key's differ): the service gives that refusal the code secrets-locked (and the
host), and the page's error notice has Unlock… right there - a hidden password field, the password in the body of POST
/vault/unlock only (never in a URL, never kept), a wrong one said in the same place - then says to do it again."""
import json
import shutil

import pytest

import test_web as tw
from test_web import FAKE_DOM, logged_in, run_driver  # noqa: F401 - the fixture

w = tw.w
STORE = "sandbox-ai secrets: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock"
LLM = ("sandbox-ai llm: LLM endpoint mine: the secret X is kept in the encrypted private files, and they are locked "
       "(nothing here holds the primary password's key): sandbox-ai secrets unlock")
KEY = "the secret KEY cannot be read: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock"


@pytest.mark.parametrize("words", [STORE, LLM, KEY])
def test_a_refusal_with_the_locked_words_has_the_code_and_the_host(logged_in, words):
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (1, "", words)
    status, said = logged_in("GET", "/api/hosts/ct1/llm")
    assert status == 502 and said["code"] == "secrets-locked", said
    assert said["params"]["host"] == "ct1" and "secrets unlock" in said["error"]


def test_the_code_is_there_for_a_start_a_check_and_an_mcp_add_alike(logged_in):
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (1, "", STORE)
    for method, path, body in (("GET", "/api/hosts/local/llm", None), ("GET", "/api/hosts/ct1/vpn", None),
                               ("POST", "/api/hosts/ct1/mcp/add", {"entry": "x"})):
        status, said = logged_in(method, path, body)
        if status == 404:
            continue
        assert said.get("code") == "secrets-locked" and said["params"]["host"] == path.split("/")[3], (path, said)


def test_other_failures_keep_their_codes(logged_in):
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (1, "", "something else failed")
    status, said = logged_in("GET", "/api/hosts/ct1/llm")
    assert status == 502 and said["code"] == "command-failed"
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (124, "", STORE)
    status, said = logged_in("GET", "/api/hosts/ct1/llm")
    assert said["code"] == "timeout", "no answer in time stays that, whatever it printed"
    assert w.Refused(400, "no primary password is set").code is None
    assert w.Refused(400, STORE).code == "secrets-locked"
    assert "secrets-locked" in w.ERROR_CODES


def test_the_unlock_itself_is_never_taken_for_a_locked_refusal(logged_in):
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (1, "", "sandbox-ai secrets: wrong primary password\n")
    status, said = logged_in("POST", "/api/hosts/ct1/vault/unlock", {"password": "pw-not-it-12345"})
    assert status == 403 and said.get("code") is None and "wrong primary password" in said["error"]



SENT = ("sandbox-ai secrets: ct2 did not keep it: sandbox-ai secrets: the secrets are locked (encrypted with the primary "
        "password): sandbox-ai secrets unlock")


def test_a_secret_sent_to_a_host_whose_store_is_locked_offers_the_unlock_there_not_where_it_came_from(logged_in):
    """Review 0.2.81 d: `secrets send NAME ct2` on this machine passes on ct2's refusal ("ct2 did not keep it: ... the
    secrets are locked ..."); the page offered Unlock… for this machine - whose store had just been read - and sent
    the password typed for ct2 there."""
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (1, "", SENT)
    status, said = logged_in("POST", "/api/hosts/local/secrets/KEY/send", {"host": "ct2", "confirm": True})
    assert status == 502 and said["code"] == "secrets-locked", said
    assert said["params"]["host"] == "ct2", "the store that is locked is ct2's"
    assert "ct2 did not keep it" in said["error"]


def test_the_same_from_another_host_offers_no_unlock_this_service_cannot_do(logged_in):
    """ct1 sent it to a host of ITS `sandbox-ai hosts`: this service has no way to that one's store (a name of ct1's
    list is none of its own), and unlocking ct1 - what the page did - is the wrong store."""
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (1, "", SENT)
    status, said = logged_in("POST", "/api/hosts/ct1/secrets/KEY/send", {"host": "ct2", "confirm": True})
    assert status == 502 and said["code"] == "command-failed", said
    assert said["params"]["host"] == "ct1" and "ct2 did not keep it" in said["error"] and "secrets unlock" in said["error"]


def test_a_secret_that_cannot_be_read_for_sending_because_its_own_store_is_locked_unlocks_that_one(logged_in):
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (1, "", STORE)
    for host in ("local", "ct1"):
        status, said = logged_in("POST", f"/api/hosts/{host}/secrets/KEY/send", {"host": "ct2", "confirm": True})
        assert said["code"] == "secrets-locked" and said["params"]["host"] == host, said


DRIVER = FAKE_DOM + r"""
const buttons = (root, text) => root.all().filter(n => n.tagName === "button" && n.textContent === text);
const fields = (root) => root.all().filter(n => n.tagName === "input" && "data-secret-value" in n.attributes);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "local"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  let right = false;
  answer = (method, path, sent) => {
    if (path === "/api/hosts/ct1/vault/unlock") {
      const typed = JSON.parse(sent).password;
      return typed === "the right one" ? { output: "unlocked for 8 hours" } : { __status: 403, __error: "wrong primary password for the secrets of ct1" };
    }
    return { __status: 404 };
  };
  const make = (code, host) => vm.runInContext(`errorNotice(new ApiError(502, "sandbox-ai llm on ct1: exit status 1: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock", null, ${JSON.stringify(code)}, ${JSON.stringify(host ? { host } : {})}))`, context);
  const box = make("secrets-locked", "ct1");
  main.append(box);
  result.text = box.textContent.slice(0, 120);
  result.buttons = box.all().filter(n => n.tagName === "button").map(n => n.textContent);
  buttons(box, "Unlock…")[0].fire("click");
  const field = fields(box)[0];
  result.field = [field.attributes.type, field.attributes.autocomplete];
  buttons(box, "Unlock")[0].fire("click"); await settle();
  result.emptyRequests = calls.filter(c => c.method === "POST").length;
  field.value = "a wrong one";
  buttons(box, "Unlock")[0].fire("click"); await settle();
  result.wrong = [calls.filter(c => c.method === "POST").length, field.value, box.textContent.includes("wrong primary password"), buttons(box, "Unlock").length];
  field.value = "the right one";
  buttons(box, "Unlock")[0].fire("click"); await settle();
  const sent = calls.filter(c => c.method === "POST").slice(-1)[0];
  result.sent = [sent.path, JSON.parse(sent.body)];
  result.urls = calls.map(c => c.path).filter(p => p.includes("right one") || p.includes("wrong one")).length;
  result.done = box.textContent.includes("Secrets unlocked on ct1: do it again.");
  // two refusals on one page (two hosts): each has a field of its own, and its label is that field's
  const one = make("secrets-locked", "ct1"), two = make("secrets-locked", "ct2");
  main.append(one); main.append(two);
  buttons(one, "Unlock…")[0].fire("click"); buttons(two, "Unlock…")[0].fire("click");
  const labelFor = (root) => root.all().filter(n => n.tagName === "label").map(n => n.attributes.for)[0];
  result.ids = [fields(one)[0].attributes.id, fields(two)[0].attributes.id, labelFor(one), labelFor(two)];
  // a failure told as a toast (most actions of a page: failed(TITLE)): its Unlock… leads to that host's Secrets page
  const toastOf = (code, host) => vm.runInContext(`failed("Could not resume web")(new ApiError(502, "sandbox-ai resume on ct2: exit status 1: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock", null, ${JSON.stringify(code)}, { host: ${JSON.stringify(host)} }))`, context);
  const lockedToast = toastOf("secrets-locked", "ct2");
  result.toast = [lockedToast.textContent.includes("The secrets on ct2 are locked"), buttons(lockedToast, "Unlock…").length, buttons(toastOf("command-failed", "ct2"), "Unlock…").length];
  buttons(lockedToast, "Unlock…")[0].fire("click"); await settle();
  result.toastLed = vm.runInContext("[state.host, state.page]", context);
  result.noHost = make("secrets-locked", null).all().filter(n => n.tagName === "button").map(n => n.textContent);
  result.other = ["command-failed", "busy", "timeout"].map(code => make(code, "ct1").all().filter(n => n.tagName === "button").length);
  vm.runInContext('setLanguage("de")', context);
  result.german = vm.runInContext('errorText(new ApiError(502, "x", null, "secrets-locked", { host: "ct1" }))', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_locked_refusal_has_unlock_in_its_notice_with_a_hidden_field_and_the_password_in_the_body_only(tmp_path):
    result = run_driver(tmp_path, DRIVER, "unlock-offer")
    assert result["text"].startswith("The secrets on ct1 are locked (encrypted with the primary password): unlock them")
    assert result["buttons"] == ["Unlock…"]
    assert result["field"] == ["password", "new-password"] and result["emptyRequests"] == 0
    assert result["wrong"] == [1, "", True, 1], "a wrong password: said, the field cleared, tried again"
    assert result["sent"] == ["/api/hosts/ct1/vault/unlock", {"password": "the right one", "for": "8h"}]
    assert result["urls"] == 0 and result["done"] is True
    first, second, first_label, second_label = result["ids"]
    assert first != second and (first_label, second_label) == (first, second), (
        "a label pressed must never put the cursor into another host's password field")
    assert result["toast"] == [True, 1, 0] and result["toastLed"] == ["ct2", "secrets"], (
        "review 0.2.81 d: a failure shown as a toast had no way to the unlock")
    assert result["noHost"] == ["Unlock…"], "no host in the refusal: the page's own"
    assert result["other"] == [0, 0, 0]
    assert result["german"].startswith("Die Geheimnisse auf ct1 sind gesperrt")
