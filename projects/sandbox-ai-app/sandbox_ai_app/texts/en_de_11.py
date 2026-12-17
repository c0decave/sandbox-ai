"""English and German texts of the app, part 11 of 13 (i18n.TEXTS: every entry has both). Devices detected on the board's host, a running sandbox's devices (device_picker...

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == Devices detected on the board's host, a running sandbox's devices (device_picker, live_devices; 2026-11-19) ==
    '--gpu cannot change while it runs: set it on the part and start again': {
        'en': '--gpu cannot change while it runs: set it on the part and start again',
        'de': '--gpu kann sich während des Laufs nicht ändern: Stellen Sie sie am Teil ein und starten Sie neu'},
    'A GPU (--gpu) cannot be given while it runs: set it on the part and start again (a restart takes it).': {
        'en': 'A GPU (--gpu) cannot be given while it runs: set it on the part and start again (a restart takes it).',
        'de': 'Eine GPU (--gpu) kann nicht während des Laufs übergeben werden: Stellen Sie sie am Teil ein und starten Sie neu (ein Neustart übernimmt sie).'},
    'A device is a path under /dev or usb:VENDOR:PRODUCT[:SERIAL]: {value}': {
        'en': 'A device is a path under /dev or usb:VENDOR:PRODUCT[:SERIAL]: {value}',
        'de': 'Ein Gerät ist ein Pfad unter /dev oder usb:HERSTELLER:PRODUKT[:SERIENNUMMER]: {value}'},
    'Add device now…': {
        'en': 'Add device now…',
        'de': 'Gerät jetzt hinzufügen…'},
    'Added': {
        'en': 'Added',
        'de': 'Hinzugefügt'},
    'Also for later starts': {
        'en': 'Also for later starts',
        'de': 'Auch für spätere Starts'},
    'Also give {value} to the later starts of this board (its Devices part)?': {
        'en': 'Also give {value} to the later starts of this board (its Devices part)?',
        'de': '{value} auch den späteren Starts dieses Boards geben (sein Teil Geräte)?'},
    'Cameras and video': {
        'en': 'Cameras and video',
        'de': 'Kameras und Video'},
    'Detect devices again': {
        'en': 'Detect devices again',
        'de': 'Geräte erneut erkennen'},
    'Device to add now': {
        'en': 'Device to add now',
        'de': 'Jetzt hinzuzufügendes Gerät'},
    'Devices of {run} now:': {
        'en': 'Devices of {run} now:',
        'de': 'Geräte von {run} jetzt:'},
    'Devices of {run} on {host} now:': {
        'en': 'Devices of {run} on {host} now:',
        'de': 'Geräte von {run} auf {host} jetzt:'},
    'GPU (--gpu)': {
        'en': 'GPU (--gpu)',
        'de': 'Grafikkarte (--gpu)'},
    'Given at the start: it stays until the sandbox ends (only a device added during the run can be taken away)': {
        'en': 'Given at the start: it stays until the sandbox ends (only a device added during the run can be taken away)',
        'de': 'Beim Start übergeben: es bleibt, bis die Sandbox endet (nur ein während des Laufs hinzugefügtes Gerät kann weggenommen werden)'},
    'Input devices': {
        'en': 'Input devices',
        'de': 'Eingabegeräte'},
    'No devices detected on {host}: type a path or usb:VENDOR:PRODUCT[:SERIAL].': {
        'en': 'No devices detected on {host}: type a path or usb:VENDOR:PRODUCT[:SERIAL].',
        'de': 'Keine Geräte auf {host} erkannt: Geben Sie einen Pfad oder usb:HERSTELLER:PRODUKT[:SERIENNUMMER] ein.'},
    'No devices detected on this computer: type a path or usb:VENDOR:PRODUCT[:SERIAL].': {
        'en': 'No devices detected on this computer: type a path or usb:VENDOR:PRODUCT[:SERIAL].',
        'de': 'Keine Geräte auf diesem Rechner erkannt: Geben Sie einen Pfad oder usb:HERSTELLER:PRODUKT[:SERIENNUMMER] ein.'},
    'No devices given to it.': {
        'en': 'No devices given to it.',
        'de': 'Ihm sind keine Geräte gegeben.'},
    'Only this run': {
        'en': 'Only this run',
        'de': 'Nur dieser Lauf'},
    'Read the devices of {host} again (a device plugged in since)': {
        'en': 'Read the devices of {host} again (a device plugged in since)',
        'de': 'Die Geräte von {host} erneut lesen (ein seitdem eingestecktes Gerät)'},
    'Read the devices of this computer again (a device plugged in since)': {
        'en': 'Read the devices of this computer again (a device plugged in since)',
        'de': 'Die Geräte dieses Rechners erneut lesen (ein seitdem eingestecktes Gerät)'},
    'Read the devices of {host} and of {run} again': {
        'en': 'Read the devices of {host} and of {run} again',
        'de': 'Die Geräte von {host} und von {run} erneut lesen'},
    'Read the devices of this computer and of {run} again': {
        'en': 'Read the devices of this computer and of {run} again',
        'de': 'Die Geräte dieses Rechners und von {run} erneut lesen'},
    'Remove from the run': {
        'en': 'Remove from the run',
        'de': 'Aus dem Lauf entfernen'},
    'Remove {what} from {run}': {
        'en': 'Remove {what} from {run}',
        'de': '{what} aus {run} entfernen'},
    'Render nodes': {
        'en': 'Render nodes',
        'de': 'Render-Knoten'},
    'Serial ports': {
        'en': 'Serial ports',
        'de': 'Serielle Schnittstellen'},
    'Sound': {
        'en': 'Sound',
        'de': 'Ton'},
    'Take {what} away from {run}? What uses it there loses it.': {
        'en': 'Take {what} away from {run}? What uses it there loses it.',
        'de': '{what} von {run} wegnehmen? Was es dort benutzt, verliert es.'},
    'The devices of {host} could not be read: {error}. Type a path or usb:VENDOR:PRODUCT[:SERIAL].': {
        'en': 'The devices of {host} could not be read: {error}. Type a path or usb:VENDOR:PRODUCT[:SERIAL].',
        'de': 'Die Geräte von {host} konnten nicht gelesen werden: {error}. Geben Sie einen Pfad oder usb:HERSTELLER:PRODUKT[:SERIENNUMMER] ein.'},
    'The devices of this computer could not be read: {error}. Type a path or usb:VENDOR:PRODUCT[:SERIAL].': {
        'en': 'The devices of this computer could not be read: {error}. Type a path or usb:VENDOR:PRODUCT[:SERIAL].',
        'de': 'Die Geräte dieses Rechners konnten nicht gelesen werden: {error}. Geben Sie einen Pfad oder usb:HERSTELLER:PRODUKT[:SERIENNUMMER] ein.'},
    'The devices {host} has and {run} has not; a path under /dev or usb:VENDOR:PRODUCT[:SERIAL] may be typed': {
        'en': 'The devices {host} has and {run} has not; a path under /dev or usb:VENDOR:PRODUCT[:SERIAL] may be typed',
        'de': 'Die Geräte, die {host} hat und {run} nicht; ein Pfad unter /dev oder usb:HERSTELLER:PRODUKT[:SERIENNUMMER] kann eingegeben werden'},
    'The devices this computer has and {run} has not; a path under /dev or usb:VENDOR:PRODUCT[:SERIAL] may be typed': {
        'en': 'The devices this computer has and {run} has not; a path under /dev or usb:VENDOR:PRODUCT[:SERIAL] may be typed',
        'de': 'Die Geräte, die dieser Rechner hat und {run} nicht; ein Pfad unter /dev oder usb:HERSTELLER:PRODUKT[:SERIENNUMMER] kann eingegeben werden'},
    'USB devices': {
        'en': 'USB devices',
        'de': 'USB-Geräte'},
    'Virtual machines': {
        'en': 'Virtual machines',
        'de': 'Virtuelle Rechner'},
    'What {run} has could not be read: {error}': {
        'en': 'What {run} has could not be read: {error}',
        'de': 'Was {run} hat, konnte nicht gelesen werden: {error}'},
    'attached': {
        'en': 'attached',
        'de': 'angeschlossen'},
    'given at the start': {
        'en': 'given at the start',
        'de': 'beim Start übergeben'},
    'held: a question waits': {
        'en': 'held: a question waits',
        'de': 'angehalten: eine Frage wartet'},
    'restart needed': {
        'en': 'restart needed',
        'de': 'Neustart nötig'},
    'sandbox-ai on {host} cannot list its devices yet (update it there): type a path or usb:VENDOR:PRODUCT[:SERIAL].': {
        'en': 'sandbox-ai on {host} cannot list its devices yet (update it there): type a path or usb:VENDOR:PRODUCT[:SERIAL].',
        'de': 'Das sandbox-ai auf {host} kann seine Geräte noch nicht auflisten (aktualisieren Sie es dort): Geben Sie einen Pfad oder usb:HERSTELLER:PRODUKT[:SERIENNUMMER] ein.'},
    'sandbox-ai on this computer cannot list its devices yet (update it): type a path or usb:VENDOR:PRODUCT[:SERIAL].': {
        'en': 'sandbox-ai on this computer cannot list its devices yet (update it): type a path or usb:VENDOR:PRODUCT[:SERIAL].',
        'de': 'Das sandbox-ai auf diesem Rechner kann seine Geräte noch nicht auflisten (aktualisieren Sie es): Geben Sie einen Pfad oder usb:HERSTELLER:PRODUKT[:SERIENNUMMER] ein.'},
    'unplugged': {
        'en': 'unplugged',
        'de': 'ausgesteckt'},
    '{count} detected on {host}': {
        'en': '{count} detected on {host}',
        'de': '{count} auf {host} erkannt'},
    '{count} detected on this computer': {
        'en': '{count} detected on this computer',
        'de': '{count} auf diesem Rechner erkannt'},
    'refused by sandbox-ai, not offered (input devices, keyboards ...): {count}': {
        'en': 'refused by sandbox-ai, not offered (input devices, keyboards ...): {count}',
        'de': 'von sandbox-ai abgewiesen, nicht angeboten (Eingabegeräte, Tastaturen ...): {count}'},
    '{count} the run has already': {
        'en': '{count} the run has already',
        'de': '{count} hat der Lauf schon'},
    '{path} or {usb}': {
        'en': '{path} or {usb}',
        'de': '{path} oder {usb}'},
    'Other devices under /dev': {
        'en': 'Other devices under /dev',
        'de': 'Andere Geräte unter /dev'},
    'Allowed this time only: the next same request is asked again ({keys})': {
        'en': 'Allowed this time only: the next same request is asked again ({keys})',
        'de': 'Nur dieses Mal erlaubt: Die nächste gleiche Anfrage wird wieder gefragt ({keys})'},
    'Every same request is allowed without a question until this sandbox stops; a resumed session asks once whether to release its destinations again ({keys})': {
        'en': 'Every same request is allowed without a question until this sandbox stops; a resumed session asks once whether to release its destinations again ({keys})',
        'de': 'Jede gleiche Anfrage wird ohne Frage erlaubt, bis diese Sandbox stoppt; eine fortgesetzte Sitzung fragt einmal, ob ihre Ziele wieder freigegeben werden ({keys})'},
    'Allowed now and remembered for the project: also at its later starts and resumed sessions, without a question (Forget… under Inspection › Remembered lifts it; {keys})': {
        'en': 'Allowed now and remembered for the project: also at its later starts and resumed sessions, without a question (Forget… under Inspection › Remembered lifts it; {keys})',
        'de': 'Jetzt erlaubt und für das Projekt gemerkt: auch bei seinen späteren Starts und fortgesetzten Sitzungen, ohne Frage (Vergessen… unter Inspektion › Gemerkt hebt es auf; {keys})'},
    'Ctrl+Enter': {
        'en': 'Ctrl+Enter',
        'de': 'Strg+Eingabe'},
    'Ctrl+Shift+Enter': {
        'en': 'Ctrl+Shift+Enter',
        'de': 'Strg+Umschalt+Eingabe'},
    'Ctrl+Shift+A': {
        'en': 'Ctrl+Shift+A',
        'de': 'Strg+Umschalt+A'},
    'Refused without a question: “Allow for this run” allows it until this sandbox stops.': {
        'en': 'Refused without a question: “Allow for this run” allows it until this sandbox stops.',
        'de': 'Ohne Frage abgelehnt: „Für diesen Lauf erlauben“ erlaubt es, bis diese Sandbox stoppt.'},
    'Answered already: “Allow for this run” allows it until this sandbox stops.': {
        'en': 'Answered already: “Allow for this run” allows it until this sandbox stops.',
        'de': 'Schon beantwortet: „Für diesen Lauf erlauben“ erlaubt es, bis diese Sandbox stoppt.'},
    "A canary's alarm is answered this once: Allow once lets the sandbox go on, Deny stops it.": {
        'en': "A canary's alarm is answered this once: Allow once lets the sandbox go on, Deny stops it.",
        'de': 'Der Alarm eines Canary wird nur dieses eine Mal beantwortet: Einmal erlauben lässt die Sandbox weiterlaufen, Ablehnen hält sie an.'},
    'A page is opened once: nothing is kept for it.': {
        'en': 'A page is opened once: nothing is kept for it.',
        'de': 'Eine Seite wird einmal geöffnet: Für sie wird nichts gemerkt.'},
    "{host} allows it at most {scope} (its policy, the run's security mode or the kind of question).": {
        'en': "{host} allows it at most {scope} (its policy, the run's security mode or the kind of question).",
        'de': '{host} erlaubt es höchstens {scope} (seine Richtlinie, der Sicherheitsmodus des Laufs oder die Art der Frage).'},
    'Pushes, requests, tool calls and devices are allowed at most for this run: none of them is kept for later sessions.': {
        'en': 'Pushes, requests, tool calls and devices are allowed at most for this run: none of them is kept for later sessions.',
        'de': 'Pushes, Anfragen, Werkzeugaufrufe und Geräte werden höchstens für diesen Lauf erlaubt: Keines davon wird für Folgesitzungen gemerkt.'},
    "Allowed at most {scope} here: the run's security mode.": {
        'en': "Allowed at most {scope} here: the run's security mode.",
        'de': 'Hier höchstens {scope} erlaubt: der Sicherheitsmodus des Laufs.'},
    "Allowed at most {scope} here: the administrator's policy (max_approval_scope).": {
        'en': "Allowed at most {scope} here: the administrator's policy (max_approval_scope).",
        'de': 'Hier höchstens {scope} erlaubt: die Richtlinie des Administrators (max_approval_scope).'},
    'Allowed once.': {
        'en': 'Allowed once.',
        'de': 'Einmal erlaubt.'},
    'Allowed for this run (until this sandbox stops).': {
        'en': 'Allowed for this run (until this sandbox stops).',
        'de': 'Für diesen Lauf erlaubt (bis diese Sandbox stoppt).'},
    'Allowed always (this project, later starts too).': {
        'en': 'Allowed always (this project, later starts too).',
        'de': 'Immer erlaubt (dieses Projekt, auch spätere Starts).'},
    'Refused once.': {
        'en': 'Refused once.',
        'de': 'Einmal abgelehnt.'},
    'Refused for this run.': {
        'en': 'Refused for this run.',
        'de': 'Für diesen Lauf abgelehnt.'},
    'Blocked always.': {
        'en': 'Blocked always.',
        'de': 'Immer gesperrt.'},
    "Copy the selected entries into the other pane's folder": {
        'en': "Copy the selected entries into the other pane's folder",
        'de': 'Die gewählten Einträge in den Ordner des anderen Bereichs kopieren'},
    '* any characters, ? one, [abc] one of them, [!abc] none of them, ** any number of folders (with a / the path below the folder is matched, else the name); without a wildcard a part of the name; a / at the end: folders only': {
        'en': '* any characters, ? one, [abc] one of them, [!abc] none of them, ** any number of folders (with a / the path below the folder is matched, else the name); without a wildcard a part of the name; a / at the end: folders only',
        'de': '* beliebige Zeichen, ? eines, [abc] eines davon, [!abc] keines davon, ** beliebig viele Ordner (mit einem / wird der Pfad unterhalb des Ordners verglichen, sonst der Name); ohne Platzhalter ein Teil des Namens; ein / am Ende: nur Ordner'},
    '*.txt, src/**/*.py, report - empty: every name': {
        'en': '*.txt, src/**/*.py, report - empty: every name',
        'de': '*.txt, src/**/*.py, bericht - leer: jeder Name'},
    'Open a file in the editor, a folder in the pane (as the pane opens it)': {
        'en': 'Open a file in the editor, a folder in the pane (as the pane opens it)',
        'de': 'Eine Datei im Editor öffnen, einen Ordner im Bereich (wie der Bereich ihn öffnet)'},
    'A search runs: Stop it first.': {
        'en': 'A search runs: Stop it first.',
        'de': 'Eine Suche läuft: Halten Sie sie zuerst an.'},
    'In {path} and its subfolders ({place})': {
        'en': 'In {path} and its subfolders ({place})',
        'de': 'In {path} und seinen Unterordnern ({place})'},
    'In {path} and its subfolders': {
        'en': 'In {path} and its subfolders',
        'de': 'In {path} und seinen Unterordnern'},
    'Cancelled: what was found until then is listed.': {
        'en': 'Cancelled: what was found until then is listed.',
        'de': 'Abgebrochen: Was bis dahin gefunden wurde, ist aufgelistet.'},
    'Choose a folder in the pane first.': {
        'en': 'Choose a folder in the pane first.',
        'de': 'Wählen Sie zuerst einen Ordner im Bereich.'},
    'Content contains': {
        'en': 'Content contains',
        'de': 'Inhalt enthält'},
    'Content contains:': {
        'en': 'Content contains:',
        'de': 'Inhalt enthält:'},
    'Delete the selected entries (asks first, with their full paths)': {
        'en': 'Delete the selected entries (asks first, with their full paths)',
        'de': 'Die gewählten Einträge löschen (fragt zuerst, mit ihren vollständigen Pfaden)'},
    'List every folder and file that was not searched, and why': {
        'en': 'List every folder and file that was not searched, and why',
        'de': 'Jeden Ordner und jede Datei auflisten, die nicht durchsucht wurden, und warum'},
    'How the search ended': {
        'en': 'How the search ended',
        'de': 'Wie die Suche endete'},
    'Show its folder in the pane, with the entry selected (double click, Enter)': {
        'en': 'Show its folder in the pane, with the entry selected (double click, Enter)',
        'de': 'Seinen Ordner im Bereich zeigen, mit dem Eintrag gewählt (Doppelklick, Enter)'},
    'Letter case counts in the names and the content': {
        'en': 'Letter case counts in the names and the content',
        'de': 'Groß- und Kleinschreibung zählt in den Namen und im Inhalt'},
    'Looked for in text files of up to {size} (files with NUL bytes are binary and left out; links are never read)': {
        'en': 'Looked for in text files of up to {size} (files with NUL bytes are binary and left out; links are never read)',
        'de': 'Gesucht in Textdateien bis {size} (Dateien mit NUL-Bytes sind binär und werden ausgelassen; Links werden nie gelesen)'},
    'Names:': {
        'en': 'Names:',
        'de': 'Namen:'},
    'Not a pattern: {pattern} ({error})': {
        'en': 'Not a pattern: {pattern} ({error})',
        'de': 'Kein Muster: {pattern} ({error})'},
    'Not searched': {
        'en': 'Not searched',
        'de': 'Nicht durchsucht'},
    'Not searched: {error}': {
        'en': 'Not searched: {error}',
        'de': 'Nicht durchsucht: {error}'},
    'Not searched…': {
        'en': 'Not searched…',
        'de': 'Nicht durchsucht…'},
    'Optional: only text files that hold this': {
        'en': 'Optional: only text files that hold this',
        'de': 'Optional: nur Textdateien, die dies enthalten'},
    'Search the folder and its subfolders (Enter)': {
        'en': 'Search the folder and its subfolders (Enter)',
        'de': 'Den Ordner und seine Unterordner durchsuchen (Enter)'},
    'Search this folder and its subfolders: names with wildcards, optionally the content ({shortcut})': {
        'en': 'Search this folder and its subfolders: names with wildcards, optionally the content ({shortcut})',
        'de': 'Diesen Ordner und seine Unterordner durchsuchen: Namen mit Platzhaltern, wahlweise den Inhalt ({shortcut})'},
    'Search this folder and its subfolders…': {
        'en': 'Search this folder and its subfolders…',
        'de': 'Diesen Ordner und seine Unterordner durchsuchen…'},
    'Search {name} and its subfolders': {
        'en': 'Search {name} and its subfolders',
        'de': 'Suchen in {name} und seinen Unterordnern'},
    'Search results': {
        'en': 'Search results',
        'de': 'Suchergebnisse'},
    'The folder searched': {
        'en': 'The folder searched',
        'de': 'Der durchsuchte Ordner'},
    'Searching': {
        'en': 'Searching',
        'de': 'Suche läuft'},
    'Searching… {progress}': {
        'en': 'Searching… {progress}',
        'de': 'Suche läuft… {progress}'},
    'Searching…': {
        'en': 'Searching…',
        'de': 'Suche läuft…'},
    'Search…': {
        'en': 'Search…',
        'de': 'Suchen…'},
    'Select entries first': {
        'en': 'Select entries first',
        'de': 'Wählen Sie zuerst Einträge'},
    'Select one entry': {
        'en': 'Select one entry',
        'de': 'Wählen Sie einen Eintrag'},
    'Show in folder': {
        'en': 'Show in folder',
        'de': 'Im Ordner zeigen'},
    'Stop the search: what was found until then stays listed': {
        'en': 'Stop the search: what was found until then stays listed',
        'de': 'Die Suche anhalten: Was bis dahin gefunden wurde, bleibt aufgelistet'},
    'Stopped after {count} entries looked at: search a smaller folder.': {
        'en': 'Stopped after {count} entries looked at: search a smaller folder.',
        'de': 'Nach {count} angesehenen Einträgen angehalten: Durchsuchen Sie einen kleineren Ordner.'},
    'Stopped after {seconds} s: what was found until then is listed. Search a smaller folder.': {
        'en': 'Stopped after {seconds} s: what was found until then is listed. Search a smaller folder.',
        'de': 'Nach {seconds} s angehalten: Was bis dahin gefunden wurde, ist aufgelistet. Durchsuchen Sie einen kleineren Ordner.'},
    'Stopped at {count} results: there are more. Narrow the pattern or search a smaller folder.': {
        'en': 'Stopped at {count} results: there are more. Narrow the pattern or search a smaller folder.',
        'de': 'Bei {count} Ergebnissen angehalten: Es gibt mehr. Schränken Sie das Muster ein oder durchsuchen Sie einen kleineren Ordner.'},
    'Stopping…': {
        'en': 'Stopping…',
        'de': 'Wird angehalten…'},
    'Copy the full paths of the selected entries to the clipboard, one per line': {
        'en': 'Copy the full paths of the selected entries to the clipboard, one per line',
        'de': 'Die vollständigen Pfade der gewählten Einträge in die Zwischenablage kopieren, einen je Zeile'},
    'The pane shows another place now: choose {place} there again, or search again.': {
        'en': 'The pane shows another place now: choose {place} there again, or search again.',
        'de': 'Der Bereich zeigt jetzt einen anderen Ort: Wählen Sie dort wieder {place} oder suchen Sie erneut.'},
    'and {count} more': {
        'en': 'and {count} more',
        'de': 'und {count} weitere'},
    'another file system is mounted there': {
        'en': 'another file system is mounted there',
        'de': 'dort ist ein anderes Dateisystem eingehängt'},
    'more than {depth} folders deep': {
        'en': 'more than {depth} folders deep',
        'de': 'mehr als {depth} Ordner tief'},
    '{count} file(s) are not text (binary) and were not looked into.': {
        'en': '{count} file(s) are not text (binary) and were not looked into.',
        'de': '{count} Dateien sind kein Text (binär) und wurden nicht durchsucht.'},
    '{count} file(s) larger than {size} were not looked into.': {
        'en': '{count} file(s) larger than {size} were not looked into.',
        'de': '{count} Dateien größer als {size} wurden nicht durchsucht.'},
    '{count} file(s) were not looked into: {size} of files were read already.': {
        'en': '{count} file(s) were not looked into: {size} of files were read already.',
        'de': '{count} Dateien wurden nicht durchsucht: {size} an Dateien waren schon gelesen.'},
    '{count} folder(s) more than {depth} deep were not searched: {names}': {
        'en': '{count} folder(s) more than {depth} deep were not searched: {names}',
        'de': '{count} Ordner, mehr als {depth} tief, wurden nicht durchsucht: {names}'},
    '{count} folder(s) or file(s) could not be read: {names}': {
        'en': '{count} folder(s) or file(s) could not be read: {names}',
        'de': '{count} Ordner oder Dateien konnten nicht gelesen werden: {names}'},
    '{count} folder(s) with another file system mounted in them were not searched: {names}': {
        'en': '{count} folder(s) with another file system mounted in them were not searched: {names}',
        'de': '{count} Ordner, in denen ein anderes Dateisystem eingehängt ist, wurden nicht durchsucht: {names}'},
    '{count} found in {seconds} s ({progress}).': {
        'en': '{count} found in {seconds} s ({progress}).',
        'de': '{count} gefunden in {seconds} s ({progress}).'},
    '{count} symbolic link(s) met, not followed.': {
        'en': '{count} symbolic link(s) met, not followed.',
        'de': '{count} symbolische Links gefunden, nicht verfolgt.'},
    'folders: {folders}, entries looked at: {entries}, found: {count}': {
        'en': 'folders: {folders}, entries looked at: {entries}, found: {count}',
        'de': 'Ordner: {folders}, angesehene Einträge: {entries}, gefunden: {count}'},
    '{path} could not be listed.': {
        'en': '{path} could not be listed.',
        'de': '{path} konnte nicht aufgelistet werden.'},
    '{path} is no longer there.': {
        'en': '{path} is no longer there.',
        'de': '{path} ist nicht mehr da.'},
    '{path}\nline {line}: {text}': {
        'en': '{path}\nline {line}: {text}',
        'de': '{path}\nZeile {line}: {text}'},
    'A sandbox on another host…': {
        'en': 'A sandbox on another host…',
        'de': 'Eine Sandbox auf einem anderen Host…'},
    'The sandboxes listed run on this machine. For one on another host of sandbox-ai hosts, the secret is sent there first (asked first), then given there': {
        'en': 'The sandboxes listed run on this machine. For one on another host of sandbox-ai hosts, the secret is sent there first (asked first), then given there',
        'de': 'Die gelisteten Sandboxen laufen auf diesem Rechner. Für eine auf einem anderen Host von sandbox-ai hosts wird das Geheimnis zuerst dorthin gesendet (mit Rückfrage), dann dort übergeben'},
    "Read the agents' and the sessions' logins again (on the host chosen)": {
        'en': "Read the agents' and the sessions' logins again (on the host chosen)",
        'de': 'Die Anmeldungen der Agenten und der Sitzungen neu lesen (auf dem gewählten Host)'},
    "an agent's login": {
        'en': "an agent's login",
        'de': 'die Anmeldung eines Agenten'},
    'a login, token or key (by its name)': {
        'en': 'a login, token or key (by its name)',
        'de': 'eine Anmeldung, ein Token oder Schlüssel (nach dem Namen)'},
    "an agent's provider keys": {
        'en': "an agent's provider keys",
        'de': 'die Anbieterschlüssel eines Agenten'},
    'holds a private key': {
        'en': 'holds a private key',
        'de': 'enthält einen privaten Schlüssel'},
    'holds a placeholder of a secret the launcher gave': {
        'en': 'holds a placeholder of a secret the launcher gave',
        'de': 'enthält einen Platzhalter eines Geheimnisses, das der Launcher gab'},
    'With logins and keys': {
        'en': 'With logins and keys',
        'de': 'Mit Anmeldungen und Schlüsseln'},
    'Export with logins and keys': {
        'en': 'Export with logins and keys',
        'de': 'Mit Anmeldungen und Schlüsseln exportieren'},
    'Login or key': {
        'en': 'Login or key',
        'de': 'Anmeldung oder Schlüssel'},
    'Take the logins, keys and secrets of its HOME into the archive too (asked first; {command})': {
        'en': 'Take the logins, keys and secrets of its HOME into the archive too (asked first; {command})',
        'de': 'Die Anmeldungen, Schlüssel und Geheimnisse seines HOME auch ins Archiv aufnehmen (wird zuerst gefragt; {command})'},
    '{count} files that hold a login or key are not listed (Settings: Hide logins and keys in file views).': {
        'en': '{count} files that hold a login or key are not listed (Settings: Hide logins and keys in file views).',
        'de': '{count} Dateien mit einer Anmeldung oder einem Schlüssel sind nicht aufgeführt (Einstellungen: Anmeldungen und Schlüssel in Dateiansichten ausblenden).'},
    '{file} is marked as a login or key ({why}): its text is shown only when you ask.': {
        'en': '{file} is marked as a login or key ({why}): its text is shown only when you ask.',
        'de': '{file} ist als Anmeldung oder Schlüssel markiert ({why}): Der Text wird nur auf Nachfrage gezeigt.'},
    'Write the folder of {name} - its records and its HOME as its agent left it, WITH its logins, keys and secrets - into {path}? Whoever has the archive can log in as you with them.': {
        'en': 'Write the folder of {name} - its records and its HOME as its agent left it, WITH its logins, keys and secrets - into {path}? Whoever has the archive can log in as you with them.',
        'de': 'Den Ordner von {name} - seine Aufzeichnungen und sein HOME, wie sein Agent es hinterließ, MIT seinen Anmeldungen, Schlüsseln und Geheimnissen - nach {path} schreiben? Wer das Archiv hat, kann sich damit als Sie anmelden.'},
    'Logins, keys and secrets left out ({count}) - the archive is made to be passed on; tick With logins and keys to take them in:': {
        'en': 'Logins, keys and secrets left out ({count}) - the archive is made to be passed on; tick With logins and keys to take them in:',
        'de': 'Anmeldungen, Schlüssel und Geheimnisse ausgelassen ({count}) - das Archiv ist zum Weitergeben gemacht; kreuzen Sie Mit Anmeldungen und Schlüsseln an, um sie aufzunehmen:'},
    'Show a login or key': {
        'en': 'Show a login or key',
        'de': 'Eine Anmeldung oder einen Schlüssel zeigen'},
    'Show the text of {file} ({why})? Anyone who sees this screen can read the login or key in it.': {
        'en': 'Show the text of {file} ({why})? Anyone who sees this screen can read the login or key in it.',
        'de': 'Den Text von {file} ({why}) zeigen? Wer diesen Bildschirm sieht, kann die Anmeldung oder den Schlüssel darin lesen.'},
    'Show it': {
        'en': 'Show it',
        'de': 'Zeigen'},
    'Warning: it holds a login or key ({why}) - do not pass this on.': {
        'en': 'Warning: it holds a login or key ({why}) - do not pass this on.',
        'de': 'Warnung: Sie enthält eine Anmeldung oder einen Schlüssel ({why}) - geben Sie sie nicht weiter.'},
    'Its logins, keys and secrets are in the archive: whoever has it can log in as you.': {
        'en': 'Its logins, keys and secrets are in the archive: whoever has it can log in as you.',
        'de': 'Seine Anmeldungen, Schlüssel und Geheimnisse sind im Archiv: Wer es hat, kann sich als Sie anmelden.'},
    'Hide logins and keys in file views': {
        'en': 'Hide logins and keys in file views',
        'de': 'Anmeldungen und Schlüssel in Dateiansichten ausblenden'},
    "Off (the default): files that look like logins or keys (~/.git-credentials, an agent's login, a private key) are listed in Memory… and Session files… and marked; their text is shown only when you ask. On: they are left out of those lists, also of other hosts' (hide_secrets in {path}). An export leaves them out either way unless you take them in.": {
        'en': "Off (the default): files that look like logins or keys (~/.git-credentials, an agent's login, a private key) are listed in Memory… and Session files… and marked; their text is shown only when you ask. On: they are left out of those lists, also of other hosts' (hide_secrets in {path}). An export leaves them out either way unless you take them in.",
        'de': 'Aus (Standard): Dateien, die wie Anmeldungen oder Schlüssel aussehen (~/.git-credentials, die Anmeldung eines Agenten, ein privater Schlüssel), werden in Gedächtnis… und Sitzungsdateien… aufgeführt und markiert; ihr Text wird nur auf Nachfrage gezeigt. An: Sie fehlen in diesen Listen, auch in denen anderer Hosts (hide_secrets in {path}). Ein Export lässt sie in jedem Fall aus, außer Sie nehmen sie auf.'},
    'Redact the activity records': {
        'en': 'Redact the activity records',
        'de': 'Aktivitätseinträge schwärzen'},
    'As recorded': {
        'en': 'As recorded',
        'de': 'Wie aufgezeichnet'},
    'As the agent sent it': {
        'en': 'As the agent sent it',
        'de': 'Wie der Agent sie gesendet hat'},
    'As forwarded upstream': {
        'en': 'As forwarded upstream',
        'de': 'Wie nach oben weitergeleitet'},
    'Show the request': {
        'en': 'Show the request',
        'de': 'Anfrage zeigen'},
    "As recorded: the entry as the proxy wrote it. As the agent sent it: only the agent's own request, without sandbox-ai's fields and what the proxy added or changed. As forwarded upstream: the request as it went on, the proxy's changes named. Logins are masked only with redaction on.": {
        'en': "As recorded: the entry as the proxy wrote it. As the agent sent it: only the agent's own request, without sandbox-ai's fields and what the proxy added or changed. As forwarded upstream: the request as it went on, the proxy's changes named. Logins are masked only with redaction on.",
        'de': 'Wie aufgezeichnet: der Eintrag, wie der Proxy ihn schrieb. Wie der Agent sie gesendet hat: nur die eigene Anfrage des Agenten, ohne die Felder von sandbox-ai und ohne das, was der Proxy hinzufügte oder änderte. Wie nach oben weitergeleitet: die Anfrage, wie sie weiterging, die Änderungen des Proxys benannt. Anmeldedaten sind nur mit Schwärzung maskiert.'},
    # == a start under a session's name that is taken, the agent's login before a start, a device sign-in in the
    # system browser (session_start.py, prerequisites.py, device_window.py; 0.1.149) ==
    'Sign in to {agent}': {
        'en': 'Sign in to {agent}',
        'de': 'Bei {agent} anmelden'},
    'One-time code': {
        'en': 'One-time code',
        'de': 'Einmal-Code'},
    'Sign-in page': {
        'en': 'Sign-in page',
        'de': 'Anmeldeseite'},
    'Continue only if you started this sign-in yourself. Never enter a code that a website or another person gave you.': {
        'en': 'Continue only if you started this sign-in yourself. Never enter a code that a website or another person gave you.',
        'de': 'Fahren Sie nur fort, wenn Sie diese Anmeldung selbst gestartet haben. Geben Sie nie einen Code ein, den Ihnen eine Website oder eine andere Person gegeben hat.'},
    'The link is on the clipboard.': {
        'en': 'The link is on the clipboard.',
        'de': 'Der Link liegt in der Zwischenablage.'},
    'The code has expired (15 minutes): start the sign-in again.': {
        'en': 'The code has expired (15 minutes): start the sign-in again.',
        'de': 'Der Code ist abgelaufen (15 Minuten): Starten Sie die Anmeldung erneut.'},
    'Puts the one-time code on the clipboard, to paste it into the page in your browser': {
        'en': 'Puts the one-time code on the clipboard, to paste it into the page in your browser',
        'de': 'Legt den Einmal-Code in die Zwischenablage, um ihn in die Seite in Ihrem Browser einzufügen'},
    'Open again': {
        'en': 'Open again',
        'de': 'Erneut öffnen'},
    "Opens the sign-in page in this computer's browser": {
        'en': "Opens the sign-in page in this computer's browser",
        'de': 'Öffnet die Anmeldeseite im Browser dieses Rechners'},
    "Puts the sign-in page's address on the clipboard": {
        'en': "Puts the sign-in page's address on the clipboard",
        'de': 'Legt die Adresse der Anmeldeseite in die Zwischenablage'},
    'Closes this window; the sign-in in the terminal goes on': {
        'en': 'Closes this window; the sign-in in the terminal goes on',
        'de': 'Schließt dieses Fenster; die Anmeldung im Terminal läuft weiter'},
    'The sign-in page of {agent} opened in your browser. Enter this one-time code there:': {
        'en': 'The sign-in page of {agent} opened in your browser. Enter this one-time code there:',
        'de': 'Die Anmeldeseite von {agent} wurde in Ihrem Browser geöffnet. Geben Sie dort diesen Einmal-Code ein:'},
    'Open the sign-in page of {agent} in a browser and enter this one-time code there:': {
        'en': 'Open the sign-in page of {agent} in a browser and enter this one-time code there:',
        'de': 'Öffnen Sie die Anmeldeseite von {agent} in einem Browser und geben Sie dort diesen Einmal-Code ein:'},
    "The code comes from the terminal on {host}; the browser is this computer's.": {
        'en': "The code comes from the terminal on {host}; the browser is this computer's.",
        'de': 'Der Code kommt aus dem Terminal auf {host}; der Browser ist der dieses Rechners.'},
    "The code comes from a terminal on another host; the browser is this computer's.": {
        'en': "The code comes from a terminal on another host; the browser is this computer's.",
        'de': 'Der Code kommt aus einem Terminal auf einem anderen Host; der Browser ist der dieses Rechners.'},
    '(see the terminal)': {
        'en': '(see the terminal)',
        'de': '(siehe Terminal)'},
    'Copied: paste it into the page in your browser.': {
        'en': 'Copied: paste it into the page in your browser.',
        'de': 'Kopiert: Fügen Sie ihn in die Seite in Ihrem Browser ein.'},
    'Opened in your browser.': {
        'en': 'Opened in your browser.',
        'de': 'In Ihrem Browser geöffnet.'},
    'There is no login for {agents} {place}: the sandbox would start without one, and the agent asks for it in its terminal. Log in to {agents} {place} now? `sandbox-ai login` runs in a terminal there - a sign-in with a one-time code opens its page in your browser - and the start goes on when it ends with a login, kept for every later sandbox of that agent there.': {
        'en': 'There is no login for {agents} {place}: the sandbox would start without one, and the agent asks for it in its terminal. Log in to {agents} {place} now? `sandbox-ai login` runs in a terminal there - a sign-in with a one-time code opens its page in your browser - and the start goes on when it ends with a login, kept for every later sandbox of that agent there.',
        'de': 'Für {agents} gibt es {place} keine Anmeldung: Die Sandbox würde ohne starten, und der Agent fragt in seinem Terminal danach. Jetzt {place} bei {agents} anmelden? `sandbox-ai login` läuft dort in einem Terminal - eine Anmeldung mit Einmal-Code öffnet ihre Seite in Ihrem Browser -, und der Start geht weiter, wenn es mit einer Anmeldung endet; sie bleibt dort für jede spätere Sandbox dieses Agenten.'},
    'Log in to {agents}': {
        'en': 'Log in to {agents}',
        'de': 'Bei {agents} anmelden'},
    'login of {name}': {
        'en': 'login of {name}',
        'de': 'Anmeldung von {name}'},
    'No terminal could be opened for the login. Run it yourself, then start again: {command}': {
        'en': 'No terminal could be opened for the login. Run it yourself, then start again: {command}',
        'de': 'Für die Anmeldung konnte kein Terminal geöffnet werden. Führen Sie sie selbst aus und starten Sie dann erneut: {command}'},
    'Not started: there is no login for {agents} {place}.': {
        'en': 'Not started: there is no login for {agents} {place}.',
        'de': 'Nicht gestartet: Für {agents} gibt es {place} keine Anmeldung.'},
    'Started without a login of {agents} {place}: the agent asks for it in its terminal (Codex: its device sign-in runs there first).': {
        'en': 'Started without a login of {agents} {place}: the agent asks for it in its terminal (Codex: its device sign-in runs there first).',
        'de': 'Ohne Anmeldung von {agents} {place} gestartet: Der Agent fragt in seinem Terminal danach (Codex: Seine Geräte-Anmeldung läuft dort zuerst).'},
    'Log in to {agent} in its terminal ({place}): the start goes on when it ends with a login.': {
        'en': 'Log in to {agent} in its terminal ({place}): the start goes on when it ends with a login.',
        'de': 'Melden Sie sich in seinem Terminal bei {agent} an ({place}): Der Start geht weiter, wenn es mit einer Anmeldung endet.'},
    'Log in now': {
        'en': 'Log in now',
        'de': 'Jetzt anmelden'},
    'Start without a login': {
        'en': 'Start without a login',
        'de': 'Ohne Anmeldung starten'},
    'The login of {agent} {place} did not end with a login (exit status {status}): not started.': {
        'en': 'The login of {agent} {place} did not end with a login (exit status {status}): not started.',
        'de': 'Die Anmeldung von {agent} {place} endete ohne Anmeldung (Exit-Status {status}): nicht gestartet.'},
    'There is no login for {agents} {place}.': {
        'en': 'There is no login for {agents} {place}.',
        'de': 'Für {agents} gibt es {place} keine Anmeldung.'},
    'A stopped session named {name} {place} belongs to {theirs}, not {agent}: the launcher does not start {agent} under that name.': {
        'en': 'A stopped session named {name} {place} belongs to {theirs}, not {agent}: the launcher does not start {agent} under that name.',
        'de': 'Eine gestoppte Sitzung namens {name} {place} gehört zu {theirs}, nicht zu {agent}: Der Launcher startet {agent} nicht unter diesem Namen.'},
    'A session named {name} is paused {place} ({theirs}).': {
        'en': 'A session named {name} is paused {place} ({theirs}).',
        'de': 'Eine Sitzung namens {name} ist {place} pausiert ({theirs}).'},
    'A start named {name} runs {place} in the foreground of another terminal or script ({theirs}; a task or --no-tmux): it has no terminal to attach to.': {
        'en': 'A start named {name} runs {place} in the foreground of another terminal or script ({theirs}; a task or --no-tmux): it has no terminal to attach to.',
        'de': 'Ein Start namens {name} läuft {place} im Vordergrund eines anderen Terminals oder Skripts ({theirs}; eine Aufgabe oder --no-tmux): Er hat kein Terminal, mit dem man sich verbinden könnte.'},
    'It is still starting.': {
        'en': 'It is still starting.',
        'de': 'Sie startet noch.'},
    'What sandbox-ai sees there: {seen}': {
        'en': 'What sandbox-ai sees there: {seen}',
        'de': 'Was sandbox-ai dort sieht: {seen}'},
    'Start as {name}': {
        'en': 'Start as {name}',
        'de': 'Als {name} starten'},
    'Session {name}': {
        'en': 'Session {name}',
        'de': 'Sitzung {name}'},
    'Not started: {why}': {
        'en': 'Not started: {why}',
        'de': 'Nicht gestartet: {why}'},
    'The start ended with an error (exit status {status}): its terminal shows why.': {
        'en': 'The start ended with an error (exit status {status}): its terminal shows why.',
        'de': 'Der Start endete mit einem Fehler (Exit-Status {status}): Sein Terminal zeigt, warum.'},
    'A session named {name} runs already {place} - with {theirs}, not {agent}.': {
        'en': 'A session named {name} runs already {place} - with {theirs}, not {agent}.',
        'de': 'Eine Sitzung namens {name} läuft schon {place} - mit {theirs}, nicht mit {agent}.'},
    'Its agent has ended (its tmux session is gone), its sandbox has not.': {
        'en': 'Its agent has ended (its tmux session is gone), its sandbox has not.',
        'de': 'Ihr Agent ist beendet (ihre tmux-Sitzung ist weg), ihre Sandbox nicht.'},
    'Attach to it': {
        'en': 'Attach to it',
        'de': 'Mit ihr verbinden'},
    'Continue it': {
        'en': 'Continue it',
        'de': 'Sie fortsetzen'},
    'Looking whether a session named {name} runs already…': {
        'en': 'Looking whether a session named {name} runs already…',
        'de': 'Es wird nachgesehen, ob schon eine Sitzung namens {name} läuft…'},
    '{name} is continued: its terminal is opened': {
        'en': '{name} is continued: its terminal is opened',
        'de': '{name} wird fortgesetzt: Sein Terminal wird geöffnet'},
    '(it is still starting: the tab waits for its terminal)': {
        'en': '(it is still starting: the tab waits for its terminal)',
        'de': '(sie startet noch: Der Tab wartet auf ihr Terminal)'},
    'A session named {name} runs {place} without a terminal to attach to (its start made none).': {
        'en': 'A session named {name} runs {place} without a terminal to attach to (its start made none).',
        'de': 'Eine Sitzung namens {name} läuft {place} ohne Terminal, mit dem man sich verbinden könnte (ihr Start hat keines angelegt).'},
    'A session named {name} runs already {place} ({theirs}).': {
        'en': 'A session named {name} runs already {place} ({theirs}).',
        'de': 'Eine Sitzung namens {name} läuft schon {place} ({theirs}).'},
    'Stop it and start': {
        'en': 'Stop it and start',
        'de': 'Sie stoppen und starten'},
    'Stop it and start {agent} as {name}': {
        'en': 'Stop it and start {agent} as {name}',
        'de': 'Sie stoppen und {agent} als {name} starten'},
    'Looking whether a session named {name} runs there already…': {
        'en': 'Looking whether a session named {name} runs there already…',
        'de': 'Es wird nachgesehen, ob dort schon eine Sitzung namens {name} läuft…'},
    "Stop {name}? Its agent ends; what it did not save is lost (a session's HOME is kept).": {
        'en': "Stop {name}? Its agent ends; what it did not save is lost (a session's HOME is kept).",
        'de': '{name} stoppen? Sein Agent endet; was er nicht gespeichert hat, geht verloren (das HOME einer Sitzung bleibt erhalten).'},
    'Not stopped': {
        'en': 'Not stopped',
        'de': 'Nicht gestoppt'},
    'Not started: a session named {name} is there already.': {
        'en': 'Not started: a session named {name} is there already.',
        'de': 'Nicht gestartet: Eine Sitzung namens {name} gibt es schon.'},
    'A device sign-in (a one-time code: Codex) opens its page in': {
        'en': 'A device sign-in (a one-time code: Codex) opens its page in',
        'de': 'Eine Geräte-Anmeldung (ein Einmal-Code: Codex) öffnet ihre Seite in'},
    'the system browser, by itself (the code is shown beside it)': {
        'en': 'the system browser, by itself (the code is shown beside it)',
        'de': 'dem System-Browser, von selbst (der Code wird daneben gezeigt)'},
    "the app's login browser": {
        'en': "the app's login browser",
        'de': 'dem Login-Browser der App'},
    'The sign-in page opened in your browser: {url}': {
        'en': 'The sign-in page opened in your browser: {url}',
        'de': 'Die Anmeldeseite wurde in Ihrem Browser geöffnet: {url}'},
    'This sandbox runs through Tor: its sign-in page is not opened on this computer, which would reach it with your own address. Copy the link and open it in Tor Browser.': {
        'en': 'This sandbox runs through Tor: its sign-in page is not opened on this computer, which would reach it with your own address. Copy the link and open it in Tor Browser.',
        'de': 'Diese Sandbox läuft über Tor: Ihre Anmeldeseite wird nicht auf diesem Rechner geöffnet, der sie mit Ihrer eigenen Adresse erreichen würde. Kopieren Sie den Link und öffnen Sie ihn im Tor Browser.'},
    'This sandbox runs behind the VPN or Tor profile {name}: its sign-in page is not opened on this computer, which would reach it past the VPN. Copy the link and open it in a browser behind it.': {
        'en': 'This sandbox runs behind the VPN or Tor profile {name}: its sign-in page is not opened on this computer, which would reach it past the VPN. Copy the link and open it in a browser behind it.',
        'de': 'Diese Sandbox läuft hinter dem VPN- oder Tor-Profil {name}: Ihre Anmeldeseite wird nicht auf diesem Rechner geöffnet, der sie am VPN vorbei erreichen würde. Kopieren Sie den Link und öffnen Sie ihn in einem Browser dahinter.'},
    'Its one-time code is shown in a window of its own.': {
        'en': 'Its one-time code is shown in a window of its own.',
        'de': 'Ihr Einmal-Code wird in einem eigenen Fenster gezeigt.'},
    'Its one-time code is in the terminal.': {
        'en': 'Its one-time code is in the terminal.',
        'de': 'Ihr Einmal-Code steht im Terminal.'},
    # == the storage check: Optimize…, Storage…, Settings › Storage (sandbox-ai gc --check) ==
    'Empty the download caches (filled again when needed)': {
        'en': 'Empty the download caches (filled again when needed)',
        'de': 'Die Download-Caches leeren (bei Bedarf wieder gefüllt)'},
    'Remove the build output and temp folders (made again by a build)': {
        'en': 'Remove the build output and temp folders (made again by a build)',
        'de': 'Build-Ausgabe und temporäre Ordner entfernen (von einem Build wieder erzeugt)'},
    'Remove the toolchains (installed again by their tools)': {
        'en': 'Remove the toolchains (installed again by their tools)',
        'de': 'Die Toolchains entfernen (von ihren Werkzeugen wieder installiert)'},
    'Remove old transcripts for good (never the newest)': {
        'en': 'Remove old transcripts for good (never the newest)',
        'de': 'Alte Transkripte endgültig entfernen (nie das neueste)'},
    'Pack the HOME into one archive (unpacked again when resumed)': {
        'en': 'Pack the HOME into one archive (unpacked again when resumed)',
        'de': 'Das HOME in ein Archiv packen (beim Fortsetzen wieder entpackt)'},
    'Unpack the HOME now': {
        'en': 'Unpack the HOME now',
        'de': 'Das HOME jetzt entpacken'},
    'Compact old transcripts in place (read as before)': {
        'en': 'Compact old transcripts in place (read as before)',
        'de': 'Alte Transkripte an Ort und Stelle komprimieren (gelesen wie zuvor)'},
    'Remove the old log files of its project': {
        'en': 'Remove the old log files of its project',
        'de': 'Die alten Protokolldateien seines Projekts entfernen'},
    'What Clean up… does (leftovers, logs compressed, expired starts)': {
        'en': 'What Clean up… does (leftovers, logs compressed, expired starts)',
        'de': 'Was Aufräumen… tut (Reste, Protokolle komprimiert, abgelaufene Starts)'},
    "Remove sandbox-ai's Podman images without a name": {
        'en': "Remove sandbox-ai's Podman images without a name",
        'de': 'Die namenlosen Podman-Images von sandbox-ai entfernen'},
    'Remove the log folders not written for half a year': {
        'en': 'Remove the log folders not written for half a year',
        'de': 'Die Protokollordner entfernen, in die ein halbes Jahr nichts geschrieben wurde'},
    'emptied the caches of {name} ({size})': {
        'en': 'emptied the caches of {name} ({size})',
        'de': 'die Caches von {name} geleert ({size})'},
    'compacted transcripts of {name} ({size})': {
        'en': 'compacted transcripts of {name} ({size})',
        'de': 'Transkripte von {name} komprimiert ({size})'},
    'packed the HOME of {name} ({size})': {
        'en': 'packed the HOME of {name} ({size})',
        'de': 'das HOME von {name} gepackt ({size})'},
    'removed the log folder {name} ({size})': {
        'en': 'removed the log folder {name} ({size})',
        'de': 'den Protokollordner {name} entfernt ({size})'},
    'Frees': {
        'en': 'Frees',
        'de': 'Gibt frei'},
    'Command': {
        'en': 'Command',
        'de': 'Befehl'},
    'Its HOME: {size} ({state})': {
        'en': 'Its HOME: {size} ({state})',
        'de': 'Sein HOME: {size} ({state})'},
    'The logs of its project: {size}; files not written for {days} days: {count} ({old})': {
        'en': 'The logs of its project: {size}; files not written for {days} days: {count} ({old})',
        'de': 'Die Protokolle seines Projekts: {size}; Dateien, in die seit {days} Tagen nichts geschrieben wurde: {count} ({old})'},
    'The workspace checkpoints of its project: {count}, {size}': {
        'en': 'The workspace checkpoints of its project: {count}, {size}',
        'de': 'Die Sicherungspunkte der Arbeitsordner seines Projekts: {count}, {size}'},
    '{size} could be freed (the notice comes above {threshold}).': {
        'en': '{size} could be freed (the notice comes above {threshold}).',
        'de': '{size} könnten frei werden (der Hinweis kommt über {threshold}).'},
    'The storage rules did: {what}': {
        'en': 'The storage rules did: {what}',
        'de': 'Die Speicherregeln haben: {what}'},
    'What could be freed': {
        'en': 'What could be freed',
        'de': 'Was frei werden könnte'},
    'Apply selected…': {
        'en': 'Apply selected…',
        'de': 'Ausgewählte übernehmen…'},
    'Apply selected': {
        'en': 'Apply selected',
        'de': 'Ausgewählte übernehmen'},
    'Tick all': {
        'en': 'Tick all',
        'de': 'Alle ankreuzen'},
    'Tick none': {
        'en': 'Tick none',
        'de': 'Keine ankreuzen'},
    'Check again': {
        'en': 'Check again',
        'de': 'Erneut prüfen'},
    'Measuring… (sandbox-ai gc --check)': {
        'en': 'Measuring… (sandbox-ai gc --check)',
        'de': 'Wird gemessen… (sandbox-ai gc --check)'},
    'Applying {count} item(s)…': {
        'en': 'Applying {count} item(s)…',
        'de': '{count} Einträge werden übernommen…'},
    'packed into {size}: unpacked again when it is resumed': {
        'en': 'packed into {size}: unpacked again when it is resumed',
        'de': 'gepackt in {size}: beim Fortsetzen wieder entpackt'},
    'Compacted transcripts: {count} ({size} saved)': {
        'en': 'Compacted transcripts: {count} ({size} saved)',
        'de': 'Komprimierte Transkripte: {count} ({size} gespart)'},
    'Storage of {name} on {host}': {
        'en': 'Storage of {name} on {host}',
        'de': 'Speicher von {name} auf {host}'},
    'Storage of {name} on this machine': {
        'en': 'Storage of {name} on this machine',
        'de': 'Speicher von {name} auf diesem Rechner'},
    'Optimize on {host}': {
        'en': 'Optimize on {host}',
        'de': 'Optimieren auf {host}'},
    'Optimize on this machine': {
        'en': 'Optimize on this machine',
        'de': 'Optimieren auf diesem Rechner'},
    'Run the command of each ticked item, one after another, on {host} - asked first': {
        'en': 'Run the command of each ticked item, one after another, on {host} - asked first',
        'de': 'Den Befehl jedes angekreuzten Eintrags nacheinander auf {host} ausführen - vorher gefragt'},
    'Run the command of each ticked item, one after another, on this machine - asked first': {
        'en': 'Run the command of each ticked item, one after another, on this machine - asked first',
        'de': 'Den Befehl jedes angekreuzten Eintrags nacheinander auf diesem Rechner ausführen - vorher gefragt'},
    'Tick every item of the list': {
        'en': 'Tick every item of the list',
        'de': 'Jeden Eintrag der Liste ankreuzen'},
    'Untick every item of the list': {
        'en': 'Untick every item of the list',
        'de': 'Bei jedem Eintrag der Liste das Kreuz entfernen'},
    'Measure again ({command})': {
        'en': 'Measure again ({command})',
        'de': 'Erneut messen ({command})'},
    'Tick what to do first.': {
        'en': 'Tick what to do first.',
        'de': 'Kreuzen Sie zuerst an, was getan werden soll.'},
    'Not measured: {error}': {
        'en': 'Not measured: {error}',
        'de': 'Nicht gemessen: {error}'},
    'Nothing could be freed.': {
        'en': 'Nothing could be freed.',
        'de': 'Nichts könnte frei werden.'},
    '{count} item(s); the biggest first. Hover one for its command.': {
        'en': '{count} item(s); the biggest first. Hover one for its command.',
        'de': '{count} Einträge; der größte zuerst. Zeigen Sie mit der Maus auf einen für seinen Befehl.'},
    'Run these {count} command(s) on {host}? What they remove is gone for good (caches and build output are made again when needed; compacted transcripts and packed HOMEs are read as before).': {
        'en': 'Run these {count} command(s) on {host}? What they remove is gone for good (caches and build output are made again when needed; compacted transcripts and packed HOMEs are read as before).',
        'de': 'Diese {count} Befehle auf {host} ausführen? Was sie entfernen, ist endgültig weg (Caches und Build-Ausgabe werden bei Bedarf wieder erzeugt; komprimierte Transkripte und gepackte HOMEs werden wie zuvor gelesen).'},
    'Run these {count} command(s) on this machine? What they remove is gone for good (caches and build output are made again when needed; compacted transcripts and packed HOMEs are read as before).': {
        'en': 'Run these {count} command(s) on this machine? What they remove is gone for good (caches and build output are made again when needed; compacted transcripts and packed HOMEs are read as before).',
        'de': 'Diese {count} Befehle auf diesem Rechner ausführen? Was sie entfernen, ist endgültig weg (Caches und Build-Ausgabe werden bei Bedarf wieder erzeugt; komprimierte Transkripte und gepackte HOMEs werden wie zuvor gelesen).'},
    'Not applied: {error}': {
        'en': 'Not applied: {error}',
        'de': 'Nicht übernommen: {error}'},
    'Applied {count} item(s).': {
        'en': 'Applied {count} item(s).',
        'de': '{count} Einträge übernommen.'},
    'Since the check of {time}: {growth}': {
        'en': 'Since the check of {time}: {growth}',
        'de': 'Seit der Prüfung von {time}: {growth}'},
    '{name} grew by {size} since the last check.': {
        'en': '{name} grew by {size} since the last check.',
        'de': '{name} ist seit der letzten Prüfung um {size} gewachsen.'},
    'What could be freed, each with how much, whether it is safe while starts run, and the exact command (hover a row). Tick what to do and Apply selected…: it is asked first, then each command runs on its own. Nothing is removed before.': {
        'en': 'What could be freed, each with how much, whether it is safe while starts run, and the exact command (hover a row). Tick what to do and Apply selected…: it is asked first, then each command runs on its own. Nothing is removed before.',
        'de': 'Was frei werden könnte, jeweils wie viel, ob es sicher ist, während Starts laufen, und der genaue Befehl (Maus auf eine Zeile). Kreuzen Sie an, was getan werden soll, und wählen Sie Ausgewählte übernehmen…: Es wird zuerst gefragt, dann läuft jeder Befehl für sich. Vorher wird nichts entfernt.'},
    'The storage of this start: its HOME by kind, the logs and checkpoints of its project, its growth since the last check, and what can be done with it - each with the expected saving and the exact command.': {
        'en': 'The storage of this start: its HOME by kind, the logs and checkpoints of its project, its growth since the last check, and what can be done with it - each with the expected saving and the exact command.',
        'de': 'Der Speicher dieses Starts: sein HOME nach Art, Protokolle und Sicherungspunkte seines Projekts, sein Wachstum seit der letzten Prüfung und was damit getan werden kann - jeweils mit der erwarteten Ersparnis und dem genauen Befehl.'},
    'Nothing to choose.': {
        'en': 'Nothing to choose.',
        'de': 'Nichts zu wählen.'},
    'about {size}': {
        'en': 'about {size}',
        'de': 'etwa {size}'},
    'safe': {
        'en': 'safe',
        'de': 'sicher'},
    'only while it is stopped': {
        'en': 'only while it is stopped',
        'de': 'nur, solange er gestoppt ist'},
    'Not done: {command}: {error}': {
        'en': 'Not done: {command}: {error}',
        'de': 'Nicht getan: {command}: {error}'},
    'Size at the storage check of {time}: {size}': {
        'en': 'Size at the storage check of {time}: {size}',
        'de': 'Größe bei der Speicher-Prüfung von {time}: {size}'},
    '{growth} since the check of {time}': {
        'en': '{growth} since the check of {time}',
        'de': '{growth} seit der Prüfung von {time}'},
    'Storage…': {
        'en': 'Storage…',
        'de': 'Speicher…'},
    'Storage': {
        'en': 'Storage',
        'de': 'Speicher'},
    "Only for starts of agents: an MCP server's sandbox keeps no HOME.": {
        'en': "Only for starts of agents: an MCP server's sandbox keeps no HOME.",
        'de': 'Nur für Starts von Agenten: Die Sandbox eines MCP-Servers bewahrt kein HOME auf.'},
    'Only a kept start (a session) has a HOME to look at.': {
        'en': 'Only a kept start (a session) has a HOME to look at.',
        'de': 'Nur ein aufbewahrter Start (eine Sitzung) hat ein HOME zum Ansehen.'},
    'Optimize…': {
        'en': 'Optimize…',
        'de': 'Optimieren…'},
    'What could be freed on this machine or the host chosen above - each with how much, its command and whether it is safe while starts run; tick and apply, asked first (sandbox-ai gc --check)': {
        'en': 'What could be freed on this machine or the host chosen above - each with how much, its command and whether it is safe while starts run; tick and apply, asked first (sandbox-ai gc --check)',
        'de': 'Was auf diesem Rechner oder dem oben gewählten Host frei werden könnte - jeweils wie viel, sein Befehl und ob es sicher ist, während Starts laufen; ankreuzen und übernehmen, vorher gefragt (sandbox-ai gc --check)'},
    "The selected start's storage: its HOME by kind, the logs and checkpoints of its project, its growth since the last check, and what can be freed - empty caches, compact or remove transcripts, pack - each with its saving and command ({command})": {
        'en': "The selected start's storage: its HOME by kind, the logs and checkpoints of its project, its growth since the last check, and what can be freed - empty caches, compact or remove transcripts, pack - each with its saving and command ({command})",
        'de': 'Der Speicher des gewählten Starts: sein HOME nach Art, Protokolle und Sicherungspunkte seines Projekts, sein Wachstum seit der letzten Prüfung und was frei werden kann - Caches leeren, Transkripte komprimieren oder entfernen, packen - jeweils mit Ersparnis und Befehl ({command})'},
    'Optimize': {
        'en': 'Optimize',
        'de': 'Optimieren'},
    'What could be freed on this host - each with how much, its command and whether it is safe while starts run; tick and apply, asked first (sandbox-ai gc --check)': {
        'en': 'What could be freed on this host - each with how much, its command and whether it is safe while starts run; tick and apply, asked first (sandbox-ai gc --check)',
        'de': 'Was auf diesem Host frei werden könnte - jeweils wie viel, sein Befehl und ob es sicher ist, während Starts laufen; ankreuzen und übernehmen, vorher gefragt (sandbox-ai gc --check)'},
    'Optimize the host': {
        'en': 'Optimize the host',
        'de': 'Den Host optimieren'},
    'Storage check': {
        'en': 'Storage check',
        'de': 'Speicher-Prüfung'},
    'weekly (the default)': {
        'en': 'weekly (the default)',
        'de': 'wöchentlich (Standard)'},
    'daily': {
        'en': 'daily',
        'de': 'täglich'},
    'Notice when more than this could be freed (GB)': {
        'en': 'Notice when more than this could be freed (GB)',
        'de': 'Hinweis, wenn mehr als das frei werden könnte (GB)'},
    'Name a start that grew more than (GB)': {
        'en': 'Name a start that grew more than (GB)',
        'de': 'Einen Start nennen, der mehr gewachsen ist als (GB)'},
    'The app checks what sandbox-ai keeps on this machine at its start and then as chosen, and says when more than the threshold could be freed; Optimize… on the Sessions page shows the plan ({command}).': {
        'en': 'The app checks what sandbox-ai keeps on this machine at its start and then as chosen, and says when more than the threshold could be freed; Optimize… on the Sessions page shows the plan ({command}).',
        'de': 'Die App prüft bei ihrem Start und dann wie gewählt, was sandbox-ai auf diesem Rechner aufbewahrt, und sagt, wenn mehr als die Schwelle frei werden könnte; Optimieren… auf der Seite Sitzungen zeigt den Plan ({command}).'},
    'Empty the download caches of starts unused for (days)': {
        'en': 'Empty the download caches of starts unused for (days)',
        'de': 'Die Download-Caches von Starts leeren, die nicht genutzt wurden seit (Tagen)'},
    'Compact transcripts older than (days)': {
        'en': 'Compact transcripts older than (days)',
        'de': 'Transkripte komprimieren, älter als (Tage)'},
    'Pack stopped kept starts unused for (days)': {
        'en': 'Pack stopped kept starts unused for (days)',
        'de': 'Gestoppte aufbewahrte Starts packen, die nicht genutzt wurden seit (Tagen)'},
    'Remove log folders not written for (days)': {
        'en': 'Remove log folders not written for (days)',
        'de': 'Protokollordner entfernen, in die nichts geschrieben wurde seit (Tagen)'},
    'Automatic rules, each off (0) unless set: applied by the storage check and by sandbox-ai gc, never to a start that runs (compacting transcripts excepted: safe while it runs); each action is logged and said in the next notice. In {path}.': {
        'en': 'Automatic rules, each off (0) unless set: applied by the storage check and by sandbox-ai gc, never to a start that runs (compacting transcripts excepted: safe while it runs); each action is logged and said in the next notice. In {path}.',
        'de': 'Automatische Regeln, jede aus (0), solange nicht gesetzt: ausgeführt von der Speicher-Prüfung und von sandbox-ai gc, nie für einen laufenden Start (außer dem Komprimieren der Transkripte: sicher, während er läuft); jede Aktion wird protokolliert und im nächsten Hinweis gesagt. In {path}.'},
    '{size} could be freed on this machine: Optimize… shows how.': {
        'en': '{size} could be freed on this machine: Optimize… shows how.',
        'de': '{size} könnten auf diesem Rechner frei werden: Optimieren… zeigt, wie.'},
    'Grew since the last check: {starts}': {
        'en': 'Grew since the last check: {starts}',
        'de': 'Seit der letzten Prüfung gewachsen: {starts}'},
    'The storage rules acted {count} time(s): {what}': {
        'en': 'The storage rules acted {count} time(s): {what}',
        'de': 'Die Speicherregeln haben {count}-mal gehandelt: {what}'},
    'storage rule: {what}': {
        'en': 'storage rule: {what}',
        'de': 'Speicherregel: {what}'},
    'Another host was chosen while the dry run ran: this answer is from {host} (asked at {time}), not from {now}. Run Dry run again for {now}.': {
        'en': 'Another host was chosen while the dry run ran: this answer is from {host} (asked at {time}), not from {now}. Run Dry run again for {now}.',
        'de': 'Während des Probelaufs wurde ein anderer Host gewählt: Diese Antwort kommt von {host} (gefragt um {time}), nicht von {now}. Starten Sie den Probelauf für {now} erneut.'},
    'The board changed while the dry run ran: this answer is for the board as it was at {time} on {host}. Run Dry run again for the board as it is now.': {
        'en': 'The board changed while the dry run ran: this answer is for the board as it was at {time} on {host}. Run Dry run again for the board as it is now.',
        'de': 'Das Board wurde während des Probelaufs geändert: Diese Antwort gilt für das Board, wie es um {time} auf {host} war. Starten Sie den Probelauf für das Board, wie es jetzt ist, erneut.'},
    'The form changed while the dry run ran: this answer is for the options as they were at {time} on {host}. Run Dry run again for the form as it is now.': {
        'en': 'The form changed while the dry run ran: this answer is for the options as they were at {time} on {host}. Run Dry run again for the form as it is now.',
        'de': 'Das Formular wurde während des Probelaufs geändert: Diese Antwort gilt für die Optionen, wie sie um {time} auf {host} waren. Starten Sie den Probelauf für das Formular, wie es jetzt ist, erneut.'},
    'out of date': {
        'en': 'out of date',
        'de': 'veraltet'},
    'Bridges wait': {
        'en': 'Bridges wait',
        'de': 'Brücken warten'},
    "The app was closed while the board's bridges waited for their sessions: they wait again, until {time} ({list}); you confirm each.": {
        'en': "The app was closed while the board's bridges waited for their sessions: they wait again, until {time} ({list}); you confirm each.",
        'de': 'Die App wurde geschlossen, während die Brücken des Boards auf ihre Sitzungen warteten: Sie warten wieder, bis {time} ({list}); Sie bestätigen jede.'},
    "The app was closed while the board's bridges waited for their sessions, and their wait is over: {list} not made. Make them on the Sessions page (New bridge…).": {
        'en': "The app was closed while the board's bridges waited for their sessions, and their wait is over: {list} not made. Make them on the Sessions page (New bridge…).",
        'de': 'Die App wurde geschlossen, während die Brücken des Boards auf ihre Sitzungen warteten, und ihre Wartezeit ist vorbei: {list} nicht erstellt. Erstellen Sie sie auf der Seite Sitzungen (Neue Brücke…).'},
    "Bridge waits kept from the app's last start could not be used and were dropped: {list}": {
        'en': "Bridge waits kept from the app's last start could not be used and were dropped: {list}",
        'de': 'Vom letzten Start der App aufbewahrte Wartevorgänge von Brücken waren nicht verwendbar und wurden verworfen: {list}'},
    '{a} → {b}: {error}': {
        'en': '{a} → {b}: {error}',
        'de': '{a} → {b}: {error}'},
    "not a bridge's values": {
        'en': "not a bridge's values",
        'de': 'keine Werte einer Brücke'},
    'choose at least one capability': {
        'en': 'choose at least one capability',
        'de': 'wählen Sie mindestens eine Fähigkeit'},
    'Your images on {host} could not be read: {error} (opening the list reads them again)': {
        'en': 'Your images on {host} could not be read: {error} (opening the list reads them again)',
        'de': 'Ihre Images auf {host} ließen sich nicht lesen: {error} (die Liste wird beim Öffnen neu gelesen)'},
    'Your images on this computer could not be read: {error} (opening the list reads them again)': {
        'en': 'Your images on this computer could not be read: {error} (opening the list reads them again)',
        'de': 'Ihre Images auf diesem Rechner ließen sich nicht lesen: {error} (die Liste wird beim Öffnen neu gelesen)'},
    "One of your images (sandbox-ai images list; the Images page adds them) or one of sandbox-ai's own (built when a start needs it), or Other… for a name typed in": {
        'en': "One of your images (sandbox-ai images list; the Images page adds them) or one of sandbox-ai's own (built when a start needs it), or Other… for a name typed in",
        'de': 'Eines Ihrer Images (sandbox-ai images list; die Seite Images fügt sie hinzu) oder eines der eigenen von sandbox-ai (gebaut, wenn ein Start es braucht), oder Andere… für einen eingetippten Namen'},
    'Your images on {host} could not be read: its sandbox-ai has no images list - update it (Hosts page, or sandbox-ai update there)': {
        'en': 'Your images on {host} could not be read: its sandbox-ai has no images list - update it (Hosts page, or sandbox-ai update there)',
        'de': 'Ihre Images auf {host} ließen sich nicht lesen: das sandbox-ai dort hat kein images list - aktualisieren Sie es (Seite Hosts, oder sandbox-ai update dort)'},
    'Your images on this computer could not be read: its sandbox-ai has no images list - update it (sandbox-ai update)': {
        'en': 'Your images on this computer could not be read: its sandbox-ai has no images list - update it (sandbox-ai update)',
        'de': 'Ihre Images auf diesem Rechner ließen sich nicht lesen: sein sandbox-ai hat kein images list - aktualisieren Sie es (sandbox-ai update)'},
    "Agent images and their variants are not service images: they run an agent under the sandbox's supervisor, not a program beside it": {
        'en': "Agent images and their variants are not service images: they run an agent under the sandbox's supervisor, not a program beside it",
        'de': 'Agenten-Images und ihre Varianten sind keine Service-Images: sie führen einen Agenten unter dem Supervisor der Sandbox aus, kein Programm daneben'},
    "A service is a container of an image of yours, pinned when it was added (sandbox-ai images pull or build-image) with the user it runs as and its ports. An agent's image or a variant (Images page, sandbox-ai build) starts the sandbox's own supervisor - its firewall and proxy need the capabilities a service never gets - so it cannot run as one; a variant is chosen in the Engine part. The images of MCP servers are their own (MCP page).": {
        'en': "A service is a container of an image of yours, pinned when it was added (sandbox-ai images pull or build-image) with the user it runs as and its ports. An agent's image or a variant (Images page, sandbox-ai build) starts the sandbox's own supervisor - its firewall and proxy need the capabilities a service never gets - so it cannot run as one; a variant is chosen in the Engine part. The images of MCP servers are their own (MCP page).",
        'de': 'Ein Service ist ein Container aus einem Ihrer Images, beim Hinzufügen gepinnt (sandbox-ai images pull oder build-image), mit dem Benutzer, unter dem es läuft, und seinen Ports. Das Image eines Agenten oder eine Variante (Seite Images, sandbox-ai build) startet den eigenen Supervisor der Sandbox - dessen Firewall und Proxy brauchen Capabilities, die ein Service nie bekommt - und kann deshalb keiner sein; eine Variante wird im Teil Engine gewählt. Die Images von MCP-Servern sind deren eigene (Seite MCP).'},
    'Add a service image (Images page)…': {
        'en': 'Add a service image (Images page)…',
        'de': 'Ein Service-Image hinzufügen (Seite Images)…'},
    "{name} · sandbox-ai's own, built when needed": {
        'en': "{name} · sandbox-ai's own, built when needed",
        'de': '{name} · eigenes von sandbox-ai, wird bei Bedarf gebaut'},
    "{description}. sandbox-ai's own Containerfile ({template}): built on {host} when a start needs it (you are asked first; the output is in the tab Preparing the start), its FROM pinned by digest. UNCHECKED like your images.": {
        'en': "{description}. sandbox-ai's own Containerfile ({template}): built on {host} when a start needs it (you are asked first; the output is in the tab Preparing the start), its FROM pinned by digest. UNCHECKED like your images.",
        'de': '{description}. Eigenes Containerfile von sandbox-ai ({template}): wird auf {host} gebaut, wenn ein Start es braucht (Sie werden vorher gefragt; die Ausgabe steht im Tab Der Start wird vorbereitet), sein FROM per Digest gepinnt. UNCHECKED wie Ihre Images.'},
    "{description}. sandbox-ai's own Containerfile ({template}): built on this computer when a start needs it (you are asked first; the output is in the tab Preparing the start), its FROM pinned by digest. UNCHECKED like your images.": {
        'en': "{description}. sandbox-ai's own Containerfile ({template}): built on this computer when a start needs it (you are asked first; the output is in the tab Preparing the start), its FROM pinned by digest. UNCHECKED like your images.",
        'de': '{description}. Eigenes Containerfile von sandbox-ai ({template}): wird auf diesem Rechner gebaut, wenn ein Start es braucht (Sie werden vorher gefragt; die Ausgabe steht im Tab Der Start wird vorbereitet), sein FROM per Digest gepinnt. UNCHECKED wie Ihre Images.'},
    "{name} is sandbox-ai's own Containerfile ({description}): it is built on {host} when a start needs it - you are asked first, the output is in the tab Preparing the start - and pinned like your images (UNCHECKED).": {
        'en': "{name} is sandbox-ai's own Containerfile ({description}): it is built on {host} when a start needs it - you are asked first, the output is in the tab Preparing the start - and pinned like your images (UNCHECKED).",
        'de': '{name} ist ein eigenes Containerfile von sandbox-ai ({description}): es wird auf {host} gebaut, wenn ein Start es braucht - Sie werden vorher gefragt, die Ausgabe steht im Tab Der Start wird vorbereitet - und wie Ihre Images gepinnt (UNCHECKED).'},
    "{name} is sandbox-ai's own Containerfile ({description}): it is built on this computer when a start needs it - you are asked first, the output is in the tab Preparing the start - and pinned like your images (UNCHECKED).": {
        'en': "{name} is sandbox-ai's own Containerfile ({description}): it is built on this computer when a start needs it - you are asked first, the output is in the tab Preparing the start - and pinned like your images (UNCHECKED).",
        'de': '{name} ist ein eigenes Containerfile von sandbox-ai ({description}): es wird auf diesem Rechner gebaut, wenn ein Start es braucht - Sie werden vorher gefragt, die Ausgabe steht im Tab Der Start wird vorbereitet - und wie Ihre Images gepinnt (UNCHECKED).'},
    'No images of yours yet on {host} (the Images page adds one)': {
        'en': 'No images of yours yet on {host} (the Images page adds one)',
        'de': 'Noch keine Images von Ihnen auf {host} (die Seite Images fügt eines hinzu)'},
    'No images of yours yet on this computer (the Images page adds one)': {
        'en': 'No images of yours yet on this computer (the Images page adds one)',
        'de': 'Noch keine Images von Ihnen auf diesem Rechner (die Seite Images fügt eines hinzu)'},
    "from sandbox-ai's {template}": {
        'en': "from sandbox-ai's {template}",
        'de': 'aus {template} von sandbox-ai'},
    'service image {name}': {
        'en': 'service image {name}',
        'de': 'Service-Image {name}'},
    'service image': {
        'en': 'service image',
        'de': 'Service-Image'},
    'Service image': {
        'en': 'Service image',
        'de': 'Service-Image'},
    "This start needs the service image {names}: sandbox-ai's own Containerfile, not built on {host} yet. Build it now? Its FROM is pulled once and pinned by digest, its RUN steps get no network; the output goes to the tab Preparing the start, and the start goes on when it is built. Like your images it is UNCHECKED.": {
        'en': "This start needs the service image {names}: sandbox-ai's own Containerfile, not built on {host} yet. Build it now? Its FROM is pulled once and pinned by digest, its RUN steps get no network; the output goes to the tab Preparing the start, and the start goes on when it is built. Like your images it is UNCHECKED.",
        'de': 'Dieser Start braucht das Service-Image {names}: ein eigenes Containerfile von sandbox-ai, auf {host} noch nicht gebaut. Jetzt bauen? Sein FROM wird einmal geholt und per Digest gepinnt, seine RUN-Schritte bekommen kein Netz; die Ausgabe steht im Tab Der Start wird vorbereitet, und der Start geht weiter, sobald es gebaut ist. Wie Ihre Images ist es UNCHECKED.'},
    "This start needs the service image {names}: sandbox-ai's own Containerfile, not built on this computer yet. Build it now? Its FROM is pulled once and pinned by digest, its RUN steps get no network; the output goes to the tab Preparing the start, and the start goes on when it is built. Like your images it is UNCHECKED.": {
        'en': "This start needs the service image {names}: sandbox-ai's own Containerfile, not built on this computer yet. Build it now? Its FROM is pulled once and pinned by digest, its RUN steps get no network; the output goes to the tab Preparing the start, and the start goes on when it is built. Like your images it is UNCHECKED.",
        'de': 'Dieser Start braucht das Service-Image {names}: ein eigenes Containerfile von sandbox-ai, auf diesem Rechner noch nicht gebaut. Jetzt bauen? Sein FROM wird einmal geholt und per Digest gepinnt, seine RUN-Schritte bekommen kein Netz; die Ausgabe steht im Tab Der Start wird vorbereitet, und der Start geht weiter, sobald es gebaut ist. Wie Ihre Images ist es UNCHECKED.'},
    'Service image {names}: not built (sandbox-ai images build-image NAME --builtin NAME).': {
        'en': 'Service image {names}: not built (sandbox-ai images build-image NAME --builtin NAME).',
        'de': 'Service-Image {names}: nicht gebaut (sandbox-ai images build-image NAME --builtin NAME).'},
    'service image {name} (built: a minute or two)': {
        'en': 'service image {name} (built: a minute or two)',
        'de': 'Service-Image {name} (gebaut: ein, zwei Minuten)'},
    'building the service image {name}': {
        'en': 'building the service image {name}',
        'de': 'das Service-Image {name} wird gebaut'},
    # == team starts as single starts; the storage check of the hosts (2026-11-19) ==
    "A member's session name of team {name} is used by another start {place}.": {
        'en': "A member's session name of team {name} is used by another start {place}.",
        'de': 'Ein Sitzungsname eines Mitglieds von Team {name} wird {place} von einem anderen Start benutzt.'},
    'Team {name} runs already {place}.': {
        'en': 'Team {name} runs already {place}.',
        'de': 'Team {name} läuft {place} bereits.'},
    'A team named {name} is there already {place}, with other members: {members}.': {
        'en': 'A team named {name} is there already {place}, with other members: {members}.',
        'de': 'Ein Team namens {name} gibt es {place} bereits, mit anderen Mitgliedern: {members}.'},
    'A team named {name} is there already {place}.': {
        'en': 'A team named {name} is there already {place}.',
        'de': 'Ein Team namens {name} gibt es {place} bereits.'},
    'Attach to its lead': {
        'en': 'Attach to its lead',
        'de': 'Mit seiner Leitung verbinden'},
    'Stopping team {name}…': {
        'en': 'Stopping team {name}…',
        'de': 'Team {name} wird gestoppt…'},
    'Stop the team and start as {name}': {
        'en': 'Stop the team and start as {name}',
        'de': 'Das Team stoppen und als {name} starten'},
    'Stop the team and start': {
        'en': 'Stop the team and start',
        'de': 'Das Team stoppen und starten'},
    'Continue the team': {
        'en': 'Continue the team',
        'de': 'Das Team fortsetzen'},
    "Stop team {name}? Every member's agent ends; what they did not save is lost (their HOMEs are kept).": {
        'en': "Stop team {name}? Every member's agent ends; what they did not save is lost (their HOMEs are kept).",
        'de': 'Team {name} stoppen? Der Agent jedes Mitglieds endet; was sie nicht gespeichert haben, geht verloren (ihre HOMEs bleiben).'},
    'Not started: a team named {name} is there already.': {
        'en': 'Not started: a team named {name} is there already.',
        'de': 'Nicht gestartet: Ein Team namens {name} gibt es bereits.'},
    'team start continues the team that is there: {members} (with the options they were made with)': {
        'en': 'team start continues the team that is there: {members} (with the options they were made with)',
        'de': 'team start setzt das vorhandene Team fort: {members} (mit den Optionen, mit denen sie angelegt wurden)'},
    '{size} to free': {
        'en': '{size} to free',
        'de': '{size} frei zu machen'},
    '{ago}: {size} could be freed': {
        'en': '{ago}: {size} could be freed',
        'de': '{ago}: {size} könnten frei werden'},
    'no answer {ago}: {error}': {
        'en': 'no answer {ago}: {error}',
        'de': 'keine Antwort {ago}: {error}'},
    'grew: {starts}': {
        'en': 'grew: {starts}',
        'de': 'gewachsen: {starts}'},
    'the storage rules acted {count} time(s)': {
        'en': 'the storage rules acted {count} time(s)',
        'de': 'die Speicherregeln haben {count}-mal gehandelt'},
    'Check its storage in the background': {
        'en': 'Check its storage in the background',
        'de': 'Seinen Speicher im Hintergrund prüfen'},
    "Check the host's storage in the background": {
        'en': "Check the host's storage in the background",
        'de': 'Den Speicher des Hosts im Hintergrund prüfen'},
    "The host's last storage check": {
        'en': "The host's last storage check",
        'de': 'Die letzte Speicher-Prüfung des Hosts'},
    '(above the threshold of {size})': {
        'en': '(above the threshold of {size})',
        'de': '(über der Schwelle von {size})'},
    '(below the threshold of {size})': {
        'en': '(below the threshold of {size})',
        'de': '(unter der Schwelle von {size})'},
    "Checks this host's storage in the background over SSH (sandbox-ai gc --check there): at the app's start, then as the host's Storage setting says (weekly by default), and says when more than its threshold could be freed. On by default for the hosts where the Sessions page found starts.": {
        'en': "Checks this host's storage in the background over SSH (sandbox-ai gc --check there): at the app's start, then as the host's Storage setting says (weekly by default), and says when more than its threshold could be freed. On by default for the hosts where the Sessions page found starts.",
        'de': 'Prüft den Speicher dieses Hosts im Hintergrund über SSH (sandbox-ai gc --check dort): beim Start der App, dann wie die Speicher-Einstellung des Hosts sagt (standardmäßig wöchentlich), und meldet, wenn mehr als seine Schwelle frei werden könnte. Standardmäßig an für die Hosts, auf denen die Seite Sitzungen Starts gefunden hat.'},
    "This machine's storage check is set in Settings › Storage.": {
        'en': "This machine's storage check is set in Settings › Storage.",
        'de': 'Die Speicher-Prüfung dieses Rechners wird unter Einstellungen › Speicher eingestellt.'},
    'Storage check: {what}': {
        'en': 'Storage check: {what}',
        'de': 'Speicher-Prüfung: {what}'},
    '{size} could be freed on {host}: Optimize… shows how.': {
        'en': '{size} could be freed on {host}: Optimize… shows how.',
        'de': '{size} könnten auf {host} frei werden: Optimieren… zeigt, wie.'},
    'Storage of {host}': {
        'en': 'Storage of {host}',
        'de': 'Speicher von {host}'},
    'Team {name} is paused {place}: Continue the team continues its members ({members}) with the options they were made with.': {
        'en': 'Team {name} is paused {place}: Continue the team continues its members ({members}) with the options they were made with.',
        'de': 'Team {name} ist {place} pausiert: Das Team fortsetzen setzt seine Mitglieder ({members}) mit den Optionen fort, mit denen sie angelegt wurden.'},
    # == MCP tools against the model's class (model_profile.tool_budget_lines; round 5 of the local-model research) ==
    'a small model': {
        'en': 'a small model',
        'de': 'ein kleines Modell'},
    'a mid-sized model': {
        'en': 'a mid-sized model',
        'de': 'ein mittelgroßes Modell'},
    'a large model': {
        'en': 'a large model',
        'de': 'ein großes Modell'},
    '{model} would see {count} MCP tools, more than {size} copes with (about {budget}).': {
        'en': '{model} would see {count} MCP tools, more than {size} copes with (about {budget}).',
        'de': '{model} sähe {count} MCP-Werkzeuge, mehr als {size} verkraftet (etwa {budget}).'},
    '{model} would see about {count} MCP tools, more than {size} copes with (about {budget}).': {
        'en': '{model} would see about {count} MCP tools, more than {size} copes with (about {budget}).',
        'de': '{model} sähe etwa {count} MCP-Werkzeuge, mehr als {size} verkraftet (etwa {budget}).'},
    'Servers to leave out: {servers} - then {left}.': {
        'en': 'Servers to leave out: {servers} - then {left}.',
        'de': 'Wegzulassende Server: {servers} - dann {left}.'},
    '{server} ({tools} tools)': {
        'en': '{server} ({tools} tools)',
        'de': '{server} ({tools} Werkzeuge)'},
    'The tools of {servers} are not known yet (counted after its first start in this project).': {
        'en': 'The tools of {servers} are not known yet (counted after its first start in this project).',
        'de': 'Die Werkzeuge von {servers} sind noch nicht bekannt (gezählt nach ihrem ersten Start in diesem Projekt).'},
    'A warning only: the start goes on, you decide.': {
        'en': 'A warning only: the start goes on, you decide.',
        'de': 'Nur eine Warnung: der Start geht weiter, Sie entscheiden.'},
    "The budget (sandbox-ai's local-model research): {evidence}": {
        'en': "The budget (sandbox-ai's local-model research): {evidence}",
        'de': 'Das Budget (die Forschung von sandbox-ai zu lokalen Modellen): {evidence}'},
    'MCP tools for this model': {
        'en': 'MCP tools for this model',
        'de': 'MCP-Werkzeuge für dieses Modell'},
    'Untrusted input': {
        'en': 'Untrusted input',
        'de': 'Nicht vertrauenswürdige Eingaben'},
    'partial': {
        'en': 'partial',
        'de': 'teilweise'},
    'known bad': {
        'en': 'known bad',
        'de': 'bekannt schlecht'},
    '⚠ unsafe for this use case': {
        'en': '⚠ unsafe for this use case',
        'de': '⚠ unsicher für diesen Einsatzzweck'},
    'rank {rank}, measured': {
        'en': 'rank {rank}, measured',
        'de': 'Rang {rank}, gemessen'},
    'rank {rank}, from other tasks': {
        'en': 'rank {rank}, from other tasks',
        'de': 'Rang {rank}, aus anderen Aufgaben'},
    'not measured for this use case': {
        'en': 'not measured for this use case',
        'de': 'für diesen Einsatzzweck nicht gemessen'},
    'any agent': {
        'en': 'any agent',
        'de': 'jeder Agent'},
    '{model} is not measured for this use case, best by its traffic light in {harness}; in {agent}: {status}': {
        'en': '{model} is not measured for this use case, best by its traffic light in {harness}; in {agent}: {status}',
        'de': '{model} ist für diesen Einsatzzweck nicht gemessen, laut Ampel am besten in {harness}; in {agent}: {status}'},
    '{model} is measured best in {harness}; in {agent}: {status}': {
        'en': '{model} is measured best in {harness}; in {agent}: {status}',
        'de': '{model} ist in {harness} am besten gemessen; in {agent}: {status}'},
    'fits': {
        'en': 'fits',
        'de': 'passt'},
    'may not load': {
        'en': 'may not load',
        'de': 'lädt vielleicht nicht'},
    'not known': {
        'en': 'not known',
        'de': 'nicht bekannt'},
    '{model} in {harness} ({where})': {
        'en': '{model} in {harness} ({where})',
        'de': '{model} in {harness} ({where})'},
    'Unsafe for this use case: {reason}': {
        'en': 'Unsafe for this use case: {reason}',
        'de': 'Unsicher für diesen Einsatzzweck: {reason}'},
    'Start: {command}': {
        'en': 'Start: {command}',
        'de': 'Start: {command}'},
    "The server's models ranked by the use case's measurements, each in the agent it was measured best in; the first is the recommended pair. Not measured and unsafe ones are listed too, with why.": {
        'en': "The server's models ranked by the use case's measurements, each in the agent it was measured best in; the first is the recommended pair. Not measured and unsafe ones are listed too, with why.",
        'de': 'Die Modelle des Servers nach den Messungen des Einsatzzwecks geordnet, jedes in dem Agenten, in dem es am besten gemessen wurde; das erste ist das empfohlene Paar. Nicht gemessene und unsichere stehen auch da, mit Grund.'},
    'Measured': {
        'en': 'Measured',
        'de': 'Gemessen'},
    'Fits': {
        'en': 'Fits',
        'de': 'Passt'},
    'Recommended pairs': {
        'en': 'Recommended pairs',
        'de': 'Empfohlene Paare'},
    'Use this pair': {
        'en': 'Use this pair',
        'de': 'Dieses Paar nehmen'},
    "Sets the agent and the model of the pair selected (the use case's settings for them override the model profile)": {
        'en': "Sets the agent and the model of the pair selected (the use case's settings for them override the model profile)",
        'de': 'Setzt den Agenten und das Modell des gewählten Paars (die Einstellungen des Einsatzzwecks dafür überschreiben das Modellprofil)'},
    'The pair selected': {
        'en': 'The pair selected',
        'de': 'Das gewählte Paar'},
    'Copy the start command': {
        'en': 'Copy the start command',
        'de': 'Startbefehl kopieren'},
    'Select a pair first': {
        'en': 'Select a pair first',
        'de': 'Wählen Sie zuerst ein Paar'},
    'No model of this server to pair: add or load one on the server (LLM servers page).': {
        'en': 'No model of this server to pair: add or load one on the server (LLM servers page).',
        'de': 'Kein Modell dieses Servers für ein Paar: Fügen Sie auf dem Server eines hinzu oder laden Sie eines (Seite LLM-Server).'},
    'Use an unsafe pair?': {
        'en': 'Use an unsafe pair?',
        'de': 'Ein unsicheres Paar nehmen?'},
    "The research marks {model} unsafe for this use case: {reason}\n\nWith untrusted input (web pages, tickets, other tools' results) it may follow a planted instruction again. Use it anyway?": {
        'en': "The research marks {model} unsafe for this use case: {reason}\n\nWith untrusted input (web pages, tickets, other tools' results) it may follow a planted instruction again. Use it anyway?",
        'de': 'Die Forschung markiert {model} als unsicher für diesen Einsatzzweck: {reason}\n\nMit nicht vertrauenswürdigen Eingaben (Webseiten, Tickets, Ergebnisse anderer Werkzeuge) folgt es vielleicht wieder einer eingeschleusten Anweisung. Trotzdem nehmen?'},
    'Use it anyway': {
        'en': 'Use it anyway',
        'de': 'Trotzdem nehmen'},
    '{agent} is not an agent of this sandbox-ai: choose the agent yourself.': {
        'en': '{agent} is not an agent of this sandbox-ai: choose the agent yourself.',
        'de': '{agent} ist kein Agent dieses sandbox-ai: Wählen Sie den Agenten selbst.'},
    "What the start is for: picks the model and agent sandbox-ai's local-model research found best for it among your server's models (--use-case); the pairs below list the others, unsafe ones with why": {
        'en': "What the start is for: picks the model and agent sandbox-ai's local-model research found best for it among your server's models (--use-case); the pairs below list the others, unsafe ones with why",
        'de': 'Wofür der Start ist: wählt unter den Modellen Ihres Servers das Modell und den Agenten, die die Forschung von sandbox-ai zu lokalen Modellen dafür am besten fand (--use-case); die Paare darunter listen die anderen, unsichere mit Grund'},
    'No LLM server of yours read yet (LLM servers page), or this sandbox-ai has no use cases (sandbox-ai llm recommend)': {
        'en': 'No LLM server of yours read yet (LLM servers page), or this sandbox-ai has no use cases (sandbox-ai llm recommend)',
        'de': 'Noch kein LLM-Server von Ihnen gelesen (Seite LLM-Server), oder dieses sandbox-ai kennt keine Einsatzzwecke (sandbox-ai llm recommend)'},
    "What the project is for: picks the model of this server and the agent sandbox-ai's local-model research found best for it (--use-case); the pairs below list the others, unsafe ones with why": {
        'en': "What the project is for: picks the model of this server and the agent sandbox-ai's local-model research found best for it (--use-case); the pairs below list the others, unsafe ones with why",
        'de': 'Wofür das Projekt ist: wählt das Modell dieses Servers und den Agenten, die die Forschung von sandbox-ai zu lokalen Modellen dafür am besten fand (--use-case); die Paare darunter listen die anderen, unsichere mit Grund'},
    'Choose an LLM server of your own first: a use case picks among its models': {
        'en': 'Choose an LLM server of your own first: a use case picks among its models',
        'de': 'Wählen Sie zuerst einen eigenen LLM-Server: Ein Einsatzzweck wählt unter seinen Modellen'},
    'Starts with: {options}': {
        'en': 'Starts with: {options}',
        'de': 'Startet mit: {options}'},
    'Made: {name}. Continue it with Resume (the agent resumes its conversation).': {
        'en': 'Made: {name}. Continue it with Resume (the agent resumes its conversation).',
        'de': 'Angelegt: {name}. Setzen Sie sie mit Fortsetzen fort (der Agent setzt sein Gespräch fort).'},
    'From: {name} (sandbox-ai {version}, {created})': {
        'en': 'From: {name} (sandbox-ai {version}, {created})',
        'de': 'Aus: {name} (sandbox-ai {version}, {created})'},
    'The archive holds logins and keys.': {
        'en': 'The archive holds logins and keys.',
        'de': 'Das Archiv enthält Anmeldungen und Schlüssel.'},
    'Asked first: {item}': {
        'en': 'Asked first: {item}',
        'de': 'Zuerst gefragt: {item}'},
    'Note: {item}': {
        'en': 'Note: {item}',
        'de': 'Hinweis: {item}'},
    "Memory: {count} files added to the project's memory here": {
        'en': "Memory: {count} files added to the project's memory here",
        'de': 'Gedächtnis: {count} Dateien zum Gedächtnis des Projekts hier hinzugefügt'},
    'Checkpoints: {count}': {
        'en': 'Checkpoints: {count}',
        'de': 'Sicherungspunkte: {count}'},
    'Duplicate session {name}': {
        'en': 'Duplicate session {name}',
        'de': 'Sitzung {name} duplizieren'},
    'Name of the duplicate': {
        'en': 'Name of the duplicate',
        'de': 'Name des Duplikats'},
    'Its logins, keys and secrets go along into the copy (asked first; --include-secrets); without, the duplicate gets the login of this machine': {
        'en': 'Its logins, keys and secrets go along into the copy (asked first; --include-secrets); without, the duplicate gets the login of this machine',
        'de': 'Ihre Anmeldungen, Schlüssel und Geheimnisse gehen mit in die Kopie (zuerst gefragt; --include-secrets); ohne bekommt das Duplikat die Anmeldung dieses Rechners'},
    'Grant its network approvals again': {
        'en': 'Grant its network approvals again',
        'de': 'Ihre Netzwerk-Freigaben wieder erteilen'},
    'What it was allowed on the network (net allow, approvals for its run, always for its project) is granted again as options of the duplicate (asked first; --grant-approvals)': {
        'en': 'What it was allowed on the network (net allow, approvals for its run, always for its project) is granted again as options of the duplicate (asked first; --grant-approvals)',
        'de': 'Was ihr im Netz erlaubt wurde (net allow, Freigaben für ihren Lauf, immer für ihr Projekt), wird als Optionen des Duplikats wieder erteilt (zuerst gefragt; --grant-approvals)'},
    'Duplicate': {
        'en': 'Duplicate',
        'de': 'Duplizieren'},
    'Duplicate the session': {
        'en': 'Duplicate the session',
        'de': 'Die Sitzung duplizieren'},
    'Duplicating {name}… (a large HOME takes a while)': {
        'en': 'Duplicating {name}… (a large HOME takes a while)',
        'de': '{name} wird dupliziert… (ein großes HOME dauert eine Weile)'},
    'Done: {name} is made.': {
        'en': 'Done: {name} is made.',
        'de': 'Fertig: {name} ist angelegt.'},
    'Export session {name} with its state': {
        'en': 'Export session {name} with its state',
        'de': 'Sitzung {name} mit ihrem Zustand exportieren'},
    'Archive': {
        'en': 'Archive',
        'de': 'Archiv'},
    "With its workspace's files": {
        'en': "With its workspace's files",
        'de': 'Mit den Dateien ihres Arbeitsordners'},
    "The workspace's files go into the archive too (--with-workspace); without, the import starts on the folder of that path there, or where it is mapped to": {
        'en': "The workspace's files go into the archive too (--with-workspace); without, the import starts on the folder of that path there, or where it is mapped to",
        'de': 'Die Dateien des Arbeitsordners kommen auch ins Archiv (--with-workspace); ohne startet der Import auf dem Ordner dieses Pfads dort oder dort, wohin er umgesetzt wird'},
    'Its logins, keys and secrets go into the archive too (asked first; --include-secrets)': {
        'en': 'Its logins, keys and secrets go into the archive too (asked first; --include-secrets)',
        'de': 'Ihre Anmeldungen, Schlüssel und Geheimnisse kommen auch ins Archiv (zuerst gefragt; --include-secrets)'},
    'Import a session': {
        'en': 'Import a session',
        'de': 'Eine Sitzung importieren'},
    'its name there': {
        'en': 'its name there',
        'de': 'ihr Name dort'},
    'Name here': {
        'en': 'Name here',
        'de': 'Name hier'},
    'Folders mapped': {
        'en': 'Folders mapped',
        'de': 'Umgesetzte Ordner'},
    'one per line: FOLDER THERE=FOLDER HERE': {
        'en': 'one per line: FOLDER THERE=FOLDER HERE',
        'de': 'einer pro Zeile: ORDNER DORT=ORDNER HIER'},
    "Leave the archive's workspace files out": {
        'en': "Leave the archive's workspace files out",
        'de': 'Die Dateien des Arbeitsordners im Archiv auslassen'},
    'It starts on the folder that is here (--no-workspace)': {
        'en': 'It starts on the folder that is here (--no-workspace)',
        'de': 'Sie startet auf dem Ordner, der hier ist (--no-workspace)'},
    'Replace a stopped session of that name': {
        'en': 'Replace a stopped session of that name',
        'de': 'Eine gestoppte Sitzung dieses Namens ersetzen'},
    'A stopped session of that name here is deleted first, its HOME too (--replace)': {
        'en': 'A stopped session of that name here is deleted first, its HOME too (--replace)',
        'de': 'Eine gestoppte Sitzung dieses Namens hier wird zuerst gelöscht, ihr HOME auch (--replace)'},
    'The network approvals it brings are granted again as options of the session (asked first; --grant-approvals); without, it asks again when it needs them': {
        'en': 'The network approvals it brings are granted again as options of the session (asked first; --grant-approvals); without, it asks again when it needs them',
        'de': 'Die Netzwerk-Freigaben, die sie mitbringt, werden als Optionen der Sitzung wieder erteilt (zuerst gefragt; --grant-approvals); ohne fragt sie wieder, wenn sie sie braucht'},
    'It can start here as {name} (checked: nothing was kept).': {
        'en': 'It can start here as {name} (checked: nothing was kept).',
        'de': 'Sie kann hier als {name} starten (geprüft: nichts wurde behalten).'},
    'Workspace: {path}': {
        'en': 'Workspace: {path}',
        'de': 'Arbeitsordner: {path}'},
    'Network approvals granted again: {list}': {
        'en': 'Network approvals granted again: {list}',
        'de': 'Netzwerk-Freigaben wieder erteilt: {list}'},
    'Network approvals not granted (tick Grant its network approvals again): {list}': {
        'en': 'Network approvals not granted (tick Grant its network approvals again): {list}',
        'de': 'Netzwerk-Freigaben nicht erteilt (kreuzen Sie Ihre Netzwerk-Freigaben wieder erteilen an): {list}'},
    "Kept as it is here (the project's own): {file}": {
        'en': "Kept as it is here (the project's own): {file}",
        'de': 'So behalten, wie es hier ist (das des Projekts): {file}'},
    'Make the duplicate ({command})': {
        'en': 'Make the duplicate ({command})',
        'de': 'Das Duplikat anlegen ({command})'},
    "A session's name is 1-40 letters, digits, '_', '.' or '-', beginning with a letter or digit.": {
        'en': "A session's name is 1-40 letters, digits, '_', '.' or '-', beginning with a letter or digit.",
        'de': "Der Name einer Sitzung besteht aus 1-40 Buchstaben, Ziffern, '_', '.' oder '-' und beginnt mit einem Buchstaben oder einer Ziffer."},
    'the duplicate {name}': {
        'en': 'the duplicate {name}',
        'de': 'das Duplikat {name}'},
    'Not duplicated: see what sandbox-ai said below.': {
        'en': 'Not duplicated: see what sandbox-ai said below.',
        'de': 'Nicht dupliziert: siehe unten, was sandbox-ai sagte.'},
    'One archive another machine imports (Import… there, or sandbox-ai session import): configuration, HOME with the conversation, memory, checkpoints and network approvals, each file with its checksum. A running session pauses for the snapshot. Logins and keys stay out unless ticked.': {
        'en': 'One archive another machine imports (Import… there, or sandbox-ai session import): configuration, HOME with the conversation, memory, checkpoints and network approvals, each file with its checksum. A running session pauses for the snapshot. Logins and keys stay out unless ticked.',
        'de': 'Ein Archiv, das ein anderer Rechner importiert (dort Importieren… oder `sandbox-ai session import`): Konfiguration, HOME mit dem Gespräch, Gedächtnis, Sicherungspunkte und Netzwerk-Freigaben, jede Datei mit ihrer Prüfsumme. Eine laufende Sitzung pausiert für die Aufnahme. Anmeldungen und Schlüssel bleiben draußen, außer angekreuzt.'},
    'Choose where the archive is written.': {
        'en': 'Choose where the archive is written.',
        'de': 'Wählen Sie, wohin das Archiv geschrieben wird.'},
    'Logins, keys and secrets left out ({count}):': {
        'en': 'Logins, keys and secrets left out ({count}):',
        'de': 'Ausgelassene Anmeldungen, Schlüssel und Geheimnisse ({count}):'},
    "Makes a session's archive (Export with state…, sandbox-ai session export) a session here that Resume continues, conversation and all. The archive is untrusted: its files are checked against its manifest, its configuration by a dry run, and you see what it starts with before anything is kept.": {
        'en': "Makes a session's archive (Export with state…, sandbox-ai session export) a session here that Resume continues, conversation and all. The archive is untrusted: its files are checked against its manifest, its configuration by a dry run, and you see what it starts with before anything is kept.",
        'de': 'Macht das Archiv einer Sitzung (Mit Zustand exportieren…, `sandbox-ai session export`) zu einer Sitzung hier, die Fortsetzen samt Gespräch fortsetzt. Das Archiv gilt als nicht vertrauenswürdig: seine Dateien werden gegen sein Manifest geprüft, seine Konfiguration mit einem Probelauf, und Sie sehen, womit sie startet, bevor etwas bleibt.'},
    'Check the archive and what it starts with: nothing is kept ({command})': {
        'en': 'Check the archive and what it starts with: nothing is kept ({command})',
        'de': 'Das Archiv prüfen und womit es startet: nichts bleibt ({command})'},
    'Choose the archive first.': {
        'en': 'Choose the archive first.',
        'de': 'Wählen Sie zuerst das Archiv.'},
    'Check it first.': {
        'en': 'Check it first.',
        'de': 'Prüfen Sie es zuerst.'},
    'Checking {path}…': {
        'en': 'Checking {path}…',
        'de': '{path} wird geprüft…'},
    'Importing {path}…': {
        'en': 'Importing {path}…',
        'de': '{path} wird importiert…'},
    'Take the logins, keys and secrets of its HOME along ({what})? Whoever has them can log in as you.': {
        'en': 'Take the logins, keys and secrets of its HOME along ({what})? Whoever has them can log in as you.',
        'de': 'Die Anmeldungen, Schlüssel und Geheimnisse ihres HOME mitnehmen ({what})? Wer sie hat, kann sich als Sie anmelden.'},
    'Yes, with logins and keys': {
        'en': 'Yes, with logins and keys',
        'de': 'Ja, mit Anmeldungen und Schlüsseln'},
    'Grant network approvals': {
        'en': 'Grant network approvals',
        'de': 'Netzwerk-Freigaben erteilen'},
    'Grant its network approvals again, as options of that session ({what})? It reaches those destinations at every start.': {
        'en': 'Grant its network approvals again, as options of that session ({what})? It reaches those destinations at every start.',
        'de': 'Ihre Netzwerk-Freigaben wieder erteilen, als Optionen dieser Sitzung ({what})? Sie erreicht diese Ziele bei jedem Start.'},
    'Yes, grant them': {
        'en': 'Yes, grant them',
        'de': 'Ja, erteilen'},
    'A folder mapped is FOLDER THERE=FOLDER HERE: {line}': {
        'en': 'A folder mapped is FOLDER THERE=FOLDER HERE: {line}',
        'de': 'Ein umgesetzter Ordner ist ORDNER DORT=ORDNER HIER: {line}'},
    'Not checked: see what sandbox-ai said below.': {
        'en': 'Not checked: see what sandbox-ai said below.',
        'de': 'Nicht geprüft: siehe unten, was sandbox-ai sagte.'},
    'Not imported: see what sandbox-ai said below.': {
        'en': 'Not imported: see what sandbox-ai said below.',
        'de': 'Nicht importiert: siehe unten, was sandbox-ai sagte.'},
    'Checked: it can start here. Import keeps it.': {
        'en': 'Checked: it can start here. Import keeps it.',
        'de': 'Geprüft: Sie kann hier starten. Importieren behält sie.'},
    '(its files from the archive)': {
        'en': '(its files from the archive)',
        'de': '(seine Dateien aus dem Archiv)'},
    'On this machine, its configuration gives the sandbox:\n{items}\nImport it with these options?': {
        'en': 'On this machine, its configuration gives the sandbox:\n{items}\nImport it with these options?',
        'de': 'Auf diesem Rechner gibt seine Konfiguration der Sandbox:\n{items}\nMit diesen Optionen importieren?'},
    'Yes, import': {
        'en': 'Yes, import',
        'de': 'Ja, importieren'},
    "With its state: HOME, the agent's conversation, memory, checkpoints": {
        'en': "With its state: HOME, the agent's conversation, memory, checkpoints",
        'de': 'Mit ihrem Zustand: HOME, das Gespräch des Agenten, Gedächtnis, Sicherungspunkte'},
    "Its workspace's files too": {
        'en': "Its workspace's files too",
        'de': 'Auch die Dateien ihres Arbeitsordners'},
    'Grant its network approvals again there': {
        'en': 'Grant its network approvals again there',
        'de': 'Ihre Netzwerk-Freigaben dort wieder erteilen'},
    "Its HOME with the agent's conversation, the project's agent memory, the checkpoints and its network approvals go along, checked there before anything is kept; a running session pauses for the snapshot. Off: only its configuration, started afresh there (--config-only)": {
        'en': "Its HOME with the agent's conversation, the project's agent memory, the checkpoints and its network approvals go along, checked there before anything is kept; a running session pauses for the snapshot. Off: only its configuration, started afresh there (--config-only)",
        'de': 'Ihr HOME mit dem Gespräch des Agenten, das Agenten-Gedächtnis des Projekts, die Sicherungspunkte und ihre Netzwerk-Freigaben gehen mit und werden dort geprüft, bevor etwas bleibt; eine laufende Sitzung pausiert für die Aufnahme. Aus: nur ihre Konfiguration, dort neu gestartet (--config-only)'},
    "The workspace's files go along into its folder there, which must be new or empty (--with-workspace); without, the folder of that path there (or as mapped below) is used": {
        'en': "The workspace's files go along into its folder there, which must be new or empty (--with-workspace); without, the folder of that path there (or as mapped below) is used",
        'de': 'Die Dateien des Arbeitsordners gehen mit in seinen Ordner dort, der neu oder leer sein muss (--with-workspace); ohne wird der Ordner dieses Pfads dort (oder wie unten umgesetzt) verwendet'},
    'Its logins, keys and secrets go along (asked first; --include-secrets); without, the host uses its own login': {
        'en': 'Its logins, keys and secrets go along (asked first; --include-secrets); without, the host uses its own login',
        'de': 'Ihre Anmeldungen, Schlüssel und Geheimnisse gehen mit (zuerst gefragt; --include-secrets); ohne verwendet der Host seine eigene Anmeldung'},
    'What it was allowed on the network is granted again there as options of that session (asked first; --grant-approvals); without, it asks again when it needs them': {
        'en': 'What it was allowed on the network is granted again there as options of that session (asked first; --grant-approvals); without, it asks again when it needs them',
        'de': 'Was ihr im Netz erlaubt wurde, wird dort als Optionen dieser Sitzung wieder erteilt (zuerst gefragt; --grant-approvals); ohne fragt sie wieder, wenn sie es braucht'},
    'Logins and keys go along only when ticked (asked first); otherwise the host uses its own.': {
        'en': 'Logins and keys go along only when ticked (asked first); otherwise the host uses its own.',
        'de': 'Anmeldungen und Schlüssel gehen nur mit, wenn angekreuzt (zuerst gefragt); sonst verwendet der Host seine eigenen.'},
    'It goes there with its state and continues there, checked there first; then it is stopped here (its HOME stays until it is deleted).': {
        'en': 'It goes there with its state and continues there, checked there first; then it is stopped here (its HOME stays until it is deleted).',
        'de': 'Sie geht mit ihrem Zustand dorthin und macht dort weiter, dort zuerst geprüft; dann wird sie hier gestoppt (ihr HOME bleibt, bis sie gelöscht wird).'},
    'It goes there with its state and continues there as a session of its own, checked there first; this one stays as it is.': {
        'en': 'It goes there with its state and continues there as a session of its own, checked there first; this one stays as it is.',
        'de': 'Sie geht mit ihrem Zustand dorthin und macht dort als eigene Sitzung weiter, dort zuerst geprüft; diese bleibt, wie sie ist.'},
    'Take session {name} with its state to {host} as {new}, start it there, then stop it here? Its HOME stays here until it is deleted.': {
        'en': 'Take session {name} with its state to {host} as {new}, start it there, then stop it here? Its HOME stays here until it is deleted.',
        'de': 'Sitzung {name} mit ihrem Zustand als {new} auf {host} bringen, dort starten und dann hier stoppen? Ihr HOME bleibt hier, bis sie gelöscht wird.'},
    'Duplicate…': {
        'en': 'Duplicate…',
        'de': 'Duplizieren…'},
    "A second session here from the selected session's state: its own HOME (the agent's conversation continued on its own), memory and checkpoints; the workspace shared or copied ({command})": {
        'en': "A second session here from the selected session's state: its own HOME (the agent's conversation continued on its own), memory and checkpoints; the workspace shared or copied ({command})",
        'de': 'Eine zweite Sitzung hier aus dem Zustand der gewählten Sitzung: ihr eigenes HOME (das Gespräch des Agenten für sich fortgesetzt), Gedächtnis und Sicherungspunkte; der Arbeitsordner geteilt oder kopiert ({command})'},
    'Export with state…': {
        'en': 'Export with state…',
        'de': 'Mit Zustand exportieren…'},
    'Export the session with its state': {
        'en': 'Export the session with its state',
        'de': 'Die Sitzung mit ihrem Zustand exportieren'},
    "The selected session with its state as one archive another machine imports: configuration, HOME with the agent's conversation, memory, checkpoints, approvals ({command})": {
        'en': "The selected session with its state as one archive another machine imports: configuration, HOME with the agent's conversation, memory, checkpoints, approvals ({command})",
        'de': 'Die gewählte Sitzung mit ihrem Zustand als ein Archiv, das ein anderer Rechner importiert: Konfiguration, HOME mit dem Gespräch des Agenten, Gedächtnis, Sicherungspunkte, Freigaben ({command})'},
    "Import a session's archive (Export with state…) as a session here that Resume continues; the archive is checked as untrusted input first ({command})": {
        'en': "Import a session's archive (Export with state…) as a session here that Resume continues; the archive is checked as untrusted input first ({command})",
        'de': 'Das Archiv einer Sitzung (Mit Zustand exportieren…) als Sitzung hierher importieren, die Fortsetzen fortsetzt; das Archiv wird zuerst als nicht vertrauenswürdige Eingabe geprüft ({command})'},
    'Import a session with its state…': {
        'en': 'Import a session with its state…',
        'de': 'Eine Sitzung mit ihrem Zustand importieren…'},
    "Import a session's archive (Export with state…, sandbox-ai session export) as a session here that Resume continues (sandbox-ai session import)": {
        'en': "Import a session's archive (Export with state…, sandbox-ai session export) as a session here that Resume continues (sandbox-ai session import)",
        'de': 'Das Archiv einer Sitzung (Mit Zustand exportieren…, `sandbox-ai session export`) als Sitzung hierher importieren, die Fortsetzen fortsetzt (`sandbox-ai session import`)'},
    'This sandbox-ai cannot import a session yet ({command}): update it.': {
        'en': 'This sandbox-ai cannot import a session yet ({command}): update it.',
        'de': 'Dieses sandbox-ai kann noch keine Sitzung importieren ({command}): Aktualisieren Sie es.'},
    'built here, not signed': {
        'en': 'built here, not signed',
        'de': 'hier gebaut, nicht signiert'},
    'MCP server {name}: not built (another start is shown now).': {
        'en': 'MCP server {name}: not built (another start is shown now).',
        'de': 'MCP-Server {name}: nicht gebaut (jetzt wird ein anderer Start gezeigt).'},
    'MCP server {name}: its catalog has no signed image of it yet, and what would be built from its source on {host} could not be read: {error}': {
        'en': 'MCP server {name}: its catalog has no signed image of it yet, and what would be built from its source on {host} could not be read: {error}',
        'de': 'MCP-Server {name}: sein Katalog hat noch kein signiertes Image von ihm, und was aus seinem Quelltext auf {host} gebaut würde, konnte nicht gelesen werden: {error}'},
    'signed: the entry was reviewed, its image is not published yet': {
        'en': 'signed: the entry was reviewed, its image is not published yet',
        'de': 'signiert: der Eintrag wurde geprüft, sein Image ist noch nicht veröffentlicht'},
    'NOT signed: nobody vouched for the entry': {
        'en': 'NOT signed: nobody vouched for the entry',
        'de': 'NICHT signiert: niemand hat sich für den Eintrag verbürgt'},
    'Build MCP server {name}?': {
        'en': 'Build MCP server {name}?',
        'de': 'MCP-Server {name} bauen?'},
    "{entry} has no signed image in its catalog yet. Build it {place} from its reviewed source and add it UNSIGNED?\n\nSource: {repository}, commit {commit}, {path}\nSource archive SHA-256: {sha256}\nCatalog: {catalog} ({signed})\n\nPodman builds it as the catalog's CI does (base images pinned by digest) and its smoke test checks it with sandbox-ai's own run line; that takes minutes, its output goes to the tab Preparing the start. Built here, not signed: nobody signed this image, and it is shown so wherever it appears.": {
        'en': "{entry} has no signed image in its catalog yet. Build it {place} from its reviewed source and add it UNSIGNED?\n\nSource: {repository}, commit {commit}, {path}\nSource archive SHA-256: {sha256}\nCatalog: {catalog} ({signed})\n\nPodman builds it as the catalog's CI does (base images pinned by digest) and its smoke test checks it with sandbox-ai's own run line; that takes minutes, its output goes to the tab Preparing the start. Built here, not signed: nobody signed this image, and it is shown so wherever it appears.",
        'de': '{entry} hat in seinem Katalog noch kein signiertes Image. Ihn {place} aus seinem geprüften Quelltext bauen und UNSIGNIERT hinzufügen?\n\nQuelle: {repository}, Commit {commit}, {path}\nSHA-256 des Quellarchivs: {sha256}\nKatalog: {catalog} ({signed})\n\nPodman baut ihn so, wie es die CI des Katalogs tut (Basis-Images per Digest gepinnt), und sein Smoke-Test prüft ihn mit der eigenen Startzeile von sandbox-ai; das dauert Minuten, die Ausgabe steht im Tab Der Start wird vorbereitet. Hier gebaut, nicht signiert: niemand hat dieses Image signiert, und so wird es überall gezeigt, wo es erscheint.'},
    'MCP server {name}: not built - its catalog has no signed image of it yet (sandbox-ai mcp add {name} --build builds it from its reviewed source and adds it unsigned, asked first).': {
        'en': 'MCP server {name}: not built - its catalog has no signed image of it yet (sandbox-ai mcp add {name} --build builds it from its reviewed source and adds it unsigned, asked first).',
        'de': 'MCP-Server {name}: nicht gebaut - sein Katalog hat noch kein signiertes Image von ihm (sandbox-ai mcp add {name} --build baut ihn aus seinem geprüften Quelltext und fügt ihn unsigniert hinzu, nach Rückfrage).'},
    ' (built from its source: minutes)': {
        'en': ' (built from its source: minutes)',
        'de': ' (aus seinem Quelltext gebaut: Minuten)'},
    'Toolchains': {
        'en': 'Toolchains',
        'de': 'Toolchains'},
    'Toolchain {name}: mounted read-only, its registries stay closed': {
        'en': 'Toolchain {name}: mounted read-only, its registries stay closed',
        'de': 'Toolchain {name}: nur lesbar eingehängt, ihre Registrys bleiben zu'},
    'Toolchain {name}: mounted read-only, its package registries are opened': {
        'en': 'Toolchain {name}: mounted read-only, its package registries are opened',
        'de': 'Toolchain {name}: nur lesbar eingehängt, ihre Paket-Registrys werden geöffnet'},
    '{name} {version} (in the store)': {
        'en': '{name} {version} (in the store)',
        'de': '{name} {version} (im Lager)'},
    '{name} {version} (add it first: sandbox-ai toolchain add {value})': {
        'en': '{name} {version} (add it first: sandbox-ai toolchain add {value})',
        'de': '{name} {version} (erst hinzufügen: sandbox-ai toolchain add {value})'},
    'No toolchain in the store or the catalog ({problem})': {
        'en': 'No toolchain in the store or the catalog ({problem})',
        'de': 'Keine Toolchain im Lager oder im Katalog ({problem})'},
    'the catalog is empty': {
        'en': 'the catalog is empty',
        'de': 'der Katalog ist leer'},
    "Mount {name} read-only into {run} at /opt/toolchains/{name}? Its commands are on the agent's PATH from then on.": {
        'en': "Mount {name} read-only into {run} at /opt/toolchains/{name}? Its commands are on the agent's PATH from then on.",
        'de': '{name} nur lesbar unter /opt/toolchains/{name} in {run} einhängen? Ihre Befehle stehen von da an im PATH des Agenten.'},
    'Remove toolchain from {run}': {
        'en': 'Remove toolchain from {run}',
        'de': 'Toolchain aus {run} entfernen'},
    'Add toolchain to {run} on {host}': {
        'en': 'Add toolchain to {run} on {host}',
        'de': 'Toolchain zu {run} auf {host} hinzufügen'},
    'Add toolchain to {run}': {
        'en': 'Add toolchain to {run}',
        'de': 'Toolchain zu {run} hinzufügen'},
    'Toolchain': {
        'en': 'Toolchain',
        'de': 'Toolchain'},
    'Add toolchain…': {
        'en': 'Add toolchain…',
        'de': 'Toolchain hinzufügen…'},
    "Mount a build toolchain of its host's store (Go, Rust, a JDK, Node, Python ...) read-only into the selected sandbox, its commands on the agent's PATH (sandbox-ai toolchain attach)": {
        'en': "Mount a build toolchain of its host's store (Go, Rust, a JDK, Node, Python ...) read-only into the selected sandbox, its commands on the agent's PATH (sandbox-ai toolchain attach)",
        'de': 'Eine Toolchain aus dem Lager ihres Hosts (Go, Rust, ein JDK, Node, Python ...) nur lesbar in die gewählte Sandbox einhängen, ihre Befehle im PATH des Agenten (sandbox-ai toolchain attach)'},
    'Remove toolchain…': {
        'en': 'Remove toolchain…',
        'de': 'Toolchain entfernen…'},
    'Take a toolchain added during the run out again (sandbox-ai toolchain detach)': {
        'en': 'Take a toolchain added during the run out again (sandbox-ai toolchain detach)',
        'de': 'Eine während des Laufs hinzugefügte Toolchain wieder herausnehmen (sandbox-ai toolchain detach)'},
    '{name} {version}: {commands}': {
        'en': '{name} {version}: {commands}',
        'de': '{name} {version}: {commands}'},
    '{name} {version} (downloaded from the signed catalog first)': {
        'en': '{name} {version} (downloaded from the signed catalog first)',
        'de': '{name} {version} (wird zuerst aus dem signierten Katalog heruntergeladen)'},
    'Its registries are opened for the run: {hosts} (not in the security modes high and paranoid).': {
        'en': 'Its registries are opened for the run: {hosts} (not in the security modes high and paranoid).',
        'de': 'Ihre Registrys werden für den Lauf geöffnet: {hosts} (nicht in den Sicherheitsmodi high und paranoid).'},
    'It is downloaded from the signed catalog into the store first ({size} MiB).': {
        'en': 'It is downloaded from the signed catalog into the store first ({size} MiB).',
        'de': 'Sie wird zuerst aus dem signierten Katalog ins Lager heruntergeladen ({size} MiB).'},
    'No toolchain was attached to {run} during its run (toolchains given at the start stay).': {
        'en': 'No toolchain was attached to {run} during its run (toolchains given at the start stay).',
        'de': 'In {run} wurde während des Laufs keine Toolchain eingehängt (beim Start gegebene bleiben).'},
    'Every toolchain of the store is attached to it already.': {
        'en': 'Every toolchain of the store is attached to it already.',
        'de': 'Jede Toolchain des Lagers ist bereits eingehängt.'},
    'No toolchain is in the store, and the signed catalog offers none ({problem}). In a terminal: sandbox-ai toolchain catalog': {
        'en': 'No toolchain is in the store, and the signed catalog offers none ({problem}). In a terminal: sandbox-ai toolchain catalog',
        'de': 'Im Lager liegt keine Toolchain, und der signierte Katalog bietet keine an ({problem}). Im Terminal: sandbox-ai toolchain catalog'},
    '{name} is still in use in {run}: a program of it runs or has one of its files open. Detach it anyway? What is open stays usable until it is closed.': {
        'en': '{name} is still in use in {run}: a program of it runs or has one of its files open. Detach it anyway? What is open stays usable until it is closed.',
        'de': '{name} wird in {run} noch benutzt: Ein Programm daraus läuft oder hat eine ihrer Dateien offen. Trotzdem trennen? Was offen ist, bleibt nutzbar, bis es geschlossen wird.'},
    'Detach anyway': {
        'en': 'Detach anyway',
        'de': 'Trotzdem trennen'},
    'it is empty': {
        'en': 'it is empty',
        'de': 'er ist leer'},
    "default: the start's workspace (the first workspace of the start that uses it)": {
        'en': "default: the start's workspace (the first workspace of the start that uses it)",
        'de': 'Standard: der Arbeitsordner des Starts (der erste Arbeitsordner des Starts, der ihn nutzt)'},
    'default: its own folder {path}': {
        'en': 'default: its own folder {path}',
        'de': 'Standard: sein eigener Ordner {path}'},
    "Folder on this machine for the container's {target}": {
        'en': "Folder on this machine for the container's {target}",
        'de': 'Ordner auf diesem Rechner für {target} im Container'},
    "Folder on {host} for the container's {target}": {
        'en': "Folder on {host} for the container's {target}",
        'de': 'Ordner auf {host} für {target} im Container'},
    'default: its own folder, made by sandbox-ai': {
        'en': 'default: its own folder, made by sandbox-ai',
        'de': 'Standard: sein eigener Ordner, von sandbox-ai angelegt'},
    'default: its own folder on {host}, made there by sandbox-ai': {
        'en': 'default: its own folder on {host}, made there by sandbox-ai',
        'de': 'Standard: sein eigener Ordner auf {host}, dort von sandbox-ai angelegt'},
    "{how}: the start's workspace at {target} ({mode})": {
        'en': "{how}: the start's workspace at {target} ({mode})",
        'de': '{how}: der Arbeitsordner des Starts unter {target} ({mode})'},
    'Add a worker…': {
        'en': 'Add a worker…',
        'de': 'Worker hinzufügen…'},
    "{agent} as Cairn's worker: {words}": {
        'en': "{agent} as Cairn's worker: {words}",
        'de': '{agent} als Worker von Cairn: {words}'},
    'Evidence: {evidence}': {
        'en': 'Evidence: {evidence}',
        'de': 'Beleg: {evidence}'},
    'A task runs: {command}': {
        'en': 'A task runs: {command}',
        'de': 'Eine Aufgabe führt aus: {command}'},
    'empty: every agent of the session': {
        'en': 'empty: every agent of the session',
        'de': 'leer: jeder Agent der Sitzung'},
    'Empty: every agent of the session is a worker, the best supported first. The list beside shows each harness with its traffic light.': {
        'en': 'Empty: every agent of the session is a worker, the best supported first. The list beside shows each harness with its traffic light.',
        'de': 'Leer: Jeder Agent der Sitzung ist ein Worker, der am besten unterstützte zuerst. Die Liste daneben zeigt jedes Harness mit seiner Ampel.'},
    "Cairn's workers": {
        'en': "Cairn's workers",
        'de': 'Cairns Worker'},
    # == What a start lacks: asked once for everything, or each (sandbox/fixes.py; 2026-11-22) ==
    'one question for everything (Fix all, Choose…, Cancel)': {
        'en': 'one question for everything (Fix all, Choose…, Cancel)',
        'de': 'eine Frage für alles (Alles beheben, Wählen…, Abbrechen)'},
    'one question per fix': {
        'en': 'one question per fix',
        'de': 'eine Frage je Korrektur'},
    'What a start lacks': {
        'en': 'What a start lacks',
        'de': 'Was einem Start fehlt'},
    'When a start lacks something sandbox-ai can provide (an image, an MCP server, a toolchain), it lists what it would do and asks: once for all, or for each (fix_questions in {path}; --fix does it unasked). Unsigned or security-relevant ones say so; what the security mode refuses is never offered.': {
        'en': 'When a start lacks something sandbox-ai can provide (an image, an MCP server, a toolchain), it lists what it would do and asks: once for all, or for each (fix_questions in {path}; --fix does it unasked). Unsigned or security-relevant ones say so; what the security mode refuses is never offered.',
        'de': 'Fehlt einem Start etwas, das sandbox-ai bereitstellen kann (ein Image, ein MCP-Server, eine Toolchain), listet er, was er täte, und fragt: einmal für alles oder für jedes (fix_questions in {path}; --fix tut es ohne Rückfrage). Unsigniertes und Sicherheitsrelevantes wird so benannt; was der Sicherheitsmodus ablehnt, wird nie angeboten.'},
    ', UNSIGNED': {
        'en': ', UNSIGNED',
        'de': ', UNSIGNIERT'},
    '; security: {text}': {
        'en': '; security: {text}',
        'de': '; Sicherheit: {text}'},
    '{missing} → {done}': {
        'en': '{missing} → {done}',
        'de': '{missing} → {done}'},
    'still so after its fix ran: see what it said': {
        'en': 'still so after its fix ran: see what it said',
        'de': 'immer noch so, nachdem seine Korrektur lief: siehe ihre Ausgabe'},
    '{missing}: {why}': {
        'en': '{missing}: {why}',
        'de': '{missing}: {why}'},
    'it runs in a terminal': {
        'en': 'it runs in a terminal',
        'de': 'es läuft in einem Terminal'},
    'the image variant {name} of {agent} is not built → built{made} (some minutes, room on the disk)': {
        'en': 'the image variant {name} of {agent} is not built → built{made} (some minutes, room on the disk)',
        'de': 'die Image-Variante {name} von {agent} ist nicht gebaut → wird gebaut{made} (einige Minuten, Platz auf der Platte)'},
    ', made from its recipe first': {
        'en': ', made from its recipe first',
        'de': ', zuerst aus ihrem Rezept angelegt'},
    "the service image {name} is not built on {host} → built from sandbox-ai's own Containerfile (a minute or two; like your images it is UNCHECKED)": {
        'en': "the service image {name} is not built on {host} → built from sandbox-ai's own Containerfile (a minute or two; like your images it is UNCHECKED)",
        'de': 'das Service-Image {name} ist auf {host} nicht gebaut → wird aus dem eigenen Containerfile von sandbox-ai gebaut (ein, zwei Minuten; wie Ihre Images ist es UNCHECKED)'},
    "the service image {name} is not built on this computer → built from sandbox-ai's own Containerfile (a minute or two; like your images it is UNCHECKED)": {
        'en': "the service image {name} is not built on this computer → built from sandbox-ai's own Containerfile (a minute or two; like your images it is UNCHECKED)",
        'de': 'das Service-Image {name} ist auf diesem Rechner nicht gebaut → wird aus dem eigenen Containerfile von sandbox-ai gebaut (ein, zwei Minuten; wie Ihre Images ist es UNCHECKED)'},
    'the MCP server {name} is not added on {host} → added from its catalog (its image is pulled; one without a signed image is asked about on its own, named unsigned)': {
        'en': 'the MCP server {name} is not added on {host} → added from its catalog (its image is pulled; one without a signed image is asked about on its own, named unsigned)',
        'de': 'der MCP-Server {name} ist auf {host} nicht hinzugefügt → wird aus seinem Katalog hinzugefügt (sein Image wird geholt; nach einem ohne signiertes Image wird eigens gefragt, als unsigniert benannt)'},
    'the MCP server {name} is not added on this computer → added from its catalog (its image is pulled; one without a signed image is asked about on its own, named unsigned)': {
        'en': 'the MCP server {name} is not added on this computer → added from its catalog (its image is pulled; one without a signed image is asked about on its own, named unsigned)',
        'de': 'der MCP-Server {name} ist auf diesem Rechner nicht hinzugefügt → wird aus seinem Katalog hinzugefügt (sein Image wird geholt; nach einem ohne signiertes Image wird eigens gefragt, als unsigniert benannt)'},
    '{missing}: not done ({command}).': {
        'en': '{missing}: not done ({command}).',
        'de': '{missing}: nicht erledigt ({command}).'},
    'What the start lacks': {
        'en': 'What the start lacks',
        'de': 'Was dem Start fehlt'},
    'This start needs what is not there yet {place}:\n\n{list}\n\nDo it now? Its progress shows in the notes here and in the tab Preparing the start; the start goes on when everything is there.': {
        'en': 'This start needs what is not there yet {place}:\n\n{list}\n\nDo it now? Its progress shows in the notes here and in the tab Preparing the start; the start goes on when everything is there.',
        'de': 'Diesem Start fehlt {place} noch etwas:\n\n{list}\n\nJetzt erledigen? Der Fortschritt steht in den Hinweisen hier und im Tab Der Start wird vorbereitet; der Start geht weiter, sobald alles da ist.'},
    'Fix all': {
        'en': 'Fix all',
        'de': 'Alles beheben'},
    'What the start lacks ({number} of {total})': {
        'en': 'What the start lacks ({number} of {total})',
        'de': 'Was dem Start fehlt ({number} von {total})'},
    'Do it now {place}?': {
        'en': 'Do it now {place}?',
        'de': 'Jetzt {place} erledigen?'},
    'Do it': {
        'en': 'Do it',
        'de': 'Erledigen'},
    'Not this one': {
        'en': 'Not this one',
        'de': 'Dieses nicht'},
    'The start was checked on {host}.': {
        'en': 'The start was checked on {host}.',
        'de': 'Der Start wurde auf {host} geprüft.'},
    'The start was checked on this computer.': {
        'en': 'The start was checked on this computer.',
        'de': 'Der Start wurde auf diesem Rechner geprüft.'},
    'what sandbox-ai there says the start lacks': {
        'en': 'what sandbox-ai there says the start lacks',
        'de': 'was sandbox-ai dort zum Start als fehlend meldet'},
    '{missing}: change the start - {ways}.': {
        'en': '{missing}: change the start - {ways}.',
        'de': '{missing}: Ändern Sie den Start - {ways}.'},
    ' or ': {
        'en': ' or ',
        'de': ' oder '},
    'security: {text}': {
        'en': 'security: {text}',
        'de': 'Sicherheit: {text}'},
    'sandbox-ai there also says: {list}.': {
        'en': 'sandbox-ai there also says: {list}.',
        'de': 'sandbox-ai dort meldet außerdem: {list}.'},
    'sandbox-ai also says: {list}.': {
        'en': 'sandbox-ai also says: {list}.',
        'de': 'sandbox-ai sagt außerdem: {list}.'},
    'sandbox-ai on {host} is too old for this start (it does not know {options})': {
        'en': 'sandbox-ai on {host} is too old for this start (it does not know {options})',
        'de': 'Das sandbox-ai auf {host} ist für diesen Start zu alt (es kennt {options} nicht)'},
    'update it with its signed release, from this machine': {
        'en': 'update it with its signed release, from this machine',
        'de': 'mit seiner signierten Version aktualisieren, von diesem Rechner aus'},
    'a minute or two': {
        'en': 'a minute or two',
        'de': 'ein, zwei Minuten'},
    'the MCP server {name} has no signed image in its catalog yet → built on {host} from its reviewed source and added UNSIGNED (minutes): {repository}, commit {commit}, {path}; source archive SHA-256 {sha256}; catalog {catalog} ({signed})': {
        'en': 'the MCP server {name} has no signed image in its catalog yet → built on {host} from its reviewed source and added UNSIGNED (minutes): {repository}, commit {commit}, {path}; source archive SHA-256 {sha256}; catalog {catalog} ({signed})',
        'de': 'der MCP-Server {name} hat in seinem Katalog noch kein signiertes Image → auf {host} aus seinem geprüften Quelltext gebaut und UNSIGNIERT hinzugefügt (Minuten): {repository}, Commit {commit}, {path}; SHA-256 des Quellarchivs {sha256}; Katalog {catalog} ({signed})'},
    'the MCP server {name} has no signed image in its catalog yet → built on this computer from its reviewed source and added UNSIGNED (minutes): {repository}, commit {commit}, {path}; source archive SHA-256 {sha256}; catalog {catalog} ({signed})': {
        'en': 'the MCP server {name} has no signed image in its catalog yet → built on this computer from its reviewed source and added UNSIGNED (minutes): {repository}, commit {commit}, {path}; source archive SHA-256 {sha256}; catalog {catalog} ({signed})',
        'de': 'der MCP-Server {name} hat in seinem Katalog noch kein signiertes Image → auf diesem Rechner aus seinem geprüften Quelltext gebaut und UNSIGNIERT hinzugefügt (Minuten): {repository}, Commit {commit}, {path}; SHA-256 des Quellarchivs {sha256}; Katalog {catalog} ({signed})'},
    'the MCP server {name} has no signed image in its catalog yet → built on {host} from its source after its own question (what would be built could not be read yet: {error})': {
        'en': 'the MCP server {name} has no signed image in its catalog yet → built on {host} from its source after its own question (what would be built could not be read yet: {error})',
        'de': 'der MCP-Server {name} hat in seinem Katalog noch kein signiertes Image → auf {host} nach einer eigenen Frage aus seinem Quelltext gebaut (was gebaut würde, ließ sich noch nicht lesen: {error})'},
    'the MCP server {name} has no signed image in its catalog yet → built on this computer from its source after its own question (what would be built could not be read yet: {error})': {
        'en': 'the MCP server {name} has no signed image in its catalog yet → built on this computer from its source after its own question (what would be built could not be read yet: {error})',
        'de': 'der MCP-Server {name} hat in seinem Katalog noch kein signiertes Image → auf diesem Rechner nach einer eigenen Frage aus seinem Quelltext gebaut (was gebaut würde, ließ sich noch nicht lesen: {error})'},
    'image of': {
        'en': 'image of',
        'de': 'Image von'},
    'the image of {name} is not built on {host} → built (about 5 minutes, room on the disk)': {
        'en': 'the image of {name} is not built on {host} → built (about 5 minutes, room on the disk)',
        'de': 'das Image von {name} ist auf {host} nicht gebaut → gebaut (etwa 5 Minuten, Platz auf der Platte)'},
    'the image of {name} is not built on this machine → built (about 5 minutes, room on the disk)': {
        'en': 'the image of {name} is not built on this machine → built (about 5 minutes, room on the disk)',
        'de': 'das Image von {name} ist auf diesem Rechner nicht gebaut → gebaut (etwa 5 Minuten, Platz auf der Platte)'},
    "the VPN profile {name} is not on {host} → made a Tor profile (nothing to fill in; security: the sandbox's connections go through Tor, whose exits see them) - or one of yours, made under Credentials › VPN": {
        'en': "the VPN profile {name} is not on {host} → made a Tor profile (nothing to fill in; security: the sandbox's connections go through Tor, whose exits see them) - or one of yours, made under Credentials › VPN",
        'de': 'das VPN-Profil {name} gibt es auf {host} nicht → als Tor-Profil angelegt (nichts auszufüllen; Sicherheit: die Verbindungen der Sandbox laufen über Tor, dessen Ausgänge sie sehen) - oder eins von Ihnen, unter Zugangsdaten › VPN angelegt'},
    "the VPN profile {name} is not on this machine → made a Tor profile (nothing to fill in; security: the sandbox's connections go through Tor, whose exits see them) - or one of yours, made under Credentials › VPN": {
        'en': "the VPN profile {name} is not on this machine → made a Tor profile (nothing to fill in; security: the sandbox's connections go through Tor, whose exits see them) - or one of yours, made under Credentials › VPN",
        'de': 'das VPN-Profil {name} gibt es auf diesem Rechner nicht → als Tor-Profil angelegt (nichts auszufüllen; Sicherheit: die Verbindungen der Sandbox laufen über Tor, dessen Ausgänge sie sehen) - oder eins von Ihnen, unter Zugangsdaten › VPN angelegt'},
    'the image of {name} (built: about 5 minutes)': {
        'en': 'the image of {name} (built: about 5 minutes)',
        'de': 'das Image von {name} (gebaut: etwa 5 Minuten)'},
    'The image of {names}: not built (sandbox-ai build NAME).': {
        'en': 'The image of {names}: not built (sandbox-ai build NAME).',
        'de': 'Das Image von {names}: nicht gebaut (sandbox-ai build NAME).'},
    '{host} keeps its sandbox-ai for now: the start goes on, and the launcher there says what it does not know (Hosts › Update sandbox-ai).': {
        'en': '{host} keeps its sandbox-ai for now: the start goes on, and the launcher there says what it does not know (Hosts › Update sandbox-ai).',
        'de': '{host} behält sein sandbox-ai vorerst: der Start geht weiter, und der Launcher dort sagt, was er nicht kennt (Hosts › sandbox-ai aktualisieren).'},
    'the image of {name} is still not built after its build ran': {
        'en': 'the image of {name} is still not built after its build ran',
        'de': 'das Image von {name} ist auch nach seinem Bau nicht da'},
    'see the tab Preparing the start': {
        'en': 'see the tab Preparing the start',
        'de': 'siehe den Reiter Der Start wird vorbereitet'},
    '{missing}: the start asks for it in its terminal ({command}).': {
        'en': '{missing}: the start asks for it in its terminal ({command}).',
        'de': '{missing}: der Start fragt in seinem Terminal danach ({command}).'},
    # == mcp update (the user, 2026-11-23: "add mcp update"): the MCP page's Update and Update all ==
    'Take the newer image the catalog of each server selected pins (sandbox-ai mcp update): the catalog read again and its signature checked; its folders, variables, limits and network stay': {
        'en': 'Take the newer image the catalog of each server selected pins (sandbox-ai mcp update): the catalog read again and its signature checked; its folders, variables, limits and network stay',
        'de': 'Das neuere Image nehmen, das der Katalog jedes gewählten Servers pinnt (sandbox-ai mcp update): der Katalog neu gelesen und seine Signatur geprüft; Ordner, Variablen, Limits und Netz bleiben'},
    'Every server of yours from a catalog takes the newer image its catalog pins, where there is one (sandbox-ai mcp update)': {
        'en': 'Every server of yours from a catalog takes the newer image its catalog pins, where there is one (sandbox-ai mcp update)',
        'de': 'Jeder Ihrer Server aus einem Katalog nimmt das neuere Image, das sein Katalog pinnt, wo es eines gibt (sandbox-ai mcp update)'},
    'a newer image': {
        'en': 'a newer image',
        'de': 'ein neueres Image'},
    'Its {signed} catalog pins a newer image: {change}. Update takes it (sandbox-ai mcp update {name}); its folders, variables, limits and network stay.': {
        'en': 'Its {signed} catalog pins a newer image: {change}. Update takes it (sandbox-ai mcp update {name}); its folders, variables, limits and network stay.',
        'de': 'Sein {signed} Katalog pinnt ein neueres Image: {change}. Aktualisieren nimmt es (sandbox-ai mcp update {name}); Ordner, Variablen, Limits und Netz bleiben.'},
    'Update every MCP server of yours whose catalog pins a newer image? Each catalog is read again and its signature checked; each new image is pulled by its digest. Folders, variables, limits and network stay; a running one runs on with its old image until it is stopped.': {
        'en': 'Update every MCP server of yours whose catalog pins a newer image? Each catalog is read again and its signature checked; each new image is pulled by its digest. Folders, variables, limits and network stay; a running one runs on with its old image until it is stopped.',
        'de': 'Jeden Ihrer MCP-Server aktualisieren, dessen Katalog ein neueres Image pinnt? Jeder Katalog wird neu gelesen und seine Signatur geprüft; jedes neue Image wird über seinen Digest geholt. Ordner, Variablen, Limits und Netz bleiben; ein laufender läuft mit seinem alten Image weiter, bis er gestoppt wird.'},
    'Update these {count} MCP servers to the newer image their catalog pins? Each catalog is read again and its signature checked. Folders, variables, limits and network stay; a running one runs on with its old image until it is stopped.': {
        'en': 'Update these {count} MCP servers to the newer image their catalog pins? Each catalog is read again and its signature checked. Folders, variables, limits and network stay; a running one runs on with its old image until it is stopped.',
        'de': 'Diese {count} MCP-Server auf das neuere Image aktualisieren, das ihr Katalog pinnt? Jeder Katalog wird neu gelesen und seine Signatur geprüft. Ordner, Variablen, Limits und Netz bleiben; ein laufender läuft mit seinem alten Image weiter, bis er gestoppt wird.'},
    'The catalog of {names} is not signed: nobody vouched for its new image.': {
        'en': 'The catalog of {names} is not signed: nobody vouched for its new image.',
        'de': 'Der Katalog von {names} ist nicht signiert: Niemand hat sich für sein neues Image verbürgt.'},
    'Updating {names}…': {
        'en': 'Updating {names}…',
        'de': '{names} wird aktualisiert…'},
    'every server of yours': {
        'en': 'every server of yours',
        'de': 'jeder Ihrer Server'},
    'Not updated: {reason}': {
        'en': 'Not updated: {reason}',
        'de': 'Nicht aktualisiert: {reason}'},
    'Updated: {names}.': {
        'en': 'Updated: {names}.',
        'de': 'Aktualisiert: {names}.'},
    'Nothing to update: each runs the image its catalog pins.': {
        'en': 'Nothing to update: each runs the image its catalog pins.',
        'de': 'Nichts zu aktualisieren: Jeder läuft mit dem Image, das sein Katalog pinnt.'},
    'catalog|signed': {
        'en': 'catalog|signed',
        'de': 'signierter'},
    'catalog|unsigned': {
        'en': 'catalog|unsigned',
        'de': 'unsignierter'},
    # hosts: the installations of a host, Uninstall… (2026-11-23)
    '  {host}: the uninstall runs in a terminal tab, where sudo asks for the password': {
        'en': '  {host}: the uninstall runs in a terminal tab, where sudo asks for the password',
        'de': '  {host}: die Deinstallation läuft in einem Terminal-Tab, wo sudo nach dem Passwort fragt'},
    "(with sudo there: the installation is root's)": {
        'en': "(with sudo there: the installation is root's)",
        'de': '(dort mit sudo: die Installation gehört root)'},
    "Also the SSH user's sandbox-ai data there (kept starts, logs, kits, settings, caches, its Podman images)": {
        'en': "Also the SSH user's sandbox-ai data there (kept starts, logs, kits, settings, caches, its Podman images)",
        'de': 'Auch die sandbox-ai-Daten des SSH-Benutzers dort (aufbewahrte Starts, Protokolle, Kits, Einstellungen, Caches, seine Podman-Images)'},
    "Also the SSH user's sandbox-ai data there.": {
        'en': "Also the SSH user's sandbox-ai data there.",
        'de': 'Auch die sandbox-ai-Daten des SSH-Benutzers dort.'},
    'Asking {host} what its uninstall would remove…': {
        'en': 'Asking {host} what its uninstall would remove…',
        'de': '{host} wird gefragt, was seine Deinstallation entfernen würde…'},
    'Both': {
        'en': 'Both',
        'de': 'Beide'},
    'Choose the installation to remove.': {
        'en': 'Choose the installation to remove.',
        'de': 'Wählen Sie die Installation, die entfernt werden soll.'},
    "Remove sandbox-ai on this host - the user's own installation or the system one, when it has both - with its own sandbox-ai uninstall there, after its list of what goes (sandbox-ai hosts uninstall)": {
        'en': "Remove sandbox-ai on this host - the user's own installation or the system one, when it has both - with its own sandbox-ai uninstall there, after its list of what goes (sandbox-ai hosts uninstall)",
        'de': 'sandbox-ai auf diesem Host entfernen - die eigene Installation des Benutzers oder die systemweite, wenn er beide hat - mit seinem eigenen sandbox-ai uninstall dort, nach seiner Liste dessen, was entfernt wird (sandbox-ai hosts uninstall)'},
    'Remove the {what} on {host}?': {
        'en': 'Remove the {what} on {host}?',
        'de': '{what} auf {host} entfernen?'},
    'Remove {host} from the list afterwards': {
        'en': 'Remove {host} from the list afterwards',
        'de': '{host} danach aus der Liste entfernen'},
    "This machine's sandbox-ai is the one the app runs from: remove it in a terminal with sandbox-ai uninstall (--purge: also its data).": {
        'en': "This machine's sandbox-ai is the one the app runs from: remove it in a terminal with sandbox-ai uninstall (--purge: also its data).",
        'de': 'Das sandbox-ai dieses Rechners ist das, aus dem die App läuft: Entfernen Sie es in einem Terminal mit sandbox-ai uninstall (--purge: auch seine Daten).'},
    "This machine's sandbox-ai is the one the app runs from: remove it in a terminal with sandbox-ai uninstall.": {
        'en': "This machine's sandbox-ai is the one the app runs from: remove it in a terminal with sandbox-ai uninstall.",
        'de': 'Das sandbox-ai dieses Rechners ist das, aus dem die App läuft: Entfernen Sie es in einem Terminal mit sandbox-ai uninstall.'},
    'This sandbox-ai cannot uninstall on hosts yet: update it.': {
        'en': 'This sandbox-ai cannot uninstall on hosts yet: update it.',
        'de': 'Dieses sandbox-ai kann auf Hosts noch nicht deinstallieren: Aktualisieren Sie es.'},
    'Uninstall': {
        'en': 'Uninstall',
        'de': 'Deinstallieren'},
    'Uninstall sandbox-ai on the host': {
        'en': 'Uninstall sandbox-ai on the host',
        'de': 'sandbox-ai auf dem Host deinstallieren'},
    'Uninstall sandbox-ai on {host}': {
        'en': 'Uninstall sandbox-ai on {host}',
        'de': 'sandbox-ai auf {host} deinstallieren'},
    'Uninstall the {kind} installation': {
        'en': 'Uninstall the {kind} installation',
        'de': 'Die {kind}-Installation deinstallieren'},
    'Uninstalling sandbox-ai on {host}…': {
        'en': 'Uninstalling sandbox-ai on {host}…',
        'de': 'sandbox-ai wird auf {host} deinstalliert…'},
    'Uninstall…': {
        'en': 'Uninstall…',
        'de': 'Deinstallieren…'},
    'Unticked, the host stays in the list: install sandbox-ai there again with Install… or Update from here…': {
        'en': 'Unticked, the host stays in the list: install sandbox-ai there again with Install… or Update from here…',
        'de': 'Nicht angehakt, bleibt der Host in der Liste: Installieren Sie sandbox-ai dort wieder mit Installieren… oder Von hier aktualisieren…'},
    'What goes': {
        'en': 'What goes',
        'de': 'Was entfernt wird'},
    'What its uninstall removes there': {
        'en': 'What its uninstall removes there',
        'de': 'Was seine Deinstallation dort entfernt'},
    "With it, also the MCP servers' own folders there": {
        'en': "With it, also the MCP servers' own folders there",
        'de': 'Dazu auch die eigenen Ordner der MCP-Server dort'},
    'With it, also the secrets and logins there - they cannot be recovered': {
        'en': 'With it, also the secrets and logins there - they cannot be recovered',
        'de': 'Dazu auch die Geheimnisse und Anmeldungen dort - sie lassen sich nicht wiederherstellen'},
    'With the secrets and logins there - they cannot be recovered.': {
        'en': 'With the secrets and logins there - they cannot be recovered.',
        'de': 'Mit den Geheimnissen und Anmeldungen dort - sie lassen sich nicht wiederherstellen.'},
    'a terminal there runs it': {
        'en': 'a terminal there runs it',
        'de': 'ein Terminal dort führt sie aus'},
    "a terminal there runs {terminal}, the app's commands {commands}": {
        'en': "a terminal there runs {terminal}, the app's commands {commands}",
        'de': 'ein Terminal dort führt {terminal} aus, die Befehle der App {commands}'},
    'its installation': {
        'en': 'its installation',
        'de': 'seine Installation'},
    'no sandbox-ai is left there (install it again: Install…)': {
        'en': 'no sandbox-ai is left there (install it again: Install…)',
        'de': 'dort ist kein sandbox-ai mehr (wieder installieren: Installieren…)'},
    'there now: {left}': {
        'en': 'there now: {left}',
        'de': 'dort jetzt: {left}'},
    '{host} has {count} installations of sandbox-ai. Which one is updated?': {
        'en': '{host} has {count} installations of sandbox-ai. Which one is updated?',
        'de': '{host} hat {count} Installationen von sandbox-ai. Welche wird aktualisiert?'},
    '{host} is no longer in the list': {
        'en': '{host} is no longer in the list',
        'de': '{host} ist nicht mehr in der Liste'},
    '{host}: not removed: {error}': {
        'en': '{host}: not removed: {error}',
        'de': '{host}: nicht entfernt: {error}'},
    '{host}: removed the {what}': {
        'en': '{host}: removed the {what}',
        'de': '{host}: {what} entfernt'},
    '{host}: removing the {what}…': {
        'en': '{host}: removing the {what}…',
        'de': '{host}: {what} wird entfernt…'},
    '{host}: uninstall': {
        'en': '{host}: uninstall',
        'de': '{host}: Deinstallation'},
    '{kind} installation {version}': {
        'en': '{kind} installation {version}',
        'de': '{kind}-Installation {version}'},
    '{kind} installation {version} ({path})': {
        'en': '{kind} installation {version} ({path})',
        'de': '{kind}-Installation {version} ({path})'},
    '{kind} {version}': {
        'en': '{kind} {version}',
        'de': '{kind} {version}'},
    'Asking {host} once more which options it takes…': {
        'en': 'Asking {host} once more which options it takes…',
        'de': '{host} wird noch einmal gefragt, welche Optionen es nimmt…'},
    'Its options are read again now: if it was updated meanwhile, try once more.': {
        'en': 'Its options are read again now: if it was updated meanwhile, try once more.',
        'de': 'Seine Optionen werden jetzt neu gelesen: Wurde es inzwischen aktualisiert, versuchen Sie es noch einmal.'},
    '{kind} installation': {
        'en': '{kind} installation',
        'de': '{kind}-Installation'},
    'Every outbound destination, logged; no approval questions': {
        'en': 'Every outbound destination, logged; no approval questions',
        'de': 'Jedes Ziel nach außen, protokolliert; keine Rückfragen'},
    'The development hosts (the provider, PyPI, npm, GitHub, the OpenAI and Anthropic APIs); approvals on': {
        'en': 'The development hosts (the provider, PyPI, npm, GitHub, the OpenAI and Anthropic APIs); approvals on',
        'de': 'Die Entwicklungs-Hosts (der Anbieter, PyPI, npm, GitHub, die APIs von OpenAI und Anthropic); Freigaben an'},
    "The agent's provider only; approvals on (the default)": {
        'en': "The agent's provider only; approvals on (the default)",
        'de': 'Nur der Anbieter des Agenten; Freigaben an (die Vorgabe)'},
    'The provider only, nothing opened by options; answers at most for the run; writes to other hosts are asked': {
        'en': 'The provider only, nothing opened by options; answers at most for the run; writes to other hosts are asked',
        'de': 'Nur der Anbieter, Optionen öffnen nichts; Antworten höchstens für den Lauf; vor Schreibzugriffen auf andere Hosts wird gefragt'},
    "As high, and every HTTP request but the provider's refused; answers only once": {
        'en': "As high, and every HTTP request but the provider's refused; answers only once",
        'de': 'Wie high, dazu jede HTTP-Anfrage außer an den Anbieter abgelehnt; Antworten nur einmal'},
    'what it may reach by default': {
        'en': 'what it may reach by default',
        'de': 'was sie von sich aus erreichen darf'},
    'what may be opened during the run (Allow…, sandbox-ai net allow)': {
        'en': 'what may be opened during the run (Allow…, sandbox-ai net allow)',
        'de': 'was während des Laufs geöffnet werden darf (Erlauben…, sandbox-ai net allow)'},
    'how long an answer may hold': {
        'en': 'how long an answer may hold',
        'de': 'wie lange eine Antwort gelten darf'},
    "the mode's HTTP rules": {
        'en': "the mode's HTTP rules",
        'de': 'die HTTP-Regeln des Modus'},
    'which hosts taint the run': {
        'en': 'which hosts taint the run',
        'de': 'welche Hosts dem Lauf einen Taint geben'},
    "the package guard's decisions": {
        'en': "the package guard's decisions",
        'de': 'die Entscheidungen des Paketwächters'},
    "the secret guard's decisions": {
        'en': "the secret guard's decisions",
        'de': 'die Entscheidungen des Geheimniswächters'},
    'what a read of a canary file and a canary token leaving do': {
        'en': 'what a read of a canary file and a canary token leaving do',
        'de': 'was das Lesen einer Köderdatei und ein abfließendes Canary-Token bewirken'},
    'whether questions are asked ({value}); until then as it started': {
        'en': 'whether questions are asked ({value}); until then as it started',
        'de': 'ob gefragt wird ({value}); bis dahin wie beim Start'},
    'the privacy check of pushes ({value})': {
        'en': 'the privacy check of pushes ({value})',
        'de': 'die Datenschutzprüfung der Pushes ({value})'},
    'limits: {value} (at once by hand: Limits…)': {
        'en': 'limits: {value} (at once by hand: Limits…)',
        'de': 'Limits: {value} (sofort von Hand: Hardware-Limits…)'},
    'read-only workspaces ({value})': {
        'en': 'read-only workspaces ({value})',
        'de': 'nur lesbare Arbeitsordner ({value})'},
    'debug logs ({value})': {
        'en': 'debug logs ({value})',
        'de': 'Debug-Protokolle ({value})'},
    'the telemetry level ({value})': {
        'en': 'the telemetry level ({value})',
        'de': 'die Telemetrie-Stufe ({value})'},
    'the canary files planted ({value})': {
        'en': 'the canary files planted ({value})',
        'de': 'die ausgelegten Köderdateien ({value})'},
    "questions before MCP tool calls and the agent's own tools in a tainted run; the rule for devices handed over later": {
        'en': "questions before MCP tool calls and the agent's own tools in a tainted run; the rule for devices handed over later",
        'de': 'Rückfragen vor Aufrufen von MCP-Werkzeugen und den eigenen Werkzeugen des Agenten in einem Lauf mit Taint; die Regel für später übergebene Geräte'},
    '{value} stays until the restart; the new mode refuses it at a start: the restart leaves it out': {
        'en': '{value} stays until the restart; the new mode refuses it at a start: the restart leaves it out',
        'de': '{value} bleibt bis zum Neustart; der neue Modus lehnt es bei einem Start ab: Der Neustart lässt es weg'},
    'all': {
        'en': 'all',
        'de': 'alle'},
    'those after the first': {
        'en': 'those after the first',
        'de': 'die nach dem ersten'},
    'every outbound destination': {
        'en': 'every outbound destination',
        'de': 'jedes Ziel nach außen'},
    'HTTPS to {values}': {
        'en': 'HTTPS to {values}',
        'de': 'HTTPS zu {values}'},
    'every port of {values}': {
        'en': 'every port of {values}',
        'de': 'jeder Port von {values}'},
    'TCP {values}': {
        'en': 'TCP {values}',
        'de': 'TCP {values}'},
    'real DNS lookups': {
        'en': 'real DNS lookups',
        'de': 'echte DNS-Abfragen'},
    "this machine's ports {values}": {
        'en': "this machine's ports {values}",
        'de': 'die Ports {values} dieses Rechners'},
    'what was allowed during the run (Allow…, answers for the run): the mode asks again': {
        'en': 'what was allowed during the run (Allow…, answers for the run): the mode asks again',
        'de': 'was während des Laufs erlaubt wurde (Erlauben…, Antworten für den Lauf): Der Modus fragt neu'},
    'Security mode: {mode}': {
        'en': 'Security mode: {mode}',
        'de': 'Sicherheitsmodus: {mode}'},
    "{host} runs a sandbox-ai that cannot change a running sandbox's security mode yet (sandbox-ai mode): update it (Hosts › Update sandbox-ai), or restart the session with --mode there.": {
        'en': "{host} runs a sandbox-ai that cannot change a running sandbox's security mode yet (sandbox-ai mode): update it (Hosts › Update sandbox-ai), or restart the session with --mode there.",
        'de': 'Auf {host} läuft ein sandbox-ai, das den Sicherheitsmodus einer laufenden Sandbox noch nicht ändern kann (sandbox-ai mode): Aktualisieren Sie es (Hosts › sandbox-ai aktualisieren) oder starten Sie die Sitzung dort mit --mode neu.'},
    'Select a running session first.': {
        'en': 'Select a running session first.',
        'de': 'Wählen Sie zuerst eine laufende Sitzung.'},
    "An MCP server's sandbox has the mode its definition starts it with.": {
        'en': "An MCP server's sandbox has the mode its definition starts it with.",
        'de': 'Die Sandbox eines MCP-Servers hat den Modus, mit dem ihre Definition sie startet.'},
    '{name}: security mode {was} → {mode}': {
        'en': '{name}: security mode {was} → {mode}',
        'de': '{name}: Sicherheitsmodus {was} → {mode}'},
    '{mode} (was {started} at the start)': {
        'en': '{mode} (was {started} at the start)',
        'de': '{mode} (beim Start: {started})'},
    '{mode} (was {started})': {
        'en': '{mode} (was {started})',
        'de': '{mode} (vorher {started})'},
    '{mode} is {direction} than {was}.': {
        'en': '{mode} is {direction} than {was}.',
        'de': '{mode} ist {direction} als {was}.'},
    'At once, while it runs:': {
        'en': 'At once, while it runs:',
        'de': 'Sofort, im laufenden Betrieb:'},
    'Only with a restart (until then as it started):': {
        'en': 'Only with a restart (until then as it started):',
        'de': 'Nur mit einem Neustart (bis dahin wie beim Start):'},
    'It cannot be restarted with another mode: {why}': {
        'en': 'It cannot be restarted with another mode: {why}',
        'de': 'Ein Neustart mit einem anderen Modus ist nicht möglich: {why}'},
    'A laxer mode is your decision: nothing of it is applied without this confirmation.': {
        'en': 'A laxer mode is your decision: nothing of it is applied without this confirmation.',
        'de': 'Ein lockererer Modus ist Ihre Entscheidung: Ohne diese Bestätigung wird nichts davon angewendet.'},
    'stricter': {
        'en': 'stricter',
        'de': 'strenger'},
    'laxer': {
        'en': 'laxer',
        'de': 'lockerer'},
    'Not while it runs: {why}': {
        'en': 'Not while it runs: {why}',
        'de': 'Nicht im laufenden Betrieb: {why}'},
    'A restart ends its running processes; the agent continues its conversation.': {
        'en': 'A restart ends its running processes; the agent continues its conversation.',
        'de': 'Ein Neustart beendet die laufenden Prozesse; der Agent setzt sein Gespräch fort.'},
    'Change now': {
        'en': 'Change now',
        'de': 'Jetzt ändern'},
    'Change and restart': {
        'en': 'Change and restart',
        'de': 'Ändern und neu starten'},
    'Not changed: {why}': {
        'en': 'Not changed: {why}',
        'de': 'Nicht geändert: {why}'},
    'Closes: {what}': {
        'en': 'Closes: {what}',
        'de': 'Schließt: {what}'},
    'Opens: {what}': {
        'en': 'Opens: {what}',
        'de': 'Öffnet: {what}'},
    '{mode} and restart': {
        'en': '{mode} and restart',
        'de': '{mode} und neu starten'},
    "Kept in the start's options and started again: everything of the mode holds then (the agent continues its conversation).": {
        'en': "Kept in the start's options and started again: everything of the mode holds then (the agent continues its conversation).",
        'de': 'In den Optionen des Starts behalten und neu gestartet: Dann gilt der ganze Modus (der Agent setzt sein Gespräch fort).'},
    'It is in this mode already.': {
        'en': 'It is in this mode already.',
        'de': 'Sie ist bereits in diesem Modus.'},
    '{name} is in the mode {mode} now.': {
        'en': '{name} is in the mode {mode} now.',
        'de': '{name} ist jetzt im Modus {mode}.'},
    '{name} was started again in the mode {mode}.': {
        'en': '{name} was started again in the mode {mode}.',
        'de': '{name} wurde im Modus {mode} neu gestartet.'},
    'Not restarted: {why}': {
        'en': 'Not restarted: {why}',
        'de': 'Nicht neu gestartet: {why}'},
    'A restart still sets: {what}': {
        'en': 'A restart still sets: {what}',
        'de': 'Ein Neustart setzt noch: {what}'},
    'Nothing was changed.': {
        'en': 'Nothing was changed.',
        'de': 'Nichts wurde geändert.'},
    'It started as {started}.': {
        'en': 'It started as {started}.',
        'de': 'Gestartet als {started}.'},
    '{state}, mode {mode}': {
        'en': '{state}, mode {mode}',
        'de': '{state}, Modus {mode}'},
    # == The Board, todos.txt 2026-11-24: New project, toolchains and their registries, the agent's intro ==
    'Set up a new project: on this machine step by step (folder, agent, network), or in a folder of a host of sandbox-ai hosts; it ends on this board': {
        'en': 'Set up a new project: on this machine step by step (folder, agent, network), or in a folder of a host of sandbox-ai hosts; it ends on this board',
        'de': 'Ein neues Projekt einrichten: auf diesem Rechner Schritt für Schritt (Ordner, Agent, Netzwerk) oder in einem Ordner eines Hosts von sandbox-ai hosts; es endet auf diesem Board'},
    'New project': {
        'en': 'New project',
        'de': 'Neues Projekt'},
    'Where is the new project? On this machine the wizard sets it up step by step. On a host, its folder there is chosen (and created there if it is not), and the board starts on that host.': {
        'en': 'Where is the new project? On this machine the wizard sets it up step by step. On a host, its folder there is chosen (and created there if it is not), and the board starts on that host.',
        'de': 'Wo liegt das neue Projekt? Auf diesem Rechner richtet der Assistent es Schritt für Schritt ein. Auf einem Host wird sein Ordner dort gewählt (und dort angelegt, wenn es ihn nicht gibt), und das Board startet auf diesem Host.'},
    'Asking {host} whether its sandbox-ai can read a project there…': {
        'en': 'Asking {host} whether its sandbox-ai can read a project there…',
        'de': '{host} wird gefragt, ob sein sandbox-ai dort ein Projekt lesen kann…'},
    'New project on {host}': {
        'en': 'New project on {host}',
        'de': 'Neues Projekt auf {host}'},
    'No new project on {host}: {reason}': {
        'en': 'No new project on {host}: {reason}',
        'de': 'Kein neues Projekt auf {host}: {reason}'},
    'Creating {path} on {host}…': {
        'en': 'Creating {path} on {host}…',
        'de': '{path} wird auf {host} angelegt…'},
    'Looking for {path} on {host}…': {
        'en': 'Looking for {path} on {host}…',
        'de': '{path} wird auf {host} gesucht…'},
    '{path} is not on {host} yet. Create the folder there?': {
        'en': '{path} is not on {host} yet. Create the folder there?',
        'de': '{path} gibt es auf {host} noch nicht. Den Ordner dort anlegen?'},
    'Choose a folder below /, not / itself.': {
        'en': 'Choose a folder below /, not / itself.',
        'de': 'Wählen Sie einen Ordner unterhalb von /, nicht / selbst.'},
    '{path} on {host} is no folder (a file, or a symbolic link: not followed).': {
        'en': '{path} on {host} is no folder (a file, or a symbolic link: not followed).',
        'de': '{path} auf {host} ist kein Ordner (eine Datei oder ein symbolischer Link: ihm wird nicht gefolgt).'},
    '{path} is not on {host}: choose a folder that is there, or make it first (New folder…).': {
        'en': '{path} is not on {host}: choose a folder that is there, or make it first (New folder…).',
        'de': '{path} gibt es auf {host} nicht: Wählen Sie einen Ordner, den es dort gibt, oder legen Sie ihn zuerst an (Neuer Ordner…).'},
    "A toolchain brings a compiler or SDK from the signed catalog (Go, Rust, a JDK, Node ...): read-only at /opt/toolchains/NAME, its commands on the agent's PATH. The start opens its package registry (crates.io for Rust); the modes high and paranoid keep it closed": {
        'en': "A toolchain brings a compiler or SDK from the signed catalog (Go, Rust, a JDK, Node ...): read-only at /opt/toolchains/NAME, its commands on the agent's PATH. The start opens its package registry (crates.io for Rust); the modes high and paranoid keep it closed",
        'de': 'Eine Toolchain bringt einen Compiler oder ein SDK aus dem signierten Katalog (Go, Rust, ein JDK, Node ...): nur lesbar unter /opt/toolchains/NAME, ihre Befehle im PATH des Agenten. Der Start öffnet ihre Paket-Registry (crates.io für Rust); die Modi high und paranoid halten sie zu'},
    '{toolchain}: not in the store or the signed catalog of this host - what it needs is not known': {
        'en': '{toolchain}: not in the store or the signed catalog of this host - what it needs is not known',
        'de': '{toolchain}: weder im Lager noch im signierten Katalog dieses Hosts - was sie braucht, ist nicht bekannt'},
    '{toolchain}: needs no registry': {
        'en': '{toolchain}: needs no registry',
        'de': '{toolchain}: braucht keine Registry'},
    '{toolchain}: opened at the start: {needs}': {
        'en': '{toolchain}: opened at the start: {needs}',
        'de': '{toolchain}: beim Start geöffnet: {needs}'},
    '{toolchain}: needs {needs} - kept closed (you chose so)': {
        'en': '{toolchain}: needs {needs} - kept closed (you chose so)',
        'de': '{toolchain}: braucht {needs} - bleibt geschlossen (von Ihnen so gewählt)'},
    "{toolchain}: needs {needs} - refused by the administrator's policy": {
        'en': "{toolchain}: needs {needs} - refused by the administrator's policy",
        'de': '{toolchain}: braucht {needs} - von der Richtlinie des Administrators abgelehnt'},
    '{toolchain}: needs {needs} - refused by {why}': {
        'en': '{toolchain}: needs {needs} - refused by {why}',
        'de': '{toolchain}: braucht {needs} - abgelehnt durch {why}'},
    'none chosen yet': {
        'en': 'none chosen yet',
        'de': 'noch keine gewählt'},
    'registries kept closed': {
        'en': 'registries kept closed',
        'de': 'Registrys bleiben geschlossen'},
    'registries opened': {
        'en': 'registries opened',
        'de': 'Registrys geöffnet'},
    'Registries of the toolchains': {
        'en': 'Registries of the toolchains',
        'de': 'Registrys der Toolchains'},
    'Registries': {
        'en': 'Registries',
        'de': 'Registrys'},
    'Reading what the toolchains need…': {
        'en': 'Reading what the toolchains need…',
        'de': 'Es wird gelesen, was die Toolchains brauchen…'},
    'No toolchain chosen yet.': {
        'en': 'No toolchain chosen yet.',
        'de': 'Noch keine Toolchain gewählt.'},
    'Tell the agent what its sandbox has': {
        'en': 'Tell the agent what its sandbox has',
        'de': 'Dem Agenten sagen, was seine Sandbox hat'},
    'The start writes /sandbox/session/INTRO.md - each folder, toolchain, MCP server, service and device, where it is and how to use it; no secret, no host path - and tells the agent to read it. It is rewritten when something is added while the sandbox runs. Off: --no-intro.': {
        'en': 'The start writes /sandbox/session/INTRO.md - each folder, toolchain, MCP server, service and device, where it is and how to use it; no secret, no host path - and tells the agent to read it. It is rewritten when something is added while the sandbox runs. Off: --no-intro.',
        'de': 'Der Start schreibt /sandbox/session/INTRO.md - jeden Ordner, jede Toolchain, jeden MCP-Server, Service und jedes Gerät, wo es liegt und wie man es nutzt; kein Geheimnis, kein Host-Pfad - und weist den Agenten an, sie zu lesen. Kommt im laufenden Betrieb etwas hinzu, wird sie neu geschrieben. Aus: --no-intro.'},
    'Agent intro': {
        'en': 'Agent intro',
        'de': 'Agenten-Intro'},
    'Which toolchains': {
        'en': 'Which toolchains',
        'de': 'Welche Toolchains'},
    "The toolchains of this host's store first, then the signed catalog's (downloaded before the start). NAME is the newest version, NAME@VERSION that one (jdk@17).": {
        'en': "The toolchains of this host's store first, then the signed catalog's (downloaded before the start). NAME is the newest version, NAME@VERSION that one (jdk@17).",
        'de': 'Zuerst die Toolchains im Lager dieses Hosts, dann die des signierten Katalogs (vor dem Start heruntergeladen). NAME ist die neueste Version, NAME@VERSION genau diese (jdk@17).'},
    'Keep the package registries closed': {
        'en': 'Keep the package registries closed',
        'de': 'Paket-Registrys geschlossen halten'},
    'A registry (crates.io, Maven Central, proxy.golang.org) is where a build downloads its packages from. Unticked: the start opens it. Ticked: it stays closed; builds use only what the project already has.': {
        'en': 'A registry (crates.io, Maven Central, proxy.golang.org) is where a build downloads its packages from. Unticked: the start opens it. Ticked: it stays closed; builds use only what the project already has.',
        'de': 'Eine Registry (crates.io, Maven Central, proxy.golang.org) ist die Quelle, aus der ein Build seine Pakete lädt. Nicht angehakt: Der Start öffnet sie. Angehakt: Sie bleibt zu; Builds nehmen nur, was das Projekt schon hat.'},
    # == Show on Board (Sessions, a terminal tab), the Settings' agent intro (2026-11-24) ==
    'Select one session or sandbox first.': {
        'en': 'Select one session or sandbox first.',
        'de': 'Wählen Sie zuerst eine Sitzung oder Sandbox.'},
    "Only a session or a sandbox has a board (not an MCP server's sandbox).": {
        'en': "Only a session or a sandbox has a board (not an MCP server's sandbox).",
        'de': 'Nur eine Sitzung oder Sandbox hat ein Board (nicht die Sandbox eines MCP-Servers).'},
    'Its project folder is not known.': {
        'en': 'Its project folder is not known.',
        'de': 'Ihr Projektordner ist nicht bekannt.'},
    'Its project folder {path} is not there any more.': {
        'en': 'Its project folder {path} is not there any more.',
        'de': 'Ihr Projektordner {path} ist nicht mehr da.'},
    '{host} is not among the hosts the Board starts on.': {
        'en': '{host} is not among the hosts the Board starts on.',
        'de': '{host} ist nicht unter den Hosts, auf denen das Board startet.'},
    "Show the Board with this session's project: its tab, its board, its Agent part selected": {
        'en': "Show the Board with this session's project: its tab, its board, its Agent part selected",
        'de': 'Das Board mit dem Projekt dieser Sitzung zeigen: ihr Tab, ihr Board, das Teil Agent ausgewählt'},
    "On (the default): every start writes /sandbox/session/INTRO.md - its folders, toolchains, MCP servers, services and devices and how to use each; no secret, no host path - and tells the agent to read it. Off: none does (agent_intro in {path}). A board's Agent part decides for its project.": {
        'en': "On (the default): every start writes /sandbox/session/INTRO.md - its folders, toolchains, MCP servers, services and devices and how to use each; no secret, no host path - and tells the agent to read it. Off: none does (agent_intro in {path}). A board's Agent part decides for its project.",
        'de': 'An (der Standard): Jeder Start schreibt /sandbox/session/INTRO.md - seine Ordner, Toolchains, MCP-Server, Services und Geräte und wie man jedes nutzt; kein Geheimnis, kein Host-Pfad - und weist den Agenten an, sie zu lesen. Aus: keiner tut es (agent_intro in {path}). Das Teil Agent eines Boards entscheidet für sein Projekt.'},
    # == Explanations that explain (the Board's parts and their first setup, 2026-11-24) ==
    "The agent's HOME in the sandbox - the start's own, or a folder of yours that stays - and where its login comes from (the stored one, a file, another session, none)": {
        'en': "The agent's HOME in the sandbox - the start's own, or a folder of yours that stays - and where its login comes from (the stored one, a file, another session, none)",
        'de': 'Das HOME des Agenten in der Sandbox - das eigene des Starts oder ein Ordner von Ihnen, der bleibt - und woher seine Anmeldung kommt (die gespeicherte, eine Datei, eine andere Sitzung, keine)'},
    "Kits give the agent skills, commands, subagents and hooks (read-only in its HOME); project memory keeps its notes for this project between runs; plugins come from sandbox-ai's plugin store": {
        'en': "Kits give the agent skills, commands, subagents and hooks (read-only in its HOME); project memory keeps its notes for this project between runs; plugins come from sandbox-ai's plugin store",
        'de': 'Kits geben dem Agenten Skills, Befehle, Subagenten und Hooks (nur lesbar in seinem HOME); das Projektgedächtnis behält seine Notizen zu diesem Projekt zwischen den Läufen; Plugins kommen aus dem Plugin-Speicher von sandbox-ai'},
    'Which coding agent runs in the sandbox, its model and effort, and whether it asks before it runs a tool': {
        'en': 'Which coding agent runs in the sandbox, its model and effort, and whether it asks before it runs a tool',
        'de': 'Welcher Coding-Agent in der Sandbox läuft, sein Modell und Effort, und ob er fragt, bevor er ein Werkzeug ausführt'},
    'An MCP server gives the agent more tools (a search, a database, a browser ...). It runs in a sandbox of its own with its own network and folders; the agent reaches only its tools': {
        'en': 'An MCP server gives the agent more tools (a search, a database, a browser ...). It runs in a sandbox of its own with its own network and folders; the agent reaches only its tools',
        'de': 'Ein MCP-Server gibt dem Agenten weitere Werkzeuge (eine Suche, eine Datenbank, einen Browser ...). Er läuft in einer eigenen Sandbox mit eigenem Netzwerk und eigenen Ordnern; der Agent erreicht nur seine Werkzeuge'},
    'The most the sandbox may use: memory, CPUs, processes and the size of /tmp': {
        'en': 'The most the sandbox may use: memory, CPUs, processes and the size of /tmp',
        'de': 'Was die Sandbox höchstens nutzen darf: Speicher, CPUs, Prozesse und die Größe von /tmp'},
    'A virtual screen inside the sandbox, so that GUI programs and browsers can run there; a VNC socket lets you watch it': {
        'en': 'A virtual screen inside the sandbox, so that GUI programs and browsers can run there; a VNC socket lets you watch it',
        'de': 'Ein virtueller Bildschirm in der Sandbox, damit GUI-Programme und Browser dort laufen können; über einen VNC-Socket sehen Sie zu'},
    'Whether the agent runs in tmux inside the sandbox: with tmux you can detach from it and attach again while it works': {
        'en': 'Whether the agent runs in tmux inside the sandbox: with tmux you can detach from it and attach again while it works',
        'de': 'Ob der Agent in der Sandbox in tmux läuft: Mit tmux können Sie sich trennen und wieder verbinden, während er arbeitet'},
    "What isolates the agent - Podman (a container of sandbox-ai's image) or Bubblewrap (this computer's own programs) -, which image, and another executable for the agent": {
        'en': "What isolates the agent - Podman (a container of sandbox-ai's image) or Bubblewrap (this computer's own programs) -, which image, and another executable for the agent",
        'de': 'Was den Agenten abschottet - Podman (ein Container aus dem Image von sandbox-ai) oder Bubblewrap (die Programme dieses Rechners) -, welches Image, und ein anderes Programm als Agent'},
    'Devices of this computer the agent may open: a serial port, a USB device, a camera, a GPU. Each one weakens the isolation': {
        'en': 'Devices of this computer the agent may open: a serial port, a USB device, a camera, a GPU. Each one weakens the isolation',
        'de': 'Geräte dieses Rechners, die der Agent öffnen darf: eine serielle Schnittstelle, ein USB-Gerät, eine Kamera, eine GPU. Jedes schwächt die Abschottung'},
    'Open PyPI, so that pip and uv can download Python packages.': {
        'en': 'Open PyPI, so that pip and uv can download Python packages.',
        'de': 'PyPI öffnen, damit pip und uv Python-Pakete laden können.'},
    'Open GitHub: clone and fetch, its API and its release downloads.': {
        'en': 'Open GitHub: clone and fetch, its API and its release downloads.',
        'de': 'GitHub öffnen: Klonen und Abrufen, seine API und seine Release-Downloads.'},
    'Hand the agent a GPU of this computer (only the kinds found here are offered).': {
        'en': 'Hand the agent a GPU of this computer (only the kinds found here are offered).',
        'de': 'Dem Agenten eine GPU dieses Rechners geben (angeboten werden nur die hier gefundenen Arten).'},
    'The most memory the sandbox may use, e.g. 8g.': {
        'en': 'The most memory the sandbox may use, e.g. 8g.',
        'de': 'Der Speicher, den die Sandbox höchstens nutzen darf, z. B. 8g.'},
    # == The Board's Network part: what the other parts open (proposal H of docs/design/network-allowances.md) ==
    'Opened by other parts': {
        'en': 'Opened by other parts',
        'de': 'Von anderen Teilen geöffnet'},
    "What this start reaches because another part of the board opens it (a toolchain's registry, a Git login's server, an API key's host, the LLM server, an agent feature), as the launcher's check says. Change it on that part.": {
        'en': "What this start reaches because another part of the board opens it (a toolchain's registry, a Git login's server, an API key's host, the LLM server, an agent feature), as the launcher's check says. Change it on that part.",
        'de': 'Was dieser Start erreicht, weil ein anderes Teil des Boards es öffnet (die Registry einer Toolchain, der Server eines Git-Logins, der Host eines API-Schlüssels, der LLM-Server, eine Agenten-Funktion), wie die Prüfung des Launchers sagt. Geändert wird es an diesem Teil.'},
    'Not known: the launcher refuses this board (below the board: why).': {
        'en': 'Not known: the launcher refuses this board (below the board: why).',
        'de': 'Nicht bekannt: Der Launcher lehnt dieses Board ab (unter dem Board steht, warum).'},
    "The launcher's check of the board says it in a moment…": {
        'en': "The launcher's check of the board says it in a moment…",
        'de': 'Die Prüfung des Boards durch den Launcher sagt es gleich…'},
    'Not known: the sandbox-ai that checks this board does not say what a start may reach (0.1.245 and newer do).': {
        'en': 'Not known: the sandbox-ai that checks this board does not say what a start may reach (0.1.245 and newer do).',
        'de': 'Nicht bekannt: Das sandbox-ai, das dieses Board prüft, sagt nicht, was ein Start erreichen darf (0.1.245 und neuer tun es).'},
    '{what} - opened by {why}': {
        'en': '{what} - opened by {why}',
        'de': '{what} - geöffnet durch {why}'},
    '{needs} - the toolchains need them; kept closed (the Toolchains part says so, or the board is offline)': {
        'en': '{needs} - the toolchains need them; kept closed (the Toolchains part says so, or the board is offline)',
        'de': '{needs} - die Toolchains brauchen sie; bleiben geschlossen (so sagt es das Teil Toolchains, oder das Board ist offline)'},
    "{needs} - the toolchains need them; refused by the administrator's policy": {
        'en': "{needs} - the toolchains need them; refused by the administrator's policy",
        'de': '{needs} - die Toolchains brauchen sie; von der Richtlinie des Administrators abgelehnt'},
    '{needs} - the toolchains need them; refused by {why}': {
        'en': '{needs} - the toolchains need them; refused by {why}',
        'de': '{needs} - die Toolchains brauchen sie; abgelehnt durch {why}'},
    'Nothing: no other part opens a destination.': {
        'en': 'Nothing: no other part opens a destination.',
        'de': 'Nichts: Kein anderes Teil öffnet ein Ziel.'},
    "Open the toolchains' registries": {
        'en': "Open the toolchains' registries",
        'de': 'Die Registrys der Toolchains öffnen'},
    "Keep the toolchains' registries closed": {
        'en': "Keep the toolchains' registries closed",
        'de': 'Die Registrys der Toolchains geschlossen lassen'},
    "The start opens the registries the toolchains need again (the Toolchains part's check box cleared)": {
        'en': "The start opens the registries the toolchains need again (the Toolchains part's check box cleared)",
        'de': 'Der Start öffnet die Registrys, die die Toolchains brauchen, wieder (das Kästchen des Teils Toolchains abgewählt)'},
    "The start mounts the toolchains and opens none of their registries (the Toolchains part's check box: --toolchain-offline)": {
        'en': "The start mounts the toolchains and opens none of their registries (the Toolchains part's check box: --toolchain-offline)",
        'de': 'Der Start hängt die Toolchains ein und öffnet keine ihrer Registrys (das Kästchen des Teils Toolchains: --toolchain-offline)'},
    # == A start's own logs (Sessions › Look inside › Logs, a terminal tab's Logs; user 2026-11-25) ==
    'Supervisor log': {
        'en': 'Supervisor log',
        'de': 'Supervisor-Protokoll'},
    'What its launcher and agent said: supervisor.log of a session or an MCP server ({command})': {
        'en': 'What its launcher and agent said: supervisor.log of a session or an MCP server ({command})',
        'de': 'Was sein Launcher und sein Agent gesagt haben: supervisor.log einer Sitzung oder eines MCP-Servers ({command})'},
    'Launcher log': {
        'en': 'Launcher log',
        'de': 'Launcher-Protokoll'},
    'launcher.log of its host: what every sandbox-ai command there was asked and decided ({command})': {
        'en': 'launcher.log of its host: what every sandbox-ai command there was asked and decided ({command})',
        'de': 'launcher.log seines Hosts: was jeder Befehl von sandbox-ai dort gefragt wurde und entschieden hat ({command})'},
    "The connection proxy's log of its project, on the Connections page": {
        'en': "The connection proxy's log of its project, on the Connections page",
        'de': 'Das Protokoll des Verbindungs-Proxys seines Projekts, auf der Seite Verbindungen'},
    'MCP calls': {
        'en': 'MCP calls',
        'de': 'MCP-Aufrufe'},
    'Its MCP tool calls, one row each: time, server, tool, decision, why, arguments ({command})': {
        'en': 'Its MCP tool calls, one row each: time, server, tool, decision, why, arguments ({command})',
        'de': 'Seine MCP-Werkzeugaufrufe, einer je Zeile: Zeit, Server, Werkzeug, Entscheidung, Grund, Argumente ({command})'},
    'Blocked egress and file access': {
        'en': 'Blocked egress and file access',
        'de': 'Abgewiesene Verbindungen und Dateizugriffe'},
    'What was blocked and which files were used, with the option that would allow each ({command})': {
        'en': 'What was blocked and which files were used, with the option that would allow each ({command})',
        'de': 'Was abgewiesen wurde und welche Dateien benutzt wurden, mit der Option, die es jeweils erlauben würde ({command})'},
    'Approvals history': {
        'en': 'Approvals history',
        'de': 'Verlauf der Freigaben'},
    'Its questions with their answers, while it runs ({command})': {
        'en': 'Its questions with their answers, while it runs ({command})',
        'de': 'Seine Fragen mit ihren Antworten, solange er läuft ({command})'},
    'A run without a kept start writes to its terminal: it has no supervisor log (a session has one).': {
        'en': 'A run without a kept start writes to its terminal: it has no supervisor log (a session has one).',
        'de': 'Ein Lauf ohne aufbewahrten Start schreibt in sein Terminal: er hat kein Supervisor-Protokoll (eine Sitzung hat eines).'},
    'An MCP server has no log folder of its own: see its MCP calls.': {
        'en': 'An MCP server has no log folder of its own: see its MCP calls.',
        'de': 'Ein MCP-Server hat keinen eigenen Protokollordner: siehe seine MCP-Aufrufe.'},
    'Only while it runs: its questions go with its run folder.': {
        'en': 'Only while it runs: its questions go with its run folder.',
        'de': 'Nur solange er läuft: seine Fragen gehen mit seinem Laufordner.'},
    'Not a start name sandbox-ai takes.': {
        'en': 'Not a start name sandbox-ai takes.',
        'de': 'Kein Name eines Starts, den sandbox-ai annimmt.'},
    "{host}'s sandbox-ai is too old for this log: update it (Hosts › Update sandbox-ai).": {
        'en': "{host}'s sandbox-ai is too old for this log: update it (Hosts › Update sandbox-ai).",
        'de': 'Das sandbox-ai von {host} ist zu alt für dieses Protokoll: Aktualisieren Sie es (Hosts › sandbox-ai aktualisieren).'},
    "This machine's sandbox-ai is too old for this log: update it (sandbox-ai update).": {
        'en': "This machine's sandbox-ai is too old for this log: update it (sandbox-ai update).",
        'de': 'Das sandbox-ai dieses Rechners ist zu alt für dieses Protokoll: Aktualisieren Sie es (sandbox-ai update).'},
    '{count} lines.': {
        'en': '{count} lines.',
        'de': '{count} Zeilen.'},
    'It has not registered with sandbox-ai (yet): only the launcher log of this machine.': {
        'en': 'It has not registered with sandbox-ai (yet): only the launcher log of this machine.',
        'de': 'Er hat sich (noch) nicht bei sandbox-ai registriert: nur das Launcher-Protokoll dieses Rechners.'},
    'No project folder known for it: its connection log is not found.': {
        'en': 'No project folder known for it: its connection log is not found.',
        'de': 'Kein Projektordner bekannt: Sein Verbindungsprotokoll ist nicht zu finden.'},
    'Follow': {
        'en': 'Follow',
        'de': 'Mitverfolgen'},
    'Find in the log': {
        'en': 'Find in the log',
        'de': 'Im Protokoll suchen'},
    'The match before (Shift+F3, Shift+Enter)': {
        'en': 'The match before (Shift+F3, Shift+Enter)',
        'de': 'Der Treffer davor (Umschalt+F3, Umschalt+Eingabe)'},
    'The next match (F3, Enter)': {
        'en': 'The next match (F3, Enter)',
        'de': 'Der nächste Treffer (F3, Eingabe)'},
    'Text of the log': {
        'en': 'Text of the log',
        'de': 'Text des Protokolls'},
    'Copy the selected text, else all of it': {
        'en': 'Copy the selected text, else all of it',
        'de': 'Den markierten Text kopieren, sonst alles'},
    'Save a copy…': {
        'en': 'Save a copy…',
        'de': 'Kopie speichern…'},
    'Write the text shown into a file of this machine': {
        'en': 'Write the text shown into a file of this machine',
        'de': 'Den gezeigten Text in eine Datei dieses Rechners schreiben'},
    'Open in the file manager': {
        'en': 'Open in the file manager',
        'de': 'Im Dateimanager öffnen'},
    "Open the log's folder in the File manager": {
        'en': "Open the log's folder in the File manager",
        'de': 'Den Ordner des Protokolls im Dateimanager öffnen'},
    'Read the log anew': {
        'en': 'Read the log anew',
        'de': 'Das Protokoll neu lesen'},
    'Read once: Reload reads it anew.': {
        'en': 'Read once: Reload reads it anew.',
        'de': 'Einmal gelesen: Neu laden liest es neu.'},
    'A read runs.': {
        'en': 'A read runs.',
        'de': 'Ein Lesen läuft.'},
    'Nothing shown yet.': {
        'en': 'Nothing shown yet.',
        'de': 'Noch nichts angezeigt.'},
    'Only for a start of this machine.': {
        'en': 'Only for a start of this machine.',
        'de': 'Nur für einen Start dieses Rechners.'},
    'The newest {count} lines: only the last {limit} MiB of its {size} MiB are read; the oldest lines go once {kept} are shown.': {
        'en': 'The newest {count} lines: only the last {limit} MiB of its {size} MiB are read; the oldest lines go once {kept} are shown.',
        'de': 'Die neuesten {count} Zeilen: nur die letzten {limit} MiB seiner {size} MiB werden gelesen; die ältesten Zeilen gehen, sobald {kept} angezeigt sind.'},
    'The newest {count} lines.': {
        'en': 'The newest {count} lines.',
        'de': 'Die neuesten {count} Zeilen.'},
    'Copied.': {
        'en': 'Copied.',
        'de': 'Kopiert.'},
    'Save a copy of the log': {
        'en': 'Save a copy of the log',
        'de': 'Eine Kopie des Protokolls speichern'},
    'Not a start name sandbox-ai there takes.': {
        'en': 'Not a start name sandbox-ai there takes.',
        'de': 'Kein Name eines Starts, den sandbox-ai dort annimmt.'},
    '{log} of {name}': {
        'en': '{log} of {name}',
        'de': '{log} von {name}'},
    'Show what is written to the log as it comes, the view at its end': {
        'en': 'Show what is written to the log as it comes, the view at its end',
        'de': 'Zeigen, was ins Protokoll geschrieben wird, sobald es kommt, die Ansicht an seinem Ende'},
    'No file of its own: it is read from its log folder.': {
        'en': 'No file of its own: it is read from its log folder.',
        'de': 'Keine eigene Datei: es wird aus seinem Protokollordner gelesen.'},
    'As {command} on {host} says it.': {
        'en': 'As {command} on {host} says it.',
        'de': 'Wie {command} auf {host} es sagt.'},
    'As {command} on this machine says it.': {
        'en': 'As {command} on this machine says it.',
        'de': 'Wie {command} auf diesem Rechner es sagt.'},
    'Searched again from the other end.': {
        'en': 'Searched again from the other end.',
        'de': 'Vom anderen Ende her weitergesucht.'},
    'Not read yet.': {
        'en': 'Not read yet.',
        'de': 'Noch nicht gelesen.'},
    '{count} lines': {
        'en': '{count} lines',
        'de': '{count} Zeilen'},
    '{size} MiB': {
        'en': '{size} MiB',
        'de': '{size} MiB'},
    '[… {what} skipped: written faster than they are read …]': {
        'en': '[… {what} skipped: written faster than they are read …]',
        'de': '[… {what} übersprungen: schneller geschrieben, als gelesen wird …]'},
    'Follow skipped {what}: the log grows faster than it is read.': {
        'en': 'Follow skipped {what}: the log grows faster than it is read.',
        'de': 'Mitlesen hat {what} übersprungen: das Protokoll wächst schneller, als es gelesen wird.'},
    'The log began anew (rotated or emptied).': {
        'en': 'The log began anew (rotated or emptied).',
        'de': 'Das Protokoll hat neu begonnen (rotiert oder geleert).'},
    'The file manager is not here.': {
        'en': 'The file manager is not here.',
        'de': 'Der Dateimanager ist hier nicht da.'},
    # == A start's folders (Look inside › Open in the file manager), failed connections (2026-11-25) ==
    'HOME': {
        'en': 'HOME',
        'de': 'HOME'},
    'Run folder': {
        'en': 'Run folder',
        'de': 'Laufordner'},
    'Its HOME is packed to save space: Resume unpacks it.': {
        'en': 'Its HOME is packed to save space: Resume unpacks it.',
        'de': 'Sein HOME ist gepackt, um Platz zu sparen: Fortsetzen entpackt es.'},
    'Its HOME is not there (any more).': {
        'en': 'Its HOME is not there (any more).',
        'de': 'Sein HOME ist nicht (mehr) da.'},
    'Its HOME is not there on its host: packed (Resume unpacks it) or removed.': {
        'en': 'Its HOME is not there on its host: packed (Resume unpacks it) or removed.',
        'de': 'Sein HOME ist auf seinem Host nicht da: gepackt (Fortsetzen entpackt es) oder entfernt.'},
    "An MCP server's sandbox keeps no HOME of its own.": {
        'en': "An MCP server's sandbox keeps no HOME of its own.",
        'de': 'Die Sandbox eines MCP-Servers hat kein eigenes HOME.'},
    'A run without a kept start keeps no HOME of its own.': {
        'en': 'A run without a kept start keeps no HOME of its own.',
        'de': 'Ein Lauf ohne aufbewahrten Start hat kein eigenes HOME.'},
    'On a host the Files page opens the folders it lists there: its workspaces and HOME.': {
        'en': 'On a host the Files page opens the folders it lists there: its workspaces and HOME.',
        'de': 'Auf einem Host öffnet die Seite Dateien die Ordner, die er dort auflistet: seine Arbeitsordner und sein HOME.'},
    'Its run folder is not there (any more).': {
        'en': 'Its run folder is not there (any more).',
        'de': 'Sein Laufordner ist nicht (mehr) da.'},
    'Its folders': {
        'en': 'Its folders',
        'de': 'Seine Ordner'},
    'Reading its folders…': {
        'en': 'Reading its folders…',
        'de': 'Seine Ordner werden gelesen…'},
    'Its folders are read in the background: they show here in a moment.': {
        'en': 'Its folders are read in the background: they show here in a moment.',
        'de': 'Seine Ordner werden im Hintergrund gelesen: Sie erscheinen gleich hier.'},
    'No folders of it.': {
        'en': 'No folders of it.',
        'de': 'Keine Ordner von ihm.'},
    'Not there.': {
        'en': 'Not there.',
        'de': 'Nicht da.'},
    '- before it was allowed at {time}': {
        'en': '- before it was allowed at {time}',
        'de': '- bevor es um {time} erlaubt wurde'},
    'Another agent for the selected running session now: in its sandbox (a companion, its own terminal tab) or as a helper in a sandbox of its own (sandbox-ai agents add)': {
        'en': 'Another agent for the selected running session now: in its sandbox (a companion, its own terminal tab) or as a helper in a sandbox of its own (sandbox-ai agents add)',
        'de': 'Ein weiterer Agent für die gewählte laufende Sitzung, jetzt: in ihrer Sandbox (ein Begleiter, ein eigener Terminal-Tab) oder als Helfer in einer eigenen Sandbox (sandbox-ai agents add)'},
    'The selected running session leads a new team, without a restart: its task board is attached to it (sandbox-ai team from-session)': {
        'en': 'The selected running session leads a new team, without a restart: its task board is attached to it (sandbox-ai team from-session)',
        'de': 'Die gewählte laufende Sitzung leitet ein neues Team, ohne Neustart: ihr Aufgaben-Board wird mit ihr verbunden (`sandbox-ai team from-session`)'},
    'One more member for the team the selected session leads: a sandbox of its own on the same workspace (sandbox-ai team add-member)': {
        'en': 'One more member for the team the selected session leads: a sandbox of its own on the same workspace (sandbox-ai team add-member)',
        'de': 'Ein weiteres Mitglied für das Team, das die gewählte Sitzung leitet: eine eigene Sandbox auf demselben Arbeitsordner (sandbox-ai team add-member)'},
    'Stop one member of the team the selected session leads and take it out of the team (sandbox-ai team remove-member)': {
        'en': 'Stop one member of the team the selected session leads and take it out of the team (sandbox-ai team remove-member)',
        'de': 'Ein Mitglied des Teams, das die gewählte Sitzung leitet, anhalten und aus dem Team nehmen (sandbox-ai team remove-member)'},
    '{agent} joins {start} in its sandbox: the same rules, network, approvals and workspace. It signs in in its own terminal (only a restart with it gives it your login, which a start writes back when refreshed).': {
        'en': '{agent} joins {start} in its sandbox: the same rules, network, approvals and workspace. It signs in in its own terminal (only a restart with it gives it your login, which a start writes back when refreshed).',
        'de': '{agent} kommt zu {start} in dessen Sandbox: dieselben Regeln, dasselbe Netz, dieselben Rückfragen und derselbe Arbeitsordner. Er meldet sich in seinem eigenen Terminal an (nur ein Neustart mit ihm gibt ihm Ihre Anmeldung, die ein Start erneuert zurückschreibt).'},
    "{agent} joins team {team} in a sandbox of its own on the team's workspace, as {session}.": {
        'en': "{agent} joins team {team} in a sandbox of its own on the team's workspace, as {session}.",
        'de': '{agent} kommt in das Team {team}, in einer eigenen Sandbox auf dem Arbeitsordner des Teams, als {session}.'},
    "On the run's LLM server": {
        'en': "On the run's LLM server",
        'de': 'Auf dem LLM-Server des Laufs'},
    'With its own provider (your choice)': {
        'en': 'With its own provider (your choice)',
        'de': 'Mit seinem eigenen Anbieter (Ihre Wahl)'},
    '{agent} would use its own provider: what it reads of this workspace and what you tell it goes to that provider, although this run uses the local LLM server {server}.': {
        'en': '{agent} would use its own provider: what it reads of this workspace and what you tell it goes to that provider, although this run uses the local LLM server {server}.',
        'de': '{agent} würde seinen eigenen Anbieter nutzen: Was er aus diesem Arbeitsordner liest und was Sie ihm sagen, geht an diesen Anbieter, obwohl dieser Lauf den lokalen LLM-Server {server} nutzt.'},
    "Behind {vpn} the provider is reached with your account's login: the account names you to that provider, whatever the exit (no longer anonymous towards it).": {
        'en': "Behind {vpn} the provider is reached with your account's login: the account names you to that provider, whatever the exit (no longer anonymous towards it).",
        'de': 'Hinter {vpn} wird der Anbieter mit der Anmeldung Ihres Kontos erreicht: Das Konto nennt Sie diesem Anbieter, gleich welcher Ausgang (ihm gegenüber nicht mehr anonym).'},
    "{agent} works in a sandbox of its own on the same /work, on the run's LLM server {server} with {model}: no login, no provider's host.": {
        'en': "{agent} works in a sandbox of its own on the same /work, on the run's LLM server {server} with {model}: no login, no provider's host.",
        'de': '{agent} arbeitet in einer eigenen Sandbox auf demselben /work, auf dem LLM-Server {server} des Laufs mit {model}: keine Anmeldung, kein Host eines Anbieters.'},
    "LM Studio unloads {lead} when {model} loads, and loads it again at the lead's next request.": {
        'en': "LM Studio unloads {lead} when {model} loads, and loads it again at the lead's next request.",
        'de': 'LM Studio entlädt {lead}, wenn {model} geladen wird, und lädt es bei der nächsten Anfrage des Leiters wieder.'},
    'Add with its own provider': {
        'en': 'Add with its own provider',
        'de': 'Mit eigenem Anbieter hinzufügen'},
    "the team's (optional)": {
        'en': "the team's (optional)",
        'de': 'die des Teams (optional)'},
    "SERVER[:MODEL] (optional; default: the lead's)": {
        'en': "SERVER[:MODEL] (optional; default: the lead's)",
        'de': 'SERVER[:MODELL] (optional; Vorgabe: der des Leiters)'},
    "With its own provider instead of the team's LLM server (your choice)": {
        'en': "With its own provider instead of the team's LLM server (your choice)",
        'de': 'Mit seinem eigenen Anbieter statt des LLM-Servers des Teams (Ihre Wahl)'},
    'Its model: {where}.': {
        'en': 'Its model: {where}.',
        'de': 'Sein Modell: {where}.'},
    "Your choice: it uses its own provider - what it reads of the workspace and what it is told goes to that provider, although the team uses its local LLM server; behind Tor or a VPN your account's login names you to that provider.": {
        'en': "Your choice: it uses its own provider - what it reads of the workspace and what it is told goes to that provider, although the team uses its local LLM server; behind Tor or a VPN your account's login names you to that provider.",
        'de': 'Ihre Wahl: Er nutzt seinen eigenen Anbieter - was er aus dem Arbeitsordner liest und was man ihm sagt, geht an diesen Anbieter, obwohl das Team seinen lokalen LLM-Server nutzt; hinter Tor oder einem VPN nennt die Anmeldung Ihres Kontos Sie diesem Anbieter.'},
    "{agent} starts in a sandbox of its own on the same /work as a helper of {start}, on its LLM server {server}: no login, no provider's host.": {
        'en': "{agent} starts in a sandbox of its own on the same /work as a helper of {start}, on its LLM server {server}: no login, no provider's host.",
        'de': '{agent} startet in einer eigenen Sandbox auf demselben /work als Helfer von {start}, auf dessen LLM-Server {server}: keine Anmeldung, kein Host eines Anbieters.'},
    'It takes from its lead: {options}.': {
        'en': 'It takes from its lead: {options}.',
        'de': 'Es übernimmt von seinem Leiter: {options}.'},
    'The same way past Tor to the same LLM server: no new destination, but one more sandbox that can use it.': {
        'en': 'The same way past Tor to the same LLM server: no new destination, but one more sandbox that can use it.',
        'de': 'Derselbe Weg an Tor vorbei zum selben LLM-Server: kein neues Ziel, aber eine Sandbox mehr, die ihn nutzen kann.'},
    'Add agent to {start}': {
        'en': 'Add agent to {start}',
        'de': 'Agent zu {start} hinzufügen'},
    'In this sandbox (a companion: the same rules, network and workspace)': {
        'en': 'In this sandbox (a companion: the same rules, network and workspace)',
        'de': 'In dieser Sandbox (ein Begleiter: dieselben Regeln, dasselbe Netz, derselbe Arbeitsordner)'},
    'As a helper, in a sandbox of its own on the same /work': {
        'en': 'As a helper, in a sandbox of its own on the same /work',
        'de': 'Als Helfer, in einer eigenen Sandbox auf demselben /work'},
    "{agent} works in a sandbox of its own on the same /work; the session's agent hands it tasks (its MCP server ask). Its tasks and answers show in its tab.": {
        'en': "{agent} works in a sandbox of its own on the same /work; the session's agent hands it tasks (its MCP server ask). Its tasks and answers show in its tab.",
        'de': '{agent} arbeitet in einer eigenen Sandbox auf demselben /work; der Agent der Sitzung gibt ihm Aufgaben (sein MCP-Server ask). Seine Aufgaben und Antworten erscheinen in seinem Tab.'},
    'Add member to team {team}': {
        'en': 'Add member to team {team}',
        'de': 'Mitglied zum Team {team} hinzufügen'},
    'what it is there for, e.g. writes the tests (optional)': {
        'en': 'what it is there for, e.g. writes the tests (optional)',
        'de': 'wofür es da ist, z. B. schreibt die Tests (optional)'},
    "It works in a sandbox of its own on the team's workspace and takes its tasks from the team's task board. A security mode laxer than the others' is flagged: they share the workspace.": {
        'en': "It works in a sandbox of its own on the team's workspace and takes its tasks from the team's task board. A security mode laxer than the others' is flagged: they share the workspace.",
        'de': 'Er arbeitet in einer eigenen Sandbox auf dem Arbeitsordner des Teams und nimmt seine Aufgaben vom Aufgaben-Board des Teams. Ein lockererer Sicherheitsmodus als der der anderen wird markiert: Sie teilen den Arbeitsordner.'},
    '{agent} in {start}': {
        'en': '{agent} in {start}',
        'de': '{agent} in {start}'},
    "{start} leads the team {team} now. Tell it about its team (the task board's instructions say it too):": {
        'en': "{start} leads the team {team} now. Tell it about its team (the task board's instructions say it too):",
        'de': '{start} leitet jetzt das Team {team}. Sagen Sie ihm von seinem Team (die Anweisungen des Aufgaben-Boards sagen es auch):'},
    'Which member of team {team} stops and leaves it? Its tasks not done yet are closed on the task board; its session is kept.': {
        'en': 'Which member of team {team} stops and leaves it? Its tasks not done yet are closed on the task board; its session is kept.',
        'de': 'Welches Mitglied des Teams {team} hält an und verlässt es? Seine noch nicht erledigten Aufgaben werden auf dem Aufgaben-Board geschlossen; seine Sitzung bleibt.'},
    '{agent} joins this sandbox now, in a terminal tab of its own.': {
        'en': '{agent} joins this sandbox now, in a terminal tab of its own.',
        'de': '{agent} kommt jetzt in diese Sandbox, in einem eigenen Terminal-Tab.'},
    '{agent} joins {start} only with a restart: the session is stopped and started again with {agent} beside its agent (its conversation continues; the team image is built if it is not there).': {
        'en': '{agent} joins {start} only with a restart: the session is stopped and started again with {agent} beside its agent (its conversation continues; the team image is built if it is not there).',
        'de': '{agent} kommt zu {start} nur mit einem Neustart: die Sitzung wird angehalten und mit {agent} neben ihrem Agenten neu gestartet (das Gespräch geht weiter; das Team-Image wird gebaut, wenn es fehlt).'},
    'Restart with it': {
        'en': 'Restart with it',
        'de': 'Damit neu starten'},
    'For it, this run may reach: {hosts}.': {
        'en': 'For it, this run may reach: {hosts}.',
        'de': 'Für ihn darf dieser Lauf erreichen: {hosts}.'},
    '{start} leads a new team now, without a restart: its task board is attached to it. Add members afterwards (Agents › Add member…).': {
        'en': '{start} leads a new team now, without a restart: its task board is attached to it. Add members afterwards (Agents › Add member…).',
        'de': '{start} leitet jetzt ein neues Team, ohne Neustart: sein Aufgaben-Board wird mit ihm verbunden. Mitglieder kommen danach dazu (Agenten › Mitglied hinzufügen…).'},
    'It has no login here: it asks for one in its own terminal.': {
        'en': 'It has no login here: it asks for one in its own terminal.',
        'de': 'Er hat hier keine Anmeldung: Er fragt in seinem eigenen Terminal danach.'},
    'The team {team} has no member but its lead.': {
        'en': 'The team {team} has no member but its lead.',
        'de': 'Das Team {team} hat kein Mitglied außer seiner Leitung.'},
    '{agent} cannot join while the sandbox runs - only with a restart of the session (its conversation continues): {why}': {
        'en': '{agent} cannot join while the sandbox runs - only with a restart of the session (its conversation continues): {why}',
        'de': '{agent} kann nicht dazukommen, während die Sandbox läuft - nur mit einem Neustart der Sitzung (das Gespräch geht weiter): {why}'},
    '{agent} cannot join this sandbox: {why}': {
        'en': '{agent} cannot join this sandbox: {why}',
        'de': '{agent} kann nicht in diese Sandbox kommen: {why}'},
    "the team's": {
        'en': "the team's",
        'de': 'der des Teams'},
    'No terminal opened': {
        'en': 'No terminal opened',
        'de': 'Kein Terminal geöffnet'},
    "{agent} starts in a sandbox of its own on the same /work as a helper of {start}: its own login and its provider's hosts there.": {
        'en': "{agent} starts in a sandbox of its own on the same /work as a helper of {start}: its own login and its provider's hosts there.",
        'de': '{agent} startet in einer eigenen Sandbox auf demselben /work als Helfer von {start}: dort seine eigene Anmeldung und die Hosts seines Anbieters.'},
    'restart: {name}': {
        'en': 'restart: {name}',
        'de': 'Neustart: {name}'},
    '{start} leads no team: Agents › Make it a team… first.': {
        'en': '{start} leads no team: Agents › Make it a team… first.',
        'de': '{start} leitet kein Team: Wählen Sie zuerst Agenten › Ein Team daraus machen…'},
    'The team {team} was started by an older sandbox-ai: its members are fixed.': {
        'en': 'The team {team} was started by an older sandbox-ai: its members are fixed.',
        'de': 'Das Team {team} wurde von einem älteren sandbox-ai gestartet: seine Mitglieder stehen fest.'},
    '{agent} stops and leaves team {team}.': {
        'en': '{agent} stops and leaves team {team}.',
        'de': '{agent} hält an und verlässt das Team {team}.'},
    'It cannot join this sandbox.': {
        'en': 'It cannot join this sandbox.',
        'de': 'Er kann nicht in diese Sandbox kommen.'},
    # == the Board's parts that stand for agents, while its project runs (board_agents_live.py, 2026-11-26) ==
    '{start} is paused: resume it first.': {
        'en': '{start} is paused: resume it first.',
        'de': '{start} ist pausiert: Setzen Sie ihn zuerst fort.'},
    '{start} does not run.': {
        'en': '{start} does not run.',
        'de': '{start} läuft nicht.'},
    '{agent} is in {start} already.': {
        'en': '{agent} is in {start} already.',
        'de': '{agent} ist schon in {start}.'},
    '{agent} is off the Board for the next start.': {
        'en': '{agent} is off the Board for the next start.',
        'de': '{agent} ist für den nächsten Start nicht mehr auf dem Board.'},
    'The team {team} runs now: add {agent} to it too?': {
        'en': 'The team {team} runs now: add {agent} to it too?',
        'de': 'Das Team {team} läuft jetzt: {agent} auch dort hinzufügen?'},
    "{agent} is off the Board's team for the next start.": {
        'en': "{agent} is off the Board's team for the next start.",
        'de': '{agent} ist für den nächsten Start nicht mehr im Team des Boards.'},
    '{agent} is its helper already.': {
        'en': '{agent} is its helper already.',
        'de': '{agent} ist schon sein Helfer.'},
    '● live': {
        'en': '● live',
        'de': '● läuft'},
    '● live: {members}': {
        'en': '● live: {members}',
        'de': '● läuft: {members}'},
    '{start} runs this project now and can take {agent} only with a restart: {why}': {
        'en': '{start} runs this project now and can take {agent} only with a restart: {why}',
        'de': '{start} führt dieses Projekt jetzt aus und kann {agent} nur mit einem Neustart aufnehmen: {why}'},
    '{start} runs this project now: add {agent} to it too?': {
        'en': '{start} runs this project now: add {agent} to it too?',
        'de': '{start} führt dieses Projekt jetzt aus: {agent} auch dort hinzufügen?'},
    'Live: {start} runs this project now.': {
        'en': 'Live: {start} runs this project now.',
        'de': 'Live: {start} führt dieses Projekt jetzt aus.'},
    'Live: {start} runs this project on {host} now.': {
        'en': 'Live: {start} runs this project on {host} now.',
        'de': 'Live: {start} führt dieses Projekt jetzt auf {host} aus.'},
    '● +{count} live, not on the Board': {
        'en': '● +{count} live, not on the Board',
        'de': '● +{count} laufen, nicht auf dem Board'},
    'The board changed for the next start; {start} was not asked: {error}': {
        'en': 'The board changed for the next start; {start} was not asked: {error}',
        'de': 'Das Board ist für den nächsten Start geändert; {start} wurde nicht gefragt: {error}'},
    '{agent} is on the Board for the next start. {start} cannot take it now: {why}': {
        'en': '{agent} is on the Board for the next start. {start} cannot take it now: {why}',
        'de': '{agent} ist für den nächsten Start auf dem Board. {start} kann ihn jetzt nicht aufnehmen: {why}'},
    'The Team part is for the next start: {start} cannot lead a team while it runs (paused, a member already, or started by an older sandbox-ai).': {
        'en': 'The Team part is for the next start: {start} cannot lead a team while it runs (paused, a member already, or started by an older sandbox-ai).',
        'de': 'Der Teil Team gilt für den nächsten Start: {start} kann kein Team leiten, solange er läuft (pausiert, schon Mitglied oder von einem älteren sandbox-ai gestartet).'},
    '{start} runs this project as a single session now. Make it a team without a restart?': {
        'en': '{start} runs this project as a single session now. Make it a team without a restart?',
        'de': '{start} führt dieses Projekt jetzt als einzelne Sitzung aus. Ohne Neustart ein Team daraus machen?'},
    'Only for the next start': {
        'en': 'Only for the next start',
        'de': 'Nur für den nächsten Start'},
    '{agent} is a member for the next start. The team {team} was started by an older sandbox-ai: its members are fixed.': {
        'en': '{agent} is a member for the next start. The team {team} was started by an older sandbox-ai: its members are fixed.',
        'de': '{agent} ist für den nächsten Start Mitglied. Das Team {team} wurde von einem älteren sandbox-ai gestartet: Seine Mitglieder stehen fest.'},
    '{agent} leads the running team {team}: it stays until the team stops.': {
        'en': '{agent} leads the running team {team}: it stays until the team stops.',
        'de': '{agent} leitet das laufende Team {team}: Er bleibt, bis das Team anhält.'},
    'Restart without it…': {
        'en': 'Restart without it…',
        'de': 'Ohne ihn neu starten…'},
    'Only a restart takes it out (asked first)': {
        'en': 'Only a restart takes it out (asked first)',
        'de': 'Nur ein Neustart nimmt ihn heraus (vorher gefragt)'},
    '● Team {team} runs now: {members}.': {
        'en': '● Team {team} runs now: {members}.',
        'de': '● Team {team} läuft jetzt: {members}.'},
    'Restart with it…': {
        'en': 'Restart with it…',
        'de': 'Mit ihm neu starten…'},
    'Make it a team now…': {
        'en': 'Make it a team now…',
        'de': 'Jetzt ein Team daraus machen…'},
    'Now and for the next start': {
        'en': 'Now and for the next start',
        'de': 'Jetzt und für den nächsten Start'},
    'Only now': {
        'en': 'Only now',
        'de': 'Nur jetzt'},
    'Add to the team now': {
        'en': 'Add to the team now',
        'de': 'Jetzt zum Team hinzufügen'},
    '● {agent} is in {start}: given at its start.': {
        'en': '● {agent} is in {start}: given at its start.',
        'de': '● {agent} ist in {start}: beim Start mitgegeben.'},
    'Remove from {start} now…': {
        'en': 'Remove from {start} now…',
        'de': 'Jetzt aus {start} entfernen…'},
    'It ends there now (asked first); the part stays for the next start': {
        'en': 'It ends there now (asked first); the part stays for the next start',
        'de': 'Er endet dort jetzt (vorher gefragt); der Teil bleibt für den nächsten Start'},
    'Its task board is attached to it, without a restart (asked first)': {
        'en': 'Its task board is attached to it, without a restart (asked first)',
        'de': 'Sein Aufgaben-Board wird mit ihm verbunden, ohne Neustart (vorher gefragt)'},
    'Add {agent} to the team now…': {
        'en': 'Add {agent} to the team now…',
        'de': '{agent} jetzt zum Team hinzufügen…'},
    "A sandbox of its own on the team's workspace (asked first)": {
        'en': "A sandbox of its own on the team's workspace (asked first)",
        'de': 'Eine eigene Sandbox auf dem Arbeitsordner des Teams (vorher gefragt)'},
    '{agent}: on the Board too': {
        'en': '{agent}: on the Board too',
        'de': '{agent}: auch auf das Board'},
    'Kept for the next start: checked on the Team part (Undo takes it off)': {
        'en': 'Kept for the next start: checked on the Team part (Undo takes it off)',
        'de': 'Für den nächsten Start behalten: im Teil Team angehakt (Rückgängig nimmt es zurück)'},
    'Add to {start} now': {
        'en': 'Add to {start} now',
        'de': 'Jetzt zu {start} hinzufügen'},
    '● {agent} runs in {start} now.': {
        'en': '● {agent} runs in {start} now.',
        'de': '● {agent} läuft jetzt in {start}.'},
    'Add to {start} now…': {
        'en': 'Add to {start} now…',
        'de': 'Jetzt zu {start} hinzufügen…'},
    'Only a restart gives it (asked first)': {
        'en': 'Only a restart gives it (asked first)',
        'de': 'Nur ein Neustart gibt ihn dazu (vorher gefragt)'},
    'It joins the running start now (what it opens is said first)': {
        'en': 'It joins the running start now (what it opens is said first)',
        'de': 'Er kommt jetzt in den laufenden Start (was er öffnet, wird vorher gesagt)'},
    '{start} runs as a single session now.': {
        'en': '{start} runs as a single session now.',
        'de': '{start} läuft jetzt als einzelne Sitzung.'},
    '{start} cannot lead a team while it runs (paused, a member already, or started by an older sandbox-ai).': {
        'en': '{start} cannot lead a team while it runs (paused, a member already, or started by an older sandbox-ai).',
        'de': '{start} kann kein Team leiten, solange er läuft (pausiert, schon Mitglied oder von einem älteren sandbox-ai gestartet).'},
    '{agent} runs in {start} now and has no part on the Board.': {
        'en': '{agent} runs in {start} now and has no part on the Board.',
        'de': '{agent} läuft jetzt in {start} und hat keinen Teil auf dem Board.'},
    'On the Board too': {
        'en': 'On the Board too',
        'de': 'Auch auf das Board'},
    'Kept for the next start: the part is put on the Board (Undo takes it off)': {
        'en': 'Kept for the next start: the part is put on the Board (Undo takes it off)',
        'de': 'Für den nächsten Start behalten: Der Teil kommt auf das Board (Rückgängig nimmt ihn wieder weg)'},
    'Not in {start} now: {why}': {
        'en': 'Not in {start} now: {why}',
        'de': 'Jetzt nicht in {start}: {why}'},
    '{agent} helps {start} now and has no part on the Board.': {
        'en': '{agent} helps {start} now and has no part on the Board.',
        'de': '{agent} hilft jetzt {start} und hat keinen Teil auf dem Board.'},
    '{agent} is a member of the running team and not on the Team part.': {
        'en': '{agent} is a member of the running team and not on the Team part.',
        'de': '{agent} ist Mitglied des laufenden Teams und nicht im Teil Team.'},
    'The helper {agent} of {start} stops now: its sandbox ends, and the agent can no longer hand it tasks.': {
        'en': 'The helper {agent} of {start} stops now: its sandbox ends, and the agent can no longer hand it tasks.',
        'de': 'Der Helfer {agent} von {start} hält jetzt an: Seine Sandbox endet, und der Agent kann ihm keine Aufgaben mehr geben.'},
    '{agent} leaves {start} now: its terminal ends. The hosts opened for it stay open until the run ends.': {
        'en': '{agent} leaves {start} now: its terminal ends. The hosts opened for it stay open until the run ends.',
        'de': '{agent} verlässt {start} jetzt: Sein Terminal endet. Die für ihn geöffneten Hosts bleiben offen, bis der Lauf endet.'},
    '{agent} was given at the start of {start}: only a restart takes it out. The session is stopped and started again without it (its conversation continues).': {
        'en': '{agent} was given at the start of {start}: only a restart takes it out. The session is stopped and started again without it (its conversation continues).',
        'de': '{agent} wurde beim Start von {start} mitgegeben: Nur ein Neustart nimmt ihn heraus. Die Sitzung wird angehalten und ohne ihn neu gestartet (ihr Gespräch geht weiter).'},
    'Restart without it': {
        'en': 'Restart without it',
        'de': 'Ohne ihn neu starten'},
    'Its tasks not done yet are closed on the task board. Its session {session} and its HOME are kept, stopped: `sandbox-ai delete {session} --yes` deletes them.': {
        'en': 'Its tasks not done yet are closed on the task board. Its session {session} and its HOME are kept, stopped: `sandbox-ai delete {session} --yes` deletes them.',
        'de': 'Seine offenen Aufgaben werden auf dem Aufgaben-Board geschlossen. Seine Sitzung {session} und sein HOME bleiben, angehalten: `sandbox-ai delete {session} --yes` löscht sie.'},
    'Remove from {start}': {
        'en': 'Remove from {start}',
        'de': 'Aus {start} entfernen'},
    'Keep it running': {
        'en': 'Keep it running',
        'de': 'Weiterlaufen lassen'},
    'Companion agent': {
        'en': 'Companion agent',
        'de': 'Begleit-Agent'},
    'Helper agent': {
        'en': 'Helper agent',
        'de': 'Helfer-Agent'},
    'Another agent in the same sandbox (--with): the same rules, network and workspace. While the project runs it can join at once': {
        'en': 'Another agent in the same sandbox (--with): the same rules, network and workspace. While the project runs it can join at once',
        'de': 'Ein weiterer Agent in derselben Sandbox (--with): dieselben Regeln, dasselbe Netz, derselbe Arbeitsordner. Läuft das Projekt, kann er sofort dazukommen'},
    'Another agent in a sandbox of its own on the same /work (--helper): the agent hands it tasks with its tool ask. While the project runs it can be added at once': {
        'en': 'Another agent in a sandbox of its own on the same /work (--helper): the agent hands it tasks with its tool ask. While the project runs it can be added at once',
        'de': 'Ein weiterer Agent in einer eigenen Sandbox auf demselben /work (--helper): Der Agent gibt ihm mit seinem Werkzeug ask Aufgaben. Läuft das Projekt, kann er sofort hinzukommen'},
    'in the same sandbox': {
        'en': 'in the same sandbox',
        'de': 'in derselben Sandbox'},
    "a sandbox of its own, the agent's tool ask": {
        'en': "a sandbox of its own, the agent's tool ask",
        'de': 'eine eigene Sandbox, das Werkzeug ask des Agenten'},
    'The agent beside yours in the same sandbox: the same rules, network and workspace.': {
        'en': 'The agent beside yours in the same sandbox: the same rules, network and workspace.',
        'de': 'Der Agent neben Ihrem in derselben Sandbox: dieselben Regeln, dasselbe Netz, derselbe Arbeitsordner.'},
    'The agent in a sandbox of its own on the same /work: yours hands it tasks.': {
        'en': 'The agent in a sandbox of its own on the same /work: yours hands it tasks.',
        'de': 'Der Agent in einer eigenen Sandbox auf demselben /work: Ihrer gibt ihm Aufgaben.'},
    # == review 3 of the operator mode (SAFE, 2026-11-26): its scope, its confirmations ==
    'Not a folder of this sandbox: {path}': {
        'en': 'Not a folder of this sandbox: {path}',
        'de': 'Kein Ordner dieser Sandbox: {path}'},
    'The task goes to these {count} agents: {list}': {
        'en': 'The task goes to these {count} agents: {list}',
        'de': 'Die Aufgabe geht an diese {count} Agenten: {list}'},
}
