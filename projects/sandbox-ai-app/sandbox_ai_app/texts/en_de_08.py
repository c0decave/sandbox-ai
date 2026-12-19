"""English and German texts of the app, part 8 of 13 (i18n.TEXTS: every entry has both). Copy to host… and Move to host… (the Sessions page; session_transfer.py: sandbox...

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == Copy to host… and Move to host… (the Sessions page; session_transfer.py: sandbox-ai session copy|move) ==
    'Copy to host…': {
        'en': 'Copy to host…',
        'de': 'Auf Host kopieren…'},
    'Move to host…': {
        'en': 'Move to host…',
        'de': 'Auf Host verschieben…'},
    'Copy to host': {
        'en': 'Copy to host',
        'de': 'Auf Host kopieren'},
    'Move to host': {
        'en': 'Move to host',
        'de': 'Auf Host verschieben'},
    "Start the selected session's configuration again on a host as a session of its own, checked there first; logins and HOME are not copied ({command})": {
        'en': "Start the selected session's configuration again on a host as a session of its own, checked there first; logins and HOME are not copied ({command})",
        'de': 'Die Konfiguration der gewählten Sitzung auf einem Host als eigene Sitzung erneut starten, dort zuerst geprüft; Anmeldungen und HOME werden nicht kopiert ({command})'},
    'As Copy to host…, then stop the session here; its HOME stays until it is deleted ({command})': {
        'en': 'As Copy to host…, then stop the session here; its HOME stays until it is deleted ({command})',
        'de': 'Wie Auf Host kopieren…, dann wird die Sitzung hier gestoppt; ihr HOME bleibt, bis sie gelöscht wird ({command})'},
    'Select a session of this machine first.': {
        'en': 'Select a session of this machine first.',
        'de': 'Wählen Sie zuerst eine Sitzung dieses Rechners.'},
    'This sandbox-ai cannot copy a session to another host yet ({command}): update it.': {
        'en': 'This sandbox-ai cannot copy a session to another host yet ({command}): update it.',
        'de': 'Dieses sandbox-ai kann noch keine Sitzung auf einen anderen Host kopieren ({command}): Aktualisieren Sie es.'},
    'A session of {host}: only a session of this machine is copied or moved from here ({command} runs where the session is).': {
        'en': 'A session of {host}: only a session of this machine is copied or moved from here ({command} runs where the session is).',
        'de': 'Eine Sitzung von {host}: Von hier wird nur eine Sitzung dieses Rechners kopiert oder verschoben ({command} läuft dort, wo die Sitzung ist).'},
    'Only for sessions: a run without a kept start has no configuration to start again elsewhere.': {
        'en': 'Only for sessions: a run without a kept start has no configuration to start again elsewhere.',
        'de': 'Nur für Sitzungen: Ein Lauf ohne aufbewahrten Start hat keine Konfiguration, die anderswo erneut starten könnte.'},
    'The host it starts on (sandbox-ai hosts; this machine is not offered)': {
        'en': 'The host it starts on (sandbox-ai hosts; this machine is not offered)',
        'de': 'Der Host, auf dem sie startet (sandbox-ai hosts; dieser Rechner wird nicht angeboten)'},
    'No host yet: add one on the Hosts page (sandbox-ai hosts add).': {
        'en': 'No host yet: add one on the Hosts page (sandbox-ai hosts add).',
        'de': 'Noch kein Host: Fügen Sie einen auf der Seite Hosts hinzu (sandbox-ai hosts add).'},
    'Name there': {
        'en': 'Name there',
        'de': 'Name dort'},
    'Folders of the session': {
        'en': 'Folders of the session',
        'de': 'Ordner der Sitzung'},
    "Reading the session's folders…": {
        'en': "Reading the session's folders…",
        'de': 'Die Ordner der Sitzung werden gelesen…'},
    'What sandbox-ai said': {
        'en': 'What sandbox-ai said',
        'de': 'Was sandbox-ai gemeldet hat'},
    'Check only': {
        'en': 'Check only',
        'de': 'Nur prüfen'},
    'Cannot be taken along: {problem}': {
        'en': 'Cannot be taken along: {problem}',
        'de': 'Kann nicht mitgenommen werden: {problem}'},
    'Move session {name} to a host': {
        'en': 'Move session {name} to a host',
        'de': 'Sitzung {name} auf einen Host verschieben'},
    'Copy session {name} to a host': {
        'en': 'Copy session {name} to a host',
        'de': 'Sitzung {name} auf einen Host kopieren'},
    "Logins and the session's HOME are not copied: the host uses its own.": {
        'en': "Logins and the session's HOME are not copied: the host uses its own.",
        'de': 'Anmeldungen und das HOME der Sitzung werden nicht kopiert: Der Host verwendet seine eigenen.'},
    "The session's name on the host (--as; the same unless changed)": {
        'en': "The session's name on the host (--as; the same unless changed)",
        'de': 'Der Name der Sitzung auf dem Host (--as; derselbe, wenn nicht geändert)'},
    'Folders and files of the session: where each one lies on the host. One that lies elsewhere there is changed here (--map); the others stay the same.': {
        'en': 'Folders and files of the session: where each one lies on the host. One that lies elsewhere there is changed here (--map); the others stay the same.',
        'de': 'Ordner und Dateien der Sitzung: wo jeder Eintrag auf dem Host liegt. Was dort anderswo liegt, ändern Sie hier (--map); der Rest bleibt gleich.'},
    'Only check that it can start on the host as it is: a dry run there, nothing starts (--check)': {
        'en': 'Only check that it can start on the host as it is: a dry run there, nothing starts (--check)',
        'de': 'Nur prüfen, ob sie auf dem Host so starten kann: ein Probelauf dort, nichts startet (--check)'},
    'Move to the host': {
        'en': 'Move to the host',
        'de': 'Auf den Host verschieben'},
    'Copy to the host': {
        'en': 'Copy to the host',
        'de': 'Auf den Host kopieren'},
    "The session's folders could not be read: {error}": {
        'en': "The session's folders could not be read: {error}",
        'de': 'Die Ordner der Sitzung ließen sich nicht lesen: {error}'},
    '{path} on the host': {
        'en': '{path} on the host',
        'de': '{path} auf dem Host'},
    'No folder or file of this machine is named.': {
        'en': 'No folder or file of this machine is named.',
        'de': 'Kein Ordner und keine Datei dieses Rechners wird genannt.'},
    'Folders and files: {count}': {
        'en': 'Folders and files: {count}',
        'de': 'Ordner und Dateien: {count}'},
    'Choose a host first.': {
        'en': 'Choose a host first.',
        'de': 'Wählen Sie zuerst einen Host.'},
    'Done: it runs on {host}.': {
        'en': 'Done: it runs on {host}.',
        'de': 'Erledigt: Sie läuft auf {host}.'},
    'Checking on {host}…': {
        'en': 'Checking on {host}…',
        'de': 'Prüfung auf {host}…'},
    'Checking and starting on {host}… (this can take minutes)': {
        'en': 'Checking and starting on {host}… (this can take minutes)',
        'de': 'Prüfung und Start auf {host}… (das kann Minuten dauern)'},
    'Checking': {
        'en': 'Checking',
        'de': 'Prüfung'},
    'Packing the state': {
        'en': 'Packing the state',
        'de': 'Zustand wird gepackt'},
    'Sending the state': {
        'en': 'Sending the state',
        'de': 'Zustand wird gesendet'},
    'Unpacking on the host': {
        'en': 'Unpacking on the host',
        'de': 'Entpacken auf dem Host'},
    'Checking and keeping it on the host': {
        'en': 'Checking and keeping it on the host',
        'de': 'Prüfen und Übernehmen auf dem Host'},
    'Starting it on the host': {
        'en': 'Starting it on the host',
        'de': 'Start auf dem Host'},
    'Cleaning up': {
        'en': 'Cleaning up',
        'de': 'Aufräumen'},
    'Progress': {
        'en': 'Progress',
        'de': 'Fortschritt'},
    'Starting…': {
        'en': 'Starting…',
        'de': 'Start…'},
    'Step {step} of {steps}: ': {
        'en': 'Step {step} of {steps}: ',
        'de': 'Schritt {step} von {steps}: '},
    '{done} of {total}': {
        'en': '{done} of {total}',
        'de': '{done} von {total}'},
    ', {files} files': {
        'en': ', {files} files',
        'de': ', {files} Dateien'},
    'Cancel the command': {
        'en': 'Cancel the command',
        'de': 'Den Befehl abbrechen'},
    'Ends the command that runs, the connection and what it started on the host; what it made is removed and the session is thawed': {
        'en': 'Ends the command that runs, the connection and what it started on the host; what it made is removed and the session is thawed',
        'de': 'Beendet den laufenden Befehl, die Verbindung und was er auf dem Host gestartet hat; was er angelegt hat, wird entfernt und die Sitzung wieder aufgetaut'},
    'Cancelling… the command is ended with what it started, and cleans up.': {
        'en': 'Cancelling… the command is ended with what it started, and cleans up.',
        'de': 'Abbruch… der Befehl wird mit dem, was er gestartet hat, beendet und räumt auf.'},
    'A command is still running': {
        'en': 'A command is still running',
        'de': 'Ein Befehl läuft noch'},
    'The copy or move is still running. Cancel it and close? It is ended with the connection and what it started on the host; what it made is removed and the session is thawed. Nothing is kept running in the background.': {
        'en': 'The copy or move is still running. Cancel it and close? It is ended with the connection and what it started on the host; what it made is removed and the session is thawed. Nothing is kept running in the background.',
        'de': 'Das Kopieren oder Verschieben läuft noch. Abbrechen und schließen? Es wird mit der Verbindung und dem, was es auf dem Host gestartet hat, beendet; was es angelegt hat, wird entfernt und die Sitzung wieder aufgetaut. Nichts läuft im Hintergrund weiter.'},
    'Cancel it and close': {
        'en': 'Cancel it and close',
        'de': 'Abbrechen und schließen'},
    'Cancelled: what it made was removed and the session is as it was. Nothing runs in the background.': {
        'en': 'Cancelled: what it made was removed and the session is as it was. Nothing runs in the background.',
        'de': 'Abgebrochen: Was angelegt wurde, ist entfernt, die Sitzung ist wie vorher. Im Hintergrund läuft nichts.'},
    'It can start on {host}.': {
        'en': 'It can start on {host}.',
        'de': 'Sie kann auf {host} starten.'},
    'Replace a session of that name there': {
        'en': 'Replace a session of that name there',
        'de': 'Eine Sitzung dieses Namens dort ersetzen'},
    'A session of that name on the host is deleted first, its HOME there too (--replace). Without, the copy is refused when there is one: started again, it would keep its own options, not these.': {
        'en': 'A session of that name on the host is deleted first, its HOME there too (--replace). Without, the copy is refused when there is one: started again, it would keep its own options, not these.',
        'de': 'Eine Sitzung dieses Namens auf dem Host wird zuerst gelöscht, ihr HOME dort auch (--replace). Ohne das wird die Kopie abgelehnt, wenn es eine gibt: Erneut gestartet, behielte sie ihre eigenen Optionen, nicht diese.'},
    'Replace on host': {
        'en': 'Replace on host',
        'de': 'Auf dem Host ersetzen'},
    'Delete the session {new} on {host} first, its HOME there too, if there is one?': {
        'en': 'Delete the session {new} on {host} first, its HOME there too, if there is one?',
        'de': 'Die Sitzung {new} auf {host} zuerst löschen, ihr HOME dort auch, falls es sie gibt?'},
    'It can start on {host}, with warnings: see below.': {
        'en': 'It can start on {host}, with warnings: see below.',
        'de': 'Sie kann auf {host} starten, mit Warnungen: siehe unten.'},
    'Done: it runs on {host}, with warnings: see below.': {
        'en': 'Done: it runs on {host}, with warnings: see below.',
        'de': 'Erledigt: Sie läuft auf {host}, mit Warnungen: siehe unten.'},
    'Its configuration starts again there as a session of its own, checked there first; then it is stopped here (its HOME stays until it is deleted).': {
        'en': 'Its configuration starts again there as a session of its own, checked there first; then it is stopped here (its HOME stays until it is deleted).',
        'de': 'Ihre Konfiguration startet dort erneut als eigene Sitzung, dort zuerst geprüft; dann wird sie hier gestoppt (ihr HOME bleibt, bis sie gelöscht wird).'},
    'Its configuration starts again there as a session of its own, checked there first; this one stays as it is.': {
        'en': 'Its configuration starts again there as a session of its own, checked there first; this one stays as it is.',
        'de': 'Ihre Konfiguration startet dort erneut als eigene Sitzung, dort zuerst geprüft; diese hier bleibt, wie sie ist.'},
    'Check it on the host, start it there, then stop it here ({command})': {
        'en': 'Check it on the host, start it there, then stop it here ({command})',
        'de': 'Auf dem Host prüfen, dort starten, dann hier stoppen ({command})'},
    'Check it on the host and start it there ({command})': {
        'en': 'Check it on the host and start it there ({command})',
        'de': 'Auf dem Host prüfen und dort starten ({command})'},
    'Where {path} lies on the host (the same unless changed)': {
        'en': 'Where {path} lies on the host (the same unless changed)',
        'de': 'Wo {path} auf dem Host liegt (derselbe Pfad, wenn nicht geändert)'},
    'Not started: {error}': {
        'en': 'Not started: {error}',
        'de': 'Nicht gestartet: {error}'},
    'Start session {name} on {host} as {new}, then stop it here? Its HOME stays here until it is deleted; logins and HOME are not copied.': {
        'en': 'Start session {name} on {host} as {new}, then stop it here? Its HOME stays here until it is deleted; logins and HOME are not copied.',
        'de': 'Sitzung {name} auf {host} als {new} starten und dann hier stoppen? Ihr HOME bleibt hier, bis sie gelöscht wird; Anmeldungen und HOME werden nicht kopiert.'},
    'Allowed ({scope}).': {
        'en': 'Allowed ({scope}).',
        'de': 'Erlaubt ({scope}).'},
    'Refused ({scope}).': {
        'en': 'Refused ({scope}).',
        'de': 'Abgelehnt ({scope}).'},
    'Done.': {
        'en': 'Done.',
        'de': 'Erledigt.'},
    'It failed (exit {status}).': {
        'en': 'It failed (exit {status}).',
        'de': 'Fehlgeschlagen (Exit {status}).'},
    'It failed (exit {status}): see what sandbox-ai said below.': {
        'en': 'It failed (exit {status}): see what sandbox-ai said below.',
        'de': 'Fehlgeschlagen (Exit {status}): Was sandbox-ai gemeldet hat, steht unten.'},
    # == sandbox-ai updated from the app: Update now… in the status line, sudo for a system installation ==
    'Update sandbox-ai…': {
        'en': 'Update sandbox-ai…',
        'de': 'sandbox-ai aktualisieren…'},
    'Update of sandbox-ai': {
        'en': 'Update of sandbox-ai',
        'de': 'Update von sandbox-ai'},
    'Update now…': {
        'en': 'Update now…',
        'de': 'Jetzt aktualisieren…'},
    'Update sandbox-ai now': {
        'en': 'Update sandbox-ai now',
        'de': 'sandbox-ai jetzt aktualisieren'},
    'Restart the app': {
        'en': 'Restart the app',
        'de': 'App neu starten'},
    'Quit the app the usual way and start it again, with the new version': {
        'en': 'Quit the app the usual way and start it again, with the new version',
        'de': 'Die App wie gewohnt beenden und wieder starten, mit der neuen Version'},
    'sandbox-ai {available} is available (installed: {installed})': {
        'en': 'sandbox-ai {available} is available (installed: {installed})',
        'de': 'sandbox-ai {available} ist verfügbar (installiert: {installed})'},
    'Installed for every user in {path}: sudo sandbox-ai update runs in a terminal, where sudo asks for your password (the app never sees it)': {
        'en': 'Installed for every user in {path}: sudo sandbox-ai update runs in a terminal, where sudo asks for your password (the app never sees it)',
        'de': 'Für alle Benutzer in {path} installiert: sudo sandbox-ai update läuft in einem Terminal, wo sudo nach Ihrem Passwort fragt (die App sieht es nie)'},
    'Update to the newest signed release in a terminal (sandbox-ai update); the version before is kept': {
        'en': 'Update to the newest signed release in a terminal (sandbox-ai update); the version before is kept',
        'de': 'In einem Terminal auf das neueste signierte Release aktualisieren (sandbox-ai update); die vorige Version bleibt erhalten'},
    'This sandbox-ai runs from a package (the AppImage, the macOS app or the .pyz): it does not update itself. Download the new one from the release page.': {
        'en': 'This sandbox-ai runs from a package (the AppImage, the macOS app or the .pyz): it does not update itself. Download the new one from the release page.',
        'de': 'Dieses sandbox-ai läuft aus einem Paket (dem AppImage, der macOS-App oder der .pyz): Es aktualisiert sich nicht selbst. Laden Sie das neue von der Release-Seite herunter.'},
    'This sandbox-ai is a git checkout ({path}): update it with git pull.': {
        'en': 'This sandbox-ai is a git checkout ({path}): update it with git pull.',
        'de': 'Dieses sandbox-ai ist ein Git-Checkout ({path}): Aktualisieren Sie es mit git pull.'},
    'This sandbox-ai was not installed with install.sh: a pip installation updates with pip install -U sandbox-ai-app.': {
        'en': 'This sandbox-ai was not installed with install.sh: a pip installation updates with pip install -U sandbox-ai-app.',
        'de': 'Dieses sandbox-ai wurde nicht mit install.sh installiert: Eine pip-Installation aktualisieren Sie mit pip install -U sandbox-ai-app.'},
    'sandbox-ai updated to {version}: restart the app to use it': {
        'en': 'sandbox-ai updated to {version}: restart the app to use it',
        'de': 'sandbox-ai auf {version} aktualisiert: Starten Sie die App neu, um es zu nutzen'},
    'sandbox-ai is installed for every user ({path}): only root can update it, and there is no sudo here. Run as root (e.g. after su -):\n\n{command}': {
        'en': 'sandbox-ai is installed for every user ({path}): only root can update it, and there is no sudo here. Run as root (e.g. after su -):\n\n{command}',
        'de': 'sandbox-ai ist für alle Benutzer installiert ({path}): Nur root kann es aktualisieren, und hier gibt es kein sudo. Führen Sie als root aus (z. B. nach su -):\n\n{command}'},
    'Update sandbox-ai from {installed} to {available}?': {
        'en': 'Update sandbox-ai from {installed} to {available}?',
        'de': 'sandbox-ai von {installed} auf {available} aktualisieren?'},
    'It is installed for every user: the update runs as root, sudo asks for your password in the terminal.': {
        'en': 'It is installed for every user: the update runs as root, sudo asks for your password in the terminal.',
        'de': 'Es ist für alle Benutzer installiert: Das Update läuft als root, sudo fragt im Terminal nach Ihrem Passwort.'},
    'It runs in a terminal.': {
        'en': 'It runs in a terminal.',
        'de': 'Es läuft in einem Terminal.'},
    'The app keeps running; restart it afterwards to use the new version.': {
        'en': 'The app keeps running; restart it afterwards to use the new version.',
        'de': 'Die App läuft weiter; starten Sie sie danach neu, um die neue Version zu nutzen.'},
    'Update sandbox-ai to {version}': {
        'en': 'Update sandbox-ai to {version}',
        'de': 'sandbox-ai auf {version} aktualisieren'},
    'sandbox-ai updated': {
        'en': 'sandbox-ai updated',
        'de': 'sandbox-ai aktualisiert'},
    'The update to {version} failed (exit status {status}): its terminal shows why.': {
        'en': 'The update to {version} failed (exit status {status}): its terminal shows why.',
        'de': 'Das Update auf {version} ist fehlgeschlagen (Exit-Status {status}): Sein Terminal zeigt, warum.'},
    '(kept from its start)': {
        'en': '(kept from its start)',
        'de': '(vom Start behalten)'},
    'All rules of this start': {
        'en': 'All rules of this start',
        'de': 'Alle Regeln dieses Starts'},
    'All rules…': {
        'en': 'All rules…',
        'de': 'Alle Regeln…'},
    'An option with one value (--cpus, --memory, --gui, --mode …) replaces the saved one, a list option (--allow-host, --env, --rules …) adds its value; checked as a new start (sandbox-ai resume NAME OPTIONS)': {
        'en': 'An option with one value (--cpus, --memory, --gui, --mode …) replaces the saved one, a list option (--allow-host, --env, --rules …) adds its value; checked as a new start (sandbox-ai resume NAME OPTIONS)',
        'de': 'Eine Option mit einem Wert (--cpus, --memory, --gui, --mode …) ersetzt die gespeicherte, eine Listen-Option (--allow-host, --env, --rules …) fügt ihren Wert hinzu; geprüft wie ein neuer Start (sandbox-ai resume NAME OPTIONEN)'},
    "Change the options of {name}, from now on at every start: {options}? They are checked as a new start (the administrator's policy and the security mode still hold).": {
        'en': "Change the options of {name}, from now on at every start: {options}? They are checked as a new start (the administrator's policy and the security mode still hold).",
        'de': 'Die Optionen von {name} ändern, ab jetzt bei jedem Start: {options}? Sie werden wie bei einem neuen Start geprüft (die Richtlinie des Administrators und der Sicherheitsmodus gelten weiter).'},
    'Check these ruleset files: their rules, or why one is refused (sandbox-ai rules check)': {
        'en': 'Check these ruleset files: their rules, or why one is refused (sandbox-ai rules check)',
        'de': 'Diese Regelwerk-Dateien prüfen: ihre Regeln, oder warum eine abgelehnt wird (sandbox-ai rules check)'},
    'Each ruleset decides on its own; the strictest decision of all of them wins.': {
        'en': 'Each ruleset decides on its own; the strictest decision of all of them wins.',
        'de': 'Jedes Regelwerk entscheidet für sich; die strengste Entscheidung aller gewinnt.'},
    "Show every ruleset this start would have, in order, with where each comes from: the administrator's policy, the security mode, yours, these files, the project's (sandbox-ai rules show)": {
        'en': "Show every ruleset this start would have, in order, with where each comes from: the administrator's policy, the security mode, yours, these files, the project's (sandbox-ai rules show)",
        'de': 'Jedes Regelwerk zeigen, das dieser Start hätte, der Reihe nach, mit seiner Herkunft: die Richtlinie des Administrators, der Sicherheitsmodus, Ihres, diese Dateien, das des Projekts (sandbox-ai rules show)'},
    'Every value of an option, or one with =VALUE, taken out of its saved options (--drop-option)': {
        'en': 'Every value of an option, or one with =VALUE, taken out of its saved options (--drop-option)',
        'de': 'Alle Werte einer Option, oder einer mit =WERT, aus seinen gespeicherten Optionen genommen (--drop-option)'},
    'Its connection proxy holds these rulesets now:': {
        'en': 'Its connection proxy holds these rulesets now:',
        'de': 'Sein Verbindungs-Proxy hält jetzt diese Regelwerke:'},
    'Left as it is: {path} ({reason})': {
        'en': 'Left as it is: {path} ({reason})',
        'de': 'Unverändert gelassen: {path} ({reason})'},
    "Let {run} read its HTTP rules anew, as your rulesets and its project's are now? What you loosened in them applies at once; the administrator's and the security mode's rules stay as they were.": {
        'en': "Let {run} read its HTTP rules anew, as your rulesets and its project's are now? What you loosened in them applies at once; the administrator's and the security mode's rules stay as they were.",
        'de': '{run} seine HTTP-Regeln neu lesen lassen, wie Ihre Regelwerke und das seines Projekts jetzt sind? Was Sie darin gelockert haben, gilt sofort; die Regeln des Administrators und des Sicherheitsmodus bleiben, wie sie waren.'},
    'MCP, tool and device rules of {list} apply from its next start.': {
        'en': 'MCP, tool and device rules of {list} apply from its next start.',
        'de': 'MCP-, Werkzeug- und Geräteregeln von {list} gelten ab seinem nächsten Start.'},
    'Not every file can be used:': {
        'en': 'Not every file can be used:',
        'de': 'Nicht jede Datei ist verwendbar:'},
    'Not read: {error}': {
        'en': 'Not read: {error}',
        'de': 'Nicht gelesen: {error}'},
    'Not reloaded: {error}': {
        'en': 'Not reloaded: {error}',
        'de': 'Nicht neu geladen: {error}'},
    'Nothing was put back: {error}': {
        'en': 'Nothing was put back: {error}',
        'de': 'Nichts wurde zurückgelegt: {error}'},
    'Other options': {
        'en': 'Other options',
        'de': 'Weitere Optionen'},
    'Other options: {error}': {
        'en': 'Other options: {error}',
        'de': 'Weitere Optionen: {error}'},
    'Put back the text these files had at its last start, as recorded? {list}\nFiles added since, links and files without recorded text stay as they are. It does not start.': {
        'en': 'Put back the text these files had at its last start, as recorded? {list}\nFiles added since, links and files without recorded text stay as they are. It does not start.',
        'de': 'Den Text, den diese Dateien beim letzten Start hatten, wie aufgezeichnet zurücklegen? {list}\nSeitdem hinzugekommene Dateien, Links und Dateien ohne aufgezeichneten Text bleiben, wie sie sind. Es startet nicht.'},
    'Put back: {list}': {
        'en': 'Put back: {list}',
        'de': 'Zurückgelegt: {list}'},
    'Reload': {
        'en': 'Reload',
        'de': 'Neu laden'},
    'Reload rules': {
        'en': 'Reload rules',
        'de': 'Regeln neu laden'},
    'Reload the rules of {run}': {
        'en': 'Reload the rules of {run}',
        'de': 'Die Regeln von {run} neu laden'},
    'Reload the rules of {run} on {host}': {
        'en': 'Reload the rules of {run} on {host}',
        'de': 'Die Regeln von {run} auf {host} neu laden'},
    'Restore HOME': {
        'en': 'Restore HOME',
        'de': 'HOME wiederherstellen'},
    'Restore the HOME of {name}': {
        'en': 'Restore the HOME of {name}',
        'de': 'Das HOME von {name} wiederherstellen'},
    'Take out': {
        'en': 'Take out',
        'de': 'Herausnehmen'},
    "The selected sandbox reads its HTTP rules anew: your rules.json, its ruleset files and its project's rules as they are now; the administrator's and the security mode's stay (sandbox-ai rules reload)": {
        'en': "The selected sandbox reads its HTTP rules anew: your rules.json, its ruleset files and its project's rules as they are now; the administrator's and the security mode's stay (sandbox-ai rules reload)",
        'de': 'Die gewählte Sandbox liest ihre HTTP-Regeln neu: Ihre rules.json, ihre Regelwerk-Dateien und die Regeln ihres Projekts, wie sie jetzt sind; die des Administrators und des Sicherheitsmodus bleiben (sandbox-ai rules reload)'},
    'The start is on another host: sandbox-ai rules show there lists its rulesets.': {
        'en': 'The start is on another host: sandbox-ai rules show there lists its rulesets.',
        'de': 'Der Start ist auf einem anderen Host: sandbox-ai rules show dort listet seine Regelwerke.'},
    'This start has no rulesets: its options alone decide what it may do.': {
        'en': 'This start has no rulesets: its options alone decide what it may do.',
        'de': 'Dieser Start hat keine Regelwerke: Allein seine Optionen entscheiden, was er darf.'},
    'What is added or changed here is kept for its later starts.': {
        'en': 'What is added or changed here is kept for its later starts.',
        'de': 'Was hier hinzugefügt oder geändert wird, bleibt für seine späteren Starts.'},
    'defaults: {defaults}': {
        'en': 'defaults: {defaults}',
        'de': 'Vorgaben: {defaults}'},
    '{name} — from {source}': {
        'en': '{name} — from {source}',
        'de': '{name} — aus {source}'},
    'launcher options, e.g. --gui --cpus 4 --allow-host docs.example.org': {
        'en': 'launcher options, e.g. --gui --cpus 4 --allow-host docs.example.org',
        'de': 'Launcher-Optionen, z. B. --gui --cpus 4 --allow-host docs.example.org'},
    'options to take out, e.g. gui allow-host=example.org': {
        'en': 'options to take out, e.g. gui allow-host=example.org',
        'de': 'herauszunehmende Optionen, z. B. gui allow-host=example.org'},
    '{count} HTTP rules': {
        'en': '{count} HTTP rules',
        'de': '{count} HTTP-Regeln'},
    '{path}: inside the workspace {workspace}; the start refuses it (the agent could change its own rules there)': {
        'en': '{path}: inside the workspace {workspace}; the start refuses it (the agent could change its own rules there)',
        'de': '{path}: im Arbeitsordner {workspace}; der Start lehnt sie ab (der Agent könnte dort seine eigenen Regeln ändern)'},
    'Started for {name}: it belongs to that start and is shown below it.': {
        'en': 'Started for {name}: it belongs to that start and is shown below it.',
        'de': 'Für {name} gestartet: Er gehört zu diesem Start und steht unter ihm.'},
    '{name} uses it: it belongs to that start and is shown below it.': {
        'en': '{name} uses it: it belongs to that start and is shown below it.',
        'de': '{name} nutzt ihn: Er gehört zu diesem Start und steht unter ihm.'},
    'It belongs to {name} (as sandbox-ai list shows it) and is shown below it.': {
        'en': 'It belongs to {name} (as sandbox-ai list shows it) and is shown below it.',
        'de': 'Er gehört zu {name} (wie sandbox-ai list es zeigt) und steht unter ihm.'},
    'A helper of {name}: it belongs to that start and is shown below it.': {
        'en': 'A helper of {name}: it belongs to that start and is shown below it.',
        'de': 'Ein Helfer von {name}: Er gehört zu diesem Start und steht unter ihm.'},
    'A member of the team led by {name}, shown below it.': {
        'en': 'A member of the team led by {name}, shown below it.',
        'de': 'Ein Mitglied des Teams, das {name} leitet, darunter gezeigt.'},
    'Shown below {name}, which started at the same time: the sandbox-ai that started it did not record whom it belongs to, so this is a guess.': {
        'en': 'Shown below {name}, which started at the same time: the sandbox-ai that started it did not record whom it belongs to, so this is a guess.',
        'de': 'Unter {name} gezeigt, der zur selben Zeit startete: Das sandbox-ai, das ihn startete, hat nicht vermerkt, zu wem er gehört, daher ist das eine Vermutung.'},
    'These MCP servers belong to no start listed here: started on their own (sandbox-ai mcp start), or the start they were started for ended and none uses them. Stop one when nothing needs it.': {
        'en': 'These MCP servers belong to no start listed here: started on their own (sandbox-ai mcp start), or the start they were started for ended and none uses them. Stop one when nothing needs it.',
        'de': 'Diese MCP-Server gehören zu keinem hier aufgeführten Start: für sich gestartet (sandbox-ai mcp start), oder der Start, für den sie gestartet wurden, endete und keiner nutzt sie. Stoppen Sie einen, wenn nichts ihn braucht.'},
    'Belongs to no start': {
        'en': 'Belongs to no start',
        'de': 'Gehört zu keinem Start'},
    'MCP servers: {count}': {
        'en': 'MCP servers: {count}',
        'de': 'MCP-Server: {count}'},
    'MCP servers that belong to no start: select one of them below to act on it.': {
        'en': 'MCP servers that belong to no start: select one of them below to act on it.',
        'de': 'MCP-Server, die zu keinem Start gehören: Wählen Sie einen darunter, um auf ihn zu wirken.'},
    'An MCP server that belongs to no start that runs: started on its own (sandbox-ai mcp start), or the start it was started for ended.': {
        'en': 'An MCP server that belongs to no start that runs: started on its own (sandbox-ai mcp start), or the start it was started for ended.',
        'de': 'Ein MCP-Server, der zu keinem laufenden Start gehört: für sich gestartet (sandbox-ai mcp start), oder der Start, für den er gestartet wurde, endete.'},
    'belongs to no start': {
        'en': 'belongs to no start',
        'de': 'gehört zu keinem Start'},
    'Belongs to {name}': {
        'en': 'Belongs to {name}',
        'de': 'Gehört zu {name}'},
    'Cut the internet': {
        'en': 'Cut the internet',
        'de': 'Internet kappen'},
    "Only the local network and the host's ports the sandbox may reach stay reachable": {
        'en': "Only the local network and the host's ports the sandbox may reach stay reachable",
        'de': 'Nur das lokale Netz und die Ports des Hosts, die die Sandbox erreichen darf, bleiben erreichbar'},
    'Cut the local network and host ports': {
        'en': 'Cut the local network and host ports',
        'de': 'Lokales Netz und Host-Ports kappen'},
    'Only the internet the sandbox may reach stays reachable': {
        'en': 'Only the internet the sandbox may reach stays reachable',
        'de': 'Nur das Internet, das die Sandbox erreichen darf, bleibt erreichbar'},
    'Only the model API': {
        'en': 'Only the model API',
        'de': 'Nur die Modell-API'},
    "Only its model API stays reachable: its provider's hosts as the start opened them, or its --llm server": {
        'en': "Only its model API stays reachable: its provider's hosts as the start opened them, or its --llm server",
        'de': 'Nur ihre Modell-API bleibt erreichbar: die Hosts ihres Anbieters, wie der Start sie geöffnet hat, oder ihr --llm-Server'},
    'Cut everything': {
        'en': 'Cut everything',
        'de': 'Alles kappen'},
    'Everything is cut, the model API too: the emergency stop': {
        'en': 'Everything is cut, the model API too: the emergency stop',
        'de': 'Alles wird gekappt, auch die Modell-API: der Notaus'},
    'Lift the cut': {
        'en': 'Lift the cut',
        'de': 'Kappung aufheben'},
    'It reaches again what it may reach': {
        'en': 'It reaches again what it may reach',
        'de': 'Sie erreicht wieder, was sie erreichen darf'},
    'internet cut': {
        'en': 'internet cut',
        'de': 'Internet gekappt'},
    'local network cut': {
        'en': 'local network cut',
        'de': 'lokales Netz gekappt'},
    'only the model API': {
        'en': 'only the model API',
        'de': 'nur die Modell-API'},
    'network cut': {
        'en': 'network cut',
        'de': 'Netz gekappt'},
    'Cut the network of every running sandbox at once, the model API too, on this machine and on every host (sandbox-ai net cut --all-runs all); no question. File › Lift every cut… gives it back.': {
        'en': 'Cut the network of every running sandbox at once, the model API too, on this machine and on every host (sandbox-ai net cut --all-runs all); no question. File › Lift every cut… gives it back.',
        'de': 'Das Netz jeder laufenden Sandbox sofort kappen, auch die Modell-API, auf diesem Rechner und auf jedem Host (sandbox-ai net cut --all-runs all); ohne Rückfrage. Datei › Jede Kappung aufheben… gibt es zurück.'},
    # == operator mode: one window for one sandbox (operator_window.py, operator_agents.py; 2026-11-25) ==
    'Attach again': {
        'en': 'Attach again',
        'de': 'Erneut verbinden'},
    'Run the same command in this pane again: {title}': {
        'en': 'Run the same command in this pane again: {title}',
        'de': 'Denselben Befehl erneut in diesem Bereich ausführen: {title}'},
    'Its command has ended (exit status {status}): Attach again opens it anew - after a pause or a stop, once it runs again.': {
        'en': 'Its command has ended (exit status {status}): Attach again opens it anew - after a pause or a stop, once it runs again.',
        'de': 'Sein Befehl ist beendet (Exit-Status {status}): Erneut verbinden öffnet ihn neu - nach einer Pause oder einem Stopp, sobald sie wieder läuft.'},
    '1 question of this sandbox waits.': {
        'en': '1 question of this sandbox waits.',
        'de': '1 Frage dieser Sandbox wartet.'},
    '1 question': {
        'en': '1 question',
        'de': '1 Frage'},
    "Show this sandbox's questions: its Approvals pane ({keys})": {
        'en': "Show this sandbox's questions: its Approvals pane ({keys})",
        'de': 'Die Fragen dieser Sandbox zeigen: ihr Bereich Freigaben ({keys})'},
    'Start it again: what was paused goes on, a stopped session continues its conversation (sandbox-ai session resume)': {
        'en': 'Start it again: what was paused goes on, a stopped session continues its conversation (sandbox-ai session resume)',
        'de': 'Wieder starten: Was pausiert war, läuft weiter, eine gestoppte Sitzung setzt ihr Gespräch fort (`sandbox-ai session resume`)'},
    'Start it again: what was paused goes on, a stopped session continues its conversation': {
        'en': 'Start it again: what was paused goes on, a stopped session continues its conversation',
        'de': 'Wieder starten: Was pausiert war, läuft weiter, eine gestoppte Sitzung setzt ihr Gespräch fort'},
    'Freeze everything in it; Resume goes on where it was': {
        'en': 'Freeze everything in it; Resume goes on where it was',
        'de': 'Alles darin anhalten; Fortsetzen macht dort weiter, wo es war'},
    'End it (asked first); its HOME is kept and Resume starts it again': {
        'en': 'End it (asked first); its HOME is kept and Resume starts it again',
        'de': 'Sie beenden (mit Rückfrage); ihr HOME bleibt, und Fortsetzen startet sie wieder'},
    'Panes': {
        'en': 'Panes',
        'de': 'Bereiche'},
    'Next pane\t{keys}': {
        'en': 'Next pane\t{keys}',
        'de': 'Nächster Bereich\t{keys}'},
    'What it refused': {
        'en': 'What it refused',
        'de': 'Was abgelehnt wurde'},
    "What it was refused and why, its MCP servers' and helpers' too: allow it for this run or always, ask again or deny it for this run (sandbox-ai approvals blocked)": {
        'en': "What it was refused and why, its MCP servers' and helpers' too: allow it for this run or always, ask again or deny it for this run (sandbox-ai approvals blocked)",
        'de': 'Was ihr abgelehnt wurde und warum, auch ihren MCP-Servern und Helfern: für diesen Lauf oder immer erlauben, wieder fragen oder für diesen Lauf ablehnen (sandbox-ai approvals blocked)'},
    "Its supervisor log, the launcher's log, its MCP calls, what it was refused, its approvals' history and the connection log (sandbox-ai logs)": {
        'en': "Its supervisor log, the launcher's log, its MCP calls, what it was refused, its approvals' history and the connection log (sandbox-ai logs)",
        'de': 'Ihr Supervisor-Protokoll, das Protokoll des Launchers, ihre MCP-Aufrufe, was ihr abgelehnt wurde, der Verlauf ihrer Freigaben und das Verbindungsprotokoll (sandbox-ai logs)'},
    'This sandbox asks: a new question': {
        'en': 'This sandbox asks: a new question',
        'de': 'Diese Sandbox fragt: eine neue Frage'},
    '({keys} goes to them)': {
        'en': '({keys} goes to them)',
        'de': '({keys} führt zu ihnen)'},
    'It leads a team now. What to tell its lead is in its task field: Enter sends it.': {
        'en': 'It leads a team now. What to tell its lead is in its task field: Enter sends it.',
        'de': 'Sie leitet jetzt ein Team. Was ihrer Leitung zu sagen ist, steht in deren Aufgabenfeld: Eingabe sendet es.'},
    'Remove agent': {
        'en': 'Remove agent',
        'de': 'Agent entfernen'},
    'Which agent goes? The lead and the others go on.': {
        'en': 'Which agent goes? The lead and the others go on.',
        'de': 'Welcher Agent geht? Die Leitung und die anderen laufen weiter.'},
    'Remove agent…': {
        'en': 'Remove agent…',
        'de': 'Agent entfernen…'},
    'A companion added while it runs, or a helper, taken out again; the lead goes on (sandbox-ai agents remove)': {
        'en': 'A companion added while it runs, or a helper, taken out again; the lead goes on (sandbox-ai agents remove)',
        'de': 'Einen während des Laufs hinzugefügten Begleiter oder einen Helfer wieder herausnehmen; die Leitung läuft weiter (sandbox-ai agents remove)'},
    'No companion or helper to take out.': {
        'en': 'No companion or helper to take out.',
        'de': 'Kein Begleiter oder Helfer zum Herausnehmen.'},
    'Its agent has ended: Remove agent takes it out.': {
        'en': 'Its agent has ended: Remove agent takes it out.',
        'de': 'Sein Agent ist beendet: Agent entfernen nimmt ihn heraus.'},
    'Only a restart gives it: the session started again with {agent} (the agent continues its conversation).': {
        'en': 'Only a restart gives it: the session started again with {agent} (the agent continues its conversation).',
        'de': 'Nur ein Neustart gibt ihn: die Sitzung neu gestartet mit {agent} (der Agent setzt sein Gespräch fort).'},
    'it no longer runs': {
        'en': 'it no longer runs',
        'de': 'sie läuft nicht mehr'},
    'Monitor': {
        'en': 'Monitor',
        'de': 'Monitor'},
    'lead': {
        'en': 'lead',
        'de': 'Leitung'},
    'companion': {
        'en': 'companion',
        'de': 'Begleiter'},
    'helper': {
        'en': 'helper',
        'de': 'Helfer'},
    'Operator: {what}': {
        'en': 'Operator: {what}',
        'de': 'Operator: {what}'},
    'Agent + Shell': {
        'en': 'Agent + Shell',
        'de': 'Agent + Shell'},
    'Agent + Browser': {
        'en': 'Agent + Browser',
        'de': 'Agent + Browser'},
    'Analysis: Agent + Files + Network': {
        'en': 'Analysis: Agent + Files + Network',
        'de': 'Analyse: Agent + Dateien + Netzwerk'},
    'Team: all agents': {
        'en': 'Team: all agents',
        'de': 'Team: alle Agenten'},
    "Only an agent's sandbox has an operator window.": {
        'en': "Only an agent's sandbox has an operator window.",
        'de': 'Nur die Sandbox eines Agenten hat ein Operator-Fenster.'},
    '{agent} ({kind})': {
        'en': '{agent} ({kind})',
        'de': '{agent} ({kind})'},
    '{agent}, {kind} in {name}: {state}': {
        'en': '{agent}, {kind} in {name}: {state}',
        'de': '{agent}, {kind} in {name}: {state}'},
    'Add agent': {
        'en': 'Add agent',
        'de': 'Agent hinzufügen'},
    'mode {mode}': {
        'en': 'mode {mode}',
        'de': 'Modus {mode}'},
    'Open in a terminal window': {
        'en': 'Open in a terminal window',
        'de': 'In einem Terminalfenster öffnen'},
    'Run the same command in a terminal window of the desktop': {
        'en': 'Run the same command in a terminal window of the desktop',
        'de': 'Denselben Befehl in einem Terminalfenster des Desktops ausführen'},
    'Opening its terminal…': {
        'en': 'Opening its terminal…',
        'de': 'Sein Terminal wird geöffnet…'},
    'Answers of {agent}': {
        'en': 'Answers of {agent}',
        'de': 'Antworten von {agent}'},
    "A task's answer comes here.": {
        'en': "A task's answer comes here.",
        'de': 'Die Antwort auf eine Aufgabe erscheint hier.'},
    'Task for {agent}': {
        'en': 'Task for {agent}',
        'de': 'Aufgabe für {agent}'},
    'A task for {agent}; Enter sends it': {
        'en': 'A task for {agent}; Enter sends it',
        'de': 'Eine Aufgabe für {agent}; Eingabe sendet sie'},
    'The sandbox reads its HTTP rules anew (sandbox-ai rules reload)': {
        'en': 'The sandbox reads its HTTP rules anew (sandbox-ai rules reload)',
        'de': 'Die Sandbox liest ihre HTTP-Regeln neu (sandbox-ai rules reload)'},
    'Refused; not asked again in this run (Ctrl+Shift+D, Delete in the list)': {
        'en': 'Refused; not asked again in this run (Ctrl+Shift+D, Delete in the list)',
        'de': 'Abgelehnt; in diesem Lauf nicht erneut gefragt (Strg+Umschalt+D, Entf in der Liste)'},
    'Try again': {
        'en': 'Try again',
        'de': 'Erneut versuchen'},
    'CPU (cores)': {
        'en': 'CPU (cores)',
        'de': 'CPU (Kerne)'},
    'Disk read and write': {
        'en': 'Disk read and write',
        'de': 'Platte lesen und schreiben'},
    'Network: received and sent': {
        'en': 'Network: received and sent',
        'de': 'Netzwerk: empfangen und gesendet'},
    'The sandbox of this window': {
        'en': 'The sandbox of this window',
        'de': 'Die Sandbox dieses Fensters'},
    'Set its security mode while it runs, or with a restart (sandbox-ai mode)': {
        'en': 'Set its security mode while it runs, or with a restart (sandbox-ai mode)',
        'de': 'Ihren Sicherheitsmodus setzen, während sie läuft, oder mit einem Neustart (sandbox-ai mode)'},
    "Cut this sandbox's network at once, with its MCP servers, helpers and team (sandbox-ai net cut); Lift the cut gives back what it may reach": {
        'en': "Cut this sandbox's network at once, with its MCP servers, helpers and team (sandbox-ai net cut); Lift the cut gives back what it may reach",
        'de': 'Das Netzwerk dieser Sandbox sofort kappen, mit ihren MCP-Servern, Helfern und ihrem Team (sandbox-ai net cut); Kappung aufheben gibt zurück, was sie erreichen darf'},
    "Every sandbox's network cut at once, the model API too, here and on every host (Ctrl+Shift+X; File › Lift every cut… gives it back)": {
        'en': "Every sandbox's network cut at once, the model API too, here and on every host (Ctrl+Shift+X; File › Lift every cut… gives it back)",
        'de': 'Das Netzwerk jeder Sandbox sofort gekappt, auch die Modell-API, hier und auf jedem Host (Strg+Umschalt+X; Datei › Jede Kappung aufheben… gibt es zurück)'},
    'Layout': {
        'en': 'Layout',
        'de': 'Anordnung'},
    'A ready layout of the panes, or one pane opened or closed; the panes can also be dragged, split, tabbed and floated - kept for this sandbox': {
        'en': 'A ready layout of the panes, or one pane opened or closed; the panes can also be dragged, split, tabbed and floated - kept for this sandbox',
        'de': 'Eine fertige Anordnung der Bereiche oder ein Bereich geöffnet oder geschlossen; die Bereiche lassen sich auch ziehen, teilen, als Tabs stapeln und lösen - für diese Sandbox gemerkt'},
    'It is not listed in Sessions (yet).': {
        'en': 'It is not listed in Sessions (yet).',
        'de': 'Sie steht (noch) nicht in Sitzungen.'},
    'A task for every agent of this sandbox': {
        'en': 'A task for every agent of this sandbox',
        'de': 'Eine Aufgabe für jeden Agenten dieser Sandbox'},
    'A task for every agent': {
        'en': 'A task for every agent',
        'de': 'Eine Aufgabe für jeden Agenten'},
    'Security': {
        'en': 'Security',
        'de': 'Sicherheit'},
    'Safeguards and canary alarms of this sandbox': {
        'en': 'Safeguards and canary alarms of this sandbox',
        'de': 'Schutzmaßnahmen und Canary-Alarme dieser Sandbox'},
    'Safeguards and canary alarms of this sandbox come here.': {
        'en': 'Safeguards and canary alarms of this sandbox come here.',
        'de': 'Schutzmaßnahmen und Canary-Alarme dieser Sandbox erscheinen hier.'},
    'Resources': {
        'en': 'Resources',
        'de': 'Ressourcen'},
    'Session & evidence': {
        'en': 'Session & evidence',
        'de': 'Sitzung & Belege'},
    'Its agents could not be read ({why}); shown: the agents sandbox-ai list names.': {
        'en': 'Its agents could not be read ({why}); shown: the agents sandbox-ai list names.',
        'de': 'Ihre Agenten konnten nicht gelesen werden ({why}); gezeigt: die Agenten, die sandbox-ai list nennt.'},
    'Make it a team first.': {
        'en': 'Make it a team first.',
        'de': 'Machen Sie zuerst ein Team daraus.'},
    'Its team has no member besides the lead.': {
        'en': 'Its team has no member besides the lead.',
        'de': 'Ihr Team hat kein Mitglied außer der Leitung.'},
    'The task went to {count} agents.': {
        'en': 'The task went to {count} agents.',
        'de': 'Die Aufgabe ging an {count} Agenten.'},
    '{name}: restart with {agent}': {
        'en': '{name}: restart with {agent}',
        'de': '{name}: Neustart mit {agent}'},
    'Make it a team': {
        'en': 'Make it a team',
        'de': 'Ein Team daraus machen'},
    "The team's name (empty: the session's own): 1-20 of a-z, 0-9, '_' and '-'. The session leads it; the task board is attached to it now.": {
        'en': "The team's name (empty: the session's own): 1-20 of a-z, 0-9, '_' and '-'. The session leads it; the task board is attached to it now.",
        'de': "Der Name des Teams (leer: der der Sitzung): 1-20 aus a-z, 0-9, '_' und '-'. Die Sitzung leitet es; das Aufgaben-Board wird ihr jetzt angehängt."},
    'Remove member': {
        'en': 'Remove member',
        'de': 'Mitglied entfernen'},
    'Which member stops? The others go on.': {
        'en': 'Which member stops? The others go on.',
        'de': 'Welches Mitglied endet? Die anderen laufen weiter.'},
    'In this sandbox (live): the same container, workspace, network rules, proxy and approvals': {
        'en': 'In this sandbox (live): the same container, workspace, network rules, proxy and approvals',
        'de': 'In dieser Sandbox (live): derselbe Container, Arbeitsordner, dieselben Netzwerkregeln, derselbe Proxy und dieselben Freigaben'},
    'As a helper in a sandbox of its own: the lead asks it (its MCP tool ask)': {
        'en': 'As a helper in a sandbox of its own: the lead asks it (its MCP tool ask)',
        'de': 'Als Helfer in einer eigenen Sandbox: die Leitung fragt ihn (sein MCP-Werkzeug ask)'},
    'Operator mode': {
        'en': 'Operator mode',
        'de': 'Operator-Modus'},
    '{target} is not among the starts of Sessions.': {
        'en': '{target} is not among the starts of Sessions.',
        'de': '{target} ist nicht unter den Starts in Sitzungen.'},
    'No terminal in the app: {why}': {
        'en': 'No terminal in the app: {why}',
        'de': 'Kein Terminal in der App: {why}'},
    'No terminal in the app now: {why}': {
        'en': 'No terminal in the app now: {why}',
        'de': 'Jetzt kein Terminal in der App: {why}'},
    'team {team}': {
        'en': 'team {team}',
        'de': 'Team {team}'},
    'It has no terminal here to type the task into.': {
        'en': 'It has no terminal here to type the task into.',
        'de': 'Er hat hier kein Terminal, in das die Aufgabe getippt werden kann.'},
    'This agent takes no task from here.': {
        'en': 'This agent takes no task from here.',
        'de': 'Dieser Agent nimmt von hier keine Aufgabe an.'},
    '{count} questions of this sandbox wait.': {
        'en': '{count} questions of this sandbox wait.',
        'de': '{count} Fragen dieser Sandbox warten.'},
    'No question of this sandbox waits.': {
        'en': 'No question of this sandbox waits.',
        'de': 'Keine Frage dieser Sandbox wartet.'},
    'It is not among what runs there now.': {
        'en': 'It is not among what runs there now.',
        'de': 'Sie ist nicht unter dem, was dort jetzt läuft.'},
    '{count} samples': {
        'en': '{count} samples',
        'de': '{count} Messpunkte'},
    'Add agent…': {
        'en': 'Add agent…',
        'de': 'Agent hinzufügen…'},
    'Another agent for this sandbox now: in this sandbox (a companion, live: the same rules, workspace and proxy; the agent must be in its image) or as a helper in a sandbox of its own': {
        'en': 'Another agent for this sandbox now: in this sandbox (a companion, live: the same rules, workspace and proxy; the agent must be in its image) or as a helper in a sandbox of its own',
        'de': 'Jetzt ein weiterer Agent für diese Sandbox: in dieser Sandbox (ein Begleiter, live: dieselben Regeln, derselbe Arbeitsordner und Proxy; der Agent muss in ihrem Image sein) oder als Helfer in einer eigenen Sandbox'},
    'Make it a team…': {
        'en': 'Make it a team…',
        'de': 'Ein Team daraus machen…'},
    "This session becomes a team's lead without a restart: the task board attached, then members added (sandbox-ai team from-session)": {
        'en': "This session becomes a team's lead without a restart: the task board attached, then members added (sandbox-ai team from-session)",
        'de': 'Diese Sitzung wird ohne Neustart die Leitung eines Teams: das Aufgaben-Board angehängt, dann Mitglieder hinzugefügt (`sandbox-ai team from-session`)'},
    'Add member…': {
        'en': 'Add member…',
        'de': 'Mitglied hinzufügen…'},
    "A member of this session's team, in a sandbox of its own on the same workspace (sandbox-ai team add-member)": {
        'en': "A member of this session's team, in a sandbox of its own on the same workspace (sandbox-ai team add-member)",
        'de': 'Ein Mitglied des Teams dieser Sitzung, in einer eigenen Sandbox auf demselben Arbeitsordner (sandbox-ai team add-member)'},
    'Remove member…': {
        'en': 'Remove member…',
        'de': 'Mitglied entfernen…'},
    'Stop one member of the team; the others go on (sandbox-ai team remove-member)': {
        'en': 'Stop one member of the team; the others go on (sandbox-ai team remove-member)',
        'de': 'Ein Mitglied des Teams beenden; die anderen laufen weiter (sandbox-ai team remove-member)'},
    'Send to all': {
        'en': 'Send to all',
        'de': 'An alle senden'},
    "The task to each agent that takes one: typed into the lead's terminal, a companion's one-shot run, a member's task on the team's task board": {
        'en': "The task to each agent that takes one: typed into the lead's terminal, a companion's one-shot run, a member's task on the team's task board",
        'de': 'Die Aufgabe an jeden Agenten, der eine annimmt: in das Terminal der Leitung getippt, als Einmal-Lauf eines Begleiters, als Aufgabe eines Mitglieds auf dem Aufgaben-Board'},
    "This sandbox's folders in a pane: copy in and out, edit, search": {
        'en': "This sandbox's folders in a pane: copy in and out, edit, search",
        'de': 'Die Ordner dieser Sandbox in einem Bereich: hinein- und herauskopieren, bearbeiten, suchen'},
    'What it may reach': {
        'en': 'What it may reach',
        'de': 'Was sie erreichen darf'},
    'What it may reach now and why, with Revoke… and Untaint… (sandbox-ai net show)': {
        'en': 'What it may reach now and why, with Revoke… and Untaint… (sandbox-ai net show)',
        'de': 'Was sie jetzt erreichen darf und warum, mit Zurücknehmen… und Taint aufheben… (sandbox-ai net show)'},
    "This sandbox's open questions; Ctrl+Enter, Ctrl+Shift+Enter, Ctrl+Shift+A and Delete answer in their pane": {
        'en': "This sandbox's open questions; Ctrl+Enter, Ctrl+Shift+Enter, Ctrl+Shift+A and Delete answer in their pane",
        'de': 'Die offenen Fragen dieser Sandbox; Strg+Eingabe, Strg+Umschalt+Eingabe, Strg+Umschalt+A und Entf antworten in ihrem Bereich'},
    'Its browser': {
        'en': 'Its browser',
        'de': 'Ihr Browser'},
    "The sandbox's own browser (--browser) in a pane": {
        'en': "The sandbox's own browser (--browser) in a pane",
        'de': 'Der eigene Browser der Sandbox (--browser) in einem Bereich'},
    'Security mode…': {
        'en': 'Security mode…',
        'de': 'Sicherheitsmodus…'},
    'Its security mode now, changed while it runs or with a restart': {
        'en': 'Its security mode now, changed while it runs or with a restart',
        'de': 'Ihr Sicherheitsmodus jetzt, geändert, während sie läuft, oder mit einem Neustart'},
    'Kill switch…': {
        'en': 'Kill switch…',
        'de': 'Kill-Switch…'},
    "Cut this sandbox's network at once": {
        'en': "Cut this sandbox's network at once",
        'de': 'Das Netzwerk dieser Sandbox sofort kappen'},
    'A device, a workspace, an MCP server, a toolchain, skills or plugins for it now': {
        'en': 'A device, a workspace, an MCP server, a toolchain, skills or plugins for it now',
        'de': 'Ein Gerät, ein Arbeitsordner, ein MCP-Server, eine Toolchain, Skills oder Plugins für sie, jetzt'},
    'Take out what was added during the run': {
        'en': 'Take out what was added during the run',
        'de': 'Herausnehmen, was während des Laufs hinzugefügt wurde'},
    "The connection proxy's log of this sandbox, following on": {
        'en': "The connection proxy's log of this sandbox, following on",
        'de': 'Das Protokoll des Verbindungs-Proxys dieser Sandbox, fortlaufend'},
    'Its CPU, memory, disk and network over the last minutes (sandbox-ai top)': {
        'en': 'Its CPU, memory, disk and network over the last minutes (sandbox-ai top)',
        'de': 'Ihre CPU, ihr Speicher, ihre Platte und ihr Netzwerk über die letzten Minuten (sandbox-ai top)'},
    "A shell of yours in the sandbox under exactly the agent's rules (sandbox-ai shell)": {
        'en': "A shell of yours in the sandbox under exactly the agent's rules (sandbox-ai shell)",
        'de': 'Eine Shell für Sie in der Sandbox, unter genau den Regeln des Agenten (sandbox-ai shell)'},
    'This sandbox-ai has no such action.': {
        'en': 'This sandbox-ai has no such action.',
        'de': 'Dieses sandbox-ai hat keine solche Aktion.'},
    'Mode: {mode} · {state}': {
        'en': 'Mode: {mode} · {state}',
        'de': 'Modus: {mode} · {state}'},
    'It leads a team already.': {
        'en': 'It leads a team already.',
        'de': 'Sie leitet bereits ein Team.'},
    'Only a running session can become a team.': {
        'en': 'Only a running session can become a team.',
        'de': 'Nur eine laufende Sitzung kann ein Team werden.'},
    'Restart with the team image': {
        'en': 'Restart with the team image',
        'de': 'Mit dem Team-Image neu starten'},
    '{count} questions': {
        'en': '{count} questions',
        'de': '{count} Rückfragen'},
    'No question': {
        'en': 'No question',
        'de': 'Keine Frage'},
    'Open questions ({count})': {
        'en': 'Open questions ({count})',
        'de': 'Offene Fragen ({count})'},
    'This sandbox asks: {count} new questions': {
        'en': 'This sandbox asks: {count} new questions',
        'de': 'Diese Sandbox fragt: {count} neue Fragen'},
    'Add member to the team': {
        'en': 'Add member to the team',
        'de': 'Mitglied zum Team hinzufügen'},
    'Add agent to {name}': {
        'en': 'Add agent to {name}',
        'de': 'Agent zu {name} hinzufügen'},
    'Add member': {
        'en': 'Add member',
        'de': 'Mitglied hinzufügen'},
    'Its terminal is not open yet: try again in a moment.': {
        'en': 'Its terminal is not open yet: try again in a moment.',
        'de': 'Sein Terminal ist noch nicht offen: Versuchen Sie es gleich noch einmal.'},
    'Limit': {
        'en': 'Limit',
        'de': 'Grenze'},
    'Disk': {
        'en': 'Disk',
        'de': 'Platte'},
    'Not now.': {
        'en': 'Not now.',
        'de': 'Jetzt nicht.'},
    'It has no terminal of its own: give it a task below (its one-shot run in this sandbox), or type it in the Shell pane.': {
        'en': 'It has no terminal of its own: give it a task below (its one-shot run in this sandbox), or type it in the Shell pane.',
        'de': 'Er hat kein eigenes Terminal: Geben Sie ihm unten eine Aufgabe (sein Einmal-Lauf in dieser Sandbox) oder tippen Sie sie im Bereich Shell.'},
    '{name} is not listed in Sessions (yet).': {
        'en': '{name} is not listed in Sessions (yet).',
        'de': '{name} steht (noch) nicht in Sitzungen.'},
    'Open its pane: its terminal and a task field ({name}, {state})': {
        'en': 'Open its pane: its terminal and a task field ({name}, {state})',
        'de': 'Seinen Bereich öffnen: sein Terminal und ein Aufgabenfeld ({name}, {state})'},
    'No answer (exit status {status}): {why}': {
        'en': 'No answer (exit status {status}): {why}',
        'de': 'Keine Antwort (Exit-Status {status}): {why}'},
    'Only a kept start (a session) can be started again with it.': {
        'en': 'Only a kept start (a session) can be started again with it.',
        'de': 'Nur ein aufbewahrter Start (eine Sitzung) kann damit neu gestartet werden.'},
    'Restart it now with the team image?': {
        'en': 'Restart it now with the team image?',
        'de': 'Jetzt mit dem Team-Image neu starten?'},
    '{agent} works in this sandbox now.': {
        'en': '{agent} works in this sandbox now.',
        'de': '{agent} arbeitet jetzt in dieser Sandbox.'},
    '{agent} helps as a helper now (its own sandbox).': {
        'en': '{agent} helps as a helper now (its own sandbox).',
        'de': '{agent} hilft jetzt als Helfer (seine eigene Sandbox).'},
    "A member works in a sandbox of its own on the team's workspace and takes its tasks from the team's task board.": {
        'en': "A member works in a sandbox of its own on the team's workspace and takes its tasks from the team's task board.",
        'de': 'Ein Mitglied arbeitet in einer eigenen Sandbox auf dem Arbeitsordner des Teams und nimmt seine Aufgaben vom Aufgaben-Board.'},
    "The agent gets its own login as --with gives it, telemetry off, and the sandbox's rules.": {
        'en': "The agent gets its own login as --with gives it, telemetry off, and the sandbox's rules.",
        'de': 'Der Agent bekommt seine eigene Anmeldung, wie --with sie gibt, Telemetrie aus, und die Regeln der Sandbox.'},
    'Warnings: {list}': {
        'en': 'Warnings: {list}',
        'de': 'Warnungen: {list}'},
    'cut: {mode}': {
        'en': 'cut: {mode}',
        'de': 'gekappt: {mode}'},
    'Posted on the task board of team {team}.': {
        'en': 'Posted on the task board of team {team}.',
        'de': 'Auf das Aufgaben-Board des Teams {team} gestellt.'},
    'Not posted: {why}': {
        'en': 'Not posted: {why}',
        'de': 'Nicht gestellt: {why}'},
    'It leads a team now.': {
        'en': 'It leads a team now.',
        'de': 'Sie leitet jetzt ein Team.'},
    'Only while it runs.': {
        'en': 'Only while it runs.',
        'de': 'Nur während sie läuft.'},
    '{agent} is a member of team {team} now.': {
        'en': '{agent} is a member of team {team} now.',
        'de': '{agent} ist jetzt Mitglied des Teams {team}.'},
    'The sandbox-ai on {host} does not have this yet: update it (Hosts › Update sandbox-ai, or sandbox-ai hosts update {host}).': {
        'en': 'The sandbox-ai on {host} does not have this yet: update it (Hosts › Update sandbox-ai, or sandbox-ai hosts update {host}).',
        'de': 'Das sandbox-ai auf {host} hat das noch nicht: Aktualisieren Sie es (Hosts › sandbox-ai aktualisieren, oder sandbox-ai hosts update {host}).'},
    'here': {
        'en': 'here',
        'de': 'hier'},
    'The sandbox-ai here does not have this yet: update it.': {
        'en': 'The sandbox-ai here does not have this yet: update it.',
        'de': 'Das sandbox-ai hier hat das noch nicht: Aktualisieren Sie es.'},
    'Not a valid {what}: {value}': {
        'en': 'Not a valid {what}: {value}',
        'de': 'Kein gültiger Wert für {what}: {value}'},
    'Not an agent of sandbox-ai: {value}': {
        'en': 'Not an agent of sandbox-ai: {value}',
        'de': 'Kein Agent von sandbox-ai: {value}'},
    'start': {
        'en': 'start',
        'de': 'Start'},
    "{agent} is this sandbox's lead already.": {
        'en': "{agent} is this sandbox's lead already.",
        'de': '{agent} ist bereits die Leitung dieser Sandbox.'},
    '{agent} works in this sandbox already.': {
        'en': '{agent} works in this sandbox already.',
        'de': '{agent} arbeitet bereits in dieser Sandbox.'},
    'OpenCode and OpenCode 2 read the same folders of the HOME: one of them per sandbox. Add the other as a helper (a sandbox of its own).': {
        'en': 'OpenCode and OpenCode 2 read the same folders of the HOME: one of them per sandbox. Add the other as a helper (a sandbox of its own).',
        'de': 'OpenCode und OpenCode 2 lesen dieselben Ordner des HOME: einer von beiden pro Sandbox. Fügen Sie den anderen als Helfer hinzu (eine eigene Sandbox).'},
    "{agent} is not in this sandbox's image. Started again with the team image (resume --restart --with {agent}), the agent continues its conversation and {agent} is there.": {
        'en': "{agent} is not in this sandbox's image. Started again with the team image (resume --restart --with {agent}), the agent continues its conversation and {agent} is there.",
        'de': '{agent} ist nicht im Image dieser Sandbox. Mit dem Team-Image neu gestartet (resume --restart --with {agent}) setzt der Agent sein Gespräch fort und {agent} ist da.'},
    'An empty task.': {
        'en': 'An empty task.',
        'de': 'Eine leere Aufgabe.'},
    'Not a sandbox: {target} (NAME or NAME@HOST)': {
        'en': 'Not a sandbox: {target} (NAME or NAME@HOST)',
        'de': 'Keine Sandbox: {target} (NAME oder NAME@HOST)'},
    'team name': {
        'en': 'team name',
        'de': 'Teamname'},
    "A helper answers its lead's questions (its MCP tool ask): give the task to the lead.": {
        'en': "A helper answers its lead's questions (its MCP tool ask): give the task to the lead.",
        'de': 'Ein Helfer beantwortet die Fragen seiner Leitung (sein MCP-Werkzeug ask): Geben Sie die Aufgabe der Leitung.'},
    'Its team is not known here.': {
        'en': 'Its team is not known here.',
        'de': 'Sein Team ist hier nicht bekannt.'},
    'Adding agents while it runs needs a newer sandbox-ai {where}: update it. Shown until then: the agents sandbox-ai list names.': {
        'en': 'Adding agents while it runs needs a newer sandbox-ai {where}: update it. Shown until then: the agents sandbox-ai list names.',
        'de': 'Agenten während des Laufs hinzuzufügen braucht ein neueres sandbox-ai {where}: Aktualisieren Sie es. Bis dahin gezeigt: die Agenten, die sandbox-ai list nennt.'},
    'Open a window for this sandbox alone: its agents, shell, browser, files, network, questions and kill switch in panes you arrange': {
        'en': 'Open a window for this sandbox alone: its agents, shell, browser, files, network, questions and kill switch in panes you arrange',
        'de': 'Ein Fenster nur für diese Sandbox öffnen: ihre Agenten, Shell, Browser, Dateien, Netzwerk, Fragen und Kill-Switch in Bereichen, die Sie anordnen'},
    'No sandbox runs this project now: start it first.': {
        'en': 'No sandbox runs this project now: start it first.',
        'de': 'Keine Sandbox lässt dieses Projekt jetzt laufen: Starten Sie sie zuerst.'},
    'No sandbox runs': {
        'en': 'No sandbox runs',
        'de': 'Keine Sandbox läuft'},
    'The sandbox that runs this project now, in a window of its own': {
        'en': 'The sandbox that runs this project now, in a window of its own',
        'de': 'Die Sandbox, die dieses Projekt jetzt laufen lässt, in einem eigenen Fenster'},
    'Kill switch': {
        'en': 'Kill switch',
        'de': 'Kill-Switch'},
    'This sandbox-ai has no kill switch (sandbox-ai net cut came with 0.1.94): update it.': {
        'en': 'This sandbox-ai has no kill switch (sandbox-ai net cut came with 0.1.94): update it.',
        'de': 'Dieses sandbox-ai hat keinen Kill-Switch (sandbox-ai net cut kam mit 0.1.94): Aktualisieren Sie es.'},
    'Cut the network of the selected sandboxes at once, also of several, with their MCP servers, helpers and team (sandbox-ai net cut); Lift the cut gives back what they may reach': {
        'en': 'Cut the network of the selected sandboxes at once, also of several, with their MCP servers, helpers and team (sandbox-ai net cut); Lift the cut gives back what they may reach',
        'de': 'Das Netz der gewählten Sandboxen sofort kappen, auch mehrerer, mit ihren MCP-Servern, Helfern und ihrem Team (sandbox-ai net cut); Kappung aufheben gibt zurück, was sie erreichen dürfen'},
    'Kill switch: {mode}': {
        'en': 'Kill switch: {mode}',
        'de': 'Kill-Switch: {mode}'},
    "None of the selected starts runs: only a running sandbox's network can be cut.": {
        'en': "None of the selected starts runs: only a running sandbox's network can be cut.",
        'de': 'Keiner der gewählten Starts läuft: Nur das Netz einer laufenden Sandbox lässt sich kappen.'},
    '{names}: {what}.': {
        'en': '{names}: {what}.',
        'de': '{names}: {what}.'},
    'Kill switch › Lift the cut gives it back.': {
        'en': 'Kill switch › Lift the cut gives it back.',
        'de': 'Kill-Switch › Kappung aufheben gibt es zurück.'},
    '{state}, {cut}': {
        'en': '{state}, {cut}',
        'de': '{state}, {cut}'},
    'Its network is cut by the kill switch ({mode}): {what}. Kill switch › Lift the cut gives it back.': {
        'en': 'Its network is cut by the kill switch ({mode}): {what}. Kill switch › Lift the cut gives it back.',
        'de': 'Ihr Netz ist durch den Kill-Switch gekappt ({mode}): {what}. Kill-Switch › Kappung aufheben gibt es zurück.'},
    "Emergency stop: cut every sandbox's network": {
        'en': "Emergency stop: cut every sandbox's network",
        'de': 'Notaus: das Netz jeder Sandbox kappen'},
    'Lift every cut': {
        'en': 'Lift every cut',
        'de': 'Jede Kappung aufheben'},
    'Lift every cut…': {
        'en': 'Lift every cut…',
        'de': 'Jede Kappung aufheben…'},
    'Emergency stop': {
        'en': 'Emergency stop',
        'de': 'Notaus'},
    "Emergency stop: every sandbox's network is cut": {
        'en': "Emergency stop: every sandbox's network is cut",
        'de': 'Notaus: Das Netz jeder Sandbox ist gekappt'},
    'Every cut lifted': {
        'en': 'Every cut lifted',
        'de': 'Jede Kappung aufgehoben'},
    'It could not be done: {error}': {
        'en': 'It could not be done: {error}',
        'de': 'Nicht möglich: {error}'},
    'Cut: {names}.': {
        'en': 'Cut: {names}.',
        'de': 'Gekappt: {names}.'},
    'No sandbox runs.': {
        'en': 'No sandbox runs.',
        'de': 'Keine Sandbox läuft.'},
    'Lifted: {names}.': {
        'en': 'Lifted: {names}.',
        'de': 'Aufgehoben: {names}.'},
    'Not cut:': {
        'en': 'Not cut:',
        'de': 'Nicht gekappt:'},
    'Not lifted:': {
        'en': 'Not lifted:',
        'de': 'Nicht aufgehoben:'},
    'To lift it: File › Lift every cut…, Kill switch › Lift the cut on the Sessions page, or sandbox-ai net cut --all-runs off.': {
        'en': 'To lift it: File › Lift every cut…, Kill switch › Lift the cut on the Sessions page, or sandbox-ai net cut --all-runs off.',
        'de': 'Zum Aufheben: Datei › Jede Kappung aufheben…, Kill-Switch › Kappung aufheben auf der Seite Sitzungen, oder sandbox-ai net cut --all-runs off.'},
    'Show the sandboxes': {
        'en': 'Show the sandboxes',
        'de': 'Die Sandboxen zeigen'},
    # == reports (reports.py, the Sandboxes and Statistics pages): sandbox-ai report ==
    'Report': {
        'en': 'Report',
        'de': 'Bericht'},
    'Report…': {
        'en': 'Report…',
        'de': 'Bericht…'},
    'One report of the selected starts, running or stopped, with their MCP servers, helpers and team: statistics, every destination and why it was allowed or refused, and a security report of what was not allowed - as PDF, HTML or Markdown (sandbox-ai report)': {
        'en': 'One report of the selected starts, running or stopped, with their MCP servers, helpers and team: statistics, every destination and why it was allowed or refused, and a security report of what was not allowed - as PDF, HTML or Markdown (sandbox-ai report)',
        'de': 'Ein Bericht über die gewählten Starts, laufend oder gestoppt, mit ihren MCP-Servern, Helfern und ihrem Team: Statistik, jedes Ziel und warum es erlaubt oder abgelehnt wurde, und ein Sicherheitsbericht über das, was nicht erlaubt war - als PDF, HTML oder Markdown (sandbox-ai report)'},
    'One report of every run of this log folder: statistics, every destination and why it was allowed or refused, and a security report of what was not allowed - as PDF, HTML or Markdown (sandbox-ai report --log-dir)': {
        'en': 'One report of every run of this log folder: statistics, every destination and why it was allowed or refused, and a security report of what was not allowed - as PDF, HTML or Markdown (sandbox-ai report --log-dir)',
        'de': 'Ein Bericht über jeden Lauf dieses Protokollordners: Statistik, jedes Ziel und warum es erlaubt oder abgelehnt wurde, und ein Sicherheitsbericht über das, was nicht erlaubt war - als PDF, HTML oder Markdown (sandbox-ai report --log-dir)'},
    "Only for this machine's logs: on {host}, sandbox-ai report there writes it.": {
        'en': "Only for this machine's logs: on {host}, sandbox-ai report there writes it.",
        'de': 'Nur für die Protokolle dieses Rechners: auf {host} schreibt ihn sandbox-ai report dort.'},
    'This sandbox-ai writes no reports yet: update it (sandbox-ai update).': {
        'en': 'This sandbox-ai writes no reports yet: update it (sandbox-ai update).',
        'de': 'Dieses sandbox-ai schreibt noch keine Berichte: Aktualisieren Sie es (sandbox-ai update).'},
    '{count} starts': {
        'en': '{count} starts',
        'de': '{count} Starts'},
    'A report of {names}: each with all its runs, running or stopped.': {
        'en': 'A report of {names}: each with all its runs, running or stopped.',
        'de': 'Ein Bericht über {names}: jeweils mit allen Läufen, laufend oder gestoppt.'},
    'A report of every run that logged into {path}.': {
        'en': 'A report of every run that logged into {path}.',
        'de': 'Ein Bericht über jeden Lauf, der in {path} protokolliert hat.'},
    'PDF: bookmarks and links, to print or pass on': {
        'en': 'PDF: bookmarks and links, to print or pass on',
        'de': 'PDF: Lesezeichen und Links, zum Drucken oder Weitergeben'},
    'HTML: one page for a browser, light and dark': {
        'en': 'HTML: one page for a browser, light and dark',
        'de': 'HTML: eine Seite für den Browser, hell und dunkel'},
    'Markdown: text with links, for notes and tickets': {
        'en': 'Markdown: text with links, for notes and tickets',
        'de': 'Markdown: Text mit Links, für Notizen und Tickets'},
    'Format': {
        'en': 'Format',
        'de': 'Format'},
    'Choose the file': {
        'en': 'Choose the file',
        'de': 'Die Datei wählen'},
    'From when': {
        'en': 'From when',
        'de': 'Ab wann'},
    'everything recorded (or: 2h, 3d, 2026-11-10, 14:30)': {
        'en': 'everything recorded (or: 2h, 3d, 2026-11-10, 14:30)',
        'de': 'alles Aufgezeichnete (oder: 2h, 3d, 2026-11-10, 14:30)'},
    'With its MCP servers, helpers and team': {
        'en': 'With its MCP servers, helpers and team',
        'de': 'Mit seinen MCP-Servern, Helfern und seinem Team'},
    'Open it when it is written': {
        'en': 'Open it when it is written',
        'de': 'Öffnen, sobald er geschrieben ist'},
    'The report holds no secret, but it names hosts, paths and commands of the runs: share it with care.': {
        'en': 'The report holds no secret, but it names hosts, paths and commands of the runs: share it with care.',
        'de': 'Der Bericht enthält keine Geheimnisse, nennt aber Hosts, Pfade und Befehle der Läufe: Geben Sie ihn mit Bedacht weiter.'},
    'Write the report': {
        'en': 'Write the report',
        'de': 'Den Bericht schreiben'},
    'Save the report': {
        'en': 'Save the report',
        'de': 'Den Bericht speichern'},
    'Report of {name}': {
        'en': 'Report of {name}',
        'de': 'Bericht über {name}'},
    'Not a file in an existing folder: {path}': {
        'en': 'Not a file in an existing folder: {path}',
        'de': 'Keine Datei in einem vorhandenen Ordner: {path}'},
    'The report was not written: {error}': {
        'en': 'The report was not written: {error}',
        'de': 'Der Bericht wurde nicht geschrieben: {error}'},
    'Written to {path}.': {
        'en': 'Written to {path}.',
        'de': 'Geschrieben nach {path}.'},
    'Lift every cut, on this machine and on every host? Every sandbox reaches again what it may reach, also those you cut one by one.': {
        'en': 'Lift every cut, on this machine and on every host? Every sandbox reaches again what it may reach, also those you cut one by one.',
        'de': 'Jede Kappung aufheben, auf diesem Rechner und auf jedem Host? Jede Sandbox erreicht wieder, was sie erreichen darf, auch die, die Sie einzeln gekappt haben.'},
    # == the Approvals page: which sandbox it is about, Blocked (what was refused, why, what to do), Allowed now (approvals_sections.py) ==
    '(the kill switch cuts them now: {mode})': {
        'en': '(the kill switch cuts them now: {mode})',
        'de': '(der Kill-Switch kappt sie gerade: {mode})'},
    'A decoy file was touched: nothing legitimate uses it. The sandbox waits for you.': {
        'en': 'A decoy file was touched: nothing legitimate uses it. The sandbox waits for you.',
        'de': 'Eine Köderdatei wurde berührt: Nichts Legitimes benutzt sie. Die Sandbox wartet auf Sie.'},
    'All reasons': {
        'en': 'All reasons',
        'de': 'Alle Gründe'},
    'All running sandboxes': {
        'en': 'All running sandboxes',
        'de': 'Alle laufenden Sandboxen'},
    'All running sandboxes ({count})': {
        'en': 'All running sandboxes ({count})',
        'de': 'Alle laufenden Sandboxen ({count})'},
    'Allow always': {
        'en': 'Allow always',
        'de': 'Immer erlauben'},
    'Allow always for this project?': {
        'en': 'Allow always for this project?',
        'de': 'Für dieses Projekt immer erlauben?'},
    'Allow for this run': {
        'en': 'Allow for this run',
        'de': 'Für diesen Lauf erlauben'},
    'Allow for this run?': {
        'en': 'Allow for this run?',
        'de': 'Für diesen Lauf erlauben?'},
    'Allowed now': {
        'en': 'Allowed now',
        'de': 'Jetzt erlaubt'},
    'Allowed or blocked always, per project: the next starts keep to it': {
        'en': 'Allowed or blocked always, per project: the next starts keep to it',
        'de': 'Immer erlaubt oder gesperrt, je Projekt: Die nächsten Starts halten sich daran'},
    'Ask again': {
        'en': 'Ask again',
        'de': 'Wieder fragen'},
    'Asked because rule {rule} of the ruleset {ruleset} asks before it. The network settings do not change that.': {
        'en': 'Asked because rule {rule} of the ruleset {ruleset} asks before it. The network settings do not change that.',
        'de': 'Gefragt, weil Regel {rule} des Regelwerks {ruleset} vorher fragt. Die Netzwerk-Einstellungen ändern daran nichts.'},
    'Asked because the privacy check found warnings in what is pushed.': {
        'en': 'Asked because the privacy check found warnings in what is pushed.',
        'de': 'Gefragt, weil die Datenschutzprüfung im Gepushten Warnungen fand.'},
    # == a tool call's arguments in full, on the Approvals page and in the Questions window (pages.ArgumentsBox) ==
    "The call's arguments in full": {
        'en': "The call's arguments in full",
        'de': 'Die Argumente des Aufrufs vollständig'},
    'Show the arguments in full': {
        'en': 'Show the arguments in full',
        'de': 'Argumente vollständig zeigen'},
    'Hide the arguments': {
        'en': 'Hide the arguments',
        'de': 'Argumente ausblenden'},
    'As the call will send them (pretty-printed JSON; credentials redacted).': {
        'en': 'As the call will send them (pretty-printed JSON; credentials redacted).',
        'de': 'So, wie der Aufruf sie senden wird (formatiertes JSON; Zugangsdaten geschwärzt).'},
    "The write's diff in full, as it will be written (nothing redacted).": {
        'en': "The write's diff in full, as it will be written (nothing redacted).",
        'de': 'Der Diff des Schreibens vollständig, so, wie geschrieben wird (nichts geschwärzt).'},
    'What the call moves across the bridge, in full (nothing redacted).': {
        'en': 'What the call moves across the bridge, in full (nothing redacted).',
        'de': 'Was der Aufruf über die Brücke bringt, vollständig (nichts geschwärzt).'},
    'Show the diff in full': {
        'en': 'Show the diff in full',
        'de': 'Diff vollständig zeigen'},
    'Hide the diff': {
        'en': 'Hide the diff',
        'de': 'Diff ausblenden'},
    'Show it in full': {
        'en': 'Show it in full',
        'de': 'Vollständig zeigen'},
    'Hide it': {
        'en': 'Hide it',
        'de': 'Ausblenden'},
    'call the MCP tool {tool} of {server} (arguments shortened here: in full below) with {arguments} ({rule})': {
        'en': 'call the MCP tool {tool} of {server} (arguments shortened here: in full below) with {arguments} ({rule})',
        'de': 'das MCP-Werkzeug {tool} von {server} (Argumente hier gekürzt: vollständig darunter) mit {arguments} '
              'aufrufen ({rule})'},
    "The question's line shows them shortened.": {
        'en': "The question's line shows them shortened.",
        'de': 'Die Zeile der Frage zeigt sie gekürzt.'},
    "Asked because the sandbox's network settings do not allow it.": {
        'en': "Asked because the sandbox's network settings do not allow it.",
        'de': 'Gefragt, weil die Netzwerk-Einstellungen der Sandbox es nicht erlauben.'},
    'Blocked': {
        'en': 'Blocked',
        'de': 'Gesperrt'},
    'Blocked always': {
        'en': 'Blocked always',
        'de': 'Immer gesperrt'},
    "Blocked and Allowed now show this sandbox: the active tab's (it follows the tabs), another one that runs, or all of them": {
        'en': "Blocked and Allowed now show this sandbox: the active tab's (it follows the tabs), another one that runs, or all of them",
        'de': 'Gesperrt und Jetzt erlaubt zeigen diese Sandbox: die des aktiven Tabs (folgt den Tabs), eine andere laufende oder alle'},
    'Cannot read it: {error}': {
        'en': 'Cannot read it: {error}',
        'de': 'Nicht lesbar: {error}'},
    'Cannot read what was refused: {error}': {
        'en': 'Cannot read what was refused: {error}',
        'de': 'Was abgelehnt wurde, ist nicht lesbar: {error}'},
    'Choose one running sandbox above to see what it may reach.': {
        'en': 'Choose one running sandbox above to see what it may reach.',
        'de': 'Wählen Sie oben eine laufende Sandbox, um zu sehen, was sie erreichen darf.'},
    'Choose what to revoke first.': {
        'en': 'Choose what to revoke first.',
        'de': 'Wählen Sie zuerst, was zurückgenommen werden soll.'},
    'Choose what was refused first.': {
        'en': 'Choose what was refused first.',
        'de': 'Wählen Sie zuerst etwas Abgelehntes.'},
    'DNS (lookups)': {
        'en': 'DNS (lookups)',
        'de': 'DNS (Namensauflösung)'},
    'Denied by a ruleset': {
        'en': 'Denied by a ruleset',
        'de': 'Von einem Regelwerk verweigert'},
    'Denied by you': {
        'en': 'Denied by you',
        'de': 'Von Ihnen verweigert'},
    'Destination': {
        'en': 'Destination',
        'de': 'Ziel'},
    'Forget what this run decided: its next try is asked again': {
        'en': 'Forget what this run decided: its next try is asked again',
        'de': 'Vergessen, was dieser Lauf entschieden hat: Bei seinem nächsten Versuch wird wieder gefragt'},
    'HTTPS (port 443)': {
        'en': 'HTTPS (port 443)',
        'de': 'HTTPS (Port 443)'},
    'How the sandbox runs': {
        'en': 'How the sandbox runs',
        'de': 'Wie die Sandbox läuft'},
    'It was asked about, and nobody answered in time. That try failed; the question stays open, and its answer counts for the next try.': {
        'en': 'It was asked about, and nobody answered in time. That try failed; the question stays open, and its answer counts for the next try.',
        'de': 'Es wurde gefragt, und niemand hat rechtzeitig geantwortet. Dieser Versuch schlug fehl; die Frage bleibt offen, und ihre Antwort gilt für den nächsten Versuch.'},
    'Kept for this project: a destination in its .sandbox-ai.json, a request as an exception in a ruleset of yours (shown before it is written)': {
        'en': 'Kept for this project: a destination in its .sandbox-ai.json, a request as an exception in a ruleset of yours (shown before it is written)',
        'de': 'Für dieses Projekt behalten: ein Ziel in seiner .sandbox-ai.json, eine Anfrage als Ausnahme in einem Ihrer Regelwerke (wird gezeigt, bevor es geschrieben wird)'},
    'Names': {
        'en': 'Names',
        'de': 'Namen'},
    'No sandbox runs: nothing to show.': {
        'en': 'No sandbox runs: nothing to show.',
        'de': 'Keine Sandbox läuft: nichts zu zeigen.'},
    'Not allowed by the network settings': {
        'en': 'Not allowed by the network settings',
        'de': 'Von den Netzwerk-Einstellungen nicht erlaubt'},
    'Not answered in time': {
        'en': 'Not answered in time',
        'de': 'Nicht rechtzeitig beantwortet'},
    "Not possible for everything selected (the reason, the security mode or the administrator's policy).": {
        'en': "Not possible for everything selected (the reason, the security mode or the administrator's policy).",
        'de': 'Nicht für alles Ausgewählte möglich (der Grund, der Sicherheitsmodus oder die Richtlinie des Administrators).'},
    'Not revoked: {error}': {
        'en': 'Not revoked: {error}',
        'de': 'Nicht zurückgenommen: {error}'},
    'Nothing is waiting for an answer.': {
        'en': 'Nothing is waiting for an answer.',
        'de': 'Nichts wartet auf eine Antwort.'},
    'Nothing was refused.': {
        'en': 'Nothing was refused.',
        'de': 'Nichts wurde abgelehnt.'},
    'Opening a host in the network or VPN settings does not change what a ruleset decides: a request a ruleset asks about is asked even when its host is allowed.': {
        'en': 'Opening a host in the network or VPN settings does not change what a ruleset decides: a request a ruleset asks about is asked even when its host is allowed.',
        'de': 'Einen Host in den Netzwerk- oder VPN-Einstellungen freizugeben, ändert nicht, was ein Regelwerk entscheidet: Eine Anfrage, nach der ein Regelwerk fragt, wird auch dann gefragt, wenn ihr Host erlaubt ist.'},
    'Other': {
        'en': 'Other',
        'de': 'Anderes'},
    'Other reasons': {
        'en': 'Other reasons',
        'de': 'Andere Gründe'},
    'Refresh the blocked list': {
        'en': 'Refresh the blocked list',
        'de': 'Liste der Gesperrten neu laden'},
    'Refresh what it may reach': {
        'en': 'Refresh what it may reach',
        'de': 'Neu laden, was sie erreichen darf'},
    'Refused until the sandbox ends, without a question': {
        'en': 'Refused until the sandbox ends, without a question',
        'de': 'Abgelehnt, bis die Sandbox endet, ohne Frage'},
    'Refused.': {
        'en': 'Refused.',
        'de': 'Abgelehnt.'},
    'Refused; not asked again in this run (Delete, Ctrl+Shift+D)': {
        'en': 'Refused; not asked again in this run (Delete, Ctrl+Shift+D)',
        'de': 'Abgelehnt; in diesem Lauf nicht wieder gefragt (Entf, Strg+Umschalt+D)'},
    'Remembered': {
        'en': 'Remembered',
        'de': 'Gemerkt'},
    'Revoke': {
        'en': 'Revoke',
        'de': 'Zurücknehmen'},
    'Revoke?': {
        'en': 'Revoke?',
        'de': 'Zurücknehmen?'},
    'Revoked.': {
        'en': 'Revoked.',
        'de': 'Zurückgenommen.'},
    'Rule {rule} of the ruleset {ruleset} asks before it, and nobody answered in time. That try failed; the question stays open, and its answer counts for the next try. Allowing its host in the network settings does not change that: allow it here.': {
        'en': 'Rule {rule} of the ruleset {ruleset} asks before it, and nobody answered in time. That try failed; the question stays open, and its answer counts for the next try. Allowing its host in the network settings does not change that: allow it here.',
        'de': 'Regel {rule} des Regelwerks {ruleset} fragt vorher, und niemand hat rechtzeitig geantwortet. Dieser Versuch schlug fehl; die Frage bleibt offen, und ihre Antwort gilt für den nächsten Versuch. Seinen Host in den Netzwerk-Einstellungen freizugeben, ändert daran nichts: Erlauben Sie es hier.'},
    'Rule {rule} of the ruleset {ruleset} denies it. The network settings do not change what a ruleset decides; “Allow always…” adds an exception to a ruleset of yours.': {
        'en': 'Rule {rule} of the ruleset {ruleset} denies it. The network settings do not change what a ruleset decides; “Allow always…” adds an exception to a ruleset of yours.',
        'de': 'Regel {rule} des Regelwerks {ruleset} verweigert es. Die Netzwerk-Einstellungen ändern nicht, was ein Regelwerk entscheidet; „Immer erlauben…“ fügt einem Ihrer Regelwerke eine Ausnahme hinzu.'},
    'Sandbox shown': {
        'en': 'Sandbox shown',
        'de': 'Gezeigte Sandbox'},
    'Security mode or policy': {
        'en': 'Security mode or policy',
        'de': 'Sicherheitsmodus oder Richtlinie'},
    'Which refusals to show, by their reason': {
        'en': 'Which refusals to show, by their reason',
        'de': 'Welche Ablehnungen gezeigt werden, nach ihrem Grund'},
    'TCP port': {
        'en': 'TCP port',
        'de': 'TCP-Port'},
    'The active tab has no running sandbox: all running ones are shown ({count}).': {
        'en': 'The active tab has no running sandbox: all running ones are shown ({count}).',
        'de': 'Der aktive Tab hat keine laufende Sandbox: Alle laufenden werden gezeigt ({count}).'},
    'The active tab has no running sandbox; the only one that runs:': {
        'en': 'The active tab has no running sandbox; the only one that runs:',
        'de': 'Der aktive Tab hat keine laufende Sandbox; die einzige, die läuft:'},
    "The active tab's (none runs)": {
        'en': "The active tab's (none runs)",
        'de': 'Die des aktiven Tabs (keine läuft)'},
    "The active tab's: {name}": {
        'en': "The active tab's: {name}",
        'de': 'Die des aktiven Tabs: {name}'},
    "The administrator's policy": {
        'en': "The administrator's policy",
        'de': 'Die Richtlinie des Administrators'},
    "The administrator's policy refuses it. Only your administrator can change that.": {
        'en': "The administrator's policy refuses it. Only your administrator can change that.",
        'de': 'Die Richtlinie des Administrators lehnt es ab. Nur Ihr Administrator kann das ändern.'},
    'The agent asks to open this page in your browser.': {
        'en': 'The agent asks to open this page in your browser.',
        'de': 'Der Agent bittet darum, diese Seite in Ihrem Browser zu öffnen.'},
    'The kill switch': {
        'en': 'The kill switch',
        'de': 'Der Kill-Switch'},
    'The kill switch cuts it. What you allow meanwhile stays cut until the cut is lifted (Sessions › Kill switch).': {
        'en': 'The kill switch cuts it. What you allow meanwhile stays cut until the cut is lifted (Sessions › Kill switch).',
        'de': 'Der Kill-Switch kappt es. Was Sie währenddessen erlauben, bleibt gekappt, bis die Kappung aufgehoben ist (Sitzungen › Kill-Switch).'},
    'The kill switch holds: what you allowed stays cut until the cut is lifted.': {
        'en': 'The kill switch holds: what you allowed stays cut until the cut is lifted.',
        'de': 'Der Kill-Switch hält: Was Sie erlaubt haben, bleibt gekappt, bis die Kappung aufgehoben ist.'},
    "The run's security mode refuses it. Start again with a laxer mode if you mean it.": {
        'en': "The run's security mode refuses it. Start again with a laxer mode if you mean it.",
        'de': 'Der Sicherheitsmodus des Laufs lehnt es ab. Starten Sie mit einem lockereren Modus neu, wenn Sie es wollen.'},
    'The sandbox may do it until it ends: a destination is opened, a request or tool call no longer asked': {
        'en': 'The sandbox may do it until it ends: a destination is opened, a request or tool call no longer asked',
        'de': 'Die Sandbox darf es, bis sie endet: Ein Ziel wird geöffnet, eine Anfrage oder ein Werkzeugaufruf nicht mehr gefragt'},
    'The sandbox may do this until it ends:': {
        'en': 'The sandbox may do this until it ends:',
        'de': 'Die Sandbox darf dies, bis sie endet:'},
    "The sandbox's network settings do not allow it. Allow it for this run, or always for this project.": {
        'en': "The sandbox's network settings do not allow it. Allow it for this run, or always for this project.",
        'de': 'Die Netzwerk-Einstellungen der Sandbox erlauben es nicht. Erlauben Sie es für diesen Lauf oder immer für dieses Projekt.'},
    'The security mode': {
        'en': 'The security mode',
        'de': 'Der Sicherheitsmodus'},
    'This sandbox-ai has no list of what was refused (an older version).': {
        'en': 'This sandbox-ai has no list of what was refused (an older version).',
        'de': 'Dieses sandbox-ai hat keine Liste dessen, was abgelehnt wurde (eine ältere Version).'},
    'Tried by': {
        'en': 'Tried by',
        'de': 'Versucht von'},
    'Untrusted content': {
        'en': 'Untrusted content',
        'de': 'Nicht vertrauenswürdiger Inhalt'},
    'Untrusted content entered the run, and the rules for tainted runs hold. `sandbox-ai net untaint` takes that back, if you trust what entered.': {
        'en': 'Untrusted content entered the run, and the rules for tainted runs hold. `sandbox-ai net untaint` takes that back, if you trust what entered.',
        'de': 'Nicht vertrauenswürdiger Inhalt kam in den Lauf, und die Regeln für Läufe mit Taint gelten. `sandbox-ai net untaint` nimmt das zurück, wenn Sie dem Hereingekommenen vertrauen.'},
    'What your sandboxes ask, what they were refused and why, and what they may reach. What you change here holds for the running sandbox at once.': {
        'en': 'What your sandboxes ask, what they were refused and why, and what they may reach. What you change here holds for the running sandbox at once.',
        'de': 'Was Ihre Sandboxen fragen, was ihnen abgelehnt wurde und warum, und was sie erreichen dürfen. Was Sie hier ändern, gilt sofort für die laufende Sandbox.'},
    'Why it is asked': {
        'en': 'Why it is asked',
        'de': 'Warum gefragt wird'},
    'Why it was refused': {
        'en': 'Why it was refused',
        'de': 'Warum es abgelehnt wurde'},
    'You blocked it always for this project (Inspection › Remembered › Forget lifts it).': {
        'en': 'You blocked it always for this project (Inspection › Remembered › Forget lifts it).',
        'de': 'Sie haben es für dieses Projekt immer gesperrt (Inspektion › Gemerkt › Vergessen hebt das auf).'},
    'Closed, not allowed: {why}': {
        'en': 'Closed, not allowed: {why}',
        'de': 'Rückfrage geschlossen, nicht erlaubt: {why}'},
    'Question closed': {
        'en': 'Question closed',
        'de': 'Rückfrage geschlossen'},
    'Denied for this run: {detail}. “Ask again” asks again, e.g. once the name exists.': {
        'en': 'Denied for this run: {detail}. “Ask again” asks again, e.g. once the name exists.',
        'de': 'Für diesen Lauf abgelehnt: {detail}. „Wieder fragen“ fragt erneut, etwa sobald es den Namen gibt.'},
    'A reserved name (RFC 2606/6761): it never exists, so its lookup is refused without a question. There is nothing to allow.': {
        'en': 'A reserved name (RFC 2606/6761): it never exists, so its lookup is refused without a question. There is nothing to allow.',
        'de': 'Ein reservierter Name (RFC 2606/6761): Es gibt ihn nie, darum wird seine Abfrage ohne Rückfrage abgelehnt. Es gibt nichts zu erlauben.'},
    'You denied it for this run. “Ask again” takes that back; “Allow for this run” allows it for the rest of the run.': {
        'en': 'You denied it for this run. “Ask again” takes that back; “Allow for this run” allows it for the rest of the run.',
        'de': 'Sie haben es für diesen Lauf verweigert. „Wieder fragen“ nimmt das zurück; „Für diesen Lauf erlauben“ erlaubt es für den Rest des Laufs.'},
    'a port of this computer': {
        'en': 'a port of this computer',
        'de': 'ein Port dieses Rechners'},
    'a question waits {seconds} s for your answer': {
        'en': 'a question waits {seconds} s for your answer',
        'de': 'eine Frage wartet {seconds} s auf Ihre Antwort'},
    'allows every question by itself (--ask allow)': {
        'en': 'allows every question by itself (--ask allow)',
        'de': 'erlaubt jede Frage von selbst (--ask allow)'},
    'asks nothing (--ask off): what is not allowed is refused': {
        'en': 'asks nothing (--ask off): what is not allowed is refused',
        'de': 'fragt nichts (--ask off): Was nicht erlaubt ist, wird abgelehnt'},
    'every port and protocol': {
        'en': 'every port and protocol',
        'de': 'jeder Port und jedes Protokoll'},
    'host wildcard below the shared service {suffix} (anyone can rent a name there)': {
        'en': 'host wildcard below the shared service {suffix} (anyone can rent a name there)',
        'de': 'Host-Wildcard unter dem geteilten Dienst {suffix} (dort kann jeder einen Namen mieten)'},
    'host wildcard': {
        'en': 'host wildcard',
        'de': 'Host-Wildcard'},
    'kill switch: cut ({mode})': {
        'en': 'kill switch: cut ({mode})',
        'de': 'Kill-Switch: gekappt ({mode})'},
    'sandbox-ai said: {reason}': {
        'en': 'sandbox-ai said: {reason}',
        'de': 'sandbox-ai sagte: {reason}'},
    'security mode {mode}': {
        'en': 'security mode {mode}',
        'de': 'Sicherheitsmodus {mode}'},
    'through Tor': {
        'en': 'through Tor',
        'de': 'über Tor'},
    'through the VPN {name}': {
        'en': 'through the VPN {name}',
        'de': 'über das VPN {name}'},
    '{count} destinations allowed during this run': {
        'en': '{count} destinations allowed during this run',
        'de': '{count} Ziele während dieses Laufs erlaubt'},
    '{count} selected': {
        'en': '{count} selected',
        'de': '{count} ausgewählt'},
    "{what}: the rule {rule} goes first into the project's own ruleset (its .sandbox-ai.json, trusted at once); it holds from the next start, and this run allows it now.": {
        'en': "{what}: the rule {rule} goes first into the project's own ruleset (its .sandbox-ai.json, trusted at once); it holds from the next start, and this run allows it now.",
        'de': '{what}: Die Regel {rule} kommt als erste in das eigene Regelwerk des Projekts (seine .sandbox-ai.json, sofort vertraut); sie gilt ab dem nächsten Start, und dieser Lauf erlaubt es jetzt.'},
    '{what}: the rule {rule} goes first into your own ruleset {path}; the running sandbox reads it again at once.': {
        'en': '{what}: the rule {rule} goes first into your own ruleset {path}; the running sandbox reads it again at once.',
        'de': '{what}: Die Regel {rule} kommt als erste in Ihr eigenes Regelwerk {path}; die laufende Sandbox liest es sofort neu.'},
    '{what}: {error}': {
        'en': '{what}: {error}',
        'de': '{what}: {error}'},
    '{what}: allowed always for this project as a name: only its public addresses are opened, now and at every later start.': {
        'en': '{what}: allowed always for this project as a name: only its public addresses are opened, now and at every later start.',
        'de': '{what}: für dieses Projekt immer erlaubt, als Name: Nur seine öffentlichen Adressen werden geöffnet, jetzt und bei jedem späteren Start.'},
    "{what}: {option} goes into the project's .sandbox-ai.json (trusted at once); every later start of the project may reach it.": {
        'en': "{what}: {option} goes into the project's .sandbox-ai.json (trusted at once); every later start of the project may reach it.",
        'de': '{what}: {option} kommt in die .sandbox-ai.json des Projekts (sofort vertraut); jeder spätere Start des Projekts darf es erreichen.'},
    "{what}: {original} is a preset's or someone else's ruleset and stays as it is. A copy of it with the rule {rule} first is written to {path}; a start uses it only in place of the original (Board › Approvals and rules). This run allows it now.": {
        'en': "{what}: {original} is a preset's or someone else's ruleset and stays as it is. A copy of it with the rule {rule} first is written to {path}; a start uses it only in place of the original (Board › Approvals and rules). This run allows it now.",
        'de': '{what}: {original} ist das Regelwerk einer Vorlage oder von jemand anderem und bleibt, wie es ist. Eine Kopie davon mit der Regel {rule} zuerst wird nach {path} geschrieben; ein Start nutzt sie nur anstelle des Originals (Board › Freigaben und Regeln). Dieser Lauf erlaubt es jetzt.'},
    # == MCP servers: limits per server and per board (mcp_fields.py, the MCP page, the board's MCP node) ==
    'This sandbox-ai has no --mcp-limits: the server runs with its own limits.': {
        'en': 'This sandbox-ai has no --mcp-limits: the server runs with its own limits.',
        'de': 'Dieses sandbox-ai kennt kein --mcp-limits: Der Server läuft mit seinen eigenen Limits.'},
    "This board's limits for the server (--mcp-limits); empty: the server's own. Other limits give this board's starts an instance of the server of their own.": {
        'en': "This board's limits for the server (--mcp-limits); empty: the server's own. Other limits give this board's starts an instance of the server of their own.",
        'de': 'Die Limits dieses Boards für den Server (--mcp-limits); leer: die des Servers. Andere Limits geben den Starts dieses Boards eine eigene Instanz des Servers.'},
    'Limits for this board': {
        'en': 'Limits for this board',
        'de': 'Limits für dieses Board'},
    "the server's own": {
        'en': "the server's own",
        'de': 'die des Servers'},
    'a whole number with m or g, like 512m or 2g': {
        'en': 'a whole number with m or g, like 512m or 2g',
        'de': 'eine ganze Zahl mit m oder g, etwa 512m oder 2g'},
    'a number of CPUs from 0.01 to 1024, like 2 or 1.5': {
        'en': 'a number of CPUs from 0.01 to 1024, like 2 or 1.5',
        'de': 'eine Anzahl CPUs von 0.01 bis 1024, etwa 2 oder 1.5'},
    'a whole number from 16 to 4096 (processes and threads)': {
        'en': 'a whole number from 16 to 4096 (processes and threads)',
        'de': 'eine ganze Zahl von 16 bis 4096 (Prozesse und Threads)'},
    'Reset to defaults': {
        'en': 'Reset to defaults',
        'de': 'Auf Standard zurücksetzen'},
    'Stop it now: its next start uses the change (agents that use it lose it until then)': {
        'en': 'Stop it now: its next start uses the change (agents that use it lose it until then)',
        'de': 'Jetzt stoppen: Sein nächster Start nutzt die Änderung (Agenten, die ihn nutzen, verlieren ihn bis dahin)'},
    'Not valid: {rule}': {
        'en': 'Not valid: {rule}',
        'de': 'Nicht gültig: {rule}'},
    'Properties of {name} on {host}': {
        'en': 'Properties of {name} on {host}',
        'de': 'Eigenschaften von {name} auf {host}'},
    'default': {
        'en': 'default',
        'de': 'Standard'},
    "{name} is not a server of yours (built in, a team's task board or a project's): it is not changed here.": {
        'en': "{name} is not a server of yours (built in, a team's task board or a project's): it is not changed here.",
        'de': '{name} ist kein Server von Ihnen (eingebaut, das Aufgaben-Board eines Teams oder einer eines Projekts): Er wird hier nicht geändert.'},
    'default: {value}': {
        'en': 'default: {value}',
        'de': 'Standard: {value}'},
    'a folder on this machine': {
        'en': 'a folder on this machine',
        'de': 'ein Ordner auf diesem Rechner'},
    'a folder on {host}': {
        'en': 'a folder on {host}',
        'de': 'ein Ordner auf {host}'},
    'Reload catalogs offers the folders its catalog entry takes besides these.': {
        'en': 'Reload catalogs offers the folders its catalog entry takes besides these.',
        'de': 'Kataloge neu laden bietet die weiteren Ordner an, die sein Katalogeintrag nimmt.'},
    'no limit': {
        'en': 'no limit',
        'de': 'kein Limit'},
    'Set its limits for every start, network, VPN, folders and variables (sandbox-ai mcp set); also a double click or Alt+Enter': {
        'en': 'Set its limits for every start, network, VPN, folders and variables (sandbox-ai mcp set); also a double click or Alt+Enter',
        'de': 'Seine Limits für jeden Start, Netz, VPN, Ordner und Variablen festlegen (sandbox-ai mcp set); auch per Doppelklick oder Alt+Enter'},
    'Show what the entry is, needs and recommends: its notes, network, folders, variables, limits': {
        'en': 'Show what the entry is, needs and recommends: its notes, network, folders, variables, limits',
        'de': 'Zeigen, was der Eintrag ist, braucht und empfiehlt: seine Hinweise, Netz, Ordner, Variablen, Limits'},
    'Network: {value}': {
        'en': 'Network: {value}',
        'de': 'Netz: {value}'},
    "the entry's, else the default": {
        'en': "the entry's, else the default",
        'de': 'die des Eintrags, sonst Standard'},
    '{name} is no longer defined (sandbox-ai mcp list).': {
        'en': '{name} is no longer defined (sandbox-ai mcp list).',
        'de': '{name} ist nicht mehr definiert (sandbox-ai mcp list).'},
    "The sandbox-ai of {host} cannot change a server's properties yet: update it there.": {
        'en': "The sandbox-ai of {host} cannot change a server's properties yet: update it there.",
        'de': 'Das sandbox-ai von {host} kann die Eigenschaften eines Servers noch nicht ändern: Aktualisieren Sie es dort.'},
    'Notes: {text}': {
        'en': 'Notes: {text}',
        'de': 'Hinweise: {text}'},
    'Folders in the container: {list}': {
        'en': 'Folders in the container: {list}',
        'de': 'Ordner im Container: {list}'},
    'Variables: {list}': {
        'en': 'Variables: {list}',
        'de': 'Variablen: {list}'},
    'Recommended limits: {list}': {
        'en': 'Recommended limits: {list}',
        'de': 'Empfohlene Limits: {list}'},
    "Each folder: on the left the path inside the server's container, in the field the folder on this machine (read-only unless writable; a writable one that is not there yet is created).": {
        'en': "Each folder: on the left the path inside the server's container, in the field the folder on this machine (read-only unless writable; a writable one that is not there yet is created).",
        'de': 'Jeder Ordner: links der Pfad im Container des Servers, im Feld der Ordner auf diesem Rechner (schreibgeschützt, außer beschreibbar; ein beschreibbarer, den es noch nicht gibt, wird angelegt).'},
    '(its catalog recommends {limits})': {
        'en': '(its catalog recommends {limits})',
        'de': '(sein Katalog empfiehlt {limits})'},
    # == MCP servers: /tmp per server, what ended a server's process, the catalog's recommended limits ==
    '/tmp': {
        'en': '/tmp',
        'de': '/tmp'},
    'a whole number with m or g, like 64m or 1g (memory: at most the memory limit)': {
        'en': 'a whole number with m or g, like 64m or 1g (memory: at most the memory limit)',
        'de': 'eine ganze Zahl mit m oder g, etwa 64m oder 1g (Arbeitsspeicher: höchstens die Speichergrenze)'},
    'Use the recommended limits': {
        'en': 'Use the recommended limits',
        'de': 'Die empfohlenen Limits nehmen'},
    'Fill in what its catalog entry recommends (sandbox-ai mcp set NAME --recommended)': {
        'en': 'Fill in what its catalog entry recommends (sandbox-ai mcp set NAME --recommended)',
        'de': 'Eintragen, was sein Katalogeintrag empfiehlt (sandbox-ai mcp set NAME --recommended)'},
    'Last problem': {
        'en': 'Last problem',
        'de': 'Letztes Problem'},
    'Not valid: /tmp is memory (a tmpfs) and may not be more than the memory limit {memory}': {
        'en': 'Not valid: /tmp is memory (a tmpfs) and may not be more than the memory limit {memory}',
        'de': 'Nicht gültig: /tmp ist Arbeitsspeicher (ein tmpfs) und darf nicht mehr als die Speichergrenze {memory} sein'},
    'Below the limits its catalog recommends: {limits}.': {
        'en': 'Below the limits its catalog recommends: {limits}.',
        'de': 'Unter den Limits, die sein Katalog empfiehlt: {limits}.'},
    'Fix: {fix}': {
        'en': 'Fix: {fix}',
        'de': 'Abhilfe: {fix}'},
    "an MCP server's process ended or failed": {
        'en': "an MCP server's process ended or failed",
        'de': 'ein Prozess eines MCP-Servers endete oder scheiterte'},
    '{status}, a problem at {time}': {
        'en': '{status}, a problem at {time}',
        'de': '{status}, ein Problem um {time}'},
    "below the catalog's limits": {
        'en': "below the catalog's limits",
        'de': 'unter den Limits des Katalogs'},
    'Below the limits its catalog recommends: {limits}. Properties… applies them (sandbox-ai mcp set {name} --recommended).': {
        'en': 'Below the limits its catalog recommends: {limits}. Properties… applies them (sandbox-ai mcp set {name} --recommended).',
        'de': 'Unter den Limits, die sein Katalog empfiehlt: {limits}. Eigenschaften… übernimmt sie (sandbox-ai mcp set {name} --recommended).'},
    # == the Files page, review pass 3: other programs' files, owners and attributes kept, remote names ==
    '{name} belongs to UID {uid} (group {gid}): saved through a new file renamed over it, it would become yours. It can be written in place (it stays theirs).': {
        'en': '{name} belongs to UID {uid} (group {gid}): saved through a new file renamed over it, it would become yours. It can be written in place (it stays theirs).',
        'de': '{name} gehört UID {uid} (Gruppe {gid}): Über eine neue Datei gespeichert, die an seine Stelle tritt, gehörte es danach Ihnen. Es kann an Ort und Stelle geschrieben werden (dann bleibt es deren).'},
    '{name}: its ACL and extended attributes cannot be read to be kept. It can be written in place (it keeps them).': {
        'en': '{name}: its ACL and extended attributes cannot be read to be kept. It can be written in place (it keeps them).',
        'de': '{name}: Seine ACL und erweiterten Attribute lassen sich nicht lesen, um sie zu behalten. Es kann an Ort und Stelle geschrieben werden (dann behält es sie).'},
    '{name}: its ACL and extended attributes could not be kept. It can be written in place (it keeps them).': {
        'en': '{name}: its ACL and extended attributes could not be kept. It can be written in place (it keeps them).',
        'de': '{name}: Seine ACL und erweiterten Attribute ließen sich nicht behalten. Es kann an Ort und Stelle geschrieben werden (dann behält es sie).'},
    '{name} has the extended attribute {attribute} (an ACL, a tag), which a new file renamed over it would not keep. It can be written in place (it keeps it).': {
        'en': '{name} has the extended attribute {attribute} (an ACL, a tag), which a new file renamed over it would not keep. It can be written in place (it keeps it).',
        'de': '{name} hat das erweiterte Attribut {attribute} (eine ACL, ein Etikett), das eine neue Datei an seiner Stelle nicht behielte. Es kann an Ort und Stelle geschrieben werden (dann behält es es).'},
    'Nothing was copied.': {
        'en': 'Nothing was copied.',
        'de': 'Nichts wurde kopiert.'},
    '{path} is not there (any more): nothing to show.': {
        'en': '{path} is not there (any more): nothing to show.',
        'de': '{path} ist nicht (mehr) da: Es gibt nichts anzuzeigen.'},
    'Several items would be copied under the same name: {names}. Nothing was copied; copy them one at a time.': {
        'en': 'Several items would be copied under the same name: {names}. Nothing was copied; copy them one at a time.',
        'de': 'Mehrere Objekte würden unter demselben Namen kopiert: {names}. Es wurde nichts kopiert; kopieren Sie sie einzeln.'},
    'Cancelled: the step still waits for the file system; it may still take effect once that answers.': {
        'en': 'Cancelled: the step still waits for the file system; it may still take effect once that answers.',
        'de': 'Abgebrochen: Der Schritt wartet noch auf das Dateisystem; er kann noch wirken, sobald es antwortet.'},
    "Copy files of another program into the agent's folder?": {
        'en': "Copy files of another program into the agent's folder?",
        'de': 'Dateien eines anderen Programms in den Ordner des Agenten kopieren?'},
    '{count} item(s) that another program put on the clipboard or dropped here would be copied into {folder}, where the agent reads them. An agent that reaches your desktop can put any of your files there. Copy them?': {
        'en': '{count} item(s) that another program put on the clipboard or dropped here would be copied into {folder}, where the agent reads them. An agent that reaches your desktop can put any of your files there. Copy them?',
        'de': '{count} Einträge, die ein anderes Programm in die Zwischenablage gelegt oder hier abgelegt hat, würden nach {folder} kopiert, wo der Agent sie liest. Ein Agent, der Ihren Desktop erreicht, kann jede Ihrer Dateien dort hinlegen. Kopieren?'},
    'Copy into the sandbox': {
        'en': 'Copy into the sandbox',
        'de': 'In die Sandbox kopieren'},
    'Kept in the source (it could not replace what is there): {list}': {
        'en': 'Kept in the source (it could not replace what is there): {list}',
        'de': 'In der Quelle behalten (es konnte nicht ersetzen, was dort ist): {list}'},
    'a line break in its name (not sent to a remote system)': {
        'en': 'a line break in its name (not sent to a remote system)',
        'de': 'ein Zeilenumbruch im Namen (wird nicht an ein entferntes System geschickt)'},
    '{name} in {folder} has a line break in its name, which is not sent to a remote system: nothing was deleted.': {
        'en': '{name} in {folder} has a line break in its name, which is not sent to a remote system: nothing was deleted.',
        'de': '{name} in {folder} hat einen Zeilenumbruch im Namen, der nicht an ein entferntes System geschickt wird: Nichts wurde gelöscht.'},
    '{error}\n\nWrite the file itself? That is not done in one step - if it is cut short (a crash, a full disk), the file is left half written.': {
        'en': '{error}\n\nWrite the file itself? That is not done in one step - if it is cut short (a crash, a full disk), the file is left half written.',
        'de': '{error}\n\nDie Datei selbst überschreiben? Das geschieht nicht in einem Schritt - wird es unterbrochen (ein Absturz, eine volle Platte), bleibt die Datei halb geschrieben.'},
    'Not shown (more than {count} images)': {
        'en': 'Not shown (more than {count} images)',
        'de': 'Nicht gezeigt (mehr als {count} Bilder)'},
    '{seconds} s after 1970': {
        'en': '{seconds} s after 1970',
        'de': '{seconds} s nach 1970'},
    # == the videos about the pages (videos.py, video_player.py, help_view.py) and the app's browser (web_browser.py) ==
    'Sign in to a cloud subscription…': {
        'en': 'Sign in to a cloud subscription…',
        'de': 'Bei einem Cloud-Abo anmelden…'},
    'Open the browser': {
        'en': 'Open the browser',
        'de': 'Den Browser öffnen'},
    "Opens the app's browser at a provider's sign-in page (claude.ai, ChatGPT, OpenCode ...): the sign-in stays in the login browser's profile, so the next Log in… finds it": {
        'en': "Opens the app's browser at a provider's sign-in page (claude.ai, ChatGPT, OpenCode ...): the sign-in stays in the login browser's profile, so the next Log in… finds it",
        'de': 'Öffnet den Browser der App auf der Anmeldeseite eines Anbieters (claude.ai, ChatGPT, OpenCode ...): Die Anmeldung bleibt im Profil des Login-Browsers, sodass das nächste Anmelden… sie vorfindet'},
    'Watch the video': {
        'en': 'Watch the video',
        'de': 'Das Video ansehen'},
    'Play the video about this page, with sound (Help › Videos lists them all)': {
        'en': 'Play the video about this page, with sound (Help › Videos lists them all)',
        'de': 'Das Video zu dieser Seite abspielen, mit Ton (Hilfe › Videos listet alle)'},
    'Part': {
        'en': 'Part',
        'de': 'Teil'},
    'Video': {
        'en': 'Video',
        'de': 'Video'},
    'Length': {
        'en': 'Length',
        'de': 'Länge'},
    'Page': {
        'en': 'Page',
        'de': 'Seite'},
    'Videos about the pages': {
        'en': 'Videos about the pages',
        'de': 'Videos zu den Seiten'},
    'One short video per page of the app, with sound, in the order of the navigation. A click plays it in the app; the button beside the (?) of a page plays the one about it.': {
        'en': 'One short video per page of the app, with sound, in the order of the navigation. A click plays it in the app; the button beside the (?) of a page plays the one about it.',
        'de': 'Ein kurzes Video je Seite der App, mit Ton, in der Reihenfolge der Navigation. Ein Klick spielt es in der App ab; die Schaltfläche neben dem (?) einer Seite spielt das Video zu ihr.'},
    'From: {folder}': {
        'en': 'From: {folder}',
        'de': 'Aus: {folder}'},
    'Videos': {
        'en': 'Videos',
        'de': 'Videos'},
    'The videos are not on this computer. The app looks for them in:': {
        'en': 'The videos are not on this computer. The app looks for them in:',
        'de': 'Die Videos sind nicht auf diesem Rechner. Die App sucht sie in:'},
    'Download them from the release…': {
        'en': 'Download them from the release…',
        'de': 'Aus dem Release herunterladen…'},
    '(checked against its signed SHA256SUMS before they are used)': {
        'en': '(checked against its signed SHA256SUMS before they are used)',
        'de': '(vor der Verwendung gegen seine signierte SHA256SUMS geprüft)'},
    'subtitles': {
        'en': 'subtitles',
        'de': 'Untertitel'},
    "Open the app's browser (Ctrl+Shift+O), to sign in to a cloud subscription": {
        'en': "Open the app's browser (Ctrl+Shift+O), to sign in to a cloud subscription",
        'de': 'Den Browser der App öffnen (Strg+Umschalt+O), um sich bei einem Cloud-Abo anzumelden'},
    'Browser': {
        'en': 'Browser',
        'de': 'Browser'},
    'Watch the video about this page': {
        'en': 'Watch the video about this page',
        'de': 'Das Video zu dieser Seite ansehen'},
    'The video about this page: {page} - not on this computer, the click offers its download ({size})': {
        'en': 'The video about this page: {page} - not on this computer, the click offers its download ({size})',
        'de': 'Das Video zu dieser Seite: {page} - nicht auf diesem Rechner, ein Klick bietet den Download an ({size})'},
    'Videos: playing the video about this page': {
        'en': 'Videos: playing the video about this page',
        'de': 'Videos: Das Video zu dieser Seite wird abgespielt'},
    'Videos: not on this computer - the offer to download them is open': {
        'en': 'Videos: not on this computer - the offer to download them is open',
        'de': 'Videos: nicht auf diesem Rechner - das Angebot zum Herunterladen ist offen'},
    "The video about {page} is not among the videos on this computer (they are from an older release?). The app looks for them in:\n{folders}\n\nDownload the videos once from the release {version} ({size})? They are used only after the release's signed SHA256SUMS checked out: its signature by a release key this sandbox-ai trusts, the archive's SHA-256, its files.": {
        'en': "The video about {page} is not among the videos on this computer (they are from an older release?). The app looks for them in:\n{folders}\n\nDownload the videos once from the release {version} ({size})? They are used only after the release's signed SHA256SUMS checked out: its signature by a release key this sandbox-ai trusts, the archive's SHA-256, its files.",
        'de': 'Das Video zu {page} gehört nicht zu den Videos auf diesem Rechner (sie sind aus einem älteren Release?). Die App sucht sie in:\n{folders}\n\nDie Videos einmal aus dem Release {version} herunterladen ({size})? Verwendet werden sie erst, wenn die signierte SHA256SUMS des Release passt: ihre Signatur durch einen Release-Schlüssel, dem dieses sandbox-ai vertraut, die SHA-256 des Archivs, seine Dateien.'},
    'But this release has no video about {page}.': {
        'en': 'But this release has no video about {page}.',
        'de': 'Aber dieses Release hat kein Video zu {page}.'},
    'Choose a project first (the + above the page opens one).': {
        'en': 'Choose a project first (the + above the page opens one).',
        'de': 'Wählen Sie zuerst ein Projekt (das + über der Seite öffnet eines).'},
    'Watch the video about this page: {page}': {
        'en': 'Watch the video about this page: {page}',
        'de': 'Das Video zu dieser Seite ansehen: {page}'},
    "A browser in the app (Chromium): sign in to a cloud subscription, read a provider's page; never this machine or the local network": {
        'en': "A browser in the app (Chromium): sign in to a cloud subscription, read a provider's page; never this machine or the local network",
        'de': 'Ein Browser in der App (Chromium): bei einem Cloud-Abo anmelden, die Seite eines Anbieters lesen; nie dieser Rechner oder das lokale Netz'},
    'Qt Multimedia cannot be loaded ({error})': {
        'en': 'Qt Multimedia cannot be loaded ({error})',
        'de': 'Qt Multimedia lässt sich nicht laden ({error})'},
    'Qt Multimedia has no media backend here (its FFmpeg plugin is missing)': {
        'en': 'Qt Multimedia has no media backend here (its FFmpeg plugin is missing)',
        'de': 'Qt Multimedia hat hier kein Medien-Backend (sein FFmpeg-Plugin fehlt)'},
    'Open with the system player': {
        'en': 'Open with the system player',
        'de': 'Mit dem Player des Systems öffnen'},
    'Play this video in the program the system plays videos with': {
        'en': 'Play this video in the program the system plays videos with',
        'de': 'Dieses Video in dem Programm abspielen, mit dem das System Videos abspielt'},
    'Position': {
        'en': 'Position',
        'de': 'Position'},
    'Volume': {
        'en': 'Volume',
        'de': 'Lautstärke'},
    'Speed': {
        'en': 'Speed',
        'de': 'Geschwindigkeit'},
    'Subtitles': {
        'en': 'Subtitles',
        'de': 'Untertitel'},
    'Show the narration as text below the picture (C)': {
        'en': 'Show the narration as text below the picture (C)',
        'de': 'Den gesprochenen Text unter dem Bild zeigen (C)'},
    'Full screen (F); Esc ends it': {
        'en': 'Full screen (F); Esc ends it',
        'de': 'Vollbild (F); Esc beendet es'},
    'Video: {title}': {
        'en': 'Video: {title}',
        'de': 'Video: {title}'},
    'Mute': {
        'en': 'Mute',
        'de': 'Stumm'},
    'This video cannot be played here: {why}': {
        'en': 'This video cannot be played here: {why}',
        'de': 'Dieses Video lässt sich hier nicht abspielen: {why}'},
    "The app cannot play videos here: {why}. Open it with the system's player instead?": {
        'en': "The app cannot play videos here: {why}. Open it with the system's player instead?",
        'de': 'Die App kann hier keine Videos abspielen: {why}. Stattdessen mit dem Player des Systems öffnen?'},
    "The videos about the app's pages are not on this computer. The app looks for them in:\n{folders}\n\nDownload them once from the release {version} ({size})? They are used only after the release's signed SHA256SUMS checked out: its signature by a release key this sandbox-ai trusts, the archive's SHA-256, its files.": {
        'en': "The videos about the app's pages are not on this computer. The app looks for them in:\n{folders}\n\nDownload them once from the release {version} ({size})? They are used only after the release's signed SHA256SUMS checked out: its signature by a release key this sandbox-ai trusts, the archive's SHA-256, its files.",
        'de': 'Die Videos zu den Seiten der App sind nicht auf diesem Rechner. Die App sucht sie in:\n{folders}\n\nEinmal aus dem Release {version} herunterladen ({size})? Verwendet werden sie erst, wenn die signierte SHA256SUMS des Release passt: ihre Signatur durch einen Release-Schlüssel, dem dieses sandbox-ai vertraut, die SHA-256 des Archivs, seine Dateien.'},
    'Download and check': {
        'en': 'Download and check',
        'de': 'Herunterladen und prüfen'},
    'Downloading and checking…': {
        'en': 'Downloading and checking…',
        'de': 'Wird heruntergeladen und geprüft…'},
    '{count} files checked and installed in {folder}.': {
        'en': '{count} files checked and installed in {folder}.',
        'de': '{count} Dateien geprüft und in {folder} installiert.'},
    'This video has no subtitles (.vtt) beside it': {
        'en': 'This video has no subtitles (.vtt) beside it',
        'de': 'Neben diesem Video liegen keine Untertitel (.vtt)'},
    'Pause (Space)': {
        'en': 'Pause (Space)',
        'de': 'Pause (Leertaste)'},
    'Play (Space)': {
        'en': 'Play (Space)',
        'de': 'Abspielen (Leertaste)'},
    'Play': {
        'en': 'Play',
        'de': 'Abspielen'},
    'Sound on (M)': {
        'en': 'Sound on (M)',
        'de': 'Ton an (M)'},
    'Mute (M)': {
        'en': 'Mute (M)',
        'de': 'Stumm (M)'},
    'From {source}, into {folder}': {
        'en': 'From {source}, into {folder}',
        'de': 'Von {source}, nach {folder}'},
    '{done} of {total} MB': {
        'en': '{done} of {total} MB',
        'de': '{done} von {total} MB'},
    'Not downloaded: {why}': {
        'en': 'Not downloaded: {why}',
        'de': 'Nicht heruntergeladen: {why}'},
    '{done} MB': {
        'en': '{done} MB',
        'de': '{done} MB'},
    'English': {
        'en': 'English',
        'de': 'Englisch'},
    'German': {
        'en': 'German',
        'de': 'Deutsch'},
    'Polish': {
        'en': 'Polish',
        'de': 'Polnisch'},
    # == the Connections page: a connection the host could not make (backend.summary) ==
    'did not answer from the host: {failure}{detail} - not refused by the sandbox': {
        'en': 'did not answer from the host: {failure}{detail} - not refused by the sandbox',
        'de': 'vom Host aus keine Antwort: {failure}{detail} - nicht von der Sandbox verweigert'},
    'connection refused': {
        'en': 'connection refused',
        'de': 'Verbindung abgelehnt'},
    'connection timed out': {
        'en': 'connection timed out',
        'de': 'Zeitüberschreitung der Verbindung'},
    'connection reset': {
        'en': 'connection reset',
        'de': 'Verbindung zurückgesetzt'},
    'destination unreachable': {
        'en': 'destination unreachable',
        'de': 'Ziel nicht erreichbar'},
    'connection failed (another error)': {
        'en': 'connection failed (another error)',
        'de': 'Verbindung fehlgeschlagen (ein anderer Fehler)'},
    'Finnish': {
        'en': 'Finnish',
        'de': 'Finnisch'},
    'Part {number}: {page}': {
        'en': 'Part {number}: {page}',
        'de': 'Teil {number}: {page}'},
    'Not a repository address: {source}': {
        'en': 'Not a repository address: {source}',
        'de': 'Keine Adresse eines Repositorys: {source}'},
    'Not a version: {version}': {
        'en': 'Not a version: {version}',
        'de': 'Keine Version: {version}'},
    'Refused: {address} is not https.': {
        'en': 'Refused: {address} is not https.',
        'de': 'Abgelehnt: {address} ist kein https.'},
    'This sandbox-ai has no release keys to check the videos with.': {
        'en': 'This sandbox-ai has no release keys to check the videos with.',
        'de': 'Dieses sandbox-ai hat keine Release-Schlüssel, mit denen sich die Videos prüfen lassen.'},
    'This sandbox-ai trusts no release key: the videos cannot be checked, so they are not downloaded.': {
        'en': 'This sandbox-ai trusts no release key: the videos cannot be checked, so they are not downloaded.',
        'de': 'Dieses sandbox-ai vertraut keinem Release-Schlüssel: Die Videos lassen sich nicht prüfen und werden daher nicht heruntergeladen.'},
    "The release's signature is not good ({why}): nothing is downloaded.": {
        'en': "The release's signature is not good ({why}): nothing is downloaded.",
        'de': 'Die Signatur des Release ist nicht gültig ({why}): Nichts wird heruntergeladen.'},
    'The release {version} has no videos (its SHA256SUMS lists no {name}).': {
        'en': 'The release {version} has no videos (its SHA256SUMS lists no {name}).',
        'de': 'Das Release {version} hat keine Videos (seine SHA256SUMS nennt kein {name}).'},
    'Refused: the download was sent on to {address}, which is not https.': {
        'en': 'Refused: the download was sent on to {address}, which is not https.',
        'de': 'Abgelehnt: Der Download wurde an {address} weitergeleitet, und das ist kein https.'},
    '{address}: HTTP {code}': {
        'en': '{address}: HTTP {code}',
        'de': '{address}: HTTP {code}'},
    'Cannot download {address}: {why}': {
        'en': 'Cannot download {address}: {why}',
        'de': '{address} lässt sich nicht herunterladen: {why}'},
    'The release {version} is not signed: the videos are not downloaded ({why}).': {
        'en': 'The release {version} is not signed: the videos are not downloaded ({why}).',
        'de': 'Das Release {version} ist nicht signiert: Die Videos werden nicht heruntergeladen ({why}).'},
    'The signature cannot be checked: {why}': {
        'en': 'The signature cannot be checked: {why}',
        'de': 'Die Signatur lässt sich nicht prüfen: {why}'},
    "{name} is not the file the release's SHA256SUMS lists: nothing is installed.": {
        'en': "{name} is not the file the release's SHA256SUMS lists: nothing is installed.",
        'de': '{name} ist nicht die Datei, die die SHA256SUMS des Release nennt: Nichts wird installiert.'},
    "The videos' archive holds no video.": {
        'en': "The videos' archive holds no video.",
        'de': 'Das Archiv der Videos enthält kein Video.'},
    'Refused: {name} is larger than {size} MB.': {
        'en': 'Refused: {name} is larger than {size} MB.',
        'de': 'Abgelehnt: {name} ist größer als {size} MB.'},
    'The release has no {name} ({address}).': {
        'en': 'The release has no {name} ({address}).',
        'de': 'Das Release hat kein {name} ({address}).'},
    "The videos' archive cannot be read: {why}": {
        'en': "The videos' archive cannot be read: {why}",
        'de': 'Das Archiv der Videos lässt sich nicht lesen: {why}'},
    "The videos' archive holds {name}, which is not a video of the series: nothing is installed.": {
        'en': "The videos' archive holds {name}, which is not a video of the series: nothing is installed.",
        'de': 'Das Archiv der Videos enthält {name}, und das ist kein Video der Reihe: Nichts wird installiert.'},
    'The release {version} is not on {source}: it is not published there (yet).': {
        'en': 'The release {version} is not on {source}: it is not published there (yet).',
        'de': 'Das Release {version} gibt es auf {source} nicht: Es ist dort (noch) nicht veröffentlicht.'},
    'No program to play videos with could be started. The video is the file {path}': {
        'en': 'No program to play videos with could be started. The video is the file {path}',
        'de': 'Kein Programm zum Abspielen von Videos ließ sich starten. Das Video ist die Datei {path}'},
    'The video cannot be shown: {why}': {
        'en': 'The video cannot be shown: {why}',
        'de': 'Das Video lässt sich nicht zeigen: {why}'},
    'The version of this sandbox-ai is not known, so there is no release to download the videos from.': {
        'en': 'The version of this sandbox-ai is not known, so there is no release to download the videos from.',
        'de': 'Die Version dieses sandbox-ai ist nicht bekannt, daher gibt es kein Release, aus dem sich die Videos herunterladen ließen.'},
    'Downloading and checking the videos of {version}…': {
        'en': 'Downloading and checking the videos of {version}…',
        'de': 'Die Videos von {version} werden heruntergeladen und geprüft…'},
    'Download the videos of {version}': {
        'en': 'Download the videos of {version}',
        'de': 'Die Videos von {version} herunterladen'},
    'The newest release published on {source}: its videos are checked the same way': {
        'en': 'The newest release published on {source}: its videos are checked the same way',
        'de': 'Das neueste auf {source} veröffentlichte Release: Seine Videos werden genauso geprüft'},
    'The list of the videos': {
        'en': 'The list of the videos',
        'de': 'Die Liste der Videos'},
    'Claude Code': {
        'en': 'Claude Code',
        'de': 'Claude Code'},
    'Codex': {
        'en': 'Codex',
        'de': 'Codex'},
    'OpenCode': {
        'en': 'OpenCode',
        'de': 'OpenCode'},
    '{size} MB': {
        'en': '{size} MB',
        'de': '{size} MB'},
    'size not known': {
        'en': 'size not known',
        'de': 'Größe unbekannt'},
    '{count} bytes': {
        'en': '{count} bytes',
        'de': '{count} Bytes'},
    '{size} kB': {
        'en': '{size} kB',
        'de': '{size} kB'},
    'Type an address, such as claude.ai.': {
        'en': 'Type an address, such as claude.ai.',
        'de': 'Geben Sie eine Adresse ein, etwa claude.ai.'},
    'Not an address: {text}. The browser opens https addresses, such as claude.ai.': {
        'en': 'Not an address: {text}. The browser opens https addresses, such as claude.ai.',
        'de': 'Keine Adresse: {text}. Der Browser öffnet https-Adressen, etwa claude.ai.'},
    'Not opened: {address} is on this machine or the local network, which the browser never reaches.': {
        'en': 'Not opened: {address} is on this machine or the local network, which the browser never reaches.',
        'de': 'Nicht geöffnet: {address} liegt auf diesem Rechner oder im lokalen Netz, das der Browser nie erreicht.'},
    'Not opened: {address} (the browser opens https pages only).': {
        'en': 'Not opened: {address} (the browser opens https pages only).',
        'de': 'Nicht geöffnet: {address} (der Browser öffnet nur https-Seiten).'},
    'Back (Alt+Left)': {
        'en': 'Back (Alt+Left)',
        'de': 'Zurück (Alt+Links)'},
    'Forward (Alt+Right)': {
        'en': 'Forward (Alt+Right)',
        'de': 'Vorwärts (Alt+Rechts)'},
    'Reload (F5)': {
        'en': 'Reload (F5)',
        'de': 'Neu laden (F5)'},
    'An https address, such as claude.ai': {
        'en': 'An https address, such as claude.ai',
        'de': 'Eine https-Adresse, etwa claude.ai'},
    'Type an address and press Enter (Ctrl+L): https only, never this machine or the local network': {
        'en': 'Type an address and press Enter (Ctrl+L): https only, never this machine or the local network',
        'de': 'Adresse eingeben und Enter drücken (Strg+L): nur https, nie dieser Rechner oder das lokale Netz'},
    'List the pages visited in this run, to go back to one (not kept)': {
        'en': 'List the pages visited in this run, to go back to one (not kept)',
        'de': 'Die in diesem Lauf besuchten Seiten auflisten, um zu einer zurückzugehen (nicht gespeichert)'},
    'Sign in…': {
        'en': 'Sign in…',
        'de': 'Anmelden…'},
    "Open the sign-in page of an agent's provider": {
        'en': "Open the sign-in page of an agent's provider",
        'de': 'Die Anmeldeseite des Anbieters eines Agenten öffnen'},
    'Open this page in your usual browser': {
        'en': 'Open this page in your usual browser',
        'de': 'Diese Seite in Ihrem gewohnten Browser öffnen'},
    'New tab (Ctrl+T)': {
        'en': 'New tab (Ctrl+T)',
        'de': 'Neuer Tab (Strg+T)'},
    'New tab': {
        'en': 'New tab',
        'de': 'Neuer Tab'},
    '{host} sends the file “{name}” ({size}). Save it?': {
        'en': '{host} sends the file “{name}” ({size}). Save it?',
        'de': '{host} sendet die Datei „{name}“ ({size}). Speichern?'},
    'Downloading “{name}”…': {
        'en': 'Downloading “{name}”…',
        'de': '„{name}“ wird heruntergeladen…'},
    "The app's browser needs QtWebEngine, which is not installed ({error}). {opened}": {
        'en': "The app's browser needs QtWebEngine, which is not installed ({error}). {opened}",
        'de': 'Der Browser der App braucht QtWebEngine, das nicht installiert ist ({error}). {opened}'},
    'Not opened: {host} is {address}, on this machine or the local network, which the browser never reaches.': {
        'en': 'Not opened: {host} is {address}, on this machine or the local network, which the browser never reaches.',
        'de': 'Nicht geöffnet: {host} ist {address}, auf diesem Rechner oder im lokalen Netz, das der Browser nie erreicht.'},
    'Not opened: {count} tabs are open already.': {
        'en': 'Not opened: {count} tabs are open already.',
        'de': 'Nicht geöffnet: Es sind schon {count} Tabs offen.'},
    'Save “{name}” in': {
        'en': 'Save “{name}” in',
        'de': '„{name}“ speichern in'},
    'Saved: {path}': {
        'en': 'Saved: {path}',
        'de': 'Gespeichert: {path}'},
    'Browser: {title}': {
        'en': 'Browser: {title}',
        'de': 'Browser: {title}'},
    'Save to a folder…': {
        'en': 'Save to a folder…',
        'de': 'In einem Ordner speichern…'},
    'No page visited yet': {
        'en': 'No page visited yet',
        'de': 'Noch keine Seite besucht'},
    'Not saved: {why}': {
        'en': 'Not saved: {why}',
        'de': 'Nicht gespeichert: {why}'},
    '“{name}” was not downloaded: {why}': {
        'en': '“{name}” was not downloaded: {why}',
        'de': '„{name}“ wurde nicht heruntergeladen: {why}'},
    'The page opened in the system browser.': {
        'en': 'The page opened in the system browser.',
        'de': 'Die Seite wurde im System-Browser geöffnet.'},
    # == file manager, review pass 5 ==
    '{path} is a mount point (another file system is mounted there): it is not deleted. Unmount it first, or delete what is in it from inside it.': {
        'en': '{path} is a mount point (another file system is mounted there): it is not deleted. Unmount it first, or delete what is in it from inside it.',
        'de': '{path} ist ein Einhängepunkt (dort ist ein anderes Dateisystem eingehängt): Es wird nicht gelöscht. Hängen Sie es zuerst aus, oder löschen Sie, was darin ist, von innen.'},
    'another file system is mounted there (a mount point): not walked': {
        'en': 'another file system is mounted there (a mount point): not walked',
        'de': 'dort ist ein anderes Dateisystem eingehängt (ein Einhängepunkt): nicht durchlaufen'},
    'Not counted: {list}': {
        'en': 'Not counted: {list}',
        'de': 'Nicht gezählt: {list}'},
    '{name} is a mount point (a file mounted there): a new file cannot be renamed over it. It can be written in place.': {
        'en': '{name} is a mount point (a file mounted there): a new file cannot be renamed over it. It can be written in place.',
        'de': '{name} ist ein Einhängepunkt (eine dort eingehängte Datei): Eine neue Datei kann nicht darüber umbenannt werden. Sie kann direkt beschrieben werden.'},
    'Copy files of another program to {host}?': {
        'en': 'Copy files of another program to {host}?',
        'de': 'Dateien eines anderen Programms nach {host} kopieren?'},
    "{count} item(s) that another program put on the clipboard or dropped here would be copied into {folder} on {host}, a host of sandbox-ai's where sandboxes run and agents may read them. An agent that reaches your desktop can put any of your files there. Copy them?": {
        'en': "{count} item(s) that another program put on the clipboard or dropped here would be copied into {folder} on {host}, a host of sandbox-ai's where sandboxes run and agents may read them. An agent that reaches your desktop can put any of your files there. Copy them?",
        'de': '{count} Einträge, die ein anderes Programm in die Zwischenablage gelegt oder hier abgelegt hat, würden nach {folder} auf {host} kopiert, einen Host von sandbox-ai, auf dem Sandboxen laufen und Agenten sie lesen können. Ein Agent, der Ihren Desktop erreicht, kann jede Ihrer Dateien dort hinlegen. Kopieren?'},
    'Copy to {host}': {
        'en': 'Copy to {host}',
        'de': 'Nach {host} kopieren'},
    # == file manager, review pass 7 ==
    'podman unshare took longer than {seconds} s and was stopped; what it changed so far stays changed.': {
        'en': 'podman unshare took longer than {seconds} s and was stopped; what it changed so far stays changed.',
        'de': 'podman unshare hat länger als {seconds} s gebraucht und wurde beendet; was es bis dahin geändert hat, bleibt geändert.'},
    'Close the window ({shortcut})': {
        'en': 'Close the window ({shortcut})',
        'de': 'Das Fenster schließen ({shortcut})'},
    # == file manager, review pass 8 ==
    'Changed while they were copied (the copy may not match the file; copy it again): {list}': {
        'en': 'Changed while they were copied (the copy may not match the file; copy it again): {list}',
        'de': 'Während des Kopierens geändert (die Kopie entspricht der Datei vielleicht nicht; kopieren Sie sie noch einmal): {list}'},
    '{error} What was copied so far stayed on {host}, not complete: {folder} - delete it there or copy again.': {
        'en': '{error} What was copied so far stayed on {host}, not complete: {folder} - delete it there or copy again.',
        'de': '{error} Was bis dahin kopiert war, ist auf {host} geblieben, unvollständig: {folder} – löschen Sie es dort oder kopieren Sie noch einmal.'},
    'Still saving': {
        'en': 'Still saving',
        'de': 'Wird noch gespeichert'},
    '{name} is being saved right now. Close the window anyway? The save goes on, but whether it succeeds is not shown then, and what was changed after Save is not saved.': {
        'en': '{name} is being saved right now. Close the window anyway? The save goes on, but whether it succeeds is not shown then, and what was changed after Save is not saved.',
        'de': '{name} wird gerade gespeichert. Das Fenster trotzdem schließen? Das Speichern läuft weiter, aber ob es gelingt, wird dann nicht angezeigt, und was nach „Speichern“ geändert wurde, wird nicht gespeichert.'},
    # == file manager, review pass 10 ==
    "An agent's files": {
        'en': "An agent's files",
        'de': 'Dateien eines Agenten'},
    "Treat the files of this remote system as an agent's: copied to this machine they are never executable and files that tools run are named; no set-ID or sticky bit is set there. On for sandbox-ai's hosts, where sandboxes run.": {
        'en': "Treat the files of this remote system as an agent's: copied to this machine they are never executable and files that tools run are named; no set-ID or sticky bit is set there. On for sandbox-ai's hosts, where sandboxes run.",
        'de': 'Die Dateien dieses entfernten Systems wie die eines Agenten behandeln: Auf diesen Rechner kopiert, sind sie nie ausführbar, und Dateien, die Werkzeuge ausführen, werden genannt; dort werden keine Set-ID- oder Sticky-Bits gesetzt. Eingeschaltet für die Hosts von sandbox-ai, auf denen Sandboxen laufen.'},
    "Not an agent's files?": {
        'en': "Not an agent's files?",
        'de': 'Keine Dateien eines Agenten?'},
    "Files of {host} are treated as an agent's: copied to this machine they are never executable, and files that tools run are named. Sandboxes of sandbox-ai run on its hosts, and their agents may have written any file there. Treat the files of this connection as your own?": {
        'en': "Files of {host} are treated as an agent's: copied to this machine they are never executable, and files that tools run are named. Sandboxes of sandbox-ai run on its hosts, and their agents may have written any file there. Treat the files of this connection as your own?",
        'de': 'Dateien von {host} werden wie die eines Agenten behandelt: Auf diesen Rechner kopiert, sind sie nie ausführbar, und Dateien, die Werkzeuge ausführen, werden genannt. Auf den Hosts von sandbox-ai laufen Sandboxen, und deren Agenten können dort jede Datei geschrieben haben. Die Dateien dieser Verbindung wie Ihre eigenen behandeln?'},
    'Treat as my own': {
        'en': 'Treat as my own',
        'de': 'Wie meine eigenen behandeln'},
    # == LLM servers: Models on the server (llm loaded, load, unload) ==
    'explicit': {
        'en': 'explicit',
        'de': 'ausdrücklich'},
    'JIT': {
        'en': 'JIT',
        'de': 'JIT'},
    'until idle': {
        'en': 'until idle',
        'de': 'bis zum Leerlauf'},
    'router (LRU)': {
        'en': 'router (LRU)',
        'de': 'Router (LRU)'},
    "for the server's run": {
        'en': "for the server's run",
        'de': 'solange der Server läuft'},
    'Loaded explicitly: it stays until it is unloaded.': {
        'en': 'Loaded explicitly: it stays until it is unloaded.',
        'de': 'Ausdrücklich geladen: Es bleibt, bis es entladen wird.'},
    "Loaded JIT (at its first request), with an idle TTL: LM Studio may unload it when another sandbox's model is loaded: Auto-Evict; see Help › Keeping models loaded on the server.": {
        'en': "Loaded JIT (at its first request), with an idle TTL: LM Studio may unload it when another sandbox's model is loaded: Auto-Evict; see Help › Keeping models loaded on the server.",
        'de': 'Per JIT geladen (bei seiner ersten Anfrage), mit einer Leerlauf-TTL: LM Studio kann es entladen, wenn das Modell einer anderen Sandbox geladen wird: Auto-Evict; siehe Hilfe › Modelle auf dem Server geladen halten.'},
    'Ollama unloads it when it was idle for its keep_alive (Expires), or when memory runs short; each request sets the time again.': {
        'en': 'Ollama unloads it when it was idle for its keep_alive (Expires), or when memory runs short; each request sets the time again.',
        'de': 'Ollama entlädt es, wenn es für sein keep_alive unbenutzt war (Läuft ab), oder wenn der Speicher knapp wird; jede Anfrage setzt die Zeit neu.'},
    "llama.cpp's router unloads the least recently used model beyond --models-max or its memory.": {
        'en': "llama.cpp's router unloads the least recently used model beyond --models-max or its memory.",
        'de': 'Der Router von llama.cpp entlädt über --models-max oder seinen Speicher hinaus das am längsten ungenutzte Modell.'},
    'The server serves it for as long as it runs; nothing loads or unloads it.': {
        'en': 'The server serves it for as long as it runs; nothing loads or unloads it.',
        'de': 'Der Server bietet es an, solange er läuft; nichts lädt oder entlädt es.'},
    'Instance': {
        'en': 'Instance',
        'de': 'Instanz'},
    'Expires': {
        'en': 'Expires',
        'de': 'Läuft ab'},
    'size {size}': {
        'en': 'size {size}',
        'de': 'Größe {size}'},
    'JIT (unloaded after {seconds} s idle)': {
        'en': 'JIT (unloaded after {seconds} s idle)',
        'de': 'JIT (entladen nach {seconds} s Leerlauf)'},
    'not reported': {
        'en': 'not reported',
        'de': 'nicht gemeldet'},
    'never (until unloaded)': {
        'en': 'never (until unloaded)',
        'de': 'nie (bis zum Entladen)'},
    'The context is a number of tokens from {low} to {high}.': {
        'en': 'The context is a number of tokens from {low} to {high}.',
        'de': 'Der Kontext ist eine Anzahl Tokens von {low} bis {high}.'},
    'The time is a number of seconds from 1 on; empty: it stays until it is unloaded.': {
        'en': 'The time is a number of seconds from 1 on; empty: it stays until it is unloaded.',
        'de': 'Die Zeit ist eine Anzahl Sekunden ab 1; leer: Es bleibt, bis es entladen wird.'},
    'Choose a model first.': {
        'en': 'Choose a model first.',
        'de': 'Wählen Sie zuerst ein Modell.'},
    'Choose a loaded model first.': {
        'en': 'Choose a loaded model first.',
        'de': 'Wählen Sie zuerst ein geladenes Modell.'},
    'not a list of loaded models': {
        'en': 'not a list of loaded models',
        'de': 'keine Liste geladener Modelle'},
    'Used by the running sandboxes: {names}': {
        'en': 'Used by the running sandboxes: {names}',
        'de': 'Genutzt von den laufenden Sandboxen: {names}'},
    "Unload {model} from {name}? It leaves the server's memory; a later request loads it again.": {
        'en': "Unload {model} from {name}? It leaves the server's memory; a later request loads it again.",
        'de': '{model} aus {name} entladen? Es verlässt den Speicher des Servers; eine spätere Anfrage lädt es wieder.'},
    '(reconnecting)': {
        'en': '(reconnecting)',
        'de': '(verbindet neu)'},
    'Load a model on {name}': {
        'en': 'Load a model on {name}',
        'de': 'Ein Modell auf {name} laden'},
    'The model to load (sandbox-ai llm models lists them)': {
        'en': 'The model to load (sandbox-ai llm models lists them)',
        'de': 'Das zu ladende Modell (sandbox-ai llm models listet sie)'},
    "Tokens the model is loaded with; empty: num_ctx of its parameters (Advanced settings…), else the server's own": {
        'en': "Tokens the model is loaded with; empty: num_ctx of its parameters (Advanced settings…), else the server's own",
        'de': 'Tokens, mit denen das Modell geladen wird; leer: num_ctx seiner Parameter (Erweiterte Einstellungen…), sonst der eigene Wert des Servers'},
    'Unload after idle (seconds)': {
        'en': 'Unload after idle (seconds)',
        'de': 'Nach Leerlauf entladen (Sekunden)'},
    'Ollama unloads the model after this many seconds without a request; empty: it stays until it is unloaded': {
        'en': 'Ollama unloads the model after this many seconds without a request; empty: it stays until it is unloaded',
        'de': 'Ollama entlädt das Modell nach so vielen Sekunden ohne Anfrage; leer: Es bleibt, bis es entladen wird'},
    'Loading {model}…': {
        'en': 'Loading {model}…',
        'de': '{model} wird geladen…'},
    'Models on the server {name}': {
        'en': 'Models on the server {name}',
        'de': 'Modelle auf dem Server {name}'},
    'Loaded models': {
        'en': 'Loaded models',
        'de': 'Geladene Modelle'},
    'What the server may unload': {
        'en': 'What the server may unload',
        'de': 'Was der Server entladen kann'},
    'Load…': {
        'en': 'Load…',
        'de': 'Laden…'},
    'Unload…': {
        'en': 'Unload…',
        'de': 'Entladen…'},
    'Keep loaded': {
        'en': 'Keep loaded',
        'de': 'Geladen halten'},
    'Asking {name}…': {
        'en': 'Asking {name}…',
        'de': '{name} wird gefragt…'},
    'sandbox-ai llm load refused it: {error}': {
        'en': 'sandbox-ai llm load refused it: {error}',
        'de': 'sandbox-ai llm load hat es abgelehnt: {error}'},
    'Unloading {model}…': {
        'en': 'Unloading {model}…',
        'de': '{model} wird entladen…'},
    '{model} is unloaded.': {
        'en': '{model} is unloaded.',
        'de': '{model} ist entladen.'},
    "The model is loaded explicitly: it stays until it is unloaded, and LM Studio's Auto-Evict leaves it alone.": {
        'en': "The model is loaded explicitly: it stays until it is unloaded, and LM Studio's Auto-Evict leaves it alone.",
        'de': 'Das Modell wird ausdrücklich geladen: Es bleibt, bis es entladen wird, und Auto-Evict von LM Studio lässt es in Ruhe.'},
    "What {name} has loaded now, as its API reports it, and the running sandboxes that use each model. A JIT model (LM Studio) may be unloaded when another sandbox's model is loaded: Keep loaded loads it explicitly.": {
        'en': "What {name} has loaded now, as its API reports it, and the running sandboxes that use each model. A JIT model (LM Studio) may be unloaded when another sandbox's model is loaded: Keep loaded loads it explicitly.",
        'de': 'Was {name} jetzt geladen hat, wie seine API es meldet, und die laufenden Sandboxen, die jedes Modell nutzen. Ein JIT-Modell (LM Studio) kann entladen werden, wenn das Modell einer anderen Sandbox geladen wird: Geladen halten lädt es ausdrücklich.'},
    'Load a model': {
        'en': 'Load a model',
        'de': 'Ein Modell laden'},
    'Load a model explicitly (sandbox-ai llm load): it stays until it is unloaded': {
        'en': 'Load a model explicitly (sandbox-ai llm load): it stays until it is unloaded',
        'de': 'Ein Modell ausdrücklich laden (sandbox-ai llm load): Es bleibt, bis es entladen wird'},
    'Unload the model': {
        'en': 'Unload the model',
        'de': 'Das Modell entladen'},
    'Unload the selected model or instance (sandbox-ai llm unload); asked first': {
        'en': 'Unload the selected model or instance (sandbox-ai llm unload); asked first',
        'de': 'Das gewählte Modell oder die gewählte Instanz entladen (sandbox-ai llm unload); mit Rückfrage'},
    'Load the selected JIT model explicitly, so that the server does not unload it for another model (the JIT instance goes first: never twice in memory)': {
        'en': 'Load the selected JIT model explicitly, so that the server does not unload it for another model (the JIT instance goes first: never twice in memory)',
        'de': 'Das gewählte JIT-Modell ausdrücklich laden, damit der Server es nicht für ein anderes Modell entlädt (die JIT-Instanz geht zuerst: nie zweimal im Speicher)'},
    'Ask the server again': {
        'en': 'Ask the server again',
        'de': 'Den Server erneut fragen'},
    "LM Studio may unload {models} when another sandbox's model is loaded: Auto-Evict; see Help › Keeping models loaded on the server. Keep loaded loads it explicitly.": {
        'en': "LM Studio may unload {models} when another sandbox's model is loaded: Auto-Evict; see Help › Keeping models loaded on the server. Keep loaded loads it explicitly.",
        'de': 'LM Studio kann {models} entladen, wenn das Modell einer anderen Sandbox geladen wird: Auto-Evict; siehe Hilfe › Modelle auf dem Server geladen halten. Geladen halten lädt es ausdrücklich.'},
    '{name} does not report what it has loaded.': {
        'en': '{name} does not report what it has loaded.',
        'de': '{name} meldet nicht, was es geladen hat.'},
    'Loaded on {name}: {count}': {
        'en': 'Loaded on {name}: {count}',
        'de': 'Geladen auf {name}: {count}'},
    "This server's API loads no model.": {
        'en': "This server's API loads no model.",
        'de': 'Die API dieses Servers lädt kein Modell.'},
    'Reading its models…': {
        'en': 'Reading its models…',
        'de': 'Seine Modelle werden gelesen…'},
    "This server's API unloads no model.": {
        'en': "This server's API unloads no model.",
        'de': 'Die API dieses Servers entlädt kein Modell.'},
    'Select a loaded model first.': {
        'en': 'Select a loaded model first.',
        'de': 'Wählen Sie zuerst ein geladenes Modell.'},
    '{model} is loaded.': {
        'en': '{model} is loaded.',
        'de': '{model} ist geladen.'},
    'The running sandboxes {names} use it: their next request waits for it to load again (or fails).': {
        'en': 'The running sandboxes {names} use it: their next request waits for it to load again (or fails).',
        'de': 'Die laufenden Sandboxen {names} nutzen es: Ihre nächste Anfrage wartet, bis es wieder geladen ist (oder schlägt fehl).'},
    'Unload': {
        'en': 'Unload',
        'de': 'Entladen'},
    'Not unloaded.': {
        'en': 'Not unloaded.',
        'de': 'Nicht entladen.'},
    'Could not unload {model}: {error}': {
        'en': 'Could not unload {model}: {error}',
        'de': '{model} konnte nicht entladen werden: {error}'},
    'The sandbox-ai of {host} has no llm loaded yet: update it there (Hosts › Update sandbox-ai).': {
        'en': 'The sandbox-ai of {host} has no llm loaded yet: update it there (Hosts › Update sandbox-ai).',
        'de': 'Das sandbox-ai von {host} hat noch kein llm loaded: Aktualisieren Sie es dort (Hosts › sandbox-ai aktualisieren).'},
    'Could not read what {name} has loaded: {error}': {
        'en': 'Could not read what {name} has loaded: {error}',
        'de': 'Was {name} geladen hat, konnte nicht gelesen werden: {error}'},
    'It is loaded explicitly already.': {
        'en': 'It is loaded explicitly already.',
        'de': 'Es ist schon ausdrücklich geladen.'},
    '{model} is loaded and the running sandboxes {names} use it: loading it again takes it from them for a moment (their next request waits for it or fails). Load it again?': {
        'en': '{model} is loaded and the running sandboxes {names} use it: loading it again takes it from them for a moment (their next request waits for it or fails). Load it again?',
        'de': '{model} ist geladen, und die laufenden Sandboxen {names} nutzen es: Erneutes Laden nimmt es ihnen für einen Moment (ihre nächste Anfrage wartet darauf oder schlägt fehl). Erneut laden?'},
    'Load again': {
        'en': 'Load again',
        'de': 'Erneut laden'},
    'Not loaded.': {
        'en': 'Not loaded.',
        'de': 'Nicht geladen.'},
    'Models on the server…': {
        'en': 'Models on the server…',
        'de': 'Modelle auf dem Server…'},
    'Models on the server': {
        'en': 'Models on the server',
        'de': 'Modelle auf dem Server'},
    'What the server has loaded now (JIT or explicit, the running sandboxes using each model): load, unload and keep models loaded (sandbox-ai llm loaded, load, unload)': {
        'en': 'What the server has loaded now (JIT or explicit, the running sandboxes using each model): load, unload and keep models loaded (sandbox-ai llm loaded, load, unload)',
        'de': 'Was der Server jetzt geladen hat (JIT oder ausdrücklich, die laufenden Sandboxen, die jedes Modell nutzen): Modelle laden, entladen und geladen halten (sandbox-ai llm loaded, load, unload)'},
    "JIT: LM Studio may unload it when another sandbox's model is loaded (Auto-Evict; Help › Keeping models loaded on the server)": {
        'en': "JIT: LM Studio may unload it when another sandbox's model is loaded (Auto-Evict; Help › Keeping models loaded on the server)",
        'de': 'JIT: LM Studio kann es entladen, wenn das Modell einer anderen Sandbox geladen wird (Auto-Evict; Hilfe › Modelle auf dem Server geladen halten)'},
    # == terminal tabs: a link of a run behind Tor or a VPN ==
    'This sandbox runs through Tor: {url} is not opened on this computer, which would reach it with your own address, in clear text past Tor. Copy the link and open it in Tor Browser.': {
        'en': 'This sandbox runs through Tor: {url} is not opened on this computer, which would reach it with your own address, in clear text past Tor. Copy the link and open it in Tor Browser.',
        'de': 'Diese Sandbox läuft über Tor: {url} wird nicht auf diesem Rechner geöffnet, der sie mit Ihrer eigenen Adresse erreichen würde, im Klartext an Tor vorbei. Kopieren Sie den Link und öffnen Sie ihn im Tor Browser.'},
    'This sandbox starts behind the VPN or Tor profile {name}: {url} is not opened on this computer, which would reach it past the VPN or Tor. Copy the link and open it in a browser behind it (Tor Browser for Tor).': {
        'en': 'This sandbox starts behind the VPN or Tor profile {name}: {url} is not opened on this computer, which would reach it past the VPN or Tor. Copy the link and open it in a browser behind it (Tor Browser for Tor).',
        'de': 'Diese Sandbox startet hinter dem VPN- oder Tor-Profil {name}: {url} wird nicht auf diesem Rechner geöffnet, der sie am VPN oder an Tor vorbei erreichen würde. Kopieren Sie den Link und öffnen Sie ihn in einem Browser dahinter (Tor Browser für Tor).'},
    "This sandbox runs through the VPN {name}: a browser on this computer opens {url} with this computer's own address, past the VPN.": {
        'en': "This sandbox runs through the VPN {name}: a browser on this computer opens {url} with this computer's own address, past the VPN.",
        'de': 'Diese Sandbox läuft über das VPN {name}: Ein Browser auf diesem Rechner öffnet {url} mit der eigenen Adresse dieses Rechners, am VPN vorbei.'},
    'Open anyway, past the VPN': {
        'en': 'Open anyway, past the VPN',
        'de': 'Trotzdem öffnen, am VPN vorbei'},
    # == Hermes Agent: its name, its features on the Board ==
    'Hermes Agent': {
        'en': 'Hermes Agent',
        'de': 'Hermes Agent'},
    '--hermes-enable is for Hermes only.': {
        'en': '--hermes-enable is for Hermes only.',
        'de': '--hermes-enable gilt nur für Hermes.'},
    'Hermes: {features} turned on (their hosts open)': {
        'en': 'Hermes: {features} turned on (their hosts open)',
        'de': 'Hermes: {features} eingeschaltet (ihre Hosts offen)'},
    # == Goose: its name, its features on the Board ==
    'Goose': {
        'en': 'Goose',
        'de': 'Goose'},
    'OpenHands': {
        'en': 'OpenHands',
        'de': 'OpenHands'},
    '--goose-enable is for Goose only.': {
        'en': '--goose-enable is for Goose only.',
        'de': '--goose-enable gilt nur für Goose.'},
    'Goose: {features} turned on (their hosts open)': {
        'en': 'Goose: {features} turned on (their hosts open)',
        'de': 'Goose: {features} eingeschaltet (ihre Hosts offen)'},
    '--openhands-enable is for OpenHands only.': {
        'en': '--openhands-enable is for OpenHands only.',
        'de': '--openhands-enable gilt nur für OpenHands.'},
    'OpenHands: {features} turned on (their hosts open)': {
        'en': 'OpenHands: {features} turned on (their hosts open)',
        'de': 'OpenHands: {features} eingeschaltet (ihre Hosts offen)'},
    # == nanobot: its name, its features on the Board ==
    'nanobot': {
        'en': 'nanobot',
        'de': 'nanobot'},
    '--nanobot-enable is for nanobot only.': {
        'en': '--nanobot-enable is for nanobot only.',
        'de': '--nanobot-enable gilt nur für nanobot.'},
    'nanobot: {features} turned on (their hosts open)': {
        'en': 'nanobot: {features} turned on (their hosts open)',
        'de': 'nanobot: {features} eingeschaltet (ihre Hosts offen)'},
    # == OpenCode 2: its name, its features on the Board ==
    'OpenCode 2': {
        'en': 'OpenCode 2',
        'de': 'OpenCode 2'},
    '--opencode2-enable is for OpenCode 2 only.': {
        'en': '--opencode2-enable is for OpenCode 2 only.',
        'de': '--opencode2-enable gilt nur für OpenCode 2.'},
    'OpenCode 2: {features} turned on (their hosts open)': {
        'en': 'OpenCode 2: {features} turned on (their hosts open)',
        'de': 'OpenCode 2: {features} eingeschaltet (ihre Hosts offen)'},
    # == Letta Code: its name, its features on the Board ==
    'Letta Code': {
        'en': 'Letta Code',
        'de': 'Letta Code'},
    '--letta-enable is for Letta Code only.': {
        'en': '--letta-enable is for Letta Code only.',
        'de': '--letta-enable gilt nur für Letta Code.'},
    'Letta Code: {features} turned on (their hosts open)': {
        'en': 'Letta Code: {features} turned on (their hosts open)',
        'de': 'Letta Code: {features} eingeschaltet (ihre Hosts offen)'},
    # == Pi: its name, its features on the Board ==
    'Pi': {
        'en': 'Pi',
        'de': 'Pi'},
    '--pi-enable is for Pi only.': {
        'en': '--pi-enable is for Pi only.',
        'de': '--pi-enable gilt nur für Pi.'},
    'Pi: {features} turned on (their hosts open)': {
        'en': 'Pi: {features} turned on (their hosts open)',
        'de': 'Pi: {features} eingeschaltet (ihre Hosts offen)'},
    'oh-my-pi': {
        'en': 'oh-my-pi',
        'de': 'oh-my-pi'},
    "oh-my-pi's --hide-thinking (display only)": {
        'en': "oh-my-pi's --hide-thinking (display only)",
        'de': '--hide-thinking von oh-my-pi (nur die Anzeige)'},
    '--omp-enable is for oh-my-pi only.': {
        'en': '--omp-enable is for oh-my-pi only.',
        'de': '--omp-enable gilt nur für oh-my-pi.'},
    'oh-my-pi: {features} turned on (their hosts open)': {
        'en': 'oh-my-pi: {features} turned on (their hosts open)',
        'de': 'oh-my-pi: {features} eingeschaltet (ihre Hosts offen)'},
    # == DeepSeek Harness and Qwen Code: their names, Qwen Code's features on the Board ==
    'DeepSeek Harness': {
        'en': 'DeepSeek Harness',
        'de': 'DeepSeek Harness'},
    'Qwen Code': {
        'en': 'Qwen Code',
        'de': 'Qwen Code'},
    '--qwen-enable is for Qwen Code only.': {
        'en': '--qwen-enable is for Qwen Code only.',
        'de': '--qwen-enable gilt nur für Qwen Code.'},
    'Qwen Code: {features} turned on (their hosts open)': {
        'en': 'Qwen Code: {features} turned on (their hosts open)',
        'de': 'Qwen Code: {features} eingeschaltet (ihre Hosts offen)'},
    # == ARTEX (--artex): the Board's part, its guide and badge ==
    'ARTEX': {
        'en': 'ARTEX',
        'de': 'ARTEX'},
    "ARTEX, an AI penetration-testing platform, in its own container beside the agent (Podman), on the agent's network: its targets only what the allow-list opens; its console on this computer's 127.0.0.1 (sandbox-ai artex console)": {
        'en': "ARTEX, an AI penetration-testing platform, in its own container beside the agent (Podman), on the agent's network: its targets only what the allow-list opens; its console on this computer's 127.0.0.1 (sandbox-ai artex console)",
        'de': 'ARTEX, eine KI-Plattform für Penetrationstests, in einem eigenen Container neben dem Agenten (Podman), im Netz des Agenten: seine Ziele nur, was die Erlaubnisliste öffnet; seine Konsole auf 127.0.0.1 dieses Rechners (sandbox-ai artex console)'},
    "ARTEX's own agents run shell commands, scanners and a browser without asking; its targets are only what the allow-list opens": {
        'en': "ARTEX's own agents run shell commands, scanners and a browser without asking; its targets are only what the allow-list opens",
        'de': "ARTEX' eigene Agenten führen Shell-Befehle, Scanner und einen Browser ohne Rückfrage aus; seine Ziele sind nur, was die Erlaubnisliste öffnet"},
    "ARTEX beside the agent (its image: sandbox-ai build artex); its console on this computer's 127.0.0.1, its password: sandbox-ai artex console.": {
        'en': "ARTEX beside the agent (its image: sandbox-ai build artex); its console on this computer's 127.0.0.1, its password: sandbox-ai artex console.",
        'de': 'ARTEX neben dem Agenten (sein Image: sandbox-ai build artex); seine Konsole auf 127.0.0.1 dieses Rechners, ihr Passwort: sandbox-ai artex console.'},
    "ARTEX's data": {
        'en': "ARTEX's data",
        'de': "ARTEX' Daten"},
    'Its database and findings: kept with the session (the default), or new at every start.': {
        'en': 'Its database and findings: kept with the session (the default), or new at every start.',
        'de': 'Seine Datenbank und Funde: mit der Sitzung behalten (Vorgabe) oder bei jedem Start neu.'},
    'Console port': {
        'en': 'Console port',
        'de': 'Konsolen-Port'},
    "The port of this computer's 127.0.0.1 for its console. Empty: 8787, or the next free one.": {
        'en': "The port of this computer's 127.0.0.1 for its console. Empty: 8787, or the next free one.",
        'de': 'Der Port auf 127.0.0.1 dieses Rechners für seine Konsole. Leer: 8787 oder der nächste freie.'},
    # == Cairn (--cairn): the Board's part, its guide and badge ==
    'Cairn': {
        'en': 'Cairn',
        'de': 'Cairn'},
    "Cairn, a board of facts, intents and hints that several agents work on together: in its own container beside the agent (Podman), opened in the sandbox's browser. The session's agents are its workers, each with its own login and model": {
        'en': "Cairn, a board of facts, intents and hints that several agents work on together: in its own container beside the agent (Podman), opened in the sandbox's browser. The session's agents are its workers, each with its own login and model",
        'de': 'Cairn, ein Board aus Fakten, Absichten und Hinweisen, an dem mehrere Agenten gemeinsam arbeiten: in einem eigenen Container neben dem Agenten (Podman), geöffnet im Browser der Sandbox. Die Agenten der Sitzung sind seine Worker, jeder mit eigener Anmeldung und eigenem Modell'},
    "Cairn starts the session's agents as its workers on its own, without their approval prompts (the sandbox stays in force); every task spends your models' usage": {
        'en': "Cairn starts the session's agents as its workers on its own, without their approval prompts (the sandbox stays in force); every task spends your models' usage",
        'de': 'Cairn startet die Agenten der Sitzung von sich aus als seine Worker, ohne ihre Rückfragen (die Sandbox gilt weiter); jede Aufgabe verbraucht Ihr Kontingent'},
    "Cairn's board": {
        'en': "Cairn's board",
        'de': 'Cairns Board'},
    "Cairn beside the agent (its image: sandbox-ai build cairn); its board opens in the sandbox's browser.": {
        'en': "Cairn beside the agent (its image: sandbox-ai build cairn); its board opens in the sandbox's browser.",
        'de': 'Cairn neben dem Agenten (sein Image: sandbox-ai build cairn); sein Board öffnet sich im Browser der Sandbox.'},
    'Workers': {
        'en': 'Workers',
        'de': 'Worker'},
    "The session's agents that work for Cairn - any harness - each with a model of its own if you like: claude=sonnet,codex. Empty: every agent of the session, with its own model, the best supported first.": {
        'en': "The session's agents that work for Cairn - any harness - each with a model of its own if you like: claude=sonnet,codex. Empty: every agent of the session, with its own model, the best supported first.",
        'de': 'Die Agenten der Sitzung, die für Cairn arbeiten - jedes Harness -, auf Wunsch jeder mit eigenem Modell: claude=sonnet,codex. Leer: jeder Agent der Sitzung, mit seinem eigenen Modell, der am besten unterstützte zuerst.'},
    'Starting point': {
        'en': 'Starting point',
        'de': 'Ausgangslage'},
    'What is given: the target and the scope. With a goal, the project is made at the start.': {
        'en': 'What is given: the target and the scope. With a goal, the project is made at the start.',
        'de': 'Was gegeben ist: Ziel und Umfang. Mit einem Ziel wird das Projekt beim Start angelegt.'},
    'Goal': {
        'en': 'Goal',
        'de': 'Ziel'},
    'What counts as done.': {
        'en': 'What counts as done.',
        'de': 'Was als erledigt gilt.'},
    'First hint': {
        'en': 'First hint',
        'de': 'Erster Hinweis'},
    'A first hint for the workers.': {
        'en': 'A first hint for the workers.',
        'de': 'Ein erster Hinweis für die Worker.'},
    'Board data': {
        'en': 'Board data',
        'de': 'Daten des Boards'},
    'Its database: new at every start, or kept with the session.': {
        'en': 'Its database: new at every start, or kept with the session.',
        'de': 'Seine Datenbank: bei jedem Start neu oder mit der Sitzung behalten.'},
    'new at every start': {
        'en': 'new at every start',
        'de': 'bei jedem Start neu'},
    'kept with the session': {
        'en': 'kept with the session',
        'de': 'mit der Sitzung behalten'},
    # == the sandbox's own browser (--browser): the Browser button, its window, the board ==
    'The browser keeps its profile (logins, cookies) in {path}': {
        'en': 'The browser keeps its profile (logins, cookies) in {path}',
        'de': 'Der Browser behält sein Profil (Anmeldungen, Cookies) in {path}'},
    "A browser in its own container beside the agent (Podman), on the agent's network: firewall, proxy, approvals, kill switch, VPN or Tor. For you, for the agent or both; Tor Browser only behind a Tor profile, not inspected": {
        'en': "A browser in its own container beside the agent (Podman), on the agent's network: firewall, proxy, approvals, kill switch, VPN or Tor. For you, for the agent or both; Tor Browser only behind a Tor profile, not inspected",
        'de': 'Ein Browser in einem eigenen Container neben dem Agenten (Podman), im Netz des Agenten: Firewall, Proxy, Rückfragen, Kill-Switch, VPN oder Tor. Für Sie, für den Agenten oder beide; Tor Browser nur hinter einem Tor-Profil, nicht untersucht'},
    'The agent drives the browser (its control port 127.0.0.1:9222 in the pod)': {
        'en': 'The agent drives the browser (its control port 127.0.0.1:9222 in the pod)',
        'de': 'Der Agent steuert den Browser (sein Steuerungs-Port 127.0.0.1:9222 im Pod)'},
    'whatever you sign in to there, the agent can use': {
        'en': 'whatever you sign in to there, the agent can use',
        'de': 'wofür Sie sich dort anmelden, kann der Agent nutzen'},
    "Which browser runs beside the agent (its image: sandbox-ai build browser; Tor Browser's: sandbox-ai build torbrowser, only with a Tor profile as the VPN).": {
        'en': "Which browser runs beside the agent (its image: sandbox-ai build browser; Tor Browser's: sandbox-ai build torbrowser, only with a Tor profile as the VPN).",
        'de': 'Welcher Browser neben dem Agenten läuft (sein Image: sandbox-ai build browser; das des Tor Browsers: sandbox-ai build torbrowser, nur mit einem Tor-Profil als VPN).'},
    'Who drives it': {
        'en': 'Who drives it',
        'de': 'Wer ihn steuert'},
    'The agent drives Tor Browser: it is not inspected by the connection proxy at all - the allow-list, the DNS blocklists, the secret guard, canaries, the privacy check and approvals do not apply - it can change its settings, and sites can tell it is driven': {
        'en': 'The agent drives Tor Browser: it is not inspected by the connection proxy at all - the allow-list, the DNS blocklists, the secret guard, canaries, the privacy check and approvals do not apply - it can change its settings, and sites can tell it is driven',
        'de': 'Der Agent steuert den Tor Browser: Der Verbindungs-Proxy prüft ihn gar nicht - Freigabeliste, DNS-Sperrlisten, Geheimnis-Wächter, Canaries, Datenschutzprüfung und Rückfragen gelten nicht -, er kann seine Einstellungen ändern, und Websites können erkennen, dass er gesteuert wird'},
    'You (in its tab in the app), the agent (DevTools or WebDriver BiDi in the sandbox) or both.': {
        'en': 'You (in its tab in the app), the agent (DevTools or WebDriver BiDi in the sandbox) or both.',
        'de': 'Sie (in seinem Tab in der App), der Agent (DevTools oder WebDriver BiDi in der Sandbox) oder beide.'},
    '`fresh` (new at every start), `session` (kept with the session) or a folder of yours.': {
        'en': '`fresh` (new at every start), `session` (kept with the session) or a folder of yours.',
        'de': '`fresh` (bei jedem Start neu), `session` (mit der Sitzung behalten) oder ein Ordner von Ihnen.'},
    'you': {
        'en': 'you',
        'de': 'Sie'},
    'you and the agent': {
        'en': 'you and the agent',
        'de': 'Sie und der Agent'},
    'Browser: {name}': {
        'en': 'Browser: {name}',
        'de': 'Browser: {name}'},
    'Open in its own window': {
        'en': 'Open in its own window',
        'de': 'In eigenem Fenster öffnen'},
    'Back into the tabs': {
        'en': 'Back into the tabs',
        'de': 'Zurück in die Tabs'},
    "Show this browser as a tab of Terminals again, beside its session's terminal": {
        'en': "Show this browser as a tab of Terminals again, beside its session's terminal",
        'de': 'Diesen Browser wieder als Tab unter Terminals zeigen, neben dem Terminal seiner Sitzung'},
    'The browser of {name} is open in Terminals': {
        'en': 'The browser of {name} is open in Terminals',
        'de': 'Der Browser von {name} ist unter Terminals geöffnet'},
    "Its browser's display cannot be opened: {path} is refused ({why}).": {
        'en': "Its browser's display cannot be opened: {path} is refused ({why}).",
        'de': 'Die Anzeige seines Browsers lässt sich nicht öffnen: {path} wird abgelehnt ({why}).'},
    'It does not run: its browser starts with it (Resume).': {
        'en': 'It does not run: its browser starts with it (Resume).',
        'de': 'Er läuft nicht: Sein Browser startet mit ihm (Fortsetzen).'},
    'Not now: {why}': {
        'en': 'Not now: {why}',
        'de': 'Gerade nicht: {why}'},
    'Only you drive this browser; the agent cannot reach it.': {
        'en': 'Only you drive this browser; the agent cannot reach it.',
        'de': 'Nur Sie steuern diesen Browser; der Agent erreicht ihn nicht.'},
    'Behind Tor this is {name}, not Tor Browser: sites can fingerprint it and link its visits to each other (and to '
    'you, if you sign in). Use Tor Browser for anonymity.': {
        'en': 'Behind Tor this is {name}, not Tor Browser: sites can fingerprint it and link its visits to each other '
              '(and to you, if you sign in). Use Tor Browser for anonymity.',
        'de': 'Hinter Tor ist das {name}, kein Tor Browser: Websites können seinen Fingerabdruck nehmen und seine '
              'Besuche miteinander verknüpfen (und mit Ihnen, wenn Sie sich anmelden). Für Anonymität nehmen Sie Tor '
              'Browser.'},
    'You and the agent drive this browser: whatever you sign in to here, the agent can use.': {
        'en': 'You and the agent drive this browser: whatever you sign in to here, the agent can use.',
        'de': 'Sie und der Agent steuern diesen Browser: Wofür Sie sich hier anmelden, kann der Agent nutzen.'},
    'The agent drives this browser; you watch (and may take over).': {
        'en': 'The agent drives this browser; you watch (and may take over).',
        'de': 'Der Agent steuert diesen Browser; Sie sehen zu (und können übernehmen).'},
    'Browser of {name}': {
        'en': 'Browser of {name}',
        'de': 'Browser von {name}'},
    'not a socket': {
        'en': 'not a socket',
        'de': 'kein Socket'},
    'not yours': {
        'en': 'not yours',
        'de': 'nicht Ihrer'},
    'the server refused: {reason}': {
        'en': 'the server refused: {reason}',
        'de': 'der Server lehnte ab: {reason}'},
    'Select a start first.': {
        'en': 'Select a start first.',
        'de': 'Wählen Sie zuerst einen Start.'},
    'This start has no browser of its own (start it with --browser).': {
        'en': 'This start has no browser of its own (start it with --browser).',
        'de': 'Dieser Start hat keinen eigenen Browser (starten Sie ihn mit --browser).'},
    "Its browser's display is a socket on that host: only a browser of this machine is shown here.": {
        'en': "Its browser's display is a socket on that host: only a browser of this machine is shown here.",
        'de': 'Die Anzeige seines Browsers ist ein Socket auf jenem Host: Hier wird nur ein Browser dieses Rechners gezeigt.'},
    'Only the agent drives this browser (--browser-control agent): it has no display for you.': {
        'en': 'Only the agent drives this browser (--browser-control agent): it has no display for you.',
        'de': 'Nur der Agent steuert diesen Browser (--browser-control agent): Er hat keine Anzeige für Sie.'},
    'not an absolute path': {
        'en': 'not an absolute path',
        'de': 'kein absoluter Pfad'},
    'its folder is not yours alone': {
        'en': 'its folder is not yours alone',
        'de': 'sein Ordner gehört nicht Ihnen allein'},
    'it is not there (yet)': {
        'en': 'it is not there (yet)',
        'de': 'er ist (noch) nicht da'},
    "The browser's display": {
        'en': "The browser's display",
        'de': 'Die Anzeige des Browsers'},
    "Connecting to the browser's display…": {
        'en': "Connecting to the browser's display…",
        'de': 'Verbindung mit der Anzeige des Browsers…'},
    'Share the clipboard': {
        'en': 'Share the clipboard',
        'de': 'Zwischenablage teilen'},
    'Off: nothing you copy reaches the browser, nothing copied there reaches your clipboard. On: both ways, while this window is open': {
        'en': 'Off: nothing you copy reaches the browser, nothing copied there reaches your clipboard. On: both ways, while this window is open',
        'de': 'Aus: Nichts, was Sie kopieren, erreicht den Browser, nichts dort Kopiertes erreicht Ihre Zwischenablage. An: in beide Richtungen, solange dieses Fenster offen ist'},
    'Reconnect': {
        'en': 'Reconnect',
        'de': 'Neu verbinden'},
    "Connect to the browser's display again": {
        'en': "Connect to the browser's display again",
        'de': 'Erneut mit der Anzeige des Browsers verbinden'},
    'Connected: {width}×{height}': {
        'en': 'Connected: {width}×{height}',
        'de': 'Verbunden: {width}×{height}'},
    "The browser's display socket {path} is refused: {why}": {
        'en': "The browser's display socket {path} is refused: {why}",
        'de': 'Der Anzeige-Socket des Browsers {path} wird abgelehnt: {why}'},
    'not a VNC server': {
        'en': 'not a VNC server',
        'de': 'kein VNC-Server'},
    'an RFB version this viewer does not speak': {
        'en': 'an RFB version this viewer does not speak',
        'de': 'eine RFB-Version, die diese Ansicht nicht spricht'},
    "the server's name is too long": {
        'en': "the server's name is too long",
        'de': 'der Name des Servers ist zu lang'},
    'the server names a display of {width}x{height}': {
        'en': 'the server names a display of {width}x{height}',
        'de': 'der Server nennt eine Anzeige von {width}x{height}'},
    'Esc closes this window; Shift+Esc sends Esc to the browser.': {
        'en': 'Esc closes this window; Shift+Esc sends Esc to the browser.',
        'de': 'Esc schließt dieses Fenster; Umschalt+Esc schickt Esc an den Browser.'},
    "Waiting for the browser's display (it starts)…": {
        'en': "Waiting for the browser's display (it starts)…",
        'de': 'Es wird auf die Anzeige des Browsers gewartet (er startet)…'},
    "the server asks for a password; the browser's display needs none": {
        'en': "the server asks for a password; the browser's display needs none",
        'de': 'der Server verlangt ein Passwort; die Anzeige des Browsers braucht keines'},
    'the server sends a rectangle outside its display': {
        'en': 'the server sends a rectangle outside its display',
        'de': 'der Server schickt ein Rechteck außerhalb seiner Anzeige'},
    '{why} - connecting again…': {
        'en': '{why} - connecting again…',
        'de': '{why} – neue Verbindung wird aufgebaut…'},
    "Open in the sandbox's browser": {
        'en': "Open in the sandbox's browser",
        'de': 'Im Browser der Sandbox öffnen'},
    "{url} is an address of the sandbox (its own loopback): this computer's browser would reach something else "
    "there. Open it in the sandbox's own browser (--browser).": {
        'en': "{url} is an address of the sandbox (its own loopback): this computer's browser would reach something "
              "else there. Open it in the sandbox's own browser (--browser).",
        'de': '{url} ist eine Adresse der Sandbox (ihr eigenes Loopback): Der Browser dieses Rechners würde dort etwas anderes erreichen. Öffnen Sie sie im eigenen Browser der Sandbox (--browser).'},
    "The browser's display was closed (the run ended?)": {
        'en': "The browser's display was closed (the run ended?)",
        'de': 'Die Anzeige des Browsers wurde geschlossen (der Lauf endete?)'},
    'the server ended the protocol': {
        'en': 'the server ended the protocol',
        'de': 'der Server beendete das Protokoll'},
    'an encoding this viewer did not ask for ({encoding})': {
        'en': 'an encoding this viewer did not ask for ({encoding})',
        'de': 'eine Kodierung, um die diese Ansicht nicht bat ({encoding})'},
    'the server copies from outside its display': {
        'en': 'the server copies from outside its display',
        'de': 'der Server kopiert von außerhalb seiner Anzeige'},
    'an RFB message this viewer does not know ({kind})': {
        'en': 'an RFB message this viewer does not know ({kind})',
        'de': 'eine RFB-Nachricht, die diese Ansicht nicht kennt ({kind})'},
    "the server's clipboard text is too long": {
        'en': "the server's clipboard text is too long",
        'de': 'der Zwischenablage-Text des Servers ist zu lang'},
}
