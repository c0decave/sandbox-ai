"""The web interface's To host… card run again (review 3 of the session copy/move, 2026-12-25).

- The folders are planned as the copy will run - with "Replace a session of that name there" - so the target answers
  with the place the first run made, not a second folder beside it (X9).
- A session of that name on the target: before, the command's words in a red box and nothing to press. Now a refusal
  the page can fix (session-taken): "Replace it on HOST" right there - the box is ticked and the same copy or move
  runs - while the name's field takes another name."""
import json

from test_web import FAKE_DOM, logged_in, run_driver, w  # noqa: F401
from test_web_session_transfer import NODE, PLAN, ran, two_hosts  # noqa: F401

TAKEN = ("sandbox-ai session copy: nothing was copied: ct2 has a session web already (stopped): choose another name "
         "there (--as NAME), or replace it (--replace: it is deleted there first, its HOME there too)\n")


def test_the_plan_is_asked_with_replace_when_the_copy_will_replace(two_hosts):
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer-plan",
                            {"to": "ct2", "with_workspace": True, "replace": True})
    assert status == 200 and ran(two_hosts) == [("local", ["session", "copy", "ct1:web", "ct2", "--with-workspace",
                                                           "--replace", "--plan-folders"])]


def test_a_session_of_that_name_on_the_target_is_a_refusal_the_page_can_fix(two_hosts):
    two_hosts.runner.answers[("session", "copy")] = (1, "", TAKEN)
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "confirm": True})
    assert status == 409 and out["code"] == "session-taken", out
    assert out["params"] == {"host": "ct2", "name": "web"}, out
    # (said of another host than the target: the command's words, as they are - a host's words are data)
    two_hosts.runner.answers[("session", "copy")] = (1, "", TAKEN.replace("ct2 has", "evil has"))
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "confirm": True})
    assert out.get("code") != "session-taken", out
    # to this machine: the import here says it in its own words
    two_hosts.runner.answers[("session", "copy")] = (
        1, "", "sandbox-ai session copy: nothing was copied: this machine has a session web already (running): "
               "choose another name there (--as NAME), or replace it (--replace: ...)\n")
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "local", "confirm": True})
    assert out["code"] == "session-taken" and out["params"]["host"] == "local", out


AGAIN_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }, { name: "ct2", kind: "ssh" }, { name: "local", kind: "local" }];', context);
  const sent = [];
  answer = (method, path, body) => {
    const b = JSON.parse(body || "{}");
    sent.push([path.split("/").pop(), b]);
    if (path.endsWith("/transfer-plan")) {
      return { folders: [b.replace ? { path: "/mnt/ext/w", there: "/home/u/w", action: "map", sure: true, again: true, why: "the place an earlier run of this made: its files there are replaced" }
                                   : { path: "/mnt/ext/w", there: "/home/u/w-2", action: "map", sure: false, why: "/home/u/w there has files" }] };
    }
    if (path.endsWith("/transfer")) {
      if (!b.replace) return { __status: 409, __error: "ct2 has a session web already", __code: "session-taken", __params: { host: "ct2", name: "web" } };
      return { output: "web of ct1 runs on ct2 as web" };
    }
    return { __status: 404 };
  };
  const main = vm.runInContext('el("div", {})', context);
  document.body.append(main);
  const card = vm.runInContext('transferCard', context)(main, { name: "web", host: "ct1", state: "running" });
  await settle();
  card.all().find(n => n.id === "transfer-target").value = "ct2";
  const buttons = () => card.all().filter(n => n.tagName === "button");
  const named = text => buttons().find(n => n.textContent === text);
  const field = () => card.all().find(n => n.tagName === "input" && (n.className || "").includes("mono") && n.id !== "transfer-name");
  result.first = field().value;
  named("Copy").fire("click"); await settle();
  named("Yes, copy").fire("click"); await settle();
  result.offered = buttons().map(n => n.textContent).filter(x => /Replace it on ct2/.test(x));
  result.said = card.textContent.includes("ct2 has a session web already");
  named("Replace it on ct2").fire("click"); await settle();
  const box = card.all().find(n => n.id === "transfer-replace");
  result.ticked = box.checked === true;
  result.planned = sent.filter(x => x[0] === "transfer-plan").pop()[1].replace === true;
  result.place = field().value;
  const transfers = sent.filter(x => x[0] === "transfer");
  result.transfers = transfers.map(x => [x[1].replace, x[1].map]);
  result.done = card.textContent.includes("web of ct1 runs on ct2 as web");
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_card_offers_the_replacement_and_goes_into_the_place_the_first_run_made(tmp_path):
    result = run_driver(tmp_path, AGAIN_DRIVER, "again")
    assert result["first"] == "/home/u/w-2" and result["offered"] == ["Replace it on ct2"] and result["said"], result
    assert result["ticked"] is True and result["planned"] is True and result["place"] == "/home/u/w", result
    assert result["transfers"] == [[False, [["/mnt/ext/w", "/home/u/w-2"]]], [True, [["/mnt/ext/w", "/home/u/w"]]]]
    assert result["done"] is True, result


def test_a_start_that_failed_after_the_import_is_said_whole(two_hosts):
    """Review 2's note, seen live 2026-12-25: the last 600 characters began in the middle of the start's log - that
    the session is there, imported, was cut away."""
    said = ("sandbox-ai session copy: warning: its HOME was made on a machine of another processor\n"
            "sandbox-ai session copy: web was imported on this machine as web, but its start there failed (exit 1):\n"
            + "".join(f"  agent-sandbox: line {n} of what the start said, as long as such lines are\n"
                      for n in range(14))
            + "  start it there: sandbox-ai resume web\n")
    two_hosts.runner.answers[("session", "copy")] = (1, "", said)
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "local", "confirm": True})
    # (Start it there on the page: transfer_finish, copy review 2026-12-29 C6)
    assert status == 502 and out["code"] == "imported-not-started", out
    assert out["params"] == {"host": "local", "name": "web"}, out
    assert "web was imported on this machine as web, but its start there failed" in out["error"], out["error"]
    assert out["error"].rstrip().endswith("start it there: sandbox-ai resume web"), out["error"]
    assert len(out["error"]) < 4200
