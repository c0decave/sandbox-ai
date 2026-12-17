"""English and German texts of the app, part 4 of 13 (i18n.TEXTS: every entry has both). a session's own events in the activity log (the launcher's English words, activi...

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == a session's own events in the activity log (the launcher's English words, activity_page.SESSION_EVENTS) ==
    'session {name} paused': {
        'en': 'session {name} paused',
        'de': 'Sitzung {name} pausiert'},
    'session {name} resumed': {
        'en': 'session {name} resumed',
        'de': 'Sitzung {name} fortgesetzt'},
    'session {name}: terminal attached': {
        'en': 'session {name}: terminal attached',
        'de': 'Sitzung {name}: Terminal verbunden'},
    'session {name}: terminal detached': {
        'en': 'session {name}: terminal detached',
        'de': 'Sitzung {name}: Terminal getrennt'},
    'session {name}: stop requested': {
        'en': 'session {name}: stop requested',
        'de': 'Sitzung {name}: Beenden angefordert'},
    'session {name}: shell opened by you': {
        'en': 'session {name}: shell opened by you',
        'de': 'Sitzung {name}: Shell von Ihnen geöffnet'},
    'session {name}: you ran in its sandbox: {command}': {
        'en': 'session {name}: you ran in its sandbox: {command}',
        'de': 'Sitzung {name}: Sie haben in ihrer Sandbox ausgeführt: {command}'},
    'session {name}: shell closed (exit status {status})': {
        'en': 'session {name}: shell closed (exit status {status})',
        'de': 'Sitzung {name}: Shell geschlossen (Exit-Status {status})'},
    'session {name}: shell closed': {
        'en': 'session {name}: shell closed',
        'de': 'Sitzung {name}: Shell geschlossen'},
    'Event': {
        'en': 'Event',
        'de': 'Ereignis'},
    'Method': {
        'en': 'Method',
        'de': 'Methode'},
    'Target': {
        'en': 'Target',
        'de': 'Ziel'},
    'Bytes': {
        'en': 'Bytes',
        'de': 'Bytes'},
    'writable': {
        'en': 'writable',
        'de': 'beschreibbar'},
    'Runs': {
        'en': 'Runs',
        'de': 'Führt aus'},
    'Entry': {
        'en': 'Entry',
        'de': 'Eintrag'},
    'Title': {
        'en': 'Title',
        'de': 'Titel'},
    'Published': {
        'en': 'Published',
        'de': 'Veröffentlicht'},
    'Catalogs': {
        'en': 'Catalogs',
        'de': 'Kataloge'},
    'Add': {
        'en': 'Add',
        'de': 'Hinzufügen'},
    'Load the catalogs and select an entry first.': {
        'en': 'Load the catalogs and select an entry first.',
        'de': 'Laden Sie die Kataloge und wählen Sie zuerst einen Eintrag.'},
    'How to fix': {
        'en': 'How to fix',
        'de': 'Abhilfe'},
    'Build images': {
        'en': 'Build images',
        'de': 'Images bauen'},
    'Update sandbox-ai': {
        'en': 'Update sandbox-ai',
        'de': 'sandbox-ai aktualisieren'},
    'as the system': {
        'en': 'as the system',
        'de': 'wie das System'},
    'light': {
        'en': 'light',
        'de': 'hell'},
    'dark': {
        'en': 'dark',
        'de': 'dunkel'},
    'hacker': {
        'en': 'hacker',
        'de': 'Hacker'},
    'hacker (neon)': {
        'en': 'hacker (neon)',
        'de': 'Hacker (Neon)'},
    'cyberpunk': {
        'en': 'cyberpunk',
        'de': 'Cyberpunk'},
    'amber': {
        'en': 'amber',
        'de': 'Bernstein'},
    'unicorn': {
        'en': 'unicorn',
        'de': 'Einhorn'},
    'Windows 3.11': {
        'en': 'Windows 3.11',
        'de': 'Windows 3.11'},
    'Windows 3.11 dark': {
        'en': 'Windows 3.11 dark',
        'de': 'Windows 3.11 dunkel'},
    'Windows 2000': {
        'en': 'Windows 2000',
        'de': 'Windows 2000'},
    'Windows 2000 dark': {
        'en': 'Windows 2000 dark',
        'de': 'Windows 2000 dunkel'},
    'Mac': {
        'en': 'Mac',
        'de': 'Mac'},
    'Fallout': {
        'en': 'Fallout',
        'de': 'Fallout'},
    # editor themes and the fonts of the settings
    'Solarized Dark': {
        'en': 'Solarized Dark',
        'de': 'Solarized Dark'},
    'Solarized Light': {
        'en': 'Solarized Light',
        'de': 'Solarized Light'},
    'Dracula': {
        'en': 'Dracula',
        'de': 'Dracula'},
    'Nord': {
        'en': 'Nord',
        'de': 'Nord'},
    'Gruvbox Dark': {
        'en': 'Gruvbox Dark',
        'de': 'Gruvbox Dark'},
    'One Dark': {
        'en': 'One Dark',
        'de': 'One Dark'},
    'Catppuccin Mocha': {
        'en': 'Catppuccin Mocha',
        'de': 'Catppuccin Mocha'},
    'Catppuccin Latte': {
        'en': 'Catppuccin Latte',
        'de': 'Catppuccin Latte'},
    'Tokyo Night': {
        'en': 'Tokyo Night',
        'de': 'Tokyo Night'},
    'Interface font': {
        'en': 'Interface font',
        'de': 'Schrift der Oberfläche'},
    'Monospace font (terminal, code, logs)': {
        'en': 'Monospace font (terminal, code, logs)',
        'de': 'Festbreitenschrift (Terminal, Code, Protokolle)'},
    "the theme's": {
        'en': "the theme's",
        'de': 'die des Farbschemas'},
    '{font} (not installed)': {
        'en': '{font} (not installed)',
        'de': '{font} (nicht installiert)'},
    'Not installed. To get it: {how}': {
        'en': 'Not installed. To get it: {how}',
        'de': 'Nicht installiert. So bekommen Sie sie: {how}'},
    "{font} is not installed, so the theme's font is used. The app downloads no fonts; install it, then start the app again. To get it: {how}": {
        'en': "{font} is not installed, so the theme's font is used. The app downloads no fonts; install it, then start the app again. To get it: {how}",
        'de': '{font} ist nicht installiert, daher gilt die Schrift des Farbschemas. Die App lädt keine Schriften herunter; installieren Sie sie und starten Sie die App dann neu. So bekommen Sie sie: {how}'},
    'comes with macOS': {
        'en': 'comes with macOS',
        'de': 'gehört zu macOS'},
    'in a tab of the app (when available)': {
        'en': 'in a tab of the app (when available)',
        'de': 'in einem Tab der App (wenn verfügbar)'},
    'in a terminal window': {
        'en': 'in a terminal window',
        'de': 'in einem Terminalfenster'},
    'Privacy check: {path}': {
        'en': 'Privacy check: {path}',
        'de': 'Datenschutzprüfung: {path}'},
    'sandbox-ai asks: {sandbox}': {
        'en': 'sandbox-ai asks: {sandbox}',
        'de': 'sandbox-ai fragt: {sandbox}'},
    'Sandbox': {
        'en': 'Sandbox',
        'de': 'Sandbox'},
    'Checking for a newer sandbox-ai…': {
        'en': 'Checking for a newer sandbox-ai…',
        'de': 'Es wird nach einem neueren sandbox-ai gesucht…'},
    'No terminal': {
        'en': 'No terminal',
        'de': 'Kein Terminal'},
    'Not started': {
        'en': 'Not started',
        'de': 'Nicht gestartet'},
    'Choose a file': {
        'en': 'Choose a file',
        'de': 'Datei wählen'},
    'No project configuration': {
        'en': 'No project configuration',
        'de': 'Keine Projektkonfiguration'},
    'Quit': {
        'en': 'Quit',
        'de': 'Beenden'},
    'These are not options of this sandbox-ai version and were left out:': {
        'en': 'These are not options of this sandbox-ai version and were left out:',
        'de': 'Diese Optionen kennt diese sandbox-ai-Version nicht; sie wurden ausgelassen:'},
    'Not written': {
        'en': 'Not written',
        'de': 'Nicht geschrieben'},
    'on': {
        'en': 'on',
        'de': 'an'},
    'off': {
        'en': 'off',
        'de': 'aus'},
    '(needs {hosts})': {
        'en': '(needs {hosts})',
        'de': '(braucht {hosts})'},
    '(error)': {
        'en': '(error)',
        'de': '(Fehler)'},
    'not yet': {
        'en': 'not yet',
        'de': 'noch nicht'},
    'No terminal emulator found. Set SANDBOX_AI_TERMINAL, or run:': {
        'en': 'No terminal emulator found. Set SANDBOX_AI_TERMINAL, or run:',
        'de': 'Kein Terminalprogramm gefunden. Setzen Sie SANDBOX_AI_TERMINAL oder führen Sie aus:'},
    'The terminal window did not start. Its command:': {
        'en': 'The terminal window did not start. Its command:',
        'de': 'Das Terminalfenster startete nicht. Sein Befehl:'},
    'required': {
        'en': 'required',
        'de': 'nötig'},
    'stopped': {
        'en': 'stopped',
        'de': 'gestoppt'},
    'sandbox-ai not found': {
        'en': 'sandbox-ai not found',
        'de': 'sandbox-ai nicht gefunden'},
    'A path must not contain NUL bytes.': {
        'en': 'A path must not contain NUL bytes.',
        'de': 'Ein Pfad darf keine NUL-Bytes enthalten.'},
    'Cancelled.': {
        'en': 'Cancelled.',
        'de': 'Abgebrochen.'},
    'Choose a file or folder below the folder shown.': {
        'en': 'Choose a file or folder below the folder shown.',
        'de': 'Wählen Sie eine Datei oder einen Ordner unterhalb des angezeigten Ordners.'},
    'Choose a file or folder to copy.': {
        'en': 'Choose a file or folder to copy.',
        'de': 'Wählen Sie eine Datei oder einen Ordner zum Kopieren.'},
    'Folders nested more than {count} deep are not copied.': {
        'en': 'Folders nested more than {count} deep are not copied.',
        'de': 'Ordner, die tiefer als {count} Ebenen verschachtelt sind, werden nicht kopiert.'},
    'More than {count} files and folders; copy a smaller part.': {
        'en': 'More than {count} files and folders; copy a smaller part.',
        'de': 'Mehr als {count} Dateien und Ordner; kopieren Sie einen kleineren Teil.'},
    'More than {size}; copy a smaller part.': {
        'en': 'More than {size}; copy a smaller part.',
        'de': 'Mehr als {size}; kopieren Sie einen kleineren Teil.'},
    'Not a path below the folder: {path}': {
        'en': 'Not a path below the folder: {path}',
        'de': 'Kein Pfad unterhalb des Ordners: {path}'},
    'That folder is no longer below the folder shown (moved while it was opened).': {
        'en': 'That folder is no longer below the folder shown (moved while it was opened).',
        'de': 'Dieser Ordner liegt nicht mehr unterhalb des angezeigten Ordners (beim Öffnen verschoben).'},
    'not a regular file': {
        'en': 'not a regular file',
        'de': 'keine reguläre Datei'},
    '{path} exists already. Replace it with the report?': {
        'en': '{path} exists already. Replace it with the report?',
        'de': '{path} gibt es bereits. Durch den Bericht ersetzen?'},
    'The folder shown changed meanwhile; nothing was done.': {
        'en': 'The folder shown changed meanwhile; nothing was done.',
        'de': 'Der angezeigte Ordner hat sich inzwischen geändert; nichts wurde getan.'},
    'This folder holds more than {count} entries: only {count} are listed, and what is selected here leaves the others out.': {
        'en': 'This folder holds more than {count} entries: only {count} are listed, and what is selected here leaves the others out.',
        'de': 'Dieser Ordner enthält mehr als {count} Einträge: Nur {count} sind aufgeführt, und was hier ausgewählt ist, lässt die übrigen aus.'},
    'Nothing can be allowed here: sandbox-ai would have to open more than was refused (or the name carries a canary token, which is never looked up).': {
        'en': 'Nothing can be allowed here: sandbox-ai would have to open more than was refused (or the name carries a canary token, which is never looked up).',
        'de': 'Hier lässt sich nichts erlauben: sandbox-ai müsste mehr öffnen, als abgelehnt wurde (oder der Name trägt ein Canary-Token, das nie aufgelöst wird).'},
    '{name} already exists there.': {
        'en': '{name} already exists there.',
        'de': '{name} gibt es dort bereits.'},
    '{name} is a folder there.': {
        'en': '{name} is a folder there.',
        'de': '{name} ist dort ein Ordner.'},
    '{name} is a symbolic link; links are not copied.': {
        'en': '{name} is a symbolic link; links are not copied.',
        'de': '{name} ist ein symbolischer Link; Links werden nicht kopiert.'},
    '{name} is a symbolic link; links are not followed.': {
        'en': '{name} is a symbolic link; links are not followed.',
        'de': '{name} ist ein symbolischer Link; Links wird nicht gefolgt.'},
    '{name} is not a folder (symbolic links are not followed).': {
        'en': '{name} is not a folder (symbolic links are not followed).',
        'de': '{name} ist kein Ordner (symbolischen Links wird nicht gefolgt).'},
    '{name} is not a regular file.': {
        'en': '{name} is not a regular file.',
        'de': '{name} ist keine reguläre Datei.'},
    '“..” is not followed: paths stay below the folder.': {
        'en': '“..” is not followed: paths stay below the folder.',
        'de': 'Einem „..“ wird nicht gefolgt: Pfade bleiben unterhalb des Ordners.'},
    'Cancel': {
        'en': 'Cancel',
        'de': 'Abbrechen'},
    'Cancelling…': {
        'en': 'Cancelling…',
        'de': 'Wird abgebrochen…'},
    # == work in the background: the busy bar, Cancel and the output of a Task, the window's busy indicator ==
    'Output': {
        'en': 'Output',
        'de': 'Ausgabe'},
    '(open)': {
        'en': '(open)',
        'de': '(geöffnet)'},
    'Running: {pages}…': {
        'en': 'Running: {pages}…',
        'de': 'Läuft: {pages}…'},
    'Kit change running': {
        'en': 'Kit change running',
        'de': 'Änderung am Kit läuft'},
    'sandbox-ai kits {action} {name} is running…': {
        'en': 'sandbox-ai kits {action} {name} is running…',
        'de': 'sandbox-ai kits {action} {name} läuft…'},
    'sandbox-ai kits trust-hooks --revoke {name} is running…': {
        'en': 'sandbox-ai kits trust-hooks --revoke {name} is running…',
        'de': 'sandbox-ai kits trust-hooks --revoke {name} läuft…'},
    'A change is running: wait for it, or cancel it.': {
        'en': 'A change is running: wait for it, or cancel it.',
        'de': 'Eine Änderung läuft: Warten Sie darauf, oder brechen Sie sie ab.'},
    '{title}: not started - another change began while it was asked about. Start it again once that one has ended.': {
        'en': '{title}: not started - another change began while it was asked about. Start it again once that one '
              'has ended.',
        'de': '{title}: nicht gestartet - eine andere Änderung begann, während danach gefragt wurde. Starten Sie es '
              'erneut, sobald diese beendet ist.'},
    'A removal is running: wait for it.': {
        'en': 'A removal is running: wait for it.',
        'de': 'Ein Entfernen läuft: Warten Sie darauf.'},
    'Another extension is edited now: {path} was not added.': {
        'en': 'Another extension is edited now: {path} was not added.',
        'de': 'Inzwischen wird eine andere Erweiterung bearbeitet: {path} wurde nicht hinzugefügt.'},
    '{title}: cancelled. What sandbox-ai did up to then stays; Refresh shows the kits.': {
        'en': '{title}: cancelled. What sandbox-ai did up to then stays; Refresh shows the kits.',
        'de': '{title}: abgebrochen. Was sandbox-ai bis dahin getan hat, bleibt; Neu laden zeigt die Kits.'},
    'Update or installation running': {
        'en': 'Update or installation running',
        'de': 'Aktualisierung oder Installation läuft'},
    'An update or installation is running: wait for it, or cancel it.': {
        'en': 'An update or installation is running: wait for it, or cancel it.',
        'de': 'Eine Aktualisierung oder Installation läuft: Warten Sie darauf, oder brechen Sie sie ab.'},
    '{host}: cancelled': {
        'en': '{host}: cancelled',
        'de': '{host}: abgebrochen'},
    'cancelled': {
        'en': 'cancelled',
        'de': 'abgebrochen'},
    'Which folders sandboxes can write is not known ({error}): nothing is written.': {
        'en': 'Which folders sandboxes can write is not known ({error}): nothing is written.',
        'de': 'Welche Ordner Sandboxen schreiben können, ist nicht bekannt ({error}): Es wird nichts geschrieben.'},
    'Close (Esc)': {
        'en': 'Close (Esc)',
        'de': 'Schließen (Esc)'},
    'Close': {
        'en': 'Close',
        'de': 'Schließen'},
    'Details': {
        'en': 'Details',
        'de': 'Details'},
    'Hide this message': {
        'en': 'Hide this message',
        'de': 'Diese Meldung ausblenden'},
    'OK': {
        'en': 'OK',
        'de': 'OK'},
    'Show or hide what sandbox-ai printed': {
        'en': 'Show or hide what sandbox-ai printed',
        'de': 'Ausgabe von sandbox-ai ein- oder ausblenden'},
    'Stop what runs now': {
        'en': 'Stop what runs now',
        'de': 'Laufende Aktion stoppen'},
    'Sending the answer…': {
        'en': 'Sending the answer…',
        'de': 'Die Antwort wird gesendet…'},
    'Careful: the agent could have written these files, and tools run them or read them as configuration when you use the copy on the host (git, direnv, shells, editors, make): {list}. Look at them before you use the copied folder. Copied files are never executable on the host.': {
        'en': 'Careful: the agent could have written these files, and tools run them or read them as configuration when you use the copy on the host (git, direnv, shells, editors, make): {list}. Look at them before you use the copied folder. Copied files are never executable on the host.',
        'de': 'Vorsicht: Diese Dateien kann der Agent geschrieben haben, und Werkzeuge führen sie aus oder lesen sie als Konfiguration, wenn die Kopie auf dem Host benutzt wird (git, direnv, Shells, Editoren, make): {list}. Prüfen Sie sie, bevor Sie den kopierten Ordner benutzen. Kopierte Dateien sind auf dem Host nie ausführbar.'},
    'Files that run or configure tools': {
        'en': 'Files that run or configure tools',
        'de': 'Dateien, die Werkzeuge ausführen oder konfigurieren'},
    '{path} has no .sandbox-ai.json.': {
        'en': '{path} has no .sandbox-ai.json.',
        'de': '{path} enthält keine .sandbox-ai.json.'},
    'Agent: {agent}': {
        'en': 'Agent: {agent}',
        'de': 'Agent: {agent}'},
    'It widens what the sandbox may do or see:': {
        'en': 'It widens what the sandbox may do or see:',
        'de': 'Sie erweitert, was die Sandbox darf oder sieht:'},
    'Further workspaces: {list}': {
        'en': 'Further workspaces: {list}',
        'de': 'Weitere Arbeitsordner: {list}'},
    'Agent arguments: {list}': {
        'en': 'Agent arguments: {list}',
        'de': 'Argumente für den Agenten: {list}'},
    'This project configuration cannot be used': {
        'en': 'This project configuration cannot be used',
        'de': 'Diese Projektkonfiguration kann nicht verwendet werden'},
    '{path} changed since you trusted it.': {
        'en': '{path} changed since you trusted it.',
        'de': '{path} wurde geändert, seit ihr vertraut wurde.'},
    '{path} is trusted as it is: nothing to review.': {
        'en': '{path} is trusted as it is: nothing to review.',
        'de': '{path} ist so, wie sie ist, bereits vertrauenswürdig: Es gibt nichts zu prüfen.'},
    '{path} is not trusted yet.': {
        'en': '{path} is not trusted yet.',
        'de': '{path} ist noch nicht vertrauenswürdig.'},
    'Review the project configuration': {
        'en': 'Review the project configuration',
        'de': 'Projektkonfiguration prüfen'},
    'Trust': {
        'en': 'Trust',
        'de': 'Vertrauen'},
    'Not trusted': {
        'en': 'Not trusted',
        'de': 'Nicht vertraut'},
    "Trusted: {path}. The form starts in that folder; the launcher applies the file's options itself.": {
        'en': "Trusted: {path}. The form starts in that folder; the launcher applies the file's options itself.",
        'de': 'Vertraut: {path}. Das Formular startet in diesem Ordner; der Launcher wendet die Optionen der Datei selbst an.'},
    'Reading the logs…': {
        'en': 'Reading the logs…',
        'de': 'Die Protokolle werden gelesen…'},
    'Copying to the host…': {
        'en': 'Copying to the host…',
        'de': 'Wird auf den Host kopiert…'},
    'Copied without the executable bit (make a file executable yourself once you trust it): {list}': {
        'en': 'Copied without the executable bit (make a file executable yourself once you trust it): {list}',
        'de': 'Ohne Ausführungsrecht kopiert (machen Sie eine Datei erst selbst ausführbar, wenn Sie ihr vertrauen): {list}'},
    'No answer within {seconds} s.': {
        'en': 'No answer within {seconds} s.',
        'de': 'Keine Antwort innerhalb von {seconds} s.'},
    'Still at work: {pages}. Quit anyway? Copies are cancelled and what they created is removed; running sandbox-ai commands are stopped.': {
        'en': 'Still at work: {pages}. Quit anyway? Copies are cancelled and what they created is removed; running sandbox-ai commands are stopped.',
        'de': 'Noch in Arbeit: {pages}. Trotzdem beenden? Kopien werden abgebrochen und was sie angelegt haben entfernt; laufende sandbox-ai-Befehle werden beendet.'},
    'Stop and quit': {
        'en': 'Stop and quit',
        'de': 'Abbrechen und beenden'},
    'Keep working': {
        'en': 'Keep working',
        'de': 'Weiterarbeiten'},
    'Cannot read {path}: {error}': {
        'en': 'Cannot read {path}: {error}',
        'de': '{path} kann nicht gelesen werden: {error}'},
    'Keep answering in the tray when the window is closed': {
        'en': 'Keep answering in the tray when the window is closed',
        'de': 'Bei geschlossenem Fenster im Infobereich antworten'},
    'Window': {
        'en': 'Window',
        'de': 'Fenster'},
    'Start at login, in the tray': {
        'en': 'Start at login, in the tray',
        'de': 'Bei der Anmeldung starten, im Infobereich'},
    'Writes ~/Library/LaunchAgents/org.sandbox-ai.app.plist (a login item); unticked, it is removed': {
        'en': 'Writes ~/Library/LaunchAgents/org.sandbox-ai.app.plist (a login item); unticked, it is removed',
        'de': 'Schreibt ~/Library/LaunchAgents/org.sandbox-ai.app.plist (ein Anmeldeobjekt); abgewählt wird es entfernt'},
    'Writes ~/.config/autostart/sandbox-ai-app.desktop; unticked, it is removed': {
        'en': 'Writes ~/.config/autostart/sandbox-ai-app.desktop; unticked, it is removed',
        'de': 'Schreibt ~/.config/autostart/sandbox-ai-app.desktop; abgewählt wird sie entfernt'},
    '{count} sandbox(es) still run. Without this window nobody answers their questions: a request that asks fails after {seconds} seconds (its question stays open for sandbox-ai approvals and the web interface). Quit anyway?': {
        'en': '{count} sandbox(es) still run. Without this window nobody answers their questions: a request that asks fails after {seconds} seconds (its question stays open for sandbox-ai approvals and the web interface). Quit anyway?',
        'de': '{count} Sandboxen laufen noch. Ohne dieses Fenster beantwortet niemand ihre Fragen: eine Anfrage, die fragt, schlägt nach {seconds} Sekunden fehl (ihre Frage bleibt offen für sandbox-ai approvals und die Weboberfläche). Trotzdem beenden?'},
    'Show sandbox-ai': {
        'en': 'Show sandbox-ai',
        'de': 'sandbox-ai anzeigen'},
    'There is no system tray here': {
        'en': 'There is no system tray here',
        'de': 'Hier gibt es keinen Infobereich'},
    'sandbox-ai keeps answering in the system tray; quit it from the tray menu.': {
        'en': 'sandbox-ai keeps answering in the system tray; quit it from the tray menu.',
        'de': 'sandbox-ai antwortet im Infobereich weiter; beenden Sie es über dessen Menü.'},
    'Keep the window': {
        'en': 'Keep the window',
        'de': 'Fenster behalten'},
    'Start at login': {
        'en': 'Start at login',
        'de': 'Bei der Anmeldung starten'},
    'Forget…': {
        'en': 'Forget…',
        'de': 'Vergessen…'},
    "The project's sandboxes ask again next time": {
        'en': "The project's sandboxes ask again next time",
        'de': 'Die Sandboxen des Projekts fragen beim nächsten Mal wieder'},
    'No details: {error}': {
        'en': 'No details: {error}',
        'de': 'Keine Details: {error}'},
    'Address {address}, port {port}, protocol {protocol}.': {
        'en': 'Address {address}, port {port}, protocol {protocol}.',
        'de': 'Adresse {address}, Port {port}, Protokoll {protocol}.'},
    'No earlier connections of this run to it in its log.': {
        'en': 'No earlier connections of this run to it in its log.',
        'de': 'Keine früheren Verbindungen dieses Laufs dorthin in seinem Protokoll.'},
    'Project': {
        'en': 'Project',
        'de': 'Projekt'},
    'Allowed': {
        'en': 'Allowed',
        'de': 'Erlaubt'},
    'This sandbox-ai version cannot list them yet: update it.': {
        'en': 'This sandbox-ai version cannot list them yet: update it.',
        'de': 'Diese sandbox-ai-Version kann sie noch nicht auflisten: Aktualisieren Sie sie.'},
    'Select an entry first.': {
        'en': 'Select an entry first.',
        'de': 'Wählen Sie zuerst einen Eintrag.'},
    'Forget': {
        'en': 'Forget',
        'de': 'Vergessen'},
    'Forgotten.': {
        'en': 'Forgotten.',
        'de': 'Vergessen.'},
    'The agent calls it {host}: not verified, the address is what is opened.': {
        'en': 'The agent calls it {host}: not verified, the address is what is opened.',
        'de': 'Der Agent nennt es {host}: nicht geprüft, geöffnet wird die Adresse.'},
    'Cannot read them: {error}': {
        'en': 'Cannot read them: {error}',
        'de': 'Nicht lesbar: {error}'},
    'Nothing is allowed always.': {
        'en': 'Nothing is allowed always.',
        'de': 'Nichts ist immer erlaubt.'},
    "Forget {entry} for {project}? The project's next sandboxes ask again. Sandboxes running now keep what they already allowed until they end (take it back there with Sessions › Revoke…, sandbox-ai net revoke).": {
        'en': "Forget {entry} for {project}? The project's next sandboxes ask again. Sandboxes running now keep what they already allowed until they end (take it back there with Sessions › Revoke…, sandbox-ai net revoke).",
        'de': '{entry} für {project} vergessen? Die nächsten Sandboxen des Projekts fragen wieder. Laufende Sandboxen behalten, was sie schon erlaubt bekommen haben, bis sie enden (dort zurücknehmen mit Sitzungen › Zurücknehmen…, sandbox-ai net revoke).'},
    'Not written: the app runs from {path}, inside {folder}, which a sandbox can write (it could change what starts at your next login). Install the app outside sandbox folders.': {
        'en': 'Not written: the app runs from {path}, inside {folder}, which a sandbox can write (it could change what starts at your next login). Install the app outside sandbox folders.',
        'de': 'Nicht geschrieben: die App läuft aus {path}, in {folder}, den eine Sandbox beschreiben kann (sie könnte ändern, was bei der nächsten Anmeldung startet). Installieren Sie die App außerhalb von Sandbox-Ordnern.'},
    "Reading what the run's log knows about it…": {
        'en': "Reading what the run's log knows about it…",
        'de': 'Was das Protokoll des Laufs darüber weiß, wird gelesen…'},
    'The agent wants to look up {name}. Nothing is looked up before you answer: the name itself can carry data out. Allowing resolves it and opens only its public addresses.': {
        'en': 'The agent wants to look up {name}. Nothing is looked up before you answer: the name itself can carry data out. Allowing resolves it and opens only its public addresses.',
        'de': 'Der Agent will {name} nachschlagen. Vor Ihrer Antwort wird nichts nachgeschlagen: schon der Name kann Daten hinaustragen. Erlauben löst ihn auf und öffnet nur seine öffentlichen Adressen.'},
    'Last connections of this run to it, from its log (text the agent chose, shown as it is):': {
        'en': 'Last connections of this run to it, from its log (text the agent chose, shown as it is):',
        'de': 'Letzte Verbindungen dieses Laufs dorthin, aus seinem Protokoll (Text, den der Agent gewählt hat, unverändert gezeigt):'},
    'Careful: {path} lies in {folder}, which a sandbox can write or could write in an earlier run: an agent may have changed this code. Install the app and sandbox-ai outside every sandbox folder.': {
        'en': 'Careful: {path} lies in {folder}, which a sandbox can write or could write in an earlier run: an agent may have changed this code. Install the app and sandbox-ai outside every sandbox folder.',
        'de': 'Vorsicht: {path} liegt in {folder}, den eine Sandbox beschreiben kann oder in einem früheren Lauf beschreiben konnte: ein Agent kann diesen Code verändert haben. Installieren Sie App und sandbox-ai außerhalb aller Sandbox-Ordner.'},
    'sandbox-ai in a sandbox folder': {
        'en': 'sandbox-ai in a sandbox folder',
        'de': 'sandbox-ai in einem Sandbox-Ordner'},
    "Load sandbox-ai's code from there anyway?": {
        'en': "Load sandbox-ai's code from there anyway?",
        'de': 'Den Code von sandbox-ai trotzdem von dort laden?'},
    'Load anyway': {
        'en': 'Load anyway',
        'de': 'Trotzdem laden'},
    'Block always': {
        'en': 'Block always',
        'de': 'Immer sperren'},
    'allowed: address and port': {
        'en': 'allowed: address and port',
        'de': 'erlaubt: Adresse und Port'},
    'allowed: host name': {
        'en': 'allowed: host name',
        'de': 'erlaubt: Hostname'},
    'blocked: address and port': {
        'en': 'blocked: address and port',
        'de': 'gesperrt: Adresse und Port'},
    'blocked: host name': {
        'en': 'blocked: host name',
        'de': 'gesperrt: Hostname'},
    '--local-config is for OpenCode only.': {
        'en': '--local-config is for OpenCode only.',
        'de': '--local-config ist nur für OpenCode.'},
    '--no-inspect has no effect without the connection proxy.': {
        'en': '--no-inspect has no effect without the connection proxy.',
        'de': '--no-inspect wirkt ohne Verbindungs-Proxy nicht.'},
    'A mount goes under /work, /mnt or /opt.': {
        'en': 'A mount goes under /work, /mnt or /opt.',
        'de': 'Eine Einbindung gehört unter /work, /mnt oder /opt.'},
    'The mount destination {dest} is not a plain absolute path (no .., no // and no / at the end).': {
        'en': 'The mount destination {dest} is not a plain absolute path (no .., no // and no / at the end).',
        'de': 'Das Ziel {dest} der Einbindung ist kein schlichter absoluter Pfad (kein .., kein // und kein / am '
              'Ende).'},
    'A mount needs a folder or file.': {
        'en': 'A mount needs a folder or file.',
        'de': 'Eine Einbindung braucht einen Ordner oder eine Datei.'},
    'Mount paths cannot contain commas or control characters.': {
        'en': 'Mount paths cannot contain commas or control characters.',
        'de': 'Pfade einer Einbindung dürfen keine Kommas oder Steuerzeichen enthalten.'},
    'A mount is read-only (ro) or writable (rw).': {
        'en': 'A mount is read-only (ro) or writable (rw).',
        'de': 'Eine Einbindung ist nur lesbar (ro) oder beschreibbar (rw).'},
    "A request rule is 'HOST METHODS PATH', e.g. 'api.github.com GET,HEAD /repos/*': {rule}": {
        'en': "A request rule is 'HOST METHODS PATH', e.g. 'api.github.com GET,HEAD /repos/*': {rule}",
        'de': "Eine Anfrageregel ist 'HOST METHODEN PFAD', z. B. 'api.github.com GET,HEAD /repos/*': {rule}"},
    'A resolver is one IP address: {value}': {
        'en': 'A resolver is one IP address: {value}',
        'de': 'Ein Resolver ist eine IP-Adresse: {value}'},
    'A workspace needs a folder.': {
        'en': 'A workspace needs a folder.',
        'de': 'Ein Arbeitsordner braucht einen Ordner.'},
    'A workspace path cannot contain commas or new lines.': {
        'en': 'A workspace path cannot contain commas or new lines.',
        'de': 'Ein Arbeitsordner-Pfad darf keine Kommas oder Zeilenumbrüche enthalten.'},
    'Workspaces must not overlap: {first} and {second}': {
        'en': 'Workspaces must not overlap: {first} and {second}',
        'de': 'Arbeitsordner dürfen sich nicht überschneiden: {first} und {second}'},
    'The workspace {path} is a relative path: give the folder in full (/… or ~/…).': {
        'en': 'The workspace {path} is a relative path: give the folder in full (/… or ~/…).',
        'de': 'Der Arbeitsordner {path} ist ein relativer Pfad: Geben Sie den Ordner vollständig an (/… oder ~/…).'},
    "The name and email of the agent's commits, and the tokens it pushes with - the token proxy adds them on the wire, so the agent never sees them": {
        'en': "The name and email of the agent's commits, and the tokens it pushes with - the token proxy adds them on the wire, so the agent never sees them",
        'de': 'Name und E-Mail der Commits des Agenten und die Tokens, mit denen er pusht - der Token-Proxy setzt sie unterwegs ein, sodass der Agent sie nie sieht'},
    'Connection proxy': {
        'en': 'Connection proxy',
        'de': 'Verbindungs-Proxy'},
    'Connection proxy: TLS inspected, every request logged': {
        'en': 'Connection proxy: TLS inspected, every request logged',
        'de': 'Verbindungs-Proxy: TLS geprüft, jede Anfrage protokolliert'},
    'Copy the login or copy none: not both.': {
        'en': 'Copy the login or copy none: not both.',
        'de': 'Die Anmeldung kopieren oder keine: nicht beides.'},
    'Devices and GPU': {
        'en': 'Devices and GPU',
        'de': 'Geräte und GPU'},
    'Display': {
        'en': 'Display',
        'de': 'Bildschirm'},
    'Egress-all: every outbound destination': {
        'en': 'Egress-all: every outbound destination',
        'de': 'Egress-all: jedes ausgehende Ziel'},
    'Every connection of the agent passes the connection proxy: it opens and logs TLS, checks pushes for private data and applies the rules per host': {
        'en': 'Every connection of the agent passes the connection proxy: it opens and logs TLS, checks pushes for private data and applies the rules per host',
        'de': 'Jede Verbindung des Agenten läuft durch den Verbindungs-Proxy: Er öffnet und protokolliert TLS, prüft Pushes auf private Daten und wendet die Regeln je Host an'},
    'Git tokens need network access to their server; offline has none.': {
        'en': 'Git tokens need network access to their server; offline has none.',
        'de': 'Git-Tokens brauchen Netzwerkzugang zu ihrem Server; offline gibt es keinen.'},
    'Git tokens only in the proxy: the agent never sees them': {
        'en': 'Git tokens only in the proxy: the agent never sees them',
        'de': 'Git-Tokens nur im Proxy: der Agent sieht sie nie'},
    'HOME and login': {
        'en': 'HOME and login',
        'de': 'HOME und Anmeldung'},
    'VPN': {
        'en': 'VPN',
        'de': 'VPN'},
    'A VPN profile in front (sandbox-ai vpn): everything leaves through the tunnel, a kill switch blocks the rest, addresses and DNS are checked before the start': {
        'en': 'A VPN profile in front (sandbox-ai vpn): everything leaves through the tunnel, a kill switch blocks the rest, addresses and DNS are checked before the start',
        'de': 'Ein VPN-Profil davor (sandbox-ai vpn): alles geht durch den Tunnel, ein Kill-Switch sperrt den Rest, Adressen und DNS werden vor dem Start geprüft'},
    'A VPN needs the Podman backend.': {
        'en': 'A VPN needs the Podman backend.',
        'de': 'Ein VPN braucht das Podman-Backend.'},
    'A VPN needs network; offline has none.': {
        'en': 'A VPN needs network; offline has none.',
        'de': 'Ein VPN braucht Netz; offline gibt es keines.'},
    'With a VPN the lookups go to its resolvers: no --nameserver.': {
        'en': 'With a VPN the lookups go to its resolvers: no --nameserver.',
        'de': 'Mit einem VPN gehen die Anfragen an seine Resolver: kein --nameserver.'},
    'The check mode has no effect without a VPN profile.': {
        'en': 'The check mode has no effect without a VPN profile.',
        'de': 'Der Prüfmodus wirkt nur mit einem VPN-Profil.'},
    "The administrator's policy requires a VPN.": {
        'en': "The administrator's policy requires a VPN.",
        'de': 'Die Richtlinie des Administrators verlangt ein VPN.'},
    "The administrator's policy allows only these VPN profiles: {list}.": {
        'en': "The administrator's policy allows only these VPN profiles: {list}.",
        'de': 'Die Richtlinie des Administrators erlaubt nur diese VPN-Profile: {list}.'},
    "The administrator's policy requires a VPN: failed checks stop the start.": {
        'en': "The administrator's policy requires a VPN: failed checks stop the start.",
        'de': 'Die Richtlinie des Administrators verlangt ein VPN: fehlgeschlagene Prüfungen stoppen den Start.'},
    'Host ports need the Podman backend with its default network.': {
        'en': 'Host ports need the Podman backend with its default network.',
        'de': 'Host-Ports brauchen das Podman-Backend mit seinem Standardnetzwerk.'},
    'Kits, memory, plugins': {
        'en': 'Kits, memory, plugins',
        'de': 'Kits, Gedächtnis, Plugins'},
    'Locked down (offline)': {
        'en': 'Locked down (offline)',
        'de': 'Abgeschottet (offline)'},
    'MCP server': {
        'en': 'MCP server',
        'de': 'MCP-Server'},
    'Nested containers: the agent is root of a user namespace of its own and runs containers (more of your '
    'host\'s kernel within reach)': {
        'en': 'Nested containers: the agent is root of a user namespace of its own and runs containers (more of '
              'your host\'s kernel within reach)',
        'de': 'Verschachtelte Container: Der Agent ist root eines eigenen User-Namespace und startet Container '
              '(mehr vom Kernel Ihres Hosts in Reichweite)'},
    'Mount': {
        'en': 'Mount',
        'de': 'Einbindung'},
    'No connection proxy: no connection log, pushes checked only by the hooks': {
        'en': 'No connection proxy: no connection log, pushes checked only by the hooks',
        'de': 'Kein Verbindungs-Proxy: kein Verbindungsprotokoll, Pushes nur von den Hooks geprüft'},
    'No workspace: the folder the sandbox is started in becomes /work.': {
        'en': 'No workspace: the folder the sandbox is started in becomes /work.',
        'de': 'Kein Arbeitsordner: der Ordner, in dem die Sandbox gestartet wird, wird /work.'},
    'Not a port: {value}': {
        'en': 'Not a port: {value}',
        'de': 'Kein Port: {value}'},
    'Not an address or network: {value}': {
        'en': 'Not an address or network: {value}',
        'de': 'Keine Adresse und kein Netz: {value}'},
    'Nothing is asked: what the options do not allow is refused': {
        'en': 'Nothing is asked: what the options do not allow is refused',
        'de': 'Es wird nichts gefragt: was die Optionen nicht erlauben, wird abgelehnt'},
    'Offline contradicts the network permissions: {options}.': {
        'en': 'Offline contradicts the network permissions: {options}.',
        'de': 'Offline widerspricht den Netzwerkfreigaben: {options}.'},
    'Offline: no network at all': {
        'en': 'Offline: no network at all',
        'de': 'Offline: überhaupt kein Netzwerk'},
    'Privacy check off: pushes and SSH are not checked': {
        'en': 'Privacy check off: pushes and SSH are not checked',
        'de': 'Datenschutzprüfung aus: Pushes und SSH werden nicht geprüft'},
    'Read-only applies to every workspace (--workspace-ro), not to one.': {
        'en': 'Read-only applies to every workspace (--workspace-ro), not to one.',
        'de': 'Nur-lesbar gilt für jeden Arbeitsordner (--workspace-ro), nicht für einen.'},
    'Real DNS lookups (a way out for small amounts of data)': {
        'en': 'Real DNS lookups (a way out for small amounts of data)',
        'de': 'Echte DNS-Abfragen (ein Weg hinaus für kleine Datenmengen)'},
    'Requests narrowed per host ({count} rules)': {
        'en': 'Requests narrowed per host ({count} rules)',
        'de': 'Anfragen je Host eingeschränkt ({count} Regeln)'},
    'Requests per host (--allow-http) need the connection proxy.': {
        'en': 'Requests per host (--allow-http) need the connection proxy.',
        'de': 'Anfragen je Host (--allow-http) brauchen den Verbindungs-Proxy.'},
    'Requests to {host} are not seen under --no-inspect, so rules for it cannot hold.': {
        'en': 'Requests to {host} are not seen under --no-inspect, so rules for it cannot hold.',
        'de': 'Anfragen an {host} sind unter --no-inspect nicht sichtbar, Regeln dafür können also nicht greifen.'},
    'Session and tmux': {
        'en': 'Session and tmux',
        'de': 'Sitzung und tmux'},
    'TLS not inspected for {host}': {
        'en': 'TLS not inspected for {host}',
        'de': 'TLS für {host} nicht geprüft'},
    "The administrator's policy allows only these backends: {list}.": {
        'en': "The administrator's policy allows only these backends: {list}.",
        'de': 'Die Richtlinie des Administrators erlaubt nur diese Backends: {list}.'},
    "The administrator's policy does not list {host} in allow_hosts.": {
        'en': "The administrator's policy does not list {host} in allow_hosts.",
        'de': 'Die Richtlinie des Administrators führt {host} nicht in allow_hosts.'},
    "The administrator's policy forbids {option}.": {
        'en': "The administrator's policy forbids {option}.",
        'de': 'Die Richtlinie des Administrators verbietet {option}.'},
    "The administrator's policy has a network ceiling: no egress-all.": {
        'en': "The administrator's policy has a network ceiling: no egress-all.",
        'de': 'Die Richtlinie des Administrators hat eine Netzwerkgrenze: kein egress-all.'},
    'The agent runs without its own approval prompts (the sandbox stays in force)': {
        'en': 'The agent runs without its own approval prompts (the sandbox stays in force)',
        'de': 'Der Agent läuft ohne eigene Rückfragen (die Sandbox gilt weiter)'},
    "The host's Wayland socket weakens the isolation": {
        'en': "The host's Wayland socket weakens the isolation",
        'de': 'Der Wayland-Socket des Hosts schwächt die Isolation'},
    'The token proxy needs the connection proxy.': {
        'en': 'The token proxy needs the connection proxy.',
        'de': 'Der Token-Proxy braucht den Verbindungs-Proxy.'},
    'The token proxy takes --git-token-env, --git-token-file or --git-token-secret, not --git-credentials.': {
        'en': 'The token proxy takes --git-token-env, --git-token-file or --git-token-secret, not --git-credentials.',
        'de': 'Der Token-Proxy nimmt --git-token-env, --git-token-file oder --git-token-secret, nicht --git-credentials.'},
    'Which hosts, addresses and ports the agent may reach - everything else is blocked - and which name servers it asks': {
        'en': 'Which hosts, addresses and ports the agent may reach - everything else is blocked - and which name servers it asks',
        'de': 'Welche Hosts, Adressen und Ports der Agent erreichen darf - alles andere ist gesperrt - und welche Namensserver er fragt'},
    'tmux cannot be both required and switched off.': {
        'en': 'tmux cannot be both required and switched off.',
        'de': 'tmux kann nicht zugleich verlangt und abgeschaltet sein.'},
    '{name} is not connected to the agent, so it is not used.': {
        'en': '{name} is not connected to the agent, so it is not used.',
        'de': '{name} ist nicht mit dem Agenten verbunden und wird daher nicht genutzt.'},
    "{value} lies outside the administrator's network ceiling.": {
        'en': "{value} lies outside the administrator's network ceiling.",
        'de': '{value} liegt außerhalb der Netzwerkgrenze des Administrators.'},
    'Definition': {
        'en': 'Definition',
        'de': 'Definition'},
    'Folders': {
        'en': 'Folders',
        'de': 'Ordner'},
    'Hosts': {
        'en': 'Hosts',
        'de': 'Hosts'},
    'none': {
        'en': 'none',
        'de': 'keine'},
    'not defined: add it on the MCP servers page': {
        'en': 'not defined: add it on the MCP servers page',
        'de': 'nicht definiert: auf der Seite MCP-Server hinzufügen'},
    'Add a workspace first: the file is written there.': {
        'en': 'Add a workspace first: the file is written there.',
        'de': 'Fügen Sie zuerst einen Arbeitsordner hinzu: Die Datei wird dort geschrieben.'},
    'Add rule': {
        'en': 'Add rule',
        'de': 'Regel hinzufügen'},
    'Apply…': {
        'en': 'Apply…',
        'de': 'Übernehmen…'},
    'Arrange': {
        'en': 'Arrange',
        'de': 'Anordnen'},
    'Board': {
        'en': 'Board',
        'de': 'Board'},
    'Change {name}': {
        'en': 'Change {name}',
        'de': '{name} ändern'},
    'Connect': {
        'en': 'Connect',
        'de': 'Verbinden'},
    'Drag from here to an input port to connect': {
        'en': 'Drag from here to an input port to connect',
        'de': 'Von hier zu einem Eingang ziehen, um zu verbinden'},
    'Fit': {
        'en': 'Fit',
        'de': 'Zentrieren'},
    'Host folder or file': {
        'en': 'Host folder or file',
        'de': 'Ordner oder Datei des Hosts'},
    'In the sandbox': {
        'en': 'In the sandbox',
        'de': 'In der Sandbox'},
    'Lay the nodes out in columns: files, agent, proxy, network': {
        'en': 'Lay the nodes out in columns: files, agent, proxy, network',
        'de': 'Die Knoten in Spalten anordnen: Dateien, Agent, Proxy, Netzwerk'},
    'Methods': {
        'en': 'Methods',
        'de': 'Methoden'},
    'Mode': {
        'en': 'Mode',
        'de': 'Modus'},
    'Move': {
        'en': 'Move',
        'de': 'Verschieben'},
    'No project folder': {
        'en': 'No project folder',
        'de': 'Kein Projektordner'},
    'Path': {
        'en': 'Path',
        'de': 'Pfad'},
    'Project folder': {
        'en': 'Project folder',
        'de': 'Projektordner'},
    'Property': {
        'en': 'Property',
        'de': 'Eigenschaft'},
    'Redo': {
        'en': 'Redo',
        'de': 'Wiederholen'},
    'Remove rule': {
        'en': 'Remove rule',
        'de': 'Regel entfernen'},
    'Requests per host (--allow-http)': {
        'en': 'Requests per host (--allow-http)',
        'de': 'Anfragen je Host (--allow-http)'},
    'Security score: {score} of 100': {
        'en': 'Security score: {score} of 100',
        'de': 'Sicherheitswert: {score} von 100'},
    'Select and press Delete to disconnect': {
        'en': 'Select and press Delete to disconnect',
        'de': 'Auswählen und Entf drücken, um zu trennen'},
    "The administrator's policy forbids --no-proxy": {
        'en': "The administrator's policy forbids --no-proxy",
        'de': 'Die Richtlinie des Administrators verbietet --no-proxy'},
    "The administrator's policy forbids this": {
        'en': "The administrator's policy forbids this",
        'de': 'Die Richtlinie des Administrators verbietet das'},
    "The administrator's policy forbids {option}": {
        'en': "The administrator's policy forbids {option}",
        'de': 'Die Richtlinie des Administrators verbietet {option}'},
    'The launcher accepts these options.': {
        'en': 'The launcher accepts these options.',
        'de': 'Der Launcher akzeptiert diese Optionen.'},
    'The launcher checks the options…': {
        'en': 'The launcher checks the options…',
        'de': 'Der Launcher prüft die Optionen…'},
    'The launcher refuses: {message}': {
        'en': 'The launcher refuses: {message}',
        'de': 'Der Launcher lehnt ab: {message}'},
    '{path} is a folder of this machine, and the board starts on {host}, where it is not there: choose a folder of {host} as the workspace, or start on this machine.': {
        'en': '{path} is a folder of this machine, and the board starts on {host}, where it is not there: choose a folder of {host} as the workspace, or start on this machine.',
        'de': '{path} ist ein Ordner dieses Rechners, und das Board startet auf {host}, wo es ihn nicht gibt: Wählen Sie einen Ordner von {host} als Arbeitsordner, oder starten Sie auf diesem Rechner.'},
    'This start names no agent (its agent is empty: a project file, a saved board or a start record without one): choose the agent first, for example claude or codex.': {
        'en': 'This start names no agent (its agent is empty: a project file, a saved board or a start record without one): choose the agent first, for example claude or codex.',
        'de': 'Dieser Start nennt keinen Agenten (sein Agent ist leer: eine Projektdatei, ein gespeichertes Board oder ein Start-Eintrag ohne einen): Wählen Sie zuerst den Agenten, zum Beispiel claude oder codex.'},
    '(no agent chosen)': {
        'en': '(no agent chosen)',
        'de': '(kein Agent gewählt)'},
    '{agent} (not an agent of this sandbox-ai)': {
        'en': '{agent} (not an agent of this sandbox-ai)',
        'de': '{agent} (kein Agent dieses sandbox-ai)'},
    'Choose an agent': {
        'en': 'Choose an agent',
        'de': 'Einen Agenten wählen'},
    "the sandbox-ai on {host} is too old to take the project's ruleset (sandbox-ai rules receive, 0.2.53): update it there (sandbox-ai hosts update {host})": {
        'en': "the sandbox-ai on {host} is too old to take the project's ruleset (sandbox-ai rules receive, 0.2.53): update it there (sandbox-ai hosts update {host})",
        'de': 'das sandbox-ai auf {host} ist zu alt, um das Regelwerk des Projekts anzunehmen (sandbox-ai rules receive, 0.2.53): Aktualisieren Sie es dort (sandbox-ai hosts update {host})'},
    "The project's ruleset could not be copied to {host}: {error}": {
        'en': "The project's ruleset could not be copied to {host}: {error}",
        'de': 'Das Regelwerk des Projekts konnte nicht nach {host} kopiert werden: {error}'},
    "Copying the project's ruleset to {host}…": {
        'en': "Copying the project's ruleset to {host}…",
        'de': 'Das Regelwerk des Projekts wird nach {host} kopiert…'},
    "The project's ruleset was copied to {host} ({path}): it holds there as --rules.": {
        'en': "The project's ruleset was copied to {host} ({path}): it holds there as --rules.",
        'de': 'Das Regelwerk des Projekts wurde nach {host} kopiert ({path}): Es gilt dort als --rules.'},
    "The project's ruleset holds there too: it was copied to {host} ({path}).": {
        'en': "The project's ruleset holds there too: it was copied to {host} ({path}).",
        'de': 'Das Regelwerk des Projekts gilt dort auch: Es wurde nach {host} kopiert ({path}).'},
    'Undo': {
        'en': 'Undo',
        'de': 'Rückgängig'},
    'Write .sandbox-ai.json into the first workspace and trust it, after showing it and what changes': {
        'en': 'Write .sandbox-ai.json into the first workspace and trust it, after showing it and what changes',
        'de': '.sandbox-ai.json in den ersten Arbeitsordner schreiben und ihr vertrauen, nachdem sie und die Änderungen gezeigt wurden'},
    'after': {
        'en': 'after',
        'de': 'nachher'},
    'before': {
        'en': 'before',
        'de': 'vorher'},
    'defaults': {
        'en': 'defaults',
        'de': 'Vorgaben'},
    'e.g. --verbose': {
        'en': 'e.g. --verbose',
        'de': 'z. B. --verbose'},
    'every workspace read-only (--workspace-ro)': {
        'en': 'every workspace read-only (--workspace-ro)',
        'de': 'jeder Arbeitsordner nur lesbar (--workspace-ro)'},
    'offline': {
        'en': 'offline',
        'de': 'offline'},
    'on (every connection passes it; off: --no-proxy)': {
        'en': 'on (every connection passes it; off: --no-proxy)',
        'de': 'an (jede Verbindung läuft hindurch; aus: --no-proxy)'},
    'on, TLS inspected': {
        'en': 'on, TLS inspected',
        'de': 'an, TLS geprüft'},
    'on, {count} request rules': {
        'en': 'on, {count} request rules',
        'de': 'an, {count} Anfrageregeln'},
    'passed as --model to the agent': {
        'en': 'passed as --model to the agent',
        'de': 'als --model an den Agenten übergeben'},
    'read-only': {
        'en': 'read-only',
        'de': 'nur lesbar'},
    "the agent's provider only": {
        'en': "the agent's provider only",
        'de': 'nur der Anbieter des Agenten'},
    '{path} has no .sandbox-ai.json yet: Apply writes one.': {
        'en': '{path} has no .sandbox-ai.json yet: Apply writes one.',
        'de': '{path} hat noch keine .sandbox-ai.json: Übernehmen schreibt eine.'},
    '{path} is not trusted yet: the board shows it; Apply trusts what you see after you review it.': {
        'en': '{path} is not trusted yet: the board shows it; Apply trusts what you see after you review it.',
        'de': '{path} ist noch nicht vertrauenswürdig: das Board zeigt sie; Übernehmen vertraut dem Gezeigten nach Ihrer Prüfung.'},
    'Add token': {
        'en': 'Add token',
        'de': 'Token hinzufügen'},
    'CPUs': {
        'en': 'CPUs',
        'de': 'CPUs'},
    'Command line': {
        'en': 'Command line',
        'de': 'Befehlszeile'},
    'Connection proxy and TLS': {
        'en': 'Connection proxy and TLS',
        'de': 'Verbindungs-Proxy und TLS'},
    'Custom (the defaults)': {
        'en': 'Custom (the defaults)',
        'de': 'Eigene (die Vorgaben)'},
    'Devices (/dev/...)': {
        'en': 'Devices (/dev/...)',
        'de': 'Geräte (/dev/...)'},
    'Devices and limits': {
        'en': 'Devices and limits',
        'de': 'Geräte und Hardware-Limits'},
    'Devices weaken the isolation: a service on the host reached through a host port is safer.': {
        'en': 'Devices weaken the isolation: a service on the host reached through a host port is safer.',
        'de': 'Geräte schwächen die Isolation: ein Dienst auf dem Host über einen Host-Port ist sicherer.'},
    'Each token needs a server (https://HOST) and a name, file or token.': {
        'en': 'Each token needs a server (https://HOST) and a name, file or token.',
        'de': 'Jedes Token braucht einen Server (https://HOST) und einen Namen, eine Datei oder ein Token.'},
    'Every connection passes the proxy: TLS is opened with a CA for this run, every request is logged, pushes are checked.': {
        'en': 'Every connection passes the proxy: TLS is opened with a CA for this run, every request is logged, pushes are checked.',
        'de': 'Jede Verbindung läuft durch den Proxy: TLS wird mit einer CA für diesen Lauf geöffnet, jede Anfrage protokolliert, Pushes werden geprüft.'},
    '{domain} and every host below it': {
        'en': '{domain} and every host below it',
        'de': '{domain} und jeder Host darunter'},
    'Domains separated by commas or spaces: each one and every name below it (--allow-domain: the name and *.DOMAIN in one; not for shared hosting such as github.io, nor public suffixes such as co.uk).': {
        'en': 'Domains separated by commas or spaces: each one and every name below it (--allow-domain: the name and *.DOMAIN in one; not for shared hosting such as github.io, nor public suffixes such as co.uk).',
        'de': 'Domains, durch Kommas oder Leerzeichen getrennt: jede samt jedem Namen darunter (--allow-domain: der Name und *.DOMAIN in einem; nicht für geteiltes Hosting wie github.io und nicht für öffentliche Suffixe wie co.uk).'},
    'Domains with every name below (TCP/443)': {
        'en': 'Domains with every name below (TCP/443)',
        'de': 'Domains mit jedem Namen darunter (TCP/443)'},
    'Domains, one or more per line, separated by commas or spaces: each one and every name below it (--allow-domain; not for shared hosting such as github.io, nor public suffixes such as co.uk).': {
        'en': 'Domains, one or more per line, separated by commas or spaces: each one and every name below it (--allow-domain; not for shared hosting such as github.io, nor public suffixes such as co.uk).',
        'de': 'Domains, eine oder mehrere pro Zeile, durch Kommas oder Leerzeichen getrennt: jede samt jedem Namen darunter (--allow-domain; nicht für geteiltes Hosting wie github.io und nicht für öffentliche Suffixe wie co.uk).'},
    'Whole domains (HTTPS)': {
        'en': 'Whole domains (HTTPS)',
        'de': 'Ganze Domains (HTTPS)'},
    'Whole domains': {
        'en': 'Whole domains',
        'de': 'Ganze Domains'},
    'Domains the agent may reach over HTTPS with every name below them, one or more per line, separated by commas or spaces (not github.io or co.uk).': {
        'en': 'Domains the agent may reach over HTTPS with every name below them, one or more per line, separated by commas or spaces (not github.io or co.uk).',
        'de': 'Domains, die der Agent samt jedem Namen darunter über HTTPS erreichen darf, eine oder mehrere pro Zeile, durch Kommas oder Leerzeichen getrennt (nicht github.io oder co.uk).'},
    'Further hosts (HTTPS)': {
        'en': 'Further hosts (HTTPS)',
        'de': 'Weitere Hosts (HTTPS)'},
    'GPU': {
        'en': 'GPU',
        'de': 'GPU'},
    'Git and tokens': {
        'en': 'Git and tokens',
        'de': 'Git und Tokens'},
    'Git server': {
        'en': 'Git server',
        'de': 'Git-Server'},
    'Hosts (or *.domain) whose TLS passes unopened: only their names are logged': {
        'en': 'Hosts (or *.domain) whose TLS passes unopened: only their names are logged',
        'de': 'Hosts (oder *.domain), deren TLS ungeöffnet durchgeht: nur ihre Namen werden protokolliert'},
    'Local MCP servers the agent may use; each runs in its own sandbox with its own network and folders (MCP servers page).': {
        'en': 'Local MCP servers the agent may use; each runs in its own sandbox with its own network and folders (MCP servers page).',
        'de': 'Lokale MCP-Server, die der Agent nutzen darf; jeder läuft in eigener Sandbox mit eigenem Netzwerk und eigenen Ordnern (Seite MCP-Server).'},
    'Name, file or token': {
        'en': 'Name, file or token',
        'de': 'Name, Datei oder Token'},
    'New sandbox for a project': {
        'en': 'New sandbox for a project',
        'de': 'Neue Sandbox für ein Projekt'},
    'No MCP server is defined yet.': {
        'en': 'No MCP server is defined yet.',
        'de': 'Noch kein MCP-Server definiert.'},
    'No change.': {
        'en': 'No change.',
        'de': 'Keine Änderung.'},
    'Ports of services on this host': {
        'en': 'Ports of services on this host',
        'de': 'Ports von Diensten auf diesem Host'},
    'Privacy check of pushes': {
        'en': 'Privacy check of pushes',
        'de': 'Datenschutzprüfung von Pushes'},
    'Profiles': {
        'en': 'Profiles',
        'de': 'Profile'},
    "Push from the sandbox: a typed token is kept in sandbox-ai secrets, never in the project file. The project's own remote is not offered: the agent can rewrite .git/config.": {
        'en': "Push from the sandbox: a typed token is kept in sandbox-ai secrets, never in the project file. The project's own remote is not offered: the agent can rewrite .git/config.",
        'de': 'Aus der Sandbox pushen: ein eingetipptes Token wird in den Geheimnissen von sandbox-ai gespeichert, nie in der Projektdatei. Das eigene Remote des Projekts wird nicht angeboten: der Agent kann .git/config umschreiben.'},
    'Remove token': {
        'en': 'Remove token',
        'de': 'Token entfernen'},
    'Review': {
        'en': 'Review',
        'de': 'Prüfen'},
    'column|Review': {
        'en': 'column|Review',
        'de': 'Prüfung'},
    'Start from': {
        'en': 'Start from',
        'de': 'Ausgangspunkt'},
    'Hosts whose TLS is not opened': {
        'en': 'Hosts whose TLS is not opened',
        'de': 'Hosts, deren TLS nicht geöffnet wird'},
    'The folder the agent works in (/work in the sandbox); the project file is written there.': {
        'en': 'The folder the agent works in (/work in the sandbox); the project file is written there.',
        'de': 'Der Ordner, in dem der Agent arbeitet (/work in der Sandbox); die Projektdatei wird dort geschrieben.'},
    'The project file and what changes': {
        'en': 'The project file and what changes',
        'de': 'Die Projektdatei und was sich ändert'},
    'The project file there cannot be read: {error}': {
        'en': 'The project file there cannot be read: {error}',
        'de': 'Die Projektdatei dort ist nicht lesbar: {error}'},
    "The project's current configuration": {
        'en': "The project's current configuration",
        'de': 'Die aktuelle Konfiguration des Projekts'},
    'The token was not kept: {error}': {
        'en': 'The token was not kept: {error}',
        'de': 'Das Token wurde nicht gespeichert: {error}'},
    'Token from': {
        'en': 'Token from',
        'de': 'Token aus'},
    'What will be written and started. Finish writes the project file, trusts exactly it and opens the board.': {
        'en': 'What will be written and started. Finish writes the project file, trusts exactly it and opens the board.',
        'de': 'Was geschrieben und gestartet wird. Fertigstellen schreibt die Projektdatei, vertraut genau ihr und öffnet das Board.'},
    "Where the agent's connections may go (its provider is always allowed unless switched off).": {
        'en': "Where the agent's connections may go (its provider is always allowed unless switched off).",
        'de': 'Wohin die Verbindungen des Agenten dürfen (sein Anbieter ist immer erlaubt, außer abgeschaltet).'},
    'Which coding agent runs in the sandbox.': {
        'en': 'Which coding agent runs in the sandbox.',
        'de': 'Welcher Coding-Agent in der Sandbox läuft.'},
    'Wizard': {
        'en': 'Wizard',
        'de': 'Wizard'},
    'Wizard…': {
        'en': 'Wizard…',
        'de': 'Assistent…'},
    'ask before anything else (approvals)': {
        'en': 'ask before anything else (approvals)',
        'de': 'bei allem anderen nachfragen (Freigaben)'},
    'commit as my global user.name and user.email (--git-identity)': {
        'en': 'commit as my global user.name and user.email (--git-identity)',
        'de': 'mit meinem globalen user.name und user.email committen (--git-identity)'},
    'connection proxy on': {
        'en': 'connection proxy on',
        'de': 'Verbindungs-Proxy an'},
    'half of the CPUs': {
        'en': 'half of the CPUs',
        'de': 'die Hälfte der CPUs'},
    'host variable': {
        'en': 'host variable',
        'de': 'Host-Variable'},
    "keep the tokens out of the sandbox: the connection proxy adds them to Git's requests (--token-proxy)": {
        'en': "keep the tokens out of the sandbox: the connection proxy adds them to Git's requests (--token-proxy)",
        'de': 'die Tokens aus der Sandbox heraushalten: der Verbindungs-Proxy fügt sie Gits Anfragen hinzu (--token-proxy)'},
    'stored secret': {
        'en': 'stored secret',
        'de': 'gespeichertes Geheimnis'},
    'default model': {
        'en': 'default model',
        'de': 'Standardmodell'},
    'default effort': {
        'en': 'default effort',
        'de': 'Standard-Effort'},
    'effort {level}': {
        'en': 'effort {level}',
        'de': 'Effort {level}'},
    "the agent's default": {
        'en': "the agent's default",
        'de': 'die Vorgabe des Agenten'},
    'token file': {
        'en': 'token file',
        'de': 'Token-Datei'},
    'typed here (kept as a secret)': {
        'en': 'typed here (kept as a secret)',
        'de': 'hier eingetippt (als Geheimnis gespeichert)'},
    "without the agent's own approval prompts (-D; the sandbox stays in force)": {
        'en': "without the agent's own approval prompts (-D; the sandbox stays in force)",
        'de': 'ohne die eigenen Rückfragen des Agenten (-D; die Sandbox gilt weiter)'},
    'Add device': {
        'en': 'Add device',
        'de': 'Gerät hinzufügen'},
    'Add devices to the node first.': {
        'en': 'Add devices to the node first.',
        'de': 'Tragen Sie zuerst Geräte am Knoten ein.'},
    'Add device…': {
        'en': 'Add device…',
        'de': 'Gerät hinzufügen…'},
    'Add these devices to {run} now': {
        'en': 'Add these devices to {run} now',
        'de': 'Diese Geräte jetzt {run} geben'},
    'Added during the run: {list}': {
        'en': 'Added during the run: {list}',
        'de': 'Während des Laufs hinzugefügt: {list}'},
    'Apply these limits to {run} now': {
        'en': 'Apply these limits to {run} now',
        'de': 'Diese Hardware-Limits jetzt für {run} setzen'},
    'CPUs (e.g. 2 or 1.5)': {
        'en': 'CPUs (e.g. 2 or 1.5)',
        'de': 'CPUs (z. B. 2 oder 1.5)'},
    'Change memory, CPUs and processes of the selected sandbox': {
        'en': 'Change memory, CPUs and processes of the selected sandbox',
        'de': 'Speicher, CPUs und Prozesse der gewählten Sandbox ändern'},
    'Device': {
        'en': 'Device',
        'de': 'Gerät'},
    'Devices weaken the isolation: a service on the host reached through a host port is safer. Refused devices are greyed out.': {
        'en': 'Devices weaken the isolation: a service on the host reached through a host port is safer. Refused devices are greyed out.',
        'de': 'Geräte schwächen die Isolation: ein Dienst auf dem Host über einen Host-Port ist sicherer. Abgelehnte Geräte sind ausgegraut.'},
    'For the rest of the run; empty: unchanged, none: no limit.': {
        'en': 'For the rest of the run; empty: unchanged, none: no limit.',
        'de': 'Für den Rest des Laufs; leer: unverändert, none: kein Limit.'},
    'Give {list} to {run} until it ends? Devices weaken the isolation.': {
        'en': 'Give {list} to {run} until it ends? Devices weaken the isolation.',
        'de': '{list} an {run} geben, bis sie endet? Geräte schwächen die Isolation.'},
    'Give {path} to {run} until it ends? Devices weaken the isolation.': {
        'en': 'Give {path} to {run} until it ends? Devices weaken the isolation.',
        'de': '{path} an {run} geben, bis sie endet? Geräte schwächen die Isolation.'},
    'Hand a host device to the selected sandbox until it ends': {
        'en': 'Hand a host device to the selected sandbox until it ends',
        'de': 'Der gewählten Sandbox ein Gerät des Hosts geben, bis sie endet'},
    'Limits of {run}': {
        'en': 'Limits of {run}',
        'de': 'Hardware-Limits von {run}'},
    'Limits…': {
        'en': 'Limits…',
        'de': 'Hardware-Limits…'},
    'Live, until the sandbox ends: {run} runs this project now.': {
        'en': 'Live, until the sandbox ends: {run} runs this project now.',
        'de': 'Live, bis die Sandbox endet: {run} führt dieses Projekt gerade aus.'},
    'Memory (e.g. 8g)': {
        'en': 'Memory (e.g. 8g)',
        'de': 'Speicher (z. B. 8g)'},
    'No device was added to {run} during its run (devices given at the start stay).': {
        'en': 'No device was added to {run} during its run (devices given at the start stay).',
        'de': '{run} wurde während des Laufs kein Gerät hinzugefügt (beim Start gegebene Geräte bleiben).'},
    'Not added': {
        'en': 'Not added',
        'de': 'Nicht hinzugefügt'},
    'Remove device': {
        'en': 'Remove device',
        'de': 'Gerät entfernen'},
    'Set a limit on the node first.': {
        'en': 'Set a limit on the node first.',
        'de': 'Setzen Sie zuerst ein Limit am Knoten.'},
    'Take back a device added during the run': {
        'en': 'Take back a device added during the run',
        'de': 'Ein während des Laufs hinzugefügtes Gerät zurücknehmen'},
    'This sandbox-ai version cannot change devices during a run.': {
        'en': 'This sandbox-ai version cannot change devices during a run.',
        'de': 'Diese sandbox-ai-Version kann Geräte während eines Laufs nicht ändern.'},
    'sandbox-ai refuses it: {why}': {
        'en': 'sandbox-ai refuses it: {why}',
        'de': 'sandbox-ai lehnt es ab: {why}'},
    'A new language applies when the app is started again.': {
        'en': 'A new language applies when the app is started again.',
        'de': 'Eine neue Sprache gilt ab dem nächsten Start der App.'},
    'Administrator policy': {
        'en': 'Administrator policy',
        'de': 'Richtlinie des Administrators'},
    'All settings…': {
        'en': 'All settings…',
        'de': 'Alle Einstellungen…'},
    'Appearance': {
        'en': 'Appearance',
        'de': 'Darstellung'},
    'Backends': {
        'en': 'Backends',
        'de': 'Backends'},
    'Board grid (0: no snapping)': {
        'en': 'Board grid (0: no snapping)',
        'de': 'Raster des Boards (0: kein Einrasten)'},
    'Connection log (milliseconds)': {
        'en': 'Connection log (milliseconds)',
        'de': 'Verbindungsprotokoll (Millisekunden)'},
    'Show short notices (toasts)': {
        'en': 'Show short notices (toasts)',
        'de': 'Kurze Hinweise anzeigen'},
    'A short notice near the bottom of the window says for a moment that something is done (written, trusted, removed…) and goes by itself; no OK to click. Off: none is shown, the status bar and the log still have each.': {
        'en': 'A short notice near the bottom of the window says for a moment that something is done (written, trusted, removed…) and goes by itself; no OK to click. Off: none is shown, the status bar and the log still have each.',
        'de': 'Ein kurzer Hinweis unten im Fenster sagt für einen Moment, dass etwas erledigt ist (geschrieben, vertraut, entfernt…), und verschwindet von selbst; kein OK zum Klicken. Aus: keiner wird gezeigt, Statusleiste und Protokoll haben jeden trotzdem.'},
    'Show notifications (popups)': {
        'en': 'Show notifications (popups)',
        'de': 'Benachrichtigungen anzeigen (Popups)'},
    'Off (the default): nothing pops up. Questions wait on the Approvals page, the number of open ones is shown in the navigation and the tray, and every notification is written to the log (the log window).': {
        'en': 'Off (the default): nothing pops up. Questions wait on the Approvals page, the number of open ones is shown in the navigation and the tray, and every notification is written to the log (the log window).',
        'de': 'Aus (Standard): nichts erscheint als Popup. Fragen warten auf der Seite Freigaben, die Zahl der offenen steht in der Navigation und im Infobereich, und jede Benachrichtigung wird ins Protokoll geschrieben (das Protokollfenster).'},
    'all (questions, safeguards, limits, alarms)': {
        'en': 'all (questions, safeguards, limits, alarms)',
        'de': 'alle (Fragen, Schutzmaßnahmen, Limits, Alarme)'},
    "only a canary's alarm": {
        'en': "only a canary's alarm",
        'de': 'nur der Alarm eines Canary'},
    'Desktop notifications of the sandboxes': {
        'en': 'Desktop notifications of the sandboxes',
        'de': 'Desktop-Benachrichtigungen der Sandboxen'},
    "While this app runs, the sandboxes show none of their own (only a canary's alarm): the app has them. This says what they show when it does not run, for every start (desktop_notifications in {path}).": {
        'en': "While this app runs, the sandboxes show none of their own (only a canary's alarm): the app has them. This says what they show when it does not run, for every start (desktop_notifications in {path}).",
        'de': 'Solange diese App läuft, zeigen die Sandboxen keine eigenen (nur den Alarm eines Canary): Die App hat sie. Dies legt fest, was sie zeigen, wenn sie nicht läuft, für jeden Start (desktop_notifications in {path}).'},
    'Notifications': {
        'en': 'Notifications',
        'de': 'Benachrichtigungen'},
    'Desktop notification for each new question': {
        'en': 'Desktop notification for each new question',
        'de': 'Desktop-Benachrichtigung für jede neue Frage'},
    'Empty: the sandbox-ai command, or $SANDBOX_AI_HOME when it is set (it wins). Applies at the next start; a folder a sandbox can write is refused then.': {
        'en': 'Empty: the sandbox-ai command, or $SANDBOX_AI_HOME when it is set (it wins). Applies at the next start; a folder a sandbox can write is refused then.',
        'de': 'Leer: der Befehl sandbox-ai, oder $SANDBOX_AI_HOME, wenn gesetzt (hat Vorrang). Gilt ab dem nächsten Start; ein Ordner, den eine Sandbox beschreiben kann, wird dann abgelehnt.'},
    'Forbidden': {
        'en': 'Forbidden',
        'de': 'Verboten'},
    'Forbidden: {list}; widest answer: {scope}.': {
        'en': 'Forbidden: {list}; widest answer: {scope}.',
        'de': 'Verboten: {list}; weiteste Antwort: {scope}.'},
    'In use': {
        'en': 'In use',
        'de': 'In Verwendung'},
    'Every start fails on this: {problem}': {
        'en': 'Every start fails on this: {problem}',
        'de': 'Daran scheitert jeder Start: {problem}'},
    'Named hosts allowed': {
        'en': 'Named hosts allowed',
        'de': 'Erlaubte Hostnamen'},
    'Network ceiling': {
        'en': 'Network ceiling',
        'de': 'Netzwerkgrenze'},
    'New projects': {
        'en': 'New projects',
        'de': 'Neue Projekte'},
    'No administrator policy on this machine.': {
        'en': 'No administrator policy on this machine.',
        'de': 'Keine Richtlinie des Administrators auf diesem Rechner.'},
    'Notifications stay (seconds)': {
        'en': 'Notifications stay (seconds)',
        'de': 'Benachrichtigungen bleiben (Sekunden)'},
    'Only root can change it. What it forbids is greyed out in the app.': {
        'en': 'Only root can change it. What it forbids is greyed out in the app.',
        'de': 'Nur root kann sie ändern. Was sie verbietet, ist in der App ausgegraut.'},
    'Open questions (milliseconds)': {
        'en': 'Open questions (milliseconds)',
        'de': 'Offene Fragen (Millisekunden)'},
    'Polling': {
        'en': 'Polling',
        'de': 'Abfragen'},
    'Running sandboxes (milliseconds)': {
        'en': 'Running sandboxes (milliseconds)',
        'de': 'Laufende Sandboxen (Millisekunden)'},
    'Settings': {
        'en': 'Settings',
        'de': 'Einstellungen'},
    'Show…': {
        'en': 'Show…',
        'de': 'Anzeigen…'},
    "The administrator's policy stops every start: {problem}": {
        'en': "The administrator's policy stops every start: {problem}",
        'de': 'Die Richtlinie des Administrators verhindert jeden Start: {problem}'},
    'There is no administrator policy on this machine.': {
        'en': 'There is no administrator policy on this machine.',
        'de': 'Auf diesem Rechner gibt es keine Richtlinie des Administrators.'},
    'Use the checkout at': {
        'en': 'Use the checkout at',
        'de': 'Den Checkout verwenden unter'},
    # -- Kits & plugins: the plugin store at the top, each list's actions above it, installs in the background --
    'Read the kits and the marketplaces again': {
        'en': 'Read the kits and the marketplaces again',
        'de': 'Die Kits und die Marktplätze neu lesen'},
    'Plugin store (every Claude sandbox)': {
        'en': 'Plugin store (every Claude sandbox)',
        'de': 'Plugin-Speicher (jede Claude-Sandbox)'},
    "Install the kits' plugins": {
        'en': "Install the kits' plugins",
        'de': 'Plugins der Kits installieren'},
    'sandbox-ai plugins claude, in the background: downloads every plugin the kits declare into the plugin store, which every Claude sandbox reads (with --kit for the built-in kits this project uses). It needs no running sandbox; what it writes goes to the log window.': {
        'en': 'sandbox-ai plugins claude, in the background: downloads every plugin the kits declare into the plugin store, which every Claude sandbox reads (with --kit for the built-in kits this project uses). It needs no running sandbox; what it writes goes to the log window.',
        'de': 'sandbox-ai plugins claude, im Hintergrund: lädt jedes Plugin, das die Kits angeben, in den Plugin-Speicher, den jede Claude-Sandbox liest (mit --kit für die eingebauten Kits, die dieses Projekt nutzt). Es braucht keine laufende Sandbox; was es schreibt, steht im Protokollfenster.'},
    'Update installed plugins': {
        'en': 'Update installed plugins',
        'de': 'Installierte Plugins aktualisieren'},
    'Fetch the marketplaces and the installed plugins again, in the background (sandbox-ai plugins claude --update)': {
        'en': 'Fetch the marketplaces and the installed plugins again, in the background (sandbox-ai plugins claude --update)',
        'de': 'Die Marktplätze und die installierten Plugins neu holen, im Hintergrund (sandbox-ai plugins claude --update)'},
    'Show what is installed': {
        'en': 'Show what is installed',
        'de': 'Zeigen, was installiert ist'},
    'Adding a plugin to a kit only declares it; installing downloads what the kits declare into this store. A sandbox enables a plugin when a kit of its start declares it and it is installed.': {
        'en': 'Adding a plugin to a kit only declares it; installing downloads what the kits declare into this store. A sandbox enables a plugin when a kit of its start declares it and it is installed.',
        'de': 'Ein Plugin zu einem Kit hinzufügen gibt es nur an; Installieren lädt, was die Kits angeben, in diesen Speicher. Eine Sandbox schaltet ein Plugin ein, wenn ein Kit ihres Starts es angibt und es installiert ist.'},
    'Put a skill, a plugin, a marketplace or a hook into the selected kit (a kit of yours; else you choose or create one first)': {
        'en': 'Put a skill, a plugin, a marketplace or a hook into the selected kit (a kit of yours; else you choose or create one first)',
        'de': 'Einen Skill, ein Plugin, einen Marktplatz oder einen Hook in das gewählte Kit legen (ein eigenes; sonst wählen oder erstellen Sie zuerst eines)'},
    'Skill from a folder…': {
        'en': 'Skill from a folder…',
        'de': 'Skill aus einem Ordner…'},
    'Copy a skill folder (with its SKILL.md) into the kit (sandbox-ai kits add-skill)': {
        'en': 'Copy a skill folder (with its SKILL.md) into the kit (sandbox-ai kits add-skill)',
        'de': 'Einen Skill-Ordner (mit seiner SKILL.md) ins Kit kopieren (sandbox-ai kits add-skill)'},
    "Make a skill from sandbox-ai's template, to edit (sandbox-ai kits new-skill)": {
        'en': "Make a skill from sandbox-ai's template, to edit (sandbox-ai kits new-skill)",
        'de': 'Einen Skill aus der Vorlage von sandbox-ai anlegen, zum Bearbeiten (sandbox-ai kits new-skill)'},
    'Plugin by its name…': {
        'en': 'Plugin by its name…',
        'de': 'Plugin über seinen Namen…'},
    "sandbox-ai kits add-plugin NAME@MARKETPLACE: the kit declares the plugin, its sandboxes enable it. Nothing is downloaded: Install the kits' plugins does that. To pick one from a list: the Marketplaces tab.": {
        'en': "sandbox-ai kits add-plugin NAME@MARKETPLACE: the kit declares the plugin, its sandboxes enable it. Nothing is downloaded: Install the kits' plugins does that. To pick one from a list: the Marketplaces tab.",
        'de': 'sandbox-ai kits add-plugin NAME@MARKETPLACE: Das Kit gibt das Plugin an, seine Sandboxen schalten es ein. Nichts wird geladen: Das macht Plugins der Kits installieren. Eines aus einer Liste wählen: der Reiter Marktplätze.'},
    'Marketplace…': {
        'en': 'Marketplace…',
        'de': 'Marktplatz…'},
    "Add where the kit's plugins come from: GitHub OWNER/REPO or a Git URL (sandbox-ai kits add-marketplace)": {
        'en': "Add where the kit's plugins come from: GitHub OWNER/REPO or a Git URL (sandbox-ai kits add-marketplace)",
        'de': 'Hinzufügen, woher die Plugins des Kits kommen: GitHub OWNER/REPO oder eine Git-URL (sandbox-ai kits add-marketplace)'},
    'Hook…': {
        'en': 'Hook…',
        'de': 'Hook…'},
    "Take the hooks' approval back": {
        'en': "Take the hooks' approval back",
        'de': 'Freigabe der Hooks zurücknehmen'},
    'Add a marketplace by its source…': {
        'en': 'Add a marketplace by its source…',
        'de': 'Marktplatz über seine Quelle hinzufügen…'},
    'Add a marketplace not listed here, from GitHub (OWNER/REPO) or a Git server (https://…) (sandbox-ai kits add-marketplace)': {
        'en': 'Add a marketplace not listed here, from GitHub (OWNER/REPO) or a Git server (https://…) (sandbox-ai kits add-marketplace)',
        'de': 'Einen hier nicht aufgeführten Marktplatz hinzufügen, von GitHub (OWNER/REPO) oder einem Git-Server (https://…) (sandbox-ai kits add-marketplace)'},
    'Remove the marketplace from the kit…': {
        'en': 'Remove the marketplace from the kit…',
        'de': 'Den Marktplatz aus dem Kit entfernen…'},
    "sandbox-ai kits add-plugin: every later start with the kit enables it; Install the kits' plugins downloads it": {
        'en': "sandbox-ai kits add-plugin: every later start with the kit enables it; Install the kits' plugins downloads it",
        'de': 'sandbox-ai kits add-plugin: Jeder spätere Start mit dem Kit schaltet es ein; Plugins der Kits installieren lädt es'},
    "Fetching the plugin lists of the kits' marketplaces (nothing is installed)…": {
        'en': "Fetching the plugin lists of the kits' marketplaces (nothing is installed)…",
        'de': 'Die Plugin-Listen der Marktplätze der Kits werden geholt (nichts wird installiert)…'},
    'Plugin lists fetched': {
        'en': 'Plugin lists fetched',
        'de': 'Plugin-Listen geholt'},
    'Plugin lists not fetched': {
        'en': 'Plugin lists not fetched',
        'de': 'Plugin-Listen nicht geholt'},
    "sandbox-ai plugins claude --marketplaces-only, in the background: fetches the kits' marketplaces (their plugin lists) in the plugin store's sandbox, which reaches only their hosts. It installs nothing; the lists are read again afterwards.": {
        'en': "sandbox-ai plugins claude --marketplaces-only, in the background: fetches the kits' marketplaces (their plugin lists) in the plugin store's sandbox, which reaches only their hosts. It installs nothing; the lists are read again afterwards.",
        'de': 'sandbox-ai plugins claude --marketplaces-only, im Hintergrund: holt die Marktplätze der Kits (ihre Plugin-Listen) in der Sandbox des Plugin-Speichers, die nur deren Hosts erreicht. Es installiert nichts; die Listen werden danach neu gelesen.'},
    'The plugin lists are fetched in the background (nothing is installed).': {
        'en': 'The plugin lists are fetched in the background (nothing is installed).',
        'de': 'Die Plugin-Listen werden im Hintergrund geholt (nichts wird installiert).'},
    'Updating the installed plugins…': {
        'en': 'Updating the installed plugins…',
        'de': 'Die installierten Plugins werden aktualisiert…'},
    "Installing the kits' plugins into the plugin store…": {
        'en': "Installing the kits' plugins into the plugin store…",
        'de': 'Die Plugins der Kits werden in den Plugin-Speicher installiert…'},
    'Plugins updated': {
        'en': 'Plugins updated',
        'de': 'Plugins aktualisiert'},
    'Plugins installed': {
        'en': 'Plugins installed',
        'de': 'Plugins installiert'},
    'Plugins not updated': {
        'en': 'Plugins not updated',
        'de': 'Plugins nicht aktualisiert'},
    'Plugins not installed': {
        'en': 'Plugins not installed',
        'de': 'Plugins nicht installiert'},
    '{title}: cancelled.': {
        'en': '{title}: cancelled.',
        'de': '{title}: abgebrochen.'},
    # -- answers from a question's notification: one answer settles it everywhere --
    'Widest answer': {
        'en': 'Widest answer',
        'de': 'Weiteste Antwort'},
    'nothing': {
        'en': 'nothing',
        'de': 'nichts'},
    ' (SSH into the host)': {
        'en': ' (SSH into the host)',
        'de': ' (SSH auf den Host)'},
    'A Podman network of its own: {name}': {
        'en': 'A Podman network of its own: {name}',
        'de': 'Ein eigenes Podman-Netzwerk: {name}'},
    'Agent program {path}{why}': {
        'en': 'Agent program {path}{why}',
        'de': 'Programm des Agenten {path}{why}'},
    'Another Podman service: {url}': {
        'en': 'Another Podman service: {url}',
        'de': 'Ein anderer Podman-Dienst: {url}'},
    'Codex login imported from {path}': {
        'en': 'Codex login imported from {path}',
        'de': 'Codex-Anmeldung importiert aus {path}'},
    'Every host matching {host}': {
        'en': 'Every host matching {host}',
        'de': 'Jeder Host, der zu {host} passt'},
    'Every login in {path} is visible to the agent': {
        'en': 'Every login in {path} is visible to the agent',
        'de': 'Jede Anmeldung in {path} ist für den Agenten sichtbar'},
    'Every port and protocol to {value}: {why}': {
        'en': 'Every port and protocol to {value}: {why}',
        'de': 'Jeder Port und jedes Protokoll zu {value}: {why}'},
    'File copied into HOME: {path}': {
        'en': 'File copied into HOME: {path}',
        'de': 'Ins HOME kopierte Datei: {path}'},
    'GPU devices ({kind})': {
        'en': 'GPU devices ({kind})',
        'de': 'GPU-Geräte ({kind})'},
    'Git token visible to the agent: {server} (the token proxy keeps it out)': {
        'en': 'Git token visible to the agent: {server} (the token proxy keeps it out)',
        'de': 'Git-Token für den Agenten sichtbar: {server} (der Token-Proxy hält es fern)'},
    'HOME kept in': {
        'en': 'HOME kept in',
        'de': 'HOME behalten in'},
    'Host device {path}': {
        'en': 'Host device {path}',
        'de': 'Gerät des Hosts {path}'},
    'Host variable {name}': {
        'en': 'Host variable {name}',
        'de': 'Host-Variable {name}'},
    'Host variable {name} (looks like a secret)': {
        'en': 'Host variable {name} (looks like a secret)',
        'de': 'Host-Variable {name} (sieht nach einem Geheimnis aus)'},
    'Image {image}: everything in the sandbox comes from it': {
        'en': 'Image {image}: everything in the sandbox comes from it',
        'de': 'Image {image}: alles in der Sandbox stammt daraus'},
    'Kit copied into HOME from {path} (its files run inside)': {
        'en': 'Kit copied into HOME from {path} (its files run inside)',
        'de': 'Kit aus {path} ins HOME kopiert (seine Dateien laufen darin)'},
    'Login file {path}': {
        'en': 'Login file {path}',
        'de': 'Anmeldedatei {path}'},
    'MCP server {name}': {
        'en': 'MCP server {name}',
        'de': 'MCP-Server {name}'},
    "Port {port} on this host's loopback{ssh}": {
        'en': "Port {port} on this host's loopback{ssh}",
        'de': 'Port {port} auf dem Loopback dieses Hosts{ssh}'},
    'Preset {name} (HTTPS)': {
        'en': 'Preset {name} (HTTPS)',
        'de': 'Vorlage {name} (HTTPS)'},
    'Runtime folder {path} (read-only, runs inside)': {
        'en': 'Runtime folder {path} (read-only, runs inside)',
        'de': 'Laufzeitordner {path} (nur lesbar, läuft darin)'},
    'Secret {name} as a variable': {
        'en': 'Secret {name} as a variable',
        'de': 'Geheimnis {name} als Variable'},
    'TCP {target}: {why}': {
        'en': 'TCP {target}: {why}',
        'de': 'TCP {target}: {why}'},
    'The OpenAI and Anthropic APIs (any account: a way out for data)': {
        'en': 'The OpenAI and Anthropic APIs (any account: a way out for data)',
        'de': 'Die APIs von OpenAI und Anthropic (jedes Konto: ein Weg hinaus für Daten)'},
    "The agent's login is copied in": {
        'en': "The agent's login is copied in",
        'de': 'Die Anmeldung des Agenten wird hineinkopiert'},
    "The agent's own provider": {
        'en': "The agent's own provider",
        'de': 'Der eigene Anbieter des Agenten'},
    'Token proxy ready: tokens you add stay out of the sandbox': {
        'en': 'Token proxy ready: tokens you add stay out of the sandbox',
        'de': 'Token-Proxy bereit: hinzugefügte Tokens bleiben außerhalb der Sandbox'},
    'Unknown agent {agent}: this sandbox-ai has {list}.': {
        'en': 'Unknown agent {agent}: this sandbox-ai has {list}.',
        'de': 'Unbekannter Agent {agent}: dieses sandbox-ai hat {list}.'},
    'VNC socket in {path}: whoever reaches it sees and controls the display': {
        'en': 'VNC socket in {path}: whoever reaches it sees and controls the display',
        'de': 'VNC-Socket in {path}: wer ihn erreicht, sieht und steuert den Bildschirm'},
    'a folder every user can write': {
        'en': 'a folder every user can write',
        'de': 'ein Ordner, den jeder Benutzer beschreiben kann'},
    'a large part of the internet': {
        'en': 'a large part of the internet',
        'de': 'ein großer Teil des Internets'},
    'a path that cannot be resolved': {
        'en': 'a path that cannot be resolved',
        'de': 'ein Pfad, der sich nicht auflösen lässt'},
    'a public address': {
        'en': 'a public address',
        'de': 'eine öffentliche Adresse'},
    'a system folder': {
        'en': 'a system folder',
        'de': 'ein Systemordner'},
    'an internal network (LAN, VPN, containers)': {
        'en': 'an internal network (LAN, VPN, containers)',
        'de': 'ein internes Netz (LAN, VPN, Container)'},
    'contains {path} (settings, keys or programs of the host)': {
        'en': 'contains {path} (settings, keys or programs of the host)',
        'de': 'enthält {path} (Einstellungen, Schlüssel oder Programme des Hosts)'},
    'every destination': {
        'en': 'every destination',
        'de': 'jedes Ziel'},
    'holds {name}: keys or settings': {
        'en': 'holds {name}: keys or settings',
        'de': 'enthält {name}: Schlüssel oder Einstellungen'},
    'not an address': {
        'en': 'not an address',
        'de': 'keine Adresse'},
    'settings, keys or programs of the host ({path})': {
        'en': 'settings, keys or programs of the host ({path})',
        'de': 'Einstellungen, Schlüssel oder Programme des Hosts ({path})'},
    'the whole file system': {
        'en': 'the whole file system',
        'de': 'das ganze Dateisystem'},
    "this host's loopback": {
        'en': "this host's loopback",
        'de': 'das Loopback dieses Hosts'},
    'your HOME: keys, shell start files, every other project': {
        'en': 'your HOME: keys, shell start files, every other project',
        'de': 'Ihr HOME: Schlüssel, Startdateien der Shell, jedes andere Projekt'},
    '{host} (HTTPS)': {
        'en': '{host} (HTTPS)',
        'de': '{host} (HTTPS)'},
    '{how} reaches the network: {hosts}': {
        'en': '{how} reaches the network: {hosts}',
        'de': '{how} erreicht das Netzwerk: {hosts}'},
    '{how} runs {command} in a sandbox of its own': {
        'en': '{how} runs {command} in a sandbox of its own',
        'de': '{how} führt {command} in einer eigenen Sandbox aus'},
    '{how}: {path} ({mode})': {
        'en': '{how}: {path} ({mode})',
        'de': '{how}: {path} ({mode})'},
    "Make a variant of an agent's image with its own extension (sandbox-ai images new)": {
        'en': "Make a variant of an agent's image with its own extension (sandbox-ai images new)",
        'de': 'Eine Variante des Images eines Agenten mit eigener Erweiterung anlegen (sandbox-ai images new)'},
    'Add a file to the image': {
        'en': 'Add a file to the image',
        'de': 'Eine Datei ins Image aufnehmen'},
    'Add file…': {
        'en': 'Add file…',
        'de': 'Datei hinzufügen…'},
    'Add it to the list (saved with Save)': {
        'en': 'Add it to the list (saved with Save)',
        'de': 'Zur Liste hinzufügen (gespeichert mit Speichern)'},
    'Read the images from Podman again': {
        'en': 'Read the images from Podman again',
        'de': 'Die Images erneut von Podman lesen'},
    'Build': {
        'en': 'Build',
        'de': 'Bauen'},
    'Build in a terminal window': {
        'en': 'Build in a terminal window',
        'de': 'In einem Terminalfenster bauen'},
    'Build in the app or in a window, only the extension layer, or every image': {
        'en': 'Build in the app or in a window, only the extension layer, or every image',
        'de': 'Im Terminal der App oder in einem Fenster bauen, nur die Erweiterungsschicht oder alle Images'},
    "Build in the app's terminal": {
        'en': "Build in the app's terminal",
        'de': 'Im Terminal der App bauen'},
    'Build only the extension layer': {
        'en': 'Build only the extension layer',
        'de': 'Nur die Erweiterungsschicht bauen'},
    'Cannot read the extension: {error}': {
        'en': 'Cannot read the extension: {error}',
        'de': 'Die Erweiterung lässt sich nicht lesen: {error}'},
    'Containerfile fragment': {
        'en': 'Containerfile fragment',
        'de': 'Containerfile-Fragment'},
    'Copy a host file into the extension (from a folder no sandbox can write)': {
        'en': 'Copy a host file into the extension (from a folder no sandbox can write)',
        'de': 'Eine Datei des Hosts in die Erweiterung kopieren (aus einem Ordner, den keine Sandbox beschreiben kann)'},
    'Create': {
        'en': 'Create',
        'de': 'Anlegen'},
    'Creating the variant {name}…': {
        'en': 'Creating the variant {name}…',
        'de': 'Die Variante {name} wird angelegt…'},
    'Debian package, e.g. build-essential or jq=1.6-2.1': {
        'en': 'Debian package, e.g. build-essential or jq=1.6-2.1',
        'de': 'Debian-Paket, z. B. build-essential oder jq=1.6-2.1'},
    'Debian packages': {
        'en': 'Debian packages',
        'de': 'Debian-Pakete'},
    'Delete the variant {name} and its image {image}? Projects that start it with --image-variant stop working.': {
        'en': 'Delete the variant {name} and its image {image}? Projects that start it with --image-variant stop working.',
        'de': 'Die Variante {name} und ihr Image {image} löschen? Projekte, die sie mit --image-variant starten, funktionieren dann nicht mehr.'},
    'Delete variant': {
        'en': 'Delete variant',
        'de': 'Variante löschen'},
    'Delete variant…': {
        'en': 'Delete variant…',
        'de': 'Variante löschen…'},
    'Deleting the variant {name}…': {
        'en': 'Deleting the variant {name}…',
        'de': 'Die Variante {name} wird gelöscht…'},
    'Discard': {
        'en': 'Discard',
        'de': 'Verwerfen'},
    'Discard the changes to the extension of {name}?': {
        'en': 'Discard the changes to the extension of {name}?',
        'de': 'Die Änderungen an der Erweiterung von {name} verwerfen?'},
    'Drop the changes not saved yet': {
        'en': 'Drop the changes not saved yet',
        'de': 'Die noch nicht gespeicherten Änderungen verwerfen'},
    'Extension': {
        'en': 'Extension',
        'de': 'Erweiterung'},
    'Extension of the {agent} image': {
        'en': 'Extension of the {agent} image',
        'de': 'Erweiterung des Images von {agent}'},
    'File to copy into the image': {
        'en': 'File to copy into the image',
        'de': 'Datei, die ins Image kopiert wird'},
    'Final Containerfile': {
        'en': 'Final Containerfile',
        'de': 'Fertiges Containerfile'},
    'Image variant {name}: built from your extension of the image': {
        'en': 'Image variant {name}: built from your extension of the image',
        'de': 'Image-Variante {name}: aus Ihrer Erweiterung des Images gebaut'},
    'Images and variants': {
        'en': 'Images and variants',
        'de': 'Images und Varianten'},
    'Installed packages': {
        'en': 'Installed packages',
        'de': 'Installierte Pakete'},
    "Lower-case letters, digits, '.', '_' and '-', up to 30 characters; not an agent's name.": {
        'en': "Lower-case letters, digits, '.', '_' and '-', up to 30 characters; not an agent's name.",
        'de': "Kleinbuchstaben, Ziffern, '.', '_' und '-', bis zu 30 Zeichen; nicht der Name eines Agenten."},
    'New variant': {
        'en': 'New variant',
        'de': 'Neue Variante'},
    'New variant…': {
        'en': 'New variant…',
        'de': 'Neue Variante…'},
    'No findings.': {
        'en': 'No findings.',
        'de': 'Keine Befunde.'},
    'Other builds': {
        'en': 'Other builds',
        'de': 'Weitere Builds'},
    'Path in the image': {
        'en': 'Path in the image',
        'de': 'Pfad im Image'},
    'Python tool, e.g. ruff or ruff==0.6.9': {
        'en': 'Python tool, e.g. ruff or ruff==0.6.9',
        'de': 'Python-Werkzeug, z. B. ruff oder ruff==0.6.9'},
    'Python tools': {
        'en': 'Python tools',
        'de': 'Python-Werkzeuge'},
    'RUN, ENV, COPY files/NAME … lines, added after the packages': {
        'en': 'RUN, ENV, COPY files/NAME … lines, added after the packages',
        'de': 'RUN-, ENV-, COPY-files/NAME-… Zeilen, nach den Paketen angefügt'},
    'Reading the extension of {name}…': {
        'en': 'Reading the extension of {name}…',
        'de': 'Die Erweiterung von {name} wird gelesen…'},
    'Remove': {
        'en': 'Remove',
        'de': 'Entfernen'},
    'Remove the selected packages from the list': {
        'en': 'Remove the selected packages from the list',
        'de': 'Die gewählten Pakete aus der Liste entfernen'},
    'Remove the selected variant and its image: sandbox-ai images remove': {
        'en': 'Remove the selected variant and its image: sandbox-ai images remove',
        'de': 'Die gewählte Variante und ihr Image entfernen: sandbox-ai images remove'},
    'Revert': {
        'en': 'Revert',
        'de': 'Zurücksetzen'},
    'Save': {
        'en': 'Save',
        'de': 'Speichern'},
    'Save the extension first: a build uses what is saved.': {
        'en': 'Save the extension first: a build uses what is saved.',
        'de': 'Speichern Sie zuerst die Erweiterung: Ein Build nimmt, was gespeichert ist.'},
    'Save the extension through sandbox-ai images extend': {
        'en': 'Save the extension through sandbox-ai images extend',
        'de': 'Die Erweiterung über sandbox-ai images extend speichern'},
    'Saved. Build it to use it: {command}': {
        'en': 'Saved. Build it to use it: {command}',
        'de': 'Gespeichert. Bauen Sie sie, um sie zu verwenden: {command}'},
    'Saving the extension of {name}…': {
        'en': 'Saving the extension of {name}…',
        'de': 'Die Erweiterung von {name} wird gespeichert…'},
    'Select an image or a variant to edit its extension.': {
        'en': 'Select an image or a variant to edit its extension.',
        'de': 'Wählen Sie ein Image oder eine Variante, um ihre Erweiterung zu bearbeiten.'},
    "Start from the agent's extension": {
        'en': "Start from the agent's extension",
        'de': 'Mit der Erweiterung des Agenten beginnen'},
    'Take the selected file out of the image': {
        'en': 'Take the selected file out of the image',
        'de': 'Die gewählte Datei aus dem Image nehmen'},
    'The path in the image is absolute, the mode an octal number such as 0644.': {
        'en': 'The path in the image is absolute, the mode an octal number such as 0644.',
        'de': 'Der Pfad im Image ist absolut, der Modus eine Oktalzahl wie 0644.'},
    'This sandbox-ai cannot extend images yet; update it (sandbox-ai update).': {
        'en': 'This sandbox-ai cannot extend images yet; update it (sandbox-ai update).',
        'de': 'Dieses sandbox-ai kann Images noch nicht erweitern; aktualisieren Sie es (sandbox-ai update).'},
    'Variant {name} of {agent}': {
        'en': 'Variant {name} of {agent}',
        'de': 'Variante {name} von {agent}'},
    'changed: rebuild': {
        'en': 'changed: rebuild',
        'de': 'geändert: neu bauen'},
    'current': {
        'en': 'current',
        'de': 'aktuell'},
    'e.g. gpu or web': {
        'en': 'e.g. gpu or web',
        'de': 'z. B. gpu oder web'},
    'error': {
        'en': 'error',
        'de': 'Fehler'},
    'errors must be fixed before saving': {
        'en': 'errors must be fixed before saving',
        'de': 'Fehler müssen vor dem Speichern behoben werden'},
    'has errors': {
        'en': 'has errors',
        'de': 'fehlerhaft'},
    'line {line}': {
        'en': 'line {line}',
        'de': 'Zeile {line}'},
    'new': {
        'en': 'new',
        'de': 'neu'},
    'new base: rebuild': {
        'en': 'new base: rebuild',
        'de': 'neue Basis: neu bauen'},
    'no extension': {
        'en': 'no extension',
        'de': 'keine Erweiterung'},
    'not saved': {
        'en': 'not saved',
        'de': 'nicht gespeichert'},
    'npm package, e.g. typescript or @scope/name@1.2': {
        'en': 'npm package, e.g. typescript or @scope/name@1.2',
        'de': 'npm-Paket, z. B. typescript oder @scope/name@1.2'},
    'npm packages': {
        'en': 'npm packages',
        'de': 'npm-Pakete'},
    'Build the base image, then the extension layer (sandbox-ai build; where commands run is set on the System page)': {
        'en': 'Build the base image, then the extension layer (sandbox-ai build; where commands run is set on the System page)',
        'de': 'Das Basis-Image bauen, dann die Erweiterungsschicht (sandbox-ai build; wo Befehle laufen, steht auf der Seite System)'},
    'sandbox-ai did not create the variant {name}.': {
        'en': 'sandbox-ai did not create the variant {name}.',
        'de': 'sandbox-ai hat die Variante {name} nicht angelegt.'},
    'sandbox-ai did not delete the variant {name}.': {
        'en': 'sandbox-ai did not delete the variant {name}.',
        'de': 'sandbox-ai hat die Variante {name} nicht gelöscht.'},
    'sandbox-ai did not save the extension.': {
        'en': 'sandbox-ai did not save the extension.',
        'de': 'sandbox-ai hat die Erweiterung nicht gespeichert.'},
    # accessible names of fields and lists on later tabs (review 6: tests/test_accessibility.py walks every tab)
    'Canary events': {
        'en': 'Canary events',
        'de': 'Canary-Ereignisse'},
    'Details of the event': {
        'en': 'Details of the event',
        'de': 'Details zum Ereignis'},
    'Findings of the check': {
        'en': 'Findings of the check',
        'de': 'Befunde der Prüfung'},
    'Package to add': {
        'en': 'Package to add',
        'de': 'Paket zum Hinzufügen'},
    'search the list': {
        'en': 'search the list',
        'de': 'Liste durchsuchen'},
    'warning': {
        'en': 'warning',
        'de': 'Warnung'},
    '{count} to rebuild for their extension': {
        'en': '{count} to rebuild for their extension',
        'de': '{count} für ihre Erweiterung neu zu bauen'},
    'Errors: {errors}, warnings: {warnings}': {
        'en': 'Errors: {errors}, warnings: {warnings}',
        'de': 'Fehler: {errors}, Warnungen: {warnings}'},
    '(built-in)': {
        'en': '(built-in)',
        'de': '(eingebaut)'},
    '(empty)': {
        'en': '(empty)',
        'de': '(leer)'},
    '({count} of the current project)': {
        'en': '({count} of the current project)',
        'de': '({count} des aktuellen Projekts)'},
    '.sandbox-ai.json cannot be read': {
        'en': '.sandbox-ai.json cannot be read',
        'de': '.sandbox-ai.json ist nicht lesbar'},
    '.sandbox-ai.json changed since you trusted it': {
        'en': '.sandbox-ai.json changed since you trusted it',
        'de': '.sandbox-ai.json hat sich geändert, seit Sie ihr vertraut haben'},
    '.sandbox-ai.json not trusted yet': {
        'en': '.sandbox-ai.json not trusted yet',
        'de': '.sandbox-ai.json noch nicht vertraut'},
    '.sandbox-ai.json trusted': {
        'en': '.sandbox-ai.json trusted',
        'de': '.sandbox-ai.json vertraut'},
    "A Claude plugin marketplace from GitHub (OWNER/REPO) or a Git server (https://…). Sandboxes get only sandbox-ai's own marketplace as a folder; sandbox-ai refuses others and says why.": {
        'en': "A Claude plugin marketplace from GitHub (OWNER/REPO) or a Git server (https://…). Sandboxes get only sandbox-ai's own marketplace as a folder; sandbox-ai refuses others and says why.",
        'de': 'Ein Plugin-Marktplatz für Claude von GitHub (OWNER/REPO) oder einem Git-Server (https://…). Als Ordner bekommen Sandboxen nur den eigenen Marktplatz von sandbox-ai; andere lehnt sandbox-ai mit Begründung ab.'},
    'A kit is a folder per agent with skills, agents, commands, prompts, a memory template and plugin declarations; a project uses it with --kit NAME.': {
        'en': 'A kit is a folder per agent with skills, agents, commands, prompts, a memory template and plugin declarations; a project uses it with --kit NAME.',
        'de': 'Ein Kit ist ein Ordner je Agent mit Skills, Agenten, Befehlen, Prompts, einer Gedächtnis-Vorlage und Plugin-Angaben; ein Projekt nutzt es mit --kit NAME.'},
    'A sandbox of the current project': {
        'en': 'A sandbox of the current project',
        'de': 'Eine Sandbox des aktuellen Projekts'},
    "Add --kit NAME to the project's .sandbox-ai.json: shown first, then written and trusted": {
        'en': "Add --kit NAME to the project's .sandbox-ai.json: shown first, then written and trusted",
        'de': 'Fügt --kit NAME in die .sandbox-ai.json des Projekts ein: erst gezeigt, dann geschrieben und vertraut'},
    'Add marketplace': {
        'en': 'Add marketplace',
        'de': 'Marktplatz hinzufügen'},
    'Add plugin': {
        'en': 'Add plugin',
        'de': 'Plugin hinzufügen'},
    'Add skill': {
        'en': 'Add skill',
        'de': 'Skill hinzufügen'},
    'Agents': {
        'en': 'Agents',
        'de': 'Agenten'},
    'Allow more destinations until the sandbox ends (sandbox-ai net allow)': {
        'en': 'Allow more destinations until the sandbox ends (sandbox-ai net allow)',
        'de': 'Weitere Ziele erlauben, bis die Sandbox endet (sandbox-ai net allow)'},
    'Cannot list the kits: {error}': {
        'en': 'Cannot list the kits: {error}',
        'de': 'Die Kits lassen sich nicht auflisten: {error}'},
    'Changes not applied': {
        'en': 'Changes not applied',
        'de': 'Nicht übernommene Änderungen'},
    "Claude, Codex, OpenCode 2: NAME@MARKETPLACE (a plugin of sandbox-ai's own marketplace needs no source; one plugin store for the three); OpenCode: an npm package name. A Codex plugin's hooks and an OpenCode 2 plugin run only once approved.": {
        'en': "Claude, Codex, OpenCode 2: NAME@MARKETPLACE (a plugin of sandbox-ai's own marketplace needs no source; one plugin store for the three); OpenCode: an npm package name. A Codex plugin's hooks and an OpenCode 2 plugin run only once approved.",
        'de': 'Claude, Codex, OpenCode 2: NAME@MARKTPLATZ (ein Plugin aus dem eigenen Marktplatz von sandbox-ai braucht keine Quelle; ein Plugin-Speicher für alle drei); OpenCode: ein npm-Paketname. Die Hooks eines Codex-Plugins und ein OpenCode-2-Plugin laufen erst nach der Freigabe.'},
    'The agent whose plugins the marketplace actions change': {
        'en': 'The agent whose plugins the marketplace actions change',
        'de': 'Der Agent, dessen Plugins die Marktplatz-Aktionen ändern'},
    "Whose plugins in the kit you add, enable, disable or remove below: Claude Code's, Codex's or OpenCode 2's (one plugin store, the marketplaces in Claude's format)": {
        'en': "Whose plugins in the kit you add, enable, disable or remove below: Claude Code's, Codex's or OpenCode 2's (one plugin store, the marketplaces in Claude's format)",
        'de': 'Wessen Plugins im Kit Sie unten hinzufügen, einschalten, ausschalten oder entfernen: die von Claude Code, Codex oder OpenCode 2 (ein Plugin-Speicher, die Marktplätze im Format von Claude)'},
    "Codex's own marketplace, as Codex has it on that host: kits give Codex plugins of the marketplaces in Claude's format.": {
        'en': "Codex's own marketplace, as Codex has it on that host: kits give Codex plugins of the marketplaces in Claude's format.",
        'de': 'Der eigene Marktplatz von Codex, so, wie Codex ihn auf diesem Host hat: Kits geben Codex Plugins der Marktplätze im Format von Claude.'},
    'Commands': {
        'en': 'Commands',
        'de': 'Befehle'},
    'Delete kit…': {
        'en': 'Delete kit…',
        'de': 'Kit löschen…'},
    'Delete the kit {name} with everything in it ({path})? Projects that use it can no longer start until you remove --kit {name}.': {
        'en': 'Delete the kit {name} with everything in it ({path})? Projects that use it can no longer start until you remove --kit {name}.',
        'de': 'Das Kit {name} mit allem darin löschen ({path})? Projekte, die es nutzen, starten erst wieder, wenn --kit {name} entfernt ist.'},
    'Description': {
        'en': 'Description',
        'de': 'Beschreibung'},
    'Drop the changes': {
        'en': 'Drop the changes',
        'de': 'Änderungen verwerfen'},
    'End the selected sandbox: a session (its state is kept), an MCP server, or a run (sandbox-ai net stop)': {
        'en': 'End the selected sandbox: a session (its state is kept), an MCP server, or a run (sandbox-ai net stop)',
        'de': 'Die gewählte Sandbox beenden: eine Sitzung (ihr Zustand bleibt), einen MCP-Server oder einen Lauf (sandbox-ai net stop)'},
    'Failed (exit status {status}).': {
        'en': 'Failed (exit status {status}).',
        'de': 'Fehlgeschlagen (Exit-Status {status}).'},
    'Folder…': {
        'en': 'Folder…',
        'de': 'Ordner…'},
    'For': {
        'en': 'For',
        'de': 'Für'},
    'target|For': {
        'en': 'target|For',
        'de': 'Für'},
    'Monitoring': {
        'en': 'Monitoring',
        'de': 'Monitoring'},
    'It does not run.': {
        'en': 'It does not run.',
        'de': 'Sie läuft nicht.'},
    'It has not registered with sandbox-ai (yet): starting, or started by an older sandbox-ai. End it in its terminal.': {
        'en': 'It has not registered with sandbox-ai (yet): starting, or started by an older sandbox-ai. End it in its terminal.',
        'de': 'Sie hat sich (noch) nicht bei sandbox-ai registriert: Sie startet gerade oder kam von einem älteren sandbox-ai. Beenden Sie sie in ihrem Terminal.'},
    'Keep them': {
        'en': 'Keep them',
        'de': 'Behalten'},
    'Kit': {
        'en': 'Kit',
        'de': 'Kit'},
    'Kits': {
        'en': 'Kits',
        'de': 'Kits'},
    'Kits & plugins': {
        'en': 'Kits & plugins',
        'de': 'Kits & Plugins'},
    'Kits (--kit)': {
        'en': 'Kits (--kit)',
        'de': 'Kits (--kit)'},
}
