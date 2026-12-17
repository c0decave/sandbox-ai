# Languages: English, German, Polish, Finnish

Step 1 (2026-11-26, branch feature/i18n-infra) built the ground for Polish (pl) and Finnish (fi) and read the German;
step 2 writes the Polish and Finnish texts into the files below. The words of the program are decided once in
[i18n-glossary.md](i18n-glossary.md).

## Where a user-facing text is translated today

| Area | Where | English + German | Polish, Finnish |
|---|---|---|---|
| The app's texts | `projects/sandbox-ai-app/sandbox_ai_app/texts/en_de_NN.py` `TEXTS`, merged by `i18n.py` (`tr()`, `N_()`) | in the table | `lang/pl.py`, `lang/fi.py` (each the merge of `lang/pl_app_NN.py`) |
| The Help's sections | `help_content.py` (`Section`: title, body), `help_pages.py` (first view: summary, "How do I…" steps) | `tours.Text(en, de)` pairs | `lang/pl_help.py`, `lang/fi_help.py` (line by line) |
| The (?) texts, the columns' and settings' explanations | `help_texts.py` (`TIPS`, `TERMS`, `SETTING_TIPS`; the parts' and pages' (?)s are app keys) | `Text` pairs | `lang/pl_tips.py`, `lang/fi_tips.py` |
| The tours | `tours.py` (`AREA_TOURS`, `TASK_TOURS`); the guided tour (`guide.py`) uses app keys | `Text` pairs | `lang/pl_tours.py`, `lang/fi_tours.py` |
| The options' labels | `labels.py` `OPTION_LABELS` | `(en, de)` pairs | `lang/pl_labels.py`, `lang/fi_labels.py` |
| The web interface | `sandbox/web/i18n.js` `TEXTS` (2794 entries, `t()`), its fixed HTML (`data-i18n`) | German in the table, the key is the English | `sandbox/web/lang/pl.js`, `sandbox/web/lang/fi.js` |
| The web interface's Help | `sandbox/web/help.json`, exported from `help_content.py` by `scripts/export_web_help.py` | from the app | from the app's `lang/*_help.py` (export again) |
| Presets | `sandbox/presets/*.json` `translations` (`{"de": {title, description}}`), `sandbox/presets.py` `CATEGORY_INFO` | in each preset | `translations.pl` / `.fi` in each preset (the app takes it when there; not counted by the script yet) |
| Videos | `sandbox-ai-app-NN-PAGE-LL.mp4/.vtt`, not in Git (`videos.py`) | en, de | none yet: the English video is shown |
| Qt's own words (dialog buttons, a field's menu) | `qtbase_LL.qm` of PySide6 (`main.qt_translations`) | Qt's | Qt's `qtbase_pl`, `qtbase_fi` (shipped with PySide6) |
| Numbers, dates, sizes | `l10n.py` (`number`, `decimal`, `size`, `date`, `date_time`, `day_time`, `clock`; `widgets.number`, `widgets.local_time`, `files.size_text` are these), the web's `numberText`, `bytesText`, `dateTimeText` (i18n.js, Intl) | 12,345 / 12.345, 2026-11-26 / 26.11.2026 | 12 345, 1 234,5, 26.11.2026, 1,5 KiB |
| Sorting, search | `widgets.collator` (a table's text column), `files_page.name_collator` (file names); `l10n.fold` (the Help's, tours', presets' search, the File manager's quick filter) | the language's alphabet | ł after l, å ä ö after z; "zrodlo" finds "źródło" |

English only, on purpose: the command line (`sandbox-ai`'s messages and `--help`), every log (`launcher.log`,
the app's log), what a server or host answers (shown as it comes, the web interface names a known refusal in its
own words: `ERROR_CODES`), the agents' skill and kits, the installer and the desktop file
(`packaging/sandbox-ai.desktop`). The documentation is English and German (README_DE.md, QUICKSTART_DE.md ...).
Where the app shows what sandbox-ai printed (a check's output, an install's lines in the Hosts page's Updates tab,
the log window, a terminal tab) it shows it as it came, in English, unchanged: printable() only makes control
characters visible; its numbers and dates stay sandbox-ai's (ISO times in UTC, "1.5 GiB") - only what the app writes
itself is in the language. The crash report of the last run and the text export of the Activity page are English
and ISO too (they go to the log and to files).

## Besides the words (2026-11-26, branch feature/l10n-layout)

- **Numbers, sizes, dates.** Every number, size and date the app shows goes through `l10n.py` (the table above);
  `tests/test_l10n_formats.py` finds a new place that formats by hand (`f"{n:.1f}"`, `f"{n:,}"`, `:g`,
  `strftime`) and names those that stay (logs, sandbox-ai's arguments, file names, style sheets). Polish and
  Finnish group thousands with a no-break space also in a number of four digits (1 234), as the brief of step 2
  says (CLDR leaves a Polish four-digit number ungrouped); times are 24 h in every language. The web interface
  formats through Intl with the page's language (never the browser's locale): Finnish times as Intl writes them
  (26.11.2026 klo 10.05.07).
- **Sorting.** A table's text column, sorted by the human, follows the language shown (`widgets.collator`:
  QCollator, ICU on Linux, the system's on macOS; letter case ignored). The File manager's names follow the system's
  locale, else the language (`files_page.name_collator`: names on disk). Byte order stays where names are
  identifiers sandbox-ai chose or checks (sessions, secrets, hosts, kits: listed as sandbox-ai lists them).
- **Search.** The Help's index, the tour search, the preset gallery and the File manager's quick filter fold case
  and a letter's marks on both sides (`l10n.fold`: casefold, NFKD, ł→l): "zrodlo" finds "źródło", "kaynnista"
  "käynnistä", and typing the letters finds them too. Decided so for Finnish as well (ä and a are two letters there,
  but a search that finds more never misses what was meant). The Help searched only English and German before: a
  Polish section title was never found. The file search (contents) and the log's filter keep their case rule and
  never fold marks: they look for exactly what was typed.
- **Fonts.** The shipped fonts (Atkinson Hyperlegible Next and Mono, OpenDyslexic, Lexend; the web's .woff2 copies)
  and every installed font a theme or the Settings name have ąćęłńóśźż ĄĆĘŁŃÓŚŹŻ åäö ÅÄÖ (`test_l10n_fonts.py`,
  QRawFont: the font itself, no fallback).
- **Keyboard.** One Alt letter per menu and per entry in every language (`widgets.unique_mnemonics`: Finnish
  &Asenna/&Asetukset and Polish &Plik/&Przejdź had one; the second takes its next free letter); none alike in a
  dialog, Qt's own buttons included (`test_dialog_keys`). Shortcuts shown by Qt (menus, tooltips built with
  `QKeySequence.toString(NativeText)`) are named as Qt's translation names keys (Finnish Vaihto, Askelpalautin,
  Sarkain); a key written inside a text (`(Ctrl+Shift+K)`) is the translator's.
- **Qt's own words** (dialog buttons, a text field's menu, the file and colour dialogs): `qtbase_de/pl/fi.qm` of
  PySide6-Essentials, kept by the AppImage's and the macOS app's builds (they remove only Qt's tools'
  translations), a dependency of the PyPI packages; `--self-test` names the languages they load in and
  `scripts/e2e_package.sh` checks de pl fi in every package it starts the app of.
- **Layout.** The pages, panels, tab rows, headers, lists, menus and the Operator window are measured in all four
  languages (`tests/test_l10n_layout.py`, the dialog audit's guards with Polish and Finnish runs): see
  `docs/reviews/l10n-layout-2026-11-26.md`, also for the texts too long for their place.

## The design

- `i18n.LANGUAGES = ("en", "de", "pl", "fi")`; `BUILT_IN = ("en", "de")` stay in `texts/en_de_NN.py` (data modules of at most 3000 lines, merged into `i18n.TEXTS`; a key may be in one part only, `texts.merge` refuses a second one, `tests/test_i18n_parts.py` reads the parts as source too);
  `ADDED = ("pl", "fi")` each in files of their own, `NAMES` each in its own language (English, Deutsch, Polski,
  Suomi). Settings > Appearance, the Help's language and the web interface list them so.
- A file per added language and area, keyed exactly as the English is given today (an app key with its
  `context|`): `{English key: text}`. `lang/pl.py` (the merge of its parts `lang/pl_app_01.py` ..., at most 3000 lines each, each holding whole chunks under their markers) is read by `set_language("pl")` at start, never at import;
  the Help's, tips', tours' and labels' files when a text of them is first shown (`i18n.texts_of`). English and
  German start as before (measured: below).
- A text a language does not have yet is the English one: `tr()`, `i18n.say(Text)`, `i18n.text_in()`; a text of
  several lines (the Help's paragraphs and bullets) line by line, so a section half translated shows each line
  in Polish or in English, never empty, never a crash.
- `system` follows `$SANDBOX_AI_APP_LANGUAGE`, then `$LC_ALL`, `$LC_MESSAGES`, `$LANG`, `$LANGUAGE`: de_*, pl_*,
  fi_*, else English. The web page: what was chosen there, else the first of the browser's languages
  (`navigator.languages`, its Accept-Language) the page has. `web/lang/pl.js` is loaded as a script of the service
  (`/static/lang/pl.js`, CSP `script-src 'self'`) when Polish is chosen; the page is drawn anew when it is there.
- Plural: English and German keep their texts ("{count} item(s)"). An added language may give a counting text as
  its CLDR forms: `{"one": "{count} plik", "few": "{count} pliki", "many": "{count} plików", "other": "{count}
  pliku"}` (Polish: one, few, many; `other` for a fraction) or `{"one": "{count} tiedosto", "other": "{count}
  tiedostoa"}` (Finnish: the partitive after every number but 1). `"n": "files"` names the placeholder that
  counts when it is not `{count}`. `i18n.plural_category()` and i18n.js `pluralCategory()` are the same rules.
  Every call site passes the count as a number (checked for the 87 "(s)" texts: 51 `len(...)`, the others ints),
  so no call had to change; the code that picks "1 day ago" or "{days} days ago" itself works too (the second
  takes its forms). A chunk entry names its counting placeholders (`"counts"`: 331 texts of the app).
- The guards (`sandbox_ai_app/i18n_catalog.py` `check()`, run by `tests/test_i18n_languages.py`,
  `tests/test_web_i18n.py` and `scripts/i18n_coverage.py --check`) for every file: each key is an English text of
  its area (no orphan: an English text that changed leaves its old translation an orphan), the `{placeholders}`
  and the `` `code` `` of a translation are exactly its English text's, no `context|` left in, nothing empty, no
  HTML the English has not, plural forms only the language's (and `other`). Missing entries are no failure.
- A text of an area that is an app key (a (?) or tour step built from one) is translated once, in `lang/pl.py`; a
  text without words (a command `$ sandbox-ai ...`, a placeholder alone) is not listed. A text whose German is its
  English ("Teams", "Host") is listed: Polish may need its own word.

## Coverage and chunks

```
python3 scripts/i18n_coverage.py                 # report, check, write the missing entries
python3 scripts/i18n_coverage.py --check         # report and check only: exit 1 on a problem
python3 scripts/i18n_coverage.py --language pl   # one language
```

It prints per language and area `translated / total` and the file, and writes what is missing into
`scripts/i18n_chunks/LANGUAGE/AREA-NN.json` (not in Git: written again by each run). An entry's chunk is a hash
of its key (`i18n_catalog.chunk_of`), with a fixed number of chunks per area (`i18n_catalog.CHUNKS`: app 20, help
4, tips 1, tours 1, labels 1, web 7; about 400 entries each), so it never moves while texts are added and
translated; a chunk translated whole has no file. The (?) texts are built from the board's parts and need PySide6:
run the script with the app's Python to count them (without it that area is said to be left out).

On 2026-11-26 (with the sample of step 1): app 54 / 8131, help 7 / 1329, tips 2 / 353, tours 6 / 430, labels
1 / 132, web 25 / 2785 - the same for both languages.

A chunk file:

```json
{"language": "pl", "area": "app", "chunk": 12, "file": "projects/sandbox-ai-app/sandbox_ai_app/lang/pl_app_02.py",
 "marker": "# == app-12 ==", "missing": 405,
 "entries": [{"key": "tab|Open", "en": "Open", "de": "Offen", "context": "tab"},
             {"key": "{count} item(s) cut: ...", "en": "...", "de": "...", "counts": ["count"]}]}
```

## Workflow for a translator (step 2)

1. Take one chunk: `python3 scripts/i18n_coverage.py --language pl`, then `scripts/i18n_chunks/pl/app-12.json`
   (one translator per chunk file).
2. Write each entry into the file the chunk names, directly under its marker line (`# == app-12 ==` in
   the part file the chunk's `file` names, `lang/pl_app_NN.py`, `// == web-03 ==` in `sandbox/web/lang/pl.js`): `'English key': 'Polish',` - the key copied
   exactly from `"key"` (with its `context|`), the text without it. Entries of different chunks never meet in a
   merge. Python files: a string literal per entry (`repr()` quoting); the web files: JSON strings, one entry a
   line.
3. Words: [i18n-glossary.md](i18n-glossary.md). The `de` of an entry shows how the German reads (its terms, its
   length); translate the English. Keep every `{placeholder}`, every `` `command` ``, option (`--mode`), file
   name, product name and the security modes' names (lax, low, medium, high, paranoid) exactly. Polish and
   Finnish address the user as their software does where German says Sie: the imperative without a pronoun
   (pl `Wybierz plik`, fi `Valitse tiedosto`), never "Pan/Pani". Short and precise, as long as the German at most
   (tests/test_explanations.py has German's limits for pl and fi).
4. A counting text (`"counts"`): its plural forms as a dict (above); a text that counts two things can name one
   (`"n"`) and say the other without a number word.
5. Check: `python3 scripts/i18n_coverage.py --check --language pl` (no problem, the share grows), then the
   tests: `tests/test_i18n_languages.py` (app) and `tests/test_web_i18n.py` (core). A Help, (?) or app text
   that the web interface's Help shows changes `sandbox/web/help.json`: `python3 scripts/export_web_help.py`.
6. Look at it: `SANDBOX_AI_APP_LANGUAGE=pl sandbox-ai-app`, the web interface with Polski chosen.

A new English text (another branch) is shown in English in Polish until a translator adds it; an English text
that changes leaves its translation an orphan, which the guards name: translate it again under its new key.

## Start-up time (measured 2026-11-26)

`sandbox-ai-app --self-test` offscreen, the base (0.2.14) and this branch run in turn, 12 runs each, median (another
test suite ran on the machine at the same time: a spread of about 0.3 s):

| | before | after |
|---|---|---|
| en | 1.90 s | 1.85 s |
| de | 1.75 s | 1.76 s |
| pl | - | 1.57 s (7 runs) |

`import i18n` and `set_language()`: 16 ms in English before and after. In English and German no file of `lang/` is
imported (tests/test_i18n_languages.py checks it) and `tr()` takes the path it took before.
