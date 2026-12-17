"""English and German texts of the app, part 5 of 13 (i18n.TEXTS: every entry has both). the terminal tabs: copy, paste, links, OSC 52, the login browser (terminal_tools...

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == the terminal tabs: copy, paste, links, OSC 52, the login browser (terminal_tools, login_browser) ==
    "Chromium checked the server's certificate; a certificate error is always refused": {
        'en': "Chromium checked the server's certificate; a certificate error is always refused",
        'de': 'Chromium hat das Zertifikat des Servers geprüft; ein Zertifikatsfehler wird immer abgelehnt'},
    "Forget the login browser's cookies and data": {
        'en': "Forget the login browser's cookies and data",
        'de': 'Login-Browser: Cookies und Daten vergessen'},
    "Open in the app's browser": {
        'en': "Open in the app's browser",
        'de': 'Im Browser der App öffnen'},
    "The page's real address (it cannot be typed into)": {
        'en': "The page's real address (it cannot be typed into)",
        'de': 'Die echte Adresse der Seite (sie lässt sich nicht eintippen)'},
    "The sign-in goes on at {host}, which is not {agent}'s. Open it here for this sign-in?": {
        'en': "The sign-in goes on at {host}, which is not {agent}'s. Open it here for this sign-in?",
        'de': 'Die Anmeldung geht bei {host} weiter, der nicht zu {agent} gehört. Für diese Anmeldung hier öffnen?'},
    "the app's login browser (it hands the result to the terminal)": {
        'en': "the app's login browser (it hands the result to the terminal)",
        'de': 'dem Login-Browser der App (er gibt das Ergebnis an das Terminal)'},
    '(The terminal it was for is closed or has ended: copy it.)': {
        'en': '(The terminal it was for is closed or has ended: copy it.)',
        'de': '(Das Terminal, für das es war, ist geschlossen oder beendet: Kopieren Sie es.)'},
    'A program in a terminal tab may put text on the clipboard (OSC 52)': {
        'en': 'A program in a terminal tab may put text on the clipboard (OSC 52)',
        'de': 'Ein Programm in einem Terminal-Tab darf Text in die Zwischenablage legen (OSC 52)'},
    'Address': {
        'en': 'Address',
        'de': 'Adresse'},
    'Always for this tab': {
        'en': 'Always for this tab',
        'de': 'Immer für diesen Tab'},
    'As one line, without them': {
        'en': 'As one line, without them',
        'de': 'Als eine Zeile, ohne sie'},
    'Ask before pasting several lines where each line break acts as Enter': {
        'en': 'Ask before pasting several lines where each line break acts as Enter',
        'de': 'Vor dem Einfügen mehrerer Zeilen fragen, wo jeder Zeilenumbruch als Enter wirkt'},
    'Clear selection': {
        'en': 'Clear selection',
        'de': 'Markierung aufheben'},
    'Close the sign-in windows first.': {
        'en': 'Close the sign-in windows first.',
        'de': 'Schließen Sie zuerst die Anmeldefenster.'},
    'Copied {count} characters': {
        'en': 'Copied {count} characters',
        'de': '{count} Zeichen kopiert'},
    'Copy link': {
        'en': 'Copy link',
        'de': 'Link kopieren'},
    'Copy text selected in a terminal tab to the clipboard at once': {
        'en': 'Copy text selected in a terminal tab to the clipboard at once',
        'de': 'In einem Terminal-Tab markierten Text sofort in die Zwischenablage kopieren'},
    'Copy the code': {
        'en': 'Copy the code',
        'de': 'Code kopieren'},
    'Copy to the clipboard': {
        'en': 'Copy to the clipboard',
        'de': 'In die Zwischenablage kopieren'},
    'Copy: select with the mouse (double click: a word, triple: a line; Shift - Option on macOS - selects when the program takes the mouse), then Ctrl+Shift+C (Cmd+C), Ctrl+Insert or the right-click menu. Paste: Ctrl+Shift+V (Cmd+V), Shift+Insert or the menu; control characters are always asked about. A link: Ctrl+click (Cmd+click), or Copy link in the menu - also one drawn over several rows. A request to read the clipboard is never answered.': {
        'en': 'Copy: select with the mouse (double click: a word, triple: a line; Shift - Option on macOS - selects when the program takes the mouse), then Ctrl+Shift+C (Cmd+C), Ctrl+Insert or the right-click menu. Paste: Ctrl+Shift+V (Cmd+V), Shift+Insert or the menu; control characters are always asked about. A link: Ctrl+click (Cmd+click), or Copy link in the menu - also one drawn over several rows. A request to read the clipboard is never answered.',
        'de': 'Kopieren: mit der Maus markieren (Doppelklick: ein Wort, Dreifachklick: eine Zeile; Umschalt - Option unter macOS - markiert, wenn das Programm die Maus nimmt), dann Strg+Umschalt+C (Cmd+C), Strg+Einfg oder das Kontextmenü. Einfügen: Strg+Umschalt+V (Cmd+V), Umschalt+Einfg oder das Menü; nach Steuerzeichen wird immer gefragt. Ein Link: Strg+Klick (Cmd+Klick) oder Link kopieren im Menü - auch einer über mehrere Zeilen. Eine Anfrage, die Zwischenablage zu lesen, wird nie beantwortet.'},
    'Enter this one-time code on the page: {code}  (the terminal finishes the login by itself)': {
        'en': 'Enter this one-time code on the page: {code}  (the terminal finishes the login by itself)',
        'de': 'Geben Sie diesen Einmal-Code auf der Seite ein: {code}  (das Terminal beendet die Anmeldung selbst)'},
    'Forget every sign-in the login browser keeps (its cookies, its storage and its cache)?': {
        'en': 'Forget every sign-in the login browser keeps (its cookies, its storage and its cache)?',
        'de': 'Jede Anmeldung vergessen, die der Login-Browser behält (seine Cookies, seinen Speicher und seinen Cache)?'},
    'Go on in your usual browser instead (the app then cannot hand the result to the terminal)': {
        'en': 'Go on in your usual browser instead (the app then cannot hand the result to the terminal)',
        'de': 'Stattdessen im gewohnten Browser weitermachen (die App kann das Ergebnis dann nicht an das Terminal geben)'},
    'Ignore': {
        'en': 'Ignore',
        'de': 'Ignorieren'},
    'It has {count} lines, and the program has not asked for bracketed paste: each line break acts as Enter, a shell runs each line at once.': {
        'en': 'It has {count} lines, and the program has not asked for bracketed paste: each line break acts as Enter, a shell runs each line at once.',
        'de': 'Er hat {count} Zeilen, und das Programm hat kein Bracketed Paste verlangt: Jeder Zeilenumbruch wirkt als Enter, eine Shell führt jede Zeile sofort aus.'},
    'It holds control characters ({names}): an escape sequence could make the program do something other than what you see.': {
        'en': 'It holds control characters ({names}): an escape sequence could make the program do something other than what you see.',
        'de': 'Er enthält Steuerzeichen ({names}): Eine Escape-Sequenz könnte das Programm etwas anderes tun lassen, als Sie sehen.'},
    'Login browser': {
        'en': 'Login browser',
        'de': 'Login-Browser'},
    'Not opened: the certificate of {host} is not valid ({why}).': {
        'en': 'Not opened: the certificate of {host} is not valid ({why}).',
        'de': 'Nicht geöffnet: Das Zertifikat von {host} ist nicht gültig ({why}).'},
    'Not opened: {address} (the login browser opens https pages only).': {
        'en': 'Not opened: {address} (the login browser opens https pages only).',
        'de': 'Nicht geöffnet: {address} (der Login-Browser öffnet nur https-Seiten).'},
    'Not opened: {address} is on this machine or the local network, which the login browser never reaches.': {
        'en': 'Not opened: {address} is on this machine or the local network, which the login browser never reaches.',
        'de': 'Nicht geöffnet: {address} liegt auf diesem Rechner oder im lokalen Netz, das der Login-Browser nie erreicht.'},
    'Not opened: {host} is {address}, on this machine or the local network, which the login browser never reaches.': {
        'en': 'Not opened: {host} is {address}, on this machine or the local network, which the login browser never reaches.',
        'de': 'Nicht geöffnet: {host} ist {address}, auf diesem Rechner oder im lokalen Netz, das der Login-Browser nie erreicht.'},
    'Not opened: the name {host} cannot be found.': {
        'en': 'Not opened: the name {host} cannot be found.',
        'de': 'Nicht geöffnet: Der Name {host} ist nicht zu finden.'},
    'Looking up {host}…': {
        'en': 'Looking up {host}…',
        'de': '{host} wird nachgeschlagen…'},
    'Not pasted: the text is larger than {limit} characters.': {
        'en': 'Not pasted: the text is larger than {limit} characters.',
        'de': 'Nicht eingefügt: Der Text ist länger als {limit} Zeichen.'},
    'One-time code: {code}': {
        'en': 'One-time code: {code}',
        'de': 'Einmal-Code: {code}'},
    'Open in the system browser': {
        'en': 'Open in the system browser',
        'de': 'Im System-Browser öffnen'},
    'Open link': {
        'en': 'Open link',
        'de': 'Link öffnen'},
    'Open sign-in links of the agents in': {
        'en': 'Open sign-in links of the agents in',
        'de': 'Anmelde-Links der Agenten öffnen in'},
    'Open {host} here': {
        'en': 'Open {host} here',
        'de': '{host} hier öffnen'},
    'Opened in the system browser instead: {why}': {
        'en': 'Opened in the system browser instead: {why}',
        'de': 'Stattdessen im System-Browser geöffnet: {why}'},
    'Paste as one line': {
        'en': 'Paste as one line',
        'de': 'Als eine Zeile einfügen'},
    'Paste into the terminal: “{text}”': {
        'en': 'Paste into the terminal: “{text}”',
        'de': 'In das Terminal einfügen: „{text}“'},
    'Paste into “{tab}” and press Enter': {
        'en': 'Paste into “{tab}” and press Enter',
        'de': 'In „{tab}“ einfügen und Enter drücken'},
    'Paste without them': {
        'en': 'Paste without them',
        'de': 'Ohne sie einfügen'},
    'Sign-in link: {url}': {
        'en': 'Sign-in link: {url}',
        'de': 'Anmelde-Link: {url}'},
    'Sign-in': {
        'en': 'Sign-in',
        'de': 'Anmeldung'},
    'Sign-in: {title}': {
        'en': 'Sign-in: {title}',
        'de': 'Anmeldung: {title}'},
    'Signed in. The code for the terminal: {text}': {
        'en': 'Signed in. The code for the terminal: {text}',
        'de': 'Angemeldet. Der Code für das Terminal: {text}'},
    'TLS error: refused': {
        'en': 'TLS error: refused',
        'de': 'TLS-Fehler: abgelehnt'},
    'TLS verified': {
        'en': 'TLS verified',
        'de': 'TLS geprüft'},
    'The login in the terminal ended (exit status {status}).': {
        'en': 'The login in the terminal ended (exit status {status}).',
        'de': 'Die Anmeldung im Terminal ist beendet (Exit-Status {status}).'},
    'Go back to the page before': {
        'en': 'Go back to the page before',
        'de': 'Zurück zur Seite davor'},
    'The program in this tab wants to put {count} characters on the clipboard: “{text}”': {
        'en': 'The program in this tab wants to put {count} characters on the clipboard: “{text}”',
        'de': 'Das Programm in diesem Tab will {count} Zeichen in die Zwischenablage legen: „{text}“'},
    'The program in {tab} copied {count} characters to the clipboard': {
        'en': 'The program in {tab} copied {count} characters to the clipboard',
        'de': 'Das Programm in {tab} hat {count} Zeichen in die Zwischenablage kopiert'},
    'The sign-in did not finish: {why}.': {
        'en': 'The sign-in did not finish: {why}.',
        'de': 'Die Anmeldung wurde nicht abgeschlossen: {why}.'},
    'The sign-in returns to the program in the sandbox (port {port}), which this browser cannot reach. Paste this address into its terminal if it asks for it: {text}': {
        'en': 'The sign-in returns to the program in the sandbox (port {port}), which this browser cannot reach. Paste this address into its terminal if it asks for it: {text}',
        'de': 'Die Anmeldung kehrt zum Programm in der Sandbox zurück (Port {port}), das dieser Browser nicht erreicht. Fügen Sie diese Adresse in sein Terminal ein, wenn es danach fragt: {text}'},
    'The terminal is gone: the code is on the clipboard.': {
        'en': 'The terminal is gone: the code is on the clipboard.',
        'de': 'Das Terminal ist weg: Der Code liegt in der Zwischenablage.'},
    'after asking (the default)': {
        'en': 'after asking (the default)',
        'de': 'nach einer Frage (Standard)'},
    'it does not belong to the sign-in this window began': {
        'en': 'it does not belong to the sign-in this window began',
        'de': 'sie gehört nicht zu der Anmeldung, die dieses Fenster begonnen hat'},
    'the agent': {
        'en': 'the agent',
        'de': 'dem Agenten'},
    'the code is not one a terminal can be given': {
        'en': 'the code is not one a terminal can be given',
        'de': 'der Code ist keiner, den ein Terminal bekommen kann'},
    'the system browser': {
        'en': 'the system browser',
        'de': 'dem System-Browser'},
    'yes, said in the status bar': {
        'en': 'yes, said in the status bar',
        'de': 'ja, mit Hinweis in der Statusleiste'},
    'Known from: {list}': {
        'en': 'Known from: {list}',
        'de': 'Bekannt aus: {list}'},
    'Manage': {
        'en': 'Manage',
        'de': 'Verwalten'},
    'Marketplace source': {
        'en': 'Marketplace source',
        'de': 'Marktplatz-Quelle'},
    'Marketplaces: {count}': {
        'en': 'Marketplaces: {count}',
        'de': 'Marktplätze: {count}'},
    'Memory template: {name}': {
        'en': 'Memory template: {name}',
        'de': 'Gedächtnis-Vorlage: {name}'},
    'Name (a-z, 0-9, -)': {
        'en': 'Name (a-z, 0-9, -)',
        'de': 'Name (a-z, 0-9, -)'},
    'New kit': {
        'en': 'New kit',
        'de': 'Neues Kit'},
    'New kit…': {
        'en': 'New kit…',
        'de': 'Neues Kit…'},
    'New project (wizard)…': {
        'en': 'New project (wizard)…',
        'de': 'Neues Projekt (Assistent)…'},
    'New skill': {
        'en': 'New skill',
        'de': 'Neuer Skill'},
    'New skill…': {
        'en': 'New skill…',
        'de': 'Neuer Skill…'},
    'No .sandbox-ai.json in this project: the options below are all there is.': {
        'en': 'No .sandbox-ai.json in this project: the options below are all there is.',
        'de': 'Keine .sandbox-ai.json in diesem Projekt: es gelten nur die Optionen unten.'},
    'No kit of this name: the launcher refuses to start': {
        'en': 'No kit of this name: the launcher refuses to start',
        'de': 'Kein Kit mit diesem Namen: der Launcher verweigert den Start'},
    'No kits yet: create one on the Kits & plugins page.': {
        'en': 'No kits yet: create one on the Kits & plugins page.',
        'de': 'Noch keine Kits: legen Sie eines auf der Seite Kits & Plugins an.'},
    'Not for {agent}: only for {agents}': {
        'en': 'Not for {agent}: only for {agents}',
        'de': 'Nicht für {agent}: nur für {agents}'},
    'Not registered': {
        'en': 'Not registered',
        'de': 'Nicht registriert'},
    'It runs in the foreground of its own terminal (started with --no-tmux or without a terminal): there is nothing to attach to.': {
        'en': 'It runs in the foreground of its own terminal (started with --no-tmux or without a terminal): there is nothing to attach to.',
        'de': 'Sie läuft im Vordergrund ihres eigenen Terminals (mit --no-tmux oder ohne Terminal gestartet): Es gibt nichts zum Verbinden.'},
    'Not while the session is {state}.': {
        'en': 'Not while the session is {state}.',
        'de': 'Nicht, solange die Sitzung {state} ist.'},
    'OWNER/REPO or https://git.example.org/plugins.git': {
        'en': 'OWNER/REPO or https://git.example.org/plugins.git',
        'de': 'OWNER/REPO oder https://git.example.org/plugins.git'},
    'Only for sessions.': {
        'en': 'Only for sessions.',
        'de': 'Nur für Sitzungen.'},
    'Only the current project': {
        'en': 'Only the current project',
        'de': 'Nur das aktuelle Projekt'},
    'Open folder…': {
        'en': 'Open folder…',
        'de': 'Ordner öffnen…'},
    'Plugin': {
        'en': 'Plugin',
        'de': 'Plugin'},
    'Plugin store {path}: {list}': {
        'en': 'Plugin store {path}: {list}',
        'de': 'Plugin-Speicher {path}: {list}'},
    'Plugins: {count}': {
        'en': 'Plugins: {count}',
        'de': 'Plugins: {count}'},
    'Project {path}': {
        'en': 'Project {path}',
        'de': 'Projekt {path}'},
    'Prompts': {
        'en': 'Prompts',
        'de': 'Prompts'},
    'Read again now (it is read every few seconds anyway)': {
        'en': 'Read again now (it is read every few seconds anyway)',
        'de': 'Jetzt neu lesen (es wird ohnehin alle paar Sekunden gelesen)'},
    'Reading the kits (sandbox-ai kits list)…': {
        'en': 'Reading the kits (sandbox-ai kits list)…',
        'de': 'Die Kits werden gelesen (sandbox-ai kits list)…'},
    'Reading the kits…': {
        'en': 'Reading the kits…',
        'de': 'Die Kits werden gelesen…'},
    'Remove from the kit': {
        'en': 'Remove from the kit',
        'de': 'Aus dem Kit entfernen'},
    'Remove…': {
        'en': 'Remove…',
        'de': 'Entfernen…'},
    'Replaced by your kit of the same name for: {list}': {
        'en': 'Replaced by your kit of the same name for: {list}',
        'de': 'Ersetzt durch Ihr gleichnamiges Kit für: {list}'},
    'Review and trust…': {
        'en': 'Review and trust…',
        'de': 'Prüfen und vertrauen…'},
    'Run {run}': {
        'en': 'Run {run}',
        'de': 'Lauf {run}'},
    'Running': {
        'en': 'Running',
        'de': 'Laufend'},
    'Select a kit first.': {
        'en': 'Select a kit first.',
        'de': 'Wählen Sie zuerst ein Kit.'},
    'Select a kit to see what it brings.': {
        'en': 'Select a kit to see what it brings.',
        'de': 'Wählen Sie ein Kit, um zu sehen, was es mitbringt.'},
    'Select a row first.': {
        'en': 'Select a row first.',
        'de': 'Wählen Sie zuerst eine Zeile.'},
    'Select a row: the buttons below act on it.': {
        'en': 'Select a row: the buttons below act on it.',
        'de': 'Wählen Sie eine Zeile: Die Schaltflächen unten wirken auf sie.'},
    "Show the project's .sandbox-ai.json and trust exactly that content": {
        'en': "Show the project's .sandbox-ai.json and trust exactly that content",
        'de': 'Die .sandbox-ai.json des Projekts zeigen und genau diesem Inhalt vertrauen'},
    'Skill folder (with SKILL.md)': {
        'en': 'Skill folder (with SKILL.md)',
        'de': 'Skill-Ordner (mit SKILL.md)'},
    'Source': {
        'en': 'Source',
        'de': 'Quelle'},
    'Started': {
        'en': 'Started',
        'de': 'Gestartet'},
    'Stop {what}? Agents that use it lose it until it is started again.': {
        'en': 'Stop {what}? Agents that use it lose it until it is started again.',
        'de': '{what} stoppen? Agenten, die ihn nutzen, verlieren ihn, bis er wieder gestartet wird.'},
    'Stop {what}? It ends; its HOME is kept and Resume starts it again.': {
        'en': 'Stop {what}? It ends; its HOME is kept and Resume starts it again.',
        'de': '{what} stoppen? Sie endet; ihr HOME bleibt, und Fortsetzen startet sie wieder.'},
    'Stop {what}? Its agent ends; what it did not save is lost.': {
        'en': 'Stop {what}? Its agent ends; what it did not save is lost.',
        'de': '{what} stoppen? Sein Agent endet; was er nicht gespeichert hat, geht verloren.'},
    'Stop…': {
        'en': 'Stop…',
        'de': 'Stoppen…'},
    'Take back what was allowed during the run (sandbox-ai net revoke)': {
        'en': 'Take back what was allowed during the run (sandbox-ai net revoke)',
        'de': 'Zurücknehmen, was während des Laufs erlaubt wurde (sandbox-ai net revoke)'},
    'The board of {path} has changes that are not applied. Drop them?': {
        'en': 'The board of {path} has changes that are not applied. Drop them?',
        'de': 'Das Board von {path} hat nicht übernommene Änderungen. Verwerfen?'},
    'The new board has changes that are not applied. Drop them?': {
        'en': 'The new board has changes that are not applied. Drop them?',
        'de': 'Das neue Board hat nicht übernommene Änderungen. Verwerfen?'},
    "The connection proxy's log of its project": {
        'en': "The connection proxy's log of its project",
        'de': 'Das Protokoll des Verbindungs-Proxys seines Projekts'},
    'The current project uses it already.': {
        'en': 'The current project uses it already.',
        'de': 'Das aktuelle Projekt nutzt es schon.'},
    'The default kit is edited in its folder: {path}': {
        'en': 'The default kit is edited in its folder: {path}',
        'de': 'Das Standard-Kit wird in seinem Ordner bearbeitet: {path}'},
    "The project's .sandbox-ai.json cannot be read.": {
        'en': "The project's .sandbox-ai.json cannot be read.",
        'de': 'Die .sandbox-ai.json des Projekts ist nicht lesbar.'},
    "The project's .sandbox-ai.json cannot be read: {error}": {
        'en': "The project's .sandbox-ai.json cannot be read: {error}",
        'de': 'Die .sandbox-ai.json des Projekts ist nicht lesbar: {error}'},
    "The project's .sandbox-ai.json cannot be used: {problems}": {
        'en': "The project's .sandbox-ai.json cannot be used: {problems}",
        'de': 'Die .sandbox-ai.json des Projekts ist nicht verwendbar: {problems}'},
    "The project's .sandbox-ai.json changed since you trusted it: the launcher refuses to start until you review it.": {
        'en': "The project's .sandbox-ai.json changed since you trusted it: the launcher refuses to start until you review it.",
        'de': 'Die .sandbox-ai.json des Projekts hat sich geändert, seit Sie ihr vertraut haben: der Launcher startet erst, wenn Sie sie geprüft haben.'},
    "The project's .sandbox-ai.json is not trusted yet: the launcher refuses to start until you review it.": {
        'en': "The project's .sandbox-ai.json is not trusted yet: the launcher refuses to start until you review it.",
        'de': 'Der .sandbox-ai.json des Projekts wird noch nicht vertraut: der Launcher startet erst, wenn Sie sie geprüft haben.'},
    'The session does not run.': {
        'en': 'The session does not run.',
        'de': 'Die Sitzung läuft nicht.'},
    'This kit is part of every sandbox already.': {
        'en': 'This kit is part of every sandbox already.',
        'de': 'Dieses Kit gehört schon zu jeder Sandbox.'},
    'This project': {
        'en': 'This project',
        'de': 'Dieses Projekt'},
    'This sandbox-ai cannot list its kits (sandbox-ai kits is missing): type their names below.': {
        'en': 'This sandbox-ai cannot list its kits (sandbox-ai kits is missing): type their names below.',
        'de': 'Dieses sandbox-ai kann seine Kits nicht auflisten (sandbox-ai kits fehlt): Tragen Sie die Namen unten ein.'},
    'This sandbox-ai cannot stop a run from outside (sandbox-ai net stop is missing; update it). End the run in its terminal.': {
        'en': 'This sandbox-ai cannot stop a run from outside (sandbox-ai net stop is missing; update it). End the run in its terminal.',
        'de': 'Dieses sandbox-ai kann einen Lauf nicht von außen stoppen (sandbox-ai net stop fehlt; aktualisieren Sie es). Beenden Sie den Lauf in seinem Terminal.'},
    'This sandbox-ai has no kits command (sandbox-ai kits); update it with: sandbox-ai update': {
        'en': 'This sandbox-ai has no kits command (sandbox-ai kits); update it with: sandbox-ai update',
        'de': 'Dieses sandbox-ai hat keinen Befehl kits (sandbox-ai kits); aktualisieren Sie es mit: sandbox-ai update'},
    'Use in the current project…': {
        'en': 'Use in the current project…',
        'de': 'Im aktuellen Projekt nutzen…'},
    'Use the kit {name}': {
        'en': 'Use the kit {name}',
        'de': 'Das Kit {name} nutzen'},
    'What it brings': {
        'en': 'What it brings',
        'de': 'Was es mitbringt'},
    'While it runs': {
        'en': 'While it runs',
        'de': 'Während sie läuft'},
    'Writes SKILL.md from a template; describe when the agent should use it, then fill it in its folder.': {
        'en': 'Writes SKILL.md from a template; describe when the agent should use it, then fill it in its folder.',
        'de': 'Schreibt SKILL.md aus einer Vorlage; beschreiben Sie, wann der Agent ihn nutzen soll, und füllen Sie ihn dann in seinem Ordner.'},
    'a running sandbox': {
        'en': 'a running sandbox',
        'de': 'einer laufenden Sandbox'},
    'a session': {
        'en': 'a session',
        'de': 'einer Sitzung'},
    'an earlier run': {
        'en': 'an earlier run',
        'de': 'einem früheren Lauf'},
    'answers remembered always': {
        'en': 'answers remembered always',
        'de': 'dauerhaft gemerkten Antworten'},
    'built-in': {
        'en': 'built-in',
        'de': 'eingebaut'},
    'damaged': {
        'en': 'damaged',
        'de': 'beschädigt'},
    'installed': {
        'en': 'installed',
        'de': 'installiert'},
    'my-kit': {
        'en': 'my-kit',
        'de': 'mein-kit'},
    'my-marketplace': {
        'en': 'my-marketplace',
        'de': 'mein-marktplatz'},
    'no': {
        'en': 'no',
        'de': 'nein'},
    'no .sandbox-ai.json yet': {
        'en': 'no .sandbox-ai.json yet',
        'de': 'noch keine .sandbox-ai.json'},
    'not all could be read: {problems}': {
        'en': 'not all could be read: {problems}',
        'de': 'nicht alles lesbar: {problems}'},
    'not in the run registry': {
        'en': 'not in the run registry',
        'de': 'nicht im Laufregister'},
    'not installed': {
        'en': 'not installed',
        'de': 'nicht installiert'},
    'only for a new marketplace: OWNER/REPO or https://…': {
        'en': 'only for a new marketplace: OWNER/REPO or https://…',
        'de': 'nur für einen neuen Marktplatz: OWNER/REPO oder https://…'},
    'opened in this app': {
        'en': 'opened in this app',
        'de': 'in dieser App geöffnet'},
    'paused': {
        'en': 'paused',
        'de': 'pausiert'},
    'plugin {name} ({agent})': {
        'en': 'plugin {name} ({agent})',
        'de': 'Plugin {name} ({agent})'},
    'review-checklist': {
        'en': 'review-checklist',
        'de': 'review-checkliste'},
    'run {name}': {
        'en': 'run {name}',
        'de': 'Lauf {name}'},
    'running': {
        'en': 'running',
        'de': 'läuft'},
    'Create a kit of your own in ~/.local/share/sandbox-ai/kits (sandbox-ai kits new)': {
        'en': 'Create a kit of your own in ~/.local/share/sandbox-ai/kits (sandbox-ai kits new)',
        'de': 'Ein eigenes Kit in ~/.local/share/sandbox-ai/kits anlegen (sandbox-ai kits new)'},
    "sandbox-ai's own kits are read-only: create a kit of your own (New kit…).": {
        'en': "sandbox-ai's own kits are read-only: create a kit of your own (New kit…).",
        'de': 'Die eigenen Kits von sandbox-ai sind schreibgeschützt: legen Sie ein eigenes Kit an (Neues Kit…).'},
    'skill {name} ({agent})': {
        'en': 'skill {name} ({agent})',
        'de': 'Skill {name} ({agent})'},
    'starting': {
        'en': 'starting',
        'de': 'startet'},
    'trusted project configuration': {
        'en': 'trusted project configuration',
        'de': 'einer vertrauten Projektkonfiguration'},
    'yours': {
        'en': 'yours',
        'de': 'Ihres'},
    '{count} in the current project': {
        'en': '{count} in the current project',
        'de': '{count} im aktuellen Projekt'},
    '{count} kits ({user} of yours) in {path}': {
        'en': '{count} kits ({user} of yours) in {path}',
        'de': '{count} Kits ({user} eigene) in {path}'},
    '{count} running on this account': {
        'en': '{count} running on this account',
        'de': '{count} laufen in diesem Konto'},
    '{name} (not found)': {
        'en': '{name} (not found)',
        'de': '{name} (nicht gefunden)'},
    '{name} is not a valid name.': {
        'en': '{name} is not a valid name.',
        'de': '{name} ist kein gültiger Name.'},
    '{page} (Ctrl+{number})': {
        'en': '{page} (Ctrl+{number})',
        'de': '{page} (Strg+{number})'},
    '{path} is not a folder.': {
        'en': '{path} is not a folder.',
        'de': '{path} ist kein Ordner.'},
    '{path} uses the kit {name} already.': {
        'en': '{path} uses the kit {name} already.',
        'de': '{path} nutzt das Kit {name} schon.'},
    'always (sandbox-ai)': {
        'en': 'always (sandbox-ai)',
        'de': 'immer (sandbox-ai)'},
    'always (default kit)': {
        'en': 'always (default kit)',
        'de': 'immer (Standard-Kit)'},
    'Brings': {
        'en': 'Brings',
        'de': 'Bringt mit'},
    'skills: {list}': {
        'en': 'skills: {list}',
        'de': 'Skills: {list}'},
    'plugins: {list}': {
        'en': 'plugins: {list}',
        'de': 'Plugins: {list}'},
    'Skills': {
        'en': 'Skills',
        'de': 'Skills'},
    '&Settings': {
        'en': '&Settings',
        'de': '&Einstellungen'},
    'Settings…': {
        'en': 'Settings…',
        'de': 'Einstellungen…'},
    'Administrator policy…': {
        'en': 'Administrator policy…',
        'de': 'Richtlinie des Administrators…'},
    '&File': {
        'en': '&File',
        'de': '&Datei'},
    '&Go': {
        'en': '&Go',
        'de': '&Gehe zu'},
    '&Help': {
        'en': '&Help',
        'de': '&Hilfe'},
    '&View': {
        'en': '&View',
        'de': '&Ansicht'},
    'About sandbox-ai-app': {
        'en': 'About sandbox-ai-app',
        'de': 'Über sandbox-ai-app'},
    'Board zoom': {
        'en': 'Board zoom',
        'de': 'Zoom des Boards'},
    'Board: parts': {
        'en': 'Board: parts',
        'de': 'Board: Bausteine'},
    'Close and drop them': {
        'en': 'Close and drop them',
        'de': 'Schließen und verwerfen'},
    'Close other tabs': {
        'en': 'Close other tabs',
        'de': 'Andere Tabs schließen'},
    'Close tab': {
        'en': 'Close tab',
        'de': 'Tab schließen'},
    'All tabs': {
        'en': 'All tabs',
        'de': 'Alle Tabs'},
    'Fit the board': {
        'en': 'Fit the board',
        'de': 'Board zentrieren'},
    'A terminal tab of this window (Terminals), or your terminal program': {
        'en': 'A terminal tab of this window (Terminals), or your terminal program',
        'de': 'Ein Terminal-Tab dieses Fensters (Terminals) oder Ihr Terminalprogramm'},
    'Keeps running when its terminal or the app closes; attach it again from Sessions or Terminals. Off: it ends with its terminal.': {
        'en': 'Keeps running when its terminal or the app closes; attach it again from Sessions or Terminals. Off: it ends with its terminal.',
        'de': 'Läuft weiter, wenn sein Terminal oder die App geschlossen wird; verbinden Sie sich über Sitzungen oder Terminals wieder damit. Aus: Es endet mit seinem Terminal.'},
    'Where it starts': {
        'en': 'Where it starts',
        'de': 'Wo es startet'},
    'as session': {
        'en': 'as session',
        'de': 'als Sitzung'},
    'in the app': {
        'en': 'in the app',
        'de': 'in der App'},
    'Also for the later starts of its project': {
        'en': 'Also for the later starts of its project',
        'de': 'Auch für die späteren Starts ihres Projekts'},
    'Choose a login in the list first.': {
        'en': 'Choose a login in the list first.',
        'de': 'Wählen Sie zuerst einen Login in der Liste.'},
    'Give': {
        'en': 'Give',
        'de': 'Übergeben'},
    'Give the login': {
        'en': 'Give the login',
        'de': 'Login übergeben'},
    'Give to a running sandbox': {
        'en': 'Give to a running sandbox',
        'de': 'An eine laufende Sandbox übergeben'},
    'Give to a running sandbox…': {
        'en': 'Give to a running sandbox…',
        'de': 'An laufende Sandbox übergeben…'},
    'api.example.com': {
        'en': 'api.example.com',
        'de': 'api.example.com'},
    'The sandbox that gets the key:': {
        'en': 'The sandbox that gets the key:',
        'de': 'Die Sandbox, die den Schlüssel bekommt:'},
    "The HTTPS server the key is for: the sandbox's proxy puts it in on the wire for requests there only, and the sandbox may reach it from now on": {
        'en': "The HTTPS server the key is for: the sandbox's proxy puts it in on the wire for requests there only, and the sandbox may reach it from now on",
        'de': 'Der HTTPS-Server, für den der Schlüssel gilt: Der Proxy der Sandbox setzt ihn nur bei Anfragen dorthin auf der Leitung ein, und die Sandbox darf ihn ab jetzt erreichen'},
    'The variable whose placeholder the agent sends (export NAME=… in the sandbox: the app says the line)': {
        'en': 'The variable whose placeholder the agent sends (export NAME=… in the sandbox: the app says the line)',
        'de': 'Die Variable, deren Platzhalter der Agent sendet (export NAME=… in der Sandbox: die App nennt die Zeile)'},
    'Variable': {
        'en': 'Variable',
        'de': 'Variable'},
    'Name the server as a host name, such as api.example.com (no address, no https://).': {
        'en': 'Name the server as a host name, such as api.example.com (no address, no https://).',
        'de': 'Nennen Sie den Server als Hostnamen, etwa api.example.com (keine Adresse, kein https://).'},
    'The variable: letters, digits and _, not starting with a digit.': {
        'en': 'The variable: letters, digits and _, not starting with a digit.',
        'de': 'Die Variable: Buchstaben, Ziffern und _, nicht mit einer Ziffer am Anfang.'},
    'Choose a secret in the list first.': {
        'en': 'Choose a secret in the list first.',
        'de': 'Wählen Sie zuerst ein Geheimnis in der Liste.'},
    'Give the secret {secret} to {run} as the API key {name} for {host}, until it ends? Its proxy puts the key in on the wire for HTTPS requests to {host}; the agent sends the placeholder and never sees the key. {host} is allowed too.': {
        'en': 'Give the secret {secret} to {run} as the API key {name} for {host}, until it ends? Its proxy puts the key in on the wire for HTTPS requests to {host}; the agent sends the placeholder and never sees the key. {host} is allowed too.',
        'de': 'Das Geheimnis {secret} an {run} als API-Schlüssel {name} für {host} geben, bis der Lauf endet? Sein Proxy setzt den Schlüssel bei HTTPS-Anfragen an {host} auf der Leitung ein; der Agent sendet den Platzhalter und sieht den Schlüssel nie. {host} wird ebenfalls erlaubt.'},
    'Give the key': {
        'en': 'Give the key',
        'de': 'Schlüssel geben'},
    'Giving the key…': {
        'en': 'Giving the key…',
        'de': 'Der Schlüssel wird übergeben…'},
    'Giving the login…': {
        'en': 'Giving the login…',
        'de': 'Der Login wird übergeben…'},
    'No sandbox runs on this machine now. For one on another host: right click, Give to a sandbox on another host….': {
        'en': 'No sandbox runs on this machine now. For one on another host: right click, Give to a sandbox on another host….',
        'de': 'Auf diesem Rechner läuft gerade keine Sandbox. Für eine auf einem anderen Host: Rechtsklick, An Sandbox auf anderem Host übergeben….'},
    'The sandbox that gets the login:': {
        'en': 'The sandbox that gets the login:',
        'de': 'Die Sandbox, die den Login bekommt:'},
    'This login names no secret: only a login with its token in a secret can be given.': {
        'en': 'This login names no secret: only a login with its token in a secret can be given.',
        'de': 'Dieser Login nennt kein Geheimnis: Nur ein Login mit seinem Token in einem Geheimnis lässt sich übergeben.'},
    'The selected secret for a sandbox that runs: as an API key (sandbox-ai secrets give RUN NAME --api-key HOST; its proxy puts the key in on the wire, the agent only sees a placeholder) or, for a Git server, as a Git login (sandbox-ai git-logins give RUN URL --secret NAME)': {
        'en': 'The selected secret for a sandbox that runs: as an API key (sandbox-ai secrets give RUN NAME --api-key HOST; its proxy puts the key in on the wire, the agent only sees a placeholder) or, for a Git server, as a Git login (sandbox-ai git-logins give RUN URL --secret NAME)',
        'de': 'Das gewählte Geheimnis für eine laufende Sandbox: als API-Schlüssel (sandbox-ai secrets give LAUF NAME --api-key HOST; ihr Proxy setzt den Schlüssel auf der Leitung ein, der Agent sieht nur einen Platzhalter) oder, für einen Git-Server, als Git-Login (sandbox-ai git-logins give LAUF URL --secret NAME)'},
    '{run} has the key {name} now, for HTTPS requests to {host} only: in the sandbox, export {name}={placeholder} and send that. To check: sandbox-ai net show {id}': {
        'en': '{run} has the key {name} now, for HTTPS requests to {host} only: in the sandbox, export {name}={placeholder} and send that. To check: sandbox-ai net show {id}',
        'de': '{run} hat den Schlüssel {name} jetzt, nur für HTTPS-Anfragen an {host}: in der Sandbox export {name}={placeholder} und diesen senden. Zum Prüfen: sandbox-ai net show {id}'},
    'Not given to {run}: {error}': {
        'en': 'Not given to {run}: {error}',
        'de': 'Nicht an {run} übergeben: {error}'},
    'the command said nothing': {
        'en': 'the command said nothing',
        'de': 'der Befehl hat nichts gesagt'},
    'As an API key for {host} (the agent sends a placeholder)': {
        'en': 'As an API key for {host} (the agent sends a placeholder)',
        'de': 'Als API-Schlüssel für {host} (der Agent sendet einen Platzhalter)'},
    'As an API key (the agent sends a placeholder)': {
        'en': 'As an API key (the agent sends a placeholder)',
        'de': 'Als API-Schlüssel (der Agent sendet einen Platzhalter)'},
    'As a Git login (for git push)': {
        'en': 'As a Git login (for git push)',
        'de': 'Als Git-Login (für git push)'},
    'The user Git logs in as (GitHub: x-access-token, GitLab: oauth2 or your user name)': {
        'en': 'The user Git logs in as (GitHub: x-access-token, GitLab: oauth2 or your user name)',
        'de': 'Der Benutzer, als der sich Git anmeldet (GitHub: x-access-token, GitLab: oauth2 oder Ihr Benutzername)'},
    'The user: letters, digits and . _ - only.': {
        'en': 'The user: letters, digits and . _ - only.',
        'de': 'Der Benutzer: nur Buchstaben, Ziffern und . _ -.'},
    'This is a Git server: give the secret as a Git login to push there, or as an API key for its API.': {
        'en': 'This is a Git server: give the secret as a Git login to push there, or as an API key for its API.',
        'de': 'Das ist ein Git-Server: Übergeben Sie das Geheimnis als Git-Login, um dorthin zu pushen, oder als API-Schlüssel für seine API.'},
    "The sandbox-ai in {path} cannot be told that this app shows the questions (it is older than 0.1.86, or its state folder cannot be written): each question also comes as the launcher's own desktop notification. Update sandbox-ai; runs started before stay so until they are restarted.": {
        'en': "The sandbox-ai in {path} cannot be told that this app shows the questions (it is older than 0.1.86, or its state folder cannot be written): each question also comes as the launcher's own desktop notification. Update sandbox-ai; runs started before stay so until they are restarted.",
        'de': 'Dem sandbox-ai in {path} lässt sich nicht mitteilen, dass diese App die Fragen zeigt (es ist älter als 0.1.86, oder sein Zustandsordner ist nicht beschreibbar): Jede Frage kommt zusätzlich als eigene Desktop-Benachrichtigung des Launchers. Aktualisieren Sie sandbox-ai; vorher gestartete Läufe bleiben so, bis sie neu gestartet werden.'},
    'The app ended unexpectedly last time': {
        'en': 'The app ended unexpectedly last time',
        'de': 'Die App wurde beim letzten Mal unerwartet beendet'},
    'What is known of it is in the log window (and app.log).': {
        'en': 'What is known of it is in the log window (and app.log).',
        'de': 'Was darüber bekannt ist, steht im Protokollfenster (und in app.log).'},
    'The question is not open any more.': {
        'en': 'The question is not open any more.',
        'de': 'Die Frage ist nicht mehr offen.'},
    'Extra folder': {
        'en': 'Extra folder',
        'de': 'Zusatzordner'},
    'Your project: the agent works in it (the first at /work, more at /workspaces/NAME); git and the push check see it': {
        'en': 'Your project: the agent works in it (the first at /work, more at /workspaces/NAME); git and the push check see it',
        'de': 'Ihr Projekt: Der Agent arbeitet darin (der erste unter /work, weitere unter /workspaces/NAME); Git und die Push-Prüfung sehen es'},
    'Another folder or file of this machine at a path you choose (e.g. /mnt/data), read-only or writable: data, models, caches - not where the agent works': {
        'en': 'Another folder or file of this machine at a path you choose (e.g. /mnt/data), read-only or writable: data, models, caches - not where the agent works',
        'de': 'Ein weiterer Ordner oder eine Datei dieses Rechners an einem Pfad Ihrer Wahl (z. B. /mnt/data), nur lesend oder beschreibbar: Daten, Modelle, Caches – nicht der Ort, an dem der Agent arbeitet'},
    'CLI command': {
        'en': 'CLI command',
        'de': 'CLI-Befehl'},
    'Show the sandbox-ai command this board starts (to copy it into a terminal)': {
        'en': 'Show the sandbox-ai command this board starts (to copy it into a terminal)',
        'de': 'Den sandbox-ai-Befehl zeigen, den dieses Board startet (zum Kopieren in ein Terminal)'},
    'Choose a server…': {
        'en': 'Choose a server…',
        'de': 'Server wählen…'},
    'Discard the changes not applied': {
        'en': 'Discard the changes not applied',
        'de': 'Nicht übernommene Änderungen verwerfen'},
    'Double-click a part to change it': {
        'en': 'Double-click a part to change it',
        'de': 'Doppelklicken Sie auf ein Teil, um es zu ändern'},
    'Empty: the session is called {name}': {
        'en': 'Empty: the session is called {name}',
        'de': 'Leer: Die Sitzung heißt {name}'},
    'The name of the session': {
        'en': 'The name of the session',
        'de': 'Der Name der Sitzung'},
    'Keep the changes and close the properties': {
        'en': 'Keep the changes and close the properties',
        'de': 'Die Änderungen behalten und die Eigenschaften schließen'},
    'Undo the changes made since the properties were opened': {
        'en': 'Undo the changes made since the properties were opened',
        'de': 'Die Änderungen seit dem Öffnen der Eigenschaften rückgängig machen'},
    "{name} (the project's own)": {
        'en': "{name} (the project's own)",
        'de': '{name} (des Projekts)'},
    'Remove the part': {
        'en': 'Remove the part',
        'de': 'Teil entfernen'},
    'Remove this part': {
        'en': 'Remove this part',
        'de': 'Dieses Teil entfernen'},
    'Remove this part from the board (Undo brings it back)': {
        'en': 'Remove this part from the board (Undo brings it back)',
        'de': 'Dieses Teil vom Board entfernen (Rückgängig holt es zurück)'},
    'Remove {title} from the board? Undo brings it back.': {
        'en': 'Remove {title} from the board? Undo brings it back.',
        'de': '{title} vom Board entfernen? Rückgängig holt es zurück.'},
    'Ask before the [x] of a part removes it': {
        'en': 'Ask before the [x] of a part removes it',
        'de': 'Fragen, bevor das [x] eines Teils es entfernt'},
    'Log': {
        'en': 'Log',
        'de': 'Protokoll'},
    'Log ({count} new)': {
        'en': 'Log ({count} new)',
        'de': 'Protokoll ({count} neu)'},
    'Clear': {
        'en': 'Clear',
        'de': 'Leeren'},
    'Copy the entries shown': {
        'en': 'Copy the entries shown',
        'de': 'Die angezeigten Einträge kopieren'},
    'Debug': {
        'en': 'Debug',
        'de': 'Debug'},
    'Info': {
        'en': 'Info',
        'de': 'Info'},
    'Errors': {
        'en': 'Errors',
        'de': 'Fehler'},
    'Warnings': {
        'en': 'Warnings',
        'de': 'Warnungen'},
    'Empty the log window (app.log keeps everything)': {
        'en': 'Empty the log window (app.log keeps everything)',
        'de': 'Das Protokollfenster leeren (app.log behält alles)'},
    'Everything the app reports: messages, warnings, errors and, at Debug, what it does': {
        'en': 'Everything the app reports: messages, warnings, errors and, at Debug, what it does',
        'de': 'Alles, was die App meldet: Meldungen, Warnungen, Fehler und bei Debug, was sie tut'},
    'Filter the log': {
        'en': 'Filter the log',
        'de': 'Das Protokoll filtern'},
    'Show from level': {
        'en': 'Show from level',
        'de': 'Ab Stufe zeigen'},
    'Show the area': {
        'en': 'Show the area',
        'de': 'Den Bereich zeigen'},
    'Show only the entries of one area (where they come from: the Board, commands, terminals, a page)': {
        'en': 'Show only the entries of one area (where they come from: the Board, commands, terminals, a page)',
        'de': 'Nur die Einträge eines Bereichs zeigen (woher sie kommen: das Board, Befehle, Terminals, eine Seite)'},
    'All areas': {
        'en': 'All areas',
        'de': 'Alle Bereiche'},
    'Copy for a bug report': {
        'en': 'Copy for a bug report',
        'de': 'Für einen Fehlerbericht kopieren'},
    'Copy the end of app.log and launcher.log with the versions, secrets masked, to paste into a bug report': {
        'en': 'Copy the end of app.log and launcher.log with the versions, secrets masked, to paste into a bug report',
        'de': 'Das Ende von app.log und launcher.log mit den Versionen kopieren, Geheimnisse maskiert, zum '
              'Einfügen in einen Fehlerbericht'},
    'Full screen': {
        'en': 'Full screen',
        'de': 'Vollbild'},
    'Full screen (F11)': {
        'en': 'Full screen (F11)',
        'de': 'Vollbild (F11)'},
    'Hide to the system tray': {
        'en': 'Hide to the system tray',
        'de': 'In den Infobereich'},
    'Hide to the system tray: sandbox-ai keeps answering there': {
        'en': 'Hide to the system tray: sandbox-ai keeps answering there',
        'de': 'In den Infobereich: sandbox-ai antwortet dort weiter'},
    'Keep the tab': {
        'en': 'Keep the tab',
        'de': 'Tab behalten'},
    'Leave full screen (F11)': {
        'en': 'Leave full screen (F11)',
        'de': 'Vollbild verlassen (F11)'},
    'Maximize': {
        'en': 'Maximize',
        'de': 'Maximieren'},
    'Minimize': {
        'en': 'Minimize',
        'de': 'Minimieren'},
    'New project…': {
        'en': 'New project…',
        'de': 'Neues Projekt…'},
    'Next tab': {
        'en': 'Next tab',
        'de': 'Nächster Tab'},
    'No project known yet': {
        'en': 'No project known yet',
        'de': 'Noch kein Projekt bekannt'},
    'Open a project, session or running sandbox in a new tab': {
        'en': 'Open a project, session or running sandbox in a new tab',
        'de': 'Ein Projekt, eine Sitzung oder eine laufende Sandbox in einem neuen Tab öffnen'},
    'Open a tab for each session or sandbox that starts': {
        'en': 'Open a tab for each session or sandbox that starts',
        'de': 'Für jede startende Sitzung oder Sandbox einen Tab öffnen'},
    'Not reopened (ended meanwhile): {names}': {
        'en': 'Not reopened (ended meanwhile): {names}',
        'de': 'Nicht wieder geöffnet (inzwischen beendet): {names}'},
    'Panels': {
        'en': 'Panels',
        'de': 'Bereiche'},
    'Previous tab': {
        'en': 'Previous tab',
        'de': 'Vorheriger Tab'},
    'Projects': {
        'en': 'Projects',
        'de': 'Projekte'},
    'Quit sandbox-ai-app (Ctrl+Q)': {
        'en': 'Quit sandbox-ai-app (Ctrl+Q)',
        'de': 'sandbox-ai-app beenden (Strg+Q)'},
    'Read the README': {
        'en': 'Read the README',
        'de': 'README lesen'},
    'Reset the panels': {
        'en': 'Reset the panels',
        'de': 'Bereiche zurücksetzen'},
    'Restore': {
        'en': 'Restore',
        'de': 'Wiederherstellen'},
    'Sessions and sandboxes': {
        'en': 'Sessions and sandboxes',
        'de': 'Sitzungen und Sandboxen'},
    'Show in Sessions': {
        'en': 'Show in Sessions',
        'de': 'In Sitzungen zeigen'},
    'Switch project': {
        'en': 'Switch project',
        'de': 'Projekt wechseln'},
    'The README is not installed with this copy of the app: see https://github.com/c0decave/sandbox-ai': {
        'en': 'The README is not installed with this copy of the app: see https://github.com/c0decave/sandbox-ai',
        'de': 'Die README ist mit dieser Kopie der App nicht installiert: siehe https://github.com/c0decave/sandbox-ai'},
    'The board of {path} has changes that are not applied. Close the tab and drop them?': {
        'en': 'The board of {path} has changes that are not applied. Close the tab and drop them?',
        'de': 'Das Board von {path} hat nicht übernommene Änderungen. Tab schließen und sie verwerfen?'},
    'Zoom in': {
        'en': 'Zoom in',
        'de': 'Vergrößern'},
    'Zoom out': {
        'en': 'Zoom out',
        'de': 'Verkleinern'},
    'sandbox-ai-app {app} from {app_path}\nsandbox-ai {sai} from {path}\nPySide6 {pyside}, Qt {qt}\nPython {python}': {
        'en': 'sandbox-ai-app {app} from {app_path}\nsandbox-ai {sai} from {path}\nPySide6 {pyside}, Qt {qt}\nPython {python}',
        'de': 'sandbox-ai-app {app} aus {app_path}\nsandbox-ai {sai} aus {path}\nPySide6 {pyside}, Qt {qt}\nPython {python}'},
    'sandbox-ai-app {app} from {app_path}\nsandbox-ai {version} from {path}': {
        'en': 'sandbox-ai-app {app} from {app_path}\nsandbox-ai {version} from {path}',
        'de': 'sandbox-ai-app {app} aus {app_path}\nsandbox-ai {version} aus {path}'},
    'sandbox-ai-app is still running': {
        'en': 'sandbox-ai-app is still running',
        'de': 'sandbox-ai-app läuft noch'},
    'sandbox-ai-app {version}': {
        'en': 'sandbox-ai-app {version}',
        'de': 'sandbox-ai-app {version}'},
    'An older sandbox-ai-app': {
        'en': 'An older sandbox-ai-app',
        'de': 'Eine ältere sandbox-ai-app'},
    'sandbox-ai-app {version} runs already (from {path}), newer than this one ({mine}): its window is brought to the front': {
        'en': 'sandbox-ai-app {version} runs already (from {path}), newer than this one ({mine}): its window is brought to the front',
        'de': 'sandbox-ai-app {version} läuft bereits (aus {path}), neuer als diese ({mine}): ihr Fenster wird nach vorn geholt'},
    'sandbox-ai-app {version} is still running (from {path}); quit it to use {mine}: Quit in its File or tray menu, then start sandbox-ai-app again': {
        'en': 'sandbox-ai-app {version} is still running (from {path}); quit it to use {mine}: Quit in its File or tray menu, then start sandbox-ai-app again',
        'de': 'sandbox-ai-app {version} läuft noch (aus {path}); beenden Sie sie, um {mine} zu verwenden: Beenden in ihrem Datei- oder Infobereich-Menü, starten Sie danach sandbox-ai-app erneut'},
    '{named} is still running (from {path}, process {pid}); it is too old to make way by itself: quit it to use {mine} - Quit in its File or tray menu (its window is in front now), or in a terminal: kill {pid} - then start sandbox-ai-app again': {
        'en': '{named} is still running (from {path}, process {pid}); it is too old to make way by itself: quit it to use {mine} - Quit in its File or tray menu (its window is in front now), or in a terminal: kill {pid} - then start sandbox-ai-app again',
        'de': '{named} läuft noch (aus {path}, Prozess {pid}); sie ist zu alt, um von selbst Platz zu machen: beenden Sie sie, um {mine} zu verwenden - Beenden in ihrem Datei- oder Infobereich-Menü (ihr Fenster ist jetzt vorn) oder im Terminal: kill {pid} -, starten Sie danach sandbox-ai-app erneut'},
    '{named} is still running; it is too old to make way by itself: quit it to use {mine} - Quit in its File or tray menu (its window is in front now) - then start sandbox-ai-app again': {
        'en': '{named} is still running; it is too old to make way by itself: quit it to use {mine} - Quit in its File or tray menu (its window is in front now) - then start sandbox-ai-app again',
        'de': '{named} läuft noch; sie ist zu alt, um von selbst Platz zu machen: beenden Sie sie, um {mine} zu verwenden - Beenden in ihrem Datei- oder Infobereich-Menü (ihr Fenster ist jetzt vorn) -, starten Sie danach sandbox-ai-app erneut'},
    'Restore the changes not applied': {
        'en': 'Restore the changes not applied',
        'de': 'Nicht übernommene Änderungen wiederherstellen'},
    "Restored the changes not applied when the app was last closed: Undo goes back to the project's file, Discard drops them.": {
        'en': "Restored the changes not applied when the app was last closed: Undo goes back to the project's file, Discard drops them.",
        'de': 'Die beim letzten Schließen nicht übernommenen Änderungen sind wiederhergestellt: Rückgängig führt zur Datei des Projekts zurück, Verwerfen verwirft sie.'},
    'Saved settings could not be read; the app started with defaults: {problems}': {
        'en': 'Saved settings could not be read; the app started with defaults: {problems}',
        'de': 'Gespeicherte Einstellungen waren nicht lesbar; die App startete mit Voreinstellungen: {problems}'},
    'prompt': {
        'en': 'prompt',
        'de': 'Eingabe'},
    'reply': {
        'en': 'reply',
        'de': 'Antwort'},
    'tool': {
        'en': 'tool',
        'de': 'Werkzeug'},
    'command': {
        'en': 'command',
        'de': 'Befehl'},
    'network': {
        'en': 'network',
        'de': 'Netzwerk'},
    'approval': {
        'en': 'approval',
        'de': 'Freigabe'},
    'MCP': {
        'en': 'MCP',
        'de': 'MCP'},
    'session': {
        'en': 'session',
        'de': 'Sitzung'},
    'tokens': {
        'en': 'tokens',
        'de': 'Tokens'},
    'Activity': {
        'en': 'Activity',
        'de': 'Aktivität'},
    'Kinds': {
        'en': 'Kinds',
        'de': 'Arten'},
    'Kinds ({count})': {
        'en': 'Kinds ({count})',
        'de': 'Arten ({count})'},
    'All kinds': {
        'en': 'All kinds',
        'de': 'Alle Arten'},
    'Only what the agent did': {
        'en': 'Only what the agent did',
        'de': 'Nur was der Agent tat'},
    'filter (text, path, host, command)': {
        'en': 'filter (text, path, host, command)',
        'de': 'Filter (Text, Pfad, Host, Befehl)'},
    'Export…': {
        'en': 'Export…',
        'de': 'Exportieren…'},
    'As JSON lines…': {
        'en': 'As JSON lines…',
        'de': 'Als JSON-Zeilen…'},
    'As text…': {
        'en': 'As text…',
        'de': 'Als Text…'},
    'Show': {
        'en': 'Show',
        'de': 'Zeigen'},
    'Choose an event to see everything recorded about it.': {
        'en': 'Choose an event to see everything recorded about it.',
        'de': 'Wählen Sie ein Ereignis, um alles zu sehen, was dazu aufgezeichnet ist.'},
    'Show in Connections': {
        'en': 'Show in Connections',
        'de': 'In Verbindungen zeigen'},
    'Show in the File manager': {
        'en': 'Show in the File manager',
        'de': 'Im Dateimanager zeigen'},
    'Reading…': {
        'en': 'Reading…',
        'de': 'Wird gelesen…'},
    'Choose a network event': {
        'en': 'Choose a network event',
        'de': 'Wählen Sie ein Netzwerk-Ereignis'},
    'Choose a file event inside a workspace': {
        'en': 'Choose a file event inside a workspace',
        'de': 'Wählen Sie ein Datei-Ereignis in einem Arbeitsordner'},
    'Export the activity': {
        'en': 'Export the activity',
        'de': 'Aktivität exportieren'},
    '{count} events exported to {path}': {
        'en': '{count} events exported to {path}',
        'de': '{count} Ereignisse nach {path} exportiert'},
    'Folder: {path}': {
        'en': 'Folder: {path}',
        'de': 'Ordner: {path}'},
    'No sandbox has recorded activity yet: it is written while a sandbox with a log folder runs.': {
        'en': 'No sandbox has recorded activity yet: it is written while a sandbox with a log folder runs.',
        'de': 'Noch keine Sandbox hat Aktivität aufgezeichnet: Sie wird geschrieben, während eine Sandbox mit Protokollordner läuft.'},
    '{count} events': {
        'en': '{count} events',
        'de': '{count} Ereignisse'},
    '{shown} of {count} events shown': {
        'en': '{shown} of {count} events shown',
        'de': '{shown} von {count} Ereignissen angezeigt'},
    'JSON lines (*.jsonl)': {
        'en': 'JSON lines (*.jsonl)',
        'de': 'JSON-Zeilen (*.jsonl)'},
    'Text (*.txt)': {
        'en': 'Text (*.txt)',
        'de': 'Text (*.txt)'},
    'Running: {run} ({workspace})': {
        'en': 'Running: {run} ({workspace})',
        'de': 'Läuft: {run} ({workspace})'},
    'Session: {name} ({status})': {
        'en': 'Session: {name} ({status})',
        'de': 'Sitzung: {name} ({status})'},
    'Project: {name} (every run)': {
        'en': 'Project: {name} (every run)',
        'de': 'Projekt: {name} (alle Läufe)'},
    'Not exported': {
        'en': 'Not exported',
        'de': 'Nicht exportiert'},
    'Cannot write {path}: {error}': {
        'en': 'Cannot write {path}: {error}',
        'de': '{path} kann nicht geschrieben werden: {error}'},
    'This sandbox-ai has no activity timeline yet; update it with: sandbox-ai update': {
        'en': 'This sandbox-ai has no activity timeline yet; update it with: sandbox-ai update',
        'de': 'Dieses sandbox-ai hat noch keine Aktivitäts-Zeitleiste; aktualisieren Sie es mit: sandbox-ai update'},
    'a VPN profile (sandbox-ai vpn list)': {
        'en': 'a VPN profile (sandbox-ai vpn list)',
        'de': 'ein VPN-Profil (sandbox-ai vpn list)'},
    'an LLM server (sandbox-ai llm list)': {
        'en': 'an LLM server (sandbox-ai llm list)',
        'de': 'ein LLM-Server (sandbox-ai llm list)'},
    'an MCP server (sandbox-ai mcp list)': {
        'en': 'an MCP server (sandbox-ai mcp list)',
        'de': 'ein MCP-Server (sandbox-ai mcp list)'},
    'a folder': {
        'en': 'a folder',
        'de': 'ein Ordner'},
    'a GPU: nvidia, dri or rocm': {
        'en': 'a GPU: nvidia, dri or rocm',
        'de': 'eine GPU: nvidia, dri oder rocm'},
    'a value': {
        'en': 'a value',
        'de': 'ein Wert'},
    'LLM server {name}: its address and port only': {
        'en': 'LLM server {name}: its address and port only',
        'de': 'LLM-Server {name}: nur seine Adresse und sein Port'},
    'Rulesets allow, ask or deny each request and tool call ({count})': {
        'en': 'Rulesets allow, ask or deny each request and tool call ({count})',
        'de': 'Regelwerke erlauben jede Anfrage und jeden Werkzeugaufruf, fragen nach oder lehnen ab ({count})'},
    # == the board: a model server of the local network past Tor (--vpn-bypass-tcp) ==
    'Reach {target} past Tor…': {
        'en': 'Reach {target} past Tor…',
        'de': '{target} an Tor vorbei erreichen…'},
    'Reach {target} past Tor': {
        'en': 'Reach {target} past Tor',
        'de': '{target} an Tor vorbei erreichen'},
    'Past Tor': {
        'en': 'Past Tor',
        'de': 'An Tor vorbei'},
    'Reach {target} directly, past Tor? Only this address and port of your network: the rest of your network stays closed, everything else still goes through Tor, and the connection proxy still checks and logs it. Whatever listens there (an LLM server, your machine) could reach the internet from your own address.': {
        'en': 'Reach {target} directly, past Tor? Only this address and port of your network: the rest of your network stays closed, everything else still goes through Tor, and the connection proxy still checks and logs it. Whatever listens there (an LLM server, your machine) could reach the internet from your own address.',
        'de': '{target} direkt erreichen, an Tor vorbei? Nur diese Adresse und dieser Port Ihres Netzes: der Rest Ihres Netzes bleibt zu, alles andere geht weiter durch Tor, und der Verbindungs-Proxy prüft und protokolliert die Verbindung weiterhin. Was dort lauscht (ein LLM-Server, Ihr Rechner), könnte das Internet von Ihrer eigenen Adresse aus erreichen.'},
    # == the board: Clone (this setup as a new project or a new session) ==
    'Clone': {
        'en': 'Clone',
        'de': 'Klonen'},
    'This setup as a new project (another folder) or as a new session': {
        'en': 'This setup as a new project (another folder) or as a new session',
        'de': 'Dieses Setup als neues Projekt (anderer Ordner) oder als neue Sitzung'},
    'As a new project…': {
        'en': 'As a new project…',
        'de': 'Als neues Projekt…'},
    'As a new session': {
        'en': 'As a new session',
        'de': 'Als neue Sitzung'},
    'Folder of the new project': {
        'en': 'Folder of the new project',
        'de': 'Ordner des neuen Projekts'},
    "Choose another folder than this project's.": {
        'en': "Choose another folder than this project's.",
        'de': 'Wählen Sie einen anderen Ordner als den dieses Projekts.'},
    '{path} has a project file already: open it instead (Open project folder…).': {
        'en': '{path} has a project file already: open it instead (Open project folder…).',
        'de': '{path} hat schon eine Projektdatei: Öffnen Sie ihn stattdessen (Projektordner öffnen…).'},
    'A clone of {old}: Apply writes .sandbox-ai.json into {new}.': {
        'en': 'A clone of {old}: Apply writes .sandbox-ai.json into {new}.',
        'de': 'Ein Klon von {old}: Übernehmen schreibt .sandbox-ai.json nach {new}.'},
    'A clone of this board: Apply writes .sandbox-ai.json into {new}.': {
        'en': 'A clone of this board: Apply writes .sandbox-ai.json into {new}.',
        'de': 'Ein Klon dieses Boards: Übernehmen schreibt .sandbox-ai.json nach {new}.'},
    'Press Start: this setup starts as the new session {name} (or under the name you type).': {
        'en': 'Press Start: this setup starts as the new session {name} (or under the name you type).',
        'de': 'Drücken Sie Start: Dieses Setup startet als neue Sitzung {name} (oder unter dem Namen, den Sie eintippen).'},
    # == the preset gallery: its categories on the left, above the description ==
    'Categories': {
        'en': 'Categories',
        'de': 'Kategorien'},
    # == status lines and refusals: marked and copied (widgets.ElidedLabel, show_text_window) ==
    'Whole text': {
        'en': 'Whole text',
        'de': 'Ganzer Text'},
    'Show the whole text…': {
        'en': 'Show the whole text…',
        'de': 'Ganzen Text zeigen…'},
    'Approvals and rules': {
        'en': 'Approvals and rules',
        'de': 'Freigaben und Regeln'},
    # == the Files page's file manager: "..", drag and drop, the editor (file_editor.py), the context menu, the clipboard, Properties (file_properties.py) ==
    'Careful: this text holds invisible, direction-changing or control characters (the first: U+{code} at character {at}); what is shown may differ from what tools read. The hex editor shows every byte.': {
        'en': 'Careful: this text holds invisible, direction-changing or control characters (the first: U+{code} at character {at}); what is shown may differ from what tools read. The hex editor shows every byte.',
        'de': 'Vorsicht: Dieser Text enthält unsichtbare, richtungsändernde oder Steuerzeichen (das erste: U+{code} bei Zeichen {at}); was angezeigt wird, kann von dem abweichen, was Werkzeuge lesen. Der Hex-Editor zeigt jedes Byte.'},
    'Bytes of the file': {
        'en': 'Bytes of the file',
        'de': 'Bytes der Datei'},
    'Text of the file': {
        'en': 'Text of the file',
        'de': 'Text der Datei'},
    'Text': {
        'en': 'Text',
        'de': 'Text'},
    'Show the file as text (UTF-8)': {
        'en': 'Show the file as text (UTF-8)',
        'de': 'Die Datei als Text zeigen (UTF-8)'},
    'Hex': {
        'en': 'Hex',
        'de': 'Hex'},
    "Show the file's bytes (hex editor)": {
        'en': "Show the file's bytes (hex editor)",
        'de': 'Die Bytes der Datei zeigen (Hex-Editor)'},
    'Wrap lines': {
        'en': 'Wrap lines',
        'de': 'Zeilen umbrechen'},
    'Save ({shortcut})': {
        'en': 'Save ({shortcut})',
        'de': 'Speichern ({shortcut})'},
    'Write the file back (asks first if it changed on disk meanwhile)': {
        'en': 'Write the file back (asks first if it changed on disk meanwhile)',
        'de': 'Die Datei zurückschreiben (fragt zuerst, wenn sie sich inzwischen auf der Platte geändert hat)'},
    'Read the file again from disk': {
        'en': 'Read the file again from disk',
        'de': 'Die Datei erneut von der Platte lesen'},
    'Saved {name} ({size}).': {
        'en': 'Saved {name} ({size}).',
        'de': '{name} gespeichert ({size}).'},
    'Saved {name} ({size}); what was changed while it was saved is not saved yet.': {
        'en': 'Saved {name} ({size}); what was changed while it was saved is not saved yet.',
        'de': '{name} gespeichert ({size}); was während des Speicherns geändert wurde, ist noch nicht gespeichert.'},
    '{name} (read-only)': {
        'en': '{name} (read-only)',
        'de': '{name} (schreibgeschützt)'},
    'Cannot open {name}: {error}': {
        'en': 'Cannot open {name}: {error}',
        'de': '{name} lässt sich nicht öffnen: {error}'},
    'Only the first {shown} of {size} are shown; a file this big is not changed here.': {
        'en': 'Only the first {shown} of {size} are shown; a file this big is not changed here.',
        'de': 'Nur die ersten {shown} von {size} werden gezeigt; eine so große Datei wird hier nicht geändert.'},
    'Not text (UTF-8 without NUL bytes, at most {size}): shown in the hex editor.': {
        'en': 'Not text (UTF-8 without NUL bytes, at most {size}): shown in the hex editor.',
        'de': 'Kein Text (UTF-8 ohne NUL-Bytes, höchstens {size}): im Hex-Editor gezeigt.'},
    'Line {line}, column {column}': {
        'en': 'Line {line}, column {column}',
        'de': 'Zeile {line}, Spalte {column}'},
    'Replace the changed file?': {
        'en': 'Replace the changed file?',
        'de': 'Die geänderte Datei ersetzen?'},
    '{name} changed on disk since it was opened here (the agent or another program wrote it). Replace it with what is shown here? Reload shows what is on disk now.': {
        'en': '{name} changed on disk since it was opened here (the agent or another program wrote it). Replace it with what is shown here? Reload shows what is on disk now.',
        'de': '{name} hat sich auf der Platte geändert, seit die Datei hier geöffnet wurde (der Agent oder ein anderes Programm hat sie geschrieben). Durch das hier Gezeigte ersetzen? Neu laden zeigt, was jetzt auf der Platte steht.'},
    'Not saved: {name} changed on disk meanwhile.': {
        'en': 'Not saved: {name} changed on disk meanwhile.',
        'de': 'Nicht gespeichert: {name} hat sich inzwischen auf der Platte geändert.'},
    'Not saved: {error}': {
        'en': 'Not saved: {error}',
        'de': 'Nicht gespeichert: {error}'},
    'Discard changes?': {
        'en': 'Discard changes?',
        'de': 'Änderungen verwerfen?'},
    '{name} has changes that are not saved. Close and discard them?': {
        'en': '{name} has changes that are not saved. Close and discard them?',
        'de': '{name} hat nicht gespeicherte Änderungen. Schließen und sie verwerfen?'},
    '{name} has changes that are not saved. Read it again from disk and discard them?': {
        'en': '{name} has changes that are not saved. Read it again from disk and discard them?',
        'de': '{name} hat nicht gespeicherte Änderungen. Erneut von der Platte lesen und sie verwerfen?'},
    '{name} – editor': {
        'en': '{name} – editor',
        'de': '{name} – Editor'},
    'This text has mixed line endings or characters the editor would change: it is shown read-only; the hex editor changes it byte by byte.': {
        'en': 'This text has mixed line endings or characters the editor would change: it is shown read-only; the hex editor changes it byte by byte.',
        'de': 'Dieser Text hat gemischte Zeilenenden oder Zeichen, die der Editor verändern würde: Er wird nur zum Lesen gezeigt; der Hex-Editor ändert ihn Byte für Byte.'},
    'Offset {offset} of {size} bytes': {
        'en': 'Offset {offset} of {size} bytes',
        'de': 'Position {offset} von {size} Bytes'},
    'Empty file': {
        'en': 'Empty file',
        'de': 'Leere Datei'},
    'These bytes are no text the editor can show unchanged (UTF-8 without NUL bytes, one kind of line ending).': {
        'en': 'These bytes are no text the editor can show unchanged (UTF-8 without NUL bytes, one kind of line ending).',
        'de': 'Diese Bytes sind kein Text, den der Editor unverändert zeigen kann (UTF-8 ohne NUL-Bytes, eine Art von Zeilenende).'},
    'Keep editing': {
        'en': 'Keep editing',
        'de': 'Weiter bearbeiten'},
    'Others': {
        'en': 'Others',
        'de': 'Andere'},
    'Read': {
        'en': 'Read',
        'de': 'Lesen'},
    'Write': {
        'en': 'Write',
        'de': 'Schreiben'},
    'Execute': {
        'en': 'Execute',
        'de': 'Ausführen'},
    'Setuid': {
        'en': 'Setuid',
        'de': 'Setuid'},
    'Setgid': {
        'en': 'Setgid',
        'de': 'Setgid'},
    'Sticky': {
        'en': 'Sticky',
        'de': 'Sticky'},
    '{size} ({bytes} bytes); files: {files}, folders: {folders}': {
        'en': '{size} ({bytes} bytes); files: {files}, folders: {folders}',
        'de': '{size} ({bytes} Bytes); Dateien: {files}, Ordner: {folders}'},
    '{count} items': {
        'en': '{count} items',
        'de': '{count} Einträge'},
    'Properties of {name}': {
        'en': 'Properties of {name}',
        'de': 'Eigenschaften von {name}'},
    'Compute size': {
        'en': 'Compute size',
        'de': 'Größe berechnen'},
    'Count what the folders hold (links are not followed; at most {count} entries)': {
        'en': 'Count what the folders hold (links are not followed; at most {count} entries)',
        'de': 'Zählen, was die Ordner enthalten (Links werden nicht verfolgt; höchstens {count} Einträge)'},
    'Apply': {
        'en': 'Apply',
        'de': 'Übernehmen'},
    'Set these permission bits': {
        'en': 'Set these permission bits',
        'de': 'Diese Berechtigungen setzen'},
    '{size} ({bytes} bytes)': {
        'en': '{size} ({bytes} bytes)',
        'de': '{size} ({bytes} Bytes)'},
    'at least {text}': {
        'en': 'at least {text}',
        'de': 'mindestens {text}'},
    'Mode {octal} ({text})': {
        'en': 'Mode {octal} ({text})',
        'de': 'Modus {octal} ({text})'},
    'Counting…': {
        'en': 'Counting…',
        'de': 'Wird gezählt…'},
    'A symbolic link has no permissions of its own; what it points to is not changed here.': {
        'en': 'A symbolic link has no permissions of its own; what it points to is not changed here.',
        'de': 'Ein symbolischer Link hat keine eigenen Berechtigungen; worauf er zeigt, wird hier nicht geändert.'},
    'The folder shown at the top of a pane is changed from the folder above it.': {
        'en': 'The folder shown at the top of a pane is changed from the folder above it.',
        'de': 'Der oberste Ordner eines Bereichs wird vom Ordner darüber aus geändert.'},
    "Set-user-ID, set-group-ID and sticky bits are never set in a sandbox's folder.": {
        'en': "Set-user-ID, set-group-ID and sticky bits are never set in a sandbox's folder.",
        'de': 'Set-User-ID-, Set-Group-ID- und Sticky-Bits werden im Ordner einer Sandbox nie gesetzt.'},
    'Close the window': {
        'en': 'Close the window',
        'de': 'Das Fenster schließen'},
    'Accessed': {
        'en': 'Accessed',
        'de': 'Zugegriffen'},
    'Status changed': {
        'en': 'Status changed',
        'de': 'Status geändert'},
    '{who}: {what}': {
        'en': '{who}: {what}',
        'de': '{who}: {what}'},
    'Give the items to you or one of your groups': {
        'en': 'Give the items to you or one of your groups',
        'de': 'Die Einträge Ihnen oder einer Ihrer Gruppen geben'},
    'folders: not counted yet': {
        'en': 'folders: not counted yet',
        'de': 'Ordner: noch nicht gezählt'},
    '{name} changed since it was opened.': {
        'en': '{name} changed since it was opened.',
        'de': '{name} hat sich geändert, seit die Datei geöffnet wurde.'},
    'Folders nested more than {count} deep are not counted.': {
        'en': 'Folders nested more than {count} deep are not counted.',
        'de': 'Ordner, die tiefer als {count} Ebenen verschachtelt sind, werden nicht gezählt.'},
    'copy': {
        'en': 'copy',
        'de': 'Kopie'},
    'copy {number}': {
        'en': 'copy {number}',
        'de': 'Kopie {number}'},
    'Drop: {rest}': {
        'en': 'Drop: {rest}',
        'de': 'Ablegen: {rest}'},
    'Drop: copy {count} item(s) into {folder}.': {
        'en': 'Drop: copy {count} item(s) into {folder}.',
        'de': 'Ablegen: {count} Einträge nach {folder} kopieren.'},
    'Drop: move {count} item(s) into {folder}.': {
        'en': 'Drop: move {count} item(s) into {folder}.',
        'de': 'Ablegen: {count} Einträge nach {folder} verschieben.'},
    'Drop: copy {count} item(s) into {folder} (with Shift: move).': {
        'en': 'Drop: copy {count} item(s) into {folder} (with Shift: move).',
        'de': 'Ablegen: {count} Einträge nach {folder} kopieren (mit Umschalt: verschieben).'},
    'Copied to the clipboard: {paths}': {
        'en': 'Copied to the clipboard: {paths}',
        'de': 'In die Zwischenablage kopiert: {paths}'},
    '{count} paths': {
        'en': '{count} paths',
        'de': '{count} Pfade'},
    'File actions': {
        'en': 'File actions',
        'de': 'Dateiaktionen'},
    'New folder…': {
        'en': 'New folder…',
        'de': 'Neuer Ordner…'},
    'Copy path': {
        'en': 'Copy path',
        'de': 'Pfad kopieren'},
    'Properties…': {
        'en': 'Properties…',
        'de': 'Eigenschaften…'},
    'Nothing to paste: copy or cut files first ({copy}, {cut}).': {
        'en': 'Nothing to paste: copy or cut files first ({copy}, {cut}).',
        'de': 'Nichts einzufügen: Kopieren Sie zuerst Dateien oder schneiden Sie sie aus ({copy}, {cut}).'},
    'Select a file first.': {
        'en': 'Select a file first.',
        'de': 'Wählen Sie zuerst eine Datei.'},
    '{name} is a folder.': {
        'en': '{name} is a folder.',
        'de': '{name} ist ein Ordner.'},
    'Open': {
        'en': 'Open',
        'de': 'Öffnen'},
    'View': {
        'en': 'View',
        'de': 'Ansehen'},
    'Edit': {
        'en': 'Edit',
        'de': 'Bearbeiten'},
    'Open with the hex editor': {
        'en': 'Open with the hex editor',
        'de': 'Mit dem Hex-Editor öffnen'},
    'Paste into {name}': {
        'en': 'Paste into {name}',
        'de': 'In {name} einfügen'},
    'Copy to the other pane': {
        'en': 'Copy to the other pane',
        'de': 'In den anderen Bereich kopieren'},
    'Move to the other pane': {
        'en': 'Move to the other pane',
        'de': 'In den anderen Bereich verschieben'},
    'Of the folder shown': {
        'en': 'Of the folder shown',
        'de': 'Des gezeigten Ordners'},
    '{count} item(s) cut: Paste ({shortcut}) moves them into the folder shown.': {
        'en': '{count} item(s) cut: Paste ({shortcut}) moves them into the folder shown.',
        'de': '{count} Einträge ausgeschnitten: Einfügen ({shortcut}) verschiebt sie in den gezeigten Ordner.'},
    '{count} item(s) copied: Paste ({shortcut}) copies them into the folder shown.': {
        'en': '{count} item(s) copied: Paste ({shortcut}) copies them into the folder shown.',
        'de': '{count} Einträge kopiert: Einfügen ({shortcut}) kopiert sie in den gezeigten Ordner.'},
    'They are in this folder already.': {
        'en': 'They are in this folder already.',
        'de': 'Sie sind schon in diesem Ordner.'},
    '{name}: too many copies here already.': {
        'en': '{name}: too many copies here already.',
        'de': '{name}: Hier gibt es schon zu viele Kopien.'},
    # == the Files page: find and replace in the editor, Save/Reload/Cancel, recent folders, free space, folder sizes ==
    'Find': {
        'en': 'Find',
        'de': 'Suchen'},
    'Previous': {
        'en': 'Previous',
        'de': 'Vorheriger'},
    'The match before (Shift+Enter, Shift+F3)': {
        'en': 'The match before (Shift+Enter, Shift+F3)',
        'de': 'Der Treffer davor (Umschalt+Enter, Umschalt+F3)'},
    'The next match (Enter, F3)': {
        'en': 'The next match (Enter, F3)',
        'de': 'Der nächste Treffer (Enter, F3)'},
    'Match case': {
        'en': 'Match case',
        'de': 'Groß-/Kleinschreibung beachten'},
    'Hex bytes': {
        'en': 'Hex bytes',
        'de': 'Hex-Bytes'},
    'Find the bytes typed as hex digits (e.g. 7f 45 4c 46); off: the text typed, as UTF-8': {
        'en': 'Find the bytes typed as hex digits (e.g. 7f 45 4c 46); off: the text typed, as UTF-8',
        'de': 'Die als Hex-Ziffern eingegebenen Bytes suchen (z. B. 7f 45 4c 46); aus: den eingegebenen Text, als UTF-8'},
    'Show the fields to replace what is found ({shortcut})': {
        'en': 'Show the fields to replace what is found ({shortcut})',
        'de': 'Die Felder zum Ersetzen des Gefundenen zeigen ({shortcut})'},
    'Close the find bar (Escape)': {
        'en': 'Close the find bar (Escape)',
        'de': 'Die Suchleiste schließen (Escape)'},
    'Replace with': {
        'en': 'Replace with',
        'de': 'Ersetzen durch'},
    'Replace the match shown and find the next one': {
        'en': 'Replace the match shown and find the next one',
        'de': 'Den gezeigten Treffer ersetzen und den nächsten suchen'},
    'Replace all': {
        'en': 'Replace all',
        'de': 'Alle ersetzen'},
    'Replace every match (one step to undo)': {
        'en': 'Replace every match (one step to undo)',
        'de': 'Jeden Treffer ersetzen (in einem Schritt rückgängig zu machen)'},
    "The hex editor never changes a file's size: replace in the text view.": {
        'en': "The hex editor never changes a file's size: replace in the text view.",
        'de': 'Der Hex-Editor ändert nie die Größe einer Datei: Ersetzen Sie in der Textansicht.'},
    'Read-only: nothing is replaced.': {
        'en': 'Read-only: nothing is replaced.',
        'de': 'Nur zum Lesen: Es wird nichts ersetzt.'},
    'No match': {
        'en': 'No match',
        'de': 'Kein Treffer'},
    '{index} of {count}': {
        'en': '{index} of {count}',
        'de': '{index} von {count}'},
    '{count} matches': {
        'en': '{count} matches',
        'de': '{count} Treffer'},
    'Not hex bytes: two hex digits per byte (e.g. 7f 45 4c 46)': {
        'en': 'Not hex bytes: two hex digits per byte (e.g. 7f 45 4c 46)',
        'de': 'Keine Hex-Bytes: zwei Hex-Ziffern pro Byte (z. B. 7f 45 4c 46)'},
    'Replaced {count}': {
        'en': 'Replaced {count}',
        'de': '{count} ersetzt'},
    'Find…': {
        'en': 'Find…',
        'de': 'Suchen…'},
    'Find and replace ({find}, {replace})': {
        'en': 'Find and replace ({find}, {replace})',
        'de': 'Suchen und Ersetzen ({find}, {replace})'},
    'Close without saving (asks first about changes not saved; Escape, {shortcut})': {
        'en': 'Close without saving (asks first about changes not saved; Escape, {shortcut})',
        'de': 'Ohne Speichern schließen (fragt zuerst nach nicht gespeicherten Änderungen; Escape, {shortcut})'},
    'Recent': {
        'en': 'Recent',
        'de': 'Zuletzt besucht'},
    'Folders visited recently in this pane, the latest first (Alt+Down)': {
        'en': 'Folders visited recently in this pane, the latest first (Alt+Down)',
        'de': 'Die zuletzt in diesem Bereich besuchten Ordner, der jüngste zuerst (Alt+Pfeil nach unten)'},
    'Recently visited folders': {
        'en': 'Recently visited folders',
        'de': 'Zuletzt besuchte Ordner'},
    'No folders visited yet': {
        'en': 'No folders visited yet',
        'de': 'Noch keine Ordner besucht'},
    '{path} is no longer in the list of folders.': {
        'en': '{path} is no longer in the list of folders.',
        'de': '{path} ist nicht mehr in der Liste der Ordner.'},
    "The sandboxes' folders could not be read ({error}): only the projects and folders chosen are listed. Refresh tries again.": {
        'en': "The sandboxes' folders could not be read ({error}): only the projects and folders chosen are listed. Refresh tries again.",
        'de': 'Die Ordner der Sandboxen konnten nicht gelesen werden ({error}): Nur die Projekte und gewählten Ordner sind aufgelistet. Neu laden versucht es erneut.'},
    'Free space': {
        'en': 'Free space',
        'de': 'Freier Speicherplatz'},
    '{free} free of {total}': {
        'en': '{free} free of {total}',
        'de': '{free} frei von {total}'},
    'Stop counting (what was counted so far is shown)': {
        'en': 'Stop counting (what was counted so far is shown)',
        'de': 'Das Zählen stoppen (das bis dahin Gezählte wird gezeigt)'},
    'Counting… {count} file(s) and folder(s), {size} so far': {
        'en': 'Counting… {count} file(s) and folder(s), {size} so far',
        'de': 'Wird gezählt… bisher {count} Dateien und Ordner, {size}'},
    'New file (Shift+F4)': {
        'en': 'New file (Shift+F4)',
        'de': 'Neue Datei (Umschalt+F4)'},
    'Create a new empty file in the active pane and open it in the editor': {
        'en': 'Create a new empty file in the active pane and open it in the editor',
        'de': 'Eine neue leere Datei im aktiven Bereich anlegen und im Editor öffnen'},
    'New file…': {
        'en': 'New file…',
        'de': 'Neue Datei…'},
    'New file': {
        'en': 'New file',
        'de': 'Neue Datei'},
    'Name of the new file in {folder}:': {
        'en': 'Name of the new file in {folder}:',
        'de': 'Name der neuen Datei in {folder}:'},
    'File {name} created.': {
        'en': 'File {name} created.',
        'de': 'Datei {name} angelegt.'},
    'This folder: Enter or a double click lists it again; drop or paste here to put things into it': {
        'en': 'This folder: Enter or a double click lists it again; drop or paste here to put things into it',
        'de': 'Dieser Ordner: Enter oder ein Doppelklick listet ihn neu; hier ablegen oder einfügen, um etwas hineinzulegen'},
    '{path} is the top of this pane: nothing above it is shown here.': {
        'en': '{path} is the top of this pane: nothing above it is shown here.',
        'de': '{path} ist der oberste Ordner dieses Bereichs: Nichts darüber wird hier gezeigt.'},
    'The folder above (Backspace, Alt+Up)': {
        'en': 'The folder above (Backspace, Alt+Up)',
        'de': 'Der Ordner darüber (Rücktaste, Alt+Pfeil nach oben)'},
    # == the Files page's Markdown viewer (markdown_view.py) ==
    'Edit the Markdown text (Markdown shows it rendered again)': {
        'en': 'Edit the Markdown text (Markdown shows it rendered again)',
        'de': 'Den Markdown-Text bearbeiten (Markdown zeigt ihn wieder gerendert)'},
    'Image not shown: {name} ({why})': {
        'en': 'Image not shown: {name} ({why})',
        'de': 'Bild nicht gezeigt: {name} ({why})'},
    'Link: {target}': {
        'en': 'Link: {target}',
        'de': 'Link: {target}'},
    'Markdown': {
        'en': 'Markdown',
        'de': 'Markdown'},
    'No heading {anchor} here.': {
        'en': 'No heading {anchor} here.',
        'de': 'Keine Überschrift {anchor} hier.'},
    'Not opened: {target} (web links open after a question, Markdown files of this folder in a viewer of their own).': {
        'en': 'Not opened: {target} (web links open after a question, Markdown files of this folder in a viewer of their own).',
        'de': 'Nicht geöffnet: {target} (Web-Links öffnen nach einer Rückfrage, Markdown-Dateien dieses Ordners in einem eigenen Viewer).'},
    'Not shown (more than {count} images): {name}': {
        'en': 'Not shown (more than {count} images): {name}',
        'de': 'Nicht gezeigt (mehr als {count} Bilder): {name}'},
    'Not shown (outside the folder): {name}': {
        'en': 'Not shown (outside the folder): {name}',
        'de': 'Nicht gezeigt (außerhalb des Ordners): {name}'},
    'Not text (UTF-8 without NUL bytes, at most {size}): it cannot be shown as Markdown; shown in the hex editor.': {
        'en': 'Not text (UTF-8 without NUL bytes, at most {size}): it cannot be shown as Markdown; shown in the hex editor.',
        'de': 'Kein Text (UTF-8 ohne NUL-Bytes, höchstens {size}): Er lässt sich nicht als Markdown zeigen; im Hex-Editor gezeigt.'},
    'Open the link?': {
        'en': 'Open the link?',
        'de': 'Den Link öffnen?'},
    'Outline': {
        'en': 'Outline',
        'de': 'Gliederung'},
    'Preview': {
        'en': 'Preview',
        'de': 'Vorschau'},
    'Remote image, not loaded: {url}': {
        'en': 'Remote image, not loaded: {url}',
        'de': 'Entferntes Bild, nicht geladen: {url}'},
    'Replace in the text: Edit.': {
        'en': 'Replace in the text: Edit.',
        'de': 'Im Text ersetzen: Bearbeiten.'},
    'Show the file rendered as Markdown': {
        'en': 'Show the file rendered as Markdown',
        'de': 'Die Datei als gerendertes Markdown zeigen'},
    'The Markdown rendered beside the text, as you type': {
        'en': 'The Markdown rendered beside the text, as you type',
        'de': 'Das gerenderte Markdown neben dem Text, während Sie tippen'},
    'The file rendered as Markdown': {
        'en': 'The file rendered as Markdown',
        'de': 'Die Datei als gerendertes Markdown'},
    'The headings: a click shows that part': {
        'en': 'The headings: a click shows that part',
        'de': 'Die Überschriften: Ein Klick zeigt diesen Teil'},
    'View as Markdown': {
        'en': 'View as Markdown',
        'de': 'Als Markdown ansehen'},
    'not an image': {
        'en': 'not an image',
        'de': 'kein Bild'},
    'not found': {
        'en': 'not found',
        'de': 'nicht gefunden'},
    'not shown': {
        'en': 'not shown',
        'de': 'nicht gezeigt'},
    'too big': {
        'en': 'too big',
        'de': 'zu groß'},
    'refers to other files': {
        'en': 'refers to other files',
        'de': 'verweist auf andere Dateien'},
    # == The Markdown viewer's additions from the axross-markdown review (docs/AXROSS_MARKDOWN_REVIEW.md) ==
    'Open this address in your web browser? Links in a file can lead anywhere; this one is in {name}.\n\n{address}\n\nHost: {host}': {
        'en': 'Open this address in your web browser? Links in a file can lead anywhere; this one is in {name}.\n\n{address}\n\nHost: {host}',
        'de': 'Diese Adresse in Ihrem Webbrowser öffnen? Links in einer Datei können überallhin führen; dieser steht in {name}.\n\n{address}\n\nHost: {host}'},
    'The link in the file reads: {text}': {
        'en': 'The link in the file reads: {text}',
        'de': 'Der Link in der Datei lautet: {text}'},
    '… ({count} characters)': {
        'en': '… ({count} characters)',
        'de': '… ({count} Zeichen)'},
    'Not opened: {target} is no valid web address.': {
        'en': 'Not opened: {target} is no valid web address.',
        'de': 'Nicht geöffnet: {target} ist keine gültige Webadresse.'},
    'draws too much': {
        'en': 'draws too much',
        'de': 'zeichnet zu viel'},
    'Copy code block': {
        'en': 'Copy code block',
        'de': 'Codeblock kopieren'},
    'alert|Note': {
        'en': 'alert|Note',
        'de': 'Hinweis'},
    'alert|Tip': {
        'en': 'alert|Tip',
        'de': 'Tipp'},
    'alert|Important': {
        'en': 'alert|Important',
        'de': 'Wichtig'},
    'alert|Warning': {
        'en': 'alert|Warning',
        'de': 'Warnung'},
    'alert|Caution': {
        'en': 'alert|Caution',
        'de': 'Vorsicht'},
    'a line of more than {count} characters without a space': {
        'en': 'a line of more than {count} characters without a space',
        'de': 'eine Zeile mit mehr als {count} Zeichen ohne Leerzeichen'},
    'lists of more than {count} items': {
        'en': 'lists of more than {count} items',
        'de': 'Listen mit mehr als {count} Einträgen'},
    'tables of more than {count} rows': {
        'en': 'tables of more than {count} rows',
        'de': 'Tabellen mit mehr als {count} Zeilen'},
    'Only the first {count} of {total} lines are rendered: more would hold up the window ({why}). The text shows them all.': {
        'en': 'Only the first {count} of {total} lines are rendered: more would hold up the window ({why}). The text shows them all.',
        'de': 'Nur die ersten {count} von {total} Zeilen werden gerendert: mehr würde das Fenster aufhalten ({why}). Der Text zeigt sie alle.'},
    'Lines are not wrapped: a line of more than {count} characters without a space would hold up the window.': {
        'en': 'Lines are not wrapped: a line of more than {count} characters without a space would hold up the window.',
        'de': 'Zeilen werden nicht umbrochen: eine Zeile mit mehr als {count} Zeichen ohne Leerzeichen würde das Fenster aufhalten.'},
    # == the Files page: Copy relative path, Copy path in the sandbox, quoted for the shell ==
    'Copy relative path': {
        'en': 'Copy relative path',
        'de': 'Relativen Pfad kopieren'},
    "Relative to the sandbox's folder (its workspace: the agent's /work, or its HOME)": {
        'en': "Relative to the sandbox's folder (its workspace: the agent's /work, or its HOME)",
        'de': 'Relativ zum Ordner der Sandbox (ihrem Arbeitsordner: /work des Agenten, oder ihrem HOME)'},
    'Copy path in the sandbox': {
        'en': 'Copy path in the sandbox',
        'de': 'Pfad in der Sandbox kopieren'},
    'The path as the agent sees it (/work/…, its HOME /root/…)': {
        'en': 'The path as the agent sees it (/work/…, its HOME /root/…)',
        'de': 'Der Pfad, wie der Agent ihn sieht (/work/…, sein HOME /root/…)'},
    'Only for a folder of a running sandbox or session': {
        'en': 'Only for a folder of a running sandbox or session',
        'de': 'Nur für einen Ordner einer laufenden Sandbox oder Sitzung'},
    'Copy quoted for the shell': {
        'en': 'Copy quoted for the shell',
        'de': 'Für die Shell maskiert kopieren'},
    'Relative path': {
        'en': 'Relative path',
        'de': 'Relativer Pfad'},
    'Path in the sandbox': {
        'en': 'Path in the sandbox',
        'de': 'Pfad in der Sandbox'},
    'Not in a running sandbox or session: there is no path in the sandbox for it.': {
        'en': 'Not in a running sandbox or session: there is no path in the sandbox for it.',
        'de': 'Nicht in einer laufenden Sandbox oder Sitzung: Es gibt keinen Pfad in der Sandbox dafür.'},
    # == the Files page: remote systems over SSH and SFTP (remote.py) ==
    'A name with a line break or a NUL byte is not sent to a remote system: {name}': {
        'en': 'A name with a line break or a NUL byte is not sent to a remote system: {name}',
        'de': 'Ein Name mit einem Zeilenumbruch oder einem NUL-Byte wird nicht an ein entferntes System geschickt: {name}'},
    'A remote folder has no local descriptor.': {
        'en': 'A remote folder has no local descriptor.',
        'de': 'Ein entfernter Ordner hat keinen lokalen Deskriptor.'},
    'Connect to (user@host, host:port, or a host below). Keys and your ssh-agent only: no password is asked for or kept.': {
        'en': 'Connect to (user@host, host:port, or a host below). Keys and your ssh-agent only: no password is asked for or kept.',
        'de': 'Verbinden mit (user@host, host:port oder einem Host unten). Nur Schlüssel und Ihr ssh-agent: Kein Passwort wird abgefragt oder gespeichert.'},
    'Connected to {host}.': {
        'en': 'Connected to {host}.',
        'de': 'Mit {host} verbunden.'},
    'Connecting to {host}…': {
        'en': 'Connecting to {host}…',
        'de': 'Verbindung mit {host}…'},
    'Could not read the host keys of {host}: {error}': {
        'en': 'Could not read the host keys of {host}: {error}',
        'de': 'Die Host-Schlüssel von {host} ließen sich nicht lesen: {error}'},
    'Folders nested more than {count} deep are not deleted here.': {
        'en': 'Folders nested more than {count} deep are not deleted here.',
        'de': 'Mehr als {count} Ebenen tief verschachtelte Ordner werden hier nicht gelöscht.'},
    'Host key changed': {
        'en': 'Host key changed',
        'de': 'Host-Schlüssel geändert'},
    'No connection to {host}: {error}': {
        'en': 'No connection to {host}: {error}',
        'de': 'Keine Verbindung zu {host}: {error}'},
    'Not a port: {port}': {
        'en': 'Not a port: {port}',
        'de': 'Kein Port: {port}'},
    'Not a remote system: {target} (user@host, host or host:port)': {
        'en': 'Not a remote system: {target} (user@host, host or host:port)',
        'de': 'Kein entferntes System: {target} (user@host, host oder host:port)'},
    "Not connected: {host}'s keys were not trusted.": {
        'en': "Not connected: {host}'s keys were not trusted.",
        'de': 'Nicht verbunden: Den Schlüsseln von {host} wurde nicht vertraut.'},
    'Open a terminal': {
        'en': 'Open a terminal',
        'de': 'Ein Terminal öffnen'},
    'Owners are not changed on a remote system from here.': {
        'en': 'Owners are not changed on a remote system from here.',
        'de': 'Besitzer werden auf einem entfernten System nicht von hier aus geändert.'},
    'Remote system': {
        'en': 'Remote system',
        'de': 'Entferntes System'},
    'Sandboxes on this machine': {
        'en': 'Sandboxes on this machine',
        'de': 'Sandboxen auf diesem Rechner'},
    'Remote systems': {
        'en': 'Remote systems',
        'de': 'Entfernte Systeme'},
    'Sandboxes from:': {
        'en': 'Sandboxes from:',
        'de': 'Sandboxen von:'},
    "Whose sandboxes the left pane offers: of all hosts, of this machine or of one of sandbox-ai's hosts (their folders over SSH)": {
        'en': "Whose sandboxes the left pane offers: of all hosts, of this machine or of one of sandbox-ai's hosts (their folders over SSH)",
        'de': 'Wessen Sandboxen der linke Bereich anbietet: die aller Hosts, dieses Rechners oder eines Hosts von sandbox-ai (ihre Ordner über SSH)'},
    'no answer within {seconds} s': {
        'en': 'no answer within {seconds} s',
        'de': 'keine Antwort binnen {seconds} s'},
    "A sandbox's folder on {host}: its files over SSH and SFTP; they count as an agent's": {
        'en': "A sandbox's folder on {host}: its files over SSH and SFTP; they count as an agent's",
        'de': 'Ordner einer Sandbox auf {host}: ihre Dateien über SSH und SFTP; sie gelten als die eines Agenten'},
    '{host}: {folder}': {
        'en': '{host}: {folder}',
        'de': '{host}: {folder}'},
    '{host}: its sandboxes are not available ({why})': {
        'en': '{host}: its sandboxes are not available ({why})',
        'de': '{host}: seine Sandboxen sind nicht verfügbar ({why})'},
    '{host}: reading its sandboxes…': {
        'en': '{host}: reading its sandboxes…',
        'de': '{host}: seine Sandboxen werden gelesen…'},
    '{host}: no sandbox runs or is kept there': {
        'en': '{host}: no sandbox runs or is kept there',
        'de': '{host}: dort läuft keine Sandbox und keine ist aufbewahrt'},
    'Sandboxes on {host}': {
        'en': 'Sandboxes on {host}',
        'de': 'Sandboxen auf {host}'},
    'Remote system {name}': {
        'en': 'Remote system {name}',
        'de': 'Entferntes System {name}'},
    'Run this in a terminal: {command}': {
        'en': 'Run this in a terminal: {command}',
        'de': 'Führen Sie dies in einem Terminal aus: {command}'},
    'SSH…': {
        'en': 'SSH…',
        'de': 'SSH…'},
    'The connection to {host} ended.': {
        'en': 'The connection to {host} ended.',
        'de': 'Die Verbindung zu {host} ist beendet.'},
    'The connection to {host} has ended; SSH… connects again.': {
        'en': 'The connection to {host} has ended; SSH… connects again.',
        'de': 'Die Verbindung zu {host} ist beendet; SSH… verbindet erneut.'},
    'The folder shown at the top of a pane is not deleted here.': {
        'en': 'The folder shown at the top of a pane is not deleted here.',
        'de': 'Der oberste Ordner eines Bereichs wird hier nicht gelöscht.'},
    'The host key of {host} is not the one you trusted before: someone may be in between. Nothing is sent; check the key with whoever runs it.': {
        'en': 'The host key of {host} is not the one you trusted before: someone may be in between. Nothing is sent; check the key with whoever runs it.',
        'de': 'Der Host-Schlüssel von {host} ist nicht der, dem Sie zuvor vertraut haben: Jemand könnte dazwischen sein. Es wird nichts gesendet; prüfen Sie den Schlüssel mit dem Betreiber.'},
    'The remote system does not speak SFTP.': {
        'en': 'The remote system does not speak SFTP.',
        'de': 'Das entfernte System spricht kein SFTP.'},
    'The remote system sent a damaged answer.': {
        'en': 'The remote system sent a damaged answer.',
        'de': 'Das entfernte System hat eine beschädigte Antwort geschickt.'},
    'This SFTP server cannot replace a file in one step.': {
        'en': 'This SFTP server cannot replace a file in one step.',
        'de': 'Dieser SFTP-Server kann eine Datei nicht in einem Schritt ersetzen.'},
    'This SFTP server does not tell its free space.': {
        'en': 'This SFTP server does not tell its free space.',
        'de': 'Dieser SFTP-Server nennt seinen freien Speicherplatz nicht.'},
    'Trust and connect': {
        'en': 'Trust and connect',
        'de': 'Vertrauen und verbinden'},
    'Trust this host?': {
        'en': 'Trust this host?',
        'de': 'Diesem Host vertrauen?'},
    'Unlock your key?': {
        'en': 'Unlock your key?',
        'de': 'Ihren Schlüssel entsperren?'},
    'ssh could not be started: {error}': {
        'en': 'ssh could not be started: {error}',
        'de': 'ssh ließ sich nicht starten: {error}'},
    'symbolic link to {target}; not copied': {
        'en': 'symbolic link to {target}; not copied',
        'de': 'symbolischer Link auf {target}; nicht kopiert'},
    'symbolic link; not copied': {
        'en': 'symbolic link; not copied',
        'de': 'symbolischer Link; nicht kopiert'},
    'the connection ended': {
        'en': 'the connection ended',
        'de': 'die Verbindung ist beendet'},
    '{error}\n\nOpen a terminal with ssh to {host}? There you can enter a passphrase (or run ssh-add to keep the key in your agent); then connect again with SSH….': {
        'en': '{error}\n\nOpen a terminal with ssh to {host}? There you can enter a passphrase (or run ssh-add to keep the key in your agent); then connect again with SSH….',
        'de': '{error}\n\nEin Terminal mit ssh zu {host} öffnen? Dort können Sie eine Passphrase eingeben (oder ssh-add ausführen, um den Schlüssel in Ihrem Agenten zu halten); verbinden Sie danach erneut mit SSH….'},
    '{host} did not answer within {seconds} s; the connection was ended.': {
        'en': '{host} did not answer within {seconds} s; the connection was ended.',
        'de': '{host} hat nicht innerhalb von {seconds} s geantwortet; die Verbindung wurde beendet.'},
    '{host} did not let you in with a key at hand ({error}). A key with a passphrase must be unlocked in your ssh-agent (ssh-add); passwords are not asked for here.': {
        'en': '{host} did not let you in with a key at hand ({error}). A key with a passphrase must be unlocked in your ssh-agent (ssh-add); passwords are not asked for here.',
        'de': '{host} hat Sie mit keinem verfügbaren Schlüssel hereingelassen ({error}). Ein Schlüssel mit Passphrase muss in Ihrem ssh-agent entsperrt sein (ssh-add); Passwörter werden hier nicht abgefragt.'},
    '{host} is not among your known hosts.': {
        'en': '{host} is not among your known hosts.',
        'de': '{host} ist nicht unter Ihren bekannten Hosts.'},
    '{host} is not among your known hosts. It shows these keys:\n\n{keys}\n\nCompare them with what whoever runs it tells you (ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub there). Trust them and connect?': {
        'en': '{host} is not among your known hosts. It shows these keys:\n\n{keys}\n\nCompare them with what whoever runs it tells you (ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub there). Trust them and connect?',
        'de': '{host} ist nicht unter Ihren bekannten Hosts. Er zeigt diese Schlüssel:\n\n{keys}\n\nVergleichen Sie sie mit dem, was Ihnen der Betreiber sagt (dort ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub). Ihnen vertrauen und verbinden?'},
    '{host} offered no host key.': {
        'en': '{host} offered no host key.',
        'de': '{host} hat keinen Host-Schlüssel angeboten.'},
    '{name} (sandbox-ai host, {target})': {
        'en': '{name} (sandbox-ai host, {target})',
        'de': '{name} (sandbox-ai-Host, {target})'},
    '{name} (~/.ssh/config)': {
        'en': '{name} (~/.ssh/config)',
        'de': '{name} (~/.ssh/config)'},
    '{name} changed on disk since it was opened.': {
        'en': '{name} changed on disk since it was opened.',
        'de': '{name} hat sich seit dem Öffnen auf der Platte geändert.'},
    '{name} exists there and is not a folder.': {
        'en': '{name} exists there and is not a folder.',
        'de': '{name} existiert dort und ist kein Ordner.'},
    # == the Files page: a remote system's steps off the GUI thread (root_job, on_root) ==
    'Cancelled: the connection to {host} was ended; SSH… connects again.': {
        'en': 'Cancelled: the connection to {host} was ended; SSH… connects again.',
        'de': 'Abgebrochen: Die Verbindung zu {host} wurde beendet; SSH… verbindet erneut.'},
    'Changing the permissions of {count} item(s)…': {
        'en': 'Changing the permissions of {count} item(s)…',
        'de': 'Berechtigungen von {count} Einträgen werden geändert…'},
    'Creating the file {name}…': {
        'en': 'Creating the file {name}…',
        'de': 'Datei {name} wird angelegt…'},
    'Creating the folder {name}…': {
        'en': 'Creating the folder {name}…',
        'de': 'Ordner {name} wird angelegt…'},
    'Looking for what already exists in {target}…': {
        'en': 'Looking for what already exists in {target}…',
        'de': 'Es wird gesucht, was es in {target} schon gibt…'},
    'Not read yet: open Properties again in a moment.': {
        'en': 'Not read yet: open Properties again in a moment.',
        'de': 'Noch nicht gelesen: Öffnen Sie Eigenschaften gleich noch einmal.'},
    'Renaming {name}…': {
        'en': 'Renaming {name}…',
        'de': '{name} wird umbenannt…'},
    # -- the file manager, review pass 1: a staging folder swapped, a file you may not write --
    'The folder the copy was staged in was replaced while it was filled (by a link to another folder?); nothing was copied from it.': {
        'en': 'The folder the copy was staged in was replaced while it was filled (by a link to another folder?); nothing was copied from it.',
        'de': 'Der Ordner, in dem die Kopie zwischengelagert wurde, wurde ersetzt, während er gefüllt wurde (durch einen Link auf einen anderen Ordner?); nichts wurde daraus kopiert.'},
    '{name} is read-only for you (its permissions or its owner): it was not written. Change its permissions first.': {
        'en': '{name} is read-only for you (its permissions or its owner): it was not written. Change its permissions first.',
        'de': '{name} ist für Sie schreibgeschützt (durch seine Rechte oder seinen Besitzer): Es wurde nicht geschrieben. Ändern Sie zuerst seine Rechte.'},
    # -- the file manager, review pass 19: a remote file nobody may write, a file gone while edited, a move kept --
    '{name} is read-only (its permissions): it was not written. Change its permissions first.': {
        'en': '{name} is read-only (its permissions): it was not written. Change its permissions first.',
        'de': '{name} ist schreibgeschützt (durch seine Rechte): Es wurde nicht geschrieben. Ändern Sie zuerst seine '
              'Rechte.'},
    '{name} is no longer there: it was removed, renamed or moved since it was opened.': {
        'en': '{name} is no longer there: it was removed, renamed or moved since it was opened.',
        'de': '{name} ist nicht mehr da: Es wurde gelöscht, umbenannt oder verschoben, seit es geöffnet wurde.'},
    'Save as a new file?': {
        'en': 'Save as a new file?',
        'de': 'Als neue Datei speichern?'},
    '{name} is no longer there: it was removed, renamed or moved since it was opened here. Save what is shown as a new '
    'file {name} where it was?': {
        'en': '{name} is no longer there: it was removed, renamed or moved since it was opened here. Save what is shown '
              'as a new file {name} where it was?',
        'de': '{name} ist nicht mehr da: Es wurde gelöscht, umbenannt oder verschoben, seit es hier geöffnet wurde. Das '
              'Gezeigte als neue Datei {name} dort speichern, wo es war?'},
    'Save as a new file': {
        'en': 'Save as a new file',
        'de': 'Als neue Datei speichern'},
    '{size} copied, the source kept (files: {files}, folders: {folders})': {
        'en': '{size} copied, the source kept (files: {files}, folders: {folders})',
        'de': '{size} kopiert, die Quelle blieb erhalten (Dateien: {files}, Ordner: {folders})'},
    # -- the file manager, review pass 2 --
    '{name} is on a read-only file system: it was not written.': {
        'en': '{name} is on a read-only file system: it was not written.',
        'de': '{name} liegt auf einem schreibgeschützten Dateisystem: Es wurde nicht geschrieben.'},
    '{name} cannot be saved through a temporary file: you may not write its folder. It can be written in place.': {
        'en': '{name} cannot be saved through a temporary file: you may not write its folder. It can be written in place.',
        'de': '{name} kann nicht über eine temporäre Datei gespeichert werden: Sie dürfen in seinen Ordner nicht schreiben. Die Datei selbst kann überschrieben werden.'},
    '{name} has other names (hard links): it is not written in place.': {
        'en': '{name} has other names (hard links): it is not written in place.',
        'de': '{name} hat weitere Namen (harte Links): Die Datei wird nicht direkt überschrieben.'},
    'Write the file in place?': {
        'en': 'Write the file in place?',
        'de': 'Die Datei direkt überschreiben?'},
    '{name} is in a folder you may not write: it cannot be saved through a temporary file renamed over it. Write the file itself? That is not done in one step - if it is cut short (a crash, a full disk), the file is left half written.': {
        'en': '{name} is in a folder you may not write: it cannot be saved through a temporary file renamed over it. Write the file itself? That is not done in one step - if it is cut short (a crash, a full disk), the file is left half written.',
        'de': '{name} liegt in einem Ordner, in den Sie nicht schreiben dürfen: Es kann nicht über eine temporäre Datei gespeichert werden, die an seine Stelle tritt. Die Datei selbst überschreiben? Das geschieht nicht in einem Schritt - wird es unterbrochen (ein Absturz, eine volle Platte), bleibt die Datei halb geschrieben.'},
    'Write in place': {
        'en': 'Write in place',
        'de': 'Direkt überschreiben'},
    'The folders got the execute (search) bit wherever they may be read ({mode}): a mode for files and folders at once.': {
        'en': 'The folders got the execute (search) bit wherever they may be read ({mode}): a mode for files and folders at once.',
        'de': 'Die Ordner haben das Ausführen-Bit (Durchsuchen) bekommen, wo sie gelesen werden dürfen ({mode}): ein Modus für Dateien und Ordner zugleich.'},
    '{name} could not be renamed and is named {temporary} now.': {
        'en': '{name} could not be renamed and is named {temporary} now.',
        'de': '{name} konnte nicht umbenannt werden und heißt jetzt {temporary}.'},
    'A temporary file may have been left there: {path} (it holds what was sent so far and can be deleted).': {
        'en': 'A temporary file may have been left there: {path} (it holds what was sent so far and can be deleted).',
        'de': 'Eine temporäre Datei ist dort womöglich zurückgeblieben: {path} (sie enthält, was bis dahin gesendet wurde, und kann gelöscht werden).'},
    'It was written in place: the file may be left half written. Save again, or Reload shows what it holds now.': {
        'en': 'It was written in place: the file may be left half written. Save again, or Reload shows what it holds now.',
        'de': 'Es wurde an Ort und Stelle geschrieben: Die Datei kann halb geschrieben zurückgeblieben sein. Speichern Sie erneut, oder Neu laden zeigt, was sie jetzt enthält.'},
    # == end of the file manager block ==
}
