"""The limits an account or API key has left, in the web interface (sandbox-ai 0.2.77): the line of an LLM server's account as
the app has it (5h 54%, weekly 8% used; resets 14:20), in every language; the default usage_limits the Settings card saves
(the service checks it first); the Activity kind. Run with node (skipped without it)."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "sandbox" / "web"
APP = (WEB / "app.js").read_text()
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

DRIVER = r"""
const fs = require("fs"), vm = require("vm"), path = require("path");
const [,, appjs, language] = process.argv;
const source = fs.readFileSync(appjs, "utf8");
const begin = source.indexOf("const LIMIT_WORDS"), mark = source.indexOf("function limitLine");
const end = source.indexOf("\n}\n", mark) + 3;
const context = vm.createContext({ localStorage: { getItem: () => null, setItem() {} }, navigator: { language }, console, Date });
const dir = path.dirname(appjs);
vm.runInContext(fs.readFileSync(path.join(dir, "i18n.js"), "utf8"), context);
vm.runInContext(`ADDED_TEXTS.pl = {}; ADDED_TEXTS.fi = {};`, context);
for (const code of ["pl", "fi"]) {
  const loader = fs.readFileSync(path.join(dir, "lang", code + ".js"), "utf8");
  vm.runInContext(loader, context);
}
vm.runInContext(source.slice(begin, end), context);
vm.runInContext("LANGUAGE = " + JSON.stringify(language), context);
const now = Date.now() / 1000;
const account = { provider: "anthropic", kind: "subscription", alias: "login", windows: [
  { name: "5h", bucket: "window", used_pct: 54.2, resets_at: now + 600 },
  { name: "weekly", bucket: "window", used_pct: 8, resets_at: now + 3 * 86400 },
  { name: "minute", bucket: "minute", scope: "tokens", limit: 40000, remaining: 30000, used_pct: 25 }], credits: { balance: 12.5, currency: "USD" } };
context.account = account;
context.expired = { windows: [{ name: "5h", bucket: "window", used_pct: 90, resets_at: now - 5 }] };
context.junk = { windows: [null, 3, { name: "x" }] };
context.refused = { windows: [], status: "reached", reached: ["5h", "spend limit"], resets_at: now + 120 };
console.log(JSON.stringify({ line: vm.runInContext("limitLine(account)", context), label: vm.runInContext("limitLabel(account)", context),
  expired: vm.runInContext("limitLine(expired)", context), junk: vm.runInContext("limitLine(junk)", context),
  llm: vm.runInContext('limitLabel({ provider: "llm:mine" })', context), refused: vm.runInContext("limitLine(refused)", context),
  accounts: vm.runInContext('llmLimitAccounts({ limits: [null, 3, { windows: "x" }, { windows: [] }] }).length', context) }));
"""


def run(tmp_path, language):
    driver = tmp_path / "driver.js"
    driver.write_text(DRIVER)
    done = subprocess.run(["node", str(driver), str(WEB / "app.js"), language], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@needs_node
def test_the_line_in_english(tmp_path):
    found = run(tmp_path, "en")
    assert found["line"].startswith("5h 54%, weekly 8%, tokens/min 25% (30,000 left) used; resets ") or \
        found["line"].startswith("5h 54%, weekly 8%, tokens/min 25% (30,000 left) used; balance 12.5 USD; resets ")
    assert found["label"] == "Anthropic plan login" and found["llm"] == "mine (LLM server)"
    assert found["refused"].startswith("reached: 5h, spend limit; resets ")
    assert found["expired"] == "5h reset" and found["junk"] == "" and found["accounts"] == 1


@needs_node
@pytest.mark.parametrize("language, words", [("de", ("wöchentlich 8%", "genutzt", "übrig", "Guthaben", "Reset")),
                                             ("pl", ("tygodniowy 8%", "wykorzystano", "zostało", "saldo")),
                                             ("fi", ("viikoittainen 8%", "käytetty", "jäljellä", "saldo"))])
def test_the_line_in_german_polish_and_finnish(tmp_path, language, words):
    found = run(tmp_path, language)
    for word in words:
        assert word in found["line"], (word, found["line"])
    assert "weekly" not in found["line"] and "used" not in found["line"]
    assert found["refused"].split(":")[0] == {"de": "erreicht", "pl": "osiągnięto", "fi": "täynnä"}[language]


def test_the_status_of_a_server_shows_its_limits_and_the_activity_has_the_kind():
    assert "for (const account of llmLimitAccounts(s).slice(0, 2))" in APP and "limitLine(account)" in APP
    assert '"resources", "limits"]' in APP
    page = (ROOT / "sandbox" / "webui.py").read_text()
    assert '"tokens",\n                  "limits")' in page and "usage_limits" in page
