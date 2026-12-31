"""Dead-end round R05 of 0.2.90, plugins: a plugin for a Claude sandbox started without the plugin store ended in
"keep it (--keep) and restart it" to type - now it is kept for its later starts (asked on a terminal; a fix the app and
the web do) and the restart that gives it offered; the attach again after that fix goes on as kept."""
import json
import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_kits_live import L, live, store_with  # noqa: E402,F401  (the fixture of a running start)


def test_a_store_less_claude_start_keeps_the_plugin_for_its_restart(live):
    made = live.make()
    assert made.a.kits_live["plugin_store"] is False
    store_with(["new@m"])
    with pytest.raises(ValueError, match="started without the plugin store") as caught:
        L.plugin_attach("web", "new@m", out=live.out)
    assert caught.value.code == "keep"
    (fix,) = caught.value.fixes
    assert fix["commands"] == [["sandbox-ai", "plugins", "attach", "web", "new@m", "--keep"]] and \
        fix["verdict"] == "offered"
    result = L.plugin_attach("web", "new@m", keep=True, out=live.out)
    assert result["attached"] == "next start" and result["kept"] == "kit start-web"
    assert result["reload"][0]["reload"] == "sandbox" and "--restart" in result["reload"][0]["text"]
    kit = Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai/kits/start-web/claude/marketplaces.json"
    assert "new@m" in json.loads(kit.read_text())["plugins"]
    assert live.sessions.load("web")["options"][-2:] == ["--kit", "start-web"]
    # the attach again (what the app and the web do after the fix): kept already - no refusal, the same answer
    again = L.plugin_attach("web", "new@m", out=live.out)
    assert again["attached"] == "next start" and again["kept"] == "kit start-web"


def test_a_codex_plugins_refusal_carries_the_keep_fix_for_the_app(live):
    store_with(["new@m"])
    live.make("cx", "codex")
    with pytest.raises(ValueError, match="add --keep") as caught:
        L.plugin_attach("cx", "new@m", out=live.out)
    refusal = L.launcher().live_refusal(caught.value)
    assert refusal["code"] == "fixes" and refusal["fixes"][0]["commands"] == [
        ["sandbox-ai", "plugins", "attach", "cx", "new@m", "--keep"]]
    L.plugin_attach("cx", "new@m", keep=True, out=live.out)
    assert L.plugin_attach("cx", "new@m", out=live.out)["attached"] == "next start"


def test_the_terminal_asks_to_keep_it_then_offers_the_restart(live, monkeypatch):
    live.make()
    store_with(["new@m"])
    fixes = L.launcher().FIXES
    asked, ran = [], []
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: asked.append(question) or "y")
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: ran.append(command) or (0, []))
    assert L.plugins_cli(["attach", "web", "new@m"]) == 0
    assert "keep it for its later starts" in asked[0] and "restart it now" in asked[-1]
    assert ran == [["sandbox-ai", "resume", "web", "--restart"]]
