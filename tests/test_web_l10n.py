"""The web interface in each language besides its words: numbers, sizes, dates and times through Intl with the page's
language (never the browser's own locale: an English page in a German browser wrote 26.11.2026), the page's lang
attribute, the text direction left alone, and long words (Finnish's) that break at a phone's width instead of
widening the page. In node, where the other web tests run the page's scripts."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "sandbox" / "web"
CSS = (WEB / "app.css").read_text(encoding="utf-8")
APP = (WEB / "app.js").read_text(encoding="utf-8")
NBSP = "\u00a0"

DRIVER = r"""
const fs = require("fs"), vm = require("vm"), path = require("path");
const dir = process.argv[2];
const document = { documentElement: {}, querySelectorAll: () => [], head: { append() {} }, createElement: () => ({ addEventListener() {} }) };
const context = vm.createContext({ document, console, Intl, Date, navigator: { languages: ["en-US"], language: "de-DE" },
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} } });
vm.runInContext(fs.readFileSync(path.join(dir, "i18n.js"), "utf8"), context);
const moment = new Date(2026, 10, 26, 10, 5, 7).getTime() / 1000;
const result = {};
for (const code of ["en", "de", "pl", "fi"]) {
  vm.runInContext(`LANGUAGE = ${JSON.stringify(code)}; document.documentElement.lang = LANGUAGE;`, context);
  result[code] = vm.runInContext(`[numberText(1234.5, 1), numberText(1234567), numberText(2.25, 2), bytesText(1536),
    bytesText(1500000, false), bytesText(12), dateTimeText(${moment}), dateTimeText(${moment}, true), dateTimeText(null),
    numberText("x")]`, context);
}
console.log(JSON.stringify(result));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_numbers_sizes_and_times_in_the_pages_language(tmp_path):
    driver = tmp_path / "l10n.js"
    driver.write_text(DRIVER)
    run = subprocess.run(["node", str(driver), str(WEB)], capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result["en"] == ["1,234.5", "1,234,567", "2.25", "1.5 KiB", "1.5 MB", "12 B", "2026-11-26 10:05:07",
                            "10:05:07", "", "x"], "English as the app writes it (ISO dates), not the browser's German"
    assert result["de"][:6] == ["1.234,5", "1.234.567", "2,25", "1,5 KiB", "1,5 MB", "12 B"]
    assert result["de"][6] == "26.11.2026, 10:05:07" and result["de"][7] == "10:05:07"
    for code in ("pl", "fi"):
        numbers = [text.replace("\u202f", NBSP) for text in result[code][:3]]  # (Intl's narrow no-break space or a no-break one)
        assert numbers == [f"1{NBSP}234,5", f"1{NBSP}234{NBSP}567", "2,25"], (code, result[code])
        assert result[code][3:6] == ["1,5 KiB", "1,5 MB", "12 B"]
        assert result[code][6].startswith("26.11.2026"), result[code]
    assert result["fi"][7] in ("10.05.07", "10:05:07")  # (Finnish writes the time with periods)


def test_the_page_formats_through_the_helpers_never_the_browsers_locale():
    assert not re.search(r"\.toLocale(String|DateString|TimeString)\(\)", APP), "toLocale…() is the browser's locale"
    shown = [line for line in APP.splitlines() if ".toFixed(" in line and "svgEl(" not in line and "points" not in line
             and "setAttribute" not in line and "const xy" not in line and "const base" not in line]
    assert shown == [], "a number a human reads goes through numberText (i18n.js):\n" + "\n".join(shown)
    assert APP.count("function sizeText(") == 1, "one sizeText: a second one replaced the first for the whole page"


def test_long_words_break_at_a_phones_width_and_the_direction_is_left_alone():
    assert re.search(r"body \{ overflow-wrap: break-word; hyphens: auto;", CSS)
    rule = re.search(r"\n(button, th, td, label[^{]*)\{ overflow-wrap: anywhere; \}", CSS)
    assert rule and all(kind in rule.group(1) for kind in ("button", "th", "td", "label", "h1", "h2"))
    assert re.search(r"code, pre[^{]*\{ hyphens: manual;", CSS), "commands keep their words"
    assert "direction:" not in CSS.replace("flex-direction:", "") and 'dir="rtl"' not in APP
    i18n = (WEB / "i18n.js").read_text(encoding="utf-8")
    assert "document.documentElement.lang = LANGUAGE" in i18n, "the page's language for screen readers, hyphens"
    longest = max((word for code in ("pl", "fi") for word in re.findall(r"[^\W\d_]{16,}",
                   (WEB / "lang" / f"{code}.js").read_text(encoding="utf-8"))), key=len)
    assert len(longest) < 40, f"{longest}: wider than a phone's 360 px even alone"
