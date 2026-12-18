"""The limits an account or API key has left, in the web interface (sandbox-ai 0.2.77): the line of an LLM server's account as
the app has it (5h 54%, weekly 8% used; resets 14:20), in every language; the default usage_limits the Settings card saves
(the service checks it first); the Activity kind. Run with node (skipped without it)."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest
from parts_source import module_source  # noqa: E402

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
  { name: "minute", bucket: "minute", scope: "tokens", limit: 40000, remaining: 30000, used_pct: 25 }], credits: { balance: 12.5, currency: "USD" },
  show: "used" };
context.account = account;
context.expired = { windows: [{ name: "5h", bucket: "window", used_pct: 90, resets_at: now - 5 }] };
context.junk = { windows: [null, 3, { name: "x" }] };
context.refused = { windows: [], status: "reached", reached: ["5h", "spend limit"], resets_at: now + 120 };
console.log(JSON.stringify({ line: vm.runInContext("limitLine(account)", context), label: vm.runInContext("limitLabel(account)", context),
  expired: vm.runInContext("limitLine(expired)", context), junk: vm.runInContext("limitLine(junk)", context),
  llm: vm.runInContext('limitLabel({ provider: "llm:mine" })', context), refused: vm.runInContext("limitLine(refused)", context),
  accounts: vm.runInContext('llmLimitAccounts({ limits: [null, 3, { windows: "x" }, { windows: [] }] }).length', context),
  left: vm.runInContext('limitLine(Object.assign({}, account, { show: "left" }))', context),
  plain: vm.runInContext('limitLine(Object.assign({}, account, { show: undefined }))', context) }));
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
    assert found["line"].startswith("5h 54% used, weekly 8% used, tokens/min 25% used (30,000 left); resets ") or \
        found["line"].startswith("5h 54% used, weekly 8% used, tokens/min 25% used (30,000 left); balance 12.5 USD; resets ")
    assert found["label"] == "Anthropic plan login" and found["llm"] == "mine (LLM server)"
    assert found["refused"].startswith("reached: 5h, spend limit; resets ")
    assert found["expired"] == "5h reset" and found["junk"] == "" and found["accounts"] == 1


@needs_node
def test_the_line_says_what_is_left_by_default(tmp_path):
    """0.2.83: what is left, unless the usage_limits setting "show" is "used" (the account's "show", from the host)."""
    found = run(tmp_path, "en")
    assert found["left"].startswith("5h 46% left, weekly 92% left, tokens/min 75% left (30,000 left); balance 12.5 USD; resets ")
    assert found["plain"] == found["left"]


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
    page = module_source("webui")
    assert '"tokens",\n                  "limits")' in page and "usage_limits" in page


BARS_DRIVER = r"""
const fs = require("fs"), vm = require("vm"), path = require("path");
const [,, appjs, language, models] = process.argv;
const source = fs.readFileSync(appjs, "utf8");
const begin = source.indexOf("const LIMIT_WORDS"), mark = source.indexOf("function usageLimitsView");
const end = source.indexOf("\n}\n", mark) + 3;
const node = (tag, attrs, ...children) => ({ tag, attrs: attrs || {}, children: children.flat().filter(c => c !== null && c !== undefined && c !== false),
  get text() { return this.children.map(c => (typeof c === "object" ? c.text : String(c))).join(""); } });
const context = vm.createContext({ localStorage: { getItem: () => null, setItem() {} }, navigator: { language }, console, Date,
  el: node, dateTimeText: (epoch, timeOnly) => (timeOnly ? "T" : "D") + Math.round(epoch) % 1000 });
const dir = path.dirname(appjs);
vm.runInContext(fs.readFileSync(path.join(dir, "i18n.js"), "utf8"), context);
vm.runInContext(`ADDED_TEXTS.pl = {}; ADDED_TEXTS.fi = {};`, context);
for (const code of ["pl", "fi"]) vm.runInContext(fs.readFileSync(path.join(dir, "lang", code + ".js"), "utf8"), context);
vm.runInContext(source.slice(begin, end), context);
vm.runInContext("LANGUAGE = " + JSON.stringify(language), context);
context.models = JSON.parse(models);
const all = (n, out = []) => { if (n && typeof n === "object") { out.push(n); n.children.forEach(c => all(c, out)); } return out; };
const bar = (r) => ({ name: r.children[0].text, level: r.children[1].attrs["data-level"], value: r.children[1].attrs.value,
  label: r.children[1].attrs["aria-label"], text: r.children[2].text, title: r.attrs.title });
const view = vm.runInContext("usageLimitsView({ models })", context);
const cards = all(view).filter(n => n.tag === "section").map(card => ({ title: all(card).find(n => n.tag === "h3").text,
  labelled: card.attrs["aria-labelledby"] === all(card).find(n => n.tag === "h3").attrs.id,
  bars: all(card).filter(n => n.tag === "div" && /limit-bar /.test(n.attrs.class || "")).map(bar),
  notes: all(card).filter(n => n.tag === "p").map(n => n.text) }));
const compact = vm.runInContext("limitBars(models)", context);
console.log(JSON.stringify({ cards, compact: compact && all(compact).filter(n => n.tag === "div" && /limit-bar /.test(n.attrs.class || "")).map(bar),
  empty: all(vm.runInContext("usageLimitsView({ models: [] })", context)).map(n => n.text || "")[0],
  none: vm.runInContext("limitBars([])", context), junk: vm.runInContext("limitBars([null, 3, { bars: 'x' }, { bars: [null, 4] }])", context),
  durations: vm.runInContext("[0, 59, 60, 3600, 7800, 90000, 3 * 86400 + 4 * 3600].map(limitDuration)", context),
  ages: vm.runInContext("[3, 44, 59, 300, 18000].map(s => limitAge(s))", context) }));
"""


def models_of(warn=80, show="left"):
    """The usage models of limits.py as `llm limits --json` hands them to the page, from what the proxy and the polls keep."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("limits_for_the_web_bars", ROOT / "sandbox" / "limits.py")
    lim = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lim)
    now = 1_800_000_000.0
    store = lim.empty_store()
    lim.merge(store, {"provider": "anthropic", "kind": "subscription", "alias": "login", "status": "ok", "plan": "max", "windows": [
        {"name": "5h", "bucket": "window", "used_pct": 63.0, "resets_at": now + 7830},
        {"name": "weekly", "bucket": "window", "used_pct": 85.0, "resets_at": now + 3 * 86400 + 30}]}, now - 120)
    lim.merge(store, {"provider": "openai", "kind": "subscription", "alias": "login", "status": "ok", "windows": [
        {"name": "5h", "bucket": "window", "used_pct": 100.0, "resets_at": now + 600},
        {"name": "weekly", "bucket": "window", "used_pct": 20.0, "resets_at": now + 86400}]}, now - 5 * 3600)
    lim.merge(store, {"provider": "openai", "kind": "api", "alias": "a1b2c3d4", "status": "ok", "windows": [
        {"name": "minute", "bucket": "minute", "scope": "tokens", "limit": 40000, "remaining": 30000, "used_pct": 25},
        {"name": "daily", "bucket": "window", "scope": "requests", "limit": 100, "remaining": 40, "resets_at": now + 3600},
        {"name": "monthly", "bucket": "window", "scope": "tokens", "limit": 1000, "remaining": -120, "resets_at": now - 60},
        {"name": "total", "bucket": "window", "scope": "usd", "remaining": 3.5}], "credits": {"balance": 12.5, "currency": "USD"}},
        now - 30)
    return lim.usage_models(lim.accounts(store, now=now, show=show), now, warn, show)


def drawn(tmp_path, language, warn=80, show="left"):
    driver = tmp_path / "bars.js"
    driver.write_text(BARS_DRIVER)
    done = subprocess.run(["node", str(driver), str(WEB / "app.js"), language, json.dumps(models_of(warn, show))],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@needs_node
def test_the_usage_view_has_a_card_per_account_with_plan_logins_and_a_bar_per_window(tmp_path):
    found = drawn(tmp_path, "en")
    cards = {c["title"].split(" - ")[0]: c for c in found["cards"]}
    assert sorted(cards) == ["Anthropic plan login", "OpenAI API key a1b2c3d4", "OpenAI plan login"]
    assert all(c["labelled"] for c in found["cards"])  # (a region named by its heading: for a screen reader)
    claude = cards["Anthropic plan login"]
    assert claude["title"] == "Anthropic plan login - max - as of 2 min ago"
    by_name = {b["name"]: b for b in claude["bars"]}
    assert (by_name["5h"]["level"], by_name["5h"]["value"], by_name["5h"]["text"]) == ("ok", 37, "37 % left - resets in 2 h 10 min")
    assert (by_name["weekly"]["level"], by_name["weekly"]["text"]) == ("warn", "15 % left - resets in 3 d - (running low)")
    assert by_name["weekly"]["label"] == "weekly: 15 % left, running low"
    codex = cards["OpenAI plan login"]
    assert codex["title"] == "OpenAI plan login - as of 5 h ago (may be out of date)"
    assert [(b["name"], b["level"], b["value"]) for b in codex["bars"]] == [("5h", "full", 0), ("weekly", "ok", 80)]
    assert "(reached)" in codex["bars"][0]["text"] and "(may be out of date)" in codex["bars"][0]["text"]
    key = {b["name"]: b for b in cards["OpenAI API key a1b2c3d4"]["bars"]}
    assert sorted(key) == ["daily requests", "monthly tokens"]  # (no bar: a bucket and a window with only what is left)
    assert key["daily requests"]["text"].startswith("40 % left - 40 of 100 requests left - resets in 1 h")
    # (a window past its reset time: an empty bar, "has reset"; its used share is not true any more)
    assert (key["monthly tokens"]["level"], key["monthly tokens"]["value"]) == ("muted", 0)
    assert key["monthly tokens"]["text"].startswith("-- % left - 0 of 1,000 tokens left - has reset (")
    assert cards["OpenAI API key a1b2c3d4"]["notes"] == [
        "total USD: USD 3.5 left", "balance 12.5 USD", "Per minute (refills as it is used): tokens/min 30,000 of 40,000 left"]
    assert found["empty"].startswith("No usage limits seen yet.") and found["none"] is None and found["junk"] is None
    assert found["durations"] == ["under 1 min", "under 1 min", "1 min", "1 h", "2 h 10 min", "1 d 1 h", "3 d 4 h"]
    assert found["ages"] == ["as of just now", "as of just now", "as of just now", "as of 5 min ago", "as of 5 h ago"]
    # (the compact bars of an LLM server's card name the account when there are several)
    assert found["compact"][0]["name"].startswith("OpenAI plan login 5h")


@needs_node
def test_the_colour_follows_what_is_left_not_the_warn_share_of_the_notifications(tmp_path):
    """0.2.83: green, orange at 30 % left or less, red at 5 % or less - the warn share says when you are told only."""
    def levels(warn, show="left"):
        found = drawn(tmp_path, "en", warn, show)
        claude = [c for c in found["cards"] if c["title"].startswith("Anthropic")][0]
        return {b["name"]: b["level"] for b in claude["bars"]}
    assert levels(80) == levels(50) == levels(90) == levels(80, "used") == {"5h": "ok", "weekly": "warn"}


@needs_node
def test_the_bars_say_the_share_used_when_the_setting_turns_it_back(tmp_path):
    found = drawn(tmp_path, "en", show="used")
    claude = [c for c in found["cards"] if c["title"].startswith("Anthropic")][0]
    by_name = {b["name"]: b for b in claude["bars"]}
    assert (by_name["5h"]["value"], by_name["5h"]["text"]) == (63, "63 % used - resets in 2 h 10 min")
    assert by_name["weekly"]["label"] == "weekly: 85 % used, running low"


@needs_node
def test_the_usage_view_in_german(tmp_path):
    found = drawn(tmp_path, "de")
    claude = [c for c in found["cards"] if c["title"].startswith("Anthropic")][0]
    assert claude["title"] == "Anthropic Plan-Anmeldung - max - Stand: vor 2 min"
    five = [b for b in claude["bars"] if b["name"] == "5h"][0]
    assert five["text"] == "37 % übrig - Reset in 2 h 10 min" and five["label"] == "5h: noch 37 %"
    weekly = [b for b in claude["bars"] if b["name"] == "wöchentlich"][0]
    assert weekly["text"] == "15 % übrig - Reset in 3 d - (wird knapp)"  # (the app's words: test_web_i18n)
    assert found["durations"][0] == "unter 1 min" and found["empty"].startswith("Noch keine Nutzungslimits")
    key = [c for c in found["cards"] if "API" in c["title"]][0]
    assert key["bars"][0]["text"].startswith("40 % übrig - 40 von 100") and "Guthaben 12,5 USD" in key["notes"]


@needs_node
@pytest.mark.parametrize("language, words", [("pl", ("odnowienie za", "zostało", "kończy się", "stan:")),
                                             ("fi", ("nollautuu", "jäljellä", "käymässä vähiin", "tilanne:"))])
def test_the_usage_view_in_polish_and_finnish(tmp_path, language, words):
    text = json.dumps(drawn(tmp_path, language), ensure_ascii=False)
    for word in words:
        assert word in text, word
    for english in ("resets in", "nearly used up", "as of", "left", "used"):
        assert english not in text.replace("weekly", ""), english


# --- review 0.2.82: every underscore, a state that is no level, headings that stay unique --------------------------------

REVIEW_DRIVER = BARS_DRIVER.split("context.models =")[0] + r"""
const all = (n, out = []) => { if (n && typeof n === "object") { out.push(n); n.children.forEach(c => all(c, out)); } return out; };
const row = (state) => ({ name: "daily", bucket: "window", used_pct: 10, state, limit: 10, remaining: 5, resets_at: 2e9, resets_in: 60 });
const model = (key, label) => ({ key, label, provider: "openai", kind: "api", alias: label, bars: [row("ok")], others: [], buckets: [], rest: [] });
context.model = model;
const levels = ["constructor", "__proto__", "toString", "hasOwnProperty", "warn", "full", "reset", "nonsense"].map(state => {
  const bar = vm.runInContext("limitBar", context)(row(state), "x");
  return [state, bar.attrs.class, bar.children[1].attrs["data-level"]];
});
const view = vm.runInContext("usageLimitsView", context)({ models: [model("a b", "one"), model("a_b", "two"), model("a b", "three"), model("usage-a_b-2", "four")] });
const headings = all(view).filter(n => n.tag === "h3").map(h => h.attrs.id);
const labelled = all(view).filter(n => n.tag === "section").map(s => s.attrs["aria-labelledby"]);
console.log(JSON.stringify({ levels, headings, labelled,
  left: vm.runInContext('limitLeft({ scope: "input_tokens_per_minute", remaining: 5 })', context),
  leftBoth: vm.runInContext('limitLeft({ scope: "a_b_c", remaining: 5, limit: 9 })', context),
  label: vm.runInContext('limitWindowLabel({ name: "x", bucket: "minute", scope: "input_tokens_per_minute" })', context) }));
"""


@needs_node
def test_underscores_are_all_replaced_in_the_words_of_a_scope(tmp_path):
    found = run_review(tmp_path)
    assert found["left"] == "5 input tokens per minute left" and found["label"] == "input tokens per minute/min"
    assert found["leftBoth"] == "5 of 9 a b c left"


@needs_node
def test_a_state_that_is_no_level_is_never_looked_up_on_the_object_prototype(tmp_path):
    found = run_review(tmp_path)
    for state, cls, level in found["levels"]:
        assert cls.startswith("limit-bar ") and "function" not in cls and cls.split(" ")[1] in ("ok", "warn", "full", "muted"), (state, cls)
        assert level in ("ok", "warn", "full", "muted"), (state, level)
    assert {s: c for s, c, _ in found["levels"]}["constructor"] == "limit-bar ok"
    assert {s: c for s, c, _ in found["levels"]}["reset"] == "limit-bar muted"


@needs_node
def test_two_accounts_never_share_a_heading_id(tmp_path):
    found = run_review(tmp_path)
    assert len(found["headings"]) == 4 and len(set(found["headings"])) == 4, found["headings"]
    assert found["labelled"] == found["headings"], "each card is named by its own heading"


def run_review(tmp_path):
    driver = tmp_path / "review.js"
    driver.write_text(REVIEW_DRIVER)
    done = subprocess.run(["node", str(driver), str(WEB / "app.js"), "en", "[]"], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


# --- review 0.2.83: the colour matches the number shown, the words follow "show" ---------------------------------------------

ROUNDING_DRIVER = BARS_DRIVER.split("context.models =")[0] + r"""
const row = (used, state = "ok") => ({ name: "5h", bucket: "window", used_pct: used, share: Math.min(100, used), state, resets_at: 2e9, resets_in: 60 });
const bar = (used, show, level) => { const b = vm.runInContext("limitBar", context)(Object.assign(row(used), level ? { level } : {}), "x", false, show);
  return [b.attrs.class, b.children[1].attrs["aria-label"], b.children[2].text]; };
context.account = { windows: [row(69.6), row(94.6)], show: "left" };
console.log(JSON.stringify({
  left: [69.4, 69.5, 69.6, 94.4, 94.6, 99.6, 112.4].map(u => bar(u, "left")),
  used: [69.5, 69.6, 94.6, 112.4].map(u => bar(u, "used")),
  hostLevelIgnored: bar(69.6, "left", "ok"),   // (a host that decides on the unrounded share: the colour still matches the number)
  line: vm.runInContext("limitLine(account)", context),
  extras: ["left", "used"].map(show => vm.runInContext("limitExtras", context)({ show, others: [], buckets: [{ name: "minute", bucket: "minute", scope: "tokens", used_pct: 25.4 }], bars: [{}], credits: null })) }));
"""


def rounding(tmp_path):
    driver = tmp_path / "rounding.js"
    driver.write_text(ROUNDING_DRIVER)
    done = subprocess.run(["node", str(driver), str(WEB / "app.js"), "en", "[]"], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@needs_node
def test_the_colour_is_decided_on_the_number_the_web_shows(tmp_path):
    found = rounding(tmp_path)
    assert [(c.split(" ")[1], t.split(" - ")[0]) for c, _a, t in found["left"]] == [
        ("ok", "31 % left"), ("ok", "31 % left"), ("warn", "30 % left"), ("warn", "6 % left"), ("full", "5 % left"),
        ("full", "0 % left"), ("full", "0 % left")]
    assert [(c.split(" ")[1], t.split(" - ")[0]) for c, _a, t in found["used"]] == [
        ("ok", "69 % used"), ("warn", "70 % used"), ("full", "95 % used"), ("full", "112 % used")]
    assert found["hostLevelIgnored"][0] == "limit-bar warn"
    assert found["line"].startswith("5h 30% left, 5h 5% left")
@needs_node
def test_the_per_minute_buckets_without_a_count_say_left_or_used_as_the_setting_does(tmp_path):
    left, used = rounding(tmp_path)["extras"]
    assert left == ["Per minute (refills as it is used): tokens/min 75 % left"]
    assert used == ["Per minute (refills as it is used): tokens/min 25 % used"]
