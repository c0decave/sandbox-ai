"""The web interface copies or moves a session to another host (0.2.87; before: only the CLI and the app could - round
3 of the dead-end audit). Both routes run `sandbox-ai session copy|move` on the service's machine, which relays between
the hosts: the plan of where its folders go on the target (asked of that host, nothing sent) and the transfer itself,
confirmed, with the places the page showed as --map and --fix for what the target lacks."""
import json
import shutil

import pytest

from test_web import FAKE_DOM, FakeRunner, logged_in, run_driver, w  # noqa: F401

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

PLAN = {"host": "ct2", "home": "/home/u", "known": True, "folders": [
    {"path": "/mnt/ext/w", "role": "workspace", "there": "/home/u/w", "action": "map", "sure": True,
     "why": "/mnt, the nearest folder that exists, is not writable by you"}]}


@pytest.fixture
def two_hosts(logged_in):
    hosts = w.module("hosts")
    hosts.save({name: hosts.check(name, {"ssh": f"root@192.0.2.{n}"}) for n, name in ((10, "ct1"), (11, "ct2"))})
    logged_in.runner.answers[("session", "copy")] = (0, json.dumps(PLAN), "")
    logged_in.runner.answers[("session", "move")] = (0, "sandbox-ai session move: web of ct1 runs on ct2 as web\n", "")
    return logged_in


def ran(call):
    return [c for c in call.runner.calls if c[1][:1] == ["session"]]


def test_the_plan_of_the_folders_is_asked_through_this_machine_and_changes_nothing(two_hosts):
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer-plan",
                            {"to": "ct2", "with_workspace": True, "map": [["/a", "/b"]], "as": "web-2"})
    assert status == 200 and out["folders"][0]["there"] == "/home/u/w", out
    assert ran(two_hosts) == [("local", ["session", "copy", "ct1:web", "ct2", "--as", "web-2", "--map=/a=/b",
                                         "--with-workspace", "--plan-folders"])]
    two_hosts.runner.calls.clear()
    status, out = two_hosts("POST", "/api/hosts/local/starts/web/transfer-plan", {"to": "ct2"})
    assert status == 200 and ran(two_hosts) == [("local", ["session", "copy", "web", "ct2", "--plan-folders"])]


def test_a_move_is_confirmed_and_runs_once_with_the_places_shown(two_hosts):
    body = {"to": "ct2", "move": True, "map": [["/mnt/ext/w", "/home/u/w"]], "with_workspace": True,
            "replace": True, "delete_source": True}
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", body)
    assert status == 400 and out["confirm"] == "session-transfer" and ran(two_hosts) == []
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {**body, "confirm": True})
    assert status == 200 and "runs on ct2" in out["output"], out
    assert ran(two_hosts) == [("local", ["session", "move", "ct1:web", "ct2", "--map=/mnt/ext/w=/home/u/w",
                                         "--with-workspace", "--replace", "--delete-source", "--fix"])]


def test_a_host_session_goes_to_this_machine_and_a_local_one_only_to_a_host(two_hosts):
    two_hosts.runner.answers[("session", "copy")] = (0, "sandbox-ai session copy: web of ct1 is here as web\n", "")
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "local", "confirm": True})
    assert status == 200 and ran(two_hosts) == [("local", ["session", "copy", "ct1:web", "local", "--fix"])]
    two_hosts.runner.calls.clear()
    for host, body in (("local", {"to": "local"}), ("ct1", {"to": "ct1"}), ("ct1", {"to": "-x"}), ("ct1", {}),
                       ("ct1", {"to": "ct2", "map": [["rel", "/x"]]}), ("ct1", {"to": "ct2", "map": [["/a=b", "/x"]]}),
                       ("ct1", {"to": "ct2", "as": "../x"}), ("ct1", {"to": "ct2", "delete_source": True})):
        status, out = two_hosts("POST", f"/api/hosts/{host}/starts/web/transfer", {**body, "confirm": True})
        assert status == 400, (host, body, out)
    assert ran(two_hosts) == [], "nothing ran for a request that is refused"


def test_what_the_command_refused_is_said_with_its_words(two_hosts):
    two_hosts.runner.answers[("session", "copy")] = (
        1, "", "sandbox-ai session copy: nothing was copied: a session web is on ct2 already\n")
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "confirm": True})
    assert status == 502 and "a session web is on ct2 already" in out["error"], out


def test_the_targets_folders_are_listed_by_the_target_itself_and_nothing_is_made(two_hosts):
    """The card's "Choose…": the folders at a place on the target, asked of that host (session import - --place with
    {"list"}), for a host's session to this machine of this machine."""
    listing = {"path": "/home/u", "parent": "/home", "folders": ["proj", "w"], "more": False, "problem": None}
    two_hosts.runner.answers[("session", "import")] = (0, json.dumps({"home": "/home/u", "folders": [],
                                                                      "listing": listing}), "")
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer-folders", {"to": "ct2", "path": "/home/u"})
    assert status == 200 and out == listing, out
    assert ran(two_hosts) == [("ct2", ["session", "import", "-", "--place", "--json"])]
    assert json.loads(two_hosts.runner.inputs[-1]) == {"folders": [], "list": "/home/u"}
    two_hosts.runner.calls.clear()
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer-folders", {"to": "local"})
    assert status == 200 and ran(two_hosts) == [("local", ["session", "import", "-", "--place", "--json"])]
    assert json.loads(two_hosts.runner.inputs[-1]) == {"folders": [], "list": ""}, "no path: that user's HOME"


def test_a_listing_that_is_refused_or_of_another_shape_runs_nothing_or_says_so(two_hosts):
    for body in ({"to": "ct1"}, {"to": "ct2", "path": "relative"}, {"to": "ct2", "path": "/a/../b"},
                 {"to": "ct2", "path": 7}, {"to": "nope"}):
        status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer-folders", body)
        assert status == 400, (body, out)
    assert ran(two_hosts) == []
    # (a host whose sandbox-ai is older answers the places without a listing: said, with the way on - its update)
    two_hosts.runner.answers[("session", "import")] = (0, json.dumps({"home": "/home/u", "folders": []}), "")
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer-folders", {"to": "ct2", "path": "/home/u"})
    assert status == 409 and out.get("code") == "host-too-old" and out["params"]["host"] == "ct2", out
    two_hosts.runner.answers[("session", "import")] = (0, json.dumps({"listing": {
        "path": "/home/u", "parent": "/home", "folders": ["ok", "<img src=x>", "a/b", 5], "problem": None}}), "")
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer-folders", {"to": "ct2", "path": "/home/u"})
    assert status == 200 and out["folders"] == ["ok", "<img src=x>"], "names are text for the page, never paths"


CHOOSE_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }, { name: "ct2", kind: "ssh" }, { name: "local", kind: "local" }];', context);
  const sent = [];
  let old = true;
  answer = (method, path, body) => {
    const b = JSON.parse(body || "{}");
    sent.push([path.split("/").pop(), b, path.split("/")[3]]);
    if (path.endsWith("/transfer-plan")) {
      const there = (b.map.find(m => m[0] === "/mnt/ext/w") || [null, "/home/u/w"])[1];
      return { folders: [{ path: "/mnt/ext/w", there, action: "map", sure: true, why: "/mnt is not writable by you" }] };
    }
    if (path.endsWith("/folder-browse")) {
      if (old) { old = false; return { __status: 409, __error: "sandbox-ai on ct2 does not know listing", __code: "host-too-old", __params: { host: "ct2", version: "", what: "listing" } }; }
      if (b.path === "/home/u/w") return { path: "/home/u", parent: "/home", missing: "/home/u/w", entries: [{ name: "proj", kind: "dir" }, { name: "<b>x</b>", kind: "dir" }], more: true, hidden: 0, problem: null };
      if (b.path === "/home/u/proj") return { path: "/home/u/proj", parent: "/home/u", entries: [], more: false, hidden: 0, problem: "Permission denied" };
      if (b.path === "/home/u") return { path: "/home/u", parent: "/home", entries: [{ name: "proj", kind: "dir" }], more: false, hidden: 0, problem: null };
      if (b.path === "/home") return { path: "/home", parent: "/", entries: [{ name: "u", kind: "dir" }], more: false, hidden: 0, problem: null };
      return { __status: 404 };
    }
    if (path.endsWith("/transfer")) return { output: "moved" };
    return { __status: 404 };
  };
  const main = vm.runInContext('el("div", {})', context);
  document.body.append(main);
  const card = vm.runInContext('transferCard', context)(main, { name: "web", host: "ct1", state: "running" });
  await settle();
  const buttons = () => card.all().filter(n => n.tagName === "button");
  const named = text => buttons().find(n => n.textContent === text);
  const field = () => card.all().find(n => n.tagName === "input" && (n.className || "").includes("mono") && n.id !== "transfer-name" && !(n.attributes["aria-label"] || "").startsWith("Path on"));
  result.proposed = field().value;
  card.all().find(n => n.id === "transfer-target").value = "ct2";  // (the fake select has no first option's value)
  named("Choose…").fire("click"); await settle();
  // (the target's sandbox-ai is older: its update is offered right there, never only said)
  result.older = card.textContent.includes("does not know") && buttons().some(n => /Update ct2 now/.test(n.textContent));
  named("Choose…").fire("click"); await settle();  // (closed)
  named("Choose…").fire("click"); await settle();  // (opened again: listed)
  result.asked = sent.filter(x => x[0] === "folder-browse").map(x => [x[2], x[1]]);
  result.names = buttons().map(n => n.textContent).filter(x => ["proj/", "<b>x</b>/", "Up", "Choose", "Cancel"].includes(x));
  result.markup = card.all().some(n => n.tagName === "b");
  result.more = card.textContent.includes("More entries than shown here");
  named("proj/").fire("click"); await settle();
  result.problem = card.textContent.includes("ct2 cannot read /home/u/proj: Permission denied");
  named("Choose").fire("click"); await settle();
  result.taken = field().value;
  result.replanned = sent.filter(x => x[0] === "transfer-plan").pop()[1].map;
  result.closed = !named("Choose");
  named("Choose…").fire("click"); await settle();
  named("Up").fire("click"); await settle();
  named("Up").fire("click"); await settle();
  result.up = sent.filter(x => x[0] === "folder-browse").map(x => x[1].path).slice(-3);
  named("Cancel").fire("click"); await settle();
  result.cancelled = !named("Choose") && field().value === "/home/u/proj";
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_card_lets_a_folder_of_the_target_be_chosen_for_a_place(tmp_path):
    """The card's Choose…: the target's folders in the one chooser of a path on a host (hostBrowser, 0.2.90), asked
    of the target itself; an older target's update offered right there."""
    result = run_driver(tmp_path, CHOOSE_DRIVER, "choose")
    assert result["proposed"] == "/home/u/w" and result["older"] is True, result
    assert result["asked"][-1] == ["ct2", {"files": False, "hidden": False, "path": "/home/u/w"}], result
    assert result["names"] == ["Up", "proj/", "<b>x</b>/", "Choose", "Cancel"] and result["markup"] is False, result
    assert result["more"] is True and result["problem"] is True, result
    assert result["taken"] == "/home/u/proj" and result["replanned"] == [["/mnt/ext/w", "/home/u/proj"]], result
    assert result["closed"] is True and result["up"] == ["/home/u/proj", "/home/u", "/home"], result
    assert result["cancelled"] is True, result


LACKS = ("sandbox-ai session copy: ct2 keeps no secret this start names\n"
         "sandbox-ai session copy: ct2 keeps no secret TOKEN (--secret-env TOKEN); ct1 does: sandbox-ai secrets send "
         "TOKEN ct2 --from ct1\n"
         "sandbox-ai session copy: ct2 keeps no secret OTHER (--secret OTHER); neither does ct1: sandbox-ai hosts run "
         "ct2 -- secrets set OTHER\n"
         "sandbox-ai session copy: nothing was started on ct2 - bring the secrets there, then copy again\n")


def test_secrets_the_target_lacks_are_a_refusal_the_page_can_fix(two_hosts):
    """Live, review 2: the web's copy of a session whose start names a secret ended with the command line's words
    ("sandbox-ai secrets send TOKEN ct2 --from ct1"): a command to type on another machine. The refusal names the
    target, the secrets and who keeps them: the page sends or asks for them there and copies again."""
    two_hosts.runner.answers[("session", "copy")] = (1, "", LACKS)
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "confirm": True})
    assert status == 409 and out["code"] == "secrets-missing", out
    assert out["params"] == {"host": "ct2", "names": "TOKEN, OTHER", "here": "TOKEN", "from": "ct1"}, out
    # this machine's own session: what it keeps itself is sent from here (no "from")
    two_hosts.runner.answers[("session", "copy")] = (1, "", LACKS.replace("ct1 does", "this machine does")
                                                     .replace("neither does ct1", "neither does this machine")
                                                     .replace(" --from ct1", ""))
    status, out = two_hosts("POST", "/api/hosts/local/starts/web/transfer", {"to": "ct2", "confirm": True})
    assert status == 409 and out["params"] == {"host": "ct2", "names": "TOKEN, OTHER", "here": "TOKEN", "from": ""}
    # another host's words about another machine are no such refusal
    two_hosts.runner.answers[("session", "copy")] = (1, "", LACKS.replace("ct2 keeps", "evil keeps"))
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "confirm": True})
    assert status == 502 and out.get("code") != "secrets-missing", out


def test_a_secret_is_sent_from_the_host_that_keeps_it_to_the_target(two_hosts):
    two_hosts.runner.answers[("secrets", "send")] = (0, "TOKEN sent from ct1 to ct2: TOKEN kept\n", "")
    body = {"host": "ct2", "from": "ct1"}
    status, out = two_hosts("POST", "/api/hosts/local/secrets/TOKEN/send", body)
    assert status == 400 and out["confirm"] == "secret-send", out
    status, out = two_hosts("POST", "/api/hosts/local/secrets/TOKEN/send", {**body, "confirm": True})
    assert status == 200, out
    assert [c for c in two_hosts.runner.calls if c[1][:2] == ["secrets", "send"]] == [
        ("local", ["secrets", "send", "TOKEN", "ct2", "--yes", "--from", "ct1"])]
    two_hosts.runner.calls.clear()
    status, out = two_hosts("POST", "/api/hosts/local/secrets/TOKEN/send", {"host": "local", "from": "ct1",
                                                                            "confirm": True})
    assert status == 200 and two_hosts.runner.calls[-1][1][:4] == ["secrets", "send", "TOKEN", "local"], out
    two_hosts.runner.calls.clear()
    for host, bad in (("ct1", {"host": "ct2", "from": "ct1"}), ("local", {"host": "ct2", "from": "ct2"}),
                      ("local", {"host": "ct2", "from": "local"}), ("local", {"host": "ct2", "from": "-x"}),
                      ("local", {"host": "local"})):
        status, out = two_hosts("POST", f"/api/hosts/{host}/secrets/TOKEN/send", {**bad, "confirm": True})
        assert status == 400, (host, bad, out)
    assert not [c for c in two_hosts.runner.calls if c[1][:2] == ["secrets", "send"]]


SECRETS_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }, { name: "ct2", kind: "ssh" }, { name: "local", kind: "local" }];', context);
  const sent = [];
  let lacking = true;
  answer = (method, path, body) => {
    const b = JSON.parse(body || "{}");
    sent.push([path.replace("/api/hosts/", ""), b]);
    if (path.endsWith("/transfer-plan")) return { folders: [] };
    if (path.endsWith("/transfer")) {
      if (lacking) return { __status: 409, __error: "ct2 keeps no secret TOKEN; ct1 does", __code: "secrets-missing", __params: { host: "ct2", names: "TOKEN, OTHER", here: "TOKEN", from: "ct1" } };
      return { output: "web of ct1 runs on ct2 as web" };
    }
    if (path === "/api/hosts/local/secrets/TOKEN/send") return { output: "sent" };
    if (path === "/api/hosts/ct2/secrets/OTHER") { lacking = false; return { output: "kept" }; }
    return { __status: 404 };
  };
  const main = vm.runInContext('el("div", {})', context);
  document.body.append(main);
  const card = vm.runInContext('transferCard', context)(main, { name: "web", host: "ct1", state: "running" });
  await settle();
  card.all().find(n => n.id === "transfer-target").value = "ct2";
  const named = text => card.all().filter(n => n.tagName === "button").find(n => n.textContent === text);
  named("Copy").fire("click"); await settle();
  named("Yes, copy").fire("click"); await settle();
  result.buttons = card.all().filter(n => n.tagName === "button").map(n => n.textContent);
  const field = card.all().find(n => n.tagName === "input" && /^secret-offer-/.test(n.id || ""));
  field.value = "fake-other-value";
  named("Keep on ct2 and go on").fire("click"); await settle();
  result.sent = sent.filter(x => /secrets/.test(x[0]));
  result.transfers = sent.filter(x => /transfer$/.test(x[0])).length;
  result.done = card.textContent.includes("web of ct1 runs on ct2 as web");
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_card_brings_the_lacking_secrets_to_the_target_and_copies_again(tmp_path):
    result = run_driver(tmp_path, SECRETS_DRIVER, "secrets")
    assert "Keep on ct2 and go on" in result["buttons"], result
    assert result["sent"] == [["local/secrets/TOKEN/send", {"host": "ct2", "confirm": True, "from": "ct1"}],
                              ["ct2/secrets/OTHER", {"secret": "fake-other-value"}]], result
    assert result["transfers"] == 2 and result["done"] is True, result


def test_locked_secrets_of_a_transfer_are_unlocked_on_the_host_that_holds_them(two_hosts):
    """The copy runs on this machine and says which host's store is locked: the page's Unlock… is for that host (the
    target's before anything is sent; the session's host's when its secret is sent from there)."""
    for said, host in (
            ("sandbox-ai session copy: the secrets on ct2 are locked (encrypted with its primary password) and its "
             "start names TOKEN: sandbox-ai hosts run ct2 -- secrets unlock - nothing was sent\n", "ct2"),
            ("sandbox-ai secrets: on ct1: the secrets are locked (encrypted with the primary password): sandbox-ai "
             "hosts run ct1 -- secrets unlock - TOKEN was not sent\n" + LACKS, "ct1"),
            ("sandbox-ai session copy: the secrets on evil are locked: sandbox-ai secrets unlock\n", "local")):
        two_hosts.runner.answers[("session", "copy")] = (1, "", said)
        status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "confirm": True})
        assert out["code"] == "secrets-locked" and out["params"]["host"] == host, (said, out)


def test_a_send_from_a_host_whose_store_is_locked_offers_the_unlock_of_that_host(two_hosts):
    two_hosts.runner.answers[("secrets", "send")] = (
        1, "", "sandbox-ai secrets: on ct1: the secrets are locked (encrypted with the primary password): sandbox-ai "
               "hosts run ct1 -- secrets unlock - TOKEN was not sent\n")
    status, out = two_hosts("POST", "/api/hosts/local/secrets/TOKEN/send", {"host": "ct2", "from": "ct1",
                                                                            "confirm": True})
    assert out["code"] == "secrets-locked" and out["params"]["host"] == "ct1", out
    two_hosts.runner.answers[("secrets", "send")] = (
        3, "", "sandbox-ai secrets: ct2 did not keep it: no primary password is set there, and its private files "
               "would hold the secret unencrypted. Set one there first (sandbox-ai hosts run ct2 -- secrets password "
               "set), or keep it unencrypted there (--plain), then send it again\n")
    status, out = two_hosts("POST", "/api/hosts/local/secrets/TOKEN/send", {"host": "ct2", "from": "ct1",
                                                                            "confirm": True})
    assert out["code"] == "no-primary-password" and out["params"]["host"] == "ct2", out


def test_an_older_sandbox_ai_at_either_end_gets_its_update_offered(two_hosts):
    for said, host in (
            ("sandbox-ai session copy: the sandbox-ai on ct1 is older and cannot send a session's state to another "
             "host: update it (sandbox-ai hosts update ct1), then copy it again - nothing was sent\n", "ct1"),
            ("sandbox-ai session copy: the sandbox-ai on ct2 is older and cannot take a session's state: update it "
             "(sandbox-ai hosts update ct2), or copy only its configuration (--config-only)\n", "ct2")):
        two_hosts.runner.answers[("session", "copy")] = (1, "", said)
        status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "confirm": True})
        assert status == 409 and out["code"] == "host-too-old" and out["params"]["host"] == host, out
    two_hosts.runner.answers[("session", "copy")] = (1, "", "sandbox-ai session copy: the sandbox-ai on evil is "
                                                            "older and cannot take a session's state\n")
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "confirm": True})
    assert out.get("code") != "host-too-old", out
