"""Weekly bug-class review 2026-12-27, R4 (the rotated last round over today's merges): what the earlier rounds left
in the web interface's new routes. Through the service's real routes (Service.handle, the Api, only the process
faked) and the page's own JavaScript (FAKE_DOM: only fetch answered)."""
import json
from pathlib import Path
import shutil
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_web import FAKE_DOM, home, logged_in, run_driver, w  # noqa: E402,F401 (home: HOME and XDG isolated)

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
THERE = ("sandbox-ai session: /home/u/.config/sandbox-ai/presets/my-web.json is there already: another id (--as), "
         "or --replace")


# --- B11 dead end: a preset of that id there already (the CLI's --replace, the app's Replace) ------------------------

@pytest.mark.parametrize("host", ["local", "ct1"])
def test_a_preset_of_that_id_there_already_is_its_own_refusal_without_a_flag_to_type(logged_in, host):
    """`session preset --as ID` of an id that is taken exits 1 naming --replace: the page had no way to replace it
    (Try again ran the same and failed the same) - now its own code, and the page offers Replace."""
    logged_in.runner.answers[("session", "preset")] = (1, "", THERE)
    status, out = logged_in("POST", f"/api/hosts/{host}/starts/web/preset", {"id": "my-web"})
    assert status == 409 and out.get("code") == "preset-there", out
    assert out["params"].get("id") == "my-web" and out["params"].get("host") == host, out
    assert "--replace" not in out["error"] and "--as" not in out["error"], out["error"]


@pytest.mark.parametrize("host", ["local", "ct1"])
def test_replace_runs_session_preset_with_replace_on_its_host(logged_in, host):
    status, out = logged_in("POST", f"/api/hosts/{host}/starts/web/preset", {"id": "my-web", "replace": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == (host, ["session", "preset", "web", "--as", "my-web", "--replace", "--json"])


def test_replace_that_is_no_yes_or_no_never_reaches_the_host(logged_in):
    calls = len(logged_in.runner.calls)
    status, _ = logged_in("POST", "/api/hosts/ct1/starts/web/preset", {"id": "my-web", "replace": "yes"})
    assert status == 400 and len(logged_in.runner.calls) == calls


PRESET_THERE_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "starts"; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const plan = { from: "web", agent: "claude", name: "web-2", line: "sandbox-ai claude --session web-2", workspaces: [], dropped: [], problems: [], started: false };
  answer = (method, path, body) => {
    if (path.endsWith("/new-from")) return plan;
    if (path.endsWith("/preset")) return JSON.parse(body).replace ? { id: "my-web", left_out: [] }
      : { __status: 409, __error: "my-web is a preset of yours on ct1 already", __code: "preset-there", __params: { id: "my-web", host: "ct1" } };
    return [];
  };
  const s = { name: "web", host: "ct1", kind: "session", keep: true, state: "stopped" };
  vm.runInContext("var __s = " + JSON.stringify(s), context);
  vm.runInContext("newFromCard(__main, __s)", context); await settle();
  const card = document.getElementById("new-from-card");
  document.getElementById("new-from-preset-id").value = "my-web";
  button(card, "Save as preset").fire("click"); await settle();
  result.buttons = card.all().filter(n => n.tagName === "button").map(n => n.textContent);
  const replace = card.all().find(n => n.tagName === "button" && n.textContent === "Replace my-web");
  if (replace) { replace.fire("click"); await settle(); }
  result.preset = calls.filter(c => c.path.endsWith("/preset")).map(c => JSON.parse(c.body));
  result.toasts = toasts().join(" | ");
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_offers_to_replace_a_preset_of_that_id(tmp_path):
    out = run_driver(tmp_path, PRESET_THERE_DRIVER, "preset-there")
    assert "Replace my-web" in out["buttons"], out["buttons"]
    assert out["preset"] == [{"id": "my-web", "title": "web"}, {"id": "my-web", "title": "web", "replace": True}], out
    assert "my-web" in out["toasts"], out
