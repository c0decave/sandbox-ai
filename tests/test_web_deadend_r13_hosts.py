"""Web: Uninstall… of a host whose sandbox-ai is a pip installation (or a package) only - dead-end round R13 (0.2.90).
Before: the card's table said "remove that one there as it was installed, e.g. pip uninstall sandbox-ai-app" and its
Uninstall stayed disabled. Now its own uninstall runs there in a terminal (it asks before it removes the program),
asked once on the page; the server's terminal of kind uninstall runs that host's own command."""
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

DRIVER = FAKE_DOM + r"""
const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "local"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }]; globalThis.__opened = []; openTerminal = (params, title, then) => { globalThis.__opened.push(params); };', context);
  answer = (method, path) => ({ __status: 500, __error: "no plan is asked of a pip-only host" });
  vm.runInContext('uninstallCard(__main, { name: "ct1" }, { installations: [{ kind: "pip", version: "0.2.89", path: "/usr/lib/python3/site-packages/sandbox_ai" }] }, null)', context);
  await settle();
  const card = main.all().find(n => n.attributes && n.attributes.id === "host-uninstall-card");
  result.text = card.textContent;
  const go = buttonIn(card, "Uninstall");
  result.disabled = Boolean(go.disabled);
  result.planned = calls.filter(c => c.path.endsWith("/uninstall-plan")).length;
  go.fire("click"); await settle();
  const yes = buttonIn(card, "Yes, uninstall it");
  yes.fire("click"); await settle();
  result.opened = vm.runInContext("globalThis.__opened", context); result.after = card.all().filter(n => n.tagName === "button").map(n => n.textContent);
  result.posts = calls.filter(c => c.method === "POST").map(c => c.path);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_pip_only_host_is_uninstalled_by_its_own_uninstall_in_a_terminal(tmp_path):
    result = run_driver(tmp_path, DRIVER, "pip-uninstall")
    assert "is a pip installation 0.2.89: its own uninstall removes it there" in result["text"], result["text"]
    assert "pip uninstall" not in result["text"]
    assert result["disabled"] is False and result["planned"] == 0
    assert result["opened"] == [{"host": "ct1", "kind": "uninstall", "confirm": "1"}], result["after"]
    assert result["posts"] == [], "nothing removed behind the page's back: the terminal asks"


def test_the_uninstall_terminal_of_a_pip_only_host_runs_its_own_uninstall(tmp_path, monkeypatch):
    import importlib.util
    from pathlib import Path
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    spec = importlib.util.spec_from_file_location("hosts_for_web_r13",
                                                  Path(__file__).resolve().parents[1] / "sandbox" / "hosts.py")
    h = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h)
    h.save({"ct1": h.check("ct1", {"ssh": "user@ct1"})})
    monkeypatch.setattr(h, "installations", lambda name, path=None, runner=None: {"error": None, "installations": [
        {"kind": "pip", "version": "0.2.89", "path": "/usr/lib/python3/site-packages/sandbox_ai"}]})
    argv = h.uninstall_terminal("ct1", None, True)
    assert argv[:2] == ["ssh", "-tt"] and "uninstall --purge" in argv[-1] and "--yes" not in argv[-1], argv
    with pytest.raises(ValueError, match="no install.sh installation"):
        h.uninstall_terminal("ct1", "user")
