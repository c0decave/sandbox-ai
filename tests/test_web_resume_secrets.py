"""A resume on another host from the web page asks about the secrets the start names that the host lacks (review
2026-12-21 R1-9; the app asks and copies them, secret_copy): the service reads, before the resume there, which secrets
its saved options and the resume's own name (credrefs.start_secrets, names only) that host keeps none of; missing ones
are refused with the code secrets-missing, naming them, the host and the ones this machine keeps - no resume runs.
The page offers to send this machine's there (secrets send, the route the Secrets page uses) and resumes again."""
import json
import shutil

import pytest

from test_web import FAKE_DOM, logged_in, run_driver  # noqa: F401 - the fixture

SAVED = (0, json.dumps({"session": "web", "state": "stopped", "options": ["--secret-env", "GH_TOKEN=gh_token_x"]}), "")


def test_a_resume_on_a_host_that_lacks_a_secret_its_start_names_is_refused_naming_it(logged_in):
    logged_in.runner.answers[("session", "options")] = SAVED
    logged_in.runner.answers[("secrets", "list")] = (0, "NAME STORE\nother_secret file\n", "")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume", {})
    assert status == 409 and out["code"] == "secrets-missing", out
    assert out["params"]["host"] == "ct1" and out["params"]["names"] == "gh_token_x", out
    assert "gh_token_x" in out["error"] and "--secret-env GH_TOKEN=gh_token_x" in out["error"]
    assert not [args for host, args in logged_in.runner.calls if args[:1] == ["resume"]], "no resume ran"
    # The host keeps it: the resume runs as before.
    logged_in.runner.answers[("secrets", "list")] = (0, "NAME STORE\ngh_token_x file\n", "")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume", {})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["resume", "web"]), out


def test_a_start_that_names_no_secret_or_a_host_that_does_not_say_is_resumed_as_before(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume", {})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["resume", "web"])
    logged_in.runner.answers[("session", "options")] = SAVED
    logged_in.runner.answers[("secrets", "list")] = (255, "", "ssh: connect to host ct1 port 22: Connection refused")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume", {})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["resume", "web"]), out


PAGE_DRIVER = FAKE_DOM + r"""
const buttons = (root, text) => root.all().filter(n => n.tagName === "button" && n.textContent === text);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "local"; state.page = "starts"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct2", kind: "ssh", ssh: "root@ct2", port: 22 }];', context);
  let kept = false;
  const resumes = [], sent = [];
  answer = (method, path, body) => {
    if (path === "/api/hosts/local/secrets/gh_token_x/send") { sent.push(JSON.parse(body)); kept = true; return { output: "sent" }; }
    if (path === "/api/hosts/ct2/starts/web/resume") {
      resumes.push(JSON.parse(body));
      return kept ? { output: "resumed" } : { __status: 409, __error: "ct2 keeps no secret gh_token_x (--secret-env GH_TOKEN=gh_token_x)", __code: "secrets-missing", __params: { host: "ct2", names: "gh_token_x", here: "gh_token_x" } };
    }
    if (path.endsWith("/review")) return { review: null };
    if (path.endsWith("/again") || path.endsWith("/kept")) return { items: [] };
    return { __status: 404 };
  };
  const button = vm.runInContext('el("button", {}, "Resume")', context);
  main.append(button);
  await vm.runInContext('reviewThenResume', context)(main, { name: "web", host: "ct2" }, button);
  await settle();
  const box = document.getElementById("toasts");
  result.resumesBefore = resumes.length;
  result.said = box.textContent.includes("gh_token_x") && box.textContent.includes("ct2");
  const send = buttons(box, "Send from this machine");
  result.sendButtons = send.length;
  if (send.length) { send[0].fire("click"); await settle(); await settle(); }
  result.sent = sent;
  result.resumes = resumes.length;
  result.sameBody = JSON.stringify(resumes[0]) === JSON.stringify(resumes[resumes.length - 1]);
  result.resumed = box.textContent.includes("web on ct2 resumed");
  // kept nowhere here: said, nothing to send
  const notice_ = vm.runInContext('errorNotice(new ApiError(409, "x", null, "secrets-missing", { host: "ct2", names: "a_b", here: "" }))', context);
  result.noOffer = buttons(notice_, "Send from this machine").length === 0 && notice_.textContent.includes("a_b");
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_sends_the_missing_secret_from_this_machine_then_resumes_again(tmp_path):
    result = run_driver(tmp_path, PAGE_DRIVER, "resume-secrets")
    assert result["resumesBefore"] == 1 and result["said"] is True and result["sendButtons"] == 1, result
    assert result["sent"] == [{"host": "ct2", "confirm": True}], result
    assert result["resumes"] == 2 and result["sameBody"] is True and result["resumed"] is True, result
    assert result["noOffer"] is True, result
