"""The web page and live round 7 (a real remote host): the one chosen host (H6: the header's Host select went stale
after the Sessions page's Host filter changed, and the Images page asked another host than the header showed), and a
refusal's words that stay after its fix (low 4: the changed host key's error under "The new key ... is trusted").
In node, with the page's own JavaScript."""
from pathlib import Path
import re
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

ROOT = Path(__file__).resolve().parents[1]
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
APP = (ROOT / "sandbox" / "web" / "app.js").read_text()

HOSTS = '[{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "a@192.0.2.10" }, { name: "ct2", kind: "ssh", ssh: "a@192.0.2.11" }]'

HOST_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1";', context);
  answer = (method, path) => {
    if (path === "/api/hosts") return %s;
    if (path === "/api/policy") return { confirm: {}, order: { mode: [], telemetry: [] }, defaults: {} };
    if (path === "/api/starts" || path === "/api/starts/all") return { starts: [], errors: {}, seen: {}, age: {}, asking: [] };
    if (method === "GET") return [];
    return {};
  };
  const header = () => document.getElementById("header-host");
  const shown = () => [vm.runInContext("state.host", context), header() && header().value];
  await vm.runInContext("render()", context); await settle();
  result.first = shown();
  // the Sessions page's Host filter: another host
  const filter = document.getElementById("starts-host");
  filter.value = "ct2"; filter.fire("change", { target: filter }); await settle();
  result.filtered = shown();
  // another page then asks the host the header shows
  const before = calls.length;
  vm.runInContext('show("images")', context); await settle();
  result.images = [...new Set(calls.slice(before).map(c => c.path).filter(p => /^\/api\/hosts\/[^/]+\/images/.test(p)).map(p => p.split("/")[3]))];
  result.onImages = shown();
  // every host on the Sessions page: the chosen host stays, and so does the header
  vm.runInContext('show("starts")', context); await settle();
  const all = document.getElementById("starts-host");
  all.value = "all"; all.fire("change", { target: all }); await settle();
  result.all = shown();
  // an address that names a host (a link, the back button)
  vm.runInContext('useAddressHost({ page: "doctor", host: "ct1" }); show("doctor")', context); await settle();
  result.address = shown();
  // a button that leads to another host's page
  vm.runInContext('chooseHost("ct2"); show("llm")', context); await settle();
  result.button = shown();
  // the header itself
  header().value = "local"; header().fire("change", { target: header() }); await settle();
  result.header = shown();
  result.stored = vm.runInContext('state.startsHost', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
""" % HOSTS


@NODE
def test_the_header_shows_the_host_every_page_asks(tmp_path):
    result = run_driver(tmp_path, HOST_DRIVER, "one-host")
    assert result["first"] == ["ct1", "ct1"], result
    assert result["filtered"] == ["ct2", "ct2"], "the header's select follows the Sessions page's filter"
    assert result["images"] == ["ct2"] and result["onImages"] == ["ct2", "ct2"], result
    assert result["all"] == ["ct2", "ct2"], result
    assert result["address"] == ["ct1", "ct1"] and result["button"] == ["ct2", "ct2"], result
    assert result["header"] == ["local", "local"] and result["stored"] == "local", result


def test_the_chosen_host_is_set_in_one_place():
    """state.host is written by chooseHost alone (and read from what the browser kept, when the page loads): a new
    place that sets it beside the header fails here."""
    code = "\n".join(line for line in APP.splitlines() if not line.lstrip().startswith("//"))
    writes = re.findall(r"state\.host = [^=][^;]*;", code)
    inside = code[code.index("function chooseHost("):]
    inside = inside[:inside.index("\n}\n")]
    assert "state.host = " in inside and "header-host" in inside, inside
    assert len(writes) == 1, f"state.host is set outside chooseHost: {writes}"
    assert 'id: "header-host"' in code


KEY_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = %s;', context);
  let trusted = false, again = 0;
  answer = (method, path) => {
    if (path === "/api/hosts/ct1/host-key" && method === "GET") return { name: "ct1", host: "192.0.2.10", old: [{ type: "ED25519", fingerprint: "SHA256:old" }], new: [{ type: "ED25519", fingerprint: "SHA256:new" }], known: false };
    if (path === "/api/hosts/ct1/host-key") { trusted = true; return { name: "ct1", trusted: ["SHA256:new"] }; }
    return [];
  };
  context.__again = () => { again++; };
  for (const [key, retry] of [["with", "__again"], ["without", "undefined"]]) {
    trusted = false;
    const box = vm.runInContext(`(() => { const box = errorNotice(new ApiError(502, "the SSH host key of ct1 changed", null, "host-key-changed", { host: "ct1" }), null, ${retry}); __main.append(box); return box; })()`, context);
    result[key] = { before: box.textContent };
    button(box, "Look at the new key…").fire("click"); await settle();
    button(box, "Trust this key").fire("click"); await settle();
    result[key].after = box.textContent; result[key].trusted = trusted; result[key].error = box.className;
    box.remove();
  }
  result.again = again;
  // (a refusal whose fix is to try again keeps its words: nothing is over yet)
  const kept = vm.runInContext('errorNotice(new ApiError(502, "no answer in time", null, "timeout", { host: "ct1" }), null, () => {})', context);
  const retry = kept.all().find(n => n.tagName === "button");
  if (retry) { retry.fire("click"); await settle(); }
  result.kept = kept.textContent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
""" % HOSTS


@NODE
def test_a_changed_host_keys_error_goes_once_the_key_is_trusted(tmp_path):
    result = run_driver(tmp_path, KEY_DRIVER, "key-trusted")
    for key in ("with", "without"):
        found = result[key]
        assert "The SSH host key of ct1 changed" in found["before"], found
        assert found["trusted"] is True and "The new key of ct1 is trusted." in found["after"], found
        assert "The SSH host key of ct1 changed" not in found["after"], "what is over is not said any more"
        assert "the SSH host key of ct1 changed" not in found["after"] and "error" not in found["error"].split(), found
    assert result["again"] == 1, "what was refused is done again, once"
    assert result["kept"], result
