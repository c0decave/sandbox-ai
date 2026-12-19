"""English and German texts of the app, part 7 of 13 (i18n.TEXTS: every entry has both). review round 5...

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    'Log in its own window': {
        'en': 'Log in its own window',
        'de': 'Protokoll in eigenem Fenster'},
    'sandbox-ai: log': {
        'en': 'sandbox-ai: log',
        'de': 'sandbox-ai: Protokoll'},
    'Show the log': {
        'en': 'Show the log',
        'de': 'Protokoll anzeigen'},
    'No log yet: {error}': {
        'en': 'No log yet: {error}',
        'de': 'Noch kein Protokoll: {error}'},
    'Log: {path}': {
        'en': 'Log: {path}',
        'de': 'Protokoll: {path}'},
    'Debug mode is on.': {
        'en': 'Debug mode is on.',
        'de': 'Der Debug-Modus ist an.'},
    'Debug mode is off (Settings › Window): only errors and warnings are logged.': {
        'en': 'Debug mode is off (Settings › Window): only errors and warnings are logged.',
        'de': 'Der Debug-Modus ist aus (Einstellungen › Fenster): Nur Fehler und Warnungen werden protokolliert.'},
    'Debug mode: log every step (pages, commands, their times and results)': {
        'en': 'Debug mode: log every step (pages, commands, their times and results)',
        'de': 'Debug-Modus: jeden Schritt protokollieren (Seiten, Befehle, ihre Dauer und Ergebnisse)'},
    'The log: {path} (Help › Show the log)': {
        'en': 'The log: {path} (Help › Show the log)',
        'de': 'Das Protokoll: {path} (Hilfe › Protokoll anzeigen)'},
    'Questions from the running sandboxes': {
        'en': 'Questions from the running sandboxes',
        'de': 'Rückfragen der laufenden Sandboxen'},
    'A sandbox asks while a dialog is open. Answer here, or close this window and answer on the Approvals page.': {
        'en': 'A sandbox asks while a dialog is open. Answer here, or close this window and answer on the Approvals page.',
        'de': 'Eine Sandbox fragt, während ein Dialog offen ist. Antworten Sie hier, oder schließen Sie dieses Fenster und antworten Sie auf der Seite Freigaben.'},
    'Allow once': {
        'en': 'Allow once',
        'de': 'Einmal erlauben'},
    '(no commit name)': {
        'en': '(no commit name)',
        'de': '(kein Commit-Name)'},
    'Commit address': {
        'en': 'Commit address',
        'de': 'Commit-Adresse'},
    'Commit name': {
        'en': 'Commit name',
        'de': 'Commit-Name'},
    'Commits as': {
        'en': 'Commits as',
        'de': 'Committet als'},
    'Each Git login needs a server (https://HOST, or http://localhost:PORT) and a secret.': {
        'en': 'Each Git login needs a server (https://HOST, or http://localhost:PORT) and a secret.',
        'de': 'Jeder Git-Login braucht einen Server (https://HOST oder http://localhost:PORT) und ein Geheimnis.'},
    'Each kind of publish login once.': {
        'en': 'Each kind of publish login once.',
        'de': 'Jede Art von Veröffentlichungs-Login nur einmal.'},
    'Edit…': {
        'en': 'Edit…',
        'de': 'Bearbeiten…'},
    'Git logins (the token is a secret of sandbox-ai secrets; the proxy adds it)': {
        'en': 'Git logins (the token is a secret of sandbox-ai secrets; the proxy adds it)',
        'de': 'Git-Logins (das Token ist ein Geheimnis von sandbox-ai secrets; der Proxy fügt es ein)'},
    'Git servers': {
        'en': 'Git servers',
        'de': 'Git-Server'},
    'Identities (sandbox-ai identities)': {
        'en': 'Identities (sandbox-ai identities)',
        'de': 'Identitäten (sandbox-ai identities)'},
    'Identity': {
        'en': 'Identity',
        'de': 'Identität'},
    'Identity {name}': {
        'en': 'Identity {name}',
        'de': 'Identität {name}'},
    'New identity': {
        'en': 'New identity',
        'de': 'Neue Identität'},
    'Own server (optional)': {
        'en': 'Own server (optional)',
        'de': 'Eigener Server (optional)'},
    'Publish logins (used with --publish KIND)': {
        'en': 'Publish logins (used with --publish KIND)',
        'de': 'Veröffentlichungs-Logins (genutzt mit --publish ART)'},
    'Publishes to': {
        'en': 'Publishes to',
        'de': 'Veröffentlicht nach'},
    'Remove identity': {
        'en': 'Remove identity',
        'de': 'Identität entfernen'},
    'Remove the identity {name}? Its secrets stay in sandbox-ai secrets.': {
        'en': 'Remove the identity {name}? Its secrets stay in sandbox-ai secrets.',
        'de': 'Die Identität {name} entfernen? Ihre Geheimnisse bleiben in sandbox-ai secrets.'},
    'Saving {name}…': {
        'en': 'Saving {name}…',
        'de': '{name} wird gespeichert…'},
    "The identity's name is lower-case letters, digits, - and _ (not default).": {
        'en': "The identity's name is lower-case letters, digits, - and _ (not default).",
        'de': 'Der Name der Identität besteht aus Kleinbuchstaben, Ziffern, - und _ (nicht default).'},
    'There is an identity {name} already.': {
        'en': 'There is an identity {name} already.',
        'de': 'Es gibt schon eine Identität {name}.'},
    'User': {
        'en': 'User',
        'de': 'Benutzer'},
    'Who a sandbox works as: commit name and address, Git and publish logins under one name; a start uses one with --identity NAME. Without it: default (your git-logins and publish-logins).': {
        'en': 'Who a sandbox works as: commit name and address, Git and publish logins under one name; a start uses one with --identity NAME. Without it: default (your git-logins and publish-logins).',
        'de': 'Als wer eine Sandbox arbeitet: Commit-Name und -Adresse, Git- und Veröffentlichungs-Logins unter einem Namen; ein Start nutzt eine mit --identity NAME. Ohne: default (Ihre git-logins und publish-logins).'},
    "a secret's name, e.g. GH_PUSH": {
        'en': "a secret's name, e.g. GH_PUSH",
        'de': 'der Name eines Geheimnisses, z. B. GH_PUSH'},
    'lower-case letters, digits, - and _, e.g. work or c0decave': {
        'en': 'lower-case letters, digits, - and _, e.g. work or c0decave',
        'de': 'Kleinbuchstaben, Ziffern, - und _, z. B. work oder c0decave'},
    'the commit address, e.g. you@users.noreply.github.com': {
        'en': 'the commit address, e.g. you@users.noreply.github.com',
        'de': 'die Commit-Adresse, z. B. name@users.noreply.github.com'},
    'the commit name, e.g. Ada Lovelace': {
        'en': 'the commit name, e.g. Ada Lovelace',
        'de': 'der Commit-Name, z. B. Ada Lovelace'},
    '{name} saved.': {
        'en': '{name} saved.',
        'de': '{name} gespeichert.'},
    'Error': {
        'en': 'Error',
        'de': 'Fehler'},
    'Warning': {
        'en': 'Warning',
        'de': 'Warnung'},
    'Information': {
        'en': 'Information',
        'de': 'Information'},
    'Open approvals': {
        'en': 'Open approvals',
        'de': 'Freigaben öffnen'},
    'Notifications are shown': {
        'en': 'Notifications are shown',
        'de': 'Benachrichtigungen erscheinen'},
    "in the app's theme": {
        'en': "in the app's theme",
        'de': 'im Design der App'},
    "as the desktop's notifications": {
        'en': "as the desktop's notifications",
        'de': 'als Benachrichtigungen des Desktops'},
    "In the app's theme: a popup at the corner of the screen in the theme's colours (warnings in its warning colour, errors in its error colour; errors stay until closed). Where a window cannot place itself (Wayland), the desktop's notification is used.": {
        'en': "In the app's theme: a popup at the corner of the screen in the theme's colours (warnings in its warning colour, errors in its error colour; errors stay until closed). Where a window cannot place itself (Wayland), the desktop's notification is used.",
        'de': 'Im Design der App: ein Hinweis in der Ecke des Bildschirms in den Farben des Designs (Warnungen in seiner Warnfarbe, Fehler in seiner Fehlerfarbe; Fehler bleiben, bis sie geschlossen werden). Wo ein Fenster sich nicht selbst platzieren kann (Wayland), wird die Benachrichtigung des Desktops genutzt.'},
    # >>> help area, (?) buttons, tours through a task, board drag and drop (feat/board-help-tours) >>>
    'What is this? {title}': {
        'en': 'What is this? {title}',
        'de': 'Was ist das? {title}'},
    'Add to the board': {
        'en': 'Add to the board',
        'de': 'Zum Board hinzufügen'},
    'What is this?': {
        'en': 'What is this?',
        'de': 'Was ist das?'},
    'Drag a part onto the board, or double-click it': {
        'en': 'Drag a part onto the board, or double-click it',
        'de': 'Ziehen Sie ein Teil auf das Board oder doppelklicken Sie es'},
    'Drop: {names}': {
        'en': 'Drop: {names}',
        'de': 'Ablegen: {names}'},
    "{path} is a preset of sandbox-ai itself: keep it in {folder} and it is listed under sandbox-ai's presets in the gallery.": {
        'en': "{path} is a preset of sandbox-ai itself: keep it in {folder} and it is listed under sandbox-ai's presets in the gallery.",
        'de': '{path} ist eine Vorlage von sandbox-ai selbst: Legen Sie sie in {folder} ab, dann steht sie in der Galerie unter den Vorlagen von sandbox-ai.'},
    '{name} is on the board already': {
        'en': '{name} is on the board already',
        'de': '{name} ist schon auf dem Board'},
    'Drop to add {name}': {
        'en': 'Drop to add {name}',
        'de': 'Ablegen fügt {name} hinzu'},
    'Use it for {name}': {
        'en': 'Use it for {name}',
        'de': 'Für {name} verwenden'},
    'Open the project {path}': {
        'en': 'Open the project {path}',
        'de': 'Das Projekt {path} öffnen'},
    'Add as workspace': {
        'en': 'Add as workspace',
        'de': 'Als Arbeitsordner hinzufügen'},
    'Add as read-only mount': {
        'en': 'Add as read-only mount',
        'de': 'Als nur lesbare Einbindung hinzufügen'},
    'Add as writable mount': {
        'en': 'Add as writable mount',
        'de': 'Als beschreibbare Einbindung hinzufügen'},
    'Import as my preset and build the board from it': {
        'en': 'Import as my preset and build the board from it',
        'de': 'Als meine Vorlage importieren und das Board daraus bauen'},
    'Import as my preset': {
        'en': 'Import as my preset',
        'de': 'Als meine Vorlage importieren'},
    'Imported as your preset {name}: it is under My presets in the gallery.': {
        'en': 'Imported as your preset {name}: it is under My presets in the gallery.',
        'de': 'Als Ihre Vorlage {name} importiert: Sie steht in der Galerie unter Meine Vorlagen.'},
    'On the board already: a board has one.': {
        'en': 'On the board already: a board has one.',
        'de': 'Schon auf dem Board: Ein Board hat nur eines.'},
    'Help': {
        'en': 'Help',
        'de': 'Hilfe'},
    'Everything explained again: every page and feature of the app and the ideas behind sandbox-ai, searchable, with tours through whole tasks. Each (?) in the app leads here.': {
        'en': 'Everything explained again: every page and feature of the app and the ideas behind sandbox-ai, searchable, with tours through whole tasks. Each (?) in the app leads here.',
        'de': 'Alles noch einmal erklärt: jede Seite und Funktion der App und die Ideen hinter sandbox-ai, durchsuchbar, mit Touren durch ganze Aufgaben. Jedes (?) in der App führt hierher.'},
    'Search for “preset”, then start the tour that builds and saves a preset of your own.': {
        'en': 'Search for “preset”, then start the tour that builds and saves a preset of your own.',
        'de': 'Suchen Sie nach „Vorlage“ und starten Sie dann die Tour, die eine eigene Vorlage baut und speichert.'},
    '{tour} · {number} of {count}': {
        'en': '{tour} · {number} of {count}',
        'de': '{tour} · {number} von {count}'},
    '✔ Done: go on with Next.': {
        'en': '✔ Done: go on with Next.',
        'de': '✔ Erledigt: weiter mit Weiter.'},
    'More in Help': {
        'en': 'More in Help',
        'de': 'Mehr in der Hilfe'},
    'Tour of the page {page}': {
        'en': 'Tour of the page {page}',
        'de': 'Tour der Seite {page}'},
    'Language of the app': {
        'en': 'Language of the app',
        'de': 'Sprache der App'},
    'Command line: {cli}': {
        'en': 'Command line: {cli}',
        'de': 'Befehlszeile: {cli}'},
    'Nothing matches {text}.': {
        'en': 'Nothing matches {text}.',
        'de': 'Nichts passt zu {text}.'},
    'The app': {
        'en': 'The app',
        'de': 'Die App'},
    'Concepts': {
        'en': 'Concepts',
        'de': 'Konzepte'},
    'Start: {tour}': {
        'en': 'Start: {tour}',
        'de': 'Starten: {tour}'},
    'All tours': {
        'en': 'All tours',
        'de': 'Alle Touren'},
    'Tours': {
        'en': 'Tours',
        'de': 'Touren'},
    'Tours of the pages': {
        'en': 'Tours of the pages',
        'de': 'Touren der Seiten'},
    'Help: every topic': {
        'en': 'Help: every topic',
        'de': 'Hilfe: jedes Thema'},
    'Tours through a task': {
        'en': 'Tours through a task',
        'de': 'Touren durch eine Aufgabe'},
    # <<< help area, (?) buttons, tours through a task, board drag and drop <<<,
    'unreachable': {
        'en': 'unreachable',
        'de': 'nicht erreichbar'},
    '{version}, update: {available}': {
        'en': '{version}, update: {available}',
        'de': '{version}, Update: {available}'},
    '{version}, up to date': {
        'en': '{version}, up to date',
        'de': '{version}, aktuell'},
    '{path} could be read by others (mode {was}), which ssh refuses: made private ({now})': {
        'en': '{path} could be read by others (mode {was}), which ssh refuses: made private ({now})',
        'de': '{path} war für andere lesbar (Modus {was}), was ssh ablehnt: privat gemacht ({now})'},
    '{host}: not updated: {error}': {
        'en': '{host}: not updated: {error}',
        'de': '{host}: nicht aktualisiert: {error}'},
    '{host}: {before} -> {after}': {
        'en': '{host}: {before} -> {after}',
        'de': '{host}: {before} -> {after}'},
    '{host}: {version}, up to date': {
        'en': '{host}: {version}, up to date',
        'de': '{host}: {version}, aktuell'},
    'Update': {
        'en': 'Update',
        'de': 'Aktualisieren'},
    'Update all': {
        'en': 'Update all',
        'de': 'Alle aktualisieren'},
    'Check versions': {
        'en': 'Check versions',
        'de': 'Versionen prüfen'},
    'Update sandbox-ai on this host: its own signed update, with sudo for a system installation (sandbox-ai update there)': {
        'en': 'Update sandbox-ai on this host: its own signed update, with sudo for a system installation (sandbox-ai update there)',
        'de': 'sandbox-ai auf diesem Host aktualisieren: sein eigenes signiertes Update, mit sudo für eine Systeminstallation (sandbox-ai update dort)'},
    'Update sandbox-ai on every host of the list, one after the other': {
        'en': 'Update sandbox-ai on every host of the list, one after the other',
        'de': 'sandbox-ai auf jedem Host der Liste aktualisieren, einen nach dem anderen'},
    "Update sandbox-ai or Update all: each host's own sandbox-ai update, signed, as install.sh installed it there.": {
        'en': "Update sandbox-ai or Update all: each host's own sandbox-ai update, signed, as install.sh installed it there.",
        'de': 'sandbox-ai aktualisieren oder Alle aktualisieren: das eigene sandbox-ai-Update jedes Hosts, signiert, so wie install.sh es dort installiert hat.'},
    'Updates': {
        'en': 'Updates',
        'de': 'Updates'},
    'This sandbox-ai cannot update hosts yet: update it.': {
        'en': 'This sandbox-ai cannot update hosts yet: update it.',
        'de': 'Dieses sandbox-ai kann Hosts noch nicht aktualisieren: Aktualisieren Sie es.'},
    'Asking the hosts for their versions…': {
        'en': 'Asking the hosts for their versions…',
        'de': 'Die Hosts werden nach ihren Versionen gefragt…'},
    'Updates for: {hosts}': {
        'en': 'Updates for: {hosts}',
        'de': 'Updates für: {hosts}'},
    'Every host that answered is up to date.': {
        'en': 'Every host that answered is up to date.',
        'de': 'Jeder Host, der geantwortet hat, ist aktuell.'},
    'This machine updates on the page System (or: sandbox-ai update).': {
        'en': 'This machine updates on the page System (or: sandbox-ai update).',
        'de': 'Dieser Rechner wird auf der Seite System aktualisiert (oder: sandbox-ai update).'},
    'Updating {host} ({index} of {count})…': {
        'en': 'Updating {host} ({index} of {count})…',
        'de': '{host} wird aktualisiert ({index} von {count})…'},
    'The installation on {host} belongs to root. Update it with sudo?': {
        'en': 'The installation on {host} belongs to root. Update it with sudo?',
        'de': 'Die Installation auf {host} gehört root. Mit sudo aktualisieren?'},
    'Update with sudo': {
        'en': 'Update with sudo',
        'de': 'Mit sudo aktualisieren'},
    '{host}: update': {
        'en': '{host}: update',
        'de': '{host}: Update'},
    '  {host}: the update runs in a terminal tab, where sudo asks for the password': {
        'en': '  {host}: the update runs in a terminal tab, where sudo asks for the password',
        'de': '  {host}: das Update läuft in einem Terminal-Tab, dort fragt sudo nach dem Passwort'},
    '{count} hosts: {updated} updated, {current} up to date, {failed} not updated': {
        'en': '{count} hosts: {updated} updated, {current} up to date, {failed} not updated',
        'de': '{count} Hosts: {updated} aktualisiert, {current} aktuell, {failed} nicht aktualisiert'},
    'Attach {name} to…': {
        'en': 'Attach {name} to…',
        'de': '{name} verbinden mit…'},
    'uses it': {
        'en': 'uses it',
        'de': 'nutzt ihn'},
    'Restart it now if it runs (the agent continues its conversation)': {
        'en': 'Restart it now if it runs (the agent continues its conversation)',
        'de': 'Jetzt neu starten, falls er läuft (der Agent setzt sein Gespräch fort)'},
    "A running sandbox cannot take a new MCP server while it runs: its agent reads its servers when it starts, and the server's socket is mounted at the start. The server is kept in the start's options: without a restart it is there from its next start on.": {
        'en': "A running sandbox cannot take a new MCP server while it runs: its agent reads its servers when it starts, and the server's socket is mounted at the start. The server is kept in the start's options: without a restart it is there from its next start on.",
        'de': 'Eine laufende Sandbox kann keinen neuen MCP-Server aufnehmen, solange sie läuft: ihr Agent liest seine Server beim Start, und der Socket des Servers wird beim Start eingehängt. Der Server bleibt in den Optionen des Starts: ohne Neustart ist er ab dem nächsten Start da.'},
    'Serves': {
        'en': 'Serves',
        'de': 'Bedient'},
    'Attach to…': {
        'en': 'Attach to…',
        'de': 'Verbinden mit…'},
    'Connect the server to an agent start (sandbox-ai mcp attach)': {
        'en': 'Connect the server to an agent start (sandbox-ai mcp attach)',
        'de': 'Den Server mit einem Agenten-Start verbinden (sandbox-ai mcp attach)'},
    'Select a server first.': {
        'en': 'Select a server first.',
        'de': 'Wählen Sie zuerst einen Server.'},
    'No kept agent start to attach it to: start one (a run without a kept start takes no new server).': {
        'en': 'No kept agent start to attach it to: start one (a run without a kept start takes no new server).',
        'de': 'Kein aufbewahrter Agenten-Start, mit dem er verbunden werden kann: Starten Sie einen (ein Lauf ohne aufbewahrten Start nimmt keinen neuen Server auf).'},
    'Agent start': {
        'en': 'Agent start',
        'de': 'Agenten-Start'},
    # <<< help area, (?) buttons, tours through a task, board drag and drop <<<
    "The board uses MCP servers the project defines ({names}). The launcher knows them only from the project's trusted .sandbox-ai.json. {why} It is written and trusted now, then the sandbox starts.": {
        'en': "The board uses MCP servers the project defines ({names}). The launcher knows them only from the project's trusted .sandbox-ai.json. {why} It is written and trusted now, then the sandbox starts.",
        'de': 'Das Board nutzt MCP-Server, die das Projekt selbst definiert ({names}). Der Launcher kennt sie nur aus der vertrauten .sandbox-ai.json des Projekts. {why} Sie wird jetzt geschrieben und vertraut, dann startet die Sandbox.'},
    'The board uses MCP servers the project defines ({names}); they are written into the project file, which needs a workspace first.': {
        'en': 'The board uses MCP servers the project defines ({names}); they are written into the project file, which needs a workspace first.',
        'de': 'Das Board nutzt MCP-Server, die das Projekt selbst definiert ({names}); sie stehen in der Projektdatei, und die braucht zuerst einen Arbeitsordner.'},
    '{path} does not hold the board after it was written; look at it, then Apply again.': {
        'en': '{path} does not hold the board after it was written; look at it, then Apply again.',
        'de': '{path} enthält nach dem Schreiben nicht das Board; sehen Sie die Datei an und wählen Sie dann erneut Übernehmen.'},
    'The project file is not written yet.': {
        'en': 'The project file is not written yet.',
        'de': 'Die Projektdatei ist noch nicht geschrieben.'},
    'The project file is not trusted (or changed since it was trusted).': {
        'en': 'The project file is not trusted (or changed since it was trusted).',
        'de': 'Der Projektdatei wird nicht vertraut (oder sie hat sich seitdem geändert).'},
    'The project file differs from the board.': {
        'en': 'The project file differs from the board.',
        'de': 'Die Projektdatei weicht vom Board ab.'},
    'The project file cannot be read.': {
        'en': 'The project file cannot be read.',
        'de': 'Die Projektdatei kann nicht gelesen werden.'},
    "The board uses MCP servers the project defines ({names}). The launcher knows them only from the project's trusted .sandbox-ai.json, which was not written. Apply it (it is shown first), then start.": {
        'en': "The board uses MCP servers the project defines ({names}). The launcher knows them only from the project's trusted .sandbox-ai.json, which was not written. Apply it (it is shown first), then start.",
        'de': 'Das Board nutzt MCP-Server, die das Projekt selbst definiert ({names}). Der Launcher kennt sie nur aus der vertrauten .sandbox-ai.json des Projekts, und die wurde nicht geschrieben. Wählen Sie Übernehmen (die Datei wird zuerst gezeigt), dann starten Sie.'},
    'The project file was not written, so the start that needs it did not happen.': {
        'en': 'The project file was not written, so the start that needs it did not happen.',
        'de': 'Die Projektdatei wurde nicht geschrieben, darum fand der Start, der sie braucht, nicht statt.'},
    'Written, not trusted': {
        'en': 'Written, not trusted',
        'de': 'Geschrieben, nicht vertraut'},
    "The agent's arguments cannot be read: a quotation mark is not closed.": {
        'en': "The agent's arguments cannot be read: a quotation mark is not closed.",
        'de': 'Die Argumente des Agenten können nicht gelesen werden: Ein Anführungszeichen ist nicht geschlossen.'},
    'The launcher did not answer': {
        'en': 'The launcher did not answer',
        'de': 'Der Launcher hat nicht geantwortet'},
    'Not written into the file, which cannot hold them (a start of this board still passes them): {options}': {
        'en': 'Not written into the file, which cannot hold them (a start of this board still passes them): {options}',
        'de': 'Nicht in die Datei geschrieben, denn sie kann sie nicht enthalten (ein Start dieses Boards gibt sie weiter): {options}'},
    "The launcher's check did not finish: {message}": {
        'en': "The launcher's check did not finish: {message}",
        'de': 'Die Prüfung des Launchers wurde nicht fertig: {message}'},
    '{start} could not be asked which agents it runs: {error}': {
        'en': '{start} could not be asked which agents it runs: {error}',
        'de': '{start} konnte nicht gefragt werden, welche Agenten dort laufen: {error}'},
    'Nothing runs this project any more: read the Board again.': {
        'en': 'Nothing runs this project any more: read the Board again.',
        'de': 'Dieses Projekt läuft nicht mehr: Lesen Sie das Board neu ein.'},
    'The board changed while this was read: open the problem again.': {
        'en': 'The board changed while this was read: open the problem again.',
        'de': 'Das Board hat sich beim Lesen geändert: Öffnen Sie das Problem erneut.'},
    '{start} is not listed on the Sessions page (yet): read it again there, then Remove now.': {
        'en': '{start} is not listed on the Sessions page (yet): read it again there, then Remove now.',
        'de': '{start} steht (noch) nicht auf der Seite Sitzungen: dort neu einlesen, dann Jetzt entfernen.'},
    'Not a decision the launcher reads: {words}. Changing a drop-down removes them.': {
        'en': 'Not a decision the launcher reads: {words}. Changing a drop-down removes them.',
        'de': 'Keine Entscheidung, die der Launcher liest: {words}. Eine Änderung an einer Auswahl entfernt sie.'},
    '--dns-lists and --no-dns-lists together: --no-dns-lists wins, no DNS blocklist is enforced in this run.': {
        'en': '--dns-lists and --no-dns-lists together: --no-dns-lists wins, no DNS blocklist is enforced in this run.',
        'de': '--dns-lists und --no-dns-lists zusammen: --no-dns-lists gilt, in diesem Lauf wird keine DNS-Sperrliste durchgesetzt.'},
    'The project file is written, but it could not be trusted, so the launcher will not read it: {why} Apply again once that is fixed.': {
        'en': 'The project file is written, but it could not be trusted, so the launcher will not read it: {why} Apply again once that is fixed.',
        'de': 'Die Projektdatei ist geschrieben, konnte aber nicht als vertraut eingetragen werden, darum liest der Launcher sie nicht: {why} Wählen Sie Übernehmen erneut, sobald das behoben ist.'},
    'The project file is not trusted, so the start that needs it did not happen.': {
        'en': 'The project file is not trusted, so the start that needs it did not happen.',
        'de': 'Die Projektdatei ist nicht als vertraut eingetragen, darum fand der Start, der sie braucht, nicht statt.'},
    'Not attached': {
        'en': 'Not attached',
        'de': 'Nicht verbunden'},
    "inside sandbox-ai's own folder ({path})": {
        'en': "inside sandbox-ai's own folder ({path})",
        'de': 'im eigenen Ordner von sandbox-ai ({path})'},
    'Choose a folder (a new one is created).': {
        'en': 'Choose a folder (a new one is created).',
        'de': 'Wählen Sie einen Ordner (ein neuer wird angelegt).'},
    'Give the full path of the folder (it starts with / or ~).': {
        'en': 'Give the full path of the folder (it starts with / or ~).',
        'de': 'Geben Sie den vollständigen Pfad des Ordners an (er beginnt mit / oder ~).'},
    '{path} exists and is not a folder.': {
        'en': '{path} exists and is not a folder.',
        'de': '{path} existiert und ist kein Ordner.'},
    'Warning: it is {why}. The agent can read and change what is there; read-only is the safer choice.': {
        'en': 'Warning: it is {why}. The agent can read and change what is there; read-only is the safer choice.',
        'de': 'Warnung: Das ist {why}. Der Agent kann lesen und ändern, was dort liegt; nur lesbar ist die '
              'sicherere Wahl.'},
    'Created, with a warning': {
        'en': 'Created, with a warning',
        'de': 'Angelegt, mit einer Warnung'},
    'The launcher accepts these options, with a warning: {message}': {
        'en': 'The launcher accepts these options, with a warning: {message}',
        'de': 'Der Launcher nimmt diese Optionen an, mit einer Warnung: {message}'},
    'You decide what a sandbox gets: it is given, and the launcher says what it means (read-only is the safer '
    'choice):': {
        'en': 'You decide what a sandbox gets: it is given, and the launcher says what it means (read-only is the '
              'safer choice):',
        'de': 'Sie entscheiden, was eine Sandbox bekommt: Sie bekommt es, und der Launcher sagt, was das bedeutet '
              '(nur lesbar ist die sicherere Wahl):'},
    'Create the folder': {
        'en': 'Create the folder',
        'de': 'Ordner anlegen'},
    '{path} does not exist yet. Create it (and the folders above it that are missing) as the new project folder?': {
        'en': '{path} does not exist yet. Create it (and the folders above it that are missing) as the new project folder?',
        'de': '{path} existiert noch nicht. Als neuen Projektordner anlegen (samt fehlender übergeordneter Ordner)?'},
    'Choose a folder that exists, or agree to create it.': {
        'en': 'Choose a folder that exists, or agree to create it.',
        'de': 'Wählen Sie einen vorhandenen Ordner oder stimmen Sie dem Anlegen zu.'},
    '{path} could not be created: {error}': {
        'en': '{path} could not be created: {error}',
        'de': '{path} konnte nicht angelegt werden: {error}'},
    'These end with the app: {list}. Sessions keep running (attach again from Terminals or with sandbox-ai attach NAME). Quit?': {
        'en': 'These end with the app: {list}. Sessions keep running (attach again from Terminals or with sandbox-ai attach NAME). Quit?',
        'de': 'Diese enden mit der App: {list}. Sitzungen laufen weiter (wieder verbinden über Terminals oder mit sandbox-ai attach NAME). Beenden?'},
    'End them and quit': {
        'en': 'End them and quit',
        'de': 'Beenden und schließen'},
    'Show the (?) help buttons (the Help page, the tours and F1 stay)': {
        'en': 'Show the (?) help buttons (the Help page, the tours and F1 stay)',
        'de': 'Die (?)-Hilfe-Schaltflächen zeigen (die Hilfe-Seite, die Touren und F1 bleiben)'},
    'Passed': {
        'en': 'Passed',
        'de': 'Bestanden'},
    'Problem': {
        'en': 'Problem',
        'de': 'Problem'},
    'Not checked': {
        'en': 'Not checked',
        'de': 'Nicht geprüft'},
    'Engine (Podman, Bubblewrap, images)': {
        'en': 'Engine (Podman, Bubblewrap, images)',
        'de': 'Engine (Podman, Bubblewrap, Images)'},
    'Agents (logins, kits, plugins)': {
        'en': 'Agents (logins, kits, plugins)',
        'de': 'Agenten (Anmeldungen, Kits, Plugins)'},
    'Project and security mode': {
        'en': 'Project and security mode',
        'de': 'Projekt und Sicherheitsmodus'},
    'Everything needed is in place.': {
        'en': 'Everything needed is in place.',
        'de': 'Alles Nötige ist vorhanden.'},
    'The doctor found nothing to check.': {
        'en': 'The doctor found nothing to check.',
        'de': 'Der Doctor hat nichts zu prüfen gefunden.'},
    'Problems: {failed}, warnings: {warned}. Each says how to fix it.': {
        'en': 'Problems: {failed}, warnings: {warned}. Each says how to fix it.',
        'de': 'Probleme: {failed}, Warnungen: {warned}. Bei jedem steht, wie es sich beheben lässt.'},
    'Not checked yet: press Check.': {
        'en': 'Not checked yet: press Check.',
        'de': 'Noch nicht geprüft: Drücken Sie auf Prüfen.'},
    'Only problems and warnings': {
        'en': 'Only problems and warnings',
        'de': 'Nur Probleme und Warnungen'},
    'Copy the fix command': {
        'en': 'Copy the fix command',
        'de': 'Befehl zum Beheben kopieren'},
    'Copies the command of the selected check; run it in a terminal yourself': {
        'en': 'Copies the command of the selected check; run it in a terminal yourself',
        'de': 'Kopiert den Befehl der gewählten Prüfung; führen Sie ihn selbst in einem Terminal aus'},
    'What was found': {
        'en': 'What was found',
        'de': 'Was gefunden wurde'},
    'problems: {failed}, warnings: {warned}': {
        'en': 'problems: {failed}, warnings: {warned}',
        'de': 'Probleme: {failed}, Warnungen: {warned}'},
    'all fine': {
        'en': 'all fine',
        'de': 'alles in Ordnung'},
    'Command: {command} (double-click copies it)': {
        'en': 'Command: {command} (double-click copies it)',
        'de': 'Befehl: {command} (Doppelklick kopiert ihn)'},
    '{version} now (alias; the installed Claude Code decides)': {
        'en': '{version} now (alias; the installed Claude Code decides)',
        'de': 'derzeit {version} (Alias; das installierte Claude Code entscheidet)'},
    'Git logins (sandbox-ai git-logins)': {
        'en': 'Git logins (sandbox-ai git-logins)',
        'de': 'Git-Logins (sandbox-ai git-logins)'},
    'Publish logins (sandbox-ai publish-logins)': {
        'en': 'Publish logins (sandbox-ai publish-logins)',
        'de': 'Veröffentlichungs-Logins (sandbox-ai publish-logins)'},
    'The sandbox-ai that was checked': {
        'en': 'The sandbox-ai that was checked',
        'de': 'Das geprüfte sandbox-ai'},
    'sandbox-ai {version} on {host}': {
        'en': 'sandbox-ai {version} on {host}',
        'de': 'sandbox-ai {version} auf {host}'},
    'system installation in {prefix}': {
        'en': 'system installation in {prefix}',
        'de': 'Systeminstallation in {prefix}'},
    "the user's own installation": {
        'en': "the user's own installation",
        'de': 'eigene Installation des Benutzers'},
    'a checkout': {
        'en': 'a checkout',
        'de': 'ein Checkout'},
    'a pip installation': {
        'en': 'a pip installation',
        'de': 'eine pip-Installation'},
    'a package ({package})': {
        'en': 'a package ({package})',
        'de': 'ein Paket ({package})'},
    '(from the hosts list)': {
        'en': '(from the hosts list)',
        'de': '(aus der Liste der Hosts)'},
    'Agent login': {
        'en': 'Agent login',
        'de': 'Anmeldung eines Agenten'},
    'Git login': {
        'en': 'Git login',
        'de': 'Git-Login'},
    'Publish login': {
        'en': 'Publish login',
        'de': 'Veröffentlichungs-Login'},
    'The connection proxy of every sandbox logs in to these Git servers on the wire (clone, fetch, push); no token enters a sandbox. The token is the secret named.': {
        'en': 'The connection proxy of every sandbox logs in to these Git servers on the wire (clone, fetch, push); no token enters a sandbox. The token is the secret named.',
        'de': 'Der Verbindungs-Proxy jeder Sandbox meldet sich unterwegs bei diesen Git-Servern an (clone, fetch, push); kein Token gelangt in eine Sandbox. Das Token ist das genannte Geheimnis.'},
    'Package registries and forges a start may publish to with --publish KIND; the proxy adds the token on the wire and asks before every upload.': {
        'en': 'Package registries and forges a start may publish to with --publish KIND; the proxy adds the token on the wire and asks before every upload.',
        'de': 'Paket-Registrys und Forges, in die ein Start mit --publish ART veröffentlichen darf; der Proxy fügt das Token unterwegs ein und fragt vor jedem Hochladen.'},
    'Agent logins': {
        'en': 'Agent logins',
        'de': 'Anmeldungen der Agenten'},
    'Secrets': {
        'en': 'Secrets',
        'de': 'Geheimnisse'},
    'Git logins': {
        'en': 'Git logins',
        'de': 'Git-Logins'},
    'Publish logins': {
        'en': 'Publish logins',
        'de': 'Veröffentlichungs-Logins'},
    'Identities': {
        'en': 'Identities',
        'de': 'Identitäten'},
    'ready': {
        'en': 'ready',
        'de': 'bereit'},
    'secret {name} missing': {
        'en': 'secret {name} missing',
        'de': 'Geheimnis {name} fehlt'},
    'Working…': {
        'en': 'Working…',
        'de': 'Wird ausgeführt…'},
    'New Git login': {
        'en': 'New Git login',
        'de': 'Neuer Git-Login'},
    'New publish login': {
        'en': 'New publish login',
        'de': 'Neuer Veröffentlichungs-Login'},
    'Overview': {
        'en': 'Overview',
        'de': 'Übersicht'},
    'Not done: {error}': {
        'en': 'Not done: {error}',
        'de': 'Nicht erledigt: {error}'},
    "Give the server's address.": {
        'en': "Give the server's address.",
        'de': 'Geben Sie die Adresse des Servers an.'},
    'Everything configured, with its state. Click a row to open its tab.': {
        'en': 'Everything configured, with its state. Click a row to open its tab.',
        'de': 'Alles Eingerichtete mit seinem Zustand. Ein Klick auf eine Zeile öffnet ihren Reiter.'},
    'Everything configured': {
        'en': 'Everything configured',
        'de': 'Alles Eingerichtete'},
    "The agents' own logins (sandbox-ai login AGENT): kept once, used by every sandbox of that agent; without one a sandbox uses the host's login.": {
        'en': "The agents' own logins (sandbox-ai login AGENT): kept once, used by every sandbox of that agent; without one a sandbox uses the host's login.",
        'de': 'Die eigenen Anmeldungen der Agenten (sandbox-ai login AGENT): einmal gespeichert, von jeder Sandbox dieses Agenten genutzt; ohne eine nutzt eine Sandbox die Anmeldung des Hosts.'},
    'Read everything again (on the host chosen)': {
        'en': 'Read everything again (on the host chosen)',
        'de': 'Alles neu lesen (auf dem gewählten Host)'},
    'The VPN profiles a start may go out through (--vpn PROFILE): WireGuard, OpenVPN, Mullvad, Tailscale; their keys kept as secrets, and nothing of the sandbox leaves past the VPN.': {
        'en': 'The VPN profiles a start may go out through (--vpn PROFILE): WireGuard, OpenVPN, Mullvad, Tailscale; their keys kept as secrets, and nothing of the sandbox leaves past the VPN.',
        'de': 'Die VPN-Profile, über die ein Start hinausgehen kann (--vpn PROFIL): WireGuard, OpenVPN, Mullvad, Tailscale; ihre Schlüssel als Geheimnisse gespeichert, und nichts der Sandbox geht am VPN vorbei.'},
    'Where / used by': {
        'en': 'Where / used by',
        'de': 'Wo / genutzt von'},
    'Used by': {
        'en': 'Used by',
        'de': 'Genutzt von'},
    'Git login {name}': {
        'en': 'Git login {name}',
        'de': 'Git-Login {name}'},
    'publish login {name}': {
        'en': 'publish login {name}',
        'de': 'Veröffentlichungs-Login {name}'},
    '{count} configured, {problems} need attention.': {
        'en': '{count} configured, {problems} need attention.',
        'de': '{count} eingerichtet, {problems} brauchen Aufmerksamkeit.'},
    'Nothing configured yet: log in to an agent, keep a secret.': {
        'en': 'Nothing configured yet: log in to an agent, keep a secret.',
        'de': 'Noch nichts eingerichtet: Melden Sie sich bei einem Agenten an, speichern Sie ein Geheimnis.'},
    'Remove the Git login for {name}? Its secret stays.': {
        'en': 'Remove the Git login for {name}? Its secret stays.',
        'de': 'Den Git-Login für {name} entfernen? Sein Geheimnis bleibt.'},
    'Remove the publish login for {name}? Its secret stays.': {
        'en': 'Remove the publish login for {name}? Its secret stays.',
        'de': 'Den Veröffentlichungs-Login für {name} entfernen? Sein Geheimnis bleibt.'},
    'kept': {
        'en': 'kept',
        'de': 'gespeichert'},
    'configured': {
        'en': 'configured',
        'de': 'eingerichtet'},
    'identity {name}': {
        'en': 'identity {name}',
        'de': 'Identität {name}'},
    '{where}, secret {secret}': {
        'en': '{where}, secret {secret}',
        'de': '{where}, Geheimnis {secret}'},
    'Names separated by commas or spaces. *.DOMAIN opens every name below DOMAIN, each as it is looked up (not for shared hosting such as *.github.io, nor public suffixes).': {
        'en': 'Names separated by commas or spaces. *.DOMAIN opens every name below DOMAIN, each as it is looked up (not for shared hosting such as *.github.io, nor public suffixes).',
        'de': 'Namen durch Kommas oder Leerzeichen getrennt. *.DOMAIN öffnet jeden Namen unter DOMAIN, jeweils wenn er nachgeschlagen wird (nicht für geteiltes Hosting wie *.github.io und nicht für öffentliche Suffixe).'},
    'Names separated by commas or spaces. *.DOMAIN opens every name below DOMAIN, each as it is looked up; below a shared service such as *.blob.core.windows.net, where anyone can rent a name, only after you confirm that risk (never a public suffix such as *.co.uk).': {
        'en': 'Names separated by commas or spaces. *.DOMAIN opens every name below DOMAIN, each as it is looked up; below a shared service such as *.blob.core.windows.net, where anyone can rent a name, only after you confirm that risk (never a public suffix such as *.co.uk).',
        'de': 'Namen, durch Kommas oder Leerzeichen getrennt. *.DOMAIN öffnet jeden Namen unter DOMAIN, jeden, sobald er nachgeschlagen wird; unter einem geteilten Dienst wie *.blob.core.windows.net, bei dem jeder einen Namen mieten kann, erst nachdem Sie dieses Risiko bestätigt haben (nie ein öffentliches Suffix wie *.co.uk).'},
    '{run} ({where}) would get a wildcard below a shared service, where anyone can rent a name:\n\n{risks}\n\nAllow it anyway?': {
        'en': '{run} ({where}) would get a wildcard below a shared service, where anyone can rent a name:\n\n{risks}\n\nAllow it anyway?',
        'de': '{run} ({where}) bekäme eine Wildcard unter einem geteilten Dienst, bei dem jeder einen Namen mieten kann:\n\n{risks}\n\nTrotzdem erlauben?'},
    'Allow anyway': {
        'en': 'Allow anyway',
        'de': 'Trotzdem erlauben'},
    '{wildcards}: below a shared service, where anyone can rent a name, the agent could open any server anyone rents there, and send data there': {
        'en': '{wildcards}: below a shared service, where anyone can rent a name, the agent could open any server anyone rents there, and send data there',
        'de': '{wildcards}: Unter einem geteilten Dienst, bei dem jeder einen Namen mieten kann, könnte der Agent jeden Server öffnen, den irgendwer dort mietet, und Daten dorthin senden'},
    'The board allows a wildcard below a shared service, where anyone can rent a name:\n\n{risks}\n\nStart it on {host} anyway?': {
        'en': 'The board allows a wildcard below a shared service, where anyone can rent a name:\n\n{risks}\n\nStart it on {host} anyway?',
        'de': 'Das Board erlaubt eine Wildcard unter einem geteilten Dienst, bei dem jeder einen Namen mieten kann:\n\n{risks}\n\nTrotzdem auf {host} starten?'},
    'Start anyway': {
        'en': 'Start anyway',
        'de': 'Trotzdem starten'},
    'Every host matching {host}, below a shared service: any server anyone rents there': {
        'en': 'Every host matching {host}, below a shared service: any server anyone rents there',
        'de': 'Jeder Host, der zu {host} passt, unter einem geteilten Dienst: jeder Server, den irgendwer dort mietet'},
    'Not a wildcard *.DOMAIN: {value}': {
        'en': 'Not a wildcard *.DOMAIN: {value}',
        'de': 'Keine Wildcard *.DOMAIN: {value}'},
    'One or more, separated by commas or spaces': {
        'en': 'One or more, separated by commas or spaces',
        'de': 'Einer oder mehrere, durch Kommas oder Leerzeichen getrennt'},
    'One or more per line, separated by commas or spaces': {
        'en': 'One or more per line, separated by commas or spaces',
        'de': 'Einer oder mehrere pro Zeile, durch Kommas oder Leerzeichen getrennt'},
    'Add workspace to {run}': {
        'en': 'Add workspace to {run}',
        'de': 'Arbeitsordner zu {run} hinzufügen'},
    'Read-only (the agent cannot change it)': {
        'en': 'Read-only (the agent cannot change it)',
        'de': 'Schreibgeschützt (der Agent kann ihn nicht ändern)'},
    'Folder for the sandbox': {
        'en': 'Folder for the sandbox',
        'de': 'Ordner für die Sandbox'},
    'Add workspace…': {
        'en': 'Add workspace…',
        'de': 'Arbeitsordner hinzufügen…'},
    'Remove workspace…': {
        'en': 'Remove workspace…',
        'de': 'Arbeitsordner entfernen…'},
    'Take back a workspace added during the run (sandbox-ai workspace remove)': {
        'en': 'Take back a workspace added during the run (sandbox-ai workspace remove)',
        'de': 'Einen während des Laufs hinzugefügten Arbeitsordner zurücknehmen (sandbox-ai workspace remove)'},
    'This sandbox-ai version cannot add workspaces during a run.': {
        'en': 'This sandbox-ai version cannot add workspaces during a run.',
        'de': 'Diese sandbox-ai-Version kann während eines Laufs keine Arbeitsordner hinzufügen.'},
    'Workspaces added during the run: {list}': {
        'en': 'Workspaces added during the run: {list}',
        'de': 'Während des Laufs hinzugefügte Arbeitsordner: {list}'},
    'Add workspace': {
        'en': 'Add workspace',
        'de': 'Arbeitsordner hinzufügen'},
    'Let {run} change {path} until it ends? The agent can write, delete and run there.': {
        'en': 'Let {run} change {path} until it ends? The agent can write, delete and run there.',
        'de': '{run} {path} ändern lassen, bis sie endet? Der Agent kann dort schreiben, löschen und ausführen.'},
    'Remove workspace': {
        'en': 'Remove workspace',
        'de': 'Arbeitsordner entfernen'},
    'No workspace was added to {run} during its run (those of the start stay).': {
        'en': 'No workspace was added to {run} during its run (those of the start stay).',
        'de': 'Zu {run} wurde während des Laufs kein Arbeitsordner hinzugefügt (die des Starts bleiben).'},
    'Detach': {
        'en': 'Detach',
        'de': 'Trennen'},
    'Add device on {host}': {
        'en': 'Add device on {host}',
        'de': 'Gerät auf {host} hinzufügen'},
    'Add device to {run} on {host}': {
        'en': 'Add device to {run} on {host}',
        'de': 'Gerät zu {run} auf {host} hinzufügen'},
    'Add workspace on {host}': {
        'en': 'Add workspace on {host}',
        'de': 'Arbeitsordner auf {host} hinzufügen'},
    'Add workspace to {run} on {host}': {
        'en': 'Add workspace to {run} on {host}',
        'de': 'Arbeitsordner zu {run} auf {host} hinzufügen'},
    'All hosts': {
        'en': 'All hosts',
        'de': 'Alle Hosts'},
    'Allow for {run} on {host}': {
        'en': 'Allow for {run} on {host}',
        'de': 'Für {run} auf {host} erlauben'},
    'Asked on {host}: the answer goes there, over SSH.': {
        'en': 'Asked on {host}: the answer goes there, over SSH.',
        'de': 'Gefragt auf {host}: Die Antwort geht dorthin, über SSH.'},
    'Delete session {name} and its HOME on this machine? This cannot be undone.': {
        'en': 'Delete session {name} and its HOME on this machine? This cannot be undone.',
        'de': 'Die Sitzung {name} und ihr HOME auf diesem Rechner löschen? Das lässt sich nicht rückgängig machen.'},
    'Give the folder as an absolute path, or its name under /workspaces.': {
        'en': 'Give the folder as an absolute path, or its name under /workspaces.',
        'de': 'Geben Sie den Ordner als absoluten Pfad an oder seinen Namen unter /workspaces.'},
    'Give {path} of {host} to {run} until it ends? Devices weaken the isolation; sandbox-ai there checks the device as at a start.': {
        'en': 'Give {path} of {host} to {run} until it ends? Devices weaken the isolation; sandbox-ai there checks the device as at a start.',
        'de': '{path} von {host} an {run} geben, bis sie endet? Geräte schwächen die Isolation; sandbox-ai dort prüft das Gerät wie bei einem Start.'},
    'If you did not make these changes, check them before it starts again ({command}).': {
        'en': 'If you did not make these changes, check them before it starts again ({command}).',
        'de': 'Wenn diese Änderungen nicht von Ihnen sind, prüfen Sie sie, bevor sie wieder startet ({command}).'},
    'Its HOME has more files than were checked: not every change is named.': {
        'en': 'Its HOME has more files than were checked: not every change is named.',
        'de': 'Sein HOME hat mehr Dateien, als geprüft wurden: Nicht jede Änderung ist genannt.'},
    'Let {run} change {path} on {host} until it ends? The agent can write, delete and run there.': {
        'en': 'Let {run} change {path} on {host} until it ends? The agent can write, delete and run there.',
        'de': '{run} {path} auf {host} ändern lassen, bis sie endet? Der Agent kann dort schreiben, löschen und ausführen.'},
    'Limits of {run} on {host}': {
        'en': 'Limits of {run} on {host}',
        'de': 'Hardware-Limits von {run} auf {host}'},
    'Memory pressure from {size} on (memory.high): set at the start.': {
        'en': 'Memory pressure from {size} on (memory.high): set at the start.',
        'de': 'Speicherdruck ab {size} (memory.high): beim Start festgelegt.'},
    'Only http and https pages are opened here.': {
        'en': 'Only http and https pages are opened here.',
        'de': 'Hier werden nur http- und https-Seiten geöffnet.'},
    'Remove device from {run} on {host}': {
        'en': 'Remove device from {run} on {host}',
        'de': 'Gerät von {run} auf {host} entfernen'},
    'Remove host': {
        'en': 'Remove host',
        'de': 'Host entfernen'},
    'Remove workspace from {run} on {host}': {
        'en': 'Remove workspace from {run} on {host}',
        'de': 'Arbeitsordner von {run} auf {host} entfernen'},
    'Remove {host} from the list of hosts? Its sandbox-ai and its starts stay there; this app and sandbox-ai web no longer reach it (its approvals are no longer answered from here).': {
        'en': 'Remove {host} from the list of hosts? Its sandbox-ai and its starts stay there; this app and sandbox-ai web no longer reach it (its approvals are no longer answered from here).',
        'de': '{host} aus der Liste der Hosts entfernen? Sein sandbox-ai und seine Starts bleiben dort; diese App und sandbox-ai web erreichen ihn nicht mehr (seine Freigaben werden von hier nicht mehr beantwortet).'},
    'Resume it anyway?': {
        'en': 'Resume it anyway?',
        'de': 'Trotzdem fortsetzen?'},
    'Resume {name}': {
        'en': 'Resume {name}',
        'de': '{name} fortsetzen'},
    'Resume {name} on {host}': {
        'en': 'Resume {name} on {host}',
        'de': '{name} auf {host} fortsetzen'},
    'Revoke for {run} on {host}': {
        'en': 'Revoke for {run} on {host}',
        'de': 'Für {run} auf {host} zurücknehmen'},
    "The HOME of {name} changed since its last start ({since}) in files that decide what runs at a start (shell, git, ssh, the agent's settings, hooks, plugins, skills):": {
        'en': "The HOME of {name} changed since its last start ({since}) in files that decide what runs at a start (shell, git, ssh, the agent's settings, hooks, plugins, skills):",
        'de': 'Das HOME von {name} hat sich seit dem letzten Start ({since}) in Dateien geändert, die bestimmen, was bei einem Start läuft (Shell, git, ssh, die Einstellungen des Agenten, Hooks, Plugins, Skills):'},
    'The limits it has now could not be read: {error}': {
        'en': 'The limits it has now could not be read: {error}',
        'de': 'Ihre aktuellen Limits ließen sich nicht lesen: {error}'},
    'This machine': {
        'en': 'This machine',
        'de': 'Dieser Rechner'},
    'What changed in the HOME of {name} since its last start could not be checked:\n{error}\n\nResume it anyway?': {
        'en': 'What changed in the HOME of {name} since its last start could not be checked:\n{error}\n\nResume it anyway?',
        'de': 'Was sich seit dem letzten Start im HOME von {name} geändert hat, ließ sich nicht prüfen:\n{error}\n\nTrotzdem fortsetzen?'},
    "Whose sandboxes are listed: this machine's, a host's, or all of them": {
        'en': "Whose sandboxes are listed: this machine's, a host's, or all of them",
        'de': 'Wessen Sandboxen gelistet werden: die dieses Rechners, die eines Hosts oder alle'},
    'added': {
        'en': 'added',
        'de': 'hinzugefügt'},
    'changed': {
        'en': 'changed',
        'de': 'geändert'},
    'permissions': {
        'en': 'permissions',
        'de': 'Rechte'},
    'removed': {
        'en': 'removed',
        'de': 'entfernt'},
    'sandbox-ai did not remove {path} from {run}:\n\n{reason}\n\nDetach it anyway? Whatever is open there stays usable until it is closed; a restart takes it away for sure.': {
        'en': 'sandbox-ai did not remove {path} from {run}:\n\n{reason}\n\nDetach it anyway? Whatever is open there stays usable until it is closed; a restart takes it away for sure.',
        'de': 'sandbox-ai hat {path} nicht von {run} entfernt:\n\n{reason}\n\nTrotzdem trennen? Was dort offen ist, bleibt nutzbar, bis es geschlossen wird; sicher nimmt ihn nur ein Neustart weg.'},
    'type': {
        'en': 'type',
        'de': 'Art'},
    '{action} on {host}': {
        'en': '{action} on {host}',
        'de': '{action} auf {host}'},
    '{count} open questions, on this machine and every host': {
        'en': '{count} open questions, on this machine and every host',
        'de': '{count} offene Fragen, auf diesem Rechner und allen Hosts'},
    '{host} asks to open: {url}': {
        'en': '{host} asks to open: {url}',
        'de': '{host} möchte öffnen: {url}'},
    '{sandbox} on {host}': {
        'en': '{sandbox} on {host}',
        'de': '{sandbox} auf {host}'},
    '… and {count} more': {
        'en': '… and {count} more',
        'de': '… und {count} weitere'},
    # round 2: per-question answers, the fleet view, host management, LLM servers
    'not asked yet': {
        'en': 'not asked yet',
        'de': 'noch nicht gefragt'},
    'no answer (last seen {ago})': {
        'en': 'no answer (last seen {ago})',
        'de': 'keine Antwort (zuletzt gesehen {ago})'},
    'no answer': {
        'en': 'no answer',
        'de': 'keine Antwort'},
    'the security mode from {old} down to {new}': {
        'en': 'the security mode from {old} down to {new}',
        'de': 'den Sicherheitsmodus von {old} herab auf {new}'},
    'no canaries of {categories} any more': {
        'en': 'no canaries of {categories} any more',
        'de': 'keine Canaries mehr für {categories}'},
    "the agents' telemetry from {old} to {new}": {
        'en': "the agents' telemetry from {old} to {new}",
        'de': 'die Telemetrie der Agenten von {old} auf {new}'},
    'kept starts unused for {days} days removed with their HOME': {
        'en': 'kept starts unused for {days} days removed with their HOME',
        'de': 'aufbewahrte Starts, {days} Tage unbenutzt, samt ihrem HOME entfernt'},
    'Edit {host}': {
        'en': 'Edit {host}',
        'de': '{host} bearbeiten'},
    'Its sandbox-ai is a system installation: update it with sudo': {
        'en': 'Its sandbox-ai is a system installation: update it with sudo',
        'de': 'Sein sandbox-ai ist eine Systeminstallation: mit sudo aktualisieren'},
    'Show starts': {
        'en': 'Show starts',
        'de': 'Starts zeigen'},
    "Open the Sessions page with this host's starts only": {
        'en': "Open the Sessions page with this host's starts only",
        'de': 'Die Seite Sitzungen öffnen, nur mit den Starts dieses Hosts'},
    'Show questions': {
        'en': 'Show questions',
        'de': 'Fragen zeigen'},
    "Open the Approvals page with this host's questions only": {
        'en': "Open the Approvals page with this host's questions only",
        'de': 'Die Seite Freigaben öffnen, nur mit den Fragen dieses Hosts'},
    'Look at every host now (their starts and questions)': {
        'en': 'Look at every host now (their starts and questions)',
        'de': 'Jetzt bei jedem Host nachsehen (seine Starts und Fragen)'},
    'Refresh the hosts': {
        'en': 'Refresh the hosts',
        'de': 'Hosts neu laden'},
    'Add a host reached over SSH (sandbox-ai hosts add)': {
        'en': 'Add a host reached over SSH (sandbox-ai hosts add)',
        'de': 'Einen über SSH erreichbaren Host hinzufügen (sandbox-ai hosts add)'},
    "Change the host's settings: sudo for its updates (sandbox-ai hosts set) and the icon of its tabs (this app's own)": {
        'en': "Change the host's settings: sudo for its updates (sandbox-ai hosts set) and the icon of its tabs (this app's own)",
        'de': 'Die Einstellungen des Hosts ändern: sudo für seine Updates (sandbox-ai hosts set) und das Symbol seiner Tabs (eine Einstellung dieser App)'},
    'Edit the host': {
        'en': 'Edit the host',
        'de': 'Host bearbeiten'},
    'Forget the host (sandbox-ai hosts remove); asked first': {
        'en': 'Forget the host (sandbox-ai hosts remove); asked first',
        'de': 'Den Host vergessen (sandbox-ai hosts remove); vorher gefragt'},
    'Remove the host': {
        'en': 'Remove the host',
        'de': 'Host entfernen'},
    "Test SSH, the host's sandbox-ai and its doctor (sandbox-ai hosts test)": {
        'en': "Test SSH, the host's sandbox-ai and its doctor (sandbox-ai hosts test)",
        'de': 'SSH, das sandbox-ai des Hosts und seinen Doctor testen (sandbox-ai hosts test)'},
    'Test the host': {
        'en': 'Test the host',
        'de': 'Host testen'},
    'Update the host': {
        'en': 'Update the host',
        'de': 'Host aktualisieren'},
    'Ask every host for its sandbox-ai version now': {
        'en': 'Ask every host for its sandbox-ai version now',
        'de': 'Jeden Host jetzt nach seiner sandbox-ai-Version fragen'},
    'Security mode': {
        'en': 'Security mode',
        'de': 'Sicherheitsmodus'},
    'Telemetry': {
        'en': 'Telemetry',
        'de': 'Telemetrie'},
    'Canary categories': {
        'en': 'Canary categories',
        'de': 'Canary-Kategorien'},
    'Remove kept starts unused for': {
        'en': 'Remove kept starts unused for',
        'de': 'Aufbewahrte Starts entfernen, unbenutzt seit'},
    'Remove kept starts after a while': {
        'en': 'Remove kept starts after a while',
        'de': 'Aufbewahrte Starts nach einer Weile entfernen'},
    'Days': {
        'en': 'Days',
        'de': 'Tage'},
    'Kept starts': {
        'en': 'Kept starts',
        'de': 'Aufbewahrte Starts'},
    'Save defaults…': {
        'en': 'Save defaults…',
        'de': 'Vorgaben speichern…'},
    'Write the defaults of every later start on the host (sandbox-ai defaults set/unset there); a step down in security is asked first': {
        'en': 'Write the defaults of every later start on the host (sandbox-ai defaults set/unset there); a step down in security is asked first',
        'de': 'Die Vorgaben jedes späteren Starts auf dem Host schreiben (dort sandbox-ai defaults set/unset); weniger Sicherheit wird vorher gefragt'},
    "sandbox-ai's default ({mode})": {
        'en': "sandbox-ai's default ({mode})",
        'de': 'Vorgabe von sandbox-ai ({mode})'},
    "sandbox-ai's default ({categories})": {
        'en': "sandbox-ai's default ({categories})",
        'de': 'Vorgabe von sandbox-ai ({categories})'},
    'these categories:': {
        'en': 'these categories:',
        'de': 'diese Kategorien:'},
    'To change the address, the port or the key: remove the host and add it again (its host key is learnt anew).': {
        'en': 'To change the address, the port or the key: remove the host and add it again (its host key is learnt anew).',
        'de': 'Um Adresse, Port oder Schlüssel zu ändern: Entfernen Sie den Host und fügen Sie ihn neu hinzu (sein Host-Schlüssel wird neu gelernt).'},
    'Reachable': {
        'en': 'Reachable',
        'de': 'Erreichbar'},
    'days': {
        'en': 'days',
        'de': 'Tage'},
    'This machine is always in the list.': {
        'en': 'This machine is always in the list.',
        'de': 'Dieser Rechner steht immer in der Liste.'},
    'This machine has no SSH settings.': {
        'en': 'This machine has no SSH settings.',
        'de': 'Dieser Rechner hat keine SSH-Einstellungen.'},
    'Nothing changed.': {
        'en': 'Nothing changed.',
        'de': 'Nichts geändert.'},
    'Defaults of {host}': {
        'en': 'Defaults of {host}',
        'de': 'Vorgaben von {host}'},
    'Every later start on {host} gets less protection: {changes}. Save anyway?': {
        'en': 'Every later start on {host} gets less protection: {changes}. Save anyway?',
        'de': 'Jeder spätere Start auf {host} bekommt weniger Schutz: {changes}. Trotzdem speichern?'},
    'Canary categories: {known}': {
        'en': 'Canary categories: {known}',
        'de': 'Canary-Kategorien: {known}'},
    'Open questions': {
        'en': 'Open questions',
        'de': 'Offene Fragen'},
    'Deny for this run': {
        'en': 'Deny for this run',
        'de': 'Für diesen Lauf ablehnen'},
    'Questions from:': {
        'en': 'Questions from:',
        'de': 'Rückfragen von:'},
    "Whose questions are listed: every host's, this machine's or one host's": {
        'en': "Whose questions are listed: every host's, this machine's or one host's",
        'de': 'Wessen Fragen gelistet sind: die aller Hosts, dieses Rechners oder eines Hosts'},
    'Deny once': {
        'en': 'Deny once',
        'de': 'Einmal ablehnen'},
    'Refused this time only: the sandbox may ask again': {
        'en': 'Refused this time only: the sandbox may ask again',
        'de': 'Nur diesmal abgelehnt: die Sandbox darf wieder fragen'},
    'History of the answers': {
        'en': 'History of the answers',
        'de': 'Verlauf der Antworten'},
    'Allowed or blocked always': {
        'en': 'Allowed or blocked always',
        'de': 'Immer erlaubt oder gesperrt'},
    'Remembered on': {
        'en': 'Remembered on',
        'de': 'Gemerkt auf'},
    "Whose list: this machine's or a host's": {
        'en': "Whose list: this machine's or a host's",
        'de': 'Wessen Liste: die dieses Rechners oder eines Hosts'},
    'Refresh the remembered answers': {
        'en': 'Refresh the remembered answers',
        'de': 'Gemerkte Antworten neu laden'},
    'Select a question first.': {
        'en': 'Select a question first.',
        'de': 'Wählen Sie zuerst eine Frage.'},
    'Only names and addresses can be blocked always.': {
        'en': 'Only names and addresses can be blocked always.',
        'de': 'Nur Namen und Adressen lassen sich immer sperren.'},
    'Open here and allow': {
        'en': 'Open here and allow',
        'de': 'Hier öffnen und erlauben'},
    'The answer is on its way.': {
        'en': 'The answer is on its way.',
        'de': 'Die Antwort ist unterwegs.'},
    'Its time is up: sandbox-ai refused it already.': {
        'en': 'Its time is up: sandbox-ai refused it already.',
        'de': 'Ihre Zeit ist um: sandbox-ai hat sie schon abgelehnt.'},
    'End it': {
        'en': 'End it',
        'de': 'Beenden'},
    'the kept start {name} with its HOME (last used {time}, {workspace})': {
        'en': 'the kept start {name} with its HOME (last used {time}, {workspace})',
        'de': 'der aufbewahrte Start {name} samt seinem HOME (zuletzt benutzt {time}, {workspace})'},
    'the leftovers of {name} (ended; its HOME was not kept)': {
        'en': 'the leftovers of {name} (ended; its HOME was not kept)',
        'de': 'die Reste von {name} (beendet; sein HOME wurde nicht aufbewahrt)'},
    'the history of {name}': {
        'en': 'the history of {name}',
        'de': 'der Verlauf von {name}'},
    'the MCP server {name}: {why}': {
        'en': 'the MCP server {name}: {why}',
        'de': 'der MCP-Server {name}: {why}'},
    'left alone: {name}: {reason}': {
        'en': 'left alone: {name}: {reason}',
        'de': 'belassen: {name}: {reason}'},
    'left alone: {path} is damaged; remove it by hand': {
        'en': 'left alone: {path} is damaged; remove it by hand',
        'de': 'belassen: {path} ist beschädigt; entfernen Sie es von Hand'},
    'Untaint…': {
        'en': 'Untaint…',
        'de': 'Taint aufheben…'},
    'Untaint': {
        'en': 'Untaint',
        'de': 'Taint aufheben'},
    "Take back the run's taint (sandbox-ai net untaint): only once you checked the untrusted content that entered it": {
        'en': "Take back the run's taint (sandbox-ai net untaint): only once you checked the untrusted content that entered it",
        'de': 'Den Taint des Laufs zurücknehmen (sandbox-ai net untaint): erst, wenn Sie die nicht vertrauenswürdigen Inhalte geprüft haben, die hineinkamen'},
    'status {status}': {
        'en': 'status {status}',
        'de': 'Status {status}'},
    'status unknown': {
        'en': 'status unknown',
        'de': 'Status unbekannt'},
    'renamed to {name}': {
        'en': 'renamed to {name}',
        'de': 'umbenannt in {name}'},
    'renamed from {name}': {
        'en': 'renamed from {name}',
        'de': 'umbenannt von {name}'},
    'Ended': {
        'en': 'Ended',
        'de': 'Beendete'},
    'Also the starts that ended: stopped sessions (to resume or delete them), stopped MCP servers and what else sandbox-ai list --all keeps, on this machine and every host. A session that stops while it is selected stays listed until another row is selected.': {
        'en': 'Also the starts that ended: stopped sessions (to resume or delete them), stopped MCP servers and what else sandbox-ai list --all keeps, on this machine and every host. A session that stops while it is selected stays listed until another row is selected.',
        'de': 'Auch die beendeten Starts: gestoppte Sitzungen (um sie fortzusetzen oder zu löschen), gestoppte MCP-Server und was sandbox-ai list --all sonst aufbewahrt, auf diesem Rechner und jedem Host. Eine Sitzung, die stoppt, während sie ausgewählt ist, bleibt gelistet, bis eine andere Zeile ausgewählt wird.'},
    'Refresh the sandboxes': {
        'en': 'Refresh the sandboxes',
        'de': 'Sandboxen neu laden'},
    'Sandboxes and sessions': {
        'en': 'Sandboxes and sessions',
        'de': 'Sandboxen und Sitzungen'},
    '{host} does not answer (last seen {ago}): its state now is not known.': {
        'en': '{host} does not answer (last seen {ago}): its state now is not known.',
        'de': '{host} antwortet nicht (zuletzt gesehen {ago}): sein Zustand jetzt ist unbekannt.'},
    'It ended: History… shows what happened to it.': {
        'en': 'It ended: History… shows what happened to it.',
        'de': 'Er ist beendet: Verlauf… zeigt, was mit ihm geschah.'},
    '{host} does not answer.': {
        'en': '{host} does not answer.',
        'de': '{host} antwortet nicht.'},
    'Rename {name} on {host}': {
        'en': 'Rename {name} on {host}',
        'de': '{name} auf {host} umbenennen'},
    'Rename {name}': {
        'en': 'Rename {name}',
        'de': '{name} umbenennen'},
    'New name (1-40 letters, digits, _ . -; its run id stays)': {
        'en': 'New name (1-40 letters, digits, _ . -; its run id stays)',
        'de': 'Neuer Name (1-40 Buchstaben, Ziffern, _ . -; seine Lauf-ID bleibt)'},
    'History of {name} on {host}': {
        'en': 'History of {name} on {host}',
        'de': 'Verlauf von {name} auf {host}'},
    'History of {name}': {
        'en': 'History of {name}',
        'de': 'Verlauf von {name}'},
    'Clean up on {host}': {
        'en': 'Clean up on {host}',
        'de': 'Aufräumen auf {host}'},
    'Clean up on this machine': {
        'en': 'Clean up on this machine',
        'de': 'Aufräumen auf diesem Rechner'},
    'Clean up': {
        'en': 'Clean up',
        'de': 'Aufräumen'},
    'Untaint {run}': {
        'en': 'Untaint {run}',
        'de': 'Taint von {run} aufheben'},
    'memory': {
        'en': 'memory',
        'de': 'Speicher'},
    'processes': {
        'en': 'processes',
        'de': 'Prozesse'},
    'Unchanged: {limits} (an empty field keeps its limit; none removes it).': {
        'en': 'Unchanged: {limits} (an empty field keeps its limit; none removes it).',
        'de': 'Unverändert: {limits} (ein leeres Feld behält sein Limit; none entfernt es).'},
    'Rename…': {
        'en': 'Rename…',
        'de': 'Umbenennen…'},
    'Another name for the selected start; its run id stays (sandbox-ai rename)': {
        'en': 'Another name for the selected start; its run id stays (sandbox-ai rename)',
        'de': 'Ein anderer Name für den gewählten Start; seine Lauf-ID bleibt (sandbox-ai rename)'},
    'History…': {
        'en': 'History…',
        'de': 'Verlauf…'},
    'What happened to the selected start: starts, ends, pauses, renames (sandbox-ai list --history)': {
        'en': 'What happened to the selected start: starts, ends, pauses, renames (sandbox-ai list --history)',
        'de': 'Was mit dem gewählten Start geschah: Starts, Enden, Pausen, Umbenennungen (sandbox-ai list --history)'},
    'Clean up…': {
        'en': 'Clean up…',
        'de': 'Aufräumen…'},
    'Remove leftovers and the kept starts unused for longer than its keep_days, and compress the logs of ended runs, on this machine or the host chosen above (sandbox-ai gc; shown first)': {
        'en': 'Remove leftovers and the kept starts unused for longer than its keep_days, and compress the logs of ended runs, on this machine or the host chosen above (sandbox-ai gc; shown first)',
        'de': 'Reste entfernen und die aufbewahrten Starts, die länger als keep_days unbenutzt sind, und die Protokolle beendeter Läufe komprimieren, auf diesem Rechner oder dem oben gewählten Host (sandbox-ai gc; vorher gezeigt)'},
    'the list of hosts could not be read: {error}': {
        'en': 'the list of hosts could not be read: {error}',
        'de': 'die Liste der Hosts war nicht lesbar: {error}'},
    'Only the starts of agents have a name to change.': {
        'en': 'Only the starts of agents have a name to change.',
        'de': 'Nur Starts von Agenten haben einen änderbaren Namen.'},
    "A name is 1-40 letters, digits, '_', '.' or '-', beginning with a letter or digit.": {
        'en': "A name is 1-40 letters, digits, '_', '.' or '-', beginning with a letter or digit.",
        'de': "Ein Name besteht aus 1-40 Buchstaben, Ziffern, '_', '.' oder '-' und beginnt mit einem Buchstaben oder einer Ziffer."},
    'No history of {name}.': {
        'en': 'No history of {name}.',
        'de': 'Kein Verlauf von {name}.'},
    'Nothing to remove.': {
        'en': 'Nothing to remove.',
        'de': 'Nichts zu entfernen.'},
    'unchanged (none: no limit)': {
        'en': 'unchanged (none: no limit)',
        'de': 'unverändert (none: kein Limit)'},
    '{state}, last seen {ago}': {
        'en': '{state}, last seen {ago}',
        'de': '{state}, zuletzt gesehen {ago}'},
    '{state}, not seen': {
        'en': '{state}, not seen',
        'de': '{state}, nicht gesehen'},
    '{state}, leftover: no start uses it': {
        'en': '{state}, leftover: no start uses it',
        'de': '{state}, übrig geblieben: kein Start nutzt ihn'},
    'A leftover: {why}. Stop it (sandbox-ai gc ends all of them): it serves nobody.': {
        'en': 'A leftover: {why}. Stop it (sandbox-ai gc ends all of them): it serves nobody.',
        'de': 'Übrig geblieben: {why}. Stoppen Sie ihn (sandbox-ai gc beendet alle): er bedient niemanden.'},
    '{state}, asking': {
        'en': '{state}, asking',
        'de': '{state}, fragt'},
    'It waits for an answer on the Approvals page.': {
        'en': 'It waits for an answer on the Approvals page.',
        'de': 'Er wartet auf eine Antwort auf der Seite Freigaben.'},
    '{host} does not answer: {problem}': {
        'en': '{host} does not answer: {problem}',
        'de': '{host} antwortet nicht: {problem}'},
    "An MCP server's sandbox: it only stops (sandbox-ai stop there).": {
        'en': "An MCP server's sandbox: it only stops (sandbox-ai stop there).",
        'de': 'Die Sandbox eines MCP-Servers: sie lässt sich nur stoppen (dort sandbox-ai stop).'},
    'Nothing changed: an empty field leaves its limit as it is. To remove a limit, type none.': {
        'en': 'Nothing changed: an empty field leaves its limit as it is. To remove a limit, type none.',
        'de': 'Nichts geändert: ein leeres Feld lässt sein Limit, wie es ist. Um ein Limit zu entfernen, geben Sie none ein.'},
    'Lift the taint of {run}? Untrusted content entered it; the rules for tainted runs (what it may reach, what is asked) no longer hold until such content enters it again. Only when you checked what came in.': {
        'en': 'Lift the taint of {run}? Untrusted content entered it; the rules for tainted runs (what it may reach, what is asked) no longer hold until such content enters it again. Only when you checked what came in.',
        'de': 'Den Taint von {run} aufheben? Nicht vertrauenswürdige Inhalte kamen hinein; die Regeln für Läufe mit Taint (was er erreichen darf, was gefragt wird) gelten dann nicht mehr, bis wieder solche Inhalte hineinkommen. Nur, wenn Sie geprüft haben, was hereinkam.'},
    'Removed:': {
        'en': 'Removed:',
        'de': 'Entfernt:'},
    'LM Studio': {
        'en': 'LM Studio',
        'de': 'LM Studio'},
    'Ollama': {
        'en': 'Ollama',
        'de': 'Ollama'},
    'llama.cpp server': {
        'en': 'llama.cpp server',
        'de': 'llama.cpp-Server'},
    'vLLM': {
        'en': 'vLLM',
        'de': 'vLLM'},
    'OpenAI-compatible server (a gateway, LiteLLM, …)': {
        'en': 'OpenAI-compatible server (a gateway, LiteLLM, …)',
        'de': 'OpenAI-kompatibler Server (ein Gateway, LiteLLM, …)'},
    'The server lists no models.': {
        'en': 'The server lists no models.',
        'de': 'Der Server nennt keine Modelle.'},
    'Loaded': {
        'en': 'Loaded',
        'de': 'Geladen'},
    'New LLM server on {host}': {
        'en': 'New LLM server on {host}',
        'de': 'Neuer LLM-Server auf {host}'},
    "The server's root, http(s)://HOST[:PORT][/PREFIX]; each agent gets the API path it needs. Plain http only to this host, private or Tailscale addresses.": {
        'en': "The server's root, http(s)://HOST[:PORT][/PREFIX]; each agent gets the API path it needs. Plain http only to this host, private or Tailscale addresses.",
        'de': 'Die Wurzel des Servers, http(s)://HOST[:PORT][/PRÄFIX]; jeder Agent bekommt den API-Pfad, den er braucht. Unverschlüsseltes http nur zu diesem Rechner, privaten oder Tailscale-Adressen.'},
    'The VPN profile the server is reached through (optional)': {
        'en': 'The VPN profile the server is reached through (optional)',
        'de': 'Das VPN-Profil, über das der Server erreicht wird (optional)'},
    'It also offers the Anthropic Messages API (Claude Code)': {
        'en': 'It also offers the Anthropic Messages API (Claude Code)',
        'de': 'Er bietet auch die Anthropic Messages API (Claude Code)'},
    'URL': {
        'en': 'URL',
        'de': 'URL'},
    'Secret for the API key (optional)': {
        'en': 'Secret for the API key (optional)',
        'de': 'Geheimnis für den API-Schlüssel (optional)'},
    'Choose the kind of server.': {
        'en': 'Choose the kind of server.',
        'de': 'Wählen Sie die Art des Servers.'},
    'The URL is http(s)://HOST[:PORT][/PREFIX], without user, query or fragment.': {
        'en': 'The URL is http(s)://HOST[:PORT][/PREFIX], without user, query or fragment.',
        'de': 'Die URL ist http(s)://HOST[:PORT][/PRÄFIX], ohne Benutzer, Abfrage oder Fragment.'},
    'LLM servers': {
        'en': 'LLM servers',
        'de': 'LLM-Server'},
    'every agent': {
        'en': 'every agent',
        'de': 'jeder Agent'},
    "Check the API this agent needs (or every agent's)": {
        'en': "Check the API this agent needs (or every agent's)",
        'de': 'Die API prüfen, die dieser Agent braucht (oder die jedes Agenten)'},
    'Models': {
        'en': 'Models',
        'de': 'Modelle'},
    'Adding {name} on {host}…': {
        'en': 'Adding {name} on {host}…',
        'de': '{name} wird auf {host} hinzugefügt…'},
    'the server works for it': {
        'en': 'the server works for it',
        'de': 'der Server funktioniert dafür'},
    'the check found problems': {
        'en': 'the check found problems',
        'de': 'die Prüfung hat Probleme gefunden'},
    'Check of {name} on {host}': {
        'en': 'Check of {name} on {host}',
        'de': 'Prüfung von {name} auf {host}'},
    'Models listed: {count}': {
        'en': 'Models listed: {count}',
        'de': 'Genannte Modelle: {count}'},
    'Models of {server}': {
        'en': 'Models of {server}',
        'de': 'Modelle von {server}'},
    'Not a model name: {model}': {
        'en': 'Not a model name: {model}',
        'de': 'Kein Modellname: {model}'},
    "Not a VPN profile's name: {name}": {
        'en': "Not a VPN profile's name: {name}",
        'de': 'Kein Name eines VPN-Profils: {name}'},
    "A secret's name is letters, digits and '_', not starting with a digit.": {
        'en': "A secret's name is letters, digits and '_', not starting with a digit.",
        'de': "Der Name eines Geheimnisses besteht aus Buchstaben, Ziffern und '_' und beginnt nicht mit einer Ziffer."},
    'LLM servers (sandbox-ai llm) the agents can use: start one with --llm NAME. Keys stay secrets of sandbox-ai; the connection proxy adds them on the wire, so an agent only sees a placeholder.': {
        'en': 'LLM servers (sandbox-ai llm) the agents can use: start one with --llm NAME. Keys stay secrets of sandbox-ai; the connection proxy adds them on the wire, so an agent only sees a placeholder.',
        'de': 'LLM-Server (sandbox-ai llm), die die Agenten nutzen können: ein Start mit --llm NAME nimmt einen davon. Schlüssel bleiben Geheimnisse von sandbox-ai; der Verbindungs-Proxy fügt sie unterwegs hinzu, ein Agent sieht nur einen Platzhalter.'},
    'Add a server': {
        'en': 'Add a server',
        'de': 'Server hinzufügen'},
    'Add an LLM server on the chosen host': {
        'en': 'Add an LLM server on the chosen host',
        'de': 'Einen LLM-Server auf dem gewählten Host hinzufügen'},
    "Reachability, TLS, the key, the models and the agents' APIs": {
        'en': "Reachability, TLS, the key, the models and the agents' APIs",
        'de': 'Erreichbarkeit, TLS, der Schlüssel, die Modelle und die APIs der Agenten'},
    'Forget the server (its secrets stay in sandbox-ai secrets)': {
        'en': 'Forget the server (its secrets stay in sandbox-ai secrets)',
        'de': 'Den Server vergessen (seine Geheimnisse bleiben in sandbox-ai secrets)'},
    'Ask the chosen host again': {
        'en': 'Ask the chosen host again',
        'de': 'Den gewählten Host erneut fragen'},
    'LLM servers on {host}: {count}': {
        'en': 'LLM servers on {host}: {count}',
        'de': 'LLM-Server auf {host}: {count}'},
    'No LLM server yet on {host}.': {
        'en': 'No LLM server yet on {host}.',
        'de': 'Noch kein LLM-Server auf {host}.'},
    "Refused: {name} is not a server's name that can be passed on.": {
        'en': "Refused: {name} is not a server's name that can be passed on.",
        'de': 'Abgelehnt: {name} ist kein Servername, der weitergegeben werden kann.'},
    'Could not add {name} on {host}.': {
        'en': 'Could not add {name} on {host}.',
        'de': '{name} konnte auf {host} nicht hinzugefügt werden.'},
    'New LLM server': {
        'en': 'New LLM server',
        'de': 'Neuer LLM-Server'},
    'Forget the LLM server {name} on {host}? Starts with {option} cannot start until it is added again.': {
        'en': 'Forget the LLM server {name} on {host}? Starts with {option} cannot start until it is added again.',
        'de': 'Den LLM-Server {name} auf {host} vergessen? Starts mit {option} können nicht starten, bis er wieder hinzugefügt ist.'},
    'Could not forget {name} on {host}: {error}': {
        'en': 'Could not forget {name} on {host}: {error}',
        'de': '{name} konnte auf {host} nicht vergessen werden: {error}'},
    '{name} removed.': {
        'en': '{name} removed.',
        'de': '{name} entfernt.'},
    'Could not list the LLM servers on {host}: {error}': {
        'en': 'Could not list the LLM servers on {host}: {error}',
        'de': 'Die LLM-Server auf {host} konnten nicht aufgelistet werden: {error}'},
    'A typed key needs the name of the secret to keep it as.': {
        'en': 'A typed key needs the name of the secret to keep it as.',
        'de': 'Ein eingegebener Schlüssel braucht den Namen des Geheimnisses, unter dem er abgelegt wird.'},
    '{name} added.': {
        'en': '{name} added.',
        'de': '{name} hinzugefügt.'},
    'Could not list the models of {name}: {error}': {
        'en': 'Could not list the models of {name}: {error}',
        'de': 'Die Modelle von {name} konnten nicht aufgelistet werden: {error}'},
    'LLM servers of your own, kept by name on this machine or a host: Ollama, LM Studio, llama.cpp, vLLM or another OpenAI-compatible one, local or behind a VPN. A start with --llm NAME reaches only that server; its key stays with the proxy. For all hosts… makes one reachable from every host.': {
        'en': 'LLM servers of your own, kept by name on this machine or a host: Ollama, LM Studio, llama.cpp, vLLM or another OpenAI-compatible one, local or behind a VPN. A start with --llm NAME reaches only that server; its key stays with the proxy. For all hosts… makes one reachable from every host.',
        'de': 'Eigene LLM-Server, unter einem Namen aufbewahrt auf diesem Rechner oder einem Host: Ollama, LM Studio, llama.cpp, vLLM oder ein anderer OpenAI-kompatibler, lokal oder hinter einem VPN. Ein Start mit --llm NAME erreicht nur diesen Server; sein Schlüssel bleibt beim Proxy. Für alle Hosts… macht einen von jedem Host aus erreichbar.'},
    'Add the server you run, then Check it for the agent you use.': {
        'en': 'Add the server you run, then Check it for the agent you use.',
        'de': 'Fügen Sie den Server hinzu, den Sie betreiben, und prüfen Sie ihn dann mit Prüfen für den Agenten, den Sie nutzen.'},
    'On {host} this can only be denied: {reason}': {
        'en': 'On {host} this can only be denied: {reason}',
        'de': 'Auf {host} lässt sich das nur ablehnen: {reason}'},
    '{host} does not let the page be opened elsewhere: {reason}': {
        'en': '{host} does not let the page be opened elsewhere: {reason}',
        'de': '{host} lässt die Seite nicht anderswo öffnen: {reason}'},
    'The address came shortened from {host}: it is not opened here.': {
        'en': 'The address came shortened from {host}: it is not opened here.',
        'de': 'Die Adresse kam gekürzt von {host}: sie wird hier nicht geöffnet.'},
    '{host} asks to open a page on {destination}': {
        'en': '{host} asks to open a page on {destination}',
        'de': '{host} möchte eine Seite auf {destination} öffnen'},
    '(shortened)': {
        'en': '(shortened)',
        'de': '(gekürzt)'},
    'A running {start} is stopped and started again for it: what runs in it now ends.': {
        'en': 'A running {start} is stopped and started again for it: what runs in it now ends.',
        'de': 'Ein laufender Start {start} wird dafür gestoppt und neu gestartet: Was jetzt darin läuft, endet.'},
    'A secret {name} is kept already: replace its value? Everything that names it gets the new one.': {
        'en': 'A secret {name} is kept already: replace its value? Everything that names it gets the new one.',
        'de': 'Ein Geheimnis {name} ist schon abgelegt: seinen Wert ersetzen? Alles, was es nennt, bekommt den neuen.'},
    'A secret {name} is kept already: the key typed replaces its value, for everything that names it. Replace it?': {
        'en': 'A secret {name} is kept already: the key typed replaces its value, for everything that names it. Replace it?',
        'de': 'Ein Geheimnis {name} ist schon abgelegt: Der eingegebene Schlüssel ersetzt seinen Wert, für alles, was es nennt. Ersetzen?'},
    'Add {what} to the kit {name}? Every later start with this kit gets it; a plugin or a hook runs code there.': {
        'en': 'Add {what} to the kit {name}? Every later start with this kit gets it; a plugin or a hook runs code there.',
        'de': '{what} zum Kit {name} hinzufügen? Jeder spätere Start mit diesem Kit bekommt es; ein Plugin oder ein Hook führt dort Code aus.'},
    'Answered: {host} lists it until it has read the answer.': {
        'en': 'Answered: {host} lists it until it has read the answer.',
        'de': 'Beantwortet: {host} listet sie, bis er die Antwort gelesen hat.'},
    'Change': {
        'en': 'Change',
        'de': 'Ändern'},
    'Give {start} the tools of the MCP server {name}?': {
        'en': 'Give {start} the tools of the MCP server {name}?',
        'de': '{start} die Werkzeuge des MCP-Servers {name} geben?'},
    'Answers from:': {
        'en': 'Answers from:',
        'de': 'Antworten von:'},
    'History of the answers on the host chosen': {
        'en': 'History of the answers on the host chosen',
        'de': 'Verlauf der Antworten auf dem gewählten Host'},
    'Let {run} ({where}) reach this until it ends, at once?\n\n{what}': {
        'en': 'Let {run} ({where}) reach this until it ends, at once?\n\n{what}',
        'de': '{run} ({where}) ab sofort bis zu seinem Ende dies erreichen lassen?\n\n{what}'},
    'Let {run} use more of its host until it ends: {changes}?': {
        'en': 'Let {run} use more of its host until it ends: {changes}?',
        'de': '{run} bis zu seinem Ende mehr von seinem Host nutzen lassen: {changes}?'},
    'Looking for the secret {name}…': {
        'en': 'Looking for the secret {name}…',
        'de': 'Das Geheimnis {name} wird gesucht…'},
    'No answers on {host} yet.': {
        'en': 'No answers on {host} yet.',
        'de': 'Noch keine Antworten auf {host}.'},
    'Not added: the secret {name} stays as it is.': {
        'en': 'Not added: the secret {name} stays as it is.',
        'de': 'Nicht hinzugefügt: Das Geheimnis {name} bleibt, wie es ist.'},
    'Not kept: the secret {name} stays as it is.': {
        'en': 'Not kept: the secret {name} stays as it is.',
        'de': 'Nicht abgelegt: Das Geheimnis {name} bleibt, wie es ist.'},
    'Not known which of the defaults were saved on {host}: {error}. The values read again show what it has now.': {
        'en': 'Not known which of the defaults were saved on {host}: {error}. The values read again show what it has now.',
        'de': 'Nicht bekannt, welche der Vorgaben auf {host} gespeichert wurden: {error}. Die neu gelesenen Werte zeigen, was er jetzt hat.'},
    'Nothing was removed: what would go has changed since it was shown. Clean up… shows it again.': {
        'en': 'Nothing was removed: what would go has changed since it was shown. Clean up… shows it again.',
        'de': 'Nichts wurde entfernt: Was entfernt würde, hat sich geändert, seit es gezeigt wurde. Aufräumen… zeigt es erneut.'},
    'Raise': {
        'en': 'Raise',
        'de': 'Erhöhen'},
    'Refresh the history': {
        'en': 'Refresh the history',
        'de': 'Den Verlauf neu laden'},
    'Refused now and at every later start of this project, without a question (Inspection › Remembered › Forget… lifts it; Ctrl+Shift+K)': {
        'en': 'Refused now and at every later start of this project, without a question (Inspection › Remembered › Forget… lifts it; Ctrl+Shift+K)',
        'de': 'Jetzt und bei jedem späteren Start dieses Projekts abgelehnt, ohne Frage (Inspektion › Gemerkt › Vergessen… hebt es auf; Strg+Umschalt+K)'},
    'Refused; not asked again in this run (Ctrl+Shift+D)': {
        'en': 'Refused; not asked again in this run (Ctrl+Shift+D)',
        'de': 'Abgelehnt; in diesem Lauf nicht mehr gefragt (Strg+Umschalt+D)'},
    'Replace': {
        'en': 'Replace',
        'de': 'Ersetzen'},
    'Saved on {host}: {applied}. Refused: {refused} ({reason}). Not tried: {rest}.': {
        'en': 'Saved on {host}: {applied}. Refused: {refused} ({reason}). Not tried: {rest}.',
        'de': 'Gespeichert auf {host}: {applied}. Abgelehnt: {refused} ({reason}). Nicht versucht: {rest}.'},
    'Take {what} ({agent}) out of the kit {name}? Every later start with this kit is without it.': {
        'en': 'Take {what} ({agent}) out of the kit {name}? Every later start with this kit is without it.',
        'de': '{what} ({agent}) aus dem Kit {name} nehmen? Jeder spätere Start mit diesem Kit kommt ohne aus.'},
    'The limits it has now are not known: this may be more than now.': {
        'en': 'The limits it has now are not known: this may be more than now.',
        'de': 'Die Limits, die er jetzt hat, sind nicht bekannt: Das kann mehr sein als jetzt.'},
    'They wait on the Approvals page.': {
        'en': 'They wait on the Approvals page.',
        'de': 'Sie warten auf der Seite Freigaben.'},
    'This run approves at most once, and an allowed name stays pinned for the run: deny it, or allow the name at the next start (--allow-host).': {
        'en': 'This run approves at most once, and an allowed name stays pinned for the run: deny it, or allow the name at the next start (--allow-host).',
        'de': 'Dieser Lauf erlaubt höchstens einmal, und ein erlaubter Name bleibt für den Lauf gepinnt: Lehnen Sie ab, oder erlauben Sie den Namen beim nächsten Start (--allow-host).'},
    'Update sandbox-ai on {host} with sudo from now on?': {
        'en': 'Update sandbox-ai on {host} with sudo from now on?',
        'de': 'sandbox-ai auf {host} ab jetzt mit sudo aktualisieren?'},
    'Update sandbox-ai on {host} without sudo from now on?': {
        'en': 'Update sandbox-ai on {host} without sudo from now on?',
        'de': 'sandbox-ai auf {host} ab jetzt ohne sudo aktualisieren?'},
    'What was added there could not be read: {error}': {
        'en': 'What was added there could not be read: {error}',
        'de': 'Was dort hinzugefügt wurde, ließ sich nicht lesen: {error}'},
    'Whether a secret {name} is kept already could not be told: the key typed would replace its value. Go on?': {
        'en': 'Whether a secret {name} is kept already could not be told: the key typed would replace its value. Go on?',
        'de': 'Ob ein Geheimnis {name} schon abgelegt ist, ließ sich nicht feststellen: Der eingegebene Schlüssel würde seinen Wert ersetzen. Weiter?'},
    'Whether a secret {name} is kept there could not be told: a value it has would be replaced. Go on?': {
        'en': 'Whether a secret {name} is kept there could not be told: a value it has would be replaced. Go on?',
        'de': 'Ob dort ein Geheimnis {name} abgelegt ist, ließ sich nicht feststellen: Ein Wert, den es hat, würde ersetzt. Weiter?'},
    "Whose answers: this machine's or a host's": {
        'en': "Whose answers: this machine's or a host's",
        'de': 'Wessen Antworten: die dieses Rechners oder die eines Hosts'},
    'answered': {
        'en': 'answered',
        'de': 'beantwortet'},
    'kept starts unused for {days} days removed with their HOME (instead of {before})': {
        'en': 'kept starts unused for {days} days removed with their HOME (instead of {before})',
        'de': 'aufbewahrte Starts, {days} Tage ungenutzt, samt HOME entfernt (statt nach {before})'},
    'on this machine': {
        'en': 'on this machine',
        'de': 'auf diesem Rechner'},
    'on {host}': {
        'en': 'on {host}',
        'de': 'auf {host}'},
    'sandbox-ai asks: {count} more questions': {
        'en': 'sandbox-ai asks: {count} more questions',
        'de': 'sandbox-ai fragt: {count} weitere Fragen'},
    "{setting}: sandbox-ai's default": {
        'en': "{setting}: sandbox-ai's default",
        'de': '{setting}: Vorgabe von sandbox-ai'},
    '{limit}: no limit': {
        'en': '{limit}: no limit',
        'de': '{limit}: kein Limit'},
    '{limit}: {value}': {
        'en': '{limit}: {value}',
        'de': '{limit}: {value}'},
    'Not added: no primary password is set and nothing was chosen. The token is still in the dialog.': {
        'en': 'Not added: no primary password is set and nothing was chosen. The token is still in the dialog.',
        'de': 'Nicht hinzugefügt: Es ist kein Hauptpasswort gesetzt und nichts wurde gewählt. Das Token steht noch im Dialog.'},
    'Too short: {count} characters or more.': {
        'en': 'Too short: {count} characters or more.',
        'de': 'Zu kurz: {count} Zeichen oder mehr.'},
    'Strength: weak. Longer, with a few unrelated words, is stronger.': {
        'en': 'Strength: weak. Longer, with a few unrelated words, is stronger.',
        'de': 'Stärke: schwach. Länger, mit einigen nicht zusammenhängenden Wörtern, ist stärker.'},
    'Strength: fair.': {
        'en': 'Strength: fair.',
        'de': 'Stärke: mittel.'},
    'Strength: strong.': {
        'en': 'Strength: strong.',
        'de': 'Stärke: stark.'},
    'Question: how to keep the secret': {
        'en': 'Question: how to keep the secret',
        'de': 'Frage: wie das Geheimnis abgelegt wird'},
    'No system keyring on {host}, and no primary password for its private files: the secret {name} would be kept in a file nobody encrypted. What do you want to do?': {
        'en': 'No system keyring on {host}, and no primary password for its private files: the secret {name} would be kept in a file nobody encrypted. What do you want to do?',
        'de': 'Auf {host} gibt es keinen System-Schlüsselbund und kein Hauptpasswort für die privaten Dateien: Das Geheimnis {name} würde in einer Datei abgelegt, die niemand verschlüsselt hat. Was möchten Sie tun?'},
    'The question about the secret': {
        'en': 'The question about the secret',
        'de': 'Die Frage zum Geheimnis'},
    'Set primary password now': {
        'en': 'Set primary password now',
        'de': 'Hauptpasswort jetzt setzen'},
    'Store unencrypted': {
        'en': 'Store unencrypted',
        'de': 'Unverschlüsselt ablegen'},
    'A primary password encrypts the secrets kept on {host}. It is asked once per session. There is no way to recover it: if it is lost, the secrets it protects are lost.': {
        'en': 'A primary password encrypts the secrets kept on {host}. It is asked once per session. There is no way to recover it: if it is lost, the secrets it protects are lost.',
        'de': 'Ein Hauptpasswort verschlüsselt die auf {host} abgelegten Geheimnisse. Es wird einmal pro Sitzung abgefragt. Es lässt sich nicht wiederherstellen: Geht es verloren, sind auch die damit geschützten Geheimnisse verloren.'},
    'How strong the password is': {
        'en': 'How strong the password is',
        'de': 'Wie stark das Passwort ist'},
    'Set and keep the secret': {
        'en': 'Set and keep the secret',
        'de': 'Setzen und Geheimnis ablegen'},
    '{name} will be a private file only your user can read, not encrypted: a copy of the disk, a backup or another program of yours that reads your home folder shows it. A primary password would encrypt it.': {
        'en': '{name} will be a private file only your user can read, not encrypted: a copy of the disk, a backup or another program of yours that reads your home folder shows it. A primary password would encrypt it.',
        'de': '{name} wird eine private Datei, die nur Ihr Benutzer lesen kann, aber nicht verschlüsselt: Eine Kopie des Datenträgers, ein Backup oder ein anderes Programm von Ihnen, das Ihren Home-Ordner liest, zeigt es. Ein Hauptpasswort würde es verschlüsseln.'},
    'Remember for {host}: do not ask again': {
        'en': 'Remember for {host}: do not ask again',
        'de': 'Für {host} merken: nicht mehr fragen'},
    'Remember for this host': {
        'en': 'Remember for this host',
        'de': 'Für diesen Host merken'},
    'The two are not the same.': {
        'en': 'The two are not the same.',
        'de': 'Die beiden sind nicht gleich.'},
    'Keep the secret': {
        'en': 'Keep the secret',
        'de': 'Geheimnis ablegen'},
    'Primary password ({count} characters or more)': {
        'en': 'Primary password ({count} characters or more)',
        'de': 'Hauptpasswort ({count} Zeichen oder mehr)'},
    'The secrets on {host} are locked. Type the primary password: they stay unlocked for 8 hours.': {
        'en': 'The secrets on {host} are locked. Type the primary password: they stay unlocked for 8 hours.',
        'de': 'Die Geheimnisse auf {host} sind gesperrt. Hauptpasswort eingeben: Danach bleiben sie 8 Stunden entsperrt.'},
    'What the unlock said': {
        'en': 'What the unlock said',
        'de': 'Was das Entsperren gemeldet hat'},
    'Unlocking…': {
        'en': 'Unlocking…',
        'de': 'Entsperre…'},
    'The unlock failed.': {
        'en': 'The unlock failed.',
        'de': 'Das Entsperren ist fehlgeschlagen.'},
    "Not added: {name}'s key was not kept as the secret {secret}: {error}": {
        'en': "Not added: {name}'s key was not kept as the secret {secret}: {error}",
        'de': 'Nicht hinzugefügt: Der Schlüssel von {name} wurde nicht als Geheimnis {secret} abgelegt: {error}'},
    'The secret {name} holds the key typed now.': {
        'en': 'The secret {name} holds the key typed now.',
        'de': 'Das Geheimnis {name} enthält jetzt den eingegebenen Schlüssel.'},
    'Not added: the key was not kept as the secret {secret}: {error}': {
        'en': 'Not added: the key was not kept as the secret {secret}: {error}',
        'de': 'Nicht hinzugefügt: Der Schlüssel wurde nicht als Geheimnis {secret} abgelegt: {error}'},
    'The secret {name} holds the key typed now (its earlier value is gone).': {
        'en': 'The secret {name} holds the key typed now (its earlier value is gone).',
        'de': 'Das Geheimnis {name} enthält jetzt den eingegebenen Schlüssel (sein früherer Wert ist weg).'},
    'The secret {name} may hold the key typed now: whether it was kept before could not be told.': {
        'en': 'The secret {name} may hold the key typed now: whether it was kept before could not be told.',
        'de': 'Das Geheimnis {name} enthält womöglich jetzt den eingegebenen Schlüssel: Ob es vorher abgelegt war, ließ sich nicht feststellen.'},
    'Not added: the secrets are locked and the primary password was not typed. The token is still in the dialog.': {
        'en': 'Not added: the secrets are locked and the primary password was not typed. The token is still in the dialog.',
        'de': 'Nicht hinzugefügt: Die Geheimnisse sind gesperrt und das Hauptpasswort wurde nicht eingegeben. Das Token steht noch im Dialog.'},
    'Primary password again': {
        'en': 'Primary password again',
        'de': 'Hauptpasswort noch einmal'},
    'Type it twice.': {
        'en': 'Type it twice.',
        'de': 'Zweimal eingeben.'},
    'The start runs on {host}. This machine keeps the secret {name}, {host} does not.\n\nSend it to {host}? Its value goes over the SSH connection into that host\'s secret store and is kept there from then on: whoever controls {host} can use it. It is never in a command line, a log or a file on the way.': {
        'en': 'The start runs on {host}. This machine keeps the secret {name}, {host} does not.\n\nSend it to {host}? Its value goes over the SSH connection into that host\'s secret store and is kept there from then on: whoever controls {host} can use it. It is never in a command line, a log or a file on the way.',
        'de': 'Der Start läuft auf {host}. Diese Maschine hat das Geheimnis {name}, {host} nicht.\n\nAn {host} schicken? Sein Wert geht über die SSH-Verbindung in den Geheimnisspeicher jenes Hosts und bleibt dort: Wer {host} kontrolliert, kann es nutzen. Es steht nie in einer Befehlszeile, einem Log oder einer Datei auf dem Weg.'},
    'Send it': {
        'en': 'Send it',
        'de': 'Schicken'},
    'Type it instead': {
        'en': 'Type it instead',
        'de': 'Stattdessen eingeben'},
    'Sent the secret {name} to {host}.': {
        'en': 'Sent the secret {name} to {host}.',
        'de': 'Das Geheimnis {name} wurde an {host} geschickt.'},
    'Not sent: {error}': {
        'en': 'Not sent: {error}',
        'de': 'Nicht geschickt: {error}'},
    '  {host}: the installation runs in a terminal tab, where sudo asks for the password': {
        'en': '  {host}: the installation runs in a terminal tab, where sudo asks for the password',
        'de': '  {host}: Die Installation läuft in einem Terminal-Tab, wo sudo nach dem Passwort fragt'},
    'A click takes the folder; a double-click or Enter takes it and goes on': {
        'en': 'A click takes the folder; a double-click or Enter takes it and goes on',
        'de': 'Ein Klick übernimmt den Ordner; ein Doppelklick oder die Eingabetaste übernimmt ihn und geht weiter'},
    'As whom': {
        'en': 'As whom',
        'de': 'Als wer'},
    'Command (double-click the row or Copy copies it): {command}': {
        'en': 'Command (double-click the row or Copy copies it): {command}',
        'de': 'Befehl (ein Doppelklick auf die Zeile oder Kopieren kopiert ihn): {command}'},
    'Folders used last': {
        'en': 'Folders used last',
        'de': 'Zuletzt genutzte Ordner'},
    'For every user, under:': {
        'en': 'For every user, under:',
        'de': 'Für jeden Benutzer, unter:'},
    'For the SSH user ({user}): in its ~/.local': {
        'en': 'For the SSH user ({user}): in its ~/.local',
        'de': 'Für den SSH-Benutzer ({user}): in seinem ~/.local'},
    'From': {
        'en': 'From',
        'de': 'Woher'},
    'task|From': {
        'en': 'task|From',
        'de': 'Von'},
    'How to fix: {hint}': {
        'en': 'How to fix: {hint}',
        'de': 'So beheben Sie es: {hint}'},
    'Install': {
        'en': 'Install',
        'de': 'Installieren'},
    'Install sandbox-ai on the host': {
        'en': 'Install sandbox-ai on the host',
        'de': 'sandbox-ai auf dem Host installieren'},
    "Install sandbox-ai on this host: for the SSH user or every user, as root, with sudo or without, from this machine's copy or the signed release (sandbox-ai hosts install)": {
        'en': "Install sandbox-ai on this host: for the SSH user or every user, as root, with sudo or without, from this machine's copy or the signed release (sandbox-ai hosts install)",
        'de': 'sandbox-ai auf diesem Host installieren: für den SSH-Benutzer oder jeden Benutzer, als root, mit oder ohne sudo, aus der Kopie dieses Rechners oder der signierten Version (sandbox-ai hosts install)'},
    'Install sandbox-ai on {host}': {
        'en': 'Install sandbox-ai on {host}',
        'de': 'sandbox-ai auf {host} installieren'},
    'Install sandbox-ai on {host} {how}? An installation there is replaced.': {
        'en': 'Install sandbox-ai on {host} {how}? An installation there is replaced.',
        'de': 'sandbox-ai auf {host} installieren, {how}? Eine Installation dort wird ersetzt.'},
    'Installing sandbox-ai on {host}…': {
        'en': 'Installing sandbox-ai on {host}…',
        'de': 'sandbox-ai wird auf {host} installiert…'},
    'Install…': {
        'en': 'Install…',
        'de': 'Installieren…'},
    'Prefix': {
        'en': 'Prefix',
        'de': 'Präfix'},
    'Sections folded': {
        'en': 'Sections folded',
        'de': 'Abschnitte eingeklappt'},
    'Sections unfolded': {
        'en': 'Sections unfolded',
        'de': 'Abschnitte aufgeklappt'},
    'Select a check to read it whole here.': {
        'en': 'Select a check to read it whole here.',
        'de': 'Wählen Sie eine Prüfung, um sie hier ganz zu lesen.'},
    'The check chosen, whole': {
        'en': 'The check chosen, whole',
        'de': 'Die gewählte Prüfung, ganz'},
    'The doctor answered in a form this app does not read: its text is below, as it came.': {
        'en': 'The doctor answered in a form this app does not read: its text is below, as it came.',
        'de': 'Der Doctor antwortete in einer Form, die diese App nicht liest: Sein Text steht unten, wie er kam.'},
    "The doctor's checks": {
        'en': "The doctor's checks",
        'de': 'Die Prüfungen des Doctors'},
    'The signed release, downloaded by the host': {
        'en': 'The signed release, downloaded by the host',
        'de': 'Die signierte Version, vom Host heruntergeladen'},
    'This machine installs with install.sh (or: sandbox-ai update).': {
        'en': 'This machine installs with install.sh (or: sandbox-ai update).',
        'de': 'Dieser Rechner installiert mit install.sh (oder: sandbox-ai update).'},
    "This machine's copy ({version})": {
        'en': "This machine's copy ({version})",
        'de': 'Die Kopie dieses Rechners ({version})'},
    'This sandbox-ai cannot install on hosts yet: update it.': {
        'en': 'This sandbox-ai cannot install on hosts yet: update it.',
        'de': 'Dieses sandbox-ai kann noch nicht auf Hosts installieren: Aktualisieren Sie es.'},
    'Used last': {
        'en': 'Used last',
        'de': 'Zuletzt genutzt'},
    'What was found: {detail}': {
        'en': 'What was found: {detail}',
        'de': 'Gefunden: {detail}'},
    'Where': {
        'en': 'Where',
        'de': 'Wo'},
    'Whether the update runs with sudo (a system installation needs it)': {
        'en': 'Whether the update runs with sudo (a system installation needs it)',
        'de': 'Ob die Aktualisierung mit sudo läuft (eine Systeminstallation braucht es)'},
    'as root': {
        'en': 'as root',
        'de': 'als root'},
    'as root (the SSH user is root)': {
        'en': 'as root (the SSH user is root)',
        'de': 'als root (der SSH-Benutzer ist root)'},
    'for every user under {prefix}': {
        'en': 'for every user under {prefix}',
        'de': 'für jeden Benutzer unter {prefix}'},
    'for the SSH user': {
        'en': 'for the SSH user',
        'de': 'für den SSH-Benutzer'},
    'from the signed release ({version})': {
        'en': 'from the signed release ({version})',
        'de': 'aus der signierten Version ({version})'},
    "from this machine's copy": {
        'en': "from this machine's copy",
        'de': 'aus der Kopie dieses Rechners'},
    'sudo as set for the host': {
        'en': 'sudo as set for the host',
        'de': 'sudo wie für den Host eingestellt'},
    'sudo as set for the host ({how})': {
        'en': 'sudo as set for the host ({how})',
        'de': 'sudo wie für den Host eingestellt ({how})'},
    'the lists of this page too': {
        'en': 'the lists of this page too',
        'de': 'auch die Listen dieser Seite'},
    'the newest': {
        'en': 'the newest',
        'de': 'die neueste'},
    'the newest (or X.Y.Z)': {
        'en': 'the newest (or X.Y.Z)',
        'de': 'die neueste (oder X.Y.Z)'},
    'the strip of icons shows every page: Only icons off shows the sections': {
        'en': 'the strip of icons shows every page: Only icons off shows the sections',
        'de': 'die Symbolleiste zeigt jede Seite: Nur Symbole aus zeigt die Abschnitte'},
    'with sudo': {
        'en': 'with sudo',
        'de': 'mit sudo'},
    'with sudo (asked there when sudo wants a password)': {
        'en': 'with sudo (asked there when sudo wants a password)',
        'de': 'mit sudo (dort gefragt, wenn sudo ein Passwort will)'},
    'without sudo': {
        'en': 'without sudo',
        'de': 'ohne sudo'},
    'without sudo (refused where root is needed)': {
        'en': 'without sudo (refused where root is needed)',
        'de': 'ohne sudo (abgelehnt, wo root nötig ist)'},
    '{folder}   (used {time})': {
        'en': '{folder}   (used {time})',
        'de': '{folder}   (genutzt {time})'},
    '{host}: install': {
        'en': '{host}: install',
        'de': '{host}: Installation'},
    '{host}: installing {how}…': {
        'en': '{host}: installing {how}…',
        'de': '{host}: Installation {how}…'},
    '{host}: not installed: {error}': {
        'en': '{host}: not installed: {error}',
        'de': '{host}: nicht installiert: {error}'},
    '{host}: sandbox-ai {before} -> {after}': {
        'en': '{host}: sandbox-ai {before} -> {after}',
        'de': '{host}: sandbox-ai {before} -> {after}'},
    'Update from here…': {
        'en': 'Update from here…',
        'de': 'Von hier aktualisieren…'},
    "Install this machine's sandbox-ai on the host, as the installation it has (the user's own or the system's): for a host that cannot reach the release server, or before a release is published (sandbox-ai hosts update --from-here)": {
        'en': "Install this machine's sandbox-ai on the host, as the installation it has (the user's own or the system's): for a host that cannot reach the release server, or before a release is published (sandbox-ai hosts update --from-here)",
        'de': 'Das sandbox-ai dieses Rechners auf dem Host installieren, als die Installation, die er hat (die des Benutzers oder die des Systems): für einen Host, der den Release-Server nicht erreicht, oder bevor ein Release veröffentlicht ist (sandbox-ai hosts update --from-here)'},
    "Update the host from this machine's copy": {
        'en': "Update the host from this machine's copy",
        'de': 'Den Host mit der Kopie dieses Rechners aktualisieren'},
    'This sandbox-ai cannot update hosts from its own copy yet: update it.': {
        'en': 'This sandbox-ai cannot update hosts from its own copy yet: update it.',
        'de': 'Dieses sandbox-ai kann Hosts noch nicht mit seiner eigenen Kopie aktualisieren; aktualisieren Sie es.'},
    "Put this machine's sandbox-ai on {host}, as the installation it has there? It runs there with the rights of that installation.": {
        'en': "Put this machine's sandbox-ai on {host}, as the installation it has there? It runs there with the rights of that installation.",
        'de': 'Das sandbox-ai dieses Rechners auf {host} bringen, als die Installation, die er dort hat? Es läuft dort mit den Rechten dieser Installation.'},
    "Update from this machine's copy": {
        'en': "Update from this machine's copy",
        'de': 'Mit der Kopie dieses Rechners aktualisieren'},
    'Update from here': {
        'en': 'Update from here',
        'de': 'Von hier aktualisieren'},
    'No release of sandbox-ai is published for {host} to download.': {
        'en': 'No release of sandbox-ai is published for {host} to download.',
        'de': 'Für {host} ist kein Release von sandbox-ai zum Herunterladen veröffentlicht.'},
    # == review round 5 ==
    'A device is a path under /dev/, or usb:VENDOR:PRODUCT[:SERIAL].': {
        'en': 'A device is a path under /dev/, or usb:VENDOR:PRODUCT[:SERIAL].',
        'de': 'Ein Gerät ist ein Pfad unter /dev/ oder usb:VENDOR:PRODUCT[:SERIAL].'},
    'A different version was trusted before, but this app has no copy of it (trusted elsewhere): read the whole file below.': {
        'en': 'A different version was trusted before, but this app has no copy of it (trusted elsewhere): read the whole file below.',
        'de': 'Vorher war eine andere Fassung vertraut, aber diese App hat keine Kopie davon (anderswo vertraut): Lesen Sie die ganze Datei unten.'},
    "A key typed here is kept as a secret of sandbox-ai on the server's host (standard input, over SSH for another host, never a command line); the server's entry only names that secret, and the proxy adds the key on the wire.": {
        'en': "A key typed here is kept as a secret of sandbox-ai on the server's host (standard input, over SSH for another host, never a command line); the server's entry only names that secret, and the proxy adds the key on the wire.",
        'de': 'Ein hier eingegebener Schlüssel wird als Geheimnis von sandbox-ai auf dem Host des Servers hinterlegt (über die Standardeingabe, für einen anderen Host über SSH, nie in einer Befehlszeile); der Eintrag des Servers nennt nur dieses Geheimnis, und der Proxy fügt den Schlüssel bei der Übertragung ein.'},
    'Changes against the version you trusted last:': {
        'en': 'Changes against the version you trusted last:',
        'de': 'Änderungen gegenüber der zuletzt von Ihnen vertrauten Fassung:'},
    'Drop the CA it has': {
        'en': 'Drop the CA it has',
        'de': 'Seine CA entfernen'},
    'Lines marked {mark} weaken the sandbox: trust them only if you chose them.': {
        'en': 'Lines marked {mark} weaken the sandbox: trust them only if you chose them.',
        'de': 'Mit {mark} markierte Zeilen schwächen die Sandbox: Vertrauen Sie ihnen nur, wenn Sie sie selbst gewählt haben.'},
    'Nothing was trusted for this file before: all of it is new.': {
        'en': 'Nothing was trusted for this file before: all of it is new.',
        'de': 'Dieser Datei wurde vorher nichts vertraut: Alles daran ist neu.'},
    "Take {name} out of {start}'s options? Its later starts go without it.": {
        'en': "Take {name} out of {start}'s options? Its later starts go without it.",
        'de': '{name} aus den Optionen von {start} entfernen? Seine späteren Starts laufen ohne ihn.'},
    'The file also sets (no part of the board shows it; Apply trusts it too): {list}': {
        'en': 'The file also sets (no part of the board shows it; Apply trusts it too): {list}',
        'de': 'Die Datei legt außerdem fest (kein Teil des Boards zeigt es; Übernehmen vertraut auch dem): {list}'},
    'The sandbox-ai on {host} is too old for this: `sandbox-ai {command}` there does not know {options}. Update the host (Hosts › Update sandbox-ai), then try again.': {
        'en': 'The sandbox-ai on {host} is too old for this: `sandbox-ai {command}` there does not know {options}. Update the host (Hosts › Update sandbox-ai), then try again.',
        'de': 'Das sandbox-ai auf {host} ist dafür zu alt: `sandbox-ai {command}` kennt dort {options} nicht. Aktualisieren Sie den Host (Hosts › sandbox-ai aktualisieren) und versuchen Sie es dann erneut.'},
    'The whole file that will be trusted:': {
        'en': 'The whole file that will be trusted:',
        'de': 'Die ganze Datei, der vertraut wird:'},
    'Trust exactly this content (see the details: the changes against the version you trusted last, and the whole file)? The launcher refuses the file if it changes afterwards.': {
        'en': 'Trust exactly this content (see the details: the changes against the version you trusted last, and the whole file)? The launcher refuses the file if it changes afterwards.',
        'de': 'Genau diesem Inhalt vertrauen (siehe Details: die Änderungen gegenüber der zuletzt vertrauten Fassung und die ganze Datei)? Der Launcher lehnt die Datei ab, wenn sie sich danach ändert.'},
    'What will be trusted:': {
        'en': 'What will be trusted:',
        'de': 'Was vertraut wird:'},
    'Write {path} with this content and trust exactly it? The details show the changes against the version you trusted last, and the whole file.': {
        'en': 'Write {path} with this content and trust exactly it? The details show the changes against the version you trusted last, and the whole file.',
        'de': '{path} mit diesem Inhalt schreiben und genau ihm vertrauen? Die Details zeigen die Änderungen gegenüber der zuletzt vertrauten Fassung und die ganze Datei.'},
    'a laxer security mode than your default ({mode})': {
        'en': 'a laxer security mode than your default ({mode})',
        'de': 'ein lockererer Sicherheitsmodus als Ihre Voreinstellung ({mode})'},
    'debug logs: the logs keep much more of what passes': {
        'en': 'debug logs: the logs keep much more of what passes',
        'de': 'Debug-Protokolle: Die Protokolle halten viel mehr von dem fest, was durchgeht'},
    'fewer canary tokens: a secret leaving is noticed less often': {
        'en': 'fewer canary tokens: a secret leaving is noticed less often',
        'de': 'weniger Canary-Token: Ein abfließendes Geheimnis wird seltener bemerkt'},
    "sandbox-ai llm add --replace --no-ca: the server is reached with the system's CAs again": {
        'en': "sandbox-ai llm add --replace --no-ca: the server is reached with the system's CAs again",
        'de': 'sandbox-ai llm add --replace --no-ca: Der Server wird wieder mit den CAs des Systems erreicht'},
    'the project defines its own MCP servers (programs with their own folders and network)': {
        'en': 'the project defines its own MCP servers (programs with their own folders and network)',
        'de': 'das Projekt legt eigene MCP-Server fest (Programme mit eigenen Ordnern und Netzwerk)'},
    "the project's own ruleset decides requests (it may allow what is asked otherwise)": {
        'en': "the project's own ruleset decides requests (it may allow what is asked otherwise)",
        'de': 'das eigene Regelwerk des Projekts entscheidet über Anfragen (es kann erlauben, was sonst nachgefragt wird)'},
    'the sandbox HOME is kept after the start: what the agent wrote there stays and runs again': {
        'en': 'the sandbox HOME is kept after the start: what the agent wrote there stays and runs again',
        'de': 'das HOME der Sandbox bleibt nach dem Start erhalten: Was der Agent dort schrieb, bleibt und läuft wieder'},
    'to be trusted': {
        'en': 'to be trusted',
        'de': 'wird vertraut'},
    'trusted before': {
        'en': 'trusted before',
        'de': 'vorher vertraut'},
    'widens what the sandbox may do or see': {
        'en': 'widens what the sandbox may do or see',
        'de': 'erweitert, was die Sandbox darf oder sieht'},
    # == review round 6: the trust question names every workspace, agent argument and weakening option ==
    'Message': {
        'en': 'Message',
        'de': 'Nachricht'},
    'read-only for the agent, outside the project': {
        'en': 'read-only for the agent, outside the project',
        'de': 'für den Agenten nur lesbar, außerhalb des Projekts'},
    'writable for the agent, outside the project': {
        'en': 'writable for the agent, outside the project',
        'de': 'für den Agenten beschreibbar, außerhalb des Projekts'},
    'further folders the agent sees in every start of the project': {
        'en': 'further folders the agent sees in every start of the project',
        'de': 'weitere Ordner, die der Agent in jedem Start des Projekts sieht'},
    'arguments for the agent itself: they can change what it does': {
        'en': 'arguments for the agent itself: they can change what it does',
        'de': 'Argumente für den Agenten selbst: Damit lässt sich ändern, was er tut'},
    'It also passes what no part of the board shows:': {
        'en': 'It also passes what no part of the board shows:',
        'de': 'Außerdem wird übergeben, was kein Teil des Boards zeigt:'},
    'These changes were made to a version of the project file that is not trusted or no longer there: Apply (it shows everything that will be trusted and asks) before you start them.': {
        'en': 'These changes were made to a version of the project file that is not trusted or no longer there: Apply (it shows everything that will be trusted and asks) before you start them.',
        'de': 'Diese Änderungen wurden an einer Fassung der Projektdatei vorgenommen, der nicht vertraut wird oder die nicht mehr da ist: Wählen Sie Übernehmen (es zeigt alles, dem vertraut wird, und fragt), bevor Sie sie starten.'},
    '{start} has no MCP server in its options.': {
        'en': '{start} has no MCP server in its options.',
        'de': '{start} hat keinen MCP-Server in seinen Optionen.'},
    'Add a workspace first: without one the sandbox would get the folder the app runs in - often your HOME - as its writable /work.': {
        'en': 'Add a workspace first: without one the sandbox would get the folder the app runs in - often your HOME - as its writable /work.',
        'de': 'Fügen Sie zuerst einen Arbeitsordner hinzu: Ohne einen bekäme die Sandbox den Ordner, in dem die App läuft - oft Ihr HOME -, als beschreibbares /work.'},
    'Choose a host above (or select a start of the host to clean up on).': {
        'en': 'Choose a host above (or select a start of the host to clean up on).',
        'de': 'Wählen Sie oben einen Host (oder einen Start des Hosts, auf dem aufgeräumt werden soll).'},
    'Choose the workspace first (the tab Workspace of the options: {where}). Without one the sandbox would get the folder the app runs in - often your HOME - as its writable /work.': {
        'en': 'Choose the workspace first (the tab Workspace of the options: {where}). Without one the sandbox would get the folder the app runs in - often your HOME - as its writable /work.',
        'de': 'Wählen Sie zuerst den Arbeitsordner (Reiter Arbeitsordner der Optionen: {where}). Ohne einen bekäme die Sandbox den Ordner, in dem die App läuft - oft Ihr HOME -, als beschreibbares /work.'},
    'Choose…': {
        'en': 'Choose…',
        'de': 'Wählen…'},
    'Files of the sandbox': {
        'en': 'Files of the sandbox',
        'de': 'Dateien der Sandbox'},
    'Filter': {
        'en': 'Filter',
        'de': 'Filter'},
    'Folder of a sandbox': {
        'en': 'Folder of a sandbox',
        'de': 'Ordner einer Sandbox'},
    'Folder the app was started in': {
        'en': 'Folder the app was started in',
        'de': 'Ordner, in dem die App gestartet wurde'},
    'Help text': {
        'en': 'Help text',
        'de': 'Hilfetext'},
    'Not accepted: {reason}': {
        'en': 'Not accepted: {reason}',
        'de': 'Nicht angenommen: {reason}'},
    'Remove these? Kept starts are deleted with their HOME; this cannot be undone.': {
        'en': 'Remove these? Kept starts are deleted with their HOME; this cannot be undone.',
        'de': 'Diese entfernen? Aufbewahrte Starts werden samt ihrem HOME gelöscht; das lässt sich nicht rückgängig machen.'},
    'Search the help': {
        'en': 'Search the help',
        'de': 'Die Hilfe durchsuchen'},
    'Sections': {
        'en': 'Sections',
        'de': 'Abschnitte'},
    'Session name': {
        'en': 'Session name',
        'de': 'Name der Sitzung'},
    'Since': {
        'en': 'Since',
        'de': 'Seit'},
    'Starts: {count}, running: {running}, paused: {paused}': {
        'en': 'Starts: {count}, running: {running}, paused: {paused}',
        'de': 'Starts: {count}, laufend: {running}, pausiert: {paused}'},
    'The workspace was empty: the project folder {path} is the workspace.': {
        'en': 'The workspace was empty: the project folder {path} is the workspace.',
        'de': 'Der Arbeitsordner war leer: Der Projektordner {path} ist der Arbeitsordner.'},
    'a folder of this machine, or open a project folder above': {
        'en': 'a folder of this machine, or open a project folder above',
        'de': 'ein Ordner dieses Rechners, oder öffnen Sie oben einen Projektordner'},
    'a folder on {host}, typed in': {
        'en': 'a folder on {host}, typed in',
        'de': 'ein Ordner auf {host}, eingetippt'},
    "A login for {name} is there already: its token is replaced by the secret {secret}'s for every later start that uses it. Replace it?": {
        'en': "A login for {name} is there already: its token is replaced by the secret {secret}'s for every later start that uses it. Replace it?",
        'de': 'Eine Anmeldung für {name} gibt es schon: Ihr Token wird für jeden späteren Start, der sie nutzt, durch das des Geheimnisses {secret} ersetzt. Ersetzen?'},
    'An MCP server {name} is there already: replace its definition for every start that uses it?': {
        'en': 'An MCP server {name} is there already: replace its definition for every start that uses it?',
        'de': 'Einen MCP-Server {name} gibt es schon: seine Definition für jeden Start ersetzen, der ihn nutzt?'},
    'Not added: the login for {name} stays as it is.': {
        'en': 'Not added: the login for {name} stays as it is.',
        'de': 'Nicht hinzugefügt: Die Anmeldung für {name} bleibt, wie sie ist.'},
    "A login's name is 1-32 lowercase letters, digits, '_', '.' or '-', starting with a letter.": {
        'en': "A login's name is 1-32 lowercase letters, digits, '_', '.' or '-', starting with a letter.",
        'de': "Der Name einer Anmeldung hat 1-32 Kleinbuchstaben, Ziffern, '_', '.' oder '-' und beginnt mit einem Buchstaben."},
    'ADDRESS:PORT the service listens on (--listen); empty: {listen}, this host only': {
        'en': 'ADDRESS:PORT the service listens on (--listen); empty: {listen}, this host only',
        'de': 'ADRESSE:PORT, auf der der Dienst lauscht (--listen); leer: {listen}, nur dieser Rechner'},
    'Add login…': {
        'en': 'Add login…',
        'de': 'Anmeldung hinzufügen…'},
    'Certificate': {
        'en': 'Certificate',
        'de': 'Zertifikat'},
    'Fetch xterm.js': {
        'en': 'Fetch xterm.js',
        'de': 'xterm.js holen'},
    'Give the absolute path of a folder on {host}.': {
        'en': 'Give the absolute path of a folder on {host}.',
        'de': 'Geben Sie den absoluten Pfad eines Ordners auf {host} an.'},
    'Give the login {name} a new password and TOTP secret? The old ones stop working.': {
        'en': 'Give the login {name} a new password and TOTP secret? The old ones stop working.',
        'de': 'Der Anmeldung {name} ein neues Passwort und ein neues TOTP-Geheimnis geben? Die alten gelten dann nicht mehr.'},
    'Listen on': {
        'en': 'Listen on',
        'de': 'Lauschen auf'},
    'Logins of the web interface': {
        'en': 'Logins of the web interface',
        'de': 'Anmeldungen der Weboberfläche'},
    'Make a new certificate for the web interface? Its fingerprint changes: every browser that trusted the old one asks again, and the running service uses it after its restart.': {
        'en': 'Make a new certificate for the web interface? Its fingerprint changes: every browser that trusted the old one asks again, and the running service uses it after its restart.',
        'de': 'Ein neues Zertifikat für die Weboberfläche erstellen? Sein Fingerabdruck ändert sich: Jeder Browser, der dem alten vertraut hat, fragt erneut, und der laufende Dienst nutzt es nach seinem Neustart.'},
    "Name of the login (lowercase letters, digits, '_', '.' or '-', starting with a letter):": {
        'en': "Name of the login (lowercase letters, digits, '_', '.' or '-', starting with a letter):",
        'de': "Name der Anmeldung (Kleinbuchstaben, Ziffern, '_', '.' oder '-', beginnend mit einem Buchstaben):"},
    'New password': {
        'en': 'New password',
        'de': 'Neues Passwort'},
    'New password…': {
        'en': 'New password…',
        'de': 'Neues Passwort…'},
    'No login on {host} yet: Add login… makes the first.': {
        'en': 'No login on {host} yet: Add login… makes the first.',
        'de': 'Noch keine Anmeldung auf {host}: „Anmeldung hinzufügen…“ legt die erste an.'},
    'Not checked: the key is not sent over plain http outside the local networks (use https, or allow it).': {
        'en': 'Not checked: the key is not sent over plain http outside the local networks (use https, or allow it).',
        'de': 'Nicht geprüft: Der Schlüssel wird nicht über einfaches http außerhalb der lokalen Netze gesendet (nutzen Sie https, oder erlauben Sie es).'},
    'Remove the login {name} of the web interface? Its sessions end at their next request.': {
        'en': 'Remove the login {name} of the web interface? Its sessions end at their next request.',
        'de': 'Die Anmeldung {name} der Weboberfläche entfernen? Ihre Sitzungen enden bei ihrer nächsten Anfrage.'},
    'Renew': {
        'en': 'Renew',
        'de': 'Erneuern'},
    'Renew certificate…': {
        'en': 'Renew certificate…',
        'de': 'Zertifikat erneuern…'},
    'Run the service…': {
        'en': 'Run the service…',
        'de': 'Dienst starten…'},
    'Run the web interface on {listen}? Other machines that reach that address can open its login page (a password and a TOTP code are still asked).': {
        'en': 'Run the web interface on {listen}? Other machines that reach that address can open its login page (a password and a TOTP code are still asked).',
        'de': 'Die Weboberfläche auf {listen} starten? Andere Rechner, die diese Adresse erreichen, können ihre Anmeldeseite öffnen (Passwort und TOTP-Code werden weiterhin verlangt).'},
    'Select a login first.': {
        'en': 'Select a login first.',
        'de': 'Wählen Sie zuerst eine Anmeldung.'},
    "Show a project's .sandbox-ai.json on that host (the selected one, or a folder you name) with every key and the changes against the version trusted last, and trust exactly that content": {
        'en': "Show a project's .sandbox-ai.json on that host (the selected one, or a folder you name) with every key and the changes against the version trusted last, and trust exactly that content",
        'de': 'Die .sandbox-ai.json eines Projekts auf dem gewählten Rechner zeigen (die gewählte oder die eines Ordners, den Sie nennen), mit jedem Schlüssel und den Änderungen gegenüber der zuletzt vertrauten Fassung, und genau diesem Inhalt vertrauen'},
    'Show fingerprint': {
        'en': 'Show fingerprint',
        'de': 'Fingerabdruck zeigen'},
    "The host's web interface (sandbox-ai web there): who may log in, its certificate and the service itself. Passwords and TOTP codes are typed in a terminal, never through the app.": {
        'en': "The host's web interface (sandbox-ai web there): who may log in, its certificate and the service itself. Passwords and TOTP codes are typed in a terminal, never through the app.",
        'de': 'Die Weboberfläche des Rechners (sandbox-ai web dort): wer sich anmelden darf, ihr Zertifikat und der Dienst selbst. Passwörter und TOTP-Codes werden in einem Terminal eingetippt, nie über die App.'},
    'Trusted on {host}: {path}': {
        'en': 'Trusted on {host}: {path}',
        'de': 'Vertraut auf {host}: {path}'},
    'Web interface': {
        'en': 'Web interface',
        'de': 'Weboberfläche'},
    'sandbox-ai web cert --renew: a new certificate with another fingerprint; asked first': {
        'en': 'sandbox-ai web cert --renew: a new certificate with another fingerprint; asked first',
        'de': 'sandbox-ai web cert --renew: ein neues Zertifikat mit anderem Fingerabdruck; mit Rückfrage'},
    "sandbox-ai web cert: the certificate's SHA-256 fingerprint, to compare with what the browser shows": {
        'en': "sandbox-ai web cert: the certificate's SHA-256 fingerprint, to compare with what the browser shows",
        'de': 'sandbox-ai web cert: der SHA-256-Fingerabdruck des Zertifikats, zum Vergleich mit dem, was der Browser zeigt'},
    'Start the web interface in a terminal tab; it runs as long as that terminal does (sandbox-ai web serve)': {
        'en': 'Start the web interface in a terminal tab; it runs as long as that terminal does (sandbox-ai web serve)',
        'de': 'Die Weboberfläche in einem Terminal-Tab starten; sie läuft, solange dieses Terminal läuft (sandbox-ai web serve)'},
    'sandbox-ai web user add NAME in a terminal: a password (12 or more characters) and a TOTP code from your app': {
        'en': 'sandbox-ai web user add NAME in a terminal: a password (12 or more characters) and a TOTP code from your app',
        'de': 'sandbox-ai web user add NAME in einem Terminal: ein Passwort (12 oder mehr Zeichen) und ein TOTP-Code aus Ihrer App'},
    "Read the web interface's users again (sandbox-ai web user list on the host)": {
        'en': "Read the web interface's users again (sandbox-ai web user list on the host)",
        'de': 'Die Benutzer der Weboberfläche neu lesen (sandbox-ai web user list auf dem Host)'},
    'sandbox-ai web user remove NAME: its sessions end; asked first': {
        'en': 'sandbox-ai web user remove NAME: its sessions end; asked first',
        'de': 'sandbox-ai web user remove NAME: Seine Sitzungen enden; mit Rückfrage'},
    'sandbox-ai web user reset NAME in a terminal: a new password and TOTP secret; asked first': {
        'en': 'sandbox-ai web user reset NAME in a terminal: a new password and TOTP secret; asked first',
        'de': 'sandbox-ai web user reset NAME in einem Terminal: ein neues Passwort und TOTP-Geheimnis; mit Rückfrage'},
    "Download the terminals' xterm.js from registry.npmjs.org, pinned and checked (sandbox-ai web vendor, in a terminal)": {
        'en': "Download the terminals' xterm.js from registry.npmjs.org, pinned and checked (sandbox-ai web vendor, in a terminal)",
        'de': 'xterm.js für die Terminals von registry.npmjs.org herunterladen, gepinnt und geprüft (sandbox-ai web vendor, in einem Terminal)'},
    'web login {name}': {
        'en': 'web login {name}',
        'de': 'Web-Anmeldung {name}'},
    'web serve': {
        'en': 'web serve',
        'de': 'web serve'},
    'web vendor': {
        'en': 'web vendor',
        'de': 'web vendor'},
    '{count} login(s) on {host}.': {
        'en': '{count} login(s) on {host}.',
        'de': '{count} Anmeldungen auf {host}.'},
    '{path} cannot be read: {error}': {
        'en': '{path} cannot be read: {error}',
        'de': '{path} kann nicht gelesen werden: {error}'},
    '{name} was not added: its catalog {catalog} is not signed by a trusted key.': {
        'en': '{name} was not added: its catalog {catalog} is not signed by a trusted key.',
        'de': '{name} wurde nicht hinzugefügt: Sein Katalog {catalog} ist nicht mit einem vertrauenswürdigen Schlüssel signiert.'},
    '{name} was not added: its catalog is not signed by a trusted key.': {
        'en': '{name} was not added: its catalog is not signed by a trusted key.',
        'de': '{name} wurde nicht hinzugefügt: Sein Katalog ist nicht mit einem vertrauenswürdigen Schlüssel signiert.'},
    'Unsigned means that nobody vouched that the server is built from its pinned sources and works with sandbox-ai; it runs in a sandbox of its own all the same.': {
        'en': 'Unsigned means that nobody vouched that the server is built from its pinned sources and works with sandbox-ai; it runs in a sandbox of its own all the same.',
        'de': 'Nicht signiert heißt: Niemand hat dafür gebürgt, dass der Server aus seinen gepinnten Quellen gebaut ist und mit sandbox-ai funktioniert; er läuft trotzdem in einer eigenen Sandbox.'},
    'Add {name} anyway (--unsigned)?': {
        'en': 'Add {name} anyway (--unsigned)?',
        'de': '{name} trotzdem hinzufügen (--unsigned)?'},
    'signed': {
        'en': 'signed',
        'de': 'signiert'},
    'unsigned': {
        'en': 'unsigned',
        'de': 'nicht signiert'},
    'signature bad': {
        'en': 'signature bad',
        'de': 'Signatur ungültig'},
    'Signature': {
        'en': 'Signature',
        'de': 'Signatur'},
    'More warnings in the log: {count}': {
        'en': 'More warnings in the log: {count}',
        'de': 'Weitere Warnungen im Log: {count}'},
    'Show details…': {
        'en': 'Show details…',
        'de': 'Details zeigen…'},
    'Hide details…': {
        'en': 'Hide details…',
        'de': 'Details ausblenden…'},
    'Open shell': {
        'en': 'Open shell',
        'de': 'Shell öffnen'},
    'Only while the session runs (a session the app knows: see Sessions)': {
        'en': 'Only while the session runs (a session the app knows: see Sessions)',
        'de': 'Nur solange die Sitzung läuft (eine Sitzung, die die App kennt: siehe Sitzungen)'},
    'Filter names…': {
        'en': 'Filter names…',
        'de': 'Namen filtern…'},
    'Filter names': {
        'en': 'Filter names',
        'de': 'Namen filtern'},
    'Only the names that hold this text ({shortcut}; * and ? as wildcards; Escape empties it)': {
        'en': 'Only the names that hold this text ({shortcut}; * and ? as wildcards; Escape empties it)',
        'de': 'Nur die Namen, die diesen Text enthalten ({shortcut}; * und ? als Platzhalter; Escape leert es)'},
    '{shown} of {total}': {
        'en': '{shown} of {total}',
        'de': '{shown} von {total}'},
    'Add folder': {
        'en': 'Add folder',
        'de': 'Ordner hinzufügen'},
    'Only while the session runs.': {
        'en': 'Only while the session runs.',
        'de': 'Nur solange die Sitzung läuft.'},
    'Add to a running session…': {
        'en': 'Add to a running session…',
        'de': 'Zu einer laufenden Sitzung hinzufügen…'},
    'Add to a running session': {
        'en': 'Add to a running session',
        'de': 'Zu einer laufenden Sitzung hinzufügen'},
    'Mount it into a session that runs: as a workspace, until the session ends (asked first)': {
        'en': 'Mount it into a session that runs: as a workspace, until the session ends (asked first)',
        'de': 'In eine laufende Sitzung einhängen: als Arbeitsordner, bis die Sitzung endet (vorher gefragt)'},
    'Choose one folder or file (or none: the folder shown)': {
        'en': 'Choose one folder or file (or none: the folder shown)',
        'de': 'Einen Ordner oder eine Datei wählen (oder keinen: den gezeigten Ordner)'},
    'Which session gets {path}?': {
        'en': 'Which session gets {path}?',
        'de': 'Welche Sitzung bekommt {path}?'},
    'Adding {name}…': {
        'en': 'Adding {name}…',
        'de': '{name} wird hinzugefügt…'},
    '{name} is already being added.': {
        'en': '{name} is already being added.',
        'de': '{name} wird bereits hinzugefügt.'},
    '{name} added: it is in the list above; use it with --mcp {local}.': {
        'en': '{name} added: it is in the list above; use it with --mcp {local}.',
        'de': '{name} hinzugefügt: Er steht in der Liste oben; nutzen Sie ihn mit --mcp {local}.'},
    '{name} was not added.': {
        'en': '{name} was not added.',
        'de': '{name} wurde nicht hinzugefügt.'},
    '{name} was not added': {
        'en': '{name} was not added',
        'de': '{name} wurde nicht hinzugefügt'},
    '{name} was not added: its catalog is not signed by a trusted key (Add… with --unsigned takes it anyway).': {
        'en': '{name} was not added: its catalog is not signed by a trusted key (Add… with --unsigned takes it anyway).',
        'de': '{name} wurde nicht hinzugefügt: Sein Katalog ist nicht mit einem vertrauenswürdigen Schlüssel signiert (Hinzufügen… mit --unsigned nimmt ihn trotzdem).'},
    'own (mcp.json)': {
        'en': 'own (mcp.json)',
        'de': 'eigener (mcp.json)'},
    'team': {
        'en': 'team',
        'de': 'Team'},
    'unknown (added before 0.1.78)': {
        'en': 'unknown (added before 0.1.78)',
        'de': 'unbekannt (vor 0.1.78 hinzugefügt)'},
    # == the Board's context menu (a right click on the canvas; board_view.py) ==
    'Add a part here': {
        'en': 'Add a part here',
        'de': 'Teil hier hinzufügen'},
    'Select all': {
        'en': 'Select all',
        'de': 'Alles auswählen'},
    'Zoom 100 %': {
        'en': 'Zoom 100 %',
        'de': 'Zoom 100 %'},
    # == the Board's panels: the inspector can be moved, undocked, folded to a strip; the findings on request ==
    'Board: properties': {
        'en': 'Board: properties',
        'de': 'Board: Eigenschaften'},
    'Board: security score and findings': {
        'en': 'Board: security score and findings',
        'de': 'Board: Sicherheitswert und Befunde'},
    'Security score and findings': {
        'en': 'Security score and findings',
        'de': 'Sicherheitswert und Befunde'},
    'Show or hide the security score and the findings': {
        'en': 'Show or hide the security score and the findings',
        'de': 'Sicherheitswert und Befunde zeigen oder ausblenden'},
    # the title bar of a panel that folds (dock_fold.py)
    'Expand the panel': {
        'en': 'Expand the panel',
        'de': 'Bereich ausklappen'},
    "Collapse the panel (a strip at the window's edge)": {
        'en': "Collapse the panel (a strip at the window's edge)",
        'de': 'Bereich einklappen (ein Streifen am Rand des Fensters)'},
    'Dock the panel again (or drag its title to an edge of the window)': {
        'en': 'Dock the panel again (or drag its title to an edge of the window)',
        'de': 'Bereich wieder andocken (oder ziehen Sie seinen Titel an einen Rand des Fensters)'},
    'Undock the panel as a window of its own (or drag its title out of the window)': {
        'en': 'Undock the panel as a window of its own (or drag its title out of the window)',
        'de': 'Bereich als eigenes Fenster abdocken (oder ziehen Sie seinen Titel aus dem Fenster)'},
    'Close the panel (View › Panels brings it back)': {
        'en': 'Close the panel (View › Panels brings it back)',
        'de': 'Bereich schließen (Ansicht › Bereiche holt ihn zurück)'},
    # == Back and Forward (the mouse's side buttons, Alt+Left/Alt+Right, Go menu), Copy in every list, several rows
    # chosen at once (Ctrl, Shift) and what acts on all of them ==
    'Forward': {
        'en': 'Forward',
        'de': 'Vorwärts'},
    "{what} ({keys}, or the mouse's side button)": {
        'en': "{what} ({keys}, or the mouse's side button)",
        'de': '{what} ({keys} oder die Seitentaste der Maus)'},
    'Copy cell': {
        'en': 'Copy cell',
        'de': 'Zelle kopieren'},
    '{count} rows are selected: Stop, Pause, Resume and Delete act on each of them; the other buttons on one row.': {
        'en': '{count} rows are selected: Stop, Pause, Resume and Delete act on each of them; the other buttons on one row.',
        'de': '{count} Zeilen sind ausgewählt: Stoppen, Pausieren, Fortsetzen und Löschen wirken auf jede davon, die übrigen Schaltflächen auf eine Zeile.'},
    'It has not registered with sandbox-ai (yet).': {
        'en': 'It has not registered with sandbox-ai (yet).',
        'de': 'Er hat sich (noch) nicht bei sandbox-ai registriert.'},
    '{name} on {host}': {
        'en': '{name} on {host}',
        'de': '{name} auf {host}'},
    'This sandbox-ai cannot stop it from outside: end it in its terminal.': {
        'en': 'This sandbox-ai cannot stop it from outside: end it in its terminal.',
        'de': 'Dieses sandbox-ai kann ihn nicht von außen stoppen: Beenden Sie ihn in seinem Terminal.'},
    'An MCP server only stops.': {
        'en': 'An MCP server only stops.',
        'de': 'Ein MCP-Server wird nur gestoppt.'},
    "Stop these {count} starts? Their agents end; what they did not save is lost (a session's HOME is kept).": {
        'en': "Stop these {count} starts? Their agents end; what they did not save is lost (a session's HOME is kept).",
        'de': 'Diese {count} Starts stoppen? Ihre Agenten enden; was sie nicht gespeichert haben, geht verloren (das HOME einer Sitzung bleibt).'},
    'Pause these {count} starts?': {
        'en': 'Pause these {count} starts?',
        'de': 'Diese {count} Starts pausieren?'},
    'Resume these {count} starts?': {
        'en': 'Resume these {count} starts?',
        'de': 'Diese {count} Starts fortsetzen?'},
    'Delete these {count} sessions and their HOME? This cannot be undone.': {
        'en': 'Delete these {count} sessions and their HOME? This cannot be undone.',
        'de': 'Diese {count} Sitzungen und ihr HOME löschen? Das lässt sich nicht rückgängig machen.'},
    'None of the selected can: {why}': {
        'en': 'None of the selected can: {why}',
        'de': 'Keine der ausgewählten kann das: {why}'},
    '{action}: {count} of the {total} selected': {
        'en': '{action}: {count} of the {total} selected',
        'de': '{action}: {count} der {total} ausgewählten'},
    'Left out:': {
        'en': 'Left out:',
        'de': 'Ausgelassen:'},
    'Stopped: resume it alone (its HOME is reviewed first).': {
        'en': 'Stopped: resume it alone (its HOME is reviewed first).',
        'de': 'Gestoppt: Setzen Sie ihn einzeln fort (sein HOME wird zuerst geprüft).'},
    '{failed} of {count} failed:': {
        'en': '{failed} of {count} failed:',
        'de': '{failed} von {count} fehlgeschlagen:'},
    'not done': {
        'en': 'not done',
        'de': 'nicht ausgeführt'},
    'Remove these {count} secrets? Every start, VPN profile and Git login that names one goes without it.': {
        'en': 'Remove these {count} secrets? Every start, VPN profile and Git login that names one goes without it.',
        'de': 'Diese {count} Geheimnisse entfernen? Jeder Start, jedes VPN-Profil und jeder Git-Login, der eines davon nennt, bekommt es dann nicht mehr.'},
    'Removed {count} of {total}.': {
        'en': 'Removed {count} of {total}.',
        'de': '{count} von {total} entfernt.'},
    'Remove these {count} logins? Their secrets stay.': {
        'en': 'Remove these {count} logins? Their secrets stay.',
        'de': 'Diese {count} Logins entfernen? Ihre Geheimnisse bleiben.'},
    'Acts on one host: {count} are selected.': {
        'en': 'Acts on one host: {count} are selected.',
        'de': 'Wirkt auf einen Host: {count} sind ausgewählt.'},
    'Remove these {count} hosts from the list of hosts? Their sandbox-ai and their starts stay there; this app and sandbox-ai web no longer reach them (their approvals are no longer answered from here).': {
        'en': 'Remove these {count} hosts from the list of hosts? Their sandbox-ai and their starts stay there; this app and sandbox-ai web no longer reach them (their approvals are no longer answered from here).',
        'de': 'Diese {count} Hosts aus der Liste der Hosts entfernen? Ihr sandbox-ai und ihre Starts bleiben dort; diese App und sandbox-ai web erreichen sie nicht mehr (ihre Freigaben werden von hier nicht mehr beantwortet).'},
    'Acts on one row: {count} are selected.': {
        'en': 'Acts on one row: {count} are selected.',
        'de': 'Wirkt auf eine Zeile: {count} sind ausgewählt.'},
    'Remove these {count} identities? Their secrets stay in sandbox-ai secrets.': {
        'en': 'Remove these {count} identities? Their secrets stay in sandbox-ai secrets.',
        'de': 'Diese {count} Identitäten entfernen? Ihre Geheimnisse bleiben in sandbox-ai secrets.'},
    'Delete these {count} kits with everything in them? Projects that use one can no longer start until you remove its --kit.': {
        'en': 'Delete these {count} kits with everything in them? Projects that use one can no longer start until you remove its --kit.',
        'de': 'Diese {count} Kits mit allem darin löschen? Projekte, die eines davon nutzen, starten erst wieder, wenn sein --kit entfernt ist.'},
    'Deleting {count} kits…': {
        'en': 'Deleting {count} kits…',
        'de': '{count} Kits werden gelöscht…'},
    "Left out (sandbox-ai's own kits are read-only): {names}": {
        'en': "Left out (sandbox-ai's own kits are read-only): {names}",
        'de': 'Ausgelassen (die eigenen Kits von sandbox-ai sind schreibgeschützt): {names}'},
    'Forget these {count} LLM servers on {host}? Starts with --llm and one of them cannot start until it is added again.': {
        'en': 'Forget these {count} LLM servers on {host}? Starts with --llm and one of them cannot start until it is added again.',
        'de': 'Diese {count} LLM-Server auf {host} vergessen? Starts mit --llm und einem davon können nicht starten, bis er wieder hinzugefügt ist.'},
    'Their records are damaged: only Delete… is left.': {
        'en': 'Their records are damaged: only Delete… is left.',
        'de': 'Ihre Einträge sind beschädigt: Nur Löschen… bleibt.'},
    'Stop every member of these {count} teams on {host} and their task boards? What runs in them ends now.': {
        'en': 'Stop every member of these {count} teams on {host} and their task boards? What runs in them ends now.',
        'de': 'Jedes Mitglied dieser {count} Teams auf {host} und ihre Aufgaben-Boards stoppen? Was in ihnen läuft, endet jetzt.'},
    'Delete these {count} teams on {host}? Their members are stopped, then their HOMEs and task boards are removed for good; the workspaces stay.': {
        'en': 'Delete these {count} teams on {host}? Their members are stopped, then their HOMEs and task boards are removed for good; the workspaces stay.',
        'de': 'Diese {count} Teams auf {host} löschen? Ihre Mitglieder werden gestoppt, dann werden ihre HOMEs und die Aufgaben-Boards endgültig entfernt; die Arbeitsordner bleiben.'},
    '{done} of {total} done.': {
        'en': '{done} of {total} done.',
        'de': '{done} von {total} erledigt.'},
    'Remove these {count} VPN profiles?': {
        'en': 'Remove these {count} VPN profiles?',
        'de': 'Diese {count} VPN-Profile entfernen?'},
    'Delete these {count} variants? Their images stay; projects that start one with --image-variant stop working.': {
        'en': 'Delete these {count} variants? Their images stay; projects that start one with --image-variant stop working.',
        'de': 'Diese {count} Varianten löschen? Ihre Images bleiben; Projekte, die eine davon mit --image-variant starten, funktionieren dann nicht mehr.'},
    'Delete these {count} variants and their images? Projects that start one with --image-variant stop working.': {
        'en': 'Delete these {count} variants and their images? Projects that start one with --image-variant stop working.',
        'de': 'Diese {count} Varianten und ihre Images löschen? Projekte, die eine davon mit --image-variant starten, funktionieren dann nicht mehr.'},
    "Forget these {count} entries? Their projects' next sandboxes ask again. Sandboxes running now keep what they already allowed until they end (take it back there with Sessions › Revoke…, sandbox-ai net revoke).": {
        'en': "Forget these {count} entries? Their projects' next sandboxes ask again. Sandboxes running now keep what they already allowed until they end (take it back there with Sessions › Revoke…, sandbox-ai net revoke).",
        'de': 'Diese {count} Einträge vergessen? Die nächsten Sandboxen ihrer Projekte fragen wieder. Laufende Sandboxen behalten, was sie schon erlaubt bekommen haben, bis sie enden (dort zurücknehmen mit Sitzungen › Zurücknehmen…, sandbox-ai net revoke).'},
    'Forgotten: {count} of {total}.': {
        'en': 'Forgotten: {count} of {total}.',
        'de': 'Vergessen: {count} von {total}.'},
    'Stop these {count} MCP servers? Agents that use one lose it until it is started again.': {
        'en': 'Stop these {count} MCP servers? Agents that use one lose it until it is started again.',
        'de': 'Diese {count} MCP-Server stoppen? Agenten, die einen davon nutzen, verlieren ihn, bis er wieder gestartet ist.'},
    # (end of the section)
    # == the Board's Cut, Copy and Paste (a part's context menu, Ctrl+X/C/V) ==
    'Properties': {
        'en': 'Properties',
        'de': 'Eigenschaften'},
    'Cut': {
        'en': 'Cut',
        'de': 'Ausschneiden'},
    'Copy': {
        'en': 'Copy',
        'de': 'Kopieren'},
    'Paste': {
        'en': 'Paste',
        'de': 'Einfügen'},
    'The agent, the proxy and the network are always on the board': {
        'en': 'The agent, the proxy and the network are always on the board',
        'de': 'Agent, Proxy und Netzwerk sind immer auf dem Board'},
    'Not pasted: a board has only one of each of these parts, and this one has it already: {parts}.': {
        'en': 'Not pasted: a board has only one of each of these parts, and this one has it already: {parts}.',
        'de': 'Nicht eingefügt: Ein Board hat jedes dieser Teile nur einmal, und dieses hat es schon: {parts}.'},
    # == ruleset files (--rules): placeholder, example, New from example…, Check (rules_tools.py) ==
    '~/.config/sandbox-ai/github.json — JSON: allow, ask or deny per HTTP request and MCP tool call': {
        'en': '~/.config/sandbox-ai/github.json — JSON: allow, ask or deny per HTTP request and MCP tool call',
        'de': '~/.config/sandbox-ai/github.json — JSON: erlauben, fragen oder verweigern je HTTP-Anfrage und MCP-Werkzeugaufruf'},
    'New from example…': {
        'en': 'New from example…',
        'de': 'Neu aus Beispiel…'},
    'Write a starter ruleset (GitHub without gists and issue writes) to a file outside every workspace and add it': {
        'en': 'Write a starter ruleset (GitHub without gists and issue writes) to a file outside every workspace and add it',
        'de': 'Ein Start-Regelwerk (GitHub ohne Gists und ohne Schreiben in Issues) in eine Datei außerhalb jedes Arbeitsordners schreiben und hinzufügen'},
    'Written: {path}. Change it to your needs; Check reads it.': {
        'en': 'Written: {path}. Change it to your needs; Check reads it.',
        'de': 'Geschrieben: {path}. Passen Sie es an Ihre Bedürfnisse an; Prüfen liest es.'},
    'The launcher reads the rulesets…': {
        'en': 'The launcher reads the rulesets…',
        'de': 'Der Launcher liest die Regelwerke…'},
    'One ruleset file per line, outside every workspace. A ruleset allows, asks or denies each HTTP request and MCP tool call; the strictest decision of all rulesets wins. For example, GitHub without gists and issue writes, a release asked first:': {
        'en': 'One ruleset file per line, outside every workspace. A ruleset allows, asks or denies each HTTP request and MCP tool call; the strictest decision of all rulesets wins. For example, GitHub without gists and issue writes, a release asked first:',
        'de': 'Eine Regelwerk-Datei pro Zeile, außerhalb jedes Arbeitsordners. Ein Regelwerk erlaubt, fragt oder verweigert jede HTTP-Anfrage und jeden MCP-Werkzeugaufruf; die strengste Entscheidung aller Regelwerke gilt. Zum Beispiel GitHub ohne Gists und ohne Schreiben in Issues, ein Release wird zuerst gefragt:'},
    'The start is on another host: write the ruleset there, then name its file here.': {
        'en': 'The start is on another host: write the ruleset there, then name its file here.',
        'de': 'Der Start ist auf einem anderen Host: Schreiben Sie das Regelwerk dort und nennen Sie seine Datei hier.'},
    'New ruleset from the example': {
        'en': 'New ruleset from the example',
        'de': 'Neues Regelwerk aus dem Beispiel'},
    'New from example': {
        'en': 'New from example',
        'de': 'Neu aus Beispiel'},
    '{path} lies inside the workspace {workspace}: the agent could change its own rules there, so the launcher refuses it. Choose a place outside every workspace, such as ~/.config/sandbox-ai/.': {
        'en': '{path} lies inside the workspace {workspace}: the agent could change its own rules there, so the launcher refuses it. Choose a place outside every workspace, such as ~/.config/sandbox-ai/.',
        'de': '{path} liegt im Arbeitsordner {workspace}: Der Agent könnte dort seine eigenen Regeln ändern, deshalb lehnt der Launcher es ab. Wählen Sie einen Ort außerhalb jedes Arbeitsordners, etwa ~/.config/sandbox-ai/.'},
    'Add a ruleset file first (or New from example…).': {
        'en': 'Add a ruleset file first (or New from example…).',
        'de': 'Fügen Sie zuerst eine Regelwerk-Datei hinzu (oder Neu aus Beispiel…).'},
    'The start is on another host: its launcher checks the files at the start.': {
        'en': 'The start is on another host: its launcher checks the files at the start.',
        'de': 'Der Start ist auf einem anderen Host: Sein Launcher prüft die Dateien beim Start.'},
    '{name}: {http} HTTP and {mcp} MCP rules': {
        'en': '{name}: {http} HTTP and {mcp} MCP rules',
        'de': '{name}: {http} HTTP- und {mcp} MCP-Regeln'},
    'Not checked: {error}': {
        'en': 'Not checked: {error}',
        'de': 'Nicht geprüft: {error}'},
    'The launcher reads them:': {
        'en': 'The launcher reads them:',
        'de': 'Der Launcher liest sie:'},
    '(no rules of their own)': {
        'en': '(no rules of their own)',
        'de': '(keine eigenen Regeln)'},
    'Reading what runs on this account…': {
        'en': 'Reading what runs on this account…',
        'de': 'Es wird gelesen, was in diesem Konto läuft…'},
    'Stopping the work that runs, then quitting…': {
        'en': 'Stopping the work that runs, then quitting…',
        'de': 'Die laufende Arbeit wird beendet, dann endet die App…'},
    "Compare the certificate's fingerprint (Show fingerprint) with what the browser shows.": {
        'en': "Compare the certificate's fingerprint (Show fingerprint) with what the browser shows.",
        'de': 'Vergleichen Sie den Fingerabdruck des Zertifikats (Fingerabdruck zeigen) mit dem, was der Browser zeigt.'},
    'Open in the browser': {
        'en': 'Open in the browser',
        'de': 'Im Browser öffnen'},
    'Open the web interface in your browser': {
        'en': 'Open the web interface in your browser',
        'de': 'Die Weboberfläche in Ihrem Browser öffnen'},
    'web tunnel': {
        'en': 'web tunnel',
        'de': 'Web-Tunnel'},
    'Open {url} in a browser, as long as the terminal tab "web serve" runs.': {
        'en': 'Open {url} in a browser, as long as the terminal tab "web serve" runs.',
        'de': 'Öffnen Sie {url} in einem Browser, solange der Terminal-Tab „web serve“ läuft.'},
    'It listens on {listen} of {host}: open {url} from a machine that reaches that address, as long as the terminal tab "web serve" runs.': {
        'en': 'It listens on {listen} of {host}: open {url} from a machine that reaches that address, as long as the terminal tab "web serve" runs.',
        'de': 'Er lauscht auf {listen} von {host}: Öffnen Sie {url} von einem Rechner aus, der diese Adresse erreicht, solange der Terminal-Tab „web serve“ läuft.'},
    'It listens on {listen} of {host}: only {host} itself reaches it. Forward it with: ssh -N -L 127.0.0.1:8443:{listen} {host} - then open https://127.0.0.1:8443/. (No tunnel from here: {error})': {
        'en': 'It listens on {listen} of {host}: only {host} itself reaches it. Forward it with: ssh -N -L 127.0.0.1:8443:{listen} {host} - then open https://127.0.0.1:8443/. (No tunnel from here: {error})',
        'de': 'Er lauscht auf {listen} von {host}: Nur {host} selbst erreicht ihn. Leiten Sie ihn weiter mit: ssh -N -L 127.0.0.1:8443:{listen} {host} - dann öffnen Sie https://127.0.0.1:8443/. (Kein Tunnel von hier: {error})'},
    'It listens on {listen} of {host}, which only {host} itself reaches: the terminal tab "web tunnel" forwards it through SSH. Open {url} on this machine, as long as both tabs ("web serve" and "web tunnel") run.': {
        'en': 'It listens on {listen} of {host}, which only {host} itself reaches: the terminal tab "web tunnel" forwards it through SSH. Open {url} on this machine, as long as both tabs ("web serve" and "web tunnel") run.',
        'de': 'Er lauscht auf {listen} von {host}, was nur {host} selbst erreicht: Der Terminal-Tab „Web-Tunnel“ leitet ihn über SSH weiter. Öffnen Sie {url} auf diesem Rechner, solange beide Tabs („web serve“ und „Web-Tunnel“) laufen.'},
    '1 marketplace on {host}': {
        'en': '1 marketplace on {host}',
        'de': '1 Marktplatz auf {host}'},
    "{marketplaces}, and OpenCode's npm plugins": {
        'en': "{marketplaces}, and OpenCode's npm plugins",
        'de': '{marketplaces}, dazu die npm-Plugins von OpenCode'},
    'Test {url} over plain http, unencrypted, from {host}, and save the server with plain http allowed? The test sends only the key; the starts send the prompts, the answers and the key that way too. Whoever is on the way can read them.': {
        'en': 'Test {url} over plain http, unencrypted, from {host}, and save the server with plain http allowed? The test sends only the key; the starts send the prompts, the answers and the key that way too. Whoever is on the way can read them.',
        'de': '{url} über unverschlüsseltes http von {host} aus testen und den Server mit erlaubtem unverschlüsseltem http speichern? Der Test sendet nur den Schlüssel; die Starts senden auch die Prompts, die Antworten und den Schlüssel so. Wer auf dem Weg mithört, kann sie lesen.'},
    'Its certificate is not signed by the CA named in the field CA.': {
        'en': 'Its certificate is not signed by the CA named in the field CA.',
        'de': 'Sein Zertifikat ist nicht von der im Feld CA genannten CA signiert.'},
    'Its certificate is signed by a CA this host does not know: name that CA (a PEM file) in the field CA.': {
        'en': 'Its certificate is signed by a CA this host does not know: name that CA (a PEM file) in the field CA.',
        'de': 'Sein Zertifikat ist von einer CA signiert, die dieser Host nicht kennt: Nennen Sie diese CA (eine PEM-Datei) im Feld CA.'},
    'The record of team {name} on {host} is damaged. Delete it with every member of its name ({members})? They are stopped, then their HOMEs and the task board are removed for good; the workspace stays.': {
        'en': 'The record of team {name} on {host} is damaged. Delete it with every member of its name ({members})? They are stopped, then their HOMEs and the task board are removed for good; the workspace stays.',
        'de': 'Der Eintrag des Teams {name} auf {host} ist beschädigt. Ihn mit jedem Mitglied seines Namens ({members}) löschen? Sie werden gestoppt, dann werden ihre HOMEs und das Aufgaben-Board endgültig entfernt; der Arbeitsordner bleibt.'},
    'The record of team {name} is damaged: Delete… removes it with every member of its name ({members}).': {
        'en': 'The record of team {name} is damaged: Delete… removes it with every member of its name ({members}).',
        'de': 'Der Eintrag des Teams {name} ist beschädigt: Löschen… entfernt ihn mit jedem Mitglied seines Namens ({members}).'},
    'Its record is damaged: only Delete… is left.': {
        'en': 'Its record is damaged: only Delete… is left.',
        'de': 'Sein Eintrag ist beschädigt: Nur Löschen… bleibt.'},
    'damaged: its record cannot be read': {
        'en': 'damaged: its record cannot be read',
        'de': 'beschädigt: sein Eintrag ist nicht lesbar'},
    'The CA is the path of a PEM file.': {
        'en': 'The CA is the path of a PEM file.',
        'de': 'Die CA ist der Pfad einer PEM-Datei.'},
    "Not an LLM server's name: {name}": {
        'en': "Not an LLM server's name: {name}",
        'de': 'Kein Name eines LLM-Servers: {name}'},
    'This folder has no project configuration: a start here takes only the options you give it. Save as project configuration… on the Board page writes one.': {
        'en': 'This folder has no project configuration: a start here takes only the options you give it. Save as project configuration… on the Board page writes one.',
        'de': 'Dieser Ordner hat keine Projektkonfiguration: Ein Start hier nimmt nur die Optionen, die Sie ihm geben. Als Projektkonfiguration speichern… auf der Seite Board legt eine an.'},
    'You reviewed this file and trusted exactly its content: every start in this folder applies its options. If it changes, it is not used until you trust it again.': {
        'en': 'You reviewed this file and trusted exactly its content: every start in this folder applies its options. If it changes, it is not used until you trust it again.',
        'de': 'Sie haben diese Datei geprüft und genau ihrem Inhalt vertraut: Jeder Start in diesem Ordner wendet ihre Optionen an. Ändert sie sich, wird sie erst wieder verwendet, wenn Sie ihr erneut vertrauen.'},
    'The file changed since you trusted it: the launcher refuses to start here until you review and trust it again (Review and trust… on the Board page).': {
        'en': 'The file changed since you trusted it: the launcher refuses to start here until you review and trust it again (Review and trust… on the Board page).',
        'de': 'Die Datei hat sich geändert, seit Sie ihr vertraut haben: Der Launcher startet hier erst, wenn Sie sie erneut prüfen und ihr vertrauen (Prüfen und vertrauen… auf der Seite Board).'},
    'Nobody has trusted this file yet: the launcher refuses to start here until you review and trust it (Review and trust… on the Board page).': {
        'en': 'Nobody has trusted this file yet: the launcher refuses to start here until you review and trust it (Review and trust… on the Board page).',
        'de': 'Dieser Datei hat noch niemand vertraut: Der Launcher startet hier erst, wenn Sie sie prüfen und ihr vertrauen (Prüfen und vertrauen… auf der Seite Board).'},
    'The file is there but cannot be read: the launcher cannot use it.': {
        'en': 'The file is there but cannot be read: the launcher cannot use it.',
        'de': 'Die Datei ist da, lässt sich aber nicht lesen: Der Launcher kann sie nicht verwenden.'},
    "The launcher applies the project's trusted .sandbox-ai.json: the form shows its options, the command line carries only what you add or change. To drop one of its options, save the form as the project configuration.": {
        'en': "The launcher applies the project's trusted .sandbox-ai.json: the form shows its options, the command line carries only what you add or change. To drop one of its options, save the form as the project configuration.",
        'de': 'Der Launcher wendet die vertraute .sandbox-ai.json des Projekts an: Das Formular zeigt ihre Optionen, die Befehlszeile enthält nur, was Sie hinzufügen oder ändern. Um eine ihrer Optionen wegzulassen, speichern Sie das Formular als Projektkonfiguration.'},
    # == the sampling parameters of an LLM server, the loop guard, the other models (llm_params.py, llm_params_view.py,
    # the LLM servers page's Parameters…, the board's LLM node: --llm-param; the safeguard kind loop) ==
    'LM Studio unloads a JIT-loaded model when it JIT-loads another (Auto-Evict, on by default: Developer > Server Settings). Kept loaded: a start loads its model explicitly, which Auto-Evict leaves alone.': {
        'en': 'LM Studio unloads a JIT-loaded model when it JIT-loads another (Auto-Evict, on by default: Developer > Server Settings). Kept loaded: a start loads its model explicitly, which Auto-Evict leaves alone.',
        'de': 'LM Studio entlädt ein per JIT geladenes Modell, wenn es ein anderes per JIT lädt (Auto-Evict, standardmäßig an: Developer > Server Settings). Geladen halten: Ein Start lädt sein Modell explizit, das lässt Auto-Evict in Ruhe.'},
    'Ollama unloads a model idle for OLLAMA_KEEP_ALIVE (5 minutes) or when more than OLLAMA_MAX_LOADED_MODELS are asked for; its API does not report them: set them on the server (OLLAMA_MAX_LOADED_MODELS=2 or more, OLLAMA_KEEP_ALIVE=-1).': {
        'en': 'Ollama unloads a model idle for OLLAMA_KEEP_ALIVE (5 minutes) or when more than OLLAMA_MAX_LOADED_MODELS are asked for; its API does not report them: set them on the server (OLLAMA_MAX_LOADED_MODELS=2 or more, OLLAMA_KEEP_ALIVE=-1).',
        'de': 'Ollama entlädt ein Modell, das OLLAMA_KEEP_ALIVE lang (5 Minuten) unbenutzt war oder wenn mehr als OLLAMA_MAX_LOADED_MODELS verlangt werden; seine API meldet beides nicht: Setzen Sie sie auf dem Server (OLLAMA_MAX_LOADED_MODELS=2 oder mehr, OLLAMA_KEEP_ALIVE=-1).'},
    'llama.cpp serves one model; in router mode up to --models-max at once (the least recently used is unloaded).': {
        'en': 'llama.cpp serves one model; in router mode up to --models-max at once (the least recently used is unloaded).',
        'de': 'llama.cpp bedient ein Modell; im Router-Modus bis zu --models-max gleichzeitig (das am längsten nicht benutzte wird entladen).'},
    'vLLM serves one model: nothing is unloaded.': {
        'en': 'vLLM serves one model: nothing is unloaded.',
        'de': 'vLLM bedient ein Modell: Nichts wird entladen.'},
    'kept loaded (never unloaded for another model)': {
        'en': 'kept loaded (never unloaded for another model)',
        'de': 'geladen halten (nie für ein anderes Modell entladen)'},
    'the server may unload them (its own loading)': {
        'en': 'the server may unload them (its own loading)',
        'de': 'der Server darf sie entladen (sein eigenes Laden)'},
    'not a list of parameters': {
        'en': 'not a list of parameters',
        'de': 'keine Liste von Parametern'},
    'true or false': {
        'en': 'true or false',
        'de': 'true oder false'},
    'from {low} to {high}': {
        'en': 'from {low} to {high}',
        'de': 'von {low} bis {high}'},
    "not a server's name": {
        'en': "not a server's name",
        'de': 'kein Name eines Servers'},
    'not a model name': {
        'en': 'not a model name',
        'de': 'kein Modellname'},
    "not a parameter's name": {
        'en': "not a parameter's name",
        'de': 'kein Name eines Parameters'},
    'never or allow': {
        'en': 'never or allow',
        'de': 'never oder allow'},
    'a whole number': {
        'en': 'a whole number',
        'de': 'eine ganze Zahl'},
    'a number': {
        'en': 'a number',
        'de': 'eine Zahl'},
    'not a parameter sandbox-ai knows': {
        'en': 'not a parameter sandbox-ai knows',
        'de': 'kein Parameter, den sandbox-ai kennt'},
    "Empty every field: nothing set, the agent's and the server's own values hold": {
        'en': "Empty every field: nothing set, the agent's and the server's own values hold",
        'de': 'Alle Felder leeren: Nichts gesetzt, die eigenen Werte des Agenten und des Servers gelten'},
    'every model': {
        'en': 'every model',
        'de': 'jedes Modell'},
    "Whose parameters: every model's, or one model's (they override every model's)": {
        'en': "Whose parameters: every model's, or one model's (they override every model's)",
        'de': 'Wessen Parameter: die jedes Modells oder die eines Modells (sie gehen denen jedes Modells vor)'},
    'Context window': {
        'en': 'Context window',
        'de': 'Kontextfenster'},
    'Loop guard': {
        'en': 'Loop guard',
        'de': 'Schleifenschutz'},
    'Other models': {
        'en': 'Other models',
        'de': 'Andere Modelle'},
    'not set': {
        'en': 'not set',
        'de': 'nicht gesetzt'},
    '{tokens} tokens, as the server reports it': {
        'en': '{tokens} tokens, as the server reports it',
        'de': '{tokens} Tokens, wie der Server es meldet'},
    'as the server reports it per model (num_ctx sets it)': {
        'en': 'as the server reports it per model (num_ctx sets it)',
        'de': 'wie der Server es je Modell meldet (num_ctx setzt es)'},
    'Force': {
        'en': 'Force',
        'de': 'Erzwingen'},
    "In place of the agent's own value too (without: set only where the agent's request has none)": {
        'en': "In place of the agent's own value too (without: set only where the agent's request has none)",
        'de': 'Auch statt des eigenen Werts des Agenten (ohne: nur gesetzt, wo die Anfrage des Agenten keinen hat)'},
    "Never sent: the agents' configuration gets it (the context window).": {
        'en': "Never sent: the agents' configuration gets it (the context window).",
        'de': 'Nie gesendet: Die Konfiguration der Agenten bekommt ihn (das Kontextfenster).'},
    "A ceiling: the agent's own lower value stays.": {
        'en': "A ceiling: the agent's own lower value stays.",
        'de': 'Eine Obergrenze: Ein niedrigerer Wert des Agenten bleibt.'},
    'Parameters': {
        'en': 'Parameters',
        'de': 'Parameter'},
    'Saving the parameters of {name}…': {
        'en': 'Saving the parameters of {name}…',
        'de': 'Die Parameter von {name} werden gespeichert…'},
    'The parameters of {name} are saved.': {
        'en': 'The parameters of {name} are saved.',
        'de': 'Die Parameter von {name} sind gespeichert.'},
    'The sandbox-ai of {host} has no model parameters yet (sandbox-ai llm params): update it there.': {
        'en': 'The sandbox-ai of {host} has no model parameters yet (sandbox-ai llm params): update it there.',
        'de': 'Das sandbox-ai von {host} kennt noch keine Modellparameter (sandbox-ai llm params): Aktualisieren Sie es dort.'},
    'Could not read the parameters: {error}': {
        'en': 'Could not read the parameters: {error}',
        'de': 'Die Parameter konnten nicht gelesen werden: {error}'},
    'sandbox-ai llm set refused it: {error}': {
        'en': 'sandbox-ai llm set refused it: {error}',
        'de': 'sandbox-ai llm set hat es abgelehnt: {error}'},
    'Model parameter {name}: {why}': {
        'en': 'Model parameter {name}: {why}',
        'de': 'Modellparameter {name}: {why}'},
    "This sandbox-ai has no --llm-param: the server's own parameters hold.": {
        'en': "This sandbox-ai has no --llm-param: the server's own parameters hold.",
        'de': 'Dieses sandbox-ai kennt kein --llm-param: Die eigenen Parameter des Servers gelten.'},
    "This board's model parameters (--llm-param): in place of the agent's and the server's own for these starts; empty: the server's (its Advanced settings… on the LLM servers page).": {
        'en': "This board's model parameters (--llm-param): in place of the agent's and the server's own for these starts; empty: the server's (its Advanced settings… on the LLM servers page).",
        'de': 'Die Modellparameter dieses Boards (--llm-param): statt der eigenen des Agenten und des Servers für diese Starts; leer: die des Servers (Erweiterte Einstellungen… auf der Seite LLM-Server).'},
    'Model parameters for this board': {
        'en': 'Model parameters for this board',
        'de': 'Modellparameter für dieses Board'},
    "This sandbox-ai has no model parameters (sandbox-ai llm params): the server's own hold.": {
        'en': "This sandbox-ai has no model parameters (sandbox-ai llm params): the server's own hold.",
        'de': 'Dieses sandbox-ai kennt keine Modellparameter (sandbox-ai llm params): Die eigenen des Servers gelten.'},
    "This board's loop guard (--llm-param loop_guard.LAYER=VALUE); empty: the server's": {
        'en': "This board's loop guard (--llm-param loop_guard.LAYER=VALUE); empty: the server's",
        'de': 'Der Schleifenschutz dieses Boards (--llm-param loop_guard.LAYER=VALUE); leer: der des Servers'},
    'Loop guard for this board': {
        'en': 'Loop guard for this board',
        'de': 'Schleifenschutz für dieses Board'},
    'The whole loop guard: off switches every layer off': {
        'en': 'The whole loop guard: off switches every layer off',
        'de': 'Der ganze Schleifenschutz: off schaltet jede Ebene ab'},
    "OpenCode: the most steps of its agents before it asks for a text answer (0: OpenCode's own)": {
        'en': "OpenCode: the most steps of its agents before it asks for a text answer (0: OpenCode's own)",
        'de': 'OpenCode: die meisten Schritte seiner Agenten, bevor es eine Textantwort verlangt (0: das eigene Limit von OpenCode)'},
    'OpenCode: automatic compaction, old tool output pruned, long tool output cut': {
        'en': 'OpenCode: automatic compaction, old tool output pruned, long tool output cut',
        'de': 'OpenCode: automatische Compaction, alte Werkzeugausgaben entfernt, lange Werkzeugausgaben gekürzt'},
    'OpenCode: rules against loops as an instruction file of its own (your AGENTS.md stays)': {
        'en': 'OpenCode: rules against loops as an instruction file of its own (your AGENTS.md stays)',
        'de': 'OpenCode: Regeln gegen Schleifen als eigene Instruktionsdatei (Ihre AGENTS.md bleibt)'},
    "The model family's recommended sampling as the lowest default (Qwen3, QwQ, DeepSeek-R1, gpt-oss)": {
        'en': "The model family's recommended sampling as the lowest default (Qwen3, QwQ, DeepSeek-R1, gpt-oss)",
        'de': 'Das empfohlene Sampling der Modellfamilie als unterster Standard (Qwen3, QwQ, DeepSeek-R1, gpt-oss)'},
    'Warn when the agents are told a larger context window than the server loaded': {
        'en': 'Warn when the agents are told a larger context window than the server loaded',
        'de': 'Warnen, wenn den Agenten ein größeres Kontextfenster genannt wird, als der Server geladen hat'},
    'The same tool call with the same result this many times: a note tells the model so (0: off)': {
        'en': 'The same tool call with the same result this many times: a note tells the model so (0: off)',
        'de': 'So oft derselbe Werkzeugaufruf mit demselben Ergebnis: Ein Hinweis sagt es dem Modell (0: aus)'},
    'The same tool call this many times: tool use is paused for that answer (0: off)': {
        'en': 'The same tool call this many times: tool use is paused for that answer (0: off)',
        'de': 'So oft derselbe Werkzeugaufruf: Die Werkzeugnutzung wird für diese Antwort pausiert (0: aus)'},
    'The same tool failed this many times in a row (guessed arguments): a note tells the model to change its approach (0: off)': {
        'en': 'The same tool failed this many times in a row (guessed arguments): a note tells the model to change its approach (0: off)',
        'de': 'Dasselbe Werkzeug so oft hintereinander gescheitert (geratene Argumente): Ein Hinweis sagt dem Modell, anders vorzugehen (0: aus)'},
    'One block of text repeated this many times in a row (4 KiB at least): the answer ends (0: off)': {
        'en': 'One block of text repeated this many times in a row (4 KiB at least): the answer ends (0: off)',
        'de': 'Ein Textblock so oft hintereinander wiederholt (mindestens 4 KiB): Die Antwort endet (0: aus)'},
    "The very same request the server rejected this many times (HTTP 4xx) is not sent again: the agent gets sandbox-ai's error at once (0: off)": {
        'en': "The very same request the server rejected this many times (HTTP 4xx) is not sent again: the agent gets sandbox-ai's error at once (0: off)",
        'de': 'Dieselbe Anfrage, die der Server so oft abgelehnt hat (HTTP 4xx), wird nicht mehr gesendet: Der Agent bekommt sofort den Fehler von sandbox-ai (0: aus)'},
    'Unattended runs: tool use paused after this many model requests in one turn (0: off)': {
        'en': 'Unattended runs: tool use paused after this many model requests in one turn (0: off)',
        'de': 'Unbeaufsichtigte Läufe: Werkzeugnutzung pausiert nach so vielen Modellanfragen in einer Runde (0: aus)'},
    'Unattended runs: tool use paused after this many minutes in one turn (0: off)': {
        'en': 'Unattended runs: tool use paused after this many minutes in one turn (0: off)',
        'de': 'Unbeaufsichtigte Läufe: Werkzeugnutzung pausiert nach so vielen Minuten in einer Runde (0: aus)'},
    '0 (off) or {low}-{high}': {
        'en': '0 (off) or {low}-{high}',
        'de': '0 (aus) oder {low}-{high}'},
    'not a layer of the loop guard': {
        'en': 'not a layer of the loop guard',
        'de': 'keine Ebene des Schleifenschutzes'},
    'on or off': {
        'en': 'on or off',
        'de': 'on oder off'},
    'Empty every layer: the values they inherit hold': {
        'en': 'Empty every layer: the values they inherit hold',
        'de': 'Alle Ebenen leeren: Die geerbten Werte gelten'},
    "The server's own layers of the loop guard; empty: from your defaults (Settings) or sandbox-ai's": {
        'en': "The server's own layers of the loop guard; empty: from your defaults (Settings) or sandbox-ai's",
        'de': 'Die eigenen Ebenen des Schleifenschutzes dieses Servers; leer: aus Ihren Standards (Einstellungen) oder denen von sandbox-ai'},
    'resource warning': {
        'en': 'resource warning',
        'de': 'Ressourcen-Warnung'},
    '{count} resource warnings ({target}) in the last minute': {
        'en': '{count} resource warnings ({target}) in the last minute',
        'de': '{count} Ressourcen-Warnungen ({target}) in der letzten Minute'},
    'package guard': {
        'en': 'package guard',
        'de': 'Paketwächter'},
    '{count} package guard findings ({target}) in the last minute': {
        'en': '{count} package guard findings ({target}) in the last minute',
        'de': '{count} Befunde des Paketwächters ({target}) in der letzten Minute'},
    'a secret on its way to another host': {
        'en': 'a secret on its way to another host',
        'de': 'ein Geheimnis auf dem Weg zu einem anderen Host'},
    "a secret entered the model's context": {
        'en': "a secret entered the model's context",
        'de': 'ein Geheimnis ist in den Kontext des Modells gelangt'},
    '{count} requests carried a secret to {target} in the last minute': {
        'en': '{count} requests carried a secret to {target} in the last minute',
        'de': '{count} Anfragen trugen in der letzten Minute ein Geheimnis zu {target}'},
    "secrets entered the model's context {count} times in the last minute ({target})": {
        'en': "secrets entered the model's context {count} times in the last minute ({target})",
        'de': 'Geheimnisse sind in der letzten Minute {count}-mal in den Kontext des Modells gelangt ({target})'},
    'loop guard intervened': {
        'en': 'loop guard intervened',
        'de': 'Schleifenschutz hat eingegriffen'},
    '{count} loop guard interventions at {target} in the last minute': {
        'en': '{count} loop guard interventions at {target} in the last minute',
        'de': '{count} Eingriffe des Schleifenschutzes bei {target} in der letzten Minute'},
    'Loop guard for local models': {
        'en': 'Loop guard for local models',
        'de': 'Schleifenschutz für lokale Modelle'},
    "What sandbox-ai does against a model that repeats itself, for every LLM server (--llm): empty layers keep sandbox-ai's own default; a server's own layers (its Advanced settings… on the LLM servers page) and a start's win (loop_guard in {path}).": {
        'en': "What sandbox-ai does against a model that repeats itself, for every LLM server (--llm): empty layers keep sandbox-ai's own default; a server's own layers (its Advanced settings… on the LLM servers page) and a start's win (loop_guard in {path}).",
        'de': 'Was sandbox-ai gegen ein Modell tut, das sich wiederholt, für jeden LLM-Server (--llm): Leere Ebenen behalten den Standard von sandbox-ai; die eigenen Ebenen eines Servers (Erweiterte Einstellungen… auf der Seite LLM-Server) und die eines Starts gehen vor (loop_guard in {path}).'},
    'This sandbox-ai has no loop guard layers yet: update it.': {
        'en': 'This sandbox-ai has no loop guard layers yet: update it.',
        'de': 'Dieses sandbox-ai kennt noch keine Ebenen des Schleifenschutzes: Aktualisieren Sie es.'},
    # == the add-a-server dialog's search (wizard.py ServerDialog: sandbox-ai llm detect) ==
    'Addresses to look at': {
        'en': 'Addresses to look at',
        'de': 'Adressen, an denen gesucht wird'},
    "Comma-separated IP addresses (this machine's loopback, LAN addresses): one read-only request for the model list per usual port (Ollama 11434, LM Studio 1234, llama.cpp 8080, vLLM 8000), short timeouts; no range is scanned": {
        'en': "Comma-separated IP addresses (this machine's loopback, LAN addresses): one read-only request for the model list per usual port (Ollama 11434, LM Studio 1234, llama.cpp 8080, vLLM 8000), short timeouts; no range is scanned",
        'de': 'Kommagetrennte IP-Adressen (das Loopback dieses Rechners, LAN-Adressen): je üblichem Port eine lesende Anfrage nach der Modellliste (Ollama 11434, LM Studio 1234, llama.cpp 8080, vLLM 8000), kurze Timeouts; kein Bereich wird abgesucht'},
    'Find servers': {
        'en': 'Find servers',
        'de': 'Server suchen'},
    'Look for LLM servers at these addresses (sandbox-ai llm detect)': {
        'en': 'Look for LLM servers at these addresses (sandbox-ai llm detect)',
        'de': 'An diesen Adressen nach LLM-Servern suchen (sandbox-ai llm detect)'},
    'Servers found': {
        'en': 'Servers found',
        'de': 'Gefundene Server'},
    'Addresses to search': {
        'en': 'Addresses to search',
        'de': 'Zu durchsuchende Adressen'},
    'Found': {
        'en': 'Found',
        'de': 'Gefunden'},
    'No LLM server answered there: give its kind and URL.': {
        'en': 'No LLM server answered there: give its kind and URL.',
        'de': 'Dort hat kein LLM-Server geantwortet: Geben Sie seine Art und URL an.'},
    '{kind} at {url}, {count} models': {
        'en': '{kind} at {url}, {count} models',
        'de': '{kind} unter {url}, {count} Modelle'},
}
