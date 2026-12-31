"""The web's list of what runs and has an update takes the images too (the user, 2026-12-25: "Neue Updates -> und
dennoch kann ich nicht erfolgreich sagen jetzt aktualisieren"): with images alone there was no Update all… at all,
its question said "images are only named", and what an item says was the command's English sentence.

Now: Update all… is there whenever something is listed; with an image among it the update runs in a terminal of
the page (`sandbox-ai outdated --update --yes`: the builds' progress is seen, each result said, the list read again
when it ends); what an item says is worded from its code in the page's language."""
import json
import shutil

import pytest

from test_web import FAKE_DOM, home, logged_in, run_driver  # noqa: F401 - the fixtures
import test_web as tw

w = tw.w
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
IMAGE = {"kind": "image", "category": "image", "name": "claude", "code": "image-rebuild", "params": {},
         "what": "built from another Containerfile of sandbox-ai than this version's (its base, pinned tools or "
                 "guards changed)", "command": "sandbox-ai build claude", "build": ["claude"], "key": "i",
         "signed": True, "auto": "never"}
SERVER = {"kind": "mcp", "category": "mcp", "name": "radare2", "code": "mcp-newer",
          "params": {"parts": ["image 111111111111 -> 222222222222"]}, "what": "image 111111111111 -> 222222222222",
          "command": "sandbox-ai mcp update radare2", "key": "k", "signed": True, "auto": True}


def found(*items):
    return {"items": list(items), "count": len(items), "read": 1800000000, "read_problems": [],
            "modes": {"mcp": "notify", "toolchain": "notify"}, "set": {}, "window": "03:00-05:00",
            "security_mode": "medium"}


def test_the_update_runs_in_a_terminal_with_nothing_of_the_pages_choosing():
    host, argv = w.terminal_command({"host": "local", "kind": "outdated-update"})
    # (--background: this machine's sandbox-ai runs it on in its own session - a closed terminal ends only its
    # following, live bug 2026-12-29)
    assert argv[-4:] == ["outdated", "--update", "--yes", "--background"], argv
    host, argv = w.terminal_command({"host": "local", "kind": "outdated-update", "name": "--no-images", "x": "y"})
    assert argv[-4:] == ["outdated", "--update", "--yes", "--background"], "what the page adds is never an argument"


def test_the_apis_update_leaves_the_images_to_the_terminal(logged_in):
    """(a build takes minutes each: no HTTP request waits for twelve of them)"""
    logged_in.runner.answers[("outdated", "--update")] = (0, json.dumps({**found(), "done": {"errors": []}}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/outdated", {"update": True, "confirm": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1][1][-5:] == ["outdated", "--update", "--yes", "--json", "--no-images"]
    assert "images are only named" not in w.NEEDS_CONFIRM["outdated-update"]
    assert "built again" in w.NEEDS_CONFIRM["outdated-update"]


DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "doctor"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [], opened = [];
  context.__opened = opened;
  vm.runInContext('openTerminal = (params, title) => { globalThis.__opened.push(params); }; show = () => {};', context);
  const draw = async (data, language) => {
    answer = (method, path, body) => { if (method === "POST") sent.push([path, JSON.parse(body || "{}")]); return method === "GET" ? data : { done: { errors: [] } }; };
    vm.runInContext(`LANGUAGE = ${JSON.stringify(language)}`, context);
    const main = document.createElement("main");
    context.__m = main;
    await vm.runInContext('outdatedSection(__m, "ct1", () => true)', context);
    await settle();
    return main;
  };
  const all = (main) => main.all().find(n => n.tagName === "button" && ["Update all…", "Alle aktualisieren…"].includes(n.textContent));
  const yes = (main) => main.all().find(n => n.tagName === "button" && ["Yes, update them", "Ja, aktualisieren"].includes(n.textContent));
  // images alone: Update all… is there, and it runs in a terminal
  let main = await draw(__IMAGES__, "en");
  result.imagesOnly = Boolean(all(main));
  result.text = main.textContent;
  all(main).fire("click"); await settle();
  result.question = main.textContent;
  yes(main).fire("click"); await settle();
  result.opened = opened.slice(); result.sentForImages = sent.slice();
  // no image: the request, as before
  opened.length = 0; sent.length = 0;
  main = await draw(__SERVERS__, "en");
  all(main).fire("click"); await settle();
  yes(main).fire("click"); await settle();
  result.openedForServers = opened.slice(); result.sentForServers = sent.slice();
  // nothing listed: no Update all…
  main = await draw(__NOTHING__, "en");
  result.nothing = Boolean(all(main));
  // in German: what an item says is the page's text, not the command's sentence
  main = await draw(__IMAGES__, "de");
  result.german = main.textContent;
  // an item of an older sandbox-ai there (no code): its own words
  main = await draw(__OLD__, "de");
  result.old = main.textContent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_update_all_is_there_for_images_and_runs_where_its_progress_is_seen(tmp_path):
    old = {key: value for key, value in IMAGE.items() if key not in ("code", "params", "build")}
    driver = (DRIVER.replace("__IMAGES__", json.dumps(found(IMAGE, {**IMAGE, "name": "codex"})))
              .replace("__SERVERS__", json.dumps(found(SERVER))).replace("__NOTHING__", json.dumps(found()))
              .replace("__OLD__", json.dumps(found(old))))
    result = run_driver(tmp_path, driver, "outdated-images")
    assert result["imagesOnly"], "images alone: Update all… was not there at all"
    assert "sandbox-ai build claude" not in result["text"], "no command to copy in a line"
    assert "images are only named" not in result["question"] and "built again" in result["question"], result
    assert result["opened"] == [{"host": "ct1", "kind": "outdated-update"}] and result["sentForImages"] == [], result
    assert result["openedForServers"] == [] and result["sentForServers"] == \
        [["/api/hosts/ct1/outdated", {"update": True, "confirm": True}]], result
    assert not result["nothing"]
    assert "aus anderen Dateien von sandbox-ai gebaut" in result["german"], result["german"]
    assert "built from another Containerfile" not in result["german"]
    assert "built from another Containerfile" in result["old"], "an older sandbox-ai's own words are still shown"
