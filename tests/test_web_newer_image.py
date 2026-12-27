"""The web interface and a session on an older image (user 2026-12-26: "wann wird ein neues claude image generell
genommen? im idealfall immer wenn ein neues vorhanden ist"): `list --json` marks it ("older_image": true; never
restarted unasked), its row on the Sessions page and on the Terminals page says "newer image" and has Restart with
it - asked first, then POST .../starts/NAME/resume {"restart": true, "confirm": true} on the session's host; one a
canary paused is the canary's question first. Settings: images_refresh (daily, off) is a default the page sets.
Through the page's own JS (FAKE_DOM) and the service's real routes."""
import json
from pathlib import Path
import shutil

import pytest

from test_web import FAKE_DOM, logged_in, run_driver, w  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

ROW_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "none"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  answer = (method, path, body) => { sent.push([method, path.replace("/api/hosts/ct1/", ""), typeof body === "string" ? JSON.parse(body) : (body || null)]); return { output: "" }; };
  const main = vm.runInContext('el("div", {})', context);
  document.body.append(main);
  const labels = (row) => row.all().filter(n => n.tagName === "button").map(n => n.textContent || n.getAttribute("aria-label"));
  const press = async (row, label) => { row.all().find(n => n.tagName === "button" && (n.textContent === label || n.getAttribute("aria-label") === label) && !n.hidden).fire("click"); await settle(); };
  const s = __START__;
  const row = vm.runInContext('startRow', context)(s, [s], main, false);
  document.body.append(row);
  result.row = row.textContent;
  result.labels = labels(row);
  await press(row, "Restart with it");
  result.asked = row.textContent;
  result.before = sent.filter(x => x[0] === "POST" && /resume$/.test(x[1])).length;
  await press(row, __YES__);
  result.sent = sent.filter(x => x[0] === "POST" && !/fix-plan$/.test(x[1]));
  const plain = Object.assign({}, s, { older_image: undefined });
  const other = vm.runInContext('startRow', context)(plain, [plain], main, false);
  result.plain = other.textContent;
  result.plainLabels = labels(other);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


def driver(start, yes):
    return ROW_DRIVER.replace("__START__", json.dumps(start)).replace("__YES__", json.dumps(yes))


RUNNING = {"name": "web", "host": "ct1", "state": "running", "kind": "session", "keep": True, "agent": "claude",
           "older_image": True, "attachable": True}


@NODE
def test_the_sessions_row_says_newer_image_and_restart_with_it_restarts_it_on_its_host(tmp_path):
    result = run_driver(tmp_path, driver(RUNNING, "Yes, restart it"), "newer-row")
    assert "newer image" in result["row"] and "newer image" not in result["plain"], result
    assert "Restart with it" in result["labels"] and "Restart with it" not in result["plainLabels"], result
    assert "Restart web on ct1 with the newer image?" in result["asked"], result
    assert result["before"] == 0, "nothing is restarted before the answer"
    assert result["sent"] == [["POST", "starts/web/resume", {"restart": True, "confirm": True}]], result


@NODE
def test_a_canary_paused_session_on_an_older_image_answers_the_canary_first(tmp_path):
    paused = {**RUNNING, "state": "paused", "paused_by": "canary", "canary": "the canary aws-key was read by cat"}
    result = run_driver(tmp_path, driver(paused, "Yes, let it go on"), "newer-canary")
    assert "A canary paused web on ct1" in result["asked"], result
    assert result["sent"][0] == ["POST", "canaries/web/resume", {"canary": True}], result


TERMINALS_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "terminals"; state.hosts = [{ name: "ct1", kind: "ssh" }]; state.terminals = [];', context);
  answer = (method, path, body) => path.endsWith("/starts") ? [__START__] : { output: "" };
  const main = vm.runInContext('el("div", {})', context);
  const box = vm.runInContext('el("details", { class: "terminal-starts" }, el("summary", {}, ""), el("div", { class: "terminal-starts-list" }))', context);
  main.append(box);
  document.body.append(main);
  await vm.runInContext('refreshTerminalStarts', context)(main, false);
  result.text = box.textContent;
  result.labels = box.all().filter(n => n.tagName === "button").map(n => n.textContent || n.getAttribute("aria-label"));
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_terminals_row_of_a_session_on_an_older_image_offers_restart_with_it(tmp_path):
    result = run_driver(tmp_path, TERMINALS_DRIVER.replace("__START__", json.dumps(RUNNING)), "newer-terminals")
    assert "newer image" in result["text"] and "Restart with it" in result["labels"], result


def test_images_refresh_is_a_default_the_page_sets(logged_in):
    """POST /api/hosts/HOST/defaults {key: images_refresh}: daily or off only, sent to the host's `defaults set`."""
    logged_in.runner.answers[("defaults",)] = (0, "", "")
    status, out = logged_in("POST", "/api/hosts/local/defaults", {"key": "images_refresh", "value": "sometimes", "confirm": True})
    assert status == 400, out
    status, out = logged_in("POST", "/api/hosts/local/defaults", {"key": "images_refresh", "value": "off", "confirm": True})
    assert status == 200, out
    assert ("local", ["defaults", "set", "images_refresh", '"off"']) in logged_in.runner.calls, logged_in.runner.calls


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_the_new_words_are_in_every_language(language):
    table = (ROOT / "sandbox" / "web" / ("i18n.js" if language == "de" else f"lang/{language}.js")).read_text()
    for words in ("newer image", "Restart with it", "Restart {name} on {host} with the newer image? What runs in it "
                  "now ends; its conversation goes on.", "Images in use"):
        assert f'"{words}"' in table, (language, words)


UPDATES_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "doctor"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  answer = (method, path, body) => {
    sent.push([method, path.replace("/api/hosts/ct1/", ""), typeof body === "string" ? JSON.parse(body) : (body || null)]);
    if (path.endsWith("/update-mode")) return { mode: "notify", chosen: false, images: { setting: "daily", failed: { "localhost/claude-sandbox:latest": { time: 0, error: "no space left" } }, built: {}, waiting: [] } };
    return { items: [] };
  };
  const main = vm.runInContext('el("div", {})', context);
  document.body.append(main);
  await vm.runInContext('updatesSection', context)(main, "ct1", () => true);
  result.text = main.textContent;
  const select = main.all().find(n => n.tagName === "select" && n.getAttribute("id") === "images-refresh");
  select.value = "off";
  const set = main.all().filter(n => n.tagName === "button" && n.textContent === "Set…")[1];
  set.fire("click");
  await settle();
  result.asked = main.textContent;
  main.all().find(n => n.tagName === "button" && n.textContent === "Yes, set it").fire("click");
  await settle();
  result.sent = sent.filter(x => x[0] === "POST");
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_updates_card_sets_images_refresh_and_says_a_failed_build_first(tmp_path):
    result = run_driver(tmp_path, UPDATES_DRIVER, "newer-updates")
    text = result["text"]
    assert "localhost/claude-sandbox:latest could not be built in the background: no space left" in text, text
    assert text.index("could not be built") < text.index("Images in use"), "the error first"
    assert "Set the images in use on ct1 to off?" in result["asked"], result
    assert result["sent"] == [["POST", "defaults", {"key": "images_refresh", "value": "off", "confirm": True}]], result


WHAT_DRIVER = FAKE_DOM + r"""
(async () => {
  const what = vm.runInContext('outdatedWhat', context);
  console.log(JSON.stringify({ failed: what({ kind: "image", name: "claude", code: "image-rebuild", params: {}, build_failed: "no space left" }),
                               plain: what({ kind: "image", name: "claude", code: "image-rebuild", params: {} }) }));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_an_outdated_image_whose_background_build_failed_says_so(tmp_path):
    result = run_driver(tmp_path, WHAT_DRIVER, "newer-what")
    assert result["failed"].endswith("; its background build failed: no space left"), result
    assert "background" not in result["plain"], result
