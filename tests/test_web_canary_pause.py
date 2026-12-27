"""The web interface and a sandbox a canary paused (dead-end audit r5: U1, U2): no route lets it run on with the
usual confirmation - the host's sandbox-ai refuses (fixes.canary_gate; tests/test_canary_pause_rule.py), the service
says so with the code canary-paused, and the page asks in a dialog of its own that names the canary and what it
met, then sends the one explicit answer: POST .../canaries/NAME/resume {"canary": true}. Through the service's real
routes (FakeRunner answers as that host's sandbox-ai, with the words the real refusal has) and the page's own JS."""
import importlib.util
import json
from pathlib import Path
import shutil

import pytest

from test_web import FAKE_DOM, FakeRunner, logged_in, run_driver, w  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
WHAT = "the canary aws-key was read by cat (pid 41)"


@pytest.fixture
def two_hosts(logged_in):
    hosts = w.module("hosts")
    hosts.save({name: hosts.check(name, {"ssh": f"root@192.0.2.{n}"}) for n, name in ((10, "ct1"), (11, "ct2"))})
    return logged_in


def refusal(tmp_path, name="web"):
    """What the launcher's gate says for a start a canary paused - its own words, never a copy of them."""
    spec = importlib.util.spec_from_file_location("fixes_for_web_canary", ROOT / "sandbox" / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    (tmp_path / "paused").write_text(f"canary\n{WHAT}\n")
    with pytest.raises(ValueError) as refused:
        fixes.canary_gate(tmp_path, name, terminal=False)
    return str(refused.value)


# --- U1, U2: the routes that would let it run on ------------------------------------------------------------------

@pytest.mark.parametrize("path, body, words, as_json", [
    ("/api/hosts/ct1/starts/web/resume", {}, ("resume",), False),
    ("/api/hosts/ct1/starts/web/resume", {"restart": True, "confirm": True}, ("resume",), False),
    ("/api/hosts/ct1/mcp/demo/attach", {"start": "web", "restart": True, "confirm": True}, ("mcp",), True),
    ("/api/hosts/ct1/mode/web", {"mode": "high", "confirm": True}, ("mode",), False),
])
def test_a_route_for_a_canary_paused_start_is_refused_with_its_own_code(two_hosts, tmp_path, path, body, words,
                                                                        as_json):
    said = refusal(tmp_path)
    two_hosts.runner.answers[words] = (1, json.dumps({"ok": False, "error": said, "refused": said,
                                                      "code": "canary-paused", "resume": "web"}) + "\n", "") \
        if as_json else (1, "", f"sandbox-ai {words[0]}: {said}\n")
    status, out = two_hosts("POST", path, body)
    assert status == 409 and out.get("code") == "canary-paused", out
    assert out["params"]["host"] == "ct1" and out["params"]["name"] == "web" and out["params"]["what"] == WHAT, out
    assert "sandbox-ai canaries resume" not in out["error"], "no command to type: the page asks and answers"


def test_the_canarys_answer_needs_its_own_flag(two_hosts):
    """The generic confirmation is not the answer to a canary: {"canary": true} is."""
    two_hosts.runner.answers[("canaries",)] = (0, "web continues (a canary had paused it)\n", "")
    for body in ({}, {"confirm": True}, {"canary": "yes"}):
        status, out = two_hosts("POST", "/api/hosts/ct1/canaries/web/resume", body)
        assert status == 400 and out.get("confirm") == "canary-resume", (body, out)
    status, out = two_hosts("POST", "/api/hosts/ct1/canaries/web/resume", {"canary": True})
    assert status == 200 and "continues" in out["output"], out


def test_the_code_is_read_from_the_refusal_before_any_other(tmp_path):
    said = refusal(tmp_path, "paus1")
    code, params = w.failure_code(["resume", "paus1"], 1, f"sandbox-ai resume: {said}")
    assert code == "canary-paused" and params["name"] == "paus1" and params["what"] == WHAT and params["http"] == 409
    (tmp_path / "paused").write_text("canary\n")  # (a canary that said nothing more)
    code, params = w.failure_code(["mode", "paus1", "high"], 1, f"sandbox-ai mode: {refusal_plain(tmp_path)}")
    assert code == "canary-paused" and params["name"] == "paus1" and params["what"] == ""
    assert w.failure_code(["resume", "paus1"], 1, "sandbox-ai resume: paus1 is paused: add --restart") is None


def refusal_plain(tmp_path):
    spec = importlib.util.spec_from_file_location("fixes_for_web_canary2", ROOT / "sandbox" / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    return str(fixes.canary_refusal(tmp_path, "paus1"))


# --- the page: its own dialog, the canary named, then the same again --------------------------------------------

OFFER_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  let running = false;
  answer = (method, path, body) => {
    sent.push([path.replace("/api/hosts/ct1/", ""), typeof body === "string" ? JSON.parse(body) : (body || null)]);
    if (path.endsWith("/canaries/web/resume")) { if (!sent[sent.length - 1][1] || sent[sent.length - 1][1].canary !== true) return { __status: 400 }; running = true; return { output: "" }; }
    if (path.endsWith("/starts/web/resume")) return running ? { output: "" } : { __status: 409, __error: "web is paused by a canary", __code: "canary-paused", __params: { host: "ct1", name: "web", what: "__WHAT__" } };
    return { __status: 404 };
  };
  let caught = null;
  try { await vm.runInContext('api("POST", hostPath("/starts/web/resume", "ct1"), { restart: true, confirm: true })', context); } catch (e) { caught = e; }
  context.__e = caught;
  const box = vm.runInContext('errorNotice(__e)', context);
  document.body.append(box);
  result.text = box.textContent;
  const button = (label) => box.all().find(n => n.tagName === "button" && n.textContent === label && !n.hidden);
  button("Answer the canary…").fire("click");
  await settle();
  result.asked = box.textContent;
  result.before = sent.length;
  button("Yes, let it go on").fire("click");
  await settle();
  result.sent = sent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_asks_with_the_canary_named_and_sends_the_same_again(tmp_path):
    result = run_driver(tmp_path, OFFER_DRIVER.replace("__WHAT__", WHAT), "canary-offer")
    assert result["text"].startswith("web on ct1 is paused by a canary"), result
    assert "A canary paused web on ct1" in result["asked"] and WHAT in result["asked"], result
    assert result["before"] == 1, "nothing is sent before the answer"
    assert result["sent"][1] == ["canaries/web/resume", {"canary": True}], result
    assert result["sent"][2] == ["starts/web/resume", {"restart": True, "confirm": True}], result


ROW_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "none"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  answer = (method, path, body) => { sent.push([method, path.replace("/api/hosts/ct1/", ""), typeof body === "string" ? JSON.parse(body) : (body || null)]); return { output: "" }; };
  const main = vm.runInContext('el("div", {})', context);
  document.body.append(main);
  const s = { name: "web", host: "ct1", state: "paused", kind: "session", keep: true, paused_by: "canary", canary: "__WHAT__", agent: "claude" };
  const row = vm.runInContext('startRow', context)(s, [s], main, false);
  document.body.append(row);
  result.row = row.textContent;
  const button = (label) => row.all().find(n => n.tagName === "button" && (n.textContent === label || n.getAttribute("aria-label") === label || n.getAttribute("title") === label) && !n.hidden);
  result.labels = row.all().filter(n => n.tagName === "button").map(n => n.textContent || n.getAttribute("aria-label"));
  const resume = row.all().find(n => n.tagName === "button" && /Resume/.test(n.textContent || n.getAttribute("aria-label") || ""));
  resume.fire("click");
  await settle();
  result.asked = row.textContent;
  result.before = sent.filter(x => x[0] === "POST").length;
  button("Yes, let it go on").fire("click");
  await settle();
  result.sent = sent.filter(x => x[0] === "POST");
  const plain = Object.assign({}, s, { paused_by: undefined, canary: undefined });
  const other = vm.runInContext('startRow', context)(plain, [plain], main, false);
  result.plain = other.textContent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_starts_row_says_who_paused_it_and_its_resume_asks(tmp_path):
    result = run_driver(tmp_path, ROW_DRIVER.replace("__WHAT__", WHAT), "canary-row")
    assert "paused by a canary" in result["row"] and "paused by a canary" not in result["plain"], result
    assert "A canary paused web on ct1" in result["asked"] and WHAT in result["asked"], result
    assert result["before"] == 0, "the row's Resume sends nothing before the answer"
    assert result["sent"] == [["POST", "canaries/web/resume", {"canary": True}]], result


def test_every_resume_button_of_the_page_knows_the_canary():
    """The three buttons the audit named (Resume, Resume and open, Resume and go on) and the Canaries page's own."""
    text = (ROOT / "sandbox" / "web" / "app.js").read_text()
    assert text.count("canaryAsk(") >= 5, "the row's Resume, Resume and open, the offer, the Canaries page + itself"
    assert "{ confirm: true }); toast(\"success\", t(\"{name} on {host} resumed\"" not in text
    for line in text.splitlines():
        if "/canaries/" in line and "/resume" in line and "api(" in line:
            assert "canary: true" in line, line[:200]


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_the_new_words_are_in_every_language(language):
    table = (ROOT / "sandbox" / "web" / ("i18n.js" if language == "de" else f"lang/{language}.js")).read_text()
    for words in ("Answer the canary…", "Yes, let it go on", "paused by a canary"):
        assert f'"{words}"' in table, (language, words)


# --- live round 6: G2 (stopped with the canary unanswered), G7 (the answer goes to the session's host) -------------

def stopped_refusal(tmp_path, name="web", action="start it again"):
    spec = importlib.util.spec_from_file_location("fixes_for_web_canary3", ROOT / "sandbox" / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    fixes.canary_keep(tmp_path, WHAT)  # (the mark a stop leaves: no paused file)
    with pytest.raises(ValueError) as refused:
        fixes.canary_gate(tmp_path, name, action, terminal=False)
    assert " was paused by a canary " in str(refused.value)
    return str(refused.value)


def test_a_resume_of_a_stopped_start_with_the_canarys_mark_is_the_pages_question(two_hosts, tmp_path):
    said = stopped_refusal(tmp_path)
    two_hosts.runner.answers[("resume",)] = (1, "", f"sandbox-ai resume: {said}\n")
    for body in ({}, {"confirm": True}, {"restart": True, "confirm": True}):
        status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/resume", body)
        assert status == 409 and out.get("code") == "canary-paused", out
        assert out["params"]["host"] == "ct1" and out["params"]["name"] == "web" and out["params"]["what"] == WHAT


@pytest.mark.parametrize("move", [False, True])
def test_a_transfer_of_a_hosts_canary_paused_session_names_that_host(two_hosts, tmp_path, move):
    """G7 (and G1 in the web): the relayed copy or move runs on this machine, the session is on ct1 - the refusal's
    host is ct1, so the page's answer goes to /api/hosts/ct1/canaries/web/resume and the transfer is sent again."""
    said = refusal(tmp_path) if move else stopped_refusal(tmp_path, action="copy it")
    command = "move" if move else "copy"
    two_hosts.runner.answers[("session", command)] = (
        1, f"sandbox-ai session {command}: web could not be exported on ct1:\n  sandbox-ai session: {said}\n"
           "  answer the canary there: sandbox-ai hosts run ct1 -- canaries resume web\n", "")
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "move": move, "confirm": True})
    assert status == 409 and out.get("code") == "canary-paused", out
    assert out["params"]["host"] == "ct1" and out["params"]["name"] == "web", out["params"]
    assert "hosts run" not in out["error"] and "canaries resume" not in out["error"], out["error"]


STOPPED_ROW_DRIVER = ROW_DRIVER.replace('state: "paused"', 'state: "stopped"')


@NODE
def test_a_stopped_row_keeps_the_canary_and_its_resume_asks_first(tmp_path):
    result = run_driver(tmp_path, STOPPED_ROW_DRIVER.replace("__WHAT__", WHAT), "canary-stopped-row")
    assert "stopped; a canary had paused it" in result["row"], result
    assert "a canary had paused it" not in result["plain"], result
    assert "A canary paused web on ct1" in result["asked"] and WHAT in result["asked"], result
    assert result["before"] == 0, "the row's Resume sends nothing before the answer"
    assert result["sent"][0] == ["POST", "canaries/web/resume", {"canary": True}], result


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_the_stopped_words_are_in_every_language(language):
    table = (ROOT / "sandbox" / "web" / ("i18n.js" if language == "de" else f"lang/{language}.js")).read_text()
    assert '"stopped; a canary had paused it"' in table, language
