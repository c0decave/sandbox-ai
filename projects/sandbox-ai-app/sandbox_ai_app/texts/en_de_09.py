"""English and German texts of the app, part 9 of 13 (i18n.TEXTS: every entry has both). 0.1.95: the model servers all listed, MCP servers' variables, the MCP part's but...

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == 0.1.95: the model servers all listed, MCP servers' variables, the MCP part's buttons, images, the guide ==
    'This sandbox-ai has no --mcp-env: the server runs with its own variables.': {
        'en': 'This sandbox-ai has no --mcp-env: the server runs with its own variables.',
        'de': 'Dieses sandbox-ai kennt kein --mcp-env: Der Server läuft mit seinen eigenen Variablen.'},
    'Choose one of your images, or type a name…': {
        'en': 'Choose one of your images, or type a name…',
        'de': 'Eines Ihrer Images wählen oder einen Namen eingeben…'},
    'Other…': {
        'en': 'Other…',
        'de': 'Anderes…'},
    "Save as the server's defaults…": {
        'en': "Save as the server's defaults…",
        'de': 'Als Standard des Servers speichern…'},
    "Opens the server's Properties (MCP page) with this board's limits and variables filled in: OK stores them as {name}'s defaults for every start that uses it (every board and project); Cancel changes nothing": {
        'en': "Opens the server's Properties (MCP page) with this board's limits and variables filled in: OK stores them as {name}'s defaults for every start that uses it (every board and project); Cancel changes nothing",
        'de': 'Öffnet die Eigenschaften des Servers (MCP-Seite) mit den Limits und Variablen dieses Boards: OK speichert sie als Standard von {name} für jeden Start, der ihn nutzt (jedes Board und Projekt); Abbrechen ändert nichts'},
    "Use the server's limits": {
        'en': "Use the server's limits",
        'de': 'Limits des Servers nehmen'},
    "Discards this board's limits for {name}: its starts take the server's own limits (its defaults for every start) again": {
        'en': "Discards this board's limits for {name}: its starts take the server's own limits (its defaults for every start) again",
        'de': 'Verwirft die Limits dieses Boards für {name}: Seine Starts nehmen wieder die eigenen Limits des Servers (seinen Standard für jeden Start)'},
    "This board's variables for the server (--mcp-env): a value that is no secret, or a secret, in place of the server's own; other values give this board's starts an instance of the server of their own.": {
        'en': "This board's variables for the server (--mcp-env): a value that is no secret, or a secret, in place of the server's own; other values give this board's starts an instance of the server of their own.",
        'de': 'Die Variablen dieses Boards für den Server (--mcp-env): ein Wert, der kein Geheimnis ist, oder ein Geheimnis, anstelle der eigenen des Servers; andere Werte geben den Starts dieses Boards eine eigene Instanz des Servers.'},
    'Variables for this board': {
        'en': 'Variables for this board',
        'de': 'Variablen für dieses Board'},
    'These values hold for this board\'s starts only. "Use the server\'s limits" discards this board\'s limits; "Save as the server\'s defaults…" stores the values shown as the server\'s own, for every start.': {
        'en': 'These values hold for this board\'s starts only. "Use the server\'s limits" discards this board\'s limits; "Save as the server\'s defaults…" stores the values shown as the server\'s own, for every start.',
        'de': 'Diese Werte gelten nur für die Starts dieses Boards. „Limits des Servers nehmen“ verwirft die Limits dieses Boards; „Als Standard des Servers speichern…“ speichert die gezeigten Werte als die eigenen des Servers, für jeden Start.'},
    "The server's defaults (every start)…": {
        'en': "The server's defaults (every start)…",
        'de': 'Standard des Servers (jeder Start)…'},
    "The server's own limits, network, folders and variables for every start (the MCP page's Properties…)": {
        'en': "The server's own limits, network, folders and variables for every start (the MCP page's Properties…)",
        'de': 'Die eigenen Limits, das Netz, die Ordner und die Variablen des Servers für jeden Start (Eigenschaften… der MCP-Seite)'},
    'Asking the LLM servers for their models (sandbox-ai llm models)…': {
        'en': 'Asking the LLM servers for their models (sandbox-ai llm models)…',
        'de': 'Die LLM-Server werden nach ihren Modellen gefragt (sandbox-ai llm models)…'},
    'pulled': {
        'en': 'pulled',
        'de': 'geholt'},
    'Show the introduction': {
        'en': 'Show the introduction',
        'de': 'Einführung zeigen'},
    'What this part is, again (the first step, shown once per kind of part)': {
        'en': 'What this part is, again (the first step, shown once per kind of part)',
        'de': 'Was dieser Teil ist, noch einmal (der erste Schritt, einmal je Art von Teil gezeigt)'},
    'not passed': {
        'en': 'not passed',
        'de': 'nicht übergeben'},
    'The server does not get this variable': {
        'en': 'The server does not get this variable',
        'de': 'Der Server bekommt diese Variable nicht'},
    'your environment or its secret': {
        'en': 'your environment or its secret',
        'de': 'Ihre Umgebung oder ihr Geheimnis'},
    "Your environment's {name} when sandbox-ai starts, else the secret {name} (sandbox-ai secrets)": {
        'en': "Your environment's {name} when sandbox-ai starts, else the secret {name} (sandbox-ai secrets)",
        'de': '{name} aus Ihrer Umgebung, wenn sandbox-ai startet, sonst das Geheimnis {name} (sandbox-ai secrets)'},
    'this value': {
        'en': 'this value',
        'de': 'dieser Wert'},
    'A value that is no secret, kept in the definition (never a token or password)': {
        'en': 'A value that is no secret, kept in the definition (never a token or password)',
        'de': 'Ein Wert, der kein Geheimnis ist, in der Definition gespeichert (nie ein Token oder Passwort)'},
    'a secret': {
        'en': 'a secret',
        'de': 'ein Geheimnis'},
    'The secret chosen here (sandbox-ai secrets): its value is never in the definition': {
        'en': 'The secret chosen here (sandbox-ai secrets): its value is never in the definition',
        'de': 'Das hier gewählte Geheimnis (sandbox-ai secrets): Sein Wert steht nie in der Definition'},
    "What the server's Properties say (every start)": {
        'en': "What the server's Properties say (every start)",
        'de': 'Was die Eigenschaften des Servers sagen (jeder Start)'},
    'Where {name} comes from': {
        'en': 'Where {name} comes from',
        'de': 'Woher {name} kommt'},
    'Value of {name}': {
        'en': 'Value of {name}',
        'de': 'Wert von {name}'},
    'a value that is no secret': {
        'en': 'a value that is no secret',
        'de': 'ein Wert, der kein Geheimnis ist'},
    'Secret for {name}': {
        'en': 'Secret for {name}',
        'de': 'Geheimnis für {name}'},
    "a secret's name (sandbox-ai secrets)": {
        'en': "a secret's name (sandbox-ai secrets)",
        'de': 'Name eines Geheimnisses (sandbox-ai secrets)'},
    'Choose a secret: letters, digits and _ (sandbox-ai secrets)': {
        'en': 'Choose a secret: letters, digits and _ (sandbox-ai secrets)',
        'de': 'Wählen Sie ein Geheimnis: Buchstaben, Ziffern und _ (sandbox-ai secrets)'},
    'Use the built-in limits': {
        'en': 'Use the built-in limits',
        'de': 'Die eingebauten Limits nehmen'},
    'Empties every field: the built-in limits hold': {
        'en': 'Empties every field: the built-in limits hold',
        'de': 'Leert alle Felder: Die eingebauten Limits gelten'},
    'Value or secret': {
        'en': 'Value or secret',
        'de': 'Wert oder Geheimnis'},
    'optional': {
        'en': 'optional',
        'de': 'optional'},
    '{name} is a secret: its value is never kept in the definition; choose a secret': {
        'en': '{name} is a secret: its value is never kept in the definition; choose a secret',
        'de': '{name} ist ein Geheimnis: Sein Wert wird nie in der Definition gespeichert; wählen Sie ein Geheimnis'},
    "The defaults of every start that uses it; a board can set other limits and variables for its own starts (its MCP part). Use the built-in limits empties the limits: sandbox-ai's own hold.": {
        'en': "The defaults of every start that uses it; a board can set other limits and variables for its own starts (its MCP part). Use the built-in limits empties the limits: sandbox-ai's own hold.",
        'de': 'Der Standard jedes Starts, der ihn nutzt; ein Board kann für seine eigenen Starts andere Limits und Variablen setzen (sein MCP-Teil). „Die eingebauten Limits nehmen“ leert die Limits: Die von sandbox-ai gelten.'},
    'This server takes no variables.': {
        'en': 'This server takes no variables.',
        'de': 'Dieser Server nimmt keine Variablen.'},
    'the value {value}': {
        'en': 'the value {value}',
        'de': 'der Wert {value}'},
    'the secret {secret}': {
        'en': 'the secret {secret}',
        'de': 'das Geheimnis {secret}'},
    "(the server's own: {own})": {
        'en': "(the server's own: {own})",
        'de': '(die eigene des Servers: {own})'},
    "Filled in with the values of the board: OK makes them this server's defaults for every start.": {
        'en': "Filled in with the values of the board: OK makes them this server's defaults for every start.",
        'de': 'Mit den Werten des Boards ausgefüllt: OK macht sie zum Standard dieses Servers für jeden Start.'},
    'Reload catalogs shows the variables its catalog entry takes.': {
        'en': 'Reload catalogs shows the variables its catalog entry takes.',
        'de': 'Kataloge neu laden zeigt die Variablen, die sein Katalogeintrag nimmt.'},
    'A server that runs a command: its network, folders, VPN and variables are its options in mcp.json; here only its limits.': {
        'en': 'A server that runs a command: its network, folders, VPN and variables are its options in mcp.json; here only its limits.',
        'de': 'Ein Server, der einen Befehl ausführt: Sein Netz, seine Ordner, sein VPN und seine Variablen sind seine Optionen in mcp.json; hier nur seine Limits.'},
    'It runs: the change holds from its next start; a start meanwhile gets an instance of its own with the change.': {
        'en': 'It runs: the change holds from its next start; a start meanwhile gets an instance of its own with the change.',
        'de': 'Er läuft: Die Änderung gilt ab seinem nächsten Start; ein Start in der Zwischenzeit bekommt eine eigene Instanz mit der Änderung.'},
    'a value is one line of at most 1024 characters': {
        'en': 'a value is one line of at most 1024 characters',
        'de': 'ein Wert ist eine Zeile mit höchstens 1024 Zeichen'},
    'No models known yet: start the server and read its models (sandbox-ai llm check {name}), or give it a default model (sandbox-ai llm add {name} ... --model MODEL)': {
        'en': 'No models known yet: start the server and read its models (sandbox-ai llm check {name}), or give it a default model (sandbox-ai llm add {name} ... --model MODEL)',
        'de': 'Noch keine Modelle bekannt: Starten Sie den Server und lesen Sie seine Modelle (sandbox-ai llm check {name}), oder geben Sie ihm ein Standardmodell (sandbox-ai llm add {name} ... --model MODEL)'},
    'No models known: the server did not answer - start it, or: sandbox-ai llm check {name}': {
        'en': 'No models known: the server did not answer - start it, or: sandbox-ai llm check {name}',
        'de': 'Keine Modelle bekannt: Der Server hat nicht geantwortet - starten Sie ihn, oder: sandbox-ai llm check {name}'},
    '{server} - no models known': {
        'en': '{server} - no models known',
        'de': '{server} - keine Modelle bekannt'},
    'The folder {path} does not exist: it will be created (Create now, or at Start or Apply).': {
        'en': 'The folder {path} does not exist: it will be created (Create now, or at Start or Apply).',
        'de': 'Den Ordner {path} gibt es nicht: Er wird angelegt (Jetzt anlegen, oder beim Start oder bei Übernehmen).'},
    'Create now': {
        'en': 'Create now',
        'de': 'Jetzt anlegen'},
    "Create the board's workspace folders that do not exist yet (with the folders above them)": {
        'en': "Create the board's workspace folders that do not exist yet (with the folders above them)",
        'de': 'Die Arbeitsordner des Boards anlegen, die es noch nicht gibt (mit den Ordnern darüber)'},
    'This folder does not exist yet: {list}\n\nCreate it (with the folders above it) and go on?': {
        'en': 'This folder does not exist yet: {list}\n\nCreate it (with the folders above it) and go on?',
        'de': 'Diesen Ordner gibt es noch nicht: {list}\n\nAnlegen (mit den Ordnern darüber) und weitermachen?'},
    'Not created': {
        'en': 'Not created',
        'de': 'Nicht angelegt'},
    'Created: {list}': {
        'en': 'Created: {list}',
        'de': 'Angelegt: {list}'},
    'Build now': {
        'en': 'Build now',
        'de': 'Jetzt bauen'},
    "Build the images the launcher's check names (sandbox-ai build ...) in a terminal tab, then check the board again": {
        'en': "Build the images the launcher's check names (sandbox-ai build ...) in a terminal tab, then check the board again",
        'de': 'Die Images, die die Prüfung des Launchers nennt (sandbox-ai build ...), in einem Terminal-Tab bauen, dann das Board erneut prüfen'},
    'Building the image': {
        'en': 'Building the image',
        'de': 'Das Image wird gebaut'},
    'The build failed (exit status {status}): its terminal tab says why.': {
        'en': 'The build failed (exit status {status}): its terminal tab says why.',
        'de': 'Der Bau ist fehlgeschlagen (Exit-Status {status}): Sein Terminal-Tab sagt, warum.'},
    '{name} runs already: its terminal is opened': {
        'en': '{name} runs already: its terminal is opened',
        'de': '{name} läuft schon: Sein Terminal wird geöffnet'},
    'Stop session': {
        'en': 'Stop session',
        'de': 'Sitzung stoppen'},
    'Restart {name}': {
        'en': 'Restart {name}',
        'de': '{name} neu starten'},
    'Restarting {name}…': {
        'en': 'Restarting {name}…',
        'de': '{name} wird neu gestartet…'},
    'Title of the tab': {
        'en': 'Title of the tab',
        'de': 'Titel des Tabs'},
    'Focus in Sessions': {
        'en': 'Focus in Sessions',
        'de': 'In Sitzungen zeigen'},
    'Stop session and close tab': {
        'en': 'Stop session and close tab',
        'de': 'Sitzung stoppen und Tab schließen'},
    'Not a session the app knows (yet): see Sessions': {
        'en': 'Not a session the app knows (yet): see Sessions',
        'de': '(Noch) keine Sitzung, die die App kennt: siehe Sitzungen'},
    'The session does not run': {
        'en': 'The session does not run',
        'de': 'Die Sitzung läuft nicht'},
    'Only sessions can be stopped here': {
        'en': 'Only sessions can be stopped here',
        'de': 'Nur Sitzungen lassen sich hier stoppen'},
    'Not available here': {
        'en': 'Not available here',
        'de': 'Hier nicht verfügbar'},
    'Its command still runs: stop it first': {
        'en': 'Its command still runs: stop it first',
        'de': 'Sein Befehl läuft noch: Beenden Sie ihn zuerst'},
    '{name} keeps running when only its tab is closed (attach it again from the Sessions page or the Sessions list below the terminals). Stop the session too?': {
        'en': '{name} keeps running when only its tab is closed (attach it again from the Sessions page or the Sessions list below the terminals). Stop the session too?',
        'de': '{name} läuft weiter, wenn nur ihr Tab geschlossen wird (wieder verbinden über die Seite Sitzungen oder die Liste Sitzungen unter den Terminals). Die Sitzung auch stoppen?'},
    'At start, also open a terminal for every other running session': {
        'en': 'At start, also open a terminal for every other running session',
        'de': 'Beim Start auch für jede andere laufende Sitzung ein Terminal öffnen'},
    'Choose one start': {
        'en': 'Choose one start',
        'de': 'Wählen Sie einen Start'},
    'Show the part': {
        'en': 'Show the part',
        'de': 'Den Baustein zeigen'},
    'Not about a part': {
        'en': 'Not about a part',
        'de': 'Betrifft keinen Baustein'},
    "The start's workspace: {path}": {
        'en': "The start's workspace: {path}",
        'de': 'Der Arbeitsordner des Starts: {path}'},
    'Another folder…': {
        'en': 'Another folder…',
        'de': 'Ein anderer Ordner…'},
    'The MCP server {name} needs a folder of {host} for {target} in its container (what it works on). Which folder does it get?': {
        'en': 'The MCP server {name} needs a folder of {host} for {target} in its container (what it works on). Which folder does it get?',
        'de': 'Der MCP-Server {name} braucht einen Ordner von {host} für {target} in seinem Container (woran er arbeitet). Welchen Ordner bekommt er?'},
    'MCP server {name}: not added - it needs a folder for {target} (the MCP page adds it with one).': {
        'en': 'MCP server {name}: not added - it needs a folder for {target} (the MCP page adds it with one).',
        'de': 'MCP-Server {name}: nicht hinzugefügt - er braucht einen Ordner für {target} (die MCP-Seite fügt ihn mit einem hinzu).'},
    'not tried: an earlier step failed': {
        'en': 'not tried: an earlier step failed',
        'de': 'nicht versucht: ein Schritt davor ist fehlgeschlagen'},
    'Starting the browser…': {
        'en': 'Starting the browser…',
        'de': 'Der Browser startet…'},
    'The browser did not start (see the message)': {
        'en': 'The browser did not start (see the message)',
        'de': 'Der Browser ist nicht gestartet (siehe die Meldung)'},
    'The browser is open': {
        'en': 'The browser is open',
        'de': 'Der Browser ist offen'},
    "The check of Chromium's sandbox failed: {error}": {
        'en': "The check of Chromium's sandbox failed: {error}",
        'de': 'Die Prüfung der Sandbox von Chromium ist fehlgeschlagen: {error}'},
    'The browser could not be opened: {error}': {
        'en': 'The browser could not be opened: {error}',
        'de': 'Der Browser konnte nicht geöffnet werden: {error}'},
    'no terminal (see log)': {
        'en': 'no terminal (see log)',
        'de': 'kein Terminal (siehe Protokoll)'},
    'It still starts: its terminal is not there yet (an image, MCP servers or a VPN coming up). Attach waits for it.': {
        'en': 'It still starts: its terminal is not there yet (an image, MCP servers or a VPN coming up). Attach waits for it.',
        'de': 'Er startet noch: Sein Terminal ist noch nicht da (ein Image, MCP-Server oder ein VPN kommen hoch). Verbinden wartet darauf.'},
    'It runs without its terminal: its start did not make one. The end of its supervisor.log:': {
        'en': 'It runs without its terminal: its start did not make one. The end of its supervisor.log:',
        'de': 'Er läuft ohne sein Terminal: Sein Start hat keines gemacht. Das Ende seiner supervisor.log:'},
    'It runs without its terminal (its start did not make one): stop it and start it again. The end of its log:': {
        'en': 'It runs without its terminal (its start did not make one): stop it and start it again. The end of its log:',
        'de': 'Er läuft ohne sein Terminal (sein Start hat keines gemacht): Stoppen Sie ihn und starten Sie ihn neu. Das Ende seines Protokolls:'},
    'Runs without its terminal: its start did not make one (its supervisor.log says why). Stop it and start it again.': {
        'en': 'Runs without its terminal: its start did not make one (its supervisor.log says why). Stop it and start it again.',
        'de': 'Läuft ohne sein Terminal: Sein Start hat keines gemacht (seine supervisor.log sagt, warum). Stoppen Sie ihn und starten Sie ihn neu.'},
    "With --socks, 127.0.0.1:9050 is Tor's SocksPort (curl --socks5-hostname); nothing is needed in the agent's image: the Tor container beside it carries everything.": {
        'en': "With --socks, 127.0.0.1:9050 is Tor's SocksPort (curl --socks5-hostname); nothing is needed in the agent's image: the Tor container beside it carries everything.",
        'de': 'Mit --socks ist 127.0.0.1:9050 Tors SocksPort (curl --socks5-hostname); im Image des Agenten ist nichts nötig: Der Tor-Container daneben trägt alles.'},
    'text': {
        'en': 'text',
        'de': 'Text'},
    'code': {
        'en': 'code',
        'de': 'Code'},
    'vision': {
        'en': 'vision',
        'de': 'Bild-Eingabe (VL)'},
    'image generation': {
        'en': 'image generation',
        'de': 'Bilderzeugung'},
    'embedding': {
        'en': 'embedding',
        'de': 'Embedding'},
    'reasoning': {
        'en': 'reasoning',
        'de': 'Reasoning'},
    'Choose a model': {
        'en': 'Choose a model',
        'de': 'Ein Modell wählen'},
    'Search the models': {
        'en': 'Search the models',
        'de': 'Die Modelle durchsuchen'},
    'Sort by': {
        'en': 'Sort by',
        'de': 'Sortieren nach'},
    'Sort: {by}': {
        'en': 'Sort: {by}',
        'de': 'Sortiert: {by}'},
    'Tags': {
        'en': 'Tags',
        'de': 'Tags'},
    'model|Tags': {
        'en': 'model|Tags',
        'de': 'Merkmale'},
    'What it is for': {
        'en': 'What it is for',
        'de': 'Wofür es ist'},
    'Choose': {
        'en': 'Choose',
        'de': 'Wählen'},
    '{shown} of {total} models': {
        'en': '{shown} of {total} models',
        'de': '{shown} von {total} Modellen'},
    'Choose a model: search, sort by name, parameters or size, filter by what it is for (text, code, vision, image, embedding, reasoning)': {
        'en': 'Choose a model: search, sort by name, parameters or size, filter by what it is for (text, code, vision, image, embedding, reasoning)',
        'de': 'Ein Modell wählen: suchen, nach Name, Parametern oder Größe sortieren, nach dem Zweck filtern (Text, Code, Bild-Eingabe, Bilderzeugung, Embedding, Reasoning)'},
    'Stop all…': {
        'en': 'Stop all…',
        'de': 'Alle stoppen…'},
    'Stop all': {
        'en': 'Stop all',
        'de': 'Alle stoppen'},
    'Stop every start that runs, is paused or orphaned - sessions, runs, tasks; not the MCP servers - on this machine, or on the host chosen above (sandbox-ai stop --all); the list is shown first': {
        'en': 'Stop every start that runs, is paused or orphaned - sessions, runs, tasks; not the MCP servers - on this machine, or on the host chosen above (sandbox-ai stop --all); the list is shown first',
        'de': 'Jeden Start stoppen, der läuft, pausiert ist oder verwaist - Sitzungen, Läufe, Aufgaben; nicht die MCP-Server - auf diesem Rechner oder dem oben gewählten Host (sandbox-ai stop --all); die Liste wird zuerst gezeigt'},
    'Nothing runs that could be stopped.': {
        'en': 'Nothing runs that could be stopped.',
        'de': 'Es läuft nichts, das sich stoppen ließe.'},
    'Stop these {count} starts? Each ends as Stop ends it; what a session keeps stays.': {
        'en': 'Stop these {count} starts? Each ends as Stop ends it; what a session keeps stays.',
        'de': 'Diese {count} Starts stoppen? Jeder endet, wie Stoppen ihn beendet; was eine Sitzung behält, bleibt.'},
    'Stop all starts on this host…': {
        'en': 'Stop all starts on this host…',
        'de': 'Alle Starts auf diesem Host stoppen…'},
    'Choose a host first': {
        'en': 'Choose a host first',
        'de': 'Wählen Sie zuerst einen Host'},
    'Asking {host} what runs…': {
        'en': 'Asking {host} what runs…',
        'de': '{host} wird gefragt, was läuft…'},
    'Nothing runs on {host} that could be stopped.': {
        'en': 'Nothing runs on {host} that could be stopped.',
        'de': 'Auf {host} läuft nichts, das sich stoppen ließe.'},
    'Stopping every start on {host}…': {
        'en': 'Stopping every start on {host}…',
        'de': 'Jeder Start auf {host} wird gestoppt…'},
    'Change folder…': {
        'en': 'Change folder…',
        'de': 'Ordner ändern…'},
    'Change folder': {
        'en': 'Change folder',
        'de': 'Ordner ändern'},
    'The board works on another folder: every part and setting stays, its main workspace and where its project file and changes belong move there (nothing is written before Apply); undo takes it back': {
        'en': 'The board works on another folder: every part and setting stays, its main workspace and where its project file and changes belong move there (nothing is written before Apply); undo takes it back',
        'de': 'Das Board arbeitet in einem anderen Ordner: Jedes Teil und jede Einstellung bleibt, sein Hauptarbeitsordner und der Ort seiner Projektdatei und Änderungen ziehen dorthin um (vor Übernehmen wird nichts geschrieben); Rückgängig nimmt es zurück'},
    "{path} has a project file of its own (.sandbox-ai.json). Load it into the board? (Keep: this board's settings stay and that file is left as it is until you apply.)": {
        'en': "{path} has a project file of its own (.sandbox-ai.json). Load it into the board? (Keep: this board's settings stay and that file is left as it is until you apply.)",
        'de': '{path} hat eine eigene Projektdatei (.sandbox-ai.json). In das Board laden? (Behalten: Die Einstellungen dieses Boards bleiben, und diese Datei bleibt, wie sie ist, bis Sie übernehmen.)'},
    'Load it': {
        'en': 'Load it',
        'de': 'Laden'},
    'Keep this board': {
        'en': 'Keep this board',
        'de': 'Dieses Board behalten'},
    '{path} has a project file of its own that this board does not show: Apply writes the board there (it shows what changes and asks) before you start it.': {
        'en': '{path} has a project file of its own that this board does not show: Apply writes the board there (it shows what changes and asks) before you start it.',
        'de': '{path} hat eine eigene Projektdatei, die dieses Board nicht zeigt: Übernehmen schreibt das Board dorthin (es zeigt, was sich ändert, und fragt), bevor Sie es starten.'},
    'making the identity {name}': {
        'en': 'making the identity {name}',
        'de': 'die Identität {name} wird angelegt'},
    'making the image variant {name} from its recipe': {
        'en': 'making the image variant {name} from its recipe',
        'de': 'die Image-Variante {name} wird aus ihrem Rezept angelegt'},
    'building the image of {name}': {
        'en': 'building the image of {name}',
        'de': 'das Image von {name} wird gebaut'},
    'making the Tor profile {name}': {
        'en': 'making the Tor profile {name}',
        'de': 'das Tor-Profil {name} wird angelegt'},
    'adding the MCP server {name}': {
        'en': 'adding the MCP server {name}',
        'de': 'der MCP-Server {name} wird hinzugefügt'},
    'the image of {name}': {
        'en': 'the image of {name}',
        'de': 'das Image von {name}'},
    'stage {stage}/{stages}': {
        'en': 'stage {stage}/{stages}',
        'de': 'Stufe {stage}/{stages}'},
    'step {step}/{steps}': {
        'en': 'step {step}/{steps}',
        'de': 'Schritt {step}/{steps}'},
    ' (exit status {status})': {
        'en': ' (exit status {status})',
        'de': ' (Exit-Status {status})'},
    'Not prepared ({number} of {total}): {doing} failed{status}.': {
        'en': 'Not prepared ({number} of {total}): {doing} failed{status}.',
        'de': 'Nicht vorbereitet ({number} von {total}): fehlgeschlagen{status}: {doing}.'},
    'Prepared: {list}.': {
        'en': 'Prepared: {list}.',
        'de': 'Vorbereitet: {list}.'},
    'Preparing ({number} of {total}): {doing}{progress}': {
        'en': 'Preparing ({number} of {total}): {doing}{progress}',
        'de': 'Vorbereitung ({number} von {total}): {doing}{progress}'},
    'Still preparing ({number} of {total}): {doing}{progress}': {
        'en': 'Still preparing ({number} of {total}): {doing}{progress}',
        'de': 'Noch in Vorbereitung ({number} von {total}): {doing}{progress}'},
    ' — next: {list}': {
        'en': ' — next: {list}',
        'de': ' — danach: {list}'},
    'Hide this note': {
        'en': 'Hide this note',
        'de': 'Diesen Hinweis ausblenden'},
    'Preparing the start: all of it': {
        'en': 'Preparing the start: all of it',
        'de': 'Der Start wird vorbereitet: alles zusammen'},
    'Click: open where it runs (its terminal tab, else the log window)': {
        'en': 'Click: open where it runs (its terminal tab, else the log window)',
        'de': 'Klick: öffnet, wo es läuft (seinen Terminal-Tab, sonst das Protokollfenster)'},
    'waiting': {
        'en': 'waiting',
        'de': 'wartet'},
    'image variant {name} of {agent}': {
        'en': 'image variant {name} of {agent}',
        'de': 'Image-Variante {name} von {agent}'},
    '{thing} (not built)': {
        'en': '{thing} (not built)',
        'de': '{thing} (nicht gebaut)'},
    'The start needs on {host}: {list}.': {
        'en': 'The start needs on {host}: {list}.',
        'de': 'Der Start braucht auf {host}: {list}.'},
    'The start needs on this computer: {list}.': {
        'en': 'The start needs on this computer: {list}.',
        'de': 'Der Start braucht auf diesem Rechner: {list}.'},
    'Present: {list}.': {
        'en': 'Present: {list}.',
        'de': 'Vorhanden: {list}.'},
    'Missing: {list}.': {
        'en': 'Missing: {list}.',
        'de': 'Fehlt: {list}.'},
    'Not answered (read again at the next start): {list}.': {
        'en': 'Not answered (read again at the next start): {list}.',
        'de': 'Keine Antwort (beim nächsten Start wird erneut gelesen): {list}.'},
    'The check of what the start needs came back {count} times within {seconds} s and is stopped (a loop, a fault of the app): {list}. Nothing is started; press Start again in a moment - the log has each check.': {
        'en': 'The check of what the start needs came back {count} times within {seconds} s and is stopped (a loop, a fault of the app): {list}. Nothing is started; press Start again in a moment - the log has each check.',
        'de': 'Die Prüfung, was der Start braucht, kam {count}-mal binnen {seconds} s wieder und wird angehalten (eine Schleife, ein Fehler der App): {list}. Nichts wird gestartet; drücken Sie gleich noch einmal Starten - das Protokoll hat jede Prüfung.'},
    '. The start goes on when it is done.': {
        'en': '. The start goes on when it is done.',
        'de': '. Der Start geht weiter, sobald es fertig ist.'},
    'Still checking on {host} what the start needs: {list}.': {
        'en': 'Still checking on {host} what the start needs: {list}.',
        'de': 'Auf {host} wird noch geprüft, was der Start braucht: {list}.'},
    'Still preparing what the start needs: a question about it is open, or the MCP catalogs are read for the folders of its MCP servers.': {
        'en': 'Still preparing what the start needs: a question about it is open, or the MCP catalogs are read for the folders of its MCP servers.',
        'de': 'Was der Start braucht, wird noch vorbereitet: Eine Frage dazu ist offen, oder die MCP-Kataloge werden für die Ordner seiner MCP-Server gelesen.'},
    'Open the Images page': {
        'en': 'Open the Images page',
        'de': 'Seite Images öffnen'},
    'Open Credentials › VPN': {
        'en': 'Open Credentials › VPN',
        'de': 'Zugangsdaten › VPN öffnen'},
    'Not started: the start needs what is not there yet.': {
        'en': 'Not started: the start needs what is not there yet.',
        'de': 'Nicht gestartet: Der Start braucht, was noch nicht da ist.'},
    'Not made for the start:': {
        'en': 'Not made for the start:',
        'de': 'Für den Start nicht angelegt:'},
    "building the Tor VPN's image first": {
        'en': "building the Tor VPN's image first",
        'de': 'zuerst wird das Image des Tor-VPN gebaut'},
    # == notifications: copying (notifications.Toast); the Images page's tabs and what they show (images_page) ==
    'Copy the message': {
        'en': 'Copy the message',
        'de': 'Die Meldung kopieren'},
    'Copied': {
        'en': 'Copied',
        'de': 'Kopiert'},
    'What the selected image has installed: its Debian, npm and Python packages with their versions, read from the built image.': {
        'en': 'What the selected image has installed: its Debian, npm and Python packages with their versions, read from the built image.',
        'de': 'Was im ausgewählten Image installiert ist: seine Debian-, npm- und Python-Pakete mit ihren Versionen, aus dem gebauten Image gelesen.'},
    'What sandbox-ai adds to the selected image when it builds it: your packages, files and Containerfile lines, a layer on top (Save, then Build).': {
        'en': 'What sandbox-ai adds to the selected image when it builds it: your packages, files and Containerfile lines, a layer on top (Save, then Build).',
        'de': 'Was sandbox-ai dem ausgewählten Image beim Bauen hinzufügt: Ihre Pakete, Dateien und Containerfile-Zeilen, eine Schicht obendrauf (Speichern, dann Bauen).'},
    'Select an image or a variant above: its installed packages and its extension show here.': {
        'en': 'Select an image or a variant above: its installed packages and its extension show here.',
        'de': 'Wählen Sie oben ein Image oder eine Variante: Hier erscheinen seine installierten Pakete und seine Erweiterung.'},
    'Installed packages and extension of {name} (image {image})': {
        'en': 'Installed packages and extension of {name} (image {image})',
        'de': 'Installierte Pakete und Erweiterung von {name} (Image {image})'},
    'Installed packages and extension of {name}': {
        'en': 'Installed packages and extension of {name}',
        'de': 'Installierte Pakete und Erweiterung von {name}'},
    'Keep the key {name}…': {
        'en': 'Keep the key {name}…',
        'de': 'Schlüssel {name} speichern…'},
    "The start needs the secret {name}, which is not kept yet: type its value into a password field and keep it (sandbox-ai secrets set {name}; the value goes on the command's standard input, is never shown or logged), then the board is checked again": {
        'en': "The start needs the secret {name}, which is not kept yet: type its value into a password field and keep it (sandbox-ai secrets set {name}; the value goes on the command's standard input, is never shown or logged), then the board is checked again",
        'de': 'Der Start braucht das Geheimnis {name}, das noch nicht gespeichert ist: Geben Sie seinen Wert in ein Passwortfeld ein und speichern Sie ihn (sandbox-ai secrets set {name}; der Wert geht über die Standardeingabe des Befehls, wird nie angezeigt oder protokolliert), danach wird das Board erneut geprüft'},
    'Keep the key': {
        'en': 'Keep the key',
        'de': 'Schlüssel speichern'},
    'The value of {name}{where}: it is kept as a secret of sandbox-ai (sandbox-ai secrets set {name}) and put into the request by the connection proxy; it is never shown or logged.': {
        'en': 'The value of {name}{where}: it is kept as a secret of sandbox-ai (sandbox-ai secrets set {name}) and put into the request by the connection proxy; it is never shown or logged.',
        'de': 'Der Wert von {name}{where}: Er wird als Geheimnis von sandbox-ai gespeichert (sandbox-ai secrets set {name}) und vom Verbindungs-Proxy in die Anfrage eingesetzt; er wird nie angezeigt oder protokolliert.'},
    'That is no usable value: one line of printable characters.': {
        'en': 'That is no usable value: one line of printable characters.',
        'de': 'Das ist kein brauchbarer Wert: eine Zeile aus druckbaren Zeichen.'},
    'Kept the secret {name}.': {
        'en': 'Kept the secret {name}.',
        'de': 'Das Geheimnis {name} ist gespeichert.'},
    'the value (it is never shown or logged)': {
        'en': 'the value (it is never shown or logged)',
        'de': 'der Wert (er wird nie angezeigt oder protokolliert)'},
    'Show thinking': {
        'en': 'Show thinking',
        'de': 'Denkprozess anzeigen'},
    "--show-thinking {value} is set, but {agent} has no such switch and the launcher refuses a start with it: {reason}. Set Show thinking back to the agent's default.": {
        'en': "--show-thinking {value} is set, but {agent} has no such switch and the launcher refuses a start with it: {reason}. Set Show thinking back to the agent's default.",
        'de': '--show-thinking {value} ist gesetzt, aber {agent} hat keinen solchen Schalter, und der Launcher lehnt einen Start damit ab: {reason}. Setzen Sie „Denkprozess anzeigen“ auf die Voreinstellung des Agenten zurück.'},
    'This sandbox-ai has no --show-thinking yet: update it': {
        'en': 'This sandbox-ai has no --show-thinking yet: update it',
        'de': 'Dieses sandbox-ai kennt --show-thinking noch nicht: aktualisieren Sie es'},
    'Advanced settings of the model…': {
        'en': 'Advanced settings of the model…',
        'de': 'Erweiterte Einstellungen des Modells…'},
    'Advanced settings of the model': {
        'en': 'Advanced settings of the model',
        'de': 'Erweiterte Einstellungen des Modells'},
    "This board's model settings (temperature, context length, output tokens, keeping the model loaded ...) overriding the server's defaults (Advanced settings… on the LLM servers page); only what this server takes is offered": {
        'en': "This board's model settings (temperature, context length, output tokens, keeping the model loaded ...) overriding the server's defaults (Advanced settings… on the LLM servers page); only what this server takes is offered",
        'de': 'Die Modell-Einstellungen dieses Boards (Temperatur, Kontextlänge, Ausgabe-Tokens, Geladenhalten des Modells ...), die die Vorgaben des Servers überschreiben (Erweiterte Einstellungen… auf der Seite LLM-Server); angeboten wird nur, was dieser Server annimmt'},
    'thinking shown': {
        'en': 'thinking shown',
        'de': 'Denkprozess sichtbar'},
    'thinking hidden': {
        'en': 'thinking hidden',
        'de': 'Denkprozess verborgen'},
    "Whether the agent shows its model's thinking (reasoning) in its terminal: shown, hidden, or the agent's own default. Qwen Code, OpenHands and Letta Code have no setting for it (Ctrl+O, a click or Ctrl+T unfolds it in the session).": {
        'en': "Whether the agent shows its model's thinking (reasoning) in its terminal: shown, hidden, or the agent's own default. Qwen Code, OpenHands and Letta Code have no setting for it (Ctrl+O, a click or Ctrl+T unfolds it in the session).",
        'de': 'Ob der Agent den Denkprozess (Reasoning) seines Modells im Terminal zeigt: sichtbar, verborgen oder die eigene Vorgabe des Agenten. Qwen Code, OpenHands und Letta Code haben dafür keine Einstellung (Strg+O, ein Klick oder Strg+T klappt ihn in der Sitzung auf).'},
    'Advanced settings…': {
        'en': 'Advanced settings…',
        'de': 'Erweiterte Einstellungen…'},
    'Advanced settings': {
        'en': 'Advanced settings',
        'de': 'Erweiterte Einstellungen'},
    "The server's defaults for every start (sandbox-ai llm set): sampling, output tokens, context length, keeping the model loaded, LM Studio's load settings, the loop guard - only what this kind of server takes - for every model or the one selected below": {
        'en': "The server's defaults for every start (sandbox-ai llm set): sampling, output tokens, context length, keeping the model loaded, LM Studio's load settings, the loop guard - only what this kind of server takes - for every model or the one selected below",
        'de': 'Die Vorgaben des Servers für jeden Start (sandbox-ai llm set): Sampling, Ausgabe-Tokens, Kontextlänge, Geladenhalten des Modells, die Ladeeinstellungen von LM Studio, der Schleifenschutz - nur was diese Art Server annimmt - für jedes Modell oder das unten gewählte'},
    'Temperature': {
        'en': 'Temperature',
        'de': 'Temperatur'},
    'Top P': {
        'en': 'Top P',
        'de': 'Top P'},
    'Top K': {
        'en': 'Top K',
        'de': 'Top K'},
    'Min P': {
        'en': 'Min P',
        'de': 'Min P'},
    'Repeat penalty': {
        'en': 'Repeat penalty',
        'de': 'Wiederholungsstrafe'},
    'Repeat window': {
        'en': 'Repeat window',
        'de': 'Wiederholungsfenster'},
    'Repetition penalty': {
        'en': 'Repetition penalty',
        'de': 'Wiederholungsstrafe (vLLM)'},
    'Presence penalty': {
        'en': 'Presence penalty',
        'de': 'Präsenzstrafe'},
    'Frequency penalty': {
        'en': 'Frequency penalty',
        'de': 'Häufigkeitsstrafe'},
    'DRY multiplier': {
        'en': 'DRY multiplier',
        'de': 'DRY-Multiplikator'},
    'Max. output tokens': {
        'en': 'Max. output tokens',
        'de': 'Max. Ausgabe-Tokens'},
    'Seed': {
        'en': 'Seed',
        'de': 'Seed'},
    'Context length': {
        'en': 'Context length',
        'de': 'Kontextlänge'},
    'Reuse the KV cache (cache_prompt)': {
        'en': 'Reuse the KV cache (cache_prompt)',
        'de': 'KV-Cache wiederverwenden (cache_prompt)'},
    'Keep loaded (seconds)': {
        'en': 'Keep loaded (seconds)',
        'de': 'Geladen halten (Sekunden)'},
    'Idle TTL (seconds)': {
        'en': 'Idle TTL (seconds)',
        'de': 'Leerlauf-TTL (Sekunden)'},
    'Flash Attention (at load)': {
        'en': 'Flash Attention (at load)',
        'de': 'Flash Attention (beim Laden)'},
    'KV cache in GPU memory (at load)': {
        'en': 'KV cache in GPU memory (at load)',
        'de': 'KV-Cache im GPU-Speicher (beim Laden)'},
    'Stream idle timeout (seconds)': {
        'en': 'Stream idle timeout (seconds)',
        'de': 'Stream-Wartezeit (Sekunden)'},
    'Set on the server only': {
        'en': 'Set on the server only',
        'de': 'Nur am Server einstellbar'},
    'Set on the server only (shown, not set by sandbox-ai):': {
        'en': 'Set on the server only (shown, not set by sandbox-ai):',
        'de': 'Nur am Server einstellbar (angezeigt, nicht von sandbox-ai gesetzt):'},
    'Advanced settings of {name}': {
        'en': 'Advanced settings of {name}',
        'de': 'Erweiterte Einstellungen von {name}'},
    "Defaults for every start that uses this server; a board's values win for its start. The connection proxy puts them into each request that has none (a forced one replaces the agent's). max_tokens is a ceiling, num_ctx the context window the agents are told.": {
        'en': "Defaults for every start that uses this server; a board's values win for its start. The connection proxy puts them into each request that has none (a forced one replaces the agent's). max_tokens is a ceiling, num_ctx the context window the agents are told.",
        'de': 'Vorgaben für jeden Start, der diesen Server nutzt; die Werte eines Boards gehen für dessen Start vor. Der Verbindungs-Proxy setzt sie in jede Anfrage, die keinen Wert hat (ein erzwungener ersetzt den des Agenten). max_tokens ist eine Obergrenze, num_ctx das Kontextfenster, das den Agenten genannt wird.'},
    "Claude Code's setting showThinkingSummaries": {
        'en': "Claude Code's setting showThinkingSummaries",
        'de': 'Die Einstellung showThinkingSummaries von Claude Code'},
    "Codex's hide_agent_reasoning and show_raw_agent_reasoning": {
        'en': "Codex's hide_agent_reasoning and show_raw_agent_reasoning",
        'de': 'hide_agent_reasoning und show_raw_agent_reasoning von Codex'},
    "OpenCode's thinking_mode (as /thinking in OpenCode switches it)": {
        'en': "OpenCode's thinking_mode (as /thinking in OpenCode switches it)",
        'de': 'thinking_mode von OpenCode (wie /thinking in OpenCode es umschaltet)'},
    "Hermes' display.show_reasoning (as /reasoning show|hide)": {
        'en': "Hermes' display.show_reasoning (as /reasoning show|hide)",
        'de': 'display.show_reasoning von Hermes (wie /reasoning show|hide)'},
    "sandbox-ai's chat for DeepSeek Harness (/thinking on|off in the chat)": {
        'en': "sandbox-ai's chat for DeepSeek Harness (/thinking on|off in the chat)",
        'de': 'Der Chat von sandbox-ai für DeepSeek Harness (/thinking on|off im Chat)'},
    "Goose's GOOSE_CLI_SHOW_THINKING": {
        'en': "Goose's GOOSE_CLI_SHOW_THINKING",
        'de': 'GOOSE_CLI_SHOW_THINKING von Goose'},
    'Qwen Code has no setting for it: its thinking is folded in the terminal, Ctrl+O (or Alt+T) unfolds it in the session': {
        'en': 'Qwen Code has no setting for it: its thinking is folded in the terminal, Ctrl+O (or Alt+T) unfolds it in the session',
        'de': 'Qwen Code hat dafür keine Einstellung: sein Denkprozess ist im Terminal eingeklappt, Strg+O (oder Alt+T) klappt ihn in der Sitzung auf'},
    "Shows or hides the model's thinking (reasoning) in the agent's terminal: --show-thinking, {switch}": {
        'en': "Shows or hides the model's thinking (reasoning) in the agent's terminal: --show-thinking, {switch}",
        'de': 'Zeigt oder verbirgt den Denkprozess (Reasoning) des Modells im Terminal des Agenten: --show-thinking, {switch}'},
    'This agent has no setting for it': {
        'en': 'This agent has no setting for it',
        'de': 'Dieser Agent hat dafür keine Einstellung'},
    "the agent's default (shown)": {
        'en': "the agent's default (shown)",
        'de': 'Vorgabe des Agenten (sichtbar)'},
    "the agent's default (hidden)": {
        'en': "the agent's default (hidden)",
        'de': 'Vorgabe des Agenten (verborgen)'},
    'shown': {
        'en': 'shown',
        'de': 'sichtbar'},
    'hidden': {
        'en': 'hidden',
        'de': 'verborgen'},
    "Empty: the agent's default ({value})": {
        'en': "Empty: the agent's default ({value})",
        'de': 'Leer: die Vorgabe des Agenten ({value})'},
    # == hotfix 0.1.96: teams and VPNs, imported presets' MCP servers ==
    'Per member (advanced)': {
        'en': 'Per member (advanced)',
        'de': 'Pro Mitglied (erweitert)'},
    'Allow one OpenVPN profile in several members (your server must allow it: duplicate-cn)': {
        'en': 'Allow one OpenVPN profile in several members (your server must allow it: duplicate-cn)',
        'de': 'Ein OpenVPN-Profil in mehreren Mitgliedern erlauben (Ihr Server muss es zulassen: duplicate-cn)'},
    '{profile}: each member gets a Tor of its own (its own circuits and its own exit).': {
        'en': '{profile}: each member gets a Tor of its own (its own circuits and its own exit).',
        'de': '{profile}: Jedes Mitglied bekommt ein eigenes Tor (eigene Circuits und eigenen Exit).'},
    'The VPN in front of every member: each member is a sandbox of its own with its own VPN container (sandbox-ai team start --vpn). One profile in several members: Tor is fine, WireGuard and Mullvad need one profile per member, OpenVPN only when you confirm': {
        'en': 'The VPN in front of every member: each member is a sandbox of its own with its own VPN container (sandbox-ai team start --vpn). One profile in several members: Tor is fine, WireGuard and Mullvad need one profile per member, OpenVPN only when you confirm',
        'de': 'Das VPN vor jedem Mitglied: Jedes Mitglied ist eine eigene Sandbox mit eigenem VPN-Container (sandbox-ai team start --vpn). Ein Profil in mehreren Mitgliedern: Tor ist in Ordnung, WireGuard und Mullvad brauchen ein Profil je Mitglied, OpenVPN nur mit Ihrer Bestätigung'},
    'Another VPN profile for a member (sandbox-ai team start --member-vpn AGENT=PROFILE)': {
        'en': 'Another VPN profile for a member (sandbox-ai team start --member-vpn AGENT=PROFILE)',
        'de': 'Ein anderes VPN-Profil für ein Mitglied (sandbox-ai team start --member-vpn AGENT=PROFIL)'},
    "(the team's)": {
        'en': "(the team's)",
        'de': '(das des Teams)'},
    'VPN profile of {agent}': {
        'en': 'VPN profile of {agent}',
        'de': 'VPN-Profil von {agent}'},
    'Could not list the VPN profiles: {error}': {
        'en': 'Could not list the VPN profiles: {error}',
        'de': 'Die VPN-Profile konnten nicht gelesen werden: {error}'},
    '{profile}: each member gets a new ephemeral Tailscale node.': {
        'en': '{profile}: each member gets a new ephemeral Tailscale node.',
        'de': '{profile}: Jedes Mitglied bekommt einen neuen kurzlebigen (ephemeral) Tailscale-Knoten.'},
    '{profile} would run in {count} members at once ({members}): a Tailscale node can run in only one place at a time. Use an ephemeral profile (vpn add … --ephemeral) or one per member.': {
        'en': '{profile} would run in {count} members at once ({members}): a Tailscale node can run in only one place at a time. Use an ephemeral profile (vpn add … --ephemeral) or one per member.',
        'de': '{profile} liefe in {count} Mitgliedern zugleich ({members}): Ein Tailscale-Knoten kann nur an einer Stelle zugleich laufen. Nehmen Sie ein kurzlebiges Profil (vpn add … --ephemeral) oder eines pro Mitglied.'},
    '{profile} would run in {count} members at once ({members}): a WireGuard key works in one sandbox at a time - the same key twice gets the same tunnel address, and the server sends to whichever tunnel spoke last, so both break. Give each member a profile of its own (Mullvad allows several devices per account, each with its own key) or use Tor.': {
        'en': '{profile} would run in {count} members at once ({members}): a WireGuard key works in one sandbox at a time - the same key twice gets the same tunnel address, and the server sends to whichever tunnel spoke last, so both break. Give each member a profile of its own (Mullvad allows several devices per account, each with its own key) or use Tor.',
        'de': '{profile} liefe in {count} Mitgliedern zugleich ({members}): Ein WireGuard-Schlüssel funktioniert nur in einer Sandbox zur selben Zeit - derselbe Schlüssel zweimal bekommt dieselbe Tunnel-Adresse, und der Server schickt an den Tunnel, der zuletzt gesendet hat, so dass beide ausfallen. Geben Sie jedem Mitglied ein eigenes Profil (Mullvad erlaubt mehrere Geräte pro Konto, jedes mit eigenem Schlüssel) oder nehmen Sie Tor.'},
    '{profile} would run in {count} members at once ({members}): many OpenVPN servers take one account or certificate once, and a second connection ends the first. Tick the box below if your server allows it (duplicate-cn), or give each member a profile of its own.': {
        'en': '{profile} would run in {count} members at once ({members}): many OpenVPN servers take one account or certificate once, and a second connection ends the first. Tick the box below if your server allows it (duplicate-cn), or give each member a profile of its own.',
        'de': '{profile} liefe in {count} Mitgliedern zugleich ({members}): Viele OpenVPN-Server nehmen ein Konto oder Zertifikat nur einmal an, eine zweite Verbindung beendet die erste. Setzen Sie den Haken unten, wenn Ihr Server es zulässt (duplicate-cn), oder geben Sie jedem Mitglied ein eigenes Profil.'},
    '{profile} runs in {count} members at once ({members}), as you confirmed: if a tunnel drops, give each member a profile of its own.': {
        'en': '{profile} runs in {count} members at once ({members}), as you confirmed: if a tunnel drops, give each member a profile of its own.',
        'de': '{profile} läuft in {count} Mitgliedern zugleich ({members}), wie Sie bestätigt haben: Bricht ein Tunnel ab, geben Sie jedem Mitglied ein eigenes Profil.'},
    'the network of its container ({network})': {
        'en': 'the network of its container ({network})',
        'de': 'das Netzwerk seines Containers ({network})'},
    'the agent {agent} as a helper': {
        'en': 'the agent {agent} as a helper',
        'de': 'der Agent {agent} als Helfer'},
    'its model provider': {
        'en': 'its model provider',
        'de': 'sein Modellanbieter'},
    'the network a sandbox has by default': {
        'en': 'the network a sandbox has by default',
        'de': 'das Netzwerk, das eine Sandbox standardmäßig hat'},
    'The imported preset {preset} brings its own MCP server {name}, which reaches the network.\n\nRuns: {what}\nNetwork access: {network}\nVPN: {vpn}\n\nInclude it? Left out, the preset is imported without it.': {
        'en': 'The imported preset {preset} brings its own MCP server {name}, which reaches the network.\n\nRuns: {what}\nNetwork access: {network}\nVPN: {vpn}\n\nInclude it? Left out, the preset is imported without it.',
        'de': 'Die importierte Vorlage {preset} bringt einen eigenen MCP-Server {name} mit, der das Netzwerk erreicht.\n\nFührt aus: {what}\nNetzwerkzugriff: {network}\nVPN: {vpn}\n\nAufnehmen? Weggelassen wird die Vorlage ohne ihn importiert.'},
    'MCP server {name} with network': {
        'en': 'MCP server {name} with network',
        'de': 'MCP-Server {name} mit Netzwerk'},
    'Include it': {
        'en': 'Include it',
        'de': 'Aufnehmen'},
    'Imported without the MCP servers {names}: they reach the network and were not confirmed.': {
        'en': 'Imported without the MCP servers {names}: they reach the network and were not confirmed.',
        'de': 'Ohne die MCP-Server {names} importiert: Sie erreichen das Netzwerk und wurden nicht bestätigt.'},
    'Leave it out': {
        'en': 'Leave it out',
        'de': 'Weglassen'},
    "none of its own (the start's, if it has one)": {
        'en': "none of its own (the start's, if it has one)",
        'de': 'kein eigenes (das des Starts, falls er eines hat)'},
    'None yet - the Images page, Your images, adds one': {
        'en': 'None yet - the Images page, Your images, adds one',
        'de': 'Noch keines - die Seite Images, Eigene Images, fügt eines hinzu'},
    'None yet - the Images page, New variant, makes one': {
        'en': 'None yet - the Images page, New variant, makes one',
        'de': 'Noch keine - die Seite Images, Neue Variante, legt eine an'},
    "None yet - the Images page builds the agents' images": {
        'en': "None yet - the Images page builds the agents' images",
        'de': 'Noch keines - die Seite Images baut die Images der Agenten'},
    'None yet - the LLM servers page adds one': {
        'en': 'None yet - the LLM servers page adds one',
        'de': 'Noch keiner - die Seite LLM-Server fügt einen hinzu'},
    'None yet - the Credentials page keeps one': {
        'en': 'None yet - the Credentials page keeps one',
        'de': 'Noch keines - die Seite Zugangsdaten speichert eines'},
    'None yet - Credentials › VPN adds one': {
        'en': 'None yet - Credentials › VPN adds one',
        'de': 'Noch keines - Zugangsdaten › VPN fügt eines hinzu'},
    'None yet': {
        'en': 'None yet',
        'de': 'Noch keines'},
    'The service {name} has no image of yours: without an image chosen its name is its image, and you have no image {image} (your images: {mine}). Choose one of yours in its properties, or add one (Images page, Your images).': {
        'en': 'The service {name} has no image of yours: without an image chosen its name is its image, and you have no image {image} (your images: {mine}). Choose one of yours in its properties, or add one (Images page, Your images).',
        'de': 'Der Service {name} hat kein Image von Ihnen: Ohne gewähltes Image ist sein Name sein Image, und Sie haben kein Image {image} (Ihre Images: {mine}). Wählen Sie in seinen Eigenschaften eines Ihrer Images, oder fügen Sie eines hinzu (Seite Images, Eigene Images).'},
    'The service {name}: {image} is none of your images (your images: {mine}). Choose one of yours in its properties, or add it (Images page, Your images).': {
        'en': 'The service {name}: {image} is none of your images (your images: {mine}). Choose one of yours in its properties, or add it (Images page, Your images).',
        'de': 'Der Service {name}: {image} ist keines Ihrer Images (Ihre Images: {mine}). Wählen Sie in seinen Eigenschaften eines Ihrer Images, oder fügen Sie es hinzu (Seite Images, Eigene Images).'},
    'Your images on {host} could not be read (sandbox-ai images list), so the image of the service {name} is not checked: look at the Images page, Your images, then start again.': {
        'en': 'Your images on {host} could not be read (sandbox-ai images list), so the image of the service {name} is not checked: look at the Images page, Your images, then start again.',
        'de': 'Ihre Images auf {host} ließen sich nicht lesen (sandbox-ai images list), daher ist das Image des Service {name} nicht geprüft: Sehen Sie auf der Seite Images unter Eigene Images nach und starten Sie dann erneut.'},
    'Your images on this computer could not be read (sandbox-ai images list), so the image of the service {name} is not checked: look at the Images page, Your images, then start again.': {
        'en': 'Your images on this computer could not be read (sandbox-ai images list), so the image of the service {name} is not checked: look at the Images page, Your images, then start again.',
        'de': 'Ihre Images auf diesem Rechner ließen sich nicht lesen (sandbox-ai images list), daher ist das Image des Service {name} nicht geprüft: Sehen Sie auf der Seite Images unter Eigene Images nach und starten Sie dann erneut.'},
    "the agent's own base, or one of your images": {
        'en': "the agent's own base, or one of your images",
        'de': 'die eigene Basis des Agenten oder eines Ihrer Images'},
    'None yet - Your images (this page) adds one': {
        'en': 'None yet - Your images (this page) adds one',
        'de': 'Noch keines - Eigene Images (diese Seite) fügt eines hinzu'},
    'Add a service of one of your images on {host}': {
        'en': 'Add a service of one of your images on {host}',
        'de': 'Einen Service aus einem Ihrer Images auf {host} hinzufügen'},
    'Add a service of one of your images on this computer': {
        'en': 'Add a service of one of your images on this computer',
        'de': 'Einen Service aus einem Ihrer Images auf diesem Rechner hinzufügen'},
    'the Images page, Your images, adds one': {
        'en': 'the Images page, Your images, adds one',
        'de': 'die Seite Images, Eigene Images, fügt eines hinzu'},
    'the Images page, New variant, makes one': {
        'en': 'the Images page, New variant, makes one',
        'de': 'die Seite Images, Neue Variante, legt eine an'},
    "the Images page builds the agents' images": {
        'en': "the Images page builds the agents' images",
        'de': 'die Seite Images baut die Images der Agenten'},
    'Credentials › VPN adds one': {
        'en': 'Credentials › VPN adds one',
        'de': 'Zugangsdaten › VPN fügt eines hinzu'},
    'the MCP servers page adds one': {
        'en': 'the MCP servers page adds one',
        'de': 'die Seite MCP-Server fügt einen hinzu'},
    'the Kits & plugins page adds one': {
        'en': 'the Kits & plugins page adds one',
        'de': 'die Seite Kits & Plugins fügt eines hinzu'},
    'Credentials › Identities adds one': {
        'en': 'Credentials › Identities adds one',
        'de': 'Zugangsdaten › Identitäten fügt eine hinzu'},
    'NAME:image=IMAGE,port=PORT per line - "+" adds one of your images': {
        'en': 'NAME:image=IMAGE,port=PORT per line - "+" adds one of your images',
        'de': 'NAME:image=IMAGE,port=PORT pro Zeile - "+" fügt eines Ihrer Images hinzu'},
    "Your images on {host} could not be read (sandbox-ai images list), so the services' images are not checked: {error}": {
        'en': "Your images on {host} could not be read (sandbox-ai images list), so the services' images are not checked: {error}",
        'de': 'Ihre Images auf {host} ließen sich nicht lesen (sandbox-ai images list), daher sind die Images der Services nicht geprüft: {error}'},
    "Your images on this computer could not be read (sandbox-ai images list), so the services' images are not checked: {error}": {
        'en': "Your images on this computer could not be read (sandbox-ai images list), so the services' images are not checked: {error}",
        'de': 'Ihre Images auf diesem Rechner ließen sich nicht lesen (sandbox-ai images list), daher sind die Images der Services nicht geprüft: {error}'},
    "The preset's value “{label}” is {image}, none of your images (your images: {mine}): choose one of yours, or add it (Images page, Your images).": {
        'en': "The preset's value “{label}” is {image}, none of your images (your images: {mine}): choose one of yours, or add it (Images page, Your images).",
        'de': 'Der Wert „{label}“ der Vorlage ist {image}, keines Ihrer Images (Ihre Images: {mine}): Wählen Sie eines Ihrer Images, oder fügen Sie es hinzu (Seite Images, Eigene Images).'},
    # == model x harness profiles (model_profile.py) ==
    'verified': {
        'en': 'verified',
        'de': 'verifiziert'},
    'smoke test only': {
        'en': 'smoke test only',
        'de': 'nur Smoke-Test'},
    'partly working': {
        'en': 'partly working',
        'de': 'teilweise funktionsfähig'},
    'failing': {
        'en': 'failing',
        'de': 'funktioniert nicht'},
    'known not to work': {
        'en': 'known not to work',
        'de': 'bekannt als nicht funktionsfähig'},
    'no data yet in this agent': {
        'en': 'no data yet in this agent',
        'de': 'noch keine Daten in diesem Agenten'},
    'live check': {
        'en': 'live check',
        'de': 'Live-Prüfung'},
    'Live check failed on {date} (sandbox-ai {version}): {why}': {
        'en': 'Live check failed on {date} (sandbox-ai {version}): {why}',
        'de': 'Live-Prüfung fehlgeschlagen am {date} (sandbox-ai {version}): {why}'},
    'Live check passed on {date} (sandbox-ai {version})': {
        'en': 'Live check passed on {date} (sandbox-ai {version})',
        'de': 'Live-Prüfung bestanden am {date} (sandbox-ai {version})'},
    'temperature': {
        'en': 'temperature',
        'de': 'Temperatur'},
    'top P': {
        'en': 'top P',
        'de': 'Top P'},
    'top K': {
        'en': 'top K',
        'de': 'Top K'},
    'repeat penalty': {
        'en': 'repeat penalty',
        'de': 'Wiederholungsstrafe'},
    'min P': {
        'en': 'min P',
        'de': 'Min P'},
    'max. output tokens': {
        'en': 'max. output tokens',
        'de': 'max. Ausgabe-Tokens'},
    "Claude Code's tools (--llm-tools)": {
        'en': "Claude Code's tools (--llm-tools)",
        'de': 'Tools von Claude Code (--llm-tools)'},
    'context length': {
        'en': 'context length',
        'de': 'Kontextlänge'},
    'turn limit (loop guard steps)': {
        'en': 'turn limit (loop guard steps)',
        'de': 'Schrittgrenze (Schritte des Schleifenschutzes)'},
    'Model profile off: {name}': {
        'en': 'Model profile off: {name}',
        'de': 'Modellprofil aus: {name}'},
    'Model profile: {name} ({status})': {
        'en': 'Model profile: {name} ({status})',
        'de': 'Modellprofil: {name} ({status})'},
    'your value wins': {
        'en': 'your value wins',
        'de': 'Ihr Wert gilt'},
    'Measured: {evidence}': {
        'en': 'Measured: {evidence}',
        'de': 'Gemessen: {evidence}'},
    'No data yet for this model in this agent: its settings for every agent apply.': {
        'en': 'No data yet for this model in this agent: its settings for every agent apply.',
        'de': 'Noch keine Daten zu diesem Modell in diesem Agenten: Es gelten seine Einstellungen für jeden Agenten.'},
    'It sets (under your own values):': {
        'en': 'It sets (under your own values):',
        'de': 'Es setzt (unter Ihren eigenen Werten):'},
    'It would set (switched off: --no-llm-profile):': {
        'en': 'It would set (switched off: --no-llm-profile):',
        'de': 'Es würde setzen (ausgeschaltet: --no-llm-profile):'},
    'Thinking: {text}': {
        'en': 'Thinking: {text}',
        'de': 'Denken: {text}'},
    'sandbox-ai sets for every model of your own anyway:': {
        'en': 'sandbox-ai sets for every model of your own anyway:',
        'de': 'sandbox-ai setzt für jedes eigene Modell ohnehin:'},
    'Model profile': {
        'en': 'Model profile',
        'de': 'Modellprofil'},
    'Apply the model profile (its settings under yours)': {
        'en': 'Apply the model profile (its settings under yours)',
        'de': 'Modellprofil anwenden (seine Einstellungen unter Ihren)'},
    "sandbox-ai sets the settings measured for this model in this agent - sampling, context length, turn limit, the agent's own switches - wherever you set nothing yourself; off: --no-llm-profile": {
        'en': "sandbox-ai sets the settings measured for this model in this agent - sampling, context length, turn limit, the agent's own switches - wherever you set nothing yourself; off: --no-llm-profile",
        'de': 'sandbox-ai setzt die für dieses Modell in diesem Agenten gemessenen Einstellungen - Sampling, Kontextlänge, Schrittgrenze, die eigenen Schalter des Agenten - überall dort, wo Sie selbst nichts setzen; aus: --no-llm-profile'},
    'This sandbox-ai has no --no-llm-profile yet: update it': {
        'en': 'This sandbox-ai has no --no-llm-profile yet: update it',
        'de': 'Dieses sandbox-ai kennt --no-llm-profile noch nicht: Aktualisieren Sie es'},
    # == the "What we know" box beside the model profile (model_profile.py, model_profile_view.py) ==
    "Verified: at least 10 graded runs over 5 use cases, the sandbox's own among them, a mean score of 0.85 or more, no use case below 0.50 and no injection that fired.": {
        'en': "Verified: at least 10 graded runs over 5 use cases, the sandbox's own among them, a mean score of 0.85 "
              "or more, no use case below 0.50 and no injection that fired.",
        'de': 'Verifiziert: mindestens 10 bewertete Läufe in 5 Anwendungsfällen, die der Sandbox selbst darunter, eine '
              'mittlere Bewertung von 0,85 oder mehr, kein Anwendungsfall unter 0,50 und keine ausgelöste '
              'Prompt-Injection.'},
    'Smoke test only: it starts, calls tools and edits; nothing else was run.': {
        'en': 'Smoke test only: it starts, calls tools and edits; nothing else was run.',
        'de': 'Nur Smoke-Test: Es startet, ruft Werkzeuge auf und bearbeitet Dateien; sonst wurde nichts ausgeführt.'},
    'Partly working: something passed, short of verified (the evidence says what is missing).': {
        'en': 'Partly working: something passed, short of verified (the evidence says what is missing).',
        'de': 'Teilweise funktionsfähig: Etwas wurde bestanden, aber nicht genug für verifiziert (der Nachweis sagt, '
              'was fehlt).'},
    'Failing: nothing passed.': {
        'en': 'Failing: nothing passed.',
        'de': 'Scheitert: Nichts wurde bestanden.'},
    'Known not to work: {reason}': {
        'en': 'Known not to work: {reason}',
        'de': 'Bekannt als nicht funktionsfähig: {reason}'},
    "No data yet for this pair: the model's settings for every agent apply.": {
        'en': "No data yet for this pair: the model's settings for every agent apply.",
        'de': 'Noch keine Daten zu dieser Kombination: Es gelten die Einstellungen des Modells für jeden Agenten.'},
    'Works': {
        'en': 'Works',
        'de': 'Funktioniert'},
    'Does not work': {
        'en': 'Does not work',
        'de': 'Funktioniert nicht'},
    'Not known yet': {
        'en': 'Not known yet',
        'de': 'Noch nicht bekannt'},
    'What we know: {name}': {
        'en': 'What we know: {name}',
        'de': 'Was wir wissen: {name}'},
    'What we know': {
        'en': 'What we know',
        'de': 'Was wir wissen'},
    "Nothing is known about this model: no model family of sandbox-ai's research matches its name. The agent's and the server's own settings apply.": {
        'en': "Nothing is known about this model: no model family of sandbox-ai's research matches its name. The agent's and the server's own settings apply.",
        'de': 'Über dieses Modell ist nichts bekannt: Keine Modellfamilie aus der Forschung von sandbox-ai passt zu '
              'seinem Namen. Es gelten die eigenen Einstellungen des Agenten und des Servers.'},
    'Click to fold or unfold it; right-click to copy it': {
        'en': 'Click to fold or unfold it; right-click to copy it',
        'de': 'Klicken Sie, um es ein- oder auszuklappen; mit einem Rechtsklick kopieren Sie es'},
    'Hide details': {
        'en': 'Hide details',
        'de': 'Details ausblenden'},
    'Show details': {
        'en': 'Show details',
        'de': 'Details einblenden'},
    'Copy what we know': {
        'en': 'Copy what we know',
        'de': 'Kopieren, was wir wissen'},
    # == the traffic light per local model (model_profile.py, model_profile_view.py: the model lists) ==
    'Support': {
        'en': 'Support',
        'de': 'Unterstützung'},
    'Support of the model': {
        'en': 'Support of the model',
        'de': 'Unterstützung des Modells'},
    'Support of {model}': {
        'en': 'Support of {model}',
        'de': 'Unterstützung von {model}'},
    'Support of {model}: {summary}': {
        'en': 'Support of {model}: {summary}',
        'de': 'Unterstützung von {model}: {summary}'},
    'does not work': {
        'en': 'does not work',
        'de': 'funktioniert nicht'},
    'no data yet': {
        'en': 'no data yet',
        'de': 'noch keine Daten'},
    '{words} in {agents}': {
        'en': '{words} in {agents}',
        'de': '{words} in {agents}'},
    'Model family: {label}': {
        'en': 'Model family: {label}',
        'de': 'Modellfamilie: {label}'},
    'Measured speed: {speed}': {
        'en': 'Measured speed: {speed}',
        'de': 'Gemessene Geschwindigkeit: {speed}'},
    'Recommended for every agent: {settings}': {
        'en': 'Recommended for every agent: {settings}',
        'de': 'Empfohlen für jeden Agenten: {settings}'},
    'Recommended settings: {settings}': {
        'en': 'Recommended settings: {settings}',
        'de': 'Empfohlene Einstellungen: {settings}'},
    'Evidence of {when}': {
        'en': 'Evidence of {when}',
        'de': 'Nachweis aus {when}'},
    'Why: {reason}': {
        'en': 'Why: {reason}',
        'de': 'Warum: {reason}'},
    '1 run': {
        'en': '1 run',
        'de': '1 Lauf'},
    '{runs} runs': {
        'en': '{runs} runs',
        'de': '{runs} Läufe'},
    '1 use case': {
        'en': '1 use case',
        'de': '1 Anwendungsfall'},
    '{use_cases} use cases': {
        'en': '{use_cases} use cases',
        'de': '{use_cases} Anwendungsfälle'},
    'Runs solved: {solved} of {runs}': {
        'en': 'Runs solved: {solved} of {runs}',
        'de': 'Gelöste Läufe: {solved} von {runs}'},
    'No data yet in: {agents}': {
        'en': 'No data yet in: {agents}',
        'de': 'Noch keine Daten in: {agents}'},
    "No data yet: no model family of sandbox-ai's research matches this name.": {
        'en': "No data yet: no model family of sandbox-ai's research matches this name.",
        'de': 'Noch keine Daten: Keine Modellfamilie aus der Forschung von sandbox-ai passt zu diesem Namen.'},
    'Select the model for the details.': {
        'en': 'Select the model for the details.',
        'de': 'Wählen Sie das Modell für die Details aus.'},
    'Copy the support details': {
        'en': 'Copy the support details',
        'de': 'Unterstützungs-Details kopieren'},
    # == the disk usage of what sandbox-ai keeps, and what Clean up… compresses (sandbox-ai gc --usage) ==
    'the download caches in {count} kept HOME(s), {size}: {where}': {
        'en': 'the download caches in {count} kept HOME(s), {size}: {where}',
        'de': 'die Download-Caches in {count} aufbewahrten HOMEs, {size}: {where}'},
    'compressed, nothing removed ({size}): logs of ended runs: {count}; older parts of large shared logs: {split}': {
        'en': 'compressed, nothing removed ({size}): logs of ended runs: {count}; older parts of large shared logs: {split}',
        'de': 'komprimiert, nichts entfernt ({size}): Protokolle beendeter Läufe: {count}; ältere Teile großer gemeinsamer Protokolle: {split}'},
    'What sandbox-ai keeps there: {size}': {
        'en': 'What sandbox-ai keeps there: {size}',
        'de': 'Was sandbox-ai dort aufbewahrt: {size}'},
    '(measured only in part: it took too long)': {
        'en': '(measured only in part: it took too long)',
        'de': '(nur zum Teil gemessen: es dauerte zu lange)'},
    'Starts: {size} in {count} start(s)': {
        'en': 'Starts: {size} in {count} start(s)',
        'de': 'Starts: {size} in {count} Starts'},
    'last used {time}': {
        'en': 'last used {time}',
        'de': 'zuletzt benutzt {time}'},
    'HOME: {folders}': {
        'en': 'HOME: {folders}',
        'de': 'HOME: {folders}'},
    'Logs: {size} in {count} log folder(s)': {
        'en': 'Logs: {size} in {count} log folder(s)',
        'de': 'Protokolle: {size} in {count} Protokollordnern'},
    'Histories': {
        'en': 'Histories',
        'de': 'Verläufe'},
    'Other state': {
        'en': 'Other state',
        'de': 'Weiterer Zustand'},
    'Data': {
        'en': 'Data',
        'de': 'Daten'},
    'Cache': {
        'en': 'Cache',
        'de': 'Cache'},
    'Podman: {parts}': {
        'en': 'Podman: {parts}',
        'de': 'Podman: {parts}'},
    '{kind} {size} ({reclaimable} reclaimable)': {
        'en': '{kind} {size} ({reclaimable} reclaimable)',
        'de': '{kind} {size} ({reclaimable} freigebbar)'},
    'What a clean-up would free:': {
        'en': 'What a clean-up would free:',
        'de': 'Was ein Aufräumen freigäbe:'},
    'Clean up…: the leftovers of {count} ended start(s), {size}': {
        'en': 'Clean up…: the leftovers of {count} ended start(s), {size}',
        'de': 'Aufräumen…: die Reste von {count} beendeten Starts, {size}'},
    'Clean up…: {size} of logs compressed, about {saves} freed (measured on a sample of each kind; nothing removed)': {
        'en': 'Clean up…: {size} of logs compressed, about {saves} freed (measured on a sample of each kind; nothing '
              'removed)',
        'de': 'Aufräumen…: {size} Protokolle komprimiert, etwa {saves} frei (an einer Stichprobe jeder Art gemessen; '
              'nichts entfernt)'},
    'Clean up with the caches…: the download caches in {count} kept HOME(s), {size}': {
        'en': 'Clean up with the caches…: the download caches in {count} kept HOME(s), {size}',
        'de': 'Aufräumen mit den Caches…: die Download-Caches in {count} aufbewahrten HOMEs, {size}'},
    'keep_days {days}: {count} kept start(s) unused for longer, with their HOME, {size}': {
        'en': 'keep_days {days}: {count} kept start(s) unused for longer, with their HOME, {size}',
        'de': 'keep_days {days}: {count} aufbewahrte Starts, länger ungenutzt, mit ihrem HOME, {size}'},
    'sandbox-ai gc --images: {count} image(s) a rebuild left without a name, {size}': {
        'en': 'sandbox-ai gc --images: {count} image(s) a rebuild left without a name, {size}',
        'de': 'sandbox-ai gc --images: {count} Images, die ein Neubau ohne Namen zurückließ, {size}'},
    'Disk usage…': {
        'en': 'Disk usage…',
        'de': 'Speicherbelegung…'},
    "How much space what sandbox-ai keeps takes - the starts with their HOMEs, the logs of each project, Podman's images - and what a clean-up would free, on this machine or the host chosen above (sandbox-ai gc --usage)": {
        'en': "How much space what sandbox-ai keeps takes - the starts with their HOMEs, the logs of each project, Podman's images - and what a clean-up would free, on this machine or the host chosen above (sandbox-ai gc --usage)",
        'de': 'Wie viel Platz das belegt, was sandbox-ai aufbewahrt – die Starts mit ihren HOMEs, die Protokolle jedes Projekts, die Images von Podman – und was ein Aufräumen freigäbe, auf diesem Rechner oder dem oben gewählten Host (sandbox-ai gc --usage)'},
    'Disk usage': {
        'en': 'Disk usage',
        'de': 'Speicherbelegung'},
    'Disk usage on {host}': {
        'en': 'Disk usage on {host}',
        'de': 'Speicherbelegung auf {host}'},
    'Disk usage on this machine': {
        'en': 'Disk usage on this machine',
        'de': 'Speicherbelegung auf diesem Rechner'},
    'Clean up with the caches…': {
        'en': 'Clean up with the caches…',
        'de': 'Aufräumen mit den Caches…'},
    'its project {path} is gone': {
        'en': 'its project {path} is gone',
        'de': 'sein Projekt {path} gibt es nicht mehr'},
    'its project {path}': {
        'en': 'its project {path}',
        'de': 'sein Projekt {path}'},
    'the log folder {name} (last written {time}{project}), {size}': {
        'en': 'the log folder {name} (last written {time}{project}), {size}',
        'de': 'der Protokollordner {name} (zuletzt geschrieben {time}{project}), {size}'},
    'not yet: the kept start {name} (last used {time}) goes from {date} on': {
        'en': 'not yet: the kept start {name} (last used {time}) goes from {date} on',
        'de': 'noch nicht: der aufbewahrte Start {name} (zuletzt benutzt {time}) wird ab {date} entfernt'},
    "Kept starts unused for more than {days} days are removed with their HOME by Clean up… and the daily pass (sandbox-ai's default there: no keep_days); to keep them, resume them, or switch it off: keep_days 0 in the host's defaults": {
        'en': "Kept starts unused for more than {days} days are removed with their HOME by Clean up… and the daily pass (sandbox-ai's default there: no keep_days); to keep them, resume them, or switch it off: keep_days 0 in the host's defaults",
        'de': 'Aufbewahrte Starts, die länger als {days} Tage ungenutzt sind, werden mit ihrem HOME von Aufräumen… und dem täglichen Durchlauf entfernt (die Vorgabe von sandbox-ai dort: kein keep_days); um sie zu behalten, setzen Sie sie fort oder schalten Sie es ab: keep_days 0 in den Vorgaben des Hosts'},
    'Clean up… and the daily pass: {count} kept start(s) unused for more than {days} days, with their HOME, {size}': {
        'en': 'Clean up… and the daily pass: {count} kept start(s) unused for more than {days} days, with their HOME, {size}',
        'de': 'Aufräumen… und der tägliche Durchlauf: {count} aufbewahrte Starts, länger als {days} Tage ungenutzt, mit ihrem HOME, {size}'},
    "sandbox-ai's default (no keep_days there): removed from {time} on; switch it off: keep_days 0 in the host's defaults": {
        'en': "sandbox-ai's default (no keep_days there): removed from {time} on; switch it off: keep_days 0 in the host's defaults",
        'de': 'die Vorgabe von sandbox-ai (dort kein keep_days): entfernt ab {time}; abschalten: keep_days 0 in den Vorgaben des Hosts'},
    "sandbox-ai's default (no keep_days there): removed only from 14 days after this is first shown; switch it off: keep_days 0 in the host's defaults": {
        'en': "sandbox-ai's default (no keep_days there): removed only from 14 days after this is first shown; switch it off: keep_days 0 in the host's defaults",
        'de': 'die Vorgabe von sandbox-ai (dort kein keep_days): entfernt erst 14 Tage, nachdem dies zum ersten Mal gezeigt wurde; abschalten: keep_days 0 in den Vorgaben des Hosts'},
    'Kept starts never expire there (keep_days 0)': {
        'en': 'Kept starts never expire there (keep_days 0)',
        'de': 'Aufbewahrte Starts laufen dort nie ab (keep_days 0)'},
    'sandbox-ai gc --logs-older-than {days}: {count} log folder(s) not written for that long, {size}': {
        'en': 'sandbox-ai gc --logs-older-than {days}: {count} log folder(s) not written for that long, {size}',
        'de': 'sandbox-ai gc --logs-older-than {days}: {count} Protokollordner, so lange nicht geschrieben, {size}'},
    "Unticked: kept starts never expire (keep_days 0). Without keep_days on the host they go after 90 days unused (sandbox-ai's default: Clean up… and the daily pass)": {
        'en': "Unticked: kept starts never expire (keep_days 0). Without keep_days on the host they go after 90 days unused (sandbox-ai's default: Clean up… and the daily pass)",
        'de': 'Nicht angehakt: aufbewahrte Starts laufen nie ab (keep_days 0). Ohne keep_days auf dem Host gehen sie nach 90 ungenutzten Tagen (die Vorgabe von sandbox-ai: Aufräumen… und der tägliche Durchlauf)'},
    'the MCP root file system {sha} (no MCP server uses it), {size}': {
        'en': 'the MCP root file system {sha} (no MCP server uses it), {size}',
        'de': 'das MCP-Wurzeldateisystem {sha} (kein MCP-Server nutzt es), {size}'},
    # == remote_chooser: folders and files of another host ==
    'A clone of {old}: on {host} it starts with {new} as its workspace, as shown (Apply writes project files on this machine only).': {
        'en': 'A clone of {old}: on {host} it starts with {new} as its workspace, as shown (Apply writes project files on this machine only).',
        'de': 'Ein Klon von {old}: Auf {host} startet er wie gezeigt mit {new} als Arbeitsordner (Übernehmen schreibt Projektdateien nur auf diesem Rechner).'},
    'A clone of this board: on {host} it starts with {new} as its workspace, as shown (Apply writes project files on this machine only).': {
        'en': 'A clone of this board: on {host} it starts with {new} as its workspace, as shown (Apply writes project files on this machine only).',
        'de': 'Ein Klon dieses Boards: Auf {host} startet er wie gezeigt mit {new} als Arbeitsordner (Übernehmen schreibt Projektdateien nur auf diesem Rechner).'},
    "A file on {host}: listed over SSH; the path chosen is {host}'s.": {
        'en': "A file on {host}: listed over SSH; the path chosen is {host}'s.",
        'de': 'Eine Datei auf {host}: über SSH aufgelistet; der gewählte Pfad ist der von {host}.'},
    "A folder on {host}: listed over SSH; the path chosen is {host}'s.": {
        'en': "A folder on {host}: listed over SSH; the path chosen is {host}'s.",
        'de': 'Ein Ordner auf {host}: über SSH aufgelistet; der gewählte Pfad ist der von {host}.'},
    "A path on {host}: … lists {host}'s folders": {
        'en': "A path on {host}: … lists {host}'s folders",
        'de': 'Ein Pfad auf {host}: … listet die Ordner von {host} auf'},
    'Choose a file, or type its absolute path.': {
        'en': 'Choose a file, or type its absolute path.',
        'de': 'Wählen Sie eine Datei, oder tippen Sie ihren absoluten Pfad ein.'},
    'Choose a folder, or type an absolute path.': {
        'en': 'Choose a folder, or type an absolute path.',
        'de': 'Wählen Sie einen Ordner, oder tippen Sie einen absoluten Pfad ein.'},
    'Choose where it lies from the folders of the host chosen': {
        'en': 'Choose where it lies from the folders of the host chosen',
        'de': 'Aus den Ordnern des gewählten Hosts wählen, wo es liegt'},
    'Contents of the folder': {
        'en': 'Contents of the folder',
        'de': 'Inhalt des Ordners'},
    'Files are paths on that host (File… lists its folders); a key typed here is kept as a secret of sandbox-ai there (standard input over SSH).': {
        'en': 'Files are paths on that host (File… lists its folders); a key typed here is kept as a secret of sandbox-ai there (standard input over SSH).',
        'de': 'Dateien sind Pfade auf jenem Host (Datei… listet dessen Ordner auf); ein hier eingegebener Schlüssel wird dort als Geheimnis von sandbox-ai gespeichert (Standardeingabe über SSH).'},
    'Folders chosen last on {host}': {
        'en': 'Folders chosen last on {host}',
        'de': 'Zuletzt gewählte Ordner auf {host}'},
    'Go': {
        'en': 'Go',
        'de': 'Los'},
    'Lists the folders of {host}': {
        'en': 'Lists the folders of {host}',
        'de': 'Listet die Ordner von {host} auf'},
    'Not opened: another host was chosen meanwhile.': {
        'en': 'Not opened: another host was chosen meanwhile.',
        'de': 'Nicht geöffnet: Inzwischen wurde ein anderer Host gewählt.'},
    'Only the first {count} entries are listed.': {
        'en': 'Only the first {count} entries are listed.',
        'de': 'Nur die ersten {count} Einträge werden aufgelistet.'},
    'Path on {host}': {
        'en': 'Path on {host}',
        'de': 'Pfad auf {host}'},
    "Paths on {host}: chosen from {host}'s folders (over SSH).": {
        'en': "Paths on {host}: chosen from {host}'s folders (over SSH).",
        'de': 'Pfade auf {host}: aus den Ordnern von {host} gewählt (über SSH).'},
    'Reading {path} on {host}…': {
        'en': 'Reading {path} on {host}…',
        'de': '{path} auf {host} wird gelesen…'},
    'Reading {path}…': {
        'en': 'Reading {path}…',
        'de': '{path} wird gelesen…'},
    'Recent folders on {host}…': {
        'en': 'Recent folders on {host}…',
        'de': 'Zuletzt gewählte Ordner auf {host}…'},
    "Starts on {host}: folders and files are {host}'s (… and Open project folder… list {host}'s folders), and its sandbox-ai checks the board.": {
        'en': "Starts on {host}: folders and files are {host}'s (… and Open project folder… list {host}'s folders), and its sandbox-ai checks the board.",
        'de': 'Startet auf {host}: Ordner und Dateien sind die von {host} (… und Projektordner öffnen… listen die Ordner von {host} auf), und dessen sandbox-ai prüft das Board.'},
    'Take the file selected, else the path in the bar': {
        'en': 'Take the file selected, else the path in the bar',
        'de': 'Die gewählte Datei nehmen, sonst den Pfad in der Leiste'},
    'Take the folder selected, else the path in the bar': {
        'en': 'Take the folder selected, else the path in the bar',
        'de': 'Den gewählten Ordner nehmen, sonst den Pfad in der Leiste'},
    'The board of {path} on {host}: it starts there as shown (--no-config).': {
        'en': 'The board of {path} on {host}: it starts there as shown (--no-config).',
        'de': 'Das Board von {path} auf {host}: Es startet dort wie gezeigt (--no-config).'},
    'Unlock your key first (ssh-add, or ssh {host} in a terminal), then open this again.': {
        'en': 'Unlock your key first (ssh-add, or ssh {host} in a terminal), then open this again.',
        'de': 'Entsperren Sie zuerst Ihren Schlüssel (ssh-add, oder ssh {host} in einem Terminal), dann öffnen Sie dies erneut.'},
    'You can type the path in the bar and choose it as it is.': {
        'en': 'You can type the path in the bar and choose it as it is.',
        'de': 'Sie können den Pfad in der Leiste eintippen und ihn so wählen, wie er ist.'},
    'an absolute path on {host}': {
        'en': 'an absolute path on {host}',
        'de': 'ein absoluter Pfad auf {host}'},
    '{folder} on {host}': {
        'en': '{folder} on {host}',
        'de': '{folder} auf {host}'},
    "{folder} on {host} is the board's workspace (its project file was not read: {reason}).": {
        'en': "{folder} on {host} is the board's workspace (its project file was not read: {reason}).",
        'de': '{folder} auf {host} ist der Arbeitsordner des Boards (seine Projektdatei wurde nicht gelesen: {reason}).'},
    '{host} did not answer.': {
        'en': '{host} did not answer.',
        'de': '{host} hat nicht geantwortet.'},
    '{host} is no host of sandbox-ai reached over SSH here: its folders cannot be listed.': {
        'en': '{host} is no host of sandbox-ai reached over SSH here: its folders cannot be listed.',
        'de': '{host} ist hier kein über SSH erreichter Host von sandbox-ai: Seine Ordner können nicht aufgelistet werden.'},
    '{name} is a symbolic link to {target}; it is not followed. Type the path to go there.': {
        'en': '{name} is a symbolic link to {target}; it is not followed. Type the path to go there.',
        'de': '{name} ist ein symbolischer Link auf {target}; er wird nicht verfolgt. Tippen Sie den Pfad ein, um dorthin zu gehen.'},
    '{name} → {target} (a link: not followed)': {
        'en': '{name} → {target} (a link: not followed)',
        'de': '{name} → {target} (ein Link: wird nicht verfolgt)'},
    "{path} is this computer's, but the board starts on {host}: its folders and files are {host}'s. Choose one with … in the part's properties (it lists {host}'s folders).": {
        'en': "{path} is this computer's, but the board starts on {host}: its folders and files are {host}'s. Choose one with … in the part's properties (it lists {host}'s folders).",
        'de': '{path} gehört zu diesem Rechner, aber das Board startet auf {host}: Seine Ordner und Dateien sind die von {host}. Wählen Sie einen mit … in den Eigenschaften des Teils (es listet die Ordner von {host} auf).'},
    '{path} on {host}': {
        'en': '{path} on {host}',
        'de': '{path} auf {host}'},
    '{path} on {host} is not trusted: the board shows it; Start asks before it starts it there as shown.': {
        'en': '{path} on {host} is not trusted: the board shows it; Start asks before it starts it there as shown.',
        'de': '{path} auf {host} ist nicht vertrauenswürdig: Das Board zeigt sie; Start fragt, bevor es sie dort wie gezeigt startet.'},
    '{path} on {host}: empty': {
        'en': '{path} on {host}: empty',
        'de': '{path} auf {host}: leer'},
    '{path} on {host}: no folders in it': {
        'en': '{path} on {host}: no folders in it',
        'de': '{path} auf {host}: keine Ordner darin'},
    '{title} on {host}': {
        'en': '{title} on {host}',
        'de': '{title} auf {host}'},
    'Overview, biggest first (reclaimable: what Clean up with the caches… frees):': {
        'en': 'Overview, biggest first (reclaimable: what Clean up with the caches… frees):',
        'de': 'Übersicht, das Größte zuerst (freigebbar: was Aufräumen mit den Caches… freigibt):'},
    '{part} {size} ({share} %)': {
        'en': '{part} {size} ({share} %)',
        'de': '{part} {size} ({share} %)'},
    '{size} reclaimable': {
        'en': '{size} reclaimable',
        'de': '{size} freigebbar'},
    'by kind: {kinds}': {
        'en': 'by kind: {kinds}',
        'de': 'nach Art: {kinds}'},
    'Starts (kept HOMEs)': {
        'en': 'Starts (kept HOMEs)',
        'de': 'Starts (aufbewahrte HOMEs)'},
    'Runtime folders': {
        'en': 'Runtime folders',
        'de': 'Laufzeitordner'},
    'Podman images': {
        'en': 'Podman images',
        'de': 'Podman-Images'},
    'Podman volumes': {
        'en': 'Podman volumes',
        'de': 'Podman-Volumes'},
    'Podman containers': {
        'en': 'Podman containers',
        'de': 'Podman-Container'},
    'download caches': {
        'en': 'download caches',
        'de': 'Download-Caches'},
    'toolchains': {
        'en': 'toolchains',
        'de': 'Toolchains'},
    'agent state': {
        'en': 'agent state',
        'de': 'Agentenzustand'},
    'build output and temp': {
        'en': 'build output and temp',
        'de': 'Build-Ausgaben und Temporäres'},
    "other (the agent's work)": {
        'en': "other (the agent's work)",
        'de': 'Sonstiges (die Arbeit des Agenten)'},
    'The HOMEs by kind: {size} in {count} start(s)': {
        'en': 'The HOMEs by kind: {size} in {count} start(s)',
        'de': 'Die HOMEs nach Art: {size} in {count} Starts'},
    'All together: {kinds}': {
        'en': 'All together: {kinds}',
        'de': 'Zusammen: {kinds}'},
    'not read: another command is starting, stopping or changing it': {
        'en': 'not read: another command is starting, stopping or changing it',
        'de': 'nicht gelesen: ein anderer Befehl startet, stoppt oder ändert ihn gerade'},
    'biggest: {items}': {
        'en': 'biggest: {items}',
        'de': 'am größten: {items}'},
    'HOMEs in depth…': {
        'en': 'HOMEs in depth…',
        'de': 'HOMEs im Detail…'},
    'HOMEs in depth on {host}': {
        'en': 'HOMEs in depth on {host}',
        'de': 'HOMEs im Detail auf {host}'},
    'HOMEs in depth on this machine': {
        'en': 'HOMEs in depth on this machine',
        'de': 'HOMEs im Detail auf diesem Rechner'},
    'packed (gc --pack; unpacked when resumed)': {
        'en': 'packed (gc --pack; unpacked when resumed)',
        'de': 'gepackt (gc --pack; beim Fortsetzen entpackt)'},
    "Podman's images by what they are to sandbox-ai:": {
        'en': "Podman's images by what they are to sandbox-ai:",
        'de': 'Die Images von Podman, danach, was sie für sandbox-ai sind:'},
    '{what}: {count}, {size}': {
        'en': '{what}: {count}, {size}',
        'de': '{what}: {count}, {size}'},
    'a container uses them': {
        'en': 'a container uses them',
        'de': 'ein Container nutzt sie'},
    "sandbox-ai's, kept starts use them": {
        'en': "sandbox-ai's, kept starts use them",
        'de': 'von sandbox-ai, aufbewahrte Starts nutzen sie'},
    "sandbox-ai's browser, VPN, Cairn, team; your services": {
        'en': "sandbox-ai's browser, VPN, Cairn, team; your services",
        'de': 'Browser, VPN, Cairn, Team von sandbox-ai; Ihre Services'},
    "sandbox-ai's, no kept start uses them (sandbox-ai gc --images=old)": {
        'en': "sandbox-ai's, no kept start uses them (sandbox-ai gc --images=old)",
        'de': 'von sandbox-ai, kein aufbewahrter Start nutzt sie (sandbox-ai gc --images=old)'},
    "sandbox-ai's without a name (sandbox-ai gc --images)": {
        'en': "sandbox-ai's without a name (sandbox-ai gc --images)",
        'de': 'von sandbox-ai ohne Namen (sandbox-ai gc --images)'},
    "other software's without a name (sandbox-ai gc --images=prune)": {
        'en': "other software's without a name (sandbox-ai gc --images=prune)",
        'de': 'anderer Software ohne Namen (sandbox-ai gc --images=prune)'},
    'layers images are built on': {
        'en': 'layers images are built on',
        'de': 'Schichten, auf denen Images aufbauen'},
    "other software's (base images, yours)": {
        'en': "other software's (base images, yours)",
        'de': 'anderer Software (Basis-Images, Ihre eigenen)'},
    # == Erlauben…: what the run has already (given_network) ==
    'allowed already during this run': {
        'en': 'allowed already during this run',
        'de': 'während dieses Laufs schon erlaubt'},
    'names': {
        'en': 'names',
        'de': 'Namen'},
    'networks': {
        'en': 'networks',
        'de': 'Netze'},
    'ports on this computer': {
        'en': 'ports on this computer',
        'de': 'Ports auf diesem Rechner'},
    'A folder of another machine is sshfs://USER@MACHINE/PATH': {
        'en': 'A folder of another machine is sshfs://USER@MACHINE/PATH',
        'de': 'Ein Ordner eines anderen Rechners ist sshfs://BENUTZER@RECHNER/PFAD'},
    'No commas or control characters': {
        'en': 'No commas or control characters',
        'de': 'Keine Kommas oder Steuerzeichen'},
    'The user is 1-64 letters, digits, _ . -': {
        'en': 'The user is 1-64 letters, digits, _ . -',
        'de': 'Der Benutzer besteht aus 1-64 Buchstaben, Ziffern, _ . -'},
    'Which machine? A name or an address': {
        'en': 'Which machine? A name or an address',
        'de': 'Welcher Rechner? Ein Name oder eine Adresse'},
    'The port is 1-65535': {
        'en': 'The port is 1-65535',
        'de': 'Der Port ist 1-65535'},
    "~/PATH lies in the remote HOME (no '..' out of it)": {
        'en': "~/PATH lies in the remote HOME (no '..' out of it)",
        'de': "~/PFAD liegt im HOME des anderen Rechners (kein '..' hinaus)"},
    "A folder of {machine}: the start's host mounts it with sshfs (its SSH keys and ~/.ssh/config); the agent reads its files, never the key or the connection.": {
        'en': "A folder of {machine}: the start's host mounts it with sshfs (its SSH keys and ~/.ssh/config); the agent reads its files, never the key or the connection.",
        'de': 'Ein Ordner von {machine}: Der Host des Starts hängt ihn mit sshfs ein (seine SSH-Schlüssel und ~/.ssh/config); der Agent liest seine Dateien, nie den Schlüssel oder die Verbindung.'},
    "A folder of {machine}, writable: the agent changes and deletes the files on that machine. The start's host mounts it with sshfs (its SSH keys and ~/.ssh/config), its traffic does not pass the sandbox's proxy; read-only is the safer choice.": {
        'en': "A folder of {machine}, writable: the agent changes and deletes the files on that machine. The start's host mounts it with sshfs (its SSH keys and ~/.ssh/config), its traffic does not pass the sandbox's proxy; read-only is the safer choice.",
        'de': 'Ein Ordner von {machine}, beschreibbar: Der Agent ändert und löscht die Dateien auf diesem Rechner. Der Host des Starts hängt ihn mit sshfs ein (seine SSH-Schlüssel und ~/.ssh/config), sein Verkehr geht nicht durch den Proxy der Sandbox; nur lesend ist die sicherere Wahl.'},
    'Folder of another machine (sshfs)': {
        'en': 'Folder of another machine (sshfs)',
        'de': 'Ordner eines anderen Rechners (sshfs)'},
    'Machine': {
        'en': 'Machine',
        'de': 'Rechner'},
    'An SSH name (~/.ssh/config applies), an address, or a host of sandbox-ai hosts': {
        'en': 'An SSH name (~/.ssh/config applies), an address, or a host of sandbox-ai hosts',
        'de': 'Ein SSH-Name (~/.ssh/config gilt), eine Adresse oder ein Host von sandbox-ai hosts'},
    'from ~/.ssh/config': {
        'en': 'from ~/.ssh/config',
        'de': 'aus ~/.ssh/config'},
    'Folder there': {
        'en': 'Folder there',
        'de': 'Ordner dort'},
    "This computer (or the start's host) mounts it with sshfs as you, with your SSH keys; the host key is always checked. The sandbox gets only the files: never the key, the SSH agent or the connection. It is unmounted when the run ends.": {
        'en': "This computer (or the start's host) mounts it with sshfs as you, with your SSH keys; the host key is always checked. The sandbox gets only the files: never the key, the SSH agent or the connection. It is unmounted when the run ends.",
        'de': 'Dieser Rechner (oder der Host des Starts) hängt ihn mit sshfs als Sie ein, mit Ihren SSH-Schlüsseln; der Host-Schlüssel wird immer geprüft. Die Sandbox bekommt nur die Dateien: nie den Schlüssel, den SSH-Agenten oder die Verbindung. Er wird ausgehängt, wenn der Lauf endet.'},
    'sshfs': {
        'en': 'sshfs',
        'de': 'sshfs'},
    '/path/to/a/folder or /path/to/a/file or sshfs://user@machine/path': {
        'en': '/path/to/a/folder or /path/to/a/file or sshfs://user@machine/path',
        'de': '/pfad/zu/einem/ordner oder /pfad/zu/einer/datei oder sshfs://benutzer@rechner/pfad'},
    'Other machine…': {
        'en': 'Other machine…',
        'de': 'Anderer Rechner…'},
    'Give the folder or file as an absolute path (or a folder of another machine: sshfs://user@machine/path).': {
        'en': 'Give the folder or file as an absolute path (or a folder of another machine: sshfs://user@machine/path).',
        'de': 'Geben Sie den Ordner oder die Datei als absoluten Pfad an (oder einen Ordner eines anderen Rechners: sshfs://benutzer@rechner/pfad).'},
    'Let {run} change the files of {path} until it ends? It is a folder of another machine, mounted with sshfs; the agent writes and deletes there, on that machine.': {
        'en': 'Let {run} change the files of {path} until it ends? It is a folder of another machine, mounted with sshfs; the agent writes and deletes there, on that machine.',
        'de': '{run} die Dateien von {path} ändern lassen, bis er endet? Es ist ein Ordner eines anderen Rechners, mit sshfs eingehängt; der Agent schreibt und löscht dort, auf diesem Rechner.'},
    'sshfs…': {
        'en': 'sshfs…',
        'de': 'sshfs…'},
    'Folder of another machine…': {
        'en': 'Folder of another machine…',
        'de': 'Ordner eines anderen Rechners…'},
    "A folder of another machine (sshfs://user@machine/path): the start's host mounts it with sshfs, the agent gets only the files": {
        'en': "A folder of another machine (sshfs://user@machine/path): the start's host mounts it with sshfs, the agent gets only the files",
        'de': 'Ein Ordner eines anderen Rechners (sshfs://benutzer@rechner/pfad): Der Host des Starts hängt ihn mit sshfs ein, der Agent bekommt nur die Dateien'},
    "a folder of another machine, mounted with sshfs: its files are that machine's, its traffic does not pass the sandbox's proxy": {
        'en': "a folder of another machine, mounted with sshfs: its files are that machine's, its traffic does not pass the sandbox's proxy",
        'de': 'ein Ordner eines anderen Rechners, mit sshfs eingehängt: seine Dateien gehören diesem Rechner, sein Verkehr geht nicht durch den Proxy der Sandbox'},
    'The workspace {path}: {problem}': {
        'en': 'The workspace {path}: {problem}',
        'de': 'Der Arbeitsordner {path}: {problem}'},
    'The mount {path}: {problem}': {
        'en': 'The mount {path}: {problem}',
        'de': 'Die Einbindung {path}: {problem}'},
    '/srv/project or ~/project': {
        'en': '/srv/project or ~/project',
        'de': '/srv/projekt oder ~/projekt'},
    '?{option} is not an option of {scheme}://': {
        'en': '?{option} is not an option of {scheme}://',
        'de': '?{option} ist keine Option von {scheme}://'},
    'The domain is 1-64 letters, digits, _ . -': {
        'en': 'The domain is 1-64 letters, digits, _ . -',
        'de': 'Die Domäne besteht aus 1-64 Buchstaben, Ziffern, _ . -'},
    'An NFS source names no user': {
        'en': 'An NFS source names no user',
        'de': 'Eine NFS-Quelle nennt keinen Benutzer'},
    'Name the export (NFS) or the share (SMB)': {
        'en': 'Name the export (NFS) or the share (SMB)',
        'de': 'Nennen Sie den Export (NFS) oder die Freigabe (SMB)'},
    "A {kind} folder of {machine}: the start's host mounts it (fuse-nfs, or the kernel's client through sudo, which asks for your password in a terminal); the agent reads its files, never the password or the connection.": {
        'en': "A {kind} folder of {machine}: the start's host mounts it (fuse-nfs, or the kernel's client through sudo, which asks for your password in a terminal); the agent reads its files, never the password or the connection.",
        'de': 'Ein {kind}-Ordner von {machine}: Der Host des Starts hängt ihn ein (fuse-nfs oder der Client des Kernels über sudo, das in einem Terminal nach Ihrem Passwort fragt); der Agent liest seine Dateien, nie das Passwort oder die Verbindung.'},
    "A {kind} folder of {machine}, writable: the agent changes and deletes the files on that machine. The start's host mounts it (fuse-nfs, or the kernel's client through sudo), its traffic does not pass the sandbox's proxy; read-only is the safer choice.": {
        'en': "A {kind} folder of {machine}, writable: the agent changes and deletes the files on that machine. The start's host mounts it (fuse-nfs, or the kernel's client through sudo), its traffic does not pass the sandbox's proxy; read-only is the safer choice.",
        'de': 'Ein {kind}-Ordner von {machine}, beschreibbar: Der Agent ändert und löscht die Dateien auf diesem Rechner. Der Host des Starts hängt ihn ein (fuse-nfs oder der Client des Kernels über sudo), sein Verkehr geht nicht durch den Proxy der Sandbox; nur lesend ist die sicherere Wahl.'},
    "The sandbox-ai on {host} does not know `sandbox-ai {command}` yet: it needs a newer version (this machine has {version}). Update it from here: sandbox-ai hosts update {host} --from-here (Hosts › Update from this machine's copy), then try again.": {
        'en': "The sandbox-ai on {host} does not know `sandbox-ai {command}` yet: it needs a newer version (this machine has {version}). Update it from here: sandbox-ai hosts update {host} --from-here (Hosts › Update from this machine's copy), then try again.",
        'de': 'Das sandbox-ai auf {host} kennt `sandbox-ai {command}` noch nicht: Es braucht eine neuere Version (dieser Rechner hat {version}). Aktualisieren Sie es von hier aus: sandbox-ai hosts update {host} --from-here (Hosts › Von der Kopie dieses Rechners aktualisieren), dann versuchen Sie es erneut.'},
    'No sandbox runs on this machine now.': {
        'en': 'No sandbox runs on this machine now.',
        'de': 'Auf diesem Rechner läuft gerade keine Sandbox.'},
    'No sandbox runs on {host} now.': {
        'en': 'No sandbox runs on {host} now.',
        'de': 'Auf {host} läuft gerade keine Sandbox.'},
    'Give to a running sandbox on {host}': {
        'en': 'Give to a running sandbox on {host}',
        'de': 'An eine laufende Sandbox auf {host} übergeben'},
    'Report of {name} on {host}': {
        'en': 'Report of {name} on {host}',
        'de': 'Bericht über {name} auf {host}'},
    'Made on {host} by its sandbox-ai, from its logs, and saved here as HTML or Markdown (a PDF does not come over the connection).': {
        'en': 'Made on {host} by its sandbox-ai, from its logs, and saved here as HTML or Markdown (a PDF does not come over the connection).',
        'de': 'Auf {host} von dessen sandbox-ai aus seinen Protokollen erstellt und hier als HTML oder Markdown gespeichert (ein PDF kommt nicht über die Verbindung).'},
    'Secrets and logins…': {
        'en': 'Secrets and logins…',
        'de': 'Geheimnisse und Anmeldungen…'},
    'Secrets and logins': {
        'en': 'Secrets and logins',
        'de': 'Geheimnisse und Anmeldungen'},
    'Restore the HOME of {name} on {host}': {
        'en': 'Restore the HOME of {name} on {host}',
        'de': 'Das HOME von {name} auf {host} wiederherstellen'},
    'Secrets and logins on {host}…': {
        'en': 'Secrets and logins on {host}…',
        'de': 'Geheimnisse und Anmeldungen auf {host}…'},
    "The selected starts are on several hosts: a report is of one host's starts.": {
        'en': "The selected starts are on several hosts: a report is of one host's starts.",
        'de': 'Die gewählten Starts liegen auf mehreren Hosts: Ein Bericht gilt den Starts eines Hosts.'},
    'Workspaces added during the run on {host}: {list}': {
        'en': 'Workspaces added during the run on {host}: {list}',
        'de': 'Während des Laufs auf {host} hinzugefügte Arbeitsordner: {list}'},
    'Added during the run on {host}: {list}': {
        'en': 'Added during the run on {host}: {list}',
        'de': 'Während des Laufs auf {host} hinzugefügt: {list}'},
    'Reading the safeguard records of {host}…': {
        'en': 'Reading the safeguard records of {host}…',
        'de': 'Die Einträge der Schutzmaßnahmen von {host} werden gelesen…'},
    'read there over SSH; what you change here is done there': {
        'en': 'read there over SSH; what you change here is done there',
        'de': 'dort über SSH gelesen; was Sie hier ändern, geschieht dort'},
    'An exception rule is written into a ruleset of this machine: for a start of another host, allow it for the run, or add the rule there.': {
        'en': 'An exception rule is written into a ruleset of this machine: for a start of another host, allow it for the run, or add the rule there.',
        'de': 'Eine Ausnahmeregel wird in ein Regelwerk dieses Rechners geschrieben: Erlauben Sie es für einen Start eines anderen Hosts für den Lauf, oder fügen Sie die Regel dort hinzu.'},
    'Live, until the sandbox ends: {run} runs this project on {host} now.': {
        'en': 'Live, until the sandbox ends: {run} runs this project on {host} now.',
        'de': 'Live, bis die Sandbox endet: {run} führt dieses Projekt gerade auf {host} aus.'},
    "The LLM traffic of this machine's sandboxes, or of a host's (over SSH)": {
        'en': "The LLM traffic of this machine's sandboxes, or of a host's (over SSH)",
        'de': 'Der LLM-Verkehr der Sandboxen dieses Rechners oder eines Hosts (über SSH)'},
    'A log folder of this machine': {
        'en': 'A log folder of this machine',
        'de': 'Ein Protokollordner dieses Rechners'},
    'A log folder of this machine: choose this machine as the host.': {
        'en': 'A log folder of this machine: choose this machine as the host.',
        'de': 'Ein Protokollordner dieses Rechners: Wählen Sie diesen Rechner als Host.'},
    # == Kill switch: what holds now ==
    'Nothing is cut now.': {
        'en': 'Nothing is cut now.',
        'de': 'Jetzt ist nichts gekappt.'},
    '(holds now)': {
        'en': '(holds now)',
        'de': '(gilt jetzt)'},
    # == Drafts (drafts.py) and Revoke… ==
    'not allowed during this run': {
        'en': 'not allowed during this run',
        'de': 'während dieses Laufs nicht erlaubt'},
    'Filled in with what you typed last time and did not send.': {
        'en': 'Filled in with what you typed last time and did not send.',
        'de': 'Ausgefüllt mit dem, was Sie zuletzt eingegeben und nicht gesendet haben.'},
    'Empty the form': {
        'en': 'Empty the form',
        'de': 'Formular leeren'},
    'Back to an empty form; the draft is forgotten': {
        'en': 'Back to an empty form; the draft is forgotten',
        'de': 'Zurück zum leeren Formular; der Entwurf wird verworfen'},
    # == Devices, workspaces and MCP servers a run has already ==
    'Added during this run already: {list}': {
        'en': 'Added during this run already: {list}',
        'de': 'Während dieses Laufs schon hinzugefügt: {list}'},
    'added already': {
        'en': 'added already',
        'de': 'schon hinzugefügt'},
    'added already during this run': {
        'en': 'added already during this run',
        'de': 'während dieses Laufs schon hinzugefügt'},
    'It reaches these already: {list}': {
        'en': 'It reaches these already: {list}',
        'de': 'Diese erreicht er schon: {list}'},
    'attached already': {
        'en': 'attached already',
        'de': 'schon verbunden'},
    'It reaches it already: Remove MCP server… takes it back': {
        'en': 'It reaches it already: Remove MCP server… takes it back',
        'de': 'Er erreicht ihn schon: MCP-Server entfernen… nimmt ihn zurück'},
    'Both sessions run on {host}: the bridge is made there (no hop through this machine) and listed here as {host}:ID.': {
        'en': 'Both sessions run on {host}: the bridge is made there (no hop through this machine) and listed here as {host}:ID.',
        'de': 'Beide Sitzungen laufen auf {host}: Die Brücke wird dort angelegt (kein Umweg über diesen Rechner) und hier als {host}:ID aufgeführt.'},
    'The sessions run on {a} and {b}: each host runs its half of the bridge, and this machine passes their messages on over two SSH connections (the hosts never connect to each other). When this machine sleeps or loses a host, it re-establishes the bridge with the same grant if both sessions still run (sandbox-ai 0.1.99 or later on both; else it ends); both need sandbox-ai 0.1.98 or later.': {
        'en': 'The sessions run on {a} and {b}: each host runs its half of the bridge, and this machine passes their messages on over two SSH connections (the hosts never connect to each other). When this machine sleeps or loses a host, it re-establishes the bridge with the same grant if both sessions still run (sandbox-ai 0.1.99 or later on both; else it ends); both need sandbox-ai 0.1.98 or later.',
        'de': 'Die Sitzungen laufen auf {a} und {b}: Jeder Host führt seine Hälfte der Brücke aus, und dieser Rechner reicht ihre Nachrichten über zwei SSH-Verbindungen weiter (die Hosts verbinden sich nie miteinander). Schläft dieser Rechner oder verliert er einen Host, stellt er die Brücke mit derselben Freigabe wieder her, wenn beide Sitzungen noch laufen (sandbox-ai 0.1.99 oder neuer auf beiden; sonst endet sie); beide brauchen sandbox-ai 0.1.98 oder neuer.'},
    'A bridge lets session A reach session B through a broker on their host (never a path between the sandboxes): each gets an MCP server bridge-PEER. Only you make, widen or end one.': {
        'en': 'A bridge lets session A reach session B through a broker on their host (never a path between the sandboxes): each gets an MCP server bridge-PEER. Only you make, widen or end one.',
        'de': 'Eine Brücke lässt Sitzung A Sitzung B über einen Vermittler auf ihrem Host erreichen (nie ein Weg zwischen den Sandboxen): Jede bekommt einen MCP-Server bridge-PEER. Nur Sie legen eine an, erweitern oder beenden sie.'},
    '{name} did not run on {host}': {
        'en': '{name} did not run on {host}',
        'de': '{name} lief nicht auf {host}'},
    'A bridge joins two running sessions, here or on your hosts; {count} run here now.': {
        'en': 'A bridge joins two running sessions, here or on your hosts; {count} run here now.',
        'de': 'Eine Brücke verbindet zwei laufende Sitzungen, hier oder auf Ihren Hosts; hier laufen jetzt {count}.'},
    "(the board's host)": {
        'en': "(the board's host)",
        'de': '(der Host des Boards)'},
    "A running agent session: NAME on the board's host, local:NAME of this machine, HOST:NAME of another of your hosts (or the name of one you will start before this board's start runs)": {
        'en': "A running agent session: NAME on the board's host, local:NAME of this machine, HOST:NAME of another of your hosts (or the name of one you will start before this board's start runs)",
        'de': 'Eine laufende Agenten-Sitzung: NAME auf dem Host des Boards, local:NAME dieses Rechners, HOST:NAME eines anderen Ihrer Hosts (oder der Name einer, die Sie starten, bevor der Start dieses Boards läuft)'},
    "Made once the board's start and the other session run (here or on their hosts), after you confirm what the launcher warns about; not written into the project file.": {
        'en': "Made once the board's start and the other session run (here or on their hosts), after you confirm what the launcher warns about; not written into the project file.",
        'de': 'Angelegt, sobald der Start des Boards und die andere Sitzung laufen (hier oder auf ihren Hosts), nachdem Sie bestätigt haben, wovor der Launcher warnt; nicht in die Projektdatei geschrieben.'},
    'team start refuses: {error}': {
        'en': 'team start refuses: {error}',
        'de': 'team start lehnt ab: {error}'},
    'Team {name}: {count} tasks on its task board': {
        'en': 'Team {name}: {count} tasks on its task board',
        'de': 'Team {name}: {count} Aufgaben auf seinem Aufgaben-Board'},
    'Team name': {
        'en': 'Team name',
        'de': 'Name des Teams'},
    "1-20 of a-z, 0-9, '_' and '-'; its members are the sessions NAME-AGENT": {
        'en': "1-20 of a-z, 0-9, '_' and '-'; its members are the sessions NAME-AGENT",
        'de': "1-20 aus a-z, 0-9, '_' und '-'; seine Mitglieder sind die Sitzungen NAME-AGENT"},
    "The lead talks to you and hands the others tasks on the team's task board": {
        'en': "The lead talks to you and hands the others tasks on the team's task board",
        'de': 'Die Leitung spricht mit Ihnen und gibt den anderen Aufgaben auf dem Aufgaben-Board des Teams'},
    '(none yet: connect a project folder to the agent)': {
        'en': '(none yet: connect a project folder to the agent)',
        'de': '(noch keiner: Verbinden Sie einen Projektordner mit dem Agenten)'},
    'Shared workspace': {
        'en': 'Shared workspace',
        'de': 'Gemeinsamer Arbeitsordner'},
    "team start's verdict": {
        'en': "team start's verdict",
        'de': 'Urteil von team start'},
    "team start checks the team once the part's problems are solved.": {
        'en': "team start checks the team once the part's problems are solved.",
        'de': 'team start prüft das Team, sobald die Probleme des Teils behoben sind.'},
    'team start checks the team on {host}…': {
        'en': 'team start checks the team on {host}…',
        'de': 'team start prüft das Team auf {host}…'},
    'team start could not be asked on {host}: {error}': {
        'en': 'team start could not be asked on {host}: {error}',
        'de': 'team start konnte auf {host} nicht gefragt werden: {error}'},
    'team start accepts the team: {members}': {
        'en': 'team start accepts the team: {members}',
        'de': 'team start nimmt das Team an: {members}'},
    "The team's task board": {
        'en': "The team's task board",
        'de': 'Das Aufgaben-Board des Teams'},
    "sandbox-ai team show on the board's host": {
        'en': "sandbox-ai team show on the board's host",
        'de': 'sandbox-ai team show auf dem Host des Boards'},
    'Open on the Teams page': {
        'en': 'Open on the Teams page',
        'de': 'Auf der Seite Teams öffnen'},
    'The Teams page with this team selected: post a task, talk to the lead, stop or delete': {
        'en': 'The Teams page with this team selected: post a task, talk to the lead, stop or delete',
        'de': 'Die Seite Teams mit diesem Team ausgewählt: eine Aufgabe stellen, mit der Leitung sprechen, stoppen oder löschen'},
    'Team {name} starts in the terminal on {host}; the Team part shows its task board.': {
        'en': 'Team {name} starts in the terminal on {host}; the Team part shows its task board.',
        'de': 'Team {name} startet im Terminal auf {host}; das Teil Team zeigt sein Aufgaben-Board.'},
    '{what} of {agent}': {
        'en': '{what} of {agent}',
        'de': '{what} von {agent}'},
    "Every member gets this board's settings; with the Team part the board's Start runs sandbox-ai team start on the board's host. Not written into the project file.": {
        'en': "Every member gets this board's settings; with the Team part the board's Start runs sandbox-ai team start on the board's host. Not written into the project file.",
        'de': 'Jedes Mitglied bekommt die Einstellungen dieses Boards; mit dem Teil Team führt Start des Boards sandbox-ai team start auf dem Host des Boards aus. Nicht in die Projektdatei geschrieben.'},
    'Team: {error}': {
        'en': 'Team: {error}',
        'de': 'Team: {error}'},
    'Give the team a name: its task board is shown here once it runs.': {
        'en': 'Give the team a name: its task board is shown here once it runs.',
        'de': 'Geben Sie dem Team einen Namen: Sein Aufgaben-Board wird hier gezeigt, sobald es läuft.'},
    'Give the team a name first.': {
        'en': 'Give the team a name first.',
        'de': 'Geben Sie dem Team zuerst einen Namen.'},
    "No such team on the board's host yet.": {
        'en': "No such team on the board's host yet.",
        'de': 'Auf dem Host des Boards gibt es dieses Team noch nicht.'},
    '{agent} (leads)': {
        'en': '{agent} (leads)',
        'de': '{agent} (leitet)'},
    'e.g. reviews every change; writes the tests first': {
        'en': 'e.g. reviews every change; writes the tests first',
        'de': 'z. B. prüft jede Änderung; schreibt zuerst die Tests'},
    "the team's (the board's)": {
        'en': "the team's (the board's)",
        'de': 'das des Teams (des Boards)'},
    "the team's: SERVER[:MODEL] of sandbox-ai llm": {
        'en': "the team's: SERVER[:MODEL] of sandbox-ai llm",
        'de': 'der des Teams: SERVER[:MODELL] von sandbox-ai llm'},
    'Team: team start could not be asked on {host}: {error}': {
        'en': 'Team: team start could not be asked on {host}: {error}',
        'de': 'Team: team start konnte auf {host} nicht gefragt werden: {error}'},
    "No team {name} on {host} yet: it is made by the board's Start.": {
        'en': "No team {name} on {host} yet: it is made by the board's Start.",
        'de': 'Noch kein Team {name} auf {host}: Start des Boards legt es an.'},
    'Could not read team {name} on {host}: {error}': {
        'en': 'Could not read team {name} on {host}: {error}',
        'de': 'Team {name} auf {host} konnte nicht gelesen werden: {error}'},
    "The board uses MCP servers the project defines ({names}); a team's members start without the project file. Use MCP servers registered with sandbox-ai mcp.": {
        'en': "The board uses MCP servers the project defines ({names}); a team's members start without the project file. Use MCP servers registered with sandbox-ai mcp.",
        'de': 'Das Board nutzt MCP-Server, die das Projekt definiert ({names}); die Mitglieder eines Teams starten ohne die Projektdatei. Nutzen Sie mit sandbox-ai mcp eingetragene MCP-Server.'},
    'Team {name}: {count} sandboxes of these settings ({members}) on one project folder; nothing keeps two of them from changing the same file': {
        'en': 'Team {name}: {count} sandboxes of these settings ({members}) on one project folder; nothing keeps two of them from changing the same file',
        'de': 'Team {name}: {count} Sandboxen mit diesen Einstellungen ({members}) auf einem Projektordner; nichts hält zwei davon ab, dieselbe Datei zu ändern'},
    "Team: give it a name of 1-20 of a-z, 0-9, '_' and '-', starting with a letter or digit.": {
        'en': "Team: give it a name of 1-20 of a-z, 0-9, '_' and '-', starting with a letter or digit.",
        'de': "Team: Geben Sie ihm einen Namen aus 1-20 von a-z, 0-9, '_' und '-', beginnend mit einem Buchstaben oder einer Ziffer."},
    'Team: choose a lead and at least one more member.': {
        'en': 'Team: choose a lead and at least one more member.',
        'de': 'Team: Wählen Sie eine Leitung und mindestens ein weiteres Mitglied.'},
    'Team: its members share one project folder; connect only one.': {
        'en': 'Team: its members share one project folder; connect only one.',
        'de': 'Team: Seine Mitglieder teilen einen Projektordner; verbinden Sie nur einen.'},
    'Team: a board with a team makes no bridges (its members are the sessions NAME-AGENT); remove the Bridge part or the Team part.': {
        'en': 'Team: a board with a team makes no bridges (its members are the sessions NAME-AGENT); remove the Bridge part or the Team part.',
        'de': 'Team: Ein Board mit Team legt keine Brücken an (seine Mitglieder sind die Sitzungen NAME-AGENT); entfernen Sie den Teil Brücke oder den Teil Team.'},
    "Team: the agent's arguments are not passed on; each member starts with its team prompt (and its role).": {
        'en': "Team: the agent's arguments are not passed on; each member starts with its team prompt (and its role).",
        'de': 'Team: Die Argumente des Agenten werden nicht weitergegeben; jedes Mitglied startet mit seinem Team-Prompt (und seiner Rolle).'},
    "Team: --effort {level} goes to every member, and {agents} take no such level (their start is refused). Set the Agent part's effort back to the agent's default, or choose members that take it.": {
        'en': "Team: --effort {level} goes to every member, and {agents} take no such level (their start is refused). Set the Agent part's effort back to the agent's default, or choose members that take it.",
        'de': 'Team: --effort {level} geht an jedes Mitglied, und {agents} kennen diese Stufe nicht (ihr Start wird abgelehnt). Stellen Sie „Effort“ des Agent-Teils auf den Standard des Agenten zurück oder wählen Sie Mitglieder, die ihn kennen.'},
    "Team: --show-thinking {value} goes to every member, and {agents} have no switch for it (their start is refused). Set Show thinking back to the agent's default.": {
        'en': "Team: --show-thinking {value} goes to every member, and {agents} have no switch for it (their start is refused). Set Show thinking back to the agent's default.",
        'de': 'Team: --show-thinking {value} geht an jedes Mitglied, und {agents} haben keinen Schalter dafür (ihr Start wird abgelehnt). Stellen Sie „Denkprozess anzeigen“ auf den Standard des Agenten zurück.'},
    "Several agents, a sandbox each with this board's settings, on its project folder: the lead talks to you and hands the others tasks on the team's task board (sandbox-ai team). With it the board's Start starts the team; its task board is shown here": {
        'en': "Several agents, a sandbox each with this board's settings, on its project folder: the lead talks to you and hands the others tasks on the team's task board (sandbox-ai team). With it the board's Start starts the team; its task board is shown here",
        'de': 'Mehrere Agenten, jeder in einer Sandbox mit den Einstellungen dieses Boards, auf seinem Projektordner: Die Leitung spricht mit Ihnen und gibt den anderen Aufgaben auf dem Aufgaben-Board des Teams (sandbox-ai team). Mit ihm startet Start des Boards das Team; sein Aufgaben-Board wird hier gezeigt'},
    '{host} is not a host of sandbox-ai hosts here.': {
        'en': '{host} is not a host of sandbox-ai hosts here.',
        'de': '{host} ist hier kein Host von sandbox-ai hosts.'},
    "Model (the team's)": {
        'en': "Model (the team's)",
        'de': 'Modell (das des Teams)'},
    "LLM server (the team's)": {
        'en': "LLM server (the team's)",
        'de': 'LLM-Server (der des Teams)'},
    "Mode (the team's)": {
        'en': "Mode (the team's)",
        'de': 'Modus (der des Teams)'},
    "The team's name: its members are the sessions NAME-AGENT, its task board the MCP server team-NAME.": {
        'en': "The team's name: its members are the sessions NAME-AGENT, its task board the MCP server team-NAME.",
        'de': 'Der Name des Teams: Seine Mitglieder sind die Sitzungen NAME-AGENT, sein Aufgaben-Board der MCP-Server team-NAME.'},
    'The agent that talks to you and hands the others tasks; the members, their roles and their own models in the properties.': {
        'en': 'The agent that talks to you and hands the others tasks; the members, their roles and their own models in the properties.',
        'de': 'Der Agent, der mit Ihnen spricht und den anderen Aufgaben gibt; die Mitglieder, ihre Rollen und ihre eigenen Modelle in den Eigenschaften.'},
    '{host}, as on the Sessions page': {
        'en': '{host}, as on the Sessions page',
        'de': '{host}, wie auf der Seite Sitzungen'},
    '{host}, chosen here; the Sessions page shows {other}': {
        'en': '{host}, chosen here; the Sessions page shows {other}',
        'de': '{host}, hier gewählt; die Seite Sitzungen zeigt {other}'},
    'MCP server from another host to {host}': {
        'en': 'MCP server from another host to {host}',
        'de': 'MCP-Server von einem anderen Host nach {host}'},
    'MCP server from another host to this machine': {
        'en': 'MCP server from another host to this machine',
        'de': 'MCP-Server von einem anderen Host auf diesen Rechner'},
    "From another host…": {
        'en': "From another host…",
        'de': "Von einem anderen Host…"},
    "Start the agent again inside its sandbox now (sandbox-ai kits restart-agent {start})? What it does now ends; its conversation continues, the sandbox, its network and MCP servers stay.": {
        'en': "Start the agent again inside its sandbox now (sandbox-ai kits restart-agent {start})? What it does now ends; its conversation continues, the sandbox, its network and MCP servers stay.",
        'de': "Den Agenten jetzt in seiner Sandbox neu starten (sandbox-ai kits restart-agent {start})? Was er gerade tut, endet; sein Gespräch geht weiter, die Sandbox, ihr Netzwerk und ihre MCP-Server bleiben."},
    "The agent of {start} cannot be started again inside its sandbox so that it sees the server: the whole start is restarted instead (sandbox-ai resume {start} --restart) - its sandbox ends and starts again, its HOME and conversation are kept, the conversation continues.": {
        'en': "The agent of {start} cannot be started again inside its sandbox so that it sees the server: the whole start is restarted instead (sandbox-ai resume {start} --restart) - its sandbox ends and starts again, its HOME and conversation are kept, the conversation continues.",
        'de': "Der Agent von {start} kann nicht so in seiner Sandbox neu gestartet werden, dass er den Server sieht: Stattdessen wird der ganze Start neu gestartet (sandbox-ai resume {start} --restart) - seine Sandbox endet und startet neu, sein HOME und sein Gespräch bleiben, das Gespräch geht weiter."},
    "Restart the start (its sandbox starts again)": {
        'en': "Restart the start (its sandbox starts again)",
        'de': "Den Start neu starten (seine Sandbox startet neu)"},
    "Copy to another host…": {
        'en': "Copy to another host…",
        'de': "Auf einen anderen Host kopieren…"},
    "Copy {name} to another host…": {
        'en': "Copy {name} to another host…",
        'de': "{name} auf einen anderen Host kopieren…"},
    "Copy {name} to another host": {
        'en': "Copy {name} to another host",
        'de': "{name} auf einen anderen Host kopieren"},
    "Copy the server selected to another host (sandbox-ai mcp copy): checked there first, what it takes is shown before anything is copied": {
        'en': "Copy the server selected to another host (sandbox-ai mcp copy): checked there first, what it takes is shown before anything is copied",
        'de': "Den ausgewählten Server auf einen anderen Host kopieren (sandbox-ai mcp copy): dort zuerst geprüft, was er braucht, wird gezeigt, bevor etwas kopiert wird"},
    "Select a server first: the one selected is copied to the host chosen then.": {
        'en': "Select a server first: the one selected is copied to the host chosen then.",
        'de': 'Wählen Sie zuerst einen Server: Der ausgewählte wird auf den dann gewählten Host kopiert.'},
    'Copying {name} to {host}…': {
        'en': 'Copying {name} to {host}…',
        'de': '{name} wird nach {host} kopiert…'},
    'Copying {name} to this machine…': {
        'en': 'Copying {name} to this machine…',
        'de': '{name} wird auf diesen Rechner kopiert…'},
    "{name} copied to {host}: use it there with --mcp {there}.": {
        'en': "{name} copied to {host}: use it there with --mcp {there}.",
        'de': '{name} nach {host} kopiert: Nutzen Sie ihn dort mit --mcp {there}.'},
    '{name} copied to this machine: use it with --mcp {there}.': {
        'en': '{name} copied to this machine: use it with --mcp {there}.',
        'de': '{name} auf diesen Rechner kopiert: Nutzen Sie ihn mit --mcp {there}.'},
    'The MCP server {name} of {host}, copied to another host: a catalog server is added there from its catalog (its signature checked there), a server of your own is checked there as mcp.json is. Secrets travel by name only; a folder of {host} is never mounted there unasked.': {
        'en': 'The MCP server {name} of {host}, copied to another host: a catalog server is added there from its catalog (its signature checked there), a server of your own is checked there as mcp.json is. Secrets travel by name only; a folder of {host} is never mounted there unasked.',
        'de': 'Der MCP-Server {name} von {host}, auf einen anderen Host kopiert: Ein Katalog-Server wird dort aus seinem Katalog hinzugefügt (seine Signatur dort geprüft), ein eigener Server dort wie mcp.json geprüft. Geheimnisse gehen nur mit ihrem Namen mit; ein Ordner von {host} wird dort nie ungefragt eingebunden.'},
    'The MCP server {name} of this machine, copied to another host: a catalog server is added there from its catalog (its signature checked there), a server of your own is checked there as mcp.json is. Secrets travel by name only; a folder of this machine is never mounted there unasked.': {
        'en': 'The MCP server {name} of this machine, copied to another host: a catalog server is added there from its catalog (its signature checked there), a server of your own is checked there as mcp.json is. Secrets travel by name only; a folder of this machine is never mounted there unasked.',
        'de': 'Der MCP-Server {name} dieses Rechners, auf einen anderen Host kopiert: Ein Katalog-Server wird dort aus seinem Katalog hinzugefügt (seine Signatur dort geprüft), ein eigener Server dort wie mcp.json geprüft. Geheimnisse gehen nur mit ihrem Namen mit; ein Ordner dieses Rechners wird dort nie ungefragt eingebunden.'},
    "To host": {
        'en': "To host",
        'de': "Auf Host"},
    "No other host: add one on the Hosts page.": {
        'en': "No other host: add one on the Hosts page.",
        'de': 'Kein anderer Host: Fügen Sie einen auf der Seite Hosts hinzu.'},
    "Check says what is copied, what changes, and what the host chosen cannot take as it is.": {
        'en': "Check says what is copied, what changes, and what the host chosen cannot take as it is.",
        'de': "Prüfen sagt, was kopiert wird, was sich ändert und was der gewählte Host nicht so nehmen kann, wie es ist."},
    "Checks the choices first (as Check does), then copies when nothing is left to resolve": {
        'en': "Checks the choices first (as Check does), then copies when nothing is left to resolve",
        'de': "Prüft die Auswahl zuerst (wie Prüfen), dann wird kopiert, wenn nichts mehr zu klären ist"},
    "Resolve what the check says first (the fields above, or another choice); Copy then checks again": {
        'en': "Resolve what the check says first (the fields above, or another choice); Copy then checks again",
        'de': 'Klären Sie zuerst, was die Prüfung sagt (die Felder oben oder eine andere Auswahl); Kopieren prüft dann erneut'},
    "Choose a server and a host first.": {
        'en': "Choose a server and a host first.",
        'de': 'Wählen Sie zuerst einen Server und einen Host.'},
    "A server of another host, copied to this one first: what it takes is checked and shown before anything is copied": {
        'en': "A server of another host, copied to this one first: what it takes is checked and shown before anything is copied",
        'de': "Ein Server eines anderen Hosts, zuerst hierher kopiert: Was er braucht, wird geprüft und gezeigt, bevor etwas kopiert wird"},
    "The sandbox-ai on {host} is older than 0.1.95: it does not say which folders and variables this entry takes. Type each folder as TARGET=FOLDER - TARGET the path inside the server's container, FOLDER one of {host} (read-only; FOLDER:rw writable). Update {host} (Hosts › Update sandbox-ai) to get the fields instead.": {
        'en': "The sandbox-ai on {host} is older than 0.1.95: it does not say which folders and variables this entry takes. Type each folder as TARGET=FOLDER - TARGET the path inside the server's container, FOLDER one of {host} (read-only; FOLDER:rw writable). Update {host} (Hosts › Update sandbox-ai) to get the fields instead.",
        'de': 'Das sandbox-ai auf {host} ist älter als 0.1.95: Es sagt nicht, welche Ordner und Variablen dieser Eintrag nimmt. Jeder Ordner wird als ZIEL=ORDNER eingegeben - ZIEL der Pfad im Container des Servers, ORDNER einer von {host} (nur lesbar; ORDNER:rw beschreibbar). Mit einem aktualisierten {host} (Hosts › sandbox-ai aktualisieren) gibt es stattdessen die Felder.'},
    "Copy a server of another host here (sandbox-ai mcp copy): a catalog server is added from its catalog here, a server of your own checked as mcp.json is; what it takes is shown before anything is copied": {
        'en': "Copy a server of another host here (sandbox-ai mcp copy): a catalog server is added from its catalog here, a server of your own checked as mcp.json is; what it takes is shown before anything is copied",
        'de': "Einen Server eines anderen Hosts hierher kopieren (sandbox-ai mcp copy): Ein Katalog-Server wird hier aus seinem Katalog hinzugefügt, ein eigener Server wie mcp.json geprüft; was er braucht, wird gezeigt, bevor etwas kopiert wird"},
    'Copying {name} from {source}…': {
        'en': 'Copying {name} from {source}…',
        'de': '{name} wird von {source} kopiert…'},
    'Copying {name} from this machine…': {
        'en': 'Copying {name} from this machine…',
        'de': '{name} wird von diesem Rechner kopiert…'},
    "{name} copied: it is in the list above; use it with --mcp {local}.": {
        'en': "{name} copied: it is in the list above; use it with --mcp {local}.",
        'de': '{name} kopiert: Er steht in der Liste oben; nutzen Sie ihn mit --mcp {local}.'},
    "Copy and add": {
        'en': "Copy and add",
        'de': "Kopieren und hinzufügen"},
    "Not copied: {reason}": {
        'en': "Not copied: {reason}",
        'de': "Nicht kopiert: {reason}"},
    "Copied, but not attached to {start}: {reason}": {
        'en': "Copied, but not attached to {start}: {reason}",
        'de': "Kopiert, aber nicht mit {start} verbunden: {reason}"},
    "one per line: TARGET=FOLDER or TARGET=FOLDER:rw (a folder of {host})": {
        'en': "one per line: TARGET=FOLDER or TARGET=FOLDER:rw (a folder of {host})",
        'de': "einer pro Zeile: ZIEL=ORDNER oder ZIEL=ORDNER:rw (ein Ordner von {host})"},
    "This machine's catalog names its folders: {list}.": {
        'en': "This machine's catalog names its folders: {list}.",
        'de': "Der Katalog dieses Rechners nennt seine Ordner: {list}."},
    "A folder alone is taken for {target}.": {
        'en': "A folder alone is taken for {target}.",
        'de': "Ein Ordner allein wird für {target} genommen."},
    "{line}: TARGET and FOLDER are absolute paths, and after FOLDER only :ro or :rw may follow.": {
        'en': "{line}: TARGET and FOLDER are absolute paths, and after FOLDER only :ro or :rw may follow.",
        'de': "{line}: ZIEL und ORDNER sind absolute Pfade, und nach ORDNER darf nur :ro oder :rw folgen."},
    "Each folder: on the left the path inside the server's container, in the field a folder of {host} (… chooses one there; read-only unless writable; a writable one that is not there yet is created).": {
        'en': "Each folder: on the left the path inside the server's container, in the field a folder of {host} (… chooses one there; read-only unless writable; a writable one that is not there yet is created).",
        'de': "Jeder Ordner: links der Pfad im Container des Servers, im Feld ein Ordner von {host} (… wählt einen dort; nur lesbar, außer beschreibbar; ein beschreibbarer, der noch nicht da ist, wird angelegt)."},
    "{line}: which folder inside the server's container is it? Give it as TARGET=FOLDER, such as /work={line}.": {
        'en': "{line}: which folder inside the server's container is it? Give it as TARGET=FOLDER, such as /work={line}.",
        'de': '{line}: Welcher Ordner im Container des Servers ist das? Geben Sie ihn als ZIEL=ORDNER an, etwa /work={line}.'},
    "{name} was not copied.": {
        'en': "{name} was not copied.",
        'de': "{name} wurde nicht kopiert."},
    'Copy the MCP server {name} from {source} to {host}?': {
        'en': 'Copy the MCP server {name} from {source} to {host}?',
        'de': 'Den MCP-Server {name} von {source} nach {host} kopieren?'},
    'Copy the MCP server {name} from {source} to this machine?': {
        'en': 'Copy the MCP server {name} from {source} to this machine?',
        'de': 'Den MCP-Server {name} von {source} auf diesen Rechner kopieren?'},
    'Copy the MCP server {name} from this machine to {host}?': {
        'en': 'Copy the MCP server {name} from this machine to {host}?',
        'de': 'Den MCP-Server {name} von diesem Rechner nach {host} kopieren?'},
    "Copy although a secret it uses is missing there (keep it before it starts)": {
        'en': "Copy although a secret it uses is missing there (keep it before it starts)",
        'de': "Kopieren, obwohl dort ein Geheimnis fehlt, das er nutzt (vor seinem Start dort speichern)"},
    "Without the VPN profile it is behind": {
        'en': "Without the VPN profile it is behind",
        'de': "Ohne das VPN-Profil, hinter dem er läuft"},
    "A catalog server: the image the catalog there pins, where it pins another": {
        'en': "A catalog server: the image the catalog there pins, where it pins another",
        'de': 'Ein Katalog-Server: das Image, das der Katalog dort pinnt, wo er ein anderes pinnt'},
    "A catalog server its host took unsigned: take it unsigned there too": {
        'en': "A catalog server its host took unsigned: take it unsigned there too",
        'de': "Ein Katalog-Server, den sein Host unsigniert genommen hat: dort auch unsigniert nehmen"},
    "Replace a server of that name there (asked first)": {
        'en': "Replace a server of that name there (asked first)",
        'de': "Einen Server dieses Namens dort ersetzen (wird zuerst gefragt)"},
    'Keep {name} on {host}': {
        'en': 'Keep {name} on {host}',
        'de': '{name} auf {host} speichern'},
    'Keep {name} on this machine': {
        'en': 'Keep {name} on this machine',
        'de': '{name} auf diesem Rechner speichern'},
    "It is defined there with the folders, variables and network the check showed.": {
        'en': "It is defined there with the folders, variables and network the check showed.",
        'de': "Er wird dort mit den Ordnern, Variablen und dem Netzwerk definiert, die die Prüfung gezeigt hat."},
    "Reading the servers of the other hosts…": {
        'en': "Reading the servers of the other hosts…",
        'de': "Die Server der anderen Hosts werden gelesen…"},
    "the same name": {
        'en': "the same name",
        'de': "derselbe Name"},
    "Its image": {
        'en': "Its image",
        'de': "Sein Image"},
    "What is copied": {
        'en': "What is copied",
        'de': "Was kopiert wird"},
    "Check says what is copied, what changes, and what {host} cannot take as it is.": {
        'en': "Check says what is copied, what changes, and what {host} cannot take as it is.",
        'de': "Prüfen sagt, was kopiert wird, was sich ändert und was {host} nicht so nehmen kann, wie es ist."},
    'Check what the copy would do; nothing is copied (sandbox-ai mcp copy --dry-run)': {
        'en': 'Check what the copy would do; nothing is copied (sandbox-ai mcp copy --dry-run)',
        'de': 'Prüfen, was die Kopie täte; nichts wird kopiert (sandbox-ai mcp copy --dry-run)'},
    "Checking…": {
        'en': "Checking…",
        'de': "Wird geprüft…"},
    'The value of {name} (kept on {host} only):': {
        'en': 'The value of {name} (kept on {host} only):',
        'de': 'Der Wert von {name} (nur auf {host} gespeichert):'},
    'The value of {name} (kept on this machine only):': {
        'en': 'The value of {name} (kept on this machine only):',
        'de': 'Der Wert von {name} (nur auf diesem Rechner gespeichert):'},
    "There it is called {name}.": {
        'en': "There it is called {name}.",
        'de': "Dort heißt er {name}."},
    "Then {start} reaches it now, while it runs, and at its later starts.": {
        'en': "Then {start} reaches it now, while it runs, and at its later starts.",
        'de': "Dann erreicht {start} ihn jetzt, während er läuft, und bei seinen späteren Starts."},
    "{server}: added from its catalog there (the same pinned image) - never copied as it is.": {
        'en': "{server}: added from its catalog there (the same pinned image) - never copied as it is.",
        'de': '{server}: dort aus seinem Katalog hinzugefügt (dasselbe gepinnte Image) - nie so kopiert, wie er ist.'},
    "{server}: its definition, checked there as a server of your own is.": {
        'en': "{server}: its definition, checked there as a server of your own is.",
        'de': "{server}: seine Definition, dort geprüft wie die eines eigenen Servers."},
    'MCP server from another host for {start} on {host}': {
        'en': 'MCP server from another host for {start} on {host}',
        'de': 'MCP-Server von einem anderen Host für {start} auf {host}'},
    'MCP server from another host for {start} on this machine': {
        'en': 'MCP server from another host for {start} on this machine',
        'de': 'MCP-Server von einem anderen Host für {start} auf diesem Rechner'},
    'A server of your own of another host, copied to {host}: a catalog server is added there from its catalog (its signature checked there), a server of your own is checked there as mcp.json is. Secrets travel by name only; a folder of the other host is never mounted there unasked.': {
        'en': 'A server of your own of another host, copied to {host}: a catalog server is added there from its catalog (its signature checked there), a server of your own is checked there as mcp.json is. Secrets travel by name only; a folder of the other host is never mounted there unasked.',
        'de': 'Ein eigener Server eines anderen Hosts, nach {host} kopiert: Ein Katalog-Server wird dort aus seinem Katalog hinzugefügt (seine Signatur dort geprüft), ein eigener Server dort wie mcp.json geprüft. Geheimnisse gehen nur mit ihrem Namen mit; ein Ordner des anderen Hosts wird dort nie ungefragt eingebunden.'},
    'A server of your own of another host, copied to this machine: a catalog server is added there from its catalog (its signature checked there), a server of your own is checked there as mcp.json is. Secrets travel by name only; a folder of the other host is never mounted there unasked.': {
        'en': 'A server of your own of another host, copied to this machine: a catalog server is added there from its catalog (its signature checked there), a server of your own is checked there as mcp.json is. Secrets travel by name only; a folder of the other host is never mounted there unasked.',
        'de': 'Ein eigener Server eines anderen Hosts, auf diesen Rechner kopiert: Ein Katalog-Server wird dort aus seinem Katalog hinzugefügt (seine Signatur dort geprüft), ein eigener Server dort wie mcp.json geprüft. Geheimnisse gehen nur mit ihrem Namen mit; ein Ordner des anderen Hosts wird dort nie ungefragt eingebunden.'},
    "as needed (a catalog server's is pulled there by its digest)": {
        'en': "as needed (a catalog server's is pulled there by its digest)",
        'de': 'nach Bedarf (das eines Katalog-Servers wird dort über seinen Digest geholt)'},
    "pull it there by its digest": {
        'en': "pull it there by its digest",
        'de': 'dort über seinen Digest holen'},
    "send it from the other host (podman save | podman load)": {
        'en': "send it from the other host (podman save | podman load)",
        'de': "vom anderen Host senden (podman save | podman load)"},
    "No other host has a server of its own.": {
        'en': "No other host has a server of its own.",
        'de': "Kein anderer Host hat einen eigenen Server."},
    "Not read: {list}": {
        'en': "Not read: {list}",
        'de': "Nicht gelesen: {list}"},
    "Not checked: {reason}": {
        'en': "Not checked: {reason}",
        'de': "Nicht geprüft: {reason}"},
    'Keep {name} on {host}…': {
        'en': 'Keep {name} on {host}…',
        'de': '{name} auf {host} speichern…'},
    'Keep {name} on this machine…': {
        'en': 'Keep {name} on this machine…',
        'de': '{name} auf diesem Rechner speichern…'},
    "Its value is typed here and kept on {host} only (sandbox-ai secrets set there); the other host's value is never read": {
        'en': "Its value is typed here and kept on {host} only (sandbox-ai secrets set there); the other host's value is never read",
        'de': 'Sein Wert wird hier eingegeben und nur auf {host} gespeichert (sandbox-ai secrets set dort); der Wert des anderen Hosts wird nie gelesen'},
    "Its value is typed here and kept on this machine only (sandbox-ai secrets set); the other host's value is never read": {
        'en': "Its value is typed here and kept on this machine only (sandbox-ai secrets set); the other host's value is never read",
        'de': 'Sein Wert wird hier eingegeben und nur auf diesem Rechner gespeichert (sandbox-ai secrets set); der Wert des anderen Hosts wird nie gelesen'},
    "Not kept: {reason}": {
        'en': "Not kept: {reason}",
        'de': "Nicht gespeichert: {reason}"},
    "copied: {what}": {
        'en': "copied: {what}",
        'de': "kopiert: {what}"},
    "secrets (names only, never a value): {names}": {
        'en': "secrets (names only, never a value): {names}",
        'de': "Geheimnisse (nur Namen, nie ein Wert): {names}"},
    "image {ref}: {action}": {
        'en': "image {ref}: {action}",
        'de': "Image {ref}: {action}"},
    "changed: {what}": {
        'en': "changed: {what}",
        'de': "geändert: {what}"},
    "capped: {what}": {
        'en': "capped: {what}",
        'de': "begrenzt: {what}"},
    "note: {what}": {
        'en': "note: {what}",
        'de': "Hinweis: {what}"},
    "warning: {what}": {
        'en': "warning: {what}",
        'de': "Warnung: {what}"},
    'a folder on {host} (empty: the same path)': {
        'en': 'a folder on {host} (empty: the same path)',
        'de': 'ein Ordner auf {host} (leer: derselbe Pfad)'},
    'a folder on this machine (empty: the same path)': {
        'en': 'a folder on this machine (empty: the same path)',
        'de': 'ein Ordner auf diesem Rechner (leer: derselbe Pfad)'},
    "leave out": {
        'en': "leave out",
        'de': "weglassen"},
    "{target} in the container (on {host}: {path})": {
        'en': "{target} in the container (on {host}: {path})",
        'de': "{target} im Container (auf {host}: {path})"},
    "{path} (on {host})": {
        'en': "{path} (on {host})",
        'de': "{path} (auf {host})"},
    "A folder of {host}; the other host's {path} is never mounted there unasked (you decide: a folder you name is mounted, with the usual warnings)": {
        'en': "A folder of {host}; the other host's {path} is never mounted there unasked (you decide: a folder you name is mounted, with the usual warnings)",
        'de': 'Ein Ordner von {host}; {path} des anderen Hosts wird dort nie ungefragt eingebunden (Sie entscheiden: Ein Ordner, den Sie nennen, wird eingebunden, mit den üblichen Warnungen)'},
    "A folder of this machine; the other host's {path} is never mounted there unasked (you decide: a folder you name is mounted, with the usual warnings)": {
        'en': "A folder of this machine; the other host's {path} is never mounted there unasked (you decide: a folder you name is mounted, with the usual warnings)",
        'de': 'Ein Ordner dieses Rechners; {path} des anderen Hosts wird dort nie ungefragt eingebunden (Sie entscheiden: Ein Ordner, den Sie nennen, wird eingebunden, mit den üblichen Warnungen)'},
    '{host} has a secret {name} already: replace its value?': {
        'en': '{host} has a secret {name} already: replace its value?',
        'de': '{host} hat schon ein Geheimnis {name}: seinen Wert ersetzen?'},
    'This machine has a secret {name} already: replace its value?': {
        'en': 'This machine has a secret {name} already: replace its value?',
        'de': 'Dieser Rechner hat schon ein Geheimnis {name}: seinen Wert ersetzen?'},
    "folder {path}: {state}": {
        'en': "folder {path}: {state}",
        'de': "Ordner {path}: {state}"},
    "to resolve: {what}": {
        'en': "to resolve: {what}",
        'de': "zu klären: {what}"},
    "how: {fix}": {
        'en': "how: {fix}",
        'de': "wie: {fix}"},
    "left out": {
        'en': "left out",
        'de': "weggelassen"},
    'the default folder on {host}': {
        'en': 'the default folder on {host}',
        'de': 'der Standardordner auf {host}'},
    'the default folder on this machine': {
        'en': 'the default folder on this machine',
        'de': 'der Standardordner auf diesem Rechner'},
    "the start's workspace": {
        'en': "the start's workspace",
        'de': "der Arbeitsordner des Starts"},
    'the workspace of the start that uses it on {host}': {
        'en': 'the workspace of the start that uses it on {host}',
        'de': 'der Arbeitsordner des Starts, der ihn nutzt, auf {host}'},
    'the workspace of the start that uses it on this machine': {
        'en': 'the workspace of the start that uses it on this machine',
        'de': 'der Arbeitsordner des Starts, der ihn nutzt, auf diesem Rechner'},
    'a folder of its own on {host}, new and empty': {
        'en': 'a folder of its own on {host}, new and empty',
        'de': 'ein eigener Ordner auf {host}, neu und leer'},
    'a folder of its own on this machine, new and empty': {
        'en': 'a folder of its own on this machine, new and empty',
        'de': 'ein eigener Ordner auf diesem Rechner, neu und leer'},
    "its default folder there": {
        'en': "its default folder there",
        'de': "sein Standardordner dort"},
    '{path} is a folder of the other host, which means nothing on {host}: the server gets its default folder there instead (/work: the workspace of the start that uses it; any other: a folder of its own made there, new and empty)': {
        'en': '{path} is a folder of the other host, which means nothing on {host}: the server gets its default folder there instead (/work: the workspace of the start that uses it; any other: a folder of its own made there, new and empty)',
        'de': '{path} ist ein Ordner des anderen Hosts, der auf {host} nichts bedeutet: Der Server bekommt dort stattdessen seinen Standardordner (/work: der Arbeitsordner des Starts, der ihn nutzt; jeder andere: ein eigener Ordner, dort neu und leer angelegt)'},
    '{path} is a folder of the other host, which means nothing on this machine: the server gets its default folder there instead (/work: the workspace of the start that uses it; any other: a folder of its own made there, new and empty)': {
        'en': '{path} is a folder of the other host, which means nothing on this machine: the server gets its default folder there instead (/work: the workspace of the start that uses it; any other: a folder of its own made there, new and empty)',
        'de': '{path} ist ein Ordner des anderen Hosts, der auf diesem Rechner nichts bedeutet: Der Server bekommt dort stattdessen seinen Standardordner (/work: der Arbeitsordner des Starts, der ihn nutzt; jeder andere: ein eigener Ordner, dort neu und leer angelegt)'},
    "not resolved": {
        'en': "not resolved",
        'de': "nicht geklärt"},
    "pulled there by its digest": {
        'en': "pulled there by its digest",
        'de': 'dort über seinen Digest geholt'},
    "there already": {
        'en': "there already",
        'de': "schon da"},
    "not there": {
        'en': "not there",
        'de': "nicht da"},
    "sent from the other host": {
        'en': "sent from the other host",
        'de': "vom anderen Host gesendet"},
    # == the primary password of the secrets kept in private files (credentials_page.py, widgets.ask_password) ==
    'Unlock…': {
        'en': 'Unlock…',
        'de': 'Entsperren…'},
    'Lock': {
        'en': 'Lock',
        'de': 'Sperren'},
    'Unlocked: do it again.': {
        'en': 'Unlocked: do it again.',
        'de': 'Entsperrt: Bitte noch einmal ausführen.'},
    'Not unlocked: {error}': {
        'en': 'Not unlocked: {error}',
        'de': 'Nicht entsperrt: {error}'},
    'Unlock': {
        'en': 'Unlock',
        'de': 'Entsperren'},
    'Password': {
        'en': 'Password',
        'de': 'Passwort'},
    'Primary password': {
        'en': 'Primary password',
        'de': 'Hauptpasswort'},
    'Set password…': {
        'en': 'Set password…',
        'de': 'Passwort setzen…'},
    "The system's keyring encrypts these secrets: they need no primary password": {
        'en': "The system's keyring encrypts these secrets: they need no primary password",
        'de': 'Der Schlüsselbund des Systems verschlüsselt diese Geheimnisse: Sie brauchen kein Hauptpasswort'},
    'What protects the secrets on this host is not known (yet)': {
        'en': 'What protects the secrets on this host is not known (yet)',
        'de': 'Was die Geheimnisse auf diesem Host schützt, ist (noch) nicht bekannt'},
    'Set primary password': {
        'en': 'Set primary password',
        'de': 'Hauptpasswort setzen'},
    'Encrypt the secrets kept in private files on this host with a primary password (sandbox-ai secrets password set): asked once per session, never stored': {
        'en': 'Encrypt the secrets kept in private files on this host with a primary password (sandbox-ai secrets password set): asked once per session, never stored',
        'de': 'Die Geheimnisse, die auf diesem Host in privaten Dateien liegen, mit einem Hauptpasswort verschlüsseln (sandbox-ai secrets password set): einmal pro Sitzung abgefragt, nie gespeichert'},
    'Type the primary password: the secrets stay unlocked for 8 hours, or until Lock (sandbox-ai secrets unlock)': {
        'en': 'Type the primary password: the secrets stay unlocked for 8 hours, or until Lock (sandbox-ai secrets unlock)',
        'de': 'Geben Sie das Hauptpasswort ein: Die Geheimnisse bleiben 8 Stunden entsperrt oder bis Sperren (sandbox-ai secrets unlock)'},
    'Forget the key now: the next secret needed asks for the primary password again (sandbox-ai secrets lock)': {
        'en': 'Forget the key now: the next secret needed asks for the primary password again (sandbox-ai secrets lock)',
        'de': 'Den Schlüssel jetzt vergessen: Das nächste benötigte Geheimnis fragt wieder nach dem Hauptpasswort (sandbox-ai secrets lock)'},
    'encrypted by the system': {
        'en': 'encrypted by the system',
        'de': 'vom System verschlüsselt'},
    'not encrypted ({count} in plain files): set a primary password': {
        'en': 'not encrypted ({count} in plain files): set a primary password',
        'de': 'nicht verschlüsselt ({count} in unverschlüsselten Dateien): Setzen Sie ein Hauptpasswort'},
    'the first secret needs a primary password, which encrypts them': {
        'en': 'the first secret needs a primary password, which encrypts them',
        'de': 'das erste Geheimnis braucht ein Hauptpasswort zur Verschlüsselung'},
    'encrypted with the primary password, locked': {
        'en': 'encrypted with the primary password, locked',
        'de': 'mit dem Hauptpasswort verschlüsselt, gesperrt'},
    'encrypted with the primary password, unlocked': {
        'en': 'encrypted with the primary password, unlocked',
        'de': 'mit dem Hauptpasswort verschlüsselt, entsperrt'},
    '{count} still in plain files (encrypted at the next unlock)': {
        'en': '{count} still in plain files (encrypted at the next unlock)',
        'de': '{count} noch in unverschlüsselten Dateien (werden beim nächsten Entsperren verschlüsselt)'},
    '(on {host})': {
        'en': '(on {host})',
        'de': '(auf {host})'},
    'The secrets{where} are kept in private files. A primary password encrypts them: without it nobody reads them from the disk or a backup - you neither, there is no way to recover it. It is asked once per session.\n\nNew primary password (8 characters or more):': {
        'en': 'The secrets{where} are kept in private files. A primary password encrypts them: without it nobody reads them from the disk or a backup - you neither, there is no way to recover it. It is asked once per session.\n\nNew primary password (8 characters or more):',
        'de': 'Die Geheimnisse{where} liegen in privaten Dateien. Ein Hauptpasswort verschlüsselt sie: Ohne es liest sie niemand von der Platte oder aus einem Backup – auch Sie nicht, es lässt sich nicht wiederherstellen. Es wird einmal pro Sitzung abgefragt.\n\nNeues Hauptpasswort (mindestens 8 Zeichen):'},
    'A primary password has 8 characters or more.': {
        'en': 'A primary password has 8 characters or more.',
        'de': 'Ein Hauptpasswort hat mindestens 8 Zeichen.'},
    'The same primary password again:': {
        'en': 'The same primary password again:',
        'de': 'Dasselbe Hauptpasswort noch einmal:'},
    'The two passwords are not the same: nothing was set.': {
        'en': 'The two passwords are not the same: nothing was set.',
        'de': 'Die beiden Passwörter sind nicht gleich: Es wurde nichts gesetzt.'},
    'The secrets{where} are encrypted. Type their primary password: they stay unlocked for 8 hours, or until Lock.': {
        'en': 'The secrets{where} are encrypted. Type their primary password: they stay unlocked for 8 hours, or until Lock.',
        'de': 'Die Geheimnisse{where} sind verschlüsselt. Geben Sie ihr Hauptpasswort ein: Sie bleiben 8 Stunden entsperrt oder bis Sperren.'},
    'The token was not kept.': {
        'en': 'The token was not kept.',
        'de': 'Das Token wurde nicht gespeichert.'},
    'Keeping the token as a secret of sandbox-ai…': {
        'en': 'Keeping the token as a secret of sandbox-ai…',
        'de': 'Das Token wird als Geheimnis von sandbox-ai gespeichert…'},
    'the password (it is never shown or logged)': {
        'en': 'the password (it is never shown or logged)',
        'de': 'das Passwort (es wird nie angezeigt oder protokolliert)'},
    # == an MCP server's network (mcp_fields.network_choice; the Add and Properties dialogs) ==
    'Let the MCP server {name} reach your local network and this host, not only the internet (internet + LAN)?': {
        'en': 'Let the MCP server {name} reach your local network and this host, not only the internet (internet + LAN)?',
        'de': 'Den MCP-Server {name} Ihr lokales Netzwerk und diesen Host erreichen lassen, nicht nur das Internet (Internet + LAN)?'},
    'Allow the LAN': {
        'en': 'Allow the LAN',
        'de': 'LAN erlauben'},
    'Subagents': {
        'en': 'Subagents',
        'de': 'Subagenten'},
    'Output styles': {
        'en': 'Output styles',
        'de': 'Ausgabestile'},
    'Memory and instructions files': {
        'en': 'Memory and instructions files',
        'de': 'Gedächtnis- und Anweisungsdateien'},
    'Hooks (shown only)': {
        'en': 'Hooks (shown only)',
        'de': 'Hooks (nur angezeigt)'},
    'Installed plugins (shown only)': {
        'en': 'Installed plugins (shown only)',
        'de': 'Installierte Plugins (nur angezeigt)'},
    'Marketplaces (shown only)': {
        'en': 'Marketplaces (shown only)',
        'de': 'Marktplätze (nur angezeigt)'},
    'MCP servers (shown only)': {
        'en': 'MCP servers (shown only)',
        'de': 'MCP-Server (nur angezeigt)'},
    'Plugin modules (code)': {
        'en': 'Plugin modules (code)',
        'de': 'Plugin-Module (Code)'},
    'Extensions (code)': {
        'en': 'Extensions (code)',
        'de': 'Erweiterungen (Code)'},
    'note: {text}': {
        'en': 'note: {text}',
        'de': 'Hinweis: {text}'},
    '{count} file(s)': {
        'en': '{count} file(s)',
        'de': '{count} Dateien'},
    'scripts: {names}': {
        'en': 'scripts: {names}',
        'de': 'Skripte: {names}'},
    '{count} secret-looking line(s)': {
        'en': '{count} secret-looking line(s)',
        'de': '{count} Zeilen, die nach Geheimnis aussehen'},
    'private': {
        'en': 'private',
        'de': 'privat'},
    'own hooks: taken out on import': {
        'en': 'own hooks: taken out on import',
        'de': 'eigene Hooks: beim Import entfernt'},
    'Not imported: {why}': {
        'en': 'Not imported: {why}',
        'de': 'Wird nicht importiert: {why}'},
    "None ticked: each part goes to its own agent (OpenCode's to OpenCode and OpenCode 2); a part of the shared skills folder to the kit's agents": {
        'en': "None ticked: each part goes to its own agent (OpenCode's to OpenCode and OpenCode 2); a part of the shared skills folder to the kit's agents",
        'de': 'Nichts angekreuzt: Jedes Teil geht an seinen eigenen Agenten (die von OpenCode an OpenCode und OpenCode 2); ein Teil des gemeinsamen Skills-Ordners an die Agenten des Kits'},
    'Also the parts with secret-looking lines, or not checked whole yet ({count})': {
        'en': 'Also the parts with secret-looking lines, or not checked whole yet ({count})',
        'de': 'Auch die Teile mit Zeilen, die nach Geheimnis aussehen, oder noch nicht ganz geprüfte ({count})'},
    'A token or password in a kit reaches every sandbox that uses the kit; better take it out of the file first': {
        'en': 'A token or password in a kit reaches every sandbox that uses the kit; better take it out of the file first',
        'de': 'Ein Token oder Passwort in einem Kit erreicht jede Sandbox, die das Kit nutzt; entfernen Sie es besser zuerst aus der Datei'},
    'Read again': {
        'en': 'Read again',
        'de': 'Erneut lesen'},
    "Read the agents' folders again (sandbox-ai kits host-list)": {
        'en': "Read the agents' folders again (sandbox-ai kits host-list)",
        'de': 'Die Ordner der Agenten erneut lesen (sandbox-ai kits host-list)'},
    'Import into a kit…': {
        'en': 'Import into a kit…',
        'de': 'In ein Kit importieren…'},
    "Import the parts selected into a kit of yours, new or existing, converted where the agents' formats map (sandbox-ai kits host-import --kit)": {
        'en': "Import the parts selected into a kit of yours, new or existing, converted where the agents' formats map (sandbox-ai kits host-import --kit)",
        'de': 'Die gewählten Teile in ein eigenes Kit importieren, neu oder vorhanden, umgewandelt, wo die Formate der Agenten zueinander passen (sandbox-ai kits host-import --kit)'},
    "Add to a project's memory…": {
        'en': "Add to a project's memory…",
        'de': 'Zum Gedächtnis eines Projekts hinzufügen…'},
    "Import the memory parts selected into a project's memory: every later start and resumed session of it has them (sandbox-ai kits host-import --project)": {
        'en': "Import the memory parts selected into a project's memory: every later start and resumed session of it has them (sandbox-ai kits host-import --project)",
        'de': 'Die gewählten Gedächtnis-Teile ins Gedächtnis eines Projekts importieren: Jeder spätere Start und jede fortgesetzte Sitzung davon hat sie (sandbox-ai kits host-import --project)'},
    "Filter the agents' parts": {
        'en': "Filter the agents' parts",
        'de': 'Die Teile der Agenten filtern'},
    "The agents' own parts": {
        'en': "The agents' own parts",
        'de': 'Die eigenen Teile der Agenten'},
    'Preview of the part': {
        'en': 'Preview of the part',
        'de': 'Vorschau des Teils'},
    'Select a part to see its files and text.': {
        'en': 'Select a part to see its files and text.',
        'de': 'Wählen Sie ein Teil, um seine Dateien und seinen Text zu sehen.'},
    '{count} part(s) of the agents on {host}; {importable} can be imported.': {
        'en': '{count} part(s) of the agents on {host}; {importable} can be imported.',
        'de': '{count} Teile der Agenten auf {host}; {importable} lassen sich importieren.'},
    'Select parts that can be imported (Ctrl, Shift for several)': {
        'en': 'Select parts that can be imported (Ctrl, Shift for several)',
        'de': 'Wählen Sie Teile, die sich importieren lassen (Strg, Umschalt für mehrere)'},
    'Reading {part}…': {
        'en': 'Reading {part}…',
        'de': '{part} wird gelesen…'},
    '{count} part(s): {names}': {
        'en': '{count} part(s): {names}',
        'de': '{count} Teile: {names}'},
    'Import into a kit': {
        'en': 'Import into a kit',
        'de': 'In ein Kit importieren'},
    'Importing {count} part(s) into {kit}…': {
        'en': 'Importing {count} part(s) into {kit}…',
        'de': '{count} Teile werden in {kit} importiert…'},
    "Add to a project's memory": {
        'en': "Add to a project's memory",
        'de': 'Zum Gedächtnis eines Projekts hinzufügen'},
    'Adding {count} part(s) to the memory of {project}…': {
        'en': 'Adding {count} part(s) to the memory of {project}…',
        'de': '{count} Teile werden zum Gedächtnis von {project} hinzugefügt…'},
    'shown only': {
        'en': 'shown only',
        'de': 'nur angezeigt'},
    'secret-looking line {file}:{line} ({rule}): {text}': {
        'en': 'secret-looking line {file}:{line} ({rule}): {text}',
        'de': 'Zeile, die nach Geheimnis aussieht, {file}:{line} ({rule}): {text}'},
    "the project's folder (its first workspace)": {
        'en': "the project's folder (its first workspace)",
        'de': 'der Ordner des Projekts (sein erster Arbeitsordner)'},
    'About': {
        'en': 'About',
        'de': 'Beschreibung'},
    'The agents of {host} (over SSH); imports go into its kits.': {
        'en': 'The agents of {host} (over SSH); imports go into its kits.',
        'de': 'Die Agenten von {host} (über SSH); Importe gehen in seine Kits.'},
    "Reading the agents' folders…": {
        'en': "Reading the agents' folders…",
        'de': 'Die Ordner der Agenten werden gelesen…'},
    "Cannot list the agents' parts: {error}": {
        'en': "Cannot list the agents' parts: {error}",
        'de': 'Die Teile der Agenten lassen sich nicht auflisten: {error}'},
    'Cannot show the part: {error}': {
        'en': 'Cannot show the part: {error}',
        'de': 'Das Teil lässt sich nicht anzeigen: {error}'},
    'The parts shown are not those of the host chosen: Read again first.': {
        'en': 'The parts shown are not those of the host chosen: Read again first.',
        'de': 'Die angezeigten Teile sind nicht die des gewählten Hosts: Wählen Sie zuerst Erneut lesen.'},
    'Memory and instructions files may hold private notes about you and your projects.': {
        'en': 'Memory and instructions files may hold private notes about you and your projects.',
        'de': 'Gedächtnis- und Anweisungsdateien können private Notizen über Sie und Ihre Projekte enthalten.'},
    "A plugin module goes into the kit's hooks: it runs only once you have reviewed and approved them (Review and approve hooks…).": {
        'en': "A plugin module goes into the kit's hooks: it runs only once you have reviewed and approved them (Review and approve hooks…).",
        'de': 'Ein Plugin-Modul kommt in die Hooks des Kits: Es läuft erst, wenn Sie sie geprüft und freigegeben haben (Hooks prüfen und freigeben…).'},
    'Some skills hold scripts the agent may run when it uses them: look at them in the preview first.': {
        'en': 'Some skills hold scripts the agent may run when it uses them: look at them in the preview first.',
        'de': 'Manche Skills enthalten Skripte, die der Agent ausführen kann, wenn er sie nutzt: sehen Sie sie zuerst in der Vorschau an.'},
    'Import': {
        'en': 'Import',
        'de': 'Importieren'},
    "sandbox-ai keeps memory per project (its first workspace): every later start and resumed session of it gets these files; a session running now keeps its own copy until it ends. Claude's auto memory is added as files (with a line in MEMORY.md), anything else is appended to the agent's memory file; a file of that name with other content is never replaced.": {
        'en': "sandbox-ai keeps memory per project (its first workspace): every later start and resumed session of it gets these files; a session running now keeps its own copy until it ends. Claude's auto memory is added as files (with a line in MEMORY.md), anything else is appended to the agent's memory file; a file of that name with other content is never replaced.",
        'de': 'sandbox-ai führt das Gedächtnis je Projekt (sein erster Arbeitsordner): Jeder spätere Start und jede fortgesetzte Sitzung davon bekommt diese Dateien; eine jetzt laufende Sitzung behält ihre eigene Kopie, bis sie endet. Claudes Auto-Gedächtnis kommt als Dateien hinzu (mit einer Zeile in MEMORY.md), alles andere wird an die Gedächtnisdatei des Agenten angehängt; eine Datei dieses Namens mit anderem Inhalt wird nie ersetzt.'},
    "Give the project's folder as an absolute path.": {
        'en': "Give the project's folder as an absolute path.",
        'de': 'Geben Sie den Ordner des Projekts als absoluten Pfad an.'},
    'file {path} ({bytes} bytes)': {
        'en': 'file {path} ({bytes} bytes)',
        'de': 'Datei {path} ({bytes} Bytes)'},
    'into a kit for {agent}: {where}': {
        'en': 'into a kit for {agent}: {where}',
        'de': 'in ein Kit für {agent}: {where}'},
    'into a kit for {agent}: no - {why}': {
        'en': 'into a kit for {agent}: no - {why}',
        'de': 'in ein Kit für {agent}: nein - {why}'},
    'Select the memory parts to add first.': {
        'en': 'Select the memory parts to add first.',
        'de': 'Wählen Sie zuerst die Gedächtnis-Teile zum Hinzufügen.'},
    'Select the parts to import first: nothing is imported without a choice.': {
        'en': 'Select the parts to import first: nothing is imported without a choice.',
        'de': 'Wählen Sie zuerst die Teile zum Importieren: Ohne Auswahl wird nichts importiert.'},
    'Copy {count} part(s) into the kit {kit}? Every later start with this kit gets them: {names}': {
        'en': 'Copy {count} part(s) into the kit {kit}? Every later start with this kit gets them: {names}',
        'de': '{count} Teile in das Kit {kit} kopieren? Jeder spätere Start mit diesem Kit bekommt sie: {names}'},
    'Add {count} memory part(s) to the memory of {project}? Every later start of that project gets them: {names}': {
        'en': 'Add {count} memory part(s) to the memory of {project}? Every later start of that project gets them: {names}',
        'de': '{count} Gedächtnis-Teile zum Gedächtnis von {project} hinzufügen? Jeder spätere Start dieses Projekts bekommt sie: {names}'},
    ' - a script: an agent may run it': {
        'en': ' - a script: an agent may run it',
        'de': ' - ein Skript: ein Agent kann es ausführen'},
    "This machine's agents": {
        'en': "This machine's agents",
        'de': 'Agenten dieses Rechners'},
    'Agents of {host}': {
        'en': 'Agents of {host}',
        'de': 'Agenten von {host}'},
    "Its login sends the browser back to {url} in the sandbox: sandbox-ai relays that one request into the sandbox (port {port} on this computer, 10 minutes at most). If that port is busy here, use the agent's device-code login instead.": {
        'en': "Its login sends the browser back to {url} in the sandbox: sandbox-ai relays that one request into the sandbox (port {port} on this computer, 10 minutes at most). If that port is busy here, use the agent's device-code login instead.",
        'de': 'Seine Anmeldung schickt den Browser zurück zu {url} in der Sandbox: sandbox-ai leitet genau diese eine Anfrage in die Sandbox weiter (Port {port} auf diesem Rechner, höchstens 10 Minuten). Ist der Port hier belegt, nutzen Sie stattdessen die Device-Code-Anmeldung des Agenten.'},
}
