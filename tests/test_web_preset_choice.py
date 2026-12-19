"""A preset value of kind choice in the web interface's start form (app.js in node; 0.2.84): the pentest presets' `mode`
is a select of its choices (fine-grained, the default; all: --pentest-all), never a text to type, and the start carries
--preset-value mode=all when that is chosen. The preset is what the real sandbox-ai says of it (presets show --json)."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_web import FAKE_DOM  # noqa: E402
from test_web_preset_bridge import shown  # noqa: E402

DRIVER = FAKE_DOM + r"""
const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text);
const byId = (id) => body.all().find(n => n.id === id);
const PRESET = __PRESET__;
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1" }]; var terminalsOpened = []; openTerminal = (params, title) => { terminalsOpened.push(params); };', context);
  vm.runInContext('state.page = "starts"; state.startsHost = "ct1";', context);
  answer = (method, path) => (path.endsWith("/presets") ? [{ id: PRESET.id, title: PRESET.title, agents: PRESET.agents, category: PRESET.category }]
    : path.endsWith(`/presets/${PRESET.id}`) ? PRESET
    : path.endsWith(`/presets/${PRESET.id}/check`) ? { ok: true, output: "" }
    : []);
  await vm.runInContext("pages.starts(__main)", context); await settle();
  byId("agent").value = "claude"; byId("agent").fire("change"); await settle();
  byId("preset").value = PRESET.id; byId("preset").fire("change"); await settle();
  const field = byId("preset-value-mode");
  result.tag = field.tagName;
  result.offered = field.children.map(o => [o.value !== undefined ? o.value : o.getAttribute("value"), o.textContent]);
  result.first = field.value;
  field.value = "all";
  byId("preset-value-target").value = "192.0.2.10";
  byId("workspace").value = "/srv/lab"; byId("options").value = ""; byId("name").value = "lab";
  buttonIn(main, "Start in a terminal").fire("click"); await settle();
  result.checked = calls.filter(c => c.method === "POST" && c.path.endsWith("/check")).map(c => JSON.parse(c.body));
  result.started = vm.runInContext("terminalsOpened[terminalsOpened.length - 1]", context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_pentest_presets_mode_is_a_choice_and_all_starts_with_it(tmp_path):
    driver = tmp_path / "preset_choice.js"
    driver.write_text(DRIVER.replace("__PRESET__", json.dumps(shown("pentest-lab"))))
    run = subprocess.run(["node", str(driver), str(ROOT / "sandbox/web/app.js"), "en"], capture_output=True, text=True,
                         timeout=60)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result["tag"] == "select" and [value for value, _ in result["offered"]] == ["fine-grained", "all"]
    assert result["offered"][1][1].startswith("Everything allowed") and result["first"] == "fine-grained"
    assert result["checked"][-1]["values"]["mode"] == "all"
    options = json.loads(result["started"]["options"])
    assert options[:2] == ["--preset", "pentest-lab"] and "mode=all" in options and "target=192.0.2.10" in options
