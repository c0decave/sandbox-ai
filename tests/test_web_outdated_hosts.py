"""The web's way to what runs on a host and has an update (user 2026-12-26: "der updated outdated und update all
sollte auch in der app sinvoll zu haben sein und auch fuer remote hosts"): the Hosts page's "Update what runs
there…" leads to that host's list (the doctor page's, with Update all… in a terminal where each image's progress is
seen); the Images page's "Rebuild outdated (N)…" builds that host's outdated images again in a terminal
(`sandbox-ai outdated --update --yes --only=image`), asked first. What the page opens is the server's own terminal
kind: checked against each other here."""
import json
import shutil

import pytest

from test_web import FAKE_DOM, run_driver
import test_web as tw

w = tw.w
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def test_the_terminal_takes_only_these_kinds():
    host, argv = w.terminal_command({"host": "local", "kind": "outdated-update", "only": "image"})
    assert argv[-5:] == ["outdated", "--update", "--yes", "--only=image", "--background"], argv
    host, argv = w.terminal_command({"host": "local", "kind": "outdated-update", "only": "mcp,toolchain"})
    assert argv[-2] == "--only=mcp,toolchain"
    for bad in ("image;rm", "--restart", "images"):
        with pytest.raises(w.Refused):
            w.terminal_command({"host": "local", "kind": "outdated-update", "only": bad})


def test_a_host_too_old_for_only_is_told_not_run(monkeypatch):
    hosts = w.module("hosts")
    monkeypatch.setattr(hosts, "older_than", lambda host, since: "0.2.80", raising=False)
    monkeypatch.setattr(hosts, "status_age", lambda host: None, raising=False)
    with pytest.raises(w.Refused) as refused:
        w.terminal_command({"host": "ct1", "kind": "outdated-update", "only": "image"})
    assert refused.value.code == "host-too-old" and refused.value.params["host"] == "ct1", refused.value
    assert "outdated --only" in refused.value.params["what"]


DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "local"; state.page = "images"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "admin@192.0.2.10" }];', context);
  const opened = [], shown = [];
  context.__opened = opened; context.__shown = shown;
  vm.runInContext('openTerminal = (params, title) => { globalThis.__opened.push(params); }; show = (page) => { globalThis.__shown.push([page, state.host]); };', context);
  answer = (method, path) => ({});
  const main = document.createElement("main");
  context.__m = main;
  vm.runInContext('__m.append(...rebuildOutdatedRow("ct1", [{ target: "claude", status: "rebuild" }, { target: "codex", status: "current" }, { target: "pi", status: "base-changed" }, { target: "goose", status: "not-built" }]))', context);
  const button = (root, texts) => root.all().find(n => n.tagName === "button" && texts.includes(n.textContent));
  result.label = (button(main, ["Rebuild outdated (2)…"]) || {}).textContent || null;
  button(main, ["Rebuild outdated (2)…"]).fire("click"); await settle();
  result.question = main.textContent;
  button(main, ["Yes, build them"]).fire("click"); await settle();
  result.opened = opened.slice();
  const none = document.createElement("main");
  context.__n = none;
  result.nothing = vm.runInContext('rebuildOutdatedRow("ct1", [{ target: "codex", status: "current" }]).length', context);
  // the Hosts page: Update what runs there… leads to that host's list
  const hostsMain = document.createElement("main");
  context.__h = hostsMain;
  await vm.runInContext('pages.hosts(__h)', context);
  await settle();
  const there = hostsMain.all().filter(n => n.tagName === "button" && n.textContent === "Update what runs there…");
  result.hostButtons = there.length;
  there[there.length - 1].fire("click"); await settle();
  result.shown = shown.slice();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_rebuild_outdated_and_the_hosts_way_there(tmp_path):
    result = run_driver(tmp_path, DRIVER, "outdated-hosts")
    assert result["label"] == "Rebuild outdated (2)…", result
    assert "claude, pi" in result["question"] and "ct1" in result["question"], result["question"]
    assert result["opened"] == [{"host": "ct1", "kind": "outdated-update", "only": "image"}], result
    sent = {key: str(value) for key, value in result["opened"][0].items()}
    host, argv = w.terminal_command({**sent, "host": "local"})  # (ct1's argv is `hosts run ct1 -- ...` of the same)
    assert argv[-5:] == ["outdated", "--update", "--yes", "--only=image", "--background"], argv
    assert result["nothing"] == 0
    assert result["hostButtons"] == 2 and result["shown"] == [["doctor", "ct1"]], result
