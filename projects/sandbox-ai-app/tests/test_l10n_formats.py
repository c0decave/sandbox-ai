"""What a language needs besides its words (l10n.py): numbers, sizes, dates and times as English, German, Polish and
Finnish write them; text folded for a search (Polish and Finnish letters, their upper case); and a guard that finds
a place of the app that formats a number or a date by hand instead of through l10n (f"{n:.1f}", f"{n:,}", "%.1f",
strftime) - each one left is named below with why it is not shown to the human in their language."""
import re
import time
from pathlib import Path

import pytest

from sandbox_ai_app import i18n, l10n
from backend_source import head_of, is_backend_file

APP = Path(__file__).resolve().parents[1] / "sandbox_ai_app"
NBSP = " "
MOMENT = time.mktime((2026, 11, 26, 10, 5, 7, 0, 0, -1))  # local time


@pytest.fixture
def language():
    def use(code):
        i18n.set_language(code)
    yield use
    i18n.set_language("en")


@pytest.mark.parametrize("code, thousands, fraction, size, decimal", [
    ("en", "1,234,567", "1,234.5", "1.5 KiB", "2.25"),
    ("de", "1.234.567", "1.234,5", "1,5 KiB", "2,25"),
    ("pl", f"1{NBSP}234{NBSP}567", f"1{NBSP}234,5", "1,5 KiB", "2,25"),
    ("fi", f"1{NBSP}234{NBSP}567", f"1{NBSP}234,5", "1,5 KiB", "2,25"),
])
def test_numbers_and_sizes_as_each_language_writes_them(language, code, thousands, fraction, size, decimal):
    language(code)
    assert l10n.number(1234567) == thousands and l10n.number(1234.5) == fraction
    assert l10n.size(1536) == size and l10n.size(1 << 30) == "1 GiB" and l10n.size(12) == "12 B"
    assert l10n.decimal(2.25, 2) == decimal and l10n.decimal(2.0, 1, trim=True) == "2"
    assert l10n.general(0.5) == ("0.5" if code == "en" else "0,5")
    assert l10n.size(1_500_000, binary=False) == ("1.5 MB" if code == "en" else "1,5 MB")
    from sandbox_ai_app import files, widgets
    assert widgets.number(1234567) == thousands and files.size_text(1536) == size  # (the app's helpers are these)


@pytest.mark.parametrize("code, day, both, short", [
    ("en", "2026-11-26", "2026-11-26 10:05", "11-26 10:05:07"),
    ("de", "26.11.2026", "26.11.2026 10:05", "26.11. 10:05:07"),
    ("pl", "26.11.2026", "26.11.2026 10:05", "26.11. 10:05:07"),
    ("fi", "26.11.2026", "26.11.2026 10:05", "26.11. 10:05:07"),
])
def test_dates_and_times_as_each_language_writes_them(language, code, day, both, short):
    language(code)
    assert l10n.date(MOMENT) == day and l10n.date_time(MOMENT) == both
    assert l10n.day_time(MOMENT, seconds=True) == short and l10n.clock(MOMENT) == "10:05"
    assert l10n.date_time(MOMENT, seconds=True) == both + ":07"
    assert l10n.date_time(2 ** 62) == "" and l10n.date_time("x") == ""  # (a time the system cannot say: no crash)
    from sandbox_ai_app import files
    assert files.time_text(MOMENT) == both and files.time_text(MOMENT, exact=True) == both + ":07"
    assert "1970" in files.time_text(2 ** 62)


def test_the_apps_own_date_helpers_follow_the_language(language):
    from sandbox_ai_app import activity_page, approvals_sections, schedules_view, updates_view, widgets
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(MOMENT))
    for code, both, short in (("en", "2026-11-26 10:05", "11-26 10:05:07"), ("fi", "26.11.2026 10:05",
                                                                             "26.11. 10:05:07")):
        language(code)
        assert widgets.local_time(stamp) == both
        assert schedules_view.when_of(MOMENT) == both
        assert updates_view.when_of(MOMENT) == both
        assert approvals_sections.local_time(stamp) == short
        assert activity_page.short_time(stamp, today="1999-01-01") == short


@pytest.mark.parametrize("typed, text", [
    ("zrodlo", "Źródło"), ("ZRÓDŁO", "źródło"), ("lodz", "Łódź"), ("zolw", "ŻÓŁW"), ("swieta", "Święta"),
    ("kaynnista", "Käynnistä uudelleen"), ("KÄYNNISTÄ", "käynnistä"), ("aaliot", "Ääliöt"), ("koder", "Köder"),
    ("strasse", "Straße"), ("ĄĆĘŁŃÓŚŹŻ".lower(), "ĄĆĘŁŃÓŚŹŻ"), ("åäö", "ÅÄÖ"),
])
def test_a_search_folds_case_and_the_letters_marks(typed, text):
    """Typing without a language's letters finds the texts with them, typing them finds them too, and upper and lower
    case are one in Polish and Finnish (Ł/ł: no mark NFKD could take apart)."""
    assert l10n.fold(typed) in l10n.fold(text)


# -- the guard: no number or date formatted by hand where the human reads it --

HAND = re.compile(r":,?\.[1-9]f\}|:,\}|:g\}|%\.[1-9]f|strftime\(")
# (module, a part of the line): why it is not in the language shown. Logs and messages for the log, sandbox-ai's
# arguments and its ISO times, file names, style sheets, and what the test of the line names.
NOT_SHOWN = {
    ("test_actions_profiles.py", "self.rate.setText(f\"{profile['rate']:g}\""): "a field's text that sandbox-ai's --rate reads back",
    ("activity_page.py", 'today = today or time.strftime("%Y-%m-%d")'): "compared only",
    ("activity_page.py", 'day = time.strftime("%Y-%m-%d", time.localtime(moment))'): "compared only",
    ("activity_page.py", 'when = time.strftime("%Y-%m-%d %H:%M:%S"'): "the text export (a file, ISO)",
    ("browser_tabs.py", "AUTO_CLOSE_MS / 1000:g} s"): "the log",
    ("crashguard.py", "fromtimestamp(max(0, since - 60))"): "journalctl's --since",
    ("crashguard.py", 'fromtimestamp(float(when)).strftime'): "the crash report (English: it goes to the log)",
    ("device_window.py", "font-size: {size:.1f}pt"): "a style sheet",
    ("button_icons.py", 'points.append(f"{12 + radius * math.sin(angle):.2f}'): "an SVG drawing's coordinates",
    ("button_icons.py", 'return (f\'<g transform="translate({x:g} {y:g}) scale({scale:g})"'): "an SVG drawing's transform",
    ("applog.py", 'return f"{value:.2f} s"'): "the log",
    ("board_view.py", 'self.host(), time.strftime("%H:%M:%S")'): "a draft's key",
    ("ui_launch.py", 'self.host(), time.strftime("%H:%M:%S")'): "a draft's key",
    ("backend.py", "no answer within {timeout:g} s"): "the log, an error for the log",
    ("backend.py", ".damaged-{time.strftime("): "a file name",
    ("state.py", ".damaged-{time.strftime("): "a file name",
    ("reports.py", "sandbox-ai-report-{label}-{time.strftime("): "a file name",
    ("backend.py", 'time.strftime("%Y-%m-%dT%H:%M:%SZ"'): "sandbox-ai's ISO time (UTC)",
    ("pty_bridge.py", 'json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ"'): "the kills log's ISO time (UTC, a file)",
    ("llm_params_view.py", '"--memory", f"{self.memory.value():g}"'): "sandbox-ai's argument",
    ("ui_dialogs.py", 'else f"{cpus:g}"'): "the --cpus field: sandbox-ai's argument",
    ("monitor_page.py", 'amount = f"{usd:.2f}"'): "sandbox-ai spend raise's argument (the question shows l10n's)",
    ("widgets.py", "(timeout {self.timeout:g} s)"): "the log",
    ("widgets.py", '(f" (timeout {timeout:g} s)"'): "the log",
    ("theme.py", "stop:{i / (len(gradient) - 1):.2f}"): "a style sheet",
    ("single_instance.py", "within {QUIT_WAIT:g} s"): "the log",
    ("single_instance.py", "within {ASK_FOR:g} s"): "the log",
    ("wizard_llm.py", 'f"{value:.1f}B".replace(".0B", "B")'): "a model's size as models are named (7B, 1.5B)",
    ("terminal.py", "closes by itself in {AUTO_CLOSE_MS / 1000:g} s"): "the log",
}


def test_no_number_or_date_is_formatted_by_hand_where_it_is_shown():
    found, used = [], set()
    for path in sorted(APP.glob("*.py")):
        if path.name == "l10n.py" or path.name.startswith("intro"):  # (the intro's timelines: seconds of an animation)
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not HAND.search(line) or line.lstrip().startswith("#"):
                continue
            known = [key for key in NOT_SHOWN if (key[0] == head_of(path.name) or (key[0] == "backend.py" and is_backend_file(path.name))) and key[1] in line]
            if known:
                used.update(known)
            else:
                found.append(f"{path.name}:{number}: {line.strip()[:120]}")
    assert found == [], "format these through l10n (or name why not in NOT_SHOWN):\n" + "\n".join(found)
    assert used == set(NOT_SHOWN), f"no longer there: {sorted(set(NOT_SHOWN) - used)}"


def test_an_unparsable_time_is_shown_printable_and_cut():
    """Review 2026-12-02 r3-10: a "started"/"ended" value that is no time came back as it was (str(text)): a session
    record the agent can write may hold control characters or a page of text there."""
    from sandbox_ai_app import widgets
    assert widgets.local_time("not a time") == "not a time" and widgets.local_time(None) == ""
    shown = widgets.local_time("evil\x1b[31m\x07" + "x" * 500)
    assert "\x1b" not in shown and "\x07" not in shown and "\\x1b" in shown and len(shown) <= 64
